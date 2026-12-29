#!/usr/bin/env python3
"""cfcache: Optimizearr's Cloudflare cookie cache, a caching, rate-limiting front end for a FlareSolverr-compatible
solver (Byparr or FlareSolverr). Optional: service.py runs it on its own port only when "cloudflare": {"proxy": true}.
Point Prowlarr's FlareSolverr indexer proxy at it instead of at the solver. (Formerly the separate byparr-cache app.)

Prowlarr's FlareSolverr proxy re-solves Cloudflare on every request: it caches only the user agent, never the
cookies, and the solver launches a new browser for every solve with no concurrency limit. This sits between them,
speaks the same /v1 API, and:

  * reuses solved cookies per host until they expire, after checking with one plain HTTP request that Cloudflare
    still accepts them
  * collapses concurrent solves for the same host into one browser launch
  * caps how many solves run at once
  * backs off a host after repeated failures to protect the IP's reputation
  * drops third-party cookies from the solver's response
  * stops caching a site entirely if Cloudflare rejects freshly solved cookies, so it can never do worse than the
    solver alone
  * answers its own health check without launching a browser
  * reports how old each site's cookies were when Cloudflare stopped accepting them (in /stats)

Standard library only. Standalone: python3 cfcache.py (settings from the environment), or
python3 cfcache.py selftest [URL] to check it end to end against a real site.
"""

from __future__ import annotations

import http.client
import ipaddress
import json
import logging
import math
import os
import re
import socket
import sys
import threading
from collections import deque
import time
import traceback
import urllib.error
import urllib.parse
import urllib.request
import zlib
from dataclasses import asdict, dataclass, field
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlsplit

VERSION = "1.2.12"          # the same as arrtool.VERSION: one version for the whole image
EXPIRY_HISTORY = 5  # cookie ages-at-expiry kept per site for /stats
MAX_REQUEST_BYTES = 1 << 20    # a /v1 request body (Prowlarr's are a few hundred bytes)
MAX_RESPONSE_BYTES = 16 << 20  # a solver answer, a fetched page, and a page after gzip/deflate
MAX_TIMEOUT_SECONDS = 600      # maxTimeout is clamped to this
CLIENT_TIMEOUT = 60            # seconds a client connection may sit idle (no slow-drip clients holding threads)
HEADER_DEADLINE = 20           # seconds in all for the request line and headers (the same as the page's server)
BODY_DEADLINE = 20             # seconds in all for the body
# Connections at once, far under the 1,024 open files a container may have: idle ones took the page on 8484 down too.
# Room for Prowlarr's searches: one address, many indexers at once, each waiting minutes for its solve
MAX_CONNECTIONS = 256
PER_ADDRESS = 128
_BUSY_REPLY = (b"HTTP/1.0 503 Service Unavailable\r\nRetry-After: 5\r\nContent-Type: application/json\r\n"
               b"Content-Length: 68\r\nConnection: close\r\n\r\n"
               b'{"status": "error", "message": "cf-cache: too many connections now"}')
MAX_TRACKED_HOSTS = 256        # past this, per-site state with nothing left to say is pruned


# --------------------------------------------------------------------------
# Configuration
# --------------------------------------------------------------------------


def _env_int(name: str, default: int) -> int:
    try:
        return int(os.environ.get(name, default))
    except ValueError:
        return default


def _env_bool(name: str, default: bool) -> bool:
    value = os.environ.get(name)
    if value is None:
        return default
    return value.strip().lower() in ("1", "true", "yes", "on")


@dataclass
class Config:
    solver_url: str = field(
        default_factory=lambda: (os.environ.get("SOLVER_URL") or os.environ.get("BYPARR_URL")
                                 or "http://byparr:8191").rstrip("/")
    )
    port: int = field(default_factory=lambda: _env_int("PORT", 8191))
    data_dir: str = field(default_factory=lambda: os.environ.get("DATA_DIR", "/data"))
    cache_ttl_minutes: int = field(
        default_factory=lambda: _env_int("CACHE_TTL_MINUTES", 120)
    )
    validate_cached: bool = field(
        default_factory=lambda: _env_bool("VALIDATE_CACHED", True)
    )
    validate_timeout_seconds: int = field(
        default_factory=lambda: _env_int("VALIDATE_TIMEOUT_SECONDS", 20)
    )
    max_concurrent_solves: int = field(
        default_factory=lambda: max(1, _env_int("MAX_CONCURRENT_SOLVES", 1))
    )
    failure_threshold: int = field(
        default_factory=lambda: max(1, _env_int("FAILURE_THRESHOLD", 2))
    )
    backoff_minutes: int = field(default_factory=lambda: _env_int("BACKOFF_MINUTES", 10))
    backoff_max_minutes: int = field(
        default_factory=lambda: _env_int("BACKOFF_MAX_MINUTES", 120)
    )
    default_timeout_seconds: int = field(
        default_factory=lambda: _env_int("DEFAULT_TIMEOUT_SECONDS", 60)
    )
    # If Cloudflare rejects cookies younger than this, blame the replay, not age.
    fresh_reject_seconds: int = field(
        default_factory=lambda: _env_int("FRESH_REJECT_SECONDS", 300)
    )
    fresh_reject_threshold: int = field(
        default_factory=lambda: max(1, _env_int("FRESH_REJECT_THRESHOLD", 2))
    )
    bypass_hours: int = field(default_factory=lambda: _env_int("BYPASS_HOURS", 6))
    # Off by default: target URLs on loopback, private, link-local or other non-public addresses are refused (the
    # solver itself may be on a private address; this only limits the sites a request may point at, and a request's
    # own proxy host: a LAN proxy such as a Gluetun container needs this on).
    allow_private_targets: bool = field(
        default_factory=lambda: _env_bool("ALLOW_PRIVATE_TARGETS", False)
    )
    # Host names (besides IP addresses, single-label container names and local suffixes, see host_allowed) a request
    # may use to reach the cache: a web page that points its own domain at this address (DNS rebinding) is refused.
    allowed_hosts: list = field(
        default_factory=lambda: [h.strip().lower().rstrip(".") for h in os.environ.get("ALLOWED_HOSTS", "").split(",")
                                 if h.strip()]
    )

    @classmethod
    def from_dict(cls, d: dict, data_dir: str) -> "Config":
        """Optimizearr's "cloudflare" block -> Config (unknown keys are the caller's to reject)"""
        cfg = cls()
        cfg.data_dir = data_dir
        for k in CONFIG_KEYS:
            if d.get(k) is not None:
                cur = getattr(cfg, k)
                v = d[k]
                if isinstance(cur, list):
                    setattr(cfg, k, [str(h).strip().lower().rstrip(".") for h in v if str(h).strip()])
                    continue
                if isinstance(cur, bool):
                    v = (v.strip().lower() in ("1", "true", "yes", "on")) if isinstance(v, str) else bool(v)
                setattr(cfg, k, str(v).rstrip("/") if isinstance(cur, str) else v if isinstance(cur, bool)
                        else int(v))
        cfg.max_concurrent_solves = max(1, cfg.max_concurrent_solves)
        cfg.failure_threshold = max(1, cfg.failure_threshold)
        cfg.fresh_reject_threshold = max(1, cfg.fresh_reject_threshold)
        return cfg


