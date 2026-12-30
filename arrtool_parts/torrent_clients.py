# Part of arrtool.py: arrtool.py runs this file into its own namespace, in the order its PARTS list gives, so
# every part's names are arrtool's (arrtool.X, mock.patch("arrtool.X")). Not a module of its own: don't import it.
# ================================================================= other download clients (readers; writers below)
# Transmission, Deluge and rTorrent answer through qBittorrent's read surface (get() on QB_GET_PATHS, rows in
# qBittorrent's shape), so qbit_snapshot, torrent_keep_reason, the cross-seed check, tracker_errors and the reports
# work with any of them. NZBGet is the Usenet side, next to SABnzbd (usenet-audit, the sweep's sab_guard).
# Each speaks its own RPC, all of it over POST, so each reader class carries an allowlist of read methods and refuses
# anything else before a byte is sent; a redirect of a POST is refused (_NoWriteRedirect). The torrent clients' writes
# are separate classes (TransmissionWriter, DelugeWriter, RTorrentWriter), each with its own exact shapes, made only
# when that client's `writes` switch is on. NZBGet stays read-only.
class TorrentClientError(QbitError):
    """a download client other than qBittorrent could not be read. A QbitError, so every path that fails closed on
    qBittorrent fails closed on these too."""


class TorrentUnprovenError(TorrentClientError, QbitUnsure):
    """no answer, a gateway's, or (1.1.6, X1-6) one that doesn't say the write was done: a write is journaled unknown,
    never ok and never refused. For a read it is a TorrentClientError like any other"""


class TorrentPartialError(TorrentClientError):
    """a write of several calls of which some landed: journaled ok for those, so it is never invisible to Undo.
    hashes: the torrents a landed (or unanswered) call touched; unsure: those of the call that got no answer"""

    def __init__(self, msg, hashes=(), unsure=()):
        super().__init__(msg)
        self.hashes, self.unsure = frozenset(hashes), frozenset(unsure)


DL_CLIENT_LABELS = {"qbit": "qBittorrent", "transmission": "Transmission", "deluge": "Deluge", "rtorrent": "rTorrent",
                    "nzbget": "NZBGet", "sab": "SABnzbd"}
TORRENT_CLIENT_KINDS = ("qbit", "transmission", "deluge", "rtorrent")


# ---------------------------------------------------------------- torrent client ids (several qBittorrents)
# A torrent server is named by its client id: a qBittorrent server's name in the qbit block (block_confs: qbit, qbit2,
# ...; QBIT_SERVER_RX) or another client's kind (transmission, deluge, rtorrent). A snapshot row carries client_kind
# (absent: qBittorrent) and, for a qBittorrent other than "qbit", client_id; snap["clients"] and snap["path_maps"],
# qbit_writes_conf()["kinds"], journal rows' "client" and mover-pause / space-pause's held "client" are keyed by id.
# With one qBittorrent every id is its kind, as before.
def tid(t):
    """the client id of a snapshot row (or a journal or held row's "client"): "qbit" when it names none"""
    t = t if isinstance(t, dict) else {}
    return str(t.get("client_id") or t.get("client_kind") or "qbit")


def id_kind(cid):
    """a client id's kind: "qbit" for every qBittorrent server, else the id itself"""
    cid = str(cid or "qbit")
    return "qbit" if cid.startswith("qbit") else cid


def qbit_ids(c):
    """the qBittorrent servers' ids in the config, in order ([] with no qbit block)"""
    return [x["name"] for x in block_confs(c, "qbit")]


def torrent_ids(c):
    """every torrent server's id in the config: the qBittorrents in order, then Transmission, Deluge and rTorrent"""
    c = getattr(c, "c", c) or {}
    return qbit_ids(c) + [k for k in TORRENT_CLIENT_KINDS[1:] if c.get(k) is not None]


def id_order(cid, ids=()):
    """a sort key for client ids: the config's order (ids), then the kinds' order, then by name"""
    ids = list(ids)
    if cid in ids:
        return (0, ids.index(cid), "")
    k = id_kind(cid)
    return (1, TORRENT_CLIENT_KINDS.index(k) if k in TORRENT_CLIENT_KINDS else 99, str(cid))


def client_label(cid, many=None):
    """a torrent server as a sentence names it: "qBittorrent", "qBittorrent (qbit2)", "Deluge". many: several
    qBittorrents (then the first is "qBittorrent (qbit)" too); None: only a server other than "qbit" is named"""
    cid = str(cid or "qbit")
    k = id_kind(cid)
    lb = DL_CLIENT_LABELS.get(k, k)
    if k == "qbit" and (cid != "qbit" or many):
        return f"{lb} ({cid})"
    return lb


def snap_label(snap, cid):
    """client_label, by the snapshot's own count of qBittorrents"""
    return client_label(cid, bool((snap or {}).get("many_qbit")))


def torrent_block_confs(c):
    """[(id, block)] for every torrent server in the config: each qBittorrent (block_confs), then Transmission,
    Deluge and rTorrent (a dict block each)"""
    c = getattr(c, "c", c) or {}
    return [(x["name"], x) for x in block_confs(c, "qbit")] + \
        [(k, c[k]) for k in TORRENT_CLIENT_KINDS[1:] if isinstance(c.get(k), dict)]


def qbit_server_conf(c, cid):
    """the qbit block's server of this id (block_confs), or None"""
    return block_conf(c, "qbit", str(cid or "qbit"))
# `writes`: that client's turn-on switch for the torrent buttons and jobs (off unless true; the owner sets it with its
# card's danger confirm, never a card field), under qbit_writes' policy
DL_CLIENT_KEYS = {"transmission": {"url", "user_env", "pass_env", "path_map", "torrent_roots", "timeout", "writes"},
                  "deluge": {"url", "pass_env", "path_map", "torrent_roots", "timeout", "writes"},
                  "rtorrent": {"url", "user_env", "pass_env", "path_map", "torrent_roots", "timeout", "writes"},
                  "nzbget": {"name", "url", "user_env", "pass_env", "path_map", "days", "stuck_hours", "timeout"}}
ARR_DL_IMPL = {"qbit": "QBittorrent", "transmission": "Transmission", "deluge": "Deluge", "rtorrent": "RTorrent",
               "nzbget": "Nzbget"}
DL_MAX_BYTES = 256 << 20


def dl_client_conf_errors(c):
    """config problems in the transmission, deluge, rtorrent and nzbget blocks ([] when fine)"""
    errs = []
    for kind, keys, b in [(k, ks, b) for k, ks in DL_CLIENT_KEYS.items()
                          for b in (block_raw(c, k) if k in LIST_OK_SECTIONS else [c.get(k)])]:
        if b is None:
            continue
        schemes = "https?|scgi" if kind == "rtorrent" else "https?"
        if not isinstance(b, dict) or not re.match(rf"^({schemes})://[^/\s]+", str(b.get("url") or ""), re.I):
            errs.append(f'{kind} must be {{"url": "http://host:port"}} plus optional user_env/pass_env (the '
                        f'{DL_CLIENT_LABELS[kind]} login stays in the environment)')
            continue
        envs = sorted(k for k in keys if k.endswith("_env"))
        bad = [k for k in b if not k.startswith("_") and k not in keys]
        if bad:
            errs.append(f"unknown {kind} key(s) {sorted(bad)} (secrets come from environment variables: "
                        f"{', '.join(envs)})")
        for k in envs:
            if b.get(k) is not None and (not isinstance(b[k], str) or not _ENV_NAME.match(b[k])):
                errs.append(f'{kind}.{k} names an environment variable, e.g. "{kind.upper()}_PASS"')
        if kind == "rtorrent" and str(b["url"]).lower().startswith("scgi://"):
            if b.get("user_env") or b.get("pass_env"):
                errs.append("rtorrent: an scgi:// url has no login; drop user_env/pass_env (or use the web "
                            "server's /RPC2 address)")
            try:
                port = urllib.parse.urlsplit(b["url"]).port
            except ValueError:
                port = None
            if port is None:
                errs.append("rtorrent: an scgi:// url needs a port, e.g. scgi://rtorrent:5000")
        pm = b.get("path_map")
        if pm is not None and (not isinstance(pm, dict) or not all(
                isinstance(k, str) and isinstance(v, str) for k, v in pm.items() if not k.startswith("_"))):
            errs.append(f'{kind}.path_map must map paths, e.g. {{"/downloads": "/mnt/user/data/torrents"}}')
        tr = b.get("torrent_roots")
        if tr is not None and not (isinstance(tr, list) and all(isinstance(x, str) and x.strip() for x in tr)):
            errs.append(f'{kind}.torrent_roots is a list of folders here, e.g. ["/mnt/user/data/torrents"]')
        if "writes" in b and not isinstance(b["writes"], bool):
            errs.append(f"{kind}.writes must be true or false (its card's Turn … buttons on… sets it)")
        for k in ("timeout", "days", "stuck_hours"):
            v = b.get(k)
            if v is not None and (isinstance(v, bool) or not isinstance(v, (int, float)) or v <= 0):
                errs.append(f"{kind}.{k} must be a number above 0")
    return errs


# scheme://user:password@host...: to the last @ before the host, as a password pasted unescaped may hold / or @
_DL_URL_LOGIN = re.compile(r"(?i)^([a-z][a-z0-9+.-]*://)(.*)@([^@/?#]*(?:[/?#][^@]*)?)\Z")


class _ReadOnlyDl:
    """POST-only RPC plumbing shared by the clients below. Nothing here writes: every call goes through _allowed()."""
    what = "download client"
    READ_METHODS = frozenset()
    BASIC_AUTH = True

    def __init__(self, url, user=None, password=None, timeout=20, opener=None):
        import base64
        self.url, self.url_login = str(url).rstrip("/"), False
        m = _DL_URL_LOGIN.match(self.url)
        if m:
            # a login in the url is never sent (urllib would take it for the host name, and its errors would show
            # the password): the url is kept without it, and every call refuses until it moves to user_env/pass_env
            for sec in (m.group(2), m.group(2).partition(":")[2]):
                add_secret(sec)
            self.url, self.url_login = m.group(1) + m.group(3), True
        self.timeout = timeout
        self.opener = opener or named_opener(_NoWriteRedirect)
        self.password, self.auth, self.login_failed = password, None, None
        if password:
            add_secret(password)
        if self.BASIC_AUTH and (user or password):
            tok = base64.b64encode(f"{user or ''}:{password or ''}".encode()).decode()
            add_secret(tok)
            self.auth = "Basic " + tok

    def _allowed(self, method):
        if method not in self.READ_METHODS:
            raise PermissionError(f"{self.what} {method} is not on the read-only allowlist")

    def _post(self, url, body, headers):
        """-> (bytes, response headers). An HTTPError passes through for the caller; anything else that goes wrong
        is a TorrentClientError."""
        self._no_url_login()
        req = urllib.request.Request(url, data=body, headers=headers, method="POST")
        try:
            with self.opener.open(req, timeout=self.timeout) as r:
                raw = r.read(DL_MAX_BYTES + 1)
                hdrs = r.headers
        except urllib.error.HTTPError:
            raise
        except (urllib.error.URLError, http.client.HTTPException, OSError, ValueError) as e:
            raise TorrentUnprovenError(f"{self.what} not reachable: {redact(str(e))[:150]}") from None
        if len(raw) > DL_MAX_BYTES:
            raise TorrentUnprovenError(f"{self.what}: answer larger than {DL_MAX_BYTES >> 20} MiB")
        return raw, hdrs

    def _json(self, raw, method):
        try:
            return json.loads(raw)
        except ValueError:
            err = TorrentClientError if web_page(raw) else TorrentUnprovenError
            raise err(f"{self.what} {method}: " + not_json_hint("POST", method, raw)[:150]) from None

    def _http_error(self, method, e):
        if write_outcome(e) == "unknown":
            return TorrentUnprovenError(f"{self.what} {method}: HTTP {e.code}")
        if e.code in (401, 403):
            self.login_failed = f"HTTP {e.code}"
        why = f" ({e.msg})" if 300 <= e.code < 400 and "refused" in str(e.msg or "") else ""
        return TorrentClientError(f"{self.what} {method}: HTTP {e.code}{why}")

    def _no_url_login(self):
        if self.url_login:
            raise TorrentClientError(f"{self.what}: the url holds a login (user:password@); this tool never sends "
                                     "it: give the user and password in user_env and pass_env, the url without them")

    def _not_banned(self):
        self._no_url_login()
        if self.login_failed:
            raise TorrentClientError(f"{self.what} login failed earlier ({self.login_failed}); not retried")


def _dl_state(done, active_dl, active_up, paused=False, checking=False, queued=False, meta=True):
    """a client's own state -> qBittorrent's words, which queue-clean's stall rules read"""
    if checking:
        return "checkingUP" if done else "checkingDL"
    if paused:
        return "pausedUP" if done else "pausedDL"
    if queued:
        return "queuedUP" if done else "queuedDL"
    if done:
        return "uploading" if active_up else "stalledUP"
    if not meta:
        return "metaDL"
    return "downloading" if active_dl else "stalledDL"


def _ratio(x):
    """a ratio the client can't compute (-1, -2) is 0: below any seed target, so the torrent stays"""
    return x if isinstance(x, (int, float)) and not isinstance(x, bool) and x >= 0 else 0


def _finished_at(x):
    """when the client says a torrent finished (epoch seconds), or None: 0 and -1 mean it never did, or it isn't known"""
    return x if isinstance(x, (int, float)) and not isinstance(x, bool) and x > 0 else None


class _TorrentReader(_ReadOnlyDl):
    """qBittorrent's read surface (QB_GET_PATHS) over another client's RPC: the one interface every torrent path
    in this tool reads through"""

    def get(self, path, **params):
        if path not in QB_GET_PATHS:
            raise PermissionError(f"{self.what} {path} is not on the read-only allowlist")
        if path in ("app/version", "app/webapiVersion"):
            return self.version()
        if path == "transfer/info":
            return {"connection_status": self.connection_status(), "up_rate_limit": None}
        if path == "torrents/info":
            return self.torrents()
        h = str(params.get("hash") or "").lower()
        if path == "torrents/files":
            return self.files(h)
        if path == "torrents/trackers":
            return self.trackers(h)
        return [] if path == "torrents/tags" else {}

    def connection_status(self):
        return "connected"

    def preferences(self):
        return {}

    def share_limits(self):
        """{"ratio", "minutes", "action"} the client stops (or removes) torrents at, or None when not read"""
        return None


class TransmissionClient(_TorrentReader):
    """Transmission RPC (Transmission's docs/rpc-spec.md): JSON POSTs to /transmission/rpc. The first answer is HTTP 409 carrying
    X-Transmission-Session-Id; the same request goes once more with that header. Login: HTTP Basic.
    This is the legacy RPC (method names like torrent-get, camelCase fields). Transmission 4.1's rpc-spec marks it
    deprecated in favor of JSON-RPC 2.0 with snake_case names; 4.x still answers it. Move when a release drops it."""
    what = "Transmission"
    READ_METHODS = frozenset({"session-get", "session-stats", "torrent-get"})
    FIELDS = ["hashString", "name", "status", "percentDone", "isPrivate", "downloadDir", "uploadRatio", "secondsSeeding",
              "totalSize", "leftUntilDone", "addedDate", "doneDate", "activityDate", "labels", "error", "errorString",
              "rateDownload", "rateUpload", "peersSendingToUs", "metadataPercentComplete", "trackerStats",
              # its own seed limits (Seed without limit and the seed-goal checks): 0 the session's, 1 its own, 2 none
              "seedRatioMode", "seedRatioLimit", "seedIdleMode", "seedIdleLimit"]
    SESSION_KEYS = ("version", "rpc-version", "seedRatioLimit", "seedRatioLimited", "idle-seeding-limit",
                    "idle-seeding-limit-enabled", "download-dir")
    # a name Transmission before 4.1 writes differently on disk: a reserved character is "_", a space or dot at an
    # end is cut, a Windows device name gets a "_" in front (seen on 4.0.6; 4.1.4 keeps every name)
    DISK_NAME_RX = re.compile(r'[<>:"/\\|?*\x00-\x1f\x7f\ufffd\ud800-\udfff]|\A\s|[\s.]\Z|'
                              r"\A(?:con|prn|aux|nul|clock\$|com\d|lpt\d)(?:\.|\Z)", re.I)

    def __init__(self, url, **kw):
        super().__init__(url, **kw)
        self.arr_categories = ()          # the categories the arrs' own Transmission clients use (qbit_snapshot)
        # the RPC base the arrs ask for (/transmission) or the web UI's address (/transmission/web/) pasted as the url:
        # the RPC is under the same /transmission
        base = re.sub(r"/transmission(?:/web)?\Z", "", self.url)
        self.rpc = self.url if self.url.endswith("/rpc") else base + "/transmission/rpc"
        self.session_id = None

    def call(self, method, **arguments):
        self._allowed(method)
        return self._call(method, arguments)

    def _call(self, method, arguments):
        """one RPC, sent as is: call() (the read allowlist) and TransmissionWriter (its write gate) are the only
        callers"""
        self._not_banned()
        body = json.dumps({"method": method, "arguments": arguments}).encode()
        for attempt in (0, 1):
            h = {"Content-Type": "application/json", "Accept": "application/json"}
            if self.auth:
                h["Authorization"] = self.auth
            if self.session_id:
                h["X-Transmission-Session-Id"] = self.session_id
            try:
                raw, _ = self._post(self.rpc, body, h)
            except urllib.error.HTTPError as e:
                sid = (e.headers or {}).get("X-Transmission-Session-Id") if e.code == 409 else None
                if sid and attempt == 0:
                    self.session_id = sid
                    continue
                raise self._http_error(method, e) from None
            d = self._json(raw, method)
            if not isinstance(d, dict) or "result" not in d:
                raise TorrentUnprovenError(f"Transmission {method}: not a Transmission answer")
            if d["result"] != "success":
                why = d["result"]
                raise TorrentClientError(f"Transmission {method}: {redact(str(why))[:100]}")
            return d.get("arguments") or {}
        raise TorrentClientError(f"Transmission {method}: refused the session id twice")

    def session(self):
        s = self.call("session-get", fields=list(self.SESSION_KEYS))
        return {k: s.get(k) for k in self.SESSION_KEYS if k in s}

    def version(self):
        return self.session().get("version")

    def _torrent_get(self, fields, ids=None):
        args = {"fields": list(fields)}
        if ids is not None:
            args["ids"] = list(ids)
        ts = self.call("torrent-get", **args).get("torrents")
        if not isinstance(ts, list):
            raise TorrentClientError("Transmission torrent-get did not return a list")
        return ts

    def torrents(self):
        rows = [self._row(t) for t in self._torrent_get(self.FIELDS) if isinstance(t, dict) and t.get("hashString")]
        for r in rows:
            r["category"] = self._category(split_labels(r)) or r["category"]
        self._disk_names(rows)
        return rows

    def _category(self, labels):
        """1.1.8 (X1-3): which label is the category: one an arr's download client is set to use (the arrs send their
        labels in no fixed order), else the first; None without labels"""
        for c in self.arr_categories:
            hit = next((x for x in labels if x.lower() == c.lower()), None)
            if hit:
                return hit
        return labels[0] if labels else None

    def _disk_names(self, rows):
        """1.1.8 (X1-7): content_path from the torrent's own file list where its name may not be the one on disk
        (DISK_NAME_RX). A list that can't be read, is missing or names no one top file or folder fails the whole
        read: a path guessed from the name could hide a shared file. A magnet without its metadata has no files yet"""
        odd = [r for r in rows if r["content_path"] and self.DISK_NAME_RX.search(str(r["name"]))]
        if not odd:
            return
        tops = {}
        for t in self._torrent_get(["hashString", "files"], ids=[r["hash"] for r in odd]):
            if isinstance(t, dict):
                tops[str(t.get("hashString") or "").lower()] = {
                    str(f.get("name") or "").split("/", 1)[0] for f in t.get("files") or [] if isinstance(f, dict)}
        for r in odd:
            top = tops.get(r["hash"]) or set()
            if len(top) == 1 and min(top) not in ("", ".", ".."):
                r["content_path"] = f"{r['save_path']}/{min(top)}"
            elif r["has_metadata"]:
                raise TorrentClientError("Transmission torrent-get gave no usable file list for a torrent whose name may "
                                         "differ on disk")

    @staticmethod
    def _row(t):
        meta = t.get("metadataPercentComplete", 1)
        meta = meta if isinstance(meta, (int, float)) else 0
        done = (t.get("percentDone") or 0) >= 1 and meta >= 1
        st, err, es = t.get("status"), t.get("error") or 0, str(t.get("errorString") or "")
        state = _dl_state(done, (t.get("rateDownload") or 0) > 0, (t.get("rateUpload") or 0) > 0, paused=st == 0,
                          checking=st in (1, 2), queued=st in (3, 5), meta=meta >= 1)
        if err == 3:
            state = "missingFiles" if re.search(r"no data found|no such file|not found", es, re.I) else "error"
        ddir, name = str(t.get("downloadDir") or "").rstrip("/"), t.get("name")
        labels = [x for x in t.get("labels") or [] if isinstance(x, str) and x]
        trk = next((x.get("announce") for x in t.get("trackerStats") or [] if isinstance(x, dict) and
                    x.get("lastAnnounceSucceeded")), "")
        priv = t.get("isPrivate")
        return {"hash": str(t["hashString"]).lower(), "name": name, "state": state, "progress": t.get("percentDone"),
                "private": priv if isinstance(priv, bool) and meta >= 1 else None, "tracker": trk or "",
                "category": labels[0] if labels else (ddir.rsplit("/", 1)[-1] or None if ddir else None),
                "save_path": ddir, "content_path": f"{ddir}/{name}" if ddir and name else None,
                "ratio": _ratio(t.get("uploadRatio")), "seeding_time": t.get("secondsSeeding"),
                "size": t.get("totalSize"), "amount_left": t.get("leftUntilDone"), "added_on": t.get("addedDate"),
                "completion_on": _finished_at(t.get("doneDate")),
                "last_activity": t.get("activityDate") or None, "num_seeds": t.get("peersSendingToUs"),
                "dlspeed": t.get("rateDownload"), "upspeed": t.get("rateUpload"), "has_metadata": meta >= 1,
                # Transmission 4's labels are its tags (the arrs add their category as one, in any place)
                "tags": ", ".join(labels),
                # its seed limits as qBittorrent words them (-2 the session's, -1 none); no seeding-time limit
                "ratio_limit": TransmissionClient._limit(t.get("seedRatioMode"), t.get("seedRatioLimit")),
                "seeding_time_limit": -1,
                "inactive_seeding_time_limit": TransmissionClient._limit(t.get("seedIdleMode"), t.get("seedIdleLimit"))}

    @staticmethod
    def _limit(mode, value):
        """seedRatioMode / seedIdleMode and their limit -> qBittorrent's form: -2 the session's, -1 none, the limit;
        None when unread"""
        if mode == 0:
            return -2
        if mode == 2:
            return -1
        if mode == 1 and isinstance(value, (int, float)) and not isinstance(value, bool) and value >= 0:
            return value
        return None

    def trackers(self, h):
        ts = self._torrent_get(["hashString", "trackerStats", "error", "errorString"], ids=[h])
        if not ts:
            return []
        t, out = ts[0], []
        rows = [x for x in t.get("trackerStats") or [] if isinstance(x, dict)]
        # 1.1.8 (X1-5): a tier has one tracker in use; its others are backups, which carry no answer of their own. The
        # answer shown on the one in use may be a backup's (Transmission moves on after a refusal and keeps the
        # words), so a backup is left out only when it is the same tracker (host); else it counts as not asked yet
        hosts = {x.get("tier"): _tracker_host(x.get("announce")) for x in rows if x.get("isBackup") is not True}
        for x in rows:
            if x.get("isBackup") is True and hosts.get(x.get("tier")) and \
                    hosts[x.get("tier")] == _tracker_host(x.get("announce")):
                continue
            ok = x.get("lastAnnounceSucceeded")
            out.append({"url": str(x.get("announce") or ""), "status": 2 if ok else 4 if x.get("hasAnnounced") else 1,
                        "msg": str(x.get("lastAnnounceResult") or "")})
        if not out and t.get("error") in (1, 2) and t.get("errorString"):
            out.append({"url": "(transmission)", "status": 4, "msg": str(t["errorString"])})
        return out

    def files(self, h):
        ts = self._torrent_get(["hashString", "files", "fileStats"], ids=[h])
        if not ts:
            return []
        fs, st = ts[0].get("files") or [], ts[0].get("fileStats") or []
        return [{"name": f.get("name"), "size": f.get("length"),
                 "priority": 1 if (st[i].get("wanted", True) if i < len(st) else True) else 0} for i, f in enumerate(fs)]

    LINT_KEYS = ("start-added-torrents", "rename-partial-files", "incomplete-dir-enabled", "seedRatioLimited",
                 "seedRatioLimit", "download-dir")

    def lint_settings(self):
        """the session settings torrent_client_lint reads (session-get: read-only)"""
        s = self.call("session-get", fields=list(self.LINT_KEYS))
        return {k: s.get(k) for k in self.LINT_KEYS if k in s}

    def seed_prefs(self):
        """the session's seed limits in qBittorrent's app/preferences words (qb_seed_limit_reached reads them for a
        torrent whose own limit is -2, the session's)"""
        s = self.session()
        return {"max_ratio_enabled": s.get("seedRatioLimited") is True, "max_ratio": s.get("seedRatioLimit"),
                "max_seeding_time_enabled": False,
                "max_inactive_seeding_time_enabled": s.get("idle-seeding-limit-enabled") is True,
                "max_inactive_seeding_time": s.get("idle-seeding-limit")}

    def share_limits(self):
        s = self.session()
        return {"ratio": s.get("seedRatioLimit") if s.get("seedRatioLimited") else None, "minutes": None,
                "idle_minutes": s.get("idle-seeding-limit") if s.get("idle-seeding-limit-enabled") else None,
                "action": "stop"}


