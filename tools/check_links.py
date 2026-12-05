#!/usr/bin/env python3
"""Check every internal href/src in /workspace/library/site resolves to a file, and that pages use
no frames, unexpected scripts, unexpected target= attributes or absolute links back to cursor.com canvases.

External http(s) links are allowed. GitHub new-issue URLs (Remove / Restore / Delete permanently)
must be well-formed: the ShelfIndulgence issues/new form, assigned to MortenHoustonLudvigsen,
with a labels=remove|restore|delete|add|ownership parameter and a title and body.
"""
import json, re, sys
from pathlib import Path
from html.parser import HTMLParser
from urllib.parse import urlparse, unquote, parse_qs

SITE = Path(sys.argv[1] if len(sys.argv) > 1 else "/workspace/library/site")
ISSUE_PREFIX = "https://github.com/MortenHoustonLudvigsen/ShelfIndulgence/issues/new"
ALLOWED_LABELS = {"remove", "restore", "delete", "add", "ownership"}
ASSIGNEE = "MortenHoustonLudvigsen"
ALLOWED_SCRIPTS = {"assets/actions.js", "assets/search.js", "assets/view.js"}
NO_DEFER_OK = {"assets/view.js"}  # applies the saved owned/all view before first paint (no flash)

class P(HTMLParser):
    def __init__(self):
        super().__init__(); self.refs = []; self.bad = []; self.ids = set(); self.scripts = []; self.build = []; self.own_links = []
        self._stack = []; self._a_depth = 0
    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        if tag in ("iframe", "frame", "frameset"): self.bad.append(f"<{tag}>")
        if tag == "script": self.scripts.append((a, tag))
        if tag == "meta" and a.get("name") == "build": self.build.append(a.get("content") or "")
        if tag == "a" and "data-own" in a: self.own_links.append(a)
        if any(k.startswith("on") for k in a): self.bad.append(f"inline handler on <{tag}>")
        if "id" in a: self.ids.add(a["id"])
        if tag == "a":
            if self._a_depth: self.bad.append("nested <a>")
            self._a_depth += 1
        self._stack.append(tag)
        for k in ("href", "src"):
            if a.get(k): self.refs.append((tag, a[k], a.get("target") or "", a.get("rel") or ""))
    def handle_endtag(self, tag):
        # pop through to the matching tag if the HTML is tidy enough
        if tag == "a" and self._a_depth:
            self._a_depth -= 1
        if self._stack and self._stack[-1] == tag:
            self._stack.pop()

SITE_HOST = "mortenhoustonludvigsen.github.io"
def check_issue_url(rel, ref, errors):
    u = urlparse(ref)
    if u.scheme + "://" + u.netloc + u.path != ISSUE_PREFIX:
        errors.append(f"{rel}: unexpected GitHub issue URL {ref.split('?')[0]}")
        return
    qs = parse_qs(u.query, keep_blank_values=True)
    assignees = qs.get("assignees") or []
    if assignees != [ASSIGNEE]:
        errors.append(f"{rel}: issue link must have assignees={ASSIGNEE}")
    labels = qs.get("labels") or []
    if not labels or labels[0] not in ALLOWED_LABELS:
        errors.append(f"{rel}: issue link must have labels=remove|restore|delete|add|ownership")
    if not (qs.get("title") and qs.get("title")[0].strip()):
        errors.append(f"{rel}: issue link is missing a title")
    if not (qs.get("body") and qs.get("body")[0].strip()):
        errors.append(f"{rel}: issue link is missing a body")

errors, pages, checked, external = [], 0, 0, set()
parsed = {}
for f in sorted(SITE.rglob("*.html")):
    p = P(); p.feed(f.read_text()); parsed[f] = p; pages += 1
