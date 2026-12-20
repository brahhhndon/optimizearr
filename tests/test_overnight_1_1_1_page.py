"""1.1.1 overnight review (2026-12-19), the page's fixes: Organize and Profiles after an Apply, the upgrade search's
tile and header pill while it is off, Status' next step, To fix's Keep step on a Read only library, cut lists that say
so, legacy-label replacements filed as fine, health messages grouped, "The plan must be applied first" only while
something waits, a raw config-review word, collective language codes, a Keep title's episodes, Preferences' title
counts, the sidebar's disk line and drift after a Schedule-only save. Offline.
Run: python3 -m unittest tests.test_overnight_1_1_1_page"""
import json
import os
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.dirname(HERE))
import _testenv  # noqa: E402,F401  each test starts clean (tests/_testenv.py)
import arrtool as T  # noqa: E402
import service as S  # noqa: E402
import test_recheck as RC  # noqa: E402

TIERS = os.path.join(os.path.dirname(HERE), "data", "tiers.json")


class CutoffAfterApply(unittest.TestCase):
    """page-stale-cutoff-after-apply"""

    def test_no_next_apply_line_when_the_read_is_older_than_the_apply(self):
        fleet = {"instances": {"radarr": {"profiles": {"quality": [{"name": "HD-1080p", "until_score": 5600}]}}}}
        R = {"thresholds": {"cutoffFormatScore": 3700}}
        d = _testenv.load_json(TIERS)
        cfg = {"score_profiles": ["HD-1080p"]}
        now = S.organizer_cutoffs(fleet, "radarr", cfg, R, d)
        self.assertTrue(now[0]["differs"])
        self.assertIn("The next Apply sets 3,700", S._org_cut_row(dict(now[0], files=0), lib="radarr"))
        old = S.organizer_cutoffs(fleet, "radarr", cfg, R, d, before_apply=True)
        self.assertEqual([(c["arr"], c["differs"], c["stale"]) for c in old], [(3700, False, True)])
        h = "".join(S._org_cut_html(c, lib="radarr") for c in S._org_cut_lines(old))
        self.assertNotIn("The next Apply sets", h)
        self.assertNotIn("after Apply", h)
        self.assertIn("Set by the last Apply", h)

    def test_profiles_say_the_read_is_from_before_the_apply(self):
        lb = {"instance": "radarr", "app": "radarr", "live": {"delay": [{"tags": [], "torrent_delay": 60}]},
              "want": {"delay_profiles": [{"tags": [], "torrent_delay": 120}]}}
        self.assertIn("will change on the next Apply", S.profiles_lead([lb]))
        lead = S.profiles_lead([dict(lb, before_apply=True)], before_apply=True)
        self.assertNotIn("will change on the next Apply", lead)
        self.assertIn("before the last Apply", lead)
        self.assertIn("differed before the last Apply", S.profile_compare(dict(lb, before_apply=True)))
        h = S.render_profiles({"at": "2026-12-19T21:19:00", "before_apply": "2026-12-19T22:50:00",
                               "libraries": [dict(lb, mode="tiered", before_apply=True)]})
        self.assertIn("id=profiles-before-apply", h)
        self.assertNotIn("change on the next Apply", h)


