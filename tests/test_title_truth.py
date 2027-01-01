"""1.2.7: a title's page promises no search that won't happen, and says what Why not says; Why not finds titles with
accents and in other alphabets; Review one by one skips no card. Offline; made-up titles only.
Run: python3 -m unittest discover -s tests -v"""
import contextlib, os, sys, time, unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.dirname(HERE))
import _testenv  # noqa: E402,F401  each test starts clean (tests/_testenv.py)
import arrtool as T  # noqa: E402
import service as S  # noqa: E402
import test_adversarial as RV  # noqa: E402
import test_own_score as OS  # noqa: E402
from test_ux104_p11 import day, ep, movie, series  # noqa: E402

DAY = 86400
PROMISES = ("still looks", "upgrade search look for", "works on the rest", "keeps looking")


def words(res, ctx=None):
    return " ".join(S.title_state(res, ctx or {})["words"])


def skip(key="radarr:7:", days=30, **kw):
    return {"search": [dict({"list": "snoozed", "key": key, "next": int(time.time() + days * DAY)}, **kw)]}


class Quiet(unittest.TestCase):
    def no_promise(self, w):
        for p in PROMISES:
            self.assertNotIn(p, w)


class Missing(Quiet):
    """F9-1"""
    GONE = {"files": [], "files_total": 0}

    def test_skipped(self):
        for ctx, want in ((skip(), "skips it until "), (skip(), "press Stop skipping"),
                          (skip(next=T.SNOOZE_FOREVER), "skips it until you press Stop skipping"),
                          (skip(loop_rest="A > B"), "rests it until "),
                          (skip(loop_rest="A > B", next=T.SNOOZE_FOREVER), "Stop skipping")):
            res = movie(**self.GONE)
            w = words(res, ctx)
            self.assertIn(want, w)
            self.assertIn("Radarr looks for it on its own", w)
            self.no_promise(w)
            st = S.title_state(res, ctx)
            self.assertEqual(st["key"], "missing")
            self.assertNotIn("Nothing to do", S.title_state_tail(st))
        self.assertIn("Radarr and the upgrade search look for it", words(movie(**self.GONE)))

    def test_a_series(self):
        res = series([ep(1, has=False), dict(ep(1, has=False, season=2), id=300)])
        self.assertIn("Sonarr and the upgrade search look for them", words(res))
        for key in ("sonarr:9:*", "sonarr:9:"):
            w = words(res, skip(key))
            self.assertIn("skips them until", w)
            self.no_promise(w)
        w = words(res, skip("sonarr:9:2"))
        self.assertIn("looks for them too, except for season 2", w)
        self.assertIn("The upgrade search is off", words(res, dict(skip("sonarr:9:2"), search_idle="The upgrade search is off")))
        self.assertNotIn("except for", words(res, dict(skip("sonarr:9:2"), search_idle="The upgrade search is off")))
        self.assertIn("look for them", words(res, skip("sonarr:9:7")))                  # a season that misses nothing
        both = {"search": skip("sonarr:9:1")["search"] + skip("sonarr:9:2")["search"]}
        self.assertIn("skips them until", words(res, both))
        both["search"][0]["loop_rest"] = "A > B"
        self.assertIn("skips all its missing seasons", words(res, both))

    def test_its_search_is_off(self):
        for res in (movie(lanes_off=["missing"], **self.GONE), series([ep(1, has=False)], lanes_off=["missing"])):
            w = words(res)
            self.assertIn("its “Missing” search is off", w)
            self.no_promise(w)
        self.assertIn("Radarr and the upgrade search look", words(movie(lanes_off=["x264", "own_score"], **self.GONE)))

    def test_the_why_card_names_the_button_once(self):
        t = {"instance": "radarr", "id": 7, "app": "radarr", "title": "Oak Tree", "monitored": True, "notes": [],
             "targets": [{"lane": "missing", "season": "", "reason": "no file", "skip": "skipped by you until Jan 26"}]}
        st = S.title_state(movie(**self.GONE), skip())
        h = S.why_not_sentence(t, state=st)
        self.assertEqual(h.count("Stop skipping"), 1)
        self.assertNotIn("Nothing to do", h)
        self.assertIn("Stop skipping", S.why_not_sentence(t))


