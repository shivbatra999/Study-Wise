"""Quiz question checker: nothing the runtime returns reaches the student unchecked (ADR-05).

Owner: Malik Coleman. Requirements: QR-04, FR-14. Scenario row 6d in P2 5.2.2.

The runtime is outside our trust boundary (P2 6.4, zone C). Its raw output is a list of dicts:
    {"question": str, "options": [str, str, str, str], "correct_index": int, "source": int}
where "source" is the 1-based number of the passage it came from, among the passages that were sent.

check_question must return a reason string when the question is unusable, or None when it is fine.
The minimal version below is a safe default that Nandhan's QuizService can rely on from day one.
Malik replaces it with the full ADR-05 rules and the tests for every rule, for example:
  - exactly 4 options, none blank, no two the same (ignoring case and surrounding spaces)
  - correct_index is an integer from 0 to 3
  - source is an integer naming one of the passages actually sent
  - question text is not blank
"""

from typing import Optional


def check_question(raw: dict, passages_sent: int) -> Optional[str]:
    if not isinstance(raw, dict):
        return "not an object"
    question = raw.get("question")
    if not isinstance(question, str) or not question.strip():
        return "question cannot be blank"
    options = raw.get("options")
    if not isinstance(options, list) or len(options) != 4:
        return "must have exactly 4 options"
    for option in options:
        if not isinstance(option, str) or not option.strip():
            return "options cannot be blank"

    normalized = [option.strip().lower() for option in options]
    if len(set(normalized)) != 4:
            return "options cannot be duplicates"
    correct_index = raw.get("correct_index")
    if type(correct_index) != int or not 0 <= correct_index <= 3:
        return "correct_index must be an integer from 0 to 3"
    source = raw.get("source")
    if type(source) != int or not 1 <= source <= passages_sent:
        return "source must name a passage that was sent"
    return None
