"""Kompresi: ZIP, 7z, gambar (lossy/lossless), PDF (Ghostscript bila ada, fallback PyMuPDF)."""
from __future__ import annotations

import logging
import os
import subprocess
import zipfile
from datetime import datetime
from pathlib import Path
from typing import Optional

from PIL import Image

from ..models import ConflictPolicy, ItemResult, TaskResult
from .common import (Progress, ServiceError, apply_policy, human_size, norm, part_path,
                     run_batch, trash_existing)
from .external import Tools, get_fitz

log = logging.getLogger(__name__)

IMG_COMPRESS_EXTS = {".jpg", ".jpeg", ".png", ".webp"}


# ---------------------------------------------------------------- arsip
def plan_archive(paths: list, ext: str, out_dir: Optional[Path] = None) -> Path:
    paths = [Path(p) for p in paths]
    base = Path(out_dir) if out_dir else paths[0].parent
    if len(paths) == 1:
        name = paths[0].name if paths[0].is_dir() else paths[0].stem
    else:
        name = f"archive_{datetime.now():%Y%m%d_%H%M%S}"
    return base / f"{name}.{ext}"


def _collect(paths: list, exclude: set) -> list:
    entries = []
    for p in paths:
        p = Path(p)
        if p.is_dir():
            for dp, dn, fn in os.walk(p):
                dpp = Path(dp)
                rel = dpp.relative_to(p)
                if not fn and not dn:
                    entries.append((dpp, (Path(p.name) / rel).as_posix()))
                for f in fn:
                    fp = dpp / f
                    if norm(fp) in exclude:
                        continue
                    entries.append((fp, (Path(p.name) / rel / f).as_posix()))
        elif p.exists():
            entries.append((p, p.name))
    return entries


def compress_archive(paths: list, fmt: str, dest: Path, policy: ConflictPolicy,
                     progress: Progress, opts: Optional[dict] = None) -> TaskResult:
    opts = opts or {}
    paths = [Path(p) for p in paths]
    result = TaskResult(f"Kompres ke {fmt.upper()}")
    final = apply_policy(dest, policy)
    if final is None:
        result.items.append(ItemResult(paths[0], status="skipped", message="Dilewati (arsip sudah ada)"))
        return result
    part = part_path(final)
    final.parent.mkdir(parents=True, exist_ok=True)
    entries = _collect(paths, {norm(final), norm(part)})
    if not entries:
        result.items.append(ItemResult(paths[0], status="failed", message="Tidak ada file untuk dikompres"))
        return result
    total = len(entries)
    try:
        if fmt == "zip":
            with zipfile.ZipFile(part, "w", zipfile.ZIP_DEFLATED, compresslevel=9) as zf:
                for i, (fp, arc) in enumerate(entries):
                    progress.check_cancel()
                    progress.update(i, total, fp.name)
                    zf.write(fp, arc)
        elif fmt == "7z":
            try:
                import py7zr
            except ImportError:
                raise ServiceError("Modul 'py7zr' belum terpasang. Jalankan: pip install py7zr")
            with py7zr.SevenZipFile(part, "w") as z:
                for i, (fp, arc) in enumerate(entries):
                    progress.check_cancel()
                    progress.update(i, total, fp.name)
                    z.write(fp, arc)
        else:
            raise ServiceError(f"Format arsip tidak dikenal: {fmt}")
        if final.exists() and opts.get("trash_overwritten", True):
            trash_existing(final)
        os.replace(part, final)
    except ServiceError as e:
        result.items.append(ItemResult(paths[0], status="failed", message=str(e)))
        return result
    finally:
        if part.exists():
            part.unlink()
    before = sum(fp.stat().st_size for fp, _ in entries if fp.is_file())
    after = final.stat().st_size
    result.items.append(ItemResult(paths[0], final, "ok",
                                   f"{len(entries)} entri, {human_size(before)} -> {human_size(after)}"))
    progress.update(total, total, "")
    return result


