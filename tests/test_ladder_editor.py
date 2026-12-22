"""1.1.2 preview: the Ladder (/ladder), one Managed library's ranks, scores and profiles on one page, with every staged
change beside it. Its controls are the existing staging routes with back=ladder (from=ladder on the rank-place route):
they stage exactly what Organize, Preferences and Changes stage, write only the pending files, and land back on the
Ladder. The page never scores files on a load: file counts come from its own cache, filled by Count files and kept
across a staged change. Offline: the test config (made-up names).
Run: python3 -m unittest tests.test_ladder_editor -v"""
import json
import os
import re
import sys
import time
import unittest
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)
sys.path.insert(0, ROOT)
import _testenv  # noqa: E402,F401  each test starts clean (tests/_testenv.py)
import arrtool as T  # noqa: E402
import service as S  # noqa: E402
import test_changes as CH  # noqa: E402
import test_overlay_stage as OS_  # noqa: E402

HTML = {"Accept": "text/html"}
FETCH = {"Sec-Fetch-Site": "same-origin", "Sec-Fetch-Mode": "same-origin", "Sec-Fetch-Dest": "empty"}
JS = dict(FETCH, **{S.SCRIPT_HEADER: "1", "Accept": "application/json"})


def forms(h, action):
    return re.findall(r"<form\b[^>]*action='" + re.escape(action) + r"'[^>]*>.*?</form>", h, re.S)


class View(CH.Base):
    def test_one_library_on_one_page(self):
        v = S.ladder_view(self.svc, "sonarr")
        self.assertEqual(v["library"], "sonarr")
        self.assertIn("sonarr", v["libraries"])
        self.assertNotIn("radarr-4k", v["libraries"])           # Read only: no ladder of its own to change
        names = [r["cf"] for r in v["rows"]]
        self.assertTrue(names)
        scores = [r["after"] if r.get("after") is not None else r["score"] for r in v["rows"]]
        self.assertEqual(scores, sorted(scores, reverse=True))   # best first
        self.assertTrue(v["profiles"])
        self.assertTrue(all("until" in p for p in v["profiles"]))
        self.assertIsNone(v["files"])                          # no file counted until Count files
        h = S.render_ladder(v)
        self.assertIn("<title>Ladder · Optimizearr</title>", h)
        self.assertIn("<table class=lgrid data-oa=ladder>", h)
        self.assertIn("Count files", h)
        self.assertNotIn("(preview)", h)
        # the rank rows' controls: the existing staging routes, landing back on the Ladder
        rp = forms(h, S.RANK_PLACE_POST)
        self.assertTrue(rp)
        self.assertTrue(all("name='from' value='ladder'" in f for f in rp))
        sc = forms(h, "/changes/score")
        self.assertTrue(sc)
        self.assertTrue(all("name='back' value='ladder'" in f for f in sc))
        posts = set(re.findall(r"<form[^>]*method=post[^>]*action='([^']+)'", h))
        self.assertLessEqual(posts, {S.RANK_PLACE_POST, S.LEGACY_STEP_POST, S.LEGACY_POST, S.CTIER_POST,
                                     "/changes/score", S.FMTKEEP_POST, "/changes/remove",
                                     "/changes/profile"})       # 1.1.2: the profile line's score thresholds
        self.assertNotIn("<script>", h)
        self.assertNotIn(" onclick", h)
        self.assertNotIn("confirmed", h.split("<main", 1)[1].split("</main>", 1)[0])

    def test_score_from_words(self):
        c = self.live_cfg()
        c["instances"]["sonarr"]["rank_places"] = {"megusta": "top"}
        with open(self.cpath, "w") as fh:
            json.dump(c, fh)
        v = S.ladder_view(self.svc, "sonarr")
        mg = next(r for r in v["rows"] if r.get("key") == "megusta")
        self.assertEqual(mg["src"][0], "top")
        self.assertIn("placed at the top", S.render_ladder(v))

    def test_staged_changes_listed_with_unstage(self):
        self.svc.stage_rank_place("megusta", "sonarr", "place", "top")
        self.svc.stage({"kind": "score", "instance": "radarr", "key": "av1", "value": "-750"})
        v = S.ladder_view(self.svc, "sonarr")
        h = S.render_ladder(v)
        aside = h[h.index("<aside class=lstagedp"):h.index("</aside>")]
        self.assertIn("<h3>sonarr</h3>", aside)
        self.assertIn("<h3>radarr</h3>", aside)
        self.assertLess(aside.index("<h3>sonarr</h3>"), aside.index("<h3>radarr</h3>"))   # this library first
        self.assertEqual(len(forms(aside, "/changes/remove")), 2)
        self.assertIn("<form class='inline runplan' method=post action='/changes/plan'>", aside)   # 1.1.2: Run plan here
        # the staged row is marked, its new score beside the old one
        mg = next(r for r in v["rows"] if r.get("key") == "megusta")
        self.assertEqual((mg["score"], mg["after"]), (650, 5700))
        self.assertIn("<span class=lbadge title='staged changes'>1</span>", h)

    def test_escaped(self):
        v = S.ladder_view(self.svc, "sonarr")
        v = dict(v, library="<b>x</b>", libraries=["<b>x</b>", "y"], edits=[(0, "<i>z</i>", "<u>w</u>")])
        h = S.render_ladder(v)
        for bad in ("<b>x</b>", "<i>z</i>", "<u>w</u>"):
            self.assertNotIn(bad, h)

    def test_no_managed_library(self):
        h = S.render_ladder({"library": None, "libraries": [], "edits": []})
        self.assertIn("No Managed library yet", h)

    def test_sidebar(self):
        self.assertEqual(dict(S.NAV_MORE)["Ranks and profiles"][0], ("/ladder", "Ladder"))
        self.assertIsNotNone(S.ui_icon_svg(S.nav_icon("/ladder")))
        self.assertIn("Ladder", S.PAGE_INTRO)


