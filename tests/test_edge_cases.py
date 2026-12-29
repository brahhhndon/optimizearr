"""More adversarial tests: tracker-tagged release titles, multi-season packs and the
TV sweep gate, unknown queue sizes, a partly missing overlay, the --set-format scope, and format deletes that are still
scored somewhere. Run from the tool folder:  python3 -m unittest discover -s tests -v"""
import contextlib, copy, io, json, os, sys, unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.dirname(HERE))
import _testenv  # noqa: E402,F401  each test starts clean (tests/_testenv.py)
import arrtool as T  # noqa: E402
import test_integration as I  # noqa: E402
import test_adversarial as RV  # noqa: E402

SONARR, RADARR, DISNEY = "sonarr", "radarr", "radarr-archive"
SECOND_TV = "sonarr-kids"            # a non-primary tiered Sonarr in the config
EFF = RV.EFF


class TrackerSuffix(unittest.TestCase):
    """end-anchored group names (Ghost, Silence, Prof, PiRaTeS ...) must still match when a public tracker appended
    its tag; dictionary words in the title must still not"""

    @classmethod
    def setUpClass(cls):
        m = T.Model(config_path=I.CONFIG, need_overlay=False)
        cls.cfs = {}
        for app in ("sonarr", "radarr"):
            n = [k for k, c in m.c["instances"].items() if c.get("app") == app and c.get("mode") == "tiered"
                 and c.get("primary")][0]
            cls.cfs[app] = list(T.Builder(m, n).build()["cfs"].values())

    def tiers(self, t, app="sonarr"):
        return sorted(h for h in T.evaluate(self.cfs[app], t, app) if h.startswith("x265 ") and "Bluray" not in h)

    def test_pirates_releases_with_tracker_tags(self):
        w = ["x265 Tier 7 WEB (PiRaTeS, Sartre)"]
        for t in ("The.Penguin.S01E01.1080p.MAX.WEB-DL.DDP5.1.Atmos.H.265-PiRaTeS",
                  "The.Penguin.S01E01.1080p.MAX.WEB-DL.DDP5.1.Atmos.H.265-PiRaTeS.mkv",
                  "The.Penguin.S01E01.1080p.MAX.WEB-DL.DDP5.1.Atmos.H.265-PiRaTeS[TGx]",
                  "the.penguin.s01e01.1080p.max.web-dl.ddp5.1.atmos.h.265-pirates[EZTVx.to].mkv",
                  "The Penguin S01E01 1080p MAX WEB-DL DDP5 1 Atmos H 265-PiRaTeS EZTV",
                  "The Penguin S01E01 1080p WEB H265-PiRaTeS [eztv]",
                  "The Penguin - S01E01 - After Hours [WEBDL-1080p][h265]-PiRaTeS.mkv"):
            self.assertEqual(self.tiers(t), w, t)
        self.assertEqual(self.tiers("Dune.Part.Two.2024.1080p.MAX.WEB-DL.DDP5.1.Atmos.H.265-PiRaTeS[TGx]", "radarr"), w)

    def test_other_risky_names_with_tracker_tags(self):
        self.assertEqual(self.tiers("Movie.2020.1080p.WEB-DL.x265-Ghost[TGx]", "radarr"), ["x265 QxR"])
        self.assertEqual(self.tiers("Show.S02E03.1080p.BluRay.x265-Silence[EZTVx.to].mkv"), ["x265 QxR"])
        # 1.3.0 (123): UIndex writes its tag with spaces, also after a name it cut short
        for g in ("x265 10bit EAC3 5.1 Ghost) [ UIndex.org ]", "x265-Ghost [ UIndex.org ]", "x265-Ghost[UIndex.org].mkv",
                  "x265 10bit EAC3 5.1 Ghost)... [ UIndex.org ]"):
            self.assertEqual(self.tiers("Movie (2020) (1080p BluRay " + g, "radarr"), ["x265 QxR"], g)
        self.assertEqual(self.tiers("The.Ghost.Writer.2010.1080p.WEB-DL.x265-NoGrp [ UIndex.org ]", "radarr"), [])
        self.assertEqual(self.tiers("Movie.2020.1080p.WEB-DL.x265-Ghost [ Other.org ]", "radarr"), [])

    def test_dictionary_words_still_do_not_match(self):
        self.assertEqual(self.tiers("Our Flag Means Death - S01E02 - Pirates [WEBDL-1080p][x265]-Ghost.mkv"),
                         ["x265 QxR"])
        self.assertEqual(self.tiers("The.Ghost.Writer.2010.1080p.WEB-DL.x265-NoGrp[TGx]", "radarr"), [])
        self.assertEqual(self.tiers("Pirates.2005.1080p.WEB-DL.x265[TGx]", "radarr"), [])
        # an unknown group whose name merely ends a title word is not a tier either
        self.assertEqual(self.tiers("Black.Sails.S01E01.1080p.WEB.x265-Pirates2[TGx]"), [])


