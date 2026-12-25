"""Integration tests against in-memory fake Radarr/Sonarr (MemArr): plan -> apply -> verify -> plan is empty.
The fakes start in a typical drifted state (as left by an older script run without its policy hooks): Lossless Tier 6 = 2700, Large x264 at
7 GiB, x264 Tier 2 without KNiVES, Efficient compact = 600, no variants for some titles.
Run from the tool folder:  python3 -m unittest discover -s tests -v"""
import copy, io, json, os, shutil, sys, tempfile, unittest
from contextlib import redirect_stdout

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import _testenv  # noqa: E402,F401  each test starts clean (tests/_testenv.py)
import arrtool as T  # noqa: E402

CONFIG = os.path.join(ROOT, "tests", "fixtures", "instances.test.json")


def wjson(path, obj):
    with open(path, "w") as fh:
        json.dump(obj, fh)


def quality_items():
    return [{"id": 1000, "name": "1080p", "allowed": True, "items": [
        {"quality": {"id": 3, "name": "WEBDL-1080p"}, "items": [], "allowed": True},
        {"quality": {"id": 15, "name": "WEBRip-1080p"}, "items": [], "allowed": True},
        {"quality": {"id": 7, "name": "Bluray-1080p"}, "items": [], "allowed": True},
        {"quality": {"id": 9, "name": "HDTV-1080p"}, "items": [], "allowed": True}]},
        {"quality": {"id": 22, "name": "BR-DISK"}, "items": [], "allowed": False}]


def old_state(model, name, app):
    """an arr left in an older state: a model with known-bad values. Its first full Apply is on record, so its formats
    are the tool's (1.1.10: format_owners)"""
    T.setup_done_mark(model, [name])
    old = copy.deepcopy(model)
    old.d = copy.deepcopy(model.d)
    old.d["large264"]["radarr"]["min"] = 7
    old.d["x264_groups"]["extra_t2"] = []
    old.c = copy.deepcopy(model.c)
    R = T.Builder(old, name).build()
    cfs = []
    for i, (n, body) in enumerate(R["cfs"].items(), start=1):
        b = copy.deepcopy(body)
        b["id"] = i
        cfs.append(b)
    def prof(pid, pname):
        return {"id": pid, "name": pname, "upgradeAllowed": True, "cutoff": 1000, "items": quality_items(),
                "minFormatScore": 0, "cutoffFormatScore": 5600, "minUpgradeFormatScore": 100,
                "language": {"id": 1, "name": "English"},
                "formatItems": [{"format": c["id"], "name": c["name"], "score": R["scores"].get(c["name"], 0)}
                                for c in cfs]}
    profiles = [prof(1, "1080p")]
    if app == "radarr":
        profiles.append(prof(2, "1080p" + T.SEP + "Lossless"))     # exists but scored like base (regression)
    else:
        profiles.append(prof(2, "1080p" + T.SEP + "Efficient"))    # compact 600 (regression)
    qdefs = [{"id": 1, "quality": {"name": "WEBDL-1080p"}, "minSize": 4},
             {"id": 2, "quality": {"name": "Bluray-1080p"}, "minSize": 25},
             {"id": 3, "quality": {"name": "HDTV-1080p"}, "minSize": 4},
             {"id": 4, "quality": {"name": "WEBRip-1080p"}, "minSize": 4},
             {"id": 5, "quality": {"name": "SDTV"}, "minSize": 2}]
    return cfs, profiles, qdefs


def mi(codec, audio, runtime="1:40:00"):
    return {"videoCodec": codec, "audioCodec": audio, "runTime": runtime}


