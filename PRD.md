# PRD: Search Engine From Scratch

Status: Draft v2
Owner: Prithvi
Audience: the builder (you) and Claude Code
Type: Systems and information-retrieval project

---

## 1. Summary

A full-text search engine built from scratch: its own document parser, inverted index, compression, BM25 ranking, query server and search page.

It runs on two corpora with separate jobs:

- **Evaluation corpus:** a public benchmark that ships with relevance judgements. This is where correctness and quality are measured.
- **Demo corpus:** a subset of English Wikipedia. This is what people search on the live demo.

Both go through the same code. If the engine reproduces published BM25 scores on the benchmark, the demo runs on a ranking you have shown to be correct.

The project is judged on correctness, speed and honest measurement, not on beating existing search engines.

## 2. Why it is worth building

- One project covers parsing, data structures, compression, ranking maths, performance work, APIs and evaluation.
- Most student search engines are never measured. This one reproduces a known baseline, so its results can be checked.
- Each later improvement (compression, faster top-k, title boosts) gets a before-and-after number. That gives you something concrete to discuss in an interview.

## 3. Users

| User | Need |
|------|------|
| The builder (primary) | Learn information retrieval and systems engineering end to end |
| Reviewers (recruiters, judges, professors) | A working demo plus evidence of correctness and speed |
| Other learners | A readable implementation with measured results |

**Not users in v1:** the general public looking for a Google alternative.

## 4. Goals

1. Index each corpus into a compressed, on-disk inverted index.
2. Rank with BM25 and reproduce a published BM25 baseline on the benchmark.
3. Median query latency under 100 ms on the demo corpus, measured on the development machine (MacBook Pro M1 Pro, 16 GB).
4. Support phrase queries, AND mode and highlighted snippets.
5. Compare quality and speed against an existing engine on the same data, and report the results honestly.
6. Ship a public search page and an evaluation page.

## 5. Non-goals (v1)

- No web crawler. Both corpora come from downloadable files.
- No accounts, personalisation, query logs or ads.
- No neural or machine-learned ranking (stretch only).
- No indexing spread across several machines.
- No index updates while serving. The index is rebuilt offline.

## 6. Corpora and benchmark

| Role | Choice (to confirm) | Why |
|------|---------------------|-----|
| Evaluation | One small BEIR dataset to start (for example SciFact or NFCorpus), then a larger one | Each comes with its own corpus, queries and relevance judgements, and has published BM25 scores to compare against |
| Demo | English Wikipedia dump, 100k–1M articles | Open licence, needs no crawling, and is large enough to make speed a real problem |

Before downloading, confirm each dataset's licence and record it in `DATA.md`. Wikipedia text is CC BY-SA and the demo must credit it. BEIR datasets each have their own terms.

## 7. User stories

- As a reviewer, I want to type a query and see ranked results with highlighted snippets in well under a second.
- As a reviewer, I want to search an exact phrase in quotes and get only pages that contain it.
- As a reviewer, I want an evaluation page that shows nDCG and recall against a known baseline and an existing engine.
- As the builder, I want one command that rebuilds the index and reruns the evaluation, so I can see whether a change helped.

## 8. Functional requirements

### 8.1 Ingestion

| ID | Requirement |
|----|-------------|
| C1 | Download scripts for each corpus. `DATA.md` records source, version, date and licence. |
| C2 | A parser turns each corpus into a common record: `doc_id, title, body, url`. Markup is stripped. |
| C3 | Wikipedia: skip redirects, disambiguation and empty pages, and log how many were skipped. |
| C4 | The document store is compact, on disk, and gives random access by `doc_id` (used for snippets). |
| C5 | Keep the attribution data the licence requires. |

### 8.2 Text analysis

| ID | Requirement |
|----|-------------|
| T1 | Unicode normalisation (NFKC), lowercasing, and tokenising on non-alphanumeric boundaries. |
| T2 | Configurable stop-word removal and Porter stemming. |
| T3 | Index time and query time use one analyser module. A test proves they produce identical tokens. |
| T4 | The analyser settings are saved with the index, and the server refuses an index built with different settings. |

