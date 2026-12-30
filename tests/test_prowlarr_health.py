"""Prowlarr indexer health in scorecard and fleet: SLOW, ZERO-YIELD, FAILING and DISABLED flags from Prowlarr's
/indexerstats and /indexerstatus, the Cloudflare cache's hosts next to the indexer they serve, the scorecard JSON,
the fleet findings and the Scorecard page. Offline: Prowlarr and the Cloudflare cache are fakes.
Run: python3 -m unittest discover -s tests -v"""
import json, os, sys, time, unittest
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.dirname(HERE))
import _testenv  # noqa: E402,F401  each test starts clean (tests/_testenv.py)
from _scripts import assert_scripts_ok  # noqa: E402  the page script contract (1.1.0)
import arrtool as T  # noqa: E402
import service as S  # noqa: E402
import test_adversarial as RV  # noqa: E402

NOW = time.time()


def iso(ts):
    return time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(ts))


def pix(i, name, url, enable=True, priority=25, mirrors=()):
    return {"id": i, "name": name, "enable": enable, "priority": priority, "indexerUrls": [url] + list(mirrors),
            "fields": [{"name": "baseUrl", "value": url}, {"name": "apiKey", "value": "IDXKEY"}]}


def stat(i, name, avg=500, q=100, rss=0, grabs=10, fq=0, frss=0):
    return {"indexerId": i, "indexerName": name, "averageResponseTime": avg, "numberOfQueries": q,
            "numberOfRssQueries": rss, "numberOfAuthQueries": 1, "numberOfGrabs": grabs, "numberOfFailedQueries": fq,
            "numberOfFailedRssQueries": frss, "numberOfFailedGrabs": 0}


INDEXERS = [pix(1, "Good", "https://good.example/"), pix(2, "Slowpoke", "https://slow.example/"),
            pix(3, "Nothing", "https://www.nothing.example/"), pix(4, "Broken", "https://broken.example/"),
            pix(5, "Backoff", "https://backoff.example/"), pix(6, "Off", "https://off.example/", enable=False),
            pix(7, "EZTV", "https://eztvx.to/", mirrors=["https://eztv.wf/"])]
STATS = [stat(1, "Good"), stat(2, "Slowpoke", avg=4500), stat(3, "Nothing", grabs=0, rss=40),
         stat(4, "Broken", q=50, rss=50, fq=15, frss=10), stat(6, "Off", avg=9000, grabs=0),
         stat(7, "EZTV", avg=800)]
# till tomorrow: the module is read at the start of a suite that takes longer than half an hour
STATUS = [{"indexerId": 5, "initialFailure": iso(NOW - 3 * 3600), "disabledTill": iso(NOW + 86400)},
          {"indexerId": 1, "disabledTill": iso(NOW - 600)}]
CF = {"backoff": [{"host": "eztv.wf", "minutes_left": 7.5}], "bypassed": [{"host": "uindex.org", "hours_left": 5.5}],
      "failing": []}


class FakeProwlarr:
    """answers GETs only; records every path. status=None makes /indexerstatus fail like an old Prowlarr's 404."""

    def __init__(self, indexers=INDEXERS, stats=STATS, status=STATUS, fail=False):
        self.indexers, self.stats, self.status, self.fail = indexers, stats, status, fail
        self.calls = []

    def get(self, path):
        self.calls.append(path)
        if self.fail:
            raise OSError("connection refused")
        p = path.split("?")[0]
        if p == "/indexer":
            return json.loads(json.dumps(self.indexers))
        if p == "/indexerstats":
            return {"indexers": json.loads(json.dumps(self.stats)), "userAgents": [], "hosts": []}
        if p == "/indexerstatus":
            if self.status is None:
                raise T.Abort("GET /indexerstatus -> 404")
            return json.loads(json.dumps(self.status))
        return []

    def put(self, *a, **k):
        raise AssertionError("write")

    post = delete = put


def by_name(ih):
    return {r["name"]: r for r in ih["rows"]}


