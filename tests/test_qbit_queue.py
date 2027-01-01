"""The qBittorrent side of queue-clean (read-only connector, stall agreement, content
blocker, private-tracker safety), structured import verdicts, new categories, grab loops, and the blocklist,
removal-regret and torrent-folder reports. Offline. Run: python3 -m unittest discover -s tests -v"""
import http.server, io, json, os, shutil, sys, tempfile, time, unittest
from contextlib import redirect_stdout
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.dirname(HERE))
import _testenv  # noqa: E402,F401  each test starts clean (tests/_testenv.py)
import arrtool as T  # noqa: E402
import service as S  # noqa: E402
import test_container as C  # noqa: E402
import test_features as F  # noqa: E402
import test_integration as I  # noqa: E402
import test_adversarial as RV  # noqa: E402


def torrent(h, **kw):
    t = {"hash": h, "name": f"T {h}", "state": "downloading", "progress": 0.5, "availability": 1.0, "num_seeds": 3,
         "private": False, "tracker": "udp://t", "category": "movies", "last_activity": time.time() - 3600,
         "amount_left": 8_000_000_000, "size": 8_000_000_000, "ratio": 0.1, "seeding_time": 0, "has_metadata": True,
         "save_path": "/data/complete/movies", "content_path": f"/data/complete/movies/T {h}"}
    t.update(kw)
    return t


class FakeQb:
    """the QbitClient surface queue-clean uses, with canned answers"""

    def __init__(self, torrents=(), files=None, trackers=None, prefs=None, cats=None, conn="connected", fail=False,
                 flags=None):
        self.torrents, self.files, self.trackers = list(torrents), files or {}, trackers or {}
        self.prefs, self.cats, self.conn, self.fail = prefs or {}, cats or {}, conn, fail
        self.calls = []
        # 5.2+: {hash: a tracker of it fails}; None: an older version, which doesn't say
        self.maindata = {"rid": 1, "torrents": {h: {"has_tracker_error": f, "has_other_announce_error": False}
                                                for h, f in flags.items()}} if flags is not None else {}

    def get(self, path, **params):
        self.calls.append((path, params))
        if path not in T.QB_GET_PATHS:
            raise PermissionError(path)
        if self.fail:
            raise T.QbitError("connection refused")
        return {"app/version": "v5.3.0", "transfer/info": {"connection_status": self.conn, "up_rate_limit": 0},
                "torrents/info": self.torrents, "torrents/categories": self.cats,
                "torrents/files": self.files.get(params.get("hash"), []),
                "torrents/trackers": self.trackers.get(params.get("hash"), []),
                "torrents/properties": {}, "sync/maindata": self.maindata}[path]

    def preferences(self):
        return self.prefs


# ---------------------------------------------------------------- the connector is read-only and fails closed
class QbHandler(http.server.BaseHTTPRequestHandler):
    hits = []
    login_ok = False

    def log_message(self, *a):
        pass

    def _send(self, code, body, headers=None):
        b = body.encode() if isinstance(body, str) else body
        self.send_response(code)
        for k, v in (headers or {}).items():
            self.send_header(k, v)
        self.send_header("Content-Length", str(len(b)))
        self.end_headers()
        self.wfile.write(b)

    def do_GET(self):
        QbHandler.hits.append(("GET", self.path, self.headers.get("Cookie"), self.headers.get("Authorization")))
        if self.path.startswith("/api/v2/app/preferences"):
            return self._send(200, json.dumps({"web_ui_api_key": "SECRETKEY", "web_ui_password": "x", "up_limit": 1024,
                                               "excluded_file_names_enabled": False}))
        if "Cookie" not in self.headers and "Authorization" not in self.headers:
            return self._send(403, "Forbidden")
        if self.path.startswith("/api/v2/app/version"):
            return self._send(200, "v5.3.0")
        return self._send(200, "[]")

    def do_POST(self):
        QbHandler.hits.append(("POST", self.path, None, None))
        if QbHandler.login_ok:
            return self._send(200, "Ok.", {"Set-Cookie": "SID=abc123; HttpOnly"})
        return self._send(200, "Fails.")


class Connector(unittest.TestCase):
    def setUp(self):
        QbHandler.hits = []
        QbHandler.login_ok = False
        self.srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), QbHandler)
        _testenv.serve(self.srv)
        self.addCleanup(self.srv.shutdown)
        self.url = f"http://127.0.0.1:{self.srv.server_address[1]}"

    def test_write_paths_are_refused_before_any_request(self):
        qb = T.QbitClient(self.url, api_key="K")
        for p in ("torrents/delete", "torrents/setCategory", "app/setPreferences", "torrents/add", "app/preferences"):
            with self.assertRaises(PermissionError):
                qb.get(p)
        self.assertEqual(QbHandler.hits, [])

    def test_preferences_keep_only_allowed_keys(self):
        prefs = T.QbitClient(self.url, api_key="K").preferences()
        self.assertEqual(prefs, {"up_limit": 1024, "excluded_file_names_enabled": False})
        self.assertNotIn("SECRETKEY", json.dumps(prefs))

    def test_failed_login_is_never_retried(self):
        qb = T.QbitClient(self.url, user="u", password="wrong")
        with self.assertRaises(T.QbitError):
            qb.get("app/version")
        with self.assertRaises(T.QbitError):
            qb.get("torrents/info")
        self.assertEqual(sum(1 for h in QbHandler.hits if h[0] == "POST"), 1)

    def test_cookie_login_once_then_bearer(self):
        QbHandler.login_ok = True
        qb = T.QbitClient(self.url, user="u", password="p")
        self.assertEqual(qb.get("app/version"), "v5.3.0")
        self.assertEqual(qb.get("app/version"), "v5.3.0")
        self.assertEqual(sum(1 for h in QbHandler.hits if h[0] == "POST"), 1)
        self.assertEqual(QbHandler.hits[-1][2], "SID=abc123")
        QbHandler.hits = []
        T.QbitClient(self.url, api_key="QBKEY5ABCDEFGH").get("app/version")
        self.assertEqual(QbHandler.hits[0][3], "Bearer QBKEY5ABCDEFGH")
        self.assertNotIn("QBKEY5ABCDEFGH", T.redact("key QBKEY5ABCDEFGH in a log line"))


