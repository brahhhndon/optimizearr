"""Apps fix buttons: Prowlarr retest / disable / priority / sync / delete (no definition,
disabled), arr retest, Reject Blocklisted Torrent Hashes, delay profile protocol, Propers and Episode Title Required.
Each one is a confirmed command: a preview read (before -> after), one write the client's gate allows by exact shape,
a read back, a journal without secrets, Undo with the old value. Plus the exact Open links, the "what it means"
column and Stop checking. Offline fakes only. Run: python3 -m unittest discover -s tests -v"""
import copy, http.server, io, json, os, re, shutil, subprocess, sys, tempfile, unittest
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.dirname(HERE))
import _testenv  # noqa: E402,F401  each test starts clean (tests/_testenv.py)
import arrtool as T  # noqa: E402
import service as S  # noqa: E402
import test_safe_commands as SC  # noqa: E402
import test_settings_config as SCF  # noqa: E402

APIKEY = "sekr1t-indexer-apikey-0123456789"
COOKIE = "uid=12345; pass=cookie-sekr1t-abcdef"


def indexer(i, name, enable=True, protocol="torrent", priority=25, reject=False):
    return {"id": i, "name": name, "enable": enable, "protocol": protocol, "priority": priority,
            "implementation": "Cardigann", "definitionName": name.lower().split(" ")[0], "enableRss": True, "tags": [],
            "fields": [{"name": "baseUrl", "value": "https://site.example/"},
                       {"name": "apiKey", "value": APIKEY, "privacy": "apiKey"},
                       {"name": "cookie", "value": COOKIE, "privacy": "password"},
                       {"name": T.REJECT_BLOCKLISTED_FIELD, "value": reject}]}


class FakeApp(T.Client):
    """an app with records in memory: GET answers copies, PUT/DELETE change them, POST tests and commands"""
    def __init__(self, app="prowlarr", name="prowlarr", protect=True, records=None, health=None, fail_test=()):
        super().__init__("http://app/api/v1" if app == "prowlarr" else "http://app/api/v3", "k", app, name, protect,
                         retry_waits=[])
        self.records = records or {}
        self.health = health or []
        self.fail_test = set(fail_test)
        self.sent = []

    def _send(self, method, path, data):
        body = json.loads(data) if data else None
        if method != "GET":
            self.sent.append((method, path, body))
        if method == "GET":
            if path == "/indexer":
                return [copy.deepcopy(v) for k, v in sorted(self.records.items()) if k.startswith("/indexer/")
                        and k != "/indexer/schema"]
            if path == "/applications":
                return [copy.deepcopy(v) for k, v in sorted(self.records.items()) if k.startswith("/applications/")]
            if path == "/command":
                return copy.deepcopy(getattr(self, "commands", []))
            if path == "/health":
                return copy.deepcopy(self.health)
            if path == "/system/status":
                return {"version": getattr(self, "status_version", "2.1.5.5216")}
            if path == "/config/mediamanagement":
                return copy.deepcopy(self.records["/config/mediamanagement/1"])
            if path in self.records:
                return copy.deepcopy(self.records[path])
            raise RuntimeError(f"GET {path}: HTTP 404 ")
        if method == "PUT":
            # an enabled indexer is tested before the save, and a failed test is a 400: nothing saved. ?forceSave=true
            # skips it (Prowlarr.Api.V1/ProviderControllerBase.cs UpdateProvider, Prowlarr 51c6aab6; Radarr 20851c9c
            # and Sonarr bc54afbd do the same). Seen on real ones (2026-12-24): Prowlarr 3.2.1 tests every save,
            # Radarr 7.1.2 and Sonarr 4.0.20 only a changed record; the message holds the indexer's address and query
            if path.startswith("/indexer/") and body.get("enable", True) and body.get("id") in self.fail_test \
                    and "forceSave=true" not in path and \
                    (self.app == "prowlarr" or body != self.records.get(path.split("?")[0])):
                res = [{"isWarning": False, "propertyName": "", "severity": "error", "errorMessage":
                        "Unable to connect to indexer, indexer's server is unavailable. Try again later. HTTP request "
                        "failed: [500:InternalServerError] [GET] at [http://site.example/api?t=movie&cat=2000,2010,2020"
                        f",2030,2040,2045,2050,2060,2070,2080&extended=1&apikey={APIKEY}&offset=0&limit=100]"}]
                e = RuntimeError(f"PUT {path}: HTTP 400 {json.dumps(res)[:400]}")
                e.answer = json.dumps(res).encode()
                raise e
            self.records[path.split("?")[0]] = body
            return body
        if method == "DELETE":
            self.records.pop(path)
            return None
        if path == "/indexer/testall":
            res = [{"id": v["id"], "isValid": v["id"] not in self.fail_test, "validationFailures": []}
                   for k, v in self.records.items() if k.startswith("/indexer/") and isinstance(v, dict) and v.get("enable")]
            if any(not r["isValid"] for r in res):
                # as Client._send: the message holds the first 400 characters, answer all of it
                e = RuntimeError(f"POST {path}: HTTP 400 {json.dumps(res)[:400]}")
                e.answer = json.dumps(res).encode()
                raise e
            return res
        if path == "/indexer/test":
            if body.get("id") in self.fail_test:
                raise RuntimeError(f"POST {path}: HTTP 400 [{{\"propertyName\": \"apiKey\", \"errorMessage\": "
                                   f"\"Unable to connect\", \"attemptedValue\": \"{APIKEY}\"}}]")
            return None
        return {"id": 1, "name": (body or {}).get("name")}


class SaveTestsFirst(unittest.TestCase):
    def test_a_failing_indexer_is_not_saved_unless_forced(self):
        app = FakeApp(records={"/indexer/5": indexer(5, "Slow")}, fail_test={5})
        body = dict(indexer(5, "Slow"), priority=50)
        with self.assertRaisesRegex(RuntimeError, "HTTP 400"):
            app._send("PUT", "/indexer/5", json.dumps(body).encode())
        self.assertNotEqual(app.records["/indexer/5"]["priority"], 50)
        app._send("PUT", "/indexer/5?forceSave=true", json.dumps(body).encode())
        self.assertEqual(app.records["/indexer/5"]["priority"], 50)
        app._send("PUT", "/indexer/5", json.dumps(dict(body, enable=False)).encode())        # turning off isn't tested
        rad = FakeApp("radarr", "rad", records={"/indexer/5": indexer(5, "Slow")}, fail_test={5})
        rad._send("PUT", "/indexer/5", json.dumps(indexer(5, "Slow")).encode())              # unchanged: not tested there
        with self.assertRaisesRegex(RuntimeError, "HTTP 400"):
            rad._send("PUT", "/indexer/5", json.dumps(body).encode())


class LongAnswer(unittest.TestCase):
    def test_the_real_client_keeps_an_errors_whole_answer(self):
        # FakeApp sets answer itself: this is Client._send against a server that says 400 at length
        said = json.dumps([{"id": i, "isValid": False, "validationFailures": []} for i in range(30)]).encode()

        class H(http.server.BaseHTTPRequestHandler):
            def do_GET(self):
                self.send_response(400)
                self.send_header("Content-Length", str(len(said)))
                self.end_headers()
                self.wfile.write(said)

            def log_message(self, *a):
                pass
        srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), H)
        _testenv.serve(srv)
        self.addCleanup(srv.server_close)
        self.addCleanup(srv.shutdown)
        c = T.Client(f"http://127.0.0.1:{srv.server_address[1]}", "k", "radarr", "rad", True, retry_waits=[])
        self.assertGreater(len(said), 900)
        with self.assertRaises(RuntimeError) as e:
            c.get("/indexer")
        self.assertEqual(e.exception.answer, said)
        self.assertLess(len(str(e.exception)), 500)                   # the message stays short


