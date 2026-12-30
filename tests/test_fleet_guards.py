"""The fleet doctor (read-only on every instance), the sweep's health/command/queue
guards, the history rollup and the first-run checklist. Offline. Run: python3 -m unittest discover -s tests -v"""
import io, json, os, shutil, sys, tempfile, time, types, unittest
from contextlib import redirect_stdout
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.dirname(HERE))
import _testenv  # noqa: E402,F401  each test starts clean (tests/_testenv.py)
import arrtool as T  # noqa: E402
import service as S  # noqa: E402
import test_container as C  # noqa: E402
import test_features as F  # noqa: E402
import test_integration as I  # noqa: E402
import test_adversarial as RV  # noqa: E402

DL_DOWN = {"source": "DownloadClientStatusCheck", "type": "error", "message": "All download clients are unavailable"}


def iso(ts):
    return time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(ts))


def checks(findings):
    return [(f["sev"], f["check"]) for f in findings]


# ---------------------------------------------------------------- sweep guards
class Guards(RV.Base):
    def arrs(self):
        return {"radarr": (self.radarr, "radarr", "6.4.4"), "sonarr": (self.sonarr, "sonarr", "4.0.20")}

    def sw(self, **kw):
        return dict({"max_queue": 25, "indexer_guard": False}, **kw)

    def test_health_error_on_download_client_waits(self):
        self.sonarr.health = [DL_DOWN]
        self.assertIn("DownloadClientStatusCheck", T.health_guard(self.arrs()))
        with mock.patch.object(T, "host_guards", lambda m, s: []):
            self.assertIn("DownloadClientStatusCheck", T.sweep_guards(self.model, self.arrs(), self.sw()))
            self.assertIsNone(T.sweep_guards(self.model, self.arrs(), self.sw(health_guard=False)))

    def test_health_warnings_and_unrelated_errors_do_not_wait(self):
        self.radarr.health = [{"source": "IndexerLongTermStatusCheck", "type": "warning", "message": "x"},
                              {"source": "UpdateCheck", "type": "error", "message": "y"}]
        self.assertIsNone(T.health_guard(self.arrs()))

    def test_unreadable_health_fails_closed(self):
        with mock.patch.object(self.radarr, "get", side_effect=OSError("refused")):
            self.assertIn("cannot read radarr health", T.health_guard(self.arrs()))

    def test_command_guard(self):
        self.radarr.command_list = [{"name": "MoviesSearch", "status": "queued"} for _ in range(11)]
        self.assertIn("11 searches queued", T.command_guard(self.arrs(), 10))
        self.assertIsNone(T.command_guard(self.arrs(), 20))
        self.radarr.command_list = [{"name": "Backup", "status": "started"}]
        self.assertIn("running Backup", T.command_guard(self.arrs()))
        self.radarr.command_list = [{"name": "MoviesSearch", "status": "completed"} for _ in range(50)]
        self.assertIsNone(T.command_guard(self.arrs(), 10))

    def test_queue_status_is_enough_under_the_limit(self):
        self.radarr.queue = [F.qrec(i, f"M.{i}.1080p.x264-G") for i in range(3)]
        calls = []
        real = self.radarr.get
        with mock.patch.object(self.radarr, "get", side_effect=lambda p: calls.append(p) or real(p)), \
                mock.patch.object(T, "host_guards", lambda m, s: []):
            self.assertIsNone(T.sweep_guards(self.model, self.arrs(), self.sw()))
        self.assertIn("/queue/status", calls)
        self.assertFalse([c for c in calls if c.startswith("/queue?")])

    def test_over_the_limit_counts_a_pack_once(self):
        # 30 queue rows, but one season pack: 1 download. /queue/status says 30, the exact count says 1
        self.sonarr.queue = [dict(F.qrec(i, "Show.S01.1080p.x264-G"), downloadId="PACK") for i in range(30)]
        with mock.patch.object(T, "host_guards", lambda m, s: []):
            self.assertIsNone(T.sweep_guards(self.model, self.arrs(), self.sw()))
            self.sonarr.queue = [dict(F.qrec(i, f"Show.S01E{i}.x264-G"), downloadId=f"D{i}") for i in range(30)]
            self.assertIn("30 downloads queued", T.sweep_guards(self.model, self.arrs(), self.sw()))

    def test_wait_on_queue_errors_is_opt_in(self):
        self.radarr.queue = [dict(F.qrec(1, "M.1080p.x264-G"), trackedDownloadStatus="error")]
        with mock.patch.object(T, "host_guards", lambda m, s: []):
            self.assertIsNone(T.sweep_guards(self.model, self.arrs(), self.sw()))
            self.assertIn("queue has errors", T.sweep_guards(self.model, self.arrs(),
                                                             self.sw(wait_on_queue_errors=True)))

    def test_already_queued_targets(self):
        self.radarr.queue = [dict(F.qrec(1, "M.1080p.x264-G"), movieId=2)]
        self.sonarr.queue = [dict(F.qrec(2, "S.S01E01.x264-G"), seriesId=3, seasonNumber=1)]
        self.assertEqual(T.queued_targets(self.arrs()), {("radarr", 2, ""), ("sonarr", 3, 1)})


