# Part of arrtool.py: arrtool.py runs this file into its own namespace, in the order its PARTS list gives, so
# every part's names are arrtool's (arrtool.X, mock.patch("arrtool.X")). Not a module of its own: don't import it.
# ================================================================= commands: doctor / plan / apply / verify / drift


def page_security_note(model):
    """the container records a reverse proxy in front of its page; warn while no token protects it"""
    try:
        with open(os.path.join(model.state_dir, "service.json")) as fh:
            st = json.load(fh)
    except (OSError, ValueError):
        return None
    if st.get("proxy_seen") and not st.get("token_set"):
        msg = (f"the status page was reached through a reverse proxy ({str(st['proxy_seen'])[:16]}) and has no "
               "token: set OPTIMIZEARR_TOKEN on the container, or keep the page off the proxy")
        print(f"  page    WARNING: {msg}")
        return msg
    return None


def doctor_plex(model):
    """with a plex block: Plex answers with the token, and every section plex.sections names exists"""
    conf = model.c.get("plex")
    if not conf:
        return []
    try:
        pc = PlexClient(conf)
        secs, missing = plex_resolve_sections(pc, conf)
        names = [str(d.get("title")) for d in pc.get("/library/sections").get("Directory") or []
                 if d.get("type") in ("movie", "show")]
    except (Abort, RuntimeError) as e:
        print(f"  plex    NOT reachable: {redact(e)}")
        return [f"plex: {redact(e)}"]
    print(f"  plex    reachable; libraries: {', '.join(names) or 'none'}")
    if secs:
        print(f"  plex    plex-addedat may touch: {', '.join(str(s['title']) for s in secs)}")
    if missing:
        return [f"plex.sections: Plex has no section {', '.join(repr(m) for m in missing)} (it has: "
                f"{', '.join(names)})"]
    return []


def doctor_media_servers(model):
    """each jellyfin / emby block, read-only: it answers with the key (version), the libraries <kind>.sections names
    exist, and the user items are read as is found"""
    bad = []
    for kind in ms_configured(model):
        conf, lbl = model.c[kind], MS_LABEL[kind]
        tag = f"  {kind:7}"
        try:
            mc = MediaServerClient(kind, conf)
            info = mc.get("/System/Info") or {}
            names = [str(x["title"]) for x in ms_libraries(mc)]
            secs, missing = ms_resolve_sections(mc, conf) if plex_sections_conf(conf) else ([], [])
        except (Abort, RuntimeError) as e:
            print(f"{tag} NOT reachable: {redact(e)}")
            bad.append(f"{kind}: {redact(e)}")
            continue
        ver = info.get("Version") if isinstance(info, dict) else None
        print(f"{tag} reachable ({lbl} {ver or '?'}); movie/TV libraries: {', '.join(names) or 'none'}")
        if secs:
            print(f"{tag} {kind}.sections resolved: {', '.join(str(s['title']) for s in secs)}")
        elif not missing:
            print(f"{tag} {kind}.sections lists no library: media-addedat and Leaving Soon change nothing there")
        if missing:
            bad.append(f"{kind}.sections: {lbl} has no library {', '.join(repr(m) for m in missing)} (it has: "
                       f"{', '.join(names) or 'none'})")
        try:
            mc.user_id()
            print(f"{tag} user found" + (f" ({kind}.user)" if conf.get("user") else " (an administrator)"))
        except RuntimeError as e:
            print(f"{tag} user NOT found: {redact(e)}")
            bad.append(f"{kind}: {redact(e)}")
    return bad


def docker_socket_note(model):
    """the mover guard's mount (the host's /var/run) also holds Unraid's control sockets: docker.sock, emhttpd.socket
    (Unraid's management daemon, writable by every user) and others. Read-only doesn't stop a connect() on a socket:
    a root shell inside this container (docker exec) could drive Docker on the host, and any socket this tool's own
    user may write to, it could drive too. -> a note to print, or ''."""
    pid = (model.c.get("connection") or {}).get("mover_pid")
    if not pid:
        return ""
    run = os.path.dirname(str(pid))
    S = __import__("stat")
    socks, open_ = [], []
    try:
        names = sorted(os.listdir(run))
    except OSError:
        return ""
    for name in names:
        path = os.path.join(run, name)
        try:
            if not S.S_ISSOCK(os.stat(path).st_mode):
                continue
        except OSError:
            continue
        socks.append(name)
        if os.access(path, os.W_OK):
            open_.append(name)
    if not socks:
        return ""
    out = (f"{run} (the mover guard's mount) shows {len(socks)} host socket(s): {', '.join(socks[:8])}"
           + (", ..." if len(socks) > 8 else "") + ". A read-only mount doesn't stop a socket connect")
    if "docker.sock" in socks:
        out += ": a root shell in this container could control Docker on the host"
    out += ("; this tool's own user can open " + ", ".join(open_) + " (emhttpd.socket is Unraid's management daemon)"
            if "emhttpd.socket" in open_ else
            "; this tool's own user can open " + ", ".join(open_) if open_ else "; this tool's own user can't open any")
    return out + ". Remove the mount and skip the mover guard if you'd rather not: see docs/install.md, \"The /var/run mount\"."


def lib_app_name(model, n):
    """'Radarr' or 'Sonarr' for library n (its config's app), else None: the words then say 'Radarr/Sonarr'"""
    insts = (getattr(model, "c", None) or {}).get("instances")
    ic = insts.get(n) if isinstance(insts, dict) else None
    return {"radarr": "Radarr", "sonarr": "Sonarr"}.get(str(ic.get("app") or "").lower()) if isinstance(ic, dict) else None


def connect_key_refused(err):
    """connect's error for a library is a refused key (HTTP 401/403), not an app that's down or the wrong app on
    that port: the same reading connect_error_words says "refused the key" for"""
    t = str(err or "")
    return not re.search(r"answers as |answered, but not as", t) and \
        bool(re.search(r"\b(401|403)\b|unauthori[sz]ed|forbidden", t, re.I))


def connect_error_words(err, app=None):
    """why a library didn't answer, in words: a refused key (HTTP 401/403), the wrong app on that port (a 404 or an
    HTML page), or the transport error itself. The key is never in err (Client errors carry no key). app: "Radarr" or
    "Sonarr" when the caller knows the library's app (lib_app_name), so a refused key names where to copy it from"""
    t = str(err or "")
    if re.search(r"answers as |answered, but not as", t):
        return redact(t)[:160]
    if connect_key_refused(t):
        # conn_words' instruction (Test says the same), with the code the arr really sent
        code = re.search(r"\b(40[13])\b", t)
        who = app if app in ("Radarr", "Sonarr") else "Radarr/Sonarr"
        return (f"{who} refused the key (HTTP {code.group(1) if code else 401}): copy it again from {who} "
                f"({CONN_KEY_WHERE['radarr']}) and save it on Settings → Keys")
    gate = re.search(r"\bHTTP (?:Error )?(50[234])\b", t, re.I)
    if gate:                           # 169d: a proxy's own page, or the app's while it starts: the address is right (as conn_words)
        return f"the app is starting up, or a proxy in front of it can't reach it (HTTP {gate.group(1)}): wait a minute"
    if re.search(r"\bHTTP 404\b|<html|<title", t, re.I):
        m = re.search(r"<title>\s*([^<]{1,60})", t, re.I)
        return ("something else answers on that port" + (f" (its page title: {m.group(1).strip()})" if m else "") +
                ": check its address")
    return ("connection refused" if re.search(r"refused", t, re.I) else
            "timed out" if re.search(r"timed? ?out", t, re.I) else
            "name not found" if re.search(r"name or service not known|nodename nor servname|getaddrinfo|"
                                          r"Name does not resolve|Temporary failure in name resolution", t, re.I) else
            redact(t)[:160])


# conn_words: one vocabulary for a connection test that failed, the same for every app. Each sentence is "what
# happened. What to do. (the exact error)"; the exact error is redacted and never holds a key or a login.
CONN_LOGIN_KINDS = ("qbit", "transmission", "deluge", "rtorrent", "nzbget")
# where each app shows its key, for "Copy it again from Radarr (…)"
CONN_KEY_WHERE = {"radarr": "Settings → General → API Key", "sonarr": "Settings → General → API Key",
                  "prowlarr": "Settings → General → API Key", "lidarr": "Settings → General → API Key",
                  "tautulli": "Settings → Web Interface → API Key", "seerr": "Settings → General → API Key",
                  "bazarr": "Settings → General → Security → API Key",
                  "sab": "Config → General → Security → API Key", "jellyfin": "Dashboard → API Keys",
                  "emby": "Settings → Advanced → API Keys",
                  "plex": "its X-Plex-Token: Plex's support article \"Finding an authentication token\""}
_CONN_UNSET_RX = re.compile(r"\b([A-Z][A-Z0-9_]{1,63})\b(?: \([^)]{0,80}\))? is not set")
_CONN_WEBPAGE_RX = re.compile(r"got a web page|a login page or a reverse proxy|<html|<!doctype|<title|not its JSON API|"
                              r"proxy or login page", re.I)
_CONN_REDIRECT_RX = re.compile(r"redirected (?:to|from)", re.I)
_CONN_LOGIN_RX = re.compile(r"\blogin (?:was )?(?:refused|failed)|wrong (?:user|password)|session cookie", re.I)
_CONN_KEY_RX = re.compile(r"\bHTTP (?:Error )?40[13]\b|unauthori[sz]ed|forbidden|refused (?:the|this) key|"
                          r"api ?key (?:incorrect|required|invalid)|(?:wrong|invalid) api ?key", re.I)
_CONN_SESSION_RX = re.compile(r"refused the session id", re.I)
_CONN_URLLOGIN_RX = re.compile(r"the url holds a login", re.I)
_CONN_TIMEOUT_RX = re.compile(r"timed? ?out|\btimeout\b", re.I)
_CONN_DNS_RX = re.compile(r"name or service not known|nodename nor servname|getaddrinfo|Name does not resolve|"
                          r"Temporary failure in name resolution|no address associated with hostname|"
                          r"\[Errno -[23]\]|\[Errno 8\]", re.I)
_CONN_TLS_RX = re.compile(r"certificate[_ ]verify[_ ]failed|certificate has expired|self[- ]signed certificate|"
                          r"\[SSL[:\]]|wrong version number|tlsv1 alert|hostname mismatch", re.I)
_CONN_DOWN_RX = re.compile(r"connection refused|refused to connect|\[Errno 11[13]\]|no route to host|"
                           r"network is unreachable|connection reset|connection aborted|remote end closed|"
                           r"not reachable", re.I)
_CONN_CODE_RX = re.compile(r"\b(?:HTTP(?: Error)?|status) ([1-5]\d\d)\b", re.I)
_CONN_NOTJSON_RX = re.compile(r"expecting value|not (?:a )?JSON|not an XML-RPC answer|not a MediaContainer|"
                              r"did not answer with a JSON object|unterminated string|extra data", re.I)


class ConnWords(RuntimeError):
    """a connection test's failure already said in conn_words' shape: test-key prints it as it is"""


def _conn_detail(err):
    """the exact error for the brackets: redacted, urllib's wrapper off, one line, short"""
    t = redact(str(err or "")).strip()
    t = re.sub(r"<urlopen error (.*)>", r"\1", t, flags=re.S)
    t = re.sub(r"\s+", " ", t).strip()
    t = re.sub(r"\. A login page or a reverse proxy is answering: .*\Z", "", t)    # arrtool's own hint, said above
    if len(t) > 160:
        t = t[:160] + "…"
    return t + ")" * max(0, t.count("(") - t.count(")"))       # a cut never leaves a bracket open


def _conn_url(url):
    """an address for a sentence: redacted, never a login (user:password@ is dropped), short"""
    u = re.sub(r"(?i)^(https?://)[^/@\s]*@", r"\1", str(url or "").strip())
    return redact(u)[:120]


def conn_words(app_label, err, url=None, kind=None):
    """a failed connection test in words, the same sentence for every app: "plain sentence. What to do. (exact
    error)". app_label: the app's name ("Radarr", "qBittorrent"); kind: its block or app ("radarr", "qbit"), for
    where its key is shown and whether it logs in with a user and password; url: the address tested (shown without
    a login). A failure no class knows says so and keeps the exact error: never a made-up cause."""
    app = str(app_label or "the app")
    t = str(err or "")
    d = _conn_detail(t)
    tail = f" ({d})" if d else ""
    u = _conn_url(url)
    at = f" at {u}" if u else ""
    login = kind in CONN_LOGIN_KINDS
    own = f"{app}'s own address (http://host:port, plus its URL Base if it has one)"
    unset = _CONN_UNSET_RX.search(t)
    if unset:
        if login:
            return f"No login for {app} is saved yet. Save its user name and password on Settings → Keys.{tail}"
        return f"No key for {app} is saved yet. Paste it on Settings → Keys.{tail}"
    if _CONN_URLLOGIN_RX.search(t):
        return (f"The address for {app} holds a user name and password, and Optimizearr never sends a login that "
                f"way. Save the address without them, and the login on its card's user and password variables.{tail}")
    if _CONN_REDIRECT_RX.search(t) and not re.search(r"got a web page", t, re.I):
        return (f"{u or 'The address'} sent the request on to another address, so it isn't {app}'s own. "
                f"Use {own}.{tail}")
    title = re.search(r"<title>\s*([^<]{1,60})", t, re.I)
    if title and re.search(r"\bHTTP (?:Error )?404\b", t):
        # another app's page on that port: its title says which (it answered, so "not reachable" would hide it)
        return (f"Something else answers{at}: its page is titled \"{title.group(1).strip()}\", not {app}. Check the "
                f"port.{tail}")
    if _CONN_WEBPAGE_RX.search(t):
        return (f"A web page answered{at}, not {app}'s API: a login page or a reverse proxy is in front. "
                f"Use {own}.{tail}")
    if _CONN_SESSION_RX.search(t):
        return (f"{app} kept asking for a new session id: a proxy in front may be dropping its "
                f"X-Transmission-Session-Id header. Use {own}.{tail}")
    if _CONN_LOGIN_RX.search(t) or (login and _CONN_KEY_RX.search(t)):
        ban = (" If they are right, qBittorrent may have banned this address after failed logins: restart it or "
               "wait an hour." if kind == "qbit" and re.search(r"\b403\b", t) else "")
        return f"{app} refused the user name or password. Check both, then save them on Settings → Keys.{ban}{tail}"
    if _CONN_KEY_RX.search(t):
        where = CONN_KEY_WHERE.get(str(kind or "").lower())
        return (f"{app} refused the key. Copy it again from {app}" + (f" ({where})" if where else "") +
                f" and save it on Settings → Keys.{tail}")
    gw = _CONN_CODE_RX.search(t)
    if _CONN_TIMEOUT_RX.search(t) and not (gw and gw.group(1) in ("502", "503", "504")):
        # (a proxy's "HTTP 504 Gateway Timeout" is said below with the other gateway codes)
        return f"{app} didn't answer in time{at}. It may be busy, or the address may be wrong.{tail}"
    if _CONN_DNS_RX.search(t):
        here = "this container" if os.path.exists("/.dockerenv") else "this machine"
        return (f"The host name{' in ' + u if u else ''} wasn't found from {here}. Use the server's LAN address (an "
                f"IP such as 192.168.1.10, with {app}'s port), or put both on the same Docker network.{tail}")
    if _CONN_TLS_RX.search(t):
        return (f"{app}'s https certificate wasn't accepted{at}. Use the plain http:// LAN address, or fix the "
                f"certificate.{tail}")
    if _CONN_DOWN_RX.search(t):
        return f"Nothing answered{at}. Is {app} running, and is the port right?{tail}"
    code = _CONN_CODE_RX.search(t)
    c = int(code.group(1)) if code else 0
    if c == 404:
        return f"Something answered{at}, but not {app}'s API. Check the port and the URL Base.{tail}"
    if c in (502, 503, 504):
        return (f"{app} is starting up, or a proxy in front of it can't reach it. Wait a minute and test "
                f"again.{tail}")
    if c >= 500:
        return f"{app} answered with an error of its own. Look at {app}'s log, then test again.{tail}"
    if 400 <= c < 500:
        return f"{app} refused the test's request. Its own words are in the brackets.{tail}"
    if _CONN_NOTJSON_RX.search(t):
        return (f"{app} answered{at}, but not with what its API sends: a proxy may be in front, or the answer was "
                f"cut short. Use {own} and test again.{tail}")
    return (f"{app} didn't pass the test, for a reason Optimizearr doesn't recognize. The exact error is in the "
            f"brackets.{tail}")


def version_words(app, ver, status=None, allowed=()):
    """what Test, Apps and the Libraries row say about an app's version up front -> (sentence or None, the config
    key or None). An untested major, HolyArrs and the read-only apps are said before any write is refused (the
    version gate itself, version_gate, is unchanged and still decides)."""
    app = str(app or "").lower()
    name = app.capitalize() if app else "It"
    if is_holyarrs(status):
        return (f"This is HolyArrs, not {name}. Optimizearr can read it but never changes anything in it, and no "
                "setting changes that.", None)
    if app in READ_ONLY_APPS or app == "lidarr":
        return (f"{name} is shown on Apps only: Optimizearr reads its health and version and never changes it.", None)
    if app not in TESTED_MAJOR:
        return None, None
    try:
        major = int(str(ver or "").split(".")[0])
    except ValueError:
        return (f"{name} didn't report a version, so Optimizearr only reads it. Check that the address is {name} "
                "itself.", None)
    if major <= TESTED_MAJOR[app] or f"{app} {major}" in set(allowed or ()):
        return None, None
    what = "this library" if app in ("radarr", "sonarr") else name
    if not ALLOW_VERSION_RX.match(f"{app} {major}"):
        # the config can't list it (Prowlarr): an Optimizearr update tested with it is the only way
        return (f"Optimizearr was tested with {name} {TESTED_MAJOR[app]}, so it reads {what} but changes nothing in "
                f"it until an Optimizearr update is tested with {name} {major}.", None)
    return (f"Optimizearr was tested with {name} {TESTED_MAJOR[app]}, so it reads {what} but changes nothing in it "
            f"until you allow it: add \"{app} {major}\" to the list of allowed versions.",
            "decisions.allow_untested_arr_versions")


def unreachable_hint(model, n):
    """doctor's line for a library that didn't answer: where it looked, why, and from where to check it"""
    url = (getattr(model, "connect_urls", {}) or {}).get(n)
    err = str((getattr(model, "connect_errors", {}) or {}).get(n) or "")
    why = connect_error_words(err, lib_app_name(model, n)) if err else ""
    where = " (in Docker, from inside the container: a container name only resolves on a shared Docker network)" \
        if os.path.exists("/.dockerenv") else ""
    if err == APPDATA_GONE_WORDS:
        return f"{n}: configured but {APPDATA_GONE_WORDS}"
    if why.startswith(("Radarr/Sonarr refused", "Radarr refused", "Sonarr refused", "answers as", "answered, but", "something else answers")):
        return f"{n}: configured but not read" + (f" at {url}" if url else "") + f": {why}"
    return (f"{n}: configured but not reachable" + (f" at {url}" if url else "") + (f" ({why})" if why else "") +
            f". Check the url and that the app is running, from this machine{where}")


def doctor_state_dir(model):
    """the state folder must be writable: every command writes logs, plans or journals there"""
    d = model.state_dir
    try:
        os.makedirs(d, exist_ok=True)
        probe = os.path.join(d, f".doctor-{os.getpid()}")
        with open(probe, "w") as fh:
            fh.write("ok")
        os.remove(probe)
        print(f"  state   {d} writable")
        return []
    except OSError as e:
        print(f"  state   {d} NOT WRITABLE ({e.strerror or e})")
        return [f"state_dir {d} is not writable ({e.strerror or e}): {permission_hint()}"]


