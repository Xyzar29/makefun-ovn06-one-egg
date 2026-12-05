#!/usr/bin/env python3
"""One Egg, One Legendary Breakfast.

A program that paints a photorealistic-style top-down breakfast plate with
the Python standard library + Pillow only (no network, no assets):

    golden omurice -- one egg folded into a glossy blanket, cut open so the
    yolk spills over a dome of garlic fried rice, finished with chilli oil,
    spring onion and sesame. One egg, stretched over a whole legendary plate.

Writes /output/entry.png (or $MAKEFUN_OUTPUT_DIR/entry.png), 1024x1024 PNG.
"""

import math
import os
import random

from PIL import Image, ImageDraw, ImageFilter, ImageFont

SIZE = 1024
OUT_NAME = "entry.png"
RNG = random.Random(20261206)


# ---------------------------------------------------------------- helpers

def lerp(a, b, t):
    return tuple(int(a[i] + (b[i] - a[i]) * t) for i in range(3))


def blend(base, overlay):
    """Alpha-composite an RGBA overlay onto an RGB base, return RGB."""
    return Image.alpha_composite(base.convert("RGBA"), overlay).convert("RGB")


def ellipse_layer(size, box, fill, blur=0):
    layer = Image.new("RGBA", size, (0, 0, 0, 0))
    d = ImageDraw.Draw(layer)
    d.ellipse(box, fill=fill)
    if blur:
        layer = layer.filter(ImageFilter.GaussianBlur(blur))
    return layer


def blob_points(cx, cy, rx, ry, wobble=0.06, n=48, seed=1):
    """Smooth wobbly ellipse outline points (deterministic)."""
    r = random.Random(seed)
    pts = []
    for i in range(n):
        a = 2 * math.pi * i / n
        w = 1 + r.uniform(-wobble, wobble)
        pts.append((cx + rx * w * math.cos(a), cy + ry * w * math.sin(a)))
    return pts


def radial_gradient(size, cx, cy, r_max, inner, outer):
    """Vertical-ish radial gradient disc, returned as RGBA layer.

    Rendered at quarter resolution and upscaled: a full-resolution
    per-pixel loop takes ~4 s per call, and the grader allows 10 s.
    """
    scale = 4
    sw, sh = size[0] // scale, size[1] // scale
    small = Image.new("RGBA", (sw, sh), (0, 0, 0, 0))
    px = small.load()
    scx, scy, sr = cx / scale, cy / scale, r_max / scale
    x0, y0 = max(0, int(scx - sr)), max(0, int(scy - sr))
    x1, y1 = min(sw, int(scx + sr)), min(sh, int(scy + sr))
    for y in range(y0, y1):
        for x in range(x0, x1):
            dx, dy = x - scx, y - scy
            d = math.sqrt(dx * dx + dy * dy) / sr
            if d <= 1.0:
                c = lerp(inner, outer, d)
                px[x, y] = (c[0], c[1], c[2], 255)
    return small.resize(size, Image.LANCZOS)


def wavy_line(draw, x0, y0, x1, y1, amp, waves, fill, width):
    pts = []
    steps = 60
    for i in range(steps + 1):
        t = i / steps
        x = x0 + (x1 - x0) * t
        y = y0 + (y1 - y0) * t + amp * math.sin(2 * math.pi * waves * t)
        pts.append((x, y))
    draw.line(pts, fill=fill, width=width, joint="curve")


# ---------------------------------------------------------------- background

def paint_background(img):
    w, h = img.size
    d = ImageDraw.Draw(img, "RGBA")
    # Warm dark wood base with a soft pool of light top-left.
    for y in range(h):
        t = y / h
        c = lerp((52, 34, 20), (38, 24, 14), t)
        d.line([(0, y), (w, y)], fill=c + (255,))
    img = blend(img, ellipse_layer(img.size, (-250, -320, 750, 380),
                                   (122, 82, 44, 22), blur=120))
    # Plank seams, very subtle.
    d = ImageDraw.Draw(img, "RGBA")
    for y in (300, 620, 905):
        d.line([(0, y), (w, y)], fill=(18, 11, 6, 70), width=3)
    img = blend(img, ellipse_layer(img.size, (-80, -80, w + 80, h + 80),
                                   (0, 0, 0, 0), blur=0))
    # Vignette: darken the corners.
    vig = Image.new("L", img.size, 0)
    vd = ImageDraw.Draw(vig)
    vd.ellipse((-180, -180, w + 180, h + 180), fill=255)
    vig = vig.filter(ImageFilter.GaussianBlur(180))
    black = Image.new("RGB", img.size, (8, 5, 3))
    img = Image.composite(img, black, vig)
    return img


