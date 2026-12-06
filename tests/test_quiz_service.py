"""QuizService tests (UC-03). Each test names the requirement, decision or scenario row its expected result comes from.

The model is FakeRuntimeGateway: each test queues the exact reply the "model" gives and asserts on gateway.prompts.
Courses and materials are inserted with plain SQL against the store.py schema (CourseLibrary is built separately).
"""

import json

import pytest

from fakes import FakeRuntimeGateway
from studywise.ingest import PageText
from studywise.passage_index import PassageIndex
from studywise.quiz_service import (MAX_QUIZ_PASSAGES, QUESTIONS_PER_CALL, InvalidQuizRequest, QuizService,
                                    build_prompt, parse_questions)
from studywise.runtime_gateway import RuntimeUnavailable


class RecordingLibrary:
    """Stands in for CourseLibrary.save_quiz_record (Pranab, FR-17)."""

    def __init__(self):
        self.saved = []

    def save_quiz_record(self, course_id, result, detail_json):
        self.saved.append((course_id, result, json.loads(detail_json)))
        return len(self.saved)


class UnbuiltLibrary:
    def save_quiz_record(self, course_id, result, detail_json):
        raise NotImplementedError("Owner: Pranab - FR-17")


def q(n, source=1, correct=0):
    """One well-formed raw question in the quiz_checker.py format."""
    return {"question": f"Question {n}?", "options": [f"Q{n} option {i}" for i in range(4)],
            "correct_index": correct, "source": source}


def reply(*questions):
    return json.dumps(list(questions))


@pytest.fixture
def library():
    return RecordingLibrary()


@pytest.fixture
def setup(store, gateway, settings, library):
    """CS 3354 has two decks; History has one. Returns the service and ids."""
    db = store.conn
    se = db.execute("INSERT INTO course (name) VALUES ('CS 3354')").lastrowid
    hist = db.execute("INSERT INTO course (name) VALUES ('History')").lastrowid
    lec5 = db.execute("INSERT INTO material (course_id, name, type, page_count, ready) "
                      "VALUES (?, 'Lecture 5.pdf', 'pdf', 2, 1)", (se,)).lastrowid
    lec6 = db.execute("INSERT INTO material (course_id, name, type, page_count, ready) "
                      "VALUES (?, 'Lecture 6.pdf', 'pdf', 2, 1)", (se,)).lastrowid
    war = db.execute("INSERT INTO material (course_id, name, type, page_count, ready) "
                     "VALUES (?, 'Civil War.pdf', 'pdf', 1, 1)", (hist,)).lastrowid
    index = PassageIndex(store, gateway)
    index.add_passages(lec5, [PageText(1, "LECTURE-FIVE use cases name an actor and a goal"),
                              PageText(2, "LECTURE-FIVE alternate flows handle errors")])
    index.add_passages(lec6, [PageText(1, "LECTURE-SIX coupling between modules"),
                              PageText(2, "LECTURE-SIX cohesion within a module")])
    index.add_passages(war, [PageText(1, "CIVIL-WAR Gettysburg was fought in 1863")])
    service = QuizService(library, index, gateway, settings)
    return {"service": service, "se": se, "hist": hist, "lec5": lec5, "lec6": lec6, "war": war}


def make_quiz(setup, gateway, n, materials=None):
    # One scripted reply per runtime call: questions are asked for QUESTIONS_PER_CALL at a time.
    for start in range(1, n + 1, QUESTIONS_PER_CALL):
        gateway.queue(reply(*[q(i) for i in range(start, min(start + QUESTIONS_PER_CALL, n + 1))]))
    return setup["service"].create_quiz(setup["se"], materials or [setup["lec5"], setup["lec6"]], n)


# --- 6a: request checks ------------------------------------------------------------

@pytest.mark.parametrize("count", [0, 21, -1])
def test_Q1_count_outside_1_to_20_rejected_without_model_call(setup, gateway, count):
    # Oracle: FR-10, "a quiz of between 1 and 20 questions"; UC-03 A4 shows the allowed range. 0 and 21 are
    # the first values outside it.
    with pytest.raises(InvalidQuizRequest, match="1 and 20"):
        setup["service"].create_quiz(setup["se"], [setup["lec5"]], count)
    assert gateway.prompts == []