# the "cloudflare" block keys that set the cache itself (the rest belong to Optimizearr)
CONFIG_KEYS = ("solver_url", "port", "cache_ttl_minutes", "validate_cached", "validate_timeout_seconds",
               "max_concurrent_solves", "failure_threshold", "backoff_minutes", "backoff_max_minutes",
               "default_timeout_seconds", "fresh_reject_seconds", "fresh_reject_threshold", "bypass_hours",
               "allow_private_targets", "allowed_hosts")


log = logging.getLogger("cfcache")


# --------------------------------------------------------------------------
# Cloudflare detection (mirrors Prowlarr's CloudFlareDetectionService, so a
# cached cookie set is only reused when Prowlarr itself would accept the page)
# --------------------------------------------------------------------------

CF_SERVER_NAMES = {"cloudflare", "cloudflare-nginx", "ddos-guard"}
CF_TITLES = (
    "<title>Just a moment...</title>",
    "<title>Access denied</title>",
    "<title>Attention Required! | Cloudflare</title>",
)


def is_cloudflare_protected(status: int, headers: dict[str, str], body: str) -> bool:
    lower = {k.lower(): v for k, v in headers.items()}
    if lower.get("server", "").lower() not in CF_SERVER_NAMES:
        return False
    if status in (403, 503):
        if any(title in body for title in CF_TITLES):
            return True
        if body.strip() == "error code: 1020":
            return True
        if "<title>ddos-guard</title>" in body.lower():
            return True
    if (
        lower.get("vary") == "Accept-Encoding,User-Agent"
        and not lower.get("content-encoding")
        and "ddos" in body.lower()
    ):
        return True
    return False


# --------------------------------------------------------------------------
# Helpers
# --------------------------------------------------------------------------


def now() -> float:
    return time.time()


def host_of(url: str) -> str:
    return (urlsplit(url).hostname or "").lower()


def timeout_seconds(body: dict, default: int) -> int:
    """Byparr/FlareSolverr semantics: >= 1000 means milliseconds. Clamped to 1..MAX_TIMEOUT_SECONDS."""
    value = body.get("maxTimeout")
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value) or value <= 0:
        return default
    secs = value / 1000 if value >= 1000 else value
    return max(1, min(MAX_TIMEOUT_SECONDS, int(secs)))


class BlockedTarget(Exception):
    """a target URL this cache refuses to fetch or hand to the solver"""


def _public_ip(addr: str) -> bool:
    ip = ipaddress.ip_address(addr.split("%", 1)[0])
    if ip.version == 6 and ip.ipv4_mapped:
        ip = ip.ipv4_mapped
    return ip.is_global and not ip.is_multicast


def check_target(url: str, allow_private: bool) -> None:
    """Raise BlockedTarget unless url is http(s) with a host that resolves only to public addresses (any address
    when allow_private). An unresolvable host is refused too: the solver may resolve it to a private one."""
    parts = urlsplit(url)
    if parts.scheme.lower() not in ("http", "https"):
        raise BlockedTarget(f"only http and https URLs are allowed, not {parts.scheme or 'none'}")
    host = parts.hostname or ""
    if not host:
        raise BlockedTarget("the URL has no host")
    if allow_private:
        return
    try:
        port = parts.port
    except ValueError:
        raise BlockedTarget("the URL has an invalid port") from None
    try:
        infos = socket.getaddrinfo(host, port or (443 if parts.scheme.lower() == "https" else 80),
                                   type=socket.SOCK_STREAM)
    except (OSError, UnicodeError) as exc:
        raise BlockedTarget(f"cannot resolve {host}: {exc}") from None
    for info in infos:
        addr = str(info[4][0])
        if not _public_ip(addr):
            raise BlockedTarget(f"{host} is a private or local address ({addr}); set allow_private_targets to "
                                f"allow it")


# names a DNS-rebinding page can't get a browser to send: they never resolve through public DNS
LOCAL_HOST_SUFFIXES = (".local", ".lan", ".internal", ".home.arpa", ".localdomain", ".svc", ".cluster.local")


def host_allowed(host_header: str | None, names=()) -> bool:
    """DNS rebinding guard: a web page can point its own domain at this address and then read /v1 answers (pages on
    the LAN fetched by the solver) or /stats. So the Host must be an IP literal, a name without a dot (a container
    name such as optimizearr), localhost, a local suffix (.local, .lan, .internal, .home.arpa, .svc...) or a name in
    allowed_hosts. A missing Host (HTTP/1.0) is allowed: a browser always sends one."""
    if host_header is None:
        return True
    hh = host_header.strip()
    if not re.fullmatch(r"[A-Za-z0-9._\-]+(:\d{1,5})?|\[[0-9A-Fa-f:.]+\](:\d{1,5})?", hh):
        return False
    try:
        h = urlsplit("//" + hh).hostname
    except ValueError:
        return False
    if not h:
        return False
    h = h.lower().rstrip(".")
    try:
        ipaddress.ip_address(h)
        return True
    except ValueError:
        pass
    return "." not in h or h.endswith(LOCAL_HOST_SUFFIXES) or h in names


FETCH_CMDS = frozenset({"request.get", "request.post"})
SESSION_CMDS = frozenset({"sessions.create", "sessions.list", "sessions.destroy"})


PROXY_DEFAULT_PORTS = {"http": 80, "https": 443, "socks4": 1080, "socks5": 1080, "socks5h": 1080}


def check_proxy(proxy, allow_private: bool = False) -> None:
    """a request's own proxy ({"url": "http://host:port"}): http, https or socks only, and on a host that
    resolves only to public addresses unless allow_private: the solver would send the request, or a CONNECT, to that
    host:port, so a LAN address there would reach a LAN service the target check refuses. A proxy on your LAN (a VPN
    container such as Gluetun) needs allow_private_targets on. An unresolvable host is refused too."""
    if proxy in (None, {}, ""):
        return
    if not isinstance(proxy, dict):
        raise BlockedTarget("proxy must be an object with a url")
    u = proxy.get("url")
    if u is None:
        return
    parts = urlsplit(str(u))
    scheme = parts.scheme.lower()
    if scheme not in PROXY_DEFAULT_PORTS or not parts.hostname:
        raise BlockedTarget("proxy.url must be http(s):// or socks5://host:port")
    if allow_private:
        return
    host = parts.hostname
    try:
        port = parts.port
    except ValueError:
        raise BlockedTarget("proxy.url has an invalid port") from None
    try:
        infos = socket.getaddrinfo(host, port or PROXY_DEFAULT_PORTS[scheme], type=socket.SOCK_STREAM)
    except (OSError, UnicodeError) as exc:
        raise BlockedTarget(f"cannot resolve the proxy host {host}: {exc}") from None
    for info in infos:
        addr = str(info[4][0])
        if not _public_ip(addr):
            raise BlockedTarget(f"the proxy host {host} is a private or local address ({addr}); a proxy on your "
                                "LAN (a VPN container such as Gluetun) needs allow_private_targets on")


