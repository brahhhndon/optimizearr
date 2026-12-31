"""Try 10 titles (1.3.0, M6-2; docs/write-gates.md, Try 10 titles): the upgrade search on the titles the confirm names, once, with
every check and limit, while its switch stays off. Every refusal, the run itself, and what the page says. Made-up names."""
import argparse, datetime, json, os, re, sys, time, unittest
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.dirname(HERE))
import _testenv  # noqa: E402,F401
import arrtool as T  # noqa: E402
import service as S  # noqa: E402
import test_container as C  # noqa: E402
import test_decisions as D  # noqa: E402
import test_settings as ST  # noqa: E402
import test_sweep_batch_checks as SB  # noqa: E402


class Refusals(unittest.TestCase):
    def why(self, keys, **kw):
        return T.sweep_try_refusal(argparse.Namespace(**dict({"apply": True, "probe": None, "preview": None, "trial": keys}, **kw)))

    def test_what_the_command_takes(self):
        self.assertIsNone(self.why(None, apply=False))                            # no try at all
        self.assertIsNone(self.why(["radarr:5:", "sonarr-4k:7:0", "sonarr:7:12"]))
        self.assertIsNone(self.why([f"radarr:{i}:" for i in range(1, 11)]))
        self.assertIn("at most 10", self.why([f"radarr:{i}:" for i in range(1, 12)]))
        for kw in ({"apply": False}, {"probe": 3}, {"preview": 10}):
            self.assertIn("needs --apply", self.why(["radarr:5:"], **kw), kw)
        for bad in ("", "radarr", "radarr:0:", "radarr:5", "radarr:5:\n", "radarr:5:1:2", "../x:5:", "radarr:5:x"):
            self.assertIn("library:id:season", self.why(["radarr:6:", bad]), repr(bad))

    def test_the_command_stops_before_it_reads(self):
        with mock.patch.object(T, "_cmd_sweep", side_effect=AssertionError), self.assertRaises(T.Abort):
            T.cmd_sweep(None, argparse.Namespace(apply=True, probe=None, preview=None, trial=["x"] * 11))
        a = T.cli_parser().parse_args(["sweep", "--apply", "--try=radarr:5:", "--try=sonarr:7:1"])
        self.assertEqual(a.trial, ["radarr:5:", "sonarr:7:1"])
        self.assertIsNone(T.cli_parser().parse_args(["sweep", "--apply"]).trial)


