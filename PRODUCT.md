# Product

<!-- impeccable:product-schema 1 -->

## Platform

web

## Users

People judging the builder's work (recruiters, teachers, judges). They arrive from a portfolio or a demo, try a few searches, open an article or two, then look for evidence that it was really built from scratch.

## Product Purpose

Gloss is a full-text search engine built from scratch that searches Wikipedia articles. Success: a visitor gets good results fast and reads them easily, and can then confirm the engine and its measurements are real.

## Positioning

The index, ranking (BM25) and query handling are the builder's own, and the ranking score is checked against Lucene on a public benchmark.

## Operating Context

Runs on the builder's Mac today; not hosted publicly. Desktop and phone widths. Follows the system setting: cream by day, near-black at night.

## Capabilities and Constraints

- Search any word or all words (`AND`), and exact phrases in quotes.
- Results with title, source address and a highlighted extract; article page with section headings; a "How it was measured" page.
- A per-search trace (stems, matched counts, stage timings) exists.
- Demo corpus: Simple English Wikipedia, 216,530 articles.
- Plain HTML, CSS and JavaScript served by FastAPI. The content security policy allows only same-origin scripts, styles, images and fonts.
- No images, spelling correction, accounts or web crawling.
- Text uses the full page width (asked for by the builder).

## Brand Commitments

- Name: Gloss.
- Voice: plain, specific, sentence case, active verbs.
- Must not look like a copy of Google, or generically AI-made.
- Motion, where used, is smooth and simple.
- Chosen direction: a magazine-poster look (from the builder's reference image): tall condensed capitals, one lime block, cream and black. Search itself stays familiar.
- Fonts chosen by the builder: Anton for headlines, Calibri for everything else (Carlito where Calibri is missing).
- Quality bar: Apple and The New York Times. Match the polish, not the look.

## Evidence on Hand

- `eval/results/summary.json`: ranking quality against Lucene on SciFact, latency, index size, build time, memory, compression.
- No testimonials, user numbers or public deployment. Do not invent any.
- Wikipedia text is CC BY-SA 4.0 and must be credited.

## Product Principles

- Fast, clean search comes first; how it works stays out of the way until wanted.
- Every number shown is measured.
- The articles are the content; the interface makes them easy to read.

## Accessibility & Inclusion

WCAG 2.1 AA in light and dark: visible keyboard focus, one h1 per page, highlights use a solid block, not coloured text.
