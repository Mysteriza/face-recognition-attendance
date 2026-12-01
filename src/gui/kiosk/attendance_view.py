"""Compact attendance list for the kiosk admin panel."""

from __future__ import annotations

from collections.abc import Callable
from datetime import date

from PySide6.QtCore import QDate, Qt
from PySide6.QtWidgets import (
    QAbstractItemView,
    QDateEdit,
    QHBoxLayout,
    QLabel,
    QMessageBox,
    QPushButton,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from src.application import Application
from src.database import DatabaseError

COLUMNS = (
    "ID",
    "Nama",
    "Masuk",
    "Pulang",
    "Wajib pulang",
    "Telat",
    "Status",
    "Catatan",
)


class AttendancePanel(QWidget):
    """One day at a time, with export and a guarded delete."""

    def __init__(
        self,
        application: Application,
        parent: QWidget | None = None,
        on_manual: Callable[[], None] | None = None,
    ) -> None:
        super().__init__(parent)
        self._application = application
        self._on_manual = on_manual
        self._build_ui()
        self.refresh()

    def _build_ui(self) -> None:
        root = QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(10)

        toolbar = QHBoxLayout()
        toolbar.setSpacing(10)
        self._date = QDateEdit(QDate.currentDate())
        self._date.setCalendarPopup(True)
        self._date.setDisplayFormat("yyyy-MM-dd")
        self._date.dateChanged.connect(self.refresh)
        toolbar.addWidget(QLabel("Tanggal"))
        toolbar.addWidget(self._date)
        toolbar.addStretch(1)

        if self._on_manual is not None:
            manual = QPushButton("Input manual")
            manual.setObjectName("ToolPrimary")
            manual.clicked.connect(self._on_manual)
            toolbar.addWidget(manual)

        refresh = QPushButton("Muat ulang")
        refresh.setObjectName("ToolButton")
        refresh.clicked.connect(self.refresh)
        toolbar.addWidget(refresh)

        export = QPushButton("Ekspor bulan ini")
        export.setObjectName("ToolButton")
        export.clicked.connect(self._export_month)
        toolbar.addWidget(export)

        self._delete = QPushButton("Hapus baris")
        self._delete.setObjectName("ToolDanger")
        self._delete.setEnabled(False)
        self._delete.clicked.connect(self._delete_selected)
        toolbar.addWidget(self._delete)
        root.addLayout(toolbar)

        self._table = QTableWidget(0, len(COLUMNS))
        self._table.setHorizontalHeaderLabels(list(COLUMNS))
        self._table.verticalHeader().setVisible(False)
        self._table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self._table.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        self._table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self._table.setAlternatingRowColors(True)
        self._table.horizontalHeader().setStretchLastSection(True)
        for index, width in enumerate((65, 170, 75, 75, 95, 60, 80)):
            self._table.setColumnWidth(index, width)
        self._table.itemSelectionChanged.connect(self._sync_buttons)
        root.addWidget(self._table, 1)

        self._summary = QLabel()
        self._summary.setObjectName("KioskDetail")
        root.addWidget(self._summary)

        self._message = QLabel()
        self._message.setObjectName("KioskDetail")
        self._message.setWordWrap(True)
        root.addWidget(self._message)

    def selected_date(self) -> str:
        return self._date.date().toString("yyyy-MM-dd")

    def refresh(self) -> None:
        try:
            entries = self._application.attendance.day(self.selected_date())
        except (DatabaseError, RuntimeError) as exc:
            self._message.setText(f"Tidak bisa membaca kehadiran: {exc}")
            entries = []
        self._table.setRowCount(len(entries))
        for row, entry in enumerate(entries):
            values = (
                entry.employee_id,
                entry.full_name,
                entry.check_in_time,
                entry.check_out_time or "belum",
                entry.required_check_out_time or "-",
                f"{entry.late_minutes} mnt" if entry.late_minutes else "",
                entry.status,
                entry.note,
            )
            for column, value in enumerate(values):
                item = QTableWidgetItem(value)
                if column == 0:
                    item.setData(Qt.ItemDataRole.UserRole, entry.attendance_id)
                self._table.setItem(row, column, item)
        late = sum(1 for entry in entries if entry.status == "late")
        self._summary.setText(
            f"{len(entries)} baris, {late} telat."
            if entries
            else "Belum ada kehadiran pada tanggal ini."
        )
        self._sync_buttons()

    def _selected(self) -> int | None:
        row = self._table.currentRow()
        if row < 0:
            return None
        item = self._table.item(row, 0)
        if item is None:
            return None
        value = item.data(Qt.ItemDataRole.UserRole)
        return int(value) if value is not None else None

    def _sync_buttons(self) -> None:
        self._delete.setEnabled(self._selected() is not None)

    def _delete_selected(self) -> None:
        attendance_id = self._selected()
        if attendance_id is None:
            return
        confirm = QMessageBox.question(
            self,
            "Hapus kehadiran",
            "Hapus baris kehadiran ini? Tindakan ini tercatat di audit.",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No,
        )
        if confirm != QMessageBox.StandardButton.Yes:
            return
        try:
            deleted = self._application.attendance.delete(attendance_id)
        except DatabaseError as exc:
            self._message.setText(f"Gagal menghapus: {exc}")
            return
        self._message.setText("Baris dihapus." if deleted else "Baris sudah tidak ada.")
        self.refresh()

    def _export_month(self) -> None:
        selected = date.fromisoformat(self.selected_date())
        first = selected.replace(day=1)
        target = (
            self._application.config.attendance_dir / f"attendance-{first:%Y-%m}.csv"
        )
        try:
            path = self._application.attendance.export_csv(target, first, selected)
        except (DatabaseError, OSError) as exc:
            self._message.setText(f"Ekspor gagal: {exc}")
            return
        self._message.setText(f"Diekspor ke {path}.")
