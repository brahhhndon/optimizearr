"""A new user's first hour (1.1.3), end to end: made-up keys saved on the page only (secrets.json, no variable), a fake
Radarr on 127.0.0.1 (an in-memory one behind HTTP) and real arrtool processes started by a real Service.
Run: PYTHONPATH=tests python3 -m unittest test_new_user -v"""
import copy
import datetime
import json
import os
import shutil
import stat
import subprocess
import sys
import tempfile
import time
import unittest
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.dirname(HERE))
import _testenv  # noqa: E402,F401
import _fakearr as F  # noqa: E402
import arrtool as T  # noqa: E402
import service as S  # noqa: E402
import test_integration as I  # noqa: E402

R_KEY, S_KEY = "made-up-radarr-key-000111222333", "made-up-sonarr-key-000111222333"
QDEFS = [{"id": 1, "quality": {"name": "WEBDL-1080p"}, "minSize": 4},
         {"id": 2, "quality": {"name": "Bluray-1080p"}, "minSize": 25}]


def fresh_profile():
    """a quality profile of a Radarr or Sonarr nobody has tuned: no format, no score"""
    return {"id": 1, "name": "HD-1080p", "upgradeAllowed": True, "cutoff": 1000, "items": I.quality_items(),
            "minFormatScore": 0, "cutoffFormatScore": 0, "minUpgradeFormatScore": 1,
            "language": {"id": 1, "name": "English"}, "formatItems": []}


def fresh_radarr():
    return T.MemArr("radarr", [], [fresh_profile()], QDEFS, version="6.4.4", items=[
        {"id": 1, "title": "Made Up Movie", "year": 2011, "qualityProfileId": 1, "monitored": True, "runtime": 100}],
        files=[{"id": 11, "movieId": 1, "size": 4 * 1024 ** 3, "releaseGroup": "NOGRP",
                "quality": {"quality": {"id": 7, "name": "Bluray-1080p", "source": "bluray", "resolution": 1080}},
                "relativePath": "Made Up Movie (2011) Bluray-1080p.mkv", "mediaInfo": I.mi("x264", "AC3")}])


def fresh_sonarr():
    return T.MemArr("sonarr", [], [fresh_profile()], QDEFS, version="4.0.20", items=[
        {"id": 1, "title": "Made Up Show", "year": 2015, "qualityProfileId": 1, "monitored": True, "runtime": 45,
         "seasons": [{"seasonNumber": 1, "monitored": True}]}], files=[])


