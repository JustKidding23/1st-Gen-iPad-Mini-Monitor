#!/usr/bin/env python3
"""Draws the plant library: every species in three art styles (minimal, sketch, pixel), plain and variegated.

Each species is described once as shapes (leaves, stems, flowers...) in "plant units": a 200 x 300 box whose
bottom centre (100, 300) is where the plant meets the soil. Three renderers then draw the same shapes:
  minimal  flat colour shapes, smooth
  sketch   soft watercolour-like fills under a wobbly pencil outline
  pixel    the shapes drawn small without smoothing, then outlined pixel by pixel

Output: themes/plants/<species>/<style>[-variegated].png and themes/plants/plants.json.
Run from the repository folder: python3 themes/plants/make_plants.py [species ...]   (Pillow, pycairo)
Randomness is seeded per species, so the output is the same on every run.
"""
import json
import math
import random
import sys
from pathlib import Path

import cairo
from PIL import Image

OUT = Path(__file__).resolve().parent
W, H = 260, 460          # plant units; below the soil there is room for leaves that hang over the pot
BASE = (130, 300)        # soil point


def rgb(h):
    h = h.lstrip("#")
    return tuple(int(h[i:i + 2], 16) / 255 for i in (0, 2, 4))


def mix(h, other, t):
    a, b = rgb(h), rgb(other)
    return "#" + "".join(f"{round((x * (1 - t) + y * t) * 255):02x}" for x, y in zip(a, b))


# ---------------------------------------------------------------- geometry helpers

class Shape:
    """A filled polygon or a stroked line, with a colour role from the species palette."""

    def __init__(self, role, pts, kind="fill", width=2.0):
        self.role, self.pts, self.kind, self.width = role, pts, kind, width


def rotate(pts, ox, oy, ang):
    c, s = math.cos(ang), math.sin(ang)
    return [(ox + (x - ox) * c - (y - oy) * s, oy + (x - ox) * s + (y - oy) * c) for x, y in pts]


def leaf(x, y, length, width, ang, profile="lance", n=28, tip_curl=0.0):
    """A leaf from its base (x, y), pointing `ang` radians clockwise from straight up."""
    left, right = [], []
    for i in range(n + 1):
        t = i / n
        if profile == "lance":
            w = math.sin(math.pi * t) ** 0.8
        elif profile == "oval":
            w = math.sin(math.pi * t) ** 0.5
        elif profile == "heart":
            w = math.sin(math.pi * min(1, t * 1.15)) ** 0.6 * (1 + 0.5 * max(0, 0.3 - t) / 0.3)
        elif profile == "sword":
            w = min(1, t * 8) * (1 - t ** 4) ** 0.7
        elif profile == "fleshy":  # thick pointed succulent leaf
            w = math.sin(math.pi * min(1, t * 0.85 + 0.08)) ** 0.7 * (1 - t ** 3)
        else:
            raise ValueError(profile)
        bend = tip_curl * t * t * length
        left.append((x - w * width / 2 + bend, y - t * length))
        right.append((x + w * width / 2 + bend, y - t * length))
    return rotate(left + right[::-1], x, y, ang)


def curve(p0, p1, p2, n=20):
    """Points on a quadratic curve."""
    return [((1 - t) ** 2 * p0[0] + 2 * (1 - t) * t * p1[0] + t * t * p2[0],
             (1 - t) ** 2 * p0[1] + 2 * (1 - t) * t * p1[1] + t * t * p2[1]) for t in (i / n for i in range(n + 1))]


def stem(pts, width, role="stem"):
    return Shape(role, pts, "line", width)


def along(pts, t):
    """Point and direction (radians, clockwise from up) at fraction t along a polyline."""
    i = min(len(pts) - 2, int(t * (len(pts) - 1)))
    (x0, y0), (x1, y1) = pts[i], pts[i + 1]
    f = t * (len(pts) - 1) - i
    return (x0 + (x1 - x0) * f, y0 + (y1 - y0) * f), math.atan2(x1 - x0, -(y1 - y0))


