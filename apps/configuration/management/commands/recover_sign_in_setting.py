# ABOUTME: The way back in when Google sign-in is broken: change one sign-in
# ABOUTME: setting from the host, as a named Application Admin, with a reason.
"""Repair staff sign-in from the host, through the Settings page's own door.

There is no password sign-in on production (standard 19 rule 1), so when
Google sign-in itself is broken (a deleted OAuth client, a wrong secret, a
mistyped domain) nobody can reach the Settings page to fix it. An operator
holding the AWS break-glass role opens a shell on the host, records the
break-glass under standard 08, and runs this.

It changes exactly one sign-in setting, through ``services.set_value`` or
``services.set_secret``: the same history row, audit row, authority check and
lockout rule as the Settings page. The change is attributed to ``--operator``,
who must be an active Application Admin. That name is typed by the operator;
the AWS session log (who opened the SSM session) is the identity of record,
and the break-glass issue ties the two together. A secret is read from stdin,
so it never appears in the shell history or the process list.
"""

import sys

from django.contrib.auth import get_user_model
from django.core.exceptions import PermissionDenied, ValidationError
from django.core.management.base import BaseCommand, CommandError

from apps.configuration import services, values
from apps.configuration.registry import spec_for
from apps.configuration.signin import SIGN_IN_KEYS


class Command(BaseCommand):
    stealth_options = ("stdin",)

    help = (
        "Change one staff sign-in setting from the host when nobody can sign "
        "in, attributed to a named Application Admin."
    )

    def add_arguments(self, parser):
        parser.add_argument("key", help="The sign-in setting to change.")
        parser.add_argument("--value", help="The new value (not for a secret).")
        parser.add_argument(
            "--secret-from-stdin",
            action="store_true",
            help="Read a secret's new value from stdin.",
        )
        parser.add_argument(
            "--operator",
            required=True,
            help="Username of the Application Admin accountable for the change.",
        )
        parser.add_argument(
            "--reason",
            required=True,
            help="Why sign-in is broken and what this change restores.",
        )

    def handle(self, *args, **options):
        key = options["key"]
        if key not in SIGN_IN_KEYS:
            raise CommandError(
                f"{key} is not a sign-in setting; change it on the Settings page."
            )
        is_secret = spec_for(key).type == values.SECRET
        if is_secret != bool(options["secret_from_stdin"]):
            raise CommandError(
                "Give --secret-from-stdin for a secret, and --value otherwise."
            )
        if is_secret:
            value = (options.get("stdin") or sys.stdin).readline().strip()
            if not value:
                raise CommandError(
                    "No secret was read from stdin; nothing was changed."
                )
        else:
            if options["value"] is None:
                raise CommandError("--value is required.")
            value = options["value"]

        operator = (
            get_user_model()
            ._default_manager.filter(
                username=options["operator"], is_active=True, is_staff=True
            )
            .first()
        )
        if operator is None:
            raise CommandError("--operator must name an active staff user.")

        change = services.set_secret if is_secret else services.set_value
        try:
            change(key, value, actor=operator, reason=options["reason"])
        except PermissionDenied as exc:
            raise CommandError(str(exc)) from exc
        except ValidationError as exc:
            raise CommandError(" ".join(exc.messages)) from exc
        self.stdout.write(f"{spec_for(key).label} changed; the change is recorded.")
