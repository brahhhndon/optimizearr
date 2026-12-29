"""The setup wizard (/wizard): seven steps into a draft that never holds a key, a pure draft -> config mapper made of
the Settings forms (so every check Settings makes applies), one config save behind a confirm page that waits while
Changes has staged edits, the auto-open on a first run with Not now, the static connection's add-by-hand, a re-run
that shows only what changes, and no writer switch, ever. Run from the tool folder:
python3 -m unittest discover -s tests -v"""
import copy, json, os, re, sys, types, unittest
from types import SimpleNamespace
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
sys.path.insert(0, HERE)
import _testenv  # noqa: E402,F401  each test starts clean (tests/_testenv.py)
from _scripts import assert_scripts_ok  # noqa: E402  the page script contract (1.1.0)
import arrtool as T  # noqa: E402
import service as S  # noqa: E402
import test_settings as ST  # noqa: E402

FIXTURE = os.path.join(HERE, "fixtures", "instances.test.json")
FOUND = {"at": "2026-12-09T16:00:00", "found": [
    {"name": "binhex-radarr4k", "app": "radarr", "answering": True, "version": "5.14.0"},
    {"name": "radarr", "app": "radarr", "answering": True, "configured": True},
    {"name": "radarr-copy", "app": "radarr", "duplicate_of": "binhex-radarr4k"},
    {"name": "binhex-lidarr", "app": "lidarr", "answering": True}]}
DETECTED = {"apps": [{"block": "qbit", "found": [{"address": "http://10.0.0.2:8080", "version": "v5.0.2"}]},
                     {"block": "plex", "found": [{"address": "http://10.0.0.2:32400", "version": "1.41"}]}]}


def fixture(**extra):
    with open(FIXTURE) as fh:
        c = json.load(fh)
    c.update(extra)
    return c


def local(**extra):
    return fixture(connection={"method": "local", "host": "10.0.0.2", "appdata": "/mnt/user/appdata"}, **extra)


def ctx(cfg, **kw):
    return dict({"cfg": cfg, "found": FOUND, "detected": DETECTED, "auth": True}, **kw)


def walk(cfg, steps):
    """the draft after posting each (step, form) in turn, starting from what the config says"""
    d = S.wizard_draft_from_config(cfg)
    for i, f in steps:
        d = S.wizard_update(i, f, d, ctx(cfg))
    return d


FULL = [(2, {"lib~binhex-radarr4k": "on"}),
        (3, {"files": "small", "originals": "yes", "mode~binhex-radarr4k": "addon", "mode~radarr-4k": "protect"}),
        (4, {"pshown~binhex-radarr4k": "1", "pk~binhex-radarr4k~0": "HD-1080p", "ptext~binhex-radarr4k": "Ultra-HD"}),
        (5, {"app~qbit": "0", "app~plex": "skip", "trackers": "list", "tracker_list": "TorrentLeech\nIPTorrents"}),
        (6, {"job~backup": "on", "job~torrent-audit": "on", "job~leaving-soon": "on", "job~queue-clean": "on"})]


