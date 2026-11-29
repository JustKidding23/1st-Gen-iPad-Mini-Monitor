#!/usr/bin/env python3
"""Draws the menu's pixel-art icons into ios/app/icons/ (12x12 PNGs, scaled up without smoothing).

Run from the repository folder: python3 ios/app/make_icons.py   (needs Pillow)
Each icon is a grid of characters; the palette below maps characters to colours ('.' = clear).
"""
from pathlib import Path

from PIL import Image

PALETTE = {
    "g": "#2e6b40",  # green
    "l": "#5aa15e",  # light green
    "d": "#1d4a2a",  # dark green / outline
    "t": "#c8693f",  # terracotta
    "T": "#8f4527",  # dark terracotta
    "w": "#ffffff",
    "k": "#3b3b3b",  # graphite
    "y": "#e9c46a",  # yellow
    "b": "#6fa8dc",  # blue
    "p": "#e8a0b4",  # pink
}

ICONS = {
    "clock": [
        "....dddd....",
        "..dd.ww.dd..",
        ".dwwwgwwwwd.",
        ".dwwwgwwwwd.",
        "dwwwwgwwwwwd",
        "dwwwwggggwwd",
        "dwwwwwwwwwwd",
        "dwwwwwwwwwwd",
        ".dwwwwwwwwd.",
        ".dwwwwwwwwd.",
        "..dd.ww.dd..",
        "....dddd....",
    ],
    "leaf": [
        "..........dd",
        "......ddddld",
        "....ddllllld",
        "...dllgllgld",
        "..dllglllgd.",
        "..dlglllgld.",
        ".dlgllllgd..",
        ".dgllllgld..",
        ".dlllggld...",
        "..dggldd....",
        ".dd.dd......",
        "dd..........",
    ],
    "palette": [
        "...dddddd...",
        "..dwwwwwwd..",
        ".dwtwwwbwwd.",
        "dwwwwwwwwwwd",
        "dwywwwwwpwwd",
        "dwwwwddwwwwd",
        "dwgwwd.dwwwd",
        "dwwwwd.dwwd.",
        ".dwwwwddwwd.",
        ".dwlwwwwwd..",
        "..ddwwwdd...",
        "....ddd.....",
    ],
    "screen": [
        "dddddddddddd",
        "dbbbbbbbbbbd",
        "dbwbbbbbbbbd",
        "dbbbbbbbbbbd",
        "dbbbbbbbbbbd",
        "dbbbbbbbbbbd",
        "dbbbbbbbbbbd",
        "dddddddddddd",
        ".....dd.....",
        ".....dd.....",
        "...dddddd...",
        "............",
    ],
    "plug": [
        "...d....d...",
        "...d....d...",
        "..dddddddd..",
        "..dkkkkkkd..",
        "..dkkkkkkd..",
        "...dkkkkd...",
        "....dkkd....",
        ".....dd.....",
        ".....dd.....",
        "......dd....",
        ".......dd...",
        "........dd..",
    ],
    "left": [
        "............",
        "......dd....",
        ".....dgd....",
        "....dggd....",
        "...dgggd....",
        "..dggggd....",
        "..dggggd....",
        "...dgggd....",
        "....dggd....",
        ".....dgd....",
        "......dd....",
        "............",
    ],
    "shuffle": [
        "............",
        ".dddddddddd.",
        ".dwwwwwwwwd.",
        ".dwgwwwwgwd.",
        ".dwwwwwwwwd.",
        ".dwwwgwwwwd.",
        ".dwwwwwwwwd.",
        ".dwgwwwwgwd.",
        ".dwwwwwwwwd.",
        ".dddddddddd.",
        "............",
        "............",
    ],
    "done": [
        "............",
        "..........dd",
        ".........dgd",
        "........dgd.",
        ".......dgd..",
        "dd....dgd...",
        "dgd..dgd....",
        ".dgddgd.....",
        "..dggd......",
        "...dd.......",
        "............",
        "............",
    ],
}


def draw(rows):
    img = Image.new("RGBA", (len(rows[0]), len(rows)), (0, 0, 0, 0))
    for y, row in enumerate(rows):
        for x, ch in enumerate(row):
            if ch != ".":
                h = PALETTE[ch].lstrip("#")
                img.putpixel((x, y), tuple(int(h[i:i + 2], 16) for i in (0, 2, 4)) + (255,))
    return img


def main():
    out = Path(__file__).resolve().parent / "icons"
    out.mkdir(exist_ok=True)
    for name, rows in ICONS.items():
        assert all(len(r) == len(rows[0]) for r in rows), name
        draw(rows).save(out / f"{name}.png")
    draw(ICONS["left"]).transpose(Image.FLIP_LEFT_RIGHT).save(out / "right.png")
    print("wrote", len(ICONS) + 1, "icons to", out)


if __name__ == "__main__":
    main()