### 8.3 Index

| ID | Requirement |
|----|-------------|
| I1 | The inverted index maps each term to its postings: `doc_id`, term frequency and positions. |
| I2 | Stores per-document lengths, the document count and the average document length. |
| I3 | Built in memory-bounded segments, then merged. Peak build memory stays under 6 GB (the machine has 16 GB). |
| I4 | Postings are compressed: `doc_id`s are stored as gaps between them, then encoded as variable-length bytes. Positions are compressed the same way. Report index size before and after. |
| I5 | Lookups go through a sorted on-disk term dictionary. The index is memory-mapped, so the server starts in seconds. |
| I6 | Same input and settings produce a byte-identical index. |
| I7 | An index manifest records format version, analyser settings, corpus hash and statistics. |

### 8.4 Ranking and retrieval

| ID | Requirement |
|----|-------------|
| R1 | BM25 with configurable `k1` (default 0.9) and `b` (default 0.4), the values commonly used for BEIR baselines. Use the same IDF formula as the baseline you reproduce. |
| R2 | Document-at-a-time scoring with a size-k min-heap for top-k (k ≤ 100). |
| R3 | Stretch: skip the scoring of documents that cannot reach the top k (WAND or MaxScore). Report the speed-up and confirm the results are unchanged. |
| R4 | Optional title boost: title and body are indexed as separate fields with a configurable weight. |
| R5 | Ties are broken deterministically by `doc_id`. |

### 8.5 Queries

| ID | Requirement |
|----|-------------|
| Q1 | Free-text queries return documents matching any term (OR), ranked by BM25. |
| Q2 | Quoted phrases match only exact sequences, checked using the stored positions. |
| Q3 | AND mode returns only documents containing every term. |
| Q4 | Snippets show the best matching window of about 30 words, with query terms highlighted. |
| Q5 | Empty, very long (over 50 terms), unknown-term and odd-Unicode queries return a clean result or error, never a crash. |

### 8.6 API

| ID | Requirement |
|----|-------------|
| A1 | `GET /search?q=&k=10&mode=or\|and&corpus=wiki` returns `doc_id, title, url, score, snippet` and the query time. |
| A2 | `GET /doc/{id}` returns the stored document. |
| A3 | `GET /health` returns status, index version and document count. |
| A4 | `GET /stats` returns index size, plus median and 95th-percentile latency over recent queries. |
| A5 | Rate limit per IP on the public demo. Logs record latency and status only, not query text. |

### 8.7 Web pages

| ID | Requirement |
|----|-------------|
| W1 | Search page: query box, results with snippets, query time, pagination. |
| W2 | Evaluation page: benchmark scores, the comparison table, and index size and build time. |
| W3 | Footer with Wikipedia attribution and a licence link. |

### 8.8 Evaluation

| ID | Requirement |
|----|-------------|
| V1 | Index the benchmark's own corpus and run its test queries. |
| V2 | Report nDCG@10 and Recall@100, with the exact `k1`, `b` and analyser settings used. |
| V3 | Reproduce the published BM25 score for the dataset to within ±0.01 nDCG@10. If it doesn't match, stop and find the cause before building further. |
| V4 | Run the same queries through an existing engine (Lucene via Pyserini or Elasticsearch, or Tantivy), and compare quality, median latency and 95th-percentile latency. |
| V5 | Report index size, build time and peak memory for both corpora. |
| V6 | `REPORT.md` gives each improvement's measured effect, including changes that made no difference. |

## 9. Architecture overview

```
OFFLINE
  dump/benchmark -> parser -> analyser -> segment builder -> merge -> compressed index + doc store
                                                                       |
ONLINE                                                                 v (memory-mapped)
  browser -> API server -> analyser -> term dictionary -> postings -> BM25 + top-k heap
                                                                       -> snippet builder -> JSON
```

