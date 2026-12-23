"""Orb pemicu: lingkaran kecil melayang. Drag file ke orb -> menu radial muncul di kursor."""
from __future__ import annotations

from PySide6.QtCore import QPoint, QPointF, Qt, Signal
from PySide6.QtGui import QColor, QCursor, QGuiApplication, QPainter, QRadialGradient
from PySide6.QtWidgets import QMenu, QWidget

from .radial_menu import urls_to_paths
from .theme import draw_down_arrow

SIZE = 46


class Orb(QWidget):
    dragEntered = Signal(list, QPoint)
    dragLeft = Signal()
    filesDropped = Signal(list, QPoint)
    clicked = Signal()
    moved = Signal(QPoint)

    def __init__(self, accent: str = "#7C6CF6"):
        super().__init__(None, Qt.WindowType.FramelessWindowHint | Qt.WindowType.WindowStaysOnTopHint
                         | Qt.WindowType.Tool)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating)
        self.setAcceptDrops(True)
        self.setFixedSize(SIZE, SIZE)
        self.setWindowOpacity(0.6)
        self.setToolTip("Drag file ke sini untuk membuka menu radial\nKlik: menu untuk file di clipboard\nSeret: pindahkan orb")
        self._accent = QColor(accent)
        self._hot = False
        self._press = None
        self._moved = False
        self._menu: QMenu | None = None

    def set_context_menu(self, menu: QMenu) -> None:
        self._menu = menu

    def place(self, pos) -> None:
        if pos:
            self.move(int(pos[0]), int(pos[1]))
        else:
            g = QGuiApplication.primaryScreen().availableGeometry()
            self.move(g.right() - SIZE - 40, g.center().y() - SIZE // 2)

    def paintEvent(self, _e) -> None:
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        g = QRadialGradient(QPointF(SIZE / 2, SIZE / 2), SIZE / 2)
        a = self._accent
        g.setColorAt(0, QColor(a.red(), a.green(), a.blue(), 255 if self._hot else 220))
        g.setColorAt(1, QColor(a.red() // 2, a.green() // 2, a.blue() // 2, 230))
        p.setPen(QColor(255, 255, 255, 90))
        p.setBrush(g)
        p.drawEllipse(2, 2, SIZE - 4, SIZE - 4)
        draw_down_arrow(p, SIZE / 2, SIZE / 2, 18, QColor("white"))
        p.end()

    # --- drag & drop
    def dragEnterEvent(self, e) -> None:
        if e.mimeData().hasUrls():
            e.setDropAction(Qt.DropAction.CopyAction)
            e.accept()
            self._hot = True
            self.setWindowOpacity(1.0)
            self.update()
            self.dragEntered.emit(urls_to_paths(e.mimeData()), QCursor.pos())
        else:
            e.ignore()

    def dragMoveEvent(self, e) -> None:
        e.setDropAction(Qt.DropAction.CopyAction)
        e.accept()

    def dragLeaveEvent(self, _e) -> None:
        self._hot = False
        self.setWindowOpacity(0.6)
        self.update()
        self.dragLeft.emit()

    def dropEvent(self, e) -> None:
        self._hot = False
        self.setWindowOpacity(0.6)
        e.setDropAction(Qt.DropAction.CopyAction)   # jangan MoveAction (lihat radial_menu.py)
        e.accept()
        self.update()
        self.filesDropped.emit(urls_to_paths(e.mimeData()), QCursor.pos())

    # --- geser orb dengan mouse
    def mousePressEvent(self, e) -> None:
        if e.button() == Qt.MouseButton.LeftButton:
            self._press = e.globalPosition().toPoint() - self.pos()
            self._moved = False

    def mouseMoveEvent(self, e) -> None:
        if self._press is not None and e.buttons() & Qt.MouseButton.LeftButton:
            new = e.globalPosition().toPoint() - self._press
            if (new - self.pos()).manhattanLength() > 4:
                self._moved = True
            if self._moved:
                self.move(new)

    def mouseReleaseEvent(self, e) -> None:
        if e.button() == Qt.MouseButton.LeftButton and self._press is not None:
            self._press = None
            if self._moved:
                self.moved.emit(self.pos())
            else:
                self.clicked.emit()

    def enterEvent(self, _e) -> None:
        self.setWindowOpacity(1.0)

    def leaveEvent(self, _e) -> None:
        if not self._hot:
            self.setWindowOpacity(0.6)

    def contextMenuEvent(self, e) -> None:
        if self._menu:
            self._menu.exec(e.globalPos())
