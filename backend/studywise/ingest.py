"""MaterialIngestor: turns a chosen PDF or PowerPoint file into pages and passages (UC-01).

Owner: Lokesh Reddy Penugonda (orchestration, PDF via pypdf, FR-01, FR-03).
Delegated: PowerPoint (FR-02) and unopenable files (FR-16) - Lavanya Bansal, in pptx_reader.py.
Delegated: ligature cleanup (R9) and replace-on-reimport (FR-18) - Shivansh Batra, in text_cleanup.py.

Deviation from P2 (record in P3 section 3.3): text is extracted with pypdf (BSD licence),
not PyMuPDF as in spike S-01, because PyMuPDF is AGPL-3.0 and CON-04 requires a licence
that permits publishing our source freely.
"""

from dataclasses import dataclass
from pathlib import Path
from typing import List, Optional

from .domain import Material


class ImportRejected(Exception):
    """The file was not imported. message names the file (FR-03, FR-16)."""

    def __init__(self, file_name: str, reason: str):
        self.file_name = file_name
        self.reason = reason
        super().__init__(f"{file_name}: {reason}")


@dataclass
class PageText:
    page: int  # 1-based page or slide number
    text: str


@dataclass
class ImportResult:
    material: Optional[Material]
    replaced: bool = False  # FR-18


def extract_pdf_pages(path: Path) -> List[PageText]:
    """Owner: Lokesh. One PageText per PDF page, using pypdf.PdfReader."""
    raise NotImplementedError("Owner: Lokesh - FR-01")


def split_into_passages(pages: List[PageText]) -> List[PageText]:
    """Owner: Lokesh. P3 keeps S-01's choice: one passage per page (ADR-03 evidence).
    Drop pages with no text after stripping whitespace."""
    raise NotImplementedError("Owner: Lokesh")


class MaterialIngestor:
    def __init__(self, library, passage_index):
        self.library = library
        self.index = passage_index

    def ingest(self, course_id: int, path: Path, replace_existing: bool = False) -> ImportResult:
        """UC-01 step (5)-(6). Steps:
        1. Pick the reader by extension: .pdf -> extract_pdf_pages, .pptx -> pptx_reader.extract_slides.
           Any other extension -> ImportRejected(name, "only PDF and PowerPoint files can be imported").
        2. Clean each page's text with text_cleanup.normalize_ligatures (R9).
        3. No page has text -> ImportRejected(name, "no text could be found") (FR-03).
        4. Same name already in the course -> FR-18 (Shivansh): replace only if replace_existing.
        5. library.add_material -> index.add_passages -> library.mark_ready.
        """
        raise NotImplementedError("Owner: Lokesh - UC-01")
