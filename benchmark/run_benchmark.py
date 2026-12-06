"""P3 benchmark: the 20 questions in docs/benchmark/benchmark.csv and its 5 off-topic questions, run through the
real Study-Wise system (QR-01, QR-03 preparation, FR-09).

Owner: Nandhan Alahari. Unlike spike S-01 (spikes/S-01/run_benchmark.py, which called Ollama directly), nothing here
is simulated: the decks are imported by MaterialIngestor, and every question goes through AnswerService.ask, so the
timed span includes the ADR-06 gate, the yes/no relevance call, the answer call and, when needed, the ADR-05 citation
repair call. Only the model runs outside our code, through OllamaGateway (ADR-02).

    cd <repo root>
    python benchmark/run_benchmark.py --deck <path>/SEKER_L13_L14_Use_Case_Analysis.pdf \\
                                      --deck <path>/SEKER_L15_L16_High_Level_Design.pdf

The decks are instructor material and are never committed (SH2, CH-15). Results go to benchmark/results/:
<date>_<machine>.csv (one row per question, with the full answer for the QR-03 reviewers) and
<date>_<machine>_summary.json.

QR-03 itself needs two human reviewers (docs/benchmark/README.md). This script only records what they need and the
mechanical checks: whether the expected page was cited, and whether it was among the pages retrieved.
"""

import argparse
import csv
import json
import platform
import re
import subprocess
import sys
import tempfile
import time
from dataclasses import replace
from datetime import date
from pathlib import Path
from statistics import median
from typing import Dict, List, Optional

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))

from studywise.answer_service import AnswerService  # noqa: E402
from studywise.config import Settings  # noqa: E402
from studywise.ingest import MaterialIngestor  # noqa: E402
from studywise.passage_index import PassageIndex  # noqa: E402
from studywise.runtime_gateway import OllamaGateway  # noqa: E402
from studywise.store import CourseLibrary, LocalStore  # noqa: E402

QR01_LIMIT_S = 20.0          # QR-01: "within 20 seconds of submission"
QR01_NTH_FASTEST = 18        # QR-01: 90% of the 20 benchmark answers
REFERENCE_LAPTOP = "16 GB RAM, no discrete GPU (P2 1.3, 'Reference laptop')"
WARM_UP_QUESTION = "What is a use case?"  # loads the model; timed separately as the cold start, as in S-01

FIELDS = ["id", "kind", "question", "seconds", "model_calls", "no_material", "expected", "cited",
          "expected_page_cited", "retrieved", "expected_page_retrieved", "best_score", "answer"]


class CountingGateway(OllamaGateway):
    """OllamaGateway that counts generate calls, so each row shows what ADR-06 and ADR-05 cost (2 or 3 calls)."""

    def __init__(self, settings):
        super().__init__(settings)
        self.generate_calls = 0

    def generate(self, prompt: str) -> str:
        self.generate_calls += 1
        return super().generate(prompt)


def parse_off_topic(readme_text: str) -> List[str]:
    """The numbered questions under '## Off-topic questions' in docs/benchmark/README.md."""
    section = readme_text.split("## Off-topic questions", 1)[1].split("\n## ", 1)[0]
    return [m.group(1).strip() for m in re.finditer(r"^\s*\d+\.\s+(.+)$", section, re.M)]


def summarize(rows: List[Dict], machine: Dict, run: Dict) -> Dict:
    """The numbers the P3 report quotes. QR-01's rule: the 18th-fastest of the 20 answers within 20 s."""
    bench = [r for r in rows if r["kind"] == "benchmark"]
    off = [r for r in rows if r["kind"] == "off-topic"]
    times = sorted(r["seconds"] for r in bench)
    nth = times[QR01_NTH_FASTEST - 1] if len(times) >= QR01_NTH_FASTEST else None
    return {
        **run,
        "machine": machine,
        "reference_laptop": REFERENCE_LAPTOP,
        "is_reference_laptop": False,
        "benchmark_questions": len(bench),
        "median_seconds": round(median(times), 2) if times else None,
        "p18_seconds": nth,
        "max_seconds": times[-1] if times else None,
        "under_20s": f"{sum(t <= QR01_LIMIT_S for t in times)}/{len(times)}",
        "qr01_pass_on_this_machine": nth is not None and nth <= QR01_LIMIT_S,
        "answered": f"{sum(not r['no_material'] for r in bench)}/{len(bench)}",
        "expected_page_cited": f"{sum(r['expected_page_cited'] for r in bench)}/{len(bench)}",
        "expected_page_retrieved": f"{sum(r['expected_page_retrieved'] for r in bench)}/{len(bench)}",
        "off_topic_refused": f"{sum(r['no_material'] for r in off)}/{len(off)}",
        "qr03": "not scored here: needs two reviewers against expected_answer (docs/benchmark/README.md)",
    }


def machine_info() -> Dict:
    def sh(*cmd: str) -> str:
        try:
            return subprocess.run(cmd, capture_output=True, text=True, timeout=10).stdout.strip()
        except (OSError, subprocess.SubprocessError):
            return ""

    version = sh("ollama", "--version").splitlines()
    info = {"os": f"{platform.system()} {platform.release()}", "python": platform.python_version(),
            "ollama": version[-1] if version else "unknown"}
    if platform.system() == "Darwin":
        info.update(model=sh("sysctl", "-n", "hw.model"), chip=sh("sysctl", "-n", "machdep.cpu.brand_string"),
                    ram_gb=round(int(sh("sysctl", "-n", "hw.memsize") or 0) / 2**30),
                    os=f"macOS {platform.mac_ver()[0]}")
    return info