class Files(CH.Base):
    """the page never scores files on a load: Count files fills a cache keyed by the snapshot and the config, never
    pending.json, so a staged change keeps the counts"""

    def setUp(self):
        super().setUp()
        OS_.snap(self.svc.state_dir, {"sonarr": [
            dict(OS_.SHOW, profile="1080p", size=2 * 1024 ** 3, name="Show.S01E01.1080p.WEB.x265-MeGusta.mkv"),
            dict(OS_.SHOW, season=2, profile="1080p", size=2 * 1024 ** 3, name="Show.S02E01.1080p.WEB.x265-MeGusta.mkv")]})

    def test_counted_once_and_kept_after_a_stage(self):
        # round 2 (S03-16): the counts are Organize's (one worker, one cache): files are matched once
        real = T.ladder_file_matches
        with mock.patch("arrtool.ladder_file_matches", side_effect=real) as lfs:
            S.render_ladder(S.ladder_view(self.svc, "sonarr"))
            self.assertEqual(lfs.call_count, 0)
            v = S.ladder_view(self.svc, "sonarr", count=True)
            self.assertEqual(lfs.call_count, 1)
            self.assertEqual(v["files"]["total"], 2)
            self.assertIn("2 files counted from the last library audit", S.render_ladder(v))
            self.svc.stage_rank_place("qxr", "sonarr", "up")       # 1.1.2: ▲ swaps QxR with Sartre
            v = S.ladder_view(self.svc, "sonarr")
            self.assertEqual(lfs.call_count, 1)                    # the stage kept the counts
            self.assertEqual(v["files"]["total"], 2)
            self.assertIn("<th class=num title='Files in every profile, by the rank each matches'>files</th>", S.render_ladder(v))

    def test_fast_after_a_stage(self):
        S.ladder_view(self.svc, "sonarr")
        self.svc.stage_rank_place("qxr", "sonarr", "up")
        t = time.monotonic()
        S.render_ladder(S.ladder_view(self.svc, "sonarr"))
        self.assertLess(time.monotonic() - t, 5.0)                 # a loose bound for a slow CI box; ~0.2 s here


