# Shelf Indulgence: library rules

Every rule Morten has set for the library, gathered from the worker brief (`prompts/BRIEF.md`) and his messages. When a rule here and an older note disagree, this file wins.

## Name and structure
1. The library is called **Shelf Indulgence**. Never "My Library", including back links and breadcrumbs.
2. It has **three levels**:
   - the main page (`index.html`);
   - one page per author (`authors/<author>.html`);
   - one page per series (`series/<author>/<series>.html`).
3. Breadcrumbs follow those levels: "Shelf Indulgence › Author › Series".

## Main page
4. Keep it **compact**. Authors are grouped into sections by their **primary genre**.
5. Within each genre, sort authors by **surname** (`authorSort`, "Last, First").
6. Under each author, show a **strip of their series ordered by the year the first book came out** (oldest first). Each series gets the same stacked-cover image the author page uses, plus its first year and an owned/total count.

## Authors
7. An author's **primary genre** is the genre they wrote the most books in.
8. **Ask Morten before adding a new author.** Don't add anyone on your own initiative.
9. When an author is added, **add every series they wrote**, not just the ones Morten owns.
   - Fold tiny related sub-series into the parent series where ISFDB groups them.
   - Gather one-book "series" on a single "<Author>: Single-Book Series" page if needed.
10. Leave out standalone novels and anthologies the author only contributed a story to. An author page may list their standalones as a short text list, without pages.
11. Very prolific authors still get every series covered, with shorter summaries. Group huge universes sensibly (Discworld, Valdemar, Humanx Commonwealth and similar), and split a series across pages if it's too big for one.
12. On an author page, group the series by genre and sort them by series name, ignoring a leading "The".

## Series pages
13. List **all books** in publication or series order. For each book give:
    - first-edition cover (the earliest scan available, noted as such);
    - year;
    - edition or publisher;
    - co-author;
    - cover artist, if known.
14. **Missing cover → generate one.** If no real cover scan can be found, generate a simple, tasteful typographic cover with `tools/make_cover.py`: title, author, series and number, genre palette, 2:3 at 600×900. Save it as the book's `coverFile` and set `"coverGenerated": true`. The site marks it only with a subtle tooltip.
15. **Thin or generic summary → write a proper blurb.** It should be 2–4 sentences, spoiler-light, and grounded in real information about that book (Wikipedia, ISFDB notes, reviews, Goodreads descriptions, the author's site). Paraphrase, and never invent plot facts. If nothing is known beyond the title and series, say honestly where the book sits in the series. Set `"summaryWritten": true` and note the sources in `summarySource`.
16. **Amazon link on every book (`amazonUrl`).**
    - Owned books: use the ASIN from the Kindle library data if it has one (`https://www.amazon.com/dp/<ASIN>`).
    - Otherwise, a verified amazon.com product page (`/dp/<ASIN>`).
    - If neither can be verified, a search URL: `https://www.amazon.com/s?k=<url-encoded title + author>&i=digital-text`.
    - Series pages show it as a plain "Amazon" link per book, which may open in the same tab.
17. **Mark ownership** on every book (OWNED / NOT OWNED). Include a "Which ones I own" table.
    - Ownership comes from Morten's Kindle library, mapped in `data/owned-by-series.json`. Match carefully.
    - An omnibus counts for the books it contains; note it when that applies.
18. **Add maps only if a real published map exists.** Never invent or generate one. Credit the source, and keep a full-resolution copy that a plain link opens.
19. **Summaries are paraphrased** and spoiler-light. Base them on publisher, Open Library or author-site text, but never copy jacket text word for word and never invent facts.
20. Every page carries a **sources** note.
    - Usual sources: ISFDB, Wikipedia, Open Library, publisher and author sites, Goodreads.

## Links and publishing
21. Every link is a **plain link that opens in the same tab**:
    - static site: relative `<a href>` with no `target`, no JavaScript and no iframes;
    - canvases: the frame blocks same-tab links, which is one reason the library moved to a static site.
22. The site is private in spirit. Every page has `<meta name="robots" content="noindex">`, and `robots.txt` disallows all.
23. Every page footer shows the date the site was last updated.
