"""Round 26, batch L: the README demo's fixtures agree with themselves (docs/screenshots/make.py). The staged plan's
log, counts and per-library folds come from one plan; a queue row opens its own title; a series library's Wanted
lists episodes; Why not follows the title's own files; the rename preview is the title's own files; the Upgrades
flags use arrtool's words; captures take the page's reduced-motion rules; --jellyfin says it needs --big."""
import http.client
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


class LadderMap(unittest.TestCase):
    """1.1.0 review A5: the demo's plan carries arrtool's ladder map, so /wizard?map=1 shows each library's formats,
    not the "made before this page could read it" line"""
    def test_every_library_has_a_map(self):
        with open(DEMO.svc.plan_result["file"]) as fh:
            plan = json.load(fh)
        for n, v in plan["instances"].items():
            m = v["ops"].get("ladder_map")
            self.assertIsInstance(m, dict, n)
            self.assertTrue(m["formats"], n)
        by = {f["name"]: f for f in plan["instances"]["radarr"]["ops"]["ladder_map"]["formats"]}
        self.assertEqual((by["x265 Sev"]["fate"], by["x265 Sev"]["to"]), ("renamed", "x265 SEV"))
        self.assertEqual(by["x264 Tier 2"]["fate"], "replaced")
        self.assertEqual(by["HD Bluray Tier 01"]["fate"], "kept_scored")
        # 3 formats, 2 quality profiles and 1 delay profile (review 4, A1); the ladder map is a record, never a change
        self.assertEqual(M.T.count_ops(plan["instances"]["radarr"]["ops"]), 8)   # 1.1.1: until 5600 -> 3700 on two more profiles
        son = {f["name"]: f for f in plan["instances"]["sonarr"]["ops"]["ladder_map"]["formats"]}
        compact = son["x265 Tier 8 compact (Edge2020, Vyndros)"]["scores"]
        self.assertIn(["1080p", 600, 800], compact)

    def test_the_map_page_reads_it(self):
        words = text(get(DEMO.port, "/wizard?map=1")[1])
        self.assertNotIn("made before this page could read it", words)
        self.assertIn("Becomes the ladder's x265 SEV", words)


class DrivenShots(unittest.TestCase):
    """1.1.0 review A6 and B14: section shots are scrolled in the window itself (no frame, so no frame scrollbar
    strip), and the shots of the page script are driven over DevTools with fixed steps"""
    KINDS = {"at": 1, "type": 2, "key": 3, "drag": 2, "hover": 2, "wait": 1}

    def test_no_shot_uses_a_frame(self):
        for name, path, *_ in M.SHOTS:
            self.assertFalse(path.startswith("/__at"), name)          # (the phone shot frames a 390 px page)
        self.assertNotIn("<iframe", get(DEMO.port, "/__at?u=/tiers&id=x")[1])     # the frame wrapper is gone

    def test_steps_are_known(self):
        driven = [s for s in M.SHOTS if len(s) > 5]
        self.assertTrue({"jump-to.png", "ladder-drag.png", "trends-chart.png", "tiers-suggested.png",
                         "apps-recommendations.png", "leaving-soon-rules.png"} <= {s[0] for s in driven})
        for name, _p, _h, _t, _w, *steps in driven:
            for st in steps:
                self.assertEqual(len(st) - 1, self.KINDS.get(st[0]), (name, st))

    def test_every_shot_is_of_a_page_that_is_there(self):
        """1.1.3 (S-03): two shots still pointed at the retired /tiers/organize, which redirects, and one dragged a
        table that was gone"""
        made, lib = "", os.path.join(M.ROOT, "ui", "js", "lib")       # what the page script adds: a grip, a live line
        for f in sorted(os.listdir(lib)):
            with open(os.path.join(lib, f), encoding="utf-8") as fh:
                made += fh.read()
        for name, path, _h, _t, _w, *steps in M.SHOTS + M.SOURCES:
            c = http.client.HTTPConnection("127.0.0.1", DEMO.port, timeout=30)
            self.addCleanup(c.close)
            c.request("GET", path)
            r = c.getresponse()
            page = r.read().decode()
            self.assertEqual(r.status, 200, (name, path, r.getheader("Location")))
            for st in steps:
                if st[0] == "wait":
                    continue
                for cls in re.findall(r"\.([\w-]+)", st[1]):
                    self.assertTrue(re.search(r"class=[\"']?[^>\"']*\b%s\b" % re.escape(cls), page) or
                                    re.search(r'(className =|class:) "%s"' % re.escape(cls), made), (name, st[1], cls))
                for i in re.findall(r"#([\w-]+)", st[1]):
                    self.assertRegex(page, r"id=[\"']?%s\b" % re.escape(i), (name, st[1]))
                for k, v in re.findall(r"\[([\w-]+)=([\w-]+)\]", st[1]):
                    self.assertRegex(page, r"\b%s=[\"']?%s\b" % (k, v), (name, st[1]))

    def test_drive_sends_only_input_and_reads(self):
        class Fake:
            def __init__(self):
                self.calls = []

            def evaluate(self, expr):
                self.calls.append(("eval", expr))
                return [10, 20, 30, 40] if "getBoundingClientRect(); return" in expr else (True if "return" in expr
                                                                                          else 50)

            def call(self, method, params=None, session=False):
                self.calls.append((method, params))
                return {}
        f = Fake()
        with mock.patch.object(M.time, "sleep"):
            M.drive(f, [("at", "#x"), ("type", "input", "ab"), ("key", "input", "ArrowDown", 2),
                        ("drag", ".grip", 2), ("hover", "svg", 0.5)])
        methods = {c[0] for c in f.calls}
        self.assertLessEqual(methods, {"eval", "Input.insertText", "Input.dispatchKeyEvent",
                                       "Input.dispatchMouseEvent"})
        for c in f.calls:
            if c[0] == "eval":
                self.assertNotRegex(c[1], r"fetch|XMLHttpRequest|submit|\.click\(")
        self.assertNotIn("mouseReleased", [p.get("type") for m, p in f.calls if m == "Input.dispatchMouseEvent"])
        with self.assertRaises(ValueError):
            M.drive(f, [("click", "button")])


