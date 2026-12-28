"""1.2.9: "hold files with HDR" and "hold files with lossless sound" (sweep.hold_hdr, sweep.hold_lossless): a choice per
library, off by default, that keeps such files from every search for a better file. Made-up data, offline.
Run: python3 -m unittest tests.test_hold_files -v"""
import io, json, os, re, sys, unittest
from contextlib import redirect_stdout

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.dirname(HERE))
import _testenv  # noqa: E402,F401  each test starts clean (tests/_testenv.py)
import arrtool as T  # noqa: E402
import service as S  # noqa: E402
import test_fix113c_chg as C  # noqa: E402
import test_fix_lanes as F  # noqa: E402
import test_own_score as O  # noqa: E402
import test_results_129 as R  # noqa: E402
import test_safety_confirms_settings as SC  # noqa: E402
import test_sweep_guards as G  # noqa: E402
import test_sweep_priority as P  # noqa: E402
import test_why_not as W  # noqa: E402

ON_HDR = {"hold_hdr": {"radarr": True, "sonarr": True}}
ON_SOUND = {"hold_lossless": {"radarr": True, "sonarr": True}}
BOTH = {**ON_HDR, **ON_SOUND}
OFF = ({}, {"hold_hdr": {"radarr": False, "sonarr": False}, "hold_lossless": {"radarr": False, "sonarr": False}},
       {"hold_hdr": {"other": True}, "hold_lossless": {"other": True}},
       {"hold_hdr": {"radarr": 1, "sonarr": 1}, "hold_lossless": {"radarr": "true", "sonarr": "true"}}, {"hold_hdr": True})
SDR = {"videoDynamicRange": "", "videoDynamicRangeType": "", "audioCodec": "EAC3"}
HDR = dict(SDR, videoDynamicRange="HDR", videoDynamicRangeType="DV HDR10")
LOSSLESS = dict(SDR, audioCodec="TrueHD Atmos")


def only_its_own(cls, base):
    """cls borrows base's fixture, not its tests"""
    for n in [n for n in dir(base) if n.startswith("test_") and n not in vars(cls)]:
        setattr(cls, n, None)


class Movie(R.UntilGivesWay):
    """Barbershop (3): at its until score, under the quality its profile wants: searched since 1.2.9"""

    def got(self, info, **sw):
        self.f["mediaInfo"] = {"videoCodec": "x265", **info}
        ((lane, _skip, guard),) = self.plan(**sw)
        self.assertEqual(lane, "cutoff")
        return guard

    def test_untouched_and_off_hold_nothing(self):
        for sw in OFF:
            for info in (HDR, LOSSLESS, {}):
                self.assertIsNone(self.got(info, **sw), (sw, info))

    def test_on_holds_what_was_chosen_and_nothing_else(self):
        self.assertEqual((self.got(HDR, **ON_HDR), self.got(LOSSLESS, **ON_SOUND)), ("hdr", "lossless"))
        self.assertEqual((self.got(HDR, **ON_SOUND), self.got(LOSSLESS, **ON_HDR), self.got(SDR, **BOTH)), (None,) * 3)
        self.assertIsNone(self.got(dict(SDR, videoDynamicRangeType="SDR"), **ON_HDR))

    def test_a_held_file_two_searches_would_take_is_listed_once(self):
        self.f.update(customFormatScore=600, mediaInfo={"videoCodec": "x265", **HDR})
        self.assertEqual([(lane, g) for lane, _s, g in self.plan(**ON_HDR)], [("cf_score", "hdr")])

    def test_what_was_not_read_is_held_where_its_choice_is_on(self):
        self.assertEqual((self.got({}, **ON_HDR), self.got({}, **ON_SOUND)), ("hdr", "lossless"))
        self.assertIsNone(self.got({"audioCodec": "AAC"}, **ON_SOUND))
        self.assertIsNone(self.got({"videoDynamicRange": ""}, **ON_HDR))


only_its_own(Movie, R.UntilGivesWay)


