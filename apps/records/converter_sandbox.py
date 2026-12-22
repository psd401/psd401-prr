# ABOUTME: Runs the tools that parse untrusted files (LibreOffice, ffmpeg, OCRmyPDF,
# ABOUTME: MuPDF) in a sandbox with no credentials, or locally in development.
"""One door for every external converter of untrusted bytes.

LibreOffice, ffmpeg, Ghostscript, Tesseract, and MuPDF read files that arrive from
the public form, inbound mail, and Vault exports. Each has a long history of
memory-safety bugs. In the application containers a bug in one of them would
reach the instance role (every record in S3, the signing keys in Secrets
Manager) and the keyless Google identities for Gmail and Vault.

So production runs them in the ``converter`` service
(``docker-compose.deploy.yml``): a container on an internal-only network with
no route to the internet or the instance metadata service, no secrets mount,
no credentials in its environment, a read-only root filesystem, and no
capabilities. The application sends the job's input files and gets the named
output files back; nothing else crosses.

``PRR_CONVERTER_SANDBOX_URL`` names the sandbox. Blank runs the tool here,
which is what development and the test suite do; production refuses to start
without it (``api.E020``).

MuPDF (``pdf_tool``) runs in a second sandbox built the same way, the
``renderer`` service at ``PRR_RENDERER_SANDBOX_URL`` (``api.E021``). Each
sandbox runs one job at a time, and a reviewer turning a page must not wait
behind a long video.

Both modes share one contract:

* ``{workspace}`` in an argument is the job's private directory;
* the tool sees only ``PATH``, ``HOME``, and ``TMPDIR`` -- never the
  application's environment;
* a timeout raises ``subprocess.TimeoutExpired`` and an absent tool raises
  ``FileNotFoundError``, exactly as ``subprocess.run`` does, so callers keep
  their existing error handling.
"""
from __future__ import annotations

import io
import json
import re
import shutil
import subprocess
import sys
import tarfile
import tempfile
from dataclasses import dataclass, field
from pathlib import Path

from django.conf import settings

#: Input and output file names: one path segment, no traversal.
SAFE_NAME = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,63}$")
WORKSPACE_TOKEN = "{workspace}"
#: Seconds the HTTP exchange may run past the tool's own timeout, for the
#: transfer of inputs and outputs.
TRANSFER_GRACE_SECONDS = 60
#: The tool's search path: this interpreter's own scripts (OCRmyPDF), then
#: the system.
LOCAL_PATH = f"{Path(sys.executable).parent}:/usr/bin:/bin"


class SandboxError(RuntimeError):
    """The sandbox could not run the job."""


class SandboxUnavailable(SandboxError):
    """The sandbox did not answer. Retry later; nothing ran here instead."""


class SandboxRefused(SandboxError):
    """The job itself was refused (an unknown tool or an unsafe name)."""


@dataclass(frozen=True)
class SandboxResult:
    returncode: int
    stdout: bytes
    stderr: bytes
    outputs: dict[str, bytes] = field(default_factory=dict)


def _check_names(names) -> None:
    for name in names:
        if not isinstance(name, str) or not SAFE_NAME.match(name) or ".." in name:
            raise SandboxRefused(f"Unsafe sandbox file name: {name!r}")


#: Tools with their own sandbox; every other tool runs in the converter's.
SANDBOX_SETTINGS = {"pdf_tool": "PRR_RENDERER_SANDBOX_URL"}
#: Our own scripts, as run without a sandbox. ``-I`` keeps the script's folder
#: and the environment off the import path.
LOCAL_COMMANDS = {
    "pdf_tool": [sys.executable, "-I", str(Path(__file__).with_name("pdf_tool.py"))],
}


def _sandbox_url(tool) -> str:
    name = SANDBOX_SETTINGS.get(tool, "PRR_CONVERTER_SANDBOX_URL")
    return str(getattr(settings, name, "") or "").rstrip("/")


def run_tool(
    tool: str,
    args: list[str],
    *,
    inputs: dict[str, bytes],
    outputs: list[str],
    timeout: int,
    local_binary: str | None = None,
) -> SandboxResult:
    """Run ``tool`` over ``inputs`` and return the ``outputs`` it produced.

    ``local_binary`` is the executable used when no sandbox is configured; it
    defaults to ``tool`` found on the local ``PATH``. In sandbox mode the
    sandbox maps ``tool`` to its own allowlisted executable and ignores it.
    """
    _check_names(inputs)
    _check_names(outputs)
    url = _sandbox_url(tool)
    if url:
        return _run_remote(url, tool, args, inputs, outputs, timeout)
    command = LOCAL_COMMANDS.get(tool) or [local_binary or tool]
    return _run_local(command, args, inputs, outputs, timeout)


