"""LocalStore and CourseLibrary: courses, materials, passages and saved quizzes in one SQLite file.

Owner: Lokesh Reddy Penugonda (schema, courses, materials).
Delegated: remove_material (FR-06) and quiz history (FR-17) - Pranab Neupane.
Design: ADR-03 (one SQLite file on the device), FR-05 (survives restart).
"""

import sqlite3
from pathlib import Path
from typing import List, Optional

from .domain import Course, Material, MaterialType, QuizResult

SCHEMA = """
CREATE TABLE IF NOT EXISTS course (
    id          INTEGER PRIMARY KEY,
    name        TEXT NOT NULL UNIQUE
);
CREATE TABLE IF NOT EXISTS material (
    id          INTEGER PRIMARY KEY,
    course_id   INTEGER NOT NULL REFERENCES course(id) ON DELETE CASCADE,
    name        TEXT NOT NULL,
    type        TEXT NOT NULL CHECK (type IN ('pdf', 'pptx')),
    page_count  INTEGER NOT NULL,
    ready       INTEGER NOT NULL DEFAULT 0,
    UNIQUE (course_id, name)
);
CREATE TABLE IF NOT EXISTS passage (
    id          INTEGER PRIMARY KEY,
    material_id INTEGER NOT NULL REFERENCES material(id) ON DELETE CASCADE,
    page        INTEGER NOT NULL,
    text        TEXT NOT NULL,
    vector      BLOB            -- float32 array written by PassageIndex (ADR-03)
);
CREATE TABLE IF NOT EXISTS quiz_record (    -- FR-17 (Pranab)
    id          INTEGER PRIMARY KEY,
    course_id   INTEGER NOT NULL REFERENCES course(id) ON DELETE CASCADE,
    taken_at    TEXT NOT NULL,
    number_correct INTEGER NOT NULL,
    total       INTEGER NOT NULL,
    detail_json TEXT NOT NULL       -- questions, options, the student's choices, citations
);
"""


class LocalStore:
    """Opens the database file and creates the schema. Pass ':memory:' in tests."""

    def __init__(self, db_path):
        if str(db_path) != ":memory:":
            Path(db_path).parent.mkdir(parents=True, exist_ok=True)
        self.conn = sqlite3.connect(str(db_path), check_same_thread=False)
        self.conn.row_factory = sqlite3.Row
        self.conn.execute("PRAGMA foreign_keys = ON")
        self.conn.executescript(SCHEMA)
        self.conn.commit()

    def close(self) -> None:
        self.conn.close()


class CourseLibrary:
    def __init__(self, store: LocalStore):
        self.db = store.conn

    # --- Lokesh: FR-04, FR-05 -------------------------------------------------
    def create_course(self, name: str) -> Course:
        """FR-04. Blank name -> ValueError. Duplicate name -> ValueError."""
        raise NotImplementedError("Owner: Lokesh - FR-04")

    def list_courses(self) -> List[Course]:
        """Courses with their material counts (UC-01/02/03 step 0)."""
        raise NotImplementedError("Owner: Lokesh - UC step (0)")

    def add_material(self, course_id: int, name: str, type: MaterialType, page_count: int) -> Material:
        """Called by MaterialIngestor. Material starts with ready=False."""
        raise NotImplementedError("Owner: Lokesh - FR-01")

    def mark_ready(self, material_id: int) -> None:
        raise NotImplementedError("Owner: Lokesh - FR-01")

    def list_materials(self, course_id: int) -> List[Material]:
        raise NotImplementedError("Owner: Lokesh - UC step (2)")

    def find_material_by_name(self, course_id: int, name: str) -> Optional[Material]:
        """Used by FR-18 (replace on re-import, Shivansh)."""
        raise NotImplementedError("Owner: Lokesh")

    # --- Pranab: FR-06, FR-17 --------------------------------------------------
    def remove_material(self, material_id: int) -> None:
        """FR-06: after this, the material's passages are never used in answers or quizzes."""
        raise NotImplementedError("Owner: Pranab - FR-06")

    def save_quiz_record(self, course_id: int, result: QuizResult, detail_json: str) -> int:
        """FR-17: keep a submitted quiz with the student's choices and score."""
        raise NotImplementedError("Owner: Pranab - FR-17")

    def list_quiz_records(self, course_id: int) -> List[dict]:
        """FR-17: past quizzes for a course, newest first."""
        raise NotImplementedError("Owner: Pranab - FR-17")
