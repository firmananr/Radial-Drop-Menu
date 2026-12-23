"""Toast kecil bertumpuk di pojok kanan bawah: progres (bisa dibatalkan), sukses (ringkas), peringatan, error."""
from __future__ import annotations

from pathlib import Path
from typing import Callable, Optional

from PySide6.QtCore import QObject, Qt, QTimer, QUrl
from PySide6.QtGui import QDesktopServices, QGuiApplication
from PySide6.QtWidgets import (QFrame, QHBoxLayout, QLabel, QMessageBox, QProgressBar, QPushButton,
                               QVBoxLayout)

COLORS = {"info": "#6C8CFF", "progress": "#7C6CF6", "success": "#3DDC97", "warning": "#F5B942", "error": "#FF5C6C"}
WIDTH = 250


class Toast(QFrame):
    def __init__(self, manager: "ToastManager", title: str, kind: str = "info"):
        super().__init__(None, Qt.WindowType.FramelessWindowHint | Qt.WindowType.WindowStaysOnTopHint
                         | Qt.WindowType.Tool | Qt.WindowType.WindowDoesNotAcceptFocus)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating)
        self.setFixedWidth(WIDTH)
        self.mgr = manager
        self._details = ""
        self._open_dir: Optional[Path] = None
        self._on_cancel: Optional[Callable] = None
        self._timer = QTimer(self, singleShot=True)
        self._timer.timeout.connect(self.dismiss)

        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        self.card = QFrame(self)
        self.card.setObjectName("card")
        outer.addWidget(self.card)
        lay = QVBoxLayout(self.card)
        lay.setContentsMargins(10, 6, 6, 6)
        lay.setSpacing(3)
        head = QHBoxLayout()
        head.setSpacing(4)
        self.title = QLabel(title)
        self.title.setWordWrap(True)
        self.title.setStyleSheet("font-weight:600;font-size:11px;")
        close = QPushButton("x")
        close.setFixedSize(16, 16)
        close.setFlat(True)
        close.setCursor(Qt.CursorShape.PointingHandCursor)
        close.clicked.connect(self.dismiss)
        head.addWidget(self.title, 1)
        head.addWidget(close, 0, Qt.AlignmentFlag.AlignTop)
        lay.addLayout(head)
        self.msg = QLabel("")
        self.msg.setWordWrap(True)
        self.msg.setStyleSheet("color:#C9C9D6;font-size:10px;")
        lay.addWidget(self.msg)
        self.bar = QProgressBar()
        self.bar.setRange(0, 100)
        self.bar.setTextVisible(False)
        self.bar.setFixedHeight(4)
        lay.addWidget(self.bar)
        row = QHBoxLayout()
        row.setSpacing(4)
        row.addStretch(1)
        self.b_cancel = self._btn("Batal", self._cancel)
        self.b_detail = self._btn("Detail", self._show_details)
        self.b_open = self._btn("Buka", self._open_folder)
        self.b_log = self._btn("Log", self._open_log)
        for b in (self.b_cancel, self.b_detail, self.b_open, self.b_log):
            row.addWidget(b)
            b.hide()
        lay.addLayout(row)
        self.msg.setVisible(False)
        self.set_kind(kind)

    def _btn(self, text, slot) -> QPushButton:
        b = QPushButton(text)
        b.setCursor(Qt.CursorShape.PointingHandCursor)
        b.clicked.connect(slot)
        return b

    def set_kind(self, kind: str) -> None:
        c = COLORS.get(kind, COLORS["info"])
        self.card.setStyleSheet(
            f"#card{{background:#1E1E2A;border:1px solid #34344A;border-left:3px solid {c};border-radius:8px;}}"
            "QLabel{color:#F1F1F8;background:transparent;}"
            "QPushButton{color:#DADAF0;background:#2A2A3C;border:1px solid #3A3A52;border-radius:5px;padding:1px 7px;font-size:10px;}"
            "QPushButton:hover{background:#34344C;}"
            f"QProgressBar{{background:#2A2A3C;border:none;border-radius:2px;}}QProgressBar::chunk{{background:{c};border-radius:2px;}}")

    # ---- progres
    def set_progress(self, pct: int, text: str = "") -> None:
        self.bar.setValue(pct)
        if text:
            self.msg.setText(text)
            self.msg.setVisible(True)

    def start_progress(self, on_cancel: Callable) -> None:
        self._on_cancel = on_cancel
        self.b_cancel.show()

    def _cancel(self) -> None:
        if self._on_cancel:
            self._on_cancel()
        self.b_cancel.setEnabled(False)
        self.msg.setText("Membatalkan...")
        self.msg.setVisible(True)

    # ---- hasil
    def finish(self, kind: str, title: str, text: str, details: str = "", open_dir: Optional[Path] = None) -> None:
        self.set_kind(kind)
        self.bar.hide()
        self.b_cancel.hide()
        self._details, self._open_dir = details, open_dir
        first = text.splitlines()[0] if text else ""
        if kind == "success":                      # ringkas: satu baris + tombol kecil 'Buka'
            self.title.setText(f"{title}: {first}" if first else title)
            self.msg.hide()
            self.b_detail.hide()
            self.b_log.hide()
        else:
            self.title.setText(title)
            self.msg.setText(text)
            self.msg.setVisible(bool(text))
            self.b_detail.setVisible(bool(details) and kind != "info")
            self.b_log.setVisible(kind in ("error", "warning"))
        self.b_open.setVisible(bool(open_dir))
        self.adjustSize()
        self.mgr.relayout()
        ms = {"success": 3500, "info": 3500, "warning": 12000}.get(kind)
        if ms:
            self._timer.start(ms)       # error: tetap sampai ditutup

    def _show_details(self) -> None:
        box = QMessageBox(QMessageBox.Icon.Information, "Detail", self.msg.text() or self.title.text())
        box.setDetailedText(self._details)
        box.setWindowFlag(Qt.WindowType.WindowStaysOnTopHint, True)
        box.exec()

    def _open_folder(self) -> None:
        if self._open_dir:
            QDesktopServices.openUrl(QUrl.fromLocalFile(str(self._open_dir)))

    def _open_log(self) -> None:
        QDesktopServices.openUrl(QUrl.fromLocalFile(str(self.mgr.log_file)))

    def dismiss(self) -> None:
        self._timer.stop()
        self.mgr.remove(self)
        self.close()
        self.deleteLater()


class ToastManager(QObject):
    def __init__(self, log_file: Path):
        super().__init__()
        self.log_file = log_file
        self._toasts: list = []

    def _add(self, t: Toast) -> Toast:
        self._toasts.append(t)
        t.adjustSize()
        t.show()
        self.relayout()
        return t

    def progress(self, title: str, on_cancel: Callable) -> Toast:
        t = Toast(self, title, "progress")
        t.start_progress(on_cancel)
        return self._add(t)

    def message(self, title: str, text: str, kind: str = "info", details: str = "") -> Toast:
        t = self._add(Toast(self, title, kind))
        t.finish(kind, title, text, details)
        return t

    def remove(self, t: Toast) -> None:
        if t in self._toasts:
            self._toasts.remove(t)
        self.relayout()

    def relayout(self) -> None:
        g = QGuiApplication.primaryScreen().availableGeometry()
        y = g.bottom() - 10
        for t in reversed(self._toasts):
            t.adjustSize()
            y -= t.height()
            t.move(g.right() - t.width() - 10, y)
            y -= 6
