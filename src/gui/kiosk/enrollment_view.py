"""Compact five-pose face registration for the kiosk admin panel."""

from __future__ import annotations

import logging

from PySide6.QtCore import QTimer
from PySide6.QtWidgets import (
    QApplication,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QProgressBar,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from src.application import Application
from src.database import DatabaseError, DuplicateEmployeeError
from src.face_registration import RegistrationError, SampleAttempt, SampleStatus
from src.pipeline import CameraSource, DisplayPump, RecognitionPipeline

from . import theme
from .i18n import tr
from .pose_guide import PoseGuide
from .video import FaceOverlay, PreviewPainter, VideoView

logger = logging.getLogger(__name__)

_STAGE_HINTS = {
    "id": {
        "Front": "Lihat lurus ke kamera dengan ekspresi netral.",
        "Turn left": "Putar kepala perlahan ke kiri dari sudut pandang Anda, sekitar 20 derajat.",
        "Turn right": "Putar kepala perlahan ke kanan dari sudut pandang Anda, sekitar 20 derajat.",
        "Tilt": "Miringkan kepala sedikit, mata tetap ke kamera.",
        "Closer": "Hadap lurus dan maju sedikit lebih dekat.",
    },
    "en": {
        "Front": "Look straight at the camera with a neutral expression.",
        "Turn left": "Slowly turn your head to your left, about 20 degrees.",
        "Turn right": "Slowly turn your head to your right, about 20 degrees.",
        "Tilt": "Tilt your head slightly, keeping your eyes on the camera.",
        "Closer": "Face the camera and move a little closer.",
    },
}


class EnrollmentPanel(QWidget):
    """Collect five poses and save one identity without leaving the kiosk."""

    def __init__(self, application: Application, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._application = application
        self._language = application.config.ui.language
        self._session = None
        self._pipeline: RecognitionPipeline | None = None
        self._pump: DisplayPump | None = None
        self._ready_to_save = False
        self._employee_id = ""
        self._build_ui()

        self._timer = QTimer(self)
        self._timer.setInterval(16)
        self._timer.timeout.connect(self._tick)

    def _build_ui(self) -> None:
        root = QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(10)

        title = QLabel(tr("enroll.title", self._language))
        title.setObjectName("KioskTitle")
        title.setStyleSheet("font-size: 24px;")
        root.addWidget(title)
        hint = QLabel(tr("enroll.hint", self._language))
        hint.setObjectName("KioskDetail")
        hint.setWordWrap(True)
        root.addWidget(hint)

        form = QHBoxLayout()
        form.setSpacing(10)
        form.addWidget(QLabel(tr("enroll.name", self._language)))
        self._name = QLineEdit()
        self._name.setPlaceholderText(tr("enroll.name_hint", self._language))
        form.addWidget(self._name, 1)
        self._identity = QLabel(tr("enroll.id_auto", self._language))
        self._identity.setObjectName("KioskDetail")
        form.addWidget(self._identity)
        root.addLayout(form)

        video_row = QHBoxLayout()
        video_row.setSpacing(10)
        self._video = VideoView(tr("enroll.placeholder", self._language))
        video_row.addWidget(self._video, 1)
        self._guide = PoseGuide()
        video_row.addWidget(self._guide, 0)
        root.addLayout(video_row, 1)
        self._preview = PreviewPainter(self._video)

        self._status = QLabel(tr("enroll.instruction", self._language))
        self._status.setObjectName("KioskStatus")
        self._status.setWordWrap(True)
        self._status.setMinimumHeight(52)
        root.addWidget(self._status)

        self._detail = QLabel()
        self._detail.setObjectName("KioskDetail")
        self._detail.setStyleSheet("font-size: 20px;")
        self._detail.setWordWrap(True)
        root.addWidget(self._detail)

        self._progress = QProgressBar()
        self._progress.setRange(0, self._application.config.registration.samples)
        self._progress.setValue(0)
        self._progress.setTextVisible(False)
        self._progress.hide()
        root.addWidget(self._progress)

        actions = QHBoxLayout()
        actions.setSpacing(10)
        self._start_button = QPushButton(tr("common.start", self._language))
        self._start_button.setObjectName("ToolPrimary")
        self._start_button.clicked.connect(self._start_capture)
        actions.addWidget(self._start_button)
        self._save_button = QPushButton(tr("common.save", self._language))
        self._save_button.setObjectName("ToolPrimary")
        self._save_button.setEnabled(False)
        self._save_button.clicked.connect(self._save)
        actions.addWidget(self._save_button)
        self._cancel_button = QPushButton(tr("common.cancel", self._language))
        self._cancel_button.setObjectName("ToolButton")
        self._cancel_button.setEnabled(False)
        self._cancel_button.clicked.connect(self._cancel_capture)
        actions.addWidget(self._cancel_button)
        root.addLayout(actions)
        theme.apply_tone(self._status, "neutral")

    def _set_status(self, text: str, tone: str = "neutral") -> None:
        self._status.setText(text)
        theme.apply_tone(self._status, tone)

    def _start_capture(self) -> None:
        name = " ".join(self._name.text().split())
        if not name:
            self._set_status(tr("enroll.name_required", self._language), "danger")
            return
        self._employee_id = self._application.database.next_employee_id()
        prefix = tr("enroll.id_auto", self._language).split(":")[0]
        self._identity.setText(f"{prefix}: {self._employee_id}")
        self._set_status(tr("kiosk.preview_wait", self._language), "neutral")
        QApplication.processEvents()
        camera = None
        try:
            session = self._application.create_registration_session()
            camera = self._application.create_camera()
            camera.open()
            pipeline = RecognitionPipeline(
                self._application.config, CameraSource(camera)
            )
            pipeline.begin_registration(session)
            pipeline.start()
        except Exception as exc:  # the panel explains, never crashes
            logger.exception("Enrollment camera failed")
            if camera is not None:
                camera.close()
            self._set_status(tr("enroll.camera_failed", self._language), "danger")
            self._detail.setText(str(exc))
            return
        self._session = session
        self._pipeline = pipeline
        self._pump = DisplayPump(pipeline)
        self._ready_to_save = False
        self._name.setDisabled(True)
        self._start_button.setEnabled(False)
        self._cancel_button.setEnabled(True)
        self._save_button.setEnabled(False)
        self._guide.set_stage("Front")
        self._guide.set_feedback("neutral")
        self._set_status(self._stage_title("Front"), "neutral")
        self._detail.setText(self._stage_hint("Front"))
        self._progress.setRange(0, self._application.config.registration.samples)
        self._progress.setValue(0)
        self._progress.show()
        self._timer.start()

    def _tick(self) -> None:
        if self._pipeline is None or self._pump is None:
            return
        self._preview.paint(self._pipeline)
        output = self._pump.poll()
        if output is None or output.attempt is None:
            return
        attempt = output.attempt
        self._video.set_overlays(self._overlays(attempt))
        self._guide.set_stage(attempt.stage_title)
        tone = {
            SampleStatus.CAPTURED: "success",
            SampleStatus.REJECTED: "warning",
        }.get(attempt.status, "neutral")
        self._set_status(self._headline(attempt.status, attempt.stage_title), tone)
        self._guide.set_feedback(tone)
        hint = self._stage_hint(attempt.stage_title, attempt.prompt)
        self._detail.setText(
            tr(
                "enroll.sample",
                self._language,
                collected=attempt.collected,
                required=attempt.required,
                hint=hint,
            )
        )
        self._progress.setRange(0, max(1, attempt.required))
        self._progress.setValue(attempt.collected)
        if attempt.is_complete:
            self._finish_capture()

    def _finish_capture(self) -> None:
        self._stop_stream()
        self._ready_to_save = True
        self._save_button.setEnabled(True)
        self._cancel_button.setEnabled(True)
        self._guide.set_stage("Front")
        self._guide.set_feedback("success")
        self._set_status(tr("enroll.complete", self._language), "success")
        self._detail.setText(tr("enroll.complete_detail", self._language))

    def _headline(self, status: SampleStatus, stage_title: str) -> str:
        if status is SampleStatus.CAPTURED:
            return tr("enroll.captured_title", self._language)
        if status is SampleStatus.REJECTED:
            return tr("enroll.rejected_title", self._language)
        if status is SampleStatus.WAITING:
            return tr("enroll.waiting_title", self._language)
        return self._stage_title(stage_title)

    def _stage_title(self, stage_title: str) -> str:
        keys = {
            "Front": "enroll.stage_front",
            "Turn left": "enroll.stage_left",
            "Turn right": "enroll.stage_right",
            "Tilt": "enroll.stage_tilt",
            "Closer": "enroll.stage_closer",
        }
        key = keys.get(stage_title)
        return tr(key, self._language) if key else stage_title

    def _stage_hint(self, stage_title: str, fallback: str = "") -> str:
        return _STAGE_HINTS.get(self._language, _STAGE_HINTS["id"]).get(
            stage_title, fallback
        )

    def _overlays(self, attempt: SampleAttempt) -> list[FaceOverlay]:
        overlays: list[FaceOverlay] = []
        for face in attempt.faces:
            x1, y1, x2, y2 = (float(value) for value in face.bbox)
            overlays.append(
                FaceOverlay((x1, y1, x2, y2), tr("enroll.face", self._language))
            )
        return overlays

    def _save(self) -> None:
        if self._session is None or not self._ready_to_save:
            return
        try:
            samples = self._session.build_samples()
            registrar = self._application.create_registrar()
            result = registrar.save_new(
                self._employee_id,
                " ".join(self._name.text().split()),
                samples,
                self._session.min_consistency(),
            )
        except (RegistrationError, DuplicateEmployeeError, DatabaseError) as exc:
            self._set_status(tr("enroll.failed", self._language), "danger")
            self._detail.setText(str(exc))
            return
        except Exception as exc:  # the panel explains, never crashes
            logger.exception("Enrollment save failed")
            self._set_status(tr("enroll.failed", self._language), "danger")
            self._detail.setText(str(exc))
            return
        self._application.invalidate_gallery()
        self._set_status(tr("enroll.saved", self._language), "success")
        self._detail.setText(
            tr(
                "enroll.saved_detail",
                self._language,
                id=result.employee_id,
                name=result.full_name,
                count=result.sample_count,
            )
        )
        self._ready_to_save = False
        self._save_button.setEnabled(False)
        self._name.setDisabled(False)
        self._start_button.setEnabled(True)
        self._name.clear()
        self._identity.setText(tr("enroll.id_auto", self._language))
        self._video.set_overlays([])
        self._video.clear_frame(tr("enroll.placeholder", self._language))
        self._progress.setValue(0)
        self._progress.hide()
        self._guide.set_stage("Front")
        self._guide.set_feedback("neutral")
        self._session = None

    def _cancel_capture(self) -> None:
        self._stop_stream()
        self._ready_to_save = False
        self._session = None
        self._name.setDisabled(False)
        self._start_button.setEnabled(True)
        self._save_button.setEnabled(False)
        self._cancel_button.setEnabled(False)
        self._set_status(tr("enroll.cancelled", self._language), "warning")
        self._detail.setText("")
        self._progress.setValue(0)
        self._progress.hide()
        self._guide.set_stage("Front")
        self._guide.set_feedback("neutral")
        self._video.clear_frame(tr("enroll.placeholder", self._language))

    def _stop_stream(self) -> None:
        self._timer.stop()
        if self._pipeline is not None:
            self._pipeline.close()
        self._pipeline = None
        self._pump = None
        self._preview.reset()

    def shutdown(self) -> None:
        """Release the camera when the admin dialog closes."""
        self._stop_stream()
        self._session = None
