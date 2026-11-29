#!/usr/bin/env python3
"""Draws the pixel art theme's plants and pots, pixel by pixel (see docs/art-references.md, "Pixel art").

Rules (from studying cozy indie houseplant sprites):
- drawn at pixel size: plants about 32-48 px tall above the soil
- a very dark, hue-shifted outline around everything, never pure black; the same dark between leaves
- 4-5 tones per material, hue-shifted: shadows lean blue, lights lean yellow; light from the top left
- leaves two-toned along the midrib, highlight pixels on upper-left edges, few big leaves

Output: themes/pixel/plants/<species>[-variegated].png, themes/pixel/pots/<pot>-<colour>.png,
themes/pixel/pixel-art.json (names, Latin names, care tips, soil points, pot rims).
Run from the repository folder: python3 themes/pixel/make_pixel_art.py   (needs Pillow)
"""
import colorsys
import json
import math
import random
from pathlib import Path

from PIL import Image, ImageDraw

OUT = Path(__file__).resolve().parent
CW, CH = 64, 80   # canvas per plant
SOIL = (32, 50)   # where the plant meets the soil; the rows below are for leaves hanging over the pot


# ---------------------------------------------------------------- colour ramps

def hexrgb(h):
    h = h.lstrip("#")
    return tuple(int(h[i:i + 2], 16) for i in (0, 2, 4))


def toward(h, target, amount):
    d = ((target - h + 0.5) % 1) - 0.5
    return (h + d * amount) % 1


def ramp(base):
    """Five tones from one base colour: outline, shadow, base, light, highlight. Shadows shift towards
    blue, lights towards yellow, as in hand-made pixel palettes."""
    r, g, b = (c / 255 for c in hexrgb(base))
    h, s, v = colorsys.rgb_to_hsv(r, g, b)

    def make(hue_target, hue_amt, s_mul, v_mul, v_add=0.0):
        hh = toward(h, hue_target, hue_amt)
        rr, gg, bb = colorsys.hsv_to_rgb(hh, min(1, s * s_mul), max(0, min(1, v * v_mul + v_add)))
        return (round(rr * 255), round(gg * 255), round(bb * 255), 255)

    return [make(0.62, 0.25, 0.75, 0.28), make(0.6, 0.12, 1.08, 0.7), make(h, 0, 1, 1),
            make(0.15, 0.1, 0.9, 1.18, 0.04), make(0.15, 0.2, 0.62, 1.3, 0.12)]


OUTLINE, SHADOW, BASE, LIGHT, HIGH = range(5)


# ---------------------------------------------------------------- drawing

