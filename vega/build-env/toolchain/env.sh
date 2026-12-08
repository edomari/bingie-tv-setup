# Cross toolchain for Vega OS armv7: host clang/lld (LLVM 22) + the Vega SDK
# sysroot + libc++ 22 built by tools/vega-native/build-libcxx.sh.
VEGA_CLANG_BIN="/usr/bin"
VEGA_SYSROOT="/home/eldom/vega-kodi/sysroot-armv7"
VEGA_LIBCXX="/home/eldom/vega-kodi/libcxx22"
VEGA_RESOURCE_DIR="$VEGA_LIBCXX/clang-resource"
VEGA_CFLAGS="--target=armv7a-linux-gnueabihf --sysroot=$VEGA_SYSROOT -resource-dir=$VEGA_RESOURCE_DIR -mcpu=cortex-a7 -mthumb -mfpu=neon-vfpv4 -mfloat-abi=hard"
VEGA_CXXFLAGS="-nostdinc++ -isystem $VEGA_LIBCXX/include/c++/v1"
VEGA_LDFLAGS="-fuse-ld=lld -rtlib=compiler-rt -unwindlib=none -Wl,--dynamic-linker=/lib/ld-linux-armhf.so.3"
VEGA_CXXLDFLAGS="-nostdlib++ -Wl,--exclude-libs,libc++.a:libc++abi.a:libunwind.a $VEGA_LIBCXX/lib/libc++.a $VEGA_LIBCXX/lib/libc++abi.a $VEGA_LIBCXX/lib/libunwind.a -lpthread -ldl"
