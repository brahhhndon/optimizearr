"""Mover-pause leaves a torrent seeding when an arr could remove it once stopped
(the arr's own seed-limit rule, mirrored), HolyArrs is refused for writes, the read-only lidarr-report, the FLAC
probe for Lidarr in integrity-scan, and generate.py's size warnings. Offline.
Run: python3 -m unittest discover -s tests -v"""
import io, os, sys, unittest
from contextlib import redirect_stdout
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.dirname(HERE))
import _testenv  # noqa: E402,F401  each test starts clean (tests/_testenv.py)
import arrtool as T  # noqa: E402
import test_integration as I  # noqa: E402

R = T.qb_seed_limit_reached
NOW = 1_000_000


def t(**kw):
    d = {"ratio": 1.0, "seeding_time": 600, "last_activity": NOW - 60}
    d.update(kw)
    return d


class SeedLimit(unittest.TestCase):
    """QBittorrent.cs HasReachedSeedLimit, branch by branch (Radarr's and Sonarr's are the same code)"""

    def test_own_ratio_limit(self):
        self.assertTrue(R(t(ratio_limit=1.0, ratio=0.9995), {}, NOW))         # within 0.001
        self.assertFalse(R(t(ratio_limit=2.0, seeding_time_limit=-1, inactive_seeding_time_limit=-1), {}, NOW))
        self.assertTrue(R(t(ratio_limit=0), {}, NOW))

    def test_global_ratio(self):
        p = {"max_ratio_enabled": True, "max_ratio": 1.0}
        self.assertTrue(R(t(ratio_limit=-2), p, NOW))
        self.assertFalse(R(t(ratio_limit=-2, ratio=0.5), p, NOW))
        self.assertFalse(R(t(ratio_limit=-2), {"max_ratio_enabled": False, "max_ratio": 0.1}, NOW))
        self.assertFalse(R(t(ratio_limit=-1, ratio=99), p, NOW))               # -1: no limit

    def test_seeding_time(self):
        self.assertTrue(R(t(seeding_time_limit=10, seeding_time=600), {}, NOW))     # minutes vs seconds
        self.assertFalse(R(t(seeding_time_limit=11, seeding_time=600), {}, NOW))
        p = {"max_seeding_time_enabled": True, "max_seeding_time": 5}
        self.assertTrue(R(t(seeding_time_limit=-2), p, NOW))
        self.assertIsNone(R({"seeding_time_limit": 5, "ratio": 0.1, "last_activity": NOW}, {}, NOW))

    def test_inactive_seeding_time(self):
        self.assertTrue(R(t(inactive_seeding_time_limit=0, last_activity=NOW - 1), {}, NOW))
        self.assertFalse(R(t(inactive_seeding_time_limit=2), {}, NOW))
        p = {"max_inactive_seeding_time_enabled": True, "max_inactive_seeding_time": 1}
        self.assertTrue(R(t(last_activity=NOW - 61), p, NOW))                  # missing limit = -2 = global
        self.assertIsNone(R({"ratio": 0.1, "seeding_time": 1}, p, NOW))          # no last_activity

    def test_unknown_fails_closed(self):
        self.assertIsNone(R(t(), None, NOW))                     # global limits used, preferences unreadable
        self.assertIsNone(R(t(ratio_limit="x"), {}, NOW))
        self.assertFalse(R(t(ratio_limit=-1, seeding_time_limit=-1, inactive_seeding_time_limit=-1), None, NOW))
        self.assertTrue(R(t(ratio_limit=1.0, ratio=3), None, NOW))     # met on its own limit: known


class FakeArr:
    def __init__(self, dcs, fail=False):
        self.dcs, self.fail = dcs, fail

    def get(self, path):
        assert path == "/downloadclient"
        if self.fail:
            raise OSError("down")
        return self.dcs


def qdc(rc, **kw):
    d = {"implementation": "QBittorrent", "enable": True, "removeCompletedDownloads": rc}
    d.update(kw)
    return d


