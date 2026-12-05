import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))
sys.path.insert(0, str(ROOT / "tests"))

from studywise.config import Settings  # noqa: E402
from studywise.store import LocalStore  # noqa: E402

from fakes import FakeRuntimeGateway  # noqa: E402

FIXTURES = ROOT / "tests" / "fixtures"


@pytest.fixture
def settings(tmp_path):
    # A throwaway data folder per test: no test touches a real ~/.studywise.
    return Settings(data_dir=tmp_path)


@pytest.fixture
def store():
    s = LocalStore(":memory:")
    yield s
    s.close()


@pytest.fixture
def gateway():
    return FakeRuntimeGateway()


@pytest.fixture
def fixtures_dir():
    return FIXTURES
