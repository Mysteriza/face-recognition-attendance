"""The zero-click entry point must install once, then never loop."""

from __future__ import annotations

import os
import unittest
from unittest import mock

import main


class BootstrapTests(unittest.TestCase):
    def test_the_project_environment_already_has_every_module(self) -> None:
        self.assertEqual(main.missing_modules(), [])

    def test_the_venv_interpreter_resolves_to_a_python(self) -> None:
        self.assertIn("python", main.venv_python().name.lower())

    def test_ready_environment_does_not_call_the_installer(self) -> None:
        with (
            mock.patch.object(main, "missing_modules", return_value=[]),
            mock.patch.object(main.subprocess, "run") as run,
        ):
            main.ensure_environment()
        run.assert_not_called()

    def test_a_marked_process_stops_instead_of_looping(self) -> None:
        with (
            mock.patch.object(main, "missing_modules", return_value=["cv2"]),
            mock.patch.dict(os.environ, {main._BOOTSTRAP_MARKER: "1"}),
            self.assertRaises(SystemExit),
        ):
            main.ensure_environment()


if __name__ == "__main__":
    unittest.main()
