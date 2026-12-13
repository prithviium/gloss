"""In-memory postings buffer, flushed to sorted segment files.

A segment record is one (term, field): str-like term bytes, u8 field, uint df,
uint last_doc_id, uint length + (doc-id gap, tf) pairs, uint length + positions
exactly as in positions.bin. The first gap of a record is the absolute doc id.
Segments hold consecutive, disjoint ranges of doc ids.
"""

from index.codecs import write_uint

# Rough cost in bytes of one buffered (term, field): dict slot, key, list, two bytearrays.
ENTRY_OVERHEAD = 400


class Record:
    __slots__ = ("term", "field", "df", "last_doc", "docs", "positions")

    def __init__(self, term: bytes, field: int):
        self.term = term
        self.field = field
        self.df = 0
        self.last_doc = 0
        self.docs = bytearray()
        self.positions = bytearray()


class SegmentBuffer:
    def __init__(self):
        self._records: dict[tuple[bytes, int], Record] = {}
        self.size = 0  # estimated bytes held

    def __len__(self) -> int:
        return len(self._records)

    def add(self, term: str, field: int, doc_id: int, positions: list[int]) -> None:
        """doc_id must be larger than any already added for this (term, field)."""
        data = term.encode("utf-8", "surrogatepass")
        record = self._records.get((data, field))
        if record is None:
            record = self._records[data, field] = Record(data, field)
            self.size += ENTRY_OVERHEAD + len(data)
        before = len(record.docs) + len(record.positions)
        write_uint(record.docs, doc_id - record.last_doc)
        write_uint(record.docs, len(positions))
        write_uint(record.positions, len(positions))
        previous = 0
        for position in positions:
            write_uint(record.positions, position - previous)
            previous = position
        record.last_doc = doc_id
        record.df += 1
        self.size += len(record.docs) + len(record.positions) - before

    def flush(self, path) -> None:
        with open(path, "wb") as out:
            for key in sorted(self._records):
                write_record(out, self._records[key])
        self._records.clear()
        self.size = 0


def write_record(out, record: Record) -> None:
    head = bytearray()
    write_uint(head, len(record.term))
    head += record.term
    head.append(record.field)
    write_uint(head, record.df)
    write_uint(head, record.last_doc)
    write_uint(head, len(record.docs))
    out.write(head)
    out.write(record.docs)
    size = bytearray()
    write_uint(size, len(record.positions))
    out.write(size)
    out.write(record.positions)


def _file_uint(f) -> int | None:
    """None at end of file."""
    value = shift = 0
    while True:
        byte = f.read(1)
        if not byte:
            return None
        value |= (byte[0] & 0x7F) << shift
        if byte[0] < 0x80:
            return value
        shift += 7


def read_segment(path):
    """The records of a segment file, in order."""
    with open(path, "rb") as f:
        while (size := _file_uint(f)) is not None:
            term = f.read(size)
            record = Record(term, f.read(1)[0])
            record.df = _file_uint(f)
            record.last_doc = _file_uint(f)
            record.docs = f.read(_file_uint(f))
            record.positions = f.read(_file_uint(f))
            yield record
