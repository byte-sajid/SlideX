"""System tray integration: quick access while the window is hidden."""

from __future__ import annotations

from PyQt6.QtCore import QObject, QTimer
from PyQt6.QtGui import QAction
from PyQt6.QtWidgets import QMenu, QSystemTrayIcon

from .. import APP_NAME
from ..core.controller import Controller
from .icons import app_icon
from .main_window import MainWindow


class SlideBeamTray(QSystemTrayIcon):
    def __init__(self, window: MainWindow, controller: Controller, on_quit, parent: QObject | None = None) -> None:
        super().__init__(app_icon(), parent)
        self._window = window
        self._controller = controller
        self._on_quit = on_quit
        self.setToolTip(f"{APP_NAME} — waiting for phone")
        self._build_menu()
        self.activated.connect(self._on_activated)
        controller.clients_changed.connect(self._refresh_tooltip)
        controller.state_changed.connect(self._refresh_tooltip)
        self._refresh_tooltip()

    def _build_menu(self) -> None:
        menu = QMenu()
        self._open_action = QAction("Open SlideBeam", menu)
        self._open_action.triggered.connect(self._show_window)
        menu.addAction(self._open_action)
        menu.addSeparator()

        self._laser_action = QAction("Test laser dot", menu)
        self._laser_action.triggered.connect(self._test_laser)
        menu.addAction(self._laser_action)

        self._token_action = QAction("Regenerate session token", menu)
        self._token_action.triggered.connect(self._regenerate)
        menu.addAction(self._token_action)
        menu.addSeparator()

        self._quit_action = QAction("Quit", menu)
        self._quit_action.triggered.connect(self._quit)
        menu.addAction(self._quit_action)
        self.setContextMenu(menu)

    def _on_activated(self, reason: QSystemTrayIcon.ActivationReason) -> None:
        if reason in (
            QSystemTrayIcon.ActivationReason.Trigger,
            QSystemTrayIcon.ActivationReason.DoubleClick,
        ):
            self._show_window()

    def _show_window(self) -> None:
        self._window.showNormal()
        self._window.raise_()
        self._window.activateWindow()

    def _test_laser(self) -> None:
        self._controller.execute("laser_on", "tray")
        QTimer.singleShot(2500, lambda: self._controller.execute("laser_off", "tray"))

    def _regenerate(self) -> None:
        self._show_window()
        self._window.prompt_regenerate_token()

    def _quit(self) -> None:
        self.hide()
        self._on_quit()

    def _refresh_tooltip(self) -> None:
        clients = self._controller.registry.all()
        if clients:
            names = ", ".join(client.display_name for client in clients)
            self.setToolTip(f"{APP_NAME} — connected: {names}")
        else:
            self.setToolTip(f"{APP_NAME} — waiting for phone")
