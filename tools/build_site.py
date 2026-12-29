#!/usr/bin/env python3
"""Build the 'Shelf Indulgence' static site into /workspace/library/site/.

Input:  /workspace/library/<author-slug>/author.json
        /workspace/library/<author-slug>/series/<series-slug>.json
        /workspace/library/rows/<author-slug>.json   (optional fallback for description/genre)
        /workspace/library/exclusions.json           (removed + permanently deleted items)
        /workspace/library/archive/                  (archived items for the Archive tab)
Output: site/index.html, site/genre-*.html, site/archive.html, site/settings.html,
        site/authors/<a>.html, site/series/<a>/<s>.html, site/style.css,
        site/assets/actions.js, site/assets/search.js, site/assets/view.js, site/search-index.json,
        site/version.json, site/img/...
Usage:  python3 build_site.py [--data DIR] [--out DIR] [--clean] [--date "5 December 2026"]
See /workspace/library/SITE.md.
"""
import json, glob, os, re, sys, html, shutil, datetime, hashlib
from pathlib import Path
from urllib.parse import quote, urlparse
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
ISSUE_NEW = "https://github.com/MortenHoustonLudvigsen/ShelfIndulgence/issues/new"
ISSUE_ASSIGNEE = "MortenHoustonLudvigsen"
BUILD_TOKEN = "@@BUILD@@"   # replaced by the content hash once every page has been written
warnings = []
errors = []   # fatal consistency problems; main() exits non-zero if any remain
# Union of exclusions.json "removed" and "permanent"; filled by load_exclusions().
EXCL = {"authors": set(), "series": set(), "books": set(), "recommendations": set()}
OWN = {}  # book id -> {owned, date, issue} from ownership-overrides.json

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

def fmt_date(s):
    """'2026-12-05' -> '5 December 2026'."""
    try:
        y, m, d = str(s).split("-")
        months = "January February March April May June July August September October November December".split()
        return f"{int(d)} {months[int(m)-1]} {y}"
    except Exception:
        return s or ""

def book_key(b):
    """Stable book id: the series number if present, otherwise a slug of the title."""
    if b.get("n") not in (None, ""): return str(b["n"])
    return slugify(b.get("title") or "book")

def book_field(b):
    """Value for the issue-body 'book:' field: number if present, otherwise the title."""
    if b.get("n") not in (None, ""): return str(b["n"])
    return b.get("title") or book_key(b)

# ---------- exclusions ----------
def _collect_excl(bucket, dest):
    for a in bucket.get("authors") or []:
        dest["authors"].add(a if isinstance(a, str) else (a.get("slug") or a.get("author")))
    for s in bucket.get("series") or []:
        if isinstance(s, str):
            parts = s.split("/", 1)
            dest["series"].add((parts[0], parts[1] if len(parts) > 1 else parts[0]))
        else:
            dest["series"].add((s["author"], s["series"]))
    for b in bucket.get("books") or []:
        if isinstance(b, str):
            parts = b.split("/", 2)
            dest["books"].add(tuple(parts) if len(parts) == 3 else (b,))
        else:
            dest["books"].add((b["author"], b["series"], str(b.get("book") or b.get("n") or b.get("title") or "")))
    for r in bucket.get("recommendations") or []:
        dest["recommendations"].add(r if isinstance(r, str) else r.get("id"))

def load_exclusions():
    global EXCL
    EXCL = {"authors": set(), "series": set(), "books": set(), "recommendations": set()}
    f = LIB / "exclusions.json"
    if not f.exists(): return
    try: cfg = json.load(open(f))
    except Exception as e:
        warnings.append(f"exclusions.json: bad JSON {e}"); return
    for key in ("removed", "permanent"):
        _collect_excl(cfg.get(key) or {}, EXCL)

def author_excluded(slug):
    return slug in EXCL["authors"]

def series_excluded(aslug, sslug):
    return (aslug, sslug) in EXCL["series"]

def book_excluded(aslug, sslug, b):
    keys = {
        (aslug, sslug, str(b.get("n") or "")),
        (aslug, sslug, str(b.get("title") or "")),
        (aslug, sslug, book_key(b)),
    }
    return bool(keys & EXCL["books"])

def rec_excluded(rid):
    return rid in EXCL["recommendations"]

# ---------- GitHub issue links (Remove / Restore / Delete permanently) ----------
ISSUE_NOTES = {
    "remove": "Submit this issue to remove it from Shelf Indulgence.",
    "restore": "Submit this issue to restore it to Shelf Indulgence.",
    "delete": "Submit this issue to delete it permanently from Shelf Indulgence. This cannot be undone.",
    "add": "Submit this issue to add this author to Shelf Indulgence.",
    "own": "Submit this issue to update whether I own this book, on Kindle or as a paperback, in Shelf Indulgence.",
}
ISSUE_FENCES = {"remove": "shelf-remove", "restore": "shelf-restore", "delete": "shelf-delete", "add": "shelf-add", "own": "shelf-own"}
ISSUE_LABELS = {"remove": "remove", "restore": "restore", "delete": "delete", "add": "add", "own": "ownership"}
ISSUE_TEXT = {"remove": "Remove", "restore": "Restore", "delete": "Delete permanently", "add": "Add author"}
ISSUE_FIELDS = ("type", "author", "series", "book", "section", "id", "name", "slug", "recommendation id", "format", "owned")

def issue_body(verb, fields):
    lines = []
    for k in ISSUE_FIELDS:
        v = fields.get(k)
        if v is None or v == "":
            continue
        if isinstance(v, bool):
            lines.append(f"{k}: {'true' if v else 'false'}")
        else:
            lines.append(f"{k}: {v}")
    fence = ISSUE_FENCES[verb]
    return ISSUE_NOTES[verb] + "\n\n```" + fence + "\n" + "\n".join(lines) + "\n```\n"

def issue_url(title, verb, fields):
    body = issue_body(verb, fields)
    q = (
        f"assignees={quote(ISSUE_ASSIGNEE, safe='')}"
        f"&labels={quote(ISSUE_LABELS[verb], safe='')}"
        f"&title={quote(title, safe='')}"
        f"&body={quote(body, safe='')}"
    )
    return f"{ISSUE_NEW}?{q}"

def issue_link(verb, title, fields, css=None, text=None, extra=""):
    css = css or verb
    text = text if text is not None else ISSUE_TEXT[verb]
    return (f'<a class="{css}" href="{esc(issue_url(title, verb, fields))}" '
            f'target="_blank" rel="noopener" title="{esc(title)}"{extra}>{esc(text)}</a>')

def dual(all_html, own_html):
    """Two renderings of one count: the 'all books' text and the 'books I own' text.
    CSS shows one of them depending on the html.own-only class set by assets/view.js."""
    return f'<span class="v-all">{all_html}</span><span class="v-own">{own_html}</span>'

def standalone_counts(a):
    st = a.get("standalones") or []
    return len(st), sum(1 for x in st if standalone_title(x)[1])

def is_done(o, t):
    """A series is completed when every book in it is owned."""
    return 1 if t > 0 and o == t else 0


def surname_of(a):
    sort = (a.get("authorSort") or "").strip()
    if "," in sort:
        return sort.split(",", 1)[0].strip()
    parts = (a.get("name") or "").split()
    return parts[-1] if parts else ""

def book_dom_id(b, used):
    """Stable HTML id for a book row, unique within the page."""
    base = "book-" + slugify(book_key(b))
    bid, n = base, 2
    while bid in used:
        bid = f"{base}-{n}"; n += 1
    used.add(bid)
    return bid

def standalone_title(x):
    """Parse a standalones list entry (string or dict) into title, optional owned."""
    if isinstance(x, dict):
        title = x.get("title") or x.get("name") or ""
        owned = x.get("owned")
        return title, owned
    s = str(x or "").strip()
    owned = None
    if re.search(r"(?:—|-)?\s*owned\s*$", s, re.I) or re.search(r"\(owned\)\s*$", s, re.I):
        owned = True
        s = re.sub(r"\s*[—-]\s*owned\s*$", "", s, flags=re.I)
        s = re.sub(r"\s*\(owned\)\s*$", "", s, flags=re.I).strip()
    return s, owned

def build_search_index(authors):
    """Compact catalogue index for as-you-type search. Excludes archived/excluded items
    because `authors` is already filtered by load()."""
    idx = {"authors": [], "series": [], "books": []}
    for a in authors:
        aname = a.get("name") or a["slug"]
        _sn, so = standalone_counts(a)
        a_owned = so + sum(counts(s)[1] for s in a.get("seriesData") or [])
        idx["authors"].append({
            "name": aname,
            "surname": surname_of(a),
            "genre": a.get("primaryGenre") or "",
            "o": a_owned,
            "url": f'authors/{a["slug"]}.html',
        })
        for s in a.get("seriesData") or []:
            idx["series"].append({
                "name": s.get("series") or s["slug"],
                "author": aname,
                "year": s.get("firstYear") or None,
                "o": counts(s)[1],
                "url": f'series/{a["slug"]}/{s["slug"]}.html',
                **({"f": fmt_code(*(c > 0 for c in series_fmt_counts(s)))} if counts(s)[1] else {}),
            })
            used = set()
            for b in s.get("books") or []:
                bid = book_dom_id(b, used)
                rec = {
                    "title": b.get("title") or "",
                    "series": s.get("series") or s["slug"],
                    "author": aname,
                    "owned": bool(b.get("owned")),
                    "url": f'series/{a["slug"]}/{s["slug"]}.html#{bid}',
                }
                if b.get("owned"):
                    rec["f"] = fmt_code(*book_fmt(b))
                if b.get("n") not in (None, ""):
                    rec["n"] = str(b["n"])
                idx["books"].append(rec)
        used_st = set()
        for x in a.get("standalones") or []:
            title, owned = standalone_title(x)
            if not title:
                continue
            sid = "standalone-" + slugify(title)
            n = 2; base = sid
            while sid in used_st:
                sid = f"{base}-{n}"; n += 1
            used_st.add(sid)
            rec = {
                "title": title,
                "series": "",
                "author": aname,
                "standalone": True,
                "url": f'authors/{a["slug"]}.html#{sid}',
            }
            if owned is not None:
                rec["owned"] = bool(owned)
                if owned:
                    rec["f"] = "k"
            idx["books"].append(rec)
    return idx

def book_fmt(b):
    f = b.get("_fmt") or {}
    return bool(f.get("k")), bool(f.get("p"))

FMT_UI = {   # per format: link text and issue-title prefix for (mark, unmark)
    "kindle": {"key": "k", "mark": ("Mark ebook", "Mark owned"), "unmark": ("Not ebook", "Mark not owned")},
    "paperback": {"key": "p", "mark": ("Mark paperback", "Mark paperback"), "unmark": ("Not paperback", "Not paperback")},
}

def ownership_link(a, s, b, fmt="kindle"):
    """Mark ebook / Not ebook (fmt kindle, which means any ebook) or Mark paperback / Not paperback (fmt paperback).
    The desired new state for that format goes in the shelf-own block (owned: true|false)."""
    ui = FMT_UI[fmt]
    have = book_fmt(b)[0 if fmt == "kindle" else 1]
    want = not have
    text, prefix = ui["mark"] if want else ui["unmark"]
    title = f'{prefix}: {b["title"]} ({s["series"]})'
    author = b.get("_ownAuthor") or a["slug"]
    series = b.get("_ownSeries") or s["slug"]
    book = b.get("_ownBook") or book_field(b)
    return issue_link("own", title, {
        "type": "book", "author": author, "series": series,
        "book": book, "format": fmt, "owned": want,
    }, css="own-toggle", text=text,
        extra=f' data-own="{esc(rec_id_next(a, s, b))}" data-fmt="{fmt}" data-want="{1 if want else 0}"')

def ownership_links(a, s, b):
    return ownership_link(a, s, b, "kindle") + ownership_link(a, s, b, "paperback")

# ---- format overlays (corner badges on covers) ----
def fmt_code(k, p):
    return ("k" if k else "") + ("p" if p else "")

def fmt_text(k, p):
    if k and p: return "Owned: ebook + paperback"
    if k: return "Owned: ebook"
    if p: return "Owned: paperback"
    return ""

def fmt_chips(k, p):
    return ('<i class="fk" aria-hidden="true">E</i>' if k else "") + ('<i class="fp" aria-hidden="true">P</i>' if p else "")

def fmt_overlay(k, p, size="", tip=None):
    """Corner badge for a cover. Always rendered (empty when not owned) so assets/view.js can fill it
    after an instant flip. size: '' (normal), 'sm' (small covers), 'xs' (smallest: shows dots)."""
    text = tip if (tip and (k or p)) else fmt_text(k, p)
    cls = "fmt" + (f" {size}" if size else "")
    if not (k or p):
        return f'<span class="{cls}" data-fmt="" aria-hidden="true"></span>'
    return f'<span class="{cls}" data-fmt="{fmt_code(k, p)}" role="img" aria-label="{esc(text)}" title="{esc(text)}">{fmt_chips(k, p)}</span>'

def series_fmt_counts(s):
    ks = sum(1 for b in s["books"] if book_fmt(b)[0])
    ps = sum(1 for b in s["books"] if book_fmt(b)[1])
    return ks, ps

def series_overlay(s, size=""):
    """Series-level badge for stacked thumbnails: formats owned anywhere in the series."""
    ks, ps = series_fmt_counts(s)
    t = len(s["books"])
    bits = ([f"ebook {ks}"] if ks else []) + ([f"paperback {ps}"] if ps else [])
    tip = f'Owned: {", ".join(bits)} of {t} books' if bits else None
    return fmt_overlay(ks > 0, ps > 0, size, tip)

