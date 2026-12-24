"""Sonarr 5: quality sizes per profile, multi-stream audio, grouped queue records, episode TVDB ids in plex-addedat,
and plan -> apply -> verify -> drift -> restore end to end on a Sonarr 5 MemArr. What MemArr does in v5 mode follows
Sonarr's develop (v5) source; docs/sonarr-v5.md has the links. Sonarr 5 is tested (TESTED_MAJOR sonarr 5, after a
live test); the shut-gate path is still exercised here with the gate pinned back to 4, and
/qualitydefinition/update stays refused on v5 either way.
Offline. Run: python3 -m unittest discover -s tests -v"""
import copy, glob, io, json, os, sys, time, unittest
from contextlib import redirect_stdout
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.dirname(HERE))
import _testenv  # noqa: E402,F401  each test starts clean (tests/_testenv.py)
import arrtool as T  # noqa: E402
import test_integration as I  # noqa: E402

V5 = "5.0.0.3119"
SIZES = {"WEBDL-1080p": (4, 100, 5), "WEBRip-1080p": (4, 100, None), "Bluray-1080p": (25, 400, 95),
         "HDTV-1080p": (4, None, None), "BR-DISK": (None, None, None)}


def with_sizes(profile, sizes=SIZES):
    """a profile as Sonarr's migration 207 leaves it: every quality item (and those inside groups) carries the old
    global min/max/preferred size"""
    p = copy.deepcopy(profile)
    for it in T.leaf_items(p):
        mn, mx, pr = sizes.get(it["quality"]["name"], (None, None, None))
        it.update(minSize=mn, maxSize=mx, preferredSize=pr)
    return p


def sizes_of(profile):
    return {it["quality"]["name"]: (it.get("minSize"), it.get("maxSize"), it.get("preferredSize"))
            for it in T.leaf_items(profile)}


class GatedMemArr(T.MemArr):
    """a MemArr behind the same write refusals Client applies from version_gate"""
    write_block = None
    blocked_paths = {}

    def _gate(self, method, path):
        if self.write_block:
            T.die(f"BLOCKED: {method} {path} on sonarr: {self.write_block}")
        if path.split("?")[0] in (self.blocked_paths or {}):
            T.die(f"BLOCKED: {method} {path} on sonarr: {self.blocked_paths[path.split('?')[0]]}")

    def post(self, path, body):
        self._gate("POST", path)
        return super().post(path, body)

    def put(self, path, body):
        self._gate("PUT", path)
        return super().put(path, body)

    def delete(self, path):
        self._gate("DELETE", path)
        return super().delete(path)


# ---------------------------------------------------------------- the test double
class MemArrV5(unittest.TestCase):
    def mem(self, profiles=None):
        prof = {"id": 1, "name": "1080p", "cutoff": 1000, "items": I.quality_items(), "formatItems": []}
        qdefs = [{"id": 1, "quality": {"id": 3, "name": "WEBDL-1080p"}, "minSize": 4, "maxSize": 100,
                  "preferredSize": 5}]
        return T.MemArr("sonarr", profiles=profiles or [with_sizes(prof)], qdefs=qdefs, version=V5)

    def test_global_sizes_are_null_and_items_carry_them(self):
        m = self.mem()
        self.assertTrue(m.v5)
        self.assertEqual([(q["minSize"], q["maxSize"], q["preferredSize"]) for q in m.get("/qualitydefinition")],
                         [(None, None, None)])
        grp = m.get("/qualityprofile")[0]["items"][0]
        self.assertIn("minSize", grp)                                     # groups have the fields too (null)
        self.assertEqual(sizes_of(m.get("/qualityprofile")[0])["Bluray-1080p"], (25, 400, 95))

    def test_put_without_size_fields_sets_them_null(self):
        m = self.mem()
        p = m.get("/qualityprofile")[0]
        for it in T.leaf_items(p):
            for k in ("minSize", "maxSize", "preferredSize"):
                it.pop(k)
        m.put("/qualityprofile/1", p)
        self.assertEqual(sizes_of(m.get("/qualityprofile")[0])["Bluray-1080p"], (None, None, None))

    def test_qualitydefinition_update_overwrites_every_profile(self):
        # what the v3 endpoint does on Sonarr 5 (QualityProfileService.UpdateAllSizeLimits): all three sizes, all
        # profiles. A floor raise sent there would wipe every profile's max: why version_gate refuses it on v5.
        m = self.mem()
        m.put("/qualitydefinition/update", [{"id": 1, "quality": {"id": 3, "name": "WEBDL-1080p"}, "minSize": 10,
                                             "maxSize": None, "preferredSize": None}])
        self.assertEqual(sizes_of(m.get("/qualityprofile")[0])["WEBDL-1080p"], (10, None, None))
        self.assertIsNone(m.get("/qualitydefinition")[0]["minSize"])

    def test_profile_validation(self):
        m = self.mem()
        p = m.get("/qualityprofile")[0]
        p["items"][1].update(minSize=10, preferredSize=5)                 # preferred under min: Sonarr says 400
        with self.assertRaises(RuntimeError):
            m.put("/qualityprofile/1", p)

    def test_v4_mode_unchanged(self):
        m = T.MemArr("sonarr", profiles=[{"id": 1, "items": I.quality_items()}], version="4.0.20")
        self.assertFalse(m.v5)
        self.assertNotIn("minSize", m.get("/qualityprofile")[0]["items"][0])


