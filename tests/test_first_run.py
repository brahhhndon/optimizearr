"""A new owner's first run: the shipped examples load as the docs say to edit them, a missing overlay is an empty
one (titles held in Keep or Efficient stay put without it), a fresh arr's "name the profiles to
score" hint, and the error messages a first run meets."""
import contextlib, copy, errno, io, json, os, re, shutil, socket, sys, tempfile, time, unittest
from contextlib import redirect_stdout
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, ROOT)
sys.path.insert(0, HERE)
import _testenv  # noqa: E402,F401  each test starts clean (tests/_testenv.py)
import arrtool as T  # noqa: E402
import service as S  # noqa: E402
import test_adversarial as RV  # noqa: E402
import test_container as C  # noqa: E402
import test_integration as I  # noqa: E402

EXAMPLE = os.path.join(ROOT, "config", "instances.example.json")
EXAMPLES = os.path.join(ROOT, "config", "examples")


def load(path):
    with open(path) as fh:
        return json.load(fh)


class Tmp(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.tmp, True)

    def model(self, cfg, overlay=None):
        p = os.path.join(self.tmp, "instances.json")
        with open(p, "w") as fh:
            json.dump(cfg, fh)
        return T.Model(config_path=p, overlay_path=overlay or os.path.join(self.tmp, "no-overlay.json"))


class ExampleLoads(Tmp):
    def test_the_example_loads_with_no_overlay_file(self):
        m = self.model(load(EXAMPLE))
        self.assertTrue(m.overlay_missing)
        self.assertEqual(m.o, {"instances": {}})

    def test_deleting_the_instance_you_dont_have_still_loads(self):
        for gone in ("radarr", "sonarr"):
            cfg = load(EXAMPLE)
            del cfg["instances"][gone]
            m = self.model(cfg)
            self.assertNotIn(gone, T.leaving_soon_conf(m)["libraries"], gone)

    def test_protecting_one_library_still_loads(self):
        cfg = load(EXAMPLE)
        cfg["instances"]["radarr"]["mode"] = "protect"
        m = self.model(cfg)
        self.assertEqual(sorted(T.leaving_soon_conf(m)["libraries"]), ["sonarr"])

    def test_the_checks_still_hold_once_leaving_soon_is_on(self):
        cfg = load(EXAMPLE)
        del cfg["instances"]["sonarr"]
        cfg["leaving_soon"]["enabled"] = True
        cfg["plex"] = {"url": "http://plex.invalid", "sections": ["Movies", "TV Shows"]}
        errs = T.leaving_soon_conf_errors(cfg)
        self.assertTrue(any("names 'sonarr', not in the config's instances" in e for e in errs), errs)
        self.assertTrue(any("Seerr rules but the config has no seerr block" in e for e in errs), errs)
        cfg = load(EXAMPLE)
        cfg["instances"]["radarr"]["mode"] = "protect"
        cfg["leaving_soon"]["enabled"] = True
        cfg["plex"] = {"url": "http://plex.invalid", "sections": ["Movies", "TV Shows"]}
        errs = T.leaving_soon_conf_errors(cfg)
        self.assertTrue(any("'radarr', a protected library" in e for e in errs), errs)

    def test_leaving_soon_delete_example_loads_when_copied_as_its_about_says(self):
        ex = load(os.path.join(EXAMPLES, "leaving-soon-delete.json"))
        cfg = load(EXAMPLE)
        for k in ("leaving_soon", "detect_deletions"):
            cfg[k] = ex[k]
        cfg.setdefault("service", {}).setdefault("jobs", {}).update(ex["service"]["jobs"])
        m = self.model(cfg)                         # no plex or seerr block yet: it stays off until turned on
        self.assertFalse(T.leaving_soon_conf(m)["enabled"])
        self.assertIn("radarr", T.leaving_soon_conf(m)["libraries"])

    def test_no_personal_names_in_the_examples(self):
        for n in os.listdir(EXAMPLES) + ["../instances.example.json", "../overlay.example.json"]:
            with open(os.path.join(EXAMPLES, n)) as fh:
                text = fh.read()
            for word in ("Wrath", "disney", "family-member", '"cache_pool": "/data"'):
                self.assertNotIn(word.lower(), text.lower(), (n, word))

    def test_overlay_example_has_empty_lists(self):
        ov = load(os.path.join(ROOT, "config", "overlay.example.json"))
        self.assertEqual(ov["instances"]["sonarr"]["variants"], {"Keep": [], "Efficient": []})
        self.assertTrue(ov["_example"]["sonarr"]["variants"]["Keep"])
        m = self.model(load(EXAMPLE), overlay=os.path.join(ROOT, "config", "overlay.example.json"))
        self.assertEqual(T.resolve_overlay(m, "sonarr", []), ({}, []))     # nothing unresolved to warn about