class Gate(unittest.TestCase):
    """the client allows exactly the shape act_fix named and nothing else"""
    def app(self, **kw):
        c = FakeApp(records={"/indexer/5": indexer(5, "Slow")}, **kw)
        c.safe_actions = True
        return c

    def test_one_field_only(self):
        c = self.app()
        c.fix_writes = [{"kind": "field", "method": "PUT", "path": "/indexer/5", "read": "/indexer/5",
                         "field": "enable", "value": False}]
        rec = c.get("/indexer/5")
        bad = [dict(rec, enable=False, priority=50),                                   # a second field
               dict(rec, enable=0),                                                    # wrong type
               dict(rec, enable=True),                                                 # not the button's value
               dict(T.fix_set(rec, "enable", False), fields=rec["fields"][:2]),        # fields cut
               dict(T.fix_set(rec, "enable", False), extra=1)]
        for b in bad:
            with self.assertRaises(T.Abort, msg=b):
                c.put("/indexer/5", b)
        with self.assertRaises(T.Abort):
            c.put("/indexer/6", dict(T.fix_set(rec, "enable", False), id=6))              # another path
        with self.assertRaises(T.Abort):
            c.delete("/indexer/5")
        with self.assertRaises(T.Abort):
            c.post("/command", {"name": "ApplicationIndexerSync"})
        self.assertEqual(c.sent, [])
        c.put("/indexer/5", T.fix_set(rec, "enable", False))
        self.assertEqual(len(c.sent), 1)

    def test_nested_field(self):
        c = self.app()
        f = "fields." + T.REJECT_BLOCKLISTED_FIELD
        c.fix_writes = [{"kind": "field", "method": "PUT", "path": "/indexer/5", "read": "/indexer/5", "field": f,
                         "value": True}]
        rec = c.get("/indexer/5")
        other = copy.deepcopy(rec)
        other["fields"][1]["value"] = "changed-key"
        with self.assertRaises(T.Abort):
            c.put("/indexer/5", T.fix_set(other, f, True))                            # the key changed too
        c.put("/indexer/5", T.fix_set(rec, f, True))
        self.assertEqual(len(c.sent), 1)

    def test_post_shapes_and_delete_check(self):
        c = self.app()
        c.fix_writes = [{"kind": "post", "method": "POST", "path": "/command", "body": {"name": "ApplicationIndexerSync"}}]
        with self.assertRaises(T.Abort):
            c.post("/command", {"name": "ApplicationIndexerSync", "x": 1})
        with self.assertRaises(T.Abort):
            c.post("/command", {"name": "RssSync"})
        c.post("/command", {"name": "ApplicationIndexerSync"})
        c.fix_writes = [{"kind": "delete", "method": "DELETE", "path": "/indexer/5", "check": lambda cl: False}]
        with self.assertRaises(T.Abort):
            c.delete("/indexer/5")
        c.fix_writes = [{"kind": "test", "method": "POST", "path": "/indexer/test", "read": "/indexer/5"}]
        with self.assertRaises(T.Abort):
            c.post("/indexer/test", dict(c.get("/indexer/5"), priority=1))           # not the record as it is
        c.post("/indexer/test", c.get("/indexer/5"))
        self.assertEqual([x[1] for x in c.sent], ["/command", "/indexer/test"])

    def test_without_the_flag_nothing(self):
        c = self.app()
        c.safe_actions = False
        c.fix_writes = [{"kind": "post", "method": "POST", "path": "/command", "body": {"name": "ApplicationIndexerSync"}}]
        with self.assertRaises(T.Abort):                                              # protect mode blocks it
            c.post("/command", {"name": "ApplicationIndexerSync"})

    def test_value_parsing(self):
        self.assertIs(T.fix_value("indexer-disable", ""), False)
        self.assertIs(T.fix_value("indexer-disable", "true"), True)
        self.assertEqual(T.fix_value("indexer-priority", "7"), 7)
        for do, v in (("indexer-priority", "51"), ("indexer-priority", "0"), ("indexer-disable", "1"),
                      ("mm-propers", "always"), ("delay-protocol", "both")):
            with self.assertRaises(T.Abort, msg=(do, v)):
                T.fix_value(do, v)


class FakeModel(SC.FakeModel):
    def protected(self, n):
        return (self.inst(n) or {}).get("mode") == "protect"


def args(**kw):
    a = dict(do="indexer-disable", instance=None, item=None, season=None, title=None, target=None, value=None,
             understood=False, preview=False)
    a.update(kw)
    return type("A", (), a)()


class ActFixBase(unittest.TestCase):
    """the fake Prowlarr and arrs and run_act/journal, without ActFix's own tests (a subclass runs only its own)"""
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.model = FakeModel({"instances": {"rad": {"app": "radarr", "mode": "protect"},
                                              "tv": {"app": "sonarr", "mode": "tiered"}}}, self.tmp)
        self.prowlarr = FakeApp(records={"/indexer/5": indexer(5, "Slow"), "/indexer/7": indexer(7, "Old", False),
                                         "/indexer/schema": [{"implementation": "Cardigann", "definitionName": "slow"},
                                                             {"implementation": "Newznab", "definitionName": None}]},
                                health=[{"source": "IndexerNoDefinitionCheck", "type": "warning",
                                         "message": "Indexers have no definition and will not work: Old. Please "
                                                    "remove and (or) re-add to Prowlarr"}], fail_test={5})
        self.rad = FakeApp("radarr", "rad", True, {
            "/indexer/3": indexer(3, "A (Prowlarr)"), "/indexer/4": indexer(4, "B (Prowlarr)"),
            "/indexer/9": indexer(9, "Nzb", protocol="usenet"),
            "/delayprofile/1": {"id": 1, "preferredProtocol": "usenet", "enableUsenet": True, "enableTorrent": True,
                                "tags": [], "order": 2147483647},
            "/downloadclient": [{"id": 1, "protocol": "torrent", "enable": True},
                                {"id": 2, "protocol": "usenet", "enable": False}],
            "/config/mediamanagement/1": {"id": 1, "downloadPropersAndRepacks": "preferAndUpgrade",
                                          "recycleBin": "/r"}})
        self.tv = FakeApp("sonarr", "tv", False, {"/config/mediamanagement/1": {
            "id": 1, "episodeTitleRequired": "always", "downloadPropersAndRepacks": "doNotPrefer"}})

    def run_act(self, **kw):
        out = io.StringIO()
        clients = {"rad": (self.rad, "radarr", "5.0"), "tv": (self.tv, "sonarr", "4.0")}
        with mock.patch.object(T, "connect", lambda model, only=None, **k: {n: clients[n] for n in only}), \
                mock.patch.object(T, "prowlarr_client", lambda model, disc: (self.prowlarr, "prowlarr")), \
                mock.patch.object(T, "discover", lambda model: {}), mock.patch.object(sys, "stdout", out):
            T.cmd_act(self.model, args(**kw))
        self.out = out.getvalue()
        self.assertNotIn(APIKEY, self.out)
        self.assertNotIn(COOKIE, self.out)
        return json.loads(self.out.strip().splitlines()[-1])

    def journal(self):
        d = os.path.join(self.tmp, "journals")
        if not os.path.isdir(d):
            return []
        text = ""
        for f in os.listdir(d):
            with open(os.path.join(d, f)) as fh:
                text += fh.read()
        self.assertNotIn(APIKEY, text)
        self.assertNotIn(COOKIE, text)
        self.assertNotIn("fields", text.replace("fields.", ""))          # never a record
        return [json.loads(x) for x in text.splitlines()]


