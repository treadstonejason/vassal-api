#!/bin/bash
# The container's start command. In a GitHub codespace it runs web/start.sh from the
# checked-out repository (so a "git pull" updates even the start-up itself); elsewhere the
# copy built into the image.
for f in /workspaces/*/web/start.sh; do
  if [ -f "$f" ]; then
    repo="$(dirname "$(dirname "$f")")"
    # get the latest version before starting (quietly carry on with this one if that fails,
    # e.g. no network or git credentials yet)
    if [ -d "$repo/.git" ]; then
      timeout 90 git -C "$repo" pull --ff-only >/tmp/update-on-start.log 2>&1 || true
    fi
    exec bash "$f"
  fi
done
exec bash /app/web/start.sh
