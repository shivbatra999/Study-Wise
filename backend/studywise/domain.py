"""Domain objects. One dataclass per class in the P2 domain model (section 5.1).

These are plain data: no database or HTTP code here, so every component and every test
shares the same vocabulary.
"""

from dataclasses import dataclass, field
from enum import Enum
from typing import List, Optional


class MaterialType(str, Enum):
    PDF = "pdf"
    PPTX = "pptx"  # FR-02 (Lavanya)


class QuizFormat(str, Enum):
    MULTIPLE_CHOICE = "multiple_choice"
    SHORT_ANSWER = "short_answer"  # FR-11: deferred in P3 (COULD; Q6 open)


@dataclass
class Course:
    id: int
    name: str
    material_count: int = 0  # derived ("/number of materials" in 5.1)


@dataclass
class Material:
    id: int
    course_id: int
    name: str
    type: MaterialType
    page_count: int  # number of pages (PDF) or slides (PPTX)
    ready: bool = False  # "ready for questions"


@dataclass
class Passage:
    id: int
    material_id: int
    page: int  # page or slide number, 1-based
    text: str


@dataclass
class Citation:
    material_name: str
    page: int
    passage_id: int


@dataclass
class ScoredPassage:
    passage: Passage
    material_name: str
    score: float  # cosine similarity, higher is closer


@dataclass
class Answer:
    question: str
    text: str
    citations: List[Citation]
    no_material: bool = False  # True means FR-09: "no material in this course covers it"


@dataclass
class Option:
    id: int
    text: str
    is_correct: bool
    is_chosen: bool = False


@dataclass
class QuizQuestion:
    id: int
    text: str
    options: List[Option]
    citation: Citation


@dataclass
class QuizResult:
    number_correct: int
    total: int


@dataclass
class Quiz:
    id: int
    course_id: int
    material_ids: List[int]
    format: QuizFormat
    questions: List[QuizQuestion] = field(default_factory=list)
    result: Optional[QuizResult] = None
    requested_count: int = 0  # what the student asked for; may exceed len(questions) (UC-03 A7)
