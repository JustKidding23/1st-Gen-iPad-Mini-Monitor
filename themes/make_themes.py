#!/usr/bin/env python3
"""Draws the clock themes that ship with the app into themes/<id>/ (see docs/themes.md).

Needs Pillow and pycairo. Run from the repository folder: python3 themes/make_themes.py
Randomness is seeded, so the output is the same on every run.
"""
import json
import math
import random
from pathlib import Path

import cairo
from PIL import Image

OUT = Path(__file__).resolve().parent
GREEN, GREEN_LIGHT, GREEN_DARK = "#2e6b40", "#5aa15e", "#1d4a2a"


def rgb(h, a=1.0):
    h = h.lstrip("#")
    return tuple(int(h[i:i + 2], 16) / 255 for i in (0, 2, 4)) + (a,)


def save_theme(tid, theme, images):
    d = OUT / tid
    d.mkdir(exist_ok=True)
    for name, surface_or_image in images.items():
        if isinstance(surface_or_image, cairo.ImageSurface):
            surface_or_image.write_to_png(str(d / name))
        else:
            surface_or_image.save(d / name, optimize=True)
    (d / "theme.json").write_text(json.dumps({"format": 1, **theme}, indent=2) + "\n")
    print("wrote", d.relative_to(OUT.parent))


def surface(w, h):
    s = cairo.ImageSurface(cairo.FORMAT_ARGB32, w, h)
    return s, cairo.Context(s)


# ---------------------------------------------------------------- pixel fern (digital, pixel art)

DIGITS_5X7 = {
    "0": ["01110", "10001", "10011", "10101", "11001", "10001", "01110"],
    "1": ["00100", "01100", "00100", "00100", "00100", "00100", "01110"],
    "2": ["01110", "10001", "00001", "00010", "00100", "01000", "11111"],
    "3": ["11110", "00001", "00001", "01110", "00001", "00001", "11110"],
    "4": ["00010", "00110", "01010", "10010", "11111", "00010", "00010"],
    "5": ["11111", "10000", "11110", "00001", "00001", "10001", "01110"],
    "6": ["00110", "01000", "10000", "11110", "10001", "10001", "01110"],
    "7": ["11111", "00001", "00010", "00100", "01000", "01000", "01000"],
    "8": ["01110", "10001", "10001", "01110", "10001", "10001", "01110"],
    "9": ["01110", "10001", "10001", "01111", "00001", "00010", "01100"],
    ":": ["00000", "00100", "00100", "00000", "00100", "00100", "00000"],
}


def pixel_digits():
    cw, ch = 7, 9  # 5x7 glyph, one pixel of room each side for the shadow
    img = Image.new("RGBA", (cw * 11, ch), (0, 0, 0, 0))
    px = img.load()
    for i, c in enumerate("0123456789:"):
        for y, row in enumerate(DIGITS_5X7[c]):
            for x, bit in enumerate(row):
                if bit == "1":
                    px[i * cw + x + 2, y + 2] = tuple(int(v * 255) for v in rgb(GREEN_LIGHT))
        for y, row in enumerate(DIGITS_5X7[c]):
            for x, bit in enumerate(row):
                if bit == "1":
                    px[i * cw + x + 1, y + 1] = tuple(int(v * 255) for v in rgb(GREEN))
    return img


def pixel_fern():
    w, h = 40, 52
    img = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    px = img.load()
    col = {k: tuple(int(v * 255) for v in rgb(c)) for k, c in
           {"d": GREEN_DARK, "m": "#2f7d3a", "l": GREEN_LIGHT, "p": "#c8693f", "P": "#8f4527",
            "r": "#de8a5c", "s": "#5b3a24"}.items()}

    def put(x, y, c):
        if 0 <= x < w and 0 <= y < h:
            px[int(x), int(y)] = col[c]

    # pot: rim, body narrowing to the bottom, a shaded right side
    for x in range(9, 31):
        put(x, 36, "r"), put(x, 37, "r")
    for y in range(38, 51):
        inset = (y - 38) // 4
        for x in range(10 + inset, 30 - inset):
            put(x, y, "P" if x >= 26 - inset else "p")
    for x in range(10, 30):
        put(x, 35, "s")
    rnd = random.Random(3)
    fronds = [(-1.25, 15), (-0.75, 22), (-0.25, 27), (0.2, 26), (0.7, 21), (1.2, 15)]
    for ang, length in fronds:
        x0, y0 = 20, 35
        for i in range(length):
            t = i / length
            a = ang * (0.4 + 0.9 * t)
            x = x0 + math.sin(a) * i
            y = y0 - math.cos(a) * i + (t * t) * 6 * abs(ang)
            put(round(x), round(y), "d")
            if i > 2 and i % 2 == 0:
                leaf = max(1, int((1 - t) * 5))
                nx, ny = math.cos(a), math.sin(a)
                for k in range(1, leaf + 1):
                    shade = "l" if k == 1 and rnd.random() < 0.5 else "m"
                    put(round(x + nx * k), round(y + ny * k), shade)
                    put(round(x - nx * k), round(y - ny * k), "m" if k > 1 else "l")
    return img


