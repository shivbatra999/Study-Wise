"""Tests for FR-06 (remove_material) and FR_17 (save_quiz_record, list_quiz_records).

Owner: Pranab Neupane
Each test names the requirement or decision its expected results come from.
All test pdfs are build in code with pdf_factory.write_pdf (no lecture slides used).
"""

import json
from datetime import datetime

import pytest
from fastapi.testclient import TestClient

import pytest
from fastapi.testclient import TestClient

from fakes import FakeRuntimeGateway
from pdf_factory import write_pdf
from studywise.answer_service import NO_MATERIAL_MESSAGE
from studywise.api import create_app
from studywise.domain import QuizResult
from studywise.ingest import MaterialIngestor
from studywise.passage_index import PassageIndex
from studywise.store import CourseLibrary, LocalStore


def _upload(client, course_id, path):
    with open(path, "rb") as f:
        return client.post(f"/api/courses/{course_id}/materials", files={"file": (path.name,f)})

# --- FR-06: Remove a material ---
def test_F1_remove_material_deletes_row_and_cascades_passages(store, gateway, tmp_path):
    # Oracle: FR-06, deleting a material removes it from the course and cascade-deletes its passages
    # while leaving other materials in the same course untouched.
    library = CourseLibrary(store)
    ingestor = MaterialIngestor(library, PassageIndex(store, gateway))
    course = library.create_course("CS 3354")

    m1 = ingestor.ingest(course.id, write_pdf(tmp_path / "Coupling.pdf", ["Coupling measures module dependence."])).material
    m2 = ingestor.ingest(course.id, write_pdf(tmp_path / "Cohesion.pdf", ["Cohesion keeps one job per module."])).material

    library.remove_material(m1.id)

    assert [m.id for m in library.list_materials(course.id)] == [m2.id]
    assert store.conn.execute("SELECT COUNT(*) FROM passage WHERE material_id = ?", (m1.id,)).fetchone()[0] == 0
    assert store.conn.execute("SELECT COUNT(*) FROM passage WHERE material_id = ?", (m2.id,)).fetchone()[0] == 1


def test_F2_removed_material_question_gets_no_material(settings, store, tmp_path):
    # Oracle: FR-06 acceptance test, "remove a material, then a question only it answers gets 'no material'".
    gateway = FakeRuntimeGateway()
    client = TestClient(create_app(settings, gateway=gateway, store=store))
    course = client.post("/api/courses", json={"name": "CS 3354"}).json()["id"]

    coupling_pdf = write_pdf(tmp_path / "Coupling.pdf", ["Coupling measures how much one module depends on another."])
    history_pdf = write_pdf(tmp_path / "History.pdf", ["Gettysburg was fought in July 1863 during the Civil War."])
    m_coupling = _upload(client, course, coupling_pdf).json()["material"]
    assert _upload(client, course, history_pdf).status_code == 201

    question = "How much does one module depend on another in coupling?"
    gateway.queue("YES", "Coupling measures how much one module depends on another [1].")
    before = client.post(f"/api/courses/{course}/ask", json={"question": question}).json()
    assert before["no_material"] is False

    removed = client.delete(f"/api/materials/{m_coupling['id']}")
    assert removed.status_code == 204

    gateway.prompts.clear()
    after = client.post(f"/api/courses/{course}/ask", json={"question": question}).json()
    assert (after["no_material"], after["text"], after["citations"]) == (True, NO_MATERIAL_MESSAGE, [])
    assert gateway.prompts == []


def test_F3_remove_unknown_material_raises_value_error_and_api_returns_400(settings, store, gateway):
    # Oracle: FR-06 / api.py error mapping, an unknown material id raises ValueError so the app shows a clear 400 error.
    library = CourseLibrary(store)
    with pytest.raises(ValueError, match="999"):
        library.remove_material(999)

    client = TestClient(create_app(settings, gateway=gateway, store=store))
    r = client.delete("/api/materials/999")
    assert r.status_code == 400 and "999" in r.json()["error"]

