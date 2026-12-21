"""1.1.2 (64, 67-72): To fix's Replaced with worse rows, the confirms' "Left as they are" list, Broken now's Check again
and the slow-page log.

67: Hide on a Replaced with worse row hides that copy, not the title: a new import brings the row back.
68: a one-time "score went down" row gets a plain Search (the bulk Search the ticked… takes it); a real loop keeps
Interactive Search only. 69: a chain a later import put right is no "worse" (an older report too). 70: the grab's own
score is said beside today's when they differ. 71: one "Left as they are" line per title or season, with its files.
72: a failed writer job whose client wasn't reached gets Check again: one read-only connection test, never the job.
64: a request over two seconds is one line in the service log: method, path (no query), seconds, what was running.
Offline; made-up titles only."""
import os, re, sys, types, unittest
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.dirname(HERE))
import _testenv  # noqa: E402,F401  each test starts clean (tests/_testenv.py)
import service as S  # noqa: E402
import test_b1_fix_rows as B1  # noqa: E402
from test_fixhub import wj  # noqa: E402

LIBS = {"radarr": {"app": "radarr"}, "sonarr": {"app": "sonarr"}}


def flagged(release, flags=("score went down",), date="2026-12-16T10:00:00Z"):
    return {"title": "Made Up Thief", "item": 7, "key": 7, "flags": list(flags),
            "chain": [{"date": date, "release": release, "score": 70, "old_score": 600, "change": "down",
                       "tier": "(no rank)", "old_tier": "x265 Tier 2", "old": "Made.Up.Thief.mkv"}]}


class HideTiedToTheCopy(B1.Base):
    def report(self, *items):
        wj(self.state, S.REPORTS["upgrades"], {"at": "2026-12-16T12:00:00", "days": 30, "instances": {
            "radarr": {"app": "radarr", "flagged": list(items)}}})

    def row(self, svc):
        return next(i for i in svc.fix_items() if i["area"] == "loops")

    def test_a_new_import_brings_a_hidden_row_back(self):
        svc = self.service(jobs={})
        self.report(flagged("Made.Up.Thief.2015.1080p.WEB-DL.H.264-AAA"))
        r = self.row(svc)
        self.assertTrue(r.get("hide_for"))
        svc.ignore_fix(r["id"], "forever")
        r = self.row(svc)
        self.assertTrue(r["ignored"])
        self.assertIn(r["id"], svc.ignored_for)
        # the same copy: still hidden
        self.report(flagged("Made.Up.Thief.2015.1080p.WEB-DL.H.264-AAA"))
        self.assertTrue(self.row(svc)["ignored"])
        # another import of the title: the row is back, and its Hide is gone
        self.report(flagged("Made.Up.Thief.2015.1080p.WEB-DL.H.264-BBB", date="2026-12-18T10:00:00Z"))
        r = self.row(svc)
        self.assertFalse(r["ignored"])
        self.assertNotIn(r["id"], svc.ignored)
        self.assertNotIn(r["id"], svc.ignored_for)

    def test_a_hide_from_before_is_tied_to_the_copy_it_shows_now(self):
        svc = self.service(jobs={})
        self.report(flagged("Made.Up.Thief.2015.1080p.WEB-DL.H.264-AAA"))
        rid = self.row(svc)["id"]
        svc.ignored[rid] = "forever"                 # hidden by 1.1.1: no copy on record
        svc.ignored_for.clear()
        self.assertTrue(self.row(svc)["ignored"])
        self.assertIn(rid, svc.ignored_for)
        svc.save()
        self.report(flagged("Made.Up.Thief.2015.1080p.WEB-DL.H.264-CCC", date="2026-12-19T10:00:00Z"))
        self.assertFalse(self.row(svc)["ignored"])

    def test_show_again_forgets_the_copy(self):
        svc = self.service(jobs={})
        self.report(flagged("Made.Up.Thief.2015.1080p.WEB-DL.H.264-AAA"))
        rid = self.row(svc)["id"]
        svc.ignore_fix(rid, "30")
        svc.ignore_fix(rid, "0")
        self.assertNotIn(rid, svc.ignored_for)

    def test_the_hide_buttons_say_what_they_hide(self):
        h = S.fix_hide_row("loops:radarr:7", "/fix", "Made Up Thief", tied=True)
        self.assertIn("Hide until a new import", h)
        self.assertIn("Hides this downgrade, not the title", h)
        self.assertNotIn("Hide for good", h)
        self.assertIn("Hide for good", S.fix_hide_row("x:-:1", "/fix", "Other"))


