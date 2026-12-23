"""1.0.9 item 16: a count never stands alone. The sidebar badges, the Status Tasks tile and the Apps summary each say
(or list) which items they count"""
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import _testenv  # noqa: E402,F401
import arrtool as T  # noqa: E402
import service as S  # noqa: E402
import test_container as C  # noqa: E402


class Words(unittest.TestCase):
    def test_named_count_words(self):
        self.assertEqual(S.named_count_words(2, "job failing", "jobs failing", ["Audit", "Verify"]),
                         "2 jobs failing: Audit, Verify")
        self.assertEqual(S.named_count_words(1, "job failing", "jobs failing", []), "1 job failing")
        many = [f"j{i}" for i in range(11)]
        self.assertEqual(S.named_count_words(11, "x", "xs", many, cap=3), "11 xs: j0, j1, j2 and 8 more")

    def test_look_names_match_look_count(self):
        probs = [("unreachable", "2 not reachable"), ("i-radarr4k", "radarr4k: 2 warnings"),
                 ("prowlarr", "Prowlarr: 1 problem"), ("/indexers#health", "2 indexers to look at")]
        names = S.look_names(probs, ["sonarr", "sonarr-anime"])
        self.assertEqual(names, ["sonarr", "sonarr-anime", "radarr4k", "Prowlarr", "Indexers"])
        self.assertEqual(len(names), S.look_count(probs, ["sonarr", "sonarr-anime"]))
        self.assertEqual(S.look_names([("unreachable", "x")], []), ["a library not reachable"])

    def test_indexer_names(self):
        rep = {"prowlarr": {"indexer_health": {"rows": [
            {"name": "Good", "enable": True, "flags": []},
            {"name": "Slow", "enable": True, "flags": ["failing"]},
            {"name": "Off", "enable": False, "flags": ["failing"]},
            {"name": "Held", "enable": True, "flags": [], "disabled_till": "2026-12-18"}]}}}
        self.assertEqual(S.indexers_to_look_names(rep), ["Slow", "Held"])
        self.assertEqual(len(S.indexers_to_look_names(rep)), S.indexers_to_look(rep))
        self.assertEqual(S.indexers_to_look_names(None), [])


class Sidebar(unittest.TestCase):
    def test_badges_say_their_own_words(self):
        nav = S.nav_html("/", 0, {"/system/tasks": (2, "bad", "2 jobs failing: Library audit, Config check"),
                                  "/apps": (1, "warn", "1 thing to look at on Apps: radarr4k")})
        self.assertIn("title='2 jobs failing: Library audit, Config check'", nav)
        self.assertIn("<span class=sr>1 thing to look at on Apps: radarr4k</span>", nav)
        # the closed System group's sum says which pages it adds up
        # owner, 2026-12-19: the red sum is the red pages only; the amber one follows "Also:"
        self.assertIn("title='2 in System to look at: 2 jobs failing: Library audit, Config check. Also: 1 thing to "
                      "look at on Apps: radarr4k'", nav)

    def test_plain_words_without_names(self):
        nav = S.nav_html("/", 0, {"/system/tasks": (1, "bad")})
        self.assertIn("title='1 job failing'", nav)


class StatusTasksTile(unittest.TestCase):
    def test_scheduled_names_the_jobs(self):
        jobs = {"audit": {"enabled": True, "rc": 0, "last": "2026-12-10T03:00:00", "summary": "ok"},
                "verify": {"enabled": True, "rc": 0, "last": "2026-12-10T03:00:00", "summary": "ok"},
                "fleet": {"enabled": False}}
        h = S.status_tiles({"jobs": jobs, "strip": {}}).replace("\xa0", " ")  # no-break spaces in a tile line (review 3, A2) read as spaces
        want = f"2 reports on: {S.job_label('audit')[0]}, {S.job_label('verify')[0]}"
        self.assertIn(S._e(want), h)
        self.assertNotIn(S.job_label("fleet")[0] + "<", h)

    def test_more_than_three_failing_named_on_hover(self):
        names = ["audit", "verify", "fleet", "drift"]
        jobs = {n: {"enabled": True, "rc": 2, "last": "2026-12-10T03:00:00", "summary": "x"} for n in names}
        h = S.status_tiles({"jobs": jobs, "strip": {}}).replace("\xa0", " ")  # no-break spaces in a tile line (review 3, A2) read as spaces
        self.assertIn("4 failing", h)
        # whole names, then the rest counted (code review 2, 10: the exact line, two names and "+2 more")
        self.assertIn("<span>" + S._e(f"{S.job_label('audit')[0]}, {S.job_label('drift')[0]} +2 more") + "</span>", h)
        self.assertIn(S._e("Failing: " + ", ".join(S.job_label(n)[0] for n in sorted(names))), h)


