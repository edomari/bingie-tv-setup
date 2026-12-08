#!/usr/bin/env bash
# SPDX-License-Identifier: GPL-2.0-or-later
#
# Guided setup for Kodi on a Vega OS Fire TV (e.g. Fire TV Stick 4K Select),
# for Fedora. Installs the prerequisites, builds Kodi for WebAssembly,
# installs the Vega SDK, connects the Fire TV and installs Kodi on it.
#
# Usage:
#   tools/wasm/vega/setup-fedora.sh            run, resuming after the last finished step
#   tools/wasm/vega/setup-fedora.sh --from N   start again at step N
#   tools/wasm/vega/setup-fedora.sh --list     list the steps
#
# Progress is saved in ~/.kodi-vega-setup, the full log in
# ~/.kodi-vega-setup/setup.log.

set -Eeuo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
KODI_SRC="$(cd "$SCRIPT_DIR/../../.." && pwd)"
BUILD_DIR="$KODI_SRC/build-wasm"
DEPENDS_PREFIX="$HOME/kodi-wasm-depends"
EMSDK_DIR="$HOME/emsdk"
EMSDK_VERSION="6.0.13"
VEGA_INSTALLER_URL="https://sdk-installer.vega.labcollab.net/get_vvm.sh"
APP_STAGE="$BUILD_DIR/vega_packaging/Kodi"
APP_COMPONENT="tv.kodi.vega.main"
STATE_DIR="$HOME/.kodi-vega-setup"
STATE_FILE="$STATE_DIR/done"
LOG_FILE="$STATE_DIR/setup.log"
JOBS="$(getconf _NPROCESSORS_ONLN)"
FEDORA_CA_BUNDLE="/etc/pki/ca-trust/extracted/pem/tls-ca-bundle.pem"

STEPS=(
  "check_system|Check this computer"
  "install_packages|Install Fedora packages"
  "install_emsdk|Install the Emscripten SDK $EMSDK_VERSION"
  "build_depends|Build Kodi's dependencies for WebAssembly (long)"
  "build_kodi|Build Kodi for WebAssembly (long)"
  "install_vega_sdk|Install Amazon's Vega SDK"
  "enable_devmode|Put the Fire TV in Developer Mode"
  "connect_device|Connect the Fire TV to this computer"
  "build_app|Build the Kodi Vega app (.vpkg)"
  "install_app|Install Kodi on the Fire TV"
)

# ---------------------------------------------------------------------------
# Output helpers
# ---------------------------------------------------------------------------
if [[ -t 1 ]]; then
  B=$'\e[1m'; DIM=$'\e[2m'; RED=$'\e[31m'; GRN=$'\e[32m'; YEL=$'\e[33m'; CYN=$'\e[36m'; R=$'\e[0m'
else
  B=""; DIM=""; RED=""; GRN=""; YEL=""; CYN=""; R=""
fi

say()  { printf '%s\n' "$*"; }
info() { printf '%s==>%s %s\n' "$CYN" "$R" "$*"; }
ok()   { printf '%s ✔ %s%s\n' "$GRN" "$*" "$R"; }
warn() { printf '%s ! %s%s\n' "$YEL" "$*" "$R"; }
die()  { printf '%s ✘ %s%s\n' "$RED" "$*" "$R" >&2; exit 1; }

# Shows a boxed instruction for something the user has to do by hand.
action() {
  printf '\n%s┌─ YOUR TURN %s\n' "$YEL$B" "$R"
  local line
  for line in "$@"; do
    printf '%s│%s %s\n' "$YEL$B" "$R" "$line"
  done
  printf '%s└────────────%s\n' "$YEL$B" "$R"
}

pause() {
  printf '\n%sPress Enter when done (Ctrl-C to stop; rerun the script to resume)…%s' "$B" "$R"
  read -r _ </dev/tty
}

confirm() {
  local answer
  printf '%s%s [Y/n] %s' "$B" "$1" "$R"
  read -r answer </dev/tty
  [[ -z "$answer" || "$answer" =~ ^[Yy] ]]
}

ask() {
  local answer
  printf '%s%s %s' "$B" "$1" "$R" >/dev/tty
  read -r answer </dev/tty
  printf '%s' "$answer"
}

run() {
  printf '%s$ %s%s\n' "$DIM" "$*" "$R"
  "$@"
}

trap 'printf "%s ✘ Command failed: %s%s\n" "$RED" "$BASH_COMMAND" "$R" >&2' ERR