class Seeded(Tmp):
    def xml(self, rel, name):
        d = os.path.join(self.tmp, "appdata", rel)
        os.makedirs(d)
        with open(os.path.join(d, "config.xml"), "w") as fh:
            fh.write(f"<Config><InstanceName>{name}</InstanceName><Port>1</Port><ApiKey>K</ApiKey></Config>")

    def seed(self, appdata):
        p = os.path.join(self.tmp, "config", "instances.json")
        with redirect_stdout(io.StringIO()):
            S.seed_config(p, appdata)
        return p

    def test_the_unraid_seed_loads(self):
        self.xml("binhex-radarr", "Radarr")
        p = self.seed(os.path.join(self.tmp, "appdata"))
        m = T.Model(config_path=p, overlay_path=os.path.join(os.path.dirname(p), "overlay.json"))
        self.assertEqual(m.inst("binhex-radarr")["mode"], "protect")
        self.assertEqual(T.leaving_soon_conf(m)["libraries"], {})

    def test_a_full_disk_leaves_no_half_config(self):
        """1.3.0 (S9-4): half a config was left, and every later start was safe mode"""
        real = T.write_json_atomic

        def full(path, obj, **kw):
            with mock.patch.object(T.os, "fsync", side_effect=OSError(28, "No space left on device")):
                real(path, obj, **kw)
        with mock.patch.object(S.arrtool, "write_json_atomic", full), self.assertRaises(OSError):
            self.seed(os.path.join(self.tmp, "no-appdata"))
        d = os.path.join(self.tmp, "config")
        self.assertEqual(sorted(os.listdir(d)), ["overlay.json"])
        p = self.seed(os.path.join(self.tmp, "no-appdata"))                  # the next start has room
        with open(p) as fh:
            self.assertEqual(sorted(json.load(fh)["instances"]), ["radarr", "sonarr"])

    def test_the_generic_seed_loads(self):
        p = self.seed(os.path.join(self.tmp, "no-appdata"))
        m = T.Model(config_path=p, overlay_path=os.path.join(os.path.dirname(p), "overlay.json"))
        self.assertEqual(sorted(m.c["instances"]), ["radarr", "sonarr"])


class MissingOverlay(RV.Base):
    """the overlay file is optional now; the guard that matters (no title leaves a live Keep/Efficient profile
    unless the overlay names it elsewhere) holds without it"""

    def model_without_overlay(self):
        self.model = T.Model(config_path=I.CONFIG, overlay_path=os.path.join(self.tmp, "gone.json"))
        self.model.state_dir = os.path.join(self.tmp, "state")

    def test_titles_in_a_live_variant_profile_stay_put(self):
        self.model_without_overlay()
        _, plan, out = self.plan()
        moves = plan["instances"]["sonarr"]["ops"]["moves"]
        self.assertFalse([m for m in moves if m["from"] in (RV.KEEP, RV.EFF)], moves)   # Silo stays in Efficient
        self.assertIn("stay in the Keep/Efficient profile Sonarr has them in", out)

    def test_keep_titles_stay_with_an_empty_overlay_too(self):
        I.wjson(self.overlay, {"schema": 1, "instances": {"sonarr": {"variants": {"Keep": [], "Efficient": []}}}})
        self.model = T.Model(config_path=I.CONFIG, overlay_path=self.overlay)
        self.model.state_dir = os.path.join(self.tmp, "state")
        self.add_keep_profile()
        next(s for s in self.sonarr.items if s["title"] == "Example Keep Show")["qualityProfileId"] = 3
        _, plan, out = self.plan()
        moves = plan["instances"]["sonarr"]["ops"]["moves"]
        self.assertFalse([m for m in moves if m["from"] in (RV.KEEP, RV.EFF)], moves)
        self.assertIn("2 titles stay in the Keep/Efficient profile Sonarr has them in", out)

    def test_no_warning_when_no_title_is_in_a_variant_profile(self):
        self.model_without_overlay()
        for s in self.sonarr.items:
            s["qualityProfileId"] = 1                # a fresh library: every title in its base profile
        _, plan, out = self.plan()
        self.assertNotIn("OUTBOUND MOVES SUPPRESSED", out)
        self.assertEqual(plan["instances"]["sonarr"]["ops"]["moves"], [])


