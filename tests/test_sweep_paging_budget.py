"""The sweep reads every page of Wanted, the Prowlarr budget counts only the indexers the swept arrs
search (and grab limits), the "Analyse video files" warning, and verify's empty-library message. Offline.
Run: python3 -m unittest discover -s tests -v"""
import io, json, os, sys, unittest
from contextlib import redirect_stdout
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.dirname(HERE))
import _testenv  # noqa: E402,F401  each test starts clean (tests/_testenv.py)
import arrtool as T  # noqa: E402
import service as S  # noqa: E402
from _csscheck import sentence  # noqa: E402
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


def parser_wants_titles(arr):
    """an app whose parser lists formats only for a title it has"""
    real = arr.get

    def get(path):
        res = real(path)
        return dict(res, customFormats=[]) if path.startswith("/parse?") and not arr.items else res
    arr.get = get


class VerifyEmptyLibrary(RV.Base):
    def test_says_to_add_one_title_and_still_fails(self):
        self.radarr.items = []
        parser_wants_titles(self.radarr)
        rc, out = self.run_cmd(T.cmd_verify, only=["radarr"])
        self.assertEqual(rc, 1)
        self.assertIn("no plain library title to test with (0 movie in the library)", out)
        self.assertIn("add one movie with a plain English title", out)
        self.assertIn("VERIFY FAILED", out)