load_emsdk() {
  [[ -f "$EMSDK_DIR/emsdk_env.sh" ]] || die "Emscripten is not installed; run step 3."
  set +u
  # shellcheck disable=SC1091
  source "$EMSDK_DIR/emsdk_env.sh" >/dev/null 2>&1
  set -u
  # The depends build puts its own Python (with its own OpenSSL) first on
  # PATH; without this it cannot verify HTTPS when emcc downloads ports.
  export SSL_CERT_FILE="$FEDORA_CA_BUNDLE"
}

load_vega() {
  if [[ -f "$HOME/vega/env" ]]; then
    set +u
    # shellcheck disable=SC1091
    source "$HOME/vega/env"
    set -u
  fi
  command -v vega >/dev/null || die "The vega CLI is not installed; run step 6."
}

# Shows the connected devices and lets the user confirm the Fire TV is there.
device_visible() {
  run vega device list || true
  confirm "Is your Fire TV listed above?"
}

# ---------------------------------------------------------------------------
# Steps
# ---------------------------------------------------------------------------
check_system() {
  [[ $EUID -ne 0 ]] || die "Run this script as your normal user, not root (it uses sudo where needed)."
  grep -qi '^ID=fedora' /etc/os-release || die "This script is for Fedora."
  [[ -f "$KODI_SRC/version.txt" && -d "$KODI_SRC/tools/depends" ]] ||
    die "Run the script from inside the Kodi source tree (expected it at $KODI_SRC)."
  ok "Kodi source: $KODI_SRC"
  [[ -f "$FEDORA_CA_BUNDLE" ]] || die "Fedora's CA certificate bundle is missing ($FEDORA_CA_BUNDLE); run: sudo dnf reinstall ca-certificates"

  local free_gb
  free_gb=$(( $(df -Pk "$HOME" | awk 'NR==2 {print $4}') / 1024 / 1024 ))
  if (( free_gb < 50 )); then
    warn "Only ${free_gb} GB free in $HOME. The full build needs about 50 GB (Kodi build ~25 GB, Vega SDK ~20 GB)."
    confirm "Continue anyway?" || exit 1
  else
    ok "${free_gb} GB free disk space"
  fi

  ok "$JOBS CPU cores will be used for building"
  say ""
  say "What you will need along the way:"
  say "  • Internet access (several GB of downloads)"
  say "  • An Amazon Developer account (free): https://developer.amazon.com"
  say "  • The Fire TV plugged into a TV, on the same network as this PC"
  say "  • A few hours: the Kodi build is long (you can leave it running)"
}

install_packages() {
  info "Installing build tools with dnf (you may be asked for your password)."
  run sudo dnf install -y \
    git curl wget jq lz4 tar xz bzip2 gzip unzip zip patch file which rsync \
    make cmake ninja-build autoconf automake libtool pkgconf-pkg-config gettext gettext-devel \
    gperf nasm flex bison gcc gcc-c++ perl python3 python3-devel python3-pip libcurl-devel zlib-devel ca-certificates \
    java-25-openjdk-headless nodejs npm openssl

  # Amazon lists libpython3.8 for Linux hosts; Fedora may not ship it.
  if ! sudo dnf install -y python3.8 2>/dev/null; then
    warn "python3.8 is not available on this Fedora release; continuing without it."
    warn "If a vega command later fails mentioning libpython3.8, see Amazon's install troubleshooting page."
  fi

  local node_major
  node_major=$(node -p 'process.versions.node.split(".")[0]')
  (( node_major >= 20 )) || die "Node.js $node_major is too old; version 20 or newer is required."
  ok "Node.js $(node --version)"
}

install_emsdk() {
  if [[ ! -d "$EMSDK_DIR/.git" ]]; then
    run git clone https://github.com/emscripten-core/emsdk.git "$EMSDK_DIR"
  fi
  run git -C "$EMSDK_DIR" pull --ff-only
  run "$EMSDK_DIR/emsdk" install "$EMSDK_VERSION"
  run "$EMSDK_DIR/emsdk" activate "$EMSDK_VERSION"
  load_emsdk
  ok "$(emcc --version | head -1)"
}

build_depends() {
  load_emsdk
  warn "This compiles all of Kodi's libraries for WebAssembly. Expect 1–3 hours."
  say "You can leave the computer; nothing needs your attention until it finishes."
  cd "$KODI_SRC/tools/depends"
  run ./bootstrap
  run ./configure \
    --host=wasm32-unknown-emscripten \
    --with-platform=wasm \
    --prefix="$DEPENDS_PREFIX" \
    --disable-debug
  if ! run make -j"$JOBS"; then
    warn "Parallel build failed; retrying single-threaded to get a clear error."
    run make
  fi
  [[ -x "$DEPENDS_PREFIX/x86_64-linux-gnu-native/bin/cmake" ]] ||
    die "The dependencies build did not finish (no cmake in $DEPENDS_PREFIX); see the errors above."
  ok "Dependencies built in $DEPENDS_PREFIX"
}