def permission_hint():
    uid = os.getuid() if hasattr(os, "getuid") else "?"
    gid = os.getgid() if hasattr(os, "getgid") else "?"
    return (f"this tool runs as uid {uid}, gid {gid}; give that user the folder (in Docker, set PUID/PGID to the "
            f"folder's owner, or chown -R {uid}:{gid} the config folder on the host)")


def cmd_doctor(model, args):
    banner(model, "doctor")
    bad = []
    print(f"  python  {sys.version.split()[0]}")
    if old_python(sys.version_info):       # arrtool.py refuses at start already: doctor never says OK on one either
        bad.append(old_python(sys.version_info))
    for n, cfg in model.c["instances"].items():
        print(f"  config  {n:30} {cfg['app']:7} {cfg['mode']}")
    for blk in sorted(LIST_OK_SECTIONS):          # Bazarr, SABnzbd, NZBGet: each server, by its name (config only)
        confs = block_confs(model, blk)
        for conf in confs:
            print(f"  app     {server_label(blk, conf, len(confs) > 1):30} {redact(without_url_logins(str(conf.get('url') or 'no url')))[:80]}")
    page_security_note(model)
    bad += doctor_plex(model)
    bad += doctor_media_servers(model)
    method = model.c.get("connection", {}).get("method")
    mounts = {"cache": "connection.cache_pool (e.g. -v /mnt/cache:/host/cache:ro)",
              "mover": "connection.mover_pid (e.g. -v /var/run:/host/run:ro)",
              "parity": "connection.mdstat (/proc/mdstat)"}
    mounts["disk"] = "sweep.disk_guards (a path this tool can see)"
    sock = docker_socket_note(model)
    if sock:
        print(f"  note    {sock}")
    static_said = False
    for g in host_guards(model, dict({"max_cache_pct": 75}, **(model.c.get("sweep") or {}))):
        if g["state"] == "n/a":
            print(f"  guard   {g['guard']:8} not applicable ({g['detail']})")
            if g["detail"].startswith("static connection"):
                static_said = True
        elif g["detail"].startswith("cannot"):
            print(f"  guard   {g['guard']:8} MISSING: {g['detail']}")
            if g["guard"] == "cache" and method == "ssh-discovery":
                pools = ssh_run(model, "df -P | awk '$6 ~ \"^/mnt/[^/]+$\" && $6 !~ "
                                       "\"^/mnt/(user0?|disk[0-9]+|disks|remotes|addons|rootshare)$\" "
                                       "{print $6, $5}'") or ""
                pools = [ln.rsplit(None, 1) for ln in pools.splitlines() if len(ln.split()) >= 2]
                if pools:
                    pick = next((p for p, _ in pools if "download" in p), None)
                    print("          pools on the server: " + ", ".join(f"{p} ({u} used)" for p, u in pools))
                    print("          set sweep.cache_pool to the one your downloads land on"
                          + (f", likely {pick}" if pick else ""))
            if method == "local" or g["guard"] == "disk":
                bad.append(f"{g['guard']} guard cannot be evaluated; the sweep would wait forever. "
                           f"Check {mounts.get(g['guard'], g['guard'])}" +
                           (f", or, if this server has no {g['guard'] if g['guard'] != 'parity' else 'Unraid parity'}"
                            f", add \"{g['guard']}\" to sweep.skip_guards" if g["guard"] in HOST_GUARDS else ""))
        else:
            print(f"  guard   {g['guard']:8} working ({g['detail']}{', sweep would wait' if g['state'] == 'wait' else ''})")
    if static_said:
        print("  note    the cache, mover and parity checks need the local or ssh-discovery connection; "
              "a free-space floor works with any connection (sweep.disk_guards in the config)")
    bg = cloudflare_check(model, dict(model.c.get("sweep") or {}))
    if bg is None:
        print("  cloudflare  not configured (cloudflare.proxy or url): the sweep does not check Cloudflare backoffs")
    elif bg["summary"]:
        s = bg["summary"]
        hr = "n/a" if s["hit_rate"] is None else f"{s['hit_rate'] * 100:.1f}%"
        print(f"  cloudflare  cache {s['version'] or '?'}: hit rate {hr}, {len(s['backoff'])} site(s) backing off, "
              f"{s['counters']['solve_failures']} failed solve(s){', sweep would wait' if bg['state'] == 'wait' else ''}")
    elif bg["state"] == "n/a":
        print(f"  cloudflare  guard off ({bg['detail']})")
    else:
        print(f"  cloudflare  {'MISSING' if bg['state'] == 'wait' else 'warning'}: {bg['detail']}")
        if bg["state"] == "wait":
            bad.append("cloudflare guard cannot be evaluated; the sweep would wait forever. Check cloudflare.url (or set "
                       "cloudflare.fail_closed false)")
    bad += doctor_state_dir(model)
    try:
        model.probe_waits = []           # doctor checks the urls: a refused one says so at once
        clients = connect(model, need_all_listed=True)
    except Abort as e:
        bad.append(str(e))
        clients = {}
    for n, (cli, app, ver) in clients.items():
        tag = ("PROTECTED (Read only; renames allowed)" if model.rename_ok(n) else "PROTECTED (Read only)") \
            if model.protected(n) else model.inst(n)["mode"]
        print(f"  live    {n:30} {app:7} v{ver:12} {tag}")
        if app == "sonarr" and str(ver).startswith("5") and model.dec.get("season_pack_release_types") == [3]:
            bad.append(f"{n} is Sonarr v5: set decisions.season_pack_release_types to [3, 4]")
        if app == "sonarr" and re.match(r"[0-4]\.", str(ver)) and 4 in (model.dec.get("season_pack_release_types")
                                                                         or []):
            print(f"          note: {n} is Sonarr {ver}, which has no release type 4 (multi-season pack): its "
                  "formats are built with the other season_pack_release_types")
        wb, bp = version_gate(model, app, ver, getattr(cli, "status_ident", None))
        if wb == HOLYARRS_MSG and model.protected(n):
            print(f"          note: {wb}")
        elif wb and not model.protected(n):
            print(f"          WARNING: {wb}")
            bad.append(f"{n}: {wb}")
        for why in bp.values():
            print(f"          note: {why}")
        mi = mediainfo_off(cli)
        if mi:
            print(f"          WARNING: {mi}")
        if scores_renamed_name(app, ver) and not model.protected(n):
            try:
                rows, checked = rename_score_rows(cli, app)
            except Exception as e:
                print(f"  naming  {n:30} not checked ({str(e)[:100]})")
            else:
                if rows:
                    lost = collections.Counter(x for r in rows for x in r["lost"])
                    print(f"  naming  {n:30} WARNING: {len(rows)} of {checked} recent file(s) score lower under their "
                          f"renamed name, which {app.capitalize()} {str(ver).split('.')[0]} scores imports by. Lost: "
                          + ", ".join(f"{k} ({c})" for k, c in lost.most_common(6)))
                    print(f"          e.g. {rows[0]['scene']} {rows[0]['scene_score']} -> {rows[0]['renamed']} "
                          f"{rows[0]['renamed_score']}. Add the token these formats match to the naming format "
                          "(rename-plan shows the effect), or accept it for bonus formats.")
                else:
                    print(f"  naming  {n:30} ok: {checked} recent file(s) score the same under their renamed name")
        if app in ("radarr", "sonarr"):
            # 1.0.8: a profile group of several resolutions (720p and 1080p as one): a warning, never a write
            sp = (model.inst(n) or {}).get("score_profiles")
            qps = _safe_get(cli, "/qualityprofile", []) or []
            for w in profile_resolution_warnings(app, qps, [x for x in sp if isinstance(x, str)]
                                                 if isinstance(sp, list) else None) + \
                    remux_first_warnings(model.inst(n), app, qps):
                print(f"  profile {n:30} WARNING: {w}")
    bad += [unreachable_hint(model, n) for n in getattr(model, "unreachable", [])]
    ro_down = list(getattr(model, "unreachable_ro", None) or [])
    for n in ro_down:
        print(f"  WARNING {unreachable_hint(model, n)}")
    if ro_down and not clients and not getattr(model, "unreachable", None):
        # every library is Read only on a fresh install: none answering is not "DOCTOR OK"
        bad.append("no library answered: " + ", ".join(ro_down) + ". Nothing can be read until one does (the lines "
                   "above say why)")
    doctor_unpackerr(model)
    doctor_cross_seed(model, clients)
    unlisted = [n for n in clients if model.inst(n) is None]
    if unlisted:
        print(f"  note: not in config, treated as protected: {', '.join(unlisted)}")
    if method in ("local", "ssh-discovery"):
        # Lidarr, Readarr, Whisparr: shown, never written, never a reason for doctor to fail
        try:
            others = other_arrs(model, discover(model))
        except (Abort, Exception) as e:
            others = {}
            print(f"  note: Lidarr/Readarr/Whisparr not looked for: {redact(str(e))[:100]}")
        for n, r in others.items():
            errs = sum(1 for h in r["health"] if h.get("type") == "error")
            print(f"  live    {n:30} {r['app']:7} v{str(r.get('version') or '?'):12} ONLY READ (health: {errs} "
                  f"error(s); {len(r['findings'])} finding(s), see fleet)")
    # invariants of the desired state on top of each live instance
    lives = {}
    for n, (cli, app, ver) in clients.items():
        if model.protected(n):
            continue
        try:
            live = read_live(cli, app)
            lives[n] = live
            ops, R = plan_instance(model, n, app, live)
            if ops.get("unproven"):
                print(f"  plan    {unproven_words(n, ops, False)}")
                if ops["unproven"].get("profiles"):          # as before 1.2.8: a config that doesn't fit the app
                    bad.append(unproven_words(n, ops, False))
                continue
            cfs2, prof2, qd2 = simulate(model, n, app, live, ops, R)
            f = invariants(model, n, R, cfs2, prof2, live.get("qdefs"), qd2, ops, profiles_before=live["profiles"])
            f = held_invariant_filter(model, n, R, live, ops, f)
            if f:
                bad += f
            # 1.3.0 (U9-6): between the two parts a plan holds nothing yet, and part 2's changes are still to come
            left = "part 2 not planned yet: plan and Apply" if not count_ops(ops) and \
                (ops.get("rollout") or {}).get("stage") == "P1" and rollout_words(ops) else \
                f"{count_ops(ops)} change(s) pending{rollout_words(ops)}"
            print(f"  plan    {n:30} {left}; desired-state invariants "
                  f"{'FAIL' if f else 'ok'}")
            # 1.1.0 (decision 4b): own formats past the room, formats only in the arr among them: a warning only
            own_room_count(model, n, R, ops)
            for w in own_room_warnings(n, ops.get("own_room")):
                print(f"  room    WARNING: {w}")
            for w in own_room_notes(n, ops.get("own_room")):
                print(f"  room    note: {w}")
            for w in (x265_blocked_words(r, app) for r in ops.get("foreign_scored") or []):
                if w:
                    print(f"  x265    WARNING: {n}: {w}")
            live_f = invariants(model, n, R, live["cfs"], live["profiles"])
            if live_f:
                print(f"  drift   {n:30} live state breaks {len(live_f)} invariant(s) (run plan/apply): {live_f[0]}")
        except Abort as e:
            bad.append(f"{n}: {e}")
    # 1.1.1: the config review (your config against this version): said, never a reason for doctor to fail
    try:
        found = config_review_save(model, clients, lives)
    except Exception as e:                     # noqa: BLE001  the review only reads; doctor's own verdict stands
        found = None
        print(f"  review  not worked out: {redact(str(e))[:160]}")
    if found is not None:
        print("")
        for ln in config_review_lines(found, full=bool(getattr(args, "config_review", False))):
            print(ln)
    if bad:
        print("\nDOCTOR FAILED:")
        for b in bad:
            print("  - " + b)
        return 1
    print("\nDOCTOR OK")
    return 0


def shown_command(args, *words):
    """U9-2: a command this one prints for the next step, with the --config, --overlay, --data, --rank-moves and --secrets it
    was given itself: without them the next one would read other files"""
    f = [x for k in ("config", "overlay", "data", "rank_moves", "secrets") if isinstance(getattr(args, k, None), str) and getattr(args, k)
         for x in ("--" + k.replace("_", "-"), getattr(args, k))]
    return " ".join(shlex.quote(str(x)) for x in ["python3", os.path.basename(TOOL_PATH), *f, *words])


def unlisted_ids(args):
    """1.3.0 (opt-1000 g): plan --unlisted LIB=ID,ID: the titles the page has staged to take off a library's lists as deleted
    there -> {library: {TMDB / TVDB id}}. The plan file then says which of them the library has again ("back")"""
    out = {}
    for x in getattr(args, "unlisted", None) or ():
        m = re.fullmatch(r"([A-Za-z0-9_][A-Za-z0-9_.-]{0,100})=([1-9]\d{0,9}(?:,[1-9]\d{0,9})*)", x)
        if not m:
            die("--unlisted: LIB=ID,ID")
        out.setdefault(m.group(1), set()).update(map(int, m.group(2).split(",")))
    return out


def cmd_plan(model, args):
    off = unlisted_ids(args)
    banner(model, "plan")
    clients = connect(model, args.only, need_all_listed=not args.only)
    plan = {"made": now().isoformat(), "tool": model.tool_info(), "desired_hash": desired_hash(model),
            "parts": desired_parts(model), "instances": {}}
    fails, total = [], 0
    all_profiles, dem_rows = {}, {}
    unlisted = sorted(n for n in clients if model.inst(n) is None)
    if unlisted:     # found by discovery but not in the config: protected, and with no desired state to plan
        print("  note: not in config, treated as protected and not planned: " + ", ".join(unlisted))
    x264_loss = x264_text_losses(model) if model.decision("require_x264_text") else {}
    for n, (cli, app, ver) in clients.items():
        if n in unlisted:
            continue
        live = read_live(cli, app)
        all_profiles[n] = live["profiles"]
        ops, R = plan_instance(model, n, app, live, rollout_check=rollout_gate(model, n, cli, app, live))
        if x264_loss.get(n):
            ops["notes"].append(f"Require x264 in the name is on: {x264_loss[n]} x264 file(s) in the last audit have "
                                "no x264, h264 or AVC in their name and lose their x264 rank (Naming fix renames "
                                "them)")
        if not model.protected(n):
            ops["unmonitor"], ls_notes = leaving_soon_unmonitor(model, n, app, live)
            for x in ls_notes:
                print(f"  note: {x}")
        print(describe(ops))
        if model.protected(n):
            continue
        if ops.get("unproven"):
            plan["instances"][n] = {"fingerprint": fingerprint(live), "ops": ops}
            continue
        mem = simulate_state(model, n, app, live, ops, R)
        cfs2, prof2, qd2 = mem.cfs, mem.profiles, mem.qdefs
        f = invariants(model, n, R, cfs2, prof2, live.get("qdefs"), qd2, ops, profiles_before=live["profiles"])
        f += resource_invariants(n, R, read_live(mem, app, with_items=False))
        fails += held_invariant_filter(model, n, R, live, ops, f)
        total += count_ops(ops)
        # 1.2.7: the ids of the titles this plan moves, on their own: apply calls a move late only when its title isn't here
        plan["instances"][n] = {"fingerprint": fingerprint(live), "ops": ops, "moved": [m["id"] for m in ops["moves"]]}
        if n in off:                           # beside the ops: apply works those out again, without this argument
            ids = {it.get(OVERLAY_ID_KEY.get(app, "tvdbId")) for it in live.get("items") or [] if isinstance(it, dict)}
            back = plan["instances"][n]["back"] = sorted(off[n] & ids)
            if back:
                print(f"  note: in {n} again: {plural_n(len(back), 'title')} staged to come off the lists as deleted. The page "
                      "leaves what is back on the lists and plans again")
        wait = setup_waiting(model, n, R, live, ops)
        if wait:                               # 1.2.3: never fully applied: Changes and To fix read it (first_day)
            plan["instances"][n]["setup"] = wait
        dem_rows[n] = (app, live, ops, R, cfs2, prof2)
    if fails:
        print("\nINVARIANTS FAIL on the planned state (nothing written; fix data/config first):")
        for f in fails:
            print("  - " + f)
        return 1
    down = [] if args.only else list(getattr(model, "unreachable", None) or [])
    if not down and not args.only and not plan["instances"] and not clients and \
            getattr(model, "unreachable_ro", None):
        down = list(model.unreachable_ro)       # nothing at all was read: not "0 changes planned"
    for n in [] if args.only else (getattr(model, "unreachable_ro", None) or []):
        if n not in down:
            print(f"  note: {n} (Read only) not read: " + connect_error_words(
                (getattr(model, "connect_errors", None) or {}).get(n) or "not reachable", lib_app_name(model, n)))
    if down and not plan["instances"]:
        # nothing was compared: "0 change(s) planned" would read as "nothing to change", so no plan file is written
        errs = getattr(model, "connect_errors", None) or {}
        die("plan: no library could be read (" + ", ".join(n + (f": {connect_error_words(errs[n], lib_app_name(model, n))}" if errs.get(n) else "")
                                                        for n in down) +
            "): nothing was compared, so this is not a plan. Fix the address or key on Apps, then run plan again.")
    # a configured library that couldn't be read can't say whether it scores a format by that name: every delete then
    # needs --confirm-deletes, as one still scored would
    unread = [] if args.only else sorted(set(getattr(model, "unreachable", None) or []) | {
        n for n in (getattr(model, "connect_errors", None) or {}) if n in model.c["instances"]})
    plan["scored_deletes"] = scored_deletes(plan, all_profiles, unread)
    if down:                           # 168e: apply names them; without the key, every library was read
        plan["unread"] = sorted(down)
    print(describe_deletes(plan, len(all_profiles)))
    # 1.1.1 A1: the files on disk this plan would demote into upgrade targets (or that the check couldn't see)
    snap, snap_err = demotion_snapshot(model) if any(demotion_ops(r[2]) for r in dem_rows.values()) else (None, "")
    plan["demotions"] = demotions_report(model, dem_rows, snap, snap_err, effect=True)
    snap = dem_rows = None
    print(describe_demotions(plan["demotions"]))
    path = state_path(model, f"plan-{now():%Y%m%d-%H%M%S}.json")
    write_json_atomic(path, plan, indent=1, default=str)
    flag = (["--confirm-deletes"] if plan["scored_deletes"] else []) + \
        (["--confirm-demotions"] if plan["demotions"]["needed"] else [])
    print(f"\n{total} change(s) planned; invariants ok on the planned state.\nplan file: {path}\n" +
          (f"apply with:  {shown_command(args, 'apply', path, *flag)}" if total else
           "nothing to apply" + (": see above why" if any(i["ops"].get("unproven") for i in plan["instances"].values()) else
                                 ": every library already matches" if not down and not any(
               (((i.get("ops") or {}).get("rollout") or {}).get("held")) for i in plan["instances"].values()) else
               ": every library this plan could change now already matches")))
    return 0


def scored_deletes(plan, all_profiles, unread=()):
    """planned format deletes whose format still carries a non-zero score in some profile: in its own instance (by
    id) or in any other instance read for this plan, protected ones included (by name). An "unused" delete
    of a hand-made format you score elsewhere, or a retired one still scored, needs an explicit --confirm-deletes."""
    out = []
    for n, inst in plan["instances"].items():
        for c in inst["ops"]["cf_delete"]:
            where = []
            for m, profs in all_profiles.items():
                for p in profs or []:
                    for fi in p.get("formatItems") or []:
                        same = fi.get("format") == c["id"] if m == n else fi.get("name") == c["name"]
                        if same and fi.get("score"):
                            where.append(f"{m} '{p['name']}' {fi['score']:+d}")
            if unread:
                where.append(f"unknown: not reachable, not checked: {', '.join(unread)}")
            if where:
                out.append({"instance": n, "id": c["id"], "name": c["name"], "why": c["why"], "scored": where})
    return out


