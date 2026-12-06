"""End-to-end through LocalApi, the way StudyUI uses it: create a course, import a PDF, ask, take a quiz.

Every component is the real one (CourseLibrary, MaterialIngestor, PassageIndex, AnswerService, QuizService, LocalApi)
except the model, which is FakeRuntimeGateway (bag-of-words embeddings, scripted replies), so no Ollama is needed.
Each test names the requirement, use case or quality scenario its expected result comes from.
The real-runtime run of the same flow is written up in docs/p3/notes-smoke-test.md.
"""

import json

import pytest
from fastapi.testclient import TestClient

from fakes import FakeRuntimeGateway
from pdf_factory import write_pdf
from studywise.answer_service import NO_MATERIAL_MESSAGE
from studywise.api import create_app
from studywise.runtime_gateway import RUNTIME_HELP_STEPS
from studywise.store import LocalStore

# Shares most of its words with page 1 of tests/fixtures/three-pages.pdf ("Coupling measures how much one module
# depends on another"), so the fake embedding scores it above the 0.55 gate (0.67), and page 1 ranks first.
ON_TOPIC = "How much does one module depend on another module in coupling?"

# FR-09 acceptance test: five off-topic questions (the first is the one P1 gives as its example).
OFF_TOPIC = ["Who won the 2022 World Cup?", "What is the capital of France?", "How do I bake sourdough bread?",
             "Explain how a TCP handshake works", "What is the boiling point of water?"]


def upload(client, course_id, path):
    with open(path, "rb") as f:
        return client.post(f"/api/courses/{course_id}/materials", files={"file": (path.name, f)})


@pytest.fixture
def app_env(settings, fixtures_dir):
    """A running app on a real database file, with CS 3354 holding the three-page fixture."""
    gateway = FakeRuntimeGateway()
    store = LocalStore(settings.db_path)
    client = TestClient(create_app(settings, gateway=gateway, store=store))
    course = client.post("/api/courses", json={"name": "CS 3354"}).json()["id"]
    r = upload(client, course, fixtures_dir / "three-pages.pdf")
    assert r.status_code == 201, r.text
    yield {"client": client, "gateway": gateway, "course": course, "material": r.json()["material"],
           "store": store, "settings": settings}
    store.close()


def test_E1_import_then_ask_gives_a_cited_answer(app_env):
    # Oracle: UC-01 step (6) then UC-02 step (4): the imported file is listed ready with its pages, and the answer
    # shows "the material name and the page" of the passage used (FR-08), built from that passage (FR-07).
    client, gateway, course = app_env["client"], app_env["gateway"], app_env["course"]
    assert client.get("/api/courses").json() == [{"id": course, "name": "CS 3354", "material_count": 1}]
    assert (app_env["material"]["page_count"], app_env["material"]["ready"]) == (3, True)

    gateway.queue("YES", "Coupling measures how much one module depends on another [1].")
    body = client.post(f"/api/courses/{course}/ask", json={"question": ON_TOPIC}).json()
    assert body["no_material"] is False
    assert body["text"] == "Coupling measures how much one module depends on another [1]."
    assert [(c["material_name"], c["page"]) for c in body["citations"]] == [("three-pages.pdf", 1)]
    # The passage the model was given is page 1's text, numbered [1] with its file and page (row 4c).
    assert "[1] (three-pages.pdf, page 1)\nCoupling and cohesion" in gateway.prompts[-1]


def test_E2_five_off_topic_questions_all_get_the_no_material_statement(app_env):
    # Oracle: FR-09 acceptance test, "Ask 5 off-topic questions ... in a CS 3354 course; all 5 return the
    # no-material message"; ADR-06 (a): refused at the gate, so the model is never called.
    client, gateway, course = app_env["client"], app_env["gateway"], app_env["course"]
    for q in OFF_TOPIC:
        body = client.post(f"/api/courses/{course}/ask", json={"question": q}).json()
        assert (body["no_material"], body["text"], body["citations"]) == (True, NO_MATERIAL_MESSAGE, []), q
    assert gateway.prompts == []