class RemoveCompleted(unittest.TestCase):
    def ask(self, arrs):
        allc = None if arrs is None else {n: (a, "radarr", "5") for n, a in arrs.items()}
        with mock.patch.object(T, "every_arr_client", lambda m, c, **k: allc):
            return T.arrs_remove_completed(object())

    def test_answers(self):
        self.assertIs(self.ask({"r": FakeArr([qdc(False)]), "s": FakeArr([qdc(False)])}), False)
        self.assertIs(self.ask({"r": FakeArr([qdc(False)]), "s": FakeArr([qdc(True)])}), True)
        self.assertIsNone(self.ask({"r": FakeArr([qdc(None)])}))                   # field missing
        self.assertIsNone(self.ask({"r": FakeArr([], fail=True)}))
        self.assertIsNone(self.ask(None))                                           # a library unreachable
        # a disabled or non-qBittorrent client doesn't count
        self.assertIs(self.ask({"r": FakeArr([qdc(True, enable=False), qdc(True, implementation="Sabnzbd"),
                                              qdc(False)])}), False)


# what HolyArrs answers (app/backend/internal/arrapi/routes.go): an arr's appName and a made-up version, its own name
HOLY_R = {"appName": "Radarr", "instanceName": "HolyArrs", "packageAuthor": "HolyArrs", "version": "5.0.99.0"}
HOLY_S = dict(HOLY_R, appName="Sonarr", version="4.0.99.0")


class HolyArrs(unittest.TestCase):
    def setUp(self):
        self.model = T.Model(config_path=I.CONFIG, need_overlay=False)

    def test_detected_by_name_not_app(self):
        self.assertTrue(T.is_holyarrs(HOLY_R))
        self.assertTrue(T.is_holyarrs({"packageAuthor": "holyarrs"}))
        self.assertTrue(T.is_holyarrs(T.status_ident(HOLY_S)))
        self.assertFalse(T.is_holyarrs({"appName": "Radarr", "instanceName": "Radarr", "packageAuthor": "Team"}))
        self.assertFalse(T.is_holyarrs(None))

    def test_gate_refuses_before_the_untested_list(self):
        self.model.dec["allow_untested_arr_versions"] = ["radarr 5", "radarr 8", "sonarr 4"]
        for st, app in ((HOLY_R, "radarr"), (HOLY_S, "sonarr"), (dict(HOLY_R, appName="Lidarr"), "lidarr")):
            self.assertEqual(T.version_gate(self.model, app, st["version"], st), (T.HOLYARRS_MSG, {}))
        self.assertIsNone(T.version_gate(self.model, "radarr", "5.0.99.0", {"appName": "Radarr"})[0])

    def test_connect_blocks_writes_reads_still_work(self):
        class Fake(T.Client):
            def get(self, p):
                return HOLY_R
        with mock.patch.object(T, "discover", lambda m: {"radarr": ("http://x/api/v3", "k")}), \
                mock.patch.object(T, "Client", Fake), redirect_stdout(io.StringIO()):
            cli = T.connect(self.model)["radarr"][0]
        self.assertEqual(cli.write_block, T.HOLYARRS_MSG)
        self.assertEqual(cli.get("/system/status"), HOLY_R)                     # reads keep working
        real = _testenv.offline_client("http://127.0.0.1:9/api/v3", "k", "radarr", "radarr", False)
        real.write_block = cli.write_block
        for m, call in (("PUT", lambda: real.put("/customformat/1", {})),
                        ("POST", lambda: real.post("/qualityprofile", {})),
                        ("DELETE", lambda: real.delete("/customformat/1"))):
            with self.assertRaisesRegex(T.Abort, f"BLOCKED: {m}.*HolyArrs"):
                call()

    def test_other_arr_read_warns(self):
        class C:
            def get(self, p):
                if p == "/system/status":
                    return dict(HOLY_R, appName="Lidarr", version="2.0.99.0")
                raise OSError("not served")
        r = T.other_arr_read("lidarr", "lidarr", "http://x/api/v3", "k", make_client=lambda *a: C())
        self.assertIn("holyarrs", [f["check"] for f in r["findings"]])
        self.assertEqual(r["version"], "2.0.99.0")


