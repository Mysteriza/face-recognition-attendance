"""Installer guard: a board that cannot install the pinned wheels is told early."""

from __future__ import annotations

import unittest

from install import platform_problem


class PlatformGuardTests(unittest.TestCase):
    def test_a_supported_desktop_passes(self) -> None:
        self.assertIsNone(
            platform_problem("x86_64", (3, 12), ("glibc", "2.41"), "linux")
        )

    def test_a_too_new_python_is_rejected(self) -> None:
        problem = platform_problem("x86_64", (3, 15), ("glibc", "2.41"), "linux")
        self.assertIsNotNone(problem)
        self.assertIn("3.14", problem or "")

    def test_aarch64_needs_python_312(self) -> None:
        problem = platform_problem("aarch64", (3, 11), ("glibc", "2.41"), "linux")
        self.assertIsNotNone(problem)
        self.assertIn("3.12", problem or "")

    def test_aarch64_needs_a_new_enough_glibc(self) -> None:
        problem = platform_problem("aarch64", (3, 13), ("glibc", "2.36"), "linux")
        self.assertIsNotNone(problem)
        self.assertIn("Trixie", problem or "")

    def test_a_32_bit_board_is_rejected(self) -> None:
        problem = platform_problem("armv7l", (3, 13), ("glibc", "2.41"), "linux")
        self.assertIsNotNone(problem)
        self.assertIn("64-bit", problem or "")

    def test_windows_is_unaffected(self) -> None:
        self.assertIsNone(platform_problem("AMD64", (3, 12), ("", ""), "win32"))


if __name__ == "__main__":
    unittest.main()
