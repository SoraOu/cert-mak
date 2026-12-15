"""Left sidebar: the certificate library."""

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import QHBoxLayout, QLabel, QListWidget, QListWidgetItem, QPushButton, QVBoxLayout, QWidget

from ...ui import icons
from ...ui.widgets import muted_label, section_label


class Sidebar(QWidget):
    cert_selected = Signal(str)
    duplicate_requested = Signal()
    delete_requested = Signal()
    template_requested = Signal()

    def __init__(self, parent=None):
        super().__init__(parent)
        tl = QVBoxLayout(self)
        tl.setContentsMargins(14, 14, 14, 14)
        tl.setSpacing(8)
        tl.addWidget(section_label("Certificates"))
        self.list = QListWidget()
        self.list.currentItemChanged.connect(self._item_changed)
        tl.addWidget(self.list, 1)
        row = QHBoxLayout()
        self.btn_dup = QPushButton(" Duplicate…")
        self.btn_del = QPushButton(" Delete")
        icons.bind(self.btn_dup, "mdi6.content-copy")
        icons.bind(self.btn_del, "mdi6.trash-can-outline")
        self.btn_dup.clicked.connect(self.duplicate_requested)
        self.btn_del.clicked.connect(self.delete_requested)
        row.addWidget(self.btn_dup)
        row.addWidget(self.btn_del)
        tl.addLayout(row)

        tl.addSpacing(8)
        tl.addWidget(muted_label("Template (PDF background)", wrap=False))
        trow = QHBoxLayout()
        self.tmpl_label = QLabel("")
        self.tmpl_label.setMinimumWidth(10)
        self.btn_tmpl = QPushButton("Import…")
        self.btn_tmpl.setToolTip("Choose a blank template PDF (page 1 is used)")
        self.btn_tmpl.clicked.connect(self.template_requested)
        trow.addWidget(self.tmpl_label, 1)
        trow.addWidget(self.btn_tmpl)
        tl.addLayout(trow)

    def set_certs(self, names, active):
        self.list.blockSignals(True)
        self.list.clear()
        for n in names:
            self.list.addItem(QListWidgetItem(n))
        self.select(active)
        self.list.blockSignals(False)

    def select(self, name):
        self.list.blockSignals(True)
        for i in range(self.list.count()):
            if self.list.item(i).text() == name:
                self.list.setCurrentRow(i)
        self.list.blockSignals(False)

    def _item_changed(self, cur, _prev):
        if cur is not None:
            self.cert_selected.emit(cur.text())

    def set_delete_enabled(self, on):
        self.btn_del.setEnabled(on)
        self.btn_del.setToolTip("" if on else "Built-in certificate types can't be deleted")

    def set_template(self, filename, found, path=""):
        fm = self.tmpl_label.fontMetrics()
        self.tmpl_label.setText(fm.elidedText(filename, Qt.ElideMiddle, 170) if found
                                else fm.elidedText("⚠ " + filename + " (missing)", Qt.ElideMiddle, 170))
        self.tmpl_label.setToolTip(path or filename)
