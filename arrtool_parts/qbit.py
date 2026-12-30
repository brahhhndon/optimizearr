# Part of arrtool.py: arrtool.py runs this file into its own namespace, in the order its PARTS list gives, so
# every part's names are arrtool's (arrtool.X, mock.patch("arrtool.X")). Not a module of its own: don't import it.
# ================================================================= qBittorrent (read-only by construction)
# The wrapper can only GET the paths below; the one POST is the login. app/preferences is read through a key
# allowlist because it carries web_ui_api_key. Anything that changes qBittorrent is the owner's call, never this tool's.
QB_GET_PATHS = frozenset({"app/version", "app/webapiVersion", "torrents/info", "torrents/properties",
                          "torrents/trackers", "torrents/files", "torrents/categories", "torrents/tags",
                          "sync/maindata", "transfer/info", "transfer/speedLimitsMode"})
QB_TEXT_PATHS = frozenset({"app/version", "app/webapiVersion"})   # plain text; every other read is JSON
QB_PREF_KEYS = ("auto_tmm_enabled", "temp_path_enabled", "temp_path", "save_path", "max_ratio_enabled",
                "max_ratio", "max_ratio_act", "max_seeding_time_enabled", "max_seeding_time",
                "max_inactive_seeding_time_enabled", "max_inactive_seeding_time",
                "excluded_file_names_enabled", "excluded_file_names", "torrent_content_layout", "up_limit",
                "dl_limit", "alt_up_limit", "scheduler_enabled", "max_active_uploads", "max_active_torrents",
                "queueing_enabled", "share_limits_mode")
def qb_shape(v, typ, path):
    """a torrent client's answer used as typ ({} or [] when empty). A login page or a proxy's HTML comes back as a
    string from _get_json: that is an error, not an empty client."""
    if v is None or v == "":
        return typ()
    if not isinstance(v, typ):
        raise QbitError(f"{path} did not answer with a JSON {'object' if typ is dict else 'list'} (a login page?)")
    return v


QB_PROPS_MAX = 500           # qB 4.x private-flag lookups per snapshot (5.x sends `private` in torrents/info)
QB_TORRENT_KEYS = ("hash", "name", "state", "progress", "availability", "num_seeds", "num_leechs", "private", "tracker",
                   "category", "last_activity", "amount_left", "size", "ratio", "seeding_time", "save_path",
                   "content_path", "added_on", "dlspeed", "upspeed", "has_metadata", "auto_tmm",
                   # the qBittorrent buttons and queue_clean.ignore (tags, the seed goal it stops at)
                   "tags", "ratio_limit", "seeding_time_limit", "max_ratio", "max_seeding_time",
                   "inactive_seeding_time_limit", "max_inactive_seeding_time",
                   # qB 5.2+ (share_limit_action) and 5.3+ (share_limits_mode): Seed without limit echoes them back
                   "share_limit_action", "share_limits_mode",
                   # torrent-audit's seed value: upload per GB and how long since it last moved
                   # (1.3.0) and the seeds in the whole swarm as the tracker counts them (num_seeds: only those connected)
                   "uploaded", "completion_on", "num_complete",
                   # 1.2.6, queue cleaning's own check (queue_clean_shared_reason): the bytes it ever got, and where its
                   # unfinished files are
                   "completed", "downloaded", "download_path")
QB_KNOWN_KEYS = {"url", "api_key_env", "user_env", "pass_env", "path_map", "content_blocker", "timeout"}
# qbit_manage's lists (config.yml.sample): what a tracker says when it dropped the torrent for good
QB_UNREGISTERED = re.compile(r"unregistered|not registered|torrent not found|torrent is not found|not authorized|"
                             r"infohash not found|unknown torrent|torrent does not exist|trump|retitled|truncated|"
                             r"torrent has been deleted|dupe|complete season uploaded|problem with description|"
                             r"specifically banned|nuked|torrent has been nuked|season pack", re.I)
# torrents/trackers status: 4 not working; qBittorrent 5 also says 5 (the tracker answered with an error, e.g.
# "Unregistered torrent": a live 5.3.1) and 6 (unreachable). 0 disabled, 1 not contacted, 2 working, 3 updating
QB_TRACKER_NOT_WORKING = (4, 5, 6)
QB_TRACKER_UNREACHABLE = 6
QB_TRACKER_DOWN = re.compile(r"down|it may not exist|timed out|connection failed|could not connect|"
                             r"bad gateway|service unavailable|tracker unavailable|internal server error", re.I)


class QbitError(RuntimeError):
    pass


class QbitUnsure(QbitError, UnclearAnswer):
    """a write with no clear answer: the client may have done it (write_outcome: "unknown")"""


class QbitClient:
    """qBittorrent WebUI API v2, reads only. Auth: a qB >= 5.2 API key (Bearer), or one cookie login with
    user/password. A failed login is never retried: qBittorrent bans the address after repeated failures."""

    def __init__(self, url, api_key=None, user=None, password=None, timeout=20, opener=None):
        self.base = url.rstrip("/") + "/api/v2/"
        self.api_key, self.user, self.password = api_key, user, password
        self.timeout = timeout
        self.sid = None
        self.sid_name = "SID"                      # qB >= 5.2 names it QBT_SID_<port>; sent back under the same name
        self.login_failed = None
        self.opener = opener or named_opener(_NoWriteRedirect)
        if api_key:
            add_secret(api_key)
        if password:
            add_secret(password)

    def _open(self, path, data=None):
        h = {"Referer": self.base[:-len("api/v2/")]}
        if self.api_key:
            h["Authorization"] = f"Bearer {self.api_key}"
        if self.sid:
            h["Cookie"] = f"{self.sid_name}={self.sid}"
        req = urllib.request.Request(self.base + path, data=data, headers=h, method="POST" if data else "GET")
        return self.opener.open(req, timeout=self.timeout)

    def login(self):
        if self.login_failed:
            raise QbitError(f"login failed earlier ({self.login_failed}); not retried")
        body = urllib.parse.urlencode({"username": self.user or "", "password": self.password or ""}).encode()
        try:
            with self._open("auth/login", body) as r:
                status = getattr(r, "status", None) or 200
                text = r.read().decode(errors="replace")
                # every Set-Cookie header: a proxy in front may add its own before qBittorrent's SID
                hdrs = r.headers
                ck = "\n".join(str(x) for x in ((hdrs.get_all("Set-Cookie") if hasattr(hdrs, "get_all") else
                                                  [hdrs.get("Set-Cookie")]) or []) if x)
        except urllib.error.HTTPError as e:
            self.login_failed = f"HTTP {e.code}"
            raise QbitError(f"qBittorrent login refused (HTTP {e.code}); not retried")
        except (urllib.error.URLError, http.client.HTTPException, OSError) as e:
            raise QbitError(f"qBittorrent not reachable: {e}")
        # qB < 5.2: 200 "Ok." and a SID cookie. qB >= 5.2: the cookie is QBT_SID_<port>, and a good login may be a
        # 204 with no body. "Fails." (200) is a wrong password; a 2xx without a session cookie is no login either.
        m = re.search(r"(?:^|[\s;,])(SID|QBT_SID_\d+)=([^;\s,]+)", ck)
        said_ok = text.strip().lower().startswith("ok") or (status == 204 and not text.strip())
        if not said_ok or not m:
            self.login_failed = text.strip()[:40] or ("no session cookie" if said_ok else "no session")
            raise QbitError("qBittorrent login failed (wrong user or password?); not retried" if not said_ok else
                            "qBittorrent login answered without a session cookie (a proxy in front dropping it?); "
                            "not retried")
        self.sid_name, self.sid = m.group(1), m.group(2)
        add_secret(self.sid)

    def _get_json(self, path, params=None):
        q = ("?" + urllib.parse.urlencode(params)) if params else ""
        for attempt in (0, 1):
            try:
                with self._open(path + q) as r:
                    raw = r.read()
                if path in QB_TEXT_PATHS:
                    # the only plain-text answers: a version string. A login page or a Cloudflare check that
                    # answers 200 is not one, and must not pass for a working qBittorrent.
                    text = raw.decode(errors="replace").strip()
                    if not text or "<" in text or "\n" in text or len(text) > 64:
                        raise QbitError("qBittorrent " + not_json_hint("GET", path, raw))
                    return text
                try:
                    return json.loads(raw)
                except ValueError:
                    raise QbitError("qBittorrent " + not_json_hint("GET", path, raw))
            except urllib.error.HTTPError as e:
                if e.code == 403 and attempt == 0 and self.user and not self.api_key and not self.sid:
                    self.login()          # once; login() never retries itself
                    continue
                raise QbitError(f"qBittorrent {path}: HTTP {e.code}")
            except (urllib.error.URLError, http.client.HTTPException, OSError, ValueError) as e:
                raise QbitError(f"qBittorrent {path}: {e}")
        raise QbitError(f"qBittorrent {path}: forbidden")

    def get(self, path, **params):
        if path not in QB_GET_PATHS:
            raise PermissionError(f"qBittorrent {path} is not on the read-only allowlist")
        return self._get_json(path, params or None)

    def preferences(self):
        raw = self._get_json("app/preferences")
        return {k: raw[k] for k in QB_PREF_KEYS if isinstance(raw, dict) and k in raw}

    def seed_prefs(self):
        """the global seed limits qb_seed_limit_reached reads (every torrent client answers this)"""
        return self._with_categories(self.preferences())

    def _with_categories(self, p):
        """p, plus qBittorrent 5.3's categories: each can set its own share limits and mode ("categories": None when
        they can't be read). An older qBittorrent has no mode and no limits there: not asked."""
        if "share_limits_mode" in p:
            try:
                p["categories"] = qb_shape(self.get("torrents/categories"), dict, "torrents/categories")
            except (QbitError, PermissionError):
                p["categories"] = None
        return p

    def share_limits(self):
        """the global share limit: {"ratio", "minutes", "action"} (None where it is off); qBittorrent 5.3 also
        "inactive" (minutes), "share_limits_mode" and "categories" (_with_categories)"""
        p = self.preferences()
        act = {0: "stop", 1: "remove", 2: "super seeding", 3: "remove with files"}.get(
            int(p["max_ratio_act"]) if str(p.get("max_ratio_act", "")).isdigit() else -1, "stop")
        out = {"ratio": p.get("max_ratio") if p.get("max_ratio_enabled") else None,
               "minutes": p.get("max_seeding_time") if p.get("max_seeding_time_enabled") else None, "action": act}
        if "share_limits_mode" in p:
            out.update(inactive=p.get("max_inactive_seeding_time") if p.get("max_inactive_seeding_time_enabled")
                       else None, share_limits_mode=p["share_limits_mode"])
            self._with_categories(out)
        return out


def _host_port(url):
    """(lower-case host, port) of an address, or None"""
    try:
        u = urllib.parse.urlsplit(str(url or ""))
        port = u.port or (443 if u.scheme == "https" else 80)
    except ValueError:
        return None
    return ((u.hostname or "").lower(), port) if u.hostname else None


def qbit_server_of(dc, servers):
    """which qBittorrent server (its id) an arr's download client points at: the one whose url has the same host and
    port; None when none or more than one does (then it can't be told, and the guards keep the torrent)"""
    try:
        want = (str(dc.get("host") or "").strip().lower().strip("[]"), int(dc.get("port")))
    except (TypeError, ValueError):
        return None
    hits = [sv["name"] for sv in servers or () if _host_port(sv.get("url")) == want]
    return hits[0] if len(hits) == 1 else None


def arr_qb_clients(clients, kinds=("qbit",), servers=None):
    """{instance: {"category": c, "host": h, "port": p, "ssl": b, "urlBase": u, "name": n}} for each arr's enabled
    qBittorrent download client. Only these fields are kept (the password comes back masked anyway). kinds: other
    torrent clients too (TORRENT_CLIENT_KINDS); theirs are keyed "instance (kind)" and carry "kind". servers: the
    qbit block's servers (block_confs); with several, every enabled qBittorrent client of an arr is kept (the
    first keyed by the instance, the rest "instance #2", ...), each with "server": the id qbit_server_of finds
    (None: can't be told), and every row says its "instance"."""
    many = isinstance(servers, list) and len(servers) > 1
    out = {}
    for n, (cli, app, ver) in clients.items():
        found = collections.Counter()
        for dc in _safe_get(cli, "/downloadclient", []) or []:
            kind = next((k for k in kinds if ARR_DL_IMPL.get(k) == dc.get("implementation")), None)
            if kind is None or (found[kind] and not (many and kind == "qbit")) or dc.get("enable") is False:
                continue
            f = {x.get("name"): x.get("value") for x in dc.get("fields") or []
                 if x.get("name") in ("host", "port", "useSsl", "urlBase", "movieCategory", "tvCategory",
                                      "musicCategory", "movieImportedCategory", "tvImportedCategory",
                                      "musicImportedCategory")}
            row = {"name": dc.get("name"), "host": f.get("host"), "port": f.get("port"), "ssl": bool(f.get("useSsl")),
                   "urlBase": (f.get("urlBase") or "").strip("/"),
                   "category": f.get("movieCategory") or f.get("tvCategory") or f.get("musicCategory")}
            imported = f.get("movieImportedCategory") or f.get("tvImportedCategory") or f.get("musicImportedCategory")
            if imported:
                row["imported"] = imported              # the label an arr swaps its category for after the import
            found[kind] += 1
            if many:
                row["instance"] = n
            if kind == "qbit":
                if many:
                    row["server"] = qbit_server_of(row, servers)
                out[n if found[kind] == 1 else f"{n} #{found[kind]}"] = row
            else:
                out[f"{n} ({kind})"] = dict(row, kind=kind)
    return out


def _address_words(at):
    """(host, port, URL base) as one address: "qb:8080/base" """
    host = f"[{at[0]}]" if ":" in at[0] else at[0] or "?"
    return host + (f":{at[1]}" if at[1] else "") + (f"/{at[2]}" if at[2] else "")


# the arrs' Usenet download clients (their "implementation"), for a list that doesn't say each one's protocol
USENET_IMPLS = ("Sabnzbd", "Nzbget", "NzbVortex", "Pneumatic", "UsenetBlackhole", "UsenetDownloadStation")


def library_root_paths(model, allc, unread=None):
    """1.2.1: the root folders of every app in allc (every_arr_client) -> (as the apps write them, where storage.path_map
    doesn't say what they are here; here: through storage.path_map, else through a torrent client's path_map), or None
    when an app or its list couldn't be read"""
    if allc is None:
        return None
    told, here = set(), set()
    pm = (_storage_conf(model) or {}).get("path_map") or {}
    maps = [c.get("path_map") for k in TORRENT_CLIENT_KINDS for c in block_confs(model, k) if isinstance(c.get("path_map"), dict)]
    for _n, (cli, _app, _ver) in sorted(allc.items()):
        got = _safe_get(cli, "/rootfolder")
        if not isinstance(got, list):
            return unread.append((_n, "")) if unread is not None else None
        for p in [str(r.get("path") or "").replace("\\", "/").rstrip("/") for r in got if isinstance(r, dict)]:
            lp = _map_path(p, pm) if p else None
            if p and not lp:
                told.add(p)
            here |= {os.path.normpath(x) for x in ([lp] if lp else [_map_path(p, m) for m in maps] if p else []) if x}
    return told, here


def untold_torrent_clients(model, clients, unread=None):
    """1.2.1 (S4): the torrent clients that Radarr, Sonarr, Lidarr and Readarr name and this tool doesn't read, each in a
    few words ([] when it reads them all), or None when an app or its list couldn't be read. A client turned off in the
    app counts: it may still seed. One of a kind here and one address of that kind in the apps are the same client,
    whatever each calls it (a container name, an IP address); of several addresses only the one written the same is"""
    allc = clients() if callable(clients) else every_arr_client(model, clients)
    if allc is None:
        return None
    kinds, named = {v: k for k, v in ARR_DL_IMPL.items() if k != "nzbget"}, {}
    for n, (cli, _app, _ver) in sorted(allc.items()):
        got = _safe_get(cli, "/downloadclient")
        if not isinstance(got, list):
            return unread.append((n, "")) if unread is not None else None
        for dc in got:
            if not isinstance(dc, dict) or str(dc.get("protocol") or "").lower() == "usenet" or \
                    dc.get("implementation") in USENET_IMPLS:
                continue
            f = {x.get("name"): x.get("value") for x in dc.get("fields") or [] if isinstance(x, dict)
                 and x.get("name") in ("host", "port", "urlBase")}
            at = (str(f.get("host") or "").strip().lower().strip("[]"), str(f.get("port") or ""),
                  str(f.get("urlBase") or "").strip("/"))
            named.setdefault(kinds.get(dc.get("implementation"), ""), []).append((at, n, str(dc.get("name") or "?")[:40]))
    out = []
    for kind, rows in sorted(named.items()):
        confs = block_confs(model, "qbit") if kind == "qbit" else [model.c[kind]] if isinstance(
            model.c.get(kind), dict) else []
        if not confs:
            out += [f"{n}'s download client {name!r} isn't set up in Optimizearr" for _, n, name in rows]
            continue
        if len(confs) == 1 and len({at for at, _, _ in rows}) == 1:
            continue
        ours = set()
        for c in confs:
            hp = _host_port(c.get("url"))
            if hp:
                ours.add((hp[0], str(hp[1]), urllib.parse.urlsplit(str(c["url"])).path.strip("/")))
        # both addresses: the pages add what to do (untold_client_help)
        out += [f"{n} reaches {DL_CLIENT_LABELS[kind]} at {_address_words(at)}, Optimizearr at "
                f"{' and '.join(_address_words(a) for a in sorted(ours)) or 'no address of its own'}"
                for at, n, _ in rows if at not in ours]
    return out


def wrong_client_reason(snap, t, instance, dc_name):
    """several qBittorrents: "" when the torrent is in the qBittorrent server the arr's download client (dc_name, the
    queue record's downloadClient) points at; else why it stays in the client (the queue record alone may go). Fails
    closed: the arr's client not found, its server not told apart by host and port, or the torrent in another
    server. "" with one qBittorrent, or for another kind of client (as before)."""
    if not (snap or {}).get("many_qbit") or id_kind(tid(t)) != "qbit":
        return ""
    dcs = [d for d in (snap.get("arr_clients") or {}).values()
           if isinstance(d, dict) and d.get("instance") == instance and d.get("kind", "qbit") == "qbit"
           and str(d.get("name") or "") == str(dc_name or "")]
    lb = snap_label(snap, tid(t))
    if len(dcs) != 1:
        return (f"several qBittorrents, and Radarr/Sonarr's download client {str(dc_name or '?')[:60]!r} isn't one this "
                f"tool can match, so which one holds it can't be told (the torrent is in {lb})")
    sv = dcs[0].get("server")
    if not sv:
        return (f"several qBittorrents, and Radarr/Sonarr's download client {str(dc_name)[:60]!r} "
                f"({dcs[0].get('host')}:{dcs[0].get('port')}) matches no qbit server's address (host and port), so "
                f"which one holds it can't be told (the torrent is in {lb})")
    if sv != tid(t):
        return (f"Radarr/Sonarr's download client {str(dc_name)[:60]!r} is {snap_label(snap, sv)}, but this torrent is in "
                f"{lb}: another server's torrent with the same hash")
    return ""


def qbit_client(model, arr_dcs=None, server=None):
    """(QbitClient or None, why). Off unless the config has a `qbit` block; its url defaults to the first arr's
    qBittorrent host and port (one qBittorrent only: with several each has its url). server: which qBittorrent, by
    its id (block_confs); None: the only one"""
    confs = block_confs(model, "qbit")
    if not confs:
        return None, "no qbit block in the config"
    qc = block_conf(model, "qbit", server)
    if qc is None:
        return None, (f"no qBittorrent named {server!r} in the config" if server else
                      "several qBittorrents in the config: name one")
    url = qc.get("url")
    if not url and len(confs) > 1:
        return None, f"qbit {qc['name']} has no url"
    if not url:
        d = next((v for v in (arr_dcs or {}).values() if v.get("host") and v.get("kind", "qbit") == "qbit"), None)
        if not d:
            return None, "qbit.url is not set and no app has a qBittorrent download client"
        url = f"{'https' if d['ssl'] else 'http'}://{url_host(d['host'])}:{d['port']}" + \
            (f"/{d['urlBase']}" if d["urlBase"] else "")
    env = lambda k: os.environ.get(qc.get(k) or "") or None   # noqa: E731
    return QbitClient(url, api_key=env("api_key_env"), user=env("user_env"), password=env("pass_env"),
                      timeout=qc.get("timeout") or 20), ""


# {client id: {hash: [sizes]}}: the file lists _away_reason read, so that the next snapshot goes on from there
AWAY_SIZES = "torrent-file-sizes.json"


def qbit_snapshot(model, clients, qb=None, readers=None):
    """what the torrent clients see (every qBittorrent of the qbit block, and Transmission, Deluge and rTorrent through
    the same read surface: every one with a block in the config), or why they can't be read. Fails closed: ok is
    False on any error or a partial list from any of them, and then no torrent-based decision is made. Rows, clients
    and path_maps are keyed by client id (tid): a qBittorrent other than "qbit" puts client_id on its rows; a hash in
    two servers is a cross-seed (also_in: the other ids). qb, readers ({id: client}): stand-ins for the tests."""
    qconfs = block_confs(model, "qbit")
    many = len(qconfs) > 1
    ids = [x["name"] for x in qconfs] + [k for k in TORRENT_CLIENT_KINDS[1:] if model.c.get(k) is not None]
    kinds = [k for k in TORRENT_CLIENT_KINDS if any(id_kind(i) == k for i in ids)]
    dcs = arr_qb_clients(clients, tuple(kinds) or ("qbit",), servers=qconfs)
    unread = []                                 # (an app's name, what is wrong), the first one that couldn't be read
    found = []                                  # every library, looked for once and only when a check needs it

    def apps():
        if not found:
            found.append(every_arr_client(model, clients, why=unread))
        return found[0]
    snap = {"configured": bool(ids), "ok": False, "why": "", "version": None,
            "connection_status": None, "torrents": {}, "arr_clients": dcs, "client": None, "clients": {},
            "label": " + ".join(client_label(i, many) for i in ids) or "qBittorrent", "path_maps": {},
            "torrent_roots": [], "copies": {}, "usenet_roots": usenet_client_groups(model.c), "usenet_known": usenet_known_dirs(model),
            "usenet_untold": usenet_untold_dirs(model.c),
            "away_sizes": lambda: state_path(model, AWAY_SIZES), "unread": unread, "untold": lambda: untold_torrent_clients(model, apps, unread),
            "library_roots": lambda: library_root_paths(model, apps(), unread)}
    if many:
        snap["many_qbit"], snap["ids"] = True, list(ids)
    if not snap["configured"]:
        snap["why"] = "qBittorrent not configured (add a qbit block, or a transmission, deluge or rtorrent one)"
        return snap
    versions = []
    ig = ignored_conf(model.c)
    for cid in ids:
        kind = id_kind(cid)
        conf = (qbit_server_conf(model, cid) if kind == "qbit" else model.c.get(kind)) or {}
        conf = conf if isinstance(conf, dict) else {}
        snap["path_maps"][cid] = {k: v for k, v in (conf.get("path_map") or {}).items() if not k.startswith("_")}
        snap["torrent_roots"] += list(conf.get("torrent_roots") or [])
        label = client_label(cid, many)
        plain = cid == "qbit" and not many          # the one qBittorrent: its errors read as they always have
        cl = qb if kind == "qbit" and cid == qconfs[0]["name"] and qb is not None else (readers or {}).get(cid)
        if cl is None:
            cl, why = qbit_client(model, dcs, cid) if kind == "qbit" else dl_client(model, kind)
            if cl is None:
                snap["why"] = why if plain else f"{label}: {why}"
                return snap
        snap["clients"][cid] = cl
        if kind == "transmission":             # 1.1.8 (X1-3): which of its labels is the category
            cl.arr_categories = tuple(str(d[k]) for k in ("category", "imported") for d in dcs.values()
                                      if d.get("kind") == kind and d.get(k))
        if snap["client"] is None:
            snap["client"] = cl
        try:
            ver = cl.get("app/version")
            tr = qb_shape(cl.get("transfer/info"), dict, "transfer/info")
            ts = qb_shape(cl.get("torrents/info"), list, "torrents/info")
        except (QbitError, PermissionError) as e:
            snap["why"] = (str(e) if plain else f"{label}: {e}")[:200]
            snap["torrents"], snap["copies"] = {}, {}
            return snap
        versions.append(ver if len(ids) == 1 else f"{label} {ver}")
        cs = tr.get("connection_status")
        if cs in ("firewalled", "disconnected") or snap["connection_status"] is None:
            snap["connection_status"] = cs         # the worst of them: one firewalled client freezes the strikes
        if kind == "qbit" and "up_limit" not in snap:     # the first qBittorrent's speeds (the slow rule's)
            snap["up_limit"] = tr.get("up_rate_limit")
            snap["dl_speed"], snap["dl_limit"] = tr.get("dl_info_speed"), tr.get("dl_rate_limit")
            try:                                   # 1: the alternate (scheduled or manual) speed limits are on
                snap["alt_speed"] = str(cl.get("transfer/speedLimitsMode")).strip() == "1"
            except Exception:                      # noqa: BLE001  an optional read: older clients, other adapters
                snap["alt_speed"] = None           # unknown: the slow rule runs as it always has
        props_left = QB_PROPS_MAX          # qB 4.x: one torrents/properties GET per torrent, so a cap per snapshot
        for t in ts:
            if not isinstance(t, dict):
                continue
            h = str(t.get("hash") or "").lower()
            if not h:
                continue
            row = {k: t.get(k) for k in QB_TORRENT_KEYS if k in t}
            # qB 5.x: `private`. `isPrivate` is gone on 5.3 and never trusted; 4.x: torrents/properties `is_private`
            if "private" in t:
                # qB 5.x reports null until the torrent's metadata is in: unknown, never "public"
                row["private"] = t["private"] if isinstance(t["private"], bool) else None
            elif props_left <= 0:
                row["private"] = None          # past the cap, or a qB whose properties have no is_private: unknown,
            else:                              # which every remover treats as "keep it"
                props_left -= 1
                try:
                    p = cl.get("torrents/properties", hash=h) or {}
                    row["private"] = p["is_private"] if isinstance(p.get("is_private"), bool) else None
                    if isinstance(p, dict) and "is_private" not in p:
                        props_left = 0         # a qB before 4.5 doesn't send it: asking for the rest is pointless
                except (QbitError, KeyError, AttributeError):
                    row["private"] = None
            if kind != "qbit":
                row["client_kind"] = kind
            if cid != kind:
                row["client_id"] = cid             # a qBittorrent other than "qbit": which server it is in
            ign = download_ignored(ig, h, row)     # the owner's Ignored downloads: no button or job acts on it
            if ign:
                row["ignored"] = ign
            if h in snap["torrents"]:                 # the same torrent in two clients (or two qBittorrents): a cross-seed
                snap["torrents"][h].setdefault("also_in", []).append(cid)
                # its copy here keeps its own paths: the cross-seed and quarantine checks count every client's
                # files as in use (torrent_rows_all), not only the first client's
                snap["copies"].setdefault(h, []).append(dict(row, client_kind=kind))
                continue
            snap["torrents"][h] = row
    snap["version"] = versions[0] if len(ids) == 1 else "; ".join(str(v) for v in versions)
    snap["ok"] = True
    return snap


def torrent_rows_all(snap):
    """[(hash, row)] for every torrent row of a snapshot, each client's copy of a torrent that is in several clients
    included (snap["torrents"] keeps the first client's row, snap["copies"] the others'): what decides whether files
    are in use must see them all"""
    out = list((snap.get("torrents") or {}).items())
    for h, cs in (snap.get("copies") or {}).items():
        out += [(h, c) for c in cs if isinstance(c, dict)] if isinstance(cs, list) else []
    return out


# ================================================================= qBittorrent writes
# qBittorrent only; Transmission, Deluge, rTorrent, SABnzbd and NZBGet stay read-only. Off until qbit_writes.enabled.
# Each write is a page button with a confirm page (a danger confirm with a tick box when files are deleted), capped
# per confirm, journaled before it is sent (hash, name, category, tracker host, size: never the cookie, the password
# or the key), and never scheduled. QbitWriter takes only the exact shapes in QB_WRITE_SHAPES. The scheduled
# exceptions: mover-pause (below), which only stops seeding torrents on the cache before the Unraid mover and starts
# exactly those again, off until the owner turns qbit_writes.mover_pause.enabled on; and (1.3.0, the owner's yes of
# 2026-12-29) queue cleaning's own leftovers, one torrent a writer, off until queue_clean.remove_left_behind is on.
QB_FILE_IDS_MAX = 1000          # file indexes in one torrents/filePrio write
QB_WRITE_SHAPES = {"torrents/delete": ("deleteFiles", "hashes"), "torrents/filePrio": ("hash", "id", "priority"),
                   "torrents/addTags": ("hashes", "tags"), "torrents/removeTags": ("hashes", "tags"),
                   "torrents/recheck": ("hashes",),
                   # mover-pause only (QbitWriter(..., pause_ok=True)): stop seeding torrents on the cache while the
                   # Unraid mover runs, and start exactly those again. qB 5 (WebAPI 2.11+) calls them stop / start,
                   # qB 4 pause / resume
                   "torrents/stop": ("hashes",), "torrents/start": ("hashes",),
                   "torrents/pause": ("hashes",), "torrents/resume": ("hashes",),
                   # Seed without limit (qbit-unlimit-seed) and its Undo: one torrent a write. qB 5.2+ also requires
                   # shareLimitAction and 5.3+ shareLimitsMode (QB_SHARE_EXTRAS), each echoed from the torrent as is
                   "torrents/setShareLimits": ("hashes", "inactiveSeedingTimeLimit", "ratioLimit", "seedingTimeLimit"),
                   # qbit-category (qbit_writes.category_moves) and its Undo alone (QbitWriter(..., category_ok=True)):
                   # a finished torrent to the category an owner's rule names, one existing category a write
                   "torrents/setCategory": ("category", "hashes")}
