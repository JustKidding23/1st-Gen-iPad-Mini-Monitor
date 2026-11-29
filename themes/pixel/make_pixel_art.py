#!/usr/bin/env python3
"""Draws the pixel art theme's plants and pots, pixel by pixel (see docs/art-references.md, "Pixel art").

Look: a real plant turned into pixel art, cozy rather than hyper-styled.
- ten tones per material (shadows lean blue, lights lean yellow), chosen per pixel from a simple lighting model:
  the side of the leaf facing the top-left light, height on the plant, edges, the midrib groove
- soft outlines: a darker shade of the colour beside it (never near-black), gentler on the lit side
- leaves bend and droop along their length; plants grow unevenly (lengths, angles, ages vary)
- every image is checked: nothing may touch the canvas edge

Output (themes/pixel/):
  plants/<id>[-variegated].png          the plant above the soil line
  plants/<id>[-variegated]-hang.png     leaves hanging below the soil line (drawn in front of the pot)
  pots/<style>-<colour>.png              the pot (back rim, soil, body)
  pots/<style>-<colour>-lip.png          the front of the rim (drawn over the plant's stems)
  pixel-art.json                         names, Latin names, care tips, soil points
Run from the repository folder: python3 themes/pixel/make_pixel_art.py   (needs Pillow)
"""
import colorsys
import json
import math
import random
from pathlib import Path

from PIL import Image, ImageDraw

OUT = Path(__file__).resolve().parent
CW, CH = 168, 170   # canvas per plant (wide: vines can lie along the surface)
GROUND = 31         # rows from the soil line down to the surface a standing pot rests on
RIM_X = 20          # half-width of a pot's rim at the soil line
SOIL = (84, 98)     # where the plant meets the soil
TONES = 10


# ---------------------------------------------------------------- colour ramps

def hexrgb(h):
    h = h.lstrip("#")
    return tuple(int(h[i:i + 2], 16) for i in (0, 2, 4))


def toward(h, target, amount):
    d = ((target - h + 0.5) % 1) - 0.5
    return (h + d * amount) % 1


def ramp(base, warm=0.0):
    """Ten tones, darkest to lightest, around a base colour (about tone 5). Dark tones shift towards blue
    and gain a little saturation; light tones shift towards yellow and lose some."""
    r, g, b = (c / 255 for c in hexrgb(base))
    h, s, v = colorsys.rgb_to_hsv(r, g, b)
    out = []
    for i in range(TONES):
        t = i / (TONES - 1)
        hh = toward(h, 0.6, (0.55 - t) * 0.28) if t < 0.55 else toward(h, 0.14 - warm, (t - 0.55) * 0.42)
        ss = min(1, s * (1.12 - 0.42 * t ** 1.3))
        vv = min(1, v * (0.42 + 0.95 * t) + 0.05 * t)
        rr, gg, bb = colorsys.hsv_to_rgb(hh, ss, vv)
        out.append((round(rr * 255), round(gg * 255), round(bb * 255), 255))
    return out


def shift(base, dh=0.0, ds=0.0, dv=0.0):
    r, g, b = (c / 255 for c in hexrgb(base))
    h, s, v = colorsys.rgb_to_hsv(r, g, b)
    rr, gg, bb = colorsys.hsv_to_rgb((h + dh) % 1, max(0, min(1, s + ds)), max(0, min(1, v + dv)))
    return "#%02x%02x%02x" % (round(rr * 255), round(gg * 255), round(bb * 255))


# ---------------------------------------------------------------- the sprite

class Sprite:
    """Pixels are stored as (ramp, tone) so shading and outlines can be computed relative to each colour."""

    def __init__(self, w=CW, h=CH):
        self.w, self.h = w, h
        self.cell = {}  # (x, y) -> [ramp, tone]
        self.no_outline = set()  # thin details (spines) that shouldn't get an outline

    def raster(self, pts):
        m = Image.new("1", (self.w, self.h), 0)
        ImageDraw.Draw(m).polygon([(round(x), round(y)) for x, y in pts], fill=1)
        mp = m.load()
        return {(x, y) for y in range(self.h) for x in range(self.w) if mp[x, y]}

    def raster_line(self, pts, width=1):
        m = Image.new("1", (self.w, self.h), 0)
        ImageDraw.Draw(m).line([(round(x), round(y)) for x, y in pts], fill=1, width=width)
        mp = m.load()
        return {(x, y) for y in range(self.h) for x in range(self.w) if mp[x, y]}

    def separate(self, cells, amount=2):
        """Gently darken what is already drawn right around new cells, so overlaps read apart."""
        for (x, y) in cells:
            for n in ((x + 1, y), (x - 1, y), (x, y + 1), (x, y - 1)):
                if n not in cells and n in self.cell:
                    r, t = self.cell[n]
                    self.cell[n] = [r, max(1, t - amount)]

    def put(self, c, rmp, tone):
        self.cell[c] = [rmp, max(0, min(TONES - 1, int(round(tone))))]

    def leaf(self, lf, rmp, light=0.0, back=False, separate=True, gloss=0.0):
        """Shades a leaf (from leaf()) pixel by pixel."""
        cells = self.raster(lf["poly"])
        if not cells:
            return cells
        if separate:
            self.separate(cells)
        mid, hw = lf["mid"], lf["hw"]
        n = len(mid) - 1
        for (x, y) in cells:
            # nearest point on the midline: how far along (v) and which side, how far out (u)
            best, bi = 1e9, 0
            for i, (mx, my) in enumerate(mid):
                d = (x - mx) ** 2 + (y - my) ** 2
                if d < best:
                    best, bi = d, i
            i0 = max(0, min(n - 1, bi))
            tx, ty = mid[i0 + 1][0] - mid[i0][0], mid[i0 + 1][1] - mid[i0][1]
            cross = (x - mid[bi][0]) * ty - (y - mid[bi][1]) * tx
            lt = math.hypot(tx, ty) or 1
            u = (cross / lt) / (hw[bi] + 0.6)          # -1..1 across the leaf
            v = bi / n                                   # 0 at the base, 1 at the tip
            # the side whose normal points up-left faces the light
            nx, ny = ty / lt, -tx / lt
            lit_side = 1 if (nx * -0.7 + ny * -0.7) > 0 else -1
            b = 0.52 + 0.22 * (u * lit_side) + 0.08 * (1 - y / self.h) + light
            b += 0.06 * v - (0.08 if abs(u) < 0.16 and 0.08 < v < 0.9 else 0)   # midrib groove
            edge_ul = (x - 1, y) not in cells or (x, y - 1) not in cells
            edge_dr = (x + 1, y) not in cells or (x, y + 1) not in cells
            if edge_ul and u * lit_side > -0.2:
                b += 0.12
            if edge_dr and not edge_ul:
                b -= 0.1
            if gloss and 0.25 < v < 0.65 and 0.15 < u * lit_side < 0.55:
                b += gloss
            if back:
                b -= 0.12
            self.put((x, y), rmp, 1 + b * (TONES - 2))
        return cells

    def stroke(self, pts, rmp, width=1, tone=4.0, separate=False, taper=False):
        cells = self.raster_line(pts, width)
        if separate:
            self.separate(cells, 1)
        for c in cells:
            self.put(c, rmp, tone + (0.8 if c[0] < pts[0][0] else 0))
        return cells

    def recolour(self, cells, rmp, dtone=0.0):
        for c in cells:
            if c in self.cell:
                self.cell[c] = [rmp, max(0, min(TONES - 1, int(round(self.cell[c][1] + dtone))))]

    def cut(self, cells):
        for c in cells:
            self.cell.pop(c, None)

    def image(self, name="sprite", outline=True, top_ok=False):
        """Soft outline: a few shades darker than the neighbouring colour, gentler on the lit (top-left) side."""
        img = Image.new("RGBA", (self.w, self.h), (0, 0, 0, 0))
        for (x, y), (r, t) in self.cell.items():
            img.putpixel((x, y), r[t])
        for (x, y) in [(x, y) for y in range(self.h) for x in range(self.w) if outline and (x, y) not in self.cell]:
            near = [((nx, ny), self.cell[(nx, ny)]) for nx, ny in ((x + 1, y), (x - 1, y), (x, y + 1), (x, y - 1))
                    if (nx, ny) in self.cell and (nx, ny) not in self.no_outline]
            if not near:
                continue
            (nx, ny), (r, t) = max(near, key=lambda kv: kv[1][1])
            lit = nx > x or ny > y   # the outline pixel is above/left of the shape
            img.putpixel((x, y), r[max(0, t - (3 if lit else 5))])
        box = img.getbbox()
        if box and (box[0] == 0 or (box[1] == 0 and not top_ok) or box[2] == self.w or box[3] == self.h):
            raise SystemExit(f"{name} touches the edge of its canvas {box}: make it smaller or the canvas bigger")
        return img