class FakeLidarr:
    """GETs only; a write would fail the test"""

    def __init__(self, fail=()):
        self.paths, self.fail, self.write_block = [], set(fail), None

    def get(self, p):
        self.paths.append(p)
        if any(p.startswith(f) for f in self.fail):
            raise OSError("down")
        if p == "/artist":
            return [{"qualityProfileId": 1, "metadataProfileId": 1}] * 3 + [{"qualityProfileId": 2,
                                                                              "metadataProfileId": 1}]
        if p == "/qualityprofile":
            return [{"id": 1, "name": "Lossless", "upgradeAllowed": True, "cutoff": 1005,
                     "items": [{"id": 1005, "name": "Lossless", "allowed": True,
                                "items": [{"quality": {"id": 6, "name": "FLAC"}, "allowed": True}]},
                               {"quality": {"id": 2, "name": "MP3-320"}, "allowed": False}]},
                    {"id": 2, "name": "Any", "upgradeAllowed": False, "cutoff": 2,
                     "items": [{"quality": {"id": 2, "name": "MP3-320"}, "allowed": True}]},
                    {"id": 3, "name": "Unused", "upgradeAllowed": False, "cutoff": 2, "items": []}]
        if p == "/qualitydefinition":
            return [{"title": "FLAC", "minSize": 0, "maxSize": 1400}]
        if p.startswith("/wanted/missing"):
            return {"totalRecords": 42, "records": [{}]}
        if p.startswith("/wanted/cutoff"):
            return {"totalRecords": 7, "records": [{}]}
        if p == "/metadataprofile":
            return [{"id": 1, "name": "Standard"}]
        raise AssertionError(p)

    def put(self, *a):
        raise AssertionError("lidarr-report wrote")

    post = delete = put


