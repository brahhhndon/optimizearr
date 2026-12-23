"""1.1.0 PR 8, the power features: what the server adds for them. The jump-to box's read (GET /ui/api/find: login,
read only, its shape), the marks the page script reads (Organize's data-score / data-move / data-cut, the sparks'
data-vals, the long lists' data-oa=virt, Ranks' hidden What if preview) and that every page still carries no script
of its own and works the same without it. The script itself: dev/js/test/power-calc.test.mjs.
Run: python3 -m unittest tests.test_power_features -v"""
import json
import os
import re
import sys
import types
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)
sys.path.insert(0, ROOT)
import _testenv  # noqa: E402,F401  each test starts clean (tests/_testenv.py)
import service as S  # noqa: E402
import test_viewer_rollback as OX  # noqa: E402
from _scripts import assert_scripts_ok  # noqa: E402

LIBS = {"radarr": {"app": "radarr", "mode": "tiered"}, "sonarr": {"app": "sonarr", "mode": "tiered"}}


def fake_svc(hits=(), total=None, apps=("radarr", "sonarr")):
    seen = []

    def find_titles(q, limit=None):
        seen.append((q, limit))
        return list(hits)[:limit], len(hits) if total is None else total
    return types.SimpleNamespace(find_titles=find_titles, libs=lambda: LIBS, seen=seen,
                                 cfg={"instances": {a: {"app": a} for a in apps}})


# ---------------------------------------------------------------- GET /ui/api/find, the function
class FindApi(unittest.TestCase):
    def test_titles(self):
        svc = fake_svc([{"lib": "radarr", "item": 12, "title": "Quiet Orchard", "year": 2020},
                        {"lib": "gone", "item": 3, "title": "Elsewhere", "year": None},
                        {"lib": "sonarr", "item": True, "title": "Bad id", "year": True}], total=40)
        r = S.find_api(svc, "  quiet  ")
        self.assertEqual(r["q"], "quiet")
        self.assertIsNone(r["release"])
        self.assertEqual(r["total"], 40)
        self.assertEqual(svc.seen, [("quiet", S.FIND_API_MAX)])
        self.assertEqual(r["titles"][0], {"title": "Quiet Orchard", "year": 2020, "lib": "radarr",
                                          "href": "/title?lib=radarr&id=12"})
        # a library not in the config, or no arr id: Find for the words, never a made-up title link
        self.assertEqual(r["titles"][1]["href"], "/find?q=quiet")
        self.assertEqual(r["titles"][2]["href"], "/find?q=quiet")
        self.assertIsNone(r["titles"][2]["year"])
        for t in r["titles"]:
            self.assertEqual(set(t), {"title", "year", "lib", "href"})        # no path, no file name

    def test_a_release_name_goes_to_explain(self):
        svc = fake_svc()
        r = S.find_api(svc, "Quiet.Orchard.2020.1080p.BluRay.x265-GRP")
        self.assertEqual(r["release"], "/explain?title=Quiet.Orchard.2020.1080p.BluRay.x265-GRP&app=radarr")
        self.assertEqual(r["titles"], [])
        self.assertEqual(svc.seen, [])                                       # no title search for it
        # one app in the config: every library, as /find sends it
        r = S.find_api(fake_svc(apps=("radarr",)), "Some.Show.S01E02.1080p.WEB.x265-GRP")
        self.assertEqual(r["release"], "/explain?title=Some.Show.S01E02.1080p.WEB.x265-GRP")

    def test_too_short_or_empty(self):
        svc = fake_svc([{"lib": "radarr", "item": 1, "title": "A", "year": 2020}])
        for q in ("", " ", "a", None):
            r = S.find_api(svc, q)
            self.assertEqual((r["titles"], r["total"], r["release"]), ([], 0, None), q)
        self.assertEqual(svc.seen, [])

    def test_long_text_is_cut(self):
        svc = fake_svc()
        r = S.find_api(svc, "word " * 200)
        self.assertLessEqual(len(r["q"]), 100)
        self.assertLessEqual(len(svc.seen[0][0]), 100)


