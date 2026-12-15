"""The people table (bottom dock): one row per certificate, with optional extra
columns that override the certificate's details for that person."""

from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QFont, QKeySequence, QPalette
from PySide6.QtWidgets import (QAbstractItemView, QApplication, QHBoxLayout, QHeaderView, QLabel, QLineEdit,
                               QMenu, QMessageBox, QPushButton, QStyle, QStyledItemDelegate, QStyleOptionViewItem,
                               QTableWidget, QTableWidgetItem, QVBoxLayout, QWidget)

from .. import people as P
from ...ui import icons
from ...ui.widgets import section_label


class DefaultDelegate(QStyledItemDelegate):
    """Empty cells show the certificate's own value in grey italics, so it's clear what
    will be printed when a person doesn't override it."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.defaults = {}  # column -> text

    def paint(self, painter, option, index):
        d = self.defaults.get(index.column(), "")
        named = bool(index.sibling(index.row(), 0).data(Qt.DisplayRole))
        if d and named and not index.data(Qt.DisplayRole):
            opt = QStyleOptionViewItem(option)
            self.initStyleOption(opt, index)
            opt.text = d
            f = QFont(opt.font)
            f.setItalic(True)
            opt.font = f
            pal = QPalette(opt.palette)
            pal.setColor(QPalette.Text, pal.color(QPalette.PlaceholderText))
            opt.palette = pal
            style = opt.widget.style() if opt.widget else QApplication.style()
            style.drawControl(QStyle.CE_ItemViewItem, opt, painter, opt.widget)
        else:
            super().paint(painter, option, index)

    def createEditor(self, parent, option, index):
        ed = super().createEditor(parent, option, index)
        d = self.defaults.get(index.column(), "")
        if d and isinstance(ed, QLineEdit):
            ed.setPlaceholderText(d)
        return ed


class PeopleTable(QTableWidget):
    edited = Signal()  # cells changed through paste / delete (typing uses itemChanged)

    def keyPressEvent(self, e):
        editing = self.state() == QAbstractItemView.EditingState
        if not editing:
            if e.matches(QKeySequence.Paste):
                self.paste()
                return
            if e.matches(QKeySequence.Copy):
                self.copy()
                return
            if e.key() in (Qt.Key_Delete, Qt.Key_Backspace):
                self.clear_selection()
                return
        super().keyPressEvent(e)

    def _selected_cells(self):
        return sorted((i.row(), i.column()) for i in self.selectedIndexes() if not self.isColumnHidden(i.column()))

    def copy(self):
        cells = self._selected_cells()
        if not cells:
            return
        rows = sorted({r for r, _ in cells})
        cols = sorted({c for _, c in cells})
        lines = []
        for r in rows:
            lines.append("\t".join((self.item(r, c).text() if self.item(r, c) else "") for c in cols))
        QApplication.clipboard().setText("\n".join(lines))

    def clear_selection(self):
        cells = self._selected_cells()
        if not cells:
            return
        self.blockSignals(True)
        for r, c in cells:
            it = self.item(r, c)
            if it:
                it.setText("")
        self.blockSignals(False)
        self.edited.emit()

    def paste(self):
        text = QApplication.clipboard().text()
        if not text:
            return
        grid = [ln.split("\t") for ln in text.replace("\r\n", "\n").replace("\r", "\n").rstrip("\n").split("\n")]
        r0, c0 = max(self.currentRow(), 0), max(self.currentColumn(), 0)
        visible = [c for c in range(self.columnCount()) if not self.isColumnHidden(c)]
        if c0 not in visible:
            c0 = visible[0]
        start = visible.index(c0)
        self.blockSignals(True)
        while self.rowCount() < r0 + len(grid):
            self.add_blank_row()
        for i, cells in enumerate(grid):
            for j, v in enumerate(cells):
                if start + j >= len(visible):
                    break
                self.item(r0 + i, visible[start + j]).setText(v.strip())
        self.blockSignals(False)
        self.edited.emit()

    def add_blank_row(self):
        was = self.blockSignals(True)  # creating empty cells must not look like an edit
        r = self.rowCount()
        self.insertRow(r)
        for c in range(self.columnCount()):
            self.setItem(r, c, QTableWidgetItem(""))
        self.blockSignals(was)
        return r


class NamesPanel(QWidget):
    changed = Signal()          # any edit (for preview refresh + autosave)
    current_changed = Signal()  # the selected person changed (preview follows)
    import_requested = Signal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self._cols = []      # [(key, label)] for table columns 1..n (column 0 is the name)
        self._visible = []   # keys of the extra columns currently shown

        lay = QVBoxLayout(self)
        lay.setContentsMargins(14, 10, 14, 12)
        lay.setSpacing(8)

        top = QHBoxLayout()
        top.setSpacing(6)
        top.addWidget(section_label("People"))
        self.count = QLabel("")
        self.count.setObjectName("navname")
        top.addWidget(self.count)
        self.summary = QLabel("")
        self.summary.setObjectName("muted")
        top.addWidget(self.summary, 1)
        self.btn_import = QPushButton(" Import…")
        icons.bind(self.btn_import, "mdi6.file-import-outline")
        self.btn_import.setToolTip("Load people from a .txt, .csv or .xlsx file")
        self.btn_import.clicked.connect(self.import_requested)
        self.btn_cols = QPushButton(" Columns")
        self.btn_cols.setToolTip("Choose which certificate details can be set per person")
        icons.bind(self.btn_cols, "mdi6.table-column-plus-after")
        self.cols_menu = QMenu(self)
        self.btn_cols.setMenu(self.cols_menu)
        self.btn_add = QPushButton(" Add row")
        icons.bind(self.btn_add, "mdi6.plus")
        self.btn_del = QPushButton(" Delete rows")
        icons.bind(self.btn_del, "mdi6.trash-can-outline")
        self.btn_clear = QPushButton(" Clear all")
        icons.bind(self.btn_clear, "mdi6.close-circle-outline")
        self.btn_add.clicked.connect(self.add_row)
        self.btn_del.clicked.connect(self.delete_rows)
        self.btn_clear.clicked.connect(self.clear_all)
        for b in (self.btn_import, self.btn_cols, self.btn_add, self.btn_del, self.btn_clear):
            top.addWidget(b)
        lay.addLayout(top)

        self.table = PeopleTable()
        self.table.setAlternatingRowColors(False)
        self.table.setSelectionMode(QAbstractItemView.ExtendedSelection)
        self.table.setEditTriggers(QAbstractItemView.DoubleClicked | QAbstractItemView.EditKeyPressed
                                   | QAbstractItemView.AnyKeyPressed)
        self.table.verticalHeader().setDefaultSectionSize(30)
        self.table.verticalHeader().setMinimumWidth(34)
        self.table.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch)
        self.table.horizontalHeader().setHighlightSections(False)
        self.table.setShowGrid(True)
        self.delegate = DefaultDelegate(self.table)
        self.table.setItemDelegate(self.delegate)
        self.table.itemChanged.connect(self._item_changed)
        self.table.edited.connect(self._edited)
        self.table.currentCellChanged.connect(lambda r, c, pr, pc: r != pr and self.current_changed.emit())
        lay.addWidget(self.table, 1)
        self.hint = QLabel("Type or paste names (Ctrl+V works with columns copied from Excel). "
                           "Use Columns to set a different training title, date, venue… for some people.")
        self.hint.setObjectName("muted")
        lay.addWidget(self.hint)

    # ------------------------------------------------------------ structure
    def configure(self, cert):
        """Set up the columns for a certificate (call before set_people)."""
        self._cols = P.available_columns(cert)
        self.table.blockSignals(True)
        self.table.clear()
        self.table.setRowCount(0)
        self.table.setColumnCount(1 + len(self._cols))
        self.table.setHorizontalHeaderLabels(["Name"] + [lab for _, lab in self._cols])
        self.cols_menu.clear()
        for key, label in self._cols:
            a = self.cols_menu.addAction(label)
            a.setCheckable(True)
            a.setData(key)
            a.toggled.connect(lambda on, k=key: self._toggle_column(k, on))
        self.table.blockSignals(False)
        self.set_defaults(cert)

    def set_defaults(self, cert):
        d = {f["key"]: f["value"] for f in cert["fields"]}
        d.update({k: str(cert.get(k, "")) for k, _ in P.GIVEN_COLUMNS})
        self.delegate.defaults = {i + 1: d.get(k, "") for i, (k, _) in enumerate(self._cols)}
        self.table.viewport().update()

    def _toggle_column(self, key, on):
        if on and key not in self._visible:
            self._visible.append(key)
        elif not on and key in self._visible:
            self._visible.remove(key)
        self._apply_visibility()
        self.changed.emit()

    def _apply_visibility(self):
        for i, (k, _) in enumerate(self._cols):
            self.table.setColumnHidden(i + 1, k not in self._visible)
        for a in self.cols_menu.actions():
            a.blockSignals(True)
            a.setChecked(a.data() in self._visible)
            a.blockSignals(False)
        self.hint.setVisible(not self._visible)

    # ----------------------------------------------------------- data in/out
    def set_people(self, people):
        keys = [k for k, _ in self._cols]
        self.table.blockSignals(True)
        self.table.setRowCount(0)
        for row in people.get("rows", []):
            r = self.table.add_blank_row()
            self.table.item(r, 0).setText(str(row.get("name", "")))
            for i, k in enumerate(keys):
                self.table.item(r, i + 1).setText(str(row.get(k, "")))
        self._visible = [k for k in people.get("visible", []) if k in keys]
        self._apply_visibility()
        self._ensure_blank_row()
        self.table.blockSignals(False)
        self._update_count()
        if self.table.rowCount():
            self.table.setCurrentCell(0, 0)

    def people(self):
        keys = [k for k, _ in self._cols]
        rows = []
        for r in range(self.table.rowCount()):
            d = {}
            for c, k in enumerate(["name"] + keys):
                v = self.table.item(r, c).text().strip() if self.table.item(r, c) else ""
                if v:
                    d[k] = v
            if d:
                rows.append(d)
        return {"visible": list(self._visible), "rows": rows}

    def persons(self):
        keys = {k for k, _ in self._cols}
        out = []
        for row in self.people()["rows"]:
            if row.get("name"):
                out.append((row["name"], {k: v for k, v in row.items() if k in keys}))
        return out

    def apply_import(self, new_rows, replace, show_keys):
        cur = self.people()
        rows = new_rows if replace else cur["rows"] + new_rows
        visible = list(cur["visible"])
        for k in show_keys:
            if k not in visible:
                visible.append(k)
        first = 0 if replace else len(cur["rows"])
        self.set_people({"visible": visible, "rows": rows})
        if self.table.rowCount() > first:
            self.table.setCurrentCell(first, 0)
        self.changed.emit()

    def visible_keys(self):
        return list(self._visible)

    # ------------------------------------------------------------ selection
    def _named(self, r):
        it = self.table.item(r, 0)
        return bool(it and it.text().strip())

    def current_index(self):
        """Index of the selected person within persons() (0 if nothing sensible is selected)."""
        r = self.table.currentRow()
        if r < 0:
            return 0
        before = sum(1 for i in range(r) if self._named(i))
        return before if self._named(r) else max(before - 1, 0)

    def select_person(self, idx):
        n = -1
        for r in range(self.table.rowCount()):
            if self._named(r):
                n += 1
                if n == idx:
                    col = self.table.currentColumn()
                    if col < 0 or self.table.isColumnHidden(col):
                        col = 0
                    self.table.setCurrentCell(r, col)
                    self.table.scrollToItem(self.table.item(r, col))
                    return

    def step(self, d):
        n = sum(1 for r in range(self.table.rowCount()) if self._named(r))
        if n > 1:
            self.select_person((self.current_index() + d) % n)

    # --------------------------------------------------------------- editing
    def _row_blank(self, r):
        return all(not (self.table.item(r, c) and self.table.item(r, c).text().strip())
                   for c in range(self.table.columnCount()))

    def _ensure_blank_row(self):
        if self.table.rowCount() == 0 or not self._row_blank(self.table.rowCount() - 1):
            self.table.add_blank_row()

    def _update_count(self):
        n = sum(1 for r in range(self.table.rowCount()) if self._named(r))
        self.count.setText("%d" % n if n else "")

    def _item_changed(self, _item):
        self._ensure_blank_row()
        self._update_count()
        self.changed.emit()

    def _edited(self):
        self._ensure_blank_row()
        self._update_count()
        self.changed.emit()

    def add_row(self):
        r = self.table.add_blank_row()
        self.table.setCurrentCell(r, 0)
        self.table.editItem(self.table.item(r, 0))

    def delete_rows(self):
        rows = sorted({i.row() for i in self.table.selectedIndexes()}, reverse=True)
        if not rows:
            return
        self.table.blockSignals(True)
        for r in rows:
            self.table.removeRow(r)
        self._ensure_blank_row()
        self.table.blockSignals(False)
        self._update_count()
        self.changed.emit()
        self.current_changed.emit()

    def clear_all(self):
        n = len(self.persons())
        if n > 1 and QMessageBox.question(self, "Clear all", "Remove all %d people from this list?" % n) \
                != QMessageBox.Yes:
            return
        self.set_people({"visible": self._visible, "rows": []})
        self.changed.emit()
        self.current_changed.emit()

    def set_summary(self, count, note=""):
        self.summary.setText(("·  " + note) if note else "")
        self.summary.setToolTip(note)
        self.btn_del.setEnabled(count > 0 or self.table.rowCount() > 1)