QB_SHARE_EXTRAS = ((), ("shareLimitAction",), ("shareLimitAction", "shareLimitsMode"))
QB_SHARE_ACTIONS = ("Default", "Stop", "Remove", "RemoveWithContent", "EnableSuperSeeding")   # qB's enum names
QB_SHARE_MODES = ("Default", "MatchAny", "MatchAll")
_QB_RATIO_LIMIT = re.compile(r"^(?:-2|-1|\d{1,4}(?:\.\d{1,6})?)\Z")     # -2: the global limit, -1: none
_QB_MINUTES_LIMIT = re.compile(r"^(?:-2|-1|\d{1,7})\Z")
QB_PAUSE_PATHS = ("torrents/stop", "torrents/start", "torrents/pause", "torrents/resume")
QB_PAUSE_ROLES = ("mover", "space")      # who may stop and start torrents: mover-pause and space-pause alone
_QB_CATEGORY = re.compile(r"^[A-Za-z0-9][A-Za-z0-9 ._/-]{0,63}\Z")
QBIT_WRITES_HARD_MAX = 100
QBIT_SKIP_PATTERNS = ["*sample*", "*.nfo", "*.exe", "*.txt", "*screens*", "*screenshot*"]
QBIT_WRITES_DEFAULTS = {"enabled": False, "max_per_confirm": 20, "skip_patterns": QBIT_SKIP_PATTERNS,
                        "obsolete_tag": "obsolete", "tracker_tag_prefix": "",
                        # Remove unregistered: a tracker must have said so for this long, and it is held for a tracker
                        # when more than this share of its torrents say so at once (an outage, not a removal)
                        "unregistered_wait_hours": 24, "unregistered_outage_share": 0.3,
                        "mover_pause": None,
                        # tracker hosts (or "private": every private torrent) whose torrents are done seeding only
                        # when BOTH the ratio and the seeding time are met (hit-and-run rules)
                        "seed_goal_and": [],
                        # Remove with files: remove the torrent only, then move its files into the quarantine (Undo
                        # moves them back). None: on whenever quarantine.enabled; false: qBittorrent deletes them
                        "remove_files_to_quarantine": None,
                        # qbit-signals (tags only), space-pause and qbit-category: each off or report-only by default
                        "signals": None, "space_pause": None, "category_moves": None}
QBIT_UNREG_SEEN = "qbit-unregistered-seen.json"    # {hash: when a tracker was first seen saying unregistered}
QBIT_UNREG_MIN_TORRENTS = 3        # a tracker with fewer torrents than this here is never called "down" by share
# qbit_writes.mover_pause: stop seeding torrents whose files are on the cache pool shortly before the Unraid mover's
# scheduled start, start exactly those again once it is done. Off until enabled.
MOVER_PAUSE_DEFAULTS = {"enabled": False, "lead_minutes": 20, "max_per_run": 300, "max_pause_hours": 8,
                        "cache_map": {}, "schedule": None}
MOVER_PAUSE_LIMITS = {"lead_minutes": (1, 120), "max_per_run": (1, 1000), "max_pause_hours": (1, 48)}
QBIT_FILE_PRIOS = ("0", "1", "6", "7")
QBIT_SKIP_KEEP_MB = 150            # a video file bigger than this is never skipped, whatever its name says
_QB_HASH = re.compile(r"^(?:[0-9a-f]{40}|[0-9a-f]{64})\Z")
_QB_TAG = re.compile(r"^[A-Za-z0-9][A-Za-z0-9 ._:@+-]{0,63}\Z")
QBIT_ACTIONS = ("qbit-remove-done", "qbit-remove-done-files", "qbit-remove-unreg", "qbit-remove-unreg-files",
                "qbit-skip-files", "qbit-tag-tracker", "qbit-tag-obsolete", "qbit-recheck", "qbit-undo",
                "qbit-mover-resume", "qbit-unlimit-seed", "qbit-space-resume")
QBIT_UNDOABLE = ("qbit-skip-files", "qbit-tag-tracker", "qbit-tag-obsolete", "qbit-unlimit-seed", "qbit-tag-signal",
                 "qbit-category-move")
QBIT_DANGER_ACTIONS = ("qbit-remove-done-files", "qbit-remove-unreg-files")
QBIT_BATCH_RX = re.compile(r"^qb\d{14}[0-9a-f]{4}\Z")
QBIT_WORDS = {"qbit-remove-done": "Remove (seed goal met)", "qbit-remove-done-files": "Remove with files (seed goal met)",
              "qbit-remove-unreg": "Remove (unregistered)", "qbit-remove-unreg-files": "Remove with files (unregistered)",
              "qbit-skip-files": "Skip unwanted files", "qbit-tag-tracker": "Tag by tracker",
              "qbit-tag-obsolete": "Tag obsolete", "qbit-recheck": "Recheck", "qbit-undo": "Undo",
              "qbit-mover-resume": "Start the torrents mover-pause stopped", "qbit-unlimit-seed": "Seed without limit",
              "qbit-space-resume": "Start the torrents space-pause stopped",
              "qbit-tag-signal": "Tag dead, not hardlinked or tracker error (scheduled)",
              "qbit-category-move": "Move to the category after completion (scheduled)"}


def qbit_writes_conf_errors(c):
    q = c.get("qbit_writes")
    if q is None:
        return []
    if not isinstance(q, dict):
        return ['qbit_writes must be {"enabled": false, "max_per_confirm": 20}']
    errs = []
    bad = [k for k in q if not k.startswith("_") and k not in QBIT_WRITES_DEFAULTS]
    if bad:
        errs.append(f"unknown qbit_writes key(s) {sorted(bad)}")
    if "enabled" in q and not isinstance(q["enabled"], bool):
        errs.append("qbit_writes.enabled must be true or false")
    m = q.get("max_per_confirm")
    if m is not None and (isinstance(m, bool) or not isinstance(m, int) or not 1 <= m <= QBIT_WRITES_HARD_MAX):
        errs.append(f"qbit_writes.max_per_confirm is a whole number from 1 to {QBIT_WRITES_HARD_MAX}")
    sp = q.get("skip_patterns")
    if sp is not None and not (isinstance(sp, list) and all(isinstance(x, str) and 0 < len(x) <= 100 for x in sp)):
        errs.append('qbit_writes.skip_patterns is a list of file name patterns, e.g. ["*sample*", "*.nfo"]')
    if "obsolete_tag" in q and not (isinstance(q["obsolete_tag"], str) and _QB_TAG.match(q["obsolete_tag"])):
        errs.append("qbit_writes.obsolete_tag is one qBittorrent tag (letters, digits, space . _ : @ + -)")
    tp = q.get("tracker_tag_prefix")
    if tp is not None and not (isinstance(tp, str) and re.match(r"^[A-Za-z0-9 ._:@+-]{0,20}\Z", tp)):
        errs.append("qbit_writes.tracker_tag_prefix is a short text (letters, digits, space . _ : @ + -)")
    w = q.get("unregistered_wait_hours")
    if w is not None and (isinstance(w, bool) or not isinstance(w, int) or not 0 <= w <= 720):
        errs.append("qbit_writes.unregistered_wait_hours is a whole number of hours from 0 to 720")
    sh = q.get("unregistered_outage_share")
    if sh is not None and (isinstance(sh, bool) or not isinstance(sh, (int, float)) or not 0 < sh <= 1):
        errs.append("qbit_writes.unregistered_outage_share is a share above 0 and at most 1, e.g. 0.3")
    rq = q.get("remove_files_to_quarantine")
    if rq is not None and not isinstance(rq, bool):
        errs.append("qbit_writes.remove_files_to_quarantine must be true or false (leave it out: on with quarantine)")
    sa = q.get("seed_goal_and")
    if sa is not None and not (isinstance(sa, list) and all(isinstance(x, str) and re.match(
            r"^[A-Za-z0-9][A-Za-z0-9.-]{0,252}\Z", x) for x in sa)):
        errs.append('qbit_writes.seed_goal_and is a list of tracker hosts, or "private" for every private torrent')
    return errs + mover_pause_conf_errors(q.get("mover_pause")) + signals_conf_errors(q.get("signals")) + \
        space_pause_conf_errors(q.get("space_pause")) + category_moves_conf_errors(q.get("category_moves"))


def mover_pause_conf_errors(mp):
    if mp is None:
        return []
    if not isinstance(mp, dict):
        return ['qbit_writes.mover_pause must be {"enabled": false, "cache_map": {"/data": "/host/cache/data"}}']
    errs = []
    bad = [k for k in mp if not k.startswith("_") and k not in MOVER_PAUSE_DEFAULTS]
    if bad:
        errs.append(f"unknown qbit_writes.mover_pause key(s) {sorted(bad)}")
    if "enabled" in mp and not isinstance(mp["enabled"], bool):
        errs.append("qbit_writes.mover_pause.enabled must be true or false")
    for k, (lo, hi) in MOVER_PAUSE_LIMITS.items():
        v = mp.get(k)
        if v is not None and not (_plain_int(v) and lo <= v <= hi):
            errs.append(f"qbit_writes.mover_pause.{k} is a whole number from {lo} to {hi}")
    cm = mp.get("cache_map")
    if cm is not None and not (isinstance(cm, dict) and all(
            isinstance(k, str) and isinstance(v, str) and k.startswith("/") and v.startswith("/") and
            ".." not in k.split("/") and ".." not in v.split("/") for k, v in cm.items() if not k.startswith("_"))):
        errs.append("qbit_writes.mover_pause.cache_map maps qBittorrent's download folder to the same folder on the "
                    'cache pool as this tool sees it, e.g. {"/data/torrents": "/host/cache/data/torrents"}')
    sc = mp.get("schedule")
    if sc is not None and cron_fields(sc) is None:
        errs.append('qbit_writes.mover_pause.schedule is the mover\'s cron schedule, e.g. "40 3 * * *" (leave it out '
                    "to read it from Unraid)")
    return errs


def qbit_writes_conf(model_or_c):
    """qbit_writes over its defaults (a Model or the config dict). enabled only with a qbit block too"""
    c = model_or_c.c if hasattr(model_or_c, "c") else (model_or_c or {})
    q = c.get("qbit_writes") if isinstance(c.get("qbit_writes"), dict) else {}
    out = dict(QBIT_WRITES_DEFAULTS, **{k: v for k, v in q.items() if not k.startswith("_")})
    m = out.get("max_per_confirm")
    out["max_per_confirm"] = max(1, min(QBIT_WRITES_HARD_MAX, m if _plain_int(m) else 20))
    qconfs = block_confs(c, "qbit")
    out["enabled"] = out.get("enabled") is True and any(x["name"] == "qbit" for x in qconfs)
    # the client ids whose torrent writes are on: the qBittorrent named qbit by qbit_writes.enabled, every other
    # qBittorrent server by its own `writes` (several qBittorrents), the other clients by their own block's `writes`
    # (TORRENT_WRITE_KINDS); qbit_writes' other keys are the policy for all of them
    out["kinds"] = tuple([x["name"] for x in qconfs if (out["enabled"] if x["name"] == "qbit" else
                                                        x.get("writes") is True)] +
                         [k for k in TORRENT_WRITE_KINDS if isinstance(c.get(k), dict) and c[k].get("writes") is True])
    out["any"] = bool(out["kinds"])
    out["many_qbit"] = len(qconfs) > 1
    return out


def torrent_writes_words(conf):
    """"qBittorrent", "qBittorrent and Deluge", "qBittorrent (qbit2)", ...: the clients whose writes are on (conf:
    qbit_writes_conf)"""
    names = [client_label(k, conf.get("many_qbit")) for k in conf.get("kinds") or ()]
    return " and ".join([", ".join(names[:-1]), names[-1]] if len(names) > 1 else names) or "no torrent client"


def qbit_write_refusal(path, params, cap):
    """"" when (path, params) is one of QB_WRITE_SHAPES with plain values; else why it is refused"""
    shape = QB_WRITE_SHAPES.get(path)
    if shape is None:
        return "not one of the qBittorrent writes this tool may send"
    shapes = [tuple(sorted(shape + x)) for x in QB_SHARE_EXTRAS] if path == "torrents/setShareLimits" else \
        [tuple(sorted(shape))]
    if not isinstance(params, dict) or tuple(sorted(params)) not in shapes or \
            not all(isinstance(v, str) for v in params.values()):
        return f"takes exactly {', '.join(shape)}"
    if path == "torrents/setShareLimits":
        if not _QB_HASH.match(params["hashes"]):
            return "hashes: one torrent hash"
        if not _QB_RATIO_LIMIT.match(params["ratioLimit"]) or float(params["ratioLimit"]) > 9999:
            return "ratioLimit: -2, -1 or a ratio up to 9999"
        if not all(_QB_MINUTES_LIMIT.match(params[k]) for k in ("seedingTimeLimit", "inactiveSeedingTimeLimit")):
            return "seeding time limits: -2, -1 or minutes"
        if "shareLimitAction" in params and params["shareLimitAction"] not in QB_SHARE_ACTIONS:
            return "shareLimitAction: one of qBittorrent's actions"
        if "shareLimitsMode" in params and params["shareLimitsMode"] not in QB_SHARE_MODES:
            return "shareLimitsMode: one of qBittorrent's modes"
        return ""
    if "hashes" in params:
        hs = params["hashes"].split("|")
        if not all(_QB_HASH.match(h) for h in hs) or len(set(hs)) != len(hs):
            return "hashes: torrent hashes only (never all)"
        if len(hs) > min(cap, QBIT_WRITES_HARD_MAX) or (path == "torrents/recheck" and len(hs) != 1):
            return f"more torrents than one confirm may take ({len(hs)})"
    if "deleteFiles" in params and params["deleteFiles"] not in ("true", "false"):
        return "deleteFiles: true or false"
    if "hash" in params and not _QB_HASH.match(params["hash"]):
        return "hash: one torrent hash"
    if "id" in params and not re.fullmatch(r"\d{1,6}(\|\d{1,6}){0,%d}" % (QB_FILE_IDS_MAX - 1), params["id"]):
        return "id: file indexes"
    if "priority" in params and params["priority"] not in QBIT_FILE_PRIOS:
        return "priority: 0, 1, 6 or 7"
    if "category" in params and not (_QB_CATEGORY.match(params["category"]) and ".." not in params["category"]):
        return "category: one existing qBittorrent category (never none)"
    if "tags" in params:
        tags = params["tags"].split(",")
        if len(tags) > 5 or not all(_QB_TAG.match(t) for t in tags):
            return "tags: up to 5 plain tags"
    return ""


class QbitWriter(QbitClient):
    """the one way this tool writes to qBittorrent. write() takes only QB_WRITE_SHAPES,
    journals the attempt (the torrent's hash, name, category, tracker host and size; never the cookie, the password or
    the key) before the request goes, then its outcome. A redirected write is refused (_NoWriteRedirect). Reads stay
    QbitClient's (get() and its allowlist)."""

    def __init__(self, read_client, journal, cap, pause_ok=False, category_ok=False, left_ok=None):
        super().__init__(read_client.base[:-len("api/v2/")], api_key=read_client.api_key, user=read_client.user,
                         password=read_client.password, timeout=read_client.timeout, opener=read_client.opener)
        self.sid, self.sid_name = read_client.sid, read_client.sid_name
        self.journal, self.cap = journal, cap
        # only mover-pause (True or "mover", and its Resume button) and space-pause ("space") may stop or start torrents
        self.pause_ok = pause_ok if pause_ok is True or pause_ok in QB_PAUSE_ROLES else False
        self.category_ok = category_ok is True      # only qbit-category and its Undo may set a category
        # 1.3.0, queue cleaning's leftovers (left_send): this writer then takes one delete of that one torrent, and nothing else
        self.left_ok = left_ok
        self.sent = []

    def write(self, path, params, summary):
        report_only_gate(f"qBittorrent {path}")
        why = qbit_write_refusal(path, params, self.cap)
        if self.left_ok is not None:
            if not why and (path != "torrents/delete" or not self.left_ok or params != {"hashes": self.left_ok, "deleteFiles": "true"}):
                why = "queue cleaning's leftovers: only the one torrent it checked, with its files, once"
            self.left_ok = ""                              # used up by the first call, sent or not
        if not why and path in QB_PAUSE_PATHS and not self.pause_ok:
            why = "stop and start are mover-pause's and space-pause's alone"
        if not why and path == "torrents/setCategory" and not self.category_ok:
            why = "setCategory is qbit-category's alone"
        if why:
            raise PermissionError(f"qBittorrent {path}: {why}")
        if self.user and not self.api_key and not self.sid:
            self.login()                                   # once, before anything is journaled as sent
        self.journal.write("qbittorrent", "POST", path, dict(params), phase="attempt", qbit=summary)
        body = urllib.parse.urlencode(params).encode()
        try:
            with self._open(path, body) as r:
                raw = r.read(1 << 20)
            write_answer("POST", path, raw)            # "Ok." or nothing; a login page with status 200 raises
        except (urllib.error.HTTPError, BadAnswer) as e:
            # a gateway's 502/503/504 may come after qBittorrent did it (write_outcome): no answer, never a refusal
            why = f"HTTP {e.code}" if isinstance(e, urllib.error.HTTPError) else redact(str(e))[:300]
            phase = write_outcome(e)
            self.journal.write("qbittorrent", "POST", path, dict(params), phase=phase, error=why, qbit=summary)
            if phase == "unknown":
                raise QbitUnsure(f"qBittorrent {path}: no answer ({why})") from None
            raise QbitError(f"qBittorrent {path}: {why}") from None
        except (urllib.error.URLError, http.client.HTTPException, OSError) as e:
            self.journal.write("qbittorrent", "POST", path, dict(params), phase="unknown", error=type(e).__name__,
                               qbit=summary)
            raise QbitUnsure(f"qBittorrent {path}: no answer ({type(e).__name__})")
        self.sent.append((path, dict(params)))
        self.journal.write("qbittorrent", "POST", path, dict(params), phase="ok", qbit=summary)


def plural_n(n, word):
    return f"{n} {word}" + ("" if n == 1 else "s")


def _tracker_host(url):
    """a tracker URL (or a bare host, as a journal row holds it) -> its host only: never a scheme, port, path, query
    or passkey"""
    u = str(url or "").strip()
    if u and "://" not in u:
        u = "//" + u
    try:
        h = urllib.parse.urlsplit(u).hostname or ""
    except ValueError:
        return ""
    h = h.lower()
    return h[:63] if re.fullmatch(r"[a-z0-9.-]{1,253}", h) else ""


_MSG_URL_RX = re.compile(r"(?i)\b[a-z][a-z0-9+.-]{1,10}://\S+|\bwww\.\S+")


def _tracker_message(msg):
    """a tracker's message as it may be stored or shown: redacted, URLs (passkeys live in them) taken out, short"""
    return app_words(_MSG_URL_RX.sub("[link]", redact(str(msg or ""))))[:150]


def _qb_tags(t):
    return {x.strip() for x in str(t.get("tags") or "").split(",") if x.strip()}


def qbit_summary(t, **extra):
    """what a journal row and the confirm page say about one torrent: never a path, cookie or key. A torrent of
    another client than the qBittorrent named qbit says which (client: its id, tid: "deluge", "qbit2"), so its Undo
    goes back to that server"""
    out = {"hash": str(t.get("hash") or "").lower(), "name": str(t.get("name") or "")[:200],
           "category": str(t.get("category") or "")[:60],
           "tracker": _tracker_host(t.get("tracker")),
           "size": t.get("size") if isinstance(t.get("size"), (int, float)) else None}
    cid = str(t.get("client_id") or t.get("client_kind") or t.get("client") or "qbit")
    if cid in TORRENT_WRITE_KINDS or (cid != "qbit" and QBIT_SERVER_RX.match(cid)):
        out["client"] = cid
    return dict(out, **extra)


def _qb_num(v):
    return isinstance(v, (int, float)) and not isinstance(v, bool)


def qb_category_value(t, key, unset, conf):
    """what this torrent's category sets for a share limit or the mode on qBittorrent 5.3, a parent category's when
    it sets none ("tv/kids" -> "tv"), as qBittorrent resolves it; unset when none does. conf: the "categories" of
    QbitClient.share_limits() or seed_prefs()."""
    cats, name = (conf or {}).get("categories") or {}, str(t.get("category") or "")
    while name:
        v = (cats.get(name) or {}).get(key, unset) if isinstance(cats.get(name), dict) else unset
        if v is not None and v != unset:
            return v
        name = name.rpartition("/")[0]
    return unset


def qb_share_mode(t, glob):
    """"MatchAny" (one limit met is enough) or "MatchAll" (every limit that is set), as qBittorrent 5.3 decides: the
    torrent's own, else its category's, else the app's. "" when it can't be told. An older qBittorrent and the other
    clients know only MatchAny."""
    m = t.get("share_limits_mode", "MatchAny")
    if m == "Default":
        if not glob or (t.get("category") and glob.get("categories") is None):
            return ""
        m = qb_category_value(t, "share_limits_mode", "Default", glob)
        if m == "Default":
            m = glob.get("share_limits_mode")
    return m if m in ("MatchAny", "MatchAll") else ""


def qbit_share_goal(t, glob):
    """(ratio limit, minutes limit) a torrent seeds to: qBittorrent's effective max_ratio / max_seeding_time where it
    gives them (-1: none), else the torrent's own ratio_limit / seeding_time_limit (-1: none; -2 or missing: its
    category's on 5.3, else the global limit, glob from QbitClient.share_limits()). None where there is no limit."""
    return qb_share_goals(t, glob)[:2]


def qb_share_goals(t, glob):
    """qbit_share_goal's two, and the minutes without activity (qBittorrent stops there too)"""
    g = glob or {}

    def pick(eff, own_key, gv):
        if _qb_num(eff):
            return eff if eff >= 0 else None
        own = t.get(own_key)
        if not _qb_num(own) or own == -2:
            own = qb_category_value(t, own_key, -2, g)
        if _qb_num(own) and own >= 0:
            return own
        if _qb_num(own) and own == -1:
            return None
        return gv if _qb_num(gv) and gv >= 0 else None
    return (pick(t.get("max_ratio"), "ratio_limit", g.get("ratio")),
            pick(t.get("max_seeding_time"), "seeding_time_limit", g.get("minutes")),
            pick(t.get("max_inactive_seeding_time"), "inactive_seeding_time_limit", g.get("inactive")))


SEED_FALLBACK_DAYS = 120


def seed_fallback(clients, days=SEED_FALLBACK_DAYS):
    """{torrent hash: (seed ratio, seed minutes, indexer)} from the arrs: each grab's indexer (history) and that
    indexer's seed settings in the arr (Prowlarr syncs them there). Used only for a torrent qBittorrent gives no seed
    goal. A library that can't be read adds nothing (those torrents keep "no seed goal": never done), nor does an
    indexer it has no more. (None, None, indexer): read, and that indexer has no goal"""
    since = (utcnow() - datetime.timedelta(days=days)).strftime("%Y-%m-%dT%H:%M:%SZ")
    out = {}
    for n, (cli, app, ver) in sorted((clients or {}).items()):
        if app not in ("radarr", "sonarr"):
            continue
        try:                                         # read-only and optional: anything odd adds nothing
            names = set()
            targets = _seed_targets(cli, names)
            recs = history_since(cli, since, ["grabbed"]) if targets is not None and names else []
        except Exception:                            # noqa: BLE001
            continue
        for r in recs if isinstance(recs, list) else []:
            if not isinstance(r, dict):
                continue
            d = r.get("data") if isinstance(r.get("data"), dict) else {}
            h, ix = str(r.get("downloadId") or "").lower(), d.get("indexer") or r.get("indexer")
            if h and ix in names and out.get(h, (None, None))[:2] == (None, None):    # one with a goal wins
                ratio, mins = seed_target_for(targets.get(ix), r.get("sourceTitle"))
                out[h] = (ratio if _qb_num(ratio) and ratio >= 0 else None,
                          mins if _qb_num(mins) and mins >= 0 else None, ix)
    return out


def seed_goal_and(t, conf):
    """True when this torrent's tracker (or its being private) is listed in qbit_writes.seed_goal_and"""
    lst = [str(x).lower() for x in ((conf or {}).get("seed_goal_and") or [])]
    if not lst:
        return False
    if "private" in lst and t.get("private") is True:
        return True
    host = _tracker_host(t.get("tracker")) or ""
    return any(host == x or host.endswith("." + x) for x in lst if x != "private")


def _seeded_seconds(t):
    """how long a torrent has seeded, or None when that isn't known. rTorrent keeps no clock: the time since it finished, as
    Radarr and Sonarr count it (RTorrent.cs), and only while it is seeding now: a stopped one may have seeded for less"""
    if _qb_num(t.get("seeding_time")):
        return t["seeding_time"]
    if t.get("client_kind") != "rtorrent" or t.get("state") not in ("uploading", "stalledUP"):
        return None
    ago = hours_since_finished(t, time.time())
    return ago * 3600 if ago is not None and ago >= 0 else None


def qbit_seed_done(t, glob, conf=None, fallback=None):
    """"" when the torrent finished and met its seed goal (ratio or seeding time: qBittorrent's own share limit acts on
    either, or on every limit that is set when its mode is MatchAll (qb_share_mode); ratio AND time for a tracker in
    qbit_writes.seed_goal_and); else why not. fallback: {hash: (ratio,
    minutes, indexer)} from the indexer's seed settings, used only when qBittorrent sets no goal at all.
    1.3.0 (the owner's yes of 2026-12-29), by the arrs' own rules: Transmission's own idle limit is its seeding time goal,
    never below the indexer's and only when that was read and isn't a ratio alone, and rTorrent's time counts from when it finished (_seeded_seconds)"""
    if (t.get("progress") or 0) < 1:
        return "not finished"
    r, m, idle = qb_share_goals(t, glob)
    own = t.get("inactive_seeding_time_limit")
    if t.get("client_kind") == "transmission" and _qb_num(own) and own > 0:
        fb = (fallback or {}).get(str(t.get("hash") or "").lower())
        if fb and (fb[1] is not None or fb[0] is None):
            m, idle = max(own, fb[1] or 0), None
    seeded = _seeded_seconds(t)
    src = ""
    if r is None and m is None:
        fb = (fallback or {}).get(str(t.get("hash") or "").lower())
        if fb and (fb[0] is not None or fb[1] is not None):
            r, m, src = fb[0], fb[1], f" (the seed settings of indexer {fb[2]})"
    if r is None and m is None:
        return ("no seed goal is set for it (torrent or global share limit" +
                (f"; its limit of {idle:g} idle minutes isn't read as one" if idle is not None else "") + "), so it is never done")
    ok_r = r is not None and (t.get("ratio") or 0) >= r
    ok_m = m is not None and seeded is not None and seeded >= m * 60
    if seed_goal_and(t, conf):
        if r is None or m is None:
            return ("its tracker needs ratio and seeding time (qbit_writes.seed_goal_and), and only one is set" + src)
        if ok_r and ok_m:
            return ""
    elif src and (ok_r or ok_m):                     # an indexer's goal: qBittorrent's mode is about its own limits
        return ""
    elif not src and qb_share_mode(t, glob) != "MatchAny":
        if not qb_share_mode(t, glob):
            return "whether qBittorrent wants one of its share limits met or all of them could not be read"
        last = _qb_float(t.get("last_activity"))
        ok_i = idle is None or bool(last and time.time() - last >= idle * 60)
        if (r is None or ok_r) and (m is None or ok_m) and ok_i:
            return ""
        if (r is None or ok_r) and (m is None or ok_m):
            return f"qBittorrent wants every share limit met, and it was active in the last {idle:g} minutes"
    elif ok_r or ok_m:
        return ""
    if seeded is not None:
        time_ = f"seeded {int(seeded) // 3600} h" + (f" of {m / 60:g} h" if m is not None else "")
    else:
        time_ = "how long it has seeded isn't known" + (f" (the goal is {m / 60:g} h)" if m is not None else "")
    return f"ratio {float(t.get('ratio') or 0):.2f}" + (f" of {r:g}" if r is not None else "") + f", {time_}{src}"


