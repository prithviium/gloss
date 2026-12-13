# Architecture: Search Engine From Scratch

Status: Draft v1
Companion to: `PRD-search-engine.md` (v2)

---

## 1. Overview

The system has two halves that share the analyser and the index format:

1. **Offline indexing.** Turns a corpus file into an immutable, compressed, on-disk index plus a document store.
2. **Online serving.** Memory-maps that index and answers queries through an HTTP API and a search page.

```
                    OFFLINE (build)                                     ONLINE (serve)

  corpus dump / BEIR files                                        browser
          |                                                          | GET /search?q=
          v                                                          v
   [parser] -> Doc records                                     [API server]
          |                                                          |
          v                                                          v
   [analyser] <------------- shared analyser module ------------> [analyser]
          |                                                          |
          v                                                          v
   [segment builder]  (memory-bounded)                         [term dictionary lookup]
          |                                                          |
          v                                                          v
   [merger] -> index/  (dict, postings, positions, doclens)    [postings readers]
          |    docstore/                                             |
          |    manifest.json                                         v
          +------------- memory-mapped at startup -------------> [BM25 + top-k heap]
                                                                     |
                                                                     v
                                                              [snippet builder] -> JSON
```

Design principles:

- **Immutable indexes.** An index is built once and never modified. A rebuild writes a new directory; the server switches by restarting on the new one.
- **One analyser.** Index and query time import the same module, and the manifest stores its settings so mismatches are refused.
- **Measure first.** Every stage has a benchmark and a latency check before it counts as done.
- **Python to start, Rust where profiling says so.** The on-disk format is defined language-neutrally so a Rust reader can replace the Python one without rebuilding.

## 2. Data model

### 2.1 Document record

```
doc_id   : uint32   (dense, 0..N-1, assigned in input order)
ext_id   : string   (original id: BEIR id or Wikipedia page id)
title    : string
body     : string
url      : string
```

Dense internal `doc_id`s keep postings small (small gaps compress well) and let per-document arrays be plain arrays indexed by id.

### 2.2 Fields

Two indexed fields: `title` and `body`. Each has its own postings and document lengths, so a title boost (PRD R4) is a weight at query time, not a rebuild.

## 3. Text analysis

Pipeline, applied identically to documents and queries:

```
raw text -> NFKC normalise -> lowercase -> tokenise (split on non-alphanumeric)
         -> drop tokens longer than 64 chars -> [stop-word filter] -> [Porter stemmer] -> terms
```

- Stop-words and stemming are configurable. For BEIR reproduction, match the baseline's settings (Pyserini's default English analyser: Porter stemming, Lucene stop-word list).
- Token positions are counted **before** stop-word removal, so phrase queries keep correct gaps.
- Settings are written to `manifest.json` as an `analyser` block and hashed; the server compares the hash at startup.

## 4. On-disk index format

### 4.1 Directory layout

```
indexes/wiki-v1/
  manifest.json           # format version, analyser, stats, file checksums
  terms.dict              # sorted term dictionary
  postings.bin            # doc-id gaps + term frequencies, per term, per field
  positions.bin           # positions, per term occurrence
  doclens.bin             # uint32 per doc per field
  docstore/
    docs.bin              # zstd-compressed blocks of documents
    docs.idx              # doc_id -> (block, offset)
```

### 4.2 Term dictionary (`terms.dict`)

- Terms sorted bytewise, stored in blocks of 64 with front coding (shared prefix length + suffix).
- A small in-memory block index (first term of each block) is loaded at startup; lookup = binary search over block index, then linear scan in one block.
- Each entry: `term, field, doc_freq, postings_offset, postings_len, positions_offset, max_score`.
- `max_score` (the highest BM25 contribution of this term in any doc) is precomputed for WAND/MaxScore later.

### 4.3 Postings (`postings.bin`)

Per term and field, documents in increasing `doc_id` order, in blocks of 128:

```
block header: last_doc_id (uint32), byte_len (uint16)
block body:   doc_id gaps   (variable-byte encoded)
              term freqs    (variable-byte encoded)
```

- Block headers act as skip pointers: an AND query or WAND can jump over blocks whose `last_doc_id` is below the target.
- Upgrade path: replace variable-byte with bit-packing (e.g. PForDelta) in the Rust core; the block structure stays the same.

### 4.4 Positions (`positions.bin`)

Per posting, a count followed by position gaps, variable-byte encoded. Read only for phrase queries and snippets.

### 4.5 Document lengths and statistics

- `doclens.bin`: uint32 arrays per field, memory-mapped.
- `manifest.json` holds `num_docs`, `avg_len` per field, and term count. BM25 reads these once at startup.

### 4.6 Document store

Documents grouped into ~64 KB blocks, each compressed with zstd. `docs.idx` maps `doc_id` to block and offset. A snippet request decompresses one block; recently used blocks are kept in an LRU cache.

### 4.7 Manifest

