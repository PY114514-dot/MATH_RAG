"""
RAG 核心协调器
- 业务逻辑入口（ingest / search / find / list / stats / chat）
- 持久化：JSON 存元数据，Qdrant 存向量
- 启动时自动从磁盘恢复
"""
from __future__ import annotations
import json
import re
import sys
import time
import uuid
from collections import Counter
from pathlib import Path
from typing import Any, Dict, List, Optional

from qdrant_client.models import PointStruct, Filter, FieldCondition, MatchText

from .config import (
    DATA_DIR, COLLECTION_NAME, CHUNK_SIZE, DEFAULT_TOPK,
)
from .pdf_loader import extract_text
from .structure_parser import (
    extract_structures, merge_adjacent, detect_proof_formula_spans,
    CN_TO_EN, _CN_NUM_MAP, _ROMAN_MAP,
)
from .chunker import smart_chunk
from .embedder import embed_texts
from .retriever import HybridRetriever, Hit, tokenize
from .qdrant_store import get_qdrant, close_qdrant
from .ingestion_log import record as record_ingestion
from .formula_ocr import extract_formula_candidates


# ============ 日志 ============
def _log(msg: str) -> None:
    sys.stderr.write(f"[rag] {msg}\n")
    sys.stderr.flush()


# ============ 持久化文件 ============
NODES_FILE = Path(DATA_DIR) / "chunks.json"          # 全部 chunks（含 text + metadata）
DOCS_FILE = Path(DATA_DIR) / "documents.json"        # {source: full_text}
STRUCTS_FILE = Path(DATA_DIR) / "structures.json"    # 所有结构（含 has_proof/has_formula）


# ============ 全局状态 ============
class RagState:
    chunks: List[Dict[str, Any]] = []    # [{"id": int, "text": str, "metadata": {...}}]
    documents: Dict[str, str] = {}       # {source: full_text}
    structures: List[Dict[str, Any]] = []  # 所有结构（含父级搜索用）
    retriever: Optional[HybridRetriever] = None

    @classmethod
    def is_empty(cls) -> bool:
        return len(cls.chunks) == 0


# ============ 持久化 ============
def _save_chunks() -> None:
    try:
        with open(NODES_FILE, "w", encoding="utf-8") as f:
            json.dump(RagState.chunks, f, ensure_ascii=False)
    except Exception as e:
        _log(f"保存 chunks 失败: {e}")


def _save_documents() -> None:
    try:
        with open(DOCS_FILE, "w", encoding="utf-8") as f:
            json.dump(RagState.documents, f, ensure_ascii=False)
    except Exception as e:
        _log(f"保存 documents 失败: {e}")


def _save_structures() -> None:
    try:
        with open(STRUCTS_FILE, "w", encoding="utf-8") as f:
            json.dump(RagState.structures, f, ensure_ascii=False)
    except Exception as e:
        _log(f"保存 structures 失败: {e}")


def _load_persisted() -> None:
    """启动时从磁盘恢复"""
    if NODES_FILE.exists():
        with open(NODES_FILE, "r", encoding="utf-8") as f:
            RagState.chunks = json.load(f)
        _log(f"加载 {len(RagState.chunks)} 个 chunks")
    if DOCS_FILE.exists():
        with open(DOCS_FILE, "r", encoding="utf-8") as f:
            RagState.documents = json.load(f)
        _log(f"加载 {len(RagState.documents)} 篇文档")
    if STRUCTS_FILE.exists():
        with open(STRUCTS_FILE, "r", encoding="utf-8") as f:
            RagState.structures = json.load(f)
        _log(f"加载 {len(RagState.structures)} 个结构")


# ============ 删除 source ============
def _remove_source(source: str) -> int:
    """从所有存储中删除指定 source。返回删除的 chunk 数。"""
    if source not in RagState.documents:
        return 0
    _log(f"⚠ 检测到已存在 {source}，先清除旧数据...")
    before = len(RagState.chunks)
    RagState.chunks = [c for c in RagState.chunks if c["metadata"].get("source") != source]
    removed = before - len(RagState.chunks)

    try:
        get_qdrant().delete(
            collection_name=COLLECTION_NAME,
            points_selector=Filter(
                must=[FieldCondition(key="source", match=MatchText(text=source))]
            ),
        )
    except Exception as e:
        _log(f"Qdrant 删除异常: {e}")

    del RagState.documents[source]
    RagState.structures = [s for s in RagState.structures if s["source"] != source]
    _log(f"   已清除 {removed} 个 chunks")
    return removed