def rec_id_next(a, s, b):
    """Stable book id. Co-authored listings share the canonical id set by apply_formats."""
    return b.get("_ownId") or f'{a["slug"]}/{s["slug"]}/{book_key(b)}'

def rec_id_unstarted(p):
    return p.get("id") or f'{p["author"]}/{p["series"]}'

def rec_id_new(p):
    return p.get("id") or f'{slugify(p.get("author") or "")}/{slugify(p.get("series") or p.get("book") or "")}'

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
FORMATS = ("kindle", "paperback")
FORMAT_LABEL = {"kindle": "Kindle", "paperback": "paperback"}
PURCH = {"kindle": {}, "paperback": {}}        # format -> {book id: purchase entry}
PURCH_ASIN = {"kindle": {}, "paperback": {}}   # format -> {ASIN: purchase entry} (fallback match)

def _read_json(path, label):
    try:
        return json.load(open(path))
    except Exception as e:
        warnings.append(f"{label}: bad JSON {e}")
        return None

def load_purchases():
    """data/kindle-purchases.json and data/paperback-purchases.json: purchases matched to books.
    Either a list or {"purchases": [...]}; each entry has title, asin, orderDate, gmailMessageId,
    bookId (author-slug/series-slug/<n or title-slug>, null when unmatched)."""
    for fmt in FORMATS:
        PURCH[fmt] = {}; PURCH_ASIN[fmt] = {}
        f = LIB / f"{fmt}-purchases.json"
        if not f.exists():
            continue
        cfg = _read_json(f, f"{fmt}-purchases.json")
        raw = cfg.get("purchases", []) if isinstance(cfg, dict) else cfg
        for e in raw if isinstance(raw, list) else []:
            if not isinstance(e, dict):
                continue
            bid = e.get("bookId") or e.get("matchedBookId")
            if bid:
                PURCH[fmt][str(bid)] = e
            elif e.get("asin"):
                PURCH_ASIN[fmt][str(e["asin"]).upper()] = e

def load_ownership_overrides():
    """Load data/ownership-overrides.json. Keys are author/series/<n or title-slug>.
    Values: {"kindle": true|false, "paperback": true|false, "date", "issue"}; each format key is
    optional. A legacy {"owned": x} value means the Kindle format."""
    global OWN
    OWN = {}
    f = LIB / "ownership-overrides.json"
    if not f.exists():
        return
    cfg = _read_json(f, "ownership-overrides.json")
    if cfg is None:
        return
    raw = cfg.get("overrides", cfg)
    def norm(v):
        if isinstance(v, bool):
            return {"kindle": v}
        d = dict(v)
        if "owned" in d:                      # legacy: owned means Kindle
            d.setdefault("kindle", d.pop("owned"))
        return d
    if isinstance(raw, dict):
        for k, v in raw.items():
            if not k or str(k).startswith("_"):
                continue
            OWN[k] = norm(v)
    elif isinstance(raw, list):
        for v in raw:
            if not isinstance(v, dict):
                continue
            k = v.get("id") or f'{v.get("author","")}/{v.get("series","")}/{v.get("book","")}'
            OWN[k] = norm(v)

def book_id_keys(a, s, b):
    return [
        f'{a["slug"]}/{s["slug"]}/{book_key(b)}',
        f'{a["slug"]}/{s["slug"]}/{b.get("n")}',
        f'{a["slug"]}/{s["slug"]}/{b.get("title")}',
    ]

def amazon_asin(b):
    m = re.search(r"/dp/([A-Z0-9]{10})", b.get("amazonUrl") or "", re.I)
    return m.group(1).upper() if m else None

def norm_book_title(t):
    s = (t or "").casefold().replace("\u2019", "'").replace("\u2018", "'").replace("`", "'")
    s = re.sub(r"[^a-z0-9]+", " ", s)
    return re.sub(r"\s+", " ", s).strip()

def series_parties(a, s):
    """Author slugs that belong to this listing: the page, authorSlug, and coAuthorSlugs."""
    parties = {a["slug"]}
    if s.get("authorSlug"):
        parties.add(s["authorSlug"])
    for c in s.get("coAuthorSlugs") or []:
        if c:
            parties.add(c)
    return parties

def listing_book_titles(s):
    return {norm_book_title(b.get("title")) for b in s.get("books") or [] if b.get("title")}

def is_coauthor_listing(a, s):
    """True if this listing is (or belongs to) a co-authored series, not a solo work on one page."""
    if s.get("coAuthorSlugs"):
        return True
    return bool(s.get("authorSlug") and s["authorSlug"] != a["slug"])

def listings_same_series(a1, s1, a2, s2):
    """True when two author listings are the same co-authored series, not merely the same slug."""
    # Two series on the same author page are distinct, even if a title coincides.
    if a1["slug"] == a2["slug"]:
        return False
    if not (series_parties(a1, s1) & series_parties(a2, s2)):
        return False
    if not (is_coauthor_listing(a1, s1) or is_coauthor_listing(a2, s2)):
        return False
    if s1.get("slug") and s1["slug"] == s2.get("slug"):
        return True
    t1, t2 = norm_book_title(s1.get("series")), norm_book_title(s2.get("series"))
    if t1 and t1 == t2:
        return True
    A, B = listing_book_titles(s1), listing_book_titles(s2)
    if not A or not B:
        return False
    inter = A & B
    if not inter:
        return False
    smaller = min(len(A), len(B))
    return len(inter) == smaller or len(inter) / smaller >= 0.5

def group_series_listings(authors):
    """Union-find groups of (author, series) that are the same co-authored series."""
    nodes = [(a, s) for a in authors for s in a.get("seriesData") or []]
    parent = list(range(len(nodes)))

    def find(i):
        while parent[i] != i:
            parent[i] = parent[parent[i]]
            i = parent[i]
        return i

    def union(i, j):
        ri, rj = find(i), find(j)
        if ri != rj:
            parent[rj] = ri

    for i in range(len(nodes)):
        for j in range(i + 1, len(nodes)):
            if listings_same_series(*nodes[i], *nodes[j]):
                union(i, j)
    groups = {}
    for i, node in enumerate(nodes):
        groups.setdefault(find(i), []).append(node)
    return list(groups.values())

def cluster_books(listings):
    """Within a series group, cluster listings of the same book by normalised title."""
    buckets = {}
    for a, s in listings:
        for b in s.get("books") or []:
            key = norm_book_title(b.get("title")) or f"{a['slug']}/{s['slug']}/{book_key(b)}"
            buckets.setdefault(key, []).append((a, s, b))
    return list(buckets.values())

def canonical_listing(cluster):
    """Prefer the primary authorSlug listing that has this book, else the fullest series, then slug."""
    def sort_key(item):
        a, s, b = item
        primary = 0 if a["slug"] == (s.get("authorSlug") or a["slug"]) else 1
        return (primary, -len(s.get("books") or []), a["slug"], s["slug"], book_key(b))
    return sorted(cluster, key=sort_key)[0]

def all_book_keys(cluster, canon=None):
    keys = []
    seen = set()
    for a, s, b in cluster + (([canon] if canon else [])):
        for k in book_id_keys(a, s, b):
            if k not in seen:
                seen.add(k)
                keys.append(k)
    return keys

def apply_formats(authors):
    """Per book, which formats are owned. Precedence, per format (later wins):
    Kindle (= Kindle or any other ebook): series JSON 'owned' (Kindle library) < kindle-purchases.json < ownership-overrides kindle.
    Paperback: paperback-purchases.json < ownership-overrides paperback.
    Then b['owned'] = Kindle or paperback, so every 'owned' on the site means any format.

    Co-authored listings of the same book share one canonical id (primary author / series / book)
    and one ownership result. An override, purchase, or Kindle-library flag on any listing's key
    applies to every listing of that book. The build fails if two listings of the same book
    would still disagree after that merge.
    """
    for cluster in (book for group in group_series_listings(authors) for book in cluster_books(group)):
        canon_a, canon_s, canon_b = canonical_listing(cluster)
        canon_id = f'{canon_a["slug"]}/{canon_s["slug"]}/{book_key(canon_b)}'
        canon_book = book_field(canon_b)
        keys = all_book_keys(cluster, (canon_a, canon_s, canon_b))
        asins = {amazon_asin(b) for _a, _s, b in cluster if amazon_asin(b)}
        have = {"kindle": any(bool(b.get("owned")) for _a, _s, b in cluster), "paperback": False}
        ksrc = ["library"] if have["kindle"] else []
        for fmt in FORMATS:
            if any(k in PURCH[fmt] for k in keys) or any(asin in PURCH_ASIN[fmt] for asin in asins):
                have[fmt] = True
                if fmt == "kindle":
                    ksrc.append("purchase")
        hits = [(k, OWN[k]) for k in keys if k in OWN]
        if hits:
            for fmt in FORMATS:
                vals = [(hit.get("date") or "", k == canon_id, k, hit[fmt]) for k, hit in hits if hit.get(fmt) is not None]
                if not vals:
                    continue
                uniq = {v[3] for v in vals}
                if len(uniq) > 1:
                    shown = ", ".join(f"{k}={val}" for _d, _c, k, val in vals)
                    warnings.append(
                        f"ownership: conflicting {fmt} overrides for {canon_id} ({shown}); "
                        "using the latest dated value, canonical key first on a tie"
                    )
                # latest date wins; on a tie, prefer the canonical key (True sorts after False... we want canonical first so reverse c)
                vals.sort(key=lambda x: (x[0], x[1]))
                have[fmt] = bool(vals[-1][3])
                if fmt == "kindle":
                    ksrc = ["override"] if have[fmt] else []
        for a, s, b in cluster:
            if hits:
                b["_ownedOverride"] = True
            b["_ksrc"] = list(ksrc)
            b["_fmt"] = {"k": have["kindle"], "p": have["paperback"]}
            b["owned"] = have["kindle"] or have["paperback"]
            b["_ownId"] = canon_id
            b["_ownAuthor"] = canon_a["slug"]
            b["_ownSeries"] = canon_s["slug"]
            b["_ownBook"] = canon_book
    check_shared_ownership(authors)

def check_shared_ownership(authors):
    """Fail the build if co-author listings of the same book still have different ownership."""
    for group in group_series_listings(authors):
        if len(group) < 2:
            continue
        for cluster in cluster_books(group):
            if len(cluster) < 2:
                continue
            states = []
            for a, s, b in cluster:
                states.append(((a["slug"], s["slug"], book_key(b)), book_fmt(b), bool(b.get("owned"))))
            fmts = {st[1] for st in states}
            owns = {st[2] for st in states}
            if len(fmts) > 1 or len(owns) > 1:
                detail = ", ".join(f"{i[0][0]}/{i[0][1]}/{i[0][2]} k={i[1][0]} p={i[1][1]} owned={i[2]}" for i in states)
                errors.append(
                    f"ownership: co-author listings of the same book disagree ({detail})"
                )

def load():
    load_exclusions()
    load_ownership_overrides()
    load_purchases()
    rows = {Path(f).stem: json.load(open(f)) for f in glob.glob(str(LIB / "rows" / "*.json"))}
    authors = []
    for af in sorted(glob.glob(str(LIB / "*" / "author.json"))):
        adir = Path(af).parent; aslug = adir.name
        if aslug in ("repo", "site", "archive") or aslug.startswith("_"): continue
        if author_excluded(aslug): continue
        try: a = json.load(open(af))
        except Exception as e: warnings.append(f"{af}: bad JSON {e}"); continue
        if not a.get("name"):
            warnings.append(f"{aslug}: author.json missing name, skipped"); continue
        row = rows.get(aslug, {})
        a.setdefault("slug", aslug)
        for k in ("authorSort", "primaryGenre", "description"):
            if not a.get(k) and row.get(k): a[k] = row[k]
        if not a.get("authorSort"):
            parts = a["name"].split(); a["authorSort"] = f"{parts[-1]}, {' '.join(parts[:-1])}"
        files = {Path(f).stem: f for f in glob.glob(str(adir / "series" / "*.json"))}
        order = [s for s in a.get("series", []) if s in files] + sorted(s for s in files if s not in a.get("series", []))
        for s in a.get("series", []):
            if s not in files and not series_excluded(aslug, s):
                warnings.append(f"{aslug}: author.json lists series '{s}' but series/{s}.json is missing")
        series = []
        for s in order:
            if series_excluded(aslug, s): continue
            try: d = json.load(open(files[s]))
            except Exception as e: warnings.append(f"{files[s]}: bad JSON {e}"); continue
            d["slug"] = s
            d["books"] = [b for b in (d.get("books") or []) if not book_excluded(aslug, s, b)]
            d["firstYear"] = as_int(d.get("firstYear")) or min([as_int(b.get("year")) or 9999 for b in d["books"]] or [9999])
            series.append(d)
        if not series and not a.get("standalones"):
            warnings.append(f"{aslug}: no series data, skipped"); continue
        a["seriesData"] = series
        authors.append(a)
    apply_formats(authors)
    return authors

def counts(s):
    return len(s["books"]), sum(1 for b in s["books"] if b.get("owned"))

def years_of(s):
    if s.get("years"): return s["years"]
    ys = sorted(y for y in (as_int(b.get("year")) for b in s["books"]) if y)
    if not ys: return str(s.get("firstYear") or "")
    return str(ys[0]) if ys[0] == ys[-1] else f"{ys[0]}–{ys[-1]}"

# ---------- html ----------
SITE_HOST = "mortenhoustonludvigsen.github.io"

