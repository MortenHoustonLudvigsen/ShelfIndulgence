#!/usr/bin/env python3
"""Build the 'Shelf Indulgence' static site into /workspace/library/site/.

Input:  /workspace/library/<author-slug>/author.json
        /workspace/library/<author-slug>/series/<series-slug>.json
        /workspace/library/rows/<author-slug>.json   (optional fallback for description/genre)
Output: site/index.html, site/authors/<a>.html, site/series/<a>/<s>.html, site/style.css, site/img/...
Usage:  python3 build_site.py [--data DIR] [--out DIR] [--clean] [--date "5 December 2026"]
See /workspace/library/SITE.md.
"""
import json, glob, os, re, sys, html, shutil, datetime, hashlib
from pathlib import Path
from PIL import Image, ImageFile

ImageFile.LOAD_TRUNCATED_IMAGES = True
Image.MAX_IMAGE_PIXELS = None
HERE = Path(__file__).resolve().parent
# Defaults: inside the repo (tools/ next to data/) build data/ -> docs/; on the box use /workspace/library -> site/.
if (HERE.parent / "data").is_dir():
    LIB, OUT = HERE.parent / "data", HERE.parent / "docs"
else:
    LIB = Path("/workspace/library"); OUT = LIB / "site"
SITE_TITLE = "Shelf Indulgence"
COVER_W = 320          # px, cover images (shown at ~140-160 css px)
STACK_W, STACK_H = 200, 232
MAP_W = 1800           # px, inline map rendition; the original stays as the full-size link
warnings = []

sys.path.insert(0, str(HERE))
from stacks import make_stack   # composes a fanned stack of up to 3 covers

def res(p):
    """Resolve a data file path: absolute paths as-is, relative ones against the data root."""
    if not p: return None
    p = Path(p)
    return p if p.is_absolute() else LIB / p

def ok(p):
    p = res(p); return p if p and p.exists() else None

def esc(s): return html.escape(str(s if s is not None else ""), quote=True)

URL_RE = re.compile(r"https?://[^\s)<>\"]+")
def linkify(text):
    out, pos = [], 0
    for m in URL_RE.finditer(text or ""):
        url = m.group(0).rstrip(".,;:")
        out.append(esc(text[pos:m.start()]))
        out.append(f'<a href="{esc(url)}" rel="noopener">{esc(url)}</a>')
        pos = m.start() + len(url)
    out.append(esc((text or "")[pos:]))
    return "".join(out)

def slugify(s):
    s = s.lower().replace("&", "and")
    s = re.sub(r"[’'.()]", "", s)
    return re.sub(r"[^a-z0-9]+", "-", s).strip("-") or "x"

def sort_key_title(t): return re.sub(r"^(the|a|an)\s+", "", t.strip(), flags=re.I).casefold()

def as_int(y):
    try: return int(str(y)[:4])
    except Exception: return None

# ---------- images ----------
def fresh(dst: Path, src: Path):
    return dst.exists() and dst.stat().st_mtime >= src.stat().st_mtime

def to_rgb(im):
    if im.mode in ("RGBA", "LA", "P"):
        im = im.convert("RGBA"); bg = Image.new("RGB", im.size, (255, 255, 255)); bg.paste(im, mask=im.split()[-1]); return bg
    return im.convert("RGB")

def img_cover(src, dst: Path):
    """Resize a cover to COVER_W wide webp. Returns (w, h) or None."""
    src = Path(src)
    if not src.exists(): return None
    dst.parent.mkdir(parents=True, exist_ok=True)
    if not fresh(dst, src):
        try:
            im = to_rgb(Image.open(src))
        except Exception as e:
            warnings.append(f"cover unreadable {src}: {e}"); return None
        if im.width > COVER_W:
            im = im.resize((COVER_W, round(im.height * COVER_W / im.width)), Image.LANCZOS)
        im.save(dst, "WEBP", quality=80, method=6)
    with Image.open(dst) as im: return im.size

