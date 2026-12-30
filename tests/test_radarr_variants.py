"""1.1.1 (plan Phase B item 1): Keep and Efficient on Radarr. A Radarr library whose features list Keep and/or
Efficient gets those profile copies, built and scored as Sonarr's; overlay.json's lists resolve movies by tmdbId
(title + year as the fallback) and only add (a movie Radarr holds in Keep/Efficient stays; "Standard" is the way out;
an unresolved entry fails closed). With Lossless on too: a movie named in Keep or Efficient goes there even with a
lossless x264 file, and the Lossless moves never take a movie out of Keep or Efficient. Offline.
Run: python3 -m unittest tests.test_radarr_variants -v"""
import copy, gzip, json, os, re, sys, unittest
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.dirname(HERE))
import _testenv  # noqa: E402,F401  each test starts clean (tests/_testenv.py)
import arrtool as T  # noqa: E402
import service as S  # noqa: E402
import test_adversarial as RV  # noqa: E402
import test_monitor_review as MR  # noqa: E402

BASE = "1080p"
KEEP = BASE + T.SEP + "Keep"
EFF = BASE + T.SEP + "Efficient"
LL = BASE + T.SEP + "Lossless"
# the fixture's movies: Fast Five (1, x264 + DTS-HD MA: lossless) and Barbershop (3, x264 AC3) on '1080p',
# Hacksaw Ridge (2, x265 EAC3) on the Lossless copy
FAST, HACK, BARB = 1, 2, 3
TMDB = {FAST: 51497, HACK: 324786, BARB: 10719}


class RadarrVariants(RV.Base):
    variants = ["Lossless", "Keep", "Efficient"]

    def setUp(self):
        super().setUp()
        self.model.c["instances"]["radarr"]["features"]["variants"] = list(self.variants)
        for mv in self.radarr.items:
            mv["tmdbId"] = TMDB[mv["id"]]
        self.set_overlay({})

    def set_overlay(self, lists):
        self.model.o = {"schema": 1, "instances": {"sonarr": copy.deepcopy(
            {"variants": {"Keep": [{"title": "Example Keep Show", "year": 2002}],
                          "Efficient": [{"title": "Example Sitcom", "year": 1999}]}}),
            "radarr": {"variants": lists}}}

    def entry(self, mid, **kw):
        mv = next(m for m in self.radarr.items if m["id"] == mid)
        return dict({"title": mv["title"], "year": mv["year"], "tmdbId": mv["tmdbId"]}, **kw)

    def add_profile(self, pid, name, **kw):
        p = copy.deepcopy(self.radarr.profiles[0])
        p.update(id=pid, name=name, **kw)
        self.radarr.profiles.append(p)
        return pid

    def put_in(self, mid, pid):
        next(m for m in self.radarr.items if m["id"] == mid)["qualityProfileId"] = pid

    def radarr_plan(self):
        path, plan, out = self.plan()
        ops = plan["instances"]["radarr"]["ops"]
        return path, ops, {m["id"]: m["to"] for m in ops["moves"]}, out