def split_labels(t):
    """a row's labels in the client's order (_qb_tags gives a set)"""
    return [x.strip() for x in str(t.get("tags") or "").split(",") if x.strip()]


def torrent_categories(t):
    """1.1.8 (X1-3): every name an Ignored category may match, lower case: the category and, in Transmission, each
    label, because its category is one label among others and the arrs send them in no fixed order"""
    names = [str(t.get("category") or "").strip()]
    if t.get("client_kind") == "transmission":
        names += split_labels(t)
    return {x.lower() for x in names if x}


def _byte_count(v):
    """a whole number of bytes, of any size (_plain_int stops at 2 GB)"""
    return isinstance(v, int) and not isinstance(v, bool) and v >= 0


class DelugeClient(_TorrentReader):
    """Deluge Web UI JSON-RPC (POST /json): auth.login with the web password (a _session_id cookie), then
    web.update_ui for the list, core.get_torrent_status for one torrent. The web UI must already be connected to its
    daemon: this tool never calls web.connect."""
    what = "Deluge"
    BASIC_AUTH = False
    READ_METHODS = frozenset({"auth.login", "web.connected", "web.update_ui", "core.get_torrents_status",
                              "core.get_torrent_status", "core.get_config_values", "daemon.get_version",
                              "daemon.info", "label.get_labels", "label.get_options"})
    KEYS = ["name", "hash", "state", "progress", "private", "save_path", "download_location", "ratio", "seeding_time",
            "total_size", "total_wanted", "time_added", "completed_time", "label", "tracker_status", "tracker_host", "total_remaining",
            "num_seeds", "download_payload_rate", "upload_payload_rate", "is_finished", "message",
            "time_since_transfer", "stop_at_ratio", "stop_ratio"]
    CONFIG_KEYS = ["stop_seed_at_ratio", "stop_seed_ratio", "remove_seed_at_ratio", "share_ratio_limit"]

    def __init__(self, url, **kw):
        super().__init__(url, **kw)
        self.endpoint = self.url if self.url.endswith("/json") else self.url + "/json"
        self.cookie, self._id, self._daemon_lost = None, 0, False

    DAEMON_LOST = "Deluge's web UI lost its daemon (connect it again in the web UI; this tool never does)"

    def _rpc(self, method, params, write_ok=False):
        if not write_ok:                  # DelugeWriter alone passes write_ok, after its own gate
            self._allowed(method)
        self._id += 1
        h = {"Content-Type": "application/json", "Accept": "application/json"}
        if self.cookie:
            h["Cookie"] = f"_session_id={self.cookie}"
        body = json.dumps({"method": method, "params": params, "id": self._id}).encode()
        try:
            raw, hdrs = self._post(self.endpoint, body, h)
        except urllib.error.HTTPError as e:
            raise self._http_error(method, e) from None
        d = self._json(raw, method)
        if not isinstance(d, dict):
            raise TorrentUnprovenError(f"Deluge {method}: not a JSON object")
        if d.get("error"):
            msg = d["error"].get("message") if isinstance(d["error"], dict) else d["error"]
            raise TorrentClientError(f"Deluge {method}: {redact(str(msg))[:120]}")
        return d.get("result"), hdrs

    def login(self):
        self._not_banned()
        ok, hdrs = self._rpc("auth.login", [self.password or ""])
        cookies = (hdrs.get_all("Set-Cookie") if hasattr(hdrs, "get_all") else [hdrs.get("Set-Cookie")]) or []
        m = re.search(r"_session_id=([^;\s]+)", " ".join(str(c) for c in cookies if c))
        if ok is not True or not m:
            self.login_failed = "refused"
            raise TorrentClientError("Deluge login failed (wrong password?); not retried")
        add_secret(m.group(1))
        self.cookie = m.group(1)
        try:
            connected = self._rpc("web.connected", [])[0]
        except TorrentClientError:
            self.cookie = None
            raise
        if connected is not True:
            self.cookie = None          # the next call logs in and checks again, so it fails with these words too
            raise TorrentClientError("Deluge's web UI is not connected to a daemon (connect it in the web UI; this "
                                     "tool never does)")
        self._daemon_lost = False

    def _daemon_check(self):
        """web.connected (the web UI answers it without its daemon): raises DAEMON_LOST when the daemon is gone;
        nothing when it is back, or when the web UI itself doesn't answer (the caller's own error stands)"""
        try:
            connected = self._rpc("web.connected", [])[0]
        except TorrentClientError:
            return
        if connected is False:
            self._daemon_lost = True
            raise TorrentClientError(self.DAEMON_LOST)
        self._daemon_lost = False

    def call(self, method, *params):
        self._allowed(method)
        if self.cookie is None:
            self.login()
        elif self._daemon_lost and not method.startswith("web."):
            self._daemon_check()        # lost on an earlier call: say so at once, not after another timeout
        try:
            return self._rpc(method, list(params))[0]
        except TorrentClientError as e:
            # a daemon.* or core.* call the web UI passes on to a daemon it lost hangs until the timeout
            if method.startswith(("web.", "auth.")) or "timed out" not in str(e).lower():
                raise
            self._daemon_check()
            raise

    def version(self):
        """daemon.get_version (Deluge 2.x; a live 2.2 answers "Unknown method" to daemon.info, which only 1.3 has)"""
        try:
            return self.call("daemon.get_version")
        except TorrentClientError as e:
            if "unknown method" not in str(e).lower():
                raise
        return self.call("daemon.info")

    def torrents(self):
        res = self.call("web.update_ui", self.KEYS, {})
        if isinstance(res, dict) and res.get("connected") is False:     # then "torrents" is None
            self._daemon_lost = True
            raise TorrentClientError(self.DAEMON_LOST)
        if not isinstance(res, dict) or not isinstance(res.get("torrents"), dict):
            raise TorrentClientError("Deluge web.update_ui did not return a torrent list")
        self._daemon_lost = False
        return [self._row(h, t) for h, t in res["torrents"].items() if isinstance(t, dict)]

    @staticmethod
    def _row(h, t):
        st, name = str(t.get("state") or ""), t.get("name")
        meta = bool(t.get("total_size"))
        pct = t.get("progress") or 0
        done = pct >= 100 or bool(t.get("is_finished"))
        if st in ("Error", "Moving"):
            # 1.1.6 (X1-4): Deluge 2 says 100% in these states whatever is there: what is left says how far it is (not
            # known: not finished)
            left, want = t.get("total_remaining"), t.get("total_wanted")
            ok = _byte_count(left) and _byte_count(want) and want > 0 and 0 <= left <= want
            done = ok and left == 0 and t.get("is_finished") is not False
            pct = 100 if done else min(99.9, 100 * (want - left) / want) if ok else 0
        state = _dl_state(done, (t.get("download_payload_rate") or 0) > 0, (t.get("upload_payload_rate") or 0) > 0,
                          paused=st == "Paused", checking=st == "Checking", queued=st == "Queued", meta=meta)
        if st == "Error":
            state = "missingFiles" if re.search(r"missing|no such file|not found", str(t.get("message") or ""),
                                                re.I) else "error"
        elif st in ("Moving", "Allocating"):
            state = st.lower()
        ts = str(t.get("tracker_status") or "")
        sp = str(t.get("download_location") or t.get("save_path") or "").rstrip("/")
        priv, tst = t.get("private"), t.get("time_since_transfer")
        return {"hash": str(t.get("hash") or h).lower(), "name": name, "state": state,
                "progress": pct / 100, "private": priv if isinstance(priv, bool) and meta else None,
                "tracker": "" if re.match(r"(error|warning)\b", ts, re.I) or QB_UNREGISTERED.search(ts) else
                (t.get("tracker_host") or ts or ""),
                "category": t.get("label") or None, "save_path": sp,
                "content_path": f"{sp}/{name}" if sp and name else None, "ratio": _ratio(t.get("ratio")),
                "seeding_time": t.get("seeding_time"), "size": t.get("total_wanted") or t.get("total_size"),
                "amount_left": t.get("total_remaining"), "added_on": t.get("time_added"),
                "completion_on": _finished_at(t.get("completed_time")),
                "last_activity": time.time() - tst if isinstance(tst, (int, float)) and tst >= 0 else None,
                "num_seeds": t.get("num_seeds"), "dlspeed": t.get("download_payload_rate"),
                "upspeed": t.get("upload_payload_rate"), "has_metadata": meta,
                # its own stop-at-ratio (Deluge copies the daemon's into each torrent when it is added; there is no
                # "the daemon's" for a torrent): qBittorrent's words, -1 none; no seeding-time or inactive limit
                "ratio_limit": (t["stop_ratio"] if isinstance(t.get("stop_ratio"), (int, float)) and
                                not isinstance(t.get("stop_ratio"), bool) else None) if t.get("stop_at_ratio") is True
                else -1 if t.get("stop_at_ratio") is False else None,
                "seeding_time_limit": -1, "inactive_seeding_time_limit": -1}

    def seed_prefs(self):
        """no torrent of Deluge's reads the daemon's limit (each has its own): nothing to look up"""
        return {}

    def labels(self):
        """the Label plugin's labels (a list), or None when the plugin is off or can't be read"""
        try:
            v = self.call("label.get_labels")
        except TorrentClientError:
            if self._daemon_lost:
                raise
            return None
        return [x for x in v if isinstance(x, str)] if isinstance(v, list) else None

    def label_comes_back(self, move, label):
        return False                                       # Deluge keeps its own list of labels: never made here

    def label_options(self, label):
        try:
            v = self.call("label.get_options", label)
        except TorrentClientError:
            if self._daemon_lost:
                raise
            return None
        return v if isinstance(v, dict) else None

    def trackers(self, h):
        t = self.call("core.get_torrent_status", h, ["tracker_status", "tracker_host"]) or {}
        ts = str(t.get("tracker_status") or "")
        if not ts:
            return [{"url": str(t.get("tracker_host") or ""), "status": 1, "msg": ""}] if t else []
        bad = bool(re.match(r"(error|warning)\b", ts, re.I) or QB_UNREGISTERED.search(ts))
        # libtorrent's "skipping tracker announce (unreachable)": qBittorrent 5 says the same words with its 6
        # (unreachable), which is never the tracker error signal; Deluge keeps only this latest message
        unreach = bad and bool(re.search(r"\(unreachable\)", ts, re.I)) and not QB_UNREGISTERED.search(ts)
        # "Announce Sent": waiting for the answer (qBittorrent's 3, updating), not a tracker known to work; a live
        # 2.2.0 says it between a dead tracker's "Error: Connection refused" answers
        sent = bool(re.match(r"announce sent\b", ts, re.I))
        status = QB_TRACKER_UNREACHABLE if unreach else 4 if bad else 3 if sent else 2
        return [{"url": str(t.get("tracker_host") or "(deluge)"), "status": status,
                 "msg": re.sub(r"^(error|warning):\s*", "", ts, flags=re.I) if bad else ts}]

    def files(self, h):
        t = self.call("core.get_torrent_status", h, ["files", "file_priorities"]) or {}
        pr = t.get("file_priorities") or []
        return [{"name": f.get("path"), "size": f.get("size"), "priority": pr[i] if i < len(pr) else 1}
                for i, f in enumerate(t.get("files") or []) if isinstance(f, dict)]

    def all_files(self):
        """1.1.6 (X1-2): {hash: (its save folder, [(path under it, size, priority)])} of every torrent, in one read:
        where the files really are. Deluge's name is only a label: it can be set by hand"""
        d = self.call("core.get_torrents_status", {}, ["files", "file_priorities", "download_location", "save_path"])
        if not isinstance(d, dict):
            raise TorrentClientError("Deluge core.get_torrents_status did not return a torrent list")
        out = {}
        for h, t in d.items():
            t = t if isinstance(t, dict) else {}
            pr = t.get("file_priorities") if isinstance(t.get("file_priorities"), (list, tuple)) else []
            fs = [f if isinstance(f, dict) else {} for f in t.get("files") or []]
            out[str(h).lower()] = (str(t.get("download_location") or t.get("save_path") or ""),
                                   [(f.get("path"), f.get("size"), pr[i] if i < len(pr) else 1)
                                    for i, f in enumerate(fs)])
        return out

    LINT_KEYS = ["add_paused", "stop_seed_at_ratio", "stop_seed_ratio", "remove_seed_at_ratio", "move_completed"]

    def lint_settings(self):
        """the daemon settings torrent_client_lint reads (core.get_config_values: read-only)"""
        c = self.call("core.get_config_values", self.LINT_KEYS) or {}
        return {k: c.get(k) for k in self.LINT_KEYS if isinstance(c, dict) and k in c}

    def share_limits(self):
        c = self.call("core.get_config_values", self.CONFIG_KEYS) or {}
        return {"ratio": c.get("stop_seed_ratio") if c.get("stop_seed_at_ratio") else None, "minutes": None,
                "action": "remove" if c.get("remove_seed_at_ratio") else "stop"}


class RTorrentClient(_TorrentReader):
    """rTorrent XML-RPC, through a web server's /RPC2 (as ruTorrent and the arrs reach it; HTTP Basic login) or
    straight to its SCGI port (scgi://host:port, no login). d.multicall2, f.multicall and t.multicall run whatever
    commands they are handed, so every command string is checked against the getters below as well: d.erase=,
    execute= and the like never leave this class."""
    what = "rTorrent"
    READ_METHODS = frozenset({"system.client_version", "system.api_version", "d.multicall2", "f.multicall",
                              "t.multicall", "d.custom5", "method.get"})
    # read before every d.erase (RTorrentWriter): ruTorrent's erasedata flag, and what runs when a torrent is erased
    ERASED_EVENT = "event.download.erased"
    D_FIELDS = ("d.hash=", "d.name=", "d.state=", "d.is_active=", "d.complete=", "d.size_bytes=", "d.left_bytes=",
                "d.ratio=", "d.custom1=", "d.directory=", "d.base_path=", "d.is_multi_file=", "d.is_private=",
                "d.message=", "d.is_hash_checking=", "d.down.rate=", "d.up.rate=", "d.timestamp.started=",
                "d.peers_complete=", "d.timestamp.finished=", "d.is_meta=")
    # an rTorrent without d.is_meta (it came in 0.9.7) still reads, without it: a magnet's "<HASH>.meta" name is then
    # the only sign it has no metadata yet. One without d.timestamp.finished either: when it finished is unknown
    D_BASE = D_FIELDS[:-1]
    D_OLD = D_BASE[:-1]
    F_FIELDS = ("f.path=", "f.size_bytes=", "f.priority=")
    T_FIELDS = ("t.url=", "t.is_enabled=", "t.success_counter=", "t.failed_counter=")
    # each torrent's trackers inside the one d.multicall2 (a nested t.multicall of the getters above, one fixed
    # string): the row's `tracker` is its working tracker's URL, as qBittorrent's torrents/info gives it
    D_TRACKERS = "t.multicall=," + ",".join(T_FIELDS)
    MULTI = {"d.multicall2": D_FIELDS + (D_TRACKERS,), "f.multicall": F_FIELDS, "t.multicall": T_FIELDS}
    # d.message that is rTorrent's own, not a tracker's (those start "Tracker: ["): the payload is gone or unreadable
    MISSING_RX = re.compile(r"no such file|hash check returned unfinished chunks|missing|could not open", re.I)

    def __init__(self, url, **kw):
        super().__init__(url, **kw)
        sp = urllib.parse.urlsplit(self.url)
        try:
            port = sp.port
        except ValueError:                      # a port out of range or not a number
            port = None
        # an scgi:// url with no port has no default to fall back on: (host, None) would try port 0
        self.scgi = (sp.hostname, port) if sp.scheme.lower() == "scgi" else None
        self.endpoint = self.url if (self.scgi or sp.path not in ("", "/")) else self.url + "/RPC2"
        self._msg, self._hash, self._root, self._nometa = {}, {}, {}, set()

    def _check_params(self, method, params):
        if method == "d.custom5":                      # one torrent's ruTorrent erasedata flag
            if len(params) != 1 or not re.fullmatch(r"[0-9A-F]{40}", str(params[0])):
                raise PermissionError("rTorrent d.custom5 takes one torrent hash")
            return
        if method == "method.get":                     # only the handlers of a torrent being erased
            if tuple(params) != ("", self.ERASED_EVENT):
                raise PermissionError(f"rTorrent method.get: only {self.ERASED_EVENT}")
            return
        fields = self.MULTI.get(method)
        if fields is None:
            if params:
                raise PermissionError(f"rTorrent {method} takes no arguments here")
            return
        if method == "d.multicall2":
            head = tuple(params[:2]) == ("", "main")
        else:
            head = len(params) >= 2 and bool(re.fullmatch(r"[0-9A-Fa-f]{40}", str(params[0]))) and params[1] == ""
        if not head or len(params) < 3 or not all(isinstance(p, str) and p in fields for p in params[2:]):
            raise PermissionError(f"rTorrent {method}: only the read-only getters may be called")

    def call(self, method, *params):
        self._allowed(method)
        self._check_params(method, params)
        return self._send(method, params)

    def _send(self, method, params):
        """one XML-RPC call, sent as is: call() (the read allowlist and the getter check) and RTorrentWriter (its
        write gate) are the only callers"""
        import xmlrpc.client
        self._not_banned()
        body = xmlrpc.client.dumps(tuple(params), methodname=method).encode()
        if self.scgi:
            raw = self._scgi_post(body)
        else:
            h = {"Content-Type": "text/xml"}
            if self.auth:
                h["Authorization"] = self.auth
            try:
                raw, _ = self._post(self.endpoint, body, h)
            except urllib.error.HTTPError as e:
                raise self._http_error(method, e) from None
        try:
            return xmlrpc.client.loads(raw)[0][0]
        except xmlrpc.client.Fault as e:
            raise TorrentClientError(f"rTorrent {method}: fault {e.faultCode}: {app_words(e.faultString)[:100]}") from None
        except Exception as e:                       # ExpatError, an empty params tuple
            if web_page(raw):
                raise TorrentClientError(f"rTorrent {method}: " + not_json_hint("POST", method, raw, page=True)[:150]
                                         ) from None
            raise TorrentUnprovenError(f"rTorrent {method}: not an XML-RPC answer ({type(e).__name__})") from None

    def _scgi_post(self, body):
        """one SCGI request (a netstring of headers, CONTENT_LENGTH first, then the body); the answer is CGI-style
        headers, a blank line and the XML"""
        import socket
        hdr = b"".join(k + b"\0" + v + b"\0" for k, v in ((b"CONTENT_LENGTH", str(len(body)).encode()), (b"SCGI", b"1"),
                                                         (b"REQUEST_METHOD", b"POST"), (b"REQUEST_URI", b"/RPC2")))
        chunks, n = [], 0
        if not self.scgi[0] or not self.scgi[1]:
            raise TorrentClientError("rTorrent: an scgi:// url needs a host and a port, e.g. scgi://rtorrent:5000")
        try:
            with socket.create_connection(self.scgi, timeout=self.timeout) as s:
                s.sendall(str(len(hdr)).encode() + b":" + hdr + b"," + body)
                while True:
                    c = s.recv(65536)
                    if not c:
                        break
                    chunks.append(c)
                    n += len(c)
                    if n > DL_MAX_BYTES:
                        raise TorrentUnprovenError(f"rTorrent: answer larger than {DL_MAX_BYTES >> 20} MiB")
        except OSError as e:
            raise TorrentUnprovenError(f"rTorrent not reachable: {str(e)[:120]}") from None
        raw = b"".join(chunks)
        head, sep, rest = raw.partition(b"\r\n\r\n")
        if not sep:
            head, sep, rest = raw.partition(b"\n\n")
        if not sep:
            raise TorrentUnprovenError("rTorrent: not an SCGI answer")
        m = re.search(rb"^Status:\s*(\d+)", head, re.M | re.I)
        if m and m.group(1) != b"200":
            err = TorrentUnprovenError if int(m.group(1)) in GATEWAY_CODES else TorrentClientError
            raise err(f"rTorrent: SCGI status {m.group(1).decode()}")
        return rest

    def version(self):
        return self.call("system.client_version")

    def torrents(self):
        # the full getter list first; an rTorrent that faults on it gets the next: no nested t.multicall, then no
        # d.is_meta (older than 0.9.7), then no d.timestamp.finished
        tries = [f + t for f in (self.D_FIELDS, self.D_BASE, self.D_OLD) for t in ((self.D_TRACKERS,), ())]
        for i, fields in enumerate(tries):
            try:
                rows = self.call("d.multicall2", "", "main", *fields)
                break
            except TorrentClientError as e:
                if "fault" not in str(e) or i == len(tries) - 1:
                    raise
        if not isinstance(rows, list):
            raise TorrentClientError("rTorrent d.multicall2 did not return a list")
        keys = [f[2:-1] if f != self.D_TRACKERS else "trackers" for f in fields]
        out = []
        for r in rows:
            if not isinstance(r, list) or len(r) != len(keys):
                raise TorrentClientError("rTorrent d.multicall2: a row of the wrong shape")
            out.append(self._row(dict(zip(keys, r))))
        return out

    @staticmethod
    def _tracker_ok(row):
        """a t.multicall row [url, enabled, successes, failures] -> "ok", "bad" or "" (not contacted, or off).
        rTorrent zeroes a tracker's failure count on a success, so failures > 0 means its last announce failed"""
        url, en, okc, failc = (list(row) + [None] * 4)[:4] if isinstance(row, (list, tuple)) else [None] * 4
        if not en or not url:
            return ""
        return "bad" if failc else "ok" if okc else ""

    def _row(self, d):
        H = str(d.get("hash") or "")
        h = H.lower()
        self._hash[h], msg = H, str(d.get("message") or "")
        self._msg[h] = msg
        size, done = d.get("size_bytes") or 0, bool(d.get("complete"))
        name = str(d.get("name") or "")
        # a magnet still fetching its metadata: d.is_meta 1, named "<HASH>.meta", 1 byte, one file of that name (a
        # live 0.16.28); no size, files or private flag yet, as qBittorrent, Transmission and Deluge read it
        meta = size > 0 and not d.get("is_meta") and name.lower() != f"{h}.meta"
        if meta:
            self._nometa.discard(h)
        else:
            self._nometa.add(h)
            size, done = 0, False
        state = _dl_state(done, (d.get("down.rate") or 0) > 0, (d.get("up.rate") or 0) > 0,
                          paused=not d.get("state") or not d.get("is_active"), checking=bool(d.get("is_hash_checking")),
                          meta=meta)
        # a live 0.16, once a finished torrent's file is gone: stopped, incomplete, "Download registered as
        # completed, but hash check returned unfinished chunks." (qBittorrent and Transmission say missingFiles)
        if msg and not done and not msg.startswith("Tracker:") and self.MISSING_RX.search(msg) and \
                not d.get("is_hash_checking"):
            state = "missingFiles"
        trs = d.get("trackers")
        if isinstance(trs, list):
            tracker = next((str(t[0]) for t in trs if self._tracker_ok(t) == "ok"), "")
        else:                           # an rTorrent without nested t.multicall: d.message is all there is
            tracker = "" if msg else "(no tracker message)"
        self._root[h] = name if d.get("is_multi_file") else ""
        ddir, base = str(d.get("directory") or "").rstrip("/"), str(d.get("base_path") or "").rstrip("/")
        content = base or (ddir if d.get("is_multi_file") else (f"{ddir}/{name}" if ddir and name else ""))
        left = (d.get("left_bytes") or 0) if meta else 0
        return {"hash": h, "name": name, "state": state,
                "progress": 1 if done else ((size - left) / size if size else 0),
                "private": bool(d.get("is_private")) if meta else None, "tracker": tracker,
                "category": urllib.parse.unquote(str(d.get("custom1") or "")) or None,
                "category_raw": str(d.get("custom1") or ""),      # as stored: ruTorrent URL-encodes, the arrs don't
                "save_path": content.rsplit("/", 1)[0] if "/" in content else ddir, "content_path": content or None,
                "ratio": _ratio((d.get("ratio") or 0) / 1000), "seeding_time": None,   # rTorrent keeps no seeding clock
                "size": size, "amount_left": left, "added_on": d.get("timestamp.started") or None,
                "completion_on": _finished_at(d.get("timestamp.finished")),
                "last_activity": None, "num_seeds": d.get("peers_complete"), "dlspeed": d.get("down.rate"),
                "upspeed": d.get("up.rate"), "has_metadata": meta}

    def _H(self, h):
        return self._hash.get(h) or h.upper()

    def seed_prefs(self):
        """rTorrent's ratio groups are global and not read here: unknown"""
        return None

    def labels(self):
        """the labels (custom1, as ruTorrent keeps them) some torrent has now: rTorrent keeps no list of its own"""
        return sorted({str(t.get("category")) for t in self.torrents() if t.get("category")})

    def label_comes_back(self, move, label):
        """whether the Undo of this journaled move may write the label though no torrent has it (RTorrentLabelUndo)"""
        return rt_label_undo_want(move)[0] is not None and move["category_before"] == label

    def label_raws(self):
        """{label: custom1 as most torrents with that label store it} (the arrs write it as is, ruTorrent encoded)"""
        n = collections.Counter((str(t.get("category")), str(t.get("category_raw") or ""))
                                for t in self.torrents() if t.get("category") and t.get("category_raw"))
        out = {}
        for (lb, raw), _c in n.most_common():
            out.setdefault(lb, raw)
        return out

    def trackers(self, h):
        if h not in self._msg:
            self.torrents()                     # d.message (the tracker's answer) comes with the list
        msg = self._msg.get(h, "")
        msg = msg if msg.startswith("Tracker:") else ""     # rTorrent's own errors (a hash check) are no tracker's
        out = []
        for r in self.call("t.multicall", self._H(h), "", *self.T_FIELDS) or []:
            url, en = (list(r) + [None] * 2)[:2]
            if not en:
                continue
            ok = self._tracker_ok(r)
            out.append({"url": str(url or ""), "status": 4 if ok == "bad" else 2 if ok == "ok" else 1,
                        "msg": msg if ok == "bad" else ""})
        return out

    def files(self, h):
        """f.path is inside a multi-file torrent's folder; qBittorrent's (and Transmission's and Deluge's) file
        names start with that folder, so it is put in front, as the content checks expect"""
        if h not in self._root:
            self.torrents()                     # which torrents are multi-file (and their names)
        if h in self._nometa:
            return []                           # its one "file" is rTorrent's "<HASH>.meta"; qBittorrent lists none
        root = self._root.get(h) or ""
        return [{"name": f"{root}/{p}" if root and p else p, "size": s, "priority": pr} for p, s, pr in
                ((list(r) + [None] * 3)[:3] for r in self.call("f.multicall", self._H(h), "", *self.F_FIELDS) or [])]