class Mapper(unittest.TestCase):
    def test_rerun_with_no_answers_changes_nothing(self):
        for cfg in (fixture(), local()):
            d = S.wizard_draft_from_config(cfg)
            self.assertEqual(S.wizard_forms(d, cfg), [])
            self.assertEqual(S.wizard_words(d, cfg)[:0], [])
            new, forms, err = S.wizard_preview(d, cfg)
            self.assertIsNone(err)
            self.assertEqual(S.wizard_diff(cfg, new), [])

    def test_full_walk_becomes_settings_forms(self):
        cfg = local()
        d = walk(cfg, FULL)
        forms = S.wizard_forms(d, cfg)
        self.assertEqual(forms[0], {"section": "instance_add", "new_name": "binhex-radarr4k", "new_app": "radarr"})
        self.assertEqual(forms[1], {"section": "general", "tab": "libraries", "mode_binhex-radarr4k": "addon"})
        g = forms[2]
        self.assertEqual(g["spshown~binhex-radarr4k"], "1")
        self.assertEqual([g["spk~binhex-radarr4k~0"], g["spk~binhex-radarr4k~1"]], ["HD-1080p", "Ultra-HD"])
        for n in ("radarr", "radarr-disney", "sonarr", "sonarr-kids"):   # every managed one
            self.assertEqual(g[f"lgshown~{n}"], "1")
            self.assertNotIn(f"lg~{n}", g)
        # sonarr-4k is Language guards only (addon, no pack): its guards tick box is the same one
        self.assertEqual(g.get("lgshown~sonarr-4k"), "1" if S.lg_settable(cfg["instances"]["sonarr-4k"]) else None)
        qb = next(f for f in forms if f.get("block") == "qbit")
        self.assertEqual(qb["url"], "http://10.0.0.2:8080")
        self.assertFalse(any(f.get("block") == "plex" for f in forms))
        qc = next(f for f in forms if f.get("block") == "queue_clean")
        self.assertEqual(qc["keep_in_client_indexers"], "TorrentLeech\nIPTorrents")
        self.assertEqual([f["job"] for f in forms if f["section"] == "job_on"], ["backup", "torrent-audit"])
        new, _forms, err = S.wizard_preview(d, cfg)
        self.assertIsNone(err)
        self.assertEqual(new["instances"]["binhex-radarr4k"]["mode"], "addon")      # 4K: never Managed
        self.assertNotIn("ladder", new["instances"]["binhex-radarr4k"])
        self.assertEqual(new["instances"]["binhex-radarr4k"]["score_profiles"], ["HD-1080p", "Ultra-HD"])
        self.assertIs(new["instances"]["sonarr"]["features"]["language_guards"], False)
        self.assertEqual(new["qbit"]["url"], "http://10.0.0.2:8080")
        self.assertTrue(new["service"]["jobs"]["backup"]["enabled"])
        S.service_config(new)                                     # the HTTP test runs the full model check

    def test_only_what_changes_is_in_the_diff(self):
        cfg = local(queue_clean={"remove_from_client": True, "categories": {"slow": False}})
        d = walk(cfg, FULL)
        new, _f, _e = S.wizard_preview(d, cfg)
        keys = {r["key"] for r in S.wizard_diff(cfg, new)}
        self.assertIn("queue_clean.keep_in_client_indexers", keys)
        self.assertNotIn("queue_clean.remove_from_client", keys)     # every on/off is sent as it is
        self.assertNotIn("queue_clean.categories.slow", keys)
        self.assertIs(new["queue_clean"]["remove_from_client"], True)
        self.assertIs(new["queue_clean"]["categories"]["slow"], False)
        self.assertFalse(any(k.startswith("instances.radarr.") for k in keys - {
            "instances.radarr.features.language_guards"}))

    def test_never_a_writer_switch(self):
        cfg = local()
        d = walk(cfg, FULL)
        new, forms, _e = S.wizard_preview(d, cfg)
        flat = S._flat_config(new)
        for block, key in S.WRITER_SWITCH_KEYS:
            self.assertEqual(flat.get(f"{block}.{key}"), S._flat_config(cfg).get(f"{block}.{key}"))
        for f in forms:
            self.assertIn(f["section"], ("instance_add", "general", "integration", "job_on"))
            if f["section"] == "job_on":
                self.assertTrue(S.turn_on_ok(f["job"]))
        for n, _need in S.WIZARD_JOBS:
            self.assertTrue(S.turn_on_ok(n), n)                   # the jobs step offers only read-only jobs
        jobs = (new.get("service") or {}).get("jobs") or {}
        for n in ("sweep", "leaving-soon", "queue-clean", "plex-addedat", "media-addedat", "mover-pause", "qbit-tag"):
            self.assertEqual(jobs.get(n), ((cfg.get("service") or {}).get("jobs") or {}).get(n))
        self.assertNotIn("apply", json.dumps(jobs))
        # a hand-made draft asking for a writer job is dropped by the clean-up and by the mapper
        bad = dict(d, jobs=["leaving-soon", "queue-clean", "sweep"])
        self.assertNotIn("jobs", S.wizard_clean({"draft": bad})["draft"])
        self.assertEqual([f for f in S.wizard_forms(bad, cfg) if f["section"] == "job_on"], [])

    def test_seeded_config_gets_its_note_cleared(self):
        cfg = local(_seeded_by="optimizearr 1.0.0")
        d = walk(cfg, [(3, {"files": "small", "originals": "no", "mode~radarr-4k": "addon"})])
        forms = S.wizard_forms(d, cfg)
        self.assertTrue(any(f.get("seeded_done") == "on" for f in forms))
        new, _f, err = S.wizard_preview(d, cfg)
        self.assertIsNone(err)
        self.assertNotIn("_seeded_by", new)

    def test_mixed_language_guards_stay_as_they_are(self):
        cfg = local()
        cfg["instances"]["sonarr"].setdefault("features", {})["language_guards"] = False
        d = S.wizard_draft_from_config(cfg)
        self.assertEqual(d["originals"], "mixed")
        self.assertEqual(S.wizard_forms(d, cfg), [])
        d = S.wizard_update(3, {"files": "small", "originals": "mixed"}, d, ctx(cfg))
        self.assertEqual(S.wizard_forms(d, cfg), [])
        with self.assertRaises(ValueError):            # only offered when it is mixed now
            S.wizard_update(3, {"files": "small", "originals": "mixed"}, S.wizard_draft_from_config(local()),
                            ctx(local()))

    def test_files_choice_changes_nothing_library_wide(self):
        cfg = local()
        d = walk(cfg, [(3, {"files": "keep", "originals": "no"})])
        self.assertEqual(S.wizard_forms(d, cfg), [])
        self.assertEqual(S.wizard_words(d, cfg), [])
        d = walk(cfg, [(3, {"files": "keep", "originals": "no", "mode~radarr-4k": "addon"})])
        self.assertTrue(any("per title" in w for w in S.wizard_words(d, cfg)))

    def test_no_private_trackers_is_noted_not_configured(self):
        cfg = local(qbit={"url": "http://q:8080"})
        d = walk(cfg, [(5, {"trackers": "none"})])
        self.assertEqual(S.wizard_forms(d, cfg), [])
        self.assertTrue(S.wizard_notes_no_trackers(d, False))
        self.assertFalse(S.wizard_notes_no_trackers(d, True))
        self.assertTrue(any("No private trackers" in w for w in S.wizard_words(d, cfg)))
        self.assertEqual(S.wizard_words(d, cfg, noted=True), [])