class SharedAnchorEquivalence(unittest.TestCase):
    """the shared anchor (one tail for all risky names of a tier) matches exactly what one anchored alternative per
    name matches, on every fixture and regression title plus tracker-tagged and renamed-file variants of them"""

    def test_grouped_equals_per_name(self):
        m = T.Model(config_path=I.CONFIG, need_overlay=False)
        with open(os.path.join(HERE, "fixtures.json")) as fh:
            fx = json.load(fh)
        per_name = lambda self, names, compact=False: "(?:" + "|".join(self.name_regex(n) for n in names) + ")"
        checked = 0
        for name, cfg in m.c["instances"].items():
            if cfg["mode"] == "protect":
                continue
            app = cfg["app"]
            grouped = list(T.Builder(m, name).build()["cfs"].values())
            orig = T.Builder.names_regex
            T.Builder.names_regex = per_name
            try:
                single = list(T.Builder(m, name).build()["cfs"].values())
            finally:
                T.Builder.names_regex = orig
            base = "Barbershop.2002" if app == "radarr" else "Barbershop"
            titles = [c[0] for c in T.regression_cases(m, name, app, base)] + [f["t"] for f in fx[app]]
            titles += [t + sfx for t in titles for sfx in ("[TGx]", "[EZTVx.to].mkv", " EZTV", ".mkv")]
            for t in titles:
                self.assertEqual(T.evaluate(grouped, t, app), T.evaluate(single, t, app), f"{name}: {t}")
                checked += 1
        self.assertGreater(checked, 1000)


class SweepGateSeries(RV.Base):
    def test_multi_season_series_with_misscored_season_is_skipped_whole(self):
        x264_cf = [{"name": "x264 Bluray source"}]
        self.sonarr.items[2]["seasons"] = [{"seasonNumber": 1, "monitored": True}, {"seasonNumber": 2, "monitored": True}]
        self.sonarr.files = [
            {"id": 501, "seriesId": 3, "seasonNumber": 1, "size": 0.9e9, "releaseGroup": "FLUX",
             "mediaInfo": I.mi("x264", "EAC3", "0:50:00")},
            {"id": 502, "seriesId": 3, "seasonNumber": 2, "size": 1.6e9, "releaseGroup": "Silence",
             "customFormats": x264_cf, "mediaInfo": I.mi("x265", "EAC3", "0:50:00")},
            {"id": 503, "seriesId": 2, "seasonNumber": 1, "size": 0.3e9, "releaseGroup": "NTb",
             "mediaInfo": I.mi("x264", "AAC", "0:22:00")}]
        with contextlib.redirect_stdout(io.StringIO()) as out:
            rows = T.sweep_targets(self.model, {SONARR: (self.sonarr, "sonarr", "4")}, {"skip_keep": True,
                                                                                     "skip_specials": True})
        self.assertIn("1 season(s) skipped", out.getvalue())
        # Silo S1 has no mis-scored file itself, but an S01-S02 pack found for S1 would replace S2's Silence file
        self.assertEqual([(r["title"], r["season"]) for r in rows], [("Example Sitcom", 1)])

    def test_series_without_misscored_files_is_still_swept(self):
        self.sonarr.files = [
            {"id": 511, "seriesId": 3, "seasonNumber": 1, "size": 0.9e9, "releaseGroup": "FLUX",
             "mediaInfo": I.mi("x264", "EAC3", "0:50:00")},
            {"id": 512, "seriesId": 3, "seasonNumber": 1, "size": 1.6e9, "releaseGroup": "Silence",
             "customFormats": [{"name": "x265 QxR"}], "mediaInfo": I.mi("x265", "EAC3", "0:50:00")},
            {"id": 513, "seriesId": 3, "seasonNumber": 1, "size": 1.2e9, "releaseGroup": "SomeoneElse",
             "mediaInfo": I.mi("x265", "EAC3", "0:50:00")}]           # unranked x265: not "mis-scored"
        rows = T.sweep_targets(self.model, {SONARR: (self.sonarr, "sonarr", "4")}, {"skip_keep": True,
                                                                                 "skip_specials": True})
        self.assertEqual([(r["title"], r["season"]) for r in rows], [("Silo", 1)])


