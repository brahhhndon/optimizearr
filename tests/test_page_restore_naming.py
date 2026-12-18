"""Restore… on the Backups page, the Naming fix page, and the naming presets (docs/write-gates.md, "Restore and
rename from the page"; docs/naming.md)"""
import json, os, subprocess, sys, tempfile, types, unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import _testenv  # noqa: E402,F401  each test starts clean (tests/_testenv.py)
from _scripts import assert_no_script, assert_scripts_ok  # noqa: E402  the page script contract (1.1.0)
import arrtool as T  # noqa: E402
import service as S  # noqa: E402
import test_access_and_bundle as A  # noqa: E402

FILES = {"sonarr_episode": "{Series Title} S{season:00}E{episode:00} [{MediaInfo VideoCodec}]{-Release Group}",
         "sonarr_daily": "{Series Title} {Air-Date} [{MediaInfo VideoCodec}]{-Release Group}",
         "sonarr_anime": "{Series Title} {absolute:000} [{MediaInfo VideoCodec}]{-Release Group}",
         "radarr_movie": "{Movie CleanTitle} ({Release Year}) [{MediaInfo VideoCodec}]{-Release Group}"}


def fake_model(naming, own=None):
    return types.SimpleNamespace(dec={"naming": naming}, inst=lambda n: {"naming": own} if own else {})


class Presets(unittest.TestCase):
    def test_none_keeps_the_folders(self):
        for nm in (FILES, dict(FILES, preset="none")):
            self.assertNotIn("movieFolderFormat", T.naming_target(fake_model(nm), "radarr", {}))
            self.assertNotIn("seriesFolderFormat", T.naming_target(fake_model(nm), "sonarr", {}))

    def test_each_media_server_gets_its_id_in_the_folder(self):
        want = {"plex": ("{tmdb-{TmdbId}}", "{tvdb-{TvdbId}}"), "jellyfin": ("[tmdbid-{TmdbId}]", "[tvdbid-{TvdbId}]"),
                "emby": ("[tmdb-{TmdbId}]", "[tvdb-{TvdbId}]")}
        for preset, (movie, series) in want.items():
            m = fake_model(dict(FILES, preset=preset))
            self.assertTrue(T.naming_target(m, "radarr", {})["movieFolderFormat"].endswith(movie), preset)
            self.assertTrue(T.naming_target(m, "sonarr", {})["seriesFolderFormat"].endswith(series), preset)
            self.assertNotIn("seasonFolderFormat", T.naming_target(m, "sonarr", {}))    # never changed

    def test_an_explicit_folder_wins_and_an_instance_overrides(self):
        m = fake_model(dict(FILES, preset="plex", radarr_folder="{Movie Title}"), own={"preset": "none"})
        self.assertEqual(T.naming_target(m, "radarr", {}, "x")["movieFolderFormat"], "{Movie Title}")
        m = fake_model(dict(FILES, preset="plex"), own={"preset": "none"})
        self.assertNotIn("movieFolderFormat", T.naming_target(m, "radarr", {}, "x"))

    def test_folder_formats_need_no_codec_but_never_custom_formats(self):
        T.naming_target(fake_model(dict(FILES, radarr_folder="{Movie Title}")), "radarr", {})
        with self.assertRaises(T.Abort):
            T.naming_target(fake_model(dict(FILES, radarr_folder="{Movie Title} {Custom Formats}")), "radarr", {})

    def test_config_check(self):
        self.assertEqual(T.naming_conf_errors(dict(FILES, preset="plex")), [])
        bad = {"preset": "kodi", "radarr_folder": "a/{Movie Title}", "sonarr_series_folder": "{Custom Formats}",
               "radarr_movei": "x"}
        errs = " ".join(T.naming_conf_errors(bad))
        for w in ("preset is one of", "no / or", "Custom Formats", "radarr_movei"):
            self.assertIn(w, errs)
        self.assertIn("radarr_folder", " ".join(T.naming_conf_errors({"radarr_folder": ""}, own=True)))

    def test_example_config_keeps_the_rules(self):
        here = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        with open(os.path.join(here, "config", "instances.example.json")) as fh:
            nm = json.load(fh)["decisions"]["naming"]
        self.assertEqual(T.naming_conf_errors(nm), [])
        self.assertEqual(nm.get("preset", "none"), "none")          # the default moves no folder format
        for k in T.NAMING_FILE_KEYS:
            self.assertNotIn("Custom Format", nm[k])
            self.assertIn("VideoCodec", nm[k])
            self.assertIn("Release Group", nm[k])
        self.assertIn("{Episode CleanTitle:90}", nm["sonarr_episode"])
        self.assertIn("{absolute:000}", nm["sonarr_anime"])
        self.assertIn("AudioCodec", nm["radarr_movie"])
        self.assertIn("VideoDynamicRangeType", nm["radarr_movie"])

    def test_pilot_record_follows_the_format(self):
        with tempfile.TemporaryDirectory() as d:
            m = types.SimpleNamespace(state_dir=d)
            want = {"standardMovieFormat": "a"}
            self.assertIn("no pilot", T.rename_pilot_missing(m, "radarr", want))
            T.rename_pilot_record(m, "radarr", want, {"title": "Dune", "id": 1})
            self.assertIsNone(T.rename_pilot_missing(m, "radarr", want))
            self.assertIn("changed since the pilot", T.rename_pilot_missing(m, "radarr", {"standardMovieFormat": "b"}))
            self.assertIn("no pilot", T.rename_pilot_missing(m, "sonarr", want))


