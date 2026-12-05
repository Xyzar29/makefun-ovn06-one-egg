#!/usr/bin/env python3
"""One Egg, One Legendary Breakfast.

A program that paints a photorealistic-style top-down breakfast plate with
the Python STANDARD LIBRARY only (no third-party packages, no network,
no assets):

    golden omurice -- one egg folded into a glossy blanket, cut open so the
    yolk spills over a dome of garlic fried rice, finished with chilli oil,
    spring onion and sesame. One egg, stretched over a whole legendary plate.

Writes /output/entry.png (or $MAKEFUN_OUTPUT_DIR/entry.png), 1024x1024 PNG.

Implementation notes (stdlib port of the Pillow original):
  * the canvas is one RGB bytearray; shapes are scanline fills (slice
    assignment, C speed) or short per-pixel blends for translucent spans;
  * soft glows/shadows are rasterised into a small alpha plane, box-blurred
    there (two separable passes), then composited back at full resolution;
  * radial gradients are concentric opaque ellipses with lerped colours;
  * the caption is set in a small 5x7 bitmap font authored for this file;
  * the PNG is encoded by hand with zlib (filter 0, Sub filter fallback).
"""

import math
import os
import random
import struct
import zlib

SIZE = 1024
OUT_NAME = "entry.png"
RNG = random.Random(20261206)


# ---------------------------------------------------------------- helpers

def lerp(a, b, t):
    return tuple(int(a[i] + (b[i] - a[i]) * t) for i in range(3))


def blob_points(cx, cy, rx, ry, wobble=0.06, n=48, seed=1):
    """Smooth wobbly ellipse outline points (deterministic)."""
    r = random.Random(seed)
    pts = []
    for i in range(n):
        a = 2 * math.pi * i / n
        w = 1 + r.uniform(-wobble, wobble)
        pts.append((cx + rx * w * math.cos(a), cy + ry * w * math.sin(a)))
    return pts


def wavy_points(x0, y0, x1, y1, amp, waves, steps=60):
    pts = []
    for i in range(steps + 1):
        t = i / steps
        x = x0 + (x1 - x0) * t
        y = y0 + (y1 - y0) * t + amp * math.sin(2 * math.pi * waves * t)
        pts.append((x, y))
    return pts


# ---------------------------------------------------------------- canvas

def fill_row(buf, y, x0, x1, r, g, b):
    """Opaque horizontal span (clipped)."""
    if y < 0 or y >= SIZE:
        return
    if x0 < 0:
        x0 = 0
    if x1 >= SIZE:
        x1 = SIZE - 1
    if x0 > x1:
        return
    n = x1 - x0 + 1
    buf[(y * SIZE + x0) * 3:(y * SIZE + x1 + 1) * 3] = bytes((r, g, b)) * n


def blend_row(buf, y, x0, x1, r, g, b, a):
    """Source-over a translucent horizontal span (clipped)."""
    if a <= 0:
        return
    if a >= 255:
        fill_row(buf, y, x0, x1, r, g, b)
        return
    if y < 0 or y >= SIZE:
        return
    if x0 < 0:
        x0 = 0
    if x1 >= SIZE:
        x1 = SIZE - 1
    if x0 > x1:
        return
    ia = 255 - a
    aa = a + 1
    o = (y * SIZE + x0) * 3
    for _ in range(x1 - x0 + 1):
        buf[o] = (r * aa + buf[o] * ia) >> 8
        buf[o + 1] = (g * aa + buf[o + 1] * ia) >> 8
        buf[o + 2] = (b * aa + buf[o + 2] * ia) >> 8
        o += 3


def fill_ellipse(buf, cx, cy, rx, ry, color, alpha=255):
    """Filled ellipse; opaque spans use slice assignment.

    Radii are widened by half a pixel: PIL's ellipse box is inclusive,
    so a box of width 2*rx spans 2*rx+1 pixels and its ellipse reaches
    half a pixel further than the analytic one.
    """
    r, g, b = color
    if rx <= 0 or ry <= 0:
        return
    rx += 0.5
    ry += 0.5
    y0 = max(0, int(math.floor(cy - ry)))
    y1 = min(SIZE - 1, int(math.ceil(cy + ry)))
    for y in range(y0, y1 + 1):
        t = (y - cy) / ry
        if abs(t) >= 1.0:
            continue
        dx = rx * math.sqrt(1.0 - t * t)
        x0 = int(math.ceil(cx - dx))
        x1 = int(math.floor(cx + dx))
        if alpha >= 255:
            fill_row(buf, y, x0, x1, r, g, b)
        else:
            blend_row(buf, y, x0, x1, r, g, b, alpha)


