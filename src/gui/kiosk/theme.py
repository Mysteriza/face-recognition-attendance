"""Graphite palette with one green action colour for the kiosk.

Why these choices: graphite greys keep the screen quiet in a doorway and survive the
washed-out viewing angle of a cheap touch panel. A single muted green marks the action
that should be pressed; amber and red stay reserved for warnings and refusals. Buttons
come in one 44-pixel tool size, one 56-pixel menu size, and one 72-pixel kiosk size, so
nothing in a dialog is larger than its neighbour. No gradients, glow, or colour wash.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from PySide6.QtWidgets import QPushButton

BACKGROUND = "#121212"
SURFACE = "#1e1e1e"
SURFACE_RAISED = "#262626"
BORDER = "#3a3a3a"
TEXT = "#f1f1f1"
MUTED = "#b5b5b5"
BORDER_STRONG = "#4a4a4a"
ACCENT = "#2f7a5c"
ACCENT_HOVER = "#33805f"
ACCENT_PRESSED = "#27664e"
ACCENT_TEXT = "#ffffff"
WARNING = "#f0b95a"
DANGER = "#ef7a7a"
SUCCESS = "#5fd39a"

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
    font-size: 30px;
    font-weight: 700;
}}
QLabel#KioskDetail {{
    font-size: 18px;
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
    min-height: 44px;
    max-height: 44px;
    min-width: 96px;
    border: 1px solid transparent;
    border-radius: 8px;
    font-size: 15px;
    font-weight: 600;
    padding: 0 18px;
}}
QPushButton#CheckInButton, QPushButton#CheckOutButton {{
    min-height: 72px;
    max-height: 72px;
    border-radius: 10px;
    font-size: 22px;
    font-weight: 800;
}}
QPushButton#CheckInButton {{
    background: {ACCENT};
    color: {ACCENT_TEXT};
    border: 2px solid {ACCENT};
}}
QPushButton#CheckInButton:hover {{
    background: {ACCENT_HOVER};
    border-color: {ACCENT_HOVER};
}}
QPushButton#CheckInButton:pressed {{
    background: {ACCENT_PRESSED};
    border-color: {ACCENT_PRESSED};
}}
QPushButton#CheckInButton:disabled {{
    background: #26302b;
    color: #7f8c85;
    border-color: #26302b;
}}
QPushButton#CheckOutButton {{
    background: {SURFACE_RAISED};
    color: {TEXT};
    border: 2px solid {BORDER};
}}
QPushButton#CheckOutButton:hover {{
    background: #313131;
    border-color: {BORDER_STRONG};
}}
QPushButton#CheckOutButton:pressed {{
    background: #1a1a1a;
}}
QPushButton#CheckOutButton:disabled {{
    background: #1a1a1a;
    color: #6b6b6b;
    border-color: #2a2a2a;
}}
QPushButton#AdminButton {{
    background: transparent;
    color: {MUTED};
    border: 1px solid {BORDER};
    font-size: 14px;
}}
QPushButton#AdminButton:hover {{
    color: {TEXT};
    border-color: {BORDER_STRONG};
    background: {SURFACE};
}}
QPushButton#MenuButton, QPushButton#MenuButtonActive {{
    min-height: 56px;
    max-height: 56px;
    background: {SURFACE_RAISED};
    color: {TEXT};
    border: 1px solid {BORDER};
    font-size: 16px;
    font-weight: 700;
}}
QPushButton#MenuButton:hover {{
    background: #303030;
    border-color: {ACCENT};
}}
QPushButton#MenuButtonActive {{
    background: {ACCENT};
    border-color: {ACCENT};
    color: {ACCENT_TEXT};
}}
QPushButton#MenuButtonActive:hover {{
    background: {ACCENT_HOVER};
    border-color: {ACCENT_HOVER};
}}
QPushButton#PinKey {{
    min-height: 56px;
    max-height: 56px;
    background: {SURFACE};
    color: {TEXT};
    border: 1px solid {BORDER};
    font-size: 22px;
    font-weight: 700;
}}
QPushButton#PinKey:hover {{
    background: {SURFACE_RAISED};
    border-color: {BORDER_STRONG};
}}
QPushButton#ToolButton {{
    background: {SURFACE};
    color: {TEXT};
    border: 1px solid {BORDER};
}}
QPushButton#ToolButton:hover {{
    background: {SURFACE_RAISED};
    border-color: {BORDER_STRONG};
}}
QPushButton#ToolPrimary {{
    background: {ACCENT};
    color: {ACCENT_TEXT};
    border: 1px solid {ACCENT};
    font-weight: 700;
}}
QPushButton#ToolPrimary:hover {{
    background: {ACCENT_HOVER};
    border-color: {ACCENT_HOVER};
}}
QPushButton#ToolPrimary:pressed {{
    background: {ACCENT_PRESSED};
    border-color: {ACCENT_PRESSED};
}}
QPushButton#ToolPrimary:disabled {{
    background: #26302b;
    color: #7f8c85;
    border-color: #26302b;
}}
QPushButton#ToolDanger {{
    background: #352224;
    color: {DANGER};
    border: 1px solid #6b3a3a;
}}
QPushButton#ToolDanger:hover {{
    background: #452a2d;
    border-color: #8a474d;
}}
QPushButton#ToolDanger:disabled {{
    background: #241a1b;
    color: #7a5a5a;
    border-color: #3a2a2a;
}}
QPushButton#ToolButton:focus, QPushButton#ToolPrimary:focus,
QPushButton#ToolDanger:focus, QPushButton#MenuButton:focus,
QPushButton#MenuButtonActive:focus, QPushButton#AdminButton:focus,
QPushButton#PinKey:focus, QPushButton#CheckInButton:focus,
QPushButton#CheckOutButton:focus {{
    border-color: {TEXT};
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
QLineEdit:disabled, QComboBox:disabled, QDateEdit:disabled, QTimeEdit:disabled {{
    background: {BACKGROUND};
    color: #8a8a8a;
    border-color: #2f2f2f;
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
    selection-background-color: #2c5a47;
    selection-color: #ffffff;
}}
QTableWidget::item {{
    padding: 5px;
}}
QTableWidget::item:selected {{
    background: #2c5a47;
    color: #ffffff;
    border-top: 2px solid {SUCCESS};
    border-bottom: 2px solid {SUCCESS};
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


def tone_colour(tone: str) -> str:
    """Semantic colour for success, warning, danger, or neutral text."""
    return {
        "success": SUCCESS,
        "warning": WARNING,
        "danger": DANGER,
    }.get(tone, TEXT)


def equalise(*buttons: QPushButton) -> None:
    """Give a footer pair the same width so neither looks secondary by size."""
    width = max((button.sizeHint().width() for button in buttons), default=0)
    for button in buttons:
        button.setMinimumWidth(width)


def apply_tone(label: object, tone: str) -> None:
    """Colour a QLabel without rebuilding its stylesheet from scratch."""
    setter = getattr(label, "setStyleSheet", None)
    if callable(setter):
        setter(f"color: {tone_colour(tone)};")
