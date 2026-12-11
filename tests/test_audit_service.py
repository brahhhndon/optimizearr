"""service.py fixes from the external audit: login flood gate, header safety, quoting, the scheduler's
locks, metrics, digests and redaction. Offline. Run from the tool folder:
    python3 -m unittest discover -s tests -v"""
import datetime, json, os, re, shlex, shutil, subprocess, sys, tempfile, threading, unittest
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.dirname(HERE))
import _testenv  # noqa: E402,F401  each test starts clean (tests/_testenv.py)
import arrtool as T  # noqa: E402
import service as S  # noqa: E402
import test_container as C  # noqa: E402
import test_decisions as D  # noqa: E402
import test_settings as ST  # noqa: E402


class Auth(ST.Page):
    """#4: the PBKDF2 slots are not held through a wrong answer's second; a header token on a password-only page is
    ignored, so it can't fill the flood gate; /fix/ignore's Location carries only an area name"""

    def test_password_slots_are_free_during_the_wrong_answer_wait(self):
        self.start()
        self.set_password()
        free = []

        def slow(*a):
            got = [S.PASSWORD_CHECKS.acquire(blocking=False) for _ in range(4)]
            free.append(all(got))
            for g in got:
                if g:
                    S.PASSWORD_CHECKS.release()
        with mock.patch.object(S.Handler, "_slow_wrong", staticmethod(slow)):
            code = self.req("POST", "/login", self.html(), {"token": "wrong password!"})[0]
        self.assertEqual(code, 401)
        self.assertEqual(free, [True])

    def test_bearer_header_on_a_password_page_costs_nothing(self):
        self.start()
        self.set_password()
        slow = []
        with mock.patch.object(S.Handler, "_slow_wrong", staticmethod(lambda *a: slow.append(1))):
            code = self.req("POST", "/jobs/run", dict(self.origin, Authorization="Bearer x"), {"job": "audit"})[0]
        self.assertEqual(code, 401)                         # still needs the login
        self.assertEqual(slow, [])

    def test_fix_ignore_location_has_no_client_text(self):
        self.start()
        # the result lands on #msg inside the row's area (at= one of FIX_AREAS)
        for ident, want in (("queue:radarr:1", "/fix?tab=problems&at=queue#msg"),
                            ("queue\r\nSet-Cookie: x=1:a", "/fix#msg"), ("\u00e9vil\u20ac :x", "/fix#msg"),
                            ("nosuch:x", "/fix#msg")):
            code, _, h = self.req("POST", "/fix/ignore", self.origin, {"id": ident, "days": "30"})
            # the flash id (12 hex digits, made here) goes before the anchor; no client text reaches the header
            loc = re.sub(r"[?&]msg=[0-9a-f]{12}(?=#|&|\Z)", "", h.get("Location") or "").replace("/fix&", "/fix?")
            self.assertEqual((code, loc), (303, want), ident)
            self.assertNotIn("x=1", h.get("Set-Cookie", ""))


class Http(D.HttpBase):
    def test_post_that_raises_answers_500(self):
        self.start()
        T.add_secret("audit-secret-0123456789")
        with mock.patch.object(self.svc, "run_now", side_effect=RuntimeError("boom audit-secret-0123456789")):
            code, body, _ = self.req("POST", "/jobs/run", self.origin, {"job": "audit"})
        self.assertEqual(code, 500)
        with open(os.path.join(self.svc.state_dir, "logs", "service.log")) as fh:
            log = fh.read()
        self.assertIn("action /jobs/run failed", log)
        self.assertNotIn("audit-secret-0123456789", log)

    def test_pages_are_private(self):
        self.start()
        h = self.req("GET", "/")[2]
        self.assertTrue(h["Cache-Control"].startswith("private"))
        self.assertEqual(h["Vary"], "Cookie, Authorization, Accept-Encoding")

    def test_explain_timeout_says_timed_out(self):
        self.start()

        def slow(args):
            raise subprocess.TimeoutExpired(["python3", "--config", "/some/where/instances.json"], 120)
        self.svc.explain_runner = slow
        code, body, _ = self.req("GET", "/api/explain?title=Movie.2020.1080p")
        self.assertEqual(code, 502)
        self.assertEqual(body.decode(), "timed out")
        body = self.req("GET", "/explain?title=Movie.2020.1080p")[1].decode()
        self.assertNotIn("/some/where", body)

    def test_token_is_a_secret(self):
        self.start(D.TOKEN)
        self.assertNotIn(D.TOKEN, T.redact(f"header was Bearer-less {D.TOKEN} here"))


class HostHeader(unittest.TestCase):
    def test_malformed_hosts(self):
        for h in ("evil@127.0.0.1", "127.0.0.1/evil", "127.0.0.1 x", "a@[::1]"):
            self.assertFalse(S.host_allowed(h, set()), h)
        for h in ("127.0.0.1", "127.0.0.1:8484", "[::1]:8484", "tower.local:8484"):
            self.assertTrue(S.host_allowed(h, {"tower.local"}), h)


