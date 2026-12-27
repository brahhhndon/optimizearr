"""1.2.3: a healthy x265 file isn't mis-scored in a library that has no x265 ranks; the config check runs again after an
app was away; a library with no plain title gives its own reason"""
import contextlib, datetime, io, json, os, re, socket, sys, threading, unittest, urllib.error
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.dirname(HERE))
import _testenv  # noqa: E402,F401
import arrtool as T  # noqa: E402
import service as S  # noqa: E402
import test_container as C  # noqa: E402
import test_file_marker_gate as FM  # noqa: E402
import test_integration as I  # noqa: E402
import test_adversarial as RV  # noqa: E402

NO_RANKS = {"guards only": {"mode": "addon"}, "anime": {"mode": "addon", "pack": "anime"},
            "4K": {"mode": "addon", "pack": "uhd"}}


def file_(cfs=(), group="Silence", **kw):
    return dict({"id": 601, "seriesId": 3, "seasonNumber": 1, "size": 1.6e9, "releaseGroup": group,
                 "relativePath": "Season 01/a.mkv", "customFormats": [{"name": c} for c in cfs],
                 "mediaInfo": I.mi("x265", "EAC3", "0:50:00")}, **kw)


class NoRanks(RV.Base):
    def kind(self, app, kw):
        """the config's library as one with no x265 ranks -> its rank formats' names"""
        inst = self.model.c["instances"][app]
        for k in ("ladder", "tiers", "pack", "tier_names", "extra_names"):
            inst.pop(k, None)
        inst.update(kw)
        return set(T.Builder(self.model, app).build()["tier_cf"].values())

    def test_a_healthy_file_is_not_misscored(self):
        for what, kw in NO_RANKS.items():
            for app in ("radarr", "sonarr"):
                with self.subTest(what=what, app=app):
                    tiers = self.kind(app, kw)
                    self.assertEqual(tiers, set())
                    self.assertFalse(T.file_misscored(self.model, tiers, file_())[0])
                    # one that carries an x264 format still is
                    bad, _tier, hit = T.file_misscored(self.model, tiers, file_(["x264 Tier 1"]))
                    self.assertEqual((bad, hit), (True, {"x264 Tier 1"}))

    def test_a_managed_library_judges_as_before(self):
        tiers = set(T.Builder(self.model, "sonarr").build()["tier_cf"].values())
        self.assertIs(T.file_misscored(self.model, tiers, file_())[0], True)
        self.assertIs(T.file_misscored(self.model, tiers, file_(["x265 QxR"]))[0], False)
        self.assertIs(T.file_misscored(self.model, tiers, file_(["x265 QxR", "x264 Tier 1"]))[0], True)

    def ranks(self, app):
        b = T.Builder(self.model, app)
        return T.rank_formats(b, b.build())

    def test_only_a_group_the_librarys_own_ranks_name(self):
        """an own ladder names fewer groups than the full list, and taoe is a rank of both with other names"""
        with open(os.path.join(os.path.dirname(HERE), "config", "examples", "extra-libraries.json"), encoding="utf-8") as fh:
            doc = json.load(fh)
        own = (doc.get("instances") or doc)["sonarr-cartoons"]
        self.kind("sonarr", {k: v for k, v in own.items() if k in ("mode", "tiers", "scores")})
        ranks = self.ranks("sonarr")
        for group, bad in (("NAN0", False), ("SQS", False), ("dkore", False), ("TAoE", True), ("taoe", True),
                           ("Silence", True), ("Tigole", True)):
            self.assertIs(T.file_misscored(self.model, ranks, file_(group=group))[0], bad, group)
            self.assertIs(T.file_misscored(self.model, ranks, file_(["x264 Tier 1"], group))[0], True, group)
        # the audit's list, for To fix. (An own ladder isn't searched for missing or cutoff at all, ranked files or not)
        self.sonarr.files = [file_(group=g, id=601 + i) for i, g in enumerate(("NAN0", "TAoE", "dkore"))]
        self.assertEqual([r["group"] for r in T.misscored_files(self.model, "sonarr", self.sonarr, "sonarr")], ["TAoE"])

    def test_the_two_managed_ladders_differ_only_for_a_rank_they_lack(self):
        groups = {g for t in self.model.d["x265_tiers"].values() for g in t["names"]}
        self.assertGreater(len(groups), 80)
        for app, other in (("radarr", {"MeGusta"}), ("sonarr", set())):
            ranks, cf = self.ranks(app), sorted(self.ranks(app))[0]
            odd = set()
            for g in groups:
                for src in ("webdl", "bluray", "dvd", ""):
                    for cfs in ((), (cf,), ("x264 Tier 1",), (cf, "x264 Tier 1")):
                        f = file_(cfs, g, quality={"quality": {"source": src}})
                        if T.file_misscored(self.model, ranks, f) != T.file_misscored(self.model, set(ranks), f):
                            odd.add(g)
            self.assertEqual(odd, other, app)

    def test_the_searches_take_a_series_of_a_group_no_rank_here_names(self):
        self.sonarr.files = [file_(group="MeGusta")]
        for ladder, n in (("tv", 0), ("standard", 1)):              # only the tv ladder has MeGusta's rank
            self.model.c["instances"]["sonarr"]["ladder"] = ladder
            for lane in ("missing", "cutoff"):
                self.assertEqual(len(self.rows(lane)), n, (ladder, lane))

    def rows(self, lane):
        """the missing or cutoff search's rows for one series that holds a ranked x265 file and misses an episode"""
        ser = dict(self.sonarr.items[2], monitored=True)
        plain = self.sonarr.get
        rec = {"id": 9001, "seriesId": ser["id"], "seasonNumber": 1, "episodeNumber": 9, "monitored": True,
               "hasFile": False, "airDateUtc": "2020-01-01T00:00:00Z", "series": ser}

        def get(path):
            if path.startswith("/wanted/"):
                return {"totalRecords": 1, "records": [rec] if re.search(r"[?&]page=1(&|\Z)", path) else []}
            return plain(path)
        self.sonarr.get = get
        try:
            return T.wanted_targets(self.model, {"sonarr": (self.sonarr, "sonarr", "4")},
                                    {"skip_keep": False, "lanes": {lane: 50}, "release_grace_days": 0}, lane)
        finally:
            self.sonarr.get = plain

    def test_the_missing_and_cutoff_searches_take_the_series(self):
        self.sonarr.files = [file_()]
        for lane in ("missing", "cutoff"):
            self.assertEqual(self.rows(lane), [], "Managed: skipped until it is renamed, as before")
        for what, kw in NO_RANKS.items():
            self.kind("sonarr", kw)
            for lane in ("missing", "cutoff"):
                with self.subTest(what=what, lane=lane):
                    self.assertEqual([r["id"] for r in self.rows(lane)], [self.sonarr.items[2]["id"]])


