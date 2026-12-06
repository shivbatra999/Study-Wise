"""Builds small test PDFs from scratch, so no test depends on lecture slides (instructor material, SH2)
or on an extra library. Each page is either text (Helvetica, one line per list item), an image with no
text (like a scanned page), or empty.

Used by the tests directly and by tests/fixtures/make_fixtures.py, which writes the committed fixtures.
"""

from pathlib import Path
from typing import List, Optional, Sequence, Union

IMAGE = object()  # marker: a page that holds only a picture, no text layer (FR-03's "image-only scan")

Page = Union[str, Sequence[str], None, object]


def _escape(line: str) -> str:
    return line.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")


def _content(page: Page) -> bytes:
    if page is IMAGE:
        return b"q 400 0 0 300 100 400 cm /Im1 Do Q"
    if not page:
        return b""
    lines: List[str] = [page] if isinstance(page, str) else list(page)
    body = " T* ".join(f"({_escape(line)}) Tj" for line in lines)
    return f"BT /F1 12 Tf 14 TL 72 720 Td {body} ET".encode("latin-1")


def build_pdf(pages: Sequence[Page]) -> bytes:
    """Return the bytes of a valid PDF with one page per entry of `pages`."""
    objects: List[Optional[bytes]] = []

    def add(body: bytes) -> int:
        objects.append(body)
        return len(objects)

    catalog = add(b"")  # filled in below, once the page tree exists
    tree = add(b"")
    font = add(b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>")
    pixels = bytes([0, 255, 255, 0])  # a 2x2 grey checkerboard
    image = add(b"<< /Type /XObject /Subtype /Image /Width 2 /Height 2 /ColorSpace /DeviceGray "
                b"/BitsPerComponent 8 /Length 4 >>\nstream\n" + pixels + b"\nendstream")
    kids = []
    for page in pages:
        data = _content(page)
        content = add(b"<< /Length %d >>\nstream\n" % len(data) + data + b"\nendstream")
        kids.append(add(b"<< /Type /Page /Parent %d 0 R /MediaBox [0 0 612 792] /Contents %d 0 R "
                        b"/Resources << /Font << /F1 %d 0 R >> /XObject << /Im1 %d 0 R >> >> >>"
                        % (tree, content, font, image)))
    objects[catalog - 1] = b"<< /Type /Catalog /Pages %d 0 R >>" % tree
    objects[tree - 1] = (b"<< /Type /Pages /Kids [" + b" ".join(b"%d 0 R" % k for k in kids)
                         + b"] /Count %d >>" % len(kids))

    out = bytearray(b"%PDF-1.4\n")
    offsets = []
    for number, body in enumerate(objects, start=1):
        offsets.append(len(out))
        out += b"%d 0 obj\n" % number + body + b"\nendobj\n"
    xref = len(out)
    out += b"xref\n0 %d\n0000000000 65535 f \n" % (len(objects) + 1)
    out += b"".join(b"%010d 00000 n \n" % o for o in offsets)
    out += b"trailer\n<< /Size %d /Root %d 0 R >>\nstartxref\n%d\n%%%%EOF\n" % (len(objects) + 1, catalog, xref)
    return bytes(out)


def write_pdf(path: Path, pages: Sequence[Page]) -> Path:
    path.write_bytes(build_pdf(pages))
    return path
