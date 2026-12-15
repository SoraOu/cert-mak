"""Photo Watermark tool window (shown inside the Event Toolkit shell).

Pick a profile, type the captions (event title, date, ...), pick a photos folder, Apply watermark.
Every photo gets the profile's header on top and the banner (with the title
fitted inside its ribbon) at the bottom. Originals are never modified.
"""

import os

from PySide6.QtCore import QSize, Qt, QThread, QTimer, QUrl, Signal
from PySide6.QtGui import QAction, QDesktopServices, QKeySequence, QPixmap
from PySide6.QtWidgets import (QCheckBox, QComboBox, QFileDialog, QFormLayout, QFrame, QHBoxLayout, QLabel,
                               QLineEdit, QMainWindow, QMessageBox, QPlainTextEdit, QProgressBar, QPushButton,
                               QSizePolicy, QSpinBox, QSplitter, QToolBar, QVBoxLayout, QWidget)

from ... import __version__, paths
from ...ui import icons, theme
from ...ui.widgets import Toast, muted_label, scrolled, section_label
from .. import core
from .profile_editor import ProfileEditorDialog
from .worker import BatchWorker, PreviewWorker


class ImageView(QLabel):
    """Shows one image scaled to fit, keeping its aspect ratio."""

    def __init__(self, placeholder):
        super().__init__(placeholder)
        self._pm = None
        self._placeholder = placeholder
        self.setAlignment(Qt.AlignCenter)
        self.setObjectName("muted")
        self.setWordWrap(True)
        self.setMinimumSize(240, 200)
        self.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Ignored)

    def set_image(self, path):
        pm = QPixmap(path)
        self._pm = None if pm.isNull() else pm
        if self._pm is None:
            self.setText("Couldn't show the preview image.")
        self._rescale()

    def clear_image(self):
        self._pm = None
        self.setPixmap(QPixmap())
        self.setText(self._placeholder)

    def resizeEvent(self, e):
        super().resizeEvent(e)
        self._rescale()

    def _rescale(self):
        if self._pm is not None:
            self.setPixmap(self._pm.scaled(self.size() - QSize(16, 16), Qt.KeepAspectRatio,
                                           Qt.SmoothTransformation))


