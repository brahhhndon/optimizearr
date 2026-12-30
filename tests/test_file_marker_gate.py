"""1.0.9's file marker: offline file scoring passes the file name with its extension (releases never carry one), and
the two-round rollout (plan round 1 writes only 'File on disk'; round 2 only after a read-only check proves it on the
live arr), what verify (X9, the ROLLOUT warning) and drift say between and after the rounds. Every arr here is the
in-memory MemArr; nothing reaches a server. Run from the tool folder:
python3 -m unittest tests.test_file_marker_gate -v"""
import copy, io, json, os, shutil, sys, tempfile, unittest
from contextlib import redirect_stdout
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, ROOT)
sys.path.insert(0, HERE)
import _testenv  # noqa: E402,F401  each test starts clean (tests/_testenv.py)
import arrtool as T  # noqa: E402
import test_integration as I  # noqa: E402  (its helpers only; a module attribute holds no test case)

FILE_RX = (r"\.(?:mkv|mp4|m4v|avi|ts|m2ts|wmv|mov|webm|mpe?g|divx|xvid|ogm|ogv|flv|vob|iso|img|wtv|mk3d|3gp|rmvb|rm|"
           r"asf|m2v|strm|nuv|qt)$")
KEPT = T.FILE_MARKER_KEPT_CF
# the score keys 1.0.9 changed (data/tiers.json 2026.12.10 -> 2026.12.17): a library that 1.0.8 scored carries these
PRE_109_SCORES = {"t2": 1450, "t3": 1100, "streaming_hulu": -700, "legacy264": 1950}


def pre_109(model, name="radarr"):
    """the model as 1.0.8 built it: no file marker and no size rules (features.file_marker false builds neither),
    and the scores before 1.0.9 re-scored them"""
    features = model.c["instances"][name].setdefault("features", {})
    return [mock.patch.dict(features, {"file_marker": False}), mock.patch.dict(model.d["scores"], PRE_109_SCORES)]


def pre_109_build(model, name="radarr"):
    patches = pre_109(model, name)
    for p in patches:
        p.start()
    try:
        return T.Builder(model, name).build()
    finally:
        for p in reversed(patches):
            p.stop()


def q(source="bluray"):
    return {"quality": {"id": 7, "name": "Bluray-1080p", "source": source, "resolution": 1080}}


MOVIES = [{"id": 1, "title": "Fast Five", "year": 2011, "qualityProfileId": 1, "monitored": True, "runtime": 130},
          {"id": 2, "title": "Hacksaw Ridge", "year": 2016, "qualityProfileId": 1, "monitored": True, "runtime": 139},
          {"id": 3, "title": "Barbershop", "year": 2002, "qualityProfileId": 1, "monitored": True, "runtime": 102}]
FILES = [{"id": 11, "movieId": 1, "size": 10.5 * 1024 ** 3, "releaseGroup": "NTb", "quality": q(),
          "sceneName": "Fast.Five.2011.1080p.BluRay.DD5.1.x264-NTb", "relativePath": "Fast Five (2011) Bluray-1080p.mkv",
          "mediaInfo": I.mi("x264", "AC3")},
         {"id": 12, "movieId": 2, "size": 4 * 1024 ** 3, "releaseGroup": "Silence", "quality": q(),
          "sceneName": "Hacksaw.Ridge.2016.1080p.BluRay.x265-Silence", "relativePath": "Hacksaw Ridge (2016).mkv",
          "mediaInfo": I.mi("x265", "EAC3")},
         {"id": 13, "movieId": 3, "size": 18 * 1024 ** 3, "releaseGroup": "ADDICTION", "quality": q(),
          "sceneName": "Barbershop.2002.1080p.BluRay.DD5.1.x264-ADDICTION", "relativePath": "Barbershop (2002).mkv",
          "mediaInfo": I.mi("x264", "AC3")}]


def fresh_state(model, name):
    """an arr in step with the build as it was before the marker (1.0.8's shape: no marker, no size rules, the
    pre-1.0.9 scores)"""
    R = pre_109_build(model, name)
    cfs = []
    for i, body in enumerate(R["cfs"].values(), start=1):
        b = copy.deepcopy(body)
        b["id"] = i
        cfs.append(b)
    prof = {"id": 1, "name": "1080p", "upgradeAllowed": True, "cutoff": 1000, "items": I.quality_items(),
            "minFormatScore": 0, "cutoffFormatScore": 5600, "minUpgradeFormatScore": 100,
            "language": {"id": 1, "name": "English"},
            "formatItems": [{"format": c["id"], "name": c["name"], "score": R["scores"].get(c["name"], 0)} for c in cfs]}
    qdefs = [{"id": 1, "quality": {"name": "WEBDL-1080p"}, "minSize": 4},
             {"id": 2, "quality": {"name": "Bluray-1080p"}, "minSize": 25}]
    return cfs, [prof], qdefs


