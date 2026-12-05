"""PowerPoint import and unopenable-file rejection.

Owner: Lavanya Bansal. Requirements: FR-02, FR-16. Use case: UC-01 alternate flow A3.
Library: python-pptx (MIT licence, CON-04).
"""

from pathlib import Path
from typing import List

from .ingest import ImportRejected, PageText


def extract_slides(path: Path) -> List[PageText]:
    """FR-02: one PageText per slide, slide numbers starting at 1. Text = every text frame
    on the slide (titles, bullets, text boxes), joined with newlines. Include speaker notes? Decide
    and say so in the docstring.
    FR-16: a file python-pptx cannot open (damaged, not really a .pptx) ->
    raise ImportRejected(path.name, "the file could not be opened").

    Safe default until Lavanya implements it: PowerPoint files are refused with a clear message.
    """
    raise ImportRejected(path.name, "PowerPoint import is not available yet")  # TODO(Lavanya): FR-02


def open_check_pdf(path: Path) -> None:
    """FR-16 for PDFs: raise ImportRejected(path.name, "the file could not be opened") if the PDF
    is damaged or password-protected (pypdf: reader.is_encrypted, or any pypdf error on open).
    Lokesh's extract_pdf_pages calls this first.

    Safe default until Lavanya implements it: no extra check (pypdf errors still surface)."""
    return None  # TODO(Lavanya): FR-16
