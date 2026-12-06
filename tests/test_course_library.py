"""CourseLibrary tests: courses and materials (FR-04, FR-05, UC-01, UC step (0) and (2)).

Each test names the requirement, use-case step or decision its expected result comes from.
"""

import pytest
from fastapi.testclient import TestClient

from studywise.api import create_app
from studywise.domain import MaterialType
from studywise.store import CourseLibrary, LocalStore


@pytest.fixture
def library(store):
    return CourseLibrary(store)


# --- FR-04: create a course ------------------------------------------------------------

def test_L1_created_course_appears_in_the_list(library):
    # Oracle: FR-04 acceptance test, "Create course CS 4349; it appears in the course list."
    course = library.create_course("CS 4349")
    assert [(c.id, c.name) for c in library.list_courses()] == [(course.id, "CS 4349")]


@pytest.mark.parametrize("blank", ["", "   ", "\t\n"])
def test_L2_blank_course_name_rejected(library, blank):
    # Oracle: FR-04, "a course with a name of their choice": no name means no course (create_course contract).
    with pytest.raises(ValueError):
        library.create_course(blank)
    assert library.list_courses() == []


def test_L3_one_character_name_is_accepted(library):
    # Oracle: FR-04, any name of the student's choice; one character is the smallest non-blank name (boundary of L2).
    assert library.create_course("A").name == "A"


def test_L4_duplicate_course_name_rejected_ignoring_case(library):
    # Oracle: UC step (0), courses are told apart by name, so two courses may not share one;
    # "cs 3354" would be indistinguishable from "CS 3354" in the list.
    library.create_course("CS 3354")
    for dup in ("CS 3354", "cs 3354", "  CS 3354  "):
        with pytest.raises(ValueError, match="already exists"):
            library.create_course(dup)
    assert len(library.list_courses()) == 1


def test_L5_surrounding_spaces_are_dropped(library):
    # Oracle: FR-04, the name the student chose; spaces typed around it are not part of the name.
    assert library.create_course("  History 1301 ").name == "History 1301"


# --- UC step (0): courses with their material counts ----------------------------------------

def test_L6_list_courses_shows_material_counts(library):
    # Oracle: UC-01/02/03 step (0), "shows the student's courses, each with its name and number of materials".
    se = library.create_course("CS 3354")
    library.create_course("History")
    library.add_material(se.id, "Lecture 5.pdf", MaterialType.PDF, 30)
    library.add_material(se.id, "Lecture 6.pdf", MaterialType.PDF, 12)
    assert {c.name: c.material_count for c in library.list_courses()} == {"CS 3354": 2, "History": 0}


def test_L7_courses_listed_in_name_order(library):
    # Oracle: UC step (0) shows the courses by name; alphabetical (ignoring case) lets the student find one.
    for name in ("history", "CS 3354", "Biology"):
        library.create_course(name)
    assert [c.name for c in library.list_courses()] == ["Biology", "CS 3354", "history"]


# --- UC-01: add a material, then mark it ready ----------------------------------------------

def test_L8_new_material_is_not_ready_until_marked(library):
    # Oracle: UC-01 step (6), the material is shown "with its number of pages" and then "marked ready for
    # questions": ready only after its passages are stored (MaterialIngestor calls mark_ready last).
    course = library.create_course("CS 3354")
    m = library.add_material(course.id, "Lecture 5.pdf", MaterialType.PDF, 30)
    assert (m.name, m.type, m.page_count, m.ready) == ("Lecture 5.pdf", MaterialType.PDF, 30, False)
    library.mark_ready(m.id)
    assert library.list_materials(course.id)[0].ready is True


def test_L9_material_for_unknown_course_rejected(library):
    # Oracle: FR-01, a file is imported "into a course the student chooses": the course must exist.
    with pytest.raises(ValueError):
        library.add_material(999, "Lecture 5.pdf", MaterialType.PDF, 3)


def test_L10_page_count_zero_rejected_one_accepted(library):
    # Oracle: FR-03, a file with no extractable text is not listed; a listed material has at least one page.
    course = library.create_course("CS 3354")
    with pytest.raises(ValueError):
        library.add_material(course.id, "Empty.pdf", MaterialType.PDF, 0)
    assert library.add_material(course.id, "One.pdf", MaterialType.PDF, 1).page_count == 1


