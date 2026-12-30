"""Group 6 modes: the upgrade search on protected libraries (sweep.protected_libraries), user-defined custom formats
and the day-one simulator. Offline.
Run: python3 -m unittest discover -s tests -v"""
import copy, json, os, sys, tempfile, time, unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.dirname(HERE))
import _testenv  # noqa: E402,F401  each test starts clean (tests/_testenv.py)
from _scripts import assert_scripts_ok  # noqa: E402  the page script contract (1.1.0)
import arrtool as T  # noqa: E402
import test_adversarial as RV  # noqa: E402
import test_integration as I  # noqa: E402
import test_container as C  # noqa: E402
import service as S  # noqa: E402


def movie(i, **kw):
    return dict({"id": i, "title": f"Plain Title {i}", "isAvailable": True, "tags": [], "tmdbId": 100 + i,
                 "qualityProfileId": 1, "monitored": True}, **kw)


def config_with(**changes):
    with open(I.CONFIG) as fh:
        c = json.load(fh)
    for k, v in changes.items():
        c[k] = v
    d = tempfile.mkdtemp()
    p = os.path.join(d, "instances.json")
    with open(p, "w") as fh:
        json.dump(c, fh)
    return p


class SweepSearchShapes(unittest.TestCase):
    """a protected library's client may send the sweep's search commands, in their exact shapes, and nothing else"""

    def cli(self, app="radarr", on=True):
        c = _testenv.offline_client("http://127.0.0.1:9", "k", app, "radarr-archive", True)
        c.sweep_search = on
        return c

    def test_radarr_one_movie_only(self):
        c = self.cli()
        self.assertTrue(c._sweep_search_write("POST", "/command", {"name": "MoviesSearch", "movieIds": [4]}))
        for body in ({"name": "MoviesSearch", "movieIds": [4, 5]}, {"name": "MoviesSearch", "movieIds": ["4"]},
                     {"name": "MoviesSearch", "movieIds": [True]}, {"name": "RefreshMovie", "movieIds": [4]},
                     {"name": "MoviesSearch", "movieIds": [4], "extra": 1}, {"name": "MissingMoviesSearch"}):
            self.assertFalse(c._sweep_search_write("POST", "/command", body), body)
        self.assertFalse(c._sweep_search_write("PUT", "/qualityprofile/1", {"id": 1}))
        self.assertFalse(c._sweep_search_write("POST", "/release", {"guid": "x", "indexerId": 1}))

    def test_sonarr_episode_and_season(self):
        c = self.cli("sonarr")
        self.assertTrue(c._sweep_search_write("POST", "/command", {"name": "EpisodeSearch", "episodeIds": [1, 2]}))
        self.assertTrue(c._sweep_search_write("POST", "/command",
                                              {"name": "SeasonSearch", "seriesId": 3, "seasonNumber": 1}))
        self.assertFalse(c._sweep_search_write("POST", "/command", {"name": "EpisodeSearch", "episodeIds": [1, 2, 3]}))
        self.assertFalse(c._sweep_search_write("POST", "/command", {"name": "SeriesSearch", "seriesId": 3}))
        self.assertFalse(c._sweep_search_write("POST", "/command", {"name": "MoviesSearch", "movieIds": [4]}))

    def test_off_refuses_and_the_request_is_blocked(self):
        c = self.cli(on=False)
        self.assertFalse(c._sweep_search_write("POST", "/command", {"name": "MoviesSearch", "movieIds": [4]}))
        with self.assertRaisesRegex(T.Abort, "BLOCKED"):
            c.post("/command", {"name": "MoviesSearch", "movieIds": [4]})

    def test_on_still_blocks_every_other_write(self):
        c = self.cli()
        with self.assertRaisesRegex(T.Abort, "BLOCKED"):
            c.put("/qualityprofile/1", {"id": 1})
        with self.assertRaisesRegex(T.Abort, "BLOCKED"):
            c.post("/command", {"name": "RefreshMovie", "movieIds": [4]})


