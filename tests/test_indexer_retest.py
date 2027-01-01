"""indexer-retest (1.2.2): the scheduled test of a library's indexers when their failures hold the upgrade search. One
test per row of its entry in docs/write-gates.md, and one per reason to send nothing. Offline.
Run: python3 -m unittest discover -s tests -v"""
import contextlib
import datetime
import http.server
import io
import json
import os
import shutil
import sys
import tempfile
import threading
import unittest
from types import SimpleNamespace
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.dirname(HERE))
import _testenv  # noqa: E402,F401  each test starts clean (tests/_testenv.py)
import arrtool as T  # noqa: E402
import service as S  # noqa: E402
import test_changes as CH  # noqa: E402

NO_STATUS = RuntimeError("GET /indexerstatus: HTTP 404")


def ix(i, name, **kw):
    return dict({"id": i, "name": name, "enableAutomaticSearch": True, "enableInteractiveSearch": True}, **kw)


class Guard(unittest.TestCase):
    """indexer_guard's answers, word for word, as they were before indexers_off was taken out of it"""
    NOW = datetime.datetime(2026, 12, 26, 12, 0)                  # as T.utcnow: UTC with no zone

    def guard(self, idx, status, health=(), share=0.5):
        class C:
            def get(self, p):
                v = {"/indexer": idx, "/indexerstatus": status, "/health": health}[p]
                if isinstance(v, Exception):
                    raise v
                return v
        return T.indexer_guard({"radarr": (C(), "radarr", "7")}, share, self.NOW)

    def test_an_empty_or_odd_answer_holds(self):
        """only [] means that there is nothing: an empty body, null or an object is an app that didn't answer the question"""
        one = [ix(1, "A")]
        for odd in (None, {}, {"message": "starting"}, "", "x", 0, [None], ["A"]):
            self.assertEqual(self.guard(odd, []), "cannot read radarr indexers (its answer to /indexer isn't a list)", odd)
            self.assertEqual(self.guard(one, odd), "cannot read radarr indexer status (its answer to /indexerstatus isn't a list)", odd)
            self.assertEqual(self.guard(one, NO_STATUS, odd), "cannot read radarr health (its answer to /health isn't a list)", odd)
        self.assertIsNone(self.guard([], None))                   # no indexers at all: nothing more is read
        self.assertIsNone(self.guard(one, []))
        self.assertIsNone(self.guard(one, NO_STATUS, []))

    def test_its_answers_are_the_same(self):
        four = [ix(1, "A"), ix(2, "B"), ix(3, "C"), ix(4, "D")]

        def st(*rows):
            return [{"indexerId": i, "disabledTill": t} for i, t in rows]

        def he(msg, kind="warning", src="IndexerStatusCheck"):
            return [{"source": src, "type": kind, "message": msg}]
        two = st((1, "2026-12-26T13:00:00Z"), (2, "2026-12-26T14:30:00Z"))
        for want, args in (
                (None, ([], RuntimeError("HTTP 500"))),                          # no indexers: nothing more is read
                (None, ([ix(1, "A", enableAutomaticSearch=False, enableInteractiveSearch=False)], two)),
                (None, (four, st((1, "2026-12-26T13:00:00Z")))),
                (None, (four, st((1, "2026-12-26T11:00:00Z"), (2, "2026-12-26T14:30:00Z")))),     # one is over
                (None, (four, st((8, "2026-12-26T13:00:00Z"), (9, "2026-12-26T14:30:00Z")))),     # not its indexers
                ("radarr: 2 of 4 indexers backing off until 12-26 14:30 UTC (A, B)", (four, two)),
                (None, (four, two, (), 0.75)),
                ("radarr: 1 of 4 indexers backing off until 12-26 13:00 UTC (A)",
                 (four, st((1, "2026-12-26T13:00:00Z")), (), 0)),
                ("radarr: 4 of 4 indexers backing off until 12-26 13:00 UTC (A, B, C)",
                 (four, st(*((i, "2026-12-26T13:00:00Z") for i in (1, 2, 3, 4))))),
                (None, (four, NO_STATUS, he("Indexers unavailable due to failures: A"))),
                ("radarr: 2 of 4 indexers unavailable after failures (A, B)",
                 (four, NO_STATUS, he("Indexers unavailable due to failures: A, B"))),
                ("radarr: 4 of 4 indexers unavailable after failures (A, B, C)",
                 (four, NO_STATUS, he("All indexers are unavailable due to failures", "error"))),
                (None, (four, NO_STATUS, he("Something else: A, B", "error", "RootFolderCheck"))),
                ("cannot read radarr indexers (HTTP 500 no)", (RuntimeError("HTTP 500 no"), two)),
                ("cannot read radarr indexer status (HTTP 503 no)", (four, RuntimeError("HTTP 503 no"))),
                ("cannot read radarr health (HTTP 500 no)", (four, NO_STATUS, RuntimeError("HTTP 500 no")))):
            self.assertEqual(self.guard(*args), want)


KEY = "0123456789abcdef0123456789abcdef"
START = 1_790_000_000
MIN, HOUR, DAY = 60, 3600, 86400


