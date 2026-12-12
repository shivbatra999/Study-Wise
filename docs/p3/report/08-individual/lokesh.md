# §8 Individual evidence — Lokesh Reddy Penugonda


I set up the P3 skeleton (PR #45) and built the answer path end to end: `CourseLibrary` in `store.py` (PR #49), PDF extraction with pypdf (PR #50), `AnswerService` with the ADR-06 gate and relevance check (PR #51), `MaterialIngestor` and the one-transaction replacement (PRs #54, #57), and the first StudyUI page (PR #52), plus end-to-end tests E1–E6 that go through the real API (PR #58). I also ran the mutation testing (PR #74, `docs/p3/mutation/`) and built the QR-03/QR-04 scoring sheets. What I got wrong: the 3B model dropped its `[n]` markers, so `AnswerService` refused answers that were correct. Nandhan caught it reviewing PR #51; I fixed it with a stricter prompt and one repair call (PR #55, commit 26bb8b6, tests A14–A14d).
