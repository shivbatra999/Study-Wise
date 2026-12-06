"""AnswerService tests (UC-02, P2 5.2.1 rows 4a to 4e; FR-07, FR-08, FR-09; ADR-05, ADR-06).

Each test names the requirement, scenario row or decision its expected result comes from.

The passage index is a stand-in that returns passages with exact scores, so the ADR-06 gate can be tested
at 0.55 and just below it. (The real PassageIndex, Nandhan's, is exercised end to end in test_end_to_end.py.)
The model is FakeRuntimeGateway: tests queue its replies and assert on gateway.prompts.
"""

import pytest
from fastapi.testclient import TestClient

from fakes import FakeRuntimeGateway
from studywise.answer_service import (NO_MATERIAL_MESSAGE, AnswerService, EmptyQuestion, keep_valid_citations,
                                      says_yes)
from studywise.api import create_app
from studywise.domain import Citation, Passage, ScoredPassage
from studywise.runtime_gateway import RUNTIME_HELP_STEPS, RuntimeUnavailable

GATE = 0.55  # ADR-06 / S-01: the similarity gate value


class StubIndex:
    """Returns the passages it was given, and records each search."""

    def __init__(self, passages=()):
        self.passages = list(passages)
        self.calls = []

    def find_relevant(self, course_id, question, k=3, material_ids=None):
        self.calls.append((course_id, question, k))
        return self.passages[:k]


def sp(pid, name, page, text, score):
    return ScoredPassage(passage=Passage(id=pid, material_id=1, page=page, text=text), material_name=name, score=score)


THREE = [sp(11, "Lecture 5.pdf", 4, "A use case names a primary actor and a goal.", 0.81),
         sp(12, "Lecture 5.pdf", 7, "Alternate flows handle errors.", 0.70),
         sp(13, "Lecture 6.pdf", 2, "Coupling is dependence between modules.", 0.60)]


@pytest.fixture
def make(settings, gateway):
    def build(passages=THREE):
        index = StubIndex(passages)
        return AnswerService(index, gateway, settings), index
    return build


# --- UC-02 A3: empty question --------------------------------------------------------------------

@pytest.mark.parametrize("blank", ["", "   ", "\n\t", None])
def test_A1_blank_question_asks_for_one_and_searches_nothing(make, gateway, blank):
    # Oracle: UC-02 A3, "The question is empty. The system asks the student to type a question."
    service, index = make()
    with pytest.raises(EmptyQuestion):
        service.ask(1, blank)
    assert index.calls == [] and gateway.prompts == []


# --- 4a: search the selected course ------------------------------------------------------------

def test_A2_searches_the_selected_course_for_top_k(make, gateway, settings):
    # Oracle: row 4a, "asks for the passages in the course most relevant to the question"; ADR-03 top-3;
    # FR-07 (only the selected course: the course id is what PassageIndex filters on).
    service, index = make()
    gateway.queue("NO")
    service.ask(7, "  What does a use case name?  ")
    assert index.calls == [(7, "What does a use case name?", settings.top_k)]
    assert settings.top_k == 3


# --- 4b: ADR-06 gate, then relevance check ------------------------------------------------------

def test_A3_no_passages_means_no_material_and_no_model_call(make, gateway):
    # Oracle: FR-09, "no passage in the selected course matches"; UC-02 A2/A4 (a course with no materials).
    service, _ = make(passages=[])
    answer = service.ask(1, "What is coupling?")
    assert answer.no_material and answer.citations == [] and answer.text == NO_MATERIAL_MESSAGE
    assert gateway.prompts == []


def test_A4_best_score_just_below_gate_refused_without_model_call(make, gateway):
    # Oracle: ADR-06 (a), the gate "refuses clearly unrelated questions without calling the model"; S-01 gate 0.55.
    service, _ = make(passages=[sp(1, "Lecture 5.pdf", 1, "text", GATE - 0.0001), sp(2, "Lecture 5.pdf", 2, "t", 0.2)])
    assert service.ask(1, "Who won the 2022 World Cup?").no_material
    assert gateway.prompts == []


