"""The service's job loop: the --apply hold for qbit-signals and qbit-category, space-pause's "torrents still
stopped" alert, the per-requester Leaving Soon notice, and Leaving Soon's Clear in Seerr… through the page, its JSON
answers and a STOP shown to the owner. Offline.
Run: python3 -m unittest discover -s tests -v"""
import json, os, subprocess, sys, unittest
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.dirname(HERE))
import _testenv  # noqa: E402,F401  each test starts clean (tests/_testenv.py)
import arrtool as T  # noqa: E402
import service as S  # noqa: E402
import test_changes as CH  # noqa: E402
import test_container as C  # noqa: E402
import test_ls_delete as LD  # noqa: E402

SP_KEY = "space pause: torrents still stopped"


class Jobs(CH.Base):
    def setUp(self):
        super().setUp()
        self.argv = {}
        run = self.runner.run

        def record(name, args, log, should_abort=lambda: False):
            self.argv[name] = list(args)
            return run(name, args, log, should_abort)
        self.runner.run = record
        self.runner.lines = {}


class ApplyHold(Jobs):
    """the hold decides whether a scheduled qbit-signals / qbit-category run gets --apply"""

    def run_(self, name):
        self.runner.lines[name] = [f"{name.upper()}: report"]
        self.svc.run_job(name)
        return "--apply" in self.argv[name]

    def set_(self, name, apply=True, writes=True, moves=True):
        self.svc.svc["jobs"][name] = {"enabled": True, "every_hours": 1, "apply": apply}
        self.svc.cfg["qbit"] = {"url": "http://qb.invalid:8080"}
        self.svc.cfg["qbit_writes"] = {"enabled": writes, "category_moves": {
            "enabled": moves, "rules": [{"from": "radarr", "to": "radarr-seeding"}]}}

    def test_each_check_holds_the_apply(self):
        for name in ("qbit-signals", "qbit-category"):
            with self.subTest(name=name):
                self.svc.svc["jobs"].pop(name, None)
                self.svc.cfg.pop("qbit_writes", None)
                self.assertEqual(self.svc.qbit_job_apply_hold(name),
                                 f"report only: nothing is changed until you tick “{S.APPLY_TICK[name][0].split(' (')[0]}”"
                                 " on its row on Settings → Schedule")
                self.assertFalse(self.run_(name))                      # default config
                self.set_(name, writes=False)
                self.assertEqual(self.svc.qbit_job_apply_hold(name), "report only: qBittorrent's buttons are off "
                                 "(Settings → Integrations → qBittorrent (Turn qBittorrent buttons on…))")
                self.assertFalse(self.run_(name))
                self.set_(name, apply="yes")                           # only true itself counts
                self.assertFalse(self.run_(name))
                self.set_(name)
                self.svc.config_error = "instances.json: Expecting value"
                self.assertEqual(self.svc.qbit_job_apply_hold(name), "changes paused: instances.json: Expecting value")
                self.assertFalse(self.run_(name))
                self.svc.config_error = None
                self.assertIsNone(self.svc.qbit_job_apply_hold(name))
                self.assertTrue(self.run_(name))                       # everything on
                self.svc.cfg.pop("qbit")                                # writes need a qbit block too
                self.assertFalse(self.run_(name))

    def test_category_moves_off_holds_only_qbit_category(self):
        self.set_("qbit-category", moves=False)
        self.set_("qbit-signals", moves=False)
        self.assertEqual(self.svc.qbit_job_apply_hold("qbit-category"),
                         "report only: category moves are off (set in the config file: qbit_writes.category_moves, "
                         "docs/download-clients.md)")
        self.assertFalse(self.run_("qbit-category"))
        self.assertTrue(self.run_("qbit-signals"))


