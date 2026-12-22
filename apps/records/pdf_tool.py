# ABOUTME: Opens untrusted PDFs and images with MuPDF: counts, draws, reads, and
# ABOUTME: redacts pages. A separate process, in the renderer sandbox in production.
"""The only code that lets MuPDF parse a file somebody sent us.

MuPDF is a large C library that reads hostile input, so in production this
script runs in the ``renderer`` service, where no credential can be reached
(``converter_sandbox``). ``pdf_engine`` is the caller. Nothing here imports
Django or the application: the sandbox has no settings to load.

``pdf_tool.py REQUEST INPUT ANSWER OUTPUT``: ``REQUEST`` is a JSON object
naming the operation; ``ANSWER`` receives a JSON object, with ``error`` set
when the file was refused; ``OUTPUT`` receives the drawn or written file.
"""
from __future__ import annotations

import json
import math
import sys
import zlib
from pathlib import Path

import pymupdf as fitz


class Refused(Exception):
    """The file cannot be used, for a reason the caller has words for."""

    def __init__(self, code, detail=""):
        super().__init__(detail or code)
        self.code = code
        self.detail = detail


def _open(payload, max_pages):
    try:
        document = fitz.open(stream=payload, filetype="pdf")
        count = document.page_count
    except Exception as exc:
        raise Refused("not_a_pdf", str(exc)) from exc
    if count < 1:
        raise Refused("no_pages")
    if count > max_pages:
        raise Refused("too_many_pages")
    return document


def count(payload, request):
    with _open(payload, request["max_pages"]) as document:
        return {"page_count": document.page_count}, None


def draw(payload, request):
    """One page as a PNG, never larger than ``max_pixels`` on its long side
    unless the base resolution itself is."""
    with _open(payload, request["max_pages"]) as document:
        number = request["page_number"]
        if number < 1 or number > document.page_count:
            raise Refused("no_such_page")
        page = document[number - 1]
        longest_inches = max(page.rect.width, page.rect.height) / 72 or 1
        dpi = min(
            request["dpi"],
            max(request["base_dpi"], int(request["max_pixels"] / longest_inches)),
        )
        pixmap = page.get_pixmap(dpi=dpi, alpha=False)
        return {
            "page_count": document.page_count,
            "width": pixmap.width,
            "height": pixmap.height,
        }, pixmap.tobytes("png")


def page_words(page):
    """The page's words, placed where a reader sees them on the page."""
    bounds = page.rect
    words = []
    for word in page.get_text("words", sort=True):
        if len(word) < 8:
            continue
        shown = fitz.Rect(word[:4]) * page.rotation_matrix
        words.append([
            shown.x0, shown.y0, shown.x1, shown.y1,
            str(word[4]), int(word[5]), int(word[6]),
        ])
    return {
        "x0": bounds.x0,
        "y0": bounds.y0,
        "width": bounds.width,
        "height": bounds.height,
        "words": words,
    }


def words(payload, request):
    with _open(payload, request["max_pages"]) as document:
        return {"pages": [page_words(page) for page in document]}, None


def redaction_source_rectangle(page, box):
    """Convert preview-normalized display coordinates to PDF source space."""
    bounds = page.rect
    x0, y0, x1, y1 = box
    display_rectangle = fitz.Rect(
        bounds.x0 + x0 * bounds.width,
        bounds.y0 + y0 * bounds.height,
        bounds.x0 + x1 * bounds.width,
        bounds.y0 + y1 * bounds.height,
    )
    return display_rectangle * page.derotation_matrix


def redact(page, boxes):
    """Remove what lies under each box, painting it black.

    The page is turned upright meanwhile: on a page both rotated and cropped,
    MuPDF puts a redaction in the wrong place and leaves the text showing.
    """
    rectangles = [redaction_source_rectangle(page, box) for box in boxes]
    rotation = page.rotation
    page.set_rotation(0)
    for rectangle in rectangles:
        page.add_redact_annot(rectangle, fill=(0, 0, 0))
    page.apply_redactions()
    page.set_rotation(rotation)


#: Pixels in one burned-in page: about 750 MB drawn, which the renderer's
#: memory holds. A 36 x 48 inch drawing at 400 dpi is just past it.
MAX_BURN_IN_PIXELS = 250_000_000


