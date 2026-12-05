#!/usr/bin/env python3
"""Unit tests for the ownership-format model in build_site.py (not shipped to the repo).
Run: python3 site_build/formats_test.py   (exit 0 on success)"""
import json, sys, tempfile
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))
import build_site as B

def mk():
    books = [
        {"n": "1", "title": "One", "owned": True, "amazonUrl": "https://www.amazon.com/dp/B000000001"},
        {"n": "2", "title": "Two", "owned": False, "amazonUrl": "https://www.amazon.com/dp/B000000002"},
        {"n": "3", "title": "Three", "owned": False},
        {"n": "4", "title": "Four", "owned": True},
        {"n": "5", "title": "Five", "owned": False},
    ]
    return [{"slug": "au", "name": "Au", "seriesData": [{"slug": "se", "series": "Se", "books": books}]}]

def fm(a, i):
    return B.book_fmt(a[0]["seriesData"][0]["books"][i]), a[0]["seriesData"][0]["books"][i]["owned"]

def run(overrides=None, kindle=None, paper=None):
    B.OWN = {}; B.PURCH = {"kindle": {}, "paperback": {}}; B.PURCH_ASIN = {"kindle": {}, "paperback": {}}
    with tempfile.TemporaryDirectory() as d:
        old = B.LIB; B.LIB = Path(d)
        try:
            if overrides is not None: json.dump(overrides, open(Path(d) / "ownership-overrides.json", "w"))
            if kindle is not None: json.dump(kindle, open(Path(d) / "kindle-purchases.json", "w"))
            if paper is not None: json.dump(paper, open(Path(d) / "paperback-purchases.json", "w"))
            B.load_ownership_overrides(); B.load_purchases()
        finally:
            B.LIB = old
    a = mk(); B.apply_formats(a); return a

# 1. Kindle data alone: owned means Kindle only
a = run()
assert fm(a, 0) == ((True, False), True) and fm(a, 1) == ((False, False), False)
# 2. empty paperback file changes nothing
a = run(paper={"purchases": []}); assert fm(a, 0)[0] == (True, False)
# 3. kindle purchases add Kindle (bookId and ASIN fallback)
a = run(kindle={"purchases": [{"title": "Two", "asin": "B000000002", "orderDate": "2026-12-01", "gmailMessageId": "g1", "bookId": None},
                              {"title": "Three", "bookId": "au/se/3"}]})
assert fm(a, 1)[0] == (True, False) and fm(a, 2)[0] == (True, False)
# 4. paperback purchases add paperback; a book owned in both shows both; a list file works too
a = run(paper=[{"title": "One", "bookId": "au/se/1"}, {"title": "Five", "bookId": "au/se/5", "orderDate": "2026-12-02"}])
assert fm(a, 0) == ((True, True), True) and fm(a, 4) == ((False, True), True)
# 5. overrides win per format: kindle false removes Kindle only; paperback true adds paperback
a = run(overrides={"overrides": {"au/se/1": {"kindle": False}, "au/se/2": {"paperback": True}, "au/se/5": {"paperback": False}}},
        paper=[{"bookId": "au/se/5"}])
assert fm(a, 0) == ((False, False), False), fm(a, 0)
assert fm(a, 1) == ((False, True), True)
assert fm(a, 4) == ((False, False), False), "override beats paperback purchase"
# 6. migration: legacy {"owned": x} reads as Kindle, with identical any-format results
legacy = {"overrides": {"au/se/3": {"owned": True, "date": "2026-12-05", "issue": 4}, "au/se/4": {"owned": False}}}
migrated = {"overrides": {"au/se/3": {"kindle": True, "date": "2026-12-05", "issue": 4}, "au/se/4": {"kindle": False}}}
al, am = run(overrides=legacy), run(overrides=migrated)
own = lambda a: [b["owned"] for b in a[0]["seriesData"][0]["books"]]
assert own(al) == own(am) == [True, False, True, False, False], (own(al), own(am))
assert [B.book_fmt(b) for b in al[0]["seriesData"][0]["books"]] == [B.book_fmt(b) for b in am[0]["seriesData"][0]["books"]]
# 7. overlay and series badge helpers
assert B.fmt_overlay(True, True).count("<i ") == 2 and 'title="Owned: ebook + paperback"' in B.fmt_overlay(True, True)
assert 'data-fmt=""' in B.fmt_overlay(False, False) and "<i " not in B.fmt_overlay(False, False)
s = run(paper=[{"bookId": "au/se/2"}])[0]["seriesData"][0]
assert 'title="Owned: ebook 2, paperback 1 of 5 books"' in B.series_overlay(s), B.series_overlay(s)
# 8. archive overlays
assert B.archive_fmt({"formats": ["kindle", "paperback"]})[:2] == (True, True)
assert B.archive_fmt({"owned": True})[:2] == (True, False)
assert B.archive_fmt({"type": "series", "books": [{"owned": True}, {"formats": ["paperback"]}]}) == (True, True, "Owned: ebook 1, paperback 1 of 2 books")
assert B.archive_fmt({})[:2] == (False, False)
# 9. issue link format
b = mk()[0]["seriesData"][0]["books"][1]; b["_fmt"] = {"k": False, "p": False}
a_, s_ = {"slug": "au"}, {"slug": "se", "series": "Se"}
kl = B.ownership_link(a_, s_, b, "kindle"); pl = B.ownership_link(a_, s_, b, "paperback")
assert "Mark ebook</a>" in kl and "Mark paperback</a>" in pl and 'data-fmt="paperback"' in pl
from urllib.parse import urlparse, parse_qs, unquote
import html as H
q = parse_qs(urlparse(H.unescape(pl.split('href="')[1].split('"')[0])).query)
assert q["title"][0] == "Mark paperback: Two (Se)" and q["labels"] == ["ownership"], q
assert "```shelf-own" in q["body"][0] and "format: paperback" in q["body"][0] and "owned: true" in q["body"][0], q["body"][0]
b["_fmt"] = {"k": False, "p": True}
q = parse_qs(urlparse(H.unescape(B.ownership_link(a_, s_, b, "paperback").split('href="')[1].split('"')[0])).query)
assert q["title"][0] == "Not paperback: Two (Se)" and "owned: false" in q["body"][0]

# 10. cover strip groups: mixed and owned=0
books = [{"title":"A","owned":True},{"title":"B","owned":True},{"title":"C","owned":False},
         {"title":"D","owned":False},{"title":"E","owned":False},{"title":"F","owned":False}]
o, op, r = B.cover_strip_groups(books)
assert [b["title"] for b in o]==["A","B"] and [b["title"] for b in op]==["C","D","E"] and [b["title"] for b in r]==["F"]
o, op, r = B.cover_strip_groups([{"title":str(i),"owned":False} for i in range(5)])
assert o==[] and [b["title"] for b in op]==["0","1","2"] and [b["title"] for b in r]==["3","4"], "owned=0 must put the first three in open, not a leading owned overlap"
html = B.cover_strip([{"title":"One","owned":False,"_fmt":{"k":0,"p":0}},{"title":"Two","owned":False},{"title":"Three","owned":False},{"title":"Four","owned":False}])
assert 'data-owned-n="0"' in html and '--ggap:0px' in html and 'class="is-open"' in html
assert 'class="is-owned"' not in html
print("OK: formats_test.py passed")

