"""1.2.6: a private tracker's address holds the person's passkey. No report, journal, database row, log line, page or answer
may hold more of it than the tracker's host, also when a file of an older version does. Every key here is made up.
Run: python3 -m unittest tests.test_tracker_address -v"""
import argparse, contextlib, io, json, os, sys, tempfile, time, unittest
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.dirname(HERE))
import _testenv  # noqa: E402,F401  each test starts clean (tests/_testenv.py)
import arrtool as T  # noqa: E402
import service as S  # noqa: E402
import statedb  # noqa: E402
import test_features as F  # noqa: E402
import test_grab_loop_why as G  # noqa: E402
import test_left_behind as L  # noqa: E402
import test_qbit_queue as Q  # noqa: E402
import test_title_commands as P2  # noqa: E402

KEY = "MadeUpPasskey77aa"
ADDR = f"https://t.example:8443/{KEY}/announce"
FORMS = (ADDR, f"https://t.example/announce/{KEY}", f"https://t.example/announce.php?passkey={KEY}", f"udp://t.example:6969/{KEY}/announce",
         f"http://t.example/a/{KEY}/announce?x=1&y=2")
OTHER = (f"https://t.example/{KEY[:6]}/announce", f"https://t.example/{KEY}/ANNOUNCE", f"https://t.example/{KEY}/x/announce", f"https://t.example/a.{KEY}~b/announce",
         f"magnet:?xt=urn:btih:1&tr=https%3A%2F%2Ft.example%2F{KEY}%2Fannounce", f"t.example/{KEY}/announce", f"//t.example:80/{KEY}/announce",
         f"10.0.0.9:6969/{KEY}/announce", f"https%3A%2F%2Ft.example%2F{KEY}%2Fannounce", f"https%253A%252F%252Ft.example%252F{KEY}%252Fannounce",
         f"tr=udp%3A%2F%2Ft.example%2F{KEY}%2Fannounce", f"https://t.example/{KEY}%2Fannounce", f"https:\\/\\/t.example\\/{KEY}\\/announce",
         f"(t.example/{KEY}/announce)", f"t.example/announce.php?pid={KEY}")
CUT = "https://t.example:8443/[address hidden]"


def everything(folder):
    """{file: its bytes} of a whole state folder, the database included"""
    out = {}
    for d, _dirs, files in os.walk(folder):
        for f in files:
            with open(os.path.join(d, f), "rb") as fh:
                out[os.path.relpath(os.path.join(d, f), folder)] = fh.read()
    return out