class UnderTheCutoff(Quiet):
    """F9-2"""

    def res(self, score=9000, **kw):
        return movie(files=[{"id": 1, "score": score, "codec": "x265", "cutoff_unmet": True}], **kw)

    def test_a_high_score_is_not_its_target(self):
        st = S.title_state(self.res())
        w = " ".join(st["words"])
        self.assertEqual(st["key"], "below")
        self.assertIn("reaches its target (5,600), but its quality is under Bluray-1080p: the upgrade search still looks", w)
        self.assertNotIn("leaves it", w)
        self.assertIn("still looks", words(self.res(4000, profile_best=3700)))          # at its best rank too
        self.assertIn("but its quality is under Bluray-1080p: the upgrade search rests it until",
                      words(self.res(), skip(loop_rest="A > B")))
        for kw, ctx, want in (({"lanes_off": ["cutoff"]}, {}, "“Cutoff unmet” search is off"),
                              ({"protected": True}, {}, "does not search here"), ({}, skip(), "is skipped")):
            w = words(self.res(**kw), ctx)
            self.assertIn(want, w)
            self.assertIn("but its quality is under", w)
            self.no_promise(w)

    def test_the_file_row_says_it(self):
        self.assertIs(T.title_file_row({"qualityCutoffNotMet": True})["cutoff_unmet"], True)
        self.assertIs(T.title_file_row({})["cutoff_unmet"], False)


class OtherLibraries(Quiet):
    """F9-3"""

    def test_language_guards_only(self):
        for res in (movie(mode="addon"), series([ep(1, score=2500), ep(2, score=0)], mode="addon")):
            w = words(res)
            self.assertIn("on its own. The upgrade search looks here only for missing titles", w)
            self.no_promise(w)
        low = [{"score": 1300, "codec": "x264"}]
        self.assertIn("still looks", words(movie(mode="addon", files=[dict(low[0], cutoff_unmet=True)])))
        self.assertIn("still looks", words(movie(mode="addon", files=low, own_under=2000)))
        w = words(movie(mode="addon", files=low, own_under=1000))
        self.assertIn("files that score under your number (1,000)", w)
        self.no_promise(w)
        self.no_promise(words(movie(mode="addon", profile_best=5200, profile_top=5300)))
        self.assertIn("still looks", words(movie(mode="tiered", files=low)))

    def test_a_season_resting(self):
        res = series([ep(1, score=0), dict(ep(1, score=0, season=2), id=300)], mode="addon")
        self.assertNotIn("It works on the other seasons", words(res, skip("sonarr:9:2", loop_rest="A > B")))
        self.assertIn("It works on the other seasons", words(dict(res, mode="tiered"), skip("sonarr:9:2", loop_rest="A > B")))

    def test_a_ladder_of_its_own(self):
        for res in (movie(mode="ladder"), movie(mode="ladder", files=[], files_total=0),
                    series([ep(1, score=2500), ep(2, score=0)], mode="ladder"), series([ep(1, has=False)], mode="ladder")):
            w = words(res)
            self.assertIn("a ladder of its own, so this tool does not search here", w)
            self.assertNotIn("Read only", w)
            self.no_promise(w)

    def test_why_not(self):
        t = {"instance": "radarr", "id": 7, "title": "Oak Tree", "monitored": True, "notes": [], "targets": [],
             "verdict": "not a sweep target: nothing to upgrade or fetch under the current rules"}
        h = S.why_not_sentence(dict(t, mode="addon"))
        self.assertIn("Language guards only, where the upgrade search looks only for missing titles", h)
        self.assertNotIn("already meets your rules", h)
        self.assertIn("already meets your rules", S.why_not_sentence(dict(t, mode="tiered")))