class Base(unittest.TestCase):
    files = FILES

    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.model = T.Model(config_path=I.CONFIG, need_overlay=False)
        self.model.state_dir = os.path.join(self.tmp, "state")
        os.makedirs(self.model.state_dir, exist_ok=True)
        cfs, profiles, qdefs = fresh_state(self.model, "radarr")
        self.mem = T.MemArr("radarr", cfs, profiles, qdefs, items=copy.deepcopy(MOVIES), files=copy.deepcopy(self.files),
                            version="6.4.4")
        self._connect = T.connect

        def connect(model, only=None, journal=None, need_all_listed=False, undo=False, queue_clean=False):
            model.unreachable = []
            return {"radarr": (self.mem, "radarr", "6.4.4")}
        T.connect = connect
        self.addCleanup(setattr, T, "connect", self._connect)
        # 1.0.8: plan and apply until live is the desired state, before the marker exists. 1.0.8's scores fail
        # 1.0.9's tier-step invariant, so plan and apply run with the marker off, and the profile then gets back the
        # scores 1.0.8 gave the re-scored formats
        with mock.patch.dict(self.model.c["instances"]["radarr"].setdefault("features", {}), {"file_marker": False}):
            rc, out = self.run_cmd(T.cmd_plan)
            self.assertEqual(rc, 0, out)
            rc, out = self.run_cmd(T.cmd_apply, planfile=self.plan_file(out))
            self.assertEqual(rc, 0, out)
        old = pre_109_build(self.model)["scores"]
        for fi in self.mem.profiles[0]["formatItems"]:
            if fi["name"] in old:
                fi["score"] = old[fi["name"]]
        # live is now 1.0.8's desired state: with the 1.0.8 build there is nothing to change
        patches = pre_109(self.model)
        for p in patches:
            p.start()
        try:
            ops, _ = T.plan_instance(self.model, "radarr", "radarr", T.read_live(self.mem, "radarr"))
        finally:
            for p in reversed(patches):
                p.stop()
        self.assertEqual(T.count_ops(ops), 0, T.describe(ops))
        self.assertNotIn("rollout", ops)
        # 1.0.9 (file_marker on by default) wants the marker, the size rules and the new scores
        self.assertEqual(self.score(self.model.d["x264_tier_cf"]["t2"]), PRE_109_SCORES["t2"])

    def run_cmd(self, fn, **kw):
        # 1.1.1 A1: these tests write no audit snapshot, so every apply would need --confirm-demotions (the
        # check fails closed); the tests of the gate itself (test_demotions.py) pass it explicitly
        if fn is T.cmd_apply:
            kw.setdefault("confirm_demotions", True)
        # apply takes no --only (it writes what the plan holds); the stubbed connect reads radarr alone anyway
        args = type("A", (), dict({"only": None if fn is T.cmd_apply else ["radarr"]}, **kw))()
        buf = io.StringIO()
        with redirect_stdout(buf):
            rc = fn(self.model, args)
        return rc, buf.getvalue()

    @staticmethod
    def plan_file(out):
        return out.split("plan file: ")[1].split()[0]

    def plan_ops(self, out):
        with open(self.plan_file(out)) as fh:
            return json.load(fh)["instances"]["radarr"]["ops"]

    def score(self, name):
        return next(fi["score"] for fi in self.mem.profiles[0]["formatItems"] if fi["name"] == name)

    def round_one(self):
        rc, out = self.run_cmd(T.cmd_plan)
        self.assertEqual(rc, 0, out)
        rc, out2 = self.run_cmd(T.cmd_apply, planfile=self.plan_file(out))
        self.assertEqual(rc, 0, out2)
        return out