def _run_local(command, args, inputs, outputs, timeout) -> SandboxResult:
    binary, *leading = command
    resolved = binary if "/" in binary else shutil.which(binary, path=LOCAL_PATH)
    if not resolved or not Path(resolved).is_file():
        raise FileNotFoundError(binary)
    with tempfile.TemporaryDirectory() as workspace:
        root = Path(workspace)
        (root / "home").mkdir()
        (root / "tmp").mkdir()
        for name, payload in inputs.items():
            (root / name).write_bytes(payload)
        completed = subprocess.run(
            [resolved, *leading, *[a.replace(WORKSPACE_TOKEN, workspace) for a in args]],
            capture_output=True,
            timeout=timeout,
            env={
                "PATH": LOCAL_PATH,
                "HOME": str(root / "home"),
                "TMPDIR": str(root / "tmp"),
            },
            cwd=workspace,
            check=False,
        )
        produced = {
            name: (root / name).read_bytes()
            for name in outputs
            if (root / name).is_file()
        }
    return SandboxResult(
        returncode=completed.returncode,
        stdout=completed.stdout or b"",
        stderr=completed.stderr or b"",
        outputs=produced,
    )


def _add(archive, name, payload: bytes) -> None:
    info = tarfile.TarInfo(name)
    info.size = len(payload)
    info.mode = 0o600
    archive.addfile(info, io.BytesIO(payload))


def _run_remote(url, tool, args, inputs, outputs, timeout) -> SandboxResult:
    import httpx

    body = io.BytesIO()
    with tarfile.open(fileobj=body, mode="w") as archive:
        _add(
            archive,
            "job.json",
            json.dumps(
                {
                    "tool": tool,
                    "args": list(args),
                    "outputs": list(outputs),
                    "timeout": int(timeout),
                }
            ).encode(),
        )
        for name, payload in inputs.items():
            _add(archive, f"inputs/{name}", payload)
    try:
        with httpx.Client(
            timeout=int(timeout) + TRANSFER_GRACE_SECONDS,
            trust_env=False,
            follow_redirects=False,
        ) as client:
            response = client.post(
                f"{url}/run",
                content=body.getvalue(),
                headers={"Content-Type": "application/x-tar"},
            )
    except httpx.HTTPError as exc:
        raise SandboxUnavailable(
            "The converter sandbox could not be reached."
        ) from exc
    if response.status_code in {400, 404, 413}:
        raise SandboxRefused(
            f"The converter sandbox refused the job ({response.status_code})."
        )
    if response.status_code != 200:
        raise SandboxUnavailable(
            f"The converter sandbox failed ({response.status_code})."
        )
    return _parse_result(response.content, outputs, tool, timeout)


def _parse_result(content, outputs, tool, timeout) -> SandboxResult:
    wanted = set(outputs)
    result = None
    stdout = stderr = b""
    produced: dict[str, bytes] = {}
    try:
        with tarfile.open(fileobj=io.BytesIO(content), mode="r:") as archive:
            for member in archive:
                if not member.isfile():
                    continue
                extracted = archive.extractfile(member)
                data = extracted.read() if extracted else b""
                if member.name == "result.json":
                    result = json.loads(data)
                elif member.name == "stdout":
                    stdout = data
                elif member.name == "stderr":
                    stderr = data
                elif member.name.startswith("outputs/"):
                    name = member.name.removeprefix("outputs/")
                    if name in wanted:
                        produced[name] = data
    except (tarfile.TarError, ValueError) as exc:
        raise SandboxUnavailable("The converter sandbox answered nonsense.") from exc
    if not isinstance(result, dict):
        raise SandboxUnavailable("The converter sandbox sent no result.")
    if result.get("missing_tool"):
        raise FileNotFoundError(tool)
    if result.get("timed_out"):
        raise subprocess.TimeoutExpired(tool, timeout, output=stdout, stderr=stderr)
    return SandboxResult(
        returncode=int(result.get("returncode", -1)),
        stdout=stdout,
        stderr=stderr,
        outputs=produced,
    )
