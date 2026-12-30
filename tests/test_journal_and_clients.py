"""Journals keep only what changed, side clients read their answers, network errors are journaled: the monitor
journal, SABnzbd/qBittorrent/rTorrent answers, queue-clean and sweep state kept across a failure"""
import io, json, os, shutil, sys, tempfile, unittest, urllib.error
from contextlib import redirect_stdout
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
sys.path.insert(0, HERE)
import _testenv  # noqa: E402,F401  each test starts clean (tests/_testenv.py)
import arrtool as T  # noqa: E402
import test_adversarial as RV  # noqa: E402
import test_dl_clients as DL  # noqa: E402
import test_features as FT  # noqa: E402


def tmpdir(tc):
    d = tempfile.mkdtemp()
    tc.addCleanup(shutil.rmtree, d, True)
    return d


def rows(path):
    with open(path) as fh:
        return [json.loads(x) for x in fh]


class MonitorJournal(unittest.TestCase):
    """docs/write-gates.md: a journal keeps ids, names, fields and before/after, never a full record"""

    class Arr(T.Client):
        def __init__(self, rec):
            super().__init__("http://arr/api/v3", "k" * 32, "sonarr", "tv", False, retry_waits=[])
            self.rec = rec

        def _send(self, method, path, data, drop=()):
            if method == "GET":
                return json.loads(json.dumps(self.rec))
            self.rec = json.loads(data)
            return self.rec

    def test_a_monitor_change_journals_only_the_flags(self):
        rec = {"id": 7, "title": "Show", "monitored": True, "path": "/tv/Show", "overview": "x" * 500,
               "images": [{"url": "/poster.jpg"}], "tags": [3], "qualityProfileId": 4,
               "seasons": [{"seasonNumber": 1, "monitored": True, "statistics": {"sizeOnDisk": 1}},
                           {"seasonNumber": 2, "monitored": True}]}
        cli = self.Arr(rec)
        jp = os.path.join(tmpdir(self), "actions.jsonl")
        cli.journal = T._ActJournal(jp, "Unmonitor: Show season 2")
        T.set_monitored(cli, "sonarr", 7, False, 2, "tv", "Show")
        self.assertFalse(cli.rec["seasons"][1]["monitored"])               # the arr got the whole record
        self.assertEqual(cli.rec["overview"], "x" * 500)
        got = rows(jp)
        self.assertEqual([r["phase"] for r in got], ["attempt", "ok"])
        self.assertEqual(got[0]["body"], {"id": 7, "monitored": True, "seasons": [
            {"seasonNumber": 1, "monitored": True}, {"seasonNumber": 2, "monitored": False}]})
        text = _testenv.read(jp)
        for leak in ("overview", "/tv/Show", "poster", "qualityProfileId", "statistics"):
            self.assertNotIn(leak, text)

    def test_other_bodies_are_kept(self):
        self.assertEqual(T._act_journal_body("POST", "/command", {"name": "MoviesSearch", "movieIds": [1]}),
                         {"name": "MoviesSearch", "movieIds": [1]})
        self.assertEqual(T._act_journal_body("PUT", "/movie/editor", {"movieIds": [1]}), {"movieIds": [1]})


class QbitWebPageIsNotAnAnswer(unittest.TestCase):
    """a login page or a Cloudflare check that answers 200 must raise, never pass for data or a version"""
    PAGE = b"<!DOCTYPE html><html><head><title>Just a moment...</title></head><body>login</body></html>"

    def qb(self, body):
        return T.QbitClient("http://qb:8080", api_key="k" * 20, opener=DL.FakeOpener(lambda req: DL.FakeResp(body)))

    def test_html_on_a_json_path_raises(self):
        for path in ("torrents/info", "transfer/info", "sync/maindata"):
            with self.assertRaises(T.QbitError) as e:
                self.qb(self.PAGE).get(path)
            self.assertIn("web page", str(e.exception))
        with self.assertRaises(T.QbitError):
            self.qb(b"Forbidden").get("torrents/info")
        self.assertEqual(self.qb(b' [{"hash": "a"}]').get("torrents/info"), [{"hash": "a"}])

    def test_version_is_plain_text_but_not_a_page(self):
        self.assertEqual(self.qb(b"v5.1.2\n").get("app/version"), "v5.1.2")
        self.assertEqual(self.qb(b"2.11.4").get("app/webapiVersion"), "2.11.4")
        for body in (self.PAGE, b"", b"line one\nline two"):
            with self.assertRaises(T.QbitError):
                self.qb(body).get("app/version")

    def test_preferences_on_a_page_raises_not_attribute_error(self):
        with self.assertRaises(T.QbitError):
            self.qb(self.PAGE).share_limits()


