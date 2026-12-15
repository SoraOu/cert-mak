"""Certificates tool window (shown inside the Event Toolkit shell)."""

import copy
import os
import re

from PySide6.QtCore import QStandardPaths, Qt, QThread, QTimer, QUrl, Signal
from PySide6.QtGui import QAction, QDesktopServices, QImage, QKeySequence
from PySide6.QtWidgets import (QDialog, QDockWidget, QFileDialog, QHBoxLayout, QInputDialog,
                               QLabel, QMainWindow, QMessageBox, QProgressBar, QPushButton, QSizePolicy, QToolBar,
                               QToolButton, QVBoxLayout, QWidget)

from ... import __version__, paths
from .. import people as P
from ..defaults import CERT_TYPES, SAMPLE_NAME
from ..engine import fonts as F
from ..engine import render as R
from ..names_io import read_table
from ..settings import load_settings, save_settings
from ...ui import icons, theme
from .import_dialog import ImportDialog
from .names_panel import NamesPanel
from .preview import PreviewView
from .properties import PropertiesPanel
from .sidebar import Sidebar
from ...ui.widgets import Toast
from .worker import ExportWorker

NAME_EXTS = (".txt", ".csv", ".xlsx")
FONT_EXTS = (".ttf", ".otf")


class CertificatesWindow(QMainWindow):
    home_requested = Signal()

    def __init__(self):
        super().__init__()
        self.certs, self.people_by_cert, self.active, self.ui = load_settings()
        self._loading = False
        self._exporting = False
        self._thread = None
        self._worker = None
        self._export_count = 0
        self._export_mode = "combined"
        self._last_output = ""
        self._render_scale = 2.0

        c = theme.current()

        self.setAcceptDrops(True)
        self.resize(1440, 880)
        self.setMinimumSize(1020, 660)

        self.sidebar = Sidebar()
        self.names = NamesPanel()
        self.props = PropertiesPanel()
        self.view = PreviewView()
        self.view.set_background(c["canvas"])

        self._build_actions()

        central = QWidget()
        cl = QVBoxLayout(central)
        cl.setContentsMargins(0, 0, 0, 0)
        cl.setSpacing(0)
        cl.addWidget(self._build_navbar())
        cl.addWidget(self.view, 1)
        self.setCentralWidget(central)
        self.toast = Toast(central)

        self._build_menus()
        self._build_toolbar()
        self._build_docks()
        self._build_statusbar()

        # timers: debounced preview + autosave
        self._pv_timer = QTimer(self)
        self._pv_timer.setSingleShot(True)
        self._pv_timer.timeout.connect(self.refresh_preview)
        self._save_timer = QTimer(self)
        self._save_timer.setSingleShot(True)
        self._save_timer.setInterval(1500)
        self._save_timer.timeout.connect(self.save_now)

        # wiring
        self.sidebar.cert_selected.connect(self.on_cert_selected)
        self.sidebar.duplicate_requested.connect(self.duplicate_cert)
        self.sidebar.delete_requested.connect(self.delete_cert)
        self.sidebar.template_requested.connect(self.browse_template)
        self.names.changed.connect(self.on_names_edited)
        self.names.current_changed.connect(lambda: self.schedule_preview(0))
        self.names.import_requested.connect(self.load_names)
        self.props.changed.connect(self.on_props_changed)
        self.props.name_pos_edited.connect(self.view.set_name_point)
        self.props.notify.connect(self.toast.show_message)
        self.view.guide_moved.connect(self.on_guide_moved)
        self.view.box_moved.connect(self.on_box_moved)
        self.view.box_selected.connect(lambda i: self.props.select_box(i, show=True))
        self.props.box_selected.connect(self.view.select_box)
        self.view.zoom_settled.connect(self.on_zoom_settled)

        self.sidebar.set_certs(list(self.certs), self.active)
        self.load_cert(self.active)
        theme.hub().changed.connect(self._on_theme)
        QTimer.singleShot(0, self.refresh_preview)

    # ================================================================ build
    def _act(self, text, icon_name, slot, shortcut=None, tip=None, checkable=False):
        a = QAction(text, self)
        if icon_name:
            icons.bind(a, icon_name)
        if shortcut is not None:
            a.setShortcut(QKeySequence(shortcut))
        if tip:
            a.setToolTip(tip)
            a.setStatusTip(tip)
        if checkable:
            a.setCheckable(True)
            a.toggled.connect(slot)
        else:
            a.triggered.connect(slot)
        return a

    def _build_actions(self):
        self.act_load = self._act("Import people…", "mdi6.file-import-outline", self.load_names, "Ctrl+O",
                                  "Load people (and extra columns) from a .txt, .csv or .xlsx file")
        self.act_export = self._act("Export PDF", "mdi6.file-pdf-box", lambda: self.export("combined"), "Ctrl+E",
                                    "One combined PDF, one page per person")
        self.act_export_many = self._act("Export individual PDFs", "mdi6.file-multiple-outline",
                                         lambda: self.export("individual"), "Ctrl+Shift+E",
                                         "One PDF per person, named after them, in a folder")
        self.act_folder = self._act("Open data folder", "mdi6.folder-open-outline", self.open_data_folder,
                                    tip="Where settings, imported templates and fonts are stored")
        self.act_home = self._act("Home", "mdi6.home-outline", self.home_requested.emit, "Ctrl+Shift+H",
                                  "Back to the Event Toolkit home screen")
        self.act_quit = self._act("Quit", None, lambda: self.window().close(), "Ctrl+Q")
        self.act_fit = self._act("Fit to window", "mdi6.fit-to-screen-outline", self.view.fit, "Ctrl+0")
        self.act_zin = self._act("Zoom in", "mdi6.magnify-plus-outline", self.view.zoom_in, QKeySequence.ZoomIn)
        self.act_zout = self._act("Zoom out", "mdi6.magnify-minus-outline", self.view.zoom_out, QKeySequence.ZoomOut)
        self.act_guide = self._act("Guides", "mdi6.crosshairs-gps", self.view.set_guide_visible,
                                   tip="Show or hide the blue name guide and text box outlines (never printed)",
                                   checkable=True)
        self.act_guide.setChecked(True)
        self.act_dark = self._act("Dark mode", "mdi6.weather-night", self.set_dark, checkable=True)
        self.act_dark.blockSignals(True)  # restoring the saved state must not trigger set_dark yet
        self.act_dark.setChecked(theme.is_dark())
        self.act_dark.blockSignals(False)
        self.act_prev = self._act("Previous name", "mdi6.chevron-left", lambda: self.step_preview(-1), "Alt+Left")
        self.act_next = self._act("Next name", "mdi6.chevron-right", lambda: self.step_preview(1), "Alt+Right")
        self.act_about = self._act("About Event Toolkit", None, self.about)

    def _build_menus(self):
        mb = self.menuBar()
        m = mb.addMenu("&File")
        m.addAction(self.act_home)
        m.addSeparator()
        m.addAction(self.act_load)
        m.addSeparator()
        m.addAction(self.act_export)
        m.addAction(self.act_export_many)
        m.addSeparator()
        m.addAction(self.act_folder)
        m.addSeparator()
        m.addAction(self.act_quit)
        self.menu_view = mb.addMenu("&View")
        for a in (self.act_fit, self.act_zin, self.act_zout):
            self.menu_view.addAction(a)
        self.menu_view.addSeparator()
        self.menu_view.addAction(self.act_prev)
        self.menu_view.addAction(self.act_next)
        self.menu_view.addSeparator()
        self.menu_view.addAction(self.act_guide)
        self.menu_view.addAction(self.act_dark)
        self.menu_view.addSeparator()
        m = mb.addMenu("&Help")
        m.addAction(self.act_about)

    def _build_toolbar(self):
        tb = QToolBar("Main")
        tb.setMovable(False)
        tb.setToolButtonStyle(Qt.ToolButtonTextBesideIcon)
        self.addToolBar(tb)
        title = QLabel("Certificates")
        title.setObjectName("cardTitle")
        tb.addWidget(title)
        spacer = QWidget()
        spacer.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Preferred)
        tb.addWidget(spacer)
        tb.addAction(self.act_load)
        tb.addAction(self.act_export_many)
        tb.addAction(self.act_export)
        tb.widgetForAction(self.act_export).setObjectName("primaryTool")
        tb.widgetForAction(self.act_export).setToolButtonStyle(Qt.ToolButtonTextOnly)
        self.toolbar = tb

    def _tool(self, action):
        b = QToolButton()
        b.setDefaultAction(action)
        b.setToolButtonStyle(Qt.ToolButtonIconOnly)
        return b

    def _build_navbar(self):
        bar = QWidget()
        bar.setObjectName("navbar")
        lay = QHBoxLayout(bar)
        lay.setContentsMargins(12, 6, 12, 6)
        lay.setSpacing(4)
        lay.addWidget(self._tool(self.act_prev))
        self.nav_label = QLabel("")
        self.nav_label.setObjectName("navname")
        self.nav_label.setMinimumWidth(220)
        self.nav_label.setAlignment(Qt.AlignCenter)
        lay.addWidget(self.nav_label)
        lay.addWidget(self._tool(self.act_next))
        lay.addStretch(1)
        for a in (self.act_zout, self.act_zin, self.act_fit):
            lay.addWidget(self._tool(a))
        lay.addSpacing(8)
        g = QToolButton()
        g.setDefaultAction(self.act_guide)
        g.setToolButtonStyle(Qt.ToolButtonTextBesideIcon)
        lay.addWidget(g)
        return bar

    def _build_docks(self):
        self.dock_left = QDockWidget("Library")
        self.dock_left.setWidget(self.sidebar)
        self.dock_left.setFeatures(QDockWidget.DockWidgetMovable | QDockWidget.DockWidgetClosable)
        self.addDockWidget(Qt.LeftDockWidgetArea, self.dock_left)
        self.dock_right = QDockWidget("Properties")
        self.dock_right.setWidget(self.props)
        self.dock_right.setFeatures(QDockWidget.DockWidgetMovable | QDockWidget.DockWidgetClosable)
        self.addDockWidget(Qt.RightDockWidgetArea, self.dock_right)
        self.dock_names = QDockWidget("People")
        self.dock_names.setWidget(self.names)
        self.dock_names.setFeatures(QDockWidget.DockWidgetMovable | QDockWidget.DockWidgetClosable)
        self.addDockWidget(Qt.BottomDockWidgetArea, self.dock_names)
        self.resizeDocks([self.dock_left, self.dock_right], [290, 430], Qt.Horizontal)
        self.resizeDocks([self.dock_names], [250], Qt.Vertical)
        self.menu_view.addSeparator()
        self.menu_view.addAction(self.dock_left.toggleViewAction())
        self.menu_view.addAction(self.dock_right.toggleViewAction())
        self.menu_view.addAction(self.dock_names.toggleViewAction())

    def _build_statusbar(self):
        sb = self.statusBar()
        sb.setSizeGripEnabled(False)
        self.progress = QProgressBar()
        self.progress.setFixedWidth(220)
        self.progress.setVisible(False)
        self.btn_cancel = QPushButton("Cancel")
        self.btn_cancel.setVisible(False)
        self.btn_cancel.clicked.connect(self.cancel_export)
        self.btn_show = QPushButton("Show in folder")
        self.btn_show.setVisible(False)
        self.btn_show.clicked.connect(self.show_output)
        self.fonts_label = QLabel("")
        self.fonts_label.setObjectName("muted")
        for w in (self.progress, self.btn_cancel, self.btn_show, self.fonts_label):
            sb.addPermanentWidget(w)
        self.update_fonts_label()

    def update_fonts_label(self):
        mf = F.missing_fonts()
        if mf:
            self.fonts_label.setText("%d font%s missing, using built-ins  \u24d8" % (len(mf), "" if len(mf) == 1 else "s"))
            self.fonts_label.setToolTip("Not found: " + ", ".join(mf) + "\n\nDrop .ttf/.otf files onto the "
                                        "window, or put them in:\n" + paths.user_dir("fonts"))
        else:
            self.fonts_label.setText("")

    # ============================================================ data model
    def current_cert(self):
        return self.props.collect(self.certs[self.active])

    def store_current(self):
        self.certs[self.active] = self.current_cert()
        self.people_by_cert[self.active] = self.names.people()

    def load_cert(self, name):
        self._loading = True
        try:
            self.active = name
            c = self.certs[name]
            self.props.load(c)
            self.sidebar.select(name)
            self.names.configure(c)
            self.names.set_people(self.people_by_cert.get(name) or P.empty())
            self.sidebar.set_delete_enabled(name not in CERT_TYPES)
            self.view.set_name_point(float(c["name_x"]), float(c["name_y"]))
            self.view.select_box(self.props.current_box())
            self.setWindowTitle("%s — Certificates" % name)
        finally:
            self._loading = False

    def save_now(self):
        self.store_current()
        save_settings(self.certs, self.people_by_cert, self.active, self.ui)

    def schedule_save(self):
        self._save_timer.start()

    # ============================================================== preview
    def schedule_preview(self, delay=150):
        if self._loading or self._exporting:
            return
        self._pv_timer.start(delay)

    def _desired_scale(self):
        s = self.view.scale_factor() * self.devicePixelRatioF()
        return min(4.0, max(1.5, round(s * 2) / 2))

    def on_zoom_settled(self, _):
        want = self._desired_scale()
        if abs(want - self._render_scale) / self._render_scale > 0.2:
            self._render_scale = want
            self.schedule_preview(30)

    def refresh_preview(self):
        if self._exporting:
            return
        cert = self.current_cert()
        self.names.set_defaults(cert)
        persons = self.names.persons()
        idx = min(self.names.current_index(), max(len(persons) - 1, 0))
        self._update_nav(persons, idx)
        self._update_summary(persons, cert)

        person = persons[idx] if persons else SAMPLE_NAME
        try:
            self.view.set_text_boxes(R.text_box_areas(person, cert))
        except Exception:  # outlines are a convenience; never block the preview
            self.view.set_text_boxes([])

        template = paths.resolve_file(cert["template"], "templates")
        self.sidebar.set_template(os.path.basename(cert["template"]), bool(template), template or "")
        if not template:
            self.view.show_message("Template not found:\n%s\n\nDrop a PDF onto this window, or click\n"
                                   "Import… in the Library panel." % os.path.basename(cert["template"]))
            return
        try:
            raw, w, h, stride, pw, ph = R.render_preview(person, cert, template, self._render_scale)
        except Exception as e:
            self.view.show_message("Preview failed:\n%s" % e)
            return
        img = QImage(raw, w, h, stride, QImage.Format_RGB888).copy()
        self.view.set_image(img, self._render_scale, pw, ph)

    def _update_nav(self, persons, idx):
        n = len(persons)
        if n:
            nm = self.nav_label.fontMetrics().elidedText(persons[idx][0], Qt.ElideRight, 260)
            self.nav_label.setText("%s   ·   %d of %d" % (nm, idx + 1, n))
        else:
            self.nav_label.setText("Sample name (add people to preview them)")
        self.act_prev.setEnabled(n > 1)
        self.act_next.setEnabled(n > 1)

    def _update_summary(self, persons, cert):
        shrunk = too_long = 0
        try:
            for name, _ in persons[:3000]:
                size, fits = R.fit_name(name, cert)
                if not fits:
                    too_long += 1
                elif size < cert["name_size"]:
                    shrunk += 1
        except Exception:
            pass
        notes = []
        if shrunk:
            notes.append("%d name%s will be shrunk to fit" % (shrunk, "" if shrunk == 1 else "s"))
        if too_long:
            notes.append("%d too long even at the smallest size" % too_long)
        seen = {(n.lower(), tuple(sorted(e.items()))) for n, e in persons}
        dupes = len(persons) - len(seen)
        if dupes:
            notes.append("%d duplicate%s" % (dupes, "" if dupes == 1 else "s"))
        self.names.set_summary(len(persons), " · ".join(notes))

    def step_preview(self, d):
        self.names.step(d)

    # ============================================================== handlers
    def on_props_changed(self, delay):
        self.schedule_preview(delay)
        self.schedule_save()

    def on_guide_moved(self, x, y):
        self.props.set_name_pos(x, y)
        self.schedule_preview(40)
        self.schedule_save()

    def on_box_moved(self, index, x, y):
        self.props.set_box_pos(index, x, y)
        self.schedule_preview(40)
        self.schedule_save()

    def on_names_edited(self):
        self.schedule_preview(450)
        self.schedule_save()

    def on_cert_selected(self, name):
        if self._loading or name == self.active:
            return
        self.store_current()
        self.load_cert(name)
        self.refresh_preview()
        self.view.fit()
        self.schedule_save()

    def duplicate_cert(self):
        self.store_current()
        n, ok = QInputDialog.getText(self, "Duplicate certificate",
                                     "Name for the new certificate type\n(it starts as a copy of the current one):")
        n = n.strip()
        if not ok or not n:
            return
        if n in self.certs:
            QMessageBox.warning(self, "Already exists", "A certificate called '%s' already exists." % n)
            return
        cur = self.certs[self.active]
        c = copy.deepcopy(cur)
        c["base"] = cur.get("base", self.active if self.active in CERT_TYPES else next(iter(CERT_TYPES)))
        self.certs[n] = c
        self.people_by_cert[n] = P.empty()
        self.sidebar.set_certs(list(self.certs), n)
        self.load_cert(n)
        self.refresh_preview()
        self.schedule_save()
        self.toast.show_message("Created '%s'" % n, "success")

    def delete_cert(self):
        n = self.active
        if n in CERT_TYPES:
            return
        if QMessageBox.question(self, "Delete certificate",
                                "Delete the certificate type '%s'?\nThis can't be undone." % n) != QMessageBox.Yes:
            return
        self.certs.pop(n, None)
        self.people_by_cert.pop(n, None)
        first = next(iter(self.certs))
        self.sidebar.set_certs(list(self.certs), first)
        self.load_cert(first)
        self.refresh_preview()
        self.schedule_save()

    def browse_template(self):
        p, _ = QFileDialog.getOpenFileName(self, "Choose a template PDF", self.ui.get("last_dir", ""),
                                           "PDF template (*.pdf)")
        if p:
            self.import_template(p)

    def import_template(self, path):
        try:
            name = paths.import_file(path, "templates")
        except OSError as e:
            self.toast.show_message("Couldn't import the template: %s" % e, "error")
            return
        self.certs[self.active]["template"] = name
        self.refresh_preview()
        self.view.fit()
        self.schedule_save()
        self.toast.show_message("Template set to %s" % name, "success")

    def load_names(self):
        p, _ = QFileDialog.getOpenFileName(self, "Import people", self.ui.get("last_dir", ""),
                                           "People lists (*.txt *.csv *.xlsx)")
        if p:
            self.load_names_from(p)

    def load_names_from(self, path):
        try:
            rows = read_table(path)
        except ImportError:
            self.toast.show_message("Reading .xlsx needs the 'openpyxl' package (pip install openpyxl).", "error", 6000)
            return
        except Exception as e:
            self.toast.show_message("Couldn't load the file: %s" % e, "error", 6000)
            return
        if not rows:
            self.toast.show_message("No names found in that file.", "error")
            return
        self.ui["last_dir"] = os.path.dirname(path)
        existing = len(self.names.persons())
        if max(len(r) for r in rows) <= 1:  # a plain list of names: no questions asked
            new_rows = [{"name": r[0]} for r in rows if r and r[0].strip()]
            replace, show = True, []
        else:
            dlg = ImportDialog(rows, self.current_cert(), existing, os.path.basename(path), self)
            if dlg.exec() != QDialog.Accepted:
                return
            mapping = dlg.mapping()
            new_rows = P.rows_to_people(rows, mapping, dlg.has_header())
            replace, show = dlg.replace(), [m for m in mapping if m and m != "name"]
        if not new_rows:
            self.toast.show_message("No people found with those settings.", "error")
            return
        self.names.apply_import(new_rows, replace, show)
        self.refresh_preview()
        self.schedule_save()
        n = len(new_rows)
        self.toast.show_message("Loaded %d %s" % (n, "person" if n == 1 else "people"), "success")

    # ================================================================ export
    def _output_default_dir(self):
        d = self.ui.get("last_dir")
        if d and os.path.isdir(d):
            return d
        return QStandardPaths.writableLocation(QStandardPaths.DocumentsLocation) or os.path.expanduser("~")

    def export(self, mode):
        if self._exporting:
            return
        self.store_current()
        cert = self.certs[self.active]
        template = paths.resolve_file(cert["template"], "templates")
        if not template:
            self.toast.show_message("The template PDF is missing — import it first.", "error")
            return
        names = self.names.persons()
        if not names:
            self.toast.show_message("Add at least one name first.", "error")
            self.names.table.setFocus()
            return
        conflict = "overwrite"
        slug = re.sub(r"[^A-Za-z0-9]+", "_", self.active).strip("_") or "certificates"
        start = self._output_default_dir()
        if mode == "combined":
            out, _ = QFileDialog.getSaveFileName(self, "Export PDF",
                                                 os.path.join(start, "certificates_%s.pdf" % slug), "PDF (*.pdf)")
            if not out:
                return
            if not out.lower().endswith(".pdf"):
                out += ".pdf"
        else:
            out = QFileDialog.getExistingDirectory(self, "Choose a folder for the individual PDFs", start)
            if not out:
                return
            clash = R.existing_conflicts(names, out)
            if clash:
                conflict = self._ask_conflict(clash, len(names))
                if conflict is None:
                    return
        self.ui["last_dir"] = out if mode == "individual" else os.path.dirname(out)
        self._start_worker(mode, names, copy.deepcopy(cert), template, out, conflict)

    def _ask_conflict(self, clash, total):
        """Some files already exist in the chosen folder: replace, keep both, or cancel."""
        box = QMessageBox(self)
        box.setIcon(QMessageBox.Warning)
        box.setWindowTitle("Files already exist")
        e = ", ".join(clash[:3]) + (" …" if len(clash) > 3 else "")
        box.setText("%d of the %d files already exist in this folder." % (len(clash), total))
        box.setInformativeText("For example: %s\n\nReplace them, or keep the existing files and number the new ones?" % e)
        b_replace = box.addButton("Replace", QMessageBox.DestructiveRole)
        b_keep = box.addButton("Keep both", QMessageBox.AcceptRole)
        box.addButton(QMessageBox.Cancel)
        box.setDefaultButton(b_keep)
        box.exec()
        if box.clickedButton() is b_replace:
            return "overwrite"
        if box.clickedButton() is b_keep:
            return "rename"
        return None

    def _start_worker(self, mode, names, cert, template, out, conflict="overwrite"):
        self._export_mode = mode
        self._export_count = len(names)
        self._set_busy(True)
        self.progress.setRange(0, len(names))
        self.progress.setValue(0)
        self.progress.setFormat("%v / %m")
        self._thread = QThread(self)
        self._worker = ExportWorker(mode, names, cert, template, out, conflict)
        self._worker.moveToThread(self._thread)
        self._thread.started.connect(self._worker.run)
        self._worker.progress.connect(self.on_export_progress)
        self._worker.done.connect(self.on_export_done)
        self._worker.done.connect(self._thread.quit)
        self._thread.finished.connect(self._cleanup_thread)
        self._thread.start()

    def _set_busy(self, busy):
        self._exporting = busy
        self.dock_left.setEnabled(not busy)
        self.dock_right.setEnabled(not busy)
        self.dock_names.setEnabled(not busy)
        for a in (self.act_export, self.act_export_many, self.act_load):
            a.setEnabled(not busy)
        self.progress.setVisible(busy)
        self.btn_cancel.setVisible(busy)
        self.btn_cancel.setEnabled(True)
        if busy:
            self.btn_show.setVisible(False)
            self.statusBar().showMessage("Generating…")

    def cancel_export(self):
        if self._worker:
            self._worker.cancel()
            self.btn_cancel.setEnabled(False)
            self.statusBar().showMessage("Cancelling…")

    def on_export_progress(self, i, n):
        self.progress.setValue(i)
        self.statusBar().showMessage("Generating %d / %d …" % (i, n))

    def on_export_done(self, ok, msg):
        self._set_busy(False)
        if ok:
            n = self._export_count
            self._last_output = msg
            self.btn_show.setVisible(True)
            self.statusBar().showMessage("Saved to " + msg, 10000)
            what = "certificate" if n == 1 else "certificates"
            self.toast.show_message("Saved %d %s" % (n, what) if self._export_mode == "combined"
                                    else "Saved %d separate PDF%s" % (n, "" if n == 1 else "s"), "success")
        else:
            self.statusBar().clearMessage()
            self.toast.show_message(msg, "info" if "cancel" in msg.lower() else "error", 6000)
        self.schedule_preview(50)

    def _cleanup_thread(self):
        if self._worker:
            self._worker.deleteLater()
        if self._thread:
            self._thread.deleteLater()
        self._worker = self._thread = None

    def show_output(self):
        p = self._last_output
        folder = p if os.path.isdir(p) else os.path.dirname(p)
        if folder:
            QDesktopServices.openUrl(QUrl.fromLocalFile(folder))

    # ================================================================== misc
    def set_dark(self, on):
        theme.set_dark(on)   # app-wide; _on_theme repaints this window

    def _on_theme(self, c):
        self.view.set_background(c["canvas"])
        self.act_dark.blockSignals(True)
        self.act_dark.setChecked(theme.is_dark())
        self.act_dark.blockSignals(False)

    def open_data_folder(self):
        QDesktopServices.openUrl(QUrl.fromLocalFile(paths.user_data_dir()))

    def about(self):
        QMessageBox.about(
            self, "About Event Toolkit",
            "<h3>Event Toolkit %s</h3>"
            "<p>Bulk certificates and event photo watermarks.</p>"
            "<p><b>Data folder</b><br>%s</p>"
            "<p>Put template PDFs in <code>templates/</code> and fonts in <code>fonts/</code> inside it "
            "(or just drag them onto the window).</p>" % (__version__, paths.user_data_dir()))

    # ----------------------------------------------------------- drag & drop
    def dragEnterEvent(self, e):
        if e.mimeData().hasUrls() and any(u.isLocalFile() for u in e.mimeData().urls()):
            e.acceptProposedAction()

    def dropEvent(self, e):
        for u in e.mimeData().urls():
            p = u.toLocalFile()
            ext = os.path.splitext(p)[1].lower()
            if ext == ".pdf":
                self.import_template(p)
            elif ext in NAME_EXTS:
                self.load_names_from(p)
            elif ext in FONT_EXTS:
                try:
                    name = paths.import_file(p, "fonts")
                except OSError as ex:
                    self.toast.show_message("Couldn't import the font: %s" % ex, "error")
                    continue
                F.discover()
                self.props.refresh_font_choices()
                self.update_fonts_label()
                self.refresh_preview()
                self.toast.show_message("Font added: %s" % name, "success")
        e.acceptProposedAction()

    def is_busy(self):
        return self._thread is not None and self._thread.isRunning()

    def shutdown(self):
        """Stop a running export and save. Called by the shell before the app quits."""
        if self.is_busy():
            self._worker.cancel()
            self._thread.quit()
            self._thread.wait(8000)
        self.save_now()

    def closeEvent(self, e):
        self.shutdown()
        e.accept()