DOWN = ["12 parser checks, 1 failures, 0 inconclusive", "  FAIL  radarr: configured but not reachable",
        "VERIFY FAILED - the sweep is locked. Why: radarr: configured but not reachable"]
SCORED = ["12 parser checks, 2 failures, 0 inconclusive", "  FAIL  radarr: configured but not reachable",
          "  FAIL  sonarr: Some.Title.S01E01.1080p.WEB-DL.x265-X",
          "VERIFY FAILED - the sweep is locked. Why: sonarr: Some.Title.S01E01.1080p.WEB-DL.x265-X (and 1 more)"]


class EveryPlaceAsks(RV.Base):
    """a series with a healthy MeGusta file and an x264 one, in each other place that asks whether a file is mis-scored:
    held on the tv ladder, which has MeGusta's rank, and let through on the standard one, which has not"""

    def setUp(self):
        super().setUp()
        q = {"quality": {"id": 3, "name": "WEBDL-1080p", "source": "web", "resolution": 1080}}
        self.ser = self.sonarr.items[2]
        self.ser.update(monitored=True, seasons=[{"seasonNumber": 1, "monitored": True}])
        self.file = file_(group="MeGusta", quality=q)
        self.sonarr.files = [self.file, file_(group="NTb", id=602, quality=q, mediaInfo=I.mi("x264", "EAC3", "0:50:00"))]
        self.sw = {"skip_keep": False, "lanes": {}, "release_grace_days": 0}
        plain = self.sonarr.get

        def get(path):
            if path.startswith("/history/since"):
                return [{"id": 1, "eventType": "downloadFolderImported", "episodeId": 5, "seriesId": self.ser["id"],
                         "date": "2026-12-01T00:00:00Z", "data": {}}]
            if path.startswith(("/blocklist", "/history")):
                return {"records": [], "totalRecords": 0}
            if path.startswith("/episode/5"):
                return {"episodeFileId": 601, "seriesId": self.ser["id"]}
            return dict(self.file) if path.startswith("/episodefile/601") else plain(path)
        self.sonarr.get = get

    def on(self, ladder, ask):
        self.model.c["instances"]["sonarr"]["ladder"] = ladder
        with contextlib.redirect_stdout(io.StringIO()):
            return ask()

    def both(self, ask):
        return self.on("tv", ask), self.on("standard", ask)

    def test_the_repair_after_an_import(self):
        self.assertEqual(self.both(lambda: T.repair_recent_imports(
            self.model, {"sonarr": (self.sonarr, "sonarr", "4")}, "2026-11-01T00:00:00Z", False, None,
            log=lambda *_: None)), (1, 0))

    def test_the_setup_preview(self):
        pairs = [(self.ser, dict(self.file, sceneName="", path="/x/a.mkv"))]
        self.assertEqual(self.both(lambda: T.setup_preview_counts(self.model, "sonarr", "sonarr", pairs)["name_costs"]),
                         (1, 0))

    def test_the_upgrade_search(self):
        def ask():
            ctx = T.sweep_context(self.model, "sonarr", self.sonarr, "sonarr", self.sw, items=[self.ser])
            rows, unsafe = T.item_targets(self.model, "sonarr", self.sonarr, "sonarr", self.ser, ctx, notes=[])
            return len(rows), bool(unsafe)
        self.assertEqual(self.both(ask), ((0, True), (1, False)))

    def test_the_fix_searches(self):
        def ask():
            notes = []
            T._fix_library(self.model, "sonarr", self.sonarr, "sonarr", self.sw, {}, ["language"], {}, {}, 0, None, notes)
            return any("still score as unknown" in str(x) for x in notes)
        self.assertEqual(self.both(ask), (True, False))


