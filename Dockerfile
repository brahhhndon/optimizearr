# Optimizearr: arrtool.py on a schedule + its status page (service.py; it writes only when you confirm). Standard library only: no pip.
# Python's patch release and Alpine's version are pinned, so a build never jumps to a new Python or Alpine; bump them
# in a PR of their own. Alpine's fixes come in at every build (apk upgrade, below), so two builds of one commit can differ
# in package versions, never in the Python or Alpine line
FROM python:3.14.11-alpine3.25

# tzdata: job times follow TZ. su-exec: drop from root to PUID/PGID at start. ffmpeg: its ffprobe for integrity-scan
# (the one allowed exception to "standard library only": an external binary run as a subprocess with a
# timeout; without it the job says "ffprobe not installed" and does nothing).
# apk upgrade first: the base image is re-pushed only now and then, and apk add leaves what it brings (musl, busybox,
# sqlite-libs) as old as it is. It stays within this Alpine version's own list
RUN apk upgrade --no-cache && apk add --no-cache tzdata su-exec ffmpeg

WORKDIR /app
COPY arrtool.py arrtool_main.py service.py cfcache.py statedb.py docker-entrypoint.sh ./
COPY arrtool_parts/ ./arrtool_parts/
COPY service_parts/ ./service_parts/
COPY LICENSE NOTICE ./
COPY LICENSES/ ./LICENSES/
COPY data/ ./data/
COPY config/instances.example.json config/overlay.example.json ./config/
COPY config/examples/media-servers.json ./config/examples/
COPY unraid/icon.svg unraid/icon.png unraid/logo.svg ./unraid/
COPY fonts/ ./fonts/
COPY ui/ ./ui/
LABEL net.unraid.docker.icon="https://raw.githubusercontent.com/brahhhndon/optimizearr/main/unraid/icon.png"
# compiled here, once: PYTHONDONTWRITEBYTECODE (below) and a read-only /app mean nothing is compiled at run time. The
# service starts each job through arrtool_main.py, which imports arrtool, so its .pyc is used (a script run directly
# is compiled again on every start). arrtool.py and service.py load their parts (arrtool_parts/, service_parts/) from
# their .pyc files too. The import at the end compiles the few standard modules service.py needs, and stops the build when
# a part doesn't load or arrtool.py's PARTS_SHA256 doesn't name these parts (there is no .git here, so the container
# would refuse to start): python3 tools/release.py --parts sets it
RUN chmod 0755 /app/docker-entrypoint.sh && python3 -m py_compile /app/arrtool.py /app/arrtool_parts/*.py /app/arrtool_main.py /app/service.py /app/cfcache.py /app/statedb.py /app/service_parts/*.py \
  && cd /tmp && PYTHONPATH=/app python3 -c "import service"

# Unraid's nobody:users by default; TZ UTC until you set yours (job times are local to it)
ENV PUID=99 PGID=100 TZ=UTC HOME=/config PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1
VOLUME /config
# 8191: the optional Cloudflare cookie cache ("cloudflare": {"proxy": true}); nothing listens there otherwise
EXPOSE 8484 8191

# Alpine's own wget, not Python: it is asked every minute. -Y off: a proxy set for the container must not be asked about
# its own page. The address is the port file's (service.py PORT_FILE). CI tries it (tools/check_health_command.py)
HEALTHCHECK --interval=60s --timeout=15s --start-period=30s --retries=3 \
  CMD a=$(cat /tmp/optimizearr.port 2>/dev/null); wget -q -Y off -T 10 -O /dev/null "http://${a:-127.0.0.1:8484}/healthz?live=1" || exit 1

# docker stop: the service writes sweep.stop and waits up to 60 s for the batch to end. Give it that long
# (docker run --stop-timeout 70 / compose stop_grace_period: 70s); the default 10 s would cut it short.
STOPSIGNAL SIGTERM
ENTRYPOINT ["/app/docker-entrypoint.sh"]
CMD ["--config", "/config/instances.json"]
