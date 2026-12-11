"""PowerPoint import and unopenable-file rejection.

Owner: Lavanya Bansal. Requirements: FR-02, FR-16. Use case: UC-01 step (6) and alternate flow A3.
Libraries: python-pptx (MIT licence) and pypdf (BSD-3), both allowed by CON-04.

Both functions read a file the student chose. That file is outside our trust boundary (P2 6.4, zone C),
so whatever is wrong with it becomes an ImportRejected naming the file, never a crash (FR-16).
"""

from pathlib import Path
from typing import Iterable, Iterator, List

from pptx import Presentation  # MIT (CON-04)
from pptx.shapes.group import GroupShape
from pypdf import PasswordType, PdfReader  # BSD-3 (CON-04)

from .ingest import CANNOT_OPEN, ImportRejected, PageText

# python-pptx returns a line break inside one paragraph (Shift+Enter in PowerPoint) as a vertical tab.
_LINE_BREAK = "\x0b"


def _shape_texts(shapes: Iterable) -> Iterator[str]:
    """Yield the text of every shape, in the slide's shape order: text frames (titles, bullets, text boxes),
    every cell of a table (row by row), and the shapes inside a group (groups can be nested)."""
    for shape in shapes:
        # isinstance, not shape.shape_type: shape_type raises NotImplementedError for a shape with no txBox flag and
        # no geometry (some other tools save text boxes like that), which would reject a readable deck (test D14).
        if isinstance(shape, GroupShape):
            yield from _shape_texts(shape.shapes)
        elif shape.has_text_frame:
            yield shape.text_frame.text
        elif shape.has_table:
            for row in shape.table.rows:
                for cell in row.cells:
                    yield cell.text_frame.text


def _slide_text(slide) -> str:
    """The slide's words, one text per line. Empty texts (for example a title placeholder the author never filled)
    are skipped, so they add no blank lines; a slide with no text gives ""."""
    texts = (t.replace(_LINE_BREAK, "\n").strip() for t in _shape_texts(slide.shapes))
    return "\n".join(t for t in texts if t)


def extract_slides(path: Path) -> List[PageText]:
    """FR-02: one PageText per slide, numbered from 1 as PowerPoint numbers them, so a citation's slide number
    opens the right slide (FR-08). An empty slide still gets an entry, with text "": the slide count stays true
    to the file (FR-02 acceptance: "listed ... with 40 slides"), and split_into_passages drops it.

    Text = every text frame on the slide (titles, bullets, text boxes), the cells of tables and the text inside
    grouped shapes, joined with newlines. Pictures and charts give no text (no OCR, P1 scope).

    Speaker notes are NOT included (decided by Lavanya, 9 Dec 2026). FR-08's acceptance test is "opening each
    cited page shows the quoted passage": notes are not on the slide face, so an answer built from notes would
    cite slide N for words the student cannot see on slide N. It also keeps a deck and its PDF export alike,
    since a PDF export of slides carries no notes. Revisit through change control if answers miss them.

    FR-16: a file python-pptx cannot open or read (damaged, cut short, password-protected, or not really a
    .pptx) -> ImportRejected(path.name, "the file could not be opened").
    """
    try:
        presentation = Presentation(str(path))
        return [PageText(page=n, text=_slide_text(slide))
                for n, slide in enumerate(presentation.slides, start=1)]
    except Exception as exc:  # python-pptx raises many types (PackageNotFoundError, KeyError, XML errors)
        raise ImportRejected(path.name, CANNOT_OPEN) from exc


def open_check_pdf(path: Path) -> None:
    """FR-16 for PDFs: raise ImportRejected(path.name, "the file could not be opened") if the PDF is damaged
    or needs a password to open. Lokesh's extract_pdf_pages calls this first.

    A PDF that is encrypted only to restrict printing or copying (an owner password, with an empty user
    password) opens in any viewer without a password, so it is NOT rejected: decrypt("") succeeds for it.
    Only NOT_DECRYPTED means the student would need a password (test I10 checks the owner-only case).

    Counting the pages makes pypdf read the page tree, so a file that is cut short or damaged inside fails
    here and is named to the student, instead of failing later during extraction.
    """
    try:
        reader = PdfReader(str(path))
        if reader.is_encrypted and reader.decrypt("") == PasswordType.NOT_DECRYPTED:
            raise ImportRejected(path.name, CANNOT_OPEN)
        len(reader.pages)
    except ImportRejected:
        raise
    except Exception as exc:  # pypdf raises many types for malformed files; all mean "cannot open"
        raise ImportRejected(path.name, CANNOT_OPEN) from exc