class Health(unittest.TestCase):
    def test_flags(self):
        p = FakeProwlarr()
        ih = T.indexer_health(p, 30, 3000, 0.2, CF, NOW)
        r = by_name(ih)
        self.assertEqual(r["Good"]["flags"], [])                    # its disabledTill is in the past
        self.assertEqual(r["Slowpoke"]["flags"], ["SLOW"])
        self.assertEqual(r["Nothing"]["flags"], ["ZERO-YIELD"])
        self.assertEqual(r["Broken"]["flags"], ["FAILING"])
        self.assertEqual(r["Broken"]["fail_share"], 0.25)           # (15 + 10) / (50 + 50)
        self.assertEqual(r["Backoff"]["flags"], ["DISABLED"])       # no stats, but in backoff
        self.assertIsNone(r["Backoff"]["avg_ms"])
        self.assertEqual(r["Off"]["flags"], [])                     # turned off by the owner: not flagged
        self.assertEqual(r["Nothing"]["hosts"], ["nothing.example"])
        self.assertEqual(ih["rows"][-1]["name"], "Off")             # disabled ones sort last
        self.assertTrue(all(c.split("?")[0] in ("/indexer", "/indexerstats", "/indexerstatus", "/health")
                            for c in p.calls))
        since = [c for c in p.calls if c.startswith("/indexerstats")][0].split("=", 1)[1]
        self.assertAlmostEqual(T.parse_utc(since), NOW - 30 * 86400, delta=2)

    def test_thresholds(self):
        r = by_name(T.indexer_health(FakeProwlarr(), 7, 5000, 0.3, None, NOW))
        self.assertEqual((r["Slowpoke"]["flags"], r["Broken"]["flags"]), ([], []))

    def test_a_few_queries_are_too_new_to_judge(self):
        """1.3.0 (F15-6): one query and no grab said "Consider disabling it", and 1 of 2 failed was "failing" """
        ix = [pix(1, "One", "https://one.example/"), pix(2, "Two", "https://two.example/"), pix(3, "Mid", "https://mid.example/"),
              pix(4, "Enough", "https://enough.example/"), pix(5, "Fine", "https://fine.example/")]
        st = [stat(1, "One", q=1, grabs=0), stat(2, "Two", q=2, fq=1, avg=9000), stat(3, "Mid", q=99, grabs=0),
              stat(4, "Enough", q=20, fq=10, avg=9000), stat(5, "Fine", q=3)]
        ih = T.indexer_health(FakeProwlarr(ix, st, []), 30, 3000, 0.2, None, NOW)
        r = by_name(ih)
        self.assertEqual({n: (x["flags"], x.get("few")) for n, x in r.items()}, {
            "One": ([], True), "Two": ([], True), "Mid": ([], True), "Enough": (["FAILING", "SLOW"], None), "Fine": ([], None)})
        self.assertEqual({f["ref"]["indexer"] for f in T.indexer_health_findings(ih)}, {4})
        self.assertEqual("\n".join(T.indexer_health_lines(ih)).count("too new to judge"), 3)
        h = S.render_fleet_indexers({"prowlarr": {"indexer_health": ih}})
        self.assertEqual(h.count(S.IX_FEW_WORDS), 3)

    def test_a_slow_indexer_is_not_told_to_wait_its_turn(self):
        """1.3.0 (F15-5): a priority only breaks ties, so it can't make a search faster"""
        F = T.indexer_health_findings(T.indexer_health(FakeProwlarr(), 30, 3000, 0.2, None, NOW))
        fix = next(f for f in F if f["check"] == "indexer-slow")
        self.assertIn("makes no search faster", fix["fix"])
        self.assertNotIn("Try it last", fix["fix"])
        self.assertEqual([a["do"] for a in S.fleet_acts("prowlarr", "prowlarr", {"key": "indexer-slow", "ref": fix["ref"]})],
                         ["indexer-disable", "indexer-priority"])
        self.assertEqual([a["do"] for a in S.indexer_health_acts({"id": 1, "flags": ["SLOW"], "enable": True, "priority": 25})],
                         ["indexer-disable", "indexer-priority"])          # the same order on Indexers
        for src in (_testenv.service_source(), ):
            self.assertNotIn("is tried first)", src)

    def test_cloudflare_hosts_next_to_their_indexer(self):
        ih = T.indexer_health(FakeProwlarr(), 30, 3000, 0.2, CF, NOW)
        self.assertEqual(by_name(ih)["EZTV"]["cloudflare"], [{"host": "eztv.wf", "state": "backoff", "left": "7.5 min"}])
        self.assertEqual(ih["cloudflare_unmatched"], [{"host": "uindex.org", "state": "bypass", "left": "5.5 h"}])
        self.assertNotIn("IDXKEY", json.dumps(ih))

    def test_host_match(self):
        self.assertTrue(T._host_match("www.eztv.wf", "eztv.wf"))
        self.assertTrue(T._host_match("api.eztv.wf", "eztv.wf"))
        self.assertFalse(T._host_match("noteztv.wf", "eztv.wf"))
        self.assertFalse(T._host_match("", "eztv.wf"))

    def test_status_404_carries_on(self):
        ih = T.indexer_health(FakeProwlarr(status=None), 30, 3000, 0.2, None, NOW)
        self.assertIn("/indexerstatus not read", ih["status_error"])
        self.assertEqual(by_name(ih)["Backoff"]["flags"], [])
        self.assertIn("backoff (DISABLED) not checked", "\n".join(T.indexer_health_lines(ih)))

    def test_unreachable_never_raises(self):
        ih = T.indexer_health(FakeProwlarr(fail=True), 30, 3000, 0.2, None, NOW)
        self.assertIn("connection refused", ih["error"])
        self.assertEqual(ih["rows"], [])
        self.assertEqual(T.indexer_health_findings(ih), [])

    def test_findings(self):
        F = T.indexer_health_findings(T.indexer_health(FakeProwlarr(), 30, 3000, 0.2, None, NOW))
        got = {(f["sev"], f["check"]): f["msg"] for f in F}
        self.assertEqual(set(got), {("warn", "indexer-failing"), ("info", "indexer-slow"),
                                    ("info", "indexer-zero-yield")})
        self.assertEqual(got[("warn", "indexer-failing")], "Broken: 25% of 100 queries failed in 30 days")
        self.assertIn("Slowpoke answers in 4,500 ms", got[("info", "indexer-slow")])
        self.assertEqual(got[("info", "indexer-zero-yield")], "Nothing: 140 queries and no grab in 30 days")

    def test_settings_and_known_keys(self):
        for k in ("slow_indexer_ms", "indexer_window_days", "failing_indexer_share"):
            self.assertIn(k, T.KNOWN_FLEET_KEYS)
        m = type("M", (), {"c": {"fleet": {"slow_indexer_ms": 2000, "indexer_window_days": "x",
                                           "failing_indexer_share": True}}})()
        self.assertEqual(T.indexer_settings(m), {"slow_indexer_ms": 2000, "indexer_window_days": 30,
                                                 "failing_indexer_share": 0.2})


