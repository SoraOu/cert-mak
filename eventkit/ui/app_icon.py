"""App icon drawn in code (no image file needed)."""

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QBrush, QColor, QIcon, QLinearGradient, QPainter, QPixmap


def make_app_icon():
    icon = QIcon()
    for size in (16, 24, 32, 48, 64, 128, 256):
        pm = QPixmap(size, size)
        pm.fill(Qt.transparent)
        p = QPainter(pm)
        p.setRenderHint(QPainter.Antialiasing)
        s = size
        g = QLinearGradient(0, 0, s, s)
        g.setColorAt(0, QColor("#5b8cff"))
        g.setColorAt(1, QColor("#3b4fd8"))
        p.setBrush(QBrush(g))
        p.setPen(Qt.NoPen)
        p.drawRoundedRect(QRectF(0, 0, s, s), s * 0.22, s * 0.22)
        # paper
        p.setBrush(QColor("#ffffff"))
        p.drawRoundedRect(QRectF(s * 0.17, s * 0.24, s * 0.66, s * 0.46), s * 0.04, s * 0.04)
        # text lines
        p.setBrush(QColor("#b8c4f5"))
        p.drawRoundedRect(QRectF(s * 0.27, s * 0.34, s * 0.46, s * 0.05), s * 0.025, s * 0.025)
        p.drawRoundedRect(QRectF(s * 0.27, s * 0.45, s * 0.34, s * 0.04), s * 0.02, s * 0.02)
        # seal
        p.setBrush(QColor("#ffb020"))
        p.drawEllipse(QPointF(s * 0.70, s * 0.68), s * 0.12, s * 0.12)
        p.setBrush(QColor("#ff8a00"))
        p.drawEllipse(QPointF(s * 0.70, s * 0.68), s * 0.065, s * 0.065)
        p.end()
        icon.addPixmap(pm)
    return icon
