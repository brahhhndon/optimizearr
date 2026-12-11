"""Live download clients for the live reader and writer tests (test harness only; Python 3.9 standard library).

    python3 tests/live/harness.py up       # make the test torrents, start the clients, add every torrent to each
    python3 tests/live/harness.py status   # what each client holds, through arrtool's own readers
    python3 tests/live/harness.py down     # stop the clients (keeps tests/live/.state; delete it to start over)

Everything lives under tests/live/.state (gitignored): `env` holds the generated test passwords (0600; never real
ones), `downloads` the payloads every client seeds (mounted at /downloads in each container), `torrents` the
.torrent files. The torrents and their payloads are made here from seeded random bytes, so their info hashes are the
same on every machine. This harness writes the standard set (the test torrents, labels and a few settings); the
reader tests only read them, and test_live_writes.py drives arrtool's writers on scratch torrents of its own, which
it removes again.
"""
import base64
import hashlib
import json
import os
import random
import secrets
import shutil
import subprocess
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
import uuid
import xmlrpc.client

HERE = os.path.dirname(os.path.abspath(__file__))
STATE = os.path.join(HERE, ".state")
DL = os.path.join(STATE, "downloads")
TORRENTS = os.path.join(STATE, "torrents")
STASH = os.path.join(STATE, "stash")
ENV_FILE = os.path.join(STATE, "env")
COMPOSE = os.path.join(HERE, "docker-compose.yml")

# as the clients reach the tracker (inside the compose network)
OK_URL = "http://tracker:6969/announce"
PRIV_URL = "http://tracker:6969/p/0123456789abcdef0123456789abcdef/announce"   # a made-up passkey
UNREG_URL = "http://tracker:6969/unreg/announce"
DEAD_URL = "http://127.0.0.1:1/announce"            # nothing listens: connection refused
PIECE = 16384

URLS = {"transmission": "http://127.0.0.1:19091", "deluge": "http://127.0.0.1:18112",
        "rtorrent": "http://127.0.0.1:18000/RPC2", "rtorrent_scgi": "scgi://127.0.0.1:15000",
        "qbit": "http://127.0.0.1:18080", "tracker": "http://127.0.0.1:16969"}
CLIENT_ROOT = "/downloads"            # where every container sees DL

# The test torrents. dir: under /downloads. payload: another entry's key whose files this one shares (a cross-seed).
SPEC = [
    {"key": "single", "name": "Live.Single.2021.1080p.BluRay.x265-LIVE.mkv", "size": 300_000,
     "dir": "torrents/radarr", "category": "radarr", "private": False, "announce": OK_URL},
    {"key": "multi", "name": "Live.Show.S01.1080p.WEB-DL.x265-LIVE",
     "files": [("Live.Show.S01E01.1080p.WEB-DL.x265-LIVE.mkv", 200_000),
               ("Live.Show.S01E02.1080p.WEB-DL.x265-LIVE.mkv", 210_000),
               ("Sample/live.show.sample.mkv", 40_000), ("Live.Show.S01.nfo", 700)],
     "dir": "torrents/sonarr", "category": "sonarr", "private": False, "announce": OK_URL},
    {"key": "private", "name": "Live.Private.2022.2160p.WEB-DL.x265-LIVE.mkv", "size": 250_000,
     "dir": "torrents/radarr", "category": "radarr", "private": True, "announce": PRIV_URL},
    {"key": "xseed_a", "name": "Live.Cross.2020.1080p.BluRay.x265-LIVE.mkv", "size": 220_000,
     "dir": "torrents/radarr", "category": "radarr", "private": False, "announce": OK_URL},
    {"key": "xseed_b", "name": "Live.Cross.2020.1080p.BluRay.x265-LIVE.mkv", "size": 220_000, "payload": "xseed_a",
     "source": "XS", "dir": "torrents/radarr", "category": "cross-seed", "private": True, "announce": PRIV_URL},
    {"key": "linked", "name": "Live.Linked.2019.1080p.BluRay.x265-LIVE.mkv", "size": 180_000,
     "dir": "torrents/radarr", "category": "radarr", "private": False, "announce": OK_URL,
     "link": "media/movies/Live Linked (2019)/Live.Linked.2019.1080p.BluRay.x265-LIVE.mkv"},
    {"key": "dead", "name": "Live.Dead.2018.720p.WEB-DL.x264-LIVE.mkv", "size": 120_000,
     "dir": "torrents/radarr", "category": "radarr", "private": False, "announce": DEAD_URL},
    {"key": "unreg", "name": "Live.Unreg.2017.1080p.WEB-DL.x265-LIVE.mkv", "size": 130_000,
     "dir": "torrents/radarr", "category": "radarr", "private": True, "announce": UNREG_URL},
    {"key": "missing", "name": "Live.Missing.2016.1080p.WEB-DL.x265-LIVE.mkv", "size": 140_000,
     "dir": "torrents/sonarr", "category": "sonarr", "private": True, "announce": DEAD_URL, "missing": True},
]
BY_KEY = {s["key"]: s for s in SPEC}