class Net:
    """made-up Radarr, Sonarr, Prowlarr and Cloudflare cache on one local port, by the first part of the path"""
    def __init__(self):
        net, self.calls, self.on_test, self.down = self, [], None, set()
        self.version = {"radarr": "6.0.0.1", "ro": "6.0.0.1", "sonarr": "4.0.20.1"}
        self.names = {n: ["A (Prowlarr)", "B (Prowlarr)"] for n in self.version}
        self.bad = {n: ["A (Prowlarr)", "B (Prowlarr)"] for n in self.version}         # backing off now
        self.after = {n: [] for n in self.version}                                     # still failing after a test
        self.answer = None                                                             # (code, body) of a test
        self.extra = {}                                                                # path -> what a GET answers
        self.pro = [{"id": 1, "name": "A", "enable": True}, {"id": 2, "name": "B", "enable": True}]
        self.prostatus = []
        self.cf = {"counters": {"requests": 1}, "hosts": {}}

        class H(http.server.BaseHTTPRequestHandler):
            def log_message(self, *a):
                pass

            def say(self, code, body):
                raw = body if isinstance(body, bytes) else json.dumps(body).encode()
                self.send_response(code)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(raw)))
                self.end_headers()
                self.wfile.write(raw)

            def do_GET(self):
                self.say(*net.get(self.path))

            def do_POST(self):
                raw = self.rfile.read(int(self.headers.get("Content-Length") or 0))
                who, _, path = self.path[1:].partition("/")
                net.calls.append((who, "POST", "/" + path, raw))
                got = net.test(who)
                if got is None:
                    self.connection.close()
                else:
                    self.say(*got)
        self.srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), H)
        self.srv.daemon_threads = True
        threading.Thread(target=self.srv.serve_forever, args=(0.01,), daemon=True).start()
        self.url = f"http://127.0.0.1:{self.srv.server_port}"

    def close(self):
        self.srv.shutdown()
        self.srv.server_close()

    def indexers(self, n):
        return [ix(i, x, enableRss=True, fields=[{"name": "baseUrl", "value": f"http://prowlarr:9696/{i}/"}])
                for i, x in enumerate(self.names[n], start=1)]

    def get(self, path):
        who, _, p = path[1:].partition("/")
        if who in self.down:
            return 500, {"message": "no"}
        if path in self.extra:
            return self.extra[path]
        if who == "prowlarr":
            return 200, self.pro if p == "api/v1/indexer" else self.prostatus
        if who == "cf":
            return 200, self.cf
        p = p.replace("api/v3/", "")
        if p == "system/status":
            return 200, {"appName": "Sonarr" if who == "sonarr" else "Radarr", "version": self.version[who]}
        if p == "indexer":
            return 200, self.indexers(who)
        if p == "health":
            return 200, [{"source": "IndexerStatusCheck", "type": "warning", "message":
                          "Indexers unavailable due to failures: " + ", ".join(self.bad[who])}] if self.bad[who] else []
        return 404, {"message": "NotFound"}

    def test(self, who):
        if self.on_test:
            self.on_test(who)
        if self.answer == "cut":
            return None
        if self.answer:
            return self.answer
        self.bad[who] = list(self.after[who])
        rows = [{"id": i, "isValid": x not in self.bad[who], "validationFailures": [{
            "errorMessage": f"Unable to connect: http://prowlarr:9696/{i}/api?apikey={KEY}"}]
            if x in self.bad[who] else []} for i, x in enumerate(self.names[who], start=1)]
        return (400 if self.bad[who] else 200), rows


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.net = Net()
        self.addCleanup(self.net.close)
        self.t = START
        for p in (mock.patch.dict(os.environ, {"RT_KEY": KEY}), mock.patch.object(T.time, "time", lambda: self.t),
                  mock.patch.object(T, "PROBE_WAITS", [])):
            p.start()
            self.addCleanup(p.stop)
        with open(os.path.join(HERE, "fixtures", "instances.test.json")) as fh:
            self.cfg = json.load(fh)
        base = self.cfg["instances"]["radarr"]
        self.cfg.update(state_dir=os.path.join(self.tmp, "state"), connection={"method": "static"}, instances={
            "radarr": dict(base, url=self.net.url + "/radarr", api_key_env="RT_KEY")},
            prowlarr={"url": self.net.url + "/prowlarr", "api_key_env": "RT_KEY"}, sweep={})
        for k in ("service", "cloudflare", "report_only", "queue_clean", "leaving_soon", "plex"):
            self.cfg.pop(k, None)
        self.cfg["service"] = {"jobs": {"sweep": {"enabled": True}, "indexer-retest": {"enabled": True, "apply": True}}}

    def add(self, name, app="radarr", mode="protect"):
        self.cfg["instances"][name] = {"app": app, "mode": mode, "url": f"{self.net.url}/{name}", "api_key_env": "RT_KEY"}

    def run_job(self, *flags, after=0):
        """one run of the command, `after` seconds after the last -> its report. self.out: what it printed"""
        self.t += after
        path = os.path.join(self.tmp, "instances.json")
        with open(path, "w") as fh:
            json.dump(self.cfg, fh)
        out = io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(out):
            self.rc = T.main(["--config", path, "indexer-retest", *flags])
        self.out = out.getvalue()
        try:
            with open(os.path.join(self.cfg["state_dir"], T.INDEXER_RETEST_REPORT)) as fh:
                return json.load(fh)
        except OSError:
            return None

    def apply(self, after=0, n="radarr"):
        return self.run_job("--apply", after=after)["libraries"][n]

    def seen(self):
        """the first look, so the next run 15 minutes on may send"""
        self.run_job("--apply")
        self.assertEqual(self.posts(), [])
        self.t += 15 * MIN

    def posts(self):
        return [c for c in self.net.calls if c[1] != "GET"]

    def state(self):
        with open(self.spath()) as fh:
            return json.load(fh)["libraries"]

    def spath(self):
        return os.path.join(self.cfg["state_dir"], T.INDEXER_RETEST_STATE)

    def journal(self):
        d, rows = os.path.join(self.cfg["state_dir"], "journals"), []
        for f in sorted(os.listdir(d)) if os.path.isdir(d) else []:
            if f.endswith(".jsonl"):
                self.assertRegex(f, r"^actions-\d{8}\.jsonl\Z")
                with open(os.path.join(d, f)) as fh:
                    rows += [json.loads(x) for x in fh]
        return rows


