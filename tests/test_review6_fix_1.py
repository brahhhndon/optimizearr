"""1.1.0 screenshot review, round 6 (review6-fix-1: F1, numbers and states, of the combined list): one page must not
contradict another. The score thresholds Apply sets (Organize's "after Apply" cutoff) on Profiles too; the sidebar's
upgrade search held, not error; the phone's To fix count; every Broken now row on To fix; the Tasks and Schedule job
counts; and the rest of F1. Checked on the demo (docs/screenshots/make.py, served in this process: tests/_bigdemo.py)
and on the functions behind it."""
import os, re, sys, unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
sys.path.insert(0, HERE)
import _testenv  # noqa: E402,F401  each test starts clean (tests/_testenv.py)
import service as S  # noqa: E402
from _bigdemo import big_demo, get, text  # noqa: E402

DEMO = BROKEN = None
PAGES = {}


def setUpModule():
    global DEMO, BROKEN
    DEMO = big_demo(state=None, unraid=False, big=False)
    BROKEN = big_demo(state=None, unraid=False, big=False, broken=True)


def tearDownModule():
    for d in (DEMO, BROKEN):
        if d:
            d.close()


def page(path, broken=False):
    key = (path, broken)
    if key not in PAGES:
        st, h = get((BROKEN if broken else DEMO).port, path)
        assert st == 200, (path, st)
        PAGES[key] = h
    return PAGES[key]


class Thresholds(unittest.TestCase):
    """1: Organize said the next Apply sets radarr's 1080p · Efficient cutoff 4,800 → 2,200 (true: arrtool's
    profile_target sets the Efficient copy's own cutoff); Profiles showed 4,800 and didn't count it"""

    def test_one_function_for_both_pages(self):
        variants = {"Efficient": {"thresholds": {"cutoffFormatScore": 2200}}, "Keep": None}
        th = {"minFormatScore": -1000, "cutoffFormatScore": 5600, "minUpgradeFormatScore": 100}
        self.assertEqual(S.profile_apply_thresholds(th, variants, "1080p · Efficient")["cutoffFormatScore"], 2200)
        self.assertEqual(S.profile_apply_thresholds(th, variants, "1080p")["cutoffFormatScore"], 5600)
        self.assertEqual(S.profile_apply_thresholds(th, variants, "1080p · Keep"), th)
        self.assertEqual(S.profile_apply_thresholds(None, None, "x"), {})

    def test_threshold_changes_only_in_a_scored_profile(self):
        lb = {"mode": "tiered", "score_profiles": ["1080p"], "thresholds": {"cutoffFormatScore": 5600,
                                                                          "minFormatScore": -1000},
              "variants": {"Efficient": {"thresholds": {"cutoffFormatScore": 2200}}}}
        eff = {"name": "1080p · Efficient", "until_score": 4800, "min_score": -1000}
        self.assertEqual(S.profile_threshold_changes(lb, eff), [(2200, "until_score", "Upgrade until score")])
        self.assertEqual(S.profile_threshold_changes(lb, {"name": "1080p", "until_score": 5600, "min_score": 0}),
                         [(-1000, "min_score", "Min score")])
        self.assertEqual(S.profile_threshold_changes(dict(lb, mode="protect"), eff), [])
        self.assertEqual(S.profile_threshold_changes({k: v for k, v in lb.items() if k != "thresholds"}, eff), [])
        lb["live"] = {"quality": [eff]}
        self.assertIn(("1080p · Efficient", "Upgrade until score", "4,800", "2,200"), S.profile_tool_changes(lb))

    def test_profiles_says_what_organize_says(self):
        org, prof = page("/tiers/organize?lib=radarr"), page("/profiles")
        self.assertIn("Radarr/Sonarr has 4,800 today. The next Apply sets 2,200.", text(org))
        self.assertIn("radarr 1080p · Efficient: upgrade until score 4,800 → 2,200", text(prof))
        self.assertIn("data-label='Upgrade until score' class=num data-count-after='2200'><div class=v>4,800"
                      "<div class=mut>→ 2,200 on Apply</div>", prof)
        self.assertIn("<section id='lib-radarr' class=fold data-count-settings='4' data-count-entries='3'>", prof)
        self.assertIn("radarr Radarr · Managed · 4 settings change on the next Apply", text(prof))


class UpgradeSearchHeld(unittest.TestCase):
    """2: a failed config check holds the upgrade search: the sidebar says held (amber), as Tasks does"""

    def test_foot_row(self):
        self.assertEqual(S.nav_foot_rows({"sweep": "held"})[0], {"h": "/search#sweep", "d": "warn",
                                                                 "t": "Upgrade search: held"})
        self.assertEqual(S.nav_foot_rows({"sweep": "error"})[0]["d"], "bad")

    def test_broken_demo(self):
        h = page("/", True)
        self.assertIn("<i class='dot warn' aria-hidden=true></i>Upgrade search: held</a>", h)
        self.assertNotIn("Upgrade search: error", h)
        self.assertIn("held Held: the config check failed, so the upgrade search waits until it passes.",
                      text(page("/system/tasks", True)))