def qbit_unregistered(cl, h):
    """what a tracker says when it dropped the torrent for good (QB_UNREGISTERED, and no tracker works); "" if not"""
    return qbit_unregistered_host(cl, h)[0]


def qbit_unregistered_host(cl, h):
    """(what the tracker says, the tracker's host) when it dropped the torrent for good; ("", "") if not"""
    kind, host, msg = qbit_trackers_say(cl, h)
    return (msg, host) if kind == "unreg" else ("", "")


def qbit_trackers_say(cl, h):
    """(kind, host, message) of one torrent's trackers, read now: "unreg" when no tracker works and one says it dropped
    the torrent, "unreachable" / "error" when no tracker works for another reason, "works" when one does (or has not
    been asked yet), "none" when it has none, "" when they can't be read"""
    try:
        trs = cl.get("torrents/trackers", hash=h) or []
    except (QbitError, PermissionError):
        return "", "", ""
    real = [x for x in trs if isinstance(x, dict) and not str(x.get("url") or "").startswith("**")]
    bad = [(str(x.get("msg") or ""), x.get("url")) for x in real if x.get("status") in QB_TRACKER_NOT_WORKING]
    if not real:
        return "none", "", ""
    if len(bad) < len(real):
        return "works", "", ""
    hit = next(((m, u) for m, u in bad if QB_UNREGISTERED.search(m)), None)
    if hit:
        return "unreg", _tracker_host(hit[1]), _tracker_message(hit[0])
    kind = "unreachable" if any(x.get("status") == QB_TRACKER_UNREACHABLE for x in real) else "error"
    return kind, _tracker_host(bad[0][1]), _tracker_message(bad[0][0]) or "not working"


def qb_tracker_flags(snap):
    """{client id: {hash: a tracker of it fails}} from each qBittorrent 5.2 or newer (sync/maindata); a client that
    doesn't say isn't in it. From 5.1 on a torrent's "tracker" is filled whether it works or not, so an empty one no
    longer finds the broken ones. Read once a snapshot"""
    if "tracker_flags" not in snap:
        out = {}
        for k, cl in (snap.get("clients") or {}).items():
            if id_kind(k) != "qbit":
                continue
            try:
                d = cl.get("sync/maindata")
            except (QbitError, PermissionError):
                continue
            ts = d.get("torrents") if isinstance(d, dict) else None
            flags = {str(h).lower(): bool(t["has_tracker_error"] or t.get("has_other_announce_error"))
                     for h, t in (ts.items() if isinstance(ts, dict) else ())
                     if isinstance(t, dict) and "has_tracker_error" in t}
            if flags:
                out[k] = flags
        snap["tracker_flags"] = out
    return snap["tracker_flags"]


def tracker_lookups(snap, ts, limit, first=(), after=""):
    """whose trackers to read now -> (look, skipped, next), at most limit of these torrents and first. Where the client says
    which torrents have a failing tracker (qb_tracker_flags), only those; else the ones in error, stalled or with no
    tracker named. first: hashes read every time (named by a button, or seen unregistered before); then the ones most likely broken, then the idle ones, going on after `after` where the last run stopped (next).
    skipped: the hashes left for a later run"""
    flags, always, ranks = qb_tracker_flags(snap), [], ([], [])
    for t in ts:
        h, s = str(t.get("hash") or "").lower(), t.get("state")
        fails = (flags.get(tid(t)) or {}).get(h)
        if h in first:
            always.append(t)
        elif fails or not t.get("tracker") or (fails is None and s in ("error", "missingFiles")):
            ranks[0].append(t)
        elif fails is None and s in ("stalledDL", "stalledUP"):
            ranks[1].append(t)
    look, left = always, []
    nxt, room = "", max(0, limit)
    for group in ranks:
        group.sort(key=lambda t: (str(t["hash"]).lower() <= after, str(t["hash"]).lower()))
        if group[room:]:
            nxt = nxt or (str(group[room - 1]["hash"]).lower() if room else after)
        look, left = look + group[:room], left + group[room:]
        room = max(0, room - len(group))
    return look, {str(t.get("hash") or "").lower() for t in left}, nxt


def qbit_unreg_scan(snap, qb, lookups=200, seen=None, named=()):
    """which torrents say unregistered now, and per tracker host how many of its torrents do, from at most lookups
    torrents (tracker_lookups; the named ones, and those seen unregistered before, always). seen: qbit_unreg_load's.
    -> {"unreg": {hash: (message, host)}, "hosts": {host: {"unreg": n, "working": m, "unknown": k}}, "skipped": the
    hashes that may be unregistered and weren't read, "next": where the next run goes on, "complete": bool}. A torrent
    counts once for its tracker: unregistered, working, or unknown (not read, or failing for another reason)"""
    seen = seen or {}
    # a torrent in two clients counts for its tracker too (it is never removed: qbit_check refuses also_in)
    ts = list((snap.get("torrents") or {}).values())
    look, skipped, nxt = tracker_lookups(snap, ts, lookups, {str(h).lower() for h in named} | {
        h for h in seen if h != "_next"}, str(seen.get("_next") or ""))
    out = {"unreg": {}, "hosts": collections.defaultdict(lambda: {"unreg": 0, "working": 0, "unknown": 0})}
    said = {}
    for t in look:
        h = str(t.get("hash") or "").lower()
        said[h], host, msg = qbit_trackers_say((snap.get("clients") or {}).get(tid(t)) or qb, h)
        if said[h] == "unreg":
            out["unreg"][h] = (msg, host)
            out["hosts"][host]["unreg"] += 1
        elif not said[h]:
            skipped.add(h)
    for t in ts:
        h = str(t.get("hash") or "").lower()
        if t.get("tracker") and h not in out["unreg"]:
            known = said.get(h) == "works" or h not in said and h not in skipped
            out["hosts"][_tracker_host(t.get("tracker"))]["working" if known else "unknown"] += 1
    return dict(out, hosts=dict(out["hosts"]), skipped=skipped, next=nxt, complete=not skipped)


def qbit_unreg_outages(scan, share):
    """{tracker host: why} for trackers where more than share of their torrents say unregistered at once"""
    held = {}
    for host, c in (scan.get("hosts") or {}).items():
        tot = c["unreg"] + c["working"]             # the ones read; the rest only say how big the tracker is
        if c["unreg"] and tot + c.get("unknown", 0) >= QBIT_UNREG_MIN_TORRENTS and c["unreg"] / tot > share:
            held[host] = (f"tracker outage likely: {c['unreg']} of {tot} of its torrents say unregistered at once, so "
                          "Remove unregistered waits until most of them work again")
    return held


def qbit_unreg_load(model):
    """state/qbit-unregistered-seen.json: {hash: first seen unregistered}, and "_next" (qbit_unreg_scan's next)"""
    old = read_json_quiet(state_path(model, QBIT_UNREG_SEEN))
    return {h: v for h, v in old.items() if _plain_int(v) or h == "_next"} if isinstance(old, dict) else {}


def qbit_unreg_seen(model, scan, now_ts=None, save=True):
    """first-seen times of the torrents that say unregistered now (qbit_unreg_load): kept for the ones still saying
    so, and for one this scan couldn't look up; dropped for the rest, so a tracker that works again starts the wait
    over."""
    now_ts = int(now_ts or time.time())
    path = state_path(model, QBIT_UNREG_SEEN)
    old = qbit_unreg_load(model)
    new = {h: int(old[h]) if _plain_int(old.get(h)) else now_ts for h in scan.get("unreg") or {}}
    new.update({h: old[h] for h in scan.get("skipped") or () if h not in new and _plain_int(old.get(h))})
    if save:
        try:
            write_json_atomic(path, dict(new, _next=scan["next"]) if scan.get("next") else new)
        except OSError:
            pass
    return new


USENET_BLOCKS = ("sab", "nzbget")


def usenet_client_groups(c):
    """usenet_client_dirs, a list for each server of each client: [[folder, ...], ...]"""
    return [[v for k, v in conf["path_map"].items() if isinstance(k, str) and not k.startswith("_") and isinstance(v, str)]
            for blk in USENET_BLOCKS for conf in block_confs(c, blk) if isinstance(conf.get("path_map"), dict)]


def usenet_client_dirs(c):
    """the local folders sab.path_map and nzbget.path_map point at: the Usenet clients' download folders, never
    walked, moved or deleted in (whatever they are named; a 'usenet' path component is refused anyway)"""
    return [x for g in usenet_client_groups(c) for x in g]       # every server of each: a second SABnzbd's folders too


def usenet_known_dirs(model):
    """the folders SABnzbd itself says it saves to (its complete_dir and download_dir, from the last usenet-audit report),
    as folders here; [] when unknown. The report holds the first server's; NZBGet doesn't tell"""
    confs = block_confs(model, "sab")
    pm = {k: v for k, v in ((confs[0].get("path_map") if confs else None) or {}).items()
          if not k.startswith("_") and isinstance(v, str)}
    if not pm:
        return []
    rep = read_json_quiet(state_path(model, "usenet-audit.json"))
    sets = rep.get("settings") if isinstance(rep, dict) else None
    got = [_map_path(sets.get(k), pm) for k in ("complete_dir", "download_dir")] if isinstance(sets, dict) else []
    return [os.path.normpath(x) for x in got if x]


def usenet_untold_dirs(c):
    """1.2.8 (106): the folders nzbget.path_map points at. NZBGet's own download folder isn't known: the call that tells it also
    tells its passwords, so it is never made"""
    return [v for conf in block_confs(c, "nzbget") if isinstance(conf.get("path_map"), dict)
            for k, v in conf["path_map"].items() if isinstance(k, str) and not k.startswith("_") and isinstance(v, str)]


def usenet_own_folders(roots, folders, known=(), untold=()):
    """1.2.1: THE rule for which of the Usenet clients' folders (roots: usenet_client_groups) are theirs, so that nothing in
    them is ever touched (AGENTS.md): every one, also when a storage or torrent folder points there or lies in it. Only
    one kind is left out: a shared folder that holds one of `folders` (the mapped library or torrent folders here) and,
    apart from it, the real Usenet folder: one named usenet (up to two levels down; its name refuses it), or one of
    `known` (usenet_known_dirs), which then counts in its place. With two clients (or two servers) on shared folders none is
    left out: the folder found is one client's, and says nothing about where the other one saves. 1.2.8, for a torrent's
    files: nor is a folder of `untold` (usenet_untold_dirs): a folder named usenet needn't be that client's. roots may be one
    client's plain list. -> the folders, as given and with symlinks resolved"""
    known, untold = ([os.path.normpath(str(x)) for x in xs] for xs in (known, untold))
    out = list(known)
    groups = [[os.path.normpath(str(x)) for x in g] for g in ([[r for r in roots if isinstance(r, str)]] +
                                                              [r for r in roots if not isinstance(r, str)])]
    shared = {x for g in groups for x in g if any(_path_under(os.path.normpath(str(m)), x) for m in folders)}
    alone = sum(1 for g in groups if shared & set(g)) < 2
    for x in (x for g in groups for x in g):
        inside = [k for k in known if k != x and _path_under(k, x)]
        if x in shared and alone and x not in untold and (inside or _holds_usenet(x)):
            continue                            # (one that SABnzbd itself saves right into is in `known`: refused all the same)
        out.append(x)
    return out + [os.path.realpath(x) for x in out]


def _holds_usenet(top):
    """is there a folder named usenet in this folder, or in one of its folders? Not readable: no"""
    def dirs(p):
        try:
            with os.scandir(p) as it:
                return [e.path for e in it if e.is_dir(follow_symlinks=False)]
        except OSError:
            return []
    first = dirs(top)
    return any(os.path.basename(d).lower() == "usenet" for x in ([first], map(dirs, first)) for y in x for d in y)


def usenet_place_words(paths, folders, own, untold=()):
    """"" when none of these paths (an app's, a client's, or one here) is in a Usenet folder or holds one, as given or
    with symlinks resolved; else where they are, to follow "it is": plain, or with the setting to correct when only a
    client's folder setting that covers a mapped library or torrent folder says so. own: usenet_own_folders; untold: usenet_untold_dirs"""
    ps = [q for p in paths if p for q in (str(p).replace("\\", "/"), os.path.realpath(str(p)))]
    if any(usenet_forbidden(p) for p in ps):
        return "in a Usenet folder"
    hit = [x for x in own if any(usenet_forbidden(p, (x,)) or _path_under(x, p) for p in ps)]
    if not hit:
        return ""
    if all(any(_path_under(os.path.normpath(str(m)), x) or _path_under(os.path.realpath(str(m)), x) for m in folders)
           for x in hit):
        if {x for u in untold for x in (os.path.normpath(str(u)), os.path.realpath(str(u)))} >= set(hit):
            return ("in a Usenet folder as far as anyone can tell, because the Folders setting of NZBGet covers it and NZBGet doesn't "
                    "tell where in it its own downloads are. Set that to NZBGet's own download folder (Settings → Integrations)")
        return ("in a Usenet folder, because the Folders setting of SABnzbd or NZBGet covers it. If it is no Usenet folder, "
                "set that to the client's own download folder (Settings → Integrations)")
    return "in a Usenet folder"


def usenet_place(model, paths, folders):
    """usenet_place_words for a caller with the config: Delete this copy… and Replace file… ask this one"""
    return usenet_place_words(paths, folders, usenet_own_folders(usenet_client_groups(model.c), folders, usenet_known_dirs(model)))


def _sab_forbid(model):
    """the Usenet clients' local folders, normalized (the Usenet side: never touched)"""
    return [os.path.normpath(v) for v in usenet_client_dirs(model.c) if v.startswith("/")]


def qbit_library_guard(model, clients, snap, full=True):
    """what Remove with files and Tag obsolete need to tell a torrent folder from the library:
    {"why": "" or why it couldn't be built, "dl_roots": qBittorrent's save paths (default, temp, each
    category's) and the configured torrent_roots, here; "arr_roots": every arr's root folders, here; "refs": every
    library file an arr lists, here (None when full is False: torrent-audit's report reads only the root folders);
    "forbid": sab.path_map's folders}. Fails closed: an arr not read, a root folder or file outside storage.path_map
    sets why, and then no payload is deleted with its files."""
    g = {"why": "", "dl_roots": [], "arr_roots": [], "refs": set() if full else None, "forbid": _sab_forbid(model),
         "full": full}
    conf = _storage_conf(model)
    if not conf:
        g["why"] = "no storage.path_map, so the library folders can't be told apart from the torrent folders"
        return g
    pm = conf["path_map"]
    for n, ic in sorted((model.c.get("instances") or {}).items()):
        if isinstance(ic, dict) and ic.get("app") in ("radarr", "sonarr") and n not in (clients or {}):
            g["why"] = f"{n} could not be read, so its library folders can't be ruled out"
            return g
    arr_roots = set()
    for n, (cli, app, ver) in sorted((clients or {}).items()):
        try:
            if full and app in ("radarr", "sonarr"):
                _, files, _, roots, _ = storage_read(cli, app)
            else:
                files, roots = [], [r.get("path") for r in get_list(cli, "/rootfolder")]
        except Exception as e:
            g["why"] = f"{n} could not be read ({redact(str(e))[:60]})"
            return g
        for r in roots:
            lr = _map_path(r, pm) if isinstance(r, str) and r else None
            if not lr:
                g["why"] = f"{n}: root folder {str(r)[:80]} is outside storage.path_map"
                return g
            arr_roots.add(os.path.normpath(lr))
        for it, f in files:
            ap = _arr_file_path(it, f)
            lp = _map_path(ap, pm) if ap else None
            if not lp:
                g["why"] = f"{n} has a file outside storage.path_map, so a library file can't be ruled out"
                return g
            g["refs"].add(os.path.normpath(lp))
            g["refs"].add(os.path.realpath(lp))
    if not arr_roots:
        g["why"] = "no app root folder was read, so the library folders can't be told apart"
        return g
    g["arr_roots"] = sorted(arr_roots | {os.path.realpath(r) for r in arr_roots})
    dl = [os.path.normpath(x) for x in (conf.get("torrent_roots") or []) + list(snap.get("torrent_roots") or [])
          if isinstance(x, str) and x.startswith("/")]
    for cid, qb in sorted((snap.get("clients") or {}).items()):       # every qBittorrent's save paths
        qpm = (snap.get("path_maps") or {}).get(cid) or {}
        if id_kind(cid) != "qbit" or qb is None or not qpm:
            continue
        try:
            prefs = qb.preferences() or {}
        except (QbitError, PermissionError, AttributeError, OSError):
            prefs = {}
        try:
            cats = qb.get("torrents/categories") or {}
        except (QbitError, PermissionError, AttributeError, OSError):
            cats = {}
        base = prefs.get("save_path") if isinstance(prefs.get("save_path"), str) else ""
        paths = [base] + ([prefs.get("temp_path")] if prefs.get("temp_path_enabled") else [])
        for c in (cats.values() if isinstance(cats, dict) else []):
            sp = c.get("savePath") if isinstance(c, dict) else None
            if isinstance(sp, str) and sp:
                paths.append(sp if sp.startswith("/") else (base.rstrip("/") + "/" + sp if base else ""))
        for sp in paths:
            lp = _map_path(sp, qpm) if isinstance(sp, str) and sp.startswith("/") else None
            if lp:
                dl.append(os.path.normpath(lp))
    # a "download folder" that is, or holds, a library root tells nothing apart: left out
    g["dl_roots"] = sorted({r for r in dl if r != "/" and not any(_path_under(a, r) for a in g["arr_roots"])})
    return g


def _payload_has_link(lp):
    """True when the payload is, holds, or sits below a symlink (or can't be walked in full)"""
    if os.path.islink(lp) or os.path.realpath(lp) != os.path.normpath(lp):
        return True
    if os.path.isfile(lp):
        return False
    errs = []
    for d, dirs, files in os.walk(lp, onerror=errs.append):
        if any(os.path.islink(os.path.join(d, x)) for x in dirs + files):
            return True
    return bool(errs)


def qbit_library_refusal(lp, lib, deleting=True):
    """"" when the payload at lp (here) is in a torrent download folder and not in the library; else why. lib:
    qbit_library_guard. Fails closed. deleting=False (Tag obsolete): the arr root folders and files only"""
    if not lib or lib.get("why"):
        return f"the library check couldn't run ({(lib or {}).get('why') or 'not run'})"
    np_, real = os.path.normpath(lp), os.path.realpath(lp)
    fb = lib.get("forbid") or []
    if usenet_forbidden(np_, fb) or usenet_forbidden(real, fb) or \
            usenet_forbidden(real, [os.path.realpath(x) for x in fb]):
        return "its files are in a Usenet folder"
    for a in lib.get("arr_roots") or []:
        if _path_under(np_, a) or _path_under(a, np_) or _path_under(real, a) or _path_under(a, real):
            return "it is in (or holds) an app's root folder: library files are never deleted with a torrent"
    if deleting:
        if _payload_has_link(np_):
            return "a symlink is on its path or in it, so library files can't be ruled out"
        if not any(np_ != r and _path_under(np_, r) and _path_under(real, os.path.realpath(r))
                   for r in lib.get("dl_roots") or []):
            return "it is not inside a known torrent download folder (qBittorrent's save paths, torrent_roots)"
    refs = lib.get("refs")
    if refs is None:
        return "" if not lib.get("full") else "Radarr and Sonarr's files weren't read"
    if np_ in refs or real in refs:
        return "an app lists it as a library file"
    files = _payload_files(np_)
    if files is None:
        return "its files could not all be read"
    for p, _ in files:
        if p in refs or os.path.realpath(p) in refs:
            return "an app lists one of its files as a library file"
    return ""


def qbit_files_ok(t, snap, lib=None):
    """(True, "") when the torrent's files may be deleted with it: no other torrent shares them (cross-seed:
    shared_payload_reason), they sit in a known torrent download folder and not in the library (no arr root folder,
    no arr-listed file, no symlink, no Usenet folder: qbit_library_refusal, lib from qbit_library_guard), and no file
    has a second link (imported into the library, or a hardlinked cross-seed); else (False, why). Fails closed: files
    that can't be read here, or a library check that couldn't run, keep them."""
    why = shared_payload_reason(t, snap)
    if why:
        return False, why
    lp = _xseed_state(snap)["local"].get(str(t.get("hash") or "").lower())
    if not lp or not os.path.exists(lp):
        return False, "its files aren't readable here"
    if usenet_forbidden(lp) or usenet_forbidden(os.path.realpath(lp)):
        return False, "its files are in a Usenet folder"
    why = qbit_library_refusal(lp, lib)
    if why:
        return False, why
    files = _payload_files(lp)
    if not files:
        return False, "its files could not all be read"
    linked = [p for p, s in files if s.st_nlink > 1]
    if linked:
        return False, f"hardlinked into the library ({plural_n(len(linked), 'file')} with a second link)"
    return True, ""


def qbit_skip_ids(files, patterns, keep_mb=QBIT_SKIP_KEEP_MB, prios=None):
    """torrents/files -> [(index, old priority, name)] to set to 0: a file whose path or name matches a pattern
    (case-insensitive), still wanted; never a video bigger than keep_mb, never every wanted file of the torrent"""
    import fnmatch
    pats = [p.lower() for p in patterns or []]
    vids = {"." + x for x in CONTENT_RULES_DEFAULT["video"]}
    out, wanted = [], 0
    for i, f in enumerate(files or []):
        if not isinstance(f, dict) or f.get("priority") == 0:
            continue
        idx = f.get("index") if _plain_int(f.get("index")) else i
        name = str(f.get("name") or "")
        wanted += 1
        if not (_plain_int(f.get("priority")) and str(f.get("priority")) in (prios or QBIT_FILE_PRIOS)):
            continue        # a priority the undo couldn't put back exactly (qBittorrent: only 1, 6 and 7): left alone
        prio = f["priority"]
        low = name.lower()
        big_video = os.path.splitext(low)[1] in vids and (f.get("size") or 0) > keep_mb * 1048576
        if not big_video and any(fnmatch.fnmatchcase(low, p) or fnmatch.fnmatchcase(low.rsplit("/", 1)[-1], p)
                                 for p in pats):
            out.append((idx, prio, name[:200]))
    return out if len(out) < wanted else []


def arr_queue_ids(clients, model=None, why=None):
    """lower-case download ids in every arr queue, or None when one could not be read in full or may not be complete
    (queue_unsettled; fail closed); why, a list, then gets (its name, what is wrong). With the model, a configured Radarr or Sonarr that connect() couldn't reach (it leaves those out) is None too: a
    torrent it still has queued must not look untracked. Lidarr's queue counts too (found as queue-clean finds it,
    not in the config): a Lidarr that is found but can't be read is None the same way."""
    why = [] if why is None else why
    if model is not None:
        for n, ic in (model.c.get("instances") or {}).items():
            if isinstance(ic, dict) and ic.get("app") in ("radarr", "sonarr") and n not in (clients or {}):
                why.append((n, "it can't be reached"))
                return None
        if not any(c[1] == "lidarr" for c in (clients or {}).values()):
            missed = []
            lid = connect_lidarr(model, missed=missed, every=True)
            if missed:
                why.append(("Lidarr", "it can't be reached"))
                return None
            clients = dict(clients or {}, **lid)
    ids = set()
    for n, (cli, app, ver) in sorted(clients.items()):
        q, bad = queue_unread(cli, app)
        if q is None:
            why.append((n, bad))
            return None
        ids |= {str(r.get("downloadId") or "").lower() for r in q.get("records") or []}
    return ids


# Seed without limit (qbit-unlimit-seed): ratio, seeding-time and inactive-seeding limits to -1 (none), one torrent a
# write. It can only raise a limit: nothing is ever lowered on the way there, and -2 (back to the global limit) is
# sent only by its Undo. The inactive limit is lifted too: left at -2 under a global inactive limit (a minute, on some
# servers), the arr still counts the torrent at its goal (HasReachedInactiveSeedingTimeLimit) and removes it. The
# share-limit action and (qB 5.3+) the share mode are sent back as the torrent has them: qB 5.2 requires
# shareLimitAction and 5.3 shareLimitsMode, and qB resets a missing or unknown one to Default.
QBIT_SHARE_FIELDS = ("ratio_limit", "seeding_time_limit", "inactive_seeding_time_limit", "share_limit_action",
                     "share_limits_mode")


def qb_limit_text(v, ratio=False):
    """a share limit as qBittorrent's setShareLimits takes it ("-2", "-1", "1.5", "4320"), or None"""
    n = _qb_float(v)
    if n is None or n < -2 or (-2 < n < 0 and n != -1) or n > (9999 if ratio else 9999999):
        return None
    if n in (-2, -1):
        return str(int(n))
    if not ratio:
        return str(int(n)) if n == int(n) else None
    return f"{n:.6f}".rstrip("0").rstrip(".")


def qb_share_extras(t):
    """(the shareLimitAction / shareLimitsMode parameters this torrent's qBittorrent requires, echoed as it has them,
    why not) -> ({}, "") on qB before 5.2"""
    a, m = t.get("share_limit_action"), t.get("share_limits_mode")
    out = {}
    if m is not None and a is None:
        return None, "qBittorrent gave a share mode without a share action"
    if a is not None:
        if a not in QB_SHARE_ACTIONS:
            return None, f"unknown share limit action {str(a)[:30]!r}"
        out["shareLimitAction"] = a
    if m is not None:
        if m not in QB_SHARE_MODES:
            return None, f"unknown share limits mode {str(m)[:30]!r}"
        out["shareLimitsMode"] = m
    return out, ""


def qbit_unlimit_params(t):
    """(the setShareLimits parameters that take this torrent's ratio, seeding-time and inactive-seeding limits off,
    its limits now, why not)"""
    h = str(t.get("hash") or "").lower()
    if "inactive_seeding_time_limit" not in t:
        return None, None, "this qBittorrent is older than 4.6 (no inactive seeding limit to keep)"
    rl, sl = qb_limit_text(t.get("ratio_limit", -2), True), qb_limit_text(t.get("seeding_time_limit", -2))
    il = qb_limit_text(t.get("inactive_seeding_time_limit"))
    if None in (rl, sl, il):
        return None, None, "its share limits could not be read"
    if rl == "-1" and sl == "-1" and il == "-1":
        return None, None, "it already seeds with no ratio, time or inactivity limit"
    extras, why = qb_share_extras(t)
    if extras is None:
        return None, None, why
    before = {k: t.get(k) for k in QBIT_SHARE_FIELDS if k in t}
    params = dict({"hashes": h, "ratioLimit": "-1", "seedingTimeLimit": "-1", "inactiveSeedingTimeLimit": "-1"},
                  **extras)
    return params, before, ""


def qb_has_seed_limit(t, prefs):
    """True when a ratio, seeding-time or inactive-seeding limit applies to this torrent (its own; for -2 its
    category's on qBittorrent 5.3, else the global one), False when none does, None when that can't be read"""
    unknown = False
    for own, on_key in (("ratio_limit", "max_ratio_enabled"), ("seeding_time_limit", "max_seeding_time_enabled"),
                        ("inactive_seeding_time_limit", "max_inactive_seeding_time_enabled")):
        v = _qb_float(t.get(own, -2))
        if v == -2:
            v = _qb_float(qb_category_value(t, own, -2, prefs))
        if v is not None and v >= 0:
            return True
        if v == -2:
            if prefs is None or (t.get("category") and prefs.get("categories", {}) is None):
                unknown = True
            elif prefs.get(on_key):
                return True
    return None if unknown else False


def qbit_unlimit_undo_params(t, before):
    """(the setShareLimits parameters that put a torrent's ratio, seeding-time and inactive-seeding limits back, why
    not). Only while it still has the -1 / -1 this button set; the inactive limit goes back too while it is still the
    -1 this set (a press from before it lifted that limit left it as it was: then it is echoed as it is now), the
    action and mode are echoed as they are now."""
    h = str(t.get("hash") or "").lower()
    if qb_limit_text(t.get("ratio_limit"), True) != "-1" or qb_limit_text(t.get("seeding_time_limit")) != "-1":
        return None, "its limits changed since: left as they are"
    rl = qb_limit_text((before or {}).get("ratio_limit", -2), True)
    sl = qb_limit_text((before or {}).get("seeding_time_limit", -2))
    il = qb_limit_text(t.get("inactive_seeding_time_limit"))
    if il == "-1" and "inactive_seeding_time_limit" in (before or {}):
        il = qb_limit_text(before["inactive_seeding_time_limit"])
    extras, why = qb_share_extras(t)
    if None in (rl, sl, il) or extras is None:
        return None, why or "its limits could not be read"
    return dict({"hashes": h, "ratioLimit": rl, "seedingTimeLimit": sl, "inactiveSeedingTimeLimit": il},
                **extras), ""