class ProtectedConfig(unittest.TestCase):
    def test_a_managed_library_is_refused(self):
        p = config_with(sweep={"protected_libraries": ["radarr"]})
        with self.assertRaisesRegex(T.Abort, "managed already"):
            T.Model(config_path=p, need_overlay=False)

    def test_not_a_list_is_refused(self):
        p = config_with(sweep={"protected_libraries": "radarr-archive"})
        with self.assertRaisesRegex(T.Abort, "list of library names"):
            T.Model(config_path=p, need_overlay=False)

    def test_protect_and_unlisted_names_load(self):
        p = config_with(sweep={"protected_libraries": ["radarr-archive", "radarr-other"]})
        m = T.Model(config_path=p, need_overlay=False)
        self.assertEqual(T.sweep_protected(m), {"radarr-archive", "radarr-other"})


class ProtectedSweep(RV.Base):
    def setUp(self):
        super().setUp()
        self.disney.wanted_missing_records = [movie(7), movie(8, isAvailable=False)]
        self.disney.items.append(movie(7))
        # as in a real app, the title's profile exists: 1.2.8 reads it right before the search (left_alone_now)
        self.disney.profiles.append({"id": 1, "name": "Archive 1080p"})

    def rows(self, listed):
        sw = {"protected_libraries": ["radarr-archive"]} if listed else {}
        with RV_quiet():
            return T.wanted_targets(self.model, {"radarr-archive": self.clients["radarr-archive"]}, sw, "missing")

    def test_unlisted_protected_library_gets_nothing(self):
        self.assertEqual(self.rows(False), [])

    def test_listed_library_gets_released_missing_titles(self):
        self.assertEqual([r["id"] for r in self.rows(True)], [7])

    def test_listed_library_gets_no_format_lanes(self):
        self.model.c["sweep"] = {"protected_libraries": ["radarr-archive"]}
        self.disney.items = [movie(7)]
        with RV_quiet():
            rows = T.sweep_targets(self.model, {"radarr-archive": self.clients["radarr-archive"]},
                                   self.model.c["sweep"])
        self.assertEqual(rows, [])

    def test_sweep_searches_it_without_a_verify(self):
        self.model.c["sweep"] = dict(self.model.c.get("sweep") or {}, protected_libraries=["radarr-archive"])
        self.assertFalse(os.path.exists(os.path.join(self.model.state_dir, "verified.json")))
        rc, out = self.run_cmd(T.cmd_sweep, apply=True, batch=None, pause=None, max_batches=1,
                               only=["radarr-archive"])
        self.assertEqual(rc, 0, out)
        self.assertIn({"name": "MoviesSearch", "movieIds": [7]}, self.disney.commands)
        self.assertEqual([w for w in self.disney.writes if w != ("POST", "/command")], [])
        self.assertIn("protected libraries searched", out)

    def test_a_title_whose_profile_cannot_be_read_is_not_searched(self):
        self.model.c["sweep"] = dict(self.model.c.get("sweep") or {}, protected_libraries=["radarr-archive"])
        self.disney.profiles.clear()
        _rc, out = self.run_cmd(T.cmd_sweep, apply=True, batch=None, pause=None, max_batches=1, only=["radarr-archive"])
        self.assertEqual(self.disney.commands, [])
        self.assertIn("its quality profile isn't there", out)

    def test_managed_libraries_still_need_verify(self):
        self.model.c["sweep"] = dict(self.model.c.get("sweep") or {}, protected_libraries=["radarr-archive"])
        self.radarr.wanted_missing_records = [movie(3)]
        with self.assertRaisesRegex(T.Abort, "verified state"):
            self.run_cmd(T.cmd_sweep, apply=True, batch=None, pause=None, max_batches=1,
                         only=["radarr", "radarr-archive"])
        self.assertEqual(self.disney.commands, [])

    def test_unlisted_protected_library_search_is_refused(self):
        with self.assertRaisesRegex(T.Abort, "BLOCKED"):
            T.connect(self.model)["radarr-archive"][0].post("/command", {"name": "MoviesSearch", "movieIds": [7]})
        self.assertEqual(self.disney.commands, [])


