"""
智能分块：按结构边界 + 字符窗口
- 块目标大小 CHUNK_SIZE
- 块间重叠 CHUNK_OVERLAP
- 优先在结构边界切分（章节/定理起点）
"""
from __future__ import annotations
import json
import re
import sys
from typing import Any, Dict, List, Tuple

from .config import CHUNK_SIZE, CHUNK_OVERLAP
from .latex_norm import latex_normalize, formula_text_for_search


def _log(msg: str) -> None:
    sys.stderr.write(f"[chunker] {msg}\n")
    sys.stderr.flush()


_HEADING_RE = re.compile(r"^\s*(?:\d+(?:\.\d+){0,3}|Chapter\s+\d+|[IVX]+)\b", re.IGNORECASE)
_MATH_MARKERS = set("∑∏∫√≤≥≠≈∈∥⊢⊣⟂×÷±ˆ˜")


def _is_formula_line(line: str) -> bool:
    """Heuristic only: keep a visually extracted equation together as one unit."""
    compact = re.sub(r"\s+", "", line)
    if not compact:
        return False
    marker_count = sum(char in _MATH_MARKERS for char in compact)
    return (
        marker_count >= 2
        or bool(re.search(r"(?:^|\s)(?:min|max|argmin|argmax)\b|\([0-9]{1,3}\)\s*$", line, re.I))
        or ("=" in compact and len(compact) < 180 and sum(char.isalpha() for char in compact) < len(compact) * 0.55)
    )


def _semantic_blocks(text: str) -> list[str]:
    """Turn extracted PDF text into paragraph, heading and equation-group blocks."""
    blocks: list[str] = []
    current: list[str] = []
    formula_lines: list[str] = []

    def flush_current() -> None:
        nonlocal current
        value = "\n".join(current).strip()
        if value:
            blocks.append(value)
        current = []

    def flush_formula() -> None:
        nonlocal formula_lines
        value = "\n".join(formula_lines).strip()
        if value:
            blocks.append(value)
        formula_lines = []

    for raw_line in text.splitlines():
        line = raw_line.strip()
        if not line:
            flush_current()
            flush_formula()
            continue
        if _HEADING_RE.match(line):
            flush_current()
            flush_formula()
            blocks.append(line)
            continue
        if _is_formula_line(line):
            flush_current()
            formula_lines.append(line)
            continue
        flush_formula()
        current.append(line)
    flush_current()
    flush_formula()
    return blocks


def _split_oversize_block(block: str, target: int) -> list[str]:
    """Split prose on sentence/line boundaries; never character-slice equations."""
    if len(block) <= target or _is_formula_line(block):
        return [block]
    units = [part.strip() for part in re.split(r"(?<=[.!?。！？])\s+|\n+", block) if part.strip()]
    if len(units) == 1:
        units = [line.strip() for line in block.splitlines() if line.strip()]
    result: list[str] = []
    current = ""
    for unit in units:
        if current and len(current) + len(unit) + 1 > target:
            result.append(current)
            current = unit
        else:
            current = f"{current} {unit}".strip()
    if current:
        result.append(current)
    return result or [block]


def smart_chunk(full_text: str, source: str,
                structures: List[Dict[str, Any]],
                formula_candidates: List[Dict[str, Any]] | None = None) -> List[Dict[str, Any]]:
    """按结构边界 + 字符窗口分块

    Returns: List of {id, text, metadata}
      metadata 包含 source, chunk_index, char_start, char_end, structures(json)
    """
    if not full_text.strip():
        return []

    full_len = len(full_text)
    # Hierarchical chunking: preserve headings, paragraphs and contiguous
    # equation lines before applying a size budget. The old implementation cut
    # arbitrary character windows through display equations.
    semantic = _semantic_blocks(full_text)
    units = [piece for block in semantic for piece in _split_oversize_block(block, CHUNK_SIZE)]
    raw_chunks: list[str] = []
    current = ""
    for unit in units:
        if current and len(current) + len(unit) + 2 > CHUNK_SIZE:
            raw_chunks.append(current)
            # Retain a real text overlap only for prose; equation groups are
            # kept intact and never duplicated into the next chunk.
            overlap = "" if _is_formula_line(unit) else current[-CHUNK_OVERLAP:]
            if " " in overlap:
                overlap = overlap.split(" ", 1)[1]
            current = f"{overlap} {unit}".strip()
        else:
            current = f"{current}\n\n{unit}".strip()
    if current:
        raw_chunks.append(current)

    chunks: List[Dict[str, Any]] = []
    cursor = 0
    for ci, raw in enumerate(raw_chunks):
        raw = raw.strip()
        if not raw:
            continue
        # Positions are best-effort metadata for semantic chunks. Repeated
        # overlap text makes exact offsets ambiguous, so search forward.
        s = full_text.find(raw[: min(80, len(raw))], cursor)
        s = cursor if s < 0 else s
        e = min(full_len, s + len(raw))
        cursor = max(cursor, e - CHUNK_OVERLAP)
        text = latex_normalize(raw)
        # 公式增强文本（用于 embedding / 检索权重）
        formula_text = formula_text_for_search(raw)
        matched_formulas = [
            candidate.get("latex_verified") or candidate.get("latex_raw", "")
            for candidate in (formula_candidates or [])
            if candidate.get("raw_text") and candidate["raw_text"] in raw
        ]
        formula_text = " ".join(part for part in [formula_text, *matched_formulas] if part)

        # 包含在 chunk 区间内的结构
        contained = []
        for st in structures:
            if st["start_char"] >= s and st["start_char"] < e:
                contained.append({
                    "type": st.get("type", ""),
                    "id": st.get("id", ""),
                    "title": st.get("title", ""),
                    "has_proof": st.get("has_proof", False),
                    "has_formula": st.get("has_formula", False),
                })

        chunks.append({
            "text": text,
            "formula_text": formula_text,
            "metadata": {
                "source": source,
                "chunk_index": ci,
                "char_start": s,
                "char_end": e,
                "structures": json.dumps(contained, ensure_ascii=False),
            },
        })

    _log(f"语义分块完成: {len(semantic)} 个语义单元 → {len(chunks)} 块 (源 {source})")
    return chunks
