"""Captura del escritorio completo.

Wayland: xdg-desktop-portal (org.freedesktop.portal.Screenshot) vía QtDBus.
X11/otros: QScreen.grabWindow(0).
Toda captura termina emitiendo exactamente una vez `captured(QImage)` o `failed(str)`.
"""

from __future__ import annotations

import logging
import os
import secrets

from PyQt6.QtCore import QObject, QTimer, QUrl, pyqtSignal, pyqtSlot
from PyQt6.QtDBus import QDBus, QDBusArgument, QDBusConnection, QDBusMessage
from PyQt6.QtGui import QGuiApplication, QImage

PORTAL_SERVICE = "org.freedesktop.portal.Desktop"
PORTAL_PATH = "/org/freedesktop/portal/desktop"
SCREENSHOT_IFACE = "org.freedesktop.portal.Screenshot"
REQUEST_IFACE = "org.freedesktop.portal.Request"
PORTAL_TIMEOUT_MS = 15000
# la llamada de autorización espera a que el usuario conteste el diálogo de GNOME
AUTHORIZE_TIMEOUT_MS = 60000
DENIED_MESSAGE = "Permiso de captura denegado. Vuelve a pulsar Capturar y elige Permitir"

_log = logging.getLogger(__name__)


def is_wayland(env=None, platform: str | None = None) -> bool:
    """Sesión Wayland si lo indica el entorno (aunque Qt corra en xcb/XWayland,
    donde grabWindow devuelve negro) o la plataforma Qt."""
    env = os.environ if env is None else env
    if env.get("XDG_SESSION_TYPE", "").lower() == "wayland" or env.get("WAYLAND_DISPLAY"):
        return True
    if platform is None:
        platform = QGuiApplication.platformName()
    return platform.lower().startswith("wayland")


def request_path(unique_name: str, token: str) -> str:
    """Ruta del objeto Request esperada según la especificación del portal."""
    sender = unique_name.lstrip(":").replace(".", "_")
    return f"/org/freedesktop/portal/desktop/request/{sender}/{token}"


def _to_python(value):
    """Convierte QDBusArgument (a{sv}) a dict cuando PyQt no lo demarshaliza solo."""
    if isinstance(value, QDBusArgument):
        try:
            return value.asVariant()  # PyQt6 >= 6.x
        except AttributeError:
            pass
    return value


def extract_uri(results) -> str | None:
    """Obtiene results['uri'] de la respuesta del portal (dict o variante)."""
    results = _to_python(results)
    if not isinstance(results, dict):
        return None
    uri = _to_python(results.get("uri"))
    if hasattr(uri, "variant"):  # QDBusVariant
        uri = uri.variant()
    return str(uri) if uri else None


def load_image_from_uri(uri: str) -> QImage:
    """Lee la imagen del URI file:// (no se borra: puede estar en ~/Imágenes)."""
    url = QUrl(uri)
    path = url.toLocalFile() if url.isLocalFile() else uri
    image = QImage(path)
    return image


def delete_authorization_artifact(uri: str | None) -> bool:
    """Borra únicamente el archivo exacto devuelto por la llamada de autorización.

    Es un artefacto propio (la captura que GNOME guarda al conceder el permiso). Sólo
    se borra si el URI es local y apunta a un archivo regular; nunca otros archivos.
    """
    if not uri:
        return False
    url = QUrl(uri)
    if not url.isLocalFile():
        return False
    path = url.toLocalFile()
    if not path or not os.path.isfile(path) or os.path.islink(path):
        return False
    try:
        os.remove(path)
    except OSError as exc:
        _log.warning("No se pudo borrar la captura de autorización %s: %s", path, exc)
        return False
    return True