class Run(L.Base):
    """through the command: what queue cleaning writes and prints"""

    def go(self, qb, **kw):
        self.t += 3600
        with mock.patch.object(T, "qbit_client", lambda *a, **k: (qb, "")), \
                mock.patch.object(T, "prowlarr_privacy", lambda m: {"private_indexers": {}}):
            return self.run_cmd(T.cmd_queue_clean, **dict({"apply": True, "hold_not_upgrade": ""}, **kw))

    def report(self):
        with open(T.state_path(self.model, "queue-clean.json")) as fh:
            return json.load(fh)

    def clean(self, out=""):
        self.assertNotIn(KEY, out)
        for f, b in everything(self.model.state_dir).items():
            self.assertNotIn(KEY.encode(), b, f)

    def removal(self):
        """a private torrent with an .exe in it: off the queue, blocklisted, and left in its client"""
        self.radarr.queue = [F.blocked(1, "Caution: Found executable file with extension: '.exe'", downloadId="H1", downloadClient="c")]
        out = str(self.go(self.qb(tracker=ADDR)))
        self.assertTrue([w for w in self.radarr.writes if w[0] == "DELETE"], out)
        return out

    def answers(self, msg):
        """torrent h1 in error, of a category Radarr's own client uses, and its tracker says msg"""
        self.dcs([{"name": "c", "implementation": "QBittorrent", "enable": True, "removeFailedDownloads": True, "fields": [
            {"name": "host", "value": "qb"}, {"name": "port", "value": 8080}, {"name": "movieCategory", "value": "movies"}]}])
        qb = self.qb(state="error", tracker="")
        qb.trackers = {"h1": [{"url": ADDR, "status": 4, "msg": msg}]}
        out = str(self.go(qb))
        self.clean(out)
        return [(x["kind"], x["message"]) for x in self.report()["tracker_errors"]]

    def test_a_removal_keeps_the_host_alone(self):
        qb = self.qb(private=False, tracker=ADDR)
        self.go(qb)
        self.assertEqual(self.report()["rows"][0]["qb"]["tracker"], "t.example")
        self.clean(self.removal())
        jd = os.path.join(self.model.state_dir, "journals")
        olds = [json.loads(x)["old"] for f in os.listdir(jd) if f.startswith("queue-clean-")
                for x in _testenv.read(os.path.join(jd, f)).splitlines()]
        self.assertTrue(olds)
        self.assertEqual({o["qb"]["tracker"] for o in olds}, {"t.example"})

    def test_the_state_database_too(self):
        with mock.patch.dict(os.environ, {"OPTIMIZEARR_STATE_DB": "1"}):
            out = self.removal()
            d = self.model.state_dir
            rows = [x for f in os.listdir(os.path.join(d, "journals")) for x in statedb.read_lines(d, f"journals/{f}") or []]
            self.assertTrue(any('"t.example"' in x for x in rows))
            self.assertNotIn(KEY, "".join(rows))
            statedb.backup(d)                                    # its nightly copy
            self.clean(out)

    def test_a_download_named_after_its_address(self):
        """SABnzbd names an item added by address after it, and Radarr hands the name on as the title"""
        name = f"Trying to fetch NZB from https://ix.example/api?t=get&r={KEY}"
        self.radarr.queue = [dict(F.blocked(1, "Caution: Found executable file with extension: '.exe'", downloadId="H1", downloadClient="c"), title=name)]
        self.go(self.qb(tracker=ADDR))
        self.assertTrue([w for w in self.radarr.writes if w[0] == "DELETE"])
        self.clean()
        self.assertIn("NZB from https://ix.example/[address hidden]", self.report()["rows"][0]["release"])

    def test_the_confirm_pages_of_such_a_download(self):
        """1.2.8: the red confirm of the flagged downloads, Remove… and Undo this search run show its name too"""
        name = f"Trying to fetch NZB from https://ix.example/api?t=get&r={KEY}"
        row = {"instance": "radarr", "queue_id": 1, "title": name, "release": name, "category": "stalled", "protocol": "usenet",
               "path": "/queue/1?removeFromClient=false&blocklist=false&skipRedownload=false&changeCategory=false"}
        h = S.render_queue_bulk_confirm({"rows": [T.queue_preview_row(row)]})
        t = {"downloadId": "h1", "release": name, "queue": [{"id": 1, "title": name, "movieId": 1}]}
        for said in (h, json.dumps(T.search_undo_preview_row("radarr", "radarr", t, False, "", False))):
            self.assertNotIn(KEY, said)
            self.assertIn("NZB from https://ix.example/[address hidden]", said)

    def test_a_removal_that_fails(self):
        """refused, or no clear answer: that journal line holds the same row"""
        name = f"Trying to fetch NZB from https://ix.example/api?t=get&r={KEY}"
        for e, phase in ((RuntimeError("HTTP 404"), "error"), (TimeoutError("timed out"), "unknown")):
            self.radarr.queue = [dict(F.blocked(1, "Caution: Found executable file with extension: '.exe'", downloadId="H1", downloadClient="c"), title=name)]
            with mock.patch.object(self.radarr, "delete", side_effect=e):
                self.go(self.qb(tracker=ADDR))
            self.clean()
            jd = os.path.join(self.model.state_dir, "journals")
            lines = [json.loads(x) for f in os.listdir(jd) for x in _testenv.read(os.path.join(jd, f)).splitlines()]
            self.assertIn("https://ix.example/[address hidden]", [x for x in lines if x["phase"] == phase][0]["old"]["release"])

    def test_a_download_that_goes_well(self):
        """it is listed by its name too"""
        self.radarr.queue = [F.qrec(1, f"Trying to fetch NZB from https://ix.example/api?t=get&r={KEY}", status="downloading",
                                    downloadId="N1", downloadClient="sab", protocol="usenet", timeleft="00:10:00", sizeleft=1e9)]
        self.go(self.qb(tracker=ADDR))
        self.clean()
        self.assertEqual([x["release"] for x in self.report()["normal"]], ["Trying to fetch NZB from https://ix.example/[address hidden]"])

    def test_a_torrent_with_no_tracker(self):
        for none in (None, "", "(no tracker message)"):
            self.go(self.qb(tracker=none))
            self.assertEqual(self.report()["rows"][0]["qb"]["tracker"], "")

    def test_the_apps_own_words(self):
        """Radarr passes the client's error on, and a client's error can name the address"""
        said = f"Tracker gave an error: {ADDR} refused"
        self.radarr.queue = [self.stalled(1, errorMessage=f"The download is stalled with no connections: {ADDR} refused"),
                             F.blocked(2, said, downloadId="H2", downloadClient="c")]
        out = ""
        for look in ({"apply": False}, {"apply": False, "preview": True}, {}, {}, {}):
            out += str(self.go(self.qb(), **look))
        self.clean(out)
        said_now = " ".join(r["detail"] for r in self.report()["rows"])
        self.assertIn(CUT, said_now)
        with open(T.state_path(self.model, "queue-messages.json")) as fh:
            self.assertIn(CUT, fh.read())

    def test_a_trackers_answer(self):
        """what it says decides the kind, and is kept without the address"""
        self.assertEqual(self.answers(f"Unregistered torrent, see {ADDR}"), [("unregistered", "Unregistered torrent, see [link]")])
        self.assertEqual(self.answers(f"moved to {ADDR}"), [("tracker error", "moved to [link]")])

    def test_what_a_look_carries_over_is_cut(self):
        """a library that didn't answer keeps its rows of the last report: one of an older version is not saved again whole"""
        old = {"instance": "radarr", "queue_id": 1, "detail": f"stalled: {ADDR}", "qb": {"tracker": ADDR, "state": "stalledDL"}}
        rep = {"rows": [], "queued_libs": [], "not_upgrade_held": {}, "safety_stop": [], "qb_only": []}
        got = T.queue_look_keep({"at": "x", "rows": [old]}, rep, {"radarr"}, [])
        self.assertEqual(got["rows"], [dict(old, detail=f"stalled: {CUT}", qb={"tracker": "t.example", "state": "stalledDL"})])
        self.assertEqual(old["qb"]["tracker"], ADDR)


