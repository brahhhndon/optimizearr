"""Features: queue-clean, upgrade-report, import-check, trash-watch, batch explain, indexer/search-budget guards,
the suspicious-release format, and their pages. Offline. Run from the tool folder:
python3 -m unittest discover -s tests -v"""
import datetime, http.client, io, json, os, subprocess, sys, unittest, urllib.error
from contextlib import redirect_stdout
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.dirname(HERE))
import _testenv  # noqa: E402,F401  each test starts clean (tests/_testenv.py)
from _scripts import assert_scripts_ok  # noqa: E402  the page script contract (1.1.0)
import arrtool as T  # noqa: E402
import service as S  # noqa: E402
import test_changes as CH  # noqa: E402
import test_integration as I  # noqa: E402
import test_adversarial as RV  # noqa: E402


def utc(**delta):
    return (datetime.datetime.utcnow() + datetime.timedelta(**delta)).strftime("%Y-%m-%dT%H:%M:%SZ")


def qrec(i, title, **kw):
    r = {"id": i, "downloadId": f"D{i}", "title": title, "protocol": "torrent", "status": "downloading",
         "trackedDownloadStatus": "ok", "trackedDownloadState": "downloading", "size": 8e9, "movieId": 1,
         "movie": {"title": f"Movie {i}", "runtime": 120}, "indexer": "PublicIdx"}
    r.update(kw)
    return r


def moving(i):
    """a download that is coming in: it shows that the internet is up"""
    return qrec(i, "Movie.2020.1080p.BluRay.x264-GRP", timeleft="00:10:00", sizeleft=1e9)


def blocked(i, msg, **kw):
    return qrec(i, f"Movie.{i}.2020.1080p.BluRay.x264-GRP", status="completed", trackedDownloadStatus="warning",
                trackedDownloadState="importBlocked", statusMessages=[{"title": "x", "messages": [msg]}], **kw)


class ProfileBeingDeleted(unittest.TestCase):
    """1.3.0 (opt-1000): a title whose profile the library's delete_profiles names is never searched; nor does queue cleaning
    take its downloads off"""

    def setUp(self):
        self.m = T.Model(config_path=I.CONFIG, need_overlay=False)
        self.lib = next(n for n, x in self.m.c["instances"].items() if x.get("app") == "radarr" and x.get("mode") != "protect")
        self.m.c["instances"] = dict(self.m.c["instances"], **{self.lib: dict(self.m.inst(self.lib), delete_profiles=["Old"])})
        self.profiles, self.asked = [{"id": 1, "name": "Old"}, {"id": 2, "name": "New"}], []

    def run_(self, msg="Not an upgrade for existing movie file(s)", profile=1, **kw):
        rec = blocked(1, msg, **kw)
        rec["movie"] = dict(rec["movie"], qualityProfileId=profile, monitored=True)

        def get(p):
            self.asked.append(p.split("?")[0])
            if p.startswith("/queue?"):
                return {"totalRecords": 2, "records": [rec, dict(rec, id=2, downloadId="D2")]}
            if p == "/qualityprofile":
                if isinstance(self.profiles, Exception):
                    raise self.profiles
                return self.profiles
            return []
        cli = type("Cli", (), {"get": staticmethod(get)})()
        return T.queue_clean(self.m, self.lib, cli, "radarr", T.queue_clean_settings(self.m), {}, 1e6, {})[0]

    def test_its_download_stays(self):
        r = self.run_()
        self.assertEqual((r["category"], r["act"]), ("not_upgrade", False))
        self.assertIn("its profile 'Old' is in the library's delete_profiles", r["held"])
        self.assertEqual(self.asked.count("/qualityprofile"), 1)                    # once a run, not once a download
        r = self.run_(profile=2)
        self.assertEqual((r["act"], r.get("held")), (True, None))

    def test_not_known_is_never_fine(self):
        for profiles, profile in ((RuntimeError("down"), 2), ({}, 2), ([], 2), (self.profiles, 9), (self.profiles, None)):
            self.profiles = profiles
            r = self.run_(profile=profile)
            self.assertFalse(r["act"])
            self.assertIn("its profile isn't known", r["held"])

    def test_malware_goes_without_a_new_search(self):
        r = self.run_("Caution: Found executable file with extension: '.exe'")
        self.assertEqual((r["category"], r["act"], r.get("held")), ("malware", True, None))
        self.assertIn("skipRedownload=true", T.queue_delete_path(r, T.queue_clean_settings(self.m), {}))
        r = self.run_("Caution: Found executable file with extension: '.exe'", profile=2)
        self.assertIn("skipRedownload=false", T.queue_delete_path(r, T.queue_clean_settings(self.m), {}))

    def test_without_the_list_nothing_is_asked(self):
        self.m.c["instances"][self.lib]["delete_profiles"] = []
        self.assertTrue(self.run_()["act"])
        self.assertNotIn("/qualityprofile", self.asked)