class Sprite:
    def __init__(self, w=CW, h=CH):
        self.w, self.h = w, h
        self.px = {}    # (x, y) -> rgba
        self.mat = {}   # (x, y) -> ramp of the material there (for outlines)

    def polygon(self, pts):
        m = Image.new("1", (self.w, self.h), 0)
        ImageDraw.Draw(m).polygon([(round(x), round(y)) for x, y in pts], fill=1)
        mp = m.load()
        return {(x, y) for y in range(self.h) for x in range(self.w) if mp[x, y]}

    def line_pixels(self, pts, width=1):
        m = Image.new("1", (self.w, self.h), 0)
        ImageDraw.Draw(m).line([(round(x), round(y)) for x, y in pts], fill=1, width=width)
        mp = m.load()
        return {(x, y) for y in range(self.h) for x in range(self.w) if mp[x, y]}

    def separate(self, cells):
        """Darken what is already drawn just around new cells, so overlapping leaves read apart."""
        for (x, y) in cells:
            for n in ((x + 1, y), (x - 1, y), (x, y + 1), (x, y - 1)):
                if n not in cells and n in self.px:
                    self.px[n] = self.mat[n][OUTLINE]

    def leaf(self, pts, rmp, midrib=None, separate=True, flat=False):
        """A leaf polygon, shaded: the half facing the top-left light is lighter, upper-left edge pixels get
        a highlight, lower-right edge pixels a shadow, the midrib a darker line."""
        cells = self.polygon(pts)
        if not cells:
            return cells
        if separate:
            self.separate(cells)
        if midrib:
            (x0, y0), (x1, y1) = midrib
            dx, dy = x1 - x0, y1 - y0
            nx, ny = -dy, dx
            if nx * -1 + ny * -1 < 0:  # make the normal point towards the light (up-left)
                nx, ny = -nx, -ny
            rib = self.line_pixels([midrib[0], midrib[1]])
        for (x, y) in cells:
            tone = BASE
            if not flat and midrib and (x - x0) * nx + (y - y0) * ny > 0.5:
                tone = LIGHT
            up_left_edge = (x - 1, y) not in cells or (x, y - 1) not in cells
            down_right_edge = (x + 1, y) not in cells or (x, y + 1) not in cells
            if not flat and up_left_edge and tone == LIGHT:
                tone = HIGH
            elif down_right_edge and not up_left_edge:
                tone = SHADOW
            if midrib and (x, y) in rib and not up_left_edge:
                tone = SHADOW if tone in (LIGHT, HIGH) else max(OUTLINE, tone - 1)
            self.px[(x, y)] = rmp[tone]
            self.mat[(x, y)] = rmp
        return cells

    def stroke(self, pts, rmp, width=1, tone=BASE, separate=False):
        cells = self.line_pixels(pts, width)
        if separate:
            self.separate(cells)
        for c in cells:
            self.px[c] = rmp[tone]
            self.mat[c] = rmp
        return cells

    def dots(self, cells, colour, rmp=None):
        for c in cells:
            if c in self.px:
                self.px[c] = colour
                if rmp:
                    self.mat[c] = rmp

    def cut(self, cells):
        for c in cells:
            self.px.pop(c, None)
            self.mat.pop(c, None)

    def image(self):
        """Adds the outer outline and returns the image."""
        out = dict(self.px)
        for (x, y), rmp in list(self.mat.items()):
            for n in ((x + 1, y), (x - 1, y), (x, y + 1), (x, y - 1)):
                if n not in self.px and 0 <= n[0] < self.w and 0 <= n[1] < self.h:
                    out[n] = rmp[OUTLINE]
        img = Image.new("RGBA", (self.w, self.h), (0, 0, 0, 0))
        for (x, y), c in out.items():
            if 0 <= x < self.w and 0 <= y < self.h:
                img.putpixel((x, y), c)
        return img


def rot(pts, ox, oy, ang):
    c, s = math.cos(ang), math.sin(ang)
    return [(ox + (x - ox) * c - (y - oy) * s, oy + (x - ox) * s + (y - oy) * c) for x, y in pts]


def leaf_shape(x, y, length, width, ang, kind="oval", n=16):
    """Leaf outline from its base, pointing `ang` radians clockwise from up. Returns (polygon, midrib)."""
    left, right = [], []
    for i in range(n + 1):
        t = i / n
        if kind == "oval":
            w = math.sin(math.pi * t) ** 0.6
        elif kind == "lance":
            w = math.sin(math.pi * t) ** 0.9
        elif kind == "heart":
            w = math.sin(math.pi * min(1, t * 1.08)) ** 0.55 * (1 + 0.35 * max(0, 0.35 - t) / 0.35)
        elif kind == "blade":
            w = min(1, t * 6) * (1 - t ** 3) ** 0.8
        elif kind == "fiddle":  # wide top, waisted middle
            w = (math.sin(math.pi * t) ** 0.5) * (0.75 + 0.3 * t)
        elif kind == "fleshy":
            w = (1 - t ** 1.6) * min(1, t * 5 + 0.4)
        left.append((x - w * width / 2, y - t * length))
        right.append((x + w * width / 2, y - t * length))
    poly = rot(left + right[::-1], x, y, ang)
    rib = rot([(x, y), (x, y - length * 0.9)], x, y, ang)
    return poly, (rib[0], rib[1])


def curve(p0, p1, p2, n=12):
    return [((1 - t) ** 2 * p0[0] + 2 * (1 - t) * t * p1[0] + t * t * p2[0],
             (1 - t) ** 2 * p0[1] + 2 * (1 - t) * t * p1[1] + t * t * p2[1]) for t in (i / n for i in range(n + 1))]


# ---------------------------------------------------------------- species

GREEN = "#3f8a3c"
LEAF = ramp(GREEN)
LEAF_BACK = ramp("#2f6e34")
STEM = ramp("#4f8a3a")
CREAM = (238, 233, 205, 255)
CREAM_SH = (206, 200, 168, 255)
YELLOW = (226, 202, 96, 255)


