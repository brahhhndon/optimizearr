"""The sweep reads every page of Wanted, the Prowlarr budget counts only the indexers the swept arrs
search (and grab limits), the "Analyse video files" warning, and verify's empty-library message. Offline.
Run: python3 -m unittest discover -s tests -v"""
import io, os, sys, unittest
from contextlib import redirect_stdout

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.dirname(HERE))
import _testenv  # noqa: E402,F401  each test starts clean (tests/_testenv.py)
import arrtool as T  # noqa: E402
import test_adversarial as RV  # noqa: E402
from test_search_lanes import FakeProwlarr, pix  # noqa: E402

SW = {"skip_keep": True, "skip_specials": True}


class PagedWanted:
    """a /wanted endpoint that pages like the arrs do"""
    def __init__(self, recs, total=None):
        self.recs, self.total, self.calls = recs, total, []

    def get(self, path):
        self.calls.append(path)
        q = dict(x.split("=", 1) for x in path.split("?", 1)[1].split("&"))
        size, page = int(q["pageSize"]), int(q["page"])
        return {"totalRecords": len(self.recs) if self.total is None else self.total,
                "records": self.recs[(page - 1) * size:page * size]}


class WantedPaging(RV.Base):
    def test_reads_every_page(self):
        cli = PagedWanted([{"id": i} for i in range(1, 2501)])
        recs, total, cut = T.read_wanted_all(cli, "missing", "&includeMovie=true")
        self.assertEqual((len(recs), total, cut), (2500, 2500, False))
        self.assertEqual(len(cli.calls), 3)
        self.assertIn("page=3&pageSize=1000", cli.calls[-1])

    def test_ceiling_is_reported(self):
        cli = PagedWanted([{"id": i} for i in range(1, 51)])
        recs, total, cut = T.read_wanted_all(cli, "cutoff", "", page_size=10, max_pages=2)
        self.assertEqual((len(recs), total, cut), (20, 50, True))

    def test_duplicate_across_pages_kept_once(self):
        cli = PagedWanted([{"id": 1}, {"id": 2}, {"id": 2}, {"id": 3}])
        recs, _, _ = T.read_wanted_all(cli, "missing", "", page_size=2)
        self.assertEqual([r["id"] for r in recs], [1, 2, 3])

    def test_lane_sees_records_past_the_first_thousand(self):
        self.radarr.wanted_missing_records = [{"id": i, "title": "Plain Title", "isAvailable": True,
                                               "lastSearchTime": "2026-01-01T00:00:00Z"} for i in range(1, 1200)]
        self.radarr.wanted_missing_records.append({"id": 5000, "title": "Last One", "isAvailable": True,
                                                   "lastSearchTime": "2020-01-01T00:00:00Z"})
        rows = T.wanted_targets(self.model, {"radarr": self.clients["radarr"]}, dict(SW), "missing")
        self.assertEqual(len(rows), 1200)
        self.assertIn(5000, [r["id"] for r in rows])

    def test_cut_short_is_printed(self):
        orig = T.WANTED_SWEEP_PAGES
        T.WANTED_SWEEP_PAGES = 1
        try:
            self.radarr.wanted_missing_records = [{"id": i, "title": "Plain", "isAvailable": True}
                                                  for i in range(1, 1500)]
            buf = io.StringIO()
            with redirect_stdout(buf):
                rows = T.wanted_targets(self.model, {"radarr": self.clients["radarr"]}, dict(SW), "missing")
            self.assertEqual(len(rows), 1000)
            self.assertIn("only the first 1000 were read", buf.getvalue())
        finally:
            T.WANTED_SWEEP_PAGES = orig


class ArrIx:
    def __init__(self, ixs, fail=False):
        self.ixs, self.fail = ixs, fail

    def get(self, path):
        if self.fail:
            raise OSError("down")
        assert path == "/indexer"
        return self.ixs


def aix(name, url, auto=True):
    return {"name": name, "enableAutomaticSearch": auto, "fields": [{"name": "baseUrl", "value": url}]}