class TwoRounds(Base):
    def test_round_one_writes_only_the_marker_and_holds_the_rest(self):
        t2 = self.model.d["x264_tier_cf"]["t2"]
        before = self.score(t2)
        rc, out = self.run_cmd(T.cmd_plan)
        self.assertEqual(rc, 0, out)
        ops = self.plan_ops(out)
        self.assertEqual([b["name"] for b in ops["cf_create"]], [T.FILE_MARKER_CF])
        self.assertEqual((ops["cf_update"], ops["cf_delete"], ops["profile_update"]), ([], [], []))
        self.assertEqual(ops["rollout"]["stage"], "P0")
        self.assertTrue(ops["rollout"]["held"])
        self.assertGreaterEqual(ops["rollout"]["held_formats"], 2)        # the kept format and Large's marker
        self.assertGreaterEqual(ops["rollout"]["held_profiles"], 1)       # the re-scored x264 Tier 2
        self.assertIn("held until part 2", out)
        self.assertIn("the file marker must be proven first", out)
        rc, out = self.run_cmd(T.cmd_apply, planfile=self.plan_file(out))
        self.assertEqual(rc, 0, out)
        self.assertIn("APPLY OK", out)
        names = {c["name"] for c in self.mem.cfs}
        self.assertIn(T.FILE_MARKER_CF, names)
        self.assertNotIn(KEPT, names)
        self.assertEqual(self.score(t2), before)                          # held: no score changed
        self.assertEqual(self.score(T.FILE_MARKER_CF), 0)
        # the round-1 view between the rounds: nothing left to do until round 2 is planned
        ops, _ = T.plan_instance(self.model, "radarr", "radarr", T.read_live(self.mem, "radarr"))
        self.assertEqual(T.count_ops(ops), 0, T.describe(ops))
        self.assertEqual(ops["rollout"], dict(ops["rollout"], stage="P1", held=True))

    def test_between_rounds_verify_passes_with_rollout_warning_and_drift_is_pending(self):
        self.round_one()
        rc, out = self.run_cmd(T.cmd_verify)
        self.assertEqual(rc, 0, out)
        self.assertIn("warn  ROLLOUT: round 2 of 2 pending on radarr: plan and Apply again", out)
        self.assertIn("VERIFY PASSED - sweep unlocked for this exact tool/data/config (rollout round 2 pending: radarr)",
                      out)
        self.assertIn(f"[ok  ] '{T.FILE_MARKER_CF}' exists with its exact condition", out)
        self.assertIn("lists 'File on disk'", out)
        self.assertNotIn(f"lists '{KEPT}'", out)                         # X9 c waits for round 2
        with open(os.path.join(self.model.state_dir, "verified.json")) as fh:
            self.assertEqual(json.load(fh)["rollout_pending"], ["radarr"])
        rc, out = self.run_cmd(T.cmd_drift)
        self.assertEqual(rc, 1, out)
        self.assertIn("rollout round 2 pending", out)
        self.assertNotIn("no drift", out)

    def test_between_rounds_a_hand_edit_fails_verify(self):
        # the plan holds every change between the rounds, so verify checks live against what round 1's Apply left: a
        # profile score edited by hand in the arr fails verify and keeps the sweep locked
        self.round_one()
        t1 = self.model.d["x264_tier_cf"]["t1"]
        fi = next(x for x in self.mem.profiles[0]["formatItems"] if x["name"] == t1)
        fi["score"] += 7
        rc, out = self.run_cmd(T.cmd_verify)
        self.assertEqual(rc, 1, out)
        self.assertIn("VERIFY FAILED - the sweep is locked", out)
        self.assertIn("radarr: between the rollout's rounds verify sees only round 1, and Radarr/Sonarr's formats, profiles "
                      "or settings are not what the last Apply left: plan and Apply round 2", out)
        self.assertFalse(os.path.exists(os.path.join(self.model.state_dir, "verified.json")))
        # put back: verify passes again with the ROLLOUT warning
        fi["score"] -= 7
        rc, out = self.run_cmd(T.cmd_verify)
        self.assertEqual(rc, 0, out)
        # no record of round 1's Apply (an older build applied it) fails closed too
        os.remove(os.path.join(self.model.state_dir, "applied.json"))
        rc, out = self.run_cmd(T.cmd_verify)
        self.assertEqual(rc, 1, out)
        self.assertIn("(no record of round 1's Apply)", out)

    def test_round_two_after_the_check_and_x9_after_it(self):
        self.round_one()
        t2 = self.model.d["x264_tier_cf"]["t2"]
        rc, out = self.run_cmd(T.cmd_plan)
        self.assertEqual(rc, 0, out)
        self.assertIn("[ok  ] radarr: file marker: file 'Fast Five (2011) Bluray-1080p.mkv' lists 'File on disk'", out)
        self.assertIn("file marker: test release 'Optimizearr.Marker.Check.2020.1080p.BluRay.x264-NOGRP.mkv' lists no "
                      "file-only format", out)
        ops = self.plan_ops(out)
        self.assertEqual(ops["rollout"], {"stage": "P1", "held": False})
        self.assertIn(KEPT, [b["name"] for b in ops["cf_create"]])
        self.assertIn(T.FILE_MARKER_LARGE_CF, [u["old_name"] for u in ops["cf_update"]])
        self.assertTrue(ops["profile_update"])
        rc, out = self.run_cmd(T.cmd_apply, planfile=self.plan_file(out))
        self.assertEqual(rc, 0, out)
        self.assertIn("APPLY OK", out)
        self.assertEqual(self.score(KEPT), 90)
        self.assertEqual(self.score(t2), T.Builder(self.model, "radarr").build()["scores"][t2])
        self.assertNotEqual(self.score(t2), PRE_109_SCORES["t2"])
        rc, out = self.run_cmd(T.cmd_verify)
        self.assertEqual(rc, 0, out)
        self.assertNotIn("ROLLOUT", out)
        self.assertIn("VERIFY PASSED - sweep unlocked for this exact tool/data/config.", out)
        self.assertIn(f"[ok  ] listed-group x264 file 'Fast Five (2011) Bluray-1080p.mkv' lists '{KEPT}'", out)
        self.assertIn("[ok  ] big unknown-group x264 file 18.0 GiB 'Barbershop (2002).mkv' lists 'Large x264 (other "
                      "group)'", out)
        with open(os.path.join(self.model.state_dir, "verified.json")) as fh:
            self.assertNotIn("rollout_pending", json.load(fh))
        rc, out = self.run_cmd(T.cmd_drift)
        self.assertNotIn("rollout", out)

    def test_an_update_with_new_marker_formats_says_so(self):
        """code review 1.1.0 (arrtool 3): a library past round 2 whose update adds a format that relies on the marker
        (1.1.0's x264 size rules) is held like round 2 and fails verify closed, but the words name the update's new
        formats, not round 1's Apply or a half-done 1.0.9 rollout"""
        self.round_one()
        rc, out = self.run_cmd(T.cmd_plan)
        self.run_cmd(T.cmd_apply, planfile=self.plan_file(out))
        R = T.Builder(self.model, "radarr").build()
        new = next(n for n in T.marker_formats(R) if n != KEPT)      # stands in for a format the update adds
        self.mem.cfs = [c for c in self.mem.cfs if c["name"] != new]
        for p in self.mem.profiles:
            p["formatItems"] = [fi for fi in p["formatItems"] if fi["name"] != new]
        live = T.read_live(self.mem, "radarr")
        self.assertTrue(T.marker_update_pending(R, live["cfs"]))
        ops, _ = T.plan_instance(self.model, "radarr", "radarr", live)
        self.assertEqual(ops["rollout"], dict(ops["rollout"], stage="P1", held=True, update=True))
        self.assertEqual(T.rollout_words(ops), " (new formats in this update rely on the file marker: plan and Apply)")
        self.assertTrue(any(x.startswith("new formats in this update rely on the file marker: held") for x in ops["notes"]))
        rc, out = self.run_cmd(T.cmd_verify)
        self.assertEqual(rc, 1, out)
        self.assertIn("radarr: new formats in this update rely on the file marker ('File on disk'), and Radarr/Sonarr doesn't "
                      "have them yet: plan and Apply them (plan checks the marker first), then verify again", out)
        self.assertNotIn("no record of round 1's Apply", out)
        self.assertIn("ROLLOUT: new formats in this update rely on the file marker on radarr: plan and Apply", out)
        # code review 2 (new 2): drift says the same, not "rollout round 2 pending"
        rc, out = self.run_cmd(T.cmd_drift)
        self.assertEqual(rc, 1, out)
        self.assertIn("radarr: new formats in this update rely on the file marker: plan and Apply", out)
        self.assertNotIn("rollout round", out)
        # plan and Apply puts them back; verify passes again
        rc, out = self.run_cmd(T.cmd_plan)
        self.assertEqual(rc, 0, out)
        self.assertIn(new, [b["name"] for b in self.plan_ops(out)["cf_create"]])
        # the checked plan is the update's too (the wizard's map reads it), and its note says so
        ops = self.plan_ops(out)
        self.assertEqual(ops["rollout"], {"stage": "P1", "held": False, "update": True})
        self.assertTrue(any(x.startswith("new formats in this update rely on the file marker: the file marker was checked")
                            for x in ops["notes"]))
        self.assertFalse(any("round 2" in x for x in ops["notes"]))
        rc, out = self.run_cmd(T.cmd_apply, planfile=self.plan_file(out))
        self.assertIn("APPLY OK", out)
        rc, out = self.run_cmd(T.cmd_verify)
        self.assertEqual(rc, 0, out)
        # before round 2 (round 1 only, no marker format live yet) it is not an update
        self.assertFalse(T.marker_update_pending(R, [c for c in self.mem.cfs if c["name"] not in T.marker_formats(R)]))

    def test_x9_fails_closed_when_a_file_loses_the_marker_after_round_two(self):
        self.round_one()
        rc, out = self.run_cmd(T.cmd_plan)
        self.run_cmd(T.cmd_apply, planfile=self.plan_file(out))
        real = self.mem._scored_file

        def lost(f):
            f = real(f)
            f["customFormats"] = [c for c in f["customFormats"] if c["name"] != T.FILE_MARKER_CF]
            return f
        self.mem._scored_file = lost
        rc, out = self.run_cmd(T.cmd_verify)
        self.assertEqual(rc, 1, out)
        self.assertIn("VERIFY FAILED - the sweep is locked. Why: radarr: file marker (X9)", out)
        self.assertFalse(os.path.exists(os.path.join(self.model.state_dir, "verified.json")))

    def test_round_one_moves_no_title(self):
        ops = {k: [] for k in ("cf_create", "cf_update", "cf_delete", "profile_create", "profile_update", "profile_delete",
                               "notes")}
        ops.update(qdef_update=None, mm_update=None, moves=[{"id": 1, "title": "A", "from": "x", "to": "y"}])
        self.assertEqual(T.hold_for_rollout(ops, "P0")["moves"], [])


