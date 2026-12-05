"""Runtime settings for Study-Wise.

Every value can be overridden with an environment variable, so nothing here depends
on whose laptop the code runs on. No credentials exist or are needed (CON-02).
"""

import os
from dataclasses import dataclass
from pathlib import Path


def _default_data_dir() -> Path:
    # One folder in the user's home directory; never a hard-coded username.
    return Path(os.environ.get("STUDYWISE_DATA_DIR", Path.home() / ".studywise"))


@dataclass(frozen=True)
class Settings:
    # ADR-01 / QAS-03 / R7: bind to loopback only, never 0.0.0.0.
    host: str = "127.0.0.1"
    port: int = int(os.environ.get("STUDYWISE_PORT", "8765"))

    # FR-05 / ADR-03: one SQLite file on the device.
    data_dir: Path = _default_data_dir()

    # ADR-02: the local runtime, reached only through RuntimeGateway.
    ollama_url: str = os.environ.get("STUDYWISE_OLLAMA_URL", "http://127.0.0.1:11434")
    # ADR-04: 3B-class default model. The 8B model is never used in P3 (8 GB hardware safety).
    answer_model: str = os.environ.get("STUDYWISE_MODEL", "llama3.2:3b")
    embed_model: str = os.environ.get("STUDYWISE_EMBED_MODEL", "nomic-embed-text")
    request_timeout_s: float = float(os.environ.get("STUDYWISE_TIMEOUT", "60"))

    # ADR-03 / S-01: top-3 passages; ADR-06: similarity gate value measured in S-01.
    top_k: int = 3
    similarity_gate: float = 0.55

    # FR-10: quiz size limits.
    min_quiz_questions: int = 1
    max_quiz_questions: int = 20

    @property
    def db_path(self) -> Path:
        return self.data_dir / "studywise.db"


def load_settings() -> Settings:
    return Settings()