# ---------------------------------------------------------------- shapes

def leaf(x, y, length, width, ang, kind="oval", droop=0.0, n=22, skew=0.0):
    """A leaf from its base (x, y), heading `ang` radians clockwise from up. `droop` bends it towards the
    side it leans to (radians of extra turn at the tip); `skew` makes one half wider (real leaves aren't even)."""
    side = 1 if math.sin(ang) >= 0 else -1
    mid, hw = [(x, y)], []
    px, py = x, y
    step = length / n
    for i in range(1, n + 1):
        t = i / n
        a = ang + droop * side * t ** 1.6
        px, py = px + math.sin(a) * step, py - math.cos(a) * step
        mid.append((px, py))
    for i in range(n + 1):
        t = i / n
        if kind == "oval":
            w = math.sin(math.pi * t) ** 0.6
        elif kind == "lance":
            w = math.sin(math.pi * min(1, t * 1.02)) ** 0.85 * (1 - 0.15 * t)
        elif kind == "heart":  # rounded lobes and shoulders, pointed only towards the tip
            if t < 0.35:
                w = 0.82 + 0.18 * math.sin(math.pi / 2 * t / 0.35)
            else:
                w = (1 - ((t - 0.35) / 0.65) ** 1.7) ** 0.62
        elif kind == "blade":
            w = min(1, t * 5 + 0.2) * (1 - t ** 3.2) ** 0.75
        elif kind == "fiddle":  # narrow at the stalk, broad and rounded at the top, a slight waist
            w = (min(1, t * 1.6) ** 0.9) * (1 - max(0, (t - 0.72) / 0.28) ** 2.2) ** 0.5 * (1 - 0.1 * math.sin(math.pi * t * 1.6))
        elif kind == "fleshy":
            w = (1 - t ** 1.5) * min(1, t * 4 + 0.45)
        elif kind == "strap":
            w = min(1, t * 6 + 0.5) * (1 - t ** 6)
        hw.append(max(0.4, w * width / 2))
    left, right = [], []
    for i, (mx, my) in enumerate(mid):
        j = min(i, n - 1)
        tx, ty = mid[j + 1][0] - mid[j][0], mid[j + 1][1] - mid[j][1]
        lt = math.hypot(tx, ty) or 1
        nx, ny = -ty / lt, tx / lt
        left.append((mx + nx * hw[i] * (1 + skew), my + ny * hw[i] * (1 + skew)))
        right.append((mx - nx * hw[i] * (1 - skew), my - ny * hw[i] * (1 - skew)))
    return {"poly": left + right[::-1], "mid": mid, "hw": hw}


def curve(p0, p1, p2, n=16):
    return [((1 - t) ** 2 * p0[0] + 2 * (1 - t) * t * p1[0] + t * t * p2[0],
             (1 - t) ** 2 * p0[1] + 2 * (1 - t) * t * p1[1] + t * t * p2[1]) for t in (i / n for i in range(n + 1))]


def at(lf, t):
    """Point on a leaf's midline at fraction t, and the normal there."""
    mid = lf["mid"]
    i = min(len(mid) - 2, int(t * (len(mid) - 1)))
    tx, ty = mid[i + 1][0] - mid[i][0], mid[i + 1][1] - mid[i][1]
    lt = math.hypot(tx, ty) or 1
    return mid[i], (-ty / lt, tx / lt), lf["hw"][i]


def marbled(cells, rnd, amount, scale=3.0):
    """Cells chosen in soft blobs (like marbling), not scattered dots."""
    if not cells:
        return set()
    pool = sorted(cells)
    seeds = [rnd.choice(pool) for _ in range(max(1, int(len(cells) * amount / (scale * scale * 3))))]
    return {c for c in cells if any((c[0] - sx) ** 2 + ((c[1] - sy) * 1.4) ** 2 < scale ** 2 * rnd.uniform(0.6, 1.4)
                                    for sx, sy in seeds)}


# ---------------------------------------------------------------- colours

def leaf_ramp(rnd, base="#3f8a3c", young=False):
    """Each leaf a slightly different green; young leaves lighter and yellower."""
    b = shift(base, rnd.uniform(-0.012, 0.012), rnd.uniform(-0.05, 0.05), rnd.uniform(-0.04, 0.04))
    if young:
        b = shift(b, -0.03, -0.05, 0.12)
    return ramp(b)


STEM = ramp("#5b8a3e")
CREAM = ramp("#eeead2", warm=0.02)
WHITE = ramp("#f4f2ea")
YELLOW = ramp("#e2c45a")


# ---------------------------------------------------------------- species

def monstera(sp, rnd, var):
    sx, sy = SOIL
    # (lean, petiole height, leaf size, age 0=young..1=old)
    leaves = [(-1.0, 26, 27, 0.9), (0.95, 22, 25, 0.8), (-0.42, 48, 31, 1.0), (0.4, 42, 29, 0.95),
              (0.05, 58, 18, 0.35), (-0.12, 30, 12, 0.08)]
    leaves.sort(key=lambda l: -abs(l[0]))  # outer (back) leaves first
    albo_side = 1
    for lean, h, size, age in leaves:
        lean += rnd.uniform(-0.1, 0.1)
        h *= rnd.uniform(0.92, 1.08)
        bx = sx + rnd.uniform(-3, 3)
        tip = (bx + math.sin(lean) * h * 0.8, sy - math.cos(lean) * h)
        pet = curve((bx, sy), (bx + math.sin(lean) * h * 0.1, sy - h * 0.8), tip)
        sp.stroke(pet, STEM, 1, 4, separate=True)
        # the blade faces us, tipping outwards from the end of its petiole
        blade_ang = lean * 1.25 + (0.2 if lean >= 0 else -0.2) * age
        lf = leaf(tip[0], tip[1] + size * 0.22, size * 1.1, size * 0.95, blade_ang, "heart", droop=0.12 + 0.18 * age,
                  skew=rnd.uniform(-0.1, 0.1), n=28)
        rmp = leaf_ramp(rnd, "#357f38", young=age < 0.3)
        cells = sp.leaf(lf, rmp, back=abs(lean) > 0.8, gloss=0.06)
        if var and age > 0.3:  # 'Albo': a white half-moon on every grown leaf, sides alternating
            albo_side = -albo_side
            mid = lf["mid"]
            def side_of(c):
                best = min(range(len(mid)), key=lambda i: (c[0] - mid[i][0]) ** 2 + (c[1] - mid[i][1]) ** 2)
                j = min(best, len(mid) - 2)
                tx, ty = mid[j + 1][0] - mid[j][0], mid[j + 1][1] - mid[j][1]
                return (c[0] - mid[best][0]) * ty - (c[1] - mid[best][1]) * tx
            sp.recolour({c for c in cells if side_of(c) * albo_side > 0.3}, CREAM, 1)
        # fenestrations grow with age: deep open slits from the edge almost to the midrib, then holes
        slits = round(age * 3.4)
        for k in range(slits):
            t = 0.2 + 0.6 * (k + 0.5) / max(1, slits) + rnd.uniform(-0.04, 0.04)
            (mx, my), (nx, ny), w = at(lf, t)
            (mx2, my2), _, _ = at(lf, min(0.98, t + 0.07))
            for s_ in (-1, 1):
                if rnd.random() < 0.12:
                    continue
                depth = rnd.uniform(0.62, 0.82)
                edge = (mx2 + s_ * nx * (w + 2), my2 + s_ * ny * (w + 2))
                inner = (mx + s_ * nx * w * (1 - depth), my + s_ * ny * w * (1 - depth))
                sp.cut(sp.raster_line([edge, inner], 2 if size > 24 else 1))
            if age > 0.6 and 0 < k < slits - 1:  # a row of small holes near the midrib
                for s_ in (-1, 1):
                    if rnd.random() < 0.6:
                        hx, hy = mx + s_ * nx * w * 0.28, my + s_ * ny * w * 0.28
                        sp.cut({(round(hx), round(hy)), (round(hx), round(hy) - 1)})


