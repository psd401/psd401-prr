# ABOUTME: Audit rows name the requester's address, not the Caddy container's:
# ABOUTME: one trusted hop's X-Forwarded-For is honored only from a private peer.
from django.test import RequestFactory, SimpleTestCase

from apps.api.client_address import (
    TrustedProxyClientAddressMiddleware,
    client_address,
)


class ClientAddressTests(SimpleTestCase):
    def test_the_proxy_supplied_address_wins_behind_a_private_peer(self):
        self.assertEqual(client_address("192.0.2.10", "198.51.100.7"), "198.51.100.7")

    def test_only_the_hop_the_proxy_added_is_trusted(self):
        self.assertEqual(
            client_address("192.0.2.10", "203.0.113.66, 198.51.100.7"),
            "198.51.100.7",
        )

    def test_a_public_peer_cannot_claim_another_address(self):
        self.assertEqual(client_address("9.9.9.9", "192.0.2.99"), "9.9.9.9")

    def test_garbage_in_the_header_is_ignored(self):
        self.assertEqual(client_address("192.0.2.10", "not-an-ip"), "192.0.2.10")
        self.assertEqual(client_address("192.0.2.10", ""), "192.0.2.10")
        self.assertEqual(client_address(None, "198.51.100.7"), None)

    def test_the_middleware_rewrites_remote_addr_for_the_audit_log(self):
        seen = {}

        def view(request):
            seen["addr"] = request.META["REMOTE_ADDR"]

        request = RequestFactory().get(
            "/", REMOTE_ADDR="192.0.2.10", HTTP_X_FORWARDED_FOR="198.51.100.7",
        )
        TrustedProxyClientAddressMiddleware(view)(request)

        self.assertEqual(seen["addr"], "198.51.100.7")


class HostedMcpForwardsTheClientTests(SimpleTestCase):
    def test_the_internal_api_call_carries_the_real_client_address(self):
        from integrations.mcp.hosted import DjangoPRRClient

        scope = {
            "type": "http",
            "scheme": "https",
            "client": ("192.0.2.10", 51000),
            "headers": [
                (b"authorization", b"Token prr_pat_x"),
                (b"host", b"prr.example.test"),
                (b"x-forwarded-for", b"198.51.100.7"),
            ],
        }

        client = DjangoPRRClient.from_scope(scope)
        try:
            self.assertEqual(client.remote_addr, "198.51.100.7")
        finally:
            client.close()
