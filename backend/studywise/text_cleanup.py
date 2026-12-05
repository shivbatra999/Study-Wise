"""Text clean-up after extraction, and the replace-on-reimport rule.

Owner: Shivansh Batra. Risk R9 (broken ligatures, found in S-01) and FR-18.
"""

# R9: S-01 found the Chapter 8 deck extracts "files" as "Dles". Start with the Unicode ligature
# characters (U+FB00 to U+FB06) and any deck-specific substitutions you confirm by extracting
# the real decks. Every substitution needs a test with the real broken input as the oracle source.
LIGATURES = {}


def normalize_ligatures(text: str) -> str:
    """Return text with ligature characters replaced by their letters. Must not change any
    other text (a test should prove ordinary text passes through unchanged).

    Safe default until Shivansh implements it: text is returned unchanged."""
    return text  # TODO(Shivansh): R9


def should_replace(existing_name: str, new_name: str, student_confirmed: bool) -> bool:
    """FR-18: a file with the same name as an existing material is replaced only when the
    student confirms. Name comparison rule (case-sensitive or not) is yours to decide and test.

    Safe default until Shivansh implements it: never replace (UC-01 A4 "skip")."""
    return False  # TODO(Shivansh): FR-18