def qbit_unlimit_undo_refusal(t, before, prefs, remove_completed, now_ts=None):
    """why putting the old limits back could make an arr remove the torrent with its files (an arr removes a stopped
    torrent at its seed goal: QBittorrent.cs), or "". Refused unless every arr is known to have Remove Completed off,
    and while the old limits would put it at its goal now (unknown counts as at its goal)."""
    if remove_completed is not False:
        return ("an app has Remove Completed on (or it can't be read): with its old limits back, an app could remove "
                "it with its files once it stops at its goal; set them in qBittorrent by hand if you want them")
    would = dict(t, ratio_limit=(before or {}).get("ratio_limit", -2),
                 seeding_time_limit=(before or {}).get("seeding_time_limit", -2))
    if qb_limit_text(t.get("inactive_seeding_time_limit")) == "-1" and "inactive_seeding_time_limit" in (before or {}):
        would["inactive_seeding_time_limit"] = before["inactive_seeding_time_limit"]
    if arr_seed_limit_reached(would, prefs, time.time() if now_ts is None else now_ts) is not False:
        return "with its old limits it would be at its seed goal now (or that can't be told)"
    return ""


QBIT_DO_CAN = {"qbit-remove-done": "remove", "qbit-remove-unreg": "remove", "qbit-remove-done-files": "remove",
               "qbit-remove-unreg-files": "remove", "qbit-skip-files": "skip", "qbit-tag-tracker": "tags",
               "qbit-tag-obsolete": "tags", "qbit-recheck": "recheck", "qbit-unlimit-seed": "unlimit"}


def _ctx_client(snap, t, ctx):
    """the client a row came from (its own reader in the snapshot, by its id), else ctx's qb (the tests' stand-in)"""
    return (snap.get("clients") or {}).get(tid(t)) or ctx.get("qb")


def qbit_check(do, t, snap, ctx):
    """one torrent, one action -> (ok, why, extra), read now. ctx: {"glob" (qBittorrent's) or "globs" ({kind: the
    client's share limits}), "tracked", "conf", "qb", "kinds" (the clients whose writes are on: any other is
    refused; None: a report, every client), "quarantine" (Remove with files moves files into the quarantine)}"""
    h = str(t.get("hash") or "").lower()
    kind = t.get("client_kind") or "qbit"
    if t.get("also_in"):
        return False, "in two torrent clients at once: left alone", {}
    if t.get("ignored"):
        return False, str(t["ignored"]), {}
    if ctx.get("kinds") is not None and tid(t) not in ctx["kinds"]:
        return False, f"{snap_label(snap, tid(t))}'s writes are off", {}
    if ctx.get("client") is not None and tid(t) != ctx["client"]:
        return False, f"it is in {snap_label(snap, tid(t))}, not the server this button names", {}
    why = torrent_can(kind, QBIT_DO_CAN.get(do, ""))
    if why:
        return False, why, {}
    cl = _ctx_client(snap, t, ctx)
    glob = (ctx.get("globs") or {}).get(tid(t), ctx.get("glob") if tid(t) == "qbit" else None)
    if do.startswith("qbit-remove") or do == "qbit-tag-obsolete":
        if ctx.get("tracked") is None:
            return False, f"{queue_unread_words(ctx.get('tracked_why'))}, so it may still be waiting to import", {}
        if h in ctx["tracked"]:
            return False, "an app still has it in its queue (not imported yet)", {}
    if do.startswith("qbit-remove") and kind == "rtorrent" and ctx.get("kinds") is not None:
        # the erase's own check, read now for the confirm page (RTorrentWriter.native reads it again before the send)
        why = rt_erase_refusal(cl, h) if cl is not None else "rTorrent can't be read"
        if why:
            return False, f"rTorrent: {why}", {}
    if do.startswith("qbit-remove-done"):
        why = qbit_seed_done(t, glob, ctx.get("conf"), ctx.get("seed_fb"))
        if why:
            return False, f"seed goal not met: {why}", {}
    if do.startswith("qbit-remove-unreg"):
        msg, host = qbit_unregistered_host(cl, h)
        if not msg:
            return False, "its tracker doesn't say unregistered now", {}
        held = (ctx.get("unreg_outage") or {}).get(host)
        if held:
            return False, held, {}
        seen, wait = ctx.get("unreg_seen"), ctx.get("unreg_wait_hours")
        if wait:
            first = (seen or {}).get(h)
            age = (time.time() - first) / 3600 if _plain_int(first) else 0
            if age < wait:
                return False, (f"unregistered for {age:.0f} h only (qbit_writes.unregistered_wait_hours: {wait}); a "
                               "tracker's hiccup clears in that time"), {}
    if do.startswith("qbit-remove"):
        if do.endswith("-files"):
            why = torrent_can(kind, "remove-files")
            if why and not ctx.get("quarantine"):
                return True, f"torrent only, files kept: {why}", {"delete_files": False}
            ok, why = qbit_files_ok(t, snap, ctx.get("lib"))
            return True, "" if ok else f"torrent only, files kept: {why}", {"delete_files": ok}
        return True, "", {"delete_files": False}
    if do == "qbit-skip-files":
        try:
            files = cl.get("torrents/files", hash=h) or []
        except (QbitError, PermissionError) as e:
            return False, f"its files could not be read ({str(e)[:60]})", {}
        ids = qbit_skip_ids(files, ctx["conf"]["skip_patterns"], prios=TORRENT_FILE_PRIOS.get(kind))
        if not ids:
            return False, "no wanted file matches qbit_writes.skip_patterns", {}
        # 1.1.3 (MEDIA-11): the size of just those files (None: the client gave no size for one of them)
        want = {x[0] for x in ids}
        sz = [x.get("size") for k, x in enumerate(files) if isinstance(x, dict) and x.get("index", k) in want]
        return True, "", {"files": ids, "size": sum(sz) if sz and all(_plain_int(x) for x in sz) else None}
    if do in ("qbit-tag-tracker", "qbit-tag-obsolete") and kind == "transmission" and not _qb_tags(t):
        return False, ("it has no label: its first label reads as its category (Radarr and Sonarr add theirs as one), so a "
                       "tag would read as its category"), {}
    if do == "qbit-tag-tracker":
        host = _tracker_host(t.get("tracker"))
        if not host:
            return False, "no working tracker to name", {}
        tag = (ctx["conf"].get("tracker_tag_prefix") or "") + host
        if not _QB_TAG.match(tag):
            return False, f"{tag!r} is not a tag qBittorrent takes", {}
        if tag in _qb_tags(t):
            return False, f"already tagged {tag}", {}
        return True, "", {"tags": tag}
    if do == "qbit-tag-obsolete":
        tag = ctx["conf"]["obsolete_tag"]
        if tag in _qb_tags(t):
            return False, f"already tagged {tag}", {}
        if (t.get("progress") or 0) < 1:
            return False, "not finished", {}
        linked = _outside_link(h, _xseed_state(snap))
        if linked is not False:
            return False, ("a library file still links to it" if linked else
                           "its files can't be read here, so a library link can't be ruled out"), {}
        why = qbit_library_refusal(_xseed_state(snap)["local"].get(h), ctx.get("lib"), deleting=False)
        if why:
            return False, f"not obsolete: {why}", {}
        return True, "", {"tags": tag}
    if do == "qbit-recheck":
        return True, "", {}
    if do == "qbit-unlimit-seed":
        params, before, why = qbit_unlimit_params(t)
        if params is None:
            return False, why, {}
        return True, "", {"params": params, "before": before}
    return False, "not a qBittorrent action", {}


def qbit_targets(raw, cap, one=False):
    parts = [x.strip().lower() for x in str(raw or "").split(",") if x.strip()]
    if not parts or len(set(parts)) != len(parts) or not all(_QB_HASH.match(x) for x in parts):
        die("--target: torrent hashes, comma-separated")
    if one and len(parts) != 1:
        die("--target: one torrent")
    if len(parts) > cap:
        die(f"--target: {len(parts)} torrents, more than one confirm takes (qbit_writes.max_per_confirm {cap})")
    return parts


QBIT_KEEP_ID = 12                    # characters of a hash the page sends for a torrent whose files stay: the form stays small
QBIT_TO_QUARANTINE = "q"             # first in the same list: the page said the files go to the quarantine
QBIT_TO_DELETE = "d"                 # or that they are deleted. One of the two is always first: a page that says neither is an old one
QBIT_KEEP_RX = re.compile(r"[qd](?:,[0-9a-f]{12})*\Z")
QBIT_NO_WORD = ("that confirm page doesn't say which files stay (it is from before an update): nothing was sent. Reload the page it came "
                "from and press the button again")
QBIT_KEPT_AS_SAID = "the confirm page said they stay"


def qbit_keep_as_said(raw, do, hashes, to_q=False):
    """1.2.8 (confirms-1): act --keep-files, the torrents whose files the confirm page said stay -> the starts of their hashes.
    Refused for another button, and when one names no torrent of this press; and when the page said the files go to the
    quarantine (QBIT_TO_QUARANTINE) and they would be deleted now (to_q False: it was turned off since)"""
    if raw in (None, ""):
        return ()
    said = tuple(str(raw).split(","))
    if do not in QBIT_DANGER_ACTIONS or not QBIT_KEEP_RX.match(str(raw)) or \
            not all(any(h.startswith(k) for h in hashes) for k in said[1:]):
        die("--keep-files: q or d, then the first 12 characters of hashes in --target, with a Remove with files button: nothing was sent")
    if QBIT_TO_QUARANTINE in said and not to_q:
        die("the confirm page said the files go to the quarantine, and that is off now, so they would be deleted: nothing was "
            "sent. Press the button again to see what it would do")
    return said[1:]


def qbit_plan(do, hashes, snap, ctx):
    """-> rows [qbit_summary + ok, why, and what the write needs], all read now: the confirm page and the write"""
    rows = []
    ts = snap.get("torrents") or {}
    for h in hashes:
        t = ts.get(h)
        if t is None:
            rows.append(dict(qbit_summary({"hash": h}), ok=False, why="not in the torrent client now"))
            continue
        ok, why, extra = qbit_check(do, t, snap, ctx)
        rows.append(dict(qbit_summary(t), ok=ok, why=why, **extra))
    return rows


def journal_rows(jdir, key, days=60, interrupted=False):
    """[(entry, entry[key])] for the ok rows of the actions journals that carry key (newest file first).
    interrupted: also the attempt rows that never got an outcome (the run was stopped, killed or timed out between
    the change and its "ok" line), marked by entry["phase"] == "attempt": the change may or may not have happened,
    so the caller checks before it offers anything for them."""
    out, tried, ended = [], [], set()
    try:
        names = sorted((f for f in os.listdir(jdir) if re.fullmatch(r"actions-\d{8}\.jsonl", f)), reverse=True)
    except OSError:
        return out
    for f in names[:days]:
        try:
            # 1.3.0: always the file, the record an Undo and Empty expired… rest on, never the state database's copy
            with open(os.path.join(jdir, f), encoding="utf-8", errors="replace") as fh:
                for line in fh:
                    try:
                        r = json.loads(line)
                    except ValueError:
                        continue
                    if not (isinstance(r, dict) and isinstance(r.get(key), dict)):
                        continue
                    if r.get("phase") == "ok":
                        out.append((r, r[key]))
                    if interrupted:
                        if r.get("phase") == "attempt":
                            tried.append((r, r[key]))
                        else:
                            ended.add(json.dumps(r[key], sort_keys=True, default=str))
        except OSError:
            continue
    return out + [(r, q) for r, q in tried if json.dumps(q, sort_keys=True, default=str) not in ended]


def quarantine_moved(q):
    """a journaled quarantine move (or one cut off before its ok line) whose file is in the quarantine now"""
    return os.path.lexists(str(q.get("dst") or "")) and not os.path.lexists(str(q.get("src") or ""))


def qbit_undo_left(rows, batch):
    """what one qBittorrent batch changed and an Undo hasn't put back yet (rows: the journaled summaries), a torrent
    at a time: an undo that stopped half way can go on. "part" marks an undo's write with more to come"""
    back = {q.get("hash") for q in rows if q.get("undo_of") == batch and not q.get("part")}
    return [q for q in rows if q.get("batch") == batch and not q.get("undo_of") and q.get("hash") not in back]


def _qbit_undo(snap, qb, jpath, b, preview, out, batch, model=None, remove_completed=None, kinds=("qbit",)):
    """undo one tag, skip-files or Seed without limit change, in the torrent server each change was made in (the
    journal row's client id: absent = "qbit"); refused for a server no longer in the config or a torrent that is in
    another server now (kinds: the client ids whose writes are on). remove_completed: arrs_remove_completed's answer
    (a stand-in for the tests; read only when the change set share limits)"""
    done = [q for _, q in journal_rows(os.path.dirname(jpath), "qbit") if q.get("do") in QBIT_UNDOABLE + ("qbit-undo",)]
    if not any(q.get("batch") == b and not q.get("undo_of") for q in done):
        die("no tag, skip-files, share-limit or category change with that id in the journals: nothing to undo")
    done = qbit_undo_left(done, b)
    if not done:
        die("that change was undone already")
    rows = []
    for r in done[:QBIT_WRITES_HARD_MAX]:
        t = (snap.get("torrents") or {}).get(str(r.get("hash") or ""))
        row = dict({k: r.get(k) for k in ("hash", "name", "category", "tracker", "size", "client")}, ok=t is not None,
                   why="" if t is not None else "not in the torrent client now", undo=r.get("do"))
        kind = (t or {}).get("client_kind") or "qbit"
        was = str(r.get("client") or "qbit")
        gone = model is not None and was not in torrent_ids(model)
        if gone:
            row.update(ok=False, why=f"{client_label(was)} is no longer in the config: nothing to undo it in")
        elif t is not None and was != tid(t):
            row.update(ok=False, why=f"it is in {snap_label(snap, tid(t))} now, not where it was changed "
                                     f"({snap_label(snap, was)})")
        elif t is not None and tid(t) not in kinds:
            row.update(ok=False, why=f"{snap_label(snap, tid(t))}'s writes are off")
        elif t is not None and t.get("also_in"):
            row.update(ok=False, why="in two torrent clients at once: left alone")
        if r.get("do") == "qbit-skip-files":
            row["files"] = [x for x in r.get("files") or [] if isinstance(x, list) and len(x) == 3]
        elif r.get("do") == "qbit-unlimit-seed":
            row["before"] = r.get("before") if isinstance(r.get("before"), dict) else {}
        elif r.get("do") == "qbit-category-move":
            back, moved_to = str(r.get("category_before") or ""), str(r.get("category_to") or "")
            row["category_back"] = back
            raw = r.get("category_before_raw")
            row["category_back_raw"] = raw if isinstance(raw, str) and _RT_LABEL.match(raw) and \
                urllib.parse.unquote(raw) == back else ""
            if t is not None:
                why = ("" if str(t.get("category") or "") == moved_to else
                       f"its category is {str(t.get('category') or 'none')!r} now, not {moved_to!r}: left alone")
                if not why and not back:
                    why = "it had no category before: set one in the torrent client by hand"
                elif not why and not torrent_label_ok(kind, back, row["category_back_raw"]):
                    why = (f"its old {'category' if kind == 'qbit' else 'label'} {back[:64]!r} isn't one this tool "
                           f"writes: set it in {DL_CLIENT_LABELS.get(kind, kind)} by hand")
                # rTorrent has a label only while a torrent has it: the move's own row may bring the old one back
                why = why or torrent_category_block(t, snap, back, own_move=r)
                if not why and torrent_category_block(t, snap, back):
                    row["label_gone"] = True
                if why and row["ok"]:
                    row.update(ok=False, why=why)
        else:
            row["tags"] = r.get("tags")
        rows.append(row)
    if any(r["undo"] == "qbit-unlimit-seed" and r["ok"] for r in rows):
        rc_by, prefs_by = {}, {}
        for row in rows:
            if row["undo"] != "qbit-unlimit-seed" or not row["ok"]:
                continue
            t = snap["torrents"][row["hash"]]
            kind, cid = t.get("client_kind") or "qbit", tid(t)
            if cid not in rc_by:
                rc_by[cid] = remove_completed if remove_completed is not None else \
                    (arrs_remove_completed(model, kinds=(kind,)) if model is not None else None)
                try:
                    prefs_by[cid] = _ctx_client(snap, t, {"qb": qb}).seed_prefs()
                except (QbitError, PermissionError, AttributeError):
                    prefs_by[cid] = None
            params, why = qbit_unlimit_undo_params(t, row["before"])
            why = why or qbit_unlimit_undo_refusal(t, row["before"], prefs_by[cid], rc_by[cid])
            if why:
                row.update(ok=False, why=why)
            else:
                row["params"] = params
    if preview:
        return out(ok=True, preview={"do": "qbit-undo", "rows": rows, "batch": b})
    label = " + ".join(snap_label(snap, k) for k in sorted({r.get("client") or "qbit" for r in rows},
                                                           key=id_order)) or "qBittorrent"
    clients = dict(snap.get("clients") or {})
    if qb is not None:
        clients.setdefault("qbit", qb)
    tw = TorrentWriters(snap, _ActJournal(jpath, f"{label}: undo {b}"), QBIT_WRITES_HARD_MAX, kinds,
                        category_ok=any(r["undo"] == "qbit-category-move" and r["ok"] for r in rows), clients=clients)
    go, failed, back = [r for r in rows if r["ok"]], {}, set()

    def undo_row(row, more):
        """put one journaled change back; more: another change of the same torrent follows"""
        summ = dict(qbit_summary(row), do="qbit-undo", undo_of=b, batch=batch)
        w = tw.get(row.get("client"))
        prios = ("0",) + TORRENT_FILE_PRIOS.get(id_kind(row.get("client")), ())
        if row["undo"] == "qbit-skip-files":
            by = collections.defaultdict(list)
            for idx, prio, _ in row["files"]:
                if _plain_int(idx) and str(prio) in prios and str(prio) != "0":
                    by[str(prio)].append(str(idx))
            parts = [(prio, ids[i:i + QB_FILE_IDS_MAX]) for prio, ids in sorted(by.items())
                     for i in range(0, len(ids), QB_FILE_IDS_MAX)]     # one write takes up to 1000 file indexes
            for k, (prio, ids) in enumerate(parts):
                w.write("torrents/filePrio", {"hash": row["hash"], "id": "|".join(ids), "priority": prio},
                        dict(summ, part=True) if more or k < len(parts) - 1 else summ)
        elif row["undo"] == "qbit-unlimit-seed":
            w.write("torrents/setShareLimits", row["params"], dict(summ, limits=row["params"]))
        elif row.get("label_gone"):
            move = next(r for r in done if r["hash"] == row["hash"] and r.get("do") == "qbit-category-move")
            tw.undo_label(move, dict(summ, category_to=row["category_back"]))
        elif row["undo"] == "qbit-category-move":
            w.write("torrents/setCategory", {"hashes": row["hash"],
                                             "category": row.get("category_back_raw") or row["category_back"]},
                    dict(summ, category_to=row["category_back"]))
        elif isinstance(row.get("tags"), str) and _QB_TAG.match(row["tags"]):
            w.write("torrents/removeTags", {"hashes": row["hash"], "tags": row["tags"]}, summ)

    for i, row in enumerate(go):
        if row["hash"] in failed:
            continue
        if len(failed) >= QBIT_UNDO_FAILS_MAX:
            break                                   # the client is most likely down: the rest wait for the next Undo
        try:
            undo_row(row, any(x["hash"] == row["hash"] for x in go[i + 1:]))
            back.add(row["hash"])
        except (QbitError, PermissionError) as e:   # this one didn't go: the others still do
            failed[row["hash"]] = (f"{row.get('name') or row['hash'][:8]} ("
                                   + ("no clear answer, so it may be undone: " if isinstance(e, UnclearAnswer) else "")
                                   + f"{redact(str(e))[:160]})")
            back.discard(row["hash"])
    left = [r for r in rows if not r["ok"]]
    msg = f"{label}: undid {b} on {plural_n(len(back), 'torrent')}"
    if failed:
        more = len({r["hash"] for r in go}) - len(back) - len(failed)
        msg += f"; not undone: {'; '.join(failed.values())}" + (f"; {more} not sent" if more else "") + \
               ". Press Undo again for the rest"
    if left:
        msg += f"; {len(left)} left as they are: " + "; ".join(f"{r.get('name') or r['hash'][:8]}: {r['why']}"
                                                              for r in left[:3])
    return out(ok=not failed, message=msg)


QBIT_UNDO_FAILS_MAX = 3               # an Undo stops after this many torrents its client didn't take
QBIT_QUARANTINE_MAX_FILES = 2000      # files of one torrent Remove with files may move into the quarantine


def qbit_quarantine_mode(model):
    """True when Remove with files moves the files into the quarantine instead of deleting them
    (qbit_writes.remove_files_to_quarantine: unset = on whenever quarantine.enabled and it has media roots)"""
    qc = quarantine_conf(model)
    return qbit_writes_conf(model).get("remove_files_to_quarantine") is not False and qc["enabled"] and \
        bool(qc["roots"])


def qbit_own_files(cl, h, lp):
    """(the paths of a torrent's own files under its payload lp, why not): the client's list, never whatever else is in
    the folder. A torrent with no top folder has its save folder as its content path"""
    try:
        names = [(str(f.get("name") or ""), f) for f in cl.get("torrents/files", hash=h) or []]
    except (QbitError, PermissionError, AttributeError, TypeError) as e:
        return None, f"its file list could not be read ({redact(str(e))[:60]})"
    top = os.path.basename(lp)
    inside = os.path.isdir(lp) and not all(n.split("/")[0] == top for n, _ in names)
    base, out = lp if inside else os.path.dirname(lp), []
    for n, f in names:
        p = os.path.normpath(os.path.join(base, n))
        if not os.path.isdir(lp) and len(names) == 1 and os.path.basename(n) == top:
            p = lp                                          # one file in a folder: the content path is the file
        if not n or os.path.isabs(n) or not (p == lp or p.startswith(lp.rstrip("/") + "/")):
            return None, "the client's file list doesn't match its folder"
        have = [x for x in (p, p + ".!qB") if os.path.lexists(x)]      # .!qB: qBittorrent's ending while unfinished
        if have:
            out += have
        elif f.get("priority") != 0 and (f.get("progress") is None or f["progress"] >= 1):
            return None, "the client's file list doesn't match its folder"
    if not out:
        return None, "none of the files the client lists are there"
    return out, ""


def qbit_quarantine_plan(model, clients, snap, rows, day):
    """Remove with files, quarantine mode: for each row whose files may go (delete_files), the quarantine rows of every
    file of its payload, read now. A torrent whose files can't all be moved keeps them (torrent only), as
    deleteFiles' own checks do: never a delete instead. A file the client doesn't list for the torrent stays where it is
    (qbit_own_files). The torrents being removed don't count as using their own
    files; every other torrent and every arr file still does (quarantine_references, which fails closed)."""
    going = {r["hash"] for r in rows if r.get("ok") and r.get("delete_files")}
    if not going:
        return rows
    rest = {k: v for k, v in snap.items() if k != "_xseed"}
    rest["torrents"] = {h: t for h, t in (snap.get("torrents") or {}).items() if h not in going}
    refs, why = quarantine_references(model, clients, rest)
    roots, forbid = quarantine_conf(model)["roots"], usenet_client_dirs(model.c)
    local = _xseed_state(snap)["local"]
    for r in rows:
        if r["hash"] not in going:
            continue
        r["quarantine"] = []
        lp = local.get(r["hash"])
        files = _payload_files(lp, QBIT_QUARANTINE_MAX_FILES) if lp and refs is not None else None
        own, why_own = qbit_own_files(_snap_client(snap, snap["torrents"][r["hash"]]), r["hash"], lp) \
            if files else (None, "")
        if refs is None:
            bad = f"the quarantine check couldn't run: {why}"
        elif not files:
            bad = f"its files could not all be read (or more than {QBIT_QUARANTINE_MAX_FILES})"
        elif own is None:
            bad = why_own
        else:
            qrows = [dict(quarantine_row(fp, roots, refs, day, forbid), day=day) for fp in own]
            no = [q for q in qrows if not q["ok"]]
            bad = f"{os.path.basename(no[0]['src'])} can't go to the quarantine: {no[0]['why']}" if no else ""
            if not no:
                r["quarantine"] = qrows
        if bad:
            r.update(delete_files=False, why=f"torrent only, files kept: {bad}")
    return rows


def act_client_arg(model, args):
    """act --client for a torrent button: None (any server the hashes are in, as before), or one torrent server's id
    from the config (tid; a fixed shape, \\Z), and then every torrent of the press must be in that server"""
    cl = getattr(args, "client", None)
    if cl in (None, ""):
        return None
    if not (isinstance(cl, str) and CLIENT_ARG_RX.match(cl)) or cl not in torrent_ids(model):
        die(f"--client: no torrent client named {str(cl)[:40]!r} in the config: nothing was sent")
    return cl


def act_qbit(model, args, jpath, out, snap=None, clients=None):
    """one qBittorrent button (QBIT_ACTIONS). --preview reads only and lists what each torrent gets. snap, clients:
    stand-ins for the tests"""
    do = args.do
    preview = bool(getattr(args, "preview", False))
    conf = qbit_writes_conf(model)
    if not conf["any"]:
        die("torrent writes are off (qbit_writes.enabled, or transmission / deluge / rtorrent .writes in the config): "
            "nothing was sent")
    cap = conf["max_per_confirm"]
    if do == "qbit-mover-resume":
        return act_mover_resume(model, args, jpath, out)
    if do == "qbit-space-resume":
        return act_space_resume(model, args, jpath, out)
    if do in QBIT_DANGER_ACTIONS and not preview and not getattr(args, "understood", False):
        die("tick \"I understand the files are deleted for good\" first: nothing was sent")
    if do in QBIT_DANGER_ACTIONS and not preview and not getattr(args, "keep_files", None):
        die(QBIT_NO_WORD)
    raw = getattr(args, "target", None)
    hashes = None if do == "qbit-undo" else qbit_targets(raw, cap, one=do == "qbit-recheck")
    if do == "qbit-undo" and not QBIT_BATCH_RX.match(str(raw or "")):
        die("--target: the id of a tag, skip-files or share-limit change (qb…)")
    to_q = do in QBIT_DANGER_ACTIONS and qbit_quarantine_mode(model)
    said = qbit_keep_as_said(getattr(args, "keep_files", None), do, hashes, to_q)
    if clients is None:
        clients = connect(model)
    if snap is None:
        snap = qbit_snapshot(model, clients)
    on = [k for k in conf["kinds"] if k in (snap.get("clients") or {})]
    if not snap.get("ok") or not on:
        die(f"{torrent_writes_words(conf)} not readable ({redact(str(snap.get('why') or 'no client block'))[:120]}): "
            "nothing was sent")
    client = act_client_arg(model, args)
    qb = snap["clients"].get("qbit")
    batch = f"qb{now():%Y%m%d%H%M%S}{os.urandom(2).hex()}"
    if do == "qbit-undo":
        return _qbit_undo(snap, qb, jpath, str(raw), preview, out, batch, model=model, kinds=conf["kinds"])
    ctx = {"glob": None, "globs": {}, "tracked": None, "conf": conf, "qb": qb, "kinds": conf["kinds"],
           "client": client}
    if do.startswith("qbit-remove-done"):
        for k in on:
            try:
                ctx["globs"][k] = snap["clients"][k].share_limits()
            except (QbitError, PermissionError, AttributeError):
                ctx["globs"][k] = None
        ctx["glob"] = ctx["globs"].get("qbit")
        ctx["seed_fb"] = seed_fallback(clients)
    if do.startswith("qbit-remove") or do == "qbit-tag-obsolete":
        ctx["tracked"] = arr_queue_ids(clients, model, why=ctx.setdefault("tracked_why", []))
    if do.endswith("-files") or do == "qbit-tag-obsolete":
        ctx["lib"] = qbit_library_guard(model, clients, snap, full=True)
    if do.startswith("qbit-remove-unreg"):        # waited long enough, and not a tracker that is down for everyone
        scan = qbit_unreg_scan(snap, qb, seen=qbit_unreg_load(model), named=hashes)
        ctx.update(unreg_outage=qbit_unreg_outages(scan, conf.get("unregistered_outage_share", 0.3)),
                   unreg_seen=qbit_unreg_seen(model, scan, save=not preview),
                   unreg_wait_hours=conf.get("unregistered_wait_hours", 24))
    ctx["quarantine"] = to_q
    rows = qbit_plan(do, hashes, snap, ctx)
    for r in rows:
        if said and r.get("delete_files") and r["hash"].startswith(said):      # they could go now, but nobody said yes to that
            r.update(delete_files=False, why=f"torrent only, files kept: {QBIT_KEPT_AS_SAID}")
    qbatch = f"qr{now():%Y%m%d%H%M%S}{os.urandom(2).hex()}"
    if to_q:
        rows = qbit_quarantine_plan(model, clients, snap, rows, f"{now():%Y%m%d}")
    if preview:
        shown = [dict({k: v for k, v in r.items() if k != "quarantine"}, quarantine_files=len(r.get("quarantine") or []))
                 for r in rows]
        return out(ok=True, preview={"do": do, "rows": shown, "cap": cap, "quarantine": to_q})
    go = [r for r in rows if r["ok"]]
    if not go:
        die("none of them qualifies now: " + "; ".join(f"{r['name'] or r['hash'][:8]}: {r['why']}" for r in rows[:3]))
    label = " + ".join(snap_label(snap, k) for k in sorted({r.get("client") or "qbit" for r in go}, key=id_order))
    # the cap is per confirm, across every server: go is at most cap rows whichever servers they are in
    tw = TorrentWriters(snap, _ActJournal(jpath, f"{label}: {QBIT_WORDS[do]}: {plural_n(len(go), 'torrent')}"), cap,
                        conf["kinds"])
    with_files, moved, qfail = 0, 0, []
    qj = _ActJournal(jpath, f"Quarantine (Remove with files) {qbatch}") if to_q else None
    done, stopped = [], None
    for r in go:
        try:
            _act_qbit_row(model, do, r, tw, batch, qbatch, to_q, qj)
        except (QbitError, PermissionError) as e:     # a client refused at send time (its own re-check): the rows
            # before it went and the rest are not sent; this one neither, unless its answer wasn't clear
            stopped = (r, redact(str(e))[:160], isinstance(e, UnclearAnswer))
            break
        done.append(r)
        with_files += r.pop("_with_files", 0)
        moved += r.pop("_moved", 0)
        qfail += r.pop("_qfail", [])
    if stopped is not None:
        r, err, unsure = stopped
        kept = to_q and r.get("delete_files")
        msg = (f"{label}: {QBIT_WORDS[do].lower()}: stopped at {r.get('name') or r['hash'][:8]} ({err}): "
               f"{plural_n(len(done), 'torrent')} done before it" +
               (f" ({', '.join(str(x.get('name') or x['hash'][:8]) for x in done[:3])})" if done else "") +
               (f". {r.get('name') or r['hash'][:8]} may or may not have been "
                f"{'removed' if do.startswith('qbit-remove') else 'changed'}: look in "
                f"{snap_label(snap, r.get('client') or 'qbit')}"
                + (". Its files were not moved to the quarantine" if kept else
                   ". If it was removed, its files are deleted too" if do.endswith("-files") and r.get("delete_files")
                   else "") + "; " if unsure else ", ") +
               f"{plural_n(len(go) - len(done) - unsure, 'torrent')} not sent")
        if to_q and done:
            msg += f". Quarantine Undo id (moves the files back): {qbatch}"
            if qfail:
                msg += f"; not moved, left where they were: {'; '.join(qfail[:3])}"
        if do in QBIT_UNDOABLE:                          # what landed is journaled (a partial write too)
            msg += f". Undo id: {batch}"
        return out(ok=False, message=msg, batch=batch)
    go = done
    msg = f"{label}: {QBIT_WORDS[do].lower()}: {plural_n(len(go), 'torrent')}"
    if to_q:
        msg += (f" ({with_files} with their files moved to the quarantine ({plural_n(moved, 'file')}), "
                f"{len(go) - with_files} torrent only: files shared, hardlinked or not movable). Undo id (moves the "
                f"files back; a removed torrent can't come back): {qbatch}")
        if qfail:
            msg += f"; not moved, left where they were: {'; '.join(qfail[:3])}"
    elif do.endswith("-files"):
        msg += f" ({with_files} with their files, {len(go) - with_files} torrent only: files shared, hardlinked or " \
               "not readable here)"
    as_said = sum(1 for r in go if str(r.get("why") or "").endswith(QBIT_KEPT_AS_SAID))
    if as_said:
        msg += f"; {as_said} kept {'its' if as_said == 1 else 'their'} files because {QBIT_KEPT_AS_SAID}"
    if len(rows) > len(go):
        msg += f"; {len(rows) - len(go)} left alone (they no longer qualify)"
    if do in QBIT_UNDOABLE:
        msg += f". Undo id: {batch}"
    return out(ok=True, message=msg, batch=batch)


