"""Lógica geométrica pura (sin Qt): rectángulos como tuplas (x, y, w, h)."""

from __future__ import annotations

MIN_SELECTION_PX = 3

Rect = tuple[int, int, int, int]
Size = tuple[int, int]


def normalize_rect(x1: float, y1: float, x2: float, y2: float) -> tuple[float, float, float, float]:
    """Rectángulo (x, y, w, h) con w, h >= 0 a partir de dos esquinas cualesquiera."""
    left, right = sorted((x1, x2))
    top, bottom = sorted((y1, y2))
    return left, top, right - left, bottom - top


def is_valid_selection(w: float, h: float, minimum: int = MIN_SELECTION_PX) -> bool:
    """Una selección es válida si ambos lados miden al menos `minimum` px lógicos."""
    return w >= minimum and h >= minimum


def clamp_rect(rect: Rect, bounds: Size) -> Rect:
    """Recorta el rectángulo a [0, bounds) ; devuelve w/h = 0 si queda fuera."""
    x, y, w, h = rect
    bw, bh = bounds
    left = max(0, min(x, bw))
    top = max(0, min(y, bh))
    right = max(0, min(x + w, bw))
    bottom = max(0, min(y + h, bh))
    return left, top, max(0, right - left), max(0, bottom - top)


def map_selection_to_image(
    sel: tuple[float, float, float, float],
    widget_size: tuple[float, float],
    source: Rect,
) -> Rect:
    """Mapea una selección en coordenadas lógicas del overlay a píxeles de imagen.

    `source` es la región (x, y, w, h) de la imagen que se muestra estirada sobre todo
    el widget (p.ej. la pantalla primaria dentro de una captura del escritorio). La
    proporción imagen/lógico absorbe el factor HiDPI. Los bordes se redondean hacia
    afuera para no perder píxeles y el resultado se recorta a `source`.
    """
    import math

    sx, sy, sw, sh = sel
    ww, wh = widget_size
    if ww <= 0 or wh <= 0:
        return source[0], source[1], 0, 0
    kx = source[2] / ww
    ky = source[3] / wh
    left = math.floor(sx * kx + 1e-9)
    top = math.floor(sy * ky + 1e-9)
    right = math.ceil((sx + sw) * kx - 1e-9)
    bottom = math.ceil((sy + sh) * ky - 1e-9)
    local = clamp_rect((left, top, right - left, bottom - top), (source[2], source[3]))
    return local[0] + source[0], local[1] + source[1], local[2], local[3]


def screen_source_rect(screen: Rect, virtual: Rect, image_size: Size) -> Rect:
    """Región de la imagen (captura del escritorio virtual) que corresponde a `screen`.

    Si la imagen no cubre el escritorio virtual completo (p.ej. el portal sólo devolvió
    una pantalla), se usa la imagen entera.
    """
    iw, ih = image_size
    vx, vy, vw, vh = virtual
    if vw <= 0 or vh <= 0 or screen == virtual:
        return 0, 0, iw, ih
    kx = iw / vw
    ky = ih / vh
    x = round((screen[0] - vx) * kx)
    y = round((screen[1] - vy) * ky)
    w = round(screen[2] * kx)
    h = round(screen[3] * ky)
    rect = clamp_rect((x, y, w, h), image_size)
    if rect[2] == 0 or rect[3] == 0:
        return 0, 0, iw, ih
    return rect


def fit_rect(image_size: Size, area: Size) -> tuple[float, float, float, float]:
    """Rectángulo donde dibujar la imagen dentro de `area` conservando proporción.

    Nunca amplía por encima de 1:1; se centra en el área.
    """
    iw, ih = image_size
    aw, ah = area
    if iw <= 0 or ih <= 0 or aw <= 0 or ah <= 0:
        return 0.0, 0.0, 0.0, 0.0
    scale = min(aw / iw, ah / ih, 1.0)
    w = iw * scale
    h = ih * scale
    return (aw - w) / 2, (ah - h) / 2, w, h


def view_to_image(point: tuple[float, float], target: tuple[float, float, float, float], image_size: Size) -> tuple[float, float]:
    """Convierte un punto del widget a coordenadas de imagen según el rectángulo destino."""
    px, py = point
    tx, ty, tw, th = target
    if tw <= 0 or th <= 0:
        return 0.0, 0.0
    return (px - tx) * image_size[0] / tw, (py - ty) * image_size[1] / th
