"""Versioned, evidence-first persistence for the NMF research workspace."""
from __future__ import annotations

import os
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import Iterator, Optional
from uuid import uuid4

from sqlalchemy import DateTime, Float, ForeignKey, Integer, JSON, String, Text, UniqueConstraint, create_engine, select
from sqlalchemy.orm import DeclarativeBase, Mapped, Session, mapped_column, relationship, sessionmaker

from .config import DATA_DIR


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


class Base(DeclarativeBase):
    pass


class Paper(Base):
    __tablename__ = "research_papers"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid4()))
    title: Mapped[str] = mapped_column(String(500))
    original_filename: Mapped[str] = mapped_column(String(500))
    storage_path: Mapped[str] = mapped_column(String(1000))
    sha256: Mapped[str] = mapped_column(String(64), unique=True, index=True)
    status: Mapped[str] = mapped_column(String(32), default="uploaded", index=True)
    page_count: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow)

    evidence_items: Mapped[list["Evidence"]] = relationship(back_populates="paper", cascade="all, delete-orphan")
    formulas: Mapped[list["Formula"]] = relationship(back_populates="paper", cascade="all, delete-orphan")
    symbols: Mapped[list["MathSymbol"]] = relationship(back_populates="paper", cascade="all, delete-orphan")


class Evidence(Base):
    __tablename__ = "research_evidence"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid4()))
    paper_id: Mapped[str] = mapped_column(ForeignKey("research_papers.id", ondelete="CASCADE"), index=True)
    kind: Mapped[str] = mapped_column(String(32), index=True)
    page_no: Mapped[int] = mapped_column(Integer)
    bbox: Mapped[Optional[dict]] = mapped_column(JSON, nullable=True)
    content: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    asset_path: Mapped[Optional[str]] = mapped_column(String(1000), nullable=True)
    extraction_engine: Mapped[Optional[str]] = mapped_column(String(100), nullable=True)
    extraction_version: Mapped[Optional[str]] = mapped_column(String(100), nullable=True)
    confidence: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    review_status: Mapped[str] = mapped_column(String(32), default="candidate", index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)

    paper: Mapped[Paper] = relationship(back_populates="evidence_items")
    formulas: Mapped[list["Formula"]] = relationship(back_populates="evidence")


class Formula(Base):
    __tablename__ = "research_formulas"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid4()))
    paper_id: Mapped[str] = mapped_column(ForeignKey("research_papers.id", ondelete="CASCADE"), index=True)
    evidence_id: Mapped[str] = mapped_column(ForeignKey("research_evidence.id", ondelete="CASCADE"), index=True)
    latex_raw: Mapped[str] = mapped_column(Text)
    latex_verified: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    recognition_engine: Mapped[str] = mapped_column(String(100))
    confidence: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    review_status: Mapped[str] = mapped_column(String(32), default="candidate", index=True)
    version: Mapped[int] = mapped_column(Integer, default=1)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow)

    paper: Mapped[Paper] = relationship(back_populates="formulas")
    evidence: Mapped[Evidence] = relationship(back_populates="formulas")
    reviews: Mapped[list["ReviewRecord"]] = relationship(back_populates="formula", cascade="all, delete-orphan")
    logic: Mapped[Optional["FormulaLogic"]] = relationship(back_populates="formula", cascade="all, delete-orphan", uselist=False)


class MathSymbol(Base):
    __tablename__ = "research_math_symbols"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid4()))
    paper_id: Mapped[str] = mapped_column(ForeignKey("research_papers.id", ondelete="CASCADE"), index=True)
    name: Mapped[str] = mapped_column(String(128), index=True)
    kind: Mapped[str] = mapped_column(String(32), default="unknown")
    shape: Mapped[Optional[list]] = mapped_column(JSON, nullable=True)
    domain: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)
    constraints: Mapped[Optional[list]] = mapped_column(JSON, nullable=True)
    definition_formula_id: Mapped[Optional[str]] = mapped_column(ForeignKey("research_formulas.id", ondelete="SET NULL"), nullable=True)
    scope: Mapped[str] = mapped_column(String(128), default="paper")
    review_status: Mapped[str] = mapped_column(String(32), default="candidate", index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow)

    paper: Mapped[Paper] = relationship(back_populates="symbols")


