# §8 Individual evidence — Shivansh Batra

I worked on R9 text cleanup and the FR-18 confirmation rule for replacing imported files. In `text_cleanup.py`, I added Unicode ligature conversions and fixes for the broken strings “Dles” and “Wri\x0bng”. My initial text-level fixes did not cover all the corruption in the High-Level Design deck. After checking the real PDF, I added `pdf_font_cleanup.py` to repair five verified font maps before extraction. These repairs require an exact font-name and map-hash match, so they apply only to the known maps.

For FR-18, I implemented the rule that allows replacement only after the student confirms. I added tests and documented the real-deck import and replacement checks. I also fixed a Windows encoding error by making the UI tests read `index.html` as UTF-8.

The work can be verified in commits 8374086, 64a12f1, 8f5a432 and 5360c9f; `tests/test_text_cleanup.py`, `tests/test_pdf_font_cleanup.py` and `tests/test_ingest.py`; and `docs/p3/notes-text-cleanup-verification.md`. I pushed those four commits directly to `main`, and Lokesh reviewed them afterwards in PR #66.
