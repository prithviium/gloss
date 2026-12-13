# Design: Gloss

Status: v2, describes the site as built
Companion to: `PRD.md`, `Architecture.md`, `PRODUCT.md`
Scope: the search page, results page, article page and measurement page (`web/`).

---

## 1. Brief

| | |
|---|---|
| **Subject** | A full-text search engine built from scratch, with its own index and BM25 ranking. The demo corpus is Simple English Wikipedia. |
| **Audience** | People judging the work. They try a few searches, open an article, then look for evidence that it is real. |
| **Primary job** | Search fast and read easily. Then show how the engine got its results, and that it has been measured. |
| **Constraints** | Text uses the full page width. Not a copy of Google. Motion smooth and simple. |

## 2. Design plan

### 2.1 Concept

**A magazine cover story about a search engine.** Tall condensed capitals, one acid-lime block, cream and near-black. The loudness is in the headlines. Everything you read or operate is plain.

Lime means "look here": the key word in the home headline, words that matched your search, and the things you press (Search button, selected mode).

### 2.2 Colour

The page follows the system setting (`prefers-color-scheme`).

| Token | Day | Night | Use |
|-------|-----|-------|-----|
| `--paper` | `#F1EDE4` | `#111013` | Page |
| `--ink` | `#111013` | `#F1EDE4` | Text, titles, input border |
| `--graphite` | `#57544D` | `#A9A59B` | Addresses, counts, captions |
| `--rule` | `#D6D0C1` | `#2E2C31` | Hairlines |
| `--rule-strong` | `#111013` | `#F1EDE4` | Masthead rule, table heads |
| `--field` | `#FBF9F4` | `#1B1A1F` | Input |
| `--link` | `#111013` | `#D8FF3E` | Links and focus outline |
| `--link-visited` | `#57544D` | `#C9B8EE` | Visited links |
| `--accent` | `#D8FF3E` | `#D8FF3E` | Lime block, matched words, buttons |
| `--on-accent` | `#111013` | `#111013` | Text on lime |
| `--pill` | `#111013` | `#232227` | Mode toggle track |

Contrast (WCAG 2.1): ink on paper 16:1 both ways; graphite 6.5:1 by day, 7.7:1 by night; text on lime 16.5:1; unselected toggle text at least 7.7:1.

Lime and cream have the same lightness, so by day a matched word is told apart by hue alone. Lime is never used as text colour on cream.

### 2.3 Type

| Role | Typeface |
|------|----------|
| Headlines, brand, result titles, section headings, Search button | **Anton**, uppercase. Self-hosted, SIL OFL. |
| Everything else: reading text, controls, tables | **Calibri** if the reader has it, otherwise **Carlito** (same shapes and widths; self-hosted, SIL OFL). |

Calibri belongs to Microsoft, so its file is never shipped. Fonts load from this site only.

| Use | Size / line height |
|-----|--------------------|
| Home headline | `min(7.6vw, 11.5vh)`, key word 2.1×. Phone: `14vw`, key word 1.5× |
| Article title | `clamp(56px, 8vw, 128px)`. Phone: 48px |
| Measurement page heading | `clamp(48px, 9vw, 140px)` |
| Brand | 36px |
| Result titles, section headings | 33px |
| Article text | 20px / 1.65 |
| Body, snippets, input | 19px / 1.45 to 1.6 |
| Addresses, captions, footer | 15px (the smallest size) |

Capitals are for Anton headlines and the button. Reading text is sentence case. Numbers in tables use tabular figures.

### 2.4 Spacing and shape

- Page margin `clamp(16px, 4.4vw, 64px)`. One left edge on every page. No maximum width.
- Input and button: 4px corners, 2px border. Mode toggle: full pill. Lime blocks: square.
- Results are separated by hairlines. No cards, no shadows.
- Solid 2px rule under the masthead, hairline above the footer.

## 3. Choices and why

