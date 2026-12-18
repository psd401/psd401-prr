# ABOUTME: Integration-identity tokens are stored as a SHA-256 digest, never plaintext.
# ABOUTME: The secret is shown once at issue; rows expire after a district-set age.
import hashlib
import secrets
from dataclasses import dataclass
from datetime import timedelta

from rest_framework.authtoken.models import Token

from apps.configuration import runtime

SERVICE_TOKEN_MARKER = "prr_svc_"
# DRF's Token.key column is 40 characters; 160 bits of SHA-256 stays
# preimage-resistant for a 256-bit random secret.
DIGEST_LENGTH = 40


@dataclass(frozen=True)
class IssuedServiceToken:
    token: Token
    plaintext: str

    def __getattr__(self, name):
        if name.startswith("__") or name in {"token", "plaintext"}:
            raise AttributeError(name)
        # Read-through to the stored row (pk, user, created) for callers
        # that only need its metadata; the stored key is the digest.
        return getattr(self.token, name)


def digest(plaintext):
    """Return the stored form of a presented service token."""
    return hashlib.sha256(str(plaintext).encode()).hexdigest()[:DIGEST_LENGTH]


def issue(user):
    """Create the user's token row and return the secret exactly once."""
    plaintext = f"{SERVICE_TOKEN_MARKER}{secrets.token_urlsafe(32)}"
    token = Token.objects.create(key=digest(plaintext), user=user)
    return IssuedServiceToken(token=token, plaintext=plaintext)


def max_age():
    return timedelta(days=runtime.get("PRR_SERVICE_TOKEN_MAX_AGE_DAYS"))


def expires_at(created):
    if created is None:
        return None
    return created + max_age()
