"""1.0.7 new Apps fix gates: a quality profile's cutoff score set to what its formats reach (cutoff-score), and
Prowlarr's FlareSolverr proxy Host pointed at this container's Cloudflare cache (proxy-host, tested with Prowlarr's
own test first). Exact shape, refusals, journal, read back, Undo, and the page's buttons. Offline fakes only."""
import copy, json, os, sys, unittest
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.dirname(HERE))
import _testenv  # noqa: E402,F401
import arrtool as T  # noqa: E402
import service as S  # noqa: E402
import test_apps_buttons as AB  # noqa: E402

SOLVER_PW = "proxy-sekr1t-password"


def profile(i=2, cut=10000, scores=(1500, 2595, -10000, 0), upgrade=True):
    return {"id": i, "name": "UHD", "upgradeAllowed": upgrade, "cutoff": 19, "cutoffFormatScore": cut,
            "minFormatScore": 0, "minUpgradeFormatScore": 1, "items": [{"quality": {"id": 19}, "allowed": True}],
            "formatItems": [{"format": k + 1, "name": f"F{k}", "score": v} for k, v in enumerate(scores)]}


def proxy(i=1, host="http://byparr:8191/", impl="FlareSolverr"):
    return {"id": i, "name": "FlareSolverr", "implementation": impl, "configContract": impl + "Settings",
            "tags": [3], "fields": [{"name": "host", "value": host},
                                    {"name": "requestTimeout", "value": 60},
                                    {"name": "password", "value": SOLVER_PW, "privacy": "password"}]}


class ProxyApp(AB.FakeApp):
    """the fake Prowlarr also answers /indexerproxy/test: a Host in self.reach passes"""
    reach = ("http://optimizearr:8191/",)

    def _send(self, method, path, data, drop=()):
        if method == "GET" and path == "/indexerproxy":
            return [copy.deepcopy(v) for k, v in sorted(self.records.items()) if k.startswith("/indexerproxy/")]
        if method == "POST" and path == "/indexerproxy/test":
            body = json.loads(data)
            self.sent.append((method, path, body))
            if T.fix_get(body, "fields.host")[1] not in self.reach:
                raise RuntimeError(f"POST {path}: HTTP 400 [{{\"errorMessage\": \"Unable to connect to FlareSolverr\"}}]")
            return None
        return super()._send(method, path, data)


class Gate(unittest.TestCase):
    def test_proxy_test_shape(self):
        c = ProxyApp(records={"/indexerproxy/1": proxy()})
        c.safe_actions = True
        c.fix_writes = [{"kind": "proxytest", "method": "POST", "path": "/indexerproxy/test", "read": "/indexerproxy/1",
                         "field": "fields.host", "value": "http://optimizearr:8191/"}]
        rec = c.get("/indexerproxy/1")
        good = T.fix_set(rec, "fields.host", "http://optimizearr:8191/")
        for bad in (T.fix_set(rec, "fields.host", "http://evil:8191/"),          # another host
                    dict(good, tags=[]),                                         # a second field
                    T.fix_set(good, "fields.password", "x"),                     # a credential
                    T.fix_set(good, "fields.requestTimeout", 5)):
            with self.assertRaises(T.Abort):
                c.post("/indexerproxy/test", bad)
        with self.assertRaises(T.Abort):                                         # the test gate never saves
            c.put("/indexerproxy/1", good)
        self.assertEqual(c.sent, [])
        c.post("/indexerproxy/test", good)
        self.assertEqual(len(c.sent), 1)

    def test_values(self):
        self.assertIsNone(T.fix_value("cutoff-score", ""))
        self.assertEqual(T.fix_value("cutoff-score", "10000"), 10000)
        self.assertEqual(T.fix_value("proxy-host", "http://byparr:8191/"), "http://byparr:8191/")
        for do, v in (("cutoff-score", "1e5"), ("cutoff-score", "99999999"), ("proxy-host", "http://u:p@h:1/"),
                      ("proxy-host", "file:///etc"), ("proxy-host", "http://h:8191/x")):
            with self.assertRaises(T.Abort, msg=(do, v)):
                T.fix_value(do, v)


