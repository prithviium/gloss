"""Score a TREC run file. Run: python -m eval.score RUN_FILE"""

import sys
from pathlib import Path

import ir_measures
from ir_measures import R, nDCG

from ingest.beir import load_qrels
from ingest.download_beir import ROOT

Run = dict[str, dict[str, float]]  # query id -> ext_id -> score


def score(qrels: dict[str, dict[str, int]], run: Run) -> dict[str, float]:
    """trec_eval's numbers, averaged over every query in qrels."""
    results = ir_measures.calc_aggregate([nDCG @ 10, R @ 100], qrels, run)
    return {str(measure): value for measure, value in results.items()}


def write_run(path: Path, run: Run, tag: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8") as out:
        for query_id, hits in run.items():
            ranked = sorted(hits.items(), key=lambda hit: -hit[1])
            for rank, (ext_id, value) in enumerate(ranked, 1):
                out.write(f"{query_id} Q0 {ext_id} {rank} {value:.6f} {tag}\n")


def read_run(path: Path) -> Run:
    run: Run = {}
    for line in path.read_text(encoding="utf-8").splitlines():
        query_id, _, ext_id, _, value, _ = line.split()
        run.setdefault(query_id, {})[ext_id] = float(value)
    return run


def report(run: Run, dataset: str = "scifact") -> dict[str, float]:
    results = score(load_qrels(ROOT / dataset), run)
    for name, value in results.items():
        print(f"{name}\t{value:.4f}")
    return results


if __name__ == "__main__":
    report(read_run(Path(sys.argv[1])))
