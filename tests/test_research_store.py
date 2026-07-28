import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from backend.research_store import ResearchStore


def _approve_formula(store: ResearchStore, paper_id: str, latex: str):
    formula = store.add_formula_candidate(
        paper_id=paper_id, page_no=1, bbox=None, latex_raw=latex, recognition_engine="manual", confidence=1,
    )
    store.review_formula(formula.id, decision="approved", latex_verified=latex, note=None)
    assert store.rebuild_formula_logic(formula.id) is not None
    return formula


def test_formula_review_keeps_raw_text_and_creates_version(tmp_path: Path) -> None:
    store = ResearchStore(f"sqlite:///{tmp_path / 'research.db'}")
    store.initialize()
    paper = store.create_paper(
        title="A test NMF paper",
        original_filename="paper.pdf",
        storage_path="research/uploads/paper.pdf",
        sha256="a" * 64,
        page_count=12,
    )
    formula = store.add_formula_candidate(
        paper_id=paper.id,
        page_no=3,
        bbox={"x0": 1, "y0": 2, "x1": 3, "y1": 4},
        latex_raw=r"W \leftarrow W \odot \frac{XH^T}{WHH^T}",
        recognition_engine="manual",
        confidence=0.8,
    )

    reviewed = store.review_formula(
        formula.id,
        decision="approved",
        latex_verified=r"W \gets W \odot \frac{XH^\top}{WHH^\top}",
        note="Checked against the original PDF.",
    )

    assert reviewed is not None
    assert reviewed.latex_raw == formula.latex_raw
    assert reviewed.latex_verified == r"W \gets W \odot \frac{XH^\top}{WHH^\top}"
    assert reviewed.review_status == "approved"
    assert reviewed.version == 2

    logic = store.rebuild_formula_logic(formula.id)
    assert logic is not None
    assert logic.formula_role == "update_rule"
    assert logic.validation_status == "valid"


def test_confirmed_shape_definitions_create_paper_symbol_table(tmp_path: Path) -> None:
    store = ResearchStore(f"sqlite:///{tmp_path / 'research.db'}")
    store.initialize()
    paper = store.create_paper(title="Shapes", original_filename="shapes.pdf", storage_path="shapes.pdf", sha256="b" * 64, page_count=1)
    formula = store.add_formula_candidate(
        paper_id=paper.id, page_no=1, bbox=None,
        latex_raw=r"W \in \mathbb{R}_+^{m \times r}", recognition_engine="manual", confidence=1,
    )
    store.review_formula(formula.id, decision="approved", latex_verified=r"W \in \mathbb{R}_+^{m \times r}", note=None)
    logic = store.rebuild_formula_logic(formula.id)
    assert logic is not None
    assert logic.formula_role == "constraint"
    assert logic.dimension_signature == {"W": ["m", "r"]}
    symbols = store.list_symbols(paper.id)
    assert [(item.name, item.shape, item.domain) for item in symbols] == [("W", ["m", "r"], "real_nonnegative")]


def test_cross_paper_mapping_uses_roles_not_variable_names(tmp_path: Path) -> None:
    store = ResearchStore(f"sqlite:///{tmp_path / 'research.db'}")
    store.initialize()
    first = store.create_paper(title="First", original_filename="first.pdf", storage_path="first.pdf", sha256="c" * 64, page_count=1)
    second = store.create_paper(title="Second", original_filename="second.pdf", storage_path="second.pdf", sha256="d" * 64, page_count=1)
    for latex in [r"X \in \mathbb{R}_+^{m \times n}", r"W \in \mathbb{R}_+^{m \times r}", r"H \in \mathbb{R}_+^{r \times n}", r"X = WH"]:
        _approve_formula(store, first.id, latex)
    for latex in [r"V \in \mathbb{R}_+^{p \times q}", r"A \in \mathbb{R}_+^{p \times k}", r"B \in \mathbb{R}_+^{k \times q}", r"V = AB"]:
        _approve_formula(store, second.id, latex)

    mappings = store.build_symbol_mapping_candidates(first.id, second.id)
    assert {(item.canonical_role, item.review_status) for item in mappings} == {
        ("observed_matrix", "candidate"), ("left_factor", "candidate"), ("right_factor", "candidate"),
    }
    approved = store.review_symbol_mapping(mappings[0].id, decision="approved", note="Roles verified against both objectives.")
    assert approved is not None
    assert approved.review_status == "approved"