class NzbgetClient(_ReadOnlyDl):
    """NZBGet JSON-RPC (POST /jsonrpc): version, status, listgroups and history only. Login: HTTP Basic with the
    control user and password. `config` is never called: its answer carries NZBGet's passwords."""
    what = "NZBGet"
    READ_METHODS = frozenset({"version", "status", "listgroups", "history"})

    def __init__(self, url, **kw):
        super().__init__(url, **kw)
        self.endpoint = self.url if self.url.endswith("/jsonrpc") else self.url + "/jsonrpc"
        self._id = 0

    def call(self, method, *params):
        self._allowed(method)
        self._not_banned()
        self._id += 1
        h = {"Content-Type": "application/json", "Accept": "application/json"}
        if self.auth:
            h["Authorization"] = self.auth
        try:
            raw, _ = self._post(self.endpoint, json.dumps({"method": method, "params": list(params),
                                                           "id": self._id}).encode(), h)
        except urllib.error.HTTPError as e:
            raise self._http_error(method, e) from None
        d = self._json(raw, method)
        if not isinstance(d, dict) or d.get("error") or "result" not in d:
            err = d.get("error") if isinstance(d, dict) else "not a JSON object"
            msg = err.get("message") if isinstance(err, dict) else err or "no result"
            raise TorrentClientError(f"NZBGet {method}: {redact(str(msg))[:120]}")
        return d["result"]


DL_CLASSES = {"transmission": TransmissionClient, "deluge": DelugeClient, "rtorrent": RTorrentClient,
              "nzbget": NzbgetClient}


def _dl_reader(kind, conf, opener=None):
    env = lambda k: os.environ.get(conf.get(k) or "") or None   # noqa: E731
    return DL_CLASSES[kind](conf["url"], user=env("user_env"), password=env("pass_env"),
                            timeout=conf.get("timeout") or 20, opener=opener)


def dl_client(model, kind, opener=None):
    """(client or None, why) for a transmission, deluge, rtorrent or nzbget block (NZBGet: only when there is one
    server; several are read one by one through block_confs)"""
    conf = block_conf(model, kind) if kind in LIST_OK_SECTIONS else model.c.get(kind)
    if not isinstance(conf, dict) or not conf.get("url"):
        return None, f"no {kind} block with a url"
    return _dl_reader(kind, conf, opener), ""


def _snap_client(snap, t):
    """the client a snapshot row came from"""
    return (snap.get("clients") or {}).get(tid(t)) or snap.get("client")


# ================================================================= Transmission, Deluge and rTorrent writes
# The qBittorrent buttons and jobs for the other torrent clients, each off until its own
# switch (transmission.writes, deluge.writes, rtorrent.writes) is on, under the same qbit_writes policy. Each writer
# takes the job's operation in qBittorrent's words (QbitWriter's paths: torrents/delete, torrents/stop, ...), turns
# it into that client's own calls, checks each against its own WRITE_SHAPES table (tr_write_refusal,
# de_write_refusal, rt_write_refusal) and refuses everything else before a byte is sent. An operation the client
# can't do is refused (rTorrent never deletes files, Deluge and rTorrent have no tags, Transmission no categories,
# rTorrent no per-torrent seed limit). Where the client takes a whole list (Transmission's labels, Deluge's file
# priorities) the list is read again right before the send and only the one change is made to it. Journaled as
# QbitWriter does: the operation's summary (hash, name, category, tracker host, size) before the send, then its
# outcome; never a password, cookie or session id.
TORRENT_WRITE_KINDS = ("transmission", "deluge", "rtorrent")
_TR_LABEL = re.compile(r"^[^,\x00-\x1f\x7f]{1,64}\Z")       # Transmission refuses a comma in a label
_DE_LABEL = re.compile(r"^[a-z0-9][a-z0-9 ._-]{0,63}\Z")     # the Label plugin keeps labels lower-case
# custom1 as an existing torrent stores it: ruTorrent URL-encodes, the arrs write the category as is
_RT_LABEL = re.compile(r"^[A-Za-z0-9%._~+ ()\[\]-]{1,200}\Z")
_RT_HASH = re.compile(r"^[0-9A-F]{40}\Z")
TORRENT_LABELS_MAX = 20
# what each client can do of the qBittorrent buttons and jobs (qbit_check refuses the rest, with TORRENT_CANT's words)
TORRENT_CAN = {
    "qbit": {"remove", "remove-files", "stop", "recheck", "skip", "tags", "category", "unlimit"},
    "transmission": {"remove", "remove-files", "stop", "recheck", "skip", "tags", "unlimit"},
    "deluge": {"remove", "remove-files", "stop", "recheck", "skip", "category", "unlimit"},
    "rtorrent": {"remove", "stop", "recheck", "skip", "category"}}
TORRENT_CANT = {
    ("deluge", "tags"): "Deluge has no tags (its one label is the category)",
    ("rtorrent", "tags"): "rTorrent has no tags (its one label is the category)",
    ("transmission", "category"): "Transmission has no categories (its labels are tags)",
    ("rtorrent", "unlimit"): "rTorrent has no seed limit per torrent (its ratio groups are global)",
    ("rtorrent", "remove-files"): "rTorrent can't delete files: Remove with files moves them into the quarantine "
                                  "when quarantine is on, and is not offered otherwise"}
# a skip-files row may change only files at these priorities: the values Undo writes back exactly (qBittorrent
# 1, 6, 7; Transmission wanted; Deluge 1-7, the list written back whole; rTorrent normal and high)
TORRENT_FILE_PRIOS = {"qbit": ("1", "6", "7"), "transmission": ("1",), "deluge": ("1", "2", "3", "4", "5", "6", "7"),
                      "rtorrent": ("1", "2")}
TORRENT_PAUSE_OPS = ("torrents/stop", "torrents/start", "torrents/pause", "torrents/resume")


def torrent_can(kind, what):
    """"" when this client can do it, else why not"""
    if what in TORRENT_CAN.get(kind or "qbit", ()):
        return ""
    return TORRENT_CANT.get((kind, what)) or f"{DL_CLIENT_LABELS.get(kind, kind)} can't do this"


def _hashes_ok(hs, cap, one=False):
    """"" when hs is a list of distinct torrent hashes within the cap (exactly one when one); else why not"""
    if not isinstance(hs, list) or not hs or not all(isinstance(h, str) and _QB_HASH.match(h) for h in hs):
        return "torrent hashes only (never all)"
    if len(set(hs)) != len(hs):
        return "a hash twice"
    if one and len(hs) != 1:
        return "one torrent"
    if len(hs) > min(cap, QBIT_WRITES_HARD_MAX):
        return f"more torrents than one confirm may take ({len(hs)})"
    return ""


def _plain_num(v):
    return isinstance(v, (int, float)) and not isinstance(v, bool)


# Transmission RPC (rpc-spec.md): method -> the argument sets each may carry, nothing else
TR_WRITE_SHAPES = {
    "torrent-remove": [("delete-local-data", "ids")],
    "torrent-stop": [("ids",)], "torrent-start": [("ids",)],
    "torrent-verify": [("ids",)],
    # one torrent a torrent-set: its labels (the whole list, read again right before), its wanted files, or its seed
    # limits (mode 0 the session's, 1 its own with the limit, 2 none)
    "torrent-set": [("ids", "labels"), ("files-unwanted", "ids"), ("files-wanted", "ids"),
                    ("ids", "seedIdleMode", "seedRatioMode"), ("ids", "seedIdleMode", "seedRatioLimit", "seedRatioMode"),
                    ("ids", "seedIdleLimit", "seedIdleMode", "seedRatioMode"),
                    ("ids", "seedIdleLimit", "seedIdleMode", "seedRatioLimit", "seedRatioMode")]}


def tr_write_refusal(method, args, cap):
    """"" when (method, args) is one of TR_WRITE_SHAPES with plain values; else why it is refused"""
    shapes = TR_WRITE_SHAPES.get(method)
    if shapes is None:
        return "not one of the Transmission writes this tool may send"
    if not isinstance(args, dict) or tuple(sorted(args)) not in [tuple(sorted(x)) for x in shapes]:
        return "takes exactly " + " or ".join(", ".join(x) for x in shapes)
    why = _hashes_ok(args["ids"], cap, one=method in ("torrent-set", "torrent-verify"))
    if why:
        return f"ids: {why}"
    if method == "torrent-remove" and not isinstance(args["delete-local-data"], bool):
        return "delete-local-data: true or false"
    if "labels" in args:
        lb = args["labels"]
        if not isinstance(lb, list) or len(lb) > TORRENT_LABELS_MAX or len(set(lb)) != len(lb) or \
                not all(isinstance(x, str) and _TR_LABEL.match(x) and x.strip() == x for x in lb):
            return f"labels: up to {TORRENT_LABELS_MAX} plain labels"
    for k in ("files-wanted", "files-unwanted"):
        if k in args:
            v = args[k]
            if not isinstance(v, list) or not v or len(v) > QB_FILE_IDS_MAX or len(set(v)) != len(v) or \
                    not all(_plain_int(x) and 0 <= x <= 999999 for x in v):
                return f"{k}: file indexes"
    for mode, lim, hi, whole in (("seedRatioMode", "seedRatioLimit", 9999, False),
                                 ("seedIdleMode", "seedIdleLimit", 9999999, True)):
        if mode in args:
            m = args[mode]
            if not (_plain_int(m) and m in (0, 1, 2)):
                return f"{mode}: 0, 1 or 2"
            if (m == 1) != (lim in args):
                return f"{lim}: with {mode} 1 only"
            if lim in args:
                v = args[lim]
                if not (_plain_int(v) if whole else _plain_num(v)) or not 0 <= v <= hi or (whole and v < 1):
                    return f"{lim}: a limit from {1 if whole else 0} to {hi}"
    return ""


# Deluge Web UI JSON-RPC: method -> the positional params it takes (checked by de_write_refusal)
DE_WRITE_SHAPES = {"core.remove_torrent": ("hash", "remove_data"), "core.pause_torrent": ("hashes",),
                   "core.resume_torrent": ("hashes",), "core.force_recheck": ("one hash",),
                   "core.set_torrent_options": ("one hash", "options"), "label.set_torrent": ("hash", "label")}
# core.set_torrent_options: these option sets only (Seed without limit and its Undo; Skip files and its Undo, the
# whole list read again right before). remove_at_ratio is never sent: it acts only with stop_at_ratio on, and this
# tool never changes it
DE_OPTION_SHAPES = (("stop_at_ratio",), ("stop_at_ratio", "stop_ratio"), ("file_priorities",))
DE_FILES_MAX = 100000


def de_write_refusal(method, params, cap):
    """"" when (method, params) is one of DE_WRITE_SHAPES with plain values; else why it is refused"""
    shape = DE_WRITE_SHAPES.get(method)
    if shape is None:
        return "not one of the Deluge writes this tool may send"
    if not isinstance(params, list) or len(params) != len(shape):
        return "takes exactly " + ", ".join(shape)
    if method in ("core.remove_torrent", "label.set_torrent"):
        if not (isinstance(params[0], str) and _QB_HASH.match(params[0])):
            return "one torrent hash"
        if method == "core.remove_torrent" and not isinstance(params[1], bool):
            return "remove_data: true or false"
        if method == "label.set_torrent" and not (isinstance(params[1], str) and _DE_LABEL.match(params[1])):
            return "label: one existing Label plugin label (never none)"
        return ""
    why = _hashes_ok(params[0], cap, one=method in ("core.force_recheck", "core.set_torrent_options"))
    if why:
        return why
    if method == "core.set_torrent_options":
        o = params[1]
        if not isinstance(o, dict) or tuple(sorted(o)) not in DE_OPTION_SHAPES:
            return "options: stop_at_ratio (with stop_ratio), or file_priorities"
        if "stop_at_ratio" in o:
            if not isinstance(o["stop_at_ratio"], bool) or (("stop_ratio" in o) != (o["stop_at_ratio"] is True)):
                return "stop_at_ratio: false, or true with stop_ratio"
            if "stop_ratio" in o and not (_plain_num(o["stop_ratio"]) and 0 <= o["stop_ratio"] <= 9999):
                return "stop_ratio: a ratio up to 9999"
        if "file_priorities" in o:
            fp = o["file_priorities"]
            if not isinstance(fp, list) or not fp or len(fp) > DE_FILES_MAX or \
                    not all(_plain_int(x) and 0 <= x <= 7 for x in fp):
                return "file_priorities: the whole list, each 0 to 7"
    return ""


# rTorrent XML-RPC: method -> its params (the target hash first). d.erase removes the torrent only: rTorrent never
# deletes files. Stop is d.stop then d.close (ruTorrent's Stop: the files are let go), start d.start (it opens a
# closed one)
RT_WRITE_SHAPES = {"d.erase": ("HASH",), "d.stop": ("HASH",), "d.close": ("HASH",), "d.start": ("HASH",),
                   "d.check_hash": ("HASH",), "d.custom1.set": ("HASH", "label"), "d.update_priorities": ("HASH",),
                   "f.priority.set": ("HASH:fN", "priority")}


def rt_write_refusal(method, params, cap=None):
    """"" when (method, params) is one of RT_WRITE_SHAPES with plain values; else why it is refused"""
    shape = RT_WRITE_SHAPES.get(method)
    if shape is None:
        return "not one of the rTorrent writes this tool may send"
    if not isinstance(params, (list, tuple)) or len(params) != len(shape) or \
            not all(isinstance(x, str) for x in params[:1]):
        return "takes exactly " + ", ".join(shape)
    if method == "f.priority.set":
        m = re.fullmatch(r"([0-9A-F]{40}):f(\d{1,6})", params[0])
        if not m:
            return "a file target HASH:fN"
        if not (_plain_int(params[1]) and params[1] in (0, 1, 2)):
            return "priority: 0, 1 or 2"
        return ""
    if not _RT_HASH.match(params[0]):
        return "one torrent hash (upper case)"
    if method == "d.custom1.set" and not (isinstance(params[1], str) and _RT_LABEL.match(params[1])):
        return "label: one existing label, URL-encoded"
    return ""


class _DlWriterMixin:
    """write() for the other torrent clients: the operation in qBittorrent's words -> the client's own calls
    (native(), which refuses an operation it can't do) -> each checked against the client's WRITE_SHAPES -> the
    journal's attempt -> the sends -> ok / error / unknown"""
    KIND = ""

    def _writer_init(self, read_client, journal, cap, pause_ok=False, category_ok=False):
        self.__dict__.update(read_client.__dict__)        # the reader's address, login and session, as it has them
        self.journal, self.cap = journal, cap
        self.pause_ok = pause_ok if pause_ok is True or pause_ok in QB_PAUSE_ROLES else False
        self.category_ok = category_ok is True
        self.sent = []

    def write(self, path, params, summary):
        report_only_gate(f"{self.what} {path}")
        if path in TORRENT_PAUSE_OPS and not self.pause_ok:
            raise PermissionError(f"{self.what} {path}: stop and start are mover-pause's and space-pause's alone")
        if path == "torrents/setCategory" and not self.category_ok:
            raise PermissionError(f"{self.what} {path}: a label change is qbit-category's alone")
        if not isinstance(params, dict) or not all(isinstance(v, str) for v in params.values()):
            raise PermissionError(f"{self.what} {path}: plain values only")
        n = len(str(params.get("hashes") or "").split("|"))
        if n > min(self.cap, QBIT_WRITES_HARD_MAX):           # one press, however many calls it takes
            raise PermissionError(f"{self.what} {path}: {n} torrents, more torrents than one press may change")
        try:
            calls = self.native(path, params)               # PermissionError for an operation it can't do
        except UnclearAnswer as e:                          # a read before the write got no answer: nothing was sent
            raise TorrentClientError(str(e)) from None
        for m, a in calls:
            why = self.refusal(m, a, self.cap)
            if why:
                raise PermissionError(f"{self.what} {m}: {why}")
        app = self.KIND
        body = {"op": path, "calls": [[m, a] for m, a in calls]}
        self.journal.write(app, "POST", path, body, phase="attempt", qbit=summary)
        done = 0
        try:
            for m, a in calls:
                self.send(m, a)
                done += 1
        except (urllib.error.HTTPError, TorrentClientError) as e:
            err = f"HTTP {e.code}" if isinstance(e, urllib.error.HTTPError) else redact(str(e))[:120]
            lost = write_outcome(e) == "unknown"
            if done:
                # some calls landed (one torrent or file after another): journaled ok for what may have changed, the
                # call without an answer included, so Undo, mover-pause and space-pause see it; the caller is told
                landed = calls[:done + (1 if lost else 0)]
                part = self._landed_summary(summary, landed)
                self.journal.write(app, "POST", path, dict(body, calls=[[m, a] for m, a in landed]), phase="ok",
                                   error=f"partly sent: {len(landed)} of {len(calls)} calls, then {err}", qbit=part)
                self.sent.append((path, dict(params)))
                raise TorrentPartialError(f"{self.what} {path}: partly sent ({len(landed)} of {len(calls)} calls), "
                                          f"then {err}", hashes=self._landed_hashes(landed),
                                          unsure=self._landed_hashes(landed[done:])) from None
            self.journal.write(app, "POST", path, body, phase=write_outcome(e), error=err, qbit=summary)
            if lost:
                raise TorrentUnprovenError(f"{self.what} {path}: no answer ({err[:80]})") from None
            raise TorrentClientError(f"{self.what} {path}: {err}") from None
        self.sent.append((path, dict(params)))
        self.journal.write(app, "POST", path, body, phase="ok", qbit=summary)

    @classmethod
    def _landed_hashes(cls, landed):
        return cls._landed(landed)[0]

    @staticmethod
    def _landed(landed):
        """(hashes, file indexes) the calls touched (lowercase hashes)"""
        hs, ids = set(), set()
        for m, a in landed:
            a = list(a.get("ids") or []) if isinstance(a, dict) else list(a)
            first = a[0] if a else ""
            first = first[0] if isinstance(first, list) and first else first
            if isinstance(first, str) and ":f" in first:          # rTorrent's f.priority.set HASH:fN
                hh, _, i = first.partition(":f")
                hs.add(hh.lower())
                ids.add(int(i)) if i.isdigit() else None
            elif isinstance(first, str):
                hs.add(first.lower())
        return hs, ids

    @classmethod
    def _landed_summary(cls, summary, landed):
        """the journal summary of a partly sent write: its files and hashes cut to those the landed calls touched"""
        part = dict(summary or {}, partial=True)
        hs, ids = cls._landed(landed)
        if isinstance(part.get("files"), list) and ids:
            part["files"] = [x for x in part["files"] if isinstance(x, list) and x and x[0] in ids]
        if isinstance(part.get("hashes"), list):
            part["hashes"] = [h for h in part["hashes"] if str(h).lower() in hs]
        return part

    @staticmethod
    def _one(params, key="hashes"):
        hs = str(params.get(key) or "").split("|")
        if len(hs) != 1 or not _QB_HASH.match(hs[0]):
            raise PermissionError("one torrent a write")
        return hs[0]

    @staticmethod
    def _hashes(params):
        hs = str(params.get("hashes") or "").split("|")
        if not all(_QB_HASH.match(h) for h in hs):
            raise PermissionError("torrent hashes only")
        return hs

    @staticmethod
    def _keys(path, params, keys):
        if tuple(sorted(params)) != tuple(sorted(keys)):
            raise PermissionError(f"{path} takes exactly {', '.join(keys)}")

    @staticmethod
    def _limit(v, ratio):
        """a qBittorrent share limit ("-2", "-1", a number) -> -2, -1 or the number; PermissionError otherwise"""
        rx = _QB_RATIO_LIMIT if ratio else _QB_MINUTES_LIMIT
        if not rx.match(str(v)):
            raise PermissionError("a share limit is -2, -1 or a number")
        n = float(v)
        return int(n) if n in (-2, -1) or not ratio else n

    def _file_ids(self, params):
        ids = str(params.get("id") or "").split("|")
        if not all(re.fullmatch(r"\d{1,6}", x) for x in ids) or len(ids) > QB_FILE_IDS_MAX or len(set(ids)) != len(ids):
            raise PermissionError("id: file indexes")
        return [int(x) for x in ids]

    def _cant(self, what):
        raise PermissionError(torrent_can(self.KIND, what))


