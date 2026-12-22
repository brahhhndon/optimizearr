"""A new user's first hour (1.1.3), end to end: made-up keys saved on the page only (secrets.json, no variable), a fake
Radarr on 127.0.0.1 (an in-memory one behind HTTP) and real arrtool processes started by a real Service.
Run: PYTHONPATH=tests python3 -m unittest test_new_user -v"""
import copy
import json
import os
import shutil
import stat
import sys
import tempfile
import unittest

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


if __name__ == "__main__":
    unittest.main()
