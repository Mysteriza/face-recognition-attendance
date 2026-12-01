"""Manual attendance entry, used only after the admin PIN."""

from __future__ import annotations

from PySide6.QtCore import QDate, QTime
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QDateEdit,
    QDialog,
    QFormLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QTimeEdit,
    QVBoxLayout,
    QWidget,
)

from src.application import Application
from src.attendance import AttendanceOutcome
from src.database import AttendanceEntry

from . import theme
from .i18n import tr
from .state import describe_result


class ManualAttendanceDialog(QDialog):
    """Let an administrator write or correct a day's attendance."""

    def __init__(
        self,
        application: Application,
        parent: QWidget | None = None,
        entry: AttendanceEntry | None = None,
    ) -> None:
        super().__init__(parent)
        self._application = application
        self._editing = entry
        self._language = application.config.ui.language
        title_key = "manual.edit_title" if entry else "manual.title"
        self.setWindowTitle(tr(title_key, self._language))
        self.setModal(True)
        self.setStyleSheet(theme.KIOSK_STYLE)
        self.setMinimumWidth(520)

        root = QVBoxLayout(self)
        root.setContentsMargins(24, 22, 24, 22)
        root.setSpacing(12)
        title = QLabel(tr(title_key, self._language))
        title.setObjectName("KioskTitle")
        title.setStyleSheet("font-size: 22px;")
        root.addWidget(title)
        hint = QLabel(
            tr("manual.edit_hint" if entry else "manual.hint", self._language)
        )
        hint.setObjectName("KioskDetail")
        hint.setWordWrap(True)
        root.addWidget(hint)

        form = QFormLayout()
        form.setSpacing(10)
        self._employee = QComboBox()
        for record in application.database.list_employees():
            suffix = "" if record.active else tr("manual.inactive", self._language)
            self._employee.addItem(
                f"{record.employee_id} · {record.full_name}{suffix}", record.employee_id
            )
        form.addRow(tr("manual.employee", self._language), self._employee)

        self._date = QDateEdit(QDate.currentDate())
        self._date.setCalendarPopup(True)
        self._date.setDisplayFormat("yyyy-MM-dd")
        form.addRow(tr("manual.date", self._language), self._date)

        self._check_in = QTimeEdit(QTime(9, 0))
        self._check_in.setDisplayFormat("HH:mm")
        form.addRow(tr("manual.check_in", self._language), self._check_in)

        self._check_out = QTimeEdit(QTime(17, 0))
        self._check_out.setDisplayFormat("HH:mm")
        form.addRow(tr("manual.check_out", self._language), self._check_out)

        self._no_checkout = QCheckBox(tr("manual.no_checkout", self._language))
        self._no_checkout.toggled.connect(lambda checked: self._check_out.setDisabled(checked))
        form.addRow("", self._no_checkout)

        self._override = QCheckBox(tr("manual.override", self._language))
        form.addRow("", self._override)

        self._note = QLineEdit()
        self._note.setPlaceholderText(tr("manual.note_hint", self._language))
        form.addRow(tr("manual.note", self._language), self._note)
        root.addLayout(form)

        if entry is not None:
            self._employee.setCurrentIndex(
                max(0, self._employee.findData(entry.employee_id))
            )
            self._employee.setDisabled(True)
            self._date.setDate(QDate.fromString(entry.work_date, "yyyy-MM-dd"))
            self._date.setDisabled(True)
            check_in = QTime.fromString(entry.check_in_time, "HH:mm")
            if check_in.isValid():
                self._check_in.setTime(check_in)
            check_out = QTime.fromString(entry.check_out_time, "HH:mm")
            if check_out.isValid():
                self._check_out.setTime(check_out)
            else:
                self._no_checkout.setChecked(True)
            self._override.setChecked(entry.checkout_override)
            self._note.setText(entry.note)

        self._message = QLabel()
        self._message.setObjectName("KioskDetail")
        self._message.setWordWrap(True)
        root.addWidget(self._message)

        actions = QHBoxLayout()
        actions.addStretch(1)
        cancel = QPushButton(tr("common.cancel", self._language))
        cancel.setObjectName("ToolButton")
        cancel.clicked.connect(self.reject)
        actions.addWidget(cancel)
        save = QPushButton(tr("common.save", self._language))
        save.setObjectName("ToolPrimary")
        save.clicked.connect(self._save)
        actions.addWidget(save)
        theme.equalise(cancel, save)
        root.addLayout(actions)

    def _say(self, text: str, tone: str = "neutral") -> None:
        self._message.setText(text)
        theme.apply_tone(self._message, tone)

    def _save(self) -> None:
        employee_id = (
            self._editing.employee_id
            if self._editing is not None
            else self._employee.currentData()
        )
        if not employee_id:
            self._say(tr("manual.no_employee", self._language), "warning")
            return
        work_date = (
            self._editing.work_date
            if self._editing is not None
            else self._date.date().toString("yyyy-MM-dd")
        )
        result = self._application.attendance.manual_set(
            str(employee_id),
            work_date,
            self._check_in.time().toString("HH:mm"),
            None if self._no_checkout.isChecked() else self._check_out.time().toString("HH:mm"),
            self._note.text(),
            self._override.isChecked(),
        )
        if result.outcome is AttendanceOutcome.RECORDED:
            self.accept()
            return
        text = describe_result(result, self._language)
        tone = {
            AttendanceOutcome.ERROR: "danger",
            AttendanceOutcome.TOO_EARLY: "warning",
            AttendanceOutcome.NOTE_REQUIRED: "warning",
        }.get(result.outcome, "warning")
        self._say(text, tone)
