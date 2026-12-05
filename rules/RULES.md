# Shelf Indulgence: library rules

Every rule Morten has set for the library. When a rule here and an older note disagree, this file and `prompts/BRIEF.md` win together: the brief is the living source of truth. If Morten makes a decision, or if the work is done differently from what the brief says, update the brief (and this file and `prompts/weekly-update.md` as needed) and push. Do not leave the docs stale.

## Name and structure
1. The library is called **Shelf Indulgence**. Never "My Library", including back links and breadcrumbs.
2. It is a simple **static HTML site**: no frames, no JavaScript, no `target` attributes. GitHub Pages serves `main` `/docs` of MortenHoustonLudvigsen/ShelfIndulgence at https://mortenhoustonludvigsen.github.io/ShelfIndulgence/.
3. It has **three levels**:
   - the main page (`index.html`);
   - one page per author (`authors/<author>.html`);
   - one page per series (`series/<author>/<series>.html`).
4. Breadcrumbs follow those levels: "Shelf Indulgence › Author › Series".

## Main page
5. The main page is a row of **tabs**, one HTML page per tab with the same tab bar on each (current tab highlighted with `aria-current`, bar scrolls sideways on phones; no scripts). **Recommendations** is the first tab (`index.html`); the rest are genre tabs (`genre-<slug>.html`).
6. The tab mapping is defined in `tabs.json` (editable). Several primary genres are merged into each tab so there are only about five or six genre tabs. A genre that no tab claims goes to an "Other" tab and the build warns.
7. Keep each genre tab **compact**. Authors are grouped by their **primary genre** and, within a genre, sorted by **surname** (`authorSort`, "Last, First").
8. Under each author, show a **strip of their series ordered by the year the first book came out** (oldest first). Each series gets the same stacked-cover image the author page uses, plus its first year and an owned/total count.

## Recommendations tab
9. Section 1 (computed): unowned books in series where at least one book is owned, newest first, each linking to its series page and Amazon. Flag books from the last two years as "New" and unpublished ones as "Upcoming".
10. Section 2 (curated, `unstarted` in `recommendations.json`): about 10 to 15 series with zero owned books by authors already on the site, each with a one-line reason.
11. Section 3 (curated, `newAuthors`): about 12 to 20 picks from authors **not** on the site, each with the first book, year, a two-sentence description, a "because I like X" reason, an Amazon link, a cover and sources. Verify every fact. **No romance or erotica**, never an author Morten already owns, and never anyone on the exclusion list. These are suggestions only: **an author is added to the library only after Morten approves.**
12. Refresh the recommendations in the weekly update.

## Authors
13. An author's **primary genre** is the genre they wrote the most books in.
14. **Ask Morten before adding a new author.** Give each candidate a short description of what they have written, so he remembers them. Do not add anyone on your own initiative.
15. When an author is added, **add every series they wrote**, not just the ones Morten owns — except romance, which is never included.
    - Fold tiny related sub-series into the parent series where ISFDB groups them.
    - Gather one-book "series" on a single "<Author>: Single-Book Series" page if needed.
16. **No romance books.** Do not include romance, including science-fiction and paranormal romance where romance is the core genre. If an author writes mostly romance, leave them out entirely. Otherwise drop only their romance series. Park removed author or series data on the box under `/workspace/library/_removed/` and keep it out of the public repo. **Books where romance is only a subplot stay.** On 5 December 2026 Morten chose to keep Jenny Schwartz's borderline series (Faerene Apocalypse, The Adventures of a Xeno-Archaeologist, Uncertain Sanctuary, Hidden Sanctuary, The Delphic Dame, The Troll Bridge) and removed Abby Weeks entirely (erotic romance). The same rule applies to recommendations: never recommend romance or erotica.
17. Leave out standalone novels and anthologies the author only contributed a story to. An author page may list their standalones as a short text list, without pages.
18. Very prolific authors still get every series covered, with shorter summaries. Group huge universes sensibly (Valdemar, Humanx Commonwealth and similar), and split a series across pages if it is too big for one. Examples: Mercedes Lackey, Alan Dean Foster, David Weber, Terry Pratchett. Exception (5 December 2026): Morten asked for Discworld to be kept as one series, listed in publication order, with a per-book `subseries` tag rather than separate sub-series pages.
19. On an author page, group the series by genre and, within a group, sort them by first-book year, then by title ignoring a leading "The", "A" or "An".
20. **Exclusion list — do not add or re-add:**
    - **Nora Roberts**, removed at Morten's request on 5 December 2026. Her data is set aside on the box under `/workspace/library/_removed/nora-roberts/` and must stay out of the public repo. The weekly check must not put her back.