class Score(CH.Base):
    """the score typed on the Ladder: the same score override as Changes → Score override; a rank's place comes off
    in the same step (stage_rank_own's rule), all or none"""

    def instances(self):
        with open(self.svc.pending_files()["instances.json"]) as fh:
            return json.load(fh)["instances"]["sonarr"]

    def test_a_placed_rank_takes_your_score_and_loses_its_place(self):
        self.svc.stage_rank_place("megusta", "sonarr", "place", "with:qxr")
        done, was = self.svc.stage_ladder_score("megusta", "sonarr", "3600")
        self.assertEqual(was, 3700)
        ic = self.instances()
        self.assertNotIn("megusta", ic.get("rank_places") or {})
        self.assertEqual(ic["score_overrides"]["megusta"], 3600)
        self.assertIn("set x265 MeGusta to 3600", done)
        self.assertEqual(self.runner.calls, [])

    def test_the_same_as_stage_rank_own_then_score_override(self):
        c = self.live_cfg()
        c["instances"]["sonarr"]["rank_places"] = {"megusta": "with:qxr"}
        with open(self.cpath, "w") as fh:
            json.dump(c, fh)
        self.svc.stage_ladder_score("megusta", "sonarr", "3600")
        ladder = self.svc.pending_edits()
        self.svc.discard()
        self.svc.stage_rank_own("megusta", "sonarr")
        self.svc.stage({"kind": "score", "instance": "sonarr", "key": "megusta", "value": "3600"})
        self.assertEqual(ladder, self.svc.pending_edits())

    def test_blank_clears_yours_and_refusals_stage_nothing(self):
        with self.assertRaisesRegex(ValueError, "no score of yours"):
            self.svc.stage_ladder_score("megusta", "sonarr", "")
        self.svc.stage_ladder_score("megusta", "sonarr", "900")
        with self.assertRaisesRegex(ValueError, "already scores 900"):
            self.svc.stage_ladder_score("megusta", "sonarr", "900")
        self.svc.stage_ladder_score("megusta", "sonarr", "")
        self.assertEqual(self.svc.pending_edits(), [])            # a staged score only: it comes off the list
        for bad, rx in ((("megusta", "sonarr", "12a"), "whole number"), (("megusta", "sonarr", "99999"), "whole"),
                        (("megusta", "radarr-4k", "900"), "Managed"), (("nope", "sonarr", "900"), "")):
            with self.assertRaisesRegex(ValueError, rx):
                self.svc.stage_ladder_score(*bad)
        self.assertEqual(self.svc.pending_edits(), [])