@pytest.mark.parametrize("count", [1, 20])
def test_Q2_count_at_1_and_20_accepted(setup, gateway, count):
    # Oracle: FR-10, 1 and 20 are inside "between 1 and 20" (the boundaries themselves).
    quiz = make_quiz(setup, gateway, count)
    assert len(quiz.questions) == count


@pytest.mark.parametrize("count", ["5", 5.0, True])
def test_Q3_count_that_is_not_a_whole_number_rejected(setup, count):
    # Oracle: FR-10, the count is a number of questions; UC-03 A4 rejects anything outside 1 to 20.
    with pytest.raises(InvalidQuizRequest):
        setup["service"].create_quiz(setup["se"], [setup["lec5"]], count)


def test_Q4_no_materials_chosen_rejected(setup, gateway):
    # Oracle: UC-03 A3, "The student chooses no materials. The system asks for at least one material."
    with pytest.raises(InvalidQuizRequest, match="at least one material"):
        setup["service"].create_quiz(setup["se"], [], 5)
    assert gateway.prompts == []


def test_Q5_materials_from_another_course_give_no_passages(setup, gateway):
    # Oracle: FR-12 / FR-07, a quiz draws only from the selected course's chosen materials; a History material id
    # passed with the CS 3354 course yields nothing to quiz on, and the model is not called.
    with pytest.raises(InvalidQuizRequest):
        setup["service"].create_quiz(setup["se"], [setup["war"]], 3)
    assert gateway.prompts == []


# --- 6b-6c: passages and prompt ------------------------------------------------------

def test_Q6_only_chosen_materials_reach_the_prompt(setup, gateway):
    # Oracle: FR-12, "Select only Lecture 5.pdf; every generated question cites Lecture 5.pdf", and row 6b.
    quiz = make_quiz(setup, gateway, 2, materials=[setup["lec5"]])
    prompt = gateway.prompts[0]
    assert "LECTURE-FIVE" in prompt
    assert "LECTURE-SIX" not in prompt and "CIVIL-WAR" not in prompt
    assert all(question.citation.material_name == "Lecture 5.pdf" for question in quiz.questions)


def test_Q7_prompt_numbers_passages_and_asks_for_the_count(setup, gateway):
    # Oracle: row 6c, "asks for that many questions, each with four options and one correct, from the passages",
    # and quiz_checker.py's format, where "source" is the 1-based number of a passage that was sent.
    make_quiz(setup, gateway, 3)
    prompt = gateway.prompts[0]
    assert "[1] (Lecture 5.pdf, page 1)" in prompt and "[4] (Lecture 6.pdf, page 2)" in prompt
    assert "[5]" not in prompt
    assert "exactly 3 questions" in prompt and "exactly 4 options" in prompt


def test_Q8_prompt_carries_at_most_the_passage_limit_spread_over_materials(store, gateway, settings, library):
    # Oracle: ADR-04 (3B model, small context) and row 6b (passages from all chosen materials): a 20-page selection
    # is sampled down to MAX_QUIZ_PASSAGES pages, starting at the first page and reaching the second material.
    db = store.conn
    c = db.execute("INSERT INTO course (name) VALUES ('C')").lastrowid
    a = db.execute("INSERT INTO material (course_id, name, type, page_count, ready) VALUES (?, 'A.pdf', 'pdf', 10, 1)",
                   (c,)).lastrowid
    b = db.execute("INSERT INTO material (course_id, name, type, page_count, ready) VALUES (?, 'B.pdf', 'pdf', 10, 1)",
                   (c,)).lastrowid
    index = PassageIndex(store, gateway)
    index.add_passages(a, [PageText(i, f"a page {i}") for i in range(1, 11)])
    index.add_passages(b, [PageText(i, f"b page {i}") for i in range(1, 11)])
    gateway.queue(reply(q(1)))
    QuizService(library, index, gateway, settings).create_quiz(c, [a, b], 1)
    prompt = gateway.prompts[0]
    assert f"[{MAX_QUIZ_PASSAGES}]" in prompt and f"[{MAX_QUIZ_PASSAGES + 1}]" not in prompt
    assert "(A.pdf, page 1)" in prompt and "(B.pdf," in prompt


def test_Q9_reply_with_text_around_the_json_is_still_read(setup, gateway):
    # Oracle: ADR-05, the runtime's output is checked before use, not discarded for its wrapping: a 3B model (ADR-04)
    # often adds prose around the JSON, and the questions inside still pass the checks.
    gateway.queue("Sure! Here are your questions:\n" + reply(q(1), q(2)) + "\nGood luck!")
    quiz = setup["service"].create_quiz(setup["se"], [setup["lec5"]], 2)
    assert [x.text for x in quiz.questions] == ["Question 1?", "Question 2?"]


