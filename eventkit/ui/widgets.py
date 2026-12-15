"""Small reusable widgets: color field, toast notifications, **bold** highlighter."""

import re

from PySide6.QtCore import QEvent, QPropertyAnimation, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QFont, QSyntaxHighlighter, QTextCharFormat
from PySide6.QtWidgets import (QColorDialog, QGraphicsOpacityEffect, QHBoxLayout, QLabel, QLineEdit,
                               QPushButton, QScrollArea, QWidget)

from ..certificates.engine.text import normalize_hex, valid_hex


class ColorField(QWidget):
    """Swatch button + hex box. `changed(hex)` fires on any valid change."""
    changed = Signal(str)

    def __init__(self, parent=None):
        super().__init__(parent)
        self._color = "#000000"
        lay = QHBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(8)
        self.swatch = QPushButton()
        self.swatch.setFixedSize(34, 30)
        self.swatch.setCursor(Qt.PointingHandCursor)
        self.swatch.setToolTip("Pick a color")
        self.edit = QLineEdit()
        self.edit.setMaxLength(7)
        self.edit.setFixedWidth(96)
        self.edit.setPlaceholderText("#RRGGBB")
        lay.addWidget(self.swatch)
        lay.addWidget(self.edit)
        lay.addStretch(1)
        self.swatch.clicked.connect(self._pick)
        self.edit.textChanged.connect(self._typed)
        self._paint()

    def _paint(self):
        self.swatch.setStyleSheet("QPushButton { background: %s; border: 1px solid rgba(128,128,128,0.55);"
                                  " border-radius: 6px; padding: 0; }" % self._color)

    def set_color(self, c):
        if not valid_hex(c):
            return
        self._color = normalize_hex(c)
        self.edit.blockSignals(True)
        self.edit.setText(self._color)
        self.edit.blockSignals(False)
        self._paint()

    def color(self):
        return self._color

    def _typed(self, text):
        if valid_hex(text):
            self._color = normalize_hex(text)
            self._paint()
            self.changed.emit(self._color)

    def _pick(self):
        c = QColorDialog.getColor(QColor(self._color), self.window(), "Choose a color")
        if c.isValid():
            self.edit.setText(c.name().upper())


class Toast(QLabel):
    """Non-blocking message that fades in at the bottom of its parent, then fades out."""
    COLORS = {"info": "#2b2f36", "success": "#15803d", "error": "#b91c1c"}

    def __init__(self, parent):
        super().__init__(parent)
        self.setAlignment(Qt.AlignCenter)
        self.setWordWrap(True)
        self.hide()
        self._fx = QGraphicsOpacityEffect(self)
        self.setGraphicsEffect(self._fx)
        self._anim = QPropertyAnimation(self._fx, b"opacity", self)
        self._anim.finished.connect(self._after_anim)
        self._timer = QTimer(self)
        self._timer.setSingleShot(True)
        self._timer.timeout.connect(self._fade_out)
        parent.installEventFilter(self)

    def show_message(self, text, kind="info", ms=3500):
        self.setStyleSheet("QLabel { background: %s; color: white; border-radius: 10px; "
                           "padding: 11px 18px; font-weight: 600; }" % self.COLORS.get(kind, self.COLORS["info"]))
        self.setText(text)
        self.setMaximumWidth(max(240, self.parentWidget().width() - 60))
        self.adjustSize()
        self._place()
        self.raise_()
        self.show()
        self._anim.stop()
        self._anim.setDuration(160)
        self._anim.setStartValue(self._fx.opacity() if self.isVisible() else 0.0)
        self._anim.setEndValue(1.0)
        self._anim.start()
        self._timer.start(ms)

    def _fade_out(self):
        self._anim.stop()
        self._anim.setDuration(300)
        self._anim.setStartValue(self._fx.opacity())
        self._anim.setEndValue(0.0)
        self._anim.start()

    def _after_anim(self):
        if self._fx.opacity() <= 0.01:
            self.hide()

    def _place(self):
        p = self.parentWidget()
        self.move((p.width() - self.width()) // 2, p.height() - self.height() - 36)

    def eventFilter(self, obj, event):
        if event.type() == QEvent.Resize and self.isVisible():
            self._place()
        return False


class BoldHighlighter(QSyntaxHighlighter):
    """Shows **bold** spans in bold (and dims the asterisks) in the body editor."""

    def highlightBlock(self, text):
        bold = QTextCharFormat()
        bold.setFontWeight(QFont.Weight.Bold)
        marks = QTextCharFormat()
        marks.setFontWeight(QFont.Weight.Bold)
        marks.setForeground(QColor(140, 140, 150))
        for m in re.finditer(r"\*\*(.+?)\*\*", text):
            self.setFormat(m.start(), m.end() - m.start(), bold)
            self.setFormat(m.start(), 2, marks)
            self.setFormat(m.end() - 2, 2, marks)


def scrolled(widget):
    """Wrap a widget in a frameless vertical scroll area."""
    area = QScrollArea()
    area.setWidgetResizable(True)
    area.setFrameShape(QScrollArea.NoFrame)
    area.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
    area.setWidget(widget)
    return area


def section_label(text):
    lab = QLabel(text.upper())
    lab.setObjectName("section")
    return lab


def muted_label(text, wrap=True):
    lab = QLabel(text)
    lab.setObjectName("muted")
    lab.setWordWrap(wrap)
    return lab
