"""Application bootstrap: wires the controller, overlay, window and tray."""

from __future__ import annotations

import logging
import sys

from PyQt6.QtWidgets import QApplication, QMessageBox, QSystemTrayIcon

from . import APP_NAME, APP_SLUG, __version__
from .config import Config
from .core.controller import Controller
from .ui.icons import app_icon
from .ui.laser_overlay import LaserOverlay, virtual_screen_bounds
from .ui.main_window import MainWindow
from .ui.styles import apply_dark_theme
from .ui.tray import SlideXTray

log = logging.getLogger(__name__)


class SlideXApp:
    """Owns the Qt application object and every long-lived widget/service."""

    def __init__(
        self,
        qapp: QApplication,
        config: Config,
        *,
        use_tray: bool = True,
        start_minimized: bool = False,
    ) -> None:
        self.qapp = qapp
        self.config = config
        self.use_tray = use_tray
        self.start_minimized = start_minimized
        self.controller: Controller | None = None
        self.overlay: LaserOverlay | None = None
        self.window: MainWindow | None = None
        self.tray: SlideXTray | None = None
        self._shutting_down = False

    # -- setup ----------------------------------------------------------------
    def _configure_qapp(self) -> None:
        self.qapp.setApplicationName(APP_NAME)
        self.qapp.setApplicationDisplayName(APP_NAME)
        self.qapp.setApplicationVersion(__version__)
        self.qapp.setOrganizationName(APP_NAME)
        self.qapp.setDesktopFileName(APP_SLUG)
        self.qapp.setWindowIcon(app_icon())
        self.qapp.setQuitOnLastWindowClosed(False)
        apply_dark_theme(self.qapp)

    def _start_services(self) -> bool:
        try:
            self.controller = Controller(self.config, bounds=virtual_screen_bounds())
            self.controller.start()
        except OSError as exc:
            log.error("could not start servers: %s", exc)
            QMessageBox.critical(
                None,
                f"{APP_NAME} could not start",
                "Another SlideX instance may already be running, or the ports are in use.\n\n"
                f"TCP {self.config.tcp_port} / UDP {self.config.udp_port}\n\n{exc}",
            )
            return False
        return True

    def _build_widgets(self) -> None:
        assert self.controller is not None
        self.overlay = LaserOverlay(self.controller.laser, self.config.laser)
        self.overlay.start()
        self.window = MainWindow(self.controller, self.config)
        self.window.set_overlay(self.overlay)

        self.qapp.screenAdded.connect(lambda _screen: self._relayout_screens())
        self.qapp.screenRemoved.connect(lambda _screen: self._relayout_screens())

        if self.use_tray and QSystemTrayIcon.isSystemTrayAvailable():
            self.tray = SlideXTray(self.window, self.controller, on_quit=self.request_quit, parent=self.qapp)
            self.tray.show()
            self.window.set_tray_available(True)
        else:
            self.window.set_tray_available(False)
            if self.use_tray:
                log.info("system tray unavailable; closing the window will quit")
        if self.start_minimized and self.tray is not None:
            self.window.hide()
        else:
            self.window.show()
            self.window.raise_()

    def _relayout_screens(self) -> None:
        if self.overlay is not None:
            self.overlay.sync_geometry()
        if self.controller is not None:
            self.controller.set_laser_bounds(virtual_screen_bounds())

    # -- lifecycle ------------------------------------------------------------
    def run(self) -> int:
        self._configure_qapp()
        if not self._start_services():
            return 1
        self._build_widgets()
        self.qapp.aboutToQuit.connect(self.shutdown)
        log.info(
            "%s %s ready on TCP %d / UDP %d",
            APP_NAME,
            __version__,
            self.config.tcp_port,
            self.config.udp_port,
        )
        return int(self.qapp.exec())

    def request_quit(self) -> None:
        self.shutdown()
        self.qapp.quit()

    def shutdown(self) -> None:
        if self._shutting_down:
            return
        self._shutting_down = True
        log.info("shutting down")
        if self.overlay is not None:
            self.overlay.shutdown()
        if self.tray is not None:
            self.tray.hide()
        if self.controller is not None:
            try:
                self.controller.stop()
            except Exception:  # pragma: no cover - defensive
                log.exception("error while stopping controller")
        if self.window is not None:
            self.window._closing = True  # noqa: SLF001 - bypass tray-hide on exit
            self.window.close()


def install_exception_hook(app: QApplication) -> None:
    """Log uncaught exceptions and keep the UI alive instead of dying silently."""

    def hook(exc_type, exc_value, exc_tb):  # type: ignore[no-untyped-def]
        if issubclass(exc_type, KeyboardInterrupt):
            sys.__excepthook__(exc_type, exc_value, exc_tb)
            return
        log.critical("uncaught exception", exc_info=(exc_type, exc_value, exc_tb))

    sys.excepthook = hook
