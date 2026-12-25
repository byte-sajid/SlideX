"""Main pairing window: QR code, network selection, token and activity log."""

from __future__ import annotations

import logging
import threading
from pathlib import Path

from PyQt6.QtCore import Qt, QTimer, QUrl, pyqtSignal
from PyQt6.QtGui import QColor, QDesktopServices, QGuiApplication
from PyQt6.QtWidgets import (
    QBoxLayout,
    QCheckBox,
    QColorDialog,
    QComboBox,
    QDoubleSpinBox,
    QFormLayout,
    QFileDialog,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QMainWindow,
    QMessageBox,
    QPlainTextEdit,
    QPushButton,
    QScrollArea,
    QSizePolicy,
    QSpinBox,
    QTabWidget,
    QVBoxLayout,
    QWidget,
)

from .. import __version__
from ..config import PRESENTATION_KEYS, Config
from ..core.controller import Controller
from ..net.netinfo import snapshot
from ..net.protocol import build_pairing_uri
from .icons import app_icon
from .permissions import accessibility_trusted, open_accessibility_settings
from .qr import save_qr_png
from .qr_view import MAX_SIDE_PX, MIN_SIDE_PX, QrView

log = logging.getLogger(__name__)

REFRESH_MS = 1000
INTERFACE_REFRESH_MS = 3000
PERMISSION_POLL_MS = 2000
MAX_LOG_LINES = 300
#: Below this content width the two-column body is replaced by one column.
STACK_BELOW_PX = 560
COMPACT_BELOW_PX = 760
SHORT_WINDOW_PX = 700


def startup_geometry(min_w: int = 680, min_h: int = 520, w: int = 980, h: int = 700) -> tuple[int, int, int, int]:
    """Window minimum and initial size that fit the screen the app opens on.

    Keep the launch window within the available work area and prefer a compact
    stacked layout on short displays so the Remote page opens without scrolling.
    """
    screen = QGuiApplication.primaryScreen()
    if screen is None:  # pragma: no cover - no display
        return min_w, min_h, w, h
    available = screen.availableGeometry()
    low_w = max(520, min(min_w, available.width() - 32))
    low_h = max(420, min(min_h, available.height() - 48))
    start_w = max(low_w, min(w, available.width() - 32))
    start_h = max(low_h, min(h, available.height() - 48))
    return low_w, low_h, start_w, start_h


