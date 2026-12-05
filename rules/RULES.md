# Shelf Indulgence: library rules

Every rule Morten has set for the library. When a rule here and an older note disagree, this file and `prompts/BRIEF.md` win together: the brief is the living source of truth. If Morten makes a decision, or if the work is done differently from what the brief says, update the brief (and this file and `prompts/weekly-update.md` as needed) and push. Do not leave the docs stale.

## Name and structure
1. The library is called **Shelf Indulgence**. Never "My Library", including back links and breadcrumbs.
2. It is a simple **static HTML site**: no frames, no JavaScript except the deferred scripts `assets/actions.js` (decision of 5 December 2026; Morten approved “Yes, allow the script and token.”) `assets/search.js` (also 5 December 2026; Morten approved a client-side as-you-type search) and `assets/view.js` (also 5 December 2026; Morten chose static pages with dynamic touches on top, not an SPA), and no `target` attributes except on GitHub issue links (also 5 December 2026). GitHub Pages serves `main` `/docs` of MortenHoustonLudvigsen/ShelfIndulgence at https://mortenhoustonludvigsen.github.io/ShelfIndulgence/.
3. It has **three levels**:
   - the main page (`index.html`);
   - one page per author (`authors/<author>.html`);
   - one page per series (`series/<author>/<series>.html`).
4. Breadcrumbs follow those levels: "Shelf Indulgence › Author › Series".

## Main page
5. Navigation is a static **left nav** on every page (decision of 5 December 2026; it replaces the tab bar). **Recommendations** is the first main item (`index.html`) with sub items Next in series, Not started and New authors; the main genres (Science Fiction, Fantasy, Historical & Other) are main items with one sub item per authors' primary genre; **Archive** is the last item. Labels are short, with the full name in a `title` tooltip and in the page heading. The selected item (and its expanded group) is in the HTML: genre pages select themselves, an author page selects the author's primary genre and sub-genre, a series page selects the series' own genre if it has a sub item and otherwise the author's, and Archive selects Archive. On phones the nav is a CSS-only menu drawer. No JavaScript is needed for any of it.
6. The nav is defined by `groups` in `tabs.json` (editable). Every primary genre with authors gets a sub item, so no author is unreachable; a genre that no group claims is added to the last group and the build warns. The old `tabs` list only defines the filter chips on Next in series.
7. Keep each genre page **compact**. A main genre page lists all its authors grouped by sub-genre; a sub-genre page lists just that sub-genre. Authors are sorted by **surname** (`authorSort`, "Last, First").
8. Under each author, show a **strip of their series ordered by the year the first book came out** (oldest first). Each series gets the same stacked-cover image the author page uses, plus its first year and an owned/total count.

## Recommendations tab
9. Section 1 (computed): one compact row per started series that still has unowned books. The row names the next unowned book (title, number, year, Amazon) and shows a horizontal strip of covers of the unowned books (first three side by side, later covers overlapping, left cover on top). Split into **Out now** and **Coming soon** (a series whose next book is upcoming or announced goes under Coming soon, soonest first). Without JavaScript the list is sorted by author surname. `view.js` adds genre-tab filter chips and sort (author, series, or most books behind). Decision of 5 December 2026 (overview).
10. Section 2 (curated, `unstarted` in `recommendations.json`): about 10 to 15 series with zero owned books by authors already on the site, each with a one-line reason.
11. Section 3 (curated, `newAuthors`): about 12 to 20 picks from authors **not** on the site, each with the first book, year, a two-sentence description, a "because I like X" reason, an Amazon link, a cover and sources. Verify every fact. **No romance or erotica**, never an author Morten already owns, and never anyone on the exclusion list. These are suggestions only: **an author is added to the library only after Morten approves.** Clicking the **Add author** link on a pick counts as that approval.
12. Refresh the recommendations in the weekly update.

## Authors
13. An author's **primary genre** is the genre they wrote the most books in.
14. **Ask Morten before adding a new author.** Give each candidate a short description of what they have written, so he remembers them. Do not add anyone on your own initiative.
15. When an author is added, **add every series they wrote**, not just the ones Morten owns — except romance, which is never included.
    - Fold tiny related sub-series into the parent series where ISFDB groups them.
    - Gather one-book "series" on a single "<Author>: Single-Book Series" page if needed.