def describe_deletes(plan, n_read):
    rows = [(n, c) for n, inst in plan["instances"].items() for c in inst["ops"]["cf_delete"]]
    if not rows:
        return "\nFORMAT DELETES: none"
    scored = {(d["instance"], d["id"]): d["scored"] for d in plan.get("scored_deletes") or []}
    L = [f"\n{'=' * 22} FORMAT DELETES: read every line before applying {'=' * 22}"]
    for n, c in rows:
        w = scored.get((n, c["id"]))
        L.append(f"  {'!!' if w else '  '} {n:30} '{c['name']}'  ({c['why']})" +
                 (f"\n        still scored: {'; '.join(w[:4])}{' ...' if len(w) > 4 else ''}" if w else ""))
    L.append(f"  {len(rows)} format(s) will be deleted (score use checked across {n_read} instance(s) read for "
             f"this plan).")
    if scored:
        # 1.1.3 (U4-03): "give it a score and re-plan" never helped: these carry one already
        L.append(f"  {len(scored)} of them (!!) still carry a non-zero score somewhere. Two ways on: apply with "
                 "--confirm-deletes on the command line if that is intended, or keep the format: Keep mine separate on "
                 "Changes to apply (or name it in that library's keep_formats), then plan again.")
    return "\n".join(L)


# ================================================================= FILES DEMOTED (1.1.1, A1)
# plan scores every file the last audit saw under today's live formats and scores and under the planned ones. A file
# whose score drops so that it becomes an upgrade target is listed; apply refuses such a plan without
# --confirm-demotions. No snapshot (or a library missing from it): the check couldn't run, and apply needs the same
# flag (fail closed). Only reads: the snapshot and what plan already read.
DEMOTION_EXAMPLES = 5            # examples shown per cause and library
DEMOTION_CAUSES = ("format changed", "group moved", "score override", "title moved", "score changed",
                   "until score raised")
DEMOTION_SCORE_OPS = ("cf_create", "cf_update", "cf_delete", "profile_create", "profile_update", "profile_delete",
                      "moves")


def demotion_ops(ops):
    """the plan changes something a file's score or its profile's until score depends on"""
    return any((ops or {}).get(k) for k in DEMOTION_SCORE_OPS)


def demotion_snapshot(model):
    """-> (the audit's file snapshot, "") or (None, why the check can't run)"""
    try:
        snap = read_snapshot(model.state_dir, "snapshot-files.json.gz")
    except SNAPSHOT_READ_ERRORS as e:
        return None, f"the audit snapshot can't be read ({redact(str(e))[:80]}): run audit, then plan again"
    if not isinstance(snap, dict) or not isinstance(snap.get("instances"), dict):
        return None, "no audit yet, so no list of files on disk: run audit, then plan again"
    return snap, ""


def _demotion_ctx(f):
    """a snapshot file as the arr scores a file on disk (evaluate's file case), parsed once for every format"""
    name = str(f.get("name") or "")
    fn = stored_file_name(f)
    ctx = _parse_ctx(name) if fn else _parse_ctx(release_title(name))
    if fn:
        ctx["filename"] = str(fn)
    size = f.get("size") if isinstance(f.get("size"), (int, float)) and not isinstance(f.get("size"), bool) else 0
    res = f.get("res") if isinstance(f.get("res"), int) and not isinstance(f.get("res"), bool) else 1080
    ctx.update(group=str(f.get("group") or ""), size_gib=size / 1024 ** 3, release_type=1, resolution=res or 1080)
    # the source as the arr scores a file on disk: its stored quality's source (the file marker check's own map), not
    # what the scene or file name says (a WEBDL file with a WEBRip scene name, a cut-off name). The name's guess stays
    # when the audit saw no source
    src = _QUALITY_SOURCE.get(str(f.get("src") or "").lower())
    if src:
        ctx["source"] = src
        if str(f.get("src") or "").lower() == "blurayraw" or f.get("remux"):
            ctx["modifier"] = 5
    return ctx


def _demotion_label(ids, scores, names):
    """the formats that give a file its points in one profile, highest first (two at most). A total under 0: the
    format that pulls it down, since that one says why (1.1.3, CHG-3): "LQ, blocked (-10,000)" """
    if sum(scores.get(i, 0) for i in ids) < 0:
        s, nm = min((scores.get(i, 0), str(names.get(i, "?"))) for i in ids)
        return f"{nm}, blocked ({s:,})" if s <= BLOCK_SCORE else f"{nm} ({s:,})"
    got = sorted(((scores.get(i, 0), names.get(i, "?")) for i in ids if scores.get(i)), key=lambda x: (-x[0], x[1]))
    return " + ".join(nm for _, nm in got[:2]) or "(no score)"


def _override_formats(model, n, R):
    """the format names whose score this library's score_overrides or rank_places (1.1.1) set (their score without
    them differs)"""
    cfg = model.inst(n) or {}
    if not cfg.get("score_overrides") and not rank_places_of(cfg):
        return set()
    m2 = copy.copy(model)
    m2.c = copy.deepcopy(model.c)
    m2.c["instances"][n].pop("score_overrides", None)
    m2.c["instances"][n].pop("rank_places", None)
    m2._lib_d = {}
    try:
        R0 = Builder(m2, n).build()
    except Exception:                  # can't tell which: every scored format counts as an override
        return set(R.get("scores") or {})
    return {k for k, v in (R.get("scores") or {}).items() if (R0.get("scores") or {}).get(k) != v}


# the upgrade search's guards that hold a file whatever its new score: how it was picked, or that it scores lower than
# when it was grabbed (a demotion only widens that). The others (its until score, a block, a compact group) can change
# 1.2.9: nor does the owner's hold of HDR or lossless sound ask for a score
DEMOTION_HOLDS = ("handpicked", "drift", "hdr", "lossless")


def demotion_holds(model):
    """1.1.3 (CHG-3), read-only: {(library, title id, season or ""): (guard, file names or None)} for what the last
    upgrade-search plan (sweep-preview.json) held by a guard that is on now and doesn't depend on the new score. That
    plan never looks at how a file at its until score was picked, so with the hand-picked guard on, None holds what
    does: {"prov": {library: (the stored grab history's index, read to)}, "looked": the keys the plan did look at}"""
    try:
        with open(state_path(model, SWEEP_PREVIEW_FILE), encoding="utf-8") as fh:
            rows = json.load(fh).get("rows")
    except (OSError, ValueError, AttributeError):
        rows = []
    sw = model.c.get("sweep") if isinstance(model.c.get("sweep"), dict) else {}
    on = sweep_guards_on(sw)
    out = {}
    if on.get("handpicked"):
        out[None] = {"looked": set(), "allowed": set(), "prov": {
            n: (provenance_index(c), _iso_ts(c.get("read_to")) or 0) for n, c in load_provenance(model).items()
            if isinstance(c, dict)}}
    for r in rows if isinstance(rows, list) else ():
        if not isinstance(r, dict):
            continue
        key = (r.get("instance"), r.get("id"), r.get("season") if isinstance(r.get("season"), int) else "")
        if r.get("allowed"):
            if None in out:
                out[None]["allowed"].add(key)
            continue
        gs = {h[0] for h in r.get("holds") or () if isinstance(h, list) and h and isinstance(h[0], str)}
        g = next((x for x in DEMOTION_HOLDS if x in gs and (on.get(x) or (sw.get(f"hold_{x}") or {}).get(r.get("instance")) is True)), None)
        if g:
            names = r.get("files_names") if isinstance(r.get("files_names"), list) else []
            out[key] = (
                g, {str(x) for x in names} if names and r.get("files_n") == len(names) else None)
        if None in out and "until" not in gs:
            out[None]["looked"].add(key)
    return out


def demotion_pick(holds, n, f):
    """how one file of the audit's list was picked, by the stored grab history: True (by hand), False, or None (not
    known: the audit is from before 1.1.3, or that history wasn't read since the file came)"""
    prov = ((holds or {}).get(None) or {}).get("prov") or {}
    added = _iso_ts(f.get("added"))
    if n not in prov or not added:
        return None
    p = file_provenance(prov[n][0], f.get("item"), {"id": f.get("fid"), "dateAdded": f["added"]})
    return p[2] in HANDPICKED_SOURCES if p else None if added > prov[n][1] else False


def demotion_unread(holds, n, f):
    """may a hand-picked file be among those not said to be held? True for one neither the last upgrade-search plan nor
    the stored grab history can tell of, with the hand-picked guard on"""
    more = (holds or {}).get(None)
    key = (n, f.get("item"), f.get("season") if isinstance(f.get("season"), int) else "")
    return bool(more) and key not in more["looked"] and key not in more["allowed"] and \
        demotion_hold(holds, n, f) is None and demotion_pick(holds, n, f) is None


def demotion_hold(holds, n, f):
    """the guard that holds one file of the audit's list (demotion_holds), else None. The list names the held files
    when they are few: another file in their place isn't held"""
    se = f.get("season") if isinstance(f.get("season"), int) else ""
    got = (holds or {}).get((n, f.get("item"), se))
    if got and (got[1] is None or str(f.get("file") or "")[:200] in got[1]):
        return got[0]
    more = (holds or {}).get(None)
    return "handpicked" if more and (n, f.get("item"), se) not in more["allowed"] and demotion_pick(holds, n, f) else None


def demotion_drift(model):
    """1.1.5, read-only: will the score-drift guard hold a demoted file once the plan is applied? -> a function (library,
    app, R, a file of the audit's list, its score after the plan, that profile's name, the names of the formats that
    match it, {format: points} the plan sets to 0 there) -> bool, by the guard's own rule
    (drift_score) and the stored grab history. False, so the file is still warned about, when the guard is off, the
    owner allowed an upgrade over it, or its import isn't known"""
    if not sweep_guards_on(model.c.get("sweep") if isinstance(model.c.get("sweep"), dict) else {})["drift"]:
        return lambda *_: False
    kept, libs = {}, {}

    def held(n, app, R, f, score, pname, names=(), zeroing=None, pid=None):
        if not f.get("added"):
            return False
        if not kept:
            kept["prov"], kept["meta"] = load_provenance(model), read_json_quiet(state_path(model, "sweep-meta.json"))
        if n not in libs:
            libs[n] = provenance_index(kept["prov"].get(n)), label_cost_reader(model, n, app, R), rescored_reader(model, n)
        index, cost, rescored = libs[n]
        p = file_provenance(index, f.get("item"), {"id": f.get("fid"), "dateAdded": f["added"]})
        if not p:
            return False
        se = f.get("season") if isinstance(f.get("season"), int) else ""
        meta = kept["meta"] if isinstance(kept["meta"], dict) else {}
        allow = sweep_allow_of(meta.get(target_key({"instance": n, "id": f.get("item"), "season": se})))
        if allow and "drift" in allow["guards"]:
            return False
        name = str(f.get("name") or "")
        return drift_score(p, {"id": f.get("fid"), "releaseGroup": f.get("group"), "relativePath": stored_file_name(f),
                               "sceneName": name if f.get("scene") else "", "size": f.get("size"),
                               "quality": {"quality": {"resolution": f.get("res")}}, "customFormatScore": score,
                               "customFormats": [{"name": x} for x in names]},
                           cost, pname, lambda g, q, prof: rescored(g, q, prof, zeroing, pid)) is not None
    return held


# 1.1.9 (P3-1): the one count of what a change does to the files on disk. The plan's FILES DEMOTED, Changes, the Ladder,
# What if and the Estimate all ask these, so they can't disagree: each file by its own profile's line and its whole score
CHANGE_ROWS = ("start", "stop", "higher", "lower", "same")


def file_open(upgrades, score, stop):
    """can a better release replace this file? Its profile upgrades, and its whole score is under the score where that
    profile's upgrades stop (None: it never upgrades). The quality its profile asks for isn't known from the audit's list"""
    return bool(upgrades) and stop is not None and score < stop


def change_row(was, now):
    """what a change does to one file: "start" (better releases can replace it now, and couldn't before), "stop" (the
    other way round), else its score is "higher", "lower" or the "same". was, now: (its profile upgrades, its whole score,
    the score where that profile's upgrades stop)"""
    a, b = file_open(*was), file_open(*now)
    if a != b:
        return "start" if b else "stop"
    return "same" if was[1] == now[1] else "higher" if now[1] > was[1] else "lower"


def change_demotes(s0, stop0, s1, stop1, ranks=(), step=1):
    """FILES DEMOTED's wider rule: more releases count as an upgrade for the file than before. It stands under the line
    now, and it stood at or over its line before, or it fell under a rank's score (ranks), or to within one upgrade step
    under one from less than that. So a file that could be replaced already counts here, though it is no "start" row"""
    return s1 < stop1 and (s0 >= stop0 or any(s1 < t <= s0 or s1 + step <= t < s0 + step for t in ranks))


def change_effect(files):
    """{row of CHANGE_ROWS: files}, every row there. files: [(was, now, how many)], as change_row takes them"""
    out = dict.fromkeys(CHANGE_ROWS, 0)
    for was, now_, k in files:
        out[change_row(was, now_)] += k
    return out


def _demotion_points(cfs, sc):
    """one profile's scored formats as _demotion_between reads them: (the rest, the ones that block, the least a block
    takes off or None). The rest: [(points, format, the most the ones from here on can add, the most they can take off)],
    the most points either way first"""
    got = sorted(((sc[c.get("id")], c) for c in cfs if sc.get(c.get("id"))), key=lambda x: -abs(x[0]))
    blocks, rest, up, down = [x for x in got if x[0] <= BLOCK_SCORE], [(0, None, 0, 0)], 0, 0
    for x, c in reversed([x for x in got if x[0] > BLOCK_SCORE]):
        up, down = up + max(0, x), down + min(0, x)
        rest.append((x, c, up, down))
    return rest[::-1], blocks, max((x for x, _ in blocks), default=None)


def _demotion_between(points, ready, ctx, app, low, high):
    """does a file score at or over `low` and under `high`? The same answer as its whole score gives, from as few formats as
    it takes. points: _demotion_points. The formats that block (BLOCK_SCORE or lower) are the slow ones and come last: one
    that matches takes the score under `low`, whichever side it was on, so they matter only to a file that is between the
    two without them"""
    rest, blocks, block = points
    s = 0
    if low >= high:
        return False
    for x, c, up, down in rest:
        # what is still open can take it up to s + up and down to s + down, and a block that matches under all of that
        if block is None or s + up + block < low:
            if s + up < low or s + down >= high:
                return False
            if s + down >= low and s + up < high:
                return not any(_prepared_matches(ready[id(b)], ctx, app) for _, b in blocks)
        if c is not None and _prepared_matches(ready[id(c)], ctx, app):
            s += x
    return low <= s + sum(x for x, b in blocks if _prepared_matches(ready[id(b)], ctx, app)) < high


