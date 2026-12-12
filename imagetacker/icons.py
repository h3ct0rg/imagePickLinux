"""Iconos vectoriales dibujados con QPainter (sin archivos ni dependencias)."""

from __future__ import annotations

from collections.abc import Callable

from PyQt6.QtCore import QPointF, QRectF, Qt
from PyQt6.QtGui import QColor, QIcon, QPainter, QPainterPath, QPen, QPixmap

from imagetacker import theme

ICON_SIZE = 20
_SCALE = 2  # nitidez en HiDPI


def _render(draw: Callable[[QPainter], None], size: int = ICON_SIZE, color: str = theme.TEXT) -> QPixmap:
    pm = QPixmap(size * _SCALE, size * _SCALE)
    pm.setDevicePixelRatio(_SCALE)
    pm.fill(Qt.GlobalColor.transparent)
    p = QPainter(pm)
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    p.scale(size / ICON_SIZE, size / ICON_SIZE)
    pen = QPen(QColor(color), 1.75, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin)
    p.setPen(pen)
    p.setBrush(Qt.BrushStyle.NoBrush)
    draw(p)
    p.end()
    return pm


def _icon(draw: Callable[[QPainter], None], color: str = theme.TEXT) -> QIcon:
    icon = QIcon(_render(draw, color=color))
    icon.addPixmap(_render(draw, color=theme.DISABLED), QIcon.Mode.Disabled)
    return icon


# --- dibujos (caja 20×20) -----------------------------------------------------

def _pencil(p: QPainter) -> None:
    path = QPainterPath(QPointF(4, 16))
    path.lineTo(5, 12.5)
    path.lineTo(13.5, 4)
    path.lineTo(16, 6.5)
    path.lineTo(7.5, 15)
    path.closeSubpath()
    p.drawPath(path)
    p.drawLine(QPointF(11.5, 6), QPointF(14, 8.5))


def _palette(p: QPainter) -> None:
    path = QPainterPath()
    path.moveTo(10, 3)
    path.cubicTo(5, 3, 3, 6.5, 3, 10)
    path.cubicTo(3, 14, 6, 17, 10, 17)
    path.cubicTo(11.5, 17, 11.5, 15.5, 11, 14.5)
    path.cubicTo(10.5, 13, 11.5, 12, 13, 12)
    path.lineTo(15, 12)
    path.cubicTo(16.5, 12, 17, 11, 17, 9.5)
    path.cubicTo(17, 5.5, 14, 3, 10, 3)
    p.drawPath(path)
    p.setBrush(p.pen().color())
    for x, y in ((7, 8), (10, 6), (13.5, 7.5), (7, 12)):
        p.drawEllipse(QPointF(x, y), 0.6, 0.6)


def _thickness(p: QPainter) -> None:
    for y, w in ((5, 1.0), (10, 2.0), (15, 3.2)):
        pen = QPen(p.pen())
        pen.setWidthF(w)
        p.setPen(pen)
        p.drawLine(QPointF(4, y), QPointF(16, y))


def _undo(p: QPainter) -> None:
    path = QPainterPath(QPointF(5, 8))
    path.lineTo(12, 8)
    path.cubicTo(15, 8, 16.5, 10, 16.5, 12)
    path.cubicTo(16.5, 14, 15, 16, 12, 16)
    path.lineTo(8, 16)
    p.drawPath(path)
    p.drawPolyline([QPointF(8, 5), QPointF(5, 8), QPointF(8, 11)])


def _copy(p: QPainter) -> None:
    p.drawRoundedRect(QRectF(7.5, 7, 9, 10.5), 1.5, 1.5)
    p.drawPolyline([QPointF(12.5, 4.5), QPointF(12.5, 3.5), QPointF(4.5, 3.5), QPointF(4.5, 13.5), QPointF(5.5, 13.5)])


def _paste(p: QPainter) -> None:
    p.drawRoundedRect(QRectF(4, 4.5, 12, 13), 1.5, 1.5)
    p.drawRoundedRect(QRectF(7.5, 2.75, 5, 3.5), 1, 1)
    p.drawLine(QPointF(7, 10), QPointF(13, 10))
    p.drawLine(QPointF(7, 13.5), QPointF(11.5, 13.5))


def _corners(p: QPainter, inset: float = 3, arm: float = 4) -> None:
    a, b = inset, ICON_SIZE - inset
    for (x, y, dx, dy) in ((a, a, 1, 1), (b, a, -1, 1), (a, b, 1, -1), (b, b, -1, -1)):
        p.drawPolyline([QPointF(x + dx * arm, y), QPointF(x, y), QPointF(x, y + dy * arm)])


def _capture(p: QPainter) -> None:
    _corners(p)
    p.drawLine(QPointF(10, 7), QPointF(10, 13))
    p.drawLine(QPointF(7, 10), QPointF(13, 10))


# --- API ----------------------------------------------------------------------

def pencil() -> QIcon:
    return _icon(_pencil)


def palette() -> QIcon:
    return _icon(_palette)


def thickness() -> QIcon:
    return _icon(_thickness)


def undo() -> QIcon:
    return _icon(_undo)


def copy() -> QIcon:
    return _icon(_copy)


def paste() -> QIcon:
    return _icon(_paste)


def capture(color: str = theme.TEXT) -> QIcon:
    return _icon(_capture, color=color)


def app_pixmap(size: int = 48) -> QPixmap:
    """Icono de la app: marco con esquinas de selección y cruz en acento."""

    def draw(p: QPainter) -> None:
        p.setPen(QPen(QColor(theme.ACCENT_ON_DARK), 1.75, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
        _corners(p, inset=2.5, arm=5)
        p.setPen(QPen(QColor(theme.TEXT), 1.5, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
        p.drawLine(QPointF(10, 6.5), QPointF(10, 13.5))
        p.drawLine(QPointF(6.5, 10), QPointF(13.5, 10))

    return _render(draw, size=size)


def app_icon() -> QIcon:
    icon = QIcon()
    for s in (16, 24, 32, 48, 64, 128):
        icon.addPixmap(app_pixmap(s))
    return icon


SWATCH_DIAMETER = 20
SWATCH_BOX = 28  # círculo 20 + separación 2 + anillo 2 por lado


def swatch_pixmap(color: QColor, selected: bool) -> QPixmap:
    box = SWATCH_BOX
    pm = QPixmap(box * _SCALE, box * _SCALE)
    pm.setDevicePixelRatio(_SCALE)
    pm.fill(Qt.GlobalColor.transparent)
    p = QPainter(pm)
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    c = box / 2
    r = SWATCH_DIAMETER / 2
    p.setBrush(QColor(color))
    if QColor(color).lightness() > 235 or QColor(color).lightness() < 20:
        p.setPen(QPen(QColor(theme.TEXT_MUTED), 1))  # contorno para blanco/negro
    else:
        p.setPen(Qt.PenStyle.NoPen)
    p.drawEllipse(QPointF(c, c), r - 0.5, r - 0.5)
    if selected:
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.setPen(QPen(QColor(theme.ACCENT_ON_DARK), 2))
        p.drawEllipse(QPointF(c, c), r + 3, r + 3)  # 2px de hueco + anillo 2px
    p.end()
    return pm


def swatch(color: QColor) -> QIcon:
    """Icono de swatch: estado On (checked) con anillo de selección."""
    icon = QIcon()
    icon.addPixmap(swatch_pixmap(color, False), QIcon.Mode.Normal, QIcon.State.Off)
    icon.addPixmap(swatch_pixmap(color, True), QIcon.Mode.Normal, QIcon.State.On)
    return icon