class LidarrReport(unittest.TestCase):
    def test_one(self):
        cli = FakeLidarr()
        r = T.lidarr_report_one(cli)
        self.assertEqual(r["artists"], 4)
        p = {x["name"]: x for x in r["profiles"]}
        self.assertEqual((p["Lossless"]["cutoff"], p["Lossless"]["artists"], p["Lossless"]["allowed"]),
                         ("Lossless", 3, ["Lossless"]))
        self.assertEqual((p["Any"]["cutoff"], p["Any"]["upgrade_allowed"]), ("MP3-320", False))
        self.assertEqual(r["wanted"], {"missing": 42, "cutoff": 7})
        self.assertIn("pageSize=1", [x for x in cli.paths if x.startswith("/wanted/missing")][0])
        self.assertEqual(r["sizes"], [{"quality": "FLAC", "minSize": 0, "maxSize": 1400}])
        self.assertEqual(r["metadata_profiles"], [{"id": 1, "name": "Standard", "artists": 4}])
        self.assertIn("quality profile 'Unused' has no artists", r["notes"])
        self.assertNotIn("/config/naming", cli.paths)                            # Apps has it already (fleet)
        self.assertEqual(r["flags"], [])                                         # FLAC capped, nothing mixed

    def test_flags_uncapped_lossless_mixed_and_unknown(self):
        class Live(FakeLidarr):
            def get(self, p):
                if p == "/qualityprofile":
                    return [{"id": 1, "name": "High Quality", "upgradeAllowed": True, "cutoff": 1005,
                             "items": [{"id": 1005, "name": "Lossless", "allowed": True,
                                        "items": [{"quality": {"id": 6, "name": "FLAC"}, "allowed": True},
                                                  {"quality": {"id": 7, "name": "ALAC"}, "allowed": True}]},
                                       {"id": 1004, "name": "High Quality Lossy", "allowed": True,
                                        "items": [{"quality": {"id": 2, "name": "MP3-320"}, "allowed": True}]},
                                       {"quality": {"id": 0, "name": "Unknown"}, "allowed": True}]}]
                if p == "/qualitydefinition":
                    return [{"title": "FLAC", "minSize": 0, "maxSize": None},
                            {"title": "FLAC 24bit", "minSize": 0, "maxSize": None},
                            {"title": "MP3-320", "minSize": 0, "maxSize": None},          # lossy: not flagged
                            {"title": "ALAC", "minSize": 0, "maxSize": 1400}]
                return super().get(p)
        f = T.lidarr_report_one(Live())["flags"]
        self.assertEqual(sum("has no size cap" in x for x in f), 2, f)
        self.assertTrue(any(x.startswith("FLAC 24bit has no size cap") for x in f))
        self.assertTrue(any("'High Quality' allows lossy MP3-320 next to lossless" in x for x in f), f)
        self.assertTrue(any("'High Quality' allows Unknown" in x for x in f), f)
        import service as S
        h = S.render_lidarr_report({"at": "x", "instances": {"lidarr": {"flags": f, "version": "3.1.6"}}})
        self.assertIn("<p class=warn>FLAC has no size cap", h)

    def test_cmd_writes_report_and_a_missing_count_is_a_note(self):
        import tempfile, shutil, json
        tmp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, tmp, True)
        m = T.Model(config_path=I.CONFIG, need_overlay=False)
        m.state_dir = tmp
        cli = FakeLidarr(fail=("/wanted/cutoff",))
        out = io.StringIO()
        with mock.patch.object(T, "connect_lidarr", lambda model, only=None, missed=None, every=False: {"lidarr": (cli, "lidarr",
                                                                                                      "2.9.6")}), \
                mock.patch.object(T, "state_path", lambda model, *p: os.path.join(tmp, *p)), redirect_stdout(out):
            self.assertEqual(T.cmd_lidarr_report(m, type("A", (), {"only": None})()), 0)
        self.assertIn("LIDARR REPORT: 1 Lidarr read", out.getvalue())
        self.assertEqual(cli.write_block, "lidarr-report only reads")
        with open(os.path.join(tmp, T.LIDARR_REPORT)) as fh:
            rep = json.load(fh)
        self.assertEqual(rep["instances"]["lidarr"]["wanted"], {"missing": 42, "cutoff": None})
        self.assertTrue(any("wanted/cutoff not read" in x for x in rep["instances"]["lidarr"]["notes"]))

    def test_job_and_page(self):
        import service as S
        self.assertIn("lidarr-report", S.RUN_NOW)
        self.assertIs(S.DEFAULTS["jobs"]["lidarr-report"]["enabled"], False)
        self.assertEqual(S.JOB_ARGS["lidarr-report"], ["lidarr-report"])
        rep = {"at": "2026-12-09T07:50:00", "not_read": ["<b>x</b>"],
               "instances": {"lidarr": dict(T.lidarr_report_one(FakeLidarr()), version="2.9.6")}}
        h = S.render_lidarr_report(rep, {"enabled": True})
        self.assertIn("Lossless", h)
        self.assertIn("42 missing", h)
        self.assertIn("&lt;b&gt;x&lt;/b&gt;", h)
        self.assertNotIn("<b>x", h)
        self.assertTrue(S.turn_on_ok("lidarr-report"))
        self.assertIn("No Lidarr report yet", S.render_lidarr_report(None, {"enabled": False}))
        # 1.3.0 (F11-4): with an address for each app no Lidarr is ever found: said, with no job to turn on
        for r in (None, {"at": "2026-12-09T07:50:00", "instances": {}}):
            h = S.render_lidarr_page(r, {"enabled": False}, True)
            self.assertIn("read on this setup", h)
            self.assertNotIn("No Lidarr report yet", h)
        self.assertIn("Lossless", S.render_lidarr_page(rep, {"enabled": True}, True))
        self.assertIn("No Lidarr report yet", S.render_lidarr_page(None, {"enabled": False}))


