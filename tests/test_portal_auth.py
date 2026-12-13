"""Autorización del portal de capturas (GNOME: diálogo sólo con la app enfocada)."""

import pytest
from PyQt6.QtCore import QSettings
from PyQt6.QtGui import QColor, QImage
from PyQt6.QtTest import QTest

import imagetacker.mainwindow as mw
from imagetacker.capture import DENIED_MESSAGE, ScreenCapturer, delete_authorization_artifact
from PyQt6.QtGui import QWindow

from imagetacker.mainwindow import AUTHORIZE_MESSAGE, AUTHORIZED_KEY, HINT_TEXT, NEED_FOCUS_MESSAGE, MainWindow


def make_png(path, w=40, h=30):
    img = QImage(w, h, QImage.Format.Format_ARGB32)
    img.fill(QColor("#336699"))
    assert img.save(str(path))
    return path


class FakePortal(ScreenCapturer):
    """Simula el portal: cada llamada consume una respuesta (code, ruta|None).

    Reutiliza la lógica real de ScreenCapturer (handle_response, borrado, señales);
    sólo sustituye la llamada D-Bus.
    """

    def __init__(self, responses, window_ref):
        super().__init__()
        self.responses = list(responses)
        self.calls = []  # (modo, ventana visible en ese momento)
        self.window_ref = window_ref

    def uses_portal(self):
        return True

    def _start_portal(self):
        mode = "authorize" if self._authorizing else "capture"
        w = self.window_ref()
        ready = (w.windowHandle().isExposed() and w.isActiveWindow()) if w else None
        self.calls.append((mode, ready, w.hint_label.text() if w else None))
        code, path = self.responses.pop(0)
        results = {"uri": path.as_uri()} if path is not None else {}
        self.handle_response([code, results])


class Focus:
    """Estado simulado de isExposed()/isActiveWindow() (offscreen no da foco real)."""

    def __init__(self):
        self.exposed = True
        self.active = True
        self.visible_only_after = 0  # nº de consultas de isActiveWindow que devuelven False
        self.queries = 0


@pytest.fixture(autouse=True)
def focus(monkeypatch):
    f = Focus()

    def is_active(self):
        f.queries += 1
        if f.queries <= f.visible_only_after:
            return False
        return f.active and self.isVisible()

    monkeypatch.setattr(QWindow, "isExposed", lambda self: f.exposed and self.isVisible())
    monkeypatch.setattr(MainWindow, "isActiveWindow", is_active)
    return f


@pytest.fixture
def settings(tmp_path):
    s = QSettings(str(tmp_path / "settings.ini"), QSettings.Format.IniFormat)
    yield s


@pytest.fixture
def warnings(monkeypatch):
    shown = []
    monkeypatch.setattr(mw.QMessageBox, "warning", staticmethod(lambda *a: shown.append(a[2])))
    return shown


def build(responses, settings):
    holder = {}
    portal = FakePortal(responses, lambda: holder.get("w"))
    w = MainWindow(capturer=portal, settings=settings)
    holder["w"] = w
    w.show()
    return w, portal


def run_capture(w, ms=1500):
    w.start_capture()
    QTest.qWait(ms)  # sondeo de foco + retardo de ocultar + posible reintento


def test_without_flag_authorizes_then_captures(qapp, settings, warnings, tmp_path):
    auth_file = make_png(tmp_path / "Captura de autorización.png")
    neighbour = make_png(tmp_path / "Otra captura del usuario.png")
    real = make_png(tmp_path / "Captura real.png", 300, 200)
    w, portal = build([(0, auth_file), (0, real)], settings)
    run_capture(w)
    # 1ª llamada: autorización con la ventana visible y el aviso en pantalla
    assert portal.calls[0] == ("authorize", True, AUTHORIZE_MESSAGE)
    # 2ª llamada: captura real con la ventana oculta
    assert portal.calls[1][:2] == ("capture", False)
    assert len(portal.calls) == 2
    assert settings.value(AUTHORIZED_KEY, False, type=bool) is True
    # borrado limitado al archivo exacto de la autorización
    assert not auth_file.exists()
    assert neighbour.exists() and real.exists()
    assert w._overlay is not None  # flujo normal: overlay de selección
    assert w.hint_label.text() == HINT_TEXT
    assert warnings == []
    w._overlay.close()
    w.hide()