## Series pages
21. List **all books** in publication or series order. For each book give:
    - first-edition cover (the earliest scan available, noted as such);
    - year;
    - edition or publisher;
    - co-author;
    - cover artist, if known;
    - a sub-series tag, when the book has a `subseries` field;
    - a short spoiler-light paraphrased blurb;
    - an Amazon link.
22. **Missing cover → generate one.** If no real cover scan can be found, generate a simple, tasteful typographic cover with `tools/make_cover.py`: title, author, series and number, genre palette, 2:3 at 600×900. Save it as the book's `coverFile` and set `"coverGenerated": true`. The site marks it only with a subtle tooltip.
23. **Thin or generic summary → write a proper blurb.** It should be 2–4 sentences, spoiler-light, and grounded in real information about that book (Wikipedia, ISFDB notes, reviews, Goodreads descriptions, the author's site). Paraphrase, never quote jacket copy, and never invent plot facts. If nothing is known beyond the title and series, say honestly where the book sits in the series. Set `"summaryWritten": true` and note the sources in `summarySource`.
24. **Amazon link on every book (`amazonUrl`).**
    - A verified amazon.com product page (`https://www.amazon.com/dp/<ASIN>`) where the ASIN is known (including from Kindle library data).
    - Otherwise a search URL: `https://www.amazon.com/s?k=<url-encoded title + author>&i=digital-text`.
    - Series pages show it as a plain "Amazon" link per book, which opens in the same tab.
25. **Mark ownership** on every book (OWNED / NOT OWNED). Include a "Which ones I own" table.
    - Ownership comes from Morten's Kindle library, mapped in `data/owned-by-series.json`. Match carefully.
    - An omnibus counts for the books it contains; note it when that applies.
    - Never commit the raw Kindle export CSV.
26. **Add maps only if a real published map exists.** Never invent or generate one. Credit the source, and keep a full-resolution copy that a plain link opens.
27. **Summaries are paraphrased** and spoiler-light. Base them on publisher, Open Library or author-site text, but never copy jacket text word for word and never invent facts.
28. Every page carries a **sources** note.
    - Usual sources: ISFDB, Wikipedia, Open Library, publisher and author sites, Goodreads.

## Links and publishing
29. Every in-library link is a **plain relative `<a href>` that opens in the same tab**. No `target`, no JavaScript, no iframes, no `on*` handlers, no `grokbot://` URLs, and no canvas or cursor.com links. The whole row or card is the link.
30. The site is private in spirit. Every page has `<meta name="robots" content="noindex">`, and `robots.txt` disallows all.
31. Every page footer shows the date the site was last updated.
32. Prompts and documentation live in the repo (`prompts/`, `rules/`, `README.md`) but must not be copied into `docs/`.
33. **Publish** from `/workspace/library` with `site_build/assemble_repo.py`, then `git commit` and `git push` in `repo/`. Use `bash -lc` so the token in `GITHUB_SHELF_TOKEN` is available. Never print, echo or commit that token.

## Weekly update
34. A routine runs on **Saturdays at 09:00** (Europe/Copenhagen): check every author's series for new books, update the JSON, refresh owned marks, rebuild, link-check and push. Refresh the Recommendations tab too. Do not add new authors to the library, romance books or series, or anyone on the exclusion list; ask Morten instead. See `prompts/weekly-update.md`.

## Living brief
35. `prompts/BRIEF.md` is the living source of truth. Update it (and this file) and push whenever Morten makes a decision or anything is done differently.
