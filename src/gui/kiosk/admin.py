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
from .i18n import tr
from .layout import fit_dialog
from .manual import ManualAttendanceDialog
from .pin import PinDialog

__all__ = [
    "AdminAttendanceDialog",
    "AdminEnrollmentDialog",
    "AdminMenuDialog",
    "LanguageDialog",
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
        self._language = application.config.ui.language
        self.setWindowTitle(tr("admin.title", self._language))
        self.setModal(True)
        self.setStyleSheet(theme.KIOSK_STYLE)
        self.setMinimumSize(520, 440)

        root = QVBoxLayout(self)
        root.setContentsMargins(26, 24, 26, 24)
        root.setSpacing(12)
        title = QLabel(tr("admin.title", self._language))
        title.setObjectName("KioskTitle")
        title.setStyleSheet("font-size: 24px;")
        root.addWidget(title)
        hint = QLabel(tr("admin.hint", self._language))
        hint.setObjectName("KioskDetail")
        hint.setWordWrap(True)
        root.addWidget(hint)

        section = QLabel(tr("admin.actions", self._language))
        section.setObjectName("KioskDetail")
        root.addWidget(section)

        grid = QGridLayout()
        grid.setSpacing(10)
        actions = (
            ("admin.list", self._open_list),
            ("admin.manual", self._open_manual),
            ("admin.enroll", self._open_enrollment),
            ("admin.language", self._open_language),
        )
        for index, (key, handler) in enumerate(actions):
            button = QPushButton(tr(key, self._language))
            button.setObjectName("MenuButton")
            button.clicked.connect(handler)
            grid.addWidget(button, index // 2, index % 2)
        root.addLayout(grid)
        root.addStretch(1)

        leave = QPushButton(tr("admin.leave", self._language))
        leave.setObjectName("MenuButton")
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

    def _open_language(self) -> None:
        self._lock_timer.stop()
        try:
            dialog = LanguageDialog(self._application, self)
            if dialog.exec():
                self.accept()
        finally:
            self._touch()

    def _lock(self) -> None:
        self.reject()


class AdminAttendanceDialog(QDialog):
    """The kiosk attendance list, reachable only after the PIN."""

    def __init__(self, application: Application, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._application = application
        self._language = application.config.ui.language
        self.setWindowTitle(tr("attendance.title", self._language))
        self.setModal(True)
        self.setStyleSheet(theme.KIOSK_STYLE)
        self.setMinimumSize(720, 460)
        fit_dialog(self, 1040, 700)

        root = QVBoxLayout(self)
        root.setContentsMargins(18, 16, 18, 16)
        root.setSpacing(12)
        top = QHBoxLayout()
        title = QLabel(tr("attendance.title", self._language))
        title.setObjectName("KioskTitle")
        title.setStyleSheet("font-size: 24px;")
        top.addWidget(title)
        top.addStretch(1)
        close = QPushButton(tr("common.close", self._language))
        close.setObjectName("ToolButton")
        close.clicked.connect(self.accept)
        top.addWidget(close)
        root.addLayout(top)
        self._panel = AttendancePanel(
            application,
            on_manual=self._manual,
            on_edit=self._edit,
            language=self._language,
        )
        root.addWidget(self._panel, 1)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.setFocus()

    def _manual(self) -> None:
        dialog = ManualAttendanceDialog(self._application, self)
        if dialog.exec():
            self._panel.refresh()

    def _edit(self) -> None:
        entry = self._panel.selected_entry()
        if entry is None:
            return
        dialog = ManualAttendanceDialog(self._application, self, entry=entry)
        if dialog.exec():
            self._panel.refresh()


class AdminEnrollmentDialog(QDialog):
    """The kiosk five-pose registration flow."""

    def __init__(self, application: Application, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._language = application.config.ui.language
        self.setWindowTitle(tr("enroll.title", self._language))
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
        close = QPushButton(tr("common.close", self._language))
        close.setObjectName("ToolButton")
        close.clicked.connect(self.accept)
        actions.addWidget(close)
        root.addLayout(actions)
        self.finished.connect(lambda _result: self._panel.shutdown())

    def closeEvent(self, event) -> None:
        self._panel.shutdown()
        super().closeEvent(event)


class LanguageDialog(QDialog):
    """Choose the UI language; the admin menu closes so the kiosk can retranslate."""

    def __init__(self, application: Application, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._application = application
        self._language = application.config.ui.language
        self.setWindowTitle(tr("admin.language_title", self._language))
        self.setModal(True)
        self.setStyleSheet(theme.KIOSK_STYLE)
        self.setMinimumWidth(360)

        root = QVBoxLayout(self)
        root.setContentsMargins(24, 22, 24, 22)
        root.setSpacing(12)
        title = QLabel(tr("admin.language_title", self._language))
        title.setObjectName("KioskTitle")
        title.setStyleSheet("font-size: 22px;")
        root.addWidget(title)
        hint = QLabel(tr("admin.language_hint", self._language))
        hint.setObjectName("KioskDetail")
        hint.setWordWrap(True)
        root.addWidget(hint)

        for code, label in (("id", "Bahasa Indonesia"), ("en", "English")):
            button = QPushButton(label)
            active = code == self._language
            button.setObjectName("MenuButtonActive" if active else "MenuButton")
            button.clicked.connect(lambda _checked=False, value=code: self._choose(value))
            root.addWidget(button)

        root.addStretch(1)
        cancel = QPushButton(tr("common.cancel", self._language))
        cancel.setObjectName("MenuButton")
        cancel.clicked.connect(self.reject)
        root.addWidget(cancel)

    def _choose(self, language: str) -> None:
        self._application.save_settings({"ui": {"language": language}})
        self.accept()


def open_admin_panel(application: Application, parent: QWidget | None = None) -> None:
    """Show the PIN gate and, when it passes, the admin menu."""
    store = AdminPinStore(application.database)
    import_legacy_pin(store, application.config.database_path.parent / "admin_pin.json")
    provision_from_environment(store)
    gate = PinDialog(store, parent, language=application.config.ui.language)
    if gate.exec() != QDialog.DialogCode.Accepted:
        return
    AdminMenuDialog(application, parent).exec()
