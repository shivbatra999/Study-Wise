"""StudyUI checks (static/index.html). Each test names the requirement or decision its expected result comes from.

The page's behaviour was also driven in headless Chrome during development (see the PR); these tests pin the
properties that must never regress.
"""

import re
from pathlib import Path

from fastapi.testclient import TestClient

from studywise.api import create_app

# The page holds a few non-ASCII characters (an arrow, a check mark). Read it as UTF-8 explicitly: without it, Windows
# uses its own code page (cp1252) and the whole suite stops before any test runs.
PAGE = (Path(__file__).resolve().parents[1] / "backend" / "studywise" / "static" / "index.html").read_text(
    encoding="utf-8")


def test_U1_backend_serves_the_page_at_root(settings, store, gateway):
    # Oracle: ADR-01, "a browser user interface served by one Python backend process bound to 127.0.0.1".
    r = TestClient(create_app(settings, gateway=gateway, store=store)).get("/")
    assert r.status_code == 200 and "text/html" in r.headers["content-type"]
    assert "<title>Study-Wise</title>" in r.text


def test_U2_page_loads_nothing_from_another_site():
    # Oracle: CON-01, nothing is transmitted "to any destination outside the student's device"; QAS-03 counts
    # packets to non-loopback addresses. A script, font, stylesheet or image from a CDN would be one.
    assert not re.search(r"""(src|href|action)\s*=\s*["']?\s*(https?:)?//""", PAGE, re.I)
    assert not re.search(r"""(fetch|import|url)\s*\(\s*["'`]\s*(https?:)?//""", PAGE, re.I)
    assert "@import" not in PAGE


def test_U3_page_never_inserts_text_as_html():
    # Oracle: ADR-05 (runtime output is not trusted) and R7 (every input validated): answer text, quiz text and file
    # names are inserted as text nodes, so model output or a crafted file name cannot run script in the page.
    for sink in ("innerHTML", "outerHTML", "insertAdjacentHTML", "document.write", "eval("):
        assert sink not in PAGE, sink


def test_U4_page_shows_the_fr15_steps_and_the_501_message():
    # Oracle: FR-15, "tell the student, with steps to fix it"; the brief's rule that a 501 reads
    # "This feature isn't available yet."; both come from the API's error bodies (api.py docstring).
    assert "/api/runtime-status" in PAGE and "s.steps" in PAGE
    assert "This feature isn't available yet." in PAGE