16. **No romance books.** Do not include romance, including science-fiction and paranormal romance where romance is the core genre. If an author writes mostly romance, leave them out entirely. Otherwise drop only their romance series. Removed romance authors and series go into `data/archive/` and `exclusions.json`. **Books where romance is only a subplot stay.** On 5 December 2026 Morten chose to keep Jenny Schwartz's borderline series (Faerene Apocalypse, The Adventures of a Xeno-Archaeologist, Uncertain Sanctuary, Hidden Sanctuary, The Delphic Dame, The Troll Bridge) and removed Abby Weeks entirely (erotic romance). The same rule applies to recommendations: never recommend romance or erotica.
17. Leave out standalone novels and anthologies the author only contributed a story to. An author page may list their standalones as a short text list, without pages.
18. Very prolific authors still get every series covered, with shorter summaries. Group huge universes sensibly (Valdemar, Humanx Commonwealth and similar), and split a series across pages if it is too big for one. Examples: Mercedes Lackey, Alan Dean Foster, David Weber, Terry Pratchett. Exception (5 December 2026): Morten asked for Discworld to be kept as one series, listed in publication order, with a per-book `subseries` tag rather than separate sub-series pages.
19. On an author page, group the series by genre and, within a group, sort them by first-book year, then by title ignoring a leading "The", "A" or "An".
20. **Exclusion list** (`data/exclusions.json`, copied from `/workspace/library/exclusions.json`). The build hides anything listed under `removed` or `permanent`. `removed` items live in `data/archive/` and appear only on the Archive tab; they can be restored. `permanent` items were deleted from the archive; the weekly check must never re-add them. Seeded 5 December 2026: Nora Roberts (removed on request), Abby Weeks (erotic romance), Jenny Schwartz's romance series, and Melanie Rawn's Spellbinder. Discworld sub-series were merged, not archived.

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
    - Ownership comes from Morten's Kindle library, mapped in `data/owned-by-series.json`. Match carefully. Manual toggles in `data/ownership-overrides.json` are applied last and always win (decision of 5 December 2026).
    - An omnibus counts for the books it contains; note it when that applies.
    - Never commit the raw Kindle export CSV.
26. **Add maps only if a real published map exists.** Never invent or generate one. Credit the source, and keep a full-resolution copy that a plain link opens.
27. **Summaries are paraphrased** and spoiler-light. Base them on publisher, Open Library or author-site text, but never copy jacket text word for word and never invent facts.
28. Every page carries a **sources** note.
    - Usual sources: ISFDB, Wikipedia, Open Library, publisher and author sites, Goodreads.

## Links and publishing
29. Every in-library link is a **plain relative `<a href>` that opens in the same tab**. No `target` (except as below), no JavaScript except `assets/actions.js`, `assets/search.js` and `assets/view.js`, no iframes, no `on*` handlers, no `grokbot://` URLs, and no canvas or cursor.com links. The whole row or card is the link. Remove / Restore / Delete permanently / Add author / Mark owned / Mark not owned links are also plain `<a>` tags and must never be nested inside another `<a>`. Exception (5 December 2026): those GitHub issue links open in a **new tab** (`target="_blank" rel="noopener"`). All other navigation stays in the same tab. A second exception (5 December 2026, with Morten’s approval): if a token is saved on the Settings page, `assets/actions.js` (included on every page with `defer`) intercepts those issue links and creates the issue through the GitHub API instead of opening the form. With no token, the links behave as before. Settings (`settings.html`) is linked small in the footer, not as a tab. A further exception (5 December 2026, with Morten’s approval): every page includes a header search form; `assets/search.js` (deferred) lazy-loads `search-index.json` and offers as-you-type results. Without JavaScript the form is a harmless GET. A further exception (5 December 2026, with Morten’s choice of static pages plus dynamic touches): `assets/view.js` provides the header Books I own / All books toggle (default Books I own, saved in `localStorage`), genre-tab sort and genre filter, a Hide completed series option, instant Mark owned / not owned flips, and freshness checks. The toggle hides unowned books, then empty series, then empty authors on genre tabs, author pages and series pages; it never applies to Recommendations, Next in series or Archive. Everything is shown without JavaScript. `view.js` is the only script loaded without `defer` (so there is no flash of unowned content), makes only same-origin requests (`version.json`), and polls it every 15 seconds while the tab is visible, reloading on a new build unless the search box is focused or an issue send is pending.
30. The site is private in spirit. Every page has `<meta name="robots" content="noindex">`, and `robots.txt` disallows all.
31. Every page footer shows the date the site was last updated, and a small Settings link.
32. Prompts and documentation live in the repo (`prompts/`, `rules/`, `README.md`) but must not be copied into `docs/`.
33. **Publish** only with this command, after `git -C repo pull -q --rebase` and under the shared lock. Use `bash -lc` so the token in `GITHUB_SHELF_TOKEN` is available. Never print, echo or commit that token. `assemble_repo.py` must exit non-zero on any failure and must refuse a `data/` tree smaller than `origin/main`. The command itself must not push if the committed `data/` ls-tree count is below `origin/main`, or if `docs/index.html` is missing.

    ```
    cd /workspace/library && bash -lc 'set -e; python3 site_build/assemble_repo.py; cd repo; git add -A; git commit -qm "..."; n=$(git ls-tree -d --name-only HEAD data/ | wc -l); o=$(git ls-tree -d --name-only origin/main data/ | wc -l); test "$n" -ge "$o"; test -f docs/index.html; git push -q'
    ```

