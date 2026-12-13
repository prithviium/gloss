import json

from fastapi.testclient import TestClient

from analysis.analyser import analyse
from api.limits import RateLimiter
from api.main import create_app
from eval import latency
from query.engine import MAX_CHARS


def test_summarise():
    assert latency.summarise(range(101)) == {"median_ms": 50, "p95_ms": 95}


def test_fixed_query_set():
    queries = latency.load_queries(latency.QUERIES)
    assert len(queries) == len(set(queries)) == 100
    for query in queries:
        assert len(query) <= MAX_CHARS and len(query.split()) <= 50
        assert any(not token.stop for token in analyse(query)), query
    assert sum(query.startswith('"') for query in queries) == 20
    assert sum(" AND " in query for query in queries) == 20


def test_runs_the_whole_set_against_the_api(tmp_path, monkeypatch, capsys):
    client = TestClient(create_app(limiter=RateLimiter(limit=10_000)))

    def get(url):
        response = client.get(url)
        response.raise_for_status()
        return response.json()

    monkeypatch.setattr(latency, "_get", get)
    out = tmp_path / "latency.json"

    latency.main(["--out", str(out)])

    result = json.loads(out.read_text())
    assert result["queries"] == 100
    assert result["query_file"] == "queries-wiki-v1.txt"
    assert result["client"]["p95_ms"] >= result["client"]["median_ms"] > 0
    assert result["server"]["median_ms"] >= 0


def test_compare_keeps_order_and_times_every_query_after_a_warm_up():
    seen = []

    def engine(name):
        return lambda query: [seen.append((name, query))]

    rows = latency.compare([("ours", engine("ours")), ("theirs", engine("theirs"))], ["a", "b"])

    assert [row["engine"] for row in rows] == ["ours", "theirs"]
    assert all(set(row) == {"engine", "median_ms", "p95_ms"} for row in rows)
    assert seen == [("ours", q) for q in "abab"] + [("theirs", q) for q in "abab"]
