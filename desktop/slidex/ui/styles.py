"""Dark, high-contrast styling for the pairing window."""

from __future__ import annotations

from PyQt6.QtGui import QColor, QPalette
from PyQt6.QtWidgets import QApplication

BG = "#101317"
PANEL = "#171B20"
PANEL_ALT = "#20262D"
BORDER = "#303943"
TEXT = "#F1F4F7"
MUTED = "#AAB5C0"
ACCENT = "#E85D4A"
OK = "#62C58A"
WARN = "#E8B45A"
ERR = "#F07870"

STYLESHEET = f"""
QWidget {{
    background-color: {BG};
    color: {TEXT};
    font-family: "Inter", "Segoe UI", "Noto Sans", sans-serif;
    font-size: 13px;
}}
QMainWindow, QDialog {{ background-color: {BG}; }}
QWidget#central {{ background-color: {BG}; }}
QScrollArea#rootScroll {{ background-color: {BG}; }}

QLabel#title {{
    font-size: 27px;
    font-weight: 700;
}}
QLabel#subtitle {{ color: {MUTED}; font-size: 13px; }}
QLabel#sectionTitle {{
    font-size: 14px;
    font-weight: 700;
    color: {TEXT};
}}
QLabel#card {{
    background-color: {PANEL};
    border: 1px solid {BORDER};
    border-radius: 12px;
}}
QLabel#uri {{
    font-family: "JetBrains Mono", "Cascadia Mono", "DejaVu Sans Mono", monospace;
    font-size: 12px;
    color: {TEXT};
    background-color: {PANEL_ALT};
    border: 1px solid {BORDER};
    border-radius: 8px;
    padding: 10px 12px;
}}
QLabel#token {{
    font-family: "JetBrains Mono", "Cascadia Mono", "DejaVu Sans Mono", monospace;
    font-size: 20px;
    font-weight: 700;
    letter-spacing: 4px;
    color: #F08B7D;
}}
QLabel#muted {{ color: {MUTED}; }}
QLabel#hint {{ color: {MUTED}; font-size: 12px; }}
QLabel#uri {{ selection-background-color: #475569; }}
QLabel#statusPill {{
    border-radius: 13px;
    padding: 5px 14px;
    font-weight: 700;
    font-size: 12px;
}}
QLabel#pillOk {{ background-color: rgba(53, 199, 89, 0.14); color: {OK}; border: 1px solid rgba(53,199,89,0.35); border-radius: 13px; padding: 5px 14px; font-weight: 700; }}
QLabel#pillIdle {{ background-color: rgba(143, 160, 174, 0.12); color: {MUTED}; border: 1px solid rgba(143,160,174,0.28); border-radius: 13px; padding: 5px 14px; font-weight: 700; }}
QLabel#pillWarn {{ background-color: rgba(255, 176, 32, 0.14); color: {WARN}; border: 1px solid rgba(255,176,32,0.35); border-radius: 13px; padding: 5px 14px; font-weight: 700; }}
QLabel#qrFrame {{
    background-color: #FFFFFF;
    border: 1px solid {BORDER};
    border-radius: 12px;
    padding: 10px;
}}

QFrame#card {{
    background-color: {PANEL};
    border: 1px solid {BORDER};
    border-radius: 12px;
}}
QFrame#qrFrame {{
    background-color: #FFFFFF;
    border: 1px solid {BORDER};
    border-radius: 12px;
}}
QLabel#qrFrame {{ background-color: #FFFFFF; border: 1px solid {BORDER}; border-radius: 12px; padding: 10px; }}

QFrame#permissionBanner {{
    background-color: rgba(255, 176, 32, 0.10);
    border: 1px solid rgba(255, 176, 32, 0.45);
    border-radius: 12px;
}}
QLabel#bannerText {{ color: {TEXT}; font-size: 12px; }}

QPushButton {{
    background-color: {PANEL_ALT};
    border: 1px solid {BORDER};
    border-radius: 8px;
    padding: 9px 14px;
    font-weight: 600;
    color: {TEXT};
}}
QPushButton:hover {{ background-color: #232B34; border-color: #33404D; }}
QPushButton:pressed {{ background-color: #11161B; }}
QPushButton:focus, QComboBox:focus, QDoubleSpinBox:focus, QSpinBox:focus,
QCheckBox:focus, QPlainTextEdit:focus {{
    border: 2px solid #E8897B;
    outline: none;
}}
QPushButton:disabled {{ color: #5A6672; background-color: #10151A; }}
QPushButton#primary {{
    background-color: {ACCENT};
    border: 1px solid #F07868;
    color: #170B09;
}}
QPushButton#primary:hover {{ background-color: #F06B59; }}
QPushButton#danger {{ color: {ERR}; border-color: rgba(255,69,58,0.4); }}

QComboBox {{
    background-color: {PANEL_ALT};
    border: 1px solid {BORDER};
    border-radius: 9px;
    padding: 8px 10px;
}}
QComboBox::drop-down {{ border: none; width: 22px; }}
QComboBox QAbstractItemView {{
    background-color: {PANEL};
    border: 1px solid {BORDER};
    selection-background-color: #232B34;
    padding: 4px;
}}

QDoubleSpinBox, QSpinBox {{
    background-color: {PANEL_ALT};
    border: 1px solid {BORDER};
    border-radius: 8px;
    padding: 7px 9px;
    min-height: 20px;
    selection-background-color: #475569;
}}
QCheckBox {{ spacing: 8px; color: {TEXT}; }}
QCheckBox::indicator {{
    width: 16px; height: 16px;
    border: 1px solid #66717C;
    border-radius: 4px;
    background-color: {PANEL_ALT};
}}
QCheckBox::indicator:hover {{ border-color: #D0D8E0; }}
QCheckBox::indicator:checked {{ background-color: {ACCENT}; border-color: {ACCENT}; }}
QComboBox::drop-down {{ subcontrol-origin: padding; }}

QPlainTextEdit {{
    background-color: #0E1216;
    border: 1px solid {BORDER};
    border-radius: 10px;
    font-family: "JetBrains Mono", "Cascadia Mono", "DejaVu Sans Mono", monospace;
    font-size: 12px;
    color: #C7D2DC;
    padding: 6px;
}}

QScrollBar:vertical {{ background: transparent; width: 10px; margin: 2px; }}
QScrollBar::handle:vertical {{ background: #2A333D; border-radius: 5px; min-height: 30px; }}
QScrollBar::add-line, QScrollBar::sub-line {{ height: 0; width: 0; }}

QToolTip {{
    background-color: {PANEL_ALT};
    color: {TEXT};
    border: 1px solid {BORDER};
    padding: 6px;
}}

QScrollBar:horizontal {{ background: transparent; height: 10px; margin: 2px; }}
QScrollBar::handle:horizontal {{ background: #2A333D; border-radius: 5px; min-width: 30px; }}
QScrollBar::add-line:horizontal, QScrollBar::sub-line:horizontal {{ height: 0; width: 0; }}

QMessageBox {{ background-color: {PANEL}; }}
"""


def apply_dark_theme(app: QApplication) -> None:
    app.setStyle("Fusion")
    palette = QPalette()
    palette.setColor(QPalette.ColorRole.Window, QColor(BG))
    palette.setColor(QPalette.ColorRole.WindowText, QColor(TEXT))
    palette.setColor(QPalette.ColorRole.Base, QColor("#0E1216"))
    palette.setColor(QPalette.ColorRole.AlternateBase, QColor(PANEL))
    palette.setColor(QPalette.ColorRole.Text, QColor(TEXT))
    palette.setColor(QPalette.ColorRole.Button, QColor(PANEL_ALT))
    palette.setColor(QPalette.ColorRole.ButtonText, QColor(TEXT))
    palette.setColor(QPalette.ColorRole.Highlight, QColor(ACCENT))
    palette.setColor(QPalette.ColorRole.HighlightedText, QColor("#14090A"))
    palette.setColor(QPalette.ColorRole.ToolTipBase, QColor(PANEL_ALT))
    palette.setColor(QPalette.ColorRole.ToolTipText, QColor(TEXT))
    app.setPalette(palette)
    app.setStyleSheet(STYLESHEET)
