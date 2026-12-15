"""Profile editor: create/delete profiles, upload header + banner artwork, and
draw the boxes where the captions go (event title, date, ...). Ported from
TextZoneEditor.pyw, which had a single event-title box.

Zoom: [-]/[+], Fit, 1:1, or Ctrl + mouse wheel (centered on the cursor).
Plain wheel scrolls up/down; Shift + wheel scrolls left/right.
"""

from PIL import Image
from PySide6.QtCore import QRectF, Qt, QTimer
from PySide6.QtGui import QBrush, QColor, QFont, QImage, QPainter, QPen, QPixmap, QTransform
from PySide6.QtWidgets import (QCheckBox, QComboBox, QDialog, QDialogButtonBox, QFileDialog, QGraphicsRectItem,
                               QGraphicsScene, QGraphicsSimpleTextItem, QGraphicsView, QHBoxLayout, QInputDialog,
                               QLabel, QLineEdit, QListWidget, QMessageBox, QPlainTextEdit, QPushButton,
                               QStackedWidget, QVBoxLayout, QWidget)

from ...ui.widgets import muted_label, section_label
from .. import core

ORIENTATION_LABELS = {"landscape": "Landscape banner", "portrait": "Portrait banner"}
SAMPLE_TEXT_DEFAULT = "Sample Event Title\nSecond Line"
ALIGN_LABELS = {"center": "Center", "left": "Left", "right": "Right"}
SELECTED = QColor("#ff3b30")
OTHER = QColor("#5a6270")
MIN_SCALE, MAX_SCALE, ZOOM_STEP = 0.05, 3.0, 1.25


def pil_to_pixmap(img):
    img = img.convert("RGBA")
    qimg = QImage(img.tobytes("raw", "RGBA"), img.width, img.height, 4 * img.width, QImage.Format_RGBA8888)
    return QPixmap.fromImage(qimg.copy())