class Classify(unittest.TestCase):
    def setUp(self):
        self.m = T.Model(config_path=I.CONFIG, need_overlay=False)
        self.cfg = T.queue_clean_settings(self.m)

    def cat(self, recs, app="radarr", cfg=None):
        return T.classify_download(self.m, app, recs, cfg or self.cfg)[0]

    def test_categories(self):
        self.assertEqual(self.cat([blocked(1, "Caution: Found executable file with extension: '.exe'")]), "malware")
        self.assertEqual(self.cat([qrec(2, "Movie.2020.1080p.WEB-DL.x264-GRP.lnk")]), "needs_you")      # its name alone (1.3.0)
        self.assertEqual(self.cat([blocked(3, "Not a Custom Format upgrade for existing movie file(s)")]),
                         "not_upgrade")
        self.assertEqual(self.cat([blocked(4, "No files found are eligible for import")]), "failed_import")
        self.assertEqual(self.cat([blocked(5, "Found matching movie via grab history, but release was matched to "
                                              "movie by ID. Manual Import required.")]), "needs_you")
        self.assertEqual(self.cat([blocked(6, "Something nobody has seen before")]), "needs_you")
        self.assertEqual(self.cat([qrec(7, "Movie.2020.1080p.BluRay.x264-GRP", status="warning",
                                        errorMessage="The download is stalled with no connections")]), "stalled")
        # Usenet never "stalls" this way, and a normal download is left alone
        self.assertIsNone(self.cat([qrec(8, "Movie.2020.1080p.BluRay.x264-GRP", protocol="usenet", status="warning",
                                         errorMessage="stalled")]))
        self.assertIsNone(self.cat([qrec(9, "Movie.2020.1080p.BluRay.x264-GRP")]))

    def test_real_messages_from_the_owners_server(self):
        # texts from Cleanuparr's event log on a live server: Cleanuparr removed the TBA and "unable to
        # determine" ones as failed imports, though Sonarr imports a TBA episode by itself and the other is a real file
        tba = "pride.and.prejudice.2026.s01e06.1080p.web.h264-cakes[EZTVx.to].mkv: Episode has a TBA title and " \
              "recently aired"
        self.assertEqual(self.cat([blocked(1, tba)], "sonarr"), "will_resolve")
        self.assertEqual(self.cat([blocked(2, "Tulsa King S04E06 Racket Club 1080p AMZN WEB-DL DDP5 1 Atmos H 264-FLUX:"
                                              " Unable to determine if file is a sample")], "sonarr"), "needs_you")
        self.assertEqual(self.cat([blocked(3, "Resident Evil (2026) (1080p MA WEB-DL x265 10bit EAC3 Atmos 5.1 Ghost) "
                                              "[QxR]: Not a quality revision upgrade for existing movie file(s)")]),
                         "not_upgrade")
        self.assertEqual(self.cat([blocked(4, "One or more movies expected in this release were not imported or "
                                              "missing"), ]), "needs_you")
        r = blocked(5, "x")
        r["statusMessages"] = [{"title": "t", "messages": [
            "One or more episodes expected in this release were not imported or missing from the release",
            "South Park (1997) - S29E01.mkv: Not a Custom Format upgrade for existing episode file(s). New: [x] (0) "
            "do not improve on Existing: [y] (100)"]}]
        self.assertEqual(self.cat([r], "sonarr"), "not_upgrade")
        self.assertEqual(self.cat([blocked(6, "The Girl with the Dragon Tattoo (2009) Part 1.mkv: File is suspected "
                                              "multi-part file, Radarr doesn't support this")]), "needs_you")
        meta = qrec(7, "Movie.2020.1080p.BluRay.x265-GRP", status="queued",
                    statusMessages=[{"title": "t", "messages": ["qBittorrent is downloading metadata"]}])
        self.assertEqual(self.cat([meta]), "stalled")
        self.assertIsNone(self.cat([qrec(8, "Movie.2020.1080p.BluRay.x265-GRP", status="queued")]))

    def test_fake_pre_air_and_tiny(self):
        ep = {"airDateUtc": utc(days=3)}
        r = qrec(1, "Show.S01E01.1080p.WEB.x264-GRP", added=utc(), episode=ep, series={"title": "Show", "runtime": 45},
                 movie=None)
        self.assertEqual(self.cat([r], "sonarr"), "early")                 # 1.2.11 (128): its date alone is no proof
        fake = dict(r, statusMessages=[{"title": "readme1.mkv", "messages": []}])
        self.assertEqual(self.cat([fake], "sonarr"), "fake")
        r = dict(r, episode={"airDateUtc": utc(days=-1)})
        self.assertIsNone(self.cat([r], "sonarr"))
        tiny = qrec(2, "Movie.2020.1080p.BluRay.x264-GRP", size=150e6)
        self.assertEqual(self.cat([tiny]), "fake")

    def test_slow_only_when_set(self):
        r = qrec(1, "Movie.2020.1080p.BluRay.x264-GRP", timeleft="9.01:00:00")
        self.assertIsNone(self.cat([r]))
        self.assertEqual(self.cat([r], cfg=dict(self.cfg, slow_days=2)), "slow")
        self.assertEqual(T.parse_timeleft("1.02:30:00"), 26.5)
        self.assertIsNone(T.parse_timeleft(None))

    def test_settings_refuse_typos(self):
        self.m.c["queue_clean"] = {"strikez": 1}
        with self.assertRaises(T.Abort):
            T.queue_clean_settings(self.m)
        self.m.c["queue_clean"] = {"categories": {"slow": True, "stale": True}}
        with self.assertRaises(T.Abort):
            T.queue_clean_settings(self.m)

    def test_kept_torrents_are_blocklisted_only_when_remove_failed_is_off_and_usenet_never(self):
        row = {"queue_id": 5, "category": "failed_import", "protocol": "usenet", "indexer": "x", "client": "SAB"}
        for rf in (None, {}, {"SAB": True}, {"Other": False}):
            p = T.queue_delete_path(dict(row), self.cfg, rf)
            self.assertIn("removeFromClient=false&blocklist=false", p, rf)
        # a Usenet download is never blocklisted, even with Remove Failed known to be off (AGENTS.md); nor is one
        # whose protocol isn't known to be a torrent
        r = dict(row)
        self.assertIn("removeFromClient=false&blocklist=false", T.queue_delete_path(r, self.cfg, {"SAB": False}))
        self.assertIn("Usenet", r["not_blocklisted"])
        for proto in ("", None, "Usenet", "unknown"):
            self.assertIn("blocklist=false", T.queue_delete_path(dict(row, protocol=proto), self.cfg, {"SAB": False}))
        # a kept private-tracker torrent follows the same rule
        t = dict(row, protocol="torrent", client="qB")
        cfg = dict(self.cfg, keep_in_client_indexers=["x"])
        self.assertIn("blocklist=false", T.queue_delete_path(dict(t), cfg, {"qB": True}))
        self.assertIn("blocklist=true", T.queue_delete_path(dict(t), cfg, {"qB": False}))
        # removed from the client anyway: blocklisting is fine
        self.assertIn("removeFromClient=true&blocklist=true", T.queue_delete_path(dict(t), self.cfg, {"qB": True}))

    def test_setup_problems_are_not_junk(self):
        # Radarr/Sonarr CompletedDownloadService texts that mean "fix your setup", not "bad release"
        for msg in ("[/downloads/x] is not a valid local path. You may need a Remote Path Mapping.",
                    "Unable to parse download, automatic import is not possible.",
                    "Not enough free space", "Movie file is locked", "Access to the path is denied"):
            self.assertEqual(self.cat([blocked(1, msg)]), "needs_you", msg)
        self.assertEqual(self.cat([blocked(2, "Not a valid video file")]), "failed_import")
        self.assertEqual(self.cat([blocked(3, "Not a Custom Format upgrade for existing movie file(s). AfterRename: "
                                              "[] (0) do not improve on Existing: [x265 Tier 1] (5000) even though "
                                              "BeforeRename: [x265 Tier 1] (5200) did.")]), "needs_you")

    def test_a_rejected_sample_does_not_condemn_the_release(self):
        r = blocked(1, "x")
        r["statusMessages"] = [{"title": "Movie.2020.1080p.mkv", "messages": ["Not enough free space"]},
                               {"title": "Sample/movie-sample.mkv", "messages": ["Sample"]}]
        self.assertEqual(self.cat([r]), "needs_you")
        r["statusMessages"] = [{"title": "Movie.2020.1080p.mkv", "messages": ["Movie file is locked"]},
                               {"title": "other.mkv", "messages": ["Not a valid video file"]}]
        self.assertEqual(self.cat([r]), "needs_you")
        r["statusMessages"] = [{"title": "movie-sample.mkv", "messages": ["Sample"]},
                               {"title": "extra.nfo", "messages": ["No video files"]}]
        self.assertEqual(self.cat([r]), "failed_import")
        # a sample next to a "not an upgrade" main file: still not an upgrade
        r["statusMessages"] = [{"title": "Movie.mkv", "messages": ["Not an upgrade for existing movie file(s)"]},
                               {"title": "sample.mkv", "messages": ["Sample"]}]
        self.assertEqual(self.cat([r]), "not_upgrade")

    def test_one_imported_episode_says_nothing_about_the_rest_of_a_pack(self):
        """with no /manualimport answer (the run's reads are spent) the messages alone decide: only when each says so"""
        done = {"title": "Show.S01E01.mkv", "messages": ["Episode file already imported at 2026-12-01 10:00:00"]}
        sonar = {"title": "Show.S01", "messages": ["One or more episodes expected in this release were not imported or "
                                                   "missing from the release"]}
        other = {"title": "Show.S01E02.mkv", "messages": ["Destination already exists."]}
        for said in ([done, sonar], [done, other], [done]):
            pack = [dict(blocked(i, "x"), statusMessages=said, downloadId="A", episodeId=i) for i in (1, 2)]
            self.assertEqual(self.cat(pack, "sonarr"), "needs_you", said)
        movie = dict(blocked(1, "x"), statusMessages=[done, other])
        self.assertEqual(self.cat([movie]), "needs_you")
        self.assertEqual(self.cat([dict(movie, statusMessages=[done])]), "not_upgrade")

    def test_tracker_addresses_are_not_malware(self):
        self.assertIsNone(self.cat([qrec(1, "Movie 2020 1080p WEB x264 - www.1337x.com")]))
        self.assertIsNone(self.cat([qrec(2, "Movie.2020.1080p.WEB.x264-GRP.js")]))
        r = blocked(3, "Not an upgrade for existing movie file(s)")
        r["statusMessages"][0]["title"] = "Movie.2020.[www.Torrenting.com].mkv"
        self.assertEqual(self.cat([r]), "not_upgrade")
        r["statusMessages"].append({"title": "Movie.2020.1080p.mkv.lnk", "messages": ["x"]})
        self.assertEqual(self.cat([r]), "malware")
        self.assertEqual(self.cat([blocked(4, "Caution: Found potentially dangerous file with extension: .scr")]),
                         "malware")

    def test_a_name_like_a_programs_needs_a_second_sign(self):
        """1.3.0 (C9-3): a good release called The.Bell.Jar was taken out and blocklisted at first sight"""
        for name in ("The.Bell.Jar", "The.Swear.Jar ", "The.Bat", "Movie.2020.1080p.WEB-DL.x264-GRP.exe"):
            with self.subTest(name):
                r = qrec(1, name)
                cat, why = T.classify_download(self.m, "radarr", [r], self.cfg)
                self.assertEqual(cat, "needs_you")
                self.assertIn(f"its name ends in .{name.strip().rsplit('.', 1)[-1]}, like a program's", why)
                r["statusMessages"] = [{"title": name.upper(), "messages": ["Unknown Movie"]}]          # the arr repeats it
                self.assertEqual(self.cat([r]), "needs_you")
                r["statusMessages"].append({"title": "setup.exe", "messages": ["x"]})                      # a file's name
                self.assertEqual(self.cat([r]), "malware")
                r["statusMessages"] = [{"title": name, "messages": ["Caution: Found executable file with extension: '.exe'"]}]
                self.assertEqual(self.cat([r]), "malware")                                                # the arr's own words
        r = qrec(1, "The.Bell.Jar", statusMessages=[{"title": "The.Bell.Jar", "messages": ["x"]}])
        own = dict(self.cfg, malware_globs=T.extra_malware_rx([r".*bell.*"]))                  # your own pattern still counts
        self.assertEqual(self.cat([r], cfg=own), "malware")

    def test_fake_needs_strikes_and_margin(self):
        self.assertTrue(T.QUEUE_CATEGORIES["fake"][2])               # never removed on one look
        ep = {"airDateUtc": utc(hours=36)}                            # a day and a half early: streaming drops do this
        r = qrec(1, "Show.S01E01.1080p.WEB.x264-GRP", added=utc(), episode=ep, series={"title": "Show", "runtime": 45},
                 movie=None)
        self.assertIsNone(self.cat([r], "sonarr"))
        anime = qrec(2, "[Judas] Show - 01 (1080p) [HEVC x265 10bit].mkv", size=55 * 1048576, movie=None,
                     series={"title": "Show", "runtime": 24})
        self.assertIsNone(self.cat([anime], "sonarr"))
        self.assertEqual(self.cat([dict(anime, title="Show.S01E01.1080p.WEB.x264-GRP", size=25 * 1048576)],
                                  "sonarr"), "fake")

    def test_settings_types(self):
        for bad in ({"protected_libraries": "radarr4k"}, {"keep_in_client_indexers": "Priv"},
                    {"max_removals": "25"}, {"strikes": True}, {"remove_from_client": "no"}, {"min_hours": -1}):
            self.m.c["queue_clean"] = bad
            with self.assertRaises(T.Abort, msg=bad):
                T.queue_clean_settings(self.m)

    def test_usenet_data_is_never_deleted(self):
        row = {"queue_id": 5, "category": "failed_import", "protocol": "usenet", "indexer": "x"}
        self.assertIn("removeFromClient=false", T.queue_delete_path(row, self.cfg))
        row["protocol"] = "torrent"
        p = T.queue_delete_path(row, self.cfg)
        self.assertIn("removeFromClient=true", p)
        self.assertIn("blocklist=true", p)
        self.assertIn("skipRedownload=false", p)                      # searched again
        self.assertIn("removeFromClient=false", T.queue_delete_path(row, dict(self.cfg, keep_in_client_indexers=["x"])))
        self.assertIn("skipRedownload=true", T.queue_delete_path(dict(row, category="not_upgrade"), self.cfg))