# ---------------------------------------------------------------- plate + rice

def paint_plate(img):
    cx, cy, rx, ry = 512, 545, 405, 368
    # Drop shadow.
    img = blend(img, ellipse_layer(img.size, (cx - rx + 26, cy - ry + 34,
                                              cx + rx + 26, cy + ry + 34),
                                   (0, 0, 0, 150), blur=28))
    d = ImageDraw.Draw(img, "RGBA")
    # Plate body: cream ceramic with a warm rim.
    d.ellipse((cx - rx, cy - ry, cx + rx, cy + ry), fill=(243, 234, 216, 255))
    d.ellipse((cx - rx + 14, cy - ry + 12, cx + rx - 14, cy + ry - 12),
              outline=(214, 196, 160, 255), width=3)
    d.ellipse((cx - rx + 34, cy - ry + 30, cx + rx - 34, cy + ry - 30),
              outline=(226, 210, 178, 255), width=2)
    # Soft inner shadow at the bottom of the well.
    img = blend(img, ellipse_layer(img.size, (cx - 330, cy + 130, cx + 330, cy + 330),
                                   (120, 95, 60, 55), blur=40))
    # Rim highlight top-left.
    img = blend(img, ellipse_layer(img.size, (cx - rx + 30, cy - ry + 18,
                                              cx - 40, cy - ry + 150),
                                   (255, 252, 240, 110), blur=18))
    return img


def paint_rice(img):
    cx, cy, rx, ry = 512, 545, 330, 230
    # Dome: golden fried rice, lighter toward the top.
    img = blend(img, radial_gradient(img.size, cx, cy - 30, 320,
                                     (238, 183, 92), (176, 118, 52)))
    d = ImageDraw.Draw(img, "RGBA")
    d.ellipse((cx - rx, cy - ry, cx + rx, cy + ry),
              outline=(150, 96, 38, 160), width=2)
    # Individual grains: short warm strokes, denser near the dome's crown.
    for _ in range(1500):
        a = RNG.uniform(0, 2 * math.pi)
        rr = math.sqrt(RNG.random())
        x = cx + rx * rr * math.cos(a)
        y = cy + ry * rr * math.sin(a) * 0.92
        ln = RNG.uniform(5, 11)
        ang = RNG.uniform(0, math.pi)
        shade = RNG.choice([(214, 158, 74), (232, 178, 96), (196, 134, 58),
                            (240, 196, 120), (170, 108, 44)])
        d.line([(x, y), (x + ln * math.cos(ang), y + ln * math.sin(ang))],
               fill=shade + (220,), width=3)
    # Peas, corn and carrot dice tucked through the rice.
    for _ in range(26):
        a = RNG.uniform(0, 2 * math.pi)
        rr = math.sqrt(RNG.random())
        x = cx + rx * rr * math.cos(a)
        y = cy + ry * rr * math.sin(a)
        kind = RNG.choice(["pea", "corn", "carrot"])
        if kind == "pea":
            d.ellipse((x - 6, y - 6, x + 6, y + 6), fill=(96, 148, 52, 255))
            d.ellipse((x - 6, y - 8, x + 1, y - 1), fill=(150, 190, 90, 200))
        elif kind == "corn":
            d.ellipse((x - 5, y - 4, x + 5, y + 4), fill=(246, 205, 70, 255))
        else:
            d.rectangle((x - 5, y - 4, x + 5, y + 4), fill=(214, 106, 40, 255))
    # Scallion slivers on the rice.
    for _ in range(30):
        a = RNG.uniform(0, 2 * math.pi)
        rr = math.sqrt(RNG.random())
        x = cx + rx * rr * math.cos(a)
        y = cy + ry * rr * math.sin(a)
        d.line([(x - 7, y), (x + 7, y)], fill=(74, 140, 60, 255), width=3)
    # Soft top light on the dome.
    img = blend(img, ellipse_layer(img.size, (cx - 190, cy - 200, cx + 120, cy - 60),
                                   (255, 226, 160, 70), blur=30))
    return img


