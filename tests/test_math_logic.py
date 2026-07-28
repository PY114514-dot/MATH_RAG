from backend.math_logic import analyze_latex, extract_shape_definitions


def test_extracts_nmf_matrix_shape() -> None:
    assert extract_shape_definitions(r"W \in \mathbb{R}_+^{m \times r}") == {"W": ["m", "r"]}


def test_matrix_dimension_mismatch_is_rejected() -> None:
    result = analyze_latex(
        r"X = WH",
        known_shapes={"X": ["m", "n"], "W": ["m", "r"], "H": ["q", "n"]},
    )
    assert result.validation_status == "failed"
    assert {message["code"] for message in result.validation_messages} == {"matrix_inner_dimension_mismatch"}


def test_updates_are_classified_without_claiming_equivalence() -> None:
    result = analyze_latex(r"W \gets W \odot \frac{XH^T}{WHH^T}")
    assert result.formula_role == "update_rule"
    assert result.validation_status == "valid"
