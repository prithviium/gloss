"""Constants of the on-disk format described in FORMAT.md."""

import hashlib
import json
import struct

from contracts import FIELDS

FORMAT_VERSION = 1
POSTINGS_BLOCK = 128
DICT_BLOCK = 64
DOC_BLOCK_BYTES = 64 * 1024
ZSTD_LEVEL = 3
K1, B = 0.9, 0.4  # for max_score only

MANIFEST = "manifest.json"
BUILD_STATS = "build_stats.json"  # timings and memory; differs between builds
TERMS = "terms.dict"
POSTINGS = "postings.bin"
POSITIONS = "positions.bin"
DOCLENS = "doclens.bin"
DOCS = "docstore/docs.bin"
DOCS_IDX = "docstore/docs.idx"
DATA_FILES = (TERMS, POSTINGS, POSITIONS, DOCLENS, DOCS, DOCS_IDX)

FIELD_ID = {name: i for i, name in enumerate(FIELDS)}

BLOCK_HEADER = struct.Struct("<IH")  # last_doc_id, body byte length
MAX_SCORE = struct.Struct("<f")
U32 = struct.Struct("<I")
U64 = struct.Struct("<Q")
DOC_ENTRY = struct.Struct("<II")  # block number, offset in the decompressed block
FOOTER = struct.Struct("<II")  # terms.dict: blocks, entries. docs.idx: docs, blocks


def analyser_hash(settings: dict) -> str:
    text = json.dumps(settings, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(text.encode()).hexdigest()


def pack_max_score(value: float) -> bytes:
    """f32 rounded up, so it stays an upper bound. value must not be negative."""
    data = MAX_SCORE.pack(value)
    if MAX_SCORE.unpack(data)[0] < value:
        data = U32.pack(U32.unpack(data)[0] + 1)
    return data
