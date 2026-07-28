#!/usr/bin/env python3
"""
RAG MCP Server v3 —— 结构化 PDF 知识库（数学·中英双语·罗马数字兼容）
  章节 / 定理精确定位 + 向量 / BM25 混合检索 + LLM 润色
  兼容：数学专著、教材、论文（英文 + 中文 + 罗马数字章节）

Cherry Studio 配置：
    命令: python
    参数: /完整路径/rag_mcp_server.py
"""

import json
import os
import re
import sys
import warnings
from collections import Counter
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

warnings.filterwarnings("ignore")

# ==================== 依赖 ====================
from mcp.server.fastmcp import FastMCP
from llama_index.core.schema import TextNode
from qdrant_client import QdrantClient
from qdrant_client.models import (
    PointStruct,
    VectorParams,
    Distance,
    Filter,
    FieldCondition,
    MatchText,
)
from rank_bm25 import BM25Okapi
from tqdm import tqdm

# ==================== 配置 ====================
DATA_DIR = Path(__file__).parent / "rag_data"
COLLECTION_NAME = "pdf_docs"
EMBED_DIM = 1024
CHUNK_SIZE = 800

DATA_DIR.mkdir(exist_ok=True)

# ==================== 全局变量 ====================
ALL_NODES: List[TextNode] = []
BM25_INDEX = None
CORPUS_TOKENS: List[List[str]] = []

DOC_TEXTS: Dict[str, str] = {}
DOC_STRUCTURES: List[Dict[str, Any]] = []

# ==================== Qdrant ====================
qdrant = QdrantClient(path=DATA_DIR / "qdrant_db")

if not qdrant.collection_exists(COLLECTION_NAME):
    qdrant.create_collection(
        collection_name=COLLECTION_NAME,
        vectors_config=VectorParams(size=EMBED_DIM, distance=Distance.COSINE),
    )


# ==================== 辅助 ====================
def log(msg: str) -> None:
    sys.stderr.write(f"[rag] {msg}\n")
    sys.stderr.flush()


def get_embedding(texts: List[str], batch_size: int = 50) -> List[List[float]]:
    import urllib.request

    all_embeddings: List[List[float]] = []
    total_batches = (len(texts) + batch_size - 1) // batch_size

    for i in tqdm(
        range(0, len(texts), batch_size),
        total=total_batches,
        desc="Embedding(批量)",
        unit="batch",
        file=sys.stderr,
    ):
        batch = texts[i : i + batch_size]
        data = json.dumps({"model": "bge-m3:latest", "input": batch}).encode()
        req = urllib.request.Request(
            "http://localhost:11434/api/embed",
            data=data,
            headers={"Content-Type": "application/json"},
        )
        try:
            with urllib.request.urlopen(req, timeout=120) as resp:
                result = json.loads(resp.read())
                batch_embs = result.get("embeddings", [])
                if not batch_embs and "embedding" in result:
                    batch_embs = [result["embedding"]]
                all_embeddings.extend(batch_embs)
        except Exception as e:
            log(f"  ⚠ batch {i // batch_size + 1}/{total_batches} 失败: {e}")
            for t in batch:
                try:
                    data2 = json.dumps(
                        {"model": "bge-m3:latest", "input": t}
                    ).encode()
                    req2 = urllib.request.Request(
                        "http://localhost:11434/api/embed",
                        data=data2,
                        headers={"Content-Type": "application/json"},
                    )
                    with urllib.request.urlopen(req2, timeout=30) as resp2:
                        r2 = json.loads(resp2.read())
                        all_embeddings.append(
                            r2.get("embeddings", [[0.0] * EMBED_DIM])[0]
                        )
                except Exception:
                    all_embeddings.append([0.0] * EMBED_DIM)
    return all_embeddings


def tokenize(text: str) -> List[str]:
    tokens: List[str] = []
    for ch in text:
        if ch.isascii() and ch.isalpha():
            tokens.append(ch.lower())
        elif not ch.isascii():
            tokens.append(ch)
    return tokens


def build_bm25() -> None:
    global BM25_INDEX, CORPUS_TOKENS
    log("构建 BM25 索引...")
    CORPUS_TOKENS = [
        tokenize(n.text)
        for n in tqdm(ALL_NODES, desc="BM25分词", unit="块", file=sys.stderr)
    ]
    if CORPUS_TOKENS:
        BM25_INDEX = BM25Okapi(CORPUS_TOKENS)
    log(f"BM25 索引完成 ({len(CORPUS_TOKENS)} 篇)")


