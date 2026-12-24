"""A cut-short or garbled HTTP answer (http.client.IncompleteRead, BadStatusLine) is not an OSError, so it used to
escape every "no answer" handler. It must be treated as no answer: a GET retries, a write is journaled "unknown" and
reaches the caller as a ConnectionError, and the side clients turn it into their own errors. Offline.
Run: python3 -m unittest discover -s tests -v"""
import http.client, json, os, shutil, sys, tempfile, unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import _testenv  # noqa: E402,F401  each test starts clean (tests/_testenv.py)
import arrtool as T  # noqa: E402
import cfcache as CF  # noqa: E402
import test_dl_clients as DL  # noqa: E402


class _Resp:
    def __init__(self, body):
        self.body = body

    def read(self, *a):
        if isinstance(self.body, Exception):
            raise self.body
        return self.body

    def geturl(self):
        return "http://arr/api/v3/x"

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False


def opener(*answers):
    seq = list(answers)

    def open_(req, timeout=None):
        a = seq.pop(0)
        if isinstance(a, BaseException) and not isinstance(a, http.client.IncompleteRead):
            raise a
        return _Resp(a)
    return open_


class ArrClient(unittest.TestCase):
    def client(self, journal=None):
        c = T.Client("http://arr/api/v3", "k" * 32, "radarr", "radarr", False, journal, retry_waits=[0, 0])
        c._sleep = lambda s: None
        return c

    def test_a_get_retries_after_a_cut_short_answer(self):
        with mock.patch.object(T._OPENER, "open", opener(http.client.IncompleteRead(b"{"), b'{"ok": 1}')):
            self.assertEqual(self.client().get("/system/status"), {"ok": 1})
        with mock.patch.object(T._OPENER, "open", opener(http.client.BadStatusLine("x"), b"[]")):
            self.assertEqual(self.client().get("/queue"), [])

    def test_a_get_that_never_answers_whole_is_a_connection_error(self):
        bad = [http.client.IncompleteRead(b"")] * 3
        with mock.patch.object(T._OPENER, "open", opener(*bad)), self.assertRaises(ConnectionError):
            self.client().get("/queue")

    def test_a_write_is_journaled_unknown_and_not_retried(self):
        d = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, d, True)
        j = T.Journal(os.path.join(d, "j.jsonl"))
        sent = opener(http.client.IncompleteRead(b""), b"{}")
        with mock.patch.object(T._OPENER, "open", sent), self.assertRaises(ConnectionError) as e:
            self.client(j).put("/config/naming/1", {"id": 1, "renameMovies": True})
        self.assertIsInstance(e.exception, OSError)            # every "no answer" handler catches it
        with open(j.path) as fh:
            phases = [json.loads(x)["phase"] for x in fh]
        self.assertEqual(phases, ["attempt", "unknown"])


class SideClients(unittest.TestCase):
    def test_qbit_cut_short_is_a_qbit_error(self):
        def handler(req):
            raise http.client.IncompleteRead(b"[")
        qb = T.QbitClient("http://qb:8080", api_key="k" * 20, opener=DL.FakeOpener(handler))
        with self.assertRaises(T.QbitError):
            qb.get("torrents/info")

    def test_cfcache_solver_cut_short_is_unreachable(self):
        cfg = mock.Mock(solver_url="http://solver:8191")
        with mock.patch.object(CF.urllib.request, "urlopen", side_effect=http.client.BadStatusLine("garbage")), \
                self.assertRaises(CF.SolverUnreachable):
            CF.call_solver(cfg, {}, 5)


if __name__ == "__main__":
    unittest.main()
