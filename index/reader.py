"""Memory-mapped reader for the format in FORMAT.md."""

import hashlib
import json
import mmap
import struct
from bisect import bisect_right
from collections.abc import Sequence
from functools import lru_cache
from itertools import accumulate
from pathlib import Path

import zstandard

from analysis.analyser import settings
from contracts import FIELDS, Document
from index import BadIndex
from index import format as fmt
from index.codecs import read_str, read_uint

CACHED_DOC_BLOCKS = 128  # about 8 MB of decompressed documents
CACHED_LOOKUPS = 4096


def open_index(path, *, verify: bool = False) -> "DiskIndex":
    """Raises BadIndex if the index at path cannot be used."""
    try:
        return DiskIndex(Path(path), verify)
    except (OSError, ValueError, KeyError, TypeError, IndexError, struct.error) as error:
        raise BadIndex(f"{path}: damaged or incomplete index ({error!r})") from error


def _check(path: Path, verify: bool) -> dict:
    """The manifest, after checking it and the files it lists."""
    manifest = json.loads((path / fmt.MANIFEST).read_bytes())
    version = manifest["format_version"]
    if version != fmt.FORMAT_VERSION:
        raise BadIndex(f"{path}: format version {version}, this code reads {fmt.FORMAT_VERSION}")
    if manifest["analyser"]["hash"] != fmt.analyser_hash(settings()):
        raise BadIndex(f"{path}: built with different analyser settings; rebuild the index")
    if manifest["fields"] != list(FIELDS):
        raise BadIndex(f"{path}: fields {manifest['fields']}, expected {list(FIELDS)}")
    for name in fmt.DATA_FILES:
        expected = manifest["files"][name]
        file = path / name
        if not file.is_file():
            raise BadIndex(f"{path}: {name} is missing")
        size = file.stat().st_size
        if size != expected["bytes"]:
            raise BadIndex(f"{path}: {name} is {size} bytes, expected {expected['bytes']}")
        if verify:
            with file.open("rb") as handle:
                if hashlib.file_digest(handle, "sha256").hexdigest() != expected["sha256"]:
                    raise BadIndex(f"{path}: {name} has the wrong checksum")
    return manifest


def _map(file: Path):
    with file.open("rb") as handle:
        if not file.stat().st_size:  # mmap refuses empty files
            return b""
        return mmap.mmap(handle.fileno(), 0, access=mmap.ACCESS_READ)


def _uints(data: bytes) -> list[int]:
    if data.isascii():  # every value is a single byte
        return list(data)
    values, pos = [], 0
    while pos < len(data):
        value, pos = read_uint(data, pos)
        values.append(value)
    return values


class _PositionList:
    """One term's run in positions.bin. Postings are only walked when someone asks."""

    def __init__(self, buf, offset: int):
        self.buf = buf
        self.starts = [offset]  # where each posting walked so far begins

    def read(self, index: int) -> list[int]:
        buf, starts = self.buf, self.starts
        while len(starts) <= index:
            count, pos = read_uint(buf, starts[-1])
            while count:
                count -= buf[pos] < 0x80  # a value ends at its byte without the high bit
                pos += 1
            starts.append(pos)
        count, pos = read_uint(buf, starts[index])
        gaps = []
        for _ in range(count):
            gap, pos = read_uint(buf, pos)
            gaps.append(gap)
        return list(accumulate(gaps))


class _Positions(Sequence):
    """The positions of one posting, decoded on use."""

    __slots__ = ("_list", "_index", "_tf")

    def __init__(self, positions: _PositionList, index: int, tf: int):
        self._list, self._index, self._tf = positions, index, tf

    def __len__(self) -> int:
        return self._tf

    def __getitem__(self, i):
        return self._list.read(self._index)[i]

    def __iter__(self):
        return iter(self._list.read(self._index))


