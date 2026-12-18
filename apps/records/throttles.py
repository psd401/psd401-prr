import hashlib
import ipaddress
import logging
import time

from django.core.cache import cache
from rest_framework.throttling import BaseThrottle, SimpleRateThrottle

from apps.configuration import runtime

from . import notifications

logger = logging.getLogger(__name__)


def public_intake_client_ip(request):
    return BaseThrottle().get_ident(request)


def network_of(address):
    """The network an address sits in: its IPv4 /24 or its IPv6 /48.

    One sender commonly holds many neighbouring addresses (a cloud subnet, an
    IPv6 delegation), so a per-address ceiling alone is a ceiling per
    address, not per sender. Anything unparseable keys on itself.
    """
    try:
        parsed = ipaddress.ip_address(str(address).strip())
    except ValueError:
        return str(address)
    prefix = 24 if parsed.version == 4 else 48
    return str(ipaddress.ip_network(f"{parsed}/{prefix}", strict=False))


class _AtomicFixedWindowThrottle(SimpleRateThrottle):
    """A shared-cache hard ceiling rather than DRF's intentionally fuzzy list."""

    rejection_reason = "rate_limit"
    timer = time.time
    # Set by SimpleRateThrottle.__init__ (or per request) from parse_rate.
    num_requests: int
    duration: int

    def _count(self, request, view):
        """Count this request in its window; ``None`` when nothing is counted."""
        if self.rate is None:
            return None
        identity = self.get_cache_key(request, view)
        if identity is None:
            return None

        now = self.timer()
        window = int(now // self.duration)
        digest = hashlib.sha256(identity.encode()).hexdigest()
        key = f"throttle_{self.scope}_{digest}_{window}"
        self._window = window
        self._wait = max(1, ((window + 1) * self.duration) - now)
        timeout = int(self._wait) + 1

        if cache.add(key, 1, timeout=timeout):
            return 1
        try:
            return cache.incr(key)
        except ValueError:
            return 1 if cache.add(key, 1, timeout=timeout) else cache.incr(key)

    def allow_request(self, request, view):
        count = self._count(request, view)
        if count is None or count <= self.num_requests:
            return True
        logger.warning("Request throttled: %s", self.rejection_reason)
        return False

    def wait(self):
        return self._wait


class PublicIntakePerIpThrottle(_AtomicFixedWindowThrottle):
    scope = "public_intake_per_ip"
    rejection_reason = "per_ip_rate_limit"

    def get_rate(self):
        return runtime.get("PRR_PUBLIC_INTAKE_PER_IP_RATE")

    def get_cache_key(self, request, view):
        return self.get_ident(request)


class PublicIntakePerNetworkThrottle(_AtomicFixedWindowThrottle):
    """A ceiling per sending network, so rotating addresses buys nothing."""

    scope = "public_intake_per_network"
    rejection_reason = "per_network_rate_limit"

    def get_rate(self):
        return runtime.get("PRR_PUBLIC_INTAKE_PER_NETWORK_RATE")

    def get_cache_key(self, request, view):
        return network_of(self.get_ident(request))


class PublicIntakeGlobalThrottle(_AtomicFixedWindowThrottle):
    """Tell the records team about a flood; never refuse a requester.

    This used to be a hard ceiling on everyone combined, which made the
    statutory intake channel easy to close: about fifty addresses at the
    per-address rate exhausted a day's budget in an hour, and every genuine
    requester was then refused (security audit H3, 2026-12-18). Per-address
    and per-network ceilings, and the edge in front of the host, stop a
    flood; this only makes sure a person hears about one, once per window.
    """

    scope = "public_intake_global"
    rejection_reason = "global_rate_alert"

    def get_rate(self):
        return runtime.get("PRR_PUBLIC_INTAKE_GLOBAL_RATE")

    def get_cache_key(self, request, view):
        return "all-public-intake"

    def allow_request(self, request, view):
        count = self._count(request, view)
        if count is not None and count == self.num_requests + 1:
            logger.warning("Public intake surge: %s submissions this window", count)
            try:
                notifications.notify_inbound_mailbox(
                    signal_type="intake.surge",
                    subject="[URGENT] Unusual volume on the public request form",
                    template_name="notifications/intake_surge.txt",
                    context={"rate": runtime.get("PRR_PUBLIC_INTAKE_GLOBAL_RATE")},
                    condition_key=f"intake-surge:{self._window}",
                    immediate=True,
                )
            except Exception:
                logger.exception("Public intake surge alert could not be sent")
        return True


class InstallmentDownloadPerIpThrottle(_AtomicFixedWindowThrottle):
    scope = "installment_download_per_ip"
    rejection_reason = "installment_download_per_ip_rate_limit"

    def get_rate(self):
        return runtime.get("PRR_INSTALLMENT_DOWNLOAD_PER_IP_RATE")

    def get_cache_key(self, request, view):
        return self.get_ident(request)


class InstallmentAccessCodePerIpThrottle(_AtomicFixedWindowThrottle):
    """A hard ceiling on one address guessing installment access codes.

    The package view reads a code from a POST and from nothing else, so
    only a POST counts; reading the page or fetching an uncoded package is
    governed by the download throttle.
    """

    scope = "installment_access_code_per_ip"
    rejection_reason = "installment_access_code_per_ip_rate_limit"

    def get_rate(self):
        return runtime.get("PRR_INSTALLMENT_ACCESS_CODE_PER_IP_RATE")

    def get_cache_key(self, request, view):
        if request.method != "POST":
            return None
        return self.get_ident(request)


class InstallmentAccessCodePerInstallmentThrottle(_AtomicFixedWindowThrottle):
    """A hard ceiling on guessing one installment's code from anywhere.

    The per-address ceiling means nothing to a guesser with a pool of
    addresses. This one is keyed on the link itself, so the total number of
    attempts against a leaked link is bounded no matter where they come from.
    """

    scope = "installment_access_code_per_installment"
    rejection_reason = "installment_access_code_per_installment_rate_limit"

    def get_rate(self):
        return runtime.get("PRR_INSTALLMENT_ACCESS_CODE_PER_INSTALLMENT_RATE")

    def get_cache_key(self, request, view):
        if request.method != "POST":
            return None
        return f"installment:{view.kwargs.get('token', '')}"