class ScoreProfiles(Tmp):
    def test_hint_names_the_live_profiles(self):
        profiles = [{"name": "Any"}, {"name": "HD-1080p"}, {"name": "HD-1080p · Keep"}]
        h = T.score_profiles_hint("radarr", profiles)
        self.assertIn('"score_profiles": ["HD-1080p"]', h)
        self.assertIn("instances.radarr.score_profiles", h)
        self.assertIn("'Any', 'HD-1080p'", h)
        self.assertNotIn("Keep", h)

    def test_invariant_says_what_to_type(self):
        m = T.Model(config_path=I.CONFIG, need_overlay=False)
        R = T.Builder(m, "radarr").build()
        f = T.invariants(m, "radarr", R, [], [{"name": "HD-1080p", "formatItems": []}])
        line = next(x for x in f if "no quality profile carries format scores" in x)
        self.assertIn('"score_profiles": ["HD-1080p"]', line)

    def test_config_checks(self):
        for bad in ("HD-1080p", [""], [1]):
            cfg = load(EXAMPLE)
            cfg["instances"]["radarr"]["score_profiles"] = bad
            with self.assertRaisesRegex(T.Abort, "score_profiles must be a list", msg=bad):
                self.model(cfg)

    def test_url_needs_a_scheme(self):
        cfg = load(EXAMPLE)
        cfg["instances"]["radarr"]["url"] = "192.168.1.10:7878"
        with self.assertRaisesRegex(T.Abort, "url must start with http:// or https://"):
            self.model(cfg)


