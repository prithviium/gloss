import logging
import time
from importlib.util import find_spec

import pytest
from fastapi.testclient import TestClient

from api.limits import RateLimiter
import index
from api.main import create_app, highlight, sample_engine
from api.sample import DOCUMENTS


@pytest.fixture
def client():
    return TestClient(create_app(limiter=RateLimiter(limit=1000)))


def test_search_shape(client):
    body = client.get("/api/search", params={"q": "the black hole"}).json()
    assert body.keys() == {"mode", "page", "total", "terms", "phrases", "timings_ms", "results"}
    assert body["mode"] == "or" and body["total"] == 2
    assert body["terms"][0] == {"word": "the", "term": "the", "df": 0, "ignored": True}
    snippet = body["results"][0]["snippet"]
    assert "<mark>" in snippet if find_spec("query.snippets") else snippet == ""


def test_uppercase_and_switches_mode(client):
    assert client.get("/api/search", params={"q": "monsoon AND agriculture"}).json()["mode"] == "and"
    assert client.get("/api/search", params={"q": '"rock AND roll"'}).json()["mode"] == "or"


@pytest.mark.parametrize("q", [
    "", "   ", "a" * 513, "word " * 51, "\x00", "🌧️ مرحبا", '"unmatched', "AND", '""',
    "<script>alert(1)</script>", "the of and",
])
def test_odd_queries_never_500(client, q):
    assert client.get("/api/search", params={"q": q}).status_code in (200, 400)


def test_limits_on_words_and_characters(client):
    for q in ("word " * 51, "a" * 513):
        response = client.get("/api/search", params={"q": q})
        assert response.status_code == 400 and response.json()["error"] == "too_long"
    assert client.get("/api/search", params={"q": "word " * 50}).status_code == 200


@pytest.mark.parametrize("params", [{"k": 0}, {"k": 101}, {"k": "x"}, {"page": 0},
                                    {"page": 11}, {"mode": "xor"}])
def test_bad_parameters(client, params):
    assert client.get("/api/search", params={"q": "hole", **params}).status_code == 400


def test_doc(client):
    body = client.get("/api/doc/0", params={"q": "hole"}).json()
    assert body["title"] == "Black hole thermodynamics"
    assert "<mark>hole</mark>" in body["body_html"]
    for bad, status in (("-1", 404), ("99", 404), (str(10**30), 404), ("abc", 400)):
        assert client.get(f"/api/doc/{bad}").status_code == status


def test_highlight_escapes_html_and_matches_stems():
    assert highlight("<b> & amp holes", "amp hole") == (
        "&lt;b&gt; &amp; <mark>amp</mark> <mark>holes</mark>")


def test_phrase(client):
    body = client.get("/api/search", params={"q": '"treaty of versailles"'}).json()
    assert body["total"] == 1 and body["phrases"][0]["checked_docs"] == 1


def test_health_and_stats(client):
    assert client.get("/api/health").json() == {"status": "ok", "index_version": "sample", "doc_count": 4}
    assert client.get("/api/stats").json()["median_ms"] is None
    client.get("/api/search", params={"q": "hole"})
    stats = client.get("/api/stats").json()
    assert stats["searches"] == 1 and stats["p95_ms"] == stats["median_ms"]


def test_rate_limit():
    now = [0.0]
    client = TestClient(create_app(limiter=RateLimiter(limit=2, clock=lambda: now[0])))
    codes = [client.get("/api/search", params={"q": "hole"}).status_code for _ in range(3)]
    assert codes == [200, 200, 429]
    assert client.get("/api/health").status_code == 200
    now[0] = 61.0
    assert client.get("/api/search", params={"q": "hole"}).status_code == 200


def test_log_has_no_query_text(client, caplog):
    with caplog.at_level(logging.INFO, logger="uvicorn.error"):
        client.get("/api/search", params={"q": "secretword"})
        client.get("/search", params={"q": "secretword"})
    ours = [r.getMessage() for r in caplog.records if r.name == "uvicorn.error"]
    assert len(ours) == 2 and not any("secretword" in line for line in ours)


@pytest.mark.parametrize("path", ["/", "/search?q=x", "/doc/1", "/how-it-was-measured",
                                  "/static/app.js", "/static/eval.js", "/static/style.css"])
def test_pages(client, path):
    response = client.get(path)
    assert response.status_code == 200
    assert "default-src 'self'" in response.headers["content-security-policy"]


def test_slow_requests_time_out():
    engine = sample_engine()
    search, doc = engine.search, engine.reader.doc

    def slow(work):
        def run(*args, **kwargs):
            time.sleep(0.2)
            return work(*args, **kwargs)
        return run

    engine.search, engine.reader.doc = slow(search), slow(doc)
    client = TestClient(create_app(engine, timeout=0.05))
    for path in ("/api/search?q=hole", "/api/doc/0"):
        response = client.get(path)
        assert response.status_code == 503 and response.json()["error"] == "timeout"
    assert client.get("/api/stats").json()["searches"] == 1


def test_serves_an_on_disk_index(tmp_path, monkeypatch):
    index.build(DOCUMENTS, tmp_path / "idx")
    monkeypatch.setenv("GLOSS_INDEX", str(tmp_path / "idx"))
    client = TestClient(create_app())
    health = client.get("/api/health").json()
    assert health["doc_count"] == 4 and health["index_version"] != "sample"
    assert client.get("/api/search?q=monsoon").json()["results"][0]["title"] == "Monsoon"
    assert client.get("/api/stats").json()["index_bytes"] > 0


def test_section_headings_are_shown_as_headings():
    assert highlight("Intro.\n\n\u2063Early <life>\nBorn.", "born") == (
        "Intro.\n\n<h2>Early &lt;life&gt;</h2><mark>Born</mark>.")
