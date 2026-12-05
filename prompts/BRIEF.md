# Shelf Indulgence

This brief is the living source of truth for Morten's book library. Read it fully before changing data, the site, or the weekly check. Whenever Morten makes a decision, or whenever the work is done differently from what this brief says, update this brief (and `rules/RULES.md` and `prompts/weekly-update.md` as needed) to match, then assemble, commit and push. Do not leave it stale.

## What it is

**Shelf Indulgence** is a simple static HTML site: no frames, no JavaScript, no `target` attributes. GitHub Pages serves `main` `/docs` of the public repo [MortenHoustonLudvigsen/ShelfIndulgence](https://github.com/MortenHoustonLudvigsen/ShelfIndulgence) at https://mortenhoustonludvigsen.github.io/ShelfIndulgence/. Every page has `noindex` (and `robots.txt` disallows crawlers).

Links are plain relative `<a href>` that open in the **same tab**. The whole row (or card) is the link; clicking anywhere on it navigates. Never use `target`, `on*` handlers, iframes, scripts, `grokbot://` URLs, or canvas / cursor.com links.

Data is stored as JSON plus image files. A script builds the site. Prompts, rules and other documentation live in the repo (`prompts/`, `rules/`, `README.md`) but are **not** part of the generated site and must never be copied into `docs/`. The raw Amazon Kindle export CSV never goes in the public repo (it is gitignored).

Work happens on the box under `/workspace/library/`. `site_build/assemble_repo.py` copies the data into `repo/data/` (rewriting image paths to be relative to `data/`), copies `tabs.json`, `recommendations.json` and the recommendation covers, copies the tools, builds `repo/docs/` and runs the link checker. Then commit and push from `repo/`. In the public repo the same data lives under `data/`, the generator under `tools/`, and this brief under `prompts/`.

## Three levels

1. **Main page, in tabs.** The main page is a row of tabs, one page per tab, with the same tab bar at the top of each (the current tab has `aria-current="page"` and is highlighted; the bar scrolls sideways on phones). There are no scripts: each tab is its own HTML file, linked in the same browser tab.
   - **Recommendations** is the first tab and is `index.html` (see "Recommendations" below).
   - After it come the genre tabs `genre-<slug>.html`. Primary genres are merged into a handful of tabs, defined in `tabs.json` (editable: `slug`, `title`, `genres`, `intro`; a genre that no tab claims falls into an "Other" tab and the build warns). Current tabs: Military SF; Space Opera & Hard SF (Space Opera, Hard Science Fiction, Cyberpunk); Science Fiction (Science Fiction, Science Fiction Thriller, Science Fantasy); Fantasy (Epic Fantasy, Comic Fantasy, Fantasy, Urban Fantasy); Historical & Other.
   - Each genre tab keeps the compact layout. Authors are grouped by **primary genre** (the genre they write in most, with a small sub-heading when a tab merges several genres) and, within a genre, sorted by **surname** (`authorSort`, "Last, First"). Under each author, their series are listed in order of the first book's publication year (oldest first), each with the stacked-cover image, the first year, and an owned/total count.
2. **Author page** (`authors/<author-slug>.html`). Breadcrumb: Shelf Indulgence › Author (the first crumb returns to the Recommendations tab, `index.html`). Lists every series, each with a short spoiler-free description, the stacked-cover image, book count, owned count and years. Series are grouped by that series' genre and, within a group, sorted by first-book year, then by title ignoring a leading "The", "A" or "An". Standalone novels may appear as a short text list only (no pages).
3. **Series page** (`series/<author-slug>/<series-slug>.html`). Breadcrumb: Shelf Indulgence › Author › Series. Lists every book in publication or series order (the order of the `books` array). For each book: first-edition cover (earliest scan available, noted as such), year, edition or publisher, co-author, cover artist if known, OWNED / NOT OWNED badge, a sub-series tag when the book has one, a short spoiler-light paraphrased blurb, and an Amazon link. A "Which ones I own" table and a sources note sit at the end. A map appears only where a real published map exists (for example Pern). Never invent or generate a map. Credit the source, and keep a full-resolution copy that a plain link opens.

## Authors

- **Ask Morten before adding a new author.** Give each candidate a short description of what they have written, so he remembers them. Do not add anyone on your own initiative.
- **Once an author is on the site, include all of their series**, not just the ones Morten owns — except romance, which is never included (see below). Fold tiny related sub-series into the parent series where ISFDB groups them. Gather one-book "series" on a single "<Author>: Single-Book Series" page if needed. Skip anthologies the author only contributed a story to, and skip standalone (non-series) novels, except for the optional text list on the author page.
- Very prolific authors (for example Mercedes Lackey, Alan Dean Foster, David Weber, Terry Pratchett) still get every series, with shorter summaries. Group huge universes sensibly (Valdemar, Humanx Commonwealth and similar), and split a series across pages if it is too big for one. Exception (5 December 2026): Morten asked for Discworld to be kept as one series, listed in publication order, with a per-book `subseries` tag (Rincewind, Witches, Death, City Watch, Tiffany Aching, Moist von Lipwig, Industrial Revolution, Wizards, or Standalone).
- **No romance books.** The library does not include romance, including science-fiction and paranormal romance where romance is the core genre. If an author writes mostly romance, leave them out entirely. Otherwise drop only their romance series. **Books where romance is only a subplot stay.** Decision of 5 December 2026: Morten chose to keep Jenny Schwartz's borderline series (Faerene Apocalypse, The Adventures of a Xeno-Archaeologist, Uncertain Sanctuary, Hidden Sanctuary, The Delphic Dame, The Troll Bridge), and removed Abby Weeks entirely (erotic romance). Apply the same rule to recommendations: never recommend romance or erotica, or authors who write mostly romance. Park removed author or series data on the box under `/workspace/library/_removed/` and do not put it in the public repo.
- **Exclusion list — do not add or re-add these authors:**
  - **Nora Roberts** — removed at Morten's request on 5 December 2026. Her data is set aside on the box under `/workspace/library/_removed/nora-roberts/` and must stay out of the public repo. The weekly check must not put her back.
- Usual genre labels: Science Fiction, Military Science Fiction, Space Opera, Hard Science Fiction, Science Fantasy, Epic Fantasy, Comic Fantasy, Urban Fantasy, Erotica, Cyberpunk, Historical Fiction, Science Fiction Thriller, Fantasy. Use a consistent label; add a new one only when none of these fit. Do not use Romance: those books are out of scope.

## Recommendations

The Recommendations tab (`index.html`) has three sections. It is built from the library data plus `recommendations.json`.

1. **Next in series I have started** (computed). Every unowned book in a series where at least one book is owned, newest first, each linking to its series page and Amazon. Books from the last two years (`newBookYears`, default 2) are flagged "New", and books dated after the current year "Upcoming". The newest `maxMissingShown` (40) are shown; the rest sit in a plain `<details>` list (no script).
2. **Series I have not started, by authors already on the site** (curated list `unstarted` in `recommendations.json`, each with `author`, `series` (slug) and a one-line `reason`). About 10 to 15 series with zero owned books, chosen for fit with what Morten owns. The build checks that each exists and still has no owned book, and skips it with a warning otherwise.
3. **New authors and series** (curated list `newAuthors`). About 12 to 20 picks from authors **not** on the site, each with `author`, `series`, `book` (first book, or the usual starting point), `year`, `genre`, a two-sentence `desc`, a `because` reason that names authors or series Morten owns, `amazonUrl` (verified `/dp/` link or the Kindle search fallback), `coverFile` (a real cover where available, otherwise generated with `tools/make_cover.py` and `"coverGenerated": true`) and `sources`. Facts must be verified (Wikipedia, ISFDB, publisher or author site, Open Library); never invent plot or publication details. **No romance or erotica**, only real series, and never an author Morten already owns books by (check `owned-by-series.json`, which includes authors who are not on the site) or anyone on the exclusion list.
   - Picks are suggestions only. They are **not** library authors and appear only on the Recommendations tab. An author is added to the library only after Morten approves.

On the box the curated files live at `/workspace/library/tabs.json`, `/workspace/library/recommendations.json` and `/workspace/library/recommendations/covers/`. `assemble_repo.py` copies them into `repo/data/`. Refresh them every week (see Weekly update) and whenever Morten changes taste or a decision.

## Covers, blurbs and Amazon links

- **Cover.** Prefer a real first-edition cover scan. If none can be found, generate a simple typographic cover with `tools/make_cover.py` (on the box: `/workspace/library/tools/make_cover.py`): title, author, series and number, a genre-appropriate colour palette, 2:3 at 600×900. Save it as the book's `coverFile` and set `"coverGenerated": true`. The site marks a generated cover only with a subtle tooltip.
- **Blurb.** Every book gets a short spoiler-light summary, **paraphrased, never quoted** from jacket copy, and never invented. If no adequate blurb exists, write 2–4 sentences yourself, grounded in real information about that book (Wikipedia, ISFDB notes, reviews, Goodreads descriptions, the author's site). If nothing is known beyond title and series, say honestly where the book sits in the series. Set `"summaryWritten": true` and record the sources in `summarySource` when you have them.
- **Amazon link (`amazonUrl`) on every book.** Use a verified amazon.com product page (`https://www.amazon.com/dp/<ASIN>`) where the ASIN is known (including from Kindle library data). Otherwise use the Kindle search fallback: `https://www.amazon.com/s?k=<url-encoded title + author>&i=digital-text`. Series pages show it as a plain "Amazon" link per book.

## Ownership

Ownership comes from Morten's Amazon Kindle library, mapped in `/workspace/owned-by-series.json` (copied to `data/owned-by-series.json` in the repo). Match titles carefully. An omnibus counts for the books it contains; note that in `ownedNote` when it applies. Never commit the raw purchase export.

## Sources

Usual sources for series lists, first editions, cover artists and facts: ISFDB (isfdb.org), Wikipedia, Open Library, publisher and author sites, Goodreads. Every series page carries a sources note.

## Data format

On the box, each author lives in `/workspace/library/<author-slug>/`:

```
<author-slug>/author.json
<author-slug>/series/<series-slug>.json
<author-slug>/covers/          individual cover images
<author-slug>/stacks/          stacked-cover PNGs used on the main and author pages
<author-slug>/maps/            full-resolution published maps, when any exist
```

Site-level files (box paths; the repo has them in `data/`): `tabs.json` (tab mapping), `recommendations.json` and `recommendations/covers/` (see Recommendations). Main-page extras: `/workspace/library/rows/<author-slug>.json` (optional fallback for author fields such as description and primary genre). The site build also composes a stack from up to three cover files when a series has no `coverStack` yet.

`author.json`:

```json
{
  "name": "Anne McCaffrey",
  "slug": "anne-mccaffrey",
  "authorSort": "McCaffrey, Anne",
  "primaryGenre": "Science Fiction",
  "description": "One or two sentences on their books.",
  "about": ["Optional longer notes for the author page."],
  "standalones": [],
  "series": ["dragonriders-of-pern"]
}
```

`series` is a list of series slugs in first-book-year order. Extra keys (for example leftover `canvasId`) are ignored.

`series/<series-slug>.json` (extra keys such as `pageTitle`, `summary`, `years`, `notes`, `extras`, `ownershipNote`, `coverStack` are allowed and used where present). A book may include `subseries`, shown as a small tag on the series page:

```json
{
  "series": "Dragonriders of Pern",
  "slug": "dragonriders-of-pern",
  "author": "Anne McCaffrey",
  "authorSlug": "anne-mccaffrey",
  "genre": "Science Fantasy",
  "description": "One or two spoiler-free sentences.",
  "firstYear": 1968,
  "maps": [{"title": "Map of Pern", "file": "<path>", "credit": "…", "caption": "…"}],
  "books": [{
    "n": "1",
    "title": "Dragonflight",
    "year": 1968,
    "publisher": "Ballantine",
    "coauthor": null,
    "coverArtist": "John Schoenherr",
    "owned": true,
    "ownedNote": null,
    "subseries": "City Watch",
    "summary": "Paraphrased spoiler-light blurb.",
    "coverFile": "<path to the individual cover>",
    "amazonUrl": "https://www.amazon.com/dp/…",
    "coverGenerated": false,
    "summaryWritten": false
  }],
  "sources": ["https://www.isfdb.org/…"]
}
```

Image paths may be absolute on the box, or relative to the data root in the repo. `coverStack` may be a path string or an object with a `path` / `file` field.

`rows/<author-slug>.json` is optional. When present it should include `name`, `authorSort`, `primaryGenre`, `description`, and `series`: an array of `{ "name", "firstYear", "booksTotal", "booksOwned", "coverStack", "covers" }` sorted by `firstYear`. `covers` is up to three local cover files, first book first, used to compose a stack.

## Build and publish

On the box:

- `site_build/build_site.py` generates the site from the JSON and images (`--data`, `--out`, `--clean`, `--date` for the footer). It resizes covers to 320 px WebP, makes map previews plus a full-resolution copy, and composes a cover stack when one is missing. It warns about missing covers or maps.
- `site_build/check_links.py` confirms that every internal `href` / `src` resolves and that there are no frames, scripts, `target` attributes, `on*` handlers, or canvas links.
- `site_build/stacks.py` composes the fanned three-cover stack.
- `site_build/shots.sh` takes headless-Chrome screenshots (Recommendations tab, a genre tab, an author and a series page; desktop and phone widths) into `/workspace/library/site_shots/`.
- `tools/make_cover.py` generates typographic stand-in covers.
- `site_build/assemble_repo.py` refreshes `repo/data` and `repo/docs` and runs the link checker. It does not run git, and it never copies the Amazon CSV or anything into `docs/` except the generated site (including `.nojekyll`).

After editing data or this documentation, publish with:

```
cd /workspace/library
bash -lc 'python3 site_build/assemble_repo.py; cd repo && git add -A && git commit -qm "<message>" && git push -q'
```

`bash -lc` is required so the GitHub token in the environment variable `GITHUB_SHELF_TOKEN` is available. **Never print, echo or commit that token.** Mention only the variable name if you need to refer to it. The token cannot change GitHub Pages settings; those stay as Morten set them (`main`, `/docs`).

Check after a build that `repo/docs/` still contains only the generated site, not `prompts/` or `rules/`.

## Weekly update

A weekly routine runs on Saturdays at 09:00 (Europe/Copenhagen). It must:

1. Check every author already on the site for new books (and for new series by those authors). Update the JSON, covers, blurbs and Amazon links as usual.
2. Refresh owned marks if a fresh Kindle export is available. Never commit the raw export.
3. Not add new authors to the library. If the library suggests one, list them in the report with a short description and ask. Never re-add anyone on the exclusion list. Romance stays out (books where romance is only a subplot may stay).
4. **Refresh the Recommendations tab.** Section 1 is computed, so new books appear on their own. Review `recommendations.json`: drop picks Morten now owns (series in `unstarted` that gained owned books, new-author picks whose series he now owns), top up `unstarted` to about 10 to 15 and `newAuthors` to about 12 to 20 with verified picks (new picks need a cover, an Amazon link and sources), and keep the "because" reasons accurate. New-author picks are recommendations only.
5. Assemble, link-check, commit and push (same publish flow as above).
6. Report to Morten: new books and series, ownership changes, changes to the recommendations, authors he might want to add, and anything that could not be verified. If nothing changed, say so in one line and do not make an empty commit.

Follow `prompts/weekly-update.md` for the step-by-step wording. If the weekly work is done differently from this brief, update the brief and that prompt before or as you push.