class Snapshot(RV.Base):
    def arrs(self):
        return {"radarr": (self.radarr, "radarr", "6.4.4")}

    def test_private_field_and_fail_closed(self):
        self.model.c["qbit"] = {"url": "http://qb:8080"}
        qb = FakeQb([torrent("aa", private=False, isPrivate=True), dict(torrent("bb"), private=True)])
        snap = T.qbit_snapshot(self.model, self.arrs(), qb)
        self.assertTrue(snap["ok"])
        self.assertIs(snap["torrents"]["aa"]["private"], False)        # isPrivate is never trusted
        self.assertIs(snap["torrents"]["bb"]["private"], True)
        t = torrent("cc")
        del t["private"]                                                # qB 4.x: properties decides
        snap = T.qbit_snapshot(self.model, self.arrs(), FakeQb([t]))
        self.assertIsNone(snap["torrents"]["cc"]["private"])
        snap = T.qbit_snapshot(self.model, self.arrs(), FakeQb(fail=True))
        self.assertFalse(snap["ok"])
        self.assertEqual(snap["torrents"], {})

    def test_qbit_4_private_lookups_are_capped(self):
        self.model.c["qbit"] = {"url": "http://qb:8080"}
        ts = []
        for i in range(12):
            t = torrent(f"{i:02x}")
            del t["private"]                                            # qB 4.x: no private key in torrents/info
            ts.append(t)
        qb = FakeQb(ts)
        qb.get = lambda path, g=qb.get, **p: {"is_private": True} if path == "torrents/properties" else g(path, **p)
        with mock.patch.object(T, "QB_PROPS_MAX", 5):
            snap = T.qbit_snapshot(self.model, self.arrs(), qb)
        priv = [snap["torrents"][f"{i:02x}"]["private"] for i in range(12)]
        self.assertEqual(priv, [True] * 5 + [None] * 7)                 # past the cap: unknown, so kept
        old = FakeQb([dict((k, v) for k, v in torrent(f"{i:02x}").items() if k != "private") for i in range(12)])
        T.qbit_snapshot(self.model, self.arrs(), old)                   # properties without is_private (qB < 4.5)
        self.assertEqual(sum(1 for c in old.calls if c[0] == "torrents/properties"), 1)

    def test_a_login_page_is_not_an_empty_client(self):
        self.model.c["qbit"] = {"url": "http://qb:8080"}
        for path in ("transfer/info", "torrents/info"):
            qb = FakeQb([torrent("aa")])
            qb.get = lambda p, g=qb.get, bad=path, **kw: "<html>login</html>" if p == bad else g(p, **kw)
            snap = T.qbit_snapshot(self.model, self.arrs(), qb)
            self.assertFalse(snap["ok"], path)
            self.assertIn("login page", snap["why"])

    def test_not_configured_means_nothing_changes(self):
        snap = T.qbit_snapshot(self.model, self.arrs())
        self.assertFalse(snap["configured"])

    def test_url_from_the_arrs_download_client(self):
        self.model.c["qbit"] = {}
        self.radarr.download_clients = [{"name": "qB", "implementation": "QBittorrent", "enable": True,
                                         "fields": [{"name": "host", "value": "10.0.0.5"}, {"name": "port", "value": 8080},
                                                    {"name": "password", "value": "********"},
                                                    {"name": "movieCategory", "value": "movies"}]}]
        qb, why = T.qbit_client(self.model, T.arr_qb_clients(self.arrs()))
        self.assertEqual(qb.base, "http://10.0.0.5:8080/api/v2/")
        self.assertEqual(T.arr_qb_clients(self.arrs())["radarr"]["category"], "movies")
        self.assertNotIn("password", json.dumps(T.arr_qb_clients(self.arrs())))