class KindsOff(Quiet):
    def test_movie(self):
        for codec, lane, name in (("x264", "x264", "x264 files"), ("x265", "cf_score", "x265 below its best rank")):
            f = [{"score": 1300, "codec": codec}]
            w = words(movie(files=f, lanes_off=[lane]))
            self.assertIn(f"its “{name}” search is off", w)
            self.no_promise(w)
            self.assertIn("still looks", words(movie(files=f, lanes_off=["missing", "hdr"])))
            self.assertIn("still looks", words(movie(files=[dict(f[0], cutoff_unmet=True)], lanes_off=[lane])))

    def test_series(self):
        res = series([ep(1, score=2500), ep(2, score=0), ep(3, has=False)])
        self.no_promise(words(dict(res, lanes_off=["x264", "cf_score", "missing"])))
        w = words(dict(res, lanes_off=["missing"]))
        self.assertIn("works on the rest. Its “Missing” search is off", w)
        self.assertNotIn("search is off", words(dict(res, lanes_off=["hdr", "badfile", "own_score"])))


class SameAnswer(RV.Base, Quiet):
    """the whole way: one read of the title, Why not's verdict and the page's words side by side"""

    def setUp(self):
        super().setUp()
        self.model.c["sweep"] = {"skip_keep": True, "skip_specials": True}
        next(f for f in self.radarr.files if f["movieId"] == 1)["mediaInfo"]["audioCodec"] = "AC3"  # lossy sound: a lossless one waits for its Lossless copy (1.2.7)

    def look(self):
        r = T.title_info(self.model, "radarr", self.radarr, "radarr", 1, why=True)
        return r, r["why_not"]["titles"][0]["verdict"], words(r)

    def test_an_x264_movie(self):
        r, v, w = self.look()
        self.assertIn("due in the x264 lane", v)
        self.assertEqual([(x["lane"], x["skip"]) for x in r["search"]["rows"]], [("x264", "")])
        self.assertNotIn("leaves it out", w)
        self.model.c["sweep"]["lanes"] = {"x264": 0}
        r, v, w = self.look()
        self.assertIn("x264", r["lanes_off"])
        self.assertIn("lane, which is off", v)
        self.no_promise(w)

    def test_a_missing_movie(self):
        it = next(m for m in self.radarr.items if m["id"] == 1)
        it.update(hasFile=False, movieFile=None, isAvailable=True, status="released")
        self.radarr.files = [f for f in getattr(self.radarr, "files", []) or [] if f.get("movieId") != 1]
        r, v, w = self.look()
        self.assertFalse(r["files"])
        self.assertIn("due in the missing lane", v)
        self.assertIn("Radarr and the upgrade search look for it", w)
        self.model.c["sweep"]["lanes"] = {"missing": 0}
        r, v, w = self.look()
        self.assertIn("missing lane, which is off", v)
        self.assertIn("“Missing” search is off", w)

    def test_the_owners_number(self):
        self.model.c["sweep"].update(own_score_under={"radarr": 900}, lanes={"own_score": 2})
        self.assertNotIn("own_under", self.look()[0])                      # a Managed library: never searched by it
        self.model.c["instances"]["radarr"]["mode"] = "addon"
        self.assertEqual(self.look()[0]["own_under"], 900)
        self.model.c["sweep"]["lanes"] = {}
        self.assertNotIn("own_under", self.look()[0])                      # off until it has a daily limit