class Guarded:
    """a fake arr behind the real Client's protected-instance rule: the old stub handed the bare fake to every
    command, so the "no writes to the protected library" checks passed because nothing tried, not because a write was
    refused. Reads, attributes and .writes go straight to the fake."""

    def __init__(self, mem, model, name, undo=False, queue_clean=False):
        self.__dict__["mem"] = mem
        rename = model.rename_ok(name)
        self.__dict__["rule"] = T.Client("http://fake", "k", mem.app, name, model.protected(name),
                                         allow_rename=rename, relabel_to=T.relabel_names(model, name, undo)
                                         if rename else (), allow_queue_delete=queue_clean and name in (
                                             (model.c.get("queue_clean") or {}).get("protected_libraries") or []))
        self.rule.get = lambda path: mem.get(path)

    def __getattr__(self, a):
        return getattr(self.mem, a)

    def __setattr__(self, a, v):
        if a == "sweep_search":                  # the sweep's flag lives on the real Client's rule
            self.rule.sweep_search = v
            return
        setattr(self.mem, a, v)

    def _check(self, method, path, body=None):
        if self.rule.protect and not self.rule._rename_write(method, path, body) and \
                not self.rule._sweep_search_write(method, path, body):
            T.die(f"BLOCKED: {method} {path} on protected instance {self.rule.name} (no code path may write here)")

    def post(self, path, body):
        self._check("POST", path, body)
        return self.mem.post(path, body)

    def put(self, path, body):
        self._check("PUT", path, body)
        return self.mem.put(path, body)

    def delete(self, path):
        self._check("DELETE", path)
        return self.mem.delete(path)


def gated(mem, name):
    """a Managed library's fake arr with every write through the real Client._req (1.1.8): its gates, then its journal
    when the command set one (cli.journal). The MemArr itself is returned, so a test still reads .writes and .items.
    mem.answer(method, path), when a test sets it, answers past the gate instead (it raises what the arr's answer would)"""
    if type(mem) is not T.MemArr or getattr(mem, "_gated", None):
        return mem
    mem._gated, mem.answer = True, None

    def through(method, send):
        def write(path, *body):
            rule = T.Client("http://fake", "k", mem.app, name, False, retry_waits=[])
            for k, v in vars(mem).items():          # what the command bound on it: journal, pack_grab, ...
                if hasattr(T.Client, k) or k == "journal":
                    setattr(rule, k, v)
            rule.get = mem.get
            rule._send = lambda m, p, data: mem.answer(m, p) if mem.answer else send(path, *body)
            return rule._req(method, path, *body)
        return write
    for method in ("post", "put", "delete"):
        setattr(mem, method, through(method.upper(), getattr(mem, method)))
    return mem