# ==================== 中文数字转换 ====================
_CN_NUM_MAP = {
    "一": "1", "二": "2", "三": "3", "四": "4", "五": "5",
    "六": "6", "七": "7", "八": "8", "九": "9", "十": "10",
    "十一": "11", "十二": "12", "十三": "13", "十四": "14", "十五": "15",
    "十六": "16", "十七": "17", "十八": "18", "十九": "19", "二十": "20",
}


def _cn_to_arabic(s: str) -> str:
    return _CN_NUM_MAP.get(s, s)


# ==================== 罗马数字映射 ====================
_ROMAN_MAP = {
    "I": "1", "II": "2", "III": "3", "IV": "4", "V": "5",
    "VI": "6", "VII": "7", "VIII": "8", "IX": "9", "X": "10",
    "XI": "11", "XII": "12", "XIII": "13", "XIV": "14", "XV": "15",
    "XVI": "16", "XVII": "17", "XVIII": "18", "XIX": "19", "XX": "20",
}

# ==================== 结构解析引擎（中英双语·数学向·罗马数字） ====================

# ── 英文定理环境 ──
EN_THEOREM_TYPES = (
    "Theorem|Lemma|Proposition|Corollary|Definition|Remark|Example|"
    "Conjecture|Property|Notation|Assumption|Claim|Fact|Observation|"
    "Problem|Exercise|Question"
)

# ── 中文定理环境 ──
CN_THEOREM_TYPES = (
    "定理|引理|命题|推论|定义|注记|注|例|例题|猜想|性质|记号|假设|"
    "断言|事实|观察|问题|习题|问答"
)

# ── 中英合并 ──
ALL_THEOREM_TYPES = f"{EN_THEOREM_TYPES}|{CN_THEOREM_TYPES}"

# 定理正则（同时匹配中英文）
RE_THEOREM_LIKE = re.compile(
    r"(?:^|\n)\s*"
    rf"({ALL_THEOREM_TYPES})"
    r"\s*"
    r"(\d+(?:\.\d+)*)"
    r"(?:\.?\s*\(?([^\n]{0,120}?)\)?)?"
    r"(?:\.?\s*\n)",
    re.IGNORECASE,
)

# ── 非结构关键词（避免误匹配）──
SKIP_KEYWORDS = re.compile(
    r"^(Preface|Introduction|Notations|Contents|"
    r"Appendix|Appendices|Bibliography|References|Index|Part|"
    r"前言|引言|符号|目录|附录|参考文献|索引|部分)\b",
    re.IGNORECASE,
)