class ThreeAnswers(RV.Base, Quiet):
    """one case at a time: the search's own plan, Why not and the page's words agree"""

    def setUp(self):
        super().setUp()
        self.sw = self.model.c["sweep"] = {}
        next(f for f in self.radarr.files if f["movieId"] == 1)["mediaInfo"]["audioCodec"] = "AC3"  # lossy sound: a lossless one waits for its Lossless copy (1.2.7)
        get = self.radarr.get
        self.radarr.get = lambda p: [{"id": 4, "label": "leave"}] if p == "/tag" else get(p)

    def answers(self, app="radarr", i=1, meta=None, ctx=None):
        """(is any row of the plan searched, now or after a wait; Why not's verdict; the page's words)"""
        arr = getattr(self, app)
        if meta is not None:
            T.write_json_atomic(T.state_path(self.model, "sweep-meta.json"),
                                dict(meta, _data_sha=self.model.tool_info().get("data_sha")))
        with open(os.devnull, "w") as null, contextlib.redirect_stdout(null):
            plan = T.sweep_plan(self.model, {app: self.clients[app]}, self.sw, dict(meta or {}), {})
            r = T.title_info(self.model, app, arr, app, i, why=True)
            quick = T.title_info(self.model, app, arr, app, i)
        rows = [x for v in plan.values() for x in v if x["id"] == i]
        self.assertEqual(sorted((x["lane"], x["season"], x["skip"]) for x in rows),
                         sorted((x["lane"], x["season"], x["skip"]) for x in r["search"]["rows"]))
        self.assertEqual(words(r, ctx), words(quick, ctx))                  # the page as it opens, without Why not
        return [x["skip"] for x in rows], r["why_not"]["titles"][0]["verdict"], words(r, ctx)

    def gone(self, **kw):
        it = next(m for m in self.radarr.items if m["id"] == 1)
        it.update(dict(hasFile=False, movieFile=None, isAvailable=True, status="released"), **kw)
        self.radarr.files = [f for f in self.radarr.files if f.get("movieId") != 1]
        self.radarr.wanted_missing_records = [it]
        return it

    def file(self, i=1, **kw):
        f = next(f for f in self.radarr.files if f["movieId"] == i)
        f.update(kw)
        return f

    def test_empty_searches_are_only_advice(self):
        self.gone()
        ctx = {"search": [{"list": "give_up", "key": "radarr:1:", "streak": 6}]}
        skips, v, w = self.answers(meta={"radarr:1:": {"streak": 6, "next": 0}}, ctx=ctx)
        self.assertEqual(skips, [""])
        self.assertIn("due in the missing lane", v)
        self.assertIn("Radarr and the upgrade search look for it", w)
        self.assertIn("Its last 6 searches for it found nothing.", w)
        end = time.time() + 20 * DAY
        skips, v, w = self.answers(meta={"radarr:1:": {"streak": 6, "next": end}}, ctx=ctx)
        self.assertIn("resting until", skips[0])
        self.assertIn("resting until", v)
        self.assertIn(f"found nothing, so it rests until {S._date(end)}.", w)
        self.assertNotIn("stopped trying", w)

    def test_a_history_never_read_holds_nothing_on_the_page(self):
        """the sweep reads it before it plans; the page as it opens doesn't, and says no hold it can't know"""
        self.file(customFormatScore=100)
        r = T.title_info(self.model, "radarr", self.radarr, "radarr", 1)
        self.assertFalse(os.path.exists(T.state_path(self.model, T.PROV_FILE)))
        self.assertEqual([(x["lane"], x["skip"], x["guard"]) for x in r["search"]["rows"]], [("x264", "", None)])
        self.assertIn("still looks", words(r))

    def test_a_file_too(self):
        end = time.time() + 20 * DAY
        self.file(customFormatScore=100)
        ctx = {"search": [{"list": "give_up", "key": "radarr:1:", "streak": 6}]}
        for nxt, more in ((0, "found nothing."), (end, "so it rests until")):
            _s, _v, w = self.answers(meta={"radarr:1:": {"streak": 6, "next": nxt}}, ctx=ctx)
            self.assertIn("still looks", w)
            self.assertIn(more, w)
            self.assertNotIn("stopped trying", w)

    def test_an_x264_file_at_its_target_under_the_cutoff(self):
        until = next(p for p in self.radarr.profiles if p["id"] == 1)["cutoffFormatScore"]
        f = self.file(customFormatScore=until + 100, qualityCutoffNotMet=True)
        self.radarr.wanted_cutoff_records = [dict(next(m for m in self.radarr.items if m["id"] == 1), movieFile=f)]
        skips, v, w = self.answers()
        self.assertEqual(skips, [""])                       # 1.2.9 (136): the cutoff lane searches it
        self.assertIn("still looks", w)
        self.sw["lanes"] = {"cutoff": 0}                    # that lane off: held, as before
        skips, v, w = self.answers()
        self.assertTrue(skips[0].startswith("held: its file"), skips)
        self.assertIn("held", v)
        self.assertIn("The upgrade search isn't looking", w)
        self.assertIn("Radarr still grabs better releases", w)
        self.no_promise(w)
        self.sw["lanes"] = {"x264": 0}
        skips, v, w = self.answers()
        self.assertEqual(skips, [""])
        self.assertIn("still looks", w)

    def test_a_missing_movie_the_settings_leave_out(self):
        self.gone(tags=[4], digitalRelease=time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(time.time() - DAY)))
        self.assertIn("the upgrade search look for it", self.answers()[2])
        for sw, want in (({"exclude_tags": ["leave"]}, "a tag that the upgrade search skips"),
                         ({"include_tags": ["other"]}, "none of the tags the upgrade search asks for"),
                         ({"lane_exclude_tags": {"missing": ["leave"]}}, "a tag that this kind of search skips"),
                         ({"release_grace_days": 5}, "released in the last 5 day(s)")):
            self.sw.clear()
            self.sw.update(sw)
            skips, v, w = self.answers()
            self.assertEqual(skips, [], sw)
            self.assertNotIn("due in", v)
            self.assertIn("The upgrade search leaves it out", w)
            self.assertIn(want, w)
            self.no_promise(w)

    def test_a_tag_on_a_title_with_a_file(self):
        self.file(customFormatScore=100)
        next(m for m in self.radarr.items if m["id"] == 1)["tags"] = [4]
        self.assertIn("still looks", self.answers()[2])
        self.sw["exclude_tags"] = ["leave"]
        skips, v, w = self.answers()
        self.assertEqual(skips, [])
        self.assertIn("a tag that the upgrade search skips", w)
        self.no_promise(w)

    def test_a_missing_title_in_a_keep_profile(self):
        prof = dict(next(p for p in self.radarr.profiles if p["id"] == 1), id=77, name=RV.KEEP, upgradeAllowed=False)
        self.assertEqual(T.variant_of(prof["name"]), "Keep")
        self.radarr.profiles.append(prof)
        self.gone(qualityProfileId=77)
        skips, v, w = self.answers()
        self.assertEqual(skips, [""])
        self.assertIn("due in the missing lane", v)
        for skip, allowed in ((True, False), (False, True)):    # 1.3.0: with upgrades on, also with skip_keep off
            self.sw["skip_keep"] = skip
            prof["upgradeAllowed"] = allowed
            skips, v, w = self.answers()
            self.assertEqual(skips, [])
            self.assertNotIn("due", v)
            self.assertIn("Keep", w)
            self.no_promise(w)

    def show(self, *eps):
        """series 3 with these episodes: (season, has a file)"""
        out = [{"id": 300 + k, "seriesId": 3, "seasonNumber": sn, "episodeNumber": k + 1, "title": f"Part {k}", "monitored": True,
                "hasFile": False, "episodeFileId": 0, "airDateUtc": "2020-01-01T00:00:00Z"} for k, sn in enumerate(eps)]
        self.sonarr.episodes = out
        self.sonarr.wanted_missing_records = [dict(e, series=next(s for s in self.sonarr.items if s["id"] == 3)) for e in out]

    def test_only_specials_are_missing(self):
        self.show(0, 0)
        self.assertIn("upgrade search look for them", self.answers("sonarr", 3)[2])
        self.sw["skip_specials"] = True
        skips, v, w = self.answers("sonarr", 3)
        self.assertEqual(skips, [])
        self.assertIn("the upgrade search skips specials", w)
        self.no_promise(w)
        self.show(0, 1)
        skips, v, w = self.answers("sonarr", 3)
        self.assertEqual(skips, [""])
        self.assertIn("looks for them too, except for season 0", w)

    def test_a_season_with_no_search_coming_is_named(self):
        """words only: what the plan's rows say, on a series with files"""
        eps = [ep(1, score=2500), ep(2, score=0), dict(ep(1, score=0, season=2), id=300)]
        row = {"lane": "x264", "season": 1, "skip": "", "streak": 0, "next": None}
        for r, left, want in (
                ([row], ["season 2: not monitored in Sonarr"], "works on some of the rest, not on season 2 (Why not? says why)"),
                ([row, dict(row, season=2, skip="held: hand-picked")], [], "works on some of the rest, not on season 2"),
                ([row, dict(row, season=2, skip="searched in the last 30 days")], [], "works on the rest."),
                ([], ["season 2: not monitored in Sonarr"], "The upgrade search leaves them out (Why not? says why)."),
                ([], ["it has a tag in sweep.exclude_tags"], "leaves them out: it has a tag that the upgrade search skips"),
                ([], ["season 1: not monitored in Sonarr", "season 2: not monitored in Sonarr"],
                 "leaves them out: their season isn't monitored in Sonarr.")):
            w = words(series(eps, search={"rows": r, "left": left}))
            self.assertIn(want, w)
        w = words(series(eps, search={"error": True}))
        self.assertIn("couldn't be read just now", w)
        self.no_promise(w)

    def test_a_gain_under_the_smallest_one(self):
        R = T.Builder(self.model, "radarr").build()
        for p in self.radarr.profiles:
            for fi in p["formatItems"]:
                if fi["name"] == "x265 Prof":
                    fi["score"] = 5200
        self.assertTrue(R["tier_cf"])
        self.file(2, customFormatScore=5000)
        # not in a Lossless copy: with an x265 file it would wait to leave it, and the search leaves it alone (1.3.1)
        next(m for m in self.radarr.items if m["id"] == 2)["qualityProfileId"] = 1
        self.sw["cf_score_min_gain"] = 100
        self.assertIn("still looks", self.answers(i=2)[2])
        self.sw["cf_score_min_gain"] = 500
        skips, v, w = self.answers(i=2)
        self.assertEqual(skips, [])
        self.assertIn("under the smallest gain it searches for, 500", w)
        self.no_promise(w)


