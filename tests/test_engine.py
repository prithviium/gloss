import random
from collections import Counter

import pytest

from analysis.analyser import analyse
from contracts import FIELDS, Document
from query.bm25 import idf, tf_weight
from query.cli import main
from query.engine import Engine
from query.memory_index import MemoryIndex

WORDS = "cat dog fish bird tree river stone cloud".split()


def corpus(n=200, seed=1):
    rng = random.Random(seed)
    words = lambda low, high: " ".join(rng.choices(WORDS, k=rng.randint(low, high)))
    return [Document(i, str(i), words(0, 3), words(1, 30), "") for i in range(n)]


def brute_force(docs, query, title_weight=0.0, required=False):
    analysed = {f: [[t.term for t in analyse(getattr(d, f)) if not t.stop] for d in docs]
                for f in FIELDS}
    wanted = Counter(t.term for t in analyse(query) if not t.stop)
    weights = {"body": 1.0, "title": title_weight}
    scores = {}
    for i in range(len(docs)):
        score, found = 0.0, set()
        for field, weight in weights.items():
            if not weight:
                continue
            lists = analysed[field]
            avg = sum(map(len, lists)) / len(docs)
            for term, qtf in wanted.items():
                tf = lists[i].count(term)
                if tf:
                    df = sum(term in words for words in lists)
                    found.add(term)
                    score += weight * qtf * idf(len(docs), df) * tf_weight(
                        tf, len(lists[i]), avg, 0.9, 0.4)
        if found and (not required or len(found) == len(wanted)):
            scores[i] = score
    return sorted(scores.items(), key=lambda hit: (-hit[1], hit[0]))


@pytest.mark.parametrize("query", ["cat", "cat dog", "fish fish river", "stone cloud tree zebra"])
@pytest.mark.parametrize("title_weight", [0.0, 2.0])
def test_matches_brute_force(query, title_weight):
    docs = corpus()
    engine = Engine(MemoryIndex(docs), title_weight=title_weight)
    for mode in ("or", "and"):
        expected = brute_force(docs, query, title_weight, required=mode == "and")
        response = engine.search(query, k=7, mode=mode, page=2)
        assert response["total"] == len(expected)
        assert [r["doc_id"] for r in response["results"]] == [d for d, _ in expected[7:14]]
        assert [r["score"] for r in response["results"]] == pytest.approx(
            [s for _, s in expected[7:14]])


def engine(*bodies):
    return Engine(MemoryIndex(Document(i, str(i), "", b, "") for i, b in enumerate(bodies)))


def test_ties_go_to_the_lower_doc_id():
    assert [d for d, _ in engine(*["cat"] * 5).rank("cat", k=3)] == [0, 1, 2]


def test_uppercase_and_switches_mode_but_lowercase_does_not():
    e = engine("cat dog", "cat", "dog")
    both = e.search("cat AND dog")
    assert both["mode"] == "and" and both["total"] == 1
    assert [t["word"] for t in both["terms"]] == ["cat", "dog"]
    either = e.search("cat and dog")
    assert either["mode"] == "or" and either["total"] == 3
    assert e.search('"cat AND dog"')["mode"] == "or"


@pytest.mark.parametrize("query", ["", "   ", "AND", '"', '""', 'say "cat', "🦀 ☃ ﷺ \x00",
                                   "the of and", "zebra", "cat AND zebra"])
def test_odd_queries_return_cleanly(query):
    response = engine("cat dog", "").search(query)
    assert response["total"] == len(response["results"])


def test_stop_words_are_reported_as_ignored():
    response = engine("cat").search("The cat")
    assert response["terms"] == [{"word": "the", "term": "the", "ignored": True, "df": 0},
                                 {"word": "cat", "term": "cat", "ignored": False, "df": 1}]


def test_empty_index():
    assert engine().search("cat")["results"] == []


@pytest.mark.parametrize("kwargs", [{"query": "cat " * 51}, {"query": "x" * 513},
                                    {"query": "cat", "k": 101}, {"query": "cat", "page": 0},
                                    {"query": "cat", "mode": "xor"}])
def test_bad_requests_raise(kwargs):
    with pytest.raises(ValueError):
        engine("cat").search(**kwargs)


def test_cli(capsys, tmp_path):
    main(["black hole"])
    assert "Black hole" in capsys.readouterr().out
    path = tmp_path / "c.jsonl"
    path.write_text('{"_id": "a", "title": "Rivers", "text": "long water"}\n', encoding="utf-8")
    main(["river", "--docs", str(path)])
    assert "Rivers" in capsys.readouterr().out
