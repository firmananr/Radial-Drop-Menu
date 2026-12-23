from __future__ import annotations

import logging
import os
import shutil
import stat
import sys
import threading
from dataclasses import dataclass
from pathlib import Path
from typing import Callable, Optional

from ..models import ConflictPolicy, ItemResult, TaskResult

log = logging.getLogger(__name__)


class Cancelled(Exception):
    """Pengguna membatalkan job."""


class ServiceError(Exception):
    """Error dengan pesan yang aman/jelas untuk ditampilkan ke pengguna."""


class Progress:
    """Pembungkus callback progres + pembatalan (thread-safe)."""

    def __init__(self, callback: Optional[Callable[[int, str], None]] = None,
                 cancel_event: Optional[threading.Event] = None):
        self._cb = callback
        self._cancel = cancel_event or threading.Event()

    def update(self, done: float, total: float, text: str = "") -> None:
        if self._cb:
            pct = int(max(0, min(100, done * 100 / total))) if total else 0
            self._cb(pct, text)

    def check_cancel(self) -> None:
        if self._cancel.is_set():
            raise Cancelled()


# ---------------------------------------------------------------- path utils
def norm(p: Path | str) -> str:
    return os.path.normcase(os.path.abspath(str(p)))


def same_path(a: Path, b: Path) -> bool:
    return norm(a) == norm(b)


def is_inside(child: Path, parent: Path) -> bool:
    try:
        Path(child).resolve().relative_to(Path(parent).resolve())
        return True
    except ValueError:
        return False


def unique_path(path: Path) -> Path:
    """'a.txt' -> 'a (1).txt' bila sudah ada."""
    path = Path(path)
    if not path.exists():
        return path
    stem, suffix = (path.name, "") if path.is_dir() else (path.stem, path.suffix)
    i = 1
    while True:
        cand = path.with_name(f"{stem} ({i}){suffix}")
        if not cand.exists():
            return cand
        i += 1


@dataclass
class Conflict:
    src: Path
    dest: Path
    rename_to: Path


def find_conflicts(pairs: list) -> list:
    """Daftar (src, dest) yang dest-nya sudah ada (kecuali src == dest)."""
    out = []
    for src, dest in pairs:
        if Path(dest).exists() and not same_path(src, dest):
            out.append(Conflict(Path(src), Path(dest), unique_path(Path(dest))))
    return out


def apply_policy(dest: Path, policy: ConflictPolicy) -> Optional[Path]:
    """Mengembalikan path final, atau None bila harus dilewati."""
    dest = Path(dest)
    if not dest.exists():
        return dest
    if policy == ConflictPolicy.SKIP:
        return None
    if policy == ConflictPolicy.RENAME:
        return unique_path(dest)
    return dest  # OVERWRITE


def trash_existing(dest: Path) -> bool:
    """Kirim file/folder lama ke Recycle Bin sebelum ditimpa. True bila berhasil."""
    try:
        import send2trash
        send2trash.send2trash(os.path.abspath(str(dest)))
        return True
    except Exception as e:  # drive jaringan/USB tanpa recycle bin, dll.
        log.warning("Tidak bisa mengirim %s ke Recycle Bin: %s", dest, e)
        return False


def remove_path(p: Path) -> None:
    p = Path(p)
    if p.is_symlink() or p.is_file():
        try:
            p.unlink()
        except PermissionError:
            os.chmod(p, stat.S_IWRITE)
            p.unlink()
        return

    def _fix(func, path, _exc):
        os.chmod(path, stat.S_IWRITE)
        func(path)

    if sys.version_info >= (3, 12):
        shutil.rmtree(p, onexc=_fix)
    else:
        shutil.rmtree(p, onerror=_fix)


def part_path(dest: Path) -> Path:
    return Path(dest).with_name(Path(dest).name + ".part")


def human_size(n: float) -> str:
    for unit in ("B", "KB", "MB", "GB", "TB"):
        if n < 1024 or unit == "TB":
            return f"{n:.0f} {unit}" if unit == "B" else f"{n:.1f} {unit}"
        n /= 1024
    return f"{n} B"


# ---------------------------------------------------------------- batch runner
def _src_of(item) -> Path:
    return Path(item[0]) if isinstance(item, (tuple, list)) else Path(item)


def run_batch(title: str, items: list, worker: Callable, progress: Progress) -> TaskResult:
    """Jalankan worker(item, index, total)->ItemResult untuk tiap item, tahan error per item."""
    result = TaskResult(title)
    total = len(items)
    for i, item in enumerate(items):
        try:
            progress.check_cancel()
        except Cancelled:
            result.cancelled = True
            break
        src = _src_of(item)
        progress.update(i, total, src.name)
        try:
            res = worker(item, i, total)
        except Cancelled:
            result.cancelled = True
            break
        except ServiceError as e:
            log.error("%s | %s: %s", title, src, e)
            res = ItemResult(src, status="failed", message=str(e))
        except Exception as e:
            log.exception("%s | %s gagal", title, src)
            res = ItemResult(src, status="failed", message=f"{type(e).__name__}: {e}")
        result.items.append(res)
    progress.update(total, total, "")
    return result
