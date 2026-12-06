"""Quiz routes in LocalApi (UC-03 steps 6 to 10 through the API the UI uses; FR-10, FR-13, FR-14).

Each test names the requirement or scenario row its expected result comes from. QuizService itself is tested in
test_quiz_service.py (Nandhan); these tests check what the API hands the student, and when.
"""

import json

import pytest
from fastapi.testclient import TestClient

from fakes import FakeRuntimeGateway
from studywise.api import create_app
from studywise.domain import MaterialType
from studywise.ingest import PageText
from studywise.passage_index import PassageIndex
from studywise.store import CourseLibrary


def raw_question(n, correct=1, source=1):
    return {"question": f"Question {n}: which statement about coupling is true?",
            "options": [f"Q{n} option A", f"Q{n} option B", f"Q{n} option C", f"Q{n} option D"],
            "correct_index": correct, "source": source}


@pytest.fixture
def quiz_env(settings, store):
    """CS 3354 with one ready material of two pages; the model will return the queued questions."""
    gateway = FakeRuntimeGateway()
    library = CourseLibrary(store)
    course = library.create_course("CS 3354").id
    m = library.add_material(course, "Lecture 5.pdf", MaterialType.PDF, 2)
    PassageIndex(store, gateway).add_passages(m.id, [PageText(1, "Coupling is dependence between modules."),
                                                     PageText(2, "Cohesion keeps one job per module.")])
    library.mark_ready(m.id)
    client = TestClient(create_app(settings, gateway=gateway, store=store))
    return {"client": client, "gateway": gateway, "course": course, "material": m.id}


def make_quiz(env, n):
    env["gateway"].queue(json.dumps([raw_question(i, correct=i % 4, source=1 + i % 2) for i in range(1, n + 1)]))
    r = env["client"].post(f"/api/courses/{env['course']}/quizzes", json={"material_ids": [env["material"]], "count": n})
    assert r.status_code == 201, r.text
    return r.json()


def test_Z1_new_quiz_shows_options_but_not_the_answers(quiz_env):
    # Oracle: UC-03 step (6), "shows that many questions, each with four options"; the correct option and its source
    # are shown at step (10), after submitting (row 10c), so they are not in the quiz the student is answering.
    quiz = make_quiz(quiz_env, 3)
    assert quiz["requested_count"] == 3 and quiz["submitted"] is False and len(quiz["questions"]) == 3
    for q in quiz["questions"]:
        assert len(q["options"]) == 4 and "citation" not in q
        assert all("is_correct" not in o for o in q["options"])


def test_Z2_submit_returns_score_and_every_correct_option_with_its_source(quiz_env):
    # Oracle: FR-13 ("report the number of correct answers out of the total") and FR-14 acceptance ("every question
    # shows the correct option plus a citation"); row 10c.
    quiz = make_quiz(quiz_env, 4)
    client = quiz_env["client"]
    # Answer question 1 and 2 correctly (correct_index = n % 4), question 3 wrongly, question 4 not at all (A8).
    for q, pick in zip(quiz["questions"][:3], [1, 2, 0]):
        client.post(f"/api/quizzes/{quiz['id']}/choices", json={"question_id": q["id"], "option_id": q["options"][pick]["id"]})
    body = client.post(f"/api/quizzes/{quiz['id']}/submit").json()
    assert (body["number_correct"], body["total"], body["submitted"]) == (2, 4, True)
    for q in body["questions"]:
        assert sum(o["is_correct"] for o in q["options"]) == 1
        assert q["citation"]["material_name"] == "Lecture 5.pdf" and q["citation"]["page"] in (1, 2)
    assert [o["is_chosen"] for o in body["questions"][2]["options"]] == [True, False, False, False]
    assert not any(o["is_chosen"] for o in body["questions"][3]["options"])


def test_Z3_get_quiz_reveals_answers_only_after_submitting(quiz_env):
    # Oracle: row 10c / FR-14 (answers with sources after submitting) and UC-03 step (8) ("marks the chosen option"):
    # before submitting, the chosen option is shown but not the correct one.
    quiz = make_quiz(quiz_env, 2)
    client = quiz_env["client"]
    first = quiz["questions"][0]
    client.post(f"/api/quizzes/{quiz['id']}/choices", json={"question_id": first["id"], "option_id": first["options"][1]["id"]})

    before = client.get(f"/api/quizzes/{quiz['id']}").json()
    assert before["submitted"] is False and "number_correct" not in before
    assert [o["is_chosen"] for o in before["questions"][0]["options"]] == [False, True, False, False]
    assert "is_correct" not in before["questions"][0]["options"][0] and "citation" not in before["questions"][0]

    client.post(f"/api/quizzes/{quiz['id']}/submit")
    after = client.get(f"/api/quizzes/{quiz['id']}").json()
    assert after["submitted"] is True and (after["number_correct"], after["total"]) == (1, 2)
    assert "citation" in after["questions"][0] and "is_correct" in after["questions"][0]["options"][0]


def test_Z4_unknown_quiz_and_second_submit_give_a_message(quiz_env):
    # Oracle: ADR-01 consequences / R7, "every request is validated": a bad id or a repeated submit is a 400 with a
    # message the UI shows, not a crash.
    client = quiz_env["client"]
    r = client.get("/api/quizzes/999")
    assert r.status_code == 400 and r.json()["error"]
    quiz = make_quiz(quiz_env, 1)
    client.post(f"/api/quizzes/{quiz['id']}/submit")
    r = client.post(f"/api/quizzes/{quiz['id']}/submit")
    assert r.status_code == 400 and r.json()["error"]


@pytest.mark.parametrize("count, status", [(0, 400), (1, 201), (20, 201), (21, 400)])
def test_Z5_count_limits_through_the_api(quiz_env, count, status):
    # Oracle: FR-10, "between 1 and 20 questions"; UC-03 A4 shows the allowed range (400 with the message).
    if status == 201:
        # Enough identical 5-question replies for any count: QuizService asks QUESTIONS_PER_CALL (5) per call, so 20
        # questions take 4 calls; the repeats are dropped as duplicates, so it retries with up to 4 more. If
        # QUESTIONS_PER_CALL changes, this count may need to change too.
        quiz_env["gateway"].queue(*[json.dumps([raw_question(i) for i in range(1, 6)])] * 8)
    r = quiz_env["client"].post(f"/api/courses/{quiz_env['course']}/quizzes",
                                json={"material_ids": [quiz_env["material"]], "count": count})
    assert r.status_code == status
    if status == 400:
        assert "1" in r.json()["error"] and "20" in r.json()["error"]
