"""Opening an index, and refusing a bad one. The index here is written by hand from
FORMAT.md, so these tests do not depend on the builder."""

import hashlib
import json
from pathlib import Path

import pytest
import zstandard

from analysis.analyser import analyse, settings
from contracts import FIELDS, Document
from index import BadIndex, open_index
from index import format as fmt
from index.codecs import write_str, write_uint
from query.memory_index import MemoryIndex


def write_index(docs, out: Path, doc_block_bytes: int = 200) -> None:
    """max_score is left at 0 and build_stats.json out: the reader uses neither."""
    memory = MemoryIndex(docs)
    keys = sorted({(t.term.encode(), i, t.term) for d in docs for i, f in enumerate(FIELDS)
                   for t in analyse(getattr(d, f)) if not t.stop})

    postings, positions, terms = bytearray(), bytearray(), bytearray()
    block_at, previous = [], b""
    for n, (data, field_id, term) in enumerate(keys):
        found = memory.postings(term, FIELDS[field_id])
        postings_at, positions_at = len(postings), len(positions)
        last = 0
        for start in range(0, len(found), fmt.POSTINGS_BLOCK):
            block = found[start:start + fmt.POSTINGS_BLOCK]
            body = bytearray()
            for doc_id, _, _ in block:
                write_uint(body, doc_id - last)
                last = doc_id
            for _, tf, _ in block:
                write_uint(body, tf)
            postings += fmt.BLOCK_HEADER.pack(last, len(body)) + body
        for _, _, where in found:
            write_uint(positions, len(where))
            for a, b in zip([0, *where], where):
                write_uint(positions, b - a)
        shared = 0
        if n % fmt.DICT_BLOCK == 0:
            block_at.append(len(terms))
        else:
            while shared < min(len(data), len(previous)) and data[shared] == previous[shared]:
                shared += 1
        previous = data
        write_uint(terms, shared)
        write_uint(terms, len(data) - shared)
        terms += data[shared:]
        terms.append(field_id)
        for value in (len(found), postings_at, len(postings) - postings_at,
                      positions_at, len(positions) - positions_at):
            write_uint(terms, value)
        terms += fmt.MAX_SCORE.pack(0.0)
    for offset in block_at:
        terms += fmt.U64.pack(offset)
    terms += fmt.FOOTER.pack(len(block_at), len(keys))

    doclens = b"".join(fmt.U32.pack(memory.doc_len(d.doc_id, f)) for f in FIELDS for d in docs)

    frames, entries, raw = [], bytearray(), bytearray()
    for doc in docs:
        entries += fmt.DOC_ENTRY.pack(len(frames), len(raw))
        for text in (doc.ext_id, doc.title, doc.body, doc.url):
            write_str(raw, text)
        if len(raw) >= doc_block_bytes or doc is docs[-1]:
            frames.append(zstandard.ZstdCompressor(level=fmt.ZSTD_LEVEL).compress(bytes(raw)))
            raw = bytearray()
    idx, offset = bytearray(fmt.U64.pack(0)), 0
    for frame in frames:
        offset += len(frame)
        idx += fmt.U64.pack(offset)
    idx += entries + fmt.FOOTER.pack(len(docs), len(frames))

    files = {fmt.TERMS: bytes(terms), fmt.POSTINGS: bytes(postings),
             fmt.POSITIONS: bytes(positions), fmt.DOCLENS: doclens,
             fmt.DOCS: b"".join(frames), fmt.DOCS_IDX: bytes(idx)}
    (out / "docstore").mkdir(parents=True)
    for name, data in files.items():
        (out / name).write_bytes(data)
    manifest = {
        "format_version": fmt.FORMAT_VERSION,
        "corpus": {"name": "", "source": "", "licence": "", "sha256": ""},
        "analyser": {"settings": settings(), "hash": fmt.analyser_hash(settings())},
        "fields": list(FIELDS),
        "stats": {"num_docs": len(docs), "num_terms": len(keys),
                  "avg_len": {f: memory.avg_len(f) for f in FIELDS}},
        "files": {name: {"bytes": len(data), "sha256": hashlib.sha256(data).hexdigest()}
                  for name, data in files.items()},
    }
    (out / fmt.MANIFEST).write_text(json.dumps(manifest, sort_keys=True, indent=2) + "\n")