class QueueClean(RV.Base):
    def setUp(self):
        super().setUp()
        self.model.c["queue_clean"] = {"min_hours": 0}
        self.mark_verified()

    def mark_verified(self):
        """verify passed on exactly this config: 'not an upgrade' removals are allowed"""
        T.write_json_atomic(T.state_path(self.model, "verified.json"), {
            "desired_hash": T.desired_hash(self.model), "instances": sorted(self.model.c["instances"])})

    def run_clean(self, apply=False):
        return self.run_cmd(T.cmd_queue_clean, apply=apply)

    def report(self):
        with open(os.path.join(self.model.state_dir, "queue-clean.json")) as fh:
            return json.load(fh)

    def test_a_spared_early_episode_is_not_counted_by_the_safety_stop(self):
        """1.2.11 (128): the stop itself is as it was; one that stays isn't due"""
        ep = dict(series={"title": "Show", "runtime": 45}, movie=None, movieId=None, seriesId=5)
        for bad, early, want in ((25, 1, (0, 25)), (26, 1, (1, 0)), (24, 1, (0, 24))):
            self.sonarr.writes.clear()
            self.sonarr.queue = [dict(blocked(i, "Caution: Found executable file with extension: '.exe'"), episodeId=i,
                                      episode={"airDateUtc": utc(days=-1)}, **ep) for i in range(1, bad + 1)] + [
                qrec(100 + i, "Show.S01E01.1080p.WEB.x264-GRP", added=utc(), episodeId=100 + i, episode={"airDateUtc": utc(days=5)}, **ep)
                for i in range(early)]
            rc, out = self.run_clean(apply=True)
            gone = [w[1] for w in self.sonarr.writes if w[0] == "DELETE"]
            self.assertEqual((rc, len(gone)), want, (bad, early, out[-600:]))
            self.assertFalse([p for p in gone if p.startswith("/queue/100?")])

    def test_the_preview_says_which_library_it_could_not_read(self):
        """1.2.10"""
        for down, want in (({}, []), ({"radarr": "HTTP 503"}, ["radarr"])):
            self.model.connect_errors = down
            rc, out = self.run_cmd(T.cmd_queue_clean, apply=False, preview=True)
            self.assertEqual(json.loads(out.strip().splitlines()[-1])["unread"], want)
            self.assertEqual(json.loads(out.strip().splitlines()[-1])["cut"], [])
        self.model.connect_errors = {}
        real = T.queue_read
        with mock.patch.object(T, "queue_read", lambda cli, *a, **k: dict(real(cli, *a, **k), **(
                {"totalRecords": 9999} if cli is self.radarr else {}))):
            rc, out = self.run_cmd(T.cmd_queue_clean, apply=False, preview=True)
        self.assertEqual(json.loads(out.strip().splitlines()[-1])["cut"], ["radarr"])

    def test_dry_run_then_apply_with_strikes(self):
        self.radarr.queue = [blocked(1, "Caution: Found executable file with extension: '.exe'"),
                             blocked(2, "Not an upgrade for existing movie file(s)", protocol="usenet"),
                             qrec(3, "Movie.2020.1080p.BluRay.x264-GRP", status="warning",
                                  errorMessage="The download is stalled with no connections"),
                             moving(4)]
        rc, out = self.run_clean()
        self.assertEqual(rc, 0, out)
        self.assertEqual([w for w in self.radarr.writes if w[0] == "DELETE"], [])
        rows = {r["queue_id"]: r for r in self.report()["rows"]}
        self.assertEqual(set(rows), {1, 2, 3})
        self.assertTrue(rows[1]["act"] and rows[2]["act"])
        self.assertFalse(rows[3]["act"])                              # stalled: strike 1 of 3
        self.assertIn("strike 1/3", rows[3]["waiting"])
        self.run_clean()
        rc, out = self.run_clean(apply=True)
        self.assertEqual(rc, 0, out)
        dels = sorted(p for m, p in self.radarr.writes if m == "DELETE")
        self.assertEqual(len(dels), 3, dels)                          # third strike: the stalled one goes too
        # Usenet: kept in the client, so not blocklisted (Remove Failed would delete a "failed" download's data)
        self.assertIn("/queue/2?removeFromClient=false&blocklist=false&skipRedownload=true", dels[1])
        # no qBittorrent block: the torrent's private flag is unknown, so it stays in the client (fails closed)
        self.assertTrue(dels[0].startswith("/queue/1?removeFromClient=false&"), dels[0])
        self.assertIn("skipRedownload=false", dels[0])
        self.assertEqual([r["id"] for r in self.radarr.queue], [4])
        jdir = os.path.join(self.model.state_dir, "journals")
        self.assertTrue(any(f.startswith("queue-clean-") for f in os.listdir(jdir)))
        with open(os.path.join(self.model.state_dir, "queue-strikes.json")) as fh:
            self.assertEqual(json.load(fh), {})                       # gone downloads are forgotten

    def test_a_run_with_an_extra_malware_pattern_writes_its_report(self):
        self.model.c["queue_clean"]["extra_malware_patterns"] = [r"bad\.mkv"]
        self.mark_verified()
        rc, out = self.run_clean()
        self.assertEqual(rc, 0, out)
        self.assertEqual(self.report()["settings"]["extra_malware_patterns"], [r"bad\.mkv"])

    def test_the_preview_lists_what_quiet_hours_only_hold_for_the_schedule(self):
        # the page's own Remove buttons work in quiet hours, so the list their confirm shows does too
        self.radarr.queue = [blocked(1, "Caution: Found executable file with extension: '.exe'")]
        with mock.patch("arrtool.in_quiet_hours", return_value=True):
            self.model.c["queue_clean"]["quiet_hours"] = "00:00-23:59"
            self.mark_verified()
            rc, out = self.run_cmd(T.cmd_queue_clean, apply=False, preview=True)
            self.assertEqual(len(json.loads(out.strip().splitlines()[-1])["preview"]), 1, out)
            self.run_clean()
            self.assertIn("quiet hours", self.report()["rows"][0]["held"])

    def test_a_damaged_strikes_file_counts_as_none(self):
        p = os.path.join(self.model.state_dir, "queue-strikes.json")
        self.radarr.queue = [qrec(3, "Movie.2020.1080p.BluRay.x264-GRP", status="warning",
                                  errorMessage="The download is stalled with no connections"), moving(4)]
        for bad in ([], "x", {"radarr:D3:stalled": 2}):
            T.write_json_atomic(p, bad)
            rc, out = self.run_clean()
            self.assertEqual(rc, 0, out)
            self.assertIn("strike 1/3", self.report()["rows"][0]["waiting"])

    def test_safety_stop_removes_nothing(self):
        self.model.c["queue_clean"]["max_removals"] = 2
        self.radarr.queue = [blocked(i, "Caution: Found executable file with extension: '.exe'") for i in range(1, 5)]
        rc, out = self.run_clean(apply=True)
        self.assertEqual(rc, 1, out)
        self.assertIn("SAFETY STOP", out)
        self.assertEqual([w for w in self.radarr.writes if w[0] == "DELETE"], [])
        self.assertTrue(self.report()["safety_stop"])

    def test_protected_library_is_never_cleaned(self):
        self.disney.queue = [blocked(1, "Caution: Found executable file with extension: '.exe'")]
        rc, out = self.run_clean(apply=True)
        self.assertEqual(rc, 0, out)
        self.assertEqual(self.disney.writes, [])

    def test_protected_library_queue_only_when_named(self):
        self.model.c["queue_clean"]["protected_libraries"] = ["radarr-archive"]
        self.disney.queue = [blocked(1, "Caution: Found executable file with extension: '.exe'")]
        rc, out = self.run_clean(apply=True)
        self.assertEqual(rc, 0, out)
        self.assertEqual([m for m, p in self.disney.writes], ["DELETE"])
        # still nothing else: a format write on that library is refused as before
        cli = T.connect(self.model, queue_clean=True)["radarr-archive"][0]
        with self.assertRaisesRegex(T.Abort, "BLOCKED"):
            cli.put("/qualityprofile/1", {})
        with self.assertRaisesRegex(T.Abort, "BLOCKED"):
            cli.delete("/queue/1?removeFromClient=true&blocklist=true&skipRedownload=false&changeCategory=true")

    def test_strikes_reset_when_a_stalled_download_moves(self):
        r = qrec(3, "Movie.2020.1080p.BluRay.x264-GRP", status="warning", sizeleft=5e9,
                 errorMessage="The download is stalled with no connections")
        self.radarr.queue = [r, moving(4)]
        self.run_clean()
        self.run_clean()
        self.radarr.queue[0]["sizeleft"] = 4e9                        # progress
        self.run_clean()
        self.assertEqual(self.report()["rows"][0]["strikes"], 1)
        rc, out = self.run_clean(apply=True)                         # strike 2: kept
        self.assertEqual([w for w in self.radarr.writes if w[0] == "DELETE"], [])
        self.run_clean(apply=True)                                    # strike 3 since the progress: removed
        self.assertEqual(len([w for w in self.radarr.writes if w[0] == "DELETE"]), 1)

    def test_category_off_is_reported_not_removed(self):
        self.model.c["queue_clean"]["categories"] = {"not_upgrade": False}
        self.radarr.queue = [blocked(2, "Not an upgrade for existing movie file(s)")]
        self.run_clean(apply=True)
        self.assertEqual([w for w in self.radarr.writes if w[0] == "DELETE"], [])
        self.assertEqual(self.report()["rows"][0]["category"], "not_upgrade")

    def test_queue_review_keeps_usenet_data(self):
        self.radarr.queue = [dict(qrec(1, "Fast.Five.2011.1080p.BluRay.x264-NTb", protocol="usenet", size=1e9),
                                  movie={"title": "Fast Five", "qualityProfileId": 1, "runtime": 130,
                                         "originalLanguage": {"name": "English"}})]
        rc, out = self.run_cmd(T.cmd_queue_review, apply=True)
        dels = [p for m, p in self.radarr.writes if m == "DELETE"]
        self.assertTrue(dels, out)
        self.assertTrue(all("removeFromClient=false" in p for p in dels), dels)
        # each removal goes through the client's journal (attempt, then ok / error / unknown, before each send)
        self.assertIsInstance(getattr(self.radarr, "journal", None), T.Journal)

    def test_one_more_than_the_cap_removes_nothing(self):
        self.model.c["queue_clean"]["max_removals"] = 2
        self.radarr.queue = [blocked(i, "Caution: Found executable file with extension: '.exe'") for i in (1, 2, 3)]
        rc, out = self.run_clean(apply=True)
        self.assertEqual((rc, [w for w in self.radarr.writes if w[0] == "DELETE"]), (1, []), out)

    def test_a_client_whose_remove_failed_is_unknown_is_not_blocklisted(self):
        row = {"category": "malware", "protocol": "torrent", "indexer": "x", "queue_id": 1, "client": "qb-new",
               "keep_in_client": "private torrent"}
        qc = {"remove_from_client": True}
        self.assertIn("blocklist=false", T.queue_delete_path(row, qc, {"qb": False}))
        self.assertIn("blocklist=true", T.queue_delete_path(dict(row, client="qb"), qc, {"qb": False}))


