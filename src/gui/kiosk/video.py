"""Camera preview widgets for the kiosk, with no dependency on the old GUI."""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass

import numpy as np
from PySide6.QtCore import QRect, QSize, Qt
from PySide6.QtGui import QColor, QFont, QImage, QPainter, QPaintEvent, QPalette, QPen
from PySide6.QtWidgets import QFrame, QSizePolicy, QWidget

from src.pipeline import RecognitionPipeline

from . import theme


def to_qimage_shared(image: np.ndarray) -> tuple[QImage, np.ndarray]:
    """Wrap a frame without copying; the caller keeps the buffer alive."""
    if image is None or image.size == 0:
        raise ValueError("Cannot convert an empty frame to a QImage.")
    contiguous = np.ascontiguousarray(image)
    height, width = contiguous.shape[:2]
    if contiguous.ndim == 2:
        fmt = QImage.Format.Format_Grayscale8
        stride = width
    else:
        channels = contiguous.shape[2]
        fmt = (
            QImage.Format.Format_BGR888
            if channels == 3
            else QImage.Format.Format_RGBA8888
        )
        stride = width * channels
    return QImage(contiguous.data, width, height, stride, fmt), contiguous


@dataclass
class FaceOverlay:
    """One face box in frame pixels plus its label."""

    bbox: tuple[float, float, float, float]
    label: str
    color: str = theme.ACCENT

    def __post_init__(self) -> None:
        x1, y1, x2, y2 = (float(value) for value in self.bbox)
        self.bbox = (min(x1, x2), min(y1, y2), max(x1, x2), max(y1, y2))


class VideoView(QFrame):
    """Paints the newest camera frame letterboxed, with face boxes."""

    def __init__(
        self, placeholder: str = "Kamera belum siap", parent: QWidget | None = None
    ) -> None:
        super().__init__(parent)
        self.setObjectName("VideoFrame")
        self.setMinimumSize(QSize(320, 240))
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)
        self._image: QImage | None = None
        self._buffer: np.ndarray | None = None
        self._placeholder = placeholder
        self._overlays: tuple[FaceOverlay, ...] = ()
        palette = self.palette()
        palette.setColor(QPalette.ColorRole.PlaceholderText, QColor(theme.MUTED))
        self.setPalette(palette)

    def set_frame(self, image: np.ndarray) -> None:
        self._image, self._buffer = to_qimage_shared(image)
        self.update()

    def set_overlays(self, overlays: Sequence[FaceOverlay]) -> None:
        self._overlays = tuple(overlays)
        self.update()

    def clear_frame(self, placeholder: str | None = None) -> None:
        self._image = None
        self._buffer = None
        self._overlays = ()
        if placeholder is not None:
            self._placeholder = placeholder
        self.update()

    def paintEvent(self, event: QPaintEvent) -> None:
        super().paintEvent(event)
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform, True)
        area = self.contentsRect().adjusted(1, 1, -1, -1)

        if self._image is None:
            painter.setPen(self.palette().color(QPalette.ColorRole.PlaceholderText))
            painter.drawText(area, Qt.AlignmentFlag.AlignCenter, self._placeholder)
            painter.end()
            return

        target = self._scaled_rect(area, self._image)
        painter.drawImage(target, self._image)
        if self._overlays:
            self._draw_overlays(painter, target, self._image.size())
        painter.end()

    def _draw_overlays(self, painter: QPainter, target: QRect, size: QSize) -> None:
        if size.width() <= 0 or size.height() <= 0:
            return
        scale_x = target.width() / size.width()
        scale_y = target.height() / size.height()

        font = painter.font()
        font.setPointSize(9)
        font.setWeight(QFont.Weight.DemiBold)
        painter.setFont(font)
        metrics = painter.fontMetrics()

        for overlay in self._overlays:
            x1, y1, x2, y2 = overlay.bbox
            box = QRect(
                target.x() + round(x1 * scale_x),
                target.y() + round(y1 * scale_y),
                max(2, round((x2 - x1) * scale_x)),
                max(2, round((y2 - y1) * scale_y)),
            ).intersected(target)
            if box.isEmpty():
                continue

            colour = QColor(overlay.color)
            painter.setBrush(Qt.BrushStyle.NoBrush)
            painter.setPen(QPen(colour, 2))
            painter.drawRect(box)

            room = max(40, target.right() - box.left() + 1)
            text = metrics.elidedText(
                overlay.label, Qt.TextElideMode.ElideRight, room - 10
            )
            tag_width = min(room, metrics.horizontalAdvance(text) + 10)
            tag_height = metrics.height() + 6
            top = box.top() - tag_height
            if top < target.top():
                top = box.top()
            tag = QRect(box.left(), top, tag_width, tag_height).intersected(target)
            if tag.isEmpty():
                continue
            painter.fillRect(tag, colour)
            painter.setPen(_readable_text(colour))
            painter.drawText(tag, Qt.AlignmentFlag.AlignCenter, text)

    @staticmethod
    def _scaled_rect(area: QRect, image: QImage) -> QRect:
        scaled = image.size().scaled(
            area.size(), Qt.AspectRatioMode.KeepAspectRatio
        )
        return QRect(
            area.x() + (area.width() - scaled.width()) // 2,
            area.y() + (area.height() - scaled.height()) // 2,
            scaled.width(),
            scaled.height(),
        )


def _readable_text(background: QColor) -> QColor:
    luminance = (
        0.299 * background.red()
        + 0.587 * background.green()
        + 0.114 * background.blue()
    )
    return QColor(0, 0, 0) if luminance > 150 else QColor(255, 255, 255)


class PreviewPainter:
    """Paint the latest captured frame once, independently of inference."""

    def __init__(self, video: VideoView) -> None:
        self._video = video
        self._sequence = -1

    def reset(self) -> None:
        self._sequence = -1

    def paint(self, pipeline: RecognitionPipeline | None) -> bool:
        if pipeline is None:
            return False
        frame = pipeline.latest_frame()
        if frame is None or frame.sequence == self._sequence:
            return False
        self._sequence = frame.sequence
        self._video.set_frame(frame.image)
        pipeline.note_displayed()
        return True