for f, p in parsed.items():
    rel = f.relative_to(SITE)
    for b in p.bad: errors.append(f"{rel}: {b}")
    for attrs, _tag in p.scripts:
        src = (attrs.get("src") or "").strip()
        if not src:
            errors.append(f"{rel}: inline <script>"); continue
        u = urlparse(src)
        if u.scheme:
            errors.append(f"{rel}: unexpected script src {src}"); continue
        target = (f.parent / unquote(u.path)).resolve()
        try:
            script_rel = target.relative_to(SITE.resolve()).as_posix()
        except ValueError:
            errors.append(f"{rel}: script escapes site root {src}"); continue
        if script_rel not in ALLOWED_SCRIPTS:
            errors.append(f"{rel}: unexpected script {src}")
        if "defer" not in attrs and script_rel not in NO_DEFER_OK:
            errors.append(f"{rel}: <script> {src} missing defer")
        if "async" in attrs: errors.append(f"{rel}: <script> {src} must not be async")
    for tag, ref, target, relattr in p.refs:
        u = urlparse(ref)
        is_issue = (u.netloc == "github.com" and u.path.rstrip("/").endswith("/issues/new"))
        if tag == "a":
            # one rule: links to anything off the site open in a NEW tab, links within the site stay in the SAME tab
            off_site = u.scheme in ("http", "https") and (u.hostname or "").lower() != SITE_HOST
            if off_site:
                if target != "_blank":
                    errors.append(f"{rel}: external link must open in a new tab (target=_blank) {ref.split('?')[0]}")
                if "noopener" not in relattr.split():
                    errors.append(f"{rel}: external link missing rel=noopener {ref.split('?')[0]}")
            elif target:
                errors.append(f"{rel}: internal link must stay in the same tab (no target=) {ref.split('?')[0]}")
        elif target:
            errors.append(f"{rel}: target= on <{tag}> {ref.split('?')[0]}")
        if u.scheme in ("http", "https", "mailto"):
            external.add(ref)
            if "cursor.com/canvas" in ref: errors.append(f"{rel}: links to a canvas {ref}")
            if is_issue:
                check_issue_url(rel, ref, errors)
            continue
        checked += 1
        path, frag = unquote(u.path), u.fragment
        target = f if not path else (f.parent / path).resolve()
        if not target.exists(): errors.append(f"{rel}: broken {tag} {ref}"); continue
        if not str(target).startswith(str(SITE.resolve())): errors.append(f"{rel}: escapes site root {ref}")
        if frag and target.suffix == ".html":
            if frag not in parsed.get(target, parsed.get(Path(target), P())).ids and frag not in P().ids:
                tp = parsed.get(target)
                if tp is None or frag not in tp.ids: errors.append(f"{rel}: missing anchor #{frag} in {ref}")
# build id: version.json is valid and every page carries the same <meta name="build">
ver_path = SITE / "version.json"
build_id = None
if not ver_path.exists():
    errors.append("version.json is missing")
else:
    try:
        ver = json.loads(ver_path.read_text())
        build_id = ver.get("build")
        if not (isinstance(build_id, str) and re.fullmatch(r"[0-9a-f]{12}", build_id)):
            errors.append(f"version.json: bad build id {build_id!r}")
            build_id = None
        if not (isinstance(ver.get("time"), str) and ver["time"]):
            errors.append("version.json: missing time")
    except Exception as e:
        errors.append(f"version.json is not valid JSON: {e}")
for f, p in parsed.items():
    rel = f.relative_to(SITE)
    if len(p.build) != 1:
        errors.append(f"{rel}: expected exactly one <meta name=build>, found {len(p.build)}")
    elif build_id and p.build[0] != build_id:
        errors.append(f"{rel}: meta build {p.build[0]} != version.json {build_id}")
    if "@@BUILD@@" in f.read_text(): errors.append(f"{rel}: unreplaced build token")
    for a in p.own_links:
        h = a.get("href") or ""
        qs = parse_qs(urlparse(h).query)
        title = (qs.get("title") or [""])[0]
        body = (qs.get("body") or [""])[0]
        fmt = a.get("data-fmt")
        want = a.get("data-want")
        prefixes = {"kindle": ("Mark owned:", "Mark not owned:"), "paperback": ("Mark paperback:", "Not paperback:")}.get(fmt)
        ok = want in ("0", "1") and prefixes is not None
        if ok:
            ok = title.startswith(prefixes[0] if want == "1" else prefixes[1])
            ok = ok and "```shelf-own" in body and f"format: {fmt}" in body
            ok = ok and f"owned: {'true' if want == '1' else 'false'}" in body
        if not ok:
            errors.append(f"{rel}: malformed ownership link {h.split('?')[0]}")
for f in SITE.glob("*.css"):
    if "@@BUILD@@" in f.read_text(): errors.append(f"{f.name}: unreplaced build token")
for js in (SITE / "assets").glob("*.js"):
    if "@@BUILD@@" in js.read_text(): errors.append(f"assets/{js.name}: unreplaced build token")