@pytest.mark.parametrize("bad", ["not json at all", "[{broken", "[not, json]", "", "{} {"])
def test_Q10_unreadable_reply_counts_as_all_questions_failing(bad):
    # Oracle: ADR-05, runtime output is checked before use; unreadable output yields no questions.
    assert [x for x in parse_questions(bad) if x] == []


# --- 6d: check, regenerate once, drop ------------------------------------------------

def test_Q11_bad_question_regenerated_once(setup, gateway):
    # Oracle: ADR-05 (c), "failing questions are regenerated once"; row 6d. Question 2 has 3 options.
    bad = dict(q(2), options=["a", "b", "c"])
    gateway.queue(reply(q(1), bad, q(3)), reply(q(4)))
    quiz = setup["service"].create_quiz(setup["se"], [setup["lec5"]], 3)
    assert len(gateway.prompts) == 2
    assert "exactly 1 question." in gateway.prompts[1]  # asks only for the number that failed
    assert "Question 1?" in gateway.prompts[1]           # and not to repeat accepted ones
    assert [x.text for x in quiz.questions] == ["Question 1?", "Question 3?", "Question 4?"]


def test_Q12_still_failing_after_retry_is_dropped_and_count_kept(setup, gateway):
    # Oracle: ADR-05 (c), "then dropped and the student told the actual number"; UC-03 A7: requested_count keeps
    # what was asked so the UI can say 2 of 3.
    bad = dict(q(9), correct_index=4)
    gateway.queue(reply(q(1), q(2), bad), reply(dict(q(8), source=99)))
    quiz = setup["service"].create_quiz(setup["se"], [setup["lec5"]], 3)
    assert len(gateway.prompts) == 2  # exactly one retry, never more
    assert len(quiz.questions) == 2 and quiz.requested_count == 3


def test_Q13_unreadable_first_reply_retries_for_all(setup, gateway):
    # Oracle: ADR-05 (c), "failing questions are regenerated once": an unreadable reply means every question failed,
    # so the single retry asks for all of them.
    gateway.queue("I cannot help with that.", reply(q(1), q(2)))
    quiz = setup["service"].create_quiz(setup["se"], [setup["lec5"]], 2)
    assert "exactly 2 questions" in gateway.prompts[1]
    assert len(quiz.questions) == 2


def test_Q14_no_retry_when_every_question_passes(setup, gateway):
    # Oracle: ADR-05 (c) regenerates only failing questions; consequences note "extra time when regenerated".
    make_quiz(setup, gateway, 3)
    assert len(gateway.prompts) == 1


def test_Q15_extra_and_duplicate_questions_not_shown(setup, gateway):
    # Oracle: FR-10, "10 questions appear" for 10 requested: never more than asked, and a repeated question is one
    # question (the retry fills the gap).
    gateway.queue(reply(q(1), q(1), q(2)), reply(q(3), q(4)))
    quiz = setup["service"].create_quiz(setup["se"], [setup["lec5"]], 3)
    assert [x.text for x in quiz.questions] == ["Question 1?", "Question 2?", "Question 3?"]


def test_Q16_blank_question_text_is_rejected(setup, gateway):
    # Oracle: ADR-05, a question the student cannot read is not shown (quiz_checker lists "question text not blank").
    gateway.queue(reply(dict(q(1), question="   ")), reply(q(2)))
    quiz = setup["service"].create_quiz(setup["se"], [setup["lec5"]], 1)
    assert [x.text for x in quiz.questions] == ["Question 2?"]


def test_Q17_runtime_down_propagates(setup):
    # Oracle: UC-03 A6, "as UC-02 A5 (FR-15)": the API, not QuizService, turns this into the fix-it message.
    setup["service"].gateway = FakeRuntimeGateway(available=False)
    with pytest.raises(RuntimeUnavailable):
        setup["service"].create_quiz(setup["se"], [setup["lec5"]], 2)


# --- 6e-6f: the quiz shown -------------------------------------------------------------

