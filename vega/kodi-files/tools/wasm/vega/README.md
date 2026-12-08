# Kodi for Vega OS (Fire TV Stick 4K Select)

Vega OS does not run Android apps, so the Android build of Kodi cannot be
installed. This directory is a Vega (React Native) app that bundles Kodi's
WebAssembly build (see [`docs/README.WASM.md`](../../../docs/README.WASM.md))
and runs it full-screen in a Vega WebView. Once installed it needs nothing
else: no PC, no server.

On Fedora, `setup-fedora.sh` does everything below step by step, telling
you when to do something on the Fire TV:
```
tools/wasm/vega/setup-fedora.sh
```

How it works:

- The Kodi build (`kodi.html`, `kodi.js`, `kodi.wasm`, `kodi.data`,
  `audio_worklet_processor.js`) is packaged in the `.vpkg` under
  `/pkg/assets/raw/kodi`.
- A small C++ Turbo Module (`turbo-module/`) serves that directory on
  `http://127.0.0.1:48765`, inside the app. Loading the files straight from
  `file://` does not work: the Vega WebView blocks a local page from loading
  further local files. Serving from localhost also makes the page a secure
  context, and the server sends the COOP/COEP headers Kodi's threads need
  for `SharedArrayBuffer`.
- `src/App.tsx` starts the server, shows the page and forwards the remote's
  buttons to Kodi.

> [!WARNING]
> **Kodi does not run yet.** Tested on a Fire TV Stick 4K Select (Vega OS
> 2.0): the app installs, starts, serves Kodi from localhost and Kodi's page
> loads, but the Vega WebView (Chrome 144, WebView mode) never enables
> `SharedArrayBuffer`. It reports `crossOriginIsolated=false` although the
> page is a secure context and receives the COOP/COEP headers (and
> `Document-Isolation-Policy`), and no WebView prop or manifest setting
> changes that. Kodi's WASM build needs `SharedArrayBuffer` for its threads,
> so it stops with `DataCloneError: ... SharedArrayBuffer transfer requires
> self.crossOriginIsolated`. WebAssembly, WebGL 2 and `AudioWorklet` are
> available. The page's console is forwarded to the device log; see
> *Debugging*.

## Files

| File | Purpose |
|---|---|
| `src/App.tsx` | Starts the server, full-screen WebView, remote button mapping. |
| `manifest.toml` | Vega package metadata: id `tv.kodi.vega`, WebView, media and audio services. |
| `turbo-module/kepler/turbo-modules/StaticServer.cpp` | The localhost file server (plain POSIX C++). |
| `turbo-module/kepler/turbo-modules/KodiServer.*`, `kepler/AutoLinkInit.cpp`, `src/KodiServer.ts` | Exposes `KodiServer.start(root, port)` to JavaScript. |
| `turbo-module/CMakeLists.txt`, `react-native.config.js` | Native build and autolinking. |
| `assets/raw/kodi/` | Kodi's web files; filled in by the `package_vega` target, not checked in. |

## Remote buttons

| Remote | Sent to Kodi as | Kodi action (default keymap) |
|---|---|---|
| D-pad | Arrow keys | Navigate |
| Select | Enter | Select |
| Back | `Back` (browser_back) | Back; on Home opens the power menu (Exit) |
| Menu | `c` | Context menu |
| Play/Pause | Space | Pause |
| Rewind / Fast forward | `r` / `f` | Rewind / Fast forward |

If the WebView turns out to deliver real key events to the page, the page
script stops injecting so nothing arrives twice.

## 1. Build Kodi for WASM

Follow [`docs/README.WASM.md`](../../../docs/README.WASM.md) sections 2–5
(Emscripten, depends, `cmakebuildsys`, `make`), then stage the Vega app with
Kodi bundled in it:
```
make -C $HOME/kodi/build-wasm package_vega
```

The ready-to-build app is now in `$HOME/kodi/build-wasm/vega_packaging/Kodi`.

## 2. Build and install the app

One-time setup: an Amazon Developer account, the Vega SDK and `vega` CLI
installed, and the Fire TV in Developer Mode, registered to that account and
visible in `vega device list`. Amazon allows installing apps outside the
Appstore only this way.

```
cd $HOME/kodi/build-wasm/vega_packaging/Kodi/turbo-module
npm install
npm run codegen
cd ..
npm install
vega exec npm run build:release
vega device install-app --packagePath build/armv7-release/kodi-vega_armv7.vpkg
vega device launch-app --appName tv.kodi.vega.main
```

`npm run codegen` generates the Turbo Module base class
(`kepler/turbo-modules/generated/KodiServerSpec.*`) from `src/KodiServer.ts`.
The `.vpkg` file name follows the project name; use
`find build -name '*.vpkg'` if it differs. The Fire TV Stick 4K Select uses
the `armv7` package. The Vega Virtual Device lacks the WebView, so test on the
stick.

After this the PC can be disconnected. Kodi appears among the stick's apps
and keeps its settings and library between launches (they are stored in the
WebView's IndexedDB for `http://127.0.0.1:48765`, so the port must not
change). To update Kodi, rebuild and install again.

## Debugging

The app forwards the page's console and uncaught errors to the device log,
prefixed with `[page]`, and logs the WebView's capabilities at start-up
(`[kodi-vega] crossOriginIsolated=... SharedArrayBuffer=...`):
```
vega exec vda shell 'loggingctl log -f'
```
If the app itself crashes, its JavaScript error is in the crash reports:
`vega device copy-logs -a SYSTEM_TOMBSTONE/acr --dir <dir>`. If the server
cannot start, the app shows the error instead of Kodi.

`manifest.toml` allows plain http only to `127.0.0.1`
(`[network-traffic-policy.cleartext]`); without it the WebView refuses the
localhost page with `net::ERR_CLEARTEXT_NOT_PERMITTED`. The interactive
component id (`tv.kodi.vega.main`) must match the name in `app.json`, or
the app aborts at launch.

## Limits

The WASM port's own limits apply (no binary add-ons, see
[`docs/README.WASM.md`](../../../docs/README.WASM.md)). Plain browsers have
no raw sockets, so Kodi reaches http(s) sources with XMLHttpRequest: media
servers must send CORS headers. SMB/NFS sources are not available.
