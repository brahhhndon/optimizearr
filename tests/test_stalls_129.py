"""1.2.9 (132): grabs that nobody sent, per indexer, beside the Minimum Seeders of each library. Offline, made-up names.
Run: python3 -m unittest discover -s tests -v"""
import json, os, sys, unittest
from unittest import mock
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path[:0] = [ROOT, os.path.join(ROOT, "tests")]
import _testenv  # noqa: E402,F401
import arrtool as T  # noqa: E402
import service as S  # noqa: E402

KEY = "made-up-key-0123456789"


class Arr:
    def __init__(self, seeders, fail=False):
        self.fail, self.asked = fail, []
        self.ix = [{"id": 1, "name": "Alpha (Prowlarr)", "protocol": "torrent", "fields": [
                       {"name": "apiKey", "value": KEY}, {"name": "minimumSeeders", "value": seeders}]},
                   {"id": 2, "name": "News", "protocol": "usenet", "fields": [{"name": "minimumSeeders", "value": 1}]},
                   {"id": 3, "name": "Beta", "protocol": "torrent", "fields": [{"name": "minimumSeeders", "value": True}]}]

    def get(self, path):
        self.asked.append(path)
        if self.fail:
            raise OSError("refused")
        return self.ix


def row(did, result, removed=None, indexer="Alpha", inst="radarr"):
    return dict({"did": did, "instance": inst, "indexer": indexer, "result": result}, **({"removed": removed} if removed else {}))


ROWS = [row("a", "removed", "stalled"), row("b", "removed", "metadata_stuck"), row("c", "removed", "fake"),
        row("d", "pending"), row("e", "pending"), row("f", "imported"), row("d", "pending", inst="sonarr"),
        row("g", "removed", "stalled", "News")]
QUEUE = {"rows": [{"instance": "radarr", "downloadId": "D", "category": "stalled"},
                  {"instance": "radarr", "downloadId": "E", "category": "slow"},
                  {"instance": "radarr", "downloadId": "F", "category": "stalled"}, "bad"]}


class Count(unittest.TestCase):
    def count(self, queue=QUEUE, **arrs):
        self.arrs = arrs or {"radarr": Arr(1), "sonarr": Arr(5)}
        with mock.patch.object(T, "read_json_quiet", return_value=queue), \
                mock.patch.object(T, "state_path", lambda m, *a: "/none"):
            return T.indexer_stalls(None, {n: (c, "radarr", "5") for n, c in self.arrs.items()}, ROWS)

    def test_the_counts(self):
        got = self.count()
        # d waits in radarr only, e is slow, f came in all the same, c was a fake
        self.assertEqual(got["Alpha"], {"seeders": {"radarr": 1, "sonarr": 5}, "grabs": 7, "removed": 2, "now": 1})

    def test_only_torrent_indexers_and_only_their_name_and_number(self):
        got = self.count()
        self.assertEqual(set(got), {"Alpha", "Beta"})
        self.assertEqual(got["Beta"]["seeders"], {})
        self.assertNotIn(KEY, json.dumps(got))
        self.assertEqual([a.asked for a in self.arrs.values()], [["/indexer"]] * 2)

    def test_a_library_that_does_not_answer_and_no_queue_report(self):
        got = self.count(queue=None, radarr=Arr(1, fail=True), sonarr=Arr(5))
        self.assertEqual((got["Alpha"]["seeders"], got["Alpha"]["now"]), ({"sonarr": 5}, 0))


class Page(unittest.TestCase):
    def html(self, *stalls):
        return S.indexer_stalls_html([dict({"indexer": f"<Ix{i}>"}, **({"stalls": s} if s else {})) for i, s in enumerate(stalls)])

    def test_the_worst_first(self):
        h = self.html({"seeders": {"radarr": 1, "sonarr": 1}, "grabs": 10, "removed": 1, "now": 0},
                      {"seeders": {"radarr": 1, "sonarr": 5}, "grabs": 20, "removed": 4, "now": 1}, None)
        self.assertIn("<td>&lt;Ix1&gt;</td><td class=num>20</td><td class=num>5 (25%)</td><td class=num>1</td>"
                      "<td>radarr 1, sonarr 5</td>", h)
        self.assertIn("<td class=num>1 (10%)</td><td class=num>0</td><td>1</td>", h)
        self.assertLess(h.index("Ix1"), h.index("Ix0"))
        self.assertNotIn("Ix2", h)

    def test_nothing_to_show(self):
        self.assertEqual(self.html(None), "")                    # an older report, or Usenet only
        self.assertIn("found no stalled torrent", self.html({"seeders": {}, "grabs": 3, "removed": 0, "now": 0}))

    def test_it_is_on_the_indexers_page(self):
        s = {"seeders": {"radarr": 1}, "grabs": 10, "removed": 1, "now": 0}
        h = S.render_scorecard({"at": "2026-12-01T00:00:00", "days": 30, "grabs": 10, "indexers": [
            {"indexer": "Alpha", "grabs": 10, "stalls": s}]})
        self.assertIn("id=ix-stalls", h)


if __name__ == "__main__":
    unittest.main()
