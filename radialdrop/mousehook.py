"""Hook mouse global (WH_MOUSE_LL): deteksi 'modifier + klik kiri' dan klik di mana saja.

Hook tidak menelan event (klik tetap diteruskan ke Explorer). Callback hanya memancarkan sinyal Qt.
"""
from __future__ import annotations

import logging
import os

from PySide6.QtCore import QThread, Signal

log = logging.getLogger(__name__)

WH_MOUSE_LL, WM_LBUTTONDOWN, WM_LBUTTONUP, WM_RBUTTONDOWN, WM_QUIT = 14, 0x0201, 0x0202, 0x0204, 0x0012
VK = {"ctrl": 0x11, "shift": 0x10, "alt": 0x12}


def parse_trigger(text: str):
    """'Ctrl' / 'Ctrl+Shift' / 'Alt' -> {'ctrl'}, ... ; kosong -> None (nonaktif)."""
    parts = {p.strip().lower() for p in (text or "").split("+") if p.strip()}
    if not parts:
        return None
    if not parts <= set(VK):
        raise ValueError("Pemicu mouse hanya boleh kombinasi Ctrl, Shift, Alt")
    return parts


class MouseHookThread(QThread):
    mouseDown = Signal(int, int)        # klik kiri/kanan di mana saja (koordinat fisik)
    triggerClick = Signal(int, int)     # modifier + klik kiri (tanpa drag), saat tombol dilepas
    failed = Signal(str)

    def __init__(self, required: set):
        super().__init__()
        self.required = required
        self._tid = None

    def run(self) -> None:
        if os.name != "nt":
            return
        import ctypes
        from ctypes import wintypes
        u32, k32 = ctypes.windll.user32, ctypes.windll.kernel32
        self._tid = k32.GetCurrentThreadId()

        class MSLLHOOKSTRUCT(ctypes.Structure):
            _fields_ = [("x", ctypes.c_long), ("y", ctypes.c_long), ("mouseData", wintypes.DWORD),
                        ("flags", wintypes.DWORD), ("time", wintypes.DWORD),
                        ("dwExtraInfo", ctypes.c_size_t)]

        LRESULT = ctypes.c_ssize_t
        HOOKPROC = ctypes.WINFUNCTYPE(LRESULT, ctypes.c_int, wintypes.WPARAM, wintypes.LPARAM)
        u32.SetWindowsHookExW.argtypes = [ctypes.c_int, HOOKPROC, wintypes.HINSTANCE, wintypes.DWORD]
        u32.SetWindowsHookExW.restype = wintypes.HHOOK
        u32.CallNextHookEx.argtypes = [wintypes.HHOOK, ctypes.c_int, wintypes.WPARAM, wintypes.LPARAM]
        u32.CallNextHookEx.restype = LRESULT
        u32.GetAsyncKeyState.argtypes = [ctypes.c_int]
        state = {"down": None}

        def mods_match() -> bool:
            have = {k: bool(u32.GetAsyncKeyState(v) & 0x8000) for k, v in VK.items()}
            return all(have[m] for m in self.required) and not any(v for k, v in have.items() if k not in self.required)

        def proc(n_code, w_param, l_param):
            try:
                if n_code == 0:
                    info = ctypes.cast(l_param, ctypes.POINTER(MSLLHOOKSTRUCT)).contents
                    if not (info.flags & 0x1):      # abaikan event buatan (injected)
                        if w_param in (WM_LBUTTONDOWN, WM_RBUTTONDOWN):
                            self.mouseDown.emit(info.x, info.y)
                        if w_param == WM_LBUTTONDOWN:
                            state["down"] = (info.x, info.y) if mods_match() else None
                        elif w_param == WM_LBUTTONUP and state["down"]:
                            dx, dy = info.x - state["down"][0], info.y - state["down"][1]
                            state["down"] = None
                            if dx * dx + dy * dy <= 36:   # bukan drag
                                self.triggerClick.emit(info.x, info.y)
            except Exception:
                log.exception("Mouse hook error")
            return u32.CallNextHookEx(None, n_code, w_param, l_param)

        cb = HOOKPROC(proc)
        hook = u32.SetWindowsHookExW(WH_MOUSE_LL, cb, k32.GetModuleHandleW(None), 0)
        if not hook:
            self.failed.emit("Pemicu mouse gagal dipasang (diblokir antivirus/kebijakan?).")
            return
        msg = wintypes.MSG()
        while u32.GetMessageW(ctypes.byref(msg), None, 0, 0) > 0:
            pass
        u32.UnhookWindowsHookEx(hook)

    def stop(self) -> None:
        if os.name == "nt" and self._tid:
            import ctypes
            ctypes.windll.user32.PostThreadMessageW(self._tid, WM_QUIT, 0, 0)
        self.wait(2000)
