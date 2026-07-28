"""
FastAPI 主入口 —— MATH_RAG 后端服务

启动：
    python -m backend.api
    # 或
    uvicorn backend.api:app --host 127.0.0.1 --port 8000
"""
from __future__ import annotations
import os
import sys
import re
import atexit
import logging
from pathlib import Path
from typing import Any, Dict, List, Optional

from fastapi import FastAPI, File, UploadFile, HTTPException, Form
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import HTMLResponse, JSONResponse, FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

# 允许从项目根目录或 backend/ 直接运行
ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from backend import rag_core, llm_deepseek  # noqa: E402
from backend.ingestion_log import recent as recent_ingestion_logs  # noqa: E402
from backend.formula_ocr import candidate_image_path, formula_engine_status, list_candidates, render_reviewed_latex, review_candidate  # noqa: E402
from backend.research_api import router as research_router  # noqa: E402
from backend.config import (  # noqa: E402
    FRONTEND_DIR, API_HOST, API_PORT,
)

# ============ 日志 ============
logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(name)s] %(message)s")
log = logging.getLogger("mathrag.api")

# ============ 应用 ============
app = FastAPI(
    title="MATH_RAG API",
    description="数学文献结构化检索 · 中英双语 · 接入 DeepSeek",
    version="1.0.0",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)
app.include_router(research_router)

# 静态前端
if FRONTEND_DIR.exists():
    app.mount("/static", StaticFiles(directory=str(FRONTEND_DIR)), name="static")


# ============ Pydantic Models ============
class SearchRequest(BaseModel):
    query: str = Field(..., min_length=1)
    top_k: int = Field(5, ge=1, le=50)
    mode: str = Field("hybrid", pattern="^(hybrid|vector|bm25)$")
    expand: bool = Field(True, description="是否做中英同义词扩展")
    rerank: bool = Field(False, description="是否做 cross-encoder 重排序")


class ChatRequest(BaseModel):
    query: str = Field(..., min_length=1)
    top_k: int = Field(5, ge=1, le=20)
    mode: str = Field("hybrid", pattern="^(hybrid|vector|bm25)$")
    use_llm: bool = Field(True, description="是否用 DeepSeek 润色")
    expand: bool = Field(True, description="是否做中英同义词扩展")
    rerank: bool = Field(False, description="是否做 cross-encoder 重排序")


class FindTheoremRequest(BaseModel):
    theorem_id: str = Field(..., min_length=1)
    source: str = ""


class FindSectionRequest(BaseModel):
    section_id: str = Field(..., min_length=1)
    source: str = ""


# ============ 工具函数：判定是否在请求 theorem/section ============
_THEOREM_RE = re.compile(
    r"(Theorem|Lemma|Proposition|Corollary|Definition|Remark|Example|"
    r"Conjecture|Property|Notation|Assumption|Claim|Fact|Observation|"
    r"Problem|Exercise|Question|定理|引理|命题|推论|定义|注记|注|例|例题|"
    r"猜想|性质|记号|假设|断言|事实|观察|问题|习题|问答)\s*(\d+(?:\.\d+)*)"
)


# ============ 启动事件 ============
@app.on_event("startup")
def on_startup() -> None:
    rag_core.initialize()
    log.info("MATH_RAG API 启动完成")
    log.info(f"  前端目录: {FRONTEND_DIR}")
    log.info(f"  DeepSeek: {'已配置' if llm_deepseek.is_configured() else '未配置（环境变量 DEEPSEEK_API_KEY）'}")


@app.on_event("shutdown")
def on_shutdown() -> None:
    from backend.qdrant_store import close_qdrant
    close_qdrant()
    log.info("MATH_RAG API 关闭")


atexit.register(lambda: None)  # Windows 信号兜底


# ============ 路由：根 ============
@app.get("/", response_class=HTMLResponse)
def root() -> HTMLResponse:
    """返回前端页面（如果存在）"""
    index_html = FRONTEND_DIR / "index.html"
    if index_html.exists():
        return HTMLResponse(index_html.read_text(encoding="utf-8"))
    return HTMLResponse(
        "<h1>MATH_RAG API</h1>"
        "<p>前端未构建。请访问 <a href='/docs'>/docs</a> 查看 API 文档。</p>"
    )


