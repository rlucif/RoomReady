#!/usr/bin/env bash
# RoomReady: one-command local run on macOS, Linux and Git Bash on Windows.
# The first run creates a private Python environment in .venv - nothing is installed globally.
# It needs internet and takes 1-2 min. All paths are relative to this folder, so the folder can
# have any name; if it is renamed or moved, the old .venv is detected and rebuilt.
set -euo pipefail
cd "$(dirname "$0")"

case "$(uname -s)" in
  MINGW*|MSYS*|CYGWIN*) VPY=".venv/Scripts/python.exe"; OPENER="cmd.exe //c start" ;;
  Darwin)               VPY=".venv/bin/python";         OPENER="open" ;;
  *)                    VPY=".venv/bin/python";         OPENER="xdg-open" ;;
esac

make_venv() {
  echo "Creating a private Python environment in .venv (nothing is installed globally) ..."
  if command -v py >/dev/null 2>&1; then py -3 -m venv .venv
  elif command -v python3 >/dev/null 2>&1; then python3 -m venv .venv
  else python -m venv .venv
  fi
  [ -x "$VPY" ] || { echo "Python 3.10 or newer is needed: https://www.python.org/downloads/"; exit 1; }
}

install_packages() {
  "$VPY" -m pip install --upgrade pip
  "$VPY" -m pip install -r requirements.txt
}

if [ ! -x "$VPY" ]; then
  make_venv
  install_packages
else
  rc=0
  "$VPY" scripts/venv_check.py || rc=$?
  if [ "$rc" -eq 3 ]; then
    install_packages
  elif [ "$rc" -ne 0 ]; then
    echo "The .venv was made for another folder path (the project was renamed or moved). Rebuilding it ..."
    rm -rf .venv || { echo "Could not delete .venv: a program is still using it (usually VS Code's Python extension or a RoomReady window). Close it, then run this again."; exit 1; }
    make_venv
    install_packages
  fi
fi

echo "Starting RoomReady at http://localhost:8501 (Ctrl+C to stop)"
( sleep 5; $OPENER http://localhost:8501 ) >/dev/null 2>&1 &
exec "$VPY" -m streamlit run app.py
