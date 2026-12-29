def start_cfcache(cfg, state_dir, host="0.0.0.0"):
    """the Cloudflare cookie cache (cfcache.py) on its own port when "cloudflare": {"proxy": true}; else None.
    It logs to <state>/logs/cfcache.log. Its settings are read once: a change needs a container restart."""
    cf = (cfg or {}).get("cloudflare") or {}
    if not cf.get("proxy"):
        return None
    import logging, logging.handlers
    import cfcache
    lg = logging.getLogger("cfcache")
    path = os.path.abspath(os.path.join(state_dir, "logs", "cfcache.log"))
    for old in list(lg.handlers):           # a handler on another state dir's log (an earlier start) is replaced
        if getattr(old, "baseFilename", None) != path:
            lg.removeHandler(old)
            old.close()
    if not lg.handlers:
        h = logging.handlers.RotatingFileHandler(path, maxBytes=LOG_MAX, backupCount=LOG_KEEP)
        h.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(message)s"))
        lg.addHandler(h)
        lg.setLevel(logging.INFO)
        lg.propagate = False
    conf = cfcache.Config.from_dict(cf, state_dir)
    srv = cfcache.serve(conf, host)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    lg.info("cf-cache %s on :%d -> %s (ttl %d min, validate=%s, max solves %d)", cfcache.VERSION, conf.port,
            conf.solver_url, conf.cache_ttl_minutes, conf.validate_cached, conf.max_concurrent_solves)
    return srv


# ---- live updates (1.1.0, PR 6): the page script's two reads. Both are GETs behind the same login as the pages,
# and neither writes anything.
PULSE_PATH = "/ui/api/pulse"          # Service.pulse_view as JSON, with an ETag (a poll that finds nothing new: 304)
LOG_STREAM_PATH = "/ui/api/log-stream"    # a log's new lines as Server-Sent Events (Handler._log_stream)
# The log stream holds its connection open, so it is counted in a pool of its own: once admitted it no longer takes
# one of the page server's MAX_CONNECTIONS slots or one of its PER_ADDRESS places (PageServer.sse_detach), so open
# streams never crowd out pages, pulse polls and in-place POSTs. Its own caps: at most SSE_MAX streams at once,
# SSE_PER_ADDRESS from one browser (Handler._peer: the X-Forwarded-For address behind a listed
# service.trusted_proxy, else the TCP peer), SSE_PER_PEER through one TCP peer (so one reverse proxy can't take them
# all), each SSE_LIFETIME seconds long; the browser then opens it again where it left off (Last-Event-ID). Past a cap
# the answer is 503, and the page says to reload for new lines.
SSE_MAX = 8
SSE_PER_ADDRESS = 2
SSE_PER_PEER = 4
SSE_LIFETIME = 60           # seconds a stream stays open
SSE_HEARTBEAT = 15          # seconds of no new line before a comment line keeps the connection (and proxies) awake
SSE_POLL = 1.0              # seconds between looks at the log file
SSE_RETRY_MS = 3000         # the browser's wait before it opens the stream again
SSE_BACKLOG = 64 * 1024     # bytes read at most per look: a stream that fell further behind skips ahead (and says so)
SSE_LINES_MAX = 400         # lines sent at most per look (the log page shows LOG_LINES)
# where a stream is in a log: "<inode>.<byte offset>" (the event id, and the page's data-at). A new inode is a rotated
# log: read from its start
SSE_AT_RX = re.compile(r"^(\d{1,20})\.(\d{1,15})\Z")
LOG_JOB_RX = re.compile(r"^[a-z0-9][a-z0-9-]{0,40}\Z")
_SSE_LOCK = threading.Lock()
_SSE_OPEN = {}              # browser address -> log streams open from it
_SSE_PEER = {}              # TCP peer (a reverse proxy, or the browser itself) -> log streams open through it


def _sse_drop(counts, k):
    left = counts.get(k, 0) - 1
    if left > 0:
        counts[k] = left
    else:
        counts.pop(k, None)