class ResponseTooLarge(ValueError):
    pass


def read_capped(fp, limit: int | None = None) -> bytes:
    limit = MAX_RESPONSE_BYTES if limit is None else limit
    raw = fp.read(limit + 1)
    if len(raw) > limit:
        raise ResponseTooLarge(f"response larger than {limit} bytes")
    return raw


def domains_related(a: str, b: str) -> bool:
    """True if a and b are the same host or one is a subdomain of the other."""
    a, b = a.lower().lstrip("."), b.lower().lstrip(".")
    return bool(a and b) and (a == b or a.endswith("." + b) or b.endswith("." + a))


def filter_cookies(cookies: list[dict], hosts: list[str]) -> list[dict]:
    """Keep cookies for the requested site only (works around Byparr issue 408).

    A cookie is kept if its domain is related to the requested host or to the
    host Byparr ended up on after redirects. If nothing matches, return the
    original list: Prowlarr rejects an empty cookie list outright, so
    filtering must never make things worse.
    """
    hosts = [h for h in hosts if h]
    cookies = [c for c in cookies if isinstance(c, dict)]
    kept = [
        c for c in cookies
        if not c.get("domain") or any(domains_related(str(c["domain"]), h) for h in hosts)
    ]
    return kept or cookies


def cookie_expiry(cookies: list[dict], ttl_seconds: int) -> float:
    expiry = now() + ttl_seconds
    for c in cookies:
        if isinstance(c, dict) and c.get("name") == "cf_clearance":
            # Byparr (Playwright) says "expires", FlareSolverr (Selenium) "expiry"; both are unix seconds
            exp = c.get("expires") if c.get("expires") is not None else c.get("expiry")
            if isinstance(exp, (int, float)) and exp > 0:
                expiry = min(expiry, float(exp))
    return expiry


def _decompress(raw: bytes, gz: bool, limit: int) -> bytes:
    """gzip (every member) or zlib-wrapped deflate, raising ResponseTooLarge past limit bytes of output"""
    out = bytearray()
    data = raw
    while data:
        d = zlib.decompressobj(16 + zlib.MAX_WBITS if gz else zlib.MAX_WBITS)
        out += d.decompress(data, limit - len(out) + 1)
        if len(out) > limit:
            raise ResponseTooLarge(f"decompressed page larger than {limit} bytes")
        if not d.eof:
            raise zlib.error("truncated stream")
        data = d.unused_data if gz else b""
    return bytes(out)


def decode_body(raw: bytes, encoding: str | None, limit: int | None = None) -> str:
    limit = MAX_RESPONSE_BYTES if limit is None else limit
    encoding = (encoding or "").lower()
    if encoding in ("gzip", "deflate"):
        try:
            raw = _decompress(raw, encoding == "gzip", limit)
        except zlib.error:
            pass
    return raw.decode("utf-8", errors="replace")


# --------------------------------------------------------------------------
# State
# --------------------------------------------------------------------------


@dataclass
class CacheEntry:
    cookies: list[dict]
    user_agent: str
    created: float
    expires: float
    hits: int = 0
    last_used: float = 0.0

    def fresh(self) -> bool:
        return now() < self.expires


@dataclass
class HostHealth:
    consecutive_failures: int = 0
    cooldown_until: float = 0.0
    next_backoff_minutes: int = 0
    fresh_rejects: int = 0
    bypass_until: float = 0.0


