"""RuntimeGateway: the only component that talks to the local LLM runtime (ADR-02).

Owner: Nandhan Alahari.
Every other component calls these three methods and nothing else, so tests can swap in
tests/fakes.py::FakeRuntimeGateway and never need Ollama running.
"""

from abc import ABC, abstractmethod
from dataclasses import dataclass
from typing import List


class RuntimeUnavailable(Exception):
    """Raised when the runtime is not running or the model is not installed (FR-15)."""


# FR-15: the message and fix-it steps shown to the student. One place, so UI and tests agree.
RUNTIME_HELP_STEPS = [
    "Open the Ollama app, or run: ollama serve",
    "Install the models once: ollama pull llama3.2:3b  and  ollama pull nomic-embed-text",
    "Then ask your question again.",
]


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


class OllamaGateway(RuntimeGateway):
    """Calls Ollama's HTTP API on 127.0.0.1 (deployment view 6.4). Owner: Nandhan.

    To implement with the standard library (urllib.request, json), as spike S-01 did:
      status():   GET  {ollama_url}/api/tags   -> check answer_model and embed_model are listed
      generate(): POST {ollama_url}/api/generate  {"model": answer_model, "prompt": ..., "stream": false}
      embed():    POST {ollama_url}/api/embed     {"model": embed_model, "input": [...]}
    Any connection error, timeout or non-200 reply -> raise RuntimeUnavailable.
    """

    def __init__(self, settings):
        self.settings = settings

    def status(self) -> RuntimeStatus:
        raise NotImplementedError("Owner: Nandhan - ADR-02, FR-15")

    def generate(self, prompt: str) -> str:
        raise NotImplementedError("Owner: Nandhan - ADR-02")

    def embed(self, texts: List[str]) -> List[List[float]]:
        raise NotImplementedError("Owner: Nandhan - ADR-02, ADR-03")