def test_A5_best_score_exactly_at_gate_goes_on_to_relevance_check(make, gateway):
    # Oracle: ADR-06 / row 4b, a score below 0.55 is refused, so a score of exactly 0.55 is not (boundary).
    service, _ = make(passages=[sp(1, "Lecture 5.pdf", 1, "Use cases name an actor.", GATE)])
    gateway.queue("YES", "A use case names an actor [1].")
    assert not service.ask(1, "What does a use case name?").no_material
    assert len(gateway.prompts) == 2
    assert "Reply with only YES or NO" in gateway.prompts[0]


def test_A6_gate_uses_the_best_score_whatever_the_order(make, gateway):
    # Oracle: ADR-06 (a) gates on the most similar passage; S-01's rule is "best score < 0.55".
    service, _ = make(passages=[sp(1, "L.pdf", 1, "low", 0.1), sp(2, "L.pdf", 2, "Use cases name an actor.", 0.9)])
    gateway.queue("YES", "An actor [2].")
    assert not service.ask(1, "What does a use case name?").no_material


@pytest.mark.parametrize("reply", ["NO", "No.", "no, the passages are about coupling", "", "   ",
                                   "I think yes", "Yesterday's lecture covers it", "Maybe", "Y"])
def test_A7_anything_but_a_clear_yes_refuses_and_skips_the_answer_call(make, gateway, reply):
    # Oracle: ADR-06 (b), "Answer only on yes"; row 4b: if the check fails, 4c to 4e do not happen.
    service, _ = make()
    gateway.queue(reply)
    answer = service.ask(1, "Explain how a TCP three-way handshake works")
    assert answer.no_material and answer.text == NO_MATERIAL_MESSAGE
    assert len(gateway.prompts) == 1  # the relevance check only


@pytest.mark.parametrize("reply", ["YES", "Yes", "yes.", "Yes, passage [1] covers it.", "**YES**", "  yes\n"])
def test_A8_clear_yes_in_any_case_or_punctuation_is_accepted(reply):
    # Oracle: ADR-06 (b) "Answer only on yes"; the brief's rule: first word "yes", ignoring case.
    assert says_yes(reply)


def test_A9_relevance_check_shows_the_numbered_passages_and_question(make, gateway):
    # Oracle: ADR-06 (b), "ask the model a separate yes/no question: do these passages answer the question?"
    service, _ = make()
    gateway.queue("NO")
    service.ask(1, "What does a use case name?")
    prompt = gateway.prompts[0]
    assert "What does a use case name?" in prompt
    assert "[1] (Lecture 5.pdf, page 4)" in prompt and "[3] (Lecture 6.pdf, page 2)" in prompt


# --- 4c: the answer prompt ------------------------------------------------------------------------

def test_A10_answer_prompt_numbers_passages_and_asks_for_markers(make, gateway):
    # Oracle: row 4c, "an answer built only from those passages"; FR-08 needs each passage's file and page,
    # so each is numbered [1]..[k] with both, and the model is asked to cite with [n].
    service, _ = make()
    gateway.queue("YES", "A primary actor and a goal [1].")
    service.ask(1, "What does a use case name?")
    prompt = gateway.prompts[1]
    for n, p in enumerate(THREE, start=1):
        assert f"[{n}] ({p.material_name}, page {p.passage.page})\n{p.passage.text}" in prompt
    assert "[4]" not in prompt
    assert "using only the numbered passages" in prompt
    assert "square brackets: [1], [2], [3]." in prompt and "Put nothing else in square brackets" in prompt
    # The rules come after the passages and the question (P3 check: a 3B model follows the last instructions).
    assert prompt.index("Question:") < prompt.index("Rules:") < prompt.index("Answer:")


