#!/usr/bin/env python3
"""Simple, tasteful typographic book cover for books with no findable cover scan.

Library rule 1 (BRIEF.md RULES, Dec 5): a generated cover is saved as the book's
coverFile and the book JSON gets "coverGenerated": true.

Python:
    import sys; sys.path.insert(0, "/workspace/library/tools")
    from make_cover import make_cover
    make_cover("Dragonsdawn", "Anne McCaffrey", "/path/out.jpg",
               series="Dragonriders of Pern", number="9", genre="Science Fantasy")
CLI:
    python3 make_cover.py --title T --author A --out out.jpg [--series S] [--number N] [--genre G]

Output: 600x900 (2:3) JPEG (or PNG/WebP by extension). Deterministic: the same
inputs always give the same cover. Palette is chosen by genre, with a small
per-title hue shift so books in one series look related but not identical.
"""
import argparse, colorsys, hashlib, os
from PIL import Image, ImageDraw, ImageFont

W, H = 600, 900

# genre -> (background, accent, text)
PALETTES = {
    "science fiction":          ("#14243b", "#e0a43a", "#f4efe4"),
    "hard science fiction":     ("#0f2a2e", "#7fd1c7", "#eef6f4"),
    "space opera":              ("#1b1638", "#c9a2ff", "#f2eefc"),
    "military science fiction": ("#2b2f24", "#c8a24a", "#efeee6"),
    "science fiction thriller": ("#1e1e24", "#e5484d", "#f3f2f2"),
    "cyberpunk":                ("#0d0f1a", "#20e3b2", "#e9fbf6"),
    "science fantasy":          ("#1f2a44", "#d8b26a", "#f6f0e2"),
    "epic fantasy":             ("#3a1f1a", "#d9a441", "#f7efe1"),
    "fantasy":                  ("#23331f", "#d6b25c", "#f4f1e6"),
    "comic fantasy":            ("#3b2a5a", "#ffcf4a", "#fff8e8"),
    "urban fantasy":            ("#26232b", "#b84d6b", "#f4eef0"),
    "romance":                  ("#5a2235", "#f0b8c2", "#fff3f5"),
    "erotica":                  ("#3a0f1d", "#d4575f", "#fbeef0"),
    "historical fiction":       ("#4a3a24", "#d8c08c", "#f8f2e4"),
    "mystery":                  ("#1c2530", "#c9b27c", "#f2efe8"),
    "thriller":                 ("#1a1a1a", "#d9432f", "#f4f1ee"),
}
DEFAULT = ("#2a2d34", "#c8a96a", "#f3f0ea")

SERIF = ["/usr/share/fonts/truetype/sand-box/google/IBM Plex Serif/IBMPlexSerif-Bold.ttf",
         "/usr/share/fonts/truetype/liberation/LiberationSerif-Bold.ttf",
         "/usr/share/fonts/truetype/dejavu/DejaVuSerif-Bold.ttf"]
SANS = ["/usr/share/fonts/truetype/sand-box/google/IBM Plex Sans/IBMPlexSans-Medium.ttf",
        "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"]
ITALIC = ["/usr/share/fonts/truetype/sand-box/google/IBM Plex Serif/IBMPlexSerif-Italic.ttf",
          "/usr/share/fonts/truetype/liberation/LiberationSerif-Italic.ttf",
          "/usr/share/fonts/truetype/dejavu/DejaVuSerif.ttf"]

def _font(cands, size):
    here = os.path.join(os.path.dirname(os.path.abspath(__file__)), "fonts")
    for c in cands:
        for p in (c, os.path.join(here, os.path.basename(c))):
            if os.path.exists(p):
                return ImageFont.truetype(p, size)
    return ImageFont.load_default(size)

def _hex(c): return tuple(int(c[i:i + 2], 16) for i in (1, 3, 5))

def _shift(rgb, dh, dl=0.0):
    h, l, s = colorsys.rgb_to_hls(*[x / 255 for x in rgb])
    r, g, b = colorsys.hls_to_rgb((h + dh) % 1, max(0, min(1, l + dl)), s)
    return (round(r * 255), round(g * 255), round(b * 255))