def vine_path(rnd, side, hanging, length):
    """A vine from the crown over the rim. Hanging: straight down below the pot. Standing: down the pot's side,
    then along the surface the pot stands on."""
    sx, sy = SOIL
    rim = (sx + side * RIM_X, sy)
    start = (sx + side * rnd.uniform(4, 8), sy - 2)
    over = curve(start, (sx + side * (RIM_X - 2), sy - 6), rim, 8)
    if hanging:
        down = curve(rim, (rim[0] + side * 4, sy + length * 0.4), (rim[0] + side * rnd.uniform(0, 6), sy + length), 16)
        return over + down[1:]
    ground = sy + GROUND
    down = curve(rim, (rim[0] + side * 3, sy + GROUND * 0.6), (rim[0] + side * 7, ground), 10)
    along = curve((rim[0] + side * 7, ground), (rim[0] + side * (7 + length * 0.5), ground + 1),
                  (rim[0] + side * (7 + length), ground - rnd.uniform(0, 2)), 14)
    return over + down[1:] + along[1:]


def trailing(sp, rnd, var, base, kind, size, philo=False, hanging=False):
    sx, sy = SOIL
    var_ramp = YELLOW if not philo else ramp("#bcd65a")

    def variegate(lf, cells):
        if not var:
            return
        if philo:  # 'Brasil': a lime streak down the middle
            mid = lf["mid"]
            sp.recolour({c for c in cells if min((c[0] - mx) ** 2 + (c[1] - my) ** 2 for mx, my in mid) < 1.6},
                        var_ramp, 1)
        else:      # 'Marble Queen': heavy creamy marbling, about half of each leaf
            sp.recolour(marbled(cells, rnd, 1.3, 2.2), CREAM, 1)

    if hanging:
        vines = [(-1, rnd.uniform(46, 56)), (1, rnd.uniform(34, 44)), (-1, rnd.uniform(22, 30)),
                 (1, rnd.uniform(52, 62)), (1, rnd.uniform(16, 22))]
    else:
        vines = [(-1, rnd.uniform(26, 36)), (1, rnd.uniform(14, 22)), (1, rnd.uniform(30, 40))]
    for side, length in vines:
        pts = vine_path(rnd, side, hanging, length)
        sp.stroke(pts, STEM, 1, 4)
        t, k = 0.12, 0
        while t < 0.98:
            p = pts[int(t * (len(pts) - 1))]
            on_ground = not hanging and p[1] >= sy + GROUND - 2
            if on_ground:   # leaves lying on the surface: flat, pointing along the vine
                ang = side * rnd.uniform(1.3, 1.8) + (0.35 if k % 2 else -0.35) * side
                sz = size * rnd.uniform(0.75, 0.95)
                lf = leaf(p[0], p[1] + 1, sz, sz * (0.85 if not philo else 0.55), ang, kind, droop=-0.15 * side * 0,
                          skew=rnd.uniform(-0.15, 0.15))
            else:
                ang = side * (2.3 if k % 2 else 1.5) + rnd.uniform(-0.3, 0.3)
                sz = size * rnd.uniform(0.75, 1.0) * (1 - 0.2 * t)
                lf = leaf(p[0], p[1], sz, sz * (0.95 if not philo else 0.62), ang, kind, droop=0.5,
                          skew=rnd.uniform(-0.15, 0.15))
            cells = sp.leaf(lf, leaf_ramp(rnd, base, young=t > 0.88), back=k % 3 == 1)
            variegate(lf, cells)
            t += rnd.uniform(0.09, 0.14)
            k += 1
    crown = [(-0.85, 12), (0.8, 13), (-0.4, 22), (0.45, 20), (0.05, 28), (-0.15, 15), (0.25, 16)]
    rnd.shuffle(crown)
    crown.sort(key=lambda c: -abs(c[0]))
    for ang, h in crown:
        ang += rnd.uniform(-0.15, 0.15)
        h *= rnd.uniform(0.85, 1.15)
        base_pt = (sx + math.sin(ang) * h * 0.55, sy - h)
        sp.stroke(curve((sx, sy), (sx + math.sin(ang) * h * 0.2, sy - h * 0.6), base_pt), STEM, 1, 4)
        sz = size * rnd.uniform(1.15, 1.45)
        lf = leaf(base_pt[0], base_pt[1] + 2, sz, sz * (0.95 if not philo else 0.6), ang * 1.4, kind, droop=0.7,
                  skew=rnd.uniform(-0.15, 0.15))
        cells = sp.leaf(lf, leaf_ramp(rnd, base, young=h > 25), gloss=0.05)
        variegate(lf, cells)


def pothos(sp, rnd, var, hanging=False):
    trailing(sp, rnd, var, "#4f9a42", "heart", 11, hanging=hanging)


def philodendron(sp, rnd, var, hanging=False):
    trailing(sp, rnd, var, "#2f7438", "heart", 9, philo=True, hanging=hanging)


def snake_plant(sp, rnd, var):
    sx, sy = SOIL
    body = "#3f6b42"
    blades = [(-11, -0.2, 34, 9), (-6, -0.08, 52, 10), (-1, 0.03, 60, 11), (4, 0.12, 46, 10), (9, 0.24, 30, 8),
              (1, -0.15, 38, 9), (13, 0.32, 18, 7)]
    for dx, ang, h, w in blades:
        ang += rnd.uniform(-0.06, 0.06)
        h *= rnd.uniform(0.9, 1.08)
        bx = sx + dx * 0.8
        rmp = leaf_ramp(rnd, body)
        if var:  # 'Laurentii': golden margins
            lf = leaf(bx, sy, h, w, ang, "blade", droop=rnd.uniform(-0.05, 0.08), skew=rnd.uniform(-0.1, 0.1))
            sp.leaf(lf, ramp(shift("#d6bd4c", rnd.uniform(-0.01, 0.01))))
            lf2 = leaf(bx, sy - 1, h - 3, w * 0.62, ang, "blade", droop=0)
            cells = sp.leaf(lf2, rmp, separate=False)
        else:
            lf = leaf(bx, sy, h, w, ang, "blade", droop=rnd.uniform(-0.05, 0.08), skew=rnd.uniform(-0.1, 0.1))
            cells = sp.leaf(lf, rmp)
        # wavy grey-green cross bands, uneven like the real thing
        for k in range(int(h / 4)):
            y0 = sy - 3 - k * rnd.uniform(3.2, 4.6)
            band = {c for c in cells if abs(c[1] - (y0 + 1.2 * math.sin(c[0] * 0.9 + k))) < 0.7}
            sp.recolour(band, ramp(shift(body, 0.02, -0.18, 0.18)), 0)


