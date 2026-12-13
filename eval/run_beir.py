"""Run our engine on SciFact. Run: python -m eval.run_beir [--min-ndcg X]"""

import argparse
import sys

from eval.score import report, write_run
from ingest.beir import load_documents, load_queries
from ingest.download_beir import ROOT, download
from query.engine import Engine
from query.memory_index import MemoryIndex

if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--min-ndcg", type=float, default=0.0)
    args = parser.parse_args()

    folder = download()
    engine = Engine(MemoryIndex(load_documents(folder)))
    run = {
        query_id: {
            engine.reader.doc(doc_id).ext_id: value
            for doc_id, value in engine.rank(text, k=100)
        }
        for query_id, text in load_queries(folder).items()
    }
    write_run(ROOT.parent / "runs" / "gloss-scifact.trec", run, "gloss")
    ndcg = report(run)["nDCG@10"]
    if ndcg < args.min_ndcg:
        sys.exit(f"nDCG@10 {ndcg:.4f} is below the floor {args.min_ndcg}")