def file_demotions(model, n, app, live, cfs_after, profiles_after, ops, R, files, holds=None, drift=None,
                   effect=False):
    """the files of library n (audit snapshot rows) whose score drops so that they become upgrade targets:
    they were at or over their profile's until score and fall under it, or they fall under a rank score they were at
    or over, or to one upgrade step (the profile's minUpgradeFormatScore) under it from less than that (a release of
    that rank is an upgrade now and wasn't before). A file only counts while it stays under
    the until score and its profile (after the plan) allows upgrades. A file whose score doesn't drop counts too when
    the until score rose over it (1.1.4); on a library's first Apply nearly every file can be one, so there they are
    only said ("first_line"). 1.1.8: a profile this plan turns Upgrades Allowed on for: how many of its files stand under
    its until score, so better releases can replace them ("opened"), and the same for the files of a title it moves from
    a profile with that off to one that has it on ("opened_moved", by the profile they go to). Said, never confirmed: not
    in "demoted" nor in the digest, so Apply never compares it. drift: demotion_drift's answer.
    effect (1.1.9): count what the plan does to every file too, as "effect": change_effect's rows, "again" (the demoted
    that could be replaced already) and "unread" (the owner's scored formats no file list can judge). For the page and
    never for Apply: it scores more files, so only plan asks. -> dict with counts, causes and examples"""
    first = never_set_up(model, n, R, live)
    by_id0 = {p.get("id"): p for p in live.get("profiles") or [] if isinstance(p, dict)}
    by_name0 = {p.get("name"): p for p in by_id0.values()}
    by_id1 = {p.get("id"): p for p in profiles_after or [] if isinstance(p, dict)}
    by_name1 = {p.get("name"): p for p in by_id1.values()}
    item_prof = {it.get("id"): it.get("qualityProfileId") for it in live.get("items") or [] if isinstance(it, dict)}
    moved = {m.get("id"): m.get("to") for m in (ops or {}).get("moves") or [] if isinstance(m, dict)}
    cfs0 = [c for c in live.get("cfs") or [] if isinstance(c, dict)]
    cfs1 = [c for c in cfs_after or [] if isinstance(c, dict)]
    names0 = {c.get("id"): c.get("name") for c in cfs0}
    names1 = {c.get("id"): c.get("name") for c in cfs1}
    spec0 = {c.get("id"): stable_hash(c.get("specifications")) for c in cfs0}
    # a planned format with the same id and the same conditions matches exactly what it did: judged once
    same = {c.get("id") for c in cfs1
            if c.get("id") in spec0 and spec0[c.get("id")] == stable_hash(c.get("specifications"))}
    fresh = [c for c in cfs1 if c.get("id") not in same]
    rank_names = set((R.get("tier_cf") or {}).values()) | set(R.get("custom_cf") or ()) | \
        {k for k in (R.get("cfs") or {}) if str(k).startswith(("x264 Tier", "Large x264", SMALL265_CF))}
    rank_ids = {c.get("id") for c in cfs1 if c.get("name") in rank_names}
    lib_moves = {str(g).lower() for g in (model.library_moves(n) or {})} | \
        {str(g).lower() for g in ((getattr(model, "rank_moves", None) or {}).get("moves") or {})}
    overrides = _override_formats(model, n, R)
    sc_cache, delta_cache, scored0, group_seen = {}, {}, {}, {}
    # formats no offline score can judge (a language, a regex only .NET reads): one may add its points to a file, so the
    # drift guard is only said to hold a file that is far enough down even with them
    unjudged = {c.get("id") for c in cfs1 if any(s.get("implementation") not in OWN_SPEC_KINDS for s in
                                                 c.get("specifications") or ()) or
                regex_unreadable(c.get("specifications") or [])} if drift else set()
    # 1.1.3 (O-02): each format's conditions made ready once, not per file (the Estimate's matcher, the same answers as
    # cf_matches): most of the wait for a plan was this check, and Apply makes it again
    ready = {id(c): g for cfs in (cfs0, cfs1) for c, (_, g) in zip(cfs, prepare_cfs(cfs))}

    def scores(p):
        k = id(p)
        if k not in sc_cache:
            sc = {fi.get("format"): fi.get("score") or 0 for fi in p.get("formatItems") or [] if isinstance(fi, dict)}
            sc_cache[k] = (sc, sorted({v for i, v in sc.items() if i in rank_ids and v > 0}))
        return sc_cache[k]
    out = {"files_checked": 0, "demoted": 0, "no_upgrade": 0, "not_scored": 0, "causes": {}}
    keys = []
    seen = {}
    rows, again = collections.Counter(), 0   # {(was, now): files} for effect, and the demoted that were open already
    sure = collections.Counter()             # {row of CHANGE_ROWS: files}: those told without their whole score
    for f in files or []:
        if not isinstance(f, dict):
            continue
        item = f.get("item")
        p0 = by_id0.get(item_prof.get(item)) or by_name0.get(f.get("profile"))
        if p0 is None:
            out["not_scored"] += 1
            continue
        p1 = by_name1.get(moved[item]) if item in moved else (by_id1.get(p0.get("id")) or by_name1.get(p0.get("name")))
        if p1 is None:
            out["not_scored"] += 1
            continue
        out["files_checked"] += 1
        ctx = dict(_demotion_ctx(f), title_seen={}, group_seen=group_seen)
        sc0, _ = scores(p0)
        sc1, ranks1 = scores(p1)
        # first only the formats whose match or score can differ: a file whose score can't drop is done
        pk = (id(p0), id(p1))
        if pk not in delta_cache:
            delta_cache[pk] = [(c, (sc1.get(c.get("id"), 0) - sc0.get(c.get("id"), 0)) if c.get("id") in same
                                else -sc0.get(c.get("id"), 0)) for c in cfs0
                               if c.get("id") not in same or sc0.get(c.get("id"), 0) != sc1.get(c.get("id"), 0)] + \
                [(c, sc1.get(c.get("id"), 0)) for c in fresh]
        until0, until1 = p0.get("cutoffFormatScore") or 0, p1.get("cutoffFormatScore") or 0
        # the profile it leaves against the one it goes to: a title this plan moves opens too
        opens = p0.get("upgradeAllowed") is False and p1.get("upgradeAllowed") is True
        up0, up1 = p0.get("upgradeAllowed") is not False, p1.get("upgradeAllowed") is not False
        if not opens and until1 <= until0:
            delta = sum(d for c, d in delta_cache[pk] if d and _prepared_matches(ready[id(c)], ctx, app))
            if delta >= 0:                   # never demoted
                if effect:                   # nor a "start": its score doesn't fall and its line doesn't rise
                    if id(p0) not in scored0:
                        scored0[id(p0)] = _demotion_points(cfs0, sc0)
                    stops = up0 and _demotion_between(scored0[id(p0)], ready, ctx, app,
                                                      until1 - delta if up1 else float("-inf"), until0)
                    sure["stop" if stops else "higher" if delta else "same"] += 1
                continue
        m0 = {c.get("id") for c in cfs0 if _prepared_matches(ready[id(c)], ctx, app)}
        m1 = {i for i in m0 if i in same} | {c.get("id") for c in fresh if _prepared_matches(ready[id(c)], ctx, app)}
        s0, s1 = sum(sc0.get(i, 0) for i in m0), sum(sc1.get(i, 0) for i in m1)
        rows[(up0, s0, until0), (up1, s1, until1)] += 1
        if opens and s1 < until1:
            on = (by_id0.get(p1.get("id")) or {}).get("upgradeAllowed") is False      # this plan turns it on there
            by = out.setdefault("opened" if on else "opened_moved", {})
            by[str(p1.get("name") or "")] = by.get(str(p1.get("name") or ""), 0) + 1
        # 1.1.1 (scoring 25): a rank's bare release replaces a file only when it is the upgrade step over it, so a
        # drop that brings a rank within one step (a 2125 file to 2085 under Tier 7's 2200, step 100) makes a target
        # too, though it passes no rank score
        step = max(1, p1.get("minUpgradeFormatScore") or 1)
        if not change_demotes(s0, until0, s1, until1, ranks1, step):
            continue
        raised = s1 >= s0
        if p1.get("upgradeAllowed") is False:
            out["no_upgrade"] += 1               # never replaced: not a target
            continue
        if raised and first and opens:
            continue                             # said once, with the files Upgrades Allowed opens
        if raised and first:
            out["first_line"] = out.get("first_line", 0) + 1
            continue
        if raised:
            cause = "title moved" if item in moved else "until score raised"
        elif m0 != m1:
            cause = "group moved" if str(f.get("group") or "").lower() in lib_moves else "format changed"
        elif item in moved:
            cause = "title moved"
        elif any(sc0.get(i, 0) != sc1.get(i, 0) and names1.get(i) in overrides for i in m1):
            cause = "score override"
        else:
            cause = "score changed"
        out["demoted"] += 1
        again += file_open(up0, s0, until0)
        keys.append(f"{item}|{f.get('season')}|{f.get('name')}|{s0}|{s1}|{cause}")
        c = out["causes"].setdefault(cause, {"count": 0, "examples": []})
        c["count"] += 1
        # 1.1.3 (CHG-3): said, never counted out: the red confirm and the digest stay as they were
        held = demotion_hold(holds, n, f)
        if not held and drift and drift(n, app, R, f, s1 + sum(max(0, sc1.get(i, 0)) for i in unjudged - m1),
                                        str(p1.get("name") or ""), {names1.get(i) for i in m1},
                                        {names1.get(i): sc0[i] for i in m1 & m0 if sc0.get(i) and not sc1.get(i)}, p1.get("id")):
            held = "moved"
        if held:
            by = out.setdefault("held", {})
            by[held] = by.get(held, 0) + 1
        elif demotion_unread(holds, n, f):
            out["held_unread"] = out.get("held_unread", 0) + 1
        lab0, lab1 = _demotion_label(m0, sc0, names0), _demotion_label(m1, sc1, names1)
        ek = (cause, item, f.get("season"), lab0, lab1, s0, s1, held)
        if ek in seen:
            seen[ek]["files"] += 1
        elif len(c["examples"]) < DEMOTION_EXAMPLES:
            ex = {"title": str(f.get("title") or "?"), "year": f.get("year"), "season": f.get("season"),
                  "group": str(f.get("group") or ""), "profile": str(p1.get("name") or ""), "until": until1,
                  "from": lab0, "to": lab1, "score_from": s0, "score_to": s1, "files": 1}
            if held:
                ex["held"] = held
            c["examples"].append(ex)
            seen[ek] = ex
    out["digest"] = stable_hash(sorted(keys))
    if effect:
        eff = change_effect((a, b, k) for (a, b), k in rows.items())
        out["effect"] = dict({k: v + sure[k] for k, v in eff.items()}, again=again, unread=sorted(
            {str(c.get("name")) for c in cfs1 if c.get("name") not in (R.get("cfs") or {})
             and (regex_unreadable(c.get("specifications") or []) or any(
                 s.get("implementation") not in OWN_SPEC_KINDS for s in c.get("specifications") or ()))
             and any(fi.get("format") == c.get("id") and fi.get("score") for p in by_id1.values()
                     for fi in p.get("formatItems") or [] if isinstance(fi, dict))}))
    return out


def labels_unkept(model, live, cfs_after, profiles_after, R):
    """1.2.10: the legacy labels and the owner's own ranks that sit at or over the score where upgrades stop today (never
    replaced) and under it after the plan, because that score goes up over them. Their score says the same as before and
    no longer means it, so the plan names each one. Needs no file list. None on a library's first Apply -> [{name, score, was, until, profiles}]"""
    d = model.d if isinstance(getattr(model, "d", None), dict) else {}
    names = {str(v[0]) for v in (d.get("legacy_labels") or {}).values() if isinstance(v, (list, tuple)) and v} | \
        {str(x) for x in R.get("custom_cf") or ()}
    ids = {c.get("id"): c.get("name") for c in cfs_after or [] if isinstance(c, dict) and c.get("name") in names}
    before = {p.get("id"): p for p in live.get("profiles") or [] if isinstance(p, dict)}
    out = collections.OrderedDict()
    for p1 in profiles_after or []:
        p0 = before.get(p1.get("id")) if isinstance(p1, dict) else None
        if not p0 or False in (p0.get("upgradeAllowed"), p1.get("upgradeAllowed")):
            continue                                     # a Keep copy never upgrades
        was, until = p0.get("cutoffFormatScore") or 0, p1.get("cutoffFormatScore") or 0
        old = {fi.get("format"): fi.get("score") or 0 for fi in p0.get("formatItems") or [] if isinstance(fi, dict)}
        for fi in p1.get("formatItems") or []:
            sc = (fi.get("score") or 0) if isinstance(fi, dict) and fi.get("format") in ids else 0
            # a stop score that isn't set, or a label with no score there, kept nothing
            if 0 < was <= min(sc, old.get(fi.get("format"), 0)) and sc < until:
                out.setdefault((str(ids[fi["format"]]), sc, was, until), []).append(str(p1.get("name") or ""))
    return [{"name": k[0], "score": k[1], "was": k[2], "until": k[3], "profiles": ps} for k, ps in sorted(out.items())]


def demotions_report(model, rows, snap=None, snap_err="", effect=False):
    """rows: {library: (app, live, ops, R, cfs after, profiles after)} for the libraries planned (protected ones
    never). -> the plan's "demotions": per library what file_demotions found, the libraries it couldn't check, and
    whether apply needs --confirm-demotions. digest: what apply compares with its own check. effect: file_demotions's.
    labels: labels_unkept by library, where it has any (said, not in the digest: their files are counted as demoted)"""
    out = {"snapshot_at": (snap or {}).get("at") if isinstance(snap, dict) else None, "instances": {},
           "unchecked": []}
    holds, drift = (demotion_holds(model), demotion_drift(model)) if snap is not None else ({}, None)
    for n, (app, live, ops, R, cfs1, profs1) in rows.items():
        if not demotion_ops(ops):
            continue
        lost = [] if never_set_up(model, n, R, live) else labels_unkept(model, live, cfs1, profs1, R)
        if lost:
            out.setdefault("labels", {})[n] = lost
        if snap is None:
            out["unchecked"].append({"instance": n, "why": snap_err})
            continue
        v = snap["instances"].get(n)
        if not isinstance(v, dict) or not isinstance(v.get("files"), list):
            out["unchecked"].append({"instance": n, "why": f"{n} is not in the last audit ({out['snapshot_at']}): "
                                                           "run audit, then plan again"})
            continue
        out["instances"][n] = file_demotions(model, n, app, live, cfs1, profs1, ops, R, v["files"], holds, drift,
                                             effect)
    out["total"] = sum(r["demoted"] for r in out["instances"].values())
    out["checked"] = not out["unchecked"]
    out["needed"] = bool(out["total"] or out["unchecked"])
    out["digest"] = stable_hash({"unchecked": sorted(u["instance"] for u in out["unchecked"]),
                                 "instances": {n: [r["demoted"], r["digest"]] for n, r in out["instances"].items()}})
    return out


DEMOTION_HELD_WORDS = {"handpicked": "picked by hand", "drift": "already scored lower than when grabbed",
                       "moved": "held after Apply (the score moved since the grab)",
                       "hdr": "held for HDR", "lossless": "held for lossless sound"}


def describe_demotions(dem):
    if not dem.get("instances") and not dem.get("unchecked"):
        return "\nFILES DEMOTED: none (nothing in this plan changes a format, a score or a profile)"
    L = []
    if dem.get("total") or dem.get("unchecked"):
        L.append(f"\n{'=' * 22} FILES DEMOTED: read every line before applying {'=' * 22}")
    else:
        L.append(f"\nFILES DEMOTED: none ({sum(r['files_checked'] for r in dem['instances'].values())} file(s) checked "
                 f"against the audit of {dem.get('snapshot_at') or '?'})")
    for u in dem.get("unchecked") or []:
        L.append(f"  !! {u['instance']:30} NOT CHECKED: {u['why']}")
    for n, rows in (dem.get("labels") or {}).items():
        for x in rows:
            L.append(f"  !! {n:30} '{x['name']}' ({x['score']}) is no longer kept in {', '.join(x['profiles'])}: upgrades stop at {x['until']} after this Apply, "
                     f"{x['was']} today, so better releases can replace its files. To keep them, place it as never replaced "
                     "on the Ladder, then plan again")
    for n, r in dem.get("instances", {}).items():
        if r.get("first_line"):
            L.append(f"  {n:33} {r['first_line']} file(s) score under the until score this first Apply sets: better "
                     "releases can replace them")
        for prof, k in (r.get("opened") or {}).items():
            L.append(f"  {n:33} Upgrades Allowed goes on in '{prof}': better releases can replace {k} of its file(s)")
        for prof, k in (r.get("opened_moved") or {}).items():
            L.append(f"  {n:33} titles move to '{prof}' from a profile with Upgrades Allowed off: better releases can "
                     f"replace {k} of their file(s)")
        if not r["demoted"]:
            continue
        L.append(f"  !! {n:30} {r['demoted']} of {r['files_checked']} file(s) would score lower or fall under a raised "
                 "until score, so more releases count as an upgrade for them")
        for g, k in (r.get("held") or {}).items():
            L.append(f"     {k} of them {DEMOTION_HELD_WORDS[g]}: the upgrade search leaves them, RSS may still replace "
                     "them")
        if r.get("held_unread"):
            L.append(f"     {r['held_unread']} of them: not known whether they were picked by hand (the upgrade search leaves "
                     "those). Run audit and the upgrade search's preview, then plan again to know")
        for cause in DEMOTION_CAUSES:
            c = r["causes"].get(cause)
            if not c:
                continue
            L.append(f"     {cause}: {c['count']} file(s)")
            for x in c["examples"]:
                se = f" S{x['season']}" if x.get("season") not in (None, "") else ""
                yr = f" ({x['year']})" if x.get("year") else ""
                L.append(f"        {x['score_from']:>6} -> {x['score_to']:<6} {x['from']} -> {x['to']}  "
                         f"{x['title']}{yr}{se}" + (f" [{x['files']} files]" if x.get("files", 1) > 1 else "") +
                         f"  ({x['profile']}, until {x['until']})")
            if c["count"] > sum(x.get("files", 1) for x in c["examples"]):
                L.append(f"        ... and {c['count'] - sum(x.get('files', 1) for x in c['examples'])} more")
        if r.get("no_upgrade"):
            L.append(f"     ({r['no_upgrade']} more on profiles with Upgrades Allowed off: never replaced)")
    if dem.get("total") or dem.get("unchecked"):
        if dem.get("snapshot_at"):
            L.append(f"  files as the audit of {dem['snapshot_at']} saw them.")
        held = sum(sum((r.get("held") or {}).values()) for r in dem["instances"].values())
        who = ("The upgrade search leaves these files (its guards hold them), but RSS may" if dem.get("total") == held
               else "The upgrade search (but for the held ones) and RSS may" if held else
               "The upgrade search and RSS may")
        L.append(f"  {who} replace these files with releases that score higher under the "
                 "new scores. If that is intended, apply with --confirm-demotions. If not, don't apply: keep the "
                 "titles (overlay Keep), change the score with score_overrides, or undo the rank move, and plan again."
                 if dem.get("total") else
                 "  Apply needs --confirm-demotions until the check can run (run audit, then plan again).")
    return "\n".join(L)


def backup(model, clients, label="backup"):
    d = state_path(model, f"{label}-{now():%Y%m%d-%H%M%S}")
    os.makedirs(d, exist_ok=True)
    rec, _why = owners_read(model)
    for n, (cli, app, ver) in clients.items():
        snap = {"instance": n, "app": app, "version": ver}
        if rec and n in rec["libraries"]:
            snap["format_owners"] = rec["libraries"][n]       # whose formats these are, for a Restore
        for ep in ("customformat", "qualityprofile", "qualitydefinition", "config/naming", "config/mediamanagement",
                   "delayprofile", "tag") + (("releaseprofile",) if app == "sonarr" else ()):
            snap[ep] = cli.get("/" + ep)
        items = cli.get("/movie" if app == "radarr" else "/series")
        snap["profile_map"] = {str(i["id"]): i["qualityProfileId"] for i in items}
        # 1.2.8: which title each number is, so a Restore into a rebuilt app gives no title another one's profile
        snap["title_ids"] = {str(i["id"]): [i.get(OVERLAY_ID_KEY[app]) or 0, str(i.get("title") or "")] for i in items}
        write_json_atomic(os.path.join(d, f"{n}.json"), snap, indent=1)
    print(f"backup written to {d}")
    return d


def cmd_backup(model, args):
    banner(model, "backup")
    backup(model, connect(model, args.only))
    return 0


def plan_stale_part(plan, model):
    """which part of what a plan was made from differs now -> "tool (1.0.2 -> 1.0.3)", "rank data (v12 -> v13)",
    "config", "overlay", or "" when nothing does"""
    was, ti = plan.get("tool") or {}, model.tool_info()
    if was.get("sha") != ti["sha"]:
        v = was.get("version")
        return "tool" + (f" ({v} -> {ti['version']})" if v and v != ti["version"] else "")
    if plan.get("desired_hash") == desired_hash(model):
        return ""
    parts, now_ = plan.get("parts") if isinstance(plan.get("parts"), dict) else {}, desired_parts(model)
    if (was.get("data_sha") and was.get("data_sha") != ti["data_sha"]) or \
            (parts.get("data") and parts["data"] != now_["data"]):
        v = was.get("data_version")
        return "rank data" + (f" (v{v} -> v{ti['data_version']})" if v is not None and v != ti["data_version"]
                              else "")
    if parts.get("config"):
        return "config" if parts["config"] != now_["config"] else "overlay" if parts.get("overlay") != \
            now_["overlay"] else "config"
    if not was.get("config_sha") or was.get("config_sha") != ti["config_sha"]:
        return "config"
    return "config or overlay"


APPLY_STOPPED_AT = "WHERE IT STOPPED:"            # an apply's line of which libraries it did (service.py reads it back)


def apply_stopped_at(plan, names, n, how):
    """that line: the libraries of this plan written and checked before n, n itself (how: "failed its check", "part
    way", or "sent, not checked" when the read-back after its writes got no answer), and those not touched. A
    library the plan changes nothing in is left out"""
    return stopped_at([x for x in names if x == n or count_ops(plan["instances"][x]["ops"])], n, how)


def stopped_at(names, n, how):
    """that line for a run that stopped at n, of the libraries in names, in their order (an Apply's, a Restore's)"""
    i = names.index(n)
    return (f"{APPLY_STOPPED_AT} done: {', '.join(names[:i]) or 'none'}; {how}: {n}; "
            f"not touched: {', '.join(names[i + 1:]) or 'none'}")


def apply_leftover(ops, ops2, before):
    """1.2.8: what the plan right after an Apply still shows -> (changes that shouldn't be there, whether the rest is a
    second part, the profiles the app kept). The second part: what a held round held back (its file marker was there again,
    so nothing holds it now), and a format that only this Apply left at 0 in every profile. before: the library as it was"""
    kept = [p["name"] for p in ops2["profile_delete"] if p["id"] in {x["id"] for x in ops["profile_delete"]}]
    n, ro = count_ops(ops2) - len(kept), ops.get("rollout") or {}
    if ro.get("held") and not (ops2.get("rollout") or {}).get("held"):
        held = sum(ro.get(k) or 0 for k in ("held_formats", "held_profiles", "held_other"))
        return (0, n > 0, kept) if n <= held else (n, False, kept)
    was = {fi["name"] for p in before["profiles"] for fi in p["formatItems"] if fi["score"]}
    freed = sum(1 for c in ops2["cf_delete"] if c.get("why") == UNUSED_WHY and c["name"] in was)
    return n - freed, freed > 0, kept


HELD_COUNTS = ("held_formats", "held_profiles", "held_other")


def late_moves(after, planned, arrived, before, live):
    """1.2.7 (C8-3): the moves a plan makes after an Apply that are no fault of it: of a title that arrived or moved between
    the plan and the Apply (arrived, that Apply's own look), or while it wrote (it wasn't there, or had another file or one
    not analyzed yet). Never a title this Apply was to move, one that stayed as it was, or one that something else put in
    another profile meanwhile"""
    mine = {m["id"] for m in planned.get("moves") or []}
    known = {(m["id"], m["from"], m["to"]) for m in arrived}

    def seen(live_):
        names = {p["id"]: p["name"] for p in live_["profiles"]}
        return {it["id"]: (names.get(it.get("qualityProfileId")), mf.get("id"), stable_hash(mf.get("mediaInfo")))
                for it in live_.get("items") or [] for mf in [it.get("movieFile") or {}]}
    was, is_ = seen(before), seen(live)

    def new(i):
        a, b = was.get(i), is_.get(i)
        return b is not None and (a is None or a[0] == b[0] and a != b)
    return [m for m in after.get("moves") or [] if (m["id"], m["from"], m["to"]) in known or m["id"] not in mine and new(m["id"])]


