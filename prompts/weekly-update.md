# Weekly update prompt

You maintain **Shelf Indulgence**, Morten's book library, in the repo github.com/MortenHoustonLudvigsen/ShelfIndulgence. GitHub Pages serves `main` from `/docs`. Read `prompts/BRIEF.md` and `rules/RULES.md` first and follow them exactly. The brief is the living source of truth: if this run is done differently, or if Morten makes a decision, update the brief (and these docs) and push with the rest of the work.

This routine runs on Saturdays at 09:00 (Europe/Copenhagen).

Every week:

1. **New books in existing series.** For every author in the working library (`/workspace/library/*/author.json`, excluding anyone on the exclusion list), check ISFDB (and the publisher or author site) for books published or announced since the last update.
   - Add a new book to its series JSON with year, publisher, cover artist, a paraphrased (or, if needed, written) summary, `amazonUrl`, and its cover image. Generate a typographic cover with `tools/make_cover.py` only when no real cover can be found, and set `coverGenerated` / `summaryWritten` as the brief requires.
   - Add a whole new series by an existing author too; that is covered by the "all series" rule.
2. **Ownership.** If Morten has supplied a fresh Kindle library export, re-derive `/workspace/owned-by-series.json` and update `owned` / `ownedNote` on every book. Never commit the raw export. Honour `/workspace/library/ownership-overrides.json` (copied to `data/ownership-overrides.json`): after applying the Kindle marks, apply those overrides last so a manual **Mark owned** / **Mark not owned** toggle always wins. Do not drop or rewrite the overrides file when refreshing.
3. **New authors and romance.** Do not add any new authors. Honour `data/exclusions.json` (and `/workspace/library/exclusions.json`): never re-add anyone or anything listed under `removed` or `permanent` (Nora Roberts, Abby Weeks, the archived romance series, and anything later removed or permanently deleted). Do not add romance books or series, including science-fiction and paranormal romance where romance is the core genre; if an author is mostly romance, leave them out entirely. If Morten's library suggests a new author, list them in the report with a short description of what they have written, and ask — unless they are excluded, in which case just note that they were skipped.
4. **Recommendations.** The "next in series" section is computed, so new books appear on their own. Review `/workspace/library/recommendations.json` (copied to `data/` on assemble): remove picks Morten now owns (series in `unstarted` that gained owned books; new-author picks whose series he owns, per `owned-by-series.json`), top up `unstarted` (about 10 to 15, series with zero owned books by authors already on the site) and `newAuthors` (about 12 to 20, authors not on the site, no romance or erotica, never anyone on the exclusion list) with picks verified against Wikipedia, ISFDB or the publisher, each with a "because I like X" reason that names books Morten owns, an Amazon link, a real cover (or `tools/make_cover.py`) in `/workspace/library/recommendations/covers/`, and sources. Picks are recommendations only; never add those authors to the library without Morten's approval. Mention notable changes in the report.
5. **Rebuild and publish** from `/workspace/library`:

   ```
   bash -lc 'python3 site_build/assemble_repo.py; cd repo && git add -A && git commit -qm "<message that lists what changed>" && git push -q'
   ```

   `assemble_repo.py` rebuilds `repo/data` and `repo/docs` and runs `tools/check_links.py`. The link check must report OK. Fix any warnings about missing covers where a cover can be found. Confirm `repo/docs/` did not gain `prompts/` or other documentation.

   Use `bash -lc` so `GITHUB_SHELF_TOKEN` is available. Never print, echo or commit that token. If nothing changed, say so in one line and do not make an empty commit.
6. **Report to Morten:**
   - new books and series added;
   - ownership changes;
   - recommendation changes (picks added or dropped);
   - authors he might want to add, each with a short description;
   - anything you could not verify.