# ---------------------------------------------------------------- queue-clean holds while the download client is down
class QueueCleanHealthHold(F.QueueClean):
    def test_download_client_error_holds_removals(self):
        self.radarr.queue = [F.blocked(1, "Caution: Found executable file with extension: '.exe'")]
        self.radarr.health = [DL_DOWN]
        rc, out = self.run_clean(apply=True)
        self.assertEqual(rc, 0, out)
        self.assertEqual([w for w in self.radarr.writes if w[0] == "DELETE"], [])
        row = self.report()["rows"][0]
        self.assertFalse(row["act"])
        self.assertIn("download client unhealthy", row["held"])
        self.radarr.health = []
        self.run_clean(apply=True)
        self.assertEqual(len([w for w in self.radarr.writes if w[0] == "DELETE"]), 1)

    def test_unreadable_health_holds_too(self):
        self.radarr.queue = [F.blocked(1, "Caution: Found executable file with extension: '.exe'")]
        real = self.radarr.get

        def get(p):
            if p == "/health":
                raise OSError("timed out")
            return real(p)
        with mock.patch.object(self.radarr, "get", side_effect=get):
            self.run_clean(apply=True)
        self.assertEqual([w for w in self.radarr.writes if w[0] == "DELETE"], [])


# ---------------------------------------------------------------- lint rules
class Lint(RV.Base):
    def lint(self, n="sonarr", app="sonarr", cli=None):
        return T.lint_instance(self.model, n, app, cli or getattr(self, app), time.time())

    def test_recycle_bin_in_the_usenet_folder_is_danger(self):
        # the owner's own case: two libraries recycled into /data/usenet/incomplete/
        self.sonarr.mm["recycleBin"] = "/data/usenet/incomplete/"
        self.sonarr.mm["recycleBinCleanupDays"] = 7
        f, _ = self.lint()
        self.assertIn(("danger", "recycle-bin"), checks(f))

    def test_recycle_bin_under_a_remote_path_mapping(self):
        self.sonarr.mm["recycleBin"] = "/stuff/sab/trash"
        self.sonarr.remotepathmapping = [{"localPath": "/stuff/sab/"}]
        self.assertIn(("danger", "recycle-bin"), checks(self.lint()[0]))

    def test_recycle_bin_in_a_root_folder_is_danger_and_empty_warns(self):
        self.sonarr.mm["recycleBin"] = "/tv/.recycle"
        self.sonarr.rootfolder = [{"path": "/tv", "accessible": True}]
        self.assertIn(("danger", "recycle-bin"), checks(self.lint()[0]))
        self.sonarr.mm["recycleBin"] = ""
        self.assertIn(("warn", "recycle-bin"), checks(self.lint()[0]))
        self.sonarr.mm["recycleBin"] = "/data/recycle/sonarr/"
        self.assertNotIn("recycle-bin", [c for _, c in checks(self.lint()[0])])

    def test_trailing_space_in_a_folder_format(self):
        self.sonarr.naming.update(seriesFolderFormat="{Series TitleYear} ")
        f, _ = self.lint()
        self.assertIn(("warn", "naming-space"), checks(f))
        self.sonarr.naming.update(seriesFolderFormat="{Series TitleYear}")
        self.assertNotIn("naming-space", [c for _, c in checks(self.lint()[0])])

    def test_release_profile_that_ignores_x265_is_flagged(self):
        self.sonarr.releaseprofile = [{"id": 1, "name": "no hevc", "enabled": True, "ignored": ["x265"],
                                       "required": []}]
        f, _ = self.lint()
        rp = [x for x in f if x["check"] == "release-profile"]
        self.assertTrue(rp, f)
        self.assertIn("no hevc", rp[0]["msg"])
        self.sonarr.releaseprofile[0]["enabled"] = False
        self.assertFalse([x for x in self.lint()[0] if x["check"] == "release-profile"])

    def test_dangerous_download_and_list_settings(self):
        self.sonarr.config_downloadclient = {"enableCompletedDownloadHandling": False, "autoRedownloadFailed": False}
        self.sonarr.config_importlist = {"listSyncLevel": "keepAndDelete"}
        self.sonarr.importlist = [{"id": 1, "name": "trakt"}]
        c = checks(self.lint()[0])
        self.assertIn(("danger", "completed-handling"), c)
        self.assertIn(("warn", "redownload"), c)
        self.assertIn(("danger", "import-list-sync"), c)

    def test_inaccessible_root_folder_unmapped_and_unused_tag(self):
        self.sonarr.rootfolder = [{"path": "/tv", "accessible": False,
                                   "unmappedFolders": [{"name": "Old Show (1999)"}]}]
        self.sonarr.tag_detail = [{"id": 1, "label": "huntarr-missing", "seriesIds": []},
                                  {"id": 2, "label": "kids", "seriesIds": [3]}]
        f, s = self.lint()
        c = checks(f)
        self.assertIn(("danger", "root-folder"), c)
        self.assertIn(("info", "unmapped-folders"), c)
        self.assertEqual([x["msg"] for x in f if x["check"] == "unused-tag"],
                         ["tag 'huntarr-missing' is used by nothing"])
        self.assertEqual(s["unmapped"], 1)

    def test_stuck_task(self):
        old = iso(time.time() - 10 * 3600)
        self.sonarr.system_task = [{"name": "RssSync", "interval": 15, "lastExecution": old},
                                   {"name": "Backup", "interval": 10080, "lastExecution": old}]
        f = [x for x in self.lint()[0] if x["check"] == "stuck-task"]
        self.assertEqual(len(f), 1)
        self.assertIn("RssSync", f[0]["msg"])

    def test_reject_blocklisted_hashes_is_one_finding_per_library(self):
        def ix(name, on):
            return {"name": f"{name} (Prowlarr)", "protocol": "torrent", "enableRss": True,
                    "fields": [{"name": "rejectBlocklistedTorrentHashesWhileGrabbing", "value": on},
                               {"name": "apiKey", "value": "SECRET"}]}
        self.sonarr.indexers = [ix("A", False), ix("B", False), ix("C", True)]
        f = [x for x in self.lint()[0] if x["check"] == "indexer-blocklist"]
        self.assertEqual(len(f), 1)
        self.assertIn("2 indexers: A, B", f[0]["msg"])
        self.assertNotIn("SECRET", json.dumps(self.lint()))

    def test_cutoff_score_above_reach(self):
        p = self.radarr.profiles[0]
        p.update(upgradeAllowed=True, cutoffFormatScore=999999)
        f = [x for x in self.lint("radarr", "radarr")[0] if x["check"] == "cutoff-score"]
        self.assertTrue(f)