def sse_enter(addr, peer=None):
    """take a log stream's place for the browser addr, through the TCP peer (addr when None) -> True, or False when
    SSE_MAX are open, SSE_PER_ADDRESS from addr or SSE_PER_PEER through peer"""
    peer = addr if peer is None else peer
    with _SSE_LOCK:
        if (sum(_SSE_OPEN.values()) >= SSE_MAX or _SSE_OPEN.get(addr, 0) >= SSE_PER_ADDRESS
                or _SSE_PEER.get(peer, 0) >= SSE_PER_PEER):
            return False
        _SSE_OPEN[addr] = _SSE_OPEN.get(addr, 0) + 1
        _SSE_PEER[peer] = _SSE_PEER.get(peer, 0) + 1
        return True


def sse_leave(addr, peer=None):
    peer = addr if peer is None else peer
    with _SSE_LOCK:
        _sse_drop(_SSE_OPEN, addr)
        _sse_drop(_SSE_PEER, peer)


def log_stream_at(path):
    """where a log ends now, as a stream position ("<inode>.<size>"); "0.0" when it isn't there yet"""
    try:
        st = os.stat(path)
        return f"{st.st_ino}.{st.st_size}"
    except OSError:
        return "0.0"


def log_stream_read(path, at):
    """the whole lines written to a log since position at ("<inode>.<offset>", log_stream_at) -> (lines, the new
    position, skipped). Each line redacted as tail() does for the log page, and flagged as the page marks it: 1 an
    error (red), 2 a run's ===== line. A rotated log (another inode, or shorter) is read from its start; a line still
    being written waits for its end; more than SSE_BACKLOG bytes behind skips ahead (skipped=True)"""
    m = SSE_AT_RX.match(str(at or ""))
    ino, off = (int(m.group(1)), int(m.group(2))) if m else (0, 0)
    try:
        st = os.stat(path)
    except OSError:
        return [], "0.0", False
    if st.st_ino != ino or off > st.st_size:
        ino, off = st.st_ino, 0
    if st.st_size == off:
        return [], f"{ino}.{off}", False
    start = max(off, st.st_size - SSE_BACKLOG)
    try:
        with open(path, "rb") as fh:
            fh.seek(start)
            data = fh.read(st.st_size - start)
    except OSError:
        return [], f"{ino}.{off}", False
    skipped = start > off
    if skipped:
        cut = data.find(b"\n")                  # the read began inside a line: from the next one
        if cut < 0:
            return [], f"{ino}.{start}", True
        data, start = data[cut + 1:], start + cut + 1
    end = data.rfind(b"\n")
    if end < 0:
        return [], f"{ino}.{start}", skipped
    raw = data[:end].decode("utf-8", errors="replace").split("\n")
    if len(raw) > SSE_LINES_MAX:
        raw, skipped = raw[-SSE_LINES_MAX:], True
    lines = []
    for x in raw:
        x = SECRET_RX.sub("[redacted]", no_names(x.rstrip("\r")))
        lines.append([x, (2 if LOG_RUN_RX.match(x) else 1 if log_line_is_error(x) else 0)])
    return lines, f"{ino}.{start + end + 1}", skipped


MAX_CONNECTIONS = 64        # requests handled at once; past it a connection gets a quick 503 and is closed
HEADER_DEADLINE = 20        # seconds a client has to send its request line and headers (a slow drip is cut off)
BODY_DEADLINE = 20          # seconds a client has to send a POST body, all of it (the same, for the body)
PER_ADDRESS = 16            # connections at once from one address: one LAN client can't take every slot
HEALTH_RESERVE = 4          # extra slots, past MAX_CONNECTIONS, that answer only /healthz (Docker, Kubernetes probes)
_BUSY_REPLY = (b"HTTP/1.0 503 Service Unavailable\r\nRetry-After: 5\r\nContent-Type: text/plain\r\n"
               b"Content-Length: 31\r\nConnection: close\r\n\r\ntoo many connections; try again\n")


