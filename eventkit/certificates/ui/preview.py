"""Preview canvas.

Scene units are PDF points, so the draggable name guide and text box outlines
read/write the same coordinates the engine uses. The page image is rendered at a higher resolution
and scaled down into the scene; the view re-renders it when the zoom changes.
"""

from PySide6.QtCore import QPointF, QRectF, Qt, QTimer, Signal
from PySide6.QtGui import QBrush, QColor, QPainter, QPainterPath, QPen, QPixmap
from PySide6.QtWidgets import (QApplication, QGraphicsItem, QGraphicsObject, QGraphicsPixmapItem,
                               QGraphicsScene, QGraphicsView)

from ..defaults import REF_H, REF_W


class NameGuide(QGraphicsObject):
    """Dashed baseline + tick marking where the name sits. Drag it; hold Shift to lock horizontally."""
    moved = Signal(float, float)

    BLUE = QColor("#1f5fff")

    def __init__(self):
        super().__init__()
        self.setFlags(QGraphicsItem.ItemIsMovable | QGraphicsItem.ItemSendsGeometryChanges)
        self.setCursor(Qt.SizeAllCursor)
        self.setZValue(10)
        self.setToolTip("Drag to position the name (hold Shift to move vertically only)")
        self._w, self._h = REF_W, REF_H
        self._silent = False
        self._pen = QPen(self.BLUE, 1, Qt.DashLine)
        self._pen.setCosmetic(True)

    def set_page(self, w, h):
        self.prepareGeometryChange()
        self._w, self._h = w, h

    def set_point(self, x, y):
        self._silent = True
        self.setPos(x, y)
        self._silent = False

    def _span(self):
        return -self.x(), self._w - self.x()

    def boundingRect(self):
        return QRectF(-self._w - 4, -64, 2 * self._w + 8, 84)

    def shape(self):
        x0, x1 = self._span()
        p = QPainterPath()
        p.addRect(QRectF(x0, -6, x1 - x0, 12))
        p.addRect(QRectF(-7, -62, 14, 80))
        return p

    def paint(self, painter, option, widget=None):
        x0, x1 = self._span()
        painter.setPen(self._pen)
        painter.drawLine(QPointF(x0, 0), QPointF(x1, 0))
        painter.drawLine(QPointF(0, -56), QPointF(0, 9))
        painter.setPen(Qt.NoPen)
        painter.setBrush(self.BLUE)
        painter.drawEllipse(QPointF(0, 0), 3.6, 3.6)

    def itemChange(self, change, value):
        if change == QGraphicsItem.ItemPositionChange and not self._silent:
            x = min(max(value.x(), 0.0), self._w)
            y = min(max(value.y(), 0.0), self._h)
            if QApplication.keyboardModifiers() & Qt.ShiftModifier:
                x = self.x()
            return QPointF(round(x * 2) / 2, round(y * 2) / 2)
        if change == QGraphicsItem.ItemPositionHasChanged and not self._silent:
            self.moved.emit(self.x(), self.y())
        return super().itemChange(change, value)


