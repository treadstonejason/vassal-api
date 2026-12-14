#!/bin/bash
# The container's start command. In a GitHub codespace it runs web/start.sh from the
# checked-out repository (so a "git pull" updates even the start-up itself); elsewhere the
# copy built into the image.
for f in /workspaces/*/web/start.sh; do
  if [ -f "$f" ]; then
    exec bash "$f"
  fi
done
exec bash /app/web/start.sh
