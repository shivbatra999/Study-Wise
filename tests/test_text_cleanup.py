"""R9: docs/p3/notes-smoke-test.md, defect 7. FR-18: confirmation required."""

import pytest

from studywise.text_cleanup import normalize_ligatures, should_replace


@pytest.mark.parametrize(("broken", "expected"), [
    ("\ufb00", "ff"), ("\ufb01", "fi"), ("\ufb02", "fl"), ("\ufb03", "ffi"),
    ("\ufb04", "ffl"), ("\ufb05", "st"), ("\ufb06", "st"),
])
def test_unicode_ligatures(broken, expected):
    assert normalize_ligatures(broken) == expected


def test_real_broken_files():
    # High-Level Design deck, pages 10, 17, 25; defect 7.
    assert normalize_ligatures("Dles") == "files"
    assert normalize_ligatures("Open Dles, (Dles).") == "Open files, (files)."


def test_real_broken_writing():
    # High-Level Design deck, page 8; defect 7.
    assert normalize_ligatures("Wri\x0bng") == "Writing"


def test_ordinary_text_is_unchanged():
    text = "Writing files: office, affine, flower, stuff, first.\n  Tabs\tand spaces; caf\u00e9."
    assert normalize_ligatures(text) == text


@pytest.mark.parametrize("text", ["Dless", "aDles", "Dlesword", "Dles_name", "Dles2", "\u00e9Dles", "dles", "DLES"])
def test_broken_files_cannot_replace_part_of_a_word(text):
    assert normalize_ligatures(text) == text


@pytest.mark.parametrize("confirmed", [False, True])
def test_fr18_requires_confirmation(confirmed):
    assert should_replace("Lecture 5.pdf", "Lecture 5.pdf", confirmed) is confirmed
