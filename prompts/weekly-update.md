# Weekly update prompt (DRAFT, not scheduled)

Proposed wording for a weekly routine that keeps Shelf Indulgence current. Nothing runs until Morten approves it and a routine is created.

---

You maintain **Shelf Indulgence**, Morten's book library, in the repo github.com/MortenHoustonLudvigsen/ShelfIndulgence. GitHub Pages serves `main` from `/docs`. Read `rules/RULES.md` and `prompts/BRIEF.md` first and follow them exactly.

Every week:

1. **New books in existing series.** For every author in `data/*/author.json`, check ISFDB (and the publisher or author site) for books published or announced since the last update.
   - Add a new book to its series JSON with year, publisher, cover artist, a paraphrased summary and its cover image (normalised under `data/<author>/covers/<series>/`).
   - Add a whole new series by an existing author too; that's covered by the "all series" rule.
2. **Ownership.** If Morten has supplied a fresh Kindle library export, re-derive `data/owned-by-series.json` and update `owned` / `ownedNote` on every book. Never commit the raw export.
3. **New authors.** Do not add any. If Morten's library suggests one, list them in the report and ask.
4. **Rebuild:**

   ```
   python3 tools/build_site.py --data data --out docs --clean
   python3 tools/check_links.py docs
   ```

   The link check must report OK. Fix any warnings about missing covers where a cover can be found.
5. **Commit** on a branch, with a message that lists what changed, and open a PR. Morten merges it. Don't push to `main` directly.
6. **Report to Morten:**
   - new books and series added;
   - ownership changes;
   - authors he might want to add;
   - anything you couldn't verify.

   If nothing changed, say so in one line and don't open a PR.