class SearchOnDowngrades(unittest.TestCase):
    def test_a_one_time_drop_gets_a_plain_search_first(self):
        acts = S.upgrade_acts("radarr", "radarr", flagged("Rel-AAA"), LIBS)
        self.assertEqual([a["do"] for a in acts], ["search", "releases"])
        self.assertTrue(all(a["do"] in S.FIX_BULK_ACTS["search"]["dos"] or a["do"] == "releases" for a in acts))
        ep = S.upgrade_acts("sonarr", "sonarr", dict(flagged("Rel-AAA"), key=301), LIBS)
        self.assertEqual([a["do"] for a in ep], ["episode-search", "episode-releases"])

    def test_a_real_loop_keeps_interactive_search_only(self):
        loop = flagged("Rel-AAA", flags=("imported 4 times in 30 days", "score went down"))
        self.assertEqual([a["do"] for a in S.upgrade_acts("radarr", "radarr", loop, LIBS)], ["releases"])
        self.assertEqual([a["do"] for a in S.upgrade_acts("sonarr", "sonarr", dict(loop, key=301), LIBS)],
                         ["episode-releases"])


class FixedChainsAndGrabScores(unittest.TestCase):
    def test_a_chain_put_right_is_no_downgrade(self):
        it = {"title": "Made Up Punch", "flags": ["score went down"], "chain": [
            {"change": "down", "score": -8595, "old_score": 1400, "release": "A"},
            {"change": "up", "score": 1405, "old_score": -8595, "release": "B"}]}
        self.assertEqual(S.upgrade_flags(it), [])
        self.assertEqual(S.upgrade_flagged({"flagged": [it]}), [])
        it["chain"][-1]["score"] = 900               # better than the drop, still under the original
        self.assertEqual(S.upgrade_flags(it), ["score went down"])

    def test_the_grab_score_shows_when_it_differs(self):
        it = flagged("Rel-AAA")
        it["chain"][0]["grab_score"] = -9930
        pick = S.loop_chain_pick(it)
        self.assertEqual(pick["grab_score"], -9930)
        h = S.loop_pair_html(pick)
        # 1.1.2 (R04-3): the grab's score is in the fold under the pair, said as the arr's
        self.assertIn("scored the release -9,930 at the grab", h)
        it["chain"][0]["grab_score"] = 70
        self.assertNotIn("at the grab", S.loop_pair_html(S.loop_chain_pick(it)))


class LeftAsTheyAre(unittest.TestCase):
    def test_one_line_per_season_with_its_files(self):
        why = "its profile '1080p · Keep' has upgrades turned off (a Keep title), so no search replaces it"
        refused = [{"library": "sonarr", "title": "Made Up Show (2014) S02", "why": why, "code": "keep", "item": 3,
                    "season": 2, "file": i} for i in range(12)]
        refused.append({"library": "sonarr", "title": "Other Show (2019) S01", "why": why, "code": "keep",
                        "item": 4, "season": 1, "file": 99})
        g = S.left_groups(refused)
        self.assertEqual([(x["title"], c) for x, c in g], [("Made Up Show (2014) S02", 12),
                                                           ("Other Show (2019) S01", 1)])
        html = S.render_replabel_confirm({"rows": [], "refused": refused, "ids": ["language:sonarr:1"]})
        self.assertEqual(html.count("Made Up Show (2014) S02"), 1)
        self.assertIn("(sonarr), 12 files:", html)
        self.assertNotIn("(sonarr), 1 file:", html)


