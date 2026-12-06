"""PassageIndex tests. Each test names the requirement, decision or scenario row its expected result comes from.

Courses and materials are inserted with plain SQL because CourseLibrary (Lokesh) is built separately;
the schema in store.py is the contract both sides share.
"""

import math
from array import array

import pytest

from fakes import FakeRuntimeGateway
from studywise.ingest import PageText
from studywise.passage_index import IndexMismatch, PassageIndex, cosine


def _course(store, name):
    cur = store.conn.execute("INSERT INTO course (name) VALUES (?)", (name,))
    return cur.lastrowid


def _material(store, course_id, name, pages=1, ready=True):
    # ready=1 is what MaterialIngestor sets after add_passages succeeds (ingest.py step 5).
    cur = store.conn.execute(
        "INSERT INTO material (course_id, name, type, page_count, ready) VALUES (?, ?, 'pdf', ?, ?)",
        (course_id, name, pages, int(ready)))
    return cur.lastrowid


@pytest.fixture
def index(store, gateway):
    return PassageIndex(store, gateway)


@pytest.fixture
def two_courses(store, index):
    """CS 3354 has two decks; History has one. Each page is about a distinct topic."""
    se = _course(store, "CS 3354")
    hist = _course(store, "History")
    use_cases = _material(store, se, "L13 Use Case Analysis.pdf", 2)
    design = _material(store, se, "L15 High Level Design.pdf", 2)
    war = _material(store, hist, "Civil War.pdf", 1)
    index.add_passages(use_cases, [
        PageText(1, "A use case describes an actor goal and the main success scenario"),
        PageText(2, "Alternate flows of a use case handle errors and exceptions"),
    ])
    index.add_passages(design, [
        PageText(1, "An architecture decision record lists context decision and consequences"),
        PageText(2, "Coupling and cohesion measure module design quality"),
    ])
    index.add_passages(war, [PageText(1, "The architecture of Civil War forts and the decision at Gettysburg")])
    return {"se": se, "hist": hist, "use_cases": use_cases, "design": design, "war": war}


# --- add_passages -------------------------------------------------------------

def test_P1_one_passage_row_per_page(store, index):
    # Oracle: ADR-03 and S-01 set-up, "one chunk per page".
    course = _course(store, "C")
    mat = _material(store, course, "m.pdf", 3)
    stored = index.add_passages(mat, [PageText(1, "alpha"), PageText(2, "beta"), PageText(3, "gamma")])
    assert stored == 3
    rows = store.conn.execute("SELECT page, text FROM passage WHERE material_id = ? ORDER BY page",
                              (mat,)).fetchall()
    assert [(r["page"], r["text"]) for r in rows] == [(1, "alpha"), (2, "beta"), (3, "gamma")]


def test_P2_all_pages_embedded_in_one_runtime_call(store, index, gateway):
    # Oracle: QAS-02 (import within 90 s) and S-01, "71 pages indexed in 5.5 s" with one batched embed.
    course = _course(store, "C")
    mat = _material(store, course, "m.pdf", 5)
    index.add_passages(mat, [PageText(i, f"page {i}") for i in range(1, 6)])
    assert gateway.embed_calls == 1


def test_P3_empty_page_list_stores_nothing_and_skips_runtime(store, index, gateway):
    # Oracle: passage_index contract, "Return the number of passages stored"; no pages -> 0, no model call.
    course = _course(store, "C")
    mat = _material(store, course, "m.pdf", 0)
    assert index.add_passages(mat, []) == 0
    assert gateway.embed_calls == 0


def test_P4_vector_stored_as_float32_bytes(store, index):
    # Oracle: ADR-03 / passage_index docstring, "stored as float32 bytes (array('f', vec).tobytes())".
    course = _course(store, "C")
    mat = _material(store, course, "m.pdf")
    index.add_passages(mat, [PageText(1, "cohesion")])
    blob = store.conn.execute("SELECT vector FROM passage").fetchone()["vector"]
    vec = array("f")
    vec.frombytes(blob)
    expected = FakeRuntimeGateway().embed(["cohesion"])[0]
    assert len(vec) == len(expected)
    assert all(math.isclose(a, b, rel_tol=1e-6, abs_tol=1e-7) for a, b in zip(vec, expected))


def test_P5_wrong_number_of_vectors_is_rejected(store):
    # Oracle: ADR-05, runtime output is checked before it is used; a short reply must not store misaligned rows.
    class ShortGateway(FakeRuntimeGateway):
        def embed(self, texts):
            return super().embed(texts)[:-1]

    course = _course(store, "C")
    mat = _material(store, course, "m.pdf", 2)
    with pytest.raises(ValueError):
        PassageIndex(store, ShortGateway()).add_passages(mat, [PageText(1, "a"), PageText(2, "b")])
    assert store.conn.execute("SELECT COUNT(*) FROM passage").fetchone()[0] == 0


