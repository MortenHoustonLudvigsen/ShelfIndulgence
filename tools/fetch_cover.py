#!/usr/bin/env python3
"""Fetch an English-language (US/UK) edition cover for Shelf Indulgence.

Covers on the site must be English-language US or UK editions (decision of
6 December 2026). This helper is the shared cover-fetch path for the
nightly/weekly update and for adding books.

Allowed sources: Open Library English editions, Goodreads, ISFDB, and
publisher sites. Never fetch amazon.com pages. If no English cover can be
found, generate a typographic stand-in with tools/make_cover.py rather
than keeping a foreign-language cover.

ISBN prefixes treated as English: 0, 1, 978-0, 978-1, and 979-8.
Edition language must include English (eng / en / english). Editions that
are only in another language, or ISBNs in other registration groups
(978-2 France, 978-3 German, 978-84 Spain, 978-87 Denmark, 978-88 Italy,
978-90 Netherlands, etc.), are rejected.

Python:
    from fetch_cover import fetch_english_cover
    result = fetch_english_cover(
        title="Amber and Ashes", author="Margaret Weis",
        dest="/path/out.jpg", series="Dragonlance: The Dark Disciple",
        number="1", genre="Epic Fantasy",
    )
    # result is a dict: ok, path, source, generated, cover_i, isbn, notes

CLI:
    python3 fetch_cover.py --title T --author A --out out.jpg \\
        [--series S] [--number N] [--genre G]
"""
from __future__ import annotations

import argparse
import json
import re
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

UA = "ShelfIndulgenceCoverFetch/1.0 (https://github.com/MortenHoustonLudvigsen/ShelfIndulgence)"
OL_SEARCH = "https://openlibrary.org/search.json"
OL_COVER = "https://covers.openlibrary.org/b/id/{id}-L.jpg"
OL_ISBN_COVER = "https://covers.openlibrary.org/b/isbn/{isbn}-L.jpg"
SLEEP_S = 0.8
MIN_BYTES = 4000
MIN_EDGE = 120

ENGLISH_LANGS = {"eng", "en", "en-us", "en-gb", "en-ca", "en-au", "english"}
# ISBN registration groups treated as English-language editions.
ENGLISH_ISBN13_PREFIXES = ("9780", "9781", "9798")
FOREIGN_ISBN13_HINT = re.compile(
    r"^978(2|3|4|5|7|80|83|84|85|87|88|89|90|91|92|93|94|962|963|975|986|987)"
)

# Visible-text / publisher cues that usually mean a non-English edition.
FOREIGN_CUES = re.compile(
    r"timunmas|ithaki|heyne|bastei|goldmann|l[üu]bbe|planeta|minotauro|"
    r"fleuve\s*noir|editrice\s+nord|j['’]ai\s*lu|pocket\s+fran|"
    r"gecenin|paladini|terug\s+naar|sterrenvlucht|ámbar|ambar y |"
    r"cenizas|oscuridad|ediciones|verlag|\bauflage\b",
    re.I,
)


def _digits_isbn(value: str | None) -> str:
    if not value:
        return ""
    return re.sub(r"[^0-9Xx]", "", str(value)).upper().replace("X", "X")


def is_english_isbn(isbn: str | None) -> bool | None:
    """True = English group, False = foreign group, None = unknown/not an ISBN."""
    s = _digits_isbn(isbn)
    if not s:
        return None
    if len(s) == 10:
        if s[0] in "01":
            return True
        return False
    if len(s) == 13:
        if s.startswith(ENGLISH_ISBN13_PREFIXES):
            return True
        if s.startswith("978") or s.startswith("979"):
            return False
        return None
    return None


def is_english_langs(langs) -> bool:
    if not langs:
        return False
    if isinstance(langs, str):
        langs = re.split(r"[,;/|\s]+", langs)
    langs = [str(x).strip().lower() for x in langs if str(x).strip()]
    return any(x in ENGLISH_LANGS or x.startswith("en-") or x.startswith("eng") for x in langs)


def only_english_langs(langs) -> bool:
    if not langs:
        return False
    if isinstance(langs, str):
        langs = re.split(r"[,;/|\s]+", langs)
    langs = [str(x).strip().lower() for x in langs if str(x).strip()]
    if not langs:
        return False
    return all(x in ENGLISH_LANGS or x.startswith("en-") or x.startswith("eng") for x in langs)


