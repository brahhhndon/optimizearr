"""Words, counts and flows: each page says what is true. Offline.
Run: python3 -m unittest discover -s tests -v"""
import csv, datetime, json, os, re, sys, tempfile, time, unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.dirname(HERE))
import _testenv  # noqa: E402,F401  each test starts clean (tests/_testenv.py)
import service as S  # noqa: E402

SRC = _testenv.service_source()


def item(area, what, **kw):
    d = {"id": f"{area}:-:{what.lower()}", "area": area, "library": None, "what": what, "detail": "", "fix": "x",
         "cmd": None, "link": None, "overlay": None, "ignored": False}
    d.update(kw)
    return d


class Auth(unittest.TestCase):
    def setUp(self):
        self._auth = S.PAGE_AUTH_FN
        S.PAGE_AUTH_FN = lambda: "password"

    def tearDown(self):
        S.PAGE_AUTH_FN = self._auth


class Find(unittest.TestCase):
    def test_audit_time_reads_as_people_read_it(self):
        at = datetime.datetime.now() - datetime.timedelta(hours=3, microseconds=96377)
        h = S.render_find_titles("PixelForge", [], 0, audit_at=at)
        self.assertIn("<time title=", h)
        self.assertNotIn("&lt;time", h)
        self.assertNotRegex(h, r"\d\d:\d\d:\d\d\.\d+")                    # no raw datetime with microseconds


class Labels(unittest.TestCase):
    def test_no_doubled_wait(self):
        self.assertNotIn('label="Interactive Search (1–2 min)"', SRC)


class SweepActivity(unittest.TestCase):
    def test_targets_left_uses_the_recheck_window(self):
        with tempfile.TemporaryDirectory() as d:
            with open(os.path.join(d, "sweep-targets.csv"), "w", newline="") as fh:
                w = csv.DictWriter(fh, ["instance", "id", "season", "skip"])
                w.writeheader()
                for i in range(5):
                    w.writerow({"instance": "radarr", "id": i, "season": "", "skip": ""})
            with open(os.path.join(d, "sweep-state.json"), "w") as fh:
                json.dump({"radarr:0:": time.time(), "radarr:1:": time.time(), "radarr:2:": 1}, fh)
            a = S.sweep_activity(d, recheck_days=30)
            self.assertEqual(a["libraries"]["radarr"]["remaining"], 3)       # 2 searched lately are not left


class StatusHero(unittest.TestCase):
    def st(self, **kw):
        d = {"to_fix": {}, "pending_changes": 0, "jobs": {}}
        d.update(kw)
        return d

    def test_failing_job_is_never_all_good(self):
        h = S.needs_you_html(self.st(jobs={"audit": {"enabled": True, "rc": 2, "fails": 3},
                                           "fleet": {"enabled": True, "rc": 0}}))
        self.assertNotIn("All good", h)
        self.assertIn("<section class='needs hero bad haslist'>", h)
        self.assertIn("<b>Library audit failed</b>", h)

    def test_failed_config_check_counts(self):
        h = S.needs_you_html(self.st(jobs={"verify": {"enabled": False, "rc": 1, "fails": 1}}))
        self.assertNotIn("All good", h)

    def test_first_run_is_not_checked_yet(self):
        st = self.st(jobs={"audit": {"enabled": True}, "fleet": {"enabled": True}},
                     checklist=[["page password", False, ""], ["config edited", False, ""]], setup_na={})
        h = S.needs_you_html(st)
        self.assertNotIn("All good", h)
        self.assertIn("<b>Not checked yet.</b>", h)
        self.assertIn("href='/settings?tab=login'", h)                         # the step's own page

    def test_ideas_match_their_tabs(self):
        h = S.needs_you_html(self.st(to_fix={"newgroups": 2, "hdr": 1, "storage": 3}))
        # 1.1.2 (decision 6): three lists (two on Suggestions, one on Storage ideas), each counted once
        self.assertIn("<span class=nw><em>3</em> lists to decide</span></a></b>", h)
        self.assertRegex(S.fix_decide_line({"newgroups": 2, "hdr": 1, "storage": 3}),
                         r"3 lists to decide</b>: 2 lists on Suggestions \(.*\) and 1 list on Storage ideas \(")

    def test_help_names_no_missing_button(self):
        self.assertNotIn("Continue setup", SRC)


class ToFix(unittest.TestCase):
    def test_first_run_is_not_an_all_clear(self):
        h = S.render_fix([], checked=False)
        self.assertIn("Not checked yet", h)
        self.assertNotIn("No problems right now", h)

    def test_other_tabs_only_when_listed(self):
        h = S.render_fix([])
        self.assertIn("No problems right now.", h)
        self.assertNotIn("other tabs", h)
        h = S.render_fix([item("hdr", "Some HDR")], tab="problems")
        self.assertIn("other tabs", h)

    def test_staged_group_is_marked_and_not_counted(self):
        rows = [item("newgroups", "PixelForge", staged="x264 Tier 2"), item("newgroups", "QuietStorm")]
        h = S.render_fix(rows, tab="suggestions")
        self.assertIn("Staged: move to x264 Tier 2", h)
        self.assertRegex(h, r"Suggestions(<span class=sr> </span>)?<span class=c>1</span>")


