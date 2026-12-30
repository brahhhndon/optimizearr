"""One rule for the answer to a write, in every app this tool writes to (gates.write_outcome): a refusal is "error", no
clear answer is "unknown" (and never sent again by itself), and a login page with status 200 is never "ok". Every writer
is in WRITERS and gets each answer from a real server on 127.0.0.1; NewWriters fails when a function that sends a write
isn't listed. Offline.
Run: python3 -m unittest discover -s tests -v"""
import ast, glob, http.client, http.server, json, os, shutil, sys, tempfile, threading, unittest, urllib.error, \
    xmlrpc.client
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.dirname(HERE))
import _testenv  # noqa: E402,F401  each test starts clean (tests/_testenv.py)
import arrtool as T  # noqa: E402
import service as S  # noqa: E402

HASH, IID = "a" * 40, "c" * 32
LOGIN = b"<!DOCTYPE html><html><head><title>Sign in</title></head><body><form></form></body></html>"
# the answer -> the write's phase in the journal
ANSWERS = {"ok": "ok", "http 400": "error", "http 401": "error", "http 500": "error", "login page": "error",
           "http 502": "unknown", "http 503": "unknown", "http 504": "unknown", "http 522": "unknown",
           "cut short": "unknown", "dropped": "unknown", "too slow": "unknown"}


