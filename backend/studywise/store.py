"""LocalStore and CourseLibrary: courses, materials, passages and saved quizzes in one SQLite file.

Owner: Lokesh Reddy Penugonda (schema, courses, materials).
Delegated: remove_material (FR-06) and quiz history (FR-17) - Pranab Neupane.
Design: ADR-03 (one SQLite file on the device), FR-05 (survives restart).
"""

import sqlite3
import threading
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


class _Result:
    """What one statement returned: its rows, already read, plus rowcount and lastrowid."""

    def __init__(self, cursor):
        self._rows = iter(cursor.fetchall())
        self.rowcount, self.lastrowid = cursor.rowcount, cursor.lastrowid

    def __iter__(self):
        return self._rows

    def fetchone(self):
        return next(self._rows, None)

    def fetchall(self):
        return list(self._rows)


class _SharedConnection:
    """The one SQLite connection, safe to use from several requests at once.

    LocalApi answers each request on its own thread, and they all share this connection. Two statements running on it
    at the same moment made SQLite fail ("bad parameter or other API misuse") or return the wrong rows, so a lock lets
    one run at a time, and its rows are read before the lock is released. No model call happens inside the lock."""

    def __init__(self, conn):
        self._conn, self._lock = conn, threading.RLock()

    def execute(self, sql, params=()):
        with self._lock:
            return _Result(self._conn.execute(sql, params))

    def executemany(self, sql, rows):
        rows = list(rows)
        with self._lock:
            return _Result(self._conn.executemany(sql, rows))

    def transaction(self):
        """Hold the lock across several statements, so no other request's commit or rollback lands between them."""
        return self._lock

    def commit(self):
        with self._lock:
            self._conn.commit()

    def rollback(self):
        with self._lock:
            self._conn.rollback()

    def close(self):
        with self._lock:
            self._conn.close()


class LocalStore:
    """Opens the database file and creates the schema. Pass ':memory:' in tests."""

    def __init__(self, db_path):
        if str(db_path) != ":memory:":
            Path(db_path).parent.mkdir(parents=True, exist_ok=True)
        conn = sqlite3.connect(str(db_path), check_same_thread=False)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys = ON")
        conn.executescript(SCHEMA)
        conn.commit()
        self.conn = _SharedConnection(conn)

    def close(self) -> None:
        self.conn.close()