# ---------------------------------------------------------------- sibling drift
class Drift(unittest.TestCase):
    def test_three_differing_settings_give_three_rows(self):
        base = {"recycleBinCleanupDays": 7, "copyUsingHardlinks": True, "rssSyncInterval": 30, "x": 1}
        insts = {"a": {"app": "radarr", "settings": dict(base)},
                 "b": {"app": "radarr", "settings": dict(base)},
                 "c": {"app": "radarr", "settings": dict(base, recycleBinCleanupDays=0, copyUsingHardlinks=False,
                                                         rssSyncInterval=60)},
                 "s": {"app": "sonarr", "settings": dict(base, x=2)}}
        rows = T.sibling_drift(insts)
        self.assertEqual(sorted(r["key"] for r in rows), ["copyUsingHardlinks", "recycleBinCleanupDays",
                                                           "rssSyncInterval"])
        self.assertTrue(all(list(r["outliers"]) == ["c"] for r in rows))

    def test_baseline_overrides_the_majority(self):
        insts = {n: {"app": "radarr", "settings": {"rssSyncInterval": v}} for n, v in (("a", 30), ("b", 30), ("c", 60))}
        rows = T.sibling_drift(insts, {"radarr": {"rssSyncInterval": 60}})
        self.assertEqual(rows[0]["outliers"], {"a": 30, "b": 30})


# ---------------------------------------------------------------- Prowlarr
class FakeProwlarr:
    def __init__(self, data):
        self.data = data

    def get(self, path):
        return json.loads(json.dumps(self.data.get(path.split("?")[0], [])))


def cats(*ids):
    return {"categories": [{"id": i, "subCategories": []} for i in ids]}


class Prowlarr(unittest.TestCase):
    def setUp(self):
        now = time.time()
        self.now = now
        self.p = FakeProwlarr({
            "/health": [{"source": "IndexerNoDefinitionCheck", "type": "error",
                         "message": "Indexers have no definition and will not work: Dead. Please remove"}],
            "/tag": [{"id": 1, "label": "video"}, {"id": 2, "label": "music"}],
            "/indexer": [{"id": 1, "name": "Movies", "enable": True, "tags": [1], "capabilities": cats(2000)},
                         {"id": 2, "name": "TV", "enable": True, "tags": [1], "capabilities": cats(5000)},
                         {"id": 3, "name": "Music", "enable": True, "tags": [2], "capabilities": cats(3000)},
                         {"id": 4, "name": "Dead", "enable": True, "tags": [1], "capabilities": cats(2000, 5000)},
                         {"id": 5, "name": "Off", "enable": False, "tags": [1], "capabilities": cats(2000)}],
            "/applications": [
                {"id": 1, "name": "Radarr", "implementation": "Radarr", "syncLevel": "fullSync", "tags": [1],
                 "fields": [{"name": "baseUrl", "value": "http://h:7878"}, {"name": "apiKey", "value": "APPKEY"},
                            {"name": "syncCategories", "value": [2000]}]},
                {"id": 2, "name": "Books", "implementation": "Readarr", "syncLevel": "addOnly", "tags": [],
                 "fields": [{"name": "baseUrl", "value": "http://h:8787"}, {"name": "apiKey", "value": "APPKEY"}]}],
            "/indexerstatus": [{"indexerId": 1, "initialFailure": iso(now - 20 * 3600),
                                "disabledTill": iso(now + 3600)}],
        })
        self.radarr = T.MemArr("radarr", version="6.4.4")
        self.radarr.indexers = [{"name": "Dead (Prowlarr)"}, {"name": "Off (Prowlarr)"}, {"name": "Gone (Prowlarr)"},
                                {"name": "Local"}]

    def report(self):
        return T.prowlarr_report(self.p, {"radarr": (self.radarr, "radarr", "http://h:7878/api/v3")}, 6, self.now)

    def test_findings(self):
        F_, summ = self.report()
        msgs = {f["check"]: f["msg"] for f in F_}
        self.assertIn("Dead has no definition and is enabled", msgs["prowlarr-definition"])
        self.assertIn("Movies has been failing for 20 h", msgs["prowlarr-failing"])
        # TV is 5000-only: Radarr syncs 2000, so it is not "missing"; Off is disabled, so not missing or extra
        self.assertEqual(msgs["prowlarr-missing"], "radarr lacks Movies that Prowlarr should sync")
        self.assertEqual(msgs["prowlarr-extra"], "radarr has Gone that Prowlarr no longer syncs to it")
        self.assertIn("Local", msgs["prowlarr-local"])
        self.assertIn("Books sync level is addOnly", msgs["prowlarr-sync"])
        leak = [f["msg"] for f in F_ if f["check"] == "prowlarr-tags"]
        self.assertTrue(any(m.startswith("Movies is tagged video") and m.endswith("Books") for m in leak), leak)

    def test_no_app_key_is_kept(self):
        self.assertNotIn("APPKEY", json.dumps(self.report(), default=str))


