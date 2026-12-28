"""Password hashing for the app lock screen (no UI dependencies).

The app password is a lock screen, not encryption: it keeps people out of
the app, but the database file itself stays readable. Hashes use scrypt with
a random salt and record their own parameters, so they can be strengthened
later without breaking existing hashes.
"""

from __future__ import annotations

import hashlib
import hmac
import secrets

MIN_PASSWORD_LENGTH = 4

# scrypt cost: N=2^15, r=8, p=1 needs ~32 MiB and takes ~0.1 s.
_N, _R, _P = 2**15, 8, 1
_MAXMEM = 64 * 1024 * 1024
_SALT_BYTES = 16
_KEY_BYTES = 32


def _scrypt(password: str, salt: bytes, n: int, r: int, p: int) -> bytes:
    return hashlib.scrypt(
        password.encode("utf-8"), salt=salt, n=n, r=r, p=p,
        maxmem=_MAXMEM, dklen=_KEY_BYTES,
    )


def hash_password(password: str) -> str:
    """Return "scrypt$N$r$p$<salt hex>$<hash hex>" for storage."""
    salt = secrets.token_bytes(_SALT_BYTES)
    digest = _scrypt(password, salt, _N, _R, _P)
    return f"scrypt${_N}${_R}${_P}${salt.hex()}${digest.hex()}"


def verify_password(password: str, stored: str) -> bool:
    """Check `password` against a stored hash in constant time."""
    try:
        scheme, n, r, p, salt_hex, digest_hex = stored.split("$")
        if scheme != "scrypt":
            return False
        expected = bytes.fromhex(digest_hex)
        actual = _scrypt(password, bytes.fromhex(salt_hex), int(n), int(r), int(p))
    except (ValueError, TypeError):
        return False  # malformed hash
    return hmac.compare_digest(actual, expected)


def validate_new_password(password: str) -> None:
    """Raise ValueError if `password` is not acceptable as a new password."""
    if len(password) < MIN_PASSWORD_LENGTH:
        raise ValueError(f"password must be at least {MIN_PASSWORD_LENGTH} characters")
    if not password.strip():
        raise ValueError("password cannot be only spaces")
