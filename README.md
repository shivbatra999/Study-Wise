# Study-Wise 📚🧠

Study-Wise is a private, local-first AI study assistant designed to help students master their course materials. Instead of uploading your dense lecture notes, textbooks, and slide decks to a third-party cloud service, Study-Wise runs entirely on your machine. It securely parses your documents, indexes them locally, and uses a local Large Language Model (via [Ollama](https://ollama.com/)) to help you review key concepts, ask questions, and generate custom practice quizzes.

---

## Key Features

* **100% Private & Local:** All your study materials and AI interactions stay on your device. No cloud storage, external API keys, or subscriptions required.
* **Document Ingestion:** Drop in your course PDFs and PowerPoint slide decks to instantly index your curriculum.
* **Smart Quiz Generation:** Automatically generate targeted multiple-choice or short-answer practice questions based directly on your uploaded lectures.
* **Interactive Q&A:** Query your notes using Retrieval-Augmented Generation (RAG) to get precise answers grounded in your specific class materials.

---

## Running Study-Wise (P3)

Prerequisites: Python 3.10 or newer; Ollama with `llama3.2:3b` and `nomic-embed-text` pulled (only for real answers; tests do not need it).

**macOS / Linux** (Terminal: bash or zsh):

```bash
git clone https://github.com/shivbatra999/Study-Wise.git
cd Study-Wise
python3 -m venv .venv && source .venv/bin/activate   # after this, `python` means the venv's Python
pip install -r requirements.txt
python -m pytest --cov --cov-config=.coveragerc
cd backend && python -m studywise                       # open http://127.0.0.1:8765
```

**Windows** (PowerShell). Run one line at a time: Windows PowerShell 5.1 does not accept `&&`, and `source` does not exist there.

```powershell
git clone https://github.com/shivbatra999/Study-Wise.git
cd Study-Wise
python -m venv .venv
Set-ExecutionPolicy -Scope Process -ExecutionPolicy Bypass   # only for this window; needed because Windows blocks Activate.ps1 by default
.venv\Scripts\Activate.ps1                                   # prompt now starts with (.venv)
pip install -r requirements.txt
python -m pytest --cov --cov-config=.coveragerc
cd backend
python -m studywise                                          # open http://127.0.0.1:8765
```

To skip the execution-policy step in every new window, run `Set-ExecutionPolicy -Scope CurrentUser RemoteSigned` once instead.

Data is stored in `~/.studywise/` (override with `STUDYWISE_DATA_DIR`). No accounts, keys or credentials are needed.

## Course deliverables (CS 3354)

| Milestone | Where |
|---|---|
| P1 Requirements (v0.6) | Section files `00-…` to `06-…` in the repository root; diagrams in `docs/p1/diagrams` |
| P2 Analysis and High-Level Design (v1.0) | `docs/p2/` (section files and `Study-Wise_P2_v1.0.pdf`); diagrams in `docs/p2/diagrams`; tag `p2` |
| Benchmark set | `docs/benchmark` |
| Elicitation (survey, interviews) | `docs/elicitation` |
| Spike S-01 | `spikes/S-01` |
| AI use log | `data/ai-use-log.md` |