class ActFix(ActFixBase):
    def test_disable_preview_then_write_then_undo(self):
        p = self.run_act(target="5", preview=True)["preview"]
        self.assertEqual(p["rows"], [{"id": 5, "name": "Slow", "setting": "Enabled", "before": True, "after": False}])
        self.assertEqual(self.prowlarr.sent, [])
        self.assertEqual(self.journal(), [])
        res = self.run_act(target="5")
        self.assertIn("now off", res["message"])
        self.assertIs(self.prowlarr.records["/indexer/5"]["enable"], False)
        self.assertEqual(self.prowlarr.records["/indexer/5"]["fields"][1]["value"], APIKEY)   # nothing else changed
        rows = self.journal()
        self.assertEqual([r["phase"] for r in rows], ["attempt", "ok"])
        self.assertEqual(rows[1]["fix"], {"do": "indexer-disable", "instance": "", "target": 5, "name": "Slow",
                                          "field": "enable", "before": True, "after": False})
        self.assertIsNone(rows[0]["body"])
        with self.assertRaisesRegex(T.Abort, "Slow .Prowlarr tested it and refused the save"):
            self.run_act(target="5", value="true")                                     # Undo: it still fails its test
        self.assertIs(self.prowlarr.records["/indexer/5"]["enable"], False)
        self.prowlarr.fail_test = set()
        res = self.run_act(target="5", value="true")                                   # Undo
        self.assertIs(self.prowlarr.records["/indexer/5"]["enable"], True)
        with self.assertRaises(T.Abort):
            self.run_act(target="5", value="true")                                     # already: nothing to change

    def test_priority_on_a_protected_prowlarr(self):
        self.assertTrue(self.prowlarr.protect)
        # C3-1: Prowlarr tests an enabled indexer before it saves it. Refused and said, in the app's own words without
        # the address and query, nothing saved, and never sent again with forceSave
        with self.assertRaises(T.Abort) as e:
            self.run_act(do="indexer-priority", target="5")
        self.assertEqual(str(e.exception), "Not changed: Slow (Prowlarr tested it and refused the save: Unable to connect "
                         "to indexer, indexer's server is unavailable. Try again later. HTTP request failed: "
                         "[500:InternalServerError] [GET] at [address hidden])")
        self.assertEqual(self.prowlarr.records["/indexer/5"]["priority"], 25)
        self.assertEqual([p for _m, p, _b in self.prowlarr.sent], ["/indexer/5"])
        self.assertEqual([r["phase"] for r in self.journal()], ["attempt", "error"])
        self.prowlarr.fail_test = set()
        self.run_act(do="indexer-priority", target="5")
        self.assertEqual(self.prowlarr.records["/indexer/5"]["priority"], 50)
        self.run_act(do="indexer-priority", target="5", value="25")
        self.assertEqual(self.prowlarr.records["/indexer/5"]["priority"], 25)

    def test_retest_and_sync(self):
        res = self.run_act(do="prowlarr-retest", target="5")
        self.assertIn("still fails", res["message"])
        self.assertIn("Unable to connect", res["message"])
        res = self.run_act(do="prowlarr-retest", target="all")
        self.assertIn("failing: Slow", res["message"])
        self.assertEqual(self.run_act(do="prowlarr-sync")["message"], "Prowlarr is syncing its indexers to the apps")
        self.assertEqual([(m, p) for m, p, _ in self.prowlarr.sent],
                         [("POST", "/indexer/test"), ("POST", "/indexer/testall"), ("POST", "/command")])
        self.assertEqual(self.prowlarr.sent[-1][2], {"name": "ApplicationIndexerSync"})
        self.journal()                                          # no key in it, though the test echoed one
        res = self.run_act(do="arr-retest", instance="rad")
        self.assertIn("3 passed", res["message"])
        self.assertEqual(self.rad.sent, [("POST", "/indexer/testall", None)])

    def test_test_all_names_every_failing_indexer(self):
        for i in range(20, 32):
            self.prowlarr.records[f"/indexer/{i}"] = indexer(i, f"Idx {i}")
        self.prowlarr.fail_test = {21, 29, 31}
        msg = self.run_act(do="prowlarr-retest", target="all")["message"]
        for n in ("Idx 21", "Idx 29", "Idx 31"):
            self.assertIn(n, msg)
        self.assertNotIn("Idx 20", msg)

    def test_delete_only_without_definition_and_ticked(self):
        with self.assertRaises(T.Abort):
            self.run_act(do="indexer-delete", target="5", understood=True)                # enabled, has a definition
        self.prowlarr.records["/indexer/5"]["enable"] = False
        with self.assertRaises(T.Abort):
            self.run_act(do="indexer-delete", target="5", understood=True)                # still has a definition
        p = self.run_act(do="indexer-delete", target="7", preview=True)["preview"]
        self.assertTrue(p["danger"])
        with self.assertRaises(T.Abort):
            self.run_act(do="indexer-delete", target="7")                                  # not ticked
        self.assertEqual(self.prowlarr.sent, [])
        res = self.run_act(do="indexer-delete", target="7", understood=True)
        self.assertEqual(res["message"], "Prowlarr deleted Old")
        self.assertEqual(self.prowlarr.sent, [("DELETE", "/indexer/7", None)])
        fx = [r for r in self.journal() if r["phase"] == "ok"][0]["fix"]
        self.assertEqual(fx, {"do": "indexer-delete", "target": 7, "name": "Old", "implementation": "Cardigann"})

    def test_an_enabled_indexer_without_definition_is_deleted_too(self):
        # Prowlarr can't read or save an indexer whose definition is gone (GET/PUT /indexer/{id} answer 404), so it
        # can't be disabled first: the delete needs only the health check and the schema
        self.prowlarr.records["/indexer/7"]["enable"] = True
        p = self.run_act(do="indexer-delete", target="7", preview=True)["preview"]
        self.assertIn("enabled, no definition", p["rows"][0]["before"])
        self.run_act(do="indexer-delete", target="7", understood=True)
        self.assertEqual(self.prowlarr.sent, [("DELETE", "/indexer/7", None)])

    def test_reject_blocklisted_on_several_indexers_of_a_protected_library(self):
        p = self.run_act(do="indexer-reject-blocklisted", instance="rad", target="3,4", preview=True)["preview"]
        self.assertEqual([(r["name"], r["before"], r["after"]) for r in p["rows"]],
                         [("A (Prowlarr)", False, True), ("B (Prowlarr)", False, True)])
        self.run_act(do="indexer-reject-blocklisted", instance="rad", target="3,4")
        for i in (3, 4):
            self.assertIs(T.fix_get(self.rad.records[f"/indexer/{i}"], "fields." + T.REJECT_BLOCKLISTED_FIELD)[1], True)
        with self.assertRaises(T.Abort):
            self.run_act(do="indexer-reject-blocklisted", instance="rad", target="9")       # usenet
        self.run_act(do="indexer-reject-blocklisted", instance="rad", target="4", value="false")   # Undo one
        self.assertIs(T.fix_get(self.rad.records["/indexer/4"], "fields." + T.REJECT_BLOCKLISTED_FIELD)[1], False)

    def test_a_refused_indexer_is_named_and_the_rest_go_on(self):
        self.rad.records["/indexer/6"] = indexer(6, "C (Prowlarr)")
        self.rad.fail_test = {3}
        res = self.run_act(do="indexer-reject-blocklisted", instance="rad", target="3,4,6")

        def on():
            return [i for i in (3, 4, 6) if T.fix_get(self.rad.records[f"/indexer/{i}"],
                                                      "fields." + T.REJECT_BLOCKLISTED_FIELD)[1]]
        self.assertEqual(on(), [4, 6])
        self.assertIn("is now on for B (Prowlarr), C (Prowlarr) (read back). Not changed: A (Prowlarr) (rad tested it and "
                      "refused the save: Unable", res["message"])
        self.assertEqual([r["name"] for r in res["refused"]], ["A (Prowlarr)"])
        self.assertNotIn("site.example", json.dumps(res))
        # Undo: one that is refused now is named, the other goes back
        self.rad.fail_test = {4}
        res = self.run_act(do="indexer-reject-blocklisted", instance="rad", target="4,6", value="false")
        self.assertEqual((on(), [r["name"] for r in res["refused"]]), ([4], ["B (Prowlarr)"]))

    def test_the_page_says_the_refusal_in_the_apps_words(self):
        """a healthy indexer with nothing recent is refused too, and a reason that names a connection problem is the
        indexer's, not the app's: never "it isn't answering: is it running?" and never "is failing\""""
        for said, want in (("Query successful, but no results in the configured categories were returned from your "
                            "indexer.", "Query successful, but no results in the configured categories"),
                           ("Unable to connect to indexer. Connection refused (site.example:9117)",
                            "Unable to connect to indexer. Connection refused [address hidden]")):
            e = RuntimeError('PUT /indexer/3: HTTP 400 [{"propertyName": "", "errorMessage": "cut')
            e.answer = json.dumps([{"propertyName": "", "errorMessage": said}]).encode()
            why = T.refused_words([{"name": n, "why": T.save_refused("Prowlarr", e, True)} for n in ("A", "B")])
            page = S.stop_words(f"STOP: {why}\n", rc=2, cmd="indexer-priority", wrote=True)
            self.assertIn(f"Not changed: A, B (Prowlarr tested it and refused the save: {want}", str(page))
            for bad in ("is it running", "is failing", "site.example"):
                self.assertNotIn(bad, str(page))
        self.assertEqual(T.save_refused("rad", RuntimeError("PUT /indexer/3: HTTP 500 x")), "")

    def test_an_unclear_answer_still_stops_the_batch(self):
        for err in (RuntimeError("PUT /indexer/3: HTTP 500 oops"), RuntimeError("PUT /indexer/3: HTTP 401 key")):
            self.rad.sent.clear()
            real = self.rad._send

            def send(m, p, d):
                if m == "PUT":
                    self.rad.sent.append((m, p, None))
                    raise err
                return real(m, p, d)
            with mock.patch.object(self.rad, "_send", send), self.assertRaises(T.Abort):
                self.run_act(do="indexer-reject-blocklisted", instance="rad", target="3,4")
            self.assertEqual([p for _m, p, _b in self.rad.sent], ["/indexer/3"], err)

    def test_delay_protocol_either_way_by_the_clients_and_undo_needs_the_journal(self):
        # usenet-only arr: the fix moves a torrent-preferring profile to usenet (no journal needed: a client has it)
        self.rad.records["/delayprofile/1"]["preferredProtocol"] = "torrent"
        self.rad.records["/downloadclient"] = [{"id": 1, "protocol": "torrent", "enable": False},
                                               {"id": 2, "protocol": "usenet", "enable": True}]
        p = self.run_act(do="delay-protocol", instance="rad", target="1", value="usenet", preview=True)["preview"]
        self.assertEqual((p["rows"][0]["before"], p["rows"][0]["after"]), ("torrent", "usenet"))
        self.run_act(do="delay-protocol", instance="rad", target="1", value="usenet")
        self.assertEqual(self.rad.records["/delayprofile/1"]["preferredProtocol"], "usenet")
        # back to torrent (no torrent client): only as the Undo of the change this tool journaled
        self.run_act(do="delay-protocol", instance="rad", target="1", value="torrent")
        self.assertEqual(self.rad.records["/delayprofile/1"]["preferredProtocol"], "torrent")
        # a protocol with no client and no journaled change behind it: refused, nothing sent
        self.rad.records["/delayprofile/2"] = {"id": 2, "preferredProtocol": "usenet", "enableUsenet": True,
                                               "enableTorrent": True, "tags": [1], "order": 1}
        self.rad.records["/downloadclient"] = [{"id": 2, "protocol": "usenet", "enable": True}]
        sent = len(self.rad.sent)
        self.rad.records["/delayprofile/2"]["preferredProtocol"] = "usenet"
        with self.assertRaises(T.Abort):
            self.run_act(do="delay-protocol", instance="rad", target="2", value="torrent")
        self.assertEqual(len(self.rad.sent), sent)

    def test_undo_of_a_delay_profile_that_is_another_one_now(self):
        """1.3.0 (171c): the app was rebuilt, so number 1 is a profile with other delays; its number was its only name"""
        rec = self.rad.records["/delayprofile/1"]
        rec.update(preferredProtocol="torrent", usenetDelay=0, torrentDelay=60, tags=[])
        self.rad.records["/downloadclient"] = [{"id": 2, "protocol": "usenet", "enable": True}]
        p = self.run_act(do="delay-protocol", instance="rad", target="1", value="usenet", preview=True)["preview"]
        self.assertEqual(p["rows"][0]["name"], "delay profile 1 (Usenet 0 min, torrent 60 min, no tag)")
        self.run_act(do="delay-protocol", instance="rad", target="1", value="usenet")
        rec = self.rad.records["/delayprofile/1"]
        rec.update(tags=[4], usenetDelay=30)
        sent = len(self.rad.sent)
        with self.assertRaises(T.Abort) as e:
            self.run_act(do="delay-protocol", instance="rad", target="1", value="torrent")
        self.assertIn("rad now calls it delay profile 1 (Usenet 30 min, torrent 60 min, tags 4)", str(e.exception))
        self.assertEqual(len(self.rad.sent), sent)
        fx = {"before": "torrent", "name": "delay profile 1"}                  # a change from before 1.3.0 says only the number
        with mock.patch.object(T, "fix_latest", lambda *_a: fx):
            self.run_act(do="delay-protocol", instance="rad", target="1", value="torrent")
        self.assertEqual(self.rad.records["/delayprofile/1"]["preferredProtocol"], "torrent")

    def test_delay_and_media_management(self):
        self.run_act(do="delay-protocol", instance="rad", target="1")
        self.assertEqual(self.rad.records["/delayprofile/1"]["preferredProtocol"], "torrent")
        self.run_act(do="mm-propers", instance="rad")
        self.assertEqual(self.rad.sent[-1][1], "/config/mediamanagement/1")
        self.assertEqual(self.rad.records["/config/mediamanagement/1"]["downloadPropersAndRepacks"], "doNotPrefer")
        with self.assertRaises(T.Abort):
            self.run_act(do="mm-episode-title", instance="rad")                       # a Sonarr setting
        self.run_act(do="mm-episode-title", instance="tv")
        self.assertEqual(self.tv.records["/config/mediamanagement/1"]["episodeTitleRequired"], "bulkSeasonReleases")
        self.run_act(do="mm-episode-title", instance="tv", value="always")
        self.assertEqual(self.tv.records["/config/mediamanagement/1"]["episodeTitleRequired"], "always")

    def test_read_back_mismatch_is_an_error(self):
        orig = self.prowlarr._send

        def lazy(method, path, data):                    # the app accepts the PUT and keeps the old value
            if method == "PUT":
                self.prowlarr.sent.append((method, path, None))
                return None
            return orig(method, path, data)
        self.prowlarr._send = lazy
        with self.assertRaises(T.Abort):
            self.run_act(target="5")
        self.assertEqual([r["phase"] for r in self.journal()], ["attempt", "ok", "error"])

    def test_library_not_in_the_config(self):
        with self.assertRaises(T.Abort):
            self.run_act(do="mm-propers", instance="lidarr")


