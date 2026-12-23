"""`docs/screenshots/make.py --unraid --big --out-of-step`: a real server on a bad morning, the layout check's
"realistic" demo. Every Managed library is out of step with the plan, the two read-only movie libraries are down and
import-check stopped twice on one library's long exact error; Status, Tasks and To fix render with the long
per-library lists the service words for them (backlog 36). And the demo's file and upgrade scores are worked out the
way arrtool scores a file, bonuses included, not the bare rank score (backlog 28)."""
import json
import os
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import _testenv  # noqa: E402,F401  each test starts clean (tests/_testenv.py)
from _bigdemo import M, big_demo, get, text  # noqa: E402

T = M.T

DEMO = None
README = {}         # the README demo's scores, taken before the big demo is built (both share make.py's tables)


def _readme_scores():
    with big_demo(state=None, unraid=False, big=False) as d:
        with open(os.path.join(d.svc.state_dir, "upgrades.json")) as fh:
            ups = json.load(fh)
        heat = next(r for r in M.ALL_FILES if r["lib"] == "radarr" and r["item"] == 1)
        README.update(heat=dict(heat), heat_now=M.demo_score("radarr", os.path.basename(heat["path"]), heat["size"],
                                                             None),
                      upgrades=ups)


def setUpModule():
    global DEMO
    _readme_scores()
    DEMO = big_demo(out_of_step=True)


def tearDownModule():
    DEMO.close()


class OutOfStep(unittest.TestCase):
    def test_nothing_started_or_dialed(self):
        self.assertEqual(DEMO.spawned, [])
        self.assertEqual(DEMO.dialed, [])

    def test_the_jobs_ran_through_the_service(self):
        jobs = DEMO.svc.jobs
        for n in ("verify", "drift", "import-check"):
            self.assertEqual(jobs[n]["rc"], 1, n)
        self.assertEqual(jobs["import-check"]["fails"], 2)          # two in a row: its problem is open
        self.assertIn("verify failed", DEMO.svc.problems)
        self.assertIn("job failed: import-check", DEMO.svc.problems)
        self.assertTrue(DEMO.svc.sweep.get("blocked"))               # the failed check holds the upgrade search

    def test_status_broken_now_names_the_libraries(self):
        st, page = get(DEMO.port, "/")
        self.assertEqual(st, 200)
        t = text(page)
        # 1.0.10 (35): one library a line under one lead, its name and how many changes are not applied
        self.assertIn("These libraries don't match the plan yet:", t)
        for n, k in (("radarr", 48), ("radarr-anime", 17), ("radarr-classics", 29), ("radarr-kids", 12)):
            self.assertIn(f"{n} {k} changes not applied", t)
        self.assertIn("database disk image is malformed", t)

    def test_tasks_show_the_failed_rows(self):
        st, page = get(DEMO.port, "/system/tasks")
        self.assertEqual(st, 200)
        t = text(page)
        self.assertIn("sonarr-daily-news-and-talk: GET /api/v3/episodefile?seriesId=3007: HTTP 500", t)
        self.assertIn("radarr-anime: 17 formats or scores differ from what Optimizearr set", t)

    def test_to_fix_problems_carry_the_long_lists(self):
        for path in ("/fix", "/fix?area=problem", "/fix?area=drift"):
            st, page = get(DEMO.port, path)
            self.assertEqual(st, 200, path)
        t = text(get(DEMO.port, "/fix?area=problem")[1])
        # 1.1.2 (batch C): Broken now is Status' own list, so the same lead and one library a line as Status
        self.assertIn("These libraries don't match the plan yet:", t)
        self.assertIn("radarr-classics 29 changes not applied", t)                                  # a line each
        self.assertIn("database disk image is malformed", t)
        t = text(get(DEMO.port, "/fix?area=drift")[1])
        self.assertIn("radarr-classics: 29 formats or scores differ from what Optimizearr set", t)

    def test_the_lines_are_arrtools_shapes(self):
        ans = M.out_of_step_lines()
        verify = ans["verify"][1]
        fails = [x for x in verify if x.startswith("  FAIL  ")]
        self.assertEqual(len(fails), len(M.OOS_RADARR) + len(M.OOS_SONARR))
        self.assertTrue(verify[-1].startswith("VERIFY FAILED - the sweep is locked. Why: radarr: live differs"))
        self.assertEqual(sum(1 for x in verify if x.startswith("  note  ") and "(Read only) was not read" in x), 2)
        drift = ans["drift"][1]
        self.assertIn("DRIFT:", drift)
        self.assertEqual(sum(1 for x in drift if "another tool is probably writing" in x), 2)
        # every Managed library of the big demo, and only those, is out of step
        managed = sorted(n for n, i in DEMO.svc.cfg["instances"].items() if i.get("mode") != "protect")
        self.assertEqual(sorted(M.OOS_RADARR + M.OOS_SONARR), managed)