class OldFiles(L.Base):
    """what an older version saved: cut when it is read, and the saved file stays as it is"""

    def setUp(self):
        super().setUp()
        self.d = self.model.state_dir
        self.old = {"title": "Quiet Pines", "release": "Quiet.Pines.2020.1080p", "category": "stalled", "movieId": 4,
                    "detail": f"no connections: {ADDR}", "keep_in_client": f"private: {ADDR}", "downloadId": "H1",
                    "qb": {"tracker": ADDR, "state": "stalledDL"}}
        self.file = os.path.join(self.d, "journals", "queue-clean-20261220-010203.jsonl")
        T.Journal(self.file).write("radarr", "DELETE", "/queue/1?removeFromClient=true&blocklist=true", None, old=self.old, phase="ok")
        with open(self.file, "rb") as fh:
            self.was = fh.read()
        self.assertIn(KEY.encode(), self.was)

    def test_journals(self):
        rows, _files = S.journal_rows(self.d)
        self.assertNotIn(KEY, json.dumps(rows))
        self.assertIn(CUT, rows[0]["change"])
        got = T.queue_clean_removals(self.model)
        self.assertNotIn(KEY, json.dumps(got))
        self.assertEqual((got[0]["detail"], got[0]["kept_why"]), (f"no connections: {CUT}", f"private: {CUT}"))
        with open(self.file, "rb") as fh:
            self.assertEqual(fh.read(), self.was)

    def test_grab_loop_messages(self):
        p = T.state_path(self.model, "queue-messages.json")
        T.write_json_atomic(p, {"radarr": {"H1": {"msg": f"failed: {ADDR}", "at": "2999-01-01T00:00:00"}}})
        self.assertEqual(T.queue_messages_load(p, 7)["radarr"]["H1"]["msg"], f"failed: {CUT}")

    def test_the_blocklists_own_words(self):
        self.radarr.blocklist = [{"id": 1, "movieId": 4, "sourceTitle": "A.Film.2020.1080p.BluRay.x264-GRP", "message": f"{ADDR} refused",
                                  "indexer": "ix", "date": "2026-12-20T00:00:00Z", "protocol": "torrent"}]
        with mock.patch.object(T, "read_blocklist", lambda cli, **k: self.radarr.blocklist):
            _rc, out = self.run_cmd(T.cmd_blocklist_report, only=None)
        with open(T.state_path(self.model, "blocklist-report.json")) as fh:
            text = fh.read()
        self.assertIn("refused", text)
        self.assertNotIn(KEY, text + str(out))

        # a good release that queue cleaning blocked is listed with the app's words in full
        with mock.patch.object(T, "read_blocklist", lambda cli, **k: self.radarr.blocklist), \
                mock.patch.object(T, "blocklist_removal", lambda *a: {"category": "stalled"}), \
                mock.patch.object(T, "tier_rank_of_group", lambda *a: ("Tier 01", 10 ** 6)):
            self.run_cmd(T.cmd_blocklist_report, only=None)
        with open(T.state_path(self.model, "blocklist-report.json")) as fh:
            rows = json.load(fh)["instances"]["radarr"]["stalled_good_tier"]
        self.assertEqual([r["message"] for r in rows], [f"{CUT} refused"])

    def test_why_a_download_waits(self):
        self.assertEqual(T.queue_block_message([{"statusMessages": [{"title": "x", "messages": [f"{ADDR} refused"]}]}]), f"{CUT} refused")

    def test_a_failed_grab_in_the_apps_history(self):
        self.sonarr.history = [x for k in range(3) for x in (G.grab(f"B{k}", 102, f"r{k}"), G.failed(f"B{k}", 102, msg=f"refused by {ADDR}"))]
        (x,) = T.grab_loops(self.sonarr, "sonarr", 7).values()
        self.assertEqual(x["why"], [[f"Sonarr: refused by {CUT}", 3]])

    def test_what_we_removed_ourselves(self):
        with mock.patch.object(T, "page_queue_removals", lambda m: []):
            self.assertNotIn(KEY, json.dumps(T.loop_our_removals(self.model, 9999)))


