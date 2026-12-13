# Design: Search Engine From Scratch

Status: Draft v1
Companion to: `PRD-search-engine.md` (v2), `architecture-search-engine.md`
Scope: the search page, results page, document page and evaluation page.

---

## 1. Brief, restated

| | |
|---|---|
| **Subject** | A full-text search engine built from scratch over English Wikipedia, with its own index and BM25 ranking. |
| **Audience** | Reviewers (recruiters, judges, professors) and other learners. Most arrive from a portfolio link, try two or three queries, then look for evidence that it's real. |
| **Primary job** | Let someone search and get good results fast. Then show *how* the engine got them, and that it's been measured. |
| **What makes it different from any search box** | It's built from scratch. Every query can show its own working: how the text was analysed, how many documents each term matched, how long each stage took. |

That last row is the design's centre. A reviewer can't see an inverted index, but they can see a query being taken apart and scored. So the one memorable element is the **query trace**, and everything else stays quiet.

## 2. Design plan

### 2.1 Concept

**A reference book with its index showing.** The results read like an encyclopaedia: comfortable serif text, generous line height, plain links. Beside that sits one technical element that shows the machinery, drawn with the vocabulary of the engine itself: terms, stems, postings, milliseconds.

The highlighter is the single accent. In a snippet, `<mark>` already means "this is where your words matched", so the accent colour is that literal highlighter yellow and is used *only* where something matched. It never decorates a button, a heading or a border.

### 2.2 Colour

| Name | Hex | Use |
|------|-----|-----|
| Paper | `#FFFFFF` | Page background |
| Ink | `#1A1F2B` | Body text, titles |
| Graphite | `#5A6272` | Secondary text: URLs, counts, captions |
| Rule | `#D9DDE4` | Input border, table rules, trace dividers |
| Index blue | `#1F3FBF` | Links and the primary button. Visited: `#5B3FA8` |
| Highlighter | `#FFE45C` | Matched terms in snippets and in the trace. Nothing else. |

Contrast checks (WCAG 2.1):
- Ink on Paper: about 16:1. Graphite on Paper: about 6:1. Both pass AA for body text.
- Index blue on Paper: about 8:1. Passes AA.
- Ink on Highlighter: about 13:1. Highlighted text stays fully readable.
- Highlighter is never the only signal: highlighted terms are also **bold**, so the meaning survives for people who can't see yellow, in Windows high-contrast mode, and in print.

Dark mode (respects `prefers-color-scheme`):

| Name | Hex |
|------|-----|
| Paper | `#14171E` |
| Ink | `#E6E8EC` |
| Graphite | `#9AA2B1` |
| Rule | `#2C313C` |
| Index blue | `#8FA6FF` |
| Highlighter | `#5C4E00` background with Ink text, plus bold |

### 2.3 Type

| Role | Typeface | Why |
|------|----------|-----|
| Result titles, snippets, document text | **Literata** (variable, Google Fonts) | Designed for long-form reading on screens. Fits encyclopaedic content and gives the results a book-like calm. |
| Interface: search box, buttons, trace, tables, numbers | **Atkinson Hyperlegible Next** (Google Fonts) | Built for legibility. Its distinct letterforms keep terms like `ill`, `Il1`, `0O` unambiguous in the trace, so it does the job a monospace would without the generic look. |

Numbers in the trace and tables use tabular figures (`font-variant-numeric: tabular-nums`) so columns of milliseconds align.

Type scale, based on a 17 px root and a ratio of 1.2 (minor third), set in `rem`:

| Token | Size | Line height | Face / weight | Use |
|-------|------|-------------|---------------|-----|
| `--t-display` | 2.07 rem (≈35 px) | 1.15 | Literata 600 | Home page heading only |
| `--t-h1` | 1.73 rem (≈29 px) | 1.2 | Literata 600 | Document title |
| `--t-h2` | 1.44 rem (≈24 px) | 1.25 | Literata 600 | Evaluation page section headings |
| `--t-result` | 1.2 rem (≈20 px) | 1.3 | Literata 600 | Result title |
| `--t-body` | 1 rem (17 px) | 1.6 | Literata 400 | Snippets, document text |
| `--t-ui` | 0.94 rem (≈16 px) | 1.4 | Atkinson 400 | Search input, buttons, table cells |
| `--t-small` | 0.83 rem (≈14 px) | 1.4 | Atkinson 400 | URLs, counts, trace values, captions |