# ---------------------------------------------------------------- species

def heart_blade(size):
    """A heart-shaped leaf in local coordinates: tip up, lobes hanging below the notch at (0, 0)."""
    pts = []
    k = size / 29
    for i in range(48):
        t = i / 48 * math.tau
        x = 16 * math.sin(t) ** 3
        y = 13 * math.cos(t) - 5 * math.cos(2 * t) - 2 * math.cos(3 * t) - math.cos(4 * t)
        pts.append((x * k * 1.18, (y - 5) * k))  # a little wider than a playing-card heart  # canvas y down: lobes below, tip above; notch moved to (0, 0)
    return pts


def half_width(pts, y):
    near = [abs(x) for x, py in pts if abs(py - y) < 3]
    return max(near) if near else 0


def place(pts, ox, oy, ang):
    return rotate([(ox + x, oy + y) for x, y in pts], ox, oy, ang)


def monstera(rnd, variegated):
    shapes = []
    leaves = [(-0.85, 105, 74), (0.75, 125, 86), (-0.25, 185, 100), (0.3, 215, 82)]
    for ang, height, size in leaves:
        bx, by = BASE[0] + rnd.uniform(-5, 5), BASE[1]
        tip = (bx + math.sin(ang) * height * 0.85, by - math.cos(ang) * height)
        petiole = curve((bx, by), (bx + math.sin(ang) * height * 0.2, by - height * 0.7), tip)
        shapes.append(stem(petiole, 4.0))
        blade_ang = ang * 1.15
        local = heart_blade(size)
        group = [Shape("leaf" if size > 85 else "leaf2", place(local, *tip, blade_ang))]
        shapes.append(group)  # a layer of its own: its slits must not cut the leaves behind it
        if variegated and rnd.random() < 0.75:  # 'Albo': half the blade creamy white
            top = min(y for _, y in local)
            half = [(0, top)] + [p for p in local if p[0] >= 0] + [(0, 0)]
            group.append(Shape("var", place(half, *tip, blade_ang)))
        top = min(y for _, y in local)
        group.append(Shape("vein", place([(0, 0), (0, top * 0.92)], *tip, blade_ang), "line", 1.4))
        # fenestrations: slits in from the edge, angled towards the tip, plus a few holes by the midrib
        for k in range(4):
            y = top * (0.12 + k * 0.2)
            hw = half_width(local, y)
            for side in (-1, 1):
                slit = [(side * hw * 1.1, y + size * 0.03), (side * hw * 0.3, y - size * 0.05)]
                group.append(Shape("cut", place(slit, *tip, blade_ang), "line", size * 0.075))
                if k in (1, 2) and size > 80:  # oval holes between the slits, near the midrib
                    hole = [(side * hw * 0.17 + math.cos(a) * size * 0.035, y - size * 0.1 + math.sin(a) * size * 0.05)
                            for a in (j / 12 * math.tau for j in range(12))]
                    group.append(Shape("cut", place(hole, *tip, blade_ang)))
    return shapes


def snake_plant(rnd, variegated):
    shapes = []
    blades = [(-0.32, 190, 30), (-0.12, 250, 34), (0.08, 280, 36), (0.26, 220, 32), (-0.22, 140, 28),
              (0.4, 150, 26), (0.0, 170, 30)]
    for ang, length, width in blades:
        bx = BASE[0] + ang * 70
        blade = leaf(bx, BASE[1], length, width, ang * 0.5, "sword", 30, tip_curl=rnd.uniform(-0.02, 0.02))
        shapes.append(Shape("leaf" if length > 180 else "leaf2", blade))
        if variegated:  # 'Laurentii': yellow edges, drawn as a slimmer dark blade on top
            shapes[-1].role = "var"
            shapes.append(Shape("leaf" if length > 180 else "leaf2",
                                leaf(bx, BASE[1] - 4, length * 0.95, width * 0.62, ang * 0.5, "sword", 30)))
        for k in range(2, 12):  # zigzag dark bands across the blade
            t = k / 13
            y = BASE[1] - t * length
            pts = [(bx - width * 0.28, y), (bx - width * 0.1, y - 4), (bx + width * 0.1, y), (bx + width * 0.28, y - 4)]
            shapes.append(Shape("band", rotate(pts, bx, BASE[1], ang * 0.5), "line", 2.2))
    return shapes