def external_tabs(markup):
    """One link rule. Every <a> that points off the site (http/https to another host: Amazon, GitHub issues
    and repo links, map sources, author sites) gets target="_blank" rel="noopener". Links within the site
    (relative, or this site's own host) are left alone, so they open in the same tab. The link check
    enforces both halves."""
    def fix(m):
        tag = m.group(0)
        h = re.search(r'\shref="([^"]*)"', tag)
        if not h: return tag
        u = urlparse(html.unescape(h.group(1)))
        if u.scheme not in ("http", "https") or (u.hostname or "").lower() == SITE_HOST: return tag
        if not re.search(r'\starget=', tag):
            tag = tag[:-1] + ' target="_blank">'
        r = re.search(r'\srel="([^"]*)"', tag)
        if not r:
            tag = tag[:-1] + ' rel="noopener">'
        elif "noopener" not in r.group(1).split():
            tag = tag.replace(r.group(0), ' rel="' + (r.group(1) + " noopener").strip() + '"', 1)
        return tag
    return re.sub(r"<a\b[^>]*>", fix, markup)

def page(title, rel, body, desc="", kind="", nav=None):
    return external_tabs(_page(title, rel, body, desc, kind, nav))

def _page(title, rel, body, desc="", kind="", nav=None):
    """kind: home | tab | author | series | recs | archive | settings. The Owned/All toggle applies to home, genre, author and series pages.
    nav: selection for the left navigation (see nav_html)."""
    na = kind not in ("tab", "author", "series", "home")
    tcls = "view-toggle view-na" if na else "view-toggle"
    ttip = ' title="Applies to genre pages, author pages and series pages"' if na else ""
    nav_markup, here = nav_html(rel, nav)
    here_html = f'<span class="menu-here">{esc(here)}</span>' if here else ""
    return f"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta name="robots" content="noindex, nofollow">
<meta name="color-scheme" content="light dark">
<meta name="build" content="{BUILD_TOKEN}">
<title>{esc(title)}</title>
<meta name="description" content="{esc(desc)}">
<meta name="theme-color" content="#fbfaf8">
<link rel="icon" href="{rel}favicon.svg" type="image/svg+xml">
<link rel="icon" href="{rel}favicon.ico" sizes="16x16 32x32 48x48">
<link rel="apple-touch-icon" href="{rel}apple-touch-icon.png">
<link rel="manifest" href="{rel}site.webmanifest">
<link rel="stylesheet" href="{rel}style.css?v={BUILD_TOKEN}">
<script src="{rel}assets/view.js?v={BUILD_TOKEN}"></script>
<script src="{rel}assets/actions.js?v={BUILD_TOKEN}" defer></script>
<script src="{rel}assets/search.js?v={BUILD_TOKEN}" defer></script>
</head>
<body data-page="{kind}">
<button type="button" class="theme-toggle" id="theme-toggle" aria-label="Switch to dark mode" title="Switch to dark mode" hidden>
<svg class="ico-moon" viewBox="0 0 24 24" aria-hidden="true" focusable="false"><path d="M20.5 14.5A8.5 8.5 0 0 1 9.5 3.5a8.5 8.5 0 1 0 11 11z"/></svg>
<svg class="ico-sun" viewBox="0 0 24 24" aria-hidden="true" focusable="false"><circle cx="12" cy="12" r="4"/><path d="M12 2v2M12 20v2M4.9 4.9l1.4 1.4M17.7 17.7l1.4 1.4M2 12h2M20 12h2M4.9 19.1l1.4-1.4M17.7 6.3l1.4-1.4"/></svg>
</button>
<input type="checkbox" id="navtoggle" class="navtoggle" aria-label="Show or hide the menu">
<div class="shell">
<label class="menu-btn" for="navtoggle"><span class="menu-ico" aria-hidden="true">\u2630</span> Menu{here_html}</label>
<label class="nav-backdrop" for="navtoggle" aria-hidden="true"></label>
<aside class="side">
{nav_markup}
</aside>
<div class="content">
<header class="site-head wrap">
<div class="{tcls}" role="group" aria-label="Which books to show"{ttip} hidden>
<button type="button" data-view="owned" aria-pressed="true">Books I own</button>
<button type="button" data-view="all" aria-pressed="false">All books</button>
</div>
<form class="site-search" id="site-search" role="search" method="get" action="{rel}index.html" data-root="{rel}">
<label class="vh" for="site-search-q">Search the library</label>
<input type="search" id="site-search-q" name="q" placeholder="Search authors, series and books" autocomplete="off" autocapitalize="off" autocorrect="off" spellcheck="false" role="combobox" aria-autocomplete="list" aria-expanded="false" aria-controls="site-search-list" aria-haspopup="listbox">
<ul id="site-search-list" class="site-search-list" role="listbox" hidden></ul>
</form>
</header>
<main class="wrap">
{body}
</main>
<footer class="foot wrap">{SITE_TITLE} · last updated {esc(UPDATED)} · owned marks from my Kindle library (amazon.com), book purchases and manual toggles; E = ebook (Kindle or other), P = paperback · <a href="{rel}settings.html">Settings</a></footer>
</div>
</div>
</body>
</html>
"""

def build_settings():
    body = (
        crumbs([("Shelf Indulgence", "index.html"), ("Settings", "")])
        + """