# ---------------------------------------------------------------- stalls, content blocker, orphans, grab loops, private torrents in queue-clean
class QueueClassify(RV.Base):
    def setUp(self):
        super().setUp()
        self.model.c["qbit"] = {"url": "http://qb:8080"}
        self.cfg = T.queue_clean_settings(self.model)

    def run_qc(self, qb, cfg=None, strikes=None, **ctx):
        snap = T.qbit_snapshot(self.model, {"radarr": (self.radarr, "radarr", "6.4.4")}, qb)
        c = dict({"snap": snap}, **ctx)
        st = strikes if strikes is not None else {}
        rows = T.queue_clean(self.model, "radarr", self.radarr, "radarr", cfg or self.cfg, st, time.time(), c)
        return {r["queue_id"]: r for r in rows}, st, c

    def stalled(self, i, **kw):
        return F.qrec(i, f"M.{i}.1080p.x264-G", status="warning", errorMessage="The download is stalled with no connections",
                      downloadId=f"H{i}", **kw)

    def test_a_stall_names_the_client_it_is_in(self):
        """1.1.10: "qBittorrent: stalledDL" stood on a Transmission torrent"""
        for kind, name in ((None, "qBittorrent"), ("transmission", "Transmission"), ("deluge", "Deluge")):
            t = torrent("h1", state="stalledDL")
            snap = T.qbit_snapshot(self.model, {"radarr": (self.radarr, "radarr", "6.4.4")}, FakeQb([t]))
            if kind:
                for x in snap["torrents"].values():
                    x["client_kind"] = kind
            self.radarr.queue = [F.qrec(1, "M.1.1080p.x264-G", downloadId="H1")]
            (r,) = T.queue_clean(self.model, "radarr", self.radarr, "radarr", self.cfg, {}, time.time(), {"snap": snap})
            self.assertEqual((r["detail"], r["qb"].get("client", "qBittorrent")), (f"{name}: stalledDL", name))

    def test_firewalled_freezes_strikes(self):
        self.radarr.queue = [self.stalled(1)]
        rows, st, _ = self.run_qc(FakeQb([torrent("h1", state="stalledDL")], conn="firewalled"))
        self.assertIn("strikes frozen", rows[1]["held"])
        self.assertEqual(st["radarr:H1:stalled"]["count"], 0)
        self.assertFalse(rows[1]["act"])

    def test_a_download_linked_to_no_title_is_left_alone_while_it_downloads(self):
        """1.1.9, from a run on real apps: the client's stall, the speed or a rule took it back into a category that
        removes, with its files, though the docs say never"""
        cfg = dict(self.cfg, strikes=1, min_hours=0, categories={k: True for k in self.cfg["categories"]})
        lost = {"movieId": None, "movie": None, "timeleft": "90.00:00:00", "added": F.utc(hours=-200)}
        cases = {"stalledDL": {}, "metaDL": {"has_metadata": False}, "downloading": {"availability": 0.2},
                 "missingFiles": {}}
        for state, more in cases.items():
            for known in (False, True):
                rec = self.stalled(1) if state == "stalledDL" else F.qrec(1, "Home.Video.2020", downloadId="H1", size=8e9,
                                                                          sizeleft=7.9e9)
                rec.update(dict(lost, movieId=1, movie={"title": "M", "runtime": 120}) if known else lost)
                self.radarr.queue, st = [rec], {}
                for _ in range(2):
                    rows, st, _ = self.run_qc(FakeQb([torrent("h1", state=state, **more)]), cfg=cfg, strikes=st)
                self.assertEqual(bool(rows), known, (state, rows))         # the same download with its title is listed
        # finished: it is the owner's, whatever its state; a dangerous file inside is still malware
        self.radarr.queue = [F.qrec(1, "Home.Video.2020", downloadId="H1", status="completed", **{
            k: lost[k] for k in ("movieId", "movie")})]
        rows, _, _ = self.run_qc(FakeQb([torrent("h1", state="missingFiles")]), cfg=cfg)
        self.assertEqual((rows[1]["category"], rows[1]["act"]), ("needs_you", False))
        self.radarr.queue = [F.qrec(1, "Home.Video.2020", downloadId="H1", **{k: lost[k] for k in ("movieId", "movie")})]
        rows, _, _ = self.run_qc(FakeQb([torrent("h1")], files={"h1": [{"name": "a.exe", "size": 1e6}]}), cfg=cfg)
        self.assertEqual(rows[1]["category"], "malware")

    def test_unreachable_qb_freezes_and_keeps_torrents_in_client(self):
        self.radarr.queue = [self.stalled(1), F.blocked(2, "Caution: Found executable file with extension: '.exe'",
                                                         downloadId="H2")]
        rows, st, _ = self.run_qc(FakeQb(fail=True))
        self.assertIn("frozen", rows[1]["held"])
        self.assertIn("qBittorrent not readable", rows[2]["keep_in_client"])
        self.assertIn("removeFromClient=false", T.queue_delete_path(rows[2], self.cfg))

    def test_qb_downloading_overrides_an_arr_stall(self):
        self.radarr.queue = [self.stalled(1)]
        rows, _, _ = self.run_qc(FakeQb([torrent("h1", state="downloading")]))
        self.assertEqual(rows, {})

    def test_qb_stall_counts_when_the_arr_says_nothing(self):
        self.radarr.queue = [F.qrec(1, "M.1.1080p.x264-G", downloadId="H1")]
        rows, _, _ = self.run_qc(FakeQb([torrent("h1", state="metaDL")]))
        self.assertEqual(rows[1]["category"], "stalled")
        self.assertEqual(rows[1]["qb"]["state"], "metaDL")

    def test_stall_min_days_and_ignore_above_gb(self):
        self.radarr.queue = [self.stalled(1)]
        cfg = dict(self.cfg, stall_min_days=2, strikes=1, min_hours=0)
        rows, _, _ = self.run_qc(FakeQb([torrent("h1", state="stalledDL")]), cfg)
        self.assertFalse(rows[1]["act"])
        self.assertIn("needs 2 days without activity (now ", rows[1]["waiting"])
        cfg = dict(self.cfg, ignore_above_gb=5, strikes=1, min_hours=0)
        rows, _, _ = self.run_qc(FakeQb([torrent("h1", state="stalledDL")]), cfg)
        self.assertIn("over your 5 GB limit", rows[1]["held"])

    def test_content_blocker(self):
        self.radarr.queue = [F.qrec(1, "M.1.1080p.x264-G", downloadId="H1"),
                             F.qrec(2, "M.2.1080p.BluRay.REMUX-G", downloadId="H2"),
                             F.qrec(3, "M.3.1080p.x264-G", downloadId="H3")]
        files = {"h1": [{"name": "M.1/movie.mkv.exe", "size": 2e6}, {"name": "M.1/readme.txt", "size": 10}],
                 "h2": [{"name": "D/BDMV/STREAM/00001.m2ts", "size": 30e9}, {"name": "D/BDMV/JAR/00000/a.jar", "size": 1e5},
                        {"name": "D/BDMV/index.bdmv", "size": 1e3}],
                 "h3": [{"name": "M.3/M.3.mkv", "size": 8e9}, {"name": "M.3/Codec Download Here.txt", "size": 10}]}
        qb = FakeQb([torrent("h1"), torrent("h2"), torrent("h3")], files=files)
        rows, _, ctx = self.run_qc(qb)
        self.assertEqual(rows[1]["category"], "malware")
        self.assertIn("movie.mkv.exe", rows[1]["detail"])
        self.assertNotIn(2, rows)                                    # a full Blu-ray folder is kept
        self.assertNotIn(3, rows)                                    # junk next to the video: report only
        self.assertEqual(ctx["content"]["h3"][0], "junk")
        n = len(qb.calls)
        self.run_qc(qb, content=ctx["content"])                      # verdicts are cached: no second files call
        self.assertEqual(sum(1 for c in qb.calls[n:] if c[0] == "torrents/files"), 0)

    def test_private_malware_stays_in_the_client_but_is_blocklisted(self):
        self.radarr.queue = [F.qrec(1, "M.1.1080p.x264-G", downloadId="H1")]
        qb = FakeQb([torrent("h1", private=True)], files={"h1": [{"name": "x/setup.exe", "size": 1e6}]})
        rows, _, _ = self.run_qc(qb)
        self.assertEqual(rows[1]["keep_in_client"], "private torrent")
        p = T.queue_delete_path(rows[1], self.cfg, {"": False})        # Remove Failed off: blocklisting is safe
        self.assertIn("removeFromClient=false&blocklist=true", p)

    def test_seed_target_keeps_a_finished_torrent(self):
        self.radarr.queue = [F.blocked(1, "No files found are eligible for import", downloadId="H1")]
        self.radarr.indexers = [{"name": "PublicIdx", "fields": [{"name": "seedCriteria.seedRatio", "value": 1.0}]}]
        rows, _, _ = self.run_qc(FakeQb([torrent("h1", progress=1, ratio=0.2)]), private_indexers={})
        self.assertEqual(rows[1]["keep_in_client"], "below the indexer's seed target")

    def test_seed_time_is_in_minutes(self):
        # the arr keeps minutes, the client seconds: an hour seeded is far from a day
        t = torrent("h1", progress=1, seeding_time=3600)
        def why(**kw):
            t.update(kw)
            return T.torrent_keep_reason("Pub", t, {"configured": True, "ok": True},
                                         {"private_indexers": {}}, lambda: {"Pub": (None, 1440)}) or ""
        self.assertEqual(why(), "below the indexer's seed target")
        self.assertNotEqual(why(seeding_time=1440 * 60), "below the indexer's seed target")

    def test_a_failed_import_is_not_the_releases_fault(self):
        r = F.blocked(1, "Failed to import episode, permissions error", customFormatScore=900)
        r["statusMessages"].append({"title": "x", "messages": ["Episode file already imported at 2026-12-01 10:00:00"]})
        self.assertEqual(T.classify_download(self.model, "radarr", [r], T.QUEUE_CLEAN_DEFAULTS)[0], "needs_you")
        # what the unpacker's own message says ("still being unpacked") is a wait
        self.assertEqual(T.classify_download(self.model, "radarr", [F.blocked(1, "Archive is still being unpacked")],
                                             T.QUEUE_CLEAN_DEFAULTS)[0], "unpacking")

    def test_a_pack_with_one_episode_out_is_not_a_fake(self):
        def pack(*days):
            return [F.qrec(10 + i, "Show.S02.1080p.WEB.x264-G", downloadId="PACK", seriesId=5, movieId=None, movie=None,
                           series={"title": "Show", "runtime": 45}, episodeId=i, added=F.utc(), episode={"airDateUtc": F.utc(days=d)})
                    for i, d in enumerate(days)]
        self.assertNotEqual(T.classify_download(self.model, "sonarr", pack(-20, -10, 5), self.cfg)[0], "fake")
        self.assertEqual(T.classify_download(self.model, "sonarr", pack(5, 12, 19), self.cfg)[0], "early")      # 1.2.11 (128)

    # ---- 1.2.11 (128): grabbed over 48 hours before it airs: listed, unless a second sign says that it is a fake
    def early(self, i=1, days=5, **kw):
        kw = dict({"series": {"title": "Show Night", "runtime": 45}, "episode": {
            "airDateUtc": F.utc(days=days), "seasonNumber": 1, "episodeNumber": 7, "title": "Harbor"}}, **kw)
        return F.qrec(i, "Show.Night.S01E07.1080p.WEB.x264-G", downloadId=f"H{i}", seriesId=5, episodeId=i, movieId=None, movie=None,
                      added=F.utc(), **kw)

    def nine(self, rec, files=None, cfg=None, t=None, fail=False, n=9):
        """n hourly runs of one Sonarr download -> (its last row, strikes, paths asked of Sonarr)"""
        qb = FakeQb([torrent("h1", **(t or {}))] if files is not None or t else [], files={"h1": files or []})
        self.sonarr.queue, st, asked, now, out = [rec], {}, [], time.time(), None
        kept = {}                                                         # the content verdicts are kept from run to run
        if fail:
            get = qb.get
            qb.get = lambda path, **kw: (_ for _ in ()).throw(T.QbitError("no")) if path == "torrents/files" else get(path, **kw)
        real = self.sonarr.get
        with mock.patch.object(self.sonarr, "get", lambda p, *a, **kw: (asked.append(p), real(p, *a, **kw))[1]):
            for h in range(n):
                snap = T.qbit_snapshot(self.model, {"sonarr": (self.sonarr, "sonarr", "4.0.19")}, qb)
                rows = T.queue_clean(self.model, "sonarr", self.sonarr, "sonarr", cfg or self.cfg, st, now + h * 3600,
                                     {"snap": snap, "private_indexers": {}, "content": kept})
                out = rows[0] if rows else None
        return out, st, asked

    @staticmethod
    def named(*names, **kw):
        return [dict({"name": n, "size": 3e9}, **kw) for n in names]

    def test_an_early_one_with_nothing_against_it_stays(self):
        done = dict(status="completed", trackedDownloadStatus="warning", trackedDownloadState="importPending")
        said = lambda *xs: [{"title": t, "messages": [m]} for t, m in xs]  # noqa: E731
        right = "Show.Night.S01E07.1080p.WEB.x264-G/show.night.s01e07.mkv"
        cases = {
            "right name": (self.early(), self.named(right)),
            "33 days": (self.early(days=33), self.named(right)),
            "scrambled": (self.early(), self.named("a8f3k29dk3m1x7q0b2.mkv")),
            "junk beside it": (self.early(), self.named(right, "how to install codec.txt")),
            "still packed": (self.early(), self.named("x/show.r00", "x/show.rar", "x/sample.mkv")),
            "a disc": (self.early(), self.named("x/BDMV/STREAM/00055.m2ts")),
            "a file it skips": (self.early(), self.named("web.mkv", priority=0)),
            "the right one is skipped": (self.early(), self.named("web.mkv") + self.named(right, priority=0)),
            "video skipped, .nfo left": (self.early(), self.named("x/a.nfo") + self.named("web.mkv", priority=0)),
            "video skipped, .srt left": (self.early(), self.named("x/a.srt") + self.named("web.mkv", priority=0)),
            "no extension": (self.early(), self.named("x/a.nfo", "x/show night s01e07")),
            "rmvb": (self.early(), self.named("x/a.nfo", "x/show.night.s01e07.rmvb")),
            "ogm beside a video": (self.early(), self.named("x/web.mkv", "x/show.night.s01e07.ogm")),
            "sample not known": (self.early(**dict(done, trackedDownloadState="importBlocked"), statusMessages=said(
                (right.split("/")[1], "Unable to determine if file is a sample"))), None),
            "sample not known, pending": (self.early(**done, statusMessages=said(
                (right.split("/")[1], "Unable to determine if file is a sample"))), None),
            "title to come": (self.early(**done, statusMessages=said(
                (right.split("/")[1], "Sample. Episode has a TBA title and recently aired"))), None),
            "one of two fits": (self.early(), self.named("web.mkv", right)),
            "no files yet": (self.early(), []),
            "small, length unknown": (self.early(size=5e7, series={"title": "Show Night"}), self.named(right)),
            "waits to be unpacked": (self.early(**done, statusMessages=said(("show.rar", "Found archive file, might need to be extracted"))), None),
            "packed, with a video": (self.early(**done, statusMessages=said(("show.rar", "Unable to parse file"), ("web.mkv", "Unable to parse file"))), None),
            "a rejected sample": (self.early(**done, statusMessages=said(("sample-web.mkv", "Not a quality upgrade"))), None),
            "usenet": (self.early(protocol="usenet"), None),
            "not an upgrade": (self.early(**done, statusMessages=said((right.split("/")[1], "Not a Custom Format upgrade for existing episode file(s)"))), None),
            "matched by ID": (self.early(**done, statusMessages=said(("x", "release was matched to series by ID. Manual Import required."))), None),
            "stalled": (self.early(status="warning", errorMessage="The download is stalled with no connections"), self.named(right)),
            "unmonitored": (self.early(episode={"airDateUtc": F.utc(days=5), "monitored": False, "seasonNumber": 1, "episodeNumber": 7}), self.named(right))}
        for name, (rec, files) in cases.items():
            for fake_on in (True, False):
                cfg = dict(self.cfg, categories=dict.fromkeys(self.cfg["categories"], True), stall_min_days=0)
                cfg["categories"]["fake"] = fake_on
                with self.subTest(name, fake=fake_on):
                    row, st, asked = self.nine(rec, files, cfg, t={"state": "stalledDL"} if name == "stalled" else None)
                    self.assertEqual((row["category"], row["act"]), ("early", False), row["detail"])
                    self.assertNotIn("sonarr:H1:fake", st)
                    self.assertFalse([p for p in asked if p.startswith("/manualimport")])

    def test_an_early_one_with_a_second_sign_is_a_fake(self):
        done = dict(status="completed", trackedDownloadStatus="warning", trackedDownloadState="importBlocked")
        said = lambda *xs: [{"title": t, "messages": [m]} for t, m in xs]  # noqa: E731
        right = "show.night.s01e07.mkv"
        cases = {
            "far too small": (self.early(size=5e7), self.named(right), "50"),
            "nothing to import": (self.early(**done, statusMessages=said((right, "Sample"))), None, "nothing in it can be imported"),
            "a locked archive": (self.early(**done, statusMessages=said(("x", "archive is encrypted, password needed"))), None, "nothing in it"),
            "no video": (self.early(), self.named("x/readme.txt", "x/cover.jpg"), "no video file in the torrent"),
            "another video": (self.early(), self.named("x/readme1.mkv"), "its video is called readme1.mkv"),
            "half done": (self.early(), self.named("x/web.mkv.!qB"), "its video is called web.mkv"),
            "Sonarr names it": (self.early(**done, statusMessages=said(("web.mkv", "Unable to parse file"))), None, "its video is called web.mkv")}
        for name, (rec, files, why) in cases.items():
            with self.subTest(name):
                row, _, _ = self.nine(rec, files)
                self.assertEqual((row["category"], row["act"], row["detail"].startswith("grabbed ")), ("fake", True, True), row)
                self.assertIn(why.replace("50", "48 MB"), row["detail"])
                self.assertFalse(self.nine(rec, files, n=2)[0]["act"])            # its strikes count as before
        row, _, _ = self.nine(self.early(), self.named("x/setup.exe", right), n=1)
        self.assertEqual((row["category"], row["act"]), ("malware", True))        # at once, as before

    def test_a_file_list_that_cannot_be_read_is_no_sign(self):
        row, st, _ = self.nine(self.early(), self.named("x/web.mkv"), fail=True)
        self.assertEqual((row["category"], row["act"], "sonarr:H1:fake" in st), ("early", False, False))
        # nor is one that isn't looked at
        row, _, _ = self.nine(self.early(), self.named("x/web.mkv"), dict(self.cfg, content_blocker=False))
        self.assertEqual(row["category"], "early")

    def test_an_indexer_that_was_renamed_keeps_its_torrent(self):
        """1.2.11 (H3-2)"""
        self.radarr.queue = [F.blocked(1, "No files found are eligible for import", downloadId="H1")]
        qb = FakeQb([torrent("h1", progress=1, ratio=0.2)])
        gone = ("Radarr/Sonarr has no indexer called that now (renamed, deleted, or pushed by another tool), so the seed "
                "target is unknown")
        for names, want in ((["New name"], gone),
                            ([], gone),
                            (["New name", "PublicIdx"], None)):
            self.radarr.indexers = [{"name": n} for n in names]
            rows, _, _ = self.run_qc(qb, private_indexers={})
            if want:
                self.assertEqual(rows[1]["keep_in_client"], want)
            else:
                self.assertNotIn("seed target", rows[1].get("keep_in_client") or "")

    def test_a_pack_has_one_downloads_size(self):
        # Sonarr sends one record per episode, each with the whole download's size
        recs = [F.qrec(10 + e, "Show.S02.1080p.WEB.x264-G", downloadId="PACK", seriesId=5, movieId=None, movie=None,
                       series={"title": "Show", "runtime": 45}, episodeId=e, size=8e9, sizeleft=4e9,
                       episode={"airDateUtc": F.utc(days=-20)}) for e in range(4)]
        def run(**kw):
            self.sonarr.queue, c = [dict(r, **kw) for r in recs], {}
            return T.queue_clean(self.model, "sonarr", self.sonarr, "sonarr", self.cfg, {}, time.time(), c), c
        rows, c = run()
        self.assertEqual((rows, c["normal"][0]["size"]), ([], 8e9))
        # 1.2.8: what the page's Remove… needs; a grouped Sonarr 5 record is removed nowhere, so it has no id
        self.assertEqual((c["normal"][0]["queue_id"], c["normal"][0]["downloadId"], c["normal"][0]["status"]), (10, "PACK", "downloading"))
        with mock.patch.object(T, "queue_grouped", lambda r: True):
            self.assertIsNone(run()[1]["normal"][0]["queue_id"])
        rows, _ = run(status="warning", errorMessage="The download is stalled with no connections")
        self.assertEqual(rows[0]["size"], 8e9)

    def test_other_malware_rules_read_the_files_again(self):
        self.radarr.queue = [F.qrec(1, "M.1.1080p.x264-G", downloadId="H1"), F.qrec(2, "M.2.1080p.x264-G", downloadId="H2")]
        qb = FakeQb([torrent("h1"), torrent("h2")],
                    files={h: [{"name": f"M/{h}.mkv", "size": 8e9}] for h in ("h1", "h2")})
        path = T.state_path(self.model, "content-verdicts.json")
        def ctx():
            c = T.queue_clean_context(self.model, {}, self.cfg, time.time())
            self.run_qc(qb, content=c["content"], content_rules=c["content_rules"])
            T.write_json_atomic(path, dict(c["content"], _rules=c["content_fp"]))
            return c
        self.model.c["queue_clean"] = {"extra_malware_patterns": [r"h1\.mkv"]}
        c = ctx()
        self.assertEqual((c["content"]["h1"][0], c["content"]["h2"][0]), ("malware", None))
        n = len(qb.calls)
        ctx()                                        # the same rules: nothing is read again
        self.assertEqual([x for x in qb.calls[n:] if x[0] == "torrents/files"], [])
        self.model.c["queue_clean"] = {"extra_malware_patterns": []}
        c = ctx()                                    # the pattern was a mistake: only its verdict goes
        self.assertEqual((c["content"]["h1"][0], c["content"]["h2"][0]), (None, None))
        self.assertEqual([x[1]["hash"] for x in qb.calls[n:] if x[0] == "torrents/files"], ["h1"])

    def test_prowlarr_private_indexer(self):
        self.radarr.queue = [F.blocked(1, "No files found are eligible for import", downloadId="H1", indexer="PT (Prowlarr)")]
        rows, _, _ = self.run_qc(FakeQb([torrent("h1")]), private_indexers={"PT (Prowlarr)": "private"})
        self.assertIn("private indexer", rows[1]["keep_in_client"])

    def test_new_categories(self):
        cfg = dict(self.cfg, categories=dict(self.cfg["categories"], orphan=True, unmonitored=True))
        self.radarr.queue = [F.qrec(1, "M.1.1080p.x264-G", movieId=None, movie=None, status="completed"),
                             F.qrec(2, "M.2.1080p.x264-G", movie={"title": "Off", "monitored": False, "runtime": 100}),
                             F.qrec(3, "M.3.1080p.x264-G", downloadId="H3"),
                             F.qrec(4, "M.4.1080p.x264-G", movieId=None, movie=None, downloadId="H4")]
        rows, _, _ = self.run_qc(FakeQb([torrent("h3", state="missingFiles"), torrent("h4")]), cfg)
        self.assertEqual((rows[1]["category"], rows[2]["category"], rows[3]["category"]),
                         ("needs_you", "unmonitored", "missing_files"))
        # a download the arr matches to no title is never removed, even with orphan on: the queue can't tell a
        # deleted title from a renamed or manual download waiting for Import as
        self.assertFalse(rows[1]["act"])
        self.assertIn("never removed automatically", rows[1]["detail"])
        self.assertNotIn(4, rows)                      # still downloading: the arr matches it when it finishes
        self.assertTrue(rows[2]["act"])
        self.assertIn("blocklist=false&skipRedownload=true", T.queue_delete_path(rows[2], cfg))

    def test_a_pack_with_one_monitored_episode_is_kept(self):
        recs = [F.qrec(10 + e, "Show.S01.1080p.x264-G", downloadId="PACK", seriesId=5, movieId=None, movie=None,
                       series={"title": "Show", "runtime": 45}, episodeId=e,
                       episode={"monitored": e == 2, "airDateUtc": "2020-01-01T00:00:00Z"}) for e in (1, 2, 3)]
        self.assertEqual(T._orphan_or_unmonitored("sonarr", recs), (None, ""))
        for r in recs:
            r["episode"]["monitored"] = False
        self.assertEqual(T._orphan_or_unmonitored("sonarr", recs)[0], "unmonitored")


