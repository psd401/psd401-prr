"""Deployment hardening from the December 2026 security audit.

Each test pins one control in the versioned deployment files, so a later edit
that quietly removes it fails here rather than in production.
"""

import subprocess
import tempfile
from pathlib import Path
from unittest.mock import patch

import yaml
from django.conf import settings
from django.test import SimpleTestCase, override_settings

ROOT = Path(settings.BASE_DIR)
APP_SERVICES = ("migrate", "web", "worker", "beat")
APP_UID = "10001:10001"


def _compose(name):
    return yaml.safe_load((ROOT / name).read_text())


class ConverterSandboxDeploymentTests(SimpleTestCase):
    """H1: untrusted-file converters run where no credential is reachable."""

    def setUp(self):
        self.deploy = _compose("docker-compose.deploy.yml")
        self.aws = _compose("docker-compose.aws.yml")
        self.converter = self.deploy["services"]["converter"]

    def test_the_sandbox_network_has_no_route_out(self):
        network = self.deploy["networks"]["converter"]
        # internal: no gateway, so no internet and no instance metadata
        # service (169.254.169.254) -- the instance role stays out of reach.
        self.assertIs(network["internal"], True)
        self.assertEqual(self.converter["networks"], ["converter"])

    def test_the_sandbox_holds_no_credential(self):
        for service in (self.converter, self.aws["services"].get("converter", {})):
            self.assertNotIn("env_file", service)
            environment = service.get("environment", {}) or {}
            for name in environment:
                self.assertFalse(
                    any(
                        marker in name
                        for marker in ("SECRET", "PASSWORD", "TOKEN", "GOOGLE", "AWS", "DATABASE")
                    ),
                    name,
                )
        self.assertEqual(self.converter["volumes"], ["converterwork:/work"])
        self.assertNotIn("converter", self.aws["services"])

    def test_the_sandbox_runs_unprivileged_and_read_only(self):
        self.assertEqual(self.converter["user"], "10002:10002")
        self.assertIs(self.converter["read_only"], True)
        self.assertEqual(self.converter["cap_drop"], ["ALL"])
        self.assertIn("no-new-privileges:true", self.converter["security_opt"])
        self.assertIn("pids_limit", self.converter)
        self.assertIn("mem_limit", self.converter)
        self.assertEqual(
            self.converter["entrypoint"],
            ["python", "/app/docker/converter/server.py"],
        )
        self.assertIn("healthcheck", self.converter)

    def test_every_application_process_is_told_where_the_sandbox_is(self):
        for name in APP_SERVICES:
            environment = self.deploy["services"][name]["environment"]
            self.assertEqual(
                environment.get("PRR_CONVERTER_SANDBOX_URL"),
                "http://converter:8100",
                name,
            )

    def test_application_processes_reach_both_networks(self):
        for name in ("web", "worker", "beat"):
            networks = self.deploy["services"][name]["networks"]
            self.assertIn("default", networks, name)
            self.assertIn("converter", networks, name)

    def test_the_deployment_starts_the_sandbox_before_web_is_replaced(self):
        stack = (ROOT / "deploy/release.sh").read_text()
        start = stack.index('\ncompose_runtime up -d --no-deps converter\n')
        healthy = stack.index("converter healthy replacement_converter_unavailable")
        web = stack.index('\ncompose_runtime up -d --no-deps --force-recreate web\n')
        self.assertLess(start, healthy)
        self.assertLess(healthy, web)

    def test_the_image_has_dedicated_unprivileged_users(self):
        dockerfile = (ROOT / "Dockerfile").read_text()
        self.assertIn("useradd --system --uid 10001", dockerfile)
        self.assertIn("useradd --system --uid 10002", dockerfile)
        self.assertIn("install -d -o 10002 -g 10002 -m 700 /work", dockerfile)