class CheckAgain(C.ServiceBase):
    def run_(self, svc, lines, rc=1, job="verify"):
        svc.recheck_due.clear()
        self.runner.lines, self.runner.rcs = {job: lines}, {job: rc}
        svc.run_job(job)
        due = svc.recheck_due.get("verify")
        return None if due is None else (due - self.clock()).total_seconds() / 60

    def fleet(self, svc, unreachable):
        os.makedirs(svc.state_dir, exist_ok=True)
        I.wjson(os.path.join(svc.state_dir, "fleet.json"), {"at": S.iso(self.clock()), "rows": [], "unreachable": unreachable})
        return self.run_(svc, ["FLEET: 2 libraries"], 0, "fleet")

    def test_it_waits_longer_each_time_and_stops(self):
        svc = self.service(jobs={})
        self.assertEqual([self.run_(svc, DOWN) for _ in range(6)], [10, 20, 40, 80, None, None])
        self.assertIsNone(self.run_(svc, ["VERIFY PASSED"], 0))
        self.assertNotIn("away", svc.jobs["verify"])
        self.assertEqual(self.run_(svc, DOWN), 10)

    def test_the_search_goes_on_once_the_app_is_back(self):
        svc = self.service(jobs={})
        self.run_(svc, DOWN)
        self.assertTrue(svc.sweep["blocked"])
        self.runner.lines, self.runner.rcs = {"verify": ["VERIFY PASSED"]}, {}
        self.clock.advance(minutes=11)
        with svc.lock:
            svc._recheck_tick(self.clock())
        self.assertIn("verify", svc.queue)
        svc.queue.remove("verify")
        svc.run_job("verify")
        self.assertIsNone(svc.sweep["blocked"])

    def test_other_failures_wait_for_their_schedule(self):
        svc = self.service(jobs={})
        for lines, rc in ((SCORED, 1), (["TIMED OUT: verify ran past its 60-minute limit and was stopped"], 124),
                          (["KeyError: 'x'"], 1)):
            self.assertIsNone(self.run_(svc, lines, rc), lines)

    def test_no_answer_at_all(self):
        svc = self.service(jobs={})
        none = "no library answered, so nothing was checked"
        self.assertEqual(self.run_(svc, ["  FAIL  " + none, "VERIFY FAILED - the sweep is locked. Why: " + none]), 10)

    def test_the_apps_check_finds_it_back(self):
        svc = self.service(jobs={"fleet": {"every_hours": 6}})
        for _ in range(5):
            self.run_(svc, DOWN)
        self.assertIsNone(self.fleet(svc, ["radarr"]))
        self.assertEqual(self.fleet(svc, ["sonarr"]), 0)             # another one is down: radarr is back
        self.run_(svc, SCORED)
        self.assertIsNone(self.fleet(svc, []))                       # it failed for something else
        self.run_(svc, ["VERIFY PASSED"], 0)
        self.assertIsNone(self.fleet(svc, []))

    def test_the_check_after_an_apply_too(self):
        svc = self.service(jobs={})
        svc._record_verify(self.clock(), 1, DOWN, 3)
        self.assertEqual(svc.recheck_due["verify"] - self.clock(), datetime.timedelta(minutes=10))
        svc._record_verify(self.clock(), 0, ["VERIFY PASSED"], 3)
        self.assertNotIn("away", svc.jobs["verify"])


    def test_a_record_is_whole_before_other_threads_see_it(self):
        """save() walks self.jobs from the page's threads: a record that gains a key meanwhile stops it"""
        svc, seen = self.service(jobs={}), []

        class Jobs(dict):
            def __setitem__(self, k, v):
                seen.append((v, set(v)))
                super().__setitem__(k, v)
        svc.jobs = Jobs(svc.jobs)
        self.run_(svc, DOWN)
        self.assertIn("away", seen[0][1])
        svc.jobs.pop("verify")                       # else the run before's keys hide one that comes late
        seen.clear()
        svc._record_verify(self.clock(), 1, DOWN, 3)
        self.assertEqual([set(v) for v, _keys in seen], [keys for _v, keys in seen])
        self.assertTrue(svc.jobs["verify"]["away"] and svc.jobs["verify"]["down"])


