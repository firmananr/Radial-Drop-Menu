"""Menu radial (donat) transparan: menerima drag-drop file (mode 'drag') atau klik (mode 'click').

Catatan penting:
- dropEvent SELALU menandai aksi sebagai CopyAction supaya Explorer (sumber drag) tidak
  menganggap file 'dipindah' dan tidak menghapus apa pun di sisi sumber.
- Sinyal itemChosen dikirim lewat QTimer.singleShot(0) agar dialog tidak memblokir loop OLE drag.
"""
from __future__ import annotations

import math
from pathlib import Path

from PySide6.QtCore import QEvent, QPoint, QPointF, QRectF, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QFont, QFontMetrics, QGuiApplication, QPainter, QPainterPath, QPen
from PySide6.QtWidgets import QWidget

from ..models import MenuItem

SIZE = 330
R_OUT, R_IN, R_CENTER = 152, 58, 46


def urls_to_paths(mime) -> list:
    return [Path(u.toLocalFile()) for u in mime.urls() if u.isLocalFile()]


class RadialMenu(QWidget):
    itemChosen = Signal(object, list)   # (MenuItem, [Path])
    cancelled = Signal()

    def __init__(self, accent: str = "#7C6CF6"):
        super().__init__(None, Qt.WindowType.FramelessWindowHint | Qt.WindowType.WindowStaysOnTopHint
                         | Qt.WindowType.Tool)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setAcceptDrops(True)
        self.setMouseTracking(True)
        self.setFixedSize(SIZE, SIZE)
        self.setWindowTitle("RadialDrop")
        self._accent = QColor(accent)
        self._items: list = []
        self._stack: list = []
        self._title = ""
        self._paths: list = []
        self._mode = "click"
        self._hover = None
        self._was_active = False
        self._entered = False
        self._leave = QTimer(self, singleShot=True, interval=220)
        self._leave.timeout.connect(self._on_leave)
        self._idle = QTimer(self, singleShot=True, interval=15000)
        self._idle.timeout.connect(self.cancel)
        self._arm = QTimer(self, singleShot=True, interval=1500)
        self._arm.timeout.connect(self._on_arm_timeout)

    # ------------------------------------------------------------ API
    @property
    def mode(self) -> str:
        return self._mode

    def contains_global(self, gpos: QPoint) -> bool:
        c = self.mapToGlobal(QPoint(SIZE // 2, SIZE // 2))
        return math.hypot(gpos.x() - c.x(), gpos.y() - c.y()) <= R_OUT + 10

    def popup(self, items: list, paths: list, center: QPoint, mode: str, title: str = "") -> None:
        self._items, self._stack, self._paths = items, [], list(paths)
        self._mode, self._title, self._hover = mode, title, None
        self._was_active = self._entered = False
        self._stop_timers()
        screen = QGuiApplication.screenAt(center) or QGuiApplication.primaryScreen()
        g = screen.availableGeometry()
        x = min(max(center.x() - SIZE // 2, g.left()), g.right() - SIZE + 1)
        y = min(max(center.y() - SIZE // 2, g.top()), g.bottom() - SIZE + 1)
        self.move(x, y)
        self.show()
        self.raise_()
        if mode == "click":
            self.activateWindow()
            self.setFocus()
            self._idle.start()
        self.update()

    def arm_drag_timeout(self) -> None:
        """Dipanggil saat drag meninggalkan orb: tutup menu bila kursor tak pernah masuk ke menu."""
        if self.isVisible() and self._mode == "drag" and not self._entered:
            self._arm.start()

    def cancel(self) -> None:
        was = self.isVisible()
        self._hide()
        if was:
            QTimer.singleShot(0, self.cancelled.emit)

    # ------------------------------------------------------------ internals
    def _stop_timers(self) -> None:
        for t in (self._leave, self._idle, self._arm):
            t.stop()

    def _hide(self) -> None:
        self._stop_timers()
        self.hide()

    def _on_leave(self) -> None:
        if self.isVisible() and self._mode == "drag":
            self.cancel()

    def _on_arm_timeout(self) -> None:
        if self.isVisible() and self._mode == "drag" and not self._entered:
            self.cancel()

    def _hit(self, pos: QPointF):
        """-1 = pusat, None = di luar/celah, >=0 = indeks slot."""
        dx, dy = pos.x() - SIZE / 2, pos.y() - SIZE / 2
        d = math.hypot(dx, dy)
        if d <= R_CENTER:
            return -1
        if d < R_IN or d > R_OUT or not self._items:
            return None
        ang = math.degrees(math.atan2(dx, -dy)) % 360
        span = 360 / len(self._items)
        return int(((ang + span / 2) % 360) // span)

    def _sector(self, i: int, n: int) -> QPainterPath:
        span = 360.0 / n
        gap = 2.5
        a0 = i * span - span / 2 + gap / 2
        a1 = i * span + span / 2 - gap / 2
        c = SIZE / 2
        outer = QRectF(c - R_OUT, c - R_OUT, 2 * R_OUT, 2 * R_OUT)
        inner = QRectF(c - R_IN, c - R_IN, 2 * R_IN, 2 * R_IN)
        path = QPainterPath()
        path.arcMoveTo(outer, 90 - a0)
        path.arcTo(outer, 90 - a0, -(a1 - a0))
        path.arcTo(inner, 90 - a1, (a1 - a0))
        path.closeSubpath()
        return path

    def _activate(self, hit, from_drop: bool = False) -> None:
        if hit is None:
            if from_drop:
                self.cancel()
            return
        if hit == -1:
            if self._stack:
                self._title, self._items = self._stack.pop()
                self._hover = None
                self.update()
            else:
                self.cancel()
            return
        if hit >= len(self._items):
            return
        item: MenuItem = self._items[hit]
        if item.children:
            self._stack.append((self._title, self._items))
            self._items, self._title, self._mode, self._hover = item.children, item.label, "click", None
            self._leave.stop()
            self._arm.stop()
            self.activateWindow()
            self.setFocus()
            self._idle.start()
            self.update()
            return
        paths = list(self._paths)
        self._hide()
        QTimer.singleShot(0, lambda: self.itemChosen.emit(item, paths))

    # ------------------------------------------------------------ painting
    def paintEvent(self, _e) -> None:
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        c = QPointF(SIZE / 2, SIZE / 2)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor(10, 10, 16, 120))          # alpha>0 agar seluruh disk bisa jadi target drop
        p.drawEllipse(c, R_OUT + 8, R_OUT + 8)

        n = len(self._items)
        f_label, f_hint = QFont("Segoe UI", 9), QFont("Segoe UI", 7)
        f_label.setBold(True)
        fm, fh = QFontMetrics(f_label), QFontMetrics(f_hint)
        mid = (R_IN + R_OUT) / 2
        for i, it in enumerate(self._items):
            hot = self._hover == i
            p.setPen(QPen(QColor(255, 255, 255, 40), 1))
            p.setBrush(QColor(self._accent.red(), self._accent.green(), self._accent.blue(), 235)
                       if hot else QColor(34, 34, 48, 228))
            p.drawPath(self._sector(i, n))
            ang = math.radians(i * 360 / n)
            cx, cy = c.x() + mid * math.sin(ang), c.y() - mid * math.cos(ang)
            p.setPen(QColor("white"))
            p.setFont(f_label)
            top = cy - (14 if it.hint else 8)
            p.drawText(QRectF(cx - 44, top, 88, 16), Qt.AlignmentFlag.AlignCenter,
                       fm.elidedText(it.label + (" >" if it.children else ""), Qt.TextElideMode.ElideRight, 88))
            if it.hint:
                p.setFont(f_hint)
                p.setPen(QColor(255, 255, 255, 150))
                p.drawText(QRectF(cx - 44, top + 16, 88, 14), Qt.AlignmentFlag.AlignCenter,
                           fh.elidedText(it.hint, Qt.TextElideMode.ElideRight, 88))

        danger = self._hover == -1 and not self._stack
        p.setPen(QPen(QColor(255, 255, 255, 50), 1))
        p.setBrush(QColor(190, 60, 70, 235) if danger else QColor(22, 22, 32, 240))
        p.drawEllipse(c, R_CENTER, R_CENTER)
        p.setPen(QColor("white"))
        f1 = QFont("Segoe UI", 9)
        f1.setBold(True)
        p.setFont(f1)
        if self._stack:
            l1, l2 = self._title, "Kembali"
        elif self._mode == "drag":
            l1, l2 = f"{len(self._paths)} file", "Lepas = batal"
        else:
            l1, l2 = f"{len(self._paths)} file", "Batal"
        p.drawText(QRectF(c.x() - 42, c.y() - 16, 84, 16), Qt.AlignmentFlag.AlignCenter,
                   QFontMetrics(f1).elidedText(l1, Qt.TextElideMode.ElideRight, 84))
        p.setFont(QFont("Segoe UI", 7))
        p.setPen(QColor(255, 255, 255, 190))
        p.drawText(QRectF(c.x() - 42, c.y() + 2, 84, 14), Qt.AlignmentFlag.AlignCenter, l2)
        p.end()

    # ------------------------------------------------------------ drag & drop
    def dragEnterEvent(self, e) -> None:
        if e.mimeData().hasUrls():
            self._leave.stop()
            self._arm.stop()
            self._entered = True
            e.setDropAction(Qt.DropAction.CopyAction)
            e.accept()
            paths = urls_to_paths(e.mimeData())
            if paths:
                self._paths = paths
        else:
            e.ignore()

    def dragMoveEvent(self, e) -> None:
        h = self._hit(e.position())
        if h != self._hover:
            self._hover = h
            self.update()
        e.setDropAction(Qt.DropAction.CopyAction)
        e.accept()

    def dragLeaveEvent(self, _e) -> None:
        self._hover = None
        self.update()
        if self._mode == "drag":
            self._leave.start()

    def dropEvent(self, e) -> None:
        self._leave.stop()
        paths = urls_to_paths(e.mimeData())
        if paths:
            self._paths = paths
        # PENTING: jangan pernah MoveAction -> Explorer bisa menghapus file sumber.
        e.setDropAction(Qt.DropAction.CopyAction)
        e.accept()
        self._activate(self._hit(e.position()), from_drop=True)

    # ------------------------------------------------------------ klik / keyboard
    def mouseMoveEvent(self, e) -> None:
        h = self._hit(e.position())
        if h != self._hover:
            self._hover = h
            self.update()
        if self._mode == "click":
            self._idle.start()

    def leaveEvent(self, _e) -> None:
        self._hover = None
        self.update()

    def mousePressEvent(self, e) -> None:
        if self._mode == "click" and e.button() == Qt.MouseButton.LeftButton:
            self._activate(self._hit(e.position()))
        elif e.button() == Qt.MouseButton.RightButton:
            self.cancel()

    def keyPressEvent(self, e) -> None:
        k = e.key()
        if k == Qt.Key.Key_Escape:
            self.cancel()
        elif k == Qt.Key.Key_Backspace and self._stack:
            self._activate(-1)
        elif Qt.Key.Key_1 <= k <= Qt.Key.Key_9 and self._mode == "click":
            self._activate(k - Qt.Key.Key_1)

    def event(self, e) -> bool:
        t = e.type()
        if t == QEvent.Type.WindowActivate:
            self._was_active = True
        elif t == QEvent.Type.WindowDeactivate and self._was_active and self._mode == "click":
            QTimer.singleShot(150, self._maybe_cancel)
        return super().event(e)

    def _maybe_cancel(self) -> None:
        if self.isVisible() and self._mode == "click" and not self.isActiveWindow():
            self.cancel()