class BuildAndScore(RadarrVariants):
    def test_keep_and_efficient_copies_built_scored_and_verified(self):
        self.set_overlay({"Keep": [self.entry(BARB)], "Efficient": [self.entry(HACK)]})
        path, ops, to, out = self.radarr_plan()
        self.assertEqual(to, {FAST: LL, HACK: EFF, BARB: KEEP})
        self.assertEqual({(p["name"], p["variant"]) for p in ops["profile_create"]},
                         {(KEEP, "Keep"), (EFF, "Efficient")})
        self.assertIn("MOVE", out)
        rc, out = self.run_cmd(T.cmd_apply, planfile=path)
        self.assertEqual(rc, 0, out)
        R = T.Builder(self.model, "radarr").build()
        self.assertEqual(T.invariants(self.model, "radarr", R, self.radarr.cfs, self.radarr.profiles), [])
        by = {p["name"]: p for p in self.radarr.profiles}
        self.assertIs(by[KEEP]["upgradeAllowed"], False)                          # Keep turns upgrades off
        self.assertIsNot(by[EFF]["upgradeAllowed"], False)
        eff = {fi["name"]: fi["score"] for fi in by[EFF]["formatItems"]}
        for cf, want in T.Builder(self.model, "radarr").variant_scores(R, "Efficient")[0].items():
            if cf in eff:
                self.assertEqual(eff[cf], want, cf)
        self.assertEqual(eff[R["tier_cf"]["compact"]], 2200)
        if "megusta" in R["tier_cf"]:                                          # built on Sonarr only today
            self.assertEqual(eff[R["tier_cf"]["megusta"]], 2200)
        self.assertEqual(by[EFF]["cutoffFormatScore"], 2200)
        self.assertFalse(T.plan_turns_upgrades_on(dict(R, upgrades_on=[BASE]), KEEP))
        self.assertTrue(T.plan_turns_upgrades_on(dict(R, upgrades_on=[BASE]), EFF))
        where = {m["id"]: m["qualityProfileId"] for m in self.radarr.items}
        self.assertEqual(where[BARB], by[KEEP]["id"])
        self.assertEqual(where[HACK], by[EFF]["id"])
        self.assertEqual(where[FAST], by[LL]["id"])
        # a second plan is empty: the Lossless moves leave the Keep and Efficient movies where they are
        ops, _ = T.plan_instance(self.model, "radarr", "radarr", T.read_live(self.radarr, "radarr"))
        self.assertEqual(T.count_ops(ops), 0, T.describe(ops))
        rc, out = self.run_cmd(T.cmd_verify)
        self.assertEqual(rc, 0, out)

    def test_only_keep_listed_builds_no_efficient_copy(self):
        self.model.c["instances"]["radarr"]["features"]["variants"] = ["Keep"]
        self.set_overlay({"Keep": [self.entry(BARB)], "Efficient": [self.entry(HACK)]})
        _, ops, to, _ = self.radarr_plan()
        self.assertEqual(to, {BARB: KEEP})               # no Lossless moves, and Efficient isn't this library's
        self.assertEqual([p["name"] for p in ops["profile_create"]], [KEEP])


class Resolve(RadarrVariants):
    def test_by_tmdb_id_then_title_and_year(self):
        items = self.radarr.get("/movie")
        self.set_overlay({"Keep": [{"title": "Barbershop: Renamed", "year": 1990, "tmdbId": TMDB[BARB]}],
                          "Efficient": [{"title": "Hacksaw Ridge", "year": 2016}]})
        want, unresolved = T.resolve_overlay(self.model, "radarr", items, "radarr")
        self.assertEqual((want, unresolved), ({BARB: "Keep", HACK: "Efficient"}, []))
        # a TVDB id means nothing to Radarr: the title decides
        self.set_overlay({"Keep": [{"title": "Nope", "year": 2001, "tvdbId": TMDB[BARB]}]})
        self.assertEqual(T.resolve_overlay(self.model, "radarr", items, "radarr"), ({}, ["Nope (2001)"]))

    def test_a_title_in_two_lists(self):
        """1.2.10 (H5-3): the page's press has the id; an entry written by hand without one doesn't undo it"""
        items, by_hand = self.radarr.get("/movie"), {"title": "Barbershop"}
        for lists, want in (({"Keep": [self.entry(BARB)], "Efficient": [by_hand]}, "Keep"),
                            ({"Efficient": [by_hand], "Keep": [self.entry(BARB)]}, "Keep"),
                            ({"Efficient": [self.entry(BARB)], "Keep": [by_hand]}, "Keep"),   # as before: never out of Keep
                            ({"Keep": [by_hand], "Efficient": [by_hand]}, "Efficient"),                      # as before
                            ({"Keep": [self.entry(BARB)], "Efficient": [self.entry(BARB)]}, "Efficient")):
            self.set_overlay(lists)
            twice = {}
            self.assertEqual(T.resolve_overlay(self.model, "radarr", items, "radarr", twice), ({BARB: want}, []))
            self.assertEqual([(sorted(a), b) for a, b in twice.values()], [(["Efficient", "Keep"], want)])
            _, ops, to, _ = self.radarr_plan()
            self.assertEqual(to[BARB], KEEP if want == "Keep" else EFF)
            (note,) = [n for n in ops["notes"] if "more than one list" in n]
            self.assertTrue(note.startswith("Barbershop (") and note.endswith(f"{want} is used"), note)
        self.set_overlay({"Keep": [self.entry(BARB)], "Efficient": [self.entry(HACK)]})
        self.assertFalse([n for n in self.radarr_plan()[1]["notes"] if "more than one list" in n])

    def test_two_titles_of_one_name(self):
        """a remake a year later: the entry of the other one stays its own"""
        items = [{"id": 1, "title": "Twin", "year": 2020, "tmdbId": 11}, {"id": 2, "title": "Twin", "year": 2021, "tmdbId": 12}]
        self.set_overlay({"Efficient": [{"title": "Twin", "year": 2020}], "Keep": [{"title": "Twin", "year": 2021, "tmdbId": 12}]})
        twice = {}
        self.assertEqual(T.resolve_overlay(self.model, "radarr", items, "radarr", twice), ({1: "Efficient", 2: "Keep"}, []))
        self.assertEqual(twice, {})

    def test_overlay_pin_leaves_a_title_in_two_lists(self):
        """with an id on both, the order of the file would decide again"""
        self.set_overlay({"Keep": [self.entry(BARB)], "Efficient": [{"title": "Barbershop"}, {"title": "Hacksaw Ridge", "year": 2016}]})
        rc, out = self.run_cmd(T.cmd_overlay_pin, apply=False)
        self.assertEqual(rc, 0, out)
        self.assertIn("radarr: in more than one list, not pinned: Barbershop (", out)
        eff = self.model.o["instances"]["radarr"]["variants"]["Efficient"]
        self.assertEqual([e.get("tmdbId") for e in eff], [None, TMDB[HACK]])

    def test_a_renamed_movie_moves_by_its_tmdb_id(self):
        self.set_overlay({"Keep": [{"title": "Old Name", "year": 1999, "tmdbId": TMDB[BARB]}]})
        _, _, to, _ = self.radarr_plan()
        self.assertEqual(to.get(BARB), KEEP)


