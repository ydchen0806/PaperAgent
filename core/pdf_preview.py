"""Convert PDF figure files to PNG for preview in Streamlit."""

from __future__ import annotations

from pathlib import Path
from typing import Optional

_CACHE_DIR_NAME = ".pdf_cache"


def pdf_to_png(pdf_path: Path, dpi: int = 150, page: int = 0) -> Optional[Path]:
    """Render a single page of a PDF to a cached PNG file.

    Returns the path to the PNG, or None on failure.
    """
    try:
        import fitz  # pymupdf
    except ImportError:
        return None

    pdf_path = Path(pdf_path)
    if not pdf_path.exists() or pdf_path.suffix.lower() != ".pdf":
        return None

    cache_dir = pdf_path.parent / _CACHE_DIR_NAME
    cache_dir.mkdir(exist_ok=True)
    out_path = cache_dir / f"{pdf_path.stem}_p{page}.png"

    if out_path.exists() and out_path.stat().st_mtime >= pdf_path.stat().st_mtime:
        return out_path

    try:
        doc = fitz.open(str(pdf_path))
        if page >= len(doc):
            page = 0
        pix = doc[page].get_pixmap(dpi=dpi)
        pix.save(str(out_path))
        doc.close()
        return out_path
    except Exception:
        return None
