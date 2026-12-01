"""Administrator PIN: hashed, encrypted, and rate limited inside SQLite.

A six-digit PIN has only a million combinations. The hash keeps a database copy from
revealing it, the database cipher keeps the hash out of a copied file, and the lockout
written to the same row survives a restart. None of that protects against someone
running code as the same user, which the README states plainly.
"""

from __future__ import annotations

import hashlib
import hmac
import json
import logging
import os
import secrets
import time
from collections.abc import Callable, Mapping
from enum import StrEnum
from pathlib import Path

from .database import DatabaseError, FaceDatabase

logger = logging.getLogger(__name__)

PIN_LENGTH = 6
MAX_ATTEMPTS = 5
LOCKOUT_SECONDS = 60.0
_SCRYPT_N = 2**14
_SCRYPT_R = 8
_SCRYPT_P = 1
_HASH_BYTES = 32
_ENVIRONMENT_KEY = "FACEID_ADMIN_PIN"


class PinFormatError(ValueError):
    """The supplied PIN is not six digits."""


class PinAuth(StrEnum):
    OK = "ok"
    WRONG = "wrong"
    LOCKED = "locked"
    NOT_SET = "not_set"
    CORRUPT = "corrupt"


def validate_pin(pin: str) -> str:
    if len(pin) != PIN_LENGTH or not pin.isascii() or not pin.isdigit():
        raise PinFormatError(f"The PIN must be exactly {PIN_LENGTH} digits.")
    return pin


def _hash(
    pin: str,
    salt: bytes,
    *,
    n: int = _SCRYPT_N,
    r: int = _SCRYPT_R,
    p: int = _SCRYPT_P,
) -> bytes:
    return hashlib.scrypt(
        pin.encode("utf-8"),
        salt=salt,
        n=n,
        r=r,
        p=p,
        dklen=_HASH_BYTES,
    )


class AdminPinStore:
    """Read and write the administrator PIN row through the encrypted database."""

    def __init__(
        self, database: FaceDatabase, *, clock: Callable[[], float] = time.time
    ) -> None:
        self._database = database
        self._clock = clock

    @property
    def exists(self) -> bool:
        return self._database.admin_pin_exists()

    def set_pin(self, pin: str) -> None:
        validate_pin(pin)
        salt = secrets.token_bytes(16)
        self._database.set_admin_pin(
            _hash(pin, salt), salt, _SCRYPT_N, _SCRYPT_R, _SCRYPT_P
        )

    def import_material(
        self, pin_hash: bytes, salt: bytes, n: int, r: int, p: int
    ) -> None:
        """Store already-hashed material, used once when importing an old file."""
        self._database.set_admin_pin(pin_hash, salt, n, r, p)

    def verify(self, pin: str) -> PinAuth:
        if len(pin) != PIN_LENGTH or not pin.isascii() or not pin.isdigit():
            return PinAuth.WRONG
        try:
            record = self._database.admin_pin_record()
        except DatabaseError as exc:
            logger.error("Could not read the administrator PIN: %s", exc)
            return PinAuth.CORRUPT
        if record is None:
            return PinAuth.NOT_SET
        now = self._clock()
        if record.locked_until is not None and now < record.locked_until:
            return PinAuth.LOCKED
        expected = record.pin_hash
        supplied = _hash(
            pin,
            record.salt,
            n=record.scrypt_n,
            r=record.scrypt_r,
            p=record.scrypt_p,
        )
        if hmac.compare_digest(supplied, expected):
            if record.failed_attempts or record.locked_until is not None:
                self._record_attempts(0, None)
            return PinAuth.OK
        failures = record.failed_attempts + 1
        if failures >= MAX_ATTEMPTS:
            self._record_attempts(0, now + LOCKOUT_SECONDS)
            return PinAuth.LOCKED
        self._record_attempts(failures, None)
        return PinAuth.WRONG

    def _record_attempts(self, failures: int, locked_until: float | None) -> None:
        try:
            self._database.update_admin_pin_attempts(failures, locked_until)
        except DatabaseError as exc:
            logger.error("Could not save the administrator PIN attempt state: %s", exc)

    def locked_for(self) -> float:
        try:
            record = self._database.admin_pin_record()
        except DatabaseError:
            return 0.0
        if record is None or record.locked_until is None:
            return 0.0
        return max(0.0, record.locked_until - self._clock())

    def reset(self) -> bool:
        return self._database.clear_admin_pin()


def provision_from_environment(
    store: AdminPinStore, environment: Mapping[str, str] | None = None
) -> bool:
    """Create the first PIN from ``FACEID_ADMIN_PIN``; never overwrite one."""
    source = environment if environment is not None else os.environ
    value = source.get(_ENVIRONMENT_KEY, "")
    if not value or store.exists:
        return False
    try:
        store.set_pin(value)
    except PinFormatError:
        return False
    return True


def import_legacy_pin(store: AdminPinStore, path: str | Path) -> bool:
    """Move a PIN written by an older release from its JSON file into SQLite.

    The old file held only a salt and a scrypt hash, never the PIN itself. The
    import is one-way and only runs when the database has no PIN yet; the file is
    removed after a successful write so one credential does not live in two places.
    """
    source = Path(path)
    if store.exists or not source.is_file():
        return False
    try:
        payload = json.loads(source.read_text(encoding="utf-8"))
        salt = bytes.fromhex(str(payload["salt"]))
        pin_hash = bytes.fromhex(str(payload["hash"]))
        n = int(payload.get("n", _SCRYPT_N))
        r = int(payload.get("r", _SCRYPT_R))
        p = int(payload.get("p", _SCRYPT_P))
    except (OSError, json.JSONDecodeError, KeyError, TypeError, ValueError) as exc:
        logger.warning("Ignoring an unreadable legacy admin PIN: %s", exc)
        return False
    if not salt or not pin_hash or not _valid_scrypt(n, r, p):
        logger.warning("Ignoring a legacy admin PIN with invalid parameters.")
        return False
    store.import_material(pin_hash, salt, n, r, p)
    try:
        source.unlink()
    except OSError as exc:  # pragma: no cover - permissions or a read-only folder
        logger.warning("Imported the legacy admin PIN but could not remove %s: %s", source, exc)
    return True


def _valid_scrypt(n: int, r: int, p: int) -> bool:
    return 2**12 <= n <= 2**16 and 1 <= r <= 16 and 1 <= p <= 4