class OnlyAdds(RadarrVariants):
    def test_movies_held_in_keep_or_efficient_stay(self):
        kid = self.add_profile(3, KEEP, upgradeAllowed=False)
        eid = self.add_profile(4, EFF, cutoffFormatScore=2200)
        self.put_in(BARB, kid)
        self.put_in(FAST, eid)                     # a lossless x264 file in Efficient: Lossless never takes it out
        self.set_overlay({"Keep": [self.entry(HACK)]})
        _, ops, to, out = self.radarr_plan()
        self.assertEqual(to, {HACK: KEEP})        # out of Lossless into Keep
        self.assertIn("2 titles stay in the Keep/Efficient profile Radarr has them in", out)
        # Efficient holds a movie and the overlay has no Efficient list: it stays because nothing names it, and
        # nothing is "suppressed" (1.1.1: only an unresolved entry holds moves back)
        self.assertNotIn("OUTBOUND MOVES SUPPRESSED", out)

    def test_standard_list_is_the_way_out(self):
        kid = self.add_profile(3, KEEP, upgradeAllowed=False)
        eid = self.add_profile(4, EFF, cutoffFormatScore=2200)
        self.put_in(BARB, kid)
        self.put_in(FAST, eid)
        self.set_overlay({"Keep": [self.entry(HACK)], "Efficient": [self.entry(HACK, title="Other", tmdbId=1)][:0],
                          "Standard": [self.entry(BARB), self.entry(FAST)]})
        # the Efficient list is empty and Efficient holds a movie: the Standard entry still takes it out (1.1.1)
        _, _, to, out = self.radarr_plan()
        self.assertNotIn("OUTBOUND MOVES SUPPRESSED", out)
        self.assertEqual(to, {HACK: KEEP, BARB: BASE, FAST: LL})
        # with an Efficient list, Fast Five leaves Efficient for its Lossless copy (its file is lossless x264)
        self.set_overlay({"Keep": [self.entry(HACK)], "Efficient": [{"title": "Somewhere", "year": 1, "tmdbId": 9}],
                          "Standard": [self.entry(BARB), self.entry(FAST)]})
        self.radarr.items.append({"id": 9, "title": "Somewhere", "year": 1, "tmdbId": 9, "qualityProfileId": 1,
                                  "monitored": True})
        _, _, to, out = self.radarr_plan()
        self.assertNotIn("OUTBOUND MOVES SUPPRESSED", out)
        self.assertEqual(to, {HACK: KEEP, BARB: BASE, FAST: LL, 9: EFF})

    def test_standard_alone_takes_a_title_out_of_keep(self):
        """an overlay with only a Standard list (no Keep list at all) moves the title it names out of Keep: the
        plan's own note says to list it under Standard, and no other note may contradict it"""
        kid = self.add_profile(3, KEEP, upgradeAllowed=False)
        self.put_in(BARB, kid)
        self.set_overlay({"Standard": [self.entry(BARB)]})
        _, _, to, out = self.radarr_plan()
        self.assertEqual(to.get(BARB), BASE)
        self.assertNotIn("OUTBOUND MOVES SUPPRESSED", out)
        self.set_overlay({"Keep": [], "Standard": [self.entry(BARB)]})       # an empty Keep list: the same
        _, _, to, out = self.radarr_plan()
        self.assertEqual(to.get(BARB), BASE)
        self.assertNotIn("OUTBOUND MOVES SUPPRESSED", out)

    def test_unresolved_entry_fails_closed(self):
        kid = self.add_profile(3, KEEP, upgradeAllowed=False)
        self.put_in(BARB, kid)
        self.set_overlay({"Keep": [{"title": "A Movie Deleted Since", "year": 1980}],
                          "Efficient": [self.entry(HACK)], "Standard": [self.entry(BARB)]})
        _, _, to, out = self.radarr_plan()
        self.assertIn("OUTBOUND MOVES SUPPRESSED (Efficient/Keep)", out)
        self.assertIn("overlay titles not found live", out)
        self.assertNotIn(BARB, to)                 # stays in Keep
        self.assertEqual(to.get(HACK), EFF)        # moves in still happen

    def test_the_plan_says_which_unlisted_titles_are_there_again(self):
        """1.3.0 (opt-1000 g): plan --unlisted, beside the changes, so Apply finds the same plan without it"""
        tmdb = next(x["tmdbId"] for x in self.radarr.items if x["id"] == BARB)
        rc, out = self.run_cmd(T.cmd_plan, unlisted=[f"radarr={tmdb},999999"])
        self.assertEqual(rc, 0, out)
        path = re.search(r"plan file: (.+)", out).group(1)
        with open(path) as fh:
            inst = json.load(fh)["instances"]["radarr"]
        self.assertEqual((inst["back"], "back" in inst["ops"]), ([tmdb], False))
        self.assertIn("note: in radarr again: 1 title staged to come off the lists", out)
        self.assertEqual(self.run_cmd(T.cmd_apply, planfile=path)[0], 0)
        self.assertNotIn("back", self.radarr_plan()[1])
        for bad in ("radarr", "radarr=", "radarr=1;2", "radarr=x", "a b=1", "radarr=1\n"):
            with self.assertRaises(T.Abort):
                T.unlisted_ids(type("A", (), {"unlisted": [bad]}))

    def test_a_first_file_between_plan_and_apply_is_no_difference(self):
        """1.2.8 (R1-1, L6-4): a deleted title on a list, a move that is held, and a movie gets its first file,
        and one the list names comes back"""
        gone = {"title": "A Movie Deleted Since", "year": 1980, "tmdbId": 999999}
        self.set_overlay({"Keep": [self.entry(BARB), gone, {"title": "Second Harbor", "year": 2021, "tmdbId": 78}]})
        self.add_profile(3, KEEP, upgradeAllowed=True, formatItems=[dict(f, score=0) for f in self.radarr.profiles[0]["formatItems"]])
        self.radarr.items.append({"id": 9, "title": "Quiet Harbor", "year": 2020, "tmdbId": 77, "qualityProfileId": 1,
                                  "monitored": True, "hasFile": False, "runtime": 130})
        self.radarr.profiles[0]["cutoffFormatScore"] += 7
        path, ops, to, _out = self.radarr_plan()
        self.assertEqual((to.get(BARB), len(ops["held_moves"]), len(ops["overlay_gone"]["entries"])), (None, 1, 2))
        self.radarr.items[-1]["hasFile"] = True
        self.radarr.files.append(dict(copy.deepcopy(next(f for f in self.radarr.files if f["movieId"] == HACK)), id=90, movieId=9))
        self.assertEqual(self.radarr_plan()[1]["overlay_gone"]["titles"], ops["overlay_gone"]["titles"] + 1)
        self.radarr.items.append({"id": 10, "title": "Second Harbor", "year": 2021, "tmdbId": 78, "qualityProfileId": 1,
                                  "monitored": True, "hasFile": False, "runtime": 130})
        self.assertIn("2 titles not moved into", self.radarr_plan()[1]["held_moves"][0])
        rc, out = self.run_cmd(T.cmd_apply, planfile=path, confirm_deletes=True)
        self.assertEqual(rc, 0, out)
        self.assertIn("APPLY OK", out)

    def test_which_entries_name_a_deleted_title(self):
        """1.2.8 (M2-1): only an id no title has, and no title of that name: the plan names them, and still blocks"""
        kid = self.add_profile(3, KEEP, upgradeAllowed=False)
        self.put_in(BARB, kid)
        gone = {"title": "A Movie Deleted Since", "year": 1980, "tmdbId": 999999}
        self.set_overlay({"Keep": [gone, {"title": "No Id Here", "year": 1981}, dict(self.entry(HACK), tmdbId=999998),
                                   {"title": "By Hand", "year": 1982, "tmdbId": "999997"}],
                          "Standard": [self.entry(BARB)]})
        _, ops, to, out = self.radarr_plan()
        self.assertIn("OUTBOUND MOVES SUPPRESSED", out)
        self.assertNotIn(BARB, to)
        got = ops["overlay_gone"]
        self.assertEqual(got["entries"], [{"list": "Keep", "title": gone["title"], "year": 1980, "id": 999999}])
        self.assertEqual((got["of"], got["titles"]), (4, len(self.radarr.items)))
        # 1.2.8 (L5-2): a rebuilt app lists its titles before their files: only those with a file count, as in the audit
        self.radarr.files = [f for f in self.radarr.files if f["movieId"] != FAST]
        self.assertEqual(self.radarr_plan()[1]["overlay_gone"]["titles"], len(self.radarr.items) - 1)


