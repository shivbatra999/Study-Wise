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
Other font/extraction corruption was initially visible, including `Dlter` on page 17. See the extended verification below for the subsequent font-map repair.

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

Initial result: 259 passed, 98% overall coverage, 100% coverage for text_cleanup.py.
Two unrelated warnings: Starlette/httpx deprecation and an unclosed SQLite connection.
QR-04 reviewer #2 scoring remains pending receipt of the generated question set
and its source materials.

## Extended font-map repair and verification

The subsequent full-deck investigation found five broken ToUnicode maps. Some
ligature glyphs map to ordinary spaces or punctuation, which cannot safely be
repaired after extracting plain text. `pdf_font_cleanup.py` therefore repairs
only these five exact maps in the in-memory PDF reader, before extraction.
Both the font name and the SHA-256 digest of the complete original map must match.
The PDF is never rewritten. No new production dependency is required.

Verified PDF-code corrections:

| Font | PDF character codes and corrected text |
|---|---|
| Carlito-Regular | 40: ti; 64: fi; 66: tt; 69: ff; 6a: ft; 73: fl; 80: tf |
| Carlito-Bold | 46: ti; 4b: tt; 4d: fl; 62: ff; 63: ft; 65: fi |
| Carlito-Italic | 2b: ti; 48: fi; 5c: ft; 67: tt; 68: ffi |
| Carlito-BoldItalic | 29: fi; 3a: ti |
| Caladea-Italic | 40: fl |

Codes are hexadecimal and font-specific. Real spaces, parentheses and capital
letters use different codes and remain unchanged. The generic text normalizer
retains its original narrow behavior for other PDFs and PowerPoint text.
Unknown maps, including other versions of the same font, remain untouched.

Read all 38 pages through the real extraction and ingestion pipeline. Checked
corrected text examples on pages 1, 8, 10, 17, 20, 21 and 25, searched every page
for the known remaining corruption patterns, and checked for invalid control
characters. These checks passed. Page 17 now has the corrected filter/flow text.
This verifies the observed ligature defects in this supplied PDF; it is not a
claim that PDF extraction preserves every layout or repairs arbitrary PDFs.

Reimported this real deck: the unconfirmed duplicate was rejected; confirmed
replacement left one copy and removed all passages belonging to the old copy.
A scripted-model citation check returned corrected page 8. This check used the
full corrected page as its query so fake bag-of-words retrieval was deterministic;
a short natural-language query falls below the fake embedding similarity gate.
It does not measure real-model retrieval or answer quality. The separate
Lecture 5.pdf acceptance test covers changed content.

Source PDF SHA-256, unchanged before/after:
`3d4c016c732c204bcf6b3f37e57aae2f280ca530bff39aa4e7850b4cbecfa7fd`.

Final validation: 285 tests passed, 98% overall coverage. Synthetic PDF tests
exercise the verified glyph repairs, unknown-map safety, real-letter preservation,
repeated calls and missing/indirect font resources. The instructor PDF is not a
fixture and is not committed. QR-04 independent scoring still needs the question
set and source materials.

After integrating the team's FR-06/FR-17 changes from origin/main, the combined
suite passed: 292 tests, 98% overall coverage, one Starlette/httpx deprecation
warning. No SQLite resource warning appeared in this final run.