# ---------------------------------------------------------------- sketch garden (analogue, sketch)

def jitter_circle(cr, cx, cy, r, rnd, wobble):
    steps = 90
    phase = rnd.random() * math.tau
    cr.new_path()
    for i in range(steps + 3):
        a = phase + i / steps * math.tau
        rr = r + math.sin(a * 3 + phase) * wobble + rnd.uniform(-wobble, wobble) * 0.3
        x, y = cx + math.cos(a) * rr, cy + math.sin(a) * rr
        cr.line_to(x, y) if i else cr.move_to(x, y)
    cr.stroke()


def sketch_line(cr, x1, y1, x2, y2, rnd, passes=2, wobble=1.5):
    for _ in range(passes):
        cr.move_to(x1 + rnd.uniform(-wobble, wobble), y1 + rnd.uniform(-wobble, wobble))
        mx, my = (x1 + x2) / 2 + rnd.uniform(-wobble, wobble) * 2, (y1 + y2) / 2 + rnd.uniform(-wobble, wobble) * 2
        cr.curve_to(mx, my, mx, my, x2 + rnd.uniform(-wobble, wobble), y2 + rnd.uniform(-wobble, wobble))
        cr.stroke()


def pencil(cr, width=2.2, alpha=0.75):
    cr.set_source_rgba(*rgb("#3b3b3b", alpha))
    cr.set_line_width(width)
    cr.set_line_cap(cairo.LINE_CAP_ROUND)


def sketch_dial():
    size = 600
    s, cr = surface(size, size)
    rnd = random.Random(7)
    c, r = size / 2, size / 2 - 20
    pencil(cr, 2.6, 0.8)
    for wob in (3.0, 4.5, 2.0):
        jitter_circle(cr, c, c, r + rnd.uniform(-3, 3), rnd, wob)
    for i in range(60):
        a = i / 60 * math.tau
        long = i % 5 == 0
        r1 = r - (44 if long else 18)
        pencil(cr, 3.0 if long else 1.6, 0.85 if long else 0.5)
        sketch_line(cr, c + math.sin(a) * r1, c - math.cos(a) * r1, c + math.sin(a) * (r - 8), c - math.cos(a) * (r - 8),
                    rnd, passes=2 if long else 1, wobble=1.2)
    pencil(cr, 1.0, 0.18)  # light cross-hatching near the rim, like shading
    for i in range(160):
        a = rnd.random() * math.tau
        rr = r - rnd.uniform(4, 30)
        x, y = c + math.cos(a) * rr, c + math.sin(a) * rr
        sketch_line(cr, x, y, x + 10, y - 10, rnd, passes=1, wobble=0.6)
    return s


def sketch_hand(length, width, tail, seed):
    w, h = int(width * 4), int(length + tail + 20)
    s, cr = surface(w, h)
    rnd = random.Random(seed)
    cx, pivot_y = w / 2, length + 10
    pencil(cr, 2.4, 0.85)
    for _ in range(2):  # outline of a tapered hand, drawn twice
        cr.move_to(cx + rnd.uniform(-1, 1), 10)
        cr.curve_to(cx + width * 0.9, pivot_y * 0.55, cx + width * 0.8, pivot_y - 10, cx, pivot_y + tail)
        cr.curve_to(cx - width * 0.8, pivot_y - 10, cx - width * 0.9, pivot_y * 0.55, cx + rnd.uniform(-1, 1), 10)
        cr.stroke()
    pencil(cr, 1.2, 0.45)
    for y in range(int(pivot_y * 0.3), int(pivot_y), 9):  # hatching inside
        half = width * 0.55 * min(1, (y / pivot_y) * 1.4)
        sketch_line(cr, cx - half, y + 4, cx + half, y - 4, rnd, passes=1, wobble=0.5)
    pencil(cr, 2.0, 0.9)
    jitter_circle(cr, cx, pivot_y, width * 0.55, rnd, 0.8)
    return s, pivot_y / h