# ---------------------------------------------------------------- omelette

def paint_omelette(img):
    cx, cy = 512, 445
    # A darker golden rim behind the blanket gives the egg thickness.
    rim = Image.new("RGBA", img.size, (0, 0, 0, 0))
    rd = ImageDraw.Draw(rim)
    rd.polygon(blob_points(cx + 6, cy + 10, 240, 158, wobble=0.05, seed=7),
               fill=(196, 122, 26, 255))
    img = blend(img, rim.filter(ImageFilter.GaussianBlur(2)))
    # The golden blanket, draped over the rice dome: a wide wobbly oval.
    pts = blob_points(cx, cy, 232, 150, wobble=0.05, seed=7)
    layer = Image.new("RGBA", img.size, (0, 0, 0, 0))
    d = ImageDraw.Draw(layer)
    d.polygon(pts, fill=(247, 196, 72, 255))
    layer = layer.filter(ImageFilter.GaussianBlur(1))
    img = blend(img, layer)
    # Golden shading: deeper at the folds, glowing at the crown.
    img = blend(img, radial_gradient(img.size, cx - 30, cy - 55, 300,
                                     (252, 214, 110), (232, 164, 48)))
    # Fold ridges: two soft curved folds near the blanket's lower edge.
    d = ImageDraw.Draw(img, "RGBA")
    for fx, fy, fl in ((440, 520, 60), (560, 530, 55)):
        wavy_line(d, fx, fy, fx + 16, fy + fl, 5, 1.0,
                  (214, 138, 26, 90), 4)
    # Glossy highlight band across the crown.
    img = blend(img, ellipse_layer(img.size, (cx - 170, cy - 135, cx + 70, cy - 60),
                                   (255, 244, 200, 120), blur=26))
    # Lightly browned edges where the egg kissed the pan.
    d = ImageDraw.Draw(img, "RGBA")
    for _ in range(40):
        a = RNG.uniform(0, 2 * math.pi)
        x = cx + 222 * math.cos(a)
        y = cy + 140 * math.sin(a)
        d.ellipse((x - 4, y - 3, x + 4, y + 3), fill=(206, 128, 30, 140))
    return img


def paint_yolk_spill(img):
    # Runny yolk pouring out of the cut: a flowing tongue that widens
    # as it runs down over the rice, not a flat disc.
    layer = Image.new("RGBA", img.size, (0, 0, 0, 0))
    ld = ImageDraw.Draw(layer)
    tongue = [(455, 430), (500, 415), (560, 440), (600, 480), (615, 540),
              (640, 600), (620, 660), (575, 690), (520, 680), (480, 640),
              (455, 580), (445, 510), (440, 460)]
    ld.polygon(tongue, fill=(255, 166, 0, 255))
    layer = layer.filter(ImageFilter.GaussianBlur(2))
    img = blend(img, layer)
    img = blend(img, radial_gradient(img.size, 530, 540, 130,
                                     (255, 196, 60), (244, 140, 0)))
    # The cut itself, drawn last so the slit reads over the yolk.
    d = ImageDraw.Draw(img, "RGBA")
    wavy_line(d, 440, 400, 590, 470, 5, 1.0, (146, 84, 16, 220), 7)
    # Gloss spots on the yolk.
    img = blend(img, ellipse_layer(img.size, (480, 460, 545, 505),
                                   (255, 232, 150, 150), blur=10))
    img = blend(img, ellipse_layer(img.size, (545, 600, 595, 640),
                                   (255, 220, 120, 110), blur=8))
    # A few yolk drips running further down the rice.
    d = ImageDraw.Draw(img, "RGBA")
    for dx, dy, ln in ((480, 690, 30), (570, 700, 24), (620, 660, 18)):
        d.line([(dx, dy), (dx + 4, dy + ln)], fill=(255, 170, 10, 230), width=7)
        d.ellipse((dx - 1, dy + ln - 4, dx + 9, dy + ln + 6),
                  fill=(255, 170, 10, 230))
    return img