class QbitLoginCookies(unittest.TestCase):
    def login_with(self, *cookies):
        def handler(req):
            r = DL.FakeResp(b"Ok.")
            for c in cookies:
                r.headers["Set-Cookie"] = c                 # a Message keeps every header of the same name
            return r
        qb = T.QbitClient("http://qb:8080", user="u", password="p", opener=DL.FakeOpener(handler))
        qb.login()
        return qb.sid

    def test_the_sid_is_found_behind_a_proxys_cookie(self):
        self.assertEqual(self.login_with("proxy_session=abc; Path=/", "SID=s3cretSID; HttpOnly"), "s3cretSID")
        self.assertEqual(self.login_with("SID=only1; HttpOnly"), "only1")

    def test_a_cookie_that_only_ends_in_sid_is_not_the_session(self):
        with self.assertRaises(T.QbitError):
            self.login_with("XSID=nope; Path=/")

    def qb52(self, body, status, *cookies):
        """qBittorrent >= 5.2: the cookie is QBT_SID_<port>, a good login can be a 204 with no body"""
        def handler(req):
            if req.full_url.endswith("auth/login"):
                r = DL.FakeResp(body)
                r.status = status
                for c in cookies:
                    r.headers["Set-Cookie"] = c
                return r
            handler.cookie = req.get_header("Cookie")
            return DL.FakeResp([])
        qb = T.QbitClient("http://qb:8080", user="u", password="p", opener=DL.FakeOpener(handler))
        return qb, handler

    def test_qbit_5_2_login_with_a_port_named_cookie_and_a_204(self):
        qb, h = self.qb52(b"", 204, "QBT_SID_8080=n3wSess10n; HttpOnly; SameSite=Strict")
        qb.login()
        self.assertEqual((qb.sid_name, qb.sid), ("QBT_SID_8080", "n3wSess10n"))
        qb._get_json("torrents/info")
        self.assertEqual(h.cookie, "QBT_SID_8080=n3wSess10n")         # sent back under its own name
        self.assertNotIn("n3wSess10n", T.redact("x n3wSess10n y"))    # registered as a secret

    def test_qbit_5_2_ok_body_with_the_new_cookie(self):
        qb, _ = self.qb52(b"Ok.", 200, "QBT_SID_443=abcdefgh1; HttpOnly")
        qb.login()
        self.assertEqual(qb.sid_name, "QBT_SID_443")

    def test_wrong_password_and_missing_cookie_still_fail(self):
        qb, _ = self.qb52(b"Fails.", 200, "QBT_SID_8080=zzzzzzzz")
        with self.assertRaisesRegex(T.QbitError, "wrong user or password"):
            qb.login()
        qb, _ = self.qb52(b"", 204)
        with self.assertRaisesRegex(T.QbitError, "without a session cookie"):
            qb.login()
        qb, _ = self.qb52(b"", 204, "XQBT_SID_8080=nope")
        with self.assertRaises(T.QbitError):
            qb.login()

    def test_the_write_client_keeps_the_cookie_name(self):
        qb, _ = self.qb52(b"", 204, "QBT_SID_8080=n3wSess10n")
        qb.login()
        w = T.QbitWriter(qb, journal=None, cap=1)
        self.assertEqual((w.sid_name, w.sid), ("QBT_SID_8080", "n3wSess10n"))

    def test_the_new_cookie_is_redacted_by_pattern(self):
        self.assertEqual(T.redact("Cookie: QBT_SID_8080=Zx9kQ2abc; path=/"), "Cookie: QBT_SID_8080=[redacted]; path=/")


class RtorrentScgiPort(unittest.TestCase):
    def test_an_scgi_url_without_a_port_is_refused_before_connecting(self):
        for url in ("scgi://rtorrent", "scgi://rtorrent:99999", "scgi://rtorrent:x"):
            cli = T.RTorrentClient(url)
            with mock.patch("socket.create_connection") as conn, self.assertRaisesRegex(T.TorrentClientError,
                                                                                        "needs a host and a port"):
                cli._scgi_post(b"<x/>")
            conn.assert_not_called()


