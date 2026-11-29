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
    """Back ropes, pot, plant, the pot's front lip, front rope, then leaves hanging over the rim: the order the app
    uses. Ropes only when the pot is a hanging planter."""
    W, H = 180, 220
    c = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    ax, ay = 90, 130
    open_ = lambda f: Image.open(P / f).convert("RGBA")
    hanging = "ropes" in pe and "ropes" in ie
    if hanging:
        rp = ie["ropes"]
        ro = (ax - rp["soil"][0], ay - rp["soil"][1])
        tile = open_(meta["rope_tile"])
        back = open_(rp["back"])
        hx = next(x for x in range(back.width) if back.getpixel((x, 0))[3]) - 1   # where the hanger leaves the top
        for y in range(ro[1] - tile.height, -tile.height, -tile.height):
            c.alpha_composite(tile, (ro[0] + hx, y))
        c.alpha_composite(back, ro)
    po = (ax - pe["soil"][0], ay - pe["soil"][1])
    c.alpha_composite(open_(pe["file"]), po)
    pl = open_(ie["file"])
    c.alpha_composite(pl, (ax - ie["soil"][0], ay - ie["soil"][1]))
    c.alpha_composite(open_(pe["lip"]), po)
    if hanging:
        c.alpha_composite(open_(ie["ropes"]["front"]), ro)
    if "hang" in ie:
        c.alpha_composite(open_(ie["hang"]), (ax - ie["soil"][0], ay - ie["soil"][1] + pl.height))
    return c


def main():
    out, S = sys.argv[1], int(sys.argv[2]) if len(sys.argv) > 2 else 3
    only = sys.argv[3].split(",") if len(sys.argv) > 3 else None
    meta = json.loads((P / "pixel-art.json").read_text())
    font = ImageFont.truetype(str(FONT), 15)
    small = ImageFont.truetype(str(FONT), 13)
    pots = [("terracotta", "natural"), ("ceramic", "sage"), ("ceramic", "white"), ("basket", "natural"),
            ("ceramic", "blush"), ("terracotta", "whitewashed")]
    items = [(k, v) for k, v in meta["plants"].items() if not only or k in only]
    cols, cw, ch = 3, 4 * 180 * S + 20, 220 * S + 60
    sheet = Image.new("RGB", (cols * cw, ((len(items) + cols - 1) // cols) * ch), (247, 245, 236))
    d = ImageDraw.Draw(sheet)
    for k, (sid, e) in enumerate(items):
        ox, oy = (k % cols) * cw + 10, (k // cols) * ch
        pe = meta["pots"][pots[k % len(pots)][0]][pots[k % len(pots)][1]]
        keys = ["plain", "variegated", "plain-hanging", "variegated-hanging"]
        for j, key in enumerate(keys):
            src = key if key in e["images"] else ("plain" if key == "plain-hanging" else None)
            if src:
                p = meta["pots"]["hanging"]["sage"] if key.endswith("hanging") else pe
                key = src
                big = compose(meta, e["images"][key], p).resize((180 * S, 220 * S), Image.NEAREST)
                sheet.paste(big, (ox + j * 180 * S, oy), big)
        name = e["name"] + (f"  /  '{e['variegated']}'" if e["variegated"] else "")
        d.text((ox + cw // 2 - 10, oy + 220 * S + 8), name, fill=(29, 74, 42), font=font, anchor="ma")
        d.text((ox + cw // 2 - 10, oy + 220 * S + 28), e["latin"], fill=(120, 120, 120), font=small, anchor="ma")
    sheet.save(out)
    print("wrote", out)


if __name__ == "__main__":
    main()