# ---------------------------------------------------------------- file loss, the fleet command
class Fleet(RV.Base):
    def setUp(self):
        super().setUp()
        self.disc = mock.patch.object(T, "discover", lambda m: {})
        self.disc.start()
        self.addCleanup(self.disc.stop)

    def missing(self, k, hours_ago=1):
        t = iso(time.time() - hours_ago * 3600)
        return [{"eventType": "episodeFileDeleted", "date": t, "data": {"reason": "MissingFromDisk"},
                 "series": {"title": "Parenthood"}} for _ in range(k)]

    def fleet(self):
        rc, out = self.run_cmd(T.cmd_fleet)
        with open(T.state_path(self.model, "fleet.json")) as fh:
            return rc, out, json.load(fh)

    def test_file_loss_alarm_fires_once(self):
        self.sonarr.history = self.missing(30)
        rc, out, rep = self.fleet()
        self.assertEqual(rc, 1, out)
        self.assertIn(("danger", "file-loss"), checks(rep["instances"]["sonarr"]["findings"]))
        self.assertIn("1 new", out.splitlines()[-1])
        rc, out, _ = self.fleet()
        self.assertEqual(rc, 0, out)                 # same problem: no second alert
        self.assertIn("0 new", out.splitlines()[-1])

    def test_a_lidarr_no_longer_found_stays_in_the_report(self):
        """1.3.0 (171e): the check itself keeps it, with what it last found there (other_arrs_not_found)"""
        self.fleet()
        p = T.state_path(self.model, "fleet.json")
        with open(p) as fh:
            rep = json.load(fh)
        rep["instances"]["lidarr"] = {"app": "lidarr", "read_only": True, "version": "2.9", "health": [], "settings": {},
                                      "findings": [T.finding("info", "naming", "renaming is off")]}
        with open(p, "w") as fh:
            json.dump(rep, fh)
        for _ in range(2):                           # and on the next run too
            _rc, _out, rep = self.fleet()
            self.assertEqual({c for _s, c in checks(rep["instances"]["lidarr"]["findings"])}, {"not-found", "naming", "not-checked"})

    def test_an_address_in_a_health_line_is_masked(self):
        real = self.sonarr.get

        def get(path, *a, **k):
            if path == "/health":
                return [{"source": "IndexerStatusCheck", "type": "warning", "message": "failed: https://ix.example/get/madeupkey"}]
            return real(path, *a, **k)
        with mock.patch.object(self.sonarr, "get", get):
            _, _, rep = self.fleet()
        self.assertEqual([h["message"] for h in rep["instances"]["sonarr"]["health"]], ["failed: https://ix.example/[address hidden]"])

    def test_old_losses_are_only_info(self):
        self.sonarr.history = self.missing(30, hours_ago=48)
        rc, out, rep = self.fleet()
        self.assertEqual(rc, 0, out)
        self.assertIn(("info", "file-loss"), checks(rep["instances"]["sonarr"]["findings"]))

    def failing(self, cli, *paths):
        """cli answers those paths with an error from here on"""
        real = cli.get

        def get(p):
            if p.split("?")[0] in paths:
                raise RuntimeError(f"GET {p}: HTTP 503 ")
            return real(p)
        patch = mock.patch.object(cli, "get", side_effect=get)
        patch.start()
        self.addCleanup(patch.stop)
        return patch

    def test_a_setting_that_could_not_be_read_keeps_its_finding(self):
        """1.2.10 (S10-3): one slow answer is not "solved", and the next good one is not new."""
        self.sonarr.mm["recycleBin"] = "/data/usenet/incomplete/"             # serious, so it has an alert too
        rc, out, first = self.fleet()
        self.assertEqual(rc, 1, out)
        had = [f for f in first["instances"]["sonarr"]["findings"] if f["check"] == "recycle-bin"]
        self.assertTrue(had)
        patch = self.failing(self.sonarr, "/config/mediamanagement")
        rc, out, rep = self.fleet()
        r = rep["instances"]["sonarr"]
        self.assertEqual([f for f in r["findings"] if f["check"] == "recycle-bin"], had)
        said = [f["msg"] for f in r["findings"] if f["check"] == "not-checked"]
        self.assertEqual(said, ["not checked: Media Management settings. What the last check found there is kept"])
        self.assertEqual(rc, 0, out)
        self.assertGreater(S.fleet_open_count(out.splitlines()[-1]), 0)        # the open alert stays open
        self.assertEqual(r["settings"], first["instances"]["sonarr"]["settings"])
        patch.stop()
        rc, out, rep = self.fleet()
        self.assertEqual((rc, rep["new"]), (0, []), out)
        self.assertNotIn("not-checked", [f["check"] for f in rep["instances"]["sonarr"]["findings"]])

    def test_a_setting_that_was_read_and_is_fine_is_gone(self):
        self.sonarr.mm["recycleBin"] = "/data/usenet/incomplete/"
        self.fleet()
        self.sonarr.mm["recycleBin"] = "/data/recycle/sonarr/"
        self.failing(self.sonarr, "/config/naming", "/tag/detail")             # these say nothing about the bin
        _, out, rep = self.fleet()
        fs = rep["instances"]["sonarr"]["findings"]
        self.assertNotIn("recycle-bin", [f["check"] for f in fs])
        self.assertIn("not checked: naming, tags", [f["msg"] for f in fs])

    def test_a_setting_not_read_is_no_difference_between_libraries(self):
        def drift(rep):
            return sorted(d["key"] for d in rep["drift"])
        before = drift(self.fleet()[2])
        self.failing(self.radarr, "/config/mediamanagement")
        self.assertEqual(drift(self.fleet()[2]), before)

    def test_what_an_app_address_lacks_is_not_a_failed_read(self):
        for err, noted in (("GET /tag/detail: HTTP 404 ", False), ("GET /tag/detail: HTTP 404 <html>", True),
                           ("timed out", True)):
            missed = {}
            cli = mock.Mock(get=mock.Mock(side_effect=RuntimeError(err)))
            self.assertEqual(T.read_noted(cli, "/tag/detail", [], missed), [])
            self.assertEqual(bool(missed), noted, err)
        for path, default, got, noted in (("/tag/detail", [], [], False), ("/tag/detail", [], {"x": 1}, True),
                                          ("/tag/detail", [], None, True), ("/config/naming", {}, {}, True)):
            missed = {}
            T.read_noted(mock.Mock(get=lambda p, g=got: g), path, default, missed)
            self.assertEqual(bool(missed), noted, (path, got))

    def test_no_backup_list_in_this_version_is_not_no_backups(self):
        fs = [f["check"] for f in self.fleet()[2]["instances"]["sonarr"]["findings"]]      # MemArr answers it with a 404
        self.assertFalse({"backup-age", "not-checked"} & set(fs), fs)

    def test_download_clients_not_read_are_not_none(self):
        self.sonarr.delayprofile = [{"id": 1, "preferredProtocol": "usenet", "enableUsenet": True, "enableTorrent": True}]
        self.sonarr.download_clients = [{"enable": True, "protocol": "usenet"}]
        self.failing(self.sonarr, "/downloadclient")
        self.assertNotIn("delay-profile", [f["check"] for f in self.fleet()[2]["instances"]["sonarr"]["findings"]])

    def test_an_alert_behind_a_failed_read_is_held(self):
        """Prowlarr not read: what it had alerted on is neither solved nor new when it is back"""
        dead = T.finding("danger", "prowlarr-definition", "Dead has no definition and is enabled")

        def run(report):
            with mock.patch.object(T, "prowlarr_client", lambda m, d: (object(), "prowlarr")), \
                    mock.patch.object(T, "prowlarr_report", report), \
                    mock.patch.object(T, "indexer_health", lambda *a: {"error": "skipped"}):
                return self.fleet()

        def down(*a):
            raise RuntimeError("timed out")
        self.assertEqual(run(lambda *a: ([dead], {"apps": 0}))[0], 1)
        rc, out, _ = run(down)
        self.assertEqual(rc, 0, out)
        self.assertIn("\nNOT CHECKED: prowlarr\n", out)
        rc, out, _ = run(lambda *a: ([dead], {"apps": 0}))
        self.assertEqual(rc, 0, out)
        self.assertNotIn("NOT CHECKED", out)
        run(lambda *a: ([], {"apps": 0}))
        self.assertNotIn("NOT CHECKED", run(down)[1])                          # solved before: nothing is held

    def test_an_alert_on_another_app_is_held_while_it_is_not_read(self):
        """1.2.10 (S10-3): Lidarr restarting, or one settings block of it, closed its open alert as solved"""
        answers = {"/system/status": {"appName": "Lidarr", "version": "2.0"}, "/health": [],
                   "/config/naming": {"id": 1, "renameTracks": True},
                   "/config/mediamanagement": {"id": 1, "recycleBin": "/data/usenet/bin"}}      # serious: it alerts
        broken = set()

        def get(p):
            if p in broken:
                raise RuntimeError("HTTP 503")
            return answers[p]
        disc = {"lidarr": ("http://lidarr:8686/api/v3", "k")}
        real = T.other_arrs

        def bins(rep):
            return [f for f in rep["instances"]["lidarr"]["findings"] if f["check"] == "recycle-bin"]
        with mock.patch.object(T, "discover", lambda m: disc), mock.patch.object(
                T, "other_arrs", lambda *a, **kw: real(*a, make_client=lambda *b: types.SimpleNamespace(get=get), **kw)):
            rc, out, first = self.fleet()
            self.assertEqual((rc, len(bins(first))), (1, 1), out)
            for gone in ("/system/status", "/config/mediamanagement"):
                with self.subTest(gone=gone):
                    broken.add(gone)
                    rc, out, rep = self.fleet()
                    self.assertEqual((rc, bins(rep)), (0, bins(first)), out)
                    self.assertIn("not-checked", [f["check"] for f in rep["instances"]["lidarr"]["findings"]])
                    self.assertGreater(S.fleet_open_count(out.splitlines()[-1]), 0)      # the open alert stays open
                    broken.clear()
                    rc, out, rep = self.fleet()
                    self.assertEqual((rc, rep["new"]), (0, []), out)
            answers["/config/mediamanagement"]["recycleBin"] = "/data/recycle/lidarr"
            self.assertEqual(bins(self.fleet()[2]), [])                                  # read, and fine: gone
            answers["/config/mediamanagement"] = {}
            self.assertEqual(bins(self.fleet()[2]), [])                                  # no answer is not "no bin"

    def test_fleet_writes_nothing_and_reads_protected_ones(self):
        self.sonarr.health = [DL_DOWN]
        rc, out, rep = self.fleet()
        self.assertEqual(rc, 1)
        self.assertIn("radarr-archive", rep["instances"])
        for a in (self.radarr, self.sonarr, self.disney):
            self.assertEqual(a.writes, [])
        self.assertTrue(out.splitlines()[-1].startswith("FLEET:"))

    def test_qbittorrent_and_prowlarr_both_set_up(self):
        """1.0.7 fix: the qBittorrent part reused fs (the fleet settings) for its findings, so Prowlarr's part then
        read fs["failing_hours"] from a list: "list indices must be integers or slices, not str"."""
        self.model.c["qbit"] = {"url": "http://qbit.example:8080"}
        cl = mock.Mock()
        cl.preferences.return_value = {}
        cl.get.return_value = {}
        snap = {"ok": True, "version": "v5", "connection_status": "connected", "clients": {"qbit": cl},
                "arr_clients": {}}
        seen = {}

        def report(pcli, bases, hours, now_ts):
            seen["hours"] = hours
            return [], {"apps": 0}

        with mock.patch.object(T, "qbit_snapshot", lambda m, c: snap), \
                mock.patch.object(T, "qbit_ids", lambda m: ["qbit"]), \
                mock.patch.object(T, "qbit_lint", lambda *a: [T.finding("warn", "qbit-x", "a qBittorrent finding")]), \
                mock.patch.object(T, "prowlarr_client", lambda m, d: (object(), "prowlarr")), \
                mock.patch.object(T, "prowlarr_report", report), \
                mock.patch.object(T, "indexer_health", lambda *a: {"error": "skipped"}):
            rc, out, rep = self.fleet()
        self.assertEqual(seen.get("hours"), T.fleet_settings(self.model)["failing_hours"])
        self.assertNotIn("error", {k: v for k, v in rep["prowlarr"].items() if k != "indexer_health"}, rep["prowlarr"])
        self.assertEqual(rep["prowlarr"]["name"], "prowlarr")
        self.assertIn("qbit-x", [f["check"] for f in rep["qbit"]["findings"]])

    def test_doctor_fleet_dispatches(self):
        with mock.patch.object(T, "cmd_fleet", return_value=0) as m, mock.patch.object(T, "Model"), \
                redirect_stdout(io.StringIO()):
            try:
                T.main(["--config", I.CONFIG, "doctor", "--fleet"])
            except SystemExit:
                pass
        self.assertTrue(m.called)


