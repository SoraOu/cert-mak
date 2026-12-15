"""Import dialog: map the columns of a .csv/.xlsx/.txt file to Name and certificate details."""

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (QCheckBox, QComboBox, QDialog, QDialogButtonBox, QFormLayout, QLabel, QScrollArea,
                               QTableWidget, QTableWidgetItem, QVBoxLayout, QWidget)

from .. import people as P


class ImportDialog(QDialog):
    PREVIEW_ROWS = 6

    def __init__(self, rows, cert, existing, filename, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Import people")
        self.setMinimumWidth(640)
        self._rows = rows
        self._cert = cert
        self._existing = existing
        self._ncols = max(len(r) for r in rows)
        self._options = [("(ignore this column)", None), ("Name", "name")] + \
                        [(label, key) for key, label in P.available_columns(cert)]

        lay = QVBoxLayout(self)
        lay.setSpacing(10)
        info = QLabel("<b>%s</b><br>%d rows, %d columns found. Choose what each column is."
                      % (filename, len(rows), self._ncols))
        lay.addWidget(info)

        self.chk_header = QCheckBox("First row contains column headings")
        self.chk_header.setChecked(P.guess_header(rows, cert))
        self.chk_header.toggled.connect(self._header_toggled)
        lay.addWidget(self.chk_header)

        box = QWidget()
        self.form = QFormLayout(box)
        self.form.setContentsMargins(0, 0, 0, 0)
        self.form.setRowWrapPolicy(QFormLayout.DontWrapRows)
        self.combos = []
        for i in range(self._ncols):
            cb = QComboBox()
            for text, key in self._options:
                cb.addItem(text, key)
            cb.currentIndexChanged.connect(lambda _=0, idx=i: self._combo_changed(idx))
            self.combos.append(cb)
            self.form.addRow(QLabel(""), cb)
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QScrollArea.NoFrame)
        scroll.setWidget(box)
        scroll.setMaximumHeight(210)
        lay.addWidget(scroll)

        self.preview = QTableWidget()
        self.preview.setEditTriggers(QTableWidget.NoEditTriggers)
        self.preview.setSelectionMode(QTableWidget.NoSelection)
        self.preview.setMaximumHeight(190)
        self.preview.horizontalHeader().setStretchLastSection(True)
        lay.addWidget(self.preview)

        self.chk_replace = QCheckBox("Replace the current list (%d people) instead of adding to it" % existing)
        self.chk_replace.setChecked(True)
        self.chk_replace.setVisible(existing > 0)
        lay.addWidget(self.chk_replace)

        self.warn = QLabel("Choose which column holds the names.")
        self.warn.setObjectName("muted")
        lay.addWidget(self.warn)
        self.buttons = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        self.buttons.button(QDialogButtonBox.Ok).setText("Import")
        self.buttons.button(QDialogButtonBox.Ok).setObjectName("primary")
        self.buttons.accepted.connect(self.accept)
        self.buttons.rejected.connect(self.reject)
        lay.addWidget(self.buttons)

        self._header_toggled(self.chk_header.isChecked())

    # ------------------------------------------------------------- logic
    def _header_toggled(self, on):
        header = self._rows[0] + [""] * (self._ncols - len(self._rows[0])) if on else [""] * self._ncols
        mapping = P.guess_mapping(header, self._cert)
        for i, cb in enumerate(self.combos):
            cb.blockSignals(True)
            cb.setCurrentIndex(max(cb.findData(mapping[i]), 0))
            cb.blockSignals(False)
        self._refresh()

    def _combo_changed(self, idx):
        key = self.combos[idx].currentData()
        if key is not None:  # one column per target: clear any other column using it
            for j, cb in enumerate(self.combos):
                if j != idx and cb.currentData() == key:
                    cb.blockSignals(True)
                    cb.setCurrentIndex(0)
                    cb.blockSignals(False)
        self._refresh()

    def _refresh(self):
        header = self.chk_header.isChecked()
        first = self._rows[0] if header else []
        for i in range(self._ncols):
            sample = first[i] if header and i < len(first) else \
                next((r[i] for r in self._rows if i < len(r) and r[i]), "")
            lab = self.form.itemAt(i, QFormLayout.LabelRole).widget()
            lab.setText("Column %d  (%s)" % (i + 1, (sample[:28] + "…") if len(sample) > 28 else sample))
        body = self._rows[1:] if header else self._rows
        shown = body[:self.PREVIEW_ROWS]
        self.preview.clear()
        self.preview.setColumnCount(self._ncols)
        self.preview.setRowCount(len(shown))
        self.preview.setHorizontalHeaderLabels([self.combos[i].currentText() if self.combos[i].currentData()
                                                else "—" for i in range(self._ncols)])
        for r, row in enumerate(shown):
            for c in range(self._ncols):
                it = QTableWidgetItem(row[c] if c < len(row) else "")
                if self.combos[c].currentData() is None:
                    it.setForeground(Qt.gray)
                self.preview.setItem(r, c, it)
        ok = "name" in self.mapping()
        self.buttons.button(QDialogButtonBox.Ok).setEnabled(ok)
        self.warn.setVisible(not ok)

    # ------------------------------------------------------------ result
    def mapping(self):
        return [cb.currentData() for cb in self.combos]

    def has_header(self):
        return self.chk_header.isChecked()

    def replace(self):
        return self.chk_replace.isChecked() if self._existing else True
