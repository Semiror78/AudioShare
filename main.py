"""
AudioShare — Minimalist Low-Latency Wi-Fi Audio Streamer for Windows (PyQt6).
Streams Windows system audio directly to mobile/desktop web browsers over Wi-Fi.
"""
import argparse
import ctypes
import os
import secrets
import sys
import tempfile
import webbrowser
from typing import Any, Dict, List, Optional

from PyQt6 import QtGui
from PyQt6.QtCore import QRegularExpression, QSize, Qt, QTimer, pyqtSignal, pyqtSlot
from PyQt6.QtGui import QRegularExpressionValidator
from PyQt6.QtWidgets import (
    QApplication,
    QComboBox,
    QFileDialog,
    QFrame,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMainWindow,
    QMenu,
    QMessageBox,
    QPushButton,
    QScrollArea,
    QSizePolicy,
    QSpinBox,
    QSystemTrayIcon,
    QVBoxLayout,
    QWidget,
)

from audio_capture import (
    MODE_PCM_MONO,
    MODE_PCM_STEREO,
    MODE_ULAW_STEREO,
    AudioLoopbackCapture,
    get_audio_output_devices,
)
from config import AppConfig
from i18n import SUPPORTED_LANGUAGES, TRANSLATIONS, tr
from network_utils import get_network_interfaces
from qr_generator import make_qr_pixmap
from server import AudioStreamServer
from ui_widgets import MinimalCheckBox, StereoVUMeter, create_app_icon, make_glyph_icon
from version import APP_AUTHOR_URL, APP_NAME, __version__, get_resource_path


def _safe_print(*args: Any) -> None:
    """Print safely even when sys.stdout is None in a windowed PyInstaller build."""
    if sys.stdout is not None:
        try:
            print(*args, flush=True)
        except Exception:
            pass


def _apply_dark_titlebar(widget: QWidget) -> None:
    """Enable Windows 10/11 dark window title bar when running on the Windows platform."""
    try:
        app = QApplication.instance()
        if not app or app.platformName().lower() != "windows":
            return
        if hasattr(ctypes, "windll") and hasattr(ctypes.windll, "dwmapi"):
            hwnd = int(widget.winId())
            val = ctypes.c_int(1)
            # DWMWA_USE_IMMERSIVE_DARK_MODE = 20 (Win 10 2004+ / Win 11), fallback 19
            res = ctypes.windll.dwmapi.DwmSetWindowAttribute(hwnd, 20, ctypes.byref(val), ctypes.sizeof(val))
            if res != 0:
                ctypes.windll.dwmapi.DwmSetWindowAttribute(hwnd, 19, ctypes.byref(val), ctypes.sizeof(val))
    except Exception:
        pass