class BudgetScope(unittest.TestCase):
    def setUp(self):
        self.p = FakeProwlarr([pix(1, "Used", 100), pix(2, "NotSynced", 100), pix(3, "AutoOff", 100)],
                              [{"indexerId": 1, "numberOfQueries": 10}, {"indexerId": 2, "numberOfQueries": 95},
                               {"indexerId": 3, "numberOfQueries": 99}])
        self.p.base = "http://10.0.0.5:9696/api/v1"

    def clients(self, ixs, fail=False):
        return {"radarr": (ArrIx(ixs, fail), "radarr", "5")}

    def test_only_synced_automatic_indexers_hold(self):
        cl = self.clients([aix("Used (Prowlarr)", "http://prowlarr:9696/1/"),
                           aix("AutoOff (Prowlarr)", "http://prowlarr:9696/3/", auto=False),
                           aix("Direct", "https://api.example.invalid/")])
        used, why = T.prowlarr_ids_used(self.p, cl)
        self.assertEqual(used, {1})
        b = T.prowlarr_budget(self.p, 0.8, used_ids=used)
        self.assertIsNone(b["wait"])
        self.assertEqual({r["name"]: r["counts"] for r in b["indexers"]},
                         {"Used": True, "NotSynced": False, "AutoOff": False})

    def test_matched_by_port_without_the_name(self):
        used, _ = T.prowlarr_ids_used(self.p, self.clients([aix("Renamed", "http://prowlarr:9696/2/")]))
        self.assertEqual(used, {2})
        self.assertIn("NotSynced", T.prowlarr_budget(self.p, 0.8, used_ids=used)["wait"])

    def test_fails_closed_when_unknown(self):
        for cl in (self.clients([], fail=True),                                   # arr not read
                   self.clients([aix("X (Prowlarr)", "http://prowlarr:9696/api")]),  # no id in the URL
                   self.clients([aix("Direct", "https://api.example.invalid/")]),  # no Prowlarr indexer found
                   {}):
            used, why = T.prowlarr_ids_used(self.p, cl)
            self.assertIsNone(used)
            self.assertTrue(why)
            self.assertIn("AutoOff", T.prowlarr_budget(self.p, 0.8, used_ids=used)["wait"])   # every one counts

    def test_grab_limit_holds(self):
        ix = pix(1, "Grabby")
        ix["fields"].append({"name": "baseSettings.grabLimit", "value": 10})
        p = FakeProwlarr([ix], [{"indexerId": 1, "numberOfQueries": 5, "numberOfGrabs": 9}])
        b = T.prowlarr_budget(p, 0.8)
        self.assertIn("9 of its 10 grabs", b["wait"])
        self.assertEqual(b["indexers"][0]["grab_share"], 0.9)

    def test_guard_passes_clients_through(self):
        m = RV.T.Model.__new__(RV.T.Model)
        m._pcli = self.p
        orig = T.Client
        T.Client = FakeProwlarr                                   # budget_guard checks isinstance(..., Client)
        try:
            cl = self.clients([aix("Used (Prowlarr)", "http://prowlarr:9696/1/")])
            self.assertIsNone(T.budget_guard(m, {}, cl))
            self.assertIn("AutoOff", T.budget_guard(m, {}))         # no clients: every indexer counts
        finally:
            T.Client = orig


class MediaInfo(RV.Base):
    def test_fleet_warns_when_off(self):
        self.radarr.mm["enableMediaInfo"] = False
        f, s = T.lint_instance(self.model, "radarr", "radarr", self.radarr)
        mi = [x for x in f if x["check"] == "mediainfo"]
        self.assertEqual(len(mi), 1)
        self.assertEqual(mi[0]["sev"], "warn")
        self.assertIn("Analyse video files is off", mi[0]["msg"])
        self.assertIs(s["enableMediaInfo"], False)

    def test_silent_when_on_or_absent(self):
        self.radarr.mm.pop("enableMediaInfo", None)
        f, _ = T.lint_instance(self.model, "radarr", "radarr", self.radarr)
        self.assertFalse(any("Analyse video files" in str(x) for x in f))
        self.assertIsNone(T.mediainfo_off(self.radarr))
        self.radarr.mm["enableMediaInfo"] = True
        self.assertIsNone(T.mediainfo_off(self.radarr))
        self.radarr.mm["enableMediaInfo"] = False
        self.assertIn("Analyse video files", T.mediainfo_off(self.radarr))


class VerifyEmptyLibrary(RV.Base):
    def test_says_to_add_one_title_and_still_fails(self):
        self.radarr.items = []
        rc, out = self.run_cmd(T.cmd_verify, only=["radarr"])
        self.assertEqual(rc, 1)
        self.assertIn("no plain library title to test with (0 movie in the library)", out)
        self.assertIn("add one movie with a plain English title", out)
        self.assertIn("VERIFY FAILED", out)


if __name__ == "__main__":
    unittest.main()
