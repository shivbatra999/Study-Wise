"""R9: docs/p3/notes-smoke-test.md, defect 7. FR-18: confirmation required."""

import pytest

from studywise.text_cleanup import normalize_ligatures, should_replace


@pytest.mark.parametrize(("broken", "expected"), [
    ("\ufb00", "ff"), ("\ufb01", "fi"), ("\ufb02", "fl"), ("\ufb03", "ffi"),
    ("\ufb04", "ffl"), ("\ufb05", "st"), ("\ufb06", "st"),
])
def test_unicode_ligatures(broken, expected):
    # Oracle: R9 assignment specifies the letter expansions for U+FB00 through U+FB06.
    assert normalize_ligatures(broken) == expected


def test_real_broken_files():
    # Oracle: docs/p3/notes-smoke-test.md, defect 7: "Dles" means "files".
    # Verified on pages 10 and 25 of the supplied deck; page 17 has no Dles in this copy.
    # The punctuation example checks the assignment's complete-token replacement rule.
    assert normalize_ligatures("Dles") == "files"
    assert normalize_ligatures("Open Dles, (Dles).") == "Open files, (files)."


def test_real_broken_writing():
    # Oracle: docs/p3/notes-smoke-test.md, defect 7: page 8 extracts "Wri\x0bng" for "Writing".
    assert normalize_ligatures("Wri\x0bng") == "Writing"


def test_ordinary_text_is_unchanged():
    # Oracle: R9 assignment requires ordinary text, including whitespace, to pass through unchanged.
    text = "Writing files: office, affine, flower, stuff, first.\n  Tabs\tand spaces; caf\u00e9."
    assert normalize_ligatures(text) == text


@pytest.mark.parametrize("text", ["Dless", "aDles", "Dlesword", "Dles_name", "Dles2", "\u00e9Dles", "dles", "DLES"])
def test_broken_files_cannot_replace_part_of_a_word(text):
    # Oracle: R9 assignment says "Dles" must not hit a real word; match only the exact complete token.
    assert normalize_ligatures(text) == text


@pytest.mark.parametrize("confirmed", [False, True])
def test_fr18_requires_confirmation(confirmed):
    # Oracle: FR-18 / UC-01 A4 requires student confirmation; ingest already checked the exact name match.
    assert should_replace("Lecture 5.pdf", "Lecture 5.pdf", confirmed) is confirmed