class Base(AB.ActFixBase):
    def setUp(self):
        super().setUp()
        self.model.c["instances"]["addon"] = {"app": "radarr", "mode": "addon"}
        self.rad.records["/qualityprofile/2"] = profile()
        self.tv.records["/qualityprofile/2"] = profile()
        self.prowlarr = ProxyApp(records={"/indexerproxy/1": proxy(), "/indexerproxy/4": proxy(4, impl="Http")})
        self.model.c["cloudflare"] = {"proxy": True, "solver_url": "http://byparr:8191"}
        self.stats = mock.patch.object(T, "cloudflare_stats", lambda url, timeout=10: {"counters": {}, "hosts": {}})
        self.stats.start()
        self.addCleanup(self.stats.stop)
        self.uname = mock.patch.object(T.os, "uname", lambda: ("Linux", "0123456789ab", "", "", ""))
        self.uname.start()
        self.addCleanup(self.uname.stop)

    def run_act(self, **kw):
        res = super().run_act(**kw)
        self.assertNotIn(SOLVER_PW, self.out)
        return res

    def journal(self):
        rows = super().journal()
        self.assertNotIn(SOLVER_PW, json.dumps(rows))
        return rows


class Cutoff(Base):
    def test_preview_write_read_back_and_undo_on_a_read_only_library(self):
        p = self.run_act(do="cutoff-score", instance="rad", target="2", preview=True)["preview"]
        self.assertEqual(p["rows"], [{"id": 2, "name": "profile UHD", "setting": "Upgrade Until Custom Format Score",
                                      "before": 10000, "after": 4095}])
        self.assertIn("This library is Read only", p["note"])
        self.assertEqual(self.rad.sent, [])
        self.run_act(do="cutoff-score", instance="rad", target="2")
        rec = self.rad.records["/qualityprofile/2"]
        self.assertEqual(rec["cutoffFormatScore"], 4095)
        self.assertEqual({k: v for k, v in rec.items() if k != "cutoffFormatScore"},
                         {k: v for k, v in profile().items() if k != "cutoffFormatScore"})     # nothing else
        rows = self.journal()
        self.assertEqual([r["phase"] for r in rows], ["attempt", "ok"])
        self.assertEqual(rows[1]["fix"], {"do": "cutoff-score", "instance": "rad", "target": 2, "name": "profile UHD",
                                          "field": "cutoffFormatScore", "before": 10000, "after": 4095})
        with self.assertRaises(T.Abort):                                     # within reach now: nothing to change
            self.run_act(do="cutoff-score", instance="rad", target="2")
        with self.assertRaises(T.Abort):                                     # not the journaled before
            self.run_act(do="cutoff-score", instance="rad", target="2", value="9000")
        self.run_act(do="cutoff-score", instance="rad", target="2", value="10000")         # Undo
        self.assertEqual(self.rad.records["/qualityprofile/2"]["cutoffFormatScore"], 10000)

    def test_refusals(self):
        n = len(self.tv.sent)
        with self.assertRaises(T.Abort) as cm:                             # Managed: the plan sets it
            self.run_act(do="cutoff-score", instance="tv", target="2")
        self.assertIn("the plan sets its upgrade until scores", str(cm.exception))
        self.assertEqual(len(self.tv.sent), n)
        self.rad.records["/qualityprofile/2"]["upgradeAllowed"] = False
        with self.assertRaises(T.Abort):
            self.run_act(do="cutoff-score", instance="rad", target="2")
        with self.assertRaises(T.Abort):
            self.run_act(do="cutoff-score", instance="rad", target="2,3")
        self.assertEqual(self.rad.sent, [])

    def test_gate_refuses_another_field(self):
        self.rad.safe_actions = True
        self.rad.fix_writes = [{"kind": "field", "method": "PUT", "path": "/qualityprofile/2",
                                "read": "/qualityprofile/2", "field": "cutoffFormatScore", "value": 4095}]
        rec = self.rad.get("/qualityprofile/2")
        with self.assertRaises(T.Abort):
            self.rad.put("/qualityprofile/2", dict(rec, cutoffFormatScore=4095, minFormatScore=5))
        with self.assertRaises(T.Abort):
            self.rad.put("/qualityprofile/2", dict(rec, cutoffFormatScore=4096))
        self.assertEqual(self.rad.sent, [])

    def test_plan_owned(self):
        m = AB.FakeModel({"instances": {"a": {"app": "radarr", "mode": "addon"},
                                        "b": {"app": "radarr", "mode": "addon", "thresholds": {"cutoffFormatScore": 9}},
                                        "c": {"app": "radarr", "mode": "ladder"},
                                        "d": {"app": "radarr", "mode": "protect"}}}, "/nonexistent")
        self.assertEqual([bool(T.cutoff_plan_owned(m, n)) for n in "abcd"], [False, True, True, False])
        self.assertEqual(T.profile_reach(profile()), 4095)


