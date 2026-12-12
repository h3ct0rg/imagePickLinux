"""Overlay a pantalla completa para seleccionar una región de la captura congelada."""

from __future__ import annotations

from PyQt6.QtCore import QPointF, QRect, QRectF, Qt, pyqtSignal
from PyQt6.QtGui import QCloseEvent, QColor, QGuiApplication, QImage, QKeyEvent, QMouseEvent, QPainter, QPaintEvent, QPen
from PyQt6.QtWidgets import QWidget

from imagetacker import geometry, theme

DIM_COLOR = QColor(0, 0, 0, 120)  # rgba(0,0,0,0.47)
BORDER_COLOR = QColor(theme.ACCENT_ON_DARK)
HELP_TEXT = "Arrastra para seleccionar · Esc para cancelar"
PILL_BG = QColor(theme.BG)
PILL_BG.setAlpha(230)


def size_text(w: int, h: int) -> str:
    return f"{w} × {h} px"


def _rect_tuple(r: QRect) -> geometry.Rect:
    return r.x(), r.y(), r.width(), r.height()


class SelectionOverlay(QWidget):
    """Muestra `image` (escritorio completo) sobre la pantalla y emite el recorte."""

    selected = pyqtSignal(QImage)
    cancelled = pyqtSignal()

    def __init__(self, image: QImage, screen=None) -> None:
        super().__init__(None)
        self.setWindowFlags(
            Qt.WindowType.FramelessWindowHint
            | Qt.WindowType.WindowStaysOnTopHint
        )
        self.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose)
        self.setCursor(Qt.CursorShape.CrossCursor)
        self.setMouseTracking(True)
        self._image = image
        self._screen = screen or QGuiApplication.primaryScreen()
        self._origin: QPointF | None = None
        self._current: QPointF | None = None
        self._done = False
        self._source = self._compute_source()

    # --- geometría ---------------------------------------------------------
    def _compute_source(self) -> geometry.Rect:
        size = (self._image.width(), self._image.height())
        if self._screen is None:
            return 0, 0, size[0], size[1]
        return geometry.screen_source_rect(
            _rect_tuple(self._screen.geometry()),
            _rect_tuple(self._screen.virtualGeometry()),
            size,
        )

    @property
    def source_rect(self) -> geometry.Rect:
        return self._source

    def selection_rect(self) -> QRectF:
        if self._origin is None or self._current is None:
            return QRectF()
        x, y, w, h = geometry.normalize_rect(self._origin.x(), self._origin.y(), self._current.x(), self._current.y())
        return QRectF(x, y, w, h)

    def crop_for(self, sel: QRectF) -> QImage | None:
        """Recorte en píxeles reales de la imagen para una selección lógica."""
        if not geometry.is_valid_selection(sel.width(), sel.height()):
            return None
        x, y, w, h = geometry.map_selection_to_image(
            (sel.x(), sel.y(), sel.width(), sel.height()),
            (self.width(), self.height()),
            self._source,
        )
        if w <= 0 or h <= 0:
            return None
        return self._image.copy(QRect(x, y, w, h))

    # --- ciclo de vida ---------------------------------------------------
    def start(self) -> None:
        if self._screen is not None:
            self.setGeometry(self._screen.geometry())
        self.showFullScreen()
        self.raise_()
        self.activateWindow()
        self.grabKeyboard()

    def _finish(self, image: QImage | None, close: bool = True) -> None:
        if self._done:
            return
        self._done = True
        self.releaseKeyboard()
        # emitir antes de cerrar: la ventana principal reaparece primero y la app
        # no se cierra por quedarse sin ventanas visibles
        if image is None:
            self.cancelled.emit()
        else:
            self.selected.emit(image)
        if close:
            self.close()

    def closeEvent(self, event: QCloseEvent) -> None:
        # cierre externo (Alt+F4, compositor): equivale a cancelar
        if not self._done:
            self._finish(None, close=False)
        super().closeEvent(event)

    # --- eventos ---------------------------------------------------------
    def paintEvent(self, event: QPaintEvent) -> None:
        p = QPainter(self)
        target = QRectF(self.rect())
        sx, sy, sw, sh = self._source
        p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
        p.drawImage(target, self._image, QRectF(sx, sy, sw, sh))
        sel = self.selection_rect()
        if sel.isEmpty():
            p.fillRect(target, DIM_COLOR)
        else:
            # oscurecer todo menos la selección
            p.save()
            p.setClipRegion(_outside_region(self.rect(), sel.toAlignedRect()))
            p.fillRect(target, DIM_COLOR)
            p.restore()
            pen = QPen(BORDER_COLOR, 2)
            pen.setCosmetic(True)
            p.setPen(pen)
            p.setBrush(Qt.BrushStyle.NoBrush)
            p.drawRect(sel)
            w, h = self._selection_pixels(sel)
            self._draw_size_label(p, sel, size_text(w, h))
        self._draw_help(p)
        p.end()

    # --- píldoras de texto -----------------------------------------------------
    def _pill_rect(self, p: QPainter, text: str) -> QRectF:
        fm = p.fontMetrics()
        return QRectF(0, 0, fm.horizontalAdvance(text) + 16, fm.height() + 8)

    def _draw_pill(self, p: QPainter, rect: QRectF, text: str) -> None:
        p.save()
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(PILL_BG)
        p.drawRoundedRect(rect, 4, 4)
        p.setPen(QColor(theme.WHITE))
        p.drawText(rect, Qt.AlignmentFlag.AlignCenter, text)
        p.restore()

    def _pill_font(self, p: QPainter) -> None:
        f = p.font()
        f.setPixelSize(12)
        p.setFont(f)

    def _draw_size_label(self, p: QPainter, sel: QRectF, text: str) -> None:
        self._pill_font(p)
        r = self._pill_rect(p, text)
        gap = 6
        if sel.top() - r.height() - gap >= 0:
            r.moveTo(sel.left(), sel.top() - r.height() - gap)  # encima, esquina sup-izq
        else:
            r.moveTo(sel.left(), sel.bottom() + gap)  # debajo si no cabe
            if r.bottom() > self.height():
                r.moveTo(sel.left() + gap, sel.top() + gap)  # dentro como último recurso
        r.moveLeft(max(0.0, min(r.left(), self.width() - r.width())))
        self._draw_pill(p, r, text)

    def _draw_help(self, p: QPainter) -> None:
        self._pill_font(p)
        r = self._pill_rect(p, HELP_TEXT)
        r.moveTo((self.width() - r.width()) / 2, 24)
        self._draw_pill(p, r, HELP_TEXT)

    def _selection_pixels(self, sel: QRectF) -> tuple[int, int]:
        _, _, w, h = geometry.map_selection_to_image(
            (sel.x(), sel.y(), sel.width(), sel.height()), (self.width(), self.height()), self._source
        )
        return w, h

    def mousePressEvent(self, event: QMouseEvent) -> None:
        if event.button() == Qt.MouseButton.LeftButton:
            self._origin = event.position()
            self._current = event.position()
            self.update()
        elif event.button() == Qt.MouseButton.RightButton:
            self._finish(None)

    def mouseMoveEvent(self, event: QMouseEvent) -> None:
        if self._origin is not None:
            self._current = event.position()
            self.update()

    def mouseReleaseEvent(self, event: QMouseEvent) -> None:
        if event.button() != Qt.MouseButton.LeftButton or self._origin is None:
            return
        self._current = event.position()
        sel = self.selection_rect()
        crop = self.crop_for(sel)
        if crop is None:
            # selección < 3 px: se ignora y se permite volver a arrastrar
            self._origin = self._current = None
            self.update()
            return
        self._finish(crop)

    def keyPressEvent(self, event: QKeyEvent) -> None:
        if event.key() == Qt.Key.Key_Escape:
            self._finish(None)
        else:
            super().keyPressEvent(event)


def _outside_region(full: QRect, inner: QRect):
    from PyQt6.QtGui import QRegion

    return QRegion(full).subtracted(QRegion(inner))