class LeavingSoon(Auth):
    X = {"key": "tmdb:5", "id": 5, "title": "Gravity", "year": 2013}

    def test_hold_out_where_no_keep(self):
        h = S.ls_keep_btn("radarr", self.X, {"radarr": {}}, {})
        self.assertIn(">Hold out (this run only)</button>", h)
        self.assertIn("has no Keep profile", h)
        self.assertIn(">Stage: Keep this copy</button>", S.ls_keep_btn("radarr", self.X, {"radarr": {}}, {"radarr": ["Keep"]}))


class Backups(unittest.TestCase):
    def test_no_button_named_that_isnt_there(self):
        h = S.render_backups([])
        self.assertIn("No backups yet: the first apply takes one.", h)
        self.assertNotIn("button above", h)

    def test_one_name(self):
        for old in ("Arr settings backups", "Undo: backups", "the Backups page", "Settings → Config backups",
                    "the <a href='/plex'>Plex page</a>"):
            self.assertNotIn(old, SRC, old)


class ApplyConfirm(unittest.TestCase):
    def test_stale_plan_does_not_contradict_itself(self):
        h = S.apply_confirm_text({"plan": "2026-12-10T11:44:00"}, {}, {}, other_config=True)
        self.assertIn("titles moved between profiles", h)
        self.assertNotIn("Apply refuses if anything changed", h)
        self.assertIn("Apply refuses if anything changed", S.apply_confirm_text({"plan": "x"}, {}, {}))
        self.assertIn("<a href='/backups'>Undo an apply</a>", h)


class WizardDone(unittest.TestCase):
    def test_nothing_managed_skips_the_plan(self):
        st = {"jobs": {}, "checklist": [["config edited", False, "make one library Managed"]]}
        h = S.render_wizard_done(st, {}, None, [], managed=[])
        self.assertIn("Every library is Read only", h)
        self.assertNotIn("Open Changes", h)
        self.assertIn("make one library Managed", h)                        # why the step is still open
        self.assertIn("Open Changes", S.render_wizard_done(st, {}, None, [], managed=["radarr"]))

    def test_setup_step_after_the_wizard_names_no_missing_button(self):
        self.assertIn("setup wizard steps 3 and 4", SRC)


class ArrKeyTest(unittest.TestCase):
    """Save and test really tests a Radarr/Sonarr/Prowlarr key: one GET /system/status, read-only"""
    KEY = "0123456789abcdef0123456789abcdef"

    def run_test(self, kind, reply):
        import arrtool as T
        from unittest import mock
        seen = []

        class Fake:
            def __init__(self, base, key, app, name, protect, **kw):
                seen.append((base, key, protect))

            def get(self, path):
                seen.append(path)
                if isinstance(reply, Exception):
                    raise reply
                return reply
        if kind == "arr":
            c = {"connection": {"method": "static"},
                 "instances": {"radarr": {"url": "http://radarr.test:7878", "api_key_env": "RADARR_API_KEY"}}}
            env = "RADARR_API_KEY"
        else:
            c = {"connection": {"method": "static"}, "instances": {},
                 "prowlarr": {"url": "http://prowlarr.test:9696", "api_key_env": "PROWLARR_API_KEY"}}
            env = "PROWLARR_API_KEY"
        m = mock.Mock(c=c)
        with mock.patch.dict(os.environ, {env: self.KEY}), mock.patch.object(T, "Client", Fake):
            return T.test_key(m, env), seen

    def test_ok(self):
        res, seen = self.run_test("arr", {"appName": "Radarr", "version": "5.28.0"})
        self.assertEqual(res, [("API key (library: radarr)", True, "Radarr 5.28.0 answered")])
        self.assertEqual(seen, [("http://radarr.test:7878/api/v3", self.KEY, True), "/system/status"])  # protected

    def test_refused(self):
        res, _ = self.run_test("arr", RuntimeError("GET /system/status: HTTP 401 (wrong API key) Unauthorized"))
        self.assertFalse(res[0][1])
        self.assertTrue(res[0][2].startswith("radarr refused the key."), res[0][2])   # conn_words: the library named
        self.assertIn("HTTP 401", res[0][2])

    def test_not_reachable_names_the_address_never_the_key(self):
        res, _ = self.run_test("arr", OSError(f"Name or service not known {self.KEY}"))
        self.assertFalse(res[0][1])
        self.assertIn("in http://radarr.test:7878 wasn't found", res[0][2])
        self.assertNotIn(self.KEY, res[0][2])

    def test_not_an_arr(self):
        res, _ = self.run_test("arr", ["<html>"])
        self.assertFalse(res[0][1])

    def test_prowlarr_uses_v1(self):
        res, seen = self.run_test("prowlarr", {"appName": "Prowlarr", "version": "1.30"})
        self.assertTrue(res[0][1])
        self.assertEqual(seen[0][0], "http://prowlarr.test:9696/api/v1")

    def test_page_words(self):
        w = S.key_test_words(["OK     radarr API key: Radarr 5.28.0 answered", "TEST KEY: OK RADARR_API_KEY"])
        self.assertEqual(w, "radarr API key works: Radarr 5.28.0 answered.")
        self.assertNotIn("TEST KEY", S.key_test_words(["FAILED radarr API key: Radarr/Sonarr refused this key",
                                                       "TEST KEY: FAILED RADARR_API_KEY"]))