class Page(SC.Page):
    def preview_runner(self, preview):
        self.ran = []

        def run(args, timeout):
            self.ran.append(args)
            # what arrtool's act prints: its own output is redacted (act_print); the page's process holds no key
            out = {"ok": True, "preview": preview} if "--preview" in args else \
                {"ok": True, "message": "done [redacted]"}
            return subprocess.CompletedProcess(args, 0, json.dumps(out) + "\n", "")
        self.svc.act_runner = run

    def test_confirm_shows_before_after_then_runs(self):
        self.start()
        ck = self.set_password()
        self.preview_runner({"title": "Change Enabled in Prowlarr?", "rows": [
            {"id": 5, "name": "Slow", "setting": "Enabled", "before": True, "after": False}], "note": "Only this."})
        form = {"do": "indexer-disable", "target": "5", "back": "/apps#prowlarr"}
        code, body, _ = self.req("POST", "/act", self.html(ck), form)
        page = body.decode()
        self.assertEqual(code, 200)
        self.assertIn("Change Enabled in Prowlarr?", page)
        self.assertRegex(page, r"data-label='Now' class=mut><div class=v>on</div></td><td role=cell data-label='After'>"
                               r"<div class=v><b>off</b></div>")
        self.assertIn("--preview", self.ran[0])
        code, _, h = self.req("POST", "/act", self.html(ck), dict(form, confirmed="1"))
        self.assertEqual(code, 303)
        self.assertTrue(h["Location"].startswith("/apps?msg="), h["Location"])
        self.assertTrue(h["Location"].endswith("#msg"))                  # lands on the result
        self.assertEqual(self.ran[-1][-3:], ["act", "--do=indexer-disable", "--target=5"])
        flash = self.req("GET", h["Location"].split("#")[0], ck)[1].decode()
        self.assertIn("done [redacted]", flash)

    def test_delete_needs_the_tick_box(self):
        self.start()
        ck = self.set_password()
        self.preview_runner({"title": "Delete Old from Prowlarr?", "danger": True, "rows": [
            {"name": "Old", "setting": "indexer", "before": "Cardigann, disabled, no definition", "after": "deleted"}]})
        form = {"do": "indexer-delete", "target": "7", "back": "/apps#prowlarr"}
        page = self.req("POST", "/act", self.html(ck), form)[1].decode()
        self.assertIn("This can't be undone.", page)
        self.assertIn("It can't be added back because Prowlarr no longer has its definition.", page)
        self.assertIn("name=understood value=1 required", page)
        self.assertIn("I understand the indexer is deleted from Prowlarr and can&#x27;t be added back", page)
        self.assertIn("class='danger'", page)
        self.assertNotIn("type=hidden name='understood'", page)
        n = len(self.ran)
        code, _, h = self.req("POST", "/act", self.html(ck), dict(form, confirmed="1"))
        self.assertIn("error=", h["Location"])
        self.assertEqual(len(self.ran), n)                                   # refused: nothing ran
        code, _, h = self.req("POST", "/act", self.html(ck), dict(form, confirmed="1", understood="1"))
        self.assertIn("msg=", h["Location"])
        self.assertEqual(self.ran[-1][-4:], ["act", "--do=indexer-delete", "--target=7", "--understood"])

    def test_refusals(self):
        self.start()
        ck = self.set_password()
        self.svc.cfg["instances"]["lid"] = {"app": "lidarr", "mode": "protect"}
        for form in ({"do": "mm-propers", "instance": "lid"}, {"do": "mm-propers", "instance": "nope"},
                     {"do": "mm-episode-title", "instance": "kr"}, {"do": "indexer-disable", "target": "1,2"},
                     {"do": "indexer-disable", "target": "x"}, {"do": "indexer-priority", "target": "1", "value": "99"},
                     {"do": "prowlarr-sync", "target": "3"}, {"do": "arr-retest", "instance": "kr", "value": "true"}):
            self.assertEqual(self.req("POST", "/act", self.origin | ck, dict(form, confirmed="1"))[0], 400, form)
        self.assertEqual(self.ran, [])