def machine_tag(machine: Dict) -> str:
    chip = re.sub(r"[^a-z0-9]+", "-", str(machine.get("chip", platform.machine())).lower()).strip("-")
    return f"{chip}-{machine.get('ram_gb', 'x')}gb"


def ask_one(service: AnswerService, index: PassageIndex, gateway: CountingGateway, course_id: int, qid: str,
            kind: str, question: str, expected: Optional[tuple], top_k: int) -> Dict:
    calls_before = gateway.generate_calls
    start = time.perf_counter()
    answer = service.ask(course_id, question)  # the timed span: submission to the complete answer (QR-01)
    seconds = round(time.perf_counter() - start, 2)
    calls = gateway.generate_calls - calls_before
    # Diagnostics, not timed: which pages retrieval ranked first (S-01's "expected page retrieved").
    found = index.find_relevant(course_id, question, k=top_k)
    cited = [(c.material_name, c.page) for c in answer.citations]
    retrieved = [(s.material_name, s.passage.page) for s in found]
    return {
        "id": qid, "kind": kind, "question": question, "seconds": seconds, "model_calls": calls,
        "no_material": answer.no_material,
        "expected": f"{expected[0]} p.{expected[1]}" if expected else "refusal",
        "cited": "; ".join(f"{f} p.{p}" for f, p in cited),
        "expected_page_cited": bool(expected) and expected in cited,
        "retrieved": "; ".join(f"{f} p.{p}" for f, p in retrieved),
        "expected_page_retrieved": bool(expected) and expected in retrieved,
        "best_score": round(found[0].score, 3) if found else None,
        "answer": answer.text,
    }


def main(argv: Optional[List[str]] = None) -> Dict:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--deck", action="append", required=True, type=Path, help="a lecture deck (give it twice)")
    ap.add_argument("--benchmark", type=Path, default=ROOT / "docs" / "benchmark" / "benchmark.csv")
    ap.add_argument("--readme", type=Path, default=ROOT / "docs" / "benchmark" / "README.md")
    ap.add_argument("--out", type=Path, default=ROOT / "benchmark" / "results")
    args = ap.parse_args(argv)

    machine = machine_info()
    tag = f"{date.today().isoformat()}_{machine_tag(machine)}"
    args.out.mkdir(parents=True, exist_ok=True)

    with tempfile.TemporaryDirectory() as data_dir:  # a fresh, throwaway store: nothing touches ~/.studywise
        settings = replace(Settings(), data_dir=Path(data_dir))
        store = LocalStore(settings.db_path)
        library, gateway = CourseLibrary(store), CountingGateway(settings)
        status = gateway.status()
        if not status.available:
            sys.exit(f"Ollama is not ready: {status.message}")
        index = PassageIndex(store, gateway)
        service = AnswerService(index, gateway, settings)
        course = library.create_course("CS 3354 benchmark")

        imports = []
        for deck in args.deck:
            start = time.perf_counter()
            result = MaterialIngestor(library, index).ingest(course.id, deck)
            imports.append({"file": deck.name, "pages": result.material.page_count,
                            "seconds": round(time.perf_counter() - start, 2)})
            print(f"Imported {deck.name}: {result.material.page_count} pages in {imports[-1]['seconds']} s")

        start = time.perf_counter()
        service.ask(course.id, WARM_UP_QUESTION)
        cold_s = round(time.perf_counter() - start, 2)
        print(f"Cold start (first question, loads the model): {cold_s} s")

        rows: List[Dict] = []
        csv_path = args.out / f"{tag}.csv"
        with open(csv_path, "w", newline="") as f:
            writer = csv.DictWriter(f, fieldnames=FIELDS)
            writer.writeheader()

            def record(row):
                rows.append(row)
                writer.writerow(row)
                f.flush()  # rows survive a crash, as in S-01
                mark = "refused" if row["no_material"] else f"cited {row['cited'] or '-'}"
                print(f"{row['id']:>4} {row['seconds']:6.2f} s  calls={row['model_calls']}  {mark}")

            with open(args.benchmark, newline="") as qf:
                for q in csv.DictReader(qf):
                    record(ask_one(service, index, gateway, course.id, q["id"], "benchmark", q["question"],
                                   (q["source_file"], int(q["page"])), settings.top_k))
            for i, question in enumerate(parse_off_topic(args.readme.read_text()), start=1):
                record(ask_one(service, index, gateway, course.id, f"OT{i}", "off-topic", question, None,
                               settings.top_k))
        store.close()

    run = {"date": date.today().isoformat(), "answer_model": settings.answer_model,
           "embed_model": settings.embed_model, "top_k": settings.top_k, "similarity_gate": settings.similarity_gate,
           "code": subprocess.run(["git", "-C", str(ROOT), "rev-parse", "--short", "HEAD"],
                                  capture_output=True, text=True).stdout.strip(),
           "imports": imports, "cold_start_seconds": cold_s}
    summary = summarize(rows, machine, run)
    (args.out / f"{tag}_summary.json").write_text(json.dumps(summary, indent=2) + "\n")
    print(json.dumps(summary, indent=2))
    return summary


if __name__ == "__main__":
    main()
