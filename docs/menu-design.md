# Settings menu and plant customisation: design

Agreed with the owner on 2026-11-28. This is what gets built; change it here first if plans change.

## Opening and closing
- Open: hold three fingers on the iPad for one second.
- The menu covers the whole iPad screen, but the PC connection keeps running underneath: the iPad stays a
  monitor in KDE and windows stay on it. Closing the menu shows the PC picture again.
- Close: **Done** button, tapping outside the panel, or automatically after 30 s without a touch.

## Layout
- Landscape: settings panel on the **left**, live clock preview filling the rest.
- Portrait: live preview on top, settings panel at the **bottom**.
- The preview is the real clock screen, updating instantly as settings change.

## Look
- Light, plant themed, simple, pixel art.
- Text in **Monocraft** (an open-licence font in the style of Minecraft's text; Minecraft's own font
  belongs to Mojang and can't be used). Cute pixel-art icons.

## Controls
- Every setting is an **arrow picker**: `< value >`, tap the arrows to step through.
- **Shuffle** (random combination) and **Done** at the bottom of the panel.

## Tabs (pixel icons along the top of the panel)
1. **Clock**: face, time format (12-hour default, or 24-hour).
2. **Plants**: number of plants (1 to 3), layout, then Plant 1 / 2 / 3, each with its own: species,
   art style, variegation, pot style, pot colour, plant of the day (on/off).
3. **Colours**: background colour.
4. **Screen**: rotation (turn with the iPad, default / always landscape / always portrait), brightness,
   dim on battery, night dimming (hours), plant name and care tip on/off, gentle animation.
5. **PC**: constant 60 fps on/off, Close app.

## Clock faces (picked separately from the plants)
Six to start: pixel digital, pixel analogue, sketch digital, sketch analogue, minimal digital,
minimal analogue. **Default: minimal analogue.** All clocks use 12-hour time unless 24-hour is chosen.

## Plants
- First 15: Monstera (*Monstera deliciosa*), Pothos (*Epipremnum aureum*), Snake plant (*Dracaena
  trifasciata*), ZZ plant (*Zamioculcas zamiifolia*), Peace lily (*Spathiphyllum wallisii*), Fiddle-leaf
  fig (*Ficus lyrata*), Boston fern (*Nephrolepis exaltata*), Echeveria (*Echeveria elegans*), Golden barrel
  cactus (*Echinocactus grusonii*), Moth orchid (*Phalaenopsis*), Heartleaf philodendron (*Philodendron
  hederaceum*), Spider plant (*Chlorophytum comosum*), Rubber plant (*Ficus elastica*), Prayer plant
  (*Maranta leuconeura*), Aloe vera (*Aloe vera*).
- Three art styles for every plant: **coloured sketch**, **pixel art**, **minimal** (basic shapes).
- **Variegation**: plain or variegated, where the species has a variegated form.
- **Pots**: terracotta, glazed ceramic, woven basket, hanging planter; a pot colour picker.
- **Layout** picker with ready-made arrangements (for example plant left of the clock, plants either
  side, a shelf of three under the clock); plants fill the slots.
- **Plant of the day**: per plant; that slot gets a different species each day, keeping its style and pot.
- Under each plant: **common and Latin name**, and an optional one-line **care tip**.
- **Gentle animation**: now and then (about once a minute) leaves drift slightly and settle.

## Background colours
Whites and creams, soft greens, soft warm tones, soft cool tones. Light colours only.

## Brightness
Brightness picker for the clock screen, dimming on battery, and night dimming between set hours.

## Later
- The 60 fps setting also in a KDE tray icon, kept in sync with the iPad.
- More plants, faces and pots; user-made pieces (extending docs/themes.md).