class Sends(Base):
    def test_the_one_request(self):
        self.seen()
        got = self.apply()
        self.assertEqual(self.posts(), [("radarr", "POST", "/api/v3/indexer/testall", b"")])
        self.assertEqual((got["state"], got["words"], self.rc), ("tested", "2 passed", 0))
        self.assertIn("INDEXER TEST: 1 library tested again", self.out)

    def test_only_a_report_without_apply(self):
        for _ in range(3):
            got = self.run_job(after=15 * MIN)
        self.assertEqual(got["libraries"]["radarr"]["state"], "would")
        self.assertEqual(self.posts(), [])
        self.assertEqual(self.journal(), [])
        self.assertIn("nothing was sent", self.out)

    def test_two_looks_ten_minutes_apart(self):
        self.assertIn("first time", self.apply()["words"])
        self.assertIn("first time", self.apply(after=9 * MIN)["words"])
        self.assertEqual(self.posts(), [])
        self.assertEqual(self.apply(after=1 * MIN)["state"], "tested")

    def test_a_calm_look_between_starts_over(self):
        self.seen()
        bad, self.net.bad["radarr"] = self.net.bad["radarr"], []
        self.assertEqual(self.apply()["state"], "calm")
        self.net.bad["radarr"] = bad
        self.assertIn("first time", self.apply(after=15 * MIN)["words"])
        self.assertEqual(self.posts(), [])

    def test_an_old_look_does_not_count(self):
        self.seen()
        self.assertIn("first time", self.apply(after=2 * DAY)["words"])

    def test_too_few_backing_off_is_no_test(self):
        self.net.names["radarr"] = ["A (Prowlarr)", "B (Prowlarr)", "C (Prowlarr)"]
        self.net.bad["radarr"] = ["A (Prowlarr)"]
        self.seen()
        self.assertEqual(self.apply()["state"], "calm")
        self.cfg["sweep"]["indexer_backoff_share"] = 0.3                        # the search's own share decides
        self.net.pro.append({"id": 3, "name": "C", "enable": True})
        self.seen()
        self.assertEqual(self.apply()["state"], "tested")

    def test_once_an_hour_also_after_a_restart(self):
        self.net.after["radarr"] = ["B (Prowlarr)"]
        self.seen()
        self.assertEqual(self.apply()["words"], "1 passed, 1 still failing")
        for _ in range(3):
            self.assertIn("in the last hour", self.apply(after=15 * MIN)["words"])
        self.assertEqual(len(self.posts()), 1)
        self.assertEqual(self.apply(after=15 * MIN)["state"], "tested")
        self.assertEqual(len(self.posts()), 2)

    def test_three_that_did_not_help_then_a_day_of_rest(self):
        self.net.after["radarr"] = ["A (Prowlarr)", "B (Prowlarr)"]
        self.seen()
        for _ in range(3):
            self.assertEqual(self.apply()["state"], "tested")
            self.t += HOUR
        last = self.t - HOUR
        self.assertIn("3 tests in a row didn't help", self.apply()["words"])
        while self.t + 30 * MIN < last + DAY:
            self.apply(after=30 * MIN)
        self.assertEqual(len(self.posts()), 3)
        self.apply(after=31 * MIN)
        self.assertEqual(len(self.posts()), 4)

    def test_a_test_that_helped_starts_the_three_over(self):
        self.net.after["radarr"] = ["A (Prowlarr)", "B (Prowlarr)"]
        self.seen()
        self.apply()
        self.apply(after=HOUR)
        self.net.after["radarr"] = []
        self.assertEqual(self.apply(after=HOUR)["words"], "2 passed")           # the third helps
        self.assertEqual(self.apply(after=15 * MIN)["state"], "calm")
        self.assertEqual(self.state()["radarr"]["fails"], 0)
        self.assertFalse(self.state()["radarr"].get("rest"))

    def test_a_failed_test_counts_when_the_wait_ends_before_the_next_look(self):
        bad = self.net.bad["radarr"]
        self.net.after["radarr"] = bad
        for i in range(5):
            self.net.bad["radarr"] = bad
            self.apply()                                                        # the first look
            self.assertEqual(self.apply(after=15 * MIN)["state"], "tested" if i < 3 else "wait")
            self.net.bad["radarr"] = []                                         # its wait is over: a calm look
            self.assertEqual(self.apply(after=15 * MIN)["state"], "calm")
            self.t += HOUR
        self.assertEqual(len(self.posts()), 3)

    def test_a_stopped_or_unclear_test_counts_too(self):
        bad, self.net.answer = self.net.bad["radarr"], "cut"
        self.seen()
        self.apply()
        self.net.bad["radarr"] = []
        self.apply(after=15 * MIN)
        self.assertEqual(self.state()["radarr"]["fails"], 1)
        self.net.bad["radarr"] = bad
        self.apply(after=HOUR)
        self.t += 15 * MIN
        with mock.patch.object(T.Client, "_send", autospec=True, side_effect=Journaled.stop_on_post(T.Client._send)):
            with self.assertRaises(KeyboardInterrupt):
                self.run_job("--apply")
        self.assertEqual(self.state()["radarr"]["fails"], 2)

    def test_passed_but_still_held_up_did_not_help(self):
        self.net.on_test = lambda who: setattr(self.net, "answer", (200, [{"id": 1, "isValid": True},
                                                                          {"id": 2, "isValid": True}]))
        self.seen()
        self.assertEqual(self.apply()["words"], "2 passed")
        self.assertEqual(self.state()["radarr"]["fails"], 0)
        self.apply(after=15 * MIN)
        self.assertEqual(self.state()["radarr"]["fails"], 1)

    def test_a_calm_hour_does_not_end_the_rest(self):
        self.net.after["radarr"] = ["A (Prowlarr)", "B (Prowlarr)"]
        self.seen()
        for _ in range(3):
            self.apply()
            self.t += HOUR
        self.apply()
        bad, self.net.bad["radarr"] = self.net.bad["radarr"], []
        self.assertEqual(self.apply(after=HOUR)["state"], "calm")
        self.net.bad["radarr"] = bad
        self.apply(after=HOUR)
        self.assertIn("3 tests in a row", self.apply(after=HOUR)["words"])
        self.assertEqual(len(self.posts()), 3)

    def test_one_library_does_not_use_up_another_ones_hour(self):
        self.add("sonarr", "sonarr", "tiered")
        self.cfg["instances"]["sonarr"].update({k: v for k, v in self.cfg["instances"]["radarr"].items()
                                                if k not in ("app", "url")})
        self.net.bad["sonarr"] = []
        self.seen()
        self.apply()
        self.net.bad["sonarr"] = ["A (Prowlarr)"]
        self.apply(after=15 * MIN)
        self.assertEqual(self.apply(after=15 * MIN, n="sonarr")["state"], "tested")
        self.assertEqual([c[0] for c in self.posts()], ["radarr", "sonarr"])


class Journaled(Base):
    def test_before_the_request_and_after(self):
        self.net.after["radarr"] = ["B (Prowlarr)"]
        at_send = []
        self.net.on_test = lambda who: at_send.append((self.journal(), self.state()["radarr"]))
        self.seen()
        self.apply()
        rows, saved = at_send[0]
        self.assertEqual([(r["phase"], r["instance"], r["method"], r["path"], r["body"]) for r in rows],
                         [("attempt", "radarr", "POST", "/indexer/testall", None)])
        self.assertEqual(rows[0]["retest"]["off"], ["A (Prowlarr)", "B (Prowlarr)"])
        self.assertIn("A (Prowlarr), B (Prowlarr)", rows[0]["what"])
        self.assertEqual((saved["sent"], saved["fails"], saved["result"]["outcome"]), (self.t, 1, "unknown"))
        rows = self.journal()
        self.assertEqual([r["phase"] for r in rows], ["attempt", "ok"])
        self.assertEqual((rows[1]["retest"]["passed"], rows[1]["retest"]["failing"]), (1, ["B (Prowlarr)"]))
        self.assertEqual(rows[1]["what"], "Indexers tested again: 1 passed, 1 still failing")

    def test_no_address_or_key_is_kept(self):
        self.net.after["radarr"] = ["A (Prowlarr)", "B (Prowlarr)"]
        self.seen()
        self.apply()
        self.assertEqual(self.state()["radarr"]["result"]["words"], "0 passed, 2 still failing")
        for d, _, files in os.walk(self.cfg["state_dir"]):
            for f in files:
                with open(os.path.join(d, f), "rb") as fh:
                    raw = fh.read()
                self.assertNotIn(b"apikey", raw, f)
                self.assertNotIn(KEY.encode(), raw, f)
                self.assertNotIn(b"prowlarr:9696", raw, f)
        self.assertNotIn("apikey", self.out)

    def test_no_clear_answer_counts_and_is_not_sent_again(self):
        for answer in ("cut", (502, {"message": "Bad Gateway"}), (200, {"odd": 1}), (200, [])):
            with self.subTest(answer=answer):
                self.net.calls.clear()
                shutil.rmtree(self.cfg["state_dir"], True)
                self.net.answer = answer
                self.seen()
                self.assertIn("no clear answer", self.apply()["words"])
                self.assertEqual([r["phase"] for r in self.journal()], ["attempt", "unknown"])
                self.apply(after=15 * MIN)
                self.apply(after=15 * MIN)
                self.assertEqual(len(self.posts()), 1)
                self.assertEqual(self.state()["radarr"]["fails"], 1)

    def test_a_refusal_counts_too(self):
        self.net.answer = (401, {"error": "Unauthorized"})
        self.seen()
        self.assertEqual(self.apply()["words"], "Radarr refused the test")
        self.assertEqual(self.rc, 1)
        self.assertEqual([(r["phase"], r.get("error")) for r in self.journal()], [("attempt", None), ("error", "HTTP 401")])
        self.apply(after=15 * MIN)
        self.assertEqual(len(self.posts()), 1)

    def test_a_stop_while_it_waits(self):
        self.seen()
        with mock.patch.object(T.Client, "_send", autospec=True, side_effect=self.stop_on_post(T.Client._send)):
            with self.assertRaises(KeyboardInterrupt):
                self.run_job("--apply")
        self.assertEqual([r["phase"] for r in self.journal()], ["attempt", "unknown"])
        self.assertIn("in the last hour", self.apply(after=15 * MIN)["words"])
        self.assertEqual(self.posts(), [])

    @staticmethod
    def stop_on_post(send):
        def f(cli, method, path, data):
            if method != "GET":
                raise KeyboardInterrupt
            return send(cli, method, path, data)
        return f

    def test_not_sent_when_its_record_cannot_be_saved(self):
        self.seen()
        real = T.write_json_atomic

        def full(path, obj, **kw):
            if path.endswith(T.INDEXER_RETEST_STATE) and obj["libraries"].get("radarr", {}).get("sent"):
                raise OSError(28, "No space left on device")
            real(path, obj, **kw)
        with mock.patch.object(T, "write_json_atomic", full):
            self.assertIn("can't be saved", self.apply()["words"])
        self.assertEqual((self.posts(), self.journal()), ([], []))