def monstera(sp, rnd, var):
    sx, sy = SOIL
    leaves = [(-0.95, 20, 17, LEAF_BACK), (0.95, 18, 16, LEAF_BACK), (-0.35, 32, 20, LEAF), (0.4, 28, 19, LEAF),
              (0.05, 42, 18, LEAF)]
    for ang, h, size, rmp in leaves:
        tip = (sx + math.sin(ang) * h * 0.75, sy - math.cos(ang) * h)
        sp.stroke(curve((sx, sy), (sx + math.sin(ang) * h * 0.2, sy - h * 0.6), tip), STEM, 1, SHADOW)
        poly, rib = leaf_shape(tip[0], tip[1] + size * 0.25, size, size * 1.05, ang * 0.9, "heart")
        cells = sp.leaf(poly, rmp, rib)
        if var and rnd.random() < 0.6:  # 'Albo': one half cream
            (x0, y0), (x1, y1) = rib
            half = {c for c in cells if (c[0] - x0) * (y1 - y0) - (c[1] - y0) * (x1 - x0) < 0}
            sp.dots(half, CREAM)
        # notches: little wedges cut from both edges, plus a hole near the midrib
        (x0, y0), (x1, y1) = rib
        for t in (0.35, 0.6):
            mx, my = x0 + (x1 - x0) * t, y0 + (y1 - y0) * t
            nx, ny = -(y1 - y0), (x1 - x0)
            ln = math.hypot(nx, ny) or 1
            nx, ny = nx / ln, ny / ln
            for side in (-1, 1):
                edge = (mx + side * nx * size * 0.55, my + side * ny * size * 0.55)
                inner = (mx + side * nx * size * 0.12, my + side * ny * size * 0.12 - 1)
                sp.cut(sp.line_pixels([edge, inner]))
        if size >= 16:
            mx, my = x0 + (x1 - x0) * 0.5, y0 + (y1 - y0) * 0.5
            sp.cut({(round(mx - 2), round(my)), (round(mx + 2), round(my - 1))})


def pothos(sp, rnd, var, philo=False):
    sx, sy = SOIL
    rmp = ramp("#2f7d3a" if philo else "#4a9a3f")
    back = ramp("#245f2e" if philo else "#3a7f35")
    kind = "lance" if philo else "heart"
    vines = [(-1, 30), (1, 32), (-0.6, 20), (0.7, 22)]
    for side, length in vines:  # trailing vines over the pot rim
        pts = curve((sx + side * 3, sy - 2), (sx + side * 16, sy - 4), (sx + side * 14, sy - 2 + length))
        sp.stroke(pts, STEM, 1, SHADOW)
        for i, t in enumerate((0.25, 0.5, 0.72, 0.92)):
            p = pts[int(t * (len(pts) - 1))]
            ang = side * (1.9 + rnd.uniform(-0.3, 0.3)) if i % 2 else side * (1.2 + rnd.uniform(-0.2, 0.2))
            poly, rib = leaf_shape(p[0], p[1], 9 if not philo else 10, 9 if not philo else 6, ang, kind, 10)
            cells = sp.leaf(poly, back if i % 2 else rmp, rib)
            if var:
                sp.dots({c for c in cells if rnd.random() < 0.3}, YELLOW if not philo else (190, 214, 92, 255))
    crown = ((-0.9, 10), (0.85, 10), (-0.45, 20), (0.4, 19), (0.0, 26), (-0.2, 13), (0.25, 14))
    for ang, h in crown:  # an upright crown of leaves on short stems
        base = (sx + math.sin(ang) * h * 0.5, sy - h)
        sp.stroke([(sx, sy - 1), base], STEM, 1, SHADOW)
        poly, rib = leaf_shape(base[0], base[1] + 2, 12 if not philo else 13, 11 if not philo else 7, ang, kind, 12)
        cells = sp.leaf(poly, rmp, rib)
        if var:
            sp.dots({c for c in cells if rnd.random() < 0.3}, YELLOW if not philo else (190, 214, 92, 255))


def snake_plant(sp, rnd, var):
    sx, sy = SOIL
    body = ramp("#3d6b3f")
    edge = ramp("#d8bf4a")
    blades = [(-9, -0.18, 26), (-4, -0.06, 38), (1, 0.02, 44), (6, 0.1, 34), (10, 0.22, 24), (-1, -0.12, 30)]
    for dx, ang, h in blades:
        bx = sx + dx
        if var:
            poly, rib = leaf_shape(bx, sy, h, 8, ang, "blade", 14)
            sp.leaf(poly, edge, rib, flat=True)
            poly, rib = leaf_shape(bx, sy - 1, h - 2, 5, ang, "blade", 14)
            cells = sp.leaf(poly, body, rib, separate=False)
        else:
            poly, rib = leaf_shape(bx, sy, h, 7, ang, "blade", 14)
            cells = sp.leaf(poly, body, rib)
        for y in range(int(sy - h + 4), sy - 2, 3):  # zigzag bands
            sp.dots({c for c in cells if c[1] == y and (c[0] + y) % 2 == 0}, body[SHADOW])