class Integration(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.overlay = os.path.join(self.tmp, "overlay.json")
        wjson(self.overlay, {"schema": 1, "instances": {"sonarr": {"variants": {
            "Keep": [{"title": "Example Keep Show", "year": 2002, "tvdbId": None}],
            "Efficient": [{"title": "Example Sitcom", "year": 1999, "tvdbId": None}]}}}})
        self.model = T.Model(config_path=CONFIG, overlay_path=self.overlay)
        self.model.state_dir = os.path.join(self.tmp, "state")
        cfs, profiles, qdefs = old_state(self.model, "radarr", "radarr")
        movies = [{"id": 1, "title": "Fast Five", "year": 2011, "qualityProfileId": 1, "monitored": True, "runtime": 130},
                  {"id": 2, "title": "Hacksaw Ridge", "year": 2016, "qualityProfileId": 2, "monitored": True, "runtime": 139},
                  {"id": 3, "title": "Barbershop", "year": 2002, "qualityProfileId": 1, "monitored": True, "runtime": 102}]
        files = [{"id": 11, "movieId": 1, "size": 14e9, "releaseGroup": "LEGACY264", "mediaInfo": mi("x264", "DTS-HD MA")},
                 {"id": 12, "movieId": 2, "size": 9e9, "releaseGroup": "Silence", "mediaInfo": mi("x265", "EAC3")},
                 {"id": 13, "movieId": 3, "size": 2.0e9, "releaseGroup": "LEGACY264", "mediaInfo": mi("x264", "AC3")}]
        self.radarr = T.MemArr("radarr", cfs, profiles, qdefs, items=movies, files=files, version="6.4.4")
        cfs, profiles, qdefs = old_state(self.model, "sonarr", "sonarr")
        series = [{"id": 1, "title": "Example Keep Show", "year": 2002, "qualityProfileId": 1, "monitored": True, "runtime": 60,
                   "seasons": [{"seasonNumber": 0, "monitored": True}, {"seasonNumber": 1, "monitored": True}]},
                  {"id": 2, "title": "Example Sitcom", "year": 1999, "qualityProfileId": 1, "monitored": True, "runtime": 22,
                   "seasons": [{"seasonNumber": 1, "monitored": True}]},
                  {"id": 3, "title": "Silo", "year": 2023, "qualityProfileId": 2, "monitored": True, "runtime": 50,
                   "seasons": [{"seasonNumber": 1, "monitored": True}]}]
        sfiles = [{"id": 21, "seriesId": 1, "seasonNumber": 1, "size": 3.2e9, "releaseGroup": "LEGACY264",
                   "relativePath": "Season 1/Example Keep Show - S01E01 - Pilot.mkv", "mediaInfo": mi("x264", "AC3", "1:00:00")},
                  {"id": 22, "seriesId": 1, "seasonNumber": 1, "size": 1.0e9, "releaseGroup": "LEGACY264",
                   "relativePath": "Season 1/Example Keep Show - S01E02 - Two.mkv", "mediaInfo": mi("x264", "AC3", "1:00:00")}]
        self.sonarr = T.MemArr("sonarr", cfs, profiles, qdefs, items=series, files=sfiles, version="4.0.20")
        self.disney = T.MemArr("radarr", [], [], [], version="6.4.4")
        self.clients = {"radarr": (self.radarr, "radarr", "6.4.4"),
                        "sonarr": (self.sonarr, "sonarr", "4.0.20"),
                        "radarr-archive": (self.disney, "radarr", "6.4.4")}
        self._connect = T.connect
        def connect(model, only=None, journal=None, need_all_listed=False, undo=False, queue_clean=False):
            model.unreachable = []
            return {k: ((Guarded(v[0], model, k, undo, queue_clean),) + tuple(v[1:]) if model.protected(k) else
                        (gated(v[0], k),) + tuple(v[1:]))
                    for k, v in self.clients.items() if not only or k in only}
        T.connect = connect

    def tearDown(self):
        T.connect = self._connect

    def run_cmd(self, fn, **kw):
        # 1.1.1 A1: these tests write no audit snapshot, so every apply would need --confirm-demotions (the
        # check fails closed); the tests of the gate itself (test_demotions.py) pass it explicitly
        if fn is T.cmd_apply:
            kw.setdefault("confirm_demotions", True)
        args = type("A", (), dict({"only": None}, **kw))()
        buf = io.StringIO()
        with redirect_stdout(buf):
            rc = fn(self.model, args)
        return rc, buf.getvalue()

    def test_plan_apply_verify_idempotent(self):
        # the regressed state breaks invariants live
        R = T.Builder(self.model, "radarr").build()
        self.assertTrue(T.invariants(self.model, "radarr", R, self.radarr.cfs, self.radarr.profiles))
        rc, out = self.run_cmd(T.cmd_plan)
        self.assertEqual(rc, 0, out)
        plan_file = out.split("plan file: ")[1].split()[0]
        with open(plan_file) as fh:
            plan = json.load(fh)
        ops_r = plan["instances"]["radarr"]["ops"]
        self.assertTrue(any(u["old_name"] == "Large x264 (legacy import)" for u in ops_r["cf_update"]))
        moves = {m["title"]: m["to"] for m in ops_r["moves"]}
        self.assertEqual(moves.get("Fast Five (2011)"), "1080p" + T.SEP + "Lossless")
        self.assertEqual(moves.get("Hacksaw Ridge (2016)"), "1080p")      # x265 now: back to base
        self.assertNotIn("radarr-archive", plan["instances"])        # protected: never planned
        ops_s = plan["instances"]["sonarr"]["ops"]
        smoves = {m["title"]: m["to"] for m in ops_s["moves"]}
        self.assertEqual(smoves.get("Example Keep Show (2002)"), "1080p" + T.SEP + "Keep")
        self.assertEqual(smoves.get("Example Sitcom (1999)"), "1080p" + T.SEP + "Efficient")
        # 1.1.1: Silo sits in Efficient in Sonarr and the overlay doesn't list it: the overlay only adds, so it stays
        self.assertNotIn("Silo (2023)", smoves)
        self.assertIn("your Keep and Efficient lists only add titles", out)
        rc, out = self.run_cmd(T.cmd_apply, planfile=plan_file)
        self.assertEqual(rc, 0, out)
        self.assertIn("APPLY OK", out)
        # live invariants now hold
        for n, mem in (("radarr", self.radarr), ("sonarr", self.sonarr)):
            R = T.Builder(self.model, n).build()
            self.assertEqual(T.invariants(self.model, n, R, mem.cfs, mem.profiles), [])
        lossless = next(p for p in self.radarr.profiles if p["name"].endswith("Lossless"))
        sc = {fi["name"]: fi["score"] for fi in lossless["formatItems"]}
        self.assertEqual(sc["x265 Tier 6 (Tigole, DarQ, LSt, HONE)"], 0)
        self.assertEqual(sc["x265 QxR"], 3700)
        self.assertEqual(lossless["language"]["name"], "Any")
        keep = next(p for p in self.sonarr.profiles if p["name"].endswith("Keep"))
        self.assertFalse(keep["upgradeAllowed"])
        # size floors raised, never lowered
        qd = {q["quality"]["name"]: q["minSize"] for q in self.radarr.qdefs}
        self.assertEqual(qd["WEBDL-1080p"], 10)
        self.assertEqual(qd["Bluray-1080p"], 25)
        self.assertEqual(qd["SDTV"], 2)
        # a second plan is empty (idempotent)
        for n, (mem, app, v) in self.clients.items():
            if self.model.protected(n):
                continue
            ops, _ = T.plan_instance(self.model, n, app, T.read_live(mem, app))
            self.assertEqual(T.count_ops(ops), 0, T.describe(ops))
        # verify passes against the fake parser and unlocks the sweep
        rc, out = self.run_cmd(T.cmd_verify)
        self.assertEqual(rc, 0, out)
        self.assertTrue(os.path.exists(os.path.join(self.model.state_dir, "verified.json")))
        # protected instance untouched
        self.assertEqual(self.disney.writes, [])

    def test_size_floor_exact_decision_lowers_stricter_floor(self):
        self.model.c["decisions"]["size_floor_exact"]["enabled"] = True
        rc, out = self.run_cmd(T.cmd_plan)
        self.assertEqual(rc, 0, out)
        plan_file = out.split("plan file: ")[1].split()[0]
        rc, out = self.run_cmd(T.cmd_apply, planfile=plan_file)
        self.assertEqual(rc, 0, out)
        qd = {q["quality"]["name"]: q["minSize"] for q in self.radarr.qdefs}
        self.assertEqual(qd["Bluray-1080p"], 10)           # lowered only because the decision is on
        self.assertEqual(qd["WEBDL-1080p"], 10)
        self.assertEqual(qd["SDTV"], 2)                     # unlisted qualities untouched
        ops, _ = T.plan_instance(self.model, "radarr", "radarr", T.read_live(self.radarr, "radarr"))
        self.assertEqual(T.count_ops(ops), 0, T.describe(ops))

    def test_apply_refuses_stale_plan(self):
        rc, out = self.run_cmd(T.cmd_plan)
        plan_file = out.split("plan file: ")[1].split()[0]
        self.radarr.cfs[0]["name"] = self.radarr.cfs[0]["name"] + " (edited by hand)"
        with self.assertRaises(T.Abort) as cm:
            self.run_cmd(T.cmd_apply, planfile=plan_file)
        self.assertIn("changed since the plan", str(cm.exception))
        self.assertEqual(self.radarr.writes, [])          # nothing written, not even a partial apply

    def test_protected_client_cannot_write(self):
        c = _testenv.offline_client("http://127.0.0.1:9", "k", "radarr", "radarr-archive", True)
        with self.assertRaises(T.Abort):
            c.post("/customformat", {})
        with self.assertRaises(T.Abort):
            c.delete("/queue/1")

    def test_fail_closed_on_missing_files_and_bad_config(self):
        with self.assertRaises(T.Abort):
            T.Model(data_path=os.path.join(self.tmp, "nope.json"), config_path=CONFIG, overlay_path=self.overlay)
        with open(CONFIG) as fh:
            bad = json.load(fh)
        bad["instances"]["radarr"]["typo_key"] = 1
        p = os.path.join(self.tmp, "bad.json")
        wjson(p, bad)
        with self.assertRaises(T.Abort):
            T.Model(config_path=p, overlay_path=self.overlay)
        # a missing overlay is an empty one (plan_moves keeps titles in a live Keep/Efficient profile: see
        # test_first_run.MissingOverlay)
        m = T.Model(config_path=CONFIG, overlay_path=os.path.join(self.tmp, "missing-overlay.json"))
        self.assertEqual(m.o, {"instances": {}})

    def test_queue_review_rules(self):
        self.sonarr.files = [
            {"id": 101, "seriesId": 3, "seasonNumber": 1, "size": 1.6e9, "releaseGroup": "Silence",
             "mediaInfo": mi("x265", "EAC3", "0:50:00")},
            {"id": 102, "seriesId": 2, "seasonNumber": 1, "size": 0.35e9, "releaseGroup": "NTb",
             "mediaInfo": mi("x264", "EAC3", "0:22:00")}]
        self.sonarr.queue = [
            {"id": 1, "downloadId": "A", "title": "Silo.S01E02.1080p.WEB.H264-FLUX", "seriesId": 3, "size": 2.5e9,
             "series": {"title": "Silo", "qualityProfileId": 1, "runtime": 50},
             "episode": {"hasFile": True, "episodeFileId": 101}},
            {"id": 2, "downloadId": "B", "title": "Example.Sitcom.S01E02.1080p.WEB.H264-NTb", "seriesId": 2, "size": 0.7e9,
             "series": {"title": "Example Sitcom", "qualityProfileId": 2, "runtime": 22},
             "episode": {"hasFile": True, "episodeFileId": 102}},
            {"id": 3, "downloadId": "C", "title": "Silo.S01E09.1080p.WEB.H264-FLUX", "seriesId": 3, "size": 2.5e9,
             "series": {"title": "Silo", "qualityProfileId": 1, "runtime": 50}, "episode": {"hasFile": False}}]
        rows = {r["queue_id"]: r for r in T.queue_review(self.model, "sonarr", self.sonarr, "sonarr")}
        self.assertTrue(any("top-tier x265" in w for w in rows[1]["why"]))
        self.assertTrue(any("Efficient" in w for w in rows[2]["why"]))
        self.assertEqual(rows[3]["why"], [])      # missing episode: keep

    def test_sweep_targets_skip_keep_and_specials(self):
        self.sonarr.files = [
            {"id": 201, "seriesId": 1, "seasonNumber": 0, "size": 0.2e9, "mediaInfo": mi("x264", "AAC", "0:10:00")},
            {"id": 202, "seriesId": 2, "seasonNumber": 1, "size": 0.3e9, "mediaInfo": mi("x264", "AAC", "0:22:00")}]
        for s in self.sonarr.items:
            if s["title"] == "Example Keep Show":
                s["qualityProfileId"] = 3
        self.sonarr.profiles.append(dict(copy.deepcopy(self.sonarr.profiles[0]), id=3, name="1080p" + T.SEP + "Keep"))
        rows = T.sweep_targets(self.model, {"sonarr": (self.sonarr, "sonarr", "4")}, {"skip_keep": True,
                                                                                         "skip_specials": True})
        self.assertEqual([(r["title"], r["season"]) for r in rows], [("Example Sitcom", 1)])



class OverriddenGuardScores(unittest.TestCase):
    """invariants check the scores the library is meant to carry: an owner's score_overrides for the season-pack
    bonus and the language blocks are the desired state, not a failure"""
    setUp, tearDown, run_cmd = Integration.setUp, Integration.tearDown, Integration.run_cmd

    def test_overridden_guard_scores_plan_and_apply(self):
        f = self.model.inst("sonarr").setdefault("features", {})
        self.assertTrue(f.get("season_pack_bonus") and f.get("language_blocks"), f)
        self.model.inst("sonarr")["score_overrides"] = {"season_pack": 75, "polish_block": -9000,
                                                         "lang_code_block": -8000}
        rc, out = self.run_cmd(T.cmd_plan, only="sonarr")
        self.assertEqual(rc, 0, out)
        self.assertNotIn("INVARIANTS FAIL", out)
        plan_file = out.split("plan file: ")[1].split()[0]
        rc, out = self.run_cmd(T.cmd_apply, planfile=plan_file)
        self.assertEqual(rc, 0, out)
        prof = next(p for p in self.sonarr.profiles if any(fi["score"] for fi in p["formatItems"]))
        score = {fi["name"]: fi["score"] for fi in prof["formatItems"]}
        self.assertEqual(score["Season pack (prefer)"], 75)
        self.assertEqual(score["Language code tag (not original)"], -8000)


if __name__ == "__main__":
    unittest.main()