def sketch_sprig():
    w, h = 360, 520
    s, cr = surface(w, h)
    rnd = random.Random(11)
    pencil(cr, 2.4, 0.8)
    pts = [(w * 0.55, h - 10), (w * 0.35, h * 0.6), (w * 0.6, h * 0.35), (w * 0.45, 20)]
    for _ in range(2):
        cr.move_to(*pts[0])
        cr.curve_to(*pts[1], *pts[2], *pts[3])
        cr.stroke()
    for i, t in enumerate([0.15, 0.3, 0.45, 0.6, 0.75, 0.88]):
        # point on the stem (cubic bezier) and a leaf to one side
        x = sum(c * p[0] for c, p in zip(bez(t), pts))
        y = sum(c * p[1] for c, p in zip(bez(t), pts))
        side = -1 if i % 2 else 1  # alternate sides of the stem
        length = 120 * (1 - t * 0.5)
        tipx, tipy = x + side * length * 0.85, y - length * 0.45
        pencil(cr, 2.2, 0.8)
        for _ in range(2):
            cr.move_to(x, y)
            cr.curve_to(x + (tipx - x) * 0.3, y - 40, tipx - 10 * side, tipy + 20, tipx, tipy)
            cr.curve_to(tipx + 10 * side, tipy + 40, x + (tipx - x) * 0.5, y + 20, x, y)
            cr.stroke()
        pencil(cr, 1.1, 0.4)
        for k in range(1, 6):  # veins
            fx, fy = x + (tipx - x) * k / 6, y + (tipy - y) * k / 6
            sketch_line(cr, fx, fy, fx + 12 * side, fy - 14, rnd, passes=1, wobble=0.5)
        sketch_line(cr, x, y, tipx, tipy, rnd, passes=1, wobble=0.8)
    return s


def bez(t):
    return ((1 - t) ** 3, 3 * (1 - t) ** 2 * t, 3 * (1 - t) * t * t, t ** 3)


# ---------------------------------------------------------------- leaf minimal (digital) and leaf analogue

def leaf_path(cr, cx, base_y, tip_y, half_width):
    cr.move_to(cx, base_y)
    cr.curve_to(cx + half_width * 1.3, base_y - (base_y - tip_y) * 0.25, cx + half_width * 0.6,
                tip_y + (base_y - tip_y) * 0.15, cx, tip_y)
    cr.curve_to(cx - half_width * 0.6, tip_y + (base_y - tip_y) * 0.15, cx - half_width * 1.3,
                base_y - (base_y - tip_y) * 0.25, cx, base_y)
    cr.close_path()


def smooth_leaf(cr, cx, base_y, tip_y, half_width, dark, light, veins=True):
    leaf_path(cr, cx, base_y, tip_y, half_width)
    g = cairo.LinearGradient(cx - half_width, base_y, cx + half_width, tip_y)
    g.add_color_stop_rgba(0, *rgb(dark))
    g.add_color_stop_rgba(1, *rgb(light))
    cr.set_source(g)
    cr.fill()
    if veins:
        cr.set_source_rgba(1, 1, 1, 0.45)
        cr.set_line_width(max(1.5, half_width * 0.05))
        cr.move_to(cx, base_y)
        cr.line_to(cx, tip_y + (base_y - tip_y) * 0.06)
        cr.stroke()
        for k in range(1, 6):
            y = base_y - (base_y - tip_y) * k / 6.5
            spread = half_width * 0.75 * math.sin(math.pi * k / 6.5)
            for side in (-1, 1):
                cr.move_to(cx, y)
                cr.line_to(cx + side * spread, y - (base_y - tip_y) * 0.08)
                cr.stroke()


def minimal_sprig():
    w, h = 300, 420
    s, cr = surface(w, h)
    cr.set_source_rgba(*rgb(GREEN_DARK, 0.9))
    cr.set_line_width(5)
    cr.set_line_cap(cairo.LINE_CAP_ROUND)
    cr.move_to(w * 0.5, h - 10)
    cr.curve_to(w * 0.45, h * 0.7, w * 0.55, h * 0.45, w * 0.5, h * 0.25)
    cr.stroke()
    for (angle, at, length, width) in [(-0.7, 0.78, 150, 42), (0.75, 0.62, 140, 40), (-0.55, 0.45, 120, 34),
                                       (0.6, 0.32, 100, 28), (0.0, 0.22, 110, 30)]:
        cr.save()
        cr.translate(w * 0.5, h * at)
        cr.rotate(angle)
        smooth_leaf(cr, 0, 0, -length, width, GREEN_DARK, GREEN_LIGHT)
        cr.restore()
    return s


