"""Pruebas de la tarea UX profesional (UX-1..UX-8)."""

from PyQt6.QtCore import QPoint, Qt
from PyQt6.QtGui import QColor, QImage, QKeySequence
from PyQt6.QtTest import QTest
from PyQt6.QtWidgets import QApplication, QPushButton

from imagetacker import icons, theme
from imagetacker.canvas import CANVAS_MARGIN, ImageCanvas
from imagetacker.mainwindow import COPIED_MESSAGE, PALETTE, MainWindow
from imagetacker.overlay import BORDER_COLOR, HELP_TEXT, SelectionOverlay, size_text


def make_image(w, h, color="#ffffff"):
    img = QImage(w, h, QImage.Format.Format_ARGB32)
    img.fill(QColor(color))
    return img


def window():
    w = MainWindow(capturer=None)
    return w


def test_ux1_contrast_pairs():
    pairs = [
        (theme.TEXT, theme.BG),
        (theme.TEXT, theme.SURFACE),
        (theme.TEXT_MUTED, theme.SURFACE),
        (theme.TEXT_MUTED, theme.BG),
        (theme.WHITE, theme.ACCENT),
        (theme.ACCENT_ON_DARK, theme.BG),
    ]
    for fg, bg in pairs:
        assert theme.contrast_ratio(fg, bg) >= 4.5, (fg, bg)
    assert theme.contrast_ratio(theme.BG, "#FFFFFF") > 15


