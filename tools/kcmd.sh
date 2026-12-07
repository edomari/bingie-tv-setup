#!/usr/bin/env bash
# Usage: kcmd.sh 'Builtin(...)' '{"jsonrpc":...}' ...   -> runs on Kodi via service.adb.bridge
T=/sdcard/Android/data/org.xbmc.kodi/files/.kodi/temp
TMP=$(mktemp)
printf '%s\n' "$@" > "$TMP"
adb shell rm -f $T/adb_out.txt
adb push "$TMP" $T/adb_cmd.txt.part >/dev/null && adb shell mv $T/adb_cmd.txt.part $T/adb_cmd.txt
rm -f "$TMP"
for i in $(seq 1 ${KCMD_TIMEOUT:-60}); do
  sleep 1
  if ! adb shell test -e $T/adb_cmd.txt && adb shell test -e $T/adb_out.txt; then
    sleep 0.5; adb shell cat $T/adb_out.txt; exit 0
  fi
done
echo "timeout waiting for Kodi" >&2; exit 1
