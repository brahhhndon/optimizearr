"""Rename-only 4K libraries, the Disney ladder (every decent x265 above every x264), the high-
bitrate x264 label (relabel-hq) and score_profiles. Run from the tool folder:  python3 -m unittest discover -s tests -v"""
import copy, json, os, sys, unittest
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.dirname(HERE))
import _testenv  # noqa: E402,F401  each test starts clean (tests/_testenv.py)
import arrtool as T  # noqa: E402
import test_integration as I  # noqa: E402
import test_adversarial as RV  # noqa: E402

RADARR, SONARR, R4K, DISNEY = "radarr", "sonarr", "radarr-4k", "radarr-disney"
PROTECTED = "radarr-archive"
REAL = _testenv.load_json(I.CONFIG)


class RenameArr(T.MemArr):
    """MemArr whose /rename preview lists every file (the real apps list the files whose name would change)"""

    def get(self, path):
        if path.startswith("/rename"):
            q = dict(x.split("=") for x in path.split("?", 1)[1].split("&"))
            key = "movieId" if self.app == "radarr" else "seriesId"
            return [{"movieFileId" if self.app == "radarr" else "episodeFileId": f["id"],
                     "existingPath": f"/old/{f['id']}.mkv", "newPath": f"/new/{f['id']}.mkv"}
                    for f in self.files if str(f.get(key)) == q[key]]
        return super().get(path)


class RenameOnly4K(RV.Base):
    def setUp(self):
        super().setUp()
        self.r4k = RenameArr("radarr", [{"id": 1, "name": "Tier 1", "specifications": []}], [], [], version="6.4.4",
                             naming={"id": 1, "standardMovieFormat": "{Movie Title} ({Release Year})"},
                             items=[{"id": 1, "title": "Dune", "year": 2021, "qualityProfileId": 8, "monitored": True},
                                    {"id": 2, "title": "Alien", "year": 1979, "qualityProfileId": 8, "monitored": False}],
                             files=[{"id": 31, "movieId": 1, "size": 60e9, "releaseGroup": "FraMeSToR"},
                                    {"id": 32, "movieId": 2, "size": 50e9, "releaseGroup": "E"}])
        self.clients[R4K] = (self.r4k, "radarr", "6.4.4")

    def test_config_marks_4k_rename_only(self):
        self.assertTrue(self.model.protected(R4K))
        self.assertTrue(self.model.rename_ok(R4K) and self.model.rename_default(R4K))
        self.assertFalse(self.model.rename_ok(PROTECTED))           # the fixture's fully protected instance

    def test_client_allows_only_naming_and_rename_commands(self):
        c = _testenv.offline_client("http://127.0.0.1:9", "k", "radarr", R4K, True, allow_rename=True)
        self.assertTrue(c._rename_write("PUT", "/config/naming/1", {}))
        self.assertTrue(c._rename_write("POST", "/command", {"name": "RenameFiles", "files": [1]}))
        self.assertTrue(c._rename_write("POST", "/command", {"name": "RescanMovie", "movieId": 1}))
        for m, p, b in (("PUT", "/customformat/1", {}), ("POST", "/command", {"name": "MoviesSearch"}),
                        ("PUT", "/qualityprofile/8", {}), ("PUT", "/moviefile/31", {}), ("DELETE", "/queue/1", None)):
            self.assertFalse(c._rename_write(m, p, b), (m, p))
            with self.assertRaises(T.Abort):
                c._req(m, p, b)                    # refused before any network call
        plain = _testenv.offline_client("http://127.0.0.1:9", "k", "radarr", PROTECTED, True)
        with self.assertRaises(T.Abort):
            plain._req("PUT", "/config/naming/1", {})

    def test_set_format_includes_4k_with_hdr_naming_and_never_plans_it(self):
        rc, out = self.run_cmd(T.cmd_rename_apply, set_format=True, pilot=None, affected=False, every_title=False,
                               limit=0, pause=0, apply=True, all_instances=False)
        self.assertEqual(rc, 0, out)
        self.assertIn("{[MediaInfo VideoDynamicRangeType]}", self.r4k.naming["standardMovieFormat"])
        self.assertNotIn("DynamicRange", self.radarr.naming.get("standardMovieFormat", ""))
        self.assertEqual({w for w in self.r4k.writes}, {("PUT", "/config/naming/1")})
        _, plan, _ = self.plan()
        self.assertNotIn(R4K, plan["instances"])

    def test_every_title_renames_4k_and_writes_nothing_else(self):
        self.r4k.naming = dict(self.r4k.naming, **T.naming_target(self.model, "radarr", {}, R4K))
        T.rename_pilot_record(self.model, R4K, T.naming_target(self.model, "radarr", {}, R4K), {"title": "Dune"})
        rc, out = self.run_cmd(T.cmd_rename_apply, set_format=False, pilot=None, affected=False, every_title=True,
                               limit=0, pause=0, apply=True, all_instances=False, only=[R4K])
        self.assertEqual(rc, 0, out)
        self.assertEqual(sum(1 for c in self.r4k.commands if c["name"] == "RenameFiles"), 2)
        self.assertTrue(all(c["name"] in T.Client.RENAME_COMMANDS for c in self.r4k.commands))
        self.assertEqual([w for w in self.r4k.writes if w[0] != "POST"], [])
        self.assertLess(out.index("Dune"), out.index("Alien"))            # monitored first
        self.assertIn("renamed 1\n", out)

    def test_relabel_e_to_wrath_when_no_4k_format_cares(self):
        rc, out = self.run_cmd(T.cmd_relabel_groups, apply=True, only=[R4K])
        self.assertEqual(rc, 0, out)
        self.assertEqual(next(f for f in self.r4k.files if f["id"] == 32)["releaseGroup"], "Wrath")
        self.assertEqual(next(f for f in self.r4k.files if f["id"] == 31)["releaseGroup"], "FraMeSToR")
        self.assertEqual(self.r4k.writes, [("PUT", "/moviefile/32")])

    def test_relabel_refused_when_a_4k_format_matches_the_old_group(self):
        self.r4k.cfs[0]["specifications"] = [T.spec("E", "ReleaseGroupSpecification", "^(E)$")]
        rc, out = self.run_cmd(T.cmd_relabel_groups, apply=True, only=[R4K])
        self.assertIn("SKIPPED", out)
        self.assertEqual(self.r4k.writes, [])
        self.assertEqual(next(f for f in self.r4k.files if f["id"] == 32)["releaseGroup"], "E")

    def test_client_allows_relabel_only_to_configured_name(self):
        c = _testenv.offline_client("http://127.0.0.1:9", "k", "radarr", R4K, True, allow_rename=True, relabel_to={"Wrath"})
        c.get = lambda path: {"id": 32, "releaseGroup": "E", "quality": {"quality": {"id": 7}}, "path": "/m/a.mkv"}
        self.assertTrue(c._rename_write("PUT", "/moviefile/32", {"id": 32, "releaseGroup": "Wrath",
                                                                 "quality": {"quality": {"id": 7}}, "path": "/m/a.mkv"}))
        self.assertFalse(c._rename_write("PUT", "/moviefile/32", {"id": 32, "releaseGroup": "FLUX"}))
        # the release group is the only field a rename-only library lets change
        self.assertFalse(c._rename_write("PUT", "/moviefile/32", {"id": 32, "releaseGroup": "Wrath",
                                                                  "quality": {"quality": {"id": 3}}, "path": "/m/a.mkv"}))
        self.assertFalse(c._rename_write("DELETE", "/moviefile/32", None))

    def test_every_title_needs_only(self):
        with self.assertRaises(T.Abort):
            self.run_cmd(T.cmd_rename_apply, set_format=False, pilot=None, affected=False, every_title=True,
                         limit=0, pause=0, apply=False, all_instances=False)


