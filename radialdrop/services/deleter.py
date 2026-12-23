"""Hapus file/folder: default ke Recycle Bin, opsi permanen. Path sistem dilindungi."""
from __future__ import annotations

import logging
import os
from pathlib import Path

from ..models import ItemResult, TaskResult
from .common import Progress, ServiceError, norm, remove_path, run_batch

log = logging.getLogger(__name__)


def _protected() -> set:
    home = Path.home()
    paths = [home, home / "Desktop", home / "Documents", home / "Downloads", home / "Pictures",
             home / "Videos", home / "Music", home / "AppData"]
    for env in ("SystemRoot", "windir", "ProgramFiles", "ProgramFiles(x86)", "ProgramData",
                "USERPROFILE", "APPDATA", "LOCALAPPDATA"):
        v = os.environ.get(env)
        if v:
            paths.append(Path(v))
    return {norm(p) for p in paths}


def is_protected(p: Path) -> bool:
    p = Path(os.path.abspath(str(p)))
    return p.parent == p or norm(p) in _protected()


def delete_paths(paths: list, permanent: bool, progress: Progress) -> TaskResult:
    def worker(p, _i, _n):
        p = Path(p)
        if not (p.exists() or p.is_symlink()):
            raise ServiceError("File/folder tidak ditemukan")
        if is_protected(p):
            raise ServiceError("Lokasi sistem/akar dilindungi dan tidak boleh dihapus")
        if permanent:
            remove_path(p)
            return ItemResult(p, status="ok", message="dihapus permanen")
        try:
            import send2trash
            send2trash.send2trash(os.path.abspath(str(p)))
        except ImportError:
            raise ServiceError("Modul 'send2trash' belum terpasang. Jalankan: pip install send2trash")
        except Exception as e:
            raise ServiceError("Gagal ke Recycle Bin (drive jaringan/USB biasanya tidak punya). "
                               f"Gunakan hapus permanen bila yakin. Detail: {e}")
        return ItemResult(p, status="ok", message="dipindah ke Recycle Bin")

    return run_batch("Hapus permanen" if permanent else "Ke Recycle Bin", list(paths), worker, progress)