def _page_changed(service):
    """Service.page_changed, for a handler whose service may be a test's stand-in without it"""
    fn = getattr(service, "page_changed", None)
    if callable(fn):
        try:
            fn()
        except Exception:                # noqa: BLE001  a POST never fails over the page cache
            pass


class PageServer(http.server.ThreadingHTTPServer):
    """the page's server: a longer listen queue, and at most MAX_CONNECTIONS handler threads, so a flood of open
    connections can't grow threads without bound"""
    request_queue_size = 64
    daemon_threads = True

    def __init__(self, *a, **kw):
        self.slots = threading.BoundedSemaphore(MAX_CONNECTIONS)
        self.reserve = threading.BoundedSemaphore(HEALTH_RESERVE)
        self.per_addr, self.reserved, self.addr_lock = {}, set(), threading.Lock()
        self.detached = set()          # ids of admitted log streams: counted in the SSE pool, not here (sse_detach)
        super().__init__(*a, **kw)

    def _busy(self, request):
        try:
            request.settimeout(2)
            request.sendall(_BUSY_REPLY)
        except OSError:
            pass
        self.shutdown_request(request)

    def process_request(self, request, client_address):
        addr = str(client_address[0] if isinstance(client_address, tuple) else client_address)
        with self.addr_lock:
            if self.per_addr.get(addr, 0) >= PER_ADDRESS:
                return self._busy(request)
            if self.slots.acquire(blocking=False):
                kind = "slot"
            elif self.reserve.acquire(blocking=False):
                kind = "reserve"                       # full: this connection may ask only for /healthz
                self.reserved.add(id(request))
            else:
                return self._busy(request)
            self.per_addr[addr] = self.per_addr.get(addr, 0) + 1
        try:
            super().process_request(request, client_address)
        except BaseException:
            self._release(request, addr, kind)
            raise

    def sse_detach(self, request, addr):
        """a log stream sse_enter admitted: give back its MAX_CONNECTIONS slot and its PER_ADDRESS place now, so the
        rest of its life counts only in the SSE pool (SSE_MAX bounds those threads). Never for a reserve connection
        (it may ask only for /healthz). -> True when detached"""
        with self.addr_lock:
            if id(request) in self.reserved or id(request) in self.detached:
                return False
            self.detached.add(id(request))
            _sse_drop(self.per_addr, addr)
        self.slots.release()
        return True

    def _release(self, request, addr, kind):
        with self.addr_lock:
            if id(request) in self.detached:          # its slot and place went back at sse_detach
                self.detached.discard(id(request))
                return
            left = self.per_addr.get(addr, 0) - 1
            if left > 0:
                self.per_addr[addr] = left
            else:
                self.per_addr.pop(addr, None)
            if kind == "reserve":
                self.reserved.discard(id(request))
        (self.reserve if kind == "reserve" else self.slots).release()

    def process_request_thread(self, request, client_address):
        addr = str(client_address[0] if isinstance(client_address, tuple) else client_address)
        kind = "reserve" if id(request) in self.reserved else "slot"
        try:
            super().process_request_thread(request, client_address)
        finally:
            self._release(request, addr, kind)

    def handle_error(self, request, client_address):
        """1.2.4: a visitor that hung up or went silent is nothing to log. Anything else is one line, what and where: the
        stdlib prints a whole traceback, and anyone who reaches the port can cause those"""
        e = sys.exception()
        if isinstance(e, (ConnectionError, TimeoutError)):
            return
        at = traceback.extract_tb(e.__traceback__)[-1:] if e is not None else []
        where = f" at {os.path.basename(at[0].filename)}:{at[0].lineno}" if at else ""
        print(f"a request failed: {type(e).__name__}{where}", file=sys.stderr, flush=True)


def make_server(service, port, host="0.0.0.0"):
    h = type("BoundHandler", (Handler,), {"service": service})
    return PageServer((host, port), h)