class State:
    def __init__(self, cfg: Config):
        self.cfg = cfg
        self.lock = threading.Lock()
        # Serializes whole saves (snapshot + write + rename) so concurrent
        # requests can't interleave writes to the temp file or put an older
        # snapshot over a newer one.
        self.save_lock = threading.Lock()
        self.cache: dict[str, CacheEntry] = {}
        self.health: dict[str, HostHealth] = {}
        # Informational only (never changes behavior, not persisted): the age
        # of each site's cached cookies when Cloudflare stopped accepting them.
        self.expiry_ages: dict[str, deque] = {}
        self.host_locks: dict[str, threading.Lock] = {}
        # requests holding or waiting on each site's lock: a lock in use is never pruned (a pruned lock someone
        # still waits on would let a second solve of the same site start beside the first)
        self.host_users: dict[str, int] = {}
        self.solve_slots = threading.BoundedSemaphore(cfg.max_concurrent_solves)
        self.started = now()
        self.counters = {
            "requests": 0,
            "cache_hits": 0,
            "cache_stale": 0,
            "solves": 0,
            "solve_failures": 0,
            "coalesced": 0,
            "cooldown_rejections": 0,
            "solver_unreachable": 0,
            "fresh_rejects": 0,
            "wait_timeouts": 0,
        }
        self.cache_file = os.path.join(cfg.data_dir, "cfcache.json")
        self._load()

    # counters ---------------------------------------------------------
    def bump(self, key: str) -> None:
        with self.lock:
            self.counters[key] += 1

    # cache -------------------------------------------------------------
    def get_entry(self, host: str) -> CacheEntry | None:
        with self.lock:
            entry = self.cache.get(host)
            if entry and not entry.fresh():
                del self.cache[host]
                entry = None
            return entry

    def put_entry(self, host: str, entry: CacheEntry) -> None:
        with self.lock:
            self.cache[host] = entry
            self._bound_locked()
        self._save()

    def drop_entry(self, host: str, expected: CacheEntry | None = None) -> bool:
        """Forget host's cookies; with expected, only if they are still that entry. True if something was dropped."""
        with self.lock:
            cur = self.cache.get(host)
            if cur is None or (expected is not None and cur is not expected):
                return False
            del self.cache[host]
        self._save()
        return True

    def clear(self, host: str | None = None) -> int:
        with self.lock:
            if host:
                removed = 1 if self.cache.pop(host, None) else 0
                self.health.pop(host, None)
                self.expiry_ages.pop(host, None)
            else:
                removed = len(self.cache)
                self.cache.clear()
                self.health.clear()
                self.expiry_ages.clear()
        self._save()
        return removed

    def mark_used(self, host: str, entry: CacheEntry) -> None:
        with self.lock:
            entry.hits += 1
            entry.last_used = now()

    def record_expiry_age(self, host: str, age: float) -> None:
        with self.lock:
            self.expiry_ages.setdefault(host, deque(maxlen=EXPIRY_HISTORY)).append(age)

    def host_lock(self, host: str) -> threading.Lock:
        """the site's solve lock, counted as in use until host_done(host)"""
        with self.lock:
            if host not in self.host_locks and len(self.host_locks) >= MAX_TRACKED_HOSTS:
                self._prune_locked()
            self.host_users[host] = self.host_users.get(host, 0) + 1
            return self.host_locks.setdefault(host, threading.Lock())

    def host_done(self, host: str) -> None:
        with self.lock:
            n = self.host_users.get(host, 0) - 1
            if n > 0:
                self.host_users[host] = n
            else:
                self.host_users.pop(host, None)

    def _bound_locked(self) -> None:
        if len(self.cache) + len(self.health) > MAX_TRACKED_HOSTS:
            self._prune_locked()

    def _prune_locked(self) -> None:
        """Forget sites with nothing left to say: expired cookies, settled health, idle locks; then, while more
        sites than MAX_TRACKED_HOSTS are still tracked, the least recently used cookies and the health that ends
        soonest of sites not in use. Caller holds lock."""
        t = now()
        for h in [h for h, e in self.cache.items() if not e.fresh()]:
            del self.cache[h]
        for h in [h for h, hh in self.health.items() if hh.cooldown_until <= t and hh.bypass_until <= t
                  and not hh.consecutive_failures and not hh.fresh_rejects]:
            del self.health[h]
        over = len(set(self.cache) | set(self.health)) - MAX_TRACKED_HOSTS
        if over > 0:
            for h in sorted((h for h in self.cache if h not in self.host_users),
                            key=lambda h: self.cache[h].last_used or self.cache[h].created)[:over]:
                del self.cache[h]
            over = len(set(self.cache) | set(self.health)) - MAX_TRACKED_HOSTS
        if over > 0:
            for h in sorted((h for h in self.health if h not in self.host_users),
                            key=lambda h: max(self.health[h].cooldown_until, self.health[h].bypass_until))[:over]:
                del self.health[h]
        keep = set(self.cache) | set(self.health) | set(self.host_users)
        for h in [h for h, lk in self.host_locks.items() if h not in keep and not lk.locked()]:
            del self.host_locks[h]
        for h in [h for h in self.expiry_ages if h not in keep]:
            del self.expiry_ages[h]

    # health / backoff --------------------------------------------------
    def cooldown_remaining(self, host: str) -> float:
        with self.lock:
            h = self.health.get(host)
            return max(0.0, h.cooldown_until - now()) if h else 0.0

    def record_success(self, host: str) -> None:
        with self.lock:
            h = self.health.get(host)
            if h:
                h.consecutive_failures = 0
                h.cooldown_until = 0.0
                h.next_backoff_minutes = 0

    # cache bypass (Cloudflare won't accept replayed cookies for this site) --
    def bypassed(self, host: str) -> bool:
        with self.lock:
            h = self.health.get(host)
            return bool(h and h.bypass_until > now())

    def record_fresh_reject(self, host: str) -> bool:
        """Count a rejection of just-solved cookies. True if bypass starts."""
        cfg = self.cfg
        with self.lock:
            self.counters["fresh_rejects"] += 1
            h = self.health.setdefault(host, HostHealth())
            self._bound_locked()
            h.fresh_rejects += 1
            if h.fresh_rejects >= cfg.fresh_reject_threshold and cfg.bypass_hours > 0:
                h.bypass_until = now() + cfg.bypass_hours * 3600
                h.fresh_rejects = 0
                return True
            return False

    def record_validated_hit(self, host: str) -> None:
        with self.lock:
            h = self.health.get(host)
            if h:
                h.fresh_rejects = 0

    def record_failure(self, host: str) -> float:
        """Return the cooldown (seconds) started by this failure, or 0."""
        cfg = self.cfg
        with self.lock:
            h = self.health.setdefault(host, HostHealth())
            self._bound_locked()
            h.consecutive_failures += 1
            if h.consecutive_failures < cfg.failure_threshold or cfg.backoff_minutes <= 0:
                return 0.0
            minutes = h.next_backoff_minutes or cfg.backoff_minutes
            h.cooldown_until = now() + minutes * 60
            h.next_backoff_minutes = min(minutes * 2, cfg.backoff_max_minutes)
            h.consecutive_failures = 0
            return minutes * 60.0

    # persistence -------------------------------------------------------
    def _load(self) -> None:
        try:
            with open(self.cache_file, encoding="utf-8") as fh:
                raw = json.load(fh)
        except FileNotFoundError:
            return
        except (OSError, ValueError) as exc:
            log.warning("could not read %s: %s", self.cache_file, exc)
            return
        cached = raw.get("cache") if isinstance(raw, dict) else None
        if not isinstance(cached, dict):
            log.warning("ignoring %s: unexpected contents", self.cache_file)
            return
        loaded = 0
        for host, data in cached.items():
            try:
                entry = CacheEntry(**data)
                entry.created = float(entry.created)
                entry.expires = float(entry.expires)
                entry.hits = int(entry.hits)
                entry.last_used = float(entry.last_used)
            except (TypeError, ValueError):
                continue
            if not isinstance(entry.cookies, list) or not isinstance(entry.user_agent, str):
                continue
            entry.cookies = [c for c in entry.cookies if isinstance(c, dict)]
            if entry.fresh():
                self.cache[host] = entry
                loaded += 1
        if loaded:
            log.info("restored %d cached session(s) from disk", loaded)

    def _save(self) -> None:
        # Lock order: save_lock, then lock (never the reverse).
        with self.save_lock:
            with self.lock:
                payload = {"cache": {h: asdict(e) for h, e in self.cache.items()}}
            tmp = self.cache_file + ".tmp"
            try:
                os.makedirs(self.cfg.data_dir, exist_ok=True)
                # live session cookies: owner-only, whatever the umask or an older temp file's mode
                fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
                os.fchmod(fd, 0o600)
                with open(fd, "w", encoding="utf-8") as fh:
                    json.dump(payload, fh)
                os.replace(tmp, self.cache_file)
            except (OSError, TypeError, ValueError) as exc:
                log.warning("could not write %s: %s", self.cache_file, exc)

    # stats ---------------------------------------------------------------
    def snapshot(self) -> dict:
        t = now()
        with self.lock:
            hosts = {}
            for host in sorted(set(self.cache) | set(self.health) | set(self.expiry_ages)):
                info: dict = {}
                ages = self.expiry_ages.get(host)
                if ages:
                    info["cookies_expired_at_minutes"] = [round(a / 60, 1) for a in ages]
                e = self.cache.get(host)
                if e and e.fresh():
                    info["cached"] = {
                        "age_minutes": round((t - e.created) / 60, 1),
                        "expires_in_minutes": round((e.expires - t) / 60, 1),
                        "hits": e.hits,
                        "cookies": [c.get("name") for c in e.cookies],
                    }
                h = self.health.get(host)
                if h:
                    info["consecutive_failures"] = h.consecutive_failures
                    if h.cooldown_until > t:
                        info["cooldown_minutes_left"] = round((h.cooldown_until - t) / 60, 1)
                    if h.fresh_rejects:
                        info["fresh_rejects"] = h.fresh_rejects
                    if h.bypass_until > t:
                        info["cache_bypassed_hours_left"] = round((h.bypass_until - t) / 3600, 1)
                hosts[host] = info
            counters = dict(self.counters)
        served = counters["cache_hits"] + counters["solves"]
        return {
            "version": VERSION,
            "uptime_minutes": round((t - self.started) / 60, 1),
            "solver_url": self.cfg.solver_url,
            "counters": counters,
            "cache_hit_rate": round(counters["cache_hits"] / served, 3) if served else None,
            "hosts": hosts,
        }


