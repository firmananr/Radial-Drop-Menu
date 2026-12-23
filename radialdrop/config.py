"""Konfigurasi JSON di %APPDATA%\\RadialDrop\\config.json."""
from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Any

APP_NAME = "RadialDrop"


def app_dir() -> Path:
    base = os.environ.get("APPDATA") or str(Path.home() / ".config")
    d = Path(base) / APP_NAME
    d.mkdir(parents=True, exist_ok=True)
    return d


def log_path() -> Path:
    d = app_dir() / "logs"
    d.mkdir(parents=True, exist_ok=True)
    return d / "radialdrop.log"


DEFAULTS: dict[str, Any] = {
    "hotkey_menu": "Ctrl+Alt+Space",   # menu radial untuk file di clipboard Explorer
    "hotkey_paste": "Ctrl+Alt+V",      # menu radial untuk paste buffer
    "mouse_trigger": "Ctrl",           # Ctrl+klik kiri di Explorer; kosong = nonaktif
    "show_orb": False,                 # orb pemicu drag (opsional, default mati)
    "orb_pos": None,                   # [x, y]
    "favorites": [],                   # folder favorit (pin)
    "output_dir": "",                  # kosong = folder sumber
    "image_quality": 75,
    "pdf_quality": "ebook",            # screen | ebook | printer
    "render_dpi": 150,
    "trash_overwritten": True,         # file yang ditimpa dikirim ke Recycle Bin dulu
    "confirm_recycle": True,
    "soffice_path": "",
    "ghostscript_path": "",
    "last_dir": "",
    "accent": "#7C6CF6",
}


class Config:
    def __init__(self, path: Path | None = None):
        self.path = path or (app_dir() / "config.json")
        self.data: dict[str, Any] = dict(DEFAULTS)
        self.load()

    def load(self) -> None:
        try:
            raw = json.loads(self.path.read_text(encoding="utf-8"))
            for k, v in raw.items():
                if k in DEFAULTS:
                    self.data[k] = v
        except FileNotFoundError:
            pass
        except Exception:  # file rusak -> pakai default
            pass

    def save(self) -> None:
        tmp = self.path.with_suffix(".tmp")
        tmp.write_text(json.dumps(self.data, indent=2, ensure_ascii=False), encoding="utf-8")
        os.replace(tmp, self.path)

    def get(self, key: str) -> Any:
        return self.data.get(key, DEFAULTS.get(key))

    def set(self, key: str, value: Any, save: bool = True) -> None:
        self.data[key] = value
        if save:
            self.save()
