# Gloss

A full-text search engine built from scratch in Python: its own analyser, inverted index, compression, BM25 ranking, HTTP API and search page. It searches Simple English Wikipedia, and its ranking is checked against Lucene on a public benchmark.

## Results

**Ranking quality** on BEIR SciFact (300 test queries, 5,183 documents, k1=0.9, b=0.4):

| Engine | nDCG@10 | Recall@100 |
|---|---|---|
| Gloss | 0.6759 | 0.9287 |
| Lucene (Pyserini 2.5.0) | 0.6789 | 0.9253 |

**Speed** on the same corpus (top 10). Lucene is about 6 times faster:

| Engine | Median | 95th percentile |
|---|---|---|
| Gloss (in memory) | 4.0 ms | 8.5 ms |
| Lucene | 0.64 ms | 0.95 ms |

**At Wikipedia scale** (216,530 articles, on an arm64 Mac):

| Measure | Value |
|---|---|
| Time to build the index | 4 min 19 s |
| Peak memory while building | 575 MB |
| Index size on disk | 266 MB |
| Postings and positions, compressed | 124 MB (311 MB at 4 bytes per number) |
| Search time, 100 queries | median 19 ms, 95th percentile 92 ms |

How these were measured is in [DATA.md](DATA.md). The raw numbers are in [eval/results](eval/results).

## Try it

Needs Python 3.11 or newer.

```bash
python3 -m venv .venv && source .venv/bin/activate
pip install fastapi uvicorn zstandard
uvicorn api.main:app --no-access-log
```

Open http://127.0.0.1:8000. Without an index, it searches four sample articles.

From the command line:

```bash
python -m query.cli "black hole"
```

### Search Wikipedia

Download [the 2026-12-01 Simple English Wikipedia dump](https://dumps.wikimedia.org/simplewiki/20261201/simplewiki-20261201-pages-articles.xml.bz2) (Wikimedia removes old dumps, so you may need a newer one), then:

```bash
python -m ingest.wiki simplewiki-20261201-pages-articles.xml.bz2 indexes/simplewiki
```

```bash
GLOSS_INDEX=indexes/simplewiki uvicorn api.main:app --no-access-log
```

## How it works

```
build:  dump -> parser -> analyser -> segments -> merge -> index on disk
serve:  query -> analyser -> postings -> BM25, top k -> snippets -> JSON
```

| Folder | What is in it |
|---|---|
| `analysis/` | Tokeniser, stop words and Porter stemmer, shared by indexing and search |
| `index/` | Segment builder, merger, compression and reader ([format](index/FORMAT.md)) |
| `query/` | Query parser, BM25, phrase matching and snippets |
| `ingest/` | Readers for Wikipedia dumps and BEIR datasets |
| `api/`, `web/` | FastAPI server, rate limiting and the search page |
| `eval/` | Quality, speed and index size measurements |

Quoted phrases work, and `mode=and` requires every word. The server never logs query text.

The design is described in [Architecture.md](Architecture.md).

## Tests

```bash
pip install pytest httpx
pytest
```

To reproduce the quality score:

```bash
pip install ir_measures
python -m ingest.download_beir
python -m eval.run_beir
```

GitHub Actions runs this on every push and fails if nDCG@10 drops below 0.6689.

## Data

- Wikipedia text is [CC BY-SA 4.0](https://creativecommons.org/licenses/by-sa/4.0/). Results link back to their articles.
- SciFact claims are CC BY 4.0 and abstracts are ODC-By 1.0 (Wadden et al., "Fact or Fiction: Verifying Scientific Claims", EMNLP 2020).
