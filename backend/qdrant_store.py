"""
Qdrant 单例（懒加载）
- 路径在 config.DATA_DIR / "qdrant_db"
- 集合不存在则自动创建
"""
from __future__ import annotations
import sys
from pathlib import Path
from typing import Optional

from qdrant_client import QdrantClient
from qdrant_client.models import VectorParams, Distance

from .config import DATA_DIR, COLLECTION_NAME, EMBED_DIM

_qdrant: Optional[QdrantClient] = None


def _log(msg: str) -> None:
    sys.stderr.write(f"[qdrant] {msg}\n")
    sys.stderr.flush()


def get_qdrant() -> QdrantClient:
    """获取 Qdrant 单例，第一次调用时自动初始化"""
    global _qdrant
    if _qdrant is None:
        qpath = Path(DATA_DIR) / "qdrant_db"
        qpath.mkdir(parents=True, exist_ok=True)
        _qdrant = QdrantClient(path=str(qpath))
        if not _qdrant.collection_exists(COLLECTION_NAME):
            _qdrant.create_collection(
                collection_name=COLLECTION_NAME,
                vectors_config=VectorParams(size=EMBED_DIM, distance=Distance.COSINE),
            )
            _log(f"创建集合 {COLLECTION_NAME} (dim={EMBED_DIM})")
    return _qdrant


def close_qdrant() -> None:
    """关闭连接（用于 atexit / 信号处理）"""
    global _qdrant
    if _qdrant is not None:
        try:
            _qdrant.close()
        except Exception:
            pass
        _qdrant = None