class AudioShareApp(QMainWindow):
    vu_update_signal = pyqtSignal(float, float)
    listeners_update_signal = pyqtSignal(object, float)
    capture_error_signal = pyqtSignal(int, str)

    def __init__(self, config_path: Optional[str] = None):
        super().__init__()
        self.config = AppConfig(path=config_path)
        self.lang: str = str(self.config.get("language", "en"))

        self.capture: Optional[AudioLoopbackCapture] = None
        self.server: Optional[AudioStreamServer] = None
        self.is_streaming = False
        self.is_muted = False
        self.current_url = ""
        self.current_qr_url = ""
        self.current_qr_pixmap: Optional[QtGui.QPixmap] = None
        self.last_clients: List[Dict[str, str]] = []
        self.last_kbps: float = 0.0
        self.last_sample_rate: int = 48000
        self._explicit_quit = False
        self._tray_hint_shown = False

        self.idle_icon = create_app_icon(is_live=False)
        self.live_icon = create_app_icon(is_live=True)
        self.setWindowIcon(self.idle_icon)

        # Prebuild crisp monochrome glyph icons
        self._ico_play = make_glyph_icon("play", "#09090B", 15)
        self._ico_stop = make_glyph_icon("stop", "#FAFAFA", 15)
        self._ico_refresh = make_glyph_icon("refresh", "#D4D4D8", 15)
        self._ico_shuffle = make_glyph_icon("shuffle", "#D4D4D8", 15)
        self._ico_help = make_glyph_icon("help", "#D4D4D8", 15)
        self._ico_copy = make_glyph_icon("copy", "#D4D4D8", 14)
        self._ico_open = make_glyph_icon("open", "#D4D4D8", 14)
        self._ico_save = make_glyph_icon("save", "#D4D4D8", 14)
        self._ico_vol = make_glyph_icon("volume", "#D4D4D8", 14)
        self._ico_mute = make_glyph_icon("mute", "#F87171", 14)

        self.setMinimumSize(560, 560)
        self.resize(580, 640)

        self.vu_update_signal.connect(self._on_vu_update)
        self.listeners_update_signal.connect(self._on_listeners_update)
        self.capture_error_signal.connect(self._on_capture_error)

        self._init_ui()
        _apply_dark_titlebar(self)
        self._init_tray()
        self._load_devices(restore_saved=True)
        self._load_interfaces(restore_saved=True)
        self._apply_saved_settings()
        self._retranslate_ui()

    def _init_ui(self) -> None:
        self.setStyleSheet("""
            QMainWindow, QScrollArea, QWidget#scrollContent {
                background-color: #0A0A0B;
            }
            QWidget {
                color: #E4E4E7;
                font-family: 'Segoe UI', 'Microsoft YaHei UI', 'Yu Gothic UI', 'Malgun Gothic', Arial, sans-serif;
            }
            QFrame[card="true"] {
                background-color: #121214;
                border: 1px solid #222226;
                border-radius: 10px;
            }
            QLabel[sectionTitle="true"] {
                font-size: 10px;
                font-weight: 700;
                color: #71717A;
                text-transform: uppercase;
                letter-spacing: 0.9px;
            }
            QComboBox, QSpinBox, QLineEdit {
                background-color: #18181B;
                border: 1px solid #27272A;
                border-radius: 7px;
                padding: 6px 10px;
                font-size: 13px;
                color: #F4F4F5;
            }
            QComboBox:hover, QSpinBox:hover, QLineEdit:hover,
            QComboBox:focus, QSpinBox:focus, QLineEdit:focus {
                border-color: #52525B;
            }
            QComboBox:disabled, QSpinBox:disabled, QLineEdit:disabled {
                color: #71717A;
                background-color: #141416;
                border-color: #1E1E22;
            }
            QComboBox::drop-down {
                border: none;
                width: 24px;
            }
            QComboBox QAbstractItemView {
                background-color: #18181B;
                border: 1px solid #3F3F46;
                selection-background-color: #27272A;
                selection-color: #FAFAFA;
                color: #E4E4E7;
                outline: none;
            }
            QPushButton[toolBtn="true"] {
                background-color: #18181B;
                border: 1px solid #27272A;
                border-radius: 7px;
            }
            QPushButton[toolBtn="true"]:hover {
                background-color: #27272A;
                border-color: #52525B;
            }
            QPushButton[toolBtn="true"]:disabled {
                background-color: #141416;
                border-color: #1E1E22;
            }
            QPushButton[actionBtn="true"] {
                background-color: #18181B;
                border: 1px solid #27272A;
                color: #E4E4E7;
                font-size: 12px;
                font-weight: 600;
                border-radius: 7px;
                padding: 7px 11px;
            }
            QPushButton[actionBtn="true"]:hover {
                background-color: #27272A;
                border-color: #52525B;
                color: #FAFAFA;
            }
            QScrollBar:vertical {
                background: #0A0A0B;
                width: 6px;
                margin: 2px;
            }
            QScrollBar::handle:vertical {
                background: #27272A;
                border-radius: 3px;
                min-height: 24px;
            }
            QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {
                height: 0px;
            }
            QMessageBox, QDialog {
                background-color: #121214;
                color: #E4E4E7;
            }
            QMessageBox QLabel {
                color: #E4E4E7;
                background-color: transparent;
                font-size: 13px;
            }
            QMessageBox QDialogButtonBox {
                background-color: transparent;
            }
            QMessageBox QPushButton {
                background-color: #FAFAFA;
                color: #09090B;
                border: none;
                border-radius: 6px;
                padding: 6px 20px;
                min-width: 72px;
                font-size: 12px;
                font-weight: 700;
            }
            QMessageBox QPushButton:hover {
                background-color: #E4E4E7;
            }
            QToolTip {
                background-color: #18181B;
                color: #F4F4F5;
                border: 1px solid #323238;
                padding: 5px 8px;
                border-radius: 6px;
                font-size: 12px;
            }
        """)

        scroll = QScrollArea(self)
        scroll.setWidgetResizable(True)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        scroll.setFrameShape(QFrame.Shape.NoFrame)

        content = QWidget()
        content.setObjectName("scrollContent")
        scroll.setWidget(content)
        self.setCentralWidget(scroll)

        main_layout = QVBoxLayout(content)
        main_layout.setContentsMargins(18, 16, 18, 16)
        main_layout.setSpacing(12)

        # ---- Header ----
        header_row = QHBoxLayout()
        header_row.setSpacing(10)

        logo_label = QLabel()
        logo_label.setPixmap(self.idle_icon.pixmap(34, 34))
        header_row.addWidget(logo_label)

        title_col = QVBoxLayout()
        title_col.setSpacing(1)
        title_top = QHBoxLayout()
        title_top.setSpacing(6)
        self.title_label = QLabel(APP_NAME)
        self.title_label.setStyleSheet("font-size: 19px; font-weight: 700; color: #FAFAFA; letter-spacing: -0.3px;")
        self.version_badge = QLabel(f"v{__version__}")
        self.version_badge.setStyleSheet("""
            background-color: #18181B;
            color: #A1A1AA;
            font-family: Consolas, 'Cascadia Mono', monospace;
            font-size: 10px;
            font-weight: 600;
            padding: 2px 6px;
            border-radius: 5px;
            border: 1px solid #27272A;
        """)
        title_top.addWidget(self.title_label)
        title_top.addWidget(self.version_badge)
        title_top.addStretch()
        self.subtitle_label = QLabel()
        self.subtitle_label.setStyleSheet("font-size: 11px; color: #71717A;")
        title_col.addLayout(title_top)
        title_col.addWidget(self.subtitle_label)
        header_row.addLayout(title_col, stretch=1)

        self.lang_combo = QComboBox()
        self.lang_combo.setMinimumWidth(86)
        self.lang_combo.setMaximumWidth(106)
        for code, native_name in SUPPORTED_LANGUAGES:
            self.lang_combo.addItem(native_name, code)
        self.lang_combo.currentIndexChanged.connect(self._on_language_changed)
        header_row.addWidget(self.lang_combo)

        self.status_pill = QLabel()
        self.status_pill.setSizePolicy(QSizePolicy.Policy.Fixed, QSizePolicy.Policy.Fixed)
        self._set_status_pill("stopped")
        header_row.addWidget(self.status_pill)

        main_layout.addLayout(header_row)

        # ---- Audio Source & Quality Card ----
        audio_card = QFrame()
        audio_card.setProperty("card", True)
        audio_layout = QVBoxLayout(audio_card)
        audio_layout.setContentsMargins(14, 12, 14, 12)
        audio_layout.setSpacing(8)

        self.audio_section_lbl = QLabel()
        self.audio_section_lbl.setProperty("sectionTitle", True)
        audio_layout.addWidget(self.audio_section_lbl)

        self.dev_lbl = QLabel()
        self.dev_lbl.setStyleSheet("font-size: 12px; color: #A1A1AA;")
        audio_layout.addWidget(self.dev_lbl)

        dev_row = QHBoxLayout()
        dev_row.setSpacing(6)
        self.device_combo = QComboBox()
        self.device_combo.setSizeAdjustPolicy(QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon)
        self.device_combo.setMinimumContentsLength(14)
        self.device_combo.currentIndexChanged.connect(self._on_device_changed)
        self.refresh_devices_btn = QPushButton()
        self.refresh_devices_btn.setFixedSize(34, 34)
        self.refresh_devices_btn.setProperty("toolBtn", True)
        self.refresh_devices_btn.setIcon(self._ico_refresh)
        self.refresh_devices_btn.setIconSize(QSize(15, 15))
        self.refresh_devices_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.refresh_devices_btn.clicked.connect(lambda: self._load_devices(restore_saved=False))
        dev_row.addWidget(self.device_combo, stretch=1)
        dev_row.addWidget(self.refresh_devices_btn)
        audio_layout.addLayout(dev_row)

        mode_row = QHBoxLayout()
        mode_row.setSpacing(8)
        self.mode_lbl = QLabel()
        self.mode_lbl.setStyleSheet("font-size: 12px; color: #A1A1AA;")
        self.mode_combo = QComboBox()
        self.mode_combo.setSizeAdjustPolicy(QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon)
        self.mode_combo.setMinimumContentsLength(14)
        self.mode_combo.addItem("", MODE_PCM_STEREO)
        self.mode_combo.addItem("", MODE_ULAW_STEREO)
        self.mode_combo.addItem("", MODE_PCM_MONO)
        self.mode_combo.currentIndexChanged.connect(self._on_audio_mode_changed)
        mode_row.addWidget(self.mode_lbl)
        mode_row.addWidget(self.mode_combo, stretch=1)
        audio_layout.addLayout(mode_row)

        main_layout.addWidget(audio_card)

        # ---- Network & Security Card ----
        net_card = QFrame()
        net_card.setProperty("card", True)
        net_layout = QVBoxLayout(net_card)
        net_layout.setContentsMargins(14, 12, 14, 12)
        net_layout.setSpacing(8)

        self.net_section_lbl = QLabel()
        self.net_section_lbl.setProperty("sectionTitle", True)
        net_layout.addWidget(self.net_section_lbl)

        net_row = QHBoxLayout()
        net_row.setSpacing(10)
        ip_col = QVBoxLayout()
        ip_col.setSpacing(4)
        self.ip_lbl = QLabel()
        self.ip_lbl.setStyleSheet("font-size: 12px; color: #A1A1AA;")
        ip_inner = QHBoxLayout()
        ip_inner.setSpacing(6)
        self.ip_combo = QComboBox()
        self.ip_combo.setSizeAdjustPolicy(QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon)
        self.ip_combo.setMinimumContentsLength(14)
        self.ip_combo.currentIndexChanged.connect(self._save_ui_settings)
        self.refresh_net_btn = QPushButton()
        self.refresh_net_btn.setFixedSize(34, 34)
        self.refresh_net_btn.setProperty("toolBtn", True)
        self.refresh_net_btn.setIcon(self._ico_refresh)
        self.refresh_net_btn.setIconSize(QSize(15, 15))
        self.refresh_net_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.refresh_net_btn.clicked.connect(lambda: self._load_interfaces(restore_saved=False))
        ip_inner.addWidget(self.ip_combo, stretch=1)
        ip_inner.addWidget(self.refresh_net_btn)
        ip_col.addWidget(self.ip_lbl)
        ip_col.addLayout(ip_inner)
        net_row.addLayout(ip_col, stretch=3)

        port_col = QVBoxLayout()
        port_col.setSpacing(4)
        self.port_lbl = QLabel()
        self.port_lbl.setStyleSheet("font-size: 12px; color: #A1A1AA;")
        port_inner = QHBoxLayout()
        port_inner.setSpacing(6)
        self.port_spin = QSpinBox()
        self.port_spin.setRange(1024, 65535)
        self.port_spin.setValue(8080)
        self.port_spin.valueChanged.connect(self._save_ui_settings)
        self.firewall_btn = QPushButton()
        self.firewall_btn.setFixedSize(34, 34)
        self.firewall_btn.setProperty("toolBtn", True)
        self.firewall_btn.setIcon(self._ico_help)
        self.firewall_btn.setIconSize(QSize(15, 15))
        self.firewall_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.firewall_btn.clicked.connect(self._show_firewall_help)
        port_inner.addWidget(self.port_spin, stretch=1)
        port_inner.addWidget(self.firewall_btn)
        port_col.addWidget(self.port_lbl)
        port_col.addLayout(port_inner)
        net_row.addLayout(port_col, stretch=1)

        net_layout.addLayout(net_row)

        pin_row = QHBoxLayout()
        pin_row.setSpacing(6)
        self.pin_checkbox = MinimalCheckBox()
        self.pin_checkbox.toggled.connect(self._on_pin_toggled)
        self.pin_edit = QLineEdit()
        self.pin_edit.setMaxLength(4)
        self.pin_edit.setFixedWidth(88)
        self.pin_edit.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.pin_edit.setStyleSheet("font-family: Consolas, 'Cascadia Mono', monospace; font-weight: 700; letter-spacing: 2px;")
        self.pin_edit.setValidator(QRegularExpressionValidator(QRegularExpression(r"^\d{0,4}$")))
        self.pin_edit.textChanged.connect(self._save_ui_settings)
        self.pin_regen_btn = QPushButton()
        self.pin_regen_btn.setFixedSize(32, 32)
        self.pin_regen_btn.setProperty("toolBtn", True)
        self.pin_regen_btn.setIcon(self._ico_shuffle)
        self.pin_regen_btn.setIconSize(QSize(14, 14))
        self.pin_regen_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.pin_regen_btn.clicked.connect(self._regen_pin)
        pin_row.addWidget(self.pin_checkbox)
        pin_row.addStretch()
        pin_row.addWidget(self.pin_edit)
        pin_row.addWidget(self.pin_regen_btn)
        net_layout.addLayout(pin_row)

        main_layout.addWidget(net_card)

        # ---- Main Stream Toggle Button ----
        self.stream_btn = QPushButton()
        self.stream_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.stream_btn.setIconSize(QSize(14, 14))
        self.stream_btn.clicked.connect(self.toggle_stream)
        self._style_stream_button(active=False)
        main_layout.addWidget(self.stream_btn)

        # ---- Connection Card (QR + URL + Clients) ----
        self.stream_card = QFrame()
        self.stream_card.setProperty("card", True)
        stream_layout = QVBoxLayout(self.stream_card)
        stream_layout.setContentsMargins(14, 12, 14, 12)
        stream_layout.setSpacing(10)

        self.conn_section_lbl = QLabel()
        self.conn_section_lbl.setProperty("sectionTitle", True)
        stream_layout.addWidget(self.conn_section_lbl)

        self.qr_container = QFrame()
        self.qr_container.setFixedSize(210, 210)
        self.qr_container.setStyleSheet("""
            background-color: #FFFFFF;
            border-radius: 10px;
            border: 1px solid #27272A;
        """)
        qr_box = QVBoxLayout(self.qr_container)
        qr_box.setContentsMargins(6, 6, 6, 6)
        qr_box.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.qr_label = QLabel()
        self.qr_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        qr_box.addWidget(self.qr_label)
        stream_layout.addWidget(self.qr_container, alignment=Qt.AlignmentFlag.AlignCenter)

        self.url_label = QLabel("http://127.0.0.1:8080")
        self.url_label.setStyleSheet(
            "font-family: Consolas, 'Cascadia Mono', monospace; font-size: 14px; font-weight: 700; color: #F4F4F5;"
        )
        self.url_label.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        stream_layout.addWidget(self.url_label, alignment=Qt.AlignmentFlag.AlignCenter)

        btn_row = QHBoxLayout()
        btn_row.setSpacing(6)
        self.copy_btn = QPushButton()
        self.copy_btn.setProperty("actionBtn", True)
        self.copy_btn.setIcon(self._ico_copy)
        self.copy_btn.setIconSize(QSize(13, 13))
        self.copy_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.copy_btn.clicked.connect(self._copy_link)

        self.open_browser_btn = QPushButton()
        self.open_browser_btn.setProperty("actionBtn", True)
        self.open_browser_btn.setIcon(self._ico_open)
        self.open_browser_btn.setIconSize(QSize(13, 13))
        self.open_browser_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.open_browser_btn.clicked.connect(self._open_in_browser)

        self.save_qr_btn = QPushButton()
        self.save_qr_btn.setProperty("actionBtn", True)
        self.save_qr_btn.setIcon(self._ico_save)
        self.save_qr_btn.setIconSize(QSize(13, 13))
        self.save_qr_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.save_qr_btn.clicked.connect(self._save_qr_png)

        btn_row.addWidget(self.copy_btn)
        btn_row.addWidget(self.open_browser_btn)
        btn_row.addWidget(self.save_qr_btn)
        stream_layout.addLayout(btn_row)

        client_stats_row = QHBoxLayout()
        self.listeners_label = QLabel()
        self.listeners_label.setStyleSheet("font-size: 12px; font-weight: 600; color: #E4E4E7;")
        self.bitrate_label = QLabel()
        self.bitrate_label.setStyleSheet(
            "font-family: Consolas, 'Cascadia Mono', monospace; font-size: 11px; color: #71717A;"
        )
        client_stats_row.addWidget(self.listeners_label)
        client_stats_row.addStretch()
        client_stats_row.addWidget(self.bitrate_label)
        stream_layout.addLayout(client_stats_row)

        self.clients_list_label = QLabel()
        self.clients_list_label.setWordWrap(True)
        self.clients_list_label.setStyleSheet("font-size: 11px; color: #71717A;")
        stream_layout.addWidget(self.clients_list_label)

        main_layout.addWidget(self.stream_card)
        self.stream_card.hide()

        # ---- Stereo Telemetry Card ----
        tele_card = QFrame()
        tele_card.setProperty("card", True)
        tele_layout = QVBoxLayout(tele_card)
        tele_layout.setContentsMargins(14, 10, 14, 10)
        tele_layout.setSpacing(6)

        tele_header = QHBoxLayout()
        tele_header.setSpacing(8)
        self.tele_section_lbl = QLabel()
        self.tele_section_lbl.setProperty("sectionTitle", True)
        self.format_badge = QLabel()
        self.format_badge.setStyleSheet(
            "font-family: Consolas, 'Cascadia Mono', monospace; font-size: 11px; color: #71717A;"
        )
        self.mute_btn = QPushButton()
        self.mute_btn.setCheckable(True)
        self.mute_btn.setProperty("actionBtn", True)
        self.mute_btn.setIcon(self._ico_vol)
        self.mute_btn.setIconSize(QSize(13, 13))
        self.mute_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.mute_btn.toggled.connect(self._on_mute_toggled)

        tele_header.addWidget(self.tele_section_lbl)
        tele_header.addStretch()
        tele_header.addWidget(self.format_badge)
        tele_header.addWidget(self.mute_btn)
        tele_layout.addLayout(tele_header)

        self.vu_meter = StereoVUMeter()
        tele_layout.addWidget(self.vu_meter)

        main_layout.addWidget(tele_card)

        # ---- Footer ----
        footer_row = QHBoxLayout()
        self.tray_checkbox = MinimalCheckBox()
        self.tray_checkbox.toggled.connect(self._save_ui_settings)
        self.author_btn = QPushButton("By Semiror_78")
        self.author_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.author_btn.setToolTip(APP_AUTHOR_URL)
        self.author_btn.setStyleSheet("""
            QPushButton {
                background: transparent;
                border: none;
                color: #71717A;
                font-size: 11px;
                font-weight: 600;
                padding: 2px 4px;
            }
            QPushButton:hover {
                color: #FAFAFA;
                text-decoration: underline;
            }
        """)
        self.author_btn.clicked.connect(lambda: webbrowser.open(APP_AUTHOR_URL))
        footer_row.addWidget(self.tray_checkbox)
        footer_row.addStretch()
        footer_row.addWidget(self.author_btn)
        main_layout.addLayout(footer_row)

        main_layout.addStretch()

    def _init_tray(self) -> None:
        self.tray_icon: Optional[QSystemTrayIcon] = None
        if not QSystemTrayIcon.isSystemTrayAvailable():
            return
        self.tray_icon = QSystemTrayIcon(self.idle_icon, self)
        self.tray_menu = QMenu(self)
        self.tray_menu.setStyleSheet("""
            QMenu {
                background-color: #121214;
                border: 1px solid #27272A;
                color: #E4E4E7;
                padding: 4px;
            }
            QMenu::item {
                padding: 6px 18px;
                border-radius: 5px;
            }
            QMenu::item:selected {
                background-color: #27272A;
                color: #FAFAFA;
            }
            QMenu::item:disabled {
                color: #52525B;
            }
            QMenu::separator {
                height: 1px;
                background-color: #222226;
                margin: 4px 8px;
            }
        """)

        self.tray_show_act = self.tray_menu.addAction("")
        self.tray_show_act.triggered.connect(self._toggle_window_visibility)

        self.tray_stream_act = self.tray_menu.addAction("")
        self.tray_stream_act.triggered.connect(self.toggle_stream)

        self.tray_copy_act = self.tray_menu.addAction("")
        self.tray_copy_act.triggered.connect(self._copy_link)
        self.tray_copy_act.setEnabled(False)

        self.tray_menu.addSeparator()
        self.tray_quit_act = self.tray_menu.addAction("")
        self.tray_quit_act.triggered.connect(self._quit_app)

        self.tray_icon.setContextMenu(self.tray_menu)
        self.tray_icon.activated.connect(self._on_tray_activated)
        self.tray_icon.show()

    def _set_status_pill(self, state: str) -> None:
        styles = {
            "stopped": "background-color: #18181B; color: #A1A1AA; border: 1px solid #27272A;",
            "live": "background-color: rgba(16, 185, 129, 0.12); color: #34D399; border: 1px solid rgba(16, 185, 129, 0.28);",
            "error": "background-color: rgba(239, 68, 68, 0.12); color: #F87171; border: 1px solid rgba(239, 68, 68, 0.28);",
        }
        self.status_pill.setStyleSheet(
            f"{styles.get(state, styles['stopped'])} font-size: 11px; font-weight: 700; padding: 5px 11px; border-radius: 10px;"
        )
        self.status_pill.setText(tr(self.lang, f"app_status_{state}"))

    def _style_stream_button(self, active: bool) -> None:
        if active:
            self.stream_btn.setIcon(self._ico_stop)
            self.stream_btn.setStyleSheet("""
                QPushButton {
                    background-color: #DC2626;
                    color: #FAFAFA;
                    font-size: 14px;
                    font-weight: 700;
                    border: 1px solid #EF4444;
                    border-radius: 8px;
                    padding: 11px;
                }
                QPushButton:hover {
                    background-color: #B91C1C;
                }
            """)
        else:
            self.stream_btn.setIcon(self._ico_play)
            self.stream_btn.setStyleSheet("""
                QPushButton {
                    background-color: #FAFAFA;
                    color: #09090B;
                    font-size: 14px;
                    font-weight: 700;
                    border: none;
                    border-radius: 8px;
                    padding: 11px;
                }
                QPushButton:hover {
                    background-color: #E4E4E7;
                }
            """)

    def _apply_saved_settings(self) -> None:
        lang_idx = self.lang_combo.findData(self.lang)
        if lang_idx >= 0:
            self.lang_combo.blockSignals(True)
            self.lang_combo.setCurrentIndex(lang_idx)
            self.lang_combo.blockSignals(False)

        self.port_spin.blockSignals(True)
        self.port_spin.setValue(int(self.config.get("port", 8080)))
        self.port_spin.blockSignals(False)

        mode_idx = self.mode_combo.findData(self.config.get("audio_mode", MODE_PCM_STEREO))
        if mode_idx >= 0:
            self.mode_combo.blockSignals(True)
            self.mode_combo.setCurrentIndex(mode_idx)
            self.mode_combo.blockSignals(False)

        pin_enabled = bool(self.config.get("pin_enabled", False))
        pin_code = str(self.config.get("pin_code", "") or "")
        if not pin_code:
            pin_code = f"{secrets.randbelow(10000):04d}"
            self.config.set("pin_code", pin_code)
        self.pin_checkbox.blockSignals(True)
        self.pin_checkbox.setChecked(pin_enabled)
        self.pin_checkbox.blockSignals(False)

        self.pin_edit.blockSignals(True)
        self.pin_edit.setText(pin_code)
        self.pin_edit.blockSignals(False)
        self._sync_pin_widgets()

        self.tray_checkbox.blockSignals(True)
        self.tray_checkbox.setChecked(bool(self.config.get("minimize_to_tray", True)))
        self.tray_checkbox.blockSignals(False)

    def _sync_pin_widgets(self) -> None:
        enabled = self.pin_checkbox.isChecked() and not self.is_streaming
        self.pin_edit.setEnabled(enabled)
        self.pin_regen_btn.setEnabled(enabled)

    def _save_ui_settings(self, *_args: Any) -> None:
        self.config.set("language", self.lang)
        self.config.set("device_id", self.device_combo.currentData())
        self.config.set("interface_ip", self.ip_combo.currentData())
        self.config.set("port", self.port_spin.value())
        self.config.set("audio_mode", self.mode_combo.currentData())
        self.config.set("pin_enabled", self.pin_checkbox.isChecked())
        self.config.set("pin_code", self.pin_edit.text().strip())
        self.config.set("minimize_to_tray", self.tray_checkbox.isChecked())
        self.config.save()

    def _retranslate_ui(self) -> None:
        L = self.lang
        self.setWindowTitle(tr(L, "app_window_title"))
        self.subtitle_label.setText(tr(L, "app_subtitle"))
        self._set_status_pill("live" if self.is_streaming else "stopped")

        self.audio_section_lbl.setText(tr(L, "app_section_audio"))
        self.dev_lbl.setText(tr(L, "app_audio_device_label"))
        self.refresh_devices_btn.setToolTip(tr(L, "app_refresh_devices_tip"))
        self.mode_lbl.setText(tr(L, "app_audio_mode_label"))

        self.mode_combo.blockSignals(True)
        for i in range(self.mode_combo.count()):
            m = self.mode_combo.itemData(i)
            self.mode_combo.setItemText(i, tr(L, f"app_mode_{m}"))
        self.mode_combo.blockSignals(False)

        self.device_combo.blockSignals(True)
        for i in range(self.device_combo.count()):
            raw_name = self.device_combo.itemData(i, Qt.ItemDataRole.UserRole + 1)
            is_def = self.device_combo.itemData(i, Qt.ItemDataRole.UserRole + 2)
            if raw_name:
                self.device_combo.setItemText(i, f"{raw_name}{tr(L, 'app_device_default_suffix') if is_def else ''}")
        self.device_combo.blockSignals(False)

        self.ip_combo.blockSignals(True)
        for i in range(self.ip_combo.count()):
            is_local = self.ip_combo.itemData(i, Qt.ItemDataRole.UserRole + 1)
            if is_local:
                ip = self.ip_combo.itemData(i)
                self.ip_combo.setItemText(i, f"{ip} ({tr(L, 'app_localhost_label')})")
        self.ip_combo.blockSignals(False)

        self.net_section_lbl.setText(tr(L, "app_section_network"))
        self.ip_lbl.setText(tr(L, "app_network_ip_label"))
        self.refresh_net_btn.setToolTip(tr(L, "app_refresh_network_tip"))
        self.port_lbl.setText(tr(L, "app_port_label"))
        self.firewall_btn.setToolTip(tr(L, "app_firewall_tip"))
        self.pin_checkbox.setText(tr(L, "app_pin_checkbox"))
        self.pin_edit.setPlaceholderText(tr(L, "app_pin_placeholder"))
        self.pin_regen_btn.setToolTip(tr(L, "app_pin_regen_tip"))

        self.stream_btn.setText(" " + (tr(L, "app_btn_stop") if self.is_streaming else tr(L, "app_btn_start")))
        self.conn_section_lbl.setText(tr(L, "app_section_connection"))
        self.copy_btn.setText(" " + tr(L, "app_btn_copy"))
        self.open_browser_btn.setText(" " + tr(L, "app_btn_open"))
        self.save_qr_btn.setText(" " + tr(L, "app_btn_save_qr"))

        self.tele_section_lbl.setText(tr(L, "app_section_telemetry"))
        self.mute_btn.setText(" " + (tr(L, "app_btn_unmute") if self.is_muted else tr(L, "app_btn_mute")))
        self.tray_checkbox.setText(tr(L, "app_minimize_tray"))

        self._update_format_badge()
        self._update_client_labels()
        self._update_tray_texts()

    def _update_format_badge(self) -> None:
        if not self.is_streaming:
            self.format_badge.setText(tr(self.lang, "app_format_idle"))
            return
        mode_key = f"app_mode_{self.mode_combo.currentData()}"
        mode_short = tr(self.lang, mode_key).split("(")[0].strip()
        self.format_badge.setText(
            tr(self.lang, "app_format_info", rate=self.last_sample_rate / 1000.0, mode=mode_short)
        )

    def _update_client_labels(self) -> None:
        count = len(self.last_clients)
        self.listeners_label.setText(tr(self.lang, "app_clients_count", count=count))
        self.bitrate_label.setText(tr(self.lang, "app_bitrate_label", kbps=self.last_kbps))
        if not self.last_clients:
            self.clients_list_label.setText(tr(self.lang, "app_clients_none"))
        else:
            lines = [f"• {c['label']} ({c['ip']})" for c in self.last_clients[:6]]
            if count > 6:
                lines.append(f"+{count - 6} ...")
            self.clients_list_label.setText("\n".join(lines))

    def _update_tray_texts(self) -> None:
        if not self.tray_icon:
            return
        L = self.lang
        if self.is_streaming:
            self.tray_icon.setIcon(self.live_icon)
            self.tray_icon.setToolTip(tr(L, "app_tray_tip_live", count=len(self.last_clients)))
            self.tray_stream_act.setText(tr(L, "app_tray_stop"))
        else:
            self.tray_icon.setIcon(self.idle_icon)
            self.tray_icon.setToolTip(tr(L, "app_tray_tip_idle", version=__version__))
            self.tray_stream_act.setText(tr(L, "app_tray_start"))

        self.tray_show_act.setText(tr(L, "app_tray_hide") if self.isVisible() else tr(L, "app_tray_show"))
        self.tray_copy_act.setText(tr(L, "app_tray_copy"))
        self.tray_copy_act.setEnabled(self.is_streaming and bool(self.current_url))
        self.tray_quit_act.setText(tr(L, "app_tray_quit"))

    def _load_devices(self, restore_saved: bool = False) -> None:
        target_id = self.config.get("device_id") if restore_saved else self.device_combo.currentData()
        self.device_combo.blockSignals(True)
        self.device_combo.clear()

        try:
            devs = get_audio_output_devices()
        except Exception:
            devs = []

        default_idx = 0
        matched_idx = -1
        for idx, d in enumerate(devs):
            raw_name = str(d["name"])
            is_def = bool(d["is_default"])
            label = f"{raw_name}{tr(self.lang, 'app_device_default_suffix') if is_def else ''}"
            self.device_combo.addItem(label, d["id"])
            self.device_combo.setItemData(idx, raw_name, Qt.ItemDataRole.UserRole + 1)
            self.device_combo.setItemData(idx, is_def, Qt.ItemDataRole.UserRole + 2)
            if is_def:
                default_idx = idx
            if target_id and d["id"] == target_id:
                matched_idx = idx

        if self.device_combo.count() == 0:
            self.device_combo.addItem(tr(self.lang, "app_device_fallback"), None)
        else:
            self.device_combo.setCurrentIndex(matched_idx if matched_idx >= 0 else default_idx)
        self.device_combo.blockSignals(False)

    def _load_interfaces(self, restore_saved: bool = False) -> None:
        target_ip = self.config.get("interface_ip") if restore_saved else self.ip_combo.currentData()
        self.ip_combo.blockSignals(True)
        self.ip_combo.clear()

        ifaces = get_network_interfaces()
        matched_idx = -1
        for idx, iface in enumerate(ifaces):
            is_local = bool(iface.get("is_localhost"))
            name = tr(self.lang, "app_localhost_label") if is_local else iface["name"]
            self.ip_combo.addItem(f"{iface['ip']} ({name})", iface["ip"])
            self.ip_combo.setItemData(idx, is_local, Qt.ItemDataRole.UserRole + 1)
            if target_ip and iface["ip"] == target_ip:
                matched_idx = idx

        if matched_idx >= 0:
            self.ip_combo.setCurrentIndex(matched_idx)
        self.ip_combo.blockSignals(False)

    def _on_language_changed(self, idx: int) -> None:
        code = self.lang_combo.itemData(idx)
        if code and code in TRANSLATIONS:
            self.lang = code
            self._save_ui_settings()
            self._retranslate_ui()
            if self.server:
                self.server.set_language(self.lang)

    def _on_device_changed(self, _idx: int) -> None:
        self._save_ui_settings()
        if self.is_streaming and self.capture:
            dev_id = self.device_combo.currentData()
            raw_name = self.device_combo.currentData(Qt.ItemDataRole.UserRole + 1) or self.device_combo.currentText()
            self.capture.switch_device(dev_id)
            self.last_sample_rate = self.capture.sample_rate
            if self.server:
                self.server.set_device_name(str(raw_name))
            self._update_format_badge()

    def _on_audio_mode_changed(self, _idx: int) -> None:
        self._save_ui_settings()
        mode = self.mode_combo.currentData()
        if self.is_streaming and self.capture:
            self.capture.set_audio_mode(mode)
            self._update_format_badge()

    def _on_pin_toggled(self, _checked: bool) -> None:
        if self.pin_checkbox.isChecked() and not self.pin_edit.text().strip():
            self._regen_pin()
        self._sync_pin_widgets()
        self._save_ui_settings()

    def _regen_pin(self) -> None:
        self.pin_edit.setText(f"{secrets.randbelow(10000):04d}")

    def _on_mute_toggled(self, checked: bool) -> None:
        self.is_muted = bool(checked)
        self.vu_meter.set_muted(self.is_muted)
        if self.capture:
            self.capture.set_muted(self.is_muted)
        if self.server:
            self.server.set_muted(self.is_muted)
        self.mute_btn.setIcon(self._ico_mute if self.is_muted else self._ico_vol)
        self.mute_btn.setText(" " + (tr(self.lang, "app_btn_unmute") if self.is_muted else tr(self.lang, "app_btn_mute")))
        if self.is_muted:
            self.mute_btn.setStyleSheet(
                "background-color: rgba(239, 68, 68, 0.14); border: 1px solid rgba(239, 68, 68, 0.35); color: #F87171; border-radius: 7px; padding: 7px 11px; font-size: 12px; font-weight: 600;"
            )
        else:
            self.mute_btn.setStyleSheet("")

    def _create_message_box(self, icon: QMessageBox.Icon, title: str, text: str) -> QMessageBox:
        box = QMessageBox(icon, title, text, QMessageBox.StandardButton.Ok, self)
        box.setWindowIcon(self.windowIcon())
        _apply_dark_titlebar(box)
        return box

    def _show_message(self, icon: QMessageBox.Icon, title: str, text: str) -> None:
        box = self._create_message_box(icon, title, text)
        box.exec()

    def _show_firewall_help(self) -> None:
        self._show_message(
            QMessageBox.Icon.Information,
            tr(self.lang, "app_firewall_title"),
            tr(self.lang, "app_firewall_body", port=self.port_spin.value()),
        )

    def set_stream_enabled(self, start: bool) -> bool:
        if start and not self.is_streaming:
            return self.start_stream()
        if not start and self.is_streaming:
            self.stop_stream()
            return True
        return True

    def toggle_stream(self) -> None:
        if not self.is_streaming:
            self.start_stream()
        else:
            self.stop_stream()

    def start_stream(self, show_dialogs: bool = True) -> bool:
        pin_enabled = self.pin_checkbox.isChecked()
        pin_code = self.pin_edit.text().strip()
        if pin_enabled and (len(pin_code) != 4 or not pin_code.isdigit()):
            if show_dialogs:
                self._show_message(QMessageBox.Icon.Warning, tr(self.lang, "app_err_title"), tr(self.lang, "app_err_invalid_pin"))
            return False

        ip = self.ip_combo.currentData() or "127.0.0.1"
        port = self.port_spin.value()
        device_id = self.device_combo.currentData()
        raw_name = self.device_combo.currentData(Qt.ItemDataRole.UserRole + 1) or self.device_combo.currentText()
        audio_mode = self.mode_combo.currentData() or MODE_PCM_STEREO

        self.current_url = f"http://{ip}:{port}"
        self.current_qr_url = f"{self.current_url}/?pin={pin_code}" if pin_enabled else self.current_url

        try:
            self.current_qr_pixmap = make_qr_pixmap(self.current_qr_url, scale=6, border=2)
            self.qr_label.setPixmap(
                self.current_qr_pixmap.scaled(
                    196,
                    196,
                    Qt.AspectRatioMode.KeepAspectRatio,
                    Qt.TransformationMode.FastTransformation,
                )
            )
        except Exception as e:
            if show_dialogs:
                self._show_message(QMessageBox.Icon.Warning, tr(self.lang, "app_err_title"), tr(self.lang, "app_err_qr", error=e))
            return False

        self.url_label.setText(self.current_url)

        try:
            self.server = AudioStreamServer(
                host="0.0.0.0",
                port=port,
                language=self.lang,
                pin_enabled=pin_enabled,
                pin_code=pin_code,
                device_name=str(raw_name),
                on_clients_changed=lambda clients, kbps: self.listeners_update_signal.emit(clients, kbps),
            )
            self.server.start()
        except OSError as e:
            self.server = None
            err_no = getattr(e, "errno", 0) or getattr(e, "winerror", 0)
            msg = (
                tr(self.lang, "app_err_port_busy", port=port)
                if err_no in (10048, 98, 48)
                else tr(self.lang, "app_err_server", port=port, error=e)
            )
            if show_dialogs:
                self._show_message(QMessageBox.Icon.Critical, tr(self.lang, "app_err_title"), msg)
            return False
        except Exception as e:
            self.server = None
            if show_dialogs:
                self._show_message(QMessageBox.Icon.Critical, tr(self.lang, "app_err_title"), tr(self.lang, "app_err_server", port=port, error=e))
            return False

        try:
            self.capture = AudioLoopbackCapture(
                device_id=device_id,
                audio_mode=audio_mode,
                on_audio_chunk=lambda payload, sr, ch, codec: self.server.broadcast_audio(payload, sr, ch, codec) if self.server else None,
                on_level_update=lambda l_pk, r_pk: self.vu_update_signal.emit(l_pk, r_pk),
                on_error=lambda code, err: self.capture_error_signal.emit(code, err),
            )
            self.capture.set_muted(self.is_muted)
            self.capture.start()
        except Exception as e:
            if self.server:
                self.server.stop()
                self.server = None
            if show_dialogs:
                self._show_message(QMessageBox.Icon.Critical, tr(self.lang, "app_err_title"), tr(self.lang, "app_err_capture", error=e))
            return False

        self.is_streaming = True
        self.last_clients = []
        self.last_kbps = 0.0
        self.last_sample_rate = self.capture.sample_rate
        self.server.set_muted(self.is_muted)

        self.setWindowIcon(self.live_icon)
        self._style_stream_button(active=True)
        self.stream_btn.setText(" " + tr(self.lang, "app_btn_stop"))
        self._set_status_pill("live")

        self.ip_combo.setEnabled(False)
        self.refresh_net_btn.setEnabled(False)
        self.port_spin.setEnabled(False)
        self.pin_checkbox.setEnabled(False)
        self._sync_pin_widgets()

        self.stream_card.show()
        self._update_format_badge()
        self._update_client_labels()
        self._update_tray_texts()
        self._save_ui_settings()
        return True

    def stop_stream(self) -> None:
        if self.capture:
            self.capture.stop()
            self.capture = None

        if self.server:
            self.server.stop()
            self.server = None

        self.is_streaming = False
        self.last_clients = []
        self.last_kbps = 0.0
        self.vu_meter.reset()

        self.setWindowIcon(self.idle_icon)
        self._style_stream_button(active=False)
        self.stream_btn.setText(" " + tr(self.lang, "app_btn_start"))
        self._set_status_pill("stopped")

        self.ip_combo.setEnabled(True)
        self.refresh_net_btn.setEnabled(True)
        self.port_spin.setEnabled(True)
        self.pin_checkbox.setEnabled(True)
        self._sync_pin_widgets()

        self.stream_card.hide()
        self._update_format_badge()
        self._update_client_labels()
        self._update_tray_texts()

    def _copy_link(self) -> None:
        if not self.current_url:
            return
        clipboard = QApplication.clipboard()
        if clipboard is not None:
            clipboard.setText(self.current_url)
        self.copy_btn.setText(" " + tr(self.lang, "app_btn_copied"))
        QTimer.singleShot(1800, lambda: self.copy_btn.setText(" " + tr(self.lang, "app_btn_copy")))

    def _open_in_browser(self) -> None:
        target = self.current_qr_url or self.current_url
        if target:
            webbrowser.open(target)

    def _save_qr_png(self) -> None:
        if not self.current_qr_pixmap:
            return
        path, _ = QFileDialog.getSaveFileName(
            self,
            tr(self.lang, "app_save_qr_title"),
            "AudioShare_QR.png",
            tr(self.lang, "app_save_qr_filter"),
        )
        if path:
            high_res = self.current_qr_pixmap.scaled(
                512,
                512,
                Qt.AspectRatioMode.KeepAspectRatio,
                Qt.TransformationMode.FastTransformation,
            )
            high_res.save(path, "PNG")
            self._show_message(
                QMessageBox.Icon.Information,
                tr(self.lang, "app_save_qr_title"),
                tr(self.lang, "app_save_qr_done", path=path),
            )

    def _toggle_window_visibility(self) -> None:
        if self.isVisible():
            self.hide()
        else:
            self.showNormal()
            self.activateWindow()
            self.raise_()
        self._update_tray_texts()

    def _on_tray_activated(self, reason: QSystemTrayIcon.ActivationReason) -> None:
        if reason in (QSystemTrayIcon.ActivationReason.Trigger, QSystemTrayIcon.ActivationReason.DoubleClick):
            self._toggle_window_visibility()

    def _quit_app(self) -> None:
        self._explicit_quit = True
        self.stop_stream()
        if self.tray_icon:
            self.tray_icon.hide()
        QApplication.quit()

    @pyqtSlot(float, float)
    def _on_vu_update(self, left_peak: float, right_peak: float) -> None:
        self.vu_meter.set_levels(left_peak, right_peak)

    @pyqtSlot(object, float)
    def _on_listeners_update(self, clients: List[Dict[str, str]], kbps: float) -> None:
        self.last_clients = list(clients) if isinstance(clients, list) else []
        self.last_kbps = float(kbps)
        self._update_client_labels()
        self._update_tray_texts()

    @pyqtSlot(int, str)
    def _on_capture_error(self, code: int, message: str) -> None:
        if not self.is_streaming:
            return
        self.stop_stream()
        self._set_status_pill("error")
        err_key = "app_err_device_lost" if code == 0x88890004 else "app_err_capture"
        self._show_message(QMessageBox.Icon.Critical, tr(self.lang, "app_err_title"), tr(self.lang, err_key, error=message))

    def closeEvent(self, event: QtGui.QCloseEvent) -> None:
        if (
            not self._explicit_quit
            and self.tray_checkbox.isChecked()
            and self.tray_icon is not None
            and QSystemTrayIcon.isSystemTrayAvailable()
        ):
            event.ignore()
            self.hide()
            self._update_tray_texts()
            if not self._tray_hint_shown:
                self._tray_hint_shown = True
                self.tray_icon.showMessage(
                    tr(self.lang, "app_tray_minimized_title"),
                    tr(self.lang, "app_tray_minimized_msg"),
                    QSystemTrayIcon.MessageIcon.Information,
                    2500,
                )
            return

        self.stop_stream()
        if self.tray_icon:
            self.tray_icon.hide()
        event.accept()