class DisneyLadder(RV.Base):
    def setUp(self):
        super().setUp()
        self.model.c["instances"][DISNEY] = copy.deepcopy(REAL["instances"][DISNEY])
        T.setup_done_mark(self.model, [DISNEY])                           # set up by an earlier version

    def test_every_decent_x265_beats_every_x264(self):
        S = T.Builder(self.model, DISNEY).scores()
        # worst case: every bonus at once (the best streaming service, or Bluray: one source, so the larger of the two)
        sc = self.model.d["scores"]
        ties = max(sc["x264br"], sc["streaming_top"]) + sum(sc[k] for k in ("edition", "repack", "criterion"))
        x264_max = max(S["t1"], S["t2"], S["t3"], S["legacy264"]) + ties
        for t in ("prof", "sev", "sartre", "qxr", "taoe", "tigole", "mid", "midweb", "trusted265", "compact", "compact2"):
            self.assertGreater(S[t], x264_max, t)
        self.assertGreater(S["compact"], S["compact2"])                   # Edge2020's tier tops the smaller x265
        self.assertGreater(S["mid"], S["compact"])
        self.assertGreater(S["qxr"], S["taoe"])
        R = T.Builder(self.model, DISNEY).build()
        self.assertFalse([n for n in R["cfs"] if n.startswith("Large x264")])
        grp = next(sp for sp in R["cfs"]["x265 Tier 8 compact (Edge2020, Vyndros)"]["specifications"]
                   if sp["name"] == "Group")
        self.assertIn("edge2020", T.sval(grp).lower())

    def test_plan_deletes_old_large_formats_as_scored_deletes(self):
        live = T.read_live(self.radarr, "radarr")                         # main Radarr's old state, Large formats scored
        ops, R = T.plan_instance(self.model, DISNEY, "radarr", live)
        gone = {c["name"] for c in ops["cf_delete"]}
        self.assertTrue({"Large x264 (legacy import)", "Large x264 (other group)"} <= gone, gone)
        plan = {"instances": {DISNEY: {"ops": ops}}}
        self.assertTrue(T.scored_deletes(plan, {DISNEY: live["profiles"]}))   # so apply needs --confirm-deletes
        cfs2, prof2, qd2 = T.simulate(self.model, DISNEY, "radarr", live, ops, R)
        self.assertEqual(T.invariants(self.model, DISNEY, R, cfs2, prof2, live.get("qdefs"), qd2, ops), [])


