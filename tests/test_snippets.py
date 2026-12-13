import re

from contracts import Token
from query.snippets import WINDOW, make_snippet


def fake_analyse(text):
    """Stand-in for analysis.analyser: lowercase words, "the" and "of" as stop words."""
    return [
        Token(m[0].lower(), i, m.start(), m.end(), m[0].lower() in {"the", "of"})
        for i, m in enumerate(re.finditer(r"\w+", text))
    ]


def snippet(text, *terms):
    return make_snippet(text, set(terms), fake_analyse)


def test_short_text_is_returned_whole_and_escaped():
    assert snippet('<script> & "black" hole.', "black") == (
        "&lt;script&gt; &amp; &quot;<mark>black</mark>&quot; hole."
    )


def test_neighbouring_matches_share_one_mark_and_stop_words_are_not_marked():
    assert snippet("The black hole of the galaxy", "black", "hole", "the") == (
        "The <mark>black hole</mark> of the galaxy"
    )


def test_offsets_follow_nfkc():
    # The ligature becomes two characters, which would shift every later offset.
    assert snippet("ﬁve ｂｌａｃｋ holes", "black") == "five <mark>black</mark> holes"


def test_prefers_more_distinct_terms_over_more_hits():
    text = "black " * 5 + "x " * 100 + "black hole " + "y " * 100
    result = snippet(text, "black", "hole")
    assert "<mark>black hole</mark>" in result
    assert result.startswith("…") and result.endswith("…")
    assert len(re.findall(r"\w+", re.sub("<.*?>", "", result))) == WINDOW


def test_match_at_the_end_still_gives_a_full_window():
    result = snippet("x " * 100 + "hole.", "hole")
    assert result.startswith("…x") and result.endswith("<mark>hole</mark>.")
    assert result.count("x") == WINDOW - 1


def test_no_match_shows_the_opening_and_empty_text_is_empty():
    assert snippet("x " * 100, "hole") == " ".join("x" * WINDOW) + "…"
    assert snippet("", "hole") == ""
