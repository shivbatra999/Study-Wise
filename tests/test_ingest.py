"""MaterialIngestor tests (UC-01 steps 5-6 and A2-A4; FR-01, FR-02, FR-03, FR-18; QAS-04; R9).

Each test names the requirement, use-case step or decision its expected result comes from.
Real CourseLibrary and PassageIndex over an in-memory store; FakeRuntimeGateway for embeddings.
The N13 acceptance test exercises the real confirmation rule (FR-18); failure tests inject a rule.
"""

import pytest
from fastapi.testclient import TestClient

from fakes import FakeRuntimeGateway
from pdf_factory import IMAGE, write_pdf
from studywise import pptx_reader, text_cleanup
from studywise.api import create_app
from studywise.answer_service import AnswerService
from studywise.domain import MaterialType
from studywise.ingest import (ALREADY_IN_COURSE, NO_TEXT, NOT_SUPPORTED, AlreadyInCourse, ImportRejected,
                              MaterialIngestor, PageText)
from studywise.passage_index import PassageIndex
from studywise.runtime_gateway import RUNTIME_HELP_STEPS, RuntimeUnavailable
from studywise.store import CourseLibrary


@pytest.fixture
def env(store, gateway):
    library = CourseLibrary(store)
    course = library.create_course("CS 3354")
    return {"library": library, "store": store, "gateway": gateway, "course": course.id,
            "ingestor": MaterialIngestor(library, PassageIndex(store, gateway))}


def passages_of(store, material_id):
    return [(r["page"], r["text"]) for r in
            store.conn.execute("SELECT page, text FROM passage WHERE material_id = ? ORDER BY page", (material_id,))]


# --- FR-01 / UC-01 step (6) --------------------------------------------------------------------------

def test_N1_pdf_is_listed_with_its_pages_and_ready(env, fixtures_dir):
    # Oracle: FR-01 acceptance ("the file appears in that course's material list with 30 pages") and UC-01 step (6)
    # ("shows each selected file ... with its number of pages ..., and marks it ready for questions").
    result = env["ingestor"].ingest(env["course"], fixtures_dir / "three-pages.pdf")
    assert not result.replaced
    assert (result.material.name, result.material.type, result.material.page_count, result.material.ready) == \
        ("three-pages.pdf", MaterialType.PDF, 3, True)
    assert [(m.name, m.page_count, m.ready) for m in env["library"].list_materials(env["course"])] == \
        [("three-pages.pdf", 3, True)]


def test_N2_one_passage_per_page_stored_in_one_embed_call(env, fixtures_dir):
    # Oracle: ADR-03, "one passage per page", embedded and stored by PassageIndex; QAS-02 (one call per file).
    m = env["ingestor"].ingest(env["course"], fixtures_dir / "three-pages.pdf").material
    stored = passages_of(env["store"], m.id)
    assert [page for page, _ in stored] == [1, 2, 3]
    assert stored[1][1].startswith("Use cases")  # page 2's title in tests/fixtures/make_fixtures.py
    assert env["gateway"].embed_calls == 1


def test_N3_material_is_not_ready_while_its_passages_are_stored(env, fixtures_dir):
    # Oracle: UC-01 step (6) / docstring step 5, add_material -> add_passages -> mark_ready: a material is never
    # "ready for questions" before its passages exist.
    seen = []
    real_embed = env["gateway"].embed

    def embed(texts):
        seen.extend(m.ready for m in env["library"].list_materials(env["course"]))
        return real_embed(texts)
    env["gateway"].embed = embed
    env["ingestor"].ingest(env["course"], fixtures_dir / "three-pages.pdf")
    assert seen == [False]


def test_N4_picture_page_counts_as_a_page_but_gives_no_passage(env, tmp_path):
    # Oracle: FR-01 (page count is the file's) and FR-08 (a passage keeps the page it came from).
    path = write_pdf(tmp_path / "Scanned middle.pdf", ["Coupling between modules", IMAGE, "Cohesion inside a module"])
    m = env["ingestor"].ingest(env["course"], path).material
    assert m.page_count == 3
    assert passages_of(env["store"], m.id) == [(1, "Coupling between modules"), (3, "Cohesion inside a module")]


def test_N5_uppercase_extension_is_still_a_pdf(env, tmp_path):
    # Oracle: FR-01, "a PDF file selected by the student": the file type does not depend on letter case.
    path = write_pdf(tmp_path / "LECTURE.PDF", ["Use cases name an actor"])
    assert env["ingestor"].ingest(env["course"], path).material.type == MaterialType.PDF


