#!/bin/bash
# Starts everything inside the container: screen, window manager, VASSAL, the AI, the web view.
set -u
export DISPLAY=:1
RES="${RES:-1600x900x24}"
mkdir -p /data/home /data/saves
rm -f /tmp/.X1-lock

Xvfb :1 -screen 0 "$RES" -nolisten tcp >/data/xvfb.log 2>&1 &
for i in $(seq 1 50); do [ -e /tmp/.X11-unix/X1 ] && break; sleep 0.2; done
openbox >/data/openbox.log 2>&1 &

# VASSAL with the AI-enabled module (restarted if it is closed)
(
  cd /opt/vassal
  while true; do
    java -Xms512M -Xmx2G -Duser.home=/data/home -Djava.awt.headless=false \
      -cp lib/Vengine.jar VASSAL.launch.Player --load -- /app/module/AVA-v1_31_3_-AI.vmod \
      >>/data/vassal.log 2>&1
    sleep 2
  done
) &

# the AI sidecar: waits for the module's bridge, runs, and comes back if it stops
(
  cd /app/python
  while true; do
    until curl -s -m 2 http://127.0.0.1:8765/api/info >/dev/null; do sleep 2; done
    python3 ava_control.py >>/data/sidecar.log 2>&1
    sleep 3
  done
) &

# the screen, over VNC (local only), and noVNC serving it to the browser on port 6080
if [ -n "${VNC_PASSWORD:-}" ]; then
  x11vnc -storepasswd "$VNC_PASSWORD" /tmp/vncpass >/dev/null 2>&1
  AUTH=(-rfbauth /tmp/vncpass)
else
  AUTH=(-nopw)
fi
x11vnc -display :1 -forever -shared -localhost -rfbport 5900 "${AUTH[@]}" -quiet >/data/x11vnc.log 2>&1 &
echo "Open http://localhost:6080 in your browser (or http://<this machine>:6080)."
exec websockify --web /usr/share/novnc 6080 localhost:5900
