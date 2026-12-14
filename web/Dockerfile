# VASSAL + the A Victory Awaits AI, played in a web browser.
#
#   docker compose -f web/docker-compose.yml up --build      (from the repository folder)
#   then open http://localhost:6080  (or http://<server>:6080 from any device)
#
# Inside: a virtual screen (Xvfb) with a small window manager, VASSAL 3.8.4 running the
# AI-enabled module, the AI sidecar, and noVNC, which shows that screen in the browser.
FROM ubuntu:24.04

ARG VASSAL_VERSION=3.8.4
ENV DEBIAN_FRONTEND=noninteractive

RUN apt-get update && apt-get install -y --no-install-recommends \
        openjdk-21-jre xvfb x11vnc novnc websockify openbox \
        python3 fonts-dejavu-core curl bzip2 ca-certificates git procps \
    && rm -rf /var/lib/apt/lists/*

# VASSAL itself: downloaded from its GitHub releases, unless a copy of the Linux download
# (VASSAL-<version>-linux.tar.bz2) has been put in the web/ folder
COPY web/ /tmp/web/
RUN if [ -f /tmp/web/VASSAL-${VASSAL_VERSION}-linux.tar.bz2 ]; then \
        cp /tmp/web/VASSAL-${VASSAL_VERSION}-linux.tar.bz2 /tmp/vassal.tar.bz2; \
    else \
        curl -fsSL -o /tmp/vassal.tar.bz2 \
        "https://github.com/vassalengine/vassal/releases/download/${VASSAL_VERSION}/VASSAL-${VASSAL_VERSION}-linux.tar.bz2"; \
    fi \
    && mkdir -p /opt && tar -xjf /tmp/vassal.tar.bz2 -C /opt \
    && mv /opt/VASSAL-${VASSAL_VERSION} /opt/vassal && rm -rf /tmp/vassal.tar.bz2 /tmp/web

COPY python/ /app/python/
COPY data/ /app/data/
COPY module/AVA-v1_31_3_-AI.vmod /app/module/
COPY web/start.sh web/launch.sh /app/web/
COPY web/index.html /usr/share/novnc/index.html
COPY web/openbox-rc.xml /etc/xdg/openbox/rc.xml
RUN chmod +x /app/web/start.sh /app/web/launch.sh && rm -f /app/python/*.log /app/python/training_checkpoint.json

# the screen size the browser shows; VNC_PASSWORD: set one whenever the port is reachable
# from outside your own computer
ENV RES=1600x900x24
# VASSAL's preferences and your saved games live here
VOLUME /data
EXPOSE 6080
CMD ["/app/web/launch.sh"]