class Commands(RV.Base):
    def setUp(self):
        super().setUp()
        self.p = FakeProwlarr()
        for target, value in (("discover", lambda m: {}), ("prowlarr_client", lambda m, d: (self.p, "prowlarr")),
                              ("cloudflare_stats", lambda url, timeout=10: {"counters": {}, "hosts": {}})):
            pt = mock.patch.object(T, target, value)
            pt.start()
            self.addCleanup(pt.stop)
        self.cf = mock.patch.object(T, "cloudflare_summary", lambda st: dict(CF, counters={
            k: 0 for k in ("requests", "cache_hits", "solves", "solve_failures", "coalesced", "cooldown_rejections",
                           "solver_unreachable", "fresh_rejects")}, hit_rate=None, version="1.2.0", hosts=0))
        self.cf.start()
        self.addCleanup(self.cf.stop)
        self.model.c["cloudflare"] = {"url": "http://cf.invalid:8191"}

    def scorecard(self, **kw):
        rc, out = self.run_cmd(T.cmd_scorecard, **dict({"days": 30, "no_prowlarr": False}, **kw))
        with open(T.state_path(self.model, "scorecard.json")) as fh:
            return rc, out, json.load(fh)

    def test_scorecard_json_and_output(self):
        rc, out, rep = self.scorecard()
        self.assertEqual(rc, 0, out)
        ih = rep["indexer_health"]
        self.assertEqual(by_name(ih)["Slowpoke"]["flags"], ["SLOW"])
        self.assertEqual(by_name(ih)["EZTV"]["cloudflare"][0]["host"], "eztv.wf")
        self.assertIn("Prowlarr indexers, last 30 days (SLOW over 3,000 ms", out)
        self.assertRegex(out, r"Slowpoke\s+4500\s+100\s+0\s+10\s+0\s+SLOW")
        self.assertIn("cloudflare backoff eztv.wf 7.5 min", out)
        self.assertIn("uindex.org 5.5 h: no Prowlarr indexer on this host", out)
        self.assertIn("4 flagged Prowlarr indexer(s)", out.splitlines()[-1])
        for a in (self.radarr, self.sonarr):
            self.assertEqual(a.writes, [])

    def test_scorecard_config_thresholds(self):
        self.model.c["fleet"] = {"slow_indexer_ms": 5000}
        _, out, rep = self.scorecard(days=7)
        self.assertEqual(by_name(rep["indexer_health"])["Slowpoke"]["flags"], [])
        self.assertEqual(rep["indexer_health"]["days"], 7)

    def test_scorecard_prowlarr_down_carries_on(self):
        self.p.fail = True
        rc, out, rep = self.scorecard()
        self.assertEqual(rc, 0, out)
        self.assertIn("connection refused", rep["indexer_health"]["error"])
        self.assertIn("Prowlarr stats not read", out)
        self.assertIn("SCORECARD:", out)

    def test_scorecard_cloudflare_down_carries_on(self):
        with mock.patch.object(T, "cloudflare_stats", side_effect=OSError("refused")):
            rc, out, rep = self.scorecard()
        self.assertEqual(rc, 0, out)
        self.assertIn("Cloudflare cache not read", rep["indexer_health"]["cloudflare_error"])
        self.assertEqual(by_name(rep["indexer_health"])["Slowpoke"]["flags"], ["SLOW"])

    def test_no_prowlarr_flag(self):
        _, _, rep = self.scorecard(no_prowlarr=True)
        self.assertNotIn("indexer_health", rep)
        self.assertEqual(self.p.calls, [])

    def test_fleet_findings(self):
        self.model.c["fleet"] = {"indexer_window_days": 14}
        rc, out = self.run_cmd(T.cmd_fleet)
        with open(T.state_path(self.model, "fleet.json")) as fh:
            rep = json.load(fh)
        pr = rep["prowlarr"]
        checks = {f["check"] for f in pr["findings"]}
        self.assertTrue({"indexer-slow", "indexer-zero-yield", "indexer-failing"} <= checks, checks)
        self.assertEqual(pr["indexer_health"]["days"], 14)
        self.assertIn("[indexer-failing] Broken: 25% of 100 queries failed in 14 days", out)
        self.assertFalse(any("indexer-" in k for k in rep["new"]))      # never an alert on its own
        self.assertNotIn("IDXKEY", json.dumps(rep))


