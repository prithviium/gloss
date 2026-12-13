# Data sources

## SciFact (BEIR test split)

| Part | Licence | Source |
|---|---|---|
| Claims and relevance annotations | CC BY 4.0 | [allenai/scifact LICENSE](https://github.com/allenai/scifact/blob/master/LICENSE.md) |
| Abstracts (`corpus.jsonl`), from S2ORC | ODC-By 1.0 | same file |

Both require attribution. The [BeIR/scifact card](https://huggingface.co/datasets/BeIR/scifact)
labels the repackaged set CC BY-SA 4.0, and the BEIR README says it does not vouch for licences.
We follow the upstream licence above.

Citation: Wadden et al., "Fact or Fiction: Verifying Scientific Claims", EMNLP 2020.

Download: `python -m ingest.download_beir` (BEIR zip, md5 checked) into `data/beir/`, which is not committed.

## Evaluation

| Script | Does |
|---|---|
| `python -m eval.run_beir` | Ranks the test queries with our engine, prints nDCG@10 and Recall@100 |
| `python -m eval.run_baseline` | Same with Pyserini BM25; needs Java 21 and `pip install pyserini==2.5.0` (Python 3.12) |
| `python -m eval.score RUN_FILE` | Scores a TREC run file |
| `python -m eval.measure_index DUMP DIR` | Builds a Wikipedia index and records size, time, memory and compression in `eval/results/index.json` |
| `python -m eval.summarise` | Writes `eval/results/summary.json` from the two runs, plus latency and index figures if measured |

## SciFact results (300 test queries, 5,183 documents, measured 2026-12-13)

| Run | nDCG@10 | Recall@100 |
|---|---|---|
| Pyserini 2.5.0 BM25 (baseline) | 0.6789 | 0.9253 |
| Our engine (in-memory) | 0.6759 | 0.9287 |

Baseline: Java 21 (Temurin), prebuilt index `beir-v1.0.0-scifact.flat` (title and text in one field),
Lucene English analyser (Porter stemmer, Lucene stop set), k1=0.9, b=0.4, top 100.
Ours: k1=0.9, b=0.4, title weight 0, body = title + " " + text, Lucene stop set, Porter.
Both scored with `ir_measures` (trec_eval).

## Simple English Wikipedia (demo corpus)

| Source | Dump date | Downloaded | Licence |
|---|---|---|---|
| `https://dumps.wikimedia.org/simplewiki/20261201/simplewiki-20261201-pages-articles.xml.bz2` | 2026-12-01 | 2026-12-13, sha1 checked | [CC BY-SA 4.0](https://creativecommons.org/licenses/by-sa/4.0/) |

Attribution: each result links to its article, and the pages credit Wikipedia. Not committed.

```sh
python -m ingest.wiki data/simplewiki/simplewiki-20261201-pages-articles.xml.bz2 indexes/simplewiki
GLOSS_INDEX=indexes/simplewiki uvicorn api.main:app --no-access-log
```