class ReadOnlyLibrary(RV.Base, Quiet):
    """one in sweep.protected_libraries: Why not open or not, the page says what the plan does"""

    def test_a_file_under_the_cutoff(self):
        self.model.c["instances"]["radarr"]["mode"] = "protect"
        sw = self.model.c["sweep"] = {"protected_libraries": ["radarr"]}
        f = next(f for f in self.radarr.files if f["movieId"] == 1)
        f.update(customFormatScore=100, qualityCutoffNotMet=True)
        self.radarr.wanted_cutoff_records = [next(m for m in self.radarr.items if m["id"] == 1)]
        for planned in (False, True):
            if planned:
                with OS.RV_quiet():
                    plan = T.sweep_plan(self.model, {"radarr": self.clients["radarr"]}, sw, {}, {})
                self.assertEqual([r["skip"] for r in plan["cutoff"] if r["id"] == 1], [""])
                self.assertTrue(T.load_provenance(self.model).get("radarr"))
            said = []
            for why in (False, True):
                with OS.RV_quiet():
                    r = T.title_info(self.model, "radarr", self.radarr, "radarr", 1, why=why)
                self.assertEqual([(x["lane"], x["skip"]) for x in r["search"]["rows"]], [("cutoff", "")], (planned, why))
                said.append(words(r, {"sweep_protected": True}))
            self.assertEqual(said[0], said[1])
            self.assertIn("still looks", said[0])