# ---------------------------------------------------------------- history rollup
class History(RV.Base):
    def test_two_audits_two_lines_and_rotation(self):
        self.sonarr.wanted_cutoff = 7
        files = [{"codec": "x265", "group": "Silence", "size": 1e9}, {"codec": "x264", "group": "X", "size": 2e9}]
        for _ in range(2):
            T.history_rollup(self.model, "sonarr", "sonarr", self.sonarr, files, [1], [{"monitored": True}])
        d = T.state_path(self.model, "history")
        month = [f for f in os.listdir(d)]
        self.assertEqual(len(month), 1)
        with open(os.path.join(d, month[0])) as fh:
            lines = [json.loads(x) for x in fh]
        self.assertEqual(len(lines), 2)
        self.assertEqual((lines[0]["files"], lines[0]["cutoff_unmet"], lines[0]["misscored"]), (2, 7, 1))
        for i in range(20):
            open(os.path.join(d, f"2020-{i % 12 + 1:02d}.jsonl" if i < 12 else f"2021-{i - 11:02d}.jsonl"), "w").close()
        T.history_rollup(self.model, "sonarr", "sonarr", self.sonarr, files, [], [])
        self.assertEqual(len(os.listdir(d)), T.HISTORY_KEEP_MONTHS)
        self.assertIn(month[0], os.listdir(d))


    def test_no_free_space_is_a_reading_and_no_reading_is_not(self):
        for roots, want in (([{"freeSpace": 0, "accessible": True}], 0), ([{"freeSpace": None}], None), ([], None),
                            ([{"freeSpace": 0, "accessible": False}], None), ([{"freeSpace": 5}, {"freeSpace": 9}], 9)):
            with mock.patch.object(T, "_safe_get", lambda cli, path, d, r=roots: r if path == "/rootfolder" else d):
                line = T.history_rollup(self.model, "sonarr", "sonarr", self.sonarr, [], [], [])
            self.assertEqual(line["free_bytes"], want, roots)

    def test_the_disks_total_size(self):
        """1.1.8: kept beside the free space, from the row that holds the root folder, and only when it is that disk"""
        roots = [{"path": "/data/tv", "freeSpace": 5e12, "accessible": True}]
        rows = [{"path": "/", "freeSpace": 1e11, "totalSpace": 2e11}]
        real = [{"path": "/", "freeSpace": 5.30e9, "totalSpace": 39996882944}]                     # a real Sonarr 4.0.20's list
        full = real + [{"path": "/config", "freeSpace": 5.49e9, "totalSpace": 245107195904},      # and a real Radarr's
                       {"path": "/data", "freeSpace": 5.49e9 + 90000, "totalSpace": 245107195904}]
        low = [dict(roots[0], freeSpace=5.49e9)]
        for root, disks, want in ((low[0], real, None), (low[0], full, 245107195904),
                                  (low[0], full[:1] + [dict(full[2], freeSpace=7e9)], None),     # not that disk's free space
                                  (dict(low[0], path="/"), [dict(real[0], freeSpace=5.49e9)], 39996882944)):
            with mock.patch.object(T, "_safe_get", lambda cli, path, d, k=disks: k):
                self.assertEqual(T.root_total_bytes(self.sonarr, root), want, disks)
        for disks, want in ((rows + [{"path": "/data", "freeSpace": 5e12, "totalSpace": 4e13}], 4e13), (rows, None),
                            ([], None), (None, None), ([{"path": "/data", "freeSpace": 5e12}], None),
                            (rows + [{"path": "/dat", "freeSpace": 5e12, "totalSpace": 4e13}], None)):
            with mock.patch.object(T, "_safe_get", lambda cli, path, d, k=disks: roots if path == "/rootfolder" else
                                   k if path == "/diskspace" else d):
                line = T.history_rollup(self.model, "sonarr", "sonarr", self.sonarr, [], [], [])
            self.assertEqual(line["total_bytes"], want, disks)


