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

## Not covered by this run

- Answers and quizzes with the real model: Ollama was not installed on this machine for this run. The real-runtime check of PowerPoint import and slide citations on Windows was done for PR #64 (see `data/ai-use-log.md`, 9 Dec 2026).

## Other observations (no change in this PR)

- pytest warns `StarletteDeprecationWarning: Using httpx with starlette.testclient is deprecated; install httpx2 instead`. It comes from FastAPI's test client with the current FastAPI/Starlette releases; the tests still pass. `requirements.txt` has no upper bound on these packages, so a future Starlette release could turn this into a failure.
