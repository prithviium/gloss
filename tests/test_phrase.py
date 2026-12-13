import random

import pytest

from analysis.analyser import analyse
from contracts import Document
from query.engine import Engine
from query.memory_index import MemoryIndex


def engine(*bodies, **kwargs):
    docs = (Document(i, str(i), "", body, "") for i, body in enumerate(bodies))
    return Engine(MemoryIndex(docs), **kwargs)


def ids(response):
    return sorted(r["doc_id"] for r in response["results"])


def test_phrase_needs_adjacent_words_in_order():
    e = engine("a black hole", "hole black", "black deep hole", "black", "Black holes")
    response = e.search('"black hole"')
    assert ids(response) == [0, 4]
    assert response["phrases"] == [{"text": "black hole", "checked_docs": 4}]
    assert response["total"] == 2


def test_stop_words_keep_their_gap():
    e = engine("bank of england", "bank england", "bank of the england", "bank in england")
    assert ids(e.search('"bank of england"')) == [0, 3]  # which stop word is not checked


def test_every_phrase_must_match_and_loose_words_only_rank():
    e = engine("red fox lazy dog", "red fox", "lazy dog", "red fox cat")
    assert ids(e.search('"red fox" "lazy dog"')) == [0]
    assert ids(e.search('"red fox" cat')) == [0, 1, 3]
    assert e.search('"red fox" cat')["results"][0]["doc_id"] == 3
    assert ids(e.search('"red fox" AND cat')) == [3]


def test_all_stop_word_phrase_adds_no_condition():
    assert ids(engine("cat", "dog").search('"to be" cat')) == [0]


def test_phrase_in_title_counts_only_when_title_is_searched():
    index = MemoryIndex([Document(0, "0", "black hole", "a hole, black", "")])
    assert Engine(index).search('"black hole"')["total"] == 0
    assert Engine(index, title_weight=2.0).search('"black hole"')["total"] == 1


@pytest.mark.parametrize("phrase", ["cat dog", "dog dog", "cat of fish", "fish cat dog"])
def test_matches_brute_force(phrase):
    rng = random.Random(3)
    words = "cat dog fish of the".split()
    bodies = [" ".join(rng.choices(words, k=rng.randint(0, 15))) for _ in range(300)]
    wanted = [(t.term, t.position) for t in analyse(phrase) if not t.stop]
    expected = []
    for i, body in enumerate(bodies):
        at = {t.position: t.term for t in analyse(body) if not t.stop}
        if any(all(at.get(start + p - wanted[0][1]) == term for term, p in wanted) for start in at):
            expected.append(i)
    assert expected
    response = engine(*bodies).search(f'"{phrase}"', k=100)
    assert response["total"] == len(expected)
    assert set(ids(response)) <= set(expected)