class Messages(Tmp):
    def test_every_unset_key_is_named(self):
        m = self.model(load(EXAMPLE))
        with mock.patch.dict(os.environ, {}, clear=False):
            for k in ("RADARR_API_KEY", "SONARR_API_KEY"):
                os.environ.pop(k, None)
            with self.assertRaises(T.Abort) as cm:
                T.discover(m)
        self.assertIn("RADARR_API_KEY", str(cm.exception))
        self.assertIn("SONARR_API_KEY", str(cm.exception))

    def test_app_mismatch_says_what_to_set(self):
        cfg = load(EXAMPLE)
        m = self.model(cfg)
        fake = mock.Mock()
        fake.get.return_value = {"appName": "Radarr", "version": "5.0"}
        with mock.patch.object(T, "discover", return_value={"sonarr": ("http://h:8989/api/v3", "k")}), \
                mock.patch.object(T, "Client", return_value=fake):
            with self.assertRaises(T.Abort) as cm:
                T.connect(m)
        msg = str(cm.exception)
        self.assertIn("instance 'sonarr'", msg)
        self.assertIn("http://h:8989 is a Radarr", msg)
        self.assertIn('set "app": "radarr"', msg)

    def test_doctor_fails_fast_on_a_refused_url(self):
        cfg = load(EXAMPLE)
        cfg["instances"]["radarr"]["url"] = "http://127.0.0.1:9"
        del cfg["instances"]["sonarr"]
        cfg["state_dir"] = os.path.join(self.tmp, "state")
        m = self.model(cfg)
        m.probe_waits = []
        with mock.patch.dict(os.environ, {"RADARR_API_KEY": "k"}), redirect_stdout(io.StringIO()):
            t0 = time.monotonic()
            T.connect(m, need_all_listed=True)
            self.assertLess(time.monotonic() - t0, 8)
        self.assertEqual(m.unreachable, ["radarr"])
        hint = T.unreachable_hint(m, "radarr")
        self.assertIn("at http://127.0.0.1:9", hint)
        self.assertIn("connection refused", hint)
        self.assertIn("from this machine", hint)

    @unittest.skipIf(hasattr(os, "geteuid") and os.geteuid() == 0, "root writes anywhere")
    def test_unwritable_state_dir(self):
        d = os.path.join(self.tmp, "ro")
        os.makedirs(d)
        os.chmod(d, 0o500)
        self.addCleanup(os.chmod, d, 0o700)
        m = self.model(dict(load(EXAMPLE), state_dir=d))
        with redirect_stdout(io.StringIO()):
            bad = T.doctor_state_dir(m)
        self.assertTrue(bad and "is not writable" in bad[0] and "PUID" in bad[0], bad)
        with redirect_stdout(io.StringIO()):
            self.assertEqual(T.doctor_state_dir(self.model(dict(load(EXAMPLE), state_dir=self.tmp))), [])

    def test_permission_error_is_a_plain_stop(self):
        p = os.path.join(self.tmp, "instances.json")
        with open(p, "w") as fh:
            json.dump(load(EXAMPLE), fh)
        err = io.StringIO()
        with mock.patch.object(T, "cmd_audit", side_effect=PermissionError(13, "Permission denied", "/x/state")), \
                contextlib.redirect_stderr(err), redirect_stdout(io.StringIO()):
            rc = T.main(["--config", p, "--overlay", os.path.join(self.tmp, "none.json"), "audit"])
        self.assertEqual(rc, 2)
        self.assertIn("STOP: permission denied: /x/state", err.getvalue())
        self.assertIn("PUID/PGID", err.getvalue())

    def test_what_if_points_away_from_tiers_json(self):
        with mock.patch.object(T, "what_if", return_value={"moves": [], "files_at": None, "grabs_at": None,
                                                            "notes": [], "instances": {}}), \
                redirect_stdout(io.StringIO()) as out:
            T.cmd_what_if(T.Model(config_path=I.CONFIG, need_overlay=False),
                          type("A", (), {"move": ["NTb=t1"], "show": 5})())
        self.assertIn("score_overrides", out.getvalue())
        self.assertNotIn("To make it real, edit data/tiers.json", out.getvalue())


class ServiceMessages(Tmp):
    def test_bad_json_names_the_file(self):
        p = os.path.join(self.tmp, "instances.json")
        with open(p, "w") as fh:
            fh.write('{"schema": 1,\n "x": 1\n "y": 2}')
        with self.assertRaises(ValueError) as cm:
            S.Service(p, runner=C.FakeRunner())
        self.assertIn(p, str(cm.exception))
        self.assertIn("is not valid JSON", str(cm.exception))

    def test_port_in_use_is_a_plain_stop(self):
        cfg = load(EXAMPLE)
        cfg["state_dir"] = os.path.join(self.tmp, "state")
        cfg["service"]["bind"] = "127.0.0.1"
        p = os.path.join(self.tmp, "instances.json")
        with open(p, "w") as fh:
            json.dump(cfg, fh)
        sock = socket.socket()
        sock.bind(("127.0.0.1", 0))
        sock.listen(1)
        self.addCleanup(sock.close)
        err = io.StringIO()
        with contextlib.redirect_stderr(err), redirect_stdout(io.StringIO()):
            rc = S.main(["--config", p, "--port", str(sock.getsockname()[1])])
        self.assertEqual(rc, 2)
        self.assertIn("is in use by another program", err.getvalue())

    def test_drift_summary_shows_what_follows_the_heading(self):
        self.assertEqual(S.summary_of(["DRIFT:", "  radarr: 3 difference(s) from desired state", "  sonarr: x"]),
                         "DRIFT: radarr: 3 difference(s) from desired state; sonarr: x")


