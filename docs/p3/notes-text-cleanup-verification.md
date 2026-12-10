# R9 / FR-18 verification

Owner: Shivansh Batra. Verified: 9 December 2026, Windows, Python 3.13.2.

## Instructor deck check (R9)

Read the supplied `SEKER_L15_L16_High_Level_Design.pdf` from Downloads using
pypdf 7.3.1 and the real MaterialIngestor pipeline. The PDF was not copied into
or committed to the repository. This supplied version has 38 PDF pages.

| PDF page | Raw extraction | Result |
|---|---|---|
| 8 | `Wri\x0bng` once | `Writing` |
| 10 | `Dles` seven times | All seven become `files` |
| 17 | No `Dles` in this supplied version | No matching substitution needed |
| 25 | `Dles` once | `files` |

The page-17 observation differs from docs/p3/notes-smoke-test.md defect 7.
The real import succeeded with 38 pages; every stored passage was checked for
remaining `Dles` and `Wri\x0bng`, and none remained.
Other font/extraction corruption is still visible, including `Dlter` on page 17.
This verifies the requested substitutions, not general repair of the deck's font encoding.

## Replacement check (FR-18)

Used the real CourseLibrary, MaterialIngestor, PassageIndex and AnswerService with
an in-memory SQLite store and FakeRuntimeGateway (scripted generation, fake embeddings).
Imported an old `Lecture 5.pdf`, then a changed file of the same name:

- Without confirmation, the duplicate was rejected.
- With confirmation, exactly one material remained.
- The answer cited `Lecture 5.pdf` and the model prompt contained new content,
  with no old content. The automated N13 test also verifies citation passage IDs.

This is not an Ollama answer-quality measurement or QR-04 review.

## Automated validation

Command: `.venv\Scripts\python.exe -m pytest --cov --cov-config=.coveragerc`

Result: 259 passed, 98% overall coverage, 100% coverage for text_cleanup.py.
Two unrelated warnings: Starlette/httpx deprecation and an unclosed SQLite connection.
QR-04 reviewer #2 scoring remains pending receipt of the generated question set
and its source materials.
