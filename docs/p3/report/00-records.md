# 0 Records

## 0.1 Revision history

| Version | Date | Author | Summary of change |
|---|---|---|---|
| 0.6 | 18 Oct 2026 | Team | P1 baseline (requirements) |
| 1.0 | 8 Nov 2026 | Team | P2 baseline: use-case analysis and high-level design (tag `p2`) |
| 2.0 | 11 Dec 2026 | Team | P3 final: implemented system, testing evidence, traceability, limitations (code tag `p3`) |

## 0.2 Individual contribution record for P3

PR and commit numbers refer to `github.com/shivbatra999/Study-Wise`. Commit counts are non-merge commits from tag `p2` to tag `p3`.

| Team member | What this person produced for P3 (sections and files) | Evidence | Verifiable at |
|---|---|---|---|
| Lokesh Reddy Penugonda | P3 skeleton and interfaces; `CourseLibrary` (`store.py`, FR-04/05); PDF extraction and `MaterialIngestor` (`ingest.py`, FR-01/03, the one-transaction replacement for FR-18); `AnswerService` (`answer_service.py`, FR-07/08/09, ADR-06) with the citation prompt and repair call; the first StudyUI page (PR #52); end-to-end tests E1–E6; smoke-test notes; QR-03/QR-04 sheets and results (reviewer 1); mutation testing (PR #74). Report: drafted every section with Claude (§9); slide deck and video script | PRs #45, #49–#52, #54–#58, #61, #62, #65, #69, #70, #72–#74 (18 authored); reviews on #46–#48, #53, #59, #60, #63, #64, #66–#68, #71; 22 commits | Repository; PR pages; `docs/p3/mutation/` |
| Nandhan Alahari | `PassageIndex` (`passage_index.py`, ADR-03); `RuntimeGateway` implementation `OllamaGateway` (`runtime_gateway.py`, ADR-02, FR-15) including the proxy fix; `QuizService` (`quiz_service.py`, FR-10/12/13/14); benchmark script and runs (`benchmark/`); S-01 rerun; QR-03/QR-04 reviewer 2; the StudyUI redesign and the concurrent-request fix (PR #75, tests K1–K2); merged most PRs. Report: reviewed every section line by line; matched the slide design to the app | PRs #46–#48, #53, #59, #60, #71, #75 (8 authored); reviews on 17 of Lokesh's PRs; 17 commits | Repository; PR pages; `benchmark/results/` |
| Lavanya Bansal | PowerPoint import and PDF open check (`pptx_reader.py`, FR-02, FR-16) with `tests/test_pptx_reader.py` (D1–D13); the Windows clean-clone test, its full transcript and the Windows setup steps in the README; a real-runtime check on a CPU-only laptop. Report: checked §3.1 and her §8 entry | PRs #64, #68; 5 commits; plus PR #76 (830e258, test D14), merged after tag `p3` | Repository; `docs/p3/notes-clean-clone-windows.md` |
| Shivansh Batra | R9 text repair (`text_cleanup.py`, `pdf_font_cleanup.py`) and the confirm-before-replace rule of FR-18, with `tests/test_text_cleanup.py` and `tests/test_pdf_font_cleanup.py`; real-deck verification notes; the Windows test-encoding fix (64a12f1). Report: checked §3.3 and his §8 entry | PR #66; commits 8374086, 64a12f1, 8f5a432, 5360c9f pushed directly to `main` (see §3.3), plus ed90e9d | Repository; `docs/p3/notes-text-cleanup-verification.md` |
| Pranab Neupane | Remove material (FR-06) and quiz history (FR-17): three methods in `store.py`, with `tests/test_fr06_fr17.py` (F1–F7). Report: checked his §8 entry | PR #63; 2 commits | Repository; PR #63 |
| Malik Coleman | ADR-05 quiz-question checks (`quiz_checker.py`, QR-04, FR-14) with `tests/test_quiz_checker.py` (36 cases). Report: checked his §8 entry | PR #67; 1 commit | Repository; PR #67 |

## 0.3 Where your evidence lives

| | |
|---|---|
| Repository URL (code, tests, diagram sources) | https://github.com/shivbatra999/Study-Wise |
| Access: public, or instructor has read access? | Public |
| Document collaboration platform, if not Git | This report was drafted outside Git, in Lokesh's Claude chat session (declared in §9), exported to Word and PDF, and shared with the team for review; every number in it is traced to a file or commit in the repository |
| Appendix A supplied? (required if the row above is filled) | Yes |

## 0.4 Changes since P2

| P2 feedback or finding | What we changed | Where to see it |
|---|---|---|
| P2 feedback: "the evidence column in 9.1 is empty for a run of early requirements, so the matrix traces design without yet pointing at anything" | Every row of the P3 matrix names a code location and a test ID or measured result, or says NOT IMPLEMENTED / NO EVIDENCE | §5.1 |
| P2 feedback praised the non-author self-review | Kept: the clean-clone test was run by a member who did not write the instructions, on her own Windows laptop; every PR from #45 to #75 received a review from another member (for #63 only after it was merged; several reviews drafted with Claude Code, §9), and PR #75 was changed after review (34acc4e) | Appendix B; §0.2 |
| P2 feedback praised S-01 naming exact versions and machine | Kept: every benchmark run records Ollama version, models, machine, RAM and commit | `benchmark/results/*_summary.json`; §4.4 |
| P2 feedback praised the AI-use declaration | Kept and extended: one row per working session in `data/ai-use-log.md`, matching the commits (co-author lines where the tool added them; see §9); §9 adds the sessions not yet in that file | §9 |
| P2 plan 10.2 / risk R1: rerun S-01 on a 16 GB laptop | Not done. Lavanya's 16 GB i5-1235U Windows laptop matches the reference specification and was used on 9 Dec for the PowerPoint real-runtime check, but the QR-01 benchmark was not run on it; the 8 GB laptop used for S-01 is no longer available. P3 measurements ran on a 24 GB Apple M5 Pro and an 18 GB M3 Pro (stronger than the reference laptop) and on a CPU-only Windows laptop | §4.4, §5.2, §6 |
| ADR-04 (8B only after a 16 GB run) | Default stays `llama3.2:3b`. The app never runs 8B; only the spike script compared 3B and 8B, on the 24 GB laptop (PR #60) | `spikes/S-01/README.md` |
| Open question Q1 (students preferred labelled general-knowledge answers, CH-19) | Team decision: stay materials-only. FR-07 and FR-09 are unchanged and off-topic questions are refused | §2.2 |
| Open question Q6 (marking short answers) | Short-answer quizzes (FR-11, COULD) were not built, so the baseline answer (not marked, model answer shown) was never exercised | §2.2 |
| P2 deployment chose PyMuPDF in S-01 | Replaced by pypdf because PyMuPDF is AGPL-3.0 (CON-04) | §3.3 |
| Tag `p3` was first placed on 453af1d (10 Dec) and moved to afba414 on 11 Dec, within the extended deadline. `docs/p3/mutation/README.md` and Lokesh's 10 Dec AI-use row still call 453af1d "tag p3"; the slides quote freeze figures where noted | Two reviewed PRs merged after 453af1d: #74 (mutation testing, documentation only) and #75 (UI redesign and a concurrent-request fix). Tag `p3` points at the merge of #75; the benchmark and mutation runs were made on earlier commits and are labelled with them. PR #76 (Lavanya's fix for defect D7) merged to `main` after the tag and is not in the tagged code | §3.3, §4.4, §4.5, §4.7 |
