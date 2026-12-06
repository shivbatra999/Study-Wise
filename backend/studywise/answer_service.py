"""AnswerService: answers a question only from the selected course's passages, with citations (UC-02).

Owner: Lokesh Reddy Penugonda. Realizes QuestionHandler (P2 5.2.1).
Requirements: FR-07, FR-08, FR-09. Decisions: ADR-04 (3B model), ADR-05 (check runtime output),
ADR-06 (similarity gate, then a yes/no relevance check).

Scenario rows (P2 5.2.1) this must follow, in order:
  4a  passages = index.find_relevant(course_id, question, k=settings.top_k)
  4b  gate: no passages, or best score < settings.similarity_gate -> Answer(no_material=True), NO model call.
      Otherwise ask the model a yes/no question: "Do these passages answer the question?"
      Anything but a clear yes -> Answer(no_material=True).
  4c  generate an answer from those passages only, asking for [n] markers that name which passage was used
  4d  keep only citations for passages that were actually sent (ADR-05); none left -> no_material
  4e  return Answer(text, citations)
Errors: blank question -> EmptyQuestion (UC-02 A3). RuntimeUnavailable is not caught here; the API turns
it into the FR-15 message (UC-02 A5).
"""

import re
from typing import Dict, List

from .domain import Answer, Citation, ScoredPassage

# FR-09: what the student sees instead of an answer. One place, so the API, UI and tests agree.
NO_MATERIAL_MESSAGE = "No material in this course covers this question."

# Each page is cut to this many characters in a prompt, so three pages and the instructions fit a
# 3B model's context window (ADR-04). Slides and most textbook pages are well under it.
PASSAGE_CHAR_LIMIT = 3000

# A citation marker: [2], or several numbers in one bracket, [1, 3].
_MARKER = re.compile(r"\[\s*(\d+(?:\s*,\s*\d+)*)\s*\]")


class EmptyQuestion(ValueError):
    pass


def number_passages(passages: List[ScoredPassage]) -> str:
    """[1]..[k], each with its material name and page, so the model can cite them (rows 4b, 4c)."""
    return "\n\n".join(f"[{n}] ({p.material_name}, page {p.passage.page})\n{p.passage.text[:PASSAGE_CHAR_LIMIT]}"
                       for n, p in enumerate(passages, start=1))


def relevance_prompt(question: str, passages: List[ScoredPassage]) -> str:
    """ADR-06 (b), row 4b: a separate yes/no question before any answer is generated."""
    return ("Below are numbered passages from a student's course materials, and a question.\n\n"
            f"{number_passages(passages)}\n\n"
            f"Question: {question}\n\n"
            "Do these passages contain the information needed to answer the question? "
            "Reply with only YES or NO.")


def _marker_list(passages: List[ScoredPassage]) -> str:
    return ", ".join(f"[{n}]" for n in range(1, len(passages) + 1))  # "[1], [2], [3]"


def answer_prompt(question: str, passages: List[ScoredPassage]) -> str:
    """Row 4c: an answer built only from the passages sent, citing them with [n] markers (FR-07, FR-08).

    The rules come after the passages and the question, with a one-line example of the format, and say that
    nothing else goes in brackets. On llama3.2:3b the first version (rules before the passages) kept a valid
    citation in 3 of 8 on-topic answers about the P2 document, which is full of bracketed IDs such as [ADR-02];
    this one kept 5 of 8 (P3 check, 5 Dec)."""
    return ("You are a study assistant. Answer the student's question using only the numbered passages below. "
            "Do not use any other knowledge.\n\n"
            f"Passages:\n{number_passages(passages)}\n\n"
            f"Question: {question}\n\n"
            "Rules:\n"
            "- Use only facts from the passages. Answer in 1 to 4 sentences.\n"
            f"- End every sentence with the number of the passage it comes from, in square brackets: "
            f"{_marker_list(passages)}.\n"
            "- Put nothing else in square brackets. Never write labels such as ADR-02 or FR-15 in brackets.\n\n"
            "Example of the format: The module stores the data [2]. It is reached through one interface [1][3].\n\n"
            "Answer:")


