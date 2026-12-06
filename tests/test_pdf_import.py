"""PDF extraction and passage splitting (FR-01, FR-03, FR-08, FR-16; UC-01 A2, A3; ADR-03).

Each test names the requirement, use-case step or decision its expected result comes from.
Test PDFs are built by tests/pdf_factory.py from text written for these tests (no lecture slides, SH2);
the committed ones come from tests/fixtures/make_fixtures.py, whose page texts are the expected values.
"""

import io

import pypdf
import pytest

from pdf_factory import IMAGE, build_pdf, write_pdf
from studywise import pptx_reader
from studywise.ingest import ImportRejected, PageText, extract_pdf_pages, split_into_passages

FIXTURE_PAGE_TITLES = ["Coupling and cohesion", "Use cases", "Architecture decision records"]


def encrypted_pdf(tmp_path, user_password, algorithm="AES-128"):
    writer = pypdf.PdfWriter(clone_from=pypdf.PdfReader(io.BytesIO(build_pdf(["Cohesion keeps one job per module."]))))
    writer.encrypt(user_password=user_password, owner_password="owner-only", algorithm=algorithm)
    path = tmp_path / "Protected.pdf"
    with open(path, "wb") as f:
        writer.write(f)
    return path


# --- FR-01: one entry per page, numbered as the file numbers them --------------------------------

def test_I1_three_page_pdf_gives_three_pages_numbered_from_1(fixtures_dir):
    # Oracle: FR-01, the material is listed "with 30 pages" for a 30-page PDF, so the page count is the
    # file's; FR-08 cites "the page" a student opens, and viewers number pages from 1.
    pages = extract_pdf_pages(fixtures_dir / "three-pages.pdf")
    assert [p.page for p in pages] == [1, 2, 3]
    for page, title in zip(pages, FIXTURE_PAGE_TITLES):  # titles written in make_fixtures.THREE_PAGES
        assert page.text.startswith(title)


def test_I2_thirty_page_pdf_gives_thirty_pages(tmp_path):
    # Oracle: FR-01 acceptance test, "Import a 30-page text PDF ... appears ... with 30 pages".
    path = write_pdf(tmp_path / "Thirty.pdf", [f"Topic number {n}" for n in range(1, 31)])
    pages = extract_pdf_pages(path)
    assert len(pages) == 30
    assert pages[29] == PageText(30, "Topic number 30")


def test_I3_picture_page_keeps_its_place_with_no_text(tmp_path):
    # Oracle: FR-01 page count stays the file's page count; FR-08 page numbers must match the file even
    # when an earlier page is a picture (page 3 below is still page 3, not page 2).
    path = write_pdf(tmp_path / "Mixed.pdf", ["Intro page", IMAGE, "Third page"])
    pages = extract_pdf_pages(path)
    assert [(p.page, p.text.strip()) for p in pages] == [(1, "Intro page"), (2, ""), (3, "Third page")]


# --- FR-03 / UC-01 A2: no text -------------------------------------------------------------------

def test_I4_image_only_pdf_gives_no_passages(fixtures_dir):
    # Oracle: FR-03 acceptance test, "Import an image-only scanned PDF ... no text was found": every page
    # extracts empty, so nothing is left to store (MaterialIngestor then rejects it naming the file).
    pages = extract_pdf_pages(fixtures_dir / "image-only.pdf")
    assert len(pages) == 2
    assert split_into_passages(pages) == []


# --- ADR-03: one passage per page; empty pages dropped ---------------------------------------------

def test_I5_one_passage_per_page_with_page_numbers_kept(tmp_path):
    # Oracle: ADR-03 (S-01 evidence), "one vector per page"; FR-08 needs each passage's page number,
    # so dropping page 2 must not renumber page 3.
    pages = [PageText(1, "Coupling"), PageText(2, "   \n\t"), PageText(3, "Cohesion")]
    assert split_into_passages(pages) == [PageText(1, "Coupling"), PageText(3, "Cohesion")]


@pytest.mark.parametrize("text, kept", [("", False), (" ", False), ("\n\n", False), ("x", True), (" x ", True)])
def test_I6_blank_page_dropped_one_character_page_kept(text, kept):
    # Oracle: split_into_passages contract, "drop pages with no text after stripping whitespace";
    # one visible character is the smallest page that has text (boundary).
    assert (split_into_passages([PageText(1, text)]) != []) is kept


def test_I7_kept_text_is_stripped():
    # Oracle: split_into_passages contract: what is embedded and cited is the page's words (FR-08 shows
    # the passage); surrounding blank lines carry no meaning.
    assert split_into_passages([PageText(4, "\n  Use cases name an actor.  \n")]) == [PageText(4, "Use cases name an actor.")]


# --- FR-16 / UC-01 A3: files that cannot be opened ---------------------------------------------------

@pytest.mark.parametrize("kind", ["renamed text file", "empty file", "truncated download"])
def test_I8_damaged_file_rejected_naming_the_file(tmp_path, fixtures_dir, kind):
    # Oracle: UC-01 A3, "A selected file cannot be opened (damaged ...): the system names the file and says it
    # could not be opened"; FR-16. Never a crash: the file is outside the trust boundary (P2 6.4, zone C).
    if kind == "renamed text file":
        path = fixtures_dir / "not-a-pdf.pdf"
    elif kind == "empty file":
        path = tmp_path / "Empty.pdf"
        path.write_bytes(b"")
    else:
        path = tmp_path / "Cut.pdf"
        path.write_bytes(build_pdf(["Coupling", "Cohesion", "Use cases"])[:300])
    with pytest.raises(ImportRejected) as err:
        extract_pdf_pages(path)
    assert err.value.file_name == path.name
    assert "could not be opened" in err.value.reason


def test_I9_password_protected_pdf_rejected(tmp_path):
    # Oracle: FR-16 acceptance test, "Select a password-protected PDF; a message names the file".
    path = encrypted_pdf(tmp_path, user_password="secret")
    with pytest.raises(ImportRejected) as err:
        extract_pdf_pages(path)
    assert (err.value.file_name, err.value.reason) == ("Protected.pdf", "the file could not be opened")


@pytest.mark.parametrize("algorithm", ["RC4-128", "AES-128", "AES-256"])
def test_I10_pdf_with_only_an_owner_password_still_imports(tmp_path, algorithm):
    # Oracle: FR-01 imports a PDF the student selects; FR-16 rejects only files that "cannot be opened". A PDF
    # restricted only against printing opens without a password in any viewer, so it is not FR-16's case.
    pages = extract_pdf_pages(encrypted_pdf(tmp_path, user_password="", algorithm=algorithm))
    assert pages == [PageText(1, "Cohesion keeps one job per module.")]


def test_I11_lavanyas_open_check_runs_first(tmp_path, fixtures_dir, monkeypatch):
    # Oracle: pptx_reader.open_check_pdf contract (FR-16, Lavanya): "Lokesh's extract_pdf_pages calls this first",
    # so her rejection reaches the student unchanged.
    def refuse(path):
        raise ImportRejected(path.name, "checked by open_check_pdf")
    monkeypatch.setattr(pptx_reader, "open_check_pdf", refuse)
    with pytest.raises(ImportRejected, match="checked by open_check_pdf"):
        extract_pdf_pages(fixtures_dir / "three-pages.pdf")
