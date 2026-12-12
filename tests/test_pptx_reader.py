"""PowerPoint import and the PDF open check (FR-02, FR-08, FR-16; UC-01 step (6) and A3).

Owner: Lavanya Bansal. Each test names the requirement, use-case step or decision its expected result comes from.
Every .pptx is built inside the test with python-pptx from text written for these tests (no lecture slides, SH2).
"""

import io
import zipfile

import pypdf
import pytest
from fastapi.testclient import TestClient
from pptx import Presentation
from pptx.chart.data import CategoryChartData
from pptx.enum.chart import XL_CHART_TYPE
from pptx.enum.shapes import MSO_CONNECTOR
from pptx.util import Inches

from fakes import FakeRuntimeGateway
from pdf_factory import build_pdf, write_pdf
from studywise.api import create_app
from studywise.ingest import CANNOT_OPEN, ImportRejected, PageText
from studywise.pptx_reader import extract_slides, open_check_pdf
from studywise.store import LocalStore

TITLE_AND_CONTENT, TITLE_ONLY_SLIDE, BLANK = 1, 0, 6  # layouts of python-pptx's default template


def build_pptx(path, slides):
    """Write a deck with one slide per entry: (title, [bullets]) gives a title-and-content slide, None a blank one."""
    prs = Presentation()
    for spec in slides:
        if spec is None:
            prs.slides.add_slide(prs.slide_layouts[BLANK])
            continue
        title, bullets = spec
        slide = prs.slides.add_slide(prs.slide_layouts[TITLE_AND_CONTENT])
        slide.shapes.title.text = title
        body = slide.placeholders[1].text_frame
        body.text = bullets[0]
        for bullet in bullets[1:]:
            body.add_paragraph().text = bullet
    prs.save(path)
    return path


def add_textbox(slide_or_group, text):
    box = slide_or_group.shapes.add_textbox(Inches(1), Inches(1), Inches(3), Inches(1))
    box.text_frame.text = text
    return box


def protected_pdf(tmp_path, user_password, algorithm="AES-128"):
    writer = pypdf.PdfWriter(clone_from=pypdf.PdfReader(io.BytesIO(build_pdf(["Cohesion keeps one job per module."]))))
    writer.encrypt(user_password=user_password, owner_password="owner-only", algorithm=algorithm)
    path = tmp_path / "Protected.pdf"
    with open(path, "wb") as f:
        writer.write(f)
    return path


# --- FR-02: one entry per slide, numbered as PowerPoint numbers them ------------------------------------------

def test_D1_three_slides_give_three_pages_with_their_words(tmp_path):
    # Oracle: FR-02, the deck is listed "with 40 slides" for a 40-slide file, so there is one entry per slide;
    # FR-08 cites the slide number the student sees, which PowerPoint counts from 1. Text = title then bullets.
    path = build_pptx(tmp_path / "Week 6.pptx", [("Coupling", ["Modules depend on each other"]),
                                                 ("Cohesion", ["One job per module", "Related parts together"]),
                                                 ("Use cases", ["An actor has a goal"])])
    assert extract_slides(path) == [
        PageText(1, "Coupling\nModules depend on each other"),
        PageText(2, "Cohesion\nOne job per module\nRelated parts together"),
        PageText(3, "Use cases\nAn actor has a goal"),
    ]


def test_D2_empty_slide_keeps_its_place_with_no_text(tmp_path):
    # Oracle: extract_slides contract, "an empty slide still gets an entry, with text ''": the slide count stays the
    # file's (FR-02) and slide 3 is still slide 3 after an empty slide 2 (FR-08).
    path = build_pptx(tmp_path / "Gaps.pptx", [("Intro", ["First"]), None, ("Third", ["Last"])])
    assert extract_slides(path) == [PageText(1, "Intro\nFirst"), PageText(2, ""), PageText(3, "Third\nLast")]


def test_D3_text_boxes_tables_and_grouped_shapes_are_read(tmp_path):
    # Oracle: extract_slides contract (decided 9 Dec): text frames, table cells (row by row) and text inside groups,
    # including a group inside a group, all count as the slide's words.
    prs = Presentation()
    slide = prs.slides.add_slide(prs.slide_layouts[BLANK])
    add_textbox(slide, "A text box")
    table = slide.shapes.add_table(2, 2, Inches(1), Inches(3), Inches(4), Inches(1)).table
    table.cell(0, 0).text, table.cell(0, 1).text = "Term", "Meaning"
    table.cell(1, 0).text, table.cell(1, 1).text = "TUCBW", "The use case begins with"
    group = slide.shapes.add_group_shape()
    add_textbox(group, "In a group")
    add_textbox(group.shapes.add_group_shape(), "In a nested group")
    path = tmp_path / "Shapes.pptx"
    prs.save(path)
    assert extract_slides(path) == [PageText(1, "A text box\nTerm\nMeaning\nTUCBW\nThe use case begins with\n"
                                                "In a group\nIn a nested group")]