class SpacePauseAlert(Jobs):
    """space-pause's only signal when it can't start the downloads it stopped"""
    HELD = ["space-pause: on; 3.0 GB free; 2 torrents held",
            "SPACE PAUSE RESUME HELD: qbit_writes.enabled is off, so 2 torrents stay stopped"]
    FAILED = ["space-pause: on; 60.0 GB free; 2 torrents held",
              "SPACE PAUSE RESUME FAILED: qBittorrent refused to start 2 torrents"]

    def run_(self, lines, rc):
        self.svc.svc["jobs"]["space-pause"] = {"enabled": True, "every_hours": 0.25}
        self.runner.lines["space-pause"] = lines
        self.runner.rcs["space-pause"] = rc
        self.svc.run_job("space-pause")

    def test_held_opens_a_problem_and_a_start_resolves_it(self):
        self.assertEqual(S.ALERT_LEVELS[SP_KEY], "high")
        self.run_(self.HELD, 1)
        self.assertIn(SP_KEY, self.svc.problems)
        self.assertIn("2 torrents stay stopped", self.svc.problems[SP_KEY]["msg"])
        self.assertTrue(any(S.alert_title(SP_KEY) in x for x in self.sent), self.sent)
        self.assertFalse(any("job failed" in x for x in self.sent), self.sent)
        self.assertNotIn("job failed: space-pause", self.svc.problems)
        self.run_(["space-pause: on; 60.0 GB free; 2 torrents held",
                   "SPACE PAUSE: started 2 torrents again (free space is back)"], 0)
        self.assertNotIn(SP_KEY, self.svc.problems)
        self.assertIn(f"Optimizearr: fixed: {S.alert_noun(SP_KEY)}", self.sent)

    def test_nothing_held_resolves_it(self):
        self.run_(self.FAILED, 1)
        self.assertIn(SP_KEY, self.svc.problems)
        self.run_(["space-pause: on; 60.0 GB free; 0 torrents held"], 0)
        self.assertNotIn(SP_KEY, self.svc.problems)

    def test_a_report_line_alone_does_not_resolve_it(self):
        self.run_(self.FAILED, 1)
        self.run_(["space-pause: on; 60.0 GB free; 2 torrents held"], 0)     # still holding: stays open
        self.assertIn(SP_KEY, self.svc.problems)

    def test_turned_off_while_up(self):
        """turned off, it resolves once its state holds no torrent it stopped
        (more in test_alert_targets.SpacePauseAlert)"""
        self.run_(self.HELD, 1)
        self.svc.svc["jobs"]["space-pause"] = {"enabled": False}
        self.svc._settle_problems()
        self.assertNotIn(SP_KEY, self.svc.problems)                 # no space-pause.json: nothing held


class RequesterNotice(C.ServiceBase):
    """LEAVING SOON FOR <hash>: goes now, and only to the target set for that requester"""

    def setUp(self):
        super().setUp()
        self.h = T._ls_user_hash("Ann")
        self.cfg["notify"] = {"ntfy_url": "http://ntfy.invalid/owner", "targets": [
            {"type": "ntfy", "url_env": "R8_ANN_URL", "requester": "Ann"},
            {"type": "ntfy", "url_env": "R8_ALL_URL"}]}
        env = mock.patch.dict(os.environ, {"R8_ANN_URL": "http://ntfy.invalid/ann",
                                           "R8_ALL_URL": "http://ntfy.invalid/all"})
        env.start()
        self.addCleanup(env.stop)
        self.cfg["service"] = {"jobs": {k: {"enabled": False} for k in ("drift", "verify", "audit", "groups-report")}}
        C.I.wjson(self.cpath, self.cfg)
        self.runner = C.FakeRunner()
        self.svc = S.Service(self.cpath, runner=self.runner, clock=self.clock)    # the real notifier: per target
        self.posts = []
        p = mock.patch.object(S.Service, "_post_target",
                              lambda svc, t, url, title, msg, level, key: self.posts.append((url, title, msg, key)))
        p.start()
        self.addCleanup(p.stop)

    def run_(self, *lines):
        self.runner.lines = {"leaving-soon": ["LEAVING SOON: 0 added"] + list(lines)}
        self.svc.run_job("leaving-soon")

    def service_log(self):
        p = os.path.join(self.cfg["state_dir"], "logs", "service.log")
        if not os.path.exists(p):
            return ""
        with open(os.path.join(self.cfg["state_dir"], "logs", "service.log")) as fh:
            return fh.read()

    def test_only_that_requesters_target(self):
        self.assertRegex(self.h, r"^[0-9a-f]{16}\Z")
        self.run_(f"LEAVING SOON FOR {self.h}: 2 titles you asked for leave in 7 days: Alpha, Bravo")
        self.assertEqual(self.posts, [("http://ntfy.invalid/ann", "Leaving soon: titles you requested",
                                       "2 titles you asked for leave in 7 days: Alpha, Bravo", S.LS_FOR + self.h)])
        log = self.service_log()
        self.assertIn(f"requester notice {self.h}", log)
        self.assertNotIn("Alpha", log)
        self.assertNotIn("Ann", log)

    def test_redacted(self):
        self.run_(f"LEAVING SOON FOR {self.h}: see http://x/?apikey=0123456789abcdef0123456789abcdef")
        self.assertEqual(len(self.posts), 1)
        self.assertNotIn("0123456789abcdef0123456789abcdef", self.posts[0][2])

    def test_other_hash_shapes_ignored(self):
        self.run_(f"LEAVING SOON FOR {self.h[:15]}: 1 title", f"LEAVING SOON FOR {self.h.upper()}A: 1 title",
                  f"LEAVING SOON FOR {'ABCDEF0123456789'}: 1 title")
        self.assertEqual(self.posts, [])
        self.assertNotIn("requester notice", self.service_log())

    def test_a_hash_no_target_takes_sends_nothing(self):
        self.run_("LEAVING SOON FOR 0123456789abcdef: 1 title you asked for leaves in 7 days")
        self.assertEqual(self.posts, [])                         # not the catch-all target, not the owner's topic
        self.assertIn("requester notice 0123456789abcdef", self.service_log())


