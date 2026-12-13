"""Median and p95 query latency against a running server.

python -m eval.latency [--url http://127.0.0.1:8000] [--queries FILE] [--index DIR]

Start the server with GLOSS_RATE_LIMIT=100000, or it answers 429 after 30 requests.

python -m eval.latency --compare [--data data/beir/scifact]

Times our engine against Pyserini, both in-process (needs what eval.run_baseline needs).
"""

import argparse
import hashlib
import json
import platform
import statistics
import time
from pathlib import Path
from typing import Callable, Sequence
from urllib.parse import urlencode
from urllib.request import urlopen


QUERIES = Path(__file__).with_name("queries-wiki-v1.txt")


def load_queries(path: Path) -> list[str]:
    lines = (line.strip() for line in path.read_text(encoding="utf-8").splitlines())
    return [line for line in lines if line and not line.startswith("#")]


def summarise(times_ms: Sequence[float]) -> dict:
    return {
        "median_ms": statistics.median(times_ms),
        "p95_ms": statistics.quantiles(times_ms, n=100, method="inclusive")[94],
    }


def measure(search: Callable[[str], dict], queries: Sequence[str], warmup: int = 1) -> dict:
    """Run every query `warmup` times untimed, then once timed.

    `search` returns the response; timings_ms.total, if present, is the engine's own time.
    """
    for _ in range(warmup):
        for query in queries:
            search(query)
    client, server = [], []
    for query in queries:
        start = time.perf_counter()
        response = search(query)
        client.append((time.perf_counter() - start) * 1000)
        if "timings_ms" in response:
            server.append(response["timings_ms"]["total"])
    result = {"queries": len(queries), "client": summarise(client)}
    if server:
        result["server"] = summarise(server)
    return result


def compare(engines: Sequence[tuple[str, Callable]], queries: Sequence[str]) -> list[dict]:
    """One row per (label, search), every engine timed by the same clock and passes."""
    return [{"engine": label, **measure(search, queries)["client"]} for label, search in engines]


def compare_scifact(folder: Path, k: int = 10) -> list[dict]:
    """Query text in, top-k document ids out: analysis and ranking, no snippets or HTTP."""
    from pyserini.search.lucene import LuceneSearcher

    from eval.run_baseline import B, INDEX, K1
    from ingest.beir import load_documents, load_queries
    from query.engine import Engine
    from query.memory_index import MemoryIndex

    engine = Engine(MemoryIndex(load_documents(folder)), k1=K1, b=B)
    lucene = LuceneSearcher.from_prebuilt_index(INDEX)
    lucene.set_bm25(K1, B)

    def ours(text: str) -> list[str]:
        return [engine.reader.doc(doc_id).ext_id for doc_id, _ in engine.rank(text, k=k)]

    def theirs(text: str) -> list[str]:
        return [hit.docid for hit in lucene.search(text, k=k)]

    queries = list(load_queries(folder).values())
    corpus = f"SciFact, {engine.reader.num_docs:,} documents, {len(queries)} queries, top {k}"
    rows = compare([("This engine (Python, in memory)", ours),
                    ("Lucene (Pyserini)", theirs)], queries)
    return [{**row, "corpus": corpus} for row in rows]


def _write(path: Path, result) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(result, indent=2))


def _get(url: str) -> dict:
    with urlopen(url, timeout=10) as response:
        return json.load(response)


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--queries", type=Path, default=QUERIES, help="one query per line")
    parser.add_argument("--url", default="http://127.0.0.1:8000")
    parser.add_argument("--index", help="index directory; also time opening it")
    parser.add_argument("--compare", action="store_true", help="time against Pyserini instead")
    parser.add_argument("--data", type=Path, default=Path("data/beir/scifact"))
    parser.add_argument("--out", type=Path, help="default: eval/results/latency[_compare].json")
    args = parser.parse_args(argv)
    name = "latency_compare.json" if args.compare else "latency.json"
    out = args.out or Path("eval/results") / name

    if args.compare:
        _write(out, compare_scifact(args.data))
        return

    queries = load_queries(args.queries)
    if len(queries) < 2:
        parser.error("need at least 2 queries")

    result = {
        "machine": platform.platform(),
        "processor": platform.machine(),
        "python": platform.python_version(),
        "date": time.strftime("%Y-%m-%d"),
        "query_file": args.queries.name,
        "query_file_sha256": hashlib.sha256(args.queries.read_bytes()).hexdigest(),
    }
    if args.index:
        from index import open_index

        # Not truly cold: the OS may still hold the files in its page cache.
        start = time.perf_counter()
        open_index(args.index)
        result["open_index_ms"] = (time.perf_counter() - start) * 1000

    base = args.url.rstrip("/")
    result["health"] = _get(base + "/api/health")
    result |= measure(lambda q: _get(f"{base}/api/search?{urlencode({'q': q})}"), queries)

    _write(out, result)


if __name__ == "__main__":
    main()
