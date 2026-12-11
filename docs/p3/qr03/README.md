# QR-03: answer scoring

**QR-03 (P2 3.2):** at least 17 of the 20 benchmark answers are correct and supported by their cited page. The scoring
rule is in `docs/benchmark/README.md` ("How QR-03 is scored").

**Steps:**
1. Run the benchmark on the code being submitted. Nandhan has the decks:
   `python benchmark/run_benchmark.py --deck <...>/SEKER_L13_L14_Use_Case_Analysis.pdf --deck <...>/SEKER_L15_L16_High_Level_Design.pdf`
2. Build the sheet from that run's results file:
   `python docs/p3/qr03/make_scoring_sheet.py benchmark/results/<date>_<machine>.csv`
   This writes `qr03-scoring.csv`: one row per question, with the expected answer next to the system's answer.
3. Two reviewers work alone. Each fills `reviewer_N_correct` (Y/N) and a short note for N. Mark Y only if the answer
   matches `expected_answer` **and** `cited` includes `expected_source`. A refused question is N.
4. A third team member settles every row where the two disagree, and fills `resolver` (their name) and `final_correct`.
   Where the reviewers agree, `final_correct` is their answer.
5. Pass: at least 17 rows with `final_correct` = Y. Report the number either way.

The 5 Dec run (`benchmark/results/2026-12-05_apple-m5-pro-24gb.csv`) predates the R9 and font-map fixes (8374086,
5360c9f). Those fixes change the High-Level Design deck's text, so score a fresh run instead.

## Result, 10 Dec 2026: 9 / 20, QR-03 not met

Scored on the 10 Dec benchmark run (`benchmark/results/2026-12-10_apple-m5-pro-24gb.csv`, `main` at 159ff83).
Reviewer 1: Lokesh. Reviewer 2: Nandhan. Each scored alone.

| | Count |
|---|---|
| Both reviewers marked correct | 9 |
| Both marked incorrect | 10 |
| Disagreed | 1 (B02) |
| **Final correct** | **9 / 20** (pass: 17) |

**How the disagreement was settled.** Only two team members were available, so there was no third reviewer. Lokesh
(reviewer 1) settled B02 as N: the content was right, but it cited p.17 instead of the expected p.6, and the rule needs
both. Nandhan's original Y is kept in `reviewer_2_correct`.

**Why answers missed (11):**
- **Refused (4):** B01, B04, B06 and B10.
- **Expected page not cited (2):** B02 and B09.
- **Right page cited, wrong or incomplete content (5):** B03, B08, B12, B14 and B15. This is smoke-test defect 2
  (`docs/p3/notes-smoke-test.md`) showing up in the benchmark: ADR-05 checks that a citation is valid, not that the
  sentence is true.