def _act_qbit_row(model, do, r, tw, batch, qbatch, to_q, qj):
    """one torrent of act_qbit's press: its writes, in its own client (raises when the client refuses). Counts go back
    on the row: _with_files, _moved, _qfail"""
    with_files, moved, qfail = 0, 0, []
    summ = dict(qbit_summary(r), do=do, batch=batch)
    w = tw.get(r.get("client"))
    if do.startswith("qbit-remove") and to_q and r.get("delete_files"):
        # the torrent only (deleteFiles=false: the same gate), then its files into the quarantine, each one
        # checked again right before its move; a file that can't go stays where it was
        w.write("torrents/delete", {"hashes": r["hash"], "deleteFiles": "false"},
                dict(summ, deleteFiles=False, quarantine=qbatch))
        with_files += 1
        roots, forbid = quarantine_conf(model)["roots"], usenet_client_dirs(model.c)
        for q in r.get("quarantine") or []:
            again = quarantine_row(q["src"], roots, frozenset(), q["day"], forbid)
            res = quarantine_move(again, qj, qbatch) if again["ok"] and again["dst"] == q["dst"] else \
                (again["why"] or "its place in the quarantine changed")
            if res is True:
                moved += 1
            else:
                qfail.append(f"{os.path.basename(q['src'])}: {res}")
    elif do.startswith("qbit-remove"):
        df = bool(r.get("delete_files")) and do.endswith("-files")
        with_files += df
        w.write("torrents/delete", {"hashes": r["hash"], "deleteFiles": "true" if df else "false"},
                dict(summ, deleteFiles=df, kept=r.get("why") or ""))
    elif do == "qbit-skip-files":
        for i in range(0, len(r["files"]), QB_FILE_IDS_MAX):    # one write takes up to 1000 file indexes; each
            part = r["files"][i:i + QB_FILE_IDS_MAX]            # journals its own files, so undo puts back each
            w.write("torrents/filePrio", {"hash": r["hash"], "id": "|".join(str(x) for x, _, _ in part),
                                          "priority": "0"}, dict(summ, files=[list(x) for x in part]))
    elif do in ("qbit-tag-tracker", "qbit-tag-obsolete"):
        w.write("torrents/addTags", {"hashes": r["hash"], "tags": r["tags"]}, dict(summ, tags=r["tags"]))
    elif do == "qbit-recheck":
        w.write("torrents/recheck", {"hashes": r["hash"]}, summ)
    elif do == "qbit-unlimit-seed":
        w.write("torrents/setShareLimits", r["params"], dict(summ, before=r["before"], limits=r["params"]))
    r.update(_with_files=with_files, _moved=moved, _qfail=qfail)


# ================================================================= qbit-tag (the scheduled Tag by tracker)
# The one scheduled addTags (docs/write-gates.md): it adds each torrent's missing tracker tag
# (qbit_writes.tracker_tag_prefix + the tracker's host, never a URL or passkey), the same check and the same journal
# rows as the page's Tag by tracker, so the To fix page offers Undo for each run. Without --apply it only reports. The
# service adds --apply only when service.jobs.qbit-tag.apply and qbit_writes.enabled are both true and the config
# reads; it never removes a tag (Tag obsolete and every removal stay page buttons).
def cmd_qbit_tag(model, args):
    with _run_lock(state_path(model, "qbit-tag.lock"), wait=30) as mine:
        if not mine:
            die("qbit-tag is running now (another run holds its lock)")
        return qbit_tag_run(model, bool(args.apply))


def torrent_snap_check(snap, conf, apply):
    """the clients a scheduled torrent job reads (every configured one; with apply, those whose writes are on);
    dies when the snapshot failed or none is left: nothing is sent"""
    have = (snap.get("clients") or {}) if isinstance(snap, dict) else {}
    on = [k for k in sorted(have, key=lambda x: id_order(x, (snap or {}).get("ids") or ()))
          if not apply or k in conf["kinds"]]
    if not snap.get("ok") or not on:
        die(f"{torrent_writes_words(conf) if apply else 'the torrent clients'} not readable "
            f"({redact(str(snap.get('why') or 'no client block'))[:120]}): nothing was sent")
    return on


def qbit_tag_run(model, apply, snap=None, clients=None):
    """tag each torrent missing its tracker tag, at most qbit_writes.max_per_confirm a run (newest first). snap,
    clients: stand-ins for the tests. -> 0"""
    conf = qbit_writes_conf(model)
    if apply and not conf["any"]:
        die("torrent writes are off (qbit_writes.enabled, or a client's writes): nothing was sent")
    if snap is None:
        if clients is None:
            clients = connect(model)
        snap = qbit_snapshot(model, clients)
    on = torrent_snap_check(snap, conf, apply)
    qb = snap["clients"].get("qbit")
    ctx = {"conf": conf, "qb": qb, "kinds": tuple(on)}
    ts = sorted((t for t in (snap.get("torrents") or {}).values()), key=lambda t: -(_qb_float(t.get("added_on")) or 0))
    want = []
    for t in ts:
        ok, _, extra = qbit_check("qbit-tag-tracker", t, snap, ctx)
        if ok:
            want.append((t, extra["tags"]))
    cap = conf["max_per_confirm"]
    go = want[:cap]
    more = f" ({len(want) - cap} more next run: qbit_writes.max_per_confirm {cap})" if len(want) > cap else ""
    if not go:
        print("qbit-tag: every torrent has its tracker tag")
        return 0
    if not apply:
        print(f"qbit-tag: would tag {plural_n(len(go), 'torrent')} with its tracker{more} (report only)")
        for t, tag in go:
            print(f"  {redact(str(t.get('name') or t.get('hash')))[:120]} -> {tag}")
        return 0
    batch = f"qb{now():%Y%m%d%H%M%S}{os.urandom(2).hex()}"
    jpath = state_path(model, "journals", f"actions-{now():%Y%m%d}.jsonl")
    tw = TorrentWriters(snap, _ActJournal(jpath, f"{torrent_writes_words(conf)}: Tag by tracker (scheduled): "
                                                 f"{plural_n(len(go), 'torrent')}"), cap, on)
    n, failed = 0, []
    for t, tag in go:
        summ = dict(qbit_summary(t), do="qbit-tag-tracker", batch=batch, tags=tag, scheduled=True)
        try:
            tw.write(tid(t), "torrents/addTags", {"hashes": summ["hash"], "tags": tag}, summ)
            n += 1
        except QbitError as e:
            failed.append(f"{summ['name'] or summ['hash'][:8]}: {redact(str(e))[:80]}")
    print(f"qbit-tag: tagged {plural_n(n, 'torrent')} with its tracker{more}. Undo id: {batch}" +
          (f"; {len(failed)} failed: {'; '.join(failed[:3])}" if failed else ""))
    return 0


# ================================================================= mover-pause (qbit_writes.mover_pause)
# Unraid's mover can't move a file a seeding torrent holds open, so a seeding torrent's files stay on the cache. This
# job stops the seeding torrents whose files are on the cache pool shortly before the mover's scheduled start, and
# starts exactly those again once the mover is done. The one scheduled qBittorrent write (docs/write-gates.md):
# - off until qbit_writes.enabled and qbit_writes.mover_pause.enabled (and the service job) are on;
# - stops only torrents seeding now (uploading, stalledUP) whose files are on the cache (cache_map), at most
#   max_per_run a run, never a forced or downloading one; nothing when the schedule or the mover can't be read;
# - every hash it stops is journaled before the send and kept in state/mover-pause.json; it starts only those, and
#   only while qBittorrent says they are still stopped (one someone started by hand is dropped from the list);
# - every run tries again to start any it still holds, after the mover, or after max_pause_hours whatever the mover
#   says; a start that fails is a high alert. The To fix page's Start the torrents paused for the mover… (qbit-mover-resume) starts them by hand.
MOVER_PAUSE_STATE = "mover-pause.json"
MOVER_PAUSE_GRACE_MIN = 5            # minutes after the scheduled start before an idle mover counts as done
MOVER_PAUSE_SEEDING = ("uploading", "stalledUP")
MOVER_PAUSE_STOPPED = ("pausedUP", "stoppedUP")
MOVER_PAUSE_INCOMPLETE = ("pausedDL", "stoppedDL")       # a recheck found pieces missing: not this job's to start again
SEED_LIMIT_KEYS = ("max_ratio_enabled", "max_ratio", "max_seeding_time_enabled", "max_seeding_time",
                   "max_inactive_seeding_time_enabled", "max_inactive_seeding_time")     # what qb_seed_limit_reached reads
MOVER_PAUSE_RUN_MIN = 15             # the job's own schedule: how long a stopped torrent waits for the next look
# states that show a held torrent runs again (someone started it). Anything else (checking, missing files, an error,
# moving) says nothing about that: it stays held
HELD_RUNNING = ("uploading", "stalledUP", "forcedUP", "downloading", "stalledDL", "forcedDL", "metaDL", "forcedMetaDL",
                "queuedDL")
HELD_SETTLE_H = 5 / 60                # hours after a stop in which a torrent that still runs isn't "started by hand"
MOVER_PAUSE_CHUNK = 50               # hashes in one stop or start request
MOVER_SCHEDULE_RX = re.compile(r'^shareMoverSchedule="([^"\n]{1,100})"[ \t]*$', re.M)


def mover_pause_conf(model_or_c):
    c = model_or_c.c if hasattr(model_or_c, "c") else (model_or_c or {})
    q = c.get("qbit_writes") if isinstance(c.get("qbit_writes"), dict) else {}
    mp = q.get("mover_pause") if isinstance(q.get("mover_pause"), dict) else {}
    out = dict(MOVER_PAUSE_DEFAULTS, **{k: v for k, v in mp.items() if not k.startswith("_")})
    for k, (lo, hi) in MOVER_PAUSE_LIMITS.items():
        out[k] = out[k] if _plain_int(out[k]) and lo <= out[k] <= hi else MOVER_PAUSE_DEFAULTS[k]
    out["cache_map"] = {k: v for k, v in (out.get("cache_map") or {}).items()
                        if isinstance(k, str) and isinstance(v, str) and not k.startswith("_")}
    out["enabled"] = out.get("enabled") is True and qbit_writes_conf(c)["any"]
    return out


def mover_schedule(model, conf):
    """(cron fields, the schedule's text, "") or (None, None, why): qbit_writes.mover_pause.schedule, else Unraid's
    own (share.cfg: over SSH, or the read-only file connection.share_cfg names)"""
    if conf.get("schedule"):
        f = cron_fields(conf["schedule"])
        return (f, conf["schedule"], "") if f else (None, None, "qbit_writes.mover_pause.schedule isn't a cron schedule")
    con = model.c.get("connection") or {}
    method = con.get("method")
    if method == "ssh-discovery":
        text = ssh_run(model, "grep -E '^shareMoverSchedule=' /boot/config/share.cfg; echo SCHED-END")
        if text is None or "SCHED-END" not in text:
            return None, None, "cannot reach the server over SSH to read the mover's schedule"
    elif method == "local":
        path = con.get("share_cfg")
        if not path:
            return None, None, ("the mover's schedule can't be read: set connection.share_cfg (Unraid's "
                                "/boot/config/share.cfg mounted read-only) or qbit_writes.mover_pause.schedule")
        try:
            with open(path, errors="replace") as fh:
                text = fh.read(65536)
        except OSError as e:
            return None, None, f"cannot read the mover's schedule from {path}: {e.strerror or e}"
    else:
        return None, None, ("the mover's schedule is read from Unraid (connection method local or ssh-discovery); "
                            "or set qbit_writes.mover_pause.schedule")
    m = MOVER_SCHEDULE_RX.search(text or "")
    if not m:
        return None, None, "no mover schedule in Unraid's share.cfg (is the mover set to run by hand only?)"
    f = cron_fields(m.group(1))
    if not f:
        return None, None, f"the mover's schedule {m.group(1)!r} is not one this tool reads"
    return f, m.group(1), ""


def mover_state(model):
    """("running" | "idle" | "unknown", why): the sweep's mover guard, whatever sweep.skip_guards says"""
    con = model.c.get("connection") or {}
    method = con.get("method")
    if method == "local":
        gs = local_guards(con, {})
    elif method == "ssh-discovery":
        gs = ssh_guards(model, {})
    else:
        return "unknown", "a static connection can't see the mover"
    g = next((x for x in gs if x.get("guard") == "mover"), {})
    if g.get("state") == "ok":
        return "idle", ""
    if g.get("detail") == "mover is running":
        return "running", ""
    return "unknown", str(g.get("detail") or "the mover can't be checked")


def mover_cache_path(cp, cmap):
    """a payload's path as qBittorrent gives it -> the same path on the cache pool (cache_map, the longest match),
    or None when no entry covers it"""
    cp = str(cp or "").rstrip("/")
    best = None
    for k, v in cmap.items():
        k2 = k.rstrip("/")
        if k2 and (cp == k2 or cp.startswith(k2 + "/")) and (best is None or len(k2) > len(best[0])):
            best = (k2, v.rstrip("/") or "/")
    if not best or not cp:
        return None
    rest = cp[len(best[0]):].lstrip("/")
    return os.path.join(best[1], rest) if rest else best[1]


def mover_on_cache(model, paths):
    """the cache paths (mover_cache_path) that exist on the cache pool now: a set, or None when it can't be told"""
    paths = sorted({p for p in paths if p})
    if not paths:
        return set()
    con = model.c.get("connection") or {}
    if con.get("method") == "ssh-discovery":
        script = "for p in " + " ".join(shlex.quote(p) for p in paths) + \
                 "; do [ -e \"$p\" ] && printf 'ON %s\\n' \"$p\"; done; echo CACHE-END"
        out = ssh_run(model, script)
        if out is None or "CACHE-END" not in out:
            return None
        return {ln[3:] for ln in out.splitlines() if ln.startswith("ON ")} & set(paths)
    return {p for p in paths if os.path.lexists(p)}


def mover_pause_load(model):
    """the state file: {"paused": {hash: {"at", "name", "window"}}, "window", "last"}; Abort when it can't be read
    (then nothing is stopped: a torrent this job can't record, it couldn't start again)"""
    p = state_path(model, MOVER_PAUSE_STATE)
    try:
        with open(p, encoding="utf-8") as fh:
            st = json.load(fh)
    except FileNotFoundError:
        return {"paused": {}}
    except (OSError, ValueError) as e:
        die(f"{p} can't be read ({e}): nothing is stopped or started until it can (Start the torrents paused for the mover… on To fix "
            "lists the torrents qBittorrent shows as stopped)")
    if not isinstance(st, dict) or not isinstance(st.get("paused", {}), dict):
        die(f"{p} is not what mover-pause writes: nothing is stopped or started")
    st["paused"] = {h: v for h, v in (st.get("paused") or {}).items() if _QB_HASH.match(str(h)) and isinstance(v, dict)}
    return st


def mover_pause_save(model, st):
    write_json_atomic(state_path(model, MOVER_PAUSE_STATE), st, indent=1)


def qb_pause_paths(webapi):
    """(stop, start) for a qBittorrent WebAPI version: stop/start from 2.11 (qB 5), pause/resume before; None when
    the version can't be read"""
    m = re.fullmatch(r"v?(\d+)\.(\d+)(?:\.\d+)?", str(webapi or "").strip())
    if not m:
        return None
    return ("torrents/stop", "torrents/start") if (int(m.group(1)), int(m.group(2))) >= (2, 11) else \
        ("torrents/pause", "torrents/resume")


def mover_pause_qbit(model, qb=None, kinds=(), readers=None):
    """({id: client}, torrents {hash: row}, {id: (stop, start) paths}, unread {id: why}) read now, each client on its
    own: one that can't be read goes in unread (its held torrents stay held, and nothing is stopped while any client
    is unread), and the rest still answer. Abort only when no client can be read. Every qBittorrent of the qbit block
    is read whenever the config has one (or qb, a stand-in for the first, is given), as before; the other torrent
    clients in kinds (client ids: theirs are rows with client_kind, an extra qBittorrent's with client_id). A torrent
    in two clients is never stopped (also_in). readers: {id: client} stand-ins for the tests."""
    cls, rows, paths, unread = {}, {}, {}, {}
    qconfs = block_confs(model, "qbit")
    many = len(qconfs) > 1
    qids = [x["name"] for x in qconfs] or (["qbit"] if qb is not None or "qbit" in kinds else [])
    for n, cid in enumerate(qids):
        label = client_label(cid, many)
        cl = qb if n == 0 and qb is not None else (readers or {}).get(cid)
        if cl is None and qconfs:
            qc = qconfs[n]
            try:
                dcs = {} if qc.get("url") else arr_qb_clients(connect(model))
                cl, why = qbit_client(model, dcs, cid)
            except Abort as e:
                cl, why = None, str(e)
            if cl is None:
                unread[cid] = f"{label}: {why}"
                continue
        elif cl is None:
            unread[cid] = "qBittorrent: no qbit block in the config"      # it holds torrents, and can't be reached
            continue
        try:
            pp = qb_pause_paths(cl.get("app/webapiVersion"))
            ts = qb_shape(cl.get("torrents/info"), list, "torrents/info")
            if pp is None:
                unread[cid] = (f"{label}'s WebAPI version can't be read, so the stop and start calls can't be "
                               "chosen")
        except (QbitError, PermissionError) as e:
            unread[cid] = f"{label} not readable ({redact(str(e))[:160]})"
        if cid in unread:
            continue
        cls[cid], paths[cid] = cl, pp
        for t in ts:
            h = str((t or {}).get("hash") or "").lower() if isinstance(t, dict) else ""
            if not _QB_HASH.match(h):
                continue
            if h in rows:                           # the same torrent in two qBittorrents: never stopped
                rows[h]["also_in"] = rows[h].get("also_in", []) + [cid]
                continue
            rows[h] = t if cid == "qbit" else dict(t, client_id=cid)
    for cid in kinds:
        if id_kind(cid) == "qbit" and cid not in qids:
            # a qBittorrent a held torrent is in, gone from the config: its torrents stay held, never "gone"
            unread[cid] = f"{client_label(cid)}: no longer in the config"
    for kind in [k for k in TORRENT_WRITE_KINDS if k in kinds]:
        cl = (readers or {}).get(kind)
        if cl is None:
            cl, why = dl_client(model, kind)
            if cl is None:
                unread[kind] = f"{DL_CLIENT_LABELS[kind]}: {why}"
                continue
        try:
            ts = qb_shape(cl.get("torrents/info"), list, "torrents/info")
        except (QbitError, PermissionError) as e:
            unread[kind] = f"{DL_CLIENT_LABELS[kind]} not readable ({redact(str(e))[:160]})"
            continue
        cls[kind], paths[kind] = cl, ("torrents/stop", "torrents/start")
        for t in ts:
            h = str((t or {}).get("hash") or "").lower() if isinstance(t, dict) else ""
            if not _QB_HASH.match(h):
                continue
            if h in rows:
                rows[h]["also_in"] = rows[h].get("also_in", []) + [kind]
                continue
            rows[h] = dict(t, client_kind=kind)
    if not cls:
        die("; ".join(unread.values()) if unread else
            "no torrent client to read (a qbit block, or transmission / deluge / rtorrent with writes on)")
    return cls, rows, paths, unread


def pause_kinds(model, held=None):
    """the torrent clients mover-pause and space-pause read: those whose writes are on, and any a torrent they hold
    is in (qBittorrent's block is read whenever it is there)"""
    on = qbit_writes_conf(model)["kinds"]
    held_k = {str(v.get("client") or "qbit") for v in (held or {}).values() if isinstance(v, dict)}
    ids = torrent_ids(model)
    return tuple(sorted({k for k in set(on) | held_k if id_kind(k) in TORRENT_CLIENT_KINDS},
                        key=lambda k: id_order(k, ids)))


def _row_or_held_id(rows, held, h):
    """the client id a torrent is in now (its row), else the one it was held in ("qbit" when the state names none:
    a state file from before several qBittorrents)"""
    t = rows.get(h)
    return tid(t) if t is not None else str(((held or {}).get(h) or {}).get("client") or "qbit")


def pause_clients_words(hashes, rows, held=None):
    """the clients these torrents are in, by name ("qBittorrent", "qBittorrent + Deluge", "qBittorrent (qbit2)")"""
    ks = {_row_or_held_id(rows, held, h) for h in hashes}
    return " + ".join(client_label(k) for k in sorted(ks, key=id_order)) or "qBittorrent"


def held_unread(held, unread):
    """the held torrents whose client couldn't be read now: they stay held (never dropped as "gone")"""
    return {h for h, v in held_ours(held).items()
            if str((v if isinstance(v, dict) else {}).get("client") or "qbit") in (unread or {})}


def held_ours(held):
    """the torrents a pause job still holds. One marked by_hand (held_mark_hand) stays in the state file until space is
    back or the mover is done, so the job neither stops nor starts it, and it is no longer counted or named"""
    return {h: v for h, v in (held or {}).items() if not (isinstance(v, dict) and v.get("by_hand"))}


def held_mark_hand(held, rows, when):
    """1.2.10 (H2-1): a held torrent whose stop went through and that runs now was started by someone else: marked, for
    whoever started it may stop it again, and then it isn't this job's to start. Not in the first HELD_SETTLE_H, for a
    client may need a moment to stop it"""
    for h, v in held.items():
        if v.get("sent") is True and str((_held_row(rows, held, h) or {}).get("state")) in HELD_RUNNING and \
                held_overdue({h: v}, when, HELD_SETTLE_H):
            v["by_hand"] = True


def client_mark(cl):
    """a short fingerprint of a torrent client's address (its login left out), for the state files: never the address"""
    at = re.sub(r"//[^/@]*@", "//", str(getattr(cl, "base", None) or getattr(cl, "url", None) or ""))
    return hashlib.sha256(at.encode()).hexdigest()[:12] if at else ""


def held_moved(held, rows, cls):
    """1.2.10 (W5-1): the held torrents their client doesn't have, and whose client has another address than when they
    were stopped: they are most likely still stopped in the server at the old one, so they stay held"""
    out = set()
    for h, v in held_ours(held).items():
        cl = cls.get(str(v.get("client") or "qbit"))
        if v.get("server") and cl is not None and _held_row(rows, held, h) is None and client_mark(cl) not in ("", v["server"]):
            out.add(h)
    return out


def moved_words(moved, held, job, button):
    """the RESUME HELD line for held_moved"""
    who = pause_clients_words(moved, {}, held)
    return (f"{job} RESUME HELD: {plural_n(len(moved), 'torrent')} this job stopped can't be found: the address of {who} "
            f"changed since. If the old server still runs, start them there. {button} on To fix takes them off the list")


def _held_new(t, cl, stamp):
    """a held torrent's entry, before its stop is sent"""
    v = {"at": stamp, "name": str(t.get("name") or "")[:120], "sent": False, "server": client_mark(cl)}
    if tid(t) != "qbit":                              # the server it is in: started there again, nowhere else
        v["client"] = tid(t)
    return v


def unread_words(n, unread, job):
    """the RESUME HELD line for torrents whose client can't be read"""
    return (f"{job} RESUME HELD: {plural_n(n, 'torrent')} this job stopped stay stopped: "
            + "; ".join(sorted(unread.values()))[:300] + ". They are started once their client answers (or start "
            "them there)")


def held_split(held, rows, stuck, stopped, finished=()):
    """the held torrents, by what their client says now -> (go, dropped, waiting): go are stopped and can be started;
    dropped are gone, run again (HELD_RUNNING) or finished (a state in finished); waiting are being checked, moved or in
    error: they stay held and are started once they show as stopped. stuck: their client can't be read, or has another
    address (in none). One started by hand since (by_hand) is dropped, also when it is stopped again"""
    go, dropped, waiting = [], [], []
    for h in sorted(set(held) - set(stuck)):
        t = _held_row(rows, held, h)
        s = str((t or {}).get("state"))
        (dropped if t is None or held[h].get("by_hand") or s in HELD_RUNNING + tuple(finished) else go if s in stopped else waiting).append(h)
    return go, dropped, waiting


def held_overdue(held, when, hours):
    """the oldest of these was stopped at least `hours` ago (an unreadable time counts as overdue)"""
    oldest = min((str(v.get("at") or "") for v in held.values()), default="")
    try:
        return bool(oldest) and (when - datetime.datetime.fromisoformat(oldest)).total_seconds() >= hours * 3600
    except ValueError:
        return True


def waiting_words(waiting, rows, held, when, hours, job):
    """(line, alert) for held torrents that can't be started now: a high alert once held for `hours`. One queued to
    seed isn't stopped: nothing to do for it"""
    states = sorted({str((rows.get(h) or {}).get("state")) for h in waiting} - {"queuedUP"})
    if not states:
        return "", False
    ws = [h for h in waiting if str((rows.get(h) or {}).get("state")) != "queuedUP"]
    what = f"{plural_n(len(ws), 'torrent')} this job stopped can't be started yet ({', '.join(states)[:120]})"
    if held_overdue({h: held[h] for h in ws}, when, hours):
        return (f"{job} RESUME HELD: {what}: look in {pause_clients_words(ws, rows, held)}. Once it shows as stopped, "
                "the next run starts it"), True
    return f"  {what}; the next run looks again", False


def _pause_send(cls, paths, kinds_on, journal, role, which, hashes, label, rows, batch, held=None, unsure=None):
    """stop (which 0) or start (1) hashes, each in its own client -> (sent, failed, off): off are those whose client's
    writes are off (nothing sent for them). unsure: a list that gets the ones no answer came for (else in sent)"""
    by = collections.defaultdict(list)
    for h in hashes:
        by[_row_or_held_id(rows, held, h)].append(h)
    sent, failed, off = [], [], []
    for kind in sorted(by, key=id_order):          # a client id: each qBittorrent server on its own writer
        hs = by[kind]
        if kind not in kinds_on or kind not in cls:
            off += hs
            continue
        w = torrent_writer(kind, cls[kind], journal, QBIT_WRITES_HARD_MAX, pause_ok=role)
        s_, f_ = _mover_send(w, paths[kind][which], hs, label, rows, batch, client=kind, unsure=unsure)
        sent += s_
        failed += f_
    return sent, failed, off


