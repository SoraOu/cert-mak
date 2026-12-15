"""Right-hand properties panel. Holds no data of its own: `load(cert)` fills the
widgets, `collect(base)` reads them back into a certificate dict."""

import copy
import os

from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QKeySequence, QShortcut
from PySide6.QtWidgets import (QComboBox, QDoubleSpinBox, QFileDialog, QFormLayout, QGridLayout, QGroupBox,
                               QHBoxLayout, QLineEdit, QPlainTextEdit, QPushButton, QTabWidget,
                               QVBoxLayout, QWidget)

from ... import paths
from ..defaults import GIVEN_STYLES, SIG_STYLES
from ..engine import fonts as F
from ...ui import icons
from ...ui.widgets import BoldHighlighter, ColorField, muted_label, scrolled, section_label

DEFAULT_FONT = "(default)"


class PropertiesPanel(QTabWidget):
    changed = Signal(int)                 # something changed; preview delay hint in ms
    name_pos_edited = Signal(float, float)  # X/Y spin boxes edited -> move the canvas guide
    notify = Signal(str, str)             # (message, kind) for toasts

    def __init__(self, parent=None):
        super().__init__(parent)
        self._loading = False
        self._field_edits = []  # (key, label, QLineEdit)
        self._font_combos = {}
        self._build_content()
        self._build_signatories()
        self._build_name()
        self._build_fonts()

    # ---------------------------------------------------------- helpers
    def _emit(self, delay):
        if not self._loading:
            self.changed.emit(delay)

    def _page(self):
        w = QWidget()
        lay = QVBoxLayout(w)
        lay.setContentsMargins(16, 16, 16, 16)
        lay.setSpacing(8)
        return w, lay

    def _text(self, edit, delay=400):
        edit.textChanged.connect(lambda *_: self._emit(delay))
        return edit

    # ---------------------------------------------------------- content
    def _build_content(self):
        page, lay = self._page()
        lay.addWidget(section_label("Details"))
        self.fields_form = QFormLayout()
        self.fields_form.setRowWrapPolicy(QFormLayout.WrapAllRows)
        self.fields_form.setVerticalSpacing(6)
        lay.addLayout(self.fields_form)

        lay.addSpacing(8)
        lay.addWidget(section_label("Body text"))
        lay.addWidget(muted_label("Type {field} to insert a detail from above. "
                                  "Wrap words in **double asterisks** to make them bold."))
        self.body_edit = QPlainTextEdit()
        self.body_edit.setMinimumHeight(130)
        self.body_edit.setTabChangesFocus(True)
        BoldHighlighter(self.body_edit.document())
        self.body_edit.textChanged.connect(lambda: self._emit(500))
        lay.addWidget(self.body_edit)
        self.btn_bold = QPushButton(" Bold selection")
        self.btn_bold.setToolTip("Ctrl+B")
        icons.bind(self.btn_bold, "mdi6.format-bold")
        self.btn_bold.clicked.connect(self.bold_selection)
        row = QHBoxLayout()
        row.addWidget(self.btn_bold)
        row.addStretch(1)
        lay.addLayout(row)
        sc = QShortcut(QKeySequence("Ctrl+B"), self.body_edit)
        sc.setContext(Qt.WidgetShortcut)
        sc.activated.connect(self.bold_selection)

        lay.addSpacing(8)
        lay.addWidget(section_label("Given on"))
        row = QHBoxLayout()
        self.given_day = self._text(QLineEdit())
        self.given_day.setFixedWidth(64)
        self.given_day.setPlaceholderText("Day")
        self.given_my = self._text(QLineEdit())
        self.given_my.setPlaceholderText("Month, Year")
        row.addWidget(self.given_day)
        row.addWidget(self.given_my, 1)
        lay.addLayout(row)
        lay.addWidget(muted_label("Place"))
        self.given_place = self._text(QLineEdit())
        lay.addWidget(self.given_place)
        lay.addWidget(muted_label("Style of the 'Given this…' line"))
        self.given_style = QComboBox()
        self.given_style.addItems(GIVEN_STYLES)
        self.given_style.currentTextChanged.connect(lambda *_: self._emit(100))
        lay.addWidget(self.given_style)
        lay.addStretch(1)
        self.addTab(scrolled(page), "Content")

    def bold_selection(self):
        cur = self.body_edit.textCursor()
        if not cur.hasSelection():
            self.notify.emit("Select some words in the body text first.", "info")
            return
        txt = cur.selectedText().replace("\u2029", "\n")
        new = txt[2:-2] if len(txt) >= 4 and txt.startswith("**") and txt.endswith("**") else "**" + txt + "**"
        cur.insertText(new)

    # ------------------------------------------------------ signatories
    def _build_signatories(self):
        page, lay = self._page()
        lay.addWidget(muted_label("Leave unused rows blank. One signatory is centered, two sit "
                                  "left and right, three add one in the center."))
        grid = QGridLayout()
        grid.setHorizontalSpacing(10)
        grid.addWidget(muted_label("Line style"), 0, 0)
        grid.addWidget(muted_label("Thickness"), 0, 1)
        self.sig_style = QComboBox()
        self.sig_style.addItems(SIG_STYLES)
        self.sig_style.currentTextChanged.connect(lambda *_: self._emit(100))
        self.sig_width = QDoubleSpinBox()
        self.sig_width.setRange(0.5, 6.0)
        self.sig_width.setSingleStep(0.1)
        self.sig_width.setDecimals(1)
        self.sig_width.valueChanged.connect(lambda *_: self._emit(100))
        grid.addWidget(self.sig_style, 1, 0)
        grid.addWidget(self.sig_width, 1, 1)
        lay.addLayout(grid)

        self.sig_edits = []
        for i in range(3):
            box = QGroupBox("Signatory %d" % (i + 1))
            bl = QVBoxLayout(box)
            bl.setSpacing(6)
            name, title = self._text(QLineEdit()), self._text(QLineEdit())
            name.setPlaceholderText("Name")
            title.setPlaceholderText("Position / title")
            bl.addWidget(name)
            bl.addWidget(title)
            lay.addWidget(box)
            self.sig_edits.append((name, title))
        lay.addStretch(1)
        self.addTab(scrolled(page), "Signatories")

    # ------------------------------------------------------ name & colors
    def _spin(self, lo, hi, step, decimals):
        s = QDoubleSpinBox()
        s.setRange(lo, hi)
        s.setSingleStep(step)
        s.setDecimals(decimals)
        return s

    def _build_name(self):
        page, lay = self._page()
        lay.addWidget(section_label("Name position"))
        lay.addWidget(muted_label("You can also drag the blue guide on the preview, or click anywhere "
                                  "on the page to move it. Hold Shift to lock horizontal movement."))
        grid = QGridLayout()
        grid.setHorizontalSpacing(10)
        for col, text in enumerate(("Center X", "Baseline Y", "Font size")):
            grid.addWidget(muted_label(text), 0, col)
        self.name_x = self._spin(0, 2000, 0.5, 1)
        self.name_y = self._spin(0, 2000, 0.5, 1)
        self.name_size = self._spin(10, 200, 1, 0)
        grid.addWidget(self.name_x, 1, 0)
        grid.addWidget(self.name_y, 1, 1)
        grid.addWidget(self.name_size, 1, 2)
        lay.addLayout(grid)
        self.name_x.valueChanged.connect(self._pos_edited)
        self.name_y.valueChanged.connect(self._pos_edited)
        self.name_size.valueChanged.connect(lambda *_: self._emit(100))

        lay.addSpacing(10)
        lay.addWidget(section_label("Colors"))
        self.name_color, self.body_color, self.sig_color = ColorField(), ColorField(), ColorField()
        for label, field in (("Name", self.name_color), ("Body and signature text", self.body_color),
                             ("Signature line", self.sig_color)):
            lay.addWidget(muted_label(label))
            lay.addWidget(field)
            field.changed.connect(lambda *_: self._emit(80))
        lay.addStretch(1)
        self.addTab(scrolled(page), "Name && Colors")

    def _pos_edited(self, *_):
        if self._loading:
            return
        self.name_pos_edited.emit(self.name_x.value(), self.name_y.value())
        self._emit(60)

    def set_name_pos(self, x, y):
        """Called when the canvas guide is dragged (no signal echo)."""
        for s, v in ((self.name_x, x), (self.name_y, y)):
            s.blockSignals(True)
            s.setValue(v)
            s.blockSignals(False)

    # ------------------------------------------------------------ fonts
    def _build_fonts(self):
        page, lay = self._page()
        lay.addWidget(muted_label("Fonts are .ttf / .otf files. Drop one onto the window or use Browse. "
                                  "(default) uses Alex Brush for names and Helvetica World for the body; "
                                  "set the bold font to the bold version of your body font. "
                                  "Signatory fonts are unchanged."))
        for key, label in (("name_font", "Name font"), ("body_font", "Body font"),
                           ("body_bold_font", "Body bold font (for **bold** words)")):
            lay.addWidget(muted_label(label))
            row = QHBoxLayout()
            cb = QComboBox()
            cb.setSizeAdjustPolicy(QComboBox.AdjustToMinimumContentsLengthWithIcon)
            cb.setMinimumContentsLength(18)
            cb.currentTextChanged.connect(lambda *_: self._emit(100))
            btn = QPushButton("Browse…")
            btn.clicked.connect(lambda _=False, k=key: self._browse_font(k))
            row.addWidget(cb, 1)
            row.addWidget(btn)
            lay.addLayout(row)
            self._font_combos[key] = cb
        lay.addStretch(1)
        self.refresh_font_choices()
        self.addTab(scrolled(page), "Fonts")

    def refresh_font_choices(self):
        avail = [DEFAULT_FONT] + F.list_fonts()
        for cb in self._font_combos.values():
            cur = cb.currentText()
            cb.blockSignals(True)
            cb.clear()
            cb.addItems(avail)
            if cur and cur not in avail:
                cb.addItem(cur)
            cb.setCurrentText(cur or DEFAULT_FONT)
            cb.blockSignals(False)

    def _set_font(self, key, value):
        cb = self._font_combos[key]
        value = value or DEFAULT_FONT
        if cb.findText(value) < 0:
            cb.addItem(value)
        cb.setCurrentText(value)

    def _browse_font(self, key):
        p, _ = QFileDialog.getOpenFileName(self, "Choose a font", "", "Fonts (*.ttf *.otf)")
        if not p:
            return
        p = os.path.abspath(p)
        self._set_font(key, os.path.basename(p) if os.path.dirname(p) in paths.search_dirs("fonts") else p)

    # --------------------------------------------------- load / collect
    def load(self, cert):
        self._loading = True
        try:
            while self.fields_form.rowCount():
                self.fields_form.removeRow(0)
            self._field_edits.clear()
            for f in cert["fields"]:
                edit = self._text(QLineEdit(f["value"]))
                edit.setCursorPosition(0)
                self.fields_form.addRow(f["label"], edit)
                self._field_edits.append((f["key"], f["label"], edit))
            self.body_edit.setPlainText(cert["body"])
            self.given_day.setText(str(cert["given_day"]))
            self.given_my.setText(cert["given_month_year"])
            self.given_my.setCursorPosition(0)
            self.given_place.setText(cert["given_place"])
            self.given_place.setCursorPosition(0)
            self.given_style.setCurrentText(cert.get("given_style", "Regular"))
            for (n, t), s in zip(self.sig_edits, cert["signatories"]):
                n.setText(s["name"])
                t.setText(s["title"])
            self.sig_style.setCurrentText(cert.get("sig_style", "Plain"))
            self.sig_width.setValue(float(cert.get("sig_width", 2.2)))
            self.name_x.setValue(float(cert["name_x"]))
            self.name_y.setValue(float(cert["name_y"]))
            self.name_size.setValue(float(cert["name_size"]))
            self.name_color.set_color(cert["name_color"])
            self.body_color.set_color(cert["body_color"])
            self.sig_color.set_color(cert["sig_line_color"])
            self.refresh_font_choices()
            for key in self._font_combos:
                self._set_font(key, cert.get(key, ""))
        finally:
            self._loading = False

    def collect(self, base):
        c = copy.deepcopy(base)
        c["fields"] = [{"key": k, "label": l, "value": e.text()} for k, l, e in self._field_edits]
        c["body"] = self.body_edit.toPlainText().strip()
        c["given_day"] = self.given_day.text()
        c["given_month_year"] = self.given_my.text()
        c["given_place"] = self.given_place.text()
        c["given_style"] = self.given_style.currentText()
        c["signatories"] = [{"name": n.text(), "title": t.text()} for n, t in self.sig_edits]
        c["sig_style"] = self.sig_style.currentText()
        c["sig_width"] = self.sig_width.value()
        c["name_x"] = self.name_x.value()
        c["name_y"] = self.name_y.value()
        c["name_size"] = self.name_size.value()
        c["name_color"] = self.name_color.color()
        c["body_color"] = self.body_color.color()
        c["sig_line_color"] = self.sig_color.color()
        for key, cb in self._font_combos.items():
            c[key] = "" if cb.currentText() == DEFAULT_FONT else cb.currentText()
        return c
