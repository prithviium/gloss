import bz2
from collections import Counter
from xml.sax.saxutils import escape

import pytest

from ingest.wiki import read_documents, strip_markup

ARTICLE = """{{Infobox planet|name={{nowrap|Mars}}}}
'''Mars''' is the [[Solar System|fourth planet]] from the [[Sun]].<ref name="a" /> It is
red.<ref>{{cite web|title=Hidden}}</ref><!-- note -->
== Surface ==
[[File:Mars.jpg|thumb|A view of [[Olympus Mons]] by [https://example.org NASA]]]
{| class="wikitable"
|-
| Cell
{|
| Inner
|}
|}
* Iron&nbsp;oxide, see [https://example.org NASA].
[[Category:Planets]]"""


def page(page_id, title, text, ns=0, redirect=False):
    return (
        f"<page><title>{escape(title)}</title><ns>{ns}</ns><id>{page_id}</id>"
        + ('<redirect title="X" />' if redirect else "")
        + f"<revision><id>999</id><text>{escape(text)}</text></revision></page>"
    )


def dump(*pages):
    return (
        '<mediawiki xmlns="http://www.mediawiki.org/xml/export-0.11/">'
        "<siteinfo><sitename>Wikipedia</sitename></siteinfo>" + "".join(pages) + "</mediawiki>"
    )


PAGES = dump(
    page(10, "Mars", ARTICLE),
    page(11, "Red planet", "#REDIRECT [[Mars]]", redirect=True),
    page(12, "Talk:Mars", "Talk " * 100, ns=1),
    page(13, "Mercury", "Mercury may mean:\n{{Disambiguation}}" + " word" * 100),
    page(14, "Stub", "Short."),
    page(15, "C# & F# (languages)", "Text {{disambiguation needed}} " * 20),
)


@pytest.mark.parametrize("name", ["dump.xml", "dump.xml.bz2"])
def test_reads_articles_and_counts_skips(tmp_path, name):
    path = tmp_path / name
    path.write_bytes(bz2.compress(PAGES.encode()) if name.endswith("bz2") else PAGES.encode())
    counts = Counter()

    docs = list(read_documents(path, min_chars=20, counts=counts))

    assert [(d.doc_id, d.ext_id, d.title) for d in docs] == [
        (0, "10", "Mars"),
        (1, "15", "C# & F# (languages)"),
    ]
    assert docs[1].url == "https://en.wikipedia.org/wiki/C%23_%26_F%23_%28languages%29"
    assert counts == {
        "kept": 2,
        "skipped_redirect": 1,
        "skipped_namespace": 1,
        "skipped_disambiguation": 1,
        "skipped_short": 1,
    }


def test_links_point_to_the_dumps_own_wiki(tmp_path):
    xml = dump(page(1, "Moon", "The Moon goes round the Earth. " * 20))
    for base, expected in (("https://simple.wikipedia.org/wiki/Main_Page", "simple"),
                           ("javascript:alert(1)", "en")):
        path = tmp_path / f"{expected}.xml"
        path.write_text(xml.replace("<page>", f"<siteinfo><base>{base}</base></siteinfo><page>", 1))
        url = next(read_documents(path)).url
        assert url == f"https://{expected}.wikipedia.org/wiki/Moon"


def test_headings_are_marked_and_empty_ones_at_the_end_dropped(tmp_path):
    raw = "Intro.\n\n== Life ==\nText.\n\n== References ==\n{{reflist}}\n\n== Other websites ==\n"
    path = tmp_path / "dump.xml"
    path.write_text(dump(page(1, "Moon", raw)))
    # The length test sees the headings, so trimming them cannot drop an article.
    assert [d.body for d in read_documents(path, min_chars=30)] == ["Intro.\n\n\u2063Life\nText."]


def test_limit(tmp_path):
    path = tmp_path / "dump.xml"
    path.write_text(PAGES)
    assert [d.title for d in read_documents(path, limit=1, min_chars=20)] == ["Mars"]


def test_strip_markup():
    assert strip_markup(ARTICLE) == (
        "Mars is the fourth planet from the Sun. It is\nred.\n\u2063Surface\n\nIron oxide, see NASA."
    )
