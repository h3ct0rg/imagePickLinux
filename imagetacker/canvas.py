"""Lienzo que muestra la imagen escalada y permite dibujar a lápiz en coords de imagen."""

from __future__ import annotations

from PyQt6.QtCore import QPointF, QRectF, Qt, pyqtSignal
from PyQt6.QtGui import QColor, QImage, QMouseEvent, QPainter, QPaintEvent, QPen
from PyQt6.QtWidgets import QSizePolicy, QWidget

from imagetacker import geometry, theme
from imagetacker.history import UndoStack

# cada entrada es una copia completa de la imagen (4K ≈ 33 MB): acotar memoria
HISTORY_LIMIT = 30
CANVAS_MARGIN = 24  # separación mínima entre la imagen y el borde de la mesa


class ImageCanvas(QWidget):
    changed = pyqtSignal()

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._image = QImage()
        self._history: UndoStack[QImage] = UndoStack(limit=HISTORY_LIMIT)
        self._color = QColor("#e53935")
        self._width = 4
        self._last: QPointF | None = None
        self._margin = CANVAS_MARGIN
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)
        self.setMinimumSize(200, 150)
        self.setCursor(Qt.CursorShape.CrossCursor)

    # --- estado ------------------------------------------------------------
    def image(self) -> QImage:
        return QImage(self._image)

    def set_image(self, image: QImage) -> None:
        self._image = image.convertToFormat(QImage.Format.Format_ARGB32)
        self._history.clear()
        self._last = None
        self.update()
        self.changed.emit()

    def has_image(self) -> bool:
        return not self._image.isNull()

    @property
    def pen_color(self) -> QColor:
        return QColor(self._color)

    def set_pen_color(self, color: QColor) -> None:
        if color.isValid():
            self._color = QColor(color)

    @property
    def pen_width(self) -> int:
        return self._width

    def set_pen_width(self, width: int) -> None:
        self._width = max(1, int(width))

    @property
    def can_undo(self) -> bool:
        return self._history.can_undo

    def undo(self) -> bool:
        previous = self._history.undo()
        if previous is None:
            return False
        self._image = previous
        self.update()
        self.changed.emit()
        return True

    @property
    def margin(self) -> int:
        return self._margin

    def set_margin(self, margin: int) -> None:
        self._margin = max(0, int(margin))
        self.update()

    # --- geometría ---------------------------------------------------------
    def target_rect(self) -> QRectF:
        m = self._margin
        area = (max(0, self.width() - 2 * m), max(0, self.height() - 2 * m))
        x, y, w, h = geometry.fit_rect((self._image.width(), self._image.height()), area)
        return QRectF(x + m, y + m, w, h)

    def to_image(self, pos: QPointF) -> QPointF:
        t = self.target_rect()
        x, y = geometry.view_to_image(
            (pos.x(), pos.y()), (t.x(), t.y(), t.width(), t.height()), (self._image.width(), self._image.height())
        )
        return QPointF(x, y)

    # --- dibujo ------------------------------------------------------------
    def begin_stroke(self, image_pos: QPointF) -> None:
        if not self.has_image():
            return
        self._history.push(QImage(self._image))
        self._last = image_pos
        self._draw_segment(image_pos, image_pos)

    def continue_stroke(self, image_pos: QPointF) -> None:
        if self._last is None:
            return
        self._draw_segment(self._last, image_pos)
        self._last = image_pos

    def end_stroke(self) -> None:
        if self._last is not None:
            self._last = None
            self.changed.emit()

    def _draw_segment(self, a: QPointF, b: QPointF) -> None:
        p = QPainter(self._image)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        pen = QPen(self._color, self._width, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin)
        p.setPen(pen)
        if a == b:
            p.drawPoint(a)
        else:
            p.drawLine(a, b)
        p.end()
        self.update()

    # --- eventos -----------------------------------------------------------
    def paintEvent(self, event: QPaintEvent) -> None:
        p = QPainter(self)
        p.fillRect(self.rect(), QColor(theme.DESK))
        if self.has_image():
            target = self.target_rect()
            _draw_shadow(p, target)
            p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
            p.drawImage(target, self._image)
            p.setRenderHint(QPainter.RenderHint.Antialiasing, False)
            p.setPen(QPen(QColor(theme.BORDER), 1))
            p.setBrush(Qt.BrushStyle.NoBrush)
            p.drawRect(target.adjusted(-1, -1, 0, 0))
        p.end()

    def mousePressEvent(self, event: QMouseEvent) -> None:
        if event.button() == Qt.MouseButton.LeftButton:
            self.begin_stroke(self.to_image(event.position()))

    def mouseMoveEvent(self, event: QMouseEvent) -> None:
        if event.buttons() & Qt.MouseButton.LeftButton:
            self.continue_stroke(self.to_image(event.position()))

    def mouseReleaseEvent(self, event: QMouseEvent) -> None:
        if event.button() == Qt.MouseButton.LeftButton:
            self.end_stroke()


def _draw_shadow(p: QPainter, target: QRectF, blur: int = 16, offset_y: float = 4, alpha: float = 0.5) -> None:
    """Sombra suave (≈ offset 0,4 · blur 16 · rgba(0,0,0,0.5)) con capas concéntricas."""
    p.save()
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    p.setPen(Qt.PenStyle.NoPen)
    base = target.translated(0, offset_y)
    steps = blur // 2
    for i in range(steps, 0, -1):
        spread = i * blur / steps / 2
        a = int(255 * alpha * (1 - i / (steps + 1)) / steps * 2)
        p.setBrush(QColor(0, 0, 0, max(0, min(255, a))))
        p.drawRoundedRect(base.adjusted(-spread, -spread, spread, spread), spread, spread)
    p.restore()
