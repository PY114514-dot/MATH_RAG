"""
Cross-encoder 重排序（可选增强）
- 默认不启用（避免冷启动时被 sentence-transformers 下载阻塞）
- 启用方式：环境变量 RERANK_ENABLED=1 + 安装 sentence-transformers
- 模型：默认 BAAI/bge-reranker-v2-m3（中文 + 多语种友好）
- 失败优雅降级：模型加载失败 → 直接返回原结果

性能参考（CPU）：
- ~500 文档/秒（BGE-reranker-base）
- ~1500 文档/秒（BGE-reranker-large）
"""
from __future__ import annotations
import os
import sys
import time
from pathlib import Path
from typing import List, Optional, Tuple

# 兼容直接 python backend/reranker.py 运行
if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
    from backend.config import DATA_DIR
else:
    from .config import DATA_DIR

# 默认不启用；可通过环境变量 RERANK_ENABLED=1 打开
RERANK_ENABLED = os.environ.get("RERANK_ENABLED", "0") == "1"
RERANK_MODEL = os.environ.get("RERANK_MODEL", "BAAI/bge-reranker-v2-m3")
# 模型缓存到 data/reranker_cache
RERANK_CACHE = os.environ.get("RERANK_CACHE", str(DATA_DIR / "reranker_cache"))

# 状态
_reranker = None
_rerank_load_attempted = False
_rerank_load_error: Optional[str] = None


def _log(msg: str) -> None:
    sys.stderr.write(f"[rerank] {msg}\n")
    sys.stderr.flush()


def is_available() -> bool:
    """是否可用（已启用 + 模型已加载成功）"""
    return RERANK_ENABLED and _reranker is not None


def status() -> dict:
    """返回 rerank 状态（供 /api/health 展示）"""
    return {
        "enabled": RERANK_ENABLED,
        "model": RERANK_MODEL,
        "loaded": _reranker is not None,
        "load_error": _rerank_load_error,
    }


def _try_load_model() -> bool:
    """尝试加载模型（只尝试一次，失败后不再重试）"""
    global _reranker, _rerank_load_attempted, _rerank_load_error

    if _rerank_load_attempted:
        return _reranker is not None
    _rerank_load_attempted = True

    if not RERANK_ENABLED:
        _rerank_load_error = "rerank 未启用（设 RERANK_ENABLED=1 开启）"
        return False

    try:
        _log(f"加载 rerank 模型: {RERANK_MODEL}")
        from sentence_transformers import CrossEncoder
        os.makedirs(RERANK_CACHE, exist_ok=True)
        _reranker = CrossEncoder(
            RERANK_MODEL,
            max_length=512,
            cache_dir=RERANK_CACHE,
        )
        _log(f"rerank 模型加载完成: {RERANK_MODEL}")
        return True
    except ImportError as e:
        _rerank_load_error = (
            f"sentence-transformers 未安装。运行: pip install sentence-transformers"
        )
        _log(_rerank_load_error)
    except Exception as e:
        _rerank_load_error = f"rerank 模型加载失败: {e}"
        _log(_rerank_load_error)
    return False


def rerank(query: str, candidates: List[Tuple[int, float, str]],
           top_k: Optional[int] = None) -> List[Tuple[int, float, str]]:
    """对候选 (chunk_id, original_score, text) 重新打分

    Returns: 排序后的 (chunk_id, rerank_score, text) 列表
    """
    if not candidates:
        return []
    if not _try_load_model():
        # 模型未加载 → 原序返回
        return candidates[:top_k] if top_k else candidates

    n = len(candidates)
    pairs = [(query, text) for _, _, text in candidates]
    t0 = time.time()
    try:
        scores = _reranker.predict(pairs, show_progress_bar=False)
    except Exception as e:
        _log(f"rerank.predict 失败: {e}，降级为原序")
        return candidates[:top_k] if top_k else candidates

    # 拼成 (chunk_id, rerank_score, text)，按 rerank_score 降序
    scored = [(cid, float(s), txt) for (cid, _, txt), s in zip(candidates, scores)]
    scored.sort(key=lambda x: x[1], reverse=True)
    dt = time.time() - t0
    _log(f"rerank {n} 文档完成 ({dt:.2f}s)")

    return scored[:top_k] if top_k else scored


def try_enable() -> bool:
    """用户主动请求启用（供 API 调用）"""
    global RERANK_ENABLED
    RERANK_ENABLED = True
    return _try_load_model()


def try_disable() -> None:
    """用户主动请求禁用"""
    global RERANK_ENABLED, _reranker, _rerank_load_attempted
    RERANK_ENABLED = False
    _reranker = None
    _rerank_load_attempted = False


# ==================== 调试 ====================
if __name__ == "__main__":
    import sys, io
    sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8")
    print("Rerank status:", status())
    if not RERANK_ENABLED:
        print("(set RERANK_ENABLED=1 to test)")
    else:
        # 自检
        candidates = [
            (1, 0.9, "The Cauchy-Schwarz inequality states that ..."),
            (2, 0.7, "Banach spaces are complete normed vector spaces."),
            (3, 0.5, "苹果是一种水果。"),
        ]
        out = rerank("Cauchy-Schwarz 不等式", candidates, top_k=3)
        for cid, s, t in out:
            print(f"  [{cid}] {s:.4f}  {t}")