<h1>Settings</h1>
<p class="lede">Save a GitHub personal access token in this browser so Remove, Restore, Delete permanently, Add author, Mark owned and Mark not owned can create the issue directly, without opening the new-issue page. With no token saved, those links still open the pre-filled form in a new tab.</p>
<form id="shelf-token-form" class="settings-form" action="#" method="post">
<label class="settings-label" for="shelf-token">Personal access token</label>
<input type="password" id="shelf-token" name="token" autocomplete="off" spellcheck="false" aria-describedby="shelf-token-help">
<div class="settings-actions">
<button type="submit" id="shelf-token-save">Save</button>
<button type="button" id="shelf-token-remove">Remove</button>
<button type="button" id="shelf-token-test">Test</button>
</div>
</form>
<p id="shelf-token-status" class="note" role="status"></p>
<h2>How to create a token</h2>
<ol class="settings-steps">
<li>Open <a href="https://github.com/settings/personal-access-tokens/new" rel="noopener">https://github.com/settings/personal-access-tokens/new</a> and sign in as <strong>MortenHoustonLudvigsen</strong>.</li>
<li>Give the token a name (for example, “Shelf Indulgence actions”) and pick an expiry.</li>
<li>Under <strong>Repository access</strong>, choose <strong>Only select repositories</strong> and select <strong>ShelfIndulgence</strong>.</li>
<li>Under <strong>Permissions</strong>, set <strong>Issues</strong> to <strong>Read and write</strong>. Metadata read access is granted automatically.</li>
<li>Generate the token, copy it, paste it above, and click Save. Use Test to confirm it can read the repository.</li>
</ol>
<p id="shelf-token-help" class="note">The token is stored only in this browser’s localStorage (key <code>shelfIndulgenceToken</code>). It is never written to the site or the repo. Other pages on <code>mortenhoustonludvigsen.github.io</code> could read it, so only use this on a machine you trust.</p>
"""
    )
    return page(f"Settings · {SITE_TITLE}", "", body, "Store a GitHub token so action links can create issues without opening the form.", kind="settings")


def crumbs(items):
    parts = []
    for label, href in items:
        parts.append(f'<a href="{esc(href)}">{esc(label)}</a>' if href else f'<span aria-current="page">{esc(label)}</span>')
    return '<nav class="crumbs" aria-label="Breadcrumb">' + '<span class="sep">›</span>'.join(parts) + "</nav>"

def badge(owned):
    """Owned / Not owned for items that only carry a Kindle flag (shorter works)."""
    return badge_fmt(bool(owned), False)

def badge_fmt(k, p):
    if k or p: return f'<span class="badge own">{esc(fmt_text(k, p))}</span>'
    return '<span class="badge no">Not owned</span>'

def bar(o, t):
    pct = round(100 * o / t) if t else 0
    return f'<span class="bar" aria-hidden="true"><span style="width:{pct}%"></span></span>'

def stack_html(a, s, rel):
    st = s.get("_stack")
    ov = series_overlay(s)
    if st: return f'<span class="stackw"><img class="stack" src="{rel}{st}" alt="" width="{STACK_W//2}" height="{STACK_H//2}" loading="lazy" decoding="async">{ov}</span>'
    return f'<span class="stackw"><span class="stack ph">{esc(s["series"][:2])}</span>{ov}</span>'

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

def tab_href(slug):
    if slug == "recommendations": return "recommendations.html"
    if slug == "archive": return "archive.html"
    return f"genre-{slug}.html"

# ---------- left navigation ----------
NAV = []              # main genre groups (with subs), in order
SUB_BY_GENRE = {}     # primary genre -> (group, sub)
GROUP_BY_EXTRA = {}   # series-only genre (e.g. Science Fantasy) -> group
REC_SUBS = [("next-in-series", "Next in series", "Next in series I have started"),
            ("unstarted", "Not started", "Series I have not started, by authors I already read"),
            ("new-authors", "New authors", "New authors and series I might like")]
REC_PAGE = {"next-in-series": "next-in-series.html", "unstarted": "not-started.html", "new-authors": "new-authors.html"}

def load_nav(authors):
    """Left navigation from tabs.json 'groups': main items with one sub item per primary genre that has authors."""
    NAV.clear(); SUB_BY_GENRE.clear(); GROUP_BY_EXTRA.clear()
    cfg = {}
    f = LIB / "tabs.json"
    if f.exists():
        try: cfg = json.load(open(f))
        except Exception as e: warnings.append(f"tabs.json: bad JSON {e}")
    for g in cfg.get("groups", []):
        grp = {"slug": g["slug"], "title": g["title"], "short": g.get("short") or g["title"], "intro": g.get("intro", ""),
               "href": f'genre-{g["slug"]}.html', "subs": [], "authors": []}
        for sd in g.get("subs", []):
            sub = {"genre": sd["genre"], "short": sd.get("short") or sd["genre"], "title": sd.get("title") or sd["genre"],
                   "slug": sd["slug"], "intro": sd.get("intro", ""), "href": f'genre-{g["slug"]}-{sd["slug"]}.html', "authors": [], "group": grp}
            grp["subs"].append(sub); SUB_BY_GENRE[sd["genre"]] = (grp, sub)
        for x in g.get("extra", []): GROUP_BY_EXTRA[x] = grp
        NAV.append(grp)
    if not NAV: warnings.append("tabs.json has no 'groups'; no genre navigation"); return
    for a in authors:
        genre = a.get("primaryGenre") or "Other"
        if genre not in SUB_BY_GENRE:
            grp = NAV[-1]
            sub = {"genre": genre, "short": genre, "title": genre, "slug": slugify(genre), "intro": "",
                   "href": f'genre-{grp["slug"]}-{slugify(genre)}.html', "authors": [], "group": grp}
            grp["subs"].append(sub); SUB_BY_GENRE[genre] = (grp, sub)
            warnings.append(f"genre '{genre}' ({a['name']}) is not in tabs.json groups; added as a sub item of '{grp['title']}'")
        SUB_BY_GENRE[genre][1]["authors"].append(a)
    for grp in NAV:
        grp["subs"] = [s for s in grp["subs"] if s["authors"]]
        grp["authors"] = [a for s in grp["subs"] for a in s["authors"]]
    NAV[:] = [g for g in NAV if g["authors"]]

def sel_genre(genre):
    hit = SUB_BY_GENRE.get(genre or "Other")
    return {"group": hit[0]["slug"], "sub": hit[1]["slug"]} if hit else {}

def sel_author(a):
    return sel_genre(a.get("primaryGenre") or "Other")

def sel_series(a, s):
    g = s.get("genre")
    if g and g in SUB_BY_GENRE: return sel_genre(g)
    if g and g in GROUP_BY_EXTRA: return {"group": GROUP_BY_EXTRA[g]["slug"]}
    return sel_author(a)

def nav_html(rel, sel):
    """Static left navigation. sel = {group, sub, page}: group is 'recommendations', 'archive' or a genre group slug;
    page=True marks the exact current page (aria-current=page), otherwise the item is only selected (aria-current=true).
    Returns (html, label of the selected item for the phone menu button)."""
    sel = sel or {}
    page = bool(sel.get("page"))
    label = []
    def a(href, text, title, selected, current, cls):
        c = f'{cls} sel' if selected else cls
        cur = ' aria-current="page"' if current else (' aria-current="true"' if selected else "")
        return f'<a class="{c}" href="{rel}{href}" title="{esc(title)}"{cur}>{esc(text)}</a>'
    def group(slug, text, title, href, subs):
        on = sel.get("group") == slug
        if on: label.append(text)
        li = [f'<li class="nav-grp"><details{" open" if on else ""}><summary>'
              f'{a(href, text, title, on, on and page and not sel.get("sub"), "nav-main")}</summary><ul class="nav-sub">']
        for key, st, stitle, shref in subs:
            sub_on = on and sel.get("sub") == key
            if sub_on: label.append(st)
            li.append(f'<li>{a(shref, st, stitle, sub_on, sub_on and page, "nav-subitem")}</li>')
        li.append("</ul></details></li>")
        return "".join(li)
    items = []
    for g in NAV:
        items.append(group(g["slug"], g["short"], g["title"], g["href"],
                           [(s["slug"], s["short"], s["title"], s["href"]) for s in g["subs"]]))
    items.append(group("recommendations", "Recommendations", "Recommendations", "recommendations.html",
                       [(k, st, t, REC_PAGE[k]) for k, st, t in REC_SUBS]))
    arch = sel.get("group") == "archive"
    if arch: label.append("Archive")
    items.append(f'<li class="nav-end">{a("archive.html", "Archive", "Archive: removed items", arch, arch and page, "nav-main")}</li>')
    brand = f'<a class="nav-brand" href="{rel}index.html" title="{esc(SITE_TITLE)} — home">{esc(SITE_TITLE)}</a>'
    return ('<nav class="sidenav" id="sidenav" aria-label="Library sections">' + brand +
            '<ul class="nav-list">' + "".join(items) + "</ul></nav>",
            " \u203a ".join(label))

def brand(lede=None):
    return f'<header class="hero"><h1>{SITE_TITLE}</h1>' + (f'<p class="lede">{esc(lede)}</p>' if lede else "") + "</header>"

def author_meta(a, ss, to, tb, page=False):
    """Stats line. Authors with no series (standalone novels only) show their standalone count instead."""
    if ss:
        return f"{len(ss)} series · I own {to} of the {tb} books" if page else f"{len(ss)} series · {to} of {tb} books owned"
    st = a.get("standalones") or []
    owned = sum(1 for x in st if "owned" in str(x).lower() and "not owned" not in str(x).lower())
    return f"{len(st)} standalone novels, no series · {owned} owned" if not page else f"No series: {len(st)} standalone novels · I own {owned}"

def author_meta_dual(a, ss, page=False):
    """Stats line in both renderings: all books, and books I own (only owned series and standalones count)."""
    tb = sum(counts(s)[0] for s in ss); to = sum(counts(s)[1] for s in ss)
    all_txt = author_meta(a, ss, to, tb, page)
    sn, so = standalone_counts(a)
    if ss:
        ns_own = sum(1 for s in ss if counts(s)[1] > 0)
        if ns_own == 0 and so > 0:
            own_txt = f"No owned series · I own {so} standalone novels" if page else f"{so} standalone novels owned"
        else:
            own_txt = f"{ns_own} series · I own {to} books" if page else f"{ns_own} series · {to} books owned"
    else:
        own_txt = f"I own {so} standalone novels" if page else f"{so} standalone novels owned"
    return dual(esc(all_txt), esc(own_txt))


def amz_href(url):
    """Return a usable Amazon (or other http) URL, or ''. Never invent a search fallback."""
    if not url or not isinstance(url, str):
        return ""
    u = url.strip()
    if not u:
        return ""
    parsed = urlparse(u)
    if parsed.scheme not in ("http", "https") or not (parsed.hostname or ""):
        return ""
    path_q = (parsed.path or "") + "?" + (parsed.query or "")
    # a search URL is not a known author/series/book page
    if parsed.path.rstrip("/") == "/s" or parsed.path.startswith("/s/"):
        return ""
    return u

def amz_link(url, label, cls="amz rlink", title=None):
    href = amz_href(url)
    if not href or not label:
        return ""
    t = f' title="{esc(title)}"' if title else ""
    return f'<a class="{cls}" href="{esc(href)}"{t}>{esc(label)}</a>'

def author_block(a):
    ss = sorted(a["seriesData"], key=lambda s: (s["firstYear"], sort_key_title(s["series"])))
    tb = sum(counts(s)[0] for s in ss); to = sum(counts(s)[1] for s in ss)
    sn, so = standalone_counts(a)
    rm = issue_link("remove", f'Remove author: {a["name"]}', {"type": "author", "author": a["slug"]})
    a_amz = amz_link(a.get("amazonAuthorUrl"), "Amazon author page")
    genre = a.get("primaryGenre") or "Other"
    out = [f'<article class="author" data-sort="{esc(a["authorSort"].casefold())}" data-genre="{esc(genre)}" '
           f'data-o="{to + so}" data-t="{tb}" data-so="{so}" data-sn="{sn}">'
           f'<div class="author-head-row">'
           f'<a class="author-head" href="authors/{a["slug"]}.html">'
           f'<span class="name">{esc(a["name"])} <span class="chev">›</span></span>'
           f'<span class="meta"><span class="gtag">{esc(genre)} · </span>{author_meta_dual(a, ss)}</span>'
           f'<span class="desc">{esc(a.get("description",""))}</span></a>'
           f'<span class="ahead-side">{a_amz}{rm}</span></div>'] + (['<div class="strip">'] if ss else [])
    for s in ss:
        t, o = counts(s)
        fy = s["firstYear"]
        s_amz = amz_link(s.get("amazonSeriesUrl"), "Amazon series", title="Amazon series page")
        out.append(f'<div class="card" data-o="{o}" data-t="{t}" data-done="{is_done(o, t)}">'
                   f'<a class="stretch" href="series/{a["slug"]}/{s["slug"]}.html">'
                   f'{stack_html(a, s, "")}'
                   f'<span class="ctitle">{esc(s["series"])}</span>'
                   f'<span class="cmeta">{dual(f"{fy} · {o}/{t}", f"{fy} · {o} owned")}</span>{bar(o, t)}</a>'
                   f'{s_amz}</div>')
    out.append("</div></article>" if ss else "</article>")
    return "\n".join(out)

def toolbar_html(genres=None, sort=False):
    """Sort / genre filter / completed-series controls. Hidden until assets/view.js un-hides them."""
    parts = ['<div class="toolbar" data-toolbar hidden>']
    if sort:
        opts = '<option value="surname">Surname</option><option value="books">Book count</option>'
        parts.append(f'<label>Sort <select data-sort-select>{opts}</select></label>')
    if genres:
        parts.append('<label>Genre <select data-genre-select><option value="">All genres</option>'
                     + "".join(f'<option value="{esc(g)}">{esc(g)}</option>' for g in genres) + '</select></label>')
    parts.append('<label class="check"><input type="checkbox" data-hide-done> Hide completed series</label>')
    parts.append("</div>")
    return "".join(parts)

def build_genre_page(group, sub=None):
    """Main genre item (all authors in the group, grouped by sub-genre) or one sub-genre page."""
    authors = sub["authors"] if sub else group["authors"]
    title = sub["title"] if sub else group["title"]
    n = len(authors)
    ns = sum(len(a["seriesData"]) for a in authors)
    n_own = sum(1 for a in authors if sum(counts(s)[1] for s in a["seriesData"]) + standalone_counts(a)[1] > 0)
    ns_own = sum(1 for a in authors for s in a["seriesData"] if counts(s)[1] > 0)
    all_c = f'{n} author{"s" if n != 1 else ""} · {ns} series'
    own_c = f'{n_own} author{"s" if n_own != 1 else ""} · {ns_own} series'
    out = [brand(),
           f'<h2 class="tabtitle">{esc(title)} <span class="muted small" data-tab-counts>{dual(all_c, own_c)}</span></h2>']
    if sub:
        out.append(f'<p class="muted small crumb-up">Part of <a href="{group["href"]}">{esc(group["title"])}</a></p>')
    intro = (sub or {}).get("intro") or group.get("intro")
    if intro: out.append(f'<p class="lede">{esc(intro)}</p>')
    subs = [] if sub else group["subs"]
    multi = len(subs) > 1
    out.append(toolbar_html([s["genre"] for s in subs] if multi else None, sort=True))
    out.append('<div class="author-flat" data-author-flat></div>')
    blocks = subs if multi else [sub or subs[0]]
    for s in blocks:
        head = ""
        if multi:
            k = len(s["authors"])
            head = (f'<h3 class="subgenre"><a href="{s["href"]}" title="{esc(s["title"])}">{esc(s["title"])}</a> '
                    f'<span class="muted small">{k} author{"s" if k != 1 else ""}</span></h3>')
        out.append(f'<section class="genre" id="{esc(s["slug"])}" data-genre="{esc(s["genre"])}">{head}')
        for a in sorted(s["authors"], key=lambda a: a["authorSort"].casefold()): out.append(author_block(a))
        out.append("</section>")
    out.append('<p class="note">Series run left to right by the year their first book came out; the numbers are books owned out of books in the series.</p>')
    return page(f'{title} · {SITE_TITLE}', "", "\n".join(out), f'{title}: authors and their book series.', kind="tab",
                nav={"group": group["slug"], "sub": sub["slug"] if sub else None, "page": True})

# ---------- recommendations ----------
def load_recs():
    f = LIB / "recommendations.json"
    if not f.exists(): return {}
    try: return json.load(open(f))
    except Exception as e: warnings.append(f"recommendations.json: bad JSON {e}"); return {}

def book_year(b): return as_int(b.get("year"))

def series_tab(a, s, tabs, tab_by_genre):
    for g in (s.get("genre"), a.get("primaryGenre")):
        if g and g in tab_by_genre:
            return tab_by_genre[g]
    return (len(tabs), {"slug": "other", "title": "Other", "genres": []})

def tab_index(tabs):
    tab_by_genre = {}
    for i, t in enumerate(tabs):
        for g in t.get("genres", []):
            tab_by_genre[g] = (i, t)
    return tab_by_genre

def book_when(b):
    """Sortable YYYYMMDD, or 0 if unknown. Used to order Coming soon (soonest first)."""
    d = b.get("firstEditionDate") or b.get("date")
    if d and re.match(r"^\d{4}-\d{2}-\d{2}", str(d)):
        y, m, dd = str(d)[:10].split("-")
        try: return int(y) * 10000 + int(m) * 100 + int(dd)
        except Exception: pass
    y = book_year(b)
    return y * 10000 if y else 0

def is_upcoming(b, today, today_year):
    """True if the book is dated after today, or only a year after this year."""
    d = b.get("firstEditionDate") or b.get("date")
    if d and re.match(r"^\d{4}-\d{2}-\d{2}", str(d)):
        try: return datetime.date.fromisoformat(str(d)[:10]) > today
        except Exception: pass
    y = book_year(b)
    return bool(y and y > today_year)

def book_date_label(b):
    d = b.get("firstEditionDate") or b.get("date")
    if d and re.match(r"^\d{4}-\d{2}-\d{2}", str(d)):
        return esc(fmt_date(str(d)[:10]))
    y = book_year(b)
    return esc(y) if y else "year unknown"

def collect_next_series(authors, tabs, today, today_year):
    """Started series with unowned books, one record per series."""
    tab_by_genre = tab_index(tabs)
    rows = []
    for a in authors:
        for s in a["seriesData"]:
            if not any(b.get("owned") for b in s["books"]): continue
            missing = [b for b in s["books"] if not b.get("owned") and not rec_excluded(rec_id_next(a, s, b))]
            if not missing: continue
            nxt, rest = missing[0], missing[1:]
            idx, tab = series_tab(a, s, tabs, tab_by_genre)
            rows.append({
                "a": a, "s": s, "next": nxt, "rest": rest, "missing": missing, "books": s["books"],
                "tab": tab, "tab_idx": idx,
                "behind": len(missing),
                "upcoming": is_upcoming(nxt, today, today_year),
                "when": book_when(nxt),
                "out_books": sum(1 for b in missing if not is_upcoming(b, today, today_year)),
                "soon_books": sum(1 for b in missing if is_upcoming(b, today, today_year)),
            })
    return rows

def rec_flag(b, today, today_year, new_years):
    if is_upcoming(b, today, today_year): return '<span class="badge new">Upcoming</span>'
    y = book_year(b)
    if y and y > today_year - new_years: return '<span class="badge new">New</span>'
    return ""

def rec_book_actions(a, s, b):
    amz = f'<a class="amz rlink" href="{esc(b["amazonUrl"])}">Amazon</a>' if b.get("amazonUrl") else ""
    rid = rec_id_next(a, s, b)
    rm = issue_link("remove", f'Remove recommendation: {b["title"]}', {
        "type": "recommendation", "author": a["slug"], "series": s["slug"],
        "book": book_field(b), "section": "next", "id": rid,
    })
    own = ownership_links(a, s, b)
    return rid, amz, own, rm


def rec_book_line(b, today, today_year, new_years):
    num = f'#{esc(b["n"])} ' if b.get("n") else ""
    flag = rec_flag(b, today, today_year, new_years)
    return f'{num}{esc(b["title"])} · {book_date_label(b)}{(" " + flag) if flag else ""}'

def book_tip(b):
    """Plain tooltip: '#n Title, year'."""
    num = f'#{b["n"]} ' if b.get("n") not in (None, "") else ""
    d = b.get("firstEditionDate") or b.get("date")
    if d and re.match(r"^\d{4}-\d{2}-\d{2}", str(d)):
        year = fmt_date(str(d)[:10])
    else:
        y = book_year(b)
        year = str(y) if y else "year unknown"
    return f'{num}{b.get("title") or ""}, {year}'.strip(", ")

def strip_book_id(a, s, b, fallback=""):
    if a and s:
        return rec_id_next(a, s, b)
    return fallback or slugify(b.get("title") or "book")

def strip_book_href(a, s, b, series_href=None):
    return b.get("amazonUrl") or series_href or (f'series/{a["slug"]}/{s["slug"]}.html' if a and s else "")

def cover_strip_groups(books):
    """Split books in series order into (owned, first three unowned, remaining unowned).
    When there are no owned books, open starts at the first cover (no leading offset)."""
    owned, unowned = [], []
    for b in books or []:
        (owned if b.get("owned") else unowned).append(b)
    return owned, unowned[:3], unowned[3:]

def next_cover_link(a, s, b, today, today_year, group, i, z, series_href=None, fallback_id=""):
    cov = b.get("_cover")
    tip = book_tip(b)
    href = strip_book_href(a, s, b, series_href)
    if cov:
        img = (f'<img src="{cov[0]}" alt="{esc(tip)}" width="{cov[1]//2}" height="{cov[2]//2}" '
               f'loading="lazy" decoding="async">')
        label = ""
    else:
        img = '<span class="rcover ph" aria-hidden="true"></span>'
        label = f' aria-label="{esc(tip)}"'
    badge = '<span class="cbadge">Upcoming</span>' if is_upcoming(b, today, today_year) else ""
    bk, bp = book_fmt(b)
    bid = strip_book_id(a, s, b, fallback_id)
    return (f'<li class="is-{group}" style="--i:{i};--z:{z}" data-book="{esc(bid)}" '
            f'data-k="{1 if bk else 0}" data-p="{1 if bp else 0}">'
            f'<a class="rlink ccover" href="{esc(href)}" title="{esc(tip)}"{label}>'
            f'{img}{badge}{fmt_overlay(bk, bp, "sm")}</a></li>')

def cover_strip(books, a=None, s=None, today=None, today_year=None, series_href=None, fallback_id=""):
    """Horizontal strip of every book, in series order.

    Owned covers are tightly overlapped (with E/P badges). Then the first three
    unowned covers sit side by side, not overlapped. Then any further unowned
    covers overlap. When no book is owned, the first unowned cover starts at the
    left edge: no leading overlap offset or margin. Width is bounded by --max.
    """
    owned, open_, rest = cover_strip_groups(books)
    n, n_owned, n_open, n_rest = len(books or []), len(owned), len(open_), len(rest)
    items, gi = [], 0
    for group, group_books in (("owned", owned), ("open", open_), ("rest", rest)):
        for i, b in enumerate(group_books):
            items.append(next_cover_link(a, s, b, today, today_year, group, i, n - gi, series_href, fallback_id))
            gi += 1
    ggap = "6px" if owned and (open_ or rest) else "0px"
    series = (s.get("series") if s else "") or "this series"
    first = book_tip((open_ or rest or owned or [{}])[0]) if (open_ or rest or owned) else ""
    n_un = n_open + n_rest
    aria = f"{n} book{'s' if n != 1 else ''} in {series}, {n_un} not owned" + (f", next {first}" if n_un and first else "")
    style = (f"--n:{n};--owned:{n_owned};--open:{n_open};--rest:{n_rest};--ggap:{ggap}")
    return (f'<ol class="cstrip" style="{style}" data-owned-n="{n_owned}" data-open-n="{n_open}" '
            f'data-rest-n="{n_rest}" aria-label="{esc(aria)}">{"".join(items)}</ol>')

def recs_row(row, today, today_year, new_years, next_verb="Next"):
    """Shared compact row used by Next in series, Not started and New authors."""
    a, s, b = row.get("a"), row.get("s"), row["next"]
    href = row["href"]
    title = row["title"]
    strip = cover_strip(row["books"], a, s, today, today_year, href, row.get("id") or "")
    why_bits = []
    if row.get("why"):
        why_bits.append(esc(row["why"]))
    if row.get("why_html"):
        why_bits.append(row["why_html"])
    why = f'<span class="rwhy">{" · ".join(why_bits)}</span>' if why_bits else ""
    bk = bp = False
    bid = row.get("id") or ""
    if a and s and b:
        bid = bid or rec_id_next(a, s, b)
        bk, bp = book_fmt(b)
    k_attr = f' data-book="{esc(bid)}" data-k="{1 if bk else 0}" data-p="{1 if bp else 0}"' if bid else ""
    return (
        f'<li class="rrow next-row" data-next-row{k_attr} '
        f'data-genre="{esc(row["tab"]["slug"])}" data-sort="{esc(row["sort"])}" '
        f'data-series="{esc(row["series_sort"])}" data-behind="{row["behind"]}" '
        f'data-when="{row["when"]}" data-upcoming="{1 if row["upcoming"] else 0}" '
        f'data-out-books="{row["out_books"]}" data-soon-books="{row["soon_books"]}">'
        f'{strip}<span class="rbody">'
        f'<a class="rmain stretch" href="{esc(href)}">{esc(title)}</a>'
        f'<span class="rsub">{esc(row["author"])}{amz_link((a or {}).get("amazonAuthorUrl") if a else row.get("amazonAuthorUrl"), "Amazon author page")} · {esc(row["tab"]["title"])}</span>'
        f'<span class="rnext">{esc(next_verb)}: {rec_book_line(b, today, today_year, new_years)}</span>'
        f'{why}</span><span class="rside">{row["actions"]}{amz_link((s or {}).get("amazonSeriesUrl") if s else row.get("amazonSeriesUrl"), "Amazon series page")}</span></li>'
    )

def next_series_row(row, today, today_year, new_years):
    a, s, b = row["a"], row["s"], row["next"]
    rid, amz, own, rm = rec_book_actions(a, s, b)
    return recs_row({
        "a": a, "s": s, "next": b, "books": row["books"],
        "href": f'series/{a["slug"]}/{s["slug"]}.html', "title": s["series"],
        "author": a["name"], "tab": row["tab"],
        "sort": a["authorSort"].casefold(), "series_sort": sort_key_title(s["series"]),
        "behind": row["behind"], "when": row["when"], "upcoming": row["upcoming"],
        "out_books": row["out_books"], "soon_books": row["soon_books"],
        "actions": amz + own + rm, "id": rid,
    }, today, today_year, new_years, "Next")


def build_unstarted(recs, authors):
    by = {a["slug"]: a for a in authors}
    out = []
    for p in recs.get("unstarted", []):
        rid = rec_id_unstarted(p)
        if rec_excluded(rid) or author_excluded(p.get("author") or "") or series_excluded(p.get("author") or "", p.get("series") or ""):
            continue
        a = by.get(p["author"]); s = next((x for x in a["seriesData"] if x["slug"] == p["series"]), None) if a else None
        if not s: warnings.append(f"recommendations: unstarted pick {p['author']}/{p['series']} not found"); continue
        t, o = counts(s)
        if o: warnings.append(f"recommendations: {p['author']}/{p['series']} now has owned books; skipped"); continue
        p = dict(p, _id=rid)
        out.append((a, s, p.get("reason", ""), t, p))
    return out

def validate_unstarted(recs, authors):
    """Fail the build if a Not started pick is missing or now has any owned book.

    Next in series is computed from ownership, so a started series dropped here
    will appear there automatically when it still has an unowned book.
    """
    by = {a["slug"]: a for a in authors}
    for p in recs.get("unstarted", []):
        author, series = p.get("author") or "", p.get("series") or ""
        key = f"{author}/{series}"
        rid = rec_id_unstarted(p)
        if rec_excluded(rid) or author_excluded(author) or series_excluded(author, series):
            continue
        a = by.get(author)
        s = next((x for x in a["seriesData"] if x["slug"] == series), None) if a else None
        if not s:
            errors.append(f"recommendations: unstarted pick {key} not found")
            continue
        _t, o = counts(s)
        if o:
            errors.append(
                f"recommendations: unstarted pick {key} has {o} owned book(s); "
                "remove it from Not started (Next in series will list it if any book is still unowned)"
            )

SRC_NAMES = {"en.wikipedia.org": "Wikipedia", "isfdb.org": "ISFDB", "goodreads.com": "Goodreads", "penguinrandomhouse.com": "Publisher"}

def host_of(u):
    h = re.sub(r"^https?://(www\.)?", "", u).split("/")[0]
    return SRC_NAMES.get(h, h)

def recs_toolbar(used_tabs):
    chips = '<button type="button" data-next-genre="" aria-pressed="true">All</button>' + "".join(
        f'<button type="button" data-next-genre="{esc(t["slug"])}">{esc(t["title"])}</button>' for t in used_tabs)
    return (
        f'<div class="toolbar next-toolbar" data-next-toolbar hidden>'
        f'<div class="next-chips" data-next-chips role="group" aria-label="Filter by genre">{chips}</div>'
        f'<label>Sort <select data-next-sort>'
        f'<option value="surname">Author</option>'
        f'<option value="series">Series</option>'
        f'<option value="behind">Most books behind</option>'
        f'</select></label></div>'
    )

def recs_used_tabs(rows):
    used, seen = [], set()
    for r in sorted(rows, key=lambda x: x.get("tab_idx", 99)):
        slug = r["tab"]["slug"]
        if slug not in seen:
            seen.add(slug)
            used.append(r["tab"])
    return used

def recs_crumbs(current, rel=""):
    return crumbs([
        (SITE_TITLE, rel + "index.html"),
        ("Recommendations", rel + "recommendations.html"),
        (current, None),
    ])

def next_section_body(rows, today, today_year, new_years, recs):
    out_now = sorted((r for r in rows if not r["upcoming"]),
                     key=lambda r: (r["a"]["authorSort"].casefold(), r["s"]["firstYear"], sort_key_title(r["s"]["series"])))
    coming = sorted((r for r in rows if r["upcoming"]),
                    key=lambda r: (r["when"] or 99999999, r["a"]["authorSort"].casefold(), sort_key_title(r["s"]["series"])))
    def block(title, sid, kind, items, empty):
        body = "".join(next_series_row(r, today, today_year, new_years) for r in items)
        inner = f'<ul class="nlist">{body}</ul>' if items else f'<p class="note next-empty">{empty}</p>'
        return (f'<section class="next-block" id="{sid}" data-next-section="{kind}">'
                f'<h2>{title}</h2>{inner}</section>')
    return (
        block("Out now", "next-out", "out", out_now, "Nothing waiting on the shelf.")
        + block("Coming soon", "next-soon", "soon", coming, "None announced just now.")
    ), out_now, coming

def unstarted_row(item, today, today_year, new_years):
    a, s, reason, t, p, tab = item
    books = s["books"]
    nxt = next((b for b in books if not rec_excluded(rec_id_next(a, s, b))), books[0] if books else {"title": s["series"]})
    rid = rec_id_next(a, s, nxt) if nxt.get("title") else p["_id"]
    rm = issue_link("remove", f'Remove recommendation: {s["series"]}', {
        "type": "recommendation", "author": a["slug"], "series": s["slug"],
        "section": "unstarted", "id": p["_id"],
    })
    amz = f'<a class="amz rlink" href="{esc(nxt["amazonUrl"])}">Amazon</a>' if nxt.get("amazonUrl") else ""
    own = ownership_links(a, s, nxt) if nxt.get("title") and a else ""
    n_un = sum(1 for b in books if not b.get("owned"))
    n_soon = sum(1 for b in books if is_upcoming(b, today, today_year))
    return recs_row({
        "a": a, "s": s, "next": nxt, "books": books,
        "href": f'series/{a["slug"]}/{s["slug"]}.html', "title": s["series"],
        "author": a["name"], "tab": tab,
        "sort": a["authorSort"].casefold(), "series_sort": sort_key_title(s["series"]),
        "behind": n_un, "when": book_when(nxt), "upcoming": is_upcoming(nxt, today, today_year),
        "out_books": n_un - n_soon, "soon_books": n_soon,
        "actions": amz + own + rm, "id": rid, "why": f"Why: {reason}" if reason else "",
        "tab_idx": 0,
    }, today, today_year, new_years, "First")

def new_author_books(p):
    """Books for a new-author pick's strip: a 'books' list if present, otherwise the available cover(s)."""
    raw = p.get("books")
    if isinstance(raw, list) and raw:
        out = []
        for b in raw:
            if not isinstance(b, dict):
                continue
            bb = dict(b)
            bb.setdefault("owned", False)
            bb.setdefault("_fmt", {"k": False, "p": False})
            if not bb.get("_cover") and b.get("_cover"):
                bb["_cover"] = b["_cover"]
            out.append(bb)
        if out:
            return out
    return [{
        "title": p.get("book") or p.get("series") or "Book",
        "year": p.get("year"),
        "n": p.get("n"),
        "owned": False,
        "_fmt": {"k": False, "p": False},
        "_cover": p.get("_cover"),
        "amazonUrl": p.get("amazonUrl"),
        "coverGenerated": p.get("coverGenerated"),
    }]

