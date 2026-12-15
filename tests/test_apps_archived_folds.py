"""Apps: an old copy kept for reference (archived) is never a problem, on any page; each app's findings fold on
their own, open when one is a problem."""
import os, re, sys, unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
sys.path.insert(0, HERE)
import _testenv  # noqa: E402,F401
import service as S  # noqa: E402

CFG = {"instances": {"radarr": {"app": "radarr", "mode": "tiered"},
                     "_archive-20261205_binhex-readarr": {"app": "readarr", "mode": "protect"},
                     "radarr-old": {"app": "radarr", "mode": "protect", "archived": True}}}


def rep():
    return {"at": "2026-12-13T10:00:00", "unreachable": ["radarr-old"],
            "connect_errors": {"radarr-old": "connection refused"},
            "instances": {
                "radarr": {"app": "radarr", "version": "5.28", "health": [],
                           "findings": [{"sev": "warn", "check": "allowed-hosts", "msg": "Allowed Hosts is not set"},
                                        {"sev": "info", "check": "delay-protocol", "msg": "delay profile 1"}]},
                "_archive-20261205_binhex-readarr": {
                    "app": "readarr", "read_only": True, "health": [],
                    "findings": [{"sev": "warn", "check": "unreachable",
                                  "msg": "not read: GET /system/status: HTTP 401"}]}}}


class Archived(unittest.TestCase):
    def setUp(self):
        self.r = S.current_libs_only(S.clean_report("fleet", rep()), CFG, "fleet")

    def test_archived_copies_leave_what_the_check_reports(self):
        self.assertEqual(self.r["unreachable"], [])
        self.assertNotIn("_archive-20261205_binhex-readarr", self.r["instances"])
        self.assertEqual(self.r["archived"]["radarr-old"], {"down": True, "why": "connection refused"})
        self.assertEqual(self.r["archived"]["_archive-20261205_binhex-readarr"],
                         {"down": True, "why": "not read: GET /system/status: HTTP 401"})

    def test_apps_lists_them_in_one_fold_with_stop_checking(self):
        libs = {n: {"app": c["app"], "mode": c["mode"], "archived": c.get("archived") is True}
                for n, c in CFG["instances"].items()}
        h = S.render_fleet(self.r, None, libs)
        self.assertNotIn("id=unreachable", h)
        self.assertNotIn("id='i-_archive-20261205_binhex-readarr'", h)
        fold = h[h.index("2 archived library copies"):]
        fold = fold[:fold.index("</details>")]
        self.assertIn("couldn't be read (answered with an error): GET /system/status: HTTP 401", fold)
        self.assertNotIn("not read: GET", fold)
        self.assertEqual(fold.count(">Stop checking…</button>"), 2)
        probs = S._fleet_problems(self.r, libs)
        self.assertFalse(any("archive" in t or "radarr-old" in t for _, t in probs), probs)

    def test_every_stop_checking_button_passes_its_check(self):
        # the button and the press read one list (archived_down), so they can't disagree
        libs = {n: {"app": c["app"], "mode": c["mode"], "archived": c.get("archived") is True}
                for n, c in CFG["instances"].items()}
        svc = S.Service.__new__(S.Service)
        svc.report = lambda kind: self.r
        svc.libs = lambda: libs
        h = S.render_fleet(self.r, None, libs)
        forms = re.findall(r"<form[^>]*>(?:(?!</form>).)*Stop checking…(?:(?!</form>).)*</form>", h, re.S)
        names = [re.search(r"name=['\"]?instance['\"]? value=['\"]?([^'\" >]+)", f).group(1) for f in forms]
        self.assertEqual(sorted(names), sorted(S.archived_down(self.r)))
        for n in names:
            svc.stop_checking_check(S.html.unescape(n))          # raises when the press would be refused
        with self.assertRaises(ValueError):
            svc.stop_checking_check("radarr")


    def test_each_app_folds_and_says_what_it_holds(self):
        h = S.render_fleet(self.r, None, {"radarr": {"app": "radarr", "mode": "tiered"}})
        self.assertIn("<details class=fleetlib id='i-radarr'><summary><b>radarr</b> <span class=warn>· 1 warning, "
                      "1 note</span></summary>", h)
        bad = dict(rep()["instances"]["radarr"], findings=[{"sev": "danger", "check": "x", "msg": "y"}])
        h = S.render_fleet(S.clean_report("fleet", {"at": "x", "instances": {"radarr": bad}}), None, {})
        self.assertIn("<details class=fleetlib id='i-radarr' open>", h)


if __name__ == "__main__":
    unittest.main()
