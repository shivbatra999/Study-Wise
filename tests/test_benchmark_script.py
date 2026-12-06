"""Tests for benchmark/run_benchmark.py: the numbers it reports must follow the rules the P2 requirements state.

Each test names the requirement or document its expected result comes from. No Ollama is needed: ask_one is driven
with the real AnswerService and PassageIndex over FakeRuntimeGateway.
"""

import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "benchmark"))

import run_benchmark as rb  # noqa: E402
from fakes import FakeRuntimeGateway  # noqa: E402
from studywise.answer_service import AnswerService  # noqa: E402
from studywise.ingest import PageText  # noqa: E402
from studywise.passage_index import PassageIndex  # noqa: E402


def row(i, seconds, kind="benchmark", no_material=False, cited=False, retrieved=False):
    return {"id": f"B{i:02d}", "kind": kind, "seconds": seconds, "no_material": no_material,
            "expected_page_cited": cited, "expected_page_retrieved": retrieved}


def test_R1_off_topic_questions_are_the_five_in_the_benchmark_readme():
    # Oracle: docs/benchmark/README.md "Off-topic questions (FR-09)": five numbered questions, the first being the
    # World Cup question and the last Pride and Prejudice.
    questions = rb.parse_off_topic((ROOT / "docs" / "benchmark" / "README.md").read_text())
    assert len(questions) == 5
    assert questions[0] == "Who won the 2022 FIFA World Cup?" and questions[-1] == "Who wrote Pride and Prejudice?"


@pytest.mark.parametrize("p18, passed", [(20.0, True), (20.01, False)])
def test_R2_qr01_uses_the_18th_fastest_answer_with_20_s_inclusive(p18, passed):
    # Oracle: QR-01, "90% of answers ... within 20 seconds": of 20 answers the 18th-fastest must be at most 20 s.
    # Two slow answers (99 s) are allowed; the boundary is 20.0 s exactly.
    times = [1.0] * 17 + [p18, 99.0, 99.0]
    summary = rb.summarize([row(i, t) for i, t in enumerate(times, 1)], {}, {})
    assert summary["p18_seconds"] == p18 and summary["qr01_pass_on_this_machine"] is passed
    assert summary["under_20s"] == ("18/20" if passed else "17/20")


def test_R3_counts_answered_cited_retrieved_and_off_topic_refusals():
    # Oracle: FR-09 acceptance ("all 5 return the no-material message") and docs/benchmark/README.md's QR-03 check
    # ("its citation points at the listed page"), counted per question.
    rows = [row(1, 3, cited=True, retrieved=True), row(2, 3, retrieved=True), row(3, 3, no_material=True)]
    rows += [row(90 + i, 0.0, kind="off-topic", no_material=i != 3) for i in range(1, 6)]
    s = rb.summarize(rows, {}, {})
    assert (s["answered"], s["expected_page_cited"], s["expected_page_retrieved"], s["off_topic_refused"]) == \
        ("2/3", "1/3", "2/3", "4/5")
    assert s["p18_seconds"] is None and s["qr01_pass_on_this_machine"] is False  # fewer than 18 answers


def test_R4_summary_says_this_is_not_the_reference_laptop():
    # Oracle: P2 1.3 "Reference laptop": 16 GB RAM, used for every performance measurement; a run elsewhere must say so.
    s = rb.summarize([row(1, 1.0)], {"ram_gb": 24}, {})
    assert s["is_reference_laptop"] is False and "16 GB" in s["reference_laptop"]
    assert s["machine"] == {"ram_gb": 24} and "two reviewers" in s["qr03"]


def test_R5_ask_one_records_the_citation_check_and_model_calls(store, settings):
    # Oracle: FR-08 / docs/benchmark/README.md (citation must point at the listed page); ADR-06 (b) adds a relevance
    # call before the answer, so a cited answer costs 2 model calls.
    gateway = FakeRuntimeGateway()
    gateway.generate_calls = 0
    real_generate = gateway.generate

    def counting(prompt):
        gateway.generate_calls += 1
        return real_generate(prompt)
    gateway.generate = counting

    db = store.conn
    course = db.execute("INSERT INTO course (name) VALUES ('C')").lastrowid
    m = db.execute("INSERT INTO material (course_id, name, type, page_count, ready) VALUES (?, 'Deck.pdf', 'pdf', 2, 1)",
                   (course,)).lastrowid
    index = PassageIndex(store, gateway)
    index.add_passages(m, [PageText(1, "intro slide"), PageText(2, "coupling measures dependence between modules")])
    gateway.queue("YES", "Coupling measures dependence [1].")
    r = rb.ask_one(AnswerService(index, gateway, settings), index, gateway, course, "B01", "benchmark",
                   "What does coupling measures dependence between modules mean?", ("Deck.pdf", 2), settings.top_k)
    assert (r["no_material"], r["cited"], r["expected_page_cited"], r["model_calls"]) == (False, "Deck.pdf p.2", True, 2)
    assert r["expected_page_retrieved"] is True and r["retrieved"].startswith("Deck.pdf p.2")


def test_R6_machine_tag_names_chip_and_ram():
    # Oracle: brief, results file "<date>_<machine>.csv"; P2 1.3: each run records the laptop's RAM.
    assert rb.machine_tag({"chip": "Apple M5 Pro", "ram_gb": 24}) == "apple-m5-pro-24gb"
