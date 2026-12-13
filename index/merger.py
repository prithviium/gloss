"""K-way merge of segments into terms.dict, postings.bin and positions.bin."""

import heapq
from itertools import groupby
from pathlib import Path

from index import format as fmt
from index.codecs import read_uint, write_uint
from index.segment_writer import Record, read_segment, write_record
from query.bm25 import idf, tf_weight

FAN_IN = 64  # most segments open at once (macOS allows 256 files by default)


def _key(record: Record):
    return record.term, record.field


def _grouped(paths):
    """(key, records of that key in segment order, so in doc id order)."""
    # heapq.merge is stable: equal keys come out in the order of `paths`.
    return groupby(heapq.merge(*map(read_segment, paths), key=_key), key=_key)


def _join(records) -> Record:
    first, *rest = records
    if not rest:
        return first
    joined = Record(first.term, first.field)
    joined.docs = bytearray(first.docs)
    joined.positions = bytearray(first.positions)
    joined.df, joined.last_doc = first.df, first.last_doc
    for record in rest:
        doc_id, pos = read_uint(record.docs, 0)
        write_uint(joined.docs, doc_id - joined.last_doc)
        joined.docs += record.docs[pos:]
        joined.positions += record.positions
        joined.df += record.df
        joined.last_doc = record.last_doc
    return joined


def reduce_segments(paths: list[Path], fan_in: int = FAN_IN) -> list[Path]:
    """Merge neighbouring segments until at most fan_in are left."""
    round_number = 0
    while len(paths) > fan_in:
        merged = []
        for start in range(0, len(paths), fan_in):
            group = paths[start:start + fan_in]
            target = group[0].with_name(f"merge-{round_number}-{len(merged)}")
            with open(target, "wb") as out:
                for _, records in _grouped(group):
                    write_record(out, _join(records))
            for path in group:
                path.unlink()
            merged.append(target)
        paths = merged
        round_number += 1
    return paths


def _postings(records):
    for record in records:
        docs, pos, doc_id = record.docs, 0, 0
        while pos < len(docs):
            gap, pos = read_uint(docs, pos)
            tf, pos = read_uint(docs, pos)
            doc_id += gap
            yield doc_id, tf


def _block(docs: list, tfs: list, previous: int) -> bytes:
    body = bytearray()
    for doc_id in docs:
        write_uint(body, doc_id - previous)
        previous = doc_id
    for tf in tfs:
        write_uint(body, tf)
    return fmt.BLOCK_HEADER.pack(docs[-1], len(body)) + body


def write_index(paths: list[Path], out_dir: Path, lengths: list, avg_len: list) -> dict:
    """Write the three term files. lengths and avg_len are indexed by field id."""
    num_docs = len(lengths[0])
    block_offsets = []
    entries = postings_at = positions_at = total_postings = total_tf = 0
    previous_term = b""
    with open(out_dir / fmt.TERMS, "wb") as terms, \
            open(out_dir / fmt.POSTINGS, "wb") as postings, \
            open(out_dir / fmt.POSITIONS, "wb") as positions:
        for (term, field), group in _grouped(paths):
            records = list(group)
            df = sum(record.df for record in records)
            weight = idf(num_docs, df)
            field_lengths, average = lengths[field], avg_len[field]
            max_score = 0.0
            postings_len = positions_len = previous_doc = 0
            docs, tfs = [], []
            for doc_id, tf in _postings(records):
                score = weight * tf_weight(tf, field_lengths[doc_id], average, fmt.K1, fmt.B)
                max_score = max(max_score, score)
                total_tf += tf
                docs.append(doc_id)
                tfs.append(tf)
                if len(docs) == fmt.POSTINGS_BLOCK:
                    postings_len += postings.write(_block(docs, tfs, previous_doc))
                    previous_doc = docs[-1]
                    docs, tfs = [], []
            if docs:
                postings_len += postings.write(_block(docs, tfs, previous_doc))
            for record in records:
                positions_len += positions.write(record.positions)

            shared = 0
            if entries % fmt.DICT_BLOCK == 0:
                block_offsets.append(terms.tell())
            else:
                limit = min(len(term), len(previous_term))
                while shared < limit and term[shared] == previous_term[shared]:
                    shared += 1
            entry = bytearray()
            write_uint(entry, shared)
            write_uint(entry, len(term) - shared)
            entry += term[shared:]
            entry.append(field)
            for value in (df, postings_at, postings_len, positions_at, positions_len):
                write_uint(entry, value)
            entry += fmt.MAX_SCORE.pack(max_score)
            terms.write(entry)

            previous_term = term
            entries += 1
            total_postings += df
            postings_at += postings_len
            positions_at += positions_len
        for offset in block_offsets:
            terms.write(fmt.U64.pack(offset))
        terms.write(fmt.FOOTER.pack(len(block_offsets), entries))
    return {
        "num_terms": entries,
        "postings_bytes_raw": 8 * total_postings,  # 4 per doc id, 4 per tf
        "postings_bytes": postings_at,
        "positions_bytes_raw": 4 * total_tf,
        "positions_bytes": positions_at,
    }