def run_self_test(out_path: Optional[str] = None) -> int:
    """
    End-to-end headless smoke test (safe to execute inside frozen AudioShare.exe).
    Verifies bundled web assets, all 6 translations, WASAPI enumeration,
    server start/HTTP/WS/stop on ephemeral port, and offscreen PyQt6 window lifecycle.
    """
    import asyncio
    import aiohttp

    lines: List[str] = []
    try:
        web_index = get_resource_path(os.path.join("web", "index.html"))
        assert os.path.isfile(web_index), f"Missing {web_index}"
        with open(web_index, "r", encoding="utf-8") as f:
            html = f.read()
        assert len(html) > 2000 and "AudioShare" in html
        lines.append(f"web_asset=OK ({len(html)} bytes)")

        base_keys = set(TRANSLATIONS["en"].keys())
        for code, _name in SUPPORTED_LANGUAGES:
            assert set(TRANSLATIONS[code].keys()) == base_keys, f"Key mismatch for {code}"
        lines.append("i18n_6_langs=OK")

        devs = get_audio_output_devices()
        lines.append(f"wasapi_devices={len(devs)}")

        srv = AudioStreamServer(host="127.0.0.1", port=0, language="en")
        srv.start()
        try:
            async def _probe_server() -> None:
                async with aiohttp.ClientSession() as session:
                    async with session.get(f"http://127.0.0.1:{srv.port}/api/info") as resp:
                        assert resp.status == 200
                        info = await resp.json()
                        assert info["version"] == __version__
                    async with session.ws_connect(f"http://127.0.0.1:{srv.port}/ws") as ws:
                        meta = await ws.receive_json()
                        assert meta["type"] == "meta"
                        srv.broadcast_audio(b"\x00\x00\x00\x00", 48000, 2, 0)
                        pkt = await asyncio.wait_for(ws.receive_bytes(), timeout=2.0)
                        assert len(pkt) == 16
            asyncio.run(_probe_server())
            lines.append(f"server_ws=OK (port {srv.port})")
        finally:
            srv.stop()

        if not os.environ.get("QT_QPA_PLATFORM"):
            os.environ["QT_QPA_PLATFORM"] = "offscreen"
        app = QApplication.instance() or QApplication([])
        with tempfile.TemporaryDirectory() as tmpdir:
            cfg_file = os.path.join(tmpdir, "config.json")
            win = AudioShareApp(config_path=cfg_file)
            for idx in range(win.lang_combo.count()):
                win.lang_combo.setCurrentIndex(idx)
            win.port_spin.setValue(8080)
            pm = make_qr_pixmap("http://127.0.0.1:8080", scale=4, border=1)
            assert pm.width() > 50 and pm.height() == pm.width()
            win._explicit_quit = True
            win.close()
        lines.append("qt_window_and_qr=OK")
        lines.append("SELF_TEST_OK")

        report = "\n".join(lines)
        _safe_print(report)
        if out_path:
            with open(out_path, "w", encoding="utf-8") as f:
                f.write(report + "\n")
        return 0
    except Exception as exc:
        err_report = f"SELF_TEST_FAILED: {exc!r}\n" + "\n".join(lines)
        _safe_print(err_report)
        if out_path:
            try:
                with open(out_path, "w", encoding="utf-8") as f:
                    f.write(err_report + "\n")
            except Exception:
                pass
        return 1


def main() -> None:
    parser = argparse.ArgumentParser(add_help=False)
    parser.add_argument("--self-test", action="store_true")
    parser.add_argument("--self-test-out", type=str, default=None)
    args, qt_args = parser.parse_known_args()

    if args.self_test:
        sys.exit(run_self_test(out_path=args.self_test_out))

    app = QApplication([sys.argv[0]] + qt_args)
    app.setApplicationName(APP_NAME)
    app.setApplicationVersion(__version__)
    window = AudioShareApp()
    window.show()
    sys.exit(app.exec())


if __name__ == "__main__":
    main()
