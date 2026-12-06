"""QuizService: generates, checks, records and scores practice quizzes (UC-03).

Owner: Nandhan Alahari. Realizes QuizMaster (P2 5.2.2).
Requirements: FR-10, FR-12, FR-13, FR-14. Decision: ADR-05 (via quiz_checker, Malik).
Delegated: saving finished quizzes (FR-17) goes through CourseLibrary.save_quiz_record (Pranab).

Scenario rows (P2 5.2.2):
  6a  count outside settings.min_quiz_questions..max_quiz_questions -> InvalidQuizRequest (UC-03 A4)
      no material_ids -> InvalidQuizRequest (UC-03 A3)
  6b  passages from the chosen materials only (index.sample_passages, shared across the materials)
  6c  ask the runtime for `count` questions as JSON (format in quiz_checker.py)
  6d  quiz_checker.check_question on each; regenerate failures once; still failing -> drop
  6e  store the Quiz (in memory is fine; FR-17 persists only the finished record)
  6f  return the quiz; quiz.requested_count keeps what was asked (UC-03 A7: fewer is allowed, say so)
  7-8 choose(quiz_id, question_id, option_id) marks one option chosen per question
  9-10 submit(quiz_id) -> QuizResult; unanswered questions count as incorrect (UC-03 A8);
       then library.save_quiz_record(...) if Pranab's FR-17 is implemented (catch NotImplementedError).
RuntimeUnavailable is not caught here; the API turns it into the FR-15 message (UC-03 A6).
"""

import itertools
import json
from typing import Dict, List, Optional, Tuple

from .domain import Citation, Option, Passage, Quiz, QuizFormat, QuizQuestion, QuizResult
from .quiz_checker import check_question

# Measured on llama3.2:3b (ADR-04) with full P2 pages: one call for 5 or 10 questions came back complete (about 11 s
# and 16 s), but one call for 20 never finished within 300 s. Later calls given the SAME pages repeated the first
# call's questions, even when told not to (temperature 0). So questions are asked for at most QUESTIONS_PER_CALL
# at a time, and each call gets its own pages.
QUESTIONS_PER_CALL = 5
MAX_QUIZ_PASSAGES = 6      # pages in one prompt (keeps it inside the model's context window)
PASSAGES_PER_BATCH = 3     # pages per call when a quiz needs several calls
PASSAGE_CHAR_LIMIT = 1500  # characters kept from each page


class InvalidQuizRequest(ValueError):
    pass


def build_prompt(passages: List[Tuple[Passage, str]], count: int, avoid: List[str] = ()) -> str:
    """Row 6c: number the passages [1]..[k] and ask for `count` questions as a JSON array."""
    lines = ["You write multiple-choice practice questions for a student.",
             "Use ONLY the numbered passages below. Do not use outside knowledge.", "", "Passages:"]
    for n, (p, material_name) in enumerate(passages, start=1):
        lines.append(f"[{n}] ({material_name}, page {p.page}) {p.text[:PASSAGE_CHAR_LIMIT]}")
    lines += ["",
              f"Write exactly {count} question{'s' if count != 1 else ''}. Each question has exactly 4 options, "
              "and exactly one option is correct. Each question must test a different fact.",
              'Reply with only a JSON array and no other text, in this form:',
              '[{"question": "...", "options": ["...", "...", "...", "..."], "correct_index": 0, "source": 1}]',
              '"correct_index" is the position (0 to 3) of the correct option. '
              '"source" is the number of the passage the question comes from.']
    if avoid:
        lines += ["", "Do not repeat any of these questions:"] + [f"- {q}" for q in avoid]
    return "\n".join(lines)


def parse_questions(reply: str) -> List[dict]:
    """Read the runtime's questions. First try the text between the first '[' and the last ']' as one JSON array;
    if that fails (the 3B model sometimes writes several arrays), collect every complete top-level {...} object.
    Nothing here is trusted: each item still goes through check_question (ADR-05). Unreadable -> []."""
    start, end = reply.find("["), reply.rfind("]")
    if start != -1 and end > start:
        try:
            return json.loads(reply[start:end + 1])  # text starting with '[' that parses is always a list
        except ValueError:
            pass
    decoder, found, i = json.JSONDecoder(), [], reply.find("{")
    while i != -1:
        try:
            obj, i = decoder.raw_decode(reply, i)
            found.append(obj)
        except ValueError:
            i += 1
        i = reply.find("{", i)
    return found


