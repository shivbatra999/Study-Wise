"""Writes the committed test PDFs in this folder. All text is written by the team for testing;
no lecture slides or other instructor material are used (SH2).

Run from the repository root:  python tests/fixtures/make_fixtures.py
"""

import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))

from pdf_factory import IMAGE, write_pdf  # noqa: E402

# FR-01: a short text PDF with known page contents. Page topics are distinct, so retrieval tests can
# tell the pages apart.
THREE_PAGES = [
    ["Coupling and cohesion",
     "Coupling measures how much one module depends on another.",
     "Low coupling means a change in one module rarely forces a change in another."],
    ["Use cases",
     "A use case names a primary actor and the goal the actor wants to reach.",
     "Alternate flows describe what happens when a step cannot complete."],
    ["Architecture decision records",
     "An architecture decision record states the context, the options considered,",
     "the decision, and its consequences."],
]

# FR-03: pages that are pictures only, like a scanned handout with no text layer.
IMAGE_ONLY = [IMAGE, IMAGE]


def main() -> None:
    write_pdf(HERE / "three-pages.pdf", THREE_PAGES)
    write_pdf(HERE / "image-only.pdf", IMAGE_ONLY)
    # FR-16 / UC-01 A3: a file named .pdf that is not a PDF at all (damaged download, renamed file).
    (HERE / "not-a-pdf.pdf").write_bytes(b"This is a plain text file that was renamed to .pdf\n")


if __name__ == "__main__":
    main()
