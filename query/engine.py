"""Document-at-a-time BM25 over any IndexReader."""

import heapq
import unicodedata
from collections import Counter
from itertools import groupby
from operator import itemgetter
from time import perf_counter
from typing import Callable

from analysis.analyser import analyse
from contracts import IndexReader
from query.bm25 import idf, tf_weight
from query.parser import parse

MAX_CHARS = 512
MAX_TERMS = 50
MAX_K = 100


class Engine:
    def __init__(self, reader: IndexReader, k1: float = 0.9, b: float = 0.4,
                 title_weight: float = 0.0,
                 snippet: Callable[[str, set[str]], str] | None = None):
        """snippet(body, terms) must return HTML-escaped text; without it snippets are empty."""
        self.reader, self.k1, self.b = reader, k1, b
        self.weights = {"body": 1.0, "title": title_weight} if title_weight else {"body": 1.0}
        self.snippet = snippet or (lambda body, terms: "")

    def rank(self, text: str, k: int = 100) -> list[tuple[int, float]]:
        """Plain bag of words for evaluation: no quotes, no AND, no length limits."""
        counts = Counter(t.term for t in analyse(text) if not t.stop)
        return self._top(self._streams(counts), k, required=0)[0]

    def search(self, query: str, k: int = 10, mode: str = "or", page: int = 1) -> dict:
        """The response in TASKS.md. Raises ValueError for a bad or over-long request."""
        start = perf_counter()
        if mode not in ("or", "and"):
            raise ValueError("mode must be 'or' or 'and'")
        if not 1 <= k <= MAX_K or page < 1:
            raise ValueError(f"k must be 1 to {MAX_K} and page at least 1")
        if len(query) > MAX_CHARS:
            raise ValueError(f"Queries are limited to {MAX_CHARS} characters.")
        parsed = parse(unicodedata.normalize("NFKC", query), mode)
        text = parsed.text
        tokens = analyse(text)
        if len(tokens) > MAX_TERMS:
            raise ValueError(f"Queries are limited to {MAX_TERMS} words.")
        counts = Counter(t.term for t in tokens if not t.stop)
        analysed = perf_counter()

        terms = {}
        for t in tokens:
            word = text[t.start:t.end].lower()
            terms.setdefault(word, {
                "word": word, "term": t.term, "ignored": t.stop,
                "df": 0 if t.stop else self.reader.df(t.term, "body")})
        streams = self._streams(counts)
        # Each phrase as [(term, offset)]; removed stop words leave gaps in the offsets.
        phrases = []
        for phrase in parsed.phrases:
            found = [t for t in analyse(phrase) if not t.stop]
            phrases.append([(t.term, t.position - found[0].position) for t in found])
        checked = [0] * len(phrases)
        looked_up = perf_counter()

        required = len(counts) if parsed.mode == "and" else 0
        hits, total = self._top(streams, page * k, required, phrases, checked)
        scored = perf_counter()

        results = []
        for doc_id, score in hits[(page - 1) * k:]:
            doc = self.reader.doc(doc_id)
            results.append({"doc_id": doc_id, "title": doc.title, "url": doc.url,
                            "score": score, "snippet": self.snippet(doc.body, set(counts))})
        end = perf_counter()

        marks = {"analyse": (start, analysed), "lookup": (analysed, looked_up),
                 "score": (looked_up, scored), "snippets": (scored, end), "total": (start, end)}
        return {"mode": parsed.mode, "page": page, "total": total,
                "terms": list(terms.values()),
                "phrases": [{"text": p, "checked_docs": n}
                            for p, n in zip(parsed.phrases, checked)],
                "timings_ms": {name: (b - a) * 1000 for name, (a, b) in marks.items()},
                "results": results}

    def _streams(self, counts: Counter) -> list:
        """One (doc_id, field, term, score, positions) stream per term and field that occurs."""
        streams = []
        for field, weight in self.weights.items():
            for term, qtf in counts.items():  # a repeated query word counts again
                df = self.reader.df(term, field)
                if df:
                    boost = weight * qtf * idf(self.reader.num_docs, df)
                    streams.append(self._stream(term, field, boost))
        return streams

    def _stream(self, term: str, field: str, boost: float):
        avg = self.reader.avg_len(field)
        for doc_id, tf, positions in self.reader.postings(term, field):
            length = self.reader.doc_len(doc_id, field)
            score = boost * tf_weight(tf, length, avg, self.k1, self.b)
            yield doc_id, field, term, score, positions

    def _top(self, streams: list, n: int, required: int, phrases=(), checked=()):
        """Best n (doc_id, score), ties to the lower doc_id, and the number of matches."""
        total = 0

        def matches():
            nonlocal total
            merged = heapq.merge(*streams, key=itemgetter(0))
            for doc_id, group in groupby(merged, key=itemgetter(0)):
                group = list(group)
                if required and len({hit[2] for hit in group}) < required:
                    continue
                if phrases and not self._has_phrases(group, phrases, checked):
                    continue
                total += 1
                yield doc_id, sum(hit[3] for hit in group)

        best = heapq.nsmallest(n, matches(), key=lambda hit: (-hit[1], hit[0]))  # size-n heap
        return best, total

    def _has_phrases(self, group: list, phrases: list, checked: list) -> bool:
        """Every phrase occurs in some field of this document; counts the position checks."""
        positions = {(field, term): found for _, field, term, _, found in group}
        for i, phrase in enumerate(phrases):
            if not phrase:  # only stop words: nothing to check
                continue
            fields = [f for f in self.weights if all((f, term) in positions for term, _ in phrase)]
            if not fields:
                return False
            checked[i] += 1
            if not any(self._in_field(positions, f, phrase) for f in fields):
                return False
        return True

    @staticmethod
    def _in_field(positions: dict, field: str, phrase: list) -> bool:
        first, *rest = phrase
        later = [(set(positions[field, term]), offset) for term, offset in rest]
        return any(all(start + offset in found for found, offset in later)
                   for start in positions[field, first[0]])