class HeldOutOfKeep(RadarrVariants):
    """1.2.8 (writes-2): a movie of the Keep list whose move there is held stays where upgrades are on"""

    def settle(self):
        for _ in range(4):
            path, _plan, out = self.plan()
            if "nothing to apply" in out:
                return
            self.assertEqual(self.run_cmd(T.cmd_apply, planfile=path, confirm_deletes=True)[0], 0)
        self.fail("the library doesn't settle")

    def rows(self):
        return [{"instance": "radarr", "app": "radarr", "id": i, "title": f"t{i}", "season": "", "lane": "missing", "gbh": 5, "gain": 9,
                 "reason": "r", "path": None, "score": 5} for i in (BARB, HACK)]

    def skips(self):
        return [r.get("to_lossless") or "" for r in T.hold_lossless(self.model, self.clients, self.rows())]

    def now(self, i):
        arr = self.radarr

        class One:
            def get(self, path):
                got = arr.get("/movie") if path.startswith("/movie/") else arr.get(path)
                return next(m for m in got if m["id"] == i) if path.startswith("/movie/") else got
        return T.left_alone_now(self.model, One(), "radarr", next(r for r in self.rows() if r["id"] == i))[0]

    def test_it_is_not_searched_and_the_check_says_so(self):
        self.settle()
        self.assertEqual((self.skips(), self.now(BARB)), (["", ""], ""))
        self.set_overlay({"Keep": [self.entry(BARB)]})
        self.add_profile(33, KEEP, upgradeAllowed=True, formatItems=[dict(f, score=0) for f in self.radarr.profiles[0]["formatItems"]])
        for why, kind, words in ((T.KEEP_OPEN_SKIP.format(to=KEEP, base=BASE), "open", "turn Upgrades Allowed off"),
                                 (T.KEEP_GONE_SKIP.format(to=KEEP), "gone", "Take that copy off")):
            with self.subTest(kind=kind):
                if kind == "gone":
                    self.model.c["instances"]["radarr"]["delete_profiles"] = [KEEP]
                    self.radarr.profiles = [p for p in self.radarr.profiles if p["id"] != 33]
                self.assertEqual((self.skips(), self.now(BARB), self.now(HACK)), ([why, ""], why, ""))
                self.assertEqual((T.keep_held(why), T.lossless_held(why)), (kind, ""))
                self.assertEqual(T.plan_skip(dict(self.rows()[0], to_lossless=why), {}, {}, None, set(), {}, 1), why)
                rc, out = self.run_cmd(T.cmd_verify)
                self.assertEqual(rc, 0, out)
                line = out.strip().splitlines()[-1]
                self.assertIn("(1 title can't move to Keep: run plan)", line)
                # queue cleaning waits too, from the file and from the line; and the drift says a move waits
                with open(T.state_path(self.model, "verified.json")) as fh:
                    ver = json.load(fh)
                self.assertEqual((ver.get("to_keep"), ver.get("to_lossless")), ({"radarr": 1}, None))
                for hold in (S.lossless_hold("", ver), S.lossless_hold(line, {})):
                    self.assertIn("removals paused: 1 title on your Keep list can't move to Keep", hold)
                    self.assertTrue(S.is_lossless_hold(hold))
                rc, out = self.run_cmd(T.cmd_drift)
                self.assertEqual(rc, 0, out)
                self.assertIn("radarr a move to Keep is held", out)       # 1.3.0: never the words of a move to Lossless
                libs = S.drift_libraries(rc, out.splitlines())
                why_q = T.not_upgrade_lib_hold("radarr", "x", T.not_upgrade_libs(type("A", (), {
                    "hold_not_upgrade": "x", "not_upgrade_libs": f"radarr={libs['radarr']}"})), "")
                self.assertIn("a title in radarr can't move to Keep", why_q)
                self.assertNotIn("Lossless", why_q)
                h = S.why_not_card({"id": BARB, "instance": "radarr", "title": "B", "year": 2002, "monitored": True,
                                    "targets": [{"lane": "x264", "skip": why}]}, {"radarr": {"app": "radarr"}}, None, "/why-not")
                self.assertIn(words, h)
                self.assertNotIn("Search now", h)

    def test_a_keep_copy_that_upgrades_nothing_holds_nobody(self):
        self.settle()
        self.set_overlay({"Keep": [self.entry(BARB)]})
        self.add_profile(33, KEEP, upgradeAllowed=False, formatItems=[dict(f, score=0) for f in self.radarr.profiles[0]["formatItems"]])
        self.assertEqual(self.skips(), ["", ""])

    def test_what_cannot_be_read_is_not_searched(self):
        self.set_overlay({"Keep": [self.entry(BARB)]})
        with mock.patch.object(T, "keep_held_ids", side_effect=RuntimeError("HTTP 502")):
            self.assertIn("couldn't be read", self.skips()[1])

    def test_the_pages_say_it_in_amber(self):
        line = "VERIFY PASSED - sweep unlocked for this exact tool/data/config. (2 titles can't move to Keep: run plan)"
        said = "2 titles on your Keep list can't move to Keep: Changes, Run plan says why. The upgrade search leaves them alone until then, " \
            "and queue cleaning's own removals are paused."
        self.assertEqual(S.verify_keep_said(line), said)
        self.assertIn(said, S.summary_text(line))
        job = {"rc": 0, "summary": line}
        self.assertIn("p-warn", S.job_pill("verify", job)[1])
        tiles = S.status_tiles({"jobs": {"verify": job}, "strip": {"verify_age_h": 1}})
        self.assertRegex(tiles if isinstance(tiles, str) else "".join(tiles), "<a class='tile warn' href='/changes#plan'[^>]*><span>Config check<")
        both = line.replace("(2 titles", "(1 movie waits to move to its Lossless copy: plan, then Apply) (2 titles") + " (empty, not searched yet: kids)"
        self.assertIn(said.replace("'", "&#x27;"), S.job_pill("verify", dict(job, summary=both))[1].replace("&#39;", "&#x27;"))
        self.assertEqual(S.verify_empty(both), ["kids"])