class Pages(CH.Base):
    def setUp(self):
        super().setUp()
        self.srv = S.make_server(self.svc, 0, "127.0.0.1")
        self.port = self.srv.server_address[1]
        _testenv.serve(self.srv)

    def tearDown(self):
        self.srv.shutdown()
        self.srv.server_close()
        super().tearDown()

    req = CH.Pages.req
    origin = CH.Pages.origin

    def post(self, path, body, script=False):
        return self.req("POST", path, body, dict(self.origin, **(JS if script else HTML)))

    def test_an_arrow_on_a_page_another_tab_made_old_is_refused(self):
        """1.1.3 (U5-03): one press on the old page moved the rank two places; the score it shows rides along"""
        page = self.req("GET", "/ladder?lib=radarr")[1].decode()
        m = re.search(r"name='instance' value='radarr'><input type=hidden name='key' value='prof'>"
                      r"<input type=hidden name='from' value='ladder'>.*?</form>", page, re.S).group(0)
        self.assertIn("name='shown'", m)
        shown = re.search(r"name='shown' value='(-?\d+)'", m).group(1)
        form = {"do": "down", "instance": "radarr", "key": "prof", "from": "ladder", "shown": shown}
        self.assertEqual(S.script_form_refusal(S.RANK_PLACE_POST, form), "")
        first = self.post(S.RANK_PLACE_POST, form, script=True)
        self.assertTrue(json.loads(first[1])["ok"], first[1])
        staged = self.svc.pending_edits()
        a = json.loads(self.post(S.RANK_PLACE_POST, form, script=True)[1])
        self.assertFalse(a["ok"])
        self.assertIn(f"not {int(shown):,} as the page showed", a["error"])
        self.assertEqual(self.svc.pending_edits(), staged)
        for bad in ("x", "1 ", "5200000000"):
            self.assertTrue(S.rank_place_refusal(dict(form, shown=bad)), bad)
        self.assertTrue(S.rank_place_refusal(dict(form, do="place", place="top")))      # Place names its place itself
        lab = re.search(r"action='/changes/legacy-step'.*?name='key' value='([a-z0-9_]+)'", page, re.S).group(1)
        with self.assertRaisesRegex(ValueError, "as the page showed"):
            self.svc.stage_legacy_step(lab, "radarr", "up", shown="1")

    def test_page_and_library_switch(self):
        code, body, _ = self.req("GET", "/ladder?lib=radarr")
        h = body.decode()
        self.assertEqual(code, 200)
        self.assertIn("<b>radarr</b>'s ranks, best first", h)
        self.assertIn("href='/ladder?lib=sonarr'", h)
        self.assertIn("<a class='lchip on' href='/ladder?lib=radarr' aria-current=page>", h)
        # an unknown library falls back to the first Managed one, never an error or an echo
        h = self.req("GET", "/ladder?lib=%3Cb%3E")[1].decode()
        self.assertNotIn("<b>&lt;b&gt;", h)
        self.assertIn("'s ranks, best first", h)

    def test_rank_place_from_the_ladder_stages_what_organize_stages(self):
        code, _, r = self.post(S.RANK_PLACE_POST, {"do": "place", "instance": "sonarr", "key": "megusta",
                                                   "place": "top", "from": "ladder"})
        self.assertEqual(code, 303)
        self.assertTrue(r.getheader("Location").startswith("/ladder?lib=sonarr&row=megusta&msg="), r.getheader("Location"))
        self.assertTrue(r.getheader("Location").endswith("#lr-megusta"))
        ladder = self.svc.pending_edits()
        self.svc.discard()
        code, _, r = self.post(S.RANK_PLACE_POST, {"do": "place", "instance": "sonarr", "key": "megusta",
                                                   "place": "top"})
        self.assertTrue(r.getheader("Location").startswith("/ladder?lib=sonarr"))   # 1.1.2: Organize is the Ladder
        self.assertEqual(ladder, self.svc.pending_edits())
        self.assertEqual(ladder, [{"kind": "place", "instance": "sonarr", "key": "megusta", "value": "top"}])

    def test_up_with_script_in_place(self):
        h = self.req("GET", "/ladder?lib=sonarr")[1].decode()
        up = [f for f in forms(h, S.RANK_PLACE_POST) if "name='do' value='up'" in f]
        self.assertTrue(up)
        self.assertTrue(all("data-inplace" in f for f in up))
        code, body, _ = self.post(S.RANK_PLACE_POST, {"do": "up", "instance": "sonarr", "key": "qxr",
                                                      "from": "ladder"}, script=True)
        self.assertEqual(code, 200, body)
        self.assertTrue(json.loads(body)["ok"])
        self.assertEqual(self.svc.pending_edits()[0]["kind"], "place")
        # never with a confirm word
        code, _, _ = self.post(S.RANK_PLACE_POST, {"do": "up", "instance": "sonarr", "key": "megusta",
                                                   "from": "ladder", "confirmed": "1"}, script=True)
        self.assertEqual(code, 403)

    def test_score_and_unstage_land_back_on_the_ladder(self):
        code, _, r = self.post("/changes/score", {"instance": "sonarr", "key": "megusta", "value": "900",
                                                  "back": "ladder"})
        self.assertEqual(code, 303)
        loc = r.getheader("Location")
        self.assertTrue(loc.startswith("/ladder?lib=sonarr&row=megusta&msg="), loc)   # round 2: row= (S03-15)
        self.assertIn("Staged: sonarr: set x265 MeGusta to 900", self.req("GET", loc)[1].decode())
        self.assertEqual(self.svc.pending_edits(),
                         [{"kind": "score", "instance": "sonarr", "key": "megusta", "value": 900}])
        # a refusal comes back to the Ladder too
        code, _, r = self.post("/changes/score", {"instance": "sonarr", "key": "megusta", "value": "x",
                                                  "back": "ladder"})
        self.assertTrue(r.getheader("Location").startswith("/ladder?lib=sonarr"))
        self.assertIn("error=", r.getheader("Location"))
        code, _, r = self.post("/changes/remove", {"index": "0", "back": "ladder", "lib": "sonarr"})
        self.assertEqual(code, 303)
        # 1.1.2 (R13-F9): back on the Ladder, saying what was unstaged
        self.assertTrue(r.getheader("Location").startswith("/ladder?lib=sonarr&msg="), r.getheader("Location"))
        self.assertIn("Unstaged: ", self.req("GET", r.getheader("Location"))[1].decode())
        self.assertEqual(self.svc.pending_edits(), [])
        # without back=ladder, Changes as before
        code, _, r = self.post("/changes/score", {"instance": "sonarr", "key": "megusta", "value": "900"})
        self.assertTrue(r.getheader("Location").startswith("/changes?at=staged"))

    def test_legacy_step_from_the_ladder(self):
        self.assertEqual(S.legacy_step_refusal({"do": "up", "instance": "radarr", "key": "legacy264",
                                                "back": "ladder"}), "")
        self.assertTrue(S.legacy_step_refusal({"do": "up", "instance": "radarr", "key": "legacy264",
                                               "back": "/elsewhere"}))
        code, _, r = self.post(S.LEGACY_STEP_POST, {"do": "up", "instance": "radarr", "key": "legacy264",
                                                    "back": "ladder"})
        self.assertEqual(code, 303)
        self.assertTrue(r.getheader("Location").startswith("/ladder?lib=radarr&row=legacy264&msg="))
        self.assertEqual(self.svc.pending_edits()[0]["kind"], "score")


