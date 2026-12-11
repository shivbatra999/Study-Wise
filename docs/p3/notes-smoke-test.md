# Real-runtime smoke test (P3)

Owner: Lokesh Reddy Penugonda. Date: 5 Dec 2026. Purpose: run the whole system once against the real local runtime,
the way a student would, and write down what worked and what broke. Problems found here feed the P3 known-defects table.

## Setup

| Item | Value |
|---|---|
| Code | `main` at the merge of PRs #45 to #55, plus #56 (quiz answers after submitting), not yet merged at the time |
| Runtime | Ollama 0.40.19, models `llama3.2:3b` (ADR-04) and `nomic-embed-text` only; no 8B model installed |
| Machine | MacBook Pro, Apple M3 Pro, 18 GB, macOS 26.7 |
| Start | `cd backend && python -m studywise`, data in a fresh `STUDYWISE_DATA_DIR` |
| Material | `docs/p2/Study-Wise_P2_v1.0.pdf` (33 pages, written by the team; no instructor material, SH2) |
| How | A scripted student session in headless Chrome over the DevTools protocol: every step below went through the real page (`static/index.html`), including choosing the file in the file input |

The P2 PDF is denser than lecture slides and full of bracketed IDs (`[ADR-02]`, `FR-15`), so it is a hard case for
citations. The run was repeated the same evening on the two benchmark decks (second run, below).

## What worked

