"""Model data bersama (tanpa dependensi Qt supaya services bisa dites murni)."""
from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum
from pathlib import Path
from typing import Optional


class ConflictPolicy(str, Enum):
    OVERWRITE = "overwrite"
    RENAME = "rename"
    SKIP = "skip"


@dataclass
class ItemResult:
    source: Path
    output: Optional[Path] = None
    status: str = "ok"          # ok | skipped | failed
    message: str = ""


@dataclass
class TaskResult:
    title: str
    items: list = field(default_factory=list)
    cancelled: bool = False

    def _count(self, status: str) -> int:
        return sum(1 for i in self.items if i.status == status)

    @property
    def ok_count(self) -> int:
        return self._count("ok")

    @property
    def failed_count(self) -> int:
        return self._count("failed")

    @property
    def skipped_count(self) -> int:
        return self._count("skipped")

    @property
    def summary(self) -> str:
        parts = [f"{self.ok_count} berhasil"]
        if self.failed_count:
            parts.append(f"{self.failed_count} gagal")
        if self.skipped_count:
            parts.append(f"{self.skipped_count} dilewati")
        if self.cancelled:
            parts.append("dibatalkan")
        return ", ".join(parts)

    @property
    def open_dir(self) -> Optional[Path]:
        for i in self.items:
            if i.status == "ok" and i.output:
                o = Path(i.output)
                return o if o.is_dir() else o.parent
        return None

    def details(self) -> str:
        icon = {"ok": "[OK]", "skipped": "[SKIP]", "failed": "[GAGAL]"}
        return "\n".join(
            f"{icon.get(i.status, '[?]')} {Path(i.source).name}"
            + (f" -> {Path(i.output).name}" if i.output else "")
            + (f": {i.message}" if i.message else "")
            for i in self.items
        )


@dataclass
class MenuItem:
    key: str                       # "aksi:argumen", mis. "convert:png"
    label: str
    hint: str = ""
    children: Optional[list] = None
    payload: dict = field(default_factory=dict)