class PhoneFixCount(unittest.TestCase):
    """3: the phone's To fix count is the red broken-now count, never broken + more added up (22)"""

    def test_spec(self):
        self.assertEqual(S.menu_fix_spec(None, {"fix_split": (11, 11)}),
                         {"n": 11, "c": "bad", "w": "11 broken now, 11 more problems"})
        self.assertEqual(S.menu_fix_spec(None, {"fix_split": (0, 5)})["n"], 5)
        self.assertEqual(S.menu_fix_spec(None, {"fix_split": (0, 0)}), None)

    def test_broken_demo(self):
        h = page("/", True)
        self.assertIn("<a class='mfix bad' href='/fix' title='11 broken now, 11 more problems'><span aria-hidden=true>"
                      "11</span>", h)


class BrokenNowWhole(unittest.TestCase):
    """4: To fix lists every Broken now row, as Status does (the cut one held the upgrade search)"""

    def test_broken_demo(self):
        t = text(page("/fix", True))
        self.assertIn("Broken now (11)", t)
        self.assertIn("Config check failed", t)
        self.assertNotIn("Showing 10 of 11", t)


class JobCounts(unittest.TestCase):
    """5: Tasks' Writers chip counts the jobs its Writers headings list; the upgrade search, a writer with its own
    card, is named where Tasks counts the writers; Status, Tasks and Schedule say one number of jobs on"""

    def test_tasks(self):
        t = text(page("/system/tasks"))
        self.assertIn("Writers: they change things 8 Off", t)
        self.assertIn("Writers: they change things · 3 jobs · the upgrade search has its own card above", t)
        self.assertIn("Writers: they change things · 5 jobs", t)
        self.assertIn("The upgrade search isn't counted in these: it has its own card. Settings → Schedule lists it "
                      "with the writers.", t)

    def test_writers_filter_counts_by_heading(self):
        x = (0, 0, "mover-pause", {}, "ok", "")
        self.assertTrue(S.tasks_filter_ok("writers", x, False))
        self.assertFalse(S.tasks_filter_ok("writers", x, False, set()))   # waits for its app: Needs an app first

    def test_jobs_on_agree(self):
        on = re.search(r"<p class=mut data-count-on='(\d+)'>(\d+) jobs on</p>", page("/system/tasks"))
        self.assertEqual(on.group(1), on.group(2))
        self.assertIn(f"data-count-on='{on.group(1)}'><span>Tasks</span>", page("/"))
        sched = page("/settings?tab=schedule")
        self.assertIn("<span class='mut scnt' data-count-on='4' data-count-jobs='9'>4 of 9 on", sched)


class QueueCounts(unittest.TestCase):
    """6: a grab loop is a title, not a download: its chip says so, and the demo's queue check counts Queue's 8"""

    def test_queue(self):
        h = page("/queue")
        self.assertIn("Grab loops: titles <b>1</b>", h)
        self.assertIn("Titles grabbed 3 or more times in the last days without an import. These are not downloads "
                      "in the queue now, so the count at the top leaves them out.", text(h))
        self.assertIn("8 downloads:", text(h))
        self.assertIn("Queue OK (8 of 25)", text(page("/search")))


class AppsToLookAt(unittest.TestCase):
    """7: Status' Apps tile counts what its line lists (an app's thing and a flagged indexer), as the side menu's
    Apps and Indexers badges and Apps' summary do"""

    def test_status_tile(self):
        h = page("/")
        self.assertIn("data-count-look='2'><span>Apps</span><b>2 to look at</b>", h)
        self.assertIn("<p data-count-look='2'>", page("/apps"))


class PlacedGroups(unittest.TestCase):
    """8: a group an Apply placed after the new-groups check ran is filed as placed, never "to do" again"""

    def test_applied_demo(self):
        with big_demo(state="applied", unraid=False, big=False) as d:
            st, h = get(d.port, "/fix?tab=suggestions")
            t = text(h)
            self.assertIn("New release groups to place (1)", t)
            self.assertIn("PixelForge Placed in x264 Tier 2 by an Apply after this check ran. The next check leaves "
                          "it out.", t)
            self.assertEqual(d.svc.placed_groups().get("pixelforge"), "x264 Tier 2")
            st, h = get(d.port, "/")
            self.assertIn("17 to decide", text(h))


class ProfilesAgree(unittest.TestCase):
    """9: the demo's libraries have the copies their config asks for, so Ranks' columns, Profiles and the plan's
    profiles agree; two profiles are both"""

    def test_both(self):
        self.assertEqual(S.wiz_map_scores([["a", 1, 1], ["b", 1, 1]]), ["1 in both profiles"])
        self.assertEqual(S.wiz_map_scores([["a", 1, 1], ["b", 1, 1], ["c", 1, 1]]), ["1 in all 3 profiles"])

    def test_demo(self):
        prof = text(page("/profiles"))
        for p in ("1080p · Keep", "1080p · Lossless", "1080p · Efficient"):
            self.assertIn(p, prof)
        cols = re.findall(r"<th[^>]*>(Standard|Efficient|Lossless|Keep) ", page("/tiers"))
        self.assertEqual(cols, ["Standard", "Efficient", "Lossless", "Keep"])
        self.assertNotIn("in all 2 profiles", text(page("/wizard?map=1")))


if __name__ == "__main__":
    unittest.main()
