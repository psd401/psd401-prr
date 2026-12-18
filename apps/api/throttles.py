# ABOUTME: Staff API throttles: sign-in, token minting, and one ceiling per credential.
# ABOUTME: The per-credential ceiling alerts the records team on its first refusal.
import logging

from rest_framework.authtoken.models import Token
from rest_framework.throttling import AnonRateThrottle, UserRateThrottle

from apps.configuration import runtime
from apps.records import notifications
from apps.records.throttles import _AtomicFixedWindowThrottle

logger = logging.getLogger(__name__)


class StaffLoginThrottle(AnonRateThrottle):
    scope = "staff_login"

    def get_rate(self):
        return runtime.get("PRR_STAFF_LOGIN_RATE")


class PersonalAccessTokenCreateThrottle(UserRateThrottle):
    scope = "personal_token_create"

    def get_rate(self):
        return runtime.get("PRR_PERSONAL_TOKEN_CREATE_RATE")


class StaffApiPerCredentialThrottle(_AtomicFixedWindowThrottle):
    """Bound what one signed-in person or one token can pull per minute.

    The staff API can list and download every request. A stolen session or
    token should hit a wall well short of a bulk copy, and the team should
    hear about it. Each credential is keyed on its own row and creation time,
    so a reused primary key never inherits another credential's count.
    """

    scope = "staff_api_per_credential"
    rejection_reason = "per_credential_rate_limit"

    def __init__(self):
        # The rate depends on the caller, so it is chosen per request.
        pass

    def _credential(self, request):
        user = getattr(request, "user", None)
        if user is None or not user.is_authenticated:
            return None, None
        auth = getattr(request, "auth", None)
        if isinstance(auth, Token):
            return "PRR_SERVICE_TOKEN_API_RATE", f"service:{auth.pk}:{auth.created}"
        if auth is not None and getattr(auth, "pk", None) is not None:
            created = getattr(auth, "created_at", "")
            return "PRR_STAFF_API_RATE", f"pat:{auth.pk}:{created}"
        joined = getattr(user, "date_joined", "")
        return "PRR_STAFF_API_RATE", f"user:{user.pk}:{joined}"

    def allow_request(self, request, view):
        setting, identity = self._credential(request)
        if setting is None or identity is None:
            return True
        self._identity = identity
        self.rate = runtime.get(setting)
        limit, duration = self.parse_rate(self.rate)
        if limit is None or duration is None:
            return True
        self.num_requests = limit
        self.duration = duration
        count = self._count(request, view)
        if count is None or count <= limit:
            return True
        if count == limit + 1:
            self._alert(request, setting)
        logger.warning("Request throttled: %s", self.rejection_reason)
        return False

    def get_cache_key(self, request, view):
        return self._identity

    def _alert(self, request, setting):
        username = request.user.get_username()
        try:
            notifications.notify_inbound_mailbox(
                signal_type="api.credential_ceiling",
                subject="[URGENT] One account hit the staff API ceiling",
                template_name="notifications/api_credential_ceiling.txt",
                context={
                    "username": username,
                    "rate": self.rate,
                    "kind": (
                        "integration token"
                        if setting == "PRR_SERVICE_TOKEN_API_RATE"
                        else "staff sign-in or personal token"
                    ),
                    "path": request.path,
                },
                condition_key=f"api-ceiling:{self._identity}:{self._window}",
                immediate=True,
            )
        except Exception:
            logger.exception("Could not send the API ceiling alert.")