class TransmissionWriter(_DlWriterMixin, TransmissionClient):
    """the one way this tool writes to Transmission (transmission.writes): TR_WRITE_SHAPES only"""
    KIND = "transmission"

    def __init__(self, read_client, journal, cap, pause_ok=False, category_ok=False):
        self._writer_init(read_client, journal, cap, pause_ok, category_ok)

    refusal = staticmethod(tr_write_refusal)

    def send(self, method, args):
        self._call(method, args)

    def _labels_now(self, h):
        ts = self._torrent_get(["hashString", "labels"], ids=[h])
        t = next((x for x in ts if isinstance(x, dict) and str(x.get("hashString") or "").lower() == h), None)
        if t is None:
            raise TorrentClientError("Transmission: the torrent is gone")
        lb = t.get("labels") or []
        if not isinstance(lb, list) or not all(isinstance(x, str) for x in lb):
            raise TorrentClientError("Transmission: its labels can't be read")
        return list(lb)

    def native(self, path, p):
        if path == "torrents/delete":
            self._keys(path, p, ("deleteFiles", "hashes"))
            if p["deleteFiles"] not in ("true", "false"):
                raise PermissionError("deleteFiles: true or false")
            return [("torrent-remove", {"ids": self._hashes(p), "delete-local-data": p["deleteFiles"] == "true"})]
        if path in TORRENT_PAUSE_OPS:
            self._keys(path, p, ("hashes",))
            return [("torrent-stop" if path in ("torrents/stop", "torrents/pause") else "torrent-start",
                     {"ids": self._hashes(p)})]
        if path == "torrents/recheck":
            self._keys(path, p, ("hashes",))
            return [("torrent-verify", {"ids": [self._one(p)]})]
        if path in ("torrents/addTags", "torrents/removeTags"):
            self._keys(path, p, ("hashes", "tags"))
            h, tag = self._one(p), p["tags"]
            if not _QB_TAG.match(tag) or not _TR_LABEL.match(tag):
                raise PermissionError("tags: one plain tag")
            old = self._labels_now(h)                     # read again right before the send: never drop a label
            if path == "torrents/addTags":
                if not old:
                    raise TorrentClientError("it has no label: a lone label reads as its category (Radarr and Sonarr add "
                                             "theirs as one), so a tag would read as its category")
                if tag in old:
                    raise TorrentClientError(f"already labeled {tag}")
                new = old + [tag]
            else:
                if tag not in old:
                    raise TorrentClientError(f"no label {tag} now: left as it is")
                if tag in (old[0], self._category(old)):
                    raise TorrentClientError(f"{tag} is its first label now, or read as its category: left as it is")
                new = [x for x in old if x != tag]
            if len(set(new) ^ set(old)) != 1 or not set(new) ^ set(old) == {tag}:
                raise PermissionError("a label change other than the one tag")
            return [("torrent-set", {"ids": [h], "labels": new})]
        if path == "torrents/filePrio":
            self._keys(path, p, ("hash", "id", "priority"))
            h, ids = self._one(p, "hash"), self._file_ids(p)
            if p["priority"] not in ("0", "1"):
                raise PermissionError("priority: 0 (skip) or 1 (wanted)")
            return [("torrent-set", {"ids": [h], "files-unwanted" if p["priority"] == "0" else "files-wanted": ids})]
        if path == "torrents/setShareLimits":
            self._keys(path, p, ("hashes", "inactiveSeedingTimeLimit", "ratioLimit", "seedingTimeLimit"))
            h = self._one(p)
            if p["seedingTimeLimit"] != "-1":
                raise PermissionError("Transmission has no seeding-time limit: seedingTimeLimit is -1 only")
            args = {"ids": [h]}
            for (mode, lim), v, ratio in ((("seedRatioMode", "seedRatioLimit"), p["ratioLimit"], True),
                                          (("seedIdleMode", "seedIdleLimit"), p["inactiveSeedingTimeLimit"], False)):
                n = self._limit(v, ratio)
                args[mode] = 0 if n == -2 else 2 if n == -1 else 1
                if args[mode] == 1:
                    args[lim] = n
            return [("torrent-set", args)]
        if path == "torrents/setCategory":
            self._cant("category")
        raise PermissionError(f"{path} is not one of the Transmission writes this tool may send")


class DelugeWriter(_DlWriterMixin, DelugeClient):
    """the one way this tool writes to Deluge (deluge.writes): DE_WRITE_SHAPES only"""
    KIND = "deluge"

    def __init__(self, read_client, journal, cap, pause_ok=False, category_ok=False):
        self._writer_init(read_client, journal, cap, pause_ok, category_ok)

    refusal = staticmethod(de_write_refusal)

    def send(self, method, params):
        if self.cookie is None:
            try:
                self.login()
            except UnclearAnswer as e:                      # the write itself was never sent
                raise TorrentClientError(str(e)) from None
        ans = self._rpc(method, list(params), write_ok=True)[0]
        # 1.1.6 (X1-6): Deluge answers a remove with true; the other writes answer null
        if method == "core.remove_torrent" and ans is not True:
            raise TorrentUnprovenError("Deluge didn't say the torrent was removed: look in Deluge")

    def native(self, path, p):
        if path == "torrents/delete":
            self._keys(path, p, ("deleteFiles", "hashes"))
            if p["deleteFiles"] not in ("true", "false"):
                raise PermissionError("deleteFiles: true or false")
            return [("core.remove_torrent", [h, p["deleteFiles"] == "true"]) for h in self._hashes(p)]
        if path in TORRENT_PAUSE_OPS:
            self._keys(path, p, ("hashes",))
            # 1.2.10 (H6-2): a call a torrent. Deluge 2 walks a list and ends at one that is gone: those before it were
            # paused, and nobody knew
            m = "core.pause_torrent" if path in ("torrents/stop", "torrents/pause") else "core.resume_torrent"
            return [(m, [[h]]) for h in self._hashes(p)]
        if path == "torrents/recheck":
            self._keys(path, p, ("hashes",))
            return [("core.force_recheck", [[self._one(p)]])]
        if path == "torrents/filePrio":
            self._keys(path, p, ("hash", "id", "priority"))
            h, ids = self._one(p, "hash"), self._file_ids(p)
            if p["priority"] not in ("0",) + TORRENT_FILE_PRIOS["deluge"]:
                raise PermissionError("priority: 0 to 7")
            st = self.call("core.get_torrent_status", h, ["file_priorities", "is_finished"]) or {}
            old = st.get("file_priorities")
            if not isinstance(old, list) or not old or not all(_plain_int(x) for x in old):
                raise TorrentClientError("Deluge: its file priorities can't be read")
            if any(i >= len(old) for i in ids):
                raise TorrentClientError("Deluge: a file index it doesn't have")
            # Deluge 2.2 marks a finished torrent unfinished when a skipped file is wanted again, without queueing it,
            # and any later removal of it then fails half-way and breaks every read until the daemon restarts
            if int(p["priority"]) > 0 and st.get("is_finished") is not False and any(old[i] == 0 for i in ids):
                raise TorrentClientError("Deluge: the torrent has finished, and wanting a skipped file again would "
                                         "leave it unremovable (a Deluge 2.2 bug); change it in Deluge if you must")
            new = list(old)                                # read again right before: only these files change
            for i in ids:
                new[i] = int(p["priority"])
            return [("core.set_torrent_options", [[h], {"file_priorities": new}])]
        if path == "torrents/setShareLimits":
            self._keys(path, p, ("hashes", "inactiveSeedingTimeLimit", "ratioLimit", "seedingTimeLimit"))
            h = self._one(p)
            if p["seedingTimeLimit"] != "-1" or p["inactiveSeedingTimeLimit"] != "-1":
                raise PermissionError("Deluge has no seeding-time limit: -1 only")
            n = self._limit(p["ratioLimit"], True)
            if n == -2:
                raise PermissionError("Deluge has no daemon-wide limit for a torrent: a ratio or -1")
            opts = {"stop_at_ratio": False} if n == -1 else {"stop_at_ratio": True, "stop_ratio": float(n)}
            return [("core.set_torrent_options", [[h], opts])]
        if path == "torrents/setCategory":
            self._keys(path, p, ("category", "hashes"))
            h, lb = self._one(p), p["category"]
            labels = self.labels()                         # read again right before: an existing label only
            if labels is None:
                raise TorrentClientError("Deluge's Label plugin can't be read (is it on?)")
            if lb not in labels:
                raise TorrentClientError(f"Deluge has no label {lb!r} (this tool never makes one)")
            return [("label.set_torrent", [h, lb])]
        if path in ("torrents/addTags", "torrents/removeTags"):
            self._cant("tags")
        raise PermissionError(f"{path} is not one of the Deluge writes this tool may send")


class RTorrentWriter(_DlWriterMixin, RTorrentClient):
    """the one way this tool writes to rTorrent (rtorrent.writes): RT_WRITE_SHAPES only. Never a file delete."""
    KIND = "rtorrent"

    def __init__(self, read_client, journal, cap, pause_ok=False, category_ok=False):
        self._writer_init(read_client, journal, cap, pause_ok, category_ok)

    refusal = staticmethod(rt_write_refusal)

    def send(self, method, params):
        self._send(method, tuple(params))

    def native(self, path, p):
        if path == "torrents/delete":
            self._keys(path, p, ("deleteFiles", "hashes"))
            if p["deleteFiles"] != "false":
                self._cant("remove-files")
            hs = self._hashes(p)
            if len(hs) > min(self.cap, QBIT_WRITES_HARD_MAX):
                raise PermissionError("more torrents than one confirm may take")
            for h in hs:                                   # read right before: an erase that might delete files
                why = rt_erase_refusal(self, h)
                if why:
                    raise TorrentClientError(f"rTorrent: {why}")
            return [("d.erase", [h.upper()]) for h in hs]
        if path in TORRENT_PAUSE_OPS:
            self._keys(path, p, ("hashes",))
            hs = self._hashes(p)
            if len(hs) > QBIT_WRITES_HARD_MAX:
                raise PermissionError("more torrents than one write may take")
            if path in ("torrents/stop", "torrents/pause"):
                return [c for h in hs for c in (("d.stop", [h.upper()]), ("d.close", [h.upper()]))]
            return [("d.start", [h.upper()]) for h in hs]
        if path == "torrents/recheck":
            self._keys(path, p, ("hashes",))
            return [("d.check_hash", [self._one(p).upper()])]
        if path == "torrents/filePrio":
            self._keys(path, p, ("hash", "id", "priority"))
            h, ids = self._one(p, "hash").upper(), self._file_ids(p)
            if p["priority"] not in ("0", "1", "2"):
                raise PermissionError("priority: 0, 1 or 2")
            return [("f.priority.set", [f"{h}:f{i}", int(p["priority"])]) for i in ids] + \
                [("d.update_priorities", [h])]
        if path == "torrents/setCategory":
            self._keys(path, p, ("category", "hashes"))
            h, lb = self._one(p), p["category"]
            n = collections.Counter((str(t.get("category")), str(t.get("category_raw")))    # read again right
                                    for t in self.torrents()                                 # before: an existing
                                    if t.get("category") and t.get("category_raw"))          # label only
            raws = {}
            for (lab, r), _c in n.most_common():
                raws.setdefault(lab, r)                    # {label: its most common stored form}, as label_raws()
            if lb in {r for _lab, r in n}:
                raw = lb                                   # a form some torrent stores now, as is (Undo puts back
                #                                            exactly what was there, even a label's rarer form)
            elif lb in raws:
                raw = raws[lb]                             # written the way the torrents with that label have it
            else:
                raise TorrentClientError(f"no rTorrent torrent has the label {lb!r} (this tool never makes one)")
            return [("d.custom1.set", [h.upper(), raw])]
        if path in ("torrents/addTags", "torrents/removeTags"):
            self._cant("tags")
        if path == "torrents/setShareLimits":
            self._cant("unlimit")
        raise PermissionError(f"{path} is not one of the rTorrent writes this tool may send")


def rt_label_undo_want(row):
    """(what the Undo of one category move in rTorrent may write: (HASH, label), ""), or (None, why). Only from this
    tool's own journal row of that move: the label the torrent had, as rTorrent stored it"""
    row = row if isinstance(row, dict) else {}
    h, before, raw = str(row.get("hash") or ""), row.get("category_before"), row.get("category_before_raw")
    if row.get("do") != "qbit-category-move" or row.get("undo_of") or row.get("client") != "rtorrent" or \
            not _QB_HASH.match(h) or not (isinstance(row.get("category_to"), str) and row["category_to"]):
        return None, "not a category move of rTorrent this tool journaled"
    if not (isinstance(before, str) and before):
        return None, "it had no label before"
    if raw is not None and not (isinstance(raw, str) and urllib.parse.unquote(raw) == before):
        return None, "its journaled label doesn't fit together"
    label = raw if raw is not None else before
    return ((h.upper(), label), "") if _RT_LABEL.match(label) else (None, "its old label isn't one this tool writes")


def rt_label_undo_refusal(method, params, want):
    """"" when (method, params) is d.custom1.set of exactly the hash and label in want (rt_label_undo_want); else why"""
    if want is None or method != "d.custom1.set" or not isinstance(params, (list, tuple)) or \
            tuple(params) != tuple(want) or not _RT_HASH.match(want[0]) or not _RT_LABEL.match(want[1]):
        return "only the old label of the one torrent in the journal's move"
    return ""


class RTorrentLabelUndo(_DlWriterMixin, RTorrentClient):
    """the Undo of one category move in rTorrent whose old label no torrent has any more (owner-approved 2026-12-27):
    a gate of its own, beside RTorrentWriter's, which still takes an existing label only. Made for one journal row; it
    writes that row's label to that row's torrent, only while it has the label the move gave it, and nothing else"""
    KIND = "rtorrent"

    def __init__(self, read_client, journal, row):
        self._writer_init(read_client, journal, 1)
        self.want, self.want_why = rt_label_undo_want(row)
        self.moved_to = row.get("category_to") if self.want else None

    def refusal(self, method, params, cap=None):
        return rt_label_undo_refusal(method, params, self.want)

    def send(self, method, params):
        self._send(method, tuple(params))

    def native(self, path, p):
        if path != "torrents/undoCategory":
            raise PermissionError(f"{path} is not the one rTorrent write a label's Undo may send")
        self._keys(path, p, ("hashes",))                   # the label is never the caller's: the journal's row holds it
        if self.want is None:
            raise PermissionError(self.want_why)
        if self._one(p).upper() != self.want[0]:
            raise PermissionError("not the torrent of that move")
        t = next((x for x in self.torrents() if str(x.get("hash") or "").upper() == self.want[0]), None)
        if t is None:                                      # read again right before
            raise TorrentClientError("the torrent isn't in rTorrent now")
        if str(t.get("category") or "") != self.moved_to:
            raise TorrentClientError(f"its label is {str(t.get('category') or 'none')!r} now, not {self.moved_to!r}: "
                                     "left alone")
        return [("d.custom1.set", list(self.want))]


TORRENT_WRITERS = {"transmission": TransmissionWriter, "deluge": DelugeWriter, "rtorrent": RTorrentWriter}

# what may run when rTorrent erases a torrent without touching its files: these commands exactly, and ruTorrent's
# history plugin (a php script handed the torrent's name and sizes). Anything else (a `execute=rm,-rf,...` recipe,
# ruTorrent's erasedata plugin, a handler this list doesn't know) refuses the erase.
RT_ERASED_SAFE = frozenset({"cat=", "ui.unfocus_download=", "d.delete_tied="})
_RT_ERASED_HISTORY = re.compile(r'execute\.nothrow=\{sh,-c,\\"\$0\\" \\"\$@\\" </dev/null >/dev/null 2>&1 &,'
                                r'php,/[A-Za-z0-9_./-]*/plugins/history/update\.php,(?![^{}]*(?:execute|rm,|erase|delete))[^{}]*\}\Z')


def rt_erase_refusal(cl, h):
    """"" when erasing torrent h in rTorrent can't delete its files, else why: its erasedata flag (d.custom5) is set or
    unreadable, or a handler of event.download.erased isn't one known to leave files alone, or they can't be read"""
    try:
        flag = cl.call("d.custom5", h.upper())
        handlers = cl.call("method.get", "", RTorrentClient.ERASED_EVENT)
    except (QbitError, PermissionError) as e:
        return f"rTorrent's erase settings can't be read ({redact(str(e))[:80]}), so an erase might delete files"
    if str(flag or "").strip() not in ("", "0"):
        return "ruTorrent's \"delete data\" is set on this torrent (d.custom5), so erasing it would delete its files"
    if not isinstance(handlers, dict):
        return "rTorrent's erase handlers can't be read, so an erase might delete files"
    odd = sorted(str(k) for k, v in handlers.items()
                 if not (isinstance(v, str) and (v in RT_ERASED_SAFE or _RT_ERASED_HISTORY.match(v))))
    if odd:
        return (f"rTorrent runs {', '.join(odd[:3])} when a torrent is erased, which this tool can't tell from a file "
                "delete (event.download.erased), so it won't erase: remove it in ruTorrent")
    return ""


def torrent_writer(kind, read_client, journal, cap, pause_ok=False, category_ok=False):
    """the writer for one torrent client: QbitWriter for every qBittorrent server (kind: a kind or a client id, tid;
    the read_client is that server's own), the kind's own for the others"""
    kind = id_kind(kind)
    if kind == "qbit":
        return QbitWriter(read_client, journal, cap, pause_ok=pause_ok, category_ok=category_ok)
    if kind not in TORRENT_WRITERS:
        raise PermissionError(f"{kind}: no writer")
    return TORRENT_WRITERS[kind](read_client, journal, cap, pause_ok=pause_ok, category_ok=category_ok)


class TorrentWriters:
    """one writer per client, made when a row of that client is first written: write(id, path, params, summary).
    kinds: the client ids whose writes are on (qbit_writes_conf()["kinds"]: "qbit", "qbit2", "deluge", ...); a row of
    any other is refused, and so is a server the snapshot didn't read. Each server gets its own writer, on its own
    read client: a write never goes to another qBittorrent than the one the row is in"""

    def __init__(self, snap, journal, cap, kinds, pause_ok=False, category_ok=False, clients=None):
        self.clients = dict(clients if clients is not None else (snap or {}).get("clients") or {})
        self.journal, self.cap, self.kinds = journal, cap, tuple(kinds)
        self.pause_ok, self.category_ok, self.made = pause_ok, category_ok, {}

    def get(self, kind):
        kind = str(kind or "qbit")
        if kind not in self.kinds:
            raise PermissionError(f"{client_label(kind)}'s writes are off")
        if kind not in self.made:
            cl = self.clients.get(kind)
            if cl is None:
                raise PermissionError(f"{client_label(kind)} isn't read")
            self.made[kind] = torrent_writer(kind, cl, self.journal, self.cap, self.pause_ok, self.category_ok)
        return self.made[kind]

    def write(self, kind, path, params, summary):
        self.get(kind).write(path, params, summary)

    def undo_label(self, move, summary):
        """the Undo of one rTorrent category move whose old label is gone (move: its journal row), while its switch is on"""
        self.get("rtorrent")                               # refused while its switch is off, or it isn't read
        RTorrentLabelUndo(self.clients["rtorrent"], self.journal, move).write(
            "torrents/undoCategory", {"hashes": move["hash"]}, summary)

    @property
    def sent(self):
        return [x for w in self.made.values() for x in w.sent]


# NZBGet's queue and history in SABnzbd's shape, so usenet_findings reads both
NZBGET_PP = {"PP_QUEUED": "Running", "LOADING_PARS": "Verifying", "VERIFYING_SOURCES": "Verifying",
             "REPAIRING": "Repairing", "VERIFYING_REPAIRED": "Verifying", "RENAMING": "Moving",
             "UNPACKING": "Extracting", "MOVING": "Moving", "EXECUTING_SCRIPT": "Running", "PP_FINISHED": "Running"}


def _nzbget_id(x):
    """the id the arrs know: the `drone` post-processing parameter they set, else NZBID"""
    for p in x.get("Parameters") or []:
        if isinstance(p, dict) and p.get("Name") == "drone" and p.get("Value"):
            return str(p["Value"])
    return str(x.get("NZBID") if x.get("NZBID") is not None else "")


def nzbget_snapshot(ng, days=7, now_ts=None):
    """NZBGet's status, queue and recent history in sab_snapshot's shape. Fails closed: ok False on any error."""
    snap = {"ok": True, "version": None, "queue": {}, "history": [], "warnings": [], "settings": {}}
    try:
        snap["version"] = ng.call("version")
        st = ng.call("status")
        groups = ng.call("listgroups", 0)
        hist = ng.call("history", False)
        if not isinstance(st, dict) or not isinstance(groups, list) or not isinstance(hist, list):
            raise TorrentClientError("NZBGet: an answer of the wrong shape")
    except (RuntimeError, PermissionError) as e:
        snap.update(ok=False, why=str(e)[:200])
        return snap
    paused = bool(st.get("DownloadPaused") or st.get("Download2Paused"))
    slots, busy = [], []
    for g in groups:
        s = str(g.get("Status") or "")
        # every other PP_, QS_ (queue script) and POST_ state is post-processing too (NZBGet adds some now and then)
        pp = NZBGET_PP.get(s) or ("Running" if s.startswith(("PP_", "QS_", "POST_")) else None)
        if pp:
            busy.append({"status": pp, "name": g.get("NZBName"), "nzo_id": _nzbget_id(g),
                         "category": g.get("Category"), "completed": None})
        else:
            slots.append({"filename": g.get("NZBName"), "status": {"PAUSED": "Paused", "FETCHING": "Fetching"}.get(
                s, s.title()), "nzo_id": _nzbget_id(g), "mb": g.get("FileSizeMB"), "mbleft": g.get("RemainingSizeMB"),
                "health": g.get("Health"), "critical_health": g.get("CriticalHealth")})
    q = {"paused": paused, "slots": slots, "status": "Paused" if paused else "Downloading" if slots else "Idle"}
    if st.get("FreeDiskSpaceMB") is not None:
        q["diskspace1"] = _sab_mb(st["FreeDiskSpaceMB"]) / 1024
    snap["queue"] = q
    cut = (now_ts or time.time()) - days * 86400
    for x in hist:
        s = str(x.get("Status") or "")
        top = s.split("/", 1)[0]
        if str(x.get("Kind") or "NZB") != "NZB" or top == "DELETED":
            continue
        ts = x.get("HistoryTime") or 0
        if ts and ts < cut:
            continue
        status = "Completed" if top == "SUCCESS" else "Failed" if top in ("FAILURE", "WARNING") else s
        snap["history"].append({"name": x.get("Name") or x.get("NZBName"), "status": status,
                                "fail_message": s if status == "Failed" else "", "category": x.get("Category"),
                                "nzo_id": _nzbget_id(x), "completed": ts,
                                "bytes": (_num_or_none(x.get("FileSizeMB")) or 0) * 1024 * 1024,
                                "storage": x.get("FinalDir") or x.get("DestDir")})
    snap["history"] += busy
    return snap


# ---------------------------------------------------------------- cross-seeds: a shared payload stays in the client
CROSS_SEED_MAX_FILES = 200000


def _payload_paths(t):
    """the client's own paths for a torrent's payload (content_path, and save_path + name)"""
    import posixpath
    out = set()
    cp = str(t.get("content_path") or "").rstrip("/")
    sp, nm = str(t.get("save_path") or "").rstrip("/"), str(t.get("name") or "")
    if cp:
        out.add(posixpath.normpath(cp))
    if sp and nm and "/" not in nm:
        out.add(posixpath.normpath(sp + "/" + nm))
    return out


def _ancestors(p):
    while "/" in p.strip("/"):
        p = p.rsplit("/", 1)[0]
        yield p


def _path_under(p, top):
    return p == top or p.startswith(top.rstrip("/") + "/")