# ----------------------------------------------------------------- bencode and torrents
def bencode(x):
    if isinstance(x, bool):
        x = int(x)
    if isinstance(x, int):
        return b"i%de" % x
    if isinstance(x, str):
        x = x.encode()
    if isinstance(x, bytes):
        return b"%d:%s" % (len(x), x)
    if isinstance(x, list):
        return b"l" + b"".join(bencode(i) for i in x) + b"e"
    if isinstance(x, dict):
        keys = sorted(k.encode() if isinstance(k, str) else k for k in x)
        src = {(k.encode() if isinstance(k, str) else k): v for k, v in x.items()}
        return b"d" + b"".join(bencode(k) + bencode(src[k]) for k in keys) + b"e"
    raise TypeError(type(x))


def bdecode(b):
    def dec(i):
        c = b[i:i + 1]
        if c == b"i":
            j = b.index(b"e", i)
            return int(b[i + 1:j]), j + 1
        if c == b"l":
            out, i = [], i + 1
            while b[i:i + 1] != b"e":
                v, i = dec(i)
                out.append(v)
            return out, i + 1
        if c == b"d":
            out, i = {}, i + 1
            while b[i:i + 1] != b"e":
                k, i = dec(i)
                out[k], i = dec(i)
            return out, i + 1
        j = b.index(b":", i)
        n = int(b[i:j])
        return b[j + 1:j + 1 + n], j + 1 + n
    v, end = dec(0)
    if end != len(b):
        raise ValueError("trailing bytes")
    return v


def files_of(s):
    """[(path inside the torrent, size)]; a single-file torrent has one, named like the torrent"""
    return list(s["files"]) if "files" in s else [(s["name"], s["size"])]


def payload_bytes(s, rel, size):
    return random.Random(f"{s.get('payload') or s['key']}/{rel}").randbytes(size)


def make_torrent(s):
    """-> (the .torrent's bytes, the v1 info hash in lowercase hex)"""
    data = b"".join(payload_bytes(s, rel, n) for rel, n in files_of(s))
    pieces = b"".join(hashlib.sha1(data[i:i + PIECE]).digest() for i in range(0, len(data), PIECE))
    info = {"name": s["name"], "piece length": PIECE, "pieces": pieces}
    if "files" in s:
        info["files"] = [{"length": n, "path": rel.split("/")} for rel, n in s["files"]]
    else:
        info["length"] = s["size"]
    if s.get("private"):
        info["private"] = 1
    if s.get("source"):
        info["source"] = s["source"]
    meta = {"announce": s["announce"], "info": info, "created by": "optimizearr live tests",
            "creation date": 1700000000}
    return bencode(meta), hashlib.sha1(bencode(info)).hexdigest()


def info_hash(s):
    return make_torrent(s)[1]


def content_path(s):
    """the payload as every client sees it"""
    return f"{CLIENT_ROOT}/{s['dir']}/{s['name']}"


def host_path(client_path):
    return os.path.join(DL, os.path.relpath(client_path, CLIENT_ROOT))