class YourNumber(OS.OwnBase, Quiet):
    """the owner's own number, where the search by it leaves the library or the file out"""

    def look(self, arr):
        self.model.c["sweep"] = sw = {"own_score_under": {self.LIB: 1600}, "lanes": {"own_score": 5}}
        with OS.RV_quiet():
            plan = T.sweep_plan(self.model, self.lib(arr), sw, {}, {})
            r = T.title_info(self.model, self.LIB, arr, "radarr", 1, why=True)
        return plan.get("own_score") or [], r["why_not"]["titles"][0]["verdict"], words(r)

    def arr(self, **kw):
        a = OS.OwnArr("radarr", [OS.movie(1)], [OS.mfile(1, 100)], history=OS.grab(1, 100), **kw)
        get = a.get
        a.get = lambda p: ([] if p.startswith(("/history/movie", "/queue", "/collection")) else get(p))
        return a

    def test_searched(self):
        rows, _v, w = self.look(self.arr())
        self.assertEqual([r["skip"] for r in rows], [""])
        self.assertIn("still looks", w)

    def test_left_out(self):
        a = self.arr()
        a.naming = dict(a.naming, standardMovieFormat="{Movie Title}")
        b = self.arr(profiles=[OS.profile(until=1000)])
        c = self.arr(profiles=[OS.profile(upgradeAllowed=False)])
        for arr, want in ((a, "file names don't keep the release group"), (b, "the number is above the profile's until score"),
                          (c, "its profile")):
            rows, v, w = self.look(arr)
            self.assertFalse([r for r in rows if not r["skip"]], want)
            self.assertNotIn("due in", v)
            self.assertIn(want, w)
            self.no_promise(w)


