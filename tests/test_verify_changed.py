"""A config check that passed for settings that changed since (a Settings save): Status, Tasks and Changes say so in
amber with Check config again, never "the upgrade search may run"; and the upgrade search's refusal for it is an amber
wait in page words, not a red error in command words. Offline. Run: python3 -m unittest discover -s tests -v"""
import json, os, sys, unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.dirname(HERE))
import _testenv  # noqa: E402,F401  each test starts clean (tests/_testenv.py)
import arrtool as T  # noqa: E402
import service as S  # noqa: E402
import test_container as C  # noqa: E402
import test_integration as I  # noqa: E402

PASSED = "VERIFY PASSED - sweep unlocked for this exact tool/data/config."
REFUSED = "STOP: verify passed for a different tool/data/config. Run plan/apply/verify first."


class ConfigChangedSinceCheck(C.ServiceBase):
    def setUp(self):
        super().setUp()
        self.svc = self.service()
        os.makedirs(self.svc.state_dir, exist_ok=True)
        self.vpath = os.path.join(self.svc.state_dir, "verified.json")
        I.wjson(self.vpath, {"at": "2026-12-04T11:00:00", "desired_hash": T.desired_hash(self.svc.load_model()),
                             "instances": []})
        self.svc.jobs["verify"] = {"last": "2026-12-04T11:00:00", "rc": 0, "summary": PASSED, "duration": 3}

    def save_settings(self):
        with open(self.svc.config_path) as fh:
            c = json.load(fh)
        c.setdefault("service", {})["allowed_hosts"] = ["tower.local"]
        I.wjson(self.svc.config_path, c)

    def tasks_html(self):
        with self.svc.lock:
            jobs = {"verify": self.svc._job_view("verify")}
        return S.render_jobs(jobs, self.clock())

    def test_current_check_may_run(self):
        self.assertFalse(self.svc.verify_stale())
        html = self.tasks_html()
        self.assertIn("the upgrade search may run", html)
        self.assertNotIn("settings changed", html)
        self.assertFalse(self.svc.status()["verify_stale"])

    def test_settings_saved_since(self):
        self.save_settings()
        self.assertTrue(self.svc.verify_stale())
        html = self.tasks_html()
        self.assertNotIn("may run", html)
        # R2 S05-05: this stamp has no parts (as one from before 1.1.2): it can't say it was the settings
        self.assertIn("something changed since (an update, the rank data or your settings)", html)
        self.assertNotIn("settings changed", html)
        self.assertIn("class='pill p-find'", html)
        self.assertIn("Check config again", html)
        st = self.svc.status()
        self.assertTrue(st["verify_stale"])
        self.assertNotIn("may run", S.summary_text(PASSED))
        tiles = "".join(S.status_tiles(dict(st, strip=dict(st.get("strip") or {}, verify_age_h=1))))
        self.assertIn("check again", tiles)
        self.assertNotIn(">passed<", tiles)
        cs = self.svc.changes_status()
        self.assertTrue(cs["apply"]["config_changed"])
        card = S.apply_card({"rc": 0, "verify_rc": 0, "at": "2026-12-04T10:00:00", "config_changed": True,
                             "verify_job": cs["apply"]["verify_job"]}, ())
        self.assertIn("Applied and checked", card)
        self.assertIn("settings changed since that check", card)
        self.assertIn("Check config again", card)

    def test_a_new_check_clears_it(self):
        self.save_settings()
        self.assertTrue(self.svc.verify_stale())
        I.wjson(self.vpath, {"at": "2026-12-04T12:00:00", "desired_hash": T.desired_hash(self.svc.load_model())})
        self.assertFalse(self.svc.verify_stale())

    def test_a_stamp_without_a_hash_claims_nothing(self):
        I.wjson(self.vpath, {"at": "2026-12-04T11:00:00"})
        self.save_settings()
        self.assertFalse(self.svc.verify_stale())

    def test_refusal_is_no_pushed_error(self):
        class Proc:
            lines = [REFUSED]

            def poll(self):
                return 2
        self.svc.sweep.update(proc=Proc(), enabled=True)
        self.svc._sweep_poll(self.clock())
        self.assertEqual(self.svc.sweep["state"], "error")
        self.assertNotIn("sweep stopped on an error", self.svc.alerts)


class RefusalWords(unittest.TestCase):
    def test_amber_wait_in_page_words(self):
        word, plain, detail = S.sweep_reason_words("error", REFUSED)
        self.assertEqual(word, "held")
        self.assertEqual(plain, "Waiting for a config check: your settings changed since the last one.")
        self.assertNotIn("plan/apply/verify", plain)
        self.assertIn("p-find", S.sweep_pill("error", word))
        self.assertEqual(S.sweep_cls("error", word), "warn")
        (href, label), todo = S.held_todo(REFUSED)
        self.assertEqual(label, "Check config again")
        self.assertIn("/changes#plan", todo)
        st = {"sweep": {"enabled": True, "state": "error", "reason": REFUSED, "blocked": REFUSED}, "jobs": {}}
        tiles = "".join(S.status_tiles(st))
        self.assertIn("tile warn", tiles)
        self.assertNotIn("tile bad", tiles)

    def test_real_errors_stay_red(self):
        word, plain, _d = S.sweep_reason_words("error", "STOP: radarr: not reachable")
        self.assertEqual(word, "error")
        self.assertIn("p-bad", S.sweep_pill("error", word))


if __name__ == "__main__":
    unittest.main()
