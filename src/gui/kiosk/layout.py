"""Small layout helpers shared by the kiosk dialogs."""

from __future__ import annotations

from PySide6.QtWidgets import QApplication, QDialog


def fit_dialog(dialog: QDialog, width: int, height: int) -> None:
    """Open at the requested size, never larger than the touchscreen."""
    screen = QApplication.primaryScreen()
    if screen is not None:
        available = screen.availableGeometry()
        width = min(width, available.width() - 16)
        height = min(height, available.height() - 16)
    dialog.resize(width, height)
