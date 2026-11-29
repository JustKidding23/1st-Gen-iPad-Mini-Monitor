#!/bin/sh
# libobjc and libunwind come from the 9.3 SDK: the 10.3 stubs lack 32-bit objc_msgSend_stret and SjLj unwinding.
# Builds the iPad app (32-bit armv7, iOS 9) into build/IPadMonitor.app. Run fetch-toolchain.sh first.
set -eu
cd "$(dirname "$0")/.."
SDK=$PWD/vendor/sdks/iPhoneOS10.3.sdk; SDK9=$PWD/vendor/sdks/iPhoneOS9.3.sdk; T=$PWD/vendor/toolchain/linux/iphone/bin
APP=build/IPadMonitor.app
rm -rf "$APP"; mkdir -p "$APP"
OBJS=
for src in ios/app/*.m; do
  obj=build/$(basename "$src" .m).o
  clang -target armv7-apple-ios9.0 -isysroot "$SDK" -fobjc-arc -Os -Wall -Werror=unguarded-availability \
    -c "$src" -o "$obj"
  OBJS="$OBJS $obj"
done
"$T/ld" -arch armv7 -ios_version_min 9.0 -sdk_version 10.3 -syslibroot "$SDK" -w -dead_strip $OBJS \
  -framework UIKit -framework Foundation -framework QuartzCore -framework CoreGraphics -framework AVFoundation -framework CoreMedia "$SDK9/usr/lib/libobjc.A.tbd" "$SDK9/usr/lib/system/libunwind.tbd" -lSystem \
  -o "$APP/IPadMonitor"
cp ios/app/Info.plist "$APP/Info.plist"
# Built-in clock themes: each theme's json and images (docs/themes.md).
for t in themes/*/; do
  [ -f "$t/theme.json" ] || continue
  mkdir -p "$APP/Themes/$(basename "$t")"
  find "$t" -maxdepth 1 \( -name theme.json -o -name '*.png' \) ! -name preview.png -exec cp {} "$APP/Themes/$(basename "$t")/" \;
done
"$T/ldid" -S "$APP/IPadMonitor"
echo "built $APP"
