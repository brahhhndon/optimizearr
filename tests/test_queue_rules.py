"""Queue-clean rules (no new write: the usual queue removal): metadata_stuck,
low_availability, the deleted alias, queue_clean.ignore by tracker / category / tag, strikes per category, the pinned
malware pattern list, and sweep.quiet_hours. Offline. Run: python3 -m unittest discover -s tests -v"""
import json, os, shutil, sys, tempfile, time, unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.dirname(HERE))
import _testenv  # noqa: E402,F401  each test starts clean (tests/_testenv.py)
import arrtool as T  # noqa: E402
import test_features as F  # noqa: E402
import test_integration as I  # noqa: E402
import test_qbit_queue as P2  # noqa: E402
import test_adversarial as RV  # noqa: E402


class Rules(RV.Base):
    def setUp(self):
        super().setUp()
        self.model.c["qbit"] = {"url": "http://qb:8080"}

    def cfg(self, **qc):
        self.model.c["queue_clean"] = qc
        return T.queue_clean_settings(self.model)

    def run_qc(self, torrents, cfg, strikes=None, at=None, files=None):
        snap = T.qbit_snapshot(self.model, {"radarr": (self.radarr, "radarr", "6.4.4")}, P2.FakeQb(torrents, files=files))
        st = strikes if strikes is not None else {}
        rows = T.queue_clean(self.model, "radarr", self.radarr, "radarr", cfg, st, at or time.time(), {"snap": snap})
        return {r["queue_id"]: r for r in rows}, st

    def test_metadata_stuck_only_when_on(self):
        self.radarr.queue = [F.qrec(1, "M.1.1080p.x264-G", downloadId="H1")]
        ts = [P2.torrent("h1", state="metaDL", has_metadata=False, progress=0)]
        rows, _ = self.run_qc(ts, self.cfg())
        self.assertEqual(rows[1]["category"], "stalled")                     # off: as before
        cfg = self.cfg(categories={"metadata_stuck": True}, strikes=1, min_hours=0, metadata_stuck_hours=6)
        rows, st = self.run_qc(ts, cfg)
        self.assertEqual(rows[1]["category"], "metadata_stuck")
        self.assertFalse(rows[1]["act"])                                      # not 6 hours yet
        self.assertIn("/6 h", rows[1]["waiting"])
        for k in range(1, 8):                                    # a look each hour: a gap with no look counts for nothing
            rows, _ = self.run_qc(ts, cfg, st, time.time() + k * 3600)
        self.assertTrue(rows[1]["act"])
        self.assertEqual(T.QUEUE_CATEGORIES["metadata_stuck"][:3], (True, True, True))

    def test_low_availability_reported_then_removed_when_on(self):
        self.radarr.queue = [F.qrec(1, "M.1.1080p.x264-G", downloadId="H1")]
        ts = [P2.torrent("h1", state="downloading", availability=0.4)]
        rows, _ = self.run_qc(ts, self.cfg())
        self.assertEqual(rows[1]["category"], "low_availability")              # reported first
        self.assertFalse(rows[1]["act"])
        cfg = self.cfg(categories={"low_availability": True}, strikes=2, min_hours=0, low_availability_hours=24)
        st = {}
        self.run_qc(ts, cfg, st)
        for k in range(1, 26):
            rows, _ = self.run_qc(ts, cfg, st, time.time() + k * 3600)
        self.assertTrue(rows[1]["act"])
        rows, _ = self.run_qc([P2.torrent("h1", state="downloading", availability=1.0)], self.cfg())
        self.assertEqual(rows, {})
        rows, _ = self.run_qc([P2.torrent("h1", state="pausedDL", availability=0.2)], self.cfg())
        self.assertEqual(rows, {})                                             # paused: left alone

    def test_nearly_a_full_copy_is_not_logged_as_one(self):
        """opt-1028: the log said "availability 1.00: no peer has a full copy". The number is rounded down; what counts
        as stuck stays the same (anything below 1)"""
        self.radarr.queue = [F.qrec(1, "M.1.1080p.x264-G", downloadId="H1")]
        for v in (0.995, 0.999999):
            rows, _ = self.run_qc([P2.torrent("h1", state="downloading", availability=v)], self.cfg())
            self.assertEqual(rows[1]["category"], "low_availability", v)
            self.assertIn("availability 0.99: no peer has a full copy", str(rows[1]), v)
            self.assertNotIn("availability 1.00", str(rows[1]), v)
        rows, _ = self.run_qc([P2.torrent("h1", state="downloading", availability=1.0)], self.cfg())
        self.assertEqual(rows, {})

    def test_ignore_lists(self):
        self.radarr.queue = [F.blocked(i, "Caution: Found executable file with extension: '.exe'", downloadId=f"H{i}")
                             for i in (1, 2, 3, 4)]
        ts = [P2.torrent("h1", tracker="https://tracker.private.example:443/announce"),
              P2.torrent("h2", category="manual"), P2.torrent("h3", tags="keep, other"), P2.torrent("h4")]
        cfg = self.cfg(ignore={"trackers": ["private.example"], "categories": ["Manual"], "tags": ["keep"]})
        rows, _ = self.run_qc(ts, cfg)
        self.assertIn("tracker tracker.private.example", rows[1]["held"])
        self.assertIn("category manual", rows[2]["held"])
        self.assertIn("tag keep", rows[3]["held"])
        self.assertFalse(any(rows[i]["act"] for i in (1, 2, 3)))
        self.assertTrue(rows[4]["act"])
        for bad in ({"trackers": "x"}, {"hosts": []}, {"tags": [""]}, []):
            with self.assertRaises(T.Abort):
                self.cfg(ignore=bad)

    def test_strikes_per_category(self):
        cfg = self.cfg(strikes={"default": 3, "stalled": 5})
        self.assertEqual((cfg["strikes"], T.queue_strikes(cfg, "stalled"), T.queue_strikes(cfg, "slow")), (3, 5, 3))
        self.radarr.queue = [P2.QueueClassify.stalled(self, 1)]
        cfg = self.cfg(strikes={"stalled": 2}, min_hours=0)
        st = {}
        rows, _ = self.run_qc([P2.torrent("h1", state="stalledDL")], cfg, st)
        self.assertEqual(rows[1]["waiting"], "strike 1/2, 0/0 h")
        rows, _ = self.run_qc([P2.torrent("h1", state="stalledDL")], cfg, st)
        self.assertTrue(rows[1]["act"])
        for bad in ({"stale": 2}, {"stalled": -1}, {"stalled": True}):
            with self.assertRaises(T.Abort):
                self.cfg(strikes=bad)
        self.assertEqual(self.cfg(strikes=4)["strikes"], 4)                    # a number still works

    def test_deleted_is_orphan(self):
        cfg = self.cfg(categories={"deleted": True})
        self.assertTrue(cfg["categories"]["orphan"])
        self.assertNotIn("deleted", cfg["categories"])
        self.assertIn("unmonitored", cfg["categories"])                        # unmonitored: already a category
        self.assertFalse(self.cfg()["categories"]["unmonitored"])