def _qb_float(v):
    try:
        return None if v is None or isinstance(v, bool) else float(v)
    except (TypeError, ValueError):
        return None


def hours_since_finished(t, now_ts):
    """how many hours ago a torrent finished, or None when its client doesn't say (0, -1, or a day or more ahead:
    qBittorrent wrote "never" as 4294967295). When it was added says nothing about when it finished"""
    at = _qb_float((t or {}).get("completion_on"))
    return (now_ts - at) / 3600 if at and 0 < at < now_ts + 86400 else None


def qb_seed_limit_reached(t, prefs, now_ts):
    """True when Radarr/Sonarr/Lidarr would count this torrent's seed goal as met (QBittorrent.cs
    HasReachedSeedLimit, the same in all three: the ratio limit, -2 = qBittorrent's global max_ratio when enabled;
    the seeding time limit in minutes, -2 = the global one; the inactive seeding time limit, the same), False when
    it is not, None when it can't be told (a field or the preferences can't be read). A missing limit is -2, as the
    arr reads it. prefs: qBittorrent's app/preferences, or None when they could not be read."""
    unknown = False

    def limit(own, on_key, val_key, scale):
        nonlocal unknown
        v = _qb_float(t.get(own, -2))
        if v is None:
            unknown = True
            return None
        if v >= 0:
            return v * scale
        if v != -2:
            return None                                # -1: no limit
        if prefs is None:
            unknown = True
            return None
        if not prefs.get(on_key):
            return None
        g = _qb_float(prefs.get(val_key))
        if g is None:
            unknown = True
        return None if g is None else g * scale

    ratio = _qb_float(t.get("ratio"))
    rl = limit("ratio_limit", "max_ratio_enabled", "max_ratio", 1)
    if rl is not None:
        if ratio is None:
            unknown = True
        elif rl - ratio <= 0.001:
            return True
    sl = limit("seeding_time_limit", "max_seeding_time_enabled", "max_seeding_time", 60)
    if sl is not None:
        st = _qb_float(t.get("seeding_time"))
        if st is None:
            unknown = True
        elif st >= sl:
            return True
    il = limit("inactive_seeding_time_limit", "max_inactive_seeding_time_enabled", "max_inactive_seeding_time", 60)
    if il is not None:
        la = _qb_float(t.get("last_activity"))
        if la is None:
            unknown = True
        elif now_ts - la > il:
            return True
    return None if unknown else False


def _tr_seed_limit_reached(t, prefs):
    """Radarr's (and Sonarr's) TransmissionBase.cs HasReachedSeedLimit, for the torrent once it is stopped (the
    callers ask "would the arr remove it if it stopped": mover-pause stops it, and Transmission stops it itself at
    its limit):
      seedRatioMode 1: ratio >= seedRatioLimit; mode 0: the session's seedRatioLimited and ratio >= seedRatioLimit
      seedIdleMode 1: secondsSeeding > seedIdleLimit * 60 (total seeding time, not idle time: the arrs "use/abuse
        the seed idle limit" as a seeding-time limit); mode 0: the session's idle-seeding-limit-enabled alone
        ("if it's configured then 'Stopped' is enough"), whatever the time
      mode 2 (unlimited): never.
    The row carries the modes in qBittorrent's words (TransmissionClient._limit: -2 mode 0, -1 mode 2, the limit for
    mode 1). The arr's ratio is uploadedEver / downloadedEver; Transmission's uploadRatio divides by what it has when
    nothing was downloaded, so it is never below the arr's: reading it errs toward "at its goal". True, False, or
    None when it can't be told (a field or the session can't be read)."""
    unknown = False
    ratio, rl = _qb_float(t.get("ratio")), _qb_float(t.get("ratio_limit"))
    if rl is not None and rl == -2:
        if prefs is None or not isinstance(prefs.get("max_ratio_enabled"), bool):
            unknown = True
            rl = None
        elif prefs["max_ratio_enabled"]:
            rl = _qb_float(prefs.get("max_ratio"))
            unknown = unknown or rl is None
        else:
            rl = -1
    elif rl is None:
        unknown = True
    if rl is not None and rl >= 0:
        if ratio is None:
            unknown = True
        elif ratio >= rl - 0.001:
            return True
    il = _qb_float(t.get("inactive_seeding_time_limit"))
    if il is None:
        unknown = True
    elif il == -2:
        on = (prefs or {}).get("max_inactive_seeding_time_enabled")
        if prefs is None or not isinstance(on, bool):
            unknown = True
        elif on:
            return True                     # the session's idle limit is on: stopped is enough
    elif il >= 0:
        st = _qb_float(t.get("seeding_time"))
        if st is None:
            unknown = True
        elif st > il * 60:
            return True
    return None if unknown else False


def _de_seed_limit_reached(t):
    """Radarr's (and Sonarr's) Deluge.cs CanBeRemoved: IsAutoManaged and StopAtRatio and Ratio >= StopRatio and
    Paused. For the torrent once it is stopped, and with is_auto_managed taken as on (not read here: erring toward
    "at its goal"). The row's ratio_limit is its stop_ratio while stop_at_ratio is on, -1 while it is off
    (DelugeClient._row). True, False, or None when it can't be told."""
    rl, ratio = _qb_float(t.get("ratio_limit")), _qb_float(t.get("ratio"))
    if rl is None or (rl >= 0 and ratio is None):
        return None
    return rl >= 0 and ratio >= rl - 0.001


def arr_seed_limit_reached(t, prefs, now_ts):
    """True when Radarr / Sonarr would count this torrent at its seed goal (so remove it, files and all, with Remove
    Completed on) once it is stopped, by the rule they use for its own client; False when not; None when it can't be
    told (every caller then fails closed). prefs: that client's seed_prefs() (None: not read).
      qBittorrent: QBittorrent.cs HasReachedSeedLimit (qb_seed_limit_reached)
      Transmission: TransmissionBase.cs HasReachedSeedLimit (_tr_seed_limit_reached)
      Deluge: Deluge.cs CanBeRemoved (_de_seed_limit_reached)
      rTorrent: RTorrent.cs: a finished torrent once the ratio or seeding time of the indexer's seed settings the arr
        cached at grab time is met, whatever its state. That cache is the arr's own and can't be read here, so a
        finished torrent is always "can't be told"; an unfinished one never counts.
      any other client: can't be told."""
    kind = t.get("client_kind") or "qbit"
    if kind == "qbit":
        return qb_seed_limit_reached(t, prefs, now_ts)
    if kind == "transmission":
        return _tr_seed_limit_reached(t, prefs)
    if kind == "deluge":
        return _de_seed_limit_reached(t)
    if kind == "rtorrent":
        p = _qb_float(t.get("progress"))
        return False if p is not None and p < 1 else None
    return None


def arrs_remove_completed(model, kinds=("qbit",)):
    """False when every Radarr, Sonarr, Readarr and Lidarr this tool can find is known to have Remove Completed off on each
    of its enabled download clients of these kinds (qBittorrent's by default; TORRENT_CLIENT_KINDS); True when one has it on; None when that can't be told (a library
    can't be reached, or its answer lacks the field). Reads only. An arr removes a completed torrent qBittorrent
    shows as stopped once its seed goal is met (QBittorrent.cs: RemoveCompletedDownloads, pausedUP/stoppedUP,
    HasReachedSeedLimit), so a torrent mover-pause stops could lose its files."""
    allc = every_arr_client(model, {})
    if allc is None:
        return None
    unknown = False
    for _n, (cli, _app, _ver) in sorted(allc.items()):
        try:
            dcs = cli.get("/downloadclient")
        except Exception:                       # noqa: BLE001  unreadable: unknown
            return None
        if not isinstance(dcs, list):
            return None
        for dc in dcs:
            if not isinstance(dc, dict) or dc.get("implementation") not in {ARR_DL_IMPL.get(k) for k in kinds} or \
                    dc.get("enable") is False:
                continue
            v = dc.get("removeCompletedDownloads")
            if v is True:
                return True
            if v is not False:
                unknown = True
    return None if unknown else False


def _mover_send(w, path, hashes, label, rows, batch, client=None, unsure=None):
    """stop or start `hashes` in chunks -> (sent, failed): sent counts a send whose answer was lost (it may have
    happened; into unsure instead when that list is given), failed one qBittorrent refused. client: the id they are in
    (journaled unless "qbit")"""
    sent, failed = [], []
    for i in range(0, len(hashes), MOVER_PAUSE_CHUNK):
        part = hashes[i:i + MOVER_PAUSE_CHUNK]
        summ = {"do": label, "batch": batch, "name": plural_n(len(part), "torrent"), "hashes": part,
                "names": [str((rows.get(h) or {}).get("name") or "")[:120] for h in part]}
        if client and client != "qbit":
            summ["client"] = client
        try:
            w.write(path, {"hashes": "|".join(part)}, summ)
            sent += part
        except TorrentPartialError as e:         # some of the chunk changed (rTorrent sends a call a torrent)
            sent += [h for h in part if h.lower() in e.hashes - e.unsure]
            (sent if unsure is None else unsure).extend(h for h in part if h.lower() in e.unsure)
            failed += [h for h in part if h.lower() not in e.hashes]
        except QbitError as e:
            if write_outcome(e) == "unknown":
                (sent if unsure is None else unsure).extend(part)       # it may have gone through: kept, looked at again
            else:
                failed += part
    return sent, failed


def _held_row(rows, held, h):
    """the row of a held torrent in the client that holds it (None: gone, or in another client now)"""
    t = rows.get(h)
    if t is None or tid(t) != str((held.get(h) or {}).get("client") or "qbit"):
        return None
    return t


def mover_pause_resume(model, st, rows, cls, paths, jpath, batch, why, unread=None, only=None, unsure=None):
    """start the held torrents (only: just these) their client still shows as stopped -> (started, failed, dropped,
    off). A held torrent that is gone, or that runs again (someone started it), is dropped from the list; one in
    another state stays (held_split), but one left incomplete (MOVER_PAUSE_INCOMPLETE) is dropped too; one whose
    client's writes are off (off) stays held, and so does one whose client can't be read now (unread: neither started
    nor dropped) or that gave no answer (unsure, a list to fill)."""
    held = st.get("paused") or {}
    go, dropped, _waiting = held_split(held, rows, held_unread(held, unread) | held_moved(held, rows, cls),
                                       MOVER_PAUSE_STOPPED, MOVER_PAUSE_INCOMPLETE)
    if only is not None:
        go, dropped = [h for h in go if h in only], [h for h in dropped if h in only]
    if not go:
        for h in dropped:
            held.pop(h, None)
        return [], [], dropped, []
    sent, failed, off = _pause_send(cls, paths, qbit_writes_conf(model)["kinds"],
                                    _ActJournal(jpath, f"Mover pause: start {plural_n(len(go), 'torrent')} again "
                                                       f"({why})"), True, 1, go, "mover-resume", rows, batch, held,
                                    unsure if unsure is not None else [])
    for h in dropped:
        held.pop(h, None)
    for h in sent:
        held.pop(h, None)
    return sent, failed, dropped, off


def _when_ts(when):
    return when.timestamp() if when.tzinfo else time.mktime(when.timetuple())


def _seed_prefs(cls):
    """{client id: its seeding preferences, or None when not read}. {}: not read (qBittorrent always sends these keys);
    Deluge's torrents never ask the daemon's"""
    prefs = {}
    for k, cl in cls.items():
        try:
            p = cl.seed_prefs()
            prefs[k] = p if (p or k == "deluge") else None
        except (QbitError, PermissionError, AttributeError):
            prefs[k] = None
    return prefs


def mover_dropped_words(dropped, rows, held):
    """(words, words): the torrents dropped because they are gone or run again, and those a recheck left incomplete"""
    part = [h for h in dropped if str((rows.get(h) or {}).get("state")) in MOVER_PAUSE_INCOMPLETE]
    n = len(dropped) - len(part)
    return (f"{plural_n(n, 'torrent')} no longer held (gone, or started by hand)" if n else "",
            f"{plural_n(len(part), 'torrent')} no longer held: stopped with pieces missing, so not started. Look in "
            f"{pause_clients_words(part, rows, held)}" if part else "")


def mover_pause_idle_soon(rows, held, cls, now_ts, saved=None):
    """the held qBittorrent torrents whose inactive seeding time limit runs out before the next run looks: it goes on
    counting while a torrent is stopped, and an arr removes a stopped torrent past its goal, files and all.
    saved: {client id: the limits read when they were stopped}, for a client that doesn't give them now.
    -> (hashes, why, in words)"""
    go, _d, _w = held_split(held, rows, (), MOVER_PAUSE_STOPPED)
    go = [h for h in go if (rows[h].get("client_kind") or "qbit") == "qbit"]
    if not go:
        return [], ""
    prefs = _seed_prefs({k: v for k, v in cls.items() if k in {tid(rows[h]) for h in go}})
    later = now_ts + (MOVER_PAUSE_RUN_MIN + 5) * 60
    for k, p in prefs.items():
        old = (saved or {}).get(k) if isinstance(saved, dict) else None
        prefs[k] = old if p is None and isinstance(old, dict) else p
    met = {h: qb_seed_limit_reached(rows[h], prefs.get(tid(rows[h])), later) for h in go}
    return [h for h in go if met[h] is not False], (
        "their seeding limits can't be read, and an idle limit runs on while they are stopped" if None in met.values()
        else "their idle seeding limit runs on while they are stopped")


def _removed_when_done(model, hashes, rows, remove_completed):
    """arrs_remove_completed's answer for the clients these torrents are in (False: no arr removes a finished one)"""
    if remove_completed:
        return remove_completed(model)
    return arrs_remove_completed(model, kinds=tuple(sorted(
        {rows[h].get("client_kind") or "qbit" for h in hashes}, key=TORRENT_CLIENT_KINDS.index)))


def cmd_mover_pause(model, args):
    with _run_lock(state_path(model, "mover-pause.lock"), wait=30) as mine:
        if not mine:
            die("mover-pause is running now (another run holds its lock)")
        return mover_pause_run(model, bool(args.apply))


def mover_pause_run(model, apply, qb=None, when=None, sched=None, mover=None, on_cache=None,
                    remove_completed=None, readers=None):
    """one run: start what it holds once the mover is done, then (inside lead_minutes before the mover's next
    scheduled start, the mover idle) stop the seeding torrents on the cache. Without apply it only prints what it
    would do. The torrent clients are asked only when it holds a torrent, near the mover's start, or for a dry run.
    qb, when, sched ((fields, text, why)), mover ((state, why)), on_cache (paths -> set),
    remove_completed (model -> arrs_remove_completed's answer): stand-ins for the tests. -> 0, or 1 when torrents it stopped could not be started again (a high alert on the page)"""
    conf, qw = mover_pause_conf(model), qbit_writes_conf(model)
    when = when or now()
    st = mover_pause_load(model)
    held = st.setdefault("paused", {})
    fields, text, swhy = sched if sched is not None else mover_schedule(model, conf)
    mstate, mwhy = mover if mover is not None else mover_state(model)
    nxt = cron_next(fields, when) if fields else None
    lead = datetime.timedelta(minutes=conf["lead_minutes"])
    in_lead = nxt is not None and nxt - lead <= when
    lines, rc = [], 0
    print(f"mover-pause: {'on' if conf['enabled'] else 'off'}; mover {mstate}" + (f" ({mwhy})" if mwhy else "") +
          (f"; schedule {text}, next {nxt:%a %H:%M}" if nxt else f"; schedule: {swhy or 'none within 8 days'}") +
          f"; {plural_n(len(held_ours(held)), 'torrent')} held")
    if not held and not (conf["enabled"] or not apply):
        lines.append("MOVER PAUSE: off (qbit_writes.mover_pause.enabled); nothing held")
        st["last"] = {"at": when.isoformat(timespec="seconds"), "message": lines[-1], "mover": mstate,
                      "next": nxt.isoformat(timespec="minutes") if nxt else None}
        if apply:
            mover_pause_save(model, st)
        print("\n".join(lines))
        return 0
    if held or not apply or in_lead and mstate == "idle" and st.get("window") != nxt.isoformat(timespec="minutes"):
        cls, rows, paths, unread = mover_pause_qbit(model, qb, pause_kinds(model, held), readers)
    else:
        # nothing to start, and not the time to stop anything: the torrent client isn't asked
        cls, rows, paths, unread = {}, {}, {}, {}
    if apply:
        held_mark_hand(held, rows, when)
    stuck, moved = held_unread(held, unread), held_moved(held, rows, cls)
    jpath = state_path(model, "journals", f"actions-{now():%Y%m%d}.jsonl")
    batch = f"mp{now():%Y%m%d%H%M%S}{os.urandom(2).hex()}"
    # 1. start what it holds: the mover is done (idle, past its window), or the hold is past max_pause_hours
    if held:
        window = st.get("window")
        try:
            wstart = datetime.datetime.fromisoformat(window) if window else None
        except ValueError:
            wstart = None
        done = mstate == "idle" and (wstart is None or when >= wstart + datetime.timedelta(
            minutes=MOVER_PAUSE_GRACE_MIN)) and not (in_lead and nxt != wstart)
        # judged one by one: a torrent left from another night (its client moved, or gave no answer) is past the limit long
        # before the ones stopped tonight, which must stay stopped while the mover runs
        late = {h for h, v in held.items() if held_overdue({h: v}, when, conf["max_pause_hours"])}
        early, why = ([], "") if done else mover_pause_idle_soon(rows, held, cls, _when_ts(when),
                                                                            st.get("limits"))
        early = [h for h in early if h not in late]
        if early and _removed_when_done(model, early, rows, remove_completed) is not False:
            if not apply:
                lines.append(f"would start {plural_n(len(early), 'torrent')} early ({why})")
            elif qw["any"]:
                sent, failed, _d, _o = mover_pause_resume(model, st, rows, cls, paths, jpath, batch, why, unread, early)
                if sent:
                    lines.append(f"MOVER PAUSE: started {plural_n(len(sent), 'torrent')} early ({why})")
                if failed:
                    lines.append(f"MOVER PAUSE RESUME FAILED: {pause_clients_words(failed, rows, held)} refused to start "
                                 f"{plural_n(len(failed), 'torrent')} this job stopped, and {why}; start them there")
                    rc = 1
        if done or late:
            why = "the mover is done" if done else f"held for more than max_pause_hours, {conf['max_pause_hours']:g} h"
            if not apply:
                again = [h for h in held_ours(held) if done or h in late]
                lines.append(f"would start {plural_n(len(again), 'torrent')} again ({why})")
            elif not qw["any"] and held_ours(held):
                lines.append(f"MOVER PAUSE RESUME HELD: every torrent client's buttons are off (qbit_writes.enabled, and the "
                             f"writes of Transmission, Deluge and rTorrent), so {plural_n(len(held_ours(held)), 'torrent')} "
                             "this job stopped stay stopped: turn their client's on, or start them there")
                rc = 1
            else:
                unsure = []
                sent, failed, dropped, off = mover_pause_resume(model, st, rows, cls, paths, jpath, batch, why,
                                                                unread, None if done else late, unsure=unsure)
                if unsure:
                    lines.append(f"  no answer to starting {plural_n(len(unsure), 'torrent')}: the next run looks again")
                waiting = [h for h in held_split(held, rows, stuck | moved, MOVER_PAUSE_STOPPED, MOVER_PAUSE_INCOMPLETE)[2]
                           if done or h in late]
                line, alert = waiting_words(waiting, rows, held, when, conf["max_pause_hours"], "MOVER PAUSE")
                if line:
                    lines.append(line)
                    rc = 1 if alert else rc
                if stuck:
                    lines.append(unread_words(len(stuck), unread, "MOVER PAUSE"))
                    rc = 1
                if moved:
                    lines.append(moved_words(moved, held, "MOVER PAUSE", "Start the torrents paused for the mover…"))
                    rc = 1
                if off:
                    lines.append(f"MOVER PAUSE RESUME HELD: {plural_n(len(off), 'torrent')} this job stopped "
                                 "stay stopped: their client's writes are off; turn them on, or start them there")
                    rc = 1
                if sent:
                    lines.append(f"MOVER PAUSE: started {plural_n(len(sent), 'torrent')} again ({why})")
                lines += [f"  {x}" for x in mover_dropped_words(dropped, rows, held) if x]
                if failed:
                    who = pause_clients_words(failed, rows, held)
                    lines.append(f"MOVER PAUSE RESUME FAILED: {who} refused to start "
                                 f"{plural_n(len(failed), 'torrent')} this job stopped; start them in {who} "
                                 "(or Start the torrents paused for the mover… on To fix)")
                    rc = 1
                if not held:
                    st["window"] = None
        elif mstate == "unknown" and held_ours(held):
            lines.append(f"holding {plural_n(len(held_ours(held)), 'torrent')}: the mover can't be checked ({mwhy}); started "
                         f"again after {conf['max_pause_hours']} h at the latest")
    # 2. stop the seeding torrents on the cache, once per mover start, inside the lead time
    want = conf["enabled"] or not apply
    if want and fields and nxt and in_lead and mstate == "idle" and st.get("window") != nxt.isoformat(
            timespec="minutes") and unread:
        # a client that can't be read hides its torrents (and which of the others it shares): stop nothing
        lines.append("MOVER PAUSE: " + "; ".join(sorted(unread.values()))[:300] + "; nothing stopped")
    elif want and fields and nxt and in_lead and mstate == "idle" and st.get("window") != nxt.isoformat(
            timespec="minutes"):
        cand = []
        seeding, mapped = collections.Counter(), collections.Counter()
        for h, t in sorted(rows.items(), key=lambda kv: str(kv[1].get("name") or "")):
            if h in held or str(t.get("state")) not in MOVER_PAUSE_SEEDING or (t.get("progress") or 0) < 1:
                continue
            if t.get("also_in") or (apply and tid(t) not in qw["kinds"]) or download_ignored(model.c, h, t):
                continue
            seeding[tid(t)] += 1
            cp = mover_cache_path(t.get("content_path") or "", conf["cache_map"])
            if cp:
                mapped[tid(t)] += 1
            if cp and "/usenet/" not in (cp + "/").lower():
                cand.append((h, cp))
        # cache_map's keys are each client's own paths, as that client shows them: a client none of whose seeding
        # torrents falls under a key (its folder named differently from qBittorrent's) is said, not silently skipped
        outside = []
        for k in sorted((k for k in seeding if not mapped[k] and conf["cache_map"]), key=id_order):
            outside.append(f"  none of {client_label(k)}'s {plural_n(seeding[k], 'seeding torrent')}"
                         f" is under a cache_map folder (its keys are each client's paths as that client shows them): "
                         f"none of them stopped")
        found = (on_cache or (lambda ps: mover_on_cache(model, ps)))([cp for _, cp in cand])
        if found is None:
            lines.append("MOVER PAUSE: can't tell which torrents are on the cache; nothing stopped")
        else:
            go = [h for h, cp in cand if cp in found]
            # a stopped torrent past its seed goal is one the arr may remove, files and all (Remove Completed):
            # kept seeding unless every arr is known to have Remove Completed off (fail closed)
            prefs = _seed_prefs(cls)
            # judged at the first look after the mover's start: a time limit may run out while it is stopped
            then_ts = _when_ts(nxt) + MOVER_PAUSE_RUN_MIN * 60
            risky = [h for h in go if arr_seed_limit_reached(
                rows[h], prefs.get(tid(rows[h])), then_ts) is not False]
            seed_kept, seed_note = [], None
            if risky:
                rc_on = _removed_when_done(model, risky, rows, remove_completed)
                if rc_on is not False:
                    seed_kept = risky
                    go = [h for h in go if h not in set(risky)]
                    seed_note = (f"  {plural_n(len(seed_kept), 'torrent')} left seeding: "
                                 f"{'past its seed goal' if len(seed_kept) == 1 else 'past their seed goals'} (now or "
                                 "before the mover is done, or unreadable), and " + ("an app has Remove Completed on" if rc_on else
                                                         "Remove Completed can't be read on every app") +
                                 ", so a stopped one could be removed with its files")
            over = max(0, len(go) - conf["max_per_run"])
            go = go[:conf["max_per_run"]]
            if not apply:
                lines.append(f"would stop {plural_n(len(go), 'seeding torrent')} on the cache before the mover at "
                             f"{nxt:%H:%M}" + (f" ({over} more past max_per_run)" if over else ""))
                lines += [f"  {str(rows[h].get('name') or h)[:120]}" for h in go[:20]]
            elif not conf["cache_map"]:
                lines.append("MOVER PAUSE: qbit_writes.mover_pause.cache_map is empty: nothing stopped")
            elif go:
                stamp = when.isoformat(timespec="seconds")
                j = _ActJournal(jpath, f"Mover pause: stop {plural_n(len(go), 'torrent')} on the cache before the "
                                       f"mover at {nxt:%H:%M}")
                # recorded before each send too: a run cut off mid-send still starts them again next time
                for h in go:
                    held[h] = _held_new(rows[h], cls.get(tid(rows[h])), stamp)
                st["window"] = nxt.isoformat(timespec="minutes")
                # the limits alone (the preferences hold passwords), for a run that can't read them again
                st["limits"] = {k: {x: p[x] for x in SEED_LIMIT_KEYS if x in p} for k, p in prefs.items() if p}
                mover_pause_save(model, st)
                unsure = []
                sent, failed, off = _pause_send(cls, paths, qw["kinds"], j, True, 0, go, "mover-pause", rows, batch,
                                                unsure=unsure)
                failed += off                   # no answer (unsure): it may be stopped, so it stays held
                for h in failed:
                    held.pop(h, None)
                for h in sent:
                    held[h]["sent"] = True
                lines.append(f"MOVER PAUSE: stopped {plural_n(len(sent), 'seeding torrent')} on the cache before "
                             f"the mover at {nxt:%H:%M}" + (f"; {pause_clients_words(failed, rows)} refused "
                                                             f"{len(failed)}" if failed else "") +
                             (f"; no answer for {len(unsure)}, which the next run looks at" if unsure else "") +
                             (f"; {over} more past max_per_run left seeding" if over else ""))
            else:
                lines.append(f"MOVER PAUSE: no seeding torrent on the cache before the mover at {nxt:%H:%M}")
            if seed_note:
                lines.append(seed_note)
            lines += outside
            st["window"] = nxt.isoformat(timespec="minutes") if apply else st.get("window")
    # 1.3.0 (F19-5): the mover start this job last looked forward to came and went between two runs
    try:
        lnxt, lat = (datetime.datetime.fromisoformat(str((st.get("last") or {}).get(k))) for k in ("next", "at"))
        passed = bool(conf["enabled"] and fields and lat < lnxt - lead and lnxt <= when and
                      cron_next(fields, lnxt - datetime.timedelta(minutes=1)) == lnxt)
    except (AttributeError, TypeError, ValueError):
        passed = False                                   # no run before this one, or its times can't be read
    if passed:
        lines.append(f"MOVER PAUSE: the mover's start at {lnxt:%a %H:%M} passed without a look, so nothing was stopped for "
                     f"it: the run before it was at {lat:%H:%M}, and torrents are stopped only in the last "
                     f"{conf['lead_minutes']} minutes before a start")
    if not lines:
        lines.append(f"MOVER PAUSE: nothing to do; {plural_n(len(held_ours(held)), 'torrent')} held")
    st["last"] = {"at": when.isoformat(timespec="seconds"), "message": lines[0].strip()[:300], "mover": mstate,
                  "next": nxt.isoformat(timespec="minutes") if nxt else None, "schedule_why": swhy[:200] or None}
    if apply:
        mover_pause_save(model, st)
    print("\n".join(lines))
    return rc


def act_mover_resume(model, args, jpath, out, qb=None):
    """the To fix page's Start the torrents paused for the mover…: start every torrent mover-pause holds that qBittorrent shows as stopped. The
    undo of mover-pause; works with mover_pause turned off (qbit_writes.enabled must be on)"""
    if str(getattr(args, "target", "") or "") != "mover":
        die("--target: mover")
    with _run_lock(state_path(model, "mover-pause.lock"), wait=30) as mine:
        if not mine:
            die("mover-pause is running now; try again in a minute")
        st = mover_pause_load(model)
        held = st.get("paused") or {}
        if not held:
            die("mover-pause holds no torrent now: nothing to start")
        cls, rows, paths, unread = mover_pause_qbit(model, qb, pause_kinds(model, held))
        stuck, moved = held_unread(held, unread), held_moved(held, rows, cls)
        if getattr(args, "preview", False):
            return out(ok=True, preview={"do": "qbit-mover-resume",
                                         "rows": _resume_preview(held, rows, stuck, moved, MOVER_PAUSE_STOPPED)})
        batch = f"mp{now():%Y%m%d%H%M%S}{os.urandom(2).hex()}"
        unsure = []
        sent, failed, dropped, off = mover_pause_resume(model, st, rows, cls, paths, jpath, batch,
                                                        "Start the torrents paused for the mover… on To fix", unread,
                                                        unsure=unsure)
        waiting = held_split(held, rows, stuck | moved, MOVER_PAUSE_STOPPED, MOVER_PAUSE_INCOMPLETE)[2]
        gone = _drop_moved(held, moved)
        if not held:
            st["window"] = None
        mover_pause_save(model, st)
    msg = "; ".join([f"started {plural_n(len(sent), 'torrent')} mover-pause had stopped"] +
                    [x for x in mover_dropped_words(dropped, rows, held) if x]) + gone
    return out(ok=True, message=msg + _resume_left_words(rows, held, failed, off, stuck, unread, waiting, unsure))