# --- Unsupported and empty files (UC-01 step 4, A2; FR-03) ----------------------------------------------

@pytest.mark.parametrize("name", ["Notes.docx", "notes.txt", "README", "slides.ppt", "archive.pdf.zip"])
def test_N6_other_file_types_rejected_naming_the_file(env, tmp_path, name):
    # Oracle: UC-01 step (4), "shows the PDF and PowerPoint files"; FR-01/FR-02 name the only importable types.
    path = tmp_path / name
    path.write_bytes(b"not a course file")
    with pytest.raises(ImportRejected) as err:
        env["ingestor"].ingest(env["course"], path)
    assert (err.value.file_name, err.value.reason) == (name, NOT_SUPPORTED)
    assert env["library"].list_materials(env["course"]) == []


def test_N7_image_only_pdf_rejected_naming_the_file_and_not_listed(env, fixtures_dir):
    # Oracle: FR-03 acceptance test, "a message names the file and says no text was found; the file is not listed".
    with pytest.raises(ImportRejected) as err:
        env["ingestor"].ingest(env["course"], fixtures_dir / "image-only.pdf")
    assert (err.value.file_name, err.value.reason) == ("image-only.pdf", NO_TEXT)
    assert env["library"].list_materials(env["course"]) == []
    assert env["gateway"].embed_calls == 0


def test_N8_unknown_course_rejected_and_nothing_stored(env, fixtures_dir):
    # Oracle: FR-01, "into a course the student chooses": a course that does not exist cannot receive a file.
    with pytest.raises(ValueError):
        env["ingestor"].ingest(9999, fixtures_dir / "three-pages.pdf")
    assert env["store"].conn.execute("SELECT COUNT(*) FROM passage").fetchone()[0] == 0


# --- Delegated parts are called (R9, FR-02) --------------------------------------------------------------

def test_N9_text_is_cleaned_before_it_is_stored(env, tmp_path, monkeypatch):
    # Oracle: docstring step 2 / risk R9, "Clean each page's text with text_cleanup.normalize_ligatures".
    monkeypatch.setattr(text_cleanup, "normalize_ligatures", lambda t: t.replace("Dles", "files"))
    m = env["ingestor"].ingest(env["course"], write_pdf(tmp_path / "Ch8.pdf", ["Open Dles carefully"])).material
    assert passages_of(env["store"], m.id) == [(1, "Open files carefully")]


def test_N10_pptx_goes_to_the_powerpoint_reader(env, tmp_path, monkeypatch):
    # Oracle: FR-02 (Lavanya's extract_slides) and FR-01: a .pptx is listed with its slide count, type pptx.
    monkeypatch.setattr(pptx_reader, "extract_slides", lambda p: [PageText(1, "Title slide"), PageText(2, "")])
    path = tmp_path / "Week 6.pptx"
    path.write_bytes(b"stand-in; the reader is replaced above")
    m = env["ingestor"].ingest(env["course"], path).material
    assert (m.type, m.page_count) == (MaterialType.PPTX, 2)
    assert passages_of(env["store"], m.id) == [(1, "Title slide")]


# --- FR-18 / UC-01 A4: same name already in the course ------------------------------------------------------

def test_N11_same_name_without_confirmation_is_skipped_and_ui_may_ask(env, fixtures_dir):
    # Oracle: UC-01 A4, "says the file is already in the course and asks whether to replace it ... on no, the file
    # is skipped"; FR-18. Nothing is embedded for the skipped copy.
    env["ingestor"].ingest(env["course"], fixtures_dir / "three-pages.pdf")
    with pytest.raises(AlreadyInCourse) as err:
        env["ingestor"].ingest(env["course"], fixtures_dir / "three-pages.pdf")
    assert (err.value.reason, err.value.can_replace) == (ALREADY_IN_COURSE, True)
    assert env["gateway"].embed_calls == 1
    assert len(env["library"].list_materials(env["course"])) == 1


def test_N12_confirmed_but_replace_rule_says_no(env, fixtures_dir, monkeypatch):
    # Oracle: FR-18 delegates the decision to text_cleanup.should_replace (Shivansh); when it says no, a confirmed
    # re-import is still skipped and the UI is told asking again will not help (can_replace False). The rule is
    # replaced here so this test keeps checking ingest, not the rule, once Shivansh's version lands.
    monkeypatch.setattr(text_cleanup, "should_replace", lambda old, new, confirmed: False)
    env["ingestor"].ingest(env["course"], fixtures_dir / "three-pages.pdf")
    with pytest.raises(AlreadyInCourse) as err:
        env["ingestor"].ingest(env["course"], fixtures_dir / "three-pages.pdf", replace_existing=True)
    assert err.value.can_replace is False


