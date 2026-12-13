# Bingie + Stream4Me for Android TVs

A guided installer that runs on a PC (Windows, macOS, Linux) and sets up Kodi on an
Android TV, Google TV or Fire TV. The only thing done on the TV itself is turning on
debugging. The installer:

1. installs **Kodi 21** if it is missing (official APK, checked with SHA-256);
2. adds the **Stream4Me** file source (`https://stream4me.github.io/repo/`) and installs
   Stream4Me, already configured;
3. installs the **Bingie** skin with all its dependencies and builds it around the
   Stream4Me channels the user picks, in the order picked:
   - rows on Home and in the Movies and TV Shows hubs;
   - "Continue watching";
   - an entry per channel in the side menu;
   - a results row per channel in search;
   - episode lists with thumbnails and titles (TMDb).

| Channel | Rows |
|---|---|
| RaiPlay | Movies, Italian series, International series, TV programmes |
| Mediaset Infinity | Most watched movies today, Latest movies, Trending series, Most watched series |
| La7 | TV programmes, Movies |
| Pluto TV | On demand |
| Discovery+ | Programmes |

RaiPlay, Mediaset Infinity and La7 are chosen by default. Running the installer again
changes the channels.

Before changing Kodi it saves a backup of the settings to the PC, and it can restore it.

## Usage

**Windows:** download `BingieTV-Setup-<version>.exe` from the Releases page and run it.
It is a classic setup wizard (Back / Next / Cancel) with Python built in. Windows may
show "Windows protected your PC" because the program is not signed: click *More info ›
Run anyway*.

**Linux:** download `BingieTV-Setup-<version>-linux-x86_64.tar.gz`, extract it and run
`BingieTV-Setup-<version>` (double-click it, or `./BingieTV-Setup-<version>` in a terminal).
It is the same wizard with Python built in. It runs on any x86-64 distribution with
glibc 2.31 or newer (Debian 11+, Ubuntu 20.04+, Fedora 32+, RHEL/Alma/Rocky 9+, openSUSE,
Arch, Mint, …); every release is tested on Fedora, Debian, Ubuntu, openSUSE and Arch.
On GNOME, if a double-click does not start it, right-click › *Run as a Program*.

**macOS:** download `BingieTV-Setup-<version>-macos-universal.zip` from the Releases page,
extract it and open `BingieTV Setup.app` (Python built in, nothing else to install; runs on
Apple Silicon and Intel Macs with macOS 10.13 or newer). The app is not signed by Apple, so
the first time macOS refuses to open it: right-click › *Open* › *Open*, or on macOS 15 and
later open it once, then *System Settings › Privacy & Security › Open Anyway*. You can move
the app to Applications first.

Without the app: download `BingieTV-Installer-<version>.zip` (or the repository itself:
*Code › Download ZIP* or `git clone`), extract it and double-click `Install-Mac.command`
(the first time: right-click › *Open*). It needs Python 3, best from python.org. It opens
the same wizard when Python has a working Tk (python.org does; Apple's own `python3` does
not on recent macOS), otherwise it runs the same steps in the Terminal.

From a copy of the repository, on any system with Python 3:
`python3 installer/app/bingie_tv_gui.py` (wizard) or
`python3 installer/app/bingie_tv_installer.py` (terminal).

The wizard explains how to turn on debugging on the TV, finds the TV on the network
and does the rest (about 10 minutes). The TV and the PC must be on the same network.
The log is in `data/installer.log` (for the setup programs: `%LOCALAPPDATA%\BingieTV\data` on Windows,
`~/.local/share/BingieTV/data` on Linux, `~/Library/Application Support/BingieTV/data` on macOS).

### Devices that close Android/data to the PC

Some devices with Android 11 or later (seen on a projector) do not let ADB read or write
`/sdcard/Android/data`, where Kodi keeps its data. Setup notices it and tells Kodi to use
`/sdcard/kodi_data` instead, through `/sdcard/xbmc_env.properties`. If Kodi was already
installed there, it starts from scratch: Setup asks first, and the old data stays where it
was (delete `xbmc_env.properties` to go back to it). Other devices are not affected.

### Fire TV sticks with Vega OS

