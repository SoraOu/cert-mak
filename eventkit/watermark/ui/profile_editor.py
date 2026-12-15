"""Profile editor: create/delete profiles, upload header + banner artwork, and
drag the box where the event title goes (ported from TextZoneEditor.pyw).

Zoom: [-]/[+], Fit, 1:1, or Ctrl + mouse wheel (centered on the cursor).
Plain wheel scrolls up/down; Shift + wheel scrolls left/right.
"""

from PIL import Image
from PySide6.QtCore import QRectF, Qt, QTimer
from PySide6.QtGui import QBrush, QColor, QImage, QPainter, QPen, QPixmap
from PySide6.QtWidgets import (QCheckBox, QComboBox, QDialog, QDialogButtonBox, QFileDialog, QGraphicsRectItem,
                               QGraphicsScene, QGraphicsView, QHBoxLayout, QLabel, QLineEdit, QMessageBox,
                               QPlainTextEdit, QPushButton, QStackedWidget, QVBoxLayout, QWidget)

from ...ui.widgets import muted_label, section_label
from .. import core

ORIENTATION_LABELS = {"landscape": "Landscape banner", "portrait": "Portrait banner"}
SAMPLE_TEXT_DEFAULT = "Sample Event Title\nSecond Line"
MIN_SCALE, MAX_SCALE, ZOOM_STEP = 0.05, 3.0, 1.25


def pil_to_pixmap(img):
    img = img.convert("RGBA")
    qimg = QImage(img.tobytes("raw", "RGBA"), img.width, img.height, 4 * img.width, QImage.Format_RGBA8888)
    return QPixmap.fromImage(qimg.copy())


class ZoneCanvas(QGraphicsView):
    """Shows the banner (with sample text) and lets the user drag the text box.
    Scene coordinates are the banner's real pixels."""

    def __init__(self, on_box_drawn, on_zoom):
        super().__init__()
        self._on_box_drawn = on_box_drawn
        self._on_zoom = on_zoom
        self.setScene(QGraphicsScene(self))
        self.setRenderHints(QPainter.Antialiasing | QPainter.SmoothPixmapTransform)
        self.setTransformationAnchor(QGraphicsView.AnchorUnderMouse)
        self.setDragMode(QGraphicsView.NoDrag)
        self.viewport().setCursor(Qt.CrossCursor)
        self._pix = self.scene().addPixmap(QPixmap())
        pen = QPen(QColor("#ff3b30"), 2, Qt.DashLine)
        pen.setCosmetic(True)
        self._rect = QGraphicsRectItem()
        self._rect.setPen(pen)
        self._rect.setBrush(QBrush(QColor(255, 59, 48, 30)))
        self._rect.setZValue(1)
        self.scene().addItem(self._rect)
        self._drag_start = None
        self._img_size = (0, 0)

    def set_image(self, pixmap, keep_view=False):
        self._pix.setPixmap(pixmap)
        self._img_size = (pixmap.width(), pixmap.height())
        self.scene().setSceneRect(QRectF(0, 0, pixmap.width(), pixmap.height()))
        if not keep_view:
            self.fit()

    def set_box(self, box):
        if box:
            l, t, r, b = box
            self._rect.setRect(QRectF(l, t, r - l, b - t))
            self._rect.show()
        else:
            self._rect.hide()

    # ---- zoom
    def scale_factor(self):
        return self.transform().m11()

    def set_scale(self, s):
        s = max(MIN_SCALE, min(MAX_SCALE, s))
        cur = self.scale_factor() or 1.0
        self.scale(s / cur, s / cur)
        self._on_zoom(s)

    def zoom_in(self):
        self.set_scale(self.scale_factor() * ZOOM_STEP)

    def zoom_out(self):
        self.set_scale(self.scale_factor() / ZOOM_STEP)

    def actual(self):
        self.set_scale(1.0)

    def fit(self):
        w, h = self._img_size
        if not w or not h:
            return
        vp = self.viewport().size()
        self.set_scale(min((vp.width() - 4) / w, (vp.height() - 4) / h, 1.0))
        self.centerOn(w / 2, h / 2)

    def wheelEvent(self, e):
        if e.modifiers() & Qt.ControlModifier:
            self.set_scale(self.scale_factor() * (ZOOM_STEP if e.angleDelta().y() > 0 else 1 / ZOOM_STEP))
        elif e.modifiers() & Qt.ShiftModifier:
            bar = self.horizontalScrollBar()
            bar.setValue(bar.value() - e.angleDelta().y())
        else:
            super().wheelEvent(e)

    # ---- drawing the box
    def _scene_point(self, e):
        p = self.mapToScene(e.position().toPoint())
        w, h = self._img_size
        return min(max(p.x(), 0), w), min(max(p.y(), 0), h)

    def mousePressEvent(self, e):
        if e.button() == Qt.LeftButton and self._img_size[0]:
            self._drag_start = self._scene_point(e)
            x, y = self._drag_start
            self._rect.setRect(QRectF(x, y, 0, 0))
            self._rect.show()
        else:
            super().mousePressEvent(e)

    def mouseMoveEvent(self, e):
        if self._drag_start:
            (sx, sy), (x, y) = self._drag_start, self._scene_point(e)
            self._rect.setRect(QRectF(min(sx, x), min(sy, y), abs(x - sx), abs(y - sy)))
        else:
            super().mouseMoveEvent(e)

    def mouseReleaseEvent(self, e):
        if self._drag_start and e.button() == Qt.LeftButton:
            (sx, sy), (x, y) = self._drag_start, self._scene_point(e)
            self._drag_start = None
            left, right = sorted((sx, x))
            top, bottom = sorted((sy, y))
            # ignore clicks / tiny drags (measured on screen, so zoom doesn't matter)
            if (right - left) * self.scale_factor() < 4 or (bottom - top) * self.scale_factor() < 4:
                self._on_box_drawn(None)
                return
            self._on_box_drawn((round(left), round(top), round(right), round(bottom)))
        else:
            super().mouseReleaseEvent(e)