class Refusals(Base):
    def assert_refused(self, fn, **kw):
        writes = len(self.mem.writes)
        with self.assertRaises(T.Abort) as e:
            self.run_cmd(fn, **kw)
        msg = str(e.exception)
        self.assertIn("the file marker check failed", msg)
        self.assertIn("set instances.radarr.features.file_marker: false to keep 1.0.9 without the size rules; "
                      "nothing has changed", msg)
        self.assertEqual(len(self.mem.writes), writes)
        return msg

    def test_plan_refuses_round_two_when_a_release_lists_the_marker(self):
        self.round_one()
        get = self.mem.get

        def leaky(path):
            r = get(path)
            if path.startswith("/parse"):
                r["customFormats"].append({"name": T.FILE_MARKER_CF})
            return r
        self.mem.get = leaky
        msg = self.assert_refused(T.cmd_plan)
        self.assertIn("Optimizearr.Marker.Check", msg)

    def test_plan_refuses_round_two_when_a_file_lacks_the_marker(self):
        self.round_one()
        real = self.mem._scored_file
        self.mem._scored_file = lambda f: dict(real(f), customFormats=[])
        self.assert_refused(T.cmd_plan)

    def test_plan_refuses_when_the_parser_does_not_read_the_test_title(self):
        self.round_one()
        get = self.mem.get
        self.mem.get = lambda path: {"title": "x"} if path.startswith("/parse") else get(path)
        self.assertIn("did not read it", self.assert_refused(T.cmd_plan))

    def test_apply_checks_again_and_refuses_a_round_two_plan_once_the_marker_broke(self):
        self.round_one()
        rc, out = self.run_cmd(T.cmd_plan)
        self.assertEqual(rc, 0, out)
        real = self.mem._scored_file
        self.mem._scored_file = lambda f: dict(real(f), customFormats=[])
        self.assert_refused(T.cmd_apply, planfile=self.plan_file(out))
        self.assertNotIn(KEPT, {c["name"] for c in self.mem.cfs})

    def test_round_one_needs_no_check(self):
        # the probe isn't there yet: nothing to read, and a broken parser can't stop round 1
        get = self.mem.get
        self.mem.get = lambda path: {"title": "x"} if path.startswith("/parse") else get(path)
        rc, out = self.run_cmd(T.cmd_plan)
        self.assertEqual(rc, 0, out)
        self.assertEqual([b["name"] for b in self.plan_ops(out)["cf_create"]], [T.FILE_MARKER_CF])


class NoFilesYet(Base):
    files = []

    def test_round_two_proceeds_with_a_note(self):
        self.round_one()
        rc, out = self.run_cmd(T.cmd_plan)
        self.assertEqual(rc, 0, out)
        self.assertIn("no file to check yet; verify re-checks the marker once one exists", out)
        self.assertEqual(self.plan_ops(out)["rollout"]["held"], False)


class FeatureOff(Base):
    def test_file_marker_false_builds_and_gates_nothing(self):
        self.model.c["instances"]["radarr"].setdefault("features", {})["file_marker"] = False
        rc, out = self.run_cmd(T.cmd_plan)
        self.assertEqual(rc, 0, out)
        ops = self.plan_ops(out)
        self.assertNotIn("rollout", ops)
        self.assertNotIn(T.FILE_MARKER_CF, [b["name"] for b in ops["cf_create"]])


class NewLibrary(Base):
    """a library made Managed on 1.0.9: nothing scored yet. Round 1 must not fail on the held scores (its planned
    state is not the desired state by design); round 2 scores it"""

    def setUp(self):
        super().setUp()
        self.model.c["instances"]["radarr"]["score_profiles"] = ["1080p"]
        os.remove(os.path.join(self.model.state_dir, T.SETUP_DONE_FILE))     # Base applied it in full: this one is new
        self.mem.cfs = []
        for p in self.mem.profiles:
            p["formatItems"] = []

    def test_two_rounds_from_nothing(self):
        rc, out = self.run_cmd(T.cmd_plan)
        self.assertEqual(rc, 0, out)
        self.assertEqual([b["name"] for b in self.plan_ops(out)["cf_create"]], [T.FILE_MARKER_CF])
        rc, out = self.run_cmd(T.cmd_apply, planfile=self.plan_file(out))
        self.assertEqual(rc, 0, out)
        self.assertEqual([c["name"] for c in self.mem.cfs], [T.FILE_MARKER_CF])
        rc, out = self.run_cmd(T.cmd_verify)               # nothing scored yet: the sweep stays locked
        self.assertEqual(rc, 1, out)
        # 1.1.3 (U3-02): between the first two rounds it waits, it did not fail
        self.assertIn("VERIFY WAITING - the sweep is locked until setup is applied: radarr (part 1 of 2 applied)", out)
        self.assertNotIn("FAIL", out)
        self.assertFalse(os.path.exists(os.path.join(self.model.state_dir, "verified.json")))
        rc, out = self.run_cmd(T.cmd_plan)
        self.assertEqual(rc, 0, out)
        rc, out = self.run_cmd(T.cmd_apply, planfile=self.plan_file(out))
        self.assertEqual(rc, 0, out)
        self.assertEqual(self.score(KEPT), 90)
        rc, out = self.run_cmd(T.cmd_verify)
        self.assertEqual(rc, 0, out)


