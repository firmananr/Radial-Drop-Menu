"""Copy & Move dengan penanganan konflik (overwrite / rename / skip)."""
from __future__ import annotations

import logging
import os
import shutil
from pathlib import Path

from ..models import ConflictPolicy, ItemResult, TaskResult
from .common import (Progress, ServiceError, apply_policy, is_inside, part_path, remove_path,
                     run_batch, same_path, trash_existing, unique_path)

log = logging.getLogger(__name__)
CHUNK = 4 * 1024 * 1024


def plan(paths: list, dest_dir: Path) -> list:
    return [(Path(p), Path(dest_dir) / Path(p).name) for p in paths]


def _copy_file(src: Path, dst: Path, progress: Progress, idx: int, total: int) -> None:
    size = src.stat().st_size
    done = 0
    with open(src, "rb") as fi, open(dst, "wb") as fo:
        while True:
            progress.check_cancel()
            buf = fi.read(CHUNK)
            if not buf:
                break
            fo.write(buf)
            done += len(buf)
            if size:
                progress.update(idx + done / size, total, src.name)
    shutil.copystat(src, dst)


def _copy_tree(src: Path, dst: Path, progress: Progress) -> None:
    def cp(s, d):
        progress.check_cancel()
        return shutil.copy2(s, d)
    shutil.copytree(src, dst, dirs_exist_ok=True, copy_function=cp)


def _one(pair, move: bool, policy: ConflictPolicy, trash: bool, progress: Progress, idx: int, total: int):
    src, dest = Path(pair[0]), Path(pair[1])
    if not src.exists():
        raise ServiceError("Sumber tidak ditemukan")
    dest.parent.mkdir(parents=True, exist_ok=True)
    if src.is_dir() and (is_inside(dest.parent, src) or same_path(dest.parent, src)):
        raise ServiceError("Tidak bisa menyalin/memindahkan folder ke dalam dirinya sendiri")
    if same_path(src, dest):
        if move:
            return ItemResult(src, status="skipped", message="Sudah berada di folder tujuan")
        final = unique_path(dest)           # salin di folder yang sama -> otomatis rename
    else:
        final = apply_policy(dest, policy)
        if final is None:
            return ItemResult(src, status="skipped", message="Dilewati (nama sudah ada)")
    existed = final.exists()
    if existed:
        if trash and trash_existing(final):
            existed = False
        elif src.is_dir() != final.is_dir():
            raise ServiceError("Tujuan sudah ada dengan tipe berbeda (file vs folder)")
    if move and not existed:
        shutil.move(str(src), str(final))
    elif src.is_dir():
        _copy_tree(src, final, progress)
        if move:
            remove_path(src)
    else:
        part = part_path(final)
        try:
            _copy_file(src, part, progress, idx, total)
            os.replace(part, final)
        finally:
            if part.exists():
                part.unlink()
        if move:
            src.unlink()
    return ItemResult(src, final, "ok", "dipindah" if move else "disalin")


def copy_items(pairs: list, policy: ConflictPolicy, progress: Progress, trash: bool = True) -> TaskResult:
    return run_batch("Salin", list(pairs),
                     lambda p, i, n: _one(p, False, policy, trash, progress, i, n), progress)


def move_items(pairs: list, policy: ConflictPolicy, progress: Progress, trash: bool = True) -> TaskResult:
    return run_batch("Pindah", list(pairs),
                     lambda p, i, n: _one(p, True, policy, trash, progress, i, n), progress)
