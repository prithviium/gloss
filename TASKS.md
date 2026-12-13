# Task assignments

Specs: `PRD.md`, `Architecture.md`, `Design.md` (the docs refer to each other by older, longer names).
Decided: Python first; SciFact is the first benchmark.

## Two teams

- **PRD team** (Prithvi's four agents, W1–W4): product features.
- **Architecture team** (Prithvi's collaborator and their agents): index storage.

Never edit the other team's files.

| Architecture team owns | Covers |
|---|---|
| `index/`, `core/`, `Architecture.md`, `tests/test_codecs.py`, `test_build.py`, `test_startup.py`, `test_parity.py` | On-disk format, compression, segments and merge, term dictionary, document store, manifest, later the Rust core |

## Fixes to the specs (these override the three docs)

1. **Routes.** The API lives under `/api`: `/api/search`, `/api/doc/{id}`, `/api/health`, `/api/stats`. `/`, `/search?q=`, `/doc/{id}` and `/how-it-was-measured` are web pages. (W4)
2. **`AND` in queries.** An uppercase `AND` outside quotes switches the query to all-words mode and is not searched as a word. The response `mode` is then `and`. Lowercase `and` stays an ordinary stop word. (W1; W4 shows "All words" as selected)
3. **Dark-mode Search button.** Its text is `#14171E`, not white, on `#8FA6FF`. Light mode keeps white text. (W4)
4. **Exact phrases** (PRD Q2 and §10 win over Architecture §6.3). A quoted phrase matches the same words in the same order after NFKC and lowercasing, punctuation ignored. No stemming, and stop words count. (W1)

## PRD team

| Worker | Session | Owns | PRD stages |
|---|---|---|---|
| W1 Ranking core (critical path) | gloss-2a | `analysis/`, `query/parser.py`, `engine.py`, `bm25.py`, `memory_index.py`, `cli.py`; `tests/test_analyser.py`, `test_bm25.py`, `test_engine.py`, `test_phrase.py` | 1, 2, 6 |
| W2 Data and evaluation | gloss-5c | `ingest/beir.py`, download scripts, `DATA.md`, `eval/run_beir.py`, `run_baseline.py`, `score.py`, `eval/results/summary.json`, `tests/test_eval.py`, CI workflow | 2 |
| W3 Demo data, snippets, speed | gloss-ce | `ingest/wiki.py`, `query/snippets.py`, `eval/latency.py`, `tests/test_wiki.py`, `test_snippets.py` | 5, 6, 7 |
| W4 API and web | gloss-bb | `api/`, `web/`, rate limit, `tests/test_api.py`, `Dockerfile` | 8 |

Manager: `contracts.py`, `pyproject.toml`, `.gitignore`, `TASKS.md`, reviews, merges, the stage-2 gate, `REPORT.md`.

Each worker uses its own worktree and branch under `.worktrees/`. Commit there; never push. Need a change in a file you don't own? Ask the manager.

## Order

1. W1 analyser, BM25 and in-memory engine. W2 SciFact loader and Pyserini baseline number.
2. Alongside: W3 snippets and Wikipedia parser. W4 API and pages against a stub engine.
3. **Gate:** our nDCG@10 on SciFact is within ±0.01 of the baseline. Until then, the on-disk reader is not wired into the engine and no speed or Rust work starts.
4. After the gate: on-disk index, full Wikipedia build, comparison, deploy.

**Gate passed** (SciFact test, k1 0.9, b 0.4): nDCG@10 0.6759 vs Pyserini 0.6789; Recall@100 0.9287 vs 0.9253.

## Shared interfaces

The types are in `contracts.py`. Changes need both teams to agree.

- **Document:** `doc_id` is dense, from 0, in input order. For BEIR, `body` = title + " " + text, so the baseline run (title weight 0) still sees titles.
- **Analyser** (W1): `analysis.analyser.analyse(text) -> list[Token]` and `analysis.analyser.settings() -> dict`. The architecture team calls both and stores a hash of `settings()` in the manifest.
- **Index reader:** `contracts.IndexReader`. W1's in-memory index and the on-disk reader both implement it.
- **Index entry points** (architecture team): `index.build(documents, out_dir)` and `index.open_index(path) -> IndexReader`.
- **Run files:** TREC format, ids are `ext_id`.

**Search response** (W1 returns, W4 serves; includes what the query trace in `Design.md` §4.2 needs):

```json
{
  "mode": "or", "page": 1, "total": 0,
  "terms": [{"word": "black", "term": "black", "df": 0, "ignored": false}],
  "phrases": [{"text": "black hole", "checked_docs": 0}],
  "timings_ms": {"analyse": 0, "lookup": 0, "score": 0, "snippets": 0, "total": 0},
  "results": [{"doc_id": 0, "title": "", "url": "", "score": 0, "snippet": ""}]
}
```

`snippet` is HTML-escaped with `<mark>` around matches.
