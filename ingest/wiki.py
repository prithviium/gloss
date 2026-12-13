"""Stream a Wikipedia pages-articles XML dump (.xml or .xml.bz2) as Documents."""

import bz2
import html
import logging
import re
import sys
import xml.etree.ElementTree as ET
from collections import Counter
from typing import Iterator
from urllib.parse import quote

import index
from contracts import Document

log = logging.getLogger(__name__)

# Starts each section heading line in a body. Invisible, and not part of any word.
HEADING = "\u2063"

# The template name must end right here, so {{disambiguation needed}} does not match.
_DISAMBIGUATION = re.compile(
    r"\{\{\s*(?:[^{}|\n]*\bdisambiguation|disambig|dab|hndis|geodis)\s*[|}]", re.I
)

# shortcut: regex markup stripping drops every template, so inline values such as
# {{convert}} and {{lang}} vanish; use mwparserfromhell if document pages read badly.
_DROP = [
    re.compile(pattern, re.S | re.I)
    for pattern in (
        r"<!--.*?-->",
        r"<ref\b[^<>]*/>",
        r"<(ref|gallery|math|timeline|syntaxhighlight|score)\b[^<>]*>.*?</\1\s*>",
    )
]
# Innermost first; repeated until nothing changes, which handles nesting.
_TEMPLATE = re.compile(r"\{\{(?:[^{}]|\{(?!\{)|\}(?!\}))*\}\}")
_TABLE = re.compile(r"^[ \t:]*\{\|(?:(?!\{\|).)*?^[ \t]*\|\}", re.S | re.M)
_LINK = re.compile(r"\[\[([^\[\]]*)\]\]")
_EXTERNAL = re.compile(r"\[(?:https?:)?//[^\s\]]*[ \t]*([^\]\n]*)\]")
_REPLACE = [
    (re.compile(pattern, re.M), replacement)
    for pattern, replacement in (
        (r"</?[a-zA-Z][^<>]*>", " "),
        (r"'{2,}", ""),
        (r"__[A-Z]+__", ""),
        (r"^=+[ \t]*(.*?)[ \t]*=+[ \t]*$", HEADING + r"\1"),
        (r"^[*#:;]+[ \t]*", ""),
        (r"^-{4,}", ""),
    )
]


def _repeat(pattern: re.Pattern, replacement, text: str) -> str:
    found = 1
    while found:
        text, found = pattern.subn(replacement, text)
    return text


def _link_text(match: re.Match) -> str:
    target, _, label = match[1].partition("|")
    if target.strip().lower().startswith(("file:", "image:", "category:")):
        return ""
    return label.rsplit("|", 1)[-1] if label else target


def strip_markup(text: str) -> str:
    text = text.replace(HEADING, "")
    for pattern in _DROP:
        text = pattern.sub("", text)
    text = _repeat(_TEMPLATE, "", text)
    text = _repeat(_TABLE, "", text)
    # External links first: their brackets would hide an enclosing [[File:...]] from _LINK.
    text = _EXTERNAL.sub(r"\1", text)
    text = _repeat(_LINK, _link_text, text)
    for pattern, replacement in _REPLACE:
        text = pattern.sub(replacement, text)
    text = html.unescape(text)
    text = re.sub(r"[^\S\n]+", " ", text)
    return re.sub(r" ?\n(?: ?\n)+ ?", "\n\n", text).strip()


def _trim_headings(body: str) -> str:
    """Headings at the end have nothing left under them (reference lists and the like)."""
    return re.sub(rf"(?:\s*{HEADING}[^\n]*)+\Z", "", body)


def _pages(path: str) -> Iterator[tuple[str, ET.Element]]:
    """(article URL prefix, page). The prefix is the dump's own wiki, e.g. simple or en."""
    site = "https://en.wikipedia.org/wiki/"
    opener = bz2.open if str(path).endswith(".bz2") else open
    with opener(path, "rb") as stream:
        events = ET.iterparse(stream, events=("start", "end"))
        _, root = next(events)
        for event, element in events:
            # "{namespace}page": the namespace changes with the export version.
            if event != "end":
                continue
            tag = element.tag.rsplit("}", 1)[-1]
            if tag == "base":  # becomes a link on the page, so only Wikipedia is accepted
                found = re.match(r"https://[a-z-]+\.wikipedia\.org/wiki/", element.text or "")
                site = found[0] if found else site
            elif tag == "page":
                yield site, element
                root.clear()


def read_documents(
    path: str,
    limit: int | None = None,
    min_chars: int = 200,
    counts: Counter | None = None,
) -> Iterator[Document]:
    """Yield up to `limit` articles with dense doc_ids, in dump order.

    Pass a Counter as `counts` to read how many pages were kept and skipped.
    """
    counts = Counter() if counts is None else counts
    doc_id = 0
    for site, page in _pages(path):
        if limit is not None and doc_id >= limit:
            break
        if page.findtext("{*}ns", "0") != "0":
            counts["skipped_namespace"] += 1
            continue
        title = page.findtext("{*}title", "")
        raw = page.findtext("{*}revision/{*}text") or ""
        if page.find("{*}redirect") is not None or raw.lstrip().upper().startswith("#REDIRECT"):
            counts["skipped_redirect"] += 1
            continue
        if title.endswith("(disambiguation)") or _DISAMBIGUATION.search(raw):
            counts["skipped_disambiguation"] += 1
            continue
        body = strip_markup(raw)
        if not body or len(body) < min_chars:
            counts["skipped_short"] += 1
            continue
        url = site + quote(title.replace(" ", "_"))
        yield Document(doc_id, page.findtext("{*}id", ""), title, _trim_headings(body), url)
        doc_id += 1
        counts["kept"] += 1
    log.info("Wikipedia pages: %s", dict(counts))


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(message)s")
    dump, out_dir = sys.argv[1:]
    stats = index.build(read_documents(dump), out_dir, corpus={
        "name": "wikipedia", "source": dump.rsplit("/", 1)[-1], "licence": "CC BY-SA 4.0"})["stats"]
    log.info("Index written to %s: %s", out_dir, stats)
