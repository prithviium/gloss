"""Pick the best window of a document and mark the matched words."""

import html
import unicodedata
from typing import Callable, Collection

from contracts import Token

WINDOW = 30  # words, stop words included


def make_snippet(
    text: str,
    terms: Collection[str],
    analyse: Callable[[str], list[Token]] | None = None,
) -> str:
    """HTML-escaped snippet of `text` with <mark> around words whose term is in `terms`."""
    if analyse is None:
        from analysis.analyser import analyse
    # Token offsets refer to the NFKC form.
    text = unicodedata.normalize("NFKC", text)
    # shortcut: re-analyses the whole document for every result; store token offsets or
    # cap the length if long articles push snippet time past the latency budget.
    tokens = analyse(text)
    if not tokens:
        return ""
    hits = [i for i, token in enumerate(tokens) if not token.stop and token.term in terms]

    # Best window starting on a hit: most distinct terms, then most hits, then earliest.
    best_score, first, last = (0, 0), 0, 0
    seen: dict[str, int] = {}
    right = 0
    for left, start in enumerate(hits):
        while right < len(hits) and hits[right] < start + WINDOW:
            seen[tokens[hits[right]].term] = seen.get(tokens[hits[right]].term, 0) + 1
            right += 1
        score = (len(seen), right - left)
        if score > best_score:
            best_score, first, last = score, start, hits[right - 1]
        term = tokens[start].term
        seen[term] -= 1
        if not seen[term]:
            del seen[term]

    # Centre the matches, staying inside the document.
    begin = first - (WINDOW - (last - first + 1)) // 2
    begin = max(0, min(begin, len(tokens) - WINDOW))
    end = min(len(tokens), begin + WINDOW)

    cursor = tokens[begin].start if begin else 0
    stop_at = tokens[end - 1].end if end < len(tokens) else len(text)

    spans: list[list[int]] = []
    for i in hits:
        if begin <= i < end:
            token = tokens[i]
            # Neighbouring matches share one mark, so a phrase reads as one highlight.
            if spans and not text[spans[-1][1] : token.start].strip():
                spans[-1][1] = max(spans[-1][1], token.end)
            else:
                spans.append([token.start, token.end])

    parts = ["…"] if begin else []
    for start, finish in spans:
        parts.append(html.escape(text[cursor:start]))
        parts.append(f"<mark>{html.escape(text[start:finish])}</mark>")
        cursor = finish
    parts.append(html.escape(text[cursor:stop_at]))
    if end < len(tokens):
        parts.append("…")
    return "".join(parts)
