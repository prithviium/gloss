import math

import pytest

from contracts import Document
from query.engine import Engine
from query.memory_index import MemoryIndex

BODIES = ["cat cat dog", "cat the fish bird", "dog", "bird bird bird bird", "fish"]


def index():
    return MemoryIndex(Document(i, str(i), "", body, "") for i, body in enumerate(BODIES))


def test_lengths_count_indexed_words_only():
    idx = index()
    assert [idx.doc_len(i, "body") for i in range(5)] == [3, 3, 1, 4, 1]  # "the" not counted
    assert idx.avg_len("body") == pytest.approx(12 / 5)


def test_scores_match_hand_calculation():
    # "cat": df 2 of 5, so idf = ln(1 + 3.5/2.5). avg_len 2.4, k1 0.9, b 0.4.
    idf = math.log(2.4)
    norm = 0.9 * (0.6 + 0.4 * 3 / 2.4)  # both matching docs have length 3
    expected = [(0, idf * 2 * 1.9 / (2 + norm)), (1, idf * 1 * 1.9 / (1 + norm))]
    got = Engine(index()).rank("cat")
    assert [d for d, _ in got] == [0, 1]
    assert [s for _, s in got] == pytest.approx([s for _, s in expected])
    assert got[0][1] == pytest.approx(1.1126, abs=1e-4)