def test_L11_only_pdf_and_pptx_types_accepted(library):
    # Oracle: FR-01 and FR-02 name the two importable types; UC-01 step (4) shows only "PDF and PowerPoint files".
    course = library.create_course("CS 3354")
    library.add_material(course.id, "Deck.pptx", "pptx", 40)
    with pytest.raises(ValueError):
        library.add_material(course.id, "Notes.docx", "docx", 2)


def test_L12_same_name_twice_in_one_course_rejected_but_allowed_in_another(library):
    # Oracle: UC-01 A4 / FR-18, a file "whose name matches a material already in the course" is not silently
    # added twice; the match is within one course, so another course may hold a file with the same name.
    se = library.create_course("CS 3354")
    other = library.create_course("CS 4349")
    library.add_material(se.id, "Lecture 5.pdf", MaterialType.PDF, 30)
    with pytest.raises(ValueError, match="already in this course"):
        library.add_material(se.id, "Lecture 5.pdf", MaterialType.PDF, 30)
    assert library.add_material(other.id, "Lecture 5.pdf", MaterialType.PDF, 30).course_id == other.id


def test_L13_mark_ready_unknown_material_rejected(library):
    # Oracle: UC-01 step (6) marks a material that was listed; an unknown id is a caller error, not a silent no-op.
    with pytest.raises(ValueError):
        library.mark_ready(12345)


# --- UC step (2): a course's materials --------------------------------------------------------

def test_L14_list_materials_shows_only_that_course_with_page_counts(library):
    # Oracle: UC step (2), "shows the course's materials, each with its name and number of pages or slides";
    # FR-07, materials of one course are kept apart from another's.
    se = library.create_course("CS 3354")
    hist = library.create_course("History")
    library.add_material(se.id, "Lecture 6.pdf", MaterialType.PDF, 12)
    library.add_material(se.id, "Deck.pptx", MaterialType.PPTX, 40)
    library.add_material(hist.id, "Civil War.pdf", MaterialType.PDF, 8)
    assert [(m.name, m.page_count) for m in library.list_materials(se.id)] == [("Deck.pptx", 40),
                                                                                ("Lecture 6.pdf", 12)]
    assert library.list_materials(library.create_course("Empty").id) == []


def test_L15_list_materials_of_unknown_course_rejected(library):
    # Oracle: UC step (1)-(2), the student selects one of their courses; an id that is not a course is an error.
    with pytest.raises(ValueError):
        library.list_materials(999)


def test_L16_find_material_by_name(library):
    # Oracle: FR-18, "a file whose name matches a material already in the course": found only in that course.
    se = library.create_course("CS 3354")
    hist = library.create_course("History")
    m = library.add_material(se.id, "Lecture 5.pdf", MaterialType.PDF, 30)
    assert library.find_material_by_name(se.id, "Lecture 5.pdf").id == m.id
    assert library.find_material_by_name(se.id, "Lecture 6.pdf") is None
    assert library.find_material_by_name(hist.id, "Lecture 5.pdf") is None


def test_L17_discard_unfinished_removes_only_a_material_not_yet_ready(library):
    # Oracle: UC-01 postcondition, only an imported material is listed: a failed import leaves nothing behind,
    # while a ready material is removed only through FR-06 (Pranab), never by this clean-up.
    course = library.create_course("CS 3354")
    half = library.add_material(course.id, "Half.pdf", MaterialType.PDF, 3)
    done = library.add_material(course.id, "Done.pdf", MaterialType.PDF, 3)
    library.mark_ready(done.id)
    library.discard_unfinished_material(half.id)
    library.discard_unfinished_material(done.id)
    assert [m.name for m in library.list_materials(course.id)] == ["Done.pdf"]