Vega OS sticks (Fire TV Stick 4K Select and later) have no Android and no official Kodi,
and the PC cannot write into an app's folders there. For them the installer installs a
complete Kodi package with Bingie, Stream4Me and the kit inside,
`BingieTV-Kodi-Vega-armv7.vpkg`, and leaves the chosen channels on the stick for the kit
to pick up. Setup recognises a Vega stick by itself. It takes the package from the
Downloads folder or the folder next to the setup program, or downloads it from the
latest release (which only works while the repository is public). The stick needs
developer mode and ADB debugging, like other Fire TVs. Backups are not possible on Vega
OS: the PC cannot read Kodi's settings there.

Started from the repository, the installer prepares the Bingie kit itself the first
time (it downloads about 100 MB, a few extra minutes); the release package already
contains it.

## Layout

| Path | Contents |
|---|---|
| `Install-Mac.command` | the macOS launcher; it works both from the zip and from the repository |
| `installer/app/bingie_tv_gui.py` | the setup wizard (tkinter) |
| `installer/app/bingie_tv_installer.py` | the installer engine, also usable as a terminal program (Python 3.8+ standard library only) |
| `installer/app/templates/` | Stream4Me settings applied to a new installation |
| `installer/build_installer.py` | builds `installer/dist/BingieTV-Installer-<ver>.zip` |
| `installer/build_app.py` | builds the setup program with Python built in: `BingieTV-Setup-<ver>.exe` on Windows, `BingieTV-Setup-<ver>-linux-x86_64.tar.gz` on Linux, `BingieTV-Setup-<ver>-macos-universal.zip` (`BingieTV Setup.app`) on macOS (PyInstaller) |
| `.github/workflows/release.yml` | on every published GitHub Release: builds the downloads and attaches them |
| `installer/build_vega.py` | builds `installer/dist/BingieTV-Kodi-Vega-armv7.vpkg`, Kodi for Vega OS with the kit, Stream4Me and the Stream4Me settings inside (needs the Vega SDK and a Vega build of Kodi; `--upload TAG` attaches it to a release) |
| `kit/src/service.bingie.s4me/` | Kodi add-on that finishes the setup at start-up and keeps it working after Stream4Me updates |
| `kit/sources.json` | the channels offered and their rows (each row is a path through the channel's own Stream4Me menus) |
| `kit/s4me/bingie_s4me.py` | Stream4Me module: rows, search rows and "Continue watching" for any channel |
| `kit/src/service.bingie.s4me/resources/lib/bingie_menus.py` | builds Bingie's Skin Shortcuts menus for the chosen channels (used by the service and the installer) |
| `kit/build_kit.py` | downloads Bingie and its dependencies (md5-checked) and builds `kit/dist/service.bingie.s4me-<ver>.zip` |
| `vega/` | the source of the Kodi port for Vega OS (a patch on Kodi plus its new files) and its toolchain scripts; see `vega/README.md` |
| `tools/` | development tools: `service.adb.bridge` + `kcmd.sh` run Kodi commands over adb |

## Build

```
python3 -I installer/build_installer.py
```

Publishing a Release on GitHub runs `.github/workflows/release.yml`, which builds the kit,
the zip, the Windows exe, the Linux program and the macOS app, checks each of them (`--check`) and attaches the downloads to the
release. Locally, the command above builds the kit if it is missing (about 100 MB; the dependencies stay in `kit/cache/`),
then the package in `installer/dist/`. Kodi, Stream4Me and adb are not included: the
installer downloads them from their official sources when it runs.

The Vega OS package cannot be built on GitHub (it needs the Vega SDK). Build it on a
PC that has the SDK and a Vega build of Kodi staged by its `stage.sh`, and attach it to
the release:

```
python3 -I installer/build_vega.py --upload v1.2.0
```

After changing the kit, raise `version` in `kit/src/service.bingie.s4me/addon.xml`:
the service re-applies the setup only when the version changes.

## Notes

- Unofficial project, not affiliated with Kodi, Bingie, Stream4Me or any of the channels.
  Stream4Me is not included in this repository: it is downloaded from its GitHub during
  installation. Users are responsible for the content they access and for respecting
  the rights of its owners.
- To add a channel, add it to `kit/sources.json` with the menu path of each row, then
  raise the kit version.
- Works with Kodi 21 (Omega); Bingie's components are pinned to their Omega versions.