class ImportVerdicts(unittest.TestCase):
    def test_reasons(self):
        # the v3 API's real shape: ImportRejectionResource has Reason (= the rejection's message) and Type only
        def V(*texts):
            return T.import_verdict([{"rejections": [{"reason": t, "type": "permanent"}]} for t in texts])[0]
        self.assertEqual(V("Not a Custom Format upgrade for existing movie file(s). New: [x265 Tier 6] (2700) do not "
                           "improve on Existing: [x265 Tier 3] (4200)"), "not_upgrade")
        self.assertEqual(V("Not a Custom Format upgrade for existing episode file(s). AfterRename: [] (0) do not "
                           "improve on Existing: [x] (2700) even though BeforeRename: [y] (4200) did."), "needs_you")
        self.assertEqual(V("Not an upgrade for existing movie file. Existing quality: Bluray-1080p. New Quality "
                           "WEBDL-1080p."), "not_upgrade")
        self.assertEqual(V("Movie file already imported at 2026-12-01 10:00:00"), "not_upgrade")
        self.assertEqual(V("Sample"), "failed_import")
        self.assertEqual(V("No audio tracks detected"), "failed_import")
        self.assertEqual(V("Episode has a TBA title and recently aired"), "will_resolve")
        self.assertEqual(V("Caution: Found executable file with extension: '.exe'"), "malware")
        self.assertEqual(V("Caution: Found potentially dangerous file with extension: .lnk"), "malware")
        self.assertEqual(V("Unknown Series"), "needs_you")
        self.assertEqual(V("Not enough free space"), "needs_you")
        # a file the arr can't place beats "not an upgrade" on another file
        self.assertEqual(V("Not a quality revision upgrade for existing movie file(s)", "Unknown Movie"), "needs_you")
        self.assertEqual(V("Some text no arr sends"), None)                                    # regexes decide

    def test_a_partly_imported_pack_needs_you(self):
        # a file with no reason of its own hasn't been imported yet, or its import failed (disk full, no permission):
        # the other files' "already imported" and samples say nothing about it
        done, sample = [{"reason": "Episode file already imported at 2026-12-01 10:00:00"}], [{"reason": "Sample"}]
        def V(*rejs):
            return T.import_verdict([{"rejections": r} for r in rejs])[0]
        self.assertEqual(V(done, []), "needs_you")
        self.assertEqual(V(sample, []), "needs_you")
        self.assertEqual(V(done, [{"reason": "Some text no arr sends"}]), "needs_you")
        self.assertEqual(V(done, done), "not_upgrade")
        self.assertEqual(V(done, sample), "not_upgrade")
        self.assertEqual(V([]), None)

    def test_messages_no_reason_knows(self):
        self.assertEqual(T.import_verdict([{"rejections": [{"message": "Not an upgrade"}]}])[0], None)

    def test_an_enum_name_in_reason_is_still_read(self):
        # another shape (a fork, a later API) with the enum name itself
        def V(r):
            return T.import_verdict([{"rejections": [{"reason": r}]}])[0]
        self.assertEqual(V("NotCustomFormatUpgrade"), "not_upgrade")
        self.assertEqual(V("NotCustomFormatUpgradeAfterRename"), "needs_you")
        self.assertEqual(V("ExecutableFile"), "malware")

    def test_structured_verdict_in_queue_clean(self):
        b = RV.Base("run")
        b.setUp()
        self.addCleanup(b.tearDown)
        cfg = T.queue_clean_settings(b.model)
        b.radarr.queue = [F.blocked(1, "Not a Custom Format upgrade for existing movie file(s)", customFormatScore=900)]
        b.radarr.manualimport = {"D1": [{"customFormatScore": 300, "rejections": [
            {"reason": "Not a Custom Format upgrade for existing movie file(s). AfterRename: [] (0) do not improve on "
                       "Existing: [x] (300) even though BeforeRename: [y] (900) did.", "type": "permanent"}]}]}
        rows = T.queue_clean(b.model, "radarr", b.radarr, "radarr", cfg, {}, time.time(), {})
        self.assertEqual(rows[0]["category"], "needs_you")
        self.assertIn("the file scores 300, the release scored 900", rows[0]["score_gap"])
        b.radarr.manualimport = {"D1": [{"rejections": [{"message": "x"}]}]}
        rows = T.queue_clean(b.model, "radarr", b.radarr, "radarr", cfg, {}, time.time(), {})
        self.assertEqual(rows[0]["category"], "not_upgrade")                        # fallback
        rows = T.queue_clean(b.model, "radarr", b.radarr, "radarr", cfg, {}, time.time(), {"mi_budget": [0]})
        self.assertEqual(b.radarr.manualimport_calls, 2)                            # the budget is respected