# --------------------------------------------------------------------------
# Outbound HTTP
# --------------------------------------------------------------------------


class SolverUnreachable(Exception):
    pass


def failure(exc) -> str:
    """an error for the log: its type and the file and line, never its text, which can quote an address with a key in it"""
    at = traceback.extract_tb(exc.__traceback__)[-1:] if exc is not None else []
    return type(exc).__name__ + (f" at {os.path.basename(at[0].filename)}:{at[0].lineno}" if at else "")


def said(message) -> str:
    """the start of a solver's own error text for the log: up to the first address, path or key=value in it"""
    return re.split(r"https?:|[/?&=\r\n]", str(message), maxsplit=1)[0].strip()[:200]


def call_solver(cfg: Config, body: dict, timeout: float) -> tuple[int, dict]:
    data = json.dumps(body).encode()
    req = urllib.request.Request(
        cfg.solver_url + "/v1",
        data=data,
        method="POST",
        headers={"Content-Type": "application/json"},
    )
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            return resp.status, _json_or_error(read_capped(resp))
    except urllib.error.HTTPError as exc:
        with exc:
            return exc.code, _json_or_error(read_capped(exc))
    except ResponseTooLarge as exc:
        return 502, {"status": "error", "message": f"cf-cache: the solver's {exc}"}
    except (TimeoutError, socket.timeout):
        return 408, {"status": "error", "message": "cf-cache: the solver timed out"}
    except (urllib.error.URLError, http.client.HTTPException, ConnectionError, OSError) as exc:
        why = exc.reason if isinstance(getattr(exc, "reason", None), Exception) else exc
        raise SolverUnreachable(type(why).__name__) from exc


def _json_or_error(raw: bytes) -> dict:
    try:
        parsed = json.loads(raw or b"{}")
        return parsed if isinstance(parsed, dict) else {"status": "error", "message": str(parsed)}
    except ValueError:
        return {"status": "error", "message": raw[:500].decode("utf-8", "replace")}


@dataclass
class FetchResult:
    status: int
    url: str
    headers: dict[str, str]
    body: str


class _CookieSafeRedirect(urllib.request.HTTPRedirectHandler):
    """Follow redirects, but only carry the Cookie header to the same host, and never from https to http.

    Prowlarr binds injected cookies to the request host, so this matches what
    its HttpClient will send. Redirects go only to http(s) targets that pass
    check_target (raises BlockedTarget otherwise).
    """

    def __init__(self, host: str, allow_private: bool = False):
        self.host = host
        self.allow_private = allow_private

    def redirect_request(self, req, fp, code, msg, headers, newurl):
        newurl = urllib.parse.urljoin(req.full_url, newurl)
        try:
            check_target(newurl, self.allow_private)
        except BlockedTarget:
            if fp is not None:
                fp.close()
            raise
        new = super().redirect_request(req, fp, code, msg, headers, newurl)
        downgrade = urlsplit(req.full_url).scheme.lower() == "https" and urlsplit(newurl).scheme.lower() != "https"
        if new is not None and (host_of(newurl) != self.host or downgrade):
            new.remove_header("Cookie")
        return new


def _checked_create_connection(address, *args, **kwargs):
    """socket.create_connection, then the address actually connected to must be public: check_target looked at one
    DNS answer, and a name that answers again with a private one (DNS rebinding) is refused here, before any byte of
    the request is sent. The Host header and TLS SNI still carry the name."""
    sock = socket.create_connection(address, *args, **kwargs)
    try:
        peer = str(sock.getpeername()[0])
        ok = _public_ip(peer)
    except (OSError, ValueError):
        peer, ok = "?", False
    if not ok:
        sock.close()
        raise BlockedTarget(f"{address[0]} connected to a private or local address ({peer}); set "
                            "allow_private_targets to allow it")
    return sock


class _CheckedHTTPConnection(http.client.HTTPConnection):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self._create_connection = _checked_create_connection


class _CheckedHTTPSConnection(http.client.HTTPSConnection):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self._create_connection = _checked_create_connection


class _CheckedHTTPHandler(urllib.request.HTTPHandler):
    def http_open(self, req):
        return self.do_open(_CheckedHTTPConnection, req)


class _CheckedHTTPSHandler(urllib.request.HTTPSHandler):
    def https_open(self, req):
        return self.do_open(_CheckedHTTPSConnection, req, context=self._context)


def session_cookie_header(url: str, entry: CacheEntry) -> str:
    """the Cookie header for url: every cached cookie by name and value, except a Secure one on plain http"""
    plain = urlsplit(url).scheme.lower() == "http"
    return "; ".join(
        f"{c.get('name')}={c.get('value')}" for c in entry.cookies
        if isinstance(c, dict) and c.get("name") and not (plain and c.get("secure"))
    )


def fetch_with_session(url: str, entry: CacheEntry, timeout: float, allow_private: bool = False) -> FetchResult:
    """Fetch the page the way Prowlarr will after we answer it.

    Prowlarr re-requests the URL with plain HTTP, the cached user agent, and
    every returned cookie added by name and value for the request host.
    """
    host = host_of(url)
    cookie_header = session_cookie_header(url, entry)
    headers = {
        "User-Agent": entry.user_agent or "Mozilla/5.0",
        "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
        "Accept-Language": "en-US,en;q=0.9",
        "Accept-Encoding": "gzip, deflate",
    }
    if cookie_header:
        headers["Cookie"] = cookie_header
    handlers = [_CookieSafeRedirect(host, allow_private)]
    if not allow_private:
        # every hop (redirects too) connects only to a public address, whatever DNS answers the second time
        handlers += [_CheckedHTTPHandler(), _CheckedHTTPSHandler()]
    opener = urllib.request.build_opener(*handlers)
    req = urllib.request.Request(url, headers=headers)
    try:
        with opener.open(req, timeout=timeout) as resp:
            status, resp_headers, raw, final = resp.status, resp.headers, read_capped(resp), resp.geturl()
    except urllib.error.HTTPError as exc:
        with exc:
            status, resp_headers, raw, final = exc.code, exc.headers, read_capped(exc), exc.geturl() or url
    flat = {k: v for k, v in resp_headers.items()}
    return FetchResult(status, final, flat, decode_body(raw, resp_headers.get("Content-Encoding")))


