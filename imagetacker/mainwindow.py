"""Ventana principal: estado inicial (solo Capturar) y editor tras capturar/pegar."""

from __future__ import annotations

from PyQt6.QtCore import QElapsedTimer, QRectF, QSettings, QSize, Qt, QTimer
from PyQt6.QtGui import QAction, QActionGroup, QColor, QImage, QKeySequence, QPainter, QPaintEvent, QPen
from PyQt6.QtWidgets import (
    QApplication,
    QColorDialog,
    QLabel,
    QMainWindow,
    QMessageBox,
    QPushButton,
    QSizePolicy,
    QSpinBox,
    QStackedWidget,
    QToolBar,
    QToolButton,
    QVBoxLayout,
    QWidget,
)

from imagetacker import icons, theme
from imagetacker.canvas import ImageCanvas
from imagetacker.capture import DENIED_MESSAGE, ScreenCapturer
from imagetacker.overlay import SelectionOverlay

HIDE_DELAY_MS = 300  # >= 250 ms para que la ventana no salga en la captura
START_SIZE = QSize(360, 240)
COPIED_MESSAGE = "Copiado al portapapeles"
AUTHORIZE_MESSAGE = "Autoriza las capturas en el diálogo de GNOME"
HINT_TEXT = "Ctrl+N · nueva captura"
AUTHORIZED_KEY = "portal/authorized"
NEED_FOCUS_MESSAGE = "GNOME necesita tu permiso: pulsa Capturar y elige Permitir"
FOCUS_TIMEOUT_MS = 2000  # espera máxima a que la ventana esté expuesta y activa
FOCUS_POLL_MS = 50

PALETTE = [
    ("Rojo", "#e53935"),
    ("Naranja", "#fb8c00"),
    ("Amarillo", "#fdd835"),
    ("Verde", "#43a047"),
    ("Azul", "#1e88e5"),
    ("Morado", "#8e24aa"),
    ("Negro", "#000000"),
    ("Blanco", "#ffffff"),
]