def test_D14_shape_of_a_type_python_pptx_does_not_recognise_is_still_read(tmp_path):
    # Oracle: FR-02 (the deck imports with its slide's words) and FR-16, whose rejection is for a file that "cannot be
    # opened". This deck opens; one text box has no txBox flag and no geometry, as some other tools save them, and
    # python-pptx's shape_type raises NotImplementedError for it (found by Lokesh in review of PR #64).
    prs = Presentation()
    slide = prs.slides.add_slide(prs.slide_layouts[BLANK])
    box = add_textbox(slide, "Coupling measures dependence")
    box._element.nvSpPr.cNvSpPr.attrib.pop("txBox")
    prst_geom = box._element.spPr.prstGeom
    prst_geom.getparent().remove(prst_geom)
    path = tmp_path / "OtherTool.pptx"
    prs.save(path)
    assert extract_slides(path) == [PageText(1, "Coupling measures dependence")]


def test_D4_speaker_notes_are_not_part_of_the_slide(tmp_path):
    # Oracle: extract_slides docstring (decided 9 Dec): notes are excluded, because FR-08's acceptance test opens the
    # cited slide to find the passage, and notes are not on the slide face.
    path = build_pptx(tmp_path / "Notes.pptx", [("Coupling", ["Modules depend on each other"])])
    prs = Presentation(str(path))
    prs.slides[0].notes_slide.notes_text_frame.text = "Remind them about the exam"
    prs.save(path)
    assert extract_slides(path) == [PageText(1, "Coupling\nModules depend on each other")]


def test_D5_line_break_becomes_newline_and_empty_placeholders_add_nothing(tmp_path):
    # Oracle: extract_slides contract, texts "joined with newlines": python-pptx returns a line break inside a
    # bullet as a vertical tab, which is not a word separator a reader expects; an unfilled title adds no blank line.
    prs = Presentation()
    slide = prs.slides.add_slide(prs.slide_layouts[TITLE_ONLY_SLIDE])  # title and subtitle left empty
    paragraph = add_textbox(slide, "").text_frame.paragraphs[0]
    paragraph.add_run().text = "line one"
    paragraph.add_line_break()
    paragraph.add_run().text = "line two"
    path = tmp_path / "Breaks.pptx"
    prs.save(path)
    assert extract_slides(path) == [PageText(1, "line one\nline two")]


def test_D13_charts_and_lines_give_no_text(tmp_path):
    # Oracle: extract_slides docstring, "Pictures and charts give no text (no OCR, P1 scope)": a slide holding only a
    # chart and a line keeps its place with "" (D2), and the text box next to them is still read.
    prs = Presentation()
    only_graphics = prs.slides.add_slide(prs.slide_layouts[BLANK])
    data = CategoryChartData()
    data.categories = ["Low", "High"]
    data.add_series("Coupling", (1, 5))
    only_graphics.shapes.add_chart(XL_CHART_TYPE.COLUMN_CLUSTERED, Inches(1), Inches(1), Inches(4), Inches(3), data)
    only_graphics.shapes.add_connector(MSO_CONNECTOR.STRAIGHT, Inches(1), Inches(5), Inches(5), Inches(5))
    mixed = prs.slides.add_slide(prs.slide_layouts[BLANK])
    mixed.shapes.add_connector(MSO_CONNECTOR.STRAIGHT, Inches(1), Inches(5), Inches(5), Inches(5))
    add_textbox(mixed, "Caption under the line")
    path = tmp_path / "Graphics.pptx"
    prs.save(path)
    assert extract_slides(path) == [PageText(1, ""), PageText(2, "Caption under the line")]


def test_D12_forty_slide_deck_gives_forty_slides(tmp_path):
    # Oracle: FR-02 acceptance test, "Import a 40-slide .pptx; the file appears ... with 40 slides".
    path = build_pptx(tmp_path / "Forty.pptx", [(f"Topic {n}", [f"Point {n}"]) for n in range(1, 41)])
    slides = extract_slides(path)
    assert len(slides) == 40
    assert slides[39] == PageText(40, "Topic 40\nPoint 40")


# --- FR-16 / UC-01 A3: PowerPoint files that cannot be opened -----------------------------------------------

@pytest.mark.parametrize("kind", ["empty file", "renamed text file", "truncated download", "zip that is not a deck"])
def test_D6_damaged_pptx_rejected_naming_the_file(tmp_path, kind):
    # Oracle: UC-01 A3, "A selected file cannot be opened (damaged ...): the system names the file and says it could
    # not be opened"; FR-16. Never a crash: the file is outside the trust boundary (P2 6.4, zone C).
    path = tmp_path / "Broken.pptx"
    if kind == "empty file":
        path.write_bytes(b"")
    elif kind == "renamed text file":
        path.write_text("these are my notes, not a presentation")
    elif kind == "truncated download":
        good = build_pptx(tmp_path / "Good.pptx", [("Coupling", ["Modules depend on each other"])])
        path.write_bytes(good.read_bytes()[:500])
    else:
        with zipfile.ZipFile(path, "w") as z:
            z.writestr("readme.txt", "a zip archive, but not a PowerPoint package")
    with pytest.raises(ImportRejected) as err:
        extract_slides(path)
    assert (err.value.file_name, err.value.reason) == ("Broken.pptx", CANNOT_OPEN)