class Unblock(unittest.TestCase):
    setUp, run_act, journal = P2.Act.setUp, P2.Act.run_act, P2.Act.journal

    def test_its_confirm(self):
        """an address that isn't an announce one is cut as well"""
        tv = P2.client("sonarr", records={"/blocklist?*": {"records": [{"id": 5, "seriesId": 12, "sourceTitle": "Show.S02.1080p", "episodeIds": [70],
                                                                        "protocol": "torrent", "message": f"see https://t.example/dl/{KEY}"}]}})
        res = self.run_act({"tv": (tv, "sonarr", "4.0")}, do="unblock", instance="tv", blk=5, preview=True)
        self.assertEqual(res["preview"]["message"], "see https://t.example/[address hidden]")


class Usenet(unittest.TestCase):
    """an item added by address can be named after it, and a failed one can quote it: the indexer's key stands in both"""

    def test_the_usenet_check(self):
        nzb = f"https://ix.example/getnzb/a?i=1&r={KEY}"
        hexid = "0123456789abcdef0123456789abcdef"
        snap = {"ok": True, "version": "4", "settings": {}, "warnings": [f"could not fetch {nzb}"], "history": [
            {"status": "Failed", "fail_message": f"URL fetching failed; {nzb}", "nzo_id": "n1"},
            {"status": "Extracting", "name": nzb, "nzo_id": "n2"}],
            "queue": {"slots": [{"status": "Grabbing", "filename": f"Trying to fetch NZB from {nzb}"}, {"status": "Paused", "filename": nzb},
                                {"status": "Paused", "filename": hexid}]}}
        row = {"id": 1, "protocol": "usenet", "title": "X", "downloadId": hexid, "trackedDownloadStatus": "warning",
               "statusMessages": [{"title": "x", "messages": [f"failed: {nzb}"]}]}
        with tempfile.TemporaryDirectory() as d:
            m = type("M", (), {"c": {"sab": {"url": "http://s:8080", "api_key_env": "SAB_API_KEY"},
                                     "instances": {"radarr": {"app": "radarr", "mode": "tiered"}}}, "state_dir": d})()
            with mock.patch.object(T, "SideClient", lambda *a, **k: None), mock.patch.object(T, "sab_snapshot", lambda sab, days: snap), \
                    mock.patch.object(T, "connect", lambda model, only=None: {"radarr": (None, "radarr", "6")}), \
                    mock.patch.object(T, "queue_read", lambda cli, app: {"records": [row]}), \
                    mock.patch.object(T, "history_since", lambda *a, **k: []), mock.patch.object(T, "banner", lambda *a: None), \
                    mock.patch.object(T, "state_path", lambda model, *p: os.path.join(d, *p)), contextlib.redirect_stdout(io.StringIO()):
                T.cmd_usenet_audit(m, argparse.Namespace(days=None, only=None))
            with open(os.path.join(d, "usenet-audit.json"), encoding="utf-8") as fh:
                rep = json.load(fh)
        self.assertNotIn(KEY[:8], json.dumps(rep))
        self.assertIn("https://ix.example/[address hidden]", json.dumps(rep))
        self.assertIn(f"radarr:{hexid}", [f["key"] for f in rep["findings"]])          # an id is no key: two rows never get one name
        self.assertIn(f"queued download paused: {hexid}", [f["text"] for f in rep["findings"]])

    def test_an_indexers_test(self):
        _ok, bad = T._fix_tests([{"id": 1, "isValid": False, "validationFailures": [{"errorMessage": f"failed: https://ix.example/rss/{KEY}"}]}], {1: "Ix"})
        self.assertEqual(bad, ["Ix (failed: https://ix.example/[address hidden])"])