class SetupPage(C.ServiceBase):
    def test_static_guards_count_as_done(self):
        st = self.service().status()
        self.assertTrue(st["guards"] and all(g["state"] == "n/a" for g in st["guards"]))
        row = next(x for x in st["checklist"] if x[0] == "guards working")
        self.assertTrue(row[1], row)
        self.assertEqual(row[2], S.arrtool.STATIC_GUARDS_WORDS)
        page = S.render_search(None, st=st)                           # Upgrade search: its safety checks
        self.assertIn("Static connection: Unraid&#x27;s cache, mover and parity checks", page)

    def test_setup_hints_say_where_on_the_page(self):
        # the hints point to the page (Run now, Changes), not to a docker exec line
        svc = self.service()
        row = next(x for x in svc.status()["checklist"] if x[0] == "first audit done")
        self.assertIn("Run now", row[2])
        self.assertNotIn("docker exec", row[2])

    def test_no_scored_profile_hint_on_to_fix_and_setup(self):
        svc = self.service(rcs={"drift": 1})
        line = ("  radarr: no quality profile carries format scores. Name the profile(s) your titles use in "
                'instances.radarr.score_profiles in the config, e.g. "score_profiles": ["HD-1080p"]. '
                "Its profiles: 'Any', 'HD-1080p'")
        self.runner.lines = {"drift": ["DRIFT:", line]}
        svc.run_job("drift")
        self.assertEqual(svc.jobs["drift"]["summary"][:15], "DRIFT: radarr: ")
        st = svc.status()
        row = next(x for x in st["checklist"] if x[0] == "VERIFY PASSED")
        # the page's own words, built from the library names: never arrtool's config key or JSON line
        self.assertIn("radarr has no quality profile picked for scoring", row[2])
        self.assertIn("Settings → Libraries", row[2])
        self.assertNotIn("score_profiles", row[2])
        self.assertNotIn("in the config", row[2])
        it = next(i for i in svc.fix_items() if i["area"] == "drift")
        self.assertEqual(it["what"], "No quality profile is scored yet")
        self.assertEqual(it["detail"], row[2])
        # a library the config doesn't have is never named (the line is the arr's output, not a trusted list)
        self.runner.lines = {"drift": ["DRIFT:", line.replace("radarr:", "<b>x</b>:")]}
        svc.run_job("drift")
        self.assertIsNone(svc.score_profiles_hint())

    def test_no_hint_names_the_config_file_a_key_or_a_clock_time(self):
        svc = self.service(rcs={"drift": 1})
        svc.run_job("drift")
        for row in svc.status()["checklist"]:
            for bad in ("in the config", "score_profiles", "instances.json", ".json"):
                self.assertNotIn(bad, row[2], row)
            self.assertNotRegex(row[2], r"\b\d\d:\d\d\b", row)
        self.assertEqual(svc.job_when("fleet"), "every 6 hours")
        self.assertEqual(svc.job_when("audit"), "nightly")


class SetupNumbers(C.ServiceBase):
    def test_the_wizard_done_page_numbers_the_steps_as_setup_does(self):
        st = self.service().status()
        self.assertTrue(st["setup_na"])                       # some steps aren't needed here: numbers skip them
        setup = S.render_setup(st)
        nums = dict((t, int(n)) for n, t in re.findall(r"<span class=sr>(\d+)\. </span><a href='[^']*'>([^<]+)</a>",
                                                         setup))
        done = S.render_wizard_done(st, {}, None)
        got = re.findall(r"<li value=(\d+)><a href='[^']*'>([^<]+)</a>", done)
        self.assertTrue(got)
        matched = 0
        for n, t in got:
            if t in nums:                   # review 4 (A4): Setup's next step wears a dot, not its number
                self.assertEqual(nums[t], int(n), t)
                matched += 1
        self.assertGreaterEqual(matched, len(got) - 1)
        self.assertIn("Settings → General → Config backups", done)
        self.assertNotIn("state/config-backups", done)

    def test_setup_says_more_steps_come_once_a_library_is_managed(self):
        st = self.service().status()
        st["setup_na"] = dict(st["setup_na"], **{"naming fixed": S.SETUP_NOT_MANAGED + ": x",
                                                 "x264 text required": S.SETUP_NOT_MANAGED + ": x"})
        self.assertIn("More steps appear once a library is Managed (Fix the file names and Require x264 in the "
                      "name)", S.render_setup(st))
        st["setup_na"].pop("naming fixed")
        st["setup_na"].pop("x264 text required")
        self.assertNotIn("More steps appear", S.render_setup(st))