def test_N13_confirmed_replacement_leaves_one_material_with_the_new_content(env, tmp_path, settings):
    # Oracle: FR-18 acceptance test, "after confirming, the course lists one 'Lecture 5.pdf' and answers cite the
    # new file".
    old = env["ingestor"].ingest(env["course"], write_pdf(tmp_path / "Lecture 5.pdf", ["Old coupling notes"])).material
    (tmp_path / "new").mkdir()
    new_file = write_pdf(tmp_path / "new" / "Lecture 5.pdf", ["New coupling notes", "New cohesion notes"])
    result = env["ingestor"].ingest(env["course"], new_file, replace_existing=True)
    assert result.replaced and result.material.name == "Lecture 5.pdf" and result.material.ready
    listed = env["library"].list_materials(env["course"])
    assert [(m.name, m.page_count) for m in listed] == [("Lecture 5.pdf", 2)]
    assert passages_of(env["store"], listed[0].id) == [(1, "New coupling notes"), (2, "New cohesion notes")]
    assert passages_of(env["store"], old.id) == []


    from studywise.answer_service import AnswerService

    env["gateway"].queue("YES", "New coupling notes [1].")
    answer = AnswerService(PassageIndex(env["store"], env["gateway"]), env["gateway"], settings).ask(
        env["course"], "New coupling notes")
    assert not answer.no_material
    assert answer.text == "New coupling notes [1]."
    assert [(c.material_name, c.page) for c in answer.citations] == [("Lecture 5.pdf", 1)]
    new_ids = {r[0] for r in env["store"].conn.execute(
        "SELECT id FROM passage WHERE material_id = ?", (result.material.id,))}
    assert all(c.passage_id in new_ids for c in answer.citations)
    assert "New coupling notes" in env["gateway"].prompts[-1]
    assert "Old coupling notes" not in env["gateway"].prompts[-1]


def test_N14_replacement_that_cannot_complete_changes_nothing(env, tmp_path, monkeypatch):
    # Oracle: QAS-04 response measure "0 materials lost" and UC-01's postcondition (a file that was not imported is not
    # listed): if the swap fails at its last step, the old material is still there and ready, with its passages, and
    # the half-made replacement is gone.
    monkeypatch.setattr(text_cleanup, "should_replace", lambda old, new, confirmed: confirmed)
    old = env["ingestor"].ingest(env["course"], write_pdf(tmp_path / "Lecture 5.pdf", ["Old coupling notes"])).material

    def fail_swap(old_id, new_id, name):
        raise RuntimeError("process stopped during the swap")
    monkeypatch.setattr(env["library"], "replace_material", fail_swap)
    with pytest.raises(RuntimeError):
        env["ingestor"].ingest(env["course"], tmp_path / "Lecture 5.pdf", replace_existing=True)
    assert [(m.id, m.ready) for m in env["library"].list_materials(env["course"])] == [(old.id, True)]
    assert passages_of(env["store"], old.id) == [(1, "Old coupling notes")]


# --- QAS-04: runtime stops during an import ------------------------------------------------------------------

def test_N15_runtime_down_during_import_lists_nothing_and_retry_works(env, fixtures_dir):
    # Oracle: QAS-04 ("the application keeps running ... the same [request] succeeds once the runtime is restarted")
    # and UC-01's postcondition: a half-imported file is not left listed, so the retry is not blocked as a duplicate.
    env["gateway"].available = False
    with pytest.raises(RuntimeUnavailable):
        env["ingestor"].ingest(env["course"], fixtures_dir / "three-pages.pdf")
    assert env["library"].list_materials(env["course"]) == []
    env["gateway"].available = True
    assert env["ingestor"].ingest(env["course"], fixtures_dir / "three-pages.pdf").material.ready


def test_N16_runtime_down_during_replacement_loses_no_material(env, tmp_path, monkeypatch):
    # Oracle: QAS-04 response measure, "0 materials lost": the old copy stays listed, ready, with its passages.
    monkeypatch.setattr(text_cleanup, "should_replace", lambda old, new, confirmed: confirmed)
    old = env["ingestor"].ingest(env["course"], write_pdf(tmp_path / "Lecture 5.pdf", ["Old coupling notes"])).material
    env["gateway"].available = False
    with pytest.raises(RuntimeUnavailable):
        env["ingestor"].ingest(env["course"], tmp_path / "Lecture 5.pdf", replace_existing=True)
    assert [(m.id, m.name, m.ready) for m in env["library"].list_materials(env["course"])] == \
        [(old.id, "Lecture 5.pdf", True)]
    assert passages_of(env["store"], old.id) == [(1, "Old coupling notes")]