def seed_arrs(appdata, ports=None):
    """{instance name: app} for every Radarr/Sonarr config.xml under a mounted appdata folder, named the way
    local discovery names them. Reads only <InstanceName>, <Port> and the folder name: no key is kept. A folder the
    owner set aside (_archive-..., arrtool._archived_folder) is left out. ports: a dict filled with {name: port}"""
    out = {}
    root = appdata.rstrip("/")
    for d, dirs, files in os.walk(root):
        rel = os.path.relpath(d, root)
        if rel != "." and rel.count(os.sep) >= 2:
            dirs[:] = []
        dirs.sort()
        if rel == "." or "config.xml" not in files:
            continue
        try:
            with open(os.path.join(d, "config.xml"), encoding="utf-8", errors="replace") as fh:
                text = fh.read(200000)
        except OSError:
            continue
        m = re.search(r"<InstanceName>(.*?)</InstanceName>", text, re.S)
        hint = ((m.group(1) if m else "") + " " + rel).lower()
        app = "radarr" if "radarr" in hint else "sonarr" if "sonarr" in hint else None
        n = rel.replace(os.sep, "_")
        if app and "<ApiKey>" in text and not arrtool._archived_folder(n):
            out[n] = app
            pm = re.search(r"<Port>\s*(\d{1,5})\s*</Port>", text)
            if ports is not None and pm and 0 < int(pm.group(1)) < 65536:
                ports[n] = int(pm.group(1))
    return out


HOST_PROBE_TIMEOUT = 2          # seconds per GET /ping
HOST_PROBE_PORTS = 3            # arr ports tried per candidate


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    """a redirect is answered as it is (its 3xx status), never followed"""
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


class _PingBase(_NoRedirect):
    """a redirect to the same path under the app's URL Base is named; none is followed"""
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        base = arrtool.redirected_base(req.full_url, newurl, "/ping")
        if base:
            raise arrtool.UrlBaseMissing(base, code)


def _ping_status(url, base=False):
    """GET url without a proxy, a key or a redirect: the HTTP status (a 3xx as itself, never followed), or None
    when nothing answers. base: the app's address with its URL Base instead, when url is redirected there, else """""
    opener = urllib.request.build_opener(arrtool._NoUrlLogin, urllib.request.ProxyHandler({}),
                                         _PingBase() if base else _NoRedirect())
    try:
        with opener.open(urllib.request.Request(url, headers={"User-Agent": "Optimizearr"}),
                         timeout=HOST_PROBE_TIMEOUT) as r:
            return "" if base else r.status
    except arrtool.UrlBaseMissing as e:
        return e.address
    except urllib.error.HTTPError as e:
        return "" if base else e.code
    except (OSError, ValueError, http.client.HTTPException):     # the last: an address with a login or no number as its port
        return "" if base else None


def probe_arr_host(ports, get=None, route="/proc/net/route"):
    """the address the arrs answer at from this container, or None: the default gateway (Docker's bridge network),
    then 127.0.0.1 (host networking), each asked GET http://<it>:<port>/ping for up to HOST_PROBE_PORTS of the arrs'
    own ports (unauthenticated, no key, HOST_PROBE_TIMEOUT s each, all at once). The first candidate that gets a 200, or
    is sent on to the app's URL Base, wins. get(url) -> status (tests)"""
    get = get or _ping_status
    ports = list(dict.fromkeys(p for p in ports or () if isinstance(p, int) and 0 < p < 65536))[:HOST_PROBE_PORTS]
    cands = [c for c in (default_gateway(route), "127.0.0.1") if c]
    cands = list(dict.fromkeys(cands))
    if not ports:
        return None
    jobs = [(c, p) for c in cands for p in ports]

    def one(job):
        try:
            u = f"http://{job[0]}:{job[1]}/ping"
            s = get(u)
            return s == 200 or (s in (301, 302, 303, 307, 308) and bool(_ping_status(u, base=True)))
        except Exception:                       # noqa: BLE001  nothing there
            return False
    with concurrent.futures.ThreadPoolExecutor(max_workers=len(jobs)) as ex:
        ok = list(ex.map(one, jobs))
    return next((c for c in cands if any(o for (c2, _p), o in zip(jobs, ok) if c2 == c)), None)