class LosslessPrecedence(RadarrVariants):
    def test_named_keep_wins_over_a_lossless_file(self):
        self.set_overlay({"Keep": [self.entry(FAST)]})
        _, _, to, _ = self.radarr_plan()
        self.assertEqual(to.get(FAST), KEEP)
        self.assertEqual(to.get(HACK), BASE)       # x265 in Lossless, not named: back to base, as before

    def test_named_efficient_wins_over_a_lossless_file(self):
        self.set_overlay({"Efficient": [self.entry(FAST)]})
        _, _, to, _ = self.radarr_plan()
        self.assertEqual(to.get(FAST), EFF)

    def test_a_movie_in_lossless_named_in_keep_moves_to_keep(self):
        self.put_in(FAST, 2)                       # already on the Lossless copy
        self.set_overlay({"Keep": [self.entry(FAST)]})
        _, _, to, _ = self.radarr_plan()
        self.assertEqual(to.get(FAST), KEEP)

    def test_lossless_moves_never_leave_keep_or_efficient(self):
        kid = self.add_profile(3, KEEP, upgradeAllowed=False)
        eid = self.add_profile(4, EFF, cutoffFormatScore=2200)
        self.put_in(FAST, kid)                     # lossless file, in Keep
        self.put_in(HACK, eid)                     # not lossless, in Efficient
        self.set_overlay({"Keep": [self.entry(FAST)], "Efficient": [self.entry(HACK)]})
        _, _, to, _ = self.radarr_plan()
        self.assertNotIn(FAST, to)
        self.assertNotIn(HACK, to)