def _local_payload(t, pm):
    if not pm:
        return None
    for p in (t.get("content_path"), (t.get("save_path") or "").rstrip("/") + "/" + str(t.get("name") or "")
              if t.get("save_path") and t.get("name") else None):
        lp = _map_path(p, pm) if p else None
        if lp:
            return os.path.normpath(lp)
    return None


def _xseed_state(snap):
    """what the cross-seed check needs, built once per snapshot: who owns which client path, each torrent's
    payload here, and (on first use) the hardlink index of the torrent folders"""
    st = snap.get("_xseed")
    if st is not None:
        return st
    pms = snap.get("path_maps") or {}
    by_path, below = collections.defaultdict(set), collections.defaultdict(set)
    local, unmapped, roots = {}, [], {os.path.normpath(r) for r in snap.get("torrent_roots") or [] if r}
    everywhere = []                       # (hash, payload here) of every copy: a torrent in two clients has two
    for h, t in torrent_rows_all(snap):   # payloads, and both count as in use
        for p in _payload_paths(t):
            by_path[p].add(h)
            for a in _ancestors(p):
                below[a].add(h)
        pm = pms.get(tid(t))                  # each server's own path_map (two qBittorrents may both say /data)
        lp = _local_payload(t, pm)
        if lp:
            local.setdefault(h, lp)       # the row in snap["torrents"] comes first: its own payload
            everywhere.append((h, lp))
            sp = _map_path(t.get("save_path"), pm) if t.get("save_path") else None
            roots.add(os.path.normpath(sp) if sp else os.path.dirname(lp))
        elif h not in unmapped:
            unmapped.append(h)
    # payloads here, by local path AND real path, many torrents per path: two clients (or two path_maps) can put
    # different client paths on the same files, which the client paths alone don't show
    by_local, below_local = collections.defaultdict(set), collections.defaultdict(set)
    for h, lp in everywhere:
        for p in {lp, os.path.realpath(lp)}:
            by_local[p].add(h)
            for a in _ancestors(p):
                below_local[a].add(h)
    st = {"by_path": by_path, "below": below, "local": local, "by_local": by_local, "below_local": below_local,
          "unmapped": unmapped, "roots": sorted(roots), "index": None}
    snap["_xseed"] = st
    return st


class _LinkIndex(collections.defaultdict):
    """{(st_dev, st_ino): [paths]}, plus .links: [(symlink path, the real path it resolves to)] for every symlink
    under the torrent roots (cross-seed's linkType "symlink" points into another torrent's payload)"""
    def __init__(self):
        super().__init__(list)
        self.links = []


UNREAD_MAX = 50                       # folders a report names that couldn't be read; its count is of them all


def shut_folders_words(paths, n=0):
    """"2 folders couldn't be read: a, b" for a report's notes. n: how many there are, when paths are the first of them"""
    n = max(n, len(paths))
    return f"{plural_n(n, 'folder')} couldn't be read: {', '.join(paths[:5])}" + (f" and {n - 5} more" if n > 5 else "")


def _hardlink_index(roots, max_files=CROSS_SEED_MAX_FILES):
    """({(st_dev, st_ino): [paths]} for every file with more than one link under the torrent roots, "") or
    (None, why) when a folder could not be read or the walk passed max_files. The Usenet folders are never walked.
    Symlinks (to files or folders) are kept in .links with their real path; one that can't be read fails closed."""
    idx, n, errs = _LinkIndex(), 0, []
    roots = sorted({os.path.normpath(r) for r in roots if r})
    top = [r for r in roots if not any(o != r and _path_under(r, o) for o in roots)]
    for root in top:
        if "/usenet/" in (root + "/").lower():
            continue
        if not os.path.isdir(root):
            # a mapped torrent folder that isn't here (not mounted): a hardlink into it can't be seen, so nothing
            # may be called "not cross-seeded" (fail closed)
            return None, f"{root} is not readable here"
        for d, dirs, files in os.walk(root, onerror=errs.append):
            if "/usenet/" in (d + "/").lower():
                dirs[:] = []
                continue
            for sub in dirs:                    # os.walk doesn't follow a symlinked folder: record it instead
                p = os.path.join(d, sub)
                if os.path.islink(p):
                    try:
                        os.readlink(p)
                    except OSError:
                        return None, f"{p} could not be read"
                    idx.links.append((p, os.path.realpath(p)))
            for f in files:
                n += 1
                if n > max_files:
                    return None, f"more than {max_files} files in the torrent folders"
                p = os.path.join(d, f)
                try:
                    s = os.lstat(p)
                except FileNotFoundError:
                    continue                    # gone mid-walk (a .!qB renamed on completion)
                except OSError:                 # 1.2.6: there, and what it links to can't be told
                    return None, f"{p} could not be read"
                if (s.st_mode & 0o170000) == 0o120000:
                    try:
                        os.readlink(p)
                    except OSError:
                        return None, f"{p} could not be read"
                    idx.links.append((p, os.path.realpath(p)))
                elif s.st_nlink > 1 and (s.st_mode & 0o170000) == 0o100000:
                    idx[(s.st_dev, s.st_ino)].append(p)
    if errs:
        return None, f"{getattr(errs[0], 'filename', None) or 'a torrent folder'} could not be read"
    return idx, ""


def _xseed_index(st):
    if st["index"] is None:
        idx, why = st["index"] = _hardlink_index(st["roots"])
        if idx is not None:
            # the walk leaves the Usenet folders out, but a torrent saved there may symlink into another's files
            # (1.2.6: one whose folder isn't here or can't be read may too: then nobody can tell)
            for lp in [p for p in st["by_local"] if usenet_forbidden(p)]:
                errs, found = [], [lp]
                for d, dirs, files in os.walk(lp, onerror=errs.append):
                    found += [os.path.join(d, x) for x in dirs + files]
                for p in found:                     # lstat, not islink: that says "no link" of one it can't look at
                    try:
                        if stat.S_ISLNK(os.lstat(p).st_mode):
                            idx.links.append((p, os.path.realpath(p)))
                    except OSError as e:
                        errs.append(e)
                if not os.path.isdir(os.path.dirname(lp)) or not all(not_there(e) for e in errs):
                    st["index"] = None, "a torrent's folder under a usenet folder could not be read"
                    break
    return st["index"]


def _payload_files(lp, max_files=CROSS_SEED_MAX_FILES):
    """[(path, lstat)] for the regular files of a payload here, or None past max_files or on a read error"""
    if os.path.isfile(lp):
        try:
            return [(lp, os.lstat(lp))]
        except OSError:
            return None
    out, errs = [], []
    for d, _, files in os.walk(lp, onerror=errs.append):
        for f in files:
            p = os.path.join(d, f)
            try:
                s = os.lstat(p)
            except FileNotFoundError:           # gone mid-walk
                continue
            except OSError:
                return None
            if (s.st_mode & 0o170000) == 0o100000:
                out.append((p, s))
            if len(out) > max_files:
                return None
    return None if errs else out


def _path_sharers(h, t, st):
    out = set()
    for p in _payload_paths(t):
        out |= st["by_path"].get(p, set()) | st["below"].get(p, set())
        for a in _ancestors(p):
            out |= st["by_path"].get(a, set())
    out.discard(h)
    return out


def _owner_of(path, st):
    for p in [path] + list(_ancestors(path)):
        if st["by_local"].get(p):
            return sorted(st["by_local"][p])[0]
    return None


def _local_sharers(h, lp, st):
    """other torrents whose payload here is the same path, inside it or around it (by local and real path)"""
    out = set()
    for p in {lp, os.path.realpath(lp)}:
        out |= st["by_local"].get(p, set()) | st["below_local"].get(p, set())
        for a in _ancestors(p):
            out |= st["by_local"].get(a, set())
    out.discard(h)
    return out


def _place(path, seen):
    """(device, inode) of a path here, or None; seen: what was looked up already"""
    if path not in seen:
        try:
            s = os.stat(path)
            seen[path] = (s.st_dev, s.st_ino)
        except OSError:
            seen[path] = None
    return seen[path]


def _same_place_sharers(h, lp, st):
    """1.2.1 (S4): _local_sharers by what the folders are, not what they are called: one folder mounted here at two
    paths (or written in other case on a disk that ignores case) has two real paths and one inode. Two mounts of one
    folder through different file systems (Unraid's /mnt/user and /mnt/cache) differ in the inode too: there, a payload
    of the same name that holds a file of the same name, size and time counts as the same"""
    if "places" not in st:
        at, below, names, seen = {}, {}, {}, {}
        for p, hs in st["by_local"].items():
            if _place(p, seen):
                at.setdefault(seen[p], set()).update(hs)
                names.setdefault(os.path.basename(p).lower(), {})[p] = hs
                for a in _ancestors(p):
                    if _place(a, seen):
                        below.setdefault(seen[a], set()).update(hs)
        st["places"] = at, below, names, seen
    at, below, names, seen = st["places"]
    me = _place(lp, seen)
    if me is None:
        return set()
    out = at.get(me, set()) | below.get(me, set())
    for a in _ancestors(lp):
        out |= at.get(_place(a, seen), set())
    mine = None
    for p, hs in names.get(os.path.basename(lp).lower(), {}).items():
        if hs <= out | {h} or seen[p][0] == me[0]:
            continue
        mine = _file_marks(lp) if mine is None else mine
        if mine & _file_marks(p):
            out |= hs
    out.discard(h)
    return out


def _file_marks(lp):
    """{(name inside the payload, size, time)} of a payload's files here"""
    return {(os.path.relpath(p, lp).lower(), s.st_size, s.st_mtime_ns) for p, s in _payload_files(lp) or () if s.st_size}


def _xs_names(hashes, snap):
    names = [str((snap.get("torrents") or {}).get(h, {}).get("name") or h) for h in sorted(hashes)]
    return ", ".join(names[:3]) + (f" and {len(names) - 3} more" if len(names) > 3 else "")


PARTIAL_EXT = ".!qB"                # qBittorrent's ending for an unfinished file on disk (its own setting)
UNFINISHED_EXTS = (PARTIAL_EXT, ".part")        # and Transmission's: a file with one of these after a torrent's path is in use


def _partial_payload(t, snap):
    """1.1.3 (P-02, the owner's yes of 2026-12-22): the unfinished file of a single-file qBittorrent torrent, here, when
    only that is on disk: qBittorrent names the finished file (its path isn't here) while the file it is writing has
    .!qB after the name. None for anything else: another client, a finished torrent or one whose progress isn't known,
    a path that is here (a broken symlink too), or a .!qB that is no regular file"""
    prog = t.get("progress")
    if id_kind(tid(t)) != "qbit" or isinstance(prog, bool) or not isinstance(prog, (int, float)) or prog >= 1:
        return None
    lp = _xseed_state(snap)["local"].get(str(t.get("hash") or "").lower())
    if not lp or lp.endswith(PARTIAL_EXT) or os.path.lexists(lp):
        return None
    fp = lp + PARTIAL_EXT
    return fp if os.path.isfile(fp) and not os.path.islink(fp) else None


def _usenet_words(paths, snap):
    """usenet_place_words for a torrent's paths here: the clients' folders by the one rule (usenet_own_folders), against
    the folders the torrent clients save to"""
    st = _xseed_state(snap)
    if "usenet" not in st:
        maps = [str(v) for pm in (snap.get("path_maps") or {}).values() for v in (pm or {}).values()]
        untold = snap.get("usenet_untold") or ()
        st["usenet"] = maps, usenet_own_folders(snap.get("usenet_roots") or [], maps, snap.get("usenet_known") or (), untold), untold
    return usenet_place_words(paths, *st["usenet"])


def _partial_place_reason(lp, fp, snap):
    """why an unfinished file (fp, its finished name lp) may not go with its torrent because of where it is: a Usenet
    download folder, or a folder that isn't a known torrent folder (qBittorrent's save paths, torrent_roots), both with
    symlinks resolved. "" when its place is fine"""
    why = _usenet_words((lp, fp), snap)
    if why:
        return f"its unfinished file is {why}"
    roots = _xseed_state(snap)["roots"]
    if not any(_path_under(fp, r) for r in roots) or \
            not any(_path_under(os.path.realpath(fp), os.path.realpath(r)) for r in roots):
        return NOT_TORRENT_FOLDER_WORDS
    return ""


def removal_shared_reason(t, snap, clean=None):
    """shared_payload_reason for the two removals that may take a torrent's files with it (Remove… on Queue, and queue
    cleaning): the same, and one saved in the library itself stays (library_place_reason). An unfinished single-file
    torrent with only its .!qB file on disk is checked by that file (_partial_payload), with every check of the finished
    one and its place (_partial_place_reason). The category
    change and the torrent buttons (qbit_files_ok) keep using shared_payload_reason: nothing changes for them. clean: only queue cleaning gives it
    ({"limit": never_above_percent}), for queue_clean_shared_reason"""
    if clean is not None:
        return queue_clean_shared_reason(t, snap, clean.get("limit") or 0, clean)
    fp = _partial_payload(t, snap)
    if not fp:
        return shared_payload_reason(t, snap) or library_place_reason(t, snap)
    return _partial_place_reason(fp[:-len(PARTIAL_EXT)], fp, snap) or shared_payload_reason(t, snap, partial=fp) or \
        library_place_reason(t, snap)


def _unread_app(snap):
    """the app that couldn't be read for a check of this snapshot, by its name here"""
    return snap["unread"][0][0] if snap.get("unread") else "an app"


def library_place_reason(t, snap, save=False):
    """1.2.1: "" when the torrent isn't saved in the library itself; else why it stays (Remove…, queue cleaning and Undo
    this search run, as qbit_library_refusal does for the torrent buttons): deleting its files would delete the title's
    own. Reads each app's root folders only, once a snapshot, and only for a torrent that would otherwise go. Without
    storage.path_map the client's own path is compared with the app's. save (queue_clean_shared_reason): nor may its save
    folder be in the library, where an unfinished torrent lies somewhere else for now"""
    st = _xseed_state(snap)
    if "library_roots" not in st:
        ask = snap.get("library_roots")
        st["library_roots"] = ask() if callable(ask) else (set(), set())
    if st["library_roots"] is None:
        return f"{_unread_app(snap)}'s root folders couldn't be read, so library files can't be ruled out"
    told, here = st["library_roots"]
    lp, seen = st["local"].get(str(t.get("hash") or "").lower()), {}
    pairs = [(p.replace("\\", "/"), r) for p in _payload_paths(t) for r in told]
    pairs += [(p, r) for p in ((lp, os.path.realpath(lp)) if lp else ()) for x in here for r in (x, os.path.realpath(x))]
    inside = {_place(p, seen) for p in (lp, *_ancestors(lp))} - {None} if lp else set()     # one folder at two paths
    into = False
    if save:
        sp = os.path.normpath(str(t.get("save_path") or "").replace("\\", "/"))
        sl = os.path.normpath(_map_path(sp, (snap.get("path_maps") or {}).get(tid(t)) or {}) or "")
        into = any(_path_under(sp, r) for r in told) or any(
            _path_under(p, q) for p in {sl, os.path.realpath(sl)} for r in here for q in (r, os.path.realpath(r)))
    if into or any(_path_under(p, r) or _path_under(r, p) for p, r in pairs) or inside & {_place(r, seen) for r in here}:
        return "it is in (or holds) an app's root folder: library files are never deleted with a torrent"
    return ""


NOT_HERE_WORDS = "its files aren't readable here, so a hardlinked cross-seed can't be ruled out"
# 1.3.0: a torrent with 0 bytes has no file yet, so nothing is unreadable about it
EMPTY_UNPROVEN_WORDS = "nothing is downloaded yet, and no other torrent here shows that the folder setting (path_map) is right"
EMPTY_WORDS = "nothing is downloaded yet, but it can't be told that its folder here is empty"
NOT_TORRENT_FOLDER_WORDS = "its unfinished file isn't in a known torrent download folder"
UNFINISHED_WORDS = "it is unfinished, with data in its client's folder for incomplete torrents"
# not checking or waiting for a check, moving, in error or stopped halfway
EMPTY_STATES = ("downloading", "stalledDL", "forcedDL", "queuedDL")
MAGNET_STATES = ("metaDL", "forcedMetaDL")   # its file list isn't known yet; an older qBittorrent sends no has_metadata
# "finished" at 0 bytes: a torrent whose every file qBittorrent skipped (its excluded file names: an .exe). Its size, which
# counts the wanted files only, is 0 then
SKIPPED_STATES = ("stoppedUP", "pausedUP", "stalledUP", "queuedUP", "uploading", "forcedUP")


def _unfinished_folders(t, snap):
    """1.2.6: where qBittorrent keeps this torrent's unfinished files, as its own paths: the torrent's download_path and the
    client's temp_path when that is on. None: its preferences can't be read, or don't say. Read once a client and check"""
    seen = snap.setdefault("_temp_folders", {})
    cid = tid(t)
    if cid not in seen:
        try:
            p = _snap_client(snap, t).preferences()
            on, at = p.get("temp_path_enabled"), p.get("temp_path")
            seen[cid] = None if not isinstance(on, bool) or (on and not (isinstance(at, str) and at)) else [at] if on else []
        except Exception:                           # noqa: BLE001  anything at all: not known, so the torrent stays
            seen[cid] = None
    own = t.get("download_path")
    if seen[cid] is None or (own is not None and not isinstance(own, str)):
        return None
    return sorted({*seen[cid], *([own] if own else [])})


def _with_unfinished(t, snap):
    """(this snapshot with qBittorrent's folders for unfinished files among the torrent folders, those folders here): for
    queue cleaning's own check alone, so the category move and the torrent buttons never see them. (None, []) when they
    aren't known, there are none, one isn't mapped or readable here, or one is, holds or lies in a Usenet folder"""
    at = _unfinished_folders(t, snap)
    pm = (snap.get("path_maps") or {}).get(tid(t))
    here = [_map_path(p, pm) if pm else None for p in at or []]
    if not here or not all(here):
        return None, []
    here = sorted({os.path.normpath(p) for p in here})
    for p in here:
        try:
            names = os.listdir(p)
        except OSError:
            return None, []
        if len(p.strip("/").split("/")) < 2 or _usenet_words((p,), snap) or any(x.lower() == "usenet" for x in names):
            return None, []
    more = snap.setdefault("_with_unfinished", {})
    if tuple(here) not in more:
        more[tuple(here)] = {k: v for k, v in dict(snap, torrent_roots=[*(snap.get("torrent_roots") or []), *here]).items()
                             if k != "_xseed"}
    return more[tuple(here)], here


def _map_entry(p, pm):
    """the path_map entry that maps this client path (_map_path's own choice), or None"""
    return next((s for s in sorted(pm, key=len, reverse=True) if p == s.rstrip("/") or p.startswith(s.rstrip("/") + "/")), None)


# a torrent that isn't finished and doesn't wait for a check either: what its client says it has must be on the disk
DATA_STATES = (*EMPTY_STATES, "stoppedDL", "pausedDL")


def _map_proven_by_data(t, snap, folders, pm):
    """1.3.0 (the owner's yes of 2026-12-29): the proof without a finished torrent, as the apps clear those away after the
    import. An unfinished torrent of the same client, with data, that lies in one of these folders and is here through
    path_map with all the bytes its client says it has, really on the disk; and every folder can be listed and is on the
    same file system as that data. The entry of path_map is the same for all of them (_map_proven asked). Any torrent of
    the client with data in one of these folders that isn't found here says no: something is missing. One limit: a mount
    of its own under the save path that is gone, with no torrent there to miss, looks like an empty folder"""
    here = [os.path.normpath(_map_path(p, pm)) for p in folders]
    try:
        devs = set()
        for p in here:
            os.listdir(p)
            devs.add(os.stat(p).st_dev)
    except OSError:
        return False
    if len(devs) != 1:
        return False
    h, proven = str(t.get("hash") or "").lower(), False
    for o, x in torrent_rows_all(snap):
        at = os.path.normpath(str(x.get("content_path") or ""))
        if o == h or tid(x) != tid(t) or x.get("completed") == 0 or not any(_path_under(at, p) and at != p for p in folders):
            continue
        lp = _local_payload(x, pm)
        lp = next((p for p in (lp, f"{lp}{PARTIAL_EXT}") if lp and os.path.lexists(p)), None)
        if lp is None:
            return False
        got, files = x.get("completed"), _payload_files(lp)
        if x.get("state") in DATA_STATES and _byte_count(got) and files and sum(s.st_size for _, s in files) >= got and \
                sum(s.st_blocks for _, s in files) > 0 and {s.st_dev for _, s in files} == devs:
            proven = True
    return proven


def _map_proven(t, snap, folders):
    """1.2.6: is path_map known to be right for this torrent's folders (the client's own paths, its save path first)? An empty
    folder says nothing when it is the wrong one. The proof is another finished torrent of the same client, with the very
    same save path, that is found through path_map with all its bytes; each other folder must be mapped by that entry, and
    not lack what the client has there: the bare folder under a mount that is gone looks empty too. Without such a
    torrent, an unfinished one with data may prove it (_map_proven_by_data)"""
    pm = (snap.get("path_maps") or {}).get(tid(t)) or {}
    norm = lambda p: os.path.normpath(str(p or ""))  # noqa: E731
    save, h = norm(folders[0]), str(t.get("hash") or "").lower()
    entry = _map_entry(save, pm)
    if entry is None or any(_map_entry(norm(p), pm) != entry for p in folders):
        return False
    for o, x in torrent_rows_all(snap):
        at = norm(x.get("content_path"))
        if o != h and tid(x) == tid(t) and x.get("completed") != 0 and any(
                _path_under(at, norm(p)) and at != norm(p) for p in folders[1:]):
            lp = _local_payload(x, pm)
            if not lp or not (os.path.lexists(lp) or os.path.lexists(lp + PARTIAL_EXT)):
                return False
    for o, x in torrent_rows_all(snap):
        size = x.get("size")
        if o == h or tid(x) != tid(t) or x.get("progress") != 1 or norm(x.get("save_path")) != save or \
                isinstance(size, bool) or not isinstance(size, (int, float)) or size <= 0:
            continue
        lp = _local_payload(x, pm)
        if lp and _path_under(lp, os.path.normpath(_map_path(save, pm))) and \
                sum(s.st_size for _, s in _payload_files(lp) or ()) >= size:
            return True
    return _map_proven_by_data(t, snap, [norm(p) for p in folders], pm)


def never_downloaded(t, snap):
    """1.2.6 (the owner's yes of 2026-12-27): True when both qBittorrent and the disk say that this torrent never got a
    byte. The client: a waiting or a finished state, with progress, completed, downloaded and uploaded all 0. The last two
    count over its whole life, so one whose files were moved away or imported never passes. A number that is missing or
    odd: not known. One added on top of files that are there already (a cross-seed that waits for its check) says 0 too, so
    its state may not be a check's, and path_map must be proven right (_map_proven). The disk: nothing by its name, nor
    with .!qB or .part, in every folder it could be in, each of them mapped and readable here; a broken symlink is something"""
    state, size = t.get("state"), t.get("size")
    skipped = state in SKIPPED_STATES and not isinstance(size, bool) and size == 0
    if id_kind(tid(t)) != "qbit" or not (state in EMPTY_STATES or skipped) or t.get("has_metadata") is False:
        return False
    if any(isinstance(t.get(k), bool) or not isinstance(t.get(k), (int, float)) or t[k] != 0
           for k in ("progress", "completed", "downloaded", "uploaded")):
        return False
    pm = (snap.get("path_maps") or {}).get(tid(t))
    temp, save = _unfinished_folders(t, snap), t.get("save_path")
    if not pm or temp is None or not isinstance(save, str) or not save or not t.get("name") or not t.get("content_path"):
        return False
    bases = [os.path.normpath(_map_path(p, pm) or "") for p in (save, *temp)]
    if not all(b.startswith("/") for b in bases):
        return False
    names = {str(t["name"])}
    for p in _payload_paths(t):
        lp = _map_path(p, pm)
        base = next((b for b in sorted(bases, key=len, reverse=True) if lp and _path_under(os.path.normpath(lp), b)), None)
        first = os.path.relpath(os.path.normpath(lp), base).split("/")[0] if base else "."
        if first == ".":                            # saved straight into the folder, or somewhere else: can't be told
            return False
        names.add(first)
    if any("/" in x or x in (".", "..") for x in names) or not _map_proven(t, snap, (save, *temp)):
        return False
    try:
        return not any({x + e for e in ("", *UNFINISHED_EXTS)} & set(os.listdir(b)) or
                       any(os.path.lexists(f"{b}/{x}{e}") for e in ("", *UNFINISHED_EXTS)) for b in bases for x in names)
    except OSError:
        return False


