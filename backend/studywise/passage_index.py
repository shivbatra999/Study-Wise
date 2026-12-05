"""PassageIndex: holds every passage with its vector and finds the most relevant ones (ADR-03).

Owner: Nandhan Alahari. Realizes the analysis object PassageFinder (P2 5.2).
Vectors come from RuntimeGateway.embed and are stored in the passage.vector column as float32 bytes
(array('f', vec).tobytes()). Similarity is cosine, computed in Python over one course's passages only.
"""

from typing import List, Optional

from .domain import ScoredPassage
from .ingest import PageText


class PassageIndex:
    def __init__(self, store, gateway):
        self.db = store.conn
        self.gateway = gateway

    def add_passages(self, material_id: int, pages: List[PageText]) -> int:
        """Embed every page's text in one gateway.embed call, insert one passage row each.
        Return the number of passages stored."""
        raise NotImplementedError("Owner: Nandhan - ADR-03")

    def find_relevant(self, course_id: int, question: str, k: int = 3,
                      material_ids: Optional[List[int]] = None) -> List[ScoredPassage]:
        """Top-k passages by cosine similarity, highest first, from the given course only (FR-07),
        optionally only from material_ids (FR-12). A removed material's passages never appear (FR-06).
        Empty course -> []."""
        raise NotImplementedError("Owner: Nandhan - ADR-03, FR-07, FR-12")