def _wrap(draw, text, font, maxw):
    words, lines, cur = text.split(), [], ""
    for w in words:
        t = (cur + " " + w).strip()
        if draw.textlength(t, font=font) <= maxw or not cur: cur = t
        else: lines.append(cur); cur = w
    if cur: lines.append(cur)
    return lines

def _fit(draw, text, cands, maxw, maxh, start, minsize, spacing=1.12, maxlines=5):
    size = start
    while size >= minsize:
        f = _font(cands, size)
        lines = _wrap(draw, text, f, maxw)
        lh = round(size * spacing)
        if len(lines) <= maxlines and lh * len(lines) <= maxh and all(draw.textlength(l, font=f) <= maxw for l in lines):
            return f, lines, lh
        size -= 2
    f = _font(cands, minsize); return f, _wrap(draw, text, f, maxw), round(minsize * spacing)

def _center(draw, y, lines, font, lh, fill):
    for l in lines:
        draw.text(((W - draw.textlength(l, font=font)) / 2, y), l, font=font, fill=fill); y += lh
    return y

def make_cover(title, author, out, series=None, number=None, genre=None, size=(W, H)):
    bg, accent, ink = (_hex(c) for c in PALETTES.get((genre or "").strip().lower(), DEFAULT))
    seed = int(hashlib.md5(f"{title}|{author}".encode()).hexdigest()[:8], 16)
    dh = ((seed % 1000) / 1000 - 0.5) * 0.06          # +-3% hue drift per title
    bg = _shift(bg, dh); accent = _shift(accent, dh)
    im = Image.new("RGB", (W, H), bg); d = ImageDraw.Draw(im)
    # soft vertical gradient
    top = _shift(bg, 0, 0.06)
    for y in range(H):
        t = y / H; d.line([(0, y), (W, y)], fill=tuple(round(top[i] * (1 - t) + bg[i] * t) for i in range(3)))
    # frame + motif
    m = 34
    d.rectangle([m, m, W - m, H - m], outline=accent, width=2)
    d.rectangle([m + 8, m + 8, W - m - 8, H - m - 8], outline=_shift(accent, 0, -0.25), width=1)
    cx = W // 2
    for i, r in enumerate((54, 40, 26)):
        d.ellipse([cx - r, 300 - r, cx + r, 300 + r], outline=accent, width=2 if i == 0 else 1)
    d.line([(cx - 90, 300), (cx - 62, 300)], fill=accent, width=2); d.line([(cx + 62, 300), (cx + 90, 300)], fill=accent, width=2)
    # series line
    if series:
        s = series.upper() + (f"  ·  {number}" if number not in (None, "") else "")
        f, lines, lh = _fit(d, s, SANS, W - 2 * m - 60, 60, 22, 14, 1.3, 2)
        _center(d, 92, lines, f, lh, accent)
    # title
    f, lines, lh = _fit(d, title, SERIF, W - 2 * m - 70, 330, 64, 30)
    y0 = 400 + max(0, (300 - lh * len(lines)) // 2) - 10
    y = _center(d, y0, lines, f, lh, ink)
    d.line([(cx - 40, y + 22), (cx + 40, y + 22)], fill=accent, width=2)
    # author
    f, lines, lh = _fit(d, author, ITALIC, W - 2 * m - 70, 90, 34, 20, 1.2, 2)
    _center(d, H - m - 40 - lh * len(lines), lines, f, lh, ink)
    if size != (W, H): im = im.resize(size, Image.LANCZOS)
    os.makedirs(os.path.dirname(os.path.abspath(out)), exist_ok=True)
    ext = os.path.splitext(out)[1].lower()
    im.save(out, **({"quality": 90, "optimize": True} if ext in (".jpg", ".jpeg") else {}))
    return out

if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--title", required=True); ap.add_argument("--author", required=True)
    ap.add_argument("--out", required=True); ap.add_argument("--series"); ap.add_argument("--number")
    ap.add_argument("--genre")
    a = ap.parse_args()
    print(make_cover(a.title, a.author, a.out, a.series, a.number, a.genre))