class Sched(C.ServiceBase):
    def svc_(self):
        return self.service({"sweep": {"enabled": False}, "drift": {"enabled": False}})

    def test_pushes_go_out_after_the_lock_is_released(self):
        svc = self.svc_()
        svc.tick()
        free = []

        def notifier(title, msg):
            r = []

            def probe():
                ok = svc.lock.acquire(timeout=2)
                r.append(ok)
                if ok:
                    svc.lock.release()
            t = threading.Thread(target=probe)
            t.start()
            t.join()
            free.append((title, r[0]))
        svc.notifier = notifier
        with open(self.cpath, "w") as fh:
            fh.write("{ not json")
        os.utime(self.cpath, (svc.cfg_mtime + 10, svc.cfg_mtime + 10))
        svc.tick()                                             # "config unreadable", raised under the scheduler lock
        self.assertTrue(free)
        self.assertTrue(all(ok for _, ok in free), free)
        svc.alert("drift found", "x", "high")                  # from a job thread, outside tick
        self.assertTrue(free[-1][1])

    def test_weekly_at_out_of_range_does_not_stop_the_scheduler(self):
        svc = self.svc_()
        svc.cfg.setdefault("notify", {})["weekly_at"] = "Sun 24:00"
        svc.last_weekly = S.iso(self.clock() - datetime.timedelta(days=8))
        before = svc.last_weekly
        svc._maybe_weekly(self.clock())                        # must not raise ValueError from datetime.replace
        svc.cfg["notify"]["weekly_at"] = "Sun 09:75"
        svc._maybe_weekly(self.clock())
        self.assertEqual(svc.last_weekly, before)              # an unusable time sends no report and changes nothing

    def test_metrics_precision_and_a_full_disk(self):
        svc = self.svc_()
        svc.jobs["verify"] = {"last": "2026-12-04T12:00:00", "rc": 0}
        libs = {"radarr": {"files": 10, "x265_now": 50.0, "misscored_now": 0, "cutoff_now": 0, "free_now": 0,
                           "days_left": None}}
        with mock.patch.object(S, "trends", return_value=(libs, {})):
            m = svc.metrics()
        ts = int(datetime.datetime(2026, 12, 4, 12, 0).timestamp())
        self.assertIn(f'optimizearr_job_last_run_timestamp_seconds{{job="verify"}} {ts}', m)
        self.assertIn('optimizearr_free_bytes{library="radarr"} 0', m)
        self.assertEqual(S.prom_value(0.25), "0.25")

    def test_digest_carries_old_problems_and_puts_them_first(self):
        svc = self.svc_()
        got = []
        svc.notifier = lambda title, msg: got.append(msg)
        svc.problems["fleet problems"] = {"since": S.iso(self.clock() - datetime.timedelta(days=4)), "reminders": 2,
                                          "msg": "x"}
        self.assertTrue(svc.send_digest(self.clock()))          # nothing else waited: still sent
        self.assertIn("Still open: App problems", got[-1])
        svc.digest = [{"at": S.iso(self.clock()), "key": f"k{i}", "msg": "m" * 200} for i in range(30)]
        svc.send_digest(self.clock())
        req = S.target_request({"type": "discord"}, "http://discord.invalid/x", "Optimizearr: daily digest",
                               got[-1], "low")
        self.assertIn("Still open: App problems", json.loads(req.data)["content"])

    def test_ntfy_title_is_one_latin1_line(self):
        req = S.target_request({"type": "ntfy"}, "http://ntfy.invalid/t", "Optimizearr: sweep waiting: disk é€\nx",
                               "body", "low")
        title = req.get_header("Title")
        title.encode("latin-1")
        self.assertNotIn("\n", title)

    def test_notify_levels_move_every_kind(self):
        svc = self.svc_()
        svc.cfg["notify"] = {"levels": {"new to fix": "digest", "drift found": "resolved"}}
        svc.alert("new to fix: audit", "a new item", "low")      # the caller's "low" no longer wins
        self.assertEqual([d["key"] for d in svc.digest], ["new to fix: audit"])
        self.assertEqual(svc.alert_level("drift found"), "digest")   # "resolved" is not a level to move to

    def test_problem_without_since(self):
        svc = self.svc_()
        svc.problems["fleet problems"] = {"since": None, "reminders": 0, "msg": ""}
        svc.alert("fleet problems", "again", "high")
        self.assertTrue(svc.resolve("fleet problems"))

    def test_tiers_diff_sees_tier_settings(self):
        svc = self.svc_()
        with open(S.IMAGE_TIERS) as fh:
            d = json.load(fh)
        first = next(iter(d["x265_tiers"]))
        d["x265_tiers"][first]["_note"] = "changed"
        with open(svc.tiers_copy, "w") as fh:
            json.dump(d, fh)
        other = [x for x in svc.tiers_diff() if x["group"] == "(other sections)"]
        self.assertTrue(other and "x265_tiers" in other[0]["copy"])

    def test_upstream_commands_quote_host_and_path(self):
        svc = self.svc_()
        svc.svc["exec_prefix"] = "docker exec optimizearr"
        svc.cfg["connection"] = {"host": "tower; touch x"}
        svc.tiers_copy = "/con fig/tiers.json"
        fetch, *_, rm = svc.upstream_commands()
        a = shlex.split(fetch)
        self.assertEqual(a[:2], ["ssh", "root@tower; touch x"])
        self.assertEqual(shlex.split(a[2])[-2:], ["cat", "/con fig/tiers.json"])
        self.assertEqual(shlex.split(shlex.split(rm)[2])[-2:], ["rm", "/con fig/tiers.json"])

    def test_plan_file_path_with_a_space_and_a_time_limit(self):
        svc = self.svc_()
        self.runner.lines = {"plan": ["1 change(s) planned", "plan file: /state dir/plan-1.json"]}
        svc.run_plan()
        self.assertEqual(svc.plan_result["file"], "/state dir/plan-1.json")

        def slow(name, args, log, should_abort=lambda: False):
            self.clock.advance(minutes=200)
            return (-15, ["plan ran"]) if should_abort() else (0, ["plan ran"])
        svc.runner.run = slow
        svc.run_plan()
        self.assertEqual(svc.plan_result["rc"], 124)
        self.assertIn("TIMED OUT", svc.plan_result["summary"])

    def test_flash_and_apprise_urls_are_redacted(self):
        svc = self.svc_()
        T.add_secret("flash-secret-0123456789")
        k = svc.flash_error("failed with flash-secret-0123456789")
        self.assertNotIn("flash-secret-0123456789", svc.flash[k])
        env = {"AUDIT_APPRISE": "mailto://user:pw@mail.invalid, tgram://bottoken0123/chat0123"}
        with mock.patch.dict(os.environ, env):
            S.register_targets({"notify": {"targets": [{"type": "apprise", "url_env": "X",
                                                        "urls_env": "AUDIT_APPRISE"}]}})
        self.assertNotIn("bottoken0123", T.redact("error at tgram://bottoken0123/chat0123"))

    def test_explain_batch_needs_an_object(self):
        svc = self.svc_()
        svc.explain_runner = lambda a: subprocess.CompletedProcess(a, 0, "[1, 2]\n", "")
        with self.assertRaises(RuntimeError):
            svc.explain_batch(["Movie.2020.1080p.x265-GRP"], offline=True)

    def test_what_if_cache_follows_the_overlay(self):
        svc = self.svc_()
        calls = []
        tier = T.whatif_targets(svc.load_model().d)[0]
        with mock.patch.object(S.arrtool, "what_if", lambda *a, **k: calls.append(1) or {"n": len(calls)}):
            svc.what_if("ZZNEW", tier)
            st = os.stat(svc.overlay_path)
            os.utime(svc.overlay_path, (st.st_atime, st.st_mtime + 5))
            svc.what_if("ZZNEW", tier)
        self.assertEqual(len(calls), 2)