def fleet_rep():
    F = T.finding
    return {"at": "2026-12-07T10:00:00", "unreachable": ["_archive-radarr"], "instances": {
        "rad": {"app": "radarr", "version": "5.1", "ui": "http://rad:7878", "protected": True,
                "health": [{"source": "IndexerStatusCheck", "type": "warning", "message": "Indexers unavailable: A"},
                           {"source": "AllowedHostsCheck", "type": "error", "message": "host refused"}],
                "findings": [F("warn", "indexer-blocklist", "off on 2", "x", ref={"indexers": [3, 4]}),
                             F("warn", "propers", "Propers", "x", ref={"value": "preferAndUpgrade"}),
                             F("info", "delay-profile", "delay profile 1 prefers usenet", "x",
                               ref={"delay": 1, "protocol": "usenet", "to": "torrent"}),
                             F("warn", "cutoff-score", "profile 'HD': cutoff", "x", ref={"profile": 2}),
                             F("info", "unmapped-folders", "3 folders", "x"),
                             F("danger", "file-loss", "9 deleted", "x"), F("info", "mystery", "?", "x")]},
        "lid": {"app": "lidarr", "read_only": True, "ui": "http://lid:8686", "findings": [],
                "health": [{"source": "IndexerStatusCheck", "type": "warning", "message": "m"}]}},
        "prowlarr": {"name": "prowlarr", "ui": "http://pr:9696", "health": [
            {"source": "IndexerLongTermStatusCheck", "type": "error", "message": "m"}], "findings": [
            F("info", "prowlarr-definition", "Old has no definition (disabled)", "x", ref={"indexer": 7, "enable": False}),
            F("info", "indexer-slow", "Slow answers", "x", ref={"indexer": 8, "enable": True, "priority": 25}),
            F("warn", "prowlarr-tags", "tags", "x"), F("warn", "prowlarr-missing", "rad lacks", "x")]}}


