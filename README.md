# Shelf Indulgence

This is Morten's personal book library as a static website: authors, every series they wrote (except romance), every book with its first-edition cover, what he owns, and real maps where they exist. Romance is out of scope, including science-fiction and paranormal romance where romance is the core genre; authors who write mostly romance are left out entirely. GitHub Pages serves it from `docs/`.

- `index.html` is the **Recommendations** tab: unowned books in series I have started (grouped by genre, author and series), series I have not started by authors already here, and new authors worth trying (from `data/recommendations.json`).
- `genre-<group>.html` (every author in a main genre, grouped by sub-genre) and `genre-<group>-<sub>.html` (one sub-genre) are reached from the left navigation (`groups` in `data/tabs.json`). Authors are grouped by primary genre, sorted by surname, with a strip of series ordered by first publication year. The tabs are separate pages sharing a tab bar, so the tab bar itself needs no JavaScript.
- `archive.html` is the **Archive** tab: authors, series, books and recommendations removed from the live shelves, each with Restore and Delete permanently links.
- `settings.html` is a small **Settings** page (linked in the footer, not a tab) where a GitHub token can be saved in this browser so action links can create issues without opening the form.
- Every page has a header **search** box. With JavaScript, it searches authors, series and books as you type; without it, the form is a harmless GET.
- `authors/<author>.html` lists all of that author's series.
- `series/<author>/<series>.html` shows the books, covers, OWNED badges, summaries, maps, a "which ones I own" table and sources.

The site is plain HTML and CSS: relative links that open in the same tab, with no iframes or trackers, and no JavaScript except three small files: `assets/actions.js` (one-click issue actions when a token is saved in Settings), `assets/search.js` (as-you-type search in the header) and `assets/view.js` (the Books I own / All books toggle, sorting, hide completed series and live updates; everything is shown without JavaScript). Pages carry `noindex` and `robots.txt` disallows crawlers. Small Remove links open a pre-filled GitHub issue (assigned to MortenHoustonLudvigsen) so an item can be taken off the shelf; the Archive tab can restore it or delete it permanently. On the Recommendations tab, an Add author link next to each new-author pick is Morten's approval to add that author to the library. Each book has a Mark owned or Mark not owned link that opens a pre-filled issue to toggle whether I own it.

## Layout

| Path | What |
|---|---|
| `docs/` | **Generated site only**, served by GitHub Pages (`main` / `/docs`). Has an empty `.nojekyll`. Don't edit it by hand. |
| `data/<author>/author.json` | Author: name, sort key, primary genre, description, standalones, series slugs in first-year order. |
| `data/<author>/series/<series>.json` | Series: books, ownership, summaries, maps, sources. |
| `data/<author>/covers/`, `maps/`, `stacks/` | Source images: covers normalised to at most 600 px wide, maps at full resolution, stacked-cover PNGs. |
| `data/tabs.json` | `groups`: left navigation (main genres and their sub-genre items). `tabs`: filter chips for Next in series. Edit to regroup. |
| `data/recommendations.json`, `data/recommendations/covers/` | Curated recommendations (series not started, new authors not in the library) and their covers. New-author picks are suggestions only. |
| `data/exclusions.json` | Items hidden from the live shelves: `removed` (in the Archive, restorable) and `permanent` (deleted from the Archive; never re-add). |
| `data/archive/` | Archived author, series, book and recommendation data (same JSON shape plus `_archive.json` metadata) for the Archive tab. |
| `data/rows/*.json` | Main-page rows from the earlier canvas version, used as a fallback for author fields. |
| `data/owned-by-series.json` | Ownership derived from the Kindle library (series → owned titles). The raw purchase export is deliberately left out. |
| `data/ownership-overrides.json` | Manual **Mark owned** / **Mark not owned** toggles from the site. Applied last, after Kindle marks, so they always win. |
| `tools/` | Site generator, stylesheet, link checker, `actions.js` (one-click issue actions), screenshot script, `make_cover.py` (typographic stand-in covers) and helpers. |
| `docs/settings.html`, `docs/assets/actions.js` | Generated Settings page and the actions script. Don’t edit them by hand. |
| `docs/search-index.json`, `docs/assets/search.js` | Generated search index and the header search script. Don’t edit them by hand. |
| `docs/assets/view.js`, `docs/version.json` | The view script and the current build id (the open page polls it every 15 s). Don’t edit them by hand. |
| `rules/RULES.md` | All library rules. Read them before changing data. |
| `prompts/` | Worker brief (`BRIEF.md`) and the draft weekly-update prompt. |