class RendererSandboxDeploymentTests(SimpleTestCase):
    """H1: PDFs and images are opened in a sandbox just as closed."""

    def setUp(self):
        self.deploy = _compose("docker-compose.deploy.yml")
        self.renderer = self.deploy["services"]["renderer"]
        self.converter = self.deploy["services"]["converter"]

    def test_it_is_as_locked_down_as_the_converter(self):
        for key in (
            "image", "entrypoint", "user", "read_only", "cap_drop",
            "security_opt", "healthcheck",
        ):
            self.assertEqual(self.renderer[key], self.converter[key], key)
        self.assertIn("pids_limit", self.renderer)
        self.assertIn("mem_limit", self.renderer)
        self.assertNotIn("env_file", self.renderer)
        self.assertEqual(self.renderer["volumes"], ["rendererwork:/work"])
        self.assertNotIn("renderer", _compose("docker-compose.aws.yml")["services"])

    def test_the_two_sandboxes_cannot_reach_each_other_or_out(self):
        self.assertEqual(self.renderer["networks"], ["renderer"])
        self.assertIs(self.deploy["networks"]["renderer"]["internal"], True)

    def test_each_sandbox_offers_only_its_own_tools(self):
        tools = self.renderer["environment"]["CONVERTER_TOOLS"]
        self.assertEqual(tools, "pdf_tool")
        self.assertNotIn(tools, self.converter["environment"]["CONVERTER_TOOLS"])
        self.assertEqual(self.renderer["environment"]["CONVERTER_MAX_JOBS"], "1")

    def test_every_application_process_reaches_it(self):
        for name in APP_SERVICES:
            self.assertEqual(
                self.deploy["services"][name]["environment"]["PRR_RENDERER_SANDBOX_URL"],
                "http://renderer:8100",
            )
        for name in ("web", "worker", "beat"):
            self.assertIn("renderer", self.deploy["services"][name]["networks"])

    def test_the_release_starts_it_before_web_is_replaced(self):
        script = (ROOT / "deploy/release.sh").read_text()
        self.assertLess(
            script.index("renderer healthy replacement_renderer_unavailable"),
            script.index("\ncompose_runtime up -d --no-deps --force-recreate web\n"),
        )


class NoAccountFromTheEnvironmentTests(SimpleTestCase):
    """M6: production never makes an administrator out of a variable."""

    def test_no_deployed_service_is_given_a_superuser(self):
        for name in ("docker-compose.deploy.yml", "docker-compose.aws.yml"):
            self.assertNotIn("DJANGO_SUPERUSER", (ROOT / name).read_text())

    def _entrypoint(self, mode):
        """Run the real entrypoint with python replaced by a recorder."""
        with tempfile.TemporaryDirectory() as folder:
            log = Path(folder) / "calls"
            stub = Path(folder) / "python"
            stub.write_text(f'#!/bin/bash\necho "$*" >>"{log}"\n')
            stub.chmod(0o755)
            subprocess.run(
                ["/bin/bash", str(ROOT / "docker/entrypoint.sh"), "true"],
                check=True,
                capture_output=True,
                env={
                    "PATH": f"{folder}:/usr/bin:/bin",
                    "PRR_DEPLOYMENT_MODE": mode,
                    "DJANGO_SUPERUSER_USERNAME": "someone",
                    "DJANGO_SUPERUSER_EMAIL": "someone@example.org",
                    "DJANGO_SUPERUSER_PASSWORD": "not-a-real-one",
                },
            )
            return log.read_text()

    def test_the_entrypoint_ignores_one_in_production(self):
        self.assertNotIn("createsuperuser", self._entrypoint("production"))
        self.assertIn("createsuperuser", self._entrypoint("development"))


class ContinuousOpenSslCheckTests(SimpleTestCase):
    def test_ci_asks_the_base_image_the_dockerfile_names(self):
        workflow = (ROOT / ".github/workflows/ci.yml").read_text()
        self.assertIn("ssl.OPENSSL_VERSION_INFO[:2] < (3, 5)", workflow)
        bases = [
            line for line in (ROOT / "Dockerfile").read_text().splitlines()
            if line.startswith("FROM python:")
        ]
        self.assertEqual(len(bases), 1)
        self.assertNotIn(" ", bases[0].removeprefix("FROM "))