def apply_left_out(plan):
    """168e: APPLY OK's sentence for the libraries this Apply didn't touch though they are Managed: those nothing was
    planned for (unproven formats, a profile that is gone) and those that didn't answer the plan. "" when there are none"""
    out = [f"{n} (nothing planned: see the plan)" for n, i in plan["instances"].items() if i["ops"].get("unproven")]
    out += [f"{n} (it didn't answer when the plan was made)" for n in plan.get("unread") or [] if isinstance(n, str)]
    return f" Left out: {', '.join(out)}." if out else ""


def cmd_apply(model, args):
    banner(model, "apply")
    report_only_gate("apply")          # before verified.json is dropped and a backup written for nothing
    PART_WAY["words"] = "before anything was written. Nothing was applied."
    if getattr(args, "only", None):
        die("apply writes exactly what the plan holds and does not take --only (it was ignored before): make the "
            "plan with plan --only NAME ..., then apply that plan")
    plan = load_json(args.planfile, "plan file")
    stale = plan_stale_part(plan, model)
    if stale:
        die(f"this plan was made with a different {stale}. Run plan again.")
    # a library whose formats nobody can prove plans nothing; the others go on
    names = [n for n, i in plan["instances"].items() if not (i["ops"].get("unproven"))]
    if not names and plan["instances"]:
        die("this plan changes nothing: " + " ".join(unproven_words(n, i["ops"], False) for n, i in plan["instances"].items()))
    # before anything is read or written: a protected instance in the plan is refused here, not only by the client
    # after the instances listed before it were already applied
    prot = [n for n in names if model.protected(n)]
    if prot:
        die(f"this plan writes to protected instance(s) {', '.join(prot)}; nothing was applied")
    clients = connect(model, names)
    live_profiles, live_before, dem_rows, arrived = {}, {}, {}, {}
    for n in names:
        cli, app, ver = clients[n]
        live = read_live(cli, app)
        live_profiles[n] = live["profiles"]
        live_before[n] = live
        if fingerprint(live) != plan["instances"][n]["fingerprint"]:
            die(f"{n} changed since the plan was made. Run plan again.")
        # the ops are re-derived and must equal the file's: a plan edited by hand can't add or change a write.
        # Title moves are outside the fingerprint; a planned move whose title was moved by hand since is skipped at
        # execute, every other one must be one plan makes now.
        # round 2 of the file marker's rollout: the same read-only check plan made, again now (a plan made before
        # the marker broke can't write round 2)
        ops_raw, R_now = plan_instance(model, n, app, live, rollout_check=rollout_gate(model, n, cli, app, live))
        now_ops = json.loads(json.dumps(ops_raw, default=str))
        ops_f = plan["instances"][n]["ops"]
        # 1.2.7 (C8-3): a title that arrived or moved since the plan isn't in it. Its move (and a copy only it needs) waits
        # for the next plan, and is no difference, for the files the plan demotes too. One the plan did move, and that was
        # taken out of its file, is no late one: it isn't made, and the check after the writes fails on it
        was_in = plan["instances"][n].get("moved")
        was_in = {m["id"] for m in now_ops.get("moves") or []} if not isinstance(was_in, list) else \
            {x for x in was_in if isinstance(x, int)} | {m["id"] for m in ops_f.get("moves") or []}
        arrived[n] = [m for m in now_ops.get("moves") or [] if m["id"] not in was_in]
        dem_ops = ops_without_moves(ops_raw, [m for m in ops_raw.get("moves") or [] if m["id"] not in was_in])
        if demotion_ops(dem_ops):
            mem = simulate_state(model, n, app, live, dem_ops, R_now)
            dem_rows[n] = (app, live, dem_ops, R_now, mem.cfs, mem.profiles)
        pname = {p["id"]: p["name"] for p in live["profiles"]}
        now_in = {it["id"]: pname.get(it.get("qualityProfileId")) for it in live.get("items") or []}
        now_mv = {(m["id"], m["from"], m["to"]) for m in now_ops.get("moves") or []}
        # Leaving Soon unmonitors are outside the fingerprint too: only those plan would offer now are written
        now_rows, ls_notes = leaving_soon_unmonitor(model, n, app, live)
        for x in ls_notes if ops_f.get("unmonitor") else ():
            print(f"  note: {x}")
        now_rows = {u["id"]: u for u in now_rows}
        now_un = set(now_rows)
        planned_un = ops_f.get("unmonitor") or []
        ops_f["unmonitor"] = [x for x in (ls_unmonitor_now(u, now_rows) for u in planned_un
                                          if isinstance(u, dict) and u.get("id") in now_un) if x]
        if len(ops_f["unmonitor"]) < len(planned_un):
            print(f"  {n}: {len(planned_un) - len(ops_f['unmonitor'])} planned unmonitor(s) left out: no longer "
                  "offered (watched or requested since, taken out of the collection, back in Keep, already unmonitored, or edited by hand)")
        # notes are words for the reader and write nothing; plan adds one from the last audit (Require x264 in the
        # name), so they never count as a difference. held_moves is words too: how many titles a move was held for.
        # overlay_gone is read by the page alone, and counts the titles with a file: every first download changes it
        same = dict(moves=None, unmonitor=None, notes=None, held_moves=None, held_kinds=None, overlay_gone=None)
        # (how many changes a held part counts is no difference either)

        def bare(ops_):
            ro = ops_.get("rollout")
            return dict(ops_, **same, rollout={k: v for k, v in ro.items() if k not in HELD_COUNTS} if isinstance(ro, dict) else ro)
        if any((m["id"], m["from"], m["to"]) not in now_mv and now_in.get(m["id"]) == m["from"]
               for m in ops_f.get("moves") or []) or \
                stable_hash(bare(ops_without_moves(now_ops, arrived[n]))) != stable_hash(bare(ops_f)):
            left = [m for m in ops_f.get("moves") or [] if m["id"] not in now_in or now_in[m["id"]] != m["from"]]
            if left and stable_hash(bare(ops_without_moves(now_ops, arrived[n]))) == stable_hash(bare(ops_without_moves(ops_f, left))):
                die(f"a title in the plan for {n} left or moved since the plan was made. Run plan again.")
            die(f"the plan's changes for {n} are not what plan makes now (edited by hand?). Run plan again.")
    # re-derive from live too, so a plan file edited by hand can't drop the list
    risky = {(d["instance"], d["id"]): d for d in (plan.get("scored_deletes") or []) + scored_deletes(plan, live_profiles)}
    if risky and not getattr(args, "confirm_deletes", False):
        die("this plan deletes format(s) that still carry a non-zero score: " +
            "; ".join(f"{d['instance']} '{d['name']}' ({', '.join(d['scored'][:2])})" for d in risky.values()) +
            ". Read the FORMAT DELETES block of the plan; if intended, re-run apply with --confirm-deletes.")
    # 1.1.1 A1: the demotion check again, from live and the snapshot as they are now: a plan file edited by hand, or
    # an audit since the plan that sees other files, can't carry a list the owner didn't read
    snap, snap_err = demotion_snapshot(model) if dem_rows else (None, "")
    dem = demotions_report(model, dem_rows, snap, snap_err)
    snap = dem_rows = None
    was = plan.get("demotions") if isinstance(plan.get("demotions"), dict) else {}
    if was.get("digest") != dem["digest"]:
        die("the files this plan demotes are not what plan finds now (an audit ran since, or the plan file was "
            "edited). Run plan again and read its FILES DEMOTED block. Nothing was applied.")
    if (dem["needed"] or was.get("needed")) and not getattr(args, "confirm_demotions", False):
        die(("this plan demotes " + f"{dem['total']} file(s) on disk into upgrade targets (" + "; ".join(
            f"{n}: {r['demoted']}" for n, r in dem["instances"].items() if r["demoted"]) + ")"
             if dem["total"] else "the demotion check couldn't run (" + "; ".join(
                 u["why"] for u in dem["unchecked"][:2]) + ")") +
            ". Read the FILES DEMOTED block of the plan; if intended, re-run apply with --confirm-demotions. "
            "Nothing was applied.")
    # version_gate is checked for every instance before the first write (so it never stops the apply part-way)
    gated = [f"{n}: {w}" for n in names
             for w in [write_refusal(clients[n][0], planned_write_paths(plan["instances"][n]["ops"]))] if w]
    if gated:
        die("BLOCKED before any write: " + "; ".join(gated) + ". Nothing was applied.")
    held = sweep_lock_holder(model)
    if held:                           # write-gates.md: apply refuses while the upgrade search holds its lock
        die(f"the upgrade search is running (pid {held}): stop it after its batch, or let it finish, then apply. "
            "Nothing was applied.")
    lock_sweep(model)                  # drops verified.json: no sweep can start until the next passing verify
    bdir = backup(model, {n: clients[n] for n in names}, "pre-apply")
    journal = SummaryJournal(os.path.join(bdir, "journal.jsonl"))   # ids, names, fields: never a full record
    logf = open(os.path.join(bdir, "apply.log"), "w")
    undo = f"restore with: {shown_command(args, 'restore', bdir, '--apply', '--understood')}"
    PART_WAY["words"] = f"part-way through the apply: plan and apply again, or {undo}"

    def log(s):
        print(s, flush=True)
        logf.write(s + "\n")
        logf.flush()
    fails = []
    # between the file marker's two rounds the plan shows only the held view, so verify can't see a hand edit:
    # apply records what a held library looks like now (rollout_held, by library), and verify fails while live
    # differs from it (rollout_held_changes)
    prev = read_json_quiet(state_path(model, "applied.json"))
    prev = prev.get("rollout_held") if isinstance(prev, dict) else None
    rollout_held = {k: v for k, v in (prev if isinstance(prev, dict) else {}).items() if k not in names}
    part1, full, kept = [], [], []         # kept: the profiles an app didn't let go, in words
    matched = {}                       # the libraries that carry the whole desired state now, as they read back
    for n in names:
        cli, app, ver = clients[n]
        cli.journal = journal
        ops = plan["instances"][n]["ops"]
        R = Builder(model, n).build()
        log(f"--- applying {n} ({count_ops(ops)} changes)")
        try:
            os.fsync(logf.fileno())            # on the disk before its first write: after a power cut the log still names it
        except OSError:
            pass                               # a folder that can't: the Apply goes on, as it did
        wrote, how = False, "failed its check"
        try:
            execute(model, cli, ops, R, log, owners=OwnerBook(model, n, R, live_before[n], ops, bdir),
                    saved=UnmonitorList(bdir, n, app))
            if ops.get("unmonitor"):
                ls_mark_unmonitored(model, n, ops["unmonitor"])
            wrote = True
            live = read_live(cli, app)
            f = invariants(model, n, R, live["cfs"], live["profiles"], profiles_before=live_profiles[n])
            f += resource_invariants(n, R, live)
            f = held_invariant_filter(model, n, R, live_before[n], ops, f)
            ops2, _ = plan_instance(model, n, app, live)
            late = late_moves(ops2, ops, arrived[n], live_before[n], live)
            if late:
                log(f"  {n}: {len(late)} title(s) arrived or moved since the plan: the next plan moves "
                    f"{'it' if len(late) == 1 else 'them'}")
                ops2 = ops_without_moves(ops2, late)
            if only_size_ops(ops2):
                # the arr may still serve the sizes it had: read again, a few seconds apart, never write again
                def replan():
                    live_ = read_live(cli, app)
                    o = plan_instance(model, n, app, live_)[0]
                    return ops_without_moves(o, late_moves(o, ops, arrived[n], live_before[n], live_))
                ops2, waited, _ok = read_until(replan, lambda o: not count_ops(o))
                if waited:
                    log(f"  {n}: re-read the quality sizes after {waited} s: "
                        + ("they match the plan now" if _ok else "still the old sizes"))
            more, again, stayed = apply_leftover(ops, ops2, live_before[n])
            if more:
                f.append(f"{n}: re-plan after apply still shows {count_ops(ops2)} change(s) (not idempotent)")
            kept += [f"'{x}' ({n})" for x in stayed]
            for x in stayed:
                log(f"  {n}: profile '{x}' stays: the app didn't let it go (an import list or a collection may use it). Take "
                    "it off the library's delete_profiles, or change what uses it")
            if (ops2.get("rollout") or {}).get("held"):
                rollout_held[n] = fingerprint(live)
                part1.append(n)
            elif again:
                part1.append(n)
            elif stayed:
                full.append(n)
            else:
                full.append(n)
                matched[n] = live
        except Exception as e:
            if wrote:                          # the read-back or a check got no answer: this library ends the run too
                how = "sent, not checked" if count_ops(ops) else "not checked"
                f = [f"{n}: {how}: {e}"]
            else:
                log(f"STOPPED on {n}: {e}\n{apply_stopped_at(plan, names, n, 'part way')}\n{undo}")
                logf.close()
                # the last line is what the page shows of this run: the error, not the way back
                print(f"APPLY FAILED: {n}: {e}")
                return 1
        except BaseException as e:             # a stop signal or Ctrl-C between two writes: say it, then end as asked
            log(f"STOPPED part-way on {n} ({type(e).__name__}): plan and apply again, or {undo}\n"
                f"{apply_stopped_at(plan, names, n, 'sent, not checked' if wrote else 'part way')}")
            logf.close()
            raise
        fails += f
        if f:
            # N14-4: what went wrong here may go wrong in the next library too, so nothing more is written
            log(apply_stopped_at(plan, names, n, how))
            break
    logf.close()
    if fails:
        print("\nPOST-APPLY CHECKS FAILED:")
        for f in fails:
            print("  - " + f)
        print(undo)
        return 1
    write_json_atomic(state_path(model, "applied.json"),
                      dict({"at": now().isoformat(), "desired_hash": desired_hash(model), "backup": bdir},
                           **({"rollout_held": rollout_held} if rollout_held else {})))
    setup_done_mark(model, full)
    last_match_mark(model, matched)
    left = apply_left_out(plan)
    if kept and part1:
        print(f"\nStill there: {', '.join(kept)}. The app didn't let {'it' if len(kept) == 1 else 'them'} go, and the config check "
              "fails until you take it off the library's delete_profiles or change what uses it")
    if kept and not part1:
        print(f"\nAPPLY OK: invariants hold, and a re-plan only deletes {', '.join(kept)}, which the app kept.{left} Next: take "
              f"{'it' if len(kept) == 1 else 'them'} off the library's delete_profiles")
        return 0
    if part1:
        print(f"\nAPPLY OK (part 1 of 2: {', '.join(part1)}): invariants hold.{left} Next: "
              f"{shown_command(args, 'plan')}, then apply that plan too: it does the rest")
        return 0
    print(f"\nAPPLY OK: invariants hold and a re-plan is empty.{left} Next: {shown_command(args, 'verify')}")
    return 0


def verify_cases(model, name, app, base):
    """(title, must, mustnot, extra ctx) for the live parser"""
    b = Builder(model, name)
    R = b.build()
    T = R["tier_cf"]
    allx = set(T.values())

    def only(*k):
        keep = {T[x] for x in k if x in T}
        return keep, allx - keep
    c = []
    if app == "radarr":
        c += [(f"{base}.1080p.BluRay.x265-Prof", *only("prof"))]
        c += [(f"{base}.1080p.WEBRip.x265-SEV", *only("sev"))]
        c += [(f"{base}.1080p.BluRay.x265-SARTRE", *only("sartre"))]
        c += [(f"{base} (1080p BluRay x265 HEVC 10bit AAC 5.1 r00t) [QxR]", *only("qxr"))]
        c += [(f"{base} (1080p BluRay x265 HEVC 10bit AAC 5.1 Tigole) [QxR]", *only("tigole"))]
        c += [(f"{base} (1080p BDRip x265 10bit EAC3 5 1 Species180) [TAoE]", *only("taoe"))]
        c += [(f"{base}.1080p.BluRay.x264-DON", {"x264 Tier 1", "x264 Bluray source"}, allx)]
        c += [(f"{base}.1080p.BluRay.x264-KNiVES", {"x264 Tier 2", "x264 Bluray source"}, allx)]
        c += [(f"{base}.1080p.BluRay.x265-edge2020", *only("compact"))]
        c += [(f"{base}.1080p.BluRay.x265-PRIME", set(), allx)]
        # file names produced by the new naming format (codec + group in the name)
        c += [(f"{base} [Bluray-1080p][x265]-r00t.mkv", *only("qxr"))]
        c += [(f"{base} [Bluray-1080p][h265]-Silence.mkv", *only("qxr"))]
        c += [(f"{base} [Bluray-1080p][x264]-DON.mkv", {"x264 Tier 1"}, allx)]
    else:
        ep = f"{base}.S01E01.1080p.WEB"
        c += [(f"{ep}.x265-Prof", *only("prof"))]
        c += [(f"{ep}Rip.x265-QxR", *only("qxr"))]
        c += [(f"{base} (2026) - S01E05 - Lights Out (1080p AMZN WEB-DL x265 Silence).mkv", *only("qxr"))]
        c += [(f"{base} - S01E01 - The Ghost.mkv", set(), allx)]
        c += [(f"{base} - S01E01 - Pilot [WEBDL-1080p][h265]-Ghost.mkv", *only("qxr"))]
        c += [(f"{base} - S01E01 - Pilot [Bluray-1080p][x265]-Prof.mkv", *only("prof"))]
        c += [(f"{ep}.H264-WhiteHat", {"x264 Tier 2"}, allx | {"LQ groups (block)"})]
        c += [(f"{ep}.h265-MeGusta", *only("megusta"))] if "megusta" in T else []
        if Builder(model, name).cfg.get("features", {}).get("season_pack_bonus"):
            c += [(f"{base}.S01.1080p.WEB.H264-NTb", {"Season pack (prefer)"}, set())]
            c += [(f"{ep}.H264-NTb", set(), {"Season pack (prefer)"})]
    if model.feat(name, "language_blocks"):
        c += [(f"{base}.1080p.BluRay.x264.Lektor.PL-GRP" if app == "radarr" else f"{base}.S01E01.1080p.WEB.H264.Lektor.PL-GRP",
               {"Polish voice-over (block)"}, set())]
        c += [(f"{base}.GER.AI.1080p.WEB-DL.x264-GRP" if app == "radarr" else f"{base}.S01E01.GER.AI.1080p.WEB.H264-GRP",
               {"AI dub (block)"}, set())]
    if model.feat(name, "codec_rules"):
        c += [(f"{base}.1080p.WEB-DL.DDP5.1.AV1-GRP" if app == "radarr" else f"{base}.S01E01.1080p.WEB-DL.AV1-GRP",
               {"Codec: AV1 (last resort)"}, set())]
    c += [(f"{base}.1080p.BluRay.HDR.x265-QxR" if app == "radarr" else f"{base}.S01E01.1080p.WEB.HDR.x265-QxR",
           {"HDR/DV (block)"}, allx)]
    if b.cfg.get("streaming", True) and b.cfg["mode"] == "tiered":       # services ranked
        w = base if app == "radarr" else f"{base}.S01E01"
        top, good, hulu = "Streaming service (top)", "Streaming service (good)", "Streaming service: Hulu (penalty)"
        c += [(f"{w}.1080p.AMZN.WEB-DL.DDP5.1.H.264-FLUX", {top}, {good, hulu, "Streaming service"}),
              (f"{w}.1080p.NF.WEB-DL.DDP5.1.H.264-NTb", {good}, {top, hulu, "Streaming service"}),
              (f"{w}.1080p.HULU.WEBRip.DDP5.1.x264-FLUX", {hulu}, {top, good, "Streaming service"}),
              (f"{w}.1080p.HULU.WEB-DL.DDP5.1.H.264-RandomGrp", set(), {hulu})]
    return c


# words a release's source is read from: a film called "Web of Lies" or "Remux" can be read as that source, so verify
# never builds its release names on one
SOURCE_TITLE_WORDS = frozenset(
    "web webdl webrip webcap webhd hdtv pdtv sdtv dsr tvrip satrip dvd dvdr dvdrip hddvd bluray blu ray bd bdrip bdmux "
    "brrip bdremux remux hdrip rawhd cam camrip hdcam ts tsrip telesync hdts tc telecine hdtc scr screener dvdscr workprint wp regional uhd".split())


