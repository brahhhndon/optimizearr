"""Cloudflare cache integration: read-only /stats, the cloudflare sweep guard (fail-closed by default), the doctor line, the
fleet section and its status-page rendering. A local HTTP server plays Cloudflare cache with a fake /stats payload shaped
like Cloudflare cache 1.2.0's. Offline. Run: python3 -m unittest discover -s tests -v"""
import copy, json, os, sys, tempfile, unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.dirname(HERE))
import _testenv  # noqa: E402,F401  each test starts clean (tests/_testenv.py)
import arrtool as T  # noqa: E402
import service as S  # noqa: E402
import test_integration as I  # noqa: E402
import test_adversarial as RV  # noqa: E402

# what the Cloudflare cache's State.snapshot() returns (trimmed): one site cached, one backing off, one bypassing the cache
STATS = {
    "version": "1.2.0", "uptime_minutes": 364.5, "cloudflare_url": "http://binhex-official-cloudflare:8191",
    "counters": {"requests": 134, "cache_hits": 52, "cache_stale": 81, "solves": 82, "solve_failures": 3,
                 "coalesced": 46, "cooldown_rejections": 4, "solver_unreachable": 0, "fresh_rejects": 0},
    "cache_hit_rate": 0.388,
    "hosts": {
        "1337x.st": {"cookies_expired_at_minutes": [31.0, 30.4], "cached": {"age_minutes": 18.4,
                     "expires_in_minutes": 101.6, "hits": 2, "cookies": ["cf_clearance"]}},
        "eztv.wf": {"consecutive_failures": 0, "cooldown_minutes_left": 7.5},
        "uindex.org": {"consecutive_failures": 1, "fresh_rejects": 1, "cache_bypassed_hours_left": 5.5},
        "www.torrentkitty.cam": {},
    },
}
CALM = copy.deepcopy(STATS)
CALM["hosts"]["eztv.wf"] = {"consecutive_failures": 0}


class FakeByparrCache:
    """a real HTTP server on 127.0.0.1 that answers GET /stats with .payload and records every request"""

    def __init__(self, payload):
        self.payload, self.requests = payload, []
        outer = self

        class H(BaseHTTPRequestHandler):
            def log_message(self, *a):
                pass

            def _answer(self):
                outer.requests.append((self.command, self.path))
                if self.command == "GET" and self.path == "/stats":
                    body, code = (outer.payload if isinstance(outer.payload, bytes)
                                  else json.dumps(outer.payload).encode()), 200
                else:
                    body, code = b'{"status": "error"}', 404
                self.send_response(code)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)

            do_GET = do_POST = do_PUT = do_DELETE = _answer

        self.srv = ThreadingHTTPServer(("127.0.0.1", 0), H)
        self.url = f"http://127.0.0.1:{self.srv.server_address[1]}"
        _testenv.serve(self.srv)

    def close(self):
        self.srv.shutdown()
        self.srv.server_close()


def dead_url():
    """a port nothing listens on"""
    s = ThreadingHTTPServer(("127.0.0.1", 0), BaseHTTPRequestHandler)
    port = s.server_address[1]
    s.server_close()
    return f"http://127.0.0.1:{port}"


class Base(RV.Base):
    def setUp(self):
        super().setUp()
        self.fake = FakeByparrCache(copy.deepcopy(STATS))
        self.addCleanup(self.fake.close)
        self.model.c["cloudflare"] = {"url": self.fake.url + "/", "timeout": 5}
        self.sw = dict(self.model.c.get("sweep") or {})


