"""Round 2 batch B, the title page and Why not: one read that works clears the last Apps check's refusal for every
title in that library, a button inside a season comes back with that season open (and to its row), Why not is
answered from memory a while and waits for another lookup instead of a 429 at once, an error flash (nothing sent) is
no reason to read the title again, and the Explain cache watches the overlay the service reads.
Offline: fake runners. Run: python3 -m unittest tests.test_r2_b_title"""
import datetime
import json
import os
import subprocess
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.dirname(HERE))
import _testenv  # noqa: E402,F401  each test starts clean (tests/_testenv.py)
import service as S  # noqa: E402
import test_r112_b_title as B  # noqa: E402
import test_title_page as TP  # noqa: E402


class AppsCheck(B.Base):
    def test_one_good_read_un_refuses_other_titles_in_the_library(self):
        self.fake()
        with open(os.path.join(self.svc.state_dir, "fleet.json"), "w") as fh:
            json.dump({"at": (datetime.datetime.now() - datetime.timedelta(seconds=30)).isoformat(timespec="seconds"),
                       "instances": {}, "unreachable": ["radarr"], "connect_errors": {"radarr": "timed out"}}, fh)
        with self.assertRaises(S.WantedDown):
            self.svc.title_lookup("radarr", "5")
        self.svc.title_lookup("radarr", "5", fresh=True)               # Try anyway: it answers
        self.svc.lookup_forget()
        self.assertEqual(self.svc.title_lookup("radarr", "5")[0]["id"], 5)    # no refusal now
        self.assertIsNone(self.svc.apps_check_down("radarr"))
        self.svc.explain_runner = lambda a: subprocess.CompletedProcess(a, 2, "", "STOP: radarr: timed out\n")
        with self.assertRaises(RuntimeError):
            self.svc.title_info("radarr", "6")
        self.assertTrue(self.svc.apps_check_down("radarr"))           # a failed read: the check counts again


class SeasonBack(unittest.TestCase):
    def test_a_season_button_comes_back_with_its_season_open(self):
        S.PAGE_AUTH_FN = lambda: "password"
        self.addCleanup(lambda: setattr(S, "PAGE_AUTH_FN", lambda: None))
        h = S.render_seasons(TP.SERIES, S.title_href("sonarr", TP.SERIES["id"]), {"sonarr": {"app": "sonarr",
                                                                                              "mode": "tiered"}})
        backs = set(__import__("re").findall(r"name=back value='([^']*)'", h))
        seasoned = [b for b in backs if "&amp;season=" in b]
        self.assertTrue(seasoned, backs)
        for b in seasoned:
            b = b.replace("&amp;", "&")
            self.assertEqual(S.act_back(b), b)
            to = S.flash_to(b, "msg", "abc123")
            self.assertIn("&season=", to)
            if "#r-" in b:
                self.assertTrue(to.endswith("#" + b.partition("#")[2]), to)     # back on its row
            else:
                self.assertTrue(to.endswith("#msg"), to)

    def test_hostile_backs_still_refused(self):
        for bad in ("/title?lib=sonarr&id=1&season=1x", "/title?lib=sonarr&id=1&season=12345",
                    "/title?lib=sonarr&id=1&season=1&x=1", "/title?lib=sonarr&id=1&season=1\n",
                    "/title?lib=sonarr&id=1&season=1#<script>", "//evil.example/title?lib=a&id=1&season=1"):
            self.assertNotEqual(S.act_back(bad), bad)
        ok = "/title?lib=sonarr&id=1&why=1&season=2"
        self.assertEqual(S.act_back(ok), ok)
        row = "/title?lib=sonarr&id=1&season=2#r-ep-sonarr-101-abc123"   # an episode's own button
        self.assertEqual(S.act_back(row), row)
        self.assertEqual(S.flash_to(row, "msg", "f00"), "/title?lib=sonarr&id=1&season=2&msg=f00#r-ep-sonarr-101-abc123")
        self.assertTrue(S.flash_to("/title?lib=sonarr&id=1#<x>", "msg", "f").endswith("#msg"))