# ============ 重建索引 ============
def _rebuild_indexes() -> None:
    """从 RagState.chunks 重建 BM25 + Qdrant 向量"""
    if not RagState.chunks:
        return
    retriever = HybridRetriever()
    retriever.build_bm25(RagState.chunks)
    RagState.retriever = retriever


def _append_recognized_formulas(full_text: str, candidates: List[Dict[str, Any]]) -> str:
    """Make formulas recognised from page images searchable by the RAG index.

    Text-layer extraction and image recognition are independent: a MinerU
    result often has no byte-for-byte equivalent in PyMuPDF text.  Preserve
    the original extracted text, then add only such missing LaTeX results as
    a labelled appendix.  The candidate still carries its PDF page/evidence
    for review, while BM25 and embeddings can now retrieve the formula.
    """
    additions: list[str] = []
    seen: set[str] = set()
    for candidate in candidates:
        latex = str(candidate.get("latex_verified") or candidate.get("latex_raw") or "").strip()
        if not latex or latex in seen or latex in full_text:
            continue
        seen.add(latex)
        page = candidate.get("page", "?")
        additions.append(f"[识别公式，PDF 第 {page} 页]\n$$\n{latex}\n$$")
    if not additions:
        return full_text
    return full_text.rstrip() + "\n\n## OCR 识别公式（待审核）\n\n" + "\n\n".join(additions)