def done(out="", rc=0):
    return subprocess.CompletedProcess([], rc, stdout=out, stderr="")


class RestorePage(A.PageBase):
    write = A.Backups.write

    def ready(self):
        self.start()
        self.svc.sweep_alive = lambda: False      # the test service starts its sweep: idle here
        self.write("pre-apply-20261201-010101", "radarr", A.snap())
        self.write("pre-apply-20261201-010101", "radarr-4k", A.snap(inst="radarr-4k"))    # protected
        self.write("pre-apply-20261201-010101", "sonarr", A.snap(inst="sonarr"))          # a Radarr backup
        self.calls = []

        def runner(argv, timeout):
            self.calls.append(argv)
            return done("radarr: profile HD: 2 scores would go back\n")
        self.svc.act_runner = runner
        return self.html(self.set_password())

    def post(self, h, **form):
        return self.req("POST", S.RESTORE_POST, h, dict({"backup": "pre-apply-20261201-010101", "instance": "radarr"},
                                                         **form))

    def test_needs_a_login(self):
        self.start()
        self.svc.sweep_alive = lambda: False
        self.write("pre-apply-20261201-010101", "radarr", A.snap())
        code, _, h = self.post(self.html())
        self.assertEqual(code, 303)
        self.assertIn("error=", h["Location"])
        self.assertNotIn("page-write", self.svc.queue)

    def test_dry_run_confirm_then_queued(self):
        h = self.ready()
        code, body, hd = self.post(h)
        body = body.decode()
        self.assertEqual(code, 200, body)
        self.assertIn("2 scores would go back", body)
        self.assertIn("name=understood value=1 required", body)
        assert_no_script(self, body)                        # a danger confirm loads no script, not even the page's
        self.assertEqual(hd["Content-Security-Policy"], S.CSP)
        self.assertEqual(len(self.calls), 1)
        argv = self.calls[0]
        self.assertEqual(argv[argv.index("restore"):][2:], ["--only", "radarr"])         # the dry run: no --apply
        self.assertNotIn("page-write", self.svc.queue)
        code, _, hd = self.post(h, confirmed="1")                                         # no tick: refused
        self.assertIn("error=", hd["Location"])
        self.assertNotIn("page-write", self.svc.queue)
        code, _, hd = self.post(h, confirmed="1", understood="1")
        self.assertEqual(code, 303)
        self.assertIn("done=1", hd["Location"])
        self.assertIn("page-write", self.svc.queue)
        args = self.svc.pw_req["args"]
        self.assertEqual(args[0], "restore")
        self.assertEqual(args[2:], ["--only", "radarr", "--apply", "--understood"])
        self.assertTrue(os.path.samefile(args[1], os.path.join(self.svc.state_dir, "pre-apply-20261201-010101")))
        code, _, hd = self.post(h, confirmed="1", understood="1")                         # one at a time
        self.assertIn("error=", hd["Location"])

    def test_refusals(self):
        h = self.ready()
        for form in ({"instance": "radarr-4k"}, {"instance": "sonarr"}, {"backup": "pre-apply-20990101-010101"},
                     {"backup": "../etc"}, {"instance": "nope"}):
            code, _, hd = self.post(h, **form)
            self.assertEqual(code, 303, form)
            self.assertIn("error=", hd["Location"], form)
        self.assertEqual(self.calls, [])                                                  # no dry run even
        with mock.patch.object(self.svc, "sweep_alive", lambda: True):
            self.assertIn("error=", self.post(h)[2]["Location"])
        with mock.patch.object(self.svc, "sweep_lock_held", lambda: 4242):
            self.assertIn("error=", self.post(h)[2]["Location"])
        self.assertEqual(self.calls, [])
        page = self.req("GET", "/backups", h)[1].decode()
        self.assertEqual(page.count("value='radarr-4k'><button"), 0)                     # no button on protect
        self.assertIn("value='radarr'><button class=sm aria-label='Restore radarr from pre-apply-20261201-010101'>Restore…",
                      page)

    def test_cross_origin_refused(self):
        h = self.ready()
        h.pop("Origin")
        self.assertEqual(self.post(h, confirmed="1", understood="1")[0], 403)

    def test_run_records_the_undo(self):
        h = self.ready()
        self.post(h, confirmed="1", understood="1")

        def run(name, args):
            self.assertEqual(name, "page-write")
            os.makedirs(os.path.join(self.svc.state_dir, "pre-restore-20261209-101010"))
            with open(os.path.join(self.svc.state_dir, "pre-restore-20261209-101010", "radarr.json"), "w") as fh:
                json.dump(A.snap(), fh)
            return 0, ["restored radarr"]
        with mock.patch.object(self.svc, "_run_limited", run):
            self.svc.tick()
        self.assertEqual(self.svc.page_write["undo"], {"backup": "pre-restore-20261209-101010", "instance": "radarr"})
        page = self.req("GET", "/backups", h)[1].decode()
        self.assertIn("Undo:", page)
        self.assertIn("value='pre-restore-20261209-101010'", page)

    def test_never_a_job(self):
        self.assertNotIn("page-write", S.RUN_NOW)
        self.assertIn("page-write", S.TURN_ON_NEVER)
        self.assertNotIn("page-write", S.JOB_ORDER)


