# Clean-clone test on Windows

Owner: Lavanya. Run: 10 December 2026, Windows 11 Pro (10.0.26200), Windows PowerShell 5.1, Python 3.12.10.

Fresh `git clone` of `main` at `7f088e1` (after PR #65) into a new folder, following the README's "Running Study-Wise (P3)" steps exactly as written.

Full terminal output, from `git clone` to the running server: [clean-clone-windows-terminal.txt](clean-clone-windows-terminal.txt) (copied unedited from the PowerShell window; it ends while the server is still running).

## Results

| Step | Result |
|---|---|
| `git clone` | OK |
| `python -m venv .venv && source .venv/bin/activate` | **Failed.** PowerShell 5.1 rejects `&&` ("not a valid statement separator") |
| `source .venv/bin/activate` (run alone) | **Failed.** `source` is not a PowerShell command, and Windows venvs have no `bin` folder |
| `.venv\Scripts\Activate.ps1` | **Failed** on first try: "running scripts is disabled on this system" (all execution policies were `Undefined`, the Windows default). Worked after `Set-ExecutionPolicy -Scope Process -ExecutionPolicy Bypass` |
| `pip install -r requirements.txt` | OK (fastapi 0.166.0, uvicorn 0.56.0, pypdf 7.3.1, python-pptx 1.0.2, pytest 9.2.0, pytest-cov 7.1.0) |
| `python -m pytest --cov --cov-config=.coveragerc` | **314 passed**, 98% line and branch coverage, 1 warning (below) |
| `cd backend` then `python -m studywise` | OK. `GET /` returns 200, `GET /health` returns `{"ok":true}` |
| Data folder | `~/.studywise/studywise.db` created on first start |
| Without Ollama | `GET /api/runtime-status` returns `available: false`, names both missing models and gives the `ollama serve` and `ollama pull` steps, with no crash |

## Changes made

- README: separate macOS/Linux and Windows (PowerShell) setup blocks; the Windows block runs one command per line and includes the execution-policy step.

## Real runtime (Ollama), same clone, same day

Run after the clean-clone steps above, to check the whole system with the real model on this machine.

| Item | Value |
|---|---|
| Machine | AMD Ryzen AI 7 PRO 450, 23.7 GB RAM (11 GB free at the start), Radeon 860M; Ollama used the CPU only (it reports no supported GPU) |
| Runtime | Ollama 0.40.21 (installed with `winget install Ollama.Ollama`), `llama3.2:3b` and `nomic-embed-text` |
| App | `main` at `7f088e1`, default settings (60 s request timeout), fresh `STUDYWISE_DATA_DIR`, port 8766 |
| Material | `docs/p2/Study-Wise_P2_v1.0.pdf` (team-written, committed) and a `.pptx` made from it (one text box per page, 33 slides, not committed) |
| How | A script calling the same HTTP API the page uses; questions are the ones in `notes-smoke-test.md`, so the results compare with Lokesh's 5 Dec run |

| Step | Requirement | Result | Time |
|---|---|---|---|
| Import P2 PDF | FR-01, QR-02 | 33 pages, ready | 19.3 s |
| "What is the default answer model, and why was the 8B model rejected?" (first question, includes model load) | FR-07, FR-08 | Correct: 3B model; 8B took 486 s to load and froze the laptop. Cites **p. 27**. The first sentence is muddled ("chosen ... due to its performance on a 3B-class model") | 55.1 s |
| "What does LocalApi bind to, and why?" | FR-08 | 127.0.0.1, cites **p. 21**, but the reason is wrong: the same mistake as smoke-test defect 2 | 36.5 s |
| "Who won the 2022 FIFA World Cup?" | FR-09 | "No material in this course covers this question." | 0.0 s |
| 5-question quiz from the PDF | FR-10, FR-12 | 5 questions, 4 options each | 36.4 s |
| Submit, first option each | FR-13, FR-14 | 3 / 5, every question shows its correct option and a page citation | 0.0 s |
| Import the `.pptx` | FR-02 | 33 slides, ready | 16.2 s |
| Same model question on the `.pptx` | FR-02, FR-08 | Correct, cites **slide 27** of `P2_as_slides.pptx` | 49.5 s |

Findings:

- **Answers take 36 to 55 s on this CPU-only laptop.** QR-01 asks for 90% within 20 s. This is not the QR-01 benchmark (different material, 3 questions), but it suggests QR-01 is not met without a supported GPU. The slowest answer, 55.1 s, was 5 s short of the default 60 s timeout, so a slower laptop would see timeouts.
- **Ollama on Windows hung at "discovering available GPUs..."** right after install, so no request was answered. Stopping it and starting `ollama serve` with `OLLAMA_VULKAN=0` fixed it. Not retried with Vulkan on, so the cause is not confirmed.
- Smoke-test defect 2 (right citation, wrong reason for the loopback binding) still happens on this machine.

## Still to test

- QR-01 and QR-03 on the benchmark set: the two lecture decks are instructor material, not committed, and not on this laptop.

## Other observations (no change in this PR)

- pytest warns `StarletteDeprecationWarning: Using httpx with starlette.testclient is deprecated; install httpx2 instead`. It comes from FastAPI's test client with the current FastAPI/Starlette releases; the tests still pass. `requirements.txt` has no upper bound on these packages, so a future Starlette release could turn this into a failure.