def echeveria(rnd, variegated):
    """A rosette seen from the side: wide outer leaves, upright inner ones, short front leaves last."""
    shapes = [Shape("leaf2", [(BASE[0] + math.cos(a) * 34, BASE[1] - 16 + math.sin(a) * 12)
                              for a in (j / 20 * math.tau for j in range(20))])]
    bx, by = BASE[0], BASE[1] - 12
    rings = [(9, 1.5, 74, 36, "leaf2"), (7, 1.15, 62, 32, "leaf"), (5, 0.75, 50, 29, "leaf"), (3, 0.3, 36, 25, "leaf")]
    for count, spread, length, width, role in rings:
        for i in range(count):
            a = -spread + 2 * spread * i / (count - 1)
            ln = length * (0.85 + 0.15 * math.cos(a)) * rnd.uniform(0.95, 1.05)
            lf = leaf(bx + math.sin(a) * 8, by, ln, width, a, "fleshy", 22)
            shapes.append(Shape(role, lf))
            if length >= 60:  # blushing tips: the last fifth of the leaf in pink
                n = len(lf) // 2
                tipzone = lf[n - 4:n + 5]
                shapes.append(Shape("flower", tipzone))
    for a in (-1.75, -1.25, 1.25, 1.75):  # front leaves reaching out and slightly down
        shapes.append(Shape("leaf", leaf(bx + math.sin(a) * 4, by + 4, 58, 32, a, "fleshy", 22)))
    return shapes


SPECIES = {
    "monstera": {
        "name": "Monstera", "latin": "Monstera deliciosa", "build": monstera, "variegated": "Albo",
        "tip": "Bright indirect light. Water when the top few cm of soil are dry.",
        "palette": {"leaf": "#2e7d32", "leaf2": "#1f5e25", "stem": "#3f7f3a", "vein": "#a5d6a7", "var": "#f4f1de",
                    "cut": "#000000"},
    },
    "snake-plant": {
        "name": "Snake plant", "latin": "Dracaena trifasciata", "build": snake_plant, "variegated": "Laurentii",
        "tip": "Thrives on neglect. Let the soil dry out completely between waterings.",
        "palette": {"leaf": "#3d6b3f", "leaf2": "#2f5733", "band": "#22402a", "var": "#e3c84f"},
    },
    "echeveria": {
        "name": "Echeveria", "latin": "Echeveria elegans", "build": echeveria, "variegated": None,
        "tip": "Full sun and gritty soil. Water deeply, then let it dry out.",
        "palette": {"leaf": "#9cc5b4", "leaf2": "#7aa898", "flower": "#e8a0b4"},
    },
}


# ---------------------------------------------------------------- renderers

def path(cr, pts, close=True):
    cr.move_to(*pts[0])
    for p in pts[1:]:
        cr.line_to(*p)
    if close:
        cr.close_path()


def draw_flat(cr, shapes, palette, aa=True):
    """Minimal style: flat fills; also the base drawing for pixel art. A list inside `shapes` is a layer."""
    cr.set_antialias(cairo.ANTIALIAS_DEFAULT if aa else cairo.ANTIALIAS_NONE)
    for s in shapes:
        if isinstance(s, list):
            cr.push_group()
            draw_flat(cr, s, palette, aa)
            cr.pop_group_to_source()
            cr.paint()
            continue
        if s.role == "cut":
            cr.set_operator(cairo.OPERATOR_CLEAR)
        else:
            cr.set_operator(cairo.OPERATOR_OVER)
            cr.set_source_rgb(*rgb(palette[s.role]))
        if s.kind == "fill":
            path(cr, s.pts)
            cr.fill()
        else:
            cr.set_line_width(s.width)
            cr.set_line_cap(cairo.LINE_CAP_ROUND)
            cr.set_line_join(cairo.LINE_JOIN_ROUND)
            path(cr, s.pts, close=False)
            cr.stroke()
    cr.set_operator(cairo.OPERATOR_OVER)