def zz_plant(sp, rnd, var):
    sx, sy = SOIL
    rmp = ramp("#2f6b35")
    for ang, h in ((-0.6, 30), (-0.2, 40), (0.25, 38), (0.6, 28)):
        tip = (sx + math.sin(ang) * h * 0.8, sy - math.cos(ang) * h)
        pts = curve((sx, sy), (sx + math.sin(ang) * h * 0.25, sy - h * 0.55), tip)
        sp.stroke(pts, ramp("#4c7a37"), 1, BASE)
        for k, t in enumerate((0.35, 0.5, 0.65, 0.8, 0.95)):
            p = pts[int(t * (len(pts) - 1))]
            for side in (-1, 1):
                if t > 0.9 and side == 1:
                    continue
                poly, rib = leaf_shape(p[0], p[1], 6, 4, ang + side * 1.0, "oval", 8)
                cells = sp.leaf(poly, rmp, rib)
                if var and rnd.random() < 0.45:
                    sp.dots(cells, CREAM)


def peace_lily(sp, rnd, var):
    sx, sy = SOIL
    rmp = ramp("#2e6e3a")
    for ang, h in ((-0.9, 22), (0.9, 22), (-0.45, 30), (0.45, 30), (-0.1, 34), (0.2, 32)):
        poly, rib = leaf_shape(sx + ang * 4, sy, h, 9, ang, "lance", 14)
        cells = sp.leaf(poly, rmp, rib)
        if var:
            sp.dots({c for c in cells if rnd.random() < 0.18}, CREAM)
    white = ramp("#f2f0e6")
    for ang, h in ((-0.15, 40), (0.3, 36)):
        top = (sx + math.sin(ang) * h * 0.6, sy - h)
        sp.stroke([(sx, sy - 6), top], STEM, 1, BASE)
        poly, rib = leaf_shape(top[0], top[1] + 4, 9, 6, ang * 0.5, "oval", 10)
        sp.leaf(poly, white, rib)
        sp.dots({(round(top[0]), round(top[1]) - 1), (round(top[0]), round(top[1]))}, (226, 200, 90, 255))


def fiddle_leaf(sp, rnd, var):
    sx, sy = SOIL
    trunk = ramp("#7a5a3a")
    sp.stroke([(sx, sy), (sx - 1, sy - 22), (sx + 1, sy - 38)], trunk, 2, BASE)
    rmp = ramp("#3a7a33")
    spots = [(-1, 0.25, -1.2), (1, 0.35, 1.1), (-1, 0.5, -0.9), (1, 0.6, 0.8), (-1, 0.75, -0.6), (1, 0.82, 0.5),
             (0, 0.98, 0.0)]
    for side, t, ang in spots:
        p = (sx + side * 1, sy - 40 * t)
        poly, rib = leaf_shape(p[0], p[1], 12, 10, ang, "fiddle", 14)
        cells = sp.leaf(poly, rmp, rib)
        if var:
            sp.dots({c for c in cells if (c[0] - p[0]) ** 2 + (c[1] - p[1] + 6) ** 2 > 22 and rnd.random() < 0.7},
                    CREAM)


def boston_fern(sp, rnd, var):
    sx, sy = SOIL
    rmp = ramp("#4f9a3c")
    dark = ramp("#3b7d33")
    for k in range(13):
        ang = -1.5 + 3.0 * k / 12
        length = 22 + 8 * math.cos(ang) + rnd.uniform(-2, 2)
        tip = (sx + math.sin(ang) * length * 1.05, sy - math.cos(ang) * length * 0.8 + abs(ang) * 9)
        ctrl = (sx + math.sin(ang) * length * 0.5, sy - length * 0.9)
        pts = curve((sx, sy - 1), ctrl, tip, 14)
        r = dark if k % 2 else rmp
        sp.stroke(pts, r, 1, SHADOW, separate=True)
        for i in range(2, len(pts) - 1):  # leaflets: short strokes either side, shrinking to the tip
            x, y = pts[i]
            px, py = pts[i - 1]
            dx, dy = x - px, y - py
            ln = math.hypot(dx, dy) or 1
            nx, ny = -dy / ln, dx / ln
            size = 3.2 * (1 - i / len(pts)) + 1
            for side in (-1, 1):
                end = (x + side * nx * size + dx * 0.4, y + side * ny * size + dy * 0.4)
                sp.stroke([(x, y), end], r, 1, LIGHT if side * (nx + ny) < 0 else BASE)