class HighBitrateX264(RV.Base):
    def setUp(self):
        super().setUp()
        path, _, _ = self.plan()
        rc, out = self.run_cmd(T.cmd_apply, planfile=path, confirm_deletes=True)
        self.assertEqual(rc, 0, out)
        self.radarr.items += [{"id": 5, "title": "Heat", "year": 1995, "qualityProfileId": 1, "monitored": True,
                               "runtime": 170},
                              {"id": 6, "title": "Clue", "year": 1985, "qualityProfileId": 1, "monitored": True,
                               "runtime": 94}]
        self.radarr.files += [
            {"id": 15, "movieId": 5, "size": 6.0e9, "releaseGroup": "DON", "mediaInfo": I.mi("x264", "DTS", "1:20:00"),
             "quality": {"quality": {"name": "Bluray-1080p", "resolution": 1080, "modifier": "none"}}},
            {"id": 16, "movieId": 6, "size": 3.0e9, "releaseGroup": "LEGACY264", "mediaInfo": I.mi("x264", "AC3", "1:34:00")},
            {"id": 17, "movieId": 7, "size": 5.0e9, "releaseGroup": "alfaHD", "mediaInfo": I.mi("x264", "AC3", "1:00:00")}]
        self.radarr.items.append({"id": 7, "title": "Tenet", "year": 2020, "qualityProfileId": 1, "monitored": True,
                                  "runtime": 60})                       # 5 GB/h, but from an LQ group: not protected
        self.radarr.items.append({"id": 8, "title": "Arcade", "year": 1993, "qualityProfileId": 1, "monitored": True,
                                  "runtime": 60})
        self.radarr.files.append({"id": 18, "movieId": 8, "size": 5.0e9, "releaseGroup": "PiRaTeS",
                                  "sceneName": "Arcade.1993.1080p.BluRay.x264-PiRaTeS",
                                  "mediaInfo": I.mi("x264", "AC3", "1:00:00")})   # LQ by title: not protected

    def test_candidates_by_measured_bitrate_not_size(self):
        rows = T.hq_candidates(self.model, RADARR, self.radarr, "radarr")
        # Heat: 6.0 GB in 1:20 = 4.5 GB/h and 5.6 GiB (< 6 GiB Large) -> HQ. Clue: 1.9 GB/h -> no.
        # Fast Five (14 GB) is Large already; Hacksaw Ridge is x265; Barbershop is low bitrate.
        self.assertEqual([r[0]["title"] for r in rows], ["Heat"])

    def add_movie(self, mid, title, runtime, size, group, rt):
        self.radarr.items.append({"id": mid, "title": title, "year": 2014, "qualityProfileId": 1, "monitored": True,
                                  "runtime": runtime})
        self.radarr.files.append({"id": mid + 100, "movieId": mid, "size": size, "releaseGroup": group,
                                  "relativePath": f"{title} (2014) [Bluray-1080p][DTS][x264]-{group}.mkv",
                                  "mediaInfo": I.mi("x264", "DTS", rt),
                                  "quality": {"quality": {"name": "Bluray-1080p", "resolution": 1080,
                                                          "modifier": "none"}}})

    def test_hq_takes_a_file_above_the_large_size(self):
        """1.1.0 (owner's call 22B): relabel-hq has no "under the Large x264 size" cap any more: a big listed x264
        file at or above hq_gbh is a candidate (Interstellar CtrlHD 15.8 GiB over 2:49, 6.0 GB/h); a big one under
        hq_gbh still isn't"""
        self.add_movie(20, "Interstellar", 169, 17.0e9, "CtrlHD", "2:49:00")
        self.add_movie(21, "Long Night", 240, 8.0e9, "CtrlHD", "4:00:00")            # 2.0 GB/h: no
        titles = [r[0]["title"] for r in T.hq_candidates(self.model, RADARR, self.radarr, "radarr")]
        self.assertIn("Interstellar", titles)
        self.assertNotIn("Long Night", titles)

    def test_lo_twin_labels_a_starved_large_file(self):
        """1.1.0 (owner's call 22B twin): relabel-lo also takes a named group's x264 1080p file the arr scores Large x264
        (other group) by size but that is under lo_gbh for its runtime; a dry run writes nothing, --apply journals
        the old group, undo-labels puts it back. A listed group's file, a file under the Large size and a high
        bitrate one are left alone"""
        self.add_movie(30, "Starved", 240, 7.0e9, "RANDOLONG", "4:00:00")             # 6.5 GiB, 1.75 GB/h: yes
        self.add_movie(31, "Listed", 240, 7.0e9, "DON", "4:00:00")                    # a listed group: no Large
        self.add_movie(32, "Small", 240, 5.0e9, "RANDOSMALL", "4:00:00")              # under the Large size
        self.add_movie(33, "Fine", 120, 8.0e9, "RANDOFINE", "2:00:00")                # 4 GB/h
        before = len(self.radarr.writes)
        rc, out = self.run_cmd(T.cmd_relabel_lo, apply=False)
        self.assertEqual(rc, 0, out)
        self.assertEqual(self.radarr.writes[before:], [])
        self.assertIn("radarr: 1 x264 files scoring Large x264 by size but under 2.0 GB/h in 1 titles (dry run)", out)
        rc, out = self.run_cmd(T.cmd_relabel_lo, apply=True)
        self.assertEqual(rc, 0, out)
        grp = {f["id"]: f["releaseGroup"] for f in self.radarr.files}
        self.assertEqual((grp[130], grp[131], grp[132], grp[133]), ("LEGACY264LO", "DON", "RANDOSMALL", "RANDOFINE"))
        jdir = os.path.join(self.model.state_dir, "journals")
        js = sorted(os.path.join(jdir, f) for f in os.listdir(jdir) if f.startswith("labels-"))
        with open(js[-1]) as fh:
            rows = [json.loads(x) for x in fh if x.strip()]
        self.assertTrue(any(r.get("old") == {"releaseGroup": "RANDOLONG"} and r["path"] == "/moviefile/130"
                            for r in rows))
        mv = next(m for m in self.radarr.items if m["id"] == 30)                      # 1.3.0 (C14-2): another title's number now
        with mock.patch.dict(mv, title="Another Movie", tmdbId=999):
            rc, out = self.run_cmd(T.cmd_undo_labels, journal=js[-1], apply=True)
        self.assertIn("left alone: that number is Another Movie", out)
        self.assertEqual(next(f for f in self.radarr.files if f["id"] == 130)["releaseGroup"], "LEGACY264LO")
        rc, out = self.run_cmd(T.cmd_undo_labels, journal=js[-1], apply=True)
        self.assertEqual(next(f for f in self.radarr.files if f["id"] == 130)["releaseGroup"], "RANDOLONG")

    def test_lo_twin_skips_a_bluray_file_inside_the_lift(self):
        """code review 1.1.0 (arrtool 2): an unknown-group Bluray file inside the Bluray lift range (Radarr over 7 GiB),
        labeled LEGACY264LO, would score 1125 while its own release scores 1305 (tests/fixtures.json): the arr would
        grab it again and the next run label it again. relabel-lo leaves it alone. A WEB-DL file of the same size
        keeps its service tag (no such loop), and a Bluray file under the lift is still labeled"""
        self.add_movie(60, "Long Cut", 270, 7.5 * 1024 ** 3, "RANDOLIFT", "4:30:00")      # 7.5 GiB, 1.79 GB/h
        self.add_movie(61, "Long Web", 270, 7.5 * 1024 ** 3, "RANDOWEB", "4:30:00")
        f61 = next(f for f in self.radarr.files if f["id"] == 161)
        f61["quality"] = {"quality": {"name": "WEBDL-1080p", "source": "webdl", "resolution": 1080, "modifier": "none"}}
        f61["relativePath"] = "Long Web (2014) [WEBDL-1080p][DTS][x264]-RANDOWEB.mkv"
        self.add_movie(62, "Under Lift", 240, 6.5 * 1024 ** 3, "RANDOUNDER", "4:00:00")   # 6.5 GiB: under 7
        for f in self.radarr.files:
            if f["id"] in (160, 162):
                f["quality"]["quality"]["source"] = "bluray"
        self.assertTrue(T.in_bluray_lift(self.model, "radarr", next(f for f in self.radarr.files if f["id"] == 160)))
        self.assertFalse(T.in_bluray_lift(self.model, "radarr", f61))
        self.assertFalse(T.in_bluray_lift(self.model, "radarr", next(f for f in self.radarr.files if f["id"] == 162)))
        rc, out = self.run_cmd(T.cmd_relabel_lo, apply=True)
        self.assertEqual(rc, 0, out)
        grp = {f["id"]: f["releaseGroup"] for f in self.radarr.files}
        self.assertEqual((grp[160], grp[161], grp[162]), ("RANDOLIFT", "LEGACY264LO", "LEGACY264LO"))

    def test_lo_twin_reads_no_candidate_past_the_cap(self):
        """code review 1.1.0 (arrtool 8): past the cap a candidate is counted without reading its scored record"""
        self.model.c["instances"][RADARR]["lo_label_cap"] = 2
        self.starved(5)
        reads = []
        real = self.radarr.get

        def get(path):
            if path.startswith("/moviefile/"):
                reads.append(path)
            return real(path)
        self.radarr.get = get
        rc, out = self.run_cmd(T.cmd_relabel_lo, apply=False)
        self.assertEqual(rc, 0, out)
        self.assertEqual(len(reads), 2, reads)
        self.assertIn("radarr: up to 3 more wait past the cap of 2", out)

    def starved(self, k, start=40):
        for i in range(k):
            self.add_movie(start + i, f"Starved {i:03d}", 240, 7.0e9, f"RANDO{i:03d}", "4:00:00")

    def lo_labeled(self):
        return [f for f in self.radarr.files if f["id"] >= 140 and f["releaseGroup"] == "LEGACY264LO"]

    def test_lo_twin_labels_at_most_50_a_run(self):
        """owner's call: the widened relabel-lo labels at most lo_label_cap (50) Large-sized starved files a run in a
        library, enforced in arrtool; the dry run and the run say how many more wait"""
        self.assertEqual(self.model.lo_label_cap(RADARR), 50)
        self.starved(53)
        rc, out = self.run_cmd(T.cmd_relabel_lo, apply=False)
        self.assertIn("radarr: 50 x264 files scoring Large x264 by size but under 2.0 GB/h in 50 titles (dry run) "
                      "(at most 50 a run)", out)
        self.assertIn("radarr: up to 3 more wait past the cap of 50: run relabel-lo again for them", out)
        rc, out = self.run_cmd(T.cmd_relabel_lo, apply=True)
        self.assertEqual(rc, 0, out)
        self.assertEqual(len(self.lo_labeled()), 50)
        self.assertIn("radarr: up to 3 more wait past the cap of 50", out)
        rc, out = self.run_cmd(T.cmd_relabel_lo, apply=True)          # the next run takes the rest
        self.assertEqual(len(self.lo_labeled()), 53)
        self.assertNotIn("more wait past the cap", out)

    def test_lo_twin_a_smaller_configured_cap(self):
        self.model.c["instances"][RADARR]["lo_label_cap"] = 2
        self.starved(5)
        rc, out = self.run_cmd(T.cmd_relabel_lo, apply=True)
        self.assertEqual(rc, 0, out)
        self.assertEqual(len(self.lo_labeled()), 2)
        self.assertIn("radarr: up to 3 more wait past the cap of 2", out)

    def test_lo_label_cap_bad_values_refused(self):
        for bad in (0, -1, 501, 2.5, "50", True):
            cfg = json.loads(json.dumps(REAL))
            cfg["instances"][RADARR]["lo_label_cap"] = bad
            path = os.path.join(self.model.state_dir, "bad.json")
            with open(path, "w") as fh:
                json.dump(cfg, fh)
            with self.assertRaises(T.Abort, msg=repr(bad)) as cm:
                T.Model(config_path=path, need_overlay=False)
            self.assertIn("lo_label_cap must be a whole number from 1 to 500", str(cm.exception))
        cfg = json.loads(json.dumps(REAL))
        cfg["instances"][RADARR]["lo_label_cap"] = 500
        path = os.path.join(self.model.state_dir, "ok.json")
        with open(path, "w") as fh:
            json.dump(cfg, fh)
        self.assertEqual(T.Model(config_path=path, need_overlay=False).lo_label_cap(RADARR), 500)

    def test_relabel_size_counts_for_audit(self):
        """the read-only audit line: unknown-group files sized like Large under lo_gbh, listed files over the HQ rate
        at or above the Large size"""
        files = [{"item": 1, "group": "RANDOLONG", "size": 7.0e9, "res": 1080, "codec": "x264"},
                 {"item": 2, "group": "CtrlHD", "size": 17.0e9, "res": 1080, "codec": "x264"},
                 {"item": 3, "group": "DON", "size": 7.0e9, "res": 1080, "codec": "x264"},
                 {"item": 1, "group": "RANDOX265", "size": 7.0e9, "res": 1080, "codec": "x265"}]
        items = [{"id": 1, "runtime": 240}, {"id": 2, "runtime": 169}, {"id": 3, "runtime": 240}]
        self.assertEqual(T.relabel_size_counts(self.model, RADARR, "radarr", files, items), (1, 1))
        # code review 1.1.0 (arrtool 7): the commands' own filters. A Keep title, a Remux, a label already and a
        # Bluray file inside the lift are left out; relabel-hq takes any group (not only listed ones) at any size
        files += [{"item": 1, "group": "RANDOKEEP", "size": 7.0e9, "res": 1080, "codec": "x264",
                   "profile": "HD-1080p" + T.SEP + "Keep"},
                  {"item": 1, "group": "RANDOREMUX", "size": 7.0e9, "res": 1080, "codec": "x264", "remux": True},
                  {"item": 1, "group": "LEGACY264LO", "size": 7.0e9, "res": 1080, "codec": "x264"},
                  {"item": 4, "group": "RANDOLIFT", "size": 7.5 * 1024 ** 3, "res": 1080, "codec": "x264",
                   "src": "bluray"},
                  {"item": 5, "group": "RANDOHQ", "size": 5.0e9, "res": 1080, "codec": "x264"},
                  {"item": 5, "group": "LEGACY264HQ", "size": 5.0e9, "res": 1080, "codec": "x264"}]
        items += [{"id": 4, "runtime": 270}, {"id": 5, "runtime": 60}]
        self.assertEqual(T.relabel_size_counts(self.model, RADARR, "radarr", files, items), (1, 2))
        # a switch that is off: no count (the command does nothing there)
        feats = self.model.c["instances"][RADARR]["features"]
        feats["lo_label"], feats["hq_label"] = False, False
        self.assertEqual(T.relabel_size_counts(self.model, RADARR, "radarr", files, items), (None, None))

    def test_relabel_then_x264_cannot_replace_it_but_tier6_x265_can(self):
        rc, out = self.run_cmd(T.cmd_relabel_hq, apply=True)
        self.assertEqual(rc, 0, out)
        f = next(x for x in self.radarr.files if x["id"] == 15)
        self.assertEqual(f["releaseGroup"], "LEGACY264HQ")
        scored = self.radarr.get("/moviefile/15")
        hq = "Legacy import x264 (high bitrate)"
        self.assertIn(hq, {c["name"] for c in scored["customFormats"]})
        prof = next(p for p in self.radarr.profiles if p["id"] == 1)
        score = lambda names: sum(fi["score"] for fi in prof["formatItems"] if fi["name"] in names)
        have = score({c["name"] for c in scored["customFormats"]})
        upgrade = lambda t, gib: score(T.evaluate(self.radarr.cfs, t, "radarr", size_gib=gib)) >= have + \
            prof["minUpgradeFormatScore"]
        self.assertFalse(upgrade("Heat.1995.1080p.BluRay.x264-DON", 11.2))             # a 12 GB x264: no
        self.assertFalse(upgrade("Heat.1995.1080p.BluRay.x265-dkore", 4.0))            # Tier 7 x265: no
        self.assertTrue(upgrade("Heat.1995.1080p.BluRay.x265-DarQ", 4.0))              # Tier 6 x265: yes
        self.assertTrue(upgrade("Heat.1995.1080p.BluRay.x265-QxR", 4.0))
        live = T.read_live(self.radarr, "radarr")
        R = T.Builder(self.model, RADARR).build()
        self.assertEqual(T.invariants(self.model, RADARR, R, live["cfs"], live["profiles"]), [])


