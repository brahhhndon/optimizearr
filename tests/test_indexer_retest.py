"""indexer-retest (1.2.2): the scheduled test of a library's indexers when their failures hold the upgrade search. One
test per row of its entry in docs/write-gates.md, and one per reason to send nothing. Offline.
Run: python3 -m unittest discover -s tests -v"""
import datetime
import os
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.dirname(HERE))
import _testenv  # noqa: E402,F401  each test starts clean (tests/_testenv.py)
import arrtool as T  # noqa: E402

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


if __name__ == "__main__":
    unittest.main()