def extract_structures(full_text: str, source: str) -> List[Dict[str, Any]]:
    """
    从全文提取结构索引（中英双语·数学文献·罗马数字章节）
    """
    structures: List[Dict[str, Any]] = []

    # ============================================================
    # Step 0: 预处理 —— 合并跨行标题（仅章标题，不碰节/定理）
    # ============================================================
    lines = full_text.split("\n")
    merged_lines = []
    i = 0
    while i < len(lines):
        line = lines[i]
        stripped = line.strip()

        # 仅章级别标题才合并跨行
        is_chapter_start = (
            re.match(r"^\d{1,2}\s+[A-Z]", stripped)
            or re.match(r"^Chapter\s+\d+", stripped, re.IGNORECASE)
            or re.match(r"^(?:X{0,3})(?:IX|IV|V?I{0,3})\s+[A-Z]", stripped)
            or re.match(r"^第[一二三四五六七八九十\d]+章", stripped)
        )
        if is_chapter_start and not re.search(r"\b\d{1,4}\s*$", stripped):
            while i + 1 < len(lines):
                nxt = lines[i + 1].strip()
                if (
                    nxt
                    and not re.match(r"^\d+(?:\.\d+)+\s", nxt)
                    and not re.match(r"^\d{1,4}$", nxt)
                    and not re.match(r"^Chapter\s+\d+", nxt, re.IGNORECASE)
                    and not re.match(r"^(?:X{0,3})(?:IX|IV|V?I{0,3})\s+[A-Z]", nxt)
                    and not re.match(r"^第[一二三四五六七八九十\d]+章", nxt)
                    and not re.match(rf"^({ALL_THEOREM_TYPES})\s", nxt, re.IGNORECASE)
                    and not SKIP_KEYWORDS.match(nxt)
                ):
                    line = line.rstrip() + " " + nxt
                    i += 1
                else:
                    break
        merged_lines.append(line)
        i += 1

    fixed_text = "\n".join(merged_lines)

    # 修复 PDF 页码粘连
    fixed_text = re.sub(r"(\d)(\d+\.\d+)", r"\1\n\2", fixed_text)

    # ============================================================
    # Step 1: Chapter（四策略，B 权威覆盖 C，去重）
    # ============================================================
    seen_chapters: Dict[str, Dict[str, Any]] = {}

    # A: 罗马数字 + 大写标题
    for m in re.finditer(
        r"(?:^|\n)\s*((?:X{0,3})(?:IX|IV|V?I{0,3}))\s+([A-Z][^\n]{5,200}?)(?:\s+(\d{1,4}))?\s*\n",
        fixed_text,
        re.MULTILINE,
    ):
        roman = m.group(1).strip()
        title_text = m.group(2).strip()
        if SKIP_KEYWORDS.match(title_text):
            continue
        if len(roman) == 1 and len(title_text) < 8:
            continue
        num = _ROMAN_MAP.get(roman.upper())
        if not num:
            continue
        title = f"{roman} {title_text}"
        s = {
            "source": source, "type": "chapter", "id": num, "title": title,
            "start_char": m.start(), "end_char": m.end(),
        }
        if num not in seen_chapters or len(title) > len(seen_chapters[num]["title"]):
            seen_chapters[num] = s

    # B: "Chapter N Title"（权威，直接覆盖）
    for m in re.finditer(
        r"(?:^|\n)\s*Chapter\s+(\d{1,2})\s+([^\n]{5,200}?)(?:\s+\d{1,4})?\s*\n",
        fixed_text,
        re.IGNORECASE | re.MULTILINE,
    ):
        num = m.group(1)
        title_text = m.group(2).strip()
        if SKIP_KEYWORDS.match(title_text):
            continue
        title = f"Chapter {num} {title_text}"
        seen_chapters[num] = {
            "source": source, "type": "chapter", "id": num, "title": title,
            "start_char": m.start(), "end_char": m.end(),
        }

    # C: 纯数字 + 标题 + 页码（补漏，B 已有则跳过）
    for m in re.finditer(
        r"(?:^|\n)\s*(\d{1,2})\s+([A-Z][^\n]{5,200}?)\s+(\d{1,4})\s*\n",
        fixed_text,
        re.MULTILINE,
    ):
        num = m.group(1)
        if num in seen_chapters:
            continue
        title_text = m.group(2).strip()
        if SKIP_KEYWORDS.match(title_text):
            continue
        title = f"{num} {title_text}"
        seen_chapters[num] = {
            "source": source, "type": "chapter", "id": num, "title": title,
            "start_char": m.start(), "end_char": m.end(),
        }

    # D: 中文 "第X章"
    for m in re.finditer(
        r"(?:^|\n)\s*第([一二三四五六七八九十\d]{1,3})章\s*([^\n]{3,120}?)(?:\s+\d{1,4})?\s*\n",
        fixed_text,
        re.MULTILINE,
    ):
        raw_num = m.group(1).strip()
        num = _cn_to_arabic(raw_num)
        title_text = m.group(2).strip()
        if SKIP_KEYWORDS.match(title_text):
            continue
        title = f"第{raw_num}章 {title_text}"
        s = {
            "source": source, "type": "chapter", "id": num, "title": title,
            "start_char": m.start(), "end_char": m.end(),
        }
        if num not in seen_chapters or len(title) > len(seen_chapters[num]["title"]):
            seen_chapters[num] = s

    structures.extend(seen_chapters.values())
    if seen_chapters:
        log(f"   📘 Chapter: {sorted(seen_chapters.keys(), key=lambda k: int(k) if k.isdigit() else 0)}")

    # ============================================================
    # Step 2: Section / Subsection
    # ============================================================
    for m in re.finditer(
        r"(?:^|\n)\s*(\d+(?:\.\d+)+)\s+([^\n]{3,120}?)(?:\s+\d{1,4})?\s*\n",
        fixed_text,
        re.MULTILINE,
    ):
        sec_id = m.group(1).strip()
        sec_title = m.group(2).strip()
        if len(sec_id) <= 2:
            continue
        if SKIP_KEYWORDS.match(sec_title):
            continue
        structures.append({
            "source": source, "type": "section", "id": sec_id,
            "title": f"{sec_id} {sec_title}",
            "start_char": m.start(), "end_char": m.end(),
        })

    # 论文顶层节: "N. Title"
    for m in re.finditer(
        r"(?:^|\n)\s*(\d{1,2})\.\s+([A-Z\u4e00-\u9fff][^\n]{5,120}?)(?:\s+\d{1,4})?\s*\n",
        fixed_text,
        re.MULTILINE,
    ):
        sec_id = m.group(1).strip()
        sec_title = m.group(2).strip()
        if SKIP_KEYWORDS.match(sec_title):
            continue
        if sec_id in seen_chapters:
            continue
        structures.append({
            "source": source, "type": "section", "id": sec_id,
            "title": f"{sec_id}. {sec_title}",
            "start_char": m.start(), "end_char": m.end(),
        })

    # ============================================================
    # Step 3: Theorem / Lemma / Definition 等（中英文）
    # ============================================================
    cn_to_en = {
        "定理": "theorem", "引理": "lemma", "命题": "proposition",
        "推论": "corollary", "定义": "definition", "注记": "remark",
        "注": "remark", "例": "example", "例题": "example",
        "猜想": "conjecture", "性质": "property", "记号": "notation",
        "假设": "assumption", "断言": "claim", "事实": "fact",
        "观察": "observation", "问题": "problem", "习题": "exercise",
        "问答": "question",
    }

    for m in RE_THEOREM_LIKE.finditer(fixed_text):
        env_type = m.group(1).strip()
        env_id = m.group(2).strip()
        env_desc = (m.group(3) or "").strip()

        norm_type = cn_to_en.get(env_type, env_type.lower())

        title = f"{env_type} {env_id}"
        if env_desc:
            title += f" ({env_desc})"

        structures.append({
            "source": source, "type": norm_type, "id": env_id,
            "title": title,
            "start_char": m.start(), "end_char": m.end(),
        })

    structures.sort(key=lambda s: s["start_char"])
    return structures