def echeveria(sp, rnd, var):
    sx, sy = SOIL[0], SOIL[1] + 2
    rmp = ramp("#8fbcae")
    back = ramp("#6f9e92")
    pink = (222, 150, 170, 255)
    for ring, (count, spread, length, width, r) in enumerate(((7, 1.55, 12, 7, back), (6, 1.15, 11, 7, rmp),
                                                              (5, 0.7, 9, 6, rmp), (3, 0.3, 7, 5, rmp))):
        for i in range(count):
            a = -spread + 2 * spread * i / (count - 1)
            poly, rib = leaf_shape(sx + math.sin(a) * 2, sy - 2, length, width, a, "fleshy", 10)
            cells = sp.leaf(poly, r, rib)
            if ring < 2:
                tip = rot([(sx + math.sin(a) * 2, sy - 2 - length + 1)], sx + math.sin(a) * 2, sy - 2, a)[0]
                sp.dots({(round(tip[0]), round(tip[1]))}, pink)


def barrel_cactus(sp, rnd, var):
    sx, sy = SOIL
    rmp = ramp("#4f8f45")
    cx, cy, rx, ry = sx, sy - 11, 12, 11
    body = sp.polygon([(cx + math.cos(a) * rx, cy + math.sin(a) * ry) for a in (k / 40 * math.tau for k in range(40))])
    sp.separate(body)
    for (x, y) in body:  # ribs: vertical stripes bending with the ball; light from the left
        u = (x - cx) / rx
        rib = round((math.asin(max(-1, min(1, u))) / (math.pi / 2)) * 5)
        tone = BASE
        if u < -0.25:
            tone = LIGHT
        if u > 0.45:
            tone = SHADOW
        if abs(((math.asin(max(-1, min(1, u))) / (math.pi / 2)) * 5) - rib) < 0.18:
            tone = max(OUTLINE + 1, tone - 1)
        sp.px[(x, y)] = rmp[tone]
        sp.mat[(x, y)] = rmp
    spine = (240, 214, 110, 255)
    for (x, y) in body:
        if (y - cy + 20) % 3 == 0 and (x - cx) % 3 == 1 and rnd.random() < 0.7:
            sp.px[(x, y)] = spine
    for x in range(cx - 4, cx + 5):  # woolly yellow crown
        for y in range(cy - ry - 1, cy - ry + 2):
            if (x - cx) ** 2 / 20 + (y - (cy - ry)) ** 2 / 2 <= 1:
                sp.px[(x, y)] = (236, 210, 120, 255)
                sp.mat[(x, y)] = rmp


def orchid(sp, rnd, var):
    sx, sy = SOIL
    rmp = ramp("#3d7a3a")
    for ang, ln in ((-1.75, 14), (1.65, 15), (-1.2, 12), (1.15, 12)):
        poly, rib = leaf_shape(sx, sy - 1, ln, 7, ang, "oval", 12)
        sp.leaf(poly, rmp, rib)
    stalk = ramp("#5a7a3a")
    spike = curve((sx + 1, sy - 3), (sx + 2, sy - 38), (sx + 14, sy - 34), 16)
    sp.stroke(spike, stalk, 1, BASE)
    petal = ramp("#f0c9dc")
    centre = (196, 64, 120, 255)
    for t in (0.55, 0.7, 0.84, 0.97):
        x, y = spike[int(t * (len(spike) - 1))]
        y += 3
        flower = sp.polygon([(x + math.cos(a) * 3.2 * (1 + 0.35 * math.cos(5 * a)),
                              y + math.sin(a) * 3.2 * (1 + 0.35 * math.cos(5 * a))) for a in
                             (k / 30 * math.tau for k in range(30))])
        sp.separate(flower)
        for c in flower:
            tone = LIGHT if (c[0] - x) + (c[1] - y) < 0 else BASE
            sp.px[c] = petal[tone]
            sp.mat[c] = petal
        sp.dots({(round(x), round(y))}, centre)


