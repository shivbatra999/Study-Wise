"""LocalApi: accepts StudyUI's requests on 127.0.0.1 and routes each to the service that owns it.

Owner: Lokesh Reddy Penugonda. Decision: ADR-01 (local client-server). Risk R7: loopback only,
every request validated (FastAPI/pydantic models below).

Error mapping, one place:
  RuntimeUnavailable   -> 503 with the FR-15 message and fix-it steps
  AlreadyInCourse      -> 409 naming the file, with can_replace (UC-01 A4, FR-18)
  ImportRejected       -> 422 naming the file (FR-03, FR-16)
  EmptyQuestion, InvalidQuizRequest, ValueError -> 400
  NotImplementedError  -> 501 (a feature not built yet; listed in P3 section 2.2)
"""

import tempfile
from pathlib import Path
from typing import List, Optional

from fastapi import FastAPI, File, Form, Request, UploadFile
from fastapi.responses import FileResponse, JSONResponse
from pydantic import BaseModel

from .answer_service import AnswerService
from .config import Settings, load_settings
from .ingest import AlreadyInCourse, ImportRejected, MaterialIngestor
from .passage_index import PassageIndex
from .quiz_service import InvalidQuizRequest, QuizService
from .runtime_gateway import RUNTIME_HELP_STEPS, OllamaGateway, RuntimeGateway, RuntimeUnavailable
from .store import CourseLibrary, LocalStore

STATIC_DIR = Path(__file__).parent / "static"


class NewCourse(BaseModel):
    name: str


class AskRequest(BaseModel):
    question: str


class QuizRequest(BaseModel):
    material_ids: List[int]
    count: int


class Choice(BaseModel):
    question_id: int
    option_id: int


def create_app(settings: Optional[Settings] = None, gateway: Optional[RuntimeGateway] = None,
               store: Optional[LocalStore] = None) -> FastAPI:
    settings = settings or load_settings()
    gateway = gateway or OllamaGateway(settings)
    store = store or LocalStore(settings.db_path)

    library = CourseLibrary(store)
    library.discard_all_unfinished()  # imports cut off by a crash last time (FR-05, QAS-04)
    index = PassageIndex(store, gateway)
    ingestor = MaterialIngestor(library, index)
    answers = AnswerService(index, gateway, settings)
    quizzes = QuizService(library, index, gateway, settings)

    app = FastAPI(title="Study-Wise")
    app.state.settings = settings

    @app.exception_handler(RuntimeUnavailable)
    async def _runtime_down(_: Request, exc: RuntimeUnavailable):
        return JSONResponse(status_code=503, content={
            "error": "The local AI runtime is not running or has no model installed.",
            "steps": RUNTIME_HELP_STEPS})

    @app.exception_handler(AlreadyInCourse)
    async def _already_in_course(_: Request, exc: AlreadyInCourse):
        # UC-01 A4 / FR-18: the UI asks the student, then re-sends with replace_existing=true.
        return JSONResponse(status_code=409, content={"error": exc.reason, "file": exc.file_name,
                                                      "can_replace": exc.can_replace})

    @app.exception_handler(ImportRejected)
    async def _rejected(_: Request, exc: ImportRejected):
        return JSONResponse(status_code=422, content={"error": exc.reason, "file": exc.file_name})

    @app.exception_handler(ValueError)
    async def _bad_input(_: Request, exc: ValueError):
        return JSONResponse(status_code=400, content={"error": str(exc)})

    @app.exception_handler(NotImplementedError)
    async def _not_built(_: Request, exc: NotImplementedError):
        return JSONResponse(status_code=501, content={"error": "Not built yet", "detail": str(exc)})

    @app.get("/health")
    def health():
        return {"ok": True}

    @app.get("/api/runtime-status")
    def runtime_status():
        s = gateway.status()
        return {"available": s.available, "message": s.message,
                "missing_models": s.missing_models, "steps": [] if s.available else RUNTIME_HELP_STEPS}

    @app.get("/api/courses")
    def list_courses():
        return [c.__dict__ for c in library.list_courses()]

    @app.post("/api/courses", status_code=201)
    def create_course(body: NewCourse):
        return library.create_course(body.name).__dict__

    @app.get("/api/courses/{course_id}/materials")
    def list_materials(course_id: int):
        return [m.__dict__ for m in library.list_materials(course_id)]

    @app.post("/api/courses/{course_id}/materials", status_code=201)
    def import_material(course_id: int, file: UploadFile = File(...),
                              replace_existing: bool = Form(False)):
        # Not async: reading and indexing a file takes seconds, and on the event loop it would freeze every other
        # request until it finished.
        name = Path(file.filename or "upload").name  # never trust a client path
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / name
            path.write_bytes(file.file.read())
            result = ingestor.ingest(course_id, path, replace_existing=replace_existing)
        return {"material": result.material.__dict__ if result.material else None,
                "replaced": result.replaced}

    @app.delete("/api/materials/{material_id}", status_code=204)
    def remove_material(material_id: int):
        library.remove_material(material_id)

    @app.post("/api/courses/{course_id}/ask")
    def ask(course_id: int, body: AskRequest):
        # A blank question raises EmptyQuestion, a ValueError: 400 {"error": "Please type a question."} (UC-02 A3).
        answer = answers.ask(course_id, body.question)
        return {"text": answer.text, "no_material": answer.no_material,
                "citations": [c.__dict__ for c in answer.citations]}

    @app.post("/api/courses/{course_id}/quizzes", status_code=201)
    def create_quiz(course_id: int, body: QuizRequest):
        quiz = quizzes.create_quiz(course_id, body.material_ids, body.count)
        return _quiz_json(quiz, reveal=False)

    @app.post("/api/quizzes/{quiz_id}/choices", status_code=204)
    def choose(quiz_id: int, body: Choice):
        quizzes.choose(quiz_id, body.question_id, body.option_id)

    @app.post("/api/quizzes/{quiz_id}/submit")
    def submit(quiz_id: int):
        # Rows 10a-10c, FR-13 and FR-14: the score, and for every question the correct option with its source.
        result = quizzes.submit(quiz_id)
        return {**_quiz_json(quizzes.get_quiz(quiz_id), reveal=True), **result.__dict__}

    @app.get("/api/quizzes/{quiz_id}")
    def get_quiz(quiz_id: int):
        # The quiz as the student left it. Correct options and sources only once it is submitted (FR-14, row 10c);
        # before that they would give the answers away.
        quiz = quizzes.get_quiz(quiz_id)
        body = _quiz_json(quiz, reveal=quiz.result is not None)
        if quiz.result is not None:
            body.update(quiz.result.__dict__)
        return body

    @app.get("/api/courses/{course_id}/quiz-history")
    def quiz_history(course_id: int):
        return library.list_quiz_records(course_id)

    @app.get("/")
    def index_page():
        return FileResponse(STATIC_DIR / "index.html")

    return app


def _quiz_json(quiz, reveal: bool) -> dict:
    """A quiz for StudyUI. is_correct and the citation appear only when reveal is True (after submitting)."""
    return {
        "id": quiz.id, "requested_count": quiz.requested_count, "submitted": quiz.result is not None,
        "questions": [{
            "id": q.id, "text": q.text,
            "options": [{"id": o.id, "text": o.text, "is_chosen": o.is_chosen,
                         **({"is_correct": o.is_correct} if reveal else {})}
                        for o in q.options],
            **({"citation": q.citation.__dict__} if reveal else {}),
        } for q in quiz.questions],
    }
