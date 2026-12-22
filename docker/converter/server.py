# ABOUTME: The converter sandbox: runs allowlisted converters over files it is
# ABOUTME: sent, in a throwaway workspace, and returns only the named outputs.
"""Converter sandbox server (standard library only).

Runs in the ``converter`` and ``renderer`` services, which have no route out, no
metadata service, no secrets, and no capabilities. See
``apps/records/converter_sandbox.py`` for why it exists and for the client.

Protocol: ``POST /run`` with an uncompressed tar holding ``job.json``
(``tool``, ``args``, ``outputs``, ``timeout``) and ``inputs/<name>`` files.
The answer is a tar holding ``result.json``, ``stdout``, ``stderr``, and
``outputs/<name>`` for each named output the tool produced. ``GET /healthz``
answers 200.

Nothing in a job is trusted: the tool must be on the allowlist, every name is
one safe path segment, only regular files are accepted, the body and the
timeout are bounded, and one job runs at a time by default.

Limit: every job runs as the same uid in one container. Running jobs
concurrently would let a converter exploited by one file read another job's
workspace, so production keeps ``CONVERTER_MAX_JOBS`` at 1. Raising it
needs per-job uids or containers first.
"""
from __future__ import annotations

import io
import json
import os
import re
import shutil
import subprocess
import sys
import tarfile
import tempfile
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

SAFE_NAME = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,63}$")
WORKSPACE_TOKEN = "{workspace}"
JOB_PATH = "/usr/bin:/bin:/opt/venv/bin"
MAX_TIMEOUT_SECONDS = 3600
MAX_ARGS = 64
MAX_ARG_LENGTH = 4096
MAX_OUTPUT_FILES = 8

#: The only programs the sandbox will run, by the name a job uses. A list is a
#: program with its fixed leading arguments, which a job cannot change.
DEFAULT_TOOLS = {
    "soffice": "soffice",
    "ffmpeg": "ffmpeg",
    "ffprobe": "ffprobe",
    "ocrmypdf": "/opt/venv/bin/ocrmypdf",
    "pdf_tool": ["/opt/venv/bin/python", "-I", "/app/apps/records/pdf_tool.py"],
}


def offered_tools(names: str) -> dict:
    """The allowlist cut down to ``names`` (comma-separated); blank offers all."""
    wanted = [name.strip() for name in names.split(",") if name.strip()]
    return {name: DEFAULT_TOOLS[name] for name in wanted or DEFAULT_TOOLS}


class JobRefused(ValueError):
    def __init__(self, status, reason):
        super().__init__(reason)
        self.status = status


def _safe(name) -> bool:
    return isinstance(name, str) and bool(SAFE_NAME.match(name)) and ".." not in name


def _read_job(body: bytes, workspace: Path):
    job = None
    try:
        with tarfile.open(fileobj=io.BytesIO(body), mode="r:") as archive:
            for member in archive:
                if not member.isfile():
                    raise JobRefused(400, "only regular files are accepted")
                if member.name == "job.json":
                    handle = archive.extractfile(member)
                    job = json.loads(handle.read() if handle else b"")
                    continue
                prefix, _, name = member.name.partition("/")
                if prefix != "inputs" or not _safe(name):
                    raise JobRefused(400, "unsafe input name")
                handle = archive.extractfile(member)
                if handle is None:
                    raise JobRefused(400, "unreadable input")
                target = workspace / name
                with open(target, "xb") as out:
                    shutil.copyfileobj(handle, out)
    except (tarfile.TarError, json.JSONDecodeError, FileExistsError) as exc:
        raise JobRefused(400, "malformed job") from exc
    if not isinstance(job, dict):
        raise JobRefused(400, "missing job")
    return job


def _validate(job, tools):
    tool = job.get("tool")
    args = job.get("args")
    outputs = job.get("outputs")
    timeout = job.get("timeout")
    if tool not in tools:
        raise JobRefused(400, "tool not offered")
    if (
        not isinstance(args, list)
        or len(args) > MAX_ARGS
        or not all(isinstance(a, str) and len(a) <= MAX_ARG_LENGTH for a in args)
    ):
        raise JobRefused(400, "bad arguments")
    if (
        not isinstance(outputs, list)
        or len(outputs) > MAX_OUTPUT_FILES
        or not all(_safe(o) for o in outputs)
    ):
        raise JobRefused(400, "bad outputs")
    if (
        not isinstance(timeout, int)
        or isinstance(timeout, bool)
        or not 1 <= timeout <= MAX_TIMEOUT_SECONDS
    ):
        raise JobRefused(400, "bad timeout")
    return tool, args, outputs, timeout