def _not_here_words(t, snap):
    """NOT_HERE_WORDS, or what is true of a torrent that has 0 bytes by its client's own word (words only: it stays)"""
    if any(isinstance(t.get(k), bool) or not isinstance(t.get(k), (int, float)) or t[k] != 0 for k in ("completed", "downloaded")):
        return NOT_HERE_WORDS
    temp, save = _unfinished_folders(t, snap), t.get("save_path")
    if (snap.get("path_maps") or {}).get(tid(t)) and temp is not None and isinstance(save, str) and save and \
            not _map_proven(t, snap, (save, *temp)):
        return EMPTY_UNPROVEN_WORDS
    return EMPTY_WORDS


def queue_clean_shared_reason(t, snap, limit=0, used=None):
    """removal_shared_reason for queue cleaning alone, with the two exceptions the owner approved on 2026-12-27 (AGENTS.md,
    docs/write-gates.md). Every other check still runs, and wins:
    - a torrent that never got a byte (never_downloaded) has no file that could be shared;
    - an unfinished file in qBittorrent's own folder for unfinished files counts as in a torrent folder, only for a
      torrent known to be below limit (queue_clean.never_above_percent).
    With no limit set, or not below it, every unfinished torrent with data in that folder stays, a season's folder too,
    and one of which that folder can't be told.
    used: a dict that gets which one it was, so it is asked again right before the removal"""
    why = removal_shared_reason(t, snap)
    if id_kind(tid(t)) != "qbit" or why not in ("", NOT_HERE_WORDS, NOT_TORRENT_FOLDER_WORDS):
        return why
    if why == NOT_HERE_WORDS:
        if not never_downloaded(t, snap):
            return _not_here_words(t, snap)
        out = shared_payload_reason(t, _with_unfinished(t, snap)[0] or snap, empty=True) or \
            library_place_reason(t, snap, save=True)
        if not out and used is not None:
            used["exception"] = "empty"
        return out
    prog = t.get("progress")
    known = isinstance(prog, (int, float)) and not isinstance(prog, bool)
    if known and prog >= 1:
        return why
    folders = _unfinished_folders(t, snap)
    if folders is not None and not any(_path_under(p, os.path.normpath(f)) for p in _payload_paths(t) for f in folders):
        return why                                  # it is in its own place, as before 1.2.6
    if not limit or not known or prog * 100 >= limit:
        return why or UNFINISHED_WORDS
    more, here = _with_unfinished(t, snap)
    at = _xseed_state(snap)["local"].get(str(t.get("hash") or "").lower())
    if not more or not at or not any(_path_under(at, p) and at != p for p in here):
        return why or UNFINISHED_WORDS
    out = removal_shared_reason(t, more) or library_place_reason(t, more, save=True)
    if not out and used is not None:
        used["exception"] = "unfinished"
    return out


def shared_payload_reason(t, snap, partial=None, empty=False):
    """"" when the torrent's payload is known not to be shared with another torrent; else why it stays in the
    client. Files in a Usenet folder always stay (AGENTS.md), whoever put them there. Fails closed: a path the client
    doesn't give, no path_map for its client, files not readable here, a torrent folder that couldn't be walked, a
    torrent outside the path_map or a torrent client of the arrs' that isn't read here all mean "can't tell", so it stays.
    partial: removal_shared_reason's unfinished file, checked in place of the finished one that isn't here yet; both
    names are looked for in the other torrents' paths and in every symlink. empty: queue_clean_shared_reason's torrent that
    never got a byte (never_downloaded): no file of it has to be here, every other check is the same"""
    st = _xseed_state(snap)
    h = str(t.get("hash") or "").lower()
    kind = t.get("client_kind") or "qbit"
    here = st["local"].get(h)
    # a client on Windows writes C:\\usenet\\complete
    why = "in a Usenet folder" if any(usenet_forbidden(p.replace("\\", "/")) for p in _payload_paths(t)) else \
        _usenet_words((here,), snap)
    if why:
        return f"its files are {why}"
    if t.get("also_in"):
        return "cross-seeded: also in " + ", ".join(snap_label(snap, k) for k in t["also_in"])
    if not _payload_paths(t):
        return f"{DL_CLIENT_LABELS.get(kind, kind)} gives no path for it, so a cross-seed can't be ruled out"
    others = _path_sharers(h, t, st)
    if others:
        return f"cross-seeded: {_xs_names(others, snap)} use{'s' if len(others) == 1 else ''} the same files"
    pm = (snap.get("path_maps") or {}).get(tid(t))          # the server it is in: its own path_map
    pmn = f"{kind}.path_map" if tid(t) == kind else f"the path_map of qbit {tid(t)}"
    if not pm:
        return f"no {pmn}, so a hardlinked cross-seed can't be ruled out"
    lp = st["local"].get(h) or _local_payload(t, pm)
    if not lp:
        return f"its path is outside {pmn}, so a hardlinked cross-seed can't be ruled out"
    if not empty and not os.path.exists(partial or lp):
        # R22-04: the reason fills a narrow State cell on Queue: no path in it (a long path made the row 566 px tall)
        return NOT_HERE_WORDS
    if os.path.islink(lp) or (partial and os.path.islink(partial)):
        return f"its payload here is a symlink ({lp}), so what it shares can't be ruled out"
    others = _local_sharers(h, lp, st) | (_local_sharers(h, partial, st) if partial else set())
    if others:
        return f"cross-seeded: {_xs_names(others, snap)} use{'s' if len(others) == 1 else ''} the same files here"
    others = [x for x in st["unmapped"] if x != h]
    if others:
        return f"{len(others)} torrent(s) sit outside the path_map, so a hardlinked cross-seed can't be ruled out"
    idx, why = _xseed_index(st)
    if idx is None:
        return f"cross-seed check incomplete ({why})"
    files = [] if empty else _payload_files(partial or lp)
    if files is None:
        return "its files could not all be read, so a hardlinked cross-seed can't be ruled out"
    if any(usenet_forbidden(p) for p, _ in files):
        return "some of its files are in a Usenet folder"
    for p, s in files:
        if s.st_nlink < 2:
            continue
        for o in idx.get((s.st_dev, s.st_ino), ()):
            if not _path_under(o, partial or lp):
                owner = _owner_of(o, st)
                return "cross-seeded: hardlinked with " + (_xs_names({owner}, snap) if owner and owner != h else o)
        if partial:                             # no arr imports an unfinished file: its other link is somebody's
            return "its unfinished file has a second hardlink outside the torrent folders"
    others = _same_place_sharers(h, partial or lp, st)
    if others:
        return f"cross-seeded: {_xs_names(others, snap)} use{'s' if len(others) == 1 else ''} the same files here"
    reals = [os.path.realpath(x) for x in (lp, partial) if x]
    for link, target in getattr(idx, "links", ()):
        if _path_under(link, lp):
            if _usenet_words((target,), snap):
                return "some of its files are in a Usenet folder"
            continue                            # a link inside this payload itself
        if any(_path_under(target, real) or _path_under(real, target) for real in reals):
            owner = _owner_of(link, st)
            return "cross-seeded: symlinked from " + (_xs_names({owner}, snap) if owner and owner != h else link)
    return _away_reason(t, snap, st, files) or _deluge_files_reason(t, snap, st, partial or lp, files) or _untold_client_reason(snap, st)


def _untold_client_reason(snap, st):
    """1.2.1 (S4): "" when every torrent client Radarr, Sonarr, Lidarr and Readarr name is one this tool reads; else why
    the torrent stays: a torrent in the other client may use the same files, and nothing here would show it. Asked last
    and once a snapshot (qbit_snapshot's "untold": a call that reads the apps' lists)"""
    if "untold" not in st:
        ask = snap.get("untold")
        st["untold"] = ask() if callable(ask) else []
    if st["untold"] is None:
        return f"{_unread_app(snap)}'s list of download clients couldn't be read, so a cross-seed can't be ruled out"
    if not st["untold"]:
        return ""
    more = len(st["untold"]) - 1
    return f"{st['untold'][0]}{f' (and {more} more)' if more else ''}, so a cross-seed can't be ruled out"


AWAY_SECONDS = 20                     # reading file lists of torrents whose files are missing here, a snapshot


def _unfinished_exts(x):
    """the endings this torrent's client gives a file it hasn't finished: Transmission's .part counts for its own torrents
    only (1.3.0, the owner's yes of 2026-12-29)"""
    return UNFINISHED_EXTS if id_kind(tid(x)) == "transmission" else (PARTIAL_EXT,)


def _payload_gone(lp, exts=(PARTIAL_EXT,)):
    """1.2.7: is nothing of this torrent here? Its file or folder isn't there or can't be looked at, or the folder holds no
    file (a hidden one, such as .DS_Store, is none). That is what it looks like when its mount is gone. exts:
    _unfinished_exts, for a single file its client is still writing"""
    for p in (lp, *(lp + e for e in exts)):
        try:
            if not stat.S_ISDIR(os.stat(p).st_mode):
                return False
        except OSError as e:
            if not not_there(e):
                return True
            continue
        if any(not x.startswith(".") for _d, _dirs, files in os.walk(p) for x in files):
            return False
    return True


def _payload_short(x, lp, dirs):
    """1.2.8: may some of this torrent's files be missing here, though something is at its path lp? Yes when it has no folder
    of its own (lp is one of dirs, its save folders here: what lies there may be anybody's), or its folder holds fewer bytes than its
    client has of it. Not a proof: then its files are looked for by name (_listed_gone)"""
    if lp in dirs:
        return True
    if not os.path.isdir(lp):
        return False
    here = 0
    for d, _dirs, files in os.walk(lp):
        for f in files:
            try:
                here += os.stat(os.path.join(d, f)).st_size
            except OSError:
                pass                                    # a link that leads nowhere, or can't be looked at: not here
    size, left = x.get("size"), x.get("amount_left")
    return not _byte_count(size) or not _byte_count(left) or here < size - left


def _listed_gone(files, at, sizes, exts=(PARTIAL_EXT,)):
    """is a file of one of these sizes, of a torrent's [(name, size)], at none of the places it could be? at: (its folders
    here, its own path here). exts: _unfinished_exts"""
    for name, size in files:
        if size not in sizes:
            continue
        ps = [f"{d}/{name}" for d in at[0]] + [f"{at[1]}/{name.split('/', 1)[-1]}"]
        if not any(os.path.exists(p + e) for p in ps for e in ("", *exts)):
            return True
    return False


def _name_sizes(v):
    """a kept [[name, size]] list, or None when it isn't one"""
    if isinstance(v, list) and v and all(isinstance(z, list) and len(z) == 2 and isinstance(z[0], str) and z[0] and
                                         _byte_count(z[1]) for z in v):
        return v
    return None


def _listed_files(listed, names):
    """what a client's file list says: its files' sizes; with names, [[name, size]] of the files it wants and has some of.
    False: the list can't be used"""
    try:
        if not listed or not all(_byte_count(f.get("size")) for f in listed):
            return False
        if not names:
            return {f["size"] for f in listed}
        if not all(isinstance(f.get("name"), str) and f["name"] for f in listed):
            return False
        return [[f["name"].replace("\\", "/"), f["size"]] for f in listed if f.get("priority") != 0 and f.get("progress") != 0]
    except (AttributeError, TypeError):
        return False


def _had_data(x):
    """1.2.10: does the client say that this torrent ever had data? One checked again while its disk was away starts over at
    0%, and says 0 completed like one that never got a byte: what it moved and seeded over its whole life is left"""
    return any(isinstance(x.get(k), (int, float)) and not isinstance(x[k], bool) and x[k] > 0
               for k in ("completed", "downloaded", "uploaded", "seeding_time")) or \
        hours_since_finished(x, time.time()) is not None


def _started_over(x):
    """1.2.10: is this torrent below 100% though its client says that it finished or seeded before, or at 0% though it had data?
    Then what lies at its path may be new pieces in the bare folder of a disk that is away: it says nothing of its old files"""
    p = known_progress(x)
    return (p is None or p < 1) and (_had_data({"seeding_time": x.get("seeding_time"), "completion_on": x.get("completion_on")}) or
                                     p == 0 and _had_data(x))


def _own_sizes(t, snap, st):
    """1.2.10: (the sizes of the files this torrent's own client lists, ""): an unfinished file is smaller here than the file it
    will be, and another torrent lists that one. (None, why it stays) when they can't be read now. Asked once a snapshot"""
    h = str(t.get("hash") or "").lower()
    own = st.setdefault("away_own", {})
    if h not in own:
        if st["away_left"] <= 0:
            return None, f"cross-seed check incomplete ({plural_n(1, 'file list')} {KEEP_LATE}"
        t0 = time.monotonic()
        try:
            own[h] = _listed_files(_snap_client(snap, t).get("torrents/files", hash=h), False)
        except (QbitError, PermissionError, AttributeError, TypeError, ValueError):
            own[h] = None
        st["away_left"] -= time.monotonic() - t0
    if own[h] is None:
        return None, f"cross-seed check incomplete (the file list of {_xs_names({h}, snap)} {KEEP_UNREAD}"
    return (own[h], "") if own[h] else (None, "cross-seed check incomplete (its own file list gives no sizes)")


def _away_rows(snap):
    """[[hash, row, what is known of its files or None, where they could be or None]] of every torrent whose files are missing
    here and that may have some: it isn't a magnet link without metadata, nor one that waits at 0% and never had any. What an earlier
    snapshot read is filled in: a hash stands for one list of files. Known of one with nothing here: its files' sizes.
    1.2.8: something is there, but not all of it (_payload_short): their names and sizes, and the fourth is set. Deluge's
    own are left to _deluge_files_reason: it has every list in one answer, and asks the same of each file"""
    rows, out = [r for r in torrent_rows_all(snap) if r[1].get("client_kind") != "deluge"], []
    known = read_json_quiet(snap["away_sizes"]()) if snap.get("away_sizes") else None
    for o, x in rows:
        pm = (snap.get("path_maps") or {}).get(tid(x))
        lp = _local_payload(x, pm)
        if not lp or x.get("has_metadata") is False or (x.get("state") in MAGNET_STATES and not known_progress(x)) or \
                (known_progress(x) == 0 and x.get("state") in EMPTY_STATES and not _had_data(x)):
            continue
        dirs = [os.path.normpath(p) for p in (_map_path(x[k], pm) for k in ("save_path", "download_path")
                                              if isinstance(x.get(k), str) and x[k]) if p]
        gone = _payload_gone(lp, _unfinished_exts(x)) or _started_over(x)          # no name or size here speaks for one that started over
        if not gone and not _payload_short(x, lp, dirs):
            continue
        was = known.get(tid(x)) if isinstance(known, dict) else None
        was = was.get(o) if isinstance(was, dict) else None
        if gone:
            out.append([o, x, set(was) if isinstance(was, list) and was and all(_byte_count(z) for z in was) else None, None])
        else:
            out.append([o, x, _name_sizes(was), (dirs, lp)])
    return out


def _away_keep(snap, rows):
    """write down what was read, for the torrents whose files are still missing"""
    sizes = collections.defaultdict(dict)
    for o, x, got, _at in rows:
        if got:
            sizes[tid(x)][o] = sorted(got)
    try:
        write_json_atomic(snap["away_sizes"](), sizes)
    except OSError:
        pass                                    # then the next snapshot reads them again


def _away_reason(t, snap, st, files):
    """1.2.7: "" when no torrent whose files are missing here (_away_rows) can use these files (1.2.8: of one that has only
    some of them here, the files that aren't, by their own names); else why the torrent stays:
    its links to them would be out of sight. Two torrents that use one file have a file of one size, so only a torrent
    with such a file keeps this one: files that were cleaned up while their torrents stayed don't keep the rest. A list
    without usable sizes: can't tell. Nor when the client didn't give one, or AWAY_SECONDS are over: the next snapshot asks
    again or goes on from there, and these two have endings of their own (KEEP_UNREAD, KEEP_LATE), so that queue cleaning
    holds the row until then. files: _payload_files of this one; one that isn't known to be finished counts with the sizes
    its client lists too (_own_sizes)"""
    h, done = str(t.get("hash") or "").lower(), (known_progress(t) or 0) >= 1
    sizes = {s.st_size for _, s in files if s.st_size}
    if not files or done and not sizes:
        return ""
    if "away" not in st:
        st["away"], st["away_left"], st["away_asked"] = _away_rows(snap), AWAY_SECONDS, set()
    rows, news, why, late, unread = [r for r in st["away"] if r[0] != h], False, "", 0, ""
    if rows and not done:
        more, why = _own_sizes(t, snap, st)
        if why:
            return why
        sizes |= more - {0}
    for row in sorted(rows, key=lambda r: r[2] is None):           # what is known first
        o, x, got, at = row
        if at and got and o not in st["away_asked"] and _listed_gone(got, at, sizes, _unfinished_exts(x)):
            got = None                          # a kept list may be old (a file renamed or no longer wanted): ask first
        if got is None and st["away_left"] <= 0:
            late += 1
            continue
        if got is None:
            t0 = time.monotonic()
            try:
                listed = _snap_client(snap, x).get("torrents/files", hash=o)
            except (QbitError, PermissionError, AttributeError, TypeError, ValueError):
                got = ""                        # no answer: not asked again in this snapshot
            else:
                got = _listed_files(listed, bool(at))
            st["away_asked"].add(o)
            st["away_left"] -= time.monotonic() - t0
            row[2], news = got, news or bool(got)
        if got == "":
            unread = unread or o                # one that keeps failing doesn't stop the others from being read
        elif got is False or (_listed_gone(got, at, sizes, _unfinished_exts(x)) if at else got & sizes):
            why = f"cross-seed check incomplete (the files of {_xs_names({o}, snap)} are missing here)"
            break
    if news and snap.get("away_sizes"):
        _away_keep(snap, st["away"])
    if not why and unread:
        why = f"cross-seed check incomplete (the file list of {_xs_names({unread}, snap)} {KEEP_UNREAD}"
    elif not why and late:
        why = f"cross-seed check incomplete ({plural_n(late, 'file list')} {KEEP_LATE}"
    return why


def _deluge_files_reason(t, snap, st, lp, here):
    """1.1.6 (X1-2): "" when Deluge's own file lists prove that the payload at lp is all of this torrent and that no
    Deluge torrent uses it; else why it stays. A Deluge torrent's name is only a label, so the path built from it may
    not exist, or hold one file of several. Every torrent of a Deluge is asked, whichever client t is in. A file that
    isn't here can't be this payload's unless it has the size of one of its files: then nobody can tell. here:
    _payload_files(lp)"""
    h = str(t.get("hash") or "").lower()
    rows = [(o, x) for o, x in torrent_rows_all(snap) if x.get("client_kind") == "deluge"]
    if not rows:
        return ""
    if "deluge_files" not in st:
        try:
            st["deluge_files"] = _snap_client(snap, rows[0][1]).all_files()
        except (QbitError, PermissionError, AttributeError, TypeError, ValueError):
            st["deluge_files"] = None
    lists = st["deluge_files"]
    if lists is None:
        return "Deluge's file lists couldn't be read, so a shared file can't be ruled out"
    pm = (snap.get("path_maps") or {}).get("deluge")
    ids = {(s.st_dev, s.st_ino) for _, s in here}
    sizes = {s.st_size for _, s in here if s.st_size}
    if t.get("client_kind") == "deluge":
        sizes |= {z for _, z, _ in lists.get(h, ("", []))[1] if z and _byte_count(z)}
    for o, x in sorted(rows, key=lambda r: r[0] != h):           # its own files first
        save, files = lists.get(o, ("", []))
        who = "its own files" if o == h else f"the files of {_xs_names({o}, snap)}"
        if not files:
            if o != h and x.get("has_metadata") is False:
                continue                                         # a magnet link with no file list yet: no files
            return f"Deluge gives no list of {who}, so a shared file can't be ruled out"
        for name, size, prio in files:
            p = _map_path(f"{save.rstrip('/')}/{name}", pm) if save and name and isinstance(name, str) else None
            if not p:
                return f"Deluge gives no path here for {who}, so a shared file can't be ruled out"
            p = os.path.normpath(p)
            if o == h:
                if not _path_under(p, lp) and not _path_under(p + PARTIAL_EXT, lp):
                    return "Deluge keeps some of its files outside the folder its name says, and those weren't checked"
                continue
            if _path_under(p, lp):
                return f"cross-seeded: {_xs_names({o}, snap)} uses the same files"
            if _byte_count(size) and size not in sizes:
                continue                                         # no file of this payload has that size
            try:
                s = os.stat(p)
            except OSError:
                if prio == 0:
                    continue                                     # a skipped file is never written
                return (f"{_xs_names({o}, snap)} has a file in Deluge that isn't here, the size of one of these, so a "
                        "shared file can't be ruled out")
            if (s.st_dev, s.st_ino) in ids:
                return f"cross-seeded: {_xs_names({o}, snap)} uses the same files"
    return ""


def cross_seed_groups(snap, max_files=CROSS_SEED_MAX_FILES):
    """torrents that share a payload: the same path, one inside the other, in two clients, or hardlinked files in
    the torrent folders this tool can read. -> {"groups": [{"hashes", "names", "categories", "how"}], "unknown": n}.
    Report only."""
    st = _xseed_state(snap)
    ts = snap.get("torrents") or {}
    parent, how = {}, collections.defaultdict(set)

    def find(x):
        parent.setdefault(x, x)
        while parent[x] != x:
            x = parent[x]
        return x

    def union(a, b, why):
        ra, rb = find(a), find(b)
        if ra != rb:
            parent[ra] = rb
            how[rb] |= how.pop(ra, set())
        how[rb].add(why)
    for h, t in ts.items():
        for o in _path_sharers(h, t, st):
            union(h, o, "same files")
        if t.get("also_in"):
            how[find(h)].add("in two clients")
    owner, unknown, budget = {}, len(st["unmapped"]), max_files
    for h, lp in sorted(st["local"].items()):
        files = _payload_files(lp, budget) if os.path.exists(lp) else None
        if files is None:
            unknown += 1
            continue
        budget = max(0, budget - len(files))
        for p, s in files:
            if s.st_nlink < 2:
                continue
            o = owner.setdefault((s.st_dev, s.st_ino), h)
            if o != h and find(o) != find(h):
                union(h, o, "hardlinks")
    groups = collections.defaultdict(list)
    for h in list(parent):
        groups[find(h)].append(h)
    out = []
    for r, hs in groups.items():
        if len(hs) < 2 and "in two clients" not in how.get(r, ()):
            continue
        out.append({"hashes": sorted(hs), "names": [str(ts[h].get("name") or h) for h in sorted(hs)],
                    "categories": sorted({str(ts[h].get("category") or "") for h in hs}),
                    "how": sorted(how.get(r, ()))})
    return {"groups": sorted(out, key=lambda g: g["names"]), "unknown": unknown}


# ---------------------------------------------------------------- torrent hygiene: untracked, orphaned, share limits
TORRENT_HYGIENE_LOOKUPS = 300


def _outside_link(h, st):
    """True when a file of the torrent has a link outside the torrent folders (where an arr's library link lives),
    False when none does, None when that can't be told"""
    lp = st["local"].get(h)
    if not lp or not os.path.exists(lp):
        return None
    idx, _ = _xseed_index(st)
    files = _payload_files(lp) if idx is not None else None
    if files is None:
        return None
    return any(s.st_nlink > 1 and s.st_nlink > len(idx.get((s.st_dev, s.st_ino), ())) for p, s in files)


