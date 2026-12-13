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