def ellipse_outline(buf, cx, cy, rx, ry, color, width, alpha=255):
    """Ellipse ring of the given width (drawn inside the outer edge)."""
    r, g, b = color
    rx += 0.5
    ry += 0.5
    irx = max(0.5, rx - width)
    iry = max(0.5, ry - width)
    y0 = max(0, int(math.floor(cy - ry)))
    y1 = min(SIZE - 1, int(math.ceil(cy + ry)))
    for y in range(y0, y1 + 1):
        t = (y - cy) / ry
        if abs(t) >= 1.0:
            continue
        dx = rx * math.sqrt(1.0 - t * t)
        ox0 = int(math.ceil(cx - dx))
        ox1 = int(math.floor(cx + dx))
        ti = (y - cy) / iry
        if abs(ti) < 1.0:
            dix = irx * math.sqrt(1.0 - ti * ti)
            ix0 = int(math.ceil(cx - dix))
            ix1 = int(math.floor(cx + dix))
            if alpha >= 255:
                fill_row(buf, y, ox0, ix0 - 1, r, g, b)
                fill_row(buf, y, ix1 + 1, ox1, r, g, b)
            else:
                blend_row(buf, y, ox0, ix0 - 1, r, g, b, alpha)
                blend_row(buf, y, ix1 + 1, ox1, r, g, b, alpha)
        else:
            if alpha >= 255:
                fill_row(buf, y, ox0, ox1, r, g, b)
            else:
                blend_row(buf, y, ox0, ox1, r, g, b, alpha)


def fill_polygon(buf, pts, color, alpha=255):
    """Scanline-filled polygon (float vertices, even-odd spans)."""
    r, g, b = color
    ys = [p[1] for p in pts]
    y0 = max(0, int(math.floor(min(ys))))
    y1 = min(SIZE - 1, int(math.ceil(max(ys))))
    n = len(pts)
    for y in range(y0, y1 + 1):
        xs = []
        for i in range(n):
            x1, y1p = pts[i]
            x2, y2p = pts[(i + 1) % n]
            if (y1p <= y < y2p) or (y2p <= y < y1p):
                xs.append(x1 + (y - y1p) * (x2 - x1) / (y2p - y1p))
        xs.sort()
        for k in range(0, len(xs) - 1, 2):
            x0 = int(math.ceil(xs[k]))
            x1 = int(math.floor(xs[k + 1]))
            if alpha >= 255:
                fill_row(buf, y, x0, x1, r, g, b)
            else:
                blend_row(buf, y, x0, x1, r, g, b, alpha)


def thick_polyline(buf, pts, width, color, alpha=255):
    """Polyline drawn as stamped discs (round caps and joins).

    The stamp radius is width/2 less half a pixel, because fill_ellipse
    widens radii by half a pixel (PIL ellipse-box semantics).
    """
    rad = width / 2.0 - 0.5
    step = max(1.0, width / 3.0)
    for i in range(len(pts) - 1):
        x1, y1 = pts[i]
        x2, y2 = pts[i + 1]
        seg = math.hypot(x2 - x1, y2 - y1)
        nsteps = max(1, int(seg / step))
        for s in range(nsteps + 1):
            t = s / nsteps
            fill_ellipse(buf, x1 + (x2 - x1) * t, y1 + (y2 - y1) * t,
                         rad, rad, color, alpha)


def radial_disc(buf, cx, cy, r_max, inner, outer, rings=40):
    """Opaque radial gradient disc as concentric lerped ellipses.

    The edge is softened the way the original's LANCZOS-upscaled
    quarter-resolution layer is: resampling RGBA bands independently
    dilutes the colour toward black as the mask fades, so over a ~10 px
    transition the composite is colour*g^2 + dst*(1-g), where dst is
    the canvas underneath the disc (snapshotted first).
    """
    edge = 5.0
    ro = r_max + edge
    ri = r_max - edge
    # Snapshot the pre-disc background inside the edge band.
    band = []
    y0 = max(0, int(math.floor(cy - ro)))
    y1 = min(SIZE - 1, int(math.ceil(cy + ro)))
    for y in range(y0, y1 + 1):
        dy = y - cy
        rem_o = ro * ro - dy * dy
        if rem_o <= 0:
            continue
        xo = math.sqrt(rem_o)
        rem_i = ri * ri - dy * dy
        xi = math.sqrt(rem_i) if rem_i > 0 else 0.0
        for xa, xb in ((int(math.ceil(cx - xo)), int(math.floor(cx - xi))),
                       (int(math.ceil(cx + xi)), int(math.floor(cx + xo)))):
            if xa < 0:
                xa = 0
            if xb >= SIZE:
                xb = SIZE - 1
            for x in range(xa, xb + 1):
                o = (y * SIZE + x) * 3
                band.append((o, buf[o], buf[o + 1], buf[o + 2],
                             math.sqrt((x - cx) * (x - cx) + dy * dy)))
    for k in range(rings, 0, -1):
        f = k / rings
        fill_ellipse(buf, cx, cy, r_max * f, r_max * f,
                     lerp(inner, outer, f), 255)
    fill_ellipse(buf, cx, cy, max(1.0, r_max / rings),
                 max(1.0, r_max / rings), inner, 255)
    # Soft edge band: linear ramp of g over [r_max-edge, r_max+edge].
    for (o, dr, dg, db, d) in band:
        g = (ro - d) / (2.0 * edge)
        if g <= 0.0:
            continue
        if g > 1.0:
            g = 1.0
        f = d / r_max
        if f > 1.0:
            f = 1.0
        c = lerp(inner, outer, f)
        g255 = int(g * 255)
        buf[o] = (c[0] * g255 * g255 + dr * (255 - g255) * 255) // 65025
        buf[o + 1] = (c[1] * g255 * g255 + dg * (255 - g255) * 255) // 65025
        buf[o + 2] = (c[2] * g255 * g255 + db * (255 - g255) * 255) // 65025


