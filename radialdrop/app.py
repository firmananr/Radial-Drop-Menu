"""Bootstrap aplikasi: tray, orb, hotkey, controller."""
from __future__ import annotations

import logging
import os
import sys
import tempfile

from PySide6.QtCore import QLockFile, QUrl, Qt
from PySide6.QtGui import QAction, QDesktopServices, QGuiApplication
from PySide6.QtWidgets import QApplication, QMenu, QMessageBox, QSystemTrayIcon

from . import __version__
from .config import APP_NAME, Config, log_path
from .controller import Controller
from .hotkey import HotkeyThread
from .mousehook import MouseHookThread, parse_trigger
from .logging_setup import setup_logging
from .services.external import Tools, dependency_report
from .ui.dialogs import SettingsDialog
from .ui.orb import Orb
from .ui.theme import make_icon
from .ui.toast import ToastManager

log = logging.getLogger(__name__)


def run() -> int:
    setup_logging()
    QGuiApplication.setHighDpiScaleFactorRoundingPolicy(Qt.HighDpiScaleFactorRoundingPolicy.PassThrough)
    app = QApplication(sys.argv)
    app.setApplicationName(APP_NAME)
    app.setQuitOnLastWindowClosed(False)

    lock = QLockFile(os.path.join(tempfile.gettempdir(), "RadialDrop.lock"))
    if not lock.tryLock(100):
        QMessageBox.information(None, APP_NAME, "RadialDrop sudah berjalan (cek ikon di system tray).")
        return 0

    cfg = Config()
    toasts = ToastManager(log_path())
    ctl = Controller(cfg, toasts)
    icon = make_icon()
    app.setWindowIcon(icon)

    orb = Orb(cfg.get("accent"))
    orb.place(cfg.get("orb_pos"))
    orb.dragEntered.connect(ctl.open_for_drag)
    orb.dragLeft.connect(ctl.menu.arm_drag_timeout)
    orb.filesDropped.connect(lambda paths, pos: (ctl.menu.cancel(), ctl.open_for_files(paths, pos)))
    orb.clicked.connect(ctl.open_for_clipboard)
    orb.moved.connect(lambda p: cfg.set("orb_pos", [p.x(), p.y()]))

    hk_state = {"thread": None}

    def start_hotkeys() -> None:
        if hk_state["thread"]:
            hk_state["thread"].stop()
        t = HotkeyThread({1: cfg.get("hotkey_menu"), 2: cfg.get("hotkey_paste")})
        t.triggered.connect(lambda hid: ctl.open_for_clipboard() if hid == 1 else ctl.open_for_paste())
        t.failed.connect(lambda m: toasts.message("Hotkey", m, "warning"))
        t.start()
        hk_state["thread"] = t

    mouse_state = {"thread": None}

    def start_mouse() -> None:
        if mouse_state["thread"]:
            mouse_state["thread"].stop()
            mouse_state["thread"] = None
        try:
            req = parse_trigger(cfg.get("mouse_trigger"))
        except ValueError as e:
            toasts.message("Pemicu mouse", str(e), "warning")
            return
        if not req:
            return
        t = MouseHookThread(req)
        t.triggerClick.connect(ctl.handle_trigger_click)
        t.mouseDown.connect(ctl.handle_mouse_down)
        t.failed.connect(lambda m: toasts.message("Pemicu mouse", m, "warning"))
        t.start()
        mouse_state["thread"] = t

    def open_settings() -> None:
        if SettingsDialog(cfg).exec():
            orb.setVisible(bool(cfg.get("show_orb")))
            start_hotkeys()
            start_mouse()
            toasts.message("Pengaturan", "Tersimpan.", "success")

    def show_deps() -> None:
        rows = "\n".join(f"{'OK ' if ok else 'XX '} {n}: {d}" for n, ok, d in dependency_report(Tools.from_config(cfg)))
        QMessageBox.information(None, "Dependensi", rows)

    def toggle_orb() -> None:
        v = not orb.isVisible()
        orb.setVisible(v)
        cfg.set("show_orb", v)

    def quit_app() -> None:
        for st in (hk_state, mouse_state):
            if st["thread"]:
                st["thread"].stop()
        tray.hide()
        app.quit()

    tray_menu = QMenu()
    for text, slot in (
        (f"Menu untuk file di clipboard ({cfg.get('hotkey_menu')})", ctl.open_for_clipboard),
        (f"Paste buffer... ({cfg.get('hotkey_paste')})", ctl.open_for_paste),
        ("Tampilkan/sembunyikan orb", toggle_orb),
        ("Pengaturan...", open_settings),
        ("Cek dependensi", show_deps),
        ("Buka file log", lambda: QDesktopServices.openUrl(QUrl.fromLocalFile(str(log_path())))),
    ):
        a = QAction(text, tray_menu)
        a.triggered.connect(slot)
        tray_menu.addAction(a)
    tray_menu.addSeparator()
    q = QAction("Keluar", tray_menu)
    q.triggered.connect(quit_app)
    tray_menu.addAction(q)

    tray = QSystemTrayIcon(icon)
    tray.setToolTip(f"{APP_NAME} {__version__}")
    tray.setContextMenu(tray_menu)
    tray.show()
    orb.set_context_menu(tray_menu)
    if cfg.get("show_orb"):
        orb.show()
    start_hotkeys()
    start_mouse()
    trig = cfg.get("mouse_trigger")
    toasts.message(f"{APP_NAME} aktif", (f"{trig}+klik file di Explorer" if trig else "Drag file ke orb"), "info")
    log.info("RadialDrop %s dimulai", __version__)
    code = app.exec()
    lock.unlock()
    return code