## Remove, restore, delete and add
34. Decision of 5 December 2026. A small muted **Remove** link appears on every author, series, book and recommendation. Clicking it opens a pre-filled GitHub issue (`assignees=MortenHoustonLudvigsen`, `labels=remove`, title and a fenced `shelf-remove` body). The routine *Shelf Indulgence remove requests* handles issues assigned to Morten: move the item to `data/archive/`, add it to `exclusions.json` `removed`, rebuild, push, and close the issue. Only act on issues Morten opened.
35. The **Archive** tab lists archived items (name, type, date, reason, thumbnail) with **Restore** (`labels=restore`, `shelf-restore`) and **Delete permanently** (`labels=delete`, `shelf-delete`) links, plus a short warning next to permanent deletion.
    - Restore moves the item back and clears the `removed` exclusion.
    - Delete permanently removes it from the archive and adds it to `exclusions.json` `permanent`, so the weekly check will never re-add it.
36. `check_links.py` must accept these GitHub issue URLs only when they are well-formed (assignee, label `remove`/`restore`/`delete`/`add`/`ownership`, title, body) and must still require every internal link to resolve. It allows the deferred scripts `assets/actions.js` (and the Settings page’s use of it) and `assets/search.js`, plus `assets/view.js` (the only one without `defer`), `search-index.json` and `version.json`, and must still fail on any other script, frames or inline handlers. It must check that every URL in the search index resolves, including book-row anchors.
37. **Add author** (5 December 2026). Each pick in "New authors and series I might like" has an **Add author** link (a small positive link, not grey like Remove) that opens a pre-filled issue (`assignees=MortenHoustonLudvigsen`, `labels=add`, title `Add author: <Name>`, fenced `shelf-add` body with `type`, `name`, `slug` and `recommendation id`). **Clicking Add counts as Morten's approval** to add that author. The routine builds the author fully as the brief requires (every series except romance, owned flags, covers, blurbs, Amazon links, tab mapping), removes the pick from `recommendations.json`, rebuilds, pushes, and closes the issue.

38. **Ownership toggle** (5 December 2026). Every book on a series page, and every book row that shows an owned state (including Recommendations "Next in series"), has a **Mark owned** or **Mark not owned** link next to Remove. It opens a pre-filled issue (`assignees=MortenHoustonLudvigsen`, `labels=ownership`, title prefix exactly `Mark owned:` or `Mark not owned:`, fenced `shelf-own` body with `type: book`, author, series, book, and `owned: true|false` as the desired new state). The routine writes `data/ownership-overrides.json` (book id → `{owned, date, issue}`). The build and any Kindle refresh apply that file last, so manual toggles always win. Overrides are reflected in badges, owned/total counts and Recommendations (an owned book leaves Next in series; a not-owned one can enter it).

## Weekly update
39. A routine runs on **Saturdays at 09:00** (Europe/Copenhagen): check every author's series for new books, update the JSON, refresh owned marks (honouring `ownership-overrides.json` last), rebuild, link-check and push. Refresh the Recommendations tab too. Do not add new authors to the library, romance books or series, or anyone or anything on the exclusion list (`removed` or `permanent`); ask Morten instead. See `prompts/weekly-update.md`.

## Living brief
40. `prompts/BRIEF.md` is the living source of truth. Update it (and this file) and push whenever Morten makes a decision or anything is done differently.