# ---------------------------------------------------------------- bitmap font

# 5x7 glyphs, one string per row, '1' = ink. Authored for this entry.
FONT = {}
for _ch, _rows in {
    "A": ("01110", "10001", "10001", "11111", "10001", "10001", "10001"),
    "B": ("11110", "10001", "10001", "11110", "10001", "10001", "11110"),
    "C": ("01110", "10001", "10000", "10000", "10000", "10001", "01110"),
    "D": ("11110", "10001", "10001", "10001", "10001", "10001", "11110"),
    "E": ("11111", "10000", "10000", "11110", "10000", "10000", "11111"),
    "F": ("11111", "10000", "10000", "11110", "10000", "10000", "10000"),
    "G": ("01110", "10001", "10000", "10111", "10001", "10001", "01111"),
    "H": ("10001", "10001", "10001", "11111", "10001", "10001", "10001"),
    "I": ("01110", "00100", "00100", "00100", "00100", "00100", "01110"),
    "J": ("00111", "00010", "00010", "00010", "00010", "10010", "01100"),
    "K": ("10001", "10010", "10100", "11000", "10100", "10010", "10001"),
    "L": ("10000", "10000", "10000", "10000", "10000", "10000", "11111"),
    "M": ("10001", "11011", "10101", "10101", "10001", "10001", "10001"),
    "N": ("10001", "11001", "10101", "10011", "10001", "10001", "10001"),
    "O": ("01110", "10001", "10001", "10001", "10001", "10001", "01110"),
    "P": ("11110", "10001", "10001", "11110", "10000", "10000", "10000"),
    "Q": ("01110", "10001", "10001", "10001", "10101", "10010", "01101"),
    "R": ("11110", "10001", "10001", "11110", "10100", "10010", "10001"),
    "S": ("01111", "10000", "10000", "01110", "00001", "00001", "11110"),
    "T": ("11111", "00100", "00100", "00100", "00100", "00100", "00100"),
    "U": ("10001", "10001", "10001", "10001", "10001", "10001", "01110"),
    "V": ("10001", "10001", "10001", "10001", "10001", "01010", "00100"),
    "W": ("10001", "10001", "10001", "10101", "10101", "11011", "10001"),
    "X": ("10001", "10001", "01010", "00100", "01010", "10001", "10001"),
    "Y": ("10001", "10001", "01010", "00100", "00100", "00100", "00100"),
    "Z": ("11111", "00001", "00010", "00100", "01000", "10000", "11111"),
    "a": ("00000", "00000", "01110", "00001", "01111", "10001", "01111"),
    "b": ("10000", "10000", "10110", "11001", "10001", "10001", "11110"),
    "c": ("00000", "00000", "01110", "10001", "10000", "10001", "01110"),
    "d": ("00001", "00001", "01101", "10011", "10001", "10001", "01111"),
    "e": ("00000", "00000", "01110", "10001", "11111", "10000", "01110"),
    "f": ("00110", "01001", "01000", "11110", "01000", "01000", "01000"),
    "g": ("00000", "01111", "10001", "10001", "01111", "00001", "01110"),
    "h": ("10000", "10000", "10110", "11001", "10001", "10001", "10001"),
    "i": ("00100", "00000", "01100", "00100", "00100", "00100", "01110"),
    "j": ("00010", "00000", "00110", "00010", "00010", "00010", "01100"),
    "k": ("10000", "10000", "10010", "10100", "11000", "10100", "10010"),
    "l": ("01100", "00100", "00100", "00100", "00100", "00100", "01110"),
    "m": ("00000", "00000", "11010", "10101", "10101", "10101", "10101"),
    "n": ("00000", "00000", "10110", "11001", "10001", "10001", "10001"),
    "o": ("00000", "00000", "01110", "10001", "10001", "10001", "01110"),
    "p": ("00000", "00000", "10110", "11001", "10001", "11110", "10000"),
    "q": ("00000", "00000", "01101", "10011", "10001", "01111", "00001"),
    "r": ("00000", "00000", "10110", "11001", "10000", "10000", "10000"),
    "s": ("00000", "00000", "01111", "10000", "01110", "00001", "11110"),
    "t": ("01000", "01000", "11100", "01000", "01000", "01000", "00110"),
    "u": ("00000", "00000", "10001", "10001", "10001", "10011", "01101"),
    "v": ("00000", "00000", "10001", "10001", "10001", "01010", "00100"),
    "w": ("00000", "00000", "10001", "10101", "10101", "10101", "01010"),
    "x": ("00000", "00000", "10001", "01010", "00100", "01010", "10001"),
    "y": ("00000", "00000", "10001", "10001", "01111", "00001", "01110"),
    "z": ("00000", "00000", "11111", "00010", "00100", "01000", "11111"),
    "0": ("01110", "10001", "10011", "10101", "11001", "10001", "01110"),
    "1": ("00100", "01100", "00100", "00100", "00100", "00100", "01110"),
    "2": ("01110", "10001", "00001", "00110", "01000", "10000", "11111"),
    "3": ("11110", "00001", "00001", "01110", "00001", "00001", "11110"),
    "4": ("00010", "00110", "01010", "10010", "11111", "00010", "00010"),
    "5": ("11111", "10000", "11110", "00001", "00001", "10001", "01110"),
    "6": ("01110", "10000", "10000", "11110", "10001", "10001", "01110"),
    "7": ("11111", "00001", "00010", "00100", "01000", "01000", "01000"),
    "8": ("01110", "10001", "10001", "01110", "10001", "10001", "01110"),
    "9": ("01110", "10001", "10001", "01111", "00001", "00001", "01110"),
    " ": ("00000", "00000", "00000", "00000", "00000", "00000", "00000"),
    ".": ("00000", "00000", "00000", "00000", "00000", "01100", "01100"),
    ",": ("00000", "00000", "00000", "00000", "01100", "00100", "01000"),
    "-": ("00000", "00000", "00000", "01110", "00000", "00000", "00000"),
    "\u2014": ("00000", "00000", "00000", "11111", "00000", "00000", "00000"),
    "\u00b7": ("00000", "00000", "01100", "01100", "00000", "00000", "00000"),
    "'": ("00100", "00100", "01000", "00000", "00000", "00000", "00000"),
    ":": ("00000", "01100", "01100", "00000", "01100", "01100", "00000"),
    "/": ("00001", "00010", "00010", "00100", "01000", "01000", "10000"),
    "!": ("00100", "00100", "00100", "00100", "00100", "00000", "00100"),
    "?": ("01110", "10001", "00001", "00110", "00100", "00000", "00100"),
}.items():
    FONT[_ch] = _rows


