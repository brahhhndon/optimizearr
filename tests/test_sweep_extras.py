"""Build 5, the upgrade search's extras and two neighbors: sweep.max_searches_per_hour, Sonarr's season search for
the cutoff lane, the retry window after release, tag excludes per lane, Skip the whole series, Unpackerr's state for
queue-clean, the cross-seed doctor check and its one write (the trigger after an upgrade), and Prowlarr's sync drift
on the Indexers page. Offline: fake arrs, a fake cross-seed, no network. Run: python3 -m unittest discover -s tests"""
import json, os, shutil, sys, tempfile, time, unittest
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.dirname(HERE))
import _testenv  # noqa: E402,F401  each test starts clean (tests/_testenv.py)
import arrtool as T  # noqa: E402
import service as S  # noqa: E402

H1 = "0123456789abcdef0123456789abcdef01234567"
H2 = "89abcdef0123456789abcdef0123456789abcdef"


def tmpdir(tc):
    d = tempfile.mkdtemp()
    tc.addCleanup(shutil.rmtree, d, True)
    return d


class FakeModel:
    def __init__(self, d, c=None):
        self.state_dir = d
        self.c = c or {}
        self.config_path = os.path.join(d, "instances.json")
        with open(self.config_path, "w") as fh:
            json.dump(self.c, fh)

    def tool_info(self):
        return {"data_sha": "x"}


class Posts:
    def __init__(self):
        self.sent = []

    def post(self, path, body):
        self.sent.append((path, body))


# ---------------------------------------------------------------- the hourly cap
class HourlyCap(unittest.TestCase):
    def test_counts_the_last_hour_only(self):
        now = time.time()
        st = {"a:1:": now - 60, "a:2:": now - 1800, "a:3:": now - 4000, "_repair_since": now}
        self.assertEqual(T.searches_last_hour(st, now), 2)
        self.assertEqual(T.searches_today(st, now), 3)

    def test_guard_waits_at_the_cap(self):
        now = time.time()
        st = {f"a:{i}:": now - 10 for i in range(5)}
        why = T.sweep_guards(None, {}, {"max_searches_per_hour": 5}, st)
        self.assertIn("5 searches in the last hour (limit 5", why)

    def test_config_check(self):
        for bad in (-1, 1.5, "20", True, T.SWEEP_HOURLY_MAX + 1):
            with self.assertRaises(T.Abort):
                T.sweep_extras_check({"sweep": {"max_searches_per_hour": bad}})
        T.sweep_extras_check({"sweep": {"max_searches_per_hour": 20, "cutoff_season_search": True}})
        self.assertIn("max_searches_per_hour", T.KNOWN_SWEEP_KEYS)


# ---------------------------------------------------------------- season search for the cutoff lane
class SeasonSearch(unittest.TestCase):
    def test_marked_rows_send_one_season_search(self):
        cli = Posts()
        r = {"lane": "cutoff", "id": 7, "season": 2, "episodes": [11], "season_search": True}
        T.search_target(type("M", (), {"dec": {}})(), cli, "sonarr", r, {})
        self.assertEqual(cli.sent, [("/command", {"name": "SeasonSearch", "seriesId": 7, "seasonNumber": 2})])

    def test_default_keeps_episode_search_for_one_or_two(self):
        cli = Posts()
        r = {"lane": "cutoff", "id": 7, "season": 2, "episodes": [11, 12]}
        T.search_target(type("M", (), {"dec": {}})(), cli, "sonarr", r, {})
        self.assertEqual(cli.sent, [("/command", {"name": "EpisodeSearch", "episodeIds": [11, 12]})])

    def test_the_protected_library_gate_takes_the_season_shape(self):
        c = T.Client.__new__(T.Client)
        c.app, c.sweep_search = "sonarr", True
        self.assertTrue(c._sweep_search_write("POST", "/command",
                                              {"name": "SeasonSearch", "seriesId": 7, "seasonNumber": 2}))

    def test_config_check(self):
        with self.assertRaises(T.Abort):
            T.sweep_extras_check({"sweep": {"cutoff_season_search": "yes"}})


