"""Admin PIN: hashed and encrypted in SQLite, rate limited across restarts."""

from __future__ import annotations

import hashlib
import json
import tempfile
import unittest
from pathlib import Path

from src.admin_pin import (
    MAX_ATTEMPTS,
    AdminPinStore,
    PinAuth,
    PinFormatError,
    import_legacy_pin,
    provision_from_environment,
)
from src.crypto import FieldCipher
from src.database import FaceDatabase


class FakeClock:
    def __init__(self) -> None:
        self.now = 1000.0

    def __call__(self) -> float:
        return self.now

    def advance(self, seconds: float) -> None:
        self.now += seconds


class AdminPinTests(unittest.TestCase):
    def setUp(self) -> None:
        self._directory = tempfile.TemporaryDirectory()
        self.addCleanup(self._directory.cleanup)
        self.database = FaceDatabase(Path(self._directory.name) / "faces.db")
        self.addCleanup(self.database.close)
        self.clock = FakeClock()
        self.store = AdminPinStore(self.database, clock=self.clock)

    def test_the_pin_is_never_stored_in_the_clear(self) -> None:
        self.store.set_pin("123456")
        raw = self.database.path.read_bytes()
        self.assertNotIn(b"123456", raw)

    def test_the_hash_is_encrypted_when_the_database_has_a_key(self) -> None:
        self.database.close()
        cipher = FieldCipher.from_key_file(Path(self._directory.name) / "face_key.bin")
        encrypted = FaceDatabase(Path(self._directory.name) / "encrypted.db", cipher=cipher)
        self.addCleanup(encrypted.close)
        store = AdminPinStore(encrypted, clock=self.clock)
        store.set_pin("123456")
        record = encrypted.admin_pin_record()
        assert record is not None
        encrypted.close()
        raw = (Path(self._directory.name) / "encrypted.db").read_bytes()
        self.assertNotIn(record.pin_hash, raw)

    def test_the_right_pin_is_accepted(self) -> None:
        self.store.set_pin("123456")
        self.assertIs(self.store.verify("123456"), PinAuth.OK)

    def test_the_wrong_pin_is_rejected(self) -> None:
        self.store.set_pin("123456")
        self.assertIs(self.store.verify("654321"), PinAuth.WRONG)
        self.assertIs(self.store.verify("12345"), PinAuth.WRONG)
        self.assertIs(self.store.verify("x" * 10_000), PinAuth.WRONG)

    def test_a_pin_must_be_six_digits(self) -> None:
        for value in ("12345", "1234567", "abcdef", ""):
            with self.subTest(value=value), self.assertRaises(PinFormatError):
                self.store.set_pin(value)

    def test_repeated_failures_lock_the_pad_across_restarts(self) -> None:
        self.store.set_pin("123456")
        for _ in range(MAX_ATTEMPTS - 1):
            self.assertIs(self.store.verify("000000"), PinAuth.WRONG)
        self.assertIs(self.store.verify("000000"), PinAuth.LOCKED)

        restarted = AdminPinStore(self.database, clock=self.clock)
        self.assertIs(restarted.verify("123456"), PinAuth.LOCKED)
        self.assertGreater(restarted.locked_for(), 0)
        self.clock.advance(61)
        self.assertIs(restarted.verify("123456"), PinAuth.OK)

    def test_a_missing_pin_accepts_nothing(self) -> None:
        self.assertFalse(self.store.exists)
        self.assertIs(self.store.verify("123456"), PinAuth.NOT_SET)

    def test_resetting_removes_the_pin(self) -> None:
        self.store.set_pin("123456")
        self.store.reset()
        self.assertFalse(self.store.exists)
        self.assertIs(self.store.verify("123456"), PinAuth.NOT_SET)

    def test_environment_can_provision_the_first_pin(self) -> None:
        self.assertTrue(
            provision_from_environment(self.store, {"FACEID_ADMIN_PIN": "123456"})
        )
        self.assertIs(self.store.verify("123456"), PinAuth.OK)

    def test_environment_never_overwrites_an_existing_pin(self) -> None:
        self.store.set_pin("123456")
        self.assertFalse(
            provision_from_environment(self.store, {"FACEID_ADMIN_PIN": "999999"})
        )
        self.assertIs(self.store.verify("123456"), PinAuth.OK)

    def test_a_legacy_json_pin_is_imported_once(self) -> None:
        salt = b"0123456789abcdef"
        pin_hash = hashlib.scrypt(
            b"123456", salt=salt, n=2**14, r=8, p=1, dklen=32
        )
        path = Path(self._directory.name) / "legacy_pin.json"
        path.write_text(
            json.dumps(
                {
                    "salt": salt.hex(),
                    "hash": pin_hash.hex(),
                    "n": 2**14,
                    "r": 8,
                    "p": 1,
                }
            ),
            encoding="utf-8",
        )
        self.assertTrue(import_legacy_pin(self.store, path))
        self.assertFalse(path.exists())
        self.assertIs(self.store.verify("123456"), PinAuth.OK)

    def test_the_cli_exposes_a_reset(self) -> None:
        from main import build_parser

        args = build_parser().parse_args(["admin-pin", "--reset"])
        self.assertEqual(args.command, "admin-pin")
        self.assertTrue(args.reset)


if __name__ == "__main__":
    unittest.main()