# ================================================================= qbit-signals (tags only: dead, noHL, tracker error)
# qbit_manage's tag_tracker_error and tag_nohardlinks and Cleanuparr's dead-torrent step, as tags and nothing else
# (docs/write-gates.md). The one write is torrents/addTags (hashes, tags): exactly the shape Tag by tracker and qbit-tag
# send, journaled as qbit-tag-signal under one batch so To fix offers Undo (removeTags) for each run. It never removes,
# stops or moves a torrent. Without --apply it only reports; the service adds --apply only when
# service.jobs.qbit-signals.apply and qbit_writes.enabled are both true. A dead or tracker-error torrent is tagged only
# after `checks` runs in a row say so (a tracker's hiccup clears), and never while most of a tracker's torrents say
# unregistered at once (an outage).
SIGNALS_DEFAULTS = {"dead_tag": "dead", "nohl_tag": "noHL", "tracker_error_tag": "issue", "checks": 3,
                    "nohl_min_hours": 24, "nohl_exclude_tags": [], "nohl_categories": []}
SIGNALS_STATE = "qbit-signals.json"
SIGNALS_LOOKUPS = 300                 # torrents/trackers reads a run
SIGNAL_KINDS = ("dead", "nohl", "tracker_error")
SIGNAL_WORDS = {"dead": "dead (no seeders, or the tracker dropped it)", "nohl": "not hardlinked (no library link)",
                "tracker_error": "tracker error (no tracker works)"}


def signals_conf_errors(sg):
    if sg is None:
        return []
    if not isinstance(sg, dict):
        return ['qbit_writes.signals must be {"dead_tag": "dead", "nohl_tag": "noHL", "tracker_error_tag": "issue"}']
    errs = []
    bad = [k for k in sg if not k.startswith("_") and k not in SIGNALS_DEFAULTS]
    if bad:
        errs.append(f"unknown qbit_writes.signals key(s) {sorted(bad)}")
    for k in ("dead_tag", "nohl_tag", "tracker_error_tag"):
        v = sg.get(k)
        if v is not None and not (isinstance(v, str) and (v == "" or _QB_TAG.match(v))):
            errs.append(f'qbit_writes.signals.{k} is one qBittorrent tag, or "" to leave that signal out')
    c = sg.get("checks")
    if c is not None and not (_plain_int(c) and 1 <= c <= 50):
        errs.append("qbit_writes.signals.checks is a whole number of runs from 1 to 50")
    h = sg.get("nohl_min_hours")
    if h is not None and not (_plain_int(h) and h <= 8760):
        errs.append("qbit_writes.signals.nohl_min_hours is a whole number of hours, 0 to 8760")
    for k in ("nohl_exclude_tags", "nohl_categories"):
        v = sg.get(k)
        if v is not None and not (isinstance(v, list) and len(v) <= 100 and
                                  all(isinstance(x, str) and 0 < len(x) <= 64 for x in v)):
            errs.append(f"qbit_writes.signals.{k} is a list of qBittorrent {'tags' if 'tags' in k else 'categories'}")
    return errs


def signals_conf(model_or_c):
    q = qbit_writes_conf(model_or_c)
    sg = q.get("signals") if isinstance(q.get("signals"), dict) else {}
    out = dict(SIGNALS_DEFAULTS, **{k: v for k, v in sg.items() if not k.startswith("_")})
    out["checks"] = out["checks"] if _plain_int(out["checks"]) and 1 <= out["checks"] <= 50 else 3
    out["nohl_min_hours"] = out["nohl_min_hours"] if _plain_int(out["nohl_min_hours"]) else 24
    tags = {"dead": out["dead_tag"], "nohl": out["nohl_tag"], "tracker_error": out["tracker_error_tag"]}
    out["tags"] = {k: v for k, v in tags.items() if isinstance(v, str) and _QB_TAG.match(v)}
    return out


def qbit_tracker_state(cl, h):
    """(kind, host, message): ("unreg", ...) when no tracker works and one says it dropped the torrent,
    ("error", ...) when no tracker works for another reason, ("", "", "") when one works or they can't be read"""
    kind, host, msg = qbit_trackers_say(cl, h)
    # qBittorrent 5's 6 (unreachable) is most often a short outage: never a tracker error signal, however few
    # torrents the tracker has (the outage hold needs QBIT_UNREG_MIN_TORRENTS)
    return (kind, host, msg) if kind in ("unreg", "error") else ("", "", "")


def signals_load(model):
    p = state_path(model, SIGNALS_STATE)
    try:
        with open(p, encoding="utf-8") as fh:
            st = json.load(fh)
    except FileNotFoundError:
        return {"seen": {}}, ""
    except (OSError, ValueError) as e:
        return {"seen": {}}, f"{p} can't be read ({e}): the counts start again"
    if not isinstance(st, dict) or not isinstance(st.get("seen", {}), dict):
        return {"seen": {}}, f"{p} is not what qbit-signals writes: the counts start again"
    st["seen"] = {h: v for h, v in (st.get("seen") or {}).items() if _QB_HASH.match(str(h)) and isinstance(v, dict)}
    return st, ""


def _signal_row_ok(t, kinds):
    """a torrent qbit-signals may tag: one client only, a client with tags (qBittorrent, Transmission with a label
    already), and with kinds (the clients whose writes are on) one of those"""
    kind = t.get("client_kind") or "qbit"
    if t.get("ignored") or t.get("also_in") or torrent_can(kind, "tags") or (kinds is not None and tid(t) not in kinds):
        return False
    return kind != "transmission" or bool(_qb_tags(t))


SIGNAL_NAMED_HOLD = "not tagged yet: found by its failing tracker although the client still names one"


def qbit_signals_scan(snap, qb, sconf, seen, now_ts, lookups=SIGNALS_LOOKUPS, kinds=None, state=None):
    """-> (rows [{hash, name, signal, tag, why, ready, count, has}], notes). seen: {hash: {"dead": n, "err": n}},
    counted up here for this run (a torrent no longer dead or in error loses its count; one not looked at keeps it).
    kinds: the clients to tag in (None: qBittorrent only, as before). state: the job's saved state, for where the last
    run's tracker reads stopped (next). A row with "held" is reported and never tagged: qBittorrent 5.1 and newer always
    names a tracker, so those torrents were never found before, and tagging them waits for the owner's yes."""
    kinds = ("qbit",) if kinds is None else kinds
    rows, notes = [], []
    ts = snap.get("torrents") or {}
    tags_on = sconf["tags"]
    trk, hosts = {}, collections.defaultdict(lambda: {"unreg": 0, "working": 0, "error": 0})
    mine = [t for t in ts.values() if _signal_row_ok(t, kinds)]
    look, skipped = [], set()
    if {"dead", "tracker_error"} & set(tags_on):
        state = {} if state is None else state
        look, skipped, state["next"] = tracker_lookups(
            snap, mine, lookups, {h for h, c in seen.items() if c.get("err")}, str(state.get("next") or ""))
    for t in look:
        h = str(t.get("hash") or "").lower()
        kind, host, msg = qbit_tracker_state((snap.get("clients") or {}).get(tid(t)) or qb, h)
        if kind:
            trk[h] = (kind, host, msg)
            hosts[host]["unreg" if kind == "unreg" else "error"] += 1
    for t in mine:
        h = str(t.get("hash") or "").lower()
        if t.get("tracker") and h not in trk and h not in skipped:
            hosts[_tracker_host(t.get("tracker"))]["working"] += 1
    if skipped:
        notes.append(f"{plural_n(len(skipped), 'idle torrent')} not looked at this run (at most {SIGNALS_LOOKUPS}); the "
                     "next run goes on with them")
    outage = qbit_unreg_outages({"hosts": hosts}, 0.3)
    # a tracker most of whose torrents fail at once is down (an outage, often a short one: qBittorrent 5 says
    # "unreachable"), not a problem with each torrent: none of its torrents is tagged tracker error meanwhile
    err_outage = {k for k, v in hosts.items() if v.get("error") and v["error"] + v["unreg"] + v["working"] >=
                  QBIT_UNREG_MIN_TORRENTS and v["error"] / (v["error"] + v["unreg"] + v["working"]) > 0.3}
    told = set()
    st = _xseed_state(snap) if "nohl" in tags_on else None
    excl = {x.lower() for x in sconf.get("nohl_exclude_tags") or []}
    cats = {x.lower() for x in sconf.get("nohl_categories") or []}
    nohl_unknown = nohl_undated = 0
    unsaid = collections.Counter()                 # stalled without seeders, availability not given: never dead by that
    new_seen = {}
    for h, t in sorted(ts.items(), key=lambda kv: -(_qb_float(kv[1].get("added_on")) or 0)):
        if not _signal_row_ok(t, kinds):
            continue
        have = _qb_tags(t)
        name = str(t.get("name") or h)[:200]
        kind, host, msg = trk.get(h, ("", "", ""))
        held = {"held": SIGNAL_NAMED_HOLD} if kind and t.get("tracker") else {}
        dead_why = quiet = ""
        if kind == "unreg":
            if host in outage:
                if host not in told:
                    told.add(host)
                    notes.append(f"{host}: many of its torrents say unregistered at once (an outage?): none tagged "
                                 "dead")
            else:
                dead_why = f"the tracker says {msg or 'unregistered'}"
        elif (t.get("progress") or 0) < 1 and str(t.get("state")) in ("stalledDL", "metaDL") and \
                _qb_num(t.get("num_seeds")) and t.get("num_seeds") == 0 and \
                _qb_num(t.get("availability")) and 0 <= t["availability"] < 1:
            dead_why, held = f"no seeders and no full copy among peers ({str(t.get('state'))})", {}
            quiet = client_quiet(snap, tid(t))         # nothing tells that this client reaches anyone: no run against it
            if quiet:
                held = {"held": "not counted this run"}
                if quiet not in told and "dead" in tags_on:
                    told.add(quiet)
                    notes.append(f"{quiet}: no stalled torrent there is counted or tagged as dead this run")
        elif (t.get("progress") or 0) < 1 and str(t.get("state")) in ("stalledDL", "metaDL") and \
                t.get("num_seeds") == 0 and not _qb_num(t.get("availability")):
            unsaid[snap_label(snap, tid(t))] += 1
        c = {k: v for k, v in (seen.get(h) or {}).items() if k in ("dead", "err")} if h in skipped else {}
        if dead_why and "dead" in tags_on:
            n = int((seen.get(h) or {}).get("dead") or 0) + (not quiet)
            if n:
                c["dead"] = n
            rows.append({"hash": h, "name": name, "signal": "dead", "tag": tags_on["dead"], "why": dead_why,
                         "count": n, "ready": n >= sconf["checks"] and not held,
                         "has": tags_on["dead"] in have, **held})
        if kind == "error" and "tracker_error" in tags_on and host in err_outage:
            if host + " " not in told:
                told.add(host + " ")
                notes.append(f"{host}: most of its torrents fail at once (the tracker is down?): none tagged "
                             "tracker error")
        elif kind == "error" and "tracker_error" in tags_on:
            c["err"] = int((seen.get(h) or {}).get("err") or 0) + 1
            rows.append({"hash": h, "name": name, "signal": "tracker_error", "tag": tags_on["tracker_error"],
                         "why": f"{host or 'the tracker'}: {msg}", "count": c["err"],
                         "ready": c["err"] >= sconf["checks"] and not held,
                         "has": tags_on["tracker_error"] in have, **held})
        if c:
            new_seen[h] = c
        if "nohl" in tags_on and (t.get("progress") or 0) >= 1 and not ({x.lower() for x in have} & excl) and \
                (not cats or str(t.get("category") or "").lower() in cats):
            wait, ago = sconf["nohl_min_hours"], hours_since_finished(t, now_ts)
            if wait and ago is None:
                nohl_undated += 1              # it may have finished just now, whenever it was added
                continue
            if wait and ago < wait:
                continue                       # just finished: the arr may not have imported it yet
            linked = _outside_link(h, st)
            if linked is None:
                nohl_unknown += 1
            elif linked is False:
                rows.append({"hash": h, "name": name, "signal": "nohl", "tag": tags_on["nohl"],
                             "why": "no file of it has a link outside the torrent folders (no library hardlink)",
                             "count": 1, "ready": True, "has": tags_on["nohl"] in have})
    for label, n in sorted(unsaid.items() if "dead" in tags_on else ()):
        notes.append(f"{plural_n(n, 'stalled torrent')} without seeders in {label} not counted as dead: {label} doesn't "
                     "say whether the peers have a full copy between them")
    if nohl_unknown:
        notes.append(f"{nohl_unknown} finished torrent(s) not checked for a hardlink: their files can't be read here "
                     "(qbit.path_map) or the torrent folders couldn't be walked")
    if nohl_undated:
        notes.append(f"{plural_n(nohl_undated, 'finished torrent')} not checked for a hardlink: when "
                     f"{'it' if nohl_undated == 1 else 'they'} finished is unknown "
                     "(qbit_writes.signals.nohl_min_hours 0 checks without the wait)")
    seen.clear()
    seen.update(new_seen)
    return rows, notes


def cmd_qbit_signals(model, args):
    with _run_lock(state_path(model, "qbit-signals.lock"), wait=30) as mine:
        if not mine:
            die("qbit-signals is running now (another run holds its lock)")
        return qbit_signals_run(model, bool(args.apply))


def qbit_signals_run(model, apply, snap=None, clients=None, now_ts=None):
    """report the dead, not-hardlinked and tracker-error torrents; with apply, add each one's missing tag (at most
    qbit_writes.max_per_confirm a run, newest first). snap, clients, now_ts: stand-ins for the tests. -> 0"""
    conf = qbit_writes_conf(model)
    sconf = signals_conf(model)
    if apply and not conf["any"]:
        die("torrent writes are off (qbit_writes.enabled, or a client's writes): nothing was sent")
    if not sconf["tags"]:
        print("qbit-signals: every signal's tag is \"\" (qbit_writes.signals): nothing to do")
        return 0
    if snap is None:
        if clients is None:
            clients = connect(model)
        snap = qbit_snapshot(model, clients)
    on = torrent_snap_check(snap, conf, apply)
    qb = snap["clients"].get("qbit")
    st, swhy = signals_load(model)
    now_ts = time.time() if now_ts is None else now_ts
    rows, notes = qbit_signals_scan(snap, qb, sconf, st["seen"], now_ts, kinds=tuple(on), state=st)
    if swhy:
        notes.insert(0, swhy)
    want = [r for r in rows if r["ready"] and not r["has"]]
    cap = conf["max_per_confirm"]
    go = want[:cap]
    more = f" ({len(want) - cap} more next run: qbit_writes.max_per_confirm {cap})" if len(want) > cap else ""
    counts = {k: sum(1 for r in rows if r["signal"] == k) for k in SIGNAL_KINDS}
    print("qbit-signals: " + ", ".join(f"{counts[k]} {SIGNAL_WORDS[k]}" for k in SIGNAL_KINDS if k in sconf["tags"]))
    for x in notes:
        print(f"  note: {x}")
    for r in rows:
        if not r["ready"] and not r["has"]:
            print(f"  WAIT  [{r['signal']}] {redact(r['name'])[:100]}: {r['why'][:100]} (" + (
                r["held"] if r.get("held") else f"run {r['count']} of {sconf['checks']}") + ")")
    tagged, failed, batch = 0, [], None
    if go and not apply:
        print(f"qbit-signals: would tag {plural_n(len(go), 'torrent')}{more} (report only)")
        for r in go:
            print(f"  TAG   [{r['signal']}] {redact(r['name'])[:100]} -> {r['tag']}: {r['why'][:100]}")
    elif go:
        batch = f"qb{now():%Y%m%d%H%M%S}{os.urandom(2).hex()}"
        jpath = state_path(model, "journals", f"actions-{now():%Y%m%d}.jsonl")
        tw = TorrentWriters(snap, _ActJournal(jpath, f"{torrent_writes_words(conf)}: signal tags (scheduled): "
                                                     f"{plural_n(len(go), 'torrent')}"), cap, on)
        ts = snap.get("torrents") or {}
        for r in go:
            summ = dict(qbit_summary(ts.get(r["hash"]) or {"hash": r["hash"], "name": r["name"]}),
                        do="qbit-tag-signal", batch=batch, tags=r["tag"], signal=r["signal"], scheduled=True)
            try:
                tw.write(tid(ts.get(r["hash"])), "torrents/addTags",
                         {"hashes": r["hash"], "tags": r["tag"]}, summ)
                tagged += 1
                r["has"] = True
            except QbitError as e:
                failed.append(f"{r['name'][:60]}: {redact(str(e))[:80]}")
        print(f"qbit-signals: tagged {plural_n(tagged, 'torrent')}{more}. Undo id: {batch}" +
              (f"; {len(failed)} failed: {'; '.join(failed[:3])}" if failed else ""))
    else:
        print("qbit-signals: nothing new to tag")
    st["last"] = {"at": now().isoformat(timespec="seconds"), "applied": bool(apply), "counts": counts,
                  "tagged": tagged, "batch": batch, "notes": [x[:200] for x in notes[:10]],
                  "rows": [{k: r[k] for k in ("hash", "name", "signal", "tag", "why", "ready", "has", "count")}
                           for r in rows[:300]]}
    write_json_atomic(state_path(model, SIGNALS_STATE), st, indent=1)
    return 0


# ================================================================= space-pause (qbit_writes.space_pause)
# qBitrr's free-space pause: below a free-space floor, stop the torrents that are downloading; once free space is back
# above the resume level, start exactly those again. A scheduled qBittorrent write like mover-pause
# (docs/write-gates.md): off until qbit_writes.enabled, qbit_writes.space_pause.enabled and
# service.jobs.space-pause.enabled are all on; stops only torrents downloading now (never a finished, forced or seeding
# one), at most max_per_run a run; each hash is written to state/space-pause.json before the send and journaled; it
# starts only the ones it stopped, and only while qBittorrent still shows them stopped. A stop that got no answer is sent
# again at the next run while the torrent still downloads. After over a week without a run it starts nothing it held
# before that (To fix's button does). With its switch off, a run starts every
# one it still holds; the job turned off leaves them stopped, and To fix's Start the torrents paused for low space… (act_space_resume) starts
# them. SABnzbd and NZBGet are never touched: they pause themselves on low disk.
SPACE_PAUSE_DEFAULTS = {"enabled": False, "pause_below_gb": 50, "resume_above_gb": 100, "path": None,
                        "max_per_run": 200}
SPACE_PAUSE_STATE = "space-pause.json"
SPACE_PAUSE_DOWNLOADING = ("downloading", "stalledDL", "metaDL", "queuedDL")
SPACE_PAUSE_STOPPED = ("pausedDL", "stoppedDL")
SPACE_PAUSE_FINISHED = ("pausedUP", "stoppedUP", "queuedUP", "checkingUP")      # done downloading: no longer its own
SPACE_PAUSE_WAIT_H = 8               # hours a held torrent may be checking, moving or in error before it is an alert
SPACE_PAUSE_GAP_DAYS = 7             # longer than this without a run: what it held before waits for a press


def space_pause_conf_errors(sp):
    if sp is None:
        return []
    if not isinstance(sp, dict):
        return ['qbit_writes.space_pause must be {"enabled": false, "pause_below_gb": 50, "resume_above_gb": 100}']
    errs = []
    bad = [k for k in sp if not k.startswith("_") and k not in SPACE_PAUSE_DEFAULTS]
    if bad:
        errs.append(f"unknown qbit_writes.space_pause key(s) {sorted(bad)}")
    if "enabled" in sp and not isinstance(sp["enabled"], bool):
        errs.append("qbit_writes.space_pause.enabled must be true or false")
    lo, hi = sp.get("pause_below_gb", 50), sp.get("resume_above_gb", 100)
    nums = []
    for k, v in (("pause_below_gb", lo), ("resume_above_gb", hi)):
        if isinstance(v, bool) or not isinstance(v, (int, float)) or not 1 <= v <= 100000:
            errs.append(f"qbit_writes.space_pause.{k} is a number of GB from 1 to 100000")
        else:
            nums.append(v)
    if len(nums) == 2 and not hi > lo:
        errs.append("qbit_writes.space_pause.resume_above_gb must be more than pause_below_gb (a gap between them "
                    "stops it flapping)")
    m = sp.get("max_per_run")
    if m is not None and not (_plain_int(m) and 1 <= m <= 1000):
        errs.append("qbit_writes.space_pause.max_per_run is a whole number from 1 to 1000")
    p = sp.get("path")
    if p is not None and not (isinstance(p, str) and p.startswith("/") and ".." not in p.split("/")):
        errs.append("qbit_writes.space_pause.path is the download folder as this tool sees it (a full path); leave it "
                    "out to use the free space qBittorrent reports for its default save path")
    return errs


def space_pause_conf(model_or_c):
    c = model_or_c.c if hasattr(model_or_c, "c") else (model_or_c or {})
    q = c.get("qbit_writes") if isinstance(c.get("qbit_writes"), dict) else {}
    sp = q.get("space_pause") if isinstance(q.get("space_pause"), dict) else {}
    out = dict(SPACE_PAUSE_DEFAULTS, **{k: v for k, v in sp.items() if not k.startswith("_")})
    if space_pause_conf_errors(sp):
        out = dict(SPACE_PAUSE_DEFAULTS)         # a config that doesn't load never gets here; belt and braces
    out["enabled"] = out.get("enabled") is True and qbit_writes_conf(c)["any"]
    return out


def space_pause_blind(model_or_c):
    """why space pause can't tell how much room is left, from the config (and its path, here): "" when it can. Only a
    qBittorrent reports its own disk, and one of several can't stand for the others' folders"""
    c = model_or_c.c if hasattr(model_or_c, "c") else (model_or_c or {})
    path, qw = space_pause_conf(c).get("path"), qbit_writes_conf(c)
    if path:
        return space_free_gb(None, path)[1] if space_free_gb(None, path)[0] is None else ""
    to_do = "set qbit_writes.space_pause.path (the download folder as this tool sees it)"
    if qw.get("many_qbit"):
        return f"several qBittorrents, each with its own free space: {to_do}"
    return "" if block_confs(c, "qbit") else f"only qBittorrent reports its free space here: {to_do}"


def space_free_gb(qb, path=None):
    """(free GB, where) or (None, why): statvfs of path (as this tool sees it), else qBittorrent's own
    server_state.free_space_on_disk (its default save path)"""
    if path:
        try:
            s = os.statvfs(path)
        except OSError as e:
            return None, f"{path} can't be read here ({e.strerror or e})"
        return s.f_bavail * s.f_frsize / 1e9, path
    try:
        md = qb.get("sync/maindata", rid=0) or {}
    except (QbitError, PermissionError) as e:
        return None, f"qBittorrent's free space can't be read ({redact(str(e))[:80]})"
    v = (md.get("server_state") or {}).get("free_space_on_disk") if isinstance(md, dict) else None
    if not _qb_num(v) or v < 0:
        return None, "qBittorrent doesn't report its free space"
    return v / 1e9, "qBittorrent's default save path"


def space_pause_load(model):
    p = state_path(model, SPACE_PAUSE_STATE)
    try:
        with open(p, encoding="utf-8") as fh:
            st = json.load(fh)
    except FileNotFoundError:
        return {"paused": {}}
    except (OSError, ValueError) as e:
        die(f"{p} can't be read ({e}): nothing is stopped or started until it can")
    if not isinstance(st, dict) or not isinstance(st.get("paused", {}), dict):
        die(f"{p} is not what space-pause writes: nothing is stopped or started")
    st["paused"] = {h: v for h, v in (st.get("paused") or {}).items() if _QB_HASH.match(str(h)) and isinstance(v, dict)}
    return st


def space_pause_gap(st, when):
    """1.2.11 (J3-2): did the last run end more than SPACE_PAUSE_GAP_DAYS ago? A missing, unreadable or future time is no gap"""
    try:
        at = datetime.datetime.fromisoformat(str((st.get("last") or {}).get("at") or ""))
        return (when - at).total_seconds() > SPACE_PAUSE_GAP_DAYS * 86400
    except (AttributeError, TypeError, ValueError):
        return False


def cmd_space_pause(model, args):
    with _run_lock(state_path(model, "space-pause.lock"), wait=30) as mine:
        if not mine:
            die("space-pause is running now (another run holds its lock)")
        return space_pause_run(model, bool(args.apply))