class EmptyLibraryLocksOnlyItself(RV.Base):
    """G12-1 (1.1.6): a Managed library with no title in it yet is tested with a made-up one. Where the app's parser
    lists no format without a title, it locks only its own searches: the others still need a full pass, and any other
    failure locks everything"""

    def setUp(self):
        super().setUp()
        self.plain_get = self.sonarr.get
        parser_wants_titles(self.sonarr)

    def test_a_made_up_title_checks_an_empty_library_in_full(self):
        """Sonarr 4 lists the formats without a series: a full pass, nothing left out"""
        self.sonarr.get = self.plain_get
        self.sonarr.items = []
        rc, out = self.check()
        self.assertEqual(rc, 0, out)
        self.assertIn("sonarr (no series in it yet; test title, made up: Quillbramble Harrow)", out)
        self.assertTrue(out.strip().endswith("VERIFY PASSED - sweep unlocked for this exact tool/data/config."), out)
        self.assertEqual((self.verified()["instances"], "empty" in self.verified()), (["radarr", "sonarr"], False))
        # and it is a real check: one format its parser doesn't match fails it, and locks everything
        real = self.sonarr.get

        def broken(path):
            res = real(path)
            return dict(res, customFormats=[c for c in res["customFormats"] if not c["name"].startswith("LQ")]) \
                if path.startswith("/parse?") else res
        self.sonarr.get = broken
        rc, out = self.run_cmd(T.cmd_verify)
        self.assertEqual((rc, self.verified()), (1, None), out)

    def verified(self):
        p = T.state_path(self.model, "verified.json")
        if not os.path.exists(p):
            return None
        with open(p) as fh:
            return json.load(fh)

    def check(self, **kw):
        path, _, _ = self.plan()
        self.assertEqual(self.run_cmd(T.cmd_apply, planfile=path)[0], 0)
        return self.run_cmd(T.cmd_verify, **kw)

    def empty_sonarr(self):
        self.titles, self.sonarr.items = self.sonarr.items, []
        rc, out = self.check()
        self.assertEqual(rc, 0, out)
        return out

    def test_the_others_pass_and_it_is_said(self):
        out = self.empty_sonarr()
        self.assertIn("warn  sonarr: no title in it yet", out)
        self.assertIn("(empty, not searched yet: sonarr)", out.strip().splitlines()[-1])
        v = self.verified()
        self.assertEqual((v["instances"], v["empty"]), (["radarr"], ["sonarr"]))
        self.assertEqual(S.verify_empty(out.strip().splitlines()[-1]), ["sonarr"])

    def test_any_other_failure_still_locks_everything(self):
        self.empty_sonarr()
        self.sonarr.cfs[0]["name"] = "renamed by hand"                # in the empty library itself
        rc, out = self.run_cmd(T.cmd_verify)
        self.assertEqual((rc, self.verified()), (1, None), out)
        self.assertIn("VERIFY FAILED", out)

    def test_a_failure_in_the_library_with_titles_locks_everything(self):
        self.empty_sonarr()
        self.radarr.cfs[0]["name"] = "renamed by hand"
        rc, out = self.run_cmd(T.cmd_verify)
        self.assertEqual((rc, self.verified()), (1, None), out)

    def test_titles_none_of_which_is_plain_is_not_empty(self):
        for it in self.sonarr.items:
            it["title"] = "9-1-1"
        rc, out = self.check()
        self.assertEqual((rc, self.verified()), (1, None), out)
        self.assertIn("1 inconclusive", out)
        said = S.verify_reason(out.splitlines(), out.strip().splitlines()[-1])     # 1.2.3: never "a test release"
        self.assertEqual(said, "sonarr: no series has a plain title to test with")

    def test_every_library_empty_passes_nothing(self):
        self.radarr.items = self.sonarr.items = []
        parser_wants_titles(self.radarr)
        rc, out = self.check()
        self.assertEqual((rc, self.verified()), (1, None), out)
        self.assertIn("2 inconclusive", out)

    def test_the_search_leaves_only_that_library_out(self):
        self.empty_sonarr()
        self.sonarr.items = self.titles                               # titles came in after the check
        self.model.c["sweep"].update(indexer_guard=False)
        asked = []

        def search(model, cli, app, r, near):
            asked.append(r["instance"])
            return "searched", False, True
        rows = [{"instance": n, "app": n, "id": i, "season": "" if n == "radarr" else 1, "lane": "missing", "title": "T",
                 "reason": "", "skip": ""} for i, n in enumerate(("sonarr", "radarr"), 1)]
        # the gate itself, not the guards' own reads
        with mock.patch.object(T, "sweep_plan", lambda *a, **k: {"missing": [dict(r) for r in rows]}), \
                mock.patch.object(T, "search_target", search), mock.patch.object(T, "sweep_guards", lambda *a: None), \
                mock.patch.object(T, "files_changed", lambda *a: ""), mock.patch.object(T, "desired_hash", lambda m: "x"):
            v = self.verified()
            v["desired_hash"] = "x"
            T.write_json_atomic(T.state_path(self.model, "verified.json"), v)
            rc, out = self.run_cmd(T.cmd_sweep, apply=True, batch=5, pause=None, max_batches=1)
            self.assertEqual((rc, asked), (0, ["radarr"]), out)
            self.assertIn("not searched yet: sonarr", out)
            v["empty"] = []                                           # not covered for another reason: refused whole
            T.write_json_atomic(T.state_path(self.model, "verified.json"), v)
            with self.assertRaisesRegex(T.Abort, "verify did not cover sonarr"):
                self.run_cmd(T.cmd_sweep, apply=True, batch=5, pause=None, max_batches=1)

    def test_the_page_says_it_in_amber(self):
        line = "VERIFY PASSED - sweep unlocked for this exact tool/data/config. (empty, not searched yet: tv, kids)"
        self.assertIn("tv, kids are empty, so not checked and not searched yet", S.summary_text(line))
        kind, pill = S.job_pill("verify", {"rc": 0, "summary": line})
        self.assertEqual(kind, "ok")
        self.assertIn("p-warn", pill)
        self.assertIn("2 empty libraries", pill)
        tiles = "".join(S.status_tiles({"jobs": {"verify": {"rc": 0, "summary": line}}, "strip": {"verify_age_h": 1}}))
        self.assertIn("not checked (empty): tv, kids", tiles)
        # R4-5: its link opens the list that shows the row, and the tally says it too
        self.assertIn("/system/tasks?show=all#job-verify", tiles)
        on = [(9, 0, "verify", {"rc": 0, "summary": line}, kind, pill), (9, 1, "audit", {"rc": 0}, "ok", "")]
        self.assertEqual([sentence(x) for x in S.tasks_tally_lines(on, {"ok": 2})], ["2 OK (Config check: 2 empty libraries not checked)"])
        self.assertEqual(S.verify_empty("VERIFY PASSED - sweep unlocked for this exact tool/data/config."), [])


if __name__ == "__main__":
    unittest.main()