class LidarrQueueCountsAsTracked(unittest.TestCase):
    """qBittorrent's Remove... and the obsolete tag must not treat a torrent Lidarr still has queued as untracked"""

    class Q:
        def __init__(self, ids):
            self.ids = ids

        def get(self, path):
            return [] if path == "/health" else {"startTime": "2020-01-01T00:00:00Z"}

    def model(self):
        m = mock.Mock()
        m.c = {"instances": {}}
        return m

    def test_lidarr_queue_is_read_and_an_unreachable_lidarr_fails_closed(self):
        lid = (self.Q(["LIDARRHASH"]), "lidarr", "2.0")

        def qread(cli, app):
            return {"records": [{"downloadId": x} for x in cli.ids], "totalRecords": len(cli.ids)}
        with mock.patch.object(T, "queue_read", qread):
            with mock.patch.object(T, "connect_lidarr", lambda model, only=None, missed=None, every=False: {"lidarr": lid}):
                self.assertEqual(T.arr_queue_ids({}, self.model()), {"lidarrhash"})

            def unreachable(model, only=None, missed=None, every=False):
                missed.append("lidarr")
                return {}
            with mock.patch.object(T, "connect_lidarr", unreachable):
                self.assertIsNone(T.arr_queue_ids({}, self.model()))


class OverlayShape(unittest.TestCase):
    def test_an_overlay_that_is_not_an_object_stops(self):
        d = tmpdir(self)
        p = os.path.join(d, "overlay.json")
        for bad in ("[]", "null", '"x"', '{"instances": []}', '{"instances": {"radarr": ["Keep"]}}'):
            with open(p, "w") as fh:
                fh.write(bad)
            with self.assertRaisesRegex(T.Abort, "STOP: overlay", msg=bad):
                T.load_overlay(p)
        with open(p, "w") as fh:
            fh.write('{"schema": 1}')
        self.assertEqual(T.load_overlay(p)["instances"], {})
        with open(p, "w") as fh:
            fh.write('{"instances": {"_note": "x", "radarr": {"Keep": []}}}')
        self.assertIn("radarr", T.load_overlay(p)["instances"])


class FixGateShape(unittest.TestCase):
    def test_a_field_fix_path_must_end_in_its_id(self):
        cli = T.Client("http://arr/api/v3", "k" * 32, "radarr", "radarr", False, retry_waits=[])
        cli.safe_actions = True
        rec = {"id": 1, "name": "q", "enable": False}
        cli.get = lambda p: dict(rec)
        for path, ok in (("/downloadclient/1", True), ("/downloadclient/1\n", False)):
            cli.fix_writes = [{"kind": "field", "method": "PUT", "path": path, "read": "/downloadclient/1",
                               "field": "enable", "value": True}]
            self.assertEqual(cli._fix_write("PUT", path, dict(rec, enable=True)), ok, path)


class QueueCleanNoAnswer(RV.Base):
    """a removal with no answer is journaled 'unknown' and stops that library's removals; a library that can't be
    read keeps every strike counted so far"""

    def setUp(self):
        super().setUp()
        self.model.c["queue_clean"] = {"min_hours": 0}
        T.write_json_atomic(T.state_path(self.model, "verified.json"), {
            "desired_hash": T.desired_hash(self.model), "instances": sorted(self.model.c["instances"])})

    def journal_rows(self):
        jdir = os.path.join(self.model.state_dir, "journals")
        out = []
        for f in sorted(os.listdir(jdir)):
            if f.startswith("queue-clean-"):
                out += rows(os.path.join(jdir, f))
        return out

    def test_a_removal_without_an_answer_is_unknown_and_the_rest_wait(self):
        self.radarr.queue = [FT.blocked(1, "Caution: Found executable file with extension: '.exe'"),
                             FT.blocked(2, "Caution: Found executable file with extension: '.exe'")]
        calls = []

        def no_answer(path):
            calls.append(path)
            raise urllib.error.URLError(ConnectionResetError("reset"))
        with mock.patch.object(self.radarr, "delete", no_answer):
            rc, out = self.run_cmd(T.cmd_queue_clean, apply=True)
        self.assertEqual(len(calls), 1, out)                          # the second one isn't sent
        self.assertIn("may or may not have been removed", out)
        self.assertEqual([r["phase"] for r in self.journal_rows()], ["attempt", "unknown"])

    def test_strikes_are_kept_when_a_library_cant_be_read(self):
        sp = T.state_path(self.model, "queue-strikes.json")
        T.write_json_atomic(sp, {"sonarr:OLD:stalled": {"first": 1.0, "count": 2, "seen": 1.0}})
        self.radarr.queue = [FT.qrec(3, "Movie.2020.1080p.BluRay.x264-GRP", status="warning",
                                     errorMessage="The download is stalled with no connections"), FT.moving(4)]
        real = T.queue_clean

        def second_fails(model, n, cli, app, *a, **k):
            if n != "radarr":
                raise urllib.error.URLError(TimeoutError("timed out"))
            return real(model, n, cli, app, *a, **k)
        with mock.patch.object(T, "queue_clean", second_fails), self.assertRaises(urllib.error.URLError):
            self.run_cmd(T.cmd_queue_clean, apply=False)
        with open(sp) as fh:
            got = json.load(fh)
        self.assertIn("sonarr:OLD:stalled", got)                       # not reached this run: kept
        self.assertTrue(any(k.startswith("radarr:") and v["count"] == 1 for k, v in got.items()), got)