class FormulaLogic(Base):
    __tablename__ = "research_formula_logic"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid4()))
    formula_id: Mapped[str] = mapped_column(ForeignKey("research_formulas.id", ondelete="CASCADE"), unique=True, index=True)
    formula_role: Mapped[str] = mapped_column(String(32), default="unknown", index=True)
    ast_json: Mapped[dict] = mapped_column(JSON)
    free_symbols: Mapped[list] = mapped_column(JSON, default=list)
    defined_symbols: Mapped[list] = mapped_column(JSON, default=list)
    dimension_signature: Mapped[dict] = mapped_column(JSON, default=dict)
    constraints: Mapped[list] = mapped_column(JSON, default=list)
    validation_status: Mapped[str] = mapped_column(String(32), default="not_supported", index=True)
    validation_messages: Mapped[list] = mapped_column(JSON, default=list)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow)

    formula: Mapped[Formula] = relationship(back_populates="logic")


class SymbolMapping(Base):
    """A reviewable cross-paper role candidate; never an automatic merge."""
    __tablename__ = "research_symbol_mappings"
    __table_args__ = (UniqueConstraint("source_symbol_id", "target_symbol_id", name="uq_symbol_mapping_pair"),)

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid4()))
    source_symbol_id: Mapped[str] = mapped_column(ForeignKey("research_math_symbols.id", ondelete="CASCADE"), index=True)
    target_symbol_id: Mapped[str] = mapped_column(ForeignKey("research_math_symbols.id", ondelete="CASCADE"), index=True)
    source_paper_id: Mapped[str] = mapped_column(ForeignKey("research_papers.id", ondelete="CASCADE"), index=True)
    target_paper_id: Mapped[str] = mapped_column(ForeignKey("research_papers.id", ondelete="CASCADE"), index=True)
    mapping_type: Mapped[str] = mapped_column(String(32), default="same_role_as")
    canonical_role: Mapped[str] = mapped_column(String(64), index=True)
    evidence: Mapped[list] = mapped_column(JSON, default=list)
    confidence: Mapped[float] = mapped_column(Float)
    review_status: Mapped[str] = mapped_column(String(32), default="candidate", index=True)
    review_note: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow)


class ReviewRecord(Base):
    __tablename__ = "research_review_records"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid4()))
    formula_id: Mapped[str] = mapped_column(ForeignKey("research_formulas.id", ondelete="CASCADE"), index=True)
    decision: Mapped[str] = mapped_column(String(32))
    note: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    previous_latex: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)

    formula: Mapped[Formula] = relationship(back_populates="reviews")