class MainWindow(QMainWindow):
    #: Result of a background interface scan: ``list[(label, ip)]``. Emitted
    #: from the worker thread and delivered to ``_apply_interfaces`` by Qt's
    #: queued connection, so the GUI thread never waits on ipconfig/psutil.
    interfaces_ready = pyqtSignal(object)
    update_result = pyqtSignal(object)

    def __init__(self, controller: Controller, config: Config, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.controller = controller
        self.config = config
        self._reveal_token = False
        self._interfaces: list[tuple[str, str]] = []  # (label, ip)
        self._closing = False
        self._tray_available = False
        self._scan_busy = False
        self._permission_dismissed = False
        self._screen_names: list[str] = []
        self.overlay = None

        self.setWindowTitle("Presentation Remote")
        self.setWindowIcon(app_icon())
        low_w, low_h, start_w, start_h = startup_geometry()
        self.setMinimumSize(low_w, low_h)
        self.resize(start_w, start_h)

        self._build_ui()
        self._connect_signals()
        self.update_result.connect(self._show_update_result)
        self.interfaces_ready.connect(self._apply_interfaces)
        # First scan is synchronous so the QR code is correct before the window
        # is shown; it happens once, before the event loop, so nothing can stall.
        self._apply_interfaces(self._scan_entries())
        self._refresh_qr()
        self._refresh_state()

        self._timer = QTimer(self)
        self._timer.setInterval(REFRESH_MS)
        self._timer.timeout.connect(self._on_tick)
        self._timer.start()

        self._iface_timer = QTimer(self)
        self._iface_timer.setInterval(INTERFACE_REFRESH_MS)
        self._iface_timer.timeout.connect(self._refresh_interfaces)
        self._iface_timer.start()

        self._append_log(f"Pairing token: {self.controller.tokens.masked()}", "info")
        self._append_log(f"Input backend: {self.controller.backend.describe()}", "info")

    # -- construction ---------------------------------------------------------
    def _build_ui(self) -> None:
        central = QWidget()
        central.setObjectName("central")
        root = QVBoxLayout(central)
        self._root_layout = root
        root.setContentsMargins(12, 8, 12, 6)
        root.setSpacing(4)

        root.addLayout(self._build_header())

        self._permission_banner = self._build_permission_banner()
        root.addWidget(self._permission_banner)

        self._permission_timer = QTimer(self)
        self._permission_timer.setInterval(PERMISSION_POLL_MS)
        self._permission_timer.timeout.connect(self._refresh_permission_banner)
        self._refresh_permission_banner()

        self._pages = QTabWidget()
        self._pages.setDocumentMode(True)
        self._pages.setObjectName("mainPages")
        main_page = QWidget()
        main_layout = QVBoxLayout(main_page)
        main_layout.setContentsMargins(0, 2, 0, 0)
        main_layout.setSpacing(4)
        self._body = QBoxLayout(QBoxLayout.Direction.LeftToRight)
        self._body.setSpacing(10)
        self._pair_card = self._build_pair_card()
        self._side_column = self._build_side_column()
        self._body.addWidget(self._pair_card, 5)
        self._body.addWidget(self._side_column, 4)
        self._stacked = False
        main_layout.addLayout(self._body, 1)
        self._footer = self._build_footer()
        main_layout.addWidget(self._footer)
        self._pages.addTab(main_page, "Remote")
        self._pages.addTab(self._build_settings_page(), "Settings")
        self._pages.currentChanged.connect(self._on_page_changed)
        root.addWidget(self._pages, 1)

        # A scroll area is retained only as a safety net for unusually small
        # user-resized windows; the default Remote page is sized to fit.
        scroll = QScrollArea(self)
        scroll.setObjectName("rootScroll")
        scroll.setWidget(central)
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.Shape.NoFrame)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAsNeeded)
        scroll.viewport().setAutoFillBackground(False)
        self.setCentralWidget(scroll)

    def _build_header(self) -> QHBoxLayout:
        header = QHBoxLayout()
        title_box = QVBoxLayout()
        title_box.setSpacing(2)
        title = QLabel("SlideX")
        title.setObjectName("title")
        subtitle = QLabel("Point your phone at the QR code — no app store account, no cloud.")
        subtitle.setObjectName("subtitle")
        title_box.addWidget(title)
        title_box.addWidget(subtitle)
        header.addLayout(title_box)
        header.addStretch(1)

        self.status_pill = QLabel("Waiting for phone")
        self.status_pill.setObjectName("pillIdle")
        self.status_pill.setAlignment(Qt.AlignmentFlag.AlignCenter)
        header.addWidget(self.status_pill, 0, Qt.AlignmentFlag.AlignVCenter)
        return header

    def _build_permission_banner(self) -> QFrame:
        """macOS-only warning shown until Accessibility is granted."""
        banner = QFrame()
        banner.setObjectName("permissionBanner")
        banner.setVisible(False)
        layout = QHBoxLayout(banner)
        layout.setContentsMargins(16, 12, 14, 12)
        layout.setSpacing(12)

        text = QLabel(
            "macOS blocks synthetic key presses until SlideX is allowed in "
            "System Settings → Privacy & Security → Accessibility. The laser and "
            "pairing already work; slide keys start as soon as you tick SlideX."
        )
        text.setWordWrap(True)
        text.setObjectName("bannerText")
        layout.addWidget(text, 1)

        open_btn = QPushButton("Open settings")
        open_btn.clicked.connect(open_accessibility_settings)
        self._permission_open_btn = open_btn
        layout.addWidget(open_btn, 0, Qt.AlignmentFlag.AlignVCenter)

        dismiss_btn = QPushButton("Dismiss")
        dismiss_btn.clicked.connect(self._dismiss_permission_banner)
        self._permission_dismiss_btn = dismiss_btn
        layout.addWidget(dismiss_btn, 0, Qt.AlignmentFlag.AlignVCenter)
        return banner

    def _refresh_permission_banner(self) -> None:
        granted = accessibility_trusted()
        if granted is None or granted or self._permission_dismissed:
            self._permission_banner.setVisible(False)
            self._permission_timer.stop()
            return
        self._permission_banner.setVisible(True)
        if not self._permission_timer.isActive():
            self._permission_timer.start()

    def _dismiss_permission_banner(self) -> None:
        self._permission_dismissed = True
        self._permission_banner.setVisible(False)
        self._permission_timer.stop()
        self._append_log(
            "Accessibility permission not granted — slide keys will be ignored by macOS.",
            "warn",
        )

    def _build_pair_card(self) -> QFrame:
        card = QFrame()
        card.setObjectName("card")
        layout = QVBoxLayout(card)
        layout.setContentsMargins(16, 14, 16, 14)
        layout.setSpacing(8)

        heading = QLabel("Connect a phone")
        heading.setObjectName("sectionTitle")
        layout.addWidget(heading)

        self.qr_frame = QFrame()
        self.qr_frame.setObjectName("qrFrame")
        self.qr_frame.setMaximumSize(MAX_SIDE_PX + 22, MAX_SIDE_PX + 22)
        self.qr_frame.setMinimumSize(178, 178)
        qr_layout = QVBoxLayout(self.qr_frame)
        qr_layout.setContentsMargins(10, 10, 10, 10)
        self.qr_view = QrView()
        self.qr_view.setToolTip("Scan with the SlideX Android app")
        self.qr_label = self.qr_view  # kept for backwards-compatible references
        qr_layout.addWidget(self.qr_view)
        self.qr_row = QHBoxLayout()
        self.qr_row.addStretch(1)
        self.qr_row.addWidget(self.qr_frame, 0, Qt.AlignmentFlag.AlignCenter)
        self.qr_row.addStretch(1)
        self.qr_row.setContentsMargins(0, 0, 0, 0)
        layout.addLayout(self.qr_row, 1)

        self.uri_label = QLabel("slidex://…")
        self.uri_label.setObjectName("uri")
        self.uri_label.setWordWrap(True)
        self.uri_label.setTextFormat(Qt.TextFormat.PlainText)
        self.uri_label.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        self.uri_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        layout.addWidget(self.uri_label)

        network_row = QHBoxLayout()
        network_label = QLabel("Network")
        network_label.setObjectName("muted")
        self.net_combo = QComboBox()
        self.net_combo.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        # Never let a long interface label dictate the window's minimum width.
        self.net_combo.setSizeAdjustPolicy(
            QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon
        )
        self.net_combo.setMinimumContentsLength(12)
        self.net_combo.setToolTip(
            "Address the phone will connect to.\n"
            "Hotspot addresses are listed first so a tethered PC works even when the "
            "venue Wi-Fi blocks device-to-device traffic."
        )
        self.refresh_btn = QPushButton("Refresh")
        self.refresh_btn.setToolTip("Re-scan network interfaces")
        network_row.addWidget(network_label)
        network_row.addWidget(self.net_combo, 1)
        network_row.addWidget(self.refresh_btn)
        layout.addLayout(network_row)

        ports_row = QHBoxLayout()
        self.ports_label = QLabel(
            f"TCP {self.config.tcp_port} · UDP {self.config.udp_port} · heartbeat 2 s"
        )
        self.ports_label.setObjectName("hint")
        ports_row.addWidget(self.ports_label)
        ports_row.addStretch(1)
        layout.addLayout(ports_row)

        token_row = QHBoxLayout()
        token_caption = QLabel("Session token")
        token_caption.setObjectName("muted")
        self.token_label = QLabel()
        self.token_label.setObjectName("token")
        self.reveal_btn = QPushButton("Reveal")
        self.reveal_btn.setFixedWidth(78)
        self.regen_btn = QPushButton("Regenerate")
        token_row.addWidget(token_caption)
        token_row.addWidget(self.token_label)
        token_row.addStretch(1)
        token_row.addWidget(self.reveal_btn)
        token_row.addWidget(self.regen_btn)
        layout.addLayout(token_row)

        action_row = QHBoxLayout()
        self.copy_btn = QPushButton("Copy pairing link")
        self.copy_btn.setObjectName("primary")
        self.export_btn = QPushButton("Save QR…")
        action_row.addWidget(self.copy_btn)
        action_row.addWidget(self.export_btn)
        action_row.addStretch(1)
        layout.addLayout(action_row)

        self.pair_hint = QLabel(self._pair_hint_text())
        self.pair_hint.setObjectName("hint")
        self.pair_hint.setWordWrap(True)
        layout.addWidget(self.pair_hint)
        # No trailing stretch: all spare vertical space belongs to the QR row,
        # so the code grows first and only shrinks when the card is genuinely
        # too short (the scroll area then takes over).
        return card

    def _build_side_column(self) -> QWidget:
        column = QWidget()
        layout = QVBoxLayout(column)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(14)

        # Connection card
        conn_card = QFrame()
        conn_card.setObjectName("card")
        conn_layout = QVBoxLayout(conn_card)
        conn_layout.setContentsMargins(18, 16, 18, 16)
        conn_layout.setSpacing(8)
        conn_title = QLabel("CONNECTION")
        conn_title.setObjectName("sectionTitle")
        conn_layout.addWidget(conn_title)
        self.clients_label = QLabel("No remote connected")
        self.clients_label.setWordWrap(True)
        conn_layout.addWidget(self.clients_label)
        self.backend_label = QLabel()
        self.backend_label.setWordWrap(True)
        self.backend_label.setObjectName("hint")
        conn_layout.addWidget(self.backend_label)
        self.stats_label = QLabel("Motion: idle")
        self.stats_label.setObjectName("hint")
        self.stats_label.setWordWrap(True)
        conn_layout.addWidget(self.stats_label)

        backend_row = QHBoxLayout()
        self.recheck_btn = QPushButton("Re-check keyboard")
        self.recheck_btn.setToolTip("Probe pynput/ydotool/wtype again (e.g. after installing ydotool)")
        self.laser_test_btn = QPushButton("Test laser dot")
        backend_row.addWidget(self.recheck_btn)
        backend_row.addWidget(self.laser_test_btn)
        backend_row.addStretch(1)
        conn_layout.addLayout(backend_row)
        layout.addWidget(conn_card)

        # Activity card
        activity_card = QFrame()
        activity_card.setObjectName("card")
        activity_layout = QVBoxLayout(activity_card)
        activity_layout.setContentsMargins(18, 16, 18, 16)
        activity_layout.setSpacing(8)
        activity_title = QLabel("ACTIVITY")
        activity_title.setObjectName("sectionTitle")
        activity_layout.addWidget(activity_title)
        self.activity_view = QPlainTextEdit()
        self.activity_view.setReadOnly(True)
        self.activity_view.setMaximumBlockCount(MAX_LOG_LINES)
        self.activity_view.setMinimumHeight(88)
        self.activity_view.setPlaceholderText("Commands from the phone will appear here.")
        activity_layout.addWidget(self.activity_view, 1)
        layout.addWidget(activity_card, 1)

        # Help card
        help_card = QFrame()
        help_card.setObjectName("card")
        help_layout = QVBoxLayout(help_card)
        help_layout.setContentsMargins(18, 16, 18, 16)
        help_layout.setSpacing(6)
        help_title = QLabel("IF IT DOESN'T CONNECT")
        help_title.setObjectName("sectionTitle")
        help_layout.addWidget(help_title)
        tips = QLabel(
            "• Both devices must share a network. Venue Wi-Fi often blocks device-to-device "
            "traffic — turn on the phone hotspot and join the PC to it instead.\n"
            f"• Allow TCP {self.config.tcp_port} and UDP {self.config.udp_port} through your firewall.\n"
            "• Campus/office networks with AP isolation will silently drop the connection."
        )
        tips.setWordWrap(True)
        tips.setObjectName("hint")
        help_layout.addWidget(tips)
        # Troubleshooting stays available from the footer; keep the launch
        # screen focused on pairing and live connection state.

        return column

    def _build_settings_page(self) -> QWidget:
        page = QWidget()
        outer = QVBoxLayout(page)
        outer.setContentsMargins(0, 10, 0, 0)
        outer.setSpacing(10)
        presenter_card = QFrame()
        presenter_card.setObjectName("card")
        presenter = QVBoxLayout(presenter_card)
        presenter.setContentsMargins(16, 14, 16, 14)
        presenter.setSpacing(6)
        title = QLabel("Presenter settings")
        title.setObjectName("sectionTitle")
        presenter.addWidget(title)

        self.screen_combo = QComboBox()
        self.refresh_screen_choices()

        self.gain_spin = QDoubleSpinBox()
        self.gain_spin.setRange(100, 5000)
        self.gain_spin.setSingleStep(100)
        self.gain_spin.setSuffix(" px/rad")
        self.gain_spin.setValue(self.config.gain_px_per_rad)
        self.smoothing_spin = QDoubleSpinBox()
        self.smoothing_spin.setRange(0.05, 1.0)
        self.smoothing_spin.setSingleStep(0.05)
        self.smoothing_spin.setValue(self.config.smoothing)
        self.auto_hide_spin = QSpinBox()
        self.auto_hide_spin.setRange(100, 60000)
        self.auto_hide_spin.setSingleStep(100)
        self.auto_hide_spin.setSuffix(" ms")
        self.auto_hide_spin.setValue(self.config.auto_hide_laser_ms)
        self.invert_x_check = QCheckBox("Invert X")
        self.invert_x_check.setChecked(self.config.invert_x)
        self.invert_y_check = QCheckBox("Invert Y")
        self.invert_y_check.setChecked(self.config.invert_y)
        self._settings_grid = QGridLayout()
        self._settings_grid.setHorizontalSpacing(10)
        self._settings_grid.setVerticalSpacing(3)
        self._tuning_controls = [
            ("Laser screen", self.screen_combo),
            ("Pointer gain", self.gain_spin),
            ("Smoothing", self.smoothing_spin),
            ("Auto-hide", self.auto_hide_spin),
        ]
        presenter.addLayout(self._settings_grid)
        invert_row = QHBoxLayout()
        invert_row.addWidget(self.invert_x_check)
        invert_row.addWidget(self.invert_y_check)
        invert_row.addStretch(1)
        self.color_btn = QPushButton(f"Dot colour: {self.config.laser.color}")
        self.color_btn.setToolTip("Choose the pointer colour. The current saved colour opens selected.")
        invert_row.addWidget(self.color_btn)
        presenter.addLayout(invert_row)

        self.key_combos: dict[str, QComboBox] = {}
        self._key_grid = QGridLayout()
        self._key_grid.setHorizontalSpacing(10)
        self._key_grid.setVerticalSpacing(3)
        self._key_controls = []
        for action in ("next", "prev", "start", "exit", "black"):
            combo = QComboBox()
            combo.addItems(PRESENTATION_KEYS)
            combo.setCurrentText(self.config.remote_actions.get(action, "right"))
            combo.setToolTip(f"Key sent for remote action: {action}")
            self.key_combos[action] = combo
            self._key_controls.append((action.title(), combo))
        presenter.addLayout(self._key_grid)

        self.discovery_check = QCheckBox("Enable token-free network discovery")
        self.discovery_check.setChecked(self.config.discovery_enabled)
        self.discovery_check.setToolTip("Allow compatible phones on this network to find SlideX without scanning the QR code.")
        presenter.addWidget(self.discovery_check)
        self.settings_status = QLabel("Changes save automatically")
        self.settings_status.setObjectName("hint")
        presenter.addWidget(self.settings_status)
        self._populate_responsive_grids(4 if self.width() >= 900 else 2)
        outer.addWidget(presenter_card)
        outer.addStretch(1)
        return page

    def _build_footer(self) -> QWidget:
        footer = QWidget()
        layout = QHBoxLayout(footer)
        layout.setContentsMargins(2, 0, 2, 0)
        version = QLabel(f"v{__version__} · local network only")
        version.setObjectName("hint")
        self.local_ips_label = QLabel("")
        self.local_ips_label.setObjectName("hint")
        self.local_ips_label.setToolTip("Available addresses are listed in the Network selector.")
        self.docs_btn = QPushButton("Troubleshooting")
        self.docs_btn.setFlat(True)
        layout.addWidget(version)
        layout.addSpacing(12)
        layout.addWidget(self.local_ips_label)
        layout.addStretch(1)
        layout.addWidget(self.docs_btn)
        self.update_btn = QPushButton("Check for updates")
        self.update_btn.setFlat(True)
        layout.addWidget(self.update_btn)
        return footer

    # -- signals --------------------------------------------------------------
    def _connect_signals(self) -> None:
        self.controller.activity.connect(self._append_log)
        self.controller.clients_changed.connect(self._refresh_state)
        self.controller.state_changed.connect(self._refresh_state)
        self.controller.laser_changed.connect(lambda visible: self._refresh_state())
        self.controller.laser_settings_changed.connect(self._apply_laser_settings)
        self.controller.clients_changed.connect(self._send_settings_to_new_clients)

        self.net_combo.currentIndexChanged.connect(self._on_network_changed)
        self.copy_btn.clicked.connect(self._copy_uri)
        self.export_btn.clicked.connect(self._export_qr)
        self.reveal_btn.clicked.connect(self._toggle_reveal)
        self.regen_btn.clicked.connect(self._regenerate_token)
        self.refresh_btn.clicked.connect(self._refresh_interfaces)
        self.recheck_btn.clicked.connect(self._recheck_backend)
        self.laser_test_btn.clicked.connect(self._test_laser)
        self.docs_btn.clicked.connect(self._open_readme)
        self.update_btn.clicked.connect(self._check_updates)
        self.screen_combo.currentIndexChanged.connect(self._save_presenter_settings)
        self.gain_spin.valueChanged.connect(self._save_presenter_settings)
        self.smoothing_spin.valueChanged.connect(self._save_presenter_settings)
        self.auto_hide_spin.valueChanged.connect(self._save_presenter_settings)
        self.invert_x_check.toggled.connect(self._save_presenter_settings)
        self.invert_y_check.toggled.connect(self._save_presenter_settings)
        self.color_btn.clicked.connect(self._choose_laser_color)
        self.discovery_check.toggled.connect(self._save_presenter_settings)
        for combo in self.key_combos.values():
            combo.currentTextChanged.connect(self._save_presenter_settings)

    def _send_settings_to_new_clients(self) -> None:
        self.controller.push_remote_settings()

    def _apply_laser_settings(self, settings) -> None:
        self.config.laser = settings
        self.color_btn.setText(f"Dot colour: {settings.color}")
        self.color_btn.setStyleSheet(
            f"QPushButton {{ border-left: 5px solid {settings.color}; }}"
        )
        if self.overlay is not None:
            self.overlay.set_settings(settings)

    def set_overlay(self, overlay) -> None:
        self.overlay = overlay
        self.overlay.set_selected_screen(self.config.laser_screen)

    def refresh_screen_choices(self) -> None:
        if not hasattr(self, "screen_combo"):
            return
        current = self.config.laser_screen
        self.screen_combo.blockSignals(True)
        self.screen_combo.clear()
        self.screen_combo.addItem("All screens", "all")
        for screen in QGuiApplication.screens():
            name = screen.name()
            geometry = screen.geometry()
            self.screen_combo.addItem(f"{name} · {geometry.width()}×{geometry.height()}", name)
        index = self.screen_combo.findData(current)
        self.screen_combo.setCurrentIndex(max(0, index))
        self.screen_combo.blockSignals(False)

    def _save_presenter_settings(self, *_args) -> None:
        self.config.gain_px_per_rad = self.gain_spin.value()
        self.config.smoothing = self.smoothing_spin.value()
        self.config.auto_hide_laser_ms = self.auto_hide_spin.value()
        self.config.invert_x = self.invert_x_check.isChecked()
        self.config.invert_y = self.invert_y_check.isChecked()
        self.config.laser_screen = str(self.screen_combo.currentData() or "all")
        self.config.discovery_enabled = self.discovery_check.isChecked()
        self.config.remote_actions = {action: combo.currentText() for action, combo in self.key_combos.items()}
        self.controller.apply_config()
        self.controller.update_laser_settings(self.config.laser)
        self.controller.push_remote_settings()
        if hasattr(self, "overlay"):
            self.overlay.set_selected_screen(self.config.laser_screen)
            self.overlay.set_settings(self.config.laser)
        try:
            self.config.save()
            self.settings_status.setText("Saved to ~/.config/slidex/config.json")
        except OSError as exc:
            self.settings_status.setText(f"Save failed: {exc}")
        if self.config.discovery_enabled != self.controller._discovery_enabled_runtime:
            self.controller.restart_discovery()

    def _choose_laser_color(self) -> None:
        dialog = QColorDialog(self)
        dialog.setWindowTitle("Laser dot colour")
        dialog.setCurrentColor(QColor(self.config.laser.color))
        color = dialog.getColor()
        if not color.isValid():
            return
        self.config.laser.color = color.name().upper()
        self._apply_laser_settings(self.config.laser)
        self.controller.update_laser_settings(self.config.laser)
        try:
            self.config.save()
            self.settings_status.setText("Saved · laser colour updated")
        except OSError as exc:
            self.settings_status.setText(f"Save failed: {exc}")
        try:
            self.config.save()
        except OSError as exc:
            self.settings_status.setText(f"Save failed: {exc}")

    def _check_updates(self) -> None:
        self.update_btn.setEnabled(False)
        self.update_btn.setText("Checking…")
        threading.Thread(target=self._update_worker, daemon=True, name="slidex-update-check").start()

    def _update_worker(self) -> None:
        import json
        from urllib.request import Request, urlopen

        try:
            request = Request(
                "https://api.github.com/repos/byte-sajid/SlideX/releases/latest",
                headers={"Accept": "application/vnd.github+json", "User-Agent": "SlideX-update-checker"},
            )
            with urlopen(request, timeout=5) as response:
                release = json.loads(response.read(512_000).decode("utf-8"))
            tag = str(release.get("tag_name", "")).lstrip("v")
            url = str(release.get("html_url", "https://github.com/byte-sajid/SlideX/releases/latest"))
            self.update_result.emit((tag, url, None))
        except Exception as exc:
            self.update_result.emit(("", "", str(exc)))

    def _show_update_result(self, result: tuple[str, str, str | None]) -> None:
        tag, url, error = result
        self.update_btn.setEnabled(True)
        self.update_btn.setText("Check for updates")
        if error:
            QMessageBox.warning(self, "Update check failed", f"Could not check GitHub Releases.\n\n{error}")
            return
        from .. import __version__
        if self._version_key(tag) > self._version_key(__version__):
            answer = QMessageBox.question(
                self, "SlideX update available", f"SlideX {tag} is available (installed: {__version__}).\n\nOpen the release page?",
            )
            if answer == QMessageBox.StandardButton.Yes:
                QDesktopServices.openUrl(QUrl(url))
        else:
            QMessageBox.information(self, "SlideX is up to date", f"You have SlideX {__version__}, the latest release.")

    @staticmethod
    def _version_key(value: str) -> tuple[int, ...]:
        parts = value.split(".")
        try:
            return tuple(int(part) for part in parts)
        except ValueError:
            return (0,)

    # -- pairing --------------------------------------------------------------
    def _pair_hint_text(self) -> str:
        return (
            "Open SlideX Remote and scan this code. The token rotates on request and "
            "only devices that scanned it can send commands."
        )

    def _scan_entries(self) -> list[tuple[str, str]]:
        """Enumerate interfaces; safe to call from a worker thread."""
        try:
            ranked, _default = snapshot()
        except Exception as exc:  # pragma: no cover - defensive
            log.warning("interface scan failed: %s", exc)
            return []
        return [(iface.label, iface.ip) for iface in ranked]

    def _refresh_interfaces(self) -> None:
        """Start a background scan.

        Enumerating interfaces may run ``ipconfig`` (Windows fallback), which can
        block for seconds. Keeping it off the GUI thread means the 60 fps laser
        overlay keeps painting while the network list refreshes.
        """
        if self._scan_busy:
            return
        self._scan_busy = True
        threading.Thread(
            target=self._scan_interfaces,
            name="slidex-interface-scan",
            daemon=True,
        ).start()

    def _scan_interfaces(self) -> None:
        entries = self._scan_entries()
        try:
            self.interfaces_ready.emit(entries)
        except RuntimeError:  # pragma: no cover - window destroyed mid-scan
            pass

    def _apply_interfaces(self, entries: list[tuple[str, str]]) -> None:
        self._scan_busy = False
        self.refresh_screen_choices()
        if entries == self._interfaces:
            return
        previous_ip = self._selected_ip()
        previous_entries = self._interfaces
        self._interfaces = entries
        self.net_combo.blockSignals(True)
        self.net_combo.clear()
        for label, ip in entries:
            self.net_combo.addItem(label, ip)
        self.net_combo.blockSignals(False)

        target = self.config.preferred_ip or previous_ip
        index = 0
        if target:
            for position, (_label, ip) in enumerate(entries):
                if ip == target:
                    index = position
                    break
        if entries:
            self.net_combo.setCurrentIndex(index)
        self.local_ips_label.setText("Network ready" if entries else "No network")
        self._refresh_qr()

        new_ip = self._selected_ip()
        if previous_entries and new_ip and previous_ip and new_ip != previous_ip:
            log.warning("pairing address changed from %s to %s", previous_ip, new_ip)
            self._append_log(
                f"Network changed — pairing address is now {new_ip}. "
                "Phones still using the old address must scan the new QR code.",
                "warn",
            )
            self._refresh_state()

    def _selected_ip(self) -> str | None:
        data = self.net_combo.currentData()
        return str(data) if data else None

    def _current_uri(self) -> str | None:
        ip = self._selected_ip()
        if not ip:
            return None
        try:
            return build_pairing_uri(ip, self.config.tcp_port, self.config.udp_port, self.controller.tokens.token)
        except Exception as exc:  # pragma: no cover - invalid config corner
            log.error("cannot build pairing URI: %s", exc)
            return None

    def _refresh_qr(self) -> None:
        uri = self._current_uri()
        if uri is None:
            self.qr_view.set_uri("")
            self.uri_label.setText("No usable IPv4 interface — connect to Wi-Fi or start a hotspot")
            self.copy_btn.setEnabled(False)
            self.export_btn.setEnabled(False)
            return
        self.qr_view.set_uri(uri)
        self.uri_label.setText(uri)
        self.copy_btn.setEnabled(True)
        self.export_btn.setEnabled(True)
        self._refresh_token_label()

    def _refresh_token_label(self) -> None:
        token = self.controller.tokens.token
        self.token_label.setText(token if self._reveal_token else self.controller.tokens.masked())

    def _on_network_changed(self, _index: int) -> None:
        ip = self._selected_ip()
        if ip:
            self.config.preferred_ip = ip
            try:
                self.config.save()
            except OSError as exc:
                log.warning("could not persist preferred IP: %s", exc)
            self._append_log(f"Pairing address set to {ip}", "info")
        self._refresh_qr()

    def _copy_uri(self) -> None:
        uri = self._current_uri()
        if not uri:
            return
        QGuiApplication.clipboard().setText(uri)
        self._append_log("Pairing link copied to clipboard", "ok")

    def _export_qr(self) -> None:
        uri = self._current_uri()
        if not uri:
            return
        default = str(Path.home() / "SlideX-QR.png")
        path, _filter = QFileDialog.getSaveFileName(self, "Save pairing QR", default, "PNG image (*.png)")
        if not path:
            return
        try:
            save_qr_png(uri, path, 720)
        except OSError as exc:
            QMessageBox.warning(self, "Could not save QR", str(exc))
            return
        self._append_log(f"QR saved to {path}", "ok")

    def _toggle_reveal(self) -> None:
        self._reveal_token = not self._reveal_token
        self.reveal_btn.setText("Hide" if self._reveal_token else "Reveal")
        self._refresh_token_label()

    def _regenerate_token(self) -> None:
        answer = QMessageBox.question(
            self,
            "Regenerate session token?",
            "This disconnects every paired phone. You will need to scan the new QR code.",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.Cancel,
            QMessageBox.StandardButton.Cancel,
        )
        if answer != QMessageBox.StandardButton.Yes:
            return
        self.controller.rotate_token()
        self._refresh_token_label()
        self._refresh_qr()

    # -- responsive layout ----------------------------------------------------
    def _on_page_changed(self, _index: int) -> None:
        self._apply_responsive_layout()

    def resizeEvent(self, event) -> None:  # noqa: N802 - Qt naming
        super().resizeEvent(event)
        self._apply_responsive_layout()

    def showEvent(self, event) -> None:  # noqa: N802 - Qt naming
        super().showEvent(event)
        self._apply_responsive_layout()

    def _apply_responsive_layout(self) -> None:
        """Stack the two cards when the window is too narrow to show them side by side.

        Below roughly 900 px the side-by-side body needs a horizontal scrollbar
        and the right column gets clipped; a single column keeps the QR code and
        every control fully visible in a deliberate mini window.
        """
        width = self.centralWidget().viewport().width() if self.centralWidget() else self.width()
        height = self.height()
        # The Remote page no longer shares width with settings, so it can keep
        # its two-column scan-first layout at a smaller outer window size.
        remote_width = max(0, width - 32)
        stacked = remote_width < STACK_BELOW_PX
        compact = remote_width < COMPACT_BELOW_PX
        short = height < SHORT_WINDOW_PX
        self._stacked = stacked
        self._body.setDirection(
            QBoxLayout.Direction.TopToBottom if stacked else QBoxLayout.Direction.LeftToRight
        )
        # Keep the QR large enough to scan while avoiding a dominant block on
        # narrow windows. On short screens the scroll area remains the fallback.
        available_h = max(0, self.centralWidget().viewport().height())
        fit_qr_side = max(154, min(276, available_h - 320))
        qr_side = min(fit_qr_side, max(154, available_h - 408))
        if compact:
            qr_side = min(qr_side, 220)
        self.qr_frame.setMinimumSize(qr_side, qr_side)
        self.qr_frame.setMaximumSize(qr_side, qr_side)
        self.qr_row.setStretch(0, 1)
        self.qr_row.setStretch(2, 1)
        self._root_layout.setContentsMargins(
            12 if compact else 18 if stacked else 22,
            12 if compact else 16 if stacked else 18,
            12 if compact else 18 if stacked else 22,
            12 if compact else 14 if stacked else 16,
        )
        self._root_layout.setSpacing(10 if compact else 12 if stacked else 14)
        self._footer.setVisible(not compact)
        self._body.setSpacing(10 if compact else 14 if stacked else 16)
        self.activity_view.setMinimumHeight(64 if short else 88)
        self.activity_view.setMaximumHeight(100 if short else 132)
        if stacked:
            self.activity_view.setMaximumHeight(100 if short else 132)
        else:
            self.activity_view.setMaximumHeight(108 if short else 144)
        settings_width = width - 32
        self._populate_responsive_grids(
            4 if settings_width >= 900 else 2 if settings_width >= 560 else 1
        )
        if stacked:
            self._body.setStretch(0, 0)
            self._body.setStretch(1, 1)
        else:
            self._body.setStretch(0, 5)
            self._body.setStretch(1, 4)

    def _populate_responsive_grids(self, columns: int) -> None:
        """Place presenter controls in compact columns without horizontal clipping."""
        if not hasattr(self, "_settings_grid"):
            return
        for grid, controls in (
            (self._settings_grid, self._tuning_controls),
            (self._key_grid, self._key_controls),
        ):
            while grid.count():
                item = grid.takeAt(0)
                widget = item.widget()
                if widget is not None and widget not in [control for _, control in controls]:
                    widget.deleteLater()
            for index, (text, control) in enumerate(controls):
                row, col = divmod(index, columns)
                label = QLabel(text)
                label.setObjectName("muted")
                label.setBuddy(control)
                grid.addWidget(label, row * 2, col)
                grid.addWidget(control, row * 2 + 1, col)
            for col in range(columns):
                grid.setColumnStretch(col, 1)

    # -- state ----------------------------------------------------------------
    def _on_tick(self) -> None:
        self._refresh_state()

    def _refresh_state(self) -> None:
        clients = self.controller.registry.all()
        count = len(clients)
        self._refresh_token_label()
        if count:
            names = ", ".join(f"{client.display_name} ({client.ip})" for client in clients)
            self.clients_label.setText(
                f"<b>{count} remote{'s' if count != 1 else ''} connected</b><br>{names}"
            )
            self.status_pill.setText(f"Connected · {count}")
            self.status_pill.setObjectName("pillOk")
        else:
            self.clients_label.setText("No remote connected — scan the QR code on your phone.")
            self.status_pill.setText("Waiting for phone")
            self.status_pill.setObjectName("pillIdle")
        self.status_pill.style().unpolish(self.status_pill)
        self.status_pill.style().polish(self.status_pill)

        backend = self.controller.backend
        if backend.available:
            self.backend_label.setText(f"Keyboard: {backend.describe()}")
            self.backend_label.setStyleSheet("color: #8FA0AE;")
        else:
            self.backend_label.setText(backend.describe())
            self.backend_label.setStyleSheet("color: #FFB020;")

        counters = self.controller.udp.counters()
        if counters["received"]:
            age = counters["age_ms"]
            age_text = f"{age} ms ago" if isinstance(age, int) else "—"
            _last, lag_avg, _peak = self.controller.laser.latency_summary()
            lag_text = f" · lag {lag_avg:.0f} ms" if lag_avg else ""
            self.stats_label.setText(
                f"Motion: {counters['applied']} applied · {counters['received']} received · "
                f"last {age_text}{lag_text} · laser {'ON' if self.controller.laser.active else 'off'}"
            )
        else:
            self.stats_label.setText("Motion: idle")

        if not self._interfaces:
            self.status_pill.setText("No network")
            self.status_pill.setObjectName("pillWarn")
        self.status_pill.style().unpolish(self.status_pill)
        self.status_pill.style().polish(self.status_pill)

    def _recheck_backend(self) -> None:
        backend = self.controller.refresh_backend()
        if backend.available:
            self._append_log(f"Keyboard backend ready: {backend.describe()}", "ok")
        else:
            self._append_log(f"Still no keyboard backend: {backend.describe()}", "warn")
        self._refresh_state()

    def _test_laser(self) -> None:
        self.controller.execute("laser_on", "local")
        self._append_log("Laser test: dot should appear at screen centre for 2.5 s", "info")
        QTimer.singleShot(2500, lambda: self.controller.execute("laser_off", "local"))

    def _open_readme(self) -> None:
        candidates = [
            Path(__file__).resolve().parents[3] / "README.md",
            Path.cwd() / "README.md",
        ]
        for candidate in candidates:
            if candidate.exists():
                QDesktopServices.openUrl(QUrl.fromLocalFile(str(candidate)))
                return
        QMessageBox.information(
            self,
            "Troubleshooting",
            "See README.md → Troubleshooting for firewall, hotspot and Wayland notes.",
        )

    # -- logging --------------------------------------------------------------
    def _append_log(self, message: str, level: str = "info") -> None:
        prefix = {"ok": "✓", "warn": "!", "error": "✕", "info": "·"}.get(level, "·")
        self.activity_view.appendPlainText(f"{prefix} {message}")
        self.activity_view.verticalScrollBar().setValue(self.activity_view.verticalScrollBar().maximum())

    # -- window behaviour -----------------------------------------------------
    def set_tray_available(self, available: bool) -> None:
        self._tray_available = available

    def show_window(self) -> None:
        self.showNormal()
        self.raise_()
        self.activateWindow()

    def prompt_regenerate_token(self) -> None:
        self._regenerate_token()

    def test_laser(self) -> None:
        self._test_laser()

    def closeEvent(self, event) -> None:  # noqa: N802 - Qt naming
        if self._tray_available and not self._closing:
            event.ignore()
            self.hide()
            self._append_log("Still running in the system tray", "info")
            return
        event.accept()

    def quit_now(self) -> None:
        self._closing = True
        self.close()
