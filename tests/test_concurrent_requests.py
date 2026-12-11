"""Requests that arrive at the same moment (the page polls the runtime while it loads courses and files)."""

from concurrent.futures import ThreadPoolExecutor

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