build_kodi() {
  load_emsdk
  warn "Compiling Kodi itself. Expect 30–90 minutes."
  run make -C "$KODI_SRC/tools/depends/target/cmakebuildsys" BUILD_DIR="$BUILD_DIR"
  run make -C "$BUILD_DIR" -j"$JOBS"
  run make -C "$BUILD_DIR" package_vega
  [[ -s "$APP_STAGE/assets/raw/kodi/kodi.wasm" ]] ||
    die "Kodi was not staged into $APP_STAGE; see the errors above."
  ok "Kodi built; app staged in $APP_STAGE"
}

install_vega_sdk() {
  if command -v vega >/dev/null || [[ -f "$HOME/vega/env" ]]; then
    load_vega
    ok "Vega SDK already installed: $(vega --version 2>/dev/null | tr '\n' ' ')"
    return
  fi
  say "Amazon's installer will be downloaded and run:"
  say "  $VEGA_INSTALLER_URL"
  say "It installs the Vega CLI and SDK into ~/vega (about 20 GB) and adds ~/vega/env to your shell profile."
  say "Amazon documents it for Ubuntu and macOS; Fedora is not officially listed."
  confirm "Download and run it now?" || die "The Vega SDK is required to build and install the app."
  curl -fsSL "$VEGA_INSTALLER_URL" | bash
  load_vega
  ok "$(vega --version | tr '\n' ' ')"
}

enable_devmode() {
  load_vega
  action \
    "1. Plug the Fire TV into your TV's HDMI port and into its power adapter." \
    "   Finish its first-time setup and sign in to your Amazon account." \
    "2. Connect it to the SAME Wi-Fi/network as this PC." \
    "3. On the Fire TV go to:  Settings › My Fire TV › About" \
    "4. Highlight the device name (e.g. \"Fire TV Stick 4K Select\") and press" \
    "   the centre (Select) button 7 times, until it says you are a developer." \
    "5. Press Back. Open:  Developer options › Developer Mode › Continue" \
    "6. A 6-character code (letters and numbers) appears on the TV. Leave it on screen."
  pause

  info "Signing in to your Amazon Developer account. A browser window opens: sign in and click Allow."
  local login
  if ! login=$(vega devmode login 2>&1 | tee /dev/tty); then
    grep -qi 'already logged in' <<<"$login" || die "Signing in to Amazon failed; see the message above."
    ok "Already signed in to Amazon"
  fi

  local code
  while true; do
    code=$(ask "Type the 6-character code shown on the TV (letters and numbers):")
    code=$(printf '%s' "$code" | tr -d '[:space:]' | tr '[:lower:]' '[:upper:]')
    [[ "$code" =~ ^[A-Z0-9]{6}$ ]] && break
    warn "The code is 6 letters/numbers (e.g. 9050PH), try again."
  done
  run vega devmode enable-device --code "$code"

  action \
    "The Fire TV now reboots into Developer Mode." \
    "Wait until it is back on the home screen."
  pause
  ok "Developer Mode enabled"
}

connect_device() {
  load_vega
  say "The PC talks to the Fire TV over your home network (recommended), or over USB."
  say "Most Fire TV sticks use their only USB port for power, so the network is easier."
  local mode ip=""
  mode=$(ask "Connect over [n]etwork or [u]sb? [n]:")

  if [[ "$mode" =~ ^[Uu] ]]; then
    action \
      "1. On the Fire TV: Settings › My Fire TV › Developer options ›" \
      "   Connection Mode › USB." \
      "2. Connect the stick's USB port to this PC with a USB data cable" \
      "   (not a charge-only cable). If the stick loses power from the PC" \
      "   port, use the network option instead."
    pause
  else
    action \
      "1. On the Fire TV: Settings › My Fire TV › Developer options ›" \
      "   Connection Mode › TCP/IP." \
      "2. Find its IP address: Settings › My Fire TV › About › Network."
    pause
    while true; do
      ip=$(ask "Type the Fire TV's IP address (e.g. 192.168.1.50):")
      [[ "$ip" =~ ^[0-9]+\.[0-9]+\.[0-9]+\.[0-9]+$ ]] && break
      warn "That does not look like an IP address, try again."
    done
    run vega exec vda connect "$ip:5555"
  fi

  info "Looking for the device…"
  sleep 3
  until device_visible; do
    action \
      "Check that the Fire TV is on, Developer Mode is enabled, the" \
      "Connection Mode matches your choice and the cable/network works." \
      "For the network: PC and Fire TV must be on the same network."
    if [[ ! "$mode" =~ ^[Uu] ]] && confirm "Retry connecting to $ip?"; then
      run vega exec vda connect "$ip:5555" || true
    else
      pause
    fi
  done
  ok "Fire TV connected"
}