class QueueUnknownSize(RV.Base):
    def test_unknown_size_x264_is_not_flagged_smaller(self):
        self.sonarr.files = [{"id": 102, "seriesId": 1, "seasonNumber": 1, "size": 2.0e9, "releaseGroup": "NTb",
                              "mediaInfo": I.mi("x264", "EAC3", "1:00:00")}]
        self.sonarr.queue = [{"id": 1, "downloadId": "MAGNET", "title": "Example.Keep.Show.S01E01.1080p.WEB.H264-FLUX",
                              "seriesId": 1, "size": 0,
                              "series": {"title": "Example Keep Show", "qualityProfileId": 1, "runtime": 60},
                              "episode": {"hasFile": True, "episodeFileId": 102}}]
        why = T.queue_review(self.model, SONARR, self.sonarr, "sonarr")[0]["why"]
        self.assertFalse([w for w in why if "same-size" in w or "MB/min" in w], why)


class QueueDoubleEpisode(RV.Base):
    def test_double_episode_file_compares_totals(self):
        self.sonarr.files = [{"id": 103, "seriesId": 1, "seasonNumber": 1, "size": 4.0e9, "releaseGroup": "NTb",
                              "mediaInfo": I.mi("x264", "EAC3", "2:00:00")}]
        def q(size):
            self.sonarr.queue = [{"id": i, "downloadId": "D", "title": "Example.Keep.Show.S01E01E02.1080p.BluRay.x264-DON",
                                  "seriesId": 1, "size": size,
                                  "series": {"title": "Example Keep Show", "qualityProfileId": 1, "runtime": 60},
                                  "episode": {"hasFile": True, "episodeFileId": 103}} for i in (1, 2)]
            return T.queue_review(self.model, SONARR, self.sonarr, "sonarr")[0]["why"]
        self.assertFalse([w for w in q(4.4e9) if "same-size" in w])       # +10 % over the one existing file
        self.assertTrue([w for w in q(4.0e9) if "same-size" in w])


class OverlayPerVariant(RV.Base):
    def _overlay(self, variants):
        I.wjson(self.overlay, {"schema": 1, "instances": {SONARR: {"variants": variants}}})
        self.model = T.Model(config_path=I.CONFIG, overlay_path=self.overlay)
        self.model.state_dir = os.path.join(self.tmp, "state")

    def test_block_without_efficient_list_keeps_efficient_shows(self):
        self._overlay({"Keep": [{"title": "Example Keep Show", "year": 2002, "tvdbId": None}]})
        _, plan, out = self.plan()
        moves = plan["instances"][SONARR]["ops"]["moves"]
        self.assertFalse([m for m in moves if m["from"] == EFF], moves)              # Silo stays in Efficient
        self.assertTrue(any(m["title"] == "Example Keep Show (2002)" and m["to"].endswith("Keep") for m in moves))
        self.assertIn("stay in the Keep/Efficient profile Sonarr has them in", out)

    def test_empty_efficient_list_is_treated_as_missing(self):
        self._overlay({"Keep": [{"title": "Example Keep Show", "year": 2002, "tvdbId": None}], "Efficient": []})
        _, plan, out = self.plan()
        self.assertFalse([m for m in plan["instances"][SONARR]["ops"]["moves"] if m["from"] == EFF])