def write_payloads():
    for s in SPEC:
        if s.get("payload"):
            continue
        for rel, n in files_of(s):
            p = os.path.join(DL, s["dir"], rel if "files" not in s else os.path.join(s["name"], rel))
            stash = os.path.join(STASH, os.path.relpath(p, DL))
            if s.get("missing") and os.path.exists(stash):
                continue                       # already taken away on an earlier run
            if not os.path.exists(p):
                os.makedirs(os.path.dirname(p), exist_ok=True)
                with open(p, "wb") as fh:
                    fh.write(payload_bytes(s, rel, n))
        if s.get("link"):
            dst = os.path.join(DL, s["link"])
            if not os.path.exists(dst):
                os.makedirs(os.path.dirname(dst), exist_ok=True)
                os.link(os.path.join(DL, s["dir"], s["name"]), dst)
    os.makedirs(TORRENTS, exist_ok=True)
    for s in SPEC:
        with open(os.path.join(TORRENTS, s["key"] + ".torrent"), "wb") as fh:
            fh.write(make_torrent(s)[0])


# ----------------------------------------------------------------- test credentials
PROJECT = "optimizearr-live"          # docker-compose.yml's name: one harness per machine, whichever clone started it


def running_from():
    """the tests/live folders the running harness containers were started from (compose's working_dir label);
    empty when none runs or docker can't be asked"""
    try:
        out = subprocess.run(["docker", "ps", "--filter", f"label=com.docker.compose.project={PROJECT}", "--format",
                              '{{.Label "com.docker.compose.project.working_dir"}}'],
                             capture_output=True, text=True, timeout=20).stdout
    except (OSError, subprocess.SubprocessError):
        return set()
    return {x.strip() for x in out.splitlines() if x.strip()}


def check_owner():
    """refuse when the running harness belongs to another clone: its containers use that clone's .state (its
    passwords), so this clone's would get 401s, and `up` or `down` here would take its containers over"""
    mine = os.path.realpath(STATE)
    other = sorted(d for d in running_from() if os.path.realpath(os.path.join(d, ".state")) != mine)
    if other:
        raise SystemExit(f"the live harness runs from another clone: {other[0]}. Use it from there, or share its "
                         f"state here: ln -s {os.path.join(other[0], '.state')} {STATE} (no `up` or `down` from a "
                         "second clone: it would recreate the shared containers with new passwords)")