class NewProfileDialog(QDialog):
    def __init__(self, parent):
        super().__init__(parent)
        self.setWindowTitle("New profile")
        lay = QVBoxLayout(self)
        lay.addWidget(QLabel("<b>Department / office name</b>"))
        self.name_edit = QLineEdit()
        self.name_edit.setPlaceholderText("e.g. Municipal Health Office")
        lay.addWidget(self.name_edit)
        lay.addSpacing(8)
        lay.addWidget(QLabel("<b>Which photo orientations will this profile use?</b>"))
        self.landscape = QCheckBox("Landscape (wider than tall)")
        self.portrait = QCheckBox("Portrait (taller than wide)")
        self.landscape.setChecked(True)
        self.portrait.setChecked(True)
        lay.addWidget(self.landscape)
        lay.addWidget(self.portrait)
        buttons = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        buttons.button(QDialogButtonBox.Ok).setText("Create profile")
        buttons.accepted.connect(self._submit)
        buttons.rejected.connect(self.reject)
        lay.addWidget(buttons)
        self.setMinimumWidth(380)

    def _submit(self):
        if not self.name_edit.text().strip():
            QMessageBox.warning(self, "Missing name", "Please enter a name for this profile.")
            return
        if not self.orientations():
            QMessageBox.warning(self, "Choose at least one",
                                "Please select at least one orientation (landscape and/or portrait).")
            return
        self.accept()

    def name(self):
        return self.name_edit.text().strip()

    def orientations(self):
        return [o for o, cb in (("landscape", self.landscape), ("portrait", self.portrait)) if cb.isChecked()]