# ---------------------------------------------------------------- the retry window after release
class RecentRetry(unittest.TestCase):
    SW = {"recheck_days": 30, "recent_release_retry": {"hours": 24, "every_hours": 2, "max_per_day": 2}}

    def row(self, released, lane="missing"):
        return {"instance": "radarr", "app": "radarr", "id": 5, "season": "", "lane": lane, "released": released}

    def test_due_inside_the_window_after_every_hours(self):
        now = time.time()
        r = self.row(now - 5 * 3600)
        self.assertEqual(T.plan_skip(r, {}, {"radarr:5:": now - 3 * 3600}, None, set(), self.SW, now), "")
        self.assertEqual(r["hot"], r["released"] + 24 * 3600)
        r2 = self.row(now - 5 * 3600)
        self.assertIn("searched in the last 30 days",
                      T.plan_skip(r2, {}, {"radarr:5:": now - 3600}, None, set(), self.SW, now))   # too soon
        r3 = self.row(now - 30 * 3600)
        self.assertIn("searched in the last", T.plan_skip(r3, {}, {"radarr:5:": now - 3 * 3600}, None, set(),
                                                          self.SW, now))                          # window over
        r4 = self.row(now - 5 * 3600, lane="cutoff")
        self.assertIn("searched in the last", T.plan_skip(r4, {}, {"radarr:5:": now - 3 * 3600}, None, set(),
                                                          self.SW, now))                          # missing only

    def test_off_unless_set_and_capped_per_day(self):
        now = time.time()
        r = self.row(now - 3600 * 5)
        self.assertIn("searched in the last", T.plan_skip(r, {}, {"radarr:5:": now - 3 * 3600}, None, set(),
                                                          {"recheck_days": 30}, now))
        meta = {"x:1:": {"hot_last": now - 100}, "x:2:": {"hot_last": now - 200}}
        self.assertIn("retries", T.plan_skip(self.row(now - 5 * 3600), meta, {"radarr:5:": now - 3 * 3600}, None,
                                             set(), self.SW, now))

    def test_an_empty_search_in_the_window_adds_no_snooze(self):
        now, d = time.time(), tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, d, True)
        model = FakeModel(d)
        for hot in (3600, -3600):               # also when the window has passed since: the search was in it
            meta = {"radarr:5:": {"pending": now - 7200, "hot_until": now + hot, "streak": 2}}
            _testenv.result_row(model, "radarr:5:", now - 7200, "nothing")
            T.settle_snoozes(model, meta, {"snooze_after": 3}, now)
            self.assertEqual(meta["radarr:5:"]["streak"], 2)
        meta = {"radarr:5:": {"pending": now - 7200, "hot_until": now - 7300, "streak": 2}}
        T.settle_snoozes(model, meta, {"snooze_after": 3}, now)
        self.assertEqual(meta["radarr:5:"]["streak"], 3)

    def test_config_check(self):
        for bad in ({"hours": 0}, {"every_hours": 30, "hours": 24}, {"max_per_day": 500}, {"nope": 1}, [1]):
            with self.assertRaises(T.Abort):
                T.sweep_extras_check({"sweep": {"recent_release_retry": bad}})


# ---------------------------------------------------------------- tag excludes per lane
class LaneTags(unittest.TestCase):
    class Tags:
        def get(self, path):
            assert path == "/tag"
            return [{"id": 1, "label": "No-Upgrade"}, {"id": 2, "label": "kids"}]

    def test_one_lane_only(self):
        ts = T.sweep_tag_sets(self.Tags(), {"lane_exclude_tags": {"cutoff": ["no-upgrade"]}})
        self.assertEqual(T.tag_skip([1], ts, "cutoff"), "it has a tag in sweep.lane_exclude_tags.cutoff")
        self.assertEqual(T.tag_skip([1], ts, "missing"), "")
        self.assertEqual(T.tag_skip([1], ts), "")
        ts2 = T.sweep_tag_sets(self.Tags(), {"exclude_tags": ["kids"]})
        self.assertEqual(T.tag_skip([2], ts2, "missing"), "it has a tag in sweep.exclude_tags")
        self.assertEqual(T.sweep_tag_sets(self.Tags(), {}), (None, set(), {}))

    def test_item_targets_drops_only_that_lane(self):
        ts = T.sweep_tag_sets(self.Tags(), {"lane_exclude_tags": {"x264": ["kids"]}})
        rows = [{"lane": "x264"}, {"lane": "cf_score"}]
        notes = []
        with mock.patch.object(T, "_item_targets", lambda *a, **k: (list(rows), 0)):
            out, _ = T.item_targets(None, "r", None, "radarr", {"tags": [2]}, {"tags": ts}, notes)
        self.assertEqual([r["lane"] for r in out], ["cf_score"])
        self.assertEqual(notes, ["it has a tag in sweep.lane_exclude_tags.x264"])

    def test_config_check(self):
        with self.assertRaises(T.Abort):
            T.sweep_extras_check({"sweep": {"lane_exclude_tags": {"bogus": ["x"]}}})
        with self.assertRaises(T.Abort):
            T.sweep_extras_check({"sweep": {"lane_exclude_tags": {"cutoff": "x"}}})


