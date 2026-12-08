#!/usr/bin/env bash
# SPDX-License-Identifier: GPL-2.0-or-later
#
# Copies a Vega build of Kodi into this app so `vega exec npm run build:release`
# packages it:
#   turbo-module/prebuilt/armv7/  libkodi.so and the shared libraries it needs
#   assets/raw/kodi/              Kodi's install directory (special://xbmc)
#
# Usage: stage.sh <kodi build dir> <depends prefix (…/arm-vega-linux-gnueabihf-release)>
#                 [binary add-ons dir]
#
# The optional third argument is a directory of built binary add-ons (one
# folder per add-on, e.g. inputstream.adaptive/) to ship with Kodi.

set -euo pipefail

BUILD=$(cd "$1" && pwd)
DEPENDS=$(cd "$2" && pwd)
BINARY_ADDONS=${3:-}
HERE=$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)
SRC=$(cd "$HERE/../.." && pwd)
LIBDIR=$HERE/turbo-module/prebuilt/armv7
DATADIR=$HERE/assets/raw/kodi
READELF=${READELF:-llvm-readelf}

[[ -f $BUILD/libkodi.so ]] || { echo "no libkodi.so in $BUILD" >&2; exit 1; }

rm -rf "$LIBDIR" "$DATADIR"
mkdir -p "$LIBDIR" "$DATADIR/lib"

cp "$BUILD/libkodi.so" "$LIBDIR/"
# Shared libraries from depends that libkodi links against; system libraries
# (libc, libGLESv2, ...) come from the device.
for lib in $("$READELF" -d "$BUILD/libkodi.so" | sed -n 's/.*Shared library: \[\(.*\)\]/\1/p'); do
  if [[ -e $DEPENDS/lib/$lib ]]; then
    cp -L "$DEPENDS/lib/$lib" "$LIBDIR/"
  fi
done

STRIP=${STRIP:-llvm-strip}
for lib in "$LIBDIR"/*; do
  "$STRIP" --strip-unneeded "$lib"
done

for dir in addons media system userdata; do
  cp -r "$BUILD/$dir" "$DATADIR/"
done

if [[ -n $BINARY_ADDONS ]]; then
  cp -r "$BINARY_ADDONS"/*/ "$DATADIR/addons/"
fi

PYLIB=$(find "$DEPENDS/lib" -maxdepth 1 -type d -name 'python3.*' | head -1)
if [[ -n $PYLIB ]]; then
  version=$(basename "$PYLIB" | sed 's/python//; s/\.//')
  # Bytecode must match the target's Python version: use depends' native one.
  python=${PYTHON:-$DEPENDS/../x86_64-linux-gnu-native/bin/python3}
  "$python" -I "$SRC/tools/wasm/pack_python_stdlib.py" "$PYLIB" "$DATADIR/lib/python$version.zip"
fi

du -sh "$LIBDIR" "$DATADIR"
