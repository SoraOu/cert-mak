"""Single import point for PyMuPDF (new name 'pymupdf', old name 'fitz')."""
try:
    import pymupdf as fitz
except ImportError:  # PyMuPDF < 1.24.3
    import fitz  # type: ignore

__all__ = ["fitz"]