class Upgrades(RV.Base):
    def hist(self):
        prof, sev, ntb = ("Fast.Five.2011.1080p.BluRay.x265-Prof", "Fast.Five.2011.1080p.BluRay.x265-SEV",
                          "Fast.Five.2011.1080p.BluRay.x264-NTb")
        mv = {"title": "Fast Five"}
        h = []
        for k, (old, new) in enumerate(((ntb, sev), (sev, prof), (prof, ntb))):
            h.append({"eventType": "movieFileDeleted", "movieId": 1, "date": utc(days=-10 + k * 3, minutes=-1),
                      "sourceTitle": old + ".mkv", "data": {"reason": "Upgrade"}, "movie": mv})
            h.append({"eventType": "downloadFolderImported", "movieId": 1, "date": utc(days=-10 + k * 3),
                      "sourceTitle": new, "movie": mv})
        h.append({"eventType": "downloadFolderImported", "movieId": 2, "date": utc(days=-2),
                  "sourceTitle": "Hacksaw.Ridge.2016.1080p.BluRay.x265-Silence", "movie": {"title": "Hacksaw Ridge"}})
        return h

    def test_ledger_flags_loops_and_downgrades(self):
        self.radarr.history = self.hist()
        rows, items = T.upgrade_ledger(self.model, "radarr", self.radarr, "radarr", 30)
        self.assertEqual([r["change"] for r in rows if r["key"] == 1], ["up", "up", "down"])
        self.assertEqual([r["change"] for r in rows if r["key"] == 2], ["new"])
        (it,) = items
        self.assertEqual(it["title"], "Fast Five")
        self.assertEqual(len(it["flags"]), 3, it["flags"])          # 3 imports, score down, x265 -> x264
        rc, out = self.run_cmd(T.cmd_upgrade_report, days=30, loop_min=3)
        self.assertEqual(rc, 1, out)
        with open(os.path.join(self.model.state_dir, "upgrades.json")) as fh:
            rep = json.load(fh)
        r = rep["instances"]["radarr"]
        self.assertEqual(r["counts"], {"up": 2, "down": 1, "new": 1})
        self.assertEqual(self.radarr.writes, [])

    def test_tool_scores_both_copies_as_files(self):
        # no score recorded by the arr: the replaced one was a file on disk, so it is scored with its file name (a
        # listed x264 file you own lists 'x264 kept'), not as a release title with its extension stripped. 1.1.2 (70):
        # the new copy is a file on disk too, so it is scored as one: the same release reads "same", never "down"
        mv = {"title": "Fast Five"}
        self.radarr.history = [
            {"eventType": "movieFileDeleted", "movieId": 1, "date": utc(days=-3, minutes=-1), "movie": mv,
             "data": {"reason": "Upgrade"}, "sourceTitle": "/m/Fast Five (2011)/Fast Five (2011) [Bluray-1080p][x264]-NTb.mkv"},
            {"eventType": "downloadFolderImported", "movieId": 1, "date": utc(days=-3), "movie": mv,
             "sourceTitle": "Fast.Five.2011.1080p.BluRay.x264-NTb"}]
        rows, _ = T.upgrade_ledger(self.model, "radarr", self.radarr, "radarr", 30)
        (r,) = rows
        self.assertEqual(r["by"], "tool")
        R = T.Builder(self.model, "radarr").build()
        kept = R["scores"][T.FILE_MARKER_KEPT_CF]
        as_release = sum(R["scores"].get(c, 0) for c in T.evaluate(list(R["cfs"].values()),
                                                                    "Fast.Five.2011.1080p.BluRay.x264-NTb", "radarr"))
        self.assertEqual(r["score"] - as_release, kept)
        self.assertEqual(r["old_score"], r["score"])
        self.assertEqual(r["change"], "same")

    def test_uses_the_arrs_recorded_scores(self):
        # the deleted record names the renamed file; the arr's own score (size formats included) is the truth
        mv = {"title": "The Tomorrow War"}
        self.radarr.history = [
            {"eventType": "downloadFolderImported", "movieId": 3, "date": utc(days=-2), "movie": mv,
             "sourceTitle": "The.Tomorrow.War.2021.PROPER.1080p.WEB.H264-NAISU", "customFormatScore": 2550,
             "customFormats": [{"name": "Large x264 (Tier 2)"}, {"name": "x264 Tier 2"}]},
            {"eventType": "movieFileDeleted", "movieId": 3, "date": utc(days=-2), "movie": mv,
             "data": {"reason": "Upgrade"}, "customFormatScore": 2450,
             "sourceTitle": "/m/The Tomorrow War (2021)/The Tomorrow War (2021) [WEBDL-1080p][h264]-LEGACY264.mkv",
             "customFormats": [{"name": "Legacy import x264"}]}]
        rows, items = T.upgrade_ledger(self.model, "radarr", self.radarr, "radarr", 30)
        (r,) = rows
        self.assertEqual((r["score"], r["old_score"], r["change"], r["by"], r["tier"]), (2550, 2450, "up", "arr",
                                                                                         "x264 Tier 2"))
        self.assertEqual(items, [])
        self.assertEqual((r["gained"], r["lost"]), (["Large x264 (Tier 2)", "x264 Tier 2"], ["Legacy import x264"]))

    def test_same_tier_upgrade_lists_the_formats_that_changed(self):
        # no tier either side: the score went up on the audio and source formats, and the page says so
        import service as S
        mv = {"title": "Furious 7"}
        self.radarr.history = [
            {"eventType": "downloadFolderImported", "movieId": 4, "date": utc(days=-1), "movie": mv,
             "sourceTitle": "Furious.Seven.2015.BluRay.1080p.DTS-HD.MA.7.1.x264-ETRG", "customFormatScore": 2585,
             "customFormats": [{"name": "DTS-HD MA"}, {"name": "Bluray"}]},
            {"eventType": "movieFileDeleted", "movieId": 4, "date": utc(days=-1), "movie": mv,
             "data": {"reason": "Upgrade"}, "customFormatScore": 2450,
             "sourceTitle": "/m/Furious 7 (2015)/Furious 7 (2015) [WEBDL-1080p][x264]-LEGACY264.mkv",
             "customFormats": [{"name": "WEB"}]}]
        rows, _ = T.upgrade_ledger(self.model, "radarr", self.radarr, "radarr", 30)
        (r,) = rows
        self.assertEqual((r["tier"], r["old_tier"], r["gained"], r["lost"]),
                         ("(no rank)", "(no rank)", ["Bluray", "DTS-HD MA"], ["WEB"]))
        feed = S.recent_upgrades_feed({"instances": {"radarr": {"recent": rows}}})
        html = S.render_recent_upgrades(feed)
        self.assertIn("+Bluray, +DTS-HD MA, −WEB", html)
        # an older report without the lists still says the tier stayed
        feed[0]["gained"] = feed[0]["lost"] = []
        self.assertIn(">no rank</a>, same rank", S.render_recent_upgrades(feed))     # linked to Help's ranks (1.28)

    def test_alerts_once_per_flag(self):
        self.radarr.history = self.hist()
        rc, out = self.run_cmd(T.cmd_upgrade_report, days=30, loop_min=3)
        self.assertEqual(rc, 1, out)
        rc, out = self.run_cmd(T.cmd_upgrade_report, days=30, loop_min=3)
        self.assertEqual(rc, 0, out)                                 # same titles, same problems: no new alert
        self.assertIn("0 new", out)

    def test_steady_climb_is_not_a_loop(self):
        self.radarr.history = self.hist()[:4]                       # NTb -> SEV -> Prof: two real upgrades
        rows, items = T.upgrade_ledger(self.model, "radarr", self.radarr, "radarr", 30, loop_min=2)
        self.assertFalse(any("imported" in f for it in items for f in it["flags"]), items)

    def test_quiet_history_passes(self):
        self.radarr.history = self.hist()[-1:]
        rc, out = self.run_cmd(T.cmd_upgrade_report, days=30, loop_min=3)
        self.assertEqual(rc, 0, out)
        self.assertIn("no loops or downgrades", out)