| Instead of | This | Why |
|------------|------|-----|
| A centred logo and box | A left-aligned poster headline | Must not look like a Google copy |
| Many accent colours | One lime, as a block | It stays meaningful |
| Results as cards | A plain list with hairlines | People scan top to bottom |
| A trace panel always open | One link: "How this search ran" | Search comes first; the evidence is one press away |
| A corpus count in the headline | "Search Wikipedia articles." | The builder's choice; the count is on the measurement page |

## 4. Pages

### 4.1 Home (`/`)

```
GLOSS                                               How it was measured
════════════════════════════════════════════════════════════════════════
SEARCH
▓WIKIPEDIA▓
ARTICLES.
[ e.g. "general relativity" or tea AND history            ] [ SEARCH ]
Built from scratch: its own index, BM25 ranking, and a benchmark score you can check.
────────────────────────────────────────────────────────────────────────
Text from Wikipedia, CC BY-SA 4.0.
```

The search box has focus on load. There are no example searches (removed at the builder's request); the placeholder shows the phrase and AND forms.

### 4.2 Results (`/search?q=…`)

```
GLOSS  [ black hole                                  ] [ SEARCH ]  How it was measured
════════════════════════════════════════════════════════════════════════
(Any word | All words)  9,638 results                 20 ms total  How this search ran
BLACK HOLE
simple.wikipedia.org/wiki/Black_hole
…▓black holes▓. Supermassive ▓black holes▓ are…
────────────────────────────────────────────────────────────────────────
```

- The search box moves into the masthead.
- Result: title (the link), readable address, snippet of at most three lines.
- **Query trace**, opened from the right of the toolbar: each query word and the term actually searched for, how many articles matched each, and the time for each stage in order. The open or closed choice is remembered.

### 4.3 Article (`/doc/{id}`)

"Back to results", the title, source link and attribution, then the full text with section headings. Matched words stay highlighted. The masthead search stays, filled with the query.

### 4.4 Measurement (`/how-it-was-measured`)

Ranking quality against Lucene, speed (two bar pairs), index size and build figures, and "What didn't help". All numbers load from `eval/results/`; none are typed into the page.

## 5. Components

| Component | Spec |
|-----------|------|
| Search input | 50px high (60px on home), 2px ink border. Focus: 3px `--link` outline. `/` focuses it. |
| Search button | Lime, Anton. An icon with the accessible name "Search" below 600px. |
| Mode toggle | Real radio buttons, "Any word" (default) and "All words", drawn as a two-part pill. |
| Result | `<article>` with `<h2>` title link, address, snippet. |
| Highlight | `<mark>` with a lime block, no padding, so punctuation is not covered. |
| Query trace | `<section aria-label="How this query was processed">`, `<dl>` for terms, `<ol>` for stages. |
| Pagination | Previous / Page x of y / Next. Disabled ends are removed. |
| Table | `<caption>`, scoped headers, numbers right-aligned. |

## 6. States and copy

| State | What appears |
|-------|--------------|
| Empty query submitted | The input shows "Type a word or phrase to search." |
| No results, All words | Which words were not all found, and a "Switch to Any word" button. |
| No results, Any word | "No articles match these words. Check the spelling or try fewer words." |
| Only very common words | A message asking for a more specific word. |
| Query too long | A message giving the limit. |
| Server error, rate limit | A plain message saying what to do. |
| Loading | Previous results stay, dimmed. No spinner. |

Voice: plain, specific, active verbs.

## 7. Motion

The search box glides into the masthead (View Transitions), results rise in with a short stagger, and trace stages appear in pipeline order. With `prefers-reduced-motion: reduce` everything appears at once.

## 8. Responsive behaviour

| Width | Changes |
|-------|---------|
| ≥ 960px | One-row masthead. |
| 600–959px | The search box takes its own row under the brand. |
| < 600px | Icon search button, short placeholder, trace timings behind "Show timings", table cells wrap. |

## 9. Accessibility

- Visible keyboard focus everywhere; skip link; one `<h1>` per page; results are `<h2>`.
- The result count is announced through `aria-live="polite"`.
- Not yet checked: keyboard-only walk-through, screen reader, printing (the lime block does not print), real Safari behaviour of the transitions.