# Over 128 postings and over 64 dictionary entries; gaps, frequencies and positions over 127.
DOCS = [Document(i, f"e{i}", f"title{i % 90} shared",
                 "common " + ("rare " * 200 if i in (0, 299) else "") + f"word{i % 75} café 🦀",
                 f"https://example.org/{i}")
        for i in range(300)]


@pytest.fixture
def path(tmp_path):
    write_index(DOCS, tmp_path / "idx")
    return tmp_path / "idx"


@pytest.mark.parametrize("verify", [False, True])
def test_reads_a_hand_built_index(path, verify):
    memory = MemoryIndex(DOCS)
    reader = open_index(path, verify=verify)
    assert reader.num_docs == len(DOCS)
    for field in FIELDS:
        assert reader.avg_len(field) == memory.avg_len(field)
        for doc in DOCS:
            assert reader.doc_len(doc.doc_id, field) == memory.doc_len(doc.doc_id, field)
        terms = {t.term for d in DOCS for t in analyse(getattr(d, field)) if not t.stop}
        for term in terms | {"", "0", "absent", "zzzz"}:
            assert reader.df(term, field) == memory.df(term, field)
            assert [(d, tf, list(p)) for d, tf, p in reader.postings(term, field)] == list(
                memory.postings(term, field))
    assert [reader.doc(i) for i in range(len(DOCS))] == DOCS
    reader.close()


def test_positions_can_be_read_in_any_order(path):
    reader = open_index(path)
    wanted = list(MemoryIndex(DOCS).postings("rare", "body"))
    found = list(reader.postings("rare", "body"))
    for (_, tf, positions), (_, _, expected) in reversed(list(zip(found, wanted))):
        assert len(positions) == tf and list(positions) == expected
        assert positions[-1] == expected[-1] and expected[0] in positions
    reader.close()


@pytest.mark.parametrize("doc_id", [-1, len(DOCS)])
def test_unknown_document(path, doc_id):
    reader = open_index(path)
    with pytest.raises(IndexError):
        reader.doc(doc_id)
    reader.close()


def test_empty_index(tmp_path):
    write_index([], tmp_path / "idx")
    reader = open_index(tmp_path / "idx", verify=True)
    assert reader.num_docs == 0 and reader.df("cat", "body") == 0
    assert list(reader.postings("cat", "body")) == []
    reader.close()


def edit_manifest(path, change):
    manifest = json.loads((path / fmt.MANIFEST).read_text())
    change(manifest)
    (path / fmt.MANIFEST).write_text(json.dumps(manifest))


@pytest.mark.parametrize("change, message", [
    (lambda m: m.update(format_version=2), "format version"),
    (lambda m: m["analyser"].update(hash="0" * 64), "analyser"),
    (lambda m: m.update(fields=["body"]), "fields"),
    (lambda m: m["stats"].update(num_docs=299), "count"),
    (lambda m: m["stats"].update(num_terms=1), "term count"),
    (lambda m: m.pop("files"), "damaged"),
    (lambda m: m["files"].pop(fmt.POSTINGS), "damaged"),
])
def test_bad_manifest(path, change, message):
    edit_manifest(path, change)
    with pytest.raises(BadIndex, match=message):
        open_index(path)


@pytest.mark.parametrize("name", [fmt.MANIFEST, *fmt.DATA_FILES])
def test_missing_file(path, name):
    (path / name).unlink()
    with pytest.raises(BadIndex):
        open_index(path)


@pytest.mark.parametrize("name", fmt.DATA_FILES)
@pytest.mark.parametrize("damage", [lambda b: b[:-1], lambda b: b + b"\0", lambda b: b""])
def test_wrong_size(path, name, damage):
    (path / name).write_bytes(damage((path / name).read_bytes()))
    with pytest.raises(BadIndex, match="bytes, expected"):
        open_index(path)


@pytest.mark.parametrize("name", fmt.DATA_FILES)
def test_wrong_checksum_is_found_only_when_asked(path, name):
    data = bytearray((path / name).read_bytes())
    data[0] ^= 1
    (path / name).write_bytes(data)
    with pytest.raises(BadIndex, match="checksum"):
        open_index(path, verify=True)
    if name in (fmt.POSTINGS, fmt.POSITIONS, fmt.DOCS):  # not parsed at startup
        open_index(path).close()


def test_no_index_at_all(tmp_path):
    with pytest.raises(BadIndex):
        open_index(tmp_path / "nowhere")
    (tmp_path / fmt.MANIFEST).write_text("not json")
    with pytest.raises(BadIndex):
        open_index(tmp_path)