def draw_text(buf, text, cx, y, scale, color, alpha=255):
    """Centred bitmap caption; glyph advance is 6*scale, 5*scale ink."""
    r, g, b = color
    adv = 6 * scale
    width = len(text) * adv - scale
    x = cx - width // 2
    for ch in text:
        glyph = FONT.get(ch)
        if glyph is not None:
            for ry, row in enumerate(glyph):
                yy = y + ry * scale
                for rx in range(5):
                    if row[rx] == "1":
                        xx = x + rx * scale
                        for dy in range(scale):
                            if alpha >= 255:
                                fill_row(buf, yy + dy, xx, xx + scale - 1,
                                         r, g, b)
                            else:
                                blend_row(buf, yy + dy, xx, xx + scale - 1,
                                          r, g, b, alpha)
        x += adv


# ---------------------------------------------------------------- soft shapes

def _blur_plane(a, w, h, r, passes=3):
    """Separable box blur on a flat int plane (clamped edges).

    Three passes approximate a Gaussian with sigma ~= r (matching
    PIL's GaussianBlur, whose sigma is about its radius argument).
    """
    for _ in range(passes):
        b = [0] * (w * h)
        for y in range(h):
            row = y * w
            pref = [0] * (w + 1)
            ssum = 0
            for x in range(w):
                ssum += a[row + x]
                pref[x + 1] = ssum
            for x in range(w):
                lo = x - r if x - r > 0 else 0
                hi = x + r + 1 if x + r + 1 < w else w
                b[row + x] = (pref[hi] - pref[lo]) // (hi - lo)
        c = [0] * (w * h)
        for x in range(w):
            pref = [0] * (h + 1)
            ssum = 0
            for y in range(h):
                ssum += b[y * w + x]
                pref[y + 1] = ssum
            for y in range(h):
                lo = y - r if y - r > 0 else 0
                hi = y + r + 1 if y + r + 1 < h else h
                c[y * w + x] = (pref[hi] - pref[lo]) // (hi - lo)
        a = c
    return a