class NewLibraryWaits(NewLibrary):
    """1.1.3 (U3-02, U3-04): what the config check and Check for edits say of a library before its first full Apply,
    and what still fails"""

    test_two_rounds_from_nothing = None

    def round_one(self):
        rc, out = self.run_cmd(T.cmd_plan)
        rc, out = self.run_cmd(T.cmd_apply, planfile=self.plan_file(out))
        self.assertEqual(rc, 0, out)
        return out

    def test_before_the_first_apply(self):
        rc, out = self.run_cmd(T.cmd_verify)
        self.assertEqual(rc, 1, out)
        self.assertIn("VERIFY WAITING - the sweep is locked until setup is applied: radarr (not applied yet)", out)
        self.assertNotIn("VERIFY FAILED", out)
        rc, out = self.run_cmd(T.cmd_drift)
        self.assertEqual(rc, 1, out)
        self.assertIn("DRIFT WAITING", out)
        self.assertNotIn("DRIFT:", out)
        self.assertIn("radarr waits for setup", out)       # queue cleaning's "not an upgrade" stays held (1.3.0, U9-6: by its name)
        self.assertNotIn("found edits", out)
        import service as S
        self.assertTrue(T.NOT_UPGRADE_LIB_WHY[S.drift_libraries(rc, out.splitlines())["radarr"]])

    def test_round_one_says_what_is_next(self):
        self.assertIn("APPLY OK (part 1 of 2: radarr)", self.round_one())
        out = self.run_cmd(T.cmd_doctor)[1]                # 1.3.0 (U9-6): never "0 changes pending" before the bigger plan
        self.assertIn("part 2 not planned yet: plan and Apply", out)
        self.assertNotIn("0 change(s) pending", out)

    def test_a_hand_edit_between_the_rounds_is_a_failure(self):
        self.round_one()
        self.mem.profiles[0]["minFormatScore"] = 5
        rc, out = self.run_cmd(T.cmd_verify)
        self.assertEqual(rc, 1, out)
        self.assertIn("VERIFY FAILED", out)
        self.assertIn("not what the last Apply left", out)

    def test_a_broken_marker_between_the_rounds_is_a_failure(self):
        self.round_one()
        with mock.patch.object(T, "_base_name", lambda p: "x.mkv"), \
                mock.patch.object(self.mem, "_scored_file", lambda f: dict(f, customFormats=[])):
            rc, out = self.run_cmd(T.cmd_verify)
        self.assertEqual(rc, 1, out)
        self.assertIn("VERIFY FAILED", out)
        self.assertIn("file marker (X9)", out)

    def test_a_library_once_set_up_never_waits_again(self):
        self.round_one()
        rc, out = self.run_cmd(T.cmd_plan)
        rc, out = self.run_cmd(T.cmd_apply, planfile=self.plan_file(out))
        self.assertEqual(rc, 0, out)
        self.assertNotIn("part 1 of 2", out)
        self.mem.cfs = []                                   # someone deleted every format by hand
        for p in self.mem.profiles:
            p["formatItems"] = []
        for fn, word in ((T.cmd_verify, "VERIFY FAILED"), (T.cmd_drift, "DRIFT:")):
            rc, out = self.run_cmd(fn)
            self.assertEqual(rc, 1, out)
            self.assertIn(word, out)
            self.assertNotIn("WAITING", out)

    def test_a_library_set_up_before_the_record_fails_as_before(self):
        self.mem.cfs = [{"id": 5, "name": "x265 QxR", "specifications": []}]
        for p in self.mem.profiles:
            p["formatItems"] = [{"format": 5, "name": "x265 QxR", "score": 0}]
        rc, out = self.run_cmd(T.cmd_verify)
        self.assertIn("VERIFY FAILED", out)


