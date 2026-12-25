"""1.1.1 (backlog 40): a shipped x265 rank placed elsewhere in one library only (instances.<lib>.rank_places):
"top" (over every rank, never under the until score: a MeGusta-first library) or "with:<rank>" (level with it).
The config check refuses a bad place; plan scores it in that library only; the demotion gate sees a place that lowers
files; what-if --place shows it; Ranks → Organize stages it (Up, Down, Place), never an arr.
Offline, made-up names. Run: python3 -m unittest tests.test_rank_places -v"""
import copy, gzip, json, os, re, shutil, sys, tempfile, unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, ROOT)
sys.path.insert(0, HERE)
import _testenv  # noqa: E402,F401  each test starts clean (tests/_testenv.py)
import arrtool as T  # noqa: E402
import service as S  # noqa: E402
import test_changes as CH  # noqa: E402

CONFIG = os.path.join(ROOT, "tests", "fixtures", "instances.test.json")
OVERLAY = os.path.join(ROOT, "config", "overlay.example.json")
HTML = {"Accept": "text/html"}


class Base(unittest.TestCase):
    def setUp(self):
        with open(CONFIG) as fh:
            self.base = json.load(fh)
        self.tmp = tempfile.mkdtemp()
        self.addCleanup(lambda: shutil.rmtree(self.tmp, ignore_errors=True))

    def model(self, lib="sonarr", **kw):
        c = copy.deepcopy(self.base)
        c["instances"][lib].update(kw)
        c["state_dir"] = os.path.join(self.tmp, "state")
        p = os.path.join(self.tmp, "instances.json")
        with open(p, "w") as fh:
            json.dump(c, fh)
        return T.Model(config_path=p, overlay_path=OVERLAY)

    @staticmethod
    def score(m, lib, cf):
        return T.Builder(m, lib).build()["scores"][cf]


class Scores(Base):
    def test_top_is_over_every_rank_and_at_least_the_until(self):
        m = self.model(rank_places={"megusta": "top"})
        self.assertEqual(self.score(m, "sonarr", "x265 MeGusta"), 5200 + T.X265_TIER_GAP)
        m = self.model(rank_places={"megusta": "top"}, thresholds={"cutoffFormatScore": 5800})
        self.assertEqual(self.score(m, "sonarr", "x265 MeGusta"), 5800)
        R = T.Builder(m, "sonarr").build()
        self.assertEqual(T.tiered_score_invariants(m, "sonarr", R), [])

    def test_with_takes_the_other_ranks_score_and_one_level(self):
        m = self.model(rank_places={"megusta": "with:qxr"})
        R = T.Builder(m, "sonarr").build()
        self.assertEqual(R["scores"]["x265 MeGusta"], 3700)
        lv = next(x for x in T.x265_levels(m, "sonarr", R) if "megusta" in x["keys"])
        self.assertIn("qxr", lv["keys"])
        self.assertEqual(T.tiered_score_invariants(m, "sonarr", R), [])

    def test_only_that_library(self):
        m = self.model(rank_places={"megusta": "top"})
        self.assertEqual(self.score(m, "sonarr-kids", "x265 MeGusta"), 650)

    def test_efficient_keeps_a_rank_at_the_top(self):
        m = self.model(rank_places={"megusta": "top"})
        R = T.Builder(m, "sonarr").build()
        sc, th, _ = T.Builder(m, "sonarr").variant_scores(R, "Efficient")
        self.assertEqual(sc["x265 MeGusta"], 5700)
        self.assertEqual(th["cutoffFormatScore"], 2200)

    def fails(self, lib="sonarr", data=None, **kw):
        m = self.model(lib, **kw)
        m.d["scores"].update(data or {})
        return T.tiered_score_invariants(m, lib, T.Builder(m, lib).build())

    def test_a_compact_rank_placed_higher_is_the_owners_place(self):
        """1.1.10: refused before ("an unknown group's big x264 release is not over Tier 8 compact"), though MeGusta or
        Tier 6 at the top passed. Every rank can be placed at the top, in both apps, alone or with the other compact"""
        for lib in ("sonarr", "radarr"):
            m = self.model(lib)
            for k in T.placeable_ranks(m.d, T.Builder(m, lib).build()["tier_cf"]):
                self.assertEqual(self.fails(lib, rank_places={k: "top"}), [], (lib, k))
            for places in ({"compact": "top", "compact2": "top"}, {"compact": "with:qxr"}, {"compact2": "with:qxr"},
                           {"compact": "slot:qxr", "qxr": "slot:compact"}):
                self.assertEqual(self.fails(lib, rank_places=places), [], (lib, places))

    def test_a_compact_rank_that_is_not_placed_keeps_its_check(self):
        """the shipped place still holds: for both ranks with no place, and for the one beside a placed one"""
        for lib in ("sonarr", "radarr"):
            for places, data in ((None, {"compact": 1300}), ({"compact": "top"}, {"compact2": 1300}),
                                 ({"tigole": "top"}, {"compact": 1300})):
                f = self.fails(lib, data, **({"rank_places": places} if places else {}))
                self.assertTrue(any("not over Tier 8" in x for x in f), (lib, places, f))

    def test_a_block_stays_a_block_beside_a_placed_rank(self):
        f = self.fails(rank_places={"compact": "top"}, score_overrides={"lq": -500})
        self.assertTrue(any("no longer blocks" in x for x in f), f)

    def test_a_place_that_breaks_the_ladder_is_refused_by_the_invariants(self):
        """Tier 6 level with Tier 8 compact: every x264 rank would outrank Tier 6"""
        m = self.model(rank_places={"tigole": "with:compact"})
        fails = T.tiered_score_invariants(m, "sonarr", T.Builder(m, "sonarr").build())
        self.assertTrue(any("is not below" in f for f in fails), fails)


