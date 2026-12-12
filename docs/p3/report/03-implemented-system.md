# 3 The implemented system

## 3.1 Build and run from a clean clone

| | |
|---|---|
| Prerequisites and versions | Python 3.10 or newer (tested on 3.12, 3.13 and 3.14); Git. For real answers only: Ollama with `llama3.2:3b` and `nomic-embed-text` pulled. The tests do not need Ollama. |
| Clone | `git clone https://github.com/shivbatra999/Study-Wise.git` then `cd Study-Wise` |
| Build (one command, if possible) | macOS/Linux: `python3 -m venv .venv && source .venv/bin/activate && pip install -r requirements.txt`. Windows PowerShell, one line at a time: `python -m venv .venv`; `Set-ExecutionPolicy -Scope Process -ExecutionPolicy Bypass`; `.venv\Scripts\Activate.ps1`; `pip install -r requirements.txt` |
| Run | `cd backend` then `python -m studywise`, and open http://127.0.0.1:8765 |
| Run the tests | `python -m pytest --cov --cov-config=.coveragerc` from the repository root |
| Configuration not in the repository | None required. Optional environment variables: `STUDYWISE_DATA_DIR` (default `~/.studywise`), `STUDYWISE_PORT`, `STUDYWISE_MODEL`, `STUDYWISE_OLLAMA_URL`. No accounts, keys or credentials. |
| Verified by (name, machine, date) | Lavanya Bansal, Windows 11 Pro laptop (AMD Ryzen AI 7 PRO 450, 23.7 GB RAM, PowerShell 5.1, Python 3.12.10), 10 Dec 2026. Three setup steps failed as first written; the README was fixed (PR #68). Transcript in Appendix B. |

## 3.2 Component inventory

| Component (from P2 §6.3) | What it does | Where the code is | State |
|---|---|---|---|
| StudyUI | One self-contained page: an island per course, import, chat-style answers with page chips, one-question-at-a-time quizzes, quiz history, runtime banner, night mode | `backend/studywise/static/index.html` | Complete (redesigned in PR #75) |
| LocalApi | HTTP routes on 127.0.0.1; maps errors to messages | `backend/studywise/api.py`, `__main__.py` | Complete |
| MaterialIngestor | Reads PDF and PPTX files into pages and passages; rejects bad files; replace-on-reimport | `ingest.py`, `pptx_reader.py`, `text_cleanup.py`, `pdf_font_cleanup.py` | Complete |
| AnswerService | Gate, relevance check, cited answer, citation repair (UC-02) | `answer_service.py` | Complete |
| QuizService | Generates, checks, scores and saves quizzes (UC-03) | `quiz_service.py`, `quiz_checker.py` | Complete |
| CourseLibrary | Courses, materials, removal, quiz history | `store.py` (`CourseLibrary`) | Complete |
| PassageIndex | Stores page vectors; top-k cosine search per course | `passage_index.py` | Complete |
| LocalStore | One SQLite file and its schema; overlapping requests serialized | `store.py` (`LocalStore`) | Complete |
| RuntimeGateway | The only code that calls Ollama, over loopback (implemented as `OllamaGateway`) | `runtime_gateway.py` | Complete |

## 3.3 Deviations from the approved design

| What the design said | What the code does | Why, and who decided |
|---|---|---|
| S-01 extracted PDF text with PyMuPDF | pypdf (BSD) | PyMuPDF is AGPL-3.0, which conflicts with CON-04. Lokesh, PR #50. |
| ADR-06: gate, relevance check, then a cited answer | Adds one repair call when the 3B answer has no valid `[n]` citation | Real-model runs showed correct answers refused for missing markers. Lokesh, PR #55, reviewed by Nandhan. |
| P2 did not mention proxies | `OllamaGateway` ignores `HTTP_PROXY`/`HTTPS_PROXY` | A proxy setting could send prompts off the device (CON-01). Found in the review of PR #47 posted from Lokesh's account (drafted with Claude Code and reproduced before posting, §9); fixed by Nandhan. |
| QuizService: one request for the whole quiz | Large quizzes are requested in batches, each from different pages | The 3B model did not finish a 20-question reply in one call. Nandhan, PR #48. |
| P2 assumed one request at a time on one laptop | `LocalStore` serializes overlapping writes, and a replacement stays in one piece when another request commits at the same time | The redesigned UI sends requests in parallel and overlapping writes crashed. Nandhan, PR #75 (819cc0f, then 34acc4e after review); tests K1–K2. |
| P2 StudyUI wireframe: one page with tabs | Same single page, restyled: an island per course, chat-style answers, one question at a time, night mode | Usability of the demo build. Nandhan, PR #75, merged after the first code freeze (453af1d). No requirement changed. |
| R9: clean ligatures after extraction | Also repairs two verified font maps in the High-Level Design deck before extraction (`pdf_font_cleanup.py`), which changed `ingest.py` | Ligature mapping alone could not fix "Dles". Shivansh, commit 5360c9f, pushed directly to `main` without review (a process deviation). |
| P2 4.4: every change through a reviewed PR | Four of Shivansh's commits went straight to `main` | Recorded rather than rewritten; reviewed afterwards in PR #66. |
