#!/usr/bin/env python3
"""Draws the app icon from the pixel art: a close-up of the heartleaf philodendron 'Brasil' in the blush ceramic pot,
on a blue background. Writes ios/app/app-icons/ at the sizes iOS 9 uses on an iPad (scaled without smoothing).
Run from the repository folder after make_pixel_art.py: python3 themes/pixel/make_icon.py   (needs Pillow)"""
import importlib.util
import json
from pathlib import Path

from PIL import Image

P = Path(__file__).resolve().parent
OUT = P.parent.parent / "ios/app/app-icons"
BLUE = (124, 170, 210, 255)
BLUE_LIGHT = (140, 184, 222, 255)


def main():
    spec = importlib.util.spec_from_file_location("sheet", P / "preview_sheet.py")
    sheet = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(sheet)
    meta = json.loads((P / "pixel-art.json").read_text())
    scene = sheet.compose(meta, meta["plants"]["heartleaf-philodendron"]["images"]["variegated"],
                          meta["pots"]["ceramic"]["blush"])
    box = scene.getbbox()
    # close-up: a square from just above the top leaf down to the pot's base (the soil point is at x 90, y 130 in
    # compose); the vines lying beside the pot fall outside it
    pot = meta["pots"]["ceramic"]["blush"]
    bottom = 130 + (pot["bottom"] - pot["soil"][1]) + 2
    top = box[1] - 3
    side = bottom - top
    cx = 90
    crop = scene.crop((cx - side // 2, top, cx - side // 2 + side, top + side))
    art = Image.new("RGBA", (side, side), BLUE)
    for y in range(side // 2):  # a slightly lighter sky towards the top, in two flat bands (pixel style)
        for x in range(side):
            if y < side // 4:
                art.putpixel((x, y), BLUE_LIGHT)
    art.alpha_composite(crop)
    OUT.mkdir(exist_ok=True)
    for name, size in (("AppIcon76x76~ipad", 76), ("AppIcon76x76@2x~ipad", 152), ("AppIcon40x40~ipad", 40),
                       ("AppIcon40x40@2x~ipad", 80), ("AppIcon29x29~ipad", 29), ("AppIcon29x29@2x~ipad", 58)):
        # scale up by a whole number with no smoothing, then fit (a 46 px close-up becomes 152 = 3.3x: use the
        # biggest whole multiple and centre-crop, so pixels stay square and crisp)
        k = max(1, -(-size // side))
        big = art.resize((side * k, side * k), Image.NEAREST)
        off = (big.width - size) // 2
        big.crop((off, off, off + size, off + size)).convert("RGB").save(OUT / f"{name}.png")
    art.resize((side * 8, side * 8), Image.NEAREST).save(OUT.parent.parent.parent / "docs" / "icon.png")
    print("wrote", OUT)


if __name__ == "__main__":
    main()
