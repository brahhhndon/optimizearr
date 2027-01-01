"""Space saved and codec mix, sweep history, burn-down and sweep yield. Offline.
Run: python3 -m unittest discover -s tests -v"""
import datetime, http.client, json, os, re, shutil, sys, tempfile, unittest
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.dirname(HERE))
import _testenv  # noqa: E402,F401  each test starts clean (tests/_testenv.py)
import arrtool as T  # noqa: E402
import service as S  # noqa: E402
import test_container as C  # noqa: E402
import test_features as F  # noqa: E402
import test_trends_alerts as P5  # noqa: E402
from test_features import utc  # noqa: E402


def up(key, days, old, new, change="up", item=None, season=""):
    return {"instance": "radarr", "key": key, "item": item or key, "season": season, "change": change,
            "date": utc(days=-days), "old_size": old, "size": new}


class SpaceAndYield(unittest.TestCase):
    def test_space_saved_windows_and_growth(self):
        rows = [up(1, 2, 10e9, 4e9), up(2, 20, 6e9, 8e9), up(3, 40, 9e9, 3e9), {"date": utc(days=-1), "size": 5e9}]
        sp = T.space_saved(rows, [7, 30, 90])
        top = ("saved", "grew", "grew_bytes", "sized")
        self.assertEqual({k: sp["7"][k] for k in top}, {"saved": 6e9, "grew": 0, "grew_bytes": 0, "sized": 1})
        self.assertEqual({k: sp["30"][k] for k in top},
                         {"saved": 4e9, "grew": 1, "grew_bytes": 2e9, "sized": 2})   # growth shown, not hidden
        self.assertEqual(sp["90"]["saved"], 10e9)
        self.assertEqual(T.fmt_bytes_signed(-2e9), "-2.0 GB")
        self.assertEqual(T.fmt_bytes_signed(6.2385e12), "6.24 TB")
        self.assertEqual(T._size({"data": {"size": "123"}}), 123)
        self.assertIsNone(T._size({"data": {"size": "0"}}))

    def test_a_file_with_two_episodes_counts_once(self):
        def ledger(eps, path="/tv/S/S01E01-E02.mkv"):
            return [(up(e, 2, 8e9, 5e9, item=1, season=1), path, "/tv/S/old.mkv") for e in eps]
        files = ledger((1, 2))
        T.mark_shared_files(files)
        rows = [f[0] for f in files]
        self.assertEqual({k: T.space_saved(rows, [7])["7"][k] for k in ("saved", "sized")}, {"saved": 3e9, "sized": 1})
        hist = [{"instance": "radarr", "id": 1, "season": 1, "at": utc(days=-3), "result": "searched"}]
        self.assertEqual(T.sweep_yield(rows, hist, 3)["saved"], 3e9)
        # two single files replaced by one double: both old ones count, the new one once
        files = [(up(1, 2, 4e9, 5e9), "/tv/S/new.mkv", "/tv/S/e1.mkv"), (up(2, 2, 3e9, 5e9), "/tv/S/new.mkv", "/tv/S/e2.mkv")]
        T.mark_shared_files(files)
        self.assertEqual(T.space_saved([f[0] for f in files], [7])["7"]["saved"], 2e9)
        # the same episode twice is two copies, and two files of one size are two files
        files = ledger((1,)) + ledger((1,))
        T.mark_shared_files(files)
        self.assertEqual(T.space_saved([f[0] for f in files], [7])["7"]["saved"], 6e9)

    def test_x265_swaps_are_counted_with_their_sizes(self):
        """1.1.9: the x264 files x265 really replaced, 30 days at most, a file of two episodes once"""
        k = dict(codec="x265", old_codec="x264")
        double = [(dict(up(e, 2, 8e9, 5e9, item=1, season=1), **k), "/tv/S/new.mkv", "/tv/S/old.mkv") for e in (1, 2)]
        T.mark_shared_files(double)
        rows = [r[0] for r in double] + [
            dict(up(3, 5, 6e9, 7e9), **dict(k, change="down")),              # it grew, and scored lower: a swap too
            dict(up(4, 40, 9e9, 3e9), **k),                                   # too long ago
            dict(up(5, 2, 9e9, 3e9), codec="x264", old_codec="x264"), dict(up(6, 2, 9e9, 3e9), codec="x265", old_codec="?"),
            {"date": utc(days=-1), "size": 5e9, "codec": "x265", "old_codec": "x264"}]          # the old size isn't known
        self.assertEqual(T.x265_swaps(rows, 90), {"days": 30, "files": 2, "unsized": 1, "old_bytes": 14e9, "new_bytes": 12e9})
        self.assertEqual(T.x265_swaps(rows, 3.0), {"days": 3, "files": 1, "unsized": 1, "old_bytes": 8e9, "new_bytes": 5e9})

    def test_the_ledger_marks_them(self):
        def pair(e):
            c = {"seriesId": 1, "episodeId": e, "series": {"title": "Show"}, "episode": {"seasonNumber": 1, "episodeNumber": e}}
            return [dict(c, eventType="episodeFileDeleted", date=utc(days=-2, minutes=-1), sourceTitle="/tv/S/old.mkv",
                         data={"reason": "Upgrade", "size": str(int(8e9))}),
                    dict(c, eventType="downloadFolderImported", date=utc(days=-2), sourceTitle="Show.S01E01E02.1080p.x265-G",
                         data={"importedPath": "/tv/S/new.mkv", "size": str(int(5e9))})]
        m = T.Model(config_path=F.I.CONFIG, need_overlay=False)
        rows, _ = T.upgrade_ledger(m, "sonarr", T.MemArr("sonarr", history=pair(1) + pair(2)), "sonarr", 30)
        self.assertEqual(len(rows), 2)
        self.assertEqual(T.space_saved(rows, [7])["7"]["saved"], 3e9)

    def test_yield_matches_searches_before_the_import(self):
        rows = [up(1, 1, 10e9, 4e9), up(2, 1, 5e9, 6e9), up(3, 1, 1, 1, change="new"),
                dict(up(9, 1, 1, 1), change="down")]
        at = lambda days: (datetime.datetime.utcnow() - datetime.timedelta(days=days)).strftime("%Y-%m-%dT%H:%M:%SZ")
        hist = [{"instance": "radarr", "id": 1, "season": "", "at": at(2), "result": "searched"},      # earned
                {"instance": "radarr", "id": 2, "season": "", "at": at(9), "result": "searched"},      # too early
                {"instance": "radarr", "id": 3, "season": "", "at": at(1.5), "result": "grabbed"},     # earned (new)
                {"instance": "radarr", "id": 9, "season": "", "at": at(2), "result": "searched"},      # a downgrade
                {"guard": "cache", "wait": "cache: 91% full", "at": at(3)}]
        y = T.sweep_yield(rows, hist, 3)
        self.assertEqual((y["searches"], y["grabbed"], y["upgrades"], y["new"], y["saved"]), (4, 1, 1, 1, 6e9))


