"""Gabung beberapa file menjadi satu: PDF, PPTX, DOCX, atau teks.

Masukan yang didukung untuk PDF/PPTX/DOCX: gambar, PDF, dan dokumen Office (via LibreOffice).
PPTX dan DOCX dibuat dari PDF gabungan (halaman jadi slide bergambar / hasil pdf2docx).
"""
from __future__ import annotations

import logging
import os
import re
import tempfile
from pathlib import Path
from typing import Optional

from ..models import ConflictPolicy, ItemResult, TaskResult
from .common import Progress, ServiceError, apply_policy, part_path, trash_existing
from .converter import (_finalize, _image_to_pdf, _office_to_pdf, _pdf_to_docx, _pdf_to_pptx,
                        kind_of)
from .external import Tools, get_fitz

log = logging.getLogger(__name__)

MERGE_FORMATS = ("pdf", "pptx", "docx", "txt")
TEXT_EXTS = {".txt", ".md", ".csv", ".log", ".json"}


def natural_key(p: Path):
    parts = re.split(r"(\d+)", Path(p).name.lower())
    return [int(x) if x.isdigit() else x for x in parts]


def mergeable(path: Path, fmt: str) -> bool:
    path = Path(path)
    if not path.is_file():
        return False
    if fmt == "txt":
        return path.suffix.lower() in TEXT_EXTS
    return kind_of(path) in ("image", "pdf", "office")


def default_name(paths: list) -> str:
    return f"{Path(paths[0]).stem}_gabungan" if paths else "gabungan"


def plan_output(paths: list, fmt: str, out_dir: Optional[Path], name: Optional[str] = None) -> Path:
    base = Path(out_dir) if out_dir else Path(paths[0]).parent
    return base / f"{name or default_name(paths)}.{fmt}"


def _read_text(p: Path) -> str:
    for enc in ("utf-8-sig", "utf-16", "cp1252"):
        try:
            return p.read_text(encoding=enc)
        except (UnicodeError, ValueError):
            continue
    return p.read_text(encoding="utf-8", errors="replace")


def _merge_txt(paths: list, dest: Path, progress: Progress) -> None:
    part = part_path(dest)
    try:
        with open(part, "w", encoding="utf-8", newline="\n") as f:
            for i, p in enumerate(paths):
                progress.check_cancel()
                progress.update(i, len(paths), p.name)
                f.write(f"===== {p.name} =====\n{_read_text(p).rstrip()}\n\n")
        os.replace(part, dest)
    finally:
        if part.exists():
            part.unlink()


def _merge_via_pdf(paths: list, fmt: str, dest: Path, tools: Tools, opts: dict, progress: Progress) -> None:
    fitz = get_fitz()
    n = len(paths)
    with tempfile.TemporaryDirectory(prefix="radialdrop_merge_") as t:
        tmp = Path(t)
        pdfs = []
        for i, p in enumerate(paths):
            progress.check_cancel()
            progress.update(i, n + 1, p.name)
            kind = kind_of(p)
            if kind == "pdf":
                pdfs.append(p)
            elif kind == "image":
                pdfs.append(_image_to_pdf(p, tmp / f"{i:03d}.pdf"))
            elif kind == "office":
                sub = tmp / f"office_{i}"
                sub.mkdir()
                pdfs.append(_office_to_pdf(p, sub, tools))
            else:
                raise ServiceError(f"Tipe file tidak didukung: {p.name}")
        merged = tmp / "merged.pdf"
        out = fitz.open()
        try:
            for pdf in pdfs:
                with fitz.open(str(pdf)) as d:
                    if d.needs_pass:
                        raise ServiceError(f"{Path(pdf).name} dilindungi password")
                    out.insert_pdf(d)
            out.save(str(merged))
        finally:
            out.close()
        progress.update(n, n + 1, "menulis hasil")
        if fmt == "pdf":
            _finalize(merged, dest)
        elif fmt == "pptx":
            _pdf_to_pptx(merged, dest, tmp, opts, progress)
        elif fmt == "docx":
            _pdf_to_docx(merged, dest, tmp)
        else:
            raise ServiceError(f"Format gabungan tidak dikenal: {fmt}")


def merge_files(paths: list, fmt: str, dest: Path, policy: ConflictPolicy, progress: Progress,
                tools: Tools, opts: Optional[dict] = None) -> TaskResult:
    opts = opts or {}
    paths = [Path(p) for p in paths]
    result = TaskResult(f"Gabung ke {fmt.upper()}")
    final = apply_policy(dest, policy)
    if final is None:
        result.items.append(ItemResult(paths[0], status="skipped", message="Dilewati (nama sudah ada)"))
        return result
    try:
        if len(paths) < 2:
            raise ServiceError("Minimal 2 file untuk digabung")
        bad = [p.name for p in paths if not mergeable(p, fmt)]
        if bad:
            raise ServiceError(f"Tidak cocok untuk {fmt.upper()}: {', '.join(bad[:3])}")
        final.parent.mkdir(parents=True, exist_ok=True)
        if final.exists() and opts.get("trash_overwritten", True):
            trash_existing(final)
        if fmt == "txt":
            _merge_txt(paths, final, progress)
        else:
            _merge_via_pdf(paths, fmt, final, tools, opts, progress)
        result.items.append(ItemResult(paths[0], final, "ok", f"{len(paths)} file digabung"))
    except ServiceError as e:
        log.error("Gabung gagal: %s", e)
        result.items.append(ItemResult(paths[0], status="failed", message=str(e)))
    progress.update(1, 1, "")
    return result