def arr_history_lookup(clients):
    """hash -> True (an arr has a history entry for it), False (none has), None (an arr could not be asked)"""
    def has(h):
        unknown = False
        for n, (cli, app, ver) in clients.items():
            try:
                r = cli.get(f"/history?page=1&pageSize=1&downloadId={urllib.parse.quote(str(h).upper())}")
            except Exception:
                unknown = True
                continue
            recs = r.get("records") if isinstance(r, dict) else r
            if not isinstance(recs, list):       # 1.2.7: null, {} or a message says nothing about its history
                unknown = True
            elif recs:
                return True
        return None if unknown else False
    return has


def torrent_hygiene(snap, tracked, history_has, max_lookups=TORRENT_HYGIENE_LOOKUPS):
    """report only. tracked: lower-case download ids in the arrs' queues (None: a queue wasn't read, then nothing is
    reported). -> {"untracked": torrents in an arr category no arr queue or history knows, "orphans": torrents with
    no link outside the torrent folders and no arr queue or history entry, "not_checked": n, "note"}"""
    out = {"untracked": [], "orphans": [], "not_checked": 0, "note": ""}
    if tracked is None:
        out["note"] = f"an app's {QUEUE_NOT_WHOLE}: untracked and orphaned torrents not checked"
        return out
    st = _xseed_state(snap)
    cats = {d["category"] for d in (snap.get("arr_clients") or {}).values() if d.get("category")}
    lookups = 0
    for h, t in sorted((snap.get("torrents") or {}).items(), key=lambda x: x[1].get("added_on") or 0):
        if h in tracked:
            continue
        in_cat = t.get("category") in cats
        linked = _outside_link(h, st)
        if not in_cat and linked is not False:
            continue
        if lookups >= max_lookups:
            out["not_checked"] += 1
            continue
        lookups += 1
        if history_has(h) is not False:
            continue                                  # known to an arr, or unknown: not reported
        row = {"hash": h, "name": t.get("name"), "category": t.get("category"), "state": t.get("state"),
               "client": snap_label(snap, tid(t)),
               "gb": round((t.get("size") or 0) / 1e9, 2), "added_on": t.get("added_on")}
        if in_cat:
            out["untracked"].append(row)
        if linked is False:
            out["orphans"].append(dict(row, why="no link outside the torrent folders and no app queue or history "
                                                "entry"))
    return out


def share_limit_findings(snap, targets):
    """client-wide share limits that stop or remove torrents before an indexer's seed target. targets:
    {(instance, indexer): (ratio, minutes)} from the arrs. Report only. Radarr and Sonarr set a per-torrent limit on
    qBittorrent, Transmission and Deluge grabs when the indexer has a seed target; the client-wide one still applies
    to anything added by hand or grabbed before the target was set."""
    out = []
    for kind, cl in sorted((snap.get("clients") or {}).items()):
        lbl = DL_CLIENT_LABELS.get(kind, kind)
        fn = getattr(cl, "share_limits", None)
        try:
            lim = fn() if fn else None
        except (QbitError, PermissionError) as e:
            out.append({"client": lbl, "text": f"{lbl}: share limits not read ({str(e)[:100]})"})
            continue
        if lim is None:
            out.append({"client": lbl, "text": f"{lbl}: share limits not read (no setting this tool reads)"})
            continue
        for (inst, ix), (r, m) in sorted(targets.items(), key=lambda x: (str(x[0][0]), str(x[0][1]))):
            if r and lim.get("ratio") is not None and lim["ratio"] < r:
                out.append({"client": lbl, "text": f"{lbl}'s share limit ({lim.get('action') or 'stop'}) is ratio "
                            f"{lim['ratio']:g}; {ix} ({inst}) wants {r:g}"})
            if m and lim.get("minutes") is not None and lim["minutes"] < m:
                out.append({"client": lbl, "text": f"{lbl}'s share limit ({lim.get('action') or 'stop'}) is "
                            f"{lim['minutes']:g} min of seeding; {ix} ({inst}) wants {m:g}"})
    return out


# ---------------------------------------------------------------- content blocker
CONTENT_RULES_DEFAULT = {
    "video": ["mkv", "mp4", "avi", "m4v", "ts", "m2ts", "mts", "wmv", "mov", "mpg", "mpeg", "vob", "webm", "flv",
              "iso", "img", "bdmv", "ifo", "bup", "clpi", "mpls", "bdjo", "m2v", "evo"],
    "subtitle": ["srt", "sub", "idx", "ass", "ssa", "sup", "vtt", "smi"],
    "extra": ["nfo", "txt", "jpg", "jpeg", "png", "sfv", "md5", "xml", "url", "torrent", "nzb", "par2", "cue", "log",
              "flac", "mp3", "aac", "ac3", "dts", "eac3", "m4a", "ogg", "opus", "wav", "mka", "rar", "zip", "7z",
              "r00", "r01"],
    "blocked": ["exe", "scr", "lnk", "bat", "cmd", "vbs", "vbe", "msi", "pif", "zipx", "arj", "jse", "wsf", "ps1",
                "hta", "cpl", "apk", "dll", "reg"],
    "_blocked_why": "no .com/.js: tracker addresses (www.site.com) end in those",
    "readme_bait": r"codec|player|install|download.*(here|now)|password|keygen|crack|activate",
    "sample_mb": 150,
}


def content_rules(model):
    p = os.path.join(os.path.dirname(model.data_path), "content-rules.json")
    r = {k: v for k, v in CONTENT_RULES_DEFAULT.items() if not k.startswith("_")}
    try:
        with open(p) as fh:
            r.update({k: v for k, v in json.load(fh).items() if not k.startswith("_")})
    except (OSError, ValueError, TypeError):
        pass
    extra = (model.c.get("queue_clean") or {}).get("extra_malware_patterns") \
        if isinstance(model.c.get("queue_clean"), dict) else None
    r["malware_globs"] = malware_patterns(os.path.dirname(model.data_path)) + \
        (extra_malware_rx(extra) if not extra_malware_errors(extra) else [])
    return r


def content_rules_print(rules):
    """a short fingerprint of content_rules' answer (saved with the verdicts it made)"""
    say = json.dumps([rules, RARBG_MARKER], sort_keys=True, default=lambda x: x.pattern)
    return hashlib.sha1(say.encode()).hexdigest()[:16]


def extra_malware_errors(pats):
    """queue_clean.extra_malware_patterns: up to EXTRA_MALWARE_MAX regexes of at most 200 characters that compile"""
    if pats is None or pats == []:
        return []
    if not isinstance(pats, list) or not all(isinstance(x, str) and x.strip() for x in pats):
        return ["queue_clean.extra_malware_patterns must be a list of regexes (strings)"]
    if len(pats) > EXTRA_MALWARE_MAX:
        return [f"queue_clean.extra_malware_patterns: at most {EXTRA_MALWARE_MAX} patterns"]
    for x in pats:
        if len(x) > 200:
            return [f"queue_clean.extra_malware_patterns: {x[:40]!r}... is over 200 characters"]
        try:
            re.compile(x)
        except re.error as e:
            return [f"queue_clean.extra_malware_patterns: {x[:60]!r} does not compile ({e})"]
    return []


def extra_malware_rx(pats):
    """the owner's patterns, each matched against a whole base name: (?:pattern)\\Z with re.match, case-insensitive"""
    return [re.compile(f"(?:{x})\\Z", re.I) for x in pats or [] if isinstance(x, str) and x.strip()]


MALWARE_PATTERNS_FILE = "malware-patterns.json"


def malware_patterns(data_dir=None):
    """the pinned community malware file-name patterns (data/malware-patterns.json; never fetched), lowercase"""
    p = os.path.join(data_dir or os.path.join(TOOL_DIR, "data"), MALWARE_PATTERNS_FILE)
    try:
        with open(p) as fh:
            pats = json.load(fh).get("patterns") or []
    except (OSError, ValueError, TypeError, AttributeError):
        return []
    return [str(x).strip().lower() for x in pats if isinstance(x, str) and x.strip()][:500]


def malware_pattern_hit(name, globs):
    """the pattern a file's base name matches (case-insensitive), or "" ; never a file under BDMV/ (disc menus)"""
    import fnmatch
    n = str(name or "").replace("\\", "/")
    if not globs or "/bdmv/" in "/" + n.lower():
        return ""
    base = n.rsplit("/", 1)[-1].strip().lower()
    for g in globs:
        if isinstance(g, str):
            if fnmatch.fnmatchcase(base, g):
                return g
        elif g.match(base):                     # an extra_malware_patterns regex
            return "re:" + g.pattern[3:-3]
    return ""


# RARBG put this file (99 bytes) into its own releases, so that a site copying them gave itself away. The name is fixed here:
# never a setting, never a pattern
RARBG_MARKER = "RARBG_DO_NOT_MIRROR.exe"
RARBG_MARKER_UNDER = 1024


def rarbg_marker(files, rules):
    """1.3.0 (the owner's yes of 2026-12-29): the name of RARBG's marker file when this torrent may have it, else None. Exactly
    that name, in the torrent's own folder or beside its files, of 1 to 1,023 bytes, and next to it one video that is
    wanted, no sample and 90% or more of the whole torrent. A size that isn't known is no size"""
    size = lambda f: f.get("size") if _byte_count(f.get("size")) else 0  # noqa: E731
    rows = [f for f in files or [] if isinstance(f, dict)]
    mine = [f for f in rows if str(f.get("name") or "").rsplit("/", 1)[-1] == RARBG_MARKER]
    if len(mine) != 1 or str(mine[0]["name"]).count("/") > 1 or not 0 < size(mine[0]) < RARBG_MARKER_UNDER:
        return None
    video = tuple("." + x.lower() for x in rules["video"])
    for f in rows:
        base = str(f.get("name") or "").rsplit("/", 1)[-1]
        if base.lower().endswith(video) and f.get("priority") != 0 and not re.search(r"\bsample\b", base, re.I) and \
                size(f) >= max(rules["sample_mb"] * 1048576, 0.9 * sum(size(x) for x in rows)):
            return mine[0]["name"]
    return None


def wanted_video(files, rules):
    """does the torrent have a video its client is to download, that is no sample?"""
    video = tuple("." + x.lower() for x in rules["video"])
    return any(isinstance(f, dict) and str(f.get("name") or "").lower().endswith(video) and f.get("priority") != 0 and
               not re.search(r"\bsample\b", str(f["name"]).rsplit("/", 1)[-1], re.I) for f in files or [])


def classify_files(files, rules, app=None):
    """torrents/files -> (verdict, detail, junk names). verdict: "malware" (an executable or other blocked file),
    "junk" (no video, or junk next to the video: report only) or None. Disc structures (BDMV, VIDEO_TS, .iso, .m2ts) are video."""
    blocked = {x.lower() for x in rules["blocked"]}
    video = {x.lower() for x in rules["video"]}
    ok_ext = video | {x.lower() for x in rules["subtitle"]} | {x.lower() for x in rules["extra"]}
    bait = re.compile(rules["readme_bait"], re.I)
    bad, junk, vids = [], [], []
    marker = rarbg_marker(files, rules)
    for f in files or []:
        name = str(f.get("name") or "")
        if marker and name == marker:
            continue                                  # left out; another blocked file beside it still makes it malware
        base = name.rsplit("/", 1)[-1]
        ext = base.rsplit(".", 1)[-1].lower() if "." in base else ""
        size = f.get("size") or 0
        skipped = f.get("priority") == 0
        if ext in blocked or re.search(DANGEROUS_EXT + r"\s*$", base, re.I) or \
                malware_pattern_hit(name, rules.get("malware_globs")):
            if not (ext == "jar" and "/BDMV/" in "/" + name):     # Blu-ray menus carry .jar under BDMV/JAR
                # 2026-12-21 (owner): a blocked file marks the whole release as fake even when the client is set not
                # to download it (qBittorrent's excluded file names): the rest of such a torrent is bait too
                bad.append(name)
                continue
        if skipped:
            continue                                  # not downloaded: qB skips it (never junk)
        if ext in video:
            if re.search(r"\bsample\b", base, re.I) and size < rules["sample_mb"] * 1048576:
                junk.append(name)
            else:
                vids.append(name)
            continue
        if ext in ("txt", "nfo", "url") and bait.search(base):
            junk.append(name)
            continue
        if ext not in ok_ext and ext:
            junk.append(name)
    if bad:
        return "malware", f"blocked file(s) in the torrent: {', '.join(b.rsplit('/', 1)[-1] for b in bad[:3])}", bad
    if files and not vids:
        return "junk", "no video file in the torrent: " + ", ".join(j.rsplit("/", 1)[-1] for j in junk[:3]), junk
    if junk:
        return "junk", f"{len(junk)} junk file(s) next to the video", junk
    return None, "", []


# ---------------------------------------------------------------- structured import verdicts
# ImportRejectionReason names. The v3 API never sends the enum: ImportRejectionResource has only Reason and Type, and
# the mapper sets Reason = rejection.Message (Radarr and Sonarr ManualImportResource). So a real answer is
# {"reason": "Unknown Series", "type": "permanent"}; import_reason_name maps that text back to the enum name below.
# An enum name in reason (another shape, a fork, a future API) is still taken as it is.
IMPORT_REASONS = {
    "not_upgrade": {"NotQualityUpgrade", "NotRevisionUpgrade", "NotCustomFormatUpgrade", "EpisodeAlreadyImported",
                    "MovieAlreadyImported", "AlreadyImported", "ExistingFileHasBetterQuality"},
    "needs_you": {"NotCustomFormatUpgradeAfterRename", "UnknownSeries", "UnknownMovie", "FileLocked",
                  "MinimumFreeSpace", "UnableToParse", "InvalidSeasonOrEpisode", "UnverifiedSceneMapping",
                  "InvalidFilePath", "SeriesFolder", "MovieFolder", "Error", "DecisionError", "Unknown",
                  "EpisodeNotFoundInRelease", "MissingAbsoluteEpisodeNumber", "FullSeason", "PartialSeason",
                  "SampleIndeterminate", "EpisodeUnmonitored", "MovieUnmonitored", "UnsupportedExtension",
                  # the import-as reasons (IMPORT_AS_REASONS): the arr can't tell which title the file belongs to
                  "MatchedToMovieById", "MatchedToSeriesById", "NotInGrabHistory"},
    "failed_import": {"Sample", "NoAudio", "ArchiveFile", "MultiPartMovie"},
    "malware": {"DangerousFile", "ExecutableFile"},
    "will_resolve": {"TitleTba", "TitleMissing"},
}
IMPORT_REASON_CAT = {r: c for c, rs in IMPORT_REASONS.items() for r in rs}
# the arrs' own rejection texts (ImportRejection(ImportRejectionReason.X, "...") in Radarr and Sonarr
# MediaFiles/*Import), first match wins: AfterRename before the plain Custom Format upgrade
IMPORT_REASON_TEXTS = [(re.compile(rx, re.I), name) for rx, name in (
    (r"^Caution: Found potentially dangerous file", "DangerousFile"),
    (r"^Caution: Found executable file", "ExecutableFile"),
    (r"^Not a Custom Format upgrade.*\bAfterRename\b", "NotCustomFormatUpgradeAfterRename"),
    (r"^Not a Custom Format upgrade", "NotCustomFormatUpgrade"),
    (r"^Not a quality revision upgrade", "NotRevisionUpgrade"),
    (r"^Not an upgrade for existing", "NotQualityUpgrade"),
    (r"^Episode file already imported", "EpisodeAlreadyImported"),
    (r"^Movie file already imported", "MovieAlreadyImported"),
    (r"^Unknown Series\s*$", "UnknownSeries"),
    (r"^Unknown Movie\s*$", "UnknownMovie"),
    (r"^Unable to parse file", "UnableToParse"),
    (r"^Invalid season or episode", "InvalidSeasonOrEpisode"),
    (r"^Not enough free space", "MinimumFreeSpace"),
    (r"^Locked file, try again later", "FileLocked"),
    (r"^Episodes? .* (was|were) not found in the grabbed release", "EpisodeNotFoundInRelease"),
    (r"does not have an absolute episode number and recently aired", "MissingAbsoluteEpisodeNumber"),
    (r"^Single episode file contains all episodes", "FullSeason"),
    (r"^Partial season packs are not supported", "PartialSeason"),
    (r"^Unable to determine if file is a sample", "SampleIndeterminate"),
    (r"^Sample\s*$", "Sample"),
    (r"^No audio tracks detected", "NoAudio"),
    (r"suspected multi-part file", "MultiPartMovie"),
    (r"has a TBA title and recently aired", "TitleTba"),
    (r"does not have a title and recently aired", "TitleMissing"),
    (r"individual episode mappings on TheXEM", "UnverifiedSceneMapping"),
    (r"^Unexpected error processing file", "Error"),
    (r"matched to series by id", "MatchedToSeriesById"),
    (r"matched to movie by id", "MatchedToMovieById"),
    (r"was not found in the grab history", "NotInGrabHistory"),
)]


def import_reason_name(rj):
    """a rejections[] entry -> the ImportRejectionReason name ("" when the text is not one the arrs send). The
    reason is the message text on every v3 API; an enum name there (another shape) is taken as it is."""
    reason = str((rj or {}).get("reason") or "").strip()
    if reason in IMPORT_REASON_CAT:
        return reason
    text = str((rj or {}).get("message") or reason)
    for rx, name in IMPORT_REASON_TEXTS:
        if rx.search(text):
            return name
    return ""


def import_verdict(items):
    """/manualimport items -> (category, detail, file_score) from rejections[].reason (the arr's text, mapped by
    import_reason_name), or (None, "", None) when no reason is one this knows (the message regexes then decide)"""
    cats, why, score = [], [], None
    open_files = 0          # files with no reason this knows: not imported yet, or their import failed
    for it in items or []:
        s = it.get("customFormatScore")
        if isinstance(s, (int, float)):
            score = s if score is None else max(score, s)
        item_cats = set()
        for rj in it.get("rejections") or []:
            reason = import_reason_name(rj)
            c = IMPORT_REASON_CAT.get(reason)
            if c:
                cats.append(c)
                why.append(reason)
                item_cats.add(c)
        if not item_cats:
            open_files += 1
    if not cats:
        return None, "", score
    # one file the arr can't place is enough for a person to look; else the most common verdict
    for c in ("malware", "needs_you", "will_resolve", "not_upgrade", "failed_import"):
        if c in cats:
            if c in ("not_upgrade", "failed_import") and open_files:
                # part of a season pack already imported or junk says nothing about the rest of it
                return "needs_you", (f"{plural_n(open_files, 'file')} in it not imported, for a reason this tool can't "
                                     "tell; the rest: " + ", ".join(sorted(set(why))))[:200], score
            return c, "import rejected: " + ", ".join(sorted(set(why)))[:180], score
    return None, "", score


# ---------------------------------------------------------------- grab loops
GRAB_LOOP_HINTS = {
    "will_resolve": "{App} waits for the episode title and imports on its own. Removing it only grabs another release "
                    "that waits too. Set Episode Title Required to 'Only for bulk season releases' (Apps → fix) and "
                    "make sure no other queue cleaner removes these.",
    "not_upgrade": "{App} doesn't count these releases as upgrades over the file you have: check the profile's cutoff "
                   "and the formats (Explain).",
    "failed_import": "The releases are samples, have no audio or are archives: try another indexer or block the group.",
    "malware": "The releases carry executable files: fakes from the indexer. Block them there.",
    "needs_you": "{App} can't match the files on its own: import one by hand from the Queue (Import…).",
}
GRAB_LOOP_BY_HAND = ("Each grab that failed was picked by hand in an interactive search. Try again later, or pick a "
                     "release from another group or indexer.")
GRAB_LOOP_OTHER_TOOL = ("Something besides Optimizearr marks these failed in {App}: if another queue cleaner runs, let "
                        "one tool clean the queue.")


def queue_block_message(rs):
    """the arr's first status message on a download's queue rows (why it waits or won't import), <= 200 chars, or
    "" """
    for r in rs or []:
        for sm in (r.get("statusMessages") or []) if isinstance(r, dict) else []:
            for m in (sm.get("messages") or []) if isinstance(sm, dict) else []:
                if isinstance(m, str) and m.strip():
                    return app_words(m.strip())[:200]
    return ""


def grab_loop_why(app, dl, fail_msg, ours):
    """why one download of a loop left the queue without an import, in plain words"""
    App = app.capitalize()
    if dl in (ours or {}):
        return f"removed by Optimizearr: {ours[dl]}"
    if fail_msg is None:
        return "left the queue with no import and no failure recorded (removed without a blocklist, or by the client)"
    if fail_msg.strip().lower() == "manually marked as failed":
        return f"marked failed through {App}'s API by another tool or by hand (blocklisted, searched again)"
    return f"{App}: {fail_msg}" if fail_msg.strip() else "marked failed"


def grab_loop_hint(app, said, why, by_hand=False):
    """one line on what to do, from the arr's own block messages (the queue-clean classifier) or the removals.
    by_hand: every grab that failed was picked in an interactive search"""
    App = app.capitalize()
    cats = [IMPORT_REASON_CAT.get(import_reason_name({"reason": m})) for m in said]
    for c in ("will_resolve", "malware", "failed_import", "needs_you", "not_upgrade"):
        if c in cats:
            return GRAB_LOOP_HINTS[c].replace("{App}", App)
    if by_hand:
        return GRAB_LOOP_BY_HAND
    if any("by another tool or by hand" in w for w, _ in why):
        return GRAB_LOOP_OTHER_TOOL.replace("{App}", App)
    return ""


EARLY_IMPORT_HOURS = 48
_EPISODE_NO = re.compile(r"s\d{1,4}\W{0,2}e\d|(?<!\d)\d{1,2}x\d{2}(?!\d)|(?<![a-z])e(?:p|pisode)?\W?\d|(?<!\d)\d{4}\W\d{2}\W\d{2}"
                         r"|(?<!\d)\d{1,4}(?!\d)", re.I)


# 1.2.10: what a release name holds besides its title, episode and group. It says nothing about which episode a file is
_NAME_TAG_RX = re.compile(r"(?<![a-z0-9])(?:" + "|".join((
    r"\d{3,4}[pi]", r"(?:2160|1440|1080|720|576|540|480|360)", r"[48]k", r"u?hd", r"fhd", r"sd", r"blu[ ._-]?ray", r"b[dr]",
    r"remux", r"web", r"dl", r"rip", r"(?:web|b[dr]|dvd|hd|tv)[ ._-]?rip", r"web[ ._-]?dl", r"hd[ ._-]?tv", r"[ps]dtv", r"dvd",
    r"[xh][ ._-]?26[456]", r"26[456]", r"hevc", r"avc", r"av1", r"vp9", r"xvid", r"divx", r"(?:8|10|12)?[ ._-]?bits?",
    r"hi10p?", r"hdr(?:10)?(?:\+|plus)?", r"dv", r"dovi", r"sdr", r"hlg", r"atmos",
    r"(?:dts(?:[ ._-]?(?:hd|x))?(?:[ ._-]?ma)?|true[ ._-]?hd|e?[ ._-]?ac[ ._-]?3|ddp?a?|dd\+|aac|flac|opus|mp3)(?:[ ._-]?\d[ .]\d)?",
    r"\d\.\d(?:ch)?", r"amzn", r"nf", r"dsnp", r"hmax", r"hulu", r"atvp", r"pcok", r"pmtp", r"itunes",
    r"proper", r"repack", r"rerip", r"internal", r"hybrid", r"complete", r"season", r"episode", r"multi", r"dual", r"audio",
    r"dub(?:bed)?", r"subs?", r"english", r"real", r"uncensored", r"uncut", r"extended", r"video", r"movie", r"film", r"file",
    r"new", r"the", r"and", r"for", r"with", r"from")) + r")(?![a-z0-9])", re.I)
_EPISODE_MARK_RX = re.compile(r"s\d{1,4}\W{0,2}e\d|(?<!\d)\d{1,2}x\d{2}(?!\d)|(?<![a-z])e(?:p|pisode)?\W?\d|(?<!\d)\d{4}\W\d{2}\W\d{2}"
                              r"|(?<![a-z0-9])s\d{1,2}(?![a-z0-9])", re.I)
_NO_TITLE_RX = re.compile(r"(?<![a-z])(?:read ?me|sample|setup|install(?:er)?|instructions?|password|codec|player|trailer)(?![a-z])", re.I)
_CODED_RX = re.compile(r"(?=[a-z]*\d)(?=\d*[a-z])[a-z0-9]{16,}\Z", re.I)
_COMMON_WORDS = frozenset(("the", "and", "a", "of", "for", "with", "from", "to", "in"))