# ---------------------------------------------------------------- Skip the whole series
class SeriesSkip(unittest.TestCase):
    def setUp(self):
        self.d = tmpdir(self)
        self.m = FakeModel(self.d)
        self.j = os.path.join(self.d, "journals", "actions-x.jsonl")

    def row(self, season):
        return {"instance": "sonarr", "app": "sonarr", "id": 42, "season": season, "lane": "cutoff"}

    def test_skip_then_search_again_keeps_the_season_skip(self):
        T.sweep_snooze(self.m, "sonarr", "sonarr", 42, 3, "forever", "Show", self.j)
        msg = T.sweep_snooze_series(self.m, "sonarr", "sonarr", 42, "30", "Show", self.j)
        self.assertIn("every season is skipped", msg)
        meta = T.load_meta(self.m)
        now = time.time()
        self.assertEqual(meta["sonarr:42:*"]["manual"], "30")
        for sn in (1, 3):                                            # the series wins over every season
            self.assertIn("whole series skipped by you", T.plan_skip(self.row(sn), meta, {}, None, set(), {}, now))
        self.assertEqual(S.search_key_label("sonarr:42:*"), "a title not in the last audit (sonarr, id 42) · whole series")
        T.sweep_snooze_series(self.m, "sonarr", "sonarr", 42, None, "Show", self.j)
        meta = T.load_meta(self.m)
        self.assertNotIn("sonarr:42:*", meta)
        self.assertEqual(T.plan_skip(self.row(1), meta, {}, None, set(), {}, now), "")
        self.assertIn("skipped by you, until", T.plan_skip(self.row(3), meta, {}, None, set(), {}, now))   # its own skip
        with open(self.j) as fh:
            rows = [json.loads(x) for x in fh]
        self.assertEqual([r["phase"] for r in rows], ["attempt", "ok"] * 3)
        self.assertTrue(all(r["method"] == "STATE" for r in rows))

    def test_gate(self):
        with self.assertRaises(T.Abort):
            T.sweep_snooze_series(self.m, "radarr", "radarr", 5, "7", "M", self.j)          # Sonarr only
        with self.assertRaises(T.Abort):
            T.sweep_snooze_series(self.m, "sonarr", "sonarr", 5, "3", "S", self.j)          # SNOOZE_DAYS only
        with self.assertRaises(T.Abort):
            T.sweep_snooze_series(self.m, "sonarr", "sonarr", 5, None, "S", self.j)         # not skipped
        self.assertFalse(os.path.exists(T.state_path(self.m, "sweep-meta.json")))
        self.assertIn("snooze-series", T.SAFE_ACTIONS)
        self.assertNotIn("snooze-series", T.CONFIRM_ACTIONS)

    def test_expired_series_skip_is_the_sweeps_again(self):
        with open(T.state_path(self.m, "sweep-meta.json"), "w") as fh:
            json.dump({"sonarr:42:*": {"manual": "7", "next": 1, "series": True}}, fh)
        meta = T.load_meta(self.m)
        self.assertEqual(T.plan_skip(self.row(1), meta, {}, None, set(), {}, time.time()), "")

    def test_page_menu_and_args(self):
        libs = {"sonarr": {"app": "sonarr"}, "radarr": {"app": "radarr"}}
        t = S.snooze_target("sonarr", "sonarr", 42, "*", "Show", libs)
        self.assertEqual((t["season"], t["series"]), ("", True))
        self.assertIsNone(S.snooze_target("radarr", "radarr", 5, "*", "M", libs))
        with mock.patch.object(S, "PAGE_AUTH_FN", lambda: True):
            h = S.snooze_menu(t, "/title?x=1")
            self.assertIn("value='snooze-series'", h)
            self.assertNotIn("name='season'", h)
            h2 = S.snooze_menu(dict(t, snoozed=True), "/title?x=1")
            self.assertIn("value='unsnooze-series'", h2)
            self.assertIn("Stop skipping the series", h2)
        self.assertEqual(S.key_snooze("sonarr:42:*", libs)["series"], True)


