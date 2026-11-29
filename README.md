<img src="docs/icon.png" alt="App icon: a pixel art variegated philodendron in a pink pot on a blue background" width="96" align="right">

# 1st Gen IPad Mini Monitor

Turns a first-generation iPad mini (iOS 9.3.5) into a USB second monitor for Linux with KDE Plasma on Wayland.
The aim: plug it in once, and it works like any other monitor from then on.

**Status: working on the owner's setup (KDE Plasma 6 on Wayland, CachyOS/Arch).**

## Install on the PC (CachyOS / Arch, KDE Plasma on Wayland)
One line: installs what it needs, downloads this project, builds it, adds it to KDE's Autostart and starts it:
```
sudo pacman -S --needed git base-devel wayland gst-plugins-base-libs gst-plugin-va gst-plugin-pipewire gst-plugins-ugly json-glib libusbmuxd usbmuxd && git clone https://github.com/JustKidding23/1st-Gen-iPad-Mini-Monitor.git ~/1st-Gen-iPad-Mini-Monitor && ~/1st-Gen-iPad-Mini-Monitor/scripts/install-pc.sh && sudo ~/1st-Gen-iPad-Mini-Monitor/scripts/install-resume-fix.sh && setsid -f ~/.local/bin/ipad-monitor-host
```
Then plug in the iPad (if it asks, tap Trust). Switch it off for a while in System Settings -> Autostart.
To update later: `cd ~/1st-Gen-iPad-Mini-Monitor && git pull && scripts/install-pc.sh`.

`install-resume-fix.sh` (the `sudo` step) adds a small after-sleep hook that restarts usbmuxd when the PC wakes:
otherwise usbmuxd often loses track of the iPad after sleep and it stays disconnected until it's unplugged.

The iPad side needs a jailbroken first-generation iPad mini on iOS 9.3.5 with OpenSSH; see `scripts/install-ipad.sh`.

Optional: make the iPad's SSH answer only over the USB cable, not Wi-Fi (password login over USB keeps working;
undone automatically if something goes wrong): `scripts/ipad-usb.sh scripts/ipad-ssh-usb-only.sh`.

On battery (not charging from a PC or charger) the clock screen dims, and turns off after 15 minutes without a touch
(Screen tab; a tap wakes it). On a charger it stays on at normal brightness.

## Monitor Lite
Just the monitor: no plants, clocks or themes. When the PC isn't sending a picture the screen goes black with the
backlight turned down. Touch, rotation, the 60 fps switch and the settings menu (hold three fingers) still work.
One line for a new PC: everything from the PC install above, plus Monitor Lite built and copied to the iPad over
USB (needs the iPad jailbroken with OpenSSH; it asks for the iPad's root password once):
```
sudo pacman -S --needed git base-devel clang openssh curl wayland gst-plugins-base-libs gst-plugin-va gst-plugin-pipewire gst-plugins-ugly json-glib libusbmuxd usbmuxd && git clone https://github.com/JustKidding23/1st-Gen-iPad-Mini-Monitor.git ~/1st-Gen-iPad-Mini-Monitor && cd ~/1st-Gen-iPad-Mini-Monitor && scripts/install-pc.sh && scripts/fetch-toolchain.sh && scripts/build-ios.sh --lite && scripts/ipad-usb.sh scripts/install-ipad.sh && sudo scripts/install-resume-fix.sh && setsid -f ~/.local/bin/ipad-monitor-host
```
Already set up? From `~/1st-Gen-iPad-Mini-Monitor`: `scripts/build-ios.sh --lite && scripts/ipad-usb.sh scripts/install-ipad.sh`.
To go back to the full app with the plant scene, the same without `--lite`.

Built with the use of AI (Claude).

When the PC isn't using it as a screen, the iPad shows a pixel art plant scene with a clock:

<p>
  <img src="docs/screenshot-landscape.png" alt="Pixel art plant scene, landscape: a monstera and a snake plant on a wall shelf, a variegated pothos in a hanging planter, and a pixel clock" width="62%">
  <img src="docs/screenshot-portrait.png" alt="Pixel art plant scene, portrait: a bird of paradise in a woven basket and a variegated spider plant, with a pixel clock" width="35%">
</p>

## What works so far
- A test app for the iPad (32-bit, iOS 9). Build on x86_64 Linux with clang:
  `scripts/fetch-toolchain.sh`, then `scripts/build-ios.sh`.
- `scripts/install-ipad.sh` copies it to a jailbroken iPad over USB SSH and opens it.
- `scripts/install-pc.sh` installs the PC side for your user and adds it to KDE's Autostart
  (switch it off in System Settings -> Autostart). `--uninstall` removes it. With no iPad plugged in it
  waits for usbmuxd to report one, so it uses next to nothing.
- Touch: the PC gets a real touchscreen ("iPad Monitor touchscreen", mapped onto the iPad's screen; KDE lists it
  in System Settings -> Touchscreen), or, if you prefer, touch that works like a mouse (iPad menu -> PC -> Touch).
  The touchscreen needs access to /dev/uinput, which Plasma usually grants (KDE Connect's udev rule); without it,
  touch goes through KWin's fake input instead.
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