def render_minimal(shapes, palette, scale=2.0):
    s = cairo.ImageSurface(cairo.FORMAT_ARGB32, int(W * scale), int(H * scale))
    cr = cairo.Context(s)
    cr.scale(scale, scale)
    draw_flat(cr, shapes, palette)
    return s


def wobble(pts, rnd, amount):
    return [(x + rnd.uniform(-amount, amount), y + rnd.uniform(-amount, amount)) for x, y in pts]


def render_sketch(shapes, palette, rnd, scale=2.0):
    s = cairo.ImageSurface(cairo.FORMAT_ARGB32, int(W * scale), int(H * scale))
    cr = cairo.Context(s)
    cr.scale(scale, scale)
    cr.set_line_cap(cairo.LINE_CAP_ROUND)
    cr.set_line_join(cairo.LINE_JOIN_ROUND)
    draw_sketch(cr, shapes, palette, rnd)
    return s


def draw_sketch(cr, shapes, palette, rnd):
    pencil = (0.23, 0.23, 0.23)
    for sh in shapes:
        if isinstance(sh, list):
            cr.push_group()
            draw_sketch(cr, sh, palette, rnd)
            cr.pop_group_to_source()
            cr.paint()
            continue
        if sh.role == "cut":
            cr.set_operator(cairo.OPERATOR_CLEAR)
            cr.set_line_width(sh.width)
            path(cr, sh.pts, close=False)
            cr.stroke()
            cr.set_operator(cairo.OPERATOR_OVER)
            cr.set_source_rgba(*pencil, 0.7)  # pencil edge along the slit
            cr.set_line_width(0.8)
            path(cr, wobble(sh.pts, rnd, 0.6), close=False)
            cr.stroke()
            continue
        colour = rgb(mix(palette[sh.role], "#ffffff", 0.12))
        if sh.kind == "fill":
            # watercolour: two slightly offset translucent washes, darker where they overlap
            for dx, dy, a in ((1.2, 0.8, 0.55), (-0.6, -0.4, 0.55)):
                cr.set_source_rgba(*colour, a)
                path(cr, [(x + dx, y + dy) for x, y in sh.pts])
                cr.fill()
            if sh.role in ("leaf2", "band"):  # light hatching on shaded parts
                cr.save()
                path(cr, sh.pts)
                cr.clip()
                cr.set_source_rgba(*pencil, 0.18)
                cr.set_line_width(0.6)
                xs = [p[0] for p in sh.pts]
                ys = [p[1] for p in sh.pts]
                for k in range(int(min(xs) - 60), int(max(xs)), 5):
                    cr.move_to(k, max(ys))
                    cr.line_to(k + 60, min(ys))
                cr.stroke()
                cr.restore()
            for passes in range(2):  # pencil outline, twice, wobbling
                cr.set_source_rgba(*pencil, 0.75 if passes == 0 else 0.4)
                cr.set_line_width(1.1 if passes == 0 else 0.7)
                path(cr, wobble(sh.pts, rnd, 0.7))
                cr.stroke()
        else:
            cr.set_source_rgba(*colour, 0.85)
            cr.set_line_width(sh.width)
            path(cr, sh.pts, close=False)
            cr.stroke()
            if sh.width > 3:
                cr.set_source_rgba(*pencil, 0.55)
                cr.set_line_width(0.8)
                for off in (-sh.width / 2, sh.width / 2):
                    path(cr, wobble([(x + off, y) for x, y in sh.pts], rnd, 0.5), close=False)
                    cr.stroke()


