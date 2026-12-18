# ABOUTME: RFC 6238 time-based one-time codes for the break-glass second factor.
# ABOUTME: Standard library only; any authenticator app (SHA-1, 6 digits, 30 s) works.
import base64
import hashlib
import hmac
import secrets
import struct
import time
from urllib.parse import quote

PERIOD_SECONDS = 30
DIGITS = 6
#: Accept the previous and next period too, for clock drift on the phone.
DRIFT_STEPS = 1


def b32encode(raw):
    return base64.b32encode(raw).decode("ascii").rstrip("=")


def new_secret():
    return b32encode(secrets.token_bytes(20))


def _key(secret):
    padded = secret.upper() + "=" * (-len(secret) % 8)
    return base64.b32decode(padded)


def current_step(now=None):
    return int((time.time() if now is None else now) // PERIOD_SECONDS)


def code_at(secret, step):
    digest = hmac.new(_key(secret), struct.pack(">Q", step), hashlib.sha1).digest()
    offset = digest[-1] & 0x0F
    value = struct.unpack(">I", digest[offset:offset + 4])[0] & 0x7FFFFFFF
    return str(value % (10**DIGITS)).zfill(DIGITS)


def matching_step(secret, code, *, after_step):
    """The step ``code`` belongs to, if it is current and newer than ``after_step``."""
    code = str(code or "").strip().replace(" ", "")
    if len(code) != DIGITS or not code.isdigit():
        return None
    now = current_step()
    for step in range(now - DRIFT_STEPS, now + DRIFT_STEPS + 1):
        if step > after_step and hmac.compare_digest(code_at(secret, step), code):
            return step
    return None


def provisioning_uri(secret, account, issuer="PSD401 PRR break-glass"):
    label = quote(f"{issuer}:{account}")
    return (
        f"otpauth://totp/{label}?secret={secret}&issuer={quote(issuer)}"
        f"&algorithm=SHA1&digits={DIGITS}&period={PERIOD_SECONDS}"
    )