def test_with_flag_only_one_capture(qapp, settings, warnings, tmp_path):
    settings.setValue(AUTHORIZED_KEY, True)
    real = make_png(tmp_path / "real.png")
    w, portal = build([(0, real)], settings)
    run_capture(w)
    assert [c[0] for c in portal.calls] == ["capture"]
    assert real.exists()
    assert w._overlay is not None
    w._overlay.close()
    w.hide()


def test_real_failure_resets_flag_and_retries_once(qapp, settings, warnings, tmp_path):
    settings.setValue(AUTHORIZED_KEY, True)
    auth_file = make_png(tmp_path / "auth.png")
    real = make_png(tmp_path / "real.png")
    w, portal = build([(2, None), (0, auth_file), (0, real)], settings)
    run_capture(w)
    assert [c[0] for c in portal.calls] == ["capture", "authorize", "capture"]
    assert portal.calls[1][1] is True  # la ventana reaparece para el diálogo
    assert settings.value(AUTHORIZED_KEY, False, type=bool) is True
    assert not auth_file.exists() and real.exists()
    assert w._overlay is not None and warnings == []
    w._overlay.close()
    w.hide()


def test_second_failure_shows_code_without_loop(qapp, settings, warnings, tmp_path):
    settings.setValue(AUTHORIZED_KEY, True)
    auth_file = make_png(tmp_path / "auth.png")
    w, portal = build([(2, None), (0, auth_file), (2, None)], settings)
    run_capture(w)
    assert [c[0] for c in portal.calls] == ["capture", "authorize", "capture"]
    assert len(warnings) == 1 and "código 2" in warnings[0]
    assert settings.value(AUTHORIZED_KEY, False, type=bool) is False
    assert w.isVisible() and w._overlay is None
    # la siguiente pulsación vuelve a empezar (no queda bloqueada)
    assert w._phase == "idle"
    w.hide()


def test_failed_authorization_shows_code_without_retry(qapp, settings, warnings):
    w, portal = build([(2, None)], settings)
    run_capture(w)
    assert [c[0] for c in portal.calls] == ["authorize"]
    assert len(warnings) == 1 and "código 2" in warnings[0]
    assert w.hint_label.text() == HINT_TEXT
    w.hide()


@pytest.mark.parametrize("flag", [False, True])
def test_denied_by_user_no_retry(qapp, settings, warnings, flag):
    if flag:
        settings.setValue(AUTHORIZED_KEY, True)
    w, portal = build([(1, None)], settings)
    run_capture(w)
    assert len(portal.calls) == 1
    assert warnings == [DENIED_MESSAGE]
    assert DENIED_MESSAGE == "Permiso de captura denegado. Vuelve a pulsar Capturar y elige Permitir"
    assert settings.value(AUTHORIZED_KEY, False, type=bool) is False
    assert w.isVisible()
    w.hide()


def test_non_portal_errors_do_not_retry(qapp, settings, warnings):
    """Timeout u otros errores sin código: mensaje y sin reintento (no cuelga)."""
    settings.setValue(AUTHORIZED_KEY, True)

    class TimeoutPortal(FakePortal):
        def _start_portal(self):
            self.calls.append(("capture", None, None))
            self._on_timeout()

    holder = {}
    portal = TimeoutPortal([], lambda: holder.get("w"))
    w = MainWindow(capturer=portal, settings=settings)
    holder["w"] = w
    w.show()
    run_capture(w)
    assert len(portal.calls) == 1 and len(warnings) == 1
    assert settings.value(AUTHORIZED_KEY, False, type=bool) is True
    w.hide()


def test_authorization_on_editor_uses_status_bar(qapp, settings, warnings, tmp_path):
    seen = []

    class SpyPortal(FakePortal):
        def _start_portal(self):
            seen.append(self.window_ref().statusBar().currentMessage())
            super()._start_portal()

    holder = {}
    portal = SpyPortal([(0, make_png(tmp_path / "a.png")), (0, make_png(tmp_path / "r.png"))], lambda: holder.get("w"))
    w = MainWindow(capturer=portal, settings=settings)
    holder["w"] = w
    make_png(tmp_path / "e.png")
    w.load_image(QImage(str(tmp_path / "e.png")))
    w.show()
    run_capture(w)
    assert seen[0] == AUTHORIZE_MESSAGE
    w._overlay.close()
    w.hide()