class SweepState(RV.Base):
    """the sweep keeps what it sent across a crash, re-checks verify (and its libraries) each batch, and counts the
    daily cap per search"""

    def setUp(self):
        super().setUp()
        import test_sweep_and_apply as SA
        SA.SweepLock.applied(self)
        self.sonarr.naming = dict({"id": 1}, **T.naming_target(self.model, "sonarr", {}))
        self.vpath = os.path.join(self.model.state_dir, "verified.json")
        self.sent = []

    verified = property(lambda self: os.path.join(self.model.state_dir, "verified.json"))

    def fake_search(self, model, cli, app, r, near):
        self.sent.append(r)
        return "searched", None, True

    def sweep(self, **kw):
        return self.run_cmd(T.cmd_sweep, apply=True, batch=None, pause=None, max_batches=1, preview=None,
                            probe=None, **kw)

    def state(self):
        p = os.path.join(self.model.state_dir, "sweep-state.json")
        if not os.path.exists(p):
            return {}
        with open(p) as fh:
            return {k: v for k, v in json.load(fh).items() if not k.startswith("_")}

    def test_searches_sent_before_a_crash_are_kept(self):
        def once_then_crash(model, cli, app, r, near):
            if self.sent:
                raise KeyboardInterrupt()
            return self.fake_search(model, cli, app, r, near)
        with mock.patch.object(T, "search_target", once_then_crash), self.assertRaises(KeyboardInterrupt):
            self.sweep()
        self.assertEqual(len(self.sent), 1)
        self.assertIn(T.target_key(self.sent[0]), self.state())

    def test_daily_cap_is_checked_before_each_search(self):
        self.model.c["sweep"]["max_searches_per_day"] = 1
        with open(self.vpath) as fh:
            v = json.load(fh)
        T.write_json_atomic(self.vpath, dict(v, desired_hash=T.desired_hash(self.model)))
        with mock.patch.object(T, "search_target", self.fake_search):
            rc, out = self.sweep()
        self.assertEqual(len(self.sent), 1, out)
        self.assertIn("limit 1", out)

    def run_after_start(self, change):
        """the sweep has passed its first verify check; then verified.json changes under it"""
        real = T.prune_sweep_history

        def then_change(model):
            real(model)
            change()
        with mock.patch.object(T, "search_target", self.fake_search), \
                mock.patch.object(T, "prune_sweep_history", then_change):
            return self.sweep()

    def test_a_verify_that_no_longer_covers_a_library_stops_the_sweep(self):
        with open(self.vpath) as fh:
            v = json.load(fh)
        rc, out = self.run_after_start(lambda: T.write_json_atomic(self.vpath, dict(v, instances=["nothing"])))
        self.assertEqual(self.sent, [], out)
        self.assertIn("no longer covers", out)

    def test_an_unreadable_verified_file_stops_the_sweep(self):
        def garble():
            with open(self.vpath, "w") as fh:
                fh.write("{not json")
        rc, out = self.run_after_start(garble)
        self.assertEqual(self.sent, [], out)
        self.assertIn("verified state is gone", out)

    def other_settings(self):
        """the config check passed, but for other settings than today's"""
        with open(self.vpath) as fh:
            v = json.load(fh)
        T.write_json_atomic(self.vpath, dict(v, desired_hash="0" * 64))

    def test_a_check_that_passed_for_other_settings_stops_the_sweep_at_the_start(self):
        """1.3.0 (I8-2)"""
        self.other_settings()
        with mock.patch.object(T, "search_target", self.fake_search), self.assertRaises(T.Abort) as e:
            self.sweep()
        self.assertEqual(self.sent, [])
        self.assertIn("verify passed for a different", str(e.exception))

    def test_a_check_that_passed_for_other_settings_stops_a_running_sweep(self):
        """1.3.0 (I8-2): before each batch"""
        rc, out = self.run_after_start(self.other_settings)
        self.assertEqual(self.sent, [], out)
        self.assertIn("verified state is gone or changed", out)


if __name__ == "__main__":
    unittest.main()
