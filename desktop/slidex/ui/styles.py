"""Dark, high-contrast styling for the pairing window."""

from __future__ import annotations

from PyQt6.QtGui import QColor, QPalette
from PyQt6.QtWidgets import QApplication

BG = "#0B0D10"
PANEL = "#14181D"
PANEL_ALT = "#1B2129"
BORDER = "#242C35"
TEXT = "#E8EDF2"
MUTED = "#8FA0AE"
ACCENT = "#FF3B30"
OK = "#35C759"
WARN = "#FFB020"
ERR = "#FF453A"

STYLESHEET = f"""
QWidget {{
    background-color: {BG};
    color: {TEXT};
    font-family: "Inter", "Segoe UI", "Noto Sans", sans-serif;
    font-size: 13px;
}}
QMainWindow, QDialog {{ background-color: {BG}; }}

QLabel#title {{
    font-size: 24px;
    font-weight: 700;
    letter-spacing: 0.4px;
}}
QLabel#subtitle {{ color: {MUTED}; font-size: 12px; }}
QLabel#sectionTitle {{
    font-size: 11px;
    font-weight: 700;
    letter-spacing: 1.1px;
    color: {MUTED};
    text-transform: uppercase;
}}
QLabel#card {{
    background-color: {PANEL};
    border: 1px solid {BORDER};
    border-radius: 14px;
}}
QLabel#uri {{
    font-family: "JetBrains Mono", "Cascadia Mono", "DejaVu Sans Mono", monospace;
    font-size: 12px;
    color: {TEXT};
    background-color: {PANEL_ALT};
    border: 1px solid {BORDER};
    border-radius: 8px;
    padding: 8px 10px;
}}
QLabel#token {{
    font-family: "JetBrains Mono", "Cascadia Mono", "DejaVu Sans Mono", monospace;
    font-size: 20px;
    font-weight: 700;
    letter-spacing: 4px;
    color: {ACCENT};
}}
QLabel#muted {{ color: {MUTED}; }}
QLabel#hint {{ color: {MUTED}; font-size: 12px; }}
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
    border-radius: 14px;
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
    border-radius: 9px;
    padding: 8px 14px;
    font-weight: 600;
    color: {TEXT};
}}
QPushButton:hover {{ background-color: #232B34; border-color: #33404D; }}
QPushButton:pressed {{ background-color: #11161B; }}
QPushButton:disabled {{ color: #5A6672; background-color: #10151A; }}
QPushButton#primary {{
    background-color: {ACCENT};
    border: 1px solid #FF5A50;
    color: #14090A;
}}
QPushButton#primary:hover {{ background-color: #FF5045; }}
QPushButton#danger {{ color: {ERR}; border-color: rgba(255,69,58,0.4); }}

QComboBox {{
    background-color: {PANEL_ALT};
    border: 1px solid {BORDER};
    border-radius: 9px;
    padding: 7px 10px;
}}
QComboBox::drop-down {{ border: none; width: 22px; }}
QComboBox QAbstractItemView {{
    background-color: {PANEL};
    border: 1px solid {BORDER};
    selection-background-color: #232B34;
    padding: 4px;
}}

QPlainTextEdit {{
    background-color: #0E1216;
    border: 1px solid {BORDER};
    border-radius: 10px;
    font-family: "JetBrains Mono", "Cascadia Mono", "DejaVu Sans Mono", monospace;
    font-size: 11px;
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