# ---------------------------------------------------------------- merges keep item fields
class MergesKeepSizes(unittest.TestCase):
    def test_bluray_hdtv_and_remux_moved_into_groups_keep_their_sizes(self):
        prof = {"id": 1, "name": "1080p", "cutoff": 7, "items": [
            {"quality": {"id": 7, "name": "Bluray-1080p"}, "items": [], "allowed": True,
             "minSize": 25, "maxSize": 400, "preferredSize": 95},
            {"id": 1001, "name": "WEB 1080p", "allowed": True, "minSize": None, "maxSize": None,
             "preferredSize": None, "items": [
                 {"quality": {"id": 3, "name": "WEBDL-1080p"}, "items": [], "allowed": True,
                  "minSize": 4, "maxSize": 100, "preferredSize": 5}]},
            {"quality": {"id": 9, "name": "HDTV-1080p"}, "items": [], "allowed": True,
             "minSize": 3, "maxSize": 80, "preferredSize": None},
            {"quality": {"id": 30, "name": "Remux-1080p"}, "items": [], "allowed": True,
             "minSize": 30, "maxSize": 500, "preferredSize": 200}], "formatItems": []}
        ch = T.merge_qualities(prof)
        self.assertEqual(len(ch), 2, ch)
        T.apply_profile(prof, {}, {}, {}, {"merge_remux": True})
        s = sizes_of(prof)
        self.assertEqual(s["Bluray-1080p"], (25, 400, 95))
        self.assertEqual(s["HDTV-1080p"], (3, 80, None))
        self.assertEqual(s["Remux-1080p"], (30, 500, 200))
        self.assertEqual(s["WEBDL-1080p"], (4, 100, 5))
        grp = prof["items"][0]
        self.assertIn("preferredSize", grp)                               # the group's own fields are kept too
        self.assertTrue(all("id" not in x for x in grp["items"]))         # only groups carry an id
        self.assertEqual(prof["cutoff"], 1001)


