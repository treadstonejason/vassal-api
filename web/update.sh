#!/bin/bash
# GitHub Codespaces: get the latest version and restart VASSAL and the AI with it.
#   bash web/update.sh        (in the codespace's terminal)
# SAVE YOUR GAME FIRST (File > Save in VASSAL): VASSAL restarts. Saves are kept.
set -e
cd "$(dirname "$0")/.."
git pull --ff-only
pkill -f ava_control.py || true
pkill -f VASSAL.launch.Player || true
echo "Updated. VASSAL restarts in a few seconds - reload the browser tab, then File > Load"
echo "your saved game (or start a new one)."