class TakenBefore(G.CutoffLane):
    """a file no other lane takes: the Cutoff unmet search looked for it before 1.2.9 too"""

    def got(self, info, **sw):
        f = self.movie_x265(2, 600)
        f["mediaInfo"] = {"videoCodec": "x265", **info} if info is not None else None
        self.radarr.wanted_cutoff_records = [{"id": 2, "title": "Hacksaw Ridge", "qualityProfileId": 2, "movieFile": {"id": f["id"]}}]
        off = {k: False for k in T.SWEEP_GUARD_KEYS.values()}            # the holds stand on their own
        (r,) = T.wanted_targets(self.model, {"radarr": self.clients["radarr"]}, dict(R.SW, **off, **sw), "cutoff")
        return r.get("guard")

    def test_off_and_on(self):
        for sw in OFF:
            self.assertIsNone(self.got(HDR, **sw), sw)
        self.assertEqual([self.got(x, **BOTH) for x in (HDR, LOSSLESS, SDR, None)], ["hdr", "lossless", None, "hdr"])

    def test_a_file_that_was_not_seen(self):
        self.radarr.files = [f for f in self.radarr.files if f["movieId"] != 2]
        self.radarr.wanted_cutoff_records = [{"id": 2, "title": "Hacksaw Ridge", "qualityProfileId": 2}]
        for sw, want in (({}, None), (ON_HDR, "hdr")):
            (r,) = T.wanted_targets(self.model, {"radarr": self.clients["radarr"]}, dict(R.SW, **sw), "cutoff")
            self.assertEqual(r.get("guard"), want)


only_its_own(TakenBefore, G.CutoffLane)


class OtherLanes(G._Radarr):
    """the x264 and cf_score lanes, which look for a better score"""

    def lanes(self, mid, info, **sw):
        f = next(f for f in self.radarr.files if f["movieId"] == mid) if mid == 1 else self.movie_x265(mid, 600)
        f["mediaInfo"] = {"videoCodec": "x264" if mid == 1 else "x265", **info}
        r = self.row(mid, **sw)
        self.assertEqual(r["lane"], {1: "x264", 3: "cf_score"}[mid])
        return r.get("guard")

    def test_off_and_on(self):
        for mid in (1, 3):
            for sw in OFF:
                self.assertEqual([self.lanes(mid, x, **sw) for x in (HDR, LOSSLESS, {})], [None] * 3, (mid, sw))
            self.assertEqual([self.lanes(mid, x, **BOTH) for x in (HDR, LOSSLESS, {}, SDR)], ["hdr", "lossless", "hdr", None])
            self.assertEqual((self.lanes(mid, HDR, **ON_SOUND), self.lanes(mid, LOSSLESS, **ON_HDR)), (None, None))

    def test_the_fix_searches_and_missing_movies_stay_as_they_are(self):
        f = next(f for f in self.radarr.files if f["movieId"] == 1)
        f["mediaInfo"] = {"videoCodec": "x264", **HDR}
        self.radarr.wanted_missing_records = [{"id": 9, "title": "Example Movie", "qualityProfileId": 1}]
        for sw in ({}, BOTH):
            (r,) = T.wanted_targets(self.model, {"radarr": self.clients["radarr"]}, dict(R.SW, **sw), "missing")
            self.assertIsNone(r.get("guard"))


class FixLanes(F.FixBase):
    """a hold keeps a file from the searches for a better one, never from the fix of what is wrong with it"""
    test_a_lookup_of_one_title_never_reads_the_whole_library = None

    def setUp(self):
        super().setUp()
        self.arr = F.FixArr("radarr", [F.movie(1, "Tagged Dub")], [F.mfile(11, 1, ["Not original language"], -9000, mediaInfo={
            "videoCodec": "x265", **HDR})], [F.profile(self.model, "radarr")])

    def both(self, **sw):
        """the plan's rows and Why not's, which say the same: [(lane, held)]"""
        off = {k: False for k in T.SWEEP_GUARD_KEYS.values()}
        self.model.c["sweep"] = sw = dict(R.SW, **{**off, "lanes": {"language": 3}, **sw})
        clients = {"radarr": (self.arr, "radarr", "6")}
        with redirect_stdout(io.StringIO()):
            p = T.sweep_plan(self.model, clients, sw, {}, {}, recent=set())
            res = T.why_not(self.model, clients, "Tagged Dub")
        plan = [(lane, r["skip"].startswith("held: ")) for lane, rs in p.items() for r in rs]
        self.assertEqual([(t["lane"], t["skip"].startswith("held: ")) for t in res["titles"][0]["targets"]], plan)
        return plan

    def test_a_held_file_keeps_its_fix(self):
        self.assertEqual(self.both(), [("cf_score", False)])                    # one lane, as before
        self.assertEqual(self.both(**ON_HDR), [("cf_score", True), ("language", False)])

    def test_an_older_guard_keeps_the_title_as_before(self):
        self.assertEqual(self.both(respect_blocked=True), [("cf_score", True)])
        self.assertEqual(self.both(respect_blocked=True, **ON_HDR), [("cf_score", True)])

    def test_a_held_file_is_listed_once_among_the_searches_for_a_better_one(self):
        base = {"instance": "radarr", "app": "radarr", "id": 1, "season": ""}
        rows = [dict(base, lane=x, guard="hdr") for x in ("x264", "cutoff", "own_score")] + [dict(base, lane="badfile")]
        self.assertEqual([lane for lane, _r, _o in T._plan_rows(rows, {})], ["x264", "badfile"])
        rows[2].pop("guard")                                                    # own_score's other episodes of a season
        self.assertEqual([lane for lane, _r, _o in T._plan_rows(rows, {})], ["x264", "own_score"])