class SeriesSkipArgs(unittest.TestCase):
    def svc(self):
        s = S.Service.__new__(S.Service)
        s.cfg = {"instances": {"sonarr": {"app": "sonarr", "mode": "protect"},
                               "radarr": {"app": "radarr", "mode": "tiered"}}}
        return s

    def args(self, f):
        return self.svc().act_args(dict(f))

    def test_exact_shape(self):
        a, key = self.args({"do": "snooze-series", "instance": "sonarr", "item": "42", "days": "90", "title": "S"})
        self.assertEqual(a[:4], ["act", "--do=snooze-series", "--instance=sonarr", "--item=42"])
        self.assertIn("--days=90", a)
        self.assertNotIn("--season", " ".join(a))
        for bad in ({"days": "5"}, {"season": "1"}, {"instance": "radarr"}):
            f = dict({"do": "snooze-series", "instance": "sonarr", "item": "42", "days": "7"}, **bad)
            with self.assertRaises(ValueError):
                self.args(f)
        a, _ = self.args({"do": "unsnooze-series", "instance": "sonarr", "item": "42"})
        self.assertNotIn("--days", " ".join(a))


# ---------------------------------------------------------------- Unpackerr (read-only)
METRICS = """# HELP unpackerr_gauges x
unpackerr_gauges{name="waiting"} 2
unpackerr_gauges{name="queued"} 1
unpackerr_gauges{name="extracting"} 0
unpackerr_gauges{name="extracted"} 5
unpackerr_uptime_seconds_total 99
"""


class Unpackerr(unittest.TestCase):
    def test_parse_metrics_and_log(self):
        self.assertEqual(T.parse_unpackerr_metrics(METRICS),
                         {"waiting": 2, "queued": 1, "extracting": 0, "extracted": 5})
        log = ("2026/12/10 10:00:00 [Unpackerr] Queue: 4 waiting, 0 queued, 0 extracting, 1 extracted, 0 imported, "
               "0 failed, 0 deleted\n2026/12/10 10:01:00 [Unpackerr] Queue: 0 waiting, 1 queued, 2 extracting, "
               "1 extracted, 0 imported, 0 failed, 0 deleted\n")
        self.assertEqual(T.parse_unpackerr_log(log)["extracting"], 2)
        self.assertEqual(T.parse_unpackerr_log(log)["waiting"], 0)
        self.assertEqual(T.parse_unpackerr_log("nothing"), {})

    def test_state_from_the_log_and_stale_log(self):
        d = tmpdir(self)
        p = os.path.join(d, "unpackerr.log")
        with open(p, "w") as fh:
            fh.write("[Unpackerr] Queue: 1 waiting, 0 queued, 1 extracting, 0 extracted, 0 imported, 0 failed, "
                     "0 deleted\n")
        m = FakeModel(d, {"unpackerr": {"log_path": p}})
        st = T.unpackerr_state(m)
        self.assertEqual((st["ok"], st["busy"], st["source"]), (True, 2, "log"))
        self.assertIn("Unpackerr is still working", T.unpackerr_hold(st, 30))
        self.assertEqual(T.unpackerr_hold(st, 80), "")                     # past max_wait_hours (72)
        os.utime(p, (time.time() - 3600, time.time() - 3600))
        st = T.unpackerr_state(m)
        self.assertFalse(st["ok"])
        self.assertIn("has not changed", st["why"])
        self.assertEqual(T.unpackerr_hold(st, 30), "")                     # not read: the timer alone
        self.assertFalse(T.unpackerr_state(FakeModel(d))["configured"])

    def test_state_from_metrics(self):
        class R:
            status = 200

            def read(self, n):
                return METRICS.encode()

            def __enter__(self):
                return self

            def __exit__(self, *a):
                return False
        seen = []

        def opener(req, timeout=None):
            seen.append((req.get_method(), req.full_url))
            return R()
        m = FakeModel(tmpdir(self), {"unpackerr": {"url": "http://unpackerr.example:5656"}})
        with mock.patch.object(T._SIDE_OPENER, "open", opener):
            st = T.unpackerr_state(m)
        self.assertEqual((st["ok"], st["busy"], st["source"]), (True, 3, "metrics"))
        self.assertEqual(seen, [("GET", "http://unpackerr.example:5656/metrics")])

    def test_config_check(self):
        for bad in ({}, {"url": "ftp://x"}, {"url": "http://x", "nope": 1}, {"log_path": "/x", "max_wait_hours": 0}):
            with self.assertRaises(T.Abort):
                T.sweep_extras_check({"unpackerr": bad})
        T.sweep_extras_check({"unpackerr": {"url": "http://unpackerr:5656", "max_wait_hours": 48}})