class WhyNotCache(B.Base):
    def fake_why(self):
        def run(args):
            self.ran.append(list(args))
            return subprocess.CompletedProcess(args, 0, json.dumps({"query": "Heat", "titles": []}) + "\n", "")
        self.svc.explain_runner = run

    def test_answered_from_memory_and_read_again(self):
        self.fake_why()
        a, age = self.svc.why_not_cached("Heat", "")
        self.assertEqual(age, 0.0)
        b, age = self.svc.why_not_cached("heat", None)               # the same title, any case
        self.assertEqual(len(self.ran), 1)
        self.assertEqual(a, b)
        self.svc.why_not_cached("Heat", "", fresh=True)
        self.assertEqual(len(self.ran), 2)
        self.svc.why_not_cached("Heat", "2")                          # a season is its own read
        self.assertEqual(len(self.ran), 3)
        self.svc.lookup_forget("radarr", 5)                           # a button sent: Why not reads again
        self.svc.why_not_cached("Heat", "")
        self.assertEqual(len(self.ran), 4)

    def test_every_library_down_is_not_waited_on(self):
        self.fake_why()
        now = datetime.datetime.now().isoformat(timespec="seconds")
        libs = self.svc.wanted_libs()
        with open(os.path.join(self.svc.state_dir, "fleet.json"), "w") as fh:
            json.dump({"at": now, "instances": {}, "unreachable": libs}, fh)
        with self.assertRaises(S.WantedDown):
            self.svc.why_not_cached("Heat")
        self.assertEqual(self.ran, [])
        self.svc.why_not_cached("Heat", fresh=True)                   # Try anyway
        self.assertEqual(len(self.ran), 1)

    def test_bad_input_is_a_value_error_before_any_read(self):
        self.fake_why()
        with self.assertRaises(ValueError):
            self.svc.why_not_cached("x" * 1000)
        self.assertEqual(self.ran, [])


class ExplainStamp(B.Base):
    def test_the_stamp_watches_the_overlay_the_service_reads(self):
        ans = {"title": "Heat.1995.1080p.BluRay.x265-GRP", "instance": "radarr", "formats": [], "score": 0}
        self.fake(out=ans)
        p = os.path.join(self.svc.state_dir, "my-overlay.json")
        with open(p, "w") as fh:
            fh.write("{}")
        self.svc.overlay_path = p
        self.svc.explain_cached("Heat.1995.1080p.BluRay.x265-GRP", "radarr")
        self.svc.explain_cached("Heat.1995.1080p.BluRay.x265-GRP", "radarr")
        self.assertEqual(len(self.ran), 1)
        st = os.stat(p)
        os.utime(p, (st.st_atime + 10, st.st_mtime + 10))           # the overlay changed: answered again
        self.svc.explain_cached("Heat.1995.1080p.BluRay.x265-GRP", "radarr")
        self.assertEqual(len(self.ran), 2)