class Lowered(C.HeldDemotions):
    def test_the_plans_list_of_lowered_files_knows_both(self):
        for g, k, words in (("hdr", "hold_hdr", "held for HDR"), ("lossless", "hold_lossless", "held for lossless sound")):
            self.model.c["sweep"] = dict(self.model.c.get("sweep") or {}, **{k: {C.TD.RADARR: True}})
            d, out = self.dem(guard=g)
            self.assertIn(words, S.render_demotions(d))
            self.assertIn(words, out)
            h = S.demotions_follow_html(d)                                 # every file held: what lets the search at it
            self.assertIn("untick the library under Settings → Schedule", h)
            self.assertNotIn("allow it there", h)
            two = {"total": 2, "instances": {"a": {"held": {g: 1, "handpicked": 1}}}}
            self.assertIn("allow it there", S.demotions_follow_html(two))
            self.assertIn("For files held for HDR or lossless sound, untick", S.demotions_follow_html(two))
            self.model.c["sweep"].pop(k)
            self.assertEqual({k: v for k, v in T.demotion_holds(self.model).items() if k}, {})
        old = S.demotions_follow_html({"total": 1, "instances": {"a": {"held": {"handpicked": 1}}}})
        self.assertIn("allow it there", old)
        self.assertNotIn("untick", old)


only_its_own(Lowered, C.HeldDemotions)


class OwnNumber(O.OwnBase):
    """own_score: files under the number its owner set"""

    def held(self, **sw):
        infos = {1: HDR, 2: LOSSLESS, 3: SDR, 4: {}}
        arr = O.OwnArr("radarr", [O.movie(i) for i in infos], [O.mfile(i, 100, mediaInfo=x) for i, x in infos.items()],
                       history=[r for i in infos for r in O.grab(i, 100)])
        sw = dict(sw, own_score_under={self.LIB: 1600})
        self.model.c["sweep"] = sw
        ctx = T.own_score_read(self.model, self.LIB, arr, "radarr", sw, T.read_provenance(self.model, self.lib(arr), sw).get(self.LIB))
        return {it["id"]: [g for g, _w in T.own_score_holds(ctx, it, f, 1600)] for it, (f,) in ctx["titles"]}

    def test_off_and_on(self):
        for sw in ({}, {"hold_hdr": {self.LIB: False}}, {"hold_hdr": {self.LIB: 1}}, BOTH):         # BOTH: other libraries
            self.assertEqual(self.held(**sw), {1: [], 2: [], 3: [], 4: []}, sw)
        self.assertEqual(self.held(hold_hdr={self.LIB: True}), {1: ["hdr"], 2: [], 3: [], 4: ["hdr"]})
        self.assertEqual(self.held(hold_lossless={self.LIB: True}), {1: [], 2: ["lossless"], 3: [], 4: ["lossless"]})