# ============ 业务 API ============
def ingest_pdf(pdf_path: str, force_ocr: bool = False) -> Dict[str, Any]:
    """导入一个 PDF 文件"""
    # Initialize timing before every validation and extraction branch so an
    # early parsing failure can never mask the actual error with an unbound
    # local variable exception.
    t0 = time.time()
    p = Path(pdf_path)
    if not p.exists():
        record_ingestion(p.name, "failed", stage="validation", error="PDF file does not exist")
        return {"ok": False, "error": f"文件不存在: {pdf_path}"}

    source = p.name
    record_ingestion(source, "started", force_ocr=force_ocr, file_size_bytes=p.stat().st_size)
    _log(f"📄 开始解析: {source}")

    try:
        full_text = extract_text(p, force_ocr=force_ocr)
    except Exception as e:
        record_ingestion(source, "failed", stage="text_extraction", error=str(e))
        return {"ok": False, "error": f"PDF 抽取失败: {e}"}

    if not full_text.strip():
        record_ingestion(source, "failed", stage="text_extraction", error="No extractable text")
        return {"ok": False, "error": "PDF 无法提取文字（可能是扫描版，需 force_ocr=True）"}

    lines = [line for line in full_text.splitlines() if line.strip()]
    suspicious = sum(char == "�" or "\ue000" <= char <= "\uf8ff" for char in full_text)
    math_dense_lines = sum(sum(char in "∑∏∫√≤≥≠≈∈∥×÷±" for char in line) >= 2 for line in lines)
    quality = {
        "characters": len(full_text),
        "lines": len(lines),
        "suspicious_glyphs": suspicious,
        "math_dense_lines": math_dense_lines,
        "formula_extraction_risk": suspicious > 0 or math_dense_lines > max(8, len(lines) // 5),
    }
    record_ingestion(source, "text_extracted", quality=quality)

    _log(f"   文本长度: {len(full_text):,} 字符")

    formula_candidates, formula_ocr_status = extract_formula_candidates(p, source)
    record_ingestion(source, "formula_candidates", count=len(formula_candidates), ocr=formula_ocr_status)
    full_text = _append_recognized_formulas(full_text, formula_candidates)

    # 删除旧的（如果存在）
    _remove_source(source)

    # 结构提取
    _log("🔍 提取结构（章节/定理/定义...）")
    structures = extract_structures(full_text, source)
    merge_adjacent(structures, len(full_text))
    detect_proof_formula_spans(full_text, structures)
    type_counts = Counter(s["type"] for s in structures)
    _log(f"   检测到 {len(structures)} 个结构单元: {dict(type_counts)}")
    record_ingestion(source, "structure_extracted", count=len(structures), types=dict(type_counts))

    # 智能分块
    _log(f"📦 智能分块 (目标 {CHUNK_SIZE} 字符)...")
    new_chunks = smart_chunk(full_text, source, structures, formula_candidates)
    _log(f"   切分为 {len(new_chunks)} 个文本块")
    chunk_lengths = [len(chunk["text"]) for chunk in new_chunks]
    record_ingestion(source, "chunked", count=len(new_chunks), average_chars=round(sum(chunk_lengths) / max(1, len(chunk_lengths))), max_chars=max(chunk_lengths, default=0))

    # 分配 ID（用 uuid 避免冲突）
    start_idx = len(RagState.chunks)
    for c in new_chunks:
        c["id"] = start_idx + new_chunks.index(c)

    # Embedding
    _log(f"🧮 批量向量化 {len(new_chunks)} 个文本块...")
    texts = [c["text"] for c in new_chunks]
    try:
        embs = embed_texts(texts)
    except Exception as e:
        record_ingestion(source, "failed", stage="embedding", error=str(e))
        return {"ok": False, "error": f"向量化失败: {e}"}

    # 写入 Qdrant
    _log("💾 写入 Qdrant...")
    points = []
    for ci, (chunk, emb) in enumerate(zip(new_chunks, embs)):
        points.append(PointStruct(
            id=chunk["id"],
            vector=emb,
            payload={
                "text": chunk["text"],
                "source": chunk["metadata"].get("source", ""),
                "chunk_index": chunk["metadata"].get("chunk_index", 0),
                "structures": chunk["metadata"].get("structures", "[]"),
            },
        ))
    if points:
        get_qdrant().upsert(collection_name=COLLECTION_NAME, points=points)

    # 更新内存状态
    RagState.chunks.extend(new_chunks)
    RagState.documents[source] = full_text
    RagState.structures.extend(structures)

    # 重建 BM25（chunks 数量不算大，全量重建简单可靠）
    _rebuild_indexes()

    # 持久化
    _save_chunks()
    _save_documents()
    _save_structures()

    dt = time.time() - t0
    _log(f"✅ {source} 导入完成 ({dt:.1f}s)")
    record_ingestion(source, "completed", elapsed_sec=round(dt, 1), chunks=len(new_chunks), structures=len(structures), quality=quality)

    return {
        "ok": True,
        "source": source,
        "chunks": len(new_chunks),
        "total_chunks": len(RagState.chunks),
        "structures": len(structures),
        "structure_types": dict(type_counts),
        "formula_candidates": len(formula_candidates),
        "formula_ocr": formula_ocr_status,
        "elapsed_sec": round(dt, 1),
    }


def delete_source(source: str) -> Dict[str, Any]:
    """删除一个 source 的全部数据"""
    n = _remove_source(source)
    _rebuild_indexes()
    _save_chunks()
    _save_documents()
    _save_structures()
    return {"ok": True, "source": source, "removed_chunks": n}


def search(query: str, topk: int = DEFAULT_TOPK, mode: str = "hybrid",
           expand: bool = True, rerank: bool = False) -> List[Dict[str, Any]]:
    """检索接口

    Args:
        query: 查询
        topk: 返回数量
        mode: hybrid / vector / bm25
        expand: 是否做中英同义词扩展（默认 True）
        rerank: 是否做 cross-encoder 重排序（默认 False，需启用 RERANK_ENABLED）
    """
    if not query.strip():
        return []
    if RagState.is_empty() or RagState.retriever is None:
        return []
    topk = min(max(1, topk), 50)
    hits = RagState.retriever.search(query, topk=topk, mode=mode,
                                      expand=expand, rerank=rerank)
    return [
        {
            "id": h.chunk_id,
            "text": h.text,
            "source": h.source,
            "chunk_index": h.chunk_index,
            "score": round(h.score, 4),
            "rrf_score": round(h.rrf_score, 6),
            "method": h.method,
        }
        for h in hits
    ]


def _normalize_theorem_id(tid: str) -> tuple[str, str]:
    """拆分 type_filter 和 id 编号。返回 (type_filter, tid)"""
    prefixes = [
        "Theorem", "Lemma", "Proposition", "Corollary", "Definition",
        "Remark", "Example", "Conjecture", "Property", "Notation",
        "Assumption", "Claim", "Fact", "Observation", "Problem",
        "Exercise", "Question",
        "定理", "引理", "命题", "推论", "定义", "注记", "注", "例",
        "例题", "猜想", "性质", "记号", "假设", "断言", "事实", "观察",
        "问题", "习题", "问答",
    ]
    type_filter = ""
    for p in prefixes:
        if tid.lower().startswith(p.lower()):
            type_filter = CN_TO_EN.get(p, p.lower())
            tid = tid[len(p):].strip()
            break
    return type_filter, tid


def find_theorem(theorem_id: str, source: str = "") -> List[Dict[str, Any]]:
    """精确查找定理/引理/定义/命题"""
    if not RagState.structures:
        return []
    type_filter, tid = _normalize_theorem_id(theorem_id)
    valid_types = set(CN_TO_EN.values()) | {
        "theorem", "lemma", "proposition", "corollary", "definition",
        "remark", "example", "conjecture", "property", "notation",
        "assumption", "claim", "fact", "observation", "problem",
        "exercise", "question",
    }
    src_lower = source.lower().strip() if source else ""

    results: List[Dict[str, Any]] = []
    for s in RagState.structures:
        if s["type"] not in valid_types:
            continue
        if type_filter and s["type"] != type_filter:
            continue
        if src_lower and src_lower not in s["source"].lower():
            continue
        if s["id"] == tid:
            full = RagState.documents.get(s["source"], "")
            start = s["start_char"]
            # end_char 已经在 merge_adjacent 里设到下一个结构起点
            end = min(s.get("end_char", start + 1) + 200, len(full))
            content = full[start:end].strip()
            if len(content) > 5000:
                content = content[:5000] + "\n...(已截断)"
            results.append({
                "title": s.get("title", ""),
                "type": s.get("type", ""),
                "id": s.get("id", ""),
                "source": s.get("source", ""),
                "has_proof": s.get("has_proof", False),
                "has_formula": s.get("has_formula", False),
                "content": content,
            })
    return results


def _normalize_section_id(sid: str) -> str:
    """标准化 section_id：'第X章' / 罗马数字 / 'Chapter N' 全部转成纯字符串 id"""
    m = re.match(r"第([一二三四五六七八九十\d]+)章", sid)
    if m:
        return _CN_NUM_MAP.get(m.group(1), m.group(1))
    roman_upper = sid.upper()
    if roman_upper in _ROMAN_MAP:
        return _ROMAN_MAP[roman_upper]
    sid = re.sub(r"^[Cc][Hh][Aa][Pp][Tt][Ee][Rr]\s+", "", sid).strip()
    return sid


def find_section(section_id: str, source: str = "") -> List[Dict[str, Any]]:
    """精确查找章节内容"""
    if not RagState.structures:
        return []
    sid = _normalize_section_id(section_id)
    src_lower = source.lower().strip() if source else ""

    results: List[Dict[str, Any]] = []
    for s in RagState.structures:
        if s["type"] not in {"chapter", "section"}:
            continue
        if src_lower and src_lower not in s["source"].lower():
            continue
        if sid.lower() in s["id"].lower() or sid.lower() in s["title"].lower():
            full = RagState.documents.get(s["source"], "")
            start = s["start_char"]
            end = min(s.get("end_char", start + 1), len(full))
            content = full[start:end].strip()
            if len(content) > 8000:
                content = content[:8000] + "\n...(已截断)"
            results.append({
                "title": s.get("title", ""),
                "type": s.get("type", ""),
                "id": s.get("id", ""),
                "source": s.get("source", ""),
                "content": content,
            })
    return results


def list_structure(source: str = "") -> Dict[str, List[Dict[str, Any]]]:
    """列出所有结构，按 source 分组"""
    if not RagState.structures:
        return {}
    src_lower = source.lower().strip() if source else ""
    by_source: Dict[str, List[Dict[str, Any]]] = {}
    for s in RagState.structures:
        if src_lower and src_lower not in s["source"].lower():
            continue
        # Hide legacy decimal-table rows that were persisted before the
        # structure parser learned to distinguish them from section headings.
        if s.get("type") == "section" and str(s.get("id", "")).startswith("0."):
            continue
        by_source.setdefault(s["source"], []).append({
            "type": s.get("type", ""),
            "id": s.get("id", ""),
            "title": s.get("title", ""),
            "has_proof": s.get("has_proof", False),
            "has_formula": s.get("has_formula", False),
        })
    return by_source


def get_stats() -> Dict[str, Any]:
    """统计信息"""
    if not RagState.chunks:
        return {"empty": True, "documents": 0, "chunks": 0, "structures": 0}
    sources = set(c["metadata"].get("source", "?") for c in RagState.chunks)
    total_chars = sum(len(c["text"]) for c in RagState.chunks)
    type_counts = dict(Counter(s["type"] for s in RagState.structures))
    return {
        "empty": False,
        "documents": len(sources),
        "sources": sorted(sources),
        "chunks": len(RagState.chunks),
        "total_chars": total_chars,
        "structures": len(RagState.structures),
        "structure_types": type_counts,
    }


def get_chunk(chunk_id: int) -> Optional[Dict[str, Any]]:
    """按 ID 获取 chunk"""
    for c in RagState.chunks:
        if c["id"] == chunk_id:
            return c
    return None


# ============ 启动 ============
def initialize() -> None:
    """启动时调用：恢复持久化数据 + 构建 BM25"""
    _load_persisted()
    _rebuild_indexes()
    _log(f"启动完成: {len(RagState.chunks)} chunks, {len(RagState.documents)} 文档")