# --- FR-16 for PDFs: open_check_pdf ------------------------------------------------------------------------------

@pytest.mark.parametrize("algorithm", [None, "RC4-128", "AES-128", "AES-256"])
def test_D7_pdf_that_opens_without_a_password_passes_the_check(tmp_path, algorithm):
    # Oracle: FR-16 rejects only files that "cannot be opened"; a PDF restricted only by an owner password opens in
    # any viewer without one (the rule test I10 checks end to end), and a plain PDF obviously opens.
    path = write_pdf(tmp_path / "Plain.pdf", ["Coupling"]) if algorithm is None else \
        protected_pdf(tmp_path, user_password="", algorithm=algorithm)
    assert open_check_pdf(path) is None


@pytest.mark.parametrize("kind", ["needs a password", "empty file", "not a pdf", "truncated download"])
def test_D8_pdf_that_cannot_be_opened_is_rejected_naming_the_file(tmp_path, kind):
    # Oracle: FR-16 acceptance test, "Select a password-protected PDF; a message names the file"; UC-01 A3 for
    # damaged files: the file is named and "could not be opened".
    if kind == "needs a password":
        path = protected_pdf(tmp_path, user_password="secret")
    else:
        path = tmp_path / "Protected.pdf"
        path.write_bytes({"empty file": b"",
                          "not a pdf": b"just some text",
                          "truncated download": build_pdf(["Coupling", "Cohesion", "Use cases"])[:300]}[kind])
    with pytest.raises(ImportRejected) as err:
        open_check_pdf(path)
    assert (err.value.file_name, err.value.reason) == ("Protected.pdf", CANNOT_OPEN)


# --- Through LocalApi: a deck is listed with its slides, and answers cite the slide -------------------------------

# Shares most of its words with slide 3 below, so the fake bag-of-words embedding ranks slide 3 first and above
# the 0.55 gate (ADR-06), while the other slides share almost none.
ON_SLIDE_3 = "How closely do the parts of one module belong together in cohesion?"


def upload(client, course_id, path):
    with open(path, "rb") as f:
        return client.post(f"/api/courses/{course_id}/materials", files={"file": (path.name, f)})


@pytest.fixture
def api(settings):
    gateway = FakeRuntimeGateway()
    store = LocalStore(settings.db_path)
    client = TestClient(create_app(settings, gateway=gateway, store=store))
    course = client.post("/api/courses", json={"name": "CS 3354"}).json()["id"]
    yield {"client": client, "gateway": gateway, "course": course}
    store.close()


def week6_deck(tmp_path):
    return build_pptx(tmp_path / "Week 6.pptx", [
        ("Software design", ["Week 6 lecture"]),
        ("Coupling", ["Coupling is how much a class relies on another class"]),
        ("Cohesion", ["Cohesion measures how closely the parts of one module belong together"]),
        None,
    ])


def test_D9_imported_deck_is_listed_with_its_slide_count_and_ready(api, tmp_path):
    # Oracle: FR-02 acceptance ("the file appears in the course's material list with 40 slides", here 4) and UC-01
    # step (6), "marks it ready for questions". The empty slide 4 still counts (D2).
    client, course = api["client"], api["course"]
    r = upload(client, course, week6_deck(tmp_path))
    assert r.status_code == 201, r.text
    listed = client.get(f"/api/courses/{course}/materials").json()
    assert [(m["name"], m["type"], m["page_count"], m["ready"]) for m in listed] == [("Week 6.pptx", "pptx", 4, True)]


def test_D10_answer_about_a_deck_cites_the_slide_number(api, tmp_path):
    # Oracle: FR-08, "the file name and page or slide number of each passage used", and UC-02 step (4): the answer
    # built from slide 3 cites ("Week 6.pptx", 3), and the model was given slide 3's words under that slide number.
    client, gateway, course = api["client"], api["gateway"], api["course"]
    assert upload(client, course, week6_deck(tmp_path)).status_code == 201
    gateway.queue("YES", "Cohesion measures how closely the parts of one module belong together [1].")
    body = client.post(f"/api/courses/{course}/ask", json={"question": ON_SLIDE_3}).json()
    assert body["no_material"] is False
    assert [(c["material_name"], c["page"]) for c in body["citations"]] == [("Week 6.pptx", 3)]
    assert "[1] (Week 6.pptx, page 3)\nCohesion\nCohesion measures" in gateway.prompts[-1]


def test_D11_damaged_deck_through_the_api_is_named_and_not_listed(api, tmp_path):
    # Oracle: UC-01 A3 and FR-16 ("a message names the file; the file is not listed"); LocalApi maps ImportRejected to
    # 422 with the reason and the file name.
    client, course = api["client"], api["course"]
    path = tmp_path / "Broken.pptx"
    path.write_bytes(b"not a presentation")
    r = upload(client, course, path)
    assert (r.status_code, r.json()) == (422, {"error": CANNOT_OPEN, "file": "Broken.pptx"})
    assert client.get(f"/api/courses/{course}/materials").json() == []
