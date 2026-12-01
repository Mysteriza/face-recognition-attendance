"""Attendance: once per day, late detection, and the operator corrections."""

from __future__ import annotations

import tempfile
import unittest
from datetime import datetime
from pathlib import Path

from config import AttendanceConfig
from src.attendance import AttendanceOutcome, AttendanceService
from src.database import EmployeeNotFoundError, FaceDatabase, FaceSample
from src.presentation import PresentationVerdict, SpoofLevel
from tests.support import unit_vector

MONDAY_MORNING = datetime(2026, 11, 16, 7, 50).astimezone()
MONDAY_LATE = datetime(2026, 11, 16, 8, 40).astimezone()


def sample(seed: int = 1) -> FaceSample:
    return FaceSample(embedding=unit_vector(seed, 8), det_score=0.9)


def verdict(level: SpoofLevel) -> PresentationVerdict:
    return PresentationVerdict(level=level, confidence=1.0, detail="test", observations=8)


class FakeClock:
    def __init__(self, moment: datetime) -> None:
        self.moment = moment

    def __call__(self) -> datetime:
        return self.moment

    def set(self, moment: datetime) -> None:
        self.moment = moment


class DatabaseAttendanceTests(unittest.TestCase):
    """Storage-level guarantees, without the service in the way."""

    def setUp(self) -> None:
        self._directory = tempfile.TemporaryDirectory()
        self.addCleanup(self._directory.cleanup)
        self.database = FaceDatabase(Path(self._directory.name) / "faces.db")
        self.addCleanup(self.database.close)
        self.database.add_employee("001", "Ana", [sample(1)])
        self.database.add_employee("002", "Bob", [sample(2)])

    def _check_in(self, employee_id: str, moment: datetime, work_date: str = "2026-11-16") -> None:
        self.database.check_in(
            employee_id,
            work_date,
            moment.isoformat(timespec="seconds"),
            0,
            f"{work_date}T17:00:00+07:00",
            "present",
        )

    def test_unique_constraint_holds_at_the_storage_layer(self) -> None:
        self._check_in("001", MONDAY_MORNING)
        self._check_in("001", MONDAY_LATE)
        rows = self.database.attendance_for("2026-11-16")
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0].check_in_time, "07:50")

    def test_entries_are_ordered_by_check_in(self) -> None:
        self._check_in("002", MONDAY_LATE)
        self._check_in("001", MONDAY_MORNING)
        rows = self.database.attendance_for("2026-11-16")
        self.assertEqual([row.employee_id for row in rows], ["001", "002"])

    def test_range_and_dates(self) -> None:
        self._check_in("001", MONDAY_MORNING)
        self._check_in("001", MONDAY_MORNING, work_date="2026-11-17")
        self.assertEqual(
            len(self.database.attendance_range("2026-11-16", "2026-11-17")), 2
        )
        self.assertEqual(self.database.attendance_dates(), ["2026-11-17", "2026-11-16"])

    def test_deleting_an_identity_removes_its_attendance(self) -> None:
        self._check_in("001", MONDAY_MORNING)
        self.database.delete_employee("001")
        self.assertEqual(self.database.attendance_for("2026-11-16"), [])

    def test_checking_in_an_unknown_identity_raises(self) -> None:
        with self.assertRaises(EmployeeNotFoundError):
            self._check_in("999", MONDAY_MORNING)

    def test_audit_trail_records_the_change(self) -> None:
        self._check_in("001", MONDAY_MORNING)
        actions = [action for _at, action, _detail in self.database.audit_entries()]
        self.assertIn("attendance.checkin", actions)

    def test_a_legacy_row_gains_an_explicit_check_in_time(self) -> None:
        import sqlite3

        path = Path(self._directory.name) / "legacy.db"
        with sqlite3.connect(path) as connection:
            connection.executescript(
                """
                CREATE TABLE schema_meta (key TEXT PRIMARY KEY, value TEXT NOT NULL);
                CREATE TABLE employees (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    employee_id TEXT NOT NULL UNIQUE,
                    full_name BLOB NOT NULL,
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL,
                    active INTEGER NOT NULL DEFAULT 1
                );
                CREATE TABLE attendance (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    employee_pk INTEGER NOT NULL REFERENCES employees(id) ON DELETE CASCADE,
                    work_date TEXT NOT NULL,
                    first_seen TEXT NOT NULL,
                    last_seen TEXT NOT NULL,
                    sightings INTEGER NOT NULL DEFAULT 1,
                    status TEXT NOT NULL,
                    source TEXT NOT NULL DEFAULT 'recognition',
                    UNIQUE (employee_pk, work_date)
                );
                INSERT INTO employees (employee_id, full_name, created_at, updated_at)
                VALUES ('001', 'Ana', '2026-11-16T00:00:00', '2026-11-16T00:00:00');
                INSERT INTO attendance
                    (employee_pk, work_date, first_seen, last_seen, status)
                VALUES (1, '2026-11-16', '2026-11-16T07:50:00+07:00',
                        '2026-11-16T07:50:00+07:00', 'present');
                """
            )
        database = FaceDatabase(path)
        self.addCleanup(database.close)
        entry = database.attendance_for("2026-11-16")[0]
        self.assertEqual(entry.check_in_at, entry.first_seen)
        self.assertIsNone(entry.check_out_at)
        self.assertEqual(entry.late_minutes, 0)


