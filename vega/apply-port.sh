#!/usr/bin/env bash
# Put the Vega OS port onto a Kodi source tree at the commit in KODI_COMMIT.
#
# Usage: vega/apply-port.sh <kodi source dir>
#   e.g. git clone https://github.com/xbmc/xbmc.git kodi && vega/apply-port.sh kodi
#
# Checks out KODI_COMMIT, applies kodi-changes.patch (changes to Kodi's own files)
# and copies kodi-files/ (the port's new files) over the tree.
set -euo pipefail

HERE=$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)
SRC=${1:?usage: apply-port.sh <kodi source dir>}
COMMIT=$(cat "$HERE/KODI_COMMIT")

cd "$SRC"
if [[ -n $(git status --porcelain --untracked-files=no) ]]; then
  echo "$SRC has uncommitted changes: use a clean Kodi checkout." >&2
  exit 1
fi
git checkout -q "$COMMIT"
git apply --binary "$HERE/kodi-changes.patch"
cp -a "$HERE/kodi-files/." .
echo "Vega OS port applied to $SRC (Kodi $COMMIT)."
