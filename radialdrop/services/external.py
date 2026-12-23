"""Deteksi alat eksternal: LibreOffice (soffice), Ghostscript, dan modul Python opsional."""
from __future__ import annotations

import glob
import importlib
import importlib.util
import os
import shutil
from dataclasses import dataclass
from pathlib import Path
from typing import Optional


def find_soffice(override: str = "") -> Optional[Path]:
    if override and Path(override).exists():
        return Path(override)
    for name in ("soffice", "soffice.exe"):
        p = shutil.which(name)
        if p:
            return Path(p)
    bases = [os.environ.get("ProgramFiles"), os.environ.get("ProgramFiles(x86)"),
             r"C:\Program Files", r"C:\Program Files (x86)"]
    for base in bases:
        if base:
            c = Path(base) / "LibreOffice" / "program" / "soffice.exe"
            if c.exists():
                return c
    return None


def find_ghostscript(override: str = "") -> Optional[Path]:
    if override and Path(override).exists():
        return Path(override)
    for name in ("gswin64c", "gswin32c", "gs"):
        p = shutil.which(name)
        if p:
            return Path(p)
    for base in (os.environ.get("ProgramFiles"), os.environ.get("ProgramFiles(x86)")):
        if base:
            hits = sorted(glob.glob(str(Path(base) / "gs" / "gs*" / "bin" / "gswin*c.exe")), reverse=True)
            if hits:
                return Path(hits[0])
    return None


@dataclass(frozen=True)
class Tools:
    soffice: Optional[Path] = None
    ghostscript: Optional[Path] = None

    @classmethod
    def from_config(cls, cfg) -> "Tools":
        return cls(find_soffice(cfg.get("soffice_path")), find_ghostscript(cfg.get("ghostscript_path")))


def get_fitz():
    """PyMuPDF (diimpor sebagai pymupdf atau fitz tergantung versi)."""
    try:
        import pymupdf as fitz  # type: ignore
        return fitz
    except ImportError:
        try:
            import fitz  # type: ignore
            return fitz
        except ImportError:
            from .common import ServiceError
            raise ServiceError("PyMuPDF belum terpasang. Jalankan: pip install PyMuPDF")


def dependency_report(tools: Tools) -> list:
    rows = [
        ("LibreOffice (DOCX/PPTX -> PDF)", tools.soffice is not None, str(tools.soffice or "tidak ditemukan - https://www.libreoffice.org")),
        ("Ghostscript (kompres PDF, opsional)", tools.ghostscript is not None, str(tools.ghostscript or "tidak ditemukan - fallback ke PyMuPDF")),
    ]
    for label, mod in (("PyMuPDF (PDF -> gambar/PPTX)", "fitz"), ("pdf2docx (PDF -> DOCX)", "pdf2docx"),
                       ("python-pptx (PDF -> PPTX)", "pptx"), ("py7zr (arsip 7z)", "py7zr"),
                       ("send2trash (Recycle Bin)", "send2trash"), ("Pillow (gambar)", "PIL")):
        ok = importlib.util.find_spec(mod) is not None
        rows.append((label, ok, "terpasang" if ok else f"pip install {mod}"))
    return rows
