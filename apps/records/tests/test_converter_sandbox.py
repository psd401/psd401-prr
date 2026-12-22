"""Untrusted-file converters run where no credential can be reached.

LibreOffice, ffmpeg, and OCRmyPDF (Ghostscript, Tesseract) parse files that
arrive from the public form, inbound mail, and Vault exports. In production
they run in a separate container with no network route, no metadata service,
and no secrets (docker-compose.deploy.yml ``converter``). These tests pin both
sides of that boundary: the client the application calls, and the small
server inside the sandbox that runs only allowlisted tools in a throwaway
workspace.
"""

import importlib.util
import io
import subprocess
import tarfile
import threading
from pathlib import Path
from unittest.mock import patch

from django.conf import settings
from django.test import SimpleTestCase, TestCase, override_settings

from apps.records import converter_sandbox
from apps.records.converter_sandbox import (
    SandboxRefused,
    SandboxUnavailable,
    run_tool,
)


def _load_server():
    path = Path(settings.BASE_DIR) / "docker" / "converter" / "server.py"
    spec = importlib.util.spec_from_file_location("prr_converter_server", path)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


server_module = _load_server()

# Harmless stand-ins for the real converters: copy a file, fail, and hang.
TEST_TOOLS = {
    "copy": "/bin/cp",
    "fail": "/bin/false",
    "sleep": "/bin/sleep",
    "env": "/usr/bin/env",
}


class _RunningServer:
    def __init__(self, tools=None, max_body_bytes=8 * 1024 * 1024):
        self.httpd = server_module.make_server(
            "127.0.0.1",
            0,
            tools=tools or TEST_TOOLS,
            max_body_bytes=max_body_bytes,
            max_concurrent_jobs=2,
        )
        self.url = f"http://127.0.0.1:{self.httpd.server_address[1]}"
        self.thread = threading.Thread(
            target=self.httpd.serve_forever, daemon=True
        )

    def __enter__(self):
        self.thread.start()
        return self

    def __exit__(self, *exc):
        self.httpd.shutdown()
        self.httpd.server_close()
        self.thread.join(timeout=5)


class LocalModeTests(SimpleTestCase):
    """Without a sandbox address the tool runs here, as it always did."""

    @override_settings(PRR_CONVERTER_SANDBOX_URL="")
    def test_runs_the_tool_in_a_workspace_and_returns_named_outputs(self):
        result = run_tool(
            "copy",
            ["{workspace}/in.txt", "{workspace}/out.txt"],
            inputs={"in.txt": b"hello"},
            outputs=["out.txt"],
            timeout=10,
            local_binary="/bin/cp",
        )
        self.assertEqual(result.returncode, 0)
        self.assertEqual(result.outputs, {"out.txt": b"hello"})

    @override_settings(PRR_CONVERTER_SANDBOX_URL="")
    def test_a_missing_output_is_absent_not_empty(self):
        result = run_tool(
            "fail",
            [],
            inputs={},
            outputs=["out.txt"],
            timeout=10,
            local_binary="/bin/false",
        )
        self.assertNotEqual(result.returncode, 0)
        self.assertEqual(result.outputs, {})

    @override_settings(PRR_CONVERTER_SANDBOX_URL="")
    def test_a_timeout_raises_timeout_expired(self):
        with self.assertRaises(subprocess.TimeoutExpired):
            run_tool(
                "sleep",
                ["5"],
                inputs={},
                outputs=[],
                timeout=1,
                local_binary="/bin/sleep",
            )

    @override_settings(PRR_CONVERTER_SANDBOX_URL="")
    def test_a_missing_binary_raises_file_not_found(self):
        with self.assertRaises(FileNotFoundError):
            run_tool(
                "copy",
                [],
                inputs={},
                outputs=[],
                timeout=10,
                local_binary="/nonexistent/tool",
            )

    @override_settings(PRR_CONVERTER_SANDBOX_URL="")
    def test_the_tool_never_inherits_the_application_environment(self):
        with patch.dict("os.environ", {"AWS_SECRET_ACCESS_KEY": "leak"}):
            result = run_tool(
                "env",
                [],
                inputs={},
                outputs=[],
                timeout=10,
                local_binary="/usr/bin/env",
            )
        self.assertNotIn(b"AWS_SECRET_ACCESS_KEY", result.stdout)
        self.assertIn(b"HOME=", result.stdout)

    def test_unsafe_file_names_are_refused_before_anything_runs(self):
        for name in ("../escape", "a/b", "", ".hidden/..", "x" * 200):
            with self.subTest(name=name), self.assertRaises(SandboxRefused):
                run_tool(
                    "copy",
                    [],
                    inputs={name: b"x"},
                    outputs=[],
                    timeout=10,
                    local_binary="/bin/cp",
                )


