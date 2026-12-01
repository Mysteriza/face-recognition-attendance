"""Kiosk decisions: which face may act, and what the operator should read."""

from __future__ import annotations

import os
import tempfile
import unittest
from datetime import datetime
from pathlib import Path
from unittest import mock

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import QCoreApplication, QEvent, QTime
from PySide6.QtWidgets import QApplication, QMessageBox, QPushButton

from config import AttendanceConfig, DatabaseConfig, load_config
from src.application import Application
from src.attendance import AttendanceOutcome, AttendanceResult, AttendanceService
from src.database import AttendanceEntry
from src.face_recognizer import FaceState, FrameRecognition, RecognizedFace
from src.gui.kiosk.state import (
    KioskPrompt,
    describe_result,
    result_step,
    select_candidate,
)
from src.gui.kiosk.window import KioskWindow, armed_scan_config, idle_scan_config
from src.presentation import PresentationVerdict, SpoofLevel
from tests.support import make_face


def recognized(state: FaceState = FaceState.MATCHED) -> RecognizedFace:
    return RecognizedFace(
        face=make_face(),
        track_id=1,
        state=state,
        similarity=0.7,
        similarity_smoothed=0.7,
        hits=3,
        employee_id="001" if state is FaceState.MATCHED else None,
        full_name="Ana" if state is FaceState.MATCHED else None,
        presentation=PresentationVerdict(
            level=SpoofLevel.GENUINE, confidence=0.9, detail="ok", observations=8
        ),
    )


def entry(check_out_at: str | None = None) -> AttendanceEntry:
    return AttendanceEntry(
        attendance_id=1,
        employee_id="001",
        full_name="Ana",
        work_date="2026-11-16",
        first_seen="2026-11-16T09:20:00+07:00",
        last_seen="2026-11-16T09:20:00+07:00",
        sightings=1,
        status="late",
        source="kiosk",
        check_in_at="2026-11-16T09:20:00+07:00",
        check_out_at=check_out_at,
        required_check_out_at="2026-11-16T17:10:00+07:00",
        late_minutes=10,
    )


def _rgb(value: str) -> tuple[int, int, int]:
    cleaned = value.lstrip("#")
    return int(cleaned[0:2], 16), int(cleaned[2:4], 16), int(cleaned[4:6], 16)


def _luminance(value: str) -> float:
    channels = [component / 255 for component in _rgb(value)]
    linear = [
        channel / 12.92 if channel <= 0.04045 else ((channel + 0.055) / 1.055) ** 2.4
        for channel in channels
    ]
    return 0.2126 * linear[0] + 0.7152 * linear[1] + 0.0722 * linear[2]


def _contrast(foreground: str, background: str) -> float:
    first, second = _luminance(foreground), _luminance(background)
    lighter, darker = max(first, second), min(first, second)
    return (lighter + 0.05) / (darker + 0.05)


class KioskThemeTests(unittest.TestCase):
    def test_the_surfaces_are_neutral_grey(self) -> None:
        from src.gui.kiosk import theme

        for name in ("BACKGROUND", "SURFACE", "SURFACE_RAISED", "BORDER", "TEXT", "MUTED"):
            red, green, blue = _rgb(getattr(theme, name))
            with self.subTest(name=name):
                self.assertLessEqual(abs(red - green), 4)
                self.assertLessEqual(abs(green - blue), 4)

    def test_the_action_colour_keeps_white_text_readable(self) -> None:
        from src.gui.kiosk import theme

        for background in (theme.ACCENT, theme.ACCENT_HOVER, theme.ACCENT_PRESSED):
            with self.subTest(background=background):
                self.assertGreaterEqual(_contrast("#ffffff", background), 4.5)

    def test_text_and_state_colours_meet_wcag_aa(self) -> None:
        from src.gui.kiosk import theme

        pairs = (
            (theme.TEXT, theme.BACKGROUND),
            (theme.MUTED, theme.BACKGROUND),
            (theme.ACCENT_TEXT, theme.ACCENT),
            (theme.SUCCESS, theme.BACKGROUND),
            (theme.WARNING, theme.BACKGROUND),
            (theme.DANGER, theme.BACKGROUND),
        )
        for foreground, background in pairs:
            with self.subTest(foreground=foreground, background=background):
                self.assertGreaterEqual(_contrast(foreground, background), 4.5)


