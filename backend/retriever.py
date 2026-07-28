"""
混合检索器：Qdrant 向量 + BM25 + RRF 融合
- 召回阶段：取向量 topk * mult 和 BM25 topk * mult
- 融合阶段：Reciprocal Rank Fusion (RRF)
- 重排可选：留给上层（cross-encoder rerank 在 Phase 4 再加）
"""
from __future__ import annotations
import re
import sys
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional, Tuple

from rank_bm25 import BM25Okapi

from .config import COLLECTION_NAME, BM25_TOPK_MULT, DEFAULT_TOPK
from .embedder import embed_query
from .qdrant_store import get_qdrant
from .latex_norm import extract_formula_spans, latex_normalize

# 中文数字 → 阿拉伯
_CN = {
    "零": "0", "一": "1", "二": "2", "三": "3", "四": "4", "五": "5",
    "六": "6", "七": "7", "八": "8", "九": "9", "十": "10",
    "百": "100", "千": "1000",
}
_ROMAN = {
    "I": "1", "II": "2", "III": "3", "IV": "4", "V": "5",
    "VI": "6", "VII": "7", "VIII": "8", "IX": "9", "X": "10",
    "XI": "11", "XII": "12", "XIII": "13", "XIV": "14", "XV": "15",
    "XVI": "16", "XVII": "17", "XVIII": "18", "XIX": "19", "XX": "20",
}


def _log(msg: str) -> None:
    sys.stderr.write(f"[retriever] {msg}\n")
    sys.stderr.flush()


def tokenize(text: str) -> List[str]:
    """BM25 分词：英文按字母，中文按字，公式整段保留

    Phase 2 增强：
    - 用 latex_norm 的 extract_formula_spans 提取公式（覆盖更全）
    - 对公式内容做 Unicode 规范化版本作为额外 token
    """
    if not text:
        return []
    tokens: List[str] = []
    # 1) 抽出公式段：原样 + Unicode 化版本
    spans = extract_formula_spans(text)
    for typ, content in spans:
        # 原样作为 token
        tokens.append(content)
        # 规范化版本作为 token（让 BM25 命中 "Σ" 等符号）
        normalized = latex_normalize(content)
        if normalized != content:
            tokens.append(normalized)
    # 2) 剩余文本：英文按字母，中文按字
    rest = text
    for _, content in spans:
        rest = rest.replace(content, " ")
    for ch in rest:
        if ch.isascii() and ch.isalpha():
            tokens.append(ch.lower())
        elif not ch.isspace():
            tokens.append(ch)
    return tokens


@dataclass
class Hit:
    chunk_id: int
    text: str
    source: str
    chunk_index: int
    score: float
    method: str  # "vector" / "bm25" / "rrf"
    rrf_score: float = 0.0
    extra: Dict[str, Any] = field(default_factory=dict)