HOST_WHY_FOUND = ("found automatically: Radarr and Sonarr answered here from this container. The server's LAN address (e.g. "
                  "192.168.1.10), which Radarr and Sonarr's ports are published on, works too")
HOST_WHY_SET = "the server's LAN address, which Radarr and Sonarr's ports are published on, e.g. 192.168.1.10"


def seed_guard_paths(run="/host/run", cache="/host/cache", mdstat="/proc/mdstat"):
    """the upgrade search's host guards a first start can fill in from what the container sees: the mover pid in a mounted,
    non-empty /var/run; a cache pool that is a mount of its own (not a folder of the image); Unraid's mdstat (it has
    mdResyncPos). What isn't there is left out, so doctor names it. -> {key: path}"""
    out = collections.OrderedDict()
    try:
        if os.path.isdir(run) and os.listdir(run):
            out["mover_pid"] = os.path.join(run, "mover.pid")
    except OSError:
        pass
    try:
        if os.path.isdir(cache) and arrtool.pool_problem(cache) is None:
            out["cache_pool"] = cache
    except OSError:
        pass
    try:
        with open(mdstat, encoding="utf-8", errors="replace") as fh:
            if re.search(r"^mdResyncPos=\d+\s*$", fh.read(), re.M):
                out["mdstat"] = mdstat
    except OSError:
        pass
    return out


EXAMPLE_INSTANCE_KEYS = ("features", "fallback_season_pack", "score_profiles")


def example_instance_defaults(app, primary=False, uhd=False):
    """the example config's settings for a library of this app (its features and variants, the season-pack
    fallback, an empty score_profiles), so a library seeded or turned managed on the page builds what the README
    describes instead of the bare minimum. uhd: a 4K library (library_is_4k) gets no variants (no Lossless,
    Keep or Efficient copy of a 2160p profile); its other features stay"""
    try:
        with open(os.path.join(HERE, "config", "instances.example.json"), encoding="utf-8") as fh:
            ex = json.load(fh, object_pairs_hook=collections.OrderedDict)
    except (OSError, ValueError):
        return collections.OrderedDict()
    src = next((i for i in (ex.get("instances") or {}).values() if isinstance(i, dict) and i.get("app") == app), {})
    out = collections.OrderedDict((k, copy.deepcopy(src[k])) for k in EXAMPLE_INSTANCE_KEYS if k in src)
    if uhd and isinstance(out.get("features"), dict):
        out["features"].pop("variants", None)
    if primary and src.get("primary"):
        out["primary"] = True
    return out


def library_is_4k(n, inst):
    """a 4K (2160p) library: arrtool's one rule (is_4k_conf: its "uhd" key, the uhd pack, the name, its ladder or the
    quality profiles it scores), so the page, the config check and plan never disagree"""
    return arrtool.is_4k_conf(n, inst)


# the features Managed brings, in words (the Libraries and Add confirms list them)
FEATURE_WORDS = {"language_guards": "language guards (foreign dubs blocked)",
                 "language_blocks": "Polish voice-over and language-code blocks",
                 "lo_label": "the low-bitrate x264 label", "hq_label": "the high-bitrate x264 label",
                 "codec_rules": "codec rules (AV1 and VVC last, x264 10-bit blocked)",
                 "size_floor": "the 1080p size floor",
                 "profile_language_any": "profile language Any (the language formats decide)",
                 "season_pack_bonus": "the season pack bonus", "edition_traps": "edition traps",
                 # 1.0.9: the 0-point 'File on disk' format; without it a file and a release score alike
                 "file_marker": "the file marker (needed for the x264 size rules: it tells a file you own from a "
                                "release so your files keep their score and releases rank by size)"}


def lossless_line(n, profs=(), why="the config's Lossless variant"):
    """the sentence that says a Lossless variant moves titles to a copy of their profile"""
    prof = ", ".join(p for p in profs or () if isinstance(p, str))
    # no placeholder inside the quotes when no profile is ticked
    return (f"{n}: titles with lossless audio move to a '{prof} · Lossless' copy of the profile ({why}; the plan "
            "names them)." if prof else
            f"{n}: titles with lossless audio move to a Lossless copy of their profile (for example "
            f"'1080p · Lossless'; {why}; the plan names them).")


