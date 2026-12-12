# 10 Appendices

## Appendix A — Collaboration evidence

Code, tests and diagram sources were produced in the Git repository (PRs #45 to #75). This report was written outside Git: drafted in Lokesh's Claude chat session, exported to Word and PDF, and reviewed by the team. The confirmations listed below were given in the team chat; screenshots with names and times are attached after this table.

| Member | Date | Section written or reviewed | Where this is shown |
|---|---|---|---|
| Lokesh Reddy Penugonda | 10–11 Dec 2026 | Drafted all sections with Claude (§9) | §9 first row; draft shared with the team on 11 Dec |
| Nandhan Alahari | 11 Dec 2026 | Reviewed every section line by line | Review comments returned to Lokesh on 11 Dec |
| Lavanya Bansal | 11 Dec 2026 | Checked §3.1, Appendix B, her §0.2 row and §8 entry | Confirmation to Lokesh, 11 Dec |
| Shivansh Batra | 11 Dec 2026 | Checked §3.3 (R9, direct commits), his §0.2 row and §8 entry | Confirmation to Lokesh, 11 Dec |
| Pranab Neupane | 11 Dec 2026 | Checked his §0.2 row and §8 entry | Confirmation to Lokesh, 11 Dec |
| Malik Coleman | 11 Dec 2026 | Checked §4.5, his §0.2 row and §8 entry | Confirmation to Lokesh, 11 Dec |

[Insert screenshots of each member's confirmation in the team chat, showing names and times]

## Appendix B — Clean-clone build transcript

Run by Lavanya Bansal, who did not write the setup instructions, on her own Windows 11 Pro laptop on 10 December 2026, from an empty folder, following the README at commit `7f088e1`. The full, unedited output is `docs/p3/clean-clone-windows-terminal.txt` (214 lines); below are the clone, the three failures, and the result, with the package-download, pytest-progress and coverage-table lines trimmed. The corrected Windows block (PR #68) was not re-run from an empty folder afterwards.

```
PS C:\Users\lavan> git clone https://github.com/shivbatra999/Study-Wise.git
Cloning into 'Study-Wise'...
remote: Enumerating objects: 638, done.
remote: Counting objects: 100% (234/234), done.
remote: Compressing objects: 100% (124/124), done.
remote: Total 638 (delta 139), reused 133 (delta 97), pack-reused 404 (from 1)
Receiving objects: 100% (638/638), 4.21 MiB | 9.64 MiB/s, done.
Resolving deltas: 100% (257/257), done.
PS C:\Users\lavan> cd Study-Wise
PS C:\Users\lavan\Study-Wise> python -m venv .venv && source .venv/bin/activate
At line:1 char:22
+ python -m venv .venv && source .venv/bin/activate
+                      ~~
The token '&&' is not a valid statement separator in this version.
    + CategoryInfo          : ParserError: (:) [], ParentContainsErrorRecordException
    + FullyQualifiedErrorId : InvalidEndOfLine

PS C:\Users\lavan\Study-Wise> python -m venv .venv
PS C:\Users\lavan\Study-Wise> source .venv/bin/activate
source : The term 'source' is not recognized as the name of a cmdlet, function, script file, or operable program. Check the spelling of the name, or if a path
was included, verify that the path is correct and try again.
At line:1 char:1
+ source .venv/bin/activate
+ ~~~~~~
    + CategoryInfo          : ObjectNotFound: (source:String) [], CommandNotFoundException
    + FullyQualifiedErrorId : CommandNotFoundException

PS C:\Users\lavan\Study-Wise> .venv\Scripts\Activate.ps1
.venv\Scripts\Activate.ps1 : File C:\Users\lavan\Study-Wise\.venv\Scripts\Activate.ps1 cannot be loaded because running scripts is disabled on this system. For
more information, see about_Execution_Policies at https:/go.microsoft.com/fwlink/?LinkID=135170.
At line:1 char:1
+ .venv\Scripts\Activate.ps1
+ ~~~~~~~~~~~~~~~~~~~~~~~~~~
    + CategoryInfo          : SecurityError: (:) [], PSSecurityException
    + FullyQualifiedErrorId : UnauthorizedAccess
PS C:\Users\lavan\Study-Wise> Set-ExecutionPolicy -Scope Process -ExecutionPolicy Bypass
>> .venv\Scripts\Activate.ps1
(.venv) PS C:\Users\lavan\Study-Wise> pip install -r requirements.txt
Collecting fastapi<1,>=0.110 (from -r requirements.txt (line 2))
   [... pip install output trimmed: all packages installed ...]
(.venv) PS C:\Users\lavan\Study-Wise> python -m pytest --cov --cov-config=.coveragerc
TOTAL                                     799     17    176      3    98%
314 passed, 1 warning in 21.78s
(.venv) PS C:\Users\lavan\Study-Wise> cd backend
>> python -m studywise
INFO:     Application startup complete.
INFO:     Uvicorn running on http://127.0.0.1:8765 (Press CTRL+C to quit)
```

The three failures (`&&`, `source`, the blocked activation script) led to the Windows setup block now in the README (PR #68). Without Ollama running, the status endpoint named both missing models and the fix-it steps, and the app did not crash (`docs/p3/notes-clean-clone-windows.md`).

## Appendix C — Repository map

```
Study-Wise/
├── backend/studywise/    application code (api, store, ingest,
│   │                     answer/quiz services, passage index,
│   │                     runtime gateway, text cleanup)
│   └── static/           the UI page (index.html)
├── tests/                352 tests, fake runtime, PDF factory
├── benchmark/            benchmark script and results
├── spikes/S-01/          P2 spike and its 3B/8B rerun
├── docs/
│   ├── benchmark/        20 questions + off-topic set
│   ├── elicitation/      survey and interviews (P2)
│   ├── p1/  p2/          earlier milestones and diagrams
│   └── p3/               smoke tests, clean clone, mutation,
│                         QR-03/QR-04 scoring
├── data/ai-use-log.md    AI-use log
├── 00-…06-*.md           P1 section files
└── README.md  requirements.txt  pytest.ini  .coveragerc
```
