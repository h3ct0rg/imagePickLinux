"""Tema oscuro propio (independiente del tema del sistema): tokens, paleta y QSS."""

from __future__ import annotations

import atexit
import logging
import os

from PyQt6.QtCore import QDir, QPointF, QTemporaryDir, Qt
from PyQt6.QtGui import QColor, QPainter, QPalette, QPixmap, QPolygonF
from PyQt6.QtWidgets import QApplication

BG = "#1B1E24"
SURFACE = "#23272F"
SURFACE_HOVER = "#2A2F38"
DESK = "#13151A"
BORDER = "#3A404B"
FRAME = "#5B9BFF"
ACCENT = "#2563EB"
ACCENT_HOVER = "#3B76F0"
ACCENT_PRESSED = "#1D4FD0"
ACCENT_ON_DARK = "#5B9BFF"
TEXT = "#E6E9EF"
TEXT_MUTED = "#9AA3B2"
DISABLED = "#5C6370"
WHITE = "#FFFFFF"

FRAME_WIDTH = 2  # 1px acento + 1px borde interior


def _linear(c: float) -> float:
    c /= 255
    return c / 12.92 if c <= 0.03928 else ((c + 0.055) / 1.055) ** 2.4


def luminance(hexcolor: str) -> float:
    q = QColor(hexcolor)
    return 0.2126 * _linear(q.red()) + 0.7152 * _linear(q.green()) + 0.0722 * _linear(q.blue())


def contrast_ratio(fg: str, bg: str) -> float:
    """Contraste WCAG 2.x entre dos colores."""
    a, b = sorted((luminance(fg), luminance(bg)), reverse=True)
    return (a + 0.05) / (b + 0.05)


STYLESHEET = f"""
QMainWindow, QWidget#startPage {{ background: {BG}; color: {TEXT}; }}
QWidget {{ color: {TEXT}; font-size: 13px; }}
QToolTip {{ background: {SURFACE}; color: {TEXT}; border: 1px solid {BORDER}; padding: 4px 6px; }}

QLabel#appTitle {{ font-size: 18px; font-weight: 600; color: {TEXT}; }}
QLabel#hint, QLabel#sizeLabel {{ font-size: 12px; color: {TEXT_MUTED}; }}

QPushButton#captureButton {{
    background: {ACCENT}; color: {WHITE}; font-size: 15px; font-weight: 600;
    border: 2px solid {ACCENT}; border-radius: 8px; padding: 0 16px;
}}
QPushButton#captureButton:hover {{ background: {ACCENT_HOVER}; border-color: {ACCENT_HOVER}; }}
QPushButton#captureButton:pressed {{ background: {ACCENT_PRESSED}; border-color: {ACCENT_PRESSED}; }}
QPushButton#captureButton:focus {{ border: 2px solid {ACCENT_ON_DARK}; }}

QToolBar {{
    background: {SURFACE}; border: none; border-bottom: 1px solid {BORDER};
    padding: 6px; spacing: 4px; min-height: 32px;
}}
QToolBar::separator {{ background: {BORDER}; width: 1px; margin: 4px 8px; }}
QToolButton {{
    background: transparent; border: 1px solid transparent; border-radius: 6px;
    min-width: 32px; min-height: 32px; padding: 0px; color: {TEXT};
}}
QToolButton:hover {{ background: {SURFACE_HOVER}; }}
QToolButton:checked {{ background: {SURFACE_HOVER}; border: 1px solid {FRAME}; }}
QToolButton:focus {{ border: 2px solid {ACCENT_ON_DARK}; }}
QToolButton:disabled {{ color: {DISABLED}; }}
QToolButton#swatch, QToolButton#swatch:checked, QToolButton#swatch:hover {{
    background: transparent; border: 1px solid transparent; min-width: 28px; min-height: 28px;
}}
QToolButton#swatch:focus {{ border: 2px solid {ACCENT_ON_DARK}; }}
QToolButton#primaryAction {{
    background: {ACCENT}; color: {WHITE}; font-weight: 600; padding: 0 10px; border: 1px solid {ACCENT};
}}
QToolButton#primaryAction:hover {{ background: {ACCENT_HOVER}; }}
QToolButton#primaryAction:pressed {{ background: {ACCENT_PRESSED}; }}
QToolButton#primaryAction:focus {{ border: 2px solid {ACCENT_ON_DARK}; }}
QToolButton#primaryAction:disabled {{ background: {SURFACE_HOVER}; color: {DISABLED}; }}

QSpinBox {{
    background: {BG}; color: {TEXT}; border: 1px solid {BORDER}; border-radius: 6px;
    padding: 4px 6px; min-width: 44px; min-height: 22px;
}}
QSpinBox:focus {{ border: 2px solid {ACCENT_ON_DARK}; }}
QSpinBox::up-button, QSpinBox::down-button {{
    subcontrol-origin: border; width: 16px; border: none; background: transparent;
}}
QSpinBox::up-button {{ subcontrol-position: top right; }}
QSpinBox::down-button {{ subcontrol-position: bottom right; }}
QSpinBox::up-button:hover, QSpinBox::down-button:hover {{ background: {SURFACE_HOVER}; }}

QStatusBar {{ background: {SURFACE}; color: {TEXT}; border-top: 1px solid {BORDER}; min-height: 26px; }}
QStatusBar::item {{ border: none; }}
QMessageBox, QColorDialog {{ background: {BG}; }}
"""


