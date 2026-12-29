#!/bin/sh
# Run service.py as PUID:PGID (default 99:100, Unraid's nobody:users). exec, so service.py is PID 1 and gets SIGTERM.
set -e
# _OPTIMIZEARR_ENTRYPOINT_TEST is for tests/test_deploy.py only: it runs the ownership part on a temp tree and stops
# there. The image always uses /config.
C="${_OPTIMIZEARR_ENTRYPOINT_TEST:-/config}"

# The service runs as PUID and owns /config, so it can put a symlink anywhere in it. This part runs as root: it
# never follows a link. A path that is a link is skipped, and chown -h / -hR change a link itself, never its target.
own() {                                  # own PATH [-R]: give PATH to $U unless it is a link
  [ -L "$1" ] && return 0
  [ -e "$1" ] || return 0
  if [ "$2" = "-R" ]; then
    chown -hR "$U" "$1" 2>/dev/null || true
  else
    chown -h "$U" "$1" 2>/dev/null || true
  fi
}
owner_differs() {                        # owner_differs PATH: a real file or folder whose owner isn't $U
  [ ! -L "$1" ] && [ -e "$1" ] && [ "$(stat -c %u:%g "$1")" != "$U" ]
}

tree_differs() {                         # tree_differs DIR: a real folder that is, or holds, anything not $U's
  [ ! -L "$1" ] && [ -d "$1" ] && [ -n "$(find "$1" ! \( -user "${U%:*}" -group "${U#*:}" \) 2>/dev/null | head -n 1)" ]
}

if [ "$(id -u)" = "0" ] || [ -n "${_OPTIMIZEARR_ENTRYPOINT_TEST:-}" ]; then
  # numbers only: a name made su-exec fail after the chowns, and the container restart-looped with no hint why
  for v in "${PUID:-99}" "${PGID:-100}"; do
    case "$v" in
      ''|*[!0-9]*) echo "PUID and PGID must be numbers (the user and group ids, e.g. 99 and 100); got '$v'" >&2
                   exit 64 ;;
    esac
  done
  U="${PUID:-99}:${PGID:-100}"
  [ -L "$C" ] || mkdir -p "$C"
  # After a PUID/PGID change (or a /config copied or restored from another host) what the service wrote before
  # belongs to the old user, and its first write fails; so does a file a command run as root left inside. Each of
  # the service's own paths is checked on its own and, when its owner or that of anything in it differs, changes owner
  # all the way down: state/, pending/ and secrets.json. Never anything else in /config, never the media mount.
  tree_differs "$C/state" && own "$C/state" -R
  tree_differs "$C/pending" && own "$C/pending" -R
  owner_differs "$C/secrets.json" && own "$C/secrets.json"
  own "$C"
  own "$C/state"
  # the files the page's apply command copies over (cp runs as PUID): one copied in as root made the cp fail after
  # apply had already written to Radarr/Sonarr. These three files only, never their folder's other contents.
  for f in "$C/instances.json" "$C/overlay.json" "$C/tiers.json"; do
    [ -f "$f" ] && own "$f"
  done
  # a chown the host refuses (a network share, a user namespace) is no error by itself: the folder may be writable all
  # the same. Said once, so a later "can't be written" has its cause above it
  if owner_differs "$C"; then
    echo "Note: $C belongs to $(stat -c %u:%g "$C") and could not be given to $U (PUID:PGID)." \
         "If it can't be written, set PUID and PGID to its owner." >&2
  fi
  [ -n "${_OPTIMIZEARR_ENTRYPOINT_TEST:-}" ] && exit 0
  exec su-exec "$U" python3 /app/service.py "$@"
fi
exec python3 /app/service.py "$@"