class NewUser(unittest.TestCase):
    """one Managed Radarr by default, its key saved on the page and nowhere else"""

    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.tmp, True)
        os.environ["OPTIMIZEARR_TOKEN"] = "made-up-page-token-0123456789"      # Apply needs a login
        self.radarr = self.live(fresh_radarr(), R_KEY)
        self.sent = []
        self.svc = self.service({"radarr": self.lib("radarr", self.radarr.url)})
        self.svc.save_key("RADARR_API_KEY", R_KEY)

    def live(self, mem, key):
        a = F.LiveArr(mem, key)
        self.addCleanup(a.stop)
        return a

    @staticmethod
    def lib(app, url, **kw):
        return dict({"app": app, "mode": "tiered", "url": url, "api_key_env": f"{app.upper()}_API_KEY",
                     "ladder": "standard" if app == "radarr" else "tv", "score_profiles": ["HD-1080p"]}, **kw)

    def config(self, insts):
        with open(os.path.join(S.HERE, "config", "instances.example.json"), encoding="utf-8") as fh:
            c = json.load(fh)
        c.update(state_dir=os.path.join(self.tmp, "state"), instances=insts)
        c["leaving_soon"]["libraries"] = {}
        c["service"]["jobs"] = {n: {"enabled": False} for n in S.JOB_ORDER if n in S.JOB_ARGS}
        c["service"]["jobs"].update(verify={"at": "03:30"}, drift={"every_hours": 6})
        return c

    def service(self, insts):
        self.cpath = os.path.join(self.tmp, "instances.json")
        os.makedirs(os.path.join(self.tmp, "state"), exist_ok=True)
        I.wjson(self.cpath, self.config(insts))
        I.wjson(os.path.join(self.tmp, "overlay.json"), {"schema": 1})
        svc = S.Service(self.cpath, notifier=lambda title, msg: self.sent.append(title))
        svc.runner = S.Runner([sys.executable, S.ARRTOOL])
        svc.compute_simulate_later = lambda: None        # its own run: the test asks for it when it needs it
        return svc

    def log(self, name):
        with open(os.path.join(self.tmp, "state", "logs", f"{name}.log"), encoding="utf-8") as fh:
            return fh.read()

    def plan(self):
        if "plan" in self.svc.queue:
            self.svc.queue.remove("plan")               # the scheduler takes it off as it starts it
        # a plan is known by its second: a fast machine plans, applies and plans again within one, which a person can't
        while (self.svc.plan_result or {}).get("at") == S.iso(self.svc.clock()):
            time.sleep(0.05)
        rc = self.svc.run_plan()
        self.assertEqual(rc, 0, self.log("plan")[-3000:])
        return self.svc.plan_result

    def apply(self):
        """the owner's Apply of the plan shown (its FILES DEMOTED ticked) -> the Apply's result"""
        dm = S.plan_demotions(self.svc.plan_details())
        self.svc.queue_apply(self.svc.plan_result["at"], "test", demotions=(dm.get("digest") or "none") if dm else None)
        self.svc.queue.remove("apply")
        self.svc.run_apply()
        return self.svc.apply_result


class KeysSavedOnThePage(NewUser):
    def test_a_staged_change_plans_and_applies(self):
        """U3-01: the plan of a staged change runs from a copy of the config, which has no secrets.json beside it"""
        self.svc.stage({"kind": "score", "instance": "radarr", "key": "av1", "value": "-750"})
        pr = self.plan()
        self.assertNotEqual(pr["config"], self.cpath)
        self.assertIn("instances.json", pr["promote"])
        # the printed command and the estimate run from the same copy
        self.assertIn(f"--secrets {self.svc.secrets_path}", self.svc.apply_command())
        est = self.svc._simulate_by_arrtool(pr)
        self.assertNotIn("error", est)
        ap = self.apply()
        self.assertEqual(ap["rc"], 0, self.log("apply")[-3000:])
        self.assertEqual(ap["promoted"], ["instances.json"])
        with open(self.cpath, encoding="utf-8") as fh:
            self.assertEqual(json.load(fh)["instances"]["radarr"]["score_overrides"], {"av1": -750})
        self.assertEqual([c["name"] for c in self.radarr.mem.cfs], [T.FILE_MARKER_CF])
        # the key stays in its one file: no copy beside a planned config, none in a log or an argument
        for d, _dirs, files in os.walk(self.tmp):
            for f in files:
                p = os.path.join(d, f)
                with open(p, "rb") as fh:
                    if R_KEY.encode() in fh.read():
                        self.assertEqual(p, self.svc.secrets_path)
        self.assertEqual(stat.S_IMODE(os.stat(self.svc.secrets_path).st_mode), 0o600)

    def test_only_a_copied_config_names_the_file(self):
        self.assertNotIn("--secrets", self.svc.flags())
        f = self.svc.flags(os.path.join(self.tmp, "state", "planned", "x", "instances.json"))
        self.assertEqual(f[f.index("--secrets") + 1], self.svc.secrets_path)

    def test_the_variable_still_wins(self):
        os.environ["RADARR_API_KEY"] = R_KEY
        with open(self.svc.secrets_path) as fh:
            d = json.load(fh)
        d["keys"]["RADARR_API_KEY"]["value"] = "not-the-key-of-this-radarr-000"
        I.wjson(self.svc.secrets_path, d)
        self.svc.stage({"kind": "score", "instance": "radarr", "key": "av1", "value": "-750"})
        self.plan()

    def test_the_flag_takes_only_that_file(self):
        with self.assertRaises(T.Abort):
            T.secrets_file_arg("/tmp/other.json")
        self.assertIsNone(T.secrets_file_arg(None))


