#!/usr/bin/env python3
"""One-off: export Anne McCaffrey and Terry Mixon (16 series) to the STATIC SITE JSON format
(/workspace/library/<author-slug>/author.json and series/<series-slug>.json) from the existing
canvas sources and research data. Safe to rerun."""
import json, re, sys, os, shutil
from pathlib import Path

CANV = Path("/cursor/stores/user/canvases")
LIB = Path("/workspace/library")
AS = Path("/workspace/author-series")
sys.path.insert(0, "/workspace/pern-covers"); sys.path.insert(0, "/workspace/series-covers/empire-of-bones")
import build_blurb_catalogs as pern_mod
import build_catalogs as eob_mod

def slugify(s):
    s = s.lower().replace("&", "and").replace("...", "")
    s = re.sub(r"[’'.()]", "", s)
    return re.sub(r"[^a-z0-9]+", "-", s).strip("-")

def src(cid): return (CANV / cid / "source.canvas.tsx").read_text()

def unjsx(t):
    t = re.sub(r"\s+", " ", t).strip()
    t = t.replace("{\"", "").replace("\"}", "")
    return t

def sections(cid):
    """[(heading, [texts])] from <Section heading=...> blocks; also page title/summary."""
    s = src(cid)
    title = re.search(r'<Page\s+title="([^"]+)"', s).group(1)
    summary = re.search(r'summary="([^"]+)"', s).group(1)
    out = []
    for m in re.finditer(r'<Section heading="([^"]+)">(.*?)</Section>', s, re.S):
        texts = [unjsx(x) for x in re.findall(r"<Text>(.*?)</Text>", m.group(2), re.S)]
        out.append((m.group(1), texts))
    return title, summary, out

URL = re.compile(r"https?://[^\s)]+")
def urls(texts):
    seen = []
    for t in texts:
        for u in URL.findall(t):
            u = u.rstrip(".,;")
            if u not in seen: seen.append(u)
    return seen

def author_entries(cid):
    s = src(cid)
    ents = []
    for m in re.finditer(r'href: BASE \+ "([0-9a-f-]+)",\s*title: "([^"]+)",\s*description: "([^"]+)",\s*genre: "([^"]+)",\s*books: (\d+),\s*owned: (\d+),\s*years: "([^"]+)",\s*cover: "asset:([a-z]+)\.jpg"', s):
        ents.append(dict(canvasId=m.group(1), name=m.group(2), description=m.group(3), genre=m.group(4),
                         books=int(m.group(5)), owned=int(m.group(6)), years=m.group(7), key=m.group(8)))
    about = [unjsx(x) for x in re.findall(r"<Text>(.*?)</Text>", s, re.S)]
    return ents, about

def generic_notes(cid, skip_texts=()):
    title, summary, secs = sections(cid)
    notes, own_note = [], None
    for h, texts in secs:
        if h.lower().startswith("which"):
            own_note = " ".join(texts) or None
            continue
        for t in texts:
            if t in skip_texts: continue
            notes.append(dict(heading=h, text=t))
    return title, summary, notes, own_note

AUTHORS = {
 "anne-mccaffrey": dict(cid="e607fcf2-e4ce-47d7-8396-5a812cc8b744", name="Anne McCaffrey", authorSort="McCaffrey, Anne", primaryGenre="Science Fiction",
   description="Dragonriders of Pern and many science fiction series about brainships, psychic Talents, living planets and alien first contact, several co-written."),
 "terry-mixon": dict(cid="ec2d1dfb-3c95-491d-9ab3-2001f10729ff", name="Terry Mixon", authorSort="Mixon, Terry", primaryGenre="Military Science Fiction",
   description="Fast-paced military science fiction and space opera about lost empires, battered warships and ragtag crews, some co-written with J. N. Chaney and Glynn Stewart."),
}
allser = json.load(open(AS / "all_series.json"))

def book_from_all(b):
    return dict(n=b.get("n") or "", title=b["title"], year=int(b["year"]), date=b.get("date"),
                publisher=b.get("edition") or "", coauthor=", ".join(b.get("coauthors") or []) or None,
                coverArtist=b.get("artist") or None, owned=bool(b.get("owned")), ownedNote=None,
                summary=b.get("summary") or "", coverFile=str(AS / b["cover"]) if b.get("cover") else None,
                group=b.get("group"))

def pern_books():
    books = []
    owned_n = 16
    notes = {"Nerilka's Story": "Owned as the Nerilka's Story and The Coelura edition.",
             "Dragonseye": "Owned under its UK title Red Star Rising."}
    for i, b in enumerate(pern_mod.BOOKS_ANNE):
        books.append(dict(n=str(i + 1), title=b["title"], year=int(b["year"]), publisher=b["edition"],
                          coauthor=(b["note"][5:] if b.get("note", "").lower().startswith("with ") else None),
                          note=(b["note"] if b.get("note") and not b["note"].lower().startswith("with ") else None), coverArtist=b["artist"],
                          owned=i < owned_n, ownedNote=next((v for k, v in notes.items() if b["title"].startswith(k)), None),
                          summary=b["summary"], summarySource=b.get("source"),
                          coverFile=str(pern_mod.RAW / b["file"]), group="Books by Anne McCaffrey"))
    for b in pern_mod.BOOKS_LATER:
        books.append(dict(n="", title=b["title"], year=int(b["year"]), publisher=b["edition"],
                          coauthor=None, author=b.get("note") or None, coverArtist=b["artist"], owned=False, ownedNote=None,
                          summary=b["summary"], summarySource=b.get("source"),
                          coverFile=str(pern_mod.RAW / b["file"]), group="Later books by her children"))
    return books

