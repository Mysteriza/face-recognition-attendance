"""Compact attendance list for the kiosk admin panel."""

from __future__ import annotations

from collections.abc import Callable
from datetime import date

from PySide6.QtCore import QDate, QItemSelectionModel, Qt
from PySide6.QtGui import QColor, QKeySequence, QShortcut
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
from src.database import AttendanceEntry, DatabaseError

from . import theme
from .i18n import tr

COLUMNS = (
    "attendance.id",
    "attendance.name",
    "attendance.in",
    "attendance.out",
    "attendance.due",
    "attendance.late",
    "attendance.status",
    "attendance.note",
)


class AttendancePanel(QWidget):
    """One day at a time, with export and a guarded delete of one or many rows."""

    def __init__(
        self,
        application: Application,
        parent: QWidget | None = None,
        on_manual: Callable[[], None] | None = None,
        on_edit: Callable[[], None] | None = None,
        language: str | None = None,
    ) -> None:
        super().__init__(parent)
        self._application = application
        self._on_manual = on_manual
        self._on_edit = on_edit
        self._language = language or application.config.ui.language
        self._entries: dict[int, AttendanceEntry] = {}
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
        self._date.dateChanged.connect(self._reload)
        toolbar.addWidget(QLabel(tr("attendance.date", self._language)))
        toolbar.addWidget(self._date)
        toolbar.addStretch(1)

        if self._on_manual is not None:
            manual = QPushButton(tr("admin.manual", self._language))
            manual.setObjectName("ToolPrimary")
            manual.clicked.connect(self._on_manual)
            toolbar.addWidget(manual)

        refresh = QPushButton(tr("attendance.refresh", self._language))
        refresh.setObjectName("ToolButton")
        refresh.clicked.connect(self._reload)
        toolbar.addWidget(refresh)

        export = QPushButton(tr("attendance.export", self._language))
        export.setObjectName("ToolButton")
        export.clicked.connect(self._export_month)
        toolbar.addWidget(export)
        root.addLayout(toolbar)

        self._table = QTableWidget(0, len(COLUMNS))
        self._table.setHorizontalHeaderLabels(
            [tr(key, self._language) for key in COLUMNS]
        )
        self._table.verticalHeader().setVisible(False)
        self._table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self._table.setSelectionMode(
            QAbstractItemView.SelectionMode.ExtendedSelection
        )
        self._table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self._table.setAlternatingRowColors(True)
        self._table.horizontalHeader().setStretchLastSection(True)
        for index, width in enumerate((65, 170, 75, 75, 95, 60, 80)):
            self._table.setColumnWidth(index, width)
        self._table.verticalHeader().setDefaultSectionSize(36)
        self._table.itemSelectionChanged.connect(self._sync_actions)
        self._table.itemDoubleClicked.connect(self._edit_selected)
        root.addWidget(self._table, 1)

        actions = QHBoxLayout()
        actions.setSpacing(10)
        self._selection = QLabel(tr("attendance.select_hint", self._language))
        self._selection.setObjectName("KioskDetail")
        self._selection.setWordWrap(True)
        actions.addWidget(self._selection, 1)

        self._select_all = QPushButton(tr("attendance.select_all", self._language))
        self._select_all.setObjectName("ToolButton")
        self._select_all.clicked.connect(self._toggle_select_all)
        actions.addWidget(self._select_all)

        self._edit = QPushButton(tr("attendance.edit", self._language))
        self._edit.setObjectName("ToolPrimary")
        self._edit.setEnabled(False)
        self._edit.clicked.connect(self._edit_selected)
        actions.addWidget(self._edit)

        self._delete = QPushButton(tr("attendance.delete", self._language))
        self._delete.setObjectName("ToolDanger")
        self._delete.setEnabled(False)
        self._delete.clicked.connect(self._delete_selected)
        actions.addWidget(self._delete)
        root.addLayout(actions)

        self._summary = QLabel()
        self._summary.setObjectName("KioskDetail")
        root.addWidget(self._summary)

        self._message = QLabel()
        self._message.setObjectName("KioskDetail")
        self._message.setWordWrap(True)
        root.addWidget(self._message)

        select_all = QShortcut(QKeySequence.StandardKey.SelectAll, self._table)
        select_all.setContext(Qt.ShortcutContext.WidgetWithChildrenShortcut)
        select_all.activated.connect(self._table.selectAll)

    def _say(self, text: str, tone: str = "neutral") -> None:
        self._message.setText(text)
        theme.apply_tone(self._message, tone)

    def selected_date(self) -> str:
        return self._date.date().toString("yyyy-MM-dd")

    def _reload(self, *_args: object) -> None:
        self.refresh()

    def refresh(self) -> None:
        restore = self._selected_ids()
        try:
            entries = self._application.attendance.day(self.selected_date())
        except (DatabaseError, RuntimeError) as exc:
            self._say(
                tr("attendance.read_error", self._language, error=exc), "danger"
            )
            entries = []
        self._table.clearSelection()
        self._table.setRowCount(len(entries))
        self._entries = {entry.attendance_id: entry for entry in entries}
        for row, entry in enumerate(entries):
            values = (
                entry.employee_id,
                entry.full_name,
                entry.check_in_time,
                entry.check_out_time or tr("attendance.open", self._language),
                entry.required_check_out_time or "-",
                tr("attendance.minutes", self._language, value=entry.late_minutes)
                if entry.late_minutes
                else "",
                tr(
                    "attendance.present"
                    if entry.status == "present"
                    else "attendance.late_status",
                    self._language,
                ),
                entry.note,
            )
            for column, value in enumerate(values):
                item = QTableWidgetItem(value)
                if column == 0:
                    item.setData(Qt.ItemDataRole.UserRole, entry.attendance_id)
                if column in (5, 6):
                    colour = theme.SUCCESS if entry.status == "present" else theme.WARNING
                    item.setForeground(QColor(colour))
                self._table.setItem(row, column, item)
        late = sum(1 for entry in entries if entry.status == "late")
        self._summary.setText(
            tr(
                "attendance.summary",
                self._language,
                rows=len(entries),
                late=late,
            )
            if entries
            else tr("attendance.empty", self._language)
        )
        if entries:
            theme.apply_tone(self._summary, "warning" if late else "success")
        self._restore_selection(restore)
        self._sync_actions()

    def _restore_selection(self, attendance_ids: list[int]) -> None:
        if not attendance_ids:
            return
        wanted = set(attendance_ids)
        model = self._table.selectionModel()
        for row in range(self._table.rowCount()):
            item = self._table.item(row, 0)
            if item is None or item.data(Qt.ItemDataRole.UserRole) not in wanted:
                continue
            index = self._table.model().index(row, 0)
            model.select(
                index,
                QItemSelectionModel.SelectionFlag.Select
                | QItemSelectionModel.SelectionFlag.Rows,
            )

    def _attendance_id(self, row: int) -> int | None:
        item = self._table.item(row, 0)
        if item is None:
            return None
        value = item.data(Qt.ItemDataRole.UserRole)
        return int(value) if value is not None else None

    def _selected_ids(self) -> list[int]:
        rows = sorted(index.row() for index in self._table.selectionModel().selectedRows())
        ids = (self._attendance_id(row) for row in rows)
        return [value for value in ids if value is not None]

    def selected_entries(self) -> list[AttendanceEntry]:
        return [
            entry
            for value in self._selected_ids()
            if (entry := self._entries.get(value)) is not None
        ]

    def selected_entry(self) -> AttendanceEntry | None:
        entries = self.selected_entries()
        return entries[0] if len(entries) == 1 else None

    def _sync_actions(self) -> None:
        entries = self.selected_entries()
        count = len(entries)
        self._delete.setEnabled(count > 0)
        self._delete.setText(
            tr("attendance.delete_many", self._language, count=count)
            if count > 1
            else tr("attendance.delete", self._language)
        )
        self._edit.setEnabled(count == 1 and self._on_edit is not None)
        everything = self._table.rowCount() > 0 and count == self._table.rowCount()
        self._select_all.setText(
            tr(
                "attendance.clear_selection" if everything else "attendance.select_all",
                self._language,
            )
        )
        if count == 0:
            self._selection.setText(tr("attendance.select_hint", self._language))
            theme.apply_tone(self._selection, "neutral")
        elif count == 1:
            entry = entries[0]
            self._selection.setText(
                tr(
                    "attendance.selected",
                    self._language,
                    id=entry.employee_id,
                    name=entry.full_name,
                )
            )
            theme.apply_tone(self._selection, "success")
        else:
            self._selection.setText(
                tr("attendance.selected_many", self._language, count=count)
            )
            theme.apply_tone(self._selection, "neutral")

    def _toggle_select_all(self) -> None:
        if self._table.rowCount() == 0:
            return
        if len(self._selected_ids()) == self._table.rowCount():
            self._table.clearSelection()
        else:
            self._table.selectAll()

    def _edit_selected(self, *_args: object) -> None:
        if self._on_edit is not None and self.selected_entry() is not None:
            self._on_edit()

    def _delete_selected(self) -> None:
        entries = self.selected_entries()
        if not entries:
            return
        count = len(entries)
        prompt = (
            tr("attendance.delete_confirm", self._language)
            if count == 1
            else tr("attendance.delete_many_confirm", self._language, count=count)
        )
        confirm = QMessageBox.question(
            self,
            tr("attendance.delete", self._language),
            prompt,
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No,
        )
        if confirm != QMessageBox.StandardButton.Yes:
            return
        deleted = 0
        failure: DatabaseError | None = None
        for entry in entries:
            try:
                if self._application.attendance.delete(entry.attendance_id):
                    deleted += 1
            except DatabaseError as exc:
                failure = exc
                break
        if failure is not None:
            self._say(
                tr("attendance.delete_error", self._language, error=failure), "danger"
            )
        elif deleted == count:
            self._say(
                tr(
                    "attendance.deleted" if count == 1 else "attendance.deleted_many",
                    self._language,
                    count=deleted,
                ),
                "success",
            )
        elif count == 1:
            self._say(tr("attendance.missing", self._language), "warning")
        else:
            self._say(
                tr(
                    "attendance.deleted_partial",
                    self._language,
                    done=deleted,
                    total=count,
                ),
                "warning",
            )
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
            self._say(
                tr("attendance.export_error", self._language, error=exc), "danger"
            )
            return
        self._say(
            tr("attendance.exported", self._language, path=path), "success"
        )
