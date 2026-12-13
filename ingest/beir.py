"""Load a BEIR dataset folder: corpus.jsonl, queries.jsonl, qrels/<split>.tsv."""

import json
from pathlib import Path

from contracts import Document


def _jsonl(path: Path):
    with path.open(encoding="utf-8") as lines:
        for line in lines:
            yield json.loads(line)


def load_documents(folder: Path) -> list[Document]:
    return [
        # body includes the title so a body-only baseline still sees it
        Document(i, row["_id"], row["title"], row["title"] + " " + row["text"], "")
        for i, row in enumerate(_jsonl(folder / "corpus.jsonl"))
    ]


def load_qrels(folder: Path, split: str = "test") -> dict[str, dict[str, int]]:
    qrels: dict[str, dict[str, int]] = {}
    with (folder / "qrels" / f"{split}.tsv").open(encoding="utf-8") as lines:
        next(lines)  # header
        for line in lines:
            query_id, doc_id, relevance = line.rstrip("\n").split("\t")
            qrels.setdefault(query_id, {})[doc_id] = int(relevance)
    return qrels


def load_queries(folder: Path, split: str = "test") -> dict[str, str]:
    """Only the queries judged in this split; queries.jsonl holds all splits."""
    judged = load_qrels(folder, split)
    return {
        row["_id"]: row["text"]
        for row in _jsonl(folder / "queries.jsonl")
        if row["_id"] in judged
    }