class Handler(http.server.BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def reply(self, code, body, headers=()):
        self.send_response(code)
        for k, v in headers:
            self.send_header(k, v)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def go(self):
        s = self.server
        body = self.rfile.read(int(self.headers.get("Content-Length") or 0))
        read = s.reads(self.command, self.path, body) if s.reads else None
        if read is None and self.command == "GET" and not s.get_writes:
            read = b"{}"
        if read is not None:
            code, raw, hdr = read if isinstance(read, tuple) else (200, read, ())
            return self.reply(code, raw, hdr)
        s.writes.append((self.command, self.path))
        a = s.answer
        if a == "dropped":
            self.close_connection = True
            return None
        if a == "too slow":
            s.wait.wait(5)
            self.close_connection = True
            return None
        if a == "ok":
            return self.reply(200, s.ok(body) if callable(s.ok) else s.ok, [("Content-Type", s.ctype)])
        if a == "login page":
            return self.reply(200, LOGIN, [("Content-Type", "text/html; charset=utf-8")])
        if a == "cut short":
            return self.reply(200, s.cut, [("Content-Type", s.ctype)])
        return self.reply(int(a.split()[1]), b'{"message": "no"}')

    do_GET = do_POST = do_PUT = do_DELETE = do_PATCH = go


class Server(http.server.ThreadingHTTPServer):
    daemon_threads = True

    def __init__(self, answer, ok=b"{}", cut=b'{"id": 1, "na', reads=None, get_writes=False, ctype="application/json"):
        super().__init__(("127.0.0.1", 0), Handler)
        self.answer, self.ok, self.cut, self.reads, self.get_writes, self.ctype = answer, ok, cut, reads, get_writes, ctype
        self.writes, self.wait = [], threading.Event()
        self.url = f"http://127.0.0.1:{self.server_address[1]}"
        self.t = threading.Thread(target=self.serve_forever, kwargs={"poll_interval": 0.01}, daemon=True)
        self.t.start()

    def handle_error(self, request, client_address):
        pass

    def close(self):
        self.wait.set()
        self.shutdown()
        self.server_close()
        self.t.join()


SLOW = 0.5          # the clients' timeout here


# --------------------------------------------------------------- the writers: run(server, journal) sends one write
def arr(sv, j):
    cli = T.Client(sv.url, "k" * 32, "radarr", "radarr", False, retry_waits=[], timeout=SLOW)
    body = {"name": "RefreshMovie", "movieIds": [1]}
    T.journaled_write(cli, j, "radarr", "POST", "/command", body, body)


def arr_page(sv, j):
    cli = T.Client(sv.url, "k" * 32, "radarr", "radarr", True, journal=j, retry_waits=[], timeout=SLOW)
    cli.safe_actions = True
    cli.post("/command", {"name": "MoviesSearch", "movieIds": [1]})


def arr_fake(sv, j):
    cli = T.Client(sv.url, "k" * 32, "sonarr", "sonarr", False, journal=j, retry_waits=[], timeout=SLOW)
    cli.safe_actions = True
    cli.early_fake = {"delete": "/episodefile/7", "failed": "/history/failed/9", "step": 0}
    cli.delete("/episodefile/7")


def arr_left(sv, j):
    cli = T.Client(sv.url, "k" * 32, "radarr", "radarr", False, journal=j, retry_waits=[], timeout=SLOW)
    cli.safe_actions, cli.left_failed = True, {"path": "/history/failed/9"}
    cli.post("/history/failed/9", None)


def qbit_left(sv, j):
    T.QbitWriter(T.QbitClient(sv.url, api_key="k" * 32, timeout=SLOW), j, 1, left_ok=HASH).write(
        "torrents/delete", {"hashes": HASH, "deleteFiles": "true"}, {"hash": HASH})


def qbit(sv, j):
    w = T.QbitWriter(T.QbitClient(sv.url, api_key="k" * 32, timeout=SLOW), j, 5)
    w.write("torrents/recheck", {"hashes": HASH}, {"hash": HASH})


def transmission(sv, j):
    T.TransmissionWriter(T.TransmissionClient(sv.url, timeout=SLOW), j, 5).write("torrents/recheck", {"hashes": HASH},
                                                                                  {"hash": HASH})


def deluge(sv, j):
    T.DelugeWriter(T.DelugeClient(sv.url, password="p" * 12, timeout=SLOW), j, 5).write(
        "torrents/recheck", {"hashes": HASH}, {"hash": HASH})


def deluge_reads(method, path, body):
    d = json.loads(body)
    if d["method"] == "auth.login":
        return 200, json.dumps({"id": d["id"], "error": None, "result": True}).encode(), \
            [("Set-Cookie", "_session_id=c1; Path=/json")]
    if d["method"] == "web.connected":
        return json.dumps({"id": d["id"], "error": None, "result": True}).encode()
    return None


def rtorrent(sv, j):
    T.RTorrentWriter(T.RTorrentClient(sv.url + "/RPC2", timeout=SLOW), j, 5).write(
        "torrents/recheck", {"hashes": HASH}, {"hash": HASH})


def rtorrent_label_undo(sv, j):
    row = {"do": "qbit-category-move", "client": "rtorrent", "hash": HASH, "category_before": "radarr",
           "category_to": "seed"}
    T.RTorrentLabelUndo(T.RTorrentClient(sv.url + "/RPC2", timeout=SLOW), j, row).write(
        "torrents/undoCategory", {"hashes": HASH}, {"hash": HASH})


def rtorrent_label_reads(method, path, body):
    params, name = xmlrpc.client.loads(body)
    if name != "d.multicall2":
        return None
    vals = {"d.hash=": HASH.upper(), "d.custom1=": "seed"}
    return 200, xmlrpc.client.dumps(([[vals.get(f, 0) for f in params[2:]]],), methodresponse=True).encode(), \
        [("Content-Type", "text/xml")]


def bazarr(sv, j):
    T.side_action("Bazarr", {"url": sv.url, "api_key_env": "WA_KEY", "timeout": SLOW}, "X-API-KEY", None, "/api/movies",
                  {"radarrid": 1, "action": "search-missing"}, j, "bazarr")


def sabnzbd(sv, j):
    T.side_action("SABnzbd", {"url": sv.url, "api_key_env": "WA_KEY", "timeout": SLOW}, None, "apikey", "/api",
                  {"mode": "resume", "output": "json"}, j, "sabnzbd")


def nzbget(sv, j):
    T.side_action("NZBGet", {"url": sv.url, "user_env": "WA_USER", "pass_env": "WA_KEY", "timeout": SLOW}, None, None,
                  "/jsonrpc", {"method": "resumedownload"}, j, "nzbget")


def seerr(sv, j):
    T.seerr_write({"url": sv.url, "api_key_env": "WA_KEY", "timeout": SLOW}, j, "DELETE", "/api/v1/request/1")


def plex_client(sv):
    return T.PlexClient({"url": sv.url, "token_env": "WA_KEY", "timeout": SLOW})


def plex_collection(sv, j):
    pc = plex_client(sv)
    pc._ls_cols.add("9")
    T.ls_plex_write(pc, j, "DELETE", "/library/collections/9/items/5", {})


def plex_date(sv, j):
    T.plex_set_addedat(plex_client(sv), j, {"rk": "5", "section": "1", "type": 1, "title": "Alpha"}, 1700000000, True,
                       before={"addedAt": 1750000000, "locked": False})


def plex_reads(method, path, body):
    if method != "GET":
        return None
    return json.dumps({"MediaContainer": {"Metadata": [{
        "ratingKey": "5", "addedAt": 1700000000, "Field": [{"name": "addedAt", "locked": True}]}]}}).encode()


def media_server(sv, kind):
    mc = T.MediaServerClient(kind, {"url": sv.url, "api_key_env": "WA_KEY", "timeout": SLOW})
    mc.collection_name, mc.collection_ids = "Leaving Soon", {IID}
    return mc


def ms_collection(kind):
    return lambda sv, j: T.ms_ls_write(media_server(sv, kind), j, "DELETE", f"/Collections/{IID}/Items", {"Ids": IID})


def ms_date(sv, j):
    mc = media_server(sv, "jellyfin")
    dto = {"Id": IID, "Name": "Alpha", "DateCreated": "2025-06-15T00:00:00.0000000Z"}
    mc.dtos[IID] = dto
    mc.date_created = lambda i: (1700000000, dict(dto, DateCreated=T.ms_iso(1700000000)))      # the read back
    T.ms_set_date(mc, j, {"rk": IID, "title": "Alpha"}, 1700000000, before=(1750000000, dto))


def xseed(sv, j):
    """cross_seed_after_upgrade writes its own journal: its one row's phases are copied to j"""
    tmp = os.path.dirname(os.path.dirname(j.path))
    cfg = {"instances": {}, "state_dir": tmp, "cross_seed": {"url": sv.url, "api_key_env": "WA_KEY", "timeout": SLOW,
                                                             "trigger_after_upgrade": True, "max_per_hour": 5}}

    class Model:
        c = cfg
    old = T.cross_seed_candidates, T.cross_seed_still_on, T.state_path, T.cross_seed_conf
    T.cross_seed_candidates = lambda *a, **k: [{"hash": HASH, "instance": "radarr", "key": "1", "title": "Alpha", "at": 5}]
    T.cross_seed_still_on = lambda m: True
    T.state_path = lambda m, *p: os.path.join(tmp, *p)
    T.cross_seed_conf = lambda m: cfg["cross_seed"]
    try:
        T.cross_seed_after_upgrade(Model, {}, {}, True, log=lambda s: None)
        # the next run: a write with no clear answer is never sent again by itself
        if sv.answer in [a for a, p in ANSWERS.items() if p != "error"]:
            T.cross_seed_after_upgrade(Model, {}, {}, True, log=lambda s: None)
    finally:
        T.cross_seed_candidates, T.cross_seed_still_on, T.state_path, T.cross_seed_conf = old
    for f in glob.glob(os.path.join(tmp, "journals", "cross-seed-*.jsonl")):
        with open(f) as fh, open(j.path, "a") as out:
            out.write(fh.read())


def refresh(kind):
    """Refresh in Plex/Jellyfin/Emby of one item: j's file is the one the command journals to"""
    def run(sv, j):
        class Model:
            c = {kind: {}}
        conf = {"url": sv.url, "token_env": "WA_KEY", "api_key_env": "WA_KEY", "timeout": SLOW}
        secs = lambda *a: ([{"key": "1"}], [])          # noqa: E731
        with mock.patch.object(T, "plex_conf_or_none", lambda m: conf), \
                mock.patch.object(T, "ms_conf_or_none", lambda m, k: conf), \
                mock.patch.object(T, "plex_resolve_sections", secs), mock.patch.object(T, "ms_resolve_sections", secs), \
                mock.patch.object(T.PlexClient, "get", lambda *a, **k: {"Metadata": [{"librarySectionID": 1}]}), \
                mock.patch.object(T.MediaServerClient, "user_id", lambda s: "u1"), \
                mock.patch.object(T.MediaServerClient, "get", lambda *a, **k: {"Items": [{"Id": "1"}]}):
            if kind == "plex":
                T.plex_refresh_one(Model, "5", j.path)
            else:
                T.ms_refresh_one(Model, kind, IID, j.path)
    return run


RT_OK = xmlrpc.client.dumps((0,), methodresponse=True).encode()
# name -> (run, the server's extras). A new writer gets its row here
WRITERS = {
    "arr (Managed)": (arr, {}),
    "arr (a page button)": (arr_page, {}),
    "arr (a fake episode's file)": (arr_fake, {}),
    "arr (the failed mark of a torrent left behind)": (arr_left, {}),
    "qBittorrent": (qbit, {"ok": b"Ok.", "ctype": "text/plain"}),
    "qBittorrent (a torrent left behind)": (qbit_left, {"ok": b"Ok.", "ctype": "text/plain"}),
    "Transmission": (transmission, {"ok": b'{"result": "success", "arguments": {}}'}),
    "Deluge": (deluge, {"reads": deluge_reads, "ok": lambda b: json.dumps(
        {"id": json.loads(b)["id"], "error": None, "result": None}).encode()}),
    "rTorrent": (rtorrent, {"ok": RT_OK, "cut": RT_OK[:40], "ctype": "text/xml"}),
    "rTorrent label Undo": (rtorrent_label_undo, {"ok": RT_OK, "cut": RT_OK[:40], "ctype": "text/xml",
                                                  "reads": rtorrent_label_reads}),
    "Bazarr": (bazarr, {"ok": b"", "ctype": "text/html; charset=utf-8"}),          # its 204s are typed text/html
    "SABnzbd": (sabnzbd, {"ok": b'{"status": true}', "get_writes": True}),
    "NZBGet": (nzbget, {"ok": b'{"result": true}'}),
    "Seerr": (seerr, {"ok": b""}),
    "Plex collection": (plex_collection, {}),
    "Plex added date": (plex_date, {"reads": plex_reads, "ok": b"", "ctype": "text/html"}),
    "Jellyfin collection": (ms_collection("jellyfin"), {"ok": b""}),
    "Emby collection": (ms_collection("emby"), {"ok": b""}),
    "Jellyfin added date": (ms_date, {"ok": b""}),
    "Plex refresh": (refresh("plex"), {"ok": b""}),
    "Jellyfin refresh": (refresh("jellyfin"), {"ok": b""}),
    "Emby refresh": (refresh("emby"), {"ok": b""}),
    "cross-seed": (xseed, {"ok": b""}),
}


class EveryWriter(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.tmp, True)
        os.environ["WA_KEY"], os.environ["WA_USER"] = "wa-test-key-123456", "wa"
        self.addCleanup(os.environ.pop, "WA_KEY", None)
        self.addCleanup(os.environ.pop, "WA_USER", None)

    def test_each_answer_means_the_same_in_every_writer(self):
        n = 0
        for name, (run, kw) in WRITERS.items():
            for answer, want in ANSWERS.items():
                with self.subTest(writer=name, answer=answer):
                    n += 1
                    sv = Server(answer, **kw)
                    j = T._ActJournal(os.path.join(self.tmp, str(n), "journals", "j.jsonl"), "test")
                    said = None
                    try:
                        run(sv, j)
                    except (RuntimeError, T.Abort, OSError, http.client.HTTPException) as e:
                        said = e
                    finally:
                        sv.close()
                    with open(j.path) as fh:
                        rows = [json.loads(x) for x in fh]
                    self.assertEqual([r["phase"] for r in rows], ["attempt", want], said)
                    self.assertEqual(len(sv.writes), 1, "one write is sent once")
                    if want == "ok":
                        self.assertIsNone(said)
                    self.assertNotIn("wa-test-key", json.dumps(rows) + str(said))


class TheRule(unittest.TestCase):
    def http(self, code):
        e = urllib.error.HTTPError("http://x/", code, "x", {}, None)
        self.addCleanup(e.close)
        return e

    def test_what_an_error_means(self):
        for e, want in ((T.Abort("BLOCKED"), "error"), (RuntimeError("PUT /x: HTTP 400 no"), "error"),
                        (RuntimeError("PUT /x: HTTP 302 redirected"), "error"),
                        (RuntimeError("PUT /x: HTTP 504"), "unknown"), (T.BadAnswer("a login page"), "error"),
                        (T.UnclearAnswer("cut"), "unknown"), (T.PlexUnsure("x"), "unknown"),
                        (T.CrossSeedUnsure("x"), "unknown"), (T.TorrentUnprovenError("x"), "unknown"),
                        (T.QbitUnsure("x"), "unknown"), (T.TorrentClientError("no"), "error"),
                        (self.http(401), "error"), (self.http(302), "error"), (self.http(503), "unknown"),
                        (TimeoutError(), "unknown"), (http.client.IncompleteRead(b""), "unknown"),
                        (urllib.error.URLError("x"), "unknown")):
            self.assertEqual(T.write_outcome(e), want, repr(e))

    def test_a_web_page_and_what_isnt_one(self):
        for raw, ctype in ((LOGIN, ""), (b"\n <html>", ""), (b"<div>x</div>", ""), (b"Sign in", "text/html"),
                           (b'<?xml version="1.0"?><!DOCTYPE html><html>', "")):
            self.assertTrue(T.web_page(raw, ctype), raw)
        for raw, ctype in ((b"", "text/html"), (b"Ok.", "text/plain"), (b'<?xml version="1.0"?><MediaContainer/>', ""),
                           (b"{}", "application/json")):
            self.assertFalse(T.web_page(raw, ctype), raw)

    def test_json_labeled_as_a_page_is_still_the_answer(self):
        self.assertEqual(T.write_answer("POST", "/x", b'{"id": 1}', "text/html"), {"id": 1})

    def test_a_torrent_write_that_was_never_sent_is_not_unknown(self):
        """a read before the write, or the login, that gets no answer: nothing was sent, so it is no "may be done\""""
        w = T.DelugeWriter(T.DelugeClient("http://127.0.0.1:9", password="p" * 12, timeout=SLOW), None, 5)
        with tempfile.TemporaryDirectory() as tmp:
            w.journal = T._ActJournal(os.path.join(tmp, "journals", "j.jsonl"), "test")
            with self.assertRaises(T.TorrentClientError) as c:
                w.write("torrents/recheck", {"hashes": HASH}, {"hash": HASH})
            self.assertEqual(T.write_outcome(c.exception), "error")


class PlexStatusPage(unittest.TestCase):
    """a bare "200 OK" page: Plex's clients take any 2xx, so it may be Plex's own answer. Never "refused" """
    PAGE = b"<html><head><title>OK</title></head><body><h1>200 OK</h1></body></html>"

    def test_which_page(self):
        for raw in (self.PAGE, b"<!DOCTYPE html>\n<html><body>200 OK</body></html>"):
            self.assertTrue(T.plex_status_page(raw), raw)
        for raw in (LOGIN, b"", b"OK", b"<html><body><form>OK</form></body></html>", b"<html><body>Welcome</body></html>",
                    b'<?xml version="1.0"?><MediaContainer size="0"/>', self.PAGE + b" " * 1024):
            self.assertFalse(T.plex_status_page(raw), raw)

    def client(self):
        os.environ["WA_KEY"] = "k" * 32
        self.addCleanup(os.environ.pop, "WA_KEY", None)
        pc = T.PlexClient({"url": "http://plex.invalid", "token_env": "WA_KEY"})
        pc._ls_cols.add("9")
        r = mock.MagicMock()
        r.__enter__.return_value = r
        r.read.return_value, r.headers = self.PAGE, {"Content-Type": "text/html"}
        pc._open = lambda *a: r
        return pc

    def rows(self, run):
        j = mock.Mock()
        got = run(j)
        return got, j.write.call_args.kwargs["phase"]

    def test_a_collection_write_is_unknown(self):
        pc = self.client()
        got, phase = self.rows(lambda j: T.ls_plex_write(pc, j, "DELETE", "/library/collections/9/items/5", {}))
        self.assertEqual((got[0], phase), (None, "unknown"))

    def test_a_date_is_read_back(self):
        pc = self.client()
        for now, ok, phase in ((1700000000, True, "ok"), (1750000000, False, "error")):
            pc.metadata = lambda rk, at=now: {"addedAt": at, "locked": True}
            got = self.rows(lambda j: T.plex_set_addedat(pc, j, {"rk": "5", "section": "1", "type": 1}, 1700000000, True,
                                                         before={"addedAt": 1750000000, "locked": False}))
            self.assertEqual((got[0][0], got[1]), (ok, phase))


class Notifications(unittest.TestCase):
    class Resp:
        status = 200

        def __init__(self, raw):
            self.raw = raw

        def read(self, n=-1):
            return self.raw

        def close(self):
            pass

    def test_a_login_page_delivered_nothing(self):
        self.assertEqual(S.delivery_result(self.Resp(LOGIN), kind="ntfy"), S.WEB_PAGE_RESULT)
        self.assertIn("nothing was delivered", S.delivery_words(S.WEB_PAGE_RESULT, "ntfy"))
        self.assertEqual(S.delivery_result(self.Resp(b'{"id": "x"}'), kind="ntfy"), "HTTP 200")
        self.assertEqual(S.delivery_result(self.Resp(b"ok"), kind="slack"), "HTTP 200")
        self.assertEqual(S.delivery_result(self.Resp(LOGIN), kind="webhook"), "HTTP 200")   # any page may be its answer


# every function that opens a connection to an app, or journals a write's attempt. A new one fails NewWriters until it is
# listed here: a writer as "write" (and gets a row in WRITERS or the named test), anything else as what it is
SENDERS = {
    "Client._send": "write", "Client._req": "write", "journaled_write": "write",
    "QbitClient._open": "write", "QbitWriter.write": "write", "_ReadOnlyDl._post": "write",
    "_DlWriterMixin.write": "write", "side_action": "write", "_nzbget_resume": "write", "seerr_write": "write",
    "PlexClient._open": "write", "PlexClient._sent": "write", "ls_plex_write": "write", "plex_set_addedat": "write",
    "MediaServerClient._open": "write", "MediaServerClient.write": "write", "ms_ls_write": "write",
    "ms_set_date": "write", "CrossSeedClient._send": "write", "cross_seed_after_upgrade": "write",
    "plex_refresh_one": "write", "ms_refresh_one": "write",
    "_cmd_queue_clean": "write: test_managed_writes.py", "cmd_import_as": "write: test_managed_writes.py",
    "ls_keep": "own state file", "sweep_meta_change.journaled": "own state file",
    "quarantine_move": "a file move", "_quarantine_undo": "a file move", "act_quarantine_expire": "a file delete",
    "cmd_drift": "a notification",
    "unpackerr_state": "read", "doctor_cross_seed": "read", "MediaServerClient.get": "read", "test_key": "read",
    "_poster_get": "read", "backup_integrity": "a zip file", "detect_get": "read", "PlexClient.get": "read",
    "QbitClient.login": "read", "QbitClient._get_json": "read", "_tautulli_rows": "read", "tautulli_picture": "read",
    "cloudflare_stats": "read",
    "fetch_url": "read", "SideClient.get": "read",
}


def senders():
    out = {}
    for f in sorted(glob.glob(os.path.join(os.path.dirname(HERE), "arrtool_parts", "*.py"))):
        with open(f, encoding="utf-8") as fh:
            tree = ast.parse(fh.read())

        def walk(node, names):
            for c in ast.iter_child_nodes(node):
                if isinstance(c, ast.Call):
                    fn = c.func
                    opens = isinstance(fn, ast.Attribute) and fn.attr in ("open", "urlopen", "_open") and not (
                        isinstance(fn.value, ast.Name) and fn.value.id in ("os", "gzip", "io", "tarfile"))
                    attempts = any(k.arg == "phase" and isinstance(k.value, ast.Constant) and k.value.value == "attempt"
                                   for k in c.keywords)
                    if opens or attempts:
                        out.setdefault(".".join(names), []).append(f"{os.path.basename(f)}:{c.lineno}")
                walk(c, names + [c.name] if isinstance(c, (ast.FunctionDef, ast.ClassDef)) else names)
        walk(tree, [])
    return out


class NewWriters(unittest.TestCase):
    def test_every_sender_is_listed(self):
        found = senders()
        self.assertEqual({k: v for k, v in found.items() if k not in SENDERS}, {},
                         "a new sender: add it to SENDERS, and a writer's row to WRITERS")
        self.assertEqual(sorted(set(SENDERS) - set(found)), [], "gone from the code: take it out of SENDERS")


if __name__ == "__main__":
    unittest.main()