class StagedPlan(unittest.TestCase):
    def plan(self):
        pr = DEMO.svc.plan_result
        with open(pr["file"]) as fh:
            return pr, json.load(fh)

    def test_log_and_counts_come_from_the_plan(self):
        pr, plan = self.plan()
        counts = {n: M.T.count_ops(v["ops"]) for n, v in plan["instances"].items()}
        total, libs = sum(counts.values()), sum(1 for k in counts.values() if k)
        self.assertEqual((total, libs), (15, 3))         # with the profile settings Profiles lists (review 4, A1)
        # review 6 (F1-9): sonarr's 1080p · Keep copy takes the staged score too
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
        # review 4 (A1): the plan holds the profile settings Profiles lists too; 1.1.1 adds the until 5600 -> 3700 lines
        self.assertIn("Apply will make 15 changes in 3 libraries", words)
        self.assertIn("15 changes planned in 3 libraries.", words)      # step 2 (round 26 E/F: plan_total_words)
        self.assertNotRegex(words, r"(?<![0-9])5 change")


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
            # review 7 (17): or the made-up new show none of whose episodes is here yet (MISSING_SHOWS)
            shows = {**M.SHOW, **M.MISSING_SHOWS}
            self.assertIn(row["item"], shows)
            self.assertEqual(shows[row["item"]][1], row["title"])
        miss = w["missing"]["rows"][0]
        ep = next(e for e in M._title_info("sonarr", miss["item"])["episodes"]
                  if (e["season"], e["episode"]) == (miss["season"], miss["episode"]))
        self.assertFalse(ep["has_file"])                     # the title page shows that episode missing too
        self.assertTrue(M.wanted("sonarr-anime")["cutoff"]["rows"])      # its count has a row to show
        self.assertNotIn("Spirited Away", json.dumps(w))
        # review 7 (17): radarr's missing films are films it holds no file of (Spirited Away has one, on To fix)
        rw = M.wanted("radarr")
        self.assertNotIn("Spirited Away", json.dumps(rw))
        self.assertEqual(len(rw["missing"]["rows"]), rw["missing"]["total"])
        held = {r["item"] for r in M.ALL_FILES if r["lib"] == "radarr"} if M.ALL_FILES else set(M.MOVIE)
        self.assertFalse({r["item"] for r in rw["missing"]["rows"]} & held)
        self.assertEqual(len(w["missing"]["rows"]), w["missing"]["total"])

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
        # every shot goes through shoot_driven (review 4, A5), which emulates reduced motion over DevTools
        self.assertIn("shoot_driven(", inspect.getsource(M.shoot))
        self.assertRegex(inspect.getsource(M.shoot_driven), r"\{\"name\": \"prefers-reduced-motion\",\s+\"value\": \"reduce\"\}")

    def test_jellyfin_alone_is_refused(self):
        with mock.patch.object(sys, "argv", ["make.py", "--jellyfin", "9"]), \
                mock.patch.object(M, "build", side_effect=AssertionError("built")), \
                mock.patch("sys.stderr"):
            with self.assertRaises(SystemExit) as e:
                M.main()
        self.assertEqual(e.exception.code, 2)


if __name__ == "__main__":
    unittest.main()
