"""PassageIndex: holds every passage with its vector and finds the most relevant ones (ADR-03).

Owner: Nandhan Alahari. Realizes the analysis object PassageFinder (P2 5.2).
Vectors come from RuntimeGateway.embed and are stored in the passage.vector column as float32 bytes
(array('f', vec).tobytes()). Similarity is cosine, computed in Python over one course's passages only.
"""

import math
from array import array
from typing import List, Optional, Sequence, Tuple

from .domain import Passage, ScoredPassage
from .ingest import PageText


def _to_blob(vec: Sequence[float]) -> bytes:
    return array("f", vec).tobytes()


def _from_blob(blob: bytes) -> List[float]:
    vec = array("f")
    vec.frombytes(blob)
    return vec.tolist()


def cosine(a: Sequence[float], b: Sequence[float]) -> float:
    """Cosine similarity; 0.0 when either vector is all zeros (nothing to compare)."""
    dot = sum(x * y for x, y in zip(a, b))
    na = math.sqrt(sum(x * x for x in a))
    nb = math.sqrt(sum(y * y for y in b))
    if na == 0.0 or nb == 0.0:
        return 0.0
    return dot / (na * nb)


FLOAT32_BYTES = array("f").itemsize  # 4


class IndexMismatch(ValueError):
    """Stored vectors were made by a different embedding model than the one configured now."""


class PassageIndex:
    def __init__(self, store, gateway):
        self.db = store.conn
        self.gateway = gateway

    def add_passages(self, material_id: int, pages: List[PageText]) -> int:
        """Embed every page's text in one gateway.embed call, insert one passage row each.
        Return the number of passages stored."""
        if not pages:
            return 0
        vectors = self.gateway.embed([p.text for p in pages])
        if len(vectors) != len(pages):
            # ADR-05: runtime output is checked before we rely on it.
            raise ValueError(f"embed returned {len(vectors)} vectors for {len(pages)} passages")
        self.db.executemany(
            "INSERT INTO passage (material_id, page, text, vector) VALUES (?, ?, ?, ?)",
            [(material_id, p.page, p.text, _to_blob(v)) for p, v in zip(pages, vectors)],
        )
        self.db.commit()
        return len(pages)

    def find_relevant(self, course_id: int, question: str, k: int = 3,
                      material_ids: Optional[List[int]] = None) -> List[ScoredPassage]:
        """Top-k passages by cosine similarity, highest first, from the given course only (FR-07),
        optionally only from material_ids (FR-12). A removed material's passages never appear (FR-06),
        nor do those of a material whose import never finished (material.ready = 0).
        Empty course -> []. Raises IndexMismatch if stored vectors and the question vector differ in length."""
        if k <= 0 or (material_ids is not None and not material_ids):
            return []
        sql = ("SELECT p.id, p.material_id, p.page, p.text, p.vector, m.name AS material_name "
               "FROM passage p JOIN material m ON m.id = p.material_id "
               "WHERE m.course_id = ? AND m.ready = 1 AND p.vector IS NOT NULL")
        params: list = [course_id]
        if material_ids is not None:
            sql += f" AND p.material_id IN ({','.join('?' * len(material_ids))})"
            params.extend(material_ids)
        rows = self.db.execute(sql, params).fetchall()
        if not rows:
            return []  # nothing to search: no runtime call needed

        query_vec = self.gateway.embed([question])[0]
        stored_lengths = {len(r["vector"]) // FLOAT32_BYTES for r in rows}
        if stored_lengths != {len(query_vec)}:
            # A different embedding model was configured after import: zip() would silently compare
            # mismatched vectors and the scores would mean nothing.
            raise IndexMismatch(
                f"Stored passages have {sorted(stored_lengths)}-number vectors but the embedding model returned "
                f"{len(query_vec)}. Re-import this course's materials after changing the embedding model.")
        scored = [
            ScoredPassage(
                passage=Passage(id=r["id"], material_id=r["material_id"], page=r["page"], text=r["text"]),
                material_name=r["material_name"],
                score=cosine(query_vec, _from_blob(r["vector"])),
            )
            for r in rows
        ]
        # Highest score first; passage id breaks ties so results are repeatable.
        scored.sort(key=lambda s: (-s.score, s.passage.id))
        return scored[:k]

    def sample_passages(self, course_id: int, material_ids: List[int], n: int) -> List[Tuple[Passage, str]]:
        """Up to n passages from the chosen materials (UC-03 row 6b), shared across the materials and spread
        over each one's pages.

        A quiz has no question to rank by, so instead of find_relevant it takes pages across the selection.
        The n slots are dealt round-robin to the chosen materials (a 3-page deck chosen with a 60-page deck still
        gets its share), then each material's slots are spread evenly over its pages. Only ready materials in
        the given course count (FR-07, FR-12). Returns (passage, material name) pairs in material and page order;
        no runtime call.
        """
        if n <= 0 or not material_ids:
            return []
        rows = self.db.execute(
            "SELECT p.id, p.material_id, p.page, p.text, m.name AS material_name "
            "FROM passage p JOIN material m ON m.id = p.material_id "
            f"WHERE m.course_id = ? AND m.ready = 1 AND p.material_id IN ({','.join('?' * len(material_ids))}) "
            "ORDER BY m.id, p.page, p.id",
            [course_id, *material_ids],
        ).fetchall()
        groups: List[list] = []
        for r in rows:
            if not groups or groups[-1][0]["material_id"] != r["material_id"]:
                groups.append([])
            groups[-1].append(r)

        quotas = [0] * len(groups)
        while sum(quotas) < n and any(q < len(g) for q, g in zip(quotas, groups)):
            for i, g in enumerate(groups):
                if sum(quotas) < n and quotas[i] < len(g):
                    quotas[i] += 1

        picked = [g[j * len(g) // q] for g, q in zip(groups, quotas) for j in range(q)]
        return [(Passage(id=r["id"], material_id=r["material_id"], page=r["page"], text=r["text"]),
                 r["material_name"]) for r in picked]
