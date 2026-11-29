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
- `host/`: the PC side (`make -C host`). It makes a KDE virtual screen, encodes it with VA-API H.264
  and streams it to the app over USB. Tested in an offscreen KWin 6.8 session on Intel graphics.

- A clock when the PC isn't sending a picture, in swappable themes: analogue or digital, pixel art,
  sketch or minimal. Pick one in the settings menu (hold three fingers for one second). Make your own:
  [docs/themes.md](docs/themes.md).

Open problems and plans: [TODO.md](TODO.md).

## License
MIT. See [CREDITS.md](CREDITS.md).