class GapBoundary(Base):
    """1.1.2 (55): an owner score one upgrade step under a rank passes; one point closer fails. Sonarr and Radarr
    upgrade when new - current >= minUpgradeFormatScore (Bravo: MeGusta 3600 under QxR 3700, step 100, was refused)"""
    def fails(self, megusta):
        m = self.model(score_overrides={"megusta": megusta})
        R = T.Builder(m, "sonarr").build()
        self.assertEqual(R["thresholds"]["minUpgradeFormatScore"], 100)
        self.assertEqual(R["scores"]["x265 QxR"], 3700)
        return [f for f in T.invariants(m, "sonarr", R, [], []) if "minUpgradeFormatScore" in f]

    def test_exactly_one_step_under_passes(self):
        self.assertEqual(self.fails(3600), [])

    def test_less_than_one_step_under_fails(self):
        f = self.fails(3601)
        self.assertTrue(any("minUpgradeFormatScore 100 is over the tier gap 99" in x for x in f), f)


class ConfigCheck(Base):
    def refused(self, lib="sonarr", **kw):
        with self.assertRaises(T.Abort) as cm:
            self.model(lib, **kw)
        return str(cm.exception)

    def test_bad_places_stop_the_load(self):
        self.assertIn("not an x265 rank", self.refused(rank_places={"fallback": "top"}))
        self.assertIn("not an x265 rank", self.refused(rank_places={"t1": "top"}))
        self.assertIn('must be "top"', self.refused(rank_places={"megusta": "bottom"}))
        self.assertIn('must be "top"', self.refused(rank_places={"megusta": 5700}))
        self.assertIn("name another", self.refused(rank_places={"megusta": "with:megusta"}))
        self.assertIn("name another", self.refused(rank_places={"megusta": "with:fallback"}))
        self.assertIn("is placed itself", self.refused(rank_places={"megusta": "with:qxr", "qxr": "top"}))
        self.assertIn("both score_overrides and rank_places",
                      self.refused(rank_places={"megusta": "top"}, score_overrides={"megusta": 900}))
        self.assertIn("must be {", self.refused(rank_places=["megusta"]))
        self.assertIn("Managed (tiered)", self.refused("radarr-4k", rank_places={"megusta": "top"}))

    def test_both_set_says_how_to_fix_it(self):
        """1.1.2 (53): which two settings clash, and where on the page (or in the config) to take either one off"""
        w = self.refused(rank_places={"megusta": "with:qxr"}, score_overrides={"megusta": 3600})
        for part in ("x265 MeGusta is placed with x265 QxR", "a score of your own (3600)", "on the Ladder",
                     "your own score…", "rank_places.megusta", "score box and press Set", "empty x265 MeGusta's score box",
                     "score_overrides.megusta"):
            self.assertIn(part, w)

    def test_a_note_key_is_allowed(self):
        m = self.model(rank_places={"_why": "a library keeps its MeGusta copies", "megusta": "top"})
        self.assertEqual(T.rank_places_of(m.inst("sonarr")), {"megusta": "top"})

    def test_the_example_config_loads(self):
        c = copy.deepcopy(self.base)
        with open(os.path.join(ROOT, "config", "examples", "rank-places.json")) as fh:
            ex = json.load(fh)
        c["instances"]["sonarr"]["rank_places"] = ex["instances"]["sonarr-reality"]["rank_places"]
        p = os.path.join(self.tmp, "x.json")
        with open(p, "w") as fh:
            json.dump(c, fh)
        m = T.Model(config_path=p, overlay_path=OVERLAY)
        self.assertGreaterEqual(self.score(m, "sonarr", "x265 MeGusta"), 5200 + T.X265_TIER_GAP)


