"""Buffer internal untuk alur Copy -> Paste ke folder pilihan."""
from __future__ import annotations

from pathlib import Path


class FileBuffer:
    def __init__(self):
        self._paths: list = []

    def set(self, paths: list) -> None:
        self._paths = [Path(p) for p in paths]

    def valid(self) -> list:
        return [p for p in self._paths if p.exists()]

    def clear(self) -> None:
        self._paths = []

    def __len__(self) -> int:
        return len(self._paths)


buffer = FileBuffer()
