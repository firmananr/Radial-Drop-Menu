"""Konversi format.

Rute:
  gambar -> png/jpg/webp      : Pillow
  gambar -> pdf               : Pillow
  pdf    -> png/jpg/webp      : PyMuPDF (render per halaman)
  pdf    -> docx              : pdf2docx (layout rekonstruksi, bukan OCR)
  pdf    -> pptx              : PyMuPDF render + python-pptx (slide berisi gambar halaman)
  docx/pptx/xlsx/odt/... -> pdf : LibreOffice headless (WAJIB terpasang)
  office -> format lain       : office -> pdf -> (rute pdf di atas)
"""
from __future__ import annotations

import logging
import os
import shutil
import subprocess
import tempfile
from pathlib import Path
from typing import Optional

from PIL import Image, ImageOps

from ..models import ConflictPolicy, ItemResult, TaskResult
from .common import (Progress, ServiceError, apply_policy, part_path, run_batch,
                     trash_existing)
from .external import Tools, get_fitz

log = logging.getLogger(__name__)

IMAGE_EXTS = {".png", ".jpg", ".jpeg", ".webp", ".bmp", ".gif", ".tif", ".tiff", ".ico"}
OFFICE_EXTS = {".docx", ".doc", ".odt", ".rtf", ".pptx", ".ppt", ".odp", ".xlsx", ".xls", ".ods"}
IMG_TARGETS = ("png", "jpg", "webp")
ALL_TARGETS = ("png", "jpg", "webp", "pdf", "docx", "pptx")
_ALIAS = {"jpeg": "jpg", "tif": "tiff"}
_PIL_FMT = {"png": "PNG", "jpg": "JPEG", "webp": "WEBP"}


def fmt_of(path: Path) -> str:
    ext = Path(path).suffix.lower().lstrip(".")
    return _ALIAS.get(ext, ext)


def kind_of(path: Path) -> Optional[str]:
    ext = Path(path).suffix.lower()
    if ext in IMAGE_EXTS:
        return "image"
    if ext == ".pdf":
        return "pdf"
    if ext in OFFICE_EXTS:
        return "office"
    return None


def can_convert(src: Path, target: str) -> bool:
    return Path(src).is_file() and kind_of(src) is not None and fmt_of(src) != target


def _pdf_pages(pdf: Path) -> int:
    try:
        fitz = get_fitz()
        with fitz.open(str(pdf)) as d:
            return d.page_count
    except Exception:
        return 0


def plan_output(src: Path, target: str, out_dir: Optional[Path] = None) -> Path:
    base = Path(out_dir) if out_dir else Path(src).parent
    kind = kind_of(src)
    if target in IMG_TARGETS and kind in ("pdf", "office"):
        if kind == "pdf" and _pdf_pages(src) == 1:
            return base / f"{Path(src).stem}.{target}"
        return base / f"{Path(src).stem}_{target}"          # folder berisi page_001.ext ...
    return base / f"{Path(src).stem}.{target}"


def plan_convert(paths: list, target: str, out_dir: Optional[Path] = None) -> list:
    return [(Path(p), plan_output(Path(p), target, out_dir)) for p in paths if can_convert(Path(p), target)]


# ---------------------------------------------------------------- gambar
def _flatten(img: Image.Image) -> Image.Image:
    has_alpha = img.mode in ("RGBA", "LA", "PA") or (img.mode == "P" and "transparency" in img.info)
    if has_alpha:
        rgba = img.convert("RGBA")
        bg = Image.new("RGB", rgba.size, (255, 255, 255))
        bg.paste(rgba, mask=rgba.getchannel("A"))
        return bg
    return img.convert("RGB")


def _open_image(src: Path) -> Image.Image:
    img = Image.open(src)
    img.load()
    return ImageOps.exif_transpose(img)


def _save_pil(img: Image.Image, out: Path, target: str, quality: int = 92) -> None:
    part = part_path(out)
    kw: dict = {}
    if target == "jpg":
        img = _flatten(img)
        kw = dict(quality=quality, optimize=True)
    elif target == "webp":
        if img.mode not in ("RGB", "RGBA"):
            img = img.convert("RGBA" if "A" in img.getbands() else "RGB")
        kw = dict(quality=90, method=6)
    else:
        if img.mode not in ("RGB", "RGBA", "L", "LA", "P"):
            img = img.convert("RGB")
        kw = dict(optimize=True)
    try:
        img.save(part, format=_PIL_FMT[target], **kw)
        os.replace(part, out)
    finally:
        if part.exists():
            part.unlink()


def _image_to_pdf(src: Path, dest: Path) -> Path:
    img = _flatten(_open_image(src))
    part = part_path(dest)
    try:
        img.save(part, "PDF", resolution=150.0)
        os.replace(part, dest)
    finally:
        if part.exists():
            part.unlink()
    return dest


# ---------------------------------------------------------------- pdf
def _finalize(tmp_file: Path, dest: Path) -> None:
    part = part_path(dest)
    shutil.move(str(tmp_file), str(part))
    os.replace(part, dest)


def _pdf_to_images(pdf: Path, target: str, dest: Path, opts: dict, progress: Progress) -> None:
    fitz = get_fitz()
    dpi = int(opts.get("render_dpi", 150))
    mat = fitz.Matrix(dpi / 72, dpi / 72)
    with fitz.open(str(pdf)) as doc:
        if doc.needs_pass:
            raise ServiceError("PDF dilindungi password.")
        n = doc.page_count
        file_mode = dest.suffix.lower() == f".{target}"
        if not file_mode:
            dest.mkdir(parents=True, exist_ok=True)
        for i in range(n):
            progress.check_cancel()
            pix = doc[i].get_pixmap(matrix=mat, alpha=False)
            img = Image.frombytes("RGB", (pix.width, pix.height), pix.samples)
            out = dest if file_mode else dest / f"page_{i + 1:03d}.{target}"
            _save_pil(img, out, target)


