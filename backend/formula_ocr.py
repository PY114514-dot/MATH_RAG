"""Formula extraction with MinerU-first recognition and Pix2Text fallback.

The recognizers are deliberately launched/imported lazily.  This keeps the
normal PDF ingestion path usable on machines that do not have a GPU or the
optional model packages installed.
"""
from __future__ import annotations

import io
import json
import re
import shutil
import subprocess
import sys
import tempfile
from hashlib import sha1
from importlib.util import find_spec
from pathlib import Path
from typing import Any

from .config import (
    DATA_DIR, FORMULA_OCR_ENABLED, FORMULA_OCR_ENGINE, FORMULA_OCR_MIN_SYMBOLS,
    FORMULA_OCR_SECONDARY, MINERU_BACKEND, MINERU_COMMAND, MINERU_TIMEOUT,
)

FORMULAS_FILE = Path(DATA_DIR) / "formula_candidates.json"
CROP_DIR = Path(DATA_DIR) / "formula_crops"
_MATH_SYMBOLS = set("∑∏∫√≤≥≠≈∈∥×÷±")
_PIX2TEXT_MODEL: Any | None = None
_MATH_TEXT_RE = re.compile(r"(?:[=<>≤≥≈≠∈∉→←+−*/^_]|\b(?:min|max|argmin|argmax|log|exp)\b)")


def _looks_like_formula(text: str) -> bool:
    """Recognise likely display equations without relying on Unicode glyphs.

    Embedded PDF fonts often turn an otherwise ordinary ``x_i = y`` equation
    into plain ASCII.  The previous two-Unicode-symbol rule therefore skipped
    many of the formulas we most need to recognise.
    """
    compact = re.sub(r"\s+", "", text)
    symbols = sum(char in _MATH_SYMBOLS for char in compact)
    equation_number = bool(re.search(r"\([0-9]{1,3}(?:\.[0-9]+)*\)$", compact))
    operators = len(_MATH_TEXT_RE.findall(compact))
    prose_punctuation = len(re.findall(r"[。！？.!?;；:]", compact))
    ascii_equation = (
        4 <= len(compact) <= 500
        and operators >= 1
        and prose_punctuation <= 1
        and ("=" in compact or "_" in compact or "^" in compact or operators >= 3)
    )
    return symbols >= FORMULA_OCR_MIN_SYMBOLS or equation_number or ascii_equation


