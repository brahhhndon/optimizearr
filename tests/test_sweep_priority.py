"""1.1.2 (backlog 46): sweep.library_priority, which library goes first in each turn of the upgrade search. It changes
the order only: the same rows are searched (never more), each lane keeps its turn and each library keeps its own order.
Settings → Schedule's "searched first" sets one library; the config check takes only the shape. Offline.
Run: python3 -m unittest discover -s tests -v"""
import os, sys, unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.dirname(HERE))
import _testenv  # noqa: E402,F401  each test starts clean (tests/_testenv.py)
import arrtool as T  # noqa: E402
import service as S  # noqa: E402


def row(inst, k, skip=""):
    return {"instance": inst, "k": k, "skip": skip}


PLAN = {"x264": [row("radarr", 1), row("radarr", 2), row("bravo", 3), row("radarr", 4, "searched lately")],
        "cutoff": [row("sonarr", 5), row("bravo", 6), row("bravo", 7)],
        "missing": [row("radarr", 8)]}


class Order(unittest.TestCase):
    def test_default_is_unchanged(self):
        self.assertEqual([r["k"] for r in T.interleave(PLAN)], [1, 5, 8, 2, 6, 3, 7])
        self.assertEqual([r["k"] for r in T.interleave(PLAN, {})], [1, 5, 8, 2, 6, 3, 7])

    def test_a_library_first_in_each_turn_same_rows(self):
        got = [r["k"] for r in T.interleave(PLAN, {"bravo": 1})]
        self.assertEqual(got, [3, 6, 8, 1, 7, 2, 5])
        # the same rows, never more (a skipped row stays skipped), each library's own order kept
        self.assertEqual(sorted(got), sorted(r["k"] for r in T.interleave(PLAN)))
        self.assertLess(got.index(1), got.index(2))
        self.assertLess(got.index(6), got.index(7))
        self.assertNotIn(4, got)

    def test_higher_number_first(self):
        got = [r["k"] for r in T.interleave(PLAN, {"bravo": 1, "sonarr": 3})]
        self.assertEqual(got[:2], [3, 5])

    def test_preview_uses_the_same_order(self):
        pv = T.sweep_preview(PLAN, {"bravo": 2})
        self.assertEqual([r["k"] for r in pv["first"]], [r["k"] for r in T.interleave(PLAN, {"bravo": 2})])
        self.assertEqual(pv["eligible"], 7)

    def test_a_run_starts_with_the_kind_searched_longest_ago(self):
        """1.3.0 (F6-4)"""
        t = 1_800_000_000
        meta = {"radarr:1:": {"lane": "x264", "last": t - 10, "earlier": [[t - 500, "missing", False]]},
                "radarr:2:": {"lane": "x264", "last": t - 9000}, "radarr:3:": {"lane": "cutoff", "last": t - 900},
                "radarr:4:": {"manual": True, "next": t + 9}, "odd": None}
        self.assertEqual(list(T.lane_turns(PLAN, {}, t)), ["x264", "cutoff", "missing"])
        self.assertEqual(list(T.lane_turns(PLAN, meta, t)), ["cutoff", "missing", "x264"])
        self.assertEqual([r["k"] for r in T.interleave(T.lane_turns(PLAN, meta, t))], [5, 8, 1, 6, 2, 7, 3])
        self.assertEqual(T.lane_turns(PLAN, dict(meta, x={"lane": "cutoff", "last": t + 9e6}), t).popitem()[0], "cutoff")

    def test_a_small_daily_limit_reaches_every_kind(self):
        """two searches a day over four kinds: each kind gets its share of the days"""
        t, meta, got = 1_800_000_000, {}, {}
        plan = {lane: [{"instance": "radarr", "skip": "", "lane": lane, "k": f"{lane}{i}"} for i in range(40)]
                for lane in ("x264", "cf_score", "cutoff", "missing")}
        for day in range(20):
            for r in T.interleave(T.lane_turns(plan, meta, t))[:2]:
                t += 60
                plan[r["lane"]].remove(r)
                T.note_turn(meta.setdefault(r["k"], {}), r["lane"], t)
                got[r["lane"]] = got.get(r["lane"], 0) + 1
            t += 86400
        self.assertEqual(got, dict.fromkeys(plan, 10))

    def test_sweep_priority_reads_only_the_shape(self):
        self.assertEqual(T.sweep_priority({}), {})
        self.assertEqual(T.sweep_priority(None), {})
        self.assertEqual(T.sweep_priority({"library_priority": ["bravo"]}), {})
        self.assertEqual(T.sweep_priority({"library_priority": {"bravo": 2, "radarr": 0, "_c": "x", "x": True,
                                                                "y": 99, "z": "1"}}), {"bravo": 2})