def new_author_row(p, tab, today, today_year, new_years):
    books = new_author_books(p)
    nxt = books[0]
    srcs_seen = {}
    def src_label(u, seen=srcs_seen):
        n = host_of(u); seen[n] = seen.get(n, 0) + 1
        return n if seen[n] == 1 else f"{n} {seen[n]}"
    srcs = "".join(f' <a class="amz rlink" href="{esc(u)}">{esc(src_label(u))}</a>' for u in p.get("sources", []))
    rm = issue_link("remove", f'Remove recommendation: {p["series"]}', {
        "type": "recommendation", "section": "new", "id": p["_id"],
    })
    add = issue_link("add", f'Add author: {p["author"]}', {
        "type": "author", "name": p["author"], "slug": slugify(p["author"]),
        "recommendation id": p["_id"],
    })
    amz = f'<a class="amz rlink" href="{esc(p["amazonUrl"])}">Amazon</a>' if p.get("amazonUrl") else ""
    why = f'Because I like {p["because"]}' if p.get("because") else ""
    why_html = f'Sources:{srcs}' if srcs else ""
    n = len(books)
    return recs_row({
        "a": None, "s": None, "next": nxt, "books": books,
        "href": p.get("amazonUrl") or "", "title": p["series"],
        "author": p["author"], "tab": tab,
        "sort": (p.get("author") or "").casefold(), "series_sort": sort_key_title(p.get("series") or ""),
        "behind": n, "when": book_when(nxt), "upcoming": is_upcoming(nxt, today, today_year),
        "out_books": 0 if is_upcoming(nxt, today, today_year) else n,
        "soon_books": n if is_upcoming(nxt, today, today_year) else 0,
        "actions": amz + add + rm, "id": p["_id"], "why": why, "why_html": why_html,
    }, today, today_year, new_years, "First")