def managed_features_words(n, inst, feats, profs=None, when="with Managed"):
    """[sentences] for what a library's features do once it is Managed: the features on, the Lossless line,
    the Keep / Efficient copies, and for a 4K library that it gets no copies"""
    inst = inst if isinstance(inst, dict) else {}
    feats = feats if isinstance(feats, dict) else {}
    profs = [p for p in (inst.get("score_profiles") or []) if isinstance(p, str)] if profs is None else profs
    out = []
    on = [FEATURE_WORDS.get(k, k.replace("_", " ")) for k, v in feats.items()
          if k != "variants" and not str(k).startswith("_") and v is True]
    if on:
        out.append(f"{n}: {when} come {', '.join(on)}.")
    vs = [v for v in feats.get("variants") or [] if isinstance(v, str)] if isinstance(feats.get("variants"), list) \
        else []
    if "Lossless" in vs:
        out.append(lossless_line(n, profs, "the Lossless variant, added " + when))
    ke = [v for v in vs if v in ("Keep", "Efficient")]
    if ke:
        out.append(f"{n}: {' and '.join(ke)} copies of the profile are made only when a title you list moves into "
                   "one (the plan names them).")
    if not vs and library_is_4k(n, inst):
        out.append(f"{n}: a 4K library gets no profile copies (no Lossless, Keep or Efficient).")
    if _wiz_anime(n) and feats.get("language_guards") is False:
        out.append(f"{n}: anime, so the language guards and codec rules stay off (dual audio and x264 10-bit are "
                   "allowed). Managed (anime) ranks anime groups instead of the x265 ladder.")
    return out


def seed_load_error(cfg, d):
    """why a first-start config would not load (service_config, then the arrtool model on a temporary copy), or ''"""
    fd, chk = tempfile.mkstemp(prefix=".seed-check-", suffix=".json", dir=d)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as fh:
            json.dump(dict(cfg, state_dir=os.path.join(d, "state")), fh)
        service_config(cfg)
        arrtool.Model(config_path=chk, overlay_path=os.path.join(HERE, "config", "overlay.example.json"),
                      need_overlay=False, moves_path=os.path.join(d, ".seed-check-moves.json"))
        return ""
    except (arrtool.Abort, ValueError) as e:
        return arrtool.redact(e)[:200]
    finally:
        try:
            os.remove(chk)
        except OSError:
            pass


def config_dir_refused(d):
    """1.3.0 (S16-3): why this program can't write its config folder, with who it runs as and what to set; "" when it can
    (a file made there and taken away again). A traceback in a restart loop said none of it"""
    try:
        os.makedirs(d, exist_ok=True)
        fd, p = tempfile.mkstemp(prefix=".write-test-", dir=d)
        os.close(fd)
        os.unlink(p)
        return ""
    except OSError as e:
        why = e
    if why.errno == errno.EROFS:
        return f"{d} is mounted read-only. Mount it writable (no :ro), then start the container again."
    if why.errno in (errno.ENOSPC, errno.EDQUOT):
        return f"{d} is on a full disk. Free some space, then start the container again."
    me = f"{os.geteuid()}:{os.getegid()}"
    try:
        st = os.stat(d)
        own = f"{st.st_uid}:{st.st_gid}"
        fix = (f"Set PUID={st.st_uid} and PGID={st.st_gid} on the container, or give the folder to {me} on the host: "
               f"chown -R {me} <the folder mounted there>." if st.st_uid else
               f"Give the folder to {me} on the host: chown -R {me} <the folder mounted there>.")
        return f"Nothing can be saved in {d} ({why.strerror}). This program runs as {me} and the folder belongs to {own}. {fix}"
    except OSError:
        return f"{d} can't be made or read ({why.strerror}). This program runs as {me}. Check the folder mounted there."