class LowScore(G._Radarr):
    def test_the_low_score_buttons_dry_run_says_it_stays_held(self):
        f = self.movie_x265(3, 600)
        f["mediaInfo"] = {"videoCodec": "x265", **HDR}
        cli, it = self.clients["radarr"][0], {"id": 3, "qualityProfileId": 1}
        profs = {p["id"]: p for p in self.radarr.profiles}
        for sw, want in (({}, []), (ON_HDR, ["hdr"])):
            self.model.c["sweep"] = dict(R.SW, respect_handpicked=False, respect_score_drift=False, **sw)
            holds = T.label_holds_reader(self.model, "radarr", cli, "radarr", profs, "LEGACYREPLACE")
            self.assertEqual([g for g, _w in holds(f, it)], want)


class Season(G.HeldSeason):
    def two(self, info):
        """episode 1 is an ordinary file, episode 2 has `info`"""
        self.sonarr._scored_file = lambda f: f
        f = dict(self.FILE, customFormatScore=5200)                 # its best score: the searches for a better one pass it
        self.show([dict(f, mediaInfo=SDR), dict(f, id=32, relativePath="Season 01/e2.mkv", mediaInfo=info)])

    def test_one_such_file_holds_the_season_and_its_missing_episodes_go_one_by_one(self):
        self.two(HDR)
        self.check("hdr", **BOTH)
        self.two(LOSSLESS)
        self.check("lossless", **BOTH)

    def test_missing_episodes_go_one_by_one_where_no_file_is_under_the_wanted_quality(self):
        """a season search could bring a pack over the files that are there"""
        for sw, whole in (({}, True), (ON_SOUND, True), (ON_HDR, False)):
            self.two(HDR)
            self.sonarr.wanted_cutoff_records = []
            (r,) = [r for r in self.plan(**sw) if r["lane"] == "missing"]
            self.assertEqual((r["skip"], T.season_search(r)), ("", whole), sw)

    def test_a_season_with_no_files_keeps_its_season_search(self):
        self.rows([])
        self.sonarr.wanted_cutoff_records = []
        (r,) = self.plan(**BOTH)
        self.assertEqual((r["lane"], r["skip"], T.season_search(r), len(r["episodes"])), ("missing", "", True, 4))

    def test_the_search_for_a_better_score_too(self):
        for sw, want in (({}, None), (ON_SOUND, None), (ON_HDR, "hdr")):
            self.sonarr._scored_file = lambda f: f
            self.show([dict(self.FILE, mediaInfo=SDR), dict(self.FILE, id=32, relativePath="Season 01/e2.mkv", mediaInfo=HDR)])
            (r,) = [r for r in self.plan(**sw) if r["lane"] == "cf_score"]
            self.assertEqual(r.get("guard"), want, sw)

    def test_off_the_season_is_searched(self):
        for sw in OFF:
            self.two(HDR)
            self.assertFalse([r for r in self.plan(**sw) if r.get("guard")], sw)


only_its_own(Season, G.HeldSeason)


class WhyNot(W.WhyNot):
    def test_it_says_the_same(self):
        self.radarr.profiles[0]["cutoffFormatScore"] = 1
        f = next(f for f in self.radarr.files if f["movieId"] == 1)
        f.update(customFormatScore=1990, qualityCutoffNotMet=True)
        f["mediaInfo"] = dict(f["mediaInfo"], **HDR)
        self.assertEqual([(x["lane"], x["skip"]) for x in self.one("Fast Five")["targets"]], [("cutoff", "")])
        self.model.c["sweep"] = dict(self.model.c.get("sweep") or {}, **ON_HDR)
        t = self.one("Fast Five")
        ((lane, skip),) = [(x["lane"], x["skip"]) for x in t["targets"]]
        self.assertEqual((lane, skip), ("cutoff", "held: it has HDR (DV HDR10), which you hold for this library (sweep.hold_hdr)"))
        h = S.why_not_sentence(t)
        self.assertIn("which you hold for this library", h)
        self.assertIn("open=sweep#hold-files", h)
        f.pop("qualityCutoffNotMet")                                    # the x264 search: the same words
        self.radarr.profiles[0]["cutoffFormatScore"] = 9999
        self.assertEqual([(x["lane"], x["skip"]) for x in self.one("Fast Five")["targets"]], [("x264", skip)])


only_its_own(WhyNot, W.WhyNot)


