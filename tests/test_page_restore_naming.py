"""Restore… on the Backups page, the Naming fix page, and the naming presets (docs/write-gates.md, "Restore and
rename from the page"; docs/naming.md)"""
import json, os, re, subprocess, sys, tempfile, types, unittest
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


class AnimeNames(unittest.TestCase):
    def test_a_new_setup_keeps_languages_and_bit_depth(self):
        """WHO-ANIME-7: both score in the anime pack and were lost with the rename; a config that has a format of its
        own keeps it (nobody is asked to rename again)"""
        with open(os.path.join(S.HERE, "config", "instances.example.json"), encoding="utf-8") as fh:
            nm = json.load(fh)["decisions"]["naming"]
        fmt = T.naming_target(fake_model(nm), "sonarr", {})["animeEpisodeFormat"]
        self.assertIn("{MediaInfo AudioLanguages}", fmt)
        self.assertIn("{MediaInfo VideoBitDepth}bit", fmt)
        self.assertEqual(T.naming_target(fake_model(FILES), "sonarr", {})["animeEpisodeFormat"], FILES["sonarr_anime"])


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

    def test_cancel_goes_back_to_the_undo_list(self):
        # 1.3.0 (U3-4): pressed on All undos, Cancel goes back there; from anywhere else to Undo an apply, as before
        h = self.ready()
        for back, want in (("/undo?type=apply", "/undo?type=apply"), ("//x.example", "/backups"), ("", "/backups")):
            body = self.post(h, back=back)[1].decode()
            self.assertRegex(body, r"<a class=[^>]*href='" + re.escape(want) + "'[^>]*>Cancel")
            self.assertEqual("name='back'" in body, want != "/backups")
        hd = self.post(h, back="/undo", confirmed="1")[2]                                # no tick: refused
        self.assertTrue(hd["Location"].startswith("/undo?error="), hd["Location"])

    def test_dry_run_confirm_then_queued(self):
        h = self.ready()
        code, body, hd = self.post(h)
        body = body.decode()
        self.assertEqual(code, 200, body)
        self.assertIn("2 scores would go back", body)
        self.assertIn("name=understood value=1 required", body)
        at = [body.index(w) for w in ("<b>What happens:</b>", "<b>What stays as it is:</b>", "<b>Undo:</b>", "2 scores would")]
        self.assertEqual(at, sorted(at))                    # 1.3.0 (X11-6): the fixed lines every other confirm has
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

    def after_restart(self):
        self.sent = []
        svc = S.Service(self.cpath, runner=self.runner, clock=self.svc.clock,
                        notifier=lambda t, m: self.sent.append(f"{t}: {m}"))
        self.assertEqual(svc.queue, [])
        svc.tick()
        return svc

    def test_a_restart_before_or_during_a_restore_is_said_and_never_resumed(self):
        h = self.ready()
        self.post(h, confirmed="1", understood="1")
        svc = self.after_restart()
        self.assertIsNone(svc.page_write["rc"])
        self.assertIn("restarted before it began", svc.page_write["summary"])
        self.assertIn(S.PAGE_WRITE_CUT, svc.problems)                      # a To fix row, and one push
        self.assertEqual(len(self.sent), 1, self.sent)
        took = f"pre-restore-{self.svc.clock():%Y%m%d-%H%M%S}"

        def dies(name, args):
            os.makedirs(os.path.join(self.svc.state_dir, took))
            with open(os.path.join(self.svc.state_dir, took, "radarr.json"), "w") as fh:
                json.dump(A.snap(), fh)
            raise KeyboardInterrupt
        with mock.patch.object(self.svc, "_run_limited", dies), self.assertRaises(KeyboardInterrupt):
            self.svc.queue.clear()
            self.svc.run_page_write()
        with open(self.svc.state_path) as fh:
            rec = json.load(fh)["open_writes"]["page-write"]
        self.assertEqual((rec["phase"], set(rec["meta"])), ("writing", {"backup", "instance"}))
        self.assertNotIn("args", rec)
        svc = self.after_restart()
        self.assertEqual(svc.page_write["undo"], {"backup": took, "instance": "radarr"})
        self.assertIn("Restore the same backup again", svc.page_write["summary"])
        self.assertEqual(svc.unfinished["radarr"]["backup"], took)
        self.assertTrue([i for i in svc.fix_items() if "A restore or rename was cut off" in str(i)])

    def cut_waiting(self, kind, **meta):
        """a page run a restart finds still waiting -> the service after it"""
        self.svc.queue.clear()
        self.svc._open_write("page-write", "waiting", kind=kind, by="me", at="2026-12-09T10:00:00", meta=meta)
        return self.after_restart()

    def test_a_preview_that_waited_at_a_restart_gives_no_push(self):
        self.ready()
        svc = self.cut_waiting("rename-plan")
        self.assertEqual((self.sent, svc.problems), ([], {}))
        self.assertIn("restarted before it began", svc.page_write["summary"])      # its page still says so
        svc = self.cut_waiting("rename-batch")
        self.assertEqual(len(self.sent), 1, self.sent)

    def test_the_cut_off_row_ends_only_with_what_settles_it(self):
        self.ready()
        self.svc = svc = self.cut_waiting("restore", backup="pre-apply-20261201-010101", instance="radarr")

        def ran(kind, instance=None):
            svc.pw_req = {"kind": kind, "args": [], "meta": {"instance": instance}, "who": "me"}
            with mock.patch.object(svc, "page_write_refusal", lambda *a, **k: None), \
                    mock.patch.object(svc, "_run_limited", lambda *a: (0, ["ok"])):
                svc.run_page_write()

        def checked(*libs):
            with open(os.path.join(svc.state_dir, "verified.json"), "w") as fh:
                json.dump({"instances": list(libs)}, fh)
            svc._check_covered()
        ran("rename-plan")
        ran("restore", "sonarr")
        checked("sonarr")
        self.assertIn(S.PAGE_WRITE_CUT, svc.problems)              # another run, another library: it stays
        checked("radarr")
        self.assertNotIn(S.PAGE_WRITE_CUT, svc.problems)
        for insts in ({"sonarr": {"mode": "tiered"}}, {"radarr": {"mode": "protect"}, "sonarr": {"mode": "tiered"}}):
            self.svc = svc = self.cut_waiting("restore", backup="pre-apply-20261201-010101", instance="radarr")
            with mock.patch.dict(svc.cfg, instances=insts):
                checked("sonarr")                              # out of the config, or Read only now: no check can come
            self.assertNotIn(S.PAGE_WRITE_CUT, svc.problems)
        self.svc = svc = self.cut_waiting("rename-batch")
        checked("radarr", "sonarr")                                # a config check says nothing about file names
        self.assertIn(S.PAGE_WRITE_CUT, svc.problems)
        ran("rename-plan")
        self.assertNotIn(S.PAGE_WRITE_CUT, svc.problems)

    def test_restoring_the_half_written_backup_keeps_the_older_one_named(self):
        self.ready()
        old, half = "pre-apply-20261201-010101", "pre-apply-20261202-010101"
        self.write(half, "radarr", A.snap())
        self.svc.unfinished = {"radarr": {"backup": old, "at": "2026-12-01T01:01:01", "what": "Apply"}}
        for i, (put_back, left) in enumerate(((half, {"radarr"}), (old, set()))):
            def run(name, args, i=i):
                self.write(f"pre-restore-2026120{i + 3}-010101", "radarr", A.snap())
                return 0, ["  radarr: restored and checked"]
            self.svc.pw_req = {"kind": "restore", "args": [], "meta": {"backup": put_back, "instance": "radarr"}}
            with mock.patch.object(self.svc, "_run_limited", run):
                self.svc.run_page_write()
            self.assertEqual(self.svc.page_write["older"]["radarr"]["backup"], old)
            self.assertEqual(set(self.svc.unfinished), left)

    def test_never_a_job(self):
        self.assertNotIn("page-write", S.RUN_NOW)
        self.assertIn("page-write", S.TURN_ON_NEVER)
        self.assertNotIn("page-write", S.JOB_ORDER)