def spider_plant(sp, rnd, var):
    sx, sy = SOIL
    rmp = ramp("#5aa54a")
    stripe = CREAM if var else None
    for k in range(14):
        ang = -1.45 + 2.9 * k / 13 + rnd.uniform(-0.05, 0.05)
        length = 16 + 9 * math.cos(ang) + rnd.uniform(-2, 2)
        tip = (sx + math.sin(ang) * length * 1.1, sy - math.cos(ang) * length * 0.7 + abs(ang) ** 2 * 7)
        pts = curve((sx, sy), (sx + math.sin(ang) * length * 0.45, sy - length * 0.9), tip, 14)
        sp.stroke(pts, rmp, 2, LIGHT if ang < 0 else BASE, separate=True)
        if stripe:
            sp.dots(set(sp.line_pixels(pts[2:-2])), stripe)
    runner = curve((sx + 2, sy - 6), (sx + 22, sy - 14), (sx + 24, sy + 14), 14)  # a baby on a runner
    sp.stroke(runner, ramp("#9a9a5a"), 1, BASE)
    bx, by = runner[-1]
    for a in (-0.9, -0.3, 0.3, 0.9):
        poly, rib = leaf_shape(bx, by, 6, 2, a, "lance", 6)
        sp.leaf(poly, rmp, rib)


def rubber_plant(sp, rnd, var):
    sx, sy = SOIL
    sp.stroke([(sx, sy), (sx, sy - 40)], ramp("#5d3b2e"), 2, BASE)
    rmp = ramp("#2a4a34") if not var else ramp("#4e7a4a")
    for side, t, ang in ((-1, 0.2, -1.3), (1, 0.32, 1.2), (-1, 0.48, -1.0), (1, 0.6, 0.9), (-1, 0.74, -0.6),
                         (1, 0.84, 0.5)):
        p = (sx, sy - 40 * t)
        poly, rib = leaf_shape(p[0], p[1], 13, 9, ang, "oval", 14)
        cells = sp.leaf(poly, rmp, rib)
        if var:  # 'Tineke': cream and pink margins
            edge = {c for c in cells if any(n not in cells for n in ((c[0] + 1, c[1]), (c[0] - 1, c[1]),
                                                                       (c[0], c[1] + 1), (c[0], c[1] - 1)))}
            sp.dots({c for c in cells if c not in edge and rnd.random() < 0.0}, CREAM)
            sp.dots(edge, CREAM)
    sp.dots({(sx, sy - 41), (sx, sy - 42), (sx + 1, sy - 42)}, (190, 70, 70, 255))  # red sheath at the tip


def prayer_plant(sp, rnd, var):
    sx, sy = SOIL
    rmp = ramp("#7fb35a")
    blotch = ramp("#2f5a2e")[BASE]
    vein = (190, 60, 70, 255)
    for ang, h in ((-1.35, 8), (1.3, 8), (-0.9, 14), (0.85, 14), (-0.4, 18), (0.35, 18), (0.0, 12)):
        base = (sx + math.sin(ang) * 3, sy - h * 0.5)
        poly, rib = leaf_shape(base[0], base[1], 14, 8, ang * 1.1, "oval", 12)
        cells = sp.leaf(poly, rmp, rib)
        (x0, y0), (x1, y1) = rib
        rib_cells = sp.line_pixels([(x0, y0), (x1, y1)])
        sp.dots(rib_cells & cells, vein)
        for t in (0.3, 0.5, 0.7):  # dark blotches between the side veins
            mx, my = x0 + (x1 - x0) * t, y0 + (y1 - y0) * t
            nx, ny = -(y1 - y0), (x1 - x0)
            ln = math.hypot(nx, ny) or 1
            for side in (-1, 1):
                c = (round(mx + side * nx / ln * 2.5), round(my + side * ny / ln * 2.5))
                if c in cells:
                    sp.dots({c}, blotch)


