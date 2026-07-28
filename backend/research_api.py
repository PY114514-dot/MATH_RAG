"""Evidence-first API for the V1 NMF research workspace."""
from __future__ import annotations

import hashlib
import re
from pathlib import Path
from typing import Optional

from fastapi import APIRouter, File, HTTPException, UploadFile
from pydantic import BaseModel, Field

from .config import DATA_DIR
from .research_store import Formula, FormulaLogic, MathSymbol, Paper, SymbolMapping, get_research_store

router = APIRouter(prefix="/api/v1", tags=["research-workspace"])
UPLOAD_DIR = DATA_DIR / "research" / "uploads"


class FormulaCandidateRequest(BaseModel):
    page_no: int = Field(..., ge=1)
    latex_raw: str = Field(..., min_length=1)
    recognition_engine: str = Field("manual")
    confidence: Optional[float] = Field(None, ge=0, le=1)
    bbox: Optional[dict] = None
    asset_path: Optional[str] = None


class FormulaReviewRequest(BaseModel):
    decision: str = Field(..., pattern="^(approved|pending|rejected)$")
    latex_verified: Optional[str] = None
    note: Optional[str] = None


class SymbolMappingCandidateRequest(BaseModel):
    target_paper_id: str = Field(..., min_length=1)


class SymbolMappingReviewRequest(BaseModel):
    decision: str = Field(..., pattern="^(approved|pending|rejected)$")
    note: Optional[str] = None


def paper_payload(paper: Paper) -> dict:
    return {
        "id": paper.id,
        "title": paper.title,
        "original_filename": paper.original_filename,
        "status": paper.status,
        "page_count": paper.page_count,
        "created_at": paper.created_at,
        "updated_at": paper.updated_at,
    }


def formula_payload(formula: Formula) -> dict:
    return {
        "id": formula.id,
        "paper_id": formula.paper_id,
        "evidence_id": formula.evidence_id,
        "latex_raw": formula.latex_raw,
        "latex_verified": formula.latex_verified,
        "recognition_engine": formula.recognition_engine,
        "confidence": formula.confidence,
        "review_status": formula.review_status,
        "version": formula.version,
        "updated_at": formula.updated_at,
    }


def symbol_payload(symbol: MathSymbol) -> dict:
    return {
        "id": symbol.id, "paper_id": symbol.paper_id, "name": symbol.name, "kind": symbol.kind,
        "shape": symbol.shape, "domain": symbol.domain, "constraints": symbol.constraints,
        "definition_formula_id": symbol.definition_formula_id, "scope": symbol.scope,
        "review_status": symbol.review_status, "updated_at": symbol.updated_at,
    }


def logic_payload(logic: FormulaLogic) -> dict:
    return {
        "formula_id": logic.formula_id, "formula_role": logic.formula_role, "ast": logic.ast_json,
        "free_symbols": logic.free_symbols, "defined_symbols": logic.defined_symbols,
        "dimension_signature": logic.dimension_signature, "constraints": logic.constraints,
        "validation_status": logic.validation_status, "validation_messages": logic.validation_messages,
        "updated_at": logic.updated_at,
    }


def mapping_payload(mapping: SymbolMapping, source_symbol: Optional[MathSymbol] = None, target_symbol: Optional[MathSymbol] = None) -> dict:
    return {
        "id": mapping.id, "source_symbol_id": mapping.source_symbol_id, "target_symbol_id": mapping.target_symbol_id,
        "source_paper_id": mapping.source_paper_id, "target_paper_id": mapping.target_paper_id,
        "mapping_type": mapping.mapping_type, "canonical_role": mapping.canonical_role,
        "evidence": mapping.evidence, "confidence": mapping.confidence, "review_status": mapping.review_status,
        "review_note": mapping.review_note, "updated_at": mapping.updated_at,
        "source_symbol": symbol_payload(source_symbol) if source_symbol else None,
        "target_symbol": symbol_payload(target_symbol) if target_symbol else None,
    }


def mapping_payloads(store, mappings: list[SymbolMapping]) -> list[dict]:
    return [mapping_payload(item, store.get_symbol(item.source_symbol_id), store.get_symbol(item.target_symbol_id)) for item in mappings]


def page_count_from_pdf(path: Path) -> Optional[int]:
    try:
        import fitz  # type: ignore
        with fitz.open(path) as document:
            return len(document)
    except Exception:
        return None


def display_title(filename: str) -> str:
    return re.sub(r"\s+", " ", Path(filename).stem).strip() or "Untitled paper"


@router.get("/papers")
def list_papers() -> dict:
    return {"papers": [paper_payload(paper) for paper in get_research_store().list_papers()]}