class Wanted(unittest.TestCase):
    def test_one_library_needs_only_its_key(self):
        import arrtool as T
        from unittest import mock
        m = mock.Mock(c={"connection": {"method": "static"}, "instances": {
            "radarr": {"url": "http://radarr.test:7878", "api_key_env": "RADARR_API_KEY"},
            "sonarr": {"url": "http://sonarr.test:8989", "api_key_env": "SONARR_API_KEY"}}})
        env = {k: v for k, v in os.environ.items() if k != "SONARR_API_KEY"}
        env["RADARR_API_KEY"] = "x" * 32
        with mock.patch.dict(os.environ, env, clear=True):
            m.discover_only = ["radarr"]
            self.assertEqual(list(T.discover(m)), ["radarr"])
            m.discover_only = None
            with self.assertRaises(T.Abort):
                T.discover(m)

    def test_not_set_is_not_refused(self):
        h = S.error_fix_html("environment variable not set: SONARR_API_KEY (API key for sonarr). Export it before "
                             "running, or save the key on the page's Settings")
        self.assertIn("No key is saved for it", h)
        self.assertNotIn("refused", h)
        self.assertNotIn("Export it", h)


class Wizard(unittest.TestCase):
    def test_example_address_is_checked_not_called_wrong(self):
        self.assertNotIn("still the example address", SRC)
        self.assertIn("same as the example: check it", SRC)

    def test_key_forms_come_back_to_the_step(self):
        rows = [{"env": "RADARR_API_KEY", "labels": ["radarr API key"], "state": "unset", "kind": "arr"}]
        h = S.inline_key_forms(rows, 2)
        self.assertIn("<input type=hidden name=next value=wizard><input type=hidden name=step value='2'>", h)
        self.assertNotIn("name=next", S.inline_key_forms(rows))

    def test_save_warnings(self):
        new = {"instances": {"radarr": {"mode": "protect", "url": "http://radarr:7878"},
                             "sonarr": {"mode": "protect", "url": "http://10.1.2.3:8989"}}}
        w = " ".join(S.wiz_save_warnings(new))
        self.assertIn("Every library is Read only: nothing will be planned", w)
        self.assertIn("radarr still uses the example address", w)
        self.assertEqual(S.wiz_save_warnings({"instances": {"radarr": {"mode": "tiered", "url": "http://10.0.0.2"}}}),
                         [])

    def test_wording(self):
        self.assertNotIn("Keys and passwords are never typed here", SRC)
        self.assertNotIn('": type "\n                   "the address of each one you use below', SRC)


class Setup(unittest.TestCase):
    def test_numbers_match_the_count(self):
        st = {"checklist": [["page password", True, ""], ["config edited", False, "x"],
                            ["sweep enabled", False, "y"], ["x264 text required", False, "z"]],
              "setup_na": {"sweep enabled": "not here"}, "jobs": {}}
        h = S.render_setup(st)
        self.assertIn("1 of 3 steps done.</span> <span class=ln>Next: <a", h)
        self.assertIn("1 more step is not needed here (not in the 3).", h)
        self.assertNotIn("to go.", h)
        self.assertNotIn("<span class=sr>4. </span>", h)
        self.assertIn("<span class=sr>3. </span>", h)


class Words(unittest.TestCase):
    def test_help_entries(self):
        terms = [t for t, _ in S.GLOSSARY]
        self.assertIn("Connection (static or local)", terms)
        self.assertIn("Language guards", terms)
        h = S.render_ladder({"library": None, "libraries": [], "edits": []})
        self.assertIn("No Managed library yet", h)
        self.assertNotIn("mode tiered", h)
        self.assertNotIn("TRaSH compare (Profiles)", SRC)

    def test_settings_intro_and_qbit(self):
        self.assertNotIn("Change a value and press Save: a confirm page shows", SRC)
        self.assertNotIn("qBittorrent 5.1 and later", SRC)

    def test_activity_words(self):
        self.assertEqual(S.write_words("PUT", "/library/collections"), "changed the Leaving Soon collection")


class KeepAdvice(unittest.TestCase):
    def test_loops_advise_keep_only_where_it_exists(self):
        # 1.1.2 (F3-06): the row shows Keep this copy… off, with the place to turn it on
        self.assertIn('f": Keep this copy is off until {n} has a Keep profile: tick one there."', SRC)


class Queue(unittest.TestCase):
    def test_no_nested_sentence(self):
        self.assertNotIn("once it is on (off now", SRC)


if __name__ == "__main__":
    unittest.main()
