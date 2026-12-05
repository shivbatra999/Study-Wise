"""Test double for RuntimeGateway, so the suite runs without Ollama and gives the same answer every time.

Embeddings: a bag-of-words vector over hashed lowercase words. Texts sharing words get a higher
cosine similarity, which is all the tests need to steer retrieval and the ADR-06 gate.
Generation: scripted. Tests queue the exact replies the "model" should give, in order.
"""

import hashlib
import math
import re
from collections import deque
from typing import Iterable, List

from studywise.runtime_gateway import RuntimeGateway, RuntimeStatus, RuntimeUnavailable

DIM = 256


def _bucket(word: str) -> int:
    return int(hashlib.md5(word.encode()).hexdigest(), 16) % DIM


def embed_text(text: str) -> List[float]:
    vec = [0.0] * DIM
    for word in re.findall(r"[a-z0-9]+", text.lower()):
        vec[_bucket(word)] += 1.0
    norm = math.sqrt(sum(v * v for v in vec)) or 1.0
    return [v / norm for v in vec]


class FakeRuntimeGateway(RuntimeGateway):
    def __init__(self, replies: Iterable[str] = (), available: bool = True):
        self.replies = deque(replies)
        self.available = available
        self.prompts: List[str] = []  # every prompt sent, so tests can assert what reached the model
        self.embed_calls = 0

    def queue(self, *replies: str) -> None:
        self.replies.extend(replies)

    def status(self) -> RuntimeStatus:
        if self.available:
            return RuntimeStatus(True, "ready", [])
        return RuntimeStatus(False, "runtime not running", ["llama3.2:3b", "nomic-embed-text"])

    def generate(self, prompt: str) -> str:
        if not self.available:
            raise RuntimeUnavailable("fake runtime is down")
        self.prompts.append(prompt)
        if not self.replies:
            raise AssertionError("FakeRuntimeGateway: the test did not queue a reply for this prompt")
        return self.replies.popleft()

    def embed(self, texts: List[str]) -> List[List[float]]:
        if not self.available:
            raise RuntimeUnavailable("fake runtime is down")
        self.embed_calls += 1
        return [embed_text(t) for t in texts]