# --- find_relevant ------------------------------------------------------------

def test_P6_returns_most_similar_page_first(index, two_courses):
    # Oracle: ADR-03, "top-3 by cosine similarity", highest first.
    found = index.find_relevant(two_courses["se"], "what are the alternate flows of a use case")
    assert found[0].passage.text.startswith("Alternate flows")
    assert found[0].material_name == "L13 Use Case Analysis.pdf"
    assert found[0].passage.page == 2
    scores = [s.score for s in found]
    assert scores == sorted(scores, reverse=True)


def test_P7_only_the_selected_course_is_searched(index, two_courses):
    # Oracle: FR-07, answers come only from the selected course's materials. The History page shares the
    # words "architecture" and "decision" but must never be returned for CS 3354.
    found = index.find_relevant(two_courses["se"], "architecture decision", k=10)
    assert {s.passage.material_id for s in found} <= {two_courses["use_cases"], two_courses["design"]}
    hist = index.find_relevant(two_courses["hist"], "architecture decision", k=10)
    assert [s.passage.material_id for s in hist] == [two_courses["war"]]


def test_P8_material_filter_limits_results(index, two_courses):
    # Oracle: FR-12 / UC-03 row 6b, quiz passages come from the chosen materials only.
    found = index.find_relevant(two_courses["se"], "use case architecture decision", k=10,
                                material_ids=[two_courses["design"]])
    assert found and all(s.passage.material_id == two_courses["design"] for s in found)


def test_P9_material_filter_cannot_reach_another_course(index, two_courses):
    # Oracle: FR-07, a material id from another course is ignored even if passed in.
    assert index.find_relevant(two_courses["se"], "architecture", material_ids=[two_courses["war"]]) == []


def test_P10_empty_material_filter_returns_nothing(index, two_courses, gateway):
    # Oracle: FR-12, no materials chosen means no passages (QuizService rejects it first, UC-03 A3).
    before = gateway.embed_calls
    assert index.find_relevant(two_courses["se"], "use case", material_ids=[]) == []
    assert gateway.embed_calls == before


def test_P11_k_limits_results_and_larger_k_returns_all(index, two_courses):
    # Oracle: ADR-03 top-k; S-01 uses k=3. Asking for more than exist returns every passage, no error.
    assert len(index.find_relevant(two_courses["se"], "use case", k=3)) == 3
    assert len(index.find_relevant(two_courses["se"], "use case", k=50)) == 4
    assert index.find_relevant(two_courses["se"], "use case", k=0) == []


def test_P12_removed_material_never_returned(store, index, two_courses):
    # Oracle: FR-06, after a material is removed its passages are never used. Removal is a material
    # delete; the schema's ON DELETE CASCADE removes the passages.
    store.conn.execute("DELETE FROM material WHERE id = ?", (two_courses["use_cases"],))
    store.conn.commit()
    found = index.find_relevant(two_courses["se"], "use case actor goal alternate flows", k=10)
    assert found and all(s.passage.material_id == two_courses["design"] for s in found)


def test_P13_empty_course_returns_empty_list_without_runtime_call(store, index, gateway):
    # Oracle: passage_index contract "Empty course -> []"; AnswerService then refuses with no model call (ADR-06, 4b).
    course = _course(store, "Empty")
    assert index.find_relevant(course, "anything") == []
    assert gateway.embed_calls == 0


def test_P14_scores_are_cosine_values(index, two_courses):
    # Oracle: ADR-03 / domain.ScoredPassage, "cosine similarity, higher is closer" (range -1..1).
    found = index.find_relevant(two_courses["se"], "coupling and cohesion measure module design quality")
    assert math.isclose(found[0].score, 1.0, rel_tol=1e-5)
    assert all(-1.0 <= s.score <= 1.0 + 1e-6 for s in found)


def test_P15_ties_are_broken_by_passage_order(store, index):
    # Oracle: ADR-03 retrieval must be repeatable (QR-03 is scored on the same run twice).
    course = _course(store, "C")
    mat = _material(store, course, "m.pdf", 2)
    index.add_passages(mat, [PageText(1, "same words"), PageText(2, "same words")])
    found = index.find_relevant(course, "same words", k=2)
    assert [s.passage.page for s in found] == [1, 2]


