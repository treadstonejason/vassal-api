#!/bin/bash
# Starts everything inside the container: screen, window manager, VASSAL, the AI, the web view.
set -u
export DISPLAY=:1
RES="${RES:-1600x900x24}"

# In GitHub Codespaces the repository is checked out under /workspaces and survives
# rebuilds: run the code from there (so "git pull" updates it - see web/update.sh) and keep
# VASSAL's settings and saved games there too. Elsewhere: the copy built into the image,
# and the /data volume.
APP=/app
DATA="${AVA_DATA:-/data}"
for d in /workspaces/*/; do
  if [ -f "${d}web/start.sh" ] && [ -f "${d}python/ava_control.py" ]; then
    APP="${d%/}"
    DATA="${AVA_DATA:-/workspaces/.ava-data}"
    break
  fi
done
export APP DATA
mkdir -p "$DATA/home" "$DATA/saves"
rm -f /tmp/.X1-lock
echo "code: $APP   saves and settings: $DATA/home"

Xvfb :1 -screen 0 "$RES" -nolisten tcp >"$DATA/xvfb.log" 2>&1 &
for i in $(seq 1 50); do [ -e /tmp/.X11-unix/X1 ] && break; sleep 0.2; done
openbox >"$DATA/openbox.log" 2>&1 &

# VASSAL with the AI-enabled module (restarted if it is closed)
(
  cd /opt/vassal
  while true; do
    java -Xms512M -Xmx2G -Duser.home="$DATA/home" -Djava.awt.headless=false \
      -cp lib/Vengine.jar VASSAL.launch.Player --load -- "$APP/module/AVA-v1_31_3_-AI.vmod" \
      >>"$DATA/vassal.log" 2>&1
    sleep 2
  done
) &

# the AI sidecar: waits for the module's bridge, runs, and comes back if it stops
(
  while true; do
    until curl -s -m 2 http://127.0.0.1:8765/api/info >/dev/null; do sleep 2; done
    (cd "$APP/python" && python3 ava_control.py) >>"$DATA/sidecar.log" 2>&1
    sleep 3
  done
) &

# a git checkout (the codespace): every 10 minutes look for a newer version; the AI then
# says so in the chat and its Update button installs it
if [ -d "$APP/.git" ]; then
  (
    sleep 120
    while true; do
      if timeout 60 git -C "$APP" fetch -q 2>/dev/null \
         && [ -n "$(git -C "$APP" rev-list HEAD..@{u} 2>/dev/null | head -1)" ]; then
        touch "$DATA/update-available"
      fi
      sleep 600
    done
  ) &
fi

# the screen, over VNC (local only), and noVNC serving it to the browser on port 6080
# a password: the VNC_PASSWORD setting, or a file vnc_password next to the saved games
if [ -z "${VNC_PASSWORD:-}" ] && [ -s "$DATA/vnc_password" ]; then
  VNC_PASSWORD="$(head -n 1 "$DATA/vnc_password")"
fi
if [ -n "${VNC_PASSWORD:-}" ]; then
  x11vnc -storepasswd "$VNC_PASSWORD" /tmp/vncpass >/dev/null 2>&1
  AUTH=(-rfbauth /tmp/vncpass)
else
  AUTH=(-nopw)
fi
x11vnc -display :1 -forever -shared -localhost -rfbport 5900 "${AUTH[@]}" -quiet >"$DATA/x11vnc.log" 2>&1 &
echo "Open http://localhost:6080 in your browser (or http://<this machine>:6080)."
exec websockify --web /usr/share/novnc 6080 localhost:5900
