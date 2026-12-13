"""In-memory IndexReader."""

from collections import defaultdict
from typing import Iterable

from analysis.analyser import analyse
from contracts import FIELDS, Document


class MemoryIndex:
    def __init__(self, documents: Iterable[Document]):
        self._docs: list[Document] = []
        self._postings = {field: defaultdict(list) for field in FIELDS}
        self._lens = {field: [] for field in FIELDS}
        for doc in documents:
            if doc.doc_id != len(self._docs):
                raise ValueError(f"doc_id {doc.doc_id}: ids must be dense, from 0, in order")
            self._docs.append(doc)
            for field in FIELDS:
                positions = defaultdict(list)
                for token in analyse(getattr(doc, field)):
                    if not token.stop:
                        positions[token.term].append(token.position)
                self._lens[field].append(sum(map(len, positions.values())))
                for term, found in positions.items():
                    self._postings[field][term].append((doc.doc_id, len(found), found))
        self.num_docs = len(self._docs)
        self._avg = {f: sum(n) / self.num_docs if self.num_docs else 0.0
                     for f, n in self._lens.items()}

    def avg_len(self, field: str) -> float:
        return self._avg[field]

    def doc_len(self, doc_id: int, field: str) -> int:
        return self._lens[field][doc_id]

    def df(self, term: str, field: str) -> int:
        return len(self._postings[field].get(term, ()))

    def postings(self, term: str, field: str):
        return self._postings[field].get(term, ())

    def doc(self, doc_id: int) -> Document:
        return self._docs[doc_id]
