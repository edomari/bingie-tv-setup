<div align="center">

# Bingie TV Setup

**Bingie + Stream4Me on your Android TV, Google TV or Fire TV, set up from your computer, or in Kodi on the computer itself.**

[![Latest release](https://img.shields.io/github/v/release/edomari/bingie-tv-setup?label=download&color=96101f)](https://github.com/edomari/bingie-tv-setup/releases/latest)
![Windows](https://img.shields.io/badge/Windows-0078D6?logo=windows&logoColor=white)
![macOS](https://img.shields.io/badge/macOS-000000?logo=apple&logoColor=white)
![Linux](https://img.shields.io/badge/Linux-FCC624?logo=linux&logoColor=black)
![Kodi 21](https://img.shields.io/badge/Kodi-21%20Omega-17B2E7?logo=kodi&logoColor=white)

<img src="docs/screenshots/tv-home.jpg" alt="Bingie Home on the TV, with rows from RaiPlay" width="820">

</div>

A guided installer that runs on your computer and does everything over the network: the
only thing done on the TV itself is turning on debugging. In about 10 minutes the TV has:

- **Kodi 21** (installed if missing: official APK, checked with SHA-256);
- **Stream4Me**, with its file source (`https://stream4me.github.io/repo/`), already configured;
- **InputStream Adaptive** from Kodi's official repository, which StreamingCommunity's videos need (installed by the kit at Kodi's first start, without asking);
- the **Bingie** skin with all its dependencies, built around the channels you pick, in the order you pick:
  - rows on Home and in the Movies and TV Shows hubs, only from the channels you pick (Bingie's own Trakt and IMDb rows are left out: without a video library they open nothing);
  - "Continue watching"; the page of a film or episode says where you stopped, next to "Play";
  - a **Watchlist** page in the side menu: "Add to watchlist" is in the page of every film and series, next to "Play" and "More episodes";
  - an entry per channel in the side menu;
  - **Categories** in the side menu lists StreamingCommunity's films and series of each genre, the most watched first (when you pick that channel);
  - search results only from the channels you pick (only StreamingCommunity's when you pick it), not from TMDb;
  - a "Next episode" button in the player for StreamingCommunity series;
  - Up during a video opens the player menu at its top row (instead of Kodi's 10-minute jump);
  - Right and Left during a video, and the fast forward and rewind keys, move 10 seconds per press;
  - an "Episodes" tab for the StreamingCommunity series in "Continue watching": every season, from the first;
  - episode lists with thumbnails and titles (TMDb).

<table>
  <tr>
    <td><img src="docs/screenshots/tv-rows.jpg" alt="Rows from Mediaset Infinity on Bingie's Home"></td>
    <td><img src="docs/screenshots/tv-menu.jpg" alt="Bingie side menu with one entry per channel"></td>
  </tr>
  <tr>
    <td align="center"><sub>A row per channel on Home</sub></td>
    <td align="center"><sub>An entry per channel in the side menu</sub></td>
  </tr>
</table>

## Channels

| Channel | Rows |
|---|---|
| RaiPlay | Movies, Italian series, International series, TV programmes |
| Mediaset Infinity | Most watched movies today, Latest movies, Trending series, Most watched series |
| La7 | TV programmes, Movies |
| Pluto TV | On demand |
| Discovery+ | Programmes |
| Live TV: Italy, United Kingdom, United States, France, Germany, Spain | A "Live TV" row, a "Live TV: Sports" row and a menu entry |

The live channels are the free ones collected by [iptv-org](https://github.com/iptv-org/iptv)
(Rai, Nove, Real Time, Mediaset and local channels for Italy). They play through Kodi's
IPTV Simple Client, which the setup installs from Kodi's official repository the first time.
The kit downloads the lists again every day and leaves out the pay TV channels that turn up in
them (Sky, Eurosport, beIN, Canal+, ESPN, HBO and the like): they are not free to watch. The
"Live TV: Sports" row shows the free sports channels (for Italy Rai Sport, Sportitalia,
SuperTennis, the clubs' channels and more). Channels marked as geo-blocked work only from their
own country. Live TV is not available on Fire TV sticks with Vega OS: Kodi's repository has
no IPTV Simple Client for them.

RaiPlay, Mediaset Infinity, La7 and Live TV: Italy are chosen by default. Run the installer again and
choose *Install* to change the channels. Before changing Kodi it saves a backup of the settings to the
computer, and it can restore it.

## Download

Get the file for your system from the [latest release](https://github.com/edomari/bingie-tv-setup/releases/latest).
Every download has Python built in: nothing else to install.

| System | File | How to start it |
|---|---|---|
| **Windows** | `BingieTV-Setup-<version>.exe` | Run it. If Windows shows "Windows protected your PC" (the program is not signed): *More info › Run anyway*. |
| **macOS** (Apple Silicon and Intel, 10.13+) | `BingieTV-Setup-<version>-macos-universal.zip` | Extract it and open `BingieTV Setup.app` (you can move it to Applications first). It is not signed by Apple: the first time, right-click › *Open* › *Open*, or on macOS 15 and later open it once, then *System Settings › Privacy & Security › Open Anyway*. |
| **Linux** (x86-64, glibc 2.31+) | `BingieTV-Setup-<version>-linux-x86_64.tar.gz` | Extract it and double-click `BingieTV-Setup-<version>` (or run `./BingieTV-Setup-<version>`). On GNOME, if a double-click does not start it: right-click › *Run as a Program*. |

The Linux program runs on Debian 11+, Ubuntu 20.04+, Fedora 32+, RHEL/Alma/Rocky 9+,
openSUSE, Arch, Mint, …; every release is tested on Fedora, Debian, Ubuntu, openSUSE and Arch.

<details>
<summary><b>Other ways to run it</b> (with your own Python, or from the repository)</summary>

<br>

**With your own Python 3.8+**, on any system: download `BingieTV-Installer-<version>.zip`,
extract it and run, in its folder, `python3 app/bingie_tv_gui.py` (wizard) or
`python3 app/bingie_tv_installer.py` (terminal). The wizard needs a Python with a working Tk:
python.org's has it, Apple's own `python3` does not on recent macOS.

**From a copy of the repository**, on any system with Python 3:
`python3 installer/app/bingie_tv_gui.py` (wizard) or
`python3 installer/app/bingie_tv_installer.py` (terminal). The first time it prepares the
Bingie kit itself (it downloads about 100 MB, a few extra minutes); the release downloads
already contain it.

</details>

## Updating

Download the latest Setup, run it and choose **Update Bingie on my TV** (or *in Kodi on this
computer*). It does not ask for the channels: it takes them from the TV. It updates the Bingie setup,
the add-ons it brought and, on a TV, Kodi itself if it is older than the version Setup installs. The
channels, "Continue watching", the watchlist, menus you changed in Bingie and all the settings stay
as they are. Stream4Me updates itself.

From version 1.4.0 Bingie can also update itself, without a PC: open **Updates** in the side menu. The
page shows the installed and the latest version with its notes, and *Update now* installs it. Once a day
Bingie looks for a new version and tells you. Setup is still needed to update Kodi itself (on Vega OS, the
Kodi package); the page says so when it is.

## Kodi on this computer

Setup can also put Bingie in Kodi on the computer it runs on: choose *Install Bingie in
Kodi on this computer* on the first page (option 4 in the console version).

- **macOS and Windows:** if Kodi 21 is missing or too old, Setup downloads the official
  one from kodi.tv and installs it (on Windows it asks for permission to install).
- **Linux:** install Kodi 21 first, for example `flatpak install flathub tv.kodi.Kodi`
  or your distribution's package if it is version 21 or newer; Setup finds both.
- If Kodi is open, Setup closes it, saves a backup of its settings (if you want), copies
  Bingie, Stream4Me and the chosen channels, then starts Kodi again.

Kodi's settings stay in its usual folder: `~/Library/Application Support/Kodi` on macOS,
`%APPDATA%\Kodi` on Windows (the Microsoft Store version is found too), `~/.kodi` on Linux.

## How it works

1. **Turn on debugging on the TV.** The wizard shows the steps for your TV (Developer
   options › *USB debugging*, and *Network debugging* where there is one).
2. **Pick the channels** and their order.
3. **Choose your TV.** The wizard finds it on the network (the TV and the computer must be
   on the same network) and shows its name, when the TV announces one, or takes its IP address. The first time, accept the
   "Allow debugging?" prompt on the TV.
4. **Install.** Everything else is automatic, about 10 minutes.
5. **Watch.** Bingie opens on its Home screen, already set up.

<table>
  <tr>
    <td><img src="docs/screenshots/wizard-welcome.png" alt="Setup wizard: welcome page"></td>
    <td><img src="docs/screenshots/wizard-channels.png" alt="Setup wizard: choose the channels"></td>
  </tr>
  <tr>
    <td><img src="docs/screenshots/wizard-installing.png" alt="Setup wizard: installing"></td>
    <td><img src="docs/screenshots/wizard-finish.png" alt="Setup wizard: finished"></td>
  </tr>
</table>

The log is in `data/installer.log`; for the downloads above it is in
`%LOCALAPPDATA%\BingieTV\data` on Windows, `~/Library/Application Support/BingieTV/data`
on macOS and `~/.local/share/BingieTV/data` on Linux.

## Special devices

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
to pick up. Kodi is then restarted once, straight into Bingie. Setup recognises a Vega stick by itself. It takes the package from the
Downloads folder or the folder next to the setup program, or downloads it from the
latest release (which only works while the repository is public). The stick needs
developer mode and ADB debugging, like other Fire TVs. Backups are not possible on Vega
OS: the PC cannot read Kodi's settings there.

On these sticks the remote's volume and mute keys also change Kodi's own volume, for screens whose
volume the remote cannot control.

## For developers

### Layout

| Path | Contents |
|---|---|
| `installer/app/bingie_tv_gui.py` | the setup wizard (tkinter) |
| `installer/app/bingie_tv_installer.py` | the installer engine, also usable as a terminal program (Python 3.8+ standard library only) |
| `installer/app/templates/` | Stream4Me settings applied to a new installation |
| `installer/build_installer.py` | builds `installer/dist/BingieTV-Installer-<ver>.zip` |
| `installer/build_app.py` | builds the setup program with Python built in: `BingieTV-Setup-<ver>.exe` on Windows, `BingieTV-Setup-<ver>-linux-x86_64.tar.gz` on Linux, `BingieTV-Setup-<ver>-macos-universal.zip` (`BingieTV Setup.app`) on macOS (PyInstaller) |
| `.github/workflows/release.yml` | on every published GitHub Release: builds the downloads and attaches them |
| `installer/build_vega.py` | builds `installer/dist/BingieTV-Kodi-Vega-armv7.vpkg`, Kodi for Vega OS with the kit, Stream4Me and the Stream4Me settings inside (needs the Vega SDK and a Vega build of Kodi; `--upload TAG` attaches it to a release) |
| `kit/src/service.bingie.s4me/` | Kodi add-on that finishes the setup at start-up and keeps it working after Stream4Me updates |
| `kit/sources.json` | the channels offered and their rows (each row is a path through the channel's own Stream4Me menus) |
| `kit/s4me/bingie_s4me.py` | Stream4Me module: rows, search rows and "Continue watching" and the watchlist for any channel; "Next episode" for StreamingCommunity |
| `kit/src/service.bingie.s4me/resources/lib/bingie_menus.py` | builds Bingie's Skin Shortcuts menus for the chosen channels (used by the service and the installer) |
| `kit/src/service.bingie.s4me/resources/lib/bingie_osd.py` | adds the "Next episode" button to Bingie's player menu (the service re-applies it at every Kodi start) |
| `kit/src/service.bingie.s4me/resources/lib/bingie_info.py` | adds the "Episodes" tab and the watchlist button to Bingie's info dialog (re-applied the same way) |
| `kit/src/service.bingie.s4me/resources/lib/bingie_categories.py` | points Bingie's "Categories" page at StreamingCommunity's genres (re-applied the same way) |
| `kit/src/service.bingie.s4me/updates.py` | the "Updates" page; `resources/lib/bingie_update.py` downloads, checks and installs `BingieTV-Update-<version>.zip` from the latest release |
| `kit/setup.json` | the oldest Kodi (and Vega OS package) that needs no update with Setup: raise it when a release changes them |
| `kit/src/service.bingie.s4me/resources/lib/watchlist.py` | what the watchlist button runs: adds a title or takes it out (`bingie_watchlist.json` in Stream4Me's profile folder) |
| `kit/build_kit.py` | downloads Bingie and its dependencies (md5-checked) and builds `kit/dist/service.bingie.s4me-<ver>.zip` |
| `vega/` | the source of the Kodi port for Vega OS (a patch on Kodi plus its new files) and its toolchain scripts; see `vega/README.md` |
| `docs/screenshots/` | the pictures in this README |
| `tools/` | development tools: `service.adb.bridge` + `kcmd.sh` run Kodi commands over adb |

### Build

```
python3 -I installer/build_installer.py
```

Publishing a Release on GitHub runs `.github/workflows/release.yml`, which builds the kit,
the zip, the Windows exe, the Linux program and the macOS app, checks each of them (`--check`) and attaches the downloads to the
release; the macOS app is added separately when it is ready, without holding up the others. Locally, the command above builds the kit if it is missing (about 100 MB; the dependencies stay in `kit/cache/`),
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
- On TVs with little memory (1 to 1.5 GB, like many projectors and the Fire TV Stick) the
  installer sets Kodi up to use less of it: smaller posters and backgrounds, menus drawn at 720p,
  no button sounds, and one home row per channel (the Movies and TV Shows pages keep them all).
  To go back: delete `userdata/advancedsettings.xml` in Kodi's folder, and set
  Settings → System → Display → Limit GUI size back to Unlimited. On Vega OS the menus stay at
  1080p: Kodi has that setting only on Android.
- Works with Kodi 21 (Omega); Bingie's components are pinned to their Omega versions.
