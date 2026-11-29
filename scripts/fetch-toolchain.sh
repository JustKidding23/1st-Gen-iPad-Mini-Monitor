#!/bin/sh
# Downloads the 32-bit iOS linker and SDK into vendor/. Needs git, curl, tar, xz.
set -eu
cd "$(dirname "$0")/.."
mkdir -p vendor/toolchain
F=vendor/toolchain/iOSToolchain-x86_64.tar.xz
[ -f "$F" ] || curl -fL -o "$F" https://github.com/L1ghtmann/llvm-project/releases/download/test-210562a/iOSToolchain-x86_64.tar.xz
echo "a72a7a577e2fbe2838b6b5e9c72034fa7d114af96f0e1d4b016f18730ce4056e  $F" | sha256sum -c
[ -x vendor/toolchain/linux/iphone/bin/ld ] || tar -C vendor/toolchain -xf "$F"
if [ ! -d vendor/sdks/iPhoneOS9.3.sdk ]; then
  rm -rf vendor/sdks
  git clone -q --filter=blob:none --sparse https://github.com/theos/sdks vendor/sdks.tmp
  git -C vendor/sdks.tmp sparse-checkout set iPhoneOS10.3.sdk iPhoneOS9.3.sdk
  git -C vendor/sdks.tmp checkout -q 0222fd5413cf4b9af096f37b4621afa2688572f7
  mv vendor/sdks.tmp vendor/sdks
fi
