# Morten's library: how to build author + series pages (read fully)

Structure (3 levels), all private canvases in store-68bb1765-1768-4c7d-8394-c77531ee9b78:
1. Main page "My Library" canvas 870180e5-8bc2-473e-b473-c3638d6fffec — DO NOT EDIT IT. A single final pass adds author rows later.
2. One author page per author: like Anne McCaffrey's, canvas e607fcf2-e4ce-47d7-8396-5a812cc8b744 (ReadCanvas it and copy its structure/style exactly). It has a "My Library" back link, and ALL the author's series as compact fully-clickable rows (<a target="_top"> + goTo handler, same as existing pages) grouped by genre, sorted by series name ignoring leading "The". Each row: small cover, series name, a 1–2 sentence spoiler-free description, book count, owned count, years.
3. One series page per series: like the Pern page 47ba3414-0f09-4333-b07c-94654276edbb and e.g. The Ship Who... 24f0a5e0-1da9-40f2-8817-75236e867e7e. "My Library › Author" breadcrumb at the top; maps ONLY if a real published map exists (never invent one); ALL books in publication/series order with first-edition cover (earliest scan you can find, noted), year, edition/publisher, co-author, cover artist if known, green OWNED / outlined NOT OWNED badge, short spoiler-light summary PARAPHRASED from publisher/Open Library/author site (never verbatim jacket copy, never invented facts); a "Which ones I own" table; sources note. Max 20 images per canvas → use cover sheets: reuse /workspace/author-series/make_sheets.py approach.

Rules:
- ALL series by each author are added, not just owned ones (Morten's rule). Fold tiny related sub-series into the parent page where ISFDB groups them; put an author's one-book "series" on a single "<Author>: Single-Book Series" page if needed. Skip anthologies where they only contributed a story, and skip standalones (non-series novels), but you may list an author's standalones briefly on their author page in a small "Standalone novels" text list (no pages).
- Ownership: Morten's Kindle library (amazon.com) is mapped in /workspace/owned-by-series.json and /workspace/amazon-library-clean.csv (title→series). Match carefully (omnibus editions count for the books they contain; note it).
- Sources: ISFDB (isfdb.org) for series lists/first editions/cover artists, Wikipedia, Open Library, publisher and author sites, Goodreads.
- Main-page row: when an author is done, write /workspace/library/rows/<author-slug>.json with:
  {"name":"First Last","authorSort":"Last, First","primaryGenre":"<genre they wrote the MOST books in>","description":"1–2 sentences on their books","genres":[...],"seriesCount":N,"booksTotal":N,"booksOwned":N,"thumbnailAsset":"<asset id/url usable on the main page, or a local jpg path under /workspace/library/thumbs/>","url":"<author page URL>","canvasId":"..."}
  Use genre labels consistent with existing ones: Science Fiction, Military Science Fiction, Space Opera, Hard Science Fiction, Science Fantasy, Epic Fantasy, Comic Fantasy, Urban Fantasy, Romance, Erotica, Cyberpunk, Historical Fiction, Science Fiction Thriller, Fantasy.
- Very prolific authors (e.g. Nora Roberts, Mercedes Lackey, Alan Dean Foster, David Weber, Terry Pratchett): still cover every series, but keep summaries short; group huge universes sensibly (e.g. Discworld sub-series, Valdemar sub-series, Humanx Commonwealth) with one page per sub-series where it helps; if a single series exceeds what one page holds well, split it into parts.
- Verify every canvas with ReadCanvas. Keep notes/data under /workspace/library/<author-slug>/.

## UPDATE (Dec 5, 13:11): the main page now lists series under each author
The row JSON MUST also include "series": [ {"name":..., "firstYear": <year the series' first book was first published>, "url": "<series page URL>", "canvasId":..., "booksTotal":N, "booksOwned":N, "coverStack": "<the SAME stacked-cover image used for this series on the author page: its asset reference and a local file path under /workspace/library/<author-slug>/stacks/>"} ], sorted by firstYear ascending. Keep the stacked-cover PNG files on disk so the main page can re-upload them.

## RENAME (Dec 5, 13:18): the main page is now called "Shelf Indulgence"
Anywhere the text says "My Library" (back links, breadcrumbs like "My Library › Author"), use "Shelf Indulgence" instead. Same URL.

## LINKS (Dec 5, 13:30): the navigation method every page must use
Every in-library link (back link, breadcrumb, author row, series row/card) is an `<a href={absolute https://cursor.com/canvas/... URL} target="_top" onClick={(e) => goTo(url, e)}>` with EXACTLY this handler (copy verbatim, it is already on all existing pages):
```
function goTo(url: string, e: MouseEvent<HTMLAnchorElement>) {
  // LINKS method (see /workspace/library/BRIEF.md): same tab first; a new browser tab if the page frame blocks top navigation.
  if (e.button !== 0 || e.metaKey || e.ctrlKey || e.shiftKey || e.altKey) return;
  e.preventDefault();
  try {
    (window.top ?? window).location.href = url;
    return;
  } catch {
    // sandboxed frame without top navigation: fall through to a new tab
  }
  const opened = window.open(url, "_blank");
  if (opened) opened.opener = null;
}
```
Never navigate the page's own frame (`window.location.href` inside the frame), never use grokbot:// or relative URLs, and don't use LinkButton/TextLink for in-library links.
Why: the page runs in a frame served with CSP `sandbox allow-scripts` (seen in the compiled canvas bundle), so top navigation may be refused; the old fallback then loaded cursor.com inside the frame. On Android, cursor.com is a verified App Link for the Grok Bot app (cursor.com/.well-known/assetlinks.json, package ai.x.grok.bot, handle_all_urls), so Android itself hands cursor.com links to the app; no page code can override that. Morten has to switch it off on the phone (see the parent's report).

## MAIN PAGE build (Dec 5): see /workspace/library/MAIN_PAGE.md
Row JSON per series may give "covers": [up to 3 local cover files, first book first] instead of (or as well as) "coverStack"; build_main.py composes the stacked image itself and writes it to the coverStack path. The current author pages show a single first cover per series, not a stack.

## LINKS follow-up (Dec 5, 13:40): same-tab navigation is blocked by the host frame
Morten confirmed the goTo handler opens series/author pages in a NEW tab: the top-navigation attempt throws inside a click handler (so the frame has neither allow-top-navigation nor allow-top-navigation-by-user-activation) and window.open succeeds (allow-popups is granted). A plain <a target="_top"> click, location.assign/replace and window.open(url,"_top") hit the same sandbox check, and the kit has no navigation message to the host. Keep using the goTo handler above unchanged: it tries the same tab first, so it will switch to same-tab by itself if the host ever grants top navigation.

## STATIC SITE (Dec 5, 13:35): ALSO save structured data
The library is moving to a static HTML site on GitHub Pages, generated from data. Keep building the canvases as now, but ALSO, for every series, save /workspace/library/<author-slug>/series/<series-slug>.json:
{"series":..., "author":..., "authorSlug":..., "genre":..., "description":..., "firstYear":N, "maps":[{"title","file","credit"}], "books":[{"n","title","year","publisher","coauthor","coverArtist","owned":bool,"ownedNote","summary","coverFile":"<local image path of the individual cover>"}], "sources":[...]}
Plus /workspace/library/<author-slug>/author.json: {name, authorSort, primaryGenre, description, standalones:[...], series:[series-slugs in firstYear order]}. Keep every individual cover image file locally (not only the sheets).