def zz_plant(sp, rnd, var):
    sx, sy = SOIL
    stems = [(-0.75, 34), (-0.3, 50), (0.15, 56), (0.5, 44), (0.9, 26), (-0.05, 30)]
    for lean, h in stems:
        lean += rnd.uniform(-0.1, 0.1)
        h *= rnd.uniform(0.9, 1.1)
        tip = (sx + math.sin(lean) * h * 0.85, sy - math.cos(lean) * h)
        pts = curve((sx + lean * 3, sy), (sx + math.sin(lean) * h * 0.2, sy - h * 0.6), tip, 18)
        sp.stroke(pts, ramp("#58743a"), 2 if h > 40 else 1, 4)
        n = int(h / 7)
        for k in range(n):
            t = 0.3 + 0.7 * (k + 1) / n
            p = pts[int(t * (len(pts) - 1))]
            for s in (-1, 1):
                if k == n - 1 and s == 1:
                    s = 0
                ang = lean + s * rnd.uniform(0.8, 1.15) if s else lean
                lf = leaf(p[0], p[1], rnd.uniform(7, 9), rnd.uniform(4.5, 5.5), ang, "oval", droop=0.25 * s,
                          skew=rnd.uniform(-0.15, 0.15))
                cells = sp.leaf(lf, leaf_ramp(rnd, "#2c6233", young=t > 0.9), gloss=0.14)
                if var and rnd.random() < 0.4:
                    sp.recolour(cells, CREAM, 0)
                if s == 0:
                    break


def peace_lily(sp, rnd, var):
    sx, sy = SOIL
    leaves = [(-1.0, 30), (0.95, 32), (-0.6, 40), (0.55, 42), (-0.2, 46), (0.2, 44), (-0.4, 36), (0.75, 30)]
    rnd.shuffle(leaves)
    leaves.sort(key=lambda l: -abs(l[0]))
    for ang, h in leaves:
        ang += rnd.uniform(-0.1, 0.1)
        stem_top = (sx + math.sin(ang) * 8, sy - 10)
        sp.stroke([(sx, sy), stem_top], STEM, 1, 4)
        lf = leaf(stem_top[0], stem_top[1], h * rnd.uniform(0.75, 0.9), rnd.uniform(10, 13), ang * 1.2, "lance",
                  droop=rnd.uniform(0.7, 1.25), skew=rnd.uniform(-0.15, 0.15))
        cells = sp.leaf(lf, leaf_ramp(rnd, "#2f6e3c"), gloss=0.08)
        if var:  # 'Domino': bold white streaks running along the leaf, plus splashes
            mid = lf["mid"]
            for k in range(rnd.randint(2, 4)):
                off = rnd.uniform(-0.7, 0.7)
                t0, t1 = rnd.uniform(0.05, 0.4), rnd.uniform(0.55, 0.95)
                line = []
                for i in range(int(t0 * (len(mid) - 1)), int(t1 * (len(mid) - 1))):
                    (mx, my), (nx, ny), w = at(lf, i / (len(mid) - 1))
                    line.append((mx + nx * w * off, my + ny * w * off))
                if len(line) > 1:
                    sp.recolour(sp.raster_line(line) & cells, WHITE, 1)
            sp.recolour(marbled(cells, rnd, 0.5, 1.6), WHITE, 1)
    for lean, h in ((-0.12, 58), (0.28, 50), (-0.4, 44)):
        if rnd.random() < 0.25:
            continue
        lean += rnd.uniform(-0.05, 0.05)
        top = (sx + math.sin(lean) * h * 0.6, sy - h)
        sp.stroke(curve((sx, sy), (sx + math.sin(lean) * h * 0.2, sy - h * 0.5), top), STEM, 1, 5)
        spathe = leaf(top[0], top[1] + 7, 12, 8, lean * 0.5 + rnd.uniform(-0.2, 0.2), "oval", droop=0.15)
        sp.leaf(spathe, WHITE, light=0.08)
        spadix = sp.raster_line([(top[0], top[1] + 4), (top[0] + 0.5, top[1] + 0.5)], 2)
        for c in spadix:
            sp.put(c, ramp("#e6d690"), 6 + (c[0] < top[0]))


def fiddle_leaf(sp, rnd, var):
    sx, sy = SOIL
    trunk = ramp("#7d5f40")
    pts = curve((sx, sy), (sx - 3, sy - 30), (sx + 2, sy - 58), 20)
    sp.stroke(pts, trunk, 2, 4)
    t = 0.15
    side = rnd.choice((-1, 1))
    while t < 0.97:
        p = pts[int(t * (len(pts) - 1))]
        ang = side * rnd.uniform(0.7, 1.35) * (1.2 - t)
        size = rnd.uniform(19, 24) * (0.8 + 0.3 * (1 - abs(t - 0.65)))
        lf = leaf(p[0], p[1], size, size * 0.8, ang, "fiddle", droop=rnd.uniform(0.1, 0.35),
                  skew=rnd.uniform(-0.15, 0.15))
        rmp = leaf_ramp(rnd, "#3a7632", young=t > 0.85)
        cells = sp.leaf(lf, rmp, gloss=0.07)
        for k in range(1, 4):  # lighter side veins
            (mx, my), (nx, ny), w = at(lf, 0.25 + k * 0.2)
            for s in (-1, 1):
                sp.recolour(sp.raster_line([(mx, my), (mx + s * nx * w * 0.8, my + s * ny * w * 0.8 - 1.5)]) & cells,
                            rmp, 1.5)
        if var:  # big cream patches spreading in from the margins
            edge = {c for c in cells if sum(n in cells for n in ((c[0] + 2, c[1]), (c[0] - 2, c[1]), (c[0], c[1] + 2),
                                                                 (c[0], c[1] - 2))) < 4}
            seeds = [c for c in edge if rnd.random() < 0.08]
            patch = {c for c in cells if any((c[0] - a) ** 2 + (c[1] - b) ** 2 < rnd.uniform(6, 16) for a, b in seeds)}
            sp.recolour(patch, CREAM, 1)
        side = -side
        t += rnd.uniform(0.13, 0.2) * (1.2 - t * 0.5)
    lf = leaf(pts[-1][0], pts[-1][1] + 2, 15, 11, rnd.uniform(-0.15, 0.15), "fiddle", droop=0.1)
    sp.leaf(lf, leaf_ramp(rnd, "#3a7632", young=True))


def boston_fern(sp, rnd, var):
    sx, sy = SOIL
    n = 17
    fronds = []
    for k in range(n):
        ang = -1.55 + 3.1 * k / (n - 1) + rnd.uniform(-0.08, 0.08)
        fronds.append((abs(ang), ang))
    fronds.sort(reverse=True)  # outer, drooping fronds behind
    for _, ang in fronds:
        length = (30 + 10 * math.cos(ang)) * rnd.uniform(0.85, 1.12)
        droop = 1.1 + 0.6 * abs(math.sin(ang))
        rachis = leaf(sx + math.sin(ang) * 2, sy, length, 1, ang * 0.7, "strap", droop=droop * rnd.uniform(0.8, 1.1))
        rmp = leaf_ramp(rnd, "#4c9640", young=abs(ang) < 0.3)
        mid = rachis["mid"]
        for i in range(2, len(mid) - 1):  # leaflets along the frond, shrinking to the tip
            (x, y), (nx, ny), _ = at(rachis, i / (len(mid) - 1))
            t = i / len(mid)
            size = 4.2 * (1 - t ** 1.3) + 1.2
            for s in (-1, 1):
                end = (x + s * nx * size + (mid[i][0] - mid[i - 1][0]) * 0.7,
                       y + s * ny * size + (mid[i][1] - mid[i - 1][1]) * 0.7)
                for c in sp.raster_line([(x, y), end]):
                    lit = (s * nx * -0.7 + s * ny * -0.7) > 0
                    sp.put(c, rmp, 4.5 + (1.6 if lit else 0) + 1.2 * (1 - y / CH) + rnd.uniform(-0.6, 0.6))
        for c in sp.raster_line(mid):
            sp.put(c, rmp, 3)


