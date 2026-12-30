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
        # 1.2.3 (U1-1): what part 1 is, in words; nothing about an upgrade search it can't cause
        html = S.render_changes(self.svc.changes_status(), {})
        self.assertIn("Part 1 of 2. Apply will make", html)
        self.assertIn(S.PART1_WORDS, html)
        self.assertNotIn("The search may upgrade", html)
        self.assertNotIn("ollout round", html)
        pd = self.svc.plan_details()
        self.assertIn(f"<b>Part 1 of 2.</b> {S.PART1_WORDS}", S.apply_confirm_text({}, pd, self.svc.cfg))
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
        html = S.render_changes(self.svc.changes_status(), {})
        self.assertIn("Part 2 of 2. Apply will make", html)
        self.assertIn("The search may upgrade", html)
        self.assertNotIn(S.PART1_WORDS, S.apply_confirm_text({}, self.svc.plan_details(), self.svc.cfg))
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
        # the real waits between a job's first questions are 10 and 20 seconds: its own start script makes them short
        start = os.path.join(self.tmp, "short_waits.py")
        with open(start, "w", encoding="utf-8") as fh:
            fh.write(f"import sys\nsys.path.insert(0, {S.HERE!r})\nimport arrtool\nassert len(arrtool.PROBE_WAITS) == 2\n"
                     "arrtool.PROBE_WAITS[:] = [0.01, 0.01]\narrtool.run_script()\n")
        self.svc.runner = S.Runner([sys.executable, start])
        self.svc.run_job("verify")
        self.assertIn("retry 2 in 0.01s", self.log("verify"))
        # 1.2.7 (U8-2): red at once, and said once its second look ten minutes later finds it down too
        self.assertTrue(S.job_failing("verify", self.svc.jobs_now()["verify"]))
        self.assertTrue(self.svc.sweep["blocked"])
        self.svc.run_job("verify")
        # one problem for the app, with what failed because of it, in place of one for each job
        self.assertEqual(self.svc.problems["app not answering"]["jobs"], ["verify"])
        self.assertTrue(S.job_failing("verify", self.svc.jobs_now()["verify"]))

    def test_the_words_of_a_locked_search(self):
        self.part_one()
        word, plain, _d = S.sweep_reason_words("error", self.svc.sweep["blocked"])
        self.assertEqual(word, "held")
        self.assertIn("Part 1 of 2 done", plain)
        self.assertNotIn("failed", plain)
        self.assertEqual(S.held_cause(self.svc.sweep["blocked"]), "setup")


def x265(name, group="QxR", cause="no_tier_match", item=1):
    return {"cause": cause, "title": f"Made Up {item}", "item": item, "name": name, "group": group, "tier": "sev"}


# two names Apply settles, one without the codec, one without the group, one with no release name
MISSCORED = [x265("Made.Up.1.2011.1080p.BluRay.x265-QxR", item=1), x265("Made.Up.2.2011.1080p.BluRay.x265-QxR", item=2),
             x265("Made.Up.3.2011.1080p.BluRay-QxR", item=3), x265("Made.Up.4", cause="name_lacks_group", item=4),
             x265("", cause="no_release_name", item=5)]


