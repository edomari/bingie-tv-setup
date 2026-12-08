# Kodi for Vega OS (the port)

The source of the Kodi port for Fire TV sticks with Vega OS, kept here so that it is
not only on one PC. It was written in `~/Vega/xbmc` as changes to Kodi's `master` at the
commit in `KODI_COMMIT` (Kodi 23.0-ALPHA1).

| Path | Contents |
|---|---|
| `KODI_COMMIT` | the Kodi commit the port applies to |
| `kodi-changes.patch` | changes to Kodi's own files (build system, depends, platform, audio, Python) |
| `kodi-files/` | the port's new files, at their place in the Kodi tree: `xbmc/platform/vega`, `xbmc/windowing/vega`, `AESinkVega`, the cmake files, `tools/vega-native` (the Vega app that packages Kodi) and `tools/wasm/vega` (the earlier WebAssembly attempt) |
| `apply-port.sh` | applies the two to a clean Kodi checkout |
| `build-env/` | the cross-toolchain scripts from `~/vega-kodi`: clang wrappers and `env.sh` (host LLVM + the Vega SDK sysroot + a libc++ built by `tools/vega-native/build-libcxx.sh`) and the CMake toolchain file for binary add-ons. They still hold this PC's absolute paths |

Not included: build outputs, `node_modules`, the staged Kodi (`assets/raw/kodi`,
`turbo-module/prebuilt`), the sysroot, libc++ and the Vega SDK.
`tools/vega-native/turbo-module/kepler/iface/` holds hand-written declarations of
`IComponentInstanceInfo`, a Vega OS system interface that the SDK does not publish
(found in the stick's `/usr/lib`), in the format of the SDK's generated headers. Being
undocumented, it may change with a Vega OS update. The SDK itself is Amazon's
("Program Materials License") and is not included.

```
git clone https://github.com/xbmc/xbmc.git kodi
vega/apply-port.sh kodi
```

Then build Kodi for Vega, stage it with `kodi/tools/vega-native/stage.sh` and build the
package with `installer/build_vega.py --vega-native kodi/tools/vega-native`.
A script that does the whole build from scratch is still to be written.

The port is GPL-2.0-or-later, like Kodi.