# ---------------------------------------------------------------- audio
class AudioStreams(unittest.TestCase):
    def setUp(self):
        self.model = T.Model(config_path=I.CONFIG, need_overlay=False)

    def test_codec_and_profile_are_read_together(self):
        mi = {"videoCodec": "x264", "audioStreams": [{"codec": "DTS", "profile": "DTS-HD MA", "channels": 5.1}]}
        self.assertEqual(T.audio_codecs(mi), ["DTS DTS-HD MA"])
        self.assertTrue(T.is_lossless_x264(self.model, {"mediaInfo": mi}))

    def test_a_lossless_second_track_counts(self):
        mi = {"videoCodec": "x264", "audioCodec": "AAC", "audioStreams": [
            {"codec": "AAC", "profile": "LC", "channels": 2, "title": "Commentary"},
            {"codec": "TrueHD Atmos", "profile": "Dolby TrueHD + Dolby Atmos", "channels": 7.1}]}
        self.assertTrue(T.is_lossless_x264(self.model, {"mediaInfo": mi}))
        self.assertEqual(T.audio_info(mi)["codec"], "AAC")                # the primary track is unchanged

    def test_lossy_only_and_flat_fields(self):
        mi = {"videoCodec": "x264", "audioStreams": [{"codec": "EAC3", "profile": None}, {"codec": "AC3"}]}
        self.assertFalse(T.is_lossless_x264(self.model, {"mediaInfo": mi}))
        self.assertTrue(T.is_lossless_x264(self.model, {"mediaInfo": {"videoCodec": "x264", "audioCodec": "FLAC"}}))
        self.assertFalse(T.is_lossless_x264(self.model, {"mediaInfo": {"videoCodec": "x265", "audioCodec": "FLAC"}}))

    def test_dts_hd_high_resolution_is_lossy(self):
        """N9-2: DTS-HD HRA carries the DTS-HD name and is lossy; only DTS-HD MA is lossless"""
        for prof, lossless in (("DTS-HD HRA", False), ("DTS-HD High Resolution Audio", False), ("DTS-HD MA", True),
                               ("DTS-HD MA + DTS:X IMAX", True)):
            mi = {"videoCodec": "x264", "audioStreams": [{"codec": "DTS", "profile": prof}]}
            self.assertEqual(T.is_lossless_x264(self.model, {"mediaInfo": mi}), lossless, prof)
            self.assertEqual(T.is_lossless_x264(self.model, {"mediaInfo": {"videoCodec": "h264", "audioCodec": prof}}),
                             lossless, prof)


# ---------------------------------------------------------------- queue records
class GroupedQueue(unittest.TestCase):
    GROUPED = {"id": 77, "downloadId": "G1", "title": "Show.S01E01E02.1080p.WEB.H264-GRP", "seriesId": 3,
               "episodeIds": [11, 12], "seasons": [{"seasonNumber": 1}], "size": 4e9, "protocol": "usenet",
               "series": {"title": "Show", "qualityProfileId": 1, "runtime": 50},
               "episodes": [{"id": 11, "monitored": False, "hasFile": False},
                            {"id": 12, "monitored": False, "hasFile": False}]}

    def test_counts_and_ids(self):
        v3 = [{"id": 1, "episodeId": 11, "episode": {"id": 11}}, {"id": 2, "episodeId": 12, "episode": {"id": 12}}]
        self.assertFalse(T.queue_grouped(v3[0]))
        self.assertEqual(T.queue_episode_count(v3), 2)
        self.assertTrue(T.queue_grouped(self.GROUPED))
        self.assertEqual(T.queue_episode_count([self.GROUPED]), 2)
        self.assertEqual(T.queue_episode_ids([self.GROUPED]), [11, 12])
        self.assertEqual(T.row_loop_key("sonarr", [self.GROUPED]), "3:11,12")

    def test_unmonitored_needs_every_episode_listed(self):
        self.assertEqual(T._orphan_or_unmonitored("sonarr", [self.GROUPED])[0], "unmonitored")
        partial = dict(self.GROUPED, episodes=self.GROUPED["episodes"][:1])
        self.assertEqual(T._orphan_or_unmonitored("sonarr", [partial]), (None, ""))

    def test_grouped_record_is_never_removed(self):
        b = I.Integration("run")
        b.setUp()
        self.addCleanup(b.tearDown)
        # every episode unmonitored: normally removable (an unmatched download no longer is: it is never removed)
        b.sonarr.queue = [dict(self.GROUPED)]
        cfg = T.queue_clean_settings(b.model)
        cfg["categories"]["unmonitored"] = True
        rows = T.queue_clean(b.model, "sonarr", b.sonarr, "sonarr", cfg, {}, time.time(), {})
        self.assertEqual(len(rows), 1, rows)
        self.assertFalse(rows[0]["act"])
        self.assertIn("grouped", rows[0]["held"])
        b.sonarr.queue = [{"id": 5, "downloadId": "G2", "episodeId": 11, "seriesId": 3, "protocol": "usenet",
                           "series": {"title": "Show", "qualityProfileId": 1, "runtime": 50},
                           "episode": {"id": 11, "monitored": False, "hasFile": False},
                           "title": "Show.S01E01.1080p.WEB.H264-GRP"}]
        rows = T.queue_clean(b.model, "sonarr", b.sonarr, "sonarr", cfg, {}, time.time(), {})
        self.assertNotIn("held", rows[0])

    def test_queue_review_does_not_delete_a_grouped_record(self):
        b = I.Integration("run")
        b.setUp()
        self.addCleanup(b.tearDown)
        rec = dict(self.GROUPED, title="Show.S01E01E02.1080p.WEB.H264-GRP", episodes=[
            {"id": 11, "monitored": True, "hasFile": True, "episodeFileId": 102},
            {"id": 12, "monitored": True, "hasFile": True, "episodeFileId": 102}])
        rec["series"] = {"title": "Example Sitcom", "qualityProfileId": 2, "runtime": 22}
        b.sonarr.files.append({"id": 102, "seriesId": 3, "seasonNumber": 1, "size": 0.35e9, "releaseGroup": "NTb",
                               "mediaInfo": I.mi("x264", "EAC3", "0:22:00")})
        b.sonarr.queue = [rec]
        rows = T.queue_review(b.model, "sonarr", b.sonarr, "sonarr")
        self.assertEqual(rows[0]["episodes"], 2)
        self.assertTrue(rows[0].get("grouped"))
        self.assertIn("x264 on an Efficient show", rows[0]["why"])
        rc, out = b.run_cmd(T.cmd_queue_review, apply=True)
        self.assertIn("not removed", out)
        self.assertFalse([w for w in b.sonarr.writes if w[0] == "DELETE"])