class CandidateTests(unittest.TestCase):
    def test_no_face_keeps_the_buttons_off(self) -> None:
        prompt = select_candidate(FrameRecognition())
        self.assertFalse(prompt.ready)
        self.assertEqual(prompt.reason, "no_face")

    def test_one_confirmed_face_is_ready(self) -> None:
        prompt = select_candidate(FrameRecognition(faces=(recognized(),)))
        self.assertTrue(prompt.ready)
        self.assertEqual(prompt.face.employee_id, "001")  # type: ignore[union-attr]

    def test_two_faces_block_the_buttons(self) -> None:
        prompt = select_candidate(FrameRecognition(faces=(recognized(), recognized())))
        self.assertFalse(prompt.ready)
        self.assertEqual(prompt.reason, "multiple")

    def test_an_unconfirmed_face_is_not_actionable(self) -> None:
        prompt = select_candidate(
            FrameRecognition(faces=(recognized(FaceState.VERIFYING),))
        )
        self.assertFalse(prompt.ready)
        self.assertEqual(prompt.reason, "verifying")

    def test_a_suspected_photo_is_not_actionable(self) -> None:
        face = recognized()
        face.presentation = PresentationVerdict(
            level=SpoofLevel.SUSPECTED, confidence=0.9, detail="flat", observations=8
        )
        prompt = select_candidate(FrameRecognition(faces=(face,)))
        self.assertFalse(prompt.ready)
        self.assertEqual(prompt.reason, "photo")

    def test_the_prompt_has_indonesian_copy(self) -> None:
        self.assertIn("kamera", KioskPrompt.for_reason("no_face").detail.lower())
        self.assertIn("satu orang", KioskPrompt.for_reason("multiple", 2).detail.lower())


class ResultCopyTests(unittest.TestCase):
    def test_a_check_in_reports_its_time(self) -> None:
        text = describe_result(AttendanceResult(AttendanceOutcome.RECORDED, entry()))
        self.assertEqual(text, "Check-in tercatat pukul 09:20.")

    def test_a_check_out_reports_its_time(self) -> None:
        text = describe_result(
            AttendanceResult(
                AttendanceOutcome.RECORDED,
                entry(check_out_at="2026-11-16T17:10:00+07:00"),
            )
        )
        self.assertEqual(text, "Check-out tercatat pukul 17:10.")

    def test_a_duplicate_check_in_reports_the_first_time(self) -> None:
        text = describe_result(
            AttendanceResult(AttendanceOutcome.ALREADY_CHECKED_IN, entry())
        )
        self.assertEqual(text, "Sudah check-in pukul 09:20.")

    def test_an_early_check_out_names_the_required_time(self) -> None:
        text = describe_result(
            AttendanceResult(
                AttendanceOutcome.TOO_EARLY,
                entry(),
                required_check_out_at="2026-11-16T17:10:00+07:00",
            )
        )
        self.assertEqual(text, "Belum waktunya pulang. Wajib check-out pukul 17:10.")

    def test_a_photo_is_explained(self) -> None:
        text = describe_result(AttendanceResult(AttendanceOutcome.PHOTO_REJECTED))
        self.assertIn("foto", text.lower())

    def test_the_next_step_matches_the_outcome(self) -> None:
        early = AttendanceResult(AttendanceOutcome.TOO_EARLY, entry())
        self.assertIn("jam wajib", result_step(early))
        recorded = AttendanceResult(AttendanceOutcome.RECORDED, entry())
        self.assertIn("CHECK-IN", result_step(recorded))
        english = result_step(early, "en")
        self.assertIn("Too early", english)


class KioskWindowTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        existing = QApplication.instance()
        cls.app = existing if isinstance(existing, QApplication) else QApplication([])
        cls._directory = tempfile.TemporaryDirectory()
        base = load_config()
        cls.config = base.replace(
            source_path=Path(cls._directory.name) / "config.yaml",
            database=DatabaseConfig(
                path=str(Path(cls._directory.name) / "faces.db")
            ),
        )

    @classmethod
    def tearDownClass(cls) -> None:
        cls._directory.cleanup()

    def setUp(self) -> None:
        self._test_dir = tempfile.TemporaryDirectory()
        self.addCleanup(self._test_dir.cleanup)
        config = self.config.replace(
            database=DatabaseConfig(
                path=str(Path(self._test_dir.name) / "faces.db")
            )
        )
        self.application = Application(config, use_settings=False)
        self.window = KioskWindow(self.application)
        self.addCleanup(self._dispose)

    def _dispose(self) -> None:
        self.window.stop()
        self.window.deleteLater()
        QCoreApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)
        self.application.close()

    def test_both_actions_start_ready(self) -> None:
        self.assertTrue(self.window._check_in.isEnabled())
        self.assertTrue(self.window._check_out.isEnabled())
        self.assertIn("Siap menerima", self.window._status.text())

    def test_an_early_checkout_explains_the_required_time(self) -> None:
        result = AttendanceResult(
            AttendanceOutcome.TOO_EARLY,
            entry(),
            required_check_out_at="2026-11-16T17:10:00+07:00",
        )
        self.window._show_result(result, recognized())
        self.assertIn("17:10", self.window._status.text())
        self.assertTrue(self.window._check_in.isEnabled())

    def test_the_admin_dialogs_build_without_a_display(self) -> None:
        from src.admin_pin import AdminPinStore
        from src.gui.kiosk.admin import ManualAttendanceDialog, PinDialog

        store = AdminPinStore(self.application.database)
        store.set_pin("123456")
        gate = PinDialog(store)
        manual = ManualAttendanceDialog(self.application)
        try:
            self.assertEqual(gate.windowTitle(), "Masukkan PIN admin")
            self.assertEqual(manual.windowTitle(), "Input manual kehadiran")
        finally:
            gate.deleteLater()
            manual.deleteLater()

    def test_the_pose_guide_paints_every_stage(self) -> None:
        from src.gui.kiosk.pose_guide import PoseGuide

        guide = PoseGuide()
        guide.resize(200, 240)
        for stage in ("Front", "Turn left", "Turn right", "Tilt", "Closer"):
            guide.set_stage(stage)
            self.assertFalse(guide.grab().isNull())
        guide.deleteLater()

    def test_the_language_dialog_switches_the_kiosk(self) -> None:
        from src.gui.kiosk.admin import LanguageDialog

        dialog = LanguageDialog(self.application)
        dialog._choose("en")
        self.assertEqual(self.application.config.ui.language, "en")

        self.window._config = self.application.config
        self.window._language = "en"
        self.window._render_idle(force=True)
        self.assertEqual(self.window._status.text(), "Ready for attendance")
        self.assertEqual(self.window._check_in.text(), "CHECK-IN")
        self.assertEqual(self.window._admin.text(), "ADMIN")
        dialog.deleteLater()

    def test_the_pin_dialog_creates_and_unlocks(self) -> None:
        from PySide6.QtWidgets import QDialog

        from src.admin_pin import AdminPinStore
        from src.gui.kiosk.admin import PinDialog

        store = AdminPinStore(self.application.database)
        setup = PinDialog(store)
        setup._pin.setText("123456")
        setup._confirm.setText("123456")  # type: ignore[union-attr]
        setup._submit()
        self.assertTrue(store.exists)
        self.assertEqual(setup.result(), QDialog.DialogCode.Accepted)

        unlock = PinDialog(store)
        unlock._pin.setText("123456")
        unlock._submit()
        self.assertEqual(unlock.result(), QDialog.DialogCode.Accepted)
        setup.deleteLater()
        unlock.deleteLater()

    def test_the_new_admin_views_build_without_a_camera(self) -> None:
        from src.gui.kiosk.admin import (
            AdminAttendanceDialog,
            AdminEnrollmentDialog,
            AdminMenuDialog,
        )
        from src.gui.kiosk.attendance_view import AttendancePanel
        from src.gui.kiosk.enrollment_view import EnrollmentPanel

        panel = AttendancePanel(self.application)
        self.assertEqual(panel._table.rowCount(), 0)
        self.assertIn("Belum ada", panel._summary.text())

        enrollment = EnrollmentPanel(self.application)
        enrollment._start_capture()
        self.assertIn("Nama wajib", enrollment._status.text())

        attendance_dialog = AdminAttendanceDialog(self.application)
        enrollment_dialog = AdminEnrollmentDialog(self.application)
        menu_dialog = AdminMenuDialog(self.application)
        try:
            self.assertEqual(attendance_dialog.windowTitle(), "Daftar hadir")
            self.assertEqual(enrollment_dialog.windowTitle(), "Registrasi wajah")
            self.assertEqual(menu_dialog.windowTitle(), "Menu Admin")
        finally:
            enrollment_dialog.close()
            menu_dialog.deleteLater()
            attendance_dialog.deleteLater()
            enrollment.deleteLater()
            panel.deleteLater()

    def test_idle_scan_never_undoes_a_slow_tier(self) -> None:
        from config import RecognitionConfig

        slow = RecognitionConfig(detection_interval=4, embedding_interval_seconds=1.0)
        idle = idle_scan_config(slow)
        self.assertEqual(idle.detection_interval, 4)
        self.assertEqual(idle.embedding_interval_seconds, 1.0)
        dense = idle_scan_config(
            RecognitionConfig(detection_interval=1, embedding_interval_seconds=0.1)
        )
        self.assertEqual(dense.detection_interval, 3)
        self.assertEqual(dense.embedding_interval_seconds, 0.75)

    def test_an_armed_scan_reacts_on_every_frame(self) -> None:
        from config import RecognitionConfig

        armed = armed_scan_config(
            RecognitionConfig(detection_interval=4, embedding_interval_seconds=1.0)
        )
        self.assertEqual(armed.detection_interval, 1)
        self.assertEqual(armed.embedding_interval_seconds, 0.3)

    def test_attendance_selection_enables_edit_and_shows_the_row(self) -> None:
        from src.database import FaceSample
        from src.gui.kiosk.attendance_view import AttendancePanel
        from tests.support import unit_vector

        self.application.database.add_employee(
            "001", "Ana", [FaceSample(embedding=unit_vector(1, 8))]
        )
        self.application.attendance.manual_set(
            "001", self.application.attendance.today(), "09:20", "17:10", "koreksi"
        )
        panel = AttendancePanel(self.application, on_edit=lambda: None)
        panel._table.selectRow(0)
        chosen = panel.selected_entry()
        assert chosen is not None
        self.assertTrue(panel._edit.isEnabled())
        self.assertIn("001", panel._selection.text())
        panel.refresh()
        again = panel.selected_entry()
        assert again is not None
        self.assertEqual(again.attendance_id, chosen.attendance_id)
        panel.deleteLater()

    def test_buttons_in_one_dialog_share_a_height(self) -> None:
        from src.gui.kiosk.admin import AdminAttendanceDialog, AdminMenuDialog

        for dialog, expected in (
            (AdminAttendanceDialog(self.application), 46),
            (AdminMenuDialog(self.application), 58),
        ):
            with self.subTest(dialog=dialog.windowTitle()):
                dialog.show()
                QApplication.processEvents()
                heights = {button.height() for button in dialog.findChildren(QPushButton)}
                self.assertEqual(heights, {expected})
            dialog.close()
            dialog.deleteLater()

    def test_manual_early_checkout_names_the_due_time_once(self) -> None:
        from src.database import FaceSample
        from src.gui.kiosk.manual import ManualAttendanceDialog
        from tests.support import unit_vector

        self.application.database.add_employee(
            "001", "Ana", [FaceSample(embedding=unit_vector(1, 8))]
        )
        dialog = ManualAttendanceDialog(self.application)
        dialog._check_in.setTime(QTime(9, 20))
        dialog._check_out.setTime(QTime(17, 0))
        dialog._note.setText("koreksi")
        dialog._save()
        text = dialog._message.text()
        self.assertIn("Wajib check-out pukul 17:10", text)
        self.assertEqual(text.count("17:10"), 1)
        dialog.deleteLater()

    def test_a_footer_pair_is_the_same_width(self) -> None:
        from src.gui.kiosk.manual import ManualAttendanceDialog

        dialog = ManualAttendanceDialog(self.application)
        dialog.show()
        QApplication.processEvents()
        footer = [
            button
            for button in dialog.findChildren(QPushButton)
            if button.objectName() in ("ToolButton", "ToolPrimary")
        ]
        self.assertEqual(len(footer), 2)
        self.assertEqual(footer[0].width(), footer[1].width())
        dialog.close()
        dialog.deleteLater()

    def test_select_all_enables_bulk_delete_and_blocks_edit(self) -> None:
        from src.database import FaceSample
        from src.gui.kiosk.attendance_view import AttendancePanel
        from tests.support import unit_vector

        for index, name in ((1, "Ana"), (2, "Budi")):
            self.application.database.add_employee(
                f"{index:03d}", name, [FaceSample(embedding=unit_vector(index, 8))]
            )
            self.application.attendance.manual_set(
                f"{index:03d}", self.application.attendance.today(), "09:20", "17:10", "koreksi"
            )
        panel = AttendancePanel(self.application, on_edit=lambda: None)
        panel._select_all.click()
        self.assertEqual(len(panel.selected_entries()), 2)
        self.assertFalse(panel._edit.isEnabled())
        self.assertTrue(panel._delete.isEnabled())
        self.assertEqual(panel._delete.text(), "Hapus 2 baris")
        self.assertIn("2 baris dipilih", panel._selection.text())
        self.assertEqual(panel._select_all.text(), "Batalkan pilihan")
        panel._select_all.click()
        self.assertEqual(panel.selected_entries(), [])
        panel.deleteLater()

    def test_deleting_several_rows_removes_every_one(self) -> None:
        from src.database import FaceSample
        from src.gui.kiosk.attendance_view import AttendancePanel
        from tests.support import unit_vector

        for index, name in ((1, "Ana"), (2, "Budi")):
            self.application.database.add_employee(
                f"{index:03d}", name, [FaceSample(embedding=unit_vector(index, 8))]
            )
            self.application.attendance.manual_set(
                f"{index:03d}", self.application.attendance.today(), "09:20", "17:10", "koreksi"
            )
        panel = AttendancePanel(self.application, on_edit=lambda: None)
        panel._table.selectAll()
        with mock.patch(
            "src.gui.kiosk.attendance_view.QMessageBox.question",
            return_value=QMessageBox.StandardButton.Yes,
        ):
            panel._delete_selected()
        self.assertEqual(self.application.attendance.day(), [])
        self.assertEqual(panel._table.rowCount(), 0)
        self.assertIn("2 baris dihapus", panel._message.text())
        panel.deleteLater()

    def test_the_edit_dialog_starts_from_the_selected_row(self) -> None:
        from src.database import FaceSample
        from src.gui.kiosk.manual import ManualAttendanceDialog
        from tests.support import unit_vector

        self.application.database.add_employee(
            "001", "Ana", [FaceSample(embedding=unit_vector(1, 8))]
        )
        self.application.attendance.manual_set(
            "001", self.application.attendance.today(), "09:20", "17:10", "koreksi"
        )
        entry = self.application.attendance.day()[0]
        dialog = ManualAttendanceDialog(self.application, entry=entry)
        try:
            self.assertEqual(dialog.windowTitle(), "Edit kehadiran")
            self.assertFalse(dialog._employee.isEnabled())
            self.assertFalse(dialog._date.isEnabled())
            self.assertEqual(dialog._note.text(), "koreksi")
        finally:
            dialog.deleteLater()

    def test_cancel_works_after_registration_is_complete(self) -> None:
        from src.gui.kiosk.enrollment_view import EnrollmentPanel

        enrollment = EnrollmentPanel(self.application)
        enrollment._finish_capture()
        self.assertTrue(enrollment._save_button.isEnabled())
        self.assertTrue(enrollment._cancel_button.isEnabled())
        enrollment._cancel_capture()
        self.assertFalse(enrollment._save_button.isEnabled())
        self.assertTrue(enrollment._start_button.isEnabled())
        self.assertIn("Dibatalkan", enrollment._status.text())
        enrollment.deleteLater()

    def _seat_employee(self) -> None:
        from src.database import FaceSample
        from tests.support import unit_vector

        self.application.database.add_employee(
            "001", "Ana", [FaceSample(embedding=unit_vector(1, 8))]
        )
        self._now = datetime(2026, 11, 16, 8, 55).astimezone()
        self.window._attendance = AttendanceService(
            self.application.database,
            AttendanceConfig(work_start="09:00", work_end="17:00", late_after_minutes=10),
            lambda: self._now,
        )

    def test_arming_then_one_face_saves_and_rearms_for_the_next_person(self) -> None:
        self._seat_employee()
        self.window._check_in.click()
        self.assertEqual(self.window._armed, "check_in")
        self.assertEqual(self.window._check_in.text(), "BATAL")
        self.assertFalse(self.window._check_out.isEnabled())

        frame = FrameRecognition(faces=(recognized(),))
        self.window._handle_recognition(frame, now=10.0)
        self.assertEqual(self.window._attendance.day("2026-11-16"), [])
        self.window._handle_recognition(frame, now=10.5)

        entries = self.window._attendance.day("2026-11-16")
        self.assertEqual(len(entries), 1)
        self.assertIn("Check-in tercatat", self.window._status.text())
        self.assertIsNone(self.window._armed)
        self.assertTrue(self.window._check_in.isEnabled())
        self.assertTrue(self.window._check_out.isEnabled())
        self.assertEqual(self.window._check_in.text(), "CHECK-IN")

    def test_an_armed_scan_expires_instead_of_waiting_forever(self) -> None:
        self._seat_employee()
        self.window._check_in.click()
        self.window._armed_until = 0
        self.window._tick()
        self.assertIsNone(self.window._armed)
        self.assertIn("Waktu pindai habis", self.window._status.text())

    def test_a_face_is_recognised_before_check_in_without_saving(self) -> None:
        self._seat_employee()
        frame = FrameRecognition(faces=(recognized(),))
        self.window._handle_recognition(frame, now=1.0)
        self.assertEqual(self.window._attendance.day("2026-11-16"), [])
        self.assertEqual(self.window._status.text(), "Ana")
        self.assertIn("Klik CHECK-IN", self.window._detail.text())
        self.assertTrue(self.window._check_in.isEnabled())
        self.assertIsNone(self.window._armed)

    def test_auto_save_waits_when_more_than_one_face_is_visible(self) -> None:
        self._seat_employee()
        self.window._check_in.click()
        two = FrameRecognition(faces=(recognized(), recognized()))
        self.window._handle_recognition(two, now=10.0)
        self.window._handle_recognition(two, now=10.5)
        self.assertEqual(self.window._attendance.day("2026-11-16"), [])
        self.assertIn("Terlalu banyak wajah", self.window._status.text())

        one = FrameRecognition(faces=(recognized(),))
        self.window._handle_recognition(one, now=11.0)
        self.window._handle_recognition(one, now=11.5)
        self.assertEqual(len(self.window._attendance.day("2026-11-16")), 1)

    def test_a_different_face_restarts_the_stability_window(self) -> None:
        from src.database import FaceSample
        from tests.support import unit_vector

        self._seat_employee()
        self.application.database.add_employee(
            "002", "Bob", [FaceSample(embedding=unit_vector(2, 8))]
        )
        self.window._check_in.click()
        first = recognized()
        second = recognized()
        second.employee_id = "002"
        second.full_name = "Bob"
        self.window._handle_recognition(FrameRecognition(faces=(first,)), now=10.0)
        self.window._handle_recognition(FrameRecognition(faces=(second,)), now=10.4)
        self.assertEqual(self.window._attendance.day("2026-11-16"), [])
        self.window._handle_recognition(FrameRecognition(faces=(second,)), now=10.8)
        self.assertEqual(len(self.window._attendance.day("2026-11-16")), 1)

    def test_auto_save_ignores_a_photo(self) -> None:
        self._seat_employee()
        self.window._check_in.click()
        face = recognized()
        face.presentation = PresentationVerdict(
            level=SpoofLevel.SUSPECTED, confidence=0.9, detail="flat", observations=8
        )
        frame = FrameRecognition(faces=(face,))
        self.window._handle_recognition(frame, now=10.0)
        self.window._handle_recognition(frame, now=10.5)
        self.assertEqual(self.window._attendance.day("2026-11-16"), [])
        self.assertIn("tidak lolos", self.window._status.text())

    def test_a_duplicate_check_in_is_reported_without_a_second_row(self) -> None:
        self._seat_employee()
        self.window._attendance.check_in("001")
        self.window._check_in.click()
        frame = FrameRecognition(faces=(recognized(),))
        self.window._handle_recognition(frame, now=10.0)
        self.window._handle_recognition(frame, now=10.5)
        self.assertIn("Sudah check-in", self.window._status.text())
        self.assertEqual(len(self.window._attendance.day("2026-11-16")), 1)

    def test_checkout_auto_save_refuses_too_early(self) -> None:
        self._seat_employee()
        self.window._attendance.check_in("001")
        self._now = datetime(2026, 11, 16, 10, 0).astimezone()
        self.window._check_out.click()
        frame = FrameRecognition(faces=(recognized(),))
        self.window._handle_recognition(frame, now=10.0)
        self.window._handle_recognition(frame, now=10.5)
        self.assertIn("Belum waktunya pulang", self.window._status.text())
        self.assertIsNone(self.window._attendance.day("2026-11-16")[0].check_out_at)

    def test_bounding_boxes_cover_every_face_and_use_state_colours(self) -> None:
        faces = (recognized(), recognized(FaceState.UNKNOWN))
        overlays = self.window._overlays(FrameRecognition(faces=faces))
        self.assertEqual(len(overlays), 2)
        self.assertIn("%", overlays[0].label)
        self.assertEqual(overlays[0].color, "#5fd39a")
        self.assertEqual(overlays[1].color, "#f0b95a")

    def test_a_manual_day_is_saved_from_the_dialog(self) -> None:
        from PySide6.QtWidgets import QDialog

        from src.database import FaceSample
        from src.gui.kiosk.admin import ManualAttendanceDialog
        from tests.support import unit_vector

        self.application.database.add_employee(
            "001", "Ana", [FaceSample(embedding=unit_vector(1, 8))]
        )
        dialog = ManualAttendanceDialog(self.application)
        dialog._note.setText("kamera rusak")
        dialog._save()
        self.assertEqual(dialog.result(), QDialog.DialogCode.Accepted)
        entries = self.application.attendance.day()
        self.assertEqual(len(entries), 1)
        self.assertEqual(entries[0].note, "kamera rusak")
        self.assertEqual(entries[0].source, "manual")
        dialog.deleteLater()


if __name__ == "__main__":
    unittest.main()