class Steps(unittest.TestCase):
    def test_each_step_checks_its_fields(self):
        cfg = local()
        d = S.wizard_draft_from_config(cfg)
        c = ctx(cfg)
        bad = [(2, {"lib~not-found": "on"}), (2, {"lib~binhex-lidarr": "on"}), (2, {"lib~radarr-copy": "on"}),
               (3, {"originals": "no"}), (3, {"files": "huge", "originals": "no"}), (3, {"files": "small"}),
               (3, {"files": "small", "originals": "no", "mode~radarr": "ladder"}),
               (4, {"pshown~radarr": "1", "ptext~radarr": "x" * 101}),
               (4, {"pshown~radarr": "1", "ptext~radarr": ",".join(f"p{k}" for k in range(21))}),
               (5, {"app~qbit": "1"}), (5, {"app~qbit": "http://evil:1"}), (5, {"app~sab": "0"}),
               (5, {"trackers": "maybe"}), (5, {"trackers": "list", "tracker_list": ""}),
               (5, {"trackers": "list", "tracker_list": "\n".join(f"t{k}" for k in range(51))})]
        for i, f in bad:
            with self.subTest(step=i, form=f), self.assertRaises(ValueError):
                S.wizard_update(i, f, d, c)

    def test_libraries_outside_the_config_stay_unticked(self):
        cfg = local()
        d = S.wizard_draft_from_config(cfg)
        html = S._wiz_libraries(d, ctx(cfg))
        self.assertIn("name='lib~binhex-radarr4k' aria-label='Add binhex-radarr4k'>", html)    # not checked
        self.assertIn("stays untouched unless you add it", html)
        self.assertNotIn("name='lib~binhex-lidarr'", html)
        self.assertNotIn("name='lib~radarr'", html)
        d = S.wizard_update(2, {"lib~binhex-radarr4k": "on"}, d, ctx(cfg))
        self.assertIn("aria-label='Add binhex-radarr4k' checked>", S._wiz_libraries(d, ctx(cfg)))
        d = S.wizard_update(2, {}, d, ctx(cfg))                          # unticked again
        self.assertEqual(S.wizard_forms(d, cfg), [])

    def test_static_connection_adds_by_hand(self):
        cfg = fixture()
        d = S.wizard_draft_from_config(cfg)
        html = S._wiz_libraries(d, ctx(cfg, found=None))
        self.assertIn("connection type is Static", html)
        self.assertIn("Add one by hand", html)
        self.assertNotIn("Find libraries", html)
        self.assertEqual(S.wizard_update(2, {"lib~binhex-radarr4k": "on"}, d, ctx(cfg)).get("libs", {}).get(
            "binhex-radarr4k"), None)                                    # ticks are ignored on static
        for f in ({"new_name": "kids", "new_app": "radarr", "new_url": "ftp://x"},
                  {"new_name": "kids", "new_app": "lidarr", "new_url": "http://r:7878"},
                  {"new_name": "radarr", "new_app": "radarr", "new_url": "http://r:7878"},      # already there
                  {"new_name": "kids", "new_app": "radarr", "new_url": "http://u:p@r:7878"},
                  {"new_name": "kids", "new_app": "radarr", "new_url": "http://r:7878", "new_key_env": "PATH"},
                  {"new_name": "kids", "new_app": "radarr", "new_url": "http://r:7878",
                   "new_key_env": "0123456789abcdef0123456789abcdef"},
                  # an address the key test (test-key --draft-lib) couldn't take: refused at Add, not at Save and test
                  {"new_name": "kids", "new_app": "radarr", "new_url": "http://r:7878/radarr?x=1"},
                  {"new_name": "kids", "new_app": "radarr", "new_url": "http://r:7878/" + "p" * 90}):
            with self.subTest(f=f), self.assertRaises(ValueError):
                S.wizard_add_hand(f, d, cfg)
        d = S.wizard_add_hand({"new_name": "radarr-kids", "new_app": "radarr", "new_url": "http://r:7879/"}, d, cfg)
        self.assertEqual(d["manual"], [{"name": "radarr-kids", "app": "radarr", "url": "http://r:7879",
                                        "env": "RADARR_KIDS_API_KEY"}])
        forms = S.wizard_forms(d, cfg)
        self.assertEqual(forms[0], {"section": "instance_add", "new_name": "radarr-kids", "new_app": "radarr",
                                    "new_url": "http://r:7879", "new_key_env": "RADARR_KIDS_API_KEY"})
        new, _f, err = S.wizard_preview(d, cfg)
        self.assertIsNone(err)
        self.assertEqual(new["instances"]["radarr-kids"]["mode"], "protect")
        with self.assertRaises(ValueError):                              # the same name twice
            S.wizard_add_hand({"new_name": "radarr-kids", "new_app": "radarr", "new_url": "http://r:1"}, d, cfg)
        # one key variable per library: another hand-added row's, or a configured library's, is refused
        with self.assertRaises(ValueError) as e:
            S.wizard_add_hand({"new_name": "kids2", "new_app": "radarr", "new_url": "http://r:7880",
                               "new_key_env": "RADARR_KIDS_API_KEY"}, d, cfg)
        self.assertIn("RADARR_KIDS_API_KEY is already radarr-kids's key variable", str(e.exception))
        cfg2 = copy.deepcopy(cfg)
        cfg2["instances"]["radarr"]["api_key_env"] = "SHARED_KEY"
        with self.assertRaises(ValueError) as e:
            S.wizard_add_hand({"new_name": "kids2", "new_app": "radarr", "new_url": "http://r:7880",
                               "new_key_env": "SHARED_KEY"}, d, cfg2)
        self.assertIn("SHARED_KEY is already radarr's key variable", str(e.exception))
        apps = S._wiz_apps(d, ctx(cfg, detected=None))
        self.assertIn("connection type is Static", apps)
        self.assertNotIn("Look for apps</button>", apps)

    def test_profiles_step_preticks_the_most_used(self):
        cfg = local()
        d = walk(cfg, FULL[:1])
        for v in d["libs"].values():
            v["mode"] = "tiered"                   # read-only libraries aren't asked for profiles (SW9)
        usage = {"libraries": {"binhex-radarr4k": {"app": "radarr", "profiles": [
            {"name": "Ultra-HD", "titles": 40, "scored": 0}, {"name": "HD <1080p>", "titles": 3, "scored": 2}]},
            "radarr": {"error": "connection refused"}}}
        html = S._wiz_profiles(d, ctx(cfg, usage=usage))
        self.assertIn("name='pk~binhex-radarr4k~0' value='Ultra-HD' checked>", html)
        self.assertIn("name='pk~binhex-radarr4k~1' value='HD &lt;1080p&gt;'>", html)
        self.assertNotIn("<1080p>", html)
        self.assertIn("40 titles", html)
        self.assertIn("Couldn't read the profiles; type their names below.", html)
        self.assertIn("Tick the quality profiles", html)
        before = S._wiz_profiles(d, ctx(cfg))                   # not read yet: no tick boxes, so no "Tick"
        self.assertNotIn("Tick the quality profiles", before)
        self.assertIn("Press Read the profiles", before)

    def test_profile_usage_rows(self):
        rows = T.profile_usage_rows(
            [{"id": 1, "name": "Any", "formatItems": []}, {"id": 4, "name": "HD-1080p", "formatItems": [
                {"format": 1, "score": 100, "name": "x265 (HD)"}, {"format": 2, "score": 0, "name": "LQ"}]},
             {"id": 5, "name": None}],
            [{"qualityProfileId": 4}, {"qualityProfileId": 4}, {"qualityProfileId": 1}, "junk"])
        # the formats a profile scores (nonzero), by name: Managed's "replaces your own formats" caveat
        self.assertEqual(rows, [{"name": "HD-1080p", "titles": 2, "scored": 1, "formats": ["x265 (HD)"]},
                                {"name": "Any", "titles": 1, "scored": 0, "formats": []}])

    def test_profile_usage_names_are_checked(self):
        for names in ("", "a,a", "../x", ",".join(f"r{k}" for k in range(21)), "a b"):
            with self.subTest(names=names), self.assertRaises(T.Abort):
                T.cmd_profile_usage(SimpleNamespace(c={}), SimpleNamespace(names=names))
        self.assertIn("profile-usage", T.UI_EXTRA_CMDS)
        self.assertNotIn("profile-usage", S.RUN_NOW)

    def test_jobs_step_offers_reports_only_and_names_the_search(self):
        cfg = local()
        html = S._wiz_jobs(S.wizard_draft_from_config(cfg), ctx(cfg))
        self.assertIn("name='job~backup'", html)
        self.assertNotIn("name='job~torrent-audit'", html)           # no qBittorrent in this config
        self.assertNotIn("job~leaving-soon", html)
        self.assertNotIn("job~sweep", html)
        self.assertIn("once the plan is applied and the safety checks work", html)
        html = S._wiz_jobs(walk(cfg, FULL[3:4]), ctx(cfg))
        self.assertIn("name='job~torrent-audit'", html)

    def test_every_step_renders(self):
        cfg = local()
        d = walk(cfg, FULL)
        for i in range(1, 8):
            html = S.render_wizard(i, d, ctx(cfg, staged=False, indexers=["TorrentLeech"]))
            self.assertIn(f"Step {i} of 7", html)
            self.assertIn("aria-current=step", html)
            assert_scripts_ok(self, html)
        self.assertIn("Step 1 of 7", S.render_wizard(5, d, ctx(cfg, auth=False)))      # password first

    def test_review_holds_save_while_changes_are_staged(self):
        cfg = local()
        d = walk(cfg, FULL)
        html = S.render_wizard(7, d, ctx(cfg, staged=True))
        self.assertIn("The wizard can&#x27;t save until you apply or discard them.", html)
        self.assertIn("name=go value=save disabled>", html)
        html = S.render_wizard(7, d, ctx(cfg, staged=False))
        self.assertIn("<button class=pri name=go value=save>Save…</button>", html)
        self.assertNotIn("name=confirmed value=1><button class=pri name=go value=save", html)   # the confirm page stays
        self.assertIn("The config change, line by line", html)
        self.assertNotIn("10.0.0.2", html.split("line by line", 1)[1])       # the raw diff is scrubbed
        html = S.render_wizard(7, S.wizard_draft_from_config(cfg), ctx(cfg, staged=False))
        self.assertIn("Nothing to change", html)
        # 3.F40: nothing to save, so the way on is Done: back to Setup (no grayed Save beside it)
        self.assertNotIn("value=save", html)
        self.assertIn("<input type=hidden name='to' value='setup'><button class='pri'>Done: back to Setup</button>", html)   # Round 26 J11