def merge_adjacent_structures(
    structures: List[Dict[str, Any]], full_text_len: int
) -> List[Dict[str, Any]]:
    for i, s in enumerate(structures):
        if i + 1 < len(structures):
            s["end_char"] = structures[i + 1]["start_char"]
        else:
            s["end_char"] = full_text_len
    return structures


# ==================== 持久化 ====================
def _save_nodes() -> None:
    try:
        with open(DATA_DIR / "nodes.json", "w", encoding="utf-8") as f:
            json.dump(
                [{"text": n.text, "metadata": n.metadata} for n in ALL_NODES],
                f,
                ensure_ascii=False,
            )
    except Exception as e:
        log(f"保存 nodes 失败: {e}")


def _save_full_texts() -> None:
    try:
        with open(DATA_DIR / "full_texts.json", "w", encoding="utf-8") as f:
            json.dump(DOC_TEXTS, f, ensure_ascii=False)
    except Exception as e:
        log(f"保存 full_texts 失败: {e}")


def _save_structures() -> None:
    try:
        with open(DATA_DIR / "structures.json", "w", encoding="utf-8") as f:
            json.dump(DOC_STRUCTURES, f, ensure_ascii=False)
    except Exception as e:
        log(f"保存 structures 失败: {e}")


def _load_persisted() -> None:
    global ALL_NODES, DOC_TEXTS, DOC_STRUCTURES

    nodes_file = DATA_DIR / "nodes.json"
    if nodes_file.exists():
        with open(nodes_file, "r", encoding="utf-8") as f:
            saved = json.load(f)
            ALL_NODES = [
                TextNode(text=s["text"], metadata=s["metadata"]) for s in saved
            ]
        log(f"从磁盘加载了 {len(ALL_NODES)} 个节点")

    full_texts_file = DATA_DIR / "full_texts.json"
    if full_texts_file.exists():
        with open(full_texts_file, "r", encoding="utf-8") as f:
            DOC_TEXTS = json.load(f)
        log(f"从磁盘加载了 {len(DOC_TEXTS)} 篇全文")

    structures_file = DATA_DIR / "structures.json"
    if structures_file.exists():
        with open(structures_file, "r", encoding="utf-8") as f:
            DOC_STRUCTURES = json.load(f)
        log(f"从磁盘加载了 {len(DOC_STRUCTURES)} 条结构索引")


# ==================== MCP Server ====================
mcp = FastMCP("RAG PDF 知识库 (数学·中英双语·罗马数字)")