class Form(unittest.TestCase):
    def cfg(self, **sw):
        return dict(P.CFG, sweep=dict(sw))

    def test_the_ticks(self):
        f = {"hold_shown": "1"}
        on = S.sweep_pace_form(dict(f, hold_hdr_bravo="on"), self.cfg())
        self.assertEqual(on, {"hold_hdr": {"bravo": True}})
        self.assertEqual(S.sweep_pace_form(dict(f, hold_hdr_bravo="on"), self.cfg(**on)), {})
        self.assertEqual(S.sweep_pace_form(f, self.cfg(**on)), {"hold_hdr": None})
        self.assertEqual(S.sweep_pace_form({}, self.cfg(**on)), {})                       # a form without them
        # a library the search doesn't take is no choice; what the file holds beside the ticks stays
        self.assertEqual(S.sweep_pace_form(dict(f, hold_hdr_kids="on", hold_lossless_music="on"), self.cfg()), {})
        kept = {"_why": "x", "radarr": False, "bravo": True}
        self.assertEqual(S.sweep_pace_form(f, self.cfg(hold_lossless=kept)), {"hold_lossless": {"_why": "x", "radarr": False}})

    def test_it_asks_in_amber_and_says_what_changed(self):
        f = {"section": "schedule", "hold_shown": "1", "hold_hdr_bravo": "on"}
        self.assertEqual(S.schedule_save_tone(f, self.cfg()), "warn")
        self.assertIsNone(S.schedule_save_tone(f, self.cfg(hold_hdr={"bravo": True})))
        self.assertEqual(S.schedule_saved_words(self.cfg(), self.cfg(hold_hdr={"bravo": True}, hold_lossless={"bravo": True})),
                         ["bravo: hold files with HDR on and hold files with lossless sound on"])
        self.assertEqual(S.schedule_saved_words(self.cfg(hold_hdr={"bravo": True}), self.cfg()), ["bravo: hold files with HDR off"])

    def test_the_field_is_off_by_default_and_a_refused_save_keeps_the_ticks(self):
        h = S.sweep_holds_field({}, ["bravo", "<b>x</b>"])
        self.assertNotIn(" checked", h)
        self.assertNotIn("<b>x</b>", h)
        self.assertIn("a release that comes by on its own", h)
        self.assertEqual(S.sweep_holds_field({"hold_hdr": {"bravo": 1}}, ["bravo"]).count(" checked"), 0)
        self.assertEqual(S.sweep_holds_field({"hold_hdr": {"bravo": True}}, ["bravo"]).count(" checked"), 1)
        typed = S.schedule_typed_values({"hold_shown": "1", "hold_lossless_bravo": "on"})
        self.assertRegex(S.sweep_holds_field({"hold_hdr": {"bravo": True}}, ["bravo"], typed), r"name='hold_lossless_bravo' checked")

    def test_a_hold_for_a_name_that_is_no_library_is_said(self):
        """1.2.10: a library renamed by hand in the config file leaves its hold under the old name"""
        sw = {"hold_hdr": {"old": True, "bravo": True, "off": False, "_why": True}, "hold_lossless": {"old": True}}
        self.assertEqual(T.sweep_hold_strays(sw, {"bravo": {}}), ["old"])
        self.assertEqual(T.sweep_hold_strays(sw, {"bravo": {}, "old": {"mode": "protect"}}), [])
        for none in ({}, None, {"hold_hdr": True}):
            self.assertEqual(T.sweep_hold_strays(none, {}), [])
        model = T.Model.__new__(T.Model)
        model.c, out = {"instances": {"bravo": {}}}, io.StringIO()
        with redirect_stdout(out):
            T.say_hold_strays(model, sw)                        # what the search's own run calls
        self.assertEqual(out.getvalue().count("no library in the config"), 1)
        self.assertIn("is set for old,", out.getvalue())
        self.assertIn("To end this message, take the old name out of sweep.hold_hdr and sweep.hold_lossless", out.getvalue())
        h = S.sweep_pace_cell(sw, libs=["bravo"], strays=["old"])
        self.assertIn("there is no library called old: it holds nothing", h)
        self.assertIn("To end this message, take the old name out of", h)
        self.assertNotIn("no library called", S.sweep_pace_cell(sw, libs=["bravo"]))

    def test_the_search_box_finds_it(self):
        for q in ("hdr", "hold files with HDR", "lossless sound", "truehd"):
            self.assertIn("/settings?tab=schedule&open=sweep#hold-files", [u for _t, u in S.jump_match(q)], q)

    def test_the_config_check(self):
        for k in ("hold_hdr", "hold_lossless"):
            self.assertIn(k, T.KNOWN_SWEEP_KEYS)
            T.sweep_extras_check({"sweep": {k: {"radarr-4k": True, "radarr": False, "_why": "x"}}})
            for bad in (True, [], {"radarr": 1}, {"radarr": "true"}, {"a b": True}):
                with self.assertRaises(T.Abort, msg=repr(bad)), redirect_stdout(io.StringIO()):
                    T.sweep_extras_check({"sweep": {k: bad}})

    def test_the_held_list_offers_no_allow_and_says_where_to_change_it(self):
        r = {"instance": "radarr", "id": 3, "title": "Barbershop", "guard": "hdr", "files_fp": "0" * 12, "files_n": 1,
             "files_names": ["a.mkv"], "why": "it has HDR, which you hold for this library (sweep.hold_hdr)"}
        kw = S.held_fix_row("radarr", {"radarr": {"app": "radarr", "mode": "tiered"}}, r)
        both = S.held_fix_row("radarr", {"radarr": {"app": "radarr", "mode": "tiered"}}, dict(
            r, guard="handpicked", holds=[["handpicked", "its file was picked by hand"], ["hdr", r["why"]]]))
        self.assertEqual((both["acts"], both["fix"]), ([], S.HELD_FIX_CHOICE_MORE))
        self.assertEqual((kw["acts"], kw["fix"], kw["detail"]), ([], S.HELD_FIX_CHOICE, "Held: it has HDR, which you hold for this library"))

    def test_the_versions_that_refuse_the_keys_are_told(self):
        with open(os.path.join(os.path.dirname(HERE), "docs", "install.md"), encoding="utf-8") as fh:
            row = re.search(r"(?m)^\| 1\.2\.8.*$", fh.read()).group(0)
        self.assertIn("`sweep.hold_hdr` and `sweep.hold_lossless`", row)