class ScoreProfiles(RV.Base):
    def test_no_scored_profile_is_called_out(self):
        for p in self.sonarr.profiles:
            for fi in p["formatItems"]:
                fi["score"] = 0
        ops, _ = T.plan_instance(self.model, SONARR, "sonarr", T.read_live(self.sonarr, "sonarr"))
        self.assertTrue(any("NO PROFILE CARRIES FORMAT SCORES" in n for n in ops["notes"]))
        self.assertEqual(ops["profile_update"], [])
        self.model.c["instances"][SONARR]["score_profiles"] = [self.sonarr.profiles[0]["name"]]
        ops, _ = T.plan_instance(self.model, SONARR, "sonarr", T.read_live(self.sonarr, "sonarr"))
        self.assertFalse(any("NO PROFILE CARRIES" in n for n in ops["notes"]))
        self.assertTrue(any(p["id"] == self.sonarr.profiles[0]["id"] for p in ops["profile_update"]))

    def test_unknown_profile_name_stops(self):
        """1.2.8: only its own library: nothing is planned there and the plan says why, the others go on, and the config
        check fails, so nothing searches or removes. Before, the whole plan stopped"""
        self.model.c["instances"][SONARR]["score_profiles"] = ["No Such Profile"]
        path, plan, out = self.plan()
        self.assertIn(f"!! {SONARR}: nothing planned. The profiles to score (score_profiles in the config file) "
                      "name a profile Sonarr doesn't have: 'No Such Profile'", out)
        self.assertEqual(T.count_ops(plan["instances"][SONARR]["ops"]), 0)
        self.assertGreater(T.count_ops(plan["instances"][RADARR]["ops"]), 0)
        rc, out = self.run_cmd(T.cmd_verify)
        self.assertEqual(rc, 1, out)
        self.assertIn("The profiles to score (score_profiles in the config file) name a profile Sonarr doesn't have", out)
        self.assertEqual(self.sonarr.writes, [])