def bird_of_paradise(sp, rnd, var):
    """Strelitzia reginae, from photos: an upright clump of long stalks with big paddle-shaped leaves (pale midrib, a
    few tears), a young leaf still rolled up, and the flower: a horizontal beak with an orange fan and a blue tongue.
    Grown unevenly: more leaves on one side, different heights, the flower off to one side."""
    sx, sy = SOIL
    lean_side = rnd.choice((-1, 1))
    leaves = [(-0.7, 26, 29), (0.62, 32, 31), (-0.34, 44, 33), (0.28, 50, 32), (0.06, 38, 27), (-1.0, 16, 22),
              (0.9 * lean_side, 22, 26), (0.45 * lean_side, 58, 30)]
    leaves = [(l * (1.15 if l * lean_side > 0 else 0.9), h, sz) for l, h, sz in leaves]
    leaves.sort(key=lambda l: -abs(l[0]))
    rib = ramp("#d8d4a2")
    stalk = ramp("#5f7f45")
    for lean, h, size in leaves:
        lean += rnd.uniform(-0.12, 0.12)
        h *= rnd.uniform(0.82, 1.15)
        size *= rnd.uniform(0.88, 1.1)
        top = (sx + math.sin(lean) * h * 0.9, sy - h)
        sp.stroke(curve((sx + lean * 4, sy), (sx + math.sin(lean) * h * rnd.uniform(0.15, 0.35), sy - h * 0.6), top),
                  stalk, 1, 4)
        lf = leaf(top[0], top[1] + 1, size, size * rnd.uniform(0.36, 0.44), lean * rnd.uniform(1.1, 1.6), "oval",
                  droop=rnd.uniform(0.1, 0.6), skew=rnd.uniform(-0.18, 0.18))
        rmp = leaf_ramp(rnd, "#4f7f4a")
        cells = sp.leaf(lf, rmp, gloss=0.08)
        sp.recolour(sp.raster_line(lf["mid"][1:-2]) & cells, rib, -1)
        for _ in range(rnd.randint(0, 3)):  # tears from the edge towards the midrib, along the side veins
            (mx, my), (nx, ny), w = at(lf, rnd.uniform(0.3, 0.85))
            s_ = rnd.choice((-1, 1))
            sp.cut(sp.raster_line([(mx + s_ * nx * (w + 1.5), my + s_ * ny * (w + 1.5) - 1.5),
                                   (mx + s_ * nx * w * rnd.uniform(0.2, 0.5), my + s_ * ny * w * rnd.uniform(0.2, 0.5))]))
    # a young leaf still rolled up like a spear
    yl = rnd.uniform(-0.12, 0.12)
    sp.stroke([(sx, sy), (sx + yl * 20, sy - 40)], stalk, 1, 4)
    sp.leaf(leaf(sx + yl * 20, sy - 39, 16, 3.2, yl * 1.2, "lance", droop=0.05), leaf_ramp(rnd, "#5f8f4c", young=True))
    # the flower: on its own stalk off to one side, a beak (spathe) pointing sideways, orange fan, blue tongue
    side = -lean_side
    fx, fy = sx + side * rnd.uniform(5, 10), sy - rnd.uniform(40, 50)
    sp.stroke(curve((sx + side * 2, sy), (sx + side * 3, sy - 26), (fx, fy)), stalk, 2, 4)
    beak = leaf(fx - side * 2, fy + 1, 19, 5, side * 1.42, "lance", droop=0.2)
    cells = sp.leaf(beak, ramp("#5a7d4c"))
    sp.recolour({c for c in cells if c[1] > fy}, ramp("#8a5a74"), 0)   # purple-red underside
    for ang, ln in ((-0.1, 13), (0.25, 15), (0.58, 12)):
        petal = leaf(fx + side * 3, fy - 1, ln * rnd.uniform(0.9, 1.1), 4, side * ang, "lance", droop=0.15)
        sp.leaf(petal, ramp("#f08a2c"), light=0.06, separate=False)
    tongue = leaf(fx + side * 4, fy - 1, 12, 3, side * 0.95, "lance", droop=0.1)
    sp.leaf(tongue, ramp("#3c5fc4"), separate=False)


def barrel_cactus(sp, rnd, var):
    """Golden barrel, from photos: a squat ball wider than tall, many tight ribs running into a flat woolly crown,
    covered in golden spines (so it reads golden-green), spine tips sticking out past the body."""
    sx, sy = SOIL
    body = ramp("#3f7a3c")
    gold = ramp("#e2bf55", warm=0.02)
    rx, ry = 22, 16
    cx, cy = sx, sy - ry + 4
    tilt, ribs = 0.62, 26
    pole_y = cy - ry * math.sin(tilt)
    for y in range(int(cy - ry) - 1, int(cy + ry) + 2):
        for x in range(int(cx - rx) - 1, int(cx + rx) + 2):
            u, v = (x - cx) / rx, (y - cy) / ry
            if u * u + v * v > 1:
                continue
            w = math.sqrt(max(0.0, 1 - u * u - v * v))
            by = v * math.cos(tilt) - w * math.sin(tilt)
            bz = v * math.sin(tilt) + w * math.cos(tilt)
            lon = math.atan2(u, bz)
            ridge = abs(((lon / (math.tau / ribs)) % 1) - 0.5) * 2
            light = max(0, -0.55 * u - 0.55 * v + 0.62 * w)
            b = 0.2 + 0.62 * light + rnd.uniform(-0.03, 0.03)
            near_top = max(0.0, -by)          # spines are densest towards the crown
            if ridge > 0.72 or (ridge > 0.45 and rnd.random() < 0.25 + 0.5 * near_top):
                sp.put((x, y), gold, 2 + 7 * b + 0.8 * near_top)
            else:
                sp.put((x, y), body, 1 + 7 * b - 0.6 * (1 - ridge))
    # spine tips poking out around the silhouette
    for k in range(70):
        a = rnd.uniform(-math.pi, 0.15)
        ex, ey = cx + math.cos(a) * rx, cy + math.sin(a) * ry
        ln = rnd.uniform(1.5, 3.2)
        tip = (ex + math.cos(a) * ln, ey + math.sin(a) * ln * 0.9)
        for c in sp.raster_line([(ex, ey), tip]):
            if c not in sp.cell:
                sp.put(c, gold, rnd.uniform(5, 8))
                sp.no_outline.add(c)
    # flat woolly crown, cream to yellow, with a few brown flower remnants
    for y in range(int(pole_y) - 3, int(pole_y) + 5):
        for x in range(int(cx) - 9, int(cx) + 10):
            e = ((x - cx) / 9) ** 2 + ((y - pole_y - 0.5) / 3.6) ** 2
            if e <= 1:
                sp.put((x, y), ramp("#ecd9a2"), 4 + 4 * (1 - e) + (1 if x < cx else 0) + rnd.uniform(-0.8, 0.8))
    for _ in range(5):
        c = (round(cx + rnd.uniform(-4, 4)), round(pole_y + rnd.uniform(-1, 1.5)))
        sp.put(c, ramp("#8a5a34"), 4)