def test_delete_authorization_artifact_is_strict(tmp_path):
    target = make_png(tmp_path / "a.png")
    other = make_png(tmp_path / "b.png")
    link = tmp_path / "link.png"
    link.symlink_to(other)
    assert delete_authorization_artifact(target.as_uri()) is True
    assert not target.exists() and other.exists()
    assert delete_authorization_artifact(link.as_uri()) is False and other.exists()
    assert delete_authorization_artifact(tmp_path.as_uri()) is False and tmp_path.exists()
    assert delete_authorization_artifact("https://example.com/x.png") is False
    assert delete_authorization_artifact(None) is False
    assert delete_authorization_artifact((tmp_path / "no-existe.png").as_uri()) is False


def test_capturer_authorize_emits_authorized_and_deletes(qapp, tmp_path):
    f = make_png(tmp_path / "auth.png")
    c = ScreenCapturer()
    got = []
    c.authorized.connect(lambda: got.append("auth"))
    c.captured.connect(lambda i: got.append("img"))
    c._busy = True
    c._authorizing = True
    c.handle_response([0, {"uri": f.as_uri()}])
    assert got == ["auth"] and not f.exists() and not c.busy
    # una captura normal nunca borra
    g = make_png(tmp_path / "real.png")
    c._busy = True
    c.handle_response([0, {"uri": g.as_uri()}])
    assert got == ["auth", "img"] and g.exists()
    assert c.last_code == 0


# --- iteración 2: esperar foco antes de autorizar --------------------------------

def test_authorization_waits_until_window_is_active(qapp, settings, warnings, tmp_path, focus):
    focus.visible_only_after = 5  # GNOME tarda unos sondeos en dar el foco
    w, portal = build([(0, make_png(tmp_path / "a.png")), (0, make_png(tmp_path / "r.png"))], settings)
    w.start_capture()
    assert portal.calls == []  # nunca se llama al portal en el mismo ciclo
    QTest.qWait(1500)
    assert portal.calls[0][:2] == ("authorize", True)  # expuesta y activa al llamar
    assert focus.queries > 5
    assert w._overlay is not None
    w._overlay.close()
    w.hide()


def test_authorization_message_painted_before_portal_call(qapp, settings, warnings, tmp_path):
    w, portal = build([(0, make_png(tmp_path / "a.png")), (0, make_png(tmp_path / "r.png"))], settings)
    w.start_capture()
    assert w.hint_label.text() == AUTHORIZE_MESSAGE and portal.calls == []
    QTest.qWait(1500)
    assert portal.calls[0][2] == AUTHORIZE_MESSAGE
    w._overlay.close()
    w.hide()


def test_no_focus_timeout_skips_portal(qapp, settings, warnings, focus, monkeypatch, tmp_path):
    monkeypatch.setattr(mw, "FOCUS_TIMEOUT_MS", 300)
    focus.active = False
    w, portal = build([], settings)
    run_capture(w, 800)
    assert portal.calls == []
    assert w.isVisible() and w.hint_label.text() == NEED_FOCUS_MESSAGE
    assert settings.value(AUTHORIZED_KEY, False, type=bool) is False
    assert w._phase == "idle" and warnings == []
    # el siguiente clic (ya con foco) pasa por AC-1 y captura
    focus.active = True
    portal.responses = [(0, make_png(tmp_path / "a.png")), (0, make_png(tmp_path / "r.png"))]
    run_capture(w)
    assert [c[0] for c in portal.calls] == ["authorize", "capture"]
    assert w._overlay is not None
    w._overlay.close()
    w.hide()


def test_retry_without_focus_does_not_call_portal(qapp, settings, warnings, focus, monkeypatch, tmp_path):
    """AC-3: el reintento espera el foco; si GNOME no lo da, aviso y sin llamada."""
    monkeypatch.setattr(mw, "FOCUS_TIMEOUT_MS", 300)
    settings.setValue(AUTHORIZED_KEY, True)
    w, portal = build([(2, None)], settings)
    orig = portal.handle_response

    def deny_focus_after_failure(args):
        focus.active = False  # la ventana reaparece pero no recibe el foco
        orig(args)

    portal.handle_response = deny_focus_after_failure
    run_capture(w, 1200)
    assert [c[0] for c in portal.calls] == ["capture"]
    assert w.isVisible() and w.hint_label.text() == NEED_FOCUS_MESSAGE
    assert settings.value(AUTHORIZED_KEY, False, type=bool) is False
    assert warnings == [] and w._phase == "idle"
    w.hide()