def collect_unstarted_rows(recs, authors, tabs, today, today_year):
    tab_by_genre = tab_index(tabs)
    items = []
    for a, s, reason, t, p in build_unstarted(recs, authors):
        idx, tab = series_tab(a, s, tabs, tab_by_genre)
        items.append((a, s, reason, t, p, tab, idx))
    rows = []
    for a, s, reason, t, p, tab, idx in items:
        row_html_src = (a, s, reason, t, p, tab)
        r = unstarted_row(row_html_src, today, today_year, int(recs.get("newBookYears", 2)))
        # stash tab_idx on a wrapper for chips; unstarted_row already baked the html.
        rows.append({"html": r, "tab": tab, "tab_idx": idx})
    return rows, items

def build_next_page(authors, tabs, recs, today, today_year, new_years):
    rows = collect_next_series(authors, tabs, today, today_year)
    nseries, n_out, n_soon = len(rows), sum(r["out_books"] for r in rows), sum(r["soon_books"] for r in rows)
    body, out_now, coming = next_section_body(rows, today, today_year, new_years, recs)
    summary = (f'{nseries} series · {n_out} book{"s" if n_out != 1 else ""} out now · {n_soon} coming soon. '
               f'One row per series names the next book I do not own. The strip shows every book: owned covers overlap, '
               f'then the first three I do not own sit side by side, then the rest overlap. Tap a row for its series page.')
    out = [
        recs_crumbs("Next in series"),
        f'<header class="hero"><h1>Next in series I have started</h1>'
        f'<p class="note" data-next-summary data-series="{nseries}" data-out="{n_out}" data-soon="{n_soon}">{summary}</p></header>',
        f'<div data-recs-page data-recs-kind="next">{recs_toolbar(recs_used_tabs(rows))}{body}</div>',
        '<p class="note">Recommendations are refreshed in the weekly update. Romance is never recommended.</p>',
    ]
    return page(f"Next in series · {SITE_TITLE}", "", "\n".join(out),
                "Next books in series I have started.", kind="recs",
                nav={"group": "recommendations", "sub": "next-in-series", "page": True}), rows, out_now, coming

def build_unstarted_page(recs, authors, tabs, today, today_year, new_years):
    packed = collect_unstarted_rows(recs, authors, tabs, today, today_year)
    wrappers, items = packed
    n = len(items)
    body = "".join(unstarted_row(it[:6], today, today_year, new_years) for it in items)
    inner = f'<ul class="nlist">{body}</ul>' if items else '<p class="note next-empty">No unstarted series just now.</p>'
    rows_for_tabs = [{"tab": it[5], "tab_idx": it[6]} for it in items]
    summary = (f'{n} series with no book owned yet, chosen to fit what is already on my shelf. '
               f'The strip starts at book 1: the first three covers sit side by side, then the rest overlap.')
    out = [
        recs_crumbs("Not started"),
        f'<header class="hero"><h1>Series I have not started, by authors I already read</h1>'
        f'<p class="note" data-next-summary data-series="{n}" data-out="{n}" data-soon="0">{summary}</p></header>',
        f'<div data-recs-page data-recs-kind="unstarted">{recs_toolbar(recs_used_tabs(rows_for_tabs))}'
        f'<section class="next-block" data-next-section="all">{inner}</section></div>',
        '<p class="note">Recommendations are refreshed in the weekly update. Romance is never recommended.</p>',
    ]
    return page(f"Not started · {SITE_TITLE}", "", "\n".join(out),
                "Unstarted series by authors already on the shelf.", kind="recs",
                nav={"group": "recommendations", "sub": "unstarted", "page": True}), items

def build_new_authors_page(recs, authors, tabs, today, today_year, new_years):
    tab_by_genre = tab_index(tabs)
    picks = []
    for p in recs.get("newAuthors", []):
        rid = rec_id_new(p)
        if rec_excluded(rid) or author_excluded(slugify(p.get("author") or "")):
            continue
        g = p.get("genre") or "Other"
        idx, tab = tab_by_genre.get(g, (len(tabs), {"slug": slugify(g), "title": g, "genres": []}))
        picks.append((dict(p, _id=rid), tab, idx))
    n = len(picks)
    body = "".join(new_author_row(p, tab, today, today_year, new_years) for p, tab, idx in picks)
    inner = f'<ul class="nlist">{body}</ul>' if picks else '<p class="note next-empty">No new-author picks just now.</p>'
    rows_for_tabs = [{"tab": t, "tab_idx": i} for _, t, i in picks]
    summary = (f'{n} pick{"s" if n != 1 else ""} from authors who are not in Shelf Indulgence yet, based on the kinds of books I own. '
               f'They are suggestions only; none of them has been added to the library. The strip uses the books on file, '
               f'or the cover we have. Rows open the Amazon page for the first book.')
    out = [
        recs_crumbs("New authors"),
        f'<header class="hero"><h1>New authors and series I might like</h1>'
        f'<p class="note" data-next-summary data-series="{n}" data-out="{n}" data-soon="0">{summary}</p></header>',
        f'<div data-recs-page data-recs-kind="new">{recs_toolbar(recs_used_tabs(rows_for_tabs))}'
        f'<section class="next-block" data-next-section="all">{inner}</section></div>',
        '<p class="note">Recommendations are refreshed in the weekly update. Romance is never recommended.</p>',
    ]
    return page(f"New authors · {SITE_TITLE}", "", "\n".join(out),
                "Recommended authors not yet on the shelf.", kind="recs",
                nav={"group": "recommendations", "sub": "new-authors", "page": True}), picks

def recs_preview_rows(html_rows, n=3):
    if not html_rows:
        return '<p class="note next-empty">None just now.</p>'
    return f'<ul class="nlist">{"".join(html_rows[:n])}</ul>'

def build_recs_overview(authors, tabs, recs, today, today_year, new_years, next_rows, unstarted_items, new_picks):
    """Landing page for Recommendations: short previews of each section, linking to its page."""
    def more(href, label, total, shown):
        if total <= shown:
            return f'<p class="preview-more"><a href="{href}">Open {label}</a></p>'
        rest = total - shown
        return f'<p class="preview-more"><a href="{href}">See all {total} · {rest} more</a></p>'
    next_html = [next_series_row(r, today, today_year, new_years) for r in
                 sorted((r for r in next_rows if not r["upcoming"]),
                        key=lambda r: (r["a"]["authorSort"].casefold(), sort_key_title(r["s"]["series"])))]
    un_html = [unstarted_row(it[:6], today, today_year, new_years) for it in unstarted_items]
    new_html = [new_author_row(p, tab, today, today_year, new_years) for p, tab, idx in new_picks]
    n_next, n_un, n_new, shown = len(next_rows), len(unstarted_items), len(new_picks), 3
    out = [
        brand("Books worth reading next, picked from what I already own."),
        f'<section class="recs-preview" id="next-in-series">'
        f'<h2><a href="next-in-series.html">Next in series I have started</a></h2>'
        f'<p class="note">{n_next} series where I own at least one book and have some still to go.</p>'
        f'{recs_preview_rows(next_html, shown)}{more("next-in-series.html", "Next in series", n_next, shown)}</section>',
        f'<section class="recs-preview" id="unstarted">'
        f'<h2><a href="not-started.html">Series I have not started, by authors I already read</a></h2>'
        f'<p class="note">{n_un} series with no book owned yet.</p>'
        f'{recs_preview_rows(un_html, shown)}{more("not-started.html", "Not started", n_un, shown)}</section>',
        f'<section class="recs-preview" id="new-authors">'
        f'<h2><a href="new-authors.html">New authors and series I might like</a></h2>'
        f'<p class="note">{n_new} picks from authors who are not on the shelf yet.</p>'
        f'{recs_preview_rows(new_html, shown)}{more("new-authors.html", "New authors", n_new, shown)}</section>',
        '<p class="note">Recommendations are refreshed in the weekly update. Romance is never recommended.</p>',
    ]
    return page(SITE_TITLE, "", "\n".join(out), "Recommended books and series.",
                kind="recs", nav={"group": "recommendations", "page": True})


def library_stats(authors):
    """Headline counts for the front page, including the ebook/paperback split."""
    n_authors = len(authors)
    n_series = sum(len(a["seriesData"]) for a in authors)
    n_books = sum(len(s["books"]) for a in authors for s in a["seriesData"])
    n_st, so = 0, 0
    for a in authors:
        sn, sx = standalone_counts(a)
        n_st += sn; so += sx
    n_books_all = n_books + n_st
    e_only = p_only = both = 0
    own_books = 0
    for a in authors:
        for s in a["seriesData"]:
            for b in s["books"]:
                k, ppr = book_fmt(b)
                if not (k or ppr):
                    continue
                own_books += 1
                if k and ppr: both += 1
                elif k: e_only += 1
                else: p_only += 1
    # standalones are treated as ebook when marked owned (no per-format flag)
    own_books += so
    e_only += so
    n_auth_own = sum(1 for a in authors if sum(counts(s)[1] for s in a["seriesData"]) + standalone_counts(a)[1] > 0)
    n_ser_own = sum(1 for a in authors for s in a["seriesData"] if counts(s)[1] > 0)
    return {
        "authors": n_authors, "series": n_series, "books": n_books_all,
        "authors_own": n_auth_own, "series_own": n_ser_own, "owned": own_books,
        "ebook": e_only + both, "paperback": p_only + both, "both": both,
        "ebook_only": e_only, "paper_only": p_only,
    }

def fmt_split(st):
    bits = []
    if st["ebook"]:
        bits.append(f'{st["ebook"]} ebook')
    if st["paperback"]:
        bits.append(f'{st["paperback"]} paperback')
    if st["both"]:
        bits.append(f'{st["both"]} both')
    return ", ".join(bits) if bits else "none yet"

def genre_collage(grp, n=5):
    """A short fanned row of covers that stand for a main genre."""
    picked, seen = [], set()
    def take(require_owned):
        for a in grp.get("authors") or []:
            for s in a.get("seriesData") or []:
                key = (a["slug"], s["slug"])
                if key in seen:
                    continue
                books = [b for b in s["books"] if b.get("_cover") and (b.get("owned") if require_owned else True)]
                if not books:
                    continue
                seen.add(key)
                picked.append(books[0])
                if len(picked) >= n:
                    return
    take(True)
    if len(picked) < n:
        take(False)
    if not picked:
        return '<span class="gcollage ph" aria-hidden="true"></span>'
    lis = []
    for i, b in enumerate(picked):
        cov = b["_cover"]
        tip = book_tip(b)
        k, ppr = book_fmt(b)
        lis.append(
            f'<span class="gcover" style="--i:{i}">'
            f'<img src="{cov[0]}" alt="" width="{cov[1]//2}" height="{cov[2]//2}" loading="lazy" decoding="async">'
            f'{fmt_overlay(k, ppr, "sm")}</span>'
        )
    return f'<span class="gcollage" style="--n:{len(picked)}" aria-hidden="true">{"".join(lis)}</span>'

def genre_card(grp, st_all=None):
    n_auth = len(grp["authors"])
    n_ser = sum(len(a["seriesData"]) for a in grp["authors"])
    n_books = sum(len(s["books"]) for a in grp["authors"] for s in a["seriesData"])
    n_own = sum(counts(s)[1] for a in grp["authors"] for s in a["seriesData"])
    n_auth_own = sum(1 for a in grp["authors"] if sum(counts(s)[1] for s in a["seriesData"]) + standalone_counts(a)[1] > 0)
    n_ser_own = sum(1 for a in grp["authors"] for s in a["seriesData"] if counts(s)[1] > 0)
    all_txt = f"{n_auth} authors · {n_ser} series · {n_books} books"
    own_txt = f"{n_auth_own} authors · {n_ser_own} series · {n_own} books I own"
    return (
        f'<a class="gcard" href="{esc(grp["href"])}">'
        f'{genre_collage(grp)}'
        f'<span class="gcard-body"><span class="gcard-title">{esc(grp["title"])}</span>'
        f'<span class="gcard-intro">{esc(grp.get("intro") or "")}</span>'
        f'<span class="gcard-meta">{dual(esc(all_txt), esc(own_txt))}</span></span></a>'
    )

def recent_books(authors, today_year, years=2, limit=8):
    """Recently published books (the data has publication dates, not date-added)."""
    cutoff = (today_year - years + 1) * 10000
    items = []
    for a in authors:
        for s in a.get("seriesData") or []:
            for b in s.get("books") or []:
                when = book_when(b)
                if when >= cutoff:
                    items.append((when, a, s, b))
    items.sort(key=lambda x: (-x[0], x[1]["authorSort"].casefold()))
    return items[:limit]

def coming_soon_books(rows, limit=8):
    """Upcoming unowned books from started series, in date order."""
    books = []
    for r in sorted((x for x in rows if x.get("upcoming")), key=lambda x: x.get("when") or 99999999):
        for b in r["s"]["books"]:
            if b.get("owned"):
                continue
            if is_upcoming(b, r.get("_today"), r.get("_today_year")) if False else True:
                pass
        # just the next upcoming book in that series (already flagged)
        books.append((r["a"], r["s"], r["next"]))
        if len(books) >= limit:
            break
    return books