# ---------------------------------------------------------------- cross-seed
class FakeArr:
    def __init__(self, recs):
        self.recs = recs

    def get(self, path):
        assert path.startswith("/history/since"), path
        ev = path.split("eventType=")[1].split("&")[0]
        return [r for r in self.recs if r["eventType"] == ev]


def iso(ts):
    return T.utc_from_ts(ts).strftime("%Y-%m-%dT%H:%M:%SZ")


class FakeCrossSeed:
    def __init__(self, fail=None):
        self.sent, self.fail = [], fail

    def trigger(self, h):
        if self.fail:
            raise self.fail
        self.sent.append(h)


class CrossSeed(unittest.TestCase):
    def setUp(self):
        self.now = time.time()
        n = self.now
        self.recs = [
            # the sweep searched movie 5 at n-5h; grabbed n-4h, imported n-3h: caused by the sweep
            {"eventType": "grabbed", "downloadId": H1.upper(), "movieId": 5, "date": iso(n - 4 * 3600)},
            {"eventType": "downloadFolderImported", "downloadId": H1.upper(), "movieId": 5, "date": iso(n - 3 * 3600),
             "sourceTitle": "Oak.Tree.2020.1080p-GRP"},
            # movie 6: grabbed before the sweep's search: not the sweep's
            {"eventType": "grabbed", "downloadId": H2.upper(), "movieId": 6, "date": iso(n - 9 * 3600)},
            {"eventType": "downloadFolderImported", "downloadId": H2.upper(), "movieId": 6, "date": iso(n - 2 * 3600)},
            # movie 7: Usenet (no info hash)
            {"eventType": "grabbed", "downloadId": "SABnzbd_nzo_abc", "movieId": 7, "date": iso(n - 4 * 3600)},
            {"eventType": "downloadFolderImported", "downloadId": "SABnzbd_nzo_abc", "movieId": 7,
             "date": iso(n - 3 * 3600)}]
        self.state = {"radarr:5:": n - 5 * 3600, "radarr:6:": n - 5 * 3600, "radarr:7:": n - 5 * 3600}
        self.clients = {"radarr": (FakeArr(self.recs), "radarr", "6")}
        self.d = tmpdir(self)

    def model(self, on=True, **kw):
        return FakeModel(self.d, {"cross_seed": dict({"url": "http://cross-seed.example:2468",
                                                      "api_key_env": "CROSS_SEED_API_KEY",
                                                      "trigger_after_upgrade": on}, **kw)})

    def test_gate_is_one_exact_shape(self):
        ok = T.cross_seed_write_ok
        self.assertTrue(ok("POST", "/api/webhook", {"infoHash": H1}))
        for m, p, b in (("GET", "/api/webhook", {"infoHash": H1}), ("POST", "/api/announce", {"infoHash": H1}),
                        ("POST", "/api/webhook", {"infoHash": H1, "path": "/x"}), ("POST", "/api/webhook", {"path": "/x"}),
                        ("POST", "/api/webhook", {"infoHash": H1[:-1]}), ("POST", "/api/webhook", {"infoHash": H1 + "\n"}),
                        ("POST", "/api/job", {"name": "search"})):
            self.assertFalse(ok(m, p, b), (m, p, b))
        with mock.patch.dict(os.environ, {"CROSS_SEED_API_KEY": "k" * 24}):
            cli = T.CrossSeedClient({"url": "http://cross-seed.example:2468", "api_key_env": "CROSS_SEED_API_KEY"})
            with mock.patch.object(T._SIDE_OPENER, "open", side_effect=AssertionError("sent")):
                with self.assertRaises(T.Abort):
                    cli._send("POST", "/api/job", {"name": "search"})
                with self.assertRaises(T.Abort):
                    cli.trigger("not-a-hash")

    def test_sends_the_json_body_with_the_key_header(self):
        seen = []

        class R:
            status = 204

            def __enter__(self):
                return self

            def __exit__(self, *a):
                return False

            def read(self, n=-1):
                return b""

        def opener(req, timeout=None):
            seen.append((req.get_method(), req.full_url, json.loads(req.data), req.get_header("X-api-key")))
            return R()
        with mock.patch.dict(os.environ, {"CROSS_SEED_API_KEY": "k" * 24}), \
                mock.patch.object(T._SIDE_OPENER, "open", opener):
            T.CrossSeedClient({"url": "http://cross-seed.example:2468/", "api_key_env": "CROSS_SEED_API_KEY"}
                              ).trigger(H1.upper())
        self.assertEqual(seen, [("POST", "http://cross-seed.example:2468/api/webhook", {"infoHash": H1}, "k" * 24)])

    def test_only_torrent_imports_the_sweep_caused(self):
        c = T.cross_seed_candidates(self.model(), self.clients, self.state, self.now - 86400, self.now)
        self.assertEqual([(x["hash"], x["key"]) for x in c], [(H1, "radarr:5:")])

    def test_a_held_seasons_missing_episode_the_sweep_searched(self):
        recs = [dict({k: v for k, v in r.items() if k != "movieId"}, seriesId=9, episode={"seasonNumber": 2})
                for r in self.recs[:2]]
        cl = {"sonarr": (FakeArr(recs), "sonarr", "4")}
        got = T.cross_seed_candidates(self.model(), cl, {"sonarr:9:2:missing": self.now - 5 * 3600}, self.now - 86400, self.now)
        self.assertEqual([(x["hash"], x["key"]) for x in got], [(H1, "sonarr:9:2")])

    def test_sends_once_journaled_and_remembers(self):
        m, cs = self.model(), FakeCrossSeed()
        n = T.cross_seed_after_upgrade(m, self.clients, self.state, True, self.now, log=lambda s: None, client=cs)
        self.assertEqual((n, cs.sent), (1, [H1]))
        jf = [f for f in os.listdir(os.path.join(self.d, "journals")) if f.startswith("cross-seed-")]
        with open(os.path.join(self.d, "journals", jf[0])) as fh:
            rows = [json.loads(x) for x in fh]
        self.assertEqual([r["phase"] for r in rows], ["attempt", "ok"])
        self.assertEqual(rows[0]["body"], {"infoHash": H1})
        self.assertNotIn("k" * 24, json.dumps(rows))
        # the next batch sends it no more (sent is kept; since moved on)
        cs2 = FakeCrossSeed()
        T.cross_seed_after_upgrade(m, self.clients, self.state, True, self.now, log=lambda s: None, client=cs2)
        self.assertEqual(cs2.sent, [])

    def test_dry_run_off_switch_and_mid_run_turn_off(self):
        cs, out = FakeCrossSeed(), []
        self.assertEqual(T.cross_seed_after_upgrade(self.model(on=False), self.clients, self.state, True, self.now,
                                                    log=out.append, client=cs), 1)
        self.assertEqual(cs.sent, [])
        self.assertTrue(any("is off" in x for x in out))
        m = self.model()
        with open(m.config_path, "w") as fh:                            # turned off in the file since the run began
            json.dump({"cross_seed": {"trigger_after_upgrade": False}}, fh)
        out = []
        T.cross_seed_after_upgrade(m, self.clients, self.state, True, self.now, log=out.append, client=cs)
        self.assertEqual(cs.sent, [])
        self.assertTrue(any("turned off" in x for x in out))

    def test_cap_per_hour(self):
        m = self.model(max_per_hour=1)
        with open(T.state_path(m, T.CROSS_SEED_STATE), "w") as fh:
            json.dump({"sent": {H2: time.time() - 60}, "since": None}, fh)
        cs, out = FakeCrossSeed(), []
        T.cross_seed_after_upgrade(m, self.clients, self.state, True, self.now, log=out.append, client=cs)
        self.assertEqual(cs.sent, [])
        self.assertTrue(any("max_per_hour" in x for x in out))

    def test_error_keeps_it_for_next_time_and_no_answer_is_unknown(self):
        m = self.model()
        T.cross_seed_after_upgrade(m, self.clients, self.state, True, self.now, log=lambda s: None,
                                   client=FakeCrossSeed(RuntimeError("cross-seed: HTTP 500 on /api/webhook")))
        cs = FakeCrossSeed()
        T.cross_seed_after_upgrade(m, self.clients, self.state, True, self.now, log=lambda s: None, client=cs)
        self.assertEqual(cs.sent, [H1])                                  # retried after the error
        m2 = FakeModel(tmpdir(self), m.c)
        T.cross_seed_after_upgrade(m2, self.clients, self.state, True, self.now, log=lambda s: None,
                                   client=FakeCrossSeed(T.CrossSeedUnsure("timed out")))
        jf = os.listdir(os.path.join(m2.state_dir, "journals"))[0]
        with open(os.path.join(m2.state_dir, "journals", jf)) as fh:
            self.assertEqual([json.loads(x)["phase"] for x in fh], ["attempt", "unknown"])

    def test_config_check_and_switch_list(self):
        for bad in ({"trigger_after_upgrade": True}, {"url": "http://u:p@x:2468"}, {"trigger_after_upgrade": "yes"},
                    {"url": "http://x", "max_per_hour": 61}, {"nope": 1}):
            with self.assertRaises(T.Abort):
                T.sweep_extras_check({"cross_seed": bad})
        self.assertIn(("cross_seed", "trigger_after_upgrade"), S.WRITER_SWITCH_KEYS)
        self.assertIn(("cross_seed", "trigger_after_upgrade"), S.ROLLBACK_SWITCH_WORDS)
        on = S.writers_turned_on({}, {"cross_seed": {"trigger_after_upgrade": True}})
        self.assertEqual([k for k, *_ in on], ["cross_seed.trigger_after_upgrade"])
        here = os.path.dirname(HERE)
        with open(os.path.join(here, "docs", "write-gates.md")) as fh:
            wg = fh.read()
        self.assertIn("`cross_seed.trigger_after_upgrade`", wg)
        self.assertIn("cross-seed after an upgrade", wg)
        self.assertIn("Skip the whole series", wg)

    def test_config_js_gives_link_type_and_dirs_only(self):
        js = ('module.exports = { apiKey: "secretsecretsecretsecret00", torznab: ["http://idx/api?apikey=zzz"],\n'
              '  linkType: "hardlink", linkDirs: ["/data/torrents/cross-seed", "/media/movies/xs"], port: 2468 };')
        bits = T._cross_seed_config_bits(js)
        self.assertEqual(bits, {"linkType": "hardlink", "linkDirs": ["/data/torrents/cross-seed", "/media/movies/xs"]})
        self.assertNotIn("secret", json.dumps(bits))
        checks = T.cross_seed_checks(bits, ["/media/movies", "/data/media/tv"])
        lv = {t: lvl for lvl, t in checks}
        self.assertTrue(any(l == "warn" and "inside Radarr/Sonarr root folder /media/movies" in t for l, t in checks))
        self.assertTrue(any(l == "ok" and t == "linkDir /data/torrents/cross-seed" for l, t in checks), lv)
        refl = T.cross_seed_checks({"linkType": "reflink", "linkDirs": ["/elsewhere/xs"]}, ["/data/media"])
        self.assertTrue(any("reflink" in t for _, t in refl))
        far = T.cross_seed_checks({"linkType": "hardlink", "linkDirs": ["/elsewhere/xs"]}, ["/data/media"])
        self.assertTrue(any(l == "note" and "same filesystem" in t for l, t in far))

    def test_key_slot_for_settings(self):
        slots = T.secret_slots({"cross_seed": {"url": "http://x:2468", "api_key_env": "CROSS_SEED_API_KEY"},
                                "unpackerr": {"url": "http://u:5656", "api_key_env": "UNPACKERR_API_KEY"}})
        self.assertEqual(sorted(s["env"] for s in slots), ["CROSS_SEED_API_KEY", "UNPACKERR_API_KEY"])


