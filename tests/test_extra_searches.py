"""The extra searches a day for the missing and cutoff kinds (1.3.0, M6-4; docs/upgrade-search.md,
extra_searches_per_day): only when nothing else is left, 20 for both together, inside every limit. Made-up names."""
import json, os, sys, time, unittest
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.dirname(HERE))
import _testenv  # noqa: E402,F401
import arrtool as T  # noqa: E402
import service as S  # noqa: E402
import test_sweep_batch_checks as SB  # noqa: E402

DAY = 86400


class Which(unittest.TestCase):
    def test_only_a_kind_whose_number_is_the_shipped_one_or_not_set(self):
        both = ["cutoff", "missing"]
        for lanes, want in ((None, both), ({}, both), ({"x264": None, "cf_score": 5, "cutoff": 2, "missing": 2}, both),
                            ({"missing": 5}, ["cutoff"]), ({"missing": 0}, ["cutoff"]), ({"missing": None}, ["cutoff"]),
                            ({"cutoff": 1, "missing": 3}, []), ({"cutoff": 0, "missing": 0}, []), ({"x264": 9}, both),
                            ({"cutoff": True}, ["missing"])):
            with self.subTest(lanes):
                self.assertEqual(T.extra_lanes({"lanes": lanes} if lanes is not None else {}), want)
        self.assertEqual(T.extra_lanes({"extra_searches_per_day": 0}), [])

    def test_the_number(self):
        for sw, want in (({}, 20), ({"extra_searches_per_day": None}, 20), ({"extra_searches_per_day": 0}, 0),
                         ({"extra_searches_per_day": 7}, 7), ({"extra_searches_per_day": 99}, 20),
                         ({"extra_searches_per_day": "9"}, 0), ({"extra_searches_per_day": True}, 0)):
            self.assertEqual(T.extra_per_day(sw), want, sw)
        for bad in (21, -1, "5", True, 2.5):
            with self.subTest(bad), self.assertRaises(T.Abort):
                T.sweep_extras_check({"sweep": {"extra_searches_per_day": bad}})
        T.sweep_extras_check({"sweep": {"extra_searches_per_day": 20}})

    def test_the_count(self):
        state, t = {}, 1_800_000_000.0
        T.note_extra(state, "missing", t, 3)
        T.note_extra(state, "missing", t, 1)                                     # the same moment is a turn of its own
        T.note_extra(state, "cutoff", t - DAY + 5, 2)
        self.assertEqual(T.extra_used(state, t), (6, {"missing": 2, "cutoff": 1}))
        self.assertEqual(T.extra_used(state, t + 10), (4, {"missing": 2}))
        self.assertTrue(all(isinstance(v, float) for v in state.values()))        # an older version reads this file too
        self.assertEqual((T.searches_today(state, t), T.searches_last_hour(state, t)), (0, 0))     # counted once, under their title
        T.note_searches(state, "radarr:1:", t + 9 * DAY)                          # and taken out when they are old
        self.assertEqual([k for k in state if k.startswith(T.EXTRA_KEY)], [])
        ahead = {f"{T.EXTRA_KEY}missing@1": t + 9 * DAY}                           # the clock ran ahead
        self.assertTrue(T.stamps_to_now(ahead, {}, t))
        self.assertEqual(list(ahead.values()), [t])


class ReadOnly(SB._Sweep):
    """the real lists of the missing and cutoff kinds, with a Read only library that has plenty of both"""

    def searched(self, **sw):
        self.model.c["sweep"] = dict(self.model.c.get("sweep") or {}, **dict({"max_searches_per_hour": 0, "max_searches_per_day": 0}, **sw))
        self.ready()
        self.model.c["instances"]["ro"] = dict(self.model.c["instances"]["radarr"], mode="protect")
        self.clients["ro"] = self.clients["radarr"]
        self.assertTrue(self.model.protected("ro"))
        movies = [dict(id=500 + i, title=f"Made Up {i}", tmdbId=500 + i, year=2001, monitored=True, isAvailable=True, qualityProfileId=1,
                       hasFile=False, tags=[]) for i in range(30)]
        asked, rows = [], []

        def wanted(cli, lane, inc, *a):
            asked.append(lane)
            return [dict(m) for m in movies], len(movies), False
        prov = T.read_provenance(self.model, self.clients, self.model.c["sweep"])
        with mock.patch.object(T, "read_wanted_all", wanted):
            for lane in T.extra_lanes(self.model.c["sweep"]):
                rows += T.wanted_targets(self.model, self.clients, self.model.c["sweep"], lane, prov)
        self.assertEqual(T.extra_per_day(self.model.c["sweep"]), 20)
        self.assertTrue(asked)
        return {r["instance"] for r in rows}

    def test_only_one_that_is_ticked_for_the_search(self):
        self.assertNotIn("ro", self.searched())
        self.assertIn("ro", self.searched(protected_libraries=["ro"]))


