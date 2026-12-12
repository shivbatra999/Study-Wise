# 4 Testing and quality evidence

## 4.1 What we chose to test, and why

| What could go wrong | How bad would it be | What we did about it |
|---|---|---|
| Course material or questions leave the laptop | Breaks CON-01, the reason the product exists | Tests that the server and gateway use loopback only and ignore proxy settings (S1, G14, G15); no external URLs in the page (U2) |
| An answer uses another course, an uncited passage, or the model's own knowledge | Wrong study material presented as the student's; academic-integrity risk (SH3) | Gate and relevance-check boundaries (A3–A9), citation filtering (A12–A16), course isolation (P7, P9, E3), off-topic acceptance test (E2) |
| The model returns malformed or wrong output | Broken quizzes or a crash (ADR-05) | Quiz checker rules and edges (`test_quiz_checker.py`), regenerate-once-then-drop (Q9–Q14, Q31–Q38), malformed runtime replies (G9, G16) |
| A crash, a stopped runtime or an overlapping request loses or half-imports a material | Lost work, violating QAS-04 ("0 materials lost") | Runtime-down during import and replace (N15, N16, N18), atomic replace (L22, L23, N14), crash recovery (N20), restart persistence (L18, E5, F5), overlapping requests (K1, K2) |

## 4.2 Partitions and boundaries

| Input | Classes the specification distinguishes | Boundary values | Test ID, or NONE |
|---|---|---|---|
| Quiz question count (FR-10) | Below 1 · 1 to 20 · above 20 · not a whole number | 0 · 1 · 20 · 21 · "5" · 5.0 · True · 2.5 | Q1 (0, 21), Q2 (1, 20), Q3 ("5", 5.0, True), Z5 (API); 2.5: NONE |
| Best similarity score (ADR-06 gate 0.55) | Below gate (refused, no generation call) · at or above (relevance check) | just below 0.55 · exactly 0.55 · above | A4, A5, A6; real-model scores near 0.55: NONE (fake embeddings only) |
| Relevance reply (ADR-06 b) | Clear yes · anything else | "YES", "yes.", "**YES**" · "no", "maybe", "" | A7, A8 |
| Citation marker n, k passages sent (ADR-05) | 1 to k valid · outside | 0 · 1 · k · k+1 | A13 (all four) |
| Quiz option count (ADR-05) | Exactly 4 · fewer · more | 3 · 4 · 5 | test_option_count (3 and 5 return *a* reason, not the count reason: mutation found this; see 4.5) |
| `correct_index` (ADR-05) | Integer 0 to 3 · outside · not an integer | −1 · 0 · 3 · 4 · True | test_invalid_correct_index, test_valid_correct_index |
| Quiz `source` (ADR-05) | 1 to passages sent · outside | 0 · 1 · N · N+1 | test_invalid_source, test_valid_source |
| Course name (FR-04) | Blank · one character or more · duplicate (any case) | "" · "   " · "A" · "cs 3354" vs "CS 3354" | L2, L3, L4, L5 |
| Imported file (FR-01/02/03/16) | Text PDF · PPTX · image-only PDF · damaged · password to open · owner password only · other type | — | N1, D9, N7, I8, D6, I9, I10, N6 |
| PDF page content (FR-01, FR-08) | Text · blank · picture only | one character · whitespace only | I6, I3, N4 |
| Slide content (FR-02) | Text frames · tables and groups · empty slide · charts only · notes | — | D1, D3, D2, D13, D4 |
| Re-import with the same name (FR-18) | Not confirmed · confirmed · different name | exact match only; differing case | N11, N13, test_fr18_requires_confirmation; differing case: NONE |
| Very large file (QR-02 above 50 pages) | Up to 50 pages · above | 50 · 300 | NONE (only the 38-page deck was timed) |
| Concurrent requests | One request · overlapping reads and writes · a failed replacement while another request commits | — | K1, K2 |
| Runtime state (FR-15) | Up · down · hanging · model missing | — | G1, G3, G4, G2/G7 |

## 4.3 Test inventory and oracle sources

The suite has 224 test functions in 18 files (352 cases once parametrized), carrying 218 `# Oracle:` comments that name the requirement, decision or use-case step each expected value comes from. The table shows a representative sample.