# ---------------------------------------------------------------- GET /ui/api/find, served
class FindApiServed(OX.Base):
    def test_login_read_only_and_json(self):
        self.go(token_for="all")
        ck = self.set_password()
        # no login: nothing (token_for all, as every page)
        code, body, _ = self.req("GET", S.FIND_API + "?q=quiet")
        self.assertIn(code, (401, 303))
        self.assertNotIn(b'"titles"', body)
        with unittest.mock.patch.object(S.Service, "find_titles",
                                        lambda self_, q, limit=None: ([{"lib": "radarr", "item": 7,
                                                                       "title": "Quiet Orchard", "year": 2020}], 1)):
            code, body, h = self.req("GET", S.FIND_API + "?q=quiet", ck)
        self.assertEqual(code, 200)
        self.assertEqual(h["Content-Type"], "application/json")
        self.assertEqual(h["Cache-Control"], "no-store")
        r = json.loads(body)
        self.assertEqual(r["titles"][0]["title"], "Quiet Orchard")
        self.assertEqual(set(r), {"q", "release", "titles", "total"})
        code, body, _ = self.req("GET", S.FIND_API + "?q=Quiet.Orchard.2020.1080p.BluRay.x265-GRP", ck)
        self.assertEqual(code, 200)
        self.assertTrue(json.loads(body)["release"].startswith("/explain?title=Quiet.Orchard"))
        # it is no write: a POST (from a person or from page script) gets nothing
        self.assertNotIn(S.FIND_API, S.JS_POSTS)
        js = {S.SCRIPT_HEADER: "1", "Sec-Fetch-Site": "same-origin", "Sec-Fetch-Mode": "same-origin"}
        for hd in (dict(ck, **self.origin), dict(ck, **self.origin, **js)):
            code, body, _ = self.req("POST", S.FIND_API, hd, {"q": "x"})
            self.assertNotEqual(code, 200, hd)
            self.assertNotIn(b'"titles"', body)

    def test_no_route_of_its_own(self):
        # PR 8 adds no POST for script: dropping a rank picks a Place the owner presses (PR 7 sends that press in
        # place, through CTIER_POST / LEGACY_POST, already on JS_POSTS); keys only move the focus or open a link.
        # The Ladder (1.1.2 preview) is its own module, lib/ladder-edit.mjs: its drop stages (test_ladder_editor)
        self.assertNotIn(S.FIND_API, S.JS_POSTS)
        self.assertIn(S.CTIER_POST, S.JS_POSTS)
        for n in S.JS_FILES:
            if n.startswith("lib/power-"):
                with open(os.path.join(ROOT, "ui", "js", n)) as fh:
                    self.assertNotIn("postForm", fh.read(), n)