class UndoApplyPicker(RestorePage):
    """live review core-19, the owner's approval of 2026-12-21: one Undo this Apply… for an Apply of several
    libraries, a GET page (/undo/apply) to pick the library, whose form is Restore…'s own: the same gate, the same dry run on its
    danger confirm, the same tick box, one library a run. Nothing widens"""
    BK = "pre-apply-20261201-010101"

    def ready(self):
        h = super().ready()
        # the Apply's journal: it changed three libraries (radarr-4k is protected)
        with open(os.path.join(self.svc.state_dir, self.BK, "journal.jsonl"), "w") as fh:
            for inst in ("radarr", "radarr-4k", "sonarr"):
                fh.write(json.dumps({"at": "2026-12-01T01:01:05", "method": "PUT", "instance": inst,
                                     "path": "/api/v3/customformat/1", "phase": "ok"}) + "\n")
        return h

    def pick_form(self, body):
        fs = re.findall(r"<form\b[^>]*action='" + S.RESTORE_POST + r"'[^>]*>.*?</form>", body, re.S)
        self.assertEqual(len(fs), 1, fs)
        return fs[0]

    def test_undo_list_has_one_button_that_opens_the_picker(self):
        h = self.ready()
        body = self.req("GET", "/undo", h)[1].decode()
        self.assertEqual(body.count(f"href='/undo/apply?backup={self.BK}'>Undo this Apply…</a>"), 1)
        self.assertNotIn("Undo this Apply in ", body)
        self.assertEqual(self.calls, [])                                    # the list reads nothing from an arr

    def later(self, name, *insts):
        """another Apply's backup, with what its run changed"""
        for i in insts:
            self.write(name, i, A.snap(inst=i))
        with open(os.path.join(self.svc.state_dir, name, "journal.jsonl"), "w") as fh:
            for i in insts:
                fh.write(json.dumps({"at": "2026-12-02T01:01:05", "method": "PUT", "instance": i,
                                     "path": "/api/v3/customformat/1", "phase": "ok"}) + "\n")

    def test_undoing_an_older_apply_says_which_later_ones_go_too(self):
        """1.2.3 (F4-4): the backup is the library as it was then, so later Applies to it are taken back as well"""
        h = self.ready()
        for path in ("/undo", f"/undo/apply?backup={self.BK}"):
            self.assertNotIn("Also takes back", self.req("GET", path, h)[1].decode())
        self.later("pre-apply-20261202-010101", "radarr")
        self.later("pre-apply-20261203-020202", "radarr")
        self.later("pre-apply-20261130-010101", "sonarr")                    # before it: not taken back
        want = "Also takes back the 2 later Applies in radarr ("
        body = self.req("GET", f"/undo/apply?backup={self.BK}", h)[1].decode()
        self.assertIn(want, body)
        self.assertNotIn("in sonarr (", body)
        self.assertIn("Also takes back the 2 later Applies in the library you pick (", self.req("GET", "/undo", h)[1].decode())
        body = self.post(h)[1].decode()
        self.assertIn(f"<p class=warn>{want}", body)
        self.assertIn("name=understood value=1 required", body)
        self.assertNotIn("Also takes back", self.post(h, backup="pre-apply-20261203-020202")[1].decode())

    def test_picker_is_restores_own_form(self):
        h = self.ready()
        code, body, hd = self.req("GET", f"/undo/apply?backup={self.BK}", h)
        body = body.decode()
        self.assertEqual(code, 200, body)
        self.assertIn("Undo this Apply</h1>", body)
        f = self.pick_form(body)
        self.assertIn("method=post", f)
        self.assertIn(f"<input type=hidden name=backup value='{self.BK}'>", f)
        self.assertIn("type=radio name=instance value='radarr' required", f)
        self.assertIn("type=radio name=instance value='sonarr' required", f)
        self.assertNotIn("value='radarr-4k'", f)                           # protect mode: never offered
        self.assertIn("Read only, not put back from the page: <bdi class=libn>radarr-4k</bdi>.", body)
        self.assertNotIn("checked", f)                                      # the owner picks: nothing pre-picked
        for field in ("confirmed", "understood"):                          # a first press only: never a confirm
            self.assertNotIn(f"name={field}", body)
        self.assertEqual(self.calls, [])                                    # drawing the picker runs nothing
        self.assertNotIn("page-write", self.svc.queue)
        # the form's own fields, posted as a press of it: Restore's dry run on its danger confirm, nothing queued
        code, body2, _ = self.post(h, instance="radarr")
        body2 = body2.decode()
        self.assertEqual(code, 200)
        self.assertIn("2 scores would go back", body2)
        self.assertIn("name=understood value=1 required", body2)
        self.assertEqual(len(self.calls), 1)
        self.assertNotIn("--apply", self.calls[0])
        self.assertNotIn("page-write", self.svc.queue)
        # the confirm's tick box is still the gate: without it nothing is queued
        self.assertIn("error=", self.post(h, instance="radarr", confirmed="1")[2]["Location"])
        self.assertNotIn("page-write", self.svc.queue)
        # one library a run, as before: arrtool gets --only for the one picked
        self.post(h, instance="radarr", confirmed="1", understood="1")
        self.assertEqual(self.svc.pw_req["args"][2:], ["--only", "radarr", "--apply", "--understood"])

    def test_picker_refusals(self):
        h = self.ready()
        # a protected library typed into the picker's form is refused by Restore's own gate, before any read
        code, _, hd = self.post(h, instance="radarr-4k")
        self.assertIn("error=", hd["Location"])
        self.assertEqual(self.calls, [])
        # a stale, missing or odd backup name: no form, nothing run
        for q in ("pre-apply-20990101-010101", "../etc", "", "pre-apply-20261201-010101%27%3E"):
            code, body, _ = self.req("GET", f"/undo/apply?backup={q}", h)
            body = body.decode()
            self.assertEqual(code, 404, q)
            self.assertIn("That backup isn't listed", body)
            self.assertNotIn(S.RESTORE_POST, body)
        self.assertEqual(self.calls, [])

    def test_never_script_a_schedule_or_a_webhook(self):
        self.assertNotIn(S.RESTORE_POST, S.JS_POSTS)
        self.assertNotIn(S.UNDO_APPLY_PICK_PATH, S.JS_POSTS)
        self.assertNotIn("page-write", S.RUN_NOW)
        self.assertNotIn("page-write", S.WEBHOOK_JOBS)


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
        body = self.act(h, do="pilot", i="0")[1].decode()
        self.assertIn("Rename Silo?", body)
        self.assertRegex(body, "name=['\"]?t['\"]? value=['\"]?sonarr:1['\" >]")
        self.act(h, do="pilot", i="0", t="sonarr:1", confirmed="1")
        self.assertEqual(self.svc.pw_req["args"], ["rename-apply", "--pilot=Silo", "--pilot-id=1", "--only", "sonarr",
                                                   "--apply"])

    def test_the_pilot_is_the_title_the_confirm_showed(self):
        """1.2.6: the list was made again in between, and another title has that place"""
        h = self.ready()
        for t in ("radarr:2", "sonarr:9", ""):
            hd = self.act(h, do="pilot", i="0", t=t, confirmed="1")[2]
            self.assertIn("error=", hd["Location"], t)
            self.assertNotIn("page-write", self.svc.queue)
        self.assertIn("the list of titles changed", self.req("GET", hd["Location"], h)[1].decode())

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

    def test_the_preview_runs_again_after_a_batch(self):
        """1.3.0 (F7-8): how many are left was only known after pressing Preview again"""
        h = self.ready()
        T.rename_pilot_record(types.SimpleNamespace(state_dir=self.svc.state_dir), "sonarr", {"a": "b"},
                              {"title": "Silo", "id": 1})
        self.act(h, do="pilot-checked", instance="sonarr", understood="1")
        self.act(h, do="batch", limit="10", confirmed="1", understood="1")
        ran = []

        def run(name, args):
            ran.append([a for a in args if a.startswith("rename-")][0])
            return 0, ["renamed 10 titles"]
        with mock.patch.object(self.svc, "_run_limited", run):
            self.svc.queue.remove("page-write")
            self.svc.run_page_write()
            self.assertEqual((self.svc.queue.count("page-write"), self.svc.pw_req["args"]), (1, ["rename-plan"]))
            self.svc.queue.remove("page-write")
            self.svc.run_page_write()
        self.assertEqual(ran, ["rename-apply", "rename-plan"])
        self.assertNotIn("page-write", self.svc.queue)                           # once, never round and round
        body = self.req("GET", "/naming", h)[1].decode()
        self.assertIn("The last batch is done. 1 title left in sonarr.", body)
        self.act(h, do="batch", limit="10", confirmed="1", understood="1")
        with mock.patch.object(self.svc, "_run_limited", lambda *a: (1, ["STOP"])):
            self.svc.queue.remove("page-write")
            self.svc.run_page_write()
        self.assertNotIn("page-write", self.svc.queue)                           # a batch that failed keeps its message

    def test_a_library_joins_from_the_page(self):
        """1.3.0 (F7-8): "rename": true could only be written into the config file"""
        h = self.ready()
        with open(self.cpath) as fh:
            c = json.load(fh)
        c["instances"]["radarr"].pop("primary", None)
        c["instances"]["radarr"]["mode"] = "tiered"
        with open(self.cpath, "w") as fh:
            json.dump(c, fh)
        self.svc.reload_if_changed()
        self.assertIs(self.svc.naming_join().get("radarr"), False)
        self.assertNotIn("radarr-4k", self.svc.naming_join())                    # Read only: never from here
        body = self.req("GET", "/naming", h)[1].decode()
        self.assertIn("<input type=checkbox name='lib_radarr' value=1>", body)
        self.assertNotIn("lib_radarr-4k", body)
        conf = lambda: json.load(open(self.cpath))["instances"]  # noqa: E731
        was = conf()["radarr-4k"]
        self.assertIn("done=join", self.act(h, do="join", lib_radarr="1", **{"lib_radarr-4k": "1"})[2]["Location"])
        self.assertIs(conf()["radarr"].get("rename"), True)
        self.assertEqual(conf()["radarr-4k"], was)
        self.assertNotIn("page-write", self.svc.queue)                           # a setting, no run
        S.set_library_mode(c := {"instances": conf()}, "radarr", "protect", None)
        self.assertNotIn("rename", c["instances"]["radarr"])
        self.act(h, do="join")
        self.assertNotIn("rename", conf()["radarr"])
        self.svc.auth_on = lambda: False
        self.act(h, do="join", lib_radarr="1")
        self.assertNotIn("rename", conf()["radarr"])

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