SAB = f"Unable to connect: [403:Forbidden] [GET] at [http://sab:8080/api?mode=queue&{{}}={KEY}]"
HEALTH = [{"source": "DownloadClientCheck", "type": "error", "message": SAB.format(k), "wikiUrl": "https://w.example/x"} for k in ("apikey", "k")]


class Health(unittest.TestCase):
    """an app's health line can quote its whole request to SABnzbd, API key included"""

    def lines(self, rows):
        self.assertEqual([(h["source"], h["type"]) for h in rows], [("DownloadClientCheck", "error")] * 2)
        for h in rows:
            self.assertNotIn(KEY, h["message"])
            self.assertIn("[403:Forbidden] [GET] at [http://sab:8080/[address hidden]", h["message"])

    def test_the_other_apps(self):
        class Cli:
            def __init__(self, *a, **k): pass
            def get(self, path, *a, **k):
                return HEALTH if path == "/health" else {"appName": "Lidarr", "version": "2.9.6.4552"} if "status" in path else {}
        self.lines(T.other_arr_read("lidarr", "lidarr", "http://l", "k", make_client=lambda *a, **k: Cli())["health"])

    def test_prowlarr(self):
        class Cli:
            base = "http://p:9696"
            def get(self, path, *a, **k):
                return HEALTH if path == "/health" else {} if "stats" in path or "status" in path else []
        self.lines(T.prowlarr_report(Cli(), {})[1]["health"])

    def test_the_apps_check_reads_no_health_line_raw(self):
        for f in ("watches.py", "connect.py"):
            with open(os.path.join(os.path.dirname(HERE), "arrtool_parts", f), encoding="utf-8") as fh:
                self.assertNotIn('"source", "type", "message"', fh.read())

    def test_the_reasons_to_wait(self):
        """why a search or a removal waits goes into a log, a report and an alert"""
        class Cli:
            def get(self, path, *a, **k): return HEALTH
        for why in (T.health_guard({"radarr": (Cli(), "radarr", "6")}), T.dl_unhealthy(Cli())):
            self.assertIn("DownloadClientCheck: Unable to connect", why)
            self.assertNotIn(KEY[:6], why)

    def test_bazarr(self):
        class Cli:
            def get(self, path, *a, **k): return {"data": [{"object": "Sonarr", "issue": f"refused by http://s:8989/{KEY}/x"}]} if "health" in path else {}
        self.assertEqual(T.bazarr_report(Cli())["health"], ["Sonarr: refused by http://s:8989/[address hidden]"])

    def test_a_line_without_words(self):
        self.assertEqual(T.health_row({"source": "x"}), {"source": "x", "type": None, "message": None})
        self.assertEqual(T.health_row({"message": "No indexers available"})["message"], "No indexers available")