def _pdf_to_docx(pdf: Path, dest: Path, tmp: Path) -> None:
    try:
        from pdf2docx import Converter
    except ImportError:
        raise ServiceError("Modul 'pdf2docx' belum terpasang. Jalankan: pip install pdf2docx")
    out = tmp / "out.docx"
    cv = Converter(str(pdf))
    try:
        cv.convert(str(out))
    finally:
        cv.close()
    _finalize(out, dest)


def _pdf_to_pptx(pdf: Path, dest: Path, tmp: Path, opts: dict, progress: Progress) -> None:
    try:
        from pptx import Presentation
        from pptx.util import Emu
    except ImportError:
        raise ServiceError("Modul 'python-pptx' belum terpasang. Jalankan: pip install python-pptx")
    fitz = get_fitz()
    dpi = int(opts.get("render_dpi", 150))
    mat = fitz.Matrix(dpi / 72, dpi / 72)
    with fitz.open(str(pdf)) as doc:
        if doc.needs_pass:
            raise ServiceError("PDF dilindungi password.")
        if doc.page_count == 0:
            raise ServiceError("PDF kosong.")
        r0 = doc[0].rect
        prs = Presentation()
        prs.slide_width = Emu(int(r0.width * 12700))
        prs.slide_height = Emu(int(r0.height * 12700))
        blank = prs.slide_layouts[6]
        for i in range(doc.page_count):
            progress.check_cancel()
            png = tmp / f"p{i}.png"
            doc[i].get_pixmap(matrix=mat, alpha=False).save(str(png))
            slide = prs.slides.add_slide(blank)
            slide.shapes.add_picture(str(png), 0, 0, width=prs.slide_width, height=prs.slide_height)
        out = tmp / "out.pptx"
        prs.save(str(out))
    _finalize(out, dest)


def _pdf_to(pdf: Path, target: str, dest: Path, tmp: Path, opts: dict, progress: Progress) -> None:
    if target in IMG_TARGETS:
        _pdf_to_images(pdf, target, dest, opts, progress)
    elif target == "docx":
        _pdf_to_docx(pdf, dest, tmp)
    elif target == "pptx":
        _pdf_to_pptx(pdf, dest, tmp, opts, progress)
    else:
        raise ServiceError(f"Target tidak didukung: {target}")


# ---------------------------------------------------------------- office
def _office_to_pdf(src: Path, tmp: Path, tools: Tools) -> Path:
    if not tools.soffice:
        raise ServiceError("LibreOffice tidak ditemukan. Install dari https://www.libreoffice.org "
                           "atau isi path soffice.exe di Pengaturan.")
    outdir = tmp / "office_out"
    outdir.mkdir(exist_ok=True)
    profile = (tmp / "lo_profile").as_uri()
    cmd = [str(tools.soffice), f"-env:UserInstallation={profile}", "--headless", "--norestore",
           "--nolockcheck", "--convert-to", "pdf", "--outdir", str(outdir), str(src)]
    try:
        proc = subprocess.run(cmd, capture_output=True, text=True, timeout=240,
                              creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    except subprocess.TimeoutExpired:
        raise ServiceError(f"LibreOffice timeout (>240 dtk) saat memproses {src.name}.")
    pdf = outdir / f"{src.stem}.pdf"
    if proc.returncode != 0 or not pdf.exists():
        detail = (proc.stderr or proc.stdout or "").strip()[:300]
        raise ServiceError(f"LibreOffice gagal mengonversi {src.name}. {detail}")
    return pdf


# ---------------------------------------------------------------- orkestrasi
def _convert_one(src: Path, target: str, dest: Path, tools: Tools, opts: dict, progress: Progress) -> None:
    kind = kind_of(src)
    dest.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="radialdrop_") as t:
        tmp = Path(t)
        if kind == "image":
            if target in IMG_TARGETS:
                _save_pil(_open_image(src), dest, target, int(opts.get("convert_quality", 92)))
                return
            if target == "pdf":
                _image_to_pdf(src, dest)
                return
            pdf = _image_to_pdf(src, tmp / f"{src.stem}.pdf")
        elif kind == "office":
            pdf = _office_to_pdf(src, tmp, tools)
            if target == "pdf":
                _finalize(pdf, dest)
                return
        else:
            pdf = src
        _pdf_to(pdf, target, dest, tmp, opts, progress)


def convert_all(paths: list, target: str, out_dir: Optional[Path], policy: ConflictPolicy,
                progress: Progress, tools: Tools, opts: Optional[dict] = None) -> TaskResult:
    opts = opts or {}
    target = target.lower()

    def worker(src, _i, _n):
        src = Path(src)
        if not can_convert(src, target):
            return ItemResult(src, status="skipped", message=f"Tidak bisa dikonversi ke {target.upper()}")
        dest = plan_output(src, target, out_dir)
        final = apply_policy(dest, policy)
        if final is None:
            return ItemResult(src, status="skipped", message="Dilewati (nama sudah ada)")
        if final.exists() and final.is_file() and opts.get("trash_overwritten", True):
            trash_existing(final)
        _convert_one(src, target, final, tools, opts, progress)
        return ItemResult(src, final, "ok")

    return run_batch(f"Convert ke {target.upper()}", list(paths), worker, progress)