class GrabLoops(RV.Base):
    def hist(self):
        now = F.utc()
        h = []
        for k in range(4):            # 4 grabs of one movie, none imported
            h.append({"eventType": "grabbed", "date": now, "downloadId": f"L{k}", "movieId": 2,
                      "movie": {"title": "Hacksaw Ridge"}, "sourceTitle": f"Hacksaw.{k}.x264-G"})
        h.append({"eventType": "grabbed", "date": now, "downloadId": "OK", "movieId": 1, "movie": {"title": "Fast Five"}})
        h.append({"eventType": "downloadFolderImported", "date": now, "downloadId": "OK", "movieId": 1})
        return h

    def test_loop_found_and_no_new_search(self):
        self.radarr.history = self.hist()
        L = T.grab_loops(self.radarr, "radarr", 7, queued=["L3"])
        self.assertEqual(list(L), ["2"])
        self.assertEqual((L["2"]["grabs"], L["2"]["failed"]), (4, 3))
        cfg = T.queue_clean_settings(self.model)
        self.radarr.queue = [F.blocked(9, "No files found are eligible for import", downloadId="L3", movieId=2)]
        rows = T.queue_clean(self.model, "radarr", self.radarr, "radarr", cfg, {}, time.time(), {"loops_on": True})
        self.assertIn("3 grabs without an import", rows[0]["no_research"])
        self.assertIn("skipRedownload=true", T.queue_delete_path(rows[0], cfg))

    def test_season_pack_rows_count_once(self):
        now = F.utc()
        self.sonarr.history = [{"eventType": "grabbed", "date": now, "downloadId": f"P{k}", "seriesId": 3,
                                "episodeId": e, "series": {"title": "Silo"}} for k in range(2) for e in (1, 2, 3)]
        self.assertEqual(T.grab_loops(self.sonarr, "sonarr", 7), {})               # 2 downloads, not 6 grabs

    def test_a_grab_still_downloading_is_no_failed_grab(self):
        self.radarr.history = self.hist()
        self.assertEqual(T.grab_loops(self.radarr, "radarr", 7, queued=["L2", "L3"]), {})       # 2 failed, 2 waiting

    def test_hand_picks_are_not_another_tool(self):
        self.radarr.history = self.hist()
        for r in self.radarr.history:
            r["data"] = {"releaseSource": "InteractiveSearch"}
        self.assertIn("picked by hand", T.grab_loops(self.radarr, "radarr", 7)["2"]["hint"])
        self.radarr.history[0]["data"] = {"releaseSource": "Rss"}
        self.assertNotIn("picked by hand", T.grab_loops(self.radarr, "radarr", 7)["2"]["hint"])

    def test_alert_once(self):
        self.radarr.history = self.hist()
        rc, out = self.run_cmd(T.cmd_queue_clean, apply=False, hold_not_upgrade="")
        self.assertIn("GRAB LOOP NEW: 1 title(s)", out)
        rc, out = self.run_cmd(T.cmd_queue_clean, apply=False, hold_not_upgrade="")
        self.assertNotIn("GRAB LOOP NEW", out)