class Run(SB._Sweep):
    note = "searched"

    def go(self, hours, rows, cost=lambda i: 1, **sw):
        """rows: {kind: [ids]} -> [(seconds in, id, kind)] sent in so many hours"""
        start = time.time()
        clock, sent = [start], []

        def nap(s, _stop):
            clock[0] += s + 0.1

        def search(model, cli, app, r, near, recheck=None):
            clock[0] += 1
            sent.append((clock[0] - start, r["id"], r["lane"]))
            return Run.note, False, True
        real = T.sweep_plan

        def plan(*a, **kw):
            p = real(*a, **kw)
            base = next(r for rs in p.values() for r in rs)
            for lane in list(p):
                p[lane] = []
            for lane, ids in rows.items():
                if T.sweep_lanes(self.model.c["sweep"]).get(lane) != 0:            # as sweep_plan leaves one that is off out
                    p[lane] = [dict(base, id=i, lane=lane, skip="", guard=None, hot=False, path=None, title=f"Made Up {i}")
                               for i in ids]
            return p
        self.model.c["sweep"] = dict(self.model.c.get("sweep") or {}, **dict(
            {"max_searches_per_hour": 0, "max_searches_per_day": 0, "lanes": {}, "repair_imports": False}, **sw))
        self.ready()
        with mock.patch.object(T, "search_target", search), mock.patch.object(T, "sweep_plan", plan), \
                mock.patch.object(T, "files_changed", lambda *a: ""), mock.patch.object(T, "lossless_now", lambda *a: ""), \
                mock.patch.object(T, "search_cost", lambda m, c, a, r: cost(r["id"])), \
                mock.patch.object(T, "sweep_guards", SB.CostlySearches.only_caps), mock.patch.object(T, "nap", nap), \
                mock.patch.object(time, "time", lambda: clock[0]), mock.patch.object(T, "running_timer", lambda: clock[0]):
            rc, self.out = self.run_cmd(T.cmd_sweep, apply=True, batch=5, pause=900, max_batches=hours * 4)
        self.assertEqual(rc, 0, self.out[-2000:])
        self.now = clock[0]
        return [x for x in sent if x[0] < hours * 3600]        # a wait is no batch: a run can go on after its hours

    @staticmethod
    def kinds(sent):
        out = {}
        for _t, _i, lane in sent:
            out[lane] = out.get(lane, 0) + 1
        return out

    BOTH = {"cutoff": range(100, 160), "missing": range(200, 260)}

    def test_twenty_together_after_the_shipped_numbers(self):
        for sw in ({}, {"lanes": {"x264": None, "cf_score": 5, "cutoff": 2, "missing": 2}}):
            with self.subTest(sw):
                if os.path.exists(self.st_path):
                    os.remove(self.st_path)
                    os.remove(os.path.join(self.model.state_dir, "sweep-meta.json"))
                n = self.kinds(self.go(20, self.BOTH, **sw))
                self.assertEqual(sum(n.values()), 24, self.out[-1500:])
                self.assertGreater(min(n.values()), 5)                            # they take turns here too
                self.assertIn("20 of 20 extra searches used", self.out)
                self.assertIn("[missing, extra]", self.out)

    def test_a_number_of_the_owners_own_and_zero_stay(self):
        self.assertEqual(self.kinds(self.go(20, self.BOTH, lanes={"cutoff": 3, "missing": 1})), {"cutoff": 3, "missing": 1})
        self.assertNotRegex(self.out, r"extra\]|extra searches")

    def test_one_with_its_own_number_gets_none(self):
        self.assertEqual(self.kinds(self.go(20, self.BOTH, lanes={"cutoff": 3})), {"cutoff": 3, "missing": 2})
        for f in (self.st_path, os.path.join(self.model.state_dir, "sweep-meta.json")):
            os.remove(f)
        self.assertEqual(self.kinds(self.go(20, dict(self.BOTH, cutoff=range(100, 102)), lanes={"cutoff": 3})), {"cutoff": 2, "missing": 22})

    def test_a_kind_that_is_off_stays_off(self):
        self.assertEqual(self.kinds(self.go(20, self.BOTH, lanes={"cutoff": 0})), {"missing": 22})

    def test_none_when_it_is_off(self):
        self.assertEqual(self.kinds(self.go(20, self.BOTH, extra_searches_per_day=0)), {"cutoff": 2, "missing": 2})

    def test_only_when_no_other_kind_has_a_title(self):
        sent = self.go(20, dict(self.BOTH, x264=range(300, 340)))
        last = max(t for t, _i, lane in sent if lane == "x264")
        before = self.kinds([x for x in sent if x[0] < last])
        self.assertEqual((before["missing"], before["cutoff"], self.kinds(sent)["x264"]), (2, 2, 40))
        self.assertEqual(sum(self.kinds(sent).values()), 64)

    def test_none_while_another_kind_waits_for_its_next_day(self):
        """a kind that used up its daily number still has titles left"""
        n = self.kinds(self.go(20, dict(self.BOTH, cf_score=range(300, 340)), lanes={"x264": None, "cf_score": 5, "cutoff": 2, "missing": 2}))
        self.assertEqual(n, {"cf_score": 5, "cutoff": 2, "missing": 2})
        self.assertNotIn(", extra]", self.out)

    def test_the_searches_a_day_and_an_hour_hold(self):
        self.assertEqual(len(self.go(20, self.BOTH, max_searches_per_day=7)), 7)
        os.remove(self.st_path)
        os.remove(os.path.join(self.model.state_dir, "sweep-meta.json"))
        sent = self.go(20, self.BOTH, max_searches_per_hour=3)
        self.assertEqual(len(sent), 24)
        for t, _i, _l in sent:
            self.assertLessEqual(sum(t - 3600 < x <= t for x, _j, _k in sent), 3)

    def test_they_are_counted_over_a_restart(self):
        sent = [x for _ in range(4) for x in self.go(3, self.BOTH)]              # four runs, all within the same day
        self.assertEqual(sum(self.kinds(sent).values()), 24, self.out[-1500:])
        self.assertEqual(self.go(3, self.BOTH), [])

    def test_what_a_title_costs_counts(self):
        sent = self.go(20, {"missing": range(200, 260)}, cost=lambda i: 6)
        self.assertEqual(len(sent), 2 + 3)                                       # 18 of the 20; a fourth doesn't fit
        with open(self.st_path) as fh:
            self.assertEqual(T.extra_used(json.load(fh), self.now)[0], 18)
        self.assertEqual(self.go(20, {"missing": [900]}, cost=lambda i: 21), [])   # never more than all of them, and it ends

    def test_a_cheap_one_goes_past_one_that_doesnt_fit(self):
        sent = self.go(20, {"missing": range(200, 206)}, cost=lambda i: 21 if i == 202 else 1)
        self.assertEqual([i for _t, i, _l in sent][:2], [200, 201])
        self.assertEqual(sorted(i for _t, i, _l in sent), [200, 201, 203, 204, 205])     # all but the one that doesn't fit

    def test_extra_ones_never_use_up_a_kinds_own_number(self):
        t = 1_800_000_000.0
        state = {f"{T.EXTRA_KEY}missing@{n}": t - 60 for n in range(5)}
        with mock.patch.object(T, "lane_count_today", lambda *a: 6):
            self.assertEqual(T.lane_share_today(state, {}, "missing", t), 1)

    def test_the_next_days_own_number_is_free_again(self):
        sent = self.go(72, {"missing": range(200, 300)})
        self.assertEqual(len([1 for t, _i, _l in sent if t < DAY]), 22)
        for t, _i, _l in sent:
            self.assertLessEqual(sum(t - DAY < x <= t for x, _j, _k in sent), 22)