| Step | Requirement | Result |
|---|---|---|
| Server bound to loopback only | ADR-01, QAS-03 | `lsof` on the server process after the session shows one socket: `127.0.0.1:8765 (LISTEN)`. A single snapshot, not a capture; QAS-03's 30-minute Wireshark run is still to do |
| Step (0) with no courses, create "CS 3354" | UC-01 A1, FR-04 | "You have no courses yet…", then the course opens on its Materials tab |
| Import the 33-page PDF through the file input | UC-01 (5)-(6), FR-01, QR-02 | Listed as "33 pages, Ready for questions" in **4.0 s** (QR-02 allows 90 s for 50 pages) |
| Import the same file again | UC-01 A4, FR-18 | Asked to replace; on yes, "a file with this name is already in this course" (replacement waits on FR-18's rule; see defect 5) |
| "What is the default answer model, and why was the 8B model rejected?" | UC-02, FR-07, FR-08, QR-01 | Correct: 3B model; the 8B model took 486 s to load and froze the laptop. Cites **p. 3 and p. 27**. **11.6 s** |
| "What does LocalApi bind to, and why?" | UC-02, FR-08 | Binds to 127.0.0.1, cites **p. 21**, 1.5 s; but the reason given is wrong (defect 2) |
| "Who won the 2022 World Cup?" | FR-09, ADR-06 | "No material in this course covers this question." (refused at the gate, no model call) |
| 5-question quiz from the PDF | UC-03, FR-10, FR-12 | 5 questions, 4 options each, in **10.1 s** |
| Submit with every first option chosen | FR-13, FR-14 | **2 / 5**; each question shows the correct option ✓, the student's wrong choice struck through, and "Source: Study-Wise_P2_v1.0.pdf, p. N" |
| Runtime unreachable (second instance pointed at a closed port, so the real Ollama was left running) | FR-15, QAS-04 | `/ask` answers 503 with the three fix-it steps in **0.003 s** (QAS-04: 5 s); the banner lists the steps and the missing models; the imported material is still listed and ready |
| Page errors | | None in the browser console during the session |

## What broke or is weak (candidates for the known-defects table)

1. **Correct answers refused (FR-09 vs QR-03).** On 8 on-topic and 6 off-topic questions about the P2 PDF, end to
   end: **4 of 8 on-topic answered** with a valid citation, **6 of 6 off-topic refused** (all at the 0.55 gate),
   slowest answer 12.5 s. Of the 4 misses, 3 were refused by the ADR-06 yes/no relevance check and 1 fell below the
   gate ("Why was pypdf chosen instead of PyMuPDF?", best score 0.496). For two of the three relevance refusals the
   top 3 pages did not contain the answer, so retrieval is part of the cause. Five wordings of the relevance check
   were tried; none beat the current one (best: 4/8 on-topic YES with 6/6 off-topic NO). Earlier the same day,
   "Which licence does pypdf have?" was refused at the gate with 0.537 although P2 6.1 states it. Likely fix after
   P3: passages smaller than one page (ADR-04 consequences, R2).
2. **A cited answer with a wrong reason (QR-03).** "What does LocalApi bind to, and why?" correctly says 127.0.0.1
   and cites p. 21, but explains that this keeps out "external programs on the same laptop". P2 says the opposite:
   binding to loopback keeps the campus network out, and other programs on the same laptop *can* reach the port,
   which is why every request is validated (ADR-01, R7). ADR-05 checks that a cited passage was sent, not that the
   sentence is true; QR-03's two-reviewer scoring is what catches this.
3. **Citations missing on the 3B model (FR-08), fixed in #55.** Before #55, the model often answered correctly but
   with no `[n]` marker or with the document's own IDs (`[ADR-02; QAS-04; FR-15]`), and ADR-05 then refused the
   answer: 0 of 4 answered in Nandhan's run, 3 of 8 answers kept a valid citation in Lokesh's. #55 moved the rules
   after the passages and adds one repair call (ADR-05 (c)): 8 of 8 answers keep a valid citation at the prompt
   level. Limitation: a marker added by the repair call names a passage that was sent, but may not be the best page.
4. **Quiz question with two defensible options (QR-04).** "What is the requirement for the UC-01 use case?" marks
   FR-04 correct, but FR-01, FR-03 and FR-05 also trace to UC-01 and FR-05 was one of the options. Another question,
   "What is the name of the external system that executes the local LLM runtime?", expects "Ollama runtime", while
   P2 names external systems by role. The QR-04 review of 30 questions will measure how often this happens.
5. **Not built at the time of this run, shown as such.** Removing a material (FR-06), quiz history (FR-17),
   PowerPoint import (FR-02) and replacing a file on re-import (FR-18) answered "This feature isn't available yet." or
   a clear refusal, never a crash. *Update 10 Dec:* all four are now built: FR-18 and R9 by Shivansh (8374086),
   FR-06 and FR-17 by Pranab (#63), FR-02 and FR-16 by Lavanya (#64), and the full ADR-05 quiz checks by Malik (#67).
   Lavanya's Windows clean-clone run (`notes-clean-clone-windows.md`) imported a `.pptx` and got a correct answer
   citing the right slide with the real model.
6. **20-question quizzes are slow and come back short (UC-03 A7).** Measured by Nandhan on #48: one call for 20
   questions never finished in 300 s, so QuizService asks 5 per call; 20 asked gave 14 usable questions in 43 s.
   The page says how many were made.

## Raw numbers

- Import: 33 pages in 4.0 s through the page (3.8 s and 3.2 s in earlier direct runs on this and Nandhan's machine).
- Answer times through the page: 11.6 s (first question, includes loading the model), 1.5 s.
- End-to-end answer times over the 14-question set: on-topic 2.5 to 12.5 s; off-topic 0.0 s (gate).
- Quiz: 5 questions in 10.1 s.

## Second run: the two benchmark decks (5 Dec 2026, evening)

Same machine and runtime; code: `main` plus #56 and #57 (not yet merged). Material: Lokesh's copies of
`SEKER_L13_L14_Use_Case_Analysis.pdf` and `SEKER_L15_L16_High_Level_Design.pdf`, the decks `docs/benchmark` was written
from. They are instructor material and are not committed (SH2, CH-15); only page numbers and timings are recorded here.

**Through the page (headless Chrome):** both decks chosen together in the file input and imported in **3.5 s**,
listed as 33 and 38 pages (71 in total, as in S-01). Re-importing one gave the UC-01 A4 question. B20 ("five headings of
an architecture decision record") was answered correctly with the expected **p. 28** in 5.3 s; B02 was answered with
the expected content but cited **p. 17**, not the expected p. 6. "Who won the 2022 World Cup?" was refused. A 5-question
quiz came back in 10.3 s with questions and sources from both decks (FR-12); no page errors.

**Benchmark preview through the API** (all 20 questions from `docs/benchmark/benchmark.csv`, then its 5 off-topic
questions, in one course holding only the two decks). This is a preview for the known-defects table, **not the QR-03
result**: QR-03 needs two reviewers to mark each answer against `expected_answer`; here only "was the expected page
cited" was checked by script.

| Measure | This run | S-01 (P2 section 8) | Requirement |
|---|---|---|---|
| Answered (not refused) | 14 / 20 | n/a | |
| Expected page among the citations | **11 / 20** | expected page retrieved for 17 / 20 | QR-03: at least 17 / 20 correct *and* cited at the listed page |
| Off-topic refused | **5 / 5**, all at the gate in 0.0 s | 4 / 5 (the TCP question was answered) | FR-09: 5 / 5 |
| 18th-fastest answer | **6.6 s** (median 4.1 s, slowest 7.6 s) | 15.1 s (median 7.4 s) | QR-01: at most 20 s |

Per question: expected page cited for B03, B05, B07, B08, B11, B13, B15, B16, B17, B19, B20. Answered but citing another
page: B02 (cited p. 17, expected p. 6), B09 (p. 4, expected p. 11), B14 (p. 32, expected p. 13). Refused: B01, B04 (at the
gate), B06, B10, B12, B18.

7. **R9 is live: broken ligatures in the Chapter 8 deck.** The stored text of `SEKER_L15_L16_High_Level_Design.pdf` has
   "Dles" for "files" on pages 10, 17 and 25, and the coupling page (p. 8) reads "Wri\x0bng" for "Writing" (the "ti"
   ligature comes out as a control character). B12 ("five levels of coupling", p. 8) is refused, the same miss S-01
   attributed to this page. `text_cleanup.normalize_ligatures` (Shivansh, R9) is still the pass-through default; this
   page and these strings are the real broken inputs its tests can use as oracles.
   *Update 9 Dec:* fixed in `text_cleanup.normalize_ligatures` (Shivansh): the Unicode ligatures U+FB00 to U+FB06,
   "Dles" as a whole word only, and "Wri\x0bng"; `tests/test_text_cleanup.py` uses these strings as oracles. Not yet
   re-measured on the decks, so B12's refusal may or may not be gone.
8. **QR-03 is not met yet on the preview (11 / 20 against 17).** Six questions are refused (defect 1's relevance
   check and gate, plus defect 7) and three cite a different page from the answer key. QR-01 and FR-09 pass with room
   to spare, so the remaining budget (13 s on the 18th-fastest answer) can go to retrieval fixes (smaller passages,
   more than 3 pages) before any larger model, as ADR-04 already says.