# ---------------------------------------------------------------- qBittorrent lint and tracker errors
class QbReports(unittest.TestCase):
    def test_lint(self):
        snap = {"up_limit": 1024, "connection_status": "connected"}
        F_ = T.qbit_lint({"excluded_file_names_enabled": False, "max_ratio_enabled": True, "max_ratio_act": 3},
                         {"movies": {"share_limit_action": "RemoveWithContent"}}, snap,
                         {"radarr": {"category": "movies"}, "radarr2": {"category": "movies"},
                          "sonarr": {"category": "tv"}})
        c = [(f["sev"], f["check"]) for f in F_]
        self.assertIn(("danger", "qbit-category"), c)          # tv missing
        self.assertIn(("warn", "qbit-category"), c)            # movies shared
        self.assertEqual(c.count(("danger", "qbit-share-limit")), 2)
        self.assertIn(("info", "qbit-excluded-files"), c)
        self.assertIn(("info", "qbit-upload"), c)

    def test_tracker_errors(self):
        qb = FakeQb(trackers={"a": [{"url": "** [DHT] **", "status": 0}, {"url": "https://pt/announce", "status": 4,
                                                                          "msg": "Unregistered torrent"}],
                              "b": [{"url": "udp://x", "status": 4, "msg": "Connection timed out"},
                                    {"url": "udp://y", "status": 2, "msg": ""}]})
        snap = {"ok": True, "client": qb, "torrents": {"a": torrent("a", state="stalledDL"),
                                                       "b": torrent("b", state="error")}}
        out = T.tracker_errors(snap, {"movies"})
        self.assertEqual([(x["hash"], x["kind"]) for x in out], [("a", "unregistered")])   # b has a working tracker