def seed_config(config_path, appdata="/host/appdata", probe=None):
    """first start with an empty /config: write a config there, state_dir next to it, and carry on so the page
    shows what to do. With the host's appdata mounted it is a local connection listing every Radarr/Sonarr found as
    mode protect (read-only); otherwise the generic example. Never overwrites. With ARR_HOST blank the server's
    address is found by probe(ports) (default probe_arr_host: GET /ping, no key); none answering leaves it blank."""
    d = os.path.dirname(os.path.abspath(config_path))
    os.makedirs(d, exist_ok=True)
    if os.path.exists(config_path):
        return
    with open(os.path.join(HERE, "config", "instances.example.json"), encoding="utf-8") as fh:
        example = fh.read()
    cfg = json.loads(example, object_pairs_hook=collections.OrderedDict)
    ports = {}
    found = seed_arrs(appdata, ports) if os.path.isdir(appdata) else {}
    odd = sorted(n for n in found if not library_name_ok(n))
    if odd:
        # a folder name the config refuses as a library name (a space, brackets) would make a config that doesn't
        # load, and every later Settings save refused for it: left out, and said
        print(f"First start: left out {', '.join(odd)}: a library name takes letters, digits and . _ - only (local "
              "discovery names a library after its folder). Rename the folder, then Find libraries on Settings → "
              "Libraries.", flush=True)
        found = {n: a for n, a in found.items() if n not in odd}
        ports = {n: p for n, p in ports.items() if n not in odd}
    if found:
        host, why = os.environ.get("ARR_HOST", "").strip(), HOST_WHY_SET
        if not host:
            host = (probe or probe_arr_host)([ports[n] for n in sorted(ports)]) or ""
            if host:
                why = HOST_WHY_FOUND
        cfg["connection"] = collections.OrderedDict(method="local", appdata=appdata, host=host, _host_why=why)
        cfg["connection"].update(seed_guard_paths())
        insts, seen = collections.OrderedDict(), set()
        for n, a in sorted(found.items()):
            insts[n] = collections.OrderedDict([("app", a), ("mode", "protect")])
            insts[n].update(example_instance_defaults(a, primary=a not in seen, uhd=library_is_4k(n, insts[n])))
            anime_features(n, insts[n].get("features"))      # the wizard's and Settings' anime rule
            seen.add(a)
        cfg["instances"] = insts
        what = f"a local connection with the {len(found)} Radarr/Sonarr found in {appdata}, all Read only"
        why = seed_load_error(cfg, d)
        if why:
            # the same check a Settings save runs: a seed that wouldn't load is never written (every save after it
            # would be refused for a reason the owner didn't cause); the generic example is written instead
            print(f"First start: the config found in {appdata} would not load ({why}): writing the generic example "
                  "instead.", flush=True)
            found, cfg = {}, json.loads(example, object_pairs_hook=collections.OrderedDict)
    if not found:
        # the generic example, every library read only (mode protect) until the owner makes one Managed
        for i in (cfg.get("instances") or {}).values():
            if isinstance(i, dict):
                i["mode"] = "protect"
        what = "the generic example, every library Read only"
    cfg = collections.OrderedDict([("_seeded_by", "Optimizearr first start: delete this line once you've edited "
                                                   "the file")] + list(cfg.items()))
    cfg["state_dir"] = os.path.join(d, "state")
    # 1.3.0 (S9-4): each written whole beside its place, then renamed, the config last: a full disk or a kill leaves no
    # half file, and the next start seeds again
    ov = os.path.join(d, "overlay.json")
    if not os.path.exists(ov):
        with open(os.path.join(HERE, "config", "overlay.example.json"), encoding="utf-8") as fh:
            arrtool.write_text_atomic(ov, fh.read())
    if os.path.exists(config_path):                    # another container on this folder was quicker
        raise FileExistsError(errno.EEXIST, "made by something else meanwhile", config_path)
    arrtool.write_json_atomic(config_path, cfg, indent=1)
    # what to do next is the same for every install: the page's setup wizard (the setup code follows in this log)
    con = cfg.get("connection") if isinstance(cfg.get("connection"), dict) else {}
    nohost = (" The server's address wasn't found: the wizard's step 2 asks for it (or set connection.host in the "
              "config)." if con.get("method") == "local" and not con.get("host") else "")
    print(f"No config found: wrote {config_path} with {what}. Open this container's page (port 8484 unless "
          "service.port says otherwise) and follow the setup wizard; it asks for the setup code printed below. The "
          f"jobs stay quiet (Read only, no alerts) until the wizard's Save.{nohost}", flush=True)