def test_Q18_every_question_has_four_options_one_correct_and_a_citation(setup, gateway):
    # Oracle: FR-10 acceptance, "10 questions appear, each with 4 options of which exactly one is marked correct",
    # and FR-14, "the correct answer with its source file and page".
    quiz = make_quiz(setup, gateway, 10)
    assert len(quiz.questions) == 10
    for question in quiz.questions:
        assert len(question.options) == 4
        assert sum(o.is_correct for o in question.options) == 1
        assert question.citation.material_name and question.citation.page >= 1


def test_Q19_citation_names_the_passage_the_question_came_from(setup, gateway):
    # Oracle: FR-14 / ADR-05, the citation is the passage named by "source" among those sent. Passage [4] in the
    # prompt is Lecture 6.pdf page 2 (prompt order is material then page).
    gateway.queue(reply(q(1, source=4, correct=2)))
    quiz = setup["service"].create_quiz(setup["se"], [setup["lec5"], setup["lec6"]], 1)
    question = quiz.questions[0]
    assert (question.citation.material_name, question.citation.page) == ("Lecture 6.pdf", 2)
    assert [o.is_correct for o in question.options] == [False, False, True, False]


def test_Q20_question_and_option_ids_unique_within_a_quiz(setup, gateway):
    # Oracle: UC-03 step 7/8, a choice names one question and one option, so ids must not collide.
    quiz = make_quiz(setup, gateway, 3)
    assert len({x.id for x in quiz.questions}) == 3
    assert len({o.id for x in quiz.questions for o in x.options}) == 12


# --- 7-8: choosing ---------------------------------------------------------------------

def test_Q21_later_choice_replaces_earlier(setup, gateway):
    # Oracle: row 8 records "the option as chosen"; UC-03 step 7: one option per question.
    quiz = make_quiz(setup, gateway, 1)
    question = quiz.questions[0]
    setup["service"].choose(quiz.id, question.id, question.options[0].id)
    setup["service"].choose(quiz.id, question.id, question.options[3].id)
    assert [o.is_chosen for o in question.options] == [False, False, False, True]


@pytest.mark.parametrize("which", ["quiz", "question", "option"])
def test_Q22_unknown_quiz_question_or_option_rejected(setup, gateway, which):
    # Oracle: brief row 7-8, "unknown quiz, question or option -> ValueError" (the API answers 400, R7).
    quiz = make_quiz(setup, gateway, 1)
    question = quiz.questions[0]
    ids = {"quiz": (999, question.id, question.options[0].id),
           "question": (quiz.id, 999, question.options[0].id),
           "option": (quiz.id, question.id, 999)}[which]
    with pytest.raises(ValueError):
        setup["service"].choose(*ids)


def test_Q23_option_from_another_question_rejected(setup, gateway):
    # Oracle: UC-03 step 7, "for each question, the student chooses one option" of that question.
    quiz = make_quiz(setup, gateway, 2)
    with pytest.raises(ValueError):
        setup["service"].choose(quiz.id, quiz.questions[0].id, quiz.questions[1].options[0].id)


# --- 9-10: submitting ------------------------------------------------------------------

def test_Q24_seven_of_ten_correct_scores_7_of_10(setup, gateway):
    # Oracle: FR-13 acceptance test, "Answer a 10-question quiz with 7 known-correct choices; the system reports 7 / 10."
    quiz = make_quiz(setup, gateway, 10)  # every question's correct option is index 0
    for n, question in enumerate(quiz.questions):
        pick = question.options[0] if n < 7 else question.options[1]
        setup["service"].choose(quiz.id, question.id, pick.id)
    result = setup["service"].submit(quiz.id)
    assert (result.number_correct, result.total) == (7, 10)


def test_Q25_unanswered_questions_count_as_incorrect(setup, gateway):
    # Oracle: UC-03 A8, "submits anyway and they count as incorrect".
    quiz = make_quiz(setup, gateway, 4)
    setup["service"].choose(quiz.id, quiz.questions[0].id, quiz.questions[0].options[0].id)
    result = setup["service"].submit(quiz.id)
    assert (result.number_correct, result.total) == (1, 4)


