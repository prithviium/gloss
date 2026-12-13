"""The writer against FORMAT.md. The decoder here is independent of index/reader.py."""

import hashlib
import json
import random

import pytest
import zstandard

from contracts import FIELDS, Document
from index import build, merger
from index import format as fmt
from index.codecs import read_str, read_uint
from query.bm25 import idf, tf_weight
from query.memory_index import MemoryIndex

WORDS = [f"w{i}" for i in range(150)] + ["the", "of", "café", "naïve", "running", "runs"]


def documents(count=400):
    rng = random.Random(7)
    for i in range(count):
        body = " ".join(rng.choices(WORDS, k=rng.randint(0, 80)))
        if i == 3:
            body = "common " * 300 + "x" * 100  # tf needing two bytes, a dropped token
        yield Document(i, f"id{i}", f"common {rng.choice(WORDS)}", body, f"https://x/{i}")


def files(path):
    """Every file except the timings."""
    return {str(p.relative_to(path)): p.read_bytes()
            for p in sorted(path.rglob("*")) if p.is_file() and p.name != fmt.BUILD_STATS}


def build_stats(path):
    return json.loads((path / fmt.BUILD_STATS).read_text())


def test_two_builds_are_identical(tmp_path):
    build(documents(), tmp_path / "a", corpus={"name": "n"})
    build(documents(), tmp_path / "b", corpus={"name": "n"})
    assert files(tmp_path / "a") == files(tmp_path / "b")
    assert set(files(tmp_path / "a")) == {*fmt.DATA_FILES, fmt.MANIFEST}
    assert sorted(p.name for p in tmp_path.iterdir()) == ["a", "b"]


@pytest.mark.parametrize("budget_mb, fan_in", [(0.05, 64), (0.05, 3), (0, 4)])
def test_small_memory_budget_gives_the_same_bytes(tmp_path, monkeypatch, budget_mb, fan_in):
    build(documents(), tmp_path / "one")
    assert build_stats(tmp_path / "one")["segments"] == 1
    monkeypatch.setattr(merger.reduce_segments, "__defaults__", (fan_in,))
    build(documents(), tmp_path / "many", memory_budget_mb=budget_mb)
    assert build_stats(tmp_path / "many")["segments"] > fan_in or fan_in == 64
    assert build_stats(tmp_path / "many")["segments"] > 1
    assert files(tmp_path / "many") == files(tmp_path / "one")