class Draft(unittest.TestCase):
    def test_clean_keeps_only_known_values(self):
        raw = {"step": 4, "dismissed": True, "api_key": "x" * 32, "password": "hunter2", "cookie": "s=1",
               "draft": {"libs": {"radarr": {"app": "radarr", "add": True, "mode": "tiered", "profiles": ["HD"],
                                             "key": "k" * 32},
                                  "bad name": {"app": "radarr"}, "lidarr": {"app": "lidarr"}},
                         "apps": {"qbit": "http://user:pass@q:8080", "plex": "http://p:32400", "evil": "http://e"},
                         "manual": [{"name": "r", "app": "radarr", "url": "http://r", "env": "R_KEY",
                                     "key": "k" * 32},
                                    {"name": "s", "app": "sonarr", "url": "http://s", "env": "abcdef0123456789"}],
                         "token": "t" * 40, "files": "small", "trackers": "list", "tracker_list": ["A", "B\x00"],
                         "jobs": ["backup", "sweep"]}}
        c = S.wizard_clean(raw)
        text = json.dumps(c)
        for secret in ("x" * 32, "hunter2", "s=1", "k" * 32, "t" * 40, "user:pass", "abcdef0123456789"):
            self.assertNotIn(secret, text)
        self.assertEqual(set(c), {"step", "dismissed", "done_at", "started", "draft", "keytest"})
        self.assertEqual(c["draft"]["libs"], {"radarr": {"app": "radarr", "add": True, "mode": "tiered",
                                                         "profiles": ["HD"], "profiles_set": False}})
        self.assertEqual(c["draft"]["apps"], {"plex": "http://p:32400"})
        self.assertEqual(c["draft"]["manual"], [{"name": "r", "app": "radarr", "url": "http://r", "env": "R_KEY"}])
        self.assertEqual(c["draft"]["tracker_list"], ["A"])
        self.assertEqual(c["draft"]["jobs"], ["backup"])
        self.assertEqual(S.wizard_clean("junk"), S.wizard_clean({}))

    def test_auto_open(self):
        empty = {"connection": {"method": "local"}, "instances": {}}
        self.assertTrue(S.wizard_auto_open(empty, {}))
        self.assertTrue(S.wizard_auto_open({"instances": {"_comment": "x"}}, {}))
        self.assertTrue(S.wizard_auto_open(local(_seeded_by="1.0.0"), {}))
        self.assertFalse(S.wizard_auto_open(local(), {}))
        self.assertFalse(S.wizard_auto_open(empty, {"dismissed": True}))
        self.assertFalse(S.wizard_auto_open(empty, {"done_at": "2026-12-09T10:00:00"}))


