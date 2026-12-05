"""QuizService: generates, checks, records and scores practice quizzes (UC-03).

Owner: Nandhan Alahari. Realizes QuizMaster (P2 5.2.2).
Requirements: FR-10, FR-12, FR-13, FR-14. Decision: ADR-05 (via quiz_checker, Malik).
Delegated: saving finished quizzes (FR-17) goes through CourseLibrary.save_quiz_record (Pranab).

Scenario rows (P2 5.2.2):
  6a  count outside settings.min_quiz_questions..max_quiz_questions -> InvalidQuizRequest (UC-03 A4)
      no material_ids -> InvalidQuizRequest (UC-03 A3)
  6b  passages from the chosen materials only (index.find_relevant(..., material_ids=...))
  6c  ask the runtime for `count` questions as JSON (format in quiz_checker.py)
  6d  quiz_checker.check_question on each; regenerate failures once; still failing -> drop
  6e  store the Quiz (in memory is fine; FR-17 persists only the finished record)
  6f  return the quiz; quiz.requested_count keeps what was asked (UC-03 A7: fewer is allowed, say so)
  7-8 choose(quiz_id, question_id, option_id) marks one option chosen per question
  9-10 submit(quiz_id) -> QuizResult; unanswered questions count as incorrect (UC-03 A8);
       then library.save_quiz_record(...) if Pranab's FR-17 is implemented (catch NotImplementedError).
"""

from typing import List

from .domain import Quiz, QuizResult


class InvalidQuizRequest(ValueError):
    pass


class QuizService:
    def __init__(self, library, index, gateway, settings):
        self.library = library
        self.index = index
        self.gateway = gateway
        self.settings = settings

    def create_quiz(self, course_id: int, material_ids: List[int], count: int) -> Quiz:
        raise NotImplementedError("Owner: Nandhan - FR-10, FR-12")

    def choose(self, quiz_id: int, question_id: int, option_id: int) -> None:
        raise NotImplementedError("Owner: Nandhan - UC-03 step 8")

    def submit(self, quiz_id: int) -> QuizResult:
        raise NotImplementedError("Owner: Nandhan - FR-13, FR-14")