| Part | Suggested tool |
|------|----------------|
| First version (stages 1–3) | Python, for speed of writing |
| Performance core (stage 4+) | Rust (or Go) for the index reader and scorer, called from Python or served directly |
| API | FastAPI, or Axum if the core is in Rust |
| Frontend | Plain HTML and JavaScript |
| Evaluation | `ir_measures` or `pytrec_eval` |
| Baseline engine | Pyserini (Lucene) is the simplest route to published BEIR BM25 numbers |
| Hosting | A small cloud VM with the index on local SSD |

A detailed `architecture.md` will follow this PRD.

## 10. Success criteria

The first release is complete when all of these hold:

- nDCG@10 on the chosen BEIR dataset is within ±0.01 of the published or Pyserini BM25 baseline.
- Median query latency is under 100 ms on the Wikipedia demo index, with the 95th percentile reported.
- Compression shrinks the postings by a stated, measured ratio, and decompression is verified to be lossless.
- Phrase-query tests pass, and every result contains the exact phrase.
- Two index builds from the same input produce identical files.
- The demo is live, with attribution, and the evaluation page shows real numbers.

Beating BM25 is a stretch goal, not a requirement.

## 11. Risks

| Risk | Handling |
|------|----------|
| BM25 doesn't match the baseline | Check the tokenisation, IDF variant, `k1`/`b` and document-length calculation against the baseline's settings first. Don't move to the next stage until it matches. |
| Python is too slow | Profile first, then move only the scoring and postings decoding to Rust |
| Index build runs out of memory on 16 GB | Segment-based build with a memory budget per segment |
| Licence problems | Read the licences before downloading and keep `DATA.md` current |
| Scope creep (crawler, ML ranking) | Kept out of scope until the report is written |
| Existing engine is much faster | Report it and explain why. That is a legitimate result. |
| Public demo is abused | Rate limiting, a cap on query length, no query-text logging |

## 12. Build stages

Each stage ends with something you can run and measure.

1. **Toy engine:** 5,000 documents, in-memory index, BM25, a command-line search. Check BM25 by hand on a tiny corpus.
2. **Evaluation harness:** load the BEIR dataset, index it, compute nDCG@10 and match the baseline. The most important stage.
3. **On-disk index:** segments, merge, term dictionary, memory-mapping, manifest.
4. **Speed:** compression, heap top-k, profiling, Rust core if needed. Measure each change.
5. **Demo corpus:** Wikipedia parser and full build, recording build time and memory.
6. **Query features:** phrases, AND mode, snippets, title boost. Measure each one on the benchmark.
7. **Comparison:** the existing engine on the same data, and a comparison table.
8. **API, pages, deployment:** search page, evaluation page, rate limiting, public demo.
9. **Stretch:** WAND/MaxScore, a crawler for a niche corpus, a learned reranker, spelling suggestions.

## 13. Testing

| Test | Proves |
|------|--------|
| Analyser equality | Index-time and query-time tokens are identical |
| BM25 unit | Scores match hand-computed values on a 5-document corpus |
| Postings round-trip | Compression followed by decompression returns the original data |
| Phrase correctness | Every phrase result contains the exact phrase |
| WAND equivalence (stretch) | WAND gives the same top-k as exhaustive scoring |
| Determinism | Two builds produce identical files |
| Query robustness | Edge-case queries never crash |
| Quality regression | nDCG@10 doesn't drop after a change (run in CI on the small dataset) |
| Latency regression | Median latency on a fixed query set stays under budget |

## 14. Open questions

1. Which BEIR dataset first? Pick a small one that fits on a laptop and has a licence that allows your use.
2. Do you stay in Python, or plan the Rust core from stage 4?
3. Is this a portfolio piece, or a product for a specific group of users? A product needs a niche corpus with real users, which adds crawling and permission work.
4. Do you have a hosting budget for the demo, or will it run on a free tier with a smaller Wikipedia subset?

## 15. Out of scope for this document

Monetisation, hosting costs and marketing. These come after the evaluation report exists.
