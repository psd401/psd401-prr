# ABOUTME: Unit tests for the district-host finder the deployment guard tests
# ABOUTME: use; the host names here are made up.
from django.test import SimpleTestCase

from apps.api.tests.district_hosts import PRODUCTION_HOST, district_hosts


class DistrictHostsTests(SimpleTestCase):
    def test_finds_hosts_in_urls_quotes_and_bare_text(self):
        text = (
            'url = "https://example-old.psd401.net/path"\n'
            "host: example-dev.PSD401.net\n"
            f'prod = "{PRODUCTION_HOST}"\n'
        )
        self.assertEqual(
            district_hosts(text),
            {"example-old.psd401.net", "example-dev.psd401.net", PRODUCTION_HOST},
        )

    def test_mail_address_on_a_host_counts_as_that_host(self):
        self.assertEqual(
            district_hosts('notify = "ops@example-dev.psd401.net"'),
            {"example-dev.psd401.net"},
        )

    def test_bare_district_mail_domain_is_not_a_host(self):
        self.assertEqual(
            district_hosts('DEFAULT_FROM_EMAIL = "office@psd401.net"'), set()
        )

    def test_subdomain_of_production_is_its_own_host(self):
        self.assertEqual(
            district_hosts(f"https://example.{PRODUCTION_HOST}/"),
            {f"example.{PRODUCTION_HOST}"},
        )

    def test_other_domains_are_ignored(self):
        self.assertEqual(
            district_hosts("https://example.com https://psd401.net.example.org"),
            set(),
        )