class Names(unittest.TestCase):
    """F9-4"""
    ITEMS = [{"title": t, "year": y} for t, y in (
        ("Forêt", 2001), ("Straße", 1994), ("Сосна", 1997), ("Ёлка", 1999), ("森の家", 2001), ("Oak Five", 2011), ("Oak Five", 2020),
        ("Elm 2049", 2017), ("2012", 2009), ("!!!", 2020))]

    def find(self, q):
        return [(x["title"], x["year"]) for x in T.match_titles(self.ITEMS, q)]

    def test_accents_and_alphabets(self):
        for q, want in (("Foret", "Forêt"), ("FORÊT", "Forêt"), ("Fore\u0302t (2001)", "Forêt"), ("strasse", "Straße"),
                        ("Сосна", "Сосна"), ("сосна (1997)", "Сосна"), ("елка", "Ёлка"), ("森の家", "森の家"), ("森", "森の家")):
            self.assertEqual([t for t, _y in self.find(q)], [want], q)
        self.assertEqual(self.find("???"), [])

    def test_a_year_without_brackets(self):
        self.assertEqual(self.find("Oak Five 2011"), [("Oak Five", 2011)])
        self.assertEqual(self.find("Oak Five, 2020"), [("Oak Five", 2020)])
        self.assertEqual(self.find("Oak Five 1999"), [])
        self.assertEqual(self.find("Elm 2049"), [("Elm 2049", 2017)])      # the number is its name
        self.assertEqual(self.find("2012"), [("2012", 2009)])
        self.assertEqual(self.find("Сосна 1997"), [("Сосна", 1997)])

    def test_no_match_links_find(self):
        h = S.render_why_not({"query": "Oak & Ash", "titles": []}, "Oak & Ash")
        self.assertIn("No movie or series matches", h)
        self.assertRegex(h, r"href='/find\?q=Oak(\+|%20)%26(\+|%20)Ash'>Find it →</a>")


def rows(n):
    return [{"id": f"hdr:T{k}", "area": "hdr", "what": f"T{k}", "library": "radarr", "detail": "", "fix": "x", "ignored": None,
             "link": None, "cmd": None, "new": False} for k in range(n)]


