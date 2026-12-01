"""Animated, schematic pose instructions for face registration.

This is a diagram, not a portrait: a neutral head outline turns, tilts, or moves
closer so the person can copy the movement without reading a paragraph.
"""

from __future__ import annotations

import math
import time

from PySide6.QtCore import QPointF, QRectF, QSize, Qt, QTimer
from PySide6.QtGui import QColor, QPainter, QPainterPath, QPen, QPolygonF
from PySide6.QtWidgets import QSizePolicy, QWidget

from . import theme

_STAGE_LABELS = {
    "Front": "front",
    "Turn left": "left",
    "Turn right": "right",
    "Tilt": "tilt",
    "Closer": "closer",
}


class PoseGuide(QWidget):
    """Head diagram that loops the movement for the current enrollment pose."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._stage = "front"
        self._feedback = "neutral"
        self._started = time.monotonic()
        self.setMinimumSize(QSize(170, 170))
        self.setMaximumWidth(220)
        self.setSizePolicy(QSizePolicy.Policy.Preferred, QSizePolicy.Policy.Expanding)
        self._timer = QTimer(self)
        self._timer.setInterval(45)
        self._timer.timeout.connect(self.update)

    def showEvent(self, event) -> None:
        super().showEvent(event)
        self._timer.start()

    def hideEvent(self, event) -> None:
        self._timer.stop()
        super().hideEvent(event)

    def set_stage(self, stage_title: str) -> None:
        mapped = _STAGE_LABELS.get(stage_title, "front")
        if mapped != self._stage:
            self._stage = mapped
            self._started = time.monotonic()
        self.update()

    def set_feedback(self, tone: str) -> None:
        self._feedback = tone
        self.update()

    def paintEvent(self, event) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        rect = QRectF(self.rect()).adjusted(8, 8, -8, -8)
        side = min(rect.width(), rect.height())
        area = QRectF(
            rect.center().x() - side / 2,
            rect.center().y() - side / 2,
            side,
            side,
        )
        centre = area.center()
        amount = self._movement_amount()
        tilt = 0.0
        scale = 1.0
        yaw = 0.0
        if self._stage == "left":
            yaw = -0.5 * amount
        elif self._stage == "right":
            yaw = 0.5 * amount
        elif self._stage == "tilt":
            tilt = 16.0 * amount
        elif self._stage == "closer":
            scale = 1.0 + 0.15 * amount
        else:
            scale = 1.0 + 0.008 * math.sin(time.monotonic() * 2.0)

        painter.translate(centre)
        painter.rotate(tilt)
        painter.scale(scale, scale)
        self._draw_head(painter, area, yaw)
        painter.resetTransform()
        if self._feedback != "neutral":
            painter.setPen(QPen(QColor(theme.tone_colour(self._feedback)), 3.0))
            painter.setBrush(Qt.BrushStyle.NoBrush)
            size = min(area.width(), area.height()) * 0.72
            ring = QRectF(
                centre.x() - size * 0.55,
                centre.y() - size * 0.66,
                size * 1.10,
                size * 1.20,
            )
            painter.drawEllipse(ring)
        self._draw_arrow(painter, area, amount)

    def _movement_amount(self) -> float:
        """Move out, hold the target pose, then return: a copyable loop."""
        elapsed = (time.monotonic() - self._started) % 3.4
        if elapsed < 0.7:
            return 0.0
        if elapsed < 1.3:
            value = (elapsed - 0.7) / 0.6
        elif elapsed < 2.8:
            value = 1.0
        else:
            value = 1.0 - (elapsed - 2.8) / 0.6
        return value * value * (3.0 - 2.0 * value)

    def _draw_head(self, painter: QPainter, rect: QRectF, yaw: float) -> None:
        size = min(rect.width(), rect.height()) * 0.72
        shift = yaw * size * 0.12
        face = QRectF(
            -size * 0.42 + shift,
            -size * 0.58,
            size * (0.84 - 0.14 * abs(yaw)),
            size * 1.05,
        )

        painter.setPen(QPen(QColor(theme.MUTED), 2.0))
        painter.setBrush(QColor(theme.SURFACE_RAISED))
        painter.drawEllipse(face)

        # Shoulders give the diagram a clear upright orientation.
        shoulders = QPainterPath()
        shoulders.moveTo(-size * 0.72, size * 0.72)
        shoulders.cubicTo(
            -size * 0.55,
            size * 0.38,
            size * 0.55,
            size * 0.38,
            size * 0.72,
            size * 0.72,
        )
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.drawPath(shoulders)

        eye_y = -size * 0.18
        eye_dx = size * (0.15 + 0.03 * abs(yaw))
        eye_offset = yaw * size * 0.55
        painter.setBrush(QColor(theme.TEXT))
        painter.setPen(Qt.PenStyle.NoPen)
        near = 0.5 + 0.5 * (yaw / 0.5)
        painter.drawEllipse(
            QPointF(-eye_dx + eye_offset, eye_y),
            size * (0.030 + 0.010 * near),
            size * (0.040 + 0.010 * near),
        )
        painter.drawEllipse(
            QPointF(eye_dx + eye_offset, eye_y),
            size * (0.040 - 0.010 * near),
            size * (0.050 - 0.010 * near),
        )

        nose = QPainterPath()
        nose.moveTo(eye_offset, eye_y + size * 0.1)
        nose.lineTo(eye_offset - size * 0.04, eye_y + size * 0.22)
        nose.lineTo(eye_offset + size * 0.04, eye_y + size * 0.22)
        painter.setPen(QPen(QColor(theme.MUTED), 1.8))
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.drawPath(nose)

        mouth = QRectF(
            eye_offset - size * 0.12,
            eye_y + size * 0.34,
            size * 0.24,
            size * 0.07,
        )
        painter.drawArc(mouth, 200 * 16, 140 * 16)

    def _draw_arrow(self, painter: QPainter, rect: QRectF, amount: float) -> None:
        colour = QColor(theme.ACCENT)
        painter.setPen(QPen(colour, 2.0))
        painter.setBrush(colour)
        pulse = 0.55 + 0.45 * amount
        mid = rect.center().y()
        if self._stage in ("left", "right"):
            reach = rect.width() * (0.06 + 0.03 * pulse)
            direction = -1.0 if self._stage == "left" else 1.0
            tip = QPointF(
                rect.left() + reach if direction < 0 else rect.right() - reach,
                mid,
            )
            back = QPointF(tip.x() - direction * 16, mid - 9)
            back2 = QPointF(tip.x() - direction * 16, mid + 9)
            painter.drawPolygon(QPolygonF([tip, back, back2]))
        elif self._stage == "tilt":
            painter.drawArc(
                QRectF(rect.left() + 6, mid - 22, rect.width() - 12, 44),
                30 * 16,
                120 * 16,
            )
        elif self._stage == "closer":
            centre = rect.center()
            for side in (-1, 1):
                tip = QPointF(centre.x() + side * rect.width() * 0.26, mid)
                tail = QPointF(centre.x() + side * rect.width() * 0.44, mid)
                painter.drawLine(tail, tip)
                painter.drawPolygon(
                    QPolygonF(
                        [
                            tip,
                            QPointF(tip.x() - side * 10, mid - 7),
                            QPointF(tip.x() - side * 10, mid + 7),
                        ]
                    )
                )