class AwayInTheMiddle(FM.Base):
    """verify itself, with an app that answers the start of the check and then stops"""

    def verify(self, wrong):
        real = type(self.mem).get.__get__(self.mem)

        def get(path):
            if path.startswith("/parse"):
                raise wrong
            return real(path)
        with mock.patch.object(self.mem, "get", side_effect=get):
            return self.run_cmd(T.cmd_verify)

    def hung_up(self):
        """what the real client raises when the app takes the connection and closes it without a word"""
        srv = socket.create_server(("127.0.0.1", 0))
        self.addCleanup(srv.close)
        threading.Thread(target=lambda: srv.accept()[0].close(), daemon=True).start()
        with self.assertRaises(Exception) as cm:
            T.Client(f"http://127.0.0.1:{srv.getsockname()[1]}", "k", "radarr", "radarr", True, retry_waits=[],
                     timeout=5).get("/parse?title=x")
        return cm.exception

    def test_it_ends_as_a_library_that_is_away_and_is_checked_again(self):
        for _ in range(2):                              # both rounds of the marker: the library is in step
            self.round_one()
        self.assertEqual(self.run_cmd(T.cmd_verify)[0], 0)
        passed = os.path.join(self.model.state_dir, "verified.json")
        for wrong in (self.hung_up(), urllib.error.URLError(ConnectionRefusedError(61, "Connection refused")),
                      TimeoutError("timed out"), RuntimeError("GET /parse: HTTP 502 <html>Bad gateway</html>")):
            I.wjson(passed, {})
            rc, out = self.verify(wrong)
            lines = out.splitlines()
            self.assertEqual(rc, 1, out)
            self.assertEqual(lines[-1], "VERIFY FAILED - the sweep is locked. Why: radarr: configured but not reachable")
            self.assertIn("radarr stopped answering in the middle of the check", out)
            self.assertEqual(S.verify_away(rc, lines), ["radarr"], wrong)
            self.assertFalse(os.path.exists(passed), "the search is locked")

    def test_a_fault_of_our_own_is_still_a_crash(self):
        for wrong in (KeyError("x"), OSError(28, "No space left on device"), RuntimeError("GET /parse: HTTP 500 boom")):
            with self.assertRaises(type(wrong)):
                self.verify(wrong)

    def test_a_fault_found_before_it_went_away_is_not_lost(self):
        def run(_model, _args, fails, at):
            at.append("radarr")
            fails.append("radarr: Some.Movie.2020-GRP")
            raise ConnectionResetError("reset")
        with mock.patch.object(T, "verify_run", run):
            rc, out = self.run_cmd(T.cmd_verify)
        self.assertIn("  FAIL  radarr: Some.Movie.2020-GRP\n  FAIL  radarr: configured but not reachable\n", out)
        self.assertIsNone(S.verify_away(rc, out.splitlines()))


