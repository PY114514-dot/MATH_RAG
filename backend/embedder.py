"""
Embedding client: Ollama bge-m3
- 失败时重试 → 抛出异常（不再写零向量）
- 批量大小从配置读取
"""
from __future__ import annotations
import json
import sys
import time
import urllib.request
import urllib.error
from typing import List

from .config import OLLAMA_BASE, EMBED_MODEL, EMBED_BATCH, EMBED_TIMEOUT, EMBED_DIM


def _log(msg: str) -> None:
    sys.stderr.write(f"[embed] {msg}\n")
    sys.stderr.flush()


def _embed_once(texts: List[str], timeout: int) -> List[List[float]]:
    """单次 HTTP 调用 Ollama /api/embed"""
    data = json.dumps({"model": EMBED_MODEL, "input": texts}).encode("utf-8")
    req = urllib.request.Request(
        f"{OLLAMA_BASE}/api/embed",
        data=data,
        headers={"Content-Type": "application/json"},
    )
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        result = json.loads(resp.read())
        embs = result.get("embeddings", [])
        if not embs:
            raise RuntimeError(f"Ollama 返回空 embeddings: {result}")
        return embs


def embed_texts(texts: List[str], batch_size: int | None = None,
                max_retries: int = 3) -> List[List[float]]:
    """批量向量化入口"""
    if not texts:
        return []

    bs = batch_size or EMBED_BATCH
    all_embs: List[List[float]] = []
    n_batches = (len(texts) + bs - 1) // bs

    for i in range(0, len(texts), bs):
        batch = texts[i: i + bs]
        batch_idx = i // bs + 1
        embs: List[List[float]] = []
        last_err: Exception | None = None

        for attempt in range(max_retries):
            try:
                embs = _embed_once(batch, EMBED_TIMEOUT)
                break
            except (urllib.error.URLError, urllib.error.HTTPError, TimeoutError, OSError) as e:
                last_err = e
                if attempt < max_retries - 1:
                    _log(f"  batch {batch_idx}/{n_batches} 重试 {attempt+1}/{max_retries}: {e}")
                    time.sleep(2 ** attempt)
            except Exception as e:
                last_err = e
                if attempt < max_retries - 1:
                    _log(f"  batch {batch_idx}/{n_batches} 重试 {attempt+1}/{max_retries}: {e}")
                    time.sleep(2 ** attempt)

        if not embs:
            # 全部重试失败 —— 抛错让上层决定是否回滚
            raise RuntimeError(
                f"Embedding 失败且已重试 {max_retries} 次 (batch {batch_idx}/{n_batches}): {last_err}"
            )

        # 维度校验
        for j, e in enumerate(embs):
            if len(e) != EMBED_DIM:
                raise RuntimeError(
                    f"Embedding 维度异常: 期望 {EMBED_DIM}, 实际 {len(e)} "
                    f"(batch {batch_idx}, item {j})"
                )

        all_embs.extend(embs)
        if batch_idx % 5 == 0 or batch_idx == n_batches:
            _log(f"  已向量化 {batch_idx}/{n_batches} 批")

    return all_embs


def embed_query(text: str) -> List[float]:
    """单条 query 向量化（包装批量入口）"""
    return embed_texts([text], batch_size=1)[0]
