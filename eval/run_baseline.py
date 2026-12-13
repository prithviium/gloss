"""BM25 baseline with Pyserini (needs Java 21). Run: python -m eval.run_baseline"""

from pyserini.search.lucene import LuceneSearcher

from eval.score import report, write_run
from ingest.beir import load_queries
from ingest.download_beir import ROOT, download

INDEX = "beir-v1.0.0-scifact.flat"  # title and text in one field
K1, B = 0.9, 0.4  # Anserini's defaults

if __name__ == "__main__":
    queries = load_queries(download())
    searcher = LuceneSearcher.from_prebuilt_index(INDEX)
    searcher.set_bm25(K1, B)
    run = {
        query_id: {hit.docid: hit.score for hit in searcher.search(text, k=100)}
        for query_id, text in queries.items()
    }
    write_run(ROOT.parent / "runs" / "baseline-scifact.trec", run, "pyserini-bm25")
    report(run)
