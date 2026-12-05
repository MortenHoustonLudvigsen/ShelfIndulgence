"""Compose a fanned stack of up to 3 book covers (first book in front) as a transparent PNG."""
import os
from PIL import Image, ImageFilter

CW, CH = 100, 116          # displayed cell size (px)
SCALE = 2                  # image pixels per displayed px

def load(p):
    return Image.open(p).convert("RGBA")

def make_stack(covers, dest):
    """Compose up to 3 covers into a fanned stack (front = first book), transparent PNG."""
    W, H = CW * SCALE, CH * SCALE
    canvas = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    covers = covers[:3]
    n = len(covers)
    ch = int(H * 0.80)
    step = 22 * SCALE // 2 if n > 1 else 0
    layers = []
    for i, p in enumerate(covers):
        im = load(p)
        w = max(1, int(im.width * ch / im.height))
        w = min(w, int(W * 0.72))
        im = im.resize((w, ch), Image.LANCZOS)
        layers.append(im)
    total_w = (layers[0].width if layers else 0) + step * (n - 1)
    x0 = (W - total_w) // 2
    y0 = (H - ch) // 2 + (step // 2 if n > 1 else 0)
    # draw back to front: last cover furthest right/up, slightly rotated
    for i in reversed(range(n)):
        im = layers[i]
        angle = -4.0 * i            # clockwise lean for back covers
        pad = 12 * SCALE // 2
        tile = Image.new("RGBA", (im.width + pad * 2, im.height + pad * 2), (0, 0, 0, 0))
        shadow = Image.new("RGBA", tile.size, (0, 0, 0, 0))
        sh = Image.new("RGBA", im.size, (0, 0, 0, 110))
        shadow.paste(sh, (pad + 2, pad + 3))
        shadow = shadow.filter(ImageFilter.GaussianBlur(4))
        tile.alpha_composite(shadow)
        tile.alpha_composite(im, (pad, pad))
        if angle:
            tile = tile.rotate(angle, resample=Image.BICUBIC, expand=True)
        x = x0 + step * i - (tile.width - im.width) // 2
        y = y0 - (step // 2) * i - (tile.height - im.height) // 2
        _paste_clip(canvas, tile, x, y)
    os.makedirs(os.path.dirname(dest), exist_ok=True)
    canvas.save(dest)
    return canvas

def _paste_clip(canvas, tile, x, y):
    layer = Image.new("RGBA", canvas.size, (0, 0, 0, 0))
    layer.paste(tile, (x, y), tile)
    canvas.alpha_composite(layer)

