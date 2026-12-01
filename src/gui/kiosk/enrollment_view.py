"""Compact five-pose face registration for the kiosk admin panel."""

from __future__ import annotations

import logging

from PySide6.QtCore import QTimer
from PySide6.QtWidgets import (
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

from .video import FaceOverlay, PreviewPainter, VideoView

logger = logging.getLogger(__name__)

_STAGE_HINTS = {
    "Front": "Lihat lurus ke kamera dengan ekspresi netral.",
    "Turn left": "Putar kepala perlahan ke kiri sekitar 20 derajat.",
    "Turn right": "Putar kepala perlahan ke kanan sekitar 20 derajat.",
    "Tilt": "Miringkan kepala sedikit, mata tetap ke kamera.",
    "Closer": "Hadap lurus dan maju sedikit lebih dekat.",
}


class EnrollmentPanel(QWidget):
    """Collect five poses and save one identity without leaving the kiosk."""

    def __init__(self, application: Application, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._application = application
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

        title = QLabel("Registrasi wajah")
        title.setObjectName("KioskTitle")
        title.setStyleSheet("font-size: 24px;")
        root.addWidget(title)
        hint = QLabel("Isi nama, tekan Mulai, lalu ikuti lima pose di depan kamera.")
        hint.setObjectName("KioskDetail")
        root.addWidget(hint)

        form = QHBoxLayout()
        form.setSpacing(10)
        form.addWidget(QLabel("Nama"))
        self._name = QLineEdit()
        self._name.setPlaceholderText("Nama lengkap pegawai")
        form.addWidget(self._name, 1)
        self._identity = QLabel("ID: otomatis")
        self._identity.setObjectName("KioskDetail")
        form.addWidget(self._identity)
        root.addLayout(form)

        self._video = VideoView("Tekan Mulai untuk membuka kamera")
        root.addWidget(self._video, 1)
        self._preview = PreviewPainter(self._video)

        self._status = QLabel("Isi nama, lalu tekan Mulai.")
        self._status.setObjectName("KioskStatus")
        self._status.setStyleSheet("font-size: 18px;")
        self._status.setWordWrap(True)
        root.addWidget(self._status)

        self._detail = QLabel()
        self._detail.setObjectName("KioskDetail")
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
        self._start_button = QPushButton("Mulai")
        self._start_button.setObjectName("CheckInButton")
        self._start_button.clicked.connect(self._start_capture)
        actions.addWidget(self._start_button)
        self._save_button = QPushButton("Simpan wajah")
        self._save_button.setObjectName("CheckOutButton")
        self._save_button.setEnabled(False)
        self._save_button.clicked.connect(self._save)
        actions.addWidget(self._save_button)
        self._cancel_button = QPushButton("Batal")
        self._cancel_button.setObjectName("ToolButton")
        self._cancel_button.setEnabled(False)
        self._cancel_button.clicked.connect(self._cancel_capture)
        actions.addWidget(self._cancel_button)
        root.addLayout(actions)

    def _start_capture(self) -> None:
        name = " ".join(self._name.text().split())
        if not name:
            self._status.setText("Nama wajib diisi.")
            return
        self._employee_id = self._application.database.next_employee_id()
        self._identity.setText(f"ID: {self._employee_id}")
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
            self._status.setText("Kamera tidak bisa dibuka.")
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
        self._status.setText("Ikuti lima pose di layar.")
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
        self._status.setText(self._headline(attempt.status, attempt.stage_title))
        hint = _STAGE_HINTS.get(attempt.stage_title, attempt.prompt)
        self._detail.setText(
            f"Sampel {attempt.collected} dari {attempt.required}. {hint}"
        )
        self._progress.setRange(0, max(1, attempt.required))
        self._progress.setValue(attempt.collected)
        if attempt.is_complete:
            self._stop_stream()
            self._ready_to_save = True
            self._save_button.setEnabled(True)
            self._cancel_button.setEnabled(False)
            self._status.setText("Semua sampel selesai.")
            self._detail.setText("Tekan Simpan wajah untuk menulis ke database.")

    def _headline(self, status: SampleStatus, stage_title: str) -> str:
        if status is SampleStatus.CAPTURED:
            return f"Tersimpan. Lanjut: {stage_title}"
        if status is SampleStatus.REJECTED:
            return "Pose belum sesuai, coba lagi."
        if status is SampleStatus.WAITING:
            return "Tahan posisi."
        return f"Pose: {stage_title}"

    def _overlays(self, attempt: SampleAttempt) -> list[FaceOverlay]:
        overlays: list[FaceOverlay] = []
        for face in attempt.faces:
            x1, y1, x2, y2 = (float(value) for value in face.bbox)
            overlays.append(FaceOverlay((x1, y1, x2, y2), "wajah"))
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
            self._status.setText("Gagal menyimpan.")
            self._detail.setText(str(exc))
            return
        except Exception as exc:  # the panel explains, never crashes
            logger.exception("Enrollment save failed")
            self._status.setText("Gagal menyimpan.")
            self._detail.setText(str(exc))
            return
        self._application.invalidate_gallery()
        self._status.setText("Wajah tersimpan.")
        self._detail.setText(
            f"{result.employee_id} {result.full_name} dengan {result.sample_count} sampel."
        )
        self._ready_to_save = False
        self._save_button.setEnabled(False)
        self._name.setDisabled(False)
        self._start_button.setEnabled(True)
        self._name.clear()
        self._identity.setText("ID: otomatis")
        self._video.set_overlays([])
        self._video.clear_frame("Tekan Mulai untuk membuka kamera")
        self._progress.setValue(0)
        self._progress.hide()
        self._session = None

    def _cancel_capture(self) -> None:
        self._stop_stream()
        self._ready_to_save = False
        self._session = None
        self._name.setDisabled(False)
        self._start_button.setEnabled(True)
        self._save_button.setEnabled(False)
        self._cancel_button.setEnabled(False)
        self._status.setText("Dibatalkan. Tidak ada yang disimpan.")
        self._detail.setText("")
        self._progress.setValue(0)
        self._progress.hide()
        self._video.clear_frame("Tekan Mulai untuk membuka kamera")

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