class NamingPage(A.PageBase):
    def ready(self, login=True):
        self.start()
        self.svc.sweep_alive = lambda: False
        sd = self.svc.state_dir
        os.makedirs(sd, exist_ok=True)
        with open(os.path.join(sd, "rename-plan.json"), "w") as fh:
            json.dump({"made": "2026-12-09T10:00:00", "naming": {"sonarr": {
                "standardEpisodeFormat": ["{Series Title}", "new"],
                "seriesFolderFormat": ["{Series Title}", "{Series Title} {tvdb-{TvdbId}}"]}},
                "order": [{"instance": "sonarr", "id": 1, "title": "Silo", "monitored": True},
                          {"instance": "radarr", "id": 2, "title": "Dune", "monitored": True}]}, fh)
        return self.html(self.set_password()) if login else self.html()

    def act(self, h, **form):
        return self.req("POST", S.NAMING_POST, h, form)

    def test_page_shows_the_steps_and_folders_apart(self):
        h = self.ready()
        body = self.req("GET", "/naming", h)[1].decode()
        for w in ("Preview the renames", "Set the naming format", "Rename one title", "Rename the rest",
                  "Folder format", "new titles only", "After step 2: the pilot uses the new format."):
            self.assertIn(w, body)
        assert_scripts_ok(self, body)
        self.assertNotIn("Rename the next batch", body)                         # no checked pilot yet

    def test_plan_queues_read_only(self):
        h = self.ready()
        code, _, hd = self.act(h, do="plan")
        self.assertEqual(code, 303)
        self.assertEqual(self.svc.pw_req["args"], ["rename-plan"])

    def test_needs_a_login(self):
        h = self.ready(login=False)
        self.assertIn("error=", self.act(h, do="plan")[2]["Location"])
        self.assertNotIn("page-write", self.svc.queue)

    def test_format_and_pilot_confirm_first(self):
        h = self.ready()
        code, body, _ = self.act(h, do="set-format")
        self.assertEqual(code, 200)
        self.assertIn("Set the naming format?", body.decode())
        self.assertNotIn("page-write", self.svc.queue)
        self.act(h, do="set-format", confirmed="1")
        self.assertEqual(self.svc.pw_req["args"], ["rename-apply", "--set-format", "--apply"])
        self.svc.queue.remove("page-write")
        self.svc.pw_req = None
        self.assertIn("error=", self.act(h, do="pilot", i="7", confirmed="1")[2]["Location"])
        self.assertIn("error=", self.act(h, do="pilot", i="x", confirmed="1")[2]["Location"])
        self.assertIn("Rename Silo?", self.act(h, do="pilot", i="0")[1].decode())
        self.act(h, do="pilot", i="0", confirmed="1")
        self.assertEqual(self.svc.pw_req["args"], ["rename-apply", "--pilot=Silo", "--only", "sonarr", "--apply"])

    def test_batch_only_after_the_pilot_was_checked(self):
        h = self.ready()
        self.assertIn("error=", self.act(h, do="batch", limit="10", confirmed="1", understood="1")[2]["Location"])
        self.assertIn("error=", self.act(h, do="pilot-checked", instance="sonarr", understood="1")[2]["Location"])
        want = {"standardEpisodeFormat": "new"}
        m = types.SimpleNamespace(state_dir=self.svc.state_dir)
        T.rename_pilot_record(m, "sonarr", want, {"title": "Silo", "id": 1})
        self.assertIn("error=", self.act(h, do="pilot-checked", instance="sonarr")[2]["Location"])    # no tick
        self.assertIn("error=", self.act(h, do="batch", limit="10", confirmed="1", understood="1")[2]["Location"])
        self.assertIn("done=checked", self.act(h, do="pilot-checked", instance="sonarr", understood="1")[2]["Location"])
        self.assertIn("error=", self.act(h, do="batch", limit="500", confirmed="1", understood="1")[2]["Location"])
        body = self.act(h, do="batch", limit="10")[1].decode()
        self.assertIn("name=understood value=1 required", body)
        self.assertIn("error=", self.act(h, do="batch", limit="10", confirmed="1")[2]["Location"])    # no tick
        self.act(h, do="batch", limit="10", confirmed="1", understood="1")
        self.assertEqual(self.svc.pw_req["args"], ["rename-apply", "--affected", "--limit", "10", "--only", "sonarr",
                                                   "--apply", "--understood"])
        # a new pilot under another format needs a new tick
        self.svc.queue.remove("page-write")
        T.rename_pilot_record(m, "sonarr", {"standardEpisodeFormat": "newer"}, {"title": "Silo", "id": 1})
        self.assertIn("error=", self.act(h, do="batch", limit="10", confirmed="1", understood="1")[2]["Location"])

    def test_refused_under_the_sweep(self):
        h = self.ready()
        with mock.patch.object(self.svc, "sweep_alive", lambda: True):
            self.assertIn("error=", self.act(h, do="set-format", confirmed="1")[2]["Location"])
            self.act(h, do="plan")                                               # rename-plan only reads
            self.assertEqual(self.svc.pw_req["args"], ["rename-plan"])

    def test_apply_waits_for_a_page_write(self):
        h = self.ready()
        self.act(h, do="plan")
        self.assertIn("restore or rename", self.svc.apply_refusal("x"))


if __name__ == "__main__":
    unittest.main()