# ---------------------------------------------------------------- gambar
def _compress_image(src: Path, dest: Path, lossless: bool, quality: int):
    ext = src.suffix.lower()
    if ext not in IMG_COMPRESS_EXTS:
        raise ServiceError(f"Format {ext or '?'} tidak didukung untuk kompres gambar (JPG/PNG/WEBP).")
    before = src.stat().st_size
    part = part_path(dest)
    try:
        with Image.open(src) as im:
            im.load()
            exif, icc = im.info.get("exif"), im.info.get("icc_profile")
            extra = {}
            if icc:
                extra["icc_profile"] = icc
            if ext in (".jpg", ".jpeg"):
                img = im if im.mode in ("RGB", "L") else im.convert("RGB")
                kw = dict(format="JPEG", optimize=True, **extra)
                if exif:
                    kw["exif"] = exif
                if lossless and img is im and im.format == "JPEG":
                    kw["quality"] = "keep"
                else:
                    kw.update(quality=quality, progressive=True)
                img.save(part, **kw)
            elif ext == ".png":
                if lossless:
                    im.save(part, format="PNG", optimize=True, compress_level=9, **extra)
                else:
                    colors = max(16, min(256, int(quality * 2.56)))
                    has_alpha = im.mode in ("RGBA", "LA", "PA") or "transparency" in im.info
                    if has_alpha:
                        q = im.convert("RGBA").quantize(colors=colors, method=Image.Quantize.FASTOCTREE)
                    else:
                        q = im.convert("RGB").quantize(colors=colors)
                    q.save(part, format="PNG", optimize=True)
            else:  # webp
                if lossless:
                    im.save(part, format="WEBP", lossless=True, quality=100, method=6)
                else:
                    im.save(part, format="WEBP", quality=quality, method=6)
        after = part.stat().st_size
        if after >= before:
            return None
        os.replace(part, dest)
        return before, after
    finally:
        if part.exists():
            part.unlink()


# ---------------------------------------------------------------- pdf
def _compress_pdf(src: Path, dest: Path, tools: Tools, preset: str):
    before = src.stat().st_size
    part = part_path(dest)
    try:
        done = False
        if tools.ghostscript:
            cmd = [str(tools.ghostscript), "-sDEVICE=pdfwrite", "-dCompatibilityLevel=1.5",
                   f"-dPDFSETTINGS=/{preset}", "-dNOPAUSE", "-dQUIET", "-dBATCH", "-dSAFER",
                   f"-sOutputFile={part}", str(src)]
            proc = subprocess.run(cmd, capture_output=True, text=True, timeout=600,
                                  creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
            done = proc.returncode == 0 and part.exists()
            if not done:
                log.warning("Ghostscript gagal (%s), fallback PyMuPDF: %s", proc.returncode, proc.stderr[:200])
        if not done:
            fitz = get_fitz()
            with fitz.open(str(src)) as doc:
                if doc.needs_pass:
                    raise ServiceError("PDF dilindungi password.")
                try:
                    doc.rewrite_images(dpi_threshold=150, dpi_target=110, quality=60)
                except Exception as e:  # versi PyMuPDF lama
                    log.info("rewrite_images tidak tersedia: %s", e)
                doc.save(str(part), garbage=4, deflate=True, clean=True)
        after = part.stat().st_size
        if after >= before:
            return None
        os.replace(part, dest)
        return before, after
    except subprocess.TimeoutExpired:
        raise ServiceError("Ghostscript timeout.")
    finally:
        if part.exists():
            part.unlink()


def _is_supported(p: Path, mode: str) -> bool:
    ext = p.suffix.lower()
    if not p.is_file():
        return False
    return ext == ".pdf" if mode == "pdf" else ext in IMG_COMPRESS_EXTS


def plan_compress_each(paths: list, mode: str, out_dir: Optional[Path] = None) -> list:
    pairs = []
    for p in map(Path, paths):
        if _is_supported(p, mode):
            base = Path(out_dir) if out_dir else p.parent
            pairs.append((p, base / f"{p.stem}_compressed{p.suffix}"))
    return pairs


def compress_files(paths: list, mode: str, out_dir: Optional[Path], policy: ConflictPolicy,
                   progress: Progress, tools: Tools, opts: Optional[dict] = None) -> TaskResult:
    """mode: img_lossy | img_lossless | pdf"""
    opts = opts or {}
    quality = int(opts.get("image_quality", 75))
    preset = str(opts.get("pdf_quality", "ebook"))

    def worker(src, _i, _n):
        src = Path(src)
        if not _is_supported(src, mode):
            return ItemResult(src, status="skipped", message="Bukan tipe file yang cocok untuk mode ini")
        base = Path(out_dir) if out_dir else src.parent
        dest = base / f"{src.stem}_compressed{src.suffix}"
        final = apply_policy(dest, policy)
        if final is None:
            return ItemResult(src, status="skipped", message="Dilewati (nama sudah ada)")
        if final.exists() and opts.get("trash_overwritten", True):
            trash_existing(final)
        base.mkdir(parents=True, exist_ok=True)
        if mode == "pdf":
            res = _compress_pdf(src, final, tools, preset)
        else:
            res = _compress_image(src, final, mode == "img_lossless", quality)
        if res is None:
            return ItemResult(src, status="skipped", message="Sudah optimal (hasil tidak lebih kecil)")
        b, a = res
        return ItemResult(src, final, "ok", f"{human_size(b)} -> {human_size(a)} (-{(1 - a / b) * 100:.0f}%)")

    return run_batch("Kompres", list(paths), worker, progress)