@app.get("/api/health")
def health() -> Dict[str, Any]:
    """健康检查"""
    from backend import reranker
    stats = rag_core.get_stats()
    return {
        "ok": True,
        "rag_empty": stats.get("empty", True),
        "deepseek": llm_deepseek.quick_health(),
        "rerank": reranker.status(),
        "formula_extraction": formula_engine_status(),
        "stats": stats,
    }


@app.post("/api/rerank/enable")
def enable_rerank() -> Dict[str, Any]:
    """启用 rerank（异步加载模型）"""
    from backend import reranker
    ok = reranker.try_enable()
    return {"ok": ok, "status": reranker.status()}


@app.post("/api/rerank/disable")
def disable_rerank() -> Dict[str, Any]:
    """禁用 rerank"""
    from backend import reranker
    reranker.try_disable()
    return {"ok": True, "status": reranker.status()}


# ============ 路由：PDF 导入 ============
@app.post("/api/ingest")
async def ingest(file: UploadFile = File(...),
                 force_ocr: bool = Form(False)) -> Dict[str, Any]:
    """上传并导入 PDF"""
    if not file.filename or not file.filename.lower().endswith(".pdf"):
        raise HTTPException(400, "请上传 .pdf 文件")

    # 存到临时位置
    save_path = Path(rag_core.DATA_DIR) / "uploads" / file.filename
    save_path.parent.mkdir(parents=True, exist_ok=True)

    try:
        content = await file.read()
        save_path.write_bytes(content)
    except Exception as e:
        raise HTTPException(500, f"保存文件失败: {e}")

    log.info(f"收到上传: {file.filename} ({len(content):,} 字节)")

    # 在线程池跑（向量化可能慢）
    import asyncio
    loop = asyncio.get_event_loop()
    try:
        result = await loop.run_in_executor(
            None, rag_core.ingest_pdf, str(save_path), force_ocr
        )
    except Exception as e:
        log.exception("PDF import failed: %s", file.filename)
        raise HTTPException(500, f"PDF import failed: {type(e).__name__}: {e}") from e

    if not result.get("ok"):
        raise HTTPException(500, result.get("error", "未知错误"))

    return result


@app.get("/api/logs/ingestion")
def ingestion_logs(limit: int = 80) -> Dict[str, Any]:
    """Return recent persistent PDF-ingestion diagnostics for the UI."""
    return {"events": recent_ingestion_logs(limit)}


class FormulaReviewRequest(BaseModel):
    latex_verified: str
    status: str = "approved"


@app.get("/api/formulas")
def formula_candidates(source: str = "") -> Dict[str, Any]:
    return {"candidates": list_candidates(source)}


@app.get("/api/formula-image")
def formula_candidate_image(candidate_id: str) -> FileResponse:
    path = candidate_image_path(candidate_id)
    if path is None:
        raise HTTPException(404, "公式截图不存在")
    return FileResponse(path, media_type="image/png")


@app.patch("/api/formulas/{candidate_id:path}")
def review_formula_candidate(candidate_id: str, payload: FormulaReviewRequest) -> Dict[str, Any]:
    candidate = review_candidate(candidate_id, payload.latex_verified, payload.status)
    if candidate is None:
        raise HTTPException(404, "公式候选不存在")
    return {"candidate": candidate}


@app.delete("/api/source/{source:path}")
def delete_source(source: str) -> Dict[str, Any]:
    """删除指定 source"""
    return rag_core.delete_source(source)


# ============ 路由：检索 ============
@app.post("/api/search")
def api_search(req: SearchRequest) -> Dict[str, Any]:
    """语义/关键词检索（Phase 2 支持 expand + rerank）"""
    results = rag_core.search(
        req.query, topk=req.top_k, mode=req.mode,
        expand=req.expand, rerank=req.rerank,
    )
    return {
        "query": req.query,
        "mode": req.mode,
        "expand": req.expand,
        "rerank": req.rerank,
        "count": len(results),
        "results": results,
    }