class Run(SB._Sweep):
    def go(self, rows, tries, guard=None, **sw):
        clock, self.sent, self.naps = [time.time()], [], []

        def nap(s, _stop):
            self.naps.append(s)
            clock[0] += s

        def search(model, cli, app, r, near, recheck=None):
            clock[0] += 1
            self.sent.append(r["id"])
            return "searched", False, True
        real = T.sweep_plan

        def plan(*a, **kw):
            p = real(*a, **kw)
            base = next(r for rs in p.values() for r in rs)
            for lane in list(p):
                p[lane] = [dict(base, instance="radarr", app="radarr", season="", id=i, lane=lane, skip="", guard=None, hot=False,
                                path=None, pack_first=False, title=f"Made Up {i}") for i in rows.get(lane, ())]
            return p
        self.model.c["sweep"] = dict(self.model.c.get("sweep") or {}, **dict(
            {"max_searches_per_hour": 0, "max_searches_per_day": 0, "lanes": {}}, **sw))
        self.ready()
        self.repairs = mock.Mock(return_value=0)
        guards = guard or SB.CostlySearches.only_caps
        with mock.patch.object(T, "search_target", search), mock.patch.object(T, "sweep_plan", plan), \
                mock.patch.object(T, "files_changed", lambda *a: ""), mock.patch.object(T, "lossless_now", lambda *a: ""), \
                mock.patch.object(T, "search_cost", lambda *a: 1), mock.patch.object(T, "repair_recent_imports", self.repairs), \
                mock.patch.object(T, "sweep_guards", guards), mock.patch.object(T, "nap", nap), \
                mock.patch.object(time, "time", lambda: clock[0]), mock.patch.object(T, "running_timer", lambda: clock[0]):
            rc, self.out = self.run_cmd(T.cmd_sweep, apply=True, batch=5, pause=900, max_batches=40,
                                        trial=[f"radarr:{i}:" for i in tries])
        self.assertEqual(rc, 0, self.out[-2000:])
        return self.sent

    ROWS = {"x264": range(1, 30), "missing": range(100, 120)}

    def test_exactly_those_once(self):
        self.assertEqual(sorted(self.go(self.ROWS, [3, 5, 100])), [3, 5, 100])
        self.assertIn("a try of 3 title(s), once", self.out)
        self.assertNotIn(T.SWEEP_TRY_ENDED, self.out)
        self.assertEqual(sum(self.naps), 0)

    def test_the_owners_pace_and_no_more_than_ten(self):
        self.assertEqual(len(self.go(self.ROWS, range(1, 11))), 10)
        self.assertGreaterEqual(sum(self.naps), 900)                             # two batches, the pause between them

    def test_a_title_in_two_kinds_is_searched_once(self):
        self.assertEqual(self.go({"x264": [7], "cf_score": [7]}, [7]), [7])

    def test_it_repairs_nothing(self):
        self.go(self.ROWS, [3], repair_imports=True)
        self.repairs.assert_not_called()

    def test_a_check_that_holds_ends_it(self):
        self.assertEqual(self.go(self.ROWS, [3, 5], guard=lambda *a: "quiet hours: 08:00-23:00"), [])
        self.assertIn(f"{T.SWEEP_TRY_ENDED}quiet hours: 08:00-23:00", self.out)
        self.assertEqual(self.naps, [])                                          # it doesn't wait for it

    def test_the_daily_number_of_a_kind_holds_and_no_extra_search_is_used(self):
        self.assertEqual(len(self.go(self.ROWS, range(100, 110))), 2)            # the shipped 2 a day
        self.assertNotIn("extra]", self.out)
        self.assertIn(f"{T.SWEEP_TRY_ENDED}the daily number of its kind", self.out)

    def test_the_searches_a_day_hold(self):
        self.assertEqual(len(self.go(self.ROWS, range(1, 11), max_searches_per_day=3)), 3)
        self.assertRegex(self.out, re.escape(T.SWEEP_TRY_ENDED) + r"3 searches in the last 24 h \(limit 3\)")

    def test_the_saved_list_stays_whole(self):
        self.go(self.ROWS, [3])
        with open(os.path.join(self.model.state_dir, T.SWEEP_PREVIEW_FILE)) as fh:
            self.assertEqual(json.load(fh)["eligible"], 49)