class RemoteModeTests(SimpleTestCase):
    """With a sandbox address the bytes go to the sandbox and back."""

    def test_round_trip_through_the_sandbox(self):
        with _RunningServer() as server, override_settings(
            PRR_CONVERTER_SANDBOX_URL=server.url
        ):
            result = run_tool(
                "copy",
                ["{workspace}/in.bin", "{workspace}/out.bin"],
                inputs={"in.bin": b"\x00\x01payload"},
                outputs=["out.bin"],
                timeout=10,
                local_binary="/should/not/be/used",
            )
        self.assertEqual(result.returncode, 0)
        self.assertEqual(result.outputs, {"out.bin": b"\x00\x01payload"})

    def test_failure_and_stderr_come_back(self):
        with _RunningServer() as server, override_settings(
            PRR_CONVERTER_SANDBOX_URL=server.url
        ):
            result = run_tool(
                "copy",
                ["{workspace}/missing", "{workspace}/out"],
                inputs={},
                outputs=["out"],
                timeout=10,
            )
        self.assertNotEqual(result.returncode, 0)
        self.assertIn(b"missing", result.stderr)
        self.assertEqual(result.outputs, {})

    def test_a_sandbox_timeout_raises_timeout_expired(self):
        with _RunningServer() as server, override_settings(
            PRR_CONVERTER_SANDBOX_URL=server.url
        ), self.assertRaises(subprocess.TimeoutExpired):
            run_tool("sleep", ["5"], inputs={}, outputs=[], timeout=1)

    def test_a_tool_the_sandbox_does_not_offer_is_refused(self):
        with _RunningServer() as server, override_settings(
            PRR_CONVERTER_SANDBOX_URL=server.url
        ), self.assertRaises(SandboxRefused):
            run_tool("bash", ["-c", "id"], inputs={}, outputs=[], timeout=5)

    def test_the_sandbox_environment_is_not_the_server_environment(self):
        with patch.dict("os.environ", {"AWS_SECRET_ACCESS_KEY": "leak"}), \
                _RunningServer() as server, override_settings(
                    PRR_CONVERTER_SANDBOX_URL=server.url
                ):
            result = run_tool("env", [], inputs={}, outputs=[], timeout=5)
        self.assertNotIn(b"AWS_SECRET_ACCESS_KEY", result.stdout)

    def test_an_unreachable_sandbox_fails_closed(self):
        with override_settings(
            PRR_CONVERTER_SANDBOX_URL="http://127.0.0.1:9"
        ), self.assertRaises(SandboxUnavailable):
            run_tool("copy", [], inputs={}, outputs=[], timeout=5)


class ServerRefusalTests(SimpleTestCase):
    """The server trusts nothing in the job it is handed."""

    def _post(self, server, body):
        import urllib.error
        import urllib.request

        request = urllib.request.Request(
            server.url + "/run",
            data=body,
            method="POST",
            headers={"Content-Type": "application/x-tar"},
        )
        try:
            with urllib.request.urlopen(request, timeout=10) as response:
                return response.status
        except urllib.error.HTTPError as exc:
            return exc.code

    def _tar(self, members):
        buffer = io.BytesIO()
        with tarfile.open(fileobj=buffer, mode="w") as archive:
            for info, data in members:
                archive.addfile(info, io.BytesIO(data) if data is not None else None)
        return buffer.getvalue()

    def _job(self, **job):
        import json

        payload = json.dumps(
            {"tool": "copy", "args": [], "outputs": [], "timeout": 5, **job}
        ).encode()
        info = tarfile.TarInfo("job.json")
        info.size = len(payload)
        return info, payload

    def test_traversal_in_an_input_name_is_refused(self):
        evil = tarfile.TarInfo("inputs/../../etc/evil")
        evil.size = 1
        with _RunningServer() as server:
            status = self._post(server, self._tar([self._job(), (evil, b"x")]))
        self.assertEqual(status, 400)

    def test_a_symlink_member_is_refused(self):
        link = tarfile.TarInfo("inputs/link")
        link.type = tarfile.SYMTYPE
        link.linkname = "/etc/passwd"
        with _RunningServer() as server:
            status = self._post(server, self._tar([self._job(), (link, None)]))
        self.assertEqual(status, 400)

    def test_an_unsafe_output_name_is_refused(self):
        with _RunningServer() as server:
            status = self._post(
                server, self._tar([self._job(outputs=["../../etc/shadow"])])
            )
        self.assertEqual(status, 400)

    def test_an_oversized_body_is_refused(self):
        with _RunningServer(max_body_bytes=1024) as server:
            big = tarfile.TarInfo("inputs/big")
            big.size = 4096
            status = self._post(
                server, self._tar([self._job(), (big, b"x" * 4096)])
            )
        self.assertEqual(status, 413)

    def test_a_timeout_above_the_ceiling_is_refused(self):
        with _RunningServer() as server:
            status = self._post(
                server, self._tar([self._job(timeout=10**6)])
            )
        self.assertEqual(status, 400)

    def test_a_health_check_answers(self):
        import urllib.request

        with _RunningServer() as server, urllib.request.urlopen(
            server.url + "/healthz", timeout=5
        ) as response:
            self.assertEqual(response.status, 200)