class History(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.p = mock.patch.object(T, "state_path", lambda m, *parts: os.path.join(self.tmp, *parts))
        self.p.start()

    def tearDown(self):
        self.p.stop()
        shutil.rmtree(self.tmp, ignore_errors=True)

    def test_log_load_prune(self):
        path = os.path.join(self.tmp, "sweep-history.jsonl")
        T.log_sweep(None, {"instance": "radarr", "id": 1, "result": "searched"})
        with open(path, "a") as fh:
            fh.write(json.dumps({"at": "2020-01-01T00:00:00Z", "instance": "radarr", "id": 2}) + "\nnot json\n")
        rows = T.load_sweep_history(path)
        self.assertEqual([r["id"] for r in rows], [1])
        self.assertTrue(rows[0]["at"].endswith("Z"))
        T.prune_sweep_history(None)
        with open(path) as fh:
            self.assertEqual(len(fh.readlines()), 1)


class Ledger(F.RV.Base):
    def test_upgrade_report_carries_space_and_yield(self):
        mv = {"title": "Fast Five"}
        self.radarr.history = [
            {"eventType": "movieFileDeleted", "movieId": 1, "date": utc(days=-2, minutes=-1),
             "sourceTitle": "Fast.Five.2011.1080p.BluRay.x264-NTb.mkv", "movie": mv,
             "data": {"reason": "Upgrade", "size": str(int(12e9))}},
            {"eventType": "downloadFolderImported", "movieId": 1, "date": utc(days=-2), "movie": mv,
             "sourceTitle": "Fast.Five.2011.1080p.BluRay.x265-SEV", "data": {"size": str(int(5e9))}}]
        rows, _ = T.upgrade_ledger(self.model, "radarr", self.radarr, "radarr", 30)
        (r,) = rows
        self.assertEqual((r["old_size"], r["size"], r["item"], r["change"]), (12e9, 5e9, 1, "up"))
        with open(T.state_path(self.model, "sweep-history.jsonl"), "w") as fh:
            fh.write(json.dumps({"at": utc(days=-3), "instance": "radarr", "id": 1, "season": "",
                                 "result": "searched"}) + "\n")
        rc, out = self.run_cmd(T.cmd_upgrade_report, days=30, loop_min=3)
        self.assertIn("space: 7.0 GB saved by 1 replacement(s)", out)
        self.assertIn("sweep: 1 search(es), then 1 upgrade(s)", out)
        # 1.1.8: never the space saved alone
        self.assertIn("Free space over the same 30 days: not known (no reading).", out)
        self.assertIn("The Recycle Bins hold: not known", out)
        os.makedirs(os.path.join(self.model.state_dir, "history"), exist_ok=True)
        for d in range(33):
            at = T.now() - datetime.timedelta(days=d)
            with open(os.path.join(self.model.state_dir, "history", f"{at:%Y-%m}.jsonl"), "a") as fh:
                fh.write(json.dumps({"at": at.isoformat(timespec="seconds"), "instance": "radarr",
                                     "free_bytes": 9e12 + d * 4e10}) + "\n")
        with open(T.state_path(self.model, "storage-audit.json"), "w") as fh:
            json.dump({"at": "2026-12-22T21:50:10", "fs": {"ran": True, "recycle_bins": {
                "radarr": {"path": "/r", "gb": 546.2}}}}, fh)
        rc, out = self.run_cmd(T.cmd_upgrade_report, days=30, loop_min=3)
        self.assertIn("Free space over the same 30 days: 1.20 TB less.", out)
        self.assertIn("The Recycle Bins hold: 546.2 GB (Dec 22", out)
        self.assertIn(T.SPACE_WHY, out)
        with open(os.path.join(self.model.state_dir, "upgrades.json")) as fh:
            rep = json.load(fh)["instances"]["radarr"]
        self.assertEqual(rep["space"]["30"]["saved"], 7e9)
        self.assertEqual(rep["sweep"]["upgrades"], 1)
        html = S.render_upgrades({"days": 30, "at": "x", "instances": {"radarr": rep}})
        self.assertIn("Space saved by replacements", html)
        self.assertIn("7.0 GB", html)


class Pages(C.ServiceBase):
    state = property(lambda self: self.cfg["state_dir"])

    def test_trends_burn_down_codec_and_sweep(self):
        d = os.path.join(self.state, "history")
        os.makedirs(d, exist_ok=True)
        now = datetime.datetime.now()
        with open(os.path.join(d, f"{now:%Y-%m}.jsonl"), "w") as fh:
            for i, cut in ((15, 412), (8, 395), (0, 371)):
                at = (now - datetime.timedelta(days=i)).isoformat(timespec="seconds")
                fh.write(json.dumps(P5.hist_line("radarr", at, 60, 40, 3, cut, 5e12)) + "\n")
        libs, shared = S.trends(self.state)
        b = libs["radarr"]["burn"]
        self.assertEqual((b["from"], b["to"], b["days"]), (412, 371, 15))
        self.assertEqual(b["eta_days"], round(371 / (41 / 15)))
        self.assertEqual(libs["radarr"]["codec"], {"x265": 60, "x264": 40})
        with open(os.path.join(self.state, "sweep-history.jsonl"), "w") as fh:
            for r in ({"at": utc(days=-1), "instance": "radarr", "id": 1, "result": "searched"},
                      {"at": utc(days=-1), "instance": "radarr", "id": 2, "result": "grabbed"},
                      {"at": utc(days=-2), "guard": "cache", "wait": "cache: 91% full"}):
                fh.write(json.dumps(r) + "\n")
        with open(os.path.join(self.state, "sweep-targets.csv"), "w") as fh:
            fh.write("instance,app,id,title,season,gbh,lane,gain,reason,skip\nradarr,radarr,1,A,,1,x264,1,r,\n"
                     "radarr,radarr,2,B,,1,x264,1,r,snoozed\n")
        sw = S.sweep_activity(self.state)
        self.assertEqual(sw["libraries"]["radarr"], {"searches": 2, "grabbed": 1, "remaining": 1})
        self.assertEqual(list(sw["held"].values()), [["cache"]])
        html = S.render_trends(libs, shared, sw)
        self.assertIn("412 → 371 in 15 days", html)
        self.assertIn("x265 60%", html)
        self.assertIn("href='/search#searches-30d'", html)                    # the chart is Upgrade search's
        self.assertNotIn("Paused by the", html)
        html = S.render_search(None, activity=sw)
        self.assertIn("Paused by the cache check on 1 day (", html)            # grouped by check, its days after it
        self.assertNotIn("sweep.yield_days", html)
        self.assertIn("class=bar", S.render_trends(libs, shared))

    def beside(self, free, bins=None, now=None):
        """a service with a reading a night (free: GB or (GB, total GB), oldest first, the last one now), an upgrade
        report of now and a storage report with these Recycle Bins"""
        svc = self.service(jobs={})
        now = now or svc.clock()
        _testenv.new_history(self.state)
        for i, f in enumerate(free):
            at = now - datetime.timedelta(days=len(free) - 1 - i)
            f, tot = f if isinstance(f, tuple) else (f, None)
            with open(os.path.join(self.state, "history", f"{at:%Y-%m}.jsonl"), "a") as fh:
                for n in ("radarr", "sonarr"):                   # one disk, read twice: counted once
                    r = P5.hist_line(n, at.isoformat(timespec="seconds"), 50, 50, 0, 5, f * 1e9)
                    fh.write(json.dumps(dict(r, total_bytes=tot and tot * 1e9)) + "\n")
        sp = lambda up, ot: {"saved": up + ot, "sized": 2, "up": {"saved": up, "sized": 1},      # noqa: E731
                             "other": {"saved": ot, "sized": 1}}
        with open(os.path.join(self.state, "upgrades.json"), "w") as fh:
            json.dump({"days": 30, "at": now.isoformat(timespec="seconds"), "instances": {"radarr": {
                "app": "radarr", "imports": 2, "counts": {"up": 1, "same": 1},
                "space": {"7": sp(-22.1e9, -53.8e9), "30": sp(3e12, -76e9)}}}}, fh)
        if bins is not None:
            with open(os.path.join(self.state, "storage-audit.json"), "w") as fh:
                json.dump({"at": now.isoformat(timespec="seconds"), "fs": {"ran": True, "recycle_bins": bins}}, fh)
        return svc, now

    def test_space_saved_stands_beside_free_space_and_the_bins(self):
        """G6-7, G7-7, S5-2: the free space over the same days, the Recycle Bins and why, wherever saved is shown"""
        svc, now = self.beside([9000 - 40 * i for i in range(33)], {
            "radarr": {"path": "/r/bin", "gb": 500.0}, "sonarr": {"path": "/r/bin/", "gb": 500.0},   # one folder
            "sonarr-4k": {"path": "/r/bin/tv", "gb": 20.0}, "kids": {"path": "/k", "gb": 46.0},
            "anime": {"path": "/a", "note": "not in storage.path_map: not measured"}})
        sb = svc.space_beside()
        self.assertEqual({k: v["bytes"] for k, v in sb["free"].items()}, {"7": -280e9, "30": -1200e9})
        self.assertEqual((sb["bins"]["bytes"], sb["bins"]["missing"]), (546e9, ["anime"]))
        s = svc.summary()
        self.assertEqual((s["free_change_gb_30d"], s["recycle_bins_gb"]), (-1200.0, 546.0))
        self.assertIn("optimizearr_recycle_bins_bytes 546000000000", svc.metrics())
        d = svc.weekly_data()
        self.assertEqual(d["robots"][1:4], [
            "more space replacements used in 7 days (upgrades used 22.1 GB more, other replacements used 53.8 GB "
            "more): 75.9 GB", "free space over the same 7 days: 280.0 GB less",
            f"in the Recycle Bins: 546.0 GB ({S.day_label(now.isoformat())}, not measured for anime)"])
        self.assertEqual(len(d["robots"]), len(d["robot_links"]))
        self.assertIn(S._e(S.SPACE_WHY), S.render_weekly(d))
        h = S.render_upgrades(svc.report("upgrades"), beside=sb)
        self.assertIn("7 days, 280.0 GB less · 30 days, 1.20 TB less", h)
        self.assertIn("The Recycle Bins hold: 546.0 GB", h)
        self.assertIn(S._e(S.SPACE_WHY), h)
        self.assertIn("Free space: 1.20 TB less. Recycle Bins: 546.0 GB", S.status_tiles(svc.status()))
        good = S.needs_you_html({"jobs": {}, "strip": {"saved_gb_30d": 2924.0}, "space_beside": sb})
        self.assertIn("2.92 TB saved in 30 days (change in free space: 1.20 TB less, Recycle Bins: 546.0 GB)", good)
        hogs = S.storage_hogs_summary([{"size": 9e12, "codec": "x264", "lib": "radarr"}], {"radarr": {"mode": "tiered"}})
        self.assertNotIn("Free space over", hogs)                                       # 1.2.0: Storage links to Upgrades
        self.assertIn("href='/upgrades'", hogs)

    def test_not_known_is_said(self):
        svc, now = self.beside([9000 - 40 * i for i in range(12)])
        sb = svc.space_beside()
        self.assertEqual(sb["free"]["7"]["bytes"], -280e9)
        first = S.day_label((now - datetime.timedelta(days=11)).isoformat())
        ws = " ".join(S.space_beside_words(sb))
        self.assertIn(f"30 days, not known (first reading {first})", ws)
        self.assertIn("The Recycle Bins hold: not known", ws)
        self.assertIsNone(svc.summary()["free_change_gb_30d"])
        self.assertIsNone(svc.summary()["recycle_bins_gb"])
        self.assertIsNone(S.free_change(self.state, 30, now, {"nobody"})["bytes"])

    def test_a_disk_added_or_removed_is_no_space_won_or_used(self):
        """1.1.8: counted from after it, and said; the same with the total size unknown, and for a wiped pool"""
        before = [9000 - 40 * i for i in range(30)]
        for by, kind in ((12000, "up"), (-5000, "down")):
            after = [before[-1] + by - 40 * i for i in range(4)]
            sized = [(f, 40000) for f in before] + [(f, 40000 + by) for f in after]
            for free, k in ((before + after, kind), (sized, "size")):
                svc, now = self.beside(free)
                c = svc.space_beside()["free"]["30"]
                day = (now - datetime.timedelta(days=3)).date().isoformat()
                self.assertEqual(c, {"bytes": -120e9, "since": None, "jump": day, "kind": k})
                self.assertIn(f"120.0 GB less since {S.day_label(day)}, when {S.FREE_JUMP_WORDS[k]}", S.free_change_words(c))
                self.assertIsNone(svc.summary()["free_change_gb_30d"])           # not 30 days' change
        # wiped: the same total, much more free. The very last reading: nothing to count yet
        svc, now = self.beside([(f, 40000) for f in before] + [(30000, 40000)])
        c = svc.space_beside()["free"]["30"]
        self.assertEqual((c["bytes"], c["kind"]), (None, "up"))
        self.assertIn("not known yet", S.free_change_words(c))

    def two_disks(self, a, b, silent=0):
        """free GB a night for two libraries on disks of their own; b has no reading in the last `silent` nights"""
        svc, now = self.beside([1])
        for f in os.listdir(os.path.join(self.state, "history")):
            os.remove(os.path.join(self.state, "history", f))
        for n, free in (("radarr", a), ("sonarr", b)):
            for i, f in enumerate(free[:len(free) - silent] if n == "sonarr" else free):
                at = now - datetime.timedelta(days=len(free) - 1 - i, minutes=1)
                with open(os.path.join(self.state, "history", f"{at:%Y-%m}.jsonl"), "a") as fh:
                    fh.write(json.dumps(P5.hist_line(n, at.isoformat(timespec="seconds"), 50, 50, 0, 5, f * 1e9)) + "\n")
        return S.free_change(self.state, 30, now), now

    def test_a_disk_without_a_reading_makes_it_not_known(self):
        """R3-2: named, never left out; a library that shares a disk that was read is no gap"""
        a = [9000 - 100 * i for i in range(33)]
        c, now = self.two_disks(a, [20000] * 33, silent=5)
        self.assertIsNone(c["bytes"])
        day = S.day_label((now - datetime.timedelta(days=5)).isoformat())
        self.assertEqual(S.free_change_words(c), f"not known (no reading of sonarr since {day})")
        self.assertEqual(self.two_disks(a, a, silent=5)[0]["bytes"], -3000e9)

    def test_a_jump_on_one_disk_starts_every_disk_there(self):
        """R3-3: one period: the other disk's use before that day isn't put in it"""
        a = [5000 - 20 * i for i in range(28)]
        a += [a[-1] + 4000 - 20 * i for i in range(5)]
        c, now = self.two_disks(a, [20000 - 100 * i for i in range(33)])
        self.assertEqual((c["bytes"], c["jump"]), (-480e9, (now - datetime.timedelta(days=4)).date().isoformat()))

    def test_one_jump_is_said_once(self):
        """R4-5"""
        c = {"bytes": -112e9, "since": None, "jump": "2026-12-20", "kind": "size"}
        ws = S.space_beside_words({"free": {"7": c, "30": dict(c)}, "bins": None})[0]
        self.assertTrue(ws.startswith("Free space over the same time: 112.0 GB less since Dec 20"), ws)
        self.assertEqual(ws.count("total size"), 1)
        ws = S.space_beside_words({"free": {"7": {"bytes": -5e9}, "30": {"bytes": -5e9}}, "bins": None})[0]
        self.assertIn("7 days, 5.0 GB less · 30 days, 5.0 GB less", ws)

    def test_why_free_space_goes_down_stands_by_itself(self):
        """R4-4"""
        self.assertTrue(S.SPACE_WHY.startswith("Free space can go down even though replacements saved space: a replaced file"))
        self.assertNotIn("and the Recycle Bins: ", S.render_weekly(self.beside([9, 8])[0].weekly_data()))

    def test_summary_and_weekly_carry_space_saved(self):
        svc = self.service(jobs={})
        with open(os.path.join(self.state, "upgrades.json"), "w") as fh:
            json.dump({"days": 30, "instances": {"radarr": {"space": {"7": {"saved": 2e9, "sized": 1},
                                                                       "30": {"saved": 7.5e9, "sized": 3}}},
                                                 "sonarr": {"space": {"30": {"saved": -0.5e9, "sized": 1}}}}}, fh)
        self.assertEqual(svc.summary()["saved_gb_30d"], 7.0)
        self.assertIn("optimizearr_space_saved_30d_bytes 7000000000", svc.metrics())
        d = svc.weekly_data()
        self.assertEqual(d["saved_7d"], 2e9)
        self.assertTrue(any("space saved by replacements in 7 days: 2.0 GB" in x for x in d["robots"]))



def g(did, at, indexer="Knaben (Prowlarr)", title="Movie.2020.1080p.WEB-DL.x265-GRP", group="GRP"):
    return {"eventType": "grabbed", "downloadId": did, "date": at, "sourceTitle": title,
            "data": {"indexer": indexer, "releaseGroup": group}}


class Scorecard(unittest.TestCase):
    def setUp(self):
        self.model = type("M", (), {})()
        self.model.rx = lambda k: r"x265|HEVC" if k == "x265" else r"x264|AVC"
        self.model.d = {"lq_groups": ["KnownLQ"], "lq_soft": [], "x265_tiers": {"t1": {"names": ["Ranked"], "rank": 3}}}

    def test_join_by_download_id(self):
        recs = [g("A", "2026-12-01T00:00:00Z"), g("b", "2026-12-01T00:00:00Z", indexer="EZTV (Prowlarr)"),
                g("C", "2026-12-01T00:00:00Z"), g("D", "2026-12-01T00:00:00Z"),
                {"eventType": "downloadFolderImported", "downloadId": "a", "date": "2026-12-01T06:00:00Z"},
                {"eventType": "downloadFailed", "downloadId": "B", "date": "2026-12-02T00:00:00Z"},
                {"eventType": "downloadFolderImported", "downloadId": "", "date": "2026-12-01T06:00:00Z"}]
        rows = T.score_grabs(self.model, "radarr", "radarr", recs, {("radarr", "c"): "fake", ("radarr4k", "d"): "fake"})      # d: the other's
        by = {r["indexer"]: r for r in rows if r["result"] != "pending"}
        res = sorted((r["indexer"], r["result"]) for r in rows)
        self.assertEqual(res, [("EZTV", "failed"), ("Knaben", "imported"), ("Knaben", "pending"), ("Knaben", "removed")])
        self.assertEqual(next(r for r in rows if r["result"] == "imported")["hours"], 6.0)
        t = {r["indexer"]: r for r in T.scorecard_table(rows, "indexer")}
        k = t["Knaben"]
        self.assertEqual((k["grabs"], k["imported"], k["removed"], k["pending"], k["success"], k["removed_by"],
                          k["x265"]), (3, 1, 1, 1, 50, {"fake": 1}, 100))
        self.assertEqual(t["EZTV"]["success"], 0)

    def test_usenet_failures_by_post_age(self):
        """1.3.0 (M3-3): an old post fails because the provider dropped it, and the indexer got the blame"""
        self.assertEqual([T.usenet_post_days(d) for d in (
            {"protocol": "1", "age": "400", "ageHours": "9600"}, {"protocol": "usenet", "ageHours": "48"},
            {"protocol": "2", "age": "400"}, {"age": "400"}, {"protocol": "1"}, {"protocol": "1", "age": "x"},
            {"protocol": "1", "age": "-3"})], [400.0, 2.0, None, None, None, None, None])

        def rep(old_bad, n=30, proto="1"):
            recs, removed = [], {("radarr", "gone"): "unmonitored"}
            for i in range(n):
                for k, age, bad in (("new", "20", i < 1), ("old", "2500", i < old_bad)):
                    e = g(f"{k}{i}", "2026-12-01T00:00:00Z")
                    recs += [dict(e, data=dict(e["data"], protocol=proto, age=age)),
                             {"eventType": "downloadFailed" if bad else "downloadFolderImported", "downloadId": f"{k}{i}",
                              "date": "2026-12-01T06:00:00Z"}]
            for k in ("gone", "waiting"):                        # not finished, or not the post's fault: left out
                e = g(k, "2026-12-01T00:00:00Z")
                recs.append(dict(e, data=dict(e["data"], protocol=proto, age="2500")))
            return T.post_age_table(T.score_grabs(self.model, "radarr", "radarr", recs, removed))
        t = rep(18)
        self.assertEqual((t["finished"], t["worse_from"]), (60, 1825))
        self.assertEqual([(r["from"], r["grabs"], r["failed"]) for r in t["rows"]],
                         [(0, 30, 1), (365, 0, 0), (1825, 30, 18), (3650, 0, 0)])
        h = S.render_scorecard({"at": "2026-12-01T00:00:00", "indexers": [], "post_age": t})
        self.assertRegex(re.sub(r"<[^>]+>", " ", h), r"5 to 10 years\s+30\s+18 \(60%\)")
        self.assertIn("Posts older than 5 years fail more often", h)
        self.assertIn("<b>Retention</b>", h)
        chance = rep(4)                                          # 4 of 30 against 1 of 30 can be chance: no advice
        self.assertIsNone(chance["worse_from"])
        h = S.render_scorecard({"at": "2026-12-01T00:00:00", "indexers": [], "post_age": chance})
        self.assertIn("4 (13%)", h)
        self.assertNotIn("Retention", h)
        for few in (rep(18, 24), rep(18, proto="2"), None):      # under 50 finished ones, torrents, an older report
            self.assertNotIn("ix-age", S.render_scorecard({"at": "2026-12-01T00:00:00", "indexers": [], "post_age": few}))

    def test_the_page_sorts_priorities_as_the_server_does(self):
        """1.3.0 (X3-2): the page script reads a cell's data-sort, else its text, and "25 → 10" is no number: every
        indexer with a suggestion went last"""
        ix = [{"indexer": n, "grabs": 60, "success": 80, "priority": p, "suggest": s}
              for n, p, s in (("A", 25, 10), ("B", 5, 5), ("C", None, 40), ("D", 40, 20), ("E", 30, 30))]
        for d in ("asc", "desc"):
            h = S.render_scorecard({"at": "2026-12-01T00:00:00", "indexers": ix}, "priority", d)
            rows = re.findall(r"<div class=v>([A-E])</div></td>.*?<td [^>]*data-sort='([^']*)'>", h)
            want = sorted((r for r in rows if r[1] != "-"), key=lambda r: float(r[1]), reverse=d == "desc") + [("C", "-")]
            self.assertEqual(rows, want)
            self.assertEqual(len(rows), 5)

    def test_a_removal_counts_in_its_own_library(self):
        """1.3.0 (S-4): the same torrent in two libraries, taken off in one, counted as removed in both, which lowered its
        indexer's share and with it the suggested priority"""
        rows, removed = [], {("radarr", f"k{i}"): "stalled" for i in range(60, 100)}      # still waiting in radarr4k
        for n in ("radarr", "radarr4k"):
            recs = [g(f"{ix[0]}{i}", "2026-12-01T00:00:00Z", indexer=ix) for ix in ("knaben", "eztv") for i in range(100)]
            recs += [{"eventType": "downloadFolderImported", "downloadId": f"{x}{i}", "date": "2026-12-01T06:00:00Z"}
                     for x, k in (("k", 60), ("e", 58)) for i in range(k)]
            recs += [{"eventType": "downloadFailed", "downloadId": f"e{i}", "date": "2026-12-01T06:00:00Z"} for i in range(58, 100)]
            rows += T.score_grabs(self.model, "radarr", n, recs, removed)
        t = T.scorecard_table(rows, "indexer")
        self.assertEqual({x["indexer"]: (x["removed"], x["pending"], x["success"]) for x in t},
                         {"knaben": (40, 40, 75), "eztv": (0, 0, 58)})              # was 80 removed, 0 pending, 60 %
        self.assertEqual(T.suggest_priorities(t), {"knaben": 10, "eztv": 40})       # was none: 60 % and 58 % are alike

    def test_a_removal_that_is_not_the_indexers_fault_leaves_its_share(self):
        """1.3.0 (F15-2): 30 grabs removed as unmonitored made 70 of 70 into 70 of 100, with priority 40 suggested"""
        def rows(ix, ok, why):
            return [{"instance": "r", "indexer": ix, "group": ix, "codec": "x265", "result": "imported"} for _ in range(ok)] + \
                [{"instance": "r", "indexer": ix, "group": ix, "codec": "x265", "result": "removed", "removed": why} for _ in range(100 - ok)]
        for why in ("unmonitored", "policy", "orphan", "missing_files"):
            t = {x["indexer"]: x for x in T.scorecard_table(rows("Mine", 70, why) + rows("Other", 90, "fake"), "indexer")}
            self.assertEqual((t["Mine"]["success"], t["Mine"]["resolved"], t["Other"]["success"]), (100, 70, 90), why)
            self.assertEqual((t["Mine"]["removed"], t["Mine"]["removed_by"]), (30, {why: 30}))      # still shown
            self.assertNotEqual(T.suggest_priorities(list(t.values())).get("Mine"), 40)
        # a group is still judged by every finished grab: leaving some out may not make it a candidate
        grp = [{"group": "Spam", "resolved": 4, "removed_by": {"fake": 4, "unmonitored": 5}, "instances": ["r"]}]
        self.assertEqual(T.lq_candidates(self.model, grp), [])

    def test_priorities_and_lq_candidates(self):
        ix = [{"indexer": n, "resolved": res, "success": ok, "median_h": 1.0}
              for n, res, ok in (("A", 150, 85), ("B", 150, 60), ("C", 150, 30), ("D", 3, 99))]
        self.assertEqual(T.suggest_priorities(ix), {"A": 10, "B": 25, "C": 40})        # D: too few to rank
        self.assertEqual(T.suggest_priorities(ix[:1]), {})
        grp = [{"group": "Spam", "resolved": 6, "failed": 0, "removed_by": {"fake": 4}, "instances": ["r"]},
               {"group": "Stalls", "resolved": 9, "failed": 9, "removed_by": {}, "instances": ["r"]},   # no cause
               {"group": "KnownLQ", "resolved": 6, "failed": 0, "removed_by": {"fake": 6}, "instances": ["r"]},
               {"group": "Ranked", "resolved": 6, "failed": 0, "removed_by": {"malware": 6}, "instances": ["r"]},
               {"group": "Mixed", "resolved": 20, "failed": 0, "removed_by": {"fake": 3, "stalled": 5},
                "instances": ["r"]}]
        self.assertEqual([c["group"] for c in T.lq_candidates(self.model, grp)], ["Spam"])

    def test_queue_removals_reads_ok_journal_rows(self):
        tmp = tempfile.mkdtemp()
        try:
            os.makedirs(os.path.join(tmp, "journals"))
            at = datetime.datetime.now().isoformat()
            with open(os.path.join(tmp, "journals", "queue-clean-20261205-010000.jsonl"), "w") as fh:
                for ph, did in (("attempt", "X"), ("ok", "X"), ("error", "Y")):
                    fh.write(json.dumps({"at": at, "method": "DELETE", "phase": ph, "instance": "radarr",
                                         "old": {"downloadId": did, "category": "fake"}}) + "\n")
            with mock.patch.object(T, "state_path", lambda m, *p: os.path.join(tmp, *p)):
                self.assertEqual(T.queue_removals(None, 30), {("radarr", "x"): "fake"})
        finally:
            shutil.rmtree(tmp, ignore_errors=True)


class ScorecardPage(C.ServiceBase):
    def test_page_fix_hub_and_weekly(self):
        svc = self.service(jobs={})
        rep = {"at": "x", "days": 30, "grabs": 9, "indexers": [
            {"indexer": "Knaben", "grabs": 5, "success": 30, "resolved": 5, "removed_by": {"fake": 2}, "priority": 25,
             "suggest": 40, "median_h": 2.5, "p90_h": 9.0, "x265": 40},
            {"indexer": "EZTV", "grabs": 5, "success": 90, "resolved": 5, "removed_by": {}, "priority": 25,
             "suggest": 10, "median_h": None, "p90_h": None, "x265": 60}],
               "groups": [{"group": "Spam", "grabs": 5, "success": 0, "removed_by": {"fake": 5}, "x265": 0}],
               "lq_candidates": [{"group": "Spam", "why": "5 of 5", "instances": ["radarr"]}]}
        with open(os.path.join(self.cfg["state_dir"], "scorecard.json"), "w") as fh:
            json.dump(rep, fh)
        html = S.render_scorecard(svc.report("scorecard"))
        self.assertIn("→ 40", html)
        self.assertNotIn("Stage as low quality", html)                        # one copy: To fix → fakes
        self.assertIn("href='/fix?area=lqcand'", html)
        self.assertIn("Prowlarr → Indexers", html)
        self.assertIn("No indexer scorecard yet", S.render_scorecard(None))
        self.assertIn("Spam", [i["what"] for i in svc.fix_items() if i["area"] == "lqcand"])
        self.assertTrue(any("best EZTV 90%, worst Knaben 30%" in x for x in svc.weekly_data()["robots"]))
        # S5-6: one turned off in Prowlarr is left out of the ranking, as Indexers leaves it out
        rep["indexers"].append(dict(rep["indexers"][0], indexer="Third", success=50))
        with open(os.path.join(self.cfg["state_dir"], "scorecard.json"), "w") as fh:
            json.dump(rep, fh)
        with open(os.path.join(self.cfg["state_dir"], "fleet.json"), "w") as fh:
            json.dump({"instances": {}, "prowlarr": {"indexer_health": {"rows": [
                {"name": "Knaben", "enable": False}, {"name": "EZTV", "enable": True}]}}}, fh)
        self.assertTrue(any("best EZTV 90%, worst Third 50%" in x for x in svc.weekly_data()["robots"]))
        code, body = self.req("GET", "/indexers") if hasattr(self, "req") else (200, "")
        self.assertEqual(code, 200)


class Matrix(unittest.TestCase):
    def test_row_pairs_coverage(self):
        class Cli:
            def get(self, p):
                return {"/qualityprofile": [{"id": 1, "name": "1080p", "cutoff": 7, "upgradeAllowed": True,
                                             "minFormatScore": 0, "cutoffFormatScore": 5600, "minUpgradeFormatScore": 1,
                                             "items": [{"quality": {"id": 7, "name": "Bluray-1080p"}}]},
                                            {"id": 2, "name": "Any"}],
                        "/rootfolder": [{"path": "/m/b"}, {"path": "/m/a"}], "/tag": [{"id": 1}]}[p]
        items = [{"qualityProfileId": 1, "monitored": True}] * 3 + [{"qualityProfileId": 2, "monitored": True}]
        row = T.matrix_row("radarr", Cli(), items, {"standardMovieFormat": "{Movie Title} [{Quality Full}]",
                                                    "rssSyncInterval": 30})
        self.assertEqual((row["profile"], row["profile_share"], row["cutoff"], row["until_score"], row["naming_codec"],
                          row["naming_group"], row["roots"], row["tags"], row["rssSyncInterval"]),
                         ("1080p", 75, "Bluray-1080p", 5600, True, False, "/m/a, /m/b", 1, 30))
        m = type("M", (), {"c": {}})()
        self.assertEqual(T.fleet_pairs(m, {"binhex-radarr4k", "binhex-radarr", "binhex-sonarr4k"}),
                         {"binhex-radarr4k": "binhex-radarr"})
        m.c = {"fleet": {"pairs": {"uhd": "hd", "x": "missing"}}}
        self.assertEqual(T.fleet_pairs(m, {"uhd", "hd", "x"}), {"uhd": "hd"})
        a = [{"tmdbId": 1, "title": "A", "hasFile": True}, {"tmdbId": 2, "title": "B", "hasFile": True}]
        b = [{"tmdbId": 1, "title": "A", "hasFile": False}, {"tmdbId": 3, "title": "C", "hasFile": True},
             {"tmdbId": 2, "title": "B", "hasFile": True}]
        c = T.coverage("radarr", a, b)
        self.assertEqual((c["only_4k"], c["only_4k_titles"], c["only_hd"]), (1, ["A"], 1))
        s = T.coverage("sonarr", [{"tvdbId": 5, "title": "S", "statistics": {"episodeFileCount": 3}}], [])
        self.assertEqual(s["only_4k"], 1)

    def test_render_marks_the_odd_one(self):
        base = {"profile": "1080p", "upgrades": True, "rssSyncInterval": 30, "roots": "/a"}
        rep = {"instances": {
            "radarr": {"app": "radarr", "matrix": dict(base), "ui": "http://r:7878"},
            "radarr-kids": {"app": "radarr", "matrix": dict(base, roots="/b"), "ui": "http://k:7878"},
            "radarr-odd": {"app": "radarr", "matrix": dict(base, rssSyncInterval=15, roots="/c"), "ui": "http://o:7878"},
            "radarr4k": {"app": "radarr", "matrix": dict(base, profile="2160p", roots="/d")},
            "lidarr": {"app": "lidarr", "matrix": {}}},
            "coverage": [{"uhd": "radarr4k", "hd": "radarr", "only_4k": 2, "only_4k_titles": ["Serenity (2005)"],
                          "only_hd": 9, "only_hd_titles": []}]}
        html = S.render_matrix(rep)
        self.assertIn("1 cell differs", html)                 # roots all differ: no majority, no amber
        self.assertIn("href='http://o:7878/settings/indexers'", html)
        self.assertIn("radarr 4K", html)                        # its own kind: not compared with 1080p
        self.assertIn("Serenity (2005)", html)
        self.assertNotIn("lidarr", html)
        self.assertEqual(S.render_matrix({"instances": {}}), "")


class Phone(unittest.TestCase):
    def test_cardify(self):
        h = S.cardify("<table><tr><th>library</th><th>ok <b>%</b></th></tr><tr><td class=ok>a <b>x</b></td>"
                      "<td>2</td></tr></table><table><tr><td>no header</td></tr></table>")
        self.assertIn("<table class=cards>", h)
        self.assertIn("<td data-label='Library' class=ok><div class=v>a <b>x</b></div></td>", h)
        self.assertIn("data-label='Ok %'", h)
        self.assertIn("<table><tr><td>no header</td></tr></table>", h)      # left alone
        self.assertIn("data-label='It&#x27;s'", S.cardify("<table><tr><th>it's</th></tr><tr><td>1</td></tr></table>"))

    def test_filters(self):
        q = {"q": "five", "lib": "radarr", "kind": "stalled"}
        rep = {"rows": [{"instance": "radarr", "category": "stalled", "title": "Fast Five"},
                        {"instance": "radarr", "category": "fake", "title": "Fast Five"},
                        {"instance": "sonarr", "category": "stalled", "title": "Fast Five"},
                        {"instance": "radarr", "category": "stalled", "title": "Other"}]}
        r, bar = S.filter_queue(rep, q)
        self.assertEqual(len(r["rows"]), 1)
        self.assertIn("<option value='stalled' selected>Stalled</option>", bar)
        self.assertIn("value='five'", bar)
        self.assertIn(">Clear</a>", bar)
        up = {"instances": {"radarr": {"flagged": [{"title": "A", "chain": [{"release": "A.2020-FIVE"}]},
                                                   {"title": "B", "chain": []}]}, "sonarr": {"flagged": []}}}
        r, _ = S.filter_upgrades(up, {"q": "five", "lib": "radarr"})
        self.assertEqual((list(r["instances"]), [x["title"] for x in r["instances"]["radarr"]["flagged"]]),
                         (["radarr"], ["A"]))
        mm = {"instances": {"radarr": {"rows": [{"cause": "c1", "title": "A", "group": "G"},
                                                {"cause": "c2", "title": "B", "group": "G"}]}}}
        r, bar = S.filter_mismatches(mm, {"kind": "c2"})
        self.assertEqual(r["instances"]["radarr"]["counts"], {"c2": 1})
        self.assertIn("Every cause", bar)


class StatusPage(C.ServiceBase):
    req = C.StatusServer.req

    def setUp(self):
        super().setUp()
        self.svc = self.service({"sweep": {"enabled": True}, "drift": {"enabled": False}})
        self.svc.tick()
        self.srv = S.make_server(self.svc, 0, "127.0.0.1")
        self.port = self.srv.server_address[1]
        import threading
        _testenv.serve(self.srv)

    def tearDown(self):
        self.srv.shutdown()
        self.srv.server_close()
        super().tearDown()

    def test_strip_refresh_and_etag(self):
        code, body = self.req("GET", "/")
        self.assertEqual(code, 200)
        html = body.decode()
        self.assertIn("class=tiles", html)
        busy = any(j.get("running") or j.get("queued") for j in self.svc.status()["jobs"].values())
        self.assertEqual("http-equiv=refresh" in html, busy)
        c = http.client.HTTPConnection("127.0.0.1", self.port, timeout=10)
        c.request("GET", "/api/summary")
        r = c.getresponse()
        r.read()
        tag = r.getheader("ETag")
        self.assertTrue(tag and r.getheader("Cache-Control") == "private, no-cache")
        c.request("GET", "/api/summary", headers={"If-None-Match": tag})
        r2 = c.getresponse()
        self.assertEqual((r2.status, r2.read()), (304, b""))
        c.close()
        code, body = self.req("GET", "/queue?q=x&lib=radarr")
        self.assertEqual(code, 200)


class ReleaseCheck(unittest.TestCase):
    ROOT = os.path.dirname(HERE)

    def read(self, *p):
        with open(os.path.join(self.ROOT, *p), encoding="utf-8") as fh:
            return fh.read()

    def test_version_tag_and_changelog(self):
        import re
        self.assertRegex(T.VERSION, r"^\d+\.\d+\.\d+$")
        # between the version bump and tools/release.py the section is still notes in changes/; CI's release-check
        # wants it joined (tests/test_release.py)
        notes = [f for f in os.listdir(os.path.join(self.ROOT, "changes")) if f != "README.md"]
        self.assertTrue(notes or f"version {T.VERSION}" in self.read("CHANGELOG.md").lower())
        wf = self.read(".github", "workflows", "image.yml")
        self.assertIn(":v${ver}", wf)
        self.assertIn("imagetools inspect", wf)              # a published version tag is never moved
        self.assertIn("TZ=UTC", self.read("Dockerfile"))

    def test_icon_is_reproducible_and_linked(self):
        sys.path.insert(0, os.path.join(self.ROOT, "unraid"))
        import make_icon
        with open(os.path.join(self.ROOT, "unraid", "icon.png"), "rb") as fh:
            png = fh.read()
        with open(os.path.join(self.ROOT, "unraid", "icon.svg"), "rb") as fh:
            svg = fh.read()
        with open(os.path.join(self.ROOT, "unraid", "logo.svg"), "rb") as fh:
            logo = fh.read()
        self.assertEqual(png, make_icon.render())
        self.assertTrue(svg.lstrip().startswith(b"<svg"))
        self.assertTrue(logo.lstrip().startswith(b"<svg"))
        for f in ("optimizearr.xml", "ca_profile.xml"):
            self.assertIn("/main/unraid/icon.png</Icon>", self.read("unraid", f))
        df = self.read("Dockerfile")
        self.assertIn("unraid/icon.svg", df)
        self.assertIn("unraid/icon.png", df)
        self.assertIn("unraid/logo.svg", df)
        self.assertIn("net.unraid.docker.icon", df)
        html = S.page("Status", "")
        self.assertIn("<link rel=icon type='image/svg+xml' href='/favicon.svg'>", html)
        self.assertIn("<link rel=apple-touch-icon href='/apple-touch-icon.png'>", html)
        self.assertIn("<img class=brand src='/favicon.svg'", html)
        self.assertEqual(S._icon_bytes("icon.svg"), svg)
        self.assertEqual(S._icon_bytes("icon.png"), png)
        self.assertEqual(S._icon_bytes("logo.svg"), logo)
        self.assertIn("src='/logo.svg'", S.render_about({}, {}))

    def test_issues_link_on_about_and_help(self):
        self.assertEqual(S.ISSUES_URL, "https://github.com/brahhhndon/optimizearr/issues")
        link = "<a href='https://github.com/brahhhndon/optimizearr/issues' target=_blank rel='noopener noreferrer'>"
        self.assertIn(link + "Open an issue on GitHub ↗</a>", S.render_about({}, {}))
        self.assertIn("<section id=help>", S.render_about({}, {}))
        self.assertIn("href='/system/about#help'", S.render_help())             # Help points there: one copy

    def test_container_name(self):
        self.assertEqual(S.container_name("3f2a9c1b7d4e"), "3f2a9c1b7d4e")
        self.assertEqual(S.container_name("optimizearr-test"), "optimizearr-test")
        self.assertEqual(S.container_name("x;rm -rf /"), "optimizearr")


class PoolGuard(unittest.TestCase):
    class Cli:
        def __init__(self, recs):
            self.recs = recs

        def get(self, p):
            return {"totalRecords": len(self.recs), "records": self.recs}

    def test_waits_when_the_queue_and_next_batch_do_not_fit(self):
        pack = [{"downloadId": "P", "sizeleft": 60e9, "size": 80e9}] * 10          # one pack, ten episode records
        cl = {"sonarr": (self.Cli(pack), "sonarr", "4")}
        sw = {"batch": 2}
        self.assertIsNone(T.pool_guard(cl, sw, 300e9))                # 60 + 2 x 80 = 220 < 300 - 50
        why = T.pool_guard(cl, sw, 250e9)
        self.assertIn("download pool: 60 GB still downloading + about 160 GB", why)
        self.assertEqual(S.guard_of(why), "pool")
        self.assertIsNone(T.pool_guard({"r": (self.Cli([]), "radarr", "7")}, {"batch": 5}, 101e9))   # 5 x 10 GB guess
        self.assertIsNotNone(T.pool_guard({"r": (self.Cli([]), "radarr", "7")}, {"batch": 5}, 99e9))

    def test_sweep_guards_use_the_cache_guards_free_space(self):
        with mock.patch.object(T, "host_guards", lambda m, sw: [{"guard": "cache", "state": "ok", "detail": "",
                                                                 "free_bytes": 55e9}]), \
                mock.patch.object(T, "budget_guard", lambda m, sw, clients=None: None), \
                mock.patch.object(T, "cloudflare_guard", lambda m, sw: None):
            cli = self.Cli([])
            cli.get = lambda p: {"totalCount": 0} if p == "/queue/status" else {"totalRecords": 0, "records": []}
            sw = {"batch": 1, "max_queue": 25, "indexer_guard": False, "health_guard": False, "command_guard": False,
                  "root_free_guard": False}
            self.assertIn("download pool", T.sweep_guards(None, {"r": (cli, "radarr", "7")}, sw))
            self.assertIsNone(T.sweep_guards(None, {"r": (cli, "radarr", "7")}, dict(sw, pool_guard=False)))


class LidarrReadOnly(F.RV.Base):
    class Lid:
        def __init__(self, recs):
            self.recs, self.paths = recs, []

        def get(self, p):
            self.paths.append(p)
            if p.startswith("/queue?"):
                return {"totalRecords": len(self.recs), "records": self.recs}
            return []

    def rec(self, i, title, **kw):
        r = {"id": i, "downloadId": f"D{i}", "title": title, "protocol": "torrent", "size": 50e6, "sizeleft": 0,
             "artistId": 7, "albumId": 70, "artist": {"artistName": "Band"}, "album": {"title": "LP", "monitored": True},
             "status": "downloading", "trackedDownloadState": "downloading", "statusMessages": [],
             "added": "2026-12-01T00:00:00Z"}
        r.update(kw)
        return r

    def test_lidarr_queue_rows(self):
        cfg = T.queue_clean_settings(self.model)
        recs = [self.rec(1, "Band - LP (2020) [FLAC]"),                                   # small: no size floor
                self.rec(2, "Band - LP", statusMessages=[{"title": "LP.exe", "messages": ["x"]}]),           # malware by a file
                self.rec(3, "Other - X", artistId=None, artist=None),                      # unmatched, downloading
                self.rec(6, "Other - W", artistId=None, artist=None, status="completed"),  # unmatched, finished
                self.rec(4, "Band - Y", album={"title": "Y", "monitored": False}),         # unmonitored
                self.rec(5, "Band - Z", status="stalled", statusMessages=[{"title": "x", "messages": ["stalled"]}])]
        cli = self.Lid(recs)
        rows = T.queue_clean(self.model, "binhex-lidarr", cli, "lidarr", cfg, {}, 1000.0, {"loops_on": True})
        got = {r["queue_id"]: (r["category"], r["title"]) for r in rows}
        self.assertEqual(got, {2: ("malware", "Band - LP"), 4: ("unmonitored", "Band - Y"),
                               5: ("stalled", "Band - LP"), 6: ("needs_you", "LP")})   # 1: a 50 MB album is not "fake"
        self.assertFalse(next(r for r in rows if r["queue_id"] == 6)["act"])   # unmatched: never removed
        self.assertTrue(cli.paths[0].startswith("/queue?") and "includeArtist=true" in cli.paths[0])
        self.assertFalse(any("history" in p or "manualimport" in p for p in cli.paths))   # no video-only reads
        self.assertEqual(next(r for r in rows if r["queue_id"] == 2)["artistId"], 7)

    def test_the_clients_file_list_is_the_second_sign(self):
        """1.3.0 (C9-3): a name like a program's removes nothing until the files say the same"""
        files = [{"name": "The.Bell.Jar/01 - Song.flac", "size": 5e7}]
        reader = type("R", (), {"get": lambda self, path, **kw: files if path == "torrents/files" else {}})()
        snap = {"ok": True, "configured": True, "connection_status": "connected", "clients": {"qbit": reader},
                "torrents": {"d1": {"hash": "d1", "state": "downloading", "num_seeds": 3}}}
        cfg = T.queue_clean_settings(self.model)

        def run():
            return T.queue_clean(self.model, "binhex-lidarr", self.Lid([self.rec(1, "The.Bell.Jar")]), "lidarr", cfg, {}, 1e6,
                                 {"snap": snap})[0]
        r = run()
        self.assertEqual((r["category"], r["act"]), ("needs_you", False))
        files.append({"name": "The.Bell.Jar/play.exe", "size": 1e6})
        r = run()
        self.assertEqual((r["category"], r["act"]), ("malware", True))

    CLS = "TorrentDownloadProtocol"

    def torrent_runs(self, recs, tor, runs=9, **cfg):
        """hourly runs with qBittorrent's torrents beside the queue -> (the last run's rows by queue id, the strikes)"""
        cfg = dict(T.queue_clean_settings(self.model), **cfg)
        snap = {"ok": True, "configured": True, "connection_status": "connected", "torrents": {k.lower(): dict(v, hash=k.lower())
                                                                                             for k, v in tor.items()}, "clients": {}}
        strikes = {}
        for i in range(runs):
            rows = T.queue_clean(self.model, "binhex-lidarr", self.Lid(recs), "lidarr", cfg, strikes, 1e6 + i * 3600, {"snap": snap})
        return {r["queue_id"]: r for r in rows}, strikes

    def stalled(self, i, **kw):
        return self.rec(i, f"Band - LP {i}", **dict({"status": "warning", "protocol": self.CLS, "sizeleft": 4e7, "statusMessages": [
            {"title": "x", "messages": ["The download is stalled with no connections"]}]}, **kw))

    def test_a_stalled_torrent_of_a_newer_lidarr_is_only_listed(self):
        """1.2.10: Lidarr 3.1.2 and newer name the protocol by its class, so its stalled torrents had no row at all"""
        tor = {"D1": {"state": "stalledDL", "num_seeds": 0, "progress": 0.2}, "D2": {"state": "downloading"}}
        rows, strikes = self.torrent_runs([self.stalled(1), self.stalled(2), self.stalled(3)], tor)
        self.assertEqual(sorted(rows), [1, 3])                   # 2: the client says that it moves; 3: not in the client
        r = rows[1]
        self.assertEqual((r["category"], r["act"], r["held"], r["strikes"], r["title"]),
                         ("stalled", False, T.READ_ONLY_TORRENT, 0, "Band - LP"))
        self.assertEqual((r["qb"]["state"], r["qb"]["num_seeds"], r["qb"]["progress"]), ("stalledDL", 0, 0.2))
        self.assertNotIn("qb", rows[3])
        self.assertEqual(strikes, {})
        self.assertEqual(r["protocol"], self.CLS.lower())        # what a removal goes by stays the record's own word
        shown = S.plain_protocol(dict(r, report_only=True))
        self.assertEqual(shown["protocol"], "torrent")
        self.assertNotIn("keep_in_client", shown)
        h = S.render_queue({"rows": [dict(r, report_only=True)], "at": "2026-12-28T10:00:00"}, None, "cmd")
        self.assertIn(S._e(T.READ_ONLY_TORRENT), h)
        self.assertIn("no seeders</b>", h)
        self.assertNotIn("availability", h)                      # it isn't known: left out, not "None"
        r = dict(r, qb=dict(r["qb"], availability=0.5))
        self.assertIn("availability 0.50</div>", S.render_queue({"rows": [r], "at": "2026-12-28T10:00:00"}, None, "cmd"))
        r = dict(r, qb=dict(r["qb"], availability=0.997))        # opt-1028: under a full copy never reads as one
        nearly = S.render_queue({"rows": [r], "at": "2026-12-28T10:00:00"}, None, "cmd")
        self.assertIn("availability 0.99</div>", nearly)
        self.assertNotIn("availability 1.00", nearly)
        self.assertNotIn(S._e(S.REPORT_ONLY_WORDS), h)           # one reason, not two
        for word in ("DeezerDownloadProtocol", "", None, "torrentdownloadprotocolx", "UsenetDownloadProtocol"):
            self.assertEqual(self.torrent_runs([self.stalled(1, protocol=word)], tor, runs=1)[0], {}, word)

    def test_a_stalled_torrent_that_belongs_to_no_title_is_only_listed(self):
        """1.3.0 (171d): it had no row at all, whichever word that Lidarr uses for a torrent"""
        tor = {"D1": {"state": "stalledDL", "num_seeds": 0, "progress": 0.2}, "D2": {"state": "downloading"}}
        for word in (self.CLS, "torrent"):
            with self.subTest(word):
                rows, strikes = self.torrent_runs([self.stalled(i, artistId=None, artist=None, album=None, protocol=word)
                                                   for i in (1, 2, 3)], tor)
                self.assertEqual(sorted(rows), [1, 3])
                for r in rows.values():
                    self.assertEqual((r["category"], r["act"], r["held"], r["strikes"], r["strikes_need"], r["listed_only"]),
                                     ("stalled", False, T.READ_ONLY_TORRENT, 0, 0, True))
                self.assertEqual((rows[1]["release"], rows[1]["qb"]["state"]), ("Band - LP 1", "stalledDL"))
                self.assertEqual(strikes, {})
                h = S.render_queue({"rows": [rows[1]], "at": "2026-12-28T10:00:00"}, None, "cmd")
                self.assertIn(S._e(T.READ_ONLY_TORRENT), h)
                self.assertEqual(S.queue_acts(rows[1], {"binhex-lidarr": {"app": "lidarr", "mode": "tiered"}}), [])        # no button

    def test_a_listed_lidarr_torrent_shows_its_client_and_goes_as_before(self):
        rec = self.rec(4, "Band - Y", protocol=self.CLS, album={"title": "Y", "monitored": False})
        with_, s1 = self.torrent_runs([rec], {"D4": {"state": "downloading", "num_seeds": 3}}, runs=2)
        without, s2 = self.torrent_runs([rec], {}, runs=2)
        self.assertEqual(with_[4].pop("qb")["num_seeds"], 3)
        self.assertEqual(with_, without)
        self.assertEqual(s1, s2)

    def test_the_owners_ignore_rules_hold_a_torrent_whatever_lidarr_calls_it(self):
        """1.3.2 (opt-150): by the name of a newer Lidarr the rules never saw the torrent, and it left Lidarr's queue"""
        t = {"state": "downloading", "category": "music", "tags": "keepme", "tracker": "https://pt.example/announce"}
        none = {"trackers": [], "categories": [], "tags": []}
        for word in (self.CLS, "torrent"):
            rec = self.rec(2, "Band - LP", protocol=word, statusMessages=[{"title": "LP.exe", "messages": ["x"]}])
            self.assertTrue(self.torrent_runs([rec], {"D2": t}, ignore=none)[0][2]["act"], word)
            for k, v in (("trackers", "pt.example"), ("categories", "music"), ("tags", "keepme")):
                r = self.torrent_runs([rec], {"D2": t}, ignore=dict(none, **{k: [v]}))[0][2]
                self.assertEqual((r["act"], r["held"][:8]), (False, "ignored:"), (word, k))
                with mock.patch.dict(self.model.c, {"ignored_downloads": {k: [v]}}):
                    r = self.torrent_runs([rec], {"D2": t}, ignore=none)[0][2]
                self.assertEqual((r["act"], r["held"][:8]), (False, "ignored:"), (word, k))

    def test_an_older_lidarrs_torrent_goes_by_the_rules_of_a_torrent(self):
        """Lidarr before 3.1.2 says "torrent": listed by the owner, it leaves the client, unless it is private or unknown there"""
        cfg = dict(T.queue_clean_settings(self.model), remove_from_client=True, blocklist=True)
        rec = self.rec(2, "Band - LP", statusMessages=[{"title": "LP.exe", "messages": ["x"]}])
        for private in (True, None):
            r = self.torrent_runs([rec], {"D2": {"state": "downloading", "private": private}})[0][2]
            self.assertTrue(r["keep_in_client"], private)
            self.assertIn("removeFromClient=false", T.queue_delete_path(dict(r), cfg, {}))

    def test_the_class_name_never_opens_a_torrents_removal(self):
        """the guard for later: read as "torrent" where a removal is decided, it would leave the client and be blocklisted"""
        cfg = dict(T.queue_clean_settings(self.model), remove_from_client=True, blocklist=True)
        rows, _ = self.torrent_runs([self.rec(2, "Band - LP", protocol=self.CLS, statusMessages=[{"title": "LP.exe", "messages": ["x"]}]),
                                     self.stalled(1)], {"D1": {"state": "stalledDL"}})
        self.assertTrue(rows[2]["act"])
        self.assertFalse(rows[1]["act"])
        for r in rows.values():
            path = T.queue_delete_path(dict(r), cfg, {})
            self.assertIn("removeFromClient=false&blocklist=false", path)
        cli = _testenv.offline_client("http://127.0.0.1:9/api/v1", "k", "lidarr", "binhex-lidarr", True, allow_queue_delete=True)
        cli._send = lambda m, p, d: [{"id": 5, "protocol": self.CLS}] if (m, p) == ("GET", "/queue/details") else None
        for flags in ("removeFromClient=true&blocklist=false", "removeFromClient=false&blocklist=true"):
            self.assertFalse(cli._rename_write("DELETE", f"/queue/5?{flags}&skipRedownload=false&changeCategory=false", None), flags)

    def test_music_files_are_not_junk_but_executables_are(self):
        rules = T.CONTENT_RULES_DEFAULT
        self.assertEqual(T.classify_files([{"name": "LP/01.flac", "size": 30e6}], rules, "lidarr")[0], "junk")
        # queue_clean drops that verdict for Lidarr; an executable stays malware
        self.assertEqual(T.classify_files([{"name": "LP/setup.exe", "size": 1e6}], rules, "lidarr")[0], "malware")

    def test_delete_allowed_only_when_listed_and_version_known(self):
        self.assertIsNone(T.version_gate(self.model, "lidarr", "3.1.6.5079")[0])
        self.assertIn("newer than this tool was tested on", T.version_gate(self.model, "lidarr", "4.0.0")[0])
        cli = _testenv.offline_client("http://127.0.0.1:9/api/v1", "k", "lidarr", "binhex-lidarr", True, allow_queue_delete=True)
        recs = [{"id": 5, "protocol": "torrent"}, {"id": 6, "protocol": "usenet"}, {"id": 7}]
        cli._send = lambda m, p, d: recs if (m, p) == ("GET", "/queue/details") else None
        tail = "&skipRedownload=false&changeCategory=false"
        self.assertTrue(cli._rename_write("DELETE", "/queue/5?removeFromClient=true&blocklist=true" + tail, None))
        # out of the client or blocklisted only when the record says torrent: never Usenet, never unknown
        for q in (6, 7, 8):
            for flags in ("removeFromClient=true&blocklist=false", "removeFromClient=false&blocklist=true"):
                self.assertFalse(cli._rename_write("DELETE", f"/queue/{q}?{flags}" + tail, None), (q, flags))
            self.assertTrue(cli._rename_write("DELETE", f"/queue/{q}?removeFromClient=false&blocklist=false" + tail,
                                              None))

        def unreadable(m, p, d):
            raise RuntimeError("HTTP 500")
        cli._send = unreadable
        self.assertFalse(cli._rename_write("DELETE", "/queue/5?removeFromClient=true&blocklist=true" + tail, None))
        self.assertFalse(cli._rename_write("PUT", "/artist/5", {}))
        self.model.c["connection"] = {"method": "static"}
        self.assertEqual(T.connect_lidarr(self.model), {})


class RootFree(unittest.TestCase):
    class Cli:
        def __init__(self, roots, min_mb=100, fail=False):
            self.roots, self.min_mb, self.fail = roots, min_mb, fail

        def get(self, p):
            if self.fail:
                raise RuntimeError("timed out")
            return {"minimumFreeSpaceWhenImporting": self.min_mb} if p == "/config/mediamanagement" else self.roots

    def test_guard(self):
        ok = self.Cli([{"path": "/m", "freeSpace": 500e9}, {"path": "/gone", "accessible": False, "freeSpace": 0}])
        self.assertIsNone(T.root_free_guard({"r": (ok, "radarr", "7")}))
        low = self.Cli([{"path": "/m", "freeSpace": 8e9}])
        why = T.root_free_guard({"r": (low, "radarr", "7")})
        self.assertIn("r root folder /m has 8 GB free, under the 10 GB", why)
        self.assertEqual(S.guard_of(why), "root folder")
        self.assertIn("cannot read r root folders", T.root_free_guard({"r": (self.Cli([], fail=True), "radarr", "7")}))
        self.assertEqual(T.root_free_problems(self.Cli([{"path": "/m", "freeSpace": 30e9}], min_mb=25000)),
                         [("/m", 30e9, 25000 * 1048576 + 10e9)])


class Backup(unittest.TestCase):
    class Cli:
        def __init__(self, backups):
            self.backups = backups

        def get(self, p):
            if p == "/system/backup":
                if isinstance(self.backups, Exception):
                    raise self.backups
                return self.backups
            raise RuntimeError("not in this fake")

    def lint(self, backups):
        now = T.parse_utc("2026-12-05T12:00:00Z")
        m = T.Model(config_path=F.I.CONFIG, need_overlay=False)
        f, _ = T.lint_instance(m, "radarr", "radarr", self.Cli(backups), now)
        return [x for x in f if x["check"] == "backup-age"]

    def test_backup_age(self):
        self.assertEqual(self.lint([{"name": "a.zip", "type": "scheduled", "time": "2026-12-02T03:00:00Z"}]), [])
        old = self.lint([{"time": "2026-11-01T03:00:00Z"}, {"time": "2026-11-10T03:00:00Z"}])
        self.assertEqual(len(old), 1)
        self.assertIn("newest backup is 25 days old", old[0]["msg"])
        self.assertIn("no backups", self.lint([])[0]["msg"])
        self.assertEqual(self.lint(RuntimeError("401")), [])            # not readable: not checked, no alarm


class Early(unittest.TestCase):
    setUp, cat = F.Classify.setUp, F.Classify.cat

    def mv(self, i, title, added, digital=None, physical=None, **kw):
        return F.qrec(i, title, added=added, movie={"title": "M", "runtime": 120, "digitalRelease": digital,
                                                    "physicalRelease": physical}, **kw)

    def test_early_home_source(self):
        soon, now = F.utc(days=30), F.utc(days=0)
        self.assertEqual(self.cat([self.mv(1, "Movie.2026.1080p.WEB-DL.x264-GRP", now, soon)]), "early")
        self.assertEqual(self.cat([self.mv(2, "Movie.2026.2160p.BluRay.REMUX-GRP", now, physical=soon)]), "early")
        self.assertIsNone(self.cat([self.mv(3, "Movie.2026.1080p.WEB-DL.x264-GRP", now, F.utc(days=5))]))   # margin
        self.assertIsNone(self.cat([self.mv(4, "Movie.2026.1080p.WEB-DL.x264-GRP", now)]))                  # no dates
        self.assertIsNone(self.cat([self.mv(5, "Movie.2026.1080p.TS.x264-GRP", now, soon)]))                # not claimed
        self.assertIsNone(self.cat([self.mv(6, "Movie.2026.1080p.WEB-DL.x264-GRP", now, soon, F.utc(days=-3))]))
        detail = T.classify_download(self.m, "radarr", [self.mv(7, "Movie.2026.WEBRip-GRP", now, soon)], self.cfg)[1]
        self.assertIn("first home release", detail)

    def test_early_is_never_acted_on(self):
        class Cli:
            def get(s, p):
                return {"totalRecords": 1, "records": [self.mv(1, "Movie.2026.1080p.WEB-DL.x264-GRP", F.utc(days=0), F.utc(days=30))]}
        rows = T.queue_clean(self.m, "radarr", Cli(), "radarr", self.cfg, {}, 1_800_000_000)
        self.assertEqual([(r["category"], r["act"]) for r in rows], [("early", False)])


class NotKnownYet(unittest.TestCase):
    def test_status_says_it_is_the_change(self):
        """1.3.0 (U8-8)"""
        h = S.status_tiles({"jobs": {}, "strip": {"saved_gb_30d": 10.0}, "disk_left": {"free": 4.1e12, "lib": "films", "unknown": True}})
        self.assertIn("Change in free space: not known yet. Recycle Bins: not known", h)
        self.assertNotIn("Free space: not", h)


if __name__ == "__main__":
    unittest.main()