class AnUpdateIsSaid(Base):
    """1.1.6 (C8-2, N11-1): an update whose rank data or formats differ, and nothing else, is waiting for Apply, not a
    failed check; the check for edits blames nobody. Anything a person or another tool changed fails as before. Real
    case (names made up): a new version starts at 22:45, the config check reruns by itself and finds the version's own
    changes in every library, and at 01:47 the check for edits blamed another tool"""

    def setUp(self):
        super().setUp()
        for _ in range(2):                              # both rounds of the marker: the library is in step
            self.round_one()
        self.assertEqual(self.run_cmd(T.cmd_verify)[0], 0)
        self.assertTrue(self.locked_off())

    def locked_off(self):
        return os.path.exists(os.path.join(self.model.state_dir, "verified.json"))

    def update(self):
        """a new version: its number and a score"""
        for p in (mock.patch.object(T, "VERSION", "9.9.9"),
                  mock.patch.dict(self.model.d["scores"], {"t3": self.model.d["scores"]["t3"] + 25})):
            p.start()
            self.addCleanup(p.stop)

    def check(self, fn, rc=1):
        got, out = self.run_cmd(fn)
        self.assertEqual(got, rc, out)
        return out

    def test_only_the_update(self):
        self.update()
        out = self.check(T.cmd_verify)
        self.assertRegex(out, r"VERIFY WAITING - the sweep is locked until you apply: Optimizearr 9\.9\.9 has \d+ "
                              r"changes? to apply in 1 library\. Next: plan, then apply")
        self.assertNotIn("FAIL", out)
        self.assertRegex(out, r"  wait  radarr: live differs from desired \(\d+ change")
        self.assertFalse(self.locked_off())                          # the search stays locked
        out = self.check(T.cmd_drift)
        self.assertIn("DRIFT WAITING - nobody edited anything: Optimizearr 9.9.9 has ", out)
        self.assertIn("radarr waits for Apply", out)
        self.assertNotIn("DRIFT:", out)
        rc, out = self.run_cmd(T.cmd_plan)                           # Apply ends it
        self.assertEqual(self.run_cmd(T.cmd_apply, planfile=self.plan_file(out))[0], 0)
        self.assertIn("VERIFY PASSED", self.check(T.cmd_verify, 0))
        self.assertTrue(self.locked_off())

    def test_a_group_the_update_adds(self):
        """the test releases the new format is needed for wait for Apply too; one failing for another reason doesn't"""
        br1 = self.model.d["x264_groups"]["br1"]
        with mock.patch.dict(self.model.d["x264_groups"], {"br1": [g for g in br1 if g != "DON"]}):
            rc, out = self.run_cmd(T.cmd_plan)                       # what the version before wrote
            self.assertEqual(self.run_cmd(T.cmd_apply, planfile=self.plan_file(out))[0], 0)
        self.update()
        out = self.check(T.cmd_verify)
        self.assertRegex(out, r"  \[wait\] \S+x264-DON\n")
        self.assertIn("VERIFY WAITING", out)
        with mock.patch.object(self.mem, "get", side_effect=self.without("AI dub (block)")):
            out = self.check(T.cmd_verify)
        self.assertIn("VERIFY FAILED", out)

    def without(self, name):
        """the arr's parser no longer matches this format, which the update doesn't touch"""
        real = type(self.mem).get.__get__(self.mem)

        def get(path, *a, **kw):
            r = real(path, *a, **kw)
            if str(path).startswith("/parse"):
                r = dict(r, customFormats=[c for c in r.get("customFormats") or [] if c["name"] != name])
            return r
        return get

    def test_a_setting_that_makes_no_format_leaves_the_proof(self):
        """every block of the config is on one side or the other, so a new one has to be placed"""
        self.assertEqual(set(T.MATCH_CONFIG_USED) | set(T.MATCH_CONFIG_LEFT_OUT), T.KNOWN_CONFIG_KEYS)
        self.assertFalse(set(T.MATCH_CONFIG_USED) & set(T.MATCH_CONFIG_LEFT_OUT))
        self.update()
        plan = self.plan_ops(self.run_cmd(T.cmd_plan)[1])
        was = T.match_inputs(self.model)["config"]
        c, lib = self.model.c, self.model.c["instances"]["radarr"]
        for d, keys in ((c, T.MATCH_CONFIG_LEFT_OUT), (lib, T.MATCH_LIBRARY_LEFT_OUT),
                        (c.setdefault("decisions", {}), T.MATCH_DECISIONS_LEFT_OUT), (c, ("_comment",)), (lib, ("_comment",))):
            for k in keys:
                with self.subTest(k), mock.patch.dict(d, {k: {"made_up": 1}}):
                    self.assertEqual(T.match_inputs(self.model)["config"], was)
        new = {k: {"made_up": 1} for k in T.MATCH_CONFIG_LEFT_OUT if k not in ("schema", "state_dir", "connection", "sweep")}
        c.update(new, sweep={"max_searches_per_day": 7})
        self.assertIn("VERIFY WAITING", self.check(T.cmd_verify))
        self.assertIn("DRIFT WAITING", self.check(T.cmd_drift))
        self.assertEqual(self.plan_ops(self.run_cmd(T.cmd_plan)[1]), plan)       # and the plan is the same one

    def test_a_setting_that_can_change_formats_scores_profiles_or_naming_ends_the_proof(self):
        self.update()
        c, lib = self.model.c, self.model.c["instances"]["radarr"]
        ladder = {k: list(reversed(v)) if isinstance(v, list) else v for k, v in c["ladders"].items()}
        for d, new in ((c, {"ladders": ladder}), (c, {"brand_new_block": {}}),
                       (c, {"decisions": dict(c.get("decisions") or {}, require_x264_text=True, size_floor_exact=True)}),
                       (c["instances"], {"radarr-new": {"app": "radarr", "mode": "protect", "url": "http://127.0.0.1:1"}}),
                       (lib, {"score_overrides": {"lq": -5000}}), (lib, {"naming": {"movie": "x"}}), (lib, {"url": "http://127.0.0.1:2"}),
                       (lib, {"thresholds": {"minFormatScore": 1}}), (lib, {"features": {}}), (lib, {"keep_formats": ["LQ"]})):
            with self.subTest(str(list(new))):
                was = T.match_inputs(self.model)["config"]
                with mock.patch.dict(d, new):
                    self.assertNotEqual(T.match_inputs(self.model)["config"], was)
        with mock.patch.dict(lib, {"score_overrides": {"lq": -5000}}):
            self.assertIn("VERIFY FAILED", self.check(T.cmd_verify))

    def waits(self, change=None):
        """update_waiting's answer for the plan of now, with `change` made to its ops first"""
        live = T.read_live(self.mem, "radarr")
        ops, R = T.plan_instance(self.model, "radarr", "radarr", live)
        self.assertTrue(T.count_ops(ops))
        ops.update(change or {})
        return T.update_waiting(self.model, "radarr", "radarr", live, ops, R)

    def test_a_held_plan_needs_everything_unchanged(self):
        """a plan between the marker's rounds doesn't say what it holds back: an edit it wouldn't name counts too"""
        self.update()
        held = {"rollout": {"stage": "P1", "held": True, "held_formats": 1}}
        self.assertTrue(self.waits(held))
        self.mem.cfs.append({"id": 9999, "name": "Made by hand", "includeCustomFormatWhenRenaming": False, "specifications": [
            T.spec("made up", "ReleaseTitleSpecification", r"\bMADEUP\b", required=True)]})
        self.mem.profiles[0]["formatItems"].append({"format": 9999, "name": "Made by hand", "score": 0})
        self.assertTrue(self.waits())                                # beside the update, touched by neither
        self.assertIsNone(self.waits(held))

    def test_a_title_or_a_whole_profile_is_never_an_update(self):
        self.update()
        self.assertTrue(self.waits())
        for k in ("moves", "unmonitor", "profile_create", "profile_delete"):
            with self.subTest(k):
                ops = {k: [{"id": 1, "name": "made up", "title": "made up", "from": "a", "to": "b"}]}
                with mock.patch.object(T, "simulate_state", return_value=mock.Mock(cfs=[], profiles=[])), \
                        mock.patch.object(T, "invariants", return_value=[]), \
                        mock.patch.object(T, "resource_invariants", return_value=[]):
                    self.assertTrue(self.waits())
                    self.assertIsNone(self.waits(ops))

    def test_a_title_list_or_a_rank_move_is_no_update(self):
        self.update()
        self.assertTrue(self.waits())
        for at in ("o", "rank_moves"):
            with self.subTest(at), mock.patch.object(self.model, at, {"made_up": {"1": "x"}}, create=True):
                self.assertIsNone(self.waits())

    def test_an_update_that_breaks_a_rank_rule_fails(self):
        self.update()
        with mock.patch.dict(self.model.d["scores"], {"t3": self.model.d["scores"]["t1"] + 500}):
            self.assertTrue(self.waits()["fails"])
            self.assertIn("VERIFY FAILED", self.check(T.cmd_verify))

    def test_a_hand_edit_beside_the_update_fails(self):
        self.update()
        self.mem.profiles[0]["minFormatScore"] = 5
        self.assertIn("VERIFY FAILED", self.check(T.cmd_verify))
        out = self.check(T.cmd_drift)
        self.assertIn("DRIFT:", out)
        self.assertIn("radarr found edits", out)

    def test_a_hand_edit_alone_fails(self):
        self.mem.profiles[0]["formatItems"][0]["score"] += 7
        self.assertIn("VERIFY FAILED", self.check(T.cmd_verify))
        self.assertNotIn("WAITING", self.check(T.cmd_drift))

    def test_a_setting_not_applied_yet_is_no_update(self):
        self.update()
        self.model.c["decisions"] = dict(self.model.c.get("decisions") or {}, made_up=1)
        self.assertIn("VERIFY FAILED", self.check(T.cmd_verify))

    def test_with_no_record_nothing_is_proven(self):
        self.update()
        os.remove(os.path.join(self.model.state_dir, T.LAST_MATCH_FILE))
        self.assertIn("VERIFY FAILED", self.check(T.cmd_verify))
        self.assertIn("DRIFT:", self.check(T.cmd_drift))

    def test_updates_never_look_like_another_tool(self):
        """N11-1: a setting that waits for its Apply, again and again, is our side moving"""
        t3 = self.model.d["scores"]["t3"]
        for i in range(1, 5):
            os.remove(os.path.join(self.model.state_dir, T.LAST_MATCH_FILE)) if i == 4 else None
            with mock.patch.dict(self.model.c, {"decisions": dict(self.model.c.get("decisions") or {}, made_up=i)}), \
                    mock.patch.dict(self.model.d["scores"], {"t3": t3 + 25 * (i % 2)}):
                rc, out = self.run_cmd(T.cmd_drift)
                self.assertNotIn("another tool", out)
            self.check(T.cmd_drift, 0)

    def test_another_tool_is_still_named(self):
        item = self.mem.profiles[0]["formatItems"][0]
        was = item["score"]
        for i in range(2):
            item["score"] = was + 7                                  # written back after each fix
            out = self.check(T.cmd_drift)
            item["score"] = was
            self.check(T.cmd_drift, 0)
        self.assertIn("another tool is probably writing this library", out)

    def test_each_difference_has_its_own_mark(self):
        """1.1.9 (P2-1): what To fix's Hide is tied to: the same edit, the same mark; another value or thing, a new one"""
        def marks():
            self.check(T.cmd_drift)
            return set(T.read_json_quiet(T.state_path(self.model, "drift-history.json"))["differs"]["radarr"])
        items = self.mem.profiles[0]["formatItems"]
        items[0]["score"] += 7
        one = marks()
        self.assertEqual((len(one), marks()), (1, one))
        items[1]["score"] += 7
        self.assertLess(one, marks())
        items[1]["score"] -= 7
        items[0]["score"] += 1
        self.assertFalse(one & marks())
        items[0]["score"] -= 8
        self.check(T.cmd_drift, 0)
        self.assertEqual(T.read_json_quiet(T.state_path(self.model, "drift-history.json"))["differs"], {})

    def marks(self):
        d = T.read_json_quiet(T.state_path(self.model, "drift-history.json"))["differs"]
        return {x for v in d.values() for x in v}

    def test_every_line_of_the_check_has_a_mark(self):
        """1.1.9 (R2-1): a refused key, a library that is down, another tool's line and any other line are new marks
        beside a known edit; its count alone is none"""
        self.mem.profiles[0]["formatItems"][0]["score"] += 7
        self.check(T.cmd_drift)
        edit = self.marks()
        real, seen = T.connect, [edit]
        for err, word in (("HTTP 401: Unauthorized", T.DRIFT_KEY_REFUSED), ("Connection refused", "not reachable")):
            def connect(model, *a, **k):
                got = real(model, *a, **k)
                model.unreachable, model.connect_errors = ["sonarr"], {"sonarr": err}  # noqa: B023
                return got
            with self.subTest(word), mock.patch.object(T, "connect", connect):
                self.assertIn(word, self.check(T.cmd_drift))
                self.assertLess(edit, self.marks())
                self.assertNotIn(self.marks(), seen)
                seen.append(self.marks())
        with mock.patch.object(T, "invariants", lambda *a: ["radarr: a made-up rule fails"]):
            self.assertIn("made-up rule", self.check(T.cmd_drift))
            self.assertLess(edit, self.marks())
        with mock.patch.object(T, "drift_differs", lambda *a: (["0" * 12], False)):    # a difference with no mark
            self.check(T.cmd_drift)
            self.assertEqual(len(self.marks()), 2)

    def test_another_tools_line_is_a_new_mark(self):
        item = self.mem.profiles[0]["formatItems"][0]
        was, got = item["score"], []
        for _ in range(4):
            item["score"] = was + 7
            out = self.check(T.cmd_drift)
            got.append(("another tool is probably writing" in out, self.marks()))
            item["score"] = was
            self.check(T.cmd_drift, 0)
        plain, said = ([m for w, m in got if w is x] for x in (False, True))
        self.assertTrue(plain and len(said) > 1, got)
        self.assertLess(plain[-1], said[0])
        self.assertEqual(said[0], said[-1])                              # "came back N times" counts on: nothing new

    def test_the_counts_from_before_start_again(self):
        T.write_json_atomic(T.state_path(self.model, "drift-history.json"),
                            {"radarr": {"open": [], "n": {"format 'LQ'": 9}}})
        self.check(T.cmd_drift, 0)
        d = T.read_json_quiet(T.state_path(self.model, "drift-history.json"))
        self.assertEqual(d["version"], T.DRIFT_HISTORY_V)
        self.assertNotIn(9, str(d["libraries"]).split())
        self.assertNotIn("LQ", str(d))


