# QR-04: quiz question review

**QR-04 (P2 3.2):** at least 80% of generated multiple-choice questions shall have exactly one defensible correct
option. Measure: generate 30 questions, two reviewers judge each independently, pass if at least 24 of 30 are agreed
valid.

## The 30 questions

`qr04-questions.csv` holds 30 questions generated on 10 Dec 2026 by `make_question_set.py`, through the real system:
- `QuizService.create_quiz` with default settings
- `llama3.2:3b` on Ollama
- code at `e0eb3b3`

Every question has already passed the app's ADR-05 checks (`quiz_checker.py`), so these are questions a student would
actually see. The run details are in `qr04-run.json`.

All 30 come from the team's own `Study-Wise_P2_v1.0.pdf` (in `docs/p2/`), the only course material committed to the
repository, so both reviewers can open every cited page.

**Deviation from P2:** QR-04 asks for material from 3 different courses; this set uses 1. One 33-page PDF also runs low
on new questions: at temperature 0 the same request gives the same questions, so `make_question_set.py` asks for a
quiz of each size from 20 down to 1 and keeps each question text once. P3 has to report the deviation.

The near-repeats in the set (for example Q06/Q16, Q10/Q19) are real output, because only identical text is skipped.
Judge each one on its own.

## How to review

1. Two reviewers each work alone. Don't compare answers until both are done.
2. For each row, open the material at `source_page` and read the question, the four options A to D, and `key`.
3. Mark the row **valid (Y)** only if exactly one option is defensibly correct according to that page **and** it is
   the option named in `key`. Otherwise mark **N**:
   - no option is correct
   - two or more options can be defended
   - the key names the wrong option
   - the question can't be answered from the page
4. Reviewer 1 fills `reviewer_1_valid` (Y/N) and `reviewer_1_note`; reviewer 2 fills `reviewer_2_*`. A note is enough
   when you mark N ("B and C both right", "key should be C").
5. When both are done, `agreed_valid` is Y only where both said Y.

**Pass:** at least 24 rows with `agreed_valid` = Y. If the team decides a third person should settle disagreements, as
QR-03 does, write down who did it and which rows changed.

Open the CSV in Excel, Numbers or Google Sheets, and save it back as CSV (UTF-8).

## Result, 10 Dec 2026: 13 / 30, QR-04 not met

Reviewer 1: Lokesh. Reviewer 2: Nandhan. Each reviewed alone.

| | Count |
|---|---|
| Both reviewers marked valid | 11 |
| Both marked not valid | 10 |
| Disagreed | 9 (Q02, Q05, Q10, Q14, Q15, Q16, Q19, Q23, Q30) |
| **Final valid, after settling the disagreements** | **13 / 30** (pass: 24) |

**How disagreements were settled.** Only two team members were available, so there was no third reviewer. Lokesh
(reviewer 1) settled all nine using his own marks: Q15 and Q16 valid, the other seven not valid. Nandhan's original
marks are kept in the `reviewer_2_*` columns. Counted strictly as "both reviewers marked valid", the result is
11 / 30. Either count is well below 24, so the outcome doesn't depend on how the disagreements were settled.

**Why questions failed, from the reviewers' notes:**
- **Two or more defensible options:** near-duplicate wording (Q04, Q20, Q26), or more than one true statement (Q06,
  Q09, Q24, Q28).
- **Wrong key:** Q05 and Q29, both about trust zones, and Q17.
- **The cited page doesn't answer the question:** Q10, Q19, Q30 and others.

The ADR-05 checks (`quiz_checker.py`) catch malformed questions (wrong option count, blank or identical options, bad
indexes). They can't catch options that differ only in punctuation, a wrong key, or a question the page doesn't
answer. Those need either a stronger model (ADR-04) or a second model check.
