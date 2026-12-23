"""1.1.2 batch G, item 3: Indexers says the apps' own indexer health (Prowlarr's errors, each Radarr's and Sonarr's
"indexers unavailable"), never "nothing to do here" beside one; Apps' Same fix groups fold their libraries with a
severity pill, problems first; Prowlarr opens on its warnings. Offline, made-up names.
Run: python3 -m unittest tests.test_r112_g_indexers_apps"""
import os, sys, unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.dirname(HERE))
import _testenv  # noqa: E402,F401
import service as S  # noqa: E402


def fleet(arr_health=(), pr_health=()):
    return {"at": "2026-12-20T09:00:00", "unreachable": [],
            "instances": {"radarr-a": {"app": "radarr", "health": list(arr_health), "findings": []}},
            "prowlarr": {"health": list(pr_health), "indexer_health": {"rows": [
                {"name": "Orbit", "enable": True, "queries": 100, "failed_queries": 0, "flags": []}]}}}


class IndexersLead(unittest.TestCase):
    def test_clean_says_nothing_to_do(self):
        h = S.indexers_lead({}, fleet())
        self.assertIn("nothing to do here", h)
        self.assertEqual(S.indexer_health_lines(fleet()), [])

    def test_arr_and_prowlarr_health_are_said_with_their_library(self):
        f = fleet(arr_health=[{"type": "warning", "source": "IndexerStatusCheck",
                               "message": "Indexers unavailable due to failures: Orbit"}],
                  pr_health=[{"type": "error", "source": "IndexerProxyStatusCheck",
                              "message": "Indexer proxies unavailable due to failures: cf"}])
        lines = S.indexer_health_lines(f)
        self.assertEqual([x[0] for x in lines], ["Prowlarr", "radarr-a"])           # errors first
        h = S.indexers_lead({}, f)
        self.assertIn("2 indexer health messages", h)
        self.assertIn("<b class=warn>radarr-a</b>: Indexers unavailable due to failures: Orbit.", h)
        self.assertIn("<b class=bad>Prowlarr</b>", h)
        self.assertIn("id=ix-health", h)
        self.assertNotIn("nothing to do here", h)

    def test_notes_and_other_checks_are_not_indexer_health(self):
        f = fleet(arr_health=[{"type": "warning", "source": "DownloadClientCheck", "message": "x"}])
        self.assertEqual(S.indexer_health_lines(f), [])

    def test_status_prowlarr_row_points_at_indexers(self):
        st = {"jobs": {}, "to_fix": {}, "problems": [], "sweep": {}, "strip": {},
              "fleet": {"rows": [], "unreachable": [], "connect_errors": {}, "clients_down": [],
                        "prowlarr": {"health_errors": ["IndexerProxyStatusCheck"]}, "cloudflare": None}}
        broken = "".join(S.status_lists(st)[0])
        self.assertIn("href='/indexers#ix-health'", broken)


class AppsBulk(unittest.TestCase):
    def test_groups_fold_their_libraries_with_a_pill_problems_first(self):
        libs = [{"lib": n, "ro": False, "acts": [], "checks": []} for n in ("a", "b", "c")]
        groups = [{"kind": "mm-propers", "do": "mm-propers", "label": "Do not Prefer", "libs": libs, "fp": "x",
                   "sev": "info"},
                  {"kind": "arr-retest", "do": "arr-retest", "label": "Retest", "libs": libs[:2], "fp": "y",
                   "sev": "warning"}]
        h = S.apps_bulk_box(groups)
        self.assertLess(h.index("Indexers failing"), h.index("Propers and Repacks"))
        self.assertIn("<details class=bulklibs><summary>3 libraries</summary>", h)
        self.assertIn("<span class='pill p-warn'>warning</span>", h)
        self.assertIn("href='/indexers#ix-health'", h)
        self.assertIn("Apply to 3 libraries…", h)

    def test_look_words_link_a_covered_check_to_its_group(self):
        rows = [{"sev": "warning", "check": "propers", "key": "propers"}]
        h = S.apps_look_words(rows, "#i-a", {"propers": "bulk-mm-propers"})
        # live review 2026-12-21 (system-6): the finding's short title first, as every other row, then the links
        first = S.check_words("propers")
        self.assertEqual(h, f"{first} <a class=nw href='#bulk-mm-propers'>same fix ↑</a>"
                            "<span class=dsep> · </span><a class=nw href='#i-a'>details ↓</a>")
        self.assertEqual(S.apps_look_words(rows, "", {"propers": "bulk-mm-propers"}),
                         f"{first} <a class=nw href='#bulk-mm-propers'>same fix ↑</a>")


if __name__ == "__main__":
    unittest.main()