# ---------------------------------------------------------------- plex-addedat: episode TVDB ids
class EpisodeIds(unittest.TestCase):
    IDX = {"tvdbep:900": [("rkA", 1000)], "tvdb:555:1:2": [("rkB", 2000)], "tvdb:555:1:3": [("rkA", 1000)]}

    def test_episode_id_wins_and_a_disagreement_is_reported(self):
        hits, keys, warn = T.addedat_hits(self.IDX, ["tvdbep:900", "tvdb:555:1:2"])
        self.assertEqual(hits, [("rkA", 1000)])
        self.assertEqual(keys, ["tvdbep:900"])
        self.assertIn("alternate ordering", warn)
        hits, keys, warn = T.addedat_hits(self.IDX, ["tvdbep:900", "tvdb:555:1:3"])
        self.assertEqual((hits, warn), ([("rkA", 1000)], None))

    def test_falls_back_to_season_episode_on_the_official_order_only(self):
        hits, keys, warn = T.addedat_hits(self.IDX, ["tvdbep:901", "tvdb:555:1:2"], "official")
        self.assertEqual((hits, keys, warn), ([("rkB", 2000)], ["tvdb:555:1:2"], None))
        hits, keys, warn = T.addedat_hits(self.IDX, ["tvdbep:901", "tvdb:555:1:2"], "dvd")
        self.assertEqual(hits, [])
        self.assertIn("'dvd' ordering", warn)
        hits, keys, _ = T.addedat_hits(self.IDX, ["tvdb:555:1:2"])                # no episode id from the arr
        self.assertEqual(hits, [("rkB", 2000)])

    def test_plex_episode_guid(self):
        self.assertEqual(T.plex_episode_tvdb({"Guid": [{"id": "imdb://tt1"}, {"id": "tvdb://900"}]}), "900")
        self.assertIsNone(T.plex_episode_tvdb({"Guid": []}))

    def test_section_items_index_the_episode_guid(self):
        class PC:
            def paged(self, base, type, includeGuids=None):
                if type == 2:
                    return [{"ratingKey": "1", "Guid": [{"id": "tvdb://555"}]}]
                ep = {"ratingKey": "rkA", "grandparentRatingKey": "1", "parentIndex": 1, "index": 3, "addedAt": 1000}
                return [dict(ep, Guid=[{"id": "tvdb://900"}])] if includeGuids else [ep]
        idx = T.plex_section_items(PC(), {"key": "2", "type": "show"})
        self.assertEqual(idx["tvdbep:900"], [("rkA", 1000)])
        self.assertEqual(idx["tvdb:555:1:3"], [("rkA", 1000)])

    def test_describe_puts_the_episode_id_first(self):
        cli = mock.Mock()
        info = T._ArrItems(cli, "sonarr")
        u = {"imp": {"episode": {"id": 1, "tvdbId": 900, "seasonNumber": 1, "episodeNumber": 2, "seriesId": 5},
                     "series": {"id": 5, "title": "Echo", "tvdbId": 555, "seasonType": "dvd"}}, "del": {}}
        keys, title, item = info.describe(1, u)
        self.assertEqual(keys, ["tvdbep:900", "tvdb:555:1:2"])
        self.assertEqual(item["seasonType"], "dvd")


