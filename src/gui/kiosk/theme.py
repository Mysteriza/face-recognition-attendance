"""Neutral graphite palette for the kiosk screen.

Why these choices: graphite greys keep the screen quiet in a doorway and survive the
washed-out viewing angle of a cheap touch panel; one light grey primary action marks
check-in, the frequent action; green, amber, and red appear only as state, never as
decoration. No gradients, glow, or colour wash.
"""

from __future__ import annotations

BACKGROUND = "#121212"
SURFACE = "#1e1e1e"
SURFACE_RAISED = "#262626"
BORDER = "#3a3a3a"
TEXT = "#f1f1f1"
MUTED = "#b5b5b5"
ACCENT = "#e6e6e6"
ACCENT_TEXT = "#171717"
WARNING = "#e0b36a"
DANGER = "#e69a9a"
SUCCESS = "#9ac7a6"

KIOSK_STYLE = f"""
QWidget#KioskRoot {{
    background: {BACKGROUND};
    color: {TEXT};
}}
QLabel {{
    color: {TEXT};
}}
QLabel#KioskTitle {{
    font-size: 28px;
    font-weight: 800;
    letter-spacing: 1px;
}}
QLabel#KioskClock {{
    font-size: 18px;
    color: {MUTED};
}}
QLabel#KioskStatus {{
    font-size: 22px;
    font-weight: 600;
}}
QLabel#KioskDetail {{
    font-size: 15px;
    color: {MUTED};
}}
QLabel#KioskFooter {{
    font-size: 13px;
    color: {MUTED};
}}
QFrame#VideoFrame {{
    background: #0a0a0a;
    border: 1px solid {BORDER};
    border-radius: 10px;
}}
QPushButton {{
    min-height: 64px;
    border-radius: 10px;
    font-size: 19px;
    font-weight: 800;
    padding: 10px 22px;
}}
QPushButton#CheckInButton {{
    background: {ACCENT};
    color: {ACCENT_TEXT};
    border: 2px solid {ACCENT};
}}
QPushButton#CheckInButton:hover {{
    background: #f4f4f4;
}}
QPushButton#CheckInButton:pressed {{
    background: #cfcfcf;
}}
QPushButton#CheckInButton:disabled {{
    background: #2a2a2a;
    color: #6b6b6b;
    border-color: #2a2a2a;
}}
QPushButton#CheckOutButton {{
    background: {SURFACE_RAISED};
    color: {TEXT};
    border: 2px solid {BORDER};
}}
QPushButton#CheckOutButton:hover {{
    background: #303030;
}}
QPushButton#CheckOutButton:pressed {{
    background: #1a1a1a;
}}
QPushButton#CheckOutButton:disabled {{
    background: #1b1b1b;
    color: #6b6b6b;
    border-color: #2a2a2a;
}}
QPushButton#AdminButton {{
    background: transparent;
    color: {MUTED};
    border: 1px solid {BORDER};
    min-height: 48px;
    font-size: 15px;
    font-weight: 600;
    padding: 8px 18px;
}}
QPushButton#AdminButton:hover {{
    color: {TEXT};
    border-color: {MUTED};
}}
QPushButton#PinKey {{
    background: {SURFACE};
    color: {TEXT};
    border: 1px solid {BORDER};
    min-height: 56px;
    font-size: 20px;
    font-weight: 700;
}}
QPushButton#PinKey:hover {{
    background: {SURFACE_RAISED};
}}
QPushButton#DangerButton {{
    background: #3a2222;
    color: {DANGER};
    border: 1px solid #6b3a3a;
}}
QPushButton#ToolButton {{
    background: {SURFACE};
    color: {TEXT};
    border: 1px solid {BORDER};
    min-height: 40px;
    font-size: 14px;
    font-weight: 600;
    padding: 4px 14px;
}}
QPushButton#ToolButton:hover {{
    background: {SURFACE_RAISED};
}}
QPushButton#ToolPrimary {{
    background: {ACCENT};
    color: {ACCENT_TEXT};
    border: 1px solid {ACCENT};
    min-height: 40px;
    font-size: 14px;
    font-weight: 700;
    padding: 4px 16px;
}}
QPushButton#ToolDanger {{
    background: #3a2222;
    color: {DANGER};
    border: 1px solid #6b3a3a;
    min-height: 40px;
    font-size: 14px;
    font-weight: 600;
    padding: 4px 14px;
}}
QPushButton#ToolDanger:hover {{
    background: #4a2a2a;
}}
QPushButton#CheckInButton:focus {{
    border: 3px solid {ACCENT_TEXT};
}}
QPushButton#CheckOutButton:focus, QPushButton#AdminButton:focus, QPushButton#PinKey:focus {{
    border: 2px solid {TEXT};
}}
QPushButton:focus {{
    border: 2px solid {TEXT};
}}
QDialog {{
    background: {BACKGROUND};
    color: {TEXT};
}}
QLineEdit, QComboBox, QDateEdit, QTimeEdit {{
    background: {SURFACE};
    color: {TEXT};
    border: 1px solid {BORDER};
    border-radius: 8px;
    padding: 8px 10px;
    min-height: 28px;
}}
QLineEdit:focus, QComboBox:focus, QDateEdit:focus, QTimeEdit:focus {{
    border: 2px solid {TEXT};
}}
QCheckBox {{
    color: {TEXT};
    min-height: 28px;
}}
QCheckBox::indicator {{
    width: 18px;
    height: 18px;
    border: 1px solid {BORDER};
    border-radius: 4px;
    background: {SURFACE};
}}
QCheckBox::indicator:checked {{
    background: {ACCENT};
    border-color: {ACCENT};
}}
QTableWidget {{
    background: {SURFACE};
    alternate-background-color: #191919;
    color: {TEXT};
    gridline-color: {BORDER};
    border: 1px solid {BORDER};
    selection-background-color: {SURFACE_RAISED};
    selection-color: {TEXT};
}}
QTableWidget::item {{
    padding: 5px;
}}
QHeaderView::section {{
    background: {SURFACE_RAISED};
    color: {MUTED};
    border: none;
    border-bottom: 1px solid {BORDER};
    padding: 6px;
    font-weight: 600;
}}
QTableCornerButton::section {{
    background: {SURFACE_RAISED};
    border: none;
}}
QProgressBar {{
    background: {SURFACE};
    border: 1px solid {BORDER};
    border-radius: 6px;
    min-height: 12px;
    max-height: 12px;
    text-align: center;
}}
QProgressBar::chunk {{
    background: {ACCENT};
    border-radius: 5px;
}}
QScrollBar:vertical, QScrollBar:horizontal {{
    background: {SURFACE};
    border: none;
}}
QScrollBar::handle:vertical, QScrollBar::handle:horizontal {{
    background: {BORDER};
    border-radius: 4px;
    min-height: 24px;
    min-width: 24px;
}}
"""