class ImportCheck(RV.Base):
    def test_file_problems(self):
        q = {"quality": {"quality": {"resolution": 1080}}}
        ok = dict(q, size=8e9, mediaInfo={"runTime": "2:00:00", "audioCodec": "EAC3", "audioChannels": 6,
                                          "resolution": "1920x800"})
        self.assertEqual(T.file_problems(ok, 120, "radarr"), [])
        short = dict(ok, mediaInfo=dict(ok["mediaInfo"], runTime="0:12:00"))
        self.assertIn("cut short", T.file_problems(short, 120, "radarr")[0])
        mute = dict(ok, mediaInfo=dict(ok["mediaInfo"], audioCodec="", audioChannels=0))
        self.assertEqual(T.file_problems(mute, 120, "radarr"), ["no audio track"])
        thin = dict(ok, size=300e6)
        self.assertIn("Mbit/s", T.file_problems(thin, 120, "radarr")[0])
        sd = dict(ok, mediaInfo=dict(ok["mediaInfo"], resolution="720x480"))
        self.assertIn("labeled 1080p", T.file_problems(sd, 120, "radarr")[0])
        self.assertEqual(T.file_problems({"size": 1}, 120, "radarr"), [])   # not analyzed: nothing to say

    def test_command_writes_report(self):
        f = self.radarr.files[0]
        f["mediaInfo"] = dict(f["mediaInfo"], runTime="0:05:00")
        rc, out = self.run_cmd(T.cmd_import_check, days=0)
        self.assertEqual(rc, 0, out)
        with open(os.path.join(self.model.state_dir, "import-check.json")) as fh:
            rep = json.load(fh)
        self.assertEqual([r["title"] for r in rep["instances"]["radarr"]["rows"]], ["Fast Five"])
        self.assertEqual(self.radarr.writes, [])