# ---------------------------------------------------------------- reading /stats
class Stats(Base):
    def test_summary_of_the_real_shape(self):
        s = T.cloudflare_summary(T.cloudflare_stats(self.fake.url))
        self.assertEqual(s["version"], "1.2.0")
        self.assertEqual(s["hit_rate"], 0.388)
        self.assertEqual(s["hosts"], 4)
        self.assertEqual(s["backoff"], [{"host": "eztv.wf", "minutes_left": 7.5}])
        self.assertEqual(s["bypassed"], [{"host": "uindex.org", "hours_left": 5.5}])
        self.assertEqual(s["failing"], [{"host": "uindex.org", "failures": 1}])
        self.assertEqual(s["counters"]["solve_failures"], 3)

    def test_only_get_stats_is_ever_sent(self):
        T.cloudflare_check(self.model, self.sw)
        T.cloudflare_guard(self.model, self.sw)
        self.assertTrue(self.fake.requests)
        self.assertEqual({r for r in self.fake.requests}, {("GET", "/stats")})

    def test_wrong_shape_is_refused(self):
        self.fake.payload = {"status": "ok", "msg": "this is /health, not /stats"}
        with self.assertRaises(ValueError):
            T.cloudflare_stats(self.fake.url)
        self.fake.payload = b"<html>not json</html>"
        with self.assertRaises(ValueError):
            T.cloudflare_stats(self.fake.url)

    def test_no_solves_yet_has_no_hit_rate(self):
        self.fake.payload = dict(CALM, cache_hit_rate=None, hosts={})
        s = T.cloudflare_summary(T.cloudflare_stats(self.fake.url))
        self.assertIsNone(s["hit_rate"])
        self.assertEqual(T.cloudflare_check(self.model, self.sw)["detail"], "no site backing off")   # 1.1.3: no rate


# ---------------------------------------------------------------- the sweep guard
class Guard(Base):
    def test_waits_while_a_site_backs_off(self):
        why = T.cloudflare_guard(self.model, self.sw)
        self.assertEqual(why, "the Cloudflare cache is backing off eztv.wf (7.5 min left)")
        self.assertEqual(S.guard_of(why), "cloudflare")

    def test_names_the_longest_backoff_and_counts_the_rest(self):
        self.fake.payload["hosts"]["1337x.st"]["cooldown_minutes_left"] = 40
        self.assertEqual(T.cloudflare_guard(self.model, self.sw),
                         "the Cloudflare cache is backing off 1337x.st and 1 more site(s) (40 min left)")

    def test_goes_when_nothing_backs_off(self):
        self.fake.payload = copy.deepcopy(CALM)
        self.assertIsNone(T.cloudflare_guard(self.model, self.sw))
        g = T.cloudflare_check(self.model, self.sw)
        self.assertEqual((g["guard"], g["state"]), ("cloudflare", "ok"))
        self.assertIn("39%", g["detail"])

    def test_a_cache_bypass_alone_does_not_wait(self):
        self.fake.payload = copy.deepcopy(CALM)          # uindex.org still bypasses the cache
        self.assertIsNone(T.cloudflare_guard(self.model, self.sw))

    def test_fails_closed_when_unreachable(self):
        self.model.c["cloudflare"]["url"] = dead_url()
        why = T.cloudflare_guard(self.model, self.sw)
        self.assertIn("cannot read the Cloudflare cache's stats", why)
        self.assertEqual(S.guard_of(why), "cloudflare")      # not "cache", though a Cloudflare cache URL says cache

    def test_fail_open_only_when_asked(self):
        self.model.c["cloudflare"].update(url=dead_url(), fail_closed=False)
        self.assertIsNone(T.cloudflare_guard(self.model, self.sw))
        g = T.cloudflare_check(self.model, self.sw)
        self.assertEqual(g["state"], "ok")
        self.assertIn("fail_closed is false", g["detail"])

    def test_wrong_shape_fails_closed(self):
        self.fake.payload = {"status": "ok"}
        self.assertIn("cannot read the Cloudflare cache's stats", T.cloudflare_guard(self.model, self.sw))

    def test_off_and_not_configured(self):
        self.assertIsNone(T.cloudflare_guard(self.model, dict(self.sw, cloudflare_guard=False)))
        self.assertEqual(T.cloudflare_check(self.model, {"cloudflare_guard": False})["state"], "n/a")
        n = len(self.fake.requests)
        self.model.c["cloudflare"] = {"url": None}
        self.assertIsNone(T.cloudflare_check(self.model, self.sw))
        del self.model.c["cloudflare"]
        self.assertIsNone(T.cloudflare_guard(self.model, self.sw))
        self.assertEqual(len(self.fake.requests), n)    # off means not even read

    def test_sweep_guards_run_it_last(self):
        with mock.patch.object(T, "host_guards", lambda m, sw: []), \
                mock.patch.object(T, "budget_guard", lambda m, sw, clients=None: None):
            self.assertEqual(T.sweep_guards(self.model, {}, self.sw), "the Cloudflare cache is backing off eztv.wf (7.5 min left)")
            self.fake.payload = copy.deepcopy(CALM)
            self.assertIsNone(T.sweep_guards(self.model, {}, self.sw))
        with mock.patch.object(T, "host_guards", lambda m, sw: []), \
                mock.patch.object(T, "budget_guard", lambda m, sw, clients=None: "Prowlarr budget"):
            self.assertEqual(T.sweep_guards(self.model, {}, self.sw), "Prowlarr budget")


