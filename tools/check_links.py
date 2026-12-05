#!/usr/bin/env python3
"""Check every internal href/src in /workspace/library/site resolves to a file, and that pages use
no frames, scripts, target= attributes or absolute links back to cursor.com canvases."""
import re, sys
from pathlib import Path
from html.parser import HTMLParser
from urllib.parse import urlparse, unquote

SITE = Path(sys.argv[1] if len(sys.argv) > 1 else "/workspace/library/site")

class P(HTMLParser):
    def __init__(self):
        super().__init__(); self.refs = []; self.bad = []; self.ids = set()
    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        if tag in ("iframe", "frame", "frameset", "script"): self.bad.append(f"<{tag}>")
        if "target" in a: self.bad.append(f"target= on <{tag}>")
        if any(k.startswith("on") for k in a): self.bad.append(f"inline handler on <{tag}>")
        if "id" in a: self.ids.add(a["id"])
        for k in ("href", "src"):
            if a.get(k): self.refs.append((tag, a[k]))

errors, pages, checked, external = [], 0, 0, set()
parsed = {}
for f in sorted(SITE.rglob("*.html")):
    p = P(); p.feed(f.read_text()); parsed[f] = p; pages += 1
for f, p in parsed.items():
    rel = f.relative_to(SITE)
    for b in p.bad: errors.append(f"{rel}: {b}")
    for tag, ref in p.refs:
        u = urlparse(ref)
        if u.scheme in ("http", "https", "mailto"):
            external.add(ref)
            if "cursor.com/canvas" in ref: errors.append(f"{rel}: links to a canvas {ref}")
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
# tab bar: identical on index.html and every genre-*.html, with exactly one aria-current tab on each page
tab_pages = [f for f in sorted(SITE.glob("*.html")) if f.name == "index.html" or f.name.startswith("genre-")]
bars = {}
for f in tab_pages:
    m = re.search(r'<nav class="tabs".*?</nav>', f.read_text(), re.S)
    if not m: errors.append(f"{f.name}: missing tab bar"); continue
    bar = m.group(0)
    if bar.count('aria-current="page"') != 1: errors.append(f"{f.name}: tab bar must mark exactly one current tab")
    bars[f.name] = re.sub(r' aria-current="page"', "", bar)
if len(set(bars.values())) > 1: errors.append("tab bars differ between pages")
if tab_pages and (SITE / "index.html") not in tab_pages: errors.append("index.html (Recommendations) is missing")
# orphans: html pages not linked from anywhere
linked = set()
for f, p in parsed.items():
    for tag, ref in p.refs:
        u = urlparse(ref)
        if not u.scheme and u.path: linked.add((f.parent / unquote(u.path)).resolve())
orphans = [str(f.relative_to(SITE)) for f in parsed if f.name != "index.html" or f.parent != SITE if f.resolve() not in linked]
print(f"{pages} pages, {checked} internal links/images checked, {len(external)} distinct external links")
if orphans: print("orphan pages:", orphans)
if errors:
    print(f"{len(errors)} problem(s):"); [print("  " + e) for e in errors[:200]]; sys.exit(1)
print("OK: all internal links resolve; no frames, scripts or target attributes")