class LosslessOnly(RV.Base):
    """the fixture's Radarr lists Lossless only: its moves are as before 1.1.1 and no overlay is read"""

    def test_overlay_is_not_read_without_keep_or_efficient(self):
        self.model.o["instances"]["radarr"] = {"variants": {"Keep": [{"title": "Barbershop", "year": 2002}],
                                                            "Standard": [{"title": "Gone", "year": 1}]}}
        _, plan, out = self.plan()
        to = {m["title"]: m["to"] for m in plan["instances"]["radarr"]["ops"]["moves"]}
        self.assertEqual(to, {"Fast Five (2011)": LL, "Hacksaw Ridge (2016)": BASE})
        self.assertNotIn("not found live", out)


class OtherReaders(RadarrVariants):
    """the readers that settle a Keep / Efficient title by its profile name or the overlay list work for movies"""

    def test_leaving_soon_and_watch_audit_read_the_tmdb_id(self):
        self.set_overlay({"Keep": [self.entry(BARB, title="Renamed")]})
        it = {"title": "Barbershop", "year": 2002, "tmdbId": TMDB[BARB]}
        self.assertEqual(T._overlay_variant(self.model, "radarr", "radarr", it), "Keep")
        self.assertIsNone(T._overlay_variant(self.model, "radarr", "radarr", dict(it, tmdbId=1)))
        # in two lists, Efficient first (1.2.10): what asks before a delete hears Keep
        self.set_overlay({"Efficient": [self.entry(BARB)], "Keep": [{"title": "Barbershop"}]})
        self.assertEqual([T._overlay_variant(self.model, "radarr", "radarr", it, any_keep=k) for k in (False, True)], ["Efficient", "Keep"])

    def test_the_plan_counts_the_titles_it_does_not_name(self):
        for i in range(20, 31):
            self.radarr.items.append(dict(self.radarr.items[0], id=i, title=f"Made Up {i}", tmdbId=9000 + i))
        two = [self.entry(i) for i in range(20, 31)]
        self.set_overlay({"Keep": two, "Efficient": two})
        notes = [n for n in self.radarr_plan()[1]["notes"] if "more than one list" in n]
        self.assertEqual((len(notes), notes[-1]), (9, "3 more titles are in more than one list of overlay.json"))

    def test_upgrade_search_skips_keep_and_efficient_at_its_until(self):
        kid = self.add_profile(3, KEEP, upgradeAllowed=False)
        eid = self.add_profile(4, EFF, cutoffFormatScore=2200)
        R = T.Builder(self.model, "radarr").build()
        compact = R["tier_cf"]["compact"]
        self.put_in(BARB, kid)
        self.put_in(HACK, eid)
        orig = self.radarr._scored_file
        self.radarr._scored_file = lambda f: f if "customFormats" in f else orig(f)
        for mid, score in ((BARB, 600), (HACK, 2200)):
            f = next(f for f in self.radarr.files if f["movieId"] == mid)
            f.update(customFormatScore=score, customFormats=[{"name": compact}], releaseGroup="Edge2020",
                     mediaInfo=dict(f["mediaInfo"], videoCodec="x265"))
        rows = T.sweep_targets(self.model, {"radarr": self.clients["radarr"]}, {"skip_keep": True})
        self.assertFalse([r for r in rows if r["id"] == BARB], rows)          # Keep: never a target
        # Efficient at its own until score (2200): listed with the until guard, never searched
        self.assertEqual([r.get("guard") for r in rows if r["id"] == HACK], ["until"])