def plain_test_title(items, R):
    """the library title verify builds its release names from: letters and spaces only, no word a source is read from
    (SOURCE_TITLE_WORDS), and no word one of the formats looks for (a series called "Peacock" would match a streaming
    service's format in every case). None: no such title"""
    rx = []
    for v in {sval(s) for c in R["cfs"].values() for s in c.get("specifications") or ()
              if s.get("implementation") == "ReleaseTitleSpecification" and not s.get("negate")
              and isinstance(sval(s), str)}:
        try:
            rx.append(_rx(v))
        except re.error:                   # an own format's pattern Python can't read
            pass
    # the frame around the title in every case; what matches it matches with any title
    neutral = {r for r in rx if r.search("Zzyzx.S01E01.")}
    for x in items:
        t = x.get("title") or ""
        if re.match(r"^[A-Za-z][A-Za-z ]{2,40}\Z", t) and \
                not ({w.lower() for w in t.split()} & (SOURCE_TITLE_WORDS |
                                                       {"ghost", "silence", "prof", "kira", "panda", "lion"})) and \
                not any(r.search(t.replace(" ", ".") + ".S01E01.") for r in rx if r not in neutral):
            return x
    return None


def regression_cases(model, name, app, base):
    """The hand-written parser regression suite: (title, must-match, must-not-match). Ladder-mode (cartoons)
    libraries have none."""
    cfg = model.inst(name)
    if cfg["mode"] != "tiered":
        return []
    b = Builder(model, name)
    T = {k: v["cf"] for k, v in model.d["x265_tiers"].items()}
    allx = {T[t] for t in b.ladder() if t in T}

    def only(*keep):
        return set(keep), allx - set(keep)
    c = []
    if app == "radarr":
        c += [(f"{base}.1080p.BluRay.x265-Prof", *only(T["prof"]))]
        c += [(f"{base} 1080p BluRay x265 10bit [Prof]", *only(T["prof"]))]
        c += [(f"{base}.1080p.WEBRip.x265-SEV", *only(T["sev"]))]
        c += [(f"{base} 2019 4k to 1080p DSNP WEBrip x265 DDP5.1 D0ct0rLew[SEV]", *only(T["sev"]))]
        c += [(f"{base} 2019 1080p AMZN WebRip x265 DDP 5.1 Kira", *only(T["sev"]))]
        c += [(f"{base} Kira 2019 1080p BluRay x265-RandomGroup", set(), allx)]
        c += [(f"{base}.1080p.BluRay.x265-SARTRE", *only(T["sartre"]))]
        c += [(f"{base}.1080p.AMZN.WEBRip.x265-SARTRE", *only(T["midweb"]))]
        c += [(f"{base}.1080p.BluRay.x265-NAN0", *only(T["taoe"]))]
        c += [(f"{base}.1080p.WEBRip.x265-SQS", *only(T["taoe"]))]
        c += [(f"{base}.1080p.BluRay.x265-Vialle", *only(T["taoe"]))]
        c += [(f"{base}.1080p.BluRay.x265-DarQ", *only(T["tigole"]))]
        c += [(f"{base}.1080p.WEBRip.x265-LSt", *only(T["tigole"]))]
        c += [(f"{base}.1080p.BluRay.x265-HONE", {T["tigole"]}, (allx - {T["tigole"]}) | {"x264 Tier 1", "x264 Tier 3"})]
        c += [(f"{base}.1080p.BluRay.x265-dkore", *only(T["mid"]))]
        c += [(f"{base}.1080p.BluRay.x265-GRiMM", *only(T["mid"]))]
        c += [(f"{base}.1080p.AMZN.WEB-DL.DDP5.1.H.264-FLUX", {"x264 Tier 1"}, allx)]
        c += [(f"{base}.1080p.BluRay.x265-Chivaman", *only(T["compact"]))]
        c += [(f"{base}.1080p.BluRay.x265-Vyndros", *only(T["compact"]))]
        c += [(f"{base} 1080p BluRay x265 HEVC 10bit AAC 7 1 Tigole-QxR", *only(T["tigole"]))]
        c += [(f"{base}.1080p.BluRay.x265-QxR", *only(T["qxr"]))]
        c += [(f"REUP {base} PROPER 1080p Bluray x265 HEVC 10bit AAC 6 1 Tigole-UTR", *only(T["fallback"]))]
        # 1.1.1: a UTR re-post that names its encoder QxR's way scores as that encoder (the REUP above stays fallback)
        c += [(f"{base} (1080p Bluray x265 HEVC 10bit AAC 2 0 Tigole) [UTR]", *only(T["tigole"]))]
        c += [("Arcade.1993.1080p.BluRay.x265-QxR", *only(T["qxr"]))]
        c += [(f"{base} (1080p Bluray AI x265 HEVC 10bit AAC 7 1 Joy) [UTR]", {"AI upscale", T["fallback"]},
               allx - {T["fallback"]})]
        c += [(f"{base}.1080p.BluRay.x265-UTR", *only(T["fallback"]))]
        c += [(f"{base} [2002, USA, comedy, WEB-DL 1080p] MVO (MGM) + DVO (Gemini) + Original (Eng) + Sub (Rus, Eng)",
               {"Foreign dub (RU/UA)"}, allx)]
        c += [(f"Парикмахерская / {base} [2002, США, комедия, WEB-DL 1080p]", {"Foreign dub (RU/UA)"}, allx)]
        c += [(f"{base}.2019.1080p.BluRay.x265-QxR.Rus.Eng", {T["qxr"]}, allx - {T["qxr"]} | {"Foreign dub (RU/UA)"})]
        c += [("The.Russia.House.1990.1080p.BluRay.x264-DON", {"x264 Tier 1"}, {"Foreign dub (RU/UA)"})]
        c += [(f"{base}.From.Russia.with.Love.1963.Russian.1080p.BluRay.x265-QxR", {T["qxr"]}, {"Foreign dub (RU/UA)"})]
        c += [(f"{base} (1981) RM4K (1080p BluRay x265 HEVC 10bit AAC 5.1 Tigole) [QxR]", {"Preferred edition", T["tigole"]},
               allx - {T["tigole"]})]
        c += [(f"{base}.2001.Extended.Edition.1080p.BluRay.x265-SARTRE", {"Preferred edition", T["sartre"]},
               allx - {T["sartre"]})]
        c += [(f"{base}.2001.Directors.Cut.1080p.BluRay.x265-Prof", {"Preferred edition"}, set())]
        c += [(f"{base}.2018.NON-IMAX.1080p.BluRay.x265-QxR", set(), {"Preferred edition"})]
        c += [(f"{base}.2018.Extended.Clip.1080p.WEB.x265-QxR", set(), {"Preferred edition"})]
        c += [(f"{base} RM 2019 1080p BluRay x265-QxR", set(), {"Preferred edition"})]
        c += [(f"{base}.2010.Hybrid.1080p.BluRay.x264-DON", {"Preferred edition"}, set())]
        c += [(f"{base}.1080p.WEBRip.x265-MeGusta", set(), allx | {"LQ groups (block)"})]
        c += [(f"{base}.1080p.WEB-DL.DDP5.1.H.264-ETHEL", {"x264 Tier 2"}, allx | {"x264 Bluray source"})]
        c += [(f"{base} 2002 1080p HMAX WEB-DL DDP 5 1 H 265-PiRaTeS", *only(T["midweb"]))]
        c += [(f"{base} 2009 Hybrid 1080p WEBRip x264-ZoroSenpai", {"LQ groups (last resort)"}, {"x264 Tier 1", "LQ groups (block)"})]
        c += [(f"{base}.2002.1080p.BluRay.x264-PiRaTeS", {"LQ titles (last resort)"}, {"LQ titles (block)", "LQ groups (block)"} | allx)]
        c += [(f"{base}.2018.1080p.BluRay.x264-OFT", {"LQ groups (last resort)"}, {"LQ groups (block)", "LQ titles (block)"} | allx)]
        c += [(f"{base}.2018.1080p.BluRay.x264-Rifftrax", {"LQ groups (block)"}, {"LQ groups (last resort)"})]
        c += [(f"{base}.2018.1080p.HDTS.x264-EVO", {"LQ titles (block)", "LQ groups (last resort)"}, set())]
        c += [(f"{base}.2019.1080p.WEB-DL.DDP5.1.H.264-SiGMA", {"x264 Tier 3"}, allx)]
        c += [(f"{base}.2019.1080p.BluRay.x264-HiSD", {"x264 Tier 2", "x264 Bluray source"}, allx)]
        c += [(f"{base}.2019.1080p.BluRay.x264-KIRA", {"LQ groups (last resort)"}, {"x264 Tier 1", "LQ groups (block)"})]
        c += [(f"{base}.2014.1080p.3D.BluRay.Half-SBS.x264.DTS-HD.MA.5.1-RARBG", {"3D (block)"}, set())]
        c += [("Step.Up.3D.2010.1080p.BluRay.x264-DON", {"x264 Tier 1"}, {"3D (block)"})]
        c += [(f"{base}.2024.1080p.WEB-DL.x264-NTb.exe", {"Suspicious release (block)"}, set())]
        c += [(f"{base}.2024.1080p.WEB-DL.DDP5.1.H.264-NTb", {"x264 Tier 1"}, {"Suspicious release (block)"})]
        c += [(f"{base} 2019 with Audio Description 1080p AMZN WEB-DL DDP5 1 H 264-Kitsune", {"Audio description", "x264 Tier 1"}, set())]
        c += [(f"{base} 2019 1080p AMZN WEB-DL DDP5 1 H 264-Kitsune", {"x264 Tier 1"},
               {"Audio description", "Dual audio (extra language)"})]
        c += [(f"{base}.2026.1080p.ATVP.WEB-DL.DDP5.1.ENG.Atmos.ITA.H265-TBK", {"Dual audio (extra language)"}, set())]
        c += [(f"{base} 1974 Theatrical 1080p BluRay x265 HEVC 10bit AAC 5 1 John Carpenter Dan O Bannon", set(),
               {"Dual audio (extra language)"})]
        c += [(f"{base}.1080p.BluRay.x265-YAWNTiC", *only(T["taoe"]))]
        c += [(f"{base}.1080p.BluRay.x265-jmux", *only(T["mid"]))]
        c += [(f"{base}.1080p.WEBRip.x265-NeoNoir", *only(T["compact2"]))]
        c += [("Avengers.Infinity.War.2018.1080p.BluRay.x265-RARBG", set(), allx)]
        c += [("Bone.Tomahawk.2015.1080p.BluRay.x265-RandomGroup", set(), allx)]
        c += [(f"{base}.1080p.BluRay.x264-REBORN", {"x264 Tier 1", "x264 Bluray source"}, allx | {"LQ groups (block)"})]
        c += [(f"{base}.1080p.WEB.H264-CRYPTIC", {"x264 Tier 2"}, allx | {"LQ groups (block)"})]
        c += [(f"{base}.1080p.WEBRip.x264-KyoGo", {"x264 Tier 3"}, allx | {"LQ groups (block)"})]
        c += [(f"{base}.1080p.WEB-DL.H.265-BiOMA", set(), allx | {"x264 Tier 3"})]
        c += [(f"{base}.1080p.WEB-DL.x265-Telly", {"LQ groups (last resort)"}, allx | {"LQ groups (block)"})]
        c += [(f"{base}.1080p.WEB-DL.H.264-CYPHER", {"LQ groups (block)"}, allx)]
        # restored: the rest of the old suite
        c += [(f"{base}.1080p.AMZN.WEB-DL.DDP5.1.H.265-FLUX", {T["trusted265"]}, (allx - {T["trusted265"]}) | {"x264 Tier 1"})]
        c += [(f"{base} 2019 4k to 1080p DSNP WEBrip x265 DDP5.1 D0ct0rLew[SEV]", {"Preferred edition", T["sev"]},
               allx - {T["sev"]})]
        c += [(f"{base}.2001.Director's Cut.REMASTERED.IMAX.1080p.BluRay.x265-QxR", {"Preferred edition"}, set())]
        c += [(f"{base}.2018.1080p.BluRay.x265-QxR", set(), {"Preferred edition"})]
        c += [(f"{base} (2002) RM (1080p BluRay x265 HEVC 10bit AAC 7 1 Tigole)", {"Preferred edition"}, set())]
        c += [(f"{base} (2001) RM REPACK (1080p BluRay x265 HEVC 10bit AAC 5 1 Tigole)", {"Preferred edition"}, set())]
        c += [(f"{base}.2009.1080p.MAX.WEB-DL.DDP.5.1.H.265-PiRaTeS", {T["midweb"]},
               {"LQ groups (block)", "LQ titles (block)", "LQ titles (last resort)", "x264 Tier 3"})]
        c += [(f"{base}.2018.1080p.BluRay.x264-YIFY", {"LQ groups (last resort)"}, {"LQ groups (block)", "LQ titles (block)"})]
        c += [(f"{base}.2018.1080p.BluRay.x265-RARBG", {"LQ groups (last resort)"}, {"LQ groups (block)", "LQ titles (block)"} | allx)]
        c += [(f"{base}.2018.1080p.WEB-DL.H264-EVO", {"LQ groups (last resort)"}, {"LQ groups (block)", "LQ titles (block)"})]
        c += [(f"{base}.2012.1080p.BluRay3D.AVC.DTS-HD.MA.5.1", {"3D (block)"}, set())]
        c += [(f"{base}.2012.1080p.BluRay.x265.10bit.KOR.ENG-Prof", {"Dual audio (extra language)", T["prof"]},
               allx - {T["prof"]})]
        c += [(f"{base}.1080p.BluRay.x265-BONE", *only(T["compact2"]))]
        c += [(f"{base}.1080p.WEB-DL.DDP5.1.H.265-DOLORES", *only(T["trusted265"]))]
        c += [(f"{base}.1080p.WEB-DL.H.264-HHWEB", {"LQ titles (block)", "x264 Tier 3"}, allx)]
        if cfg.get("remux") == "replace":
            c += [(f"{base}.1080p.BluRay.REMUX.AVC.DTS-HD.MA.5.1-FraMeSToR", {"Remux (block new)"}, allx)]
    else:
        ep, pack = f"{base}.S01E01.1080p.WEB", f"{base}.S01.1080p.WEB"
        c += [(f"{ep}Rip.x265-D0ct0rLew", *only(T["sev"]))]
        c += [(f"{base} S01E04 Pilot 1080p AMZN WebRip x265 DDP 5.1 Kira [SEV]", *only(T["sev"]))]
        c += [(f"{base}.S03E21.Yoshikage.Kira.Wants.to.Live.Quietly.1080p.BluRay.x265-RandomGroup", set(), allx)]
        c += [(f"{pack} (1080p BluRay x265 HEVC 10bit AAC 5.1 Tigole) [QxR]", *only(T["tigole"]))]
        c += [(f"{ep}.x265-RandomGroup", set(), allx)]
        c += [(f"{ep}.x265-edge2020", *only(T["compact"]))]
        c += [(f"{ep}.x265-dkore", *only(T["mid"]))]
        c += [(f"{ep}Rip.x265-TAoE", *only(T["taoe"]))]
        c += [("Russian.Doll.S01E01.1080p.NF.WEB-DL.DDP5.1.H.264-NTb", set(), {"Foreign dub (RU/UA)"})]
        c += [(f"{base} S01 [2023, WEB-DL 1080p] MVO (LostFilm) + Original (Eng)", {"Foreign dub (RU/UA)"}, allx)]
        c += [(f"{base}.S01E01.AD.1080p.WEB.H264-NTb", {"Audio description"}, set())]
        c += [(f"{base} S04E06 Bad Ad Man 1080p AMZN WEB-DL DDP5 1 H 264-Kitsune", set(), {"Audio description"})]
        c += [(f"{base}.S02E03.1080p.PMTP.WEB-DL.ENG.Atmos.ITA.DDP5.1.H264-TBK", {"Dual audio (extra language)"}, set())]
        c += [(f"{base}.S01E01.1080p.WEB.H264-ITA", set(), {"Dual audio (extra language)"})]
        c += [(f"{ep}.x265-ELiTE", *only(T["compact2"]))]
        c += [(f"{base}.S07E06.Into.Infinity.1080p.NF.WEB-DL.DDP5.1.H.265-RandomGroup", set(), allx)]
        c += [(f"{base}.S01E01.1080p.WEB-DL.H.264-KOGi", {"x264 Tier 1"}, allx | {"LQ groups (block)"})]
        c += [(f"{base}.S01E01.1080p.WEB-DL.H.264-AppleTor", {"LQ groups (block)"}, allx)]
        c += [(f"{base} - S02E01 - Episode 1 (1080p BluRay x265 Ghost).mkv", *only(T["qxr"]))]
        c += [(f"{base} - S01E01 - Pilot (1080p BluRay x265 Prof).mp4", *only(T["prof"]))]
        c += [(f"{base}.S01E01.1080p.WEB-DL.H.264-SPiRiT", {"LQ groups (block)"}, allx | {"x264 Tier 2"})]
        # restored: the rest of the old suite
        c += [(f"{base} Season 01 S01 2023 1080p AMZN UHD WebRip x265 DDP 5.1 Atmos Kira-SEV", *only(T["sev"]))]
        c += [(f"{pack}.BluRay.x265-edge2020", *only(T["compact"]))]
        c += [(f"{base}.S01E01.1080p.AMZN.WEB-DL.DDP5.1.H.265-FLUX", {T["trusted265"]},
               (allx - {T["trusted265"]}) | {"x264 Tier 1"})]
        c += [(f"{base}.S18.PLSUB.1080p.WEB-DL.DDP5.1.H.264-Ralf", {"Foreign dub (RU/UA)"}, allx)]
        c += [(f"{base}.S18E01.1080p.WEB-DL.DDP5.1.H.264-Ralf", set(), {"Foreign dub (RU/UA)"})]
        c += [(f"{base} S04E05 Dinosaurs with Audio Description 1080p AMZN WEB-DL DDP5 1 H 264-Kitsune",
               {"Audio description"}, set())]
        c += [(f"{base} S04E06 Episode 6 1080p AMZN WEB-DL DDP5 1 H 264-Kitsune", set(),
               {"Audio description", "Dual audio (extra language)"})]
        c += [(f"{base}.S01E01.1080p.WEB-DL.H.264-HHWEB", {"x264 Tier 3"}, allx | {"LQ groups (block)", "LQ titles (block)"})]
        if "fallback" in b.ladder() and cfg.get("fallback_season_pack") and not cfg.get("tier_names", {}).get("fallback"):
            c += [(f"{ep}.x265-UTR", set(), allx)]
            c += [(f"{pack}.x265-UTR", *only(T["fallback"]))]
        if cfg.get("tier_names", {}).get("fallback") == ["MeGusta"]:
            c += [(f"{ep}.h265-MeGusta", {T["fallback"]}, (allx - {T["fallback"]}) | {"LQ groups (block)"})]
        elif "megusta" in b.ladder():
            c += [(f"{ep}.h265-MeGusta", {T["megusta"]}, (allx - {T["megusta"]}) | {"LQ groups (block)"})]
    return c