# ---------------------------------------------------------------- Prowlarr sync drift and the page
class FakeProwlarr:
    def get(self, path):
        return {"/health": [], "/tag": [], "/indexerstatus": [],
                "/indexer": [{"id": 1, "name": "IdxA", "enable": True, "priority": 25, "tags": []},
                             {"id": 2, "name": "IdxB", "enable": True, "priority": 10, "tags": []}],
                "/applications": [{"id": 1, "name": "Radarr", "implementation": "Radarr", "syncLevel": "fullSync",
                                   "tags": [], "fields": [{"name": "baseUrl", "value": "http://radarr:7878"}]}]}[path]


class FakeArrIx:
    def get(self, path):
        assert path == "/indexer"
        return [{"name": "IdxA (Prowlarr)", "priority": 30}, {"name": "Gone (Prowlarr)", "priority": 25},
                {"name": "MyOwn", "priority": 25}]


class ProwlarrSync(unittest.TestCase):
    def test_rows(self):
        F, summ = T.prowlarr_report(FakeProwlarr(), {"radarr": (FakeArrIx(), "radarr", "http://radarr:7878")})
        r = summ["sync"][0]
        self.assertEqual((r["state"], r["missing"], r["extra"], r["local"]), ("drift", ["IdxB"], ["Gone"], ["MyOwn"]))
        self.assertEqual(r["priority"], [{"name": "IdxA", "prowlarr": 25, "arr": 30}])
        self.assertTrue(any(f["check"] == "prowlarr-missing" for f in F))
        h = S.render_prowlarr_sync({"prowlarr": summ})
        self.assertIn("Prowlarr sync", h)
        self.assertIn("IdxB", h)
        self.assertIn("IdxA: Prowlarr 25, app 30", h)
        self.assertEqual(S.render_prowlarr_sync({}), "")
        self.assertEqual(S.render_prowlarr_sync({"prowlarr": {"sync": [{"arr": "<x>", "state": "<s>"}]}}).count("<x>"),
                         0)                                                      # escaped

    def test_avg_ms_column(self):
        rep = {"prowlarr": {"indexer_health": {"days": 30, "rows": [
            {"name": "IdxA", "id": 1, "enable": True, "avg_ms": 812.4, "queries": 3, "grabs": 1, "flags": []}]}}}
        self.assertIn("<td class=num>812 ms</td>", S.render_fleet_indexers(rep))


class SearchCaps(unittest.TestCase):
    def test_caps_section(self):
        m = FakeModel(tmpdir(self), {"sweep": {"max_searches_per_hour": 20, "cutoff_season_search": True,
                                               "recent_release_retry": {"hours": 12},
                                               "lane_exclude_tags": {"cutoff": ["no-upgrade"]}}})
        now = time.time()
        caps = T.sweep_caps(m, {"a:1:": now - 10}, {"sonarr:4:*": {"manual": "7", "next": now + 99}}, now)
        self.assertEqual((caps["per_hour"], caps["last_hour"]), (20, 1))
        self.assertEqual(caps["recent_release_retry"], {"hours": 12, "every_hours": 2, "max_per_day": 20})
        self.assertEqual(caps["series_skipped"], ["sonarr:4:*"])
        h = S.render_search_caps(caps)
        for s in ("Searches in the last hour", "one season search per season", "every 2 h", "Cutoff unmet: no-upgrade",
                  "Whole series skipped"):
            self.assertIn(s, h)
        self.assertEqual(S.render_search_caps(None), "")


if __name__ == "__main__":
    unittest.main()