class MonitorReview(unittest.TestCase):
    def test_keep_profile_and_overlay_efficient_are_settled_for_movies(self):
        items = [MR.movie(1, "In Keep", False, profile=2), MR.movie(2, "Listed Efficient", False),
                 MR.movie(3, "In Efficient At Until", False, profile=3), MR.movie(4, "Plain", False)]
        files = [MR.mfile(1, 600), MR.mfile(2, 600), MR.mfile(3, 2200, "Edge2020"), MR.mfile(4, 600)]
        cli = MR.FakeArr("radarr", items, files)
        ov = {"radarr": {"variants": {"Efficient": [{"title": "Renamed", "tmdbId": 102}]}}}
        res = T.monitor_review(MR.FakeModel(ov), "radarr", cli, "radarr")
        self.assertEqual([r["title"] for r in res["low"]], ["Plain"])
        self.assertEqual(res["left_out"].get("low_keep"), 1)
        self.assertEqual(res["left_out"].get("low_overlay"), 1)


class PageStaging(unittest.TestCase):
    """the page stages Keep / Efficient for a Radarr library whose features list them, by the movie's tmdbId"""

    def setUp(self):
        import test_container as C
        import service as S
        self.S = S
        self.base = C.ServiceBase("setUp")
        self.base.setUp()
        self.addCleanup(self.base.tearDown)
        self.base.cfg["instances"]["radarr"]["features"]["variants"] = ["Lossless", "Keep", "Efficient"]
        self.svc = self.base.service({"drift": {"enabled": False}, "verify": {"enabled": False},
                                      "audit": {"enabled": False}, "groups-report": {"enabled": False}})
        sd = self.svc.state_dir
        os.makedirs(sd, exist_ok=True)
        with gzip.open(os.path.join(sd, "snapshot-files.json.gz"), "wt", encoding="utf-8") as fh:
            json.dump({"at": "2026-12-19T04:00:00", "instances": {"radarr": {"app": "radarr", "files": [
                {"item": 5, "title": "Heat", "year": 1995, "tmdbId": 949, "name": "a.mkv"},
                {"item": 6, "title": "Smart House", "year": 1999, "tmdbId": 26229, "name": "b.mkv"}]}}}, fh)

    def pending(self):
        with open(self.svc.pending_files()["overlay.json"]) as fh:
            return json.load(fh)

    def test_choices_buttons_single_and_bulk(self):
        ov = self.svc.overlay_choices()
        self.assertEqual(ov.get("radarr"), ["Keep", "Efficient"])
        self.assertNotIn("radarr-4k", ov)                     # protected: never
        html = self.S.overlay_buttons(ov, "radarr", 5, "Heat", 1995)
        self.assertIn("Stage: Keep this copy", html)
        self.svc.stage({"kind": "overlay", "instance": "radarr", "variant": "Keep", "item": "5", "tmdbId": "1"})
        keep = self.pending()["instances"]["radarr"]["variants"]["Keep"]
        day = f"{self.svc.clock():%Y-%m-%d}"                    # 1.3.0: the day it was chosen is kept with it
        self.assertEqual(keep, [{"title": "Heat", "year": 1995, "tmdbId": 949, "since": day}])    # the id from the audit
        self.assertEqual(self.svc.title_overlay("radarr", "radarr", {"tmdbId": 949})["staged"], ["Keep"])
        n, skipped = self.svc.stage_bulk("Efficient", ["radarr|6", "radarr|404"])
        self.assertEqual((n, len(skipped)), (1, 1))
        eff = self.pending()["instances"]["radarr"]["variants"]["Efficient"]
        self.assertEqual(eff, [{"title": "Smart House", "year": 1999, "tmdbId": 26229, "since": day}])

    def test_no_staging_when_the_features_dont_list_it(self):
        self.base.cfg["instances"]["radarr"]["features"]["variants"] = ["Lossless"]
        svc = self.base.service({"drift": {"enabled": False}})
        self.assertNotIn("radarr", svc.overlay_choices())
        with self.assertRaises(ValueError):
            svc.stage({"kind": "overlay", "instance": "radarr", "variant": "Keep", "item": "5"})


if __name__ == "__main__":
    unittest.main()