# --------------------------------------------------------------------------
# Core logic
# --------------------------------------------------------------------------


class Service:
    def __init__(self, cfg: Config):
        self.cfg = cfg
        self.state = State(cfg)

    # entry point ---------------------------------------------------------
    def handle_v1(self, body: dict) -> tuple[int, dict]:
        cmd = str(body.get("cmd") or "request.get").strip().lower()
        started = now()
        if cmd not in FETCH_CMDS | SESSION_CMDS:
            # Byparr ignores cmd and opens url whatever it says, so an unknown command is never passed on
            log.warning("refused unknown cmd %r", cmd[:40])
            return 400, self._error("cf-cache: refused: unknown cmd (only "
                                    f"{', '.join(sorted(FETCH_CMDS | SESSION_CMDS))})", started)
        try:
            check_proxy(body.get("proxy"), self.cfg.allow_private_targets)
            if cmd in SESSION_CMDS:
                # FlareSolverr's sessions.* take no URL; a solver that ignores cmd would open one, so none goes on
                return self._passthrough({k: v for k, v in body.items() if k not in ("url", "postData")})
            url = str(body.get("url") or "").replace('"', "").strip()
            check_target(url, self.cfg.allow_private_targets)
        except BlockedTarget as exc:
            log.warning("refused %s: %s", cmd, exc)
            return 400, self._error(f"cf-cache: refused: {exc}", started)
        body = dict(body, cmd=cmd, url=url)   # the solver gets the URL that was checked, not the raw one

        self.state.bump("requests")
        host = host_of(url)
        budget = timeout_seconds(body, self.cfg.default_timeout_seconds)
        deadline = started + budget
        # the caller's own proxy, session or cookies: solve it as asked, never from or into the cache
        cacheable = not any(body.get(k) for k in ("proxy", "session", "cookies"))

        # 1. cached session (skipped for sites that reject replayed cookies)
        if cacheable and not self.state.bypassed(host):
            result = self._try_cache(host, url, cmd, started)
            if result:
                return result

        # 2. backoff after repeated failures
        remaining = self.state.cooldown_remaining(host)
        if remaining:
            self.state.bump("cooldown_rejections")
            log.info("%s cooldown: skipping solve (%.0f min left)", host, remaining / 60)
            return 503, self._error(
                f"cf-cache: {host} is cooling down after repeated failures "
                f"({remaining / 60:.0f} min left)",
                started,
            )

        # 3. one solve per host at a time; latecomers reuse the winner's cookies, checking them outside the lock
        host_lock = self.state.host_lock(host)
        try:
            return self._solve_once(host, host_lock, url, cmd, body, started, deadline, cacheable)
        finally:
            self.state.host_done(host)

    def _gave_up(self, host: str, why: str, started: float):
        self.state.bump("wait_timeouts")
        log.warning("%s %s after %.1fs", host, why, now() - started)
        return 408, self._error(f"cf-cache: {why}", started)

    def _solve_once(self, host, host_lock, url, cmd, body, started, deadline, cacheable):
        coalesce = cacheable
        while True:
            left = deadline - now()
            if left <= 0 or not host_lock.acquire(timeout=left):
                return self._gave_up(host, "timed out waiting for another solve", started)
            try:
                entry = None if not coalesce or self.state.bypassed(host) else self.state.get_entry(host)
                if not (entry and entry.created >= started):
                    remaining = self.state.cooldown_remaining(host)
                    if remaining:  # the solve we waited on failed and triggered backoff
                        self.state.bump("cooldown_rejections")
                        return 503, self._error(
                            f"cf-cache: {host} is cooling down ({remaining / 60:.0f} min left)",
                            started,
                        )
                    return self._solve(host, body, started, deadline, cacheable)
            finally:
                host_lock.release()
            # a solve finished since this request started: try its cookies (once), then solve if they fail
            coalesce = False
            self.state.bump("coalesced")
            result = self._try_cache(host, url, cmd, started)
            if result:
                return result

    # cache path ------------------------------------------------------------
    def _try_cache(self, host: str, url: str, cmd: str, started: float):
        entry = self.state.get_entry(host)
        if not entry:
            return None
        if not self.cfg.validate_cached:
            self.state.mark_used(host, entry)
            self.state.bump("cache_hits")
            log.info("%s cache hit (unvalidated)", host)
            return 200, self._cached_response(url, entry, None, started)

        parts = urlsplit(url)
        check_url = url if cmd == "request.get" else f"{parts.scheme}://{parts.netloc.rpartition('@')[2]}/"
        try:
            fetched = fetch_with_session(check_url, entry, self.cfg.validate_timeout_seconds,
                                         self.cfg.allow_private_targets)
        except Exception as exc:  # network trouble: fall back to a real solve
            log.info("%s cache check failed (%s); solving", host, failure(exc))
            return None
        if is_cloudflare_protected(fetched.status, fetched.headers, fetched.body):
            if not self.state.drop_entry(host, expected=entry):
                return None  # another request already replaced these cookies; don't count them twice
            self.state.bump("cache_stale")
            age = now() - entry.created
            if age < self.cfg.fresh_reject_seconds:
                if self.state.record_fresh_reject(host):
                    log.warning(
                        "%s: Cloudflare keeps rejecting freshly solved cookies on replay; "
                        "caching disabled for this site for %d h (requests go straight to the solver)",
                        host, self.cfg.bypass_hours,
                    )
                else:
                    log.info("%s cookies only %.0fs old were rejected; solving", host, age)
            else:
                self.state.record_expiry_age(host, age)
                log.info("%s cached cookies (%.0f min old) expired; solving", host, age / 60)
            return None
        self.state.record_validated_hit(host)
        self.state.mark_used(host, entry)
        self.state.bump("cache_hits")
        log.info("%s cache hit in %.1fs (HTTP %d)", host, now() - started, fetched.status)
        # a POST was checked with GET / : that page is not the POST's answer, so don't hand it back as one
        return 200, self._cached_response(url, entry, fetched if cmd == "request.get" else None, started)

    # solve path --------------------------------------------------------------
    def _solve(self, host: str, body: dict, started: float, deadline: float, cacheable: bool = True):
        left = deadline - now()
        if left <= 0 or not self.state.solve_slots.acquire(timeout=left):
            return self._gave_up(host, "timed out waiting for a free browser", started)
        try:
            remaining = max(5.0, deadline - now())
            forward = dict(body)
            forward["maxTimeout"] = int(remaining * 1000)
            t0 = now()
            try:
                code, data = call_solver(self.cfg, forward, timeout=remaining + 15)
            except SolverUnreachable as exc:
                self.state.bump("solver_unreachable")
                log.warning("solver unreachable at %s: %s", self.cfg.solver_url, exc)
                return 502, self._error(f"cf-cache: solver unreachable ({exc})", started)
        finally:
            self.state.solve_slots.release()

        solution = data.get("solution") if isinstance(data, dict) else None
        if code == 200 and data.get("status") == "ok" and isinstance(solution, dict):
            self.state.bump("solves")
            self.state.record_success(host)
            cookies = solution.get("cookies") or []
            if isinstance(cookies, list):
                cookies = filter_cookies(cookies, [host, host_of(str(solution.get("url") or ""))])
                solution["cookies"] = cookies
            else:
                cookies = []
            if cookies and cacheable and not self.state.bypassed(host):
                ua = str(solution.get("userAgent") or "")
                self.state.put_entry(
                    host,
                    CacheEntry(
                        cookies=cookies,
                        user_agent=ua,
                        created=now(),
                        expires=cookie_expiry(cookies, self.cfg.cache_ttl_minutes * 60),
                    ),
                )
            log.info("%s solved in %.1fs (%d cookies cached)", host, now() - t0, len(cookies))
            return 200, data

        self.state.bump("solve_failures")
        cooldown = self.state.record_failure(host)
        msg = data.get("message") or data.get("detail") or "unknown error"
        log.info("%s solve failed in %.1fs: HTTP %d %s", host, now() - t0, code, said(msg))
        if cooldown:
            log.warning("%s: backing off for %.0f min", host, cooldown / 60)
        return code, data

    # passthrough ---------------------------------------------------------------
    def _passthrough(self, body: dict) -> tuple[int, dict]:
        timeout = timeout_seconds(body, self.cfg.default_timeout_seconds) + 15
        try:
            return call_solver(self.cfg, body, timeout)
        except SolverUnreachable as exc:
            self.state.bump("solver_unreachable")
            return 502, self._error(f"cf-cache: solver unreachable ({exc})", now())

    # response builders -------------------------------------------------------
    def _cached_response(
        self, url: str, entry: CacheEntry, fetched: FetchResult | None, started: float
    ) -> dict:
        headers = fetched.headers if fetched else {}
        return {
            "status": "ok",
            "message": "Success (cf-cache)",
            "solution": {
                "url": fetched.url if fetched else url,
                "status": fetched.status if fetched else 200,
                "cookies": entry.cookies,
                "userAgent": entry.user_agent,
                "headers": headers,
                "response": fetched.body if fetched else "",
                "contentType": headers.get("Content-Type", "text/html"),
            },
            "startTimestamp": int(started * 1000),
            "endTimestamp": int(now() * 1000),
            "version": f"cf-cache {VERSION}",
        }

    def _error(self, message: str, started: float) -> dict:
        return {
            "status": "error",
            "message": message,
            "solution": None,
            "startTimestamp": int(started * 1000),
            "endTimestamp": int(now() * 1000),
            "version": f"cf-cache {VERSION}",
        }