def test_ux2_frame_and_background_distinct_from_white(qapp):
    w = window()
    w.show()
    QTest.qWait(20)
    img = w.grab().toImage()
    assert img.pixelColor(0, 0) == QColor(theme.FRAME)
    assert img.pixelColor(img.width() - 1, img.height() // 2) == QColor(theme.FRAME)
    assert img.pixelColor(1, img.height() // 2) == QColor(theme.BORDER)
    # fondo de la app (esquina interior del estado inicial)
    assert img.pixelColor(10, 10) == QColor(theme.BG)
    w.hide()


def test_ux3_start_page_single_action_and_hint(qapp):
    w = window()
    w.show()
    QTest.qWait(20)
    buttons = [b for b in w.findChildren(QPushButton) if b.isVisible() and b.isEnabled()]
    assert buttons == [w.capture_button]
    assert "Ctrl+N" in w.hint_label.text() and w.hint_label.isVisible()
    assert w.app_title.text() == "imageTacker" and not w.app_logo.pixmap().isNull()
    assert not w.toolbar.isVisible() and not w.statusBar().isVisible()
    assert not w.capture_button.icon().isNull()
    assert w.capture_button.shortcut() == QKeySequence("Ctrl+N")
    w.hide()


def test_ux4_actions_have_icons_and_tooltips_with_shortcut(qapp):
    w = window()
    w.load_image(make_image(40, 30))
    for act in (w.act_pen, w.act_undo, w.act_copy, w.act_paste, w.act_new, w.act_custom_color, *w.color_actions):
        assert not act.icon().isNull(), act.text()
        assert act.toolTip(), act.text()
    for act in (w.act_pen, w.act_undo, w.act_copy, w.act_paste, w.act_new):
        assert act.shortcut().toString() in act.toolTip()
    assert w.act_pen.shortcut() == QKeySequence("P")
    assert w.toolbar.widgetForAction(w.act_new).objectName() == "primaryAction"
    w.hide()


def test_pen_shortcut_p_keeps_pen_checked(qapp):
    w = window()
    w.load_image(make_image(40, 30))
    w.act_pen.trigger()
    assert w.act_pen.isChecked()
    w.hide()


def test_ux5_single_swatch_selected_and_custom(qapp):
    w = window()
    w.load_image(make_image(40, 30))
    assert w.checked_color_actions() == [w.color_actions[0]]  # rojo por defecto
    w.color_actions[4].trigger()
    assert w.checked_color_actions() == [w.color_actions[4]]
    assert w.canvas.pen_color == QColor(PALETTE[4][1])
    w.set_color(QColor("#123456"))
    assert w.checked_color_actions() == [w.act_custom_swatch]
    assert w.act_custom_swatch.isVisible()
    w.set_color(QColor(PALETTE[0][1]))
    assert w.checked_color_actions() == [w.color_actions[0]]
    assert not w.act_custom_swatch.isVisible()
    # el icono "On" dibuja el anillo de acento fuera del círculo
    on = icons.swatch_pixmap(QColor("#e53935"), True).toImage()
    off = icons.swatch_pixmap(QColor("#e53935"), False).toImage()
    edge = (2 * 1, on.height() // 2)  # x≈1 px lógico (escala 2)
    assert on.pixelColor(*edge).alpha() > 0 and off.pixelColor(*edge).alpha() == 0
    w.hide()


def test_ux6_status_feedback_and_size_label(qapp):
    w = window()
    w.load_image(make_image(600, 380))
    assert w.size_label.text() == "600 × 380 px"
    w.copy_image()
    assert w.statusBar().currentMessage() == COPIED_MESSAGE
    QApplication.clipboard().setImage(make_image(12, 7))
    w.paste_image()
    img = w.canvas.image()
    assert w.size_label.text() == f"{img.width()} × {img.height()} px" == "12 × 7 px"
    w.hide()


def test_ux7_overlay_border_size_label_and_help(qapp):
    ov = SelectionOverlay(make_image(400, 300), screen=None)
    ov.resize(400, 300)
    ov.show()
    QTest.mousePress(ov, Qt.MouseButton.LeftButton, pos=QPoint(100, 100))
    QTest.mouseMove(ov, QPoint(300, 250))
    img = ov.grab().toImage()
    assert img.pixelColor(200, 100) == BORDER_COLOR == QColor(theme.ACCENT_ON_DARK)
    assert img.pixelColor(200, 180) == QColor("#ffffff")  # interior sin oscurecer
    assert img.pixelColor(10, 290) != QColor("#ffffff")  # exterior oscurecido
    # píldora de ayuda arriba al centro (fondo oscuro)
    assert QColor(img.pixelColor(200, 26)).lightness() < 80
    assert size_text(200, 150) == "200 × 150 px"
    assert "Esc" in HELP_TEXT
    ov.close()


def test_ux8_focus_style_present():
    qss = theme.STYLESHEET
    for sel in ("QPushButton#captureButton:focus", "QToolButton:focus", "QSpinBox:focus"):
        assert sel in qss
    assert f"2px solid {theme.ACCENT_ON_DARK}" in qss


def test_canvas_desk_margin_and_background(qapp):
    cv = ImageCanvas()
    cv.resize(300, 300)
    cv.set_image(make_image(100, 50, "#ffffff"))
    t = cv.target_rect()
    assert (t.width(), t.height()) == (100, 50)  # sin ampliar
    assert t.left() >= CANVAS_MARGIN and t.top() >= CANVAS_MARGIN
    img = cv.grab().toImage()
    assert img.pixelColor(2, 2) == QColor(theme.DESK)
    assert img.pixelColor(150, 150) == QColor("#ffffff")
    # una imagen grande queda dentro de la mesa respetando el margen
    cv.set_image(make_image(2000, 1000))
    t = cv.target_rect()
    assert t.left() >= CANVAS_MARGIN and t.right() <= 300 - CANVAS_MARGIN


# --- iteración 2: R1 (lienzo con margen) y R2 (flechas del spin) -------------------

def test_canvas_to_image_with_margin_scaled_view(qapp):
    cv = ImageCanvas()
    assert cv.margin == CANVAS_MARGIN == 24
    cv.resize(500, 500)
    cv.set_image(make_image(1000, 500, "#ffffff"))
    t = cv.target_rect()
    assert (t.x(), t.y(), t.width(), t.height()) == (24, 137, 452, 226)
    c = cv.to_image(t.center())
    assert (round(c.x(), 6), round(c.y(), 6)) == (500, 250)
    tl = cv.to_image(t.topLeft())
    assert (tl.x(), tl.y()) == (0, 0)
    br = cv.to_image(t.bottomRight())
    assert (round(br.x(), 6), round(br.y(), 6)) == (1000, 500)


def test_canvas_mouse_stroke_with_margin(qapp):
    cv = ImageCanvas()
    cv.resize(500, 500)
    cv.set_image(make_image(1000, 500, "#ffffff"))
    cv.set_pen_color(QColor("#ff0000"))
    cv.set_pen_width(4)
    cv.show()
    # centro de la vista (250,250) -> imagen (500,250)
    QTest.mousePress(cv, Qt.MouseButton.LeftButton, pos=QPoint(240, 250))
    QTest.mouseMove(cv, QPoint(260, 250))
    QTest.mouseRelease(cv, Qt.MouseButton.LeftButton, pos=QPoint(260, 250))
    img = cv.image()
    assert img.pixelColor(500, 250) == QColor("#ff0000")
    assert img.pixelColor(500, 300) == QColor("#ffffff")
    assert cv.can_undo


def test_spin_arrows_are_generated_images(qapp):
    import os

    qss = theme.stylesheet()
    files = theme.arrow_files()
    assert files is not None
    assert "border-bottom: 5px solid" not in qss  # truco de bordes eliminado
    for name in ("up", "down"):
        assert os.path.exists(files[name]) and files[name].replace(os.sep, "/") in qss
        arrow = QImage(files[name])
        assert not arrow.isNull()
        assert arrow.pixelColor(arrow.width() // 2, arrow.height() // 2).alpha() > 200
    up = QImage(files["up"])
    assert up.pixelColor(0, 0).alpha() == 0 and up.pixelColor(up.width() // 2, up.height() - 1).alpha() > 200


def _reset_arrows(monkeypatch):
    monkeypatch.setattr(theme, "_arrow_tmpdir", None)
    monkeypatch.setattr(theme, "_arrow_cache", None)


def test_spin_arrows_written_to_app_temp_dir_not_home(qapp, monkeypatch, tmp_path):
    import os

    fake_home = tmp_path / "home"
    fake_home.mkdir()
    monkeypatch.setenv("HOME", str(fake_home))
    monkeypatch.setenv("XDG_CACHE_HOME", str(fake_home / ".cache"))
    _reset_arrows(monkeypatch)
    files = theme.arrow_files()
    assert files is not None
    tmpdir = theme._arrow_tmpdir
    assert tmpdir is not None and tmpdir.isValid() and tmpdir.autoRemove()
    for path in files.values():
        assert os.path.dirname(path) == tmpdir.path()
        assert not os.path.realpath(path).startswith(os.path.realpath(os.path.expanduser("~")))
    assert list(fake_home.iterdir()) == []  # nada escrito en HOME


def test_spin_arrows_fallback_when_not_writable(qapp, monkeypatch, caplog):
    from PyQt6.QtCore import QTemporaryDir

    # 1) QTemporaryDir inválido (directorio no escribible)
    _reset_arrows(monkeypatch)
    monkeypatch.setattr(theme, "_make_temp_dir", lambda: QTemporaryDir("/proc/imagetacker-no-escribible-XXXXXX"))
    with caplog.at_level("WARNING", logger="imagetacker.theme"):
        qss = theme.stylesheet()
    assert qss == theme.STYLESHEET and "::up-arrow" not in qss
    assert "Fusion" in caplog.text

    # 2) fallo al escribir el PNG (OSError)
    _reset_arrows(monkeypatch)
    monkeypatch.undo()
    _reset_arrows(monkeypatch)

    def boom(path, up, color):
        raise PermissionError(13, "Permiso denegado", path)

    monkeypatch.setattr(theme, "_write_arrow", boom)
    assert theme.arrow_files() is None
    assert "::down-arrow" not in theme.stylesheet()
    w = MainWindow(capturer=None)  # la ventana arranca igual, con flechas de Fusion
    assert "::up-arrow" not in w.styleSheet()
    w.hide()