class SecondLook(unittest.TestCase):
    def test_an_empty_or_odd_list_is_a_no(self):
        """the library's indexers are read again for Prowlarr's check: with none of them there is nothing it could say yes to"""
        class C:
            base = "http://prowlarr:9696/api/v1"

            def __init__(self, idx):
                self.idx = idx

            def get(self, p):
                return self.idx if p == "/indexer" else []
        pro = C([{"id": 1, "name": "A", "enable": True}])
        good = ix(1, "A (Prowlarr)", enableRss=True, fields=[{"name": "baseUrl", "value": "http://prowlarr:9696/1/"}])
        self.assertEqual(T.indexer_retest_prowlarr(C([good]), pro, START), "")
        for odd in ({}, "", None, [None], {"message": "starting"}):
            self.assertIn("own indexers couldn't be read again", T.indexer_retest_prowlarr(C(odd), pro, START), odd)
        off = dict(good, enableRss=False, enableAutomaticSearch=False, enableInteractiveSearch=False)
        for none in ([], [off]):
            self.assertIn("no indexer that is on", T.indexer_retest_prowlarr(C(none), pro, START), none)


class Held(Base):
    """every reason to send nothing: each would be a test without it (test_the_one_request)"""
    def held(self, word):
        self.seen()
        got = self.apply()
        self.assertEqual((got["state"], self.posts(), self.journal()), ("held", [], []), got)
        self.assertIn(word, got["words"])
        self.assertNotIn(KEY, self.out)

    def test_no_prowlarr(self):
        self.cfg.pop("prowlarr")
        self.held("no Prowlarr is set")

    def test_prowlarr_down(self):
        self.net.down.add("prowlarr")
        self.held("Prowlarr couldn't be read (HTTP 500)")

    def test_prowlarr_answers_nonsense(self):
        for path in ("indexer", "indexerstatus"):
            for body in (None, {}, [None], [{"indexerId": 1, "disabledTill": "soon"}]):
                with self.subTest(path=path, body=body):
                    shutil.rmtree(self.cfg["state_dir"], True)
                    self.net.extra = {f"/prowlarr/api/v1/{path}": (200, body)}
                    self.held("Prowlarr")

    def test_prowlarr_backs_one_off(self):
        end = datetime.datetime.fromtimestamp(START + DAY, datetime.timezone.utc)
        self.net.prostatus = [{"indexerId": 2, "disabledTill": f"{end:%Y-%m-%dT%H:%M:%SZ}"}]
        self.held("Prowlarr is backing off B (Prowlarr) itself")
        self.held("To have the others tested meanwhile, turn B (Prowlarr) off in Prowlarr")         # 1.3.0 (F15-7)

    def test_the_way_out_it_names_is_one(self):
        """1.3.0 (F15-7): off in Prowlarr and so in the library, the others are ready for a test"""
        mine = [{"id": i, "name": f"{x} (Prowlarr)", "enableRss": True, "fields": [{"name": "baseUrl", "value": f"http://p:9696/{i}/"}]}
                for i, x in ((1, "A"), (2, "B"))]
        pro = {"/indexer": [{"id": 1, "name": "A", "enable": True}, {"id": 2, "name": "B", "enable": True}],
               "/indexerstatus": [{"indexerId": 2, "disabledTill": "2999-01-01T00:00:00Z"}]}
        lib = SimpleNamespace(get=lambda p: mine)
        prowlarr = SimpleNamespace(get=pro.get, base="http://p:9696")
        self.assertIn("backing off B", T.indexer_retest_prowlarr(lib, prowlarr, START))
        mine[1]["enableRss"] = pro["/indexer"][1]["enable"] = False
        self.assertEqual(T.indexer_retest_prowlarr(lib, prowlarr, START), "")

    def test_prowlarrs_own_backoff_that_is_over(self):
        end = datetime.datetime.fromtimestamp(START, datetime.timezone.utc)
        self.net.prostatus = [{"indexerId": 2, "disabledTill": f"{end:%Y-%m-%dT%H:%M:%SZ}"}]
        self.seen()
        self.assertEqual(self.apply()["state"], "tested")

    def test_an_indexer_prowlarr_does_not_have(self):
        self.net.pro.pop()
        self.held("Prowlarr doesn't have B (Prowlarr)")

    def test_an_indexer_set_up_by_hand(self):
        self.net.names["radarr"].append("By hand")                              # id 3, on its own site
        self.held("Prowlarr doesn't have By hand")

    def test_an_rss_only_indexer_is_tested_too_so_it_counts(self):
        self.net.extra["/radarr/api/v3/indexer"] = (200, self.net.indexers("radarr") + [
            ix(9, "Rss only", enableRss=True, enableAutomaticSearch=False, enableInteractiveSearch=False, fields=[])])
        self.held("Prowlarr doesn't have Rss only")

    def test_an_indexer_off_in_prowlarr(self):
        self.net.pro[1]["enable"] = False
        self.held("turned off in Prowlarr")

    def test_the_cloudflare_cache_backs_off(self):
        self.cfg["cloudflare"] = {"url": self.net.url + "/cf"}
        self.net.cf["hosts"]["site.example"] = {"cooldown_minutes_left": 5}
        self.cfg["sweep"]["cloudflare_guard"] = False                           # the search's own switch doesn't lift it
        self.held("Cloudflare cache is backing off a site")

    def test_the_cloudflare_cache_unread(self):
        self.cfg["cloudflare"] = {"url": self.net.url + "/cf", "fail_closed": False}
        self.net.down.add("cf")
        self.held("Cloudflare cache couldn't be read")

    def test_the_cloudflare_cache_calm(self):
        self.cfg["cloudflare"] = {"url": self.net.url + "/cf"}
        self.seen()
        self.assertEqual(self.apply()["state"], "tested")

    def test_report_only(self):
        self.cfg["report_only"] = {"enabled": True}
        self.held("Report only is on")

    def test_an_untested_version(self):
        self.net.version["radarr"] = "99.0.0.1"
        self.held("newer than this tool was tested on")

    def test_the_library_down_or_unread(self):
        for path, word in (("system/status", "couldn't be reached"), ("indexer", "couldn't be read"),
                           ("health", "couldn't be read")):
            with self.subTest(path=path):
                shutil.rmtree(self.cfg["state_dir"], True)
                self.net.extra = {f"/radarr/api/v3/{path}": (500, {})}
                self.held(word)
                self.net.extra = {}
                self.assertIn("first time", self.apply()["words"])               # a look it couldn't take is none

    def test_one_odd_row_stops_only_its_library(self):
        self.add("sonarr", "sonarr", "tiered")
        self.cfg["instances"]["sonarr"].update({k: v for k, v in self.cfg["instances"]["radarr"].items()
                                                if k not in ("app", "url")})
        self.net.extra["/radarr/api/v3/indexer"] = (200, [{"name": "no id", "enableAutomaticSearch": True}])
        self.net.extra["/radarr/api/v3/indexerstatus"] = (200, [])
        self.seen()
        libs = self.run_job("--apply")["libraries"]
        self.assertIn("couldn't be read", libs["radarr"]["words"])
        self.assertEqual(libs["sonarr"]["state"], "tested")
        self.assertEqual([c[0] for c in self.posts()], ["sonarr"])

    def test_the_searchs_quiet_hours(self):
        self.cfg["sweep"]["quiet_hours"] = "23:00-07:00"
        with mock.patch.object(T, "in_quiet_hours", lambda spec, when=None: spec == "23:00-07:00"):
            self.held("quiet hours (23:00-07:00)")
        with mock.patch.object(T, "in_quiet_hours", lambda spec, when=None: False):
            self.assertEqual(self.apply()["state"], "tested")

    def test_the_searchs_day_used_up(self):
        self.cfg["sweep"]["max_searches_per_day"] = 2
        os.makedirs(self.cfg["state_dir"])
        with open(os.path.join(self.cfg["state_dir"], "sweep-state.json"), "w") as fh:
            json.dump({"a": START, "b": START}, fh)
        self.held("used its 2 searches")
        self.assertEqual(self.apply(after=DAY)["state"], "tested")

    def test_the_searchs_hour_used_up(self):
        self.cfg["sweep"]["max_searches_per_hour"] = 2
        os.makedirs(self.cfg["state_dir"])
        with open(os.path.join(self.cfg["state_dir"], "sweep-state.json"), "w") as fh:
            json.dump({"a": START, "b": START}, fh)
        self.held("used its 2 searches of the last hour")
        self.assertEqual(self.apply(after=60 * MIN)["state"], "tested")

    def test_the_page_s_own_searches_count_too_also_before_the_search_ever_ran(self):
        self.cfg["sweep"] = {"max_searches_per_day": 2}
        p = os.path.join(self.cfg["state_dir"], "sweep-state.json")
        if os.path.exists(p):
            os.remove(p)
        with mock.patch.object(T, "page_searches", lambda *a, **k: [START] * 2):
            self.held("used its 2 searches of the last 24 hours")
        with mock.patch.object(T, "page_searches", lambda *a, **k: "journals/actions-20260102.jsonl can't be read"):
            self.held("the searches sent from the page can't be counted")

    def test_an_indexer_of_another_prowlarr(self):
        self.net.pro[1]["name"] = "Someone else's"                              # the same number, not the same indexer
        self.held("comes from another Prowlarr")

    def test_an_indexer_renamed_in_prowlarr(self):
        self.net.pro[1]["name"] = "B two"
        self.held("has another name in Prowlarr: if it was renamed there, sync it to the app again")

    def long_or_like_a_key(self):
        secret = "0123456789abcdef" * 2
        return secret, {"radarr": ["A (Prowlarr)", f"Site {'x' * 130} apikey={secret} (Prowlarr)"]}

    def test_a_long_name_that_looks_like_a_key_matches(self):
        secret, names = self.long_or_like_a_key()
        self.net.names.update(names)
        self.net.pro[1]["name"] = names["radarr"][1][:-len(" (Prowlarr)")]
        self.net.bad["radarr"] = list(names["radarr"])
        self.seen()
        self.assertEqual(self.apply()["state"], "tested")
        self.nothing_kept(secret)

    def test_such_a_name_that_differs_is_held_and_not_kept(self):
        secret, names = self.long_or_like_a_key()
        self.net.names.update(names)
        self.net.pro[1]["name"] = names["radarr"][1][:-len(" (Prowlarr)")] + "y"     # only its end differs
        self.net.bad["radarr"] = list(names["radarr"])
        self.held("has another name in Prowlarr")
        self.nothing_kept(secret)

    def nothing_kept(self, secret):
        self.assertNotIn(secret, self.out)
        for d, _, files in os.walk(self.cfg["state_dir"]):
            for f in files:
                with open(os.path.join(d, f), errors="replace") as fh:
                    self.assertNotIn(secret, fh.read(), f)

    def test_a_gate_that_stops_it_is_no_test(self):
        """Report only turned on during the run: held, not shown as a test, and nothing is counted"""
        self.seen()
        with mock.patch.object(T, "report_only_gate", side_effect=T.Abort("BLOCKED: report only")):
            got = self.apply()
        self.assertEqual((got["state"], got["last"]), ("held", None))
        self.assertIn("not sent: BLOCKED", got["words"])
        self.assertEqual((self.posts(), self.journal(), self.rc), ([], [], 0))
        self.assertNotIn("tested again", self.out)
        self.assertEqual({k: v for k, v in self.state()["radarr"].items() if v and k not in ("first", "seen")}, {})

    def test_apply_by_hand_with_a_switch_off(self):
        self.seen()
        for spec in ({}, {"enabled": True}, {"apply": True}, {"enabled": False, "apply": True},
                     {"enabled": True, "apply": False}, {"enabled": True, "apply": "yes"}, None):
            with self.subTest(spec=spec):
                self.cfg["service"] = {"jobs": {"sweep": {"enabled": True}, "indexer-retest": spec}} \
                    if spec is not None else {}
                self.run_job("--apply")
                self.assertNotEqual(self.rc, 0)
                self.assertEqual(self.posts(), [])
        self.assertIn("REFUSED", self.out)
        self.cfg.pop("service")
        self.run_job("--apply")
        self.assertIn("REFUSED", self.out)
        self.assertEqual(self.run_job()["libraries"]["radarr"]["state"], "would")            # a report still works

    def test_the_searchs_own_guard_off(self):
        self.cfg["sweep"]["indexer_guard"] = False
        self.seen()
        rep = self.run_job("--apply")
        self.assertEqual((rep["libraries"], self.posts()), ({}, []))
        self.assertIn("sweep.indexer_guard is off", rep["off"])

    def test_the_upgrade_search_off(self):
        self.cfg["service"]["jobs"]["sweep"]["enabled"] = False
        self.seen()
        rep = self.run_job("--apply")
        self.assertEqual((rep["libraries"], self.posts()), ({}, []))
        self.assertIn("the upgrade search is off", rep["off"])