def run_job(body: bytes, tools, work_root=None) -> bytes:
    with tempfile.TemporaryDirectory(dir=work_root) as workspace:
        root = Path(workspace)
        (root / "home").mkdir()
        (root / "tmp").mkdir()
        tool, args, outputs, timeout = _validate(_read_job(body, root), tools)
        result = {"returncode": -1, "timed_out": False, "missing_tool": False}
        stdout = stderr = b""
        command = tools[tool]
        binary, *leading = [command] if isinstance(command, str) else command
        resolved = binary if "/" in binary else shutil.which(binary, path=JOB_PATH)
        if not resolved or not Path(resolved).is_file():
            result["missing_tool"] = True
        else:
            try:
                completed = subprocess.run(
                    [
                        resolved,
                        *leading,
                        *[a.replace(WORKSPACE_TOKEN, workspace) for a in args],
                    ],
                    capture_output=True,
                    timeout=timeout,
                    env={
                        "PATH": JOB_PATH,
                        "HOME": str(root / "home"),
                        "TMPDIR": str(root / "tmp"),
                    },
                    cwd=workspace,
                    check=False,
                )
                result["returncode"] = completed.returncode
                stdout, stderr = completed.stdout, completed.stderr
            except subprocess.TimeoutExpired as exc:
                result["timed_out"] = True
                stdout, stderr = exc.stdout or b"", exc.stderr or b""
        answer = io.BytesIO()
        with tarfile.open(fileobj=answer, mode="w") as archive:
            for name, payload in (
                ("result.json", json.dumps(result).encode()),
                ("stdout", stdout[-65536:]),
                ("stderr", stderr[-65536:]),
            ):
                info = tarfile.TarInfo(name)
                info.size = len(payload)
                archive.addfile(info, io.BytesIO(payload))
            for name in outputs:
                path = root / name
                if path.is_file() and not path.is_symlink():
                    archive.add(str(path), arcname=f"outputs/{name}", recursive=False)
        return answer.getvalue()


def make_server(
    host,
    port,
    *,
    tools=None,
    max_body_bytes,
    max_concurrent_jobs,
    work_root=None,
):
    allowed = dict(DEFAULT_TOOLS if tools is None else tools)
    slots = threading.BoundedSemaphore(max_concurrent_jobs)

    class Handler(BaseHTTPRequestHandler):
        protocol_version = "HTTP/1.1"
        server_version = "prr-converter"
        sys_version = ""

        def log_message(self, format, *args):
            sys.stderr.write("converter: " + (format % args) + "\n")

        def _send(self, status, body=b"", content_type="text/plain"):
            self.send_response(status)
            self.send_header("Content-Type", content_type)
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Connection", "close")
            self.end_headers()
            if body:
                self.wfile.write(body)

        def do_GET(self):
            if self.path == "/healthz":
                self._send(200, b"ok")
            else:
                self._send(404)

        def do_POST(self):
            if self.path != "/run":
                self._send(404)
                return
            try:
                length = int(self.headers.get("Content-Length", ""))
            except ValueError:
                self._send(411)
                return
            if length < 0 or length > max_body_bytes:
                self.close_connection = True
                self._send(413)
                return
            body = self.rfile.read(length)
            if not slots.acquire(timeout=MAX_TIMEOUT_SECONDS):
                self._send(503)
                return
            try:
                answer = run_job(body, allowed, work_root)
            except JobRefused as exc:
                self._send(exc.status, str(exc).encode())
                return
            except Exception:  # noqa: BLE001 - one bad job, not the server
                self._send(500)
                return
            finally:
                slots.release()
            self._send(200, answer, "application/x-tar")

    server = ThreadingHTTPServer((host, port), Handler)
    server.daemon_threads = True
    return server


def main():
    server = make_server(
        os.environ.get("CONVERTER_BIND", "0.0.0.0"),
        int(os.environ.get("CONVERTER_PORT", "8100")),
        tools=offered_tools(os.environ.get("CONVERTER_TOOLS", "")),
        max_body_bytes=int(
            os.environ.get("CONVERTER_MAX_BODY_BYTES", str(2 * 1024**3))
        ),
        max_concurrent_jobs=int(os.environ.get("CONVERTER_MAX_JOBS", "1")),
        work_root=os.environ.get("CONVERTER_WORK_ROOT") or None,
    )
    server.serve_forever()


if __name__ == "__main__":
    main()