class TwoParts(NewUser):
    """U3-02, U3-04: the first Apply takes two parts; between them nothing is red, nothing is pushed, the second plan
    runs by itself, and the upgrade search stays locked"""

    def verified(self):
        return os.path.exists(os.path.join(self.tmp, "state", "verified.json"))

    def rows(self):
        st = self.svc.status()
        red, _amber = S.broken_red_amber(S.status_lists(st)[0])
        return st, red

    def part_one(self):
        self.plan()
        ap = self.apply()
        self.assertEqual(ap["rc"], 0, self.log("apply")[-3000:])
        return ap

    def test_from_nothing_to_passed(self):
        self.svc.run_job("verify")                       # the wizard's own check, before any Apply
        self.svc.run_job("drift")
        self.assertEqual(S.setup_waiting(self.svc.jobs["verify"]["summary"]), "first", self.log("verify")[-2000:])
        self.assertEqual((self.sent, self.svc.problems), ([], {}))
        ap = self.part_one()
        self.assertTrue(S.apply_part1(ap))
        self.assertEqual(S.apply_outcome(ap), "waiting")
        self.assertEqual((self.sent, self.svc.problems), ([], {}))
        # the plan is queued, never the Apply; the search is locked
        self.assertIn("plan", self.svc.queue)
        self.assertNotIn("apply", self.svc.queue)
        self.assertFalse(self.verified())
        self.assertTrue(self.svc.sweep["blocked"])
        self.svc.run_job("drift")
        self.assertEqual((self.sent, self.svc.problems), ([], {}))
        st, red = self.rows()
        self.assertEqual(red, [])
        self.assertIsNone(st["apply_failed"])
        self.assertIn("Part 1 of 2 done", S.setup_next_line(st))
        self.assertIn("running now", S.setup_next_line(st))
        for n in ("verify", "drift"):
            self.assertEqual(S.job_pill(n, st["jobs"][n])[0], "waiting")
        self.assertFalse([i for i in self.svc.fix_items() if i["area"] in ("problem", "drift")])
        step = next(x for x in st["checklist"] if x[0] == "VERIFY PASSED")
        self.assertFalse(step[1])
        self.assertIn("Part 1 of 2 done", step[2])
        html = S.render_changes(self.svc.changes_status(), {})
        self.assertIn("part 1 of 2 done", html)
        self.assertNotIn("nothing left to change", html)
        self.assertNotIn("Applied and checked", html)
        # part 2: the queued plan, then the owner's Apply
        self.plan()
        self.assertIn("Part 2 of 2. Apply will make", S.render_changes(self.svc.changes_status(), {}))
        ap = self.apply()
        self.assertEqual((ap["rc"], ap["verify_rc"]), (0, 0), self.log("verify")[-3000:])
        self.assertFalse(S.apply_part1(ap))
        self.assertNotIn("plan", self.svc.queue)
        self.assertTrue(self.verified())
        self.assertIsNone(self.svc.sweep["blocked"])
        self.assertEqual(self.sent, [])
        self.assertIsNone(self.svc.status()["apply_waiting"])
        # a format edited from here on is a failure again
        self.radarr.mem.cfs = []
        self.svc.run_job("verify")
        self.assertIn("verify failed", self.svc.problems)

    def test_part_two_applied_elsewhere_or_a_rollback_ends_the_wait(self):
        ap = self.part_one()
        later = S.iso(S.local_dt(ap["at"]) + datetime.timedelta(hours=1))
        self.svc.jobs["verify"] = {"rc": 0, "summary": "VERIFY PASSED", "last": later, "passed": later}
        self.assertIsNone(self.svc.apply_waiting())
        html = S.render_changes(self.svc.changes_status(), {})
        self.assertNotIn("art 1 of 2 done", html)
        self.assertNotIn("p-bad", S.render_apply_state(self.svc.changes_status()["apply"]))
        self.assertIn("when it ran again", S.render_apply_state(self.svc.changes_status()["apply"]))
        rb = dict(ap, rolled_back={"name": "a.json", "at": later})
        self.assertFalse(S.apply_part1(rb))
        h = S.render_apply_state(rb)
        self.assertIn("The config changed after this Apply", h)
        self.assertNotIn("art 1 of 2 done", h)
        # a library set up long ago: part 1's own check passed, so a later pass says nothing about part 2
        self.assertTrue(S.apply_part1(dict(ap, verify_rc=0, verify_job={"passed": later})))

    def test_part_two_is_planned_when_another_app_is_down_at_the_check(self):
        self.plan()
        with mock.patch.object(S, "verify_unreachable_only", lambda *a: ["sonarr"]), \
                mock.patch.object(S, "setup_waiting", lambda *a: ""):
            ap = self.apply()
            self.assertEqual(S.apply_outcome(ap), "down")
        self.assertIn("plan", self.svc.queue)

    def test_a_real_failure_between_the_parts_is_red(self):
        self.part_one()
        self.radarr.mem.profiles[0]["minFormatScore"] = 7         # a hand edit part 1 didn't make
        self.svc.run_job("verify")
        self.assertIn("VERIFY FAILED", self.svc.jobs["verify"]["summary"])
        self.assertIn("verify failed", self.svc.problems)
        self.assertTrue(self.rows()[1])

    def test_a_radarr_that_is_down_between_the_parts_is_red(self):
        self.part_one()
        self.radarr.down = True
        self.svc.run_job("verify")
        self.assertIn("verify failed", self.svc.problems)

    def test_the_words_of_a_locked_search(self):
        self.part_one()
        word, plain, _d = S.sweep_reason_words("error", self.svc.sweep["blocked"])
        self.assertEqual(word, "held")
        self.assertIn("Part 1 of 2 done", plain)
        self.assertNotIn("failed", plain)
        self.assertEqual(S.held_cause(self.svc.sweep["blocked"]), "setup")