class Proxy(Base):
    def test_tests_first_then_writes_then_undo(self):
        p = self.run_act(do="proxy-host", target="1", preview=True)["preview"]
        self.assertEqual(p["rows"][0]["before"], "http://byparr:8191/")
        self.assertEqual(p["rows"][0]["after"], "http://optimizearr:8191/")
        self.assertIn("tested http://optimizearr:8191/ just now and it passed", p["note"])
        self.assertEqual([x[:2] for x in self.prowlarr.sent], [("POST", "/indexerproxy/test")])
        # the preview's test is a POST to Prowlarr: journaled first, marked preview, nothing else
        self.assertEqual([(r["phase"], r["fix"]) for r in self.journal()],
                         [(ph, {"do": "proxy-test", "target": 1, "name": "FlareSolverr",
                                "host": "http://optimizearr:8191/", "preview": True}) for ph in ("attempt", "ok")])
        n = len(self.journal())
        res = self.run_act(do="proxy-host", target="1")
        self.assertIn("Host is now http://optimizearr:8191/", res["message"])
        self.assertEqual([x[:2] for x in self.prowlarr.sent[1:]],
                         [("POST", "/indexerproxy/test"), ("PUT", "/indexerproxy/1")])   # tested again, then the write
        rec = self.prowlarr.records["/indexerproxy/1"]
        self.assertEqual(T.fix_get(rec, "fields.host")[1], "http://optimizearr:8191/")
        self.assertEqual(T.fix_get(rec, "fields.password")[1], SOLVER_PW)
        self.assertEqual(rec["tags"], [3])
        fx = [r["fix"] for r in self.journal()[n:] if r["phase"] == "ok"]
        self.assertEqual(fx[0]["do"], "proxy-test")
        self.assertNotIn("preview", fx[0])
        self.assertEqual(fx[-1], {"do": "proxy-host", "instance": "", "target": 1, "name": "FlareSolverr",
                                  "field": "fields.host", "before": "http://byparr:8191/",
                                  "after": "http://optimizearr:8191/"})
        with self.assertRaises(T.Abort):                                       # already there
            self.run_act(do="proxy-host", target="1")
        self.run_act(do="proxy-host", target="1", value="http://byparr:8191/")    # Put the old host back
        self.assertEqual(T.fix_get(self.prowlarr.records["/indexerproxy/1"], "fields.host")[1], "http://byparr:8191/")
        with self.assertRaises(T.Abort):                                       # not a journaled before
            self.run_act(do="proxy-host", target="1", value="http://other:8191/")

    def test_tries_the_host_name_when_the_usual_name_fails(self):
        self.prowlarr.reach = ("http://0123456789ab:8191/",)
        p = self.run_act(do="proxy-host", target="1", preview=True)["preview"]
        self.assertEqual(p["rows"][0]["after"], "http://0123456789ab:8191/")
        self.assertIn("it failed at http://optimizearr:8191/", p["note"])

    def test_refusals(self):
        self.prowlarr.reach = ()
        with self.assertRaises(T.Abort) as cm:                                 # no address passes the test
            self.run_act(do="proxy-host", target="1")
        self.assertIn("nothing was changed", str(cm.exception))
        self.assertNotIn("PUT", [m for m, *_ in self.prowlarr.sent])
        self.prowlarr.reach = ProxyApp.reach
        with self.assertRaises(T.Abort):                                       # not a FlareSolverr proxy
            self.run_act(do="proxy-host", target="4")
        self.model.c["cloudflare"]["proxy"] = False
        with self.assertRaises(T.Abort):                                       # the cache is off
            self.run_act(do="proxy-host", target="1")
        self.model.c["cloudflare"]["proxy"] = True
        self.stats.stop()
        with mock.patch.object(T, "cloudflare_stats", mock.Mock(side_effect=OSError("refused"))):
            with self.assertRaises(T.Abort):                                   # the cache doesn't answer
                self.run_act(do="proxy-host", target="1")
        self.stats.start()
        self.assertNotIn("PUT", [m for m, *_ in self.prowlarr.sent])

    def test_finding_only_for_a_proxy_elsewhere(self):
        F = T.prowlarr_proxy_findings(self.prowlarr, self.model)
        self.assertEqual([f["ref"] for f in F], [{"proxy": 1}])
        self.assertIn("sends to http://byparr:8191/", F[0]["msg"])
        self.prowlarr.records["/indexerproxy/1"] = proxy(host="http://u:" + SOLVER_PW + "@x:1/")
        F = T.prowlarr_proxy_findings(self.prowlarr, self.model)
        self.assertNotIn(SOLVER_PW, json.dumps(F))
        self.prowlarr.records["/indexerproxy/1"] = proxy(host="http://OPTIMIZEARR:8191")
        self.assertEqual(T.prowlarr_proxy_findings(self.prowlarr, self.model), [])