class Script(unittest.TestCase):
    def test_rank_place_joins_js_posts_as_staging_only(self):
        self.assertIn(S.RANK_PLACE_POST, S.JS_POSTS)
        self.assertNotIn(S.RANK_PLACE_POST, S.JS_APP_WRITES)
        self.assertEqual(S.RECHECK_POSTS[S.RANK_PLACE_POST], ((), S._STAGES_ONLY))
        ok = {"do": "up", "instance": "sonarr", "key": "megusta", "from": "ladder"}
        self.assertEqual(S.script_form_refusal(S.RANK_PLACE_POST, ok), "")
        for bad in (dict(ok, do="add"), dict(ok, extra="1"), dict(ok, **{"from": "/x"})):
            self.assertTrue(S.script_form_refusal(S.RANK_PLACE_POST, bad), bad)
        with open(os.path.join(ROOT, "ui", "js", "lib", "net.mjs"), encoding="utf-8") as fh:
            self.assertIn(f'"{S.RANK_PLACE_POST}"', fh.read())

    def test_module_and_stylesheet(self):
        self.assertIn("lib/ladder-edit.mjs", S.JS_FILES)
        with open(os.path.join(ROOT, "ui", "js", "app.mjs"), encoding="utf-8") as fh:
            self.assertIn('import "./lib/ladder-edit.mjs";', fh.read())
        self.assertTrue(os.path.exists(os.path.join(ROOT, "ui", "css", "42-ladder-editor.css")))
        self.assertIn("table.lgrid", S.load_css())


if __name__ == "__main__":
    unittest.main()
