from backend.formula_ocr import _comparison_key, _latex_fragments, _looks_like_formula, _normalise_bbox


def test_ascii_equation_is_a_formula_candidate() -> None:
    assert _looks_like_formula(r"x_{k+1} = x_k - \eta \nabla f(x_k)")


def test_prose_is_not_a_formula_candidate() -> None:
    assert not _looks_like_formula("The experiment uses a standard baseline method.")


def test_extracts_latex_from_mineru_markdown() -> None:
    assert _latex_fragments("result: $$ \\sum_i x_i^2 $$ and $a=b$") == [r"\sum_i x_i^2", "a=b"]


def test_comparison_key_ignores_latex_spacing_commands() -> None:
    assert _comparison_key(r"\left( x \right) \quad = y") == _comparison_key(r"(x)=y")


def test_normalise_bbox_rejects_invalid_boxes() -> None:
    assert _normalise_bbox([1, 2, 10, 20]) == [1.0, 2.0, 10.0, 20.0]
    assert _normalise_bbox([1, 2, 1, 20]) is None