def orchid(sp, rnd, var):
    sx, sy = SOIL
    for ang, ln, w in ((-1.85, 22, 11), (1.75, 24, 12), (-1.35, 19, 10), (1.3, 17, 9)):
        lf = leaf(sx + math.sin(ang) * 1.5, sy - 2, ln * rnd.uniform(0.9, 1.08), w, ang, "oval",
                  droop=rnd.uniform(0.3, 0.6), skew=rnd.uniform(-0.12, 0.12))
        sp.leaf(lf, leaf_ramp(rnd, "#3c7a3c"), gloss=0.12)
    root = curve((sx - 4, sy - 2), (sx - 12, sy + 2), (sx - 14, sy + 10), 10)  # a silvery aerial root
    sp.stroke(root, ramp("#a9b8a0"), 1, 5)
    spike = curve((sx + 1, sy - 4), (sx + 4, sy - 60), (sx + 24, sy - 52), 24)
    sp.stroke(spike, ramp("#5f7d3c"), 1, 4)
    petal = ramp("#f2cfe0", warm=0.02)
    lip = ramp("#c4497f")
    flowers = (0.5, 0.63, 0.75, 0.86)
    for k, t in enumerate(flowers):
        x, y = spike[int(t * (len(spike) - 1))]
        y += 5
        r = 5.2 - k * 0.5
        for a0 in (0, math.tau / 5, 2 * math.tau / 5, 3 * math.tau / 5, 4 * math.tau / 5):  # five petals
            pet = leaf(x, y, r, r * (0.95 if a0 in (math.tau / 5, 4 * math.tau / 5) else 0.6), a0 + rnd.uniform(-0.1, 0.1),
                       "oval", n=10)
            sp.leaf(pet, petal, light=0.05, separate=False)
        for c in sp.raster([(x + math.cos(a) * 1.6, y + 1 + math.sin(a) * 1.4) for a in
                            (q / 12 * math.tau for q in range(12))]):
            sp.put(c, lip, 5)
    for t in (0.94, 0.99):  # buds at the end of the spike
        x, y = spike[int(t * (len(spike) - 1))]
        for c in sp.raster([(x + math.cos(a) * 1.6, y + 2 + math.sin(a) * 1.8) for a in
                            (q / 10 * math.tau for q in range(10))]):
            sp.put(c, ramp("#cfe0b0"), 6)


def spider_plant(sp, rnd, var, hanging=False):
    sx, sy = SOIL
    n = 19
    order = sorted(range(n), key=lambda k: -abs(k - n / 2))
    for k in order:
        ang = -1.5 + 3.0 * k / (n - 1) + rnd.uniform(-0.07, 0.07)
        length = (24 + 10 * math.cos(ang)) * rnd.uniform(0.8, 1.15)
        lf = leaf(sx + math.sin(ang) * 2, sy, length, rnd.uniform(3.2, 4.2), ang * 0.55, "strap",
                  droop=rnd.uniform(1.3, 2.1) * (0.6 + abs(math.sin(ang))))
        cells = sp.leaf(lf, leaf_ramp(rnd, "#5aa04a", young=abs(ang) < 0.35), separate=True)
        if var:  # 'Vittatum': a creamy stripe down the middle
            sp.recolour({c for c in cells if any(abs(c[0] - mx) + abs(c[1] - my) < 0.9 for mx, my in lf["mid"])},
                        CREAM, 1)
    for side, reach in ((1, 30), (-1, 22)):  # runners with babies: dangling, or resting beside the pot
        if side == -1 and rnd.random() < 0.4:
            continue
        drop = rnd.uniform(36, 48) if hanging else GROUND - 2
        runner = curve((sx + side * 3, sy - 6), (sx + side * reach, sy - 18), (sx + side * (reach + 4), sy + drop), 18)
        sp.stroke(runner, ramp("#a8a86a"), 1, 5)
        bx, by = runner[-1]
        for a in (-1.1, -0.5, 0.0, 0.6, 1.2):
            lf = leaf(bx, by, rnd.uniform(5, 7), 2.4, a, "strap", droop=1.0 if hanging else 0.6)
            cells = sp.leaf(lf, leaf_ramp(rnd, "#5aa04a", young=True))
            if var:
                sp.recolour({c for c in cells if any(abs(c[0] - mx) + abs(c[1] - my) < 0.6 for mx, my in lf["mid"])},
                            CREAM, 1)


def rubber_plant(sp, rnd, var):
    sx, sy = SOIL
    pts = curve((sx, sy), (sx + 2, sy - 30), (sx - 1, sy - 56), 20)
    sp.stroke(pts, ramp("#5e3c30"), 2, 4)
    base = "#2c4936" if not var else "#4f7d4a"
    t, side = 0.14, rnd.choice((-1, 1))
    while t < 0.95:
        p = pts[int(t * (len(pts) - 1))]
        ang = side * rnd.uniform(0.6, 1.3) * (1.15 - t * 0.6)
        size = rnd.uniform(15, 19) * (0.85 + 0.2 * (1 - t))
        lf = leaf(p[0], p[1], size, size * 0.62, ang, "oval", droop=rnd.uniform(0.2, 0.55), skew=rnd.uniform(-0.1, 0.1))
        rmp = leaf_ramp(rnd, base)
        cells = sp.leaf(lf, rmp, gloss=0.2)
        if var:  # 'Tineke': cream and blush margins around a darker centre
            edge = {c for c in cells if sum(n in cells for n in ((c[0] + 1, c[1]), (c[0] - 1, c[1]), (c[0], c[1] + 1),
                                                                 (c[0], c[1] - 1), (c[0] + 2, c[1]), (c[0] - 2, c[1]))) < 6}
            sp.recolour(edge, CREAM, 1)
            sp.recolour({c for c in edge if rnd.random() < 0.25}, ramp("#e2b4b0"), 0)
        side = -side
        t += rnd.uniform(0.12, 0.18)
    top = pts[-1]
    sheath = leaf(top[0], top[1] + 1, 9, 3, rnd.uniform(-0.1, 0.1), "lance", droop=0.05)
    sp.leaf(sheath, ramp("#b8564e"), light=0.05)  # the new leaf's red sheath


def prayer_plant(sp, rnd, var):
    sx, sy = SOIL
    leaves = [(-1.45, 8), (1.4, 9), (-1.05, 16), (0.95, 15), (-0.55, 22), (0.5, 21), (-0.1, 26), (0.2, 14), (1.2, 4)]
    rnd.shuffle(leaves)
    leaves.sort(key=lambda l: -abs(l[0]))
    vein = ramp("#c4505a")
    blotch = ramp("#2f5a30")
    for ang, h in leaves:
        ang += rnd.uniform(-0.1, 0.1)
        base_pt = (sx + math.sin(ang) * 4, sy - h * 0.55)
        sp.stroke([(sx, sy), base_pt], STEM, 1, 4)
        ln = rnd.uniform(15, 19)
        lf = leaf(base_pt[0], base_pt[1], ln, ln * 0.58, ang * 1.15, "oval", droop=rnd.uniform(0.25, 0.6),
                  skew=rnd.uniform(-0.12, 0.12))
        cells = sp.leaf(lf, leaf_ramp(rnd, "#86b860"), gloss=0.05)
        sp.recolour(sp.raster_line(lf["mid"][1:-2]) & cells, vein, 0)
        for k in range(1, 5):  # red herringbone veins and dark blotches between them
            (mx, my), (nx, ny), w = at(lf, 0.18 + k * 0.17)
            (mx2, my2), _, _ = at(lf, 0.26 + k * 0.17)
            for s in (-1, 1):
                sp.recolour(sp.raster_line([(mx, my), (mx2 + s * nx * w * 0.85, my2 + s * ny * w * 0.85)]) & cells, vein,
                            -1)
                c = (round(mx + s * nx * w * 0.55), round(my + s * ny * w * 0.55))
                sp.recolour({c, (c[0] + 1, c[1])} & cells, blotch, 0)