def read_terms(path):
    data = (path / fmt.TERMS).read_bytes()
    blocks, count = fmt.FOOTER.unpack_from(data, len(data) - fmt.FOOTER.size)
    table = len(data) - fmt.FOOTER.size - blocks * fmt.U64.size
    offsets = [fmt.U64.unpack_from(data, table + i * 8)[0] for i in range(blocks)]
    entries, pos, previous = [], 0, b""
    for number in range(count):
        if number % fmt.DICT_BLOCK == 0:
            assert offsets[number // fmt.DICT_BLOCK] == pos
        shared, pos = read_uint(data, pos)
        assert number % fmt.DICT_BLOCK or shared == 0
        size, pos = read_uint(data, pos)
        term = previous[:shared] + data[pos:pos + size]
        pos += size
        field = data[pos]
        pos += 1
        numbers = []
        for _ in range(5):
            value, pos = read_uint(data, pos)
            numbers.append(value)
        max_score = fmt.MAX_SCORE.unpack_from(data, pos)[0]
        pos += fmt.MAX_SCORE.size
        entries.append((term, field, *numbers, max_score))
        previous = term
    assert pos == table
    return entries


def read_postings(postings, positions, df):
    docs, tfs, previous, pos = [], [], 0, 0
    while len(docs) < df:
        last, size = fmt.BLOCK_HEADER.unpack_from(postings, pos)
        pos += fmt.BLOCK_HEADER.size
        end = pos + size
        in_block = min(fmt.POSTINGS_BLOCK, df - len(docs))
        for _ in range(in_block):
            gap, pos = read_uint(postings, pos)
            previous += gap
            docs.append(previous)
        assert previous == last
        for _ in range(in_block):
            tf, pos = read_uint(postings, pos)
            tfs.append(tf)
        assert pos == end
    assert pos == len(postings)
    found, pos = [], 0
    for _ in range(df):
        count, pos = read_uint(positions, pos)
        place, row = 0, []
        for _ in range(count):
            gap, pos = read_uint(positions, pos)
            place += gap
            row.append(place)
        found.append(row)
    assert pos == len(positions)
    return list(zip(docs, tfs, found))


def test_contents_match_the_in_memory_index(tmp_path):
    out = tmp_path / "index"
    manifest = build(documents(), out, memory_budget_mb=0.05)
    memory = MemoryIndex(documents())
    assert manifest == json.loads((out / fmt.MANIFEST).read_text())

    entries = read_terms(out)
    keys = [(term, field) for term, field, *_ in entries]
    assert keys == sorted(
        (term.encode(), field) for field, name in enumerate(FIELDS)
        for term in memory._postings[name])
    assert manifest["stats"]["num_terms"] == len(entries) > fmt.DICT_BLOCK

    postings = (out / fmt.POSTINGS).read_bytes()
    positions = (out / fmt.POSITIONS).read_bytes()
    for term, field, df, at, size, pos_at, pos_size, max_score in entries:
        name, term = FIELDS[field], term.decode()
        expected = list(memory.postings(term, name))
        assert df == len(expected)
        assert read_postings(postings[at:at + size], positions[pos_at:pos_at + pos_size],
                             df) == expected
        best = max(idf(memory.num_docs, df) * tf_weight(
            tf, memory.doc_len(doc, name), memory.avg_len(name), fmt.K1, fmt.B)
            for doc, tf, _ in expected)
        assert max_score == pytest.approx(best, rel=1e-6)
    assert max(entry[2] for entry in entries) > fmt.POSTINGS_BLOCK

    lengths = (out / fmt.DOCLENS).read_bytes()
    assert [n for (n,) in fmt.U32.iter_unpack(lengths)] == [
        memory.doc_len(i, name) for name in FIELDS for i in range(memory.num_docs)]
    for name in FIELDS:
        assert manifest["stats"]["avg_len"][name] == memory.avg_len(name)
    for name, info in manifest["files"].items():
        data = (out / name).read_bytes()
        assert info == {"bytes": len(data), "sha256": hashlib.sha256(data).hexdigest()}


def test_docstore_and_corpus_hash(tmp_path):
    docs = [Document(i, str(i), "t", "é" * 9000 + str(i), "u") for i in range(20)]
    manifest = build(iter(docs), tmp_path / "index")
    data = (tmp_path / "index" / fmt.DOCS).read_bytes()
    idx = (tmp_path / "index" / fmt.DOCS_IDX).read_bytes()
    count, blocks = fmt.FOOTER.unpack_from(idx, len(idx) - fmt.FOOTER.size)
    assert count == 20 and blocks > 1
    offsets = [n for (n,) in fmt.U64.iter_unpack(idx[:(blocks + 1) * 8])]
    assert offsets[0] == 0 and offsets[-1] == len(data)
    raw = [zstandard.ZstdDecompressor().decompress(data[a:b])
           for a, b in zip(offsets, offsets[1:])]
    for doc in docs:
        block, pos = fmt.DOC_ENTRY.unpack_from(idx, (blocks + 1) * 8 + doc.doc_id * 8)
        row = []
        for _ in range(4):
            text, pos = read_str(raw[block], pos)
            row.append(text)
        assert row == [doc.ext_id, doc.title, doc.body, doc.url]
    assert manifest["corpus"]["sha256"] == hashlib.sha256(b"".join(raw)).hexdigest()


def test_no_documents(tmp_path):
    manifest = build([], tmp_path / "index")
    assert manifest["stats"] == {"num_docs": 0, "num_terms": 0,
                                 "avg_len": {"title": 0.0, "body": 0.0}}
    assert read_terms(tmp_path / "index") == []


@pytest.mark.parametrize("ids", [[1], [0, 0], [0, 2], [0, 1, 2, 1]])
@pytest.mark.parametrize("existing", [False, True])
def test_bad_doc_ids_leave_nothing_behind(tmp_path, ids, existing):
    out = tmp_path / "index"
    if existing:
        out.mkdir()
    with pytest.raises(ValueError):
        build((Document(i, "", "a", "b", "") for i in ids), out, memory_budget_mb=0)
    assert list(tmp_path.iterdir()) == ([out] if existing else [])
    assert not existing or list(out.iterdir()) == []


def test_output_directory_must_be_new_or_empty(tmp_path):
    (tmp_path / "full").mkdir()
    (tmp_path / "full" / "keep").write_text("x")
    (tmp_path / "file").write_text("x")
    for name in ("full", "file"):
        with pytest.raises(FileExistsError):
            build(documents(1), tmp_path / name)
    assert sorted(p.name for p in tmp_path.iterdir()) == ["file", "full"]
    (tmp_path / "empty").mkdir()
    build(documents(1), tmp_path / "empty")
    assert (tmp_path / "empty" / fmt.MANIFEST).is_file()