S4K = "sonarr-4k"


class Sonarr4KLanguageAddon(RV.Base):
    """4K TV keeps its own formats and scores; the tool only adds the 1080p language guards (ENG/ITA dual etc.)"""

    def setUp(self):
        super().setUp()
        prof = copy.deepcopy(self.sonarr.profiles[0])
        prof.update(id=8, name="2160p", cutoffFormatScore=0, minFormatScore=0, formatItems=[])
        own = [{"id": 1, "name": "DV", "specifications": [T.spec("DV", "ReleaseTitleSpecification", r"\bDV\b")]},
               {"id": 2, "name": "Multi-Language", "specifications": [T.spec("Multi", "ReleaseTitleSpecification",
                                                                               r"\bMULTi\b")]},
               {"id": 3, "name": "Bluray", "specifications": [T.spec("BR", "ReleaseTitleSpecification", r"\[BR\]")]},
               {"id": 4, "name": "Unused", "specifications": [T.spec("U", "ReleaseTitleSpecification", r"\bzzz\b")]}]
        self.s4k = T.MemArr("sonarr", own, [prof], [], version="4.0.20",
                            items=[{"id": 1, "title": "Shogun", "year": 2024, "qualityProfileId": 8, "monitored": True}])
        self.s4k._sync_formats()
        for fi in self.s4k.profiles[0]["formatItems"]:
            fi["score"] = {"DV": 500, "Multi-Language": -500}.get(fi["name"], 0)
        self.before = copy.deepcopy(self.s4k.cfs)
        self.clients[S4K] = (self.s4k, "sonarr", "4.0.20")

    def test_only_language_guards_are_added_and_scored(self):
        path, plan, out = self.plan()
        ops = plan["instances"][S4K]["ops"]
        self.assertEqual(sorted(b["name"] for b in ops["cf_create"]), sorted(T.ADDON_LANGUAGE + T.ADDON_LANGUAGE_BLOCKS))
        self.assertEqual(ops["cf_update"], [])
        self.assertEqual(ops["cf_delete"], [])                  # "Bluray" (always_delete elsewhere) and "Unused" stay
        self.assertIsNone(ops["qdef_update"]); self.assertIsNone(ops["mm_update"])
        rc, out = self.run_cmd(T.cmd_apply, planfile=path, confirm_deletes=False)
        self.assertEqual(rc, 0, out)
        prof = self.s4k.profiles[0]
        sc = {fi["name"]: fi["score"] for fi in prof["formatItems"]}
        self.assertEqual((sc["DV"], sc["Multi-Language"], sc["Bluray"], sc["Unused"]), (500, -500, 0, 0))
        self.assertEqual((prof["cutoffFormatScore"], prof["minFormatScore"]), (0, 0))
        self.assertEqual([c for c in self.s4k.cfs if c["id"] <= 4], self.before)
        got = T.evaluate(self.s4k.cfs, "Shogun.S01E01.2160p.NF.WEB-DL.ITA.ENG.DDP5.1.DV.HDR.H.265-GRP", "sonarr")
        self.assertIn("Dual audio (extra language)", got)
        self.assertLess(sum(fi["score"] for fi in prof["formatItems"] if fi["name"] in got), 0)
        self.assertNotIn("Dual audio (extra language)",
                         T.evaluate(self.s4k.cfs, "Shogun.S01E01.2160p.WEB-DL.DDP5.1.Atmos.DV.HDR.H.265-GRP", "sonarr"))


