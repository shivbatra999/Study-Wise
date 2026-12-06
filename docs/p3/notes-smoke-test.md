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
citations. Lokesh repeats the run on his own course PDF before the benchmark; add the results below.

## What worked

| Step | Requirement | Result |
|---|---|---|
| Server bound to loopback only | ADR-01, QAS-03 | `lsof` on the server process after the session shows one socket: `127.0.0.1:8765 (LISTEN)`. A single snapshot, not a capture; QAS-03's 30-minute Wireshark run is still to do |
| Step (0) with no courses, create "CS 3354" | UC-01 A1, FR-04 | "You have no courses yet…", then the course opens on its Materials tab |
| Import the 33-page PDF through the file input | UC-01 (5)-(6), FR-01, QR-02 | Listed as "33 pages, Ready for questions" in **4.0 s** (QR-02 allows 90 s for 50 pages) |
| Import the same file again | UC-01 A4, FR-18 | Asked to replace; on yes, "a file with this name is already in this course" (replacement is not available until FR-18's rule and FR-06 are built; see defect 5) |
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
5. **Not built yet, shown as such.** Replacing a file on re-import (FR-18: `text_cleanup.should_replace` still says
   no, and `remove_material` is a stub), removing a material (FR-06: "This feature isn't available yet."), quiz
   history (FR-17: the same message), and PowerPoint import (FR-02: "PowerPoint import is not available yet").
6. **20-question quizzes are slow and come back short (UC-03 A7).** Measured by Nandhan on #48: one call for 20
   questions never finished in 300 s, so QuizService asks 5 per call; 20 asked gave 14 usable questions in 43 s.
   The page says how many were made.

## Raw numbers

- Import: 33 pages in 4.0 s through the page (3.8 s and 3.2 s in earlier direct runs on this and Nandhan's machine).
- Answer times through the page: 11.6 s (first question, includes loading the model), 1.5 s.
- End-to-end answer times over the 14-question set: on-topic 2.5 to 12.5 s; off-topic 0.0 s (gate).
- Quiz: 5 questions in 10.1 s.
