"""Requests that arrive at the same moment (the page polls the runtime while it loads courses and files)."""

import threading
from concurrent.futures import ThreadPoolExecutor

import pytest

from studywise.domain import MaterialType
from studywise.store import CourseLibrary, LocalStore


def test_K1_overlapping_reads_and_writes_all_succeed(tmp_path):
    # Oracle: FR-05 and UC-01/02/03 step (0), "the student's courses, each with its name and number of materials":
    # each read returns its own course's material whatever else is running, and every write is kept.
    store = LocalStore(tmp_path / "studywise.db")
    library = CourseLibrary(store)
    ids = [library.create_course(f"Course {n}").id for n in range(8)]
    for c in ids:
        library.add_material(c, f"file-{c}.pdf", MaterialType.PDF, c)

    def work(n):
        c = ids[n % 8]
        if n % 10 == 0:
            return library.create_course(f"Extra {n}").name == f"Extra {n}"
        return [(m.course_id, m.name) for m in library.list_materials(c)] == [(c, f"file-{c}.pdf")]

    with ThreadPoolExecutor(16) as pool:
        assert all(pool.map(work, range(2000)))
    assert len(library.list_courses()) == 8 + 200
    store.close()


def test_K2_a_failed_replacement_keeps_the_old_file_even_if_another_request_commits(tmp_path):
    # Oracle: QAS-04, "0 materials lost", and FR-18's one-transaction replacement: either the whole swap happens or
    # none of it. Here another request saves something after the old file's DELETE, then the swap fails.
    path = tmp_path / "studywise.db"
    store = LocalStore(path)
    library = CourseLibrary(store)
    course = library.create_course("CS 3354").id
    old = library.add_material(course, "lecture.pdf", MaterialType.PDF, 3)
    library.mark_ready(old.id)
    new = library.add_material(course, "~tmp-lecture.pdf", MaterialType.PDF, 4)
    other = threading.Thread(target=lambda: CourseLibrary(store).create_course("Meanwhile"))

    class FailsBeforeUpdate:
        """The real connection, except that the swap's UPDATE is cut off after another request has had its turn."""

        def __getattr__(self, name):
            return getattr(store.conn, name)

        def execute(self, sql, params=()):
            if sql.startswith("UPDATE material SET name"):
                other.start()
                other.join(0.5)  # finishes here if nothing holds it back; otherwise waits for the swap to end
                raise RuntimeError("cut off")
            return store.conn.execute(sql, params)

    library.db = FailsBeforeUpdate()
    with pytest.raises(RuntimeError):
        library.replace_material(old.id, new.id, "lecture.pdf")
    other.join(5)
    store.close()

    reopened = LocalStore(path)
    after = CourseLibrary(reopened)
    after.discard_all_unfinished()  # as the application does when it starts
    assert [(m.name, m.ready) for m in after.list_materials(course)] == [("lecture.pdf", True)]
    assert "Meanwhile" in [c.name for c in after.list_courses()]  # the other request's work is kept too
    reopened.close()