# ---------- 导入 PDF ----------
@mcp.tool()
def rag_ingest_pdf(pdf_path: str = "") -> str:
    """
    导入 PDF 文件到知识库，自动提取章节和定理结构（中英双语·数学文献·罗马数字）
    :param pdf_path: PDF 文件的完整路径
    """
    if not pdf_path:
        return "❌ 请提供 pdf_path 参数"

    p = Path(pdf_path)
    if not p.exists():
        return f"❌ 文件不存在: {pdf_path}"

    try:
        from PyPDF2 import PdfReader
    except ImportError:
        return "❌ 请安装 PyPDF2: pip install PyPDF2"

    source = p.name
    log(f"📄 开始解析: {source}")

    reader = PdfReader(str(p))
    total_pages = len(reader.pages)
    log(f"   共 {total_pages} 页")

    full = ""
    for i in tqdm(range(total_pages), desc="解析PDF", unit="页", file=sys.stderr):
        text = reader.pages[i].extract_text()
        if text:
            full += text + "\n"

    if not full.strip():
        return "❌ PDF 无法提取文字（可能是扫描版图片）"

    global ALL_NODES, DOC_TEXTS, DOC_STRUCTURES
    _remove_source(source)

    # 结构提取
    log("🔍 提取结构（章节/定理/定义...）")
    structures = extract_structures(full, source)
    structures = merge_adjacent_structures(structures, len(full))
    log(f"   检测到 {len(structures)} 个结构单元")
    type_counts = Counter(s["type"] for s in structures)
    for t, c in sorted(type_counts.items()):
        log(f"     {t}: {c}")

    # 智能分块
    log(f"📦 按结构边界分块 (max {CHUNK_SIZE} 字符)...")
    new_nodes = _smart_chunk(full, source, structures)
    log(f"   切分为 {len(new_nodes)} 个文本块")

    # Embed
    texts = [n.text for n in new_nodes]
    log(f"🧮 批量向量化 {len(texts)} 个文本块...")
    embs = get_embedding(texts)
    log("✅ 向量化完成")

    # Qdrant
    log("💾 写入 Qdrant 数据库...")
    points = []
    start_id = len(ALL_NODES)
    for ei, (node, emb) in enumerate(
        tqdm(
            zip(new_nodes, embs),
            total=len(new_nodes),
            desc="写入Qdrant",
            unit="条",
            file=sys.stderr,
        )
    ):
        nid = start_id + ei
        points.append(
            PointStruct(
                id=nid,
                vector=emb,
                payload={
                    "text": node.text,
                    "source": node.metadata.get("source", ""),
                    "chunk_index": node.metadata.get("chunk_index", 0),
                    "structures": node.metadata.get("structures", []),
                },
            )
        )

    if points:
        qdrant.upsert(collection_name=COLLECTION_NAME, points=points)

    ALL_NODES.extend(new_nodes)
    DOC_TEXTS[source] = full
    DOC_STRUCTURES.extend(structures)

    build_bm25()
    _save_nodes()
    _save_full_texts()
    _save_structures()

    out = (
        f"✅ 导入成功！{source}\n"
        f"   文本块: {len(new_nodes)}\n"
        f"   总计: {len(ALL_NODES)} 块\n"
        f"   结构: {len(structures)} 个 ("
    )
    parts = [f"{c} {t}" for t, c in sorted(type_counts.items())]
    out += ", ".join(parts) + ")"
    return out


def _smart_chunk(
    full_text: str, source: str, structures: List[Dict[str, Any]]
) -> List[TextNode]:
    """按结构边界智能分块"""
    boundaries = {0, len(full_text)}
    for s in structures:
        boundaries.add(s["start_char"])
        boundaries.add(min(s.get("end_char", s["start_char"] + 1), len(full_text)))
    for i in range(CHUNK_SIZE, len(full_text), CHUNK_SIZE):
        boundaries.add(i)

    boundaries = sorted(boundaries)
    chunks: List[Tuple[int, int]] = []
    i = 0
    while i < len(boundaries) - 1:
        start = boundaries[i]
        j = i + 1
        while j < len(boundaries) and boundaries[j] - start < CHUNK_SIZE:
            j += 1
        end = boundaries[j - 1] if j < len(boundaries) else boundaries[-1]
        if end > start:
            chunks.append((start, end))
        i = j - 1 if j > i + 1 else i + 1

    chunks = sorted(set(chunks))
    nodes = []
    for ci, (s, e) in enumerate(chunks):
        chunk_text = full_text[s:e].strip()
        if not chunk_text:
            continue
        contained = []
        for st in structures:
            if st["start_char"] >= s and st["start_char"] < e:
                contained.append({
                    "type": st["type"],
                    "id": st["id"],
                    "title": st["title"],
                })
        nodes.append(
            TextNode(
                text=chunk_text,
                metadata={
                    "source": source,
                    "chunk_index": ci,
                    "char_start": s,
                    "char_end": e,
                    "structures": json.dumps(contained, ensure_ascii=False),
                },
            )
        )
    return nodes