class ProfileEditorDialog(QDialog):
    def __init__(self, parent=None, profile_id=None):
        super().__init__(parent)
        self.setWindowTitle("Manage profiles")
        self.resize(1080, 820)
        self.active_profile_id = None
        self.orientation = "landscape"
        self.raw_banner = None      # full-res PIL image (RGBA)
        self.current_box = None
        self.saved_box = None       # what's on disk, to spot unsaved changes

        lay = QVBoxLayout(self)
        lay.setContentsMargins(16, 14, 16, 12)

        row = QHBoxLayout()
        row.addWidget(QLabel("Profile"))
        self.profile_combo = QComboBox()
        self.profile_combo.setMinimumWidth(280)
        self.profile_combo.activated.connect(self._profile_picked)
        row.addWidget(self.profile_combo)
        b = QPushButton("New profile…")
        b.clicked.connect(self.new_profile)
        row.addWidget(b)
        self.btn_delete = QPushButton("Delete profile")
        self.btn_delete.clicked.connect(self.delete_profile)
        row.addWidget(self.btn_delete)
        row.addStretch(1)
        lay.addLayout(row)

        row = QHBoxLayout()
        row.addWidget(QLabel("Editing"))
        self.orient_combo = QComboBox()
        for key, label in ORIENTATION_LABELS.items():
            self.orient_combo.addItem(label, key)
        self.orient_combo.activated.connect(self._orientation_picked)
        row.addWidget(self.orient_combo)
        row.addSpacing(12)
        self.btn_header = QPushButton("Set header image…")
        self.btn_header.clicked.connect(lambda: self.upload_overlay("header"))
        self.btn_banner = QPushButton("Set banner image…")
        self.btn_banner.clicked.connect(lambda: self.upload_overlay("banner"))
        row.addWidget(self.btn_header)
        row.addWidget(self.btn_banner)
        row.addStretch(1)
        lay.addLayout(row)

        self.status = muted_label("")
        lay.addWidget(self.status)

        self._render_timer = QTimer(self)   # re-render after typing pauses (the banner is large)
        self._render_timer.setSingleShot(True)
        self._render_timer.setInterval(250)
        self._render_timer.timeout.connect(lambda: self.rebuild_preview(keep_view=True))

        self.stack = QStackedWidget()
        empty = QLabel("This orientation isn't set up for this profile yet.\n\nUse \"Set header image…\" and "
                       "\"Set banner image…\" above (transparent PNGs) to get started.")
        empty.setAlignment(Qt.AlignCenter)
        empty.setObjectName("muted")
        empty.setWordWrap(True)
        self.stack.addWidget(empty)
        self.stack.addWidget(self._build_editor())
        lay.addWidget(self.stack, 1)

        row = QHBoxLayout()
        row.addWidget(muted_label("Saved boxes are used by Photo Watermark right away."), 1)
        self.btn_reset = QPushButton("Reset to default")
        self.btn_reset.clicked.connect(self.reset_default)
        self.btn_save = QPushButton("Save text box")
        self.btn_save.setObjectName("primary")
        self.btn_save.clicked.connect(self.save_zone)
        close = QPushButton("Close")
        close.clicked.connect(self.close)
        for w in (self.btn_reset, self.btn_save, close):
            row.addWidget(w)
        lay.addLayout(row)

        self.refresh_profiles(select_id=profile_id)

    def _build_editor(self):
        w = QWidget()
        lay = QVBoxLayout(w)
        lay.setContentsMargins(0, 6, 0, 0)
        row = QHBoxLayout()
        row.addWidget(QLabel("Zoom"))
        for text, slot in (("−", lambda: self.canvas.zoom_out()), ("+", lambda: self.canvas.zoom_in())):
            b = QPushButton(text)
            b.setFixedWidth(34)
            b.clicked.connect(slot)
            row.addWidget(b)
            if text == "−":
                self.zoom_label = QLabel("100%")
                self.zoom_label.setMinimumWidth(48)
                self.zoom_label.setAlignment(Qt.AlignCenter)
                row.addWidget(self.zoom_label)
        for text, slot in (("Fit to window", lambda: self.canvas.fit()), ("1:1 pixels", lambda: self.canvas.actual())):
            b = QPushButton(text)
            b.clicked.connect(slot)
            row.addWidget(b)
        row.addWidget(muted_label("Ctrl + wheel zooms at the cursor · Shift + wheel scrolls sideways", wrap=False))
        row.addStretch(1)
        lay.addLayout(row)
        lay.addWidget(QLabel("<b>Click and drag on the image to draw the box where the event title goes.</b>"))
        self.canvas = ZoneCanvas(self._box_drawn, lambda s: self.zoom_label.setText("%d%%" % round(s * 100)))
        self.canvas.setBackgroundBrush(QColor("#dddddd"))
        lay.addWidget(self.canvas, 1)
        self.coords = muted_label("No box drawn yet.")
        lay.addWidget(self.coords)
        lay.addWidget(section_label("Sample text for the preview (not saved)"))
        self.sample_edit = QPlainTextEdit(SAMPLE_TEXT_DEFAULT)
        self.sample_edit.setFixedHeight(60)
        self.sample_edit.textChanged.connect(self._render_timer.start)
        lay.addWidget(self.sample_edit)
        return w

    # ============================================================= profiles
    def refresh_profiles(self, select_id=None):
        profiles = core.list_profiles()
        self.profile_combo.clear()
        for pid, name, _o in profiles:
            self.profile_combo.addItem(name, pid)
        has = bool(profiles)
        for w in (self.btn_delete, self.btn_header, self.btn_banner, self.orient_combo):
            w.setEnabled(has)
        if not has:
            self.active_profile_id = None
            self.status.setText("No profiles yet. Click \"New profile…\" to create one.")
            self._show_empty()
            return
        idx = self.profile_combo.findData(select_id or core.get_last_used_profile_id())
        self.profile_combo.setCurrentIndex(max(idx, 0))
        self.active_profile_id = self.profile_combo.currentData()
        core.set_last_used_profile(self.active_profile_id)
        self.load_orientation(self.orientation)

    def _profile_picked(self, _index):
        pid = self.profile_combo.currentData()
        if pid == self.active_profile_id:
            return
        if not self._confirm_discard():
            self.profile_combo.setCurrentIndex(self.profile_combo.findData(self.active_profile_id))
            return
        self.active_profile_id = pid
        core.set_last_used_profile(pid)
        self.load_orientation(self.orientation)

    def new_profile(self):
        if not self._confirm_discard():
            return
        dlg = NewProfileDialog(self)
        if dlg.exec() != QDialog.Accepted:
            return
        pid = core.create_profile(dlg.name(), dlg.orientations())
        self.orientation = dlg.orientations()[0]
        self.refresh_profiles(select_id=pid)
        QMessageBox.information(self, "Profile created",
                                "\"%s\" created.\n\nNow use \"Set header image…\" and \"Set banner image…\" to "
                                "upload artwork for each orientation you selected." % dlg.name())

    def delete_profile(self):
        if not self.active_profile_id:
            return
        name = core.profile_name(self.active_profile_id)
        r = QMessageBox.question(self, "Delete profile",
                                 "Delete \"%s\" and all its overlay images?\nThis cannot be undone." % name,
                                 QMessageBox.Yes | QMessageBox.No, QMessageBox.No)
        if r != QMessageBox.Yes:
            return
        core.delete_profile(self.active_profile_id)
        self.saved_box = self.current_box = None
        self.refresh_profiles()

    # ========================================================== orientation
    def _orientation_picked(self, _index):
        o = self.orient_combo.currentData()
        if o == self.orientation:
            return
        if not self._confirm_discard():
            self.orient_combo.setCurrentIndex(self.orient_combo.findData(self.orientation))
            return
        self.load_orientation(o)

    def load_orientation(self, orientation):
        self.orientation = orientation
        self.orient_combo.setCurrentIndex(self.orient_combo.findData(orientation))
        self.raw_banner = None
        self.current_box = self.saved_box = None
        pid = self.active_profile_id
        if not pid:
            self._show_empty()
            return
        label = ORIENTATION_LABELS[orientation]
        if not core.profile_has_usable_orientation(pid, orientation):
            if orientation in core.profile_orientations(pid):
                self.status.setText("%s: missing header and/or banner image." % label)
            else:
                self.status.setText("%s is not part of this profile yet." % label)
            self._show_empty()
            return
        self.raw_banner = core.load_overlay(core.profile_overlay_path(pid, "banner", orientation))
        self.current_box = core.profile_get_zone(pid, orientation, image_size=self.raw_banner.size)
        self.saved_box = self.current_box
        self.status.setText("%s: ready to edit." % label)
        self.stack.setCurrentIndex(1)
        for w in (self.btn_reset, self.btn_save):
            w.setEnabled(True)
        self.rebuild_preview(keep_view=False)

    def _show_empty(self):
        self.stack.setCurrentIndex(0)
        for w in (self.btn_reset, self.btn_save):
            w.setEnabled(False)

    def upload_overlay(self, part):
        if not self.active_profile_id:
            QMessageBox.warning(self, "No profile", "Please create or select a profile first.")
            return
        path, _ = QFileDialog.getOpenFileName(
            self, "Select the %s image for %s (PNG with transparent background)"
            % (part, ORIENTATION_LABELS[self.orientation].lower()), "", "PNG images (*.png)")
        if not path:
            return
        if not core.has_transparency(path):
            r = QMessageBox.question(
                self, "No transparency detected",
                "This image doesn't appear to have a transparent background.\nIt may cover your whole photo "
                "instead of just showing the logo/ribbon shape.\n\nUse it anyway?",
                QMessageBox.Yes | QMessageBox.No, QMessageBox.No)
            if r != QMessageBox.Yes:
                return
        try:
            core.add_orientation_to_profile(self.active_profile_id, self.orientation)
            core.set_profile_overlay(self.active_profile_id, self.orientation, part, path)
        except OSError as e:
            QMessageBox.warning(self, "Couldn't copy the image", str(e))
            return
        self.load_orientation(self.orientation)

    # =============================================================== zone
    def _box_drawn(self, box):
        if box:
            self.current_box = box
        self.rebuild_preview(keep_view=True)

    def sample_lines(self):
        lines = [ln for ln in self.sample_edit.toPlainText().strip().split("\n") if ln.strip()]
        return lines or ["Sample Text"]

    def rebuild_preview(self, keep_view=True):
        if self.raw_banner is None or self.current_box is None:
            return
        try:
            banner = core.render_banner_with_text(self.raw_banner, self.current_box, self.sample_lines())
        except Exception as e:
            self.coords.setText("Preview error: %s" % e)
            return
        backdrop = Image.new("RGBA", banner.size, (230, 230, 230, 255))
        backdrop.alpha_composite(banner)
        self.canvas.set_image(pil_to_pixmap(backdrop), keep_view=keep_view)
        self.canvas.set_box(self.current_box)
        l, t, r, b = self.current_box
        unsaved = "   · unsaved" if tuple(self.current_box) != tuple(self.saved_box or ()) else ""
        self.coords.setText("Box (real image pixels): left=%d, top=%d, right=%d, bottom=%d   (size %d × %d)%s"
                            % (l, t, r, b, r - l, b - t, unsaved))

    def reset_default(self):
        if not self.active_profile_id or self.raw_banner is None:
            return
        box = core.profile_default_zone(self.active_profile_id, self.orientation, image_size=self.raw_banner.size)
        if box:
            self.current_box = box
            self.rebuild_preview(keep_view=True)

    def save_zone(self):
        if not self.active_profile_id or not self.current_box:
            QMessageBox.warning(self, "No box drawn", "Please draw a box on the image first.")
            return False
        if not core.profile_save_zone(self.active_profile_id, self.orientation, self.current_box):
            QMessageBox.critical(self, "Error", "Could not save the text box.")
            return False
        self.saved_box = tuple(self.current_box)
        self.rebuild_preview(keep_view=True)
        self.status.setText("Saved the text box for %s in \"%s\"." % (
            ORIENTATION_LABELS[self.orientation].lower(), core.profile_name(self.active_profile_id)))
        return True

    def _dirty(self):
        return self.current_box is not None and tuple(self.current_box) != tuple(self.saved_box or ())

    def _confirm_discard(self):
        """Unsaved box? Ask to save it. Returns False if the user cancels."""
        if not self._dirty():
            return True
        r = QMessageBox.question(self, "Unsaved text box",
                                 "Save the text box you drew for %s first?" % ORIENTATION_LABELS[self.orientation],
                                 QMessageBox.Save | QMessageBox.Discard | QMessageBox.Cancel, QMessageBox.Save)
        if r == QMessageBox.Cancel:
            return False
        if r == QMessageBox.Save:
            return self.save_zone()
        return True

    def closeEvent(self, e):
        if self._confirm_discard():
            e.accept()
        else:
            e.ignore()

    def reject(self):  # Esc key
        if self._confirm_discard():
            super().reject()