# ---------------------------------------------------------------- torrent folders
class TorrentAudit(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.root = os.path.join(self.tmp, "torrents", "complete", "movies")
        os.makedirs(self.root)
        old = time.time() - 30 * 86400

        def mk(rel, size=10, age=old):
            p = os.path.join(self.tmp, "torrents", rel)
            os.makedirs(os.path.dirname(p), exist_ok=True)
            with open(p, "wb") as fh:
                fh.write(b"x" * size)
            os.utime(p, (age, age))
            return p
        self.owned = mk("complete/movies/Owned/owned.mkv", 100)
        mk("complete/movies/Leftover/left.mkv", 50)
        for d in ("Leftover", "Owned"):
            os.utime(os.path.join(self.root, d), (old, old))
        mk("complete/movies/Fresh.mkv", 5, time.time())
        mk("complete/movies/Bait S01E01.exe", 7)
        os.makedirs(os.path.join(self.tmp, "usenet", "complete"))
        mk("../usenet/complete/never.mkv", 5)
        self.snap = {"arr_clients": {"radarr": {"category": "movies"}}, "torrents": {
            "o": torrent("o", progress=1, save_path="/data/complete/movies", content_path="/data/complete/movies/Owned",
                         name="Owned")}}
        self.pm = {"/data": os.path.join(self.tmp, "torrents")}

    def transmission(self, at="/data/complete/movies/incomplete", on=True, rel="Half.mkv.part", progress=0.5):
        """a torrent that Transmission keeps in its folder for unfinished ones, 30 days old -> (snapshot, its file)"""
        old = time.time() - 30 * 86400
        p = os.path.join(self.root, "incomplete", rel)
        os.makedirs(os.path.dirname(p))
        with open(p, "wb") as fh:
            fh.write(b"x")
        for x in (p, os.path.join(self.root, "incomplete")):
            os.utime(x, (old, old))
        cl = T.TransmissionClient("http://tr:9091")
        cl.call = mock.Mock(return_value={"incomplete-dir-enabled": on, "incomplete-dir": at})
        row = torrent("t", progress=progress, save_path="/data/complete/movies", content_path="/data/complete/movies/Half.mkv",
                      name="Half.mkv", client_kind="transmission")
        return dict(self.snap, torrents=dict(self.snap["torrents"], t=row), clients={"transmission": cl}), p

    def left(self, snap, roots=None, pm=None):
        rep = T.torrent_audit(snap, pm or self.pm, roots=roots, max_orphan_share=1)
        return [os.path.relpath(o["path"], self.root) for o in rep["orphans"]], rep.get("orphans_untold")

    def test_transmissions_folder_for_unfinished_torrents_is_not_left_behind(self):
        """1.3.2 (opt-150): its torrents only say where they go once they are done"""
        snap, _ = self.transmission()
        inside = os.path.join(self.root, "incomplete")
        self.assertEqual(self.left(snap), (["Bait S01E01.exe", "Leftover"], None))
        self.assertEqual(self.left(snap, [inside]), ([], None))
        with open(os.path.join(inside, "Gone.mkv.part"), "wb"):        # of a torrent that was removed: still listed
            pass
        os.utime(os.path.join(inside, "Gone.mkv.part"), (1e9, 1e9))
        self.assertEqual(self.left(snap, [inside]), (["incomplete/Gone.mkv.part"], None))

    def test_transmissions_unfinished_folder_that_is_not_in_path_map(self):
        snap, _ = self.transmission("/half/incomplete")
        self.assertEqual(self.left(snap), (["Bait S01E01.exe", "Leftover"], None))
        self.assertEqual(self.left(snap, [os.path.join(self.root, "incomplete")]), ([], None))

    def test_transmission_without_such_a_folder_or_an_answer(self):
        snap, _ = self.transmission(on=False)
        self.assertEqual(self.left(snap), (["Bait S01E01.exe", "Leftover", "incomplete"], None))
        for bad in ({}, {"incomplete-dir-enabled": True}, {"incomplete-dir-enabled": "yes", "incomplete-dir": "/x"}):
            snap["clients"]["transmission"].call.return_value = bad
            got, why = self.left(snap)
            self.assertEqual(got, [], bad)
            self.assertIn("where it keeps unfinished torrents", why)

    def test_orphans_bait_and_hardlinks(self):
        rep = T.torrent_audit(self.snap, self.pm)
        paths = [os.path.basename(o["path"]) for o in rep["orphans"]]
        self.assertEqual(paths, ["Bait S01E01.exe", "Leftover"])
        self.assertEqual([os.path.basename(b["path"]) for b in rep["bait"]], ["Bait S01E01.exe"])
        self.assertEqual([x["name"] for x in rep["not_linked"]], ["Owned"])
        os.link(self.owned, os.path.join(self.tmp, "lib.mkv"))
        self.assertEqual(T.torrent_audit(self.snap, self.pm)["not_linked"], [])
        self.assertFalse(any("usenet" in o["path"] for o in rep["orphans"] + rep["bait"]))

    def test_a_part_file_of_a_torrent_is_not_left_behind(self):
        """1.2.8 (H6-1): Transmission's ending for an unfinished file, as qBittorrent's .!qB"""
        old = time.time() - 30 * 86400
        for name in ("Half.mkv.part", "Half2.mkv.!qB", "Nobodys.mkv.part"):
            p = os.path.join(self.root, name)
            with open(p, "wb") as fh:
                fh.write(b"x" * 60)
            os.utime(p, (old, old))
        for h, name in (("s", "Half.mkv"), ("t", "Half2.mkv")):
            self.snap["torrents"][h] = torrent(h, progress=0.5, save_path="/data/complete/movies", name=name,
                                               content_path="/data/complete/movies/" + name)
        rep = T.torrent_audit(self.snap, self.pm)
        self.assertEqual([os.path.basename(o["path"]) for o in rep["orphans"]],
                         ["Bait S01E01.exe", "Leftover", "Nobodys.mkv.part"])

    def test_a_folder_a_torrents_files_are_in_is_not_left_behind(self):
        # qBittorrent's "Create subfolder": the torrent's own path is the file, its folder is named nowhere
        d = os.path.join(self.root, "Made.Up.2020.1080p-GRP")
        os.makedirs(d)
        old = time.time() - 30 * 86400
        with open(os.path.join(d, "made.up.mkv"), "wb") as fh:
            fh.write(b"x" * 60)
        for p in (os.path.join(d, "made.up.mkv"), d):
            os.utime(p, (old, old))
        self.snap["torrents"]["s"] = torrent(
            "s", progress=1, save_path="/data/complete/movies", name="made.up.mkv",
            content_path="/data/complete/movies/Made.Up.2020.1080p-GRP/made.up.mkv")
        rep = T.torrent_audit(self.snap, self.pm)
        self.assertEqual([os.path.basename(o["path"]) for o in rep["orphans"]], ["Bait S01E01.exe", "Leftover"])

    def test_safety_stop_on_a_wrong_path_map(self):
        snap = dict(self.snap, torrents={})
        rep = T.torrent_audit(snap, self.pm, roots=[self.root])
        self.assertIsNotNone(rep["stopped"])
        self.assertEqual(rep["orphans"], [])

    def test_usenet_root_is_refused(self):
        rep = T.torrent_audit(dict(self.snap, torrents={}), self.pm,
                              roots=[os.path.join(self.tmp, "usenet", "complete")])
        self.assertEqual(rep["roots"], [])

    def test_command_needs_a_path_map(self):
        m = T.Model(config_path=I.CONFIG, need_overlay=False)
        with redirect_stdout(io.StringIO()) as buf:
            rc = T.cmd_torrent_audit(m, type("A", (), {"only": None})())
        self.assertEqual(rc, 2)
        self.assertIn("qbit.path_map", buf.getvalue())


# ---------------------------------------------------------------- removals
class Removals(F.QueueClean):
    def test_blocklist_report_and_regret(self):
        self.radarr.queue = [F.blocked(1, "Caution: Found executable file with extension: '.exe'", customFormatScore=500,
                                       added=F.utc(hours=-5))]
        rc, out = self.run_clean(apply=True)
        self.assertEqual(rc, 0, out)
        rem = T.queue_clean_removals(self.model)
        self.assertEqual([(r["instance"], r["category"], r["score"]) for r in rem], [("radarr", "malware", 500)])
        self.radarr.blocklist = [{"id": 1, "sourceTitle": rem[0]["release"], "indexer": "GoneIdx", "message": "x"},
                                 {"id": 2, "sourceTitle": "Other.x264-G", "indexer": "PublicIdx",
                                  "message": "Manually marked as failed"}]
        self.radarr.indexers = [{"name": "PublicIdx"}]
        rc, out = self.run_cmd(T.cmd_blocklist_report)
        self.assertEqual(rc, 0, out)
        with open(T.state_path(self.model, "blocklist-report.json")) as fh:
            rep = json.load(fh)["instances"]["radarr"]
        self.assertIn(["queue-clean: malware", 1], rep["by_reason"])
        self.assertEqual(rep["indexer_gone"], {"GoneIdx": 1})
        self.radarr.history = [{"eventType": "downloadFolderImported", "date": F.utc(hours=1), "movieId": 1,
                                "sourceTitle": "Later.x264-G", "data": {"customFormatScore": "200"}}]
        rc, out = self.run_cmd(T.cmd_removal_regret)
        self.assertIn("REMOVAL REGRET: 1 of 1", out)

    def test_an_address_in_a_blocklist_message_is_masked(self):
        rows = [{"instance": "radarr", "release": "M.1080p.x265-SEV", "category": "stalled", "title": "M"}]
        said = "no answer from https://ix.example/get/madeupkey"
        self.radarr.blocklist = [{"id": i, "sourceTitle": r, "indexer": "PublicIdx", "message": said}
                                 for i, r in enumerate((rows[0]["release"], "Other.x264-G"))]
        self.radarr.indexers = [{"name": "PublicIdx"}]
        with mock.patch.object(T, "queue_clean_removals", lambda *a, **k: rows):
            self.run_cmd(T.cmd_blocklist_report)
        with open(T.state_path(self.model, "blocklist-report.json")) as fh:
            rep = json.load(fh)["instances"]["radarr"]
        self.assertIn(["no answer from https://ix.example/[address hidden]", 1], rep["by_reason"])
        self.assertEqual([x["message"] for x in rep["stalled_good_tier"]], ["no answer from https://ix.example/[address hidden]"])

    def test_good_releases_blocked_as_slow_are_listed_too(self):
        """R1-7: a slow removal blocklists as a stalled one does"""
        rows = [{"instance": "radarr", "release": f"M{i}.1080p.x265-SEV", "category": c, "title": "M"}
                for i, c in enumerate(("stalled", "slow", "malware"))]
        self.radarr.blocklist = [{"id": i, "sourceTitle": r["release"], "indexer": "PublicIdx", "message": "x"}
                                 for i, r in enumerate(rows)]
        self.radarr.indexers = [{"name": "PublicIdx"}]
        with mock.patch.object(T, "queue_clean_removals", lambda *a, **k: rows):
            rc, out = self.run_cmd(T.cmd_blocklist_report)
        self.assertEqual(rc, 0, out)
        with open(T.state_path(self.model, "blocklist-report.json")) as fh:
            rep = json.load(fh)["instances"]["radarr"]
        self.assertEqual([x["why"] for x in rep["stalled_good_tier"]], ["stalled", "slow"])
        self.assertIn("SLOW, GOOD TIER", out)


class BlocklistJoin(unittest.TestCase):
    """1.1.9, from a run on real apps: the client's name for a torrent isn't always the indexer's title"""
    AT = "2026-12-24T12:00:00Z"

    def row(self, release, movie=1, at=AT, asked=True):
        return {"release": release, "movieId": movie, "at": at, "blocklisted": asked, "category": "slow"}

    def test_the_same_release_under_another_name(self):
        b = {"sourceTitle": "A Film 2020 1080p x265-SEV", "movieId": 1, "date": "2026-12-24T12:00:01Z"}
        r = self.row("A.Film.2020.1080p.x265-SEV.mkv", at="2026-12-01T00:00:00Z")
        self.assertIs(T.blocklist_removal(b, [self.row("Other.x265-SEV", movie=2), r], "movieId"), r)

    def test_else_the_one_removal_of_that_title_just_before(self):
        b = {"sourceTitle": "A.Film.2020.1080p.x265-SEV", "movieId": 1, "date": "2026-12-24T12:00:01Z"}
        r = self.row("disc one")
        self.assertIs(T.blocklist_removal(b, [r], "movieId"), r)
        for other in ([r, self.row("disc two")], [self.row("disc one", movie=2)], [self.row("disc one", asked=False)],
                      [self.row("disc one", at="2026-12-24T11:00:00Z")], []):
            self.assertIsNone(T.blocklist_removal(b, other, "movieId"))


class RegretByEpisode(unittest.TestCase):
    def imp(self, s, e, title="x"):
        return {"sourceTitle": title, "episode": {"seasonNumber": s, "episodeNumber": e}}

    def test_only_an_import_of_the_same_episode_counts(self):
        for rel, s, e, want in (("Show.S02E03.1080p.WEB-G", 2, 3, True), ("Show.S02E03.1080p.WEB-G", 2, 4, False),
                                ("Show.S02E03.1080p.WEB-G", 5, 1, False), ("Show.S02.1080p.WEB-G", 2, 9, True),
                                ("Show.S02.1080p.WEB-G", 3, 1, False), ("Show.2026.10.01.1080p-G", 2, 3, False)):
            with self.subTest(rel=rel, s=s, e=e):
                self.assertIs(T.same_episode(rel, self.imp(s, e)), want)
        self.assertTrue(T.same_episode("Show.S02E03E04.1080p-G", {"sourceTitle": "Show.S02E04.720p-G"}))
        for rel, e, want in (("Show.S02E03-E05.1080p-G", 4, True), ("Show.S02E03-05.1080p-G", 4, True),
                             ("Show.S02E03-05.1080p-G", 6, False), ("Show.S02E03-720p-G", 4, False),
                             ("Show.S02E03-10bit-G", 4, False), ("Show.S02E03E05.1080p-G", 4, False)):
            with self.subTest(rel=rel, e=e):
                self.assertIs(T.same_episode(rel, self.imp(2, e)), want)

    def test_report(self):
        with tempfile.TemporaryDirectory() as tmp:
            m = T.Model(config_path=I.CONFIG, need_overlay=False)
            m.state_dir = tmp
            rows = [dict(self.imp(s, e, f"Show.S0{s}E0{e}.720p-G"), eventType="downloadFolderImported", seriesId=7,
                         date=F.utc(hours=1), data={"customFormatScore": "100"}) for s, e in ((2, 4), (2, 3))]
            rem = {"instance": "sonarr", "app": "sonarr", "release": "Show.S02E03.1080p.WEB-G", "seriesId": 7, "title": "Show",
                   "score": 900, "category": "stalled", "at": F.utc(hours=-1)}
            for hist, want in ((rows[:1], 0), (rows, 1)):
                arr = T.MemArr("sonarr", history=hist)
                with mock.patch.object(T, "connect", lambda *a, **k: {"sonarr": (arr, "sonarr", "4.0")}), \
                        mock.patch.object(T, "queue_clean_removals", lambda *a, **k: [rem]), \
                        redirect_stdout(io.StringIO()) as buf:
                    T.cmd_removal_regret(m, type("A", (), {"only": None})())
                self.assertIn(f"REMOVAL REGRET: {want} of 1", buf.getvalue())


class JournalTimeIsLocal(unittest.TestCase):
    """journals write local time without an offset; the arr's dates are UTC. removal-regret compares them only after
    journal_at_utc, in every zone (it compared the strings, so New York counted imports up to 5 h before a removal as
    "later" and Tokyo missed the ones 9 h after)"""

    def zone(self, tz):
        old = os.environ.get("TZ")
        os.environ["TZ"] = tz
        time.tzset()

        def back():
            if old is None:
                os.environ.pop("TZ", None)
            else:
                os.environ["TZ"] = old
            time.tzset()
        self.addCleanup(back)

    def test_local_stamps_read_as_utc(self):
        self.zone("America/New_York")
        self.assertEqual(T.journal_at_utc("2026-12-01T10:00:00.123456"), T.datetime.datetime(2026, 12, 1, 15, 0, 0, 123456))
        self.zone("Asia/Tokyo")
        self.assertEqual(T.journal_at_utc("2026-12-01T10:00:00"), T.datetime.datetime(2026, 12, 1, 1, 0, 0))
        self.assertEqual(T.journal_at_utc("2026-12-01T10:00:00Z"), T.datetime.datetime(2026, 12, 1, 10, 0, 0))
        self.assertEqual(T.journal_at_utc("2026-12-01T10:00:00+02:00"), T.datetime.datetime(2026, 12, 1, 8, 0, 0))
        self.assertIsNone(T.journal_at_utc(None))
        self.assertIsNone(T.journal_at_utc("nope"))


# ---------------------------------------------------------------- config, page, alert
class QueueConfig(unittest.TestCase):
    def test_qbit_block(self):
        c = RV.load(I.CONFIG)
        tmp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, tmp, True)
        p = os.path.join(tmp, "c.json")
        for good in ({}, {"url": "http://qb:8080", "user_env": "QU", "pass_env": "QP", "path_map": {"/data": "/x"}}):
            I.wjson(p, dict(c, qbit=good))
            T.Model(config_path=p, need_overlay=False)
        for bad in ({"password": "hunter2"}, {"path_map": ["/data"]}, "http://qb"):
            I.wjson(p, dict(c, qbit=bad))
            with self.assertRaises(T.Abort, msg=bad):
                T.Model(config_path=p, need_overlay=False)
        I.wjson(p, dict(c, queue_clean={"stall_min_days": -1}))
        with self.assertRaises(T.Abort):
            T.queue_clean_settings(T.Model(config_path=p, need_overlay=False))