class AfterAnApplyThatWorked(unittest.TestCase):
    """H-03: written, then only the config check after it failed: one row, one wording, one push"""

    DOWN = {"at": "2026-12-10T09:00:00", "rc": 0, "summary": "APPLY OK: invariants hold", "verify_rc": 1,
            "verify_summary": "VERIFY FAILED - the sweep is locked. Why: radarr: configured but not reachable",
            "verify_down": ["radarr"]}
    LINES = ["  FAIL  radarr: configured but not reachable", "",
             "VERIFY FAILED - the sweep is locked. Why: radarr: configured but not reachable"]
    WRONG = ["  FAIL  radarr: Made.Up.Movie.2011.1080p", "",
             "VERIFY FAILED - the sweep is locked. Why: radarr: Made.Up.Movie.2011.1080p"]

    def test_outcomes(self):
        o = S.apply_outcome
        self.assertEqual(o(self.DOWN), "down")
        self.assertEqual(o(dict(self.DOWN, verify_down=None)), "check")
        self.assertEqual(o(dict(self.DOWN, rc=1)), "write")
        self.assertEqual(o(dict(self.DOWN, promote_error="disk full")), "write")
        self.assertEqual(o(dict(self.DOWN, verify_rc=0)), "ok")
        self.assertIsNone(o({"rc": None}))

    def service(self, lines, ap):
        tmp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, tmp, True)
        path = os.path.join(tmp, "instances.json")
        I.wjson(path, {"state_dir": os.path.join(tmp, "state"), "connection": {"method": "static"}, "instances": {
            "radarr": NewUser.lib("radarr", "http://radarr:7878")}, "service": {"jobs": {}}})
        self.sent = []
        svc = S.Service(path, notifier=lambda title, msg: self.sent.append(msg))
        svc.apply_result = ap
        svc._record_verify(svc.clock(), 1, lines)
        return svc

    def test_one_amber_row_with_check_config_again(self):
        svc = self.service(self.LINES, self.DOWN)
        st = svc.status()
        self.assertIsNone(st["apply_failed"])
        rows = S.status_lists(st)[0]
        said = [r for r in rows if "check" in r and "radarr" in r]
        self.assertEqual(len(said), 1, rows)
        self.assertIn("class='warn", said[0])
        self.assertIn("Applied; the config check couldn&#x27;t reach radarr", said[0])
        self.assertIn("Check config again", said[0])
        self.assertNotIn("Some changes may have gone through", "".join(rows))
        self.assertNotIn("Run plan again", said[0])
        items = [i for i in svc.fix_items() if i["area"] == "problem"]
        self.assertEqual(len(items), 1, items)
        self.assertIn("couldn't reach radarr", items[0]["detail"])
        self.assertEqual(items[0]["run"], "verify")
        self.assertEqual(len(self.sent), 1)
        self.assertIn("Applied; the config check couldn't reach radarr", self.sent[0])
        self.assertIn("Applied; the config check couldn't reach radarr", S.render_apply_state(self.DOWN))

    def test_a_check_that_found_a_wrong_score_stays_red(self):
        svc = self.service(self.WRONG, dict(self.DOWN, verify_down=None, verify_summary=self.WRONG[-1]))
        rows = S.status_lists(svc.status())[0]
        self.assertIn("class='bad", "".join(r for r in rows if "Applied, but the config check failed" in r))
        self.assertNotIn("Some changes may have gone through", "".join(rows))


