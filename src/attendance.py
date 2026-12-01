"""Daily attendance: explicit check-in, check-out, and admin corrections.

The rules are deliberately boring, because attendance is the part people argue
about:

* check-in and check-out are written once per calendar day, guaranteed by a unique
  constraint and a conditional update in the database, not by UI state;
* check-in after the start time plus the grace period is ``late`` by whole minutes;
* the required check-out is stored at check-in, so later configuration changes do
  not rewrite the obligation for that day;
* a check-out before that time is refused unless an administrator supplies a reason;
* a face flagged by the presentation check is refused while ``require_live_face`` is
  on, which stops a photo on a phone from clocking somebody in.

The clock is the machine's clock. This is a local system: if the workstation clock is
wrong, the attendance is wrong, and the documentation says so instead of pretending
otherwise.
"""

from __future__ import annotations

import csv
import logging
import math
from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, date, datetime, time, timedelta
from enum import StrEnum
from pathlib import Path

from config import AttendanceConfig

from .database import AttendanceEntry, FaceDatabase
from .permissions import prepare_private_file, restrict_to_owner
from .presentation import PresentationVerdict

logger = logging.getLogger(__name__)

STATUS_PRESENT = "present"
STATUS_LATE = "late"
CSV_COLUMNS = (
    "work_date",
    "employee_id",
    "full_name",
    "check_in_at",
    "check_out_at",
    "required_check_out_at",
    "late_minutes",
    "status",
    "note",
    "checkout_override",
    "source",
)

# Excel and LibreOffice execute a cell that starts with one of these characters.
# A name or note is entered by an administrator, but the CSV is opened by someone
# else, so the export must not hand a spreadsheet an executable formula.
FORMULA_PREFIXES = ("=", "+", "-", "@", "\t", "\r")


def csv_safe(value: object) -> object:
    """Neutralise a cell a spreadsheet would treat as a formula."""
    if isinstance(value, str) and value.startswith(FORMULA_PREFIXES):
        return "'" + value
    return value


class AttendanceOutcome(StrEnum):
    """Machine-readable result of an explicit kiosk or admin action."""

    RECORDED = "recorded"
    ALREADY_CHECKED_IN = "already_checked_in"
    ALREADY_CHECKED_OUT = "already_checked_out"
    NOT_CHECKED_IN = "not_checked_in"
    TOO_EARLY = "too_early"
    PHOTO_REJECTED = "photo_rejected"
    OVERRIDE_REASON_REQUIRED = "override_reason_required"
    NOTE_REQUIRED = "note_required"
    DISABLED = "disabled"
    ERROR = "error"


@dataclass(frozen=True)
class AttendanceResult:
    """Result of one explicit check-in, check-out, or manual entry."""

    outcome: AttendanceOutcome
    entry: AttendanceEntry | None = None
    message: str = ""
    required_check_out_at: str | None = None

    @property
    def recorded(self) -> bool:
        return self.outcome is AttendanceOutcome.RECORDED


def local_now() -> datetime:
    return datetime.now(UTC).astimezone()


