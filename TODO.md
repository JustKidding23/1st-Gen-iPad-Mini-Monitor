# To do

## Lock screen after the iPad sleeps or restarts
Whenever the iPad's screen turns off and on again (a restart, or the battery running down while the PC is
off), iOS shows the lock screen, and the app can't come back until someone slides to unlock. While the app
runs it keeps the screen awake, so this only happens after a restart or a power cut.

Ideas, none tried yet:
- **Avoid it:** keep the iPad powered when the PC is off. On many motherboards: BIOS "ErP" off, or
  "USB power in S5" on. Otherwise a powered USB hub or a charge-and-data splitter.
- **A tweak in SpringBoard** that dismisses the lock screen when there is no passcode. Usually needs Cydia
  Substrate, which this jailbreak (Carbon + iocaste) does not install. Installing it adds risk.
- **Our own dylib loaded into SpringBoard** without Substrate. If it crashes, SpringBoard crashes on every
  boot, which may need a restore. Only with a tested way back.
- Dim or blank the screen on battery so it lasts longer (planned with the clock either way).

## Planned
- More clock themes, including realism (public-domain botanical photos or illustrations, owner to choose).
- An easy way to add your own themes (e.g. pushed from the PC over USB instead of copied by hand).


- Rotation from KDE's display settings as well as the iPad.

- Test on an AMD GPU (`vah264enc`, constant bitrate), not just Intel.

## Shelved
- Coloured sketch (ink and watercolour) and minimal (flat geometric) art styles. Pixel art is the only theme;
  the design is in docs/menu-design.md and the first research in docs/art-references.md, if anyone picks them up.