class DiskIndex:
    """A contracts.IndexReader over one index directory. Safe to share between threads."""

    def __init__(self, path: Path, verify: bool = False):
        manifest = _check(path, verify)
        stats = manifest["stats"]
        self.manifest = manifest
        self.num_docs = stats["num_docs"]
        self._avg = {field: float(stats["avg_len"][field]) for field in FIELDS}
        self._maps = {name: _map(path / name) for name in fmt.DATA_FILES}
        self._postings = self._maps[fmt.POSTINGS]
        self._positions = self._maps[fmt.POSITIONS]
        self._terms = self._maps[fmt.TERMS]
        self._docs = self._maps[fmt.DOCS]
        self._idx = self._maps[fmt.DOCS_IDX]

        # The term block index: the (term, field id) that starts each block.
        terms = self._terms
        blocks, entries = fmt.FOOTER.unpack_from(terms, len(terms) - fmt.FOOTER.size)
        table = len(terms) - fmt.FOOTER.size - blocks * fmt.U64.size
        self._block_at = [*struct.unpack_from(f"<{blocks}Q", terms, table), table]
        self._first = []
        for offset in self._block_at[:-1]:
            _, pos = read_uint(terms, offset)  # shared, always 0 here
            size, pos = read_uint(terms, pos)
            self._first.append((terms[pos:pos + size], terms[pos + size]))
        if entries != stats["num_terms"]:
            raise BadIndex(f"{path}: {fmt.TERMS} and the manifest disagree on the term count")

        docs, doc_blocks = fmt.FOOTER.unpack_from(self._idx, len(self._idx) - fmt.FOOTER.size)
        self._entries_at = (doc_blocks + 1) * fmt.U64.size
        idx_size = self._entries_at + docs * fmt.DOC_ENTRY.size + fmt.FOOTER.size
        doclens = self._maps[fmt.DOCLENS]
        if (docs != self.num_docs or len(self._idx) != idx_size
                or len(doclens) != len(FIELDS) * self.num_docs * fmt.U32.size):
            raise BadIndex(f"{path}: document files and the manifest disagree on the count")
        # Native order is little-endian on every machine we target.
        self._lens_view = memoryview(doclens).cast("I")
        self._lens = {field: self._lens_view[i * docs:(i + 1) * docs]
                      for i, field in enumerate(FIELDS)}

        self._lookup = lru_cache(CACHED_LOOKUPS)(self._find)
        self._doc_block = lru_cache(CACHED_DOC_BLOCKS)(self._read_block)

    def close(self) -> None:
        for view in (*self._lens.values(), self._lens_view):
            view.release()
        self._lookup.cache_clear()
        self._doc_block.cache_clear()
        for data in self._maps.values():
            if data:
                data.close()

    def avg_len(self, field: str) -> float:
        return self._avg[field]

    def doc_len(self, doc_id: int, field: str) -> int:
        return self._lens[field][doc_id]

    def df(self, term: str, field: str) -> int:
        entry = self._lookup(term, field)
        return entry[0] if entry else 0

    def postings(self, term: str, field: str):
        """(doc_id, tf, positions) in increasing doc_id order, one block at a time."""
        entry = self._lookup(term, field)
        if not entry:
            return
        remaining, offset, _, positions_offset, _ = entry
        positions = _PositionList(self._positions, positions_offset)
        doc_id = index = 0
        while remaining:
            count = min(remaining, fmt.POSTINGS_BLOCK)
            _, size = fmt.BLOCK_HEADER.unpack_from(self._postings, offset)
            offset += fmt.BLOCK_HEADER.size
            values = _uints(self._postings[offset:offset + size])
            offset += size
            for gap, tf in zip(values[:count], values[count:]):
                doc_id += gap
                yield doc_id, tf, _Positions(positions, index, tf)
                index += 1
            remaining -= count

    def doc(self, doc_id: int) -> Document:
        if not 0 <= doc_id < self.num_docs:
            raise IndexError(f"no document {doc_id}")
        block, pos = fmt.DOC_ENTRY.unpack_from(
            self._idx, self._entries_at + doc_id * fmt.DOC_ENTRY.size)
        raw = self._doc_block(block)
        values = []
        for _ in range(4):
            value, pos = read_str(raw, pos)
            values.append(value)
        return Document(doc_id, *values)

    def _read_block(self, block: int) -> bytes:
        start, end = struct.unpack_from("<QQ", self._idx, block * fmt.U64.size)
        # A decompressor per call: they are not thread-safe.
        return zstandard.ZstdDecompressor().decompressobj().decompress(self._docs[start:end])

    def _find(self, term: str, field: str):
        """(df, postings offset, length, positions offset, length), or None."""
        key = term.encode("utf-8", "surrogatepass"), fmt.FIELD_ID[field]
        block = bisect_right(self._first, key) - 1
        if block < 0:
            return None
        terms = self._terms
        pos, end = self._block_at[block], self._block_at[block + 1]
        current = b""
        while pos < end:
            shared, pos = read_uint(terms, pos)
            size, pos = read_uint(terms, pos)
            current = current[:shared] + terms[pos:pos + size]
            pos += size
            found = current, terms[pos]
            pos += 1
            values = []
            for _ in range(5):
                value, pos = read_uint(terms, pos)
                values.append(value)
            pos += fmt.MAX_SCORE.size
            if found >= key:
                return tuple(values) if found == key else None
        return None