CARTOONS = "sonarr-cartoons"


class OldSweepState(unittest.TestCase):
    def setUp(self):
        import tempfile
        self.dir = tempfile.mkdtemp()
        self.addCleanup(__import__("shutil").rmtree, self.dir, True)
        self.path = os.path.join(self.dir, "sweep-state.json")

    def write(self, obj):
        with open(self.path, "w") as fh:
            json.dump(obj, fh)

    def test_current_format_kept(self):
        self.write({"radarr:5:": 1700000000.0})
        self.assertEqual(T.load_sweep_state(self.path), {"radarr:5:": 1700000000.0})

    def test_old_list_of_keys_converted(self):
        self.write(["radarr:5:", "sonarr:7:2"])
        st = _testenv.quiet(T.load_sweep_state, self.path)
        self.assertEqual(set(st), {"radarr:5:", "sonarr:7:2"})

    def test_other_old_shapes_moved_aside(self):
        self.write([{"id": 5, "title": "Heat"}])         # the crash: a list the sweep called .get() on
        self.assertEqual(T.load_sweep_state(self.path), {})
        self.assertFalse(os.path.exists(self.path))
        self.assertEqual(len([f for f in os.listdir(self.dir) if f.startswith("sweep-state.old-")]), 1)


class TitleFragments(RV.Base):
    def setUp(self):
        super().setUp()
        self.cart = T.MemArr("sonarr", [], [], [], version="4.0.20",
                             items=[{"id": 1, "title": "Danny Phantom", "qualityProfileId": 1, "monitored": True}],
                             files=[{"id": 51, "seriesId": 1, "seasonNumber": 3, "releaseGroup": "Stabilized",
                                     "relativePath": "Season 3/Danny Phantom - S03E11 - D [SDTV][x264]-Stabilized.mp4",
                                     "mediaInfo": I.mi("x264", "AAC")},
                                    {"id": 52, "seriesId": 1, "seasonNumber": 3, "releaseGroup": "edge2020",
                                     "relativePath": "Season 3/Danny Phantom - S03E10 - Claw [WEBDL-1080p][x265]-edge2020.mkv",
                                     "mediaInfo": I.mi("x265", "AAC")}])
        self.cart.episodes = [{"id": 1, "seriesId": 1, "episodeFileId": 51, "title": "D-Stabilized"},
                              {"id": 2, "seriesId": 1, "episodeFileId": 52, "title": "Claw of the Wild!"}]
        self.clients[CARTOONS] = (self.cart, "sonarr", "4.0.20")
        self.sonarr.files.append({"id": 61, "seriesId": self.sonarr.items[0]["id"], "seasonNumber": 1,
                                  "releaseGroup": "Man", "mediaInfo": I.mi("x264", "AAC"),
                                  "relativePath": "Season 1/Show - S01E02 - Spider-Man [HDTV-1080p][x264]-Man.mkv"})
        self.sonarr.episodes = [{"id": 9, "seriesId": self.sonarr.items[0]["id"], "episodeFileId": 61,
                                 "title": "Spider-Man"}]

    def test_cleared_in_cartoons_legacy264_in_tiered_real_groups_kept(self):
        rc, out = self.run_cmd(T.cmd_label_fragments, apply=True)
        self.assertEqual(rc, 0, out)
        cf = {f["id"]: f["releaseGroup"] for f in self.cart.files}
        self.assertEqual(cf, {51: "", 52: "edge2020"})
        self.assertEqual(next(f for f in self.sonarr.files if f["id"] == 61)["releaseGroup"], "LEGACY264")
        self.assertIn("'Stabilized' -> '(none)'", out)

    def test_dry_run_changes_nothing(self):
        rc, out = self.run_cmd(T.cmd_label_fragments, apply=False)
        self.assertEqual([w for w in self.cart.writes], [])
        self.assertIn("1 title-fragment group(s) (dry run)", out)