class Libraries(Base):
    def test_read_only_only_where_upgrade_search_is_ticked(self):
        self.add("ro")
        self.seen()
        self.assertEqual(list(self.run_job("--apply")["libraries"]), ["radarr"])
        self.assertEqual([c[0] for c in self.posts()], ["radarr"])
        self.cfg["sweep"]["protected_libraries"] = ["ro"]
        self.apply(after=15 * MIN)
        self.assertEqual(self.apply(after=15 * MIN, n="ro")["state"], "tested")
        self.assertEqual([c[0] for c in self.posts()], ["radarr", "ro"])

    def test_never_another_app(self):
        self.cfg["instances"]["lidarr"] = {"app": "lidarr", "url": self.net.url + "/lidarr", "api_key_env": "RT_KEY"}
        m = mock.Mock(c=self.cfg, protected=lambda n: False)
        self.assertEqual(T.indexer_retest_libraries(m), ["radarr"])

    def test_a_library_gone_from_the_config_is_forgotten(self):
        self.add("ro")
        self.cfg["sweep"]["protected_libraries"] = ["ro"]
        self.seen()
        self.run_job("--apply")
        self.assertEqual(sorted(self.state()), ["radarr", "ro"])
        del self.cfg["instances"]["ro"]
        self.cfg["sweep"] = {}
        self.run_job("--apply", after=15 * MIN)
        self.assertEqual(self.rc, 0, self.out)
        self.assertEqual(sorted(self.state()), ["radarr"])