Rules:
- Sentence case everywhere. No all-caps labels.
- No text smaller than 14 px.
- Serif body text gets line height 1.6; interface text 1.4.
- Measure: result column max `68ch`; document body max `70ch`.

### 2.4 Spacing and shape

- 4 px base unit. Scale: 4, 8, 12, 16, 24, 32, 48, 72.
- Radius is used by hierarchy, not everywhere: the search input and buttons get 6 px; highlighted spans get 2 px; tables and results get **none**. Results are not cards.
- One shadow in the whole product: the search input on focus. Nothing else floats.

### 2.5 Alignment

Everything left-aligned on one column that starts at the same x position on every page, so the eye never re-finds the edge. Nothing is centred except nothing: even the home page aligns left, like the first page of a reference book.

## 3. Review against the brief

I checked the first draft of this plan against what I'd produce for *any* search engine page. Changes made:

| First instinct | Why it was a default | What replaced it |
|----------------|----------------------|------------------|
| Warm cream background with a serif headline | One of the commonest generated-page looks; says nothing about search | Pure white "paper", so the yellow highlighter reads as a real highlighter |
| Monospace for terms and timings | Mono for data labels appears on almost every technical page | Atkinson Hyperlegible with tabular figures: clear, distinct, not a costume |
| Home page hero: big "1,000,000 documents" number with a gradient | The default stat-hero treatment | The search box *is* the hero; corpus size sits in one plain sentence |
| Results as rounded cards with shadows | The SaaS card kit; cards fragment a list people scan top to bottom | A plain list separated by space, like an encyclopaedia index |
| Accent colour on buttons, links and headings | Spreads the accent until it means nothing | Highlighter appears only where a term matched |
| Numbered "01 / 02 / 03" steps for how it works | Not every list is a sequence | The trace *is* a real sequence (analyse → look up → score → snippet), so it's the one place ordering is shown, and it's shown with arrows in reading order, not big numerals |

## 4. Pages and layouts

### 4.1 Home (`/`)

The first thing a visitor sees is the thing itself: an empty search box ready to type into, with three example queries that each show off a feature.

```
┌──────────────────────────────────────────────────────────────────────┐
│  Wiki search                                   Search · How it was measured │
│                                                                      │
│                                                                      │
│  Search 412,000 Wikipedia articles                                   │
│  ┌────────────────────────────────────────────────┐ ┌────────┐       │
│  │ e.g. "general relativity" or tea AND history   │ │ Search │       │
│  └────────────────────────────────────────────────┘ └────────┘       │
│                                                                      │
│  Try  black hole thermodynamics                                      │
│       "treaty of versailles"        (exact phrase)                   │
│       monsoon AND agriculture       (every word must appear)         │
│                                                                      │
│  Built from scratch: its own index, BM25 ranking, and a benchmark    │
│  score you can check.                                                │
│                                                                      │
│  ────────────────────────────────────────────────────────────────    │
│  Text from Wikipedia, CC BY-SA 4.0.                                  │
└──────────────────────────────────────────────────────────────────────┘
```

- Header: product name left, two plain links right. The middle dot here is only between two nav links; nowhere else.
- The corpus count is real, read from `/health` at load.
- Example queries are links that run the search.

### 4.2 Results (`/search?q=…`)

```
┌──────────────────────────────────────────────────────────────────────┐
│  Wiki search  ┌──────────────────────────────────────┐ ┌────────┐     │
│               │ black hole thermodynamics            │ │ Search │     │
│               └──────────────────────────────────────┘ └────────┘     │
│               ○ Any word   ● All words                               │
│                                                                      │
│  ┌ query trace ─────────────────────────────────────────────────┐   │
│  │ black → black   hole → hole   thermodynamics → thermodynam   │   │
│  │ matched 18,204 · 41,880 · 2,317 articles                     │   │
│  │ analyse 0.2 ms → look up 1.1 ms → score 14.8 ms → snippets 6.0 ms │
│  │ 22.1 ms total                                 [Hide trace]   │   │
│  └──────────────────────────────────────────────────────────────┘   │
│                                                                      │
│  About 46,000 results                                                │
│                                                                      │
│  Black hole thermodynamics                                           │
│  en.wikipedia.org/wiki/Black_hole_thermodynamics                     │
│  In physics, ▓black hole thermodynamics▓ is the area of study that   │
│  seeks to reconcile the laws of ▓thermodynamics▓ with the existence  │
│  of ▓black hole▓ event horizons…                                     │
│                                                                      │
│  Hawking radiation                                                   │
│  en.wikipedia.org/wiki/Hawking_radiation                             │
│  …emitted by ▓black holes▓ due to quantum effects near the event…    │
│                                                                      │
│  ← Previous        Page 1 of 10        Next →                        │
└──────────────────────────────────────────────────────────────────────┘
```
(`▓…▓` marks highlighter yellow plus bold.)

