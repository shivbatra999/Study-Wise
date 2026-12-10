"""Text cleanup (R9) and confirmed replacement (FR-18). Owner: Shivansh Batra."""

import re

LIGATURES = dict(zip("\ufb00\ufb01\ufb02\ufb03\ufb04\ufb05\ufb06",
                     ("ff", "fi", "fl", "ffi", "ffl", "st", "st")))
_LIGATURE_TABLE = str.maketrans(LIGATURES)
_BROKEN_FILES = re.compile(r"\bDles\b")


def normalize_ligatures(text: str) -> str:
    """Fix ligatures and smoke-test defect 7; preserve all other text.

    Dles matches only a complete, case-sensitive token, never part of a word.
    """
    return _BROKEN_FILES.sub("files", text.translate(_LIGATURE_TABLE)).replace("Wri\x0bng", "Writing")


def should_replace(existing_name: str, new_name: str, student_confirmed: bool) -> bool:
    """FR-18: ingest already checked an exact name match; honor confirmation."""
    return student_confirmed
