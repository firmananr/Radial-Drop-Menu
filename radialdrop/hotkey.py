"""Hotkey global via Win32 RegisterHotKey (thread sendiri dengan message loop)."""
from __future__ import annotations

import logging
import os

from PySide6.QtCore import QThread, Signal

log = logging.getLogger(__name__)

MOD = {"alt": 0x1, "ctrl": 0x2, "control": 0x2, "shift": 0x4, "win": 0x8, "meta": 0x8}
KEYS = {"space": 0x20, "enter": 0x0D, "tab": 0x09, "esc": 0x1B, "insert": 0x2D, "delete": 0x2E,
        "home": 0x24, "end": 0x23, "pageup": 0x21, "pagedown": 0x22, "`": 0xC0}
WM_HOTKEY, WM_QUIT, MOD_NOREPEAT = 0x0312, 0x0012, 0x4000


def parse_hotkey(text: str) -> tuple:
    mods, vk = 0, None
    for part in [p.strip().lower() for p in text.split("+") if p.strip()]:
        if part in MOD:
            mods |= MOD[part]
        elif part in KEYS:
            vk = KEYS[part]
        elif len(part) == 1 and part.isalnum():
            vk = ord(part.upper())
        elif part.startswith("f") and part[1:].isdigit() and 1 <= int(part[1:]) <= 24:
            vk = 0x6F + int(part[1:])
        else:
            raise ValueError(f"Tombol tidak dikenal: {part}")
    if vk is None or not mods:
        raise ValueError("Hotkey harus berisi minimal 1 modifier (Ctrl/Alt/Shift/Win) dan 1 tombol")
    return mods, vk


class HotkeyThread(QThread):
    triggered = Signal(int)
    failed = Signal(str)

    def __init__(self, bindings: dict):
        super().__init__()
        self.bindings = bindings
        self._tid = None

    def run(self) -> None:
        if os.name != "nt":
            return
        import ctypes
        from ctypes import wintypes
        user32, kernel32 = ctypes.windll.user32, ctypes.windll.kernel32
        self._tid = kernel32.GetCurrentThreadId()
        registered = []
        for hid, combo in self.bindings.items():
            try:
                mods, vk = parse_hotkey(combo)
            except ValueError as e:
                self.failed.emit(f"Hotkey '{combo}' tidak valid: {e}")
                continue
            if user32.RegisterHotKey(None, hid, mods | MOD_NOREPEAT, vk):
                registered.append(hid)
            else:
                self.failed.emit(f"Hotkey '{combo}' gagal didaftarkan (mungkin dipakai aplikasi lain).")
        msg = wintypes.MSG()
        while True:
            r = user32.GetMessageW(ctypes.byref(msg), None, 0, 0)
            if r <= 0:
                break
            if msg.message == WM_HOTKEY:
                self.triggered.emit(int(msg.wParam))
        for hid in registered:
            user32.UnregisterHotKey(None, hid)

    def stop(self) -> None:
        if os.name == "nt" and self._tid:
            import ctypes
            ctypes.windll.user32.PostThreadMessageW(self._tid, WM_QUIT, 0, 0)
        self.wait(2000)
