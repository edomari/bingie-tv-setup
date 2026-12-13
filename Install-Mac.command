#!/usr/bin/env bash
# Bingie + Stream4Me installer - macOS launcher (also works from a terminal on Linux).
cd "$(dirname "$0")" || exit 1
if ! command -v python3 >/dev/null 2>&1; then
  echo "Python 3 is needed. On macOS: open Terminal and type  xcode-select --install"
  echo "On Linux: install the python3 package with your package manager."
  read -r -p "Press ENTER to close." _
  exit 1
fi
# release package: app/...   git repository: installer/app/...
APP=app
[ -f "$APP/bingie_tv_installer.py" ] || APP=installer/app
# the setup wizard needs a working Tk (Apple's own python3 has Tk 8.5, which aborts on
# recent macOS); without one, the same steps run in this terminal
if [ -z "$BINGIE_CONSOLE" ] && python3 -c "import tkinter; tkinter.Tk().destroy()" >/dev/null 2>&1; then
  exec python3 -I "$APP/bingie_tv_gui.py"
fi
exec python3 -I "$APP/bingie_tv_installer.py"
