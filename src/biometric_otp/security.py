"""Secure comparison / storage helpers for OTP values.

The OTP is never kept or compared as a bare string: it is salted and
hashed with PBKDF2-HMAC-SHA256, and verification uses a constant-time
comparison to reduce timing side channels.
"""
from __future__ import annotations

import hashlib
import hmac
import os
from dataclasses import dataclass

_PBKDF2_ITERATIONS = 200_000


@dataclass(frozen=True)
class HashedOtp:
    salt: bytes
    digest: bytes

    def to_hex(self) -> str:
        return f"{self.salt.hex()}:{self.digest.hex()}"

    @staticmethod
    def from_hex(value: str) -> "HashedOtp":
        salt_hex, digest_hex = value.split(":", 1)
        return HashedOtp(salt=bytes.fromhex(salt_hex), digest=bytes.fromhex(digest_hex))


def hash_otp(otp: str, salt: bytes | None = None) -> HashedOtp:
    salt = salt if salt is not None else os.urandom(16)
    digest = hashlib.pbkdf2_hmac("sha256", otp.encode("utf-8"), salt, _PBKDF2_ITERATIONS)
    return HashedOtp(salt=salt, digest=digest)


def verify_otp(otp: str, hashed: HashedOtp) -> bool:
    candidate = hashlib.pbkdf2_hmac("sha256", otp.encode("utf-8"), hashed.salt, _PBKDF2_ITERATIONS)
    return hmac.compare_digest(candidate, hashed.digest)


def generate_numeric_otp(length: int = 6, max_digit: int = 9) -> str:
    """Cryptographically-secure random numeric OTP, for demos/testing."""
    import secrets

    if length <= 0 or not 0 <= max_digit <= 9:
        raise ValueError("OTP length must be positive and max_digit must be between 0 and 9.")
    return "".join(str(secrets.randbelow(max_digit + 1)) for _ in range(length))
