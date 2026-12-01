"""Admin panel: PIN gate, attendance list, manual entry, enrollment."""

from __future__ import annotations

from PySide6.QtCore import Qt, QTimer
from PySide6.QtWidgets import (
    QDialog,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from src.admin_pin import AdminPinStore, import_legacy_pin, provision_from_environment
from src.application import Application

from . import theme
from .attendance_view import AttendancePanel
from .enrollment_view import EnrollmentPanel
from .layout import fit_dialog
from .manual import ManualAttendanceDialog
from .pin import PinDialog

__all__ = [
    "AdminAttendanceDialog",
    "AdminEnrollmentDialog",
    "AdminMenuDialog",
    "ManualAttendanceDialog",
    "PinDialog",
    "open_admin_panel",
]

_LOCK_AFTER_MS = 120_000


class AdminMenuDialog(QDialog):
    """The unlocked panel. It locks itself after two minutes of inactivity."""

    def __init__(self, application: Application, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._application = application
        self.setWindowTitle("Menu Admin")
        self.setModal(True)
        self.setStyleSheet(theme.KIOSK_STYLE)
        self.setMinimumSize(520, 440)

        root = QVBoxLayout(self)
        root.setContentsMargins(26, 24, 26, 24)
        root.setSpacing(12)
        title = QLabel("Menu Admin")
        title.setObjectName("KioskTitle")
        title.setStyleSheet("font-size: 24px;")
        root.addWidget(title)
        hint = QLabel("Panel ini terkunci otomatis setelah dua menit tanpa aktivitas.")
        hint.setObjectName("KioskDetail")
        root.addWidget(hint)

        section = QLabel("Pilih tindakan")
        section.setObjectName("KioskDetail")
        root.addWidget(section)

        grid = QGridLayout()
        grid.setSpacing(10)
        actions = (
            ("Daftar hadir", self._open_list),
            ("Input manual", self._open_manual),
            ("Registrasi wajah", self._open_enrollment),
        )
        for index, (text, handler) in enumerate(actions):
            button = QPushButton(text)
            button.setObjectName("CheckOutButton")
            button.clicked.connect(handler)
            if index == 2:
                grid.addWidget(button, 1, 0, 1, 2)
            else:
                grid.addWidget(button, 0, index)
        root.addLayout(grid)
        root.addStretch(1)

        leave = QPushButton("Keluar dari menu admin")
        leave.setObjectName("AdminButton")
        leave.clicked.connect(self._lock)
        root.addWidget(leave)

        self._lock_timer = QTimer(self)
        self._lock_timer.setSingleShot(True)
        self._lock_timer.setInterval(_LOCK_AFTER_MS)
        self._lock_timer.timeout.connect(self._lock)
        self._lock_timer.start()
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.setFocus()

    def _touch(self) -> None:
        self._lock_timer.start()

    def _modal(self, dialog: QDialog) -> None:
        self._lock_timer.stop()
        try:
            dialog.exec()
        finally:
            self._touch()

    def _open_list(self) -> None:
        self._modal(AdminAttendanceDialog(self._application, self))

    def _open_manual(self) -> None:
        self._modal(ManualAttendanceDialog(self._application, self))

    def _open_enrollment(self) -> None:
        self._modal(AdminEnrollmentDialog(self._application, self))

    def _lock(self) -> None:
        self.reject()


class AdminAttendanceDialog(QDialog):
    """The kiosk attendance list, reachable only after the PIN."""

    def __init__(self, application: Application, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._application = application
        self.setWindowTitle("Daftar hadir")
        self.setModal(True)
        self.setStyleSheet(theme.KIOSK_STYLE)
        self.setMinimumSize(720, 460)
        fit_dialog(self, 1040, 700)

        root = QVBoxLayout(self)
        root.setContentsMargins(18, 16, 18, 16)
        root.setSpacing(12)
        top = QHBoxLayout()
        title = QLabel("Daftar hadir")
        title.setObjectName("KioskTitle")
        title.setStyleSheet("font-size: 24px;")
        top.addWidget(title)
        top.addStretch(1)
        close = QPushButton("Tutup")
        close.setObjectName("ToolButton")
        close.clicked.connect(self.accept)
        top.addWidget(close)
        root.addLayout(top)
        self._panel = AttendancePanel(application, on_manual=self._manual)
        root.addWidget(self._panel, 1)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.setFocus()

    def _manual(self) -> None:
        dialog = ManualAttendanceDialog(self._application, self)
        if dialog.exec():
            self._panel.refresh()


class AdminEnrollmentDialog(QDialog):
    """The kiosk five-pose registration flow."""

    def __init__(self, application: Application, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setWindowTitle("Registrasi wajah")
        self.setModal(True)
        self.setStyleSheet(theme.KIOSK_STYLE)
        self.setMinimumSize(760, 480)
        fit_dialog(self, 1080, 720)

        root = QVBoxLayout(self)
        root.setContentsMargins(18, 16, 18, 16)
        root.setSpacing(10)
        self._panel = EnrollmentPanel(application)
        root.addWidget(self._panel, 1)
        actions = QHBoxLayout()
        actions.addStretch(1)
        close = QPushButton("Tutup")
        close.setObjectName("ToolButton")
        close.clicked.connect(self.accept)
        actions.addWidget(close)
        root.addLayout(actions)
        self.finished.connect(lambda _result: self._panel.shutdown())

    def closeEvent(self, event) -> None:
        self._panel.shutdown()
        super().closeEvent(event)


def open_admin_panel(application: Application, parent: QWidget | None = None) -> None:
    """Show the PIN gate and, when it passes, the admin menu."""
    store = AdminPinStore(application.database)
    import_legacy_pin(store, application.config.database_path.parent / "admin_pin.json")
    provision_from_environment(store)
    gate = PinDialog(store, parent)
    if gate.exec() != QDialog.DialogCode.Accepted:
        return
    AdminMenuDialog(application, parent).exec()