def test_L22_replace_material_swaps_old_for_new_in_one_step(library):
    # Oracle: FR-18 acceptance, "after confirming, the course lists one 'Lecture 5.pdf'"; FR-06, the old material's
    # passages are no longer used (cascade); QAS-04 "0 materials lost": if the swap cannot complete, nothing changes.
    course = library.create_course("CS 3354")
    old = library.add_material(course.id, "Lecture 5.pdf", MaterialType.PDF, 30)
    library.mark_ready(old.id)
    library.db.execute("INSERT INTO passage (material_id, page, text) VALUES (?, 1, 'old page')", (old.id,))
    other = library.add_material(course.id, "Lecture 6.pdf", MaterialType.PDF, 9)
    library.mark_ready(other.id)
    new = library.add_material(course.id, "importing/Lecture 5.pdf", MaterialType.PDF, 32)

    # A swap that would clash with another material's name is rolled back as a whole: the old row is NOT deleted.
    with pytest.raises(ValueError, match="already in this course"):
        library.replace_material(old.id, new.id, "Lecture 6.pdf")
    assert {m.name: m.ready for m in library.list_materials(course.id)} == \
        {"Lecture 5.pdf": True, "Lecture 6.pdf": True, "importing/Lecture 5.pdf": False}

    library.replace_material(old.id, new.id, "Lecture 5.pdf")
    assert [(m.id, m.name, m.page_count, m.ready) for m in library.list_materials(course.id)] == \
        [(new.id, "Lecture 5.pdf", 32, True), (other.id, "Lecture 6.pdf", 9, True)]
    assert library.db.execute("SELECT COUNT(*) FROM passage WHERE material_id = ?", (old.id,)).fetchone()[0] == 0


def test_L23_replace_material_refuses_wrong_states(library):
    # Oracle: QAS-04 "0 materials lost": only a ready old material may be swapped out, only for an unfinished new
    # one; anything else (unknown ids, a ready "new" one) is refused and changes nothing.
    course = library.create_course("CS 3354")
    a = library.add_material(course.id, "A.pdf", MaterialType.PDF, 1)
    library.mark_ready(a.id)
    b = library.add_material(course.id, "B.pdf", MaterialType.PDF, 1)
    library.mark_ready(b.id)
    for old_id, new_id in ((a.id, b.id), (a.id, 999), (999, b.id)):
        with pytest.raises(ValueError):
            library.replace_material(old_id, new_id, "A.pdf")
    assert sorted(m.name for m in library.list_materials(course.id)) == ["A.pdf", "B.pdf"]


# --- FR-05: survives closing and reopening ---------------------------------------------------

def test_L18_courses_and_materials_survive_restart(tmp_path):
    # Oracle: FR-05 acceptance test, "Import a file, close and reopen the application; the file is listed".
    db = tmp_path / "studywise.db"
    first = LocalStore(db)
    lib = CourseLibrary(first)
    course = lib.create_course("CS 3354")
    m = lib.add_material(course.id, "Lecture 5.pdf", MaterialType.PDF, 30)
    lib.mark_ready(m.id)
    first.close()

    reopened = LocalStore(db)
    lib = CourseLibrary(reopened)
    assert [(c.name, c.material_count) for c in lib.list_courses()] == [("CS 3354", 1)]
    assert [(x.name, x.page_count, x.ready) for x in lib.list_materials(course.id)] == [("Lecture 5.pdf", 30, True)]
    reopened.close()


# --- Through LocalApi (ADR-01: every request validated; errors shown to the student) --------------

def test_L19_api_creates_and_lists_courses(settings, store, gateway):
    # Oracle: FR-04 acceptance test through the API the UI uses (StudyRequests, 6.3).
    client = TestClient(create_app(settings, gateway=gateway, store=store))
    created = client.post("/api/courses", json={"name": "CS 4349"})
    assert created.status_code == 201
    assert client.get("/api/courses").json() == [{"id": created.json()["id"], "name": "CS 4349",
                                                   "material_count": 0}]


def test_L20_api_rejects_blank_and_duplicate_names_with_a_message(settings, store, gateway):
    # Oracle: api.py error mapping, ValueError -> 400 with a message the UI shows; FR-04 rules above.
    client = TestClient(create_app(settings, gateway=gateway, store=store))
    client.post("/api/courses", json={"name": "CS 3354"})
    for name in ("  ", "cs 3354"):
        r = client.post("/api/courses", json={"name": name})
        assert r.status_code == 400 and r.json()["error"]


def test_L21_api_unknown_course_materials_is_400_not_500(settings, store, gateway):
    # Oracle: ADR-01 consequences / R7, "every request is validated": a bad id gives a message, not a crash.
    client = TestClient(create_app(settings, gateway=gateway, store=store))
    r = client.get("/api/courses/999/materials")
    assert r.status_code == 400 and "999" in r.json()["error"]
