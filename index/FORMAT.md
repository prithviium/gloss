# Index format, version 1

The contract between the writer (`builder.py`) and the reader (`reader.py`).
Integers are little-endian. `uint` and `str` are the encodings in `codecs.py`.
Constants and structs are in `format.py`. Changing anything here needs the manager.

## API

```
index.build(documents, out_dir, *, memory_budget_mb=1536, corpus=None) -> dict   # the manifest
index.open_index(path, *, verify=False) -> reader   # a contracts.IndexReader, with close()
index.BadIndex   # raised for every unusable index
```

- `documents` is any iterable of `contracts.Document` with dense ids from 0, else `ValueError`.
  It is read once and streamed: never materialise it.
- `corpus` is an optional dict with `name`, `source`, `licence`, copied into the manifest.
- `out_dir` must not exist or be empty, else `FileExistsError`. Build in a sibling temporary
  directory and rename it into place, so a failed build leaves no index behind.
- `verify=True` checks every file's sha256. Sizes are always checked.

## Fields and terms

Fields are `contracts.FIELDS` = (`title`, `body`), ids 0 and 1. Terms come from
`analysis.analyser.analyse`; tokens with `stop=True` are not indexed. A field's length is its
number of indexed tokens. Positions are `Token.position`.

## terms.dict

Entries sorted by (UTF-8 bytes of term, field id), in blocks of 64. Each entry:

```
uint shared        bytes shared with the previous term; 0 for the first entry of a block
uint suffix_len    then suffix_len bytes
u8   field
uint df
uint postings_offset, uint postings_len
uint positions_offset, uint positions_len
f32  max_score     max over documents of idf * tf_weight (query.bm25), k1 0.9, b 0.4; rounded up
```

Then one u64 file offset per block, then `FOOTER` (number of blocks, number of entries).

## postings.bin

Per (term, field), in dictionary order, documents in increasing id, in blocks of 128:

```
BLOCK_HEADER   last_doc_id u32, byte_len u16 (body only)
body           all doc-id gaps as uint, then all term frequencies as uint
```

A gap is `doc_id - previous`. `previous` starts at 0 and carries across blocks, so after
skipping a block it is that block's `last_doc_id`.

## positions.bin

Per (term, field), in the same order, per posting: `uint count`, then `count` uint gaps.
The previous position starts at 0 for each posting.

## doclens.bin

`num_docs` u32 per field: all title lengths, then all body lengths.

## docstore/

`docs.bin`: zstd frames (package `zstandard`, level 3). A block's raw bytes are records of
`str ext_id, str title, str body, str url`. A block is closed once it reaches 64 KiB.

`docs.idx`: (blocks + 1) u64 offsets into `docs.bin`, then one `DOC_ENTRY` per document,
then `FOOTER` (number of documents, number of blocks).

## manifest.json

`json.dumps(..., sort_keys=True, indent=2)` plus a newline.

```json
{
  "format_version": 1,
  "corpus": {"name": "", "source": "", "licence": "", "sha256": ""},
  "analyser": {"settings": {}, "hash": "format.analyser_hash(settings)"},
  "fields": ["title", "body"],
  "stats": {"num_docs": 0, "avg_len": {"title": 0.0, "body": 0.0}, "num_terms": 0},
  "files": {"postings.bin": {"bytes": 0, "sha256": ""}}
}
```

`files` lists all of `format.DATA_FILES`. `num_terms` counts dictionary entries.
`corpus.sha256` is over every document's `str ext_id, title, body, url` in order.

## build_stats.json

`{"seconds", "peak_rss_mb", "segments", "postings_bytes_raw", "postings_bytes",
"positions_bytes_raw", "positions_bytes"}`. "raw" counts 4 bytes per doc id, tf and position.
It is kept out of the manifest so two builds of one input are byte-identical (PRD I6).