def creds(create=False):
    """the generated test logins (made by `up` alone, kept in .state/env, 0600)"""
    if not os.path.exists(ENV_FILE) and not create:
        raise SystemExit(f"no test passwords at {ENV_FILE}: start the harness with `python3 tests/live/harness.py "
                         "up`, or, if it runs from another clone, link that clone's tests/live/.state here")
    os.makedirs(STATE, exist_ok=True)
    if not os.path.exists(ENV_FILE):
        tok = lambda: secrets.token_urlsafe(18)   # noqa: E731
        env = {"LIVE_TR_USER": "livetest", "LIVE_TR_PASS": tok(), "LIVE_DELUGE_PASS": tok(),
               "LIVE_RT_USER": "livetest", "LIVE_RT_PASS": tok(), "LIVE_QB_USER": "livetest", "LIVE_QB_PASS": tok()}
        fd = os.open(ENV_FILE, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        with os.fdopen(fd, "w") as fh:
            fh.write("# test-only passwords for the live harness (generated; never real ones)\n")
            fh.writelines(f"{k}={v}\n" for k, v in env.items())
    out = {}
    with open(ENV_FILE) as fh:
        for line in fh:
            if "=" in line and not line.startswith("#"):
                k, v = line.rstrip("\n").split("=", 1)
                out[k] = v
    return out


def write_client_configs(c):
    # qBittorrent: the web UI login, as a PBKDF2 hash (its own format); written only before the first start
    qconf = os.path.join(STATE, "qbittorrent", "qBittorrent", "qBittorrent.conf")
    if not os.path.exists(qconf):
        os.makedirs(os.path.dirname(qconf), exist_ok=True)
        salt = secrets.token_bytes(16)
        dk = hashlib.pbkdf2_hmac("sha512", c["LIVE_QB_PASS"].encode(), salt, 100000, 64)
        with open(qconf, "w") as fh:
            fh.write("[LegalNotice]\nAccepted=true\n\n[BitTorrent]\nSession\\DefaultSavePath=/downloads/\n"
                     "Session\\DHTEnabled=false\nSession\\LSDEnabled=false\nSession\\PeXEnabled=false\n\n"
                     "[Preferences]\nWebUI\\Port=8080\nWebUI\\HostHeaderValidation=false\nWebUI\\CSRFProtection=false\n"
                     f"WebUI\\Username={c['LIVE_QB_USER']}\n"
                     f"WebUI\\Password_PBKDF2=\"@ByteArray({base64.b64encode(salt).decode()}:"
                     f"{base64.b64encode(dk).decode()})\"\n")
    # rTorrent: nginx's Basic login for /RPC2 ({SSHA}), and a plain .rtorrent.rc (the image's default moves finished
    # downloads into /downloads/complete, which would move the test payloads)
    pw = os.path.join(STATE, "rtorrent", "passwd", "rpc.htpasswd")
    os.makedirs(os.path.dirname(pw), exist_ok=True)
    salt = secrets.token_bytes(8)
    ssha = base64.b64encode(hashlib.sha1(c["LIVE_RT_PASS"].encode() + salt).digest() + salt).decode()
    with open(pw, "w") as fh:
        fh.write(f"{c['LIVE_RT_USER']}:{{SSHA}}{ssha}\n")
    rc = os.path.join(STATE, "rtorrent", "data", "rtorrent", ".rtorrent.rc")
    os.makedirs(os.path.dirname(rc), exist_ok=True)
    with open(rc, "w") as fh:
        fh.write("# live harness: no watch folder, no move on completion\nthrottle.max_uploads.set = 15\n"
                 "dht.mode.set = disable\nprotocol.pex.set = no\npieces.hash.on_completion.set = yes\n"
                 "system.umask.set = 0022\n")


# ----------------------------------------------------------------- docker compose
def compose(*args, check=True):
    cmd = ["docker", "compose", "-f", COMPOSE, "--env-file", ENV_FILE, *args]
    return subprocess.run(cmd, check=check, cwd=HERE)


def wait_for(what, fn, secs=180):
    end, last = time.time() + secs, None
    while time.time() < end:
        try:
            v = fn()
            if v:
                return v
        except Exception as e:  # noqa: BLE001
            last = e
        time.sleep(2)
    raise SystemExit(f"{what} not ready after {secs}s ({last})")


# ----------------------------------------------------------------- the harness's own small RPC clients (writes)
class Tr:
    def __init__(self, c):
        self.auth = "Basic " + base64.b64encode(f"{c['LIVE_TR_USER']}:{c['LIVE_TR_PASS']}".encode()).decode()
        self.sid = ""

    def __call__(self, method, **args):
        body = json.dumps({"method": method, "arguments": args}).encode()
        for _ in (0, 1):
            req = urllib.request.Request(URLS["transmission"] + "/transmission/rpc", body, method="POST", headers={
                "Authorization": self.auth, "X-Transmission-Session-Id": self.sid,
                "Content-Type": "application/json"})
            try:
                with urllib.request.urlopen(req, timeout=20) as r:
                    d = json.load(r)
            except urllib.error.HTTPError as e:
                if e.code == 409:
                    self.sid = e.headers.get("X-Transmission-Session-Id")
                    continue
                raise
            if d.get("result") != "success":
                raise RuntimeError(f"transmission {method}: {d.get('result')}")
            return d.get("arguments") or {}
        raise RuntimeError("transmission: session id")


class Dg:
    def __init__(self, c):
        self.pw, self.cookie, self.n = c["LIVE_DELUGE_PASS"], "", 0

    def __call__(self, method, *params):
        self.n += 1
        req = urllib.request.Request(URLS["deluge"] + "/json", json.dumps(
            {"method": method, "params": list(params), "id": self.n}).encode(), method="POST",
            headers={"Content-Type": "application/json", "Cookie": self.cookie})
        with urllib.request.urlopen(req, timeout=30) as r:
            d = json.load(r)
            ck = r.headers.get("Set-Cookie") or ""
        if "_session_id=" in ck:
            self.cookie = ck.split(";", 1)[0]
        if d.get("error"):
            raise RuntimeError(f"deluge {method}: {d['error']}")
        return d.get("result")

    def login(self):
        if self("auth.login", self.pw):
            return
        if not self("auth.login", "deluge"):                 # the image's default, first start only
            raise RuntimeError("deluge: neither the test password nor the default logs in")
        self("auth.change_password", "deluge", self.pw)
        self.cookie = ""
        if not self("auth.login", self.pw):
            raise RuntimeError("deluge: the new test password doesn't log in")

    def connect(self):
        if self("web.connected"):
            return
        hosts = self("web.get_hosts") or []
        if not hosts:
            raise RuntimeError("deluge: no daemon in the web UI's host list")
        self("web.connect", hosts[0][0])
        wait_for("deluge daemon", lambda: self("web.connected"), 60)


class BasicTransport(xmlrpc.client.Transport):
    """HTTP Basic sent as a header: a user:password@ in the ServerProxy url would show in every ProtocolError"""

    def __init__(self, user, password):
        super().__init__()
        self.basic = "Basic " + base64.b64encode(f"{user}:{password}".encode()).decode()

    def get_host_info(self, host):
        h, extra, x509 = super().get_host_info(host)
        return h, list(extra or []) + [("Authorization", self.basic)], x509


class Rt:
    def __init__(self, c):
        self.p = xmlrpc.client.ServerProxy(URLS["rtorrent"], transport=BasicTransport(c["LIVE_RT_USER"],
                                                                                      c["LIVE_RT_PASS"]))


class Qb:
    def __init__(self, c):
        self.c, self.cookie = c, ""

    def req(self, path, data=None, files=None):
        url = URLS["qbit"] + "/api/v2/" + path
        headers = {"Cookie": self.cookie, "Referer": URLS["qbit"]}
        if files:
            bnd = uuid.uuid4().hex
            parts = []
            for k, v in (data or {}).items():
                parts.append(f'--{bnd}\r\nContent-Disposition: form-data; name="{k}"\r\n\r\n{v}\r\n'.encode())
            for k, (fname, blob) in files.items():
                parts.append(f'--{bnd}\r\nContent-Disposition: form-data; name="{k}"; filename="{fname}"\r\n'
                             f"Content-Type: application/x-bittorrent\r\n\r\n".encode() + blob + b"\r\n")
            body = b"".join(parts) + f"--{bnd}--\r\n".encode()
            headers["Content-Type"] = f"multipart/form-data; boundary={bnd}"
        else:
            body = urllib.parse.urlencode(data).encode() if data is not None else None
        with urllib.request.urlopen(urllib.request.Request(url, body, headers=headers,
                                                           method="POST" if body is not None else "GET"),
                                    timeout=30) as r:
            ck = r.headers.get_all("Set-Cookie") or []
            raw = r.read()
        for x in ck:
            if "SID" in x.split("=", 1)[0]:
                self.cookie = x.split(";", 1)[0]
        return raw

    def login(self):
        self.req("auth/login", {"username": self.c["LIVE_QB_USER"], "password": self.c["LIVE_QB_PASS"]})
        if not self.cookie:
            raise RuntimeError("qbittorrent: login refused")

    def info(self):
        return json.loads(self.req("torrents/info"))


# ----------------------------------------------------------------- filling the clients
def torrent_blob(s):
    with open(os.path.join(TORRENTS, s["key"] + ".torrent"), "rb") as fh:
        return fh.read()


def fill_transmission(c):
    tr = Tr(c)
    wait_for("transmission", lambda: tr("session-get", fields=["version"]))
    tr("session-set", **{"seedRatioLimited": True, "seedRatioLimit": 0.5, "dht-enabled": False,
                         "lpd-enabled": False, "pex-enabled": False})
    have = {t["hashString"] for t in tr("torrent-get", fields=["hashString"])["torrents"]}
    for s in SPEC:
        if info_hash(s) in have:
            continue
        r = tr("torrent-add", metainfo=base64.b64encode(torrent_blob(s)).decode(),
               **{"download-dir": f"{CLIENT_ROOT}/{s['dir']}", "paused": False})
        t = r.get("torrent-added") or r.get("torrent-duplicate")
        tr("torrent-set", ids=[t["hashString"]], labels=[s["category"]])
    return tr


def fill_deluge(c):
    dg = Dg(c)
    wait_for("deluge web", lambda: dg("auth.login", "x") is not None)
    dg.login()
    dg.connect()
    if "Label" not in (dg("core.get_enabled_plugins") or []):
        dg("core.enable_plugin", "Label")
        time.sleep(2)
        dg("web.disconnect")
        dg.connect()
    dg("core.set_config", {"stop_seed_at_ratio": True, "stop_seed_ratio": 1.5, "remove_seed_at_ratio": False,
                           "dht": False, "lsd": False, "utpex": False, "max_active_limit": -1,
                           "max_active_seeding": -1, "max_active_downloading": -1})
    labels = set(dg("label.get_labels") or [])
    have = set((dg("core.get_torrents_status", {}, ["name"]) or {}).keys())
    for s in SPEC:
        if s["category"] not in labels:
            dg("label.add", s["category"])
            labels.add(s["category"])
        h = info_hash(s)
        if h not in have:
            dg("core.add_torrent_file", s["key"] + ".torrent", base64.b64encode(torrent_blob(s)).decode(),
               {"download_location": f"{CLIENT_ROOT}/{s['dir']}", "add_paused": False})
        dg("label.set_torrent", h, s["category"])
    return dg


def fill_rtorrent(c):
    rt = Rt(c).p
    wait_for("rtorrent", lambda: rt.system.client_version())
    have = {h.lower() for h in rt.download_list("", "main")}
    for s in SPEC:
        if info_hash(s) in have:
            continue
        rt.load.raw_start_verbose("", xmlrpc.client.Binary(torrent_blob(s)),
                                  f"d.directory.set={CLIENT_ROOT}/{s['dir']}",
                                  f"d.custom1.set={urllib.parse.quote(s['category'])}")
    return rt


def fill_qbit(c):
    qb = Qb(c)
    wait_for("qbittorrent", lambda: qb.login() or True)
    qb.req("app/setPreferences", {"json": json.dumps({"queueing_enabled": False, "dht": False, "lsd": False,
                                                      "pex": False})})
    cats = json.loads(qb.req("torrents/categories"))
    have = {t["hash"] for t in qb.info()}
    for s in SPEC:
        if s["category"] not in cats:
            qb.req("torrents/createCategory", {"category": s["category"], "savePath": ""})
            cats[s["category"]] = {}
        if info_hash(s) in have:
            continue
        qb.req("torrents/add", {"savepath": f"{CLIENT_ROOT}/{s['dir']}", "category": s["category"],
                                "autoTMM": "false", "stopped": "false", "paused": "false"},
               files={"torrents": (s["key"] + ".torrent", torrent_blob(s))})
    return qb


def progress(c):
    """{client: {hash: progress 0..1}}, through each client's own API"""
    out = {}
    tr = Tr(c)
    out["transmission"] = {t["hashString"]: t["percentDone"] for t in
                           tr("torrent-get", fields=["hashString", "percentDone"])["torrents"]}
    dg = Dg(c)
    dg.login()
    out["deluge"] = {h: t["progress"] / 100 for h, t in
                     (dg("core.get_torrents_status", {}, ["progress"]) or {}).items()}
    rt = Rt(c).p
    out["rtorrent"] = {r[0].lower(): (1.0 if r[1] else 0.0) for r in rt.d.multicall2("", "main", "d.hash=",
                                                                                      "d.complete=")}
    qb = Qb(c)
    qb.login()
    out["qbit"] = {t["hash"]: t["progress"] for t in qb.info()}
    return out


def take_missing_away(c):
    """the `missing` torrent: once every client has verified it complete, its file goes (into .state/stash) and each
    client is stopped and started on it, the way a payload deleted under a seeding client looks"""
    for s in SPEC:
        if not s.get("missing"):
            continue
        p = host_path(content_path(s))
        stash = os.path.join(STASH, os.path.relpath(p, DL))
        done = os.path.join(STATE, "missing-done")
        if os.path.exists(done):
            continue                        # once: started again later, a client would download it afresh
        if os.path.exists(p):
            os.makedirs(os.path.dirname(stash), exist_ok=True)
            if os.path.exists(stash):
                os.remove(p)                # a client wrote an empty one back: the stash already holds the real one
            else:
                shutil.move(p, stash)
        h = info_hash(s)
        tr = Tr(c)
        tr("torrent-stop", ids=[h])
        dg = Dg(c)
        dg.login()
        dg("core.pause_torrent", [h])
        rt = Rt(c).p
        rt.d.stop(h.upper())
        rt.d.close(h.upper())
        qb = Qb(c)
        qb.login()
        qb.req("torrents/stop", {"hashes": h})
        time.sleep(3)
        tr("torrent-start", ids=[h])
        dg("core.resume_torrent", [h])
        rt.d.open(h.upper())
        rt.d.start(h.upper())
        qb.req("torrents/start", {"hashes": h})
        with open(done, "w") as fh:
            fh.write("the missing torrent's payload was taken away and each client stopped and started on it\n")


def drop_extras(c):
    """take away any torrent that isn't in SPEC (a write test's scratch torrent left by a run cut short), so the
    reader tests see SPEC alone. The scratch payloads live under torrents/scratch and go with them."""
    want = {info_hash(s) for s in SPEC}
    tr = Tr(c)
    extra = [t["hashString"] for t in tr("torrent-get", fields=["hashString"])["torrents"] if t["hashString"] not in want]
    if extra:
        tr("torrent-remove", ids=extra, **{"delete-local-data": False})
    dg = Dg(c)
    dg.login()
    dg.connect()
    for h in set((dg("core.get_torrents_status", {}, ["name"]) or {})) - want:
        try:
            dg("core.remove_torrent", h, False)
        except RuntimeError:
            pass
    rt = Rt(c).p
    for h in rt.download_list("", "main"):
        if h.lower() not in want:
            rt.d.erase(h)
    shutil.rmtree(os.path.join(DL, "torrents", "scratch"), ignore_errors=True)


def up():
    check_owner()
    c = creds(create=True)
    write_payloads()
    write_client_configs(c)
    for d in ("transmission", "deluge", "qbittorrent", "rtorrent/data"):
        os.makedirs(os.path.join(STATE, d), exist_ok=True)
    compose("up", "-d")
    fill_transmission(c)
    fill_deluge(c)
    fill_rtorrent(c)
    fill_qbit(c)
    drop_extras(c)
    want = {info_hash(s) for s in SPEC if not s.get("missing")}

    def all_done():
        p = progress(c)
        missing = info_hash(next(s for s in SPEC if s.get("missing")))
        return all(p[k].get(h, 0) >= 1 for k in p for h in want) and (
            all(p[k].get(missing, 0) >= 1 for k in p) or not os.path.exists(host_path(content_path(
                next(s for s in SPEC if s.get("missing"))))))
    wait_for("every client to verify the test torrents", all_done, 300)
    take_missing_away(c)
    print("live clients up:", ", ".join(f"{k} {v}" for k, v in URLS.items()))
    print(f"test passwords: {ENV_FILE}")


def status():
    sys.path.insert(0, os.path.dirname(os.path.dirname(HERE)))
    import arrtool as T
    check_owner()
    c = creds()
    for name, cl in (("transmission", T.TransmissionClient(URLS["transmission"], user=c["LIVE_TR_USER"],
                                                           password=c["LIVE_TR_PASS"])),
                     ("deluge", T.DelugeClient(URLS["deluge"], password=c["LIVE_DELUGE_PASS"])),
                     ("rtorrent", T.RTorrentClient(URLS["rtorrent"], user=c["LIVE_RT_USER"],
                                                   password=c["LIVE_RT_PASS"])),
                     ("rtorrent scgi", T.RTorrentClient(URLS["rtorrent_scgi"]))):
        try:
            ts = cl.torrents()
            print(f"{name:14} {cl.version()!s:40} {len(ts)} torrents: " +
                  ", ".join(f"{t['name'][:18]} {t['state']}" for t in ts))
        except Exception as e:  # noqa: BLE001
            print(f"{name:14} not read: {e}")


if __name__ == "__main__":
    cmd = sys.argv[1] if len(sys.argv) > 1 else "status"
    if cmd == "up":
        up()
    elif cmd == "down":
        check_owner()
        creds()
        compose("down")
    elif cmd == "status":
        status()
    elif cmd == "torrents":
        write_payloads()
    else:
        raise SystemExit(__doc__)
