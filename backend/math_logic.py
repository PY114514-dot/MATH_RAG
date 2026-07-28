"""Conservative mathematical-logic extraction for reviewed NMF formulas.

This module intentionally supports a small, explicit LaTeX subset.  It does
not claim theorem proving or general symbolic equivalence; unsupported syntax
is returned as an auditable warning rather than guessed at.
"""
from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Any

_COMMAND_RE = re.compile(r"\\[A-Za-z]+")
_KNOWN_COMMANDS = {
    r"\left", r"\right", r"\frac", r"\sum", r"\prod", r"\min", r"\max", r"\argmin",
    r"\in", r"\mathbb", r"\mathcal", r"\mathbf", r"\mathrm", r"\text", r"\top",
    r"\top", r"\times", r"\cdot", r"\odot", r"\ge", r"\geq", r"\le", r"\leq",
    r"\approx", r"\gets", r"\leftarrow", r"\norm", r"\lVert", r"\rVert",
}
_GREEK = {r"\alpha", r"\beta", r"\gamma", r"\delta", r"\epsilon", r"\eta", r"\lambda", r"\mu", r"\rho", r"\sigma", r"\tau", r"\phi", r"\psi", r"\omega"}


@dataclass(frozen=True)
class LogicResult:
    formula_role: str
    ast: dict[str, Any]
    free_symbols: list[str]
    defined_symbols: list[str]
    shape_definitions: dict[str, list[str]]
    constraints: list[str]
    validation_status: str
    validation_messages: list[dict[str, str]]


def _clean(latex: str) -> str:
    result = latex.strip().strip("$")
    result = re.sub(r"\\(?:left|right|,|!|quad|qquad)", "", result)
    return re.sub(r"\s+", " ", result)


def _symbol_name(token: str) -> str | None:
    if token in _KNOWN_COMMANDS:
        return None
    if token in _GREEK:
        return token
    if token.startswith("\\"):
        return None
    return token


def extract_symbols(latex: str) -> list[str]:
    """Return stable, non-command symbols in their source spelling."""
    cleaned = re.sub(r"\\mathbb\{[^}]+\}", " ", _clean(latex))
    commands = _COMMAND_RE.findall(cleaned)
    plain = _COMMAND_RE.sub(" ", cleaned)
    # In standard matrix notation juxtaposition is multiplication: ``WH`` is
    # two symbols, not an invented variable named WH.  The restricted NMF
    # grammar therefore deliberately tokenises plain Latin identifiers one
    # character at a time (with an optional subscript).
    plain_symbols = re.findall(r"[A-Za-z](?:_[A-Za-z0-9]+)?", plain)
    values: list[str] = []
    for item in [*commands, *plain_symbols]:
        name = _symbol_name(item)
        if name and name not in values:
            values.append(name)
    return values


def _split_relation(latex: str) -> tuple[str, str, str] | None:
    for marker, relation in ((r"\leftarrow", "update"), (r"\gets", "update"), ("=", "equal"), (r"\le", "less_equal"), (r"\ge", "greater_equal")):
        if marker in latex:
            left, right = latex.split(marker, 1)
            return left.strip(), relation, right.strip()
    return None


def _formula_role(cleaned: str, relation: str | None) -> str:
    if r"\argmin" in cleaned or r"\min" in cleaned:
        return "objective"
    if r"\in" in cleaned or relation in {"less_equal", "greater_equal"}:
        return "constraint"
    if relation == "update":
        return "update_rule"
    if relation == "equal":
        return "definition"
    return "unknown"


def extract_shape_definitions(latex: str) -> dict[str, list[str]]:
    """Extract common NMF declarations such as ``W in R_+^{m x r}``."""
    compact = _clean(latex).replace(" ", "")
    pattern = re.compile(
        r"(?P<name>[A-Za-z](?:_[A-Za-z0-9]+)?)\\in\\mathbb\{R\}(?:_\+)?\^\{(?P<rows>[A-Za-z0-9]+)\\times(?P<cols>[A-Za-z0-9]+)\}"
    )
    return {match.group("name"): [match.group("rows"), match.group("cols")] for match in pattern.finditer(compact)}


def _left_symbol(left: str) -> str | None:
    symbols = extract_symbols(left)
    return symbols[0] if len(symbols) == 1 else None


def _validate_shapes(relation: tuple[str, str, str] | None, shapes: dict[str, list[str]]) -> list[dict[str, str]]:
    if not relation:
        return []
    left, kind, right = relation
    if kind != "equal":
        return []
    left_symbol = _left_symbol(left)
    right_symbols = extract_symbols(right)
    if not left_symbol or len(right_symbols) < 2:
        return []
    # A deliberately narrow rule for the common two-matrix product ``X = WH``.
    # It emits a warning only when all three shapes are known and conflict.
    first, second = right_symbols[:2]
    if left_symbol not in shapes or first not in shapes or second not in shapes:
        return []
    left_shape, first_shape, second_shape = shapes[left_symbol], shapes[first], shapes[second]
    messages: list[dict[str, str]] = []
    if first_shape[1] != second_shape[0]:
        messages.append({"level": "failed", "code": "matrix_inner_dimension_mismatch", "message": f"{first} 的列维 {first_shape[1]} 与 {second} 的行维 {second_shape[0]} 不一致。"})
    expected = [first_shape[0], second_shape[1]]
    if left_shape != expected:
        messages.append({"level": "failed", "code": "matrix_result_dimension_mismatch", "message": f"{left_symbol} 的维度 {left_shape} 与 {first}{second} 推导维度 {expected} 不一致。"})
    return messages


def analyze_latex(latex: str, known_shapes: dict[str, list[str]] | None = None) -> LogicResult:
    """Build a reviewable, restricted AST plus safe validation diagnostics."""
    cleaned = _clean(latex)
    relation = _split_relation(cleaned)
    relation_name = relation[1] if relation else None
    role = _formula_role(cleaned, relation_name)
    shape_definitions = extract_shape_definitions(cleaned)
    merged_shapes = {**(known_shapes or {}), **shape_definitions}
    symbols = extract_symbols(cleaned)
    defined = [_left_symbol(relation[0])] if relation and relation_name in {"equal", "update"} else []
    defined = [item for item in defined if item]
    constraints = [cleaned] if role == "constraint" else []
    messages = _validate_shapes(relation, merged_shapes)
    if not cleaned:
        messages.append({"level": "failed", "code": "empty_formula", "message": "公式为空，无法建立逻辑结构。"})
    if role == "unknown":
        messages.append({"level": "warning", "code": "unsupported_role", "message": "该公式未落入当前受限语法的角色分类，保留为待审核记录。"})
    status = "failed" if any(item["level"] == "failed" for item in messages) else ("warning" if messages else "valid")
    ast: dict[str, Any] = {
        "type": "relation" if relation else "expression",
        "relation": relation_name,
        "left": relation[0] if relation else None,
        "right": relation[2] if relation else cleaned,
        "source": cleaned,
        "operators": sorted(set(_COMMAND_RE.findall(cleaned))),
    }
    return LogicResult(role, ast, symbols, defined, shape_definitions, constraints, status, messages)
