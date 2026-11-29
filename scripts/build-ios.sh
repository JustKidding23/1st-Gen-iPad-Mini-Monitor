#!/bin/sh
# libobjc, libunwind and libcompiler_rt come from the 9.3 SDK: the 10.3 stubs lack 32-bit objc_msgSend_stret,
# SjLj unwinding and the A5's software division helpers.
# Builds the iPad app (32-bit armv7, iOS 9) into build/IPadMonitor.app. Run fetch-toolchain.sh first.
# --lite builds "Monitor Lite": no plants, clocks or themes; a black screen when the PC isn't sending a picture.
set -eu
cd "$(dirname "$0")/.."
LITE=0
[ "${1:-}" = "--lite" ] && LITE=1
DEFS=""
[ $LITE = 1 ] && DEFS="-DIPM_LITE"
SDK=$PWD/vendor/sdks/iPhoneOS10.3.sdk; SDK9=$PWD/vendor/sdks/iPhoneOS9.3.sdk; T=$PWD/vendor/toolchain/linux/iphone/bin
APP=build/IPadMonitor.app
rm -rf "$APP"; mkdir -p "$APP"
OBJS=
for src in ios/app/*.m; do
  obj=build/$(basename "$src" .m).o
  clang -target armv7-apple-ios9.0 -isysroot "$SDK" -fobjc-arc -Os -Wall -Werror=unguarded-availability $DEFS \
    -c "$src" -o "$obj"
  OBJS="$OBJS $obj"
done
"$T/ld" -arch armv7 -ios_version_min 9.0 -sdk_version 10.3 -syslibroot "$SDK" -w -dead_strip $OBJS \
  -framework UIKit -framework Foundation -framework QuartzCore -framework CoreGraphics -framework AVFoundation -framework CoreMedia -framework CoreText "$SDK9/usr/lib/libobjc.A.tbd" "$SDK9/usr/lib/system/libunwind.tbd" "$SDK9/usr/lib/system/libcompiler_rt.tbd" -lSystem \
  -o "$APP/IPadMonitor"
cp ios/app/Info.plist "$APP/Info.plist"
[ $LITE = 1 ] && sed -i 's#<key>CFBundleDisplayName</key><string>Monitor</string>#<key>CFBundleDisplayName</key><string>Monitor Lite</string>#' "$APP/Info.plist"
# App icon (themes/pixel/make_icon.py), the same for the full and lite apps.
cp ios/app/app-icons/*.png "$APP/"
# Menu font (Monocraft, OFL) and pixel icons.
mkdir -p "$APP/fonts" "$APP/icons"
cp ios/app/fonts/*.ttf ios/app/fonts/Monocraft-LICENSE.txt "$APP/fonts/"
cp ios/app/icons/*.png "$APP/icons/"
if [ $LITE = 0 ]; then
# Pixel art plant library (themes/pixel/make_pixel_art.py).
mkdir -p "$APP/PixelArt/plants" "$APP/PixelArt/pots"
cp themes/pixel/pixel-art.json "$APP/PixelArt/"
cp themes/pixel/plants/*.png "$APP/PixelArt/plants/"
cp themes/pixel/pots/*.png "$APP/PixelArt/pots/"
# Built-in clock themes: each theme's json and images (docs/themes.md).
for t in themes/pixel-*/; do   # only the pixel art clocks (sketch and minimal are shelved)
  [ -f "$t/theme.json" ] || continue
  mkdir -p "$APP/Themes/$(basename "$t")"
  find "$t" -maxdepth 1 \( -name theme.json -o -name '*.png' \) ! -name preview.png -exec cp {} "$APP/Themes/$(basename "$t")/" \;
done
fi
"$T/ldid" -S "$APP/IPadMonitor"
echo "built $APP$([ $LITE = 1 ] && echo ' (lite)')"