def clean_dial():
    size = 600
    s, cr = surface(size, size)
    c, r = size / 2, size / 2 - 16
    cr.set_source_rgba(*rgb("#cfd8d0"))
    cr.set_line_width(3)
    cr.arc(c, c, r, 0, math.tau)
    cr.stroke()
    for i in range(12):
        a = i / 12 * math.tau
        rr = r - 30
        cr.set_source_rgba(*rgb(GREEN if i % 3 == 0 else "#9bb8a0"))
        cr.arc(c + math.sin(a) * rr, c - math.cos(a) * rr, 9 if i % 3 == 0 else 5, 0, math.tau)
        cr.fill()
    return s


def leaf_hand(length, width, dark, light):
    w, h = int(width * 3), int(length + 40)
    s, cr = surface(w, h)
    pivot = length + 10
    smooth_leaf(cr, w / 2, pivot + 14, 10, width, dark, light)
    cr.set_source_rgba(*rgb(dark))
    cr.arc(w / 2, pivot, width * 0.35, 0, math.tau)
    cr.fill()
    return s, pivot / h


def thin_hand(length, color):
    w, h = 16, int(length + 60)
    s, cr = surface(w, h)
    pivot = length + 10
    cr.set_source_rgba(*rgb(color))
    cr.set_line_width(3)
    cr.set_line_cap(cairo.LINE_CAP_ROUND)
    cr.move_to(w / 2, 10)
    cr.line_to(w / 2, pivot + 40)
    cr.stroke()
    cr.arc(w / 2, pivot, 6, 0, math.tau)
    cr.fill()
    return s, pivot / h


# ---------------------------------------------------------------- pixel art clocks (use the pixel plant library)

def pixel_composite(species, pot_style, pot_colour):
    """A plant in a pot from themes/pixel (see themes/pixel/make_pixel_art.py)."""
    import importlib.util
    spec = importlib.util.spec_from_file_location("sheet", OUT / "pixel" / "preview_sheet.py")
    sheet = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(sheet)
    meta = json.loads((OUT / "pixel" / "pixel-art.json").read_text())
    img = sheet.compose(meta, meta["plants"][species]["images"]["plain"], meta["pots"][pot_style][pot_colour])
    return img.crop(img.getbbox())


def pixel_dial():
    """A cream clock face drawn at pixel size: soft outline, 12 hour marks, light from the top left."""
    n = 49
    img = Image.new("RGBA", (n, n), (0, 0, 0, 0))
    px = img.load()
    c, r = n // 2, n // 2 - 1
    face = [(247, 243, 228), (240, 235, 216), (232, 226, 204)]
    rim = [(196, 160, 120), (176, 138, 100), (150, 114, 82), (122, 92, 66)]
    for y in range(n):
        for x in range(n):
            d = math.hypot(x - c, y - c)
            lit = ((x - c) + (y - c)) / (2 * r)  # -1 top-left .. 1 bottom-right
            if d <= r - 3:
                px[x, y] = face[0 if lit < -0.25 else 1 if lit < 0.3 else 2] + (255,)
            elif d <= r - 0.5:
                px[x, y] = rim[0 if lit < -0.3 else 1 if lit < 0.1 else 2 if lit < 0.5 else 3] + (255,)
            elif d <= r + 0.5:
                px[x, y] = (110, 84, 62, 255)
    for i in range(12):
        a = i / 12 * math.tau
        for k in (r - 7, r - 6) if i % 3 == 0 else (r - 6,):
            x, y = round(c + math.sin(a) * k), round(c - math.cos(a) * k)
            px[x, y] = (46, 107, 64, 255) if i % 3 == 0 else (120, 150, 120, 255)
    return img