class NotNeededSteps(unittest.TestCase):
    """a step Setup lists as not needed here (naming and x264 on a stack with no Managed library, say) never keeps
    Status' setup banner up, is never its "next", and never holds the upgrade search back"""
    NA = {"naming fixed": S.SETUP_NOT_MANAGED + ": x", "x264 text required": S.SETUP_NOT_MANAGED + ": x"}

    def st(self, cl):
        return {"jobs": {}, "sweep": {"enabled": True, "state": "running", "reason": "", "searches": [],
                                      "stop_requested": False, "waiting_on": None, "waiting_since": None},
                "guards": [], "audit": None, "groups": None, "versions": {"tool": "1.0.0", "data_version": "x"},
                "to_fix": {}, "pending_changes": 0, "checklist": cl, "setup_na": dict(self.NA),
                "verify_passed": True}

    def test_no_banner_when_every_counted_step_is_done(self):
        cl = [["page password", True, ""], ["naming fixed", False, ""], ["x264 text required", False, ""],
              ["sweep enabled", True, ""]]
        self.assertNotIn("setup1", S.render(self.st(cl)))

    def test_next_is_a_counted_step(self):
        cl = [["page password", True, ""], ["naming fixed", False, ""], ["x264 text required", False, ""],
              ["sweep enabled", False, ""]]
        h = S.render(self.st(cl))
        self.assertIn("(Setup: 1 of 2 done)", h)                       # on the hero's Next step line
        self.assertIn(S.SETUP_STEPS["sweep enabled"][0], h)
        self.assertNotIn(S.SETUP_STEPS["naming fixed"][0], h)

    def test_no_early_search_warning_for_a_step_not_needed(self):
        cl = [["naming fixed", False, ""], ["x264 text required", False, ""], ["sweep enabled", True, ""]]
        self.assertEqual(S.setup_sweep_warning(cl, na=self.NA), "")
        self.assertEqual(S.setup_sweep_warning(cl, turning_on=True, na=self.NA), "")
        self.assertIn("naming and x264", S.setup_sweep_warning(cl))          # needed: still said

    def test_turn_on_is_offered(self):
        cl = [["naming fixed", False, ""], ["x264 text required", False, ""], ["sweep enabled", False, ""]]
        st = self.st(cl)
        self.assertIn("<button>Turn on…</button>", S.setup_action("sweep enabled", st))
        st["setup_na"] = {}
        self.assertIn("after the naming fix and x264 steps", S.setup_action("sweep enabled", st))


class StatusWhileSettingUp(unittest.TestCase):
    def verdict(self, cl, na=None):
        st = {"checklist": cl, "setup_na": na or {}, "jobs": {"audit": {"enabled": True, "rc": 0}}}
        with mock.patch.object(S, "status_lists", return_value=([], [], [], {"problems": 0, "decide": 0,
                                                                              "said_above": 0}, 0)), \
                mock.patch.object(S, "library_checked", return_value=True):
            return S.needs_you_html(st)

    def test_not_all_good_while_a_needed_step_is_open(self):
        h = self.verdict([["page password", True, ""], ["naming fixed", False, ""], ["sweep enabled", False, ""]])
        self.assertNotIn("All good", h)
        self.assertIn("Setting up: <span class=nw><em>2</em> steps left.</span>", h)
        self.assertIn("<p class=nextstep><b>Next step:</b> <a href='/naming'>Fix the file names →</a>", h)
        # a step not needed here isn't counted; with none left it is All good
        h = self.verdict([["page password", True, ""], ["private trackers", False, ""]],
                         na={"private trackers": "no torrent client"})
        self.assertIn("All good", h)

    def test_the_tiles_say_where_the_search_is_turned_on_and_what_is_scheduled(self):
        st = {"checklist": [["sweep enabled", False, ""]], "jobs": {"audit": {"enabled": True, "rc": 0},
                                                                     "fleet": {"enabled": True, "rc": 0}},
              "sweep": {"enabled": False, "state": "off"}}
        with mock.patch.object(S, "library_checked", return_value=True):
            h = S.status_tiles(st)
        self.assertIn("Setup&#x27;s last step turns it on", h)
        self.assertNotIn("off in the config", h)
        self.assertIn("2 reports on", h)
        st["jobs"]["sweep"] = {"enabled": True}
        with mock.patch.object(S, "library_checked", return_value=True):
            self.assertIn("3 jobs on", S.status_tiles(st))


