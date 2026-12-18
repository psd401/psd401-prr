# ABOUTME: Resolve the requester's address behind the single Caddy hop so audit
# ABOUTME: rows record who called, not the proxy container's private address.
import ipaddress


def _parsed(value):
    try:
        return ipaddress.ip_address(str(value).strip())
    except ValueError:
        return None


def client_address(remote_addr, forwarded_for):
    """Return the caller's address given the TCP peer and X-Forwarded-For.

    Production has exactly one trusted proxy (Caddy) on the private Docker
    network, matching DRF's ``NUM_PROXIES = 1``. Caddy replaces any
    client-supplied header, so only its rightmost entry is honored, and only
    when the peer itself is private or loopback; a public peer is the caller.
    """
    peer = _parsed(remote_addr) if remote_addr else None
    if peer is None or not (peer.is_private or peer.is_loopback):
        return remote_addr
    entries = [entry for entry in str(forwarded_for or "").split(",") if entry.strip()]
    if not entries:
        return remote_addr
    forwarded = _parsed(entries[-1])
    return str(forwarded) if forwarded is not None else remote_addr


class TrustedProxyClientAddressMiddleware:
    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        request.META["REMOTE_ADDR"] = client_address(
            request.META.get("REMOTE_ADDR"),
            request.META.get("HTTP_X_FORWARDED_FOR"),
        )
        return self.get_response(request)
