# 1st Gen IPad Mini Monitor

Turns a first-generation iPad mini (iOS 9.3.5) into a USB second monitor for Linux with KDE Plasma on Wayland.
The aim: plug it in once, and it works like any other monitor from then on.

**Status: early development. There is nothing to install yet.**

Built with the use of AI (Claude).

## What works so far
- A test app for the iPad (32-bit, iOS 9). Build on x86_64 Linux with clang:
  `scripts/fetch-toolchain.sh`, then `scripts/build-ios.sh`.
- `scripts/install-ipad.sh` copies it to a jailbroken iPad over USB SSH and opens it.
- `scripts/install-pc.sh` installs the PC side for your user and adds it to KDE's Autostart
  (switch it off in System Settings -> Autostart). `--uninstall` removes it. With no iPad plugged in it
  waits for usbmuxd to report one, so it uses next to nothing.
- Touch on the iPad works like a mouse on the PC: tap to click, drag, long press to right-click, two fingers
  to scroll (KDE's fake input protocol; no root needed).
- A KDE tray icon while the iPad is connected, with a "Constant 60 fps" switch (also in the iPad's PC tab,
  kept in sync).
- `host/`: the PC side (`make -C host`). It makes a KDE virtual screen, encodes it with VA-API H.264
  and streams it to the app over USB. Tested in an offscreen KWin 6.8 session on Intel graphics.

- A clock when the PC isn't sending a picture, in swappable themes: analogue or digital, pixel art,
  sketch or minimal.
- The clock screen is a pixel art plant scene: 1 to 3 houseplants (15 species, plain or variegated) in
  terracotta, glazed ceramic, woven basket or hanging planters, ready-made layouts, background colours,
  names, Latin names and care tips, plant of the day, shuffle and a gentle sway.
- A settings menu on the iPad (hold three fingers for one second) with a live preview: clock face,
  12/24-hour, rotation, clock-only mode (the PC stops using the iPad as a screen) and Close app. Make your own clock themes: [docs/themes.md](docs/themes.md).

Open problems and plans: [TODO.md](TODO.md).

## License
MIT. See [CREDITS.md](CREDITS.md).
