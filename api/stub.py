"""STUB ENGINE: a handful of fixed documents so the API and pages can be built.

Not a ranker. Replace with the real engine, which needs the same members:
num_docs, version, index_bytes, search(), doc(), highlight().
"""

import html
import re

from contracts import Document

STOPWORDS = {"a", "an", "and", "are", "as", "at", "be", "by", "for", "in", "is", "it",
             "of", "on", "or", "the", "to", "was", "with"}

_DOCS = [
    ("Black hole thermodynamics", "Black_hole_thermodynamics",
     "Black hole thermodynamics is the area of study that seeks to reconcile the laws of "
     "thermodynamics with the existence of black hole event horizons."),
    ("Hawking radiation", "Hawking_radiation",
     "Hawking radiation is thermal radiation predicted to be emitted by a black hole due "
     "to quantum effects near the event horizon."),
    ("Treaty of Versailles", "Treaty_of_Versailles",
     "The Treaty of Versailles was a peace treaty signed in 1919. It ended the state of war "
     "between Germany and most of the Allied Powers."),
    ("Monsoon", "Monsoon",
     "A monsoon is a seasonal change in wind and precipitation. Agriculture across South Asia "
     "depends on the summer monsoon."),
]


def _words(text: str) -> list[str]:
    return re.findall(r"\w+", text.lower())


class StubEngine:
    version = "stub"
    index_bytes = None

    def __init__(self):
        self._docs = [
            Document(i, slug, title, body, f"https://en.wikipedia.org/wiki/{slug}")
            for i, (title, slug, body) in enumerate(_DOCS)
        ]
        self.num_docs = len(self._docs)

    def doc(self, doc_id: int) -> Document | None:
        return self._docs[doc_id] if 0 <= doc_id < self.num_docs else None

    def highlight(self, text: str, q: str) -> str:
        """HTML-escaped text with <mark> around words from the query."""
        wanted = {w for w in _words(q) if w not in STOPWORDS}
        return "".join(
            f"<mark>{html.escape(part)}</mark>" if part.lower() in wanted else html.escape(part)
            for part in re.split(r"(\w+)", text)
        )

    def search(self, q: str, k: int, mode: str, page: int) -> dict:
        segments = q.split('"')  # odd segments are inside quotes
        if any(re.search(r"\bAND\b", s) for s in segments[::2]):
            mode = "and"
            segments[::2] = [re.sub(r"\bAND\b", " ", s) for s in segments[::2]]
        phrases = [p for p in (" ".join(_words(s)) for s in segments[1::2]) if p]
        words = _words(" ".join(segments))
        keys = list(dict.fromkeys(w for w in words if w not in STOPWORDS))
        texts = [_words(f"{d.title} {d.body}") for d in self._docs]
        terms = [
            {"word": w, "term": w, "ignored": w in STOPWORDS,
             "df": 0 if w in STOPWORDS else sum(w in t for t in texts)}
            for w in dict.fromkeys(words)
        ]
        hits = []
        for doc, t in zip(self._docs, texts):
            found = sum(key in t for key in keys)
            joined = f" {' '.join(t)} "
            if (not found or (mode == "and" and found < len(keys))
                    or any(f" {p} " not in joined for p in phrases)):
                continue
            hits.append((sum(t.count(key) for key in keys), doc))
        hits.sort(key=lambda h: (-h[0], h[1].doc_id))
        return {
            "mode": mode, "page": page, "total": len(hits), "terms": terms,
            "phrases": [{"text": p, "checked_docs": self.num_docs} for p in phrases],
            "timings_ms": {"analyse": 0, "lookup": 0, "score": 0, "snippets": 0, "total": 0},
            "results": [
                {"doc_id": d.doc_id, "title": d.title, "url": d.url, "score": score,
                 "snippet": self.highlight(d.body, q)}
                for score, d in hits[(page - 1) * k:page * k]
            ],
        }