class Demotions(Base):
    def test_the_demotion_gate_names_a_place_as_its_cause(self):
        """megusta placed with compact (650 -> 600): the plan's profile scores drop, file_demotions counts it"""
        m = self.model(rank_places={"megusta": "with:compact"})
        self.assertIn("x265 MeGusta", T._override_formats(m, "sonarr", T.Builder(m, "sonarr").build()))


class WhatIf(Base):
    def snapshot(self, m):
        st = m.state_dir
        os.makedirs(st, exist_ok=True)
        files = {"at": "2026-12-19T10:00:00", "instances": {"sonarr": {"files": [
            {"title": "A Reality Show", "season": 1, "name": "A.Reality.Show.S01E01.1080p.WEB.h265-MeGusta",
             "group": "MeGusta", "size": 600 * 1024 ** 2, "res": 1080, "profile": "1080p", "item": 1},
            {"title": "Another Show", "season": 2, "name": "Another.Show.S02E01.1080p.WEB.x265-Vyndros",
             "group": "Vyndros", "size": 700 * 1024 ** 2, "res": 1080, "profile": "1080p", "item": 2}]}}}
        with gzip.open(os.path.join(st, "snapshot-files.json.gz"), "wt") as fh:
            json.dump(files, fh)

    def test_place_scores_only_that_ranks_files_and_counts_the_settled(self):
        m = self.model()
        self.snapshot(m)
        r = T.what_if(m, [], library="sonarr", places=[("megusta", "top")])
        res = r["instances"]["sonarr"]
        self.assertEqual(res["counts"]["files_up"], 1)
        self.assertEqual(res["counts"]["files_settled"], 1)
        self.assertEqual(res["files"][0]["title"], "A Reality Show")
        self.assertEqual(r["places"][0]["words"], "at the top (never replaced)")

    def test_place_needs_a_library_and_a_good_place(self):
        m = self.model()
        with self.assertRaises(T.Abort):
            T.what_if(m, [], places=[("megusta", "top")])
        with self.assertRaises(T.Abort):
            T.what_if(m, [], library="sonarr", places=[("megusta", "with:megusta")])
        with self.assertRaises(T.Abort):
            T.parse_places(["megusta=bottom"])
        self.assertEqual(T.parse_places(["MeGusta=Top", "qxr=default"]), [("megusta", "top"), ("qxr", "default")])


