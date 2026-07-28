"""
PDF 文本抽取（含 OCR 兜底）
- 优先 pymupdf (fitz)：对数学公式 / 双栏 / 嵌入字体更稳
- 回退 PyPDF2
- 扫描版（图片型）走 pytesseract OCR
"""
from __future__ import annotations
import sys
from pathlib import Path
from typing import Optional

from .config import DATA_DIR


def _log(msg: str) -> None:
    sys.stderr.write(f"[pdf] {msg}\n")
    sys.stderr.flush()


def extract_text_pymupdf(pdf_path: Path) -> str:
    """用 pymupdf 抽取文字（按页拼接）"""
    import fitz  # type: ignore
    doc = fitz.open(str(pdf_path))
    pages = []
    for i, page in enumerate(doc):
        text = page.get_text("text")
        if text:
            pages.append(text)
        if (i + 1) % 50 == 0:
            _log(f"  解析 {i+1}/{len(doc)} 页")
    doc.close()
    return "\n".join(pages)


def extract_text_pypdf2(pdf_path: Path) -> str:
    """用 PyPDF2 抽取文字（兜底）"""
    from PyPDF2 import PdfReader
    reader = PdfReader(str(pdf_path))
    pages = []
    for i, page in enumerate(reader.pages):
        text = page.extract_text() or ""
        if text:
            pages.append(text)
    return "\n".join(pages)


def extract_text_ocr(pdf_path: Path, dpi: int = 200, lang: str = "chi_sim+eng") -> str:
    """OCR 兜底：用于扫描版 PDF"""
    try:
        import pytesseract  # type: ignore
        from pdf2image import convert_from_path  # type: ignore
    except ImportError:
        raise RuntimeError("OCR 需要 pytesseract + pdf2image + Tesseract：pip install pytesseract pdf2image")

    images = convert_from_path(str(pdf_path), dpi=dpi)
    pages = []
    for i, img in enumerate(images):
        text = pytesseract.image_to_string(img, lang=lang)
        pages.append(text)
        if (i + 1) % 10 == 0:
            _log(f"  OCR {i+1}/{len(images)} 页")
    return "\n".join(pages)


def is_likely_scanned(pdf_path: Path, sample_pages: int = 3) -> bool:
    """启发式判断是否扫描版：前 N 页每页平均字符数 < 50"""
    try:
        import fitz  # type: ignore
        doc = fitz.open(str(pdf_path))
        sample = min(sample_pages, len(doc))
        total_chars = 0
        for i in range(sample):
            total_chars += len(doc[i].get_text("text") or "")
        avg = total_chars / max(sample, 1)
        doc.close()
        return avg < 50
    except Exception:
        return False


def extract_text(pdf_path: str | Path, force_ocr: bool = False) -> str:
    """主入口：自动选择最佳抽取方式

    优先级：force_ocr > 自动检测 OCR > pymupdf > pypdf2
    """
    p = Path(pdf_path)
    if not p.exists():
        raise FileNotFoundError(f"PDF 不存在: {p}")

    if force_ocr:
        _log("强制走 OCR 通道")
        return extract_text_ocr(p)

    if is_likely_scanned(p):
        _log("检测到扫描版 PDF，自动走 OCR")
        return extract_text_ocr(p)

    # 文字版：优先 pymupdf，失败再回退 PyPDF2
    try:
        text = extract_text_pymupdf(p)
        if text.strip():
            return text
    except Exception as e:
        _log(f"pymupdf 失败，回退 PyPDF2: {e}")

    text = extract_text_pypdf2(p)
    if not text.strip():
        _log("PyPDF2 也未抽出文字，最后回退 OCR")
        return extract_text_ocr(p)
    return text
