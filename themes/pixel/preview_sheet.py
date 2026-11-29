#!/usr/bin/env python3
"""Renders every pixel plant in a pot, plain and variegated side by side, for checking the art on the PC.
Usage: python3 themes/pixel/preview_sheet.py out.png [scale]"""
import json
import sys
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

P = Path(__file__).resolve().parent
FONT = P.parent.parent / "ios/app/fonts/Monocraft.ttf"


def compose(meta, ie, pe):
    """Pot, plant, the pot's front lip, then leaves hanging over the rim: the same order the app uses."""
    W, H = 120, 150
    c = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    ax, ay = 60, 96
    pot = Image.open(P / pe["file"]).convert("RGBA")
    lip = Image.open(P / pe["lip"]).convert("RGBA")
    po = (ax - pe["soil"][0], ay - pe["soil"][1])
    c.alpha_composite(pot, po)
    pl = Image.open(P / ie["file"]).convert("RGBA")
    c.alpha_composite(pl, (ax - ie["soil"][0], ay - ie["soil"][1]))
    c.alpha_composite(lip, po)
    if "hang" in ie:
        c.alpha_composite(Image.open(P / ie["hang"]).convert("RGBA"), (ax - ie["soil"][0], ay - ie["soil"][1] + pl.height))
    return c


def main():
    out, S = sys.argv[1], int(sys.argv[2]) if len(sys.argv) > 2 else 3
    meta = json.loads((P / "pixel-art.json").read_text())
    font = ImageFont.truetype(str(FONT), 15)
    small = ImageFont.truetype(str(FONT), 13)
    pots = [("terracotta", "natural"), ("ceramic", "sage"), ("ceramic", "white"), ("basket", "natural"),
            ("ceramic", "blush"), ("terracotta", "whitewashed"), ("hanging", "white")]
    items = list(meta["plants"].items())
    cols, cw, ch = 5, 2 * 120 * S + 20, 150 * S + 60
    sheet = Image.new("RGB", (cols * cw, ((len(items) + cols - 1) // cols) * ch), (247, 245, 236))
    d = ImageDraw.Draw(sheet)
    for k, (sid, e) in enumerate(items):
        ox, oy = (k % cols) * cw + 10, (k // cols) * ch
        pe = meta["pots"][pots[k % len(pots)][0]][pots[k % len(pots)][1]]
        for j, key in enumerate(("plain", "variegated")):
            if key in e["images"]:
                big = compose(meta, e["images"][key], pe).resize((120 * S, 150 * S), Image.NEAREST)
                sheet.paste(big, (ox + j * 120 * S, oy), big)
        name = e["name"] + (f"  /  '{e['variegated']}'" if e["variegated"] else "")
        d.text((ox + cw // 2 - 10, oy + 150 * S + 8), name, fill=(29, 74, 42), font=font, anchor="ma")
        d.text((ox + cw // 2 - 10, oy + 150 * S + 28), e["latin"], fill=(120, 120, 120), font=small, anchor="ma")
    sheet.save(out)
    print("wrote", out)


if __name__ == "__main__":
    main()