class Shape(unittest.TestCase):
    OK = {"do": "up", "instance": "sonarr", "key": "megusta"}

    def test_exact_fields(self):
        self.assertEqual(S.rank_place_refusal(self.OK), "")
        self.assertEqual(S.rank_place_refusal(dict(self.OK, do="place", place="with:qxr")), "")
        self.assertEqual(S.rank_place_refusal(dict(self.OK, do="place", place="default")), "")
        # where to land is a fixed word (never a URL), the Ladder's; Preferences' form is gone since 1.1.5
        self.assertEqual(S.rank_place_refusal(dict(self.OK, do="place", place="top", **{"from": "ladder"})), "")
        self.assertTrue(S.rank_place_refusal(dict(self.OK, do="place", place="top", **{"from": "preferences"})))
        self.assertTrue(S.rank_place_refusal(dict(self.OK, **{"from": "/elsewhere"})))
        for bad in (dict(self.OK, place="top"), dict(self.OK, do="place"), dict(self.OK, do="place", place="5700"),
                    dict(self.OK, do="place", place="top\n"), dict(self.OK, confirmed="1"), {}, None,
                    dict(self.OK, key="MeGusta"), dict(self.OK, instance="../x"), dict(self.OK, do="UP")):
            self.assertTrue(S.rank_place_refusal(bad), bad)

    def test_a_staging_route_script_may_send(self):
        # 1.1.2 preview (the Ladder's drag and in-place Up and Down): it joins JS_POSTS as staging only
        self.assertIn(S.RANK_PLACE_POST, S.CHANGE_POSTS)
        self.assertIn(S.RANK_PLACE_POST, S.JS_POSTS)
        self.assertNotIn(S.RANK_PLACE_POST, S.JS_APP_WRITES)
        self.assertEqual(S.RECHECK_POSTS[S.RANK_PLACE_POST], ((), S._STAGES_ONLY))


def staged_place(svc, key="megusta", lib="sonarr"):
    return next((e.get("value", "?") for e in svc.pending_edits()
                 if e.get("kind") == "place" and e.get("instance") == lib and e.get("key") == key), "none")


class Stage(CH.Base):
    def test_place_top_stages_rank_places_only(self):
        before = self.live_cfg()
        done, was, now = self.svc.stage_rank_place("megusta", "sonarr", "place", "top")
        self.assertEqual((was, now), (650, 5700))
        self.assertIn("at the top (never replaced), in sonarr only", done)
        with open(self.svc.pending_files()["instances.json"]) as fh:
            p = json.load(fh)
        self.assertEqual(p["instances"]["sonarr"]["rank_places"], {"megusta": "top"})
        self.assertEqual(self.live_cfg(), before)
        self.assertEqual(self.runner.calls, [])

    def test_up_and_down_step_from_where_it_sits(self):
        # 1.1.2 (the owner's decision 2 of 2026-12-21): Up and Down swap with the rank above or below, never a tie
        _, was, now = self.svc.stage_rank_place("taoe", "sonarr", "up")
        self.assertEqual((was, now), (3200, 3700))
        _, was, now = self.svc.stage_rank_place("taoe", "sonarr", "up")
        self.assertEqual((was, now), (3700, 4200))
        _, was, now = self.svc.stage_rank_place("taoe", "sonarr", "down")
        self.assertEqual(now, 3700)
        _, was, now = self.svc.stage_rank_place("taoe", "sonarr", "down")
        self.assertEqual(now, 3200)
        self.assertEqual(self.svc.pending_edits(), [])          # back to this version's own places: nothing left

    def test_refusals(self):
        for args, rx in ((("fallback", "sonarr", "up"), "can't be placed"),
                         (("t1", "sonarr", "up"), "can't be placed"),
                         (("megusta", "radarr-4k", "up"), "Managed libraries"),
                         (("megusta", "sonarr", "place", "with:megusta"), "pick one of the places"),
                         (("megusta", "sonarr", "sideways"), "")):
            with self.assertRaisesRegex(ValueError, rx):
                self.svc.stage_rank_place(*args)
        self.svc.stage_rank_place("megusta", "sonarr", "place", "top")
        with self.assertRaisesRegex(ValueError, "at the top place already"):
            self.svc.stage_rank_place("megusta", "sonarr", "up")

    def test_a_score_override_keeps_its_rank_unplaceable(self):
        self.svc.stage({"kind": "score", "instance": "sonarr-kids", "key": "compact", "value": "2200"})
        with self.assertRaisesRegex(ValueError, "Your own score \\(2,200\\), so it has no place to move"):  # R05-06
            self.svc.stage_rank_place("compact", "sonarr-kids", "up")


