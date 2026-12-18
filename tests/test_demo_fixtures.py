"""Round 26, batch L: the README demo's fixtures agree with themselves (docs/screenshots/make.py). The staged plan's
log, counts and per-library folds come from one plan; a queue row opens its own title; a series library's Wanted
lists episodes; Why not follows the title's own files; the rename preview is the title's own files; the Upgrades
flags use arrtool's words; captures take the page's reduced-motion rules; --jellyfin says it needs --big."""
import inspect
import json
import os
import re
import sys
import unittest
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import _testenv  # noqa: E402,F401  each test starts clean (tests/_testenv.py)
from _bigdemo import M, big_demo, get, text  # noqa: E402

DEMO = None


def setUpModule():
    global DEMO
    DEMO = big_demo(state=None, unraid=False, big=False)


def tearDownModule():
    DEMO.close()


class StagedPlan(unittest.TestCase):
    def plan(self):
        pr = DEMO.svc.plan_result
        with open(pr["file"]) as fh:
            return pr, json.load(fh)

    def test_log_and_counts_come_from_the_plan(self):
        pr, plan = self.plan()
        counts = {n: M.T.count_ops(v["ops"]) for n, v in plan["instances"].items()}
        total, libs = sum(counts.values()), sum(1 for k in counts.values() if k)
        self.assertEqual((total, libs), (7, 3))
        self.assertTrue(pr["changes"].startswith(f"{total} change(s) planned across {libs} instance(s)"))
        with open(os.path.join(DEMO.svc.state_dir, "logs", "plan.log")) as fh:
            log = fh.read()
        for n, v in plan["instances"].items():
            self.assertIn(M.T.describe(v["ops"]).strip(), log)          # every library's lines, renames too
        self.assertIn("UPDATE CF   'x265 Sev' -> 'x265 SEV'", log)
        self.assertIn("PROFILE     '1080p · Efficient'", log)
        self.assertIn("===== sonarr-anime (sonarr, Managed)", log)
        self.assertIn(pr["changes"], log)

    def test_changes_page_says_one_number(self):
        words = text(get(DEMO.port, "/changes")[1])
        self.assertIn("7 changes ready in 3 libraries", words)
        self.assertIn("7 changes planned in 3 libraries.", words)       # step 2 (round 26 E/F: plan_total_words)
        self.assertNotIn("5 change", words)


class TitlesMatch(unittest.TestCase):
    def test_queue_row_opens_its_own_title(self):
        with open(os.path.join(DEMO.svc.state_dir, "queue-clean.json")) as fh:
            rows = json.load(fh)["rows"]
        for r in rows:
            if r.get("movieId"):
                self.assertEqual(M._title_info(r["instance"], r["movieId"])["title"], r["title"], r)
            if r.get("seriesId") and r["instance"] == "sonarr":
                self.assertEqual(M._title_info(r["instance"], r["seriesId"])["title"], r["title"], r)

    def test_series_wanted_lists_episodes_of_its_own_series(self):
        w = M.wanted("sonarr")
        for row in w["missing"]["rows"] + w["cutoff"]["rows"]:
            self.assertIsNotNone(row["season"], row)
            self.assertIsNotNone(row["episode"], row)
            self.assertIn(row["item"], M.SHOW)
            self.assertEqual(M.SHOW[row["item"]][1], row["title"])
        miss = w["missing"]["rows"][0]
        ep = next(e for e in M._title_info("sonarr", miss["item"])["episodes"]
                  if (e["season"], e["episode"]) == (miss["season"], miss["episode"]))
        self.assertFalse(ep["has_file"])                     # the title page shows that episode missing too
        self.assertTrue(M.wanted("sonarr-anime")["cutoff"]["rows"])      # its count has a row to show
        self.assertNotIn("Spirited Away", json.dumps(w))
        self.assertIn("Spirited Away", json.dumps(M.wanted("radarr")))

    def test_why_not_follows_the_files(self):
        sev = M.why_not_for(M._title_info("sonarr", 103), 1)["titles"][0]
        self.assertTrue(sev["file"].endswith("x265-Prof.mkv"))
        self.assertNotIn("x264", [t["lane"] for t in sev["targets"]])
        self.assertEqual(sev["profile_best"], 5200)
        self.assertEqual([t["lane"] for t in sev["targets"]], ["missing"])     # S01E07 has no file
        self.assertEqual(sev["targets"][0]["season"], 1)
        # its lowest episode's score as arrtool scores the file (the x265 Prof rank and its bonuses)
        low = min(f["score"] for f in M._title_info("sonarr", 103)["files"] if f["season"] == 1)
        self.assertGreaterEqual(low, 5200)
        self.assertIn(f"season 1: no x264 episodes; its lowest episode scores {low:,}", sev["notes"][0])
        words = text(get(DEMO.port, "/why-not?title=Severance&season=1")[1])
        self.assertIn("monitored, released, no file (1 episode(s))", words)
        self.assertNotIn("x264 file", words)
        tdk = M.why_not_for(M._title_info("radarr", 7))["titles"][0]
        self.assertTrue(re.search(r"x264-\w+\.mkv\Z", tdk["file"]))
        self.assertEqual([(t["lane"], t["season"]) for t in tdk["targets"]], [("x264", "")])

    def test_rename_preview_is_the_titles_own_files(self):
        rows = M.demo_preview("rename", ["--do=rename", "--instance=radarr", "--item=17"])["files"]
        self.assertEqual(len(rows), 1)
        self.assertTrue(rows[0]["old"].startswith("Drive.2011."), rows)
        self.assertTrue(rows[0]["new"].startswith("Drive (2011) ["), rows)
        self.assertNotIn("Gladiator", json.dumps(rows))
        ids = {f["id"] for f in M._title_info("radarr", 17)["files"]}
        self.assertEqual({r["file"] for r in rows}, ids)
        eps = M.demo_preview("rename", ["--do=rename", "--instance=sonarr", "--item=103", "--season=2"])["files"]
        self.assertTrue(eps and all(r["old"].startswith("Season 02/Severance.S02") for r in eps), eps)
        self.assertTrue(all(" - S02E" in r["new"] for r in eps))


class Words(unittest.TestCase):
    def test_upgrade_flags_are_arrtools(self):
        with open(os.path.join(DEMO.svc.state_dir, "upgrades.json")) as fh:
            up = json.load(fh)
        flags = [f for v in up["instances"].values() for x in v.get("flagged") or [] for f in x["flags"]]
        self.assertTrue(flags)
        src = inspect.getsource(M.T.upgrade_ledger)
        for f in flags:
            self.assertTrue(re.fullmatch(r"imported \d+ times in \d+ days", f) or f'"{f}"' in src, f)
        words = text(get(DEMO.port, "/upgrades")[1])
        self.assertNotIn("3700 → 1800", words)
        # 1.0.9 item 10: each card says its verdict in plain words, not the report's flags
        self.assertIn("Going back and forth: imported 3 times in 30 days", words)
        self.assertNotIn("imported 3 times in 30 days; score went down", words)

    def test_captures_take_reduced_motion(self):
        self.assertIn('"--force-prefers-reduced-motion"', inspect.getsource(M.shoot))

    def test_jellyfin_alone_is_refused(self):
        with mock.patch.object(sys, "argv", ["make.py", "--jellyfin", "9"]), \
                mock.patch.object(M, "build", side_effect=AssertionError("built")), \
                mock.patch("sys.stderr"):
            with self.assertRaises(SystemExit) as e:
                M.main()
        self.assertEqual(e.exception.code, 2)


if __name__ == "__main__":
    unittest.main()
