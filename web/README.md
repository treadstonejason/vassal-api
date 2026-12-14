# Play in a web browser

This runs the real VASSAL, with the AI-enabled module and the AI, inside a container, and
shows its screen in a browser tab (noVNC). Everything works as on the desktop - the toolbar
buttons, right-click menus, dialogs, saving - you just play it in Chrome/Edge/Firefox/Safari.

## From GitHub, with a link (Codespaces) - nothing to install

1. Open **https://codespaces.new/treadstonejason/vassal-api?quickstart=1**
   - **bookmark it**: the first time it creates your codespace, after that the same link
   offers to **Resume** it (or on GitHub: the repository > **Code** > **Codespaces**).
   Keep the default machine (2 cores).
2. The first start builds everything (about 5 minutes); later starts of the same codespace
   take under a minute.
3. A browser tab with VASSAL opens by itself (allow pop-ups for github.dev). If it does not: in the codespace's **Ports**
   tab, open port **6080 (VASSAL)** with the globe icon. That address is your link - it
   only works for you, logged into GitHub. Start a new game offline in VASSAL's wizard and
   press Next.
4. Stop the codespace when you are done (github.com/codespaces > ... > Stop): it costs your
   free monthly Codespaces hours only while it runs. Your games stay in it until you delete it.
5. **Updates come by themselves.** Each time the codespace starts it fetches the latest version
   first; while you play it looks every 10 minutes, and when there is a new one the chat says
   so - press **Update** on the toolbar: it saves your game (to
   `/workspaces/.ava-data/saves/before-update-<date>.vsav`), updates, restarts VASSAL, and
   you load that save in VASSAL's wizard. (If the Update button reports a failure, run
   `bash web/update.sh` in the codespace's terminal instead.)

A codespace made before this feature existed needs one rebuild to get it: in its terminal run
`git pull` and `mkdir -p /workspaces/.ava-data && cp -r /data/home /workspaces/.ava-data/`
(keeps your saves), then F1 > "Codespaces: Rebuild Container".

## On your own PC (Windows)

1. Install **Docker Desktop** (docker.com) and start it once.
2. Double-click **`Start web version.bat`** in this folder. The first start builds the image
   (a few minutes, downloads Ubuntu, Java and VASSAL); later starts take seconds.
3. Your browser opens **http://localhost:6080** with VASSAL in it. Start a new game offline in
   VASSAL's wizard (your side, the Leningrad board) and press **Next** - from there it plays
   exactly like the desktop version.
4. **`Stop web version.bat`** stops it. Saved games and VASSAL's settings are kept (in a
   Docker volume) for next time.

Other devices on your home network (a laptop, a tablet) can open **http://<your PC's IP>:6080**.
Set a password first (below).

## On a server, to play from anywhere

Any Linux server with Docker (a small cloud VM is enough: 2 CPUs, 2-4 GB RAM):

```
git clone <this repository> ava && cd ava
VNC_PASSWORD='choose-one' docker compose -f web/docker-compose.yml up -d --build
```

then open **http://<server address>:6080** and enter the password. Always set
`VNC_PASSWORD` on a machine other people can reach; for HTTPS put a reverse proxy (Caddy,
nginx) in front of port 6080.

## Settings

| setting | where | default |
|---|---|---|
| `VNC_PASSWORD` | environment / `docker-compose.yml` | none (local use only) |
| `RES` - the size of VASSAL's screen | environment / `docker-compose.yml` | `1600x900x24` |
| `AVA_LOOKAHEAD=0` - AI without look-ahead | add to `environment:` | look-ahead on |

The browser view scales the screen to the window (noVNC's settings panel on the left edge
of the page can change that). Logs are in the container's `/data` folder
(`docker compose -f web/docker-compose.yml exec ava tail /data/sidecar.log`).

## What is inside

`Dockerfile` - Ubuntu 24.04, Java 21, VASSAL 3.8.4, x11vnc, noVNC, openbox, Python 3.
`start.sh` - starts the virtual screen, the window manager, VASSAL with the module, the AI
sidecar (restarted if it stops) and the web view on port 6080. If a copy of
`VASSAL-3.8.4-linux.tar.bz2` is put in this folder the build uses it instead of downloading it.
