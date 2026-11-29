#!/bin/sh
# Proves the 32-bit iOS 9 build works: compiles, links and signs ios/linktest.m.
set -eu
cd "$(dirname "$0")/.."
SDK=$PWD/vendor/sdks/iPhoneOS10.3.sdk; T=$PWD/vendor/toolchain/linux/iphone/bin
mkdir -p build
clang -target armv7-apple-ios9.0 -isysroot "$SDK" -fobjc-arc -Os -c ios/linktest.m -o build/linktest.o
"$T/ld" -arch armv7 -ios_version_min 9.0 -sdk_version 10.3 -syslibroot "$SDK" -w build/linktest.o \
  -framework UIKit -framework Foundation -framework AVFoundation -lobjc -lSystem -o build/linktest
"$T/ldid" -S build/linktest
file build/linktest
