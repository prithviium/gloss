"""Splits a query string into words, quoted phrases and the mode."""

import re
from dataclasses import dataclass

_QUOTED = re.compile(r'["“]([^"“”]*)["”]')
_AND = re.compile(r"(?<!\S)AND(?!\S)")


@dataclass(frozen=True)
class Query:
    text: str  # everything to search for, phrase words included
    phrases: tuple[str, ...]
    mode: str  # "or" or "and"


def parse(query: str, mode: str = "or") -> Query:
    phrases = []

    def unquoted(chunk: str) -> str:
        nonlocal mode
        chunk, found = _AND.subn(" ", chunk)
        if found:
            mode = "and"
        return chunk

    parts = _QUOTED.split(query)  # odd entries are the quoted ones
    for i, part in enumerate(parts):
        if i % 2:
            if part.strip():
                phrases.append(part.strip())
        else:
            parts[i] = unquoted(part)
    return Query(" ".join(parts), tuple(phrases), mode)