class TextBoxGuide(QGraphicsObject):
    """Outline of one extra text box. Its position is the box anchor (x, first
    baseline); drag it to move the box, click it to select it in the editor."""
    moved = Signal(int, float, float)
    pressed = Signal(int)

    COLOR = QColor("#1f5fff")

    def __init__(self, index):
        super().__init__()
        self.index = index
        self.setFlags(QGraphicsItem.ItemIsMovable | QGraphicsItem.ItemSendsGeometryChanges)
        self.setCursor(Qt.SizeAllCursor)
        self.setZValue(9)
        self.setToolTip("Text box %d: drag to move it (hold Shift to move vertically only)" % (index + 1))
        self._rect = QRectF(0, 0, 10, 10)
        self._page = QRectF(0, 0, REF_W, REF_H)
        self._selected = False
        self._silent = False

    def set_area(self, x, y, left, top, w, h, page):
        """Anchor at (x, y); the outline covers left/top/w/h (all in points)."""
        self.prepareGeometryChange()
        self._rect = QRectF(left - x, top - y, w, h)
        self._page = page
        if abs(self.x() - x) > 0.01 or abs(self.y() - y) > 0.01:
            self._silent = True
            self.setPos(x, y)
            self._silent = False
        self.update()

    def set_selected(self, on):
        if on != self._selected:
            self._selected = on
            self.setZValue(11 if on else 9)
            self.update()

    def boundingRect(self):
        return self._rect.adjusted(-4, -4, 4, 4)

    def paint(self, painter, option, widget=None):
        c = QColor(self.COLOR)
        pen = QPen(c, 1.6 if self._selected else 1, Qt.SolidLine if self._selected else Qt.DashLine)
        pen.setCosmetic(True)
        painter.setPen(pen)
        c.setAlpha(28 if self._selected else 10)
        painter.setBrush(c)
        painter.drawRect(self._rect)
        painter.setPen(Qt.NoPen)
        painter.setBrush(self.COLOR)
        painter.drawEllipse(QPointF(0, 0), 3.0, 3.0)   # anchor: alignment point on the first baseline

    def mousePressEvent(self, e):
        self.pressed.emit(self.index)
        super().mousePressEvent(e)

    def itemChange(self, change, value):
        if change == QGraphicsItem.ItemPositionChange and not self._silent:
            x = min(max(value.x(), 0.0), self._page.width())
            y = min(max(value.y(), 0.0), self._page.height())
            if QApplication.keyboardModifiers() & Qt.ShiftModifier:
                x = self.x()
            return QPointF(round(x * 2) / 2, round(y * 2) / 2)
        if change == QGraphicsItem.ItemPositionHasChanged and not self._silent:
            self.moved.emit(self.index, self.x(), self.y())
        return super().itemChange(change, value)


