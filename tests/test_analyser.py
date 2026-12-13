import json

from analysis.analyser import analyse, settings
from analysis.stemmer import stem
from contracts import Document
from query.memory_index import MemoryIndex


def test_golden_tokens_and_positions():
    got = [(t.term, t.position, t.stop) for t in analyse("The cat's running_shoes, ＡＢＣ 3.5")]
    assert got == [("the", 0, True), ("cat", 1, False), ("run", 2, False),
                   ("shoe", 3, False), ("abc", 4, False), ("3", 5, False), ("5", 6, False)]


def test_offsets_index_the_normalised_text():
    text = "İstanbul’s ﬁsh"  # NFKC expands the ligature; İ grows when lowercased
    normalised = "İstanbul’s fish"
    assert [normalised[t.start:t.end] for t in analyse(text)] == ["İstanbul", "fish"]


def test_long_tokens_are_dropped_but_keep_their_position():
    assert [(t.term, t.position) for t in analyse("x" * 65 + " dog")] == [("dog", 1)]


def test_porter_reference_cases():
    cases = {"caresses": "caress", "ponies": "poni", "agreed": "agre", "hopping": "hop",
             "filing": "file", "happy": "happi", "relational": "relat", "possibly": "possibl",
             "archaeology": "archaeolog", "generalizations": "gener", "controll": "control",
             "yelled": "yell", "is": "is", "sky": "sky"}
    assert {word: stem(word) for word in cases} == cases


def test_index_and_query_terms_are_identical():
    text = "Stemming the Runner's foxes"
    index = MemoryIndex([Document(0, "0", "", text, "")])
    for token in analyse(text):
        if not token.stop:
            assert [(d, p) for d, _, p in index.postings(token.term, "body")] == [
                (0, [token.position])]


def test_settings_are_stable_json():
    assert json.dumps(settings()) == json.dumps(settings())