def pixel_hand(length, width, colour):
    h = length + 4
    img = Image.new("RGBA", (width + 2, h), (0, 0, 0, 0))
    px = img.load()
    pivot = length
    for y in range(h):
        for x in range(1, width + 1):
            if y < 1 and x not in (1 + width // 2,):
                continue
            if y <= pivot + 2:
                px[x, y] = colour + (255,)
    return img, (pivot + 0.5) / h


def main():
    save_theme("pixel-fern", {
        "name": "Pixel digital", "author": "1st Gen IPad Mini Monitor", "style": "pixel",
        "background": "#f7f5ec", "pixelated": True,
        "clock": {"type": "digital", "font": "Monocraft", "color": "#2e6b40", "hours": 12},
        "landscape": {"clock": {"x": 0.64, "y": 0.47, "size": 0.16},
                      "art": [{"image": "plant.png", "x": 0.2, "y": 0.56, "size": 0.62}]},
        "portrait": {"clock": {"x": 0.5, "y": 0.26, "size": 0.12},
                     "art": [{"image": "plant.png", "x": 0.5, "y": 0.68, "size": 0.5}]},
    }, {"plant.png": pixel_composite("boston-fern", "terracotta", "natural")})

    hour, hp = pixel_hand(13, 3, (46, 74, 52))
    minute, mp = pixel_hand(18, 2, (46, 74, 52))
    second, sp_ = pixel_hand(19, 1, (196, 103, 63))
    save_theme("pixel-analogue", {
        "name": "Pixel analogue", "author": "1st Gen IPad Mini Monitor", "style": "pixel",
        "background": "#f7f5ec", "pixelated": True,
        "clock": {"type": "analogue", "dial": "dial.png",
                  "hour": {"image": "hour.png", "pivot": [0.5, round(hp, 4)]},
                  "minute": {"image": "minute.png", "pivot": [0.5, round(mp, 4)]},
                  "second": {"image": "second.png", "pivot": [0.5, round(sp_, 4)]}},
        "landscape": {"clock": {"x": 0.64, "y": 0.5, "size": 0.62},
                      "art": [{"image": "plant.png", "x": 0.24, "y": 0.56, "size": 0.56}]},
        "portrait": {"clock": {"x": 0.5, "y": 0.32, "size": 0.62},
                     "art": [{"image": "plant.png", "x": 0.5, "y": 0.77, "size": 0.38}]},
    }, {"dial.png": pixel_dial(), "hour.png": hour, "minute.png": minute, "second.png": second,
        "plant.png": pixel_composite("monstera", "terracotta", "natural")})

    hour, hp = sketch_hand(150, 26, 30, 1)
    minute, mp = sketch_hand(230, 18, 36, 2)
    save_theme("sketch-garden", {
        "name": "Sketch Garden", "author": "1st Gen IPad Mini Monitor", "style": "sketch",
        "background": "#fbfaf6",
        "clock": {"type": "analogue", "dial": "dial.png",
                  "hour": {"image": "hour.png", "pivot": [0.5, round(hp, 4)]},
                  "minute": {"image": "minute.png", "pivot": [0.5, round(mp, 4)]}},
        "landscape": {"clock": {"x": 0.6, "y": 0.5, "size": 0.82},
                      "art": [{"image": "sprig.png", "x": 0.16, "y": 0.56, "size": 0.8}]},
        "portrait": {"clock": {"x": 0.5, "y": 0.38, "size": 0.8},
                     "art": [{"image": "sprig.png", "x": 0.82, "y": 0.8, "size": 0.45}]},
    }, {"dial.png": sketch_dial(), "hour.png": hour, "minute.png": minute, "sprig.png": sketch_sprig()})

    save_theme("leaf-minimal", {
        "name": "Leaf Minimal", "author": "1st Gen IPad Mini Monitor", "style": "minimal",
        "background": "#ffffff",
        "clock": {"type": "digital", "font": "HelveticaNeue-UltraLight", "color": GREEN, "hours": 12},
        "landscape": {"clock": {"x": 0.62, "y": 0.5, "size": 0.27},
                      "art": [{"image": "sprig.png", "x": 0.15, "y": 0.55, "size": 0.58}]},
        "portrait": {"clock": {"x": 0.5, "y": 0.32, "size": 0.24},
                     "art": [{"image": "sprig.png", "x": 0.5, "y": 0.72, "size": 0.45}]},
    }, {"sprig.png": minimal_sprig()})

    hour, hp = leaf_hand(150, 30, GREEN_DARK, GREEN)
    minute, mp = leaf_hand(230, 22, GREEN, GREEN_LIGHT)
    second, sp = thin_hand(250, "#c8693f")
    save_theme("leaf-analogue", {
        "name": "Leaf Analogue", "author": "1st Gen IPad Mini Monitor", "style": "minimal",
        "background": "#ffffff",
        "clock": {"type": "analogue", "dial": "dial.png", "sweep": True,
                  "hour": {"image": "hour.png", "pivot": [0.5, round(hp, 4)]},
                  "minute": {"image": "minute.png", "pivot": [0.5, round(mp, 4)]},
                  "second": {"image": "second.png", "pivot": [0.5, round(sp, 4)]}},
        "landscape": {"clock": {"x": 0.5, "y": 0.5, "size": 0.84}, "art": []},
        "portrait": {"clock": {"x": 0.5, "y": 0.5, "size": 0.84}, "art": []},
    }, {"dial.png": clean_dial(), "hour.png": hour, "minute.png": minute, "second.png": second})


if __name__ == "__main__":
    main()