class MainWindow(QMainWindow):
    def __init__(self, capturer: ScreenCapturer | None = None, settings: QSettings | None = None) -> None:
        super().__init__()
        self.setObjectName("mainWindow")
        self.setWindowTitle("imageTacker")
        self.setWindowIcon(icons.app_icon())
        self.setStyleSheet(theme.stylesheet())
        # deja sitio al marco propio (ver paintEvent): distingue la app sobre fondos claros
        self.setContentsMargins(theme.FRAME_WIDTH, theme.FRAME_WIDTH, theme.FRAME_WIDTH, theme.FRAME_WIDTH)

        self._capturer = capturer or ScreenCapturer(self)
        self._capturer.captured.connect(self._on_captured)
        self._capturer.failed.connect(self._on_capture_failed)
        self._capturer.authorized.connect(self._on_authorized)
        self._settings = settings if settings is not None else QSettings("imagetacker", "imagetacker")
        self._overlay: SelectionOverlay | None = None
        self._phase = "idle"  # idle | authorizing | capturing
        self._retried = False
        self._focus_timer = QTimer(self)
        self._focus_timer.setInterval(FOCUS_POLL_MS)
        self._focus_timer.timeout.connect(self._check_focus_for_authorization)
        self._focus_clock = QElapsedTimer()

        self.canvas = ImageCanvas()
        self.canvas.changed.connect(self._update_actions)

        self.stack = QStackedWidget()
        self.stack.addWidget(self._build_start_page())
        self.stack.addWidget(self.canvas)
        self.setCentralWidget(self.stack)

        self._build_toolbar()
        self._build_statusbar()
        self.show_start()

    # --- construcción ------------------------------------------------------
    def _build_start_page(self) -> QWidget:
        page = QWidget()
        page.setObjectName("startPage")
        page.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        lay = QVBoxLayout(page)
        lay.setContentsMargins(24, 20, 24, 20)
        lay.setSpacing(10)

        self.app_logo = QLabel()
        self.app_logo.setPixmap(icons.app_pixmap(48))
        self.app_title = QLabel("imageTacker")
        self.app_title.setObjectName("appTitle")

        self.capture_button = QPushButton("Capturar")
        self.capture_button.setObjectName("captureButton")
        self.capture_button.setIcon(icons.capture(theme.WHITE))
        self.capture_button.setIconSize(QSize(20, 20))
        self.capture_button.setFixedSize(QSize(200, 48))
        self.capture_button.setShortcut(QKeySequence("Ctrl+N"))
        self.capture_button.setToolTip("Capturar una región de la pantalla (Ctrl+N)")
        self.capture_button.setCursor(Qt.CursorShape.PointingHandCursor)
        self.capture_button.clicked.connect(self.start_capture)

        self.hint_label = QLabel(HINT_TEXT)
        self.hint_label.setObjectName("hint")

        lay.addStretch(1)
        for w in (self.app_logo, self.app_title):
            lay.addWidget(w, 0, Qt.AlignmentFlag.AlignHCenter)
        lay.addSpacing(8)
        lay.addWidget(self.capture_button, 0, Qt.AlignmentFlag.AlignHCenter)
        lay.addWidget(self.hint_label, 0, Qt.AlignmentFlag.AlignHCenter)
        lay.addStretch(1)
        return page

    def _build_toolbar(self) -> None:
        tb = QToolBar("Edición")
        tb.setMovable(False)
        tb.setFloatable(False)
        tb.setIconSize(QSize(icons.ICON_SIZE, icons.ICON_SIZE))
        tb.setContextMenuPolicy(Qt.ContextMenuPolicy.PreventContextMenu)
        self.toolbar = tb
        self.addToolBar(tb)

        # [herramienta]
        self.act_pen = QAction(icons.pencil(), "Lápiz", self, checkable=True, checked=True)
        self.act_pen.setShortcut(QKeySequence("P"))
        self.act_pen.setToolTip("Lápiz (P)")
        self.act_pen.triggered.connect(lambda: self.act_pen.setChecked(True))  # única herramienta
        tb.addAction(self.act_pen)
        tb.addSeparator()

        # [colores]
        self.color_group = QActionGroup(self)
        self.color_group.setExclusive(True)
        self.color_actions: list[QAction] = []
        self._swatch_holders: dict[QAction, QAction] = {}
        for name, hexcolor in PALETTE:
            act = self._make_swatch_action(QColor(hexcolor), name)
            self.color_actions.append(act)
        # swatch del color personalizado: visible sólo cuando está en uso
        self.act_custom_swatch = self._make_swatch_action(QColor(theme.TEXT), "Personalizado")
        self._set_custom_swatch_visible(False)
        self.act_custom_color = QAction(icons.palette(), "Color…", self)
        self.act_custom_color.setToolTip("Color personalizado…")
        self.act_custom_color.triggered.connect(self.choose_custom_color)
        tb.addAction(self.act_custom_color)
        tb.addSeparator()

        # [grosor]
        self.width_icon = QLabel()
        self.width_icon.setPixmap(icons.thickness().pixmap(icons.ICON_SIZE, icons.ICON_SIZE))
        self.width_icon.setToolTip("Grosor del trazo")
        tb.addWidget(self.width_icon)
        self.width_spin = QSpinBox()
        self.width_spin.setRange(1, 50)
        self.width_spin.setSuffix(" px")
        self.width_spin.setFixedWidth(72)
        self.width_spin.setToolTip("Grosor del trazo (px)")
        self.width_spin.setValue(self.canvas.pen_width)
        self.width_spin.valueChanged.connect(self.canvas.set_pen_width)
        tb.addWidget(self.width_spin)
        tb.addSeparator()

        # [deshacer]
        self.act_undo = self._action(icons.undo(), "Deshacer", "Deshacer (Ctrl+Z)", QKeySequence.StandardKey.Undo, self.undo)
        tb.addAction(self.act_undo)

        spacer = QWidget()
        spacer.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Preferred)
        tb.addWidget(spacer)

        # [acciones]
        self.act_copy = self._action(icons.copy(), "Copiar", "Copiar imagen (Ctrl+C)", QKeySequence.StandardKey.Copy, self.copy_image)
        self.act_paste = self._action(icons.paste(), "Pegar", "Pegar imagen (Ctrl+V)", QKeySequence.StandardKey.Paste, self.paste_image)
        self.act_new = self._action(icons.capture(theme.WHITE), "Nueva captura", "Nueva captura (Ctrl+N)", QKeySequence("Ctrl+N"), self.start_capture)
        for act in (self.act_copy, self.act_paste, self.act_new):
            tb.addAction(act)
        new_button = tb.widgetForAction(self.act_new)
        new_button.setObjectName("primaryAction")
        new_button.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextBesideIcon)
        for act in (self.act_pen, self.act_undo, self.act_copy, self.act_paste, self.act_new):
            self.addAction(act)  # atajos activos aunque el foco esté en el lienzo
        self.set_color(self.canvas.pen_color)

    def _action(self, icon, text, tooltip, shortcut, slot) -> QAction:
        act = QAction(icon, text, self)
        act.setShortcut(shortcut)
        act.setToolTip(tooltip)
        act.triggered.connect(slot)
        return act

    def _make_swatch_action(self, color: QColor, name: str) -> QAction:
        act = QAction(icons.swatch(color), name, self, checkable=True)
        act.setToolTip(name)
        act.setData(QColor(color))
        act.triggered.connect(lambda _=False, a=act: self.set_color(a.data()))
        self.color_group.addAction(act)
        button = QToolButton()
        button.setObjectName("swatch")
        button.setDefaultAction(act)
        button.setIconSize(QSize(icons.SWATCH_BOX, icons.SWATCH_BOX))
        button.setAutoRaise(True)
        self._swatch_holders[act] = self.toolbar.addWidget(button)
        return act

    def _set_custom_swatch_visible(self, visible: bool) -> None:
        self.act_custom_swatch.setVisible(visible)
        self._swatch_holders[self.act_custom_swatch].setVisible(visible)

    def _build_statusbar(self) -> None:
        sb = self.statusBar()
        sb.setSizeGripEnabled(False)
        self.size_label = QLabel()
        self.size_label.setObjectName("sizeLabel")
        sb.addPermanentWidget(self.size_label)

    def paintEvent(self, event: QPaintEvent) -> None:
        """Marco propio: 1px acento exterior + 1px borde sutil interior."""
        super().paintEvent(event)
        p = QPainter(self)
        r = QRectF(self.rect())
        p.setPen(QPen(QColor(theme.FRAME), 1))
        p.drawRect(r.adjusted(0.5, 0.5, -0.5, -0.5))
        p.setPen(QPen(QColor(theme.BORDER), 1))
        p.drawRect(r.adjusted(1.5, 1.5, -1.5, -1.5))
        p.end()

    # --- estados -----------------------------------------------------------
    def show_start(self) -> None:
        """AC-1: sólo el botón Capturar."""
        self.stack.setCurrentIndex(0)
        self.toolbar.hide()
        self.statusBar().hide()
        for act in (self.act_pen, self.act_undo, self.act_copy, self.act_paste, self.act_new):
            act.setEnabled(False)
        self.capture_button.setEnabled(True)
        self.resize(START_SIZE)

    def show_editor(self) -> None:
        self.stack.setCurrentIndex(1)
        self.toolbar.show()
        self.statusBar().show()
        for act in (self.act_pen, self.act_paste, self.act_new):
            act.setEnabled(True)
        self._update_actions()
        self._resize_for_image()

    @property
    def in_editor(self) -> bool:
        return self.stack.currentIndex() == 1

    def _resize_for_image(self) -> None:
        screen = self.screen()
        img = self.canvas.image()
        if screen is None or img.isNull():
            return
        avail = screen.availableGeometry()
        margin = 2 * (self.canvas.margin + theme.FRAME_WIDTH)
        extra_h = self.toolbar.sizeHint().height() + self.statusBar().sizeHint().height() + margin
        w = min(max(img.width() + margin, self.toolbar.sizeHint().width() + 2 * theme.FRAME_WIDTH, 640), int(avail.width() * 0.9))
        h = min(max(img.height() + extra_h, 400), int(avail.height() * 0.9))
        self.resize(w, h)

    def _update_actions(self) -> None:
        has = self.canvas.has_image()
        self.act_copy.setEnabled(has and self.in_editor)
        self.act_undo.setEnabled(self.canvas.can_undo and self.in_editor)
        img = self.canvas.image()
        self.size_label.setText("" if img.isNull() else f"{img.width()} × {img.height()} px")

    # --- captura -----------------------------------------------------------
    # El primer Screenshot no interactivo de una app_id en GNOME requiere un diálogo
    # de acceso que sólo se muestra si la app tiene el foco: se pide con la ventana
    # visible y activa, se recuerda en QSettings y luego se captura con ella oculta.
    @property
    def portal_authorized(self) -> bool:
        return self._settings.value(AUTHORIZED_KEY, False, type=bool)

    def _set_portal_authorized(self, value: bool) -> None:
        if value:
            self._settings.setValue(AUTHORIZED_KEY, True)
        else:
            self._settings.remove(AUTHORIZED_KEY)
        self._settings.sync()

    def start_capture(self) -> None:
        """Acción del usuario (botón Capturar / Nueva captura)."""
        if self._capturer.busy or self._overlay is not None or self._phase != "idle":
            return
        self._retried = False
        self._begin_capture()

    def _begin_capture(self) -> None:
        if self._capturer.uses_portal() and not self.portal_authorized:
            self._request_authorization()
        else:
            self._hide_and_capture()

    def _request_authorization(self) -> None:
        """Muestra la ventana y espera (sin bloquear) a que esté expuesta y activa.

        GNOME sólo muestra el diálogo de acceso a la app enfocada y puede negar el
        foco a una ventana que reaparece; por eso no se llama al portal hasta
        comprobarlo (el primer sondeo también deja pintar AUTHORIZE_MESSAGE).
        """
        self._phase = "authorizing"
        self._reappear()
        self._show_info(AUTHORIZE_MESSAGE)
        self._focus_clock.start()
        self._focus_timer.start()

    def window_ready_for_portal(self) -> bool:
        handle = self.windowHandle()
        return handle is not None and handle.isExposed() and self.isActiveWindow()

    def _check_focus_for_authorization(self) -> None:
        if self._phase != "authorizing":
            self._focus_timer.stop()
            return
        if self.window_ready_for_portal():
            self._focus_timer.stop()
            self._capturer.authorize()
        elif self._focus_clock.elapsed() >= FOCUS_TIMEOUT_MS:
            # sin foco: no llamar al portal; el próximo clic del usuario da el foco
            self._focus_timer.stop()
            self._phase = "idle"
            self._set_portal_authorized(False)
            self._show_info(NEED_FOCUS_MESSAGE)

    def _on_authorized(self) -> None:
        self._set_portal_authorized(True)
        self._clear_info()
        self._hide_and_capture()

    def _hide_and_capture(self) -> None:
        self._phase = "capturing"
        self.hide()
        QTimer.singleShot(HIDE_DELAY_MS, self._capturer.start)

    def _show_info(self, text: str) -> None:
        if self.in_editor:
            self.statusBar().showMessage(text)
        else:
            self.hint_label.setText(text)

    def _clear_info(self) -> None:
        self.hint_label.setText(HINT_TEXT)
        if self.statusBar().currentMessage() == AUTHORIZE_MESSAGE:
            self.statusBar().clearMessage()

    def _on_captured(self, image: QImage) -> None:
        self._phase = "idle"
        self._overlay = SelectionOverlay(image)
        self._overlay.selected.connect(self._on_region_selected)
        self._overlay.cancelled.connect(self._on_selection_cancelled)
        self._overlay.start()

    def _on_region_selected(self, image: QImage) -> None:
        self._overlay = None
        self.load_image(image)
        self.statusBar().showMessage("Captura lista", 3000)
        self._reappear()

    def _on_selection_cancelled(self) -> None:
        self._overlay = None
        self._reappear()

    def _on_capture_failed(self, message: str) -> None:
        phase, self._phase = self._phase, "idle"
        self._clear_info()
        code = getattr(self._capturer, "last_code", None)
        if code is not None and code != 0 and self._capturer.uses_portal():
            if code == 1:
                # denegado por el usuario: sin reintento automático
                self._set_portal_authorized(False)
                message = DENIED_MESSAGE
            elif phase == "capturing" and not self._retried:
                # el permiso pudo revocarse: reautorizar y reintentar UNA vez
                self._set_portal_authorized(False)
                self._retried = True
                self._begin_capture()
                return
            else:
                self._set_portal_authorized(False)
                message = f"El portal no pudo capturar la pantalla (código {code})."
        self._reappear()
        QMessageBox.warning(self, "imageTacker", message)

    def _reappear(self) -> None:
        self.show()
        self.raise_()
        self.activateWindow()

    def closeEvent(self, event) -> None:
        self._focus_timer.stop()
        if self._overlay is not None:
            overlay, self._overlay = self._overlay, None
            overlay.blockSignals(True)  # no reaparecer: la app está terminando
            overlay.close()
        super().closeEvent(event)
        QApplication.quit()

    # --- edición -----------------------------------------------------------
    def load_image(self, image: QImage) -> None:
        self.canvas.set_image(image)
        self.show_editor()

    def set_color(self, color: QColor) -> None:
        """Fija el color del lápiz y marca su swatch (predefinido o personalizado)."""
        color = QColor(color)
        if not color.isValid():
            return
        self.canvas.set_pen_color(color)
        for act in self.color_actions:
            if QColor(act.data()).rgb() == color.rgb():
                act.setChecked(True)
                self._set_custom_swatch_visible(False)
                return
        self.act_custom_swatch.setData(color)
        self.act_custom_swatch.setIcon(icons.swatch(color))
        self.act_custom_swatch.setToolTip(f"Personalizado {color.name().upper()}")
        self._set_custom_swatch_visible(True)
        self.act_custom_swatch.setChecked(True)

    def checked_color_actions(self) -> list[QAction]:
        return [a for a in (*self.color_actions, self.act_custom_swatch) if a.isChecked()]

    def choose_custom_color(self) -> None:
        color = QColorDialog.getColor(self.canvas.pen_color, self, "Elegir color")
        if color.isValid():
            self.set_color(color)

    def undo(self) -> None:
        if not self.canvas.undo():
            self.statusBar().showMessage("Nada que deshacer", 2000)

    def copy_image(self) -> None:
        if not self.canvas.has_image():
            return
        QApplication.clipboard().setImage(self.canvas.image())
        self.statusBar().showMessage(COPIED_MESSAGE, 3000)

    def paste_image(self) -> None:
        image = QApplication.clipboard().image()
        if image.isNull():
            self.statusBar().showMessage("El portapapeles no contiene una imagen", 3000)
            return
        self.load_image(image)
        self.statusBar().showMessage("Imagen pegada", 3000)