# --------------------------------------------------------------------------
# HTTP server
# --------------------------------------------------------------------------


def make_handler(service: Service):
    class Handler(BaseHTTPRequestHandler):
        server_version = f"cf-cache/{VERSION}"
        sys_version = ""          # not the Python version: no caller needs it
        timeout = CLIENT_TIMEOUT  # socket timeout while reading the request (not while solving)

        def setup(self):
            super().setup()
            self._header_timer = threading.Timer(HEADER_DEADLINE, self._too_slow)     # CLIENT_TIMEOUT is per read
            self._header_timer.daemon = True
            self._header_timer.start()

        def finish(self):
            self._header_timer.cancel()
            super().finish()

        def parse_request(self):
            ok = super().parse_request()
            self._header_timer.cancel()             # the headers are in: a solve may take minutes
            return ok

        def _too_slow(self):
            try:
                self.connection.shutdown(socket.SHUT_RDWR)
            except OSError:
                pass

        def _read_all(self, length: int) -> bytes:
            """length bytes of the body, all within BODY_DEADLINE, else TimeoutError (the connection ends unanswered)"""
            deadline, buf = time.monotonic() + BODY_DEADLINE, b""
            while len(buf) < length:
                left = deadline - time.monotonic()
                if left <= 0:
                    raise TimeoutError("the body came too slowly")
                self.connection.settimeout(min(left, self.timeout))
                chunk = self.rfile.read1(length - len(buf))
                if not chunk:
                    break
                buf += chunk
            self.connection.settimeout(self.timeout)
            return buf

        def log_message(self, fmt, *args):  # silence default access log
            log.debug("%s %s", self.address_string(), fmt % args)

        def _send(self, code: int, payload: dict) -> None:
            data = json.dumps(payload, indent=2 if self.path.startswith("/stats") else None).encode()
            self.send_response(code)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)

        def _read_json(self) -> tuple[int, dict | None]:
            """(0, body) or (HTTP status, None) for a bad length or body"""
            try:
                length = int(self.headers.get("Content-Length") or 0)
            except ValueError:
                return 400, None
            if length < 0:
                return 400, None
            if length > MAX_REQUEST_BYTES:
                return 413, None
            raw = self._read_all(length) if length else b""
            try:
                body = json.loads(raw or b"{}")
            except (ValueError, RecursionError):      # RecursionError: nested too deep
                return 400, None
            return (0, body) if isinstance(body, dict) else (400, None)

        def _host_ok(self) -> bool:
            if host_allowed(self.headers.get("Host"), service.cfg.allowed_hosts):
                return True
            self.close_connection = True
            self._send(421, {"status": "error", "message": "cf-cache: this host name is not allowed; reach the cache "
                             "by IP address or container name, or list the name in allowed_hosts"})
            return False

        def do_GET(self):
            path = urlsplit(self.path).path.rstrip("/") or "/"
            if path != "/health" and not self._host_ok():
                return
            if path == "/health":
                self._send(200, {"status": "ok", "msg": "cf-cache is working", "version": VERSION})
            elif path in ("/", "/stats"):
                self._send(200, service.state.snapshot())
            else:
                self._send(404, {"status": "error", "message": "not found"})

        def do_POST(self):
            parts = urlsplit(self.path)
            path = parts.path.rstrip("/")
            if not self._host_ok():
                return
            ctype = (self.headers.get("Content-Type") or "").split(";", 1)[0].strip().lower()
            if path in ("/v1", "/cache/clear") and ctype != "application/json":
                # a plain cross-site form post can't send this type without a CORS preflight, which is never answered
                self.close_connection = True
                self._send(415, {"status": "error", "message": "cf-cache: send Content-Type: application/json"})
                return
            if path == "/v1":
                bad, body = self._read_json()
                if body is None:
                    self.close_connection = True
                    self._send(bad, {"status": "error", "message": "request body too large" if bad == 413
                                     else "invalid JSON body"})
                    return
                try:
                    code, payload = service.handle_v1(body)
                except Exception as exc:  # never let one request kill the thread pool
                    log.warning("a request failed: %s", failure(exc))
                    code, payload = 500, {"status": "error", "message": "cf-cache: the cache failed"}
                self._send(code, payload)
            elif path == "/cache/clear":
                host = (parse_qs(parts.query).get("host") or [None])[0]
                removed = service.state.clear(host.lower() if host else None)
                shown = "".join(ch if ch.isprintable() else "?" for ch in host[:255]) if host else "all hosts"
                log.info("cache cleared (%s): %d entr%s", shown, removed, "y" if removed == 1 else "ies")
                self._send(200, {"status": "ok", "removed": removed})
            else:
                self._send(404, {"status": "error", "message": "not found"})

    return Handler


