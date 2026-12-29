#!/usr/bin/env python3
"""Assemble the ShelfIndulgence repo tree from the working library on the box.

    python3 assemble_repo.py [--repo /workspace/library/repo] [--date "5 December 2026"]

Copies author/series/rows JSON, tabs.json, recommendations.json, exclusions.json, ownership-overrides.json,
kindle-purchases.json, paperback-purchases.json (when present), the recommendation covers and data/archive/ into repo/data with every file path rewritten to be
relative to repo/data, normalises cover images (max 600 px wide, JPEG q86 unless
already small), copies maps at full resolution and pre-built cover stacks, copies the
tools, then builds the site into repo/docs and runs the link checker.
Nothing is committed or pushed.

The new data tree is built in a staging directory and only swapped into repo/data
if it has at least as many immediate subdirectories as origin/main's data/.
If the staged tree is smaller, the existing repo/data is left untouched and the
process exits non-zero. Any other failure also exits non-zero.
"""
import glob, json, os, re, shutil, subprocess, sys
from pathlib import Path
from PIL import Image

LIB = Path("/workspace/library")
HERE = Path(__file__).resolve().parent
args = sys.argv[1:]
REPO = Path(args[args.index("--repo") + 1]) if "--repo" in args else LIB / "repo"
DATE = args[args.index("--date") + 1] if "--date" in args else None
DATA = REPO / "data"  # reassigned to the staging dir while copying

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

def data_dir_count(root: Path) -> int:
    if not root.is_dir():
        return 0
    return sum(1 for p in root.iterdir() if p.is_dir())

def origin_data_dir_count(repo: Path) -> int:
    r = subprocess.run(
        ["git", "-C", str(repo), "ls-tree", "-d", "--name-only", "origin/main", "data/"],
        capture_output=True, text=True,
    )
    if r.returncode != 0:
        err = (r.stderr or r.stdout or "git ls-tree failed").strip()
        raise SystemExit(f"assemble_repo: cannot read origin/main data/ dir count: {err}")
    return len([ln for ln in r.stdout.splitlines() if ln.strip()])

def run_checked(cmd, what):
    r = subprocess.run(cmd, capture_output=True, text=True)
    out = (r.stdout or "").rstrip()
    err = (r.stderr or "").rstrip()
    if out:
        lines = out.splitlines()
        if r.returncode == 0:
            print(lines[0] if what == "build" else lines[-1])
            if what == "build" and len(lines) > 1:
                for line in lines[1:]:
                    print(line)
        else:
            print(out)
    if r.returncode != 0:
        if err:
            print(err[-4000:], file=sys.stderr)
        raise SystemExit(r.returncode or 1)
    if err:
        print(err[-2000:], file=sys.stderr)
    return r

def swap_data(live: Path, stage: Path):
    """Replace live with stage, restoring live if the swap fails."""
    prev = live.with_name(live.name + ".prev")
    if prev.exists():
        shutil.rmtree(prev)
    try:
        if live.exists():
            live.rename(prev)
        stage.rename(live)
    except Exception:
        if not live.exists() and prev.exists():
            try:
                prev.rename(live)
            except Exception:
                pass
        raise
    if prev.exists():
        shutil.rmtree(prev)

def main():
    global DATA
    live = REPO / "data"
    stage = REPO / "data.next"
    origin_dirs = origin_data_dir_count(REPO)
    if stage.exists():
        shutil.rmtree(stage)
    stage.mkdir(parents=True)
    DATA = stage  # put_cover / put_file paths are relative to the tree being written

    missing, authors = [], []
    try:
        for aj in sorted(glob.glob(str(LIB / "*" / "author.json"))):
            adir = Path(aj).parent; a = adir.name
            if a in ("repo", "site", "archive") or a.startswith("_"): continue
            try:
                meta = json.load(open(aj))
            except Exception:
                print(f"skip {a}: unreadable author.json"); continue
            if not meta.get("name"):
                print(f"skip {a}: author.json has no name"); continue
            if not glob.glob(str(adir / "series" / "*.json")) and not meta.get("standalones"):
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
            for st in glob.glob(str(adir / "stacks" / "*.png")):
                dst = DATA / a / "stacks" / Path(st).name
                if not dst.exists(): put_file(st, dst)
        (DATA / "rows").mkdir()
        for r in glob.glob(str(LIB / "rows" / "*.json")):
            txt = open(r).read().replace('"/workspace/library/', '"')
            open(DATA / "rows" / Path(r).name, "w").write(txt)
        owned = Path("/workspace/owned-by-series.json")
        if not owned.exists():
            raise SystemExit("assemble_repo: missing /workspace/owned-by-series.json")
        shutil.copy2(owned, DATA / "owned-by-series.json")
        for f in ("tabs.json", "recommendations.json", "exclusions.json", "ownership-overrides.json",
                  "kindle-purchases.json", "paperback-purchases.json"):
            if (LIB / f).exists(): shutil.copy2(LIB / f, DATA / f)
        rc = LIB / "recommendations" / "covers"
        if rc.is_dir(): shutil.copytree(rc, DATA / "recommendations" / "covers")
        arch = LIB / "archive"
        if arch.is_dir(): shutil.copytree(arch, DATA / "archive")
    except Exception:
        if stage.exists():
            shutil.rmtree(stage, ignore_errors=True)
        raise

    n = data_dir_count(stage)
    if n < origin_dirs:
        shutil.rmtree(stage, ignore_errors=True)
        raise SystemExit(
            f"assemble_repo: refusing to replace data/: assembled {n} dirs, "
            f"origin/main has {origin_dirs}"
        )

    swap_data(live, stage)
    DATA = live

    abs_left = [f for f in glob.glob(str(DATA / "**" / "*.json"), recursive=True) if "/workspace/" in open(f).read()]
    tools = REPO / "tools"; tools.mkdir(parents=True, exist_ok=True)
    for f in ("build_site.py", "stacks.py", "style.css", "check_links.py", "shots.sh", "assemble_repo.py", "export_mccaffrey_mixon.py", "actions.js", "actions_test.js", "search.js", "search_test.js", "view.js", "view_test.js", "formats_test.py", "theme_test.js"):
        if (HERE / f).exists(): shutil.copy2(HERE / f, tools / f)
    shutil.copy2(LIB / "tools" / "make_cover.py", tools / "make_cover.py")
    shutil.copy2(LIB / "tools" / "fetch_cover.py", tools / "fetch_cover.py")
    icons_src, icons_dst = HERE / "icons", tools / "icons"
    if icons_src.is_dir():
        if icons_dst.exists(): shutil.rmtree(icons_dst)
        shutil.copytree(icons_src, icons_dst)

    docs = REPO / "docs"
    cmd = [sys.executable, str(tools / "build_site.py"), "--data", str(DATA), "--out", str(docs), "--clean"]
    if DATE: cmd += ["--date", DATE]
    run_checked(cmd, "build")
    (docs / ".nojekyll").write_text("")
    run_checked([sys.executable, str(tools / "check_links.py"), str(docs)], "check")
    print(f"authors: {len(authors)}; data dirs: {n} (origin/main {origin_dirs}); covers missing at source: {len(missing)}; JSON with leftover /workspace paths: {abs_left}")
    return 0

if __name__ == "__main__":
    try:
        sys.exit(main() or 0)
    except SystemExit:
        raise
    except Exception as e:
        print(f"assemble_repo: {type(e).__name__}: {e}", file=sys.stderr)
        sys.exit(1)