class SetupStaysDone(NewUser):
    """H-02"""

    def step(self, detail):
        st = self.svc.status()
        st["guards"] = [{"guard": "cache", "state": "ok", "detail": "40% used"},
                        {"guard": "parity", "state": "wait", "detail": detail}]
        return next(x for x in self.svc.checklist(st) if x[0] == "guards working")

    def test_a_busy_check_works(self):
        self.assertTrue(self.step("disk clear is running")[1])

    def test_a_check_that_cannot_be_read_does_not(self):
        s = self.step("cannot read /proc/mdstat")
        self.assertFalse(s[1])
        self.assertIn("parity", s[2])


class OnlyWatch(NewUser):
    """UI-FIRSTRUN-1: every library Read only is a finished setup, not a broken one"""

    def setUp(self):
        super().setUp()
        self.svc = self.service({"radarr": self.lib("radarr", self.radarr.url, mode="protect")})
        self.svc.save_key("RADARR_API_KEY", R_KEY)

    def test_the_config_check_is_not_needed_and_the_search_stays_locked(self):
        verified = os.path.join(self.tmp, "state", "verified.json")
        with open(verified, "w") as fh:
            fh.write("{}")                                       # from a time when a library was Managed
        for _ in range(3):
            self.assertEqual(self.svc.run_job("verify"), 1)
        self.assertIn("VERIFY NOT NEEDED", self.svc.jobs["verify"]["summary"])
        self.assertEqual((self.sent, self.svc.problems), ([], {}))
        self.assertFalse(S.job_failing("verify", self.svc.jobs["verify"]))
        self.assertFalse(os.path.exists(verified))
        self.assertFalse(self.svc.verify_ok())
        self.assertTrue(self.svc.sweep["blocked"])
        self.assertEqual(self.radarr.mem.writes, [])
        st = self.svc.status()
        self.assertFalse({"VERIFY PASSED", "sweep enabled"} & set(S.setup_left(st)))
        h = S.render(st)
        self.assertNotIn("Config check failed", h)
        self.assertNotIn("Review the plan and apply it", h)
        self.assertIn("not needed", h)

    def test_a_search_of_read_only_libraries_still_needs_its_pass(self):
        self.svc.cfg["sweep"]["protected_libraries"] = ["radarr"]
        self.assertFalse({"VERIFY PASSED", "sweep enabled"} & set(self.svc.setup_not_needed()))