class Render(unittest.TestCase):
    def setUp(self):
        S.PAGE_AUTH_FN = lambda: "pw"
        self.addCleanup(lambda: setattr(S, "PAGE_AUTH_FN", lambda: None))
        self.libs = {"rad": {"app": "radarr", "mode": "protect"}, "_archive-radarr": {"app": "radarr", "mode": "tiered"}}

    def test_no_definition_offers_delete_never_disable(self):
        for enable in (True, False):
            acts = S.fleet_acts("prowlarr", "prowlarr", {"key": "prowlarr-definition",
                                                         "ref": {"indexer": 7, "enable": enable}})
            self.assertEqual([a["do"] for a in acts], ["indexer-delete"], enable)

    def section(self, h, sid):
        """one library's block (details.fleetlib, inside Radarr and Sonarr) or one section, by its id"""
        i = h.index(f"id={sid}") if f"id={sid}" in h else h.index(f"id='{sid}'")
        ends = [j for j in (h.find("<details class=fleetlib", i + 1), h.find("</section>", i)) if j > 0]
        return h[i:min(ends)]

    def test_buttons_links_and_read_only(self):
        h = S.render_fleet(S.clean_report("fleet", fleet_rep()), None, self.libs)
        rad = self.section(h, "'i-rad'")
        for do in ("arr-retest", "indexer-reject-blocklisted", "mm-propers", "delay-protocol"):
            self.assertIn(f"name='do' value='{do}'", rad)
        self.assertIn("name='target' value='3,4'", rad)
        self.assertRegex(rad, r"name=back value='/apps#r-f-apps-i-rad-[A-Za-z0-9_-]+'")   # back to the finding's row
        self.assertIn(">Retest indexers<", rad)                          # 1.3.0: one press, so no dots
        for url in ("http://rad:7878/settings/general", "http://rad:7878/add/import",
                    "http://rad:7878/activity/history", "http://rad:7878/settings/profiles"):
            self.assertIn(f"href='{url}' target=_blank rel='noopener noreferrer'", rad)
        # 1.0.7: a Read only library gets the cutoff-score button (one setting, as every Apps fix button)
        self.assertIn("name='do' value='cutoff-score'", rad)
        self.assertIn("Nothing else in the profile changes", rad)
        lid = self.section(h, "'i-lid'")
        self.assertNotIn("action='/act'", lid)                            # read-only: never a button
        self.assertIn("http://lid:8686/settings/indexers", lid)
        # 1.1.2 (F5-5): Prowlarr opens on its warnings; every finding's buttons are on Every finding
        pr = self.section(S.render_fleet(S.clean_report("fleet", fleet_rep()), None, self.libs, view={"psev": "all"}),
                          "prowlarr")
        for do in ("prowlarr-retest", "indexer-delete", "indexer-priority", "indexer-disable", "prowlarr-sync"):
            self.assertIn(f"name='do' value='{do}'", pr)
        self.assertIn("http://pr:9696/settings/applications", pr)
        # 1.0.8 C14: Delete… on a note row is the outline button (red words and border); red fill is its confirm's
        self.assertNotIn("class='danger'", pr)
        self.assertIn("class='small del'", pr)
        # a report read without the config has no archived fold: no Stop checking… (its press would be refused);
        # the fold and its buttons: test_apps_archived_folds
        self.assertNotIn("value='stop_checking'", h)

    def test_library_names_link_only_to_blocks_on_the_page(self):
        rep = fleet_rep()
        rep["instances"]["calm"] = {"app": "sonarr", "version": "4.0", "ui": "http://calm:8989", "health": [],
                                    "findings": []}
        h = S.render_fleet(S.clean_report("fleet", rep), None, self.libs)
        found = re.findall(r"href='/apps\?open=[^#']+#(i-[^']+)'", h)
        self.assertTrue(found)
        for n in found:
            self.assertIn(f"id='{n}'", h)
        self.assertNotIn("#i-calm'", h)                                    # nothing to show: plain text
        self.assertIn("<div class=v><span class='adot ok' aria-hidden=true></span>calm</div>", h)

    def test_viewer_back_link_lands_on_its_section(self):
        self.assertIn("href='/settings?tab=login#viewer'", S.render_viewer_token("t"))
        self.assertNotIn("/settings#webhooks", _testenv.service_source())      # /settings opens Login with no password

    def test_unknown_library_gets_no_button_and_bad_ui_no_link(self):
        rep = fleet_rep()
        rep["instances"]["rad"]["ui"] = "javascript:alert(1)"
        h = S.render_fleet(S.clean_report("fleet", rep), None, {})
        self.assertNotIn("javascript:", h)
        self.assertNotIn("value='arr-retest'", h)
        self.assertNotIn("value='stop_checking'", h)

    def test_what_it_means_column_order_and_alignment(self):
        h = S.render_fleet(S.clean_report("fleet", fleet_rep()), None, self.libs)
        # live review 2026-12-21 (system-8): what it means folds under the check, no column of its own
        heads = re.findall(r"<tr><th><span class=sr>severity</span></th><th>check</th><th>finding</th><th>fix</th></tr>", h)
        self.assertGreaterEqual(len(heads), 3)
        self.assertNotIn("what it means</th>", h)
        self.assertEqual(h.count("<col class=c-sev><col class=c-chk><col><col class=c-fix>"),
                         h.count("<div class=ftab>"))
        self.assertIn(S._e(S.CHECK_MEANS["indexer-blocklist"]), h)
        self.assertIn(S._e(S.CHECK_MEANS["IndexerStatusCheck"]), h)
        self.assertRegex(h, r"<td data-label='Check'><div class=v>[^<]*(?:<[^>]+>[^<]*)*?<details class=fmean>"
                            r"<summary>What it means</summary>")
        row = re.search(r"<div class=v>mystery</div></td><td data-label='Finding'>", h)
        self.assertTrue(row)                                               # unknown check: nothing under its name
        self.assertIn("data-label='Fix'", h)
        self.assertIn("data-label='Finding'", h)

    def test_every_open_path_is_known_and_every_check_has_words(self):
        for kind, m in S.OPEN_PATHS.items():
            for k, p in m.items():
                self.assertTrue(p.startswith("/"), (kind, k))
                self.assertIn(p, S.OPEN_WORDS, (kind, k))
        for src in S.HEALTH_WORDS:
            self.assertIn(src, S.CHECK_MEANS, src)
            self.assertTrue(S.open_path("arr", src) or S.open_path("prowlarr", src), src)
        self.assertEqual(S.open_url("http://p:9696/", "prowlarr", "prowlarr-tags"), "http://p:9696/settings/applications")
        self.assertEqual(S.open_url("ftp://x", "arr", "propers"), "")

    def test_recent_with_undo(self):
        rec = [{"at": "2026-12-07T10:00", "what": "Prowlarr: Slow: Enabled on → off",
                "undo": {"do": "indexer-disable", "target": "8", "value": "true", "label": "Undo…"}},
               {"at": "2026-12-07T09:00", "what": "Prowlarr: delete Old", "undo": None, "why": "can't be undone"}]
        h = S.render_fleet(S.clean_report("fleet", fleet_rep()), None, self.libs, rec)
        sec = self.section(h, "changed")
        self.assertIn("name='value' value='true'", sec)
        self.assertIn("can&#x27;t be undone", sec)

    def test_back_with_fragment(self):
        self.assertEqual(S.back_with("/apps#i-rad", "msg", "ab"), "/apps?msg=ab#i-rad")
        self.assertEqual(S.act_back("/apps#i-rad"), "/apps#i-rad")
        self.assertEqual(S.act_back("/apps#i-<x>"), "/fix")

    def test_to_fix_health_means_and_lq_stage(self):
        i = {"id": "health:rad:h:X", "area": "health", "library": "rad", "what": "IndexerStatusCheck", "detail": "d",
             "fix": "f", "cmd": None, "link": "/apps", "overlay": None, "ignored": False,
             "means": S.CHECK_MEANS["IndexerStatusCheck"], "arr_path": "/settings/indexers"}
        h = S.render_fix([i], "health", arrs={"rad": {"ui": "http://rad:7878", "app": "radarr"}})
        self.assertIn("What it means: " + S._e(S.CHECK_MEANS["IndexerStatusCheck"]), h)
        self.assertIn("http://rad:7878/settings/indexers", h)
        lq = {"id": "lqcand:-:grp", "area": "lqcand", "library": None, "what": "GRP", "detail": "", "fix": "f",
              "cmd": None, "link": "/indexers", "overlay": None, "ignored": False,
              "stage": {"action": "/changes/move", "fields": {"group": "GRP", "tier": "lq"},
                        "label": "Stage as low quality"}}
        h = S.render_fix([lq], "lqcand")
        # 1.1.2: staged on the Ladder only; the row links there with the move filled in
        self.assertNotIn("action='/changes/move'", h)
        self.assertIn("href='/ladder?group=GRP&amp;tier=lq#lmove'", h)
        self.assertIn(">Stage as low quality on the Ladder →<", h)


class RecentFromJournal(unittest.TestCase):
    def test_latest_change_gets_the_undo(self):
        svc = type("Svc", (), {})()
        svc.state_dir = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, svc.state_dir, True)
        svc.clock = lambda: __import__("datetime").datetime(2026, 12, 7, 12, 0)
        d = os.path.join(svc.state_dir, "journals")
        os.makedirs(d)
        fx = lambda before, after, at: {"at": at, "phase": "ok", "what": "w", "fix": {  # noqa: E731
            "do": "indexer-priority", "instance": "", "target": 5, "name": "Slow", "field": "priority",
            "before": before, "after": after}}
        with open(os.path.join(d, "actions-20261207.jsonl"), "w") as fh:
            for r in (fx(25, 50, "2026-12-07T10:00:00"), fx(50, 30, "2026-12-07T11:00:00"),
                      {"at": "2026-12-07T11:30:00", "phase": "attempt", "fix": {"do": "indexer-disable"}}):
                fh.write(json.dumps(r) + "\n")
        out = S.Service.fix_recent(svc)
        self.assertEqual(out[0]["undo"], {"do": "indexer-priority", "target": "5", "value": "50", "label": "Undo…"})
        self.assertIsNone(out[1]["undo"])
        self.assertEqual(out[1]["why"], "changed again since")


