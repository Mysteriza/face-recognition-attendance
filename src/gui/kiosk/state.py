"""Pure kiosk decisions, kept out of the Qt widgets so they can be tested."""

from __future__ import annotations

from dataclasses import dataclass

from src.attendance import AttendanceOutcome, AttendanceResult
from src.face_recognizer import FaceState, FrameRecognition, RecognizedFace

from .i18n import tr


@dataclass(frozen=True)
class KioskPrompt:
    """What the operator sees while the camera is idle or watching."""

    headline: str
    detail: str
    tone: str = "neutral"

    @classmethod
    def idle(cls, language: str = "id") -> KioskPrompt:
        return cls(
            tr("kiosk.idle_headline", language),
            tr("kiosk.idle_detail", language),
            "neutral",
        )

    @classmethod
    def armed(cls, mode: str, language: str = "id") -> KioskPrompt:
        label = tr("common.check_in", language) if mode == "check_in" else tr(
            "common.check_out", language
        )
        return cls(
            tr("kiosk.armed_headline", language),
            tr(
                "kiosk.armed_detail",
                language,
                mode=label,
                cancel=tr("common.cancel_scan", language),
            ),
            "neutral",
        )

    @classmethod
    def for_reason(
        cls, reason: str, count: int = 0, language: str = "id"
    ) -> KioskPrompt:
        keys = {
            "no_face": ("kiosk.no_face", "kiosk.no_face_detail", "neutral"),
            "multiple": ("kiosk.multiple", "kiosk.multiple_detail", "warning"),
            "verifying": ("kiosk.verifying", "kiosk.verifying_detail", "neutral"),
            "unknown": ("kiosk.unknown", "kiosk.unknown_detail", "warning"),
            "photo": ("kiosk.photo", "kiosk.photo_detail", "danger"),
            "ready": ("kiosk.ready_headline", "kiosk.ready_detail", "ready"),
        }
        headline, detail, tone = keys.get(reason, keys["no_face"])
        return cls(
            tr(headline, language),
            tr(detail, language, count=count),
            tone,
        )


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

    def prompt_for(self, language: str) -> KioskPrompt:
        return KioskPrompt.for_reason(self.reason, self.count, language)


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


def result_step(result: AttendanceResult, language: str = "id") -> str:
    """What the person should do after reading the result."""
    if result.outcome is AttendanceOutcome.RECORDED:
        return tr("kiosk.done_step", language)
    if result.outcome is AttendanceOutcome.TOO_EARLY:
        return tr("kiosk.step_too_early", language)
    if result.outcome is AttendanceOutcome.NOT_CHECKED_IN:
        return tr("kiosk.step_not_checked_in", language)
    if result.outcome is AttendanceOutcome.PHOTO_REJECTED:
        return tr("kiosk.step_photo", language)
    if result.outcome in (
        AttendanceOutcome.ALREADY_CHECKED_IN,
        AttendanceOutcome.ALREADY_CHECKED_OUT,
    ):
        return tr("kiosk.step_already", language)
    if result.outcome in (AttendanceOutcome.ERROR, AttendanceOutcome.DISABLED):
        return tr("kiosk.step_error", language)
    return tr("kiosk.retry_step", language)


def describe_result(result: AttendanceResult, language: str = "id") -> str:
    """One readable line for a check-in, check-out, or manual save."""
    entry = result.entry
    if result.outcome is AttendanceOutcome.RECORDED:
        if entry is not None and entry.check_out_at:
            return tr("result.recorded_out", language, time=entry.check_out_time)
        if entry is not None:
            return tr("result.recorded_in", language, time=entry.check_in_time)
        return tr("result.saved", language)
    if result.outcome is AttendanceOutcome.ALREADY_CHECKED_IN:
        return (
            tr("result.already_in", language, time=entry.check_in_time)
            if entry
            else tr("result.already_in_short", language)
        )
    if result.outcome is AttendanceOutcome.ALREADY_CHECKED_OUT:
        return (
            tr("result.already_out", language, time=entry.check_out_time)
            if entry
            else tr("result.already_out_short", language)
        )
    if result.outcome is AttendanceOutcome.NOT_CHECKED_IN:
        return tr("result.not_checked_in", language)
    if result.outcome is AttendanceOutcome.TOO_EARLY:
        required = result.required_check_out_at
        if required and len(required) >= 19:
            return tr("result.too_early", language, time=required[11:16])
        return tr("result.too_early_short", language)
    if result.outcome is AttendanceOutcome.PHOTO_REJECTED:
        return tr("result.photo", language)
    if result.outcome is AttendanceOutcome.DISABLED:
        return tr("result.disabled", language)
    if result.outcome is AttendanceOutcome.OVERRIDE_REASON_REQUIRED:
        return tr("result.override_reason", language)
    if result.outcome is AttendanceOutcome.NOTE_REQUIRED:
        return tr("result.note_required", language)
    return tr("result.error", language)