class Limits(Base):
    def test_two_runs_at_once(self):
        self.seen()
        with T._run_lock(os.path.join(self.cfg["state_dir"], "indexer-retest.lock")):
            self.run_job("--apply")
        self.assertEqual(self.rc, 2)
        self.assertIn("another indexer-retest is running", self.out)
        self.assertEqual(self.posts(), [])

    def test_a_clock_set_back(self):
        self.seen()
        self.apply()
        self.net.bad["radarr"] = ["A (Prowlarr)"]
        self.t -= 30 * DAY
        self.assertNotEqual(self.apply()["state"], "tested")                    # nothing sooner
        self.assertNotEqual(self.apply(after=50 * MIN)["state"], "tested")
        self.assertEqual(self.apply(after=11 * MIN)["state"], "tested")         # and not held for a month
        r = {"rest": START + 90 * DAY}
        T.indexer_retest_clock(r, START)
        self.assertEqual(r["rest"], START + DAY)

    def test_a_damaged_record_is_a_day_of_rest(self):
        good = {"libraries": {"radarr": {"sent": START}}}
        for bad in ("{", "[]", '{"libraries": []}', '{"libraries": {"radarr": {"sent": "x"}}}',
                    '{"libraries": {"radarr": {"fails": "3"}}}', '{"libraries": {"radarr": {"sent": -5}}}'):
            with self.subTest(bad=bad):
                shutil.rmtree(self.cfg["state_dir"], True)
                self.net.bad["radarr"] = ["A (Prowlarr)"]
                self.net.calls.clear()
                self.seen()
                with open(self.spath(), "w") as fh:
                    fh.write(bad)
                self.apply()
                self.assertIn("damaged", self.apply(after=15 * MIN)["words"])
                self.assertEqual(self.posts(), [])
                self.apply(after=23 * HOUR)
                self.assertEqual(self.posts(), [])
                self.assertEqual(self.apply(after=HOUR)["state"], "tested")
        self.assertEqual(T.indexer_retest_state(self.missing(good), START), (good["libraries"], ""))

    def test_a_lost_record_is_a_day_of_rest(self):
        self.net.after["radarr"] = ["A (Prowlarr)"]
        for left in ("journal", "report"):
            with self.subTest(left=left):
                shutil.rmtree(self.cfg["state_dir"], True)
                self.net.calls.clear()
                self.net.bad["radarr"] = ["A (Prowlarr)"]
                self.seen()
                self.assertEqual(self.apply()["state"], "tested")
                os.remove(self.spath())
                if left == "journal":
                    os.remove(os.path.join(self.cfg["state_dir"], T.INDEXER_RETEST_REPORT))
                else:
                    shutil.rmtree(os.path.join(self.cfg["state_dir"], "journals"))
                self.apply(after=HOUR)
                self.assertIn("is gone", self.out)
                self.assertIn("lost", self.apply(after=22 * HOUR)["words"])
                self.assertEqual(len(self.posts()), 1)
                self.assertEqual(self.apply(after=2 * HOUR)["state"], "tested")

    def test_only_its_own_tests_of_the_last_day_mean_a_lost_record(self):
        d = os.path.join(self.tmp, "s", "journals")
        os.makedirs(d)

        def traces(**row):
            at = datetime.datetime.fromtimestamp(START) - datetime.timedelta(hours=row.pop("ago"))
            path = os.path.join(d, f"actions-{at:%Y%m%d}.jsonl")
            with open(path, "w") as fh:
                fh.write(json.dumps(dict({"at": at.isoformat(), "path": "/indexer/testall", "retest": {}}, **row)) + "\n")
            got = T.indexer_retest_traces(os.path.dirname(d), START)
            os.remove(path)
            return got
        self.assertTrue(traces(ago=1))
        self.assertTrue(traces(ago=23))
        self.assertFalse(traces(ago=25))
        self.assertFalse(traces(ago=1, path="/command"))
        with open(os.path.join(d, "actions-20991231.jsonl"), "w") as fh:        # the page's own Retest button: no "retest"
            fh.write('{"at": "2099-12-31T00:00:00", "path": "/indexer/testall"}\n')
        self.assertFalse(T.indexer_retest_traces(os.path.dirname(d), START))
        with mock.patch.object(T, "read_journal_rows", lambda p: None):
            self.assertTrue(T.indexer_retest_traces(os.path.dirname(d), START))              # can't tell: rest

    def test_the_rest_is_saved_before_anything_else(self):
        for bad in ("{", None):
            with self.subTest(bad=bad):
                shutil.rmtree(self.cfg["state_dir"], True)
                self.net.calls.clear()
                self.net.bad["radarr"], self.net.after["radarr"] = [["A (Prowlarr)"]] * 2
                self.seen()
                self.apply()
                if bad:
                    with open(self.spath(), "w") as fh:
                        fh.write(bad)
                else:
                    os.remove(self.spath())
                self.t += HOUR
                with mock.patch.object(T, "connect", side_effect=KeyboardInterrupt):
                    with self.assertRaises(KeyboardInterrupt):
                        self.run_job("--apply")
                self.assertGreater(self.state()["*"]["rest"], self.t + 23 * HOUR)
                shutil.rmtree(os.path.join(self.cfg["state_dir"], "journals"))
                os.remove(os.path.join(self.cfg["state_dir"], T.INDEXER_RETEST_REPORT))
                for _ in range(3):
                    self.apply(after=11 * MIN)
                self.assertEqual(len(self.posts()), 1)

    def missing(self, obj):
        p = os.path.join(self.tmp, "ok.json")
        with open(p, "w") as fh:
            json.dump(obj, fh)
        return p