# ---------------------------------------------------------------- plan / apply / verify / drift / restore
class SonarrV5EndToEnd(unittest.TestCase):
    setUp_base = I.Integration.setUp
    tearDown = I.Integration.tearDown
    run_cmd = I.Integration.run_cmd

    def setUp(self):
        self.setUp_base()
        old = self.sonarr
        profiles = [with_sizes(p) for p in old.profiles]
        qdefs = [dict(q, minSize=None) for q in old.qdefs]
        self.sonarr = GatedMemArr("sonarr", old.cfs, profiles, qdefs, items=old.items, files=old.files, version=V5)
        self.clients["sonarr"] = (self.sonarr, "sonarr", V5)
        self.before = copy.deepcopy(self.sonarr.profiles)
        clients = self.clients

        def connect(model, only=None, journal=None, need_all_listed=False, undo=False, queue_clean=False):
            model.unreachable = []
            out = {}
            for k, v in clients.items():
                if only and k not in only:
                    continue
                if model.protected(k):
                    v = (I.Guarded(v[0], model, k, undo, queue_clean),) + tuple(v[1:])
                elif k == "sonarr":              # what connect does with /system/status
                    v[0].write_block, v[0].blocked_paths = T.version_gate(model, "sonarr", V5)
                out[k] = v
            return out
        T.connect = connect

    def plan_file(self, out):
        return out.split("plan file: ")[1].split()[0]

    def test_plan_apply_verify_drift_restore(self):
        self.assertEqual(T.TESTED_MAJOR["sonarr"], 5)                      # tested live
        gate = mock.patch.dict(T.TESTED_MAJOR, {"sonarr": 4})               # the path an untested major takes
        gate.start()
        self.addCleanup(gate.stop)
        # read-only on Sonarr 5 with the gate shut: plan works and plans sizes per profile, never globally
        rc, out = self.run_cmd(T.cmd_plan)
        self.assertEqual(rc, 0, out)
        with open(self.plan_file(out)) as fh:
            ops = json.load(fh)["instances"]["sonarr"]["ops"]
        self.assertIsNone(ops["qdef_update"])
        su = {p["name"]: {r["quality"]: r for r in p["sizes"]} for p in ops["size_update"]}
        self.assertEqual(set(su), {"1080p", "1080p" + T.SEP + "Efficient"})
        self.assertEqual(su["1080p"]["WEBDL-1080p"]["preferred"], [5, 10])  # preferred raised with the floor
        self.assertNotIn("Bluray-1080p", su["1080p"])                       # 25 stays: raise only
        self.assertIn("SIZE FLOOR  profile '1080p'", out)
        self.assertNotIn("/qualitydefinition/update", T.planned_write_paths(ops))
        # writes stay refused on Sonarr 5 until the owner allows it: nothing written
        with self.assertRaisesRegex(T.Abort, "BLOCKED before any write"):
            self.run_cmd(T.cmd_apply, planfile=self.plan_file(out))
        self.assertEqual([w for w in self.sonarr.writes if w[0] != "GET"], [])
        # the owner's override (here, inside this test only)
        self.model.c["decisions"]["allow_untested_arr_versions"] = ["sonarr 5"]
        gate.stop()
        rc, out = self.run_cmd(T.cmd_plan)
        self.assertEqual(rc, 0, out)
        rc, out = self.run_cmd(T.cmd_apply, planfile=self.plan_file(out))
        self.assertEqual(rc, 0, out)
        self.assertIn("APPLY OK", out)
        self.assertNotIn(("PUT", "/qualitydefinition/update"), self.sonarr.writes)
        self.assertTrue(all(q["minSize"] is None for q in self.sonarr.qdefs))
        for p in self.sonarr.profiles:
            s = sizes_of(p)
            self.assertEqual(s["WEBDL-1080p"], (10, 100, 10), p["name"])
            self.assertEqual(s["WEBRip-1080p"], (10, 100, None), p["name"])
            self.assertEqual(s["HDTV-1080p"], (10, None, None), p["name"])
            self.assertEqual(s["Bluray-1080p"], (25, 400, 95), p["name"])   # stricter floor and max kept
            self.assertEqual(s["BR-DISK"], (None, None, None), p["name"])
        self.assertIn("1080p" + T.SEP + "Keep", {p["name"] for p in self.sonarr.profiles})   # created with them
        self.assertIn("  size floors set in profile '1080p'", out)
        R = T.Builder(self.model, "sonarr").build()
        self.assertEqual(T.invariants(self.model, "sonarr", R, self.sonarr.cfs, self.sonarr.profiles,
                                      profiles_before=self.before), [])
        ops, _ = T.plan_instance(self.model, "sonarr", "sonarr", T.read_live(self.sonarr, "sonarr"))
        self.assertEqual(T.count_ops(ops), 0, T.describe(ops))
        rc, out = self.run_cmd(T.cmd_verify)
        self.assertEqual(rc, 0, out)
        rc, out = self.run_cmd(T.cmd_drift)
        self.assertEqual(rc, 0, out)
        # a size changed by hand is drift, by profile
        self.sonarr.profiles[0]["items"][0]["items"][0]["minSize"] = 6
        rc, out = self.run_cmd(T.cmd_drift)
        self.assertEqual(rc, 1, out)
        self.assertIn("under 10 MB/min", out)
        # restore the pre-apply backup: the sizes come back inside the profiles, /qualitydefinition is not written
        bdir = sorted(glob.glob(os.path.join(self.model.state_dir, "pre-apply-*")))[-1]
        rc, out = self.run_cmd(T.cmd_restore, dir=bdir, apply=True, understood=True, only=["sonarr"])
        self.assertEqual(rc, 0, out)
        self.assertIn("quality sizes: restored inside the profiles", out)
        self.assertNotIn(("PUT", "/qualitydefinition/update"), self.sonarr.writes)
        now = {p["name"]: sizes_of(p) for p in self.sonarr.profiles}
        for p in self.before:
            self.assertEqual(now[p["name"]], sizes_of(p), p["name"])

    def test_v4_backup_restored_onto_v5_moves_global_sizes_into_profiles(self):
        snap = {"instance": "sonarr", "app": "sonarr", "version": "4.0.20",
                "customformat": self.sonarr.cfs, "config/naming": {"id": 1}, "config/mediamanagement": {"id": 1},
                "qualityprofile": [dict(p, items=I.quality_items()) for p in self.before],   # v4: no item sizes
                "qualitydefinition": [{"id": 1, "quality": {"id": 3, "name": "WEBDL-1080p"}, "minSize": 7,
                                       "maxSize": 120, "preferredSize": 30},
                                      {"id": 2, "quality": {"name": "Bluray-1080p"}, "minSize": 25, "maxSize": None,
                                       "preferredSize": None}],
                "profile_map": {}}
        self.model.c["decisions"]["allow_untested_arr_versions"] = ["sonarr 5"]
        self.sonarr.write_block, self.sonarr.blocked_paths = T.version_gate(self.model, "sonarr", V5)
        self.assertIn("/qualitydefinition/update", self.sonarr.blocked_paths)     # refused even when allowed
        buf = io.StringIO()
        with redirect_stdout(buf):
            T.restore_instance(self.sonarr, "sonarr", snap, [], V5)
        self.assertIn("where quality sizes were global", buf.getvalue())
        for p in self.sonarr.profiles:
            s = sizes_of(p)
            self.assertEqual(s["WEBDL-1080p"], (7, 120, 30))
            self.assertEqual(s["Bluray-1080p"], (25, None, None))
            self.assertEqual(s["HDTV-1080p"], (None, None, None))       # not in the backup's definitions: null
        self.assertNotIn(("PUT", "/qualitydefinition/update"), self.sonarr.writes)
        self.assertIsNone(T.restore_sizes_note("sonarr", {"version": "5.0.0"}, V5))
        self.assertIn("not restored", T.restore_sizes_note("sonarr", {"version": "5.0.0"}, "4.0.20"))

    def test_a_release_profile_for_any_indexer_is_never_saved(self):
        """Sonarr 5's v3 API turns indexerId 0 into a list that matches no indexer (Sonarr issue 9418)"""
        live = {"releaseprofiles": [{"id": 1, "name": "a", "enabled": True, "required": [], "ignored": ["x"],
                                     "indexerId": 0, "tags": []}],
                "indexers": [{"id": 5, "name": "Example"}], "tags": [], "sizes_in_profiles": True}
        for want in ([{"name": "a", "ignored": ["y"]}], [{"name": "new", "ignored": ["y"]}]):
            with self.assertRaisesRegex(T.Abort, "9418"):
                T.plan_release_profiles("sonarr", want, live)
            self.assertTrue(T.plan_release_profiles("sonarr", want, dict(live, sizes_in_profiles=False))[0])
        self.assertEqual(T.plan_release_profiles("sonarr", [{"name": "a", "ignored": ["x"]}], live)[0], [])
        self.assertTrue(T.plan_release_profiles("sonarr", [{"name": "a", "ignored": ["y"], "indexer": "example"}],
                                                live)[0])
        # a restore skips it in words, and still restores the rest
        self.sonarr.releaseprofile = [dict(live["releaseprofiles"][0], ignored=["z"]),
                                      {"id": 2, "name": "b", "indexerId": 5, "ignored": ["z"]}]
        buf = io.StringIO()
        with redirect_stdout(buf):
            T.restore_extra_profiles(self.sonarr, "sonarr", {"releaseprofile": [
                live["releaseprofiles"][0], {"id": 2, "name": "b", "indexerId": 5, "ignored": ["q"]}]}, V5)
        self.assertEqual([x["ignored"] for x in self.sonarr.releaseprofile], [["z"], ["q"]])
        self.assertIn("release profile 'a' not restored", buf.getvalue())

    def test_lowering_a_profile_floor_fails_the_invariants(self):
        R = T.Builder(self.model, "sonarr").build()
        after = copy.deepcopy(self.before)
        T.leaf_items(after[0]).__next__()["minSize"] = 2                    # WEBDL-1080p 4 -> 2
        f = T.invariants(self.model, "sonarr", R, self.sonarr.cfs, after, profiles_before=self.before)
        self.assertTrue(any("would be lowered" in x for x in f), f)
        self.assertTrue(any("under 10" in x for x in f), f)

    def test_readback_catches_sizes_the_arr_dropped(self):
        self.model.c["decisions"]["allow_untested_arr_versions"] = ["sonarr 5"]
        rc, out = self.run_cmd(T.cmd_plan)
        real_put = self.sonarr.put

        def put(path, body):          # an arr that silently drops the item sizes on a profile PUT
            if path.startswith("/qualityprofile/"):
                body = copy.deepcopy(body)
                for it in T.leaf_items(body):
                    it.pop("minSize", None)
            return real_put(path, body)
        self.sonarr.put = put
        rc, out = self.run_cmd(T.cmd_apply, planfile=self.plan_file(out))
        self.assertEqual(rc, 1, out)
        self.assertIn("read-back mismatch", out)

    def test_read_live_knows_the_version(self):
        live = T.read_live(self.sonarr, "sonarr")
        self.assertTrue(live["sizes_in_profiles"])
        self.assertNotIn("sizes_in_profiles", T.read_live(self.radarr, "radarr"))
        self.assertTrue(T.sizes_in_profiles("sonarr", "5.0.0"))
        self.assertFalse(T.sizes_in_profiles("sonarr", "4.0.20"))
        self.assertFalse(T.sizes_in_profiles("radarr", "7.0.3"))
        self.assertFalse(T.sizes_in_profiles("sonarr", None))


class TestedGate(unittest.TestCase):
    def test_sonarr_5_writes_without_override_but_never_qdef_update(self):
        model = type("M", (), {"dec": {}})()
        block, paths = T.version_gate(model, "sonarr", "5.0.0.3041")
        self.assertIsNone(block)
        self.assertIn("/qualitydefinition/update", paths)
        block, _ = T.version_gate(model, "sonarr", "6.0.0.1")
        self.assertIn("newer than this tool was tested on", block)
        block, paths = T.version_gate(model, "sonarr", "4.0.20.3014")
        self.assertIsNone(block)
        self.assertEqual(paths, {})


if __name__ == "__main__":
    unittest.main()
