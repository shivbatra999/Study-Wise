"""Skeleton checks. Each test names the requirement or decision its expected result comes from."""

from fastapi.testclient import TestClient

from fakes import FakeRuntimeGateway, embed_text
from studywise.api import create_app
from studywise.config import Settings
from studywise.runtime_gateway import RUNTIME_HELP_STEPS
from studywise.store import CourseLibrary


def test_S1_server_binds_to_loopback_only():
    # Oracle: ADR-01 and risk R7, "LocalApi binds to 127.0.0.1 only".
    assert Settings().host == "127.0.0.1"


def test_S2_default_model_is_the_3b_model():
    # Oracle: ADR-04, "Default to llama3.2:3b".
    assert Settings().answer_model == "llama3.2:3b"


def test_S3_runtime_down_reports_steps(settings, store):
    # Oracle: FR-15, "tell the student, with steps to fix it, when the runtime is not running".
    app = create_app(settings, gateway=FakeRuntimeGateway(available=False), store=store)
    body = TestClient(app).get("/api/runtime-status").json()
    assert body["available"] is False
    assert body["steps"] == RUNTIME_HELP_STEPS


def test_S4_unbuilt_feature_answers_501_not_500(settings, store, gateway, monkeypatch):
    # Oracle: LocalApi error mapping (api.py docstring): a feature not built yet is reported as such. The method is
    # replaced by one that is not built, so this keeps checking the mapping once Pranab's FR-17 lands.
    def not_built(self, course_id):
        raise NotImplementedError("Owner: Pranab - FR-17")
    monkeypatch.setattr(CourseLibrary, "list_quiz_records", not_built)
    client = TestClient(create_app(settings, gateway=gateway, store=store))
    assert client.get("/api/courses/1/quiz-history").status_code == 501


def test_S5_fake_embedding_ranks_shared_words_higher():
    # Oracle: tests/fakes.py contract, which the retrieval tests depend on.
    import math
    q = embed_text("architecture decision record headings")
    near = embed_text("An architecture decision record has five headings")
    far = embed_text("Southwest cancelled flights in December")
    cos = lambda a, b: sum(x * y for x, y in zip(a, b))
    assert cos(q, near) > cos(q, far)
    assert math.isclose(sum(v * v for v in near), 1.0, rel_tol=1e-9)
