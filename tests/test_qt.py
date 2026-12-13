from PyQt6.QtCore import QPoint, QPointF, QRectF, Qt
from PyQt6.QtGui import QColor, QImage
from PyQt6.QtTest import QTest
from PyQt6.QtWidgets import QApplication

from imagetacker.canvas import HISTORY_LIMIT, ImageCanvas
from imagetacker.capture import ScreenCapturer, extract_uri, is_wayland, request_path
from imagetacker.mainwindow import PALETTE, MainWindow
from imagetacker.overlay import SelectionOverlay


def make_image(w, h, color="#336699"):
    img = QImage(w, h, QImage.Format.Format_ARGB32)
    img.fill(QColor(color))
    return img


class FakeCapturer(ScreenCapturer):
    def __init__(self, result):
        super().__init__()
        self.result = result
        self.calls = 0

    def uses_portal(self):
        return False  # flujo genérico (X11); el portal se prueba en test_portal_auth.py

    def start(self):
        self.calls += 1
        if isinstance(self.result, QImage):
            self.captured.emit(self.result)
        else:
            self.failed.emit(self.result)


# --- capture helpers --------------------------------------------------------

def test_request_path_sanitizes_sender():
    assert request_path(":1.42", "tok") == "/org/freedesktop/portal/desktop/request/1_42/tok"


def test_extract_uri():
    assert extract_uri({"uri": "file:///tmp/a.png"}) == "file:///tmp/a.png"
    assert extract_uri({}) is None
    assert extract_uri(None) is None


def test_portal_response_ok_and_errors(qapp, tmp_path):
    path = tmp_path / "shot.png"
    make_image(40, 30).save(str(path))
    c = ScreenCapturer()
    got = []
    c.captured.connect(lambda img: got.append(("ok", img.width(), img.height())))
    c.failed.connect(lambda t: got.append(("err", t)))
    c._busy = True
    c.handle_response([0, {"uri": path.as_uri()}])
    c._busy = True
    c.handle_response([1, {}])
    c._busy = True
    c.handle_response([0, {}])
    c._busy = True
    c._on_timeout()
    assert got[0] == ("ok", 40, 30)
    assert [k for k, *_ in got[1:]] == ["err", "err", "err"]
    assert path.exists()  # nunca se borra el archivo del usuario
    assert not c.busy


# --- overlay ----------------------------------------------------------------

def overlay_for(image, size):
    ov = SelectionOverlay(image, screen=None)
    ov.resize(*size)
    return ov


def test_overlay_crop_hidpi(qapp):
    img = make_image(200, 100)
    img.setPixelColor(20, 10, QColor("red"))
    ov = overlay_for(img, (100, 50))  # escala 2
    crop = ov.crop_for(QRectF(10, 5, 20, 10))
    assert (crop.width(), crop.height()) == (40, 20)
    assert crop.pixelColor(0, 0) == QColor("red")
    assert ov.crop_for(QRectF(10, 5, 2, 10)) is None


def test_overlay_mouse_drag_emits_crop_and_esc_cancels(qapp):
    img = make_image(300, 200)
    ov = overlay_for(img, (300, 200))
    ov.show()
    got = []
    ov.selected.connect(lambda i: got.append((i.width(), i.height())))
    # selección diminuta: ignorada
    QTest.mousePress(ov, Qt.MouseButton.LeftButton, pos=QPoint(10, 10))
    QTest.mouseRelease(ov, Qt.MouseButton.LeftButton, pos=QPoint(11, 11))
    assert got == []
    QTest.mousePress(ov, Qt.MouseButton.LeftButton, pos=QPoint(110, 90))
    QTest.mouseMove(ov, QPoint(50, 50))
    QTest.mouseRelease(ov, Qt.MouseButton.LeftButton, pos=QPoint(10, 20))
    assert got == [(100, 70)]

    ov2 = overlay_for(img, (300, 200))
    ov2.show()
    cancelled = []
    ov2.cancelled.connect(lambda: cancelled.append(True))
    QTest.keyClick(ov2, Qt.Key.Key_Escape)
    assert cancelled == [True]


# --- canvas -----------------------------------------------------------------

def test_canvas_draws_in_image_coords_and_undo(qapp):
    cv = ImageCanvas()
    cv.set_margin(0)  # expectativas numéricas sin la mesa de trabajo
    cv.resize(500, 500)
    cv.set_image(make_image(1000, 500, "#ffffff"))  # vista a escala 0.5
    cv.set_pen_color(QColor("#000000"))
    cv.set_pen_width(3)
    t = cv.target_rect()
    assert (t.width(), t.height()) == (500, 250)
    p = cv.to_image(QPointF(250, 250))
    assert (p.x(), p.y()) == (500, 250)
    cv.begin_stroke(QPointF(100, 100))
    cv.continue_stroke(QPointF(300, 100))
    cv.end_stroke()
    img = cv.image()
    assert img.pixelColor(200, 100) == QColor("#000000")
    assert img.pixelColor(200, 300) == QColor("#ffffff")
    assert cv.can_undo
    assert cv.undo()
    assert cv.image().pixelColor(200, 100) == QColor("#ffffff")
    assert not cv.undo()


def test_canvas_mouse_stroke_scaled_view(qapp):
    cv = ImageCanvas()
    cv.set_margin(0)  # expectativas numéricas sin la mesa de trabajo
    cv.resize(500, 500)
    cv.set_image(make_image(1000, 500, "#ffffff"))
    cv.set_pen_color(QColor("#ff0000"))
    cv.show()
    # vista: imagen en (0,125)-(500,375); punto vista (100,250) -> imagen (200,250)
    QTest.mousePress(cv, Qt.MouseButton.LeftButton, pos=QPoint(100, 250))
    QTest.mouseMove(cv, QPoint(200, 250))
    QTest.mouseRelease(cv, Qt.MouseButton.LeftButton, pos=QPoint(200, 250))
    assert cv.image().pixelColor(200, 250) == QColor("#ff0000")


