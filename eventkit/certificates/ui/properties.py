"""Right-hand properties panel. Holds no data of its own: `load(cert)` fills the
widgets, `collect(base)` reads them back into a certificate dict."""

import copy
import os

from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QKeySequence, QShortcut
from PySide6.QtWidgets import (QCheckBox, QComboBox, QDoubleSpinBox, QFileDialog, QFormLayout, QGridLayout,
                               QGroupBox, QHBoxLayout, QLineEdit, QListWidget, QPlainTextEdit, QPushButton,
                               QTabWidget, QToolButton, QVBoxLayout, QWidget)

from ... import paths
from ..defaults import GIVEN_STYLES, SIG_STYLES
from ..engine import fonts as F
from ..engine.text import ALIGNS, new_text_box, normalize_text_box, normalize_text_boxes
from ...ui import icons
from ...ui.widgets import BoldHighlighter, ColorField, muted_label, scrolled, section_label

DEFAULT_FONT = "(default)"


class PropertiesPanel(QTabWidget):
    changed = Signal(int)                 # something changed; preview delay hint in ms
    name_pos_edited = Signal(float, float)  # X/Y spin boxes edited -> move the canvas guide
    notify = Signal(str, str)             # (message, kind) for toasts
    box_selected = Signal(int)            # text box picked in the list (-1 = none)

    def __init__(self, parent=None):
        super().__init__(parent)
        self._loading = False
        self._field_edits = []  # (key, label, QLineEdit)
        self._font_combos = {}
        self._base = {}
        self._boxes = []        # the certificate's extra text boxes (edited here)
        self._box_idx = -1
        self._box_loading = False
        self._build_content()
        self._build_boxes()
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
        self._bold_in(self.body_edit, "the body text")

    def _bold_in(self, edit, where):
        cur = edit.textCursor()
        if not cur.hasSelection():
            self.notify.emit("Select some words in %s first." % where, "info")
            return
        txt = cur.selectedText().replace("\u2029", "\n")
        new = txt[2:-2] if len(txt) >= 4 and txt.startswith("**") and txt.endswith("**") else "**" + txt + "**"
        cur.insertText(new)

    # ------------------------------------------------------- text boxes
    def _build_boxes(self):
        page, lay = self._page()
        lay.addWidget(muted_label("Extra text on the certificate: a second paragraph, labels, a "
                                  "certificate number... Drag a box's outline on the preview to move it."))
        self.box_list = QListWidget()
        self.box_list.setFixedHeight(118)
        self.box_list.currentRowChanged.connect(self._row_changed)
        lay.addWidget(self.box_list)
        row = QHBoxLayout()
        self.btn_box_add = QPushButton(" Add")
        icons.bind(self.btn_box_add, "mdi6.plus")
        self.btn_box_add.clicked.connect(self.add_box)
        row.addWidget(self.btn_box_add)
        self._box_buttons = []
        for icon, tip, slot in (("mdi6.content-copy", "Duplicate", self.duplicate_box),
                                ("mdi6.delete-outline", "Delete", self.delete_box),
                                ("mdi6.arrow-up", "Move up", lambda: self.move_box(-1)),
                                ("mdi6.arrow-down", "Move down", lambda: self.move_box(1))):
            b = QToolButton()
            b.setToolTip(tip)
            icons.bind(b, icon)
            b.clicked.connect(slot)
            row.addWidget(b)
            self._box_buttons.append(b)
        row.addStretch(1)
        lay.addLayout(row)

        self.box_editor = QWidget()
        el = QVBoxLayout(self.box_editor)
        el.setContentsMargins(0, 8, 0, 0)
        el.setSpacing(8)
        el.addWidget(section_label("Text"))
        el.addWidget(muted_label("Press Enter for a new line or paragraph. {name} and {field} insert the "
                                 "person's name and details from the Content tab; **double asterisks** make bold."))
        self.box_text = QPlainTextEdit()
        self.box_text.setMinimumHeight(110)
        self.box_text.setTabChangesFocus(True)
        BoldHighlighter(self.box_text.document())
        self.box_text.textChanged.connect(lambda: self._box_edited(500))
        el.addWidget(self.box_text)
        b = QPushButton(" Bold selection")
        b.setToolTip("Ctrl+B")
        icons.bind(b, "mdi6.format-bold")
        b.clicked.connect(lambda: self._bold_in(self.box_text, "the text box"))
        row = QHBoxLayout()
        row.addWidget(b)
        row.addStretch(1)
        el.addLayout(row)
        sc = QShortcut(QKeySequence("Ctrl+B"), self.box_text)
        sc.setContext(Qt.WidgetShortcut)
        sc.activated.connect(lambda: self._bold_in(self.box_text, "the text box"))

        el.addWidget(section_label("Position & size"))
        grid = QGridLayout()
        grid.setHorizontalSpacing(10)
        for col, text in enumerate(("X", "Baseline Y", "Wrap width", "Font size")):
            grid.addWidget(muted_label(text), 0, col)
        self.box_x = self._spin(0, 5000, 0.5, 1)
        self.box_y = self._spin(0, 5000, 0.5, 1)
        self.box_w = self._spin(20, 5000, 5, 0)
        self.box_size = self._spin(4, 200, 0.5, 1)
        for col, sp in enumerate((self.box_x, self.box_y, self.box_w, self.box_size)):
            grid.addWidget(sp, 1, col)
            sp.valueChanged.connect(lambda *_: self._box_edited(80))
        el.addLayout(grid)
        row = QHBoxLayout()
        row.addWidget(muted_label("Align", wrap=False))
        self.box_align = QComboBox()
        self.box_align.addItems([a.capitalize() for a in ALIGNS])
        self.box_align.currentIndexChanged.connect(lambda *_: self._box_edited(80))
        row.addWidget(self.box_align)
        row.addStretch(1)
        el.addLayout(row)
        el.addWidget(muted_label("X is the box's left edge, center or right edge, matching the alignment."))

        el.addWidget(section_label("Color"))
        self.box_same_color = QCheckBox("Same as the body text")
        self.box_color = ColorField()
        self.box_same_color.toggled.connect(lambda on: (self.box_color.setEnabled(not on), self._box_edited(80)))
        self.box_color.changed.connect(lambda *_: self._box_edited(80))
        el.addWidget(self.box_same_color)
        el.addWidget(self.box_color)
        lay.addWidget(self.box_editor)
        self.box_empty = muted_label("No text boxes yet. Click Add to put extra text on this certificate.")
        lay.addWidget(self.box_empty)
        lay.addStretch(1)
        self.addTab(scrolled(page), "Text boxes")
        self.boxes_tab_index = self.count() - 1

    @staticmethod
    def _box_title(box):
        first = next((ln.strip() for ln in box["text"].splitlines() if ln.strip()), "")
        first = first.replace("**", "")
        return (first[:42] + "…") if len(first) > 42 else (first or "(empty)")

    def _refresh_box_list(self):
        self.box_list.blockSignals(True)
        self.box_list.clear()
        for i, b in enumerate(self._boxes):
            self.box_list.addItem("%d.  %s" % (i + 1, self._box_title(b)))
        self.box_list.setCurrentRow(self._box_idx)
        self.box_list.blockSignals(False)
        has = bool(self._boxes)
        self.box_editor.setVisible(has)
        self.box_empty.setVisible(not has)
        for b in self._box_buttons:
            b.setEnabled(self._box_idx >= 0)

    def _row_changed(self, row):
        self.select_box(row)
        self.box_selected.emit(self._box_idx)

    def select_box(self, index, show=False):
        """Show box `index` in the editor (from the list or the preview)."""
        self._box_idx = index if 0 <= index < len(self._boxes) else -1
        if self.box_list.currentRow() != self._box_idx:
            self.box_list.blockSignals(True)
            self.box_list.setCurrentRow(self._box_idx)
            self.box_list.blockSignals(False)
        for b in self._box_buttons:
            b.setEnabled(self._box_idx >= 0)
        if self._box_idx < 0:
            return
        b = self._boxes[self._box_idx]
        self._box_loading = True
        try:
            if self.box_text.toPlainText() != b["text"]:
                self.box_text.setPlainText(b["text"])
            self.box_x.setValue(b["x"])
            self.box_y.setValue(b["y"])
            self.box_w.setValue(b["width"])
            self.box_size.setValue(b["size"])
            self.box_align.setCurrentIndex(ALIGNS.index(b["align"]))
            self.box_same_color.setChecked(not b["color"])
            self.box_color.setEnabled(bool(b["color"]))
            self.box_color.set_color(b["color"] or self._base.get("body_color", "#000000"))
        finally:
            self._box_loading = False
        if show:
            self.setCurrentIndex(self.boxes_tab_index)

    def _box_edited(self, delay):
        if self._loading or self._box_loading or self._box_idx < 0:
            return
        self._boxes[self._box_idx] = normalize_text_box({
            "text": self.box_text.toPlainText(), "x": self.box_x.value(), "y": self.box_y.value(),
            "width": self.box_w.value(), "size": self.box_size.value(),
            "align": ALIGNS[self.box_align.currentIndex()],
            "color": "" if self.box_same_color.isChecked() else self.box_color.color()})
        item = self.box_list.item(self._box_idx)
        if item:
            item.setText("%d.  %s" % (self._box_idx + 1, self._box_title(self._boxes[self._box_idx])))
        self._emit(delay)

    def _boxes_restructured(self, select):
        self._box_idx = select
        self._refresh_box_list()
        self.select_box(select)
        self.box_selected.emit(self._box_idx)
        self._emit(60)

    def add_box(self):
        self._boxes.append(new_text_box(self._base))
        self._boxes_restructured(len(self._boxes) - 1)
        self.box_text.setFocus()
        self.box_text.selectAll()

    def duplicate_box(self):
        if self._box_idx < 0:
            return
        b = dict(self._boxes[self._box_idx])
        b["y"] = min(b["y"] + 2 * b["size"], 5000)   # offset so the copy is visible
        self._boxes.insert(self._box_idx + 1, normalize_text_box(b))
        self._boxes_restructured(self._box_idx + 1)

    def delete_box(self):
        if self._box_idx < 0:
            return
        del self._boxes[self._box_idx]
        self._boxes_restructured(min(self._box_idx, len(self._boxes) - 1))

    def move_box(self, d):
        i, j = self._box_idx, self._box_idx + d
        if i < 0 or not 0 <= j < len(self._boxes):
            return
        self._boxes[i], self._boxes[j] = self._boxes[j], self._boxes[i]
        self._boxes_restructured(j)

    def current_box(self):
        return self._box_idx

    def set_box_pos(self, index, x, y):
        """Called when a box outline is dragged on the preview (no signal echo)."""
        if not 0 <= index < len(self._boxes):
            return
        self._boxes[index]["x"], self._boxes[index]["y"] = x, y
        if index == self._box_idx:
            for sp, v in ((self.box_x, x), (self.box_y, y)):
                sp.blockSignals(True)
                sp.setValue(v)
                sp.blockSignals(False)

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
            self._base = cert
            self._boxes = normalize_text_boxes(copy.deepcopy(cert.get("text_boxes", [])))
            self._box_idx = 0 if self._boxes else -1
            self._refresh_box_list()
            self.select_box(self._box_idx)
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
        c["text_boxes"] = copy.deepcopy(self._boxes)
        return c