class StopChecking(SCF.Base):
    def add_archive(self):
        cfg = self.file()
        arch = dict(cfg["instances"]["radarr"], mode="protect", url="http://old:7878")
        for k in ("ladder", "features", "primary"):
            arch.pop(k, None)
        cfg["instances"]["_archive-radarr"] = arch
        with open(self.svc.config_path, "w") as fh:
            json.dump(cfg, fh)
        self.svc.cfg = cfg
        with open(os.path.join(self.svc.state_dir, "fleet.json"), "w") as fh:
            json.dump({"at": "x", "instances": {}, "unreachable": ["_archive-radarr"]}, fh)
        return cfg

    def test_stop_then_undo(self):
        before = self.add_archive()
        form = {"section": "stop_checking", "instance": "_archive-radarr"}
        page = self.req("POST", "/settings/config", self.html(self.ck), form)[1].decode()
        self.assertIn("Stop checking _archive-radarr?", page)
        self.assertIn("name=understood value=1 required", page)
        self.assertIn("class='danger'", page)
        code, _, h = self.save(form)                                         # confirmed, not ticked
        self.assertIn("error=", h["Location"])
        self.assertIn("_archive-radarr", self.file()["instances"])
        code, _, h = self.save(dict(form, understood="1"))
        self.assertEqual(code, 303)
        self.assertTrue(h["Location"].startswith("/apps?msg="), h["Location"])
        self.assertNotIn("_archive-radarr", self.file()["instances"])
        recent = self.svc.fix_recent()
        u = recent[0]["undo"]
        self.assertEqual((u["section"], u["instance"]), ("stop_checking_undo", "_archive-radarr"))
        self.assertTrue(os.path.exists(os.path.join(self.svc.state_dir, "config-backups", u["backup"])))
        fleet = self.req("GET", "/apps", self.ck)[1].decode()
        self.assertIn(u["backup"], fleet)
        # 1.3.0 (U3-4): pressed on All undos, a refusal and the result go back to that list
        listed = {"section": "stop_checking_undo", "instance": "_archive-radarr", "back": "/undo?type=fix"}
        code, _, h = self.save(dict(listed, backup="nope"))
        self.assertTrue(h["Location"].startswith("/undo?type=fix&error="), h["Location"])
        code, _, h = self.save(dict(listed, backup=u["backup"]))
        self.assertEqual(code, 303)
        self.assertTrue(h["Location"].startswith("/undo?type=fix&msg="), h["Location"])
        self.assertEqual(self.file(), before)

    def test_what_goes_with_the_library_is_named_and_comes_back(self):
        """1.2.10: its number, its language and its entry in a Leaving Soon that is off"""
        n = "old-radarr"
        for before_1210 in (False, True):
            cfg = self.add_archive()
            cfg["instances"][n] = dict(cfg["instances"].pop("_archive-radarr"), archived=True)
            cfg.setdefault("sweep", {})["own_score_under"] = {n: 1600}
            cfg["import_check"] = {"library_language": {n: "German"}}
            cfg["leaving_soon"] = {"enabled": False, "libraries": {n: {"section": "Movies"}}}
            with open(self.svc.config_path, "w") as fh:
                json.dump(cfg, fh)
            self.svc.cfg = before = cfg
            with open(os.path.join(self.svc.state_dir, "fleet.json"), "w") as fh:
                json.dump({"at": "x", "instances": {}, "unreachable": [n]}, fh)
            form = {"section": "stop_checking", "instance": n}
            page = S.html.unescape(self.req("POST", "/settings/config", self.html(self.ck), form)[1].decode())
            self.assertIn("its number for the Your own scores search, its language and its Leaving Soon rules", page)
            code, _, h = self.save(dict(form, understood="1"))
            self.assertIn("msg=", h["Location"])
            if before_1210:                                  # stopped by an older version: only the library itself went
                cur = json.loads(json.dumps(before))
                cur["instances"].pop(n)
                with open(self.svc.config_path, "w") as fh:
                    json.dump(cur, fh)
                self.svc.cfg = cur
            else:
                self.assertNotIn(n, json.dumps(self.file()))
            u = self.svc.fix_recent()[0]["undo"]
            code, _, h = self.save({"section": "stop_checking_undo", "instance": n, "backup": u["backup"]})
            self.assertIn("msg=", h["Location"])
            self.assertEqual(self.file(), before)

    def test_only_unreachable_archive(self):
        self.add_archive()
        for n in ("radarr", "nope"):
            code, _, h = self.save({"section": "stop_checking", "instance": n, "understood": "1"})
            self.assertIn("error=", h["Location"])
        self.assertIn("radarr", self.file()["instances"])

    def test_undo_refused_when_the_config_changed_since(self):
        self.add_archive()
        self.save({"section": "stop_checking", "instance": "_archive-radarr", "understood": "1"})
        u = self.svc.fix_recent()[0]["undo"]
        cfg = self.file()
        cfg["instances"]["radarr"]["url"] = "http://radarr2:7878"
        with open(self.svc.config_path, "w") as fh:
            json.dump(cfg, fh)
        code, _, h = self.save({"section": "stop_checking_undo", "instance": "_archive-radarr", "backup": u["backup"]})
        self.assertIn("error=", h["Location"])
        self.assertNotIn("_archive-radarr", self.file()["instances"])



class ArchivedFlag(unittest.TestCase):
    def test_flag_or_old_prefix(self):
        libs = {"radarr-old": {"app": "radarr", "archived": True}, "_archive-x": {"app": "radarr"},
                "radarr": {"app": "radarr"}}
        down = list(libs)
        self.assertTrue(S.stop_checking_ok("radarr-old", libs, down))
        self.assertTrue(S.stop_checking_ok("_archive-x", libs, down))
        self.assertFalse(S.stop_checking_ok("radarr", libs, down))
        self.assertFalse(S.stop_checking_ok("radarr-old", libs, []))          # reachable: no button


class IndexersSync(unittest.TestCase):
    def setUp(self):
        self._auth = S.PAGE_AUTH_FN
        S.PAGE_AUTH_FN = lambda: "password"

    def tearDown(self):
        S.PAGE_AUTH_FN = self._auth

    def test_sync_now_only_when_a_library_differs(self):
        pr = {"ui": "http://prowlarr:9696", "sync": [{"arr": "radarr", "state": "drift", "missing": ["IdxB"]},
                                                    {"arr": "sonarr", "state": "ok"}]}
        h = S.render_prowlarr_sync({"prowlarr": pr})
        self.assertEqual(h.count("value='prowlarr-sync'"), 1)
        self.assertIn("href='http://prowlarr:9696/settings/applications'", h)
        self.assertIn("Open in Prowlarr ↗", h)
        ok = S.render_prowlarr_sync({"prowlarr": dict(pr, sync=[{"arr": "sonarr", "state": "ok"}])})
        self.assertNotIn("value='prowlarr-sync'", ok)

    def test_states_say_what_to_do(self):
        pr = {"sync": [{"arr": "anime", "state": "no app"}, {"arr": "radarr-4k", "state": "ambiguous"}]}
        h = S.render_prowlarr_sync({"prowlarr": pr})
        self.assertIn("Prowlarr has no app for this library: add it in Prowlarr", h)
        self.assertIn("two Prowlarr apps have this library&#x27;s address: remove one in Prowlarr", h)
        self.assertNotIn("value='prowlarr-sync'", h)


def parr_app(i=1, name="Radarr", base="http://app", on=False, **kw):
    """an app as Prowlarr 3.2.1 answers it (seen on a real one, 2026-12-25): the arr's key hidden"""
    a = {"id": i, "name": name, "implementation": "Radarr", "configContract": "RadarrSettings", "syncLevel": "fullSync",
         "tags": [2], "fields": [{"name": "prowlarrUrl", "value": "http://p:9696"}, {"name": "baseUrl", "value": base},
                                 {"name": "apiKey", "value": T.HIDDEN_SECRET, "privacy": "apiKey"},
                                 {"name": "authPassword", "privacy": "password"},
                                 {"name": "syncCategories", "value": [2000, 2010]},
                                 {"name": T.PROWLARR_APP_REJECT_FIELD, "value": on}]}
    return dict(a, **kw)


APPF = "fields." + T.PROWLARR_APP_REJECT_FIELD