class Page(D.HttpBase):
    html = ST.Page.html
    AT = "2026-12-20T10:00:00Z"

    def setUp(self):
        super().setUp()
        self.start()
        self.ck = dict(self.origin, Accept="text/html", **ST.Page.set_password(self))
        self.addCleanup(lambda: setattr(S, "PAGE_AUTH_FN", lambda: None))
        self.svc.runner = self.runner = C.FakeRunner()
        self.spawned = []
        real = self.runner.spawn
        self.runner.spawn = lambda args, log, line: self.spawned.append(args) or real(args, log, line)
        self.svc.sweep.update(enabled=False, proc=None)
        self.svc.queue[:] = []
        self.ran = []
        self.svc.act_runner = self.fake
        self.n = 12
        self.write()

    def write(self, at=None):
        self.at = at or self.svc.clock().astimezone(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
        os.makedirs(self.svc.state_dir, exist_ok=True)
        with open(os.path.join(self.svc.state_dir, T.SWEEP_PREVIEW_FILE), "w") as fh:
            json.dump({"schema": 1, "at": self.at, "eligible": self.n, "first": [
                {"instance": "radarr", "id": i, "season": "", "title": f"Made <Up> {i}", "year": 2001, "lane": "x264",
                 "reason": "x264 file"} for i in range(1, self.n + 1)]}, fh)

    def fake(self, args, timeout, **kw):
        self.ran.append(args)
        self.write()
        return C.subprocess.CompletedProcess(args, 0, "", "") if hasattr(C, "subprocess") else argparse.Namespace(
            returncode=0, stdout="", stderr="")

    def post(self, form=(), hd=None):
        return self.req("POST", S.SWEEP_TRY_POST, hd or self.ck, list(form))

    def confirm(self):
        code, body, _ = self.post()
        self.assertEqual(code, 200, self.svc.flash)
        return body.decode()

    def form(self, h):
        return [("confirmed", "1"), ("at", re.search(r"name='at' value='([^']+)'", h).group(1))] + [
            ("key", k) for k in re.findall(r"name=key value='([^']+)'", h)]

    def said(self):
        return list(self.svc.flash.values())[-1]

    def refused(self, form, words):
        code, _, h = self.post(form)
        self.assertEqual(code, 303)
        self.assertIn("error=", h["Location"])
        self.assertIn(words, str(self.said()))
        self.assertEqual(self.spawned, [])

    def test_the_list_then_exactly_those(self):
        with open(self.svc.config_path) as fh:
            before = fh.read()
        h = self.confirm()
        self.assertEqual([a[-1] for a in self.ran], ["sweep"])                    # the dry run: no --apply
        self.assertEqual(self.spawned, [])
        self.assertIn("Try the upgrade search on 10 titles?", h)
        self.assertIn("Made &lt;Up&gt; 10", h)
        self.assertNotIn("Made &lt;Up&gt; 11", h)
        code, _, hd = self.post(self.form(h))
        self.assertEqual((code, hd["Location"].startswith("/search?msg=")), (303, True), self.said())
        i = self.spawned[0].index("sweep")
        self.assertEqual(self.spawned[0][i:], ["sweep", "--apply"] + [f"--try=radarr:{i}:" for i in range(1, 11)])
        self.assertFalse(self.svc.sweep["enabled"])
        with open(self.svc.config_path) as fh:                                    # the switch isn't touched
            self.assertEqual(fh.read(), before)
        self.assertIn("Stop the try", S.sweep_try_html(self.svc))
        self.refused_second(self.form(h))

    def refused_second(self, form):
        self.assertIn("error=", self.post(form)[2]["Location"])
        self.assertIn("A try is running", str(self.said()))
        self.assertEqual(len(self.spawned), 1)

    def test_a_form_that_isnt_the_confirms(self):
        f = self.form(self.confirm())
        key = [x for x in f if x[0] == "key"]
        for bad in (f[:2], [x for x in f if x[0] != "at"], f + [("key", "radarr:11:")], f[:2] + [("key", "radarr:99:")],
                    f[:2] + key[:1] * 2, [f[0], ("at", self.AT)] + key, [("at", f[1][1])] + key, f + [("x", "1")],
                    [("confirmed", "2")] + f[1:]):
            with self.subTest(bad):
                self.refused(bad, "Nothing was" if "key" in dict(bad) and "x" not in dict(bad) and "at" in dict(bad)
                             and dict(bad).get("confirmed") == "1" else "")

    def test_an_old_list(self):
        self.write((self.svc.clock() - datetime.timedelta(hours=2)).astimezone(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"))
        self.refused([("confirmed", "1"), ("at", self.at), ("key", "radarr:1:")], "The list changed")

    def test_when_it_may_not(self):
        f = self.form(self.confirm())
        self.ran.clear()
        sw = self.svc.sweep
        for set_, unset, words in (
                (lambda: sw.update(enabled=True), lambda: sw.update(enabled=False), "it searches by itself"),
                (lambda: self.svc.queue.append("verify"), lambda: self.svc.queue.clear(), "The config check or an Apply"),
                (lambda: self.svc.queue.append("apply"), lambda: self.svc.queue.clear(), "The config check or an Apply"),
                (lambda: setattr(self.svc, "config_error", "x"), lambda: setattr(self.svc, "config_error", None), "can't be read")):
            set_()
            self.refused((), words)
            self.refused(f, words)
            unset()
        self.assertEqual(self.ran, [])                                            # not even the list is read
        with mock.patch.object(self.svc, "report_only_on", lambda: True):
            for form in ((), f):
                self.assertEqual(self.post(form)[0], 409)
            with self.assertRaisesRegex(ValueError, "All changes are paused"):
                S.sweep_try_start(self.svc, self.at, ["radarr:1:"])
        self.assertEqual(self.spawned, [])

    def test_only_the_owner_from_the_page(self):
        f = self.form(self.confirm())
        other = {k: v for k, v in self.ck.items() if k != "Origin"}
        self.assertEqual(self.post(f, dict(other, Origin="http://evil.invalid"))[0], 403)
        self.assertNotEqual(self.post(f, dict(self.origin, Accept="text/html"))[2].get("Location", "")[:8], "/search?")
        self.assertEqual(self.spawned, [])
        self.assertNotIn(S.SWEEP_TRY_POST, S.JS_POSTS)
        self.assertIn(S.SWEEP_TRY_POST, S.REPORT_ONLY_POSTS)

    def test_no_page_password_no_searches(self):
        with mock.patch.object(self.svc, "auth_on", lambda: False):
            self.assertIn("password", S.sweep_try_refusal(self.svc))
            with self.assertRaisesRegex(ValueError, "password"):
                S.sweep_try_start(self.svc, self.at, ["radarr:1:"])
        self.assertEqual(self.spawned, [])

    def test_nothing_to_try(self):
        self.n = 0
        code, _, h = self.post()
        self.assertEqual((code, "note=" in h["Location"]), (303, True))
        self.assertIn("no title to search now", str(self.said()))

    def begin(self):
        self.post(self.form(self.confirm()))
        return self.svc.sweep["proc"]

    def end(self, p, rc=0, *lines):
        p.lines = list(lines)
        p.snapshot = lambda: list(lines)
        p.rc = rc
        self.svc._sweep_poll(self.svc.clock())

    def test_the_result_with_sizes_and_what_next(self):
        p = self.begin()
        at = (self.svc.clock() + datetime.timedelta(seconds=5)).astimezone(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
        base = {"at": at, "instance": "radarr", "app": "radarr", "id": 1, "season": "", "title": "Made <Up> 1", "lane": "x264"}
        with open(os.path.join(self.svc.state_dir, "sweep-history.jsonl"), "w") as fh:
            fh.write(json.dumps(dict(base, result="searched", cmd=4)) + "\n")
        with open(os.path.join(self.svc.state_dir, T.RESULTS_FILE), "w") as fh:
            fh.write(json.dumps(dict(base, result="better", gb=2.4, gb_was=6.1, files=1)) + "\n")
        self.end(p, 0, f"  {T.SWEEP_TRY_ENDED}quiet hours: 08:00-23:00")
        h = S.sweep_try_html(self.svc)
        self.assertIn("1 of 10 titles searched", h)
        self.assertIn("6.1 GB became 2.4 GB", h.replace("\xa0", " "))
        self.assertIn("It ended early", h)
        self.assertIn("quiet hours", h.lower())
        self.assertEqual(h.count("not searched"), 9)
        for w in ("Turn it on in Settings", "Try 10 more…", "To leave it off, do nothing"):
            self.assertIn(w, h)
        self.svc._sweep_maybe_start(self.svc.clock())
        self.assertEqual((self.svc.sweep["state"], len(self.spawned)), ("off", 1))
        self.assertIn(S.SWEEP_TRY_POST, self.req("GET", "/search", self.ck)[1].decode())

    def test_an_error_blocks_nothing_and_pushes_nothing(self):
        p = self.begin()
        self.svc._sweep_maybe_start(self.svc.clock())
        self.assertEqual(self.svc.sweep["state"], "running")                      # off, and a try runs
        with mock.patch.object(self.svc, "alert") as alert:
            self.end(p, 1, "STOP: verify passed for a different tool/data/config. Run plan/apply/verify first.")
        alert.assert_not_called()
        self.assertIsNone(self.svc.sweep["blocked"])
        self.assertIn("It ended early", S.sweep_try_html(self.svc))

    def test_stop_ends_the_try_and_keeps_nothing_stopped(self):
        self.begin()
        code, _, h = self.req("POST", "/api/stop-sweep", self.ck, {})
        self.assertEqual((code, h["Location"].endswith("#try")), (303, True))
        self.assertTrue(os.path.exists(self.svc.stop_file))
        self.assertFalse(self.svc.sweep["user_stopped"])                          # turned on tomorrow, it searches

    def test_report_only_turned_on_ends_it(self):
        self.begin()
        with mock.patch.object(self.svc, "report_only_on", lambda: True):
            self.svc._sweep_maybe_start(self.svc.clock())
        self.assertTrue(os.path.exists(self.svc.stop_file))


if __name__ == "__main__":
    unittest.main()
