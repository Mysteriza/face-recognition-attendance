"""The kiosk UI. The desktop dashboard is gone; this package has one screen."""

from __future__ import annotations

from .kiosk import KioskWindow, run_kiosk

__all__ = ["KioskWindow", "run_kiosk"]