class NoPlainTitle(unittest.TestCase):
    """the check itself, with a library whose titles are all numbers: tests/test_sweep_paging_budget.py"""
    WHY = ("radarr: no plain library title to test with (30 movie in the library). verify asks Radarr/Sonarr's own parser "
           "about release names")
    LAST = "VERIFY FAILED - the sweep is locked. Why: " + WHY

    def test_status_gives_the_reason_and_what_to_do(self):
        want = "radarr: no movie has a plain title to test with"
        self.assertEqual(S.verify_reason(["  ??    " + self.WHY, self.LAST], self.LAST), want)
        self.assertEqual(S.verify_reason([], self.LAST), want)
        for msg in (f"Config check failed: {want}. The upgrade search waits until it passes.",
                    f"Config check failed: {self.LAST}. The upgrade search stays stopped."):
            ew = S.problem_words("verify failed", msg)
            self.assertIn(want, ew.said)
            self.assertIn("Add one to that library", ew.fix)
            self.assertNotIn("was edited", ew.fix)

    def test_with_a_wrong_score_both_are_said(self):
        said = S.verify_reason(["  FAIL  sonarr: Some.Title.S01E01.x265-X", "  ??    " + self.WHY], "VERIFY FAILED")
        self.assertIn("radarr: no movie has a plain title to test with", said)
        self.assertIn("sonarr: 1 test release didn't score as expected", said)
        fix = S.problem_words("verify failed", f"Config check failed: {said}. The upgrade search waits until it passes.").fix
        self.assertIn("was edited", fix)
        self.assertIn("Add one to that library", fix)

    def test_the_log_page_too(self):
        h = S.log_what_to_do("verify", ["  ??    " + self.WHY, self.LAST])
        self.assertIn("Add one to that library", h)
        self.assertNotIn("was edited", h)
        self.assertIn("was edited", S.log_what_to_do("verify", ["  FAIL  radarr: Some.Title.2020.x265-X", self.LAST]))


if __name__ == "__main__":
    unittest.main()