| ID | What it exercises | Oracle: the expected result | Source of that oracle | Result |
|---|---|---|---|---|
| E2 | Five off-topic questions through the API | All 5 return the no-material statement | FR-09 acceptance test | Pass |
| E3 | Question whose answer is in another course | No citation from the other course | FR-07 acceptance test | Pass |
| A4 | Best score just below 0.55 | Refused, no generation call | ADR-06 (a), S-01 gate 0.55 | Pass |
| A5 | Best score exactly 0.55 | Goes on to the relevance check | ADR-06 / P2 row 4b | Pass |
| A13 | Markers [0], [1], [k], [k+1] | Only [1]..[k] become citations | ADR-05 (c) | Pass |
| A14 | Answer with no valid citation | One repair call, then no-material | ADR-05 (c), row 4d | Pass |
| G15 | `HTTP_PROXY` set in the environment | Request still goes straight to 127.0.0.1 | CON-01, QAS-03 | Pass |
| Q1 | Quiz of 0 and 21 questions | Rejected before any model call | FR-10, UC-03 A4 | Pass |
| Q11 | One malformed question in a reply | Regenerated once | ADR-05 (c), row 6d | Pass |
| Q24 | 7 of 10 correct choices | Score 7 / 10 | FR-13 acceptance test | Pass |
| Q25 | Unanswered questions at submit | Counted incorrect | UC-03 A8 | Pass |
| I10 | PDF with only an owner password | Imports normally | FR-01, FR-16 ("cannot be opened") | Pass |
| N14 | Replacement that cannot complete | Nothing changes; old copy kept | QAS-04 "0 materials lost" | Pass |
| N20 | Import cut off by a crash | Cleared at next start | FR-05, QAS-04 | Pass |
| K2 | A failed replacement while another request commits | Old file kept | QAS-04 "0 materials lost" | Pass |
| D12 | 40-slide deck | `extract_slides` gives 40 slides | FR-02 acceptance test | Pass |
| F2 | Question answered only by a removed material | No-material statement | FR-06 acceptance test | Pass |
| F5 | Saved quiz, database reopened | Still listed with its score | FR-17, FR-05 | Pass |
| test_real_broken_files | Real "Dles" text from the deck | Becomes "files"; other text unchanged | Risk R9, smoke-test defect 7 | Pass |

203 of the 218 oracle comments name a P2 requirement, quality scenario, ADR or use-case step. 15 name only a code contract or docstring (D2, D3, D5, D13, G11, I6, P3, P16, S4, S5), the R9 task brief or the smoke-test note (the five `test_text_cleanup.py` R9 tests); those oracles come from our own design, so §4.6 applies to them. The 6 tests in `test_pdf_font_cleanup.py` have no oracle comment; their expected words come from the High-Level Design deck's printed text, page by page.

## 4.4 Results

