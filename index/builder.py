"""Writes an index in the format of FORMAT.md."""

import hashlib
import json
import os
import resource
import shutil
import sys
import time
import uuid
from array import array
from pathlib import Path

import zstandard

from analysis.analyser import analyse, settings
from contracts import FIELDS
from index import format as fmt
from index.codecs import write_str
from index.merger import reduce_segments, write_index
from index.segment_writer import SegmentBuffer


class _DocStore:
    def __init__(self, out_dir: Path):
        (out_dir / fmt.DOCS).parent.mkdir()
        self._index_path = out_dir / fmt.DOCS_IDX
        self._docs = open(out_dir / fmt.DOCS, "wb")
        self._compressor = zstandard.ZstdCompressor(level=fmt.ZSTD_LEVEL)
        self._block = bytearray()
        self._offsets = bytearray(fmt.U64.pack(0))
        self._entries = bytearray()
        self._blocks = self._count = 0

    def add(self, record: bytes) -> None:
        self._entries += fmt.DOC_ENTRY.pack(self._blocks, len(self._block))
        self._block += record
        self._count += 1
        if len(self._block) >= fmt.DOC_BLOCK_BYTES:
            self._close_block()

    def _close_block(self) -> None:
        self._docs.write(self._compressor.compress(bytes(self._block)))
        self._offsets += fmt.U64.pack(self._docs.tell())
        self._blocks += 1
        self._block.clear()

    def finish(self) -> None:
        if self._block:
            self._close_block()
        self._docs.close()
        footer = fmt.FOOTER.pack(self._count, self._blocks)
        self._index_path.write_bytes(self._offsets + self._entries + footer)

    def close(self) -> None:
        self._docs.close()


def build(documents, out_dir, *, memory_budget_mb=1536, corpus=None) -> dict:
    """Build an index of `documents` in out_dir and return its manifest."""
    target = Path(os.path.abspath(out_dir))
    if target.is_symlink() or (target.exists()
                               and (not target.is_dir() or any(target.iterdir()))):
        raise FileExistsError(f"{out_dir} exists and is not an empty directory")
    target.parent.mkdir(parents=True, exist_ok=True)
    # A sibling, so the final rename stays on one filesystem. mkdir, unlike
    # mkdtemp, gives the index the usual permissions.
    work = target.with_name(f".{target.name}.building-{uuid.uuid4().hex[:12]}")
    work.mkdir()
    try:
        manifest = _build(documents, work, memory_budget_mb * 1024 * 1024, corpus or {})
        os.replace(work, target)
    except BaseException:
        shutil.rmtree(work, ignore_errors=True)
        raise
    return manifest


def _build(documents, work: Path, budget: float, corpus: dict) -> dict:
    started = time.perf_counter()
    segment_dir = work / "segments"
    segment_dir.mkdir()
    segments: list[Path] = []
    buffer = SegmentBuffer()
    lengths = [array("I") for _ in FIELDS]
    corpus_hash = hashlib.sha256()
    store = _DocStore(work)
    num_docs = 0

    def flush():
        segments.append(segment_dir / f"segment-{len(segments)}")
        buffer.flush(segments[-1])

    try:
        for doc in documents:
            if doc.doc_id != num_docs:
                raise ValueError(f"doc_id {doc.doc_id}: ids must be dense, from 0, in order")
            record = bytearray()
            for text in (doc.ext_id, doc.title, doc.body, doc.url):
                write_str(record, text)
            corpus_hash.update(record)
            store.add(record)
            for field, name in enumerate(FIELDS):
                found: dict[str, list[int]] = {}
                for token in analyse(getattr(doc, name)):
                    if not token.stop:
                        found.setdefault(token.term, []).append(token.position)
                lengths[field].append(sum(map(len, found.values())))
                for term, positions in found.items():
                    buffer.add(term, field, num_docs, positions)
            num_docs += 1
            if buffer.size >= budget:
                flush()
        if len(buffer):
            flush()
        store.finish()
    finally:
        store.close()

    avg_len = [sum(n) / num_docs if num_docs else 0.0 for n in lengths]
    segment_count = len(segments)
    term_stats = write_index(reduce_segments(segments), work, lengths, avg_len)
    shutil.rmtree(segment_dir)

    with open(work / fmt.DOCLENS, "wb") as out:
        for values in lengths:
            if sys.byteorder == "big":
                values = array("I", values)
                values.byteswap()
            out.write(values.tobytes())

    analyser_settings = settings()
    files = {}
    for name in fmt.DATA_FILES:
        with open(work / name, "rb") as f:
            digest = hashlib.file_digest(f, "sha256").hexdigest()
        files[name] = {"bytes": (work / name).stat().st_size, "sha256": digest}
    manifest = {
        "format_version": fmt.FORMAT_VERSION,
        "corpus": {**{key: corpus.get(key, "") for key in ("name", "source", "licence")},
                   "sha256": corpus_hash.hexdigest()},
        "analyser": {"settings": analyser_settings,
                     "hash": fmt.analyser_hash(analyser_settings)},
        "fields": list(FIELDS),
        "stats": {"num_docs": num_docs, "avg_len": dict(zip(FIELDS, avg_len)),
                  "num_terms": term_stats.pop("num_terms")},
        "files": files,
    }
    text = json.dumps(manifest, sort_keys=True, indent=2) + "\n"
    (work / fmt.MANIFEST).write_text(text, encoding="utf-8")

    peak = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
    stats = {
        "seconds": time.perf_counter() - started,
        "peak_rss_mb": peak / (1024 * 1024 if sys.platform == "darwin" else 1024),
        "segments": segment_count,
        **term_stats,
    }
    (work / fmt.BUILD_STATS).write_text(json.dumps(stats, indent=2) + "\n", encoding="utf-8")
    return manifest