class PreviewView(QGraphicsView):
    guide_moved = Signal(float, float)
    box_moved = Signal(int, float, float)
    box_selected = Signal(int)
    zoom_settled = Signal(float)   # effective scale (view pixels per PDF point), after a pause

    MIN_SCALE, MAX_SCALE = 0.15, 8.0

    def __init__(self, parent=None):
        super().__init__(parent)
        self._scene = QGraphicsScene(self)
        self.setScene(self._scene)
        self.setRenderHints(QPainter.Antialiasing | QPainter.SmoothPixmapTransform)
        self.setFrameShape(QGraphicsView.NoFrame)
        self.setTransformationAnchor(QGraphicsView.AnchorUnderMouse)
        self.setResizeAnchor(QGraphicsView.AnchorViewCenter)
        self.setBackgroundBrush(QColor("#d5d8df"))
        self.setViewportUpdateMode(QGraphicsView.FullViewportUpdate)

        self._page = QRectF(0, 0, REF_W, REF_H)
        self._shadow = self._scene.addRect(self._page.translated(3, 4), QPen(Qt.NoPen), QBrush(QColor(0, 0, 0, 45)))
        self._paper = self._scene.addRect(self._page, QPen(Qt.NoPen), QBrush(Qt.white))
        self._pix = QGraphicsPixmapItem()
        self._pix.setTransformationMode(Qt.SmoothTransformation)
        self._scene.addItem(self._pix)
        self._msg = self._scene.addText("")
        self._msg.setDefaultTextColor(QColor("#555a66"))
        self._msg.setZValue(5)
        self._msg.hide()
        self.guide = NameGuide()
        self._scene.addItem(self.guide)
        self.guide.moved.connect(self.guide_moved)
        self._box_guides = []
        self._selected_box = -1
        self._guides_on = True

        self._fit_mode = True
        self._pan_from = None
        self._jumping = False
        self._settle = QTimer(self)
        self._settle.setSingleShot(True)
        self._settle.setInterval(220)
        self._settle.timeout.connect(lambda: self.zoom_settled.emit(self.scale_factor()))
        self._set_page(REF_W, REF_H)

    # ------------------------------------------------------------ content
    def _set_page(self, w, h):
        self._page = QRectF(0, 0, w, h)
        self._shadow.setRect(self._page.translated(3, 4))
        self._paper.setRect(self._page)
        self._scene.setSceneRect(self._page.adjusted(-60, -60, 60, 60))
        self.guide.set_page(w, h)
        if self._fit_mode:
            self.fit()

    def set_image(self, qimage, render_scale, page_w, page_h):
        self._pix.setPixmap(QPixmap.fromImage(qimage))
        self._pix.setScale(1.0 / render_scale)
        self._pix.show()
        self._msg.hide()
        if (page_w, page_h) != (self._page.width(), self._page.height()):
            self._set_page(page_w, page_h)

    def show_message(self, text):
        self._pix.hide()
        self._msg.setPlainText(text)
        f = self._msg.font()
        f.setPointSizeF(14)
        self._msg.setFont(f)
        br = self._msg.boundingRect()
        self._msg.setPos(self._page.center().x() - br.width() / 2, self._page.center().y() - br.height() / 2)
        self._msg.show()

    def set_background(self, color):
        self.setBackgroundBrush(QColor(color))

    def set_guide_visible(self, on):
        self._guides_on = bool(on)
        self.guide.setVisible(on)
        for g in self._box_guides:
            g.setVisible(on)

    def set_text_boxes(self, areas):
        """areas: [(x, y, left, top, w, h), ...] one per text box, in points."""
        while len(self._box_guides) > len(areas):
            g = self._box_guides.pop()
            self._scene.removeItem(g)
            g.deleteLater()
        while len(self._box_guides) < len(areas):
            g = TextBoxGuide(len(self._box_guides))
            g.moved.connect(self.box_moved)
            g.pressed.connect(self._box_pressed)
            g.setVisible(self._guides_on)
            self._scene.addItem(g)
            self._box_guides.append(g)
        for g, a in zip(self._box_guides, areas):
            g.set_area(*a, self._page)
        self.select_box(self._selected_box)

    def select_box(self, index):
        self._selected_box = index
        for g in self._box_guides:
            g.set_selected(g.index == index)

    def _box_pressed(self, index):
        self.select_box(index)
        self.box_selected.emit(index)

    def set_name_point(self, x, y):
        self.guide.set_point(x, y)

    # --------------------------------------------------------------- zoom
    def scale_factor(self):
        return self.transform().m11()

    def _update_scrollbars(self):
        pol = Qt.ScrollBarAlwaysOff if self._fit_mode else Qt.ScrollBarAsNeeded
        self.setHorizontalScrollBarPolicy(pol)
        self.setVerticalScrollBarPolicy(pol)

    def fit(self):
        self._fit_mode = True
        self._update_scrollbars()
        self.fitInView(self._page.adjusted(-18, -18, 18, 18), Qt.KeepAspectRatio)
        self._settle.start()

    def zoom_by(self, factor):
        target = min(max(self.scale_factor() * factor, self.MIN_SCALE), self.MAX_SCALE)
        factor = target / self.scale_factor()
        self._fit_mode = False
        self._update_scrollbars()
        self.scale(factor, factor)
        self._settle.start()

    def zoom_in(self):
        self.zoom_by(1.25)

    def zoom_out(self):
        self.zoom_by(0.8)

    def wheelEvent(self, e):
        self.zoom_by(1.0015 ** e.angleDelta().y())

    def resizeEvent(self, e):
        super().resizeEvent(e)
        if self._fit_mode:
            self.fit()

    # -------------------------------------------------------- mouse input
    def _jump_guide(self, e):
        sp = self.mapToScene(e.position().toPoint())
        if not self._page.contains(sp):
            return
        x = sp.x() if e.modifiers() & Qt.ShiftModifier else self.guide.x()
        self.guide.set_point(round(x * 2) / 2, round(sp.y() * 2) / 2)
        self.guide_moved.emit(self.guide.x(), self.guide.y())

    def mousePressEvent(self, e):
        if e.button() == Qt.MiddleButton:
            self._pan_from = e.position().toPoint()
            self.setCursor(Qt.ClosedHandCursor)
            e.accept()
            return
        if e.button() == Qt.LeftButton and self.guide.isVisible() \
                and not isinstance(self.itemAt(e.position().toPoint()), (NameGuide, TextBoxGuide)):
            self._jumping = True  # click on the page moves the line there (Shift: also the center)
            self._jump_guide(e)
            e.accept()
            return
        super().mousePressEvent(e)

    def mouseMoveEvent(self, e):
        if self._pan_from is not None:
            d = e.position().toPoint() - self._pan_from
            self._pan_from = e.position().toPoint()
            self.horizontalScrollBar().setValue(self.horizontalScrollBar().value() - d.x())
            self.verticalScrollBar().setValue(self.verticalScrollBar().value() - d.y())
            e.accept()
            return
        if self._jumping:
            self._jump_guide(e)
            e.accept()
            return
        super().mouseMoveEvent(e)

    def mouseReleaseEvent(self, e):
        if self._pan_from is not None and e.button() == Qt.MiddleButton:
            self._pan_from = None
            self.unsetCursor()
            e.accept()
            return
        self._jumping = False
        super().mouseReleaseEvent(e)