# ---------------------------------------------------------------- config validation
class FleetConfig(unittest.TestCase):
    def model_with(self, **extra):
        c = RV.load(I.CONFIG)
        c.update(extra)
        tmp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, tmp, True)
        p = os.path.join(tmp, "c.json")
        I.wjson(p, c)
        return T.Model(config_path=p, need_overlay=False)

    def test_fleet_and_prowlarr_blocks(self):
        self.model_with(fleet={"file_loss_alarm": 5, "skip": ["x"]}, prowlarr={"url": "http://p:9696",
                                                                             "api_key_env": "P"})
        for bad in ({"fleet": {"file_los_alarm": 5}}, {"prowlarr": {"url": "http://p", "api_key": "inline"}}):
            with redirect_stdout(io.StringIO()), self.assertRaises((T.Abort, SystemExit), msg=bad):
                self.model_with(**bad)


# ---------------------------------------------------------------- service: fleet job, page, checklist, seeding
class ServiceFleet(C.ServiceBase):
    def test_fleet_alert_on_new_problem(self):
        svc = self.service(jobs={"fleet": {"every_hours": 6}}, rcs={"fleet": 1})
        svc.runner.lines = {"fleet": ["FLEET: 1 danger, 0 warning(s), 0 health error(s) on 2 instance(s), 1 new"]}
        svc.run_job("fleet")
        self.assertIn("Optimizearr: App problems", self.sent)

    def test_fleet_page_and_status_health(self):
        svc = self.service()
        rep = {"at": "2026-12-05T10:00:00", "unreachable": [], "drift": [{"app": "radarr", "key": "rss",
                                                                          "majority": 30, "outliers": {"b": 60}}],
               "instances": {"a": {"app": "radarr", "version": "6", "health": [DL_DOWN],
                                   "findings": [{"sev": "danger", "check": "recycle-bin", "msg": "<b>x</b>",
                                                 "fix": "f"}]}},
               "prowlarr": {"name": "p", "health": [], "findings": []}}
        I.wjson(os.path.join(svc.state_dir, "fleet.json"), rep)
        page = S.render_fleet(svc.report("fleet"))
        self.assertIn("recycle-bin", page)
        self.assertIn("&lt;b&gt;x&lt;/b&gt;", page)
        self.assertNotIn("<b>x</b>", page)
        st = svc.status()
        self.assertEqual(st["fleet"]["rows"][0]["health_errors"], ["DownloadClientStatusCheck"])
        self.assertIn("<b>Radarr/Sonarr health errors and dangers</b> <b class=tn>2</b>", S.render(st))   # Broken now
        self.assertIn("href='/fix?area=health&amp;lib='>Open →</a>", S.render(st))     # 1.1.2: every library
        self.assertIsNone(S.clean_report("fleet", "junk"))
        self.assertEqual(S.clean_report("fleet", {"instances": {"a": {"findings": "x"}}})["instances"]["a"]["findings"],
                         [])

    def test_checklist(self):
        st = self.service().status()
        cl = {x[0]: x[1] for x in st["checklist"]}
        self.assertTrue(cl["config edited"])
        self.assertFalse(cl["sweep enabled"])
        self.assertIn("Setup and Plan and apply are theirs to do", S.render(st))
        self.assertNotIn("Continue setup", S.render(st))

    def test_no_job_failed_alerts_while_the_config_is_seeded(self):
        self.cfg["_seeded_by"] = "first start"
        svc = self.service(jobs={"audit": {"at": "04:00"}}, rcs={"audit": 2})
        svc.run_job("audit")
        self.assertEqual(self.sent, [])
        self.assertTrue(svc.config_unedited())


