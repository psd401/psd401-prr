"""Verified, raster-only staff previews for candidate record PDFs."""

from dataclasses import dataclass

import pymupdf as fitz
from django.core.exceptions import ValidationError

from apps.audit.models import audit
from apps.configuration import runtime

from .models import RecordItem
from .storage import load_verified_object


@dataclass(frozen=True)
class PdfPreviewPage:
    content: bytes
    page_number: int
    page_count: int
    width: int
    height: int


#: The only media type the preview renderer, and therefore the redaction
#: burn-in that shares it, can open today. Anything else can be stored and
#: given a review verdict but cannot be shown to a reviewer or redacted, so
#: callers need to be able to ask *before* a reviewer clicks into a dead end.
PREVIEWABLE_CONTENT_TYPES = frozenset({"application/pdf"})


def normalized_content_type(item) -> str:
    return item.content_type.lower().split(";", 1)[0].strip()


def has_ready_derivative(item) -> bool:
    return bool(
        item.derivative_storage_key
        and item.derivative_state == item.DerivativeState.READY
    )


def is_previewable(item) -> bool:
    """Can a reviewer actually open this record, and redact inside it?

    Kept next to the renderer rather than in the API layer so the list badge
    and the renderer can never disagree about what is reviewable. A record
    that is not a PDF becomes reviewable the moment its rendition is ready.
    """
    if has_ready_derivative(item):
        return True
    return (
        normalized_content_type(item) in PREVIEWABLE_CONTENT_TYPES
        and item.content_length <= runtime.get("PRR_RECORD_PREVIEW_MAX_BYTES")
    )


def _previewed_object(item):
    """Which stored object the reviewer actually reads.

    The rendition when one exists, the original when the record is already a
    PDF. Returned together with its own digest and length so the integrity
    check verifies the bytes being opened rather than a different object's.
    """
    if has_ready_derivative(item):
        return (
            item.derivative_storage_key,
            item.derivative_content_length or 0,
            item.derivative_sha256,
        )
    return item.storage_key, item.content_length, item.sha256


def _open_verified_pdf(item, *, _client=None):
    storage_key, content_length, sha256 = _previewed_object(item)
    maximum = runtime.get("PRR_RECORD_PREVIEW_MAX_BYTES")
    if content_length > maximum:
        raise ValidationError("This record exceeds the configured preview limit.")
    if (
        not has_ready_derivative(item)
        and normalized_content_type(item) not in PREVIEWABLE_CONTENT_TYPES
    ):
        raise ValidationError(
            "This record has no reviewable rendition yet, so it cannot be "
            "previewed or redacted."
        )
    source = load_verified_object(
        storage_key,
        expected_size=content_length,
        expected_sha256=sha256,
        _client=_client,
    )
    try:
        payload = source.read()
    finally:
        source.close()
    try:
        document = fitz.open(stream=payload, filetype="pdf")
    except (fitz.FileDataError, RuntimeError) as exc:
        raise ValidationError("The retained record is not a valid PDF.") from exc
    if document.page_count < 1:
        document.close()
        raise ValidationError("The retained PDF contains no pages.")
    if document.page_count > runtime.get("PRR_RECORD_PREVIEW_MAX_PAGES"):
        document.close()
        raise ValidationError("The retained PDF exceeds the configured page limit.")
    return document


def preview_pdf_metadata(record_item_id, *, actor=None, _client=None):
    item = RecordItem.objects.select_related("request").get(pk=record_item_id)
    document = _open_verified_pdf(item, _client=_client)
    try:
        result = {"page_count": document.page_count}
    finally:
        document.close()
    if actor is not None:
        audit(
            "record.preview.opened",
            target=str(item.pk),
            actor=actor,
            request_number=item.request.number,
        )
    return result


#: The sharpest a zoomed page is drawn. At 400% a letter page is about
#: 3,400 pixels wide: enough to read small print, small enough to send.
PREVIEW_MAX_DPI = 400
PREVIEW_MAX_PIXELS = 6000


def preview_dpi(zoom) -> int:
    """Resolution for a page shown at ``zoom`` percent.

    Zooming in on a page drawn at the base resolution only stretches its
    pixels, so a reviewer zooming to read small print got a blur. The page is
    drawn finer as the zoom rises, never coarser than the district's setting.
    """
    base = int(runtime.get("PRR_RECORD_PREVIEW_DPI"))
    try:
        percent = int(str(zoom))
    except (TypeError, ValueError):
        percent = 100
    percent = min(max(percent, 100), 400)
    return min(max(base, base * percent // 100), max(base, PREVIEW_MAX_DPI))


def render_pdf_preview_page(
    record_item_id,
    *,
    page_number,
    actor=None,
    _client=None,
    zoom=100,
):
    item = RecordItem.objects.select_related("request").get(pk=record_item_id)
    document = _open_verified_pdf(item, _client=_client)
    try:
        if isinstance(page_number, bool):
            raise ValidationError("A valid PDF page number is required.")
        try:
            page_number = int(page_number)
        except (TypeError, ValueError) as exc:
            raise ValidationError("A valid PDF page number is required.") from exc
        if page_number < 1 or page_number > document.page_count:
            raise ValidationError("The requested PDF page does not exist.")
        page = document[page_number - 1]
        dpi = preview_dpi(zoom)
        longest_inches = max(page.rect.width, page.rect.height) / 72 or 1
        # A poster-sized page must not become a 100-megapixel image.
        base = int(runtime.get("PRR_RECORD_PREVIEW_DPI"))
        dpi = min(dpi, max(base, int(PREVIEW_MAX_PIXELS / longest_inches)))
        pixmap = page.get_pixmap(dpi=dpi, alpha=False)
        result = PdfPreviewPage(
            content=pixmap.tobytes("png"),
            page_number=page_number,
            page_count=document.page_count,
            width=pixmap.width,
            height=pixmap.height,
        )
    finally:
        document.close()
    if actor is not None:
        audit(
            "record.preview.page_rendered",
            target=str(item.pk),
            actor=actor,
            request_number=item.request.number,
            page_number=page_number,
        )
    return result
