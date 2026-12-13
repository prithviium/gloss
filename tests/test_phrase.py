import random

import pytest

from analysis.analyser import words
from contracts import Document
from query.engine import Engine, _exact, _normalised
from query.memory_index import MemoryIndex


def engine(*bodies, **kwargs):
    docs = (Document(i, str(i), "", body, "") for i, body in enumerate(bodies))
    return Engine(MemoryIndex(docs), **kwargs)


def ids(response):
    return sorted(r["doc_id"] for r in response["results"])


def test_phrase_needs_adjacent_words_in_order():
    e = engine("a black hole", "hole black", "black deep hole", "black", "Black holes")
    response = e.search('"black hole"')
    assert ids(response) == [0]  # "Black holes" is not the phrase
    assert response["phrases"] == [{"text": "black hole", "checked_docs": 4}]
    assert response["total"] == 1


def test_stop_words_count():
    e = engine("bank of england", "bank england", "bank of the england", "bank in england")
    assert ids(e.search('"bank of england"')) == [0]


def test_punctuation_case_and_nfkc_are_ignored_but_word_forms_are_not():
    e = engine("The Black-Hole.", "ｂｌａｃｋ ﬁeld hole", "black holes", "blacks hole")
    assert ids(e.search('"black, hole"')) == [0]
    assert ids(e.search('"black field hole"')) == [1]
    e = engine("the cat's toy", "the cat toy", "the cat’s toy")
    assert ids(e.search('"cat\'s toy"')) == [0, 2]
    assert ids(e.search('"cat toy"')) == [1]


def test_every_phrase_must_match_and_loose_words_only_rank():
    e = engine("red fox lazy dog", "red fox", "lazy dog", "red fox cat")
    assert ids(e.search('"red fox" "lazy dog"')) == [0]
    assert ids(e.search('"red fox" cat')) == [0, 1, 3]
    assert e.search('"red fox" cat')["results"][0]["doc_id"] == 3
    assert ids(e.search('"red fox" AND cat')) == [3]


def test_phrase_made_only_of_stop_words_matches():
    e = engine("To be, or not to be: that is it.", "be to or not be to", "cat", "to be a cat")
    response = e.search('"to be or not to be"')
    assert ids(response) == [0] and response["total"] == 1
    assert e.search('"to be or not to be"', mode="and")["total"] == 1
    assert ids(e.search('"to be"')) == [0, 3]
    assert [r["doc_id"] for r in e.search('"to be" cat')["results"]] == [3, 0]
    assert ids(e.search('"to be" AND cat')) == [3]
    assert e.search('"!!" cat')["total"] == 2
    assert e.search('"!!"')["total"] == 0


def test_phrase_in_title_counts_only_when_title_is_searched():
    index = MemoryIndex([Document(0, "0", "black hole", "a hole, black", "")])
    assert Engine(index).search('"black hole"')["total"] == 0
    assert Engine(index, title_weight=2.0).search('"black hole"')["total"] == 1


@pytest.mark.parametrize("phrase", ["cat dog", "dog dog", "cat of fish", "cat the fish",
                                    "fish cats", "of the"])
def test_matches_brute_force(phrase):
    rng = random.Random(3)
    vocabulary = "cat cats dog fish of the".split()
    bodies = [" ".join(rng.choices(vocabulary, k=rng.randint(0, 15))) for _ in range(300)]
    expected = [i for i, body in enumerate(bodies) if f" {phrase} " in f" {body} "]
    assert expected
    response = engine(*bodies).search(f'"{phrase}"', k=100)
    assert response["total"] == len(expected)
    assert set(ids(response)) <= set(expected)


def test_phrase_check_agrees_with_splitting_the_whole_text():
    rng = random.Random(5)
    pieces = ["a", "s", "cat", "cat's", "'s", "’S", "'", " ", " ", "\n", "-", "_", ".", "ﬁ",
              "İ", "Σ"]
    made = lambda n: "".join(rng.choices(pieces, k=rng.randint(1, n)))
    spaced = lambda text: f" {' '.join(words(_normalised(text)))} "
    matched = 0
    for _ in range(20000):
        phrase, text = made(5), made(14)
        if words(_normalised(phrase)):
            expected = spaced(phrase) in spaced(text)
            assert _exact(phrase)(_normalised(text)) == expected, (phrase, text)
            matched += expected
    assert matched > 500


def test_case_folding_does_not_depend_on_position():
    e = engine("İSTANBUL ΟΔΟΣ.", "istanbul οδοσ")
    assert ids(e.search('"İstanbul οδός"')) == []  # accents still count
    assert ids(e.search('"istanbul οδοσ"')) == [1]


def test_snippet_gets_the_quoted_strings_only_when_there_are_some():
    calls = []
    e = engine("a Black Hole", snippet=lambda body, terms, *rest: calls.append(rest) or "")
    e.search("black hole")
    e.search('"Black Hole" "a black"')
    assert calls == [(), (["Black Hole", "a black"],)]