def space_pause_run(model, apply, qb=None, free=None, when=None, readers=None):
    """one run: below pause_below_gb stop the downloading torrents; above resume_above_gb (or turned off) start the
    ones it holds. Without apply it only prints what it would do. qb, free ((GB, where) or (None, why)), when:
    stand-ins for the tests. -> 0, or 1 when torrents it stopped could not be started again (a high alert)"""
    conf, qw = space_pause_conf(model), qbit_writes_conf(model)
    when = when or now()
    st = space_pause_load(model)
    held = st.setdefault("paused", {})
    lines, rc = [], 0
    if not held and not conf["enabled"] and apply:
        st["last"] = {"at": when.isoformat(timespec="seconds"), "message": "SPACE PAUSE: off; nothing held"}
        write_json_atomic(state_path(model, SPACE_PAUSE_STATE), st, indent=1)
        print("SPACE PAUSE: off (qbit_writes.space_pause.enabled); nothing held")
        return 0
    cls, rows, paths, unread = mover_pause_qbit(model, qb, pause_kinds(model, held), readers)
    if apply:
        for h, v in held.items():
            # 1.2.11 (V2-1): its stop got no answer, and it stands still now: it is stopped. If it runs after this, someone
            # started it, and it isn't stopped again
            if v.get("sent") is False and str((_held_row(rows, held, h) or {}).get("state")) in SPACE_PAUSE_STOPPED:
                v["sent"] = True
        held_mark_hand(held, rows, when)
    if space_pause_gap(st, when):
        # kept on the rows, for the next run has no gap any more. Ends with the button, a start by hand or a new stop
        for v in held_ours(held).values():
            v["gap"] = True
    late = {h for h, v in held_ours(held).items() if conf["enabled"] and v.get("gap")}       # not started by itself
    stuck, moved = held_unread(held, unread), held_moved(held, rows, cls)
    # held ones that run now: started by hand, or their stop got no answer and never arrived (again: asked once more)
    running = {h for h in held if str((_held_row(rows, held, h) or {}).get("state")) in SPACE_PAUSE_DOWNLOADING}
    again = {h for h in running if held[h].get("sent") is False}
    n_held = len(set(held_ours(held)) - running)
    if free is None and not conf.get("path") and (qw.get("many_qbit") or "qbit" not in cls):
        free = (None, (not qw.get("many_qbit") and unread.get("qbit")) or space_pause_blind(model) or
                "qBittorrent wasn't read")
    gb, where = free if free is not None else space_free_gb(cls.get("qbit"), conf.get("path"))
    lo, hi = conf["pause_below_gb"], conf["resume_above_gb"]
    print(f"space-pause: {'on' if conf['enabled'] else 'off'}; free " +
          (f"{gb:.1f} GB ({where})" if gb is not None else f"unknown: {where}") +
          f"; stop below {lo:g} GB, start again above {hi:g} GB; {plural_n(n_held, 'torrent')} held")
    jpath = state_path(model, "journals", f"actions-{now():%Y%m%d}.jsonl")
    batch = f"sp{now():%Y%m%d%H%M%S}{os.urandom(2).hex()}"
    # 1. start what it holds: space is back, or the owner turned it off
    if held and (not conf["enabled"] or (gb is not None and gb >= hi)):
        why = "space-pause is off" if not conf["enabled"] else f"{gb:.0f} GB free again"
        go, dropped, waiting = held_split(held, rows, stuck | moved, SPACE_PAUSE_STOPPED, SPACE_PAUSE_FINISHED)
        late -= set(dropped) | moved
        go, waiting, stuck = [h for h in go if h not in late], [h for h in waiting if h not in late], stuck - late
        if not apply:
            lines.append(f"would start {plural_n(len(go), 'torrent')} again ({why})" +
                         (f"; {plural_n(len(late), 'torrent')} would wait for your press" if late else ""))
        elif not qw["any"] and held_ours(held):
            lines.append(f"SPACE PAUSE RESUME HELD: every torrent client's buttons are off (qbit_writes.enabled, and the "
                             f"writes of Transmission, Deluge and rTorrent), so {plural_n(len(held_ours(held)), 'torrent')} "
                         "this job stopped stay stopped: turn their client's on, or start them there")
            rc = 1
        else:
            for h in dropped:
                held.pop(h, None)
            sent, failed, off, unsure = [], [], [], []
            if go:
                sent, failed, off = _pause_send(cls, paths, qw["kinds"], _ActJournal(
                    jpath, f"Space pause: start {plural_n(len(go), 'torrent')} again ({why})"), "space", 1, go,
                    "space-resume", rows, batch, held, unsure)
            for h in sent:
                held.pop(h, None)
            if unsure:
                lines.append(f"  no answer to starting {plural_n(len(unsure), 'torrent')}: the next run looks again")
            line, alert = waiting_words(waiting, rows, held, when, SPACE_PAUSE_WAIT_H, "SPACE PAUSE")
            if line:
                lines.append(line)
                rc = 1 if alert else rc
            if stuck:
                lines.append(unread_words(len(stuck), unread, "SPACE PAUSE"))
                rc = 1
            if moved:
                lines.append(moved_words(moved, held, "SPACE PAUSE", "Start the torrents paused for low space…"))
                rc = 1
            if late:
                lines.append(f"SPACE PAUSE RESUME HELD: {plural_n(len(late), 'torrent')} this job stopped stay stopped: it "
                             f"didn't run for over {SPACE_PAUSE_GAP_DAYS} days, so you may not want them any more. To start "
                             "them, use To fix → Start the torrents paused for low space…")
                rc = 1
            if off:
                lines.append(f"SPACE PAUSE RESUME HELD: {plural_n(len(off), 'torrent')} this job stopped stay "
                             "stopped: their client's writes are off; turn them on, or start them there")
                rc = 1
            if sent:
                lines.append(f"SPACE PAUSE: started {plural_n(len(sent), 'torrent')} again ({why})")
            if dropped:
                lines.append(f"  {plural_n(len(dropped), 'torrent')} no longer held (gone, finished or started by hand)")
            if failed:
                who = pause_clients_words(failed, rows, held)
                lines.append(f"SPACE PAUSE RESUME FAILED: {who} refused to start "
                             f"{plural_n(len(failed), 'torrent')} this job stopped; start them in {who}")
                rc = 1
    elif n_held and gb is None:
        lines.append(f"holding {plural_n(n_held, 'torrent')}: free space can't be read ({where}); turn space-pause "
                     "off to start them again")
    elif n_held:
        n_late = len(late - running)
        wait = f"held before over {SPACE_PAUSE_GAP_DAYS} days without a run: To fix starts them, not this job"
        lines.append(f"holding {plural_n(n_held, 'torrent')}: {gb:.0f} GB free, " + (
            f"starts them above {hi:g} GB" if not n_late else wait if n_late == n_held else
            f"starts {n_held - n_late} of them above {hi:g} GB; {n_late} {wait}"))
    # 2. stop the downloading torrents while free space is below the floor
    if (conf["enabled"] or not apply) and gb is not None and gb < lo and unread:
        # a client that can't be read hides its torrents (and which of the others it shares): stop nothing
        lines.append("SPACE PAUSE: " + "; ".join(sorted(unread.values()))[:300] + "; nothing stopped")
    elif (conf["enabled"] or not apply) and gb is not None and gb < lo:
        cand = []
        for h, t in sorted(rows.items(), key=lambda kv: str(kv[1].get("name") or "")):
            if h in held and h not in again or str(t.get("state")) not in SPACE_PAUSE_DOWNLOADING or \
                    (t.get("progress") or 0) >= 1:
                continue
            if t.get("also_in") or (apply and tid(t) not in qw["kinds"]) or download_ignored(model.c, h, t):
                continue
            if "/usenet/" in (str(t.get("save_path") or "") + "/").lower():
                continue
            cand.append(h)
        over = max(0, len(cand) - conf["max_per_run"])
        go = cand[:conf["max_per_run"]]
        if not go:
            hand = {h for h in running if held[h].get("by_hand")}
            open_ = running - hand
            lines.append(f"SPACE PAUSE: {gb:.1f} GB free, below {lo:g} GB, and no {'other ' if running else ''}torrent is "
                         "downloading" + (f"; {plural_n(len(hand), 'torrent')} left alone (started by hand)" if hand else "") +
                         (f"; {plural_n(len(open_), 'torrent')} still downloading although a stop was sent: look in "
                          f"{pause_clients_words(open_, rows, held)}" if open_ else ""))
        elif not apply:
            lines.append(f"would stop {plural_n(len(go), 'downloading torrent')}: {gb:.1f} GB free, below {lo:g} GB"
                         + (f" ({over} more past max_per_run)" if over else ""))
            lines += [f"  {str(rows[h].get('name') or h)[:120]}" for h in go[:20]]
        else:
            stamp = when.isoformat(timespec="seconds")
            for h in go:                       # recorded before the send: a run cut off mid-send still starts them
                gap = (held.get(h) or {}).get("gap")
                held[h] = dict(_held_new(rows[h], cls.get(tid(rows[h])), stamp), **({"gap": True} if gap else {}))
            write_json_atomic(state_path(model, SPACE_PAUSE_STATE), st, indent=1)
            j = _ActJournal(jpath, f"Space pause: stop {plural_n(len(go), 'downloading torrent')} "
                                   f"({gb:.1f} GB free, below {lo:g} GB)")
            unsure = []
            sent, failed, off = _pause_send(cls, paths, qw["kinds"], j, "space", 0, go, "space-pause", rows, batch,
                                            unsure=unsure)
            failed += off                       # no answer (unsure): it may be stopped, so it stays held
            for h in failed:
                held.pop(h, None)
            for h in sent:
                held[h]["sent"] = True
                held[h].pop("gap", None)
            lines.append(f"SPACE PAUSE: stopped {plural_n(len(sent), 'downloading torrent')}: {gb:.1f} GB free, "
                         f"below {lo:g} GB" + (f"; {pause_clients_words(failed, rows)} refused {len(failed)}"
                                               if failed else "") +
                         (f"; no answer for {len(unsure)}, which the next run looks at" if unsure else "") +
                         (f"; {over} more past max_per_run" if over else ""))
    if gb is None and (conf["enabled"] or not apply) and not held:
        lines.append(f"SPACE PAUSE: can't tell how much space is free, so nothing is stopped however full the disk "
                     f"gets: {where}")
    if not lines:
        lines.append(f"SPACE PAUSE: nothing to do; {plural_n(len(held_ours(held)), 'torrent')} held" + (
            f"; {gb:.0f} GB free" if gb is not None else ""))
    st["last"] = {"at": when.isoformat(timespec="seconds"), "message": lines[0].strip()[:300],
                  "free_gb": round(gb, 1) if gb is not None else None}
    if apply:
        write_json_atomic(state_path(model, SPACE_PAUSE_STATE), st, indent=1)
    print("\n".join(lines))
    return rc


def act_space_resume(model, args, jpath, out, qb=None):
    """the To fix page's Start the torrents paused for low space…: start every torrent space-pause holds that qBittorrent shows as
    stopped (turning the job off leaves them stopped, since it no longer runs). Only the hashes in its own state file,
    each journaled; works with space_pause turned off (qbit_writes.enabled must be on)"""
    if str(getattr(args, "target", "") or "") != "space":
        die("--target: space")
    with _run_lock(state_path(model, "space-pause.lock"), wait=30) as mine:
        if not mine:
            die("space-pause is running now; try again in a minute")
        st = space_pause_load(model)
        held = st.get("paused") or {}
        if not held:
            die("space-pause holds no torrent now: nothing to start")
        cls, rows, paths, unread = mover_pause_qbit(model, qb, pause_kinds(model, held))
        stuck, moved = held_unread(held, unread), held_moved(held, rows, cls)
        if getattr(args, "preview", False):
            return out(ok=True, preview={"do": "qbit-space-resume",
                                         "rows": _resume_preview(held, rows, stuck, moved, SPACE_PAUSE_STOPPED)})
        go, dropped, waiting = held_split(held, rows, stuck | moved, SPACE_PAUSE_STOPPED, SPACE_PAUSE_FINISHED)
        sent, failed, off, unsure = [], [], [], []
        if go:
            batch = f"sp{now():%Y%m%d%H%M%S}{os.urandom(2).hex()}"
            sent, failed, off = _pause_send(cls, paths, qbit_writes_conf(model)["kinds"], _ActJournal(
                jpath, f"Space pause: start {plural_n(len(go), 'torrent')} again (Start the torrents paused for low space… on "
                       "To fix)"), "space", 1, go, "space-resume", rows, batch, held, unsure)
        for h in dropped:
            held.pop(h, None)
        for h in sent:
            held.pop(h, None)
        gone = _drop_moved(held, moved)
        write_json_atomic(state_path(model, SPACE_PAUSE_STATE), st, indent=1)
    msg = f"started {plural_n(len(sent), 'torrent')} space-pause had stopped"
    if dropped:
        msg += f"; {len(dropped)} no longer held (gone, finished or started by hand)"
    msg += gone
    return out(ok=True, message=msg + _resume_left_words(rows, held, failed, off, stuck, unread, waiting, unsure))


def _drop_moved(held, moved):
    """Start them now takes the torrents of a client whose address changed off the list -> the words that say so"""
    if not moved:
        return ""
    msg = (f"; {len(moved)} no longer held: the address of {pause_clients_words(moved, {}, held)} changed since they were "
           "stopped. If the old server still runs, start them there")
    for h in moved:
        held.pop(h, None)
    return msg


def _resume_preview(held, rows, stuck, moved, stopped):
    """Start them now's confirm rows: each held torrent, whether it is started, and why not"""
    prow = []
    for h in sorted(held)[:QBIT_WRITES_HARD_MAX * 10]:
        t = None if h in stuck else _held_row(rows, held, h)
        ok = t is not None and str(t.get("state")) in stopped and not held[h].get("by_hand")
        kind = str(held[h].get("client") or "qbit")
        prow.append(dict(qbit_summary(t or {"hash": h, "name": held[h].get("name"), "client": held[h].get("client")}),
                         ok=ok, why="" if ok else
                         f"{DL_CLIENT_LABELS.get(kind, kind)} can't be read now: left held" if h in stuck else
                         "not found, and the client's address changed since: only taken off the list. If the old server "
                         "still runs, start it there" if h in moved else
                         "not in the torrent client now" if t is None else
                         "started by hand since: left alone" if held[h].get("by_hand") else
                         f"not stopped now ({str(t.get('state'))[:20]}): left alone"))
    return prow


def _resume_left_words(rows, held, failed, off, stuck, unread, waiting=(), unsure=()):
    """what Start them now left stopped, naming each client (its refusal, its writes off, or it can't be read), and
    what can't be started yet or gave no answer"""
    msg = ""

    def by(hs):
        return pause_clients_words(hs, rows, held)
    if failed:
        msg += f"; {by(failed)} refused {len(failed)}: start them there"
    if off:
        msg += f"; {len(off)} left stopped: {by(off)}'s writes are off (turn them on, or start them there)"
    if stuck:
        msg += f"; {len(stuck)} left held: " + "; ".join(sorted(unread.values()))[:200]
    if waiting:
        msg += f"; {len(waiting)} can't be started yet (being checked or moved, or in error): look in {by(waiting)}"
    if unsure:
        msg += f"; no answer from {by(unsure)} for {len(unsure)}: left held, look there"
    return msg


# ================================================================= qbit-category (qbit_writes.category_moves)
# qbit_manage's cat_change: a finished torrent in one category moves to another the owner's rule names (say radarr ->
# radarr-seeding), once the arr has imported it. The one write is torrents/setCategory (hashes, category) through
# QbitWriter(category_ok=True), journaled as qbit-category-move under one batch (To fix offers Undo: the old category
# back). Refused for a torrent an arr still has in its queue (it would lose it), one not finished, a category
# qBittorrent doesn't have (never created), and wherever category_move_block says the files could move or are shared
# (a cross-seed keeps its category: with Automatic Torrent Management on, qBittorrent moves the files to the new
# category's folder). Report only until qbit_writes.category_moves.enabled, qbit_writes.enabled and
# service.jobs.qbit-category.apply.
CATEGORY_MOVES_DEFAULTS = {"enabled": False, "rules": [], "min_hours": 1}
CATEGORY_RULE_KEYS = ("from", "to", "min_hours", "trackers")


def category_moves_conf_errors(cm):
    if cm is None:
        return []
    if not isinstance(cm, dict):
        return ['qbit_writes.category_moves must be {"enabled": false, "rules": [{"from": "radarr", "to": '
                '"radarr-seeding"}]}']
    errs = []
    bad = [k for k in cm if not k.startswith("_") and k not in CATEGORY_MOVES_DEFAULTS]
    if bad:
        errs.append(f"unknown qbit_writes.category_moves key(s) {sorted(bad)}")
    if "enabled" in cm and not isinstance(cm["enabled"], bool):
        errs.append("qbit_writes.category_moves.enabled must be true or false")
    mh = cm.get("min_hours")
    if mh is not None and not (_plain_int(mh) and mh <= 8760):
        errs.append("qbit_writes.category_moves.min_hours is a whole number of hours, 0 to 8760")
    rules = cm.get("rules", [])
    if not isinstance(rules, list) or len(rules) > 50:
        return errs + ['qbit_writes.category_moves.rules is a list of up to 50 {"from", "to"} rules']
    froms = []
    for i, r in enumerate(rules):
        if not isinstance(r, dict):
            errs.append(f'qbit_writes.category_moves.rules[{i}] is {{"from": "radarr", "to": "radarr-seeding"}}')
            continue
        badr = [k for k in r if not k.startswith("_") and k not in CATEGORY_RULE_KEYS]
        if badr:
            errs.append(f"qbit_writes.category_moves.rules[{i}]: unknown key(s) {sorted(badr)}")
        for k in ("from", "to"):
            v = r.get(k)
            if not (isinstance(v, str) and _QB_CATEGORY.match(v) and ".." not in v):
                errs.append(f"qbit_writes.category_moves.rules[{i}].{k} is one qBittorrent category")
        if r.get("from") == r.get("to"):
            errs.append(f"qbit_writes.category_moves.rules[{i}]: from and to are the same")
        if not r.get("trackers"):
            froms.append(r.get("from"))
        if r.get("min_hours") is not None and not (_plain_int(r["min_hours"]) and r["min_hours"] <= 8760):
            errs.append(f"qbit_writes.category_moves.rules[{i}].min_hours is a whole number of hours, 0 to 8760")
        tr = r.get("trackers")
        if tr is not None and not (isinstance(tr, list) and all(isinstance(x, str) and re.match(
                r"^[A-Za-z0-9][A-Za-z0-9.-]{0,252}\Z", x) for x in tr)):
            errs.append(f"qbit_writes.category_moves.rules[{i}].trackers is a list of tracker hosts")
    dup = sorted({f for f in froms if isinstance(f, str) and froms.count(f) > 1})
    if dup:
        errs.append(f"qbit_writes.category_moves.rules: {dup} listed twice with no trackers to tell them apart")
    return errs


def category_moves_conf(model_or_c):
    c = model_or_c.c if hasattr(model_or_c, "c") else (model_or_c or {})
    q = c.get("qbit_writes") if isinstance(c.get("qbit_writes"), dict) else {}
    cm = q.get("category_moves") if isinstance(q.get("category_moves"), dict) else {}
    out = dict(CATEGORY_MOVES_DEFAULTS, **{k: v for k, v in cm.items() if not k.startswith("_")})
    if category_moves_conf_errors(cm):
        out = dict(CATEGORY_MOVES_DEFAULTS)
    out["rules"] = [r for r in out.get("rules") or [] if isinstance(r, dict)]
    out["enabled"] = out.get("enabled") is True and qbit_writes_conf(c)["any"]
    return out


def category_rule_for(t, rules):
    """the first rule whose `from` is the torrent's category (and, when it lists trackers, whose tracker it is)"""
    cat = str(t.get("category") or "")
    host = _tracker_host(t.get("tracker")) or ""
    for r in rules:
        if r.get("from") != cat:
            continue
        trs = [str(x).lower() for x in r.get("trackers") or []]
        if trs and not any(host == x or host.endswith("." + x) for x in trs):
            continue
        return r
    return None


def category_moves_circle(rules):
    """"" or the circle these rules send a torrent round in ("radarr → seed → radarr"): it would move again at every
    run, for ever. Followed with category_rule_for itself, for each tracker the rules name and for any other. A saved
    circle isn't a config error (every page and job would stop on it): the job moves nothing and says why"""
    rules = [r for r in rules if isinstance(r, dict)] if isinstance(rules, list) else []
    hosts = {""} | {x.lower() for r in rules for x in (r.get("trackers") if isinstance(r.get("trackers"), list) else ())
                    if isinstance(x, str)}
    for host in sorted(hosts):
        for start in sorted({r["from"] for r in rules if isinstance(r.get("from"), str)}):
            way = [start]
            while True:
                r = category_rule_for({"category": way[-1], "tracker": host}, rules)
                if r is None or not isinstance(r.get("to"), str):
                    break
                way.append(r["to"])
                if way[-1] in way[:-1]:
                    return " → ".join(way[way.index(way[-1]):])
    return ""


def category_moves_circle_words(rules):
    """the same as a sentence, or an empty string"""
    way = category_moves_circle(rules)
    return (f"the rules go in a circle ({way}): each run would move the same torrents again. Take one of them out of "
            "qbit_writes.category_moves.rules") if way else ""


def category_moves_plan(snap, conf, tracked, cats, now_ts, labels=None, kinds=("qbit",), tracked_why=()):
    """-> rows [qbit_summary + ok, why, frm, to] for every torrent a rule matches, each checked now. cats:
    the qBittorrent named qbit's categories; labels: {id: [label]} for Deluge and rTorrent, and {id: categories} for
    every other qBittorrent server (None: unread); kinds: the client ids moved in"""
    rows = []
    for h, t in sorted((snap.get("torrents") or {}).items(), key=lambda kv: -(_qb_float(kv[1].get("added_on")) or 0)):
        r = category_rule_for(t, conf["rules"])
        if r is None or t.get("ignored"):
            continue
        row = dict(qbit_summary(t), frm=r["from"], to=r["to"], ok=False, why="")
        mh = r.get("min_hours") if _plain_int(r.get("min_hours")) else conf["min_hours"]
        ago = hours_since_finished(t, now_ts)
        kind, cid = t.get("client_kind") or "qbit", tid(t)
        have = cats if cid == "qbit" else (labels or {}).get(cid)
        if t.get("also_in"):
            row["why"] = "in two torrent clients at once"
        elif torrent_can(kind, "category"):
            row["why"] = torrent_can(kind, "category")
        elif cid not in kinds:
            row["why"] = f"{snap_label(snap, cid)}'s writes are off"
        elif (t.get("progress") or 0) < 1:
            row["why"] = "not finished"
        elif tracked is None:
            row["why"] = f"{queue_unread_words(tracked_why)}, so it may still be waiting to import"
        elif h in tracked:
            row["why"] = "an app still has it in its queue (not imported yet): moving it would lose it"
        elif have is None:
            row["why"] = f"{DL_CLIENT_LABELS[kind]}'s {'categories' if kind == 'qbit' else 'labels'} can't be read"
        elif r["to"] not in have:
            row["why"] = (f"{DL_CLIENT_LABELS[kind]} has no {'category' if kind == 'qbit' else 'label'} {r['to']!r} "
                          "(this tool never makes one)")
        elif mh and ago is None:
            row["why"] = f"when it finished is unknown (min_hours is {mh}; 0 moves without that wait)"
        elif mh and ago < mh:
            row["why"] = f"finished less than {mh} h ago"
        else:
            row["why"] = torrent_category_block(t, snap, r["to"])
            row["ok"] = not row["why"]
        rows.append(row)
    return rows


def cmd_qbit_category(model, args):
    with _run_lock(state_path(model, "qbit-category.lock"), wait=30) as mine:
        if not mine:
            die("qbit-category is running now (another run holds its lock)")
        return qbit_category_run(model, bool(args.apply))


def qbit_category_run(model, apply, snap=None, clients=None, tracked=None, now_ts=None):
    """move each finished torrent a rule matches to the rule's category; without apply it only reports. snap,
    clients, tracked (the arrs' queue download ids; None: unread), now_ts: stand-ins for the tests. -> 0"""
    conf, qw, tracked_why = category_moves_conf(model), qbit_writes_conf(model), []
    if apply and not conf["enabled"]:
        die("category moves are off (qbit_writes.category_moves.enabled, and a torrent client's writes): nothing was "
            "sent")
    if not conf["rules"]:
        print("qbit-category: no rules (qbit_writes.category_moves.rules): nothing to do")
        return 0
    why = category_moves_circle_words(conf["rules"])
    if why:
        print(f"qbit-category: nothing was moved: {why}")
        return 0
    if snap is None:
        if clients is None:
            clients = connect(model)
        snap = qbit_snapshot(model, clients)
        tracked = arr_queue_ids(clients, model, why=tracked_why)
    on = torrent_snap_check(snap, qw, apply)
    qb = snap["clients"].get("qbit")
    cats, labels = None, {}
    if qb is not None:
        try:
            cats = qb_shape(qb.get("torrents/categories"), dict, "torrents/categories")
        except (QbitError, PermissionError):
            cats = None
    for k in ("deluge", "rtorrent"):
        if k in on:
            try:
                labels[k] = snap["clients"][k].labels()
            except (QbitError, PermissionError, AttributeError):
                labels[k] = None
    for k in on:                                   # every other qBittorrent server: its own categories
        if k != "qbit" and id_kind(k) == "qbit":
            try:
                labels[k] = qb_shape(snap["clients"][k].get("torrents/categories"), dict, "torrents/categories")
            except (QbitError, PermissionError):
                labels[k] = None
    rows = category_moves_plan(snap, conf, tracked, cats, time.time() if now_ts is None else now_ts, labels=labels,
                               kinds=tuple(on), tracked_why=tracked_why)
    ok = [r for r in rows if r["ok"]]
    cap = qw["max_per_confirm"]
    go = ok[:cap]
    more = f" ({len(ok) - cap} more next run: qbit_writes.max_per_confirm {cap})" if len(ok) > cap else ""
    for r in rows:
        if not r["ok"]:
            print(f"  LEAVE {redact(r['name'])[:100]} ({r['frm']} -> {r['to']}): {r['why'][:160]}")
    if not go:
        print("qbit-category: no finished torrent to move now")
        return 0
    if not apply:
        print(f"qbit-category: would move {plural_n(len(go), 'torrent')}{more} (report only)")
        for r in go:
            print(f"  MOVE  {redact(r['name'])[:100]}: {r['frm']} -> {r['to']}")
        return 0
    batch = f"qb{now():%Y%m%d%H%M%S}{os.urandom(2).hex()}"
    jpath = state_path(model, "journals", f"actions-{now():%Y%m%d}.jsonl")
    tw = TorrentWriters(snap, _ActJournal(jpath, f"{torrent_writes_words(qw)}: category moves (scheduled): "
                                                 f"{plural_n(len(go), 'torrent')}"), cap, on, category_ok=True)
    n, failed = 0, []
    ts = snap.get("torrents") or {}
    for r in go:
        t = ts.get(r["hash"]) or {}
        kind = tid(t)                              # the server it is in: read again and written there alone
        try:                                       # read again right before the send
            fresh = snap["clients"][kind].get("torrents/info", hashes=r["hash"]) or []
            ft = next((x for x in fresh if isinstance(x, dict) and str(x.get("hash") or "").lower() == r["hash"]), None)
        except (QbitError, PermissionError):
            ft = None
        if ft is None:
            why = "it can't be read again in the torrent client now"
        elif str(ft.get("category") or "") != r["frm"] or (ft.get("progress") or 0) < 1:
            why = "its category or progress changed since it was read"
        else:
            t = dict(t, **{k: ft.get(k) for k in ("category", "save_path", "auto_tmm", "content_path") if k in ft})
            why = torrent_category_block(t, snap, r["to"])
        if why:
            failed.append(f"{r['name'][:60]}: {why[:80]}")
            continue
        summ = dict(qbit_summary(t), do="qbit-category-move", batch=batch, category_before=r["frm"],
                    category_to=r["to"], scheduled=True)
        if t.get("category_raw") and t["category_raw"] != r["frm"]:
            summ["category_before_raw"] = t["category_raw"]       # rTorrent: custom1 exactly as it was
        try:
            tw.write(kind, "torrents/setCategory", {"hashes": r["hash"], "category": r["to"]}, summ)
            n += 1
        except QbitError as e:
            failed.append(f"{r['name'][:60]}: {redact(str(e))[:80]}")
    print(f"qbit-category: moved {plural_n(n, 'torrent')}{more}. Undo id: {batch}" +
          (f"; {len(failed)} not moved: {'; '.join(failed[:3])}" if failed else ""))
    return 0


def qbit_candidates(snap, clients, conf, lookups=200, lib=None, model=None):
    """torrent-audit's list of what the qBittorrent buttons would act on (report only): done seeding, unregistered,
    files to skip, trackers to tag, obsolete. Each row is qbit_summary plus why. lib: qbit_library_guard (the root
    folders only, full=False; the button re-checks with the arrs' files); without it nothing is "files_ok" or
    obsolete"""
    out = {"enabled": conf["enabled"], "kinds": list(conf.get("kinds") or ()), "done_seeding": [], "unregistered": [],
           "skip_files": [], "tag_tracker": [], "obsolete": [], "seed_limited": [], "note": ""}
    cls = snap.get("clients") or {}
    qb = cls.get("qbit")
    if not snap.get("ok") or not cls:
        out["note"] = "the torrent clients were not read"
        return out
    globs, prefs = {}, {}
    for k, cl in cls.items():
        try:
            globs[k] = cl.share_limits()
        except (QbitError, PermissionError, AttributeError):
            globs[k] = None
        try:
            prefs[k] = cl.seed_prefs()
        except (QbitError, PermissionError, AttributeError):
            prefs[k] = None
    now_ts = time.time()
    tracked_why = []
    tracked = arr_queue_ids(clients, model, why=tracked_why)
    ctx = {"glob": globs.get("qbit"), "globs": globs, "tracked": tracked, "tracked_why": tracked_why, "conf": conf,
           "qb": qb, "lib": lib,
           "seed_fb": seed_fallback(clients), "quarantine": qbit_quarantine_mode(model) if model is not None else False}
    if tracked is None:
        out["note"] = f"{queue_unread_words(tracked_why)}: nothing listed for removal or the obsolete tag"
    scan = qbit_unreg_scan(snap, qb, lookups, seen=qbit_unreg_load(model) if model is not None else None)
    if scan["skipped"] and not out["note"]:
        out["note"] = (f"{plural_n(len(scan['skipped']), 'idle torrent')} not checked for an unregistered tracker this "
                       "time; the next run goes on with them")
    ctx.update(unreg_outage=qbit_unreg_outages(scan, conf.get("unregistered_outage_share", 0.3)),
               unreg_seen=qbit_unreg_seen(model, scan) if model is not None else {},
               unreg_wait_hours=conf.get("unregistered_wait_hours", 24))
    out["unreg_outages"] = [{"tracker": h, "why": w} for h, w in sorted(ctx["unreg_outage"].items())]
    out["unreg_waiting"] = []
    ts = sorted((t for t in (snap.get("torrents") or {}).values() if not t.get("also_in")),
                key=lambda t: -(t.get("added_on") or 0))
    budget = lookups
    for t in ts:
        if tracked is not None:
            ok, why, extra = qbit_check("qbit-remove-done-files", t, snap, ctx)
            if ok:
                out["done_seeding"].append(dict(qbit_summary(t), files_ok=bool(extra.get("delete_files")), why=why))
            if qbit_check("qbit-tag-obsolete", t, snap, ctx)[0]:
                out["obsolete"].append(qbit_summary(t))
        ok, _, extra = qbit_check("qbit-tag-tracker", t, snap, ctx)
        if ok:
            out["tag_tracker"].append(dict(qbit_summary(t), tag=extra["tags"]))
        # private torrents a ratio or time limit will stop before their goal is met: Seed without limit (hit and run)
        tp = prefs.get(tid(t))
        if t.get("private") is True and qb_has_seed_limit(t, tp) is True and \
                qb_seed_limit_reached(t, tp, now_ts) is False and qbit_check("qbit-unlimit-seed", t, snap, ctx)[0]:
            out["seed_limited"].append(qbit_summary(t))
        if tracked is not None and str(t.get("hash") or "").lower() in scan["unreg"]:
            ok, why, extra = qbit_check("qbit-remove-unreg-files", t, snap, ctx)
            if ok:
                out["unregistered"].append(dict(qbit_summary(t), files_ok=bool(extra.get("delete_files")), why=why,
                                                message=qbit_unregistered(_ctx_client(snap, t, ctx), t["hash"])))
            else:
                out["unreg_waiting"].append(dict(qbit_summary(t), why=why))
        if budget > 0 and (t.get("progress") or 0) < 1:
            budget -= 1
            ok, _, extra = qbit_check("qbit-skip-files", t, snap, ctx)
            if ok:
                out["skip_files"].append(dict(qbit_summary(t), files=[x[2] for x in extra["files"]][:10],
                                              skip_size=extra.get("size")))
    return out