class OnlyRadarr(NewUser):
    """E-01, E-02: the example names a Sonarr this user doesn't have"""

    def setUp(self):
        super().setUp()
        self.svc = self.service({"radarr": self.lib("radarr", self.radarr.url),
                                 "sonarr": self.lib("sonarr", "http://sonarr:8989", mode="protect")})
        self.svc.save_key("RADARR_API_KEY", R_KEY)

    def example(self):
        with open(os.path.join(S.HERE, "config", "instances.example.json"), encoding="utf-8") as fh:
            return json.load(fh)

    def remove(self, cfg, name="sonarr"):
        mutate, what = S.instance_remove_mutation({"instance": name}, cfg)
        mutate(cfg)
        return what

    def test_remove_takes_it_out_of_a_leaving_soon_that_is_off(self):
        c = self.example()                          # what the first start writes
        self.assertIn("sonarr", c["leaving_soon"]["libraries"])
        self.assertEqual(S.config_refs_where(c, "sonarr", removing=True), [])
        self.remove(c)
        self.assertEqual(list(c["leaving_soon"]["libraries"]), ["radarr"])
        self.assertEqual(list(c["instances"]), ["radarr"])

    def test_a_leaving_soon_that_is_on_still_refuses(self):
        c = self.example()
        c["leaving_soon"]["enabled"] = True
        with self.assertRaisesRegex(ValueError, "Leaving Soon"):
            self.remove(c)
        self.assertIn("sonarr", c["instances"])

    def test_the_missing_key_names_the_library_and_the_way_out(self):
        self.assertNotEqual(self.svc.run_plan(), 0)                 # plan still fails closed
        said = self.svc.plan_result["summary"]
        self.assertIn("no key for sonarr", said)
        h = S.error_html(S.error_words(said))
        self.assertIn("No key is saved for sonarr", h)
        self.assertIn("/settings?tab=libraries#rmlib-sonarr", h)
        self.assertIn("if you don't use sonarr", h)
        two = S.error_words("STOP: no key for sonarr (SONARR_API_KEY), tv (TV_API_KEY): save it on the page")
        self.assertIn("sonarr and tv", two.said)

    def test_finish_with_radarr_alone(self):
        """Remove… sonarr on the page, then plan and both Applies to a passed config check"""
        page = S.render_instance_forms({"modes": {"radarr": {"app": "radarr", "refs": []},
                                                  "sonarr": {"app": "sonarr", "refs": S.config_refs_where(
                                                      self.svc.cfg, "sonarr", removing=True)}}})
        self.assertEqual(page.count("Remove…"), 2)
        mutate, what = S.instance_remove_mutation({"instance": "sonarr"}, self.svc.cfg)
        draft = S.wizard_draft_from_config(self.svc.cfg)
        self.svc.save_config(mutate, what)
        self.assertEqual([x[0] for x in S.wizard_libraries(draft, self.svc.cfg)], ["radarr"])
        for _part in (1, 2):
            self.plan()
            ap = self.apply()
        self.assertEqual((ap["rc"], ap["verify_rc"]), (0, 0), self.log("verify")[-2000:])
        self.assertEqual(self.sent, [])

    def usage(self, names):
        r = subprocess.run([sys.executable, S.ARRTOOL] + self.svc.flags() + ["profile-usage", "--names", names],
                           capture_output=True, text=True, timeout=60)
        self.assertEqual(r.returncode, 0, r.stderr)
        return json.loads(r.stdout.strip().splitlines()[-1])["libraries"]

    def test_profiles_are_read_library_by_library(self):
        u = self.usage("radarr,sonarr,nope")
        self.assertEqual([(p["name"], p["titles"]) for p in u["radarr"]["profiles"]], [("HD-1080p", 1)])
        self.assertIsNone(u["radarr"]["error"])
        self.assertIn("no key for sonarr", u["sonarr"]["error"])
        self.assertNotIn("not found", u["sonarr"]["error"])
        self.assertIn("not found", u["nope"]["error"])


if __name__ == "__main__":
    unittest.main()
