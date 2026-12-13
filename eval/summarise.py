"""Write eval/results/summary.json (format: top of web/eval.js) from measured results.

Run after eval.run_beir and eval.run_baseline: python -m eval.summarise
"""

import json
from pathlib import Path

from eval.score import read_run, score
from ingest.beir import load_qrels
from ingest.download_beir import ROOT

RESULTS = Path(__file__).resolve().parent / "results"
# (label, run file, settings), this engine first: the page relies on the order
RUNS = [
    ("This engine", "gloss-scifact.trec", "k1 0.9, b 0.4"),
    ("Lucene (Pyserini 2.5.0)", "baseline-scifact.trec", "k1 0.9, b 0.4"),
]


def summarise(qrels: dict, runs_dir: Path, latency_file: Path) -> dict:
    quality = []
    for engine, run_file, settings in RUNS:
        measured = score(qrels, read_run(runs_dir / run_file))
        quality.append({"engine": engine, "ndcg10": round(measured["nDCG@10"], 4),
                        "recall100": round(measured["R@100"], 4), "settings": settings})
    summary = {"quality": quality}
    compare = latency_file.with_name("latency_compare.json")  # already in the page's format
    if compare.exists():
        summary["latency"] = json.loads(compare.read_text(encoding="utf-8"))
    elif latency_file.exists():
        latency = json.loads(latency_file.read_text(encoding="utf-8"))
        # "server" is the engine's own time; "client" also counts HTTP
        source = "server" if "server" in latency else "client"
        documents = latency["health"]["doc_count"]
        summary["latency"] = [{
            "engine": f"This engine ({source} time, {documents:,} documents)",
            "median_ms": latency[source]["median_ms"],
            "p95_ms": latency[source]["p95_ms"],
        }]
    index_file = latency_file.with_name("index.json")  # from eval.measure_index
    if index_file.exists():
        summary["index"] = json.loads(index_file.read_text(encoding="utf-8"))
        if latency_file.exists():
            served = json.loads(latency_file.read_text(encoding="utf-8"))["server"]
            summary["index"]["Search time on this corpus"] = (
                f"median {served['median_ms']:.0f} ms, 95th percentile {served['p95_ms']:.0f} ms")
    return summary


if __name__ == "__main__":
    summary = summarise(load_qrels(ROOT / "scifact"), ROOT.parent / "runs",
                        RESULTS / "latency.json")
    RESULTS.mkdir(exist_ok=True)
    out = RESULTS / "summary.json"
    out.write_text(json.dumps(summary, indent=2) + "\n", encoding="utf-8")
    print(out.read_text(encoding="utf-8"))