class AppsSummary(unittest.TestCase):
    def test_libraries_counted_with_a_link_to_the_table(self):
        h = S.apps_summary_html([("i-radarr4k", "radarr4k: 2 warnings"), ("i-sonarr", "sonarr: 1 warning")], {})
        self.assertIn("2 Radarr/Sonarr libraries with something to look at", h)
        # 1.1.2 (F5-5): the table below names and tags each library, so the summary counts them and links there,
        # with no bare list of names
        self.assertIn("<a href='#arrs'>Radarr and Sonarr ↓</a>", h)
        self.assertNotIn("sc-chips", h)
        self.assertNotIn("radarr4k", h)


class Badges(C.ServiceBase):
    def test_failing_badge_names_the_jobs(self):
        svc = self.service(jobs={"audit": {"every_hours": 24}})
        svc.jobs["audit"] = {"rc": 2, "summary": "x"}
        b = svc.nav_state()["badges"]["/system/tasks"]
        self.assertEqual(b[:2], (1, "bad"))
        self.assertEqual(b[2], "1 job failing: " + S.job_label("audit")[0])

    def test_changes_badge_counts_planned_changes(self):
        svc = self.service(jobs={})
        svc.plan_result = {"rc": 0, "at": "2026-12-10T03:00:00", "changes": "3 change(s) planned"}
        svc.apply_result = {}
        svc.plan_tool_moved = lambda: False
        svc.after_update = lambda: None
        self.assertEqual(svc.changes_badge(), (3, "warn", "3 changes planned, not applied yet: the plan's summary on "
                                                         "Changes lists them", "/changes"))

    def test_a_plan_of_changes_all_unstaged_is_no_badge(self):
        """1.1.3 (D-01): the menu said "19 changes planned, not applied yet" while Changes said nothing to apply"""
        svc = self.service(jobs={})
        svc.plan_tool_moved = lambda: False
        svc.after_update = lambda: None
        svc.pending_edits = lambda: []
        svc.plan_result = {"rc": 0, "at": "2026-12-10T03:00:00", "changes": "19 change(s) planned",
                           "edits": [{"kind": "score", "instance": "radarr", "key": "sev", "value": 5400}]}
        svc.apply_result = {}
        self.assertIsNone(svc.changes_badge())
        cs = {"edits": [], "plan": dict(svc.plan_result, stale=True)}
        self.assertIn("nothing to apply", S.top_answer(cs, cs["plan"], None, S.plan_freshness(cs, cs["plan"]), "")[1])
        svc.plan_result["config_moved"] = True                      # the settings changed too: still a step to do
        self.assertIn("out of date", svc.changes_badge()[2])
        svc.plan_result.pop("config_moved")
        svc.after_update = lambda: {"plan": True}                   # an update's own step still shows
        self.assertIn("updated to", svc.changes_badge()[2])

    def test_changes_badge_one_step_says_so(self):
        svc = self.service(jobs={})
        svc.plan_result = {}
        svc.after_update = lambda: {"plan": True}
        n, _c, words, href = svc.changes_badge()
        self.assertEqual(href, "/changes")   # 1.1.2 (S02-R2-10)
        self.assertEqual(n, 1)
        self.assertEqual(words, f"1 step to do: updated to {T.VERSION}, so run plan, then Apply if it finds changes")


if __name__ == "__main__":
    unittest.main()