class SearchOnlyVerify(RV.Base):
    def test_all_protected_with_the_list_passes(self):
        for ic in self.model.c["instances"].values():
            ic["mode"] = "protect"
        self.model.c["sweep"] = {"protected_libraries": ["radarr-archive"]}
        rc, out = self.run_cmd(T.cmd_verify)
        self.assertEqual(rc, 0, out)
        with open(os.path.join(self.model.state_dir, "verified.json")) as fh:
            self.assertEqual(json.load(fh)["instances"], [])

    def test_all_protected_without_the_list_still_fails(self):
        for ic in self.model.c["instances"].values():
            ic["mode"] = "protect"
        self.model.c["sweep"] = {}
        rc, out = self.run_cmd(T.cmd_verify)
        self.assertEqual(rc, 1, out)


MINE = {"name": "My IMAX", "score": 20, "specifications": [
    {"name": "IMAX", "implementation": "ReleaseTitleSpecification", "negate": False, "required": True,
     "fields": [{"name": "value", "value": "\\bIMAX\\b"}]}]}


class CustomFormatConfig(unittest.TestCase):
    def errs(self, cfs):
        return T.custom_format_errors(cfs)

    def test_good_entry_passes(self):
        self.assertEqual(self.errs([MINE]), [])
        d = copy.deepcopy(MINE)
        d["specifications"][0]["fields"] = {"value": "x"}          # the dict shape is accepted too
        self.assertEqual(self.errs([d]), [])

    def test_strict_shapes(self):
        bad = []
        for change in ({"score": "20"}, {"score": 20.5}, {"score": True}, {"score": 99999}, {"name": " pad"},
                       {"name": ""}, {"extra": 1}, {"specifications": []},
                       {"includeCustomFormatWhenRenaming": "yes"}):
            bad.append(dict(MINE, **change))
        for sp_change in ({"implementation": "ScriptSpecification"}, {"negate": "no"}, {"fields": []},
                          {"fields": [{"name": "value", "value": "(unclosed"}]}, {"oops": 1},
                          {"fields": [{"name": "value", "value": {"x": 1}}]}):
            d = copy.deepcopy(MINE)
            d["specifications"][0].update(sp_change)
            bad.append(d)
        for b in bad:
            self.assertTrue(self.errs([b]), b)
        self.assertTrue(self.errs([MINE, dict(MINE, name="my imax")]))     # twice, by case
        self.assertTrue(self.errs(MINE))                                     # not a list

    def test_config_refuses_protect_and_bad_entries(self):
        with open(I.CONFIG) as fh:
            c = json.load(fh)
        c["instances"]["radarr-archive"]["custom_formats"] = [MINE]
        p = config_with(instances=c["instances"])
        with self.assertRaisesRegex(T.Abort, "tiered or addon"):
            T.Model(config_path=p, need_overlay=False)
        del c["instances"]["radarr-archive"]["custom_formats"]
        c["instances"]["radarr"]["custom_formats"] = [dict(MINE, score="x")]
        p = config_with(instances=c["instances"])
        with self.assertRaisesRegex(T.Abort, "custom_formats"):
            T.Model(config_path=p, need_overlay=False)

    def test_a_name_the_tool_builds_is_refused(self):
        m = T.Model(config_path=I.CONFIG, need_overlay=False)
        m.c["instances"]["radarr"]["custom_formats"] = [dict(MINE, name="Criterion Collection")]
        with self.assertRaisesRegex(T.Abort, "builds"):
            T.Builder(m, "radarr").build()