class CacheServer(ThreadingHTTPServer):
    """1.3.0 (S8-1): at most MAX_CONNECTIONS at once, PER_ADDRESS from one address; past them a quick 503"""
    daemon_threads = True

    def __init__(self, *a, **kw):
        self.open_by, self.open_lock = {}, threading.Lock()
        super().__init__(*a, **kw)

    def process_request(self, request, client_address):
        addr = str(client_address[0])
        with self.open_lock:
            ok = self.open_by.get(addr, 0) < PER_ADDRESS and sum(self.open_by.values()) < MAX_CONNECTIONS
            if ok:
                self.open_by[addr] = self.open_by.get(addr, 0) + 1
        if not ok:
            try:
                request.settimeout(2)
                request.sendall(_BUSY_REPLY)
            except OSError:
                pass
            return self.shutdown_request(request)
        try:
            super().process_request(request, client_address)
        except BaseException:
            self._closed(addr)
            raise

    def process_request_thread(self, request, client_address):
        try:
            super().process_request_thread(request, client_address)
        finally:
            self._closed(str(client_address[0]))

    def _closed(self, addr):
        with self.open_lock:
            left = self.open_by.get(addr, 0) - 1
            if left > 0:
                self.open_by[addr] = left
            else:
                self.open_by.pop(addr, None)

    def handle_error(self, request, client_address):
        """a caller that hung up or went silent is nothing to log; anything else is one line, never a traceback (anyone
        who reaches the port can cause those)"""
        exc = sys.exception()
        if not isinstance(exc, (ConnectionError, TimeoutError)):
            log.warning("a request failed: %s", failure(exc))


def serve(cfg: Config | None = None, host: str = "0.0.0.0") -> ThreadingHTTPServer:
    cfg = cfg or Config()
    service = Service(cfg)
    server = CacheServer((host, cfg.port), make_handler(service))
    server.service = service  # type: ignore[attr-defined]
    return server


def selftest(base: str, url: str) -> int:
    """Forget any cached session for the site, ask for it twice the way Prowlarr does, and report whether the
    second request was served from the cache. 0 pass, 1 the solver failed, 2 no cache benefit, 3 unexpected."""
    from urllib.parse import quote
    host = host_of(url)

    def call(method, path, body=None, timeout=200):
        data = json.dumps(body).encode() if body is not None else None
        req = urllib.request.Request(base.rstrip("/") + path, data=data, method=method,
                                     headers={"Content-Type": "application/json"})
        def parse(raw):
            # an error page (a proxy's HTML 502) or a list is reported as a message, never a traceback
            try:
                v = json.loads(raw or b"{}")
            except ValueError:
                v = None
            return v if isinstance(v, dict) else {"message": "the reply is not a JSON object"}
        try:
            with urllib.request.urlopen(req, timeout=timeout) as r:
                return r.status, parse(r.read())
        except urllib.error.HTTPError as e:
            return e.code, parse(e.read())

    def solve(label):
        t0 = time.time()
        code, r = call("POST", "/v1", {"cmd": "request.get", "url": url, "maxTimeout": 180000})
        cookies = [c.get("name") for c in ((r.get("solution") or {}).get("cookies") or [])]
        print(f"  {label}: HTTP {code} in {time.time() - t0:.1f}s - {r.get('message', '')} - cookies: "
              f"{', '.join(cookies) or 'none'}")
        return code, r.get("message", "")

    print(f"cf-cache self-test: {url}")
    call("POST", "/cache/clear?host=" + quote(host))
    code1, _ = solve("request 1 (expect a solve)")
    if code1 != 200:
        print("\nFAIL: the solver could not solve this site right now. Check the solver's logs.")
        return 1
    code2, msg2 = solve("request 2 (expect a cache hit)")
    _, stats = call("GET", "/stats")
    info = stats.get("hosts", {}).get(host, {})
    if code2 == 200 and "cf-cache" in msg2:
        print("\nPASS: the second request reused the solved session without launching a browser.")
        return 0
    if info.get("fresh_rejects") or info.get("cache_bypassed_hours_left"):
        print("\nNO CACHE BENEFIT: Cloudflare rejected the just-solved cookies when they were reused. Requests for this "
              "site go straight to the solver, so it is no worse than before.")
        return 2
    print(f"\nUNEXPECTED: second request returned HTTP {code2}. Stats for {host}: {json.dumps(info)}")
    return 3


def main() -> None:
    if len(sys.argv) > 1 and sys.argv[1] == "selftest":
        port = os.environ.get("PORT", "8191")
        sys.exit(selftest(os.environ.get("SELFTEST_BASE", f"http://127.0.0.1:{port}"),
                          sys.argv[2] if len(sys.argv) > 2 else "https://1337x.st/cat/Movies/1/"))
    # stdout rather than logging's default stderr, so tools that read only a
    # container's stdout (such as Unraid's API) see these lines too.
    logging.basicConfig(
        stream=sys.stdout,
        level=os.environ.get("LOG_LEVEL", "INFO").upper(),
        format="%(asctime)s %(levelname)s %(message)s",
    )
    cfg = Config()
    server = serve(cfg)
    log.info(
        "cf-cache %s on :%d -> %s (ttl %d min, validate=%s, max solves %d)",
        VERSION, cfg.port, cfg.solver_url, cfg.cache_ttl_minutes,
        cfg.validate_cached, cfg.max_concurrent_solves,
    )
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()
