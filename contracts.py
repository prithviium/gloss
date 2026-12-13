"""Types shared by both teams. See TASKS.md before changing."""

from dataclasses import dataclass
from typing import Iterable, Protocol, Sequence

FIELDS = ("title", "body")


@dataclass(frozen=True)
class Document:
    doc_id: int  # dense, 0..N-1, input order
    ext_id: str  # BEIR id or Wikipedia page id
    title: str
    body: str
    url: str


@dataclass(frozen=True)
class Token:
    term: str
    position: int  # counted before stop-word removal
    start: int  # offsets into the NFKC-normalised text
    end: int
    stop: bool = False  # stop words are returned, not indexed


class IndexReader(Protocol):
    num_docs: int

    def avg_len(self, field: str) -> float: ...

    def doc_len(self, doc_id: int, field: str) -> int: ...

    def df(self, term: str, field: str) -> int: ...

    def postings(self, term: str, field: str) -> Iterable[tuple[int, int, Sequence[int]]]:
        """(doc_id, tf, positions) in increasing doc_id order."""
        ...

    def doc(self, doc_id: int) -> Document: ...