def _request(url: str, timeout: int = 30) -> bytes:
    req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept": "*/*"})
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return resp.read()


def _ol_get_json(url: str) -> dict:
    time.sleep(SLEEP_S)
    raw = _request(url)
    return json.loads(raw.decode("utf-8"))


def search_openlibrary_english(title: str, author: str, limit: int = 8) -> list[dict]:
    """Return English-edition cover candidates from Open Library, best first."""
    params = urllib.parse.urlencode({
        "title": title,
        "author": author,
        "limit": 20,
        "fields": "key,title,author_name,cover_i,isbn,language,publisher,first_publish_year,ebook_access",
    })
    data = _ol_get_json(f"{OL_SEARCH}?{params}")
    docs = data.get("docs") or []
    out = []
    for d in docs:
        langs = d.get("language") or []
        isbns = d.get("isbn") or []
        if not isinstance(isbns, list):
            isbns = [isbns]
        # Prefer works/editions that are English, or have an English ISBN.
        eng_isbn = [i for i in isbns if is_english_isbn(i) is True]
        foreign_only = isbns and all(is_english_isbn(i) is False for i in isbns) and not eng_isbn
        if foreign_only and not is_english_langs(langs):
            continue
        if langs and not is_english_langs(langs) and not eng_isbn:
            continue
        cover_i = d.get("cover_i")
        if not cover_i and not eng_isbn:
            continue
        score = 0
        if only_english_langs(langs):
            score += 5
        elif is_english_langs(langs):
            score += 2
        if eng_isbn:
            score += 3
        title_l = (d.get("title") or "").strip().lower()
        if title_l == title.strip().lower():
            score += 2
        out.append({
            "title": d.get("title"),
            "key": d.get("key"),
            "cover_i": cover_i,
            "isbn": (eng_isbn or isbns or [None])[0],
            "isbns_english": eng_isbn,
            "langs": langs,
            "publisher": (d.get("publisher") or [None])[0] if isinstance(d.get("publisher"), list) else d.get("publisher"),
            "year": d.get("first_publish_year"),
            "score": score,
        })
    out.sort(key=lambda x: -x["score"])
    return out[:limit]


def _image_ok(path: Path) -> bool:
    if not path.exists() or path.stat().st_size < MIN_BYTES:
        return False
    try:
        from PIL import Image
        im = Image.open(path)
        im.load()
        w, h = im.size
        return w >= MIN_EDGE and h >= MIN_EDGE
    except Exception:
        return False


def download_cover(url: str, dest: Path) -> bool:
    """Download an image URL (not amazon.com) to dest. Returns True if usable."""
    if re.search(r"amazon\.com|images-amazon|media-amazon|ssl-images-amazon", url, re.I):
        return False
    dest = Path(dest)
    dest.parent.mkdir(parents=True, exist_ok=True)
    tmp = dest.with_suffix(dest.suffix + ".part")
    try:
        time.sleep(0.2)
        data = _request(url)
        if len(data) < MIN_BYTES:
            return False
        tmp.write_bytes(data)
        if not _image_ok(tmp):
            tmp.unlink(missing_ok=True)
            return False
        tmp.replace(dest)
        return True
    except (urllib.error.URLError, TimeoutError, OSError):
        tmp.unlink(missing_ok=True)
        return False


def _generate_fallback(title, author, dest, series, number, genre) -> Path:
    tools = Path(__file__).resolve().parent
    if str(tools) not in sys.path:
        sys.path.insert(0, str(tools))
    from make_cover import make_cover
    return Path(make_cover(title, author, str(dest), series, number, genre))


def fetch_english_cover(
    title: str,
    author: str,
    dest: str | Path,
    series: str | None = None,
    number: str | None = None,
    genre: str | None = None,
    generate_if_missing: bool = True,
) -> dict:
    """Find and save an English US/UK edition cover, or a typographic stand-in.

    Returns a dict with keys: ok, path, source, generated, cover_i, isbn, notes.
    """
    dest = Path(dest)
    notes = []
    try:
        cands = search_openlibrary_english(title, author)
    except Exception as e:
        cands = []
        notes.append(f"Open Library search failed: {type(e).__name__}")

    for c in cands:
        urls = []
        if c.get("cover_i"):
            urls.append((OL_COVER.format(id=c["cover_i"]), f"Open Library English edition cover (https://covers.openlibrary.org/b/id/{c['cover_i']}-L.jpg)"))
        for isbn in c.get("isbns_english") or ([] if not c.get("isbn") else [c["isbn"]]):
            if isbn and is_english_isbn(isbn) is True:
                urls.append((OL_ISBN_COVER.format(isbn=_digits_isbn(isbn)), f"Open Library English edition cover (https://covers.openlibrary.org/b/isbn/{_digits_isbn(isbn)}-L.jpg)"))
        seen = set()
        for url, source in urls:
            if url in seen:
                continue
            seen.add(url)
            if download_cover(url, dest):
                return {
                    "ok": True,
                    "path": str(dest),
                    "source": source,
                    "generated": False,
                    "cover_i": c.get("cover_i"),
                    "isbn": c.get("isbn"),
                    "notes": notes,
                }
        notes.append(f"candidate {c.get('key')} had no usable image")

    if generate_if_missing:
        path = _generate_fallback(title, author, dest, series, number, genre)
        return {
            "ok": True,
            "path": str(path),
            "source": "typographic stand-in; no English-language cover scan found",
            "generated": True,
            "cover_i": None,
            "isbn": None,
            "notes": notes or ["no English Open Library cover found"],
        }
    return {
        "ok": False,
        "path": None,
        "source": None,
        "generated": False,
        "cover_i": None,
        "isbn": None,
        "notes": notes or ["no English Open Library cover found"],
    }


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--title", required=True)
    ap.add_argument("--author", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--series")
    ap.add_argument("--number")
    ap.add_argument("--genre")
    ap.add_argument("--no-generate", action="store_true", help="do not fall back to a typographic cover")
    a = ap.parse_args(argv)
    result = fetch_english_cover(
        a.title, a.author, a.out, a.series, a.number, a.genre,
        generate_if_missing=not a.no_generate,
    )
    print(json.dumps(result, indent=2))
    return 0 if result.get("ok") else 1


if __name__ == "__main__":
    raise SystemExit(main())