def aloe(sp, rnd, var):
    sx, sy = SOIL
    rmp = ramp("#7aa58a")
    for ang, h, w in ((-1.0, 20, 6), (1.0, 20, 6), (-0.6, 28, 7), (0.65, 27, 7), (-0.25, 34, 7), (0.2, 36, 7),
                      (0.0, 22, 6)):
        poly, rib = leaf_shape(sx + ang * 3, sy, h, w, ang, "blade", 14)
        cells = sp.leaf(poly, rmp, rib)
        sp.dots({c for c in cells if rnd.random() < 0.12}, (226, 236, 222, 255))  # white speckles
        (x0, y0), (x1, y1) = rib
        for t in (0.3, 0.5, 0.7):  # tiny teeth on the edge
            mx, my = x0 + (x1 - x0) * t, y0 + (y1 - y0) * t
            nx, ny = -(y1 - y0), (x1 - x0)
            ln = math.hypot(nx, ny) or 1
            c = (round(mx + nx / ln * (w / 2 + 0.6)), round(my + ny / ln * (w / 2 + 0.6)))
            sp.px[c] = rmp[LIGHT]
            sp.mat[c] = rmp


SPECIES = {
    "monstera": ("Monstera", "Monstera deliciosa", monstera, "Albo",
                 "Bright indirect light. Water when the top few cm of soil are dry."),
    "pothos": ("Pothos", "Epipremnum aureum", pothos, "Marble Queen",
               "Low to bright indirect light. Water when the top half of the soil is dry."),
    "snake-plant": ("Snake plant", "Dracaena trifasciata", snake_plant, "Laurentii",
                    "Thrives on neglect. Let the soil dry out completely between waterings."),
    "zz-plant": ("ZZ plant", "Zamioculcas zamiifolia", zz_plant, "Variegata",
                 "Copes with low light. Water only when the soil is completely dry."),
    "peace-lily": ("Peace lily", "Spathiphyllum wallisii", peace_lily, "Domino",
                   "Medium indirect light. Keep the soil lightly moist; it droops when thirsty."),
    "fiddle-leaf-fig": ("Fiddle-leaf fig", "Ficus lyrata", fiddle_leaf, "Variegata",
                        "Bright indirect light, no draughts. Water when the top 5 cm are dry."),
    "boston-fern": ("Boston fern", "Nephrolepis exaltata", boston_fern, None,
                    "Indirect light and humidity. Keep the soil evenly moist."),
    "echeveria": ("Echeveria", "Echeveria elegans", echeveria, None,
                  "Full sun and gritty soil. Water deeply, then let it dry out."),
    "golden-barrel-cactus": ("Golden barrel cactus", "Echinocactus grusonii", barrel_cactus, None,
                             "Full sun. Water sparingly; barely at all in winter."),
    "moth-orchid": ("Moth orchid", "Phalaenopsis", orchid, None,
                    "Bright indirect light. Soak the bark weekly, then let it drain."),
    "heartleaf-philodendron": ("Heartleaf philodendron", "Philodendron hederaceum",
                               lambda sp, rnd, var: pothos(sp, rnd, var, philo=True), "Brasil",
                               "Low to medium indirect light. Water when the top few cm are dry."),
    "spider-plant": ("Spider plant", "Chlorophytum comosum", spider_plant, "Vittatum",
                     "Bright indirect light. Water when the top of the soil is dry."),
    "rubber-plant": ("Rubber plant", "Ficus elastica", rubber_plant, "Tineke",
                     "Bright indirect light. Wipe the leaves; water when the top soil is dry."),
    "prayer-plant": ("Prayer plant", "Maranta leuconeura", prayer_plant, None,
                     "Medium indirect light, humidity, and moist (not soggy) soil."),
    "aloe-vera": ("Aloe vera", "Aloe vera", aloe, None,
                  "Bright light and gritty soil. Water deeply every few weeks."),
}


# ---------------------------------------------------------------- pots

POT_COLOURS = {
    "terracotta": {"natural": "#c8693f", "whitewashed": "#e3cbb4", "dark": "#7a4a36"},
    "ceramic": {"white": "#ecebe4", "sage": "#9db89a", "blush": "#e8b4b0", "sky": "#9cbfd8", "charcoal": "#4a4d52",
                "mustard": "#d8b04a"},
    "basket": {"natural": "#c9a06a", "white": "#e8e0cf", "dark": "#6e5236"},
    "hanging": {"white": "#ecebe4", "terracotta": "#c8693f", "sage": "#9db89a", "blush": "#e8b4b0"},
}
SOIL_RAMP = ramp("#5a3d2b")