class CustomFormatPlan(RV.Base):
    def setUp(self):
        super().setUp()
        self.model.c["instances"]["radarr"]["custom_formats"] = [copy.deepcopy(MINE)]

    def scores(self):
        return {p["name"]: next((fi["score"] for fi in p["formatItems"] if fi["name"] == "My IMAX"), None)
                for p in self.radarr.profiles}

    def apply_and_verify(self):
        path, plan, out = self.plan()
        created = [c["name"] for c in plan["instances"]["radarr"]["ops"]["cf_create"]]
        self.assertIn("My IMAX", created)
        rc, out = self.run_cmd(T.cmd_apply, planfile=path)
        self.assertEqual(rc, 0, out)
        rc, out = self.run_cmd(T.cmd_verify)
        self.assertEqual(rc, 0, out)

    def test_created_scored_and_verified(self):
        self.apply_and_verify()
        cf = next(c for c in self.radarr.cfs if c["name"] == "My IMAX")
        self.assertEqual(T.sval(cf["specifications"][0]), "\\bIMAX\\b")
        self.assertIn(20, self.scores().values())

    def test_asking_for_the_file_name_switch_later_is_a_change(self):
        """1.3.0 (opt-1000 d): the switch alone, asked for once the format is there, was never planned"""
        self.apply_and_verify()
        mine = self.model.c["instances"]["radarr"]["custom_formats"][0]
        live = lambda: next(c for c in self.radarr.cfs if c["name"] == "My IMAX")          # noqa: E731
        mine[T.RENAME_SWITCH] = True
        path, plan, out = self.plan()
        self.assertEqual([(u["old_name"], u["diff"]) for u in plan["instances"]["radarr"]["ops"]["cf_update"]],
                         [("My IMAX", ["Include Custom Format when Renaming: off -> on"])], out)
        self.assertEqual(self.run_cmd(T.cmd_apply, planfile=path)[0], 0)
        self.assertIs(live()[T.RENAME_SWITCH], True)
        self.assertEqual(self.plan()[1]["instances"]["radarr"]["ops"]["cf_update"], [])
        mine[T.RENAME_SWITCH] = False                    # not asked for: the owner's own tick in the app stays (1.2.8)
        self.assertEqual(self.plan()[1]["instances"]["radarr"]["ops"]["cf_update"], [])

    def test_verify_catches_a_changed_score(self):
        self.apply_and_verify()
        for p in self.radarr.profiles:
            for fi in p["formatItems"]:
                if fi["name"] == "My IMAX" and fi["score"] == 20:
                    fi["score"] = 0
        rc, out = self.run_cmd(T.cmd_verify)
        self.assertEqual(rc, 1, out)
        self.assertIn("live differs from desired", out)

    def test_taken_out_of_the_config_is_never_deleted(self):
        self.apply_and_verify()
        self.model.c["instances"]["radarr"]["custom_formats"] = []
        self.model.c.setdefault("decisions", {})["delete_unmanaged_formats"] = True
        path, plan, out = self.plan()
        self.assertNotIn("My IMAX", [c["name"] for c in plan["instances"]["radarr"]["ops"]["cf_delete"]])

    def test_counts_in_the_bonus_stack(self):
        R = T.Builder(self.model, "radarr").build()
        base = T.bonus_stack(dict(R, user_cfs=[]))
        self.assertEqual(T.bonus_stack(R), base + 20)
        self.model.c["instances"]["radarr"]["custom_formats"] = [dict(MINE, score=600)]
        R = T.Builder(self.model, "radarr").build()
        self.assertTrue(any("bonus stack" in f for f in T.tiered_score_invariants(self.model, "radarr", R)))



def snap_file(i, name, group, size_gb, codec, profile="HD-1080p"):
    return {"item": i, "title": f"Plain Title {i}", "year": 2010, "season": None, "name": name, "scene": True,
            "group": group, "size": int(size_gb * 1e9), "hours": 2.0, "res": 1080, "codec": codec, "monitored": True,
            "profile": profile}