class TrashWatch(RV.Base):
    def fetch(self, lq, tiers=()):
        def get(url):
            name = url.rsplit("/", 1)[1][:-5]
            if name == "lq":
                return json.dumps({"specifications": [
                    {"name": g, "implementation": "ReleaseGroupSpecification", "negate": False} for g in lq] + [
                    {"name": "Not this", "implementation": "ReleaseTitleSpecification", "negate": False}]}).encode()
            if name == "hd-bluray-tier-01":
                return json.dumps({"specifications": [
                    {"name": g, "implementation": "ReleaseGroupSpecification", "negate": False} for g in tiers]}).encode()
            raise urllib.error.HTTPError(url, 404, "nf", {}, None)
        return get

    def test_report_and_new_since_last_run(self):
        lq = self.model.d["lq_groups"][0]
        tiered = self.model.d["x264_groups"]["br1"][0] if "br1" in self.model.d["x264_groups"] else \
            next(iter(self.model.d["x264_groups"].values()))[0]
        orig = T.fetch_url
        T.fetch_url = self.fetch([lq, "ZZBADGROUP", tiered], ["ZZGOODGROUP"])
        try:
            rc, out = self.run_cmd(T.cmd_trash_watch)
            with open(os.path.join(self.model.state_dir, "trash-watch.json")) as fh:
                rep = json.load(fh)
            kinds = {r["group"]: r["kind"] for r in rep["rows"]}
            self.assertEqual(kinds.get("ZZBADGROUP"), "new_lq")
            self.assertEqual(kinds.get("ZZGOODGROUP"), "unknown_tier")
            self.assertEqual(kinds.get(tiered), "conflict")
            self.assertNotIn(lq, kinds)                                 # already LQ for you
            self.assertEqual(rc, 0, out)                                # first run: nothing to compare with
            rc, out = self.run_cmd(T.cmd_trash_watch)
            self.assertEqual(rc, 0, out)
            T.fetch_url = self.fetch([lq, "ZZBADGROUP", "ZZNEWER", tiered], ["ZZGOODGROUP"])
            rc, out = self.run_cmd(T.cmd_trash_watch)
            self.assertEqual(rc, 1, out)
            self.assertIn("ZZNEWER", out)
        finally:
            T.fetch_url = orig

    def test_an_outage_keeps_the_differences(self):
        """1.3.0 (F11-2): with a changed condition kept from an earlier run, a run that read nothing said "nothing new" and
        lost every difference; one list that failed lost its own rows"""
        def files(rx):
            def get(url):
                app, name = url.split("/json/")[1].split("/cf/")
                specs = {"lq": [{"name": "ZZBAD", "implementation": "ReleaseGroupSpecification", "negate": False}],
                         "upscaled": [{"name": "Upscaled", "implementation": "ReleaseTitleSpecification", "negate": False,
                                       "fields": {"value": rx}}]}.get(name[:-5])
                if specs is None:
                    raise urllib.error.HTTPError(url, 404, "nf", {}, None)
                return json.dumps({"specifications": specs}).encode()
            return get

        def no_lq(url):
            if url.endswith("/lq.json"):
                raise OSError("no network")
            return files("b")(url)

        def down(url):
            raise OSError("no network")

        def rep():
            with open(os.path.join(self.model.state_dir, "trash-watch.json")) as fh:
                return json.load(fh)

        def kinds():
            return {r["group"]: r["kind"] for r in rep()["rows"] if r["kind"] in ("new_lq", "regex_changed")}
        want = {"ZZBAD": "new_lq", "radarr/upscaled: Upscaled": "regex_changed", "sonarr/upscaled: Upscaled": "regex_changed"}
        for fetch in (files("a"), files("b"), no_lq):
            with mock.patch.object(T, "fetch_url", fetch):
                rc, out = self.run_cmd(T.cmd_trash_watch)
        self.assertEqual((rc, kinds()), (0, want), out)
        self.assertIn("radarr/lq: no network (compared as last read)", rep()["notes"])
        before = rep()
        with mock.patch.object(T, "fetch_url", down), self.assertRaisesRegex(T.Abort, "could not read"):
            self.run_cmd(T.cmd_trash_watch)
        self.assertEqual(rep(), before)

    def test_unreachable_lists_stop(self):
        orig = T.fetch_url

        def down(url):
            raise OSError("no network")
        T.fetch_url = down
        try:
            with self.assertRaisesRegex(T.Abort, "could not read"):
                self.run_cmd(T.cmd_trash_watch)
        finally:
            T.fetch_url = orig


class BatchExplain(RV.Base):
    def test_offline_bench_and_fixtures(self):
        titles = ["Movie.2019.1080p.BluRay.x265-Prof", "Movie.2019.1080p.WEB-DL.DDP5.1.H.264-NTb",
                  "Movie.2019.1080p.WEB-DL.x264-NTb.exe"]
        rc, out = self.run_cmd(T.cmd_explain, title=titles, json=True, offline=True, fixtures=False, titles_file=None)
        self.assertEqual(rc, 0, out)
        res = json.loads(out.strip().splitlines()[-1])
        tiers = {r["title"]: {x["instance"]: x["expected"]["tier"] for x in r["instances"]} for r in res["results"]}
        self.assertEqual(tiers[titles[0]]["radarr"], "x265 Prof")
        self.assertIn("Suspicious release (block)",
                      next(x for x in res["results"][2]["instances"] if x["instance"] == "radarr")["expected"]["formats"])
        fx = res["fixtures"]["radarr"]
        self.assertEqual(fx[0], {"t": titles[0], "must": ["x265 Bluray source (name at the end)", "x265 Prof"]})
        self.assertEqual(self.radarr.writes, [])
        rc, out = self.run_cmd(T.cmd_explain, title=titles[:1], json=False, offline=True, fixtures=True,
                               titles_file=None)
        self.assertIn('"t": "Movie.2019.1080p.BluRay.x265-Prof"', out)

    def test_cli_parses_many_titles_and_a_dash(self):
        buf = io.StringIO()
        with redirect_stdout(buf):
            rc = T.main(["--config", I.CONFIG, "--overlay", self.overlay, "explain", "--offline", "--json",
                         "--title=-Movie.2019.1080p.BluRay.x265-Prof", "--title", "Movie.2019.1080p.BluRay.x265-SEV"])
        self.assertEqual(rc, 0)
        self.assertEqual(len(json.loads(buf.getvalue().splitlines()[-1])["results"]), 2)