| | |
|---|---|
| Tests written / passing / failing | 352 test cases (224 test functions) / 352 passing / 0 failing on tag `p3` (afba414). At the first freeze (453af1d) the count was 350; PR #75 added K1 and K2. |
| How the suite is run | `python -m pytest --cov --cov-config=.coveragerc` from the repository root. A fake runtime (`tests/fakes.py`) replaces Ollama, so the suite needs no model and gives the same result every run (about 7 s). |
| Any test that is flaky, and why | None observed across macOS, Linux and Windows runs. Two warnings with `--cov`: Starlette's test-client deprecation, and a ResourceWarning for an unclosed SQLite connection in E6 (no effect on results). |
| Defects these tests actually found | No product defect was first found by an automated test. Review and real-model runs found them: the proxy leak (review of PR #47), replacement atomicity (review of #54, fixed in 56b7f9e), dropped citation markers (real-model run, #55), and overlapping writes (the redesigned UI, #75); each is now pinned by a test (G15, N14/L22, A14, K1–K2). The tests did find defects in the suite itself: UI tests crashing on Windows without UTF-8 (6eb06f5; Shivansh fixed the same problem in the cleanup tests, 64a12f1), and two tests pinning teammates' placeholders (PR #62). Mutation testing confirmed the option-count gap first raised in review of #67 (§4.5). |

**System-level results with the real model** (benchmark: 20 questions and 5 off-topic questions over two lecture decks, 71 pages; run on code 159ff83, `benchmark/results/2026-12-10_apple-m5-pro-24gb_summary.json`):

| Measure | Result | Requirement | Status |
|---|---|---|---|
| 18th-fastest answer (24 GB Apple M5 Pro, Ollama 0.40.19, llama3.2:3b) | 2.34 s (median 1.62 s, max 2.83 s) | QR-01: 18 of 20 within 20 s on 16 GB reference laptop | Met on this machine; reference laptop not tested |
| Answer time, CPU-only Windows laptop (3 questions, P2 PDF) | 36 to 55 s | QR-01 | Not met |
| Import time | 33-page and 38-page decks: 1.0 s and 0.9 s | QR-02: 50 pages ≤ 90 s | Met |
| Off-topic questions refused | 5 / 5 | FR-09 | Met |
| Expected page cited | 14 / 20 | QR-03 input | — |
| Answers correct and supported (two reviewers) | 9 / 20 | QR-03: ≥ 17 | Not met |
| Quiz questions agreed valid (two reviewers, 30 questions) | 11 / 30 | QR-04: ≥ 24 | Not met |

Method deviations, stated so the figures are read correctly. QR-04: the 30 questions come from one course (the team's P2 PDF), not three, and were generated at e0eb3b3 by asking for quizzes of 20 down to 1 and keeping unique texts. QR-03: there was no third reviewer, so reviewer 1 (Lokesh) settled the one disagreement (B02) as not supported; with reviewer 2's mark it would be 10/20, still not met.

## 4.5 Two numbers, not one

| Measure | Value | What it does and does not tell a reader |
|---|---|---|
| Statement or line coverage | 98% on tag `p3` (843 statements, 16 missed: 8 in `__main__.py`, the server start-up, and 5 in `ingest.py` error paths) | Almost every line runs under some test. It does not say the tests check anything. |
| Branch coverage | 182 of 184 branches fully taken (98.9%); 98% combined line and branch | Both sides of nearly every decision run. It does not say the outcomes are checked against the right values. |
| Mutation score | 96.7% (203 of 210 mutants killed; 98.1% excluding 3 equivalent mutants) on `quiz_checker.py` and `answer_service.py`, cosmic-ray 8.9.0, run at 453af1d; neither file changed before the tag; write-up `docs/p3/mutation/README.md` (PR #74) | When we deliberately broke these two modules, the tests failed 203 times out of 210. Two survivors are real gaps: the option-count tests check only that *a* reason is returned, so a 5-option question rejected by the duplicate rule still passes. Two are an unspecified prompt-size constant. |
| Our one-sentence reading of the pair | | The tests run almost all the code and catch almost every deliberate fault in the two modules that decide what a student sees, but both numbers are measured against a fake model, so they say nothing about whether the real model's answers are right, which is exactly where QR-03 and QR-04 fail. |

## 4.6 What this suite cannot catch

The suite cannot catch a wrong answer that is well formed. Every unit and API test runs against `FakeRuntimeGateway`, whose replies we script, so when AnswerService receives an answer with a valid `[2]` marker the tests confirm the citation points at a passage that was sent (ADR-05), but nothing checks that the sentence is true to that page. The same holds for quiz questions: `quiz_checker.py` verifies four distinct options, a key from 0 to 3 and a valid source, but not that the key is the right answer or that only one option is defensible. This is a design defect the code implements faithfully, ADR-05 checks form, not meaning, and it is exactly where the system fails: 5 of the 11 QR-03 misses cite the right page with wrong content, the QR-04 review found wrong keys (Q05, Q17, Q29), and the recorded demo itself shows a quiz key we judge wrong. Only the human-scored benchmark catches these. The suite also cannot catch timing on slow hardware (every timeout test uses a stand-in server) or files larger than the 38-page deck (NONE in §4.2).

## 4.7 Known defects and limitations

| ID | What is wrong | Effect on the user | Why it is still here |
|---|---|---|---|
| D1 | Correct answers sometimes refused by the relevance check or the 0.55 gate (4 of 20 benchmark questions) | "Not in your files" for a question the slides do answer | Loosening the gate lets off-topic questions through (ADR-06 trade-off); needs a new benchmark run to retune |
| D2 | An answer can cite the right page but explain it wrongly | Student may learn a wrong reason with a convincing citation | ADR-05 checks citations, not truth; needs a stronger model or a second check (QR-03) |
| D3 | Quiz questions with two defensible answers or a wrong key (19 of 30 not agreed valid; one wrong key appears in the demo) | Student marked wrong for a defensible answer | Same cause as D2; `quiz_checker.py` cannot judge meaning (QR-04) |
| D4 | 36 to 55 s per answer on CPU-only laptops; near the 60 s timeout | Slow answers; possible timeouts on weaker laptops | QR-01 depends on hardware; a smaller model would worsen D2/D3 |
| D5 | Ollama on Windows hung at GPU discovery until started with `OLLAMA_VULKAN=0` | First-time setup appears frozen | Outside our code; cause not confirmed; noted for UC-06 setup work |
| D6 | 20-question quizzes take about 43 s and return about 14 usable questions | Fewer questions than asked (the UI says how many) | Dropping bad questions is the ADR-05 decision (UC-03 A7) |
| D7 | PowerPoint shapes whose `shape_type` raises can reject a readable deck (review point on PR #64, not applied) | A valid .pptx refused as "could not be opened" | Found in review after the code was written; not fixed before the freeze |
| D8 | The font-map repair is verified for one benchmark deck only | Other PDFs with the same font problem keep garbled words | Each map must be verified against a real deck before adding it |
| D9 | A quiz question can cite a title page (p. 1) as its source | The source chip points at a cover slide, not the content | Source choice is the model's; ADR-05 checks the number is valid, not that the page teaches the answer |
| D10 | A course holding only a PowerPoint shows "pages" in the course header instead of "slides" | Minor wording error | Found while recording the demo; cosmetic |
| D11 | `STUDYWISE_OLLAMA_URL` accepts any address, so the gateway can be pointed off the device; G14 checks only the default | A misconfigured environment could send prompts off the laptop (CON-01) | Kept for testing against a stand-in server; next: reject non-loopback hosts at start-up |