class Intro(unittest.TestCase):
    def test_lead_sentence_once(self):
        h = S.intro_html("Setup")
        self.assertEqual(h.count("The first-run steps, in order."), 1)


class ConfigFolder(unittest.TestCase):
    """S16-3, S16-6: a /config nobody can write, and one that goes with the container"""
    def folder(self):
        d = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, d, True)
        return d

    def test_a_folder_it_cant_write_stops_with_who_and_what(self):
        d = self.folder()
        self.assertEqual(S.config_dir_refused(d), "")
        self.assertEqual(os.listdir(d), [])                       # its test file is gone again
        err = PermissionError(errno.EACCES, "Permission denied")
        with mock.patch.object(S.tempfile, "mkstemp", side_effect=err), mock.patch.object(S.os, "geteuid", lambda: 99), \
                mock.patch.object(S.os, "getegid", lambda: 100), \
                mock.patch.object(S.os, "stat", lambda p, **k: os.stat_result((0o40755, 1, 1, 1, 1000, 1001, 0, 0, 0, 0))):
            said = S.config_dir_refused(d)
        self.assertIn("runs as 99:100 and the folder belongs to 1000:1001. Set PUID=1000 and PGID=1001", said)
        with mock.patch.object(S.tempfile, "mkstemp", side_effect=OSError(errno.EROFS, "Read-only file system")):
            self.assertIn("mounted read-only", S.config_dir_refused(d))
        out = io.StringIO()
        with mock.patch.object(S.tempfile, "mkstemp", side_effect=err), mock.patch.object(S, "seed_config") as seed, \
                mock.patch.object(S.signal, "signal"), mock.patch.object(S, "hold_stop_signals"), contextlib.redirect_stderr(out):
            self.assertEqual(S.main(["--config", os.path.join(d, "instances.json")]), 2)
        seed.assert_not_called()
        self.assertTrue(out.getvalue().startswith("STOP: "), out.getvalue())

    def test_a_volume_without_a_name_is_said(self):
        mi, hexa = os.path.join(self.folder(), "mountinfo"), "0123456789abcdef" * 4

        def on(root, *more, d="/config"):
            with open(mi, "w") as fh:
                fh.write("\n".join(["21 1 0:30 / / rw - overlay overlay rw", f"30 21 8:1 {root} /config rw - ext4 /dev/sda1 rw", "odd", *more]))
            return S.config_volume_unnamed(d, mi)
        self.assertTrue(on(f"/var/lib/docker/volumes/{hexa}/_data"))
        self.assertTrue(on(f"/volumes/{hexa}/_data"))                          # Docker's folder on a disk of its own
        self.assertFalse(on("/var/lib/docker/volumes/optimizearr/_data"))      # a volume with a name
        self.assertFalse(on("/mnt/user/appdata/optimizearr"))
        self.assertFalse(on(f"/volumes/{hexa}/_data", d="/data"))
        self.assertFalse(on(f"/volumes/{hexa}/_data", "31 30 8:1 /srv/arr /config/arr rw - ext4 /dev/sda1 rw", d="/config/arr"))
        self.assertFalse(S.config_volume_unnamed("/config", mi + "-none"))
        st = {"checklist": [], "setup_na": {}, "jobs": {}}
        self.assertIn(S.CONFIG_UNNAMED, S.render_setup(dict(st, config_unnamed=True)))
        self.assertNotIn("setup-volume", S.render_setup(st))


if __name__ == "__main__":
    unittest.main()
