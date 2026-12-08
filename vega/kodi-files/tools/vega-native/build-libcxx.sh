#!/usr/bin/env bash
# SPDX-License-Identifier: GPL-2.0-or-later
#
# Builds static libc++, libc++abi and libunwind for the Vega OS armv7 target.
# The Vega SDK ships libc++ 15, which lacks C++20 library features Kodi uses
# (std::source_location, ranges algorithms), so Kodi links its own copy.
#
# Usage: build-libcxx.sh <llvm-project source dir> <sysroot> <install prefix>
#        Needs the host clang/lld of the same LLVM version as the source.

set -euo pipefail

SRC=$1
SYSROOT=$2
PREFIX=$3
SDK_BUILTINS=${VEGA_SDK_BUILTINS:?set VEGA_SDK_BUILTINS to the SDK armv7 clang_rt lib/linux directory}
CMAKE=${CMAKE:-cmake}
NINJA=${NINJA:-ninja}

RESOURCE_DIR=$PREFIX/clang-resource
mkdir -p "$RESOURCE_DIR/lib"
ln -sfn "$(clang -print-resource-dir)/include" "$RESOURCE_DIR/include"
ln -sfn "$SDK_BUILTINS" "$RESOURCE_DIR/lib/linux"

FLAGS="--target=armv7a-linux-gnueabihf -resource-dir=$RESOURCE_DIR -mcpu=cortex-a7 -mthumb -mfpu=neon-vfpv4 -mfloat-abi=hard -fPIC"
BUILD=$PREFIX/build-runtimes
rm -rf "$BUILD"
"$CMAKE" -G Ninja -DCMAKE_MAKE_PROGRAM="$NINJA" -S "$SRC/runtimes" -B "$BUILD" \
  -DLLVM_ENABLE_RUNTIMES="libcxx;libcxxabi;libunwind" \
  -DCMAKE_BUILD_TYPE=Release -DCMAKE_INSTALL_PREFIX="$PREFIX" \
  -DCMAKE_SYSTEM_NAME=Linux -DCMAKE_SYSTEM_PROCESSOR=armv7 -DCMAKE_SYSROOT="$SYSROOT" \
  -DCMAKE_C_COMPILER=clang -DCMAKE_CXX_COMPILER=clang++ -DCMAKE_ASM_COMPILER=clang \
  -DCMAKE_AR="$(command -v llvm-ar)" -DCMAKE_RANLIB="$(command -v llvm-ranlib)" \
  "-DCMAKE_C_FLAGS=$FLAGS" "-DCMAKE_CXX_FLAGS=$FLAGS" "-DCMAKE_ASM_FLAGS=$FLAGS" \
  "-DCMAKE_EXE_LINKER_FLAGS=-fuse-ld=lld -rtlib=compiler-rt --unwindlib=none" \
  -DCMAKE_TRY_COMPILE_TARGET_TYPE=STATIC_LIBRARY \
  -DLIBCXX_ENABLE_SHARED=OFF -DLIBCXXABI_ENABLE_SHARED=OFF -DLIBUNWIND_ENABLE_SHARED=OFF \
  -DLIBCXX_USE_COMPILER_RT=ON -DLIBCXXABI_USE_COMPILER_RT=ON -DLIBUNWIND_USE_COMPILER_RT=ON \
  -DLIBCXXABI_USE_LLVM_UNWINDER=ON -DLIBCXX_ENABLE_STATIC_ABI_LIBRARY=ON \
  -DLIBCXXABI_ENABLE_STATIC_UNWINDER=ON \
  -DLIBCXX_INCLUDE_TESTS=OFF -DLIBCXX_INCLUDE_BENCHMARKS=OFF \
  -DLIBCXXABI_INCLUDE_TESTS=OFF -DLIBUNWIND_INCLUDE_TESTS=OFF
"$NINJA" -C "$BUILD" install