class CheckAgain(B1.Base):
    KEY = "job failed: qbit-signals"
    MSG = "qbit-signals exited with code 2: STOP: qBittorrent not read: <urlopen error [Errno 111] Connection refused>"

    def test_which_rows_get_it(self):
        self.assertEqual(S.problem_recheck_kind(self.KEY, self.MSG), "qbit")
        self.assertIsNone(S.problem_recheck_kind("job failed: audit", self.MSG))           # it has Run again
        self.assertIsNone(S.problem_recheck_kind(self.KEY, "qbit-signals exited with code 2: KeyError: 'x'"))
        self.assertIsNone(S.problem_recheck_kind("verify failed", self.MSG))
        body, btns = S.problem_html(self.KEY, self.MSG)
        self.assertIn(f"action='{S.PROBLEM_RECHECK_POST}'", btns.replace('"', "'"))
        self.assertIn("Check again", btns)
        self.assertNotIn("/jobs/run", btns)

    def test_it_tests_the_client_and_never_runs_the_job(self):
        svc = self.service(jobs={})
        svc.problems[self.KEY] = {"msg": self.MSG, "since": "2026-12-20T10:00:00"}
        asked = []
        svc.test_client = lambda kind, server=None: (asked.append((kind, server)) or True,
                                                     ["  OK     qBittorrent connection: qBittorrent v5.0 answered",
                                                      "TEST KEY: OK qbit"])
        ok, words = svc.problem_recheck(self.KEY)
        self.assertTrue(ok)
        self.assertEqual(asked, [("qbit", None)])
        self.assertEqual(self.runner.calls if hasattr(self.runner, "calls") else [], [])
        r = svc.problem_recheck_result(self.KEY)
        self.assertTrue(r["ok"])
        body, _ = S.problem_html(self.KEY, self.MSG)
        self.assertIn("qBittorrent answers again", body)
        self.assertIn("clears at the job's next run", body)
        with self.assertRaises(ValueError):          # a second press at once is refused, nothing sent
            svc.problem_recheck(self.KEY)
        self.assertEqual(len(asked), 1)
        # a run of the job since the check: the run says it all
        svc.jobs["qbit-signals"] = {"last": "2999-01-01T00:00:00", "rc": 2}
        self.assertIsNone(svc.problem_recheck_result(self.KEY))

    def test_a_row_that_is_gone_or_has_no_check_again_is_refused(self):
        svc = self.service(jobs={})
        svc.test_client = lambda *a, **k: self.fail("no test for a row that isn't there")
        for key in ("job failed: qbit-signals", "job failed: audit", "verify failed", "x"):
            with self.assertRaises(ValueError):
                svc.problem_recheck(key)

    def test_the_route_is_a_same_origin_post(self):
        src = _testenv.service_source()
        allow = re.search(r"if path not in \(\"/api/stop-sweep\".*?\):", src, re.S).group(0)
        self.assertIn("PROBLEM_RECHECK_POST", allow)
        bearer = re.search(r"if not self\._same_origin\(\) and not \(path not in \((.*?)\) \+", src, re.S).group(1)
        self.assertNotIn("PROBLEM_RECHECK_POST", bearer)


class SlowPageLog(B1.Base):
    def test_path_only(self):
        self.assertEqual(S.slow_page_path("/why-not?title=Secret+Title&x=1#a"), "/why-not")
        self.assertEqual(S.slow_page_path("/title/radarr/7"), "/title/radarr/7")
        self.assertEqual(S.slow_page_path("/a b<c>"), "/a?b?c?")

    def test_one_line_with_what_was_running(self):
        svc = self.service(jobs={})
        svc.running = "queue-clean"
        svc.simulate_running = True
        h = types.SimpleNamespace(path="/fix?q=Private+Name", command="GET", service=svc)
        S.Handler._log_slow(h, 19.54)
        with open(os.path.join(svc.state_dir, "logs", "service.log")) as fh:
            line = [x for x in fh if "slow page" in x][-1]
        self.assertIn("slow page: GET /fix 19.5 s while: queue-clean, estimate", line)
        self.assertNotIn("Private", line)

    def test_only_slow_requests_are_written(self):
        written = []

        class H(S.Handler):
            def __init__(self, dur):
                self.dur = dur

            def _log_slow(self, took):
                written.append(round(took, 1))
        now = {"t": 100.0}

        def one(self_):                  # the stdlib's request: parse_request stamps _t0, then the page takes dur
            self_._t0 = now["t"]
            now["t"] += self_.dur
        with mock.patch.object(S.http.server.BaseHTTPRequestHandler, "handle_one_request", one), \
                mock.patch.object(S.time, "monotonic", lambda: now["t"]):
            for d in (0.5, 1.9, 3.0):
                H(d).handle_one_request()
        self.assertEqual(written, [3.0])


class FirstTipRefusal(B1.Base):
    """74: Let the upgrade search replace the ticked… on the "English is in the file, just not first" tip says why"""

    def test_the_refusal_names_the_rows_and_why(self):
        # a Read only library's tip rows (a Managed library's real-group files have their own button, 1.1.2 74 part 2:
        # tests/test_not_first_real.py)
        rows = [{"title": f"Made Up Night {k}", "year": 1990 + k, "item_id": 20 + k, "file_id": 30 + k,
                 "file": f"n{k}.mkv", "orig": "English", "group": "FLUX",
                 "problems": ["first audio track is hin (hin/eng); players start with it"]} for k in range(3)]
        wj(self.state, "import-check.json", {"instances": {"radarr-archive": {"rows": rows}}})
        svc = self.service(jobs={})
        svc.auth_on = lambda: True
        items = svc.fix_items()
        tip = next(i for i in items if i["id"].startswith("language:-:first-tip:"))
        ids = svc.fix_group_members([tip["id"]])
        self.assertEqual(len(ids), 3)
        with self.assertRaises(ValueError) as e:
            svc.replabel_argv(ids)
        msg = str(e.exception)
        self.assertIn("No rows ticked that this can act on", msg)
        self.assertIn("3 rows of radarr-archive", msg)
        self.assertIn("nothing to download", msg)
        self.assertIn("MKVToolNix", msg)


if __name__ == "__main__":
    unittest.main()
