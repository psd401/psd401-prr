# ABOUTME: The password backend, always installed and always gated on the
# ABOUTME: settings store rather than on what the process started with.
"""A break-glass door has to be openable during the incident.

``AUTHENTICATION_BACKENDS`` used to gain ``ModelBackend`` only when the
process started in local sign-in mode or with break-glass already enabled.
That is the wrong moment to decide: the break-glass path exists precisely
for the hour when Google sign-in is broken, and opening it meant editing the
host's environment and restarting — the operation moving settings into the
application was meant to remove.

So the backend is always installed and asks the settings store on every
attempt. It answers a password only when local sign-in is the mode, or when
an Application Admin has deliberately turned break-glass on with a reason on
the record. Otherwise it declines, exactly as an absent backend would, and
Django falls through to the OIDC backend.

Two details are load-bearing:

* it declines rather than raising, so a settings store that cannot be read
  fails closed into "no password sign-in" instead of into an error page that
  reveals the store is down;
* ``user_can_authenticate`` is inherited unchanged, so an inactive account is
  still refused.
"""

import logging

from django.contrib.auth.backends import ModelBackend

logger = logging.getLogger(__name__)


def _local_mode() -> bool:
    from apps.configuration import runtime

    return str(runtime.get("PRR_AUTH_MODE")).lower() == "local"


def notify_break_glass_sign_in(user, request) -> None:
    from apps.records import notifications

    try:
        notifications.notify_inbound_mailbox(
            signal_type="auth.break_glass_sign_in",
            subject="[URGENT] Break-glass password sign-in used",
            template_name="notifications/break_glass_sign_in.txt",
            context={
                "username": user.get_username(),
                "ip_address": getattr(request, "META", {}).get("REMOTE_ADDR", ""),
            },
            condition_key=f"break-glass:{user.pk}:{user.last_login}",
            immediate=True,
        )
    except Exception:  # the sign-in is audited even if the mail fails
        logger.exception("Could not send the break-glass sign-in alert.")


def password_sign_in_allowed() -> bool:
    """Whether a district password may be exchanged for a session right now."""
    from apps.configuration import runtime

    try:
        if str(runtime.get("PRR_AUTH_MODE")).lower() == "local":
            return True
        return bool(runtime.get("PRR_BREAK_GLASS_PASSWORD_AUTH"))
    except Exception:  # an unreadable store closes the door
        logger.exception("Password sign-in gate could not be read; refusing.")
        return False


class GatedPasswordBackend(ModelBackend):
    """``ModelBackend``, but only while the application says passwords count."""

    def authenticate(
        self, request, username=None, password=None, totp_code=None, **kwargs
    ):
        if not password_sign_in_allowed():
            return None
        user = super().authenticate(
            request, username=username, password=password, **kwargs
        )
        if user is None:
            return None
        try:
            local = _local_mode()
        except Exception:
            logger.exception("Sign-in mode could not be read; refusing.")
            return None
        if local:
            return user
        # Break-glass: Google sign-in is bypassed, so a password alone is not
        # enough. The account must hold an enrolled authenticator and present
        # a fresh code; every success is audited and alerted.
        if not self._second_factor_ok(user, totp_code):
            logger.warning("Break-glass sign-in refused: second factor.")
            return None
        from apps.audit.models import audit

        audit(
            "auth.break_glass_sign_in",
            target=user.get_username(),
            actor=user,
            ip_address=getattr(request, "META", {}).get("REMOTE_ADDR"),
        )
        notify_break_glass_sign_in(user, request)
        return user

    @staticmethod
    def _second_factor_ok(user, code) -> bool:
        from django.db import transaction

        from apps.configuration import secrets

        from . import totp
        from .models import BreakGlassTotp

        with transaction.atomic():
            factor = (
                BreakGlassTotp.objects.select_for_update()
                .filter(user=user)
                .first()
            )
            if factor is None:
                return False
            try:
                secret = factor.secret()
            except secrets.SecretUnreadable:
                return False
            step = totp.matching_step(secret, code, after_step=factor.last_step)
            if step is None:
                return False
            BreakGlassTotp.objects.filter(pk=factor.pk).update(last_step=step)
        return True