def render_pixel(shapes, palette, height=96):
    """Draw small and unsmoothed, then outline every shape edge with a darker pixel. `height` is for the part
    above the soil (300 plant units); the canvas below it scales the same."""
    scale = height / BASE[1]
    height = int(round(H * scale))
    s = cairo.ImageSurface(cairo.FORMAT_ARGB32, int(round(W * scale)), height)
    cr = cairo.Context(s)
    cr.scale(scale, scale)
    def shrink(items):  # lines at least one pixel wide; veins exactly one
        return [shrink(x) if isinstance(x, list) else
                Shape(x.role, x.pts, x.kind, max(1 / scale, x.width) if x.role != "vein" else 1 / scale) for x in items]
    small = shrink(shapes)
    draw_flat(cr, small, palette, aa=False)
    img = Image.frombuffer("RGBA", (s.get_width(), s.get_height()), bytes(s.get_data()), "raw", "BGRA", 0, 1).copy()
    px = img.load()
    w, h = img.size
    out = img.copy()
    po = out.load()
    for y in range(h):
        for x in range(w):
            if px[x, y][3] < 128:
                near = [px[nx, ny] for nx, ny in ((x - 1, y), (x + 1, y), (x, y - 1), (x, y + 1))
                        if 0 <= nx < w and 0 <= ny < h and px[nx, ny][3] >= 128]
                if near:  # outline in a darkened version of the neighbour's colour
                    r, g, b, _ = near[0]
                    po[x, y] = (int(r * 0.45), int(g * 0.45), int(b * 0.45), 255)
            else:
                po[x, y] = px[x, y][:3] + (255,)
    return out


def to_pil(img):
    if isinstance(img, cairo.ImageSurface):
        return Image.frombuffer("RGBA", (img.get_width(), img.get_height()), bytes(img.get_data()), "raw", "BGRA", 0,
                                1).copy()
    return img


def save(img, path_):
    """Crops to the plant and returns where the soil point ends up, as fractions of the cropped image."""
    img = to_pil(img)
    w, h = img.size
    box = img.getbbox() or (0, 0, w, h)
    soil_x, soil_y = BASE[0] / W * w, BASE[1] / H * h
    box = (box[0], box[1], box[2], max(box[3], int(round(soil_y))))
    img.crop(box).save(path_, optimize=True)
    cw, ch = box[2] - box[0], box[3] - box[1]
    return [round((soil_x - box[0]) / cw, 4), round((soil_y - box[1]) / ch, 4)]


def main():
    only = set(sys.argv[1:])
    old = OUT / "plants.json"
    meta = json.loads(old.read_text()) if old.exists() else {}
    for sid, sp in SPECIES.items():
        meta.setdefault(sid, {})
        meta[sid].update({k: sp[k] for k in ("name", "latin", "tip")})
        meta[sid]["variegated"] = sp["variegated"]
        if only and sid not in only:
            continue
        d = OUT / sid
        d.mkdir(exist_ok=True)
        for var in ([False, True] if sp["variegated"] else [False]):
            rnd = random.Random(sid)
            shapes = sp["build"](rnd, var)
            suffix = "-variegated" if var else ""
            soil = meta[sid].setdefault("soil", {})
            soil["minimal" + suffix] = save(render_minimal(shapes, sp["palette"]), d / f"minimal{suffix}.png")
            soil["sketch" + suffix] = save(render_sketch(shapes, sp["palette"], random.Random(sid + "sketch")),
                                           d / f"sketch{suffix}.png")
            soil["pixel" + suffix] = save(render_pixel(shapes, sp["palette"]), d / f"pixel{suffix}.png")
        print("drew", sid)
    (OUT / "plants.json").write_text(json.dumps(meta, indent=2) + "\n")


if __name__ == "__main__":
    main()