class Page(unittest.TestCase):
    def test_buttons(self):
        acts = S.fleet_acts("prowlarr", "prowlarr", {"key": "prowlarr-proxy", "ref": {"proxy": 1}})
        self.assertEqual(acts, [{"do": "proxy-host", "target": "1", "label": "Point Prowlarr's proxy here…"}])
        libs = {"ro": {"app": "radarr", "mode": "protect"}, "man": {"app": "radarr", "mode": "tiered"}}
        row = {"key": "cutoff-score", "ref": {"profile": 2, "cutoff": 10000, "max": 4095}}
        self.assertEqual([a["do"] for a in S.fleet_acts("arr", "ro", row, libs)], ["cutoff-score"])
        self.assertEqual(S.fleet_acts("arr", "man", row, libs), [])
        rows = S.fleet_rows("arr", "man", [row], "", "radarr", libs)
        self.assertEqual(rows[0]["link"][0], "/changes")
        rows = S.fleet_rows("arr", "ro", [row], "", "radarr", libs)
        self.assertIn("Nothing else in the profile changes", rows[0]["note"])

    def test_confirm_words(self):
        p = {"rows": [{"id": 1, "name": "FlareSolverr", "setting": "Host", "before": "http://byparr:8191/",
                       "after": "http://optimizearr:8191/"}], "note": "Prowlarr tested it."}
        f = {"do": "proxy-host", "target": "1"}
        h = S.confirm_flat(S.fix_confirm_text(f, p))
        self.assertIn("http://optimizearr:8191/", h)
        self.assertIn("Put the old host back", h)
        self.assertEqual(S.fix_parts(f, p)[1], "Point it here")
        self.assertEqual(S.fix_parts(dict(f, value="http://byparr:8191/"), p)[1], "Put the old host back")
        cp = {"rows": [{"id": 2, "name": "profile UHD", "setting": "Upgrade Until Custom Format Score",
                        "before": 10000, "after": 4095}]}
        self.assertIn("4095 its formats can reach", S.fix_parts({"do": "cutoff-score", "instance": "ro"}, cp)[0])

    def test_recent_offers_the_undo(self):
        import tempfile, shutil
        d = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, d, True)
        os.makedirs(os.path.join(d, "journals"))
        svc = S.Service.__new__(S.Service)
        svc.state_dir = d
        import datetime
        svc.clock = datetime.datetime.now
        at = datetime.datetime.now().strftime("%Y-%m-%dT%H:%M:%S")
        rows = [{"at": at, "phase": "ok", "what": "Prowlarr: FlareSolverr: Host a → b",
                 "fix": {"do": "proxy-host", "instance": "", "target": 1, "name": "FlareSolverr", "field": "fields.host",
                         "before": "http://byparr:8191/", "after": "http://optimizearr:8191/"}},
                {"at": at, "phase": "ok", "what": "rad: profile UHD: x",
                 "fix": {"do": "cutoff-score", "instance": "rad", "target": 2, "name": "profile UHD",
                         "field": "cutoffFormatScore", "before": 10000, "after": 4095}}]
        with open(os.path.join(d, "journals", f"actions-{datetime.datetime.now():%Y%m%d}.jsonl"), "w") as fh:
            fh.write("".join(json.dumps(r) + "\n" for r in rows))
        out = svc.fix_recent()
        undos = {r["undo"]["do"]: r["undo"] for r in out if r.get("undo")}
        self.assertEqual(undos["proxy-host"], {"do": "proxy-host", "target": "1", "value": "http://byparr:8191/",
                                               "label": "Put the old host back…"})
        self.assertEqual(undos["cutoff-score"], {"do": "cutoff-score", "target": "2", "value": "10000",
                                                 "label": "Undo…", "instance": "rad"})

    def test_every_way_back_of_a_button_is_taken(self):
        """1.3.0 (X8-5): Point Prowlarr's proxy here… named a way back act_back refuses, and ended on To fix"""
        import ast, glob
        backs = set()
        for p in glob.glob(os.path.join(os.path.dirname(os.path.abspath(S.__file__)), "service_parts", "*.py")):
            with open(p, encoding="utf-8") as fh:
                tree = ast.parse(fh.read())
            for c in ast.walk(tree):
                if isinstance(c, ast.Call) and getattr(c.func, "id", "") in ("act_form", "proxy_point_html") and len(c.args) > 1:
                    # a string alone, or either side of "a if b else c"
                    backs |= {x.value for x in ast.walk(c.args[1]) if isinstance(x, ast.Constant) and
                              isinstance(x.value, str) and x.value.startswith("/") and x.value[-1:] not in "#="}
        self.assertLessEqual({"/indexers#health", "/apps#other-apps", "/queue#q-grab-loops"}, backs)
        self.assertEqual([b for b in sorted(backs) if S.act_back(b) != b], [])
        for b in ("/indexers#health\n", "/indexers#x", "//evil#other-apps"):
            self.assertEqual(S.act_back(b), "/fix")

    def test_proxy_point_html(self):
        fleet = {"prowlarr": {"findings": [T.finding("info", "prowlarr-proxy", "Prowlarr's FlareSolverr proxy X sends "
                                                     "to http://byparr:8191/, not here", "x", ref={"proxy": 1})]}}
        S.PAGE_AUTH_FN = lambda: "pw"
        self.addCleanup(lambda: setattr(S, "PAGE_AUTH_FN", lambda: None))
        h = S.proxy_point_html(fleet, "/indexers#health")
        self.assertIn("<input type=hidden name='do' value='proxy-host'><input type=hidden name='target' value='1'>", h)
        self.assertIn("Point Prowlarr&#x27;s proxy here…</button>", h)
        self.assertEqual(S.proxy_point_html({"prowlarr": {"findings": []}}, "/indexers"), "")


if __name__ == "__main__":
    unittest.main()