build_app() {
  load_vega
  [[ -d "$APP_STAGE" ]] || die "The staged app is missing; run step 5 (build Kodi) first."
  [[ -s "$APP_STAGE/assets/raw/kodi/kodi.wasm" ]] || die "Kodi's web files are missing from $APP_STAGE/assets/raw/kodi."

  info "Building the native localhost server module"
  cd "$APP_STAGE/turbo-module"
  run npm install --ignore-scripts
  run npm run codegen
  run vega exec npm run build

  info "Building the Kodi app package"
  cd "$APP_STAGE"
  run npm install
  run vega exec npm run build:release

  local vpkg
  vpkg=$(find "$APP_STAGE/build" -name '*armv7*.vpkg' -type f | head -1)
  [[ -n "$vpkg" ]] || die "No armv7 .vpkg was produced; see the output above."
  printf '%s\n' "$vpkg" >"$STATE_DIR/vpkg"
  ok "Built $vpkg ($(du -h "$vpkg" | cut -f1))"
}

install_app() {
  load_vega
  local vpkg
  vpkg=$(cat "$STATE_DIR/vpkg" 2>/dev/null || true)
  [[ -f "$vpkg" ]] || die "No built package found; run step 9."

  until device_visible; do
    action "Turn the Fire TV on and reconnect it as in step 8" \
      "(or rerun this script with --from 8)."
    pause
  done

  info "Installing Kodi on the Fire TV (the package is large; this can take a few minutes)"
  run vega device install-app --packagePath "$vpkg"
  run vega device launch-app --appName "$APP_COMPONENT"

  action \
    "Kodi should now be starting on your TV." \
    "The first start takes a little longer while it sets up its library." \
    "" \
    "You can now unplug the USB cable / close this terminal: Kodi stays" \
    "installed and runs on the Fire TV without this PC." \
    "Find it later under Apps on the Fire TV home screen." \
    "" \
    "If it stays on the splash screen, see 'Debugging' in" \
    "  $SCRIPT_DIR/README.md"
  ok "All done!"
}

# ---------------------------------------------------------------------------
# Driver
# ---------------------------------------------------------------------------
list_steps() {
  local i=1 entry
  for entry in "${STEPS[@]}"; do
    local name="${entry%%|*}" title="${entry#*|}" mark="  "
    grep -qx "$name" "$STATE_FILE" 2>/dev/null && mark="${GRN}✔${R} "
    printf '  %s%2d. %s\n' "$mark" "$i" "$title"
    i=$((i + 1))
  done
}

main() {
  mkdir -p "$STATE_DIR"
  touch "$STATE_FILE"

  local from=0
  case "${1:-}" in
    --list) list_steps; exit 0 ;;
    --from)
      [[ "${2:-}" =~ ^[0-9]+$ ]] || die "Usage: $0 --from <step number>"
      from="$2"
      local n=1 entry
      for entry in "${STEPS[@]}"; do
        (( n >= from )) && sed -i "/^${entry%%|*}\$/d" "$STATE_FILE"
        n=$((n + 1))
      done
      ;;
    "") ;;
    *) die "Unknown option $1 (use --list or --from N)" ;;
  esac

  exec > >(tee -a "$LOG_FILE") 2>&1

  printf '\n%sKodi for Vega OS Fire TV — guided setup (Fedora)%s\n\n' "$B" "$R"
  list_steps
  say ""

  local i=1 entry
  for entry in "${STEPS[@]}"; do
    local name="${entry%%|*}" title="${entry#*|}"
    if grep -qx "$name" "$STATE_FILE"; then
      i=$((i + 1))
      continue
    fi
    CURRENT_STEP="$i. $title"
    printf '\n%s━━━ Step %d/%d: %s ━━━%s\n' "$B$CYN" "$i" "${#STEPS[@]}" "$title" "$R"
    set +e
    ( set -e; "$name" )
    local rc=$?
    set -e
    if (( rc != 0 )); then
      printf '\n%s ✘ Step %s failed.%s\n' "$RED" "$CURRENT_STEP" "$R" >&2
      say "   The full log is in $LOG_FILE"
      say "   Fix the problem above, then run the script again; it resumes at this step."
      exit 1
    fi
    echo "$name" >>"$STATE_FILE"
    i=$((i + 1))
  done
}

main "$@"