```json
{
  "format_version": 1,
  "corpus": {"name": "enwiki-subset", "source": "...", "licence": "CC BY-SA", "sha256": "..."},
  "analyser": {"normalise": "NFKC", "stopwords": "lucene-en", "stemmer": "porter", "hash": "..."},
  "fields": ["title", "body"],
  "stats": {"num_docs": 0, "avg_len": {"title": 0.0, "body": 0.0}, "num_terms": 0},
  "build": {"seconds": 0, "peak_rss_mb": 0, "segments": 0},
  "files": {"postings.bin": {"bytes": 0, "sha256": "..."}}
}
```

## 5. Indexing pipeline

### 5.1 Stages

| Stage | Module | Output |
|-------|--------|--------|
| Parse | `ingest/wiki.py`, `ingest/beir.py` | Stream of document records |
| Analyse | `analysis/analyser.py` | Terms with positions per field |
| Buffer | `index/segment_writer.py` | In-memory hash map `term -> postings` until memory budget is hit |
| Flush | `index/segment_writer.py` | Sorted, compressed segment on disk |
| Merge | `index/merger.py` | Single final index (k-way merge of sorted segments by term) |
| Finalise | `index/finalise.py` | Compute `max_score`, doc lengths, manifest, checksums |

### 5.2 Memory bound

- The segment writer tracks an estimate of buffer size and flushes at a configurable budget (default 1.5 GB), keeping peak RSS under the 6 GB PRD limit on a 16 GB machine.
- The merge streams segments with one open cursor each; memory is proportional to the number of segments, not the corpus.
- Peak RSS is measured with `resource.getrusage` and recorded in the manifest.

### 5.3 Determinism

- Doc ids assigned in input order; segments merged by term then doc id; no hash-map iteration order leaks into output; fixed zstd level.
- Test: build twice, compare file checksums.

### 5.4 Wikipedia parsing

Stream the XML dump (`iterparse`, clearing elements as you go). Strip wiki markup with `mwparserfromhell`, or use a pre-extracted plain-text dump. Skip redirects, disambiguation pages and pages under a minimum length; log counts.

## 6. Query engine

### 6.1 Flow

```
query string
  -> parse: quoted phrases, plain terms, mode (or/and)
  -> analyse each part (same analyser)
  -> look up terms in dictionary (unknown terms dropped; if all unknown -> empty result)
  -> open postings cursors
  -> evaluate: OR (union), AND (intersection with skips), phrase (intersection + position check)
  -> score each candidate with BM25 (+ title boost)
  -> keep top k in a min-heap
  -> fetch documents, build snippets
  -> JSON response
```

### 6.2 BM25

```
score(d, q) = sum over terms t in q of
    idf(t) * tf(t,d) * (k1 + 1) / (tf(t,d) + k1 * (1 - b + b * len(d) / avg_len))

idf(t) = ln(1 + (N - df(t) + 0.5) / (df(t) + 0.5))      # Lucene variant
```

- Defaults `k1 = 0.9`, `b = 0.4`, matching common BEIR baselines.
- The IDF variant must match the baseline being reproduced; it is a config option, not hard-coded.
- Title boost: `score = body_score + w * title_score`, `w` configurable (default 0, so the benchmark baseline is unaffected).

### 6.3 Retrieval strategy

| Mode | Algorithm |
|------|-----------|
| OR | Document-at-a-time over all cursors; min-heap of size k |
| AND | Drive by the rarest term; skip other cursors forward using block headers |
| Phrase | AND intersection, then check positions for consecutive offsets (respecting removed stop-word gaps) |
| OR, optimised (stretch) | MaxScore or WAND using per-term `max_score` to skip documents that cannot enter the top k |

Ties broken by lower `doc_id`.

### 6.4 Snippets

1. Load the document body from the docstore.
2. Re-analyse it with positions mapped back to character offsets.
3. Slide a ~30-word window; score by number of distinct query terms, then total hits.
4. Return the best window with matched spans marked (`<mark>`), HTML-escaped.

### 6.5 Caching

- LRU cache of docstore blocks.
- Optional small LRU of query results keyed by normalised query + mode + k (useful on the demo; disabled for latency benchmarks).

## 7. Serving

### 7.1 Components

| Component | Tech | Role |
|-----------|------|------|
| API server | FastAPI + Uvicorn (Python phase); Axum (if Rust core serves directly) | HTTP endpoints, validation, rate limiting |
| Index reader | `index/reader.py`, later `core/` Rust crate | Memory-mapped dictionary, postings, doclens, docstore |
| Search page | Static HTML + JS | Query box, results, pagination, latency |
| Evaluation page | Static HTML, reads `results/*.json` | Benchmark and comparison tables |

### 7.2 Endpoints

| Method | Path | Notes |
|--------|------|-------|
| GET | `/search?q=&k=10&mode=or\|and&page=1` | Max 50 terms, max 512 chars, `k` ≤ 100 |
| GET | `/doc/{doc_id}` | Stored document |
| GET | `/health` | Status, index version, doc count |
| GET | `/stats` | Index size, median and p95 latency over a rolling window |

### 7.3 Startup