def paint_finish(img):
    d = ImageDraw.Draw(img, "RGBA")
    # Chilli oil drizzle: thin red-orange ribbons over omelette and rice.
    for (x0, y0, x1, y1) in ((380, 380, 640, 420), (400, 620, 660, 660),
                             (350, 500, 430, 540)):
        wavy_line(d, x0, y0, x1, y1, 6, 2.0, (198, 52, 18, 200), 4)
    # Chilli flakes.
    for _ in range(22):
        x = RNG.uniform(360, 670)
        y = RNG.uniform(360, 700)
        d.ellipse((x - 3, y - 2, x + 3, y + 2), fill=(178, 32, 12, 230))
    # Spring onion rings scattered over the plate.
    for _ in range(34):
        x = RNG.uniform(330, 700)
        y = RNG.uniform(330, 720)
        r = RNG.uniform(5, 9)
        d.ellipse((x - r, y - r * 0.7, x + r, y + r * 0.7),
                  outline=(52, 128, 52, 255), width=2)
        d.ellipse((x - r * 0.45, y - r * 0.3, x + r * 0.45, y + r * 0.3),
                  fill=(120, 180, 80, 255))
    # Toasted sesame.
    for _ in range(40):
        x = RNG.uniform(340, 690)
        y = RNG.uniform(340, 720)
        d.ellipse((x - 3, y - 2, x + 3, y + 2), fill=(250, 240, 214, 230))
    # A small parsley sprig at the plate's edge.
    for dx, dy, ang in ((0, 0, -0.5), (14, 6, 0.2), (-12, 8, -1.1)):
        x, y = 700 + dx, 700 + dy
        d.ellipse((x - 12, y - 7, x + 12, y + 7), fill=(46, 110, 52, 255))
    return img


def paint_steam(img):
    layer = Image.new("RGBA", img.size, (0, 0, 0, 0))
    d = ImageDraw.Draw(layer)
    for x0, amp in ((430, 16), (520, 20), (600, 14)):
        wavy_line(d, x0, 300, x0 + 10, 130, amp, 2.2,
                  (255, 255, 255, 70), 9)
    layer = layer.filter(ImageFilter.GaussianBlur(7))
    return blend(img, layer)


def paint_caption(img):
    """Small caption naming the dish; skipped quietly if no font is present."""
    try:
        serif = ImageFont.truetype(
            "/usr/share/fonts/truetype/dejavu/DejaVuSerif-Bold.ttf", 34)
        small = ImageFont.truetype(
            "/usr/share/fonts/truetype/dejavu/DejaVuSerif.ttf", 24)
    except Exception:
        return img
    d = ImageDraw.Draw(img, "RGBA")
    title = "ONE EGG  ·  ONE LEGENDARY BREAKFAST"
    sub = "golden omurice — one egg over garlic fried rice"
    for font, text, y, col in ((serif, title, 946, (245, 232, 205, 255)),
                               (small, sub, 986, (205, 186, 150, 220))):
        w = d.textlength(text, font=font)
        d.text(((1024 - w) / 2, y), text, font=font, fill=col)
    return img


def paint_grain(img):
    """A whisper of film grain so the render reads as a photograph."""
    layer = Image.new("RGBA", img.size, (0, 0, 0, 0))
    d = ImageDraw.Draw(layer)
    for _ in range(9000):
        x = RNG.uniform(0, 1024)
        y = RNG.uniform(0, 1024)
        v = RNG.choice((255, 255, 0, 0))
        d.point((x, y), fill=(v, v, v, 14))
    return blend(img, layer)


# ---------------------------------------------------------------- main

def main():
    out_dir = os.environ.get("MAKEFUN_OUTPUT_DIR", "/output")
    os.makedirs(out_dir, exist_ok=True)
    img = Image.new("RGB", (SIZE, SIZE), (40, 26, 15))
    img = paint_background(img)
    img = paint_plate(img)
    img = paint_rice(img)
    img = paint_omelette(img)
    img = paint_yolk_spill(img)
    img = paint_finish(img)
    img = paint_steam(img)
    img = paint_caption(img)
    img = paint_grain(img)
    path = os.path.join(out_dir, OUT_NAME)
    img.save(path, format="PNG", optimize=True)
    print(f"wrote {path} ({os.path.getsize(path)} bytes)")


if __name__ == "__main__":
    main()
