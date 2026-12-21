"""RFC 6238 TOTP for authenticator apps. SHA-1, 6 digits, 30-second step."""

from __future__ import annotations

import base64
import hashlib
import hmac
import secrets
import struct
import time

STEP_SECONDS = 30
DIGITS = 6


def generate_secret() -> str:
    return base64.b32encode(secrets.token_bytes(20)).decode("ascii").rstrip("=")


def totp_code(secret: str, for_time: int | None = None) -> str:
    padded = secret + "=" * ((8 - len(secret) % 8) % 8)
    key = base64.b32decode(padded, casefold=True)
    counter = int((time.time() if for_time is None else for_time) // STEP_SECONDS)
    digest = hmac.new(key, struct.pack(">Q", counter), hashlib.sha1).digest()
    offset = digest[-1] & 0x0F
    number = struct.unpack(">I", digest[offset : offset + 4])[0] & 0x7FFFFFFF
    return f"{number % (10 ** DIGITS):0{DIGITS}d}"


def verify_totp(secret: str | None, code: str) -> bool:
    if not secret:
        return False
    cleaned = code.strip().replace(" ", "")
    if not cleaned.isdigit() or len(cleaned) != DIGITS:
        return False
    now = int(time.time())
    for delta in (-1, 0, 1):
        expected = totp_code(secret, now + delta * STEP_SECONDS)
        if hmac.compare_digest(expected, cleaned):
            return True
    return False


def otpauth_uri(email: str, secret: str) -> str:
    label = f"AppForge AI:{email}"
    return (
        f"otpauth://totp/{label}?secret={secret}&issuer=AppForge%20AI"
        f"&algorithm=SHA1&digits={DIGITS}&period={STEP_SECONDS}"
    )