ARROW_W, ARROW_H = 8, 5


_log = logging.getLogger(__name__)

# Directorio temporal propio del proceso: se borra al salir (destructor de
# QTemporaryDir) y se mantiene referenciado aquí mientras la app vive.
_arrow_tmpdir: QTemporaryDir | None = None
_arrow_cache: dict[str, str] | None = None


def _make_temp_dir() -> QTemporaryDir:
    return QTemporaryDir(os.path.join(QDir.tempPath(), "imagetacker-XXXXXX"))


def _write_arrow(path: str, up: bool, color: str) -> None:
    scale = 2
    w, h = ARROW_W * scale, ARROW_H * scale
    pm = QPixmap(w, h)
    pm.fill(Qt.GlobalColor.transparent)
    p = QPainter(pm)
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    p.setPen(Qt.PenStyle.NoPen)
    p.setBrush(QColor(color))
    if up:
        pts = [QPointF(0, h), QPointF(w / 2, 0), QPointF(w, h)]
    else:
        pts = [QPointF(0, 0), QPointF(w / 2, h), QPointF(w, 0)]
    p.drawPolygon(QPolygonF(pts))
    p.end()
    if not pm.save(path, "PNG"):
        raise OSError(f"no se pudo escribir {path}")


def arrow_files() -> dict[str, str] | None:
    """PNG de flechas arriba/abajo del QSpinBox (QSS no dibuja triángulos con bordes).

    Se pintan con QPainter en un QTemporaryDir del proceso, regenerados en cada
    arranque. Si no se pueden crear devuelve None (Fusion dibuja las flechas).
    """
    global _arrow_tmpdir, _arrow_cache
    if _arrow_cache is not None:
        return dict(_arrow_cache)
    try:
        tmp = _make_temp_dir()
        if not tmp.isValid():
            raise OSError(f"directorio temporal no válido: {tmp.errorString()}")
        files = {}
        for name, up, color in (
            ("up", True, TEXT),
            ("down", False, TEXT),
            ("up-disabled", True, DISABLED),
            ("down-disabled", False, DISABLED),
        ):
            path = tmp.filePath(f"spin-{name}.png")
            _write_arrow(path, up, color)
            files[name] = path
    except OSError as exc:
        _log.warning("Flechas del selector de grosor no disponibles, se usan las de Fusion: %s", exc)
        return None
    _arrow_tmpdir, _arrow_cache = tmp, files
    # PyQt no garantiza el destructor de objetos globales al salir: borrar explícitamente
    atexit.register(tmp.remove)
    return dict(files)


def stylesheet() -> str:
    """QSS completo: STYLESHEET + flechas del QSpinBox si se pudieron generar."""
    files = arrow_files()
    if files is None:
        return STYLESHEET
    f = {k: v.replace(os.sep, "/") for k, v in files.items()}
    rule = "width: %dpx; height: %dpx;" % (ARROW_W, ARROW_H)
    return STYLESHEET + f"""
QSpinBox::up-arrow {{ image: url("{f['up']}"); {rule} }}
QSpinBox::down-arrow {{ image: url("{f['down']}"); {rule} }}
QSpinBox::up-arrow:disabled, QSpinBox::up-arrow:off {{ image: url("{f['up-disabled']}"); }}
QSpinBox::down-arrow:disabled, QSpinBox::down-arrow:off {{ image: url("{f['down-disabled']}"); }}
"""


def palette() -> QPalette:
    p = QPalette()
    roles = {
        QPalette.ColorRole.Window: BG,
        QPalette.ColorRole.WindowText: TEXT,
        QPalette.ColorRole.Base: DESK,
        QPalette.ColorRole.AlternateBase: SURFACE,
        QPalette.ColorRole.Text: TEXT,
        QPalette.ColorRole.Button: SURFACE,
        QPalette.ColorRole.ButtonText: TEXT,
        QPalette.ColorRole.Highlight: ACCENT,
        QPalette.ColorRole.HighlightedText: WHITE,
        QPalette.ColorRole.ToolTipBase: SURFACE,
        QPalette.ColorRole.ToolTipText: TEXT,
        QPalette.ColorRole.PlaceholderText: TEXT_MUTED,
        QPalette.ColorRole.Link: ACCENT_ON_DARK,
    }
    for role, hexcolor in roles.items():
        p.setColor(role, QColor(hexcolor))
    for role in (QPalette.ColorRole.WindowText, QPalette.ColorRole.Text, QPalette.ColorRole.ButtonText):
        p.setColor(QPalette.ColorGroup.Disabled, role, QColor(DISABLED))
    return p


def apply_theme(app: QApplication) -> None:
    """Fusion + paleta oscura en toda la app (diálogos incluidos)."""
    app.setStyle("Fusion")
    app.setPalette(palette())
