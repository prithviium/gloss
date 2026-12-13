"""python -m query.cli "black hole" [--docs corpus.jsonl]"""

import argparse
import html
import json

from contracts import Document
from query.engine import Engine
from query.memory_index import MemoryIndex
from query.snippets import snippet

SAMPLE = [
    ("Black hole", "A black hole is a region of spacetime where gravity stops light escaping."),
    ("Neutron star", "A neutron star is the collapsed core of a massive supergiant star."),
    ("Monsoon", "A monsoon is a seasonal reversal of wind bringing heavy rain."),
    ("Aquaculture", "Aquaculture is the farming of fish, shellfish and aquatic plants."),
]


def load(path: str | None):
    """JSONL with title, text (or body) and optional _id and url; no path gives the sample."""
    if path is None:
        rows = [{"title": t, "text": x} for t, x in SAMPLE]
    else:
        with open(path, encoding="utf-8") as f:
            rows = [json.loads(line) for line in f if line.strip()]
    for i, row in enumerate(rows):
        title = row.get("title", "")
        body = row["body"] if "body" in row else f"{title} {row['text']}".strip()
        yield Document(i, str(row.get("_id", i)), title, body, row.get("url", ""))


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description="Search a corpus in memory.")
    parser.add_argument("query")
    parser.add_argument("--docs", help="JSONL corpus (default: a four-document sample)")
    parser.add_argument("-k", type=int, default=10)
    parser.add_argument("--mode", choices=("or", "and"), default="or")
    args = parser.parse_args(argv)
    try:
        response = Engine(MemoryIndex(load(args.docs)), snippet=snippet).search(args.query, args.k, args.mode)
    except ValueError as error:
        parser.error(str(error))
    print(f"{response['total']} matching, {response['timings_ms']['total']:.2f} ms")
    for n, hit in enumerate(response["results"], 1):
        print(f"{n:>3}. {hit['score']:.4f}  [{hit['doc_id']}] {hit['title']}")
        marked = hit["snippet"].replace("<mark>", "[").replace("</mark>", "]")
        print(f"     {html.unescape(marked)}")


if __name__ == "__main__":
    main()