def _load_all() -> list[dict[str, Any]]:
    if not FORMULAS_FILE.exists():
        return []
    try:
        return json.loads(FORMULAS_FILE.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return []


def _save_for_source(source: str, candidates: list[dict[str, Any]]) -> None:
    existing = [item for item in _load_all() if item.get("source") != source]
    FORMULAS_FILE.parent.mkdir(parents=True, exist_ok=True)
    FORMULAS_FILE.write_text(json.dumps(existing + candidates, ensure_ascii=False, indent=2), encoding="utf-8")


def list_candidates(source: str = "") -> list[dict[str, Any]]:
    items = _load_all()
    return [item for item in items if not source or item.get("source") == source]


def review_candidate(candidate_id: str, latex_verified: str, status: str) -> dict[str, Any] | None:
    items = _load_all()
    for item in items:
        if item.get("id") == candidate_id:
            item["latex_verified"] = latex_verified.strip()
            item["review_status"] = status
            FORMULAS_FILE.write_text(json.dumps(items, ensure_ascii=False, indent=2), encoding="utf-8")
            return item
    return None


def candidate_image_path(candidate_id: str) -> Path | None:
    for item in _load_all():
        if item.get("id") == candidate_id and item.get("image_path"):
            path = Path(item["image_path"])
            if path.is_file() and CROP_DIR in path.parents:
                return path
    return None


def render_reviewed_latex(content: str, source: str) -> str:
    """Replace only human-confirmed formula blocks with Markdown KaTeX."""
    for candidate in list_candidates(source):
        latex = str(candidate.get("latex_verified") or "").strip()
        raw = str(candidate.get("raw_text") or "").strip()
        if latex and raw and raw in content:
            content = content.replace(raw, f"\n\n$$\n{latex}\n$$\n", 1)
    return content


def _recognize_pix2text(png: bytes) -> str:
    """Run Pix2Text lazily; imports and model weights are optional."""
    from PIL import Image  # type: ignore
    from pix2text import Pix2Text  # type: ignore

    global _PIX2TEXT_MODEL
    if _PIX2TEXT_MODEL is None:
        _PIX2TEXT_MODEL = Pix2Text.from_config()
    result = _PIX2TEXT_MODEL.recognize_formula(Image.open(io.BytesIO(png)))
    if isinstance(result, dict):
        return str(result.get("text") or result.get("latex") or "").strip()
    return str(result or "").strip()


def formula_engine_status() -> dict[str, Any]:
    """Expose availability without importing or downloading model weights."""
    return {
        "enabled": FORMULA_OCR_ENABLED,
        "configured_engine": FORMULA_OCR_ENGINE,
        "mineru_command": MINERU_COMMAND,
        "mineru_backend": MINERU_BACKEND,
        "mineru_available": (
            shutil.which(MINERU_COMMAND) is not None
            or find_spec("mineru") is not None
        ),
        "pix2text_available": find_spec("pix2text") is not None,
        "secondary_verification": FORMULA_OCR_SECONDARY,
    }


def _comparison_key(latex: str) -> str:
    """Conservative comparison key for two recognizers' LaTeX candidates."""
    latex = re.sub(r"\\(?:left|right|,|!|quad|qquad)", "", latex)
    return re.sub(r"\s+", "", latex).strip("$")


def _normalise_bbox(value: Any) -> list[float] | None:
    """Accept the common MinerU [x0, y0, x1, y1] box representation only."""
    if not isinstance(value, (list, tuple)) or len(value) != 4:
        return None
    try:
        x0, y0, x1, y1 = (float(item) for item in value)
    except (TypeError, ValueError):
        return None
    return [x0, y0, x1, y1] if x1 > x0 and y1 > y0 else None


def _write_crop(page: Any, candidate_id: str, bbox: list[float]) -> tuple[str, bytes] | None:
    """Write a bounded, high-resolution PDF crop and return its PNG bytes."""
    import fitz  # type: ignore

    clip = fitz.Rect(*bbox) & page.rect
    if clip.is_empty or clip.width < 2 or clip.height < 2:
        return None
    pixmap = page.get_pixmap(clip=clip, matrix=fitz.Matrix(3, 3), alpha=False)
    png = pixmap.tobytes("png")
    CROP_DIR.mkdir(parents=True, exist_ok=True)
    crop_path = CROP_DIR / f"{sha1(candidate_id.encode()).hexdigest()}.png"
    crop_path.write_bytes(png)
    return str(crop_path), png


def _attach_crop_evidence(pdf_path: str | Path, candidates: list[dict[str, Any]]) -> list[str]:
    """Attach reviewable image evidence to formula records that include a box."""
    import fitz  # type: ignore

    errors: list[str] = []
    doc = fitz.open(str(pdf_path))
    try:
        for candidate in candidates:
            bbox = _normalise_bbox(candidate.get("bbox"))
            page_no = candidate.get("page")
            if not bbox or not isinstance(page_no, int) or not 1 <= page_no <= len(doc):
                continue
            try:
                crop = _write_crop(doc[page_no - 1], str(candidate["id"]), bbox)
                if crop:
                    candidate["image_path"], _ = crop
            except Exception as exc:
                candidate["error"] = str(exc)
                errors.append(str(exc))
    finally:
        doc.close()
    return errors


def _run_secondary_verification(candidates: list[dict[str, Any]]) -> list[str]:
    """Compare Pix2Text with MinerU without silently selecting a winner."""
    status = formula_engine_status()
    if not (FORMULA_OCR_SECONDARY and status["pix2text_available"]):
        return []
    errors: list[str] = []
    for candidate in candidates:
        if candidate.get("engine") != "mineru" or not candidate.get("image_path"):
            continue
        try:
            png = Path(candidate["image_path"]).read_bytes()
            secondary = _recognize_pix2text(png)
            candidate["latex_secondary"] = secondary
            candidate["secondary_engine"] = "pix2text"
            candidate["agreement"] = bool(secondary) and _comparison_key(secondary) == _comparison_key(candidate["latex_raw"])
            candidate["confidence"] = 0.98 if candidate["agreement"] else 0.45
            candidate["review_status"] = "candidate" if candidate["agreement"] else "needs_review"
        except Exception as exc:
            candidate["secondary_error"] = str(exc)
            candidate["confidence"] = 0.7
            errors.append(str(exc))
    return errors


def _latex_fragments(value: str) -> list[str]:
    """Pull display and inline TeX from MinerU Markdown/text output."""
    fragments = re.findall(r"\$\$\s*(.+?)\s*\$\$|\$(?!\$)\s*([^$\n]+?)\s*\$", value, re.DOTALL)
    return [next(part for part in match if part).strip() for match in fragments]


def _mineru_candidates(pdf_path: str | Path, source: str) -> tuple[list[dict[str, Any]], str]:
    """Run the stable MinerU CLI boundary and collect its LaTeX JSON/Markdown.

    MinerU has changed its Python API several times; its CLI contract is much
    more stable.  Keeping this adapter process-based also isolates model/GPU
    errors from the FastAPI worker.
    """
    module_available = find_spec("mineru") is not None
    command_available = shutil.which(MINERU_COMMAND) is not None
    if not module_available and not command_available:
        return [], "MinerU command not installed"
    output_root = Path(DATA_DIR) / "mineru_output"
    output_root.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="mineru-", dir=output_root) as temp_dir:
        try:
            # The pip-generated Windows ``mineru.exe`` launcher can fail to
            # canonicalise its own path.  Calling the documented Python entry
            # point is equivalent and works reliably inside a virtual env.
            command = (
                [sys.executable, "-c", "from mineru.cli.client import main; main()"]
                if module_available and MINERU_COMMAND == "mineru"
                else [MINERU_COMMAND]
            )
            completed = subprocess.run(
                [*command, "-p", str(pdf_path), "-o", temp_dir, "-b", MINERU_BACKEND],
                capture_output=True, text=True, timeout=MINERU_TIMEOUT, check=False,
            )
        except (OSError, subprocess.TimeoutExpired) as exc:
            return [], str(exc)
        if completed.returncode:
            return [], (completed.stderr or completed.stdout or "MinerU failed").strip()[-1000:]

        results: list[dict[str, Any]] = []
        seen: set[tuple[int, str]] = set()
        for path in Path(temp_dir).rglob("*"):
            if path.suffix.lower() not in {".json", ".md", ".markdown"}:
                continue
            try:
                raw = path.read_text(encoding="utf-8")
            except OSError:
                continue
            values: list[tuple[int, str, list[float] | None]] = []
            if path.suffix.lower() == ".json":
                try:
                    parsed = json.loads(raw)
                except json.JSONDecodeError:
                    continue

                def walk(node: Any, page: int = 1) -> None:
                    if isinstance(node, dict):
                        node_page = int(node.get("page_idx", node.get("page_no", node.get("page", page - 1))) or 0) + 1
                        bbox = node.get("bbox") or node.get("box")
                        for key in ("latex", "latex_text", "formula", "equation"):
                            value = node.get(key)
                            if isinstance(value, str) and value.strip():
                                values.append((node_page, value.strip(), bbox if isinstance(bbox, list) else None))
                        if str(node.get("type", "")).lower() in {"equation", "formula", "interline_equation"}:
                            value = node.get("text") or node.get("content")
                            if isinstance(value, str):
                                values.extend((node_page, fragment, bbox if isinstance(bbox, list) else None) for fragment in _latex_fragments(value))
                        for child in node.values():
                            walk(child, node_page)
                    elif isinstance(node, list):
                        for child in node:
                            walk(child, page)
                walk(parsed)
            else:
                values.extend((1, fragment, None) for fragment in _latex_fragments(raw))
            for page, latex, bbox in values:
                latex = latex.strip().strip("$")
                key = (page, latex)
                if not latex or key in seen:
                    continue
                seen.add(key)
                results.append({
                    "id": f"{source}:mineru:{page}:{len(results)}", "source": source, "page": page,
                    "bbox": bbox or [], "raw_text": latex, "latex_raw": latex, "latex_verified": "",
                    "review_status": "candidate", "engine": "mineru", "error": "", "image_path": "",
                    "confidence": 0.7, "recognition_trace": ["mineru"],
                })
        return results, ""


