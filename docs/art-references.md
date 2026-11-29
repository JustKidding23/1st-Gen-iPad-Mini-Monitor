# Art references

Work by other artists that was **looked at** while designing each art style. Nothing here is copied or
included in this project; the art in `themes/` is drawn from scratch by code. Thanks to these artists.

## Pixel art (modern cozy indie)

| Reference | What it covers |
|---|---|
| [Cozy Indoor Plants Pack](https://jengibresion.itch.io/cozy-indoor-plants-pack) by jengibresion | Monstera, snake plant, pothos, cactus, fern, succulent (32 x 32) |
| [Houseplants Pack](https://fedob1gman.itch.io/houseplants-pack) by fedob1gman | Monstera, fiddle-leaf fig, snake plant, rubber plant, pothos, peace lily, spider plant, echeveria, aloe, cactus, orchid, Boston fern, hanging planters |
| [Potted Plants](https://harusha.itch.io/potted-plants) by harusha | Pothos-like plant: leaf shading, deep shadows, pot highlight |
| [16 Pixel Art Potted Plants](https://bizarrebeasties.itch.io/16-pixel-art-potted-plants-bundle) by BizarreBeasties | Bright cozy icons, colourful pots |
| [Pixelblog 15: Plant Life](https://www.slynyrd.com/blog/2019/3/7/pixelblog-15-plant-life) by Raymond Schlitter (Slynyrd) | Leaf shape types (heart, ovate, lanceolate...), two-tone leaves split along the midrib |
| [Pixel art outlines, part 2](https://lospec.com/articles/pixel-art-outlines-part-2-using-color) (Lospec) | Coloured, selective outlines |

| Photos of *Echinocactus grusonii* and *Strelitzia reginae* on [Wikimedia Commons](https://commons.wikimedia.org/) | How the real plants grow: the barrel's dense golden spines, tight ribs, flat woolly crown; bird of paradise paddle leaves, pale midribs, tears, the orange and blue flower |
| [Pixel Cactus](https://kamioo.itch.io/pixel-cactus) by kamioo, [Ultimate Cactus Pack](https://letspixel.itch.io/ultimate-cactus-pack) by letspixel | Pixel cacti: spine dots, outlines |

**Rules taken from them**
- Draw at pixel size (plants about 32 to 48 px tall); never shrink a smooth drawing.
- A dark outline around the whole plant in a very dark green-brown, never pure black. The gaps between
  leaves are filled with the same deep shadow, which makes the leaves pop.
- Three or four tones per material, hue-shifted: shadows lean blue-teal, highlights lean yellow-green.
- Light from the top left: the brightest pixels sit on the upper-left edges and tips of leaves.
- Leaves are two-toned along the midrib, few and big, packed into a compact silhouette.
- Each species is shown by its most recognisable trait: monstera's notched leaves, snake plant's upright
  banded blades with yellow edges, the spider plant's arching striped burst, the cactus's ribs and spines.
- Pots: three or four tones, a lighter band at the rim, a soft round highlight on the front.

## Minimal (flat geometric)

| Reference | What it covers |
|---|---|
| CC0 houseplant clipart on [rawpixel](https://www.rawpixel.com/) found through [Openverse](https://openverse.org/) | Flat monstera leaves (deep edge slits, oval holes), calathea, alocasia, potted plants |

Still to find: more clean flat geometric houseplant sets (most shops and portfolio sites block automated
downloads).

## Coloured sketch (ink and watercolour)

| Reference | What it covers |
|---|---|
| [Botanical Bliss](https://www.skillshare.com/en/classes/botanical-bliss-draw-your-plants-and-cultivate-your-creativity-with-ink-and-watercolor/521584828) by Jaana Heiska (class description) | Deliberate ink lines first, loose washes after, colour not confined to the lines |
| [How to Paint: Watercolor Houseplants, Monstera](https://www.skillshare.com/en/classes/how-to-paint-watercolor-houseplants-monstera/1824036278) by Audrey Moon (class description) | Light sketch for form, then washes |

Still to find: example images (the galleries found so far block automated downloads).

The pixel art plants and pots are drawn by `themes/pixel/make_pixel_art.py` following these rules.
