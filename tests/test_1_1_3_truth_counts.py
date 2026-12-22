"""1.1.3 (the owner, 2026-12-22): To fix's lists that need nothing from the owner stay, with their buttons, and no number
counts them: one rule (fix_row_fact) for the badge, the tabs, Status, the weekly report, alerts and the title page.
Offline; made-up titles only."""
import os, re, sys, unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, ROOT)
sys.path.insert(0, HERE)
import _testenv  # noqa: E402,F401  each test starts clean (tests/_testenv.py)
import arrtool as T  # noqa: E402
import service as S  # noqa: E402
import test_container as C  # noqa: E402
from test_fixhub import wj  # noqa: E402


def done(n):
    return [{"item": 100 + i, "title": f"Made Up {i}", "year": 2001, "season": None, "profile": "1080p", "until": 5600,
             "score": 5600, "files": 1, "quality": "Bluray-1080p", "cutoff_quality": "Bluray-1080p"} for i in range(n)]


def held(item, guard):
    return {"instance": "radarr", "app": "radarr", "id": item, "title": f"Held {item}", "year": 2002, "season": "",
            "guard": guard, "why": "a reason", "holds": [[guard, "a reason"]], "files_fp": f"{item:016x}", "files_n": 1,
            "files_names": ["x.mkv"]}


class NotCounted(C.ServiceBase):
    def svc(self, blocked=False, n=30):
        svc = self.service(jobs={})
        wj(svc.state_dir, T.MONITOR_REVIEW_FILE, {"at": "x", "instances": {"radarr": {"app": "radarr", "low": [],
                                                                                      "done": done(n)}}})
        wj(svc.state_dir, T.SWEEP_PREVIEW_FILE, {"at": "x", "rows": [held(1, "handpicked")]
                                                 + ([held(2, "blocked")] if blocked else [])})
        return svc

    def test_every_number_leaves_them_out(self):
        svc = self.svc()
        items = svc.fix_items()
        self.assertEqual(len([i for i in items if i["area"] in ("at-quality", "held")]), 31)
        self.assertEqual(svc.fix_counts(), {})
        self.assertEqual(S.fix_tab_numbers(items)[4]["suggestions"], 0)
        self.assertEqual(S.decide_count(svc.fix_counts()), 0)
        self.assertEqual(svc.fix_area_tally(("at-quality",))["at-quality"], {"rows": 30, "notes": 30})
        self.assertEqual(svc.status()["to_fix"], {})
        svc.fix_seen = {"ids": ["x:-:y"], "at": "2026-12-01T00:00:00"}
        self.assertEqual(svc.fix_scan(), [])                      # and never "new on To fix"

    def test_the_lists_and_their_buttons_stay_under_a_plain_label(self):
        svc = self.svc()
        S.PAGE_AUTH_FN = lambda: True
        items = svc.fix_items()
        h = S.render_fix(items, tab="suggestions")
        self.assertIn("Good to know, not counted", h)
        self.assertIn("At your quality and still monitored <span class=mut>(30 not counted)", h)
        self.assertNotIn("No suggestions right now", h)
        self.assertIn("Unmonitor the ticked", S.render_fix(items, area="at-quality"))
        self.assertIn("class=bsel", S.render_fix(items, area="at-quality"))
        self.assertEqual(len(S.fix_review_rows(items, "at-quality")), 30)     # its own page's review
        self.assertEqual(S.fix_review_rows(items, "suggestions"), [])         # never in the tab's "Review all"
        self.assertNotIn("Made Up 3", S.render_fix([dict(i, new=True) for i in items], tab="new").split("<main")[1])

    def test_a_held_file_scored_as_blocked_needs_the_owner(self):
        svc = self.svc(blocked=True)
        self.assertEqual(svc.fix_counts(), {"held": 1})
        h = S.render_fix(svc.fix_items(), area="held")
        self.assertIn("(1 to do, 1 not counted)", h)

    def test_they_come_last(self):
        svc = self.svc(n=250)
        order = sorted(("at-quality", "held", "hdr"), key=lambda a: S.fix_area_rank("suggestions", a, {"hdr": 1}))
        self.assertEqual(order[0], "hdr")
        a = S.fix_answer_counts(svc.fix_items(), "at-quality")
        self.assertEqual((a["chip"], a["head"]), (None, "250 not counted"))

    def test_a_title_page_doesnt_say_needs_you_for_them(self):
        row = {"area": "at-quality", "what": "x"}
        self.assertFalse(S.title_state({"app": "radarr"}, {"fix": [row]})["needs"])
        self.assertTrue(S.title_state({"app": "radarr"}, {"fix": [row, {"area": "loops"}]})["needs"])

    def test_every_area_is_a_real_one(self):
        self.assertLessEqual(S.FIX_FACT_AREAS, set(S.FIX_AREAS))
        self.assertIsNone(re.search("costs searches", S.MONITOR_DONE_FIX))


if __name__ == "__main__":
    unittest.main()
