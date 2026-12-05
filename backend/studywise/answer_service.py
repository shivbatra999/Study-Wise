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

from .domain import Answer


class EmptyQuestion(ValueError):
    pass


class AnswerService:
    def __init__(self, index, gateway, settings):
        self.index = index
        self.gateway = gateway
        self.settings = settings

    def ask(self, course_id: int, question: str) -> Answer:
        raise NotImplementedError("Owner: Lokesh - UC-02")