def test_Q26_submitted_quiz_is_saved_with_choices_and_citations(setup, gateway, library):
    # Oracle: FR-17, "keep each submitted quiz with its questions, the student's choices and the score".
    quiz = make_quiz(setup, gateway, 2)
    setup["service"].choose(quiz.id, quiz.questions[0].id, quiz.questions[0].options[2].id)
    setup["service"].submit(quiz.id)
    course_id, result, detail = library.saved[0]
    assert course_id == setup["se"] and (result.number_correct, result.total) == (0, 2)
    assert [x["chosen_index"] for x in detail["questions"]] == [2, None]
    assert [x["correct_index"] for x in detail["questions"]] == [0, 0]
    assert detail["questions"][0]["citation"]["material_name"] == "Lecture 5.pdf"


def test_Q27_score_still_returned_when_quiz_history_not_built(setup, gateway):
    # Oracle: brief rows 9-10, "ignore NotImplementedError (Pranab's FR-17 may not exist yet)"; FR-13 still holds.
    setup["service"].library = UnbuiltLibrary()
    quiz = make_quiz(setup, gateway, 1)
    setup["service"].choose(quiz.id, quiz.questions[0].id, quiz.questions[0].options[0].id)
    assert setup["service"].submit(quiz.id).number_correct == 1


def test_Q28_submitted_quiz_cannot_be_changed_or_resubmitted(setup, gateway, library):
    # Oracle: FR-17 keeps one record per submitted quiz with the choices made; changing it after scoring would make
    # the saved score disagree with the choices.
    quiz = make_quiz(setup, gateway, 1)
    setup["service"].submit(quiz.id)
    with pytest.raises(ValueError):
        setup["service"].choose(quiz.id, quiz.questions[0].id, quiz.questions[0].options[0].id)
    with pytest.raises(ValueError):
        setup["service"].submit(quiz.id)
    assert len(library.saved) == 1


def test_Q29_get_quiz_returns_correct_options_with_sources_after_submit(setup, gateway):
    # Oracle: row 10c / FR-14, "for each question, the correct option with its material name and page".
    quiz = make_quiz(setup, gateway, 2)
    setup["service"].submit(quiz.id)
    shown = setup["service"].get_quiz(quiz.id)
    assert shown.result.total == 2
    assert all(any(o.is_correct for o in x.options) and x.citation.page for x in shown.questions)


def test_Q30_prompt_lists_questions_to_avoid_only_when_given():
    # Oracle: ADR-05 (c), the regeneration asks for new questions, not the accepted ones again.
    from studywise.domain import Passage
    passages = [(Passage(1, 1, 1, "text"), "A.pdf")]
    assert "Do not repeat" not in build_prompt(passages, 1)
    assert "- Old question?" in build_prompt(passages, 1, avoid=["Old question?"])


def test_Q31_no_usable_questions_after_retry_is_an_error_not_an_empty_quiz(setup, gateway):
    # Oracle: UC-03 A7 shows "as many questions as it could produce", and FR-10 says a quiz has 1 to 20 questions,
    # so zero is reported to the student (400 via the API) rather than shown as a quiz scored 0 / 0.
    gateway.queue("no json here", reply(dict(q(1), options=["only one"])))
    with pytest.raises(InvalidQuizRequest, match="could not make usable questions"):
        setup["service"].create_quiz(setup["se"], [setup["lec5"]], 2)
    assert len(gateway.prompts) == 2


def test_Q32_large_quiz_is_asked_for_in_batches(setup, gateway):
    # Oracle: FR-10 allows up to 20 questions; ADR-04's 3B model did not finish a single 20-question reply in the
    # P3 check, so 12 questions are asked for as 5 + 5 + 2, each later call told not to repeat earlier questions.
    quiz = make_quiz(setup, gateway, 12)
    assert len(quiz.questions) == 12
    assert ["exactly 5 questions" in p for p in gateway.prompts] == [True, True, False]
    assert "exactly 2 questions" in gateway.prompts[2]
    assert "- Question 10?" in gateway.prompts[2] and "Do not repeat" not in gateway.prompts[0]


def test_Q33_failures_across_batches_are_retried_once_in_batches(setup, gateway):
    # Oracle: ADR-05 (c), "failing questions are regenerated once, then dropped": 7 asked, the second batch is
    # unreadable, so one retry pass asks for the 2 missing; nothing is asked a third time.
    gateway.queue(reply(*[q(i) for i in range(1, 6)]), "garbage", reply(q(6)))
    quiz = setup["service"].create_quiz(setup["se"], [setup["lec5"]], 7)
    assert len(gateway.prompts) == 3
    assert "exactly 2 questions" in gateway.prompts[1] and "exactly 2 questions" in gateway.prompts[2]
    assert len(quiz.questions) == 6 and quiz.requested_count == 7