class SweepBudget(unittest.TestCase):
    def test_indexer_backoff(self):
        mem = T.MemArr("radarr")
        mem.indexers = [{"id": i, "name": f"i{i}", "enableAutomaticSearch": True} for i in (1, 2, 3)]
        mem.indexer_status = [{"indexerId": 1, "disabledTill": utc(hours=2)}]
        cl = {"radarr": (mem, "radarr", "5")}
        self.assertIsNone(T.indexer_guard(cl))                        # 1 of 3 is fine
        mem.indexer_status.append({"indexerId": 2, "disabledTill": utc(hours=1)})
        self.assertIn("2 of 3 indexers backing off", T.indexer_guard(cl))
        mem.indexer_status[1]["disabledTill"] = utc(hours=-1)           # its backoff ended
        self.assertIsNone(T.indexer_guard(cl))

        class Broken:
            def get(self, path):
                raise RuntimeError("HTTP 500")
        self.assertIn("cannot read", T.indexer_guard({"x": (Broken(), "radarr", "5")}))

    def test_daily_search_cap(self):
        m = T.Model(config_path=I.CONFIG, need_overlay=False)
        sw = dict(m.c["sweep"], max_searches_per_day=2, indexer_guard=False, max_queue=99)
        t = T.time.time()
        state = {"radarr:1:": t - 10, "radarr:2:": t - 20, "radarr:3:": t - 90000, "_repair_since": t}
        self.assertIn("2 searches in the last 24 h", T.sweep_guards(m, {}, sw, state))
        state.pop("radarr:2:")
        self.assertIsNone(T.sweep_guards(m, {}, sw, state))


