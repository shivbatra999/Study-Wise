"""QR-03 input: turn a benchmark results file into the two-reviewer scoring sheet.

QR-03 (P2 3.2; docs/benchmark/README.md "How QR-03 is scored"): two team members independently mark each answer correct
only if it matches `expected_answer` AND its citation points at the listed page; a third resolves disagreements; pass if
at least 17 of 20.

    python docs/p3/qr03/make_scoring_sheet.py benchmark/results/<date>_<machine>.csv

Writes docs/p3/qr03/qr03-scoring.csv: one row per benchmark question (the 5 off-topic questions are FR-09, not QR-03),
with the expected answer next to the system's answer and its citations, and empty columns for the reviewers.
`expected_page_cited` is copied from the run as a hint: an answer without it cannot pass, but one with it still needs
a reviewer to check the content.
"""

import argparse
import csv
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
OUT = Path(__file__).resolve().parent / "qr03-scoring.csv"
FIELDS = ["id", "question", "expected_answer", "expected_source", "system_answer", "cited", "refused",
          "expected_page_cited", "reviewer_1_correct", "reviewer_1_note", "reviewer_2_correct", "reviewer_2_note",
          "resolver", "final_correct"]


def build(results_csv: Path, benchmark_csv: Path):
    with open(benchmark_csv, newline="", encoding="utf-8") as f:
        key = {r["id"]: r for r in csv.DictReader(f)}
    with open(results_csv, newline="", encoding="utf-8") as f:
        results = [r for r in csv.DictReader(f) if r["kind"] == "benchmark"]
    missing = set(key) - {r["id"] for r in results}
    if missing:
        raise SystemExit(f"Results file lacks benchmark questions: {sorted(missing)}")
    return [{"id": r["id"], "question": key[r["id"]]["question"],
             "expected_answer": key[r["id"]]["expected_answer"],
             "expected_source": f'{key[r["id"]]["source_file"]} p.{key[r["id"]]["page"]}',
             "system_answer": r["answer"], "cited": r["cited"], "refused": r["no_material"],
             "expected_page_cited": r["expected_page_cited"]} for r in results]


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("results", type=Path, help="a benchmark/results/<date>_<machine>.csv file")
    ap.add_argument("--benchmark", type=Path, default=ROOT / "docs" / "benchmark" / "benchmark.csv")
    ap.add_argument("--out", type=Path, default=OUT)
    args = ap.parse_args(argv)
    rows = build(args.results, args.benchmark)
    with open(args.out, "w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=FIELDS)
        writer.writeheader()
        writer.writerows(rows)
    print(f"{len(rows)} questions written to {args.out} (from {args.results.name})")


if __name__ == "__main__":
    main()