class ProwlarrAppReject(ActFixBase):
    """1.1.10: Prowlarr's own Sync Reject Blocklisted Torrent Hashes, one library's app at a time"""
    DO = "prowlarr-app-reject"

    def setUp(self):
        super().setUp()
        self.prowlarr.records.update({"/applications/1": parr_app(),
                                      "/applications/2": parr_app(2, "Other", "http://other:7979")})

    def press(self, **kw):
        return self.run_act(**dict({"do": self.DO, "instance": "rad", "target": "1"}, **kw))

    def refused(self, words, **kw):
        with self.assertRaisesRegex(T.Abort, words):
            self.press(**kw)
        self.assertEqual(self.prowlarr.sent, [])

    def test_preview_press_and_undo_change_one_value(self):
        was = copy.deepcopy(self.prowlarr.records["/applications/1"])
        p = self.press(preview=True)["preview"]
        self.assertEqual([(r["before"], r["after"]) for r in p["rows"]], [(False, True)])
        self.assertEqual((self.prowlarr.sent, self.journal()), ([], []))
        m = self.press()["message"]
        self.assertIn("Prowlarr is passing it on to rad", m)
        self.assertEqual([x[:2] for x in self.prowlarr.sent], [("PUT", "/applications/1")])
        self.assertEqual(self.prowlarr.records["/applications/1"], T.fix_set(was, APPF, True))
        self.assertEqual(self.rad.sent, [])                                    # nothing goes to the library from here
        self.assertEqual(self.journal()[-1]["fix"], {"do": self.DO, "instance": "rad", "target": 1, "name": "Radarr",
                                                     "field": APPF, "before": False, "after": True})
        with self.assertRaisesRegex(T.Abort, "already on"):
            self.press()
        self.press(value="false")
        self.assertEqual(self.prowlarr.records["/applications/1"], was)

    def test_an_undo_needs_its_own_change(self):
        self.prowlarr.records["/applications/1"] = parr_app(on=True)
        self.refused("not the old value", value="false")

    def test_refuses_before_anything_is_sent(self):
        self.refused("isn't the one that points at rad", target="2")
        self.refused("no such app", target="9")
        self.refused("not a Radarr or Sonarr", instance="nope")
        self.prowlarr.records["/applications/3"] = parr_app(3, "Copy")
        self.refused("isn't the one that points at rad")                       # two point there: never a guess
        del self.prowlarr.records["/applications/3"]
        f = lambda n, **v: [dict(x, **v) if x["name"] == n else x for x in parr_app()["fields"]]      # noqa: E731
        for bad, words in (({"syncLevel": "addOnly"}, "Full Sync"),
                           ({"fields": f("apiKey", value="abc")}, "hide this app's key"),
                           ({"fields": f("authPassword", value="abc")}, "hide this app's key"),
                           ({"fields": parr_app()["fields"][:-1]}, "no Sync Reject")):
            self.prowlarr.records["/applications/1"] = parr_app(**bad)
            self.refused(words)
            self.refused(words, preview=True)

    def test_another_librarys_app_on_the_same_port_is_never_changed(self):
        """1.1.10 review 7: the Apps check takes the only app on a port; a write needs the same address"""
        self.prowlarr.records = {k: v for k, v in self.prowlarr.records.items() if not k.startswith("/applications")}
        self.prowlarr.records["/applications/2"] = parr_app(2, "Other", "http://other:80")
        self.rad.base = "http://app:80"
        self.assertEqual(T._prowlarr_app_for("radarr", self.rad.base, T.prowlarr_app_rows(
            [self.prowlarr.records["/applications/2"]], {}))["id"], 2)
        self.refused("is at other:80, another address than rad has here", target="2")
        self.refused("another address than rad has here", target="2", preview=True)

    def test_the_confirm_names_the_apps_address(self):
        self.assertIn("The app is the one at app", str(self.press(preview=True)["preview"]))

    def test_waits_for_a_sync_that_runs(self):
        for st in ("queued", "started"):
            self.prowlarr.commands = [{"name": "ApplicationIndexerSync", "status": st}]
            self.refused("Prowlarr is syncing now. Try again in a minute")
        for odd in (None, {}, ["x"]):                                  # an answer that isn't a list: not known
            self.prowlarr.commands = odd
            self.refused("Prowlarr's running tasks could not be read")
        self.prowlarr.commands = [{"name": "ApplicationIndexerSync", "status": "completed"},
                                  {"name": "RssSync", "status": "started"}]
        self.press()

    def test_the_gate_takes_this_one_shape(self):
        c = self.prowlarr
        c.safe_actions = True
        c.fix_writes = [{"kind": "appfield", "method": "PUT", "path": "/applications/1", "value": True}]
        good = T.fix_set(parr_app(), APPF, True)
        for path, body in (("/applications/1?forceSave=true", good), ("/applications/bulk", good),
                           ("/applications/2", T.fix_set(parr_app(2, "Other", "http://other:7979"), APPF, True)),
                           ("/applications/1", dict(good, syncLevel="disabled")), ("/applications/1", dict(good, tags=[])),
                           ("/applications/1", T.fix_set(good, "fields.apiKey", "x")),
                           ("/applications/1", T.fix_set(good, APPF, 1)), ("/applications/1", parr_app())):
            with self.assertRaises(T.Abort, msg=(path, body)):
                c.put(path, body)
        c.records["/applications/1"] = parr_app(implementation="Lidarr")
        with self.assertRaises(T.Abort):                                       # the record read inside the gate decides
            c.put("/applications/1", dict(good, implementation="Lidarr"))
        self.assertEqual(c.sent, [])
        c.records["/applications/1"] = parr_app()
        c.put("/applications/1", good)
        self.assertEqual(len(c.sent), 1)
        self.rad.safe_actions = True
        self.rad.fix_writes = c.fix_writes
        with self.assertRaises(T.Abort):                                       # Prowlarr only
            self.rad.put("/applications/1", good)


class TheTableOfWrites(unittest.TestCase):
    """AGENTS.md, "One table of writes" (1.1.8): the lists worked out from WRITE_TABLE are the ones written by hand
    before it, in the same order"""
    OLD = {"FIX_RUN_ACTIONS": ("prowlarr-retest", "arr-retest", "prowlarr-sync"),
           "FIX_DANGER_ACTIONS": ("indexer-delete",), "FIX_BATCH_ACTIONS": ("indexer-suggested",),
           "FIX_NO_TARGET_ACTIONS": ("mm-propers", "mm-episode-title"),
           "FIX_ACTIONS": ("indexer-disable", "indexer-priority", "indexer-reject-blocklisted", "prowlarr-app-reject",
                           "delay-protocol",
                           "mm-propers", "mm-episode-title", "cutoff-score", "proxy-host", "prowlarr-retest",
                           "arr-retest", "prowlarr-sync", "indexer-delete", "indexer-suggested")}

    def test_the_lists_are_as_before(self):
        for name, old in self.OLD.items():
            self.assertEqual(getattr(T, name), old, name)
        self.assertEqual(sorted(T.FIX_PROWLARR_ACTIONS), sorted((
            "prowlarr-retest", "prowlarr-sync", "indexer-disable", "indexer-priority", "indexer-delete",
            "indexer-suggested", "proxy-host")))
        self.assertEqual(T.FIX_TARGETS_MAX, 20)

    def test_each_row_agrees_with_the_code_it_describes(self):
        self.assertEqual(tuple(T.WRITE_TABLE), T.FIX_ACTIONS)
        for kind, specs in (("field", T.FIX_FIELD_ACTIONS), ("computed", T.FIX_COMPUTED_ACTIONS)):
            self.assertEqual({d: r.app for d, r in T.WRITE_TABLE.items() if r.kind == kind},
                             {d: s[0] for d, s in specs.items()})
        for do, r in T.WRITE_TABLE.items():
            self.assertEqual(do in T.CONFIRM_ACTIONS, r.confirm != "none", do)    # 1.3.0: a test is one press
            self.assertIn(do, T.PREVIEW_ACTIONS)
            self.assertEqual(r.confirm == "danger", do in T.DANGER_ACTIONS, do)
            self.assertEqual(bool(r.undo), r.kind in ("field", "computed", "batch"), do)
            self.assertFalse(r.schedule or r.script, do)
        self.assertNotIn("/act", S.JS_POSTS)
        self.assertFalse(set(T.WRITE_TABLE) & set(S.RUN_NOW))


if __name__ == "__main__":
    unittest.main()