class ScreenCapturer(QObject):
    """Captura el escritorio.

    `start()` captura; `authorize()` hace la llamada al portal que dispara el diálogo
    de permiso de GNOME (requiere la ventana visible y con foco) y emite `authorized`.
    Tras cada fallo, `last_code` contiene el código de Response del portal (o None si
    el error no vino del portal: timeout, D-Bus, X11...).
    """

    service = PORTAL_SERVICE

    captured = pyqtSignal(QImage)
    authorized = pyqtSignal()
    failed = pyqtSignal(str)

    def __init__(self, parent: QObject | None = None) -> None:
        super().__init__(parent)
        self._bus: QDBusConnection | None = None
        self._paths: list[str] = []
        self._timer = QTimer(self)
        self._timer.setSingleShot(True)
        self._timer.timeout.connect(self._on_timeout)
        self._busy = False
        self._authorizing = False
        self.last_code: int | None = None

    @property
    def busy(self) -> bool:
        return self._busy

    def uses_portal(self) -> bool:
        return is_wayland()

    def authorize(self) -> None:
        """Llamada de autorización al portal (sólo tiene sentido en Wayland)."""
        if self._busy:
            return
        self._authorizing = True
        self.last_code = None
        self._busy = True
        try:
            self._start_portal()
        except Exception as exc:  # nunca colgar: todo error se reporta
            self._finish_error(f"Error inesperado al autorizar las capturas: {exc}")

    def start(self) -> None:
        if self._busy:
            return
        self._authorizing = False
        self.last_code = None
        self._busy = True
        try:
            if is_wayland():
                self._start_portal()
            else:
                self._grab_x11()
        except Exception as exc:  # nunca colgar: todo error se reporta
            self._finish_error(f"Error inesperado al capturar: {exc}")

    # --- X11 / genérico -------------------------------------------------
    def _grab_x11(self) -> None:
        screen = QGuiApplication.primaryScreen()
        if screen is None:
            self._finish_error("No hay pantalla disponible para capturar.")
            return
        pixmap = screen.grabWindow(0)
        if pixmap.isNull():
            self._finish_error("No se pudo capturar la pantalla (grabWindow vacío).")
            return
        self._finish_ok(pixmap.toImage())

    # --- Wayland / portal -----------------------------------------------
    def _start_portal(self) -> None:
        bus = QDBusConnection.sessionBus()
        if not bus.isConnected():
            self._finish_error("No hay conexión al bus de sesión D-Bus.")
            return
        self._bus = bus
        token = "imagetacker_" + secrets.token_hex(8)
        expected = request_path(bus.baseService(), token)
        self._subscribe(expected)  # antes de llamar, para no perder la señal

        msg = QDBusMessage.createMethodCall(PORTAL_SERVICE, PORTAL_PATH, SCREENSHOT_IFACE, "Screenshot")
        msg.setArguments(["", {"handle_token": token, "interactive": False}])
        self._timer.start(AUTHORIZE_TIMEOUT_MS if self._authorizing else PORTAL_TIMEOUT_MS)
        reply = bus.call(msg, QDBus.CallMode.Block, 5000)
        if not self._busy:  # p.ej. la respuesta llegó durante la llamada
            return
        if reply.type() == QDBusMessage.MessageType.ErrorMessage:
            self._finish_error(f"El portal de capturas devolvió un error: {reply.errorMessage() or reply.errorName()}")
            return
        args = reply.arguments()
        handle = args[0] if args else None
        if hasattr(handle, "path"):
            handle = handle.path()
        if isinstance(handle, str) and handle and handle != expected:
            self._subscribe(handle)  # portales antiguos devuelven otra ruta

    def _subscribe(self, path: str) -> None:
        assert self._bus is not None
        ok = self._bus.connect(self.service, path, REQUEST_IFACE, "Response", self._on_response)
        if ok:
            self._paths.append(path)

    def _unsubscribe_all(self) -> None:
        if self._bus is not None:
            for path in self._paths:
                self._bus.disconnect(self.service, path, REQUEST_IFACE, "Response", self._on_response)
        self._paths.clear()

    @pyqtSlot(QDBusMessage)
    def _on_response(self, message: QDBusMessage) -> None:
        if not self._busy:
            return
        self.handle_response(message.arguments())

    def handle_response(self, args: list) -> None:
        """Procesa los argumentos (u code, a{sv} results) de Request.Response."""
        try:
            code = int(_to_python(args[0])) if args else 2
        except (TypeError, ValueError):
            code = 2
        self.last_code = code
        if code == 1:
            self._finish_error(DENIED_MESSAGE)
            return
        if code != 0:
            self._finish_error(f"El portal no pudo capturar la pantalla (código {code}).")
            return
        uri = extract_uri(args[1] if len(args) > 1 else None)
        if self._authorizing:
            delete_authorization_artifact(uri)
            self._cleanup()
            self.authorized.emit()
            return
        if not uri:
            self._finish_error("El portal no devolvió la ubicación de la captura.")
            return
        image = load_image_from_uri(uri)
        if image.isNull():
            self._finish_error(f"No se pudo leer la captura: {uri}")
            return
        self._finish_ok(image)

    def _on_timeout(self) -> None:
        if self._busy:
            self._finish_error("Tiempo de espera agotado esperando al portal de capturas.")

    # --- cierre -----------------------------------------------------------
    def _cleanup(self) -> None:
        self._timer.stop()
        self._unsubscribe_all()
        self._busy = False
        self._authorizing = False

    def _finish_ok(self, image: QImage) -> None:
        self._cleanup()
        self.captured.emit(image)

    def _finish_error(self, text: str) -> None:
        self._cleanup()
        self.failed.emit(text)