class Lines(SB._Sweep):
    def test_the_page_knows_every_line_of_a_search_by_the_search_itself(self):
        """the lines come from the real run: after a wait, each one ends it on the page"""
        import test_week_limit as W
        for note in ("searched", "grabbed Made.Up.Release-GRP", f"nothing grabbed: {T.SAME_RELEASE_WORDS}", "nothing at the minimum rank"):
            with self.subTest(note):
                for f in (self.st_path, os.path.join(self.model.state_dir, "sweep-meta.json")):
                    if os.path.exists(f):
                        os.remove(f)
                with mock.patch.object(Run, "note", note):
                    Run.go(self, 2, {"missing": range(200, 206)})
                lines = [x for x in self.out.splitlines() if f" {note} [missing" in x]
                self.assertEqual({", extra]" in x for x in lines}, {True, False}, self.out[-1500:])
                for line in lines:
                    me = mock.MagicMock(sweep={"state": "waiting", "reason": W.WAIT, "wait_guard": "weekly limit", "wait_since": 1, "searches": []})
                    S.Service.on_sweep_line(me, line)
                    self.assertEqual((me.sweep["state"], me.sweep["wait_guard"], len(me.sweep["searches"])), ("running", None, 1), line)


class Page(unittest.TestCase):
    def test_the_field_on_schedule(self):
        h = S.sweep_pace_cell({}, going={"extra": S.sweep_extra_now({}, {})})
        self.assertRegex(h, r"name=sw_extra_searches_per_day min=0 max=20 class=pace value='' placeholder='20 \(default\)'")
        self.assertIn("No extra search was used in the last 24 hours, of up to 20", h)
        self.assertIn("value='0'", S.sweep_pace_cell({"extra_searches_per_day": 0}).split("sw_extra_searches_per_day")[1][:60])
        kinds = {"missing": {"never": 40, "all": 40, "cost": 1}}
        h = S.sweep_pace_cell({}, going={"kinds": kinds, "remaining": 40, "pace": S.sweep_pace({})})
        self.assertIn("Without extra searches: 40 titles not searched for yet", h)
        self.assertIn("about 20 days, at 2 a day", h)

    def test_the_form(self):
        f = {"sw_shown": "1"}
        K = "extra_searches_per_day"
        self.assertNotIn(K, S.sweep_pace_form(f, {"sweep": {K: 5}}))              # an older form doesn't have it
        for raw, saved, want in (("", {}, "same"), ("0", {}, 0), ("20", {}, 20), ("", {K: 0}, None), ("", {K: 9}, None),
                                 ("9", {K: 9}, "same"), (" 4 ", {K: 9}, 4)):
            with self.subTest(raw=raw, saved=saved):
                self.assertEqual(S.sweep_pace_form(dict(f, sw_extra_searches_per_day=raw), {"sweep": saved}).get(K, "same"), want)
        for bad in ("21", "-1", "x", "1.5", "5\n6"):
            with self.subTest(bad), self.assertRaises(S.ScheduleFieldError):
                S.sweep_pace_form(dict(f, sw_extra_searches_per_day=bad), {"sweep": {}})
        self.assertEqual(S.schedule_saved_words({"sweep": {}}, {"sweep": {K: 5}}), ["Upgrade search: extra searches a day default → 5"])

    def test_what_was_used_in_words(self):
        now = time.time()
        state = {}
        T.note_extra(state, "missing", now - 60, 2)
        w = S.sweep_extra_words(S.sweep_extra_now({"lanes": {"cutoff": 9}}, state))
        self.assertIn("2 extra searches were used in the last 24 hours, of up to 20. They go to Missing, only when", w)
        self.assertIn("Extra searches are off.", S.sweep_extra_words(S.sweep_extra_now({"extra_searches_per_day": 0}, {})))
        self.assertIn("No kind may get extra searches", S.sweep_extra_words(S.sweep_extra_now({"lanes": {"cutoff": 9, "missing": 0}}, {})))

    def test_upgrade_search_says_so(self):
        rep = {"at": "2026-12-20T10:00:00", "lanes": {"missing": {"per_day": 2, "today": 2}, "x264": {"per_day": None, "today": 1}},
               "caps": {"per_day": 150, "last_24h": 5}}
        x = {"per_day": 20, "used": 6, "kinds": ["missing"], "turns": {"missing": 4}}
        st = {"sweep": {"enabled": True, "extra": x}, "sweep_day": {"searches": 7, "hour": 1, "lanes": {"missing": 6, "x264": 1}}}
        with mock.patch.object(S, "render_sweep_block", lambda *a, **k: ""), mock.patch.object(S, "render_safety", lambda *a: ""), \
                mock.patch.object(S, "search_summary_html", lambda *a: ""):
            h = S.render_search(rep, st=st)
        self.assertIn(">6 <span class=mut>(4 extra)</span><", h)
        self.assertIn(">2 <span class=mut>and extra searches</span><", h)
        self.assertIn("6 extra searches were used", h)
        self.assertRegex(h, r"Extra searches in the last 24 h</span></div></td><td[^>]*><div class=v>6</div></td><td[^>]*><div class=v>20</div>")


if __name__ == "__main__":
    unittest.main()