def _fallback_candidates(pdf_path: str | Path, source: str) -> tuple[list[dict[str, Any]], str]:
    """Generate crop-backed candidates when MinerU is unavailable or incomplete."""
    import fitz  # type: ignore

    doc = fitz.open(str(pdf_path))
    candidates: list[dict[str, Any]] = []
    error = ""
    try:
        for page_index, page in enumerate(doc):
            for block_index, block in enumerate(page.get_text("blocks")):
                x0, y0, x1, y1, text, *_ = block
                raw_text = str(text).strip()
                if not raw_text or not _looks_like_formula(raw_text):
                    continue
                item: dict[str, Any] = {
                    "id": f"{source}:fallback:{page_index + 1}:{block_index}", "source": source,
                    "page": page_index + 1, "bbox": [round(x0, 1), round(y0, 1), round(x1, 1), round(y1, 1)],
                    "raw_text": raw_text, "latex_raw": "", "latex_verified": "",
                    "review_status": "candidate", "engine": "crop-detector", "error": "",
                }
                crop = page.get_pixmap(clip=fitz.Rect(x0, y0, x1, y1), matrix=fitz.Matrix(3, 3), alpha=False)
                CROP_DIR.mkdir(parents=True, exist_ok=True)
                crop_path = CROP_DIR / f"{sha1(item['id'].encode()).hexdigest()}.png"
                png = crop.tobytes("png")
                crop_path.write_bytes(png)
                item["image_path"] = str(crop_path)
                if (FORMULA_OCR_ENABLED and FORMULA_OCR_ENGINE in {"auto", "pix2text"}
                        and formula_engine_status()["pix2text_available"]):
                    try:
                        item["latex_raw"] = _recognize_pix2text(png)
                        item["engine"] = "pix2text"
                    except Exception as exc:
                        item["error"] = str(exc)
                        error = str(exc)
                item["confidence"] = 0.6 if item["latex_raw"] else 0.2
                item["recognition_trace"] = ["crop-detector", item["engine"]]
                candidates.append(item)
    finally:
        doc.close()
    return candidates, error