class HybridRetriever:
    """检索器：维护 BM25 索引 + 调用 Qdrant"""

    def __init__(self):
        self.bm25: Optional[BM25Okapi] = None
        self.corpus_tokens: List[List[str]] = []
        self.chunk_ids: List[int] = []  # BM25 索引位置 → 全局 chunk_id
        self.chunk_texts: List[str] = []
        self.chunk_meta: List[Dict[str, Any]] = []  # 包含 source, chunk_index, structures

    # ===== 索引管理 =====
    def build_bm25(self, chunks: List[Dict[str, Any]]) -> None:
        """从全量 chunks 重建 BM25 索引

        Phase 2 增强：BM25 token 包含公式可读版本（formula_text）
        """
        _log(f"构建 BM25 索引: {len(chunks)} 块")
        self.chunk_ids = [c["id"] for c in chunks]
        self.chunk_texts = [c["text"] for c in chunks]
        self.chunk_meta = [c.get("metadata", {}) for c in chunks]
        # tokenize(text + formula_text)  —— 公式部分权重更高
        self.corpus_tokens = [
            tokenize(c["text"] + "\n" + c.get("formula_text", ""))
            for c in chunks
        ]
        if self.corpus_tokens:
            self.bm25 = BM25Okapi(self.corpus_tokens)
        _log(f"BM25 索引完成: {len(self.corpus_tokens)} 块")

    # ===== 单路检索 =====
    def search_vector(self, query: str, topk: int) -> List[Hit]:
        q_emb = embed_query(query)
        raw = get_qdrant().search(
            collection_name=COLLECTION_NAME,
            query_vector=q_emb,
            limit=topk,
        )
        hits: List[Hit] = []
        for r in raw:
            payload = r.payload or {}
            hits.append(Hit(
                chunk_id=int(r.id),
                text=payload.get("text", ""),
                source=payload.get("source", ""),
                chunk_index=int(payload.get("chunk_index", 0)),
                score=float(r.score or 0.0),
                method="vector",
            ))
        return hits

    def search_bm25(self, query: str, topk: int) -> List[Hit]:
        if not self.bm25:
            return []
        qt = tokenize(query)
        if not qt:
            return []
        scores = self.bm25.get_scores(qt)
        # 取分数 > 0 的前 topk
        ranked = sorted(enumerate(scores), key=lambda x: x[1], reverse=True)[:topk]
        hits: List[Hit] = []
        for idx, s in ranked:
            if s <= 0:
                continue
            hits.append(Hit(
                chunk_id=self.chunk_ids[idx],
                text=self.chunk_texts[idx],
                source=self.chunk_meta[idx].get("source", ""),
                chunk_index=self.chunk_meta[idx].get("chunk_index", 0),
                score=float(s),
                method="bm25",
            ))
        return hits

    # ===== 融合 =====
    def rrf_fuse(self, vec_hits: List[Hit], bm25_hits: List[Hit], k: int = 60) -> List[Hit]:
        """Reciprocal Rank Fusion"""
        fused: Dict[int, Hit] = {}
        # 向量侧
        for rank, h in enumerate(vec_hits, 1):
            h.rrf_score = 1.0 / (k + rank)
            fused[h.chunk_id] = h
        # BM25 侧
        for rank, h in enumerate(bm25_hits, 1):
            rrf = 1.0 / (k + rank)
            if h.chunk_id in fused:
                fused[h.chunk_id].rrf_score += rrf
                fused[h.chunk_id].method = "rrf"
            else:
                h.rrf_score = rrf
                fused[h.chunk_id] = h
        return sorted(fused.values(), key=lambda x: x.rrf_score, reverse=True)

    # ===== 主入口 =====
    def search(self, query: str, topk: int = DEFAULT_TOPK,
               mode: str = "hybrid",
               expand: bool = True,
               rerank: bool = False) -> List[Hit]:
        """检索主入口

        Args:
            query: 查询字符串
            topk: 返回数量
            mode: 'hybrid' / 'vector' / 'bm25'
            expand: 是否对 query 做同义词扩展（多 query 合并）
            rerank: 是否在融合后做 cross-encoder rerank（需模型可用）

        Returns: List[Hit]，按最终分数降序
        """
        if not query.strip():
            return []
        topk = max(1, topk)
        k = topk * BM25_TOPK_MULT

        # Phase 2: 同义词扩展
        queries = [query]
        if expand:
            from .bilingual_terms import expand_query
            alts = expand_query(query)
            if alts:
                queries = alts

        # 多 query 检索 + 合并
        all_vec: List[Hit] = []
        all_bm25: List[Hit] = []
        seen: set = set()  # 避免同一 (query, chunk_id) 重复累计
        for q in queries:
            if mode in ("hybrid", "vector"):
                for h in self.search_vector(q, k):
                    key = (h.chunk_id,)
                    if key not in seen:
                        seen.add(key)
                        all_vec.append(h)
            if mode in ("hybrid", "bm25"):
                for h in self.search_bm25(q, k):
                    key = (h.chunk_id,)
                    if key not in seen:
                        seen.add(key)
                        all_bm25.append(h)

        # 截断到 k（每个 query 都可能产 k 个，但合并后可能更多；取前 k 即可）
        all_vec = all_vec[:k]
        all_bm25 = all_bm25[:k]

        # 融合
        if mode == "hybrid":
            fused = self.rrf_fuse(all_vec, all_bm25)
        elif mode == "vector":
            fused = all_vec
        else:
            fused = all_bm25

        # Phase 2: cross-encoder rerank
        if rerank and fused:
            from .reranker import rerank as do_rerank
            # 取出 (chunk_id, rrf_score, text) 交给 reranker
            candidates = [(h.chunk_id, h.rrf_score, h.text) for h in fused]
            reranked = do_rerank(query, candidates, top_k=topk)
            # 按 reranker 顺序重建 Hit 列表
            id_to_hit = {h.chunk_id: h for h in fused}
            fused = []
            for cid, score, _ in reranked:
                h = id_to_hit.get(cid)
                if h is None:
                    continue
                # 标记为 rerank
                h.method = h.method if h.method == "rrf" else h.method
                h.method = (h.method + "+rerank") if h.method else "rerank"
                h.rrf_score = score  # 用 rerank 分数
                fused.append(h)
        else:
            fused = fused[:topk]

        return fused