def test_A11_long_page_is_cut_in_the_prompt(settings, gateway):
    # Oracle: ADR-04, a 3B model has a small context window, so a page is capped (PASSAGE_CHAR_LIMIT) in prompts.
    from studywise.answer_service import PASSAGE_CHAR_LIMIT
    long_page = sp(1, "Book.pdf", 9, "x" * (PASSAGE_CHAR_LIMIT + 500), 0.9)
    gateway.queue("NO")
    AnswerService(StubIndex([long_page]), gateway, settings).ask(1, "q?")
    assert "x" * PASSAGE_CHAR_LIMIT in gateway.prompts[0]
    assert "x" * (PASSAGE_CHAR_LIMIT + 1) not in gateway.prompts[0]


# --- 4d: citations (ADR-05) -------------------------------------------------------------------------

def test_A12_citations_name_file_page_and_passage(make, gateway):
    # Oracle: FR-08, "the file name and page or slide number of each passage used"; row 4d.
    service, _ = make()
    gateway.queue("YES", "A use case names an actor [1]. Errors go in alternate flows [2].")
    answer = service.ask(1, "What is in a use case?")
    assert not answer.no_material
    assert answer.citations == [Citation("Lecture 5.pdf", 4, 11), Citation("Lecture 5.pdf", 7, 12)]


@pytest.mark.parametrize("marker, kept", [("[0]", False), ("[1]", True), ("[3]", True), ("[4]", False),
                                          ("[99]", False)])
def test_A13_only_markers_1_to_k_are_citations(marker, kept):
    # Oracle: ADR-05 (c), "every answer citation must name a passage that was sent": with k = 3, [1] and [k]
    # are passages sent; [0] and [k+1] are not (boundaries).
    _, citations = keep_valid_citations(f"Some claim {marker}.", THREE)
    assert bool(citations) is kept


def test_A14_answer_without_a_valid_citation_is_no_material_after_one_repair(make, gateway):
    # Oracle: ADR-05 (c) / row 4d: an answer citation must name a passage that was sent; output that fails the check
    # is "regenerated once, then dropped"; FR-08 "display with every answer" a citation. So: one repair call, and if
    # that also has no valid citation, no_material.
    for reply in ("Coupling is dependence [4].", "Coupling is dependence between modules.", "[0]"):
        service, _ = make()
        gateway.prompts.clear()
        gateway.queue("YES", reply, "Still no citation [ADR-02].")
        assert service.ask(1, "What is coupling?").no_material
        assert len(gateway.prompts) == 3  # relevance, answer, one repair; never a fourth call


def test_A14b_repair_call_adds_citations_to_an_uncited_answer(make, gateway):
    # Oracle: ADR-05 (c), failing output is "regenerated once"; FR-08: the repaired answer is shown with its file and
    # page. The repair prompt carries the same numbered passages and the uncited answer.
    service, _ = make()
    gateway.queue("YES", "Coupling is dependence between modules. [QAS-04]",
                  "Coupling is dependence between modules [3].")
    answer = service.ask(1, "What is coupling?")
    assert not answer.no_material
    assert answer.text == "Coupling is dependence between modules [1]."
    assert answer.citations == [Citation("Lecture 6.pdf", 2, 13)]
    repair = gateway.prompts[2]
    assert "Coupling is dependence between modules. [QAS-04]" in repair
    assert "[3] (Lecture 6.pdf, page 2)" in repair and "[1], [2], [3]" in repair


def test_A14c_no_repair_call_when_the_answer_is_already_cited(make, gateway):
    # Oracle: ADR-05 (c) regenerates only output that fails the check; QAS-01's 20 s budget (ADR-06 consequences) means
    # no extra call when it passes.
    service, _ = make()
    gateway.queue("YES", "An actor and a goal [1].")
    service.ask(1, "What does a use case name?")
    assert len(gateway.prompts) == 2


def test_A14d_empty_answer_is_not_repaired(make, gateway):
    # Oracle: ADR-05 / FR-09: an empty reply has nothing to cite, so it is the no-material statement without a repair.
    service, _ = make()
    gateway.queue("YES", "   ")
    assert service.ask(1, "q?").no_material
    assert len(gateway.prompts) == 2