class Page(unittest.TestCase):
    def test_table_escaped(self):
        ih = T.indexer_health(FakeProwlarr(), 30, 3000, 0.2, CF, NOW)
        ih["rows"][0]["name"] = "<script>x</script>"
        ih["status_error"] = "<b>404</b>"
        html = S.render_scorecard({"at": "x", "days": 30, "grabs": 0, "indexers": [], "indexer_health": ih})
        self.assertIn("Prowlarr indexer health", html)
        self.assertIn("&lt;script&gt;x&lt;/script&gt;", html)
        assert_scripts_ok(self, html)
        self.assertIn("&lt;b&gt;404", html)
        self.assertIn("<b class=warn>slow</b>", html)
        self.assertIn("<b class=bad>failing</b>", html)
        self.assertIn("backoff eztv.wf 7.5 min", html)
        self.assertIn("uindex.org (bypass 5.5 h)", html)

    def test_error_and_old_report(self):
        html = S.render_scorecard({"at": "x", "days": 30, "grabs": 0, "indexers": [],
                                   "indexer_health": {"error": "Prowlarr not read: refused", "rows": []}})
        self.assertIn("Prowlarr not read: refused", html)
        self.assertNotIn("Prowlarr indexer health", S.render_scorecard({"at": "x", "days": 30, "indexers": []}))


if __name__ == "__main__":
    unittest.main()
