# ABOUTME: Enroll (or replace) a superuser's break-glass authenticator and print its
# ABOUTME: otpauth URI once. Run on the host; the secret is never shown again.
from django.contrib.auth import get_user_model
from django.core.management.base import BaseCommand, CommandError

from apps.api import totp
from apps.api.models import BreakGlassTotp
from apps.audit.models import audit
from apps.configuration import secrets


class Command(BaseCommand):
    help = "Enroll a superuser's authenticator app for break-glass sign-in."

    def add_arguments(self, parser):
        parser.add_argument("username")

    def handle(self, *args, **options):
        user = (
            get_user_model()
            ._default_manager.filter(username=options["username"])
            .first()
        )
        if (
            user is None
            or not getattr(user, "is_superuser", False)
            or not user.is_active
        ):
            raise CommandError("Break-glass factors are only for active superusers.")
        secret = totp.new_secret()
        BreakGlassTotp.objects.update_or_create(
            user=user,
            defaults={"secret_sealed": secrets.encrypt(secret), "last_step": 0},
        )
        audit(
            "auth.break_glass_factor_enrolled",
            target=user.get_username(),
            actor=None,
        )
        self.stdout.write(
            "Add this to an authenticator app now; it will not be shown again:\n"
            f"{totp.provisioning_uri(secret, user.get_username())}"
        )