class ZoneCanvas(QGraphicsView):
    """Shows the banner (with sample text) and the caption boxes. Dragging draws
    the selected caption's box; a click on a box selects that caption.
    Scene coordinates are the banner's real pixels."""

    def __init__(self, on_box_drawn, on_zoom, on_click=None):
        super().__init__()
        self._on_box_drawn = on_box_drawn
        self._on_zoom = on_zoom
        self._on_click = on_click or (lambda x, y: None)
        self.setScene(QGraphicsScene(self))
        self.setRenderHints(QPainter.Antialiasing | QPainter.SmoothPixmapTransform)
        self.setTransformationAnchor(QGraphicsView.AnchorUnderMouse)
        self.setDragMode(QGraphicsView.NoDrag)
        self.viewport().setCursor(Qt.CrossCursor)
        self._pix = self.scene().addPixmap(QPixmap())
        self._items = []            # (rect item, label item) per shown box
        self._rect = self._new_rect(SELECTED, True)   # live rectangle while drawing
        self._rect.hide()
        self._drag_start = None
        self._img_size = (0, 0)

    def _new_rect(self, color, selected):
        pen = QPen(color, 2 if selected else 1.5, Qt.DashLine if selected else Qt.DotLine)
        pen.setCosmetic(True)
        item = QGraphicsRectItem()
        item.setPen(pen)
        fill = QColor(color)
        fill.setAlpha(34 if selected else 14)
        item.setBrush(QBrush(fill))
        item.setZValue(2 if selected else 1)
        self.scene().addItem(item)
        return item

    def set_image(self, pixmap, keep_view=False):
        self._pix.setPixmap(pixmap)
        self._img_size = (pixmap.width(), pixmap.height())
        self.scene().setSceneRect(QRectF(0, 0, pixmap.width(), pixmap.height()))
        if not keep_view:
            self.fit()

    def set_boxes(self, boxes):
        """boxes: [(box, label, selected), ...]; box = (l, t, r, b) in image pixels."""
        for rect, label in self._items:
            self.scene().removeItem(rect)
            self.scene().removeItem(label)
        self._items = []
        for box, text, selected in boxes:
            l, t, r, b = box
            color = SELECTED if selected else OTHER
            rect = self._new_rect(color, selected)
            rect.setRect(QRectF(l, t, r - l, b - t))
            label = QGraphicsSimpleTextItem(text)
            f = QFont()
            f.setPointSize(10)
            f.setBold(selected)
            label.setFont(f)
            label.setBrush(color)
            label.setFlag(QGraphicsSimpleTextItem.ItemIgnoresTransformations)  # same size at any zoom
            label.setPos(l, t)
            label.setTransform(QTransform.fromTranslate(1, -16))   # just above the box, in screen pixels
            label.setZValue(3)
            self.scene().addItem(label)
            self._items.append((rect, label))

    def set_box(self, box):   # single-box API, kept for callers/tests
        self.set_boxes([(box, "", True)] if box else [])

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
        else:
            super().mousePressEvent(e)

    def mouseMoveEvent(self, e):
        if self._drag_start:
            (sx, sy), (x, y) = self._drag_start, self._scene_point(e)
            self._rect.setRect(QRectF(min(sx, x), min(sy, y), abs(x - sx), abs(y - sy)))
            self._rect.show()
        else:
            super().mouseMoveEvent(e)

    def mouseReleaseEvent(self, e):
        if self._drag_start and e.button() == Qt.LeftButton:
            (sx, sy), (x, y) = self._drag_start, self._scene_point(e)
            self._drag_start = None
            self._rect.hide()
            left, right = sorted((sx, x))
            top, bottom = sorted((sy, y))
            # a click / tiny drag selects the box under it (measured on screen, so zoom doesn't matter)
            if (right - left) * self.scale_factor() < 4 or (bottom - top) * self.scale_factor() < 4:
                self._on_click(x, y)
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
        self.captions = []          # [{"id", "label", "align"}] of the active profile
        self.caption_id = None      # the caption being edited
        self.boxes = {}             # {caption_id: box} as drawn (this orientation)
        self.saved_boxes = {}       # what's on disk, to spot unsaved changes
        self.samples = {}           # {caption_id: sample text} - preview only, not saved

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
        body = QHBoxLayout()
        body.addWidget(self.stack, 1)
        body.addWidget(self._build_captions_panel())
        lay.addLayout(body, 1)

        row = QHBoxLayout()
        row.addWidget(muted_label("Saved boxes are used by Photo Watermark right away."), 1)
        self.btn_reset = QPushButton("Reset box")
        self.btn_reset.setToolTip("Event title: back to the default spot. Other captions: remove the box.")
        self.btn_reset.clicked.connect(self.reset_default)
        self.btn_save = QPushButton("Save boxes")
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
        self.draw_hint = QLabel()
        lay.addWidget(self.draw_hint)
        self.canvas = ZoneCanvas(self._box_drawn, lambda s: self.zoom_label.setText("%d%%" % round(s * 100)),
                                 self._canvas_clicked)
        self.canvas.setBackgroundBrush(QColor("#dddddd"))
        lay.addWidget(self.canvas, 1)
        self.coords = muted_label("No box drawn yet.")
        lay.addWidget(self.coords)
        return w

    def _build_captions_panel(self):
        w = QWidget()
        w.setFixedWidth(270)
        lay = QVBoxLayout(w)
        lay.setContentsMargins(8, 6, 0, 0)
        lay.addWidget(section_label("Captions"))
        lay.addWidget(muted_label("Each caption is its own text field on the Photo Watermark screen, "
                                  "with its own box on the banner (e.g. title on the left, date on the right)."))
        self.caption_list = QListWidget()
        self.caption_list.setFixedHeight(150)
        self.caption_list.currentRowChanged.connect(self._caption_row_changed)
        lay.addWidget(self.caption_list)
        row = QHBoxLayout()
        self.btn_cap_add = QPushButton("Add…")
        self.btn_cap_add.clicked.connect(self.add_caption)
        self.btn_cap_rename = QPushButton("Rename…")
        self.btn_cap_rename.clicked.connect(self.rename_caption)
        self.btn_cap_delete = QPushButton("Delete")
        self.btn_cap_delete.clicked.connect(self.delete_caption)
        for b in (self.btn_cap_add, self.btn_cap_rename, self.btn_cap_delete):
            row.addWidget(b)
        lay.addLayout(row)
        row = QHBoxLayout()
        self.btn_cap_up = QPushButton("Move up")
        self.btn_cap_up.clicked.connect(lambda: self.move_caption(-1))
        self.btn_cap_down = QPushButton("Move down")
        self.btn_cap_down.clicked.connect(lambda: self.move_caption(1))
        row.addWidget(self.btn_cap_up)
        row.addWidget(self.btn_cap_down)
        lay.addLayout(row)
        lay.addSpacing(6)
        row = QHBoxLayout()
        row.addWidget(QLabel("Text alignment"))
        self.align_combo = QComboBox()
        for key, label in ALIGN_LABELS.items():
            self.align_combo.addItem(label, key)
        self.align_combo.activated.connect(self._align_picked)
        row.addWidget(self.align_combo, 1)
        lay.addLayout(row)
        lay.addWidget(muted_label("Text shrinks to fit its box and sits on the left, center or right of it."))
        lay.addSpacing(6)
        lay.addWidget(section_label("Sample text (preview only)"))
        self.sample_edit = QPlainTextEdit(SAMPLE_TEXT_DEFAULT)
        self.sample_edit.setFixedHeight(70)
        self.sample_edit.textChanged.connect(self._sample_changed)
        lay.addWidget(self.sample_edit)
        lay.addStretch(1)
        self.captions_panel = w
        return w

    # ============================================================= captions
    def _caption(self, cid=None):
        cid = cid or self.caption_id
        return next((c for c in self.captions if c["id"] == cid), None)

    def load_captions(self, select_id=None):
        """Re-read the active profile's captions and refresh the panel."""
        pid = self.active_profile_id
        self.captions = core.profile_captions(pid) if pid else []
        ids = [c["id"] for c in self.captions]
        if select_id not in ids:
            select_id = self.caption_id if self.caption_id in ids else (ids[0] if ids else None)
        self.caption_list.blockSignals(True)
        self.caption_list.clear()
        for c in self.captions:
            self.caption_list.addItem("%s   (%s)" % (c["label"], ALIGN_LABELS[c["align"]].lower()))
        self.caption_list.blockSignals(False)
        self.captions_panel.setEnabled(bool(pid))
        self._select_caption(select_id)

    def _select_caption(self, cid):
        self.caption_id = cid
        ids = [c["id"] for c in self.captions]
        row = ids.index(cid) if cid in ids else -1
        if self.caption_list.currentRow() != row:
            self.caption_list.blockSignals(True)
            self.caption_list.setCurrentRow(row)
            self.caption_list.blockSignals(False)
        cap = self._caption()
        for b in (self.btn_cap_rename, self.align_combo, self.sample_edit):
            b.setEnabled(cap is not None)
        self.btn_cap_delete.setEnabled(cap is not None and len(self.captions) > 1)
        self.btn_cap_up.setEnabled(row > 0)
        self.btn_cap_down.setEnabled(0 <= row < len(self.captions) - 1)
        if cap:
            self.align_combo.setCurrentIndex(self.align_combo.findData(cap["align"]))
            self.sample_edit.blockSignals(True)
            self.sample_edit.setPlainText(self._sample(cid))
            self.sample_edit.blockSignals(False)
            self.draw_hint.setText("<b>Click and drag on the image to draw the box for \u201c%s\u201d.</b> "
                                   "Click a box to edit that caption instead." % cap["label"])
        self.rebuild_preview(keep_view=True)

    def _caption_row_changed(self, row):
        if 0 <= row < len(self.captions):
            self._select_caption(self.captions[row]["id"])

    def _canvas_clicked(self, x, y):
        hits = [cid for cid, (l, t, r, b) in self.boxes.items() if l <= x <= r and t <= y <= b]
        if hits:
            # the smallest box under the click wins, so nested/overlapping boxes stay reachable
            cid = min(hits, key=lambda c: (self.boxes[c][2] - self.boxes[c][0]) * (self.boxes[c][3] - self.boxes[c][1]))
            self._select_caption(cid)

    def _sample(self, cid):
        if cid in self.samples:
            return self.samples[cid]
        if cid == core.TITLE_ID:
            return SAMPLE_TEXT_DEFAULT
        cap = self._caption(cid)
        return cap["label"] if cap else "Sample"

    def _sample_changed(self):
        if self.caption_id:
            self.samples[self.caption_id] = self.sample_edit.toPlainText()
            self._render_timer.start()

    def _align_picked(self, _index):
        if not self.caption_id:
            return
        core.set_caption_align(self.active_profile_id, self.caption_id, self.align_combo.currentData())
        self.load_captions(self.caption_id)

    def add_caption(self):
        label, ok = QInputDialog.getText(self, "Add caption",
                                         "Name of the new caption (e.g. Date, Venue, Photographer):")
        if not ok or not label.strip():
            return
        align = "right" if self.captions and len(self.captions) == 1 else "center"
        cid = core.add_caption(self.active_profile_id, label.strip(), align)
        self.load_captions(cid)
        self.status.setText("Added \u201c%s\u201d. Draw its box on the banner, then click Save boxes." % label.strip())

    def rename_caption(self):
        cap = self._caption()
        if not cap:
            return
        label, ok = QInputDialog.getText(self, "Rename caption", "New name:", text=cap["label"])
        if ok and label.strip():
            core.rename_caption(self.active_profile_id, cap["id"], label.strip())
            self.load_captions(cap["id"])

    def delete_caption(self):
        cap = self._caption()
        if not cap or len(self.captions) < 2:
            return
        r = QMessageBox.question(self, "Delete caption",
                                 "Delete the caption \u201c%s\u201d and its boxes (landscape and portrait)?"
                                 % cap["label"], QMessageBox.Yes | QMessageBox.No, QMessageBox.No)
        if r != QMessageBox.Yes:
            return
        core.delete_caption(self.active_profile_id, cap["id"])
        self.boxes.pop(cap["id"], None)
        self.saved_boxes.pop(cap["id"], None)
        self.samples.pop(cap["id"], None)
        self.caption_id = None
        self.load_captions()

    def move_caption(self, d):
        ids = [c["id"] for c in self.captions]
        if self.caption_id not in ids:
            return
        i = ids.index(self.caption_id)
        j = i + d
        if not 0 <= j < len(ids):
            return
        caps = list(self.captions)
        caps[i], caps[j] = caps[j], caps[i]
        core.reorder_captions(self.active_profile_id, [c["id"] for c in caps])
        self.load_captions(self.caption_id)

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
            self.load_captions()
            return
        idx = self.profile_combo.findData(select_id or core.get_last_used_profile_id())
        self.profile_combo.setCurrentIndex(max(idx, 0))
        self.active_profile_id = self.profile_combo.currentData()
        core.set_last_used_profile(self.active_profile_id)
        self.caption_id = None
        self.samples = {}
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
        self.caption_id = None
        self.samples = {}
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
        self.boxes, self.saved_boxes = {}, {}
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
        self.boxes, self.saved_boxes = {}, {}
        pid = self.active_profile_id
        self.load_captions()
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
        for cap in self.captions:
            box = core.profile_get_zone(pid, orientation, image_size=self.raw_banner.size, caption_id=cap["id"])
            if box:
                self.boxes[cap["id"]] = tuple(box)
        self.saved_boxes = dict(self.boxes)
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

    # ================================================================ boxes
    def _box_drawn(self, box):
        if box and self.caption_id:
            self.boxes[self.caption_id] = tuple(box)
        self.rebuild_preview(keep_view=True)

    def sample_lines(self, cid=None):
        cid = cid or self.caption_id
        lines = [ln for ln in self._sample(cid).strip().split("\n") if ln.strip()]
        return lines or ["Sample Text"]

    def rebuild_preview(self, keep_view=True):
        if self.raw_banner is None:
            return
        placements = []
        for cap in self.captions:
            box = self.boxes.get(cap["id"])
            if box:
                placements.append((box, self.sample_lines(cap["id"]), cap["align"]))
        try:
            banner = core.render_captions(self.raw_banner, placements)
        except Exception as e:
            self.coords.setText("Preview error: %s" % e)
            return
        backdrop = Image.new("RGBA", banner.size, (230, 230, 230, 255))
        backdrop.alpha_composite(banner)
        self.canvas.set_image(pil_to_pixmap(backdrop), keep_view=keep_view)
        self.canvas.set_boxes([(self.boxes[c["id"]], c["label"], c["id"] == self.caption_id)
                               for c in self.captions if c["id"] in self.boxes])
        unsaved = "   · unsaved changes" if self._dirty() else ""
        box = self.boxes.get(self.caption_id)
        cap = self._caption()
        if box and cap:
            l, t, r, b = box
            self.coords.setText("\u201c%s\u201d box (real image pixels): left=%d, top=%d, right=%d, bottom=%d   "
                                "(size %d × %d)%s" % (cap["label"], l, t, r, b, r - l, b - t, unsaved))
        elif cap:
            self.coords.setText("\u201c%s\u201d has no box in this orientation yet, so it won't appear on "
                                "%s photos. Draw one on the image.%s"
                                % (cap["label"], self.orientation, unsaved))

    def reset_default(self):
        if not self.active_profile_id or self.raw_banner is None or not self.caption_id:
            return
        if self.caption_id == core.TITLE_ID:
            box = core.profile_default_zone(self.active_profile_id, self.orientation,
                                            image_size=self.raw_banner.size)
            if box:
                self.boxes[self.caption_id] = tuple(box)
        else:
            self.boxes.pop(self.caption_id, None)
        self.rebuild_preview(keep_view=True)

    def save_zone(self):
        if not self.active_profile_id or self.raw_banner is None:
            return False
        if not self.boxes:
            QMessageBox.warning(self, "No box drawn", "Please draw at least one box on the image first.")
            return False
        if not core.profile_save_zones(self.active_profile_id, self.orientation, self.boxes):
            QMessageBox.critical(self, "Error", "Could not save the boxes.")
            return False
        self.saved_boxes = dict(self.boxes)
        self.rebuild_preview(keep_view=True)
        self.status.setText("Saved the caption boxes for %s in \"%s\"." % (
            ORIENTATION_LABELS[self.orientation].lower(), core.profile_name(self.active_profile_id)))
        return True

    def _dirty(self):
        return self.raw_banner is not None and self.boxes != self.saved_boxes

    def _confirm_discard(self):
        """Unsaved boxes? Ask to save them. Returns False if the user cancels."""
        if not self._dirty():
            return True
        r = QMessageBox.question(self, "Unsaved caption boxes",
                                 "Save the caption boxes you drew for %s first?" % ORIENTATION_LABELS[self.orientation],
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
