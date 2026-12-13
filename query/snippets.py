"""Pick the best window of a document and mark the matched words."""

import html
import unicodedata
from bisect import bisect_left
from typing import Callable, Collection, Sequence

from analysis.analyser import _WORD, words
from contracts import Token
from query.engine import _normalised  # the engine's exact-phrase rule, not a copy of it

WINDOW = 30  # words, stop words included


def _occurrences(text: str, phrases: Sequence[str]) -> list[list[tuple[int, int]]]:
    """For each phrase found in `text`, the character spans of its exact matches."""
    targets = [found for phrase in phrases if (found := words(_normalised(phrase)))]
    if not targets:
        return []
    matches = list(_WORD.finditer(text))
    spoken = [_normalised(m[0]).replace("’", "'") for m in matches]
    found = []
    for target in targets:
        n = len(target)
        spans = [(matches[i].start(), matches[i + n - 1].end())
                 for i, word in enumerate(spoken)
                 if word == target[0] and spoken[i : i + n] == target]
        if spans:
            found.append(spans)
    return found


def snippet(
    body: str,
    terms: Collection[str],
    phrases: Sequence[str] = (),
    *,
    analyse: Callable[[str], list[Token]] | None = None,
) -> str:
    """HTML-escaped snippet of `body` with <mark> around matches.

    Marks words whose term is in `terms`, and each exact occurrence of a quoted phrase,
    stop words included. A window showing more of the phrases wins over one with more terms.
    """
    if analyse is None:
        from analysis.analyser import analyse
    # Token offsets refer to the NFKC form.
    text = unicodedata.normalize("NFKC", body)
    # shortcut: re-analyses the whole document for every result; store token offsets or
    # cap the length if long articles push snippet time past the latency budget.
    tokens = analyse(text)
    if not tokens:
        return ""
    hits = [i for i, token in enumerate(tokens) if not token.stop and token.term in terms]

    # Each phrase as [(first, last)] token indexes, cut off at one window.
    starts = [token.start for token in tokens]
    exact = _occurrences(text, phrases)
    ranges = []
    for spans in exact:
        found = []
        for start, finish in spans:
            first = bisect_left(starts, start)
            found.append((first, min(bisect_left(starts, finish), first + WINDOW) - 1))
        ranges.append(found)

    # Best window starting on a hit or phrase: most phrases, then distinct terms, then hits,
    # then earliest.
    candidates = sorted({*hits, *(first for found in ranges for first, _ in found)})
    best_score, first, last = (0, 0, 0), 0, 0
    seen: dict[str, int] = {}
    left = right = 0
    for start in candidates:
        while left < len(hits) and hits[left] < start:
            term = tokens[hits[left]].term
            seen[term] -= 1
            if not seen[term]:
                del seen[term]
            left += 1
        while right < len(hits) and hits[right] < start + WINDOW:
            seen[tokens[hits[right]].term] = seen.get(tokens[hits[right]].term, 0) + 1
            right += 1
        ends = []
        for found in ranges:
            i = bisect_left(found, (start,))
            if i < len(found) and found[i][1] < start + WINDOW:
                ends.append(found[i][1])
        score = (len(ends), len(seen), right - left)
        if score > best_score:
            best_score, first = score, start
            last = max(ends + hits[left:right][-1:])

    # Centre the matches, staying inside the document.
    begin = first - (WINDOW - (last - first + 1)) // 2
    begin = max(0, min(begin, len(tokens) - WINDOW))
    end = min(len(tokens), begin + WINDOW)

    cursor = tokens[begin].start if begin else 0
    stop_at = tokens[end - 1].end if end < len(tokens) else len(text)

    marked = [(tokens[i].start, tokens[i].end) for i in hits if begin <= i < end]
    marked += [span for spans in exact for span in spans]
    spans: list[list[int]] = []
    for start, finish in sorted(marked):
        start, finish = max(start, cursor), min(finish, stop_at)
        if start >= finish:
            continue
        # Overlapping or neighbouring matches share one mark.
        if spans and not text[spans[-1][1] : start].strip():
            spans[-1][1] = max(spans[-1][1], finish)
        else:
            spans.append([start, finish])

    parts = ["…"] if begin else []
    for start, finish in spans:
        parts.append(html.escape(text[cursor:start]))
        parts.append(f"<mark>{html.escape(text[start:finish])}</mark>")
        cursor = finish
    parts.append(html.escape(text[cursor:stop_at]))
    if end < len(tokens):
        parts.append("…")
    return "".join(parts)