class AfterApplyService(RC.Base):
    def test_read_before_apply(self):
        self.assertIsNone(self.svc.read_before_apply("2026-12-19T21:19:00"))
        self.svc.apply_result = {"at": "2026-12-19T22:50:00", "rc": 0, "verify_rc": 0}
        self.assertEqual(self.svc.read_before_apply("2026-12-19T21:19:00"), "2026-12-19T22:50:00")
        self.assertIsNone(self.svc.read_before_apply("2026-12-19T22:55:00"))
        self.svc.apply_result = {"at": "2026-12-19T22:50:00", "rc": 1}
        self.assertIsNone(self.svc.read_before_apply("2026-12-19T21:19:00"))

    def test_apply_queues_the_apps_check(self):
        self.assertIn("fleet", S.AFTER_APPLY_JOBS)
        self.assertTrue(S.recheck_ok_job("fleet"))

    def test_schedule_only_save_leaves_drift_current(self):
        self.svc.jobs["drift"] = {"last": S.iso(self.clock()), "rc": 0, "summary": "ok", "ver": T.VERSION}
        self.clock.advance(minutes=5)
        self.assertFalse(self.svc.drift_stale())
        self.assertTrue(self.svc.save_config(
            lambda c: c["service"]["jobs"].update(scorecard={"enabled": False}), "Schedule"))
        self.assertFalse(self.svc.drift_stale())
        # the config check the save runs, passing: a clean drift result stays current
        self.clock.advance(minutes=2)
        self.svc.jobs["verify"] = {"last": S.iso(self.clock()), "rc": 0, "summary": "ok"}
        self.assertFalse(self.svc.drift_stale())
        # a drift result that found something: a passing check since says it may be fixed
        self.svc.jobs["drift"]["rc"] = 1
        self.assertTrue(self.svc.drift_stale())

    def test_a_real_config_change_makes_drift_stale(self):
        self.svc.jobs["drift"] = {"last": S.iso(self.clock()), "rc": 0, "summary": "ok", "ver": T.VERSION}
        self.clock.advance(minutes=5)
        self.assertTrue(self.svc.save_config(lambda c: c.setdefault("sweep", {}).update(batch=3), "Pace"))
        self.assertTrue(self.svc.drift_stale())

    def test_an_apply_after_drift_makes_it_stale(self):
        self.svc.jobs["drift"] = {"last": S.iso(self.clock()), "rc": 0, "summary": "ok", "ver": T.VERSION}
        self.clock.advance(minutes=5)
        self.svc.apply_result = {"at": S.iso(self.clock()), "rc": 0, "verify_rc": 0}
        self.assertTrue(self.svc.drift_stale())

    def test_status_and_sidebar_share_one_disk_value(self):
        calls = []
        real = S.disk_left
        try:
            S.disk_left = lambda t: calls.append(1) or {"free": len(calls)}
            a = self.svc.disk_left_cached()
            self.assertEqual(self.svc.disk_left_cached(), a)
            self.assertEqual(len(calls), 1)
            self.svc.jobs["audit"] = {"last": S.iso(self.clock()), "rc": 0}
            self.assertNotEqual(self.svc.disk_left_cached(), a)        # an audit since: read again
            self.assertEqual(self.svc.nav_foot_state().get("disk"), self.svc.disk_left_cached())
        finally:
            S.disk_left = real

    def test_running_pill_while_turned_off(self):
        self.svc.sweep.update(state="running", enabled=False)
        self.assertEqual(self.svc._nav_state_build()["running"], S.UPGRADE_SEARCH_STOPPING)
        sp = S.running_spec(S.UPGRADE_SEARCH_STOPPING)
        self.assertEqual((sp["t"], sp["c"]), ("Upgrade search: stopping", "p-warn"))
        self.svc.sweep.update(state="running", enabled=True)
        self.assertEqual(self.svc._nav_state_build()["running"], "upgrade search")

    def test_applied_first_only_while_something_waits(self):
        self.assertTrue(self.svc._plan_waits())             # nothing applied yet
        self.svc.apply_result = {"at": S.iso(self.clock()), "rc": 0, "verify_rc": 0}
        self.assertFalse(self.svc._plan_waits())
        t = "Gives it a low score. The plan must be applied first. If the movie was made in this language, Hide it."
        self.assertEqual(S.drop_applied_first(t, False),
                         "Gives it a low score. If the movie was made in this language, Hide it.")
        self.assertEqual(S.drop_applied_first(t, True), t)
        self.assertIn(S.APPLIED_FIRST, S.SIZE_RELABEL_FIX)
        self.assertIn(S.APPLIED_FIRST, S.LANG_RELABEL_MISSING_FIX)

    def held_rows(self, n):
        rows = [{"instance": "radarr", "id": i + 1, "title": f"T{i}", "guard": "blocked" if i == n - 1 else
                 "handpicked", "why": "x"} for i in range(n)] + [{"instance": "radarr", "id": 9999, "guard": "until"}]
        with open(os.path.join(self.cfg["state_dir"], T.SWEEP_PREVIEW_FILE), "w") as fh:
            json.dump({"rows": rows}, fh)
        got = []

        def add(area, lib, ident, what, **kw):
            got.append({"area": area, "library": lib, "what": what})
            return got[-1]
        self.svc.held_fix_rows(add)
        return got

    def test_held_list_says_when_it_is_cut(self):
        got = self.held_rows(S.HELD_FIX_MAX + 5)
        self.assertEqual(len(got), S.HELD_FIX_MAX)
        self.assertEqual(got[0]["what"].split(" (")[0], f"T{S.HELD_FIX_MAX + 4}")     # the blocked one first
        note = got[0].get("cut_note")
        self.assertIn(f"Showing the first {S.HELD_FIX_MAX} of {S.HELD_FIX_MAX + 5} held titles", note)
        self.assertIn(S._e(note), S.section_cut_notes(got))
        self.assertFalse(any(r.get("cut_note") for r in self.held_rows(4)))

    def test_monitor_lists_say_when_cut(self):
        mx = T.MONITOR_REVIEW_ROWS_MAX
        with open(os.path.join(self.cfg["state_dir"], T.MONITOR_REVIEW_FILE), "w") as fh:
            json.dump({"instances": {"radarr": {"app": "radarr", "low": [], "low_count": 0, "done_count": mx + 40,
                                                "done": [{"item": i + 1, "title": f"T{i}", "year": 2000,
                                                          "score": 4000, "until": 3700, "quality": "Bluray-1080p",
                                                          "cutoff_quality": "Bluray-1080p", "files": 1}
                                                         for i in range(mx)]}}}, fh)
        got = []

        def add(area, lib, ident, what, **kw):
            got.append({"area": area, "library": lib})
            return got[-1]
        self.svc.monitor_review_fix_rows(add)
        notes = {r.get("cut_note") for r in got if r["area"] == "at-quality"}
        self.assertEqual(len(got), mx)
        self.assertEqual(notes, {f"radarr: showing the first {mx:,} of {mx + 40:,}. The audit lists at most "
                                     f"{mx:,} a library."})


