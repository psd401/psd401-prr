# ABOUTME: The password backend, for a developer's machine only: local sign-in
# ABOUTME: mode on a development deployment. Production signs in with Google.
"""Passwords are a developer convenience, never a production door.

Standard 19 rule 1: no service collects passwords or runs its own login. The
break-glass password sign-in that used to open beside Google is gone; the way
back in when Google sign-in is broken is ``manage.py recover_sign_in_setting``
on the host, under the AWS break-glass role (docs/google-identity-bootstrap.md).

The backend stays installed so a developer can switch modes without a restart,
and asks on every attempt. It answers a password only in local sign-in mode on
a development deployment. A production deployment refuses a password even if
the store somehow says local, and an unreadable store refuses too: a password
door is the last thing that may fail open. ``user_can_authenticate`` is
inherited unchanged, so an inactive account is still refused.
"""

import logging

from django.conf import settings
from django.contrib.auth.backends import ModelBackend

logger = logging.getLogger(__name__)


def password_sign_in_allowed() -> bool:
    """Whether a password may be exchanged for a session right now."""
    from apps.configuration import runtime

    if settings.PRR_DEPLOYMENT_MODE == "production":
        return False
    try:
        return str(runtime.get("PRR_AUTH_MODE")).lower() == "local"
    except Exception:  # an unreadable store closes the door
        logger.exception("Password sign-in gate could not be read; refusing.")
        return False


class GatedPasswordBackend(ModelBackend):
    """``ModelBackend``, but only on a developer machine in local mode."""

    def authenticate(self, request, username=None, password=None, **kwargs):
        if not password_sign_in_allowed():
            return None
        return super().authenticate(
            request, username=username, password=password, **kwargs
        )
