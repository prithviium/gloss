"""Document-at-a-time BM25 over any IndexReader."""

import heapq
import re
import unicodedata
from collections import Counter
from itertools import groupby
from operator import itemgetter
from time import perf_counter
from typing import Callable

from analysis.analyser import analyse, words
from contracts import IndexReader
from query.bm25 import idf, tf_weight
from query.parser import parse

MAX_CHARS = 512
MAX_TERMS = 50
MAX_K = 100


def _normalised(text: str) -> str:
    """NFKC and lowercase. Both sides of a phrase test go through this before words()."""
    # One sigma, and no combining dot: lowercasing "Σ" or "İ" must not depend on context.
    return unicodedata.normalize("NFKC", text).lower().replace("ς", "σ").replace("\u0307", "")


def _exact(phrase: str) -> Callable[[str], bool] | None:
    """A test on _normalised() text for exactly the phrase's words; None if it has none."""
    found = words(_normalised(phrase))
    if not found:
        return None
    # Loose: ignores where words begin and end, so it can only let too much through.
    loose = re.compile(r"[\W_]+".join(re.escape(w).replace("'", "['’]") for w in found))
    spaced = f" {' '.join(found)} "

    def contains(text: str) -> bool:
        hit = loose.search(text)
        while hit:
            # No word crosses white space, so this slice splits into words as the whole text does.
            start, end = hit.span()
            while start and not text[start - 1].isspace():
                start -= 1
            while end < len(text) and not text[end].isspace():
                end += 1
            if spaced in f" {' '.join(words(text[start:end]))} ":
                return True
            hit = loose.search(text, hit.start() + 1)
        return False

    return contains


class Engine:
    def __init__(self, reader: IndexReader, k1: float = 0.9, b: float = 0.4,
                 title_weight: float = 0.0,
                 snippet: Callable[..., str] | None = None):
        """snippet(body, terms) must return HTML-escaped text; without it snippets are empty.

        For a query with quoted phrases it is called as snippet(body, terms, phrases).
        """
        self.reader, self.k1, self.b = reader, k1, b
        self.weights = {"body": 1.0, "title": title_weight} if title_weight else {"body": 1.0}
        self.snippet = snippet or (lambda *_: "")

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
        # Each phrase as (_exact(), [(term, offset)]); removed stop words leave offset gaps.
        phrases = []
        for phrase in parsed.phrases:
            found = [t for t in analyse(phrase) if not t.stop]
            offsets = [(t.term, t.position - found[0].position) for t in found]
            phrases.append((_exact(phrase), offsets))
        checked = [0] * len(phrases)
        looked_up = perf_counter()

        required = len(counts) if parsed.mode == "and" else 0
        # Stop words are not indexed: if only they can narrow the candidates, read every document.
        stop_only = [exact for exact, offsets in phrases if exact and not offsets]
        if stop_only and not required and not any(offsets for _, offsets in phrases):
            streams.append(self._containing(stop_only[0]))
        hits, total = self._top(streams, page * k, required, phrases, checked)
        scored = perf_counter()

        results = []
        quoted = (list(parsed.phrases),) if parsed.phrases else ()
        for doc_id, score in hits[(page - 1) * k:]:
            doc = self.reader.doc(doc_id)
            results.append({"doc_id": doc_id, "title": doc.title, "url": doc.url,
                            "score": score,
                            "snippet": self.snippet(doc.body, set(counts), *quoted)})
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

    def _containing(self, exact: Callable[[str], bool]):
        """A zero-score stream of the documents that contain the phrase."""
        # shortcut: linear in corpus size; index stop words (or word pairs) before the
        # Wikipedia build if phrases made only of stop words must stay within latency.
        for doc_id in range(self.reader.num_docs):
            doc = self.reader.doc(doc_id)
            if any(exact(_normalised(getattr(doc, f))) for f in self.weights):
                yield doc_id, None, None, 0.0, ()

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
                if phrases and not self._has_phrases(doc_id, group, phrases, checked):
                    continue
                total += 1
                yield doc_id, sum(hit[3] for hit in group)

        best = heapq.nsmallest(n, matches(), key=lambda hit: (-hit[1], hit[0]))  # size-n heap
        return best, total

    def _has_phrases(self, doc_id: int, group: list, phrases: list, checked: list) -> bool:
        """Every phrase occurs, word for word, in some searched field of this document.

        Positions narrow the candidates cheaply; the document text then decides.
        """
        positions = {(field, term): found for _, field, term, _, found in group}
        texts = {}
        for i, (exact, phrase) in enumerate(phrases):
            if not exact:  # punctuation only: nothing to check
                continue
            fields = [f for f in self.weights if all((f, term) in positions for term, _ in phrase)]
            if not fields:
                return False
            checked[i] += 1
            if phrase:  # empty for an all-stop-word phrase, which only the text can check
                fields = [f for f in fields if self._in_field(positions, f, phrase)]
            for field in fields:
                if field not in texts:
                    texts[field] = _normalised(getattr(self.reader.doc(doc_id), field))
            if not any(exact(texts[f]) for f in fields):
                return False
        return True

    @staticmethod
    def _in_field(positions: dict, field: str, phrase: list) -> bool:
        first, *rest = phrase
        later = [(set(positions[field, term]), offset) for term, offset in rest]
        return any(all(start + offset in found for found, offset in later)
                   for start in positions[field, first[0]])
