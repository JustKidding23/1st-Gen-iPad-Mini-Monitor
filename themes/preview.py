#!/usr/bin/env python3
"""Renders a theme the way the iPad app lays it out, at 10:10:30, landscape and portrait side by side.

Usage: python3 themes/preview.py themes/<id> [out.png]
For checking a theme on the PC before copying it to the iPad. Needs Pillow.
"""
import json
import sys
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

W, H = 1024, 768


def colour(h):
    h = h.lstrip("#")
    return tuple(int(h[i:i + 2], 16) for i in (0, 2, 4))


def place(canvas, img, x, y, height, pixelated):
    scale = height / img.height
    size = (max(1, round(img.width * scale)), max(1, round(img.height * scale)))
    img = img.resize(size, Image.NEAREST if pixelated else Image.LANCZOS)
    canvas.alpha_composite(img, (round(x - size[0] / 2), round(y - size[1] / 2)))


def render(tdir, w, h, layout_key, hh=10, mm=10, ss=30):
    t = json.loads((tdir / "theme.json").read_text())
    canvas = Image.new("RGBA", (w, h), colour(t.get("background", "#ffffff")) + (255,))
    pix = t.get("pixelated", False)
    short = min(w, h)
    layout = t[layout_key]
    for a in layout.get("art", []):
        place(canvas, Image.open(tdir / a["image"]).convert("RGBA"), a["x"] * w, a["y"] * h, a["size"] * short, pix)
    c = t["clock"]
    cl = layout["clock"]
    cx, cy, size = cl["x"] * w, cl["y"] * h, cl["size"] * short
    if c["type"] == "digital":
        hours = hh % 12 or 12 if c.get("hours", 24) == 12 else hh
        text = f"{hours}:{mm:02d}" if c.get("hours", 24) == 12 else f"{hours:02d}:{mm:02d}"
        if c.get("seconds"):
            text += f":{ss:02d}"
        if "digits" in c:
            sheet = Image.open(tdir / c["digits"]).convert("RGBA")
            cw = sheet.width // 11
            glyphs = [sheet.crop(("0123456789:".index(ch) * cw, 0, ("0123456789:".index(ch) + 1) * cw, sheet.height))
                      for ch in text]
            scale = size / sheet.height
            total = sum(g.width for g in glyphs) * scale
            x = cx - total / 2
            for g in glyphs:
                place(canvas, g, x + g.width * scale / 2, cy, size, pix)
                x += g.width * scale
        else:  # the iPad uses the named iOS font; this only approximates it
            font = ImageFont.truetype("DejaVuSans-ExtraLight.ttf", int(size)) if Path(
                "/usr/share/fonts/TTF/DejaVuSans-ExtraLight.ttf").exists() else ImageFont.load_default(size)
            d = ImageDraw.Draw(canvas)
            d.text((cx, cy), text, fill=colour(c.get("color", "#000000")), font=font, anchor="mm")
    else:
        dial = Image.open(tdir / c["dial"]).convert("RGBA")
        place(canvas, dial, cx, cy, size, pix)
        k = size / dial.height
        angles = {"hour": (hh % 12 + mm / 60) * 30, "minute": (mm + ss / 60) * 6, "second": ss * 6}
        for name in ("hour", "minute", "second"):
            if name not in c:
                continue
            hand = Image.open(tdir / c[name]["image"]).convert("RGBA")
            hand = hand.resize((max(1, round(hand.width * k)), max(1, round(hand.height * k))),
                               Image.NEAREST if pix else Image.LANCZOS)
            px, py = c[name]["pivot"][0] * hand.width, c[name]["pivot"][1] * hand.height
            rot = hand.rotate(-angles[name], resample=Image.BICUBIC, center=(px, py), expand=False)
            pad = max(hand.width, hand.height) * 2
            big = Image.new("RGBA", (pad * 2, pad * 2), (0, 0, 0, 0))
            big.alpha_composite(hand, (round(pad - px), round(pad - py)))
            big = big.rotate(-angles[name], resample=Image.BICUBIC, center=(pad, pad))
            canvas.alpha_composite(big, (round(cx - pad), round(cy - pad)))
            del rot
    return canvas


def main():
    tdir = Path(sys.argv[1])
    out = Path(sys.argv[2]) if len(sys.argv) > 2 else tdir / "preview.png"
    land, port = render(tdir, W, H, "landscape"), render(tdir, H, W, "portrait")
    sheet = Image.new("RGBA", (W + H + 40, W), (60, 60, 60, 255))
    sheet.alpha_composite(land, (0, (W - H) // 2))
    sheet.alpha_composite(port, (W + 40, 0))
    sheet.convert("RGB").save(out)
    print("wrote", out)


if __name__ == "__main__":
    main()
