"""The small fail-closed branches of the write gates: when the gate can't read what it needs to decide, it refuses
and nothing is sent. Offline. Run: python3 -m unittest discover -s tests -v"""
import io
import json
import os
import shutil
import sys
import tempfile
import threading
import unittest
import urllib.error
from types import SimpleNamespace
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.dirname(HERE))
import _testenv  # noqa: E402,F401  each test starts clean (tests/_testenv.py)
import arrtool as T  # noqa: E402
import service as S  # noqa: E402
import test_safe_commands as SC  # noqa: E402


def arr(app="radarr", fail=()):
    """a protected client whose GETs of the paths in fail raise, and that records every send"""
    c = SC.client(app)

    def send(m, p, d):
        c.sent.append((m, p, json.loads(d) if d else None))
        if m == "GET" and any(p.startswith(x) for x in fail):
            raise RuntimeError(f"GET {p}: HTTP 500")
        return {}
    c._send = send
    return c


def writes(c):
    return [x for x in c.sent if x[0] != "GET"]


class ClientGates(unittest.TestCase):
    def test_queue_remove_from_the_client_refused_when_the_record_cant_be_read(self):
        c = arr(fail=("/queue",))
        path = "/queue/7?removeFromClient=true&blocklist=false&skipRedownload=false&changeCategory=false"
        c.queue_remove = path
        with self.assertRaises(T.Abort):
            c.delete(path)
        self.assertEqual(writes(c), [])

    def test_monitor_refused_when_the_title_cant_be_read(self):
        c = arr(fail=("/movie/5",))
        c.monitor_target = "/movie/5"
        with self.assertRaises(T.Abort):
            c.put("/movie/5", {"id": 5, "monitored": False})
        self.assertEqual(writes(c), [])

    def test_category_move_refused_unless_the_bound_path_has_the_fixed_shape(self):
        c = arr()
        odd = "/queue/7?removeFromClient=false&blocklist=false&skipRedownload=true&changeCategory=true"
        c.queue_move_category = odd
        with self.assertRaises(T.Abort):
            c.delete(odd)
        self.assertEqual(writes(c), [])

    def test_a_fix_write_needs_safe_actions(self):
        c = SC.client(safe=False)
        c.fix_writes = ({"method": "POST", "path": "/indexer/test", "kind": "post", "body": {}},)
        self.assertFalse(c._fix_write("POST", "/indexer/test", {}))
        with self.assertRaises(T.Abort):
            c.post("/indexer/test", {})
        self.assertEqual(c.sent, [])


class OwnRefusals(unittest.TestCase):
    def test_repair_quality_write_checks_the_library_itself(self):
        c = arr()
        lines = []
        with mock.patch.object(T, "quality_repair_writable", lambda m, n: (False, "a protected library")):
            done = T.repair_quality_write(SimpleNamespace(c={}), "radarr", c, "radarr",
                                          [{"file": 12, "item": 2, "to": "Bluray-1080p", "name": "x"}],
                                          None, lines.append)
        self.assertEqual(done, 0)
        self.assertEqual(c.sent, [])
        self.assertIn("a protected library", lines[0])

    def test_an_apps_fix_on_a_library_that_is_not_radarr_or_sonarr(self):
        m = SimpleNamespace(inst=lambda n: {"app": "lidarr", "mode": "tiered"})
        args = SimpleNamespace(do="mm-propers", instance="music", preview=True, target=None)
        with mock.patch.object(T, "connect", lambda *a, **k: self.fail("connected")):
            with self.assertRaisesRegex(T.Abort, "only read in this tool"):
                T.act_fix(m, args, None, lambda **r: None)


class SeerrJournal(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.tmp, True)
        os.environ["CLEANTREE_SEERR_KEY"] = "seerr-key-for-tests-1"          # put back by _testenv
        self.conf = {"url": "http://seerr.invalid", "api_key_env": "CLEANTREE_SEERR_KEY"}
        self.j = T.Journal(os.path.join(self.tmp, "j.jsonl"))

    def phases(self):
        with open(self.j.path) as fh:
            return [json.loads(x)["phase"] for x in fh]

    def send(self, exc):
        def opener(req, timeout=None):
            raise exc
        with mock.patch.object(T._SIDE_OPENER, "open", opener):
            return T.seerr_write(self.conf, self.j, "DELETE", "/api/v1/request/4")

    def test_a_refusal_is_an_error_and_raises(self):
        with self.assertRaisesRegex(RuntimeError, "HTTP 500"):
            self.send(urllib.error.HTTPError("http://seerr.invalid", 500, "x", {}, io.BytesIO(b"")))
        self.assertEqual(self.phases(), ["attempt", "error"])

    def test_no_answer_is_unknown(self):
        with self.assertRaisesRegex(RuntimeError, "no answer"):
            self.send(urllib.error.URLError("down"))
        self.assertEqual(self.phases(), ["attempt", "unknown"])

    def test_a_404_is_for_the_caller_to_check(self):
        self.assertEqual(self.send(urllib.error.HTTPError("http://seerr.invalid", 404, "x", {}, io.BytesIO(b""))),
                         "404")
        self.assertEqual(self.phases(), ["attempt", "error"])


class PageWriteBusy(unittest.TestCase):
    def test_an_apply_running_or_queued_holds_a_page_write(self):
        busy = S.Service.page_write_busy
        self.assertIsNone(busy(SimpleNamespace(queue=[], running=None)))
        self.assertIn("Apply is running", busy(SimpleNamespace(queue=[], running="apply")))
        self.assertIn("Run plan is running", busy(SimpleNamespace(queue=[], running="plan")))
        self.assertIn("Apply is running", busy(SimpleNamespace(queue=["apply"], running=None)))
        self.assertIn("already waiting", busy(SimpleNamespace(queue=["page-write"], running=None)))

    def test_queue_page_write_refuses_and_queues_nothing(self):
        svc = SimpleNamespace(lock=threading.Lock(), queue=[], pw_req=None,
                              page_write_refusal=lambda kind, meta: "apply is running: wait for it to finish")
        with self.assertRaisesRegex(ValueError, "apply is running"):
            S.Service.queue_page_write(svc, "restore", ["restore"], {}, "owner")
        self.assertEqual((svc.queue, svc.pw_req), ([], None))


if __name__ == "__main__":
    unittest.main()
