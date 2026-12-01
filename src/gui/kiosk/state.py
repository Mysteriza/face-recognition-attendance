"""Pure kiosk decisions, kept out of the Qt widgets so they can be tested."""

from __future__ import annotations

from dataclasses import dataclass

from src.attendance import AttendanceOutcome, AttendanceResult
from src.face_recognizer import FaceState, FrameRecognition, RecognizedFace


@dataclass(frozen=True)
class KioskPrompt:
    """What the operator sees while the camera is idle or watching."""

    headline: str
    detail: str
    tone: str = "neutral"

    @classmethod
    def idle(cls) -> KioskPrompt:
        return cls(
            "Siap menerima absensi",
            "Tekan CHECK-IN atau CHECK-OUT untuk mulai memindai wajah.",
            "neutral",
        )

    @classmethod
    def armed(cls, mode: str) -> KioskPrompt:
        label = "CHECK-IN" if mode == "check_in" else "CHECK-OUT"
        return cls(
            "Silakan lihat ke kamera",
            f"Mode {label} aktif. Absensi tersimpan otomatis setelah satu wajah "
            "dikenali. Tekan BATAL untuk berhenti.",
            "neutral",
        )

    @classmethod
    def for_reason(cls, reason: str, count: int = 0) -> KioskPrompt:
        messages = {
            "no_face": cls(
                "Wajah belum terlihat",
                "Dekatkan wajah ke kamera dan hadap lurus.",
                "neutral",
            ),
            "multiple": cls(
                "Terlalu banyak wajah",
                f"{count} wajah terlihat. Hanya satu orang yang boleh di depan kamera.",
                "warning",
            ),
            "verifying": cls(
                "Mengenali wajah",
                "Tahan posisi, pencocokan berjalan otomatis.",
                "neutral",
            ),
            "unknown": cls(
                "Wajah belum terdaftar",
                "Hubungi admin untuk mendaftarkan wajah ini.",
                "warning",
            ),
            "photo": cls(
                "Wajah tidak lolos pemeriksaan",
                "Lepaskan foto atau layar dari depan kamera.",
                "danger",
            ),
            "ready": cls(
                "Wajah dikenali",
                "Absensi sedang disimpan.",
                "ready",
            ),
        }
        return messages.get(reason, messages["no_face"])


@dataclass(frozen=True)
class KioskCandidate:
    """The single face the kiosk is willing to act on, if any."""

    face: RecognizedFace | None
    reason: str
    count: int = 0

    @property
    def ready(self) -> bool:
        return self.face is not None and self.reason == "ready"

    @property
    def prompt(self) -> KioskPrompt:
        return KioskPrompt.for_reason(self.reason, self.count)


def select_candidate(recognition: FrameRecognition | None) -> KioskCandidate:
    """Only one confirmed, live, single face may press the attendance buttons."""
    if recognition is None:
        return KioskCandidate(None, "no_face")
    faces = recognition.faces
    count = len(faces)
    if count == 0:
        return KioskCandidate(None, "no_face")
    if count > 1:
        return KioskCandidate(None, "multiple", count)
    face = faces[0]
    if face.presentation is not None and face.presentation.is_suspected:
        return KioskCandidate(face, "photo", count)
    if face.state is FaceState.VERIFYING:
        return KioskCandidate(face, "verifying", count)
    if face.state is not FaceState.MATCHED or not face.employee_id:
        return KioskCandidate(face, "unknown", count)
    return KioskCandidate(face, "ready", count)


def describe_result(result: AttendanceResult) -> str:
    """One line in Indonesian for the result of a check-in, check-out, or manual save."""
    entry = result.entry
    if result.outcome is AttendanceOutcome.RECORDED:
        if entry is not None and entry.check_out_at:
            return f"Check-out tercatat pukul {entry.check_out_time}."
        if entry is not None:
            return f"Check-in tercatat pukul {entry.check_in_time}."
        return "Data tersimpan."
    if result.outcome is AttendanceOutcome.ALREADY_CHECKED_IN:
        return f"Sudah check-in pukul {entry.check_in_time}." if entry else "Sudah check-in hari ini."
    if result.outcome is AttendanceOutcome.ALREADY_CHECKED_OUT:
        return (
            f"Sudah check-out pukul {entry.check_out_time}."
            if entry
            else "Sudah check-out hari ini."
        )
    if result.outcome is AttendanceOutcome.NOT_CHECKED_IN:
        return "Belum check-in. Silakan check-in dulu."
    if result.outcome is AttendanceOutcome.TOO_EARLY:
        required = result.required_check_out_at
        if required and len(required) >= 19:
            return f"Belum waktunya pulang. Wajib check-out pukul {required[11:16]}."
        return "Belum waktunya pulang."
    if result.outcome is AttendanceOutcome.PHOTO_REJECTED:
        return "Wajah terdeteksi dari foto atau layar. Coba lagi."
    if result.outcome is AttendanceOutcome.DISABLED:
        return "Absensi sedang dinonaktifkan."
    if result.outcome is AttendanceOutcome.OVERRIDE_REASON_REQUIRED:
        return "Alasan wajib diisi untuk membuka check-out lebih awal."
    if result.outcome is AttendanceOutcome.NOTE_REQUIRED:
        return "Keterangan wajib diisi."
    return "Gagal menyimpan data. Hubungi admin."