class Pages(F.Pages):
    """an old report through the web server. Only the tests named here run"""
    ROW = {"instance": "radarr", "queue_id": 1, "downloadId": "D", "title": "X", "release": "X.2020", "protocol": "torrent",
           "indexer": "", "category": "stalled", "detail": f"stalled: {ADDR}", "strikes": 1, "act": True, "waiting": "",
           "qb": {"tracker": ADDR, "state": "stalledDL"}}

    def test_an_old_report(self):
        rep = {"at": "2026-12-20T00:00:00", "applied": False, "settings": {"extra_malware_patterns": ["re:x://y/z"]}, "rows": [self.ROW],
               "tracker_errors": [{"name": "T", "kind": "tracker error", "message": f"moved: {ADDR}"}],
               "grab_loops": [{"instance": "radarr", "title": "X", "said": [f"said {ADDR}"], "why": [[f"why {ADDR}", 2]]}]}
        self.write("queue-clean.json", rep)
        self.write("blocklist-report.json", {"at": "2026-12-20T00:00:00", "instances": {"radarr": {
            "count": 1, "by_reason": [[f"refused {ADDR}", 1]], "by_indexer": [], "indexer_gone": {},
            "stalled_good_tier": [{"release": "X", "message": f"m {ADDR}"}]}}})
        self.write("torrent-audit.json", {"at": "2026-12-20T00:00:00", "unregistered": [
            {"hash": "h1", "name": "X", "kind": "unregistered", "message": f"Unregistered torrent, see {ADDR}"}]})
        self.write("usenet-audit.json", {"at": "2026-12-20T00:00:00", "findings": [
            {"kind": "waiting", "key": f"get https://ix.example/a?r={KEY}", "text": f"Grabbing: https://ix.example/a?r={KEY}"}]})
        self.write("fleet.json", {"at": "2026-12-20T00:00:00", "instances": {"radarr": {
            "app": "radarr", "version": "6", "health": HEALTH, "findings": [], "ui": "http://h.example/radarr"}},
            "prowlarr": {"health": HEALTH, "findings": [], "ui": "http://h.example/prowlarr"}})
        fleet = json.loads(self.req("GET", "/api/fleet")[1])
        for one, ui in ((fleet["instances"]["radarr"], "radarr"), (fleet["prowlarr"], "prowlarr")):
            self.assertEqual((len(one["health"]), one["ui"]), (2, f"http://h.example/{ui}"))      # a link's base path stays
        got = json.loads(self.req("GET", "/api/queue")[1])
        self.assertEqual((got["rows"][0]["qb"]["tracker"], got["rows"][0]["detail"]), ("t.example", f"stalled: {CUT}"))
        self.assertEqual(got["settings"], rep["settings"])
        for p in ("/api/queue", "/queue", "/queue/strikes", "/fix", "/", "/activity", "/api/status", "/api/fix", "/api/fleet", "/apps"):
            code, body, _ = self.req("GET", p)
            self.assertEqual(code, 200, p)
            self.assertNotIn(KEY.encode(), body, p)
        # the report itself, before the last net (shown) sees it
        self.assertNotIn(KEY, json.dumps([self.svc.report(k) for k in ("queue", "blocklist", "torrents", "usenet", "fleet")]))


