import json
import math

import pytest

pytest.importorskip("ir_measures")

from eval.score import read_run, score, write_run
from eval.summarise import RUNS, summarise
from ingest.beir import load_documents, load_qrels, load_queries


def test_score_matches_hand_computation(tmp_path):
    qrels = {"q1": {"a": 1, "b": 1}, "q2": {"c": 1}}  # q2 gets no results
    run = {"q1": {"x": 3.0, "a": 2.0}}
    write_run(tmp_path / "run.trec", run, "t")
    assert read_run(tmp_path / "run.trec") == run
    q1 = (1 / math.log2(3)) / (1 + 1 / math.log2(3))
    assert score(qrels, run) == pytest.approx({"nDCG@10": q1 / 2, "R@100": 0.25})


def test_beir_loader(tmp_path):
    (tmp_path / "qrels").mkdir()
    (tmp_path / "corpus.jsonl").write_text(
        '{"_id":"9","title":"T","text":"x"}\n{"_id":"3","title":"U","text":"y"}\n'
    )
    (tmp_path / "queries.jsonl").write_text(
        '{"_id":"1","text":"kept"}\n{"_id":"2","text":"other split"}\n'
    )
    (tmp_path / "qrels" / "test.tsv").write_text("query-id\tcorpus-id\tscore\n1\t9\t1\n")
    docs = load_documents(tmp_path)
    assert [(d.doc_id, d.ext_id, d.body) for d in docs] == [(0, "9", "T x"), (1, "3", "U y")]
    assert load_qrels(tmp_path) == {"1": {"9": 1}}
    assert load_queries(tmp_path) == {"1": "kept"}


def test_summary_includes_latency_only_when_measured(tmp_path):
    for _, run_file, _ in RUNS:
        write_run(tmp_path / run_file, {"q": {"a": 1.0}}, "t")
    latency = tmp_path / "latency.json"
    qrels = {"q": {"a": 1}}
    assert "latency" not in summarise(qrels, tmp_path, latency)
    latency.write_text(
        '{"health": {"doc_count": 1200}, "client": {"median_ms": 9, "p95_ms": 9},'
        ' "server": {"median_ms": 2, "p95_ms": 3}}'
    )
    summary = summarise(qrels, tmp_path, latency)
    assert [q["ndcg10"] for q in summary["quality"]] == [1.0, 1.0]
    assert summary["latency"] == [
        {"engine": "This engine (server time, 1,200 documents)", "median_ms": 2, "p95_ms": 3}
    ]
    compared = [{"engine": "This engine", "median_ms": 1, "p95_ms": 2},
                {"engine": "Lucene", "median_ms": 3, "p95_ms": 4}]
    (tmp_path / "latency_compare.json").write_text(json.dumps(compared))
    assert summarise(qrels, tmp_path, latency)["latency"] == compared