# --- ventana principal --------------------------------------------------------

def test_initial_state_only_capture_button(qapp):
    w = MainWindow(capturer=FakeCapturer("x"))
    w.show()
    assert w.capture_button.isVisible()
    assert not w.toolbar.isVisible()
    assert not w.canvas.isVisible()
    assert not w.statusBar().isVisible()
    assert not w.act_copy.isEnabled() and not w.act_paste.isEnabled()
    assert len(PALETTE) >= 8
    w.hide()


def test_capture_flow_and_error(qapp):
    fake = FakeCapturer("fallo simulado")
    w = MainWindow(capturer=fake)
    w.show()
    # evitar QMessageBox modal en el test
    import imagetacker.mainwindow as mw
    shown = []
    orig = mw.QMessageBox.warning
    mw.QMessageBox.warning = staticmethod(lambda *a: shown.append(a[2]))
    try:
        w.start_capture()
        assert not w.isVisible()  # se oculta antes de capturar
        QTest.qWait(mw.HIDE_DELAY_MS + 150)
        assert fake.calls == 1
        assert shown == ["fallo simulado"]
        assert w.isVisible() and not w.in_editor
    finally:
        mw.QMessageBox.warning = orig
    w.hide()


def test_capture_then_select_shows_editor(qapp):
    fake = FakeCapturer(make_image(400, 300))
    w = MainWindow(capturer=fake)
    w.show()
    w._capturer.start()  # sin esperar el retardo
    ov = w._overlay
    assert ov is not None and ov.isVisible()
    ov.resize(400, 300)
    QTest.mousePress(ov, Qt.MouseButton.LeftButton, pos=QPoint(10, 10))
    QTest.mouseRelease(ov, Qt.MouseButton.LeftButton, pos=QPoint(60, 40))
    assert w.isVisible() and w.in_editor
    assert (w.canvas.image().width(), w.canvas.image().height()) == (50, 30)
    assert w.toolbar.isVisible()
    for act in (w.act_copy, w.act_paste, w.act_new):
        assert act.isEnabled()
    w.hide()


def test_copy_paste_clipboard(qapp):
    w = MainWindow(capturer=FakeCapturer("x"))
    w.load_image(make_image(30, 20, "#00ff00"))
    w.copy_image()
    clip = QApplication.clipboard().image()
    assert (clip.width(), clip.height()) == (30, 20)
    QApplication.clipboard().setImage(make_image(12, 7, "#0000ff"))
    w.paste_image()
    assert (w.canvas.image().width(), w.canvas.image().height()) == (12, 7)
    QApplication.clipboard().setText("no es imagen")
    w.paste_image()
    assert "no contiene" in w.statusBar().currentMessage()
    assert w.canvas.image().width() == 12
    w.hide()


# --- iteración 2: R1, R2, R3 -----------------------------------------------------

def test_overlay_external_close_restores_window(qapp, monkeypatch):
    """R1: Alt+F4/cierre del compositor sobre el overlay = cancelar y reaparecer."""
    import imagetacker.mainwindow as mw
    from imagetacker import app as app_mod

    w = MainWindow(capturer=FakeCapturer(make_image(400, 300)))
    w.show()
    w.hide()  # como durante la captura
    w._capturer.start()
    ov = w._overlay
    cancelled = []
    ov.cancelled.connect(lambda: cancelled.append(True))
    ov.close()  # cierre externo, sin pasar por Esc
    assert cancelled == [True]
    assert w._overlay is None
    assert w.isVisible()
    ov.close()  # idempotente
    assert cancelled == [True]

    quits = []
    monkeypatch.setattr(mw.QApplication, "quit", staticmethod(lambda: quits.append(True)))
    w.close()
    assert quits == [True]

    # app.main desactiva quitOnLastWindowClosed
    import inspect
    assert "setQuitOnLastWindowClosed(False)" in inspect.getsource(app_mod.main)


def test_close_main_window_during_overlay_does_not_reappear(qapp, monkeypatch):
    import imagetacker.mainwindow as mw

    monkeypatch.setattr(mw.QApplication, "quit", staticmethod(lambda: None))
    w = MainWindow(capturer=FakeCapturer(make_image(100, 100)))
    w.show()
    w._capturer.start()
    ov = w._overlay
    w.close()
    assert not ov.isVisible() and not w.isVisible()


def test_is_wayland_uses_environment():
    """R2: el entorno manda aunque Qt corra en xcb."""
    assert is_wayland({"XDG_SESSION_TYPE": "wayland"}, "xcb")
    assert is_wayland({"WAYLAND_DISPLAY": "wayland-0"}, "xcb")
    assert is_wayland({}, "wayland")
    assert not is_wayland({"XDG_SESSION_TYPE": "x11"}, "xcb")
    assert not is_wayland({}, "offscreen")


def test_undo_history_is_bounded(qapp):
    """R3: el historial guarda como máximo HISTORY_LIMIT copias."""
    assert HISTORY_LIMIT <= 30
    cv = ImageCanvas()
    cv.resize(100, 100)
    cv.set_image(make_image(50, 50, "#ffffff"))
    for i in range(HISTORY_LIMIT + 10):
        cv.begin_stroke(QPointF(i % 50, 1))
        cv.end_stroke()
    undos = 0
    while cv.undo():
        undos += 1
    assert undos == HISTORY_LIMIT