def is_black(pixmap, box):
    """Whether ``box`` is solid black in the finished picture of its page.

    This is the proof of a redaction: it looks at what the requester will see,
    not at what was asked for. The box's edge blends into the page, so its
    outermost pixels are left out; a box only a few pixels thick is mostly
    edge, so there one dark pixel across the thickness is enough.
    """
    x0, y0, x1, y1 = box
    left, right = math.floor(x0 * pixmap.width), math.ceil(x1 * pixmap.width)
    top, bottom = math.floor(y0 * pixmap.height), math.ceil(y1 * pixmap.height)
    narrow, flat = right - left <= 4, bottom - top <= 4
    if not narrow:
        left, right = left + 2, right - 2
    if not flat:
        top, bottom = top + 2, bottom - 2
    samples, step = pixmap.samples_mv, pixmap.n

    def row_is_black(row):
        start = row * pixmap.stride
        pixels = samples[start + left * step : start + right * step]
        return min(pixels) <= 160 if narrow else max(pixels) <= (160 if flat else 8)

    return (any if flat else all)(row_is_black(row) for row in range(top, bottom))


def burn_in(payload, request):
    """Remove what lies under each box, then keep only a picture of each page.

    ``boxes_applied`` counts the boxes proved black in that picture.
    """
    by_page = {}
    for page_number, *box in request["boxes"]:
        x0, y0, x1, y1 = box
        if not (0 <= x0 < x1 <= 1 and 0 <= y0 < y1 <= 1):
            raise Refused("bad_box")
        by_page.setdefault(page_number - 1, []).append(box)
    applied = 0
    with _open(payload, request["max_pages"]) as document, fitz.open() as output:
        if any(index not in range(document.page_count) for index in by_page):
            # A box that lands on no page would be a redaction silently lost.
            raise Refused("no_such_page")
        for page_index, page in enumerate(document.pages()):
            boxes = by_page.get(page_index, ())
            if boxes:
                redact(page, boxes)
            scale = request["dpi"] / 72
            if page.rect.width * page.rect.height * scale**2 > MAX_BURN_IN_PIXELS:
                raise Refused("page_too_large")
            pixmap = page.get_pixmap(dpi=request["dpi"], alpha=False)
            applied += sum(is_black(pixmap, box) for box in boxes)
            output_page = output.new_page(
                width=page.rect.width, height=page.rect.height
            )
            xref = output_page.insert_image(output_page.rect, pixmap=pixmap)
            # Pack each picture now: MuPDF would otherwise hold every page
            # uncompressed (11 MB at 200 dpi) until the document is written.
            output.update_stream(
                xref, zlib.compress(output.xref_stream(xref) or b"", 3), compress=False
            )
            output.xref_set_key(xref, "Filter", "/FlateDecode")
            output.xref_set_key(xref, "DecodeParms", "null")
        return {
            "page_count": output.page_count,
            "boxes_applied": applied,
        }, output.tobytes(garbage=4, deflate=True)


def not_black(payload, request):
    """The pages of a redacted file on which some box is not solid black."""
    by_page = {}
    for page_number, *box in request["boxes"]:
        by_page.setdefault(page_number, []).append(box)
    with _open(payload, request["max_pages"]) as document:
        pages = []
        for number, boxes in sorted(by_page.items()):
            if number > document.page_count:
                pages.append(number)
                continue
            pixmap = document[number - 1].get_pixmap(dpi=request["dpi"], alpha=False)
            if not all(is_black(pixmap, box) for box in boxes):
                pages.append(number)
        return {"pages": pages}, None


def image_to_pdf(payload, request):
    """Wrap one image in a PDF at its natural size."""
    # A truncated image can open and only fail when its page is loaded.
    try:
        picture = fitz.open(stream=payload, filetype=request["filetype"])
        with picture:
            picture.load_page(0)
            return {}, picture.convert_to_pdf()
    except Exception as exc:
        raise Refused("not_an_image", str(exc)) from exc


OPERATIONS = {
    "count": count,
    "draw": draw,
    "words": words,
    "burn_in": burn_in,
    "not_black": not_black,
    "image_to_pdf": image_to_pdf,
}


def main(argv):
    request_path, input_path, answer_path, output_path = (Path(a) for a in argv)
    request = json.loads(request_path.read_text())
    produced = None
    try:
        answer, produced = OPERATIONS[request["operation"]](
            input_path.read_bytes(), request
        )
    except Refused as exc:
        answer = {"error": exc.code, "detail": exc.detail[:300]}
    except Exception as exc:  # noqa: BLE001 - any parser fault is this file's
        answer = {"error": "failed", "detail": str(exc)[:300]}
    if produced is not None:
        output_path.write_bytes(produced)
    answer_path.write_text(json.dumps(answer))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