class ServiceQueue(C.ServiceBase):
    def test_grab_loop_alert_and_page(self):
        svc = self.service(jobs={"queue-clean": {"every_hours": 0.5}})
        svc.runner.lines = {"queue-clean": ["GRAB LOOP NEW: 1 title(s) grabbed 3+ times without an import: Lemon (r)",
                                            "QUEUE CLEAN: 0 download(s) would be removed"]}
        svc.run_job("queue-clean")
        self.assertIn("Optimizearr: Grab loops", self.sent)
        rep = {"at": "x", "rows": [{"title": "<i>M</i>", "category": "stalled", "qb": {"state": "stalledDL"},
                                    "keep_in_client": "private torrent", "instance": "radarr", "act": True, "client": "qB"}],
               "grab_loops": [{"title": "Lemon", "instance": "r", "grabs": 5, "imported": 0, "releases": ["a"]}],
               "qbit": {"configured": True, "ok": False, "why": "refused"}, "tracker_errors": "junk"}
        page = S.render_queue(rep, "report only", "cmd")
        self.assertIn("Titles in a grab loop", page)
        self.assertIn("qBittorrent was not read", page)
        self.assertIn("Stalled: nothing is coming in</b>", page)
        self.assertIn("but stays in qB: private torrent", page)
        self.assertNotIn("<i>M</i>", page)


if __name__ == "__main__":
    unittest.main()