class QuizService:
    def __init__(self, library, index, gateway, settings):
        self.library = library
        self.index = index
        self.gateway = gateway
        self.settings = settings
        self._quizzes: Dict[int, Quiz] = {}
        self._quiz_ids = itertools.count(1)

    # --- rows 6a-6f -------------------------------------------------------------

    def create_quiz(self, course_id: int, material_ids: List[int], count: int) -> Quiz:
        lo, hi = self.settings.min_quiz_questions, self.settings.max_quiz_questions
        if isinstance(count, bool) or not isinstance(count, int) or not lo <= count <= hi:  # 6a, A4
            raise InvalidQuizRequest(f"Choose between {lo} and {hi} questions.")
        if not material_ids:  # A3
            raise InvalidQuizRequest("Choose at least one material.")

        calls = -(-count // QUESTIONS_PER_CALL)
        first_n = MAX_QUIZ_PASSAGES if calls == 1 else PASSAGES_PER_BATCH * calls
        passages = self.index.sample_passages(course_id, list(material_ids), first_n)  # 6b
        if not passages:
            raise InvalidQuizRequest("The chosen materials have no text to make questions from.")

        accepted: List[dict] = []
        seen = set()

        def keep(batch):
            for q in batch:  # the same question twice is one question
                key = q["question"].strip().lower()
                if key not in seen and len(accepted) < count:
                    seen.add(key)
                    accepted.append(q)

        def ask_for(total, pages):
            """One pass: `total` questions in calls of at most QUESTIONS_PER_CALL. Each call gets its own group of
            pages, dealt round-robin so the calls cover different parts of the selection."""
            n_calls = -(-total // QUESTIONS_PER_CALL)
            groups = [pages[i::n_calls] for i in range(min(n_calls, len(pages)))]
            for call in range(n_calls):
                n = min(QUESTIONS_PER_CALL, count - len(accepted))
                if n <= 0:
                    return
                keep(self._generate_checked(groups[call % len(groups)], n,
                                            avoid=[q["question"] for q in accepted]))

        ask_for(count, passages)  # 6c, 6d
        missing = count - len(accepted)
        if missing > 0:  # 6d: ask once more for the number that failed; whatever still fails is dropped
            # Same pages again gave the same questions in the P3 check, so the retry prefers pages not yet used.
            used = {p.id for p, _ in passages}
            fresh = [x for x in self.index.sample_passages(course_id, list(material_ids), 2 * first_n)
                     if x[0].id not in used]
            ask_for(missing, fresh or passages)
        if not accepted:  # A7 allows fewer questions, but zero is not a quiz
            raise InvalidQuizRequest("The model could not make usable questions from these materials. "
                                     "Try again or choose other materials.")

        quiz = Quiz(id=next(self._quiz_ids), course_id=course_id, material_ids=list(material_ids),
                    format=QuizFormat.MULTIPLE_CHOICE, requested_count=count)  # 6f, A7
        option_ids = itertools.count(1)
        for qid, raw in enumerate(accepted, start=1):  # 6e
            passage, material_name = raw["_sent"][raw["source"] - 1]
            quiz.questions.append(QuizQuestion(
                id=qid,
                text=str(raw["question"]).strip(),
                options=[Option(id=next(option_ids), text=str(text).strip(), is_correct=(i == raw["correct_index"]))
                         for i, text in enumerate(raw["options"])],
                citation=Citation(material_name=material_name, page=passage.page, passage_id=passage.id),
            ))
        self._quizzes[quiz.id] = quiz
        return quiz

    def _generate_checked(self, passages, count: int, avoid: List[str]) -> List[dict]:
        """Rows 6c-6d for one call: prompt with these passages, keep only questions that pass the checks."""
        reply = self.gateway.generate(build_prompt(passages, count, avoid))
        good = []
        for raw in parse_questions(reply):
            if check_question(raw, len(passages)) is None and isinstance(raw.get("question"), str) \
                    and raw["question"].strip():
                good.append(dict(raw, _sent=passages))  # remember which pages "source" counts from
        return good

    # --- rows 7-8 ---------------------------------------------------------------

    def choose(self, quiz_id: int, question_id: int, option_id: int) -> None:
        quiz = self._get(quiz_id)
        if quiz.result is not None:
            raise ValueError("This quiz has already been submitted.")
        question = next((q for q in quiz.questions if q.id == question_id), None)
        if question is None:
            raise ValueError(f"Quiz {quiz_id} has no question {question_id}.")
        if not any(o.id == option_id for o in question.options):
            raise ValueError(f"Question {question_id} has no option {option_id}.")
        for o in question.options:  # one chosen option per question; a later choice replaces an earlier one
            o.is_chosen = o.id == option_id

    # --- rows 9-10 --------------------------------------------------------------

    def submit(self, quiz_id: int) -> QuizResult:
        quiz = self._get(quiz_id)
        if quiz.result is not None:
            raise ValueError("This quiz has already been submitted.")
        correct = sum(1 for q in quiz.questions if any(o.is_chosen and o.is_correct for o in q.options))  # 10a, A8
        quiz.result = QuizResult(number_correct=correct, total=len(quiz.questions))  # 10b
        try:
            self.library.save_quiz_record(quiz.course_id, quiz.result, self.detail_json(quiz))  # FR-17
        except NotImplementedError:
            pass  # Pranab's FR-17 not built yet; the score is still shown
        return quiz.result

    def get_quiz(self, quiz_id: int) -> Quiz:
        """The quiz with its correct options and citations, for showing results (row 10c, FR-14)."""
        return self._get(quiz_id)

    @staticmethod
    def detail_json(quiz: Quiz) -> str:
        """FR-17 record: each question, its options, the student's choice, the correct option and the citation."""
        return json.dumps({
            "quiz_id": quiz.id,
            "material_ids": quiz.material_ids,
            "requested_count": quiz.requested_count,
            "questions": [{
                "text": q.text,
                "options": [o.text for o in q.options],
                "chosen_index": next((i for i, o in enumerate(q.options) if o.is_chosen), None),
                "correct_index": next(i for i, o in enumerate(q.options) if o.is_correct),
                "citation": {"material_name": q.citation.material_name, "page": q.citation.page,
                             "passage_id": q.citation.passage_id},
            } for q in quiz.questions],
        })

    def _get(self, quiz_id: int) -> Quiz:
        quiz: Optional[Quiz] = self._quizzes.get(quiz_id)
        if quiz is None:
            raise ValueError(f"No quiz {quiz_id}.")
        return quiz
