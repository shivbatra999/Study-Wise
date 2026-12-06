"""RuntimeGateway: the only component that talks to the local LLM runtime (ADR-02).

Owner: Nandhan Alahari.
Every other component calls these three methods and nothing else, so tests can swap in
tests/fakes.py::FakeRuntimeGateway and never need Ollama running.
"""

import json
import urllib.error
import urllib.request
from abc import ABC, abstractmethod
from dataclasses import dataclass
from typing import List, Optional


class RuntimeUnavailable(Exception):
    """Raised when the runtime is not running or the model is not installed (FR-15)."""


# FR-15: the message and fix-it steps shown to the student. One place, so UI and tests agree.
RUNTIME_HELP_STEPS = [
    "Open the Ollama app, or run: ollama serve",
    "Install the models once: ollama pull llama3.2:3b  and  ollama pull nomic-embed-text",
    "Then ask your question again.",
]

# QAS-04: the student must see the runtime-down message within 5 s, so the status check gets its own
# short timeout instead of the long one used for generating answers.
STATUS_TIMEOUT_S = 3.0

# Most tokens one generate call may produce. In the P3 check llama3.2:3b, asked for 20 quiz questions in one call,
# kept generating for over 300 s; without a cap such a call only ends at the request timeout and the student is told
# the runtime is down. Every normal reply measured (5 quiz questions, about 250-470 tokens) fits well inside this.
MAX_OUTPUT_TOKENS = 1024


@dataclass
class RuntimeStatus:
    available: bool
    message: str
    missing_models: List[str]


class RuntimeGateway(ABC):
    @abstractmethod
    def status(self) -> RuntimeStatus:
        """Report whether the runtime answers and the configured models are installed."""

    @abstractmethod
    def generate(self, prompt: str) -> str:
        """Return the model's complete answer text. Raise RuntimeUnavailable on failure."""

    @abstractmethod
    def embed(self, texts: List[str]) -> List[List[float]]:
        """Return one vector per text, same order. Raise RuntimeUnavailable on failure."""


def model_installed(wanted: str, installed: List[str]) -> bool:
    """True if `wanted` is among Ollama's installed model names.

    Ollama lists names with a tag ("nomic-embed-text:latest"). A setting without a tag
    ("nomic-embed-text") matches any installed tag of that name; a setting with a tag
    ("llama3.2:3b") must match that tag exactly, so "llama3.2:1b" does not count (ADR-04).
    """
    if wanted in installed:
        return True
    if ":" in wanted:
        name, tag = wanted.split(":", 1)
        return tag == "latest" and name in installed
    return any(m.split(":", 1)[0] == wanted for m in installed)


class OllamaGateway(RuntimeGateway):
    """Calls Ollama's HTTP API on 127.0.0.1 (deployment view 6.4), standard library only, as spike S-01 did.

      status():   GET  {ollama_url}/api/tags      -> are answer_model and embed_model installed?
      generate(): POST {ollama_url}/api/generate  {"model", "prompt", "stream": false,
                                                   "options": {"temperature": 0, "num_predict": MAX_OUTPUT_TOKENS}}
      embed():    POST {ollama_url}/api/embed     {"model", "input": [...]}
    Any connection error, timeout, non-200 reply or malformed reply -> RuntimeUnavailable.
    """

    def __init__(self, settings):
        self.settings = settings
        self.base_url = settings.ollama_url.rstrip("/")
        # CON-01: never use a proxy. The default opener honours HTTP_PROXY / http_proxy, which would send
        # prompts (with course passages) to a proxy instead of the runtime on 127.0.0.1.
        self._opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))

    def _call(self, path: str, payload: Optional[dict] = None, timeout: Optional[float] = None) -> dict:
        data = None if payload is None else json.dumps(payload).encode("utf-8")
        req = urllib.request.Request(self.base_url + path, data=data,
                                     method="GET" if payload is None else "POST",
                                     headers={"Content-Type": "application/json"})
        try:
            with self._opener.open(req, timeout=timeout or self.settings.request_timeout_s) as resp:
                body = json.loads(resp.read().decode("utf-8"))
        except urllib.error.HTTPError as e:
            # e.g. 404 "model not found" when the model was never pulled (FR-15).
            raise RuntimeUnavailable(f"runtime replied {e.code} to {path}") from e
        except (urllib.error.URLError, OSError) as e:  # refused, unreachable, timed out
            raise RuntimeUnavailable(f"runtime not reachable at {self.base_url}: {e}") from e
        except ValueError as e:  # body was not JSON
            raise RuntimeUnavailable(f"runtime sent an unreadable reply to {path}") from e
        if not isinstance(body, dict):  # ADR-05: e.g. [] or "busy" would break .get() below
            raise RuntimeUnavailable(f"runtime sent an unexpected reply to {path}")
        return body

    def status(self) -> RuntimeStatus:
        wanted = [self.settings.answer_model, self.settings.embed_model]
        try:
            body = self._call("/api/tags", timeout=STATUS_TIMEOUT_S)
        except RuntimeUnavailable:
            return RuntimeStatus(False, "The local AI runtime is not running.", wanted)
        installed = [m.get("name", "") for m in body.get("models", []) if isinstance(m, dict)]
        missing = [m for m in wanted if not model_installed(m, installed)]
        if missing:
            return RuntimeStatus(False, "Required models are not installed: " + ", ".join(missing), missing)
        return RuntimeStatus(True, "ready", [])

    def generate(self, prompt: str) -> str:
        body = self._call("/api/generate", {
            "model": self.settings.answer_model,
            "prompt": prompt,
            "stream": False,
            # temperature 0: repeatable answers for QR-03 scoring; num_predict: a stuck reply ends instead of timing out
            "options": {"temperature": 0, "num_predict": MAX_OUTPUT_TOKENS},
        })
        text = body.get("response")
        if not isinstance(text, str):
            raise RuntimeUnavailable("runtime reply had no answer text")
        return text

    def embed(self, texts: List[str]) -> List[List[float]]:
        if not texts:
            return []
        body = self._call("/api/embed", {"model": self.settings.embed_model, "input": list(texts)})
        vectors = body.get("embeddings")
        if not isinstance(vectors, list) or len(vectors) != len(texts):
            raise RuntimeUnavailable("runtime returned the wrong number of embeddings")
        return vectors
