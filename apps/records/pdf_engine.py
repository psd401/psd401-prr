# ABOUTME: Asks the renderer sandbox to open an untrusted PDF or image, and checks
# ABOUTME: its answer. No application process parses such a file itself.
"""The application's side of ``pdf_tool``.

Records arrive from the public form, inbound mail, and Vault exports. MuPDF
parses them in a process of its own: in production, in the ``renderer``
service, which holds no credential and has no route out
(``converter_sandbox``). It is a second sandbox beside ``converter`` so a
reviewer turning a page never waits behind an hour of video.

Building a PDF from text we wrote (``vault_ingest._render_text_pdf``,
``exemption_logs``) parses nothing hostile and stays in the application.
"""
from __future__ import annotations

import json
import subprocess
from dataclasses import dataclass
from typing import Any

from django.core.exceptions import ValidationError

from apps.configuration import runtime

from . import converter_sandbox

PAGE_TIMEOUT_SECONDS = 60
#: Worker jobs: well inside the ten minutes a release waits for the worker to
#: finish (deploy/release.sh).
WORKER_TIMEOUT_SECONDS = 300
#: Burn-in of the longest record, about a tenth of a second a page.
BURN_IN_TIMEOUT_SECONDS = 1800

_REFUSALS = {
    "not_a_pdf": "The retained record is not a valid PDF.",
    "no_pages": "The retained PDF contains no pages.",
    "too_many_pages": "The retained PDF exceeds the configured page limit.",
    "no_such_page": "The requested PDF page does not exist.",
    "bad_box": "A redaction box is empty or lies outside its page.",
    "page_too_large": (
        "A page is too large to redact at the configured redaction resolution."
    ),
}


class PdfEngineUnavailable(ValidationError):
    """The sandbox did not answer. Says nothing about the file; try again."""


class UnreadableImage(ValidationError):
    """The image itself could not be opened or drawn."""


@dataclass(frozen=True)
class DrawnPage:
    content: bytes
    page_count: int
    width: int
    height: int


def _run(operation, payload, *, timeout, output=False, **request) -> tuple[dict[str, Any], bytes]:
    try:
        completed = converter_sandbox.run_tool(
            "pdf_tool",
            [
                "{workspace}/request.json",
                "{workspace}/input.bin",
                "{workspace}/answer.json",
                "{workspace}/output.bin",
            ],
            inputs={
                "request.json": json.dumps(
                    {"operation": operation, **request}
                ).encode(),
                "input.bin": payload,
            },
            outputs=["answer.json", "output.bin"] if output else ["answer.json"],
            timeout=timeout,
        )
    except (converter_sandbox.SandboxError, FileNotFoundError) as exc:
        raise PdfEngineUnavailable(
            "Records cannot be opened right now. Try again in a few minutes."
        ) from exc
    except subprocess.TimeoutExpired as exc:
        raise ValidationError("This record took too long to open.") from exc
    try:
        answer = json.loads(completed.outputs["answer.json"])
        if completed.returncode != 0 or not isinstance(answer, dict):
            raise ValueError("no usable answer")
    except (KeyError, ValueError) as exc:
        # The parser crashed on this file.
        raise ValidationError("The retained record could not be opened.") from exc
    return answer, completed.outputs.get("output.bin", b"")


def _refuse(answer) -> None:
    if "error" in answer:
        raise ValidationError(
            _REFUSALS.get(answer["error"], "The retained record could not be opened.")
        )


def _whole(answer, name) -> int:
    value = answer.get(name)
    if isinstance(value, bool) or not isinstance(value, int) or value < 1:
        raise ValidationError("The retained record could not be opened.")
    return value


def _file(content, magic) -> bytes:
    if not content.startswith(magic):
        raise ValidationError("The retained record could not be drawn.")
    return content


def _max_pages() -> int:
    return int(runtime.get("PRR_RECORD_PREVIEW_MAX_PAGES"))


def page_count(payload: bytes) -> int:
    answer, _ = _run(
        "count", payload, timeout=PAGE_TIMEOUT_SECONDS, max_pages=_max_pages()
    )
    _refuse(answer)
    return _whole(answer, "page_count")


def draw_page(payload: bytes, *, page_number, dpi, base_dpi, max_pixels) -> DrawnPage:
    answer, content = _run(
        "draw",
        payload,
        timeout=PAGE_TIMEOUT_SECONDS,
        output=True,
        max_pages=_max_pages(),
        page_number=page_number,
        dpi=dpi,
        base_dpi=base_dpi,
        max_pixels=max_pixels,
    )
    _refuse(answer)
    return DrawnPage(
        content=_file(content, b"\x89PNG\r\n\x1a\n"),
        page_count=_whole(answer, "page_count"),
        width=_whole(answer, "width"),
        height=_whole(answer, "height"),
    )


def words_by_page(payload: bytes) -> list[dict[str, Any]]:
    """Each page's bounds and words, in the coordinates a reader sees."""
    answer, _ = _run(
        "words", payload, timeout=WORKER_TIMEOUT_SECONDS, max_pages=_max_pages()
    )
    _refuse(answer)
    pages = answer.get("pages")
    if not isinstance(pages, list) or not pages:
        raise ValidationError("The retained record could not be opened.")
    return pages


def burn_in(payload: bytes, boxes, *, dpi) -> bytes:
    """A picture-only copy of the PDF with every box removed and blacked out.

    ``boxes`` are ``(page_number, x0, y0, x1, y1)`` in preview-normalized
    coordinates. The copy is refused unless the sandbox reports every box
    applied: a lost redaction must never look like a finished one.
    """
    boxes = [list(box) for box in boxes]
    answer, content = _run(
        "burn_in",
        payload,
        timeout=BURN_IN_TIMEOUT_SECONDS,
        output=True,
        max_pages=_max_pages(),
        boxes=boxes,
        dpi=dpi,
    )
    _refuse(answer)
    if answer.get("boxes_applied") != len(boxes):
        raise ValidationError("Not every redaction could be applied.")
    return _file(content, b"%PDF-")


def pages_not_black(payload: bytes, boxes, *, dpi) -> list[int]:
    """The pages of a redacted file on which some box is not solid black."""
    answer, _ = _run(
        "not_black",
        payload,
        timeout=BURN_IN_TIMEOUT_SECONDS,
        max_pages=_max_pages(),
        boxes=[list(box) for box in boxes],
        dpi=dpi,
    )
    _refuse(answer)
    pages = answer.get("pages")
    if not isinstance(pages, list):
        raise ValidationError("The redacted record could not be checked.")
    return [int(page) for page in pages]


def image_to_pdf(payload: bytes, *, filetype) -> bytes:
    answer, content = _run(
        "image_to_pdf",
        payload,
        timeout=WORKER_TIMEOUT_SECONDS,
        output=True,
        filetype=filetype,
    )
    if "error" in answer:
        verb = "opened" if answer["error"] == "not_an_image" else "rendered to PDF"
        raise UnreadableImage(
            f"The image could not be {verb}: {answer.get('detail', '')}"
        )
    return _file(content, b"%PDF-")