def _name_words(x):
    return re.findall(r"[^\W_]+", str(x or "").lower())


def episode_numbers(e):
    """the numbers a file of this episode (Sonarr's record) may be called: its own, the absolute or a scene number, season
    and episode together (606), and its air date (20261230, 261230, 1230)"""
    out = {e.get(k) for k in ("episodeNumber", "absoluteEpisodeNumber", "sceneEpisodeNumber", "sceneAbsoluteEpisodeNumber")}
    for a, b in (("seasonNumber", "episodeNumber"), ("sceneSeasonNumber", "sceneEpisodeNumber")):
        if _plain_int(e.get(a)) and _plain_int(e.get(b)):
            out.add(e[a] * 100 + e[b])
    for d in (e.get("airDate"), str(e.get("airDateUtc") or "")[:10]):
        m = re.match(r"(\d{4})-(\d{2})-(\d{2})\Z", str(d or ""))
        if m:
            y, mo, da = m.groups()
            out |= {int(y + mo + da), int(y[2:] + mo + da), int(mo + da)}
    return out - {None}


def name_fits(name, release, series, eps):
    """1.2.10: is a video called this one of the episodes eps (Sonarr's records) of series, grabbed as release? "fits";
    "unrelated"; or "coded" (a scrambled Usenet name: it says nothing). Any episode mark fits, also another number: scene
    and TVDB numbers differ. Queue cleaning asks too (128): only "unrelated" for every video keeps an early one a fake"""
    stem = os.path.splitext(re.split(r"[\\/]", str(name or ""))[-1])[0].lower()
    title, said = _name_words(series.get("title")), _name_words(stem)
    whole = "".join(title)
    own = [_name_words(_NAME_TAG_RX.sub(" ", str(e.get("title") or "").lower())) for e in eps]     # the episode's own title
    if any(len("".join(w)) > 3 and "".join(w) in "".join(said) for w in own):
        return "fits"
    mine = set(title) - _COMMON_WORDS or set(title)
    if _EPISODE_MARK_RX.search(stem) or set(said) & mine or whole and (whole in said or len(whole) > 3 and whole in "".join(said)):
        return "fits"
    left, rel = (_name_words(_NAME_TAG_RX.sub(" ", str(x or "").lower())) for x in (stem, release))
    words = lambda xs: {w for x in xs for w in re.findall(r"[^\W\d_]{3,}", x)}  # noqa: E731
    if words(left) & (words(rel) | words(mine) | words(w for t in own for w in t) - _COMMON_WORDS):
        return "fits"
    if _CODED_RX.match(stem):
        return "coded"
    if _NO_TITLE_RX.search(stem):
        return "unrelated"
    nums = {int(x) for x in (re.sub(r"\A(\d+)v\d\Z", r"\1", w) for w in left) if re.match(r"[0-9]{1,8}\Z", x)}     # 17v2: a version
    good = {int(x) for x in rel if re.match(r"[0-9]{1,8}\Z", x)} - set(range(1900, 2100))       # a year says nothing
    good |= {int(x) for x in title + [w for t in own for w in t] if re.match(r"[0-9]{1,8}\Z", x)}.union(*(episode_numbers(e) for e in eps))
    return "fits" if nums & good else "unrelated"


def early_import(r, release):
    """1.2.6: what the page says of an episode imported over EARLY_IMPORT_HOURS before it airs, from a file whose name doesn't
    fit the release it was grabbed as, the series or the episode (name_fits; a fake: "readme.mkv", "web.mkv"); None
    for any other. Many real releases are early: the date alone says nothing. r: the import's history record, with its
    episode; release: the grab's name, "" when it isn't known (then nothing is said)"""
    ep, data = r.get("episode"), r.get("data")
    if not isinstance(ep, dict) or not isinstance(data, dict) or not release:
        return None
    air, at = parse_utc(ep.get("airDateUtc")), parse_utc(r.get("date"))
    name = re.split(r"[\\/]", str(data.get("droppedPath") or ""))[-1]
    if not air or not at or not name or air - at <= EARLY_IMPORT_HOURS * 3600:
        return None
    stem = os.path.splitext(name)[0]
    words = lambda x: set(re.findall(r"[^\W\d_]{3,}", str(x).lower()))  # noqa: E731
    series = r.get("series") if isinstance(r.get("series"), dict) else {}
    fit = name_fits(name, release, series, [ep])
    if fit == "fits" or fit == "coded" and (
            _EPISODE_NO.search(stem) or words(stem) & (words(release) | words(series.get("title") or ""))):
        return None
    return {"title": str(series.get("title") or "?")[:200], "seriesId": r.get("seriesId"), "episodeId": r.get("episodeId"),
            "season": ep.get("seasonNumber"), "episode": ep.get("episodeNumber"), "file": name[:200],
            "release": str(release)[:300], "at": str(r.get("date") or "")[:19], "airs": str(ep.get("airDateUtc") or "")[:19],
            "days": round((air - at) / 86400, 1)}


def grab_loops(cli, app, days=7, queued=(), now_ts=None, min_count=3, ours=None, blocks=None, left=None, gone=None,
               came=None, early=None):
    """titles grabbed again and again without an import: {key: {title, grabs, failed, imported, releases, why, said,
    hint}}. A season pack's many rows count once (by downloadId). min_count: queue_clean.grab_loop_max (a fixed 3
    here made a lower setting do nothing). ours: {downloadId (upper): Optimizearr's removal reason}; blocks:
    {downloadId (upper): the arr's last queue status message, as queue-clean saw it}. left: the downloads (upper)
    that were in the queue at the last check; gone: {downloadId (upper): when a check first missed it}, added to here.
    early: a list that gets early_import's rows, from the same history.
    came: gets {downloadId (upper): when all it was grabbed for were last imported, by any download ("" when not)}.
    "last" on a loop is {why: when that last happened}, only where that is known. A loop whose movie or episodes
    were all imported after its last failed grab, by any download (a season pack too), is over and left out: it
    no longer stops a removal from searching again. A download still in the queue is not counted against its title."""
    now_ts = now_ts or time.time()
    since = utc_from_ts(now_ts - days * 86400).strftime("%Y-%m-%dT%H:%M:%SZ")
    inc = "&includeMovie=true" if app == "radarr" else "&includeSeries=true&includeEpisode=true"
    recs = history_since(cli, since, ["grabbed", "downloadFailed", "downloadFolderImported"], inc)
    ht = HISTORY_TYPES[app]
    ours = ours or {}
    blocks = blocks or {}

    def et(r):
        e = r.get("eventType")
        return next((k for k, v in ht.items() if e in (k, v, str(v))), e)
    by_dl = collections.defaultdict(lambda: {"eps": set(), "item": None, "title": "", "src": "", "at": "", "hand": False})
    imported, failed, fail_at = set(), {}, {}
    got = {}                                  # movie or episode id -> its latest import, by any download
    for r in recs:
        e = et(r)
        at = str(r.get("date") or "")
        if e == "downloadFolderImported":
            ik = r.get("movieId") if app == "radarr" else r.get("episodeId")
            if ik is not None and at > got.get(ik, ""):
                got[ik] = at
        dl = str(r.get("downloadId") or "").upper()
        if not dl:
            continue
        if e == "grabbed":
            d = by_dl[dl]
            d["item"] = r.get("movieId") if app == "radarr" else r.get("seriesId")
            if r.get("episodeId"):
                d["eps"].add(r["episodeId"])
            d["title"] = ((r.get("movie") or r.get("series") or {}).get("title")) or d["title"] or "?"
            d["src"] = r.get("sourceTitle") or d["src"]
            d["at"] = max(d["at"], at)
            d["hand"] = (r.get("data") if isinstance(r.get("data"), dict) else {}).get(
                "releaseSource") == "InteractiveSearch"
        elif e == "downloadFolderImported":
            imported.add(dl)
        elif e == "downloadFailed":
            failed[dl] = app_words((r.get("data") or {}).get("message") or "")[:200]
            fail_at[dl] = max(fail_at.get(dl, ""), at)
    for r in recs if early is not None and app == "sonarr" else ():
        # the file that is there now: an import of the same episode since then replaced it
        if et(r) == "downloadFolderImported" and str(r.get("date") or "") == got.get(r.get("episodeId")):
            try:
                x = early_import(r, (by_dl.get(str(r.get("downloadId") or "").upper()) or {}).get("src"))
            except Exception as e:            # noqa: BLE001  only a report: the count of failed grabs below goes on without it
                print(f"  one early import couldn't be judged ({type(e).__name__})")
                continue
            if x:
                early.append(x)
    if early:                                 # a file that was deleted since needs nobody
        try:
            dead = [(r.get("episodeId"), str(r.get("date") or "")) for r in history_since(cli, since, ["episodeFileDeleted"])]
        except Exception:                     # noqa: BLE001  not read: the rows stay
            dead = []
        early[:] = [x for x in early if not any(e == x["episodeId"] and d[:19] > x["at"] for e, d in dead)]
    q = {str(x).upper() for x in queued}
    gone = {} if gone is None else gone
    known = q | imported | set(failed) | set(ours)
    for dl in known & set(gone):
        del gone[dl]                          # back in the queue, or its history says what happened
    for dl in set(left or ()) - known:
        gone.setdefault(dl, utc_from_ts(now_ts).strftime("%Y-%m-%dT%H:%M:%SZ"))
    loops = collections.defaultdict(lambda: {"title": "", "grabs": 0, "failed": 0, "imported": 0, "releases": [],
                                             "downloads": [], "_rel": [], "_why": collections.Counter(),
                                             "_items": set(), "_last_fail": "", "said": [], "_hand": True,
                                             "_when": collections.defaultdict(list)})
    if came is not None:
        for dl, d in by_dl.items():
            what = {d["item"]} if app == "radarr" else d["eps"]
            if what - {None}:
                came[dl] = min(got.get(x, "") for x in what)
    for dl, d in by_dl.items():
        if d["item"] is None:
            continue
        key = f"{d['item']}" if app == "radarr" else f"{d['item']}:{','.join(str(x) for x in sorted(d['eps']))}"
        L = loops[key]
        L["title"] = d["title"]
        L["grabs"] += 1
        L["downloads"].append(dl)
        L["_items"] |= {d["item"]} if app == "radarr" else d["eps"]
        if dl in imported:
            L["imported"] += 1
        elif dl not in q:
            L["failed"] += 1                  # grabbed, gone from the queue, never imported (or marked failed)
            L["_hand"] = L["_hand"] and d["hand"]
            w = grab_loop_why(app, dl, failed.get(dl), ours)
            L["_why"][w] += 1
            L["_when"][w].append((fail_at.get(dl) or gone.get(dl) or "", d["at"]))
            L["_last_fail"] = max(L["_last_fail"], d["at"])
        if d["src"]:
            L["_rel"].append((d["at"], d["src"]))
        m = blocks.get(dl)
        if m and m not in L["said"] and len(L["said"]) < 3:
            L["said"].append(m)
    out = {}
    for k, L in loops.items():
        if L["failed"] < max(1, min_count):   # one still in the queue is no failed grab: it may yet import
            continue
        if L["_last_fail"] and L["_items"] and all(got.get(i, "") > L["_last_fail"] for i in L["_items"]):
            continue                          # imported since its last failed grab: over
        L["releases"] = [x[1] for x in sorted(L.pop("_rel"), key=lambda x: x[0], reverse=True)][:5]
        # 1.1.10: which episode, from the newest release's own name (the arr's history rows give numbers of its own only)
        eps = [f"S{a:02d}E{b:02d}" for a, b in episodes_in_name(L["releases"][0])] if app == "sonarr" and L["releases"] else []
        L["episodes"] = ", ".join(eps[:3]) + (f" and {len(eps) - 3} more" if len(eps) > 3 else "")
        L["why"] = [[w, c] for w, c in L.pop("_why").most_common(5)]
        # a download that left before a check could see it has no time of its own: grabbed after the last known loss,
        # it may be the last one, so nothing is said
        when = L.pop("_when")
        L["last"] = {w: max(x[0] for x in when[w]) for w, _ in L["why"]
                     if when[w] and max(x[0] for x in when[w]) >= max([x[1] for x in when[w] if not x[0]] or ["0"])}
        L["hint"] = grab_loop_hint(app, L["said"], L["why"], L.pop("_hand"))
        L["app_name"] = app.capitalize()
        L.pop("_items")
        L.pop("_last_fail")
        out[k] = L
    return out


def loop_our_removals(model, days):
    """{downloadId (upper): why Optimizearr removed it} for the last `days` days: queue-clean's journals and the
    page's Remove… (actions journals). Reads only."""
    cut = (now() - datetime.timedelta(days=days)).isoformat(timespec="seconds")
    out = {}
    for r in queue_clean_removals(model):
        if r.get("downloadId") and str(r.get("at") or "") >= cut:
            out[str(r["downloadId"]).upper()] = "queue-clean, " + str(r.get("category") or "?") + (
                f" ({str(r.get('detail'))[:80]})" if r.get("detail") else "")
    for e in page_queue_removals(model):
        if str(e.get("at") or "") >= cut:
            w_ = str(e.get("what"))
            out[str(e["downloadId"]).upper()] = "the page's " + (
                "Remove and blocklist…" if "+ blocklist" in w_ else
                "Remove from the queue, keep the torrent…" if w_.startswith(
                    "Remove from queue, keep the torrent") else "Remove…")
    return out


def torrents_we_left(model, torrents):
    """1.1.3 (OPS-4): {hash (upper): {"at", "by" ("queue-clean" or "page"), "left" (the removal kept it in the client),
    "why", and for queue cleaning's own the "instance" and the "category" it had, its "detail", and whether it was "blocked"
    and "searched" again}} for the torrents ({hash: row}) this tool took off an app's queue since they were added, newest removal
    first in line. From the journals only: a torrent not in it was taken off by something else, or never was in a queue.
    Reads only."""
    have = {str(h).upper(): t for h, t in (torrents or {}).items()}
    out = {}

    def add(e, by, left, why):
        h, at = str(e.get("downloadId") or "").upper(), _local_iso_ts(e.get("at"))
        if h in have and at is not None and at >= float(have[h].get("added_on") or 0) and \
                (h not in out or str(e["at"]) > out[h]["at"]):
            out[h] = {"at": str(e["at"])[:19], "by": by, "left": bool(left), "why": str(why or "")[:200]}
            if by == "queue-clean":
                out[h].update(instance=e.get("instance"), category=e.get("category"), detail=str(e.get("detail") or "")[:200],
                              blocked=bool(e.get("blocklisted")), searched=bool(e.get("searched")))
                # what its removal from the client asks (left_behind): where it came from, and for what
                out[h].update({k: e.get(k) for k in ("downloadId", "movieId", "seriesId", "indexer", "client", "title", "release")})
                if e.get("by_hand"):
                    out[h]["by_hand"] = True         # the page's list that somebody confirmed
    for r in queue_clean_removals(model):
        add(r, "queue-clean", r.get("left_in_client"), r.get("kept_why"))
    for e in page_queue_removals(model):
        add(e, "page", "removeFromClient=false" in str(e.get("path") or ""), "")
    return out


def page_queue_removals(model):
    """the page's Remove… presses that worked: the rows of the actions journals, oldest first"""
    out = []
    d = state_path(model, "journals")
    try:
        names = sorted(f for f in os.listdir(d) if re.fullmatch(r"actions-\d{8}\.jsonl", f))
    except OSError:
        names = []
    for f in names:
        try:
            with open(os.path.join(d, f), errors="replace") as fh:
                for line in fh:
                    try:
                        e = json.loads(line)
                    except ValueError:
                        continue
                    if isinstance(e, dict) and e.get("phase") == "ok" and e.get("method") == "DELETE" and \
                            e.get("downloadId") and str(e.get("what") or "").startswith("Remove from queue"):
                        out.append(e)
        except OSError:
            continue
    return out


QUEUE_MESSAGES_MAX = 2000


def queue_messages_load(path, days, t_now=None):
    """queue-messages.json: {instance: {downloadId: {msg, at}}}, the arr's last queue status message per download,
    kept grab_loop_days and at most QUEUE_MESSAGES_MAX per library"""
    try:
        with open(path) as fh:
            d = json.load(fh)
    except (OSError, ValueError):
        d = {}
    return queue_messages_prune(d if isinstance(d, dict) else {}, days, t_now)


def queue_messages_prune(d, days, t_now=None):
    cut = utc_from_ts((t_now or time.time()) - days * 86400).isoformat(timespec="seconds")
    out = {}
    for n, m in d.items():
        if not isinstance(m, dict):
            continue
        keep = sorted(((str(k)[:100], {"msg": app_words(v.get("msg"))[:200], "at": str(v.get("at") or "")})
                       for k, v in m.items() if isinstance(v, dict) and v.get("msg") and
                       str(v.get("at") or "") >= cut), key=lambda x: x[1]["at"], reverse=True)[:QUEUE_MESSAGES_MAX]
        if keep:
            out[str(n)] = dict(keep)
    return out


def row_loop_key(app, rs):
    r = rs[0]
    if app == "radarr":
        return f"{r.get('movieId')}" if r.get("movieId") is not None else None
    eps = queue_episode_ids(rs)
    return f"{r.get('seriesId')}:{','.join(str(x) for x in eps)}" if r.get("seriesId") is not None else None


# ---------------------------------------------------------------- tracker errors
def tracker_errors(snap, arr_cats, limit=30):
    """torrents in an arr category (arr_cats None: any category) that are in error or stalled, or have no working
    tracker: what their trackers say. "unregistered" when no tracker works and one says the torrent is gone
    (QB_UNREGISTERED, case-insensitive). Any torrent client. Report only."""
    out = []
    if not snap.get("ok") or snap.get("client") is None:
        return out
    for t in tracker_lookups(snap, [t for t in snap["torrents"].values() if arr_cats is None or
                                    t.get("category") in arr_cats], limit)[0]:
        try:
            trs = _snap_client(snap, t).get("torrents/trackers", hash=t["hash"]) or []
        except (QbitError, PermissionError):
            continue
        real = [x for x in trs if not str(x.get("url") or "").startswith("**")]
        msgs = [str(x.get("msg") or "") for x in real if x.get("status") in QB_TRACKER_NOT_WORKING]
        if not real or len(msgs) < len(real):
            continue                                   # some tracker works
        kind = "unregistered" if any(QB_UNREGISTERED.search(m) for m in msgs) else \
            "tracker down" if any(QB_TRACKER_DOWN.search(m) for m in msgs) else "tracker error"
        out.append({"hash": t["hash"], "name": t.get("name"), "category": t.get("category"), "state": t.get("state"),
                    "kind": kind, "message": _tracker_message(msgs[0] if msgs else ""), "private": t.get("private"),
                    "progress": t.get("progress"), "client": snap_label(snap, tid(t))})
    return out


# ---------------------------------------------------------------- qBittorrent settings lint
def qbit_lint(prefs, cats, snap, arr_dcs):
    F = []
    arr_cat = collections.defaultdict(list)
    for n, d in arr_dcs.items():
        if d.get("category"):
            arr_cat[d["category"]].append(n)
    for c, ns in sorted(arr_cat.items()):
        if c not in cats:
            F.append(finding("danger", "qbit-category", f"category '{c}' ({', '.join(ns)}) does not exist in qBittorrent",
                             "Add it: qBittorrent → Categories (Radarr/Sonarr creates it on its first grab)"))
        if len(ns) > 1:
            F.append(finding("warn", "qbit-category", f"category '{c}' is shared by {', '.join(ns)}: each app then "
                             "sees the other's downloads", "Give each app its own category"))
    for c, v in sorted(cats.items()):
        act = str(v.get("share_limit_action") or "")
        if c in arr_cat and act in ("RemoveWithContent", "3"):
            F.append(finding("danger", "qbit-share-limit", f"category '{c}' removes torrents with their files at its "
                             "share limit: an app that hasn't imported yet loses the download",
                             "Set Stop or Remove (not with content): qBittorrent → category → share limit action"))
    if prefs:
        if prefs.get("max_ratio_enabled") and prefs.get("max_ratio_act") in (3, "3"):
            F.append(finding("danger", "qbit-share-limit", "the global share limit removes torrents with their files",
                             "Set Stop torrent: Options → BitTorrent → Seeding Limits"))
        if not prefs.get("excluded_file_names_enabled"):
            F.append(finding("info", "qbit-excluded-files", "Excluded file names is off: qBittorrent will write "
                             "executables a bait torrent carries", "Turn it on with *.exe, *.scr, *.lnk, *.bat, *.cmd, *.msi, "
                             "*.vbs, *.pif: Options → Downloads → Excluded file names"))
        if prefs.get("auto_tmm_enabled") is False:
            F.append(finding("info", "qbit-tmm", "Automatic Torrent Management is off: category save paths are ignored",
                             "Set Automatic: Options → Downloads → Default Torrent Management Mode"))
    up = snap.get("up_limit")
    if up is None and prefs:
        up = prefs.get("up_limit")
    if isinstance(up, (int, float)) and 0 < up < 50 * 1024:
        kib = max(1, round(up / 1024))
        F.append(finding("info", "qbit-upload", f"upload is capped at {kib} KiB/s: public torrents often stall that "
                         "way, as other peers send little to one that barely uploads",
                         "Leave it if you set it on purpose. Otherwise raise it: Options → Speed → Global Rate Limits "
                         "→ Upload (0 is no limit)", ref={"kib": kib}))
    if snap.get("connection_status") in ("firewalled", "disconnected"):
        F.append(finding("warn", "qbit-connection", f"qBittorrent is {snap['connection_status']}: stall strikes are "
                         "frozen until it connects", "Check the VPN and the forwarded port"))
    return F


def torrent_client_lint(kind, st):
    """fleet's settings lint for Transmission and Deluge, like qbit_lint: settings that make the arrs' downloads
    stall, vanish from their queue or arrive half-written. st: the client's lint_settings(). Read-only findings."""
    F = []
    if not isinstance(st, dict) or not st:
        return F
    if kind == "transmission":
        if st.get("start-added-torrents") is False:
            F.append(finding("warn", "client-paused-add", "Transmission adds torrents paused: what an app grabs "
                             "doesn't download until you start it", "Tick Start added torrents: Transmission → Preferences → "
                             "Torrents"))
        if st.get("rename-partial-files") is False and not st.get("incomplete-dir-enabled"):
            F.append(finding("info", "client-partial-names", "Transmission writes unfinished files under their final "
                             "names in the download folder: other tools (a media server scan, a backup) see "
                             "half-written files", "Tick Append \".part\" to incomplete files' names, or keep incomplete "
                             "torrents in another folder: Preferences → Torrents"))
        r = st.get("seedRatioLimit")
        if st.get("seedRatioLimited") and isinstance(r, (int, float)) and not isinstance(r, bool) and r < 1:
            F.append(finding("info", "client-share-limit", f"Transmission stops seeding at ratio {r:g}: a private "
                             "tracker's seed rules usually ask for more", "Leave it for public trackers; otherwise raise "
                             "it or use per-torrent limits"))
    elif kind == "deluge":
        if st.get("add_paused") is True:
            F.append(finding("warn", "client-paused-add", "Deluge adds torrents paused: what an app grabs doesn't "
                             "download until you resume it", "Untick Add torrents in Paused state: Deluge → Preferences → "
                             "Downloads"))
        if st.get("stop_seed_at_ratio") and st.get("remove_seed_at_ratio"):
            F.append(finding("warn", "client-share-limit", f"Deluge removes torrents once they reach ratio "
                             f"{st.get('stop_seed_ratio')}: one Radarr/Sonarr hasn't imported yet drops out of its queue "
                             "(its files stay on disk)", "Untick Remove torrent when share ratio is reached (Radarr/Sonarr "
                             "removes it after import): Preferences → Queue"))
        if st.get("move_completed") is True:
            F.append(finding("info", "client-move-completed", "Deluge moves finished downloads to another folder: "
                             "Radarr and Sonarr import from the new place only if their remote path mapping covers it",
                             "Check Settings → Download Clients → Remote Path Mappings in each app"))
    return F