def test_Q34_no_further_call_once_enough_questions_arrived(setup, gateway):
    # Oracle: FR-10, the student gets the number asked for; if the first reply already brings 6 usable questions
    # for a 6-question quiz, the second batch is not requested (ADR-05 consequences: extra calls cost time).
    gateway.queue(reply(*[q(i) for i in range(1, 7)]))
    quiz = setup["service"].create_quiz(setup["se"], [setup["lec5"]], 6)
    assert len(gateway.prompts) == 1 and len(quiz.questions) == 6


def test_Q35_several_arrays_in_one_reply_are_all_read(setup, gateway):
    # Oracle: ADR-05, every question the runtime returns is checked rather than lost to its formatting; the real 3B
    # model (ADR-04) answered with one array per question in the P3 check.
    gateway.queue("[\n" + json.dumps(q(1)) + "\n]\n[\n" + json.dumps(q(2)) + "\n]")
    quiz = setup["service"].create_quiz(setup["se"], [setup["lec5"]], 2)
    assert [x.text for x in quiz.questions] == ["Question 1?", "Question 2?"]
    assert len(gateway.prompts) == 1


def test_Q36_each_call_of_a_large_quiz_gets_different_pages(store, gateway, settings, library):
    # Oracle: FR-10 (up to 20 questions) and FR-12 (drawn from the chosen materials): a 12-question quiz needs 3 calls,
    # and each call is given its own pages (3 of 9 sampled) so questions are not all about the same pages. A question's
    # "source" counts within the pages of its own call, so its citation names that call's page (FR-14).
    db = store.conn
    c = db.execute("INSERT INTO course (name) VALUES ('C')").lastrowid
    m = db.execute("INSERT INTO material (course_id, name, type, page_count, ready) VALUES (?, 'M.pdf', 'pdf', 9, 1)",
                   (c,)).lastrowid
    index = PassageIndex(store, gateway)
    index.add_passages(m, [PageText(i, f"PAGE{i} text") for i in range(1, 10)])
    for start in (1, 6, 11):
        gateway.queue(reply(*[q(i, source=2) for i in range(start, min(start + 5, 13))]))
    quiz = QuizService(library, index, gateway, settings).create_quiz(c, [m], 12)
    pages_per_call = [sorted(int(w[4:]) for w in p.split() if w.startswith("PAGE")) for p in gateway.prompts]
    assert pages_per_call == [[1, 4, 7], [2, 5, 8], [3, 6, 9]]
    assert [x.citation.page for x in quiz.questions] == [4] * 5 + [5] * 5 + [6] * 2


def test_Q37_retry_uses_pages_the_first_pass_did_not(store, gateway, settings, library):
    # Oracle: ADR-05 (c), failing questions are regenerated once; in the P3 check the same pages gave the same
    # (duplicate, dropped) questions, so the retry is given unused pages from the chosen materials (FR-12).
    db = store.conn
    c = db.execute("INSERT INTO course (name) VALUES ('C')").lastrowid
    m = db.execute("INSERT INTO material (course_id, name, type, page_count, ready) VALUES (?, 'M.pdf', 'pdf', 12, 1)",
                   (c,)).lastrowid
    index = PassageIndex(store, gateway)
    index.add_passages(m, [PageText(i, f"PAGE{i} text") for i in range(1, 13)])
    gateway.queue("unreadable", reply(q(1, source=1)))
    quiz = QuizService(library, index, gateway, settings).create_quiz(c, [m], 1)
    pages = [{int(w[4:]) for w in p.split() if w.startswith("PAGE")} for p in gateway.prompts]
    assert len(pages[0]) == MAX_QUIZ_PASSAGES and pages[1] and not pages[0] & pages[1]
    assert quiz.questions[0].citation.page == min(pages[1])


def test_Q38_retry_reuses_pages_when_the_selection_has_no_others(setup, gateway):
    # Oracle: ADR-05 (c) still regenerates once even when every page of the chosen materials was already sent (FR-12:
    # never pages from outside the selection).
    gateway.queue("unreadable", reply(q(1)))
    quiz = setup["service"].create_quiz(setup["se"], [setup["lec5"]], 1)
    assert "LECTURE-FIVE" in gateway.prompts[1] and "LECTURE-SIX" not in gateway.prompts[1]
    assert len(quiz.questions) == 1