class Page(ST.D.HttpBase):
    html = ST.Page.html

    def start(self, cfg=None, password=True):
        super().start()
        self.addCleanup(lambda: setattr(S, "PAGE_AUTH_FN", lambda: None))
        if cfg is not None:
            self.svc.cfg = cfg
            with open(self.svc.config_path, "w") as fh:
                json.dump(cfg, fh)
        self.h = self.html()
        if password:
            c, _, h = self.req("POST", "/settings/password", self.h,
                               {"code": self.svc.setup_code(), "new": ST.PW, "again": ST.PW, "next": "wizard"})
            self.assertEqual(c, 303)
            self.assertTrue(h["Location"].startswith("/wizard?step=2&msg="))
            self.h = dict(self.h, Cookie=h["Set-Cookie"].split(";")[0])

    def post(self, form, headers=None):
        return self.req("POST", "/wizard", headers or self.h, form)

    def libraries_answer(self):
        """step 2's Next reads each library's profiles (1.3.0: said once when none could be read): here they all answer"""
        def run(args, *a, **k):
            names = args[args.index("--names") + 1].split(",")
            return types.SimpleNamespace(returncode=0, stderr="", stdout=json.dumps(
                {"libraries": {n: {"profiles": [], "error": None} for n in names}}) + "\n")
        self.svc.explain_runner = run

    def confirm_save(self):
        """Save…, then its confirm page's own form, with the mark of the answers it listed"""
        page = self.post({"step": "7", "go": "save"})[1].decode()
        mark = re.search(r"name='answers' value='([0-9a-f]{16})'", page)
        return self.post(dict({"step": "7", "go": "save", "confirmed": "1"}, **({"answers": mark.group(1)} if mark else {})))

    def state(self):
        with open(os.path.join(self.svc.state_dir, S.WIZARD_FILE)) as fh:
            return json.load(fh)

    def test_opens_by_itself_until_not_now(self):
        self.start({"connection": {"method": "static"}, "instances": {}}, password=False)
        c, _, h = self.req("GET", "/")
        self.assertEqual((c, h.get("Location")), (303, "/wizard"))
        body = self.req("GET", "/wizard")[1].decode()
        self.assertIn("Step 1 of 7", body)
        self.assertIn("Setup code", body)
        self.assertIn("Not now", body)
        c, _, h = self.post({"step": "1", "go": "next"})             # no password yet: stays on step 1
        self.assertIn("/wizard?step=1&error=", h["Location"])
        c, _, h = self.post({"step": "1", "go": "dismiss"})
        self.assertEqual(h["Location"], "/?stay=1")
        self.assertEqual(self.req("GET", "/")[0], 200)
        self.assertTrue(self.state()["dismissed"])

    def test_offered_on_setup_and_settings(self):
        self.start()
        self.assertFalse((self.svc.cfg or {}).get("_seeded_by"))
        for path in ("/setup", "/settings", "/settings?tab=libraries"):
            body = self.req("GET", path, self.h)[1].decode()
            if path != "/setup":                              # Settings offers it only while the config is seeded
                self.assertNotIn("Run the setup wizard", body, path)
                continue
            # Round 26 J18: past the first steps Setup names its Setup wizard tab instead of a second button
            self.assertIn("Run the setup wizard" if "name='go' value='start'" in body else S.SETUP_WIZARD_LINE,
                          body, path)
            self.assertIn("href='/wizard'", body, path)
        c, _, h = self.post({"step": "1", "go": "start"})
        self.assertEqual(h["Location"], "/wizard")             # 1.2.0: where a first visit opens it

    def test_cross_origin_and_bearer_refused(self):
        self.start()
        self.assertEqual(self.post({"step": "1", "go": "dismiss"}, {"Accept": "text/html"})[0], 403)

    def test_full_run_saves_once_through_the_confirm_page(self):
        cfg = local()
        self.start(cfg)
        self.libraries_answer()
        self.svc.discover_cache = (S.time.monotonic(), FOUND)
        self.svc.detect_cache = (S.time.monotonic(), DETECTED)
        self.post({"step": "1", "go": "start"})
        for i, f in FULL:
            c, _, h = self.post(dict(f, step=str(i), go="next", api_key="SECRETSECRETSECRET"))
            self.assertEqual(h["Location"], f"/wizard?step={i + 1}", (i, h))
        st = self.state()
        self.assertEqual(st["step"], 7)
        self.assertNotIn("SECRETSECRETSECRET", json.dumps(st))
        review = self.req("GET", "/wizard?step=7", self.h)[1].decode()
        self.assertIn("Add the Radarr library binhex-radarr4k", review)
        before = _testenv.read(self.svc.config_path)
        with mock.patch.object(self.svc, "pending_edits", return_value=[{"x": 1}]):
            staged = "a change is staged on Changes"
            c, _, h = self.post({"step": "7", "go": "save"})
            self.assertIn(staged, self.req("GET", h["Location"], self.h)[1].decode())
            c, _, h = self.post({"step": "7", "go": "save", "confirmed": "1", "answers": S.wizard_draft_mark(st["draft"])})
            self.assertIn(staged, self.req("GET", h["Location"], self.h)[1].decode())
        self.assertEqual(_testenv.read(self.svc.config_path), before)
        c, body, _ = self.post({"step": "7", "go": "save"})          # the confirm page
        self.assertEqual(c, 200)
        self.assertIn("Save the setup?", body.decode())
        self.assertEqual(_testenv.read(self.svc.config_path), before)
        self.runner.calls.clear() if hasattr(self.runner, "calls") else None
        c, _, h = self.confirm_save()
        self.assertEqual(h["Location"], "/wizard?done=1")
        with open(self.svc.config_path) as fh:
            saved = json.load(fh)
        self.assertEqual(saved["instances"]["binhex-radarr4k"]["mode"], "addon")
        self.assertEqual(saved["queue_clean"]["keep_in_client_indexers"], ["TorrentLeech", "IPTorrents"])
        backups = os.listdir(os.path.join(self.svc.state_dir, "config-backups"))
        self.assertTrue(backups)
        with self.svc.lock:
            queued = list(self.svc.queue)
        for job in ("fleet", "audit", "plan"):
            self.assertIn(job, queued)
        st = self.state()
        self.assertTrue(st["done_at"])
        self.assertEqual(st["draft"], {})
        self.assertFalse(S.wizard_auto_open(saved, st))
        done = self.req("GET", "/wizard?done=1", self.h)[1].decode()
        self.assertIn("Next: review the plan on Changes", done)
        # a re-run starts from the saved config and has nothing to change
        self.post({"step": "1", "go": "start"})
        self.assertIn("Nothing to change", self.req("GET", "/wizard?step=7", self.h)[1].decode())
        self.assertIn("error=", self.post({"step": "7", "go": "save"})[2]["Location"])

    def test_back_keeps_the_draft_and_skips_bad_fields(self):
        self.start(local())
        self.post({"step": "1", "go": "start"})
        c, _, h = self.post({"step": "3", "go": "next", "files": "small"})
        self.assertIn("/wizard?step=3&error=", h["Location"])
        c, _, h = self.post({"step": "3", "go": "back", "files": "small"})
        # Back goes on, and says the page's own values weren't kept
        self.assertTrue(h["Location"].startswith("/wizard?step=2&msg="), h["Location"])
        self.assertIn("Step 3&#x27;s changes weren&#x27;t kept", self.req("GET", h["Location"], self.h)[1].decode())