def language_cases(app, lib):
    """release titles for one English-original and one foreign-original title from the library"""
    safe = re.compile(r"^[A-Za-z][A-Za-z ]{2,40}\Z")
    bad_words = {"ghost", "silence", "prof", "kira", "panda", "lion", "megusta", "hdr"} | SOURCE_TITLE_WORDS

    def pick(foreign):
        for it in lib:
            ol = (it.get("originalLanguage") or {}).get("name")
            if ol and (ol != "English") == foreign and safe.match(it.get("title") or "") \
                    and not ({w.lower() for w in it["title"].split()} & bad_words):
                return it, ol
        return None, None
    NOL, FD = "Not original language", "Foreign dub (RU/UA)"
    c = []
    for foreign in (False, True):
        it, ol = pick(foreign)
        if not it:
            continue
        t = it["title"].replace(" ", ".") + (f".{it['year']}" if app == "radarr" and it.get("year") else ".S01E01")
        if not foreign:
            c += [(f"{t}.1080p.NF.WEB-DL.DDP5.1.Atmos.H.264.DUAL-BiOMA", {"Dual audio (English title)"}, set()),
                  (f"{t}.GERMAN.DL.1080p.WEB.H264-CLASSiCAL", {NOL}, set()),
                  (f"{t}.FRENCH.1080p.WEB.H264-FRG", {NOL}, set()),
                  (f"{t}.1080p.WEB.H264.Rus.Eng-FRG", {NOL}, {FD}),
                  (f"{t}.MULTi.1080p.WEB.H265-FW", {FD}, set()),
                  (f"{t}.1080p.WEB.H264-ETHEL", set(), {NOL, FD})]
        else:
            c += [(f"{t}.1080p.NF.WEB-DL.DUAL.DDP5.1.H.264-FLUX", set(), {NOL, FD, "Dual audio (English title)"}),
                  (f"{t}.1080p.WEB.H264-NTb", set(), {NOL, FD}),
                  (f"{t}.{ol.upper()}.1080p.WEB.H264-NTb", set(), {NOL, FD}),
                  (f"{t}.ENGLISH.DUBBED.1080p.WEB.H264-NTb", set(), {NOL, FD}),
                  (f"{t}.{'SPANISH' if ol != 'Spanish' else 'FRENCH'}.1080p.WEB.H264-NTb", {NOL}, set())]
    return c


def large264_file_checks(model, name, cli, app, lib):
    """the size guard on files you own: one big legacy x264 file must carry it, one small one must not"""
    lim = model.d["large264"][app]["min"] * 1024 ** 3
    big = small = None

    def fits(f):
        """the format's other conditions (LEGACY264, 1080p, x264, not Remux) hold, so only its size decides: a
        2160p or x265 file never carries it, and a small one of those proved nothing about the size guard"""
        q = (f.get("quality") or {}).get("quality") or {}
        return (f.get("releaseGroup") or "").upper() == "LEGACY264" and q.get("resolution") in (None, 1080) and \
            file_codec(f) in ("x264", "?") and "remux" not in json.dumps(f.get("quality", {})).lower() and \
            not re.search(r"[xh][ ._-]?265|\bHEVC(\b|\d)", f.get("relativePath") or "", re.I)
    if app == "radarr":
        for m in lib:
            mf = m.get("movieFile") or {}
            if not fits(mf):
                continue
            sz = mf.get("size") or 0
            if big is None and sz > lim * 1.1:
                big = mf
            elif small is None and 0 < sz < lim * 0.8:
                small = mf
            if big and small:
                break
        get = lambda f: cli.get(f"/moviefile/{f['id']}") or {}
    else:
        for sr in [x for x in lib if x.get("id")][:80]:
            for f in cli.get(f"/episodefile?seriesId={sr['id']}") or []:
                if not fits(f):
                    continue
                sz = f.get("size") or 0
                if big is None and sz > lim * 1.1:
                    big = f
                elif small is None and 0 < sz < lim * 0.8:
                    small = f
            if big and small:
                break
        get = lambda f: cli.get(f"/episodefile/{f['id']}") or {}
    out = []
    for f, want, label in ((big, True, "big"), (small, False, "small")):
        if f is None:
            continue
        fr = get(f)
        has = "Large x264 (legacy import)" in {cf["name"] for cf in (fr.get("customFormats") or [])}
        out.append((f"{label} legacy x264 file {(f.get('size') or 0) / 1024 ** 3:.1f} GiB "
                    f"'{(f.get('relativePath') or '')[-60:]}' -> Large x264 {'yes' if has else 'no'}", has == want))
    return out, (None if big else f"no file labeled LEGACY264 over {model.d['large264'][app]['min']} GiB to test the "
                 "size guard on (label-files no-group labels files with no release group; run it, then verify again)")


def moved_group_cases(model, name, app, base, cases):
    """verify's parser cases with the owner's rank moves in mind: the hand-written cases name groups at their shipped
    rank, so a case naming a group the owner moved (for every library, or for this one) is left out, and each moved
    group gets one case of its own instead: an x265 release by it scores the rank it was moved to and no other x265
    rank (moved out of every x265 rank: none of them). A move to an x264 rank gets none (its x265 releases can score
    the HEVC-by-trusted-groups rank). -> (cases, [groups whose cases were replaced])"""
    used = [(g, m["to"]) for g, m in ((getattr(model, "rank_moves", None) or {}).get("moves") or {}).items()
            if g not in {x for x, _, _ in getattr(model, "moves_skipped", None) or []}]
    lib_skip = {x for x, _, _ in (getattr(model, "library_skipped", None) or {}).get(name) or []}
    lib = model.library_moves(name) if hasattr(model, "library_moves") else {}
    used = [(g, t) for g, t in used if g.lower() not in {x.lower() for x in lib}] + \
        [(g, m["to"]) for g, m in lib.items() if g not in lib_skip]
    if not used:
        return cases, []
    d = library_model(model, name).d
    pats = [d["group_aliases"].get(g, re.escape(g)) for g, _ in used]
    hit = re.compile(r"(?<![A-Za-z0-9])(?:" + "|".join(pats) + r")(?![A-Za-z0-9])", re.I)
    out = [c for c in cases if not hit.search(c[0])]
    R = Builder(model, name).build()
    T = R["tier_cf"]
    allx = set(T.values())
    for g, t in used:
        if t not in T and t not in ("none", "lq"):
            continue
        src = {"web": "WEBRip", "bluray": "BluRay"}.get((d["x265_tiers"].get(t) or {}).get("source"), "BluRay")
        title = f"{base}.1080p.{src}.x265-{g}" if app == "radarr" else f"{base}.S01E01.1080p.{src}.x265-{g}"
        keep = {T[t]} if t in T else set()
        out.append((title, keep, allx - keep))
    return out, [g for g, _ in used]


# verify's warning for a Managed library with nothing in it whose parser lists no format without a title (verified.json
# "empty"): the sweep leaves it out
EMPTY_LIBRARY_WORDS = ("no title in it yet, and its parser lists no format without one, so its release names weren't "
                       "tested. The upgrade search leaves this library alone until it has a title and a later check passes "
                       "with it")
# an empty library is tested with a title no library has: Sonarr 4's parser lists the formats without a matching series
# (a real 4.0.20 passed the same 58 checks either way). Whether an app does is asked each time (parser_needs_a_title)
INVENTED_TITLES = ("Quillbramble Harrow", "Tandle Wickmoor", "Orrin Vashbeck")


def parser_needs_a_title(cli, cases):
    """an empty library: True when the app lists no format at all for a release name that must match one (its parser
    looks at formats only for a title it has), so nothing can be tested there"""
    title = next((t for t, must, _not in cases if must), None)
    return title is None or not (cli.get("/parse?title=" + urllib.parse.quote(title)) or {}).get("customFormats")


def cmd_verify(model, args):
    """the config check. An app that stops answering in the middle is that library's failure, said as when it didn't
    answer at the start (the service then checks again); any other error is still a crash"""
    fails, at = [], []
    try:
        return verify_run(model, args, fails, at)
    except Exception as e:                 # noqa: BLE001  re-raised unless it is an app that gave no answer
        if not at or not (isinstance(e, NO_ANSWER_ERRORS) or gateway_answer(e)):
            raise
        fails += [f"{n}: configured but not reachable" for n in at + getattr(model, "unreachable", [])]
        code = re.search(r"HTTP \d+", str(e)) if gateway_answer(e) else None
        print(f"\n  note  {at[0]} stopped answering in the middle of the check, so the rest was not checked: "
              f"{code.group() if code else connect_error_words(e, lib_app_name(model, at[0]))}")
    for f in fails:
        print("  FAIL  " + f)
    lock_sweep(model)
    print(f"VERIFY FAILED - the sweep is locked. Why: {fails[0]}" +
          (f" (and {len(fails) - 1} more)" if len(fails) > 1 else ""))
    return 1


def verify_run(model, args, fails, at):
    """cmd_verify's own run. fails: its failures so far; at: [the library it is reading]"""
    banner(model, "verify")
    clients = connect(model, args.only, need_all_listed=not args.only)
    inconclusive, checks, untested, warns = [], 0, [], []
    empty, tested = {}, []          # a Managed library with no title in it (what to say if it's the only one), and
                                    # those whose release names were tested
    rollout_pending, lives, waiting, updating, to_lossless, from_lossless, to_keep = [], {}, {}, {}, {}, {}, {}
    rank_hits = {}                  # what rank_notes matched, for the next library with the same formats
    for n, (cli, app, ver) in clients.items():
        if model.protected(n) or model.inst(n)["mode"] not in ("tiered", "addon"):
            continue
        at[:] = [n]
        addon = model.inst(n)["mode"] == "addon"
        # fail closed: a move the owner made for this library alone that can't be laid on leaves its formats at the
        # ranks every library uses, which is not what the owner asked for
        for g, t, why in (getattr(model, "library_skipped", None) or {}).get(n) or []:
            fails.append(f"{n}: your rank move of {g} to {t} for this library can't be used: {why}. Take it out on "
                         "Ranks (or move the group elsewhere for this library), then plan and Apply")
        live = read_live(cli, app)
        lives[n] = live
        R = Builder(model, n).build()
        f = invariants(model, n, R, live["cfs"], live["profiles"]) + resource_invariants(n, R, live)
        ops, _ = plan_instance(model, n, app, live)
        if ops.get("unproven"):
            fails.append(unproven_words(n, ops, False))
            continue
        # 1.1.3: a library that never had its first full Apply can't pass yet: its missing formats and scores are said
        # as waiting (the sweep stays locked), never as failures. What the config itself gets wrong still fails
        wait = setup_waiting(model, n, R, live, ops)
        moving = [] if wait else lossless_waiting(model, n, app, live, ops)
        if moving:                      # 1.2.7: counted apart; whatever else differs still fails below
            to_lossless[n], ops = len(moving), ops_without_moves(ops, moving)
        leaving = [] if wait else lossless_leaving(model, n, app, live, ops)
        if leaving:                     # 1.3.1: the way back, the same
            from_lossless[n], ops = len(leaving), ops_without_moves(ops, leaving)
        # 1.2.8: a move that is held is no change to apply, but the title is where its file can be replaced all the same: it
        # waits like the others (queue cleaning's pause), and one that belongs in Keep is said in the result
        held = ops.get("held_kinds") or {}
        if held.get("Lossless") and not wait:
            to_lossless[n] = to_lossless.get(n, 0) + held["Lossless"]
        if held.get("Keep") and not wait:
            to_keep[n] = held["Keep"]
        # 1.1.6: out of step only because of an update of ours: said as waiting for Apply, never as a failure
        upd = None if wait else update_waiting(model, n, app, live, ops, R)
        if wait:
            waiting[n] = wait
            own = set(tiered_score_invariants(model, n, R)) if R.get("mode") == "tiered" else set()
            f = [x for x in f if x in own]
        elif upd:
            updating[n], f = upd["count"], upd["fails"]
        elif count_ops(ops):
            f.append(f"{n}: live differs from desired ({count_ops(ops)} change(s)); run plan + apply first"
                     + (f". It is only the delete of {_few([p['name'] for p in ops['profile_delete']])}: if an Apply just left it, "
                        "take it off the library's delete_profiles, or change what uses it in the app"
                        if len(ops["profile_delete"]) == count_ops(ops) else ""))
        fails += f
        # X9, the file marker (1.0.9): between the rollout's rounds (P1) a, b and d; after round 2 (P2) all of them
        stage = (ops.get("rollout") or {}).get("stage")
        pending_cfs = set()
        if stage in ("P1", "P2"):
            print(f"\n===== {n} (file marker{', rollout round 2 of 2 pending' if stage == 'P1' else ''})")
            x9 = file_marker_checks(model, n, cli, app, live, R, parts="abd" if stage == "P1" else "abcdef")
            for label, ok in x9["checks"]:
                checks += 1
                print(f"  [{'ok' if ok else 'FAIL':4}] {label}")
                if not ok:
                    fails.append(f"{n}: file marker (X9) - {label}")
            untested += [f"{n}: {x}" for x in x9["notes"]]
            if stage == "P1":
                why = None if upd else rollout_held_changes(model, n, live, R)
                if why:
                    fails.append(why)
                rollout_pending.append(n)
                warns.append(f"ROLLOUT: {UPDATE_WORDS} on {n}: plan and Apply" if (ops.get("rollout") or {}).get("update")
                             else f"ROLLOUT: round 2 of 2 pending on {n}: plan and Apply again")
                # the formats round 2 adds aren't there yet: the parser cases don't ask for them
                pending_cfs = set(marker_formats(R)) - {c.get("name") for c in live["cfs"] if isinstance(c, dict)}
        if wait:                     # no format to test a release name against yet
            continue
        # 1.1.0 (decision 4b): own formats past the room, formats only in the arr among them (never a failure)
        own_room_count(model, n, R, ops)
        warns += own_room_warnings(n, ops.get("own_room"))
        for w in own_room_notes(n, ops.get("own_room")):
            print(f"  note  {w}")
        for w in rank_note_lines(model, n, R, rank_hits):  # 1.2.5: said here only, they never change what the check finds
            print(f"  note  {w}")
        # 1.1.3 (U4-02): a format of the owner's that stops every x265 grab: a warning, never a failure
        warns += [f"{n}: {w}" for w in (x265_blocked_words(r, app) for r in ops.get("foreign_scored") or []) if w]
        sp = model.inst(n).get("score_profiles")
        warns += [f"{n}: {w}" for w in profile_resolution_warnings(
            app, live["profiles"], [x for x in sp if isinstance(x, str)] if isinstance(sp, list) else None)]
        warns += [f"{n}: {w}" for w in remux_first_warnings(model.inst(n), app, live["profiles"])]
        warns += [f"{n}: {w}" for w in ops.get("held_moves") or []]
        warns += [f"{n}: {w.lstrip('! ')}" for w in uhd_profile_notes(model.inst(n), app, live["profiles"])
                  + unmanaged_notes(model, n, R, live["cfs"], live["profiles"]) if w.startswith("!!")]
        lib = live["items"]
        what = "movie" if app == "radarr" else "series"
        it = plain_test_title(lib or [{"title": t, "year": 2019} for t in INVENTED_TITLES], R)
        if not it:
            inconclusive.append(
                f"{n}: no plain library title to test with ({len(lib)} {what} in the library). verify asks Radarr/Sonarr's "
                f"own parser about release names built from one {what} you have, so it can't run on "
                "titles that aren't plain letters and spaces, or that hold a word a source or a format is read from: "
                f"add one {what} with a plain English title (e.g. from Add New, unmonitored is fine) and run verify again")
            continue
        base = it["title"].replace(" ", ".") + (f".{it['year']}" if app == "radarr" and it.get("year") else "")
        print(f"\n===== {n} (" + (f"test title: {it['title']})" if lib else
                                 f"no {what} in it yet; test title, made up: {it['title']})"))
        cases, seen = [], set()
        # the owner's own checks (instances.<name>.verify_cases), e.g. for formats made by hand for one show
        extra = [(c["title"], set(c.get("must") or []), set(c.get("not") or [])) for c in model.inst(n).get("verify_cases") or []
                 if not str(c.get("title", "")).startswith("_")]
        if addon:
            ep = "" if app == "radarr" else ".S01E01"
            res = "2160p" if is_4k(n, model) else "1080p"
            mine = set(R["cfs"]) - set(R.get("pack_cfs") or ())
            base_cases = [(f"{base}{ep}.{res}.NF.WEB-DL.ITA.ENG.DDP5.1.DV.HDR.H.265-GRP", {"Dual audio (extra language)"}, set()),
                          (f"{base}{ep}.{res}.AMZN.WEB-DL.ENG.ITA.DDP5.1.H.265-GRP", {"Dual audio (extra language)"}, set()),
                          (f"{base}{ep}.{res}.WEB-DL.DDP5.1.Atmos.DV.HDR.H.265-GRP", set(), mine)]
        else:
            base_cases, moved = moved_group_cases(model, n, app, base, verify_cases(model, n, app, base) +
                                                  regression_cases(model, n, app, base))
            if moved:
                print(f"  your rank moves: the cases for {', '.join(moved[:8])}{' …' if len(moved) > 8 else ''} check "
                      "the rank you moved them to")
        if R.get("pack"):
            base_cases += [(r[0].format(base=base), set(r[1]), set(r[2]))
                           for r in model.d["packs"][R["pack"]].get("verify", {}).get(app, [])]
            # a pack drops some guards (anime: no dual-audio blocks): skip the cases that need a format it lacks
            base_cases = [(t, must, mustnot & set(R["cfs"])) for t, must, mustnot in base_cases + language_cases(app, lib)
                          if must <= set(R["cfs"])]
        off = set(ADDON_LANGUAGE) - set(R["cfs"])          # features.language_guards: false
        for case in (base_cases + ([] if R.get("pack") else language_cases(app, lib)) + extra):
            if pending_cfs and case[1] & pending_cfs:
                case = (case[0], case[1] - pending_cfs, case[2])
            if off and case[1] & off:
                continue
            if off:
                case = (case[0], case[1], case[2] - off)
            if case[0] not in seen:
                seen.add(case[0])
                cases.append(case)
        if not lib and parser_needs_a_title(cli, cases):       # decided below: it locks everything only when nothing
            empty[n] = (                                       # else was tested
                f"{n}: no plain library title to test with (0 {what} in the library), and its parser lists no format "
                f"without one: add one {what} with a plain English title (e.g. from Add New, unmonitored is fine) and "
                "run verify again")
            continue
        tested.append(n)
        if not lib:
            untested.append(f"{n}: no {what} in it yet, so its release names were tested with a made-up title; the "
                            "language checks wait for a real one")
        if not addon and model.inst(n).get("large264", True):
            res, note = large264_file_checks(model, n, cli, app, lib)
            for label, ok in res:
                checks += 1
                print(f"  [{'ok' if ok else 'FAIL':4}] {label}")
                if not ok:
                    fails.append(f"{n}: size guard - {label}")
            # a library with no big LEGACY264 file has nothing the size guard could touch yet: the guard's own
            # release-title cases still run below, so this is said, not a failure (else verify could never pass)
            if note and model.inst(n).get("primary"):
                untested.append(f"{n}: {note}")
        for title, must, mustnot in cases:
            checks += 1
            res = cli.get("/parse?title=" + urllib.parse.quote(title)) or {}
            got = {cf["name"] for cf in (res.get("customFormats") or [])}
            miss, extra = must - got, got & mustnot
            tiers = sorted(got & set(R["tier_cf"].values()))
            bad = miss or extra or len(tiers) > 1
            if bad and upd and (miss | extra) <= upd["formats"] and len(set(tiers) - upd["formats"]) <= 1:
                # only formats this version writes differently: the check after Apply judges this name
                print(f"  [wait] {title}")
                continue
            print(f"  [{'FAIL' if bad else 'ok':4}] {title}")
            if bad:
                print(f"         formats: {sorted(got)}  missing: {sorted(miss)}  unexpected: {sorted(extra)}")
                fails.append(f"{n}: {title}")
    # 1.1.6 (the owner's answer, 2026-12-24): a library with no title in it yet locks only its own searches. Everything
    # else about it was checked above (its formats, scores and settings), and any other failure anywhere still locks all
    if not tested:
        inconclusive += [empty.pop(n) for n in sorted(empty)]
    warns += [f"{n}: {EMPTY_LIBRARY_WORDS}" for n in sorted(empty)]
    fails += [f"{n}: configured but not reachable" for n in getattr(model, "unreachable", [])]
    ro_down = list(getattr(model, "unreachable_ro", None) or [])
    for n in ro_down:
        untested.append(f"{n} (Read only) was not read: " + connect_error_words(
            (getattr(model, "connect_errors", None) or {}).get(n) or "not reachable", lib_app_name(model, n)))
    has_managed = any(isinstance(ic, dict) and ic.get("mode") != "protect"
                      for ic in (model.c.get("instances") or {}).values())
    nothing_to_check = False
    if not checks and not fails and not inconclusive and not waiting and not updating and not (not args.only and sweep_protected(model) and
                                                              not has_managed):
        # 0 checks is a failure: it says why, never a bare VERIFY FAILED. Not when no library is Managed and at least
        # one answered: a setup that only watches has nothing to check (below; no pass, the sweep stays locked)
        nothing_to_check = not has_managed and bool(clients)
        if not nothing_to_check:
            fails.append("no library answered, so nothing was checked" if ro_down and not clients else
                         "no Managed library was read, so nothing was checked")
    if not args.only:
        # 1.1.1: the config review for the page's To fix (config-review.json); it only reads, says nothing here and
        # never changes verify's verdict
        try:
            config_review_save(model, clients, lives)
        except Exception:                      # noqa: BLE001
            pass
    print(f"\n{checks} parser checks, {len(fails)} failures, {len(inconclusive)} inconclusive")
    for f in fails:
        print("  FAIL  " + f)
    for n, c in sorted(updating.items()):
        print(f"  wait  {n}: live differs from desired ({c} change(s)); only this version's own changes, run plan + apply")
    for f in inconclusive:
        print("  ??    " + f)
    for f in untested:
        print("  note  " + f)
    for n, c in sorted(to_lossless.items()):
        print(f"  note  {n}: {lossless_waiting_words({n: c})}. The upgrade search leaves {'it' if c == 1 else 'them'} alone until then")
    for n, c in sorted(from_lossless.items()):
        print(f"  note  {n}: {lossless_leaving_words({n: c})}. The upgrade search leaves {'it' if c == 1 else 'them'} alone until then")
    for f in warns:
        # 1.0.8: the profile's own order, not a format, ranks resolution: a warning that never fails verify
        print("  warn  " + f)
    # a config whose every library is protected, with sweep.protected_libraries set (the upgrade search only, no
    # formats of this tool anywhere): there is nothing to check, and that is a pass for exactly that config
    search_only = (not checks and not fails and not inconclusive and not args.only and sweep_protected(model) and
                   not any(isinstance(ic, dict) and ic.get("mode") != "protect"
                           for ic in (model.c.get("instances") or {}).values()))
    if search_only:
        print("  note  no managed library: this tool writes no format or profile anywhere; the sweep may search "
              "only the libraries in sweep.protected_libraries")
    for n, w in sorted(waiting.items()):
        print(f"  note  {n}: {SETUP_WAITING_WORDS[w]}, so its formats and scores were not checked")
    if updating and not fails and not inconclusive:
        lock_sweep(model)                  # as after a failure: only a pass after Apply unlocks the sweep
        print(f"VERIFY WAITING - the sweep is locked until you apply: {update_waiting_line(updating)}. "
              "Next: plan, then apply")
        return 1
    if waiting and not fails and not inconclusive:
        # locked exactly as after a failure: only a pass after the last part unlocks the sweep
        lock_sweep(model)
        print(f"VERIFY WAITING - the sweep is locked until setup is applied: {setup_waiting_line(waiting)}. "
              "Next: plan, then apply")
        return 1
    if nothing_to_check:
        # neither passed nor failed: locked exactly as after a failure, and no verified.json
        lock_sweep(model)
        print("VERIFY NOT NEEDED - the sweep stays locked: no library is Managed, so there is nothing to check. For "
              "better files, make one Managed on Settings → Libraries, then plan and Apply")
        return 1
    if fails or inconclusive or (not checks and not search_only):
        # an earlier pass must not keep the sweep unlocked once a verify fails
        lock_sweep(model)
        # the first reason rides on the summary line, so a page that shows only that line says why
        why = (fails or inconclusive or ["nothing was checked"])[0]
        print(f"VERIFY FAILED - the sweep is locked. Why: {why}" + (f" (and {len(fails) + len(inconclusive) - 1} more)"
                                                                   if len(fails) + len(inconclusive) > 1 else ""))
        return 1
    checked = sorted(n for n in clients if not model.protected(n) and model.inst(n)["mode"] in ("tiered", "addon")
                     and n not in empty)
    # rollout_pending: libraries between the file marker's two rounds. Apply drops this file, so a pass from round 1
    # never stands for round 2 (desired_hash is computed offline, without the live stage)
    write_json_atomic(state_path(model, "verified.json"),
                      dict({"at": now().isoformat(), "desired_hash": desired_hash(model), "instances": checked,
                            "parts": desired_hash_parts(model)},
                           **({"rollout_pending": sorted(rollout_pending)} if rollout_pending else {}),
                           **({"to_lossless": to_lossless} if to_lossless else {}),
                           **({"from_lossless": from_lossless} if from_lossless else {}),
                           **({"to_keep": to_keep} if to_keep else {}),
                           **({"empty": sorted(empty)} if empty else {})))
    setup_done_mark(model, [n for n in checked if n not in rollout_pending])
    # an empty library's formats and scores matched too: its next update can be said as an update
    last_match_mark(model, {n: lives[n] for n in checked + sorted(empty) if n not in rollout_pending})
    but = (f" ({lossless_waiting_words(to_lossless)})" if to_lossless else "") + \
        (f" ({lossless_leaving_words(from_lossless)})" if from_lossless else "") + \
        (f" ({keep_held_words(sum(to_keep.values()))})" if to_keep else "") + \
        (f" (empty, not searched yet: {', '.join(sorted(empty))})" if empty else "")
    if rollout_pending:
        print("VERIFY PASSED - sweep unlocked for this exact tool/data/config (rollout round 2 pending: "
              f"{', '.join(sorted(rollout_pending))})" + but)
        return 0
    print("VERIFY PASSED - sweep unlocked for this exact tool/data/config." + but)
    return 0