def _composite_plane(buf, plane, sw, sh, ox, oy, s, color, alpha0):
    """Composite a small alpha plane onto the canvas, nearest-upscaled.

    PIL blurs RGBA bands independently, so where a blurred mask fades the
    source RGB is diluted toward black: the effective colour at a plane
    value a is colour * a / alpha0, composited at alpha a.
    """
    r, g, b = color
    for sy in range(sh):
        y0 = oy + sy * s
        if y0 >= SIZE:
            break
        y1 = min(SIZE, y0 + s)
        prow = sy * sw
        for sx in range(sw):
            a = plane[prow + sx]
            if a == 0:
                continue
            er = r * a // alpha0
            eg = g * a // alpha0
            eb = b * a // alpha0
            x0 = ox + sx * s
            if x0 >= SIZE:
                break
            x1 = min(SIZE, x0 + s) - 1
            for y in range(y0, y1):
                blend_row(buf, y, x0, x1, er, eg, eb, a)


def _plane_disc(plane, sw, sh, cx, cy, rad, alpha):
    """Stamp a disc into an alpha plane (max, so overlaps don't double)."""
    if rad <= 0:
        return
    y0 = max(0, int(math.floor(cy - rad)))
    y1 = min(sh - 1, int(math.ceil(cy + rad)))
    for y in range(y0, y1 + 1):
        t = (y - cy) / rad
        if abs(t) >= 1.0:
            continue
        dx = rad * math.sqrt(1.0 - t * t)
        x0 = max(0, int(math.ceil(cx - dx)))
        x1 = min(sw - 1, int(math.floor(cx + dx)))
        row = y * sw
        for x in range(x0, x1 + 1):
            if alpha > plane[row + x]:
                plane[row + x] = alpha