# --- FR-17: Save and list quiz history ---
def test_F4_save_and_list_quiz_records_newest_first_per_course(store):
    # Oracle: FR-17, save_quiz_record returns the new id with an ISO taken_at timestamp, and
    # list_quiz_records returns only that course's past quizzes newest first with taken_at, number_correct, total.
    library = CourseLibrary(store)
    se = library.create_course("CS 3354")
    hist = library.create_course("History 1301")

    first_id = library.save_quiz_record(se.id, QuizResult(number_correct=2, total=5), '{"attempt": 1}')
    second_id = library.save_quiz_record(se.id, QuizResult(number_correct=4, total=5), '{"attempt": 2}')
    library.save_quiz_record(hist.id, QuizResult(number_correct=1, total=3), '{"attempt": 1}')

    assert isinstance(first_id, int) and isinstance(second_id, int) and second_id > first_id

    se_records = library.list_quiz_records(se.id)
    assert [(r["number_correct"], r["total"]) for r in se_records] == [(4, 5), (2, 5)]
    for r in se_records:
        assert set(r.keys()) == {"taken_at", "number_correct", "total"}
        assert datetime.fromisoformat(r["taken_at"])

    assert [(r["number_correct"], r["total"]) for r in library.list_quiz_records(hist.id)] == [(1, 3)]
    assert library.list_quiz_records(library.create_course("Empty").id) == []


def test_F5_saved_quiz_survives_reopening_database(tmp_path):
    # Oracle: FR-17 and FR-05 acceptance test, "save a quiz, reopen the database, and it's still listed".
    db_path = tmp_path / "studywise.db"
    first = LocalStore(db_path)
    lib = CourseLibrary(first)
    course = lib.create_course("CS 3354")
    saved_id = lib.save_quiz_record(course.id, QuizResult(number_correct=3, total=4), '{"questions": []}')
    first.close()

    reopened = LocalStore(db_path)
    try:
        lib2 = CourseLibrary(reopened)
        records = lib2.list_quiz_records(course.id)
        assert len(records) == 1
        assert (records[0]["number_correct"], records[0]["total"]) == (3, 4)
        assert datetime.fromisoformat(records[0]["taken_at"])
        raw = reopened.conn.execute("SELECT detail_json FROM quiz_record WHERE id = ?", (saved_id,)).fetchone()
        assert raw["detail_json"] == '{"questions": []}'
    finally:
        reopened.close()


def test_F6_quiz_record_for_unknown_course_rejected(store):
    # Oracle: FR-17 / ADR-01, saving or listing quiz records for a nonexistent course raises ValueError.
    library = CourseLibrary(store)
    with pytest.raises(ValueError, match="999"):
        library.save_quiz_record(999, QuizResult(number_correct=1, total=1), "{}")
    with pytest.raises(ValueError, match="999"):
        library.list_quiz_records(999)


def test_F7_api_submitted_quiz_appears_in_quiz_history(settings, store, tmp_path):
    # Oracle: FR-17 through LocalApi (UC-03 submit -> GET /api/courses/{id}/quiz-history):
    # submitting a quiz persists it and returns it in the course's Past quizzes list.
    gateway = FakeRuntimeGateway()
    client = TestClient(create_app(settings, gateway=gateway, store=store))
    course = client.post("/api/courses", json={"name": "CS 3354"}).json()["id"]

    pdf = write_pdf(tmp_path / "Notes.pdf", [
        "Coupling measures dependence between modules.",
        "Cohesion measures how closely related a module's duties are.",
        "Use cases describe an actor's goal.",
    ])
    material_id = _upload(client, course, pdf).json()["material"]["id"]

    raw = [{"question": f"Question {n}?", "options": ["A", "B", "C", "D"], "correct_index": 0, "source": n}
           for n in (1, 2, 3)]
    gateway.queue(json.dumps(raw))
    quiz = client.post(f"/api/courses/{course}/quizzes", json={"material_ids": [material_id], "count": 3}).json()

    for q in quiz["questions"][:2]:  # answer 2 of 3 correctly
        client.post(f"/api/quizzes/{quiz['id']}/choices", json={"question_id": q["id"], "option_id": q["options"][0]["id"]})
    assert client.post(f"/api/quizzes/{quiz['id']}/submit").status_code == 200

    history = client.get(f"/api/courses/{course}/quiz-history")
    assert history.status_code == 200
    records = history.json()
    assert len(records) == 1
    assert (records[0]["number_correct"], records[0]["total"]) == (2, 3)
    assert datetime.fromisoformat(records[0]["taken_at"])