def aloe(sp, rnd, var):
    def rosette(cx, scale):
        spears = [(-1.2, 22, 8), (1.15, 23, 8), (-0.75, 34, 9), (0.8, 31, 9), (-0.35, 44, 9), (0.3, 46, 9),
                  (0.0, 30, 8), (-0.55, 18, 7)]
        rnd.shuffle(spears)
        spears.sort(key=lambda s: -abs(s[0]))
        for ang, h, w in spears:
            ang += rnd.uniform(-0.08, 0.08)
            lf = leaf(cx + ang * 3 * scale, SOIL[1], h * scale * rnd.uniform(0.9, 1.08), w * scale, ang, "blade",
                      droop=rnd.uniform(0.15, 0.55) * (1 if abs(ang) > 0.2 else 0.3), skew=rnd.uniform(-0.1, 0.1))
            rmp = ramp(shift("#7ea68c", rnd.uniform(-0.01, 0.01), rnd.uniform(-0.04, 0.04), rnd.uniform(-0.04, 0.04)))
            cells = sp.leaf(lf, rmp)
            sp.recolour(marbled(cells, rnd, 0.2, 0.9), ramp("#dfe9df"), 0)  # white speckles
            for t in (0.25, 0.4, 0.55, 0.7):  # tiny pale teeth on the margins
                (mx, my), (nx, ny), ww = at(lf, t)
                s = 1 if t * 10 % 2 < 1 else -1
                sp.put((round(mx + s * nx * (ww + 0.8)), round(my + s * ny * (ww + 0.8))), rmp, 7)
    rosette(SOIL[0] + 16, 0.45)  # a pup beside the mother plant
    rosette(SOIL[0] - 2, 1.0)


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
    "bird-of-paradise": ("Bird of paradise", "Strelitzia reginae", bird_of_paradise, None,
                         "Bright light with some direct sun. Water when the top few cm are dry."),
    "golden-barrel-cactus": ("Golden barrel cactus", "Echinocactus grusonii", barrel_cactus, None,
                             "Full sun. Water sparingly; barely at all in winter."),
    "moth-orchid": ("Moth orchid", "Phalaenopsis", orchid, None,
                    "Bright indirect light. Soak the bark weekly, then let it drain."),
    "heartleaf-philodendron": ("Heartleaf philodendron", "Philodendron hederaceum", philodendron, "Brasil",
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


# ---------------------------------------------------------------- pots (seen slightly from above)

POT_COLOURS = {
    "terracotta": {"natural": "#c4673f", "whitewashed": "#e2cdb8", "dark": "#7d4c38"},
    "ceramic": {"white": "#eceae2", "sage": "#9fb99b", "blush": "#e6b5ae", "sky": "#9fc0d6", "charcoal": "#55585e",
                "mustard": "#d4ac4c"},
    "basket": {"natural": "#c8a06c", "white": "#e7dfcd", "dark": "#74583a"},
    "hanging": {"white": "#eceae2", "terracotta": "#c4673f", "sage": "#9fb99b", "blush": "#e6b5ae"},
}
SOIL_RAMP = ramp("#5c3f2c")
POT_W = 44
RIM_RY = 4.0   # half-height of the rim ellipse


def pot(style, colour, seed):
    """Returns (pot image, lip image, soil point). The plant goes between the two images."""
    rnd = random.Random(seed)
    rmp = ramp(colour)
    hang = style == "hanging"
    rope_h = 0
    h = 44 + rope_h
    body_sp, lip_sp = Sprite(POT_W + 8, h), Sprite(POT_W + 8, h)
    cx = (POT_W + 8) / 2
    top = 3 + rope_h + RIM_RY            # centre line of the rim ellipse
    rim_rx = POT_W / 2 - 1
    lip_h = {"terracotta": 5, "ceramic": 2, "basket": 3, "hanging": 2}[style]
    depth = {"terracotta": 30, "ceramic": 29, "basket": 29, "hanging": 20}[style]

    def half_width(y):  # body silhouette by depth below the rim
        t = (y - top) / depth
        if style == "terracotta":
            return rim_rx - 1.5 - 5.5 * t
        if style == "ceramic":
            return rim_rx - 1 - 2.5 * t ** 3 - (5 * (t - 0.8) / 0.2 if t > 0.8 else 0)
        if style == "basket":
            return rim_rx - 0.5 - 3.5 * t + 0.8 * math.sin(math.pi * t)
        return (rim_rx - 1) * math.sqrt(max(0, 1 - t ** 2)) * 1.02

    def cylinder(spr, x, y, w, extra=0.0):
        u = (x - cx) / max(1, w)                     # -1 (left) .. 1 (right); light from the left
        b = 0.58 - 0.38 * u - 0.18 * u * u + extra
        return 1 + b * 8

    # body (below the rim)
    bottom = top + depth
    for y in range(int(top), int(bottom) + 1):
        w = half_width(y)
        if w <= 0.5:
            continue
        ellipse_bottom = top + RIM_RY * math.sqrt(max(0, 1 - 0))
        for x in range(int(cx - w), int(cx + w) + 1):
            # rounded bottom edge: follow an ellipse at the base
            yb = bottom - RIM_RY * 0.7 * (1 - math.sqrt(max(0, 1 - ((x - cx) / w) ** 2)))
            if y > yb:
                continue
            tone = cylinder(body_sp, x, y, w, -0.08 - 0.12 * ((y - top) / depth))
            if y < top + lip_h + 2:
                tone -= 1.5                          # shadow under the rim
            if style == "terracotta" and rnd.random() < 0.06:
                tone += rnd.choice((-1, 1))         # clay speckle
            if style == "basket":
                row = int((y - top) / 3)
                tone += (-1.6 if (x + row * 2) % 5 in (0, 1) else 0.4) + (-1.2 if (y - top) % 3 == 0 else 0)
            if style in ("ceramic", "hanging") and abs((x - cx) / w + 0.45) < 0.08 and y < bottom - 4:
                tone += 1.6                          # glaze shine
            body_sp.put((x, y), rmp, tone)
    # inside of the rim (back) and the soil
    for y in range(int(top - RIM_RY) - 1, int(top + RIM_RY) + 2):
        for x in range(int(cx - rim_rx) - 1, int(cx + rim_rx) + 2):
            e = ((x - cx) / rim_rx) ** 2 + ((y - top) / RIM_RY) ** 2
            if e <= 1:
                inner = ((x - cx) / (rim_rx - 2.5)) ** 2 + ((y - top) / (RIM_RY - 1.2)) ** 2
                if inner <= 1:
                    tone = 3.2 + 1.5 * (1 - (y - top + RIM_RY) / (2 * RIM_RY)) * 0 + rnd.uniform(-0.8, 0.8)
                    if y < top - RIM_RY + 2.2:
                        body_sp.put((x, y), rmp, 2.5)      # the inner wall at the back
                    else:
                        body_sp.put((x, y), SOIL_RAMP, tone + (1 if (x + y) % 4 == 0 else 0))
                elif y <= top:
                    body_sp.put((x, y), rmp, cylinder(body_sp, x, y, rim_rx, 0.15))   # back rim
    # front of the rim: the lip, drawn over the plant
    for y in range(int(top - 1), int(top + RIM_RY + lip_h) + 1):
        for x in range(int(cx - rim_rx) + 1, int(cx + rim_rx)):  # stays inside the pot's outline
            e_top = ((x - cx) / rim_rx) ** 2 + ((y - top) / RIM_RY) ** 2
            e_low = ((x - cx) / rim_rx) ** 2 + ((y - top - lip_h) / RIM_RY) ** 2
            inner = ((x - cx) / (rim_rx - 2.5)) ** 2 + ((y - top) / (RIM_RY - 1.2)) ** 2
            if (e_low <= 1 and y >= top) and inner > 1 or (e_top <= 1 and y > top and inner > 1):
                ext = 0.2 if e_top <= 1 and y <= top + RIM_RY - 0.5 and inner > 1 and y < top + 2 else 0.05
                tone = cylinder(lip_sp, x, y, rim_rx, ext)
                if style == "basket" and (x + y) % 3 == 0:
                    tone -= 1.4                      # braided rim
                lip_sp.put((x, y), rmp, tone)
    return body_sp.image(f"pot {style} {colour}"), lip_sp.image(f"lip {style} {colour}", outline=False), (round(cx), round(top))


TRAILING = {"pothos", "heartleaf-philodendron", "spider-plant"}   # get a version for hanging planters
ROPE = ramp("#b8a074")


def rope_line(sp, p0, p1):
    """A 2-pixel twisted jute rope from p0 to p1: the twist shows as light and dark diagonal steps."""
    n = int(max(abs(p1[0] - p0[0]), abs(p1[1] - p0[1]))) + 1
    for i in range(n + 1):
        t = i / n
        x, y = p0[0] + (p1[0] - p0[0]) * t, p0[1] + (p1[1] - p0[1]) * t
        for j in (0, 1):
            tone = 4.5 + (1.8 if (i + j) % 3 == 0 else 0) - (1.2 if j == 1 else 0)
            sp.put((round(x) + j, round(y)), ROPE, tone)


def ropes_for(info, plants_dir, stem):
    """Rope layers for this plant in a hanging planter. Three ropes from the rim (left, right, front) meet in a knot
    above the plant's top; a hanger runs up from the knot. Back = behind the plant, front = in front of it."""
    top = -info["soil"][1]                      # plant top, relative to the soil point
    knot = min(top - 6, -22)
    y0 = knot - 16                              # the image starts a little above the knot (the hanger)
    w = 2 * RIM_X + 10
    ox, oy = w // 2, -y0                        # soil point inside the rope images
    back, front = Sprite(w, oy + 10), Sprite(w, oy + 10)
    kx, ky = ox, oy + knot
    rope_line(back, (ox - RIM_X + 1, oy), (kx - 1, ky))
    rope_line(back, (ox + RIM_X - 2, oy), (kx, ky))
    rope_line(back, (kx - 1, ky), (kx - 1, 1))  # the hanger, up to the top of the image (the app extends it)
    # the front rope ties on to one side of the rim's front, never the middle (it would hide the stem)
    rnd = random.Random(stem + "rope")
    dx = rnd.choice((-1, 1)) * rnd.uniform(7, RIM_X - 5)
    fy = oy + RIM_RY * math.sqrt(max(0, 1 - (dx / RIM_X) ** 2))
    rope_line(front, (ox + dx - 0.5, fy), (kx - 1, ky + 2))
    for c in front.raster([(kx + math.cos(a) * 2.6, ky + math.sin(a) * 2.2) for a in
                           (k / 14 * math.tau for k in range(14))]):
        front.put(c, ROPE, 5 + (1.5 if c[0] < kx else 0) - (1 if c[1] > ky else 0))   # the knot
    b_img = back.image(stem + " ropes", top_ok=True)   # the hanger runs off the top on purpose
    f_img = front.image(stem + " front rope")
    b_img.save(plants_dir / f"{stem}-ropes-back.png")
    f_img.save(plants_dir / f"{stem}-ropes-front.png")
    return {"back": f"plants/{stem}-ropes-back.png", "front": f"plants/{stem}-ropes-front.png", "soil": [ox, oy]}


def main():
    plants_dir, pots_dir = OUT / "plants", OUT / "pots"
    for d in (plants_dir, pots_dir):
        d.mkdir(exist_ok=True)
        for f in d.glob("*.png"):
            f.unlink()
    meta = {"plants": {}, "pots": {}}
    for sid, (name, latin, build, variegated, tip) in SPECIES.items():
        entry = {"name": name, "latin": latin, "tip": tip, "variegated": variegated, "images": {}}
        modes = [False, True] if sid in TRAILING else [False]
        for var, hanging in [(v, h) for v in ([False, True] if variegated else [False]) for h in modes]:
            sp = Sprite()
            if hanging:
                build(sp, random.Random(sid + ("v" if var else "")), var, hanging=True)
            else:
                build(sp, random.Random(sid + ("v" if var else "")), var)
            img = sp.image(sid)
            box = img.getbbox()
            stem = f"{sid}{'-variegated' if var else ''}{'-hanging' if hanging else ''}"
            split = SOIL[1] + 2   # rows below this hang in front of the pot
            upper = img.crop((box[0], box[1], box[2], split))
            upper.save(plants_dir / f"{stem}.png")
            info = {"file": f"plants/{stem}.png", "soil": [SOIL[0] - box[0], SOIL[1] - box[1]]}
            if box[3] > split:
                img.crop((box[0], split, box[2], box[3])).save(plants_dir / f"{stem}-hang.png")
                info["hang"] = f"plants/{stem}-hang.png"
            if hanging or sid not in TRAILING:
                info["ropes"] = ropes_for(info, plants_dir, stem)
            entry["images"][("variegated" if var else "plain") + ("-hanging" if hanging else "")] = info
        meta["plants"][sid] = entry
    for style, colours in POT_COLOURS.items():
        meta["pots"][style] = {}
        for cname, chex in colours.items():
            body, lip, soil = pot(style, chex, style + cname)
            body.save(pots_dir / f"{style}-{cname}.png")
            lip.save(pots_dir / f"{style}-{cname}-lip.png")
            meta["pots"][style][cname] = {"file": f"pots/{style}-{cname}.png", "lip": f"pots/{style}-{cname}-lip.png",
                                          "soil": list(soil), "hex": chex,
                                          "bottom": body.getbbox()[3]}   # last drawn row + 1 (where it stands)
            if style == "hanging":  # where the three ropes tie on: left and right of the rim, and its front
                meta["pots"][style][cname]["ropes"] = [[soil[0] - RIM_X + 1, soil[1]], [soil[0] + RIM_X - 1, soil[1]],
                                                       [soil[0], soil[1] + round(RIM_RY)]]
    tile = Sprite(4, 3)   # repeats upwards from the top of a back-rope image to the top of the screen
    for i in range(3):
        for j in (0, 1):
            tile.put((1 + j, i), ROPE, 4.5 + (1.8 if (i + j) % 3 == 0 else 0) - (1.2 if j == 1 else 0))
    tile_img = Image.new("RGBA", (4, 3), (0, 0, 0, 0))
    for (x, y), (rr, t) in tile.cell.items():
        tile_img.putpixel((x, y), rr[t])
    for y in range(3):  # soft outline either side of the hanger, as in the rope images
        tile_img.putpixel((0, y), ROPE[max(0, 3)])
        tile_img.putpixel((3, y), ROPE[1])
    tile_img.save(pots_dir / "rope-tile.png")
    meta["rope_tile"] = "pots/rope-tile.png"
    (OUT / "pixel-art.json").write_text(json.dumps(meta, indent=2) + "\n")
    print("drew", len(meta["plants"]), "plants and", sum(len(v) for v in meta["pots"].values()), "pots")


if __name__ == "__main__":
    main()