class OwnScore(CH.Base):
    """1.1.2 (51): Place's "your own score…": the score the rank has now becomes a score override and its place
    comes off, in one step; (52) the Score override list shows the library's score now and where it comes from"""
    def instances(self):
        with open(self.svc.pending_files()["instances.json"]) as fh:
            return json.load(fh)["instances"]["sonarr"]

    def test_a_staged_place_becomes_your_own_score(self):
        self.svc.stage_rank_place("megusta", "sonarr", "place", "with:qxr")
        done, now = self.svc.stage_rank_own("megusta", "sonarr")
        self.assertEqual(now, 3700)
        # 1.1.8 (X4-1): the place stays with the score that stands in for it (one line), and is not in the config
        self.assertEqual((staged_place(self.svc), S.staged_count(self.svc.pending_edits())), ("with:qxr", 1))
        ic = self.instances()
        self.assertNotIn("megusta", ic.get("rank_places") or {})
        self.assertEqual(ic["score_overrides"]["megusta"], 3700)
        # the owner's number one step under QxR now stages (the gap rule allows exactly the step, 55)
        self.svc.stage({"kind": "score", "instance": "sonarr", "key": "megusta", "value": "3600"})
        self.assertEqual(self.instances()["score_overrides"]["megusta"], 3600)
        self.assertEqual(self.runner.calls, [])

    def test_a_live_place_comes_off_in_the_same_step(self):
        c = self.live_cfg()
        c["instances"]["sonarr"]["rank_places"] = {"megusta": "with:qxr"}
        with open(self.cpath, "w") as fh:
            json.dump(c, fh)
        _, now = self.svc.stage_rank_own("megusta", "sonarr")
        self.assertEqual(now, 3700)
        self.assertEqual(staged_place(self.svc), "none")        # 1.1.8: no line of its own, the score says it
        ic = self.instances()
        self.assertNotIn("megusta", ic.get("rank_places") or {})
        self.assertEqual(ic["score_overrides"]["megusta"], 3700)

    def test_refused_where_a_score_of_yours_is_set_already(self):
        self.svc.stage({"kind": "score", "instance": "sonarr", "key": "megusta", "value": "900"})
        before = self.svc.pending_edits()
        with self.assertRaisesRegex(ValueError, "has a score of yours already"):
            self.svc.stage_rank_own("megusta", "sonarr")
        self.assertEqual(self.svc.pending_edits(), before)

    def test_the_list_shows_the_score_now_and_where_it_comes_from(self):
        c = self.live_cfg()
        c["instances"]["sonarr"]["rank_places"] = {"megusta": "with:qxr"}
        with open(self.cpath, "w") as fh:
            json.dump(c, fh)
        ch = self.svc.change_choices()
        self.assertEqual(ch["current"]["sonarr"]["megusta"], (3700, "placed with x265 QxR"))
        h = S.render_changes(self.svc.changes_status(), ch)
        self.assertNotIn("Other scores that differ", h)         # 1.1.3 (B6): only in the picker, below
        one = S.score_key_options(["megusta"], {"megusta": (3700, "placed with x265 QxR")}, "megusta")
        self.assertIn("<option value='megusta' selected>x265 MeGusta · 3,700 now (placed with x265 QxR) · default 650"
                      "</option>", one)
        self.assertIn("· varies by library · default 650",
                      S.score_key_options(["megusta"], {"megusta": (None, "varies by library")}))
        self.assertIn("<option value='megusta'>x265 MeGusta · 650</option>", S.score_key_options(["megusta"]))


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

    def test_rank_rows_get_up_down_and_place_without_script(self):
        h = self.req("GET", "/ladder?lib=sonarr")[1].decode()     # 1.1.2: Organize is the Ladder
        forms = re.findall(r"<form\b[^>]*action='" + re.escape(S.RANK_PLACE_POST) + r"'[^>]*>.*?</form>", h, re.S)
        self.assertTrue(forms)
        self.assertTrue(any("value='top'" in f for f in forms))
        for f in forms:
            self.assertIn("data-inplace", f)          # 1.1.2 preview: sent in place with script; a plain form without
        code, _, r = self.req("POST", S.RANK_PLACE_POST, {"do": "place", "instance": "sonarr", "key": "megusta",
                                                          "place": "top"}, dict(self.origin, **HTML))
        self.assertEqual(code, 303)
        loc = r.getheader("Location")
        self.assertTrue(loc.startswith("/ladder?lib=sonarr"), loc)
        body = self.req("GET", loc)[1].decode()
        self.assertIn("Staged: x265 MeGusta goes from 650 to 5,700 (at the top), sonarr only.", body)   # 1.1.2 (R05-09)
        self.assertIn("#lr-megusta", loc)                         # back at the row it moved
        self.assertEqual(staged_place(self.svc), "top")

    def test_your_own_score_lands_on_score_override_with_it_picked(self):
        h = self.req("GET", "/ladder?lib=sonarr")[1].decode()
        self.assertIn("<option value='own' data-score=650>your own score… · 650</option>", h)
        self.assertEqual(S.rank_place_refusal({"do": "place", "instance": "sonarr", "key": "megusta",
                                               "place": "own"}), "")
        code, _, r = self.req("POST", S.RANK_PLACE_POST, {"do": "place", "instance": "sonarr", "key": "megusta",
                                                          "place": "own"}, dict(self.origin, **HTML))
        self.assertEqual(code, 303)
        loc = r.getheader("Location")
        # 1.1.2 (F6-2): on to the rank's own score box on the Ladder, to type the number and press Enter
        self.assertTrue(loc.startswith("/ladder?lib=sonarr&row=megusta&msg="), loc)
        self.assertTrue(loc.endswith("#lr-megusta"), loc)
        body = self.req("GET", loc)[1].decode()
        self.assertIn("keeps 650 as your own score and is no longer placed", body)
        self.assertIn("Type the score you want in its box here and press Enter.", body)
        self.assertIn("id='lr-megusta'", body)
        # 1.1.2 (the owner's decision of 2026-12-21): a rank's score is set on the Ladder only, so Changes' Score
        # override neither lists nor picks it, even from a link (?ovlib=&ovkey=); the library is still picked
        body = self.req("GET", "/changes?at=add&ovlib=sonarr&ovkey=megusta")[1].decode()
        form = body[body.index("action='/changes/score'"):]
        form = form[:form.index("</form>")]
        self.assertIn("<option selected>sonarr</option>", form)
        self.assertNotIn("value='megusta'", form)
        # a library or a format not in the lists is never picked
        body = self.req("GET", "/changes?ovlib=nope&ovkey=megusta")[1].decode()
        self.assertNotIn("' selected>x265 MeGusta", body)

    def test_a_form_of_another_shape_stages_nothing(self):
        self.req("POST", S.RANK_PLACE_POST, {"do": "place", "instance": "sonarr", "key": "megusta", "place": "top",
                                             "extra": "1"}, dict(self.origin, **HTML))
        self.assertEqual(self.svc.pending_edits(), [])


if __name__ == "__main__":
    unittest.main()