class ResearchStore:
    """Small repository layer; works with PostgreSQL and a local SQLite smoke-test DB."""

    def __init__(self, database_url: Optional[str] = None) -> None:
        default_path = (DATA_DIR / "research.db").as_posix()
        self.database_url = database_url or os.environ.get("RESEARCH_DATABASE_URL", f"sqlite:///{default_path}")
        connect_args = {"check_same_thread": False} if self.database_url.startswith("sqlite") else {}
        self.engine = create_engine(self.database_url, future=True, connect_args=connect_args)
        self.sessions = sessionmaker(self.engine, expire_on_commit=False, class_=Session)

    def initialize(self) -> None:
        Base.metadata.create_all(self.engine)

    @contextmanager
    def session(self) -> Iterator[Session]:
        db = self.sessions()
        try:
            yield db
            db.commit()
        except Exception:
            db.rollback()
            raise
        finally:
            db.close()

    def create_paper(self, *, title: str, original_filename: str, storage_path: str, sha256: str, page_count: Optional[int]) -> Paper:
        with self.session() as db:
            existing = db.scalar(select(Paper).where(Paper.sha256 == sha256))
            if existing:
                return existing
            paper = Paper(title=title, original_filename=original_filename, storage_path=storage_path, sha256=sha256, page_count=page_count)
            db.add(paper)
            db.flush()
            return paper

    def list_papers(self) -> list[Paper]:
        with self.session() as db:
            return list(db.scalars(select(Paper).order_by(Paper.created_at.desc())))

    def get_paper(self, paper_id: str) -> Optional[Paper]:
        with self.session() as db:
            return db.get(Paper, paper_id)

    def add_formula_candidate(self, *, paper_id: str, page_no: int, bbox: Optional[dict], latex_raw: str, recognition_engine: str, confidence: Optional[float], asset_path: Optional[str] = None) -> Formula:
        with self.session() as db:
            evidence = Evidence(paper_id=paper_id, kind="formula", page_no=page_no, bbox=bbox, asset_path=asset_path,
                                extraction_engine=recognition_engine, confidence=confidence)
            db.add(evidence)
            db.flush()
            formula = Formula(paper_id=paper_id, evidence_id=evidence.id, latex_raw=latex_raw,
                              recognition_engine=recognition_engine, confidence=confidence)
            db.add(formula)
            db.flush()
            return formula

    def list_formulas(self, paper_id: str) -> list[Formula]:
        with self.session() as db:
            return list(db.scalars(select(Formula).where(Formula.paper_id == paper_id).order_by(Formula.updated_at.desc())))

    def review_formula(self, formula_id: str, *, decision: str, latex_verified: Optional[str], note: Optional[str]) -> Optional[Formula]:
        with self.session() as db:
            formula = db.get(Formula, formula_id)
            if formula is None:
                return None
            previous_latex = formula.latex_verified
            formula.review_status = decision
            if latex_verified is not None:
                formula.latex_verified = latex_verified
            formula.version += 1
            db.add(ReviewRecord(formula_id=formula.id, decision=decision, note=note, previous_latex=previous_latex))
            db.flush()
            return formula

    def list_symbols(self, paper_id: str) -> list[MathSymbol]:
        with self.session() as db:
            return list(db.scalars(select(MathSymbol).where(MathSymbol.paper_id == paper_id).order_by(MathSymbol.name)))

    def get_symbol(self, symbol_id: str) -> Optional[MathSymbol]:
        with self.session() as db:
            return db.get(MathSymbol, symbol_id)

    def get_formula_logic(self, formula_id: str) -> Optional[FormulaLogic]:
        with self.session() as db:
            return db.scalar(select(FormulaLogic).where(FormulaLogic.formula_id == formula_id))

    def rebuild_formula_logic(self, formula_id: str) -> Optional[FormulaLogic]:
        """Create a logic record only from an approved, reviewed formula."""
        from .math_logic import analyze_latex

        with self.session() as db:
            formula = db.get(Formula, formula_id)
            if formula is None or formula.review_status != "approved" or not formula.latex_verified:
                return None
            known_shapes = {
                item.name: item.shape for item in db.scalars(select(MathSymbol).where(MathSymbol.paper_id == formula.paper_id))
                if item.shape
            }
            result = analyze_latex(formula.latex_verified, known_shapes)
            logic = db.scalar(select(FormulaLogic).where(FormulaLogic.formula_id == formula_id))
            if logic is None:
                logic = FormulaLogic(formula_id=formula_id, formula_role=result.formula_role, ast_json=result.ast,
                                     free_symbols=result.free_symbols, defined_symbols=result.defined_symbols,
                                     dimension_signature=result.shape_definitions, constraints=result.constraints,
                                     validation_status=result.validation_status, validation_messages=result.validation_messages)
                db.add(logic)
            else:
                logic.formula_role, logic.ast_json = result.formula_role, result.ast
                logic.free_symbols, logic.defined_symbols = result.free_symbols, result.defined_symbols
                logic.dimension_signature, logic.constraints = result.shape_definitions, result.constraints
                logic.validation_status, logic.validation_messages = result.validation_status, result.validation_messages
            for name, shape in result.shape_definitions.items():
                symbol = db.scalar(select(MathSymbol).where(MathSymbol.paper_id == formula.paper_id, MathSymbol.name == name, MathSymbol.scope == "paper"))
                if symbol is None:
                    symbol = MathSymbol(paper_id=formula.paper_id, name=name, kind="matrix", shape=shape,
                                        domain="real_nonnegative" if r"\mathbb{R}_+" in formula.latex_verified else "real",
                                        constraints=result.constraints, definition_formula_id=formula.id, review_status="candidate")
                    db.add(symbol)
                elif symbol.shape != shape:
                    symbol.review_status = "needs_review"
            db.flush()
            return logic

    @staticmethod
    def _symbol_roles(db: Session, symbol: MathSymbol) -> list[tuple[str, dict[str, object]]]:
        """Infer narrowly scoped NMF roles from confirmed reconstruction equations."""
        from .math_logic import extract_symbols

        roles: list[tuple[str, dict[str, object]]] = []
        rows = db.execute(
            select(FormulaLogic, Formula).join(Formula, FormulaLogic.formula_id == Formula.id)
            .where(Formula.paper_id == symbol.paper_id, Formula.review_status == "approved")
        ).all()
        for logic, formula in rows:
            ast = logic.ast_json or {}
            if ast.get("relation") != "equal":
                continue
            left_symbols = extract_symbols(str(ast.get("left") or ""))
            right_symbols = extract_symbols(str(ast.get("right") or ""))
            if len(left_symbols) != 1 or len(right_symbols) != 2:
                continue
            evidence = {"formula_id": formula.id, "latex": formula.latex_verified, "rule": "two_factor_reconstruction"}
            if symbol.name == left_symbols[0]:
                roles.append(("observed_matrix", evidence))
            elif symbol.name == right_symbols[0]:
                roles.append(("left_factor", evidence))
            elif symbol.name == right_symbols[1]:
                roles.append(("right_factor", evidence))
        return roles

    @staticmethod
    def _mapping_confidence(source: MathSymbol, target: MathSymbol) -> tuple[float, list[dict[str, object]]]:
        """Score explainable structural evidence; names are intentionally ignored."""
        evidence: list[dict[str, object]] = [{"rule": "same_canonical_role", "weight": 0.6}]
        score = 0.6
        if source.kind == target.kind and source.kind != "unknown":
            score += 0.1
            evidence.append({"rule": "same_symbol_kind", "value": source.kind, "weight": 0.1})
        if source.shape and target.shape and len(source.shape) == len(target.shape):
            score += 0.1
            evidence.append({"rule": "same_tensor_rank", "value": len(source.shape), "weight": 0.1})
        if source.domain and source.domain == target.domain:
            score += 0.1
            evidence.append({"rule": "same_domain", "value": source.domain, "weight": 0.1})
        return min(score, 0.95), evidence

    def build_symbol_mapping_candidates(self, source_paper_id: str, target_paper_id: str) -> list[SymbolMapping]:
        """Produce candidates across two papers without creating semantic aliases."""
        if source_paper_id == target_paper_id:
            return []
        with self.session() as db:
            source_symbols = list(db.scalars(select(MathSymbol).where(MathSymbol.paper_id == source_paper_id)))
            target_symbols = list(db.scalars(select(MathSymbol).where(MathSymbol.paper_id == target_paper_id)))
            created: list[SymbolMapping] = []
            for source in source_symbols:
                source_roles = self._symbol_roles(db, source)
                for target in target_symbols:
                    target_roles = self._symbol_roles(db, target)
                    for source_role, source_evidence in source_roles:
                        for target_role, target_evidence in target_roles:
                            if source_role != target_role:
                                continue
                            confidence, evidence = self._mapping_confidence(source, target)
                            evidence.extend([
                                {"paper_id": source_paper_id, "symbol": source.name, **source_evidence},
                                {"paper_id": target_paper_id, "symbol": target.name, **target_evidence},
                            ])
                            mapping = db.scalar(select(SymbolMapping).where(
                                SymbolMapping.source_symbol_id == source.id,
                                SymbolMapping.target_symbol_id == target.id,
                            ))
                            if mapping is None:
                                mapping = SymbolMapping(
                                    source_symbol_id=source.id, target_symbol_id=target.id,
                                    source_paper_id=source_paper_id, target_paper_id=target_paper_id,
                                    canonical_role=source_role, evidence=evidence, confidence=confidence,
                                )
                                db.add(mapping)
                                created.append(mapping)
                            elif mapping.review_status == "candidate":
                                mapping.canonical_role, mapping.evidence, mapping.confidence = source_role, evidence, confidence
                                created.append(mapping)
            db.flush()
            return created

    def list_symbol_mappings(self, paper_id: str) -> list[SymbolMapping]:
        with self.session() as db:
            return list(db.scalars(select(SymbolMapping).where(
                (SymbolMapping.source_paper_id == paper_id) | (SymbolMapping.target_paper_id == paper_id)
            ).order_by(SymbolMapping.confidence.desc(), SymbolMapping.updated_at.desc())))

    def review_symbol_mapping(self, mapping_id: str, *, decision: str, note: Optional[str]) -> Optional[SymbolMapping]:
        with self.session() as db:
            mapping = db.get(SymbolMapping, mapping_id)
            if mapping is None:
                return None
            mapping.review_status, mapping.review_note = decision, note
            db.flush()
            return mapping


_store: Optional[ResearchStore] = None


def get_research_store() -> ResearchStore:
    global _store
    if _store is None:
        _store = ResearchStore()
        _store.initialize()
    return _store
