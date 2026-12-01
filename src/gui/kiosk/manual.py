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

from . import theme
from .state import describe_result


class ManualAttendanceDialog(QDialog):
    """Let an administrator write or correct a day's attendance."""

    def __init__(self, application: Application, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._application = application
        self.setWindowTitle("Input manual")
        self.setModal(True)
        self.setStyleSheet(theme.KIOSK_STYLE)
        self.setMinimumWidth(520)

        root = QVBoxLayout(self)
        root.setContentsMargins(24, 22, 24, 22)
        root.setSpacing(12)
        title = QLabel("Input manual kehadiran")
        title.setObjectName("KioskTitle")
        title.setStyleSheet("font-size: 22px;")
        root.addWidget(title)
        hint = QLabel(
            "Gunakan formulir ini jika pegawai tidak bisa memindai wajah. "
            "Keterangan wajib diisi dan akan masuk audit."
        )
        hint.setObjectName("KioskDetail")
        hint.setWordWrap(True)
        root.addWidget(hint)

        form = QFormLayout()
        form.setSpacing(10)
        self._employee = QComboBox()
        for record in application.database.list_employees():
            suffix = "" if record.active else "  [nonaktif]"
            self._employee.addItem(
                f"{record.employee_id} · {record.full_name}{suffix}", record.employee_id
            )
        form.addRow("Pegawai", self._employee)

        self._date = QDateEdit(QDate.currentDate())
        self._date.setCalendarPopup(True)
        self._date.setDisplayFormat("yyyy-MM-dd")
        form.addRow("Tanggal", self._date)

        self._check_in = QTimeEdit(QTime(9, 0))
        self._check_in.setDisplayFormat("HH:mm")
        form.addRow("Check-in", self._check_in)

        self._check_out = QTimeEdit(QTime(17, 0))
        self._check_out.setDisplayFormat("HH:mm")
        form.addRow("Check-out", self._check_out)

        self._no_checkout = QCheckBox("Belum check-out")
        self._no_checkout.toggled.connect(lambda checked: self._check_out.setDisabled(checked))
        form.addRow("", self._no_checkout)

        self._override = QCheckBox("Buka kunci jam pulang lebih awal")
        form.addRow("", self._override)

        self._note = QLineEdit()
        self._note.setPlaceholderText("Alasan, misalnya izin atau kamera rusak")
        form.addRow("Keterangan", self._note)
        root.addLayout(form)

        self._message = QLabel()
        self._message.setObjectName("KioskDetail")
        self._message.setWordWrap(True)
        root.addWidget(self._message)

        actions = QHBoxLayout()
        actions.addStretch(1)
        cancel = QPushButton("Batal")
        cancel.setObjectName("ToolButton")
        cancel.clicked.connect(self.reject)
        actions.addWidget(cancel)
        save = QPushButton("Simpan")
        save.setObjectName("CheckInButton")
        save.clicked.connect(self._save)
        actions.addWidget(save)
        root.addLayout(actions)

    def _save(self) -> None:
        employee_id = self._employee.currentData()
        if not employee_id:
            self._message.setText("Belum ada pegawai terdaftar.")
            return
        result = self._application.attendance.manual_set(
            str(employee_id),
            self._date.date().toString("yyyy-MM-dd"),
            self._check_in.time().toString("HH:mm"),
            None if self._no_checkout.isChecked() else self._check_out.time().toString("HH:mm"),
            self._note.text(),
            self._override.isChecked(),
        )
        if result.outcome is AttendanceOutcome.RECORDED:
            self.accept()
            return
        text = describe_result(result)
        if result.required_check_out_at:
            text += f" Wajib pulang {result.required_check_out_at[11:16]}."
        self._message.setText(text)