class AttendanceService:
    """Record presence once per day and answer attendance questions."""

    def __init__(
        self,
        database: FaceDatabase,
        config: AttendanceConfig,
        clock: Callable[[], datetime] | None = None,
    ) -> None:
        self._database = database
        self._config = config
        self._clock = clock or local_now

    @property
    def config(self) -> AttendanceConfig:
        return self._config

    def today(self) -> str:
        return self._clock().date().isoformat()

    def late_minutes(self, moment: datetime) -> int:
        """Whole minutes past the cutoff, rounded up; zero while on time."""
        cutoff = self._cutoff(moment)
        if moment <= cutoff:
            return 0
        return math.ceil((moment - cutoff).total_seconds() / 60.0)

    def _cutoff(self, moment: datetime) -> datetime:
        start = self._config.start_time()
        beginning = moment.replace(
            hour=start.hour, minute=start.minute, second=0, microsecond=0
        )
        return beginning + timedelta(minutes=self._config.late_after_minutes)

    def required_check_out(self, moment: datetime, late_minutes: int) -> datetime:
        end = self._config.end_time()
        normal = moment.replace(hour=end.hour, minute=end.minute, second=0, microsecond=0)
        return normal + timedelta(minutes=late_minutes)

    def check_in(
        self,
        employee_id: str,
        presentation: PresentationVerdict | None = None,
        when: datetime | None = None,
    ) -> AttendanceResult:
        """Record the explicit start of the day, once."""
        blocked = self._precheck(presentation)
        if blocked is not None:
            return blocked
        moment = when or self._clock()
        late = self.late_minutes(moment)
        required = self.required_check_out(moment, late)
        status = STATUS_LATE if late else STATUS_PRESENT
        try:
            mark = self._database.check_in(
                employee_id,
                moment.date().isoformat(),
                moment.isoformat(timespec="seconds"),
                late,
                required.isoformat(timespec="seconds"),
                status,
            )
        except Exception as exc:  # noqa: BLE001 - a bad write must not stop the kiosk
            logger.warning("Check-in failed for %s: %s", employee_id, exc)
            return AttendanceResult(AttendanceOutcome.ERROR, message=str(exc))
        if not mark.created:
            return AttendanceResult(
                AttendanceOutcome.ALREADY_CHECKED_IN,
                mark.entry,
                "Already checked in today.",
                mark.entry.required_check_out_at,
            )
        logger.info("Check-in: %s %s (%s)", employee_id, mark.entry.work_date, status)
        return AttendanceResult(
            AttendanceOutcome.RECORDED,
            mark.entry,
            "Check-in recorded.",
            mark.entry.required_check_out_at,
        )

    def check_out(
        self,
        employee_id: str,
        when: datetime | None = None,
        override_reason: str | None = None,
    ) -> AttendanceResult:
        """Record the end of the day, refusing to end it early unless overridden."""
        blocked = self._precheck(None)
        if blocked is not None:
            return blocked
        moment = when or self._clock()
        work_date = moment.date().isoformat()
        try:
            entry = self._database.attendance_entry_for(employee_id, work_date)
        except Exception as exc:  # noqa: BLE001 - a bad read must not stop the kiosk
            logger.warning("Check-out lookup failed for %s: %s", employee_id, exc)
            return AttendanceResult(AttendanceOutcome.ERROR, message=str(exc))
        if entry is None:
            return AttendanceResult(
                AttendanceOutcome.NOT_CHECKED_IN,
                message="No check-in for today.",
            )
        if entry.check_out_at:
            return AttendanceResult(
                AttendanceOutcome.ALREADY_CHECKED_OUT,
                entry,
                "Already checked out today.",
                entry.required_check_out_at,
            )
        required = self._required_moment(
            entry.check_in_at or entry.first_seen, moment, entry
        )
        if required is None:
            return AttendanceResult(
                AttendanceOutcome.ERROR, entry, "The check-in time could not be read."
            )
        override = False
        note = ""
        if moment < required:
            if override_reason is None:
                return AttendanceResult(
                    AttendanceOutcome.TOO_EARLY,
                    entry,
                    "The working time is not complete.",
                    required.isoformat(timespec="seconds"),
                )
            note = override_reason.strip()
            if not note:
                return AttendanceResult(
                    AttendanceOutcome.OVERRIDE_REASON_REQUIRED,
                    entry,
                    "An override needs a reason.",
                    required.isoformat(timespec="seconds"),
                )
            override = True
        try:
            updated = self._database.check_out(
                employee_id,
                work_date,
                moment.isoformat(timespec="seconds"),
                note=note,
                override=override,
            )
        except Exception as exc:  # noqa: BLE001 - a bad write must not stop the kiosk
            logger.warning("Check-out failed for %s: %s", employee_id, exc)
            return AttendanceResult(AttendanceOutcome.ERROR, entry, str(exc))
        if updated is None:  # pragma: no cover - the row existed a moment ago
            return AttendanceResult(AttendanceOutcome.ERROR, entry, "The row disappeared.")
        logger.info("Check-out: %s %s", employee_id, work_date)
        return AttendanceResult(
            AttendanceOutcome.RECORDED,
            updated,
            "Check-out recorded.",
            updated.required_check_out_at,
        )

    def manual_set(
        self,
        employee_id: str,
        work_date: str,
        check_in: str,
        check_out: str | None,
        note: str,
        override: bool = False,
    ) -> AttendanceResult:
        """Write a whole day on behalf of an administrator."""
        reason = note.strip()
        if not reason:
            return AttendanceResult(
                AttendanceOutcome.NOTE_REQUIRED, message="A reason is required."
            )
        try:
            day = date.fromisoformat(work_date)
            start = time.fromisoformat(check_in)
            end = time.fromisoformat(check_out) if check_out else None
        except ValueError as exc:
            return AttendanceResult(AttendanceOutcome.ERROR, message=str(exc))
        tzinfo = self._clock().astimezone().tzinfo
        start_at = datetime.combine(day, start, tzinfo=tzinfo)
        end_at = datetime.combine(day, end, tzinfo=tzinfo) if end else None
        if end_at is not None and end_at < start_at:
            return AttendanceResult(
                AttendanceOutcome.ERROR, message="Check-out is before check-in."
            )
        late = self.late_minutes(start_at)
        required = self.required_check_out(moment=start_at, late_minutes=late)
        if end_at is not None and end_at < required and not override:
            return AttendanceResult(
                AttendanceOutcome.TOO_EARLY,
                message="The working time is not complete.",
                required_check_out_at=required.isoformat(timespec="seconds"),
            )
        status = STATUS_LATE if late else STATUS_PRESENT
        try:
            entry = self._database.manual_attendance(
                employee_id,
                day.isoformat(),
                start_at.isoformat(timespec="seconds"),
                end_at.isoformat(timespec="seconds") if end_at else None,
                required.isoformat(timespec="seconds"),
                late,
                status,
                reason,
                bool(override and end_at is not None and end_at < required),
            )
        except Exception as exc:  # noqa: BLE001 - an admin action must report, not crash
            logger.warning("Manual attendance failed for %s: %s", employee_id, exc)
            return AttendanceResult(AttendanceOutcome.ERROR, message=str(exc))
        logger.info("Manual attendance: %s %s", employee_id, day.isoformat())
        return AttendanceResult(AttendanceOutcome.RECORDED, entry, "Saved.")

    def _precheck(self, presentation: PresentationVerdict | None) -> AttendanceResult | None:
        if not self._config.enabled:
            return AttendanceResult(AttendanceOutcome.DISABLED, message="Attendance is off.")
        if (
            self._config.require_live_face
            and presentation is not None
            and presentation.is_suspected
        ):
            return AttendanceResult(
                AttendanceOutcome.PHOTO_REJECTED,
                message="The face came from a photo or a screen.",
            )
        return None

    def _required_moment(
        self, check_in_value: str, moment: datetime, entry: AttendanceEntry
    ) -> datetime | None:
        if entry.required_check_out_at:
            try:
                stored = datetime.fromisoformat(entry.required_check_out_at)
            except ValueError:
                return None
            if stored.tzinfo is None and moment.tzinfo is not None:
                stored = stored.replace(tzinfo=moment.tzinfo)
            return stored
        try:
            started = datetime.fromisoformat(check_in_value)
        except ValueError:
            return None
        if started.tzinfo is None and moment.tzinfo is not None:
            started = started.replace(tzinfo=moment.tzinfo)
        return self.required_check_out(started, self.late_minutes(started))

    def day(self, work_date: str | None = None) -> list[AttendanceEntry]:
        return self._database.attendance_for(work_date or self.today())

    def present_count(self, work_date: str | None = None) -> int:
        try:
            return len(self.day(work_date))
        except Exception:  # noqa: BLE001 - the home tile must never raise
            return 0

    def delete(self, attendance_id: int) -> bool:
        return self._database.delete_attendance(attendance_id)

    def delete_for(self, employee_id: str, work_date: str | None = None) -> bool:
        return self._database.delete_attendance_for(employee_id, work_date or self.today())

    def export_csv(
        self, path: Path, start: date | None = None, end: date | None = None
    ) -> Path:
        """Write one row per attendance record to a UTF-8 CSV."""
        today = self._clock().date()
        first = start or today
        last = end or today
        entries = self._database.attendance_range(first.isoformat(), last.isoformat())
        target = Path(path)
        # The export is plain text with every full name in it, so it is created
        # owner-only rather than being written with the default permissions.
        prepare_private_file(target)
        restrict_to_owner(target.parent, directory=True)
        with target.open("w", encoding="utf-8-sig", newline="") as handle:
            writer = csv.writer(handle)
            writer.writerow(CSV_COLUMNS)
            for entry in entries:
                writer.writerow(
                    csv_safe(value)
                    for value in (
                        entry.work_date,
                        entry.employee_id,
                        entry.full_name,
                        entry.check_in_at or entry.first_seen,
                        entry.check_out_at or "",
                        entry.required_check_out_at or "",
                        entry.late_minutes,
                        entry.status,
                        entry.note,
                        int(entry.checkout_override),
                        entry.source,
                    )
                )
        return target

    def describe(self) -> str:
        start: time = self._config.start_time()
        end: time = self._config.end_time()
        return (
            f"{'enabled' if self._config.enabled else 'off'}, "
            f"{start.strftime('%H:%M')}-{end.strftime('%H:%M')}, "
            f"late after {self._config.late_after_minutes} min, "
            f"{'live face required' if self._config.require_live_face else 'any match'}"
        )