class Gate(Base):
    def client(self, n="radarr", bind=True):
        path = os.path.join(self.tmp, "instances.json")
        with open(path, "w") as fh:
            json.dump(self.cfg, fh)
        m = T.Model(config_path=path)
        with contextlib.redirect_stdout(io.StringIO()):
            cli = T.connect(m)[n][0]
        if bind:
            T.bind_indexer_retest(m, cli)
        return m, cli

    def blocked(self, cli, method, path, body=None):
        with self.assertRaises(T.Abort) as e:
            cli._req(method, path, body)
        self.assertIn("BLOCKED", str(e.exception))
        self.assertEqual(self.posts(), [])

    def test_nothing_but_the_one_request(self):
        for call in (("POST", "/indexer/testall", {}), ("POST", "/indexer/testall", []), ("PUT", "/indexer/testall"),
                     ("DELETE", "/indexer/testall"), ("POST", "/indexer/testall/"), ("POST", "/indexer/testall\n"),
                     ("POST", "/indexer/testall?x=1"), ("POST", "/indexer/test"), ("POST", "/downloadclient/testall"),
                     ("POST", "/command", {"name": "MoviesSearch", "movieIds": [1]}), ("DELETE", "/indexer/1")):
            with self.subTest(call=call):
                self.blocked(self.client()[1], *call)

    def test_once(self):
        _, cli = self.client()
        cli.post("/indexer/testall", None)
        self.net.calls.clear()
        self.blocked(cli, "POST", "/indexer/testall")
        self.blocked(cli, "POST", "/command", {"name": "MoviesSearch", "movieIds": [1]})

    def test_never_without_the_job(self):
        self.add("ro")
        for n in ("radarr", "ro"):
            self.blocked(self.client(n, bind=False)[1], "POST", "/indexer/testall")
        self.assertFalse(T.managed_write_ok("radarr", "POST", "/indexer/testall", None))

    def test_only_the_library_it_was_bound_for(self):
        _, cli = self.client()
        cli.indexer_retest = {"library": "sonarr", "read_only_ticked": False}
        self.blocked(cli, "POST", "/indexer/testall")
        for app in ("prowlarr", "lidarr", "readarr", "whisparr"):
            _, cli = self.client()
            cli.app = app
            self.blocked(cli, "POST", "/indexer/testall")

    def test_a_read_only_library_not_ticked(self):
        self.add("ro")
        m, cli = self.client("ro", bind=False)
        with self.assertRaises(T.Abort):
            T.bind_indexer_retest(m, cli)
        cli.indexer_retest = {"library": "ro", "read_only_ticked": False}
        self.blocked(cli, "POST", "/indexer/testall")
        self.cfg["sweep"]["protected_libraries"] = ["ro"]
        _, cli = self.client("ro")
        cli.post("/indexer/testall", None)
        self.assertEqual(len(self.posts()), 1)

    def test_the_other_gates_still_hold(self):
        _, cli = self.client()
        cli.write_block = "Radarr 99 is newer"
        self.blocked(cli, "POST", "/indexer/testall")
        _, cli = self.client()
        with mock.patch.dict(T.REPORT_ONLY, {"on": True}):
            self.blocked(cli, "POST", "/indexer/testall")
        _, cli = self.client()
        cli.safe_actions = True                             # a page button's client never takes this job's way
        self.blocked(cli, "POST", "/indexer/testall")


JOB = "indexer-retest"
REP = {"at": "2026-12-26T14:20:00", "mode": "apply", "off": "", "libraries": {"radarr": {
    "state": "wait", "words": "tested in the last hour: no test before 15:05", "off": ["A <b>"], "all": 2,
    "last": {"at": "2026-12-26T14:05:00", "outcome": "ok", "passed": 3, "failing": ["A <b>"],
             "words": "3 passed, 1 still failing"}}}}


