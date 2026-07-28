"""
MATH_RAG 全局配置
- 所有路径/常量/外部服务地址集中在这里
- 业务代码应只从这里读取，不在内部硬编码
"""
from pathlib import Path
import os

# ============ 路径 ============
ROOT_DIR = Path(__file__).resolve().parent.parent
DATA_DIR = ROOT_DIR / "data"
DATA_DIR.mkdir(exist_ok=True)

# ============ 检索 / 索引 ============
COLLECTION_NAME = "math_pdf_docs"
EMBED_DIM = 1024          # bge-m3 输出维度
CHUNK_SIZE = 600          # 单块目标字符数
CHUNK_OVERLAP = 80        # 相邻块重叠字符
BM25_TOPK_MULT = 2        # 召回时 BM25 取向量 topk 的几倍
DEFAULT_TOPK = 5

# ============ Embedding (Ollama) ============
OLLAMA_BASE = os.environ.get("OLLAMA_BASE", "http://localhost:11434")
EMBED_MODEL = os.environ.get("EMBED_MODEL", "bge-m3:latest")
EMBED_BATCH = int(os.environ.get("EMBED_BATCH", "8"))     # bge-m3 推荐 8
EMBED_TIMEOUT = 120

# ============ Formula extraction ============
# ``auto`` prefers MinerU, then falls back to Pix2Text when it is installed.
# Both dependencies remain optional; plain-text PDF ingestion never depends on
# a model being present.
FORMULA_OCR_ENABLED = os.environ.get("FORMULA_OCR_ENABLED", "true").lower() in {"1", "true", "yes"}
FORMULA_OCR_ENGINE = os.environ.get("FORMULA_OCR_ENGINE", "auto").lower()
FORMULA_OCR_MIN_SYMBOLS = int(os.environ.get("FORMULA_OCR_MIN_SYMBOLS", "2"))
MINERU_COMMAND = os.environ.get("MINERU_COMMAND", "mineru")
MINERU_TIMEOUT = int(os.environ.get("MINERU_TIMEOUT", "900"))
# Pipeline is local, reliable on consumer hardware, and matches the optional
# ``mineru-models-download --model_type pipeline`` bootstrap command.
MINERU_BACKEND = os.environ.get("MINERU_BACKEND", "pipeline")
# When ``auto``/``mineru`` is selected and Pix2Text is available, run it on
# MinerU's formula crop as a second opinion.  It never overwrites MinerU's
# result; disagreements are deliberately sent to human review.
FORMULA_OCR_SECONDARY = os.environ.get("FORMULA_OCR_SECONDARY", "true").lower() in {"1", "true", "yes"}

# ============ LLM (DeepSeek) ============
DEEPSEEK_API_KEY = os.environ.get("DEEPSEEK_API_KEY", "")
DEEPSEEK_BASE = os.environ.get("DEEPSEEK_BASE", "https://api.deepseek.com")
DEEPSEEK_MODEL = os.environ.get("DEEPSEEK_MODEL", "deepseek-chat")
LLM_TIMEOUT = 60

# ============ 前端 ============
FRONTEND_DIR = ROOT_DIR / "frontend"
API_HOST = os.environ.get("API_HOST", "127.0.0.1")
API_PORT = int(os.environ.get("API_PORT", "8000"))