- **The query trace** is the signature element. It sits between the search box and the results, so it reads as part of the answer, not a debug panel.
  - Line 1: each query word, an arrow, then the term the engine actually searched for after stemming. A stopword shows struck through with the note "ignored". Matched terms carry the highlighter, connecting them visually to the snippets below.
  - Line 2: document frequency per term, in the same order.
  - Line 3: time per stage, in pipeline order, with arrows. This is a real sequence, so the arrows are honest.
  - "Hide trace" collapses it to just the total time; the choice is remembered in `localStorage` (wrapped in try/catch).
- Results: title (link, `--t-result`), URL (`--t-small`, Graphite), snippet (`--t-body`, max 3 lines). 24 px between results. No dividers, no cards.
- Phrase queries: in the trace, the phrase shows as one quoted unit, followed by "checked positions in 1,204 articles".

### 4.3 Document (`/doc/{id}`)

A reading page: title, source link, full text at `70ch`, query terms still highlighted if the visitor came from a search, and a "Back to results" link that keeps the query. Attribution under the title.

### 4.4 Evaluation (`/how-it-was-measured`)

This page carries the evidence, so it looks like a careful report, not a marketing page.

```
┌──────────────────────────────────────────────────────────────────────┐
│  How it was measured                                                 │
│                                                                      │
│  Ranking was tested on SciFact, a public benchmark with expert       │
│  relevance judgements, and compared with Lucene on the same data.    │
│                                                                      │
│  Ranking quality                                                     │
│  ┌──────────────┬──────────┬────────────┬──────────────┐            │
│  │ Engine       │ nDCG@10  │ Recall@100 │ Settings     │            │
│  ├──────────────┼──────────┼────────────┼──────────────┤            │
│  │ This engine  │   0.000  │    0.000   │ k1 0.9, b 0.4│            │
│  │ Lucene       │   0.000  │    0.000   │ k1 0.9, b 0.4│            │
│  └──────────────┴──────────┴────────────┴──────────────┘            │
│  Difference 0.000 nDCG@10, inside the ±0.01 target.                  │
│                                                                      │
│  Speed                                                               │
│  [horizontal bars: median and 95th-percentile latency, both engines] │
│                                                                      │
│  Index                                                               │
│  Size, build time, peak memory, compression ratio (plain table)      │
│                                                                      │
│  What didn't help                                                    │
│  Short prose list of changes that made no measurable difference.     │
└──────────────────────────────────────────────────────────────────────┘
```

- All numbers load from `eval/results/*.json`. The zeros above are placeholders; the page must never ship with invented numbers.
- Tables: hairline Rule lines between rows only, numbers right-aligned with tabular figures.
- The speed chart: two horizontal bar pairs, this engine in Ink, Lucene in Graphite, labelled directly at the bar end (no legend). Follow the `dataviz` skill when building it.
- "What didn't help" gets its own heading. Showing it is a deliberate signal of honesty.

## 5. Components

| Component | Spec |
|-----------|------|
| Search input | Height 48 px, 1 px Rule border, 6 px radius, `--t-ui`. Focus: 2 px Index blue outline offset 2 px plus the product's only shadow. `/` focuses it from anywhere. |
| Search button | Index blue background, white text, label "Search". Same height as the input. |
| Mode toggle | Two radio buttons: "Any word" (default) and "All words". Real `<input type="radio">`, not a styled div. |
| Result | `<article>` with `<h2>` title link, URL line, snippet `<p>`. Whole title is the link; the URL is not a separate link. |
| Highlight | `<mark>` with Highlighter background, weight 600, 2 px radius, 0 2 px padding. |
| Query trace | `<section aria-label="How this query was processed">`. Uses `<dl>` for term → stem pairs and an `<ol>` for stages, since the stages really are ordered. |
| Pagination | Previous / Page x of y / Next. Disabled ends are removed, not greyed. |
| Table | `<table>` with `<caption>`, `scope` on headers, numeric columns right-aligned. |

## 6. States and copy

