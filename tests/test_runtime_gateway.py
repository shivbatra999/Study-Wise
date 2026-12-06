"""OllamaGateway tests against a stand-in HTTP server on 127.0.0.1, so no real Ollama or model is needed.

Each test names the requirement, decision or quality scenario its expected result comes from.
"""

import json
import socket
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import pytest

from studywise.config import Settings
from studywise.runtime_gateway import (MAX_OUTPUT_TOKENS, OllamaGateway, RuntimeUnavailable, STATUS_TIMEOUT_S,
                                       model_installed)


class FakeOllama:
    """Records each request and answers with whatever the test scripted for that path."""

    def __init__(self):
        self.requests = []  # (method, path, parsed JSON body or None)
        self.routes = {}    # path -> (status code, body bytes)
        outer = self

        class Handler(BaseHTTPRequestHandler):
            def _reply(self, method):
                length = int(self.headers.get("Content-Length") or 0)
                raw = self.rfile.read(length) if length else b""
                outer.requests.append((method, self.path, json.loads(raw) if raw else None))
                code, body = outer.routes.get(self.path, (404, b'{"error":"not found"}'))
                self.send_response(code)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)

            def do_GET(self):
                self._reply("GET")

            def do_POST(self):
                self._reply("POST")

            def log_message(self, *args):
                pass

        self.server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self.url = f"http://127.0.0.1:{self.server.server_address[1]}"
        threading.Thread(target=self.server.serve_forever, kwargs={"poll_interval": 0.02}, daemon=True).start()

    def route(self, path, body, code=200):
        self.routes[path] = (code, body if isinstance(body, bytes) else json.dumps(body).encode())

    def close(self):
        self.server.shutdown()
        self.server.server_close()


@pytest.fixture
def ollama():
    server = FakeOllama()
    yield server
    server.close()


@pytest.fixture
def gw(ollama, tmp_path):
    return OllamaGateway(Settings(data_dir=tmp_path, ollama_url=ollama.url, request_timeout_s=5))


@pytest.fixture
def down_gateway(tmp_path):
    # A port that was just free and is now closed: connecting is refused, as when Ollama is not running.
    s = socket.socket()
    s.bind(("127.0.0.1", 0))
    port = s.getsockname()[1]
    s.close()
    return OllamaGateway(Settings(data_dir=tmp_path, ollama_url=f"http://127.0.0.1:{port}", request_timeout_s=5))


TAGS_BOTH = {"models": [{"name": "llama3.2:3b"}, {"name": "nomic-embed-text:latest"}]}


# --- status() -----------------------------------------------------------------

def test_G1_status_ready_when_both_models_installed(gw, ollama):
    # Oracle: FR-15 (inverse) / ADR-04: runtime up with llama3.2:3b and nomic-embed-text -> available.
    ollama.route("/api/tags", TAGS_BOTH)
    s = gw.status()
    assert s.available is True and s.missing_models == []
    assert ollama.requests == [("GET", "/api/tags", None)]


def test_G2_status_lists_missing_model(gw, ollama):
    # Oracle: FR-15, "the runtime ... has no model installed" must be reported, naming what to pull.
    ollama.route("/api/tags", {"models": [{"name": "nomic-embed-text:latest"}]})
    s = gw.status()
    assert s.available is False
    assert s.missing_models == ["llama3.2:3b"]
    assert "llama3.2:3b" in s.message


def test_G3_status_runtime_down_reports_both_models(down_gateway):
    # Oracle: FR-15 and QAS-04: runtime stopped -> not available, both models listed, no exception escapes.
    s = down_gateway.status()
    assert s.available is False
    assert s.missing_models == ["llama3.2:3b", "nomic-embed-text"]


def test_G4_status_answers_within_qas04_limit_when_runtime_hangs(tmp_path):
    # Oracle: QAS-04, "message shown within 5 s". A runtime that accepts the connection but never replies
    # must not hold the status check for the 60 s answer timeout.
    listener = socket.socket()
    listener.bind(("127.0.0.1", 0))
    listener.listen(1)
    try:
        url = f"http://127.0.0.1:{listener.getsockname()[1]}"
        gw = OllamaGateway(Settings(data_dir=tmp_path, ollama_url=url, request_timeout_s=60))
        start = time.monotonic()
        s = gw.status()
        elapsed = time.monotonic() - start
    finally:
        listener.close()
    assert s.available is False
    assert STATUS_TIMEOUT_S <= 5 and elapsed < 5


def test_G5_untagged_and_tagged_model_names_match_correctly():
    # Oracle: ADR-04, the configured default is exactly llama3.2:3b; Ollama adds ":latest" to untagged pulls.
    assert model_installed("nomic-embed-text", ["nomic-embed-text:latest"])
    assert model_installed("llama3.2:3b", ["llama3.2:3b"])
    assert model_installed("nomic-embed-text:latest", ["nomic-embed-text"])
    assert not model_installed("llama3.2:3b", ["llama3.2:1b", "llama3.1:8b"])
    assert not model_installed("llama3.2", ["llama3.2-vision:latest"])


# --- generate() ---------------------------------------------------------------