class Malware(unittest.TestCase):
    def setUp(self):
        self.m = T.Model(config_path=I.CONFIG, need_overlay=False)

    def test_pinned_list_is_local_and_loaded(self):
        p = os.path.join(os.path.dirname(HERE), "data", T.MALWARE_PATTERNS_FILE)
        with open(p) as fh:
            d = json.load(fh)
        self.assertEqual(d["_pinned"], "2026-12-08")
        self.assertIn("Never fetched", d["_source"])
        pats = T.malware_patterns()
        self.assertIn("*.lnk", pats)
        self.assertIn("*.zipx", pats)
        self.assertEqual(T.content_rules(self.m)["malware_globs"], pats)
        self.assertEqual(T.queue_clean_settings(self.m)["malware_globs"], pats)
        src = _testenv.arrtool_source()
        fn = src.split("def malware_patterns", 1)[1].split("\ndef ", 1)[0]
        self.assertNotIn("urlopen", fn)

    def test_patterns_classify(self):
        g = T.malware_patterns()
        self.assertEqual(T.malware_pattern_hit("Movie/Movie.2020.mkv.lnk", g), "*.lnk")
        self.assertEqual(T.malware_pattern_hit("Movie/archive.ZIPX", g), "*.zipx")
        self.assertEqual(T.malware_pattern_hit("Movie/Movie.2020.mkv", g), "")
        self.assertEqual(T.malware_pattern_hit("Disc/BDMV/JAR/00000/menu.jar", g), "")      # Blu-ray menus
        rules = T.content_rules(self.m)
        v = T.classify_files([{"name": "M/M.mkv", "size": 8e9}, {"name": "M/extras.arj", "size": 1e6}], rules)
        self.assertEqual(v[0], "malware")
        cfg = T.queue_clean_settings(self.m)
        r = F.blocked(1, "File is not a video")
        r["statusMessages"] = [{"title": "Movie.2020.mkv.scr", "messages": ["File is not a video"]}]
        self.assertEqual(T.classify_download(self.m, "radarr", [r], cfg)[0], "malware")
        r = F.blocked(2, "Unknown file")
        r["statusMessages"] = [{"title": "setup_codec.arj", "messages": ["Unknown file"]}]
        cat, detail = T.classify_download(self.m, "radarr", [r], cfg)
        self.assertEqual(cat, "malware")
        self.assertIn("malware-patterns.json", detail)