class ConfigCheck(unittest.TestCase):
    def load(self, value):
        tmp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, tmp, True)
        with open(I.CONFIG) as fh:
            c = json.load(fh)
        c["instances"]["radarr"].setdefault("features", {})["file_marker"] = value
        p = os.path.join(tmp, "instances.json")
        with open(p, "w") as fh:
            json.dump(c, fh)
        return T.Model(config_path=p, need_overlay=False)

    def test_file_marker_is_a_known_boolean_feature(self):
        self.assertIn("file_marker", T.KNOWN_FEATURES)
        self.assertFalse(T.file_marker_enabled(self.load(False), "radarr"))
        self.assertTrue(T.file_marker_enabled(self.load(True), "radarr"))
        with self.assertRaises(T.Abort) as e:
            self.load("no")
        self.assertIn("features.file_marker must be true or false", str(e.exception))

    def test_default_is_on(self):
        m = T.Model(config_path=I.CONFIG, need_overlay=False)
        self.assertTrue(T.file_marker_enabled(m, "radarr"))

    def test_schema_and_example_know_it(self):
        with open(os.path.join(ROOT, "config", "schema", "instances.schema.json")) as fh:
            s = json.load(fh)
        found = []

        def walk(x):
            if isinstance(x, dict):
                if isinstance(x.get("features"), dict) and "file_marker" in (x["features"].get("properties") or {}):
                    found.append(x["features"]["properties"]["file_marker"])
                for v in x.values():
                    walk(v)
            elif isinstance(x, list):
                for v in x:
                    walk(v)
        walk(s)
        self.assertEqual(found, [{"type": "boolean"}])
        with open(os.path.join(ROOT, "config", "instances.example.json")) as fh:
            ex = json.load(fh)
        for n, ic in ex["instances"].items():
            if isinstance(ic, dict) and ic.get("mode") == "tiered":
                self.assertIs(ic["features"].get("file_marker"), True, n)