# ============ 路由：精确查找 ============
@app.post("/api/find/theorem")
def api_find_theorem(req: FindTheoremRequest) -> Dict[str, Any]:
    results = rag_core.find_theorem(req.theorem_id, source=req.source)
    for result in results:
        result["content"] = render_reviewed_latex(result["content"], result["source"])
    return {
        "query": req.theorem_id,
        "count": len(results),
        "results": results,
    }


@app.post("/api/find/section")
def api_find_section(req: FindSectionRequest) -> Dict[str, Any]:
    results = rag_core.find_section(req.section_id, source=req.source)
    for result in results:
        result["content"] = render_reviewed_latex(result["content"], result["source"])
    return {
        "query": req.section_id,
        "count": len(results),
        "results": results,
    }


# ============ 路由：对话（DeepSeek 润色） ============
@app.post("/api/chat")
def api_chat(req: ChatRequest) -> Dict[str, Any]:
    """检索 + LLM 润色"""
    if rag_core.RagState.is_empty():
        raise HTTPException(400, "知识库为空，请先上传 PDF")

    # 1) 如果是定理/章节号，先精确查找
    evidence = ""
    m = _THEOREM_RE.search(req.query)
    if m:
        exact = rag_core.find_theorem(m.group(0))
        if exact:
            evidence = "\n\n".join(
                f"【{e['title']}】\n{e['content']}" for e in exact[:3]
            )

    # 2) 否则走检索
    if not evidence:
        hits = rag_core.search(req.query, topk=req.top_k, mode=req.mode,
                                expand=req.expand, rerank=req.rerank)
        evidence = "\n\n".join(
            f"【{h['source']} #{h['chunk_index']}】\n{h['text']}" for h in hits
        ) or "（未检索到相关内容）"

    # 3) LLM 润色
    if req.use_llm and llm_deepseek.is_configured():
        try:
            messages = llm_deepseek.build_rag_prompt(req.query, evidence)
            answer = llm_deepseek.chat(messages)
            return {
                "answer": answer,
                "evidence": evidence,
                "used_llm": True,
                "model": llm_deepseek.DEEPSEEK_MODEL,
            }
        except Exception as e:
            log.warning(f"LLM 调用失败，降级: {e}")
            return {
                "answer": evidence,  # 降级：直接返回 evidence
                "evidence": evidence,
                "used_llm": False,
                "error": f"LLM 失败: {e}",
            }

    # 4) 不调 LLM
    return {
        "answer": evidence,
        "evidence": evidence,
        "used_llm": False,
    }


# ============ 路由：元信息 ============
@app.get("/api/sources")
def list_sources() -> Dict[str, Any]:
    """列出已导入的 PDF"""
    stats = rag_core.get_stats()
    if stats.get("empty"):
        return {"sources": []}
    return {
        "sources": [
            {"name": s, "chunks": sum(1 for c in rag_core.RagState.chunks
                                      if c["metadata"].get("source") == s)}
            for s in stats["sources"]
        ]
    }


@app.get("/api/structure")
def api_list_structure(source: str = "") -> Dict[str, Any]:
    """列出文档结构（章节 + 定理 + 定义）"""
    data = rag_core.list_structure(source=source)
    return {"structure": data}


@app.get("/api/stats")
def api_stats() -> Dict[str, Any]:
    return rag_core.get_stats()


@app.get("/api/chunk/{chunk_id}")
def api_get_chunk(chunk_id: int) -> Dict[str, Any]:
    c = rag_core.get_chunk(chunk_id)
    if c is None:
        raise HTTPException(404, f"chunk {chunk_id} 不存在")
    return c


# ============ 入口 ============
def main() -> None:
    import uvicorn
    uvicorn.run(
        "backend.api:app",
        host=API_HOST,
        port=API_PORT,
        reload=False,
        log_level="info",
    )


if __name__ == "__main__":
    main()