def pot(style, colour):
    """Returns the pot image and the soil point (where the plant's soil point goes)."""
    rmp = ramp(colour)
    w, h = 32, 24 if style != "hanging" else 40
    sp = Sprite(w, h)
    top = 0 if style != "hanging" else 16
    cx = w // 2
    if style == "terracotta":
        rim = sp.polygon([(3, top), (28, top), (28, top + 4), (3, top + 4)])
        body = sp.polygon([(5, top + 5), (26, top + 5), (23, top + 21), (8, top + 21)])
    elif style == "ceramic":
        rim = sp.polygon([(4, top), (27, top), (27, top + 2), (4, top + 2)])
        body = sp.polygon([(4, top + 3), (27, top + 3), (27, top + 12), (24, top + 19), (19, top + 21),
                           (12, top + 21), (7, top + 19), (4, top + 12)])
    elif style == "basket":
        rim = sp.polygon([(3, top), (28, top), (28, top + 3), (3, top + 3)])
        body = sp.polygon([(4, top + 4), (27, top + 4), (25, top + 21), (6, top + 21)])
    else:  # hanging: a round bowl with ropes up to the top of the image (the app extends them upwards)
        rim = sp.polygon([(5, top), (26, top), (26, top + 2), (5, top + 2)])
        body = sp.polygon([(5, top + 3), (26, top + 3), (25, top + 11), (21, top + 16), (10, top + 16), (6, top + 11)])
        rope = ramp("#b89a6a")
        for x0 in (6, 25):
            sp.stroke([(x0, top), (cx, 0)], rope, 1, BASE)
    soil = sp.polygon([(6, top + 1), (25, top + 1), (25, top + 2), (6, top + 2)])
    for cells, is_rim in ((body, False), (rim, True)):
        for (x, y) in cells:
            u = (x - 4) / 24
            tone = BASE
            if u < 0.28:
                tone = LIGHT
            if u > 0.78:
                tone = SHADOW
            if is_rim and y == min(c[1] for c in rim):
                tone = HIGH if u < 0.5 else LIGHT
            if style == "basket" and not is_rim and ((x + (y // 3) * 2) % 4 < 2):  # weave
                tone = max(OUTLINE + 1, tone - 1)
            sp.px[(x, y)] = rmp[tone]
            sp.mat[(x, y)] = rmp
    if style in ("terracotta", "ceramic", "hanging"):  # soft round highlight on the front
        hx, hy = 10, top + (10 if style != "hanging" else 7)
        for c in ((hx, hy), (hx + 1, hy), (hx, hy + 1)):
            if c in body:
                sp.px[c] = rmp[HIGH]
    for c in soil:
        sp.px[c] = SOIL_RAMP[BASE if (c[0] % 3) else SHADOW]
        sp.mat[c] = SOIL_RAMP
    return sp.image(), [cx / w, (top + 1.5) / h]


def main():
    plants_dir, pots_dir = OUT / "plants", OUT / "pots"
    plants_dir.mkdir(exist_ok=True)
    pots_dir.mkdir(exist_ok=True)
    meta = {"plants": {}, "pots": {}}
    for sid, (name, latin, build, variegated, tip) in SPECIES.items():
        entry = {"name": name, "latin": latin, "tip": tip, "variegated": variegated, "images": {}}
        for var in ([False, True] if variegated else [False]):
            sp = Sprite()
            build(sp, random.Random(sid), var)
            img = sp.image()
            box = img.getbbox()
            box = (box[0], box[1], box[2], max(box[3], SOIL[1] + 1))
            key = "variegated" if var else "plain"
            img.crop(box).save(plants_dir / f"{sid}{'-variegated' if var else ''}.png")
            entry["images"][key] = {"file": f"plants/{sid}{'-variegated' if var else ''}.png",
                                    "soil": [SOIL[0] - box[0], SOIL[1] - box[1]]}
        meta["plants"][sid] = entry
    for style, colours in POT_COLOURS.items():
        meta["pots"][style] = {}
        for cname, chex in colours.items():
            img, soil = pot(style, chex)
            img.save(pots_dir / f"{style}-{cname}.png")
            meta["pots"][style][cname] = {"file": f"pots/{style}-{cname}.png",
                                          "soil": [round(soil[0] * img.width), round(soil[1] * img.height)]}
    (OUT / "pixel-art.json").write_text(json.dumps(meta, indent=2) + "\n")
    print("drew", len(meta["plants"]), "plants and", sum(len(v) for v in meta["pots"].values()), "pots")


if __name__ == "__main__":
    main()