class ServiceAndSourceOrder(unittest.TestCase):
    """service ranked, Hulu penalized, Bluray edges a top-service WEB of the same tier, and a large
    release still cannot replace a protected Large / high-bitrate x264 file (no name bonuses on the file, 100-point gap)"""

    def setUp(self):
        self.m = T.Model(config_path=I.CONFIG, need_overlay=False)

    def score(self, name, title, gib=None):
        R = T.Builder(self.m, name).build()
        got = T.evaluate(list(R["cfs"].values()), title, self.m.inst(name)["app"], **({"size_gib": gib} if gib else {}))
        return sum(R["scores"].get(x, 0) for x in got)

    def test_order(self):
        for n in (RADARR, SONARR):
            hulu = self.score(n, "Wu-Tang.An.American.Saga.S02E06.1080p.HULU.WEBRip.DDP5.1.x264-FLUX")
            dsnp = self.score(n, "Wu-Tang An American Saga S02E03 1080p DSNP WEB-DL DD 5 1 H 264-playWEB")
            self.assertGreater(dsnp, hulu, n)
            # Hulu Tier 1 x264 ranks with Tier 3: a Tier 3 group on any other service beats it
            self.assertGreater(self.score(n, "Wu-Tang.An.American.Saga.S02E06.1080p.DSNP.WEB-DL.DDP5.1.H.264-SiGMA"
                                          if n == RADARR else
                                          "Wu-Tang.An.American.Saga.S02E06.1080p.DSNP.WEB-DL.DDP5.1.H.264-DRACULA"), hulu, n)
            br, web = (self.score(n, "Movie.2020.1080p.BluRay.DTS.5.1.x264-DON"),
                       self.score(n, "Movie.2020.1080p.AMZN.WEB-DL.DDP5.1.H.264-FLUX"))
            self.assertGreater(br, web, n)
            # a large release: 11 GiB a movie, 8 an episode (1.1.0: an episode over 9 GiB is "too big", -30, so a
            # same-tier top-service WEB-DL ties or edges it, on purpose: the owner's call 26)
            big = 11 if n == RADARR else 8
            lbr, lweb = (self.score(n, "Movie.2020.1080p.BluRay.TrueHD.7.1.x264-DON", big),
                         self.score(n, "Movie.2020.1080p.AMZN.WEB-DL.DDP5.1.H.264-FLUX", big))
            self.assertGreater(lbr, lweb, n)
            protected = self.m.d["scores"]["large264"]          # Large legacy / high-bitrate file: no name bonuses
            self.assertLess(lbr, protected + self.m.d["thresholds"]["minUpgradeFormatScore"], n)
            sc = self.m.d["scores"]
            self.assertLess(sc["streaming_top"] - 0, self.m.d["thresholds"]["minUpgradeFormatScore"])


class BlurayUpgradesWebX265(unittest.TestCase):
    """QxR (and other x265 groups) ship a WEB encode, then a Bluray encode a month later. Movies: the Bluray
    must clear the 100-point upgrade gap over the WEB file even when the WEB carries a top service tag."""

    def test_movies_upgrade_tv_unchanged(self):
        m = T.Model(config_path=I.CONFIG, need_overlay=False)
        gap = m.d["thresholds"]["minUpgradeFormatScore"]

        def score(n, t):
            R = T.Builder(m, n).build()
            return sum(R["scores"].get(x, 0) for x in T.evaluate(list(R["cfs"].values()), t, m.inst(n)["app"]))
        web = "Movie (2025) (1080p AMZN WEB-DL x265 HEVC 10bit EAC3 5.1 Silence) [QxR]"
        for br in ("Movie (2025) (1080p BluRay x265 HEVC 10bit AAC 5.1 Silence) [QxR]",
                   "Movie (2025) (1080p BluRay x265 HEVC 10bit DTS-HD MA 5.1 Silence) [QxR]"):
            self.assertGreaterEqual(score(RADARR, br) - score(RADARR, web), gap, br)
        self.assertGreaterEqual(score(RADARR, "Movie.2025.1080p.BluRay.x265-Tigole") -
                                score(RADARR, "Movie.2025.1080p.NF.WEB-DL.x265-Tigole"), gap)
        R = T.Builder(m, SONARR).scores()
        self.assertEqual(R["x265br"], m.d["scores"]["x265br"])           # TV untouched


class ParityGuard(unittest.TestCase):
    PAUSED = ("sbSynced=1796108412\nsbSyncExit=-4\nmdState=STARTED\nmdResyncAction=check P\nmdResyncSize=23437770700\n"
              "mdResync=0\nmdResyncPos=78126096\nmdResyncDt=0\nmdResyncDb=0\n")      # a real paused check

    def test_states(self):
        self.assertEqual(T.parity_state(self.PAUSED), "paused")
        running = self.PAUSED.replace("mdResync=0", "mdResync=23437770700").replace("mdResyncDt=0", "mdResyncDt=30")
        self.assertEqual(T.parity_state(running), "running")
        self.assertEqual(T.parity_state("mdResync=0\nmdResyncPos=0\nmdResyncDt=0\n"), "idle")
        self.assertEqual(T.parity_state(""), "idle")
        # the df line and other keys around it don't confuse it
        self.assertEqual(T.parity_state("/dev/nvme2n1p1 1953514552 900000000 1053514552 47% /mnt/cache\n"
                                        + running), "running")

    def test_running_words_name_the_action(self):
        """live review 2026-12-21 (system-23): a new disk being cleared is a disk clear, not a parity check; the
        guard still waits the same way (parity_state decides that, words only here)"""
        running = self.PAUSED.replace("mdResync=0", "mdResync=23437770700").replace("mdResyncDt=0", "mdResyncDt=30")
        w = T.resync_running_words
        self.assertEqual(w(running), "parity check is running")
        self.assertIn("disk clear", w(running.replace("check P", "clear")))
        self.assertEqual(w(running.replace("check P", "recon P")), "parity sync is running")
        self.assertEqual(w(running.replace("check P", "recon D5")), "disk rebuild is running")
        self.assertEqual(w("mdResyncPos=5\nmdResync=9\n"), "parity check is running")       # no action line
        self.assertEqual(T.parity_state(running.replace("check P", "clear")), "running")       # still waits


LDR = ("/data/media/tv/Love, Death & Robots (2019)/Love, Death & Robots (2019) S01 (1080p NF Webrip x265 10bit EAC3 5.1 "
       "- Ainz)[TAoE]/Love, Death & Robots (2019) S01E18 The Secret War (1080p NF Webrip x265 10bit EAC3 5.1 - Ainz)[TAoE].mkv")