| State | What appears |
|-------|--------------|
| Empty query submitted | Stay on the page; input shows "Type a word or phrase to search." |
| No results | "No articles contain all of: monsoon, aquaculture." Then: "Switch to Any word" as a button that reruns the query. In OR mode: "No articles match these words. Check the spelling or try fewer words." |
| All terms were stopwords | "Every word in this query is too common to search on (the, of, and). Add a more specific word." |
| Query too long | "Queries are limited to 50 words. Shorten it and search again." |
| Server error | "Search isn't responding. Try again in a moment." With a "Search again" button. No apology. |
| Rate limited | "Too many searches from this connection. Wait a minute, then search again." |
| Loading (over 300 ms) | Results area keeps the previous results dimmed to 60% and the trace shows "Searching…". No spinner, no skeleton cards. |

Voice: plain, specific, sentence case, active verbs. Buttons say what they do ("Search", "Search again", "Hide trace"). The same action keeps the same name everywhere.

## 7. Motion

One moment only: when results arrive, the trace's stage timings fill in left to right in pipeline order over 240 ms total, ending on the total time. It shows the pipeline running in order. Results themselves appear instantly with no fade.

With `prefers-reduced-motion: reduce`, the trace appears complete with no animation. No hover animations on results; links get an underline on hover and focus.

## 8. Responsive behaviour

| Width | Changes |
|-------|---------|
| ≥ 960 px | Layout as wireframed; content column left-aligned with a 72 px left margin. |
| 600–959 px | Margin 32 px; header links move under the product name. |
| < 600 px | Margin 16 px; search button becomes an icon button with the accessible name "Search"; the trace shows the total time and stems only, with stage timings behind "Show timings"; tables scroll horizontally inside their own container with the first column fixed. |

Touch targets at least 44 × 44 px on small screens.

## 9. Accessibility checklist

- Visible keyboard focus on every interactive element (2 px Index blue outline, offset 2 px).
- Logical heading order: one `<h1>` per page; results are `<h2>`.
- Results count is announced through an `aria-live="polite"` region after each search.
- Highlighting uses `<mark>` plus bold, never colour alone.
- All colour pairs meet WCAG 2.1 AA; checked in both light and dark modes.
- Skip link to results.
- The trace is readable by screen readers as a definition list and an ordered list, not as a drawn diagram.
- Run the `design:accessibility-review` skill on the built page before launch.

## 10. Design tokens (CSS)

```css
:root {
  --paper: #FFFFFF;
  --ink: #1A1F2B;
  --graphite: #5A6272;
  --rule: #D9DDE4;
  --link: #1F3FBF;
  --link-visited: #5B3FA8;
  --highlight: #FFE45C;

  --font-read: "Literata", Georgia, serif;
  --font-ui: "Atkinson Hyperlegible Next", "Atkinson Hyperlegible", system-ui, sans-serif;

  --t-display: 2.07rem;
  --t-h1: 1.73rem;
  --t-h2: 1.44rem;
  --t-result: 1.2rem;
  --t-body: 1rem;
  --t-ui: 0.94rem;
  --t-small: 0.83rem;

  --space-1: 4px;  --space-2: 8px;  --space-3: 12px; --space-4: 16px;
  --space-5: 24px; --space-6: 32px; --space-7: 48px; --space-8: 72px;

  --radius-control: 6px;
  --radius-mark: 2px;
  --measure-results: 68ch;
  --measure-doc: 70ch;
}

@media (prefers-color-scheme: dark) {
  :root {
    --paper: #14171E;
    --ink: #E6E8EC;
    --graphite: #9AA2B1;
    --rule: #2C313C;
    --link: #8FA6FF;
    --link-visited: #B9A4F0;
    --highlight: #5C4E00;
  }
}

html { font-size: 17px; }
body { background: var(--paper); color: var(--ink); font-family: var(--font-ui); }
mark { background: var(--highlight); color: var(--ink); font-weight: 600;
       border-radius: var(--radius-mark); padding: 0 2px; }
.num { font-variant-numeric: tabular-nums; }
```

Keep selectors flat (one class per component, no element-plus-class overrides) so spacing rules don't cancel each other.

## 11. What to check once built

1. Screenshot the results page at 1280 px and 390 px and compare against the wireframes.
2. Search "the of and" and confirm the stopword message appears, not an empty list.
3. Tab through the whole results page without a mouse.
4. Turn on reduced motion and confirm the trace appears without animating.
5. Print the document page and confirm highlighted terms are still visible (bold).
6. Remove one accessory: if anything other than the trace and the highlighter draws the eye, quiet it down.