class Simulate(RV.Base):
    def write(self, files):
        os.makedirs(self.model.state_dir, exist_ok=True)
        T.write_snapshot(self.model, "snapshot-files.json.gz", {"radarr": {"app": "radarr", "files": files}})

    def library(self, n264=6, n265=6):
        fs = [snap_file(i, f"Plain.Title.{i}.2010.1080p.BluRay.x264-DON", "DON", 10, "x264") for i in range(n264)]
        fs += [snap_file(100 + i, f"Plain.Title.{100 + i}.2010.1080p.BluRay.x265-Prof", "Prof", 4, "x265")
               for i in range(n265)]
        return fs

    def test_no_snapshot_says_so(self):
        r = T.day_one_estimate(self.model)
        self.assertEqual(r["instances"], {})
        self.assertTrue(any("run audit" in n for n in r["notes"]))
        self.assertEqual(r["label"], "ESTIMATE")

    def test_mix_lanes_and_estimate(self):
        self.write(self.library())
        r = T.day_one_estimate(self.model)["instances"]["radarr"]
        mix = {m["tier"]: m["files"] for m in r["mix"]}
        self.assertEqual(mix.get("x265 Prof"), 6)
        self.assertEqual(sum(mix.values()), 12)
        x = r["lanes"]["x264"]
        self.assertEqual(x["files"], 6)
        self.assertEqual(x["size_gb"], 60.0)
        self.assertEqual(x["est_saved_gb"], 36.0)            # 60 GB * (1 - 4/10), from the owner's own files
        self.assertIsNone(r["lanes"]["missing"]["files"])

    def test_too_few_files_is_unknown(self):
        self.write(self.library(n265=2))
        r = T.day_one_estimate(self.model)["instances"]["radarr"]
        self.assertEqual(r["lanes"]["x264"]["files"], 6)
        self.assertIsNone(r["lanes"]["x264"]["est_saved_gb"])

    def mixed(self, short=30, long=10, **kw):
        """20 long x264 films; x265 so far: many short ones and a few long ones"""
        fs = [dict(snap_file(i, f"Plain.Title.{i}.2010.1080p.BluRay.x264-DON", "DON", 10, "x264"), hours=2.5) for i in range(20)]
        return fs + [dict(snap_file(100 + i, f"Plain.Title.{100 + i}.2010.1080p.BluRay.x265-Prof", "Prof",
                                    *((2, "x265") if i < short else (6, "x265"))), hours=2.5 / 3 if i < short else 2.5, **kw)
                     for i in range(short + long)]

    def x264_lane(self, files):
        self.write(files)
        return T.day_one_estimate(self.model)["instances"]["radarr"]["lanes"]["x264"]

    def test_short_files_do_not_make_long_ones_look_smaller(self):
        """1.3.0 (M5-4): 20 films of 10 GB whose x265 is 6 GB save 80 GB, not the 160 the plain sizes said"""
        x = self.x264_lane(self.mixed())
        self.assertAlmostEqual(x["est_saved_gb"], 80.0, delta=0.2)
        self.assertEqual((x["target_files"], x["est_files"], x["files"]), (40, 20, 20))

    def test_only_files_that_can_be_compared_count(self):
        x = self.x264_lane(self.mixed(res=2160))                                 # another resolution says nothing
        self.assertEqual((x["est_saved_gb"], x["target_files"]), (None, 0))
        fs = self.mixed()
        for f in fs[20:]:
            del f["hours"]                                                       # an audit from before 1.3.0
        x = self.x264_lane(fs)
        self.assertEqual((x["est_saved_gb"], x["target_files"]), (None, 0))
        for bad in (0, None, "2", True, float("inf")):
            self.assertIsNone(self.x264_lane([dict(f, hours=bad) for f in fs])["est_saved_gb"], bad)
        x = self.x264_lane(self.mixed() + [dict(f, item=500 + i, res=2160) for i, f in enumerate(self.mixed()[:3])])
        self.assertAlmostEqual(x["est_saved_gb"], 80.0, delta=0.2)
        self.assertEqual((x["files"], x["est_files"], x["est_size_gb"]), (23, 20, 200.0))

    def test_the_audit_notes_the_running_time(self):
        def hours(it, f):
            return T.snapshot_file(dict({"id": 1, "title": "A"}, **it), dict({"id": 5}, **f), {}).get("hours")
        self.assertEqual(hours({"runtime": 90}, {"mediaInfo": {"runTime": "2:30:00"}}), 2.5)
        self.assertEqual(hours({"runtime": 90}, {}), 1.5)
        self.assertIsNone(hours({"runtime": 45}, {"seasonNumber": 1}))           # a file can hold several episodes
        self.assertEqual(hours({"runtime": 45}, {"seasonNumber": 1, "mediaInfo": {"runTime": "45:00"}}), 0.75)
        for bad in ({}, {"runtime": 0}, {"runtime": None}, {"runtime": "90"}):
            self.assertIsNone(hours(bad, {"mediaInfo": None}))

    def test_keep_titles_are_not_candidates(self):
        fs = self.library()
        for f in fs[:6]:
            f["profile"] = "HD-1080p" + T.SEP + "Keep"
        self.write(fs)
        self.assertEqual(T.day_one_estimate(self.model)["instances"]["radarr"]["lanes"]["x264"]["files"], 0)

    def test_the_files_are_the_ones_the_upgrade_search_takes(self):
        """1.1.8 (P3-3): by each file's own line, a low-quality or unranked x265 file too, and none the search skips"""
        eff = "HD-1080p" + T.SEP + "Efficient"
        unranked = "Plain.Title.{}.2010.1080p.BluRay.x265-NOBODY"
        fs = [dict(snap_file(1, unranked.format(1), "NOBODY", 4, "x265")),
              dict(snap_file(2, unranked.format(2), "NOBODY", 4, "x265"), monitored=False),
              dict(snap_file(3, unranked.format(3), "NOBODY", 4, "x265"), season=0),
              snap_file(4, "Plain.Title.4.2010.1080p.BluRay.x264-DON", "DON", 10, "x264"),
              dict(snap_file(5, "Plain.Title.5.2010.1080p.BluRay.x264-DON", "DON", 10, "x264"), monitored=False),
              snap_file(6, "Plain.Title.6.2010.1080p.BluRay.x265-edge2020", "edge2020", 2, "x265", eff),
              snap_file(7, "Plain.Title.7.2010.1080p.BluRay.x265-edge2020", "edge2020", 2, "x265")]
        self.write(fs)
        self.model.c.setdefault("sweep", {})["skip_specials"] = True
        b = T.Builder(self.model, "radarr")
        R = b.build()
        cf = R["tier_cf"]["compact"]
        self.assertLess(R["scores"][cf], T.upgrades_stop_at(b, R, "HD-1080p"))
        self.assertGreaterEqual(b.variant_scores(R, "Efficient")[0].get(cf, R["scores"][cf]),
                                T.upgrades_stop_at(b, R, eff))                    # done in its own copy
        r = T.day_one_estimate(self.model)["instances"]["radarr"]
        self.assertEqual((r["lanes"]["x264"]["files"], r["lanes"]["cf_score"]["files"], r["unmon_files"]), (1, 2, 3))
        self.assertIn("<li>radarr: 3 files</li>", S.render_simulate(T.day_one_estimate(self.model)))
        self.model.c["sweep"]["cf_score_min_gain"] = 10 ** 6              # no gain is that big: only the x264 lane is left
        r = T.day_one_estimate(self.model)["instances"]["radarr"]
        self.assertEqual((r["lanes"]["x264"]["files"], r["lanes"]["cf_score"]["files"]), (1, 0))

    def test_corrupt_snapshot_is_a_note(self):
        os.makedirs(self.model.state_dir, exist_ok=True)
        with open(os.path.join(self.model.state_dir, "snapshot-files.json.gz"), "wb") as fh:
            fh.write(b"not gzip")
        r = T.day_one_estimate(self.model)
        self.assertTrue(any("unreadable" in n for n in r["notes"]))

    def test_stale_plan_moves_are_left_out(self):
        self.write(self.library())
        path, plan, out = self.plan()
        plan["desired_hash"] = "other"
        with open(path, "w") as fh:
            json.dump(plan, fh)
        r = T.day_one_estimate(self.model)
        self.assertIsNone(r["plan"])
        self.assertTrue(any("another config" in n for n in r["notes"]))

    def test_command_prints_the_estimate_label_and_calls_nothing(self):
        self.write(self.library())
        before = (list(self.radarr.writes), list(getattr(self.radarr, "commands", [])))
        rc, out = self.run_cmd(T.cmd_simulate, plan=None, json=False)
        self.assertEqual(rc, 0, out)
        self.assertIn("ESTIMATE", out)
        self.assertIn("est. saved ~36.0 GB", out)
        self.assertEqual((list(self.radarr.writes), list(getattr(self.radarr, "commands", []))), before)