class Seed(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.tmp, True)

    def xml(self, rel, name):
        d = os.path.join(self.tmp, "appdata", rel)
        os.makedirs(d)
        with open(os.path.join(d, "config.xml"), "w") as fh:
            fh.write(f"<Config><InstanceName>{name}</InstanceName><Port>1</Port><ApiKey>SECRETKEY</ApiKey></Config>")

    def test_local_seed_lists_arrs_as_protect_and_never_overwrites(self):
        self.xml("binhex-radarr", "Radarr")
        self.xml("binhex-sonarr-kids", "Sonarr")
        self.xml("binhex-prowlarr/prowlarr", "Prowlarr")
        self.xml("tv-thing", "Sonarr")
        cfgp = os.path.join(self.tmp, "config", "instances.json")
        with redirect_stdout(io.StringIO()):
            S.seed_config(cfgp, os.path.join(self.tmp, "appdata"))
        with open(cfgp) as fh:
            text = fh.read()
        c = json.loads(text)
        self.assertNotIn("SECRETKEY", text)
        self.assertEqual(c["connection"]["method"], "local")
        self.assertEqual({n: (i["app"], i["mode"]) for n, i in c["instances"].items()},
                         {"binhex-radarr": ("radarr", "protect"), "binhex-sonarr-kids": ("sonarr", "protect"),
                          "tv-thing": ("sonarr", "protect")})
        # each carries the example's settings, ready for when it is managed; one primary per app
        for n, i in c["instances"].items():
            self.assertIn("features", i, n)
            self.assertEqual(i["score_profiles"], [], n)
        self.assertTrue(c["instances"]["binhex-radarr"].get("primary"))
        self.assertEqual([n for n, i in c["instances"].items() if i["app"] == "sonarr" and i.get("primary")],
                         ["binhex-sonarr-kids"])
        self.assertTrue(c["_seeded_by"])
        with open(cfgp, "w") as fh:
            fh.write("{}")
        with redirect_stdout(io.StringIO()):
            S.seed_config(cfgp, os.path.join(self.tmp, "appdata"))
        with open(cfgp) as fh:
            self.assertEqual(fh.read(), "{}")

    def test_seed_fills_in_the_guard_paths_it_can_see(self):
        run = os.path.join(self.tmp, "run")
        os.makedirs(run)
        with open(os.path.join(run, "docker.pid"), "w") as fh:
            fh.write("1")
        md = os.path.join(self.tmp, "mdstat")
        with open(md, "w") as fh:
            fh.write("sbName=/boot/config/super.dat\nmdResyncPos=0\nmdResync=0\n")
        got = S.seed_guard_paths(run=run, cache=os.path.join(self.tmp, "nocache"), mdstat=md)
        self.assertEqual(got, {"mover_pid": os.path.join(run, "mover.pid"), "mdstat": md})   # no cache mount
        linux = os.path.join(self.tmp, "linux-mdstat")
        with open(linux, "w") as fh:
            fh.write("Personalities : [raid1]\nunused devices: <none>\n")         # Linux md, not Unraid
        empty = os.path.join(self.tmp, "empty-run")
        os.makedirs(empty)
        self.assertEqual(S.seed_guard_paths(run=empty, cache=os.path.join(self.tmp, "nocache"), mdstat=linux), {})
        real = os.stat
        with mock.patch.object(S.os, "stat", lambda p, *a, **k: real(p) if p != self.tmp else
                               os.stat_result((0o40755, 0, real("/").st_dev + 1) + (0,) * 7)):
            self.assertEqual(S.seed_guard_paths(run=empty, cache=self.tmp, mdstat=linux), {"cache_pool": self.tmp})

    def test_no_appdata_gives_the_example(self):
        cfgp = os.path.join(self.tmp, "instances.json")
        with redirect_stdout(io.StringIO()):
            S.seed_config(cfgp, os.path.join(self.tmp, "nope"))
        with open(cfgp) as fh:
            c = json.load(fh)
        self.assertEqual(sorted(c["instances"]), ["radarr", "sonarr"])
        self.assertTrue(c["_seeded_by"])


if __name__ == "__main__":
    unittest.main()