# --- Through LocalApi (the route the UI's file input posts to) --------------------------------------------------

def upload(client, course_id, path, replace=False):
    with open(path, "rb") as f:
        return client.post(f"/api/courses/{course_id}/materials", files={"file": (path.name, f)},
                           data={"replace_existing": "true" if replace else "false"})


def test_N17_api_import_then_duplicate_then_rejections(settings, store, fixtures_dir, tmp_path):
    # Oracle: UC-01 through the API: step (6) 201 with the material; A4 409 asking to replace (FR-18); FR-03 and
    # step (4) 422 naming the file (api.py error mapping).
    client = TestClient(create_app(settings, gateway=FakeRuntimeGateway(), store=store))
    course = client.post("/api/courses", json={"name": "CS 3354"}).json()["id"]

    r = upload(client, course, fixtures_dir / "three-pages.pdf")
    assert r.status_code == 201
    assert r.json()["material"]["page_count"] == 3 and r.json()["material"]["ready"] is True

    r = upload(client, course, fixtures_dir / "three-pages.pdf")
    assert r.status_code == 409
    assert r.json() == {"error": ALREADY_IN_COURSE, "file": "three-pages.pdf", "can_replace": True}

    r = upload(client, course, fixtures_dir / "image-only.pdf")
    assert r.status_code == 422 and r.json() == {"error": NO_TEXT, "file": "image-only.pdf"}

    txt = tmp_path / "notes.txt"
    txt.write_text("plain notes")
    assert upload(client, course, txt).status_code == 422

    assert [m["name"] for m in client.get(f"/api/courses/{course}/materials").json()] == ["three-pages.pdf"]


def test_N18_api_import_with_runtime_down_gives_fr15_steps_and_lists_nothing(settings, store, fixtures_dir):
    # Oracle: FR-15 (message with steps when the runtime is not running) and QAS-04 (nothing lost or half-listed).
    client = TestClient(create_app(settings, gateway=FakeRuntimeGateway(available=False), store=store))
    course = client.post("/api/courses", json={"name": "CS 3354"}).json()["id"]
    r = upload(client, course, fixtures_dir / "three-pages.pdf")
    assert r.status_code == 503 and r.json()["steps"] == RUNTIME_HELP_STEPS
    assert client.get(f"/api/courses/{course}/materials").json() == []


def test_N19_api_uses_only_the_file_name_not_the_client_path(settings, store, fixtures_dir):
    # Oracle: R7 / ADR-01 consequences, "every request is validated": a path sent by the client is reduced to a name.
    client = TestClient(create_app(settings, gateway=FakeRuntimeGateway(), store=store))
    course = client.post("/api/courses", json={"name": "CS 3354"}).json()["id"]
    with open(fixtures_dir / "three-pages.pdf", "rb") as f:
        r = client.post(f"/api/courses/{course}/materials", files={"file": ("../../etc/Lecture 1.pdf", f)})
    assert r.status_code == 201 and r.json()["material"]["name"] == "Lecture 1.pdf"


def test_N20_import_cut_off_by_a_crash_is_cleared_at_next_start(settings, fixtures_dir):
    # Oracle: FR-05 ("close and reopen the application; the file is listed") and QAS-04 (nothing half-imported
    # is left): a material added but never marked ready, as a crash mid-import leaves it, is gone after a restart,
    # while a finished import stays listed and counted.
    from studywise.store import LocalStore
    first = LocalStore(settings.db_path)
    library = CourseLibrary(first)
    course = library.create_course("CS 3354").id
    MaterialIngestor(library, PassageIndex(first, FakeRuntimeGateway())).ingest(course, fixtures_dir / "three-pages.pdf")
    library.add_material(course, "Cut off.pdf", MaterialType.PDF, 40)  # the crash: never marked ready
    first.close()

    client = TestClient(create_app(settings, gateway=FakeRuntimeGateway(), store=LocalStore(settings.db_path)))
    assert client.get("/api/courses").json()[0]["material_count"] == 1
    assert [m["name"] for m in client.get(f"/api/courses/{course}/materials").json()] == ["three-pages.pdf"]
