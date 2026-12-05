#!/usr/bin/env python3
"""Assemble the ShelfIndulgence repo tree from the working library on the box.

    python3 assemble_repo.py [--repo /workspace/library/repo] [--date "5 December 2026"]

Copies author/series/rows JSON, tabs.json, recommendations.json, exclusions.json, ownership-overrides.json,
the recommendation covers and data/archive/ into repo/data with every file path rewritten to be
relative to repo/data, normalises cover images (max 600 px wide, JPEG q86 unless
already small), copies maps at full resolution and pre-built cover stacks, copies the
tools, then builds the site into repo/docs and runs the link checker.
Nothing is committed or pushed.
"""
import glob, json, os, re, shutil, subprocess, sys
from pathlib import Path
from PIL import Image

LIB = Path("/workspace/library")
HERE = Path(__file__).resolve().parent
args = sys.argv[1:]
REPO = Path(args[args.index("--repo") + 1]) if "--repo" in args else LIB / "repo"
DATE = args[args.index("--date") + 1] if "--date" in args else None
DATA = REPO / "data"

def slug(s):
    return re.sub(r"[^a-z0-9]+", "-", (s or "").lower()).strip("-")[:50] or "x"

def put_cover(src, dest_noext):
    src = Path(src)
    im = Image.open(src)
    small = im.width <= 600 and src.stat().st_size <= 200_000 and src.suffix.lower() in (".jpg", ".jpeg", ".png", ".webp")
    if small:
        dest = dest_noext.with_suffix(src.suffix.lower().replace(".jpeg", ".jpg"))
        dest.parent.mkdir(parents=True, exist_ok=True); shutil.copy2(src, dest)
    else:
        dest = dest_noext.with_suffix(".jpg")
        dest.parent.mkdir(parents=True, exist_ok=True)
        im = im.convert("RGB")
        if im.width > 600: im = im.resize((600, round(im.height * 600 / im.width)), Image.LANCZOS)
        im.save(dest, quality=86, optimize=True, progressive=True)
    return dest.relative_to(DATA).as_posix()

def put_file(src, dest):
    dest.parent.mkdir(parents=True, exist_ok=True); shutil.copy2(src, dest)
    return dest.relative_to(DATA).as_posix()

def main():
    if DATA.exists(): shutil.rmtree(DATA)
    DATA.mkdir(parents=True)
    missing, authors = [], []
    for aj in sorted(glob.glob(str(LIB / "*" / "author.json"))):
        adir = Path(aj).parent; a = adir.name
        if a in ("repo", "site", "archive") or a.startswith("_"): continue
        try:
            meta = json.load(open(aj))
        except Exception:
            print(f"skip {a}: unreadable author.json"); continue
        if not meta.get("name"):
            print(f"skip {a}: author.json has no name"); continue
        if not glob.glob(str(adir / "series" / "*.json")):
            print(f"skip {a}: no series JSON (incomplete)"); continue
        authors.append(a)
        (DATA / a / "series").mkdir(parents=True)
        shutil.copy2(aj, DATA / a / "author.json")
        for sj in sorted(glob.glob(str(adir / "series" / "*.json"))):
            d = json.load(open(sj)); s = Path(sj).stem
            for i, b in enumerate(d.get("books", [])):
                cf = b.get("coverFile")
                if cf and Path(cf).exists():
                    b["coverFile"] = put_cover(cf, DATA / a / "covers" / s / f"{i+1:02d}-{slug(b.get('title'))}")
                elif cf:
                    missing.append(f"{a}/{s}: {b.get('title')}"); b["coverFile"] = None
            for m in d.get("maps") or []:
                f = m.get("file")
                if f and Path(f).exists():
                    m["file"] = put_file(f, DATA / a / "maps" / Path(f).name)
            cs = d.get("coverStack")
            p = cs.get("path") if isinstance(cs, dict) else cs
            if p and Path(p).exists():
                rel = put_file(p, DATA / a / "stacks" / f"{s}{Path(p).suffix}")
                if isinstance(cs, dict): cs["path"] = rel
                else: d["coverStack"] = rel
            elif p:
                d["coverStack"] = None
            json.dump(d, open(DATA / a / "series" / f"{s}.json", "w"), ensure_ascii=False, indent=1)
        # stacks the site build composed for series without an explicit coverStack
        for st in glob.glob(str(adir / "stacks" / "*.png")):
            dst = DATA / a / "stacks" / Path(st).name
            if not dst.exists(): put_file(st, dst)
    (DATA / "rows").mkdir()
    for r in glob.glob(str(LIB / "rows" / "*.json")):
        txt = open(r).read().replace('"/workspace/library/', '"')   # box paths -> relative to data/
        open(DATA / "rows" / Path(r).name, "w").write(txt)
    shutil.copy2("/workspace/owned-by-series.json", DATA / "owned-by-series.json")
    # editable tab mapping, curated recommendations, exclusions, archive
    for f in ("tabs.json", "recommendations.json", "exclusions.json", "ownership-overrides.json"):
        if (LIB / f).exists(): shutil.copy2(LIB / f, DATA / f)
    rc = LIB / "recommendations" / "covers"
    if rc.is_dir(): shutil.copytree(rc, DATA / "recommendations" / "covers")
    arch = LIB / "archive"
    if arch.is_dir(): shutil.copytree(arch, DATA / "archive")
    # leftover absolute paths?
    abs_left = [f for f in glob.glob(str(DATA / "**" / "*.json"), recursive=True) if "/workspace/" in open(f).read()]
    # tools
    tools = REPO / "tools"; tools.mkdir(parents=True, exist_ok=True)
    for f in ("build_site.py", "stacks.py", "style.css", "check_links.py", "shots.sh", "assemble_repo.py", "export_mccaffrey_mixon.py", "actions.js", "actions_test.js", "search.js", "search_test.js"):
        if (HERE / f).exists(): shutil.copy2(HERE / f, tools / f)
    shutil.copy2(LIB / "tools" / "make_cover.py", tools / "make_cover.py")   # shared cover generator
    # build docs
    docs = REPO / "docs"
    cmd = [sys.executable, str(tools / "build_site.py"), "--data", str(DATA), "--out", str(docs), "--clean"]
    if DATE: cmd += ["--date", DATE]
    r = subprocess.run(cmd, capture_output=True, text=True); print(r.stdout.splitlines()[0] if r.stdout else r.stderr[-2000:])
    (docs / ".nojekyll").write_text("")
    r = subprocess.run([sys.executable, str(tools / "check_links.py"), str(docs)], capture_output=True, text=True)
    print(r.stdout.strip().splitlines()[-1] if r.stdout else r.stderr[-1000:])
    print(f"authors: {len(authors)}; covers missing at source: {len(missing)}; JSON with leftover /workspace paths: {abs_left}")

if __name__ == "__main__":
    main()