# ---------------------------------------------------------------- config
class Config(unittest.TestCase):
    def model_with(self, cloudflare=None, sweep=None):
        with open(I.CONFIG) as fh:
            c = json.load(fh)
        if cloudflare is not None:
            c["cloudflare"] = cloudflare
        if sweep:
            c.setdefault("sweep", {}).update(sweep)
        fd, p = tempfile.mkstemp(suffix=".json")
        with os.fdopen(fd, "w") as fh:
            json.dump(c, fh)
        self.addCleanup(os.unlink, p)
        return T.Model(config_path=p, need_overlay=False)

    def test_valid_block_and_sweep_key(self):
        m = self.model_with({"url": "http://Cloudflare cache:8191", "timeout": 5, "fail_closed": True,
                             "_about": "x"}, {"cloudflare_guard": True})
        self.assertEqual(T.cloudflare_conf(m), {"url": "http://Cloudflare cache:8191", "timeout": 5, "fail_closed": True})

    def test_defaults(self):
        self.assertEqual(T.cloudflare_conf(self.model_with({"url": "http://h:8194/"})),
                         {"url": "http://h:8194", "timeout": 10, "fail_closed": True})

    def test_bad_blocks_stop(self):
        for bad in ("http://h:8191", {"url": "http://h", "api_key_env": "X"}, {"url": "Cloudflare cache:8191"}):
            with self.assertRaises(T.Abort, msg=bad):
                self.model_with(bad)


# ---------------------------------------------------------------- doctor
class Doctor(Base):
    def doctor(self):
        return self.run_cmd(T.cmd_doctor)

    def test_line_with_hit_rate_and_backoff(self):
        rc, out = self.doctor()
        self.assertIn("cloudflare  cache 1.2.0: hit rate 38.8%, 1 site(s) backing off, 3 failed solve(s), "
                      "sweep would wait", out)

    def test_unreachable_fails_doctor_when_fail_closed(self):
        self.model.c["cloudflare"]["url"] = dead_url()
        rc, out = self.doctor()
        self.assertEqual(rc, 1)
        self.assertIn("cloudflare guard cannot be evaluated", out)

    def test_unreachable_is_a_warning_when_fail_open(self):
        self.model.c["cloudflare"].update(url=dead_url(), fail_closed=False)
        rc, out = self.doctor()
        self.assertIn("cloudflare  warning: cannot read the Cloudflare cache's stats", out)
        self.assertNotIn("cloudflare guard cannot be evaluated", out)

    def test_not_configured(self):
        del self.model.c["cloudflare"]
        rc, out = self.doctor()
        self.assertIn("cloudflare  not configured", out)