def config_state_dir(config_path):
    """the state folder a config names, read before the Service is built (None when the file can't be read: the
    Service's own load then says why)"""
    try:
        with open(config_path, encoding="utf-8") as fh:
            cfg = json.load(fh)
    except (OSError, ValueError):
        return None
    sd = cfg.get("state_dir") if isinstance(cfg, dict) else None
    return os.path.expanduser(sd if isinstance(sd, str) and sd else "~/arrtool-state")


def hold_stop_signals(on):
    """keep a stop (SIGTERM, SIGINT) waiting while the program loads or starts over, until main() has its handlers: a
    stop then is taken late, never lost. The mask outlasts an exec; a program that isn't started with one has none"""
    if hasattr(signal, "pthread_sigmask"):
        signal.pthread_sigmask(signal.SIG_BLOCK if on else signal.SIG_UNBLOCK, {signal.SIGTERM, signal.SIGINT})


def restart_service(svc, srv, lock, argv, execv=os.execv, sleep=time.sleep):
    """safe mode's config loads again: the same process starts over on it (exec), so every part of the
    service (state folder, jobs, webhooks, the Cloudflare cache) is built from the good file. The page answers the
    Roll back first; the lock and the listening socket close with the old process image."""
    sleep(2)                                   # the Roll back's answer is sent before the page goes away
    srv.shutdown()
    srv.server_close()
    if hasattr(lock, "close"):
        lock.close()
    print("the config loads again: restarting to leave safe mode", flush=True)
    args = list(sys.argv[1:] if argv is None else argv)
    if execv is os.execv:                      # (a test's stand-in stays in this process)
        hold_stop_signals(True)                # before the look: a stop after it waits for the new start's handlers
    if getattr(svc, "signaled", False):        # stopped meanwhile: end, never start over
        print("stopped", flush=True)
        return 0
    execv(sys.executable, [sys.executable, os.path.abspath(__file__)] + args)
    return 0                                   # only when execv is a test's stand-in


def _second_service(state_dir):
    print(f"STOP: another Optimizearr service already uses {state_dir} (it holds service.lock). Two would "
          "run every job twice: stop the other container first.", file=sys.stderr)
    return 2


class NoFileLocks(Exception):
    """the state folder's disk can't lock a file. Not an OSError: a start never goes on without the lock"""


def _no_file_locks(state_dir, e):
    print(f"STOP: files in {state_dir} can't be locked ({arrtool.redact(e)}), so Optimizearr can't tell whether another one "
          "already runs there, and it doesn't start. A network share (NFS or SMB) without file locks does this: keep "
          "/config on a local disk.", file=sys.stderr)
    return 2


def take_service_lock(state_dir):
    """an exclusive flock on <state>/service.lock for the life of this process -> its open file (keep it), or None
    when another service holds it. The kernel drops it when the process ends, so a crash leaves nothing stale.
    NoFileLocks: the disk refused the lock itself"""
    try:
        import fcntl
    except ImportError:                     # no fcntl (Windows): no guard
        return True
    os.makedirs(state_dir, exist_ok=True)
    fh = open(os.path.join(state_dir, "service.lock"), "a")
    try:
        fcntl.flock(fh, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except (BlockingIOError, PermissionError):      # held (a few systems say EACCES)
        fh.close()
        return None
    except OSError as e:
        fh.close()
        raise NoFileLocks(e.strerror or type(e).__name__) from None
    return fh