def img_stack(src, dst: Path):
    src = Path(src); dst.parent.mkdir(parents=True, exist_ok=True)
    if not fresh(dst, src):
        im = Image.open(src).convert("RGBA")
        r = min(STACK_W / im.width, STACK_H / im.height)
        im = im.resize((max(1, round(im.width * r)), max(1, round(im.height * r))), Image.LANCZOS)
        cell = Image.new("RGBA", (STACK_W, STACK_H), (0, 0, 0, 0))
        cell.alpha_composite(im, ((STACK_W - im.width) // 2, (STACK_H - im.height) // 2))
        cell.save(dst, "WEBP", quality=84, method=6)
    return (STACK_W, STACK_H)

def img_map(src, dst_view: Path, dst_full: Path):
    src = Path(src); dst_view.parent.mkdir(parents=True, exist_ok=True)
    if not fresh(dst_full, src): shutil.copy2(src, dst_full)
    with Image.open(src) as im0: full = im0.size
    if not fresh(dst_view, src):
        im = to_rgb(Image.open(src))
        if im.width > MAP_W: im = im.resize((MAP_W, round(im.height * MAP_W / im.width)), Image.LANCZOS)
        im.save(dst_view, "WEBP", quality=82, method=6)
    with Image.open(dst_view) as im: view = im.size
    return view, full, dst_full.stat().st_size

# ---------- data ----------
def load():
    rows = {Path(f).stem: json.load(open(f)) for f in glob.glob(str(LIB / "rows" / "*.json"))}
    authors = []
    for af in sorted(glob.glob(str(LIB / "*" / "author.json"))):
        adir = Path(af).parent; aslug = adir.name
        try: a = json.load(open(af))
        except Exception as e: warnings.append(f"{af}: bad JSON {e}"); continue
        row = rows.get(aslug, {})
        a.setdefault("slug", aslug)
        for k in ("authorSort", "primaryGenre", "description"):
            if not a.get(k) and row.get(k): a[k] = row[k]
        if not a.get("authorSort"):
            parts = a["name"].split(); a["authorSort"] = f"{parts[-1]}, {' '.join(parts[:-1])}"
        files = {Path(f).stem: f for f in glob.glob(str(adir / "series" / "*.json"))}
        order = [s for s in a.get("series", []) if s in files] + sorted(s for s in files if s not in a.get("series", []))
        for s in a.get("series", []):
            if s not in files: warnings.append(f"{aslug}: author.json lists series '{s}' but series/{s}.json is missing")
        series = []
        for s in order:
            try: d = json.load(open(files[s]))
            except Exception as e: warnings.append(f"{files[s]}: bad JSON {e}"); continue
            d["slug"] = s
            d["books"] = d.get("books") or []
            d["firstYear"] = as_int(d.get("firstYear")) or min([as_int(b.get("year")) or 9999 for b in d["books"]] or [9999])
            series.append(d)
        if not series:
            warnings.append(f"{aslug}: no series data, skipped"); continue
        a["seriesData"] = series
        authors.append(a)
    return authors

def counts(s):
    return len(s["books"]), sum(1 for b in s["books"] if b.get("owned"))

def years_of(s):
    if s.get("years"): return s["years"]
    ys = sorted(y for y in (as_int(b.get("year")) for b in s["books"]) if y)
    if not ys: return str(s.get("firstYear") or "")
    return str(ys[0]) if ys[0] == ys[-1] else f"{ys[0]}–{ys[-1]}"

# ---------- html ----------
def page(title, rel, body, desc=""):
    return f"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta name="robots" content="noindex, nofollow">
<meta name="color-scheme" content="light dark">
<title>{esc(title)}</title>
<meta name="description" content="{esc(desc)}">
<link rel="stylesheet" href="{rel}style.css">
</head>
<body>
<main class="wrap">
{body}
</main>
<footer class="foot wrap">{SITE_TITLE} · last updated {esc(UPDATED)} · owned marks from my Kindle library (amazon.com)</footer>
</body>
</html>
"""

def crumbs(items):
    parts = []
    for label, href in items:
        parts.append(f'<a href="{esc(href)}">{esc(label)}</a>' if href else f'<span aria-current="page">{esc(label)}</span>')
    return '<nav class="crumbs" aria-label="Breadcrumb">' + '<span class="sep">›</span>'.join(parts) + "</nav>"

def badge(owned):
    return '<span class="badge own">Owned</span>' if owned else '<span class="badge no">Not owned</span>'

def bar(o, t):
    pct = round(100 * o / t) if t else 0
    return f'<span class="bar" aria-hidden="true"><span style="width:{pct}%"></span></span>'

def stack_html(a, s, rel):
    st = s.get("_stack")
    if st: return f'<img class="stack" src="{rel}{st}" alt="" width="{STACK_W//2}" height="{STACK_H//2}" loading="lazy" decoding="async">'
    return f'<span class="stack ph">{esc(s["series"][:2])}</span>'

# ---------- tabs ----------
def load_tabs(authors):
    """Tabs come from tabs.json (editable). Genres that no tab claims land in a fallback tab."""
    cfg = {}
    f = LIB / "tabs.json"
    if f.exists():
        try: cfg = json.load(open(f))
        except Exception as e: warnings.append(f"tabs.json: bad JSON {e}")
    tabs = [dict(t) for t in cfg.get("tabs", [])]
    claimed = {g: t for t in tabs for g in t.get("genres", [])}
    fb = cfg.get("fallback") or {"slug": "other", "title": "Other", "intro": ""}
    for a in authors:
        g = a.get("primaryGenre") or "Other"
        if g not in claimed:
            if not any(t["slug"] == fb["slug"] for t in tabs): tabs.append(dict(fb, genres=[]))
            t = next(t for t in tabs if t["slug"] == fb["slug"]); t.setdefault("genres", []).append(g); claimed[g] = t
            warnings.append(f"genre '{g}' ({a['name']}) is not in tabs.json; shown on the '{t['title']}' tab")
    for t in tabs:
        t["authors"] = [a for a in authors if claimed.get(a.get("primaryGenre") or "Other") is t]
    return [t for t in tabs if t["authors"]]

def tab_href(slug): return "index.html" if slug == "recommendations" else f"genre-{slug}.html"

def tabs_nav(current, tabs):
    items = [("recommendations", "Recommendations")] + [(t["slug"], t["title"]) for t in tabs]
    parts = []
    for slug, title in items:
        cur = ' aria-current="page"' if slug == current else ""
        parts.append(f'<a href="{tab_href(slug)}"{cur}>{esc(title)}</a>')
    return '<nav class="tabs" aria-label="Library sections">' + "".join(parts) + "</nav>"

def brand(lede=None):
    return f'<header class="hero"><h1>{SITE_TITLE}</h1>' + (f'<p class="lede">{esc(lede)}</p>' if lede else "") + "</header>"

def author_block(a):
    ss = sorted(a["seriesData"], key=lambda s: (s["firstYear"], sort_key_title(s["series"])))
    tb = sum(counts(s)[0] for s in ss); to = sum(counts(s)[1] for s in ss)
    out = [f'<article class="author"><a class="author-head" href="authors/{a["slug"]}.html">'
           f'<span class="name">{esc(a["name"])} <span class="chev">›</span></span>'
           f'<span class="meta">{len(ss)} series · {to} of {tb} books owned</span>'
           f'<span class="desc">{esc(a.get("description",""))}</span></a>', '<div class="strip">']
    for s in ss:
        t, o = counts(s)
        out.append(f'<a class="card" href="series/{a["slug"]}/{s["slug"]}.html">{stack_html(a, s, "")}'
                   f'<span class="ctitle">{esc(s["series"])}</span>'
                   f'<span class="cmeta">{s["firstYear"]} · {o}/{t}</span>{bar(o, t)}</a>')
    out.append("</div></article>")
    return "\n".join(out)

def build_genre_tab(tab, tabs):
    n = len(tab["authors"])
    ns = sum(len(a["seriesData"]) for a in tab["authors"])
    out = [brand(), tabs_nav(tab["slug"], tabs),
           f'<h2 class="tabtitle">{esc(tab["title"])} <span class="muted small">{n} author{"s" if n != 1 else ""} · {ns} series</span></h2>']
    if tab.get("intro"): out.append(f'<p class="lede">{esc(tab["intro"])}</p>')
    genres = {}
    for a in tab["authors"]: genres.setdefault(a.get("primaryGenre") or "Other", []).append(a)
    multi = len(genres) > 1
    for g in sorted(genres):
        out.append(f'<section class="genre" id="{slugify(g)}">' + (f'<h3 class="subgenre">{esc(g)}</h3>' if multi else ""))
        for a in sorted(genres[g], key=lambda a: a["authorSort"].casefold()): out.append(author_block(a))
        out.append("</section>")
    out.append('<p class="note">Each author is listed under the genre most of their books belong to. Series run left to right by the year their first book came out; the numbers are books owned out of books in the series.</p>')
    return page(f'{tab["title"]} · {SITE_TITLE}', "", "\n".join(out), f'{tab["title"]}: authors and their book series.')

# ---------- recommendations ----------
def load_recs():
    f = LIB / "recommendations.json"
    if not f.exists(): return {}
    try: return json.load(open(f))
    except Exception as e: warnings.append(f"recommendations.json: bad JSON {e}"); return {}

def book_year(b): return as_int(b.get("year"))

def missing_books(authors, today_year, new_years):
    """Unowned books in series where at least one book is owned, newest first."""
    rows = []
    for a in authors:
        for s in a["seriesData"]:
            if not any(b.get("owned") for b in s["books"]): continue
            for i, b in enumerate(s["books"]):
                if b.get("owned"): continue
                y = book_year(b)
                rows.append(dict(a=a, s=s, b=b, y=y, i=i))
    rows.sort(key=lambda r: (-(r["y"] or 0), r["a"]["authorSort"].casefold(), r["s"]["series"], -r["i"]))
    return rows

def rec_book_row(r, today_year, new_years):
    a, s, b, y = r["a"], r["s"], r["b"], r["y"]
    cov = b.get("_cover")
    img = (f'<img class="rcover" src="{cov[0]}" alt="" width="{cov[1]//2}" height="{cov[2]//2}" loading="lazy" decoding="async">'
           if cov else '<span class="rcover ph"></span>')
    flag = ""
    if y and y > today_year: flag = '<span class="badge new">Upcoming</span>'
    elif y and y > today_year - new_years: flag = '<span class="badge new">New</span>'
    num = f'#{esc(b["n"])} ' if b.get("n") else ""
    amz = f'<a class="amz rlink" href="{esc(b["amazonUrl"])}">Amazon</a>' if b.get("amazonUrl") else ""
    return (f'<li class="rrow">{img}<span class="rbody"><a class="rmain stretch" href="series/{a["slug"]}/{s["slug"]}.html">{esc(b["title"])}</a>'
            f'<span class="rsub">{esc(a["name"])} · {esc(s["series"])} {num}· {esc(y or "year unknown")}</span></span>'
            f'<span class="rside">{flag}{amz}</span></li>')

def build_unstarted(recs, authors):
    by = {a["slug"]: a for a in authors}
    out = []
    for p in recs.get("unstarted", []):
        a = by.get(p["author"]); s = next((x for x in a["seriesData"] if x["slug"] == p["series"]), None) if a else None
        if not s: warnings.append(f"recommendations: unstarted pick {p['author']}/{p['series']} not found"); continue
        t, o = counts(s)
        if o: warnings.append(f"recommendations: {p['author']}/{p['series']} now has owned books; skipped"); continue
        out.append((a, s, p.get("reason", ""), t))
    return out

SRC_NAMES = {"en.wikipedia.org": "Wikipedia", "isfdb.org": "ISFDB", "goodreads.com": "Goodreads", "penguinrandomhouse.com": "Publisher"}

def host_of(u):
    h = re.sub(r"^https?://(www\.)?", "", u).split("/")[0]
    return SRC_NAMES.get(h, h)

def build_recommendations(authors, tabs, recs):
    today_year = datetime.date.today().year
    new_years = int(recs.get("newBookYears", 2))
    maxshow = int(recs.get("maxMissingShown", 40))
    out = [brand("Books worth reading next, picked from what I already own."), tabs_nav("recommendations", tabs)]
    # a: next in series
    rows = missing_books(authors, today_year, new_years)
    nseries = len({(r["a"]["slug"], r["s"]["slug"]) for r in rows})
    out.append(f'<section id="next-in-series"><h2>Next in series I have started</h2>'
               f'<p class="note">{len(rows)} books I do not own yet, from {nseries} series where I own at least one book, newest first. '
               f'Anything from the last {new_years} years, or not yet published, is flagged. Tap a row for its series page.</p><ul class="rlist">')
    for r in rows[:maxshow]: out.append(rec_book_row(r, today_year, new_years))
    out.append("</ul>")
    if len(rows) > maxshow:
        out.append(f'<details class="more"><summary>Show the other {len(rows) - maxshow} older books</summary><ul class="rlist">')
        for r in rows[maxshow:]: out.append(rec_book_row(r, today_year, new_years))
        out.append("</ul></details>")
    out.append("</section>")
    # b: unstarted series by authors already here
    ub = build_unstarted(recs, authors)
    out.append(f'<section id="unstarted"><h2>Series I have not started, by authors I already read</h2>'
               f'<p class="note">{len(ub)} series with no book owned yet, chosen to fit what is already on my shelf.</p><div class="rows">')
    for a, s, reason, t in ub:
        out.append(f'<div class="srow rrow2">{stack_html(a, s, "")}'
                   f'<span class="sbody"><a class="stitle stretch" href="series/{a["slug"]}/{s["slug"]}.html">{esc(s["series"])}</a>'
                   f'<span class="rsub">{esc(a["name"])} · {esc(s.get("genre") or a.get("primaryGenre") or "")}</span>'
                   f'<span class="sdesc">{esc(s.get("description",""))}</span>'
                   f'<span class="why"><strong>Why:</strong> {esc(reason)}</span></span>'
                   f'<span class="sside"><span>{t} books</span><span class="years">{esc(years_of(s))}</span></span></div>')
    out.append("</div></section>")
    # c: new authors
    na = recs.get("newAuthors", [])
    out.append(f'<section id="new-authors"><h2>New authors and series I might like</h2>'
               f'<p class="note">{len(na)} picks from authors who are not in Shelf Indulgence yet, based on the kinds of books I own. '
               f'They are suggestions only; none of them has been added to the library. Rows open the Amazon page for the first book.</p><div class="rows">')
    for p in na:
        cov = p.get("_cover")
        img = (f'<img class="rcover big" src="{cov[0]}" alt="Cover of {esc(p["book"])}" width="{cov[1]//2}" height="{cov[2]//2}" loading="lazy" decoding="async"'
               + (' title="Typographic stand-in cover"' if p.get("coverGenerated") else "") + '>') if cov else '<span class="rcover big ph"></span>'
        seen = {}
        def src_label(u):
            n = host_of(u); seen[n] = seen.get(n, 0) + 1
            return n if seen[n] == 1 else f"{n} {seen[n]}"
        srcs = "".join(f' <a class="amz rlink" href="{esc(u)}">{esc(src_label(u))}</a>' for u in p.get("sources", []))
        out.append(f'<div class="srow nrow">{img}<span class="sbody">'
                   f'<a class="stitle stretch" href="{esc(p["amazonUrl"])}">{esc(p["series"])}</a>'
                   f'<span class="rsub">{esc(p["author"])} · first book: <em>{esc(p["book"])}</em> ({esc(p["year"])}) · {esc(p.get("genre",""))}</span>'
                   f'<span class="sdesc">{esc(p["desc"])}</span>'
                   f'<span class="why"><strong>Because I like</strong> {esc(p["because"])}</span>'
                   f'<span class="srcs muted small">Sources:{srcs}</span></span>'
                   f'<span class="sside"><span class="amz2">Amazon ↗</span></span></div>')
    out.append("</div></section>")
    out.append('<p class="note">Recommendations are refreshed in the weekly update. Romance is never recommended.</p>')
    return page(SITE_TITLE, "", "\n".join(out), "Recommended books and series.")

def build_author(a):
    ss = a["seriesData"]
    tb = sum(counts(s)[0] for s in ss); to = sum(counts(s)[1] for s in ss)
    out = [crumbs([(SITE_TITLE, "../index.html"), (a["name"], None)]),
           f'<header class="hero"><h1>{esc(a["name"])}</h1><p class="lede">{esc(a.get("description",""))}</p>'
           f'<p class="stats">{len(ss)} series · I own {to} of the {tb} books</p></header>']
    groups = {}
    for s in ss: groups.setdefault(s.get("genre") or a.get("primaryGenre") or "Other", []).append(s)
    for g in sorted(groups):
        out.append(f'<section><h2>{esc(g)}</h2><div class="rows">')
        for s in sorted(groups[g], key=lambda s: (s["firstYear"], sort_key_title(s["series"]))):
            t, o = counts(s)
            out.append(f'<a class="srow" href="../series/{a["slug"]}/{s["slug"]}.html">{stack_html(a, s, "../")}'
                       f'<span class="sbody"><span class="stitle">{esc(s["series"])}</span>'
                       f'<span class="sdesc">{esc(s.get("description",""))}</span></span>'
                       f'<span class="sside"><span>{t} books · {o} owned</span><span class="years">{esc(years_of(s))}</span>{bar(o, t)}</span></a>')
        out.append("</div></section>")
    st = a.get("standalones") or []
    if st:
        out.append('<section><h2>Standalone novels</h2><ul class="plain">' + "".join(
            f"<li>{esc(x if isinstance(x, str) else (x.get('title','') + (' (' + str(x.get('year')) + ')' if x.get('year') else '')))}</li>" for x in st) + "</ul></section>")
    about = a.get("about") or []
    if isinstance(about, str): about = [about]
    if about:
        out.append('<section><h2>About these series</h2>' + "".join(f"<p>{linkify(p)}</p>" for p in about) + "</section>")
    return page(f'{a["name"]} · {SITE_TITLE}', "../", "\n".join(out), a.get("description", ""))

def book_meta(b):
    bits = []
    d = b.get("firstEditionDate") or b.get("date") or b.get("year")
    if d: bits.append(esc(d))
    if b.get("publisher"): bits.append(esc(b["publisher"]))
    if b.get("author"): bits.append("by " + esc(b["author"]))
    if b.get("coauthor"): bits.append("with " + esc(b["coauthor"]))
    if b.get("translator"): bits.append("translated by " + esc(b["translator"]))
    if b.get("note"): bits.append(esc(b["note"]))
    return " · ".join(bits)

def build_series(a, s):
    rel = "../../"
    t, o = counts(s)
    title = s.get("pageTitle") or s["series"]
    out = [crumbs([(SITE_TITLE, rel + "index.html"), (a["name"], f'{rel}authors/{a["slug"]}.html'), (s["series"], None)]),
           f'<header class="hero"><h1>{esc(title)}</h1><p class="lede">{esc(s.get("summary") or s.get("description",""))}</p>'
           f'<p class="stats">{t} books · {esc(years_of(s))} · I own {o}</p></header>']
    for m in s.get("_maps", []):
        out.append(f'<section class="map"><h2>{esc(m["title"])}</h2>'
                   f'<a class="mapimg" href="{rel}{m["full"]}"><img src="{rel}{m["view"]}" alt="{esc(m["title"])}" width="{m["dw"]}" height="{round(m["dw"] * m["vh"] / m["vw"])}" loading="lazy" decoding="async"></a>'
                   f'<p class="maplink"><a href="{rel}{m["full"]}">Open the full-size map</a> <span class="muted">({m["fw"]}×{m["fh"]} px, {m["mb"]:.1f} MB; pinch or zoom to explore)</span></p>'
                   + (f'<p>{linkify(m["caption"])}</p>' if m.get("caption") else "")
                   + (f'<p class="muted small">Map: {linkify(m["credit"])}</p>' if m.get("credit") else "") + "</section>")
    groups = []
    for b in s["books"]:
        g = b.get("group") or ""
        if not groups or groups[-1][0] != g: groups.append((g, []))
        groups[-1][1].append(b)
    heading_default = f'{s["series"]}, in reading order'
    for gi, (g, bs) in enumerate(groups):
        h = g if (g and (len(groups) > 1 or g != s["series"])) else heading_default
        out.append(f'<section><h2>{esc(h)}</h2><ol class="books">')
        for b in bs:
            cov = b.get("_cover")
            gen = b.get("coverGenerated")
            alt = ("Typographic stand-in cover" if gen else "Cover") + " of " + esc(b["title"])
            gtip = ' title="No cover scan found; typographic stand-in"' if gen else ""
            img = (f'<img src="{rel}{cov[0]}" alt="{alt}"{gtip} width="{cov[1]}" height="{cov[2]}" loading="lazy" decoding="async">'
                   if cov else f'<span class="noimg">{esc(b["title"])}</span>')
            bdg = badge(b.get("owned"))
            num = f'<span class="num">{esc(b["n"])}</span>' if b.get("n") else ""
            artist = f'<p class="muted small">Cover: {esc(b["coverArtist"])}</p>' if b.get("coverArtist") else ""
            onote = f'<p class="muted small">{esc(b["ownedNote"])}</p>' if b.get("ownedNote") else ""
            amz = f' <a class="amz" href="{esc(b["amazonUrl"])}">Amazon</a>' if b.get("amazonUrl") else ""
            sub = f'<span class="subtag">{esc(b["subseries"])}</span>' if b.get("subseries") else ""
            stip = ' title="Blurb written for this library from published sources"' if b.get("summaryWritten") else ""
            gcls = " gen" if gen else ""
            out.append(f'<li class="book"><div class="cover{gcls}">{img}</div><div class="binfo">'
                       f'<h3>{num}{esc(b["title"])}</h3><p class="bmeta">{book_meta(b)}</p><p class="tags">{bdg}{sub}{amz}</p>{onote}'
                       f'<p class="summary"{stip}>{esc(b.get("summary",""))}</p>{artist}</div></li>')
        out.append("</ol></section>")
    if s.get("extras"):
        out.append('<section><h2>Shorter works</h2><ul class="extras">' + "".join(
            f'<li><span class="year">{esc(x.get("year",""))}</span><span><strong>{esc(x.get("title",""))}</strong> '
            f'{badge(x.get("owned"))}'
            f'<br><span class="muted">{esc(x.get("detail",""))}</span></span></li>' for x in s["extras"]) + "</ul></section>")
    rows = "".join(f'<tr><td>{esc(b.get("n",""))}</td><td>{esc(b["title"])}</td><td>{esc(as_int(b.get("year")) or "")}</td>'
                   f'<td>{badge(b.get("owned"))}</td></tr>'
                   for b in s["books"])
    note = s.get("ownershipNote") or f"{o} of {t} owned on Kindle (amazon.com), as of {UPDATED}."
    out.append(f'<section><h2>Which ones I own</h2><div class="tablewrap"><table><thead><tr><th>#</th><th>Title</th><th>Year</th><th>Kindle</th></tr></thead><tbody>{rows}</tbody></table></div><p class="muted">{esc(note)}</p></section>')
    notes = s.get("notes") or []
    if notes:
        out.append('<section><h2>About this list</h2>')
        for n in notes:
            text = n.get("text") if isinstance(n, dict) else str(n)
            out.append(f"<p>{linkify(text)}</p>")
        out.append("</section>")
    srcs = s.get("sources") or []
    if srcs:
        out.append('<section><h2>Sources</h2><ul class="sources">' + "".join(
            f"<li>{linkify(x if isinstance(x, str) else (x.get('title','') + ' ' + x.get('url','')).strip())}</li>" for x in srcs) + "</ul></section>")
    return page(f'{s["series"]} · {a["name"]} · {SITE_TITLE}', rel, "\n".join(out), s.get("description", ""))

def prepare_recs_images(recs):
    for p in recs.get("newAuthors", []):
        cf = ok(p.get("coverFile"))
        if not cf: warnings.append(f"recommendations: missing cover for {p.get('book')}"); continue
        rel = Path("img") / "recommendations" / f"{slugify(p['book'])[:40]}.webp"
        sz = img_cover(cf, OUT / rel)
        if sz: p["_cover"] = (rel.as_posix(), sz[0] // 2, sz[1] // 2)

def prepare_images(authors):
    for a in authors:
        for s in a["seriesData"]:
            base = Path("img") / a["slug"] / s["slug"]
            for i, b in enumerate(s["books"]):
                cf = ok(b.get("coverFile"))
                if cf:
                    rel = base / f"{i+1:02d}-{slugify(b['title'])[:40]}.webp"
                    sz = img_cover(cf, OUT / rel)
                    if sz: b["_cover"] = (rel.as_posix(), sz[0] // 2, sz[1] // 2)
                else:
                    warnings.append(f"missing cover: {a['slug']}/{s['slug']}: {b.get('title')}")
            # stack
            sp = s.get("coverStack")
            if isinstance(sp, dict): sp = sp.get("path")
            sp = ok(sp)
            if not sp:
                covers = [str(ok(b["coverFile"])) for b in s["books"] if ok(b.get("coverFile"))][:3]
                sp = LIB / a["slug"] / "stacks" / f"{s['slug']}.png"
                if covers and make_stack and (not sp.exists() or any(Path(c).stat().st_mtime > sp.stat().st_mtime for c in covers)):
                    make_stack(covers, str(sp))
            if sp and Path(sp).exists():
                rel = Path("img") / a["slug"] / "stacks" / f"{s['slug']}.webp"
                img_stack(sp, OUT / rel); s["_stack"] = rel.as_posix()
            # maps
            s["_maps"] = []
            for j, m in enumerate(s.get("maps") or []):
                f = ok(m.get("file"))
                if not f:
                    warnings.append(f"missing map file: {a['slug']}/{s['slug']}: {m}"); continue
                stem = slugify(m.get("title") or Path(f).stem)
                view = base / "maps" / f"{stem}.webp"
                full = base / "maps" / f"{stem}-full{Path(f).suffix.lower()}"
                (vw, vh), (fw, fh), fb = img_map(f, OUT / view, OUT / full)
                s["_maps"].append(dict(title=m.get("title") or "Map", caption=m.get("caption"), credit=m.get("credit"),
                                       view=view.as_posix(), full=full.as_posix(), vw=vw, vh=vh, dw=(vw if fw >= 1500 else min(vw, 640)), fw=fw, fh=fh, mb=fb / 1e6))

def main():
    global UPDATED, LIB, OUT
    args = sys.argv[1:]
    if "--data" in args: LIB = Path(args[args.index("--data") + 1]).resolve()
    if "--out" in args: OUT = Path(args[args.index("--out") + 1]).resolve()
    UPDATED = datetime.date.today().strftime("%-d %B %Y")
    if "--date" in args: UPDATED = args[args.index("--date") + 1]
    if "--clean" in args and OUT.exists():
        for p in OUT.iterdir():
            if p.name != "img": shutil.rmtree(p) if p.is_dir() else p.unlink()
    OUT.mkdir(exist_ok=True)
    authors = load()
    prepare_images(authors)
    shutil.copy(HERE / "style.css", OUT / "style.css")
    (OUT / ".nojekyll").write_text("")
    (OUT / "robots.txt").write_text("User-agent: *\nDisallow: /\n")
    tabs = load_tabs(authors)
    recs = load_recs()
    prepare_recs_images(recs)
    written = {"index.html"}
    (OUT / "index.html").write_text(build_recommendations(authors, tabs, recs))
    for t in tabs:
        name = tab_href(t["slug"]); written.add(name)
        (OUT / name).write_text(build_genre_tab(t, tabs))
    for a in authors:
        p = OUT / "authors" / f'{a["slug"]}.html'; p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(build_author(a)); written.add(p.relative_to(OUT).as_posix())
        for s in a["seriesData"]:
            p = OUT / "series" / a["slug"] / f'{s["slug"]}.html'; p.parent.mkdir(parents=True, exist_ok=True)
            p.write_text(build_series(a, s)); written.add(p.relative_to(OUT).as_posix())
    # remove stale html pages from authors/series that no longer exist
    for f in list(OUT.glob("authors/*.html")) + list(OUT.glob("series/*/*.html")) + list(OUT.glob("genre-*.html")):
        if f.relative_to(OUT).as_posix() not in written: f.unlink()
    ns = sum(len(a["seriesData"]) for a in authors); nb = sum(len(s["books"]) for a in authors for s in a["seriesData"])
    print(f"{len(authors)} authors, {ns} series, {nb} books -> {len(written)} pages ({len(tabs)} genre tabs + Recommendations) in {OUT}")
    if warnings:
        print(f"{len(warnings)} warning(s):"); [print("  - " + w) for w in warnings]

if __name__ == "__main__":
    main()
