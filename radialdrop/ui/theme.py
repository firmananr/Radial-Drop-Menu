from __future__ import annotations

from PySide6.QtCore import QPointF, Qt
from PySide6.QtGui import QColor, QIcon, QLinearGradient, QPainter, QPen, QPixmap

ACCENT = "#7C6CF6"


def make_icon(size: int = 64) -> QIcon:
    pm = QPixmap(size, size)
    pm.fill(Qt.GlobalColor.transparent)
    p = QPainter(pm)
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    g = QLinearGradient(0, 0, size, size)
    g.setColorAt(0, QColor("#8B7CFF"))
    g.setColorAt(1, QColor("#4F46E5"))
    p.setBrush(g)
    p.setPen(Qt.PenStyle.NoPen)
    p.drawEllipse(2, 2, size - 4, size - 4)
    draw_down_arrow(p, size / 2, size / 2, size * 0.5, QColor("white"))
    p.end()
    return QIcon(pm)


def draw_down_arrow(p: QPainter, cx: float, cy: float, h: float, color: QColor) -> None:
    pen = QPen(color, max(2.0, h / 7))
    pen.setCapStyle(Qt.PenCapStyle.RoundCap)
    pen.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
    p.setPen(pen)
    p.drawLine(QPointF(cx, cy - h / 2), QPointF(cx, cy + h / 2))
    p.drawLine(QPointF(cx - h / 3, cy + h / 6), QPointF(cx, cy + h / 2))
    p.drawLine(QPointF(cx + h / 3, cy + h / 6), QPointF(cx, cy + h / 2))