class Pages(CH.Base):
    req = CH.Pages.req
    origin = CH.Pages.origin

    def setUp(self):
        super().setUp()
        self.srv = S.make_server(self.svc, 0, "127.0.0.1")
        self.port = self.srv.server_address[1]
        _testenv.serve(self.srv)

    def tearDown(self):
        self.srv.shutdown()
        self.srv.server_close()
        super().tearDown()

    def write(self, name, obj):
        os.makedirs(self.cfg["state_dir"], exist_ok=True)
        I.wjson(os.path.join(self.cfg["state_dir"], name), obj)

    def test_empty_pages(self):
        for p in ("/queue", "/upgrades", "/trash", "/mismatches"):
            code, body, _ = self.req("GET", p)
            self.assertEqual(code, 200, p)
            self.assertIn(b"no", body.lower())
            assert_scripts_ok(self, body)
        self.assertEqual(self.req("GET", "/api/queue")[1], b"null")

    def test_queue_page(self):
        row = {"instance": "radarr", "queue_id": 1, "downloadId": "D", "title": "<b>X</b>", "release": "X.exe",
               "protocol": "torrent", "indexer": "", "category": "malware", "detail": "exe", "strikes": 1,
               "act": True, "waiting": ""}
        self.write("queue-clean.json", {"at": "t", "applied": False, "settings": {"categories": {"malware": True}},
                                        "rows": [row], "safety_stop": []})
        body = self.req("GET", "/queue")[1]
        self.assertIn(b"&lt;b&gt;X", body)
        self.assertIn(b"queue-clean --apply", body)
        self.assertIn(b"1 download would be removed", body)

    def test_upgrades_and_trash_pages(self):
        self.write("upgrades.json", {"at": "t", "days": 30, "instances": {"radarr": {
            "imports": 3, "counts": {"up": 2, "down": 1}, "score_gain": 500, "moves": [["a -> b", 2]],
            "flagged": [{"title": "Fast Five", "flags": ["score went down"], "chain": [
                {"date": "2026-12-01", "release": "R", "tier": "x265 Prof", "score": 5200}]}]}}})
        body = self.req("GET", "/upgrades")[1]
        self.assertIn(b"Fast Five", body)
        self.assertIn("+250</b> points per upgrade".encode(), body)               # 500 over 2 upgrades
        self.write("trash-watch.json", {"at": "t", "notes": [], "rows": [
            {"group": "ZZBAD", "trash": ["radarr/lq"], "ours": [], "kind": "new_lq", "note": "n", "new": True},
            {"group": "ZZGOOD", "trash": ["radarr/hd-bluray-tier-02"], "ours": [], "kind": "unknown_tier",
             "note": "n", "new": False}]})
        body = self.req("GET", "/trash")[1]
        # 1.1.2: TRaSH only reads; each row links to the Ladder's Move a release group form, its rank filled in
        self.assertIn(b"group=ZZBAD&amp;tier=lq", body)
        self.assertIn(b"group=ZZGOOD&amp;tier=t2", body)
        self.write("import-check.json", {"at": "t", "instances": {"radarr": {"checked": 3, "no_mediainfo": 0, "rows": [
            {"title": "Fast Five", "season": None, "file": "f.mkv", "problems": ["no audio track"]}]}}})
        body = self.req("GET", "/mismatches")[1]
        # fixed on To fix, which has the buttons; the line says To fix's count, and the report's only when it
        # differs (P0, B1; review 4 D4: each number once)
        self.assertIn(b"<h2>Also on To fix</h2>", body)
        self.assertNotIn(b"lists 1 file that looks broken", body)
        self.assertIn(b"</a>: <b>1</b> to look at", body)
        self.assertIn(b"href='/fix?area=import'", body)

    def test_batch_explain_page(self):
        seen = []
        out = {"results": [{"title": "A", "instances": [{"instance": "radarr", "app": "radarr",
                                                          "expected": {"tier": "x265 Prof", "score": 5200,
                                                                       "formats": ["x265 Prof"]}}]}],
               "fixtures": {"radarr": [{"t": "A", "must": ["x265 Prof"]}]}}
        self.svc.explain_runner = lambda a: seen.append(a) or subprocess.CompletedProcess(a, 0, json.dumps(out), "")
        code, body, _ = self.req("GET", "/explain?titles=A%0AB&offline=1")
        self.assertEqual(code, 200)
        self.assertIn(b"x265 Prof", body)
        self.assertIn("--offline", seen[0])
        self.assertEqual([x for x in seen[0] if x.startswith("--title=")], ["--title=A", "--title=B"])
        self.assertEqual(self.req("GET", "/explain?titles=" + "%0A".join(["x"] * 51))[0], 400)

    def test_queue_clean_job_applies_only_when_asked(self):
        run, self.runner.args = self.runner.run, []

        def spy(name, args, log, should_abort=lambda: False):
            self.runner.args.append(args)
            return run(name, args, log, should_abort)
        self.runner.run = spy
        self.svc.svc["jobs"]["queue-clean"] = {"every_hours": 0.5}
        self.svc.run_job("queue-clean")
        self.assertNotIn("--apply", self.runner.args[-1])
        self.svc.svc["jobs"]["queue-clean"]["apply"] = True
        self.svc.run_job("queue-clean")
        self.assertNotIn("--apply", self.runner.args[-1])             # no passing verify yet: report only
        self.svc.jobs["verify"] = {"rc": 0, "passed": "2026-12-04T03:30:00"}
        self.svc.run_job("queue-clean")
        self.assertEqual(self.runner.args[-1][-1], "--apply")
        with self.assertRaises(ValueError):
            S.service_config({"service": {"jobs": {"audit": {"apply": True}}}})
        with self.assertRaises(ValueError):
            S.service_config({"service": {"jobs": {"queue-clean": {"apply": "yes"}}}})

    def test_report_jobs_alert_on_rc1(self):
        self.runner.lines = {
            "upgrade-report": ["x", "UPGRADE REPORT: 2 title(s) looping or downgraded, 1 new"],
            "trash-watch": ["TRASH WATCH: 1 new since the last run, 3 difference(s) in all"],
            "queue-clean": ["  REMOVE [malware] report: STOP: x", "",
                            "SAFETY STOP (nothing removed there): radarr: 40 downloads would go (limit 25)",
                            "QUEUE CLEAN: 0 download(s) removed, 0 waiting on strikes, 0 need you"]}
        for job, key in (("upgrade-report", "upgrade loops"), ("trash-watch", "TRaSH lists changed"),
                         ("queue-clean", "queue clean safety stop")):
            self.runner.rcs[job] = 1
            self.sent.clear()
            self.svc.alerts.clear()
            self.svc.run_job(job)
            self.assertTrue(any(S.alert_title(key) in x for x in self.sent), (key, self.sent))
        self.assertEqual(self.svc.jobs["queue-clean"]["summary"][:12], "QUEUE CLEAN:")

    def test_a_crash_is_a_failure_not_a_finding(self):
        self.runner.lines = {j: ["Traceback (most recent call last):", "RuntimeError: HTTP 500"]
                             for j in ("upgrade-report", "trash-watch", "queue-clean")}
        for job in ("upgrade-report", "trash-watch", "queue-clean"):
            for rc in (1, 3):
                self.runner.rcs[job] = rc
                self.sent.clear()
                self.svc.alerts.clear()
                self.svc.run_job(job)
                # the title is the job failing, in words, not the report's own alert
                want = "Optimizearr: " + S.alert_title(f"job failed: {job}")
                self.assertTrue(self.sent and all(x == want for x in self.sent), (job, rc, self.sent))

    def test_bad_config_reload_pauses_removals(self):
        self.svc.svc["jobs"]["queue-clean"] = {"every_hours": 0.5, "apply": True}
        self.svc.jobs["verify"] = {"rc": 0, "passed": "2026-12-04T03:30:00"}
        self.assertIsNone(self.svc.queue_apply_hold())
        with open(self.svc.config_path, "w") as fh:
            fh.write('{"service": {"jobs": {"queue-clean": {"apply": "false"}}}}')
        self.svc.cfg_mtime = -1
        self.svc._maybe_reload(self.svc.clock())
        self.assertIn("paused", self.svc.queue_apply_hold())
        self.assertTrue(any(S.alert_title("config unreadable") in x for x in self.sent), self.sent)
        run, self.runner.args = self.runner.run, []

        def spy(name, args, log, should_abort=lambda: False):
            self.runner.args.append(args)
            return run(name, args, log, should_abort)
        self.runner.run = spy
        self.svc.run_job("queue-clean")
        self.assertNotIn("--apply", self.runner.args[-1])
        self.assertIn(b"removals paused", self.req("GET", "/queue")[1] if os.path.exists(
            os.path.join(self.cfg["state_dir"], "queue-clean.json")) else b"removals paused")

    def test_removals_pause_while_verify_fails(self):
        self.svc.svc["jobs"]["queue-clean"] = {"every_hours": 0.5, "apply": True}
        self.svc.jobs.pop("verify", None)                             # a new container: no verify yet
        self.assertIn("no passing config check", self.svc.queue_apply_hold())
        self.svc.jobs["verify"] = {"rc": 1, "passed": "2026-12-03T03:30:00"}
        self.assertIn("removals paused: the last config check failed", self.svc.queue_apply_hold())     # 1.1.6 (S2-1)
        self.svc.jobs["verify"] = {"rc": 0, "passed": "2026-12-04T03:30:00"}
        self.assertIsNone(self.svc.queue_apply_hold())

    def test_odd_report_files_do_not_break_pages(self):
        odd = [{}, {"at": "t"}, {"rows": None}, {"instances": {"r": None}}, [1, 2], "x",
               {"rows": [{"category": "brand_new_kind", "act": True}, {"title": None}, 5]},
               {"instances": {"r": {"score_gain": 1.5, "counts": None, "flagged": [{"chain": None, "flags": None}],
                                    "rows": None, "moves": [["a", "b", "c"]], "checked": "<b>"}}},
               {"rows": [{"kind": "unknown_tier", "group": "G", "trash": None}], "notes": None}]
        for o in odd:
            for f, p in (("queue-clean.json", "/queue"), ("upgrades.json", "/upgrades"), ("trash-watch.json", "/trash"),
                         ("import-check.json", "/mismatches")):
                self.write(f, o)
                code, body, _ = self.req("GET", p)
                self.assertEqual(code, 200, (p, o, body[:300]))
                self.assertNotIn(b"of <b>", body)                      # numbers are numbers, never raw HTML
        with open(os.path.join(self.cfg["state_dir"], "queue-clean.json"), "w") as fh:
            fh.write("{not json")
        self.assertEqual(self.req("GET", "/queue")[0], 200)

    def test_trash_stage_picks_the_best_tier(self):
        self.write("trash-watch.json", {"at": "t", "rows": [
            {"group": "MIX", "trash": ["radarr/hd-bluray-tier-03", "radarr/web-tier-01"], "ours": [],
             "kind": "unknown_tier", "note": "n"}]})
        body = self.req("GET", "/trash")[1]
        self.assertIn(b"group=MIX&amp;tier=t1", body)              # the Ladder link, the best tier filled in
        self.assertNotIn(b"tier=t3", body)

    def test_explain_single_title_and_head(self):
        one = {"title": "A", "instances": [{"instance": "radarr", "app": "radarr",
                                             "expected": {"tier": "x265 Prof", "score": 5200, "formats": ["x265 Prof"]},
                                             "live": None}]}
        seen = []
        self.svc.explain_runner = lambda a: seen.append(a) or subprocess.CompletedProcess(a, 0, json.dumps(one), "")
        self.svc.load_model = lambda: (_ for _ in ()).throw(T.Abort("overlay missing"))   # not needed any more
        code, body, _ = self.req("GET", "/explain?titles=A%09tab&offline=1")
        self.assertEqual(code, 200, body[:300])
        self.assertIn(b"x265 Prof", body)
        self.assertIn(b"value=1 checked", body)
        self.assertEqual(seen[0][-2:] if seen[0][-1] == "--offline" else None, ["--title=A tab", "--offline"])
        n = len(seen)
        self.assertEqual(self.req("HEAD", "/explain?titles=A")[0], 405)
        self.assertEqual(len(seen), n)
        self.svc.explain_runner = lambda a: (_ for _ in ()).throw(subprocess.TimeoutExpired(a, 120))
        body = self.req("GET", "/explain?titles=SECRETTITLE")[1]
        self.assertIn(b"timed out", body)
        self.assertNotIn(b"--title=SECRETTITLE", body)


class SuspiciousFormat(unittest.TestCase):
    def test_blocks_executables_and_bait(self):
        m = T.Model(config_path=I.CONFIG, need_overlay=False)
        R = T.Builder(m, "radarr").build()
        cfs = list(R["cfs"].values())
        for t in ("Movie.2024.1080p.WEB-DL.x264-NTb.exe", "Movie 2024 1080p WEB-DL Codec Required",
                  "Movie.2024.1080p.WEB-DL.x264-GRP.lnk"):
            self.assertIn("Suspicious release (block)", T.evaluate(cfs, t, "radarr"), t)
        for t in ("Movie.2024.1080p.WEB-DL.DDP5.1.H.264-NTb", "The.Executive.2024.1080p.WEB-DL.x264-NTb",
                  "Movie.2024.1080p.BluRay.x265-Prof", "The.Bat.1959.1080p.BluRay.x264-GRP",
                  "Show.S02E03.The.Bat.1080p.WEB.h264-GRP", "Movie.2019.SCR.x264-GRP"):
            self.assertNotIn("Suspicious release (block)", T.evaluate(cfs, t, "radarr"), t)
        self.assertEqual(R["scores"]["Suspicious release (block)"], -10000)


if __name__ == "__main__":
    unittest.main()