class KioskRulesTests(unittest.TestCase):
    """Explicit check-in and check-out rules used by the kiosk."""

    def setUp(self) -> None:
        self._directory = tempfile.TemporaryDirectory()
        self.addCleanup(self._directory.cleanup)
        self.database = FaceDatabase(Path(self._directory.name) / "faces.db")
        self.addCleanup(self.database.close)
        self.database.add_employee("001", "Ana", [sample(1)])
        self.database.add_employee("002", "Bob", [sample(2)])
        self.clock = FakeClock(MONDAY_MORNING)
        self.config = AttendanceConfig(
            work_start="09:00", work_end="17:00", late_after_minutes=10
        )
        self.service = AttendanceService(self.database, self.config, self.clock)

    def at(self, hour: int, minute: int, second: int = 0) -> None:
        self.clock.set(datetime(2026, 11, 16, hour, minute, second).astimezone())

    def entry(self):
        entries = self.service.day("2026-11-16")
        self.assertEqual(len(entries), 1)
        return entries[0]

    def time_of(self, value: str | None) -> str:
        assert value is not None
        return value[11:19]

    def test_an_on_time_check_in_creates_the_row(self) -> None:
        self.at(8, 55)
        result = self.service.check_in("001")
        self.assertIs(result.outcome, AttendanceOutcome.RECORDED)
        entry = self.entry()
        self.assertEqual(entry.status, "present")
        self.assertEqual(entry.late_minutes, 0)
        self.assertEqual(self.time_of(entry.check_in_at), "08:55:00")
        self.assertEqual(self.time_of(entry.required_check_out_at), "17:00:00")
        self.assertIsNone(entry.check_out_at)

    def test_a_late_check_in_moves_the_required_checkout(self) -> None:
        self.at(9, 20)
        result = self.service.check_in("001")
        self.assertIs(result.outcome, AttendanceOutcome.RECORDED)
        entry = self.entry()
        self.assertEqual(entry.status, "late")
        self.assertEqual(entry.late_minutes, 10)
        self.assertEqual(self.time_of(entry.required_check_out_at), "17:10:00")

    def test_lateness_is_counted_in_whole_minutes_upwards(self) -> None:
        self.at(9, 10, 1)
        self.service.check_in("001")
        self.assertEqual(self.entry().late_minutes, 1)

    def test_the_cutoff_second_is_still_on_time(self) -> None:
        self.at(9, 10, 0)
        self.service.check_in("001")
        self.assertEqual(self.entry().late_minutes, 0)

    def test_a_second_check_in_is_refused(self) -> None:
        self.at(8, 55)
        self.service.check_in("001")
        result = self.service.check_in("001")
        self.assertIs(result.outcome, AttendanceOutcome.ALREADY_CHECKED_IN)
        self.assertEqual(self.time_of(self.entry().check_in_at), "08:55:00")

    def test_checkout_before_the_required_time_is_refused(self) -> None:
        self.at(9, 20)
        self.service.check_in("001")
        self.at(17, 5)
        result = self.service.check_out("001")
        self.assertIs(result.outcome, AttendanceOutcome.TOO_EARLY)
        self.assertIsNone(self.entry().check_out_at)

    def test_checkout_at_the_required_time_is_recorded(self) -> None:
        self.at(9, 20)
        self.service.check_in("001")
        self.at(17, 10)
        result = self.service.check_out("001")
        self.assertIs(result.outcome, AttendanceOutcome.RECORDED)
        self.assertEqual(self.time_of(self.entry().check_out_at), "17:10:00")

    def test_a_second_checkout_is_refused(self) -> None:
        self.at(8, 55)
        self.service.check_in("001")
        self.at(17, 1)
        self.service.check_out("001")
        result = self.service.check_out("001")
        self.assertIs(result.outcome, AttendanceOutcome.ALREADY_CHECKED_OUT)

    def test_checkout_without_check_in_is_refused(self) -> None:
        self.at(17, 1)
        result = self.service.check_out("001")
        self.assertIs(result.outcome, AttendanceOutcome.NOT_CHECKED_IN)

    def test_admin_can_release_an_early_checkout_with_a_reason(self) -> None:
        self.at(9, 20)
        self.service.check_in("001")
        self.at(16, 0)
        result = self.service.check_out("001", override_reason="sakit")
        self.assertIs(result.outcome, AttendanceOutcome.RECORDED)
        entry = self.entry()
        self.assertTrue(entry.checkout_override)
        self.assertEqual(entry.note, "sakit")

    def test_an_override_without_a_reason_is_refused(self) -> None:
        self.at(9, 20)
        self.service.check_in("001")
        self.at(16, 0)
        result = self.service.check_out("001", override_reason="  ")
        self.assertIs(result.outcome, AttendanceOutcome.OVERRIDE_REASON_REQUIRED)

    def test_a_photo_is_refused_by_check_in(self) -> None:
        self.at(8, 55)
        result = self.service.check_in("001", verdict(SpoofLevel.SUSPECTED))
        self.assertIs(result.outcome, AttendanceOutcome.PHOTO_REJECTED)
        self.assertEqual(self.service.day("2026-11-16"), [])

    def test_disabled_attendance_refuses_both_actions(self) -> None:
        service = AttendanceService(
            self.database, AttendanceConfig(enabled=False), self.clock
        )
        self.assertIs(service.check_in("001").outcome, AttendanceOutcome.DISABLED)
        self.assertIs(service.check_out("001").outcome, AttendanceOutcome.DISABLED)

    def test_admin_can_enter_a_full_day_manually(self) -> None:
        result = self.service.manual_set(
            "002",
            "2026-11-16",
            check_in="09:20",
            check_out="17:10",
            note="kamera rusak",
        )
        self.assertIs(result.outcome, AttendanceOutcome.RECORDED)
        entry = self.entry()
        self.assertEqual(entry.employee_id, "002")
        self.assertEqual(entry.source, "manual")
        self.assertEqual(entry.late_minutes, 10)
        self.assertEqual(self.time_of(entry.required_check_out_at), "17:10:00")
        self.assertEqual(entry.note, "kamera rusak")
        actions = [action for _at, action, _detail in self.database.audit_entries()]
        self.assertIn("attendance.manual", actions)

    def test_a_manual_early_checkout_needs_the_override(self) -> None:
        result = self.service.manual_set(
            "001",
            "2026-11-16",
            check_in="09:20",
            check_out="16:00",
            note="izin",
        )
        self.assertIs(result.outcome, AttendanceOutcome.TOO_EARLY)
        overridden = self.service.manual_set(
            "001",
            "2026-11-16",
            check_in="09:20",
            check_out="16:00",
            note="izin",
            override=True,
        )
        self.assertIs(overridden.outcome, AttendanceOutcome.RECORDED)
        self.assertTrue(self.entry().checkout_override)


if __name__ == "__main__":
    unittest.main()