def build_home(authors, tabs, recs):
    """Front page: a warm, bookish welcome, not a second Recommendations page."""
    today = datetime.date.today()
    today_year = today.year
    new_years = int(recs.get("newBookYears", 2))
    st = library_stats(authors)
    split = fmt_split(st)
    all_stats = f'{st["authors"]} authors · {st["series"]} series · {st["books"]} books · I own {st["owned"]}' + (f" ({split})" if split else "")
    own_stats = f'{st["authors_own"]} authors · {st["series_own"]} series · {st["owned"]} books I own' + (f" ({split})" if split else "")
    next_rows = collect_next_series(authors, tabs, today, today_year)
    out_now = sorted((r for r in next_rows if not r["upcoming"]),
                     key=lambda r: (r["a"]["authorSort"].casefold(), sort_key_title(r["s"]["series"])))
    teaser_n = 3
    teaser = "".join(next_series_row(r, today, today_year, new_years) for r in out_now[:teaser_n])
    soon_books = []
    for r in sorted((x for x in next_rows if x["upcoming"]), key=lambda x: x["when"] or 99999999):
        soon_books.append((r["a"], r["s"], r["next"]))
        if len(soon_books) >= 8:
            break
    soon_html = ""
    if soon_books:
        # a compact strip of upcoming covers (all unowned, so first three sit side by side)
        fake_books = []
        # render each as a cover in one strip: they are not one series, so a simple row
        lis = []
        for i, (a, s, b) in enumerate(soon_books):
            lis.append(next_cover_link(a, s, b, today, today_year, "open" if i < 3 else "rest", i if i < 3 else i - 3, len(soon_books) - i, f'series/{a["slug"]}/{s["slug"]}.html'))
        n, n_open, n_rest = len(soon_books), min(3, len(soon_books)), max(0, len(soon_books) - 3)
        soon_html = (
            f'<section class="home-soon" id="coming-soon">'
            f'<h2>Coming soon</h2>'
            f'<p class="note">{n} announced book{"s" if n != 1 else ""} I do not own yet, soonest first. '
            f'<a href="next-in-series.html#next-soon">See all coming soon</a></p>'
            f'<ol class="cstrip home-soon-strip" style="--n:{n};--owned:0;--open:{n_open};--rest:{n_rest};--ggap:0px" '
            f'data-owned-n="0" data-open-n="{n_open}" data-rest-n="{n_rest}" '
            f'aria-label="{n} upcoming books">{"".join(lis)}</ol></section>'
        )
    recent = recent_books(authors, today_year, years=new_years, limit=8)
    recent_html = ""
    if recent:
        cards = []
        for when, a, s, b in recent:
            cov = b.get("_cover")
            href = f'series/{a["slug"]}/{s["slug"]}.html'
            img = (f'<img src="{cov[0]}" alt="" width="{cov[1]//2}" height="{cov[2]//2}" loading="lazy" decoding="async">'
                   if cov else '<span class="rcover ph" aria-hidden="true"></span>')
            k, ppr = book_fmt(b)
            own = 1 if b.get("owned") else 0
            cards.append(
                f'<a class="recent-card" href="{href}" data-owned="{own}">'
                f'<span class="cw">{img}{fmt_overlay(k, ppr, "sm")}</span>'
                f'<span class="recent-title">{esc(b.get("title") or "")}</span>'
                f'<span class="recent-sub">{esc(a["name"])} · {esc(s["series"])} · {esc(book_date_label(b))}</span></a>'
            )
        recent_html = (
            f'<section class="home-recent" id="recently-published">'
            f'<h2>Recently published</h2>'
            f'<p class="note">New books from the last {new_years} years, by publication date. '
            f'The catalogue does not record when a book was added to this site.</p>'
            f'<div class="recent-grid">{"".join(cards)}</div></section>'
        )
    cards = "".join(genre_card(g) for g in NAV)
    teaser_more = ""
    if len(out_now) > teaser_n:
        teaser_more = f'<p class="preview-more"><a href="next-in-series.html">See all {len(next_rows)} series I have started</a></p>'
    elif next_rows:
        teaser_more = '<p class="preview-more"><a href="next-in-series.html">Open Next in series</a></p>'
    out = [
        f'<header class="hero home-hero">'
        f'<p class="home-kicker">A private library</p>'
        f'<h1>{SITE_TITLE}</h1>'
        f'<p class="lede">Science fiction and fantasy, kept for the pleasure of the next book.</p>'
        f'<p class="home-stats" data-home-stats>{dual(esc(all_stats), esc(own_stats))}</p>'
        f'</header>',
        f'<section class="home-continue" id="continue-reading">'
        f'<h2>Continue reading</h2>'
        f'<p class="note">The next book in a few series I have already started. '
        f'<a href="next-in-series.html">All series in progress</a></p>'
        f'<ul class="nlist">{teaser}</ul>{teaser_more}</section>',
        soon_html,
        f'<section class="home-genres" id="browse-genres">'
        f'<h2>Browse the shelves</h2>'
        f'<p class="note">Main shelves on this library, with a handful of covers from each.</p>'
        f'<div class="ggrid">{cards}</div></section>',
        recent_html,
    ]
    return page(SITE_TITLE, "", "\n".join(x for x in out if x),
                "Science fiction and fantasy, kept for the pleasure of the next book.",
                kind="home", nav=None)

def build_recommendations(authors, tabs, recs):
    """Build the four Recommendations pages. Returns (overview, next, unstarted, new_authors) HTML."""
    today = datetime.date.today()
    today_year = today.year
    new_years = int(recs.get("newBookYears", 2))
    next_html, next_rows, out_now, coming = build_next_page(authors, tabs, recs, today, today_year, new_years)
    un_html, un_items = build_unstarted_page(recs, authors, tabs, today, today_year, new_years)
    new_html, new_picks = build_new_authors_page(recs, authors, tabs, today, today_year, new_years)
    overview = build_recs_overview(authors, tabs, recs, today, today_year, new_years, next_rows, un_items, new_picks)
    return overview, next_html, un_html, new_html


def build_author(a):
    ss = a["seriesData"]
    tb = sum(counts(s)[0] for s in ss); to = sum(counts(s)[1] for s in ss)
    rm = issue_link("remove", f'Remove author: {a["name"]}', {"type": "author", "author": a["slug"]})
    a_amz = amz_link(a.get("amazonAuthorUrl"), "Amazon author page", cls="amz")
    out = [crumbs([(SITE_TITLE, "../index.html"), (a["name"], None)]),
           f'<header class="hero"><div class="hero-top"><h1>{esc(a["name"])}</h1>{a_amz}{rm}</div>'
           f'<p class="lede">{esc(a.get("description",""))}</p>'
           f'<p class="stats" data-author-stats>{author_meta_dual(a, ss, page=True)}</p></header>']
    if ss: out.append(toolbar_html())
    groups = {}
    for s in ss: groups.setdefault(s.get("genre") or a.get("primaryGenre") or "Other", []).append(s)
    for g in sorted(groups):
        out.append(f'<section><h2>{esc(g)}</h2><div class="rows">')
        for s in sorted(groups[g], key=lambda s: (s["firstYear"], sort_key_title(s["series"]))):
            t, o = counts(s)
            srm = issue_link("remove", f'Remove series: {s["series"]} ({a["name"]})', {
                "type": "series", "author": a["slug"], "series": s["slug"],
            })
            s_amz = amz_link(s.get("amazonSeriesUrl"), "Amazon series page")
            out.append(f'<div class="srow" data-o="{o}" data-t="{t}" data-done="{is_done(o, t)}">{stack_html(a, s, "../")}'
                       f'<span class="sbody"><a class="stitle stretch" href="../series/{a["slug"]}/{s["slug"]}.html">{esc(s["series"])}</a>'
                       f'{s_amz}'
                       f'<span class="sdesc">{esc(s.get("description",""))}</span></span>'
                       f'<span class="sside"><span>{dual(f"{t} books · {o} owned", f"{o} books")}</span><span class="years">{esc(years_of(s))}</span>{bar(o, t)}{srm}</span></div>')
        out.append("</div></section>")
    st = a.get("standalones") or []
    if st:
        used_st = set()
        items = []
        for x in st:
            if isinstance(x, dict):
                label = x.get("title") or ""
                if x.get("year"):
                    label = f'{label} ({x.get("year")})' if label else str(x.get("year"))
            else:
                label = str(x)
            title, _owned = standalone_title(x)
            sid = "standalone-" + slugify(title or label or "book")
            n = 2; base = sid
            while sid in used_st:
                sid = f"{base}-{n}"; n += 1
            used_st.add(sid)
            items.append(f'<li id="{esc(sid)}" data-owned="{1 if _owned else 0}">{esc(label)}</li>')
        out.append('<section id="standalones"><h2>Standalone novels</h2><ul class="plain">' + "".join(items) + "</ul></section>")
    about = a.get("about") or []
    if isinstance(about, str): about = [about]
    if about:
        out.append('<section><h2>About these series</h2>' + "".join(f"<p>{linkify(p)}</p>" for p in about) + "</section>")
    return page(f'{a["name"]} · {SITE_TITLE}', "../", "\n".join(out), a.get("description", ""), kind="author", nav=sel_author(a))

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
    yrs = esc(years_of(s))
    rm = issue_link("remove", f'Remove series: {s["series"]} ({a["name"]})', {
        "type": "series", "author": a["slug"], "series": s["slug"],
    })
    s_amz = amz_link(s.get("amazonSeriesUrl"), "Amazon series page", cls="amz")
    a_amz = amz_link(a.get("amazonAuthorUrl"), "Amazon author page", cls="amz")
    out = [crumbs([(SITE_TITLE, rel + "index.html"), (a["name"], f'{rel}authors/{a["slug"]}.html'), (s["series"], None)]),
           f'<header class="hero"><div class="hero-top"><h1>{esc(title)}</h1>{s_amz}{a_amz}{rm}</div>'
           f'<p class="lede">{esc(s.get("summary") or s.get("description",""))}</p>'
           f'<p class="stats" data-stats data-years="{esc(years_of(s))}">'
           f'{dual(f"{t} books · {yrs} · I own {o}", f"{o} books I own · {yrs}")}</p></header>']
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
    used_ids = set()
    for gi, (g, bs) in enumerate(groups):
        h = g if (g and (len(groups) > 1 or g != s["series"])) else heading_default
        out.append(f'<section><h2>{esc(h)}</h2><ol class="books">')
        for b in bs:
            bid = book_dom_id(b, used_ids)
            cov = b.get("_cover")
            gen = b.get("coverGenerated")
            alt = ("Typographic stand-in cover" if gen else "Cover") + " of " + esc(b["title"])
            gtip = ' title="No cover scan found; typographic stand-in"' if gen else ""
            img = (f'<img src="{rel}{cov[0]}" alt="{alt}"{gtip} width="{cov[1]}" height="{cov[2]}" loading="lazy" decoding="async">'
                   if cov else f'<span class="noimg">{esc(b["title"])}</span>')
            bk, bp = book_fmt(b)
            bdg = badge_fmt(bk, bp)
            num = f'<span class="num">{esc(b["n"])}</span>' if b.get("n") else ""
            artist = f'<p class="muted small">Cover: {esc(b["coverArtist"])}</p>' if b.get("coverArtist") else ""
            onote = f'<p class="muted small">{esc(b["ownedNote"])}</p>' if b.get("ownedNote") else ""
            amz = f' <a class="amz" href="{esc(b["amazonUrl"])}">Amazon</a>' if b.get("amazonUrl") else ""
            sub = f'<span class="subtag">{esc(b["subseries"])}</span>' if b.get("subseries") else ""
            brm = issue_link("remove", f'Remove book: {b["title"]} ({s["series"]})', {
                "type": "book", "author": a["slug"], "series": s["slug"], "book": book_field(b),
            })
            own = ownership_links(a, s, b)
            stip = ' title="Blurb written for this library from published sources"' if b.get("summaryWritten") else ""
            gcls = " gen" if gen else ""
            out.append(f'<li class="book" id="{esc(bid)}" data-book="{esc(rec_id_next(a, s, b))}" data-owned="{1 if b.get("owned") else 0}" data-k="{1 if bk else 0}" data-p="{1 if bp else 0}"><div class="cover{gcls}">{img}{fmt_overlay(bk, bp)}</div><div class="binfo">'
                       f'<h3>{num}{esc(b["title"])}</h3><p class="bmeta">{book_meta(b)}</p><p class="tags">{bdg}{sub}{amz}{own}{brm}</p>{onote}'
                       f'<p class="summary"{stip}>{esc(b.get("summary",""))}</p>{artist}</div></li>')
        out.append("</ol></section>")
    if s.get("extras"):
        out.append('<section><h2>Shorter works</h2><ul class="extras">' + "".join(
            f'<li data-owned="{1 if x.get("owned") else 0}"><span class="year">{esc(x.get("year",""))}</span><span><strong>{esc(x.get("title",""))}</strong> '
            f'{badge(x.get("owned"))}'
            f'<br><span class="muted">{esc(x.get("detail",""))}</span></span></li>' for x in s["extras"]) + "</ul></section>")
    rows = "".join(f'<tr data-book="{esc(rec_id_next(a, s, b))}" data-owned="{1 if b.get("owned") else 0}" data-k="{1 if book_fmt(b)[0] else 0}" data-p="{1 if book_fmt(b)[1] else 0}"><td>{esc(b.get("n",""))}</td><td>{esc(b["title"])}</td><td>{esc(as_int(b.get("year")) or "")}</td>'
                   f'<td>{badge_fmt(*book_fmt(b))}</td></tr>'
                   for b in s["books"])
    note = s.get("ownershipNote") or (
        f"{o} of {t} owned in at least one format ({series_fmt_counts(s)[0]} ebook, {series_fmt_counts(s)[1]} in paperback), as of {UPDATED}. "
        f"Ebook marks come from my Kindle library (amazon.com); other ebooks, paperbacks and manual toggles come from purchases and toggles on this site."
    )
    out.append(f'<section><h2>Which ones I own</h2><div class="tablewrap"><table><thead><tr><th>#</th><th>Title</th><th>Year</th><th>Owned</th></tr></thead><tbody>{rows}</tbody></table></div><p class="muted">{esc(note)}</p></section>')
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
    return page(f'{s["series"]} · {a["name"]} · {SITE_TITLE}', rel, "\n".join(out), s.get("description", ""), kind="series", nav=sel_series(a, s))