def soft_ellipse(buf, box, color, alpha, blur):
    """A solid ellipse, blurred, composited over the canvas."""
    x0, y0, x1, y1 = box
    cx = (x0 + x1) / 2.0
    cy = (y0 + y1) / 2.0
    rx = (x1 - x0) / 2.0
    ry = (y1 - y0) / 2.0
    s = 2 if blur <= 10 else min(12, max(2, blur // 5))
    pad = blur + 6
    ox0 = max(0, int(x0 - pad))
    oy0 = max(0, int(y0 - pad))
    ox1 = min(SIZE - 1, int(x1 + pad))
    oy1 = min(SIZE - 1, int(y1 + pad))
    sw = (ox1 - ox0) // s + 1
    sh = (oy1 - oy0) // s + 1
    plane = [0] * (sw * sh)
    for sy in range(sh):
        yy = oy0 + sy * s
        t = (yy - cy) / ry
        if abs(t) >= 1.0:
            continue
        dx = rx * math.sqrt(1.0 - t * t)
        sx0 = max(0, int(math.ceil((cx - dx - ox0) / s)))
        sx1 = min(sw - 1, int(math.floor((cx + dx - ox0) / s)))
        row = sy * sw
        for sx in range(sx0, sx1 + 1):
            plane[row + sx] = alpha
    rb = max(1, blur // s)
    plane = _blur_plane(plane, sw, sh, rb)
    _composite_plane(buf, plane, sw, sh, ox0, oy0, s, color, alpha)


def soft_polyline(buf, pts, width, color, alpha, blur):
    """A thick polyline, blurred, composited over the canvas."""
    s = 2 if blur <= 10 else min(12, max(2, blur // 5))
    pad = blur + 6
    xs = [p[0] for p in pts]
    ys = [p[1] for p in pts]
    ox0 = max(0, int(min(xs) - width - pad))
    oy0 = max(0, int(min(ys) - width - pad))
    ox1 = min(SIZE - 1, int(max(xs) + width + pad))
    oy1 = min(SIZE - 1, int(max(ys) + width + pad))
    sw = (ox1 - ox0) // s + 1
    sh = (oy1 - oy0) // s + 1
    plane = [0] * (sw * sh)
    rad = width / 2.0 / s
    step = max(0.75, width / 3.0 / s)
    for i in range(len(pts) - 1):
        x1, y1 = pts[i]
        x2, y2 = pts[i + 1]
        seg = math.hypot(x2 - x1, y2 - y1) / s
        nsteps = max(1, int(seg / step))
        for k in range(nsteps + 1):
            t = k / nsteps
            _plane_disc(plane, sw, sh,
                        (x1 + (x2 - x1) * t - ox0) / s,
                        (y1 + (y2 - y1) * t - oy0) / s,
                        rad, alpha)
    rb = max(1, blur // s)
    plane = _blur_plane(plane, sw, sh, rb)
    _composite_plane(buf, plane, sw, sh, ox0, oy0, s, color, alpha)


def apply_vignette(buf):
    """Darken the corners: a blurred-ellipse mask, black composite.

    The mask is the ellipse indicator blurred the way PIL blurs it
    (separable blur, sigma ~= radius, edge-replicated), computed at
    quarter resolution with three box-blur passes, then applied as
    out = src*mask + (8,5,3)*(1-mask).
    """
    S = 4
    W = SIZE // S
    plane = [0] * (W * W)
    for sy in range(W):
        y = sy * S + S / 2.0
        for sx in range(W):
            x = sx * S + S / 2.0
            if (x - 512) * (x - 512) + (y - 512) * (y - 512) <= 692.0 * 692.0:
                plane[sy * W + sx] = 255
    b = 32  # six box passes at quarter resolution (best fit to PIL's mask)
    # Replicate-pad by b on every side so the blur sees PIL-style edges.
    PW = W + 2 * b
    PH = W + 2 * b
    pad = [0] * (PW * PH)
    for y in range(PH):
        sy = min(W - 1, max(0, y - b))
        srow = sy * W
        prow = y * PW
        for x in range(PW):
            sx = min(W - 1, max(0, x - b))
            pad[prow + x] = plane[srow + sx]
    pad = _blur_plane(pad, PW, PH, b, passes=6)
    for y in range(SIZE):
        mrow = (y // S + b) * PW + b
        base = y * SIZE * 3
        for bx in range(W):
            mi = pad[mrow + bx]
            if mi >= 255:
                continue
            inv = 255 - mi
            o = base + bx * 12
            for _ in range(4):
                buf[o] = (buf[o] * mi + 8 * inv) >> 8
                buf[o + 1] = (buf[o + 1] * mi + 5 * inv) >> 8
                buf[o + 2] = (buf[o + 2] * mi + 3 * inv) >> 8
                o += 3


# ---------------------------------------------------------------- PNG encoder

def _png_chunk(typ, payload):
    return (struct.pack(">I", len(payload)) + typ + payload +
            struct.pack(">I", zlib.crc32(typ + payload) & 0xFFFFFFFF))


def write_png(path, buf, w, h):
    """Write an RGB buffer as a 1024x1024 PNG (filter 0, Sub fallback)."""
    stride = w * 3
    ihdr = struct.pack(">IIBBBBB", w, h, 8, 2, 0, 0, 0)

    def encode(filter_type):
        out = bytearray()
        for y in range(h):
            row = buf[y * stride:(y + 1) * stride]
            out.append(filter_type)
            if filter_type == 0:
                out += row
            else:  # Sub: each byte minus the byte 3 positions back
                f = bytearray(stride)
                f[0:3] = row[0:3]
                for i in range(3, stride):
                    f[i] = (row[i] - row[i - 3]) & 0xFF
                out += f
        return bytes(out)

    comp = zlib.compress(encode(0), 9)
    if len(comp) > 950000:
        comp = zlib.compress(encode(1), 9)
    png = bytearray(b"\x89PNG\r\n\x1a\n")
    png += _png_chunk(b"IHDR", ihdr)
    for i in range(0, len(comp), 65536):
        png += _png_chunk(b"IDAT", comp[i:i + 65536])
    png += _png_chunk(b"IEND", b"")
    with open(path, "wb") as f:
        f.write(png)


# ---------------------------------------------------------------- background

def paint_background(buf):
    # Warm dark wood base with a soft pool of light top-left.
    for y in range(SIZE):
        t = y / SIZE
        c = lerp((52, 34, 20), (38, 24, 14), t)
        fill_row(buf, y, 0, SIZE - 1, c[0], c[1], c[2])
    soft_ellipse(buf, (-250, -320, 750, 380), (122, 82, 44), 22, 120)
    # Plank seams, very subtle.
    for y in (300, 620, 905):
        for dy in (-1, 0, 1):
            blend_row(buf, y + dy, 0, SIZE - 1, 18, 11, 6, 70)
    # Vignette: darken the corners.
    apply_vignette(buf)
    return buf


# ---------------------------------------------------------------- plate + rice

def paint_plate(buf):
    cx, cy, rx, ry = 512, 545, 405, 368
    # Drop shadow.
    soft_ellipse(buf, (cx - rx + 26, cy - ry + 34,
                       cx + rx + 26, cy + ry + 34), (0, 0, 0), 150, 28)
    # Plate body: cream ceramic with a warm rim.
    fill_ellipse(buf, cx, cy, rx, ry, (243, 234, 216), 255)
    ellipse_outline(buf, cx, cy, rx - 14, ry - 12, (214, 196, 160), 3, 255)
    ellipse_outline(buf, cx, cy, rx - 34, ry - 30, (226, 210, 178), 2, 255)
    # Soft inner shadow at the bottom of the well.
    soft_ellipse(buf, (cx - 330, cy + 130, cx + 330, cy + 330),
                 (120, 95, 60), 55, 40)
    # Rim highlight top-left.
    soft_ellipse(buf, (cx - rx + 30, cy - ry + 18, cx - 40, cy - ry + 150),
                 (255, 252, 240), 110, 18)
    return buf


def paint_rice(buf):
    cx, cy, rx, ry = 512, 545, 330, 230
    # Dome: golden fried rice, lighter toward the top.
    radial_disc(buf, cx, cy - 30, 320, (238, 183, 92), (176, 118, 52))
    ellipse_outline(buf, cx, cy, rx, ry, (150, 96, 38), 2, 160)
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
        thick_polyline(buf, [(x, y),
                             (x + ln * math.cos(ang), y + ln * math.sin(ang))],
                       3, shade, 220)
    # Peas, corn and carrot dice tucked through the rice.
    for _ in range(26):
        a = RNG.uniform(0, 2 * math.pi)
        rr = math.sqrt(RNG.random())
        x = cx + rx * rr * math.cos(a)
        y = cy + ry * rr * math.sin(a)
        kind = RNG.choice(["pea", "corn", "carrot"])
        if kind == "pea":
            fill_ellipse(buf, x, y, 6, 6, (96, 148, 52), 255)
            fill_ellipse(buf, x - 2.5, y - 4.5, 3.5, 3.5,
                         (150, 190, 90), 200)
        elif kind == "corn":
            fill_ellipse(buf, x, y, 5, 4, (246, 205, 70), 255)
        else:
            for dy in range(-4, 5):
                fill_row(buf, int(y) + dy, int(x - 5), int(x + 5),
                         214, 106, 40)
    # Scallion slivers on the rice.
    for _ in range(30):
        a = RNG.uniform(0, 2 * math.pi)
        rr = math.sqrt(RNG.random())
        x = cx + rx * rr * math.cos(a)
        y = cy + ry * rr * math.sin(a)
        for dy in (-1, 0, 1):
            fill_row(buf, int(y) + dy, int(x - 7), int(x + 7), 74, 140, 60)
    # Soft top light on the dome.
    soft_ellipse(buf, (cx - 190, cy - 200, cx + 120, cy - 60),
                 (255, 226, 160), 70, 30)
    return buf


# ---------------------------------------------------------------- omelette

def paint_omelette(buf):
    cx, cy = 512, 445
    # A darker golden rim behind the blanket gives the egg thickness.
    fill_polygon(buf, blob_points(cx + 6, cy + 10, 240, 158,
                                  wobble=0.05, seed=7), (196, 122, 26), 255)
    # The golden blanket, draped over the rice dome: a wide wobbly oval.
    fill_polygon(buf, blob_points(cx, cy, 232, 150, wobble=0.05, seed=7),
                 (247, 196, 72), 255)
    # Golden shading: deeper at the folds, glowing at the crown.
    radial_disc(buf, cx - 30, cy - 55, 300, (252, 214, 110), (232, 164, 48))
    # Fold ridges: two soft curved folds near the blanket's lower edge.
    for fx, fy, fl in ((440, 520, 60), (560, 530, 55)):
        thick_polyline(buf, wavy_points(fx, fy, fx + 16, fy + fl, 5, 1.0),
                       4, (214, 138, 26), 90)
    # Glossy highlight band across the crown.
    soft_ellipse(buf, (cx - 170, cy - 135, cx + 70, cy - 60),
                 (255, 244, 200), 120, 26)
    # Lightly browned edges where the egg kissed the pan.
    for _ in range(40):
        a = RNG.uniform(0, 2 * math.pi)
        x = cx + 222 * math.cos(a)
        y = cy + 140 * math.sin(a)
        fill_ellipse(buf, x, y, 4, 3, (206, 128, 30), 140)
    return buf


def paint_yolk_spill(buf):
    # Runny yolk pouring out of the cut: a flowing tongue that widens
    # as it runs down over the rice, not a flat disc.
    tongue = [(455, 430), (500, 415), (560, 440), (600, 480), (615, 540),
              (640, 600), (620, 660), (575, 690), (520, 680), (480, 640),
              (455, 580), (445, 510), (440, 460)]
    fill_polygon(buf, tongue, (255, 166, 0), 255)
    radial_disc(buf, 530, 540, 130, (255, 196, 60), (244, 140, 0))
    # The cut itself, drawn last so the slit reads over the yolk.
    thick_polyline(buf, wavy_points(440, 400, 590, 470, 5, 1.0),
                   7, (146, 84, 16), 220)
    # Gloss spots on the yolk.
    soft_ellipse(buf, (480, 460, 545, 505), (255, 232, 150), 150, 10)
    soft_ellipse(buf, (545, 600, 595, 640), (255, 220, 120), 110, 8)
    # A few yolk drips running further down the rice.
    for dx, dy, ln in ((480, 690, 30), (570, 700, 24), (620, 660, 18)):
        thick_polyline(buf, [(dx, dy), (dx + 4, dy + ln)], 7,
                       (255, 170, 10), 230)
        fill_ellipse(buf, dx + 4, dy + ln + 1, 5, 5, (255, 170, 10), 230)
    return buf


def paint_finish(buf):
    # Chilli oil drizzle: thin red-orange ribbons over omelette and rice.
    for (x0, y0, x1, y1) in ((380, 380, 640, 420), (400, 620, 660, 660),
                             (350, 500, 430, 540)):
        thick_polyline(buf, wavy_points(x0, y0, x1, y1, 6, 2.0),
                       4, (198, 52, 18), 200)
    # Chilli flakes.
    for _ in range(22):
        x = RNG.uniform(360, 670)
        y = RNG.uniform(360, 700)
        fill_ellipse(buf, x, y, 3, 2, (178, 32, 12), 230)
    # Spring onion rings scattered over the plate.
    for _ in range(34):
        x = RNG.uniform(330, 700)
        y = RNG.uniform(330, 720)
        r = RNG.uniform(5, 9)
        ellipse_outline(buf, x, y, r, r * 0.7, (52, 128, 52), 2, 255)
        fill_ellipse(buf, x, y, r * 0.45, r * 0.3, (120, 180, 80), 255)
    # Toasted sesame.
    for _ in range(40):
        x = RNG.uniform(340, 690)
        y = RNG.uniform(340, 720)
        fill_ellipse(buf, x, y, 3, 2, (250, 240, 214), 230)
    # A small parsley sprig at the plate's edge.
    for dx, dy, ang in ((0, 0, -0.5), (14, 6, 0.2), (-12, 8, -1.1)):
        x, y = 700 + dx, 700 + dy
        fill_ellipse(buf, x, y, 12, 7, (46, 110, 52), 255)
    return buf


def paint_steam(buf):
    for x0, amp in ((430, 16), (520, 20), (600, 14)):
        soft_polyline(buf, wavy_points(x0, 300, x0 + 10, 130, amp, 2.2),
                      9, (255, 255, 255), 70, 7)
    return buf


def paint_caption(buf):
    title = "ONE EGG  \u00b7  ONE LEGENDARY BREAKFAST"
    sub = "golden omurice \u2014 one egg over garlic fried rice"
    draw_text(buf, title, 512, 946, 4, (245, 232, 205), 255)
    draw_text(buf, sub, 512, 986, 3, (205, 186, 150), 220)
    return buf


def paint_grain(buf):
    """A whisper of film grain so the render reads as a photograph."""
    for _ in range(9000):
        x = RNG.uniform(0, 1024)
        y = RNG.uniform(0, 1024)
        v = RNG.choice((255, 255, 0, 0))
        blend_row(buf, int(y), int(x), int(x), v, v, v, 14)
    return buf


# ---------------------------------------------------------------- main

def main():
    out_dir = os.environ.get("MAKEFUN_OUTPUT_DIR", "/output")
    os.makedirs(out_dir, exist_ok=True)
    buf = bytearray(bytes((40, 26, 15)) * SIZE * SIZE)
    buf = paint_background(buf)
    buf = paint_plate(buf)
    buf = paint_rice(buf)
    buf = paint_omelette(buf)
    buf = paint_yolk_spill(buf)
    buf = paint_finish(buf)
    buf = paint_steam(buf)
    buf = paint_caption(buf)
    buf = paint_grain(buf)
    path = os.path.join(out_dir, OUT_NAME)
    write_png(path, buf, SIZE, SIZE)
    print(f"wrote {path} ({os.path.getsize(path)} bytes)")


if __name__ == "__main__":
    main()