class FirstDay(NewUser):
    """1.2.3 (FIRST): what a page says before a library's first full Apply, between its two parts, and after it"""

    def report(self, *libs):
        counts = {"no_tier_match": 3, "name_lacks_group": 1, "no_release_name": 1}
        I.wjson(os.path.join(self.tmp, "state", S.REPORTS["mismatches"]), {"at": S.iso(self.svc.clock()), "instances": {
            n: {"app": "radarr", "counts": dict(counts), "rows": [dict(r) for r in MISSCORED]} for n in libs}})

    def misscored(self, lib="radarr"):
        """(the rows that count, the ones that wait) of one library"""
        rows = [i for i in self.svc.fix_items() if i["area"] == "misscored" and i["library"] == lib]
        return {i["id"].rsplit(":", 1)[1]: i for i in rows if S.fix_row_live(i)}, [i for i in rows if not S.fix_row_live(i)]

    def set_up(self, *names):
        I.wjson(os.path.join(self.tmp, "state", T.SETUP_DONE_FILE), {"done": {n: "2026-01-01T00:00:00" for n in names}})

    def waits(self, lib="radarr"):
        todo, wait = self.misscored(lib)
        self.assertEqual([(i["what"], i["fix"], i["link"]) for i in wait],
                         [("2 files: x265 file matches no rank", S.FIRST_APPLY_WAITS, "/changes")])
        # the name without the codec, and every other cause, stay as they are
        self.assertEqual(sorted(todo), ["name_lacks_group", "no_release_name", "no_tier_match"])
        self.assertEqual(todo["no_tier_match"]["what"], "1 file: x265 file matches no rank")
        self.assertIn("lacks the codec: press Rename…", todo["no_tier_match"]["fix"])
        self.assertNotIn("Ladder", todo["no_tier_match"]["fix"])

    def as_before(self, lib="radarr"):
        todo, wait = self.misscored(lib)
        self.assertEqual(wait, [])
        self.assertEqual(todo["no_tier_match"]["what"], "3 files: x265 file matches no rank")
        self.assertIn("Ladder → Groups", todo["no_tier_match"]["fix"])

    def test_from_before_the_first_apply_to_after_it(self):
        self.report("radarr")
        self.as_before()                                 # nothing has said yet that it was never set up: as always
        self.svc.run_job("verify")
        self.assertEqual(self.svc.first_day(), {"radarr": "first"}, self.log("verify")[-2000:])
        self.waits()
        # the number to do is the rows shown as to do, and Status counts the files of those only
        self.assertEqual(self.svc.fix_counts()["misscored"], 3)
        mc = self.svc._safe_mismatch_counts()
        self.assertEqual((mc["files"], mc["groups"]), (3, 3))
        h = S.render_fix(self.svc.fix_items(), area="misscored")
        self.assertIn("3 to do, 1 note", h)
        self.assertIn("3 files in 3 groups. <a href='/mismatches'>", h)      # the note is no group of its own
        self.assertIn("These wait for your first Apply", h)
        self.assertIn("href='/changes'", h)
        h = S.render_mismatches(self.svc.mismatches(), lambda *a: [], first=self.svc.first_day())
        self.assertEqual(h.count("2 files wait for your first Apply"), 2)      # the lead, and the library's own group
        self.assertIn("1 file matched no rank: their names lack the codec", h)
        self.assertNotIn("place it on the", h)
        self.assertIn("place it on the", S.render_mismatches(self.svc.mismatches(), lambda *a: []))
        self.svc.jobs["verify"] = {}                     # the plan alone says it too
        self.plan()
        self.assertEqual(self.svc.first_day(), {"radarr": "first"})
        self.assertEqual(self.apply()["rc"], 0, self.log("apply")[-3000:])
        self.assertEqual(self.svc.first_day(), {"radarr": "part2"})
        self.assertTrue(self.svc.never_applied())        # part 1 alone sets nothing up yet
        self.waits()
        self.plan()
        self.assertEqual(self.svc.first_day(), {"radarr": "part2"})
        lib = self.svc.plan_details()["libraries"][0]
        new = [a for a, b in lib["rows"] if b == S.PLAN_NEW_FORMAT]
        h = S.render_plan_rows(lib)
        self.assertGreater(len(new), 40)
        self.assertIn(f"<details class=plannew><summary>Adds {len(new)} formats</summary>", h)
        # every other row stays in the table, above the closed line
        table = h[:h.index("<details class=plannew>")]
        self.assertEqual(table.count("<tr><td>"), len(lib["rows"]) - len(new))
        self.assertIn("Quality profile HD-1080p", table)
        self.assertIn("Min score (Minimum Custom Format Score): 0", table)
        self.assertNotIn("minFormatScore", table)
        pd = self.svc.plan_details()
        h = S.apply_confirm_text({"plan": ""}, pd, self.svc.cfg)
        self.assertIn("this plan sets up radarr for the first time.", h)
        self.assertIn("Upgrade until score (Upgrade Until Custom Format Score)", h)
        self.assertNotIn("your saved config", h)
        ap = self.apply()
        self.assertEqual((ap["rc"], ap["verify_rc"]), (0, 0), self.log("verify")[-3000:])
        self.assertEqual(self.svc.first_day(), {})
        self.as_before()
        # a failed check takes verified.json away: a library that was set up stays set up
        os.remove(os.path.join(self.tmp, "state", "verified.json"))
        self.svc.jobs["verify"] = {"rc": 1, "summary": "VERIFY WAITING - x: radarr (not applied yet). Next: plan"}
        self.assertEqual(self.svc.first_day(), {})
        self.assertFalse(self.svc.never_applied())

    def test_one_library_set_up_and_one_not(self):
        self.svc.cfg["instances"]["radarr2"] = dict(self.svc.cfg["instances"]["radarr"])
        self.set_up("radarr2")
        self.svc.jobs["verify"] = {"rc": 1, "summary": "VERIFY WAITING - the sweep is locked until setup is applied: radarr "
                                                       "(not applied yet), radarr2 (not applied yet). Next: plan, then apply"}
        self.report("radarr", "radarr2")
        self.assertEqual(self.svc.first_day(), {"radarr": "first"})
        self.waits("radarr")
        self.as_before("radarr2")
        self.assertFalse(self.svc.never_applied())
        self.svc.cfg["instances"]["radarr"]["mode"] = "protect"      # Read only: no Apply is to come
        self.assertEqual(self.svc.first_day(), {})

    def test_only_what_arrtool_found_never_set_up(self):
        for line in ("VERIFY FAILED - the sweep is locked. Why: radarr (not applied yet)", "DRIFT:\n  radarr: x", "",
                     "VERIFY WAITING - the sweep is locked until you apply: Optimizearr 9.9.9 has 3 changes to apply in 1 "
                     "library. Next: plan, then apply"):
            self.svc.jobs["verify"] = {"rc": 1, "summary": line}
            self.assertEqual(self.svc.first_day(), {}, line)

    def test_a_cut_list_counts_no_file_it_cannot_prove(self):
        v = {"counts": {"no_tier_match": 900}, "rows": [dict(r) for r in MISSCORED[:3]], "marks": {"no_tier_match": ["a"]}}
        wait, rest = S.first_apply_split(v)
        self.assertEqual((wait, rest["counts"], len(rest["rows"]), rest["marks"]), (2, {"no_tier_match": 898}, 1, {}))
        v["rows"] = v["rows"][:2]                        # every name listed carries both
        self.assertEqual(S.first_apply_split(v)[0], 900)
        self.assertEqual(S.first_apply_split({"counts": {"scores_as_x264": 4}, "rows": []})[0], 0)

    def test_real_problems_stay(self):
        """a refused key, an app that is down, a file that is gone and a held search are said as after setup"""
        self.report("radarr")
        self.svc.jobs["verify"] = {"rc": 1, "summary": "VERIFY WAITING - x: radarr (not applied yet). Next: plan"}
        I.wjson(os.path.join(self.tmp, "state", S.REPORTS["fleet"]), {"at": S.iso(self.svc.clock()), "instances": {
            "radarr": {"app": "radarr", "health": [], "findings": [
                {"check": "file-loss", "sev": "danger", "msg": "3 files are gone", "fix": "Look at the disk"}]}},
            "unreachable": ["sonarr"], "connect_errors": {"sonarr": "401 Unauthorized"}})
        self.svc.problems = {"fleet problems": {"since": S.iso(self.svc.clock()), "msg": "sonarr: not reachable"}}

        def others():
            return [(i["id"], i["what"], i["detail"], i["fix"], bool(i.get("info"))) for i in self.svc.fix_items()
                    if i["area"] != "misscored"]

        def status():
            st = self.svc.status()
            return S.status_lists(st)[0], [g for g in st["guards"]]
        first, bad = others(), status()
        self.assertEqual(self.svc.first_day(), {"radarr": "first"})
        self.set_up("radarr")
        self.assertEqual(self.svc.first_day(), {})
        self.assertEqual(first, others())
        self.assertEqual(bad, status())
        self.assertIn("3 files are gone", str(first))
        self.assertTrue(bad[0])