# search index: must exist, be valid JSON, and every url (plus fragment) must resolve
idx_path = SITE / "search-index.json"
if not idx_path.exists():
    errors.append("search-index.json is missing")
else:
    try:
        idx = json.loads(idx_path.read_text())
    except Exception as e:
        idx = None
        errors.append(f"search-index.json is not valid JSON: {e}")
    if isinstance(idx, dict):
        counts = {k: len(idx.get(k) or []) for k in ("authors", "series", "books")}
        print(f"search-index.json: {counts['authors']} authors, {counts['series']} series, {counts['books']} books+standalones")
        for kind, items in (("authors", idx.get("authors") or []), ("series", idx.get("series") or []), ("books", idx.get("books") or [])):
            for i, item in enumerate(items):
                url = (item or {}).get("url") or ""
                if not url:
                    errors.append(f"search-index.json: {kind}[{i}] missing url"); continue
                path, frag = url.split("#", 1) if "#" in url else (url, "")
                target = (SITE / path).resolve()
                if not target.exists() or not str(target).startswith(str(SITE.resolve())):
                    errors.append(f"search-index.json: broken {kind} url {url}"); continue
                if frag:
                    tp = parsed.get(target)
                    if tp is None:
                        # keys in parsed are Path objects; resolve comparison
                        tp = next((p for f, p in parsed.items() if f.resolve() == target), None)
                    if tp is None or frag not in tp.ids:
                        errors.append(f"search-index.json: missing anchor #{frag} in {path}")

# left nav: on every page, identical apart from selection state and relative prefix; no old tab bar
def norm_nav(nav):
    nav = re.sub(r' aria-current="(?:page|true)"', "", nav)
    nav = re.sub(r' sel"', '"', nav)
    nav = re.sub(r"<details open>", "<details>", nav)
    return re.sub(r'href="(?:\.\./)+', 'href="', nav)
navs = {}
for f in sorted(SITE.rglob("*.html")):
    txt = f.read_text()
    rel_name = f.relative_to(SITE).as_posix()
    if '<nav class="tabs"' in txt: errors.append(f"{rel_name}: old tab bar still present")
    m = re.search(r'<nav class="sidenav".*?</nav>', txt, re.S)
    if not m: errors.append(f"{rel_name}: missing left nav"); continue
    nav = m.group(0)
    navs[rel_name] = norm_nav(nav)
    nsel = len(re.findall(r'class="[^"]*\bsel\b[^"]*"', nav))
    ncur = nav.count('aria-current="page"')
    top = "/" not in rel_name
    if rel_name in ("settings.html", "index.html"):
        if nsel: errors.append(f"{rel_name}: nothing should be selected in the nav")
        if ncur: errors.append(f"{rel_name}: the front page / settings should not mark a nav item as the current page")
    elif top:
        if ncur != 1: errors.append(f"{rel_name}: nav must mark exactly one current page (found {ncur})")
    else:
        if ncur or nsel < 1: errors.append(f"{rel_name}: author/series page must show a selected nav item without marking a page")
        if not re.search(r'<details open>(?:(?!</details>).)*class="[^"]*\bsel\b', nav, re.S): errors.append(f"{rel_name}: the selected item's group is not expanded")
if len(set(navs.values())) > 1: errors.append("left nav differs between pages (beyond selection state)")
for need in ("index.html", "archive.html", "recommendations.html", "next-in-series.html", "not-started.html", "new-authors.html",
            "favicon.svg", "favicon.ico", "apple-touch-icon.png", "icon-192.png", "icon-512.png", "site.webmanifest"):
    if not (SITE / need).exists(): errors.append(f"{need} is missing")
# every page links the icons with a prefix that works under /ShelfIndulgence/ (and in subfolders)
ICON_HREFS = ("favicon.svg", "favicon.ico", "apple-touch-icon.png", "site.webmanifest")
for f, p in parsed.items():
    rel = f.relative_to(SITE).as_posix()
    pfx = "../" * (len(Path(rel).parts) - 1)
    have = {urlparse(ref).path for tag, ref, target, relattr in p.refs}
    for name in ICON_HREFS:
        if pfx + name not in have:
            errors.append(f"{rel}: missing {name} link (expected {pfx}{name})")
