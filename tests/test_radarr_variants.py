"""1.1.1 (plan Phase B item 1): Keep and Efficient on Radarr. A Radarr library whose features list Keep and/or
Efficient gets those profile copies, built and scored as Sonarr's; overlay.json's lists resolve movies by tmdbId
(title + year as the fallback) and only add (a movie Radarr holds in Keep/Efficient stays; "Standard" is the way out;
an unresolved entry fails closed). With Lossless on too: a movie named in Keep or Efficient goes there even with a
lossless x264 file, and the Lossless moves never take a movie out of Keep or Efficient. Offline.
Run: python3 -m unittest tests.test_radarr_variants -v"""
import copy, gzip, json, os, sys, unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.dirname(HERE))
import _testenv  # noqa: E402,F401  each test starts clean (tests/_testenv.py)
import arrtool as T  # noqa: E402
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
        self.assertEqual(keep, [{"title": "Heat", "year": 1995, "tmdbId": 949}])    # the id from the audit
        self.assertEqual(self.svc.title_overlay("radarr", "radarr", {"tmdbId": 949})["staged"], ["Keep"])
        n, skipped = self.svc.stage_bulk("Efficient", ["radarr|6", "radarr|404"])
        self.assertEqual((n, len(skipped)), (1, 1))
        eff = self.pending()["instances"]["radarr"]["variants"]["Efficient"]
        self.assertEqual(eff, [{"title": "Smart House", "year": 1999, "tmdbId": 26229}])

    def test_no_staging_when_the_features_dont_list_it(self):
        self.base.cfg["instances"]["radarr"]["features"]["variants"] = ["Lossless"]
        svc = self.base.service({"drift": {"enabled": False}})
        self.assertNotIn("radarr", svc.overlay_choices())
        with self.assertRaises(ValueError):
            svc.stage({"kind": "overlay", "instance": "radarr", "variant": "Keep", "item": "5"})


if __name__ == "__main__":
    unittest.main()