# ---------- archive ----------
def _read_meta(d: Path):
    f = d / "_archive.json"
    if f.exists():
        try: return json.load(open(f))
        except Exception as e: warnings.append(f"{f}: bad JSON {e}")
    return {}

def load_archive():
    """Items under data/archive/ (or /workspace/library/archive/) for the Archive tab."""
    root = LIB / "archive"
    items = {"authors": [], "series": [], "books": [], "recommendations": []}
    if not root.exists(): return items
    for d in sorted((root / "authors").glob("*") if (root / "authors").exists() else []):
        if not d.is_dir(): continue
        meta = _read_meta(d)
        if not meta: continue
        meta.setdefault("type", "author")
        meta.setdefault("slug", d.name)
        meta["_dir"] = d
        nseries = len(list((d / "series").glob("*.json")))
        meta.setdefault("detail", f"{nseries} series" if nseries else "")
        items["authors"].append(meta)
    series_root = root / "series"
    if series_root.exists():
        for adir in sorted(series_root.glob("*")):
            if not adir.is_dir(): continue
            for d in sorted(adir.glob("*")):
                if not d.is_dir(): continue
                meta = _read_meta(d)
                if not meta: continue
                meta.setdefault("type", "series")
                meta.setdefault("authorSlug", adir.name)
                meta.setdefault("seriesSlug", d.name)
                meta["_dir"] = d
                items["series"].append(meta)
    for kind, sub in (("books", "books"), ("recommendations", "recommendations")):
        base = root / sub
        if not base.exists(): continue
        for f in sorted(base.rglob("_archive.json")):
            try: meta = json.load(open(f))
            except Exception as e:
                warnings.append(f"{f}: bad JSON {e}"); continue
            meta.setdefault("type", kind[:-1] if kind.endswith("s") else kind)
            meta["_dir"] = f.parent
            items[kind].append(meta)
    return items

def prepare_archive_images(archive):
    for kind in ("authors", "series", "books", "recommendations"):
        for item in archive[kind]:
            thumb = item.get("thumb")
            src = ok(thumb)
            if not src: continue
            rel = Path("img") / "archive" / kind / f"{slugify(item.get('slug') or item.get('seriesSlug') or item.get('id') or item.get('name') or 'item')[:50]}.webp"
            sz = img_cover(src, OUT / rel)
            if sz: item["_thumb"] = (rel.as_posix(), sz[0] // 2, sz[1] // 2)

def archive_fields(item):
    typ = item.get("type") or "item"
    fields = {"type": typ}
    if typ == "author":
        fields["author"] = item.get("slug") or slugify(item.get("name") or "")
    elif typ == "series":
        fields["author"] = item.get("authorSlug") or ""
        fields["series"] = item.get("seriesSlug") or ""
    elif typ == "book":
        fields["author"] = item.get("authorSlug") or item.get("author") or ""
        fields["series"] = item.get("seriesSlug") or item.get("series") or ""
        fields["book"] = item.get("book") or item.get("title") or ""
    elif typ == "recommendation":
        if item.get("section"): fields["section"] = item["section"]
        if item.get("id"): fields["id"] = item["id"]
        if item.get("author"): fields["author"] = item["author"]
        if item.get("series"): fields["series"] = item["series"]
    return typ, fields

def archive_name(item, typ):
    name = item.get("name") or item.get("title") or item.get("series") or item.get("id") or typ
    if typ == "series" and item.get("author"):
        return f"{name} ({item['author']})"
    if typ == "book" and item.get("series"):
        # name may already be the title
        return f"{name} ({item.get('series')})"
    return name

def archive_fmt(item):
    """(kindle, paperback, tip) for an archived item. Optional fields in _archive.json:
    'formats' (list of kindle/paperback), or 'owned' (true means Kindle), or 'books' with those fields."""
    fm = item.get("formats")
    if isinstance(fm, str): fm = [fm]
    if fm is not None:
        return "kindle" in fm, "paperback" in fm, None
    books = item.get("books")
    if isinstance(books, list) and books:
        ks = ps = 0
        for b in books:
            if not isinstance(b, dict): continue
            f = b.get("formats")
            if isinstance(f, str): f = [f]
            if f is not None:
                ks += "kindle" in f; ps += "paperback" in f
            elif b.get("owned"): ks += 1
        bits = ([f"ebook {ks}"] if ks else []) + ([f"paperback {ps}"] if ps else [])
        return ks > 0, ps > 0, (f'Owned: {", ".join(bits)} of {len(books)} books' if bits else None)
    return bool(item.get("owned")), False, None

def archive_row(item):
    typ, fields = archive_fields(item)
    name = item.get("name") or item.get("title") or typ
    display = archive_name(item, typ)
    th = item.get("_thumb")
    img = (f'<img class="rcover big" src="{th[0]}" alt="" width="{th[1]}" height="{th[2]}" loading="lazy" decoding="async">'
           if th else '<span class="rcover big ph"></span>')
    ak, ap, atip = archive_fmt(item)
    img = f'<span class="cw">{img}{fmt_overlay(ak, ap, "", atip)}</span>'
    when = fmt_date(item.get("removedDate") or "")
    typelabel = typ.replace("-", " ").capitalize()
    sub = typelabel + (f" · removed {when}" if when else "")
    if typ == "series" and item.get("author"):
        sub = f"{typelabel} · {item['author']}" + (f" · removed {when}" if when else "")
    reason = item.get("reason") or ""
    detail = item.get("detail") or ""
    restore = issue_link("restore", f"Restore {typ}: {display}", fields)
    delete = issue_link("delete", f"Delete permanently {typ}: {display}", fields)
    return (f'<div class="srow arch-item">{img}<span class="sbody">'
            f'<span class="stitle">{esc(name)}</span>'
            f'<span class="rsub">{esc(sub)}' + (f' · {esc(detail)}' if detail else "") + '</span>'
            + (f'<span class="sdesc">{esc(reason)}</span>' if reason else "")
            + f'<span class="arch-actions">{restore}{delete}'
            f'<span class="warn muted small">Permanent deletion cannot be undone; the weekly check will not put it back.</span></span>'
            f'</span></div>')

def build_archive(archive):
    n = sum(len(archive[k]) for k in ("authors", "series", "books", "recommendations"))
    out = [brand("Items removed from the library. Restore puts one back; delete permanently keeps it off the shelf for good."),
           f'<h2 class="tabtitle">Archive <span class="muted small">{n} item{"s" if n != 1 else ""}</span></h2>',
           '<p class="lede">These authors, series, books and recommendations were taken off the live shelves. '
           'Restore moves an item back into the library. Delete permanently removes it from this archive and '
           'adds it to a permanent exclusion list, so the weekly check will never re-add it.</p>']
    sections = [
        ("authors", "Authors"),
        ("series", "Series"),
        ("books", "Books"),
        ("recommendations", "Recommendations"),
    ]
    for key, title in sections:
        items = archive[key]
        out.append(f'<section id="archive-{key}"><h2>{esc(title)}</h2>')
        if not items:
            out.append('<p class="note">None.</p></section>')
            continue
        out.append('<div class="rows">')
        for item in items:
            out.append(archive_row(item))
        out.append("</div></section>")
    return page(f"Archive · {SITE_TITLE}", "", "\n".join(out), "Archived authors, series, books and recommendations.", kind="archive", nav={"group": "archive", "page": True})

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

def finalize_build(prev):
    """Give the site a build id that only changes when the generated site changes.

    Every page was written with BUILD_TOKEN in its <meta name="build"> tag and ?v= query strings.
    The id is a hash of all generated html/css/js/json (token still in place); the token is then
    replaced everywhere and docs/version.json is written. version.json keeps its old timestamp when
    the build id is unchanged, so a no-op rebuild leaves no diff."""
    files = sorted(p for p in OUT.rglob("*")
                   if p.is_file() and p.suffix in (".html", ".css", ".js", ".json")
                   and p.name != "version.json" and "img" not in p.relative_to(OUT).parts[:1])
    h = hashlib.sha256()
    for p in files:
        h.update(p.relative_to(OUT).as_posix().encode()); h.update(b"\0"); h.update(p.read_bytes()); h.update(b"\0")
    build_id = h.hexdigest()[:12]
    for p in files:
        if p.suffix == ".html":
            txt = p.read_text()
            if BUILD_TOKEN in txt: p.write_text(txt.replace(BUILD_TOKEN, build_id))
    when = prev.get("time") if prev.get("build") == build_id and prev.get("time") else \
        datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    (OUT / "version.json").write_text(json.dumps({"build": build_id, "time": when}) + "\n")
    return build_id

def main():
    global UPDATED, LIB, OUT
    args = sys.argv[1:]
    if "--data" in args: LIB = Path(args[args.index("--data") + 1]).resolve()
    if "--out" in args: OUT = Path(args[args.index("--out") + 1]).resolve()
    UPDATED = datetime.date.today().strftime("%-d %B %Y")
    if "--date" in args: UPDATED = args[args.index("--date") + 1]
    prev_version = {}
    try: prev_version = json.load(open(OUT / "version.json"))
    except Exception: pass
    if "--clean" in args and OUT.exists():
        for p in OUT.iterdir():
            if p.name != "img": shutil.rmtree(p) if p.is_dir() else p.unlink()
    OUT.mkdir(exist_ok=True)
    authors = load()
    prepare_images(authors)
    shutil.copy(HERE / "style.css", OUT / "style.css")
    assets = OUT / "assets"; assets.mkdir(exist_ok=True)
    shutil.copy(HERE / "actions.js", assets / "actions.js")
    shutil.copy(HERE / "search.js", assets / "search.js")
    shutil.copy(HERE / "view.js", assets / "view.js")
    for name in ("favicon.svg", "favicon.ico", "apple-touch-icon.png", "icon-192.png", "icon-512.png", "site.webmanifest"):
        shutil.copy(HERE / "icons" / name, OUT / name)
    index = build_search_index(authors)
    (OUT / "search-index.json").write_text(json.dumps(index, ensure_ascii=False, separators=(",", ":")))
    (OUT / ".nojekyll").write_text("")
    (OUT / "robots.txt").write_text("User-agent: *\nDisallow: /\n")
    tabs = load_tabs(authors)
    load_nav(authors)
    recs = load_recs()
    validate_unstarted(recs, authors)
    if errors:
        print(f"{len(errors)} error(s):")
        for e in errors:
            print("  - " + e)
        raise SystemExit(1)
    prepare_recs_images(recs)
    archive = load_archive()
    prepare_archive_images(archive)
    rec_pages = build_recommendations(authors, tabs, recs)
    written = {"index.html", "archive.html", "settings.html", "recommendations.html",
               "next-in-series.html", "not-started.html", "new-authors.html"}
    (OUT / "index.html").write_text(build_home(authors, tabs, recs))
    (OUT / "recommendations.html").write_text(rec_pages[0])
    (OUT / "next-in-series.html").write_text(rec_pages[1])
    (OUT / "not-started.html").write_text(rec_pages[2])
    (OUT / "new-authors.html").write_text(rec_pages[3])
    (OUT / "archive.html").write_text(build_archive(archive))
    (OUT / "settings.html").write_text(build_settings())
    for g in NAV:
        written.add(g["href"]); (OUT / g["href"]).write_text(build_genre_page(g))
        for s in g["subs"]:
            written.add(s["href"]); (OUT / s["href"]).write_text(build_genre_page(g, s))
    for a in authors:
        p = OUT / "authors" / f'{a["slug"]}.html'; p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(build_author(a)); written.add(p.relative_to(OUT).as_posix())
        for s in a["seriesData"]:
            p = OUT / "series" / a["slug"] / f'{s["slug"]}.html'; p.parent.mkdir(parents=True, exist_ok=True)
            p.write_text(build_series(a, s)); written.add(p.relative_to(OUT).as_posix())
    # remove stale html pages from authors/series that no longer exist
    for f in list(OUT.glob("authors/*.html")) + list(OUT.glob("series/*/*.html")) + list(OUT.glob("genre-*.html")):
        if f.relative_to(OUT).as_posix() not in written: f.unlink()
    build_id = finalize_build(prev_version)
    ns = sum(len(a["seriesData"]) for a in authors); nb = sum(len(s["books"]) for a in authors for s in a["seriesData"])
    na = sum(len(archive[k]) for k in ("authors", "series", "books", "recommendations"))
    print(f"{len(authors)} authors, {ns} series, {nb} books -> {len(written)} pages ({len(NAV)} genre groups + {sum(len(g['subs']) for g in NAV)} sub-genre pages + front page + Recommendations overview and 3 section pages + Archive + Settings, {na} archived) in {OUT}; build {build_id}; search index {len(index['authors'])} authors, {len(index['series'])} series, {len(index['books'])} books+standalones")
    if warnings:
        print(f"{len(warnings)} warning(s):"); [print("  - " + w) for w in warnings]

if __name__ == "__main__":
    main()