# ---------------------------------------------------------------- fleet + status page
class Fleet(Base):
    def setUp(self):
        super().setUp()
        p = mock.patch.object(T, "discover", lambda m: {})
        p.start()
        self.addCleanup(p.stop)

    def fleet(self):
        rc, out = self.run_cmd(T.cmd_fleet)
        with open(T.state_path(self.model, "fleet.json")) as fh:
            return rc, out, json.load(fh)

    def test_section_in_report_and_output(self):
        rc, out, rep = self.fleet()
        br = rep["cloudflare"]
        self.assertEqual((br["version"], br["hit_rate"], br["url"]), ("1.2.0", 0.388, self.fake.url))
        checks = [(f["sev"], f["check"]) for f in br["findings"]]
        self.assertEqual(checks[0], ("warn", "cloudflare-backoff"))
        self.assertIn(("info", "cloudflare-bypass"), checks)
        self.assertIn(("info", "cloudflare-solve-failures"), checks)
        self.assertNotIn("danger", {s for s, _ in checks})
        self.assertIn("===== Cloudflare cache 1.2.0: cookie hit rate 38.8%", out)
        self.assertIn("[cloudflare-backoff] eztv.wf is backing off for 7.5 more min", out)
        self.assertFalse(any(k.startswith("cloudflare") for k in rep["new"]))   # never an alert on its own
        self.assertEqual({r for r in self.fake.requests}, {("GET", "/stats")})

    def test_unreachable_is_reported_not_fatal(self):
        self.model.c["cloudflare"]["url"] = dead_url()
        rc, out, rep = self.fleet()
        self.assertIn("not read", rep["cloudflare"]["error"])
        self.assertIn("===== Cloudflare cache : not read", out)

    def test_unreachable_cloudflare_behind_the_cache(self):
        self.fake.payload = dict(copy.deepcopy(CALM), counters=dict(CALM["counters"], solver_unreachable=2))
        rc, out, rep = self.fleet()
        self.assertIn(("warn", "cloudflare-unreachable"), [(f["sev"], f["check"]) for f in rep["cloudflare"]["findings"]])

    def test_absent_without_config(self):
        del self.model.c["cloudflare"]
        rc, out, rep = self.fleet()
        self.assertNotIn("cloudflare", rep)
        self.assertNotIn("Cloudflare cache", out)

    def test_fleet_page_status_and_cleaning(self):
        rc, out, rep = self.fleet()
        rep = S.clean_report("fleet", rep)
        page = S.render_fleet(rep)
        self.assertIn("Cloudflare cache", page)
        self.assertIn("38.8%", page)
        self.assertIn("<li>eztv.wf <span class=mut>(7.5 min)</span></li>", page)
        fs = S.fleet_summary(rep)
        self.assertEqual(fs["cloudflare"], {"hit_rate": 0.388, "error": None, "backoff": ["eztv.wf"]})
        junk = S.clean_report("fleet", {"cloudflare": {"findings": "x", "backoff": [1, {"host": "a"}]}})
        self.assertEqual(junk["cloudflare"]["findings"], [])
        self.assertEqual(junk["cloudflare"]["backoff"], [{"host": "a"}])
        S.render_fleet(junk)                               # a hand-edited report still renders
        self.assertIsNone(S.clean_report("fleet", {"cloudflare": "x"})["cloudflare"])


class ServiceGuards(Base):
    def test_status_page_guard_row(self):
        svc = S.Service.__new__(S.Service)
        svc.cfg = self.model.c
        svc.load_model = lambda: self.model
        with mock.patch.object(T, "host_guards", lambda m, sw: []):
            guards, _ = svc._guards()
        self.assertEqual(guards, [{"guard": "cloudflare", "state": "wait",
                                   "detail": "the Cloudflare cache is backing off eztv.wf (7.5 min left)"}])


if __name__ == "__main__":
    unittest.main()