class RepairImports(RV.Base):
    """a TAoE pack scored +3250 at grab, +50 once imported (no group parsed, renamed without one)"""

    def test_group_from_release(self):
        g = lambda t: T.group_from_release(self.model, t)
        self.assertIn(g(LDR), {"TAoE", "Ainz"})
        self.assertEqual(g("Movie (2020) (1080p BluRay x265 HEVC 10bit AAC 5.1 Tigole) [QxR]"), "Tigole")
        self.assertEqual(g("Ghost Adventures S01E01 (1080p WEB x265 10bit AAC 5.1 Silence)"), "Silence")
        self.assertIsNone(g("Ghost Adventures S01E01 1080p WEB H264-NTb"))
        self.assertIsNone(g("no resolution token at all - Ainz [TAoE]"))

    def test_group_stored_but_missing_from_name_is_renamed(self):
        """the live shape: releaseGroup 'TAoE' stored, file named without it, score +50"""
        path, _, _ = self.plan()
        rc, out = self.run_cmd(T.cmd_apply, planfile=path, confirm_deletes=True)
        sid = self.sonarr.items[0]["id"]
        self.sonarr.files.append({"id": 81, "seriesId": sid, "seasonNumber": 1, "releaseGroup": "TAoE",
                                  "mediaInfo": I.mi("x265", "EAC3"),
                                  "relativePath": "Season 1/Show - S01E18 - The Secret War [WEBRip-1080p][x265].mkv"})
        self.sonarr.episodes = [{"id": 281, "seriesId": sid, "episodeFileId": 81}]
        self.sonarr.history = [{"eventType": "downloadFolderImported", "episodeId": 281, "seriesId": sid,
                                "date": "2026-12-01T16:51:39Z", "sourceTitle": LDR}]
        j = T.Journal(os.path.join(self.tmp, "j2.jsonl"))
        k = T.repair_recent_imports(self.model, {SONARR: self.clients[SONARR]}, "2026-11-30T00:00:00Z", True, j,
                                    lambda s: None)
        self.assertEqual(k, 1)
        self.assertIn({"name": "RenameFiles", "files": [81], "seriesId": sid}, self.sonarr.commands)

    def test_sets_group_and_renames(self):
        sid = self.sonarr.items[0]["id"]
        self.sonarr.files += [
            {"id": 71, "seriesId": sid, "seasonNumber": 1, "releaseGroup": "", "mediaInfo": I.mi("x265", "EAC3"),
             "relativePath": "Season 1/Show - S01E18 - The Secret War [WEBRip-1080p][x265].mkv"},
            {"id": 72, "seriesId": sid, "seasonNumber": 1, "releaseGroup": "NTb", "mediaInfo": I.mi("x264", "EAC3"),
             "relativePath": "Season 1/Show - S01E19 - Other [WEBDL-1080p][h264]-NTb.mkv"}]
        self.sonarr.episodes = [{"id": 181, "seriesId": sid, "episodeFileId": 71},
                                {"id": 191, "seriesId": sid, "episodeFileId": 72}]
        self.sonarr.history = [
            {"eventType": "downloadFolderImported", "episodeId": 181, "seriesId": sid, "date": "2026-12-01T16:51:39Z",
             "sourceTitle": LDR, "data": {"droppedPath": LDR}},
            {"eventType": "downloadFolderImported", "episodeId": 191, "seriesId": sid, "date": "2026-12-01T16:52:00Z",
             "sourceTitle": "Show.S01E19.1080p.WEB.H264-NTb"},
            {"eventType": "grabbed", "episodeId": 181, "seriesId": sid, "date": "2026-12-01T16:40:00Z", "sourceTitle": LDR}]
        j = T.Journal(os.path.join(self.tmp, "j.jsonl"))
        dry = T.repair_recent_imports(self.model, {SONARR: self.clients[SONARR]}, "2026-11-30T00:00:00Z", False, j,
                                      lambda s: None)
        self.assertEqual(dry, 1)                                   # found, not changed
        self.assertEqual(next(f for f in self.sonarr.files if f["id"] == 71)["releaseGroup"], "")
        k = T.repair_recent_imports(self.model, {SONARR: self.clients[SONARR]}, "2026-11-30T00:00:00Z", True, j,
                                    lambda s: None)
        self.assertEqual(k, 1)
        self.assertIn(next(f for f in self.sonarr.files if f["id"] == 71)["releaseGroup"], {"TAoE", "Ainz"})
        self.assertEqual(next(f for f in self.sonarr.files if f["id"] == 72)["releaseGroup"], "NTb")
        self.assertIn({"name": "RenameFiles", "files": [71], "seriesId": sid}, self.sonarr.commands)
        # nothing older than `since` is touched
        self.sonarr.files[-2]["releaseGroup"] = ""
        self.assertEqual(T.repair_recent_imports(self.model, {SONARR: self.clients[SONARR]}, "2026-12-02T00:00:00Z",
                                                 True, j, lambda s: None), 0)


class GroupsFromHistory(unittest.TestCase):
    """truncated names of ranked groups, new Tier 3 groups, public re-uploaders as last resort"""

    def test_matches(self):
        m = T.Model(config_path=I.CONFIG, need_overlay=False)
        R = T.Builder(m, SONARR).build()
        ev = lambda t, g: {x for x in T.evaluate(list(R["cfs"].values()), t, "sonarr", group=g) if "Tier" in x or "LQ" in x}
        self.assertEqual(ev("Parenthood S06E10 1080p AMZN WEB-DL DDP5 1 H 264-CasStu", "CasStu"), {"x264 Tier 1"})
        self.assertEqual(ev("Show S02E01 1080p NF WEB-DL DDP5 1 H 264-play", "play"), {"x264 Tier 2"})
        self.assertEqual(ev("Show.S01E01.1080p.WEB.H264-DiMEPiECE", "DiMEPiECE"), {"x264 Tier 2"})
        self.assertEqual(ev("Show.S01E01.1080P.WEB.H264-POKE", "POKE"), {"x264 Tier 3"})
        self.assertEqual(ev("Show.S01E01.1080p.WEB.H264-TRB", "TRB"), {"x264 Tier 3"})
        self.assertEqual(ev("Show.S01E01.1080p.WEB.x265-TRB", "TRB"), {"x265 Tier 8 compact (NeoNoir, HODL, EmHD)"})
        self.assertEqual(ev("Top Gear S22E02 1080p HDTV x264-SneaKyTPB", "SneaKyTPB"), {"LQ groups (last resort)"})
        self.assertEqual(ev("Show S01E01 1080p WEB H264-player", "player"), set())      # alias doesn't over-match


if __name__ == "__main__":
    unittest.main()