class FileNames(unittest.TestCase):
    """offline scoring: a file is scored with its file name and extension, a release never carries one"""
    marker = {"name": T.FILE_MARKER_CF, "specifications": [
        T.spec(T.FILE_MARKER_CF, "ReleaseTitleSpecification", FILE_RX, required=True)]}

    def test_the_marker_here_is_the_shipped_one(self):
        m = T.Model(config_path=I.CONFIG, need_overlay=False)
        self.assertEqual(m.d["regex"]["file_on_disk"], FILE_RX)
        built = T.Builder(m, "radarr").build()["cfs"][T.FILE_MARKER_CF]["specifications"]
        self.assertEqual([T.sval(s) for s in built], [FILE_RX])

    def test_release_titles_lose_a_media_extension(self):
        for t in ("A.2020.1080p.BluRay.x264-GRP.mkv", "A.2020.1080p.BluRay.x264-GRP.MKV",
                  "A.2020.1080p.BluRay.x264-GRP.mts", "A.2020.1080p.BluRay.x264-GRP.par2"):
            self.assertEqual(T.release_title(t), "A.2020.1080p.BluRay.x264-GRP", t)
            self.assertEqual(T.evaluate([self.marker], t, "radarr"), set(), t)
        self.assertEqual(T.release_title("A.2020.1080p.BluRay.x264-GRP.txt"), "A.2020.1080p.BluRay.x264-GRP.txt")

    def test_a_file_is_scored_with_its_file_name(self):
        t = "A.2020.1080p.BluRay.x264-GRP"
        self.assertEqual(T.evaluate([self.marker], t, "radarr", filename="A (2020).mkv"), {T.FILE_MARKER_CF})
        self.assertEqual(T.evaluate([self.marker], t, "radarr", filename="A (2020).mts"), set())   # not listed
        self.assertEqual(T.evaluate([self.marker], t, "radarr"), set())

    def test_stored_file_name_and_old_snapshots(self):
        self.assertEqual(T.stored_file_name({"file": "x.mp4", "name": "Scene-GRP", "scene": True}), "x.mp4")
        self.assertEqual(T.stored_file_name({"name": "Season 1/Show - S01E01.mkv", "scene": False}), "Show - S01E01.mkv")
        self.assertEqual(T.stored_file_name({"name": "Season 1\\Show - S01E01.mp4"}), "Show - S01E01.mp4")
        self.assertEqual(T.stored_file_name({"name": "Show.S01E01.1080p.WEB.x264-NTb", "scene": True}),
                         "Show.S01E01.1080p.WEB.x264-NTb.mkv")
        self.assertEqual(T.stored_file_name({"name": ""}), "")

    def test_snapshot_keeps_the_file_name(self):
        f = {"sceneName": "A.2020.1080p.BluRay.x264-GRP", "relativePath": "A (2020)/A (2020).mkv", "size": 1}
        s = T.snapshot_file({"id": 1, "title": "A"}, f, {})
        self.assertEqual(s["file"], "A (2020).mkv")
        self.assertEqual(s["name"], "A.2020.1080p.BluRay.x264-GRP")

    def test_memarr_scores_files_with_the_extension_and_parse_without(self):
        mem = T.MemArr("radarr", [dict(self.marker, id=1)], [], [], files=[
            {"id": 1, "movieId": 1, "sceneName": "A.2020.1080p.BluRay.x264-GRP", "relativePath": "A (2020).mkv",
             "size": 1},
            {"id": 2, "movieId": 2, "sceneName": "B.2020.1080p.BluRay.x264-GRP", "relativePath": "B (2020).mts",
             "size": 1}])
        self.assertEqual([c["name"] for c in mem.get("/moviefile/1")["customFormats"]], [T.FILE_MARKER_CF])
        self.assertEqual(mem.get("/moviefile/2")["customFormats"], [])
        self.assertEqual(mem.get("/parse?title=A.2020.1080p.BluRay.x264-GRP.mkv")["customFormats"], [])


class CallSites(unittest.TestCase):
    """every offline scorer of a stored file passes the file name; release scorers don't"""

    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.model = T.Model(config_path=I.CONFIG, need_overlay=False)
        self.model.state_dir = os.path.join(self.tmp, "state")
        os.makedirs(self.model.state_dir, exist_ok=True)
        self.new = {"item": 1, "title": "NTb Film", "year": 2020, "season": None,
                    "name": "NTb.Film.2020.1080p.WEB-DL.DDP5.1.H.264-NTb", "file": "NTb Film (2020).mkv",
                    "scene": True, "group": "NTb", "size": 6e9, "res": 1080, "codec": "x264", "monitored": True,
                    "profile": "1080p"}
        self.old = dict(self.new, item=2, title="Old Film", name="Old.Film.2020.1080p.WEB-DL.DDP5.1.H.264-NTb")
        self.old.pop("file")
        T.write_snapshot(self.model, "snapshot-files.json.gz",
                         {"radarr": {"app": "radarr", "files": [self.new, self.old]}})

    def filenames(self, fn):
        with mock.patch.object(T, "evaluate", wraps=T.evaluate) as ev:
            out = fn()
        return out, [c.kwargs.get("filename") for c in ev.call_args_list]

    def test_ladder_file_scores(self):
        _, names = self.filenames(lambda: T.ladder_file_scores(self.model, "radarr", [self.new, self.old]))
        self.assertEqual(names, ["NTb Film (2020).mkv", self.old["name"] + ".mkv"])

    def test_day_one_estimate(self):
        _, names = self.filenames(lambda: T.day_one_estimate(self.model))
        self.assertEqual(sorted(names), sorted(["NTb Film (2020).mkv", self.old["name"] + ".mkv"]))

    def test_what_if_files_have_a_file_name_and_grabs_none(self):
        T.write_snapshot(self.model, "snapshot-grabs.json.gz", {"radarr": {"app": "radarr", "grabs": [
            {"title": "Grab.2024.1080p.WEB-DL.H.264-NTb.mkv", "group": "NTb", "date": "2026-12-01T10:00:00Z"}]}})
        _, names = self.filenames(lambda: T.what_if(self.model, [("NTb", "t3")]))
        self.assertEqual(names.count("NTb Film (2020).mkv"), 1)              # read once for both sides (1.1.3)
        self.assertEqual(names.count(self.old["name"] + ".mkv"), 1)
        self.assertEqual(names.count(None), 1)                               # the grab

    def test_explain_scores_a_title_as_a_release(self):
        mem = T.MemArr("radarr", [], [], [])
        out = T.explain_title(self.model, "radarr", mem, "radarr", "A.2020.1080p.BluRay.x264-GRP.mkv")
        self.assertNotIn(T.FILE_MARKER_CF, out["expected"]["formats"])

    def test_misscored_counts_the_kept_format_as_x264(self):
        f = {"mediaInfo": {"videoCodec": "x265"}, "releaseGroup": "Tigole",
             "customFormats": [{"name": KEPT}], "quality": q()}
        bad, _, hit = T.file_misscored(self.model, set(), f)
        self.assertIn(KEPT, hit)


if __name__ == "__main__":
    unittest.main()