def test_A15_repeated_and_grouped_markers_give_each_passage_once(make, gateway):
    # Oracle: FR-08, one citation "of each passage used": a passage cited twice is listed once.
    service, _ = make()
    gateway.queue("YES", "Actors [3]. Goals [3][1]. Both [1, 3]. Twice [1, 1]. Again [3] [3].")
    answer = service.ask(1, "q?")
    assert [c.passage_id for c in answer.citations] == [13, 11]


def test_A16_markers_in_text_match_the_citation_list(make, gateway):
    # Oracle: FR-08 / UC-02 step (4): for each passage used the student sees its file and page; a marker in the
    # text must point at the citation shown in that position, and a marker naming no passage is not shown (ADR-05).
    service, _ = make()
    gateway.queue("YES", "Coupling is dependence [3]. Actors come first [1]. Made up [7].")
    answer = service.ask(1, "q?")
    assert answer.text == "Coupling is dependence [1]. Actors come first [2]. Made up."
    assert [c.page for c in answer.citations] == [2, 4]  # [1] -> Lecture 6 p.2, [2] -> Lecture 5 p.4


def test_A17_answer_returns_text_and_question(make, gateway):
    # Oracle: row 4e, "shows the answer with its citations"; Answer holds the question (domain model 5.1).
    service, _ = make()
    gateway.queue("YES", "  A use case names a primary actor and a goal [1].  ")
    answer = service.ask(1, "What does a use case name?")
    assert (answer.question, answer.text) == ("What does a use case name?",
                                              "A use case names a primary actor and a goal [1].")


# --- UC-02 A5: runtime down ------------------------------------------------------------------------------

def test_A18_runtime_down_is_not_swallowed(settings):
    # Oracle: UC-02 A5 / FR-15: AnswerService lets RuntimeUnavailable through so the API shows the fix-it steps.
    service = AnswerService(StubIndex(THREE), FakeRuntimeGateway(available=False), settings)
    with pytest.raises(RuntimeUnavailable):
        service.ask(1, "What is coupling?")


# --- Through LocalApi -------------------------------------------------------------------------------------

def test_A19_api_ask_returns_answer_or_no_material_and_400_for_blank(settings, store, monkeypatch):
    # Oracle: UC-02 step (4) / A3 / A4 through the API the UI uses: an answer with citations, the FR-09 statement
    # with no_material, or "Please type a question."
    gateway = FakeRuntimeGateway()
    monkeypatch.setattr("studywise.api.PassageIndex", lambda store, gw: StubIndex(THREE))
    client = TestClient(create_app(settings, gateway=gateway, store=store))

    gateway.queue("YES", "A use case names an actor [1].")
    body = client.post("/api/courses/1/ask", json={"question": "What does a use case name?"}).json()
    assert body == {"text": "A use case names an actor [1].", "no_material": False,
                    "citations": [{"material_name": "Lecture 5.pdf", "page": 4, "passage_id": 11}]}

    gateway.queue("NO")
    body = client.post("/api/courses/1/ask", json={"question": "Who won the 2022 World Cup?"}).json()
    assert body["no_material"] is True and body["text"] == NO_MATERIAL_MESSAGE and body["citations"] == []

    r = client.post("/api/courses/1/ask", json={"question": "   "})
    assert r.status_code == 400 and r.json() == {"error": "Please type a question."}  # same shape as every error


def test_A20_api_ask_with_runtime_down_gives_fr15_steps(settings, store, monkeypatch):
    # Oracle: FR-15 acceptance test, "Stop the runtime, then ask a question; a message says the runtime is not
    # running and lists the steps to start it."
    monkeypatch.setattr("studywise.api.PassageIndex", lambda store, gw: StubIndex(THREE))
    client = TestClient(create_app(settings, gateway=FakeRuntimeGateway(available=False), store=store))
    r = client.post("/api/courses/1/ask", json={"question": "What is coupling?"})
    assert r.status_code == 503
    assert r.json()["steps"] == RUNTIME_HELP_STEPS