def drift_key_thing(key):
    """the live_things name a drift key is about: "profile 'X': cutoff" -> "profile 'X'", "delay profile …" -> all of
    them (one hash)"""
    if key.startswith("format '"):
        return key[:-len(" (missing)")] if key.endswith("' (missing)") else key
    if key.startswith("profile '"):
        return key.split("': ", 1)[0] + "'"
    return next((t for w, t in (("quality size", "quality sizes"), ("media management", "media management"),
                                ("delay profile", "delay profiles"), ("release profile", "release profiles"))
                 if key.startswith(w)), key)


def drift_moved_keys(model, name, live, keys):
    """1.1.6: of the things that differ, those that changed in the arr since the library last matched (last_match).
    The rest are out of step because our side moved (an update, a setting not applied yet), so they say nothing about
    another tool. With no record nothing is known to have moved"""
    rec = last_match(model, name)
    now_ = live_things(live) if rec else {}
    return {k for k in keys if rec and rec["things"].get(drift_key_thing(k)) != now_.get(drift_key_thing(k))}


def drift_keys(ops):
    """the things that differ, by name: what came back after a fix is what another tool keeps writing"""
    out = {f"format '{u['old_name']}'" for u in ops["cf_update"]}
    out |= {f"format '{c['name']}' (missing)" for c in ops["cf_create"]}
    for p in ops["profile_update"]:
        for ch in p.get("changes") or []:
            ch = str(ch)
            out.add(f"profile '{p['name']}': {(ch.rsplit(': ', 1)[0] if ' -> ' in ch else ch)[:60]}")
    if ops["qdef_update"]:
        out.add("quality sizes")
    out |= {f"profile '{p['name']}': quality sizes" for p in ops.get("size_update") or []}
    out |= {f"quality size {q['quality']}" for q in ops.get("qsize_update") or []}
    out |= {f"profile '{p['name']}': quality size {r['quality']}" for p in ops.get("qsize_profile_update") or []
            for r in p["sizes"]}
    if ops["mm_update"]:
        out |= {f"media management {k}" for k in ops["mm_update"]}
    for d in ops.get("delay_profiles") or []:
        out |= {f"delay profile {d['label']}: {str(c).split(':', 1)[0]}" for c in d["changes"]}
    for r in ops.get("release_profiles") or []:
        out |= {f"release profile '{r['name']}': {str(c).split(':', 1)[0]}" for c in r["changes"]}
    return out


def drift_differs(n, ops, live, back):
    """1.1.9: one short mark for each thing that differs in a library, made from its name and how it is in the arr now.
    To fix ties a Hide to them: the same edit stays hidden, a new one or another value shows. back: what another tool is
    probably writing (writer_suspects). -> (the marks, whether each thing count_ops counts has one)"""
    now_ = live_things(live)
    out = {("another tool", k) for k in back}
    if count_ops(ops):
        out |= {(k, str(now_.get(drift_key_thing(k)))) for k in drift_keys(ops) if not k.startswith("profile '")}
        out |= {(f"format '{c['name']}'", str(now_.get(f"format '{c['name']}'"))) for c in ops["cf_delete"]}
        out |= {(f"profile '{p['name']}'", str(ch).rsplit(" -> ", 1)[0]) for p in ops["profile_update"]
                for ch in p.get("changes") or []}
        out |= {(k, str(p.get("name"))) for k in ("profile_create", "profile_delete") for p in ops[k]}
        out |= {(k, stable_hash({x: m.get(x) for x in ("id", "title", "from")})) for k in ("moves", "unmonitor")
                for m in ops.get(k) or []}
        out |= {("size", stable_hash(p)) for k in ("size_update", "qsize_profile_update") for p in ops.get(k) or []}
    every = all(p.get("changes") for k in ("profile_update", "delay_profiles", "release_profiles") for p in ops.get(k) or [])
    return hide_marks([n, *x] for x in out), every


def writer_suspects(hist, n, keys, now_ts=None):
    """hist {instance: {key: {"episodes", "open", "last"}}}: an episode starts when a key drifts after it was right.
    -> keys that drifted back two or more times"""
    now_ts = now_ts or time.time()
    h = hist.setdefault(n, {})
    for k in keys:
        e = h.setdefault(k, {"episodes": 0, "open": False, "last": None})
        if not e["open"]:
            e["episodes"] += 1
            e["open"] = True
        e["last"] = now_ts
    for k, e in h.items():
        if k not in keys:
            e["open"] = False
    return sorted(k for k in keys if h[k]["episodes"] >= 2)


# drift's fixed words for a Managed library whose key was refused (HTTP 401/403), apart from "configured but not
# reachable" (down, timed out, the wrong app on that port)
DRIFT_KEY_REFUSED = "configured, but its key was refused (not reachable)"
# drift's line of each Managed library's result: "  by library: radarr clean, sonarr found edits, kids not reachable"
DRIFT_BY_LIBRARY = "  by library: "
DRIFT_LIB_RESULTS = ("clean", "found edits", "waits for setup", "waits for Apply", "a move waits", "a move to Keep is held", "not reachable", "key refused")
# drift-history.json's shape. A file without it (before 1.1.6) counted our own updates as another tool's writes: its
# counts start again, once
DRIFT_HISTORY_V = 2


def writer_suspect_line(n, app, back, times, guards=()):
    """drift's line for what came back after being fixed: another tool syncing the library, or (1.1.2, 56) a hand
    edit in the arr, which the next Apply puts back. The page reads its start ("<lib>: another tool is probably
    writing", DRIFT_WRITER_RX), so that stays. guards: a Language guards only library's own formats: its other tool is
    there on purpose, so it is kept and given these"""
    if guards:
        return (f"{n}: another tool is probably writing this library: {', '.join(back[:4])}"
                f"{' …' if len(back) > 4 else ''} came back after being fixed ({times} times). Keep that tool, and add these "
                f"guard formats to its config with their scores, or to what its score reset leaves alone: {', '.join(guards)}. "
                f"Or it was changed by hand in {arr_word_of(app)}: the next Apply puts Optimizearr's value back.")
    return (f"{n}: another tool is probably writing this library: {', '.join(back[:4])}"
            f"{' …' if len(back) > 4 else ''} came back after being fixed ({times} times). If a tool syncs it, stop "
            f"its schedule for this library. Or it was changed by hand in {arr_word_of(app)}: the next Apply puts "
            "Optimizearr's value back, so make the change in Optimizearr instead (a score override or a rank's place, "
            "on Changes or the Ladder).")


def cmd_drift(model, args):
    banner(model, "drift")
    clients = connect(model, args.only)
    problems, waiting, updating, matched, to_lossless, from_lossless = [], {}, {}, {}, {}, {}
    hp = state_path(model, "drift-history.json")
    try:
        with open(hp) as fh:
            hist = json.load(fh)
        hist = hist["libraries"] if isinstance(hist, dict) and hist.get("version") == DRIFT_HISTORY_V and \
            isinstance(hist.get("libraries"), dict) else {}
    except (OSError, ValueError):
        hist = {}
    # for To fix's Hide: library -> drift_differs; and the lines those marks stand for (their numbers change with no
    # new thing). Every other line gets a mark of its own words, below: none is ever left out
    differs, marked = {}, set()
    by_lib = {}                  # each Managed library's own result: queue cleaning holds "not an upgrade" per library
    for n, (cli, app, ver) in clients.items():
        if model.protected(n):
            continue
        before = len(problems)
        live = read_live(cli, app)
        ops, R = plan_instance(model, n, app, live)
        if ops.get("unproven"):
            problems.append(unproven_words(n, ops, False))
            by_lib[n] = "found edits"
            continue
        f = invariants(model, n, R, live["cfs"], live["profiles"]) + resource_invariants(n, R, live)
        wait = setup_waiting(model, n, R, live, ops)
        if wait:
            # 1.1.3: never fully applied, so nothing was edited: said as waiting. Queue cleaning's "not an upgrade" hold
            # stays on it (1.3.0, U9-6: under its own name)
            waiting[n] = wait
            by_lib[n] = "waits for setup"
            if not (model.inst(n) or {}).get("score_profiles"):
                for x in f:
                    if "no quality profile carries format scores" in x:
                        print("  note: " + x)
            continue
        moving = lossless_waiting(model, n, app, live, ops)
        if moving:                      # 1.2.7: nobody edited anything; whatever else differs is said below
            to_lossless[n], ops = len(moving), ops_without_moves(ops, moving)
        leaving = lossless_leaving(model, n, app, live, ops)
        if leaving:                     # 1.3.1: the way back, the same
            from_lossless[n], ops = len(leaving), ops_without_moves(ops, leaving)
        held = (ops.get("held_kinds") or {}).get("Lossless")
        if held:                        # 1.2.8: its move is held, and the movie waits all the same (verify counts it too)
            to_lossless[n] = to_lossless.get(n, 0) + held
        upd = update_waiting(model, n, app, live, ops, R)
        if upd:
            # 1.1.6: only an update of ours, the same test as verify's: nobody edited anything, no other tool wrote
            updating[n] = upd["count"]
            problems += upd["fails"]
            by_lib[n] = "found edits" if upd["fails"] else "waits for Apply"
            continue
        if count_ops(ops):
            problems.append(f"{n}: {count_ops(ops)} difference(s) from desired state")
        ro = ops.get("rollout") or {}
        if ro.get("held") and ro.get("update"):
            # a library past the 1.0.9 rollout whose update adds formats that rely on the marker: not "round 2"
            problems.append(f"{n}: {UPDATE_WORDS}: plan and Apply")
        elif ro.get("held"):
            # between the file marker's rounds: never "no drift" until round 2 is applied
            problems.append(f"{n}: rollout round {'1 of 2' if ro.get('stage') == 'P0' else '2'} pending (changes "
                            "pending: plan and Apply again)")
        # the same thing drifting back after every fix is another tool writing (Recyclarr's
        # reset_unmatched_scores, Configarr, Profilarr, Notifiarr sync), or a hand edit in the arr (1.1.2, 56: the
        # owner changed a score in Sonarr by hand, twice, and only "another tool" was named)
        back = writer_suspects(hist, n, drift_moved_keys(model, n, live, drift_keys(ops)))
        if back:
            said = writer_suspect_line(n, model.inst(n).get("app"), back, max(hist[n][k]['episodes'] for k in back),
                                       sorted(R["cfs"]) if model.inst(n).get("mode") == "addon"
                                       and not model.inst(n).get("pack") else ())
            problems.append(said)
        problems += f
        by_lib[n] = "clean" if len(problems) == before else "found edits"
        got, every = drift_differs(n, ops, live, back)
        if got:
            differs[n] = got
            marked |= {x for x in problems[before:] if every and x.startswith(f"{n}: {count_ops(ops)} difference(s) ")
                       or back and x == said}
        if by_lib[n] == "clean":
            matched[n] = live
            if n in to_lossless or n in from_lossless:    # queue cleaning's "not an upgrade" stays held there, as before 1.2.7
                by_lib[n] = "a move waits"
            elif (ops.get("held_kinds") or {}).get("Keep"):              # 1.3.0 (opt-1000 c): never said as a move to Lossless
                by_lib[n] = "a move to Keep is held"
    errs = getattr(model, "connect_errors", None) or {}
    for n in getattr(model, "unreachable", None) or []:
        # a refused key is said apart from an app that's down: it is a real problem, never "only unreachable"
        if connect_key_refused(errs.get(n)):
            problems.append(f"{n}: {DRIFT_KEY_REFUSED}")
            by_lib[n] = "key refused"
        else:
            problems.append(f"{n}: configured but not reachable")
            by_lib[n] = "not reachable"
    ro_down = list(getattr(model, "unreachable_ro", None) or [])
    for n in ro_down:
        print(f"  note: {n} (Read only) not read: {connect_error_words(errs.get(n) or 'not reachable', lib_app_name(model, n))}")
    if ro_down and not clients and not problems:
        # nothing was compared: "no drift" would read as "all fine"
        problems.append("no library could be read: " + "; ".join(
            f"{n}: {connect_error_words(errs.get(n) or 'not reachable', lib_app_name(model, n))}" for n in ro_down))
    rest = hide_marks(collections.Counter(x for x in problems if x not in marked).items())
    if rest:
        differs[""] = rest
    write_json_atomic(hp, {"version": DRIFT_HISTORY_V, "libraries": hist, "differs": differs})
    last_match_mark(model, matched)
    # service.py alerts on drift itself (once a day at most); without this, every 6-hourly run would alert too
    url = None if os.environ.get("ARRTOOL_NO_NOTIFY") else (model.c.get("notify") or {}).get("ntfy_url")
    if by_lib:
        # one line, before the result: the service reads it for queue cleaning's per-library "not an upgrade" hold
        print(DRIFT_BY_LIBRARY + ", ".join(f"{n} {v}" for n, v in sorted(by_lib.items())))
    if problems and updating:
        print(f"  note: {update_waiting_line(updating)}: nobody edited those")
    if problems:
        print("DRIFT:\n  " + "\n  ".join(problems))
        if url:
            try:
                urllib.request.urlopen(urllib.request.Request(url, data=("arrtool drift: " + "; ".join(problems[:5])).encode(),
                                                              method="POST", headers={"User-Agent": f"Optimizearr/{VERSION}"}),
                                       timeout=20)
            except Exception as e:
                print(f"  (notify failed: {redact(e)})")
        return 1
    if updating:
        print(f"DRIFT WAITING - nobody edited anything: {update_waiting_line(updating)}. Next: plan, then apply")
        return 1
    if waiting:
        print(f"DRIFT WAITING - nothing to compare until setup is applied: {setup_waiting_line(waiting)}. "
              "Next: plan, then apply")
        return 1
    print("no drift: live matches desired state and all invariants hold"
          + (f". {lossless_waiting_words(to_lossless)}" if to_lossless else "")
          + (f". {lossless_leaving_words(from_lossless)}" if from_lossless else ""))
    return 0