def extract_formula_candidates(pdf_path: str | Path, source: str) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    """Extract formulas, preferring MinerU and preserving crop-based evidence."""
    if not FORMULA_OCR_ENABLED:
        _save_for_source(source, [])
        status = formula_engine_status()
        status.update({"engine": "disabled", "error": ""})
        return [], status
    candidates: list[dict[str, Any]] = []
    errors: list[str] = []
    if FORMULA_OCR_ENABLED and FORMULA_OCR_ENGINE in {"auto", "mineru"}:
        candidates, error = _mineru_candidates(pdf_path, source)
        if error:
            errors.append(error)
    # MinerU is authoritative when it returns actual formula records.  The
    # fallback is still used whenever it is absent, which makes setup gradual.
    if not candidates:
        candidates, error = _fallback_candidates(pdf_path, source)
        if error:
            errors.append(error)
    elif candidates[0].get("engine") == "mineru":
        errors.extend(_attach_crop_evidence(pdf_path, candidates))
        errors.extend(_run_secondary_verification(candidates))
    _save_for_source(source, candidates)
    status = formula_engine_status()
    status.update({
        "engine": candidates[0]["engine"] if candidates else "none",
        "error": "; ".join(errors),
        "candidates": len(candidates),
        "needs_review": sum(item.get("review_status") == "needs_review" for item in candidates),
        "with_image_evidence": sum(bool(item.get("image_path")) for item in candidates),
    })
    return candidates, status