for _n in [n for n in dir(F.Pages) if n.startswith("test_")]:         # its own tests run in test_features
    setattr(Pages, _n, None)


class LogWords(unittest.TestCase):
    """logs, summaries and alerts: a line an older version wrote is cut when it is shown"""

    def test_each_form(self):
        for u in FORMS:
            for text in (f"asked {u} again", json.dumps({"a": f"asked {u} again"}), f"asked {u.replace('/', chr(92) + '/')} again"):
                for out in (T.log_words(text), S.SECRET_RX.sub("[redacted]", text), T.app_words(text)):
                    self.assertNotIn(KEY, out, text)
                    self.assertIn("t.example", out)
                    self.assertIn(" again", out)
                    self.assertEqual(T.log_words(out), out)
                    self.assertNotIn(KEY, T.app_words(out) + T.no_addresses(out))
                self.assertEqual(T.app_words(CUT), CUT)
            self.assertNotIn(KEY, S.Scrubber().text(f"asked {u} again"))       # the support bundle cuts every address by itself

    def test_other_shapes(self):
        for u in OTHER:
            for text in (f"asked {u} again", f"asked '{u}' again"):
                for f in (T.log_words, T.app_words, T.no_addresses, T._tracker_message):
                    out = f(text)
                    self.assertNotIn(KEY[:6], out, (f.__name__, text))
                    self.assertTrue(out.startswith("asked ") and out.endswith(" again"), out)

    def test_names_and_pages_stay_whole(self):
        """a film, a folder, a file or a site that has the word in it, in a log line, a report and an app's words"""
        for same in ("The Announcement (2020)", "/data/movies/Announce/x.mkv", "movies/Announce (2020)/a.mkv", "Announce.2020.1080p.WEB.x264-GRP",
                     "/data/Show.S01/announce", "t.example/announce", "100% of announce/x", "a tracker announce failed: timed out"):
            for f in (T.log_words, T.app_words, T.no_addresses, T._tracker_message):
                self.assertEqual(f(same), same, f.__name__)

    def test_any_other_address_stays(self):
        for same in ("http://h:7878/movie/12", "see https://site.example/announcements/3 and announce", "https://t.example/announce",
                     "https://site.example/announce-list/a-long-topic-name", "https://ntfy.example/announce", "http://a-long-server-name/announce",
                     "we announce http://h:80/ here", "https://site.example/a/long/path/to/a/page?x=1#y"):
            self.assertEqual(T.log_words(same), same)

    def test_what_is_saved_or_sent_never_goes_through_it(self):
        """a page's text, a form's field, a command's answer and a release's guid: as they were in 1.2.5"""
        for u in FORMS[:1] + FORMS[3:]:                    # (a passkey= is redacted in a command's answer, as before)
            self.assertEqual(T.shown(u), u)
            self.assertEqual(T.shown(json.dumps({"url": u}), written=True), json.dumps({"url": u}))
            self.assertEqual(S.html.unescape(S._e(u)), u)
            self.assertEqual(T.redact_tree({"guid": u, "url": u}), {"guid": u, "url": u})
        # and nothing that saves or sends calls it: only the log texts' own redactor
        users = {}
        for d in ("arrtool_parts", "service_parts"):
            for f in sorted(os.listdir(os.path.join(os.path.dirname(HERE), d))):
                if f.endswith(".py"):
                    with open(os.path.join(os.path.dirname(HERE), d, f), encoding="utf-8") as fh:
                        n = fh.read().count("log_words(")
                    if n:
                        users[f] = n
        self.assertEqual(users, {"gates.py": 1, "01_helpers.py": 2})     # its def; one docstring and one call

    def test_a_long_text_is_quick(self):
        t = time.monotonic()
        T.log_words("https://a/announce" * 1000 + "http://" * 1000)
        T.log_words("announce " + "http://a" * 1000 + "/a-" * 9000)
        self.assertLess(time.monotonic() - t, 5)


if __name__ == "__main__":
    unittest.main()
