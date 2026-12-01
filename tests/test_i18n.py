"""The kiosk catalogue must cover both supported languages."""

from __future__ import annotations

import unittest
from datetime import datetime

from src.gui.kiosk.i18n import LANGUAGES, clock_text, normalize_language, tr


class CatalogueTests(unittest.TestCase):
    def test_every_language_translates_the_same_keys(self) -> None:
        from src.gui.kiosk.i18n import TRANSLATIONS

        base = set(TRANSLATIONS["id"])
        for language in LANGUAGES:
            self.assertEqual(set(TRANSLATIONS[language]), base)

    def test_unknown_language_falls_back_to_indonesian(self) -> None:
        self.assertEqual(normalize_language("fr"), "id")

    def test_the_two_languages_differ(self) -> None:
        self.assertNotEqual(
            tr("kiosk.idle_headline", "id"), tr("kiosk.idle_headline", "en")
        )

    def test_the_clock_uses_local_names(self) -> None:
        moment = datetime(2026, 12, 1, 15, 7, 37).astimezone()
        self.assertIn("Selasa", clock_text(moment, "id"))
        self.assertIn("Tuesday", clock_text(moment, "en"))


if __name__ == "__main__":
    unittest.main()