def _remove_source(source: str) -> None:
    global ALL_NODES, DOC_TEXTS, DOC_STRUCTURES
    if source in DOC_TEXTS:
        log(f"⚠ 检测到已存在 {source}，先清除旧数据...")
        before = len(ALL_NODES)
        ALL_NODES = [n for n in ALL_NODES if n.metadata.get("source") != source]
        log(f"   已清除 {before - len(ALL_NODES)} 个节点")
        try:
            qdrant.delete(
                collection_name=COLLECTION_NAME,
                points_selector=Filter(
                    must=[FieldCondition(key="source", match=MatchText(text=source))]
                ),
            )
        except Exception as e:
            log(f"   Qdrant 删除异常: {e}")
        del DOC_TEXTS[source]
        DOC_STRUCTURES = [s for s in DOC_STRUCTURES if s["source"] != source]


# ---------- 检索 ----------
@mcp.tool()
def rag_search(query: str = "", top_k: int = 5, mode: str = "hybrid") -> str:
    """
    语义 / 关键词检索知识库
    :param query: 搜索查询
    :param top_k: 返回数量 (默认 5)
    :param mode: 'hybrid'(混合), 'vector'(向量), 'bm25'(关键词)
    """
    if not query.strip():
        return "❌ 请提供 query 参数"
    if not ALL_NODES:
        return "📭 知识库为空，请先用 rag_ingest_pdf 导入 PDF"

    top_k = min(top_k, len(ALL_NODES))
    results: List[Dict[str, Any]] = []

    if mode in ("hybrid", "vector"):
        q_emb = get_embedding([query])[0]
        vr = qdrant.search(
            collection_name=COLLECTION_NAME,
            query_vector=q_emb,
            limit=top_k * 2,
        )
        for r in vr:
            results.append({
                "text": r.payload["text"],
                "score": r.score,
                "source": r.payload.get("source", ""),
                "method": "vector",
            })

    if mode in ("hybrid", "bm25") and BM25_INDEX:
        qt = tokenize(query)
        scores = BM25_INDEX.get_scores(qt)
        ranked = sorted(enumerate(scores), key=lambda x: x[1], reverse=True)[: top_k * 2]
        for idx, score in ranked:
            if score <= 0:
                continue
            results.append({
                "text": ALL_NODES[idx].text,
                "score": float(score),
                "source": ALL_NODES[idx].metadata.get("source", ""),
                "method": "bm25",
            })

    seen: set = set()
    dedup: List[Dict[str, Any]] = []
    for r in sorted(results, key=lambda x: x["score"], reverse=True):
        key = r["text"][:80]
        if key not in seen:
            seen.add(key)
            dedup.append(r)
    dedup = dedup[:top_k]

    if not dedup:
        return f"🔍 未找到与「{query}」相关的内容"

    out_lines = [f"📚 检索结果 ({len(dedup)} 条)：「{query}」\n"]
    for i, r in enumerate(dedup, 1):
        out_lines.append(f"---\n[{i}] [{r['method']}] {r['text'][:400]}")
    return "\n".join(out_lines)


# ---------- 精确查找 ----------
_THEOREM_PREFIXES = [
    "Theorem", "Lemma", "Proposition", "Corollary", "Definition",
    "Remark", "Example", "Conjecture", "Property", "Notation", "Assumption",
    "Claim", "Fact", "Observation", "Problem", "Exercise", "Question",
    "定理", "引理", "命题", "推论", "定义", "注记", "注", "例", "例题",
    "猜想", "性质", "记号", "假设", "断言", "事实", "观察", "问题", "习题", "问答",
]