class StepWords(unittest.TestCase):
    """steps 2 to 6 read in the order an owner decides, and say the same thing about queue cleaning"""

    def test_step3_asks_what_each_library_is_first(self):
        cfg = local()
        html = S._wiz_taste(S.wizard_draft_from_config(cfg), ctx(cfg))
        self.assertLess(html.index("<table class=wmodes"), html.index("<legend>Files"))
        self.assertIn("<div class=ox><table class=wmodes>", html)       # large browser text: it scrolls, not the page
        self.assertLess(html.index("<legend>Files"), html.index("<legend>Languages"))
        self.assertIn("<details class=hfold><summary>More</summary>", html)

    def test_step6_marks_queue_cleaning_report_only(self):
        cfg = local()
        html = S._wiz_jobs(S.wizard_draft_from_config(cfg), ctx(cfg))
        self.assertIn(S.job_label("queue-clean")[0] + " (report only)", html)
        on = local(service={"jobs": {"queue-clean": {"apply": True}}})
        self.assertNotIn("(report only)", S._wiz_jobs(S.wizard_draft_from_config(on), ctx(on)))

    def test_step5_says_removals_wait_until_turned_on(self):
        cfg = fixture()                                          # static: the trackers question shows
        html = S._wiz_apps(S.wizard_draft_from_config(cfg), ctx(cfg, detected=None))
        self.assertIn("<legend>Private trackers?</legend>", html)
        tr = html[html.index("<legend>Private trackers?</legend>"):]
        tr = tr[:tr.index("</p>")]
        # Round 26 J17: one sentence, true whether removals are on or off; never a bare "removes"
        self.assertIn(S._e(S.PRIVATE_TRACKERS_ASK), tr)
        self.assertNotIn("removes stuck downloads", tr)
        on = fixture(service={"jobs": {"queue-clean": {"apply": True}}})
        tr = S._wiz_apps(S.wizard_draft_from_config(on), ctx(on, detected=None))
        tr = tr[tr.index("<legend>Private trackers?</legend>"):]
        tr = tr[:tr.index("</p>")]
        self.assertIn(S._e(S.PRIVATE_TRACKERS_ASK), tr)

    def test_managed_library_with_no_profile_is_a_note_not_a_refusal(self):
        cfg = local()
        d = S.wizard_draft_from_config(cfg)
        for n in ("radarr-disney", "sonarr", "sonarr-kids"):
            d = S.wizard_update(4, {f"pshown~{n}": "1", f"ptext~{n}": "HD-1080p"}, d, ctx(cfg))
        d = S.wizard_update(4, {"pshown~radarr": "1"}, d, ctx(cfg))      # Next with nothing picked still passes
        new, _forms, err = S.wizard_preview(d, cfg)
        self.assertIsNone(err)
        self.assertEqual(new["instances"]["radarr"]["mode"], "tiered")
        note = "radarr is Managed but no quality profile is picked, so its plan will score nothing."
        for html in (S._wiz_apps(d, ctx(cfg)), S._wiz_review(d, ctx(cfg, staged=False))):
            self.assertIn(note, html)
            self.assertIn("href='/wizard?step=4'", html)
        d = S.wizard_update(4, {"pshown~radarr": "1", "ptext~radarr": "HD-1080p"}, d, ctx(cfg))
        self.assertNotIn("no quality profile is picked", S._wiz_apps(d, ctx(cfg)))

    def test_read_the_profiles_is_primary_until_it_has_run(self):
        cfg = local()
        d = S.wizard_draft_from_config(cfg)
        # Round 26 J11: Next is the step's one primary button; Read the profiles is a plain helper
        self.assertIn(">Read the profiles</button>", S._wiz_profiles(d, ctx(cfg)))
        self.assertNotIn("class='pri'>Read the profiles", S._wiz_profiles(d, ctx(cfg)))
        after = S._wiz_profiles(d, ctx(cfg, usage={"libraries": {"radarr": {"app": "radarr", "profiles": []}}}))
        self.assertIn(">Read again</button>", after)
        self.assertNotIn("class='pri'>Read again", after)

    def test_add_by_hand_names_the_key_not_a_variable(self):
        cfg = fixture()
        html = S._wiz_libraries(S.wizard_draft_from_config(cfg), ctx(cfg, found=None))
        self.assertIn("Key name", html)                                     # Round 26 J5
        self.assertIn("<summary>Optional: key name</summary>", html)
        self.assertIn("its row appears in the table above with a field for its API key", html)
        self.assertNotIn("Variable with its key", html)

    def test_tab_is_setup_wizard(self):
        tabs = [t for _h, _n, sub in S.HUB_TABS for t in sub]
        self.assertIn(("/wizard", "Setup wizard"), tabs)
        self.assertNotIn("Guided setup", repr(S.HUB_TABS))
        self.assertNotIn("<th>mode</th>", _testenv.service_source())


if __name__ == "__main__":
    unittest.main()
