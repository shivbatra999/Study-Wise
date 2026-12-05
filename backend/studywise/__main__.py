"""Run Study-Wise: python -m studywise  (from the backend/ folder). Opens on http://127.0.0.1:8765"""

import uvicorn

from .api import create_app
from .config import load_settings


def main() -> None:
    settings = load_settings()
    # ADR-01 / R7: host is always 127.0.0.1, never 0.0.0.0.
    uvicorn.run(create_app(settings), host=settings.host, port=settings.port)


if __name__ == "__main__":
    main()