## Rebuild

Needs Python 3.9+ and Pillow (`pip install pillow`).

```
python3 tools/build_site.py --data data --out docs --clean --date "5 December 2026"
python3 tools/check_links.py docs
```

- `--data` is the data root (folders of `author.json` plus `series/`).
- `--out` is the output folder.
- `--clean` wipes the output first.
- `--date` sets the "last updated" date in the footer (default: today).

The build turns covers into 320 px WebP, makes map previews plus a full-resolution copy, and composes a cover stack for any series that lacks one. It prints a warning for every missing cover or map.

`check_links.py` confirms that every internal `href`/`src` resolves and that there are no frames, unexpected scripts, unexpected `target` attributes, `on*` handlers or canvas links. It allows the scripts `assets/actions.js`, `assets/search.js` and `assets/view.js`, plus `search-index.json` and `version.json`, and still fails on any other script. It also checks that Remove / Restore / Delete permanently / Add author / Mark owned links are well-formed GitHub new-issue URLs (assignee, label, title and body) with `target="_blank" rel="noopener"`.

`tools/shots.sh` takes headless-Chrome screenshots of a few pages. Edit the paths at its top first.

## Data format

`author.json`:
```json
{"name": "Anne McCaffrey", "authorSort": "McCaffrey, Anne", "primaryGenre": "Science Fiction",
 "description": "…", "standalones": ["…"], "series": ["dragonriders-of-pern", "…"]}
```

`series/<slug>.json` (extra keys are allowed and ignored or used where present: `pageTitle`, `summary`, `years`, `notes`, `extras`, `ownershipNote`, `coverStack`):
```json
{"series": "Dragonriders of Pern", "author": "Anne McCaffrey", "authorSlug": "anne-mccaffrey",
 "genre": "Science Fantasy", "description": "…", "firstYear": 1968,
 "maps": [{"title": "Map of Pern", "file": "anne-mccaffrey/maps/pern-combined-hd.jpg", "credit": "…", "caption": "…"}],
 "books": [{"n": "1", "title": "Dragonflight", "year": 1968, "publisher": "Ballantine", "coauthor": null,
            "coverArtist": "John Schoenherr", "owned": true, "ownedNote": null, "summary": "…",
            "coverFile": "anne-mccaffrey/covers/dragonriders-of-pern/01-dragonflight.jpg"}],
 "sources": ["ISFDB https://www.isfdb.org/…"]}
```
Image paths are relative to `data/`. Absolute paths also work.

The optional per-book fields are:
- `amazonUrl`: shown as a plain "Amazon" link;
- `coverGenerated`: the cover is a typographic stand-in from `tools/make_cover.py`, and gets a subtle tooltip;
- `summaryWritten` plus `summarySource`: the blurb was written for the library from the listed sources, and gets a subtle tooltip.

## Publish

1. Commit everything (`data/`, `tools/`, `docs/`, `rules/`, `prompts/`, this README) and push to `main`.
2. In the repo settings, under **Pages**, set Source to *Deploy from a branch*, Branch `main`, folder `/docs`.
3. The site appears at `https://mortenhoustonludvigsen.github.io/ShelfIndulgence/`.

All links are relative, so the site works under that sub-path and on a custom domain alike.

Note that `noindex` keeps search engines away, but the site is still public to anyone with the URL. Serving Pages from a private repository needs a paid GitHub plan, and even then the site itself stays public.