class SimulatePage(C.ServiceBase):
    def test_changes_shows_the_estimate_before_the_first_apply(self):
        import gzip
        svc = self.service()
        model = svc.load_model()
        inst = next(n for n, c in model.c["instances"].items() if c.get("mode") == "tiered")
        files = [snap_file(i, f"Plain.Title.{i}.2010.1080p.BluRay.x264-DON", "DON", 10, "x264") for i in range(6)]
        files += [snap_file(100 + i, f"Plain.Title.{100 + i}.2010.1080p.BluRay.x265-Prof", "Prof", 4, "x265")
                  for i in range(6)]
        os.makedirs(svc.state_dir, exist_ok=True)
        with gzip.open(os.path.join(svc.state_dir, "snapshot-files.json.gz"), "wb") as fh:
            fh.write(json.dumps({"at": "2026-12-09T10:00:00", "instances": {
                inst: {"app": model.c["instances"][inst]["app"], "files": files}}}).encode())
        ops = {k: [] for k in ("cf_create", "cf_update", "cf_delete", "profile_create", "profile_update",
                               "profile_delete", "moves", "notes")}
        pf = os.path.join(self.tmp, "plan.json")
        I.wjson(pf, {"desired_hash": T.desired_hash(model), "instances": {inst: {"ops": ops}}})
        svc.plan_result = {"at": "2026-12-09T10:00:00", "rc": 0, "file": pf, "edits": svc.pending_edits(),
                           "config": svc.config_path, "data": svc.data_path, "promote": []}
        self.assertEqual(svc.changes_status()["simulate"], {"pending": True})   # never made on a page load
        svc.compute_simulate()                                             # the plan job makes it
        cs = svc.changes_status()
        self.assertTrue(cs["first_apply"])
        self.assertIn(inst, cs["simulate"]["instances"])
        html = S.render_changes(cs, svc.change_choices(), "")
        self.assertIn("<details class=estimate id=estimate><summary><b>Estimate</b>", html)   # folded, even first
        self.assertIn("ESTIMATE, not a promise", html)
        assert_scripts_ok(self, html)

    def test_escaped_and_failed_estimates(self):
        html = S.render_simulate({"error": "<b>x</b>"}, True)
        self.assertIn("&lt;b&gt;x", html)
        self.assertEqual(S.render_simulate(None), "")
        html = S.render_simulate({"notes": [], "instances": {"<i>": {"mix": [{"tier": "<t>", "files": 1,
                                                                               "median_gb": 1}], "lanes": {}}}})
        self.assertIn("&lt;i&gt;", html)
        self.assertIn("&lt;t&gt;", html)


class RV_quiet:
    def __enter__(self):
        import io
        from contextlib import redirect_stdout
        self._r = redirect_stdout(io.StringIO())
        self._r.__enter__()

    def __exit__(self, *a):
        return self._r.__exit__(*a)


if __name__ == "__main__":
    unittest.main()