class ConfigCheck(unittest.TestCase):
    def test_known_key_and_shape(self):
        self.assertIn("library_priority", T.KNOWN_SWEEP_KEYS)
        T.sweep_extras_check({"sweep": {"library_priority": {"sonarr-bravo": 1, "radarr": 0, "_comment": "why"}}})
        for bad in (["sonarr"], {"sonarr": 10}, {"sonarr": -1}, {"sonarr": True}, {"sonarr": "1"}, {"a b": 1},
                    {"sonarr": 1.5}):
            with self.assertRaises(T.Abort, msg=repr(bad)):
                T.sweep_extras_check({"sweep": {"library_priority": bad}})


CFG = {"instances": {"radarr": {"app": "radarr", "mode": "tiered"}, "sonarr": {"app": "sonarr", "mode": "tiered"},
                     "bravo": {"app": "sonarr", "mode": "tiered"}, "kids": {"app": "sonarr", "mode": "protect"},
                     "music": {"app": "lidarr"}}, "sweep": {}}


class Schedule(unittest.TestCase):
    def cfg(self, **sw):
        return dict(CFG, sweep=dict(sw))

    def test_libraries_it_may_pick(self):
        self.assertEqual(S.sweep_first_libraries(CFG), ["bravo", "radarr", "sonarr"])
        c = self.cfg(protected_libraries=["kids"])
        self.assertEqual(S.sweep_first_libraries(c), ["bravo", "kids", "radarr", "sonarr"])

    def test_form(self):
        f = {"sw_first_shown": "1"}
        self.assertEqual(S.sweep_pace_form(dict(f, sw_first="bravo"), self.cfg()),
                         {"library_priority": {"bravo": 1}})
        self.assertEqual(S.sweep_pace_form(dict(f, sw_first="bravo"), self.cfg(library_priority={"bravo": 1})), {})
        self.assertEqual(S.sweep_pace_form(dict(f, sw_first=""), self.cfg(library_priority={"bravo": 1})),
                         {"library_priority": None})
        self.assertEqual(S.sweep_pace_form(dict(f, sw_first=""), self.cfg()), {})
        # several libraries set in the file: kept unless another pick is made
        many = self.cfg(library_priority={"bravo": 2, "sonarr": 1})
        self.assertEqual(S.sweep_pace_form(dict(f, sw_first=S.SWEEP_FIRST_FILE), many), {})
        self.assertEqual(S.sweep_pace_form(dict(f, sw_first="radarr"), many), {"library_priority": {"radarr": 1}})
        for bad in ("kids", "music", "nope", "<b>x</b>"):
            with self.assertRaises(S.ScheduleFieldError):
                S.sweep_pace_form(dict(f, sw_first=bad), self.cfg())
        # an older form without the field changes nothing
        self.assertEqual(S.sweep_pace_form({}, self.cfg(library_priority={"bravo": 1})), {})

    def test_field(self):
        h = S.sweep_pace_cell({"library_priority": {"bravo": 1}}, libs=["bravo", "radarr"])
        self.assertIn("name=sw_first_shown value=1", h)
        self.assertIn("<option value='bravo' selected>bravo</option>", h)
        self.assertIn("searched first", h)
        self.assertIn("changes the order only", h)
        h = S.sweep_pace_cell({"library_priority": {"bravo": 2, "radarr": 1}}, libs=["bravo", "radarr"])
        self.assertIn(f"<option value='{S.SWEEP_FIRST_FILE}' selected>as the config file sets it: bravo 2, radarr 1",
                      h)
        h = S.sweep_pace_cell({}, libs=["<b>x</b>"])
        self.assertNotIn("<b>x</b>", h)
        self.assertNotIn("sw_first", S.sweep_pace_cell({}, libs=[]))

    def test_save_says_it_and_may_change_the_key(self):
        self.assertIn("sweep.library_priority", S.form_config_paths(
            "<input type=hidden name=section value=schedule>"))
        self.assertIn("sw_first", S.schedule_typed_values({"sw_first": "bravo", "sw_first_shown": "1"}))


if __name__ == "__main__":
    unittest.main()
