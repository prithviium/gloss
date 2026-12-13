"""The one analyser, used at index time and at query time."""

import re
import unicodedata

from analysis.stemmer import stem
from contracts import Token

# Lucene's English stop set, as used by the Pyserini baseline.
STOPWORDS = frozenset(
    "a an and are as at be but by for if in into is it no not of on or such that the their "
    "then there these they this to was will with".split()
)
STEM = True
MAX_TOKEN_LEN = 64

# Alphanumeric runs; a trailing possessive 's is matched but left out of group 1.
_WORD = re.compile(r"([^\W_]+)(?:['’][sS](?![^\W_]))?")


def analyse(text: str) -> list[Token]:
    tokens = []
    for position, match in enumerate(_WORD.finditer(unicodedata.normalize("NFKC", text))):
        word = match[1].lower()  # after matching: lowercasing can change the length
        if len(word) > MAX_TOKEN_LEN:  # dropped, but it still uses up a position
            continue
        stop = word in STOPWORDS
        term = word if stop or not STEM else stem(word)
        tokens.append(Token(term, position, match.start(1), match.end(1), stop))
    return tokens


def words(text: str) -> list[str]:
    """Unstemmed words for exact phrases: analyse()'s boundaries, possessive and stop words kept."""
    return [m[0].lower().replace("’", "'")
            for m in _WORD.finditer(unicodedata.normalize("NFKC", text))]


def settings() -> dict:
    """Stored (hashed) in the index manifest. Bump version when tokenising logic changes."""
    return {
        "version": 1,
        "normalise": "NFKC",
        "lowercase": True,
        "tokeniser": "alnum",
        "strip_possessive": True,
        "max_token_len": MAX_TOKEN_LEN,
        "stopwords": sorted(STOPWORDS),
        "stemmer": "porter" if STEM else None,
    }