class KeepStepReadOnly(unittest.TestCase):
    """page-fix-keep-advice-readonly-libs / page-fix-keep-hint-readonly"""

    def test_read_only_libraries_are_named_apart(self):
        rows = [{"library": "radarr", "steps": [("Settings → Libraries", "/settings", ": tick a Keep profile for radarr")]},
                {"library": "sonarr", "steps": [("Settings → Libraries", "/settings", ": tick a Keep profile for sonarr")]},
                {"library": "radarr4k", "steps": [(S.LOOP_READ_ONLY_STEP, None, ": radarr4k is Read only")]},
                {"library": "sonarr-kids", "steps": [(S.LOOP_READ_ONLY_STEP, None, ": sonarr-kids is Read only")]}]
        steps = dict((s[0], s) for s in S.loop_steps_once(rows))
        keep = steps["Settings → Libraries"][2]
        self.assertIn("radarr, sonarr", keep)
        self.assertNotIn("radarr4k", keep)
        self.assertNotIn("sonarr-kids", keep)
        ro = steps[S.LOOP_READ_ONLY_STEP][2]
        self.assertIn("radarr4k, sonarr-kids are Read only", ro)
        self.assertIn("sets no profile", ro)


class Wording(unittest.TestCase):
    def test_status_next_step_is_no_push(self):
        st = {"checklist": [["sweep enabled", False, ""]], "sweep": {"enabled": False}}
        h = S.setup_next_line(st)
        self.assertIn("when you", h)
        self.assertIn("preview", h)

    def test_sweep_tile_says_off_while_turned_off(self):
        for state, word in (("running", "stopping"), ("stopped", "off"), ("waiting", "off")):
            h = S.status_tiles({"jobs": {}, "strip": {}, "sweep": {"enabled": False, "state": state}})
            tile = h[h.index("Upgrade search"):][:200]
            self.assertIn(f"<b>{word}</b>", tile, state)
            self.assertNotIn("<b>running</b>", tile)

    def test_config_review_has_no_raw_null(self):
        c = _testenv.load_json(os.path.join(os.path.dirname(HERE), "config", "instances.example.json"))
        for f in T.config_review(c) if hasattr(T, "config_review") else []:
            self.assertNotIn("(null)", json.dumps(f))
        import inspect
        self.assertNotIn("daily cap (null)", inspect.getsource(T.review_pacing))

    def test_collective_language_codes_in_words(self):
        self.assertEqual(S.lang_name("cpe"), "an English-based creole (likely a wrong tag)")
        self.assertIn("English-based creole", S.lang_problem_words("audio is cpe; wanted English")[1])
        self.assertEqual(S.lang_name("eng"), "English")

    def test_rank_place_refusal_names_what_it_takes(self):
        w = S.rank_place_refusal({"do": "up", "instance": "radarr", "key": "prof", "from": "organize"})
        self.assertIn("from=preferences", w)

    def test_style_names_snapshot(self):
        import inspect
        self.assertIn("tuple(STYLE_NAMES)", inspect.getsource(T.variant_of))

    def test_health_group_row_has_words_for_every_app(self):
        ms = [{"id": f"health:{n}:h:DownloadClientStatusCheck", "area": "health", "library": n,
               "what": "DownloadClientStatusCheck", "detail": "All download clients are unavailable", "fix": f"Open {n}",
               "gspec": {"id": "health:-:same:abc", "kind": "libraries", "fix": S.HEALTH_GROUP_FIX}}
              for n in ("radarr", "sonarr", "lidarr")]
        out = S.fix_group_rows(ms, {}, lambda g: None)
        g = out[0]
        self.assertEqual(g["members"], [m["id"] for m in ms])
        self.assertIn("in 3 libraries", g["what"])
        self.assertEqual(g["fix"], S.HEALTH_GROUP_FIX)
        self.assertTrue(all(m.get("info") for m in ms))        # counted once, in the group row

    def test_legacy_loop_kind_is_filed(self):
        self.assertEqual(S.loop_kind([], {"legacy": True, "change": "down"}), "legacy")
        self.assertIn("Probably fine", S.FILED_LOOP_LEGACY)

    def test_keep_title_has_no_target_line(self):
        res = {"app": "sonarr", "instance": "sonarr", "id": 650, "title": "Northwind Harbor", "upgrades": False,
               "cutoff": "HDTV-1080p", "cutoff_score": 3700, "profile_top": 6000,
               "seasons": [{"season": 1, "monitored": True, "episodes": 2, "files": 2}],
               "episodes": [{"id": 1, "season": 1, "episode": 1, "has_file": True, "monitored": True,
                             "air": "2001-01-01T00:00:00Z", "score": 100, "cutoff_unmet": True},
                            {"id": 2, "season": 1, "episode": 2, "has_file": True, "monitored": True,
                             "air": "2001-01-08T00:00:00Z", "score": 100, "cutoff_unmet": True}],
               "files": []}
        h = S.render_seasons(res, "/title?lib=sonarr&id=650")
        self.assertNotIn("not at target yet", h)
        h2 = S.render_seasons(dict(res, upgrades=True), "/title?lib=sonarr&id=650")
        self.assertIn("not at target yet", h2)


class Preferences(unittest.TestCase):
    def test_copy_words(self):
        w = S.prefs_copy_words({"name": "Lossless", "kind": "variant", "unlisted": True})
        self.assertIn("Not in this library's per-title copies", w)
        self.assertIn("this library scores",
                      S.prefs_copy_words({"name": "All", "kind": "other_base", "scored": True}))
        h = S._prefs_copies({"audited": True, "copies": [
            {"name": "Standard", "kind": "base", "until": 3700, "titles": 141, "profile": "HD-1080p"},
            {"name": "All", "kind": "other_base", "until": None, "titles": 34, "scored": False}]})
        self.assertIn("titles with a file", h)
        self.assertIn("Standard (HD-1080p)", h)
        self.assertIn("its own settings", h)


if __name__ == "__main__":
    unittest.main()