class ProductionRequiresTheSandboxTests(SimpleTestCase):
    def test_production_without_a_sandbox_address_is_a_startup_error(self):
        from apps.api.checks import production_security_checks

        with override_settings(
            PRR_DEPLOYMENT_MODE="production",
            DEBUG=False,
            PRR_CONVERTER_SANDBOX_URL="",
        ):
            ids = {error.id for error in production_security_checks(None)}
        self.assertIn("api.E020", ids)

    def test_production_with_a_sandbox_address_passes_that_check(self):
        from apps.api.checks import production_security_checks

        with override_settings(
            PRR_DEPLOYMENT_MODE="production",
            DEBUG=False,
            PRR_CONVERTER_SANDBOX_URL="http://converter:8100",
        ):
            ids = {error.id for error in production_security_checks(None)}
        self.assertNotIn("api.E020", ids)


class ProductionRequiresTheRendererTests(SimpleTestCase):
    def test_production_needs_the_renderer_address_too(self):
        from apps.api.checks import production_security_checks

        for url, refused in (("", True), ("http://renderer:8100", False)):
            with self.subTest(url=url), override_settings(
                PRR_DEPLOYMENT_MODE="production",
                DEBUG=False,
                PRR_CONVERTER_SANDBOX_URL="http://converter:8100",
                PRR_RENDERER_SANDBOX_URL=url,
            ):
                ids = {error.id for error in production_security_checks(None)}
                self.assertEqual("api.E021" in ids, refused)


class CallersUseTheSandboxTests(TestCase):
    """Every converter of untrusted bytes goes through run_tool."""

    def test_no_converter_module_spawns_a_process_directly(self):
        root = Path(settings.BASE_DIR) / "apps" / "records"
        for name in ("derivatives.py", "media_review.py", "vault_ingest.py"):
            source = (root / name).read_text()
            with self.subTest(module=name):
                self.assertNotIn("subprocess.run(", source)
                self.assertNotIn("import ocrmypdf", source)

    def test_office_conversion_goes_through_the_sandbox(self):
        from apps.records import derivatives

        class _Item:
            original_filename = "memo.docx"
            content_type = "application/msword"

        with patch.object(
            derivatives.converter_sandbox,
            "run_tool",
            return_value=converter_sandbox.SandboxResult(
                returncode=0,
                stdout=b"",
                stderr=b"",
                outputs={"input.pdf": b"%PDF-1.7 converted"},
            ),
        ) as run:
            produced = derivatives._office_to_pdf(b"PK\x03\x04", _Item())
        self.assertEqual(produced, b"%PDF-1.7 converted")
        tool, args = run.call_args.args[:2]
        self.assertEqual(tool, "soffice")
        self.assertIn("--headless", args)
        self.assertEqual(run.call_args.kwargs["outputs"], ["input.pdf"])
        self.assertIn("input.docx", run.call_args.kwargs["inputs"])

    def test_ocr_goes_through_the_sandbox(self):
        from apps.records import vault_ingest

        with patch.object(
            vault_ingest.converter_sandbox,
            "run_tool",
            return_value=converter_sandbox.SandboxResult(
                returncode=0,
                stdout=b"",
                stderr=b"",
                outputs={"output.pdf": b"%PDF-1.7 ocr"},
            ),
        ) as run:
            produced = vault_ingest._ocr_pdf(b"%PDF-1.7 source")
        self.assertEqual(produced, b"%PDF-1.7 ocr")
        self.assertEqual(run.call_args.args[0], "ocrmypdf")
        self.assertIn("--skip-text", run.call_args.args[1])

    def test_a_failed_ocr_raises(self):
        from apps.records import vault_ingest

        with patch.object(
            vault_ingest.converter_sandbox,
            "run_tool",
            return_value=converter_sandbox.SandboxResult(
                returncode=2, stdout=b"", stderr=b"bad pdf", outputs={}
            ),
        ), self.assertRaises(vault_ingest.VaultOcrError):
            vault_ingest._ocr_pdf(b"not a pdf")