class WatermarkWindow(QMainWindow):
    home_requested = Signal()

    def __init__(self):
        super().__init__()
        self.settings = core.load_settings()
        self._thread = None
        self._worker = None
        self._preview_thread = None
        self._preview_worker = None
        self._preview_path = ""
        self.setWindowTitle("Photo Watermark")
        self.setAcceptDrops(True)

        self._build_actions()
        self._build_menus()
        self._build_toolbar()

        splitter = QSplitter(Qt.Horizontal)
        splitter.addWidget(self._build_left())
        splitter.addWidget(self._build_right())
        splitter.setStretchFactor(0, 0)
        splitter.setStretchFactor(1, 1)
        splitter.setSizes([500, 780])
        splitter.setChildrenCollapsible(False)
        self.setCentralWidget(splitter)
        self.toast = Toast(splitter)

        self._save_timer = QTimer(self)
        self._save_timer.setSingleShot(True)
        self._save_timer.setInterval(1200)
        self._save_timer.timeout.connect(self.persist_settings)
        for sig in (self.in_edit.textChanged, self.out_edit.textChanged,
                    self.resize_check.toggled, self.width_spin.valueChanged):
            sig.connect(lambda *_: self._save_timer.start())

        theme.hub().changed.connect(self._on_theme)
        self.refresh_profiles(select_id=self.settings.get("last_profile_id"))
        self._check_font()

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
        self.act_home = self._act("Home", "mdi6.home-outline", self.home_requested.emit, "Ctrl+Shift+H",
                                  "Back to the Event Toolkit home screen")
        self.act_profiles = self._act("Manage profiles…", "mdi6.image-edit-outline", self.open_profile_editor,
                                      "Ctrl+P", "Create profiles, upload header/banner artwork, place the title box")
        self.act_import = self._act("Import profiles from old tool…", "mdi6.folder-download-outline",
                                    self.import_old_profiles,
                                    tip="Copy profiles from an old upload-templater (NutritionWatermark) folder")
        self.act_preview = self._act("Preview 1 photo", "mdi6.eye-outline", self.start_preview, "Ctrl+R",
                                     "Watermark the first matching photo and show it here")
        self.act_run = self._act("Apply watermark", "mdi6.image-multiple-outline", self.start_run, "Ctrl+E",
                                 "Watermark every photo in the folder")
        self.act_open_out = self._act("Open output folder", "mdi6.folder-open-outline", self.open_output_folder)
        self.act_folder = self._act("Open data folder", None, self.open_data_folder,
                                    tip="Where profiles and settings are stored")
        self.act_quit = self._act("Quit", None, lambda: self.window().close(), "Ctrl+Q")
        self.act_dark = self._act("Dark mode", "mdi6.weather-night", theme.set_dark, checkable=True)
        self.act_dark.blockSignals(True)
        self.act_dark.setChecked(theme.is_dark())
        self.act_dark.blockSignals(False)
        self.act_about = self._act("About Event Toolkit", None, self.about)

    def _build_menus(self):
        mb = self.menuBar()
        m = mb.addMenu("&File")
        m.addAction(self.act_home)
        m.addSeparator()
        m.addAction(self.act_preview)
        m.addAction(self.act_run)
        m.addAction(self.act_open_out)
        m.addSeparator()
        m.addAction(self.act_folder)
        m.addSeparator()
        m.addAction(self.act_quit)
        m = mb.addMenu("&Profiles")
        m.addAction(self.act_profiles)
        m.addAction(self.act_import)
        m = mb.addMenu("&View")
        m.addAction(self.act_dark)
        m = mb.addMenu("&Help")
        m.addAction(self.act_about)

    def _build_toolbar(self):
        tb = QToolBar("Main")
        tb.setMovable(False)
        tb.setToolButtonStyle(Qt.ToolButtonTextBesideIcon)
        self.addToolBar(tb)
        title = QLabel("Photo Watermark")
        title.setObjectName("cardTitle")
        tb.addWidget(title)
        spacer = QWidget()
        spacer.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Preferred)
        tb.addWidget(spacer)
        tb.addAction(self.act_import)
        tb.addAction(self.act_profiles)

    @staticmethod
    def _card(title, step=None, hint=None):
        """A rounded panel with a numbered heading. Returns (frame, body layout)."""
        card = QFrame()
        card.setObjectName("card")
        lay = QVBoxLayout(card)
        lay.setContentsMargins(18, 16, 18, 18)
        lay.setSpacing(10)
        head = QHBoxLayout()
        head.setSpacing(10)
        if step is not None:
            num = QLabel(str(step))
            num.setObjectName("stepNum")
            num.setAlignment(Qt.AlignCenter)
            head.addWidget(num)
        t = QLabel(title)
        t.setObjectName("cardTitle")
        head.addWidget(t)
        head.addStretch(1)
        lay.addLayout(head)
        if hint:
            lay.addWidget(muted_label(hint))
        return card, lay

    def _build_left(self):
        col = QWidget()
        v = QVBoxLayout(col)
        v.setContentsMargins(0, 0, 0, 0)
        v.setSpacing(0)
        form = self._build_form()
        area = scrolled(form)
        # never narrower than the form itself, so rows aren't cut off on the right
        area.setMinimumWidth(form.minimumSizeHint().width() + 18)
        v.addWidget(area, 1)
        v.addWidget(self._build_action_bar())
        return col

    def _build_form(self):
        w = QWidget()
        lay = QVBoxLayout(w)
        lay.setContentsMargins(18, 18, 14, 18)
        lay.setSpacing(14)

        card, c = self._card("Profile", 1)
        row = QHBoxLayout()
        self.profile_combo = QComboBox()
        self.profile_combo.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
        self.profile_combo.currentIndexChanged.connect(self.on_profile_change)
        row.addWidget(self.profile_combo, 1)
        b = QPushButton("Manage…")
        b.clicked.connect(self.open_profile_editor)
        row.addWidget(b)
        c.addLayout(row)
        self.profile_info = muted_label("")
        c.addWidget(self.profile_info)
        if not core.HEIC_SUPPORTED:
            heic = QLabel("iPhone photos (.HEIC) will be skipped: HEIC support (pillow-heif) isn't installed. "
                          "Run <code>pip install pillow-heif</code> and restart the app.")
            heic.setObjectName("banner")
            heic.setWordWrap(True)
            c.addWidget(heic)
        lay.addWidget(card)

        card, c = self._card("Captions", 2, "Each caption goes in its own box on the banner (set the boxes in "
                                            "Manage profiles). Enter makes a line break; text shrinks to fit. "
                                            "Leave one empty to skip it.")
        self.captions_box = QWidget()
        self.captions_form = QVBoxLayout(self.captions_box)
        self.captions_form.setContentsMargins(0, 2, 0, 0)
        self.captions_form.setSpacing(6)
        self.caption_edits = {}     # {caption_id: QPlainTextEdit} for the selected profile
        texts = self.settings.get("caption_texts")
        self._caption_texts = dict(texts) if isinstance(texts, dict) else {}
        self._caption_texts.setdefault(core.TITLE_ID, self.settings.get("last_event_title", ""))
        c.addWidget(self.captions_box)
        lay.addWidget(card)

        card, c = self._card("Photos", 3, "Your originals are never changed. Tip: drag a folder onto this "
                                          "window to pick it.")
        form = QFormLayout()
        form.setHorizontalSpacing(12)
        form.setVerticalSpacing(8)
        form.setLabelAlignment(Qt.AlignLeft | Qt.AlignVCenter)
        self.in_edit = QLineEdit(self.settings.get("last_input_dir", ""))
        self.in_edit.setPlaceholderText("Folder with your photos")
        form.addRow("From", self._with_browse(self.in_edit, self.pick_input))
        self.out_edit = QLineEdit(self.settings.get("last_output_dir", ""))
        self.out_edit.setPlaceholderText("A \"watermarked\" folder inside it")
        form.addRow("Save to", self._with_browse(self.out_edit, self.pick_output))
        c.addLayout(form)
        lay.addWidget(card)

        card, c = self._card("Size", 4, "Smaller files are faster to upload and share.")
        row = QHBoxLayout()
        self.resize_check = QCheckBox("Shrink large photos to a max width of")
        self.resize_check.setChecked(bool(self.settings.get("resize_enabled", False)))
        self.width_spin = QSpinBox()
        self.width_spin.setRange(200, 20000)
        self.width_spin.setSingleStep(100)
        self.width_spin.setSuffix(" px")
        self.width_spin.setMinimumWidth(110)
        self.width_spin.setValue(int(self.settings.get("max_width", 1920) or 1920))
        self.width_spin.setEnabled(self.resize_check.isChecked())
        self.resize_check.toggled.connect(self.width_spin.setEnabled)
        row.addWidget(self.resize_check)
        row.addWidget(self.width_spin)
        row.addStretch(1)
        c.addLayout(row)
        lay.addWidget(card)
        lay.addStretch(1)
        return w

    def _build_action_bar(self):
        bar = QWidget()
        bar.setObjectName("actionBar")
        bar.setAttribute(Qt.WA_StyledBackground, True)
        v = QVBoxLayout(bar)
        v.setContentsMargins(18, 12, 14, 12)
        v.setSpacing(8)
        row = QHBoxLayout()
        self.btn_preview = QPushButton("Preview 1 photo")
        self.btn_preview.setToolTip("Ctrl+R")
        icons.bind(self.btn_preview, "mdi6.eye-outline")
        self.btn_preview.clicked.connect(self.start_preview)
        self.btn_run = QPushButton("Apply watermark")
        self.btn_run.setObjectName("primary")
        self.btn_run.setToolTip("Watermark every photo in the folder (Ctrl+E)")
        self.btn_run.clicked.connect(self.start_run)
        self.btn_cancel = QPushButton("Cancel")
        self.btn_cancel.setVisible(False)
        self.btn_cancel.clicked.connect(self.cancel_run)
        row.addWidget(self.btn_preview)
        row.addStretch(1)
        row.addWidget(self.btn_cancel)
        row.addWidget(self.btn_run)
        v.addLayout(row)
        self.progress = QProgressBar()
        self.progress.setVisible(False)
        v.addWidget(self.progress)
        self.progress_label = muted_label("")
        v.addWidget(self.progress_label)
        return bar

    def _with_browse(self, edit, slot):
        box = QWidget()
        h = QHBoxLayout(box)
        h.setContentsMargins(0, 0, 0, 0)
        h.setSpacing(6)
        h.addWidget(edit, 1)
        b = QPushButton("Browse…")
        b.clicked.connect(slot)
        h.addWidget(b)
        return box

    def _build_right(self):
        w = QWidget()
        lay = QVBoxLayout(w)
        lay.setContentsMargins(6, 18, 18, 18)
        lay.setSpacing(14)

        card, c = self._card("Preview")
        head = c.itemAt(0).layout()
        self.preview_name = muted_label("", wrap=False)
        head.addWidget(self.preview_name)
        self.btn_open_preview = QPushButton("Open full size")
        self.btn_open_preview.setEnabled(False)
        self.btn_open_preview.clicked.connect(self.open_preview_file)
        head.addWidget(self.btn_open_preview)
        self.preview = ImageView("Click \u201cPreview 1 photo\u201d to see how a watermarked photo will look.")
        self.preview.setStyleSheet("QLabel { background: %s; border-radius: 8px; }" % theme.current()["canvas"])
        c.addWidget(self.preview, 1)
        lay.addWidget(card, 1)

        card, c = self._card("Log")
        head = c.itemAt(0).layout()
        self.btn_open = QPushButton("Open output folder")
        icons.bind(self.btn_open, "mdi6.folder-open-outline")
        self.btn_open.clicked.connect(self.open_output_folder)
        head.addWidget(self.btn_open)
        self.log_box = QPlainTextEdit()
        self.log_box.setObjectName("log")
        self.log_box.setReadOnly(True)
        self.log_box.setPlaceholderText("Progress and any skipped or failed photos show up here.")
        self.log_box.setFixedHeight(150)
        c.addWidget(self.log_box)
        lay.addWidget(card)
        return w

    # ============================================================= profiles
    def refresh_profiles(self, select_id=None):
        profiles = core.list_profiles()
        self.profile_combo.blockSignals(True)
        self.profile_combo.clear()
        for pid, name, _orientations in profiles:
            usable = core.usable_orientations(pid)
            self.profile_combo.addItem("%s  (%s)" % (name, core.describe_orientations(usable)), pid)
        target = select_id or core.get_last_used_profile_id()
        idx = self.profile_combo.findData(target)
        self.profile_combo.setCurrentIndex(idx if idx >= 0 else 0)
        self.profile_combo.blockSignals(False)
        if not profiles:
            self.profile_info.setText("No profiles yet. Click \"Manage…\" to create one.")
            self._set_ready(False)
            return
        self.on_profile_change()

    def active_profile_id(self):
        return self.profile_combo.currentData()

    def build_caption_fields(self):
        """One text field per caption of the selected profile. Typed text is kept
        by caption id, so switching profiles back and forth doesn't lose it."""
        self._remember_caption_texts()
        while self.captions_form.count():
            item = self.captions_form.takeAt(0)
            if item.widget():
                item.widget().deleteLater()
        self.caption_edits = {}
        pid = self.active_profile_id()
        caps = core.profile_captions(pid) if pid else []
        for cap in caps:
            label = QLabel(cap["label"])
            label.setObjectName("fieldLabel")
            self.captions_form.addWidget(label)
            edit = QPlainTextEdit(self._caption_texts.get(cap["id"], ""))
            edit.setFixedHeight(84 if cap["id"] == core.TITLE_ID or len(caps) == 1 else 56)
            edit.setPlaceholderText("%s (optional)" % cap["label"] if len(caps) > 1 else cap["label"])
            edit.textChanged.connect(self._save_timer.start)
            self.captions_form.addWidget(edit)
            self.caption_edits[cap["id"]] = edit
        if self.is_busy():
            self.captions_box.setEnabled(False)

    def _remember_caption_texts(self):
        for cid, edit in self.caption_edits.items():
            self._caption_texts[cid] = edit.toPlainText().strip()

    def caption_texts(self):
        """{caption_id: text} for the selected profile's captions."""
        return {cid: e.toPlainText().strip() for cid, e in self.caption_edits.items()}

    def on_profile_change(self, *_):
        pid = self.active_profile_id()
        if not pid:
            return
        core.set_last_used_profile(pid)
        self.build_caption_fields()
        usable = core.usable_orientations(pid)
        if usable:
            self.profile_info.setText("This profile supports: %s" % core.describe_orientations(usable))
        else:
            self.profile_info.setText("This profile has no overlay images yet - add them in Manage profiles.")
        self._set_ready(bool(usable))
        self._save_timer.start()

    def _set_ready(self, ok):
        busy = self.is_busy()
        for w in (self.btn_preview, self.btn_run):
            w.setEnabled(ok and not busy and bool(core.font_path()))
        self.act_preview.setEnabled(self.btn_preview.isEnabled())
        self.act_run.setEnabled(self.btn_run.isEnabled())

    def open_profile_editor(self):
        dlg = ProfileEditorDialog(self, self.active_profile_id())
        dlg.exec()
        self.refresh_profiles(select_id=dlg.active_profile_id or self.active_profile_id())

    def import_old_profiles(self):
        folder = QFileDialog.getExistingDirectory(
            self, "Choose your old watermark tool folder (the one with NutritionWatermark.pyw)")
        if not folder:
            return
        found = core.legacy_profiles_in(folder)
        if not found:
            QMessageBox.information(self, "No profiles found",
                                    "That folder has no profiles.json with matching profiles/ folders.")
            return
        existing = {pid for pid, _n, _o in core.list_profiles()}
        clash = [name for pid, name, _o in found if pid in existing]
        replace = False
        if clash:
            r = QMessageBox.question(
                self, "Profiles already exist",
                "These profiles already exist here:\n\n%s\n\nReplace them with the copies from the old tool? "
                "Choose No to keep the current ones and import only the others." % "\n".join(clash),
                QMessageBox.Yes | QMessageBox.No | QMessageBox.Cancel, QMessageBox.No)
            if r == QMessageBox.Cancel:
                return
            replace = r == QMessageBox.Yes
        try:
            imported, skipped = core.import_legacy_profiles(folder, replace_existing=replace)
        except OSError as e:
            QMessageBox.warning(self, "Import failed", str(e))
            return
        self.refresh_profiles()
        msg = "Imported: %s" % (", ".join(imported) or "nothing")
        if skipped:
            msg += "\nKept existing: %s" % ", ".join(skipped)
        self.toast.show_message(msg, "success" if imported else "info", 5000)

    # =============================================================== inputs
    def pick_input(self):
        folder = QFileDialog.getExistingDirectory(self, "Select the folder with your photos", self.in_edit.text())
        if folder:
            self.set_input_folder(folder)

    def set_input_folder(self, folder):
        folder = os.path.normpath(folder)
        self.in_edit.setText(folder)
        self.out_edit.setText(os.path.join(folder, "watermarked"))

    def pick_output(self):
        folder = QFileDialog.getExistingDirectory(self, "Select where to save watermarked photos",
                                                  self.out_edit.text() or self.in_edit.text())
        if folder:
            self.out_edit.setText(os.path.normpath(folder))


    def max_width(self):
        return self.width_spin.value() if self.resize_check.isChecked() else None

    def persist_settings(self):
        self._remember_caption_texts()
        self.settings.update({
            "caption_texts": dict(self._caption_texts),
            "last_event_title": self._caption_texts.get(core.TITLE_ID, ""),
            "last_input_dir": self.in_edit.text().strip(),
            "last_output_dir": self.out_edit.text().strip(),
            "resize_enabled": self.resize_check.isChecked(),
            "max_width": self.width_spin.value(),
            "last_profile_id": self.active_profile_id(),
        })
        core.save_settings(self.settings)

    def log(self, msg):
        self.log_box.appendPlainText(msg)

    def _check_font(self):
        if not core.font_path():
            self.profile_info.setText("The title font %s is missing from the fonts folder, so watermarking "
                                      "is turned off. Put it in the data folder's fonts/ folder." % core.FONT_FILE)
            self._set_ready(False)

    def _valid_input(self):
        if not self.active_profile_id():
            QMessageBox.warning(self, "No profile", "Please select a profile first.")
            return None
        in_dir = self.in_edit.text().strip()
        if not in_dir or not os.path.isdir(in_dir):
            QMessageBox.warning(self, "Missing folder", "Please select a valid photos folder.")
            return None
        return in_dir

    # ============================================================== preview
    def start_preview(self):
        in_dir = self._valid_input()
        if not in_dir or self._preview_thread is not None:
            return
        self.btn_preview.setEnabled(False)
        self.preview.clear_image()
        self.preview.setText("Generating preview…")
        self._preview_thread = QThread(self)
        self._preview_worker = PreviewWorker(in_dir, self.caption_texts(), self.active_profile_id(), self.max_width())
        self._preview_worker.moveToThread(self._preview_thread)
        self._preview_thread.started.connect(self._preview_worker.run)
        self._preview_worker.done.connect(self.on_preview_done)
        self._preview_thread.start()

    def on_preview_done(self, path, name, error):
        self._preview_thread.quit()
        self._preview_thread.wait()
        self._preview_worker.deleteLater()
        self._preview_thread.deleteLater()
        self._preview_thread = self._preview_worker = None
        self._set_ready(bool(core.usable_orientations(self.active_profile_id() or "")))
        if error:
            self.preview.clear_image()
            self.log("Preview failed: %s" % error)
            self.toast.show_message("Preview failed: %s" % error, "error")
            return
        if not path:
            self.preview.clear_image()
            self.preview.setText("No photo in that folder matches an orientation this profile supports.")
            return
        self._preview_path = path
        self.preview.set_image(path)
        self.preview_name.setText(name)
        self.btn_open_preview.setEnabled(True)

    def open_preview_file(self):
        if self._preview_path and os.path.exists(self._preview_path):
            QDesktopServices.openUrl(QUrl.fromLocalFile(self._preview_path))

    # ================================================================ batch
    def start_run(self):
        in_dir = self._valid_input()
        if not in_dir or self.is_busy():
            return
        out_dir = self.out_edit.text().strip()
        if not out_dir:
            out_dir = os.path.join(in_dir, "watermarked")
            self.out_edit.setText(out_dir)
        if not any(self.caption_texts().values()):
            QMessageBox.warning(self, "Missing caption", "Please type at least one caption (e.g. the event title).")
            return
        files = core.list_supported_files(in_dir)
        if not files:
            QMessageBox.warning(self, "No photos found", "No supported image files found in that folder.")
            return
        conflicts = core.find_existing_conflicts(in_dir, out_dir)
        if conflicts:
            more = "\n…" if len(conflicts) > 10 else ""
            r = QMessageBox.question(
                self, "Files already exist",
                "%d file(s) in the output folder already have the same name and will be OVERWRITTEN:\n\n%s%s"
                "\n\nContinue?" % (len(conflicts), "\n".join(conflicts[:10]), more),
                QMessageBox.Yes | QMessageBox.No, QMessageBox.No)
            if r != QMessageBox.Yes:
                return

        self.persist_settings()
        self.log_box.clear()
        self.progress.setRange(0, len(files))
        self.progress.setValue(0)
        self.progress_label.setText("0 / %d" % len(files))
        self._set_busy(True)

        self._thread = QThread(self)
        self._worker = BatchWorker(in_dir, out_dir, self.caption_texts(), self.active_profile_id(), self.max_width())
        self._worker.moveToThread(self._thread)
        self._thread.started.connect(self._worker.run)
        self._worker.log.connect(self.log)
        self._worker.progress.connect(self.on_progress)
        self._worker.done.connect(self.on_done)
        self._thread.start()

    def on_progress(self, i, total, fname):
        self.progress.setRange(0, total)
        self.progress.setValue(i)
        self.progress_label.setText("%d / %d - %s" % (i, total, fname))

    def on_done(self, ok, msg):
        self._thread.quit()
        self._thread.wait()
        self._worker.deleteLater()
        self._thread.deleteLater()
        self._thread = self._worker = None
        self._set_busy(False)
        if ok:
            self.progress.setValue(self.progress.maximum())
            self.progress_label.setText("Done! " + msg)
            r = QMessageBox.question(self, "Done", "Watermarking complete!\n%s\n\nOpen the output folder now?" % msg,
                                     QMessageBox.Yes | QMessageBox.No, QMessageBox.Yes)
            if r == QMessageBox.Yes:
                self.open_output_folder()
        else:
            self.progress_label.setText(msg)
            self.toast.show_message(msg, "info" if msg == "Cancelled." else "error", 5000)

    def cancel_run(self):
        if self._worker:
            self._worker.cancel()
            self.btn_cancel.setEnabled(False)
            self.progress_label.setText("Cancelling…")

    def _set_busy(self, busy):
        self.progress.setVisible(True)
        self.btn_cancel.setVisible(busy)
        self.btn_cancel.setEnabled(busy)
        for w in (self.profile_combo, self.captions_box, self.in_edit, self.out_edit, self.resize_check,
                  self.width_spin):
            w.setEnabled(not busy)
        if not busy:
            self.width_spin.setEnabled(self.resize_check.isChecked())
        self.act_profiles.setEnabled(not busy)
        self.act_import.setEnabled(not busy)
        self._set_ready(not busy and bool(core.usable_orientations(self.active_profile_id() or "")))

    def is_busy(self):
        return self._thread is not None and self._thread.isRunning()

    # ================================================================= misc
    def open_output_folder(self):
        out_dir = self.out_edit.text().strip()
        if not out_dir or not os.path.isdir(out_dir):
            QMessageBox.information(self, "Folder not found",
                                    "That output folder doesn't exist yet.\nRun \"Apply watermark\" at least once first.")
            return
        QDesktopServices.openUrl(QUrl.fromLocalFile(out_dir))

    def open_data_folder(self):
        QDesktopServices.openUrl(QUrl.fromLocalFile(core.data_dir()))

    def about(self):
        QMessageBox.about(
            self, "About Event Toolkit",
            "<h3>Event Toolkit %s</h3>"
            "<p>Bulk certificates and event photo watermarks.</p>"
            "<p>Photo watermark tool originally developed by Jerome Laurente.</p>"
            "<p><b>Data folder</b><br>%s</p>" % (__version__, paths.user_data_dir()))

    def _on_theme(self, c):
        self.preview.setStyleSheet("QLabel { background: %s; border-radius: 8px; }" % c["canvas"])
        self.act_dark.blockSignals(True)
        self.act_dark.setChecked(theme.is_dark())
        self.act_dark.blockSignals(False)

    def dragEnterEvent(self, e):
        if e.mimeData().hasUrls() and any(os.path.isdir(u.toLocalFile()) for u in e.mimeData().urls()):
            e.acceptProposedAction()

    def dropEvent(self, e):
        if self.is_busy():
            return
        for u in e.mimeData().urls():
            p = u.toLocalFile()
            if os.path.isdir(p):
                self.set_input_folder(p)
                self.toast.show_message("Photos folder: %s" % (os.path.basename(p) or p), "success")
                break
        e.acceptProposedAction()

    def shutdown(self):
        """Stop a running batch and save. Called by the shell before the app quits."""
        if self.is_busy():
            self._worker.cancel()
            self._thread.quit()
            self._thread.wait(8000)
        if self._preview_thread is not None:
            self._preview_thread.quit()
            self._preview_thread.wait(8000)
        self.persist_settings()

    def closeEvent(self, e):
        self.shutdown()
        e.accept()
