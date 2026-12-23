"""Membaca file yang sedang dipilih di jendela Explorer (tanpa Ctrl+C), khusus Windows.

Memakai Shell.Application (COM) lewat pywin32. Hanya jendela Explorer biasa (kelas CabinetWClass);
Desktop tidak didukung.
"""
from __future__ import annotations

import ctypes
import os
from pathlib import Path

EXPLORER_CLASS = "CabinetWClass"


def root_window_at(x: int, y: int) -> int:
    if os.name != "nt":
        return 0
    from ctypes import wintypes

    class POINT(ctypes.Structure):
        _fields_ = [("x", ctypes.c_long), ("y", ctypes.c_long)]

    u = ctypes.windll.user32
    u.WindowFromPoint.argtypes = [POINT]
    u.WindowFromPoint.restype = wintypes.HWND
    u.GetAncestor.argtypes = [wintypes.HWND, ctypes.c_uint]
    u.GetAncestor.restype = wintypes.HWND
    h = u.WindowFromPoint(POINT(int(x), int(y)))
    if not h:
        return 0
    return int(u.GetAncestor(h, 2) or 0)   # GA_ROOT


def class_name(hwnd: int) -> str:
    if os.name != "nt" or not hwnd:
        return ""
    buf = ctypes.create_unicode_buffer(256)
    ctypes.windll.user32.GetClassNameW(ctypes.c_void_p(hwnd), buf, 256)
    return buf.value


def is_explorer_window(hwnd: int) -> bool:
    return class_name(hwnd) == EXPLORER_CLASS


def selected_paths(hwnd: int) -> list:
    """File/folder terpilih di jendela Explorer dengan handle hwnd. Raise ImportError bila pywin32 tidak ada."""
    import win32com.client  # type: ignore
    shell = win32com.client.Dispatch("Shell.Application")
    for w in shell.Windows():
        try:
            if int(w.HWND) != int(hwnd):
                continue
            items = w.Document.SelectedItems()
            paths = []
            for i in range(items.Count):
                p = Path(items.Item(i).Path)
                if p.exists():
                    paths.append(p)
            if paths:                      # Win11 bertab: ambil tab pertama yang punya pilihan
                return paths
        except Exception:
            continue
    return []