def citation_repair_prompt(answer: str, passages: List[ScoredPassage]) -> str:
    """Row 4d, ADR-05 (c) "regenerated once": when an answer keeps no valid citation, the model is asked once to
    add them. Sentences no passage supports are to be removed. In the P3 check this brought on-topic answers
    with a valid citation from 5 of 8 to 8 of 8, at about 4 to 6 s for the extra call."""
    return ("Below are numbered passages and an answer that was written from them.\n\n"
            f"Passages:\n{number_passages(passages)}\n\n"
            f"Answer:\n{answer.strip()}\n\n"
            "Rewrite the answer with the same wording, and end each sentence with the number of the passage that "
            f"supports it: {_marker_list(passages)}. Remove any sentence that no passage supports. "
            "Put nothing else in square brackets. Reply with only the rewritten answer.")


def says_yes(reply: str) -> bool:
    """ADR-06: only a clear yes counts. The first word, ignoring case and punctuation around it, must be
    "yes"; anything else, an empty reply included, is a no."""
    first = re.match(r"\W*([A-Za-z]+)", reply or "")
    return bool(first) and first.group(1).lower() == "yes"


def keep_valid_citations(text: str, passages: List[ScoredPassage]):
    """Row 4d, ADR-05: keep only markers naming a passage that was sent (1..k), each passage once, in order of
    first use. Markers are renumbered to their place in the citation list, so "[1]" in the text is the first
    citation shown; markers naming no passage are removed. Returns (text, citations)."""
    k = len(passages)
    order: Dict[int, int] = {}  # number in the prompt -> number shown to the student

    def renumber(match: re.Match) -> str:
        kept = []
        for n in (int(x) for x in match.group(1).split(",")):
            if 1 <= n <= k:
                order.setdefault(n, len(order) + 1)
                if order[n] not in kept:
                    kept.append(order[n])
        return "".join(f"[{m}]" for m in kept)

    cleaned = _MARKER.sub(renumber, text)
    cleaned = re.sub(r"(\[\d+\])(?:[ \t]*\1)+", r"\1", cleaned)  # "[1] [1]" -> "[1]"
    cleaned = re.sub(r"[ \t]+([.,;:!?])", r"\1", cleaned)  # "word [9]." -> "word ." -> "word."
    cleaned = re.sub(r"[ \t]{2,}", " ", cleaned).strip()
    citations = [Citation(material_name=passages[n - 1].material_name, page=passages[n - 1].passage.page,
                          passage_id=passages[n - 1].passage.id)
                 for n, _ in sorted(order.items(), key=lambda item: item[1])]
    return cleaned, citations


class AnswerService:
    def __init__(self, index, gateway, settings):
        self.index = index
        self.gateway = gateway
        self.settings = settings

    def ask(self, course_id: int, question: str) -> Answer:
        question = (question or "").strip()
        if not question:  # UC-02 A3
            raise EmptyQuestion("Please type a question.")

        # 4a: the course's most relevant passages (FR-07: PassageIndex searches this course only).
        passages = self.index.find_relevant(course_id, question, k=self.settings.top_k)

        # 4b, ADR-06 (a): the cheap gate. Below it, the model is never called.
        if not passages or max(p.score for p in passages) < self.settings.similarity_gate:
            return self._no_material(question)
        # 4b, ADR-06 (b): the relevance check. Anything but a clear yes refuses.
        if not says_yes(self.gateway.generate(relevance_prompt(question, passages))):
            return self._no_material(question)

        # 4c: the answer, from these passages only.
        reply = self.gateway.generate(answer_prompt(question, passages))

        # 4d, ADR-05: keep only citations of passages that were sent. With none left, ask once for them to be
        # added (ADR-05 (c), "regenerated once"); still none means there is no answer to show.
        text, citations = keep_valid_citations(reply, passages)
        if not citations and reply.strip():
            text, citations = keep_valid_citations(
                self.gateway.generate(citation_repair_prompt(reply, passages)), passages)
        if not citations or not text:
            return self._no_material(question)

        return Answer(question=question, text=text, citations=citations)  # 4e

    @staticmethod
    def _no_material(question: str) -> Answer:
        """UC-02 A4, FR-09: say that no material covers the question, and give no answer."""
        return Answer(question=question, text=NO_MATERIAL_MESSAGE, citations=[], no_material=True)
