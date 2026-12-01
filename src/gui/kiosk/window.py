"""Full-screen attendance kiosk: press a mode, one face, automatic save."""

from __future__ import annotations

import dataclasses
import logging
import signal
import time
from datetime import datetime

from PySide6.QtCore import Qt, QTimer
from PySide6.QtGui import QKeySequence, QShortcut
from PySide6.QtWidgets import (
    QApplication,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from src.application import Application
from src.attendance import AttendanceOutcome, AttendanceResult
from src.face_recognizer import FaceState, FrameRecognition, RecognizedFace
from src.pipeline import CameraSource, DisplayPump, Mode, RecognitionPipeline

from . import theme
from .admin import open_admin_panel
from .state import KioskCandidate, KioskPrompt, describe_result, select_candidate
from .video import FaceOverlay, PreviewPainter, VideoView

logger = logging.getLogger(__name__)

_RESULT_SECONDS = 6.0
_SINGLE_STABLE_SECONDS = 0.35
_ARM_TIMEOUT_SECONDS = 30.0
_DAYS = ("Senin", "Selasa", "Rabu", "Kamis", "Jumat", "Sabtu", "Minggu")
_MONTHS = (
    "Jan", "Feb", "Mar", "Apr", "Mei", "Jun",
    "Jul", "Agu", "Sep", "Okt", "Nov", "Des",
)


def clock_text(moment: datetime) -> str:
    zone = moment.tzname() or "WIB"
    return (
        f"{_DAYS[moment.weekday()]}, {moment.day} {_MONTHS[moment.month - 1]} "
        f"{moment.year} · {moment:%H:%M:%S} {zone}"
    )


class KioskWindow(QWidget):
    """Camera preview, two modes, and an admin button behind a PIN."""

    def __init__(self, application: Application) -> None:
        super().__init__()
        self._application = application
        self._config = application.config
        self._attendance = application.attendance
        self._pipeline: RecognitionPipeline | None = None
        self._pump: DisplayPump | None = None
        self._session = None
        self._candidate = KioskCandidate(None, "no_face")
        self._armed: str | None = None
        self._armed_until = 0.0
        self._single_since: float | None = None
        self._single_face_id: str | None = None
        self._result_until = 0.0
        self._result_active = False
        self._started = False
        self._last_prompt_key = ""

        self.setObjectName("KioskRoot")
        self.setWindowTitle(self._config.ui.window_title)
        self.setStyleSheet(theme.KIOSK_STYLE)
        self._build_ui()
        self._shortcuts()

        self._timer = QTimer(self)
        self._timer.setInterval(16)
        self._timer.timeout.connect(self._tick)

        self._clock = QTimer(self)
        self._clock.setInterval(500)
        self._clock.timeout.connect(self._refresh_clock)
        self._refresh_clock()
        self._refresh_footer()
        self._clock.start()
        self._render_idle(force=True)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.setFocus()

    def _build_ui(self) -> None:
        root = QVBoxLayout(self)
        root.setContentsMargins(26, 20, 26, 20)
        root.setSpacing(14)

        header = QHBoxLayout()
        title = QLabel("Absensi Wajah")
        title.setObjectName("KioskTitle")
        header.addWidget(title)
        header.addStretch(1)
        self._clock_label = QLabel()
        self._clock_label.setObjectName("KioskClock")
        self._clock_label.setAlignment(
            Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter
        )
        header.addWidget(self._clock_label)
        root.addLayout(header)

        self._video = VideoView("Kamera belum siap")
        root.addWidget(self._video, 1)
        self._preview = PreviewPainter(self._video)

        status_card = QWidget()
        status_layout = QVBoxLayout(status_card)
        status_layout.setContentsMargins(4, 6, 4, 0)
        status_layout.setSpacing(4)
        self._step = QLabel()
        self._step.setObjectName("KioskDetail")
        status_layout.addWidget(self._step)
        self._status = QLabel()
        self._status.setObjectName("KioskStatus")
        self._status.setWordWrap(True)
        self._status.setMinimumHeight(64)
        self._status.setAlignment(
            Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter
        )
        status_layout.addWidget(self._status)
        self._detail = QLabel()
        self._detail.setObjectName("KioskDetail")
        self._detail.setWordWrap(True)
        status_layout.addWidget(self._detail)
        root.addWidget(status_card)

        actions = QHBoxLayout()
        actions.setSpacing(12)
        self._check_in = QPushButton("CHECK-IN")
        self._check_in.setObjectName("CheckInButton")
        self._check_in.clicked.connect(self._on_check_in)
        actions.addWidget(self._check_in, 1)

        self._check_out = QPushButton("CHECK-OUT")
        self._check_out.setObjectName("CheckOutButton")
        self._check_out.clicked.connect(self._on_check_out)
        actions.addWidget(self._check_out, 1)

        self._admin = QPushButton("ADMIN")
        self._admin.setObjectName("AdminButton")
        self._admin.clicked.connect(self._open_admin)
        actions.addWidget(self._admin, 0)
        root.addLayout(actions)

        footer = QHBoxLayout()
        self._footer = QLabel()
        self._footer.setObjectName("KioskFooter")
        footer.addWidget(self._footer, 1)
        self._retry = QPushButton("COBA LAGI")
        self._retry.setObjectName("AdminButton")
        self._retry.clicked.connect(self._restart_camera)
        self._retry.hide()
        footer.addWidget(self._retry, 0)
        root.addLayout(footer)

    def _shortcuts(self) -> None:
        quit_shortcut = QShortcut(QKeySequence("Ctrl+Q"), self)
        quit_shortcut.activated.connect(self.close)
        focus_shortcut = QShortcut(QKeySequence("Ctrl+A"), self)
        focus_shortcut.activated.connect(self._open_admin)

    def start(self) -> None:
        if self._started:
            return
        self._started = True
        self._start_pipeline()
        self._timer.start()

    def stop(self) -> None:
        self._timer.stop()
        self._stop_pipeline()
        self._started = False

    def showEvent(self, event) -> None:
        super().showEvent(event)
        # Paint the window and finish Qt start-up before the model load blocks the loop.
        QTimer.singleShot(50, self._start_if_visible)

    def _start_if_visible(self) -> None:
        if self.isVisible():
            self.start()

    def closeEvent(self, event) -> None:
        self.stop()
        super().closeEvent(event)

    def _start_pipeline(self) -> None:
        camera = None
        try:
            scan = dataclasses.replace(
                self._config.recognition,
                detection_interval=min(self._config.recognition.detection_interval, 2),
                embedding_interval_seconds=min(
                    self._config.recognition.embedding_interval_seconds, 0.5
                ),
            )
            session = self._application.create_recognition_session(
                recognition_config=scan
            )
            camera = self._application.create_camera()
            camera.open()
            pipeline = RecognitionPipeline(self._config, CameraSource(camera))
            pipeline.set_recognition_session(session)
            pipeline.set_mode(Mode.IDLE)
            pipeline.start()
        except Exception as exc:  # noqa: BLE001 - the kiosk must explain, not crash
            logger.error("Kiosk camera failed: %s", exc)
            if camera is not None:
                camera.close()
            self._show_error("Kamera tidak bisa dibuka. Periksa sambungan lalu coba lagi.")
            self._retry.show()
            return
        self._session = session
        self._pipeline = pipeline
        self._pump = DisplayPump(pipeline)
        self._candidate = KioskCandidate(None, "no_face")
        self._armed = None
        self._armed_until = 0.0
        self._single_since = None
        self._single_face_id = None
        self._result_active = False
        self._result_until = 0.0
        self._retry.hide()
        self._video.clear_frame("Menunggu kamera")
        self._render_idle(force=True)

    def _stop_pipeline(self) -> None:
        if self._pipeline is not None:
            self._pipeline.close()
        self._pipeline = None
        self._pump = None
        self._session = None
        self._preview.reset()

    def _restart_camera(self) -> None:
        self._stop_pipeline()
        self._start_pipeline()

    def _on_check_in(self) -> None:
        if self._armed == "check_in":
            self._cancel_scan()
            return
        if self._armed is None:
            self._arm("check_in")

    def _on_check_out(self) -> None:
        if self._armed == "check_out":
            self._cancel_scan()
            return
        if self._armed is None:
            self._arm("check_out")

    def _arm(self, mode: str) -> None:
        self._result_active = False
        self._result_until = 0.0
        self._armed = mode
        self._armed_until = time.monotonic() + _ARM_TIMEOUT_SECONDS
        self._single_since = None
        self._single_face_id = None
        self._candidate = KioskCandidate(None, "no_face")
        self._last_prompt_key = ""
        self._video.set_overlays([])
        if self._pipeline is not None:
            if self._session is not None:
                self._session.reset()
            self._pipeline.set_mode(Mode.RECOGNIZE)
        self._set_armed_buttons(mode)
        self._render_armed(mode, force=True)

    def _cancel_scan(self) -> None:
        self._armed = None
        self._armed_until = 0.0
        self._single_since = None
        self._single_face_id = None
        self._candidate = KioskCandidate(None, "no_face")
        self._video.set_overlays([])
        if self._pipeline is not None:
            if self._session is not None:
                self._session.reset()
            self._pipeline.set_mode(Mode.IDLE)
        self._render_idle(force=True)

    def _tick(self) -> None:
        self._preview.paint(self._pipeline)
        if self._result_active:
            if time.monotonic() >= self._result_until:
                self._end_result()
            return
        if self._armed is not None:
            now = time.monotonic()
            if now >= self._armed_until:
                self._cancel_scan()
                self._step.setText("Waktu pindai habis.")
                self._set_info(
                    "Waktu pindai habis",
                    "Tekan CHECK-IN atau CHECK-OUT untuk mencoba lagi.",
                    theme.WARNING,
                )
                return
            self._poll_scan(now)

    def _poll_scan(self, now: float) -> None:
        if self._pump is None:
            return
        output = self._pump.poll()
        if output is None or output.recognition is None:
            return
        self._handle_recognition(output.recognition, now)

    def _handle_recognition(self, recognition: FrameRecognition, now: float) -> None:
        """Take one recognition result; auto-save after a stable single face."""
        if self._armed is None or self._result_active:
            return
        self._video.set_overlays(self._overlays(recognition))
        candidate = select_candidate(recognition)
        self._candidate = candidate
        self._render_candidate(candidate)
        if not candidate.ready or candidate.face is None:
            self._single_since = None
            self._single_face_id = None
            return
        employee_id = candidate.face.employee_id
        if self._single_face_id != employee_id:
            self._single_face_id = employee_id
            self._single_since = now
            return
        if self._single_since is None:
            self._single_since = now
            return
        if now - self._single_since >= _SINGLE_STABLE_SECONDS:
            self._auto_save(candidate.face)

    def _auto_save(self, face: RecognizedFace) -> None:
        employee_id = face.employee_id
        if not employee_id:  # pragma: no cover - select_candidate guarantees this
            return
        mode = self._armed
        if mode is None:
            return
        self._armed = None
        self._armed_until = 0.0
        self._single_since = None
        self._single_face_id = None
        result = (
            self._attendance.check_in(employee_id, face.presentation)
            if mode == "check_in"
            else self._attendance.check_out(employee_id)
        )
        self._show_result(result, face)

    def _overlays(self, recognition: FrameRecognition) -> list[FaceOverlay]:
        overlays: list[FaceOverlay] = []
        for face in recognition.faces:
            if face.presentation is not None and face.presentation.is_suspected:
                color = theme.DANGER
                label = "Tidak lolos"
            elif face.accepted:
                color = theme.SUCCESS
                label = face.display_name
            elif face.state is FaceState.VERIFYING:
                color = theme.WARNING
                label = "Memeriksa"
            else:
                color = theme.WARNING
                label = "Belum dikenal"
            x1, y1, x2, y2 = (float(value) for value in face.bbox)
            overlays.append(
                FaceOverlay(
                    bbox=(x1, y1, x2, y2),
                    label=label,
                    color=color,
                )
            )
        return overlays

    def _render_idle(self, *, force: bool = False) -> None:
        if not force and self._last_prompt_key == "idle":
            return
        self._last_prompt_key = "idle"
        prompt = KioskPrompt.idle()
        self._step.setText("Langkah 1 dari 2: pilih mode absensi.")
        self._set_info(prompt.headline, prompt.detail, theme.TEXT)
        self._set_idle_buttons()

    def _render_armed(self, mode: str, *, force: bool = False) -> None:
        if not force and self._last_prompt_key == f"armed:{mode}":
            return
        self._last_prompt_key = f"armed:{mode}"
        prompt = KioskPrompt.armed(mode)
        self._step.setText("Langkah 2 dari 2: pindai satu wajah.")
        self._set_info(prompt.headline, prompt.detail, theme.TEXT)

    def _render_candidate(self, candidate: KioskCandidate, *, force: bool = False) -> None:
        if candidate.ready and candidate.face is not None:
            key = f"ready:{candidate.face.employee_id}"
        elif candidate.reason == "verifying" and candidate.face is not None:
            key = f"verifying:{candidate.face.hits}"
        else:
            key = candidate.reason
        if not force and key == self._last_prompt_key:
            return
        self._last_prompt_key = key

        if candidate.ready and candidate.face is not None:
            self._set_info(
                candidate.face.display_name,
                "Wajah dikenali. Tahan posisi, absensi akan disimpan otomatis.",
                theme.SUCCESS,
            )
            return
        if candidate.reason == "verifying" and candidate.face is not None:
            required = self._config.recognition.confirmation_hits
            self._set_info(
                "Mengenali wajah",
                f"Pencocokan {candidate.face.hits} dari {required}. Tahan posisi.",
                theme.TEXT,
            )
            return
        prompt = candidate.prompt
        self._set_info(
            prompt.headline, prompt.detail, self._tone_colour(prompt.tone)
        )

    def _set_info(self, headline: str, detail: str, colour: str) -> None:
        self._status.setText(headline)
        self._detail.setText(detail)
        self._status.setStyleSheet(f"color: {colour};")

    def _set_idle_buttons(self) -> None:
        self._check_in.setText("CHECK-IN")
        self._check_out.setText("CHECK-OUT")
        self._check_in.setEnabled(True)
        self._check_out.setEnabled(True)

    def _set_armed_buttons(self, mode: str) -> None:
        if mode == "check_in":
            self._check_in.setText("BATAL")
            self._check_in.setEnabled(True)
            self._check_out.setText("CHECK-OUT")
            self._check_out.setEnabled(False)
        else:
            self._check_out.setText("BATAL")
            self._check_out.setEnabled(True)
            self._check_in.setText("CHECK-IN")
            self._check_in.setEnabled(False)

    def _tone_colour(self, tone: str) -> str:
        return {
            "ready": theme.SUCCESS,
            "warning": theme.WARNING,
            "danger": theme.DANGER,
        }.get(tone, theme.TEXT)

    def _show_result(self, result: AttendanceResult, face: RecognizedFace) -> None:
        self._status.setText(describe_result(result))
        if face.full_name:
            detail = f"{face.employee_id} · {face.full_name}"
            if result.entry is not None and result.required_check_out_at:
                detail += f" · wajib pulang {result.entry.required_check_out_time}"
            self._detail.setText(detail)
        else:
            self._detail.setText("")
        colour = {
            AttendanceOutcome.RECORDED: theme.SUCCESS,
            AttendanceOutcome.TOO_EARLY: theme.WARNING,
            AttendanceOutcome.ALREADY_CHECKED_IN: theme.WARNING,
            AttendanceOutcome.ALREADY_CHECKED_OUT: theme.WARNING,
        }.get(result.outcome, theme.DANGER)
        self._status.setStyleSheet(f"color: {colour};")
        self._step.setText(
            "Selesai. Hasil sudah dicatat."
            if result.outcome is AttendanceOutcome.RECORDED
            else "Tidak tersimpan. Baca pesan di atas."
        )
        self._set_idle_buttons()
        self._video.set_overlays([])
        self._result_active = True
        self._result_until = time.monotonic() + _RESULT_SECONDS
        if self._pipeline is not None:
            if self._session is not None:
                self._session.reset()
            self._pipeline.set_mode(Mode.IDLE)
        self._refresh_footer()

    def _end_result(self) -> None:
        self._result_active = False
        self._candidate = KioskCandidate(None, "no_face")
        self._last_prompt_key = ""
        self._render_idle(force=True)

    def _show_error(self, message: str) -> None:
        self._step.setText("Kamera tidak siap.")
        self._status.setText("Kamera bermasalah")
        self._detail.setText(message)
        self._status.setStyleSheet(f"color: {theme.DANGER};")
        self._check_in.setEnabled(False)
        self._check_out.setEnabled(False)

    def _open_admin(self) -> None:
        self._stop_pipeline()
        self._timer.stop()
        failed = False
        try:
            open_admin_panel(self._application, self)
        except Exception:  # the kiosk must recover, not crash
            logger.exception("Admin panel failed")
            failed = True
        finally:
            self._start_pipeline()
            self._timer.start()
            self._refresh_footer()
        if failed:
            self._show_error("Menu admin gagal dibuka. Coba lagi.")

    def _refresh_clock(self) -> None:
        self._clock_label.setText(clock_text(datetime.now().astimezone()))

    def _refresh_footer(self) -> None:
        try:
            identities = len(self._application.database.list_employees())
            present = self._attendance.present_count()
        except Exception:  # noqa: BLE001 - the footer must never stop the kiosk
            identities = present = 0
        self._footer.setText(
            f"Database lokal · {identities} wajah terdaftar · {present} hadir hari ini"
        )


def run_kiosk(application: Application) -> int:
    """Show the kiosk full screen and run the Qt event loop."""
    existing = QApplication.instance()
    app = existing if isinstance(existing, QApplication) else QApplication([])
    app.setApplicationName("Face ID Kiosk")
    app.setStyle("Fusion")

    previous_sigint = signal.getsignal(signal.SIGINT)
    signal.signal(signal.SIGINT, lambda *_args: app.quit())
    window = KioskWindow(application)
    try:
        window.showFullScreen()
        return app.exec()
    finally:
        signal.signal(signal.SIGINT, previous_sigint)
        window.stop()