class Page(SC.Base):
    def live(self):
        with open(self.svc.config_path) as fh:
            return json.load(fh)

    def test_a_tick_saves_and_an_untick_takes_it_out(self):
        self.go()
        ck = self.set_password()
        tab = self.req("GET", "/settings?tab=schedule", self.html(ck))[1].decode()
        names = re.findall(r"name='(hold_(?:hdr|lossless)_[^']+)'( checked)?", tab)
        self.assertTrue(names)
        self.assertFalse([n for n, on in names if on])
        # on a phone a label is a flex box: its words are one item, after the switch
        field = re.search(r"<div id=hold-files>.*?</div>", tab, re.S).group(0)
        self.assertEqual(len(re.findall(r"class=sw name='hold_[^>]*> <span>(?:(?!</label>).)*hold files with[^<]*</span></label>", field)), len(names))
        self.assertIn("div.pacegrid label:has(>input.sw){flex-direction:row", S.CSS)
        name = next(n for n, _ in names if n.startswith("hold_hdr_"))
        lib, on = name[len("hold_hdr_"):], S.service_config(self.live())["jobs"]["sweep"].get("enabled")
        form = {"section": "schedule", "en_sweep": "on" if on else "", "hold_shown": "1", name: "on"}
        code, body, _ = self.req("POST", S.CONFIG_POST, self.html(ck), form)
        self.assertEqual(code, 200)
        self.assertIn("class='dlg dlg-warn'", body.decode())
        self.assertIn(f"sweep.hold_hdr.{lib}", body.decode())
        self.assertEqual(S.config_change_words(self.svc.config_path, lambda c: c.setdefault("sweep", {}).update(hold_hdr={lib: True})),
                         [f"Upgrade search: hold files with HDR, in {lib}: not set (default) → on"])
        self.svc.save_config(S.config_mutation(form, self.live())[0], "test")
        self.assertEqual(self.live()["sweep"]["hold_hdr"], {lib: True})
        self.assertIn(f"name='{name}' checked", self.req("GET", "/settings?tab=schedule", self.html(ck))[1].decode())
        form.pop(name)
        self.svc.save_config(S.config_mutation(form, self.live())[0], "test")
        self.assertNotIn("hold_hdr", self.live()["sweep"])
        self.assertIn("sweep.hold_hdr", S.form_config_paths("<input type=hidden name=section value=schedule>"))


if __name__ == "__main__":
    unittest.main()