1. Read `manifest.json`; check `format_version` and analyser hash against the running code. Refuse to start on mismatch.
2. Verify file checksums (optional flag; slow on large indexes).
3. Memory-map files; load the term block index and BM25 statistics.

### 7.4 Concurrency

The index is read-only, so many workers can share the same memory-mapped files (the OS page cache is shared). Run several Uvicorn workers or, in Rust, a thread pool.

### 7.5 Operational limits

- Rate limit per IP (e.g. 30 requests/minute) on the public demo.
- Request timeout 2 s.
- Logs: timestamp, endpoint, status, latency, result count. **No query text.**

## 8. Python and Rust split

| Stage | Python | Rust |
|-------|--------|------|
| 1–3 | Everything | — |
| 4+ (if profiling shows need) | Ingestion, analyser, segment writer, API, evaluation | Postings decoding, scoring loop, top-k, phrase matching |

Integration options:

1. **PyO3 extension**: Rust crate compiled to a Python module; FastAPI calls `core.search(...)`. Simplest to adopt.
2. **Rust server**: Axum serves the API directly; Python remains only for building and evaluation.

Rule: move code to Rust only after a profile shows it dominates latency. The analyser must then exist in both languages and be tested for identical output.

## 9. Evaluation subsystem

```
eval/
  run_beir.py        # index BEIR corpus, run queries, write run file (TREC format)
  run_baseline.py    # same queries through Pyserini (Lucene) or Tantivy
  score.py           # nDCG@10, Recall@100 via ir_measures; bootstrap CIs
  latency.py         # fixed query set, warm cache, median/p95, cold-start time
  results/           # JSON outputs read by the evaluation page
```

- Run files use the standard TREC format, so the same scorer evaluates your engine and the baseline.
- Latency runs: fixed query sample, warm-up pass, then timed pass; record machine, Python/Rust version, index version.
- CI runs the quality check on the smallest BEIR dataset on every push and fails if nDCG@10 drops by more than 0.005.

## 10. Repository layout

```
search-engine/
  ingest/          wiki.py, beir.py
  analysis/        analyser.py, stopwords/, stemmer.py
  index/           segment_writer.py, merger.py, finalise.py, reader.py, codecs.py
  query/           parser.py, engine.py, bm25.py, snippets.py
  core/            Rust crate (stage 4+)
  api/             main.py, limits.py
  web/             index.html, eval.html, app.js
  eval/            run_beir.py, run_baseline.py, score.py, latency.py, results/
  tests/
  config/          wiki.yaml, beir-scifact.yaml
  indexes/         (gitignored)
  data/            (gitignored; download scripts only)
  DATA.md
  REPORT.md
  PRD-search-engine.md
  architecture-search-engine.md
  Dockerfile
```

## 11. Testing

| Test | Location | Proves |
|------|----------|--------|
| Analyser golden tests | `tests/test_analyser.py` | Fixed inputs give fixed tokens and positions |
| Codec round-trip (property-based) | `tests/test_codecs.py` | Encode then decode returns the input for random lists |
| BM25 hand values | `tests/test_bm25.py` | Matches hand-computed scores on a 5-doc corpus |
| Small-corpus brute force | `tests/test_engine.py` | Engine top-k equals brute-force scoring of every doc |
| Phrase correctness | `tests/test_phrase.py` | Every phrase hit contains the exact phrase |
| Determinism | `tests/test_build.py` | Two builds produce identical checksums |
| Manifest guard | `tests/test_startup.py` | Server refuses an index with a different analyser hash |
| Query robustness | `tests/test_api.py` | Edge-case queries return 200/400, never 500 |
| Rust parity (stage 4+) | `tests/test_parity.py` | Python and Rust return identical results on a query set |

## 12. Deployment

| Environment | Setup |
|-------------|-------|
| Development | MacBook Pro M1 Pro 16 GB; `make index-wiki`, `make serve` |
| CI | GitHub Actions: unit tests, small BEIR quality check |
| Demo | Docker image on a small cloud VM with local SSD; index built offline and uploaded, not built on the server |

Index size decides hosting cost: measure it at stage 5 and pick the Wikipedia subset size that fits the VM's disk and RAM.

## 13. Key decisions

| Decision | Reason | Alternative considered |
|----------|--------|------------------------|
| Immutable, rebuild-only index | Simplest correct design; no locking | Incremental updates: much harder, not needed |
| Separate eval and demo corpora | Benchmark needs relevance judgements; demo needs breadth | Eval on Wikipedia: no ground truth |
| Variable-byte first | Easy to implement and verify | Bit-packing: faster, deferred to Rust core |
| Blocks of 128 with headers | Enables skipping for AND and WAND | Flat lists: simpler, slower |
| Lucene-style BM25 IDF, k1 0.9, b 0.4 | Needed to reproduce published BEIR baselines | Textbook defaults: wouldn't match |
| Python first, Rust after profiling | Faster to write; optimise where measured | Rust from day one: slower start, harder to debug early |
| Analyser hash in manifest | Prevents silent index/query mismatch | Trust the config: common source of bad results |