class Review(unittest.TestCase):
    """F2-2: Next goes on from the card it is on, though the list got shorter"""

    def link(self, h, word):
        m = [x for x in h.split("<a class=") if word in x.split("</a>")[0]]
        q = m[0].split("href='")[1].split("'")[0].replace("&amp;", "&").split("?")[1]
        return dict(p.split("=") for p in q.split("&"))

    def card(self, items, q):
        h = S.render_fix_review(items, "hdr", int(q.get("i", 0)), done=q.get("done") == "1", after=q.get("after", ""),
                                before=q.get("before", ""))
        return h.split("<h3>")[1].split("</h3>")[0].strip() if "<h3>" in h else "end"

    def test_hide_then_next(self):
        items = rows(4)
        for at, stay, hid in ((0, "T1", "T1"), (1, "T2", "T2"), (3, "end", "end")):
            nxt = self.link(S.render_fix_review(items, "hdr", at), "Done" if at == 3 else "Next")
            self.assertIn(stay, self.card(items, nxt))                         # nothing hidden: one on
            self.assertIn(hid, self.card(items[:at] + items[at + 1:], nxt))    # it left the list: still the next one
        nxt = self.link(S.render_fix_review(items, "hdr", 2), "Next")
        self.assertIn("T3", self.card(items[1:], nxt))                         # a card before it left

    def test_previous(self):
        items = rows(4)
        prev = self.link(S.render_fix_review(items, "hdr", 2), "Previous")
        self.assertIn("T1", self.card(items, prev))
        self.assertIn("T1", self.card(items[1:], prev))

    def test_no_title_in_the_address(self):
        self.assertNotIn("T1", str(self.link(S.render_fix_review(rows(3), "hdr", 1), "Next")))


class SmallFiles(unittest.TestCase):
    """C7-3"""
    LIBS = {"radarr": {"app": "radarr", "mode": "tiered", "small_files": True}}
    OV = {"radarr": ["Keep", "Efficient"]}

    def test_no_efficient_there(self):
        skip_ = S.small_files_skip("radarr", self.LIBS)
        back = "/title?lib=radarr&id=7"
        for kw in ({}, {"back": back}):
            h = S.overlay_buttons(self.OV, "radarr", 7, "Oak Tree", 2020, skip=skip_, **kw)
            self.assertIn("Keep this copy", h)
            self.assertNotIn("Efficient", h)
            self.assertIn("Efficient", S.overlay_buttons(self.OV, "radarr", 7, "Oak Tree", 2020, **kw))
        h = S.overlay_buttons(self.OV, "radarr", 7, back=back, current=["Efficient"], skip=skip_)
        self.assertIn("Stage: Standard", h)                                    # the way back stays
        h = S.overlay_buttons(self.OV, "radarr", 7, back=back, staged=["Efficient"], skip=skip_)
        self.assertIn("waiting on Changes", h)
        self.assertEqual(S.small_files_skip("radarr", {"radarr": {"mode": "tiered"}}), ())

    def test_the_pages(self):
        h = S.render_title(movie(), {}, libs=self.LIBS, ov=self.OV)
        self.assertIn("Stage: Keep this copy", h)
        self.assertNotIn("Stage: Efficient", h)
        self.assertIn("Stage: Efficient", S.render_title(movie(), {}, libs={"radarr": {"app": "radarr"}}, ov=self.OV))
        t = {"instance": "radarr", "id": 7, "app": "radarr", "title": "Oak Tree", "year": 2020, "monitored": True, "notes": [],
             "targets": []}
        self.assertNotIn("Efficient", S.why_not_card(t, self.LIBS, self.OV, "/x"))
        self.assertIn("Efficient", S.why_not_card(t, {"radarr": {"app": "radarr"}}, self.OV, "/x"))
        self.assertEqual(S.variant_unavailable("radarr", "Efficient", self.LIBS, self.OV)[3], "Smallest files already goes further")
        self.assertIsNone(S.variant_unavailable("radarr", "Keep", self.LIBS, self.OV))


if __name__ == "__main__":
    unittest.main()