def eob_books():
    out = []
    for b in eob_mod.SAGA:
        out.append(dict(n=b["n"], title=b["title"], year=int(b["year"]), publisher=b["edition"], coauthor=None,
                        coverArtist=b["artist"], owned=bool(b["owned"]), ownedNote=b.get("note") or None,
                        summary=b["summary"], coverFile=str(eob_mod.RAW / b["file"]), group="The Empire of Bones Saga"))
    for b in eob_mod.MARINES:
        out.append(dict(n=b["n"], title=b["title"], year=int(b["year"]), publisher=b["edition"], coauthor=None,
                        coverArtist=b["artist"], owned=bool(b["owned"]), ownedNote=b.get("note") or None,
                        summary=b["summary"], coverFile=str(eob_mod.RAW / b["file"]), group="The Imperial Marines Saga"))
    return out

def main():
    for aslug, a in AUTHORS.items():
        ents, about = author_entries(a["cid"])
        assert ents, aslug
        adir = LIB / aslug; (adir / "series").mkdir(parents=True, exist_ok=True)
        mapsdir = adir / "maps"; mapsdir.mkdir(exist_ok=True)
        series_slugs = []
        for e in ents:
            key = e["key"]; cid = e["canvasId"]
            sslug = slugify(e["name"])
            extras, maps = [], []
            if key == "pern":
                books = pern_books()
                title, summary, notes, own = generic_notes(cid)
                for f, t, credit in [
                    ("pern-north-hd.jpg", "The Northern Continent", "Atlas of Pern map, Pern fandom wiki (https://pern.fandom.com/wiki/The_Atlas_of_Pern), enhanced."),
                    ("pern-combined-hd.jpg", "Map of Pern", "Atlas of Pern maps, Pern fandom wiki (https://pern.fandom.com/wiki/The_Atlas_of_Pern), combined."),
                    ("pern-landing-monaco-bay.jpg", "Landing and Monaco Bay", "Atlas of Pern map, Pern fandom wiki (https://pern.fandom.com/wiki/The_Atlas_of_Pern).")]:
                    shutil.copy(CANV / cid / "assets" / f, mapsdir / f)
                    maps.append(dict(title=t, file=str(mapsdir / f), credit=credit))
                # map captions live in the notes of those sections; attach them to the map instead
                for m in maps:
                    for n in [n for n in notes if n["heading"] == m["title"]]:
                        m["caption"] = n["text"]; notes.remove(n)
            elif key == "eob":
                books = eob_books()
                title, summary, notes, own = generic_notes(cid)
                extras = [
                    dict(year=2017, title="Fist of God", owned=False, detail="A short story first published in The Empire of Bones Saga: Volume One from Yowling Cat Press. No standalone cover or official plot description was found."),
                    dict(year=2018, title="Assassin's Retreat", owned=False, detail="A short story first published in The Empire of Bones Saga: Volume Two from Yowling Cat Press. No standalone cover or official plot description was found."),
                    dict(year=2020, title="End of Empire", owned=False, detail="A novella listed by ISFDB as a prequel (0.5) to the Empire of Bones Universe, first published as a free Yowling Cat Press ebook. Crown Prince Lucien Bandar is forced to flee a civil war, carrying what his father hopes is the key to victory away from Terra's last defense, and has to become the leader his people need while rebels hunt him."),
                ]
            else:
                books = [book_from_all(b) for b in allser[key]["books"]]
                title, summary, notes, own = generic_notes(cid)
            years = [b["year"] for b in books]
            first = int(e["years"][:4])
            stack = LIB / aslug / "stacks" / f"{key}.png"
            data = dict(series=e["name"], slug=sslug, author=a["name"], authorSlug=aslug, genre=e["genre"],
                        description=e["description"], pageTitle=title, summary=summary, firstYear=first, years=e["years"],
                        maps=maps, books=books, extras=extras, ownershipNote=own, notes=notes,
                        sources=urls([n["text"] for n in notes] + [m.get("credit", "") for m in maps] + [own or ""]),
                        coverStack=str(stack) if stack.exists() else None, canvasId=cid)
            nb = len(books); no = sum(b["owned"] for b in books)
            if (nb, no) != (e["books"], e["owned"]):
                print(f"  NOTE {sslug}: books/owned {nb}/{no} vs author page {e['books']}/{e['owned']}")
            missing = [b["title"] for b in books if not (b.get("coverFile") and os.path.exists(b["coverFile"]))]
            if missing: print(f"  missing covers in {sslug}: {missing}")
            json.dump(data, open(adir / "series" / f"{sslug}.json", "w"), indent=1, ensure_ascii=False)
            series_slugs.append((first, e["name"], sslug))
        series_slugs.sort()
        author = dict(name=a["name"], slug=aslug, authorSort=a["authorSort"], primaryGenre=a["primaryGenre"],
                      description=a["description"], about=about, standalones=[], series=[s for _, _, s in series_slugs],
                      canvasId=a["cid"])
        json.dump(author, open(adir / "author.json", "w"), indent=1, ensure_ascii=False)
        print(aslug, len(series_slugs), "series")

if __name__ == "__main__":
    main()