class FirstDayPages(unittest.TestCase):
    """1.2.3 (FIRST-3, FIRST-5): the first plan's rows, and Status' quiet line"""
    OPS = {"cf_create": [{"name": "New A"}, {"name": "New B"}],
           "cf_update": [{"old_name": "Mine", "body": {"name": "Theirs"}}], "cf_delete": [{"id": 1, "name": "Old", "why": "gone"}],
           "profile_update": [{"name": "HD", "changes": ["Upgrades Allowed: off -> on", "minFormatScore: 0 -> -1000",
                                                          "minUpgradeFormatScore: 1 -> 100"]}],
           "size_update": [{"name": "HD", "sizes": [{"quality": "WEBDL-1080p", "old": 1, "new": 4}]}],
           "mm_update": {"downloadPropersAndRepacks": "doNotPrefer"}, "qdef_update": [{"quality": "Bluray-1080p", "old": 1, "new": 4}]}

    def test_only_new_formats_fold(self):
        lib = {"instance": "a", "rows": S.plan_rows(self.OPS), "text": ""}
        h = S.render_plan_rows(dict(lib, setup="first"))
        table, fold = h.split("<details class=plannew>")
        self.assertIn("<summary>Adds 2 formats</summary>", fold)
        self.assertIn("<li>New A</li><li>New B</li>", fold)
        for x in ("Mine", "delete it (gone)", "Upgrades Allowed: off", "Size limits in HD", "Size limit Bluray-1080p",
                  "Media management", "Min score (Minimum Custom Format Score): 0", "Min upgrade step (Minimum Custom"):
            self.assertIn(x, table)
        self.assertNotIn("New A", table)
        after = S.render_plan_rows(lib)                  # a library that was set up: as it was
        self.assertNotIn("plannew", after)
        self.assertIn("<td>Format New A</td><td>add it (new)</td>", after)
        self.assertIn("Min score (Minimum Custom Format Score): 0", after)       # 1.3.0 (F4-6): in words here too
        one = S.render_plan_rows(dict(lib, setup="first", rows=S.plan_rows({"cf_create": [{"name": "File on disk"}]})))
        self.assertIn("Format File on disk", one)        # part 1's single format is no list
        self.assertNotIn("plannew", one)
        self.assertNotIn("No changes for this library", S.render_plan_rows(
            dict(lib, setup="first", rows=S.plan_rows({"cf_create": [{"name": "A"}, {"name": "B"}]}))))

    def test_the_confirm_sets_up_the_new_and_matches_the_rest(self):
        libs = [{"instance": "a", "changes": 2, "setup": "first"}, {"instance": "b", "changes": 1}]
        h = S.apply_confirm_text({"plan": ""}, {"libraries": libs}, {})
        self.assertIn("this plan sets up a for the first time and makes b match your saved config.", h)
        self.assertIn("this plan makes the libraries match your saved config.",
                      S.apply_confirm_text({"plan": ""}, {"libraries": libs[1:]}, {}))
        staged = [{"kind": "score", "instance": "c", "key": "av1", "value": "-1"}]
        note = S.unstaged_change_note(["a", "b"], staged, ["a"])
        self.assertIn("The other changes set up a for the first time.", note)
        self.assertIn("The changes in b don't come from what you staged", note)
        self.assertNotIn("back to your saved config", S.unstaged_change_note(["a"], staged, ["a"]))

    def test_a_long_cell_wraps_in_what_apply_changes(self):
        """"Upgrades Allowed turns on for HD-1080p" ran into the next column of the first plan's table; a short count
        keeps its one line"""
        lib = {"instance": "a", "changes": 2, "summary": {"profiles": 1, "other": 1}, "other_words": ["1 delay profile"],
               "upgrades_on": ["HD-1080p"]}
        h = S.render_apply_summary({}, {"libraries": [lib]}, {"at": "2026-01-01T00:00:00", "rc": 0}, ("current", "", ""))
        self.assertIn("<td class=long>Upgrades Allowed turns on for HD-1080p</td>", h)
        self.assertIn("<td>1 delay profile</td>", h)
        with open(os.path.join(S.HERE, "ui", "css", "86-fix113-look.css"), encoding="utf-8") as fh:
            self.assertIn("table.applytab td.long:is(:nth-child(3),:nth-child(4)){white-space:normal}", fh.read())

    def test_checks_that_never_ran_are_one_closed_line(self):
        new = list(S.RUN_NOW)[:6]
        au = {"version": "9.9.9", "plan": False, "old": 0, "new": new, "old_jobs": [], "due": [], "writers": []}
        h = S.after_update_html(au, quiet=True)
        self.assertTrue(h.startswith("<details "))
        self.assertNotIn(" open", h[:h.index(">")])
        self.assertNotIn("warn", h)
        self.assertIn("<b>6 checks</b>", h)
        self.assertIn(S.UPDATE_RUN_LABEL, h)             # the button is inside
        self.assertNotIn("small pri", h)
        self.assertIn("class='warn afterup'", S.after_update_html(dict(au, plan=True), quiet=True))
        # 1.2.10: closed too, under its own title
        self.assertIn("<b>Updated to 9.9.9</b>", S.after_update_html(dict(au, old=1, old_jobs=[[new[0], "update"]]), quiet=True))
        self.assertIn(f"<b>{S.AFTER_UPDATE_RERUN_TITLE}</b>", S.after_update_html(au))

    def test_the_plan_is_named_once(self):
        cl = [["VERIFY PASSED", False, ""], ["sweep enabled", False, ""]]
        st = {"checklist": cl, "plan_waiting": 5, "jobs": {}, "to_fix": {}, "first_day": {"a": "first"}}
        self.assertIn("Review the plan", S.needs_you_html(st))
        self.assertNotIn("Read the plan →", S.needs_you_html(st))
        self.assertIn("Read the plan →", S.needs_you_html(dict(st, first_day={})))
        self.assertIn("Read the plan →", S.needs_you_html(dict(st, setup_hidden=True)))
        cl[0][1] = True                                  # the line above is about another step
        self.assertIn("Read the plan →", S.needs_you_html(st))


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