class NonRootApplicationTests(SimpleTestCase):
    """H1: the application processes do not run as root in production."""

    def test_every_application_service_runs_as_the_app_user(self):
        deploy = _compose("docker-compose.deploy.yml")
        for name in APP_SERVICES:
            service = deploy["services"][name]
            with self.subTest(service=name):
                self.assertEqual(service["user"], APP_UID)
                self.assertEqual(service["cap_drop"], ["ALL"])
                self.assertIn("no-new-privileges:true", service["security_opt"])

    def test_the_deployment_hands_the_mounted_secrets_to_the_app_user(self):
        # The app user must read the keyless Google configuration mounted at
        # /run/secrets; nothing else on the host may.
        stack = (ROOT / "deploy/release.sh").read_text()
        self.assertIn('\nchown -R 10001:10001 /srv/prr/secrets\n', stack)
        self.assertIn('\nchmod -R u=rX,go= /srv/prr/secrets\n', stack)
        chown = stack.index('\nchown -R 10001:10001 /srv/prr/secrets\n')
        build = stack.index("docker build --quiet")
        self.assertLess(chown, build)


class CaddyEdgeTests(SimpleTestCase):
    """H2 and post-quantum: the TLS edge bounds clients and prefers ML-KEM."""

    def setUp(self):
        self.caddyfile = (ROOT / "docker" / "Caddyfile").read_text()

    def test_tls_is_1_3_only_with_the_hybrid_post_quantum_group_first(self):
        self.assertIn("protocols tls1.3\n", self.caddyfile)
        self.assertIn("curves x25519mlkem768 x25519 secp256r1", self.caddyfile)

    def test_slow_clients_cannot_hold_connections(self):
        self.assertIn("read_header 15s", self.caddyfile)
        self.assertIn("idle 2m", self.caddyfile)
        self.assertIn("max_header_size 32KB", self.caddyfile)

    def test_request_bodies_are_bounded_before_the_application(self):
        self.assertIn(
            "@public_intake path /api/public/requests /api/public/requests/",
            self.caddyfile,
        )
        self.assertIn("request_body @public_intake {\n\t\tmax_size 60MB", self.caddyfile)
        self.assertIn("request_body {\n\t\tmax_size 2200MB", self.caddyfile)

    def test_the_proxy_still_overwrites_the_forwarded_scheme(self):
        self.assertIn("header_up X-Forwarded-Proto https", self.caddyfile)


class PostQuantumRuntimeCheckTests(SimpleTestCase):
    """Outbound TLS from the app (Google, S3, Aware) offers ML-KEM only when
    the image's OpenSSL is 3.5 or later; a base-image change must not
    silently drop it."""

    def test_production_warns_when_openssl_cannot_offer_ml_kem(self):
        from apps.api.checks import post_quantum_tls_checks

        with override_settings(PRR_DEPLOYMENT_MODE="production"), patch(
            "apps.api.checks.ssl.OPENSSL_VERSION_INFO", (3, 0, 13, 0, 15),
        ):
            ids = [message.id for message in post_quantum_tls_checks(None)]

        self.assertEqual(ids, ["api.W021"])

    def test_production_is_quiet_on_openssl_3_5(self):
        from apps.api.checks import post_quantum_tls_checks

        with override_settings(PRR_DEPLOYMENT_MODE="production"), patch(
            "apps.api.checks.ssl.OPENSSL_VERSION_INFO", (3, 5, 9, 0, 15),
        ):
            self.assertEqual(post_quantum_tls_checks(None), [])

    def test_the_app_image_is_on_a_base_that_ships_openssl_3_5(self):
        dockerfile = (Path(settings.BASE_DIR) / "Dockerfile").read_text()
        self.assertIn("FROM python:3.12-slim-trixie", dockerfile)


class ConverterRunsOneJobAtATimeTests(SimpleTestCase):
    """Every job runs as the same uid, so two jobs in flight could read each
    other's inputs if one were exploited. One job at a time removes that."""

    def test_the_deployed_converter_and_the_server_default_run_one_job(self):
        compose = yaml.safe_load((ROOT / "docker-compose.deploy.yml").read_text())
        env = compose["services"]["converter"]["environment"]
        self.assertEqual(str(env["CONVERTER_MAX_JOBS"]), "1")
        server = (ROOT / "docker/converter/server.py").read_text()
        self.assertIn('os.environ.get("CONVERTER_MAX_JOBS", "1")', server)