class Scores(unittest.TestCase):
    """file and upgrade scores as arrtool works them out (backlog 28)"""

    def test_file_scores_are_arrtools_own(self):
        model = M.SCORE_MODEL[0]
        for lib in ("radarr", "sonarr", "radarr-classics"):
            rows = [r for r in M.ALL_FILES if r["lib"] == lib][::97][:40]
            snap = [{"name": os.path.basename(r["path"])[:-4], "file": os.path.basename(r["path"]), "scene": True,
                     "group": os.path.basename(r["path"])[:-4].rsplit("-", 1)[-1], "size": r["size"], "res": 1080,
                     "profile": "1080p"} for r in rows]
            want = [sc for _label, sc, _p in T.ladder_file_scores(model, lib, snap)]
            self.assertEqual([r["score"] for r in rows], want, lib)

    def test_bonuses_show_not_the_bare_rank(self):
        radarr = [r["score"] for r in M.ALL_FILES if r["lib"] == "radarr"]
        # an x264 Tier 1 file is not a bare 1800, an x265 Prof one not a bare 5200
        self.assertNotIn(1800, radarr)
        self.assertNotIn(5200, radarr)
        # the LEGACY264HQ label scores on radarr-classics (its hq_label is on)
        hq = {r["score"] for r in M.ALL_FILES if r["lib"] == "radarr-classics" and "LEGACY264HQ" in r["path"]}
        self.assertTrue(hq and min(hq) > 2000, hq)

    def test_upgrade_scores_agree_with_their_change(self):
        with open(os.path.join(DEMO.svc.state_dir, "upgrades.json")) as fh:
            rep = json.load(fh)
        for lib, v in rep["instances"].items():
            for r in v["recent"]:
                if "old_score" not in r:
                    continue
                want = "up" if r["score"] > r["old_score"] else "down" if r["score"] < r["old_score"] else "same"
                self.assertEqual(r["change"], want, (lib, r["release"]))


class DefaultDemoScores(unittest.TestCase):
    def test_the_readme_demo_scores_with_bonuses_too(self):
        self.assertEqual(README["heat"]["score"], README["heat_now"])
        self.assertNotEqual(README["heat"]["score"], 5200)
        radarr = README["upgrades"]["instances"]["radarr"]
        for r in radarr["recent"]:
            if r.get("old_score") is not None:
                want = "up" if r["score"] > r["old_score"] else "down" if r["score"] < r["old_score"] else "same"
                self.assertEqual(r["change"], want, r["release"])
        self.assertEqual([c["change"] for c in radarr["flagged"][0]["chain"]], ["up", "down", "same"])
        for c in radarr["flagged"][0]["chain"][1:]:
            if c["change"] == "same":
                self.assertEqual(c["score"], c["old_score"])
            else:
                self.assertLess(c["score"], c["old_score"])


if __name__ == "__main__":
    unittest.main()