class SetFormatScope(RV.Base):
    def setUp(self):
        super().setUp()
        self.kids = T.MemArr("sonarr", [], [], [], version="4.0.20", naming={"id": 1, "standardEpisodeFormat": "old"})
        self.sonarr.naming = {"id": 1, "standardEpisodeFormat": "old"}
        self.clients[SECOND_TV] = (self.kids, "sonarr", "4.0.20")

    def test_default_touches_primary_instances_only(self):
        rc, out = self.run_cmd(T.cmd_rename_apply, set_format=True, pilot=None, affected=False, limit=0, pause=0,
                               apply=True, all_instances=False)
        self.assertEqual(rc, 0, out)
        self.assertIn("VideoCodec", self.sonarr.naming["standardEpisodeFormat"])
        self.assertEqual(self.kids.naming["standardEpisodeFormat"], "old")
        self.assertIn(SECOND_TV, out.split("not touched")[1].splitlines()[0])
        self.assertEqual(self.disney.writes, [])

    def test_all_instances_and_only(self):
        rc, out = self.run_cmd(T.cmd_rename_apply, set_format=True, pilot=None, affected=False, limit=0, pause=0,
                               apply=True, all_instances=False, only=[SECOND_TV])
        self.assertIn("VideoCodec", self.kids.naming["standardEpisodeFormat"])
        self.assertEqual(self.sonarr.naming["standardEpisodeFormat"], "old")
        self.kids.naming = {"id": 1, "standardEpisodeFormat": "old"}
        rc, out = self.run_cmd(T.cmd_rename_apply, set_format=True, pilot=None, affected=False, limit=0, pause=0,
                               apply=True, all_instances=True)
        self.assertIn("VideoCodec", self.kids.naming["standardEpisodeFormat"])
        self.assertEqual(self.disney.writes, [])                                     # protected, always


class ScoredDeletes(RV.Base):
    def setUp(self):
        super().setUp()
        # these cover the unused-format delete, which runs only with this decision on
        self.model.c.setdefault("decisions", {})["delete_unmanaged_formats"] = {"enabled": True}

    def _hand_made(self, mem, name, score):
        cid = mem.nid()
        mem.cfs.append({"id": cid, "name": name, "includeCustomFormatWhenRenaming": False,
                        "specifications": [T.spec("x", "ReleaseTitleSpecification", r"\bzzz\b")]})
        if not mem.profiles:
            mem.profiles.append({"id": 1, "name": "Any", "formatItems": [], "upgradeAllowed": True,
                                 "minFormatScore": 0, "cutoffFormatScore": 0, "items": []})
        for p in mem.profiles:
            p["formatItems"].append({"format": cid, "name": name, "score": score})

    def test_unused_here_but_scored_on_another_instance_needs_confirm(self):
        self._hand_made(self.radarr, "My Hand CF", 0)
        self._hand_made(self.disney, "My Hand CF", 50)               # protected instance still counts as "anywhere"
        path, plan, out = self.plan()
        self.assertIn("FORMAT DELETES", out)
        self.assertIn("!! " + RADARR, out)
        self.assertIn("--confirm-deletes", out)
        self.assertEqual([d["name"] for d in plan["scored_deletes"]], ["My Hand CF"])
        before = len(self.radarr.writes)
        with self.assertRaises(T.Abort) as cm:
            self.run_cmd(T.cmd_apply, planfile=path, confirm_deletes=False)
        self.assertIn("--confirm-deletes", str(cm.exception))
        self.assertEqual(len(self.radarr.writes), before)                          # refused before any write
        rc, out = self.run_cmd(T.cmd_apply, planfile=path, confirm_deletes=True)
        self.assertEqual(rc, 0, out)
        self.assertNotIn("My Hand CF", {c["name"] for c in self.radarr.cfs})

    def test_unscored_everywhere_needs_no_flag(self):
        self._hand_made(self.radarr, "My Unused CF", 0)
        path, plan, out = self.plan()
        self.assertIn("My Unused CF", out.split("FORMAT DELETES")[1])
        self.assertEqual(plan["scored_deletes"], [])
        rc, out = self.run_cmd(T.cmd_apply, planfile=path)
        self.assertEqual(rc, 0, out)

    def test_hand_edited_plan_cannot_drop_the_list(self):
        # a retired format that the profile still scores: listed at plan time AND re-derived from live at apply time
        self._hand_made(self.radarr, "Not preferred group", -25)
        self.model.inst(RADARR)["delete_cfs"] = ["Not preferred group"]     # the owner's own retired list
        path, plan, out = self.plan()
        self.assertEqual([d["name"] for d in plan["scored_deletes"]], ["Not preferred group"])
        plan["scored_deletes"] = []
        I.wjson(path, plan)
        with self.assertRaises(T.Abort) as cm:
            self.run_cmd(T.cmd_apply, planfile=path)
        self.assertIn("Not preferred group", str(cm.exception))


if __name__ == "__main__":
    unittest.main()
