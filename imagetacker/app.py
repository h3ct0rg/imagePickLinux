"""Punto de entrada de la aplicación."""

from __future__ import annotations

import sys

from PyQt6.QtWidgets import QApplication

from imagetacker import icons, theme
from imagetacker.mainwindow import MainWindow


def main(argv: list[str] | None = None) -> int:
    app = QApplication(sys.argv if argv is None else argv)
    app.setApplicationName("imageTacker")
    app.setDesktopFileName("imagetacker")
    theme.apply_theme(app)  # tema propio, independiente del sistema
    app.setWindowIcon(icons.app_icon())
    # la ventana principal se oculta durante la captura: la app sólo termina al
    # cerrar la MainWindow (MainWindow.closeEvent -> QApplication.quit)
    app.setQuitOnLastWindowClosed(False)
    window = MainWindow()
    window.show()
    return app.exec()
