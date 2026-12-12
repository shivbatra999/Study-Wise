"""QR-04 input: generate quiz questions through the real Study-Wise system for two reviewers to judge.

QR-04 (P2 3.2): "at least 80% of generated multiple-choice questions shall have exactly one defensible correct option",
measured by generating 30 questions, two reviewers judging each independently, pass if at least 24 / 30 are agreed valid.

Each material goes into its own course, as a student would set it up, and the questions come from
QuizService.create_quiz with the app's default settings and OllamaGateway (llama3.2:3b, ADR-04), so they have passed the
same ADR-05 checks (quiz_checker) a student's quiz passes. A short quiz (UC-03 A7) is topped up with further quizzes;
a question already collected (same text) is skipped.

    python docs/p3/qr04/make_question_set.py --material <file> 15 --material <file> 15

The materials are not committed. The sheet records each question's file and page, so the reviewers can open the
source page, and the file's SHA-256, so they can confirm they are reading the same file.
"""

import argparse
import csv
import hashlib
import json
import platform
import subprocess
import sys
import tempfile
from dataclasses import replace
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "backend"))

from studywise.config import Settings  # noqa: E402
from studywise.ingest import MaterialIngestor  # noqa: E402
from studywise.passage_index import PassageIndex  # noqa: E402
from studywise.quiz_service import QuizService  # noqa: E402
from studywise.runtime_gateway import OllamaGateway  # noqa: E402
from studywise.store import CourseLibrary, LocalStore  # noqa: E402

OUT = Path(__file__).resolve().parent
FIELDS = ["id", "course_material", "question", "A", "B", "C", "D", "key", "source_page",
          "reviewer_1_valid", "reviewer_1_note", "reviewer_2_valid", "reviewer_2_note", "agreed_valid"]
MAX_ATTEMPTS = 20  # one quiz of each size; repeating a size repeats its questions


# The model runs at temperature 0, so the same request returns the same questions. The pages QuizService samples
# depend on how many questions are asked for, so each attempt asks for a different number.
QUIZ_SIZES = [20, 15, 10, 17, 12, 8, 19, 14, 5, 11, 16, 7, 18, 13, 9, 6, 4, 3, 2, 1]


def collect(service, course_id, material_id, wanted):
    seen, questions = set(), []
    for attempt in range(MAX_ATTEMPTS):
        if len(questions) >= wanted:
            break
        quiz = service.create_quiz(course_id, [material_id], QUIZ_SIZES[attempt % len(QUIZ_SIZES)])
        for q in quiz.questions:
            key = q.text.strip().lower()
            if key not in seen and len(questions) < wanted:
                seen.add(key)
                questions.append(q)
    return questions


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--material", nargs=2, action="append", required=True, metavar=("FILE", "COUNT"))
    args = ap.parse_args(argv)

    rows, sources = [], []
    with tempfile.TemporaryDirectory() as data_dir:
        settings = replace(Settings(), data_dir=Path(data_dir))
        store = LocalStore(settings.db_path)
        library, gateway = CourseLibrary(store), OllamaGateway(settings)
        if not gateway.status().available:
            sys.exit("Ollama is not ready: " + gateway.status().message)
        index = PassageIndex(store, gateway)
        service = QuizService(library, index, gateway, settings)
        for path_text, count in args.material:
            path = Path(path_text)
            course = library.create_course(path.stem)
            material = MaterialIngestor(library, index).ingest(course.id, path).material
            questions = collect(service, course.id, material.id, int(count))
            sources.append({"file": path.name, "pages": material.page_count, "asked": int(count),
                            "collected": len(questions), "sha256": hashlib.sha256(path.read_bytes()).hexdigest()})
            print(f"{path.name}: {len(questions)} of {count} questions")
            for q in questions:
                letters = "ABCD"
                rows.append({"id": f"Q{len(rows) + 1:02d}", "course_material": path.name, "question": q.text,
                             **{letters[i]: o.text for i, o in enumerate(q.options)},
                             "key": letters[next(i for i, o in enumerate(q.options) if o.is_correct)],
                             "source_page": q.citation.page})
        store.close()

    with open(OUT / "qr04-questions.csv", "w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=FIELDS)
        writer.writeheader()
        writer.writerows(rows)
    run = {"date": date.today().isoformat(), "answer_model": settings.answer_model,
           "machine": f"{platform.system()} {platform.machine()}",
           "code": subprocess.run(["git", "-C", str(ROOT), "rev-parse", "--short", "HEAD"],
                                  capture_output=True, text=True).stdout.strip(),
           "sources": sources, "questions": len(rows)}
    (OUT / "qr04-run.json").write_text(json.dumps(run, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(run, indent=2))


if __name__ == "__main__":
    main()
