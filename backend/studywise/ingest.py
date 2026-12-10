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

from pypdf import PasswordType, PdfReader  # BSD-3 (CON-04)

from .domain import Material, MaterialType


class ImportRejected(Exception):
    """The file was not imported. message names the file (FR-03, FR-16)."""

    def __init__(self, file_name: str, reason: str):
        self.file_name = file_name
        self.reason = reason
        super().__init__(f"{file_name}: {reason}")


class AlreadyInCourse(ImportRejected):
    """UC-01 A4 / FR-18: a material with this name is already in the course and was not replaced.
    can_replace tells the UI whether asking the student and sending replace_existing=True can help."""

    def __init__(self, file_name: str, can_replace: bool):
        super().__init__(file_name, ALREADY_IN_COURSE)
        self.can_replace = can_replace


@dataclass
class PageText:
    page: int  # 1-based page or slide number
    text: str


@dataclass
class ImportResult:
    material: Optional[Material]
    replaced: bool = False  # FR-18


CANNOT_OPEN = "the file could not be opened"
NOT_SUPPORTED = "only PDF and PowerPoint files can be imported"
NO_TEXT = "no text could be found"
ALREADY_IN_COURSE = "a file with this name is already in this course"


def extract_pdf_pages(path: Path) -> List[PageText]:
    """Owner: Lokesh. One PageText per PDF page, using pypdf.PdfReader. FR-01.

    Pages are numbered from 1, as a PDF viewer numbers them, so a citation's page opens the right page
    (FR-08). A page with no text layer (a scanned picture) still gets an entry, with empty text: the
    page count stays true to the file, and split_into_passages drops it.

    Lavanya's pptx_reader.open_check_pdf runs first (FR-16: damaged or password-protected). Any pypdf
    error that still gets through is turned into the same rejection, because the file is outside our
    trust boundary (P2 6.4, zone C) and must never crash the import.
    """
    from . import pptx_reader  # imported here: pptx_reader imports PageText from this module

    pptx_reader.open_check_pdf(path)
    try:
        reader = PdfReader(str(path))
        # Many course PDFs are encrypted only to restrict printing and open without a password;
        # those import normally. A PDF that needs a password to open is FR-16's case.
        if reader.is_encrypted and reader.decrypt("") == PasswordType.NOT_DECRYPTED:
            raise ImportRejected(path.name, CANNOT_OPEN)
        from .pdf_font_cleanup import repair_pdf_font_maps
        repair_pdf_font_maps(reader)
        return [PageText(page=n, text=page.extract_text() or "")
                for n, page in enumerate(reader.pages, start=1)]
    except ImportRejected:
        raise
    except Exception as exc:  # pypdf raises many types for malformed files; all mean "cannot open"
        raise ImportRejected(path.name, CANNOT_OPEN) from exc


def split_into_passages(pages: List[PageText]) -> List[PageText]:
    """Owner: Lokesh. P3 keeps S-01's choice: one passage per page (ADR-03 evidence).
    Drop pages with no text after stripping whitespace. The kept text is stripped too, so
    what is embedded and shown is the page's words, not its trailing blank lines."""
    return [PageText(page=p.page, text=p.text.strip()) for p in pages if p.text and p.text.strip()]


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

        If anything fails after the material row is added (the runtime stops while embedding, QAS-04),
        the half-imported material is deleted, so nothing unusable is listed and the student can retry.
        A replacement is stored in full under a temporary name, then swapped for the old material in one
        transaction (CourseLibrary.replace_material), so a failed or interrupted replacement leaves the old
        material as it was (QAS-04: "0 materials lost").
        """
        from . import pptx_reader, text_cleanup  # imported here: both import from this module

        name = path.name
        kind = {".pdf": MaterialType.PDF, ".pptx": MaterialType.PPTX}.get(path.suffix.lower())
        if kind is None:
            raise ImportRejected(name, NOT_SUPPORTED)
        pages = extract_pdf_pages(path) if kind is MaterialType.PDF else pptx_reader.extract_slides(path)

        cleaned = [PageText(p.page, text_cleanup.normalize_ligatures(p.text)) for p in pages]
        passages = split_into_passages(cleaned)
        if not passages:
            raise ImportRejected(name, NO_TEXT)  # FR-03, UC-01 A2

        existing = self.library.find_material_by_name(course_id, name)
        if existing is not None and not text_cleanup.should_replace(existing.name, name, replace_existing):
            raise AlreadyInCourse(name, can_replace=not replace_existing)  # UC-01 A4: skipped

        # A replacement is stored under a name no real file can have ("/" is never part of a file name),
        # then takes the real name once the old material is gone.
        stored_name = name if existing is None else f"importing/{name}"
        material = self.library.add_material(course_id, stored_name, kind, len(pages))
        try:
            self.index.add_passages(material.id, passages)
            if existing is None:
                self.library.mark_ready(material.id)
            else:  # old row out, new row renamed and ready: one transaction (QAS-04)
                self.library.replace_material(existing.id, material.id, name)
        except BaseException:
            self.library.discard_unfinished_material(material.id)
            raise
        return ImportResult(material=self.library.find_material_by_name(course_id, name),
                            replaced=existing is not None)