# ---------------------------------------------------------------- the marks the script reads
class Marks(unittest.TestCase):
    def view(self):
        places = [("never", "at the cutoff: never replaced", 5600), ("above:qxr", "just above QxR", 4100),
                  ("below:qxr", "just below QxR", 3900)]
        return {"library": "radarr", "libraries": ["radarr"], "places": places, "gap": 300, "files_total": 9,
                "rows": [{"cf": "x265 Prof", "name": "Prof", "kind": "rank", "key": "prof", "score": 6000,
                          "files": 4},
                         {"cf": "Your rank: Fav", "name": "Fav", "kind": "own", "key": "fav", "score": 4000,
                          "files": 3, "files_after": 5, "groups": ["ZZTOP"], "codec": "x265"},
                         {"cf": "Legacy import", "name": "Legacy <b>", "kind": "legacy", "key": "imp",
                          "score": 3000, "files": 2, "tag": "IMP"},
                         {"cf": "Legacy fixed", "name": "Fixed", "kind": "legacy", "key": "fx", "score": 2000,
                          "files": 1, "fixed": True},
                         {"cf": "(no rank)", "name": "No rank", "kind": "none", "key": None, "score": 0,
                          "files": 0}],
                "cutoffs": [{"arr": 5600, "apply": 5600, "read": True, "differs": False, "profiles": ["HD"],
                             "files": 9, "below": 6, "below_after": 8}],
                "own": []}

    def test_organize(self):
        h = S.render_organizer(self.view())
        self.assertIn("<table class=cards data-oa=organize>", h)        # a phone card table too (cardify)
        self.assertIn("<tr id='or-prof' data-score=6000 data-files=4 data-name='Prof'>", h)   # 1.1.2: a row anchor
        self.assertIn("<tr id='or-fav' class=own data-score=4000 data-files=5 data-name='Fav' data-move=1>", h)
        self.assertIn("data-name='Legacy &lt;b&gt;' data-move=1>", h)            # escaped
        self.assertIn("<tr id='or-fx' class=own data-score=2000 data-files=1 data-name='Fixed'>", h)   # fixed: no Place
        self.assertEqual(h.count("data-move=1"), 2)
        self.assertIn("<tr class=cutrow data-cut=5600 data-below=8 data-profiles='HD'>", h)   # the staged count
        self.assertIn("<option value='above:qxr' data-score=4100>just above QxR · 4,100</option>", h)
        # every movable row keeps its own Place form: the press that stages stays the owner's
        self.assertEqual(h.count("<button class=small aria-label='Stage the place of"), 2)
        assert_scripts_ok(self, S.page("Organize ranks", h))
        # a legacy label's Place goes in place (PR 7's gate allows it on Organize), and your own rank's Place too
        # (the owner's decision 9 of 2026-12-18)
        ip = S.inplace_forms(h)
        self.assertIn(f"<form class='inline lgpick' method=post action='{S.LEGACY_POST}' data-inplace>", ip)
        self.assertIn(f"<form class='inline lgpick' method=post action='{S.CTIER_POST}' data-inplace>", ip)

    def test_spark(self):
        s = S.spark_svg([3, None, 5, True, 4.5], "mis-scored", days=["2026-12-01", "2026-12-02", "2026-12-03",
                                                                   "2026-12-04", "2026-12-05"], key="misscored")
        self.assertIn("data-series=misscored data-label='mis-scored' data-vals='3,5,4.5' "
                      "data-days='2026-12-01,2026-12-03,2026-12-05'", s)
        self.assertEqual(s.count("data-vals"), 1)
        # no key: as before, no numbers; a day that isn't a day: no days
        self.assertNotIn("data-", S.spark_svg([1, 2], "x"))
        self.assertNotIn("data-days", S.spark_svg([1, 2], "x", days=["2026-12-01", "<b>"], key="free"))
        self.assertNotIn("data-days", S.spark_svg([1, 2], "x", days=["2026-12-01"], key="free"))  # not one a value
        self.assertNotIn("data-series", S.spark_svg([1, 2], "x", key="Bad Key"))
        self.assertEqual(S.spark_svg([1], "x", key="free"), "<span class=mut>-</span>")

    def test_spark_has_one_point_a_day_at_its_date(self):
        # three audits on the 1st (the last one counts), none on the 3rd to the 10th
        s = S.spark_svg([9, 8, 7, 5, 4, 3], "x", w=102, days=["2026-12-01"] * 3 + ["2026-12-02", "2026-12-11",
                                                                              "2026-12-13"], key="misscored")
        self.assertIn("data-vals='7,5,4,3'", s)
        self.assertIn("data-days='2026-12-01,2026-12-02,2026-12-11,2026-12-13'", s)
        lines = re.findall(r"<polyline [^>]*points='([^']*)'", s)
        self.assertEqual([[float(p.split(",")[0]) for p in ln.split()] for ln in lines],
                         [[1.0, 9.3], [84.3], [101.0]])              # by date, and no line over the days without one
        self.assertIn("<title>x: 7 → 3</title>", s)
        self.assertEqual(S.spark_svg([1, 2], "x", days=["2026-12-01"] * 2), "<span class=mut>-</span>")

    def test_trends_page(self):
        libs = {"radarr": {"x265": [50, 51], "misscored": [4, 3], "cutoff_unmet": [9, 8], "free": [5e12, 4.9e12],
                           "codec": {"x265": 5, "x264": 5}, "burn": None, "files": 10, "x265_now": 51,
                           "misscored_now": 3, "cutoff_now": 8, "missing_now": 0, "free_now": 4.9e12,
                           "at": "2026-12-02T03:00:00", "first": "2026-12-01T03:00:00", "days_left": None,
                           "bytes": 1, "days": ["2026-12-01", "2026-12-02"]}}
        h = S.render_trends(libs, [])
        self.assertIn("<table class=cards data-oa=trends>", h)        # a phone card table too (cardify)
        self.assertIn("<tr id='lib-radarr' data-lib='radarr'>", h)
        for k in ("misscored", "cutoff", "free"):
            self.assertIn(f"data-series={k} ", h)
        self.assertIn("data-days='2026-12-01,2026-12-02'", h)
        assert_scripts_ok(self, h)

    def test_trends_gives_each_point_its_day(self):
        rows = [{"instance": "radarr", "at": "2026-12-01T03:00:00", "misscored": 4},
                {"instance": "radarr", "at": "2026-12-02T03:00:00", "misscored": 3}]
        with unittest.mock.patch.object(S, "load_history", lambda *a, **k: rows):
            libs, _ = S.trends("/nowhere", 90)
        self.assertEqual(libs["radarr"]["days"], ["2026-12-01", "2026-12-02"])

    def test_long_lists(self):
        hog = {"lib": "radarr", "app": "radarr", "item": 1, "file": 1, "title": "Quiet Orchard", "year": 2020,
               "size": 9e9, "hours": 2.0, "codec": "x264", "quality": "Bluray-1080p", "score": 10, "tmdb": 1,
               "path": "/media/movies/Quiet Orchard/Quiet Orchard.mkv"}
        h = S._storage_hogs({"files": {"at": "2026-12-01T00:00:00", "files": [hog]}, "libs": LIBS, "ov": {}}, {})
        self.assertIn("<table class=hogs data-oa=virt>", h)
        down = {"date": "2026-11-21T10:00:00Z", "tier": "LQ", "score": -9930, "change": "down", "old_tier": "",
                "old_score": 0, "old": "Made.Up.Real.1080p.x265-GRP.mkv"}
        rep = {"at": "2026-12-15T10:00:00", "days": 30, "instances": {"radarr": {"app": "radarr", "flagged": [
            {"title": f"Made Up {i}", "item": i, "key": f"radarr:{i}", "flags": ["score went down"], "chain": [down]}
            for i in range(1, 40)]}}}
        u = S.render_upgrades(rep, q={})
        # 1.1.2 (F4-01): Upgrades lists a few rows and links to To fix's whole list: nothing long to window
        sec = u[u.index("id=needs"):u.index("id=titles")]
        self.assertNotIn("data-oa=virt", sec)
        self.assertIn("All 39 on To fix →", sec)
        assert_scripts_ok(self, u)

    def test_whatif_preview(self):
        self.assertEqual(S.whatif_preview_html([]), "")
        h = S.whatif_preview_html(["prof", "sev", "t1", "lq"], None, "radarr", ["radarr", "sonarr"])
        self.assertTrue(h.startswith("<section class=wipv data-oa=whatif hidden>"))   # shown by script only
        self.assertIn("<form method=get action='/what-if' class=whatif>", h)
        self.assertNotIn("method=post", h.lower())
        self.assertIn("<input type=hidden name=lib value='radarr'>", h)
        # B12 (1.1.0 review): one name and button word with the What if tab, and an example answer before any ask
        self.assertIn("<h2>What if</h2>", h)
        self.assertIn("<button>Show</button>", h)
        self.assertNotIn("Preview", h)
        self.assertIn("<div class=wipo aria-live=polite>" + S.WHATIF_EXAMPLE + "</div>", h)
        # one Managed library: no library field (What if's own rule)
        self.assertNotIn("name=lib", S.whatif_preview_html(["prof"], None, "radarr", ["radarr"]))
        self.assertIn("PREVIEW-HERE", S.render_tiers(
            {"library": "radarr", "libraries": ["radarr"], "rows": [{"tier": "prof", "cf": "x265 Prof",
                                                                      "scores": {"Standard": 100}, "groups": []}],
             "variants": ["Standard"], "own": ["Standard"], "profiles": []}, preview="PREVIEW-HERE"))

    def test_script_paths_with_a_dash(self):
        b = S.js_bundle()
        for n in ("lib/power-rank.mjs", "lib/power-calc.mjs"):
            self.assertIn(n, S.JS_FILES)
            self.assertRegex(f"/ui/js/{b['hash']}/{n}", S.JS_PATH_RX)
        for bad in ("lib/-x.mjs", "lib/x-.mjs", "lib/x--y.mjs", "lib/x-Y.mjs", "power-rank.mjs/x"):
            self.assertNotRegex(f"/ui/js/{b['hash']}/{bad}", S.JS_PATH_RX)

    def test_app_imports_every_power_module(self):
        with open(os.path.join(ROOT, "ui", "js", "app.mjs")) as fh:
            app = fh.read()
        for n in S.JS_FILES:
            if n.startswith("lib/power-") and n != "lib/power-calc.mjs":
                self.assertIn(f'import "./{n}";', app)

    def test_keys_never_press(self):
        # a key moves the focus or opens a link; it never presses, ticks or sends (the scan refuses .click() and
        # .submit() too: tests/test_page_script.py)
        with open(os.path.join(ROOT, "ui", "js", "lib", "power-keys.mjs")) as fh:
            src = fh.read()
        self.assertNotRegex(src, r"\.click\s*\(|\.submit\s*\(|requestSubmit|postForm|getJSON")
        # 1.1.2 (R18-02): x ticks the row's own box (a tick sends nothing: the bar's button is still the owner's)
        src_ = re.sub(r"box\.checked = !box\.checked;[^\n]*", "", src)
        self.assertNotRegex(re.sub(r"menu\.checked = true;[^\n]*", "", src_), r"\.checked\s*=")
        self.assertIn('cur?.querySelector("input.bsel")', src)
        with open(os.path.join(ROOT, "ui", "js", "lib", "power-rank.mjs")) as fh:
            self.assertNotRegex(fh.read(), r"postForm|\.click\s*\(|\.submit\s*\(")


if __name__ == "__main__":
    unittest.main()