class SeerrPage(LD.Page):
    """Clear in Seerr… confirmed through the page, the non-HTML answers, and an ls-delete STOP"""

    def json_(self, ck):
        return dict(self.origin, **ck)

    def test_seerr_confirmed_adds_understood(self):
        self.start()
        ck = self.set_password()
        self.ls_cfg()
        self.fake_run(self.PREVIEW)
        form = [("op", "seerr"), ("sel", "radarr:tmdb:101"), ("confirmed", "1")]
        code, _, h = self.req("POST", S.LS_DELETE_POST, self.html(ck), form)
        self.assertEqual(code, 303)
        self.assertIn("error=", h["Location"])                   # no tick: nothing ran
        self.assertEqual(self.ran, [])
        code, _, h = self.req("POST", S.LS_DELETE_POST, self.html(ck), form + [("understood", "1")])
        self.assertEqual(code, 303)
        self.assertIn("msg=", h["Location"])
        self.assertEqual(self.ran[-1][-4:], ["ls-delete", "--seerr-only", "--sel=radarr:tmdb:101", "--understood"])
        self.assertNotIn("--seerr-clear", self.ran[-1])

    def test_json_preview_and_result(self):
        self.start()
        ck = self.set_password()
        self.ls_cfg()
        self.fake_run(self.PREVIEW)
        form = [("op", "delete"), ("sel", "radarr:tmdb:101")]
        code, body, _ = self.req("POST", S.LS_DELETE_POST, self.json_(ck), form)
        self.assertEqual(code, 200, body)
        self.assertEqual(json.loads(body), {"ok": True, "preview": self.PREVIEW})
        self.assertEqual(self.ran[-1][-1], "--preview")
        code, body, _ = self.req("POST", S.LS_DELETE_POST, self.json_(ck), form + [("confirmed", "1"),
                                                                                    ("understood", "1")])
        self.assertEqual(code, 200, body)
        self.assertEqual(json.loads(body), {"ok": True, "message": "Deleted 1"})
        self.assertEqual(self.ran[-1][-2:], ["--sel=radarr:tmdb:101", "--understood"])

    def test_stop_is_shown_redacted(self):
        self.start()
        ck = self.set_password()
        self.ls_cfg()
        key = "0123456789abcdef0123456789abcdef"

        def run(args, timeout):
            self.ran.append(args)
            return subprocess.CompletedProcess(args, 2, "", f"\nSTOP: radarr: refused at http://r/?apikey={key}\n")
        self.ran = []
        self.svc.act_runner = run
        form = [("op", "delete"), ("sel", "radarr:tmdb:101"), ("confirmed", "1"), ("understood", "1")]
        code, _, h = self.req("POST", S.LS_DELETE_POST, self.html(ck), form)
        self.assertEqual(code, 303)
        fid = h["Location"].split("error=")[1].split("&")[0]
        shown = str(self.svc.flash[fid])
        self.assertTrue(shown.startswith("radarr: refused at"), shown)
        self.assertNotIn("STOP", shown)
        self.assertNotIn(key, shown)
        self.svc.act_at.clear()                                  # past the one-send-per-ACT_EVERY limit
        code, body, _ = self.req("POST", S.LS_DELETE_POST, self.json_(ck), form)
        self.assertEqual(code, 400)
        self.assertTrue(body.decode().startswith("radarr: refused at"), body)
        self.assertNotIn(key, body.decode())


if __name__ == "__main__":
    unittest.main()