class Service(CH.Base):
    """the job in the service: off, a report until its own tick, on the red confirm, never by hand"""
    def setUp(self):
        super().setUp()
        self.argv, run = [], self.runner.run

        def record(name, args, log, should_abort=lambda: False):
            self.argv.append((name, list(args)))
            return run(name, args, log, should_abort)
        self.runner.run = record
        self.runner.lines = {JOB: ["  radarr: calm", "INDEXER TEST: no library's search is held up by indexers.", "x"]}

    def sends(self):
        self.argv.clear()
        self.svc.run_job(JOB)
        return bool(self.argv) and "--apply" in self.argv[0][1]

    def test_off_and_report_only_by_default(self):
        self.assertEqual(S.DEFAULTS["jobs"][JOB], {"enabled": False, "apply": False, "every_hours": 0.25})
        self.assertIs(self.svc.job_spec(JOB)["enabled"], False)
        self.assertFalse(self.sends())
        with open(os.path.join(os.path.dirname(HERE), "config", "instances.example.json")) as fh:
            jobs = S.service_config(json.load(fh))["jobs"]                     # a new install: off, without a word about it
        self.assertEqual((jobs[JOB]["enabled"], jobs[JOB]["apply"]), (False, False))

    def test_a_config_without_it_works_and_leaves_it_off(self):
        jobs = S.service_config({"service": {"jobs": {"sweep": {"enabled": True}}}})["jobs"]
        self.assertEqual((jobs[JOB]["enabled"], jobs[JOB]["apply"]), (False, False))

    def test_each_check_holds_the_apply(self):
        spec = self.svc.svc["jobs"][JOB] = {"enabled": True, "every_hours": 0.25}
        self.assertIn("until you tick “test the indexers again”", self.svc.indexer_retest_apply_hold())
        self.assertFalse(self.sends())
        spec["apply"] = "yes"
        self.assertFalse(self.sends())
        spec["apply"] = True
        self.assertIsNone(self.svc.indexer_retest_apply_hold())
        self.assertTrue(self.sends())
        self.assertEqual(self.svc.jobs[JOB]["summary"], "INDEXER TEST: no library's search is held up by indexers.")
        with mock.patch.object(self.svc, "report_only_on", lambda: True):
            self.assertEqual(self.svc.indexer_retest_apply_hold(), S.REPORT_ONLY_HOLD)
            self.assertFalse(self.sends())
        for key, words in (("user_stopped", "the upgrade search is stopped"), ("blocked", "waits for the next config check")):
            with self.subTest(key), mock.patch.dict(self.svc.sweep, {key: "STOP: verify" if key == "blocked" else True}):
                self.svc.sweep["blocked_verified"] = self.svc.verified_mtime           # 1.3.0 (S2-2)
                self.assertIn(words, self.svc.indexer_retest_apply_hold())
                self.assertFalse(self.sends())
                self.svc.sweep["blocked_verified"] = self.svc.verified_mtime - 1        # a check passed since
                self.assertEqual(self.svc.indexer_retest_apply_hold() is None, key == "blocked")
        self.svc.config_error = "instances.json: Expecting value"
        self.assertIn("tests paused", self.svc.indexer_retest_apply_hold())
        self.assertFalse(self.sends())
        self.assertEqual(self.argv, [])                                         # held: it doesn't even look

    def test_safe_mode_runs_no_job(self):
        self.assertNotEqual(S.SafeModeRunner("bad config").run(JOB, [JOB, "--apply"], mock.Mock())[0], 0)

    def test_never_by_hand_a_webhook_or_script(self):
        for names in (S.RUN_NOW, S.WEBHOOK_JOBS, S.CATCH_UP_JOBS, S.JS_POSTS, S.RECHECK_SCOPED, T.FIX_ACTIONS):
            self.assertNotIn(JOB, names)
        self.assertIn(JOB, S.CONFIG_HELD_WRITERS)
        self.assertIn(JOB, S.TURN_ON_NEVER)
        self.assertFalse(S.turn_on_ok(JOB))
        self.assertFalse(S.recheck_ok_job(JOB))
        self.assertNotIn("--apply", S.JOB_ARGS[JOB])

    def cfg_(self, **spec):
        return {"service": {"jobs": {JOB: spec}}}

    def test_each_switch_is_on_the_red_confirm_once(self):
        f = {f"en_{JOB}": "on", f"apshown_{JOB}": "1"}
        keys = lambda f, c: [k for k, _ in S.schedule_turning_on(f, c)]   # noqa: E731
        self.assertEqual(keys(f, {}), [JOB])
        self.assertEqual(keys(dict(f, **{f"ap_{JOB}": "on"}), {}), [JOB, "indexer_retest_apply"])
        self.assertEqual(keys(dict(f, **{f"ap_{JOB}": "on"}), self.cfg_(enabled=True)), ["indexer_retest_apply"])
        # its tick was on already: one line, with the key whose words say that it sends
        self.assertEqual(keys(dict(f, **{f"ap_{JOB}": "on"}), self.cfg_(enabled=False, apply=True)), ["indexer_retest_apply"])
        self.assertEqual(keys({f"en_{JOB}": "on"}, self.cfg_(enabled=False, apply=True)), ["indexer_retest_apply"])
        self.assertEqual(keys(f, self.cfg_(enabled=False, apply=True)), [JOB])                 # unticked in this save
        self.assertEqual(keys({f"apshown_{JOB}": "1"}, self.cfg_(enabled=True, apply=True)), [])         # off: no confirm
        off, on = self.cfg_(enabled=False), self.cfg_(enabled=True, apply=True)
        self.assertEqual([k for k, _, _ in S.writers_turned_on(off, on)], [JOB, "indexer_retest_apply"])
        self.assertEqual([k for k, _, _ in S.writers_turned_on(self.cfg_(enabled=False, apply=True), on)],
                         ["indexer_retest_apply"])
        self.assertEqual(S.writers_turned_on(on, off), [])
        self.assertTrue(all(does for _, _, does in S.writers_turned_on(off, on)))

    def test_the_confirm_says_that_it_sends(self):
        was, on = self.cfg_(enabled=False, apply=True), self.cfg_(enabled=True, apply=True)
        f = {f"en_{JOB}": "on", f"apshown_{JOB}": "1", f"ap_{JOB}": "on"}
        for words in (S.schedule_danger_text(S.schedule_turning_on(f, was)),
                      S.rollback_danger_text("x", 1, S.writers_turned_on(was, on), [], [])):
            for part in ("Test failing indexers again", "by itself, to test all indexers", "one request at each",
                         "once an hour", "stops for 24 hours", "3 hours instead of 1"):
                self.assertIn(part, words)
            self.assertNotIn("sends nothing", words)

    def test_its_badge(self):
        self.assertEqual(S.job_write_state(JOB, self.cfg_(enabled=True))[0], False)
        self.assertEqual(S.job_write_state(JOB, self.cfg_(enabled=True, apply=True))[0], True)

    def test_the_result_on_the_pages(self):
        now = datetime.datetime(2026, 12, 26, 14, 30)
        line = "radarr: tested again at 14:05: 3 passed, 1 still failing"
        self.assertEqual(S.indexer_retest_lines(REP, now), [line])
        self.assertEqual(S.indexer_retest_lines(REP, now + datetime.timedelta(hours=9, minutes=40)),
                         [line.replace("14:05", "Dec 26, 14:05")])
        self.assertEqual(S.indexer_retest_lines(REP, now + datetime.timedelta(days=1)), [])
        ok = [{"guard": "queue", "state": "ok", "detail": "1 download"}]
        for guards, sw in ((ok, {}), (ok, {"waiting_on": "indexers", "waiting_since": "2026-12-26T14:00:00"})):
            self.assertIn(line, S.render_safety(guards, dict(sw, retest=[line])).split("</details>")[-1])
        h = S.render_scorecard(None, extra=S.render_indexer_retest(REP, now))
        self.assertIn("<section id=indexer-retest>", h)
        self.assertIn("Tested again at 14:05: 3 passed, 1 still failing", h)
        self.assertIn("Tested in the last hour: no test before 15:05", h)
        self.assertIn("Still failing: A &lt;b&gt;", h)
        self.assertNotIn("A <b>", h)

    def test_the_result_on_status(self):
        with mock.patch.object(self.svc, "report", side_effect=lambda kind, *a, **k: REP if kind == JOB else None), \
                mock.patch.object(self.svc, "clock", lambda: datetime.datetime(2026, 12, 26, 14, 30)):
            st = self.svc.status()
        self.assertIn("Indexers of radarr: tested again at 14:05: 3 passed, 1 still failing", S.render(st))
        self.assertNotIn("id=retest", S.render(dict(st, sweep=dict(st["sweep"], retest=[]))))

    def test_a_held_library_on_status(self):
        now = datetime.datetime(2026, 12, 26, 14, 30)
        rep = {"at": "2026-12-26T14:20:00", "mode": "apply", "off": "", "libraries": {
            "radarr": {"state": "held", "words": "Prowlarr is backing off <A> itself", "off": ["A"], "all": 2},
            "sonarr": {"state": "held", "words": "it couldn't be reached", "off": [], "all": 0},
            "other": {"state": "wait", "words": "tested in the last hour", "off": ["A"], "all": 2},
            "calm": {"state": "calm", "words": "x", "off": ["A"], "all": 9}}}
        with mock.patch.object(self.svc, "report", side_effect=lambda kind, *a, **k: rep if kind == JOB else None), \
                mock.patch.object(self.svc, "clock", lambda: now):
            st = self.svc.status()
        self.assertEqual(st["sweep"]["retest"], ["radarr: not tested again: Prowlarr is backing off <A> itself"])
        self.assertIn("Indexers of radarr: not tested again: Prowlarr is backing off &lt;A&gt; itself", S.render(st))
        self.assertEqual(S.indexer_retest_lines(rep, now + datetime.timedelta(days=2)), [])

    def test_odd_reports_break_no_page(self):
        for rep in (None, [], {}, {"libraries": []}, {"libraries": {"r": 1}}, {"libraries": {"r": {"last": 1}}},
                    {"libraries": {"r": {"off": 1, "all": "x", "words": 5, "last": {"at": 5, "words": [1], "failing": 1}}}}):
            S.render_indexer_retest(rep)
            self.assertEqual(S.indexer_retest_lines(rep), [])
        self.assertIn("The upgrade search is off", S.render_indexer_retest(
            {"at": REP["at"], "off": "the upgrade search is off", "libraries": {}}))

    def test_the_activity_log_and_undo_words(self):
        rows = [{"journal": "actions-20261226.jsonl", "seq": i, "at": f"2026-12-26T14:05:0{i}", "instance": "radarr",
                 "method": "POST", "path": "/indexer/testall", "phase": ph, "error": "", "what": w}
                for i, (ph, w) in enumerate((("attempt", "Indexer test: backing off: A"),
                                             ("ok", "Indexers tested again: 3 passed, 1 still failing")))]
        ev = [e for e in S.history_events(rows, [], [], []) if e["kind"] == "command"]
        self.assertEqual([(e["what"], e["result"]) for e in ev],
                         [("radarr: Indexers tested again: 3 passed, 1 still failing", "ok")])
        self.assertIn("needs no undo", S.action_undo_words("POST", "/indexer/testall"))


if __name__ == "__main__":
    unittest.main()