def test_E3_another_courses_material_is_never_used(app_env, tmp_path):
    # Oracle: FR-07 acceptance test, "every cited source belongs to the selected course": the coupling page is in
    # CS 3354 only, so the same question in History finds nothing to answer from.
    client, gateway = app_env["client"], app_env["gateway"]
    history = client.post("/api/courses", json={"name": "History 1301"}).json()["id"]
    assert upload(client, history, write_pdf(tmp_path / "Civil War.pdf", ["Gettysburg was fought in July 1863."])).status_code == 201
    body = client.post(f"/api/courses/{history}/ask", json={"question": ON_TOPIC}).json()
    assert body["no_material"] is True and gateway.prompts == []


def test_E4_quiz_from_the_imported_file_scores_and_shows_sources(app_env):
    # Oracle: UC-03 steps (5) to (10): FR-10 (4 options, one correct), FR-12 (questions cite the chosen file),
    # FR-13 (score out of total) and FR-14 (each correct option with its file and page after submitting).
    client, gateway, course, material = app_env["client"], app_env["gateway"], app_env["course"], app_env["material"]
    raw = [{"question": f"Question {n}?", "options": ["A", "B", "C", "D"], "correct_index": n - 1, "source": n}
           for n in (1, 2, 3)]
    gateway.queue(json.dumps(raw))
    quiz = client.post(f"/api/courses/{course}/quizzes", json={"material_ids": [material["id"]], "count": 3}).json()
    assert [len(q["options"]) for q in quiz["questions"]] == [4, 4, 4]

    for q in quiz["questions"]:  # always choose option A: right for question 1 only
        client.post(f"/api/quizzes/{quiz['id']}/choices", json={"question_id": q["id"], "option_id": q["options"][0]["id"]})
    result = client.post(f"/api/quizzes/{quiz['id']}/submit").json()
    assert (result["number_correct"], result["total"]) == (1, 3)
    assert [[o["is_correct"] for o in q["options"]].index(True) for q in result["questions"]] == [0, 1, 2]
    assert {q["citation"]["material_name"] for q in result["questions"]} == {"three-pages.pdf"}
    assert sorted(q["citation"]["page"] for q in result["questions"]) == [1, 2, 3]


def test_E5_everything_is_still_there_after_a_restart(app_env):
    # Oracle: FR-05 acceptance test, "Import a file, close and reopen the application; the file is listed and
    # questions about it are answered without re-importing."
    settings = app_env["settings"]
    app_env["store"].close()
    gateway = FakeRuntimeGateway()
    store = LocalStore(settings.db_path)
    try:
        client = TestClient(create_app(settings, gateway=gateway, store=store))
        assert [m["name"] for m in client.get(f"/api/courses/{app_env['course']}/materials").json()] == ["three-pages.pdf"]
        gateway.queue("YES", "Coupling is dependence between modules [1].")
        body = client.post(f"/api/courses/{app_env['course']}/ask", json={"question": ON_TOPIC}).json()
        assert body["no_material"] is False and body["citations"][0]["page"] == 1
        assert gateway.embed_calls == 1  # the question only; nothing was re-imported
    finally:
        store.close()
        app_env["store"] = LocalStore(settings.db_path)  # so the fixture's close() has something to close


def test_E6_runtime_stops_then_restarts_and_the_same_question_succeeds(app_env):
    # Oracle: QAS-04: the student is told the runtime is not running, with the steps; 0 materials lost; "the same
    # question succeeds once the runtime is restarted".
    client, gateway, course = app_env["client"], app_env["gateway"], app_env["course"]
    gateway.available = False
    down = client.post(f"/api/courses/{course}/ask", json={"question": ON_TOPIC})
    assert down.status_code == 503 and down.json()["steps"] == RUNTIME_HELP_STEPS
    assert client.get("/api/runtime-status").json()["available"] is False
    assert len(client.get(f"/api/courses/{course}/materials").json()) == 1

    gateway.available = True
    gateway.queue("YES", "Coupling is dependence between modules [1].")
    assert client.post(f"/api/courses/{course}/ask", json={"question": ON_TOPIC}).json()["no_material"] is False
