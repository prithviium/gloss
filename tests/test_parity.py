"""The on-disk index must answer exactly as MemoryIndex does."""

import random
from importlib.util import find_spec

import pytest

from analysis.analyser import analyse
from contracts import FIELDS, Document
from query.engine import Engine
from query.memory_index import MemoryIndex

if find_spec("index.builder") is None:
    pytest.skip("index.builder is not written yet", allow_module_level=True)

from index import build, open_index  # noqa: E402

WORDS = ("cat dog fish bird tree river stone cloud the of and Cat's running runs "
         "café naïve 東京 İstanbul ΟΔΟΣ x86 state-of-the-art").split()


def corpus(n=600, seed=1):
    rng = random.Random(seed)
    rare = [f"rare{i}" for i in range(400)]

    def text(low, high):
        return " ".join(rng.choices(WORDS, k=rng.randint(low, high)) + rng.sample(rare, 2))

    docs = [Document(i, f"e{i}", text(0, 3), text(1, 60), f"u{i}") for i in range(n)]
    # Empty fields, and a body larger than one docstore block.
    docs.append(Document(n, "empty", "", "", ""))
    docs.append(Document(n + 1, "long", "the of", "cat dog river " * 6000, ""))
    return docs


DOCS = corpus()


@pytest.fixture(scope="module")
def readers(tmp_path_factory):
    out = tmp_path_factory.mktemp("parity") / "index"
    build(iter(DOCS), out)
    disk = open_index(out, verify=True)
    yield MemoryIndex(DOCS), disk
    disk.close()


def test_statistics_and_documents(readers):
    memory, disk = readers
    assert disk.num_docs == memory.num_docs
    for field in FIELDS:
        assert disk.avg_len(field) == memory.avg_len(field)
        for i in range(memory.num_docs):
            assert disk.doc_len(i, field) == memory.doc_len(i, field)
    for i in range(memory.num_docs):
        assert disk.doc(i) == memory.doc(i)


@pytest.mark.parametrize("field", FIELDS)
def test_df_and_postings_of_every_term(readers, field):
    memory, disk = readers
    terms = {t.term for d in DOCS for f in FIELDS for t in analyse(getattr(d, f)) if not t.stop}
    for term in terms | {"absent", ""}:
        assert disk.df(term, field) == memory.df(term, field), term
        assert [(d, tf, list(p)) for d, tf, p in disk.postings(term, field)] == list(
            memory.postings(term, field)), term


QUERIES = ["cat", "cat dog river", "running cats", "café 東京 İstanbul", "rare7 rare8 cat",
           "cat AND dog", "cat AND rare3", "cat AND absent", '"cat dog"', '"the cat" river',
           '"state of the art"', '"of the"', '"cat dog" AND "river stone"', "the of", "absent"]


@pytest.mark.parametrize("title_weight", [0.0, 2.0])
@pytest.mark.parametrize("query", QUERIES)
def test_identical_search_results(readers, query, title_weight):
    memory, disk = (Engine(r, title_weight=title_weight,
                           snippet=lambda body, terms, *_: body[:80]) for r in readers)
    for mode in ("or", "and"):
        for page in (1, 3):
            expected, got = (e.search(query, k=7, mode=mode, page=page) for e in (memory, disk))
            del expected["timings_ms"], got["timings_ms"]
            assert got == expected
    assert disk.rank(query) == memory.rank(query)