def test_P16_cosine_of_zero_vector_is_zero():
    # Oracle: math: cosine is undefined for a zero vector; the index treats it as "not similar" instead of dividing by 0.
    assert cosine([0.0, 0.0], [1.0, 0.0]) == 0.0
    assert math.isclose(cosine([1.0, 0.0], [2.0, 0.0]), 1.0)
    assert math.isclose(cosine([1.0, 0.0], [0.0, 3.0]), 0.0)


def test_P17_material_not_marked_ready_is_never_returned(store, index):
    # Oracle: FR-01 / UC-01, a material is "ready for questions" only once import finishes (ingest.py step 5,
    # mark_ready); a half-imported file must not show up in answers (FR-07, ADR-03).
    course = _course(store, "C")
    done = _material(store, course, "done.pdf")
    half = _material(store, course, "half.pdf", ready=False)
    index.add_passages(done, [PageText(1, "use case actor goal")])
    index.add_passages(half, [PageText(1, "use case actor goal")])
    found = index.find_relevant(course, "use case actor goal", k=10)
    assert [s.passage.material_id for s in found] == [done]


def test_P18_vectors_from_a_different_embedding_model_are_reported(store):
    # Oracle: ADR-03, similarity is cosine between the question and each passage vector; vectors of different
    # lengths come from different models and cannot be compared, so this must fail loudly, not score silently.
    class OtherModel(FakeRuntimeGateway):
        def embed(self, texts):
            return [v[:128] for v in super().embed(texts)]

    course = _course(store, "C")
    mat = _material(store, course, "m.pdf")
    PassageIndex(store, FakeRuntimeGateway()).add_passages(mat, [PageText(1, "cohesion")])
    with pytest.raises(IndexMismatch, match="Re-import"):
        PassageIndex(store, OtherModel()).find_relevant(course, "cohesion")


# --- sample_passages (UC-03 row 6b) -------------------------------------------

def test_P19_sample_shares_slots_across_materials_then_spreads_pages(store, index):
    # Oracle: UC-03 row 6b, "passages from the chosen materials"; FR-12. 5 slots over two 5-page decks are dealt
    # round-robin (A 3, B 2), then spread over each deck's pages: A pages 1, 2, 4 and B pages 1, 3. No runtime call.
    course = _course(store, "C")
    a = _material(store, course, "A.pdf", 5)
    b = _material(store, course, "B.pdf", 5)
    index.add_passages(a, [PageText(i, f"a{i}") for i in range(1, 6)])
    index.add_passages(b, [PageText(i, f"b{i}") for i in range(1, 6)])
    calls = index.gateway.embed_calls
    picked = index.sample_passages(course, [a, b], 5)
    assert [(name, p.page) for p, name in picked] == [("A.pdf", 1), ("A.pdf", 2), ("A.pdf", 4),
                                                      ("B.pdf", 1), ("B.pdf", 3)]
    assert index.gateway.embed_calls == calls


def test_P21_small_deck_gets_its_share_next_to_a_large_one(store, index):
    # Oracle: FR-12 / UC-03 step 3, the student chose both materials, so the quiz draws from both: a 3-page deck
    # chosen with a 60-page deck gets 3 of 6 slots, and the 60-page deck's 3 are spread (pages 1, 21, 41).
    course = _course(store, "C")
    big = _material(store, course, "Big.pdf", 60)
    small = _material(store, course, "Small.pdf", 3)
    index.add_passages(big, [PageText(i, f"big {i}") for i in range(1, 61)])
    index.add_passages(small, [PageText(i, f"small {i}") for i in range(1, 4)])
    picked = index.sample_passages(course, [big, small], 6)
    assert [(name, p.page) for p, name in picked] == [("Big.pdf", 1), ("Big.pdf", 21), ("Big.pdf", 41),
                                                      ("Small.pdf", 1), ("Small.pdf", 2), ("Small.pdf", 3)]


def test_P22_sample_skips_materials_not_ready(store, index):
    # Oracle: FR-01 / UC-01, only a material "ready for questions" is used; a half-imported file is never quizzed.
    course = _course(store, "C")
    half = _material(store, course, "half.pdf", ready=False)
    index.add_passages(half, [PageText(1, "text")])
    assert index.sample_passages(course, [half], 3) == []


def test_P20_sample_respects_course_and_selection(index, two_courses):
    # Oracle: FR-07 and FR-12, only the selected course's chosen materials; fewer pages than n returns them all.
    picked = index.sample_passages(two_courses["se"], [two_courses["design"], two_courses["war"]], 10)
    assert [p.material_id for p, _ in picked] == [two_courses["design"]] * 2
    assert index.sample_passages(two_courses["se"], [], 3) == []
    assert index.sample_passages(two_courses["se"], [two_courses["design"]], 0) == []