class Pump(unittest.TestCase):
    def test_child_is_drained_when_the_log_cannot_be_written(self):
        class Full:
            def write(self, text):
                raise OSError(28, "No space left on device")
        p = S.Proc([sys.executable, "-c", "for i in range(5000): print('x' * 80)"], Full())
        try:
            self.assertEqual(p.p.wait(timeout=30), 0)          # must not block on a full pipe
        finally:
            if p.p.poll() is None:
                p.p.kill()
        p.t.join(5)
        self.assertEqual(len(p.lines), 400)


class Main(unittest.TestCase):
    def test_cloudflare_cache_uses_service_bind(self):
        tmp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, tmp, True)
        cpath = os.path.join(tmp, "instances.json")
        with open(cpath, "w") as fh:
            json.dump({"state_dir": tmp}, fh)           # the service lock goes here, never into ~/arrtool-state
        svc = mock.MagicMock()
        svc.svc = {"port": 0, "bind": "127.0.0.1"}
        svc.cfg, svc.state_dir, svc.shutdown_at = {}, tmp, "stopping"
        with mock.patch.object(S, "Service", return_value=svc), mock.patch.object(S, "make_server"), \
                mock.patch.object(S, "start_cfcache", return_value=None) as cf, \
                mock.patch.object(S, "PORT_FILE", os.path.join(tmp, "port")), mock.patch.object(S.signal, "signal"), \
                mock.patch.object(S, "ANNOUNCE_SETUP_CODE", False):         # main() turns it on; put back after
            self.assertEqual(S.main(["--config", cpath]), 0)
        self.assertEqual(cf.call_args[0][2], "127.0.0.1")
        self.assertFalse(os.path.exists(os.path.join(os.path.expanduser("~"), "arrtool-state")))


if __name__ == "__main__":
    unittest.main()