@mcp.tool()
def rag_find_theorem(theorem_id: str = "", source: str = "") -> str:
    """
    精确查找定理/引理/定义/命题的完整内容（中英文）
    :param theorem_id: 如 "2.1.3" / "Theorem 2.1.3" / "定理 2.1.3" / "引理1.2"
    :param source: 可选，指定 PDF 文件名（模糊匹配）
    """
    if not theorem_id.strip():
        return "❌ 请提供 theorem_id，如 '2.1.3'、'定理 2.1.3'、'Lemma 1.2'"

    if not DOC_STRUCTURES:
        return "📭 暂无结构数据。请重新导入 PDF。"

    tid = theorem_id.strip()
    type_filter = ""
    for prefix in _THEOREM_PREFIXES:
        if tid.lower().startswith(prefix.lower()):
            type_filter = prefix.lower()
            tid = tid[len(prefix):].strip()
            break

    cn_en_map = {
        "定理": "theorem", "引理": "lemma", "命题": "proposition",
        "推论": "corollary", "定义": "definition", "注记": "remark",
        "注": "remark", "例": "example", "例题": "example",
        "猜想": "conjecture", "性质": "property", "记号": "notation",
        "假设": "assumption", "断言": "claim", "事实": "fact",
        "观察": "observation", "问题": "problem", "习题": "exercise",
        "问答": "question",
    }
    if type_filter in cn_en_map:
        type_filter = cn_en_map[type_filter]

    valid_types = set(cn_en_map.values()) | {
        "theorem", "lemma", "proposition", "corollary", "definition",
        "remark", "example", "conjecture", "property", "notation", "assumption",
        "claim", "fact", "observation", "problem", "exercise", "question",
    }

    matches = []
    source_lower = source.lower().strip() if source else ""
    for s in DOC_STRUCTURES:
        if s["type"] not in valid_types:
            continue
        if type_filter and s["type"] != type_filter:
            continue
        if source_lower and source_lower not in s["source"].lower():
            continue
        if s["id"] == tid:
            matches.append(s)

    if not matches:
        hint = f" 类型={type_filter}" if type_filter else ""
        return f"🔍 未找到 {theorem_id}{hint}。用 rag_list_structure 查看所有结构。"

    out_lines = []
    for mi, m in enumerate(matches):
        full = DOC_TEXTS.get(m["source"], "")
        if not full:
            continue
        start = m["start_char"]
        end = len(full)
        for s2 in DOC_STRUCTURES:
            if s2["source"] == m["source"] and s2["start_char"] > start:
                end = s2["start_char"]
                break
        end = min(end + 200, len(full))
        content = full[start:end].strip()
        if len(content) > 5000:
            content = content[:5000] + "\n...(内容过长，已截断)"

        out_lines.append(f"📖 {m['title']}  —  {m['source']}")
        out_lines.append("─" * 50)
        out_lines.append(content)
        if mi < len(matches) - 1:
            out_lines.append("")
    return "\n".join(out_lines)


@mcp.tool()
def rag_find_section(section_id: str = "", source: str = "") -> str:
    """
    精确查找某章节的完整内容（中英文·罗马数字）
    :param section_id: 如 "Chapter 1" / "第一章" / "2.1" / "3.2.1" / "IV"
    :param source: 可选，指定 PDF 文件名（模糊匹配）
    """
    if not section_id.strip():
        return "❌ 请提供 section_id，如 'Chapter 1'、'第一章'、'2.1'、'IV'"

    if not DOC_STRUCTURES:
        return "📭 暂无结构数据。"

    sid = section_id.strip()
    source_lower = source.lower().strip() if source else ""

    cn_chapter_m = re.match(r"第([一二三四五六七八九十\d]+)章", sid)
    if cn_chapter_m:
        sid = _cn_to_arabic(cn_chapter_m.group(1))

    roman_upper = sid.upper()
    if roman_upper in _ROMAN_MAP:
        sid = _ROMAN_MAP[roman_upper]

    sid = re.sub(r"^[Cc][Hh][Aa][Pp][Tt][Ee][Rr]\s+", "", sid).strip()

    matches = []
    for s in DOC_STRUCTURES:
        if s["type"] not in {"chapter", "section"}:
            continue
        if source_lower and source_lower not in s["source"].lower():
            continue
        if sid.lower() in s["id"].lower() or sid.lower() in s["title"].lower():
            matches.append(s)

    if not matches:
        return f"🔍 未找到章节「{section_id}」。用 rag_list_structure 查看所有结构。"

    out_lines = []
    for mi, m in enumerate(matches):
        full = DOC_TEXTS.get(m["source"], "")
        if not full:
            continue
        start = m["start_char"]
        end = len(full)
        for s2 in DOC_STRUCTURES:
            if s2["source"] == m["source"] and s2["start_char"] > start:
                end = s2["start_char"]
                break
        content = full[start:end].strip()
        if len(content) > 8000:
            content = content[:8000] + "\n...(内容过长，已截断)"

        out_lines.append(f"📘 {m['title']}  —  {m['source']}")
        out_lines.append("─" * 50)
        out_lines.append(content)
        if mi < len(matches) - 1:
            out_lines.append("")
    return "\n".join(out_lines)