class CourseLibrary:
    def __init__(self, store: LocalStore):
        self.db = store.conn

    # --- Lokesh: FR-04, FR-05 -------------------------------------------------
    # Every write commits straight away, so a closed application loses nothing (FR-05).

    def create_course(self, name: str) -> Course:
        """FR-04. Blank name -> ValueError. Duplicate name -> ValueError.

        Surrounding spaces are dropped. Two names that differ only in letter case count as the same
        course, so "cs 3354" cannot sit next to "CS 3354" in the list (step 0)."""
        name = (name or "").strip()
        if not name:
            raise ValueError("Please type a name for the course.")
        clash = self.db.execute("SELECT name FROM course WHERE name = ? COLLATE NOCASE", (name,)).fetchone()
        if clash:
            raise ValueError(f'A course named "{clash["name"]}" already exists.')
        course_id = self.db.execute("INSERT INTO course (name) VALUES (?)", (name,)).lastrowid
        self.db.commit()
        return Course(id=course_id, name=name, material_count=0)

    def list_courses(self) -> List[Course]:
        """Courses with their material counts (UC-01/02/03 step 0), in name order."""
        rows = self.db.execute(
            "SELECT c.id, c.name, COUNT(m.id) AS material_count "
            "FROM course c LEFT JOIN material m ON m.course_id = c.id "
            "GROUP BY c.id ORDER BY c.name COLLATE NOCASE, c.id").fetchall()
        return [Course(id=r["id"], name=r["name"], material_count=r["material_count"]) for r in rows]

    def add_material(self, course_id: int, name: str, type: MaterialType, page_count: int) -> Material:
        """Called by MaterialIngestor. Material starts with ready=False."""
        self._require_course(course_id)
        if page_count < 1:
            raise ValueError("A material must have at least one page or slide.")
        if self.find_material_by_name(course_id, name) is not None:
            raise ValueError(f'"{name}" is already in this course.')
        material_type = MaterialType(type)
        material_id = self.db.execute(
            "INSERT INTO material (course_id, name, type, page_count, ready) VALUES (?, ?, ?, ?, 0)",
            (course_id, name, material_type.value, page_count)).lastrowid
        self.db.commit()
        return Material(id=material_id, course_id=course_id, name=name, type=material_type,
                        page_count=page_count, ready=False)

    def mark_ready(self, material_id: int) -> None:
        """UC-01 step (6): the material is listed as ready for questions."""
        if self.db.execute("UPDATE material SET ready = 1 WHERE id = ?", (material_id,)).rowcount == 0:
            raise ValueError(f"No material {material_id}.")
        self.db.commit()

    def replace_material(self, old_id: int, new_id: int, name: str) -> None:
        """FR-18: swap a fully imported replacement (stored under a temporary name, not ready) for the old material,
        in ONE transaction: the old row goes (its passages by ON DELETE CASCADE, so they are never used again, as
        FR-06 requires), the new row takes the real name and is marked ready. Either all three happen or none, so a
        failure or a crash at any point leaves the old material as it was (QAS-04: "0 materials lost").

        This does not call remove_material (FR-06, Pranab) because that commits on its own, which would open a
        window where both copies could be lost; it deletes the row the same way the schema does for any removal."""
        with self.db.transaction():
            try:
                gone = self.db.execute("DELETE FROM material WHERE id = ? AND ready = 1", (old_id,)).rowcount
                renamed = self.db.execute("UPDATE material SET name = ?, ready = 1 WHERE id = ? AND ready = 0",
                                          (name, new_id)).rowcount
                if gone != 1 or renamed != 1:
                    raise ValueError(f"Cannot replace material {old_id} with {new_id}.")
                self.db.commit()
            except sqlite3.IntegrityError:
                self.db.rollback()
                raise ValueError(f'"{name}" is already in this course.')
            except BaseException:
                self.db.rollback()
                raise

    def discard_unfinished_material(self, material_id: int) -> None:
        """Undo add_material when an import fails before mark_ready (UC-01 postcondition: a file that was
        not imported is not listed). A material already marked ready is never touched here; removing
        one is FR-06 (remove_material)."""
        self.db.execute("DELETE FROM material WHERE id = ? AND ready = 0", (material_id,))
        self.db.commit()

    def discard_all_unfinished(self) -> int:
        """At startup: every import finishes or is undone inside one request, so a material still not ready when
        the application starts was cut off by a crash or a closed window. Remove it (and its passages, by cascade)
        so it is neither listed nor counted (FR-05, QAS-04). Returns how many were removed."""
        removed = self.db.execute("DELETE FROM material WHERE ready = 0").rowcount
        self.db.commit()
        return removed

    def list_materials(self, course_id: int) -> List[Material]:
        """UC step (2): the course's materials, each with its page or slide count, in name order."""
        self._require_course(course_id)
        rows = self.db.execute(
            "SELECT * FROM material WHERE course_id = ? ORDER BY name COLLATE NOCASE, id",
            (course_id,)).fetchall()
        return [self._material(r) for r in rows]

    def find_material_by_name(self, course_id: int, name: str) -> Optional[Material]:
        """Used by FR-18 (replace on re-import, Shivansh). Exact name match, as the schema's
        UNIQUE (course_id, name) is; whether "lecture 5.pdf" should match "Lecture 5.pdf" is
        Shivansh's should_replace rule, not this lookup."""
        row = self.db.execute("SELECT * FROM material WHERE course_id = ? AND name = ?",
                              (course_id, name)).fetchone()
        return self._material(row) if row else None

    def _require_course(self, course_id: int) -> None:
        if self.db.execute("SELECT 1 FROM course WHERE id = ?", (course_id,)).fetchone() is None:
            raise ValueError(f"No course {course_id}.")

    @staticmethod
    def _material(row) -> Material:
        return Material(id=row["id"], course_id=row["course_id"], name=row["name"],
                        type=MaterialType(row["type"]), page_count=row["page_count"], ready=bool(row["ready"]))

    # --- Pranab: FR-06, FR-17 --------------------------------------------------
    def remove_material(self, material_id: int) -> None:
        """FR-06: after this, the material's passages are never used in answers or quizzes."""
        if self.db.execute("DELETE FROM material WHERE id = ?", (material_id,)).rowcount == 0:
            raise ValueError(f"No material {material_id}.")
        self.db.commit()

    def save_quiz_record(self, course_id: int, result: QuizResult, detail_json: str) -> int:
        """FR-17: keep a submitted quiz with the student's choices and score."""
        from datetime import datetime, timezone

        self._require_course(course_id)
        taken_at = datetime.now(timezone.utc).isoformat()
        record_id = self.db.execute(
            "INSERT INTO quiz_record (course_id, taken_at, number_correct, total, detail_json) "
            "VALUES (?, ?, ?, ?, ?)",
            (course_id, taken_at, result.number_correct, result.total, detail_json),
        ).lastrowid
        self.db.commit()
        return record_id

    def list_quiz_records(self, course_id: int) -> List[dict]:
        """FR-17: past quizzes for a course, newest first."""
        self._require_course(course_id)
        rows = self.db.execute(
            "SELECT taken_at, number_correct, total "
            "FROM quiz_record WHERE course_id = ? "
            "ORDER BY taken_at DESC, id DESC",
            (course_id,),
        ).fetchall()
        return [
            {
                "taken_at": r["taken_at"],
                "number_correct": r["number_correct"],
                "total": r["total"],
            }
            for r in rows
        ]
        