def test_G6_generate_sends_configured_model_non_streaming_temperature_zero(gw, ollama):
    # Oracle: ADR-02 (gateway owns the runtime call), ADR-04 (llama3.2:3b), repeatable answers for QR-03, and a cap
    # on output length so a stuck reply ends rather than looking like FR-15 "runtime down" after the timeout.
    ollama.route("/api/generate", {"response": "Use cases describe actor goals [1]."})
    assert gw.generate("Q?") == "Use cases describe actor goals [1]."
    method, path, body = ollama.requests[-1]
    assert (method, path) == ("POST", "/api/generate")
    assert body == {"model": "llama3.2:3b", "prompt": "Q?", "stream": False,
                    "options": {"temperature": 0, "num_predict": MAX_OUTPUT_TOKENS}}
    assert 0 < MAX_OUTPUT_TOKENS <= 2048


def test_G7_generate_model_not_pulled_raises_runtime_unavailable(gw, ollama):
    # Oracle: FR-15, "no model installed": Ollama answers 404 for an unknown model.
    ollama.route("/api/generate", {"error": "model 'llama3.2:3b' not found"}, code=404)
    with pytest.raises(RuntimeUnavailable):
        gw.generate("Q?")


def test_G8_generate_runtime_down_raises_runtime_unavailable(down_gateway):
    # Oracle: FR-15 / UC-02 A5, the API turns RuntimeUnavailable into the fix-it message.
    with pytest.raises(RuntimeUnavailable):
        down_gateway.generate("Q?")


@pytest.mark.parametrize("body", [b"not json", json.dumps({"done": True}).encode()])
def test_G9_generate_malformed_reply_raises_runtime_unavailable(gw, ollama, body):
    # Oracle: ADR-05, runtime output is checked before use; a reply without answer text is not passed on.
    ollama.route("/api/generate", body)
    with pytest.raises(RuntimeUnavailable):
        gw.generate("Q?")


# --- embed() ------------------------------------------------------------------

def test_G10_embed_sends_all_texts_in_one_request(gw, ollama):
    # Oracle: ADR-03 / QAS-02, pages are embedded in one batched call with nomic-embed-text.
    ollama.route("/api/embed", {"embeddings": [[0.1, 0.2], [0.3, 0.4]]})
    assert gw.embed(["page one", "page two"]) == [[0.1, 0.2], [0.3, 0.4]]
    assert ollama.requests == [("POST", "/api/embed",
                                {"model": "nomic-embed-text", "input": ["page one", "page two"]})]


def test_G11_embed_empty_list_makes_no_request(gw, ollama):
    # Oracle: RuntimeGateway.embed contract, "one vector per text": no texts -> no vectors, no runtime call.
    assert gw.embed([]) == []
    assert ollama.requests == []


def test_G12_embed_wrong_vector_count_raises(gw, ollama):
    # Oracle: ADR-05 and the embed contract "one vector per text, same order".
    ollama.route("/api/embed", {"embeddings": [[0.1, 0.2]]})
    with pytest.raises(RuntimeUnavailable):
        gw.embed(["a", "b"])


def test_G13_embed_runtime_down_raises(down_gateway):
    # Oracle: FR-15, importing while the runtime is stopped is reported, not crashed.
    with pytest.raises(RuntimeUnavailable):
        down_gateway.embed(["a"])


def test_G14_gateway_only_talks_to_loopback_by_default(tmp_path):
    # Oracle: CON-01 / ADR-02 / deployment view 6.4, the runtime is reached on 127.0.0.1 only.
    assert OllamaGateway(Settings(data_dir=tmp_path)).base_url == "http://127.0.0.1:11434"


@pytest.mark.parametrize("var", ["HTTP_PROXY", "http_proxy", "ALL_PROXY"])
def test_G15_proxy_settings_are_ignored(gw, ollama, monkeypatch, var):
    # Oracle: CON-01 and QAS-03, "0 packets from Study-Wise processes to any non-loopback address": a proxy set in
    # the environment (common on campus machines) must not receive prompts. The proxy here is a closed port, so the
    # call only succeeds if it went straight to the runtime.
    s = socket.socket()
    s.bind(("127.0.0.1", 0))
    closed = s.getsockname()[1]
    s.close()
    monkeypatch.setenv(var, f"http://127.0.0.1:{closed}")
    monkeypatch.delenv("NO_PROXY", raising=False)
    monkeypatch.delenv("no_proxy", raising=False)
    ollama.route("/api/generate", {"response": "direct"})
    assert gw.generate("Q?") == "direct"
    assert ollama.requests[-1][1] == "/api/generate"


@pytest.mark.parametrize("path, call", [("/api/tags", "status"), ("/api/generate", "generate"),
                                        ("/api/embed", "embed")])
@pytest.mark.parametrize("body", [[], "busy", 3])
def test_G16_reply_that_is_not_a_json_object_is_runtime_unavailable(gw, ollama, path, call, body):
    # Oracle: ADR-05 (runtime output is checked before use) and FR-15: a malformed reply becomes the runtime
    # message, never a 500. status() reports not-available instead of raising (QAS-04).
    ollama.route(path, body)
    if call == "status":
        assert gw.status().available is False
    else:
        with pytest.raises(RuntimeUnavailable):
            gw.generate("Q?") if call == "generate" else gw.embed(["a"])