@mcp.tool()
def rag_list_structure(source: str = "") -> str:
    """
    列出文档的完整结构（章节 + 定理 + 定义等）
    :param source: 可选，指定 PDF 文件名（模糊匹配）
    """
    if not DOC_STRUCTURES:
        return "📭 暂无结构数据。"

    source_lower = source.lower().strip() if source else ""
    filtered = DOC_STRUCTURES
    if source_lower:
        filtered = [s for s in DOC_STRUCTURES if source_lower in s["source"].lower()]

    if not filtered:
        return f"📭 未找到匹配「{source}」的结构数据"

    by_source: Dict[str, List[Dict]] = {}
    for s in filtered:
        by_source.setdefault(s["source"], []).append(s)

    icons = {
        "chapter": "📘", "section": "📗",
        "theorem": "📐", "lemma": "📏", "proposition": "📎",
        "corollary": "📌", "definition": "📝", "remark": "💬",
        "example": "📋", "conjecture": "❓", "property": "🔖",
        "notation": "🏷️", "assumption": "⚙️", "claim": "💡",
        "fact": "✅", "observation": "👁️", "problem": "❓",
        "exercise": "✏️", "question": "❔",
    }

    out_lines = []
    for src, structs in by_source.items():
        out_lines.append(f"📄 {src}  —  {len(structs)} 个结构单元")
        out_lines.append("─" * 50)
        for s in structs:
            icon = icons.get(s["type"], "•")
            out_lines.append(f"  {icon} [{s['type']}] {s['title']}")
        out_lines.append("")
    return "\n".join(out_lines)


# ---------- 对话 ----------
@mcp.tool()
def rag_chat(query: str = "", top_k: int = 5, mode: str = "hybrid") -> str:
    """
    检索 + LLM 润色回答 (需要本地 Ollama)
    :param query: 你的问题
    :param top_k: 检索多少块
    :param mode: hybrid / vector / bm25
    """
    if not query.strip():
        return "❌ 请提供 query 参数"

    hits = ""
    m = re.search(
        rf"({'|'.join(_THEOREM_PREFIXES)})\s*(\d+(?:\.\d+)*)",
        query,
        re.IGNORECASE,
    )
    if m:
        exact = rag_find_theorem(theorem_id=m.group(0))
        if not exact.startswith("📭") and not exact.startswith("🔍"):
            hits = exact

    if not hits:
        hits = rag_search(query=query, top_k=top_k, mode=mode)

    if hits.startswith("📭") or hits.startswith("🔍"):
        return hits

    import urllib.request

    prompt = f"""你是一个数学知识助手。基于以下检索结果回答用户问题。如果检索结果不足以回答，请如实说明。

检索结果：
{hits}

用户问题：{query}

请用中文回答："""

    data = json.dumps({
        "model": "qwen2.5:latest",
        "prompt": prompt,
        "stream": False,
        "options": {"temperature": 0.3},
    }).encode()

    req = urllib.request.Request(
        "http://localhost:11434/api/generations",
        data=data,
        headers={"Content-Type": "application/json"},
    )

    try:
        with urllib.request.urlopen(req, timeout=60) as resp:
            answer = json.loads(resp.read())["response"]
    except Exception as e:
        return f"🤖 LLM 调用失败 ({e})\n\n原始检索结果:\n{hits}"

    return f"🤖 {answer.strip()}\n\n---\n📎 来源:\n{hits}"


# ---------- 统计 ----------
@mcp.tool()
def rag_stats() -> str:
    """查看知识库统计信息"""
    if not ALL_NODES:
        return "📭 知识库为空"

    sources = set(n.metadata.get("source", "?") for n in ALL_NODES)
    total_chars = sum(len(n.text) for n in ALL_NODES)

    lines = [
        "📊 知识库统计",
        f"   文档数: {len(sources)}",
        f"   文本块: {len(ALL_NODES)}",
        f"   总字符: {total_chars:,}",
    ]
    if DOC_STRUCTURES:
        type_counts = Counter(s["type"] for s in DOC_STRUCTURES)
        lines.append(f"   结构数: {len(DOC_STRUCTURES)}")
        for t, c in sorted(type_counts.items()):
            lines.append(f"     {t}: {c}")
    lines.append(f"   来源: {', '.join(sorted(sources))}")
    return "\n".join(lines)


@mcp.tool()
def rag_list_sources() -> str:
    """列出已导入的 PDF 文件"""
    if not ALL_NODES:
        return "📭 暂无文档"
    cnt = Counter(n.metadata.get("source", "?") for n in ALL_NODES)
    lines = [f"📄 {src} — {n} 块" for src, n in cnt.most_common()]
    return "\n".join(lines)


# ==================== 启动 ====================
if __name__ == "__main__":
    import signal

    def cleanup():
        try:
            qdrant.close()
        except Exception:
            pass
        sys.stderr.write("[rag] 已释放数据库锁\n")

    signal.signal(signal.SIGTERM, lambda *a: (cleanup(), sys.exit(0)))
    signal.signal(signal.SIGINT, lambda *a: (cleanup(), sys.exit(0)))

    _load_persisted()
    build_bm25()
    log("MCP Server v3 启动 (stdio 模式 · 数学·中英双语·罗马数字)")
    sys.stderr.flush()

    try:
        mcp.run(transport="stdio")
    finally:
        cleanup()