class QuietHours(unittest.TestCase):
    def test_sweep_waits_in_quiet_hours(self):
        m = T.Model(config_path=I.CONFIG, need_overlay=False)
        orig = T.in_quiet_hours
        T.in_quiet_hours = lambda spec, when=None: True
        try:
            self.assertIn("quiet hours", T.sweep_guards(m, {}, {"quiet_hours": "23:00-07:00"}))
        finally:
            T.in_quiet_hours = orig

    def test_a_typo_is_a_config_error(self):
        with open(I.CONFIG) as fh:
            cfg = json.load(fh)
        tmp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, tmp, True)
        for bad in ("23-07", "25:00-07:00", "late"):
            cfg.setdefault("sweep", {})["quiet_hours"] = bad
            p = os.path.join(tmp, "c.json")
            I.wjson(p, cfg)
            with self.assertRaises(T.Abort, msg=bad):
                T.Model(config_path=p, need_overlay=False)
        for ok in ("23:00-07:00", "9:30-17:00", ""):
            cfg["sweep"]["quiet_hours"] = ok
            I.wjson(p, cfg)
            T.Model(config_path=p, need_overlay=False)


class Examples(unittest.TestCase):
    def test_examples_load(self):
        root = os.path.dirname(HERE)
        with open(os.path.join(root, "config", "instances.example.json")) as fh:
            base = json.load(fh)
        with open(os.path.join(root, "config", "examples", "clients-and-files.json")) as fh:
            ex = json.load(fh)
        base["qbit"] = {"url": "http://qbittorrent:8080"}
        for k in ("qbit_writes", "quarantine", "integrity_scan"):
            base[k] = ex[k]
        base["sweep"]["quiet_hours"] = ex["sweep"]["quiet_hours"]
        d = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, d, True)
        p = os.path.join(d, "c.json")
        I.wjson(p, base)
        m = T.Model(config_path=p, need_overlay=False)
        cfg = T.queue_clean_settings(m)
        self.assertFalse(cfg["categories"]["metadata_stuck"] or cfg["categories"]["low_availability"])
        self.assertFalse(T.qbit_writes_conf(m)["enabled"])
        self.assertFalse(T.quarantine_conf(m)["enabled"])
        self.assertEqual(T.integrity_conf(m)["files_per_run"], 200)


if __name__ == "__main__":
    unittest.main()