class LidarrFlacProbe(unittest.TestCase):
    """integrity-scan probes every Lidarr .flac with -count_packets; other files keep count_packets_every"""

    def test_flac_counts_packets(self):
        import tempfile, shutil, subprocess, json
        tmp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, tmp, True)
        names = ("a.flac", "b.mp3", "c.FLAC", "d.flac")
        for nm in names:
            with open(os.path.join(tmp, nm), "wb") as fh:
                fh.write(b"x" * 10)
        calls = []

        def run(args, **kw):
            calls.append(args)
            return subprocess.CompletedProcess(args, 0, json.dumps({"format": {"duration": "200"}, "streams": [
                {"codec_type": "audio", "nb_read_packets": "0" if args[-1].endswith("c.FLAC") else "900"}]}), "")
        per = {"lidarr": {"app": "lidarr", "files": [({"id": i, "title": "Artist"}, {"id": i, "path": f"/music/{nm}"})
                                                     for i, nm in enumerate(names[:3])]},
               "radarr": {"app": "radarr", "files": [({"id": 9, "title": "M"}, {"id": 9, "path": "/music/d.flac"})]}}
        conf = dict(T.INTEGRITY_DEFAULTS, count_packets_every=0)
        rep, cache = T.integrity_scan(per, {"/music": tmp}, {}, "ffprobe", conf, run)
        cp = {a[-1].rsplit("/", 1)[-1]: "-count_packets" in a for a in calls}
        self.assertEqual(cp, {"a.flac": True, "b.mp3": False, "c.FLAC": True, "d.flac": False})   # d: Radarr
        self.assertEqual([f["path"].rsplit("/", 1)[-1] for f in rep["failures"]], ["c.FLAC"])
        self.assertEqual(rep["failures"][0]["kind"], "decode_errors")


class FakeQbCats:
    def __init__(self, cats=None, save="/data/torrents", fail=False):
        self.cats, self.save, self.fail = cats or {}, save, fail

    def get(self, path):
        assert path == "torrents/categories"
        if self.fail:
            raise T.QbitError("down")
        return self.cats

    def preferences(self):
        return {"save_path": self.save} if self.save else {}


class CategoryMove(unittest.TestCase):
    """queue_clean.change_category: off by default, and even on, never for a torrent whose files could move"""

    def block(self, t, qb=None, shared="", ok=True):
        snap = {"ok": ok, "torrents": {}, "clients": {"qbit": qb or FakeQbCats()}}
        with mock.patch.object(T, "shared_payload_reason", lambda tt, s: shared):
            return T.category_move_block(t, snap, "radarr-imported")

    def test_off_by_default(self):
        self.assertIs(T.QUEUE_CLEAN_DEFAULTS["change_category"], False)

    def test_manual_tmm_moves_nothing(self):
        self.assertEqual(self.block({"auto_tmm": False, "save_path": "/data/torrents/radarr"}), "")

    def test_auto_tmm_only_when_the_save_path_stays(self):
        t = {"auto_tmm": True, "save_path": "/data/torrents/radarr-imported/"}
        self.assertEqual(self.block(t), "")                                      # <default>/<category>
        qb = FakeQbCats({"radarr-imported": {"name": "radarr-imported", "savePath": "/data/done"}})
        self.assertIn("its files would move", self.block(t, qb))
        self.assertEqual(self.block(dict(t, save_path="/data/done"), qb), "")
        self.assertIn("can't be read", self.block(t, FakeQbCats(fail=True)))
        self.assertIn("default save path", self.block(t, FakeQbCats(save="")))

    def test_fails_closed(self):
        self.assertIn("cross-seeded", self.block({"auto_tmm": False}, shared="cross-seeded: x uses the same files"))
        self.assertIn("unknown", self.block({"save_path": "/x"}))                 # auto_tmm not in the answer
        self.assertIn("couldn't be read", self.block({"auto_tmm": False}, ok=False))
        self.assertIn("isn't in the client", self.block(None))
        self.assertIn("not a qBittorrent", self.block({"auto_tmm": False, "client_kind": "deluge"}))


class LeavingSoonSnippet(unittest.TestCase):
    def test_dimmed_page_shows_the_example_block_with_delete_off(self):
        import json, service as S
        snip = S.setup_snippet("leaving_soon")
        self.assertIn("int-leaving_soon", snip)
        self.assertIn("Config file details", snip)
        pre = snip.split("<pre>", 1)[1].split("</pre>", 1)[0].replace("&quot;", '"')
        blk = json.loads("{" + pre + "}")["leaving_soon"]
        self.assertIs(blk["enabled"], False)
        self.assertEqual(blk["delete"], {"enabled": False})
        self.assertFalse(any(k.startswith("_") for k in blk))
        page = S.render_leaving_soon({"enabled": False, "job": {}})
        # the off page lists the real steps instead, with only the one key folded (P20, 3.1 / 5.F9)
        self.assertIn("Leaving Soon is off", page)
        self.assertNotIn("Config file details", page)


if __name__ == "__main__":
    unittest.main()
