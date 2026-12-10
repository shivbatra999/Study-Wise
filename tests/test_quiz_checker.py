import pytest
from studywise.quiz_checker import check_question

def valid_question():
    return {
        "question": "What is 2 + 2?",
        "options": ["3", "4", "5", "6"],
        "correct_index": 1,
        "source": 1
    }

def test_valid_question():
    # Oracle: ADR-05, QR-04, valid questions are accepted.
    assert check_question(valid_question(), 5) is None

@pytest.mark.parametrize("text", ["", "   "])
def test_blank_question(text):
    # Oracle: ADR-05, question text cannot be blank.
    raw = valid_question()
    raw["question"] = text
    assert isinstance(check_question(raw, 5), str)


@pytest.mark.parametrize("options", [
    ["A", "B", "C"],
    ["A", "B", "C", "D", "E"]
])

def test_option_count(options):
    # Oracle: ADR-05, exactly four options required.
    raw = valid_question()
    raw["options"] = options
    assert isinstance(check_question(raw, 5), str)

@pytest.mark.parametrize("option", ["", "   "])
def test_blank_option(option):
    # Oracle: ADR-05, options cannot be blank.
    raw = valid_question()
    raw["options"][0] = option
    assert isinstance(check_question(raw, 5), str)

@pytest.mark.parametrize("options", [
    ["A", "A", "B", "C"],
    ["A", "a", "B", "C"],
    ["A", " A ", "B", "C"],
    ["A", " a ", "B", "C"]
])

def test_duplicate_options(options):
    # Oracle: ADR-05, options must be unique ignoring case and spaces.
    raw = valid_question()
    raw["options"] = options
    assert isinstance(check_question(raw, 5), str)

@pytest.mark.parametrize("index", [-1, 4, True, False, 1.0, "1"])
def test_invalid_correct_index(index):
    # Oracle: ADR-05, correct_index must be an integer from 0 to 3.
    raw = valid_question()
    raw["correct_index"] = index
    assert isinstance(check_question(raw, 5), str)

@pytest.mark.parametrize("index", [0, 1, 2, 3])
def test_valid_correct_index(index):
    # Oracle: ADR-05, integers from 0 to 3 are accepted.
    raw = valid_question()
    raw["correct_index"] = index
    assert check_question(raw, 5) is None

@pytest.mark.parametrize("source", [0, 6, True, 1.0, "1"])
def test_invalid_source(source):
    # Oracle: ADR-05, source must be an integer naming a passage sent.
    raw = valid_question()
    raw["source"] = source
    assert isinstance(check_question(raw, 5), str)

@pytest.mark.parametrize("source", [1, 5])
def test_valid_source(source):
    # Oracle: ADR-05, first and last passages are valid sources.
    raw = valid_question()
    raw["source"] = source
    assert check_question(raw, 5) is None

@pytest.mark.parametrize("raw", [None, [], "question", 123])
def test_invalid_object(raw):
    # Oracle: ADR-05, malformed runtime objects must be rejected.
    assert isinstance(check_question(raw, 5), str)

@pytest.mark.parametrize("field", [
    "question", "options", "correct_index", "source"
])
def test_missing_field(field):
    # Oracle: ADR-05, all required question fields must exist.
    raw = valid_question()
    del raw[field]
    assert isinstance(check_question(raw, 5), str)