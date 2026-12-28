"""1.2.10: when each kind of title was searched for once (M5-2), what is left per library (M2-2), and no time from a fall
that slows down. Offline, made-up numbers.

Run: python3 -m unittest discover -s tests -v"""
import datetime, json, math, os, re, sys, tempfile, shutil, time, unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.dirname(HERE))
import _testenv  # noqa: E402,F401
import arrtool as T  # noqa: E402
import service as S  # noqa: E402
import test_container as C  # noqa: E402
import test_trends_alerts as TA  # noqa: E402

FREE = float("inf")
KINDS = ("x264", "cf_score", "cutoff", "missing")
DEFAULTS = (None, 5, 2, 2)


def days(never, caps=DEFAULTS, cost=1, turns=480, searches=FREE):
    never = dict(zip(KINDS, never))
    return S.first_ask_days(never, never, {k: FREE if c is None else c for k, c in zip(KINDS, caps)},
                            {k: cost if k == "x264" else 1 for k in KINDS}, turns, searches, 30)


def sw(never, caps=DEFAULTS, turns=480, searches=150, limit="150 searches a day", **kw):
    return dict({"targets": 1, "enabled": True, "state": "waiting", "reason": "restarts at 06:00", "remaining": sum(never), "done": 0,
                 "kinds": {k: {"never": n, "all": n, "cost": 1} for k, n in zip(KINDS, never)},
                 "pace": {"turns": turns, "searches": searches, "limit": limit, "caps": dict(zip(KINDS, caps)),
                          "recheck": 30}}, **kw)


def text(h):
    return re.sub(r"<[^>]+>", " ", h)


class FirstAsk(unittest.TestCase):
    """the numbers the real search gave in a simulation (private design notes), within the formula's own error"""

    def test_each_kind_by_its_own_limit(self):
        got, own, full = days((1000, 200, 300, 300), searches=150)
        for k, want in zip(KINDS, (7, 40, 150, 150)):
            self.assertAlmostEqual(got[k], want, delta=1, msg=k)
        self.assertEqual((own, full), ({"cf_score", "cutoff", "missing"}, False))

    def test_a_title_that_costs_more_searches(self):
        one, dear = (days((300, 50, 40, 40), cost=c, searches=150)[0] for c in (1, 13))
        self.assertGreater(dear["x264"], 10 * one["x264"])
        self.assertEqual(dear["cutoff"], one["cutoff"])

    def test_a_total_limit_that_fills_the_day(self):
        got, _own, full = days((1500, 400, 0, 0), caps=(None,) * 4, searches=50)
        self.assertTrue(full)
        self.assertAlmostEqual(got["cf_score"], 16, delta=1)
        self.assertAlmostEqual(got["x264"], 44, delta=3)

    def test_no_turn(self):
        self.assertEqual(days((5, 0, 0, 0), turns=0)[0]["x264"], None)
        self.assertEqual(days((5, 3, 0, 0), caps=(None, 0, 2, 2))[0]["cf_score"], None)


class Words(unittest.TestCase):
    def test_a_time_for_each_kind(self):
        h = text(S.search_summary_html({"sweep": sw((1000, 200, 300, 300)), "sweep_day": {"searches": 150}}, None))
        for w in ("1,800 titles not searched for yet.", "an estimate that can change from day to day.", "X264 files: about 7 days.", "X265 below its best rank: about 40 days, at 5 a day.",
                  "Cutoff unmet and Missing: about 5 months, at 2 a day each."):
            self.assertIn(w, h)
        self.assertNotIn("to go", h)

    def test_one_time_when_a_total_limit_sets_the_pace(self):
        got = S.sweep_finish_words(sw((1500, 400, 0, 0), caps=(None,) * 4, searches=50, limit="50 searches a day"))
        self.assertEqual(len(got), 2)
        self.assertRegex(got[0], r"^1,900 titles not searched for yet: about \d+ days until each was searched for once, an estimate$")
        self.assertEqual(got[1], "Your limit of 50 searches a day sets the pace")
        self.assertIn("pause", S.sweep_finish_words(sw((9000, 400, 0, 0), caps=(None,) * 4, searches=None, limit=""))[1])

    def test_all_searched_and_older_states(self):
        self.assertEqual(S.sweep_finish_words(sw((0, 0, 0, 0), remaining=0, kinds={"x264": {"never": 0, "all": 9, "cost": 1}})),
                         ["Every title it can search now has been searched for at least once"])
        self.assertIn("4 titles are due again, 30 days or more", S.sweep_finish_words(
            sw((0, 0, 0, 0), remaining=4, kinds={"x264": {"never": 0, "all": 9, "cost": 1}}))[0])
        self.assertEqual(S.sweep_finish_words({"remaining": 60}), ["60 titles left"])           # no kinds: no time

    def test_none_while_it_stands_still(self):
        for kw in ({"state": "error", "reason": "STOP: queue not read"}, {"state": "off", "enabled": False},
                   {"state": "paused", "reason": "nightly verify"}, {"stop_requested": True, "state": "running"}):
            h = S.search_summary_html({"sweep": sw((1000, 200, 300, 300), **kw)}, None)
            for no in ("not searched for yet", "about 7 days", "a day each"):
                self.assertNotIn(no, h, kw)

    def test_the_pace_from_the_settings(self):
        p = S.sweep_pace({})
        self.assertEqual((p["turns"], p["searches"], p["caps"]["cf_score"], p["caps"]["x264"], p["recheck"]), (480, None, 5, None, 30))
        p = S.sweep_pace({"max_searches_per_day": 150, "max_searches_per_hour": 4, "quiet_hours": "00:00-04:00", "lanes": {"cutoff": 9}})
        self.assertEqual((p["turns"], p["searches"], p["limit"], p["caps"]["cutoff"]), (400, 80, "4 searches an hour", 9))
        self.assertEqual(S.sweep_pace({"max_searches_per_day": 30, "max_searches_per_hour": 4})["limit"], "30 searches a day")


class Counts(C.ServiceBase):
    def test_never_is_not_remaining(self):
        svc = self.service({"drift": {"enabled": False}})
        now = time.time()
        rows = [(1, "", "x264", ""), (2, "", "x264", ""), (3, "", "x264", "searched in the last 30 days"),
                (4, "", "x264", "held: its file was picked by hand"), (5, 1, "missing", ""), (6, 1, "missing", "")]
        with open(os.path.join(svc.state_dir, "sweep-targets.csv"), "w") as fh:
            fh.write("instance,app,id,title,season,gbh,lane,gain,reason,skip\n")
            for i, s, lane, skip in rows:
                fh.write(f"radarr,radarr,{i},Film,{s},1,{lane},1,r,{skip}\n")
        with open(os.path.join(svc.state_dir, "sweep-state.json"), "w") as fh:
            json.dump({"radarr:1:": now - 31 * 86400, "radarr:3:": now - 60, "radarr:3:@1#1": now - 60, "radarr:3:@1#2": now - 60,
                       "radarr:5:1" + T.SWEEP_MISSING_KEY: now - 40 * 86400}, fh)
        p = svc.sweep_progress()
        self.assertEqual((p["remaining"], p["kinds"]["x264"], p["kinds"]["missing"]),
                         (4, {"never": 1, "all": 3, "cost": 3}, {"never": 1, "all": 2, "cost": 1}))
        self.assertEqual(svc.status()["sweep"]["pace"]["recheck"], 30)


    def test_a_title_it_skips_was_perhaps_never_searched(self):
        svc = self.service({"drift": {"enabled": False}})
        with open(os.path.join(svc.state_dir, "sweep-targets.csv"), "w") as fh:
            fh.write("instance,app,id,title,season,gbh,lane,gain,reason,skip\nradarr,radarr,1,A,,1,x264,1,r,\n"
                     "radarr,radarr,2,B,,1,x264,1,r,held: naming fix not applied\n")
        with open(os.path.join(svc.state_dir, "sweep-state.json"), "w") as fh:
            json.dump({"radarr:1:": time.time() - 60}, fh)
        (line,) = S.sweep_finish_words(dict(svc.sweep_progress(), pace=S.sweep_pace({})))
        self.assertTrue(line.startswith("Every title it can search now has been searched"), line)


EST = {"files_at": "2026-12-20T05:00:00", "instances": {"radarr": {
    "files": 100, "noup_files": 5, "unmon_files": 5, "mix": [], "lanes": {"x264": {"files": 20}, "cf_score": {"files": 10}}}}}


class WhatIsLeft(unittest.TestCase):
    def test_three_numbers_that_add_up(self):
        v = S.finish_line(EST)["radarr"]
        self.assertEqual((v["can"], v["alone"], v["gained"]), (30, 10, 60))
        self.assertEqual(v["can"] + v["alone"] + v["gained"], v["files"])
        h = S.what_is_left_html(EST, {"radarr": {}, "sonarr-ro": {}})
        for w in ("What is left", "<a href='/search'>30</a>", "5 on profiles with upgrades off", "Not in this table: sonarr-ro"):
            self.assertIn(w, h)

    def test_what_the_first_number_covers(self):
        h = S.what_is_left_html(EST, {})
        self.assertIn("a gain smaller than the least the search goes for", h)
        self.assertNotIn("scored without", h)
        est = json.loads(json.dumps(EST))
        est["instances"]["radarr"]["own_missing"] = [["My Format", 50]]
        self.assertIn("radarr: scored without", S.what_is_left_html(est, {}))
        self.assertIn("My Format", S.what_is_left_html(est, {}))

    def test_nothing_is_never_a_zero(self):
        for est in ({"pending": True}, {"error": "x"}, {"instances": {"radarr": {"files": 3}}}):
            self.assertEqual((S.finish_line(est), S.what_is_left_html(est, {})), ({}, ""))
        self.assertEqual(S.finish_line(None), {})
        self.assertIn("/changes#plan", S.what_is_left_html(None, {}))

    def test_a_season_that_is_not_monitored(self):
        show = {"id": 1, "title": "A", "monitored": True, "seasons": [{"seasonNumber": 1, "monitored": False},
                                                                      {"seasonNumber": 2, "monitored": True}]}
        self.assertEqual([T.snapshot_file(show, {"id": 5, "seasonNumber": n}, {})["monitored"] for n in (1, 2, 3)], [False, True, True])
        self.assertIs(T.snapshot_file({"id": 1, "title": "A", "monitored": False}, {"id": 5}, {})["monitored"], False)


class Slowing(unittest.TestCase):
    def burn(self, f):
        d = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, d, True)
        os.makedirs(os.path.join(d, "history"))
        now = datetime.datetime(2026, 12, 20, 12)
        for k in range(40, -1, -1):
            at = now - datetime.timedelta(days=k)
            with open(os.path.join(d, "history", f"{at:%Y-%m}.jsonl"), "a") as fh:
                fh.write(json.dumps(TA.hist_line("radarr", S.iso(at), 60, 40, 3, round(f(60 - k)), 5e12)) + "\n")
        return S.trends(d, now=now)[0]["radarr"]["burn"]

    def test_no_time_from_a_fall_that_slows(self):
        b = self.burn(lambda day: 1500 + 2500 * math.exp(-day / 60))
        self.assertIsNone(b["eta_days"])
        self.assertIn("the fall is slowing", S.burn_text(b))
        b = self.burn(lambda day: 4000 - 9 * day)
        self.assertEqual(b["eta_days"], round((4000 - 540) / 9))
        self.assertIn("at this pace", S.burn_text(b))


if __name__ == "__main__":
    unittest.main()
