import re

from contracts import Token
from query.snippets import WINDOW, snippet


def fake_analyse(text):
    """Unstemmed stand-in for the analyser; "the" and "of" are stop words."""
    return [
        Token(m[0].lower(), i, m.start(), m.end(), m[0].lower() in {"the", "of"})
        for i, m in enumerate(re.finditer(r"\w+", text))
    ]


def cut(text, *terms):
    return snippet(text, set(terms), analyse=fake_analyse)


def test_short_text_is_returned_whole_and_escaped():
    assert cut('<script> & "black" hole.', "black") == (
        "&lt;script&gt; &amp; &quot;<mark>black</mark>&quot; hole."
    )


def test_neighbouring_matches_share_one_mark_and_stop_words_are_not_marked():
    assert cut("The black hole of the galaxy", "black", "hole", "the") == (
        "The <mark>black hole</mark> of the galaxy"
    )


def test_offsets_follow_nfkc():
    # The ligature becomes two characters, which would shift every later offset.
    assert cut("ﬁve ｂｌａｃｋ holes", "black") == "five <mark>black</mark> holes"


def test_prefers_more_distinct_terms_over_more_hits():
    text = "black " * 5 + "x " * 100 + "black hole " + "y " * 100
    result = cut(text, "black", "hole")
    assert "<mark>black hole</mark>" in result
    assert result.startswith("…") and result.endswith("…")
    assert len(re.findall(r"\w+", re.sub("<.*?>", "", result))) == WINDOW


def test_match_at_the_end_still_gives_a_full_window():
    result = cut("x " * 100 + "hole.", "hole")
    assert result.startswith("…x") and result.endswith("<mark>hole</mark>.")
    assert result.count("x") == WINDOW - 1


def test_no_match_shows_the_opening_and_empty_text_is_empty():
    assert cut("x " * 100, "hole") == " ".join("x" * WINDOW) + "…"
    assert cut("", "hole") == ""


def test_uses_the_real_analyser_by_default():
    assert snippet("Newton's laws are running.", {"newton", "law", "run"}) == (
        "<mark>Newton</mark>&#x27;s <mark>laws</mark> are <mark>running</mark>."
    )


def test_window_prefers_the_exact_phrase_over_scattered_terms():
    body = "hole black " + "x " * 100 + "the Black-Hole era " + "y " * 100
    result = snippet(body, {"black", "hole", "era"}, ["black hole"])
    assert "<mark>Black-Hole era</mark>" in result
    assert "hole</mark> <mark>black" not in result and result.startswith("…")


def test_phrase_is_marked_whole_with_its_stop_words_and_escaped():
    assert snippet("The theory <of> relativity.", {"theori", "rel"}, ["theory of relativity"]) == (
        "The <mark>theory &lt;of&gt; relativity</mark>."
    )


def test_stop_word_only_phrase_is_found_and_marked():
    body = "x " * 100 + "To be, or not to be: that."
    assert snippet(body, set(), ["to be or not to be"]).endswith(
        "<mark>To be, or not to be</mark>: that."
    )


def test_phrase_words_are_exact_not_stemmed():
    assert snippet("black holes", set(), ["black hole"]) == "black holes"
    assert snippet("Newton’s laws", set(), ["newton's laws"]) == "<mark>Newton’s laws</mark>"


def test_phrase_longer_than_the_window_is_cut_at_the_window():
    words = " ".join(f"w{i}" for i in range(40))
    result = snippet("x " * 50 + words + " y" * 50, set(), [words])
    assert result.startswith("…<mark>w0 ") and result.endswith("w29</mark>…")