man_path = SITE / "site.webmanifest"
if man_path.exists():
    try:
        man = json.loads(man_path.read_text())
        if man.get("name") != "Shelf Indulgence":
            errors.append(f"site.webmanifest: name should be Shelf Indulgence, got {man.get('name')!r}")
        if not man.get("theme_color"):
            errors.append("site.webmanifest: missing theme_color")
        for icon in man.get("icons") or []:
            src = icon.get("src") or ""
            if src and not (SITE / src).exists():
                errors.append(f"site.webmanifest: missing icon {src}")
        if not (man.get("icons") or []):
            errors.append("site.webmanifest: no icons")
    except Exception as e:
        errors.append(f"site.webmanifest is not valid JSON: {e}")
for f in parsed:
    rel = f.relative_to(SITE).as_posix()
    txt = f.read_text()
    if '<nav class="sidenav"' in txt:
        nav = re.search(r'<nav class="sidenav".*?</nav>', txt, re.S).group(0)
        if re.search(r'index\.html#(?:next-in-series|unstarted|new-authors)', nav):
            errors.append(f"{rel}: Recommendations nav still uses in-page anchors instead of section pages")
        if "genre-fantasy-comic.html" in nav or re.search(r'>Comic<', nav):
            errors.append(f"{rel}: nav still uses the old Comic Fantasy slug or label")
    for tag, ref, target, relattr in parsed[f].refs:
        if "genre-fantasy-comic" in (ref or ""):
            errors.append(f"{rel}: still links to the old Comic Fantasy page {ref}")
# Amazon author / series page links: present only when a URL was known, never a search fallback,
# and always a new-tab external link (the general external-link rule also applies).
AMZ_SEARCH = re.compile(r"amazon\.[^/]+/s(?:/|\?|$)", re.I)
AMZ_LABEL = re.compile(
    r'<a\b([^>]*)>(Amazon (?:author|series) page|Amazon series)</a>', re.I)
for f in parsed:
    rel = f.relative_to(SITE).as_posix()
    txt = f.read_text()
    for m in AMZ_LABEL.finditer(txt):
        attrs, label = m.group(1), m.group(2)
        href = (re.search(r'\bhref="([^"]*)"', attrs) or [None, ""])[1]
        target = (re.search(r'\btarget="([^"]*)"', attrs) or [None, ""])[1]
        relattr = (re.search(r'\brel="([^"]*)"', attrs) or [None, ""])[1]
        if not href.startswith("http"):
            errors.append(f"{rel}: {label} link is not an absolute http(s) URL ({href})")
            continue
        if AMZ_SEARCH.search(href):
            errors.append(f"{rel}: {label} link falls back to an Amazon search ({href})")
        if target != "_blank":
            errors.append(f"{rel}: {label} link must open in a new tab ({href})")
        if "noopener" not in relattr.split():
            errors.append(f"{rel}: {label} link missing rel=noopener ({href})")
    if rel.startswith("authors/") and rel.count("/") == 1:
        n = len(re.findall(r">Amazon author page</a>", txt))
        if n > 1:
            errors.append(f"{rel}: author page has {n} 'Amazon author page' links")
        if n == 1 and not re.search(r'<header class="hero">[\s\S]*?>Amazon author page</a>', txt):
            errors.append(f"{rel}: Amazon author page link should sit in the hero, next to the name")
    if rel.startswith("series/") and rel.endswith(".html"):
        n = len(re.findall(r'<header class="hero">[\s\S]*?>Amazon series page</a>', txt))
        # 0 or 1 in the hero; book links are labelled "Amazon", not "Amazon series page"
        hero = re.search(r'<header class="hero">[\s\S]*?</header>', txt)
        if hero:
            nh = len(re.findall(r">Amazon series page</a>", hero.group(0)))
            if nh > 1:
                errors.append(f"{rel}: series page hero has {nh} 'Amazon series page' links")

# orphans: html pages not linked from anywhere
linked = set()
for f, p in parsed.items():
    for tag, ref, target, relattr in p.refs:
        u = urlparse(ref)
        if not u.scheme and u.path: linked.add((f.parent / unquote(u.path)).resolve())
orphans = [str(f.relative_to(SITE)) for f in parsed if f.name != "index.html" or f.parent != SITE if f.resolve() not in linked]
print(f"{pages} pages, {checked} internal links/images checked, {len(external)} distinct external links")
if orphans: print("orphan pages:", orphans)
if errors:
    print(f"{len(errors)} problem(s):"); [print("  " + e) for e in errors[:200]]; sys.exit(1)
print("OK: all internal links resolve; no frames, unexpected scripts or unexpected target attributes")
