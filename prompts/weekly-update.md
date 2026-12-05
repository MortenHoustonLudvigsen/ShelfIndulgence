# Weekly update prompt

You maintain **Shelf Indulgence**, Morten's book library. Read this file fully, then follow it.

Weekly refresh of Morten's Shelf Indulgence library site (static site built from JSON in /workspace/library, published from /workspace/library/repo to MortenHoustonLudvigsen/ShelfIndulgence via GitHub Pages).

1. Read repo/prompts/BRIEF.md, repo/rules/RULES.md, SITE.md and repo/prompts/weekly-update.md first; the brief wins on conflicts.
2. For every author on the site, check all their series and standalones for books published or officially announced with a release date that are missing (including brief-approved continuations and new series by existing authors). Use reliable sources; no rumours.
3. Add new books to the brief's standard (order/year, upcoming flag, real or generated cover, 2–4 sentence paraphrased blurb, Amazon /dp/ or search fallback). No romance-core books, never re-add anything in exclusions.json or data/archive/, and never add new authors (only suggest them in Recommendations).
4. Refresh owned marks from the Kindle data, then apply data/ownership-overrides.json last.
5. Refresh recommendations.json (next or unread books in started series, unstarted series by site authors, new-author picks), honour exclusions, and drop picks whose author is on the site.
6. If anything changed: add a dated line to the brief log, pull with --rebase, assemble, commit 'Weekly update <date>', push; the link check must pass and the data/ ls-tree count must not drop; wait if another change is in progress; never print GITHUB_SHELF_TOKEN.
7. Report briefly in chat (new books by series with dates, ownership changes, rec changes); if nothing changed, stay silent.

The numbered list above is the procedure. The notes below only spell out paths, commands and edge cases; they do not add requirements. If they conflict with the brief or with the seven steps, the brief and the seven steps win.

## Detailed notes

Work on the box under `/workspace/library`. Live author data is `/workspace/library/<author-slug>/`. The public repo is `/workspace/library/repo`. Do not start `assemble_repo.py`, commit or push while another change is in progress (for example an issue-driven author add). Wait until that work has been committed and pushed.

**Step 1.** Read `/workspace/library/repo/prompts/BRIEF.md`, `/workspace/library/repo/rules/RULES.md`, `/workspace/library/SITE.md` and this file. The brief is the living source of truth.

**Steps 2–3. New books.** For every author already on the site (`/workspace/library/*/author.json`, excluding anyone in `exclusions.json` under `removed` or `permanent`, and ignoring `repo/` and `site/`), check all of their series and standalones for books that have been published, or officially announced with a release date, and are missing from the JSON. Include brief-approved continuations and new series by those existing authors. Usual sources: ISFDB, Wikipedia, the publisher or author site. No rumours.

Add each new book in series order with year, an upcoming flag when it is announced but not yet out, a real first-edition cover or a typographic cover from `tools/make_cover.py` (`coverGenerated: true` only when no real cover can be found), a 2–4 sentence spoiler-light paraphrased blurb (`summaryWritten` / `summarySource` as the brief requires), and `amazonUrl` (a verified `https://www.amazon.com/dp/<ASIN>` or the Kindle search fallback). Do not add romance-core books (science-fiction and paranormal romance where romance is the core genre are out; a romantic subplot may stay). Never re-add anything listed in `exclusions.json` or stored in `data/archive/` (on the box: `/workspace/library/exclusions.json` and `/workspace/library/archive/`). Never add new authors to the library; only suggest them in Recommendations and in the report.

**Step 4. Ownership.** If a fresh Kindle export is available, re-derive `/workspace/owned-by-series.json` and update `owned` / `ownedNote` on every book. Never commit the raw export. Then apply `/workspace/library/ownership-overrides.json` (copied to `data/ownership-overrides.json`) **last**, so a manual Mark owned / Mark not owned toggle always wins over the Kindle data. Do not drop or rewrite the overrides file when refreshing.

**Step 5. Recommendations.** Review `/workspace/library/recommendations.json`. "Next in series" is computed (next or unread books in started series). Top up and clean `unstarted` (unstarted series by authors already on the site) and `newAuthors` (authors not on the site). Honour `exclusions.json`. Drop any new-author pick whose author is now on the site, and drop unstarted picks once he owns a book in that series. New picks need a "because I like X" reason, an Amazon link, a real or generated cover in `/workspace/library/recommendations/covers/`, and sources. Picks are recommendations only.

**Step 6. Publish**, only if something changed. Add a dated line to the brief log in `repo/prompts/BRIEF.md`. Then, from `/workspace/library`:

```
git -C repo pull --rebase
cd /workspace/library && bash -lc 'set -e; python3 site_build/assemble_repo.py; cd repo; git add -A; git commit -qm "Weekly update <date>"; n=$(git ls-tree -d --name-only HEAD data/ | wc -l); o=$(git ls-tree -d --name-only origin/main data/ | wc -l); test "$n" -ge "$o"; test -f docs/index.html; git push -q'
```

`assemble_repo.py` rebuilds `repo/data` and `repo/docs` and runs the link checker. It must exit non-zero on any failure, and it must refuse to replace `data/` with a tree that has fewer immediate subdirectories than `origin/main`. The publish command above (`set -e`, then a count check against `origin/main` and a check that `docs/index.html` exists) is the only allowed publish path; do not push if those tests fail. Confirm `repo/docs/` did not gain `prompts/` or other documentation. Use `bash -lc` so `GITHUB_SHELF_TOKEN` is available. **Never print, echo or commit that token.** If another change is in progress, wait. If nothing changed, do not commit, and stay silent.

**Step 7. Report** in chat: new books by series with dates, ownership changes, and recommendation changes. If nothing changed, stay silent.
