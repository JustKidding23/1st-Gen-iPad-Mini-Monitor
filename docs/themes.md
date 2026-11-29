# Clock themes

When the PC is off, asleep or unplugged, the iPad shows a clock. Each clock design is a **theme**: a
folder with a `theme.json` file and some PNG images. The app ships with a few. You can add your own.

## Adding a theme to the iPad
Copy the folder to `/var/mobile/Library/IPadMonitor/Themes/<your-theme-id>/` on the iPad
(over SSH or with a file manager), then pick it in the settings menu (hold three fingers for one second →
Clock style). The folder name is the theme's id: lowercase letters, digits and dashes.

## theme.json
```json
{
  "format": 1,
  "name": "Pixel Fern",
  "author": "your name",
  "style": "pixel",
  "background": "#ffffff",
  "pixelated": true,
  "clock": { "type": "digital", "digits": "digits.png", "color": "#2e6b40", "hours": 24 },
  "landscape": {
    "clock": { "x": 0.62, "y": 0.5, "size": 0.28 },
    "art": [ { "image": "fern.png", "x": 0.2, "y": 0.62, "size": 0.7 } ]
  },
  "portrait": {
    "clock": { "x": 0.5, "y": 0.3, "size": 0.2 },
    "art": [ { "image": "fern.png", "x": 0.5, "y": 0.72, "size": 0.55 } ]
  }
}
```

| Key | Meaning |
|---|---|
| `format` | Always `1` for now. |
| `name`, `author` | Shown in the menu. |
| `style` | Free text such as `pixel`, `sketch`, `minimal`, `realism`. Only informational. |
| `background` | Colour behind everything, `#rrggbb`. |
| `background_image` | Optional PNG stretched to fill the screen. Give `background_image_portrait` too if it should differ. |
| `pixelated` | `true` scales images without smoothing, for pixel art. |
| `landscape`, `portrait` | Where things go, for each way the iPad is held. |
| `x`, `y` | Centre of the item, as a fraction of the screen width and height (0 to 1). |
| `size` | Height of the item as a fraction of the screen's shorter side. For analogue clocks: the dial's diameter. For digital clocks: the height of the digits. |
| `art` | Pictures drawn behind the clock, in order. |

### Digital clock
```json
"clock": { "type": "digital", "font": "HelveticaNeue-UltraLight", "color": "#2e6b40", "hours": 12 }
```
- `font`: an iOS 9 font name, **or** `digits`: a PNG strip of 11 equal cells holding `0123456789:` in that
  order (for pixel art or hand-drawn digits).
- `color`: text colour (`font` only).
- `hours`: `24` or `12`. `seconds`: `true` adds seconds.

### Analogue clock
```json
"clock": {
  "type": "analogue",
  "dial": "dial.png",
  "hour":   { "image": "hour.png",   "pivot": [0.5, 0.9] },
  "minute": { "image": "minute.png", "pivot": [0.5, 0.92] },
  "second": { "image": "second.png", "pivot": [0.5, 0.85] },
  "sweep": false
}
```
- Hands are drawn pointing **up** (12 o'clock). `pivot` is the point the hand turns around, as a fraction
  of the hand image's width and height.
- Hands are scaled by the same amount as the dial, so draw them at the dial's scale.
- `second` is optional. `sweep: true` moves the second hand smoothly instead of ticking.

## Making themes with code
`themes/make_themes.py` draws the themes that ship with the app (Python, Pillow and pycairo). It's a good
place to start a new one. Run it from the repository folder: `python3 themes/make_themes.py`.