@router.post("/papers", status_code=201)
async def upload_paper(file: UploadFile = File(...)) -> dict:
    if not file.filename or not file.filename.lower().endswith(".pdf"):
        raise HTTPException(status_code=400, detail="Only PDF files are accepted.")
    content = await file.read()
    if not content:
        raise HTTPException(status_code=400, detail="The uploaded PDF is empty.")

    digest = hashlib.sha256(content).hexdigest()
    UPLOAD_DIR.mkdir(parents=True, exist_ok=True)
    safe_name = re.sub(r"[^A-Za-z0-9._-]", "_", file.filename)
    destination = UPLOAD_DIR / f"{digest[:12]}_{safe_name}"
    duplicate = destination.exists()
    if not duplicate:
        destination.write_bytes(content)

    try:
        paper = get_research_store().create_paper(
            title=display_title(file.filename),
            original_filename=file.filename,
            storage_path=str(destination.relative_to(DATA_DIR)),
            sha256=digest,
            page_count=page_count_from_pdf(destination),
        )
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"Could not register the PDF locally: {type(exc).__name__}: {exc}") from exc
    return {"paper": paper_payload(paper), "duplicate": duplicate}


@router.get("/papers/{paper_id}")
def get_paper(paper_id: str) -> dict:
    paper = get_research_store().get_paper(paper_id)
    if paper is None:
        raise HTTPException(status_code=404, detail="Paper not found.")
    return {"paper": paper_payload(paper)}


@router.get("/papers/{paper_id}/formulas")
def list_formulas(paper_id: str) -> dict:
    if get_research_store().get_paper(paper_id) is None:
        raise HTTPException(status_code=404, detail="Paper not found.")
    return {"formulas": [formula_payload(item) for item in get_research_store().list_formulas(paper_id)]}


@router.get("/papers/{paper_id}/symbols")
def list_symbols(paper_id: str) -> dict:
    if get_research_store().get_paper(paper_id) is None:
        raise HTTPException(status_code=404, detail="Paper not found.")
    return {"symbols": [symbol_payload(item) for item in get_research_store().list_symbols(paper_id)]}


@router.get("/papers/{paper_id}/symbol-mappings")
def list_symbol_mappings(paper_id: str) -> dict:
    store = get_research_store()
    if store.get_paper(paper_id) is None:
        raise HTTPException(status_code=404, detail="Paper not found.")
    return {"mappings": mapping_payloads(store, store.list_symbol_mappings(paper_id))}


@router.post("/papers/{paper_id}/symbol-mappings/candidates")
def build_symbol_mapping_candidates(paper_id: str, payload: SymbolMappingCandidateRequest) -> dict:
    store = get_research_store()
    if store.get_paper(paper_id) is None or store.get_paper(payload.target_paper_id) is None:
        raise HTTPException(status_code=404, detail="Paper not found.")
    if paper_id == payload.target_paper_id:
        raise HTTPException(status_code=400, detail="A paper cannot be mapped to itself.")
    mappings = store.build_symbol_mapping_candidates(paper_id, payload.target_paper_id)
    return {"mappings": mapping_payloads(store, mappings)}


@router.post("/papers/{paper_id}/formulas", status_code=201)
def create_formula_candidate(paper_id: str, payload: FormulaCandidateRequest) -> dict:
    if get_research_store().get_paper(paper_id) is None:
        raise HTTPException(status_code=404, detail="Paper not found.")
    formula = get_research_store().add_formula_candidate(paper_id=paper_id, **payload.model_dump())
    return {"formula": formula_payload(formula)}


@router.post("/formulas/{formula_id}/review")
def review_formula(formula_id: str, payload: FormulaReviewRequest) -> dict:
    store = get_research_store()
    formula = store.review_formula(formula_id, **payload.model_dump())
    if formula is None:
        raise HTTPException(status_code=404, detail="Formula not found.")
    logic = store.rebuild_formula_logic(formula.id) if payload.decision == "approved" else None
    return {"formula": formula_payload(formula), "logic": logic_payload(logic) if logic else None}


@router.get("/formulas/{formula_id}/logic")
def get_formula_logic(formula_id: str) -> dict:
    logic = get_research_store().get_formula_logic(formula_id)
    if logic is None:
        raise HTTPException(status_code=404, detail="No reviewed logic exists for this formula.")
    return {"logic": logic_payload(logic)}


@router.post("/formulas/{formula_id}/logic/rebuild")
def rebuild_formula_logic(formula_id: str) -> dict:
    logic = get_research_store().rebuild_formula_logic(formula_id)
    if logic is None:
        raise HTTPException(status_code=409, detail="Only approved formulas with reviewed LaTeX can be analysed.")
    return {"logic": logic_payload(logic)}


@router.post("/symbol-mappings/{mapping_id}/review")
def review_symbol_mapping(mapping_id: str, payload: SymbolMappingReviewRequest) -> dict:
    store = get_research_store()
    mapping = store.review_symbol_mapping(mapping_id, decision=payload.decision, note=payload.note)
    if mapping is None:
        raise HTTPException(status_code=404, detail="Symbol mapping not found.")
    return {"mapping": mapping_payload(mapping, store.get_symbol(mapping.source_symbol_id), store.get_symbol(mapping.target_symbol_id))}