class Truthful(unittest.TestCase):
    def test_compare_pairs_only_the_same_episode(self):
        hist = [{"event": "downloadFolderImported", "release": "Show.S02E07.1080p.BluRay.x265-SEV"},
                {"event": "downloadFolderImported", "release": "Show.S01.1080p.BluRay.x265-Prof"},
                {"event": "downloadFolderImported", "release": "Show.S02E07.720p.WEB.x264-OLD"},
                {"event": "downloadFolderImported", "release": "Show.S01.720p.WEB.x264-PACK"}]
        self.assertEqual(S.title_history_prev(hist, True), ["Show.S02E07.720p.WEB.x264-OLD",
                                                            "Show.S01.720p.WEB.x264-PACK", None, None])
        odd = [{"event": "downloadFolderImported", "release": "Show.Special.x265"},
               {"event": "downloadFolderImported", "release": "Show.Other.x264"}]
        self.assertEqual(S.title_history_prev(odd, True), [None, None])     # episode unknown: no pair
        self.assertEqual(S.title_history_prev(odd, False), ["Show.Other.x264", None])   # a movie: the copy before

    def test_a_whole_title_verdict_is_checked_against_the_live_read(self):
        item = {"area": "at-quality", "ident": "42:0", "what": "Show (the whole series)",
                "detail": "The series has ended and all 2 seasons are complete, every file at your quality."}
        eps = [{"season": 1, "episode": 1, "has_file": True, "score": 5000, "monitored": True},
               {"season": 1, "episode": 2, "has_file": True, "score": 1000, "monitored": True}]
        res = {"app": "sonarr", "status": "ended", "cutoff_score": 3000, "episodes": eps}
        self.assertEqual(S.title_verdict_stale(res, item), "the live read shows 1 of 2 episodes at target now")
        gone = {"season": 1, "episode": 3, "has_file": False, "monitored": True, "air": "2020-01-01"}
        self.assertEqual(S.title_verdict_stale(dict(res, episodes=eps + [gone]), item),
                         "the live read shows 1 of 3 aired episodes at target now")      # as the page's hero counts
        eps[1]["score"] = 4000
        self.assertEqual(S.title_verdict_stale(res, item), "")
        self.assertEqual(S.title_verdict_stale(dict(res, status="continuing"), item), "the series is continuing now")
        # the same words under another area are never read as a verdict
        self.assertEqual(S.title_verdict_stale(dict(res, status="continuing"), dict(item, area="loops")), "")
        mv = {"app": "radarr", "cutoff_score": 3000, "files": [{"score": 1965}]}
        self.assertIn("1,965", S.title_verdict_stale(mv, dict(item, ident="5:0")))

    def test_the_goal_names_quality_and_score_apart(self):
        res = dict(TP.TITLE, cutoff="Bluray-1080p", cutoff_score=3700)
        self.assertIn("upgrade until Bluray-1080p · score target 3,700", S.title_goal_words(res))


class FlashFresh(B.HttpTitle):
    def test_an_error_flash_does_not_read_again_and_a_sent_one_does(self):
        self.start()
        ck = self.set_password()
        self.ran = []

        def run(args):
            self.ran.append(list(args))
            return subprocess.CompletedProcess(args, 0, json.dumps(TP.TITLE) + "\n", "")
        self.svc.explain_runner = run
        h = self.html(ck)
        self.assertEqual(self.req("GET", "/title?lib=radarr&id=5", h)[0], 200)
        self.assertEqual(len(self.ran), 1)
        self.assertEqual(self.req("GET", "/title?lib=radarr&id=5&error=abc", h)[0], 200)
        self.assertEqual(len(self.ran), 1)                             # nothing was sent: the same answer
        self.assertEqual(self.req("GET", "/title?lib=radarr&id=5&msg=abc", h)[0], 200)
        self.assertEqual(len(self.ran), 2)

    def test_why_not_reads_again_after_a_sent_button(self):
        self.start()
        ck = self.set_password()
        self.ran = []

        def run(args):
            self.ran.append(list(args))
            return subprocess.CompletedProcess(args, 0, json.dumps({"title": "Heat", "matches": []}) + "\n", "")
        self.svc.explain_runner = run
        h = self.html(ck)
        self.assertEqual(self.req("GET", "/why-not?title=Heat", h)[0], 200)
        self.assertEqual(self.req("GET", "/why-not?title=Heat", h)[0], 200)
        self.assertEqual(len(self.ran), 1)                             # from memory
        self.assertEqual(self.req("GET", "/why-not?title=Heat&msg=abc", h)[0], 200)
        self.assertEqual(len(self.ran), 2)                             # a button sent something: read again


if __name__ == "__main__":
    unittest.main()
