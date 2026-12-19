"""A library whose appdata folder is gone (deleted, or an archived copy seeded before 1.0.1 skipped those): the
cause names the fix, removing it on Settings → Libraries (nothing is removed for the owner); and a library taken out of
the config is no longer named by a stored report. Run from the tool folder: python3 -m unittest discover -s tests -v"""
import io, json, os, shutil, sys, tempfile, unittest
from contextlib import redirect_stdout
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
sys.path.insert(0, HERE)
import _testenv  # noqa: E402,F401  each test starts clean (tests/_testenv.py)
import arrtool as T  # noqa: E402
import service as S  # noqa: E402
import test_integration as I  # noqa: E402

GONE = "_archive-20261205_binhex-sonarr-1"


class Connect(unittest.TestCase):
    def model(self, method):
        m = T.Model(config_path=I.CONFIG, need_overlay=False)
        m.c["connection"] = {"method": method, "host": "10.0.0.2", "appdata": "/mnt/user/appdata"} \
            if method != "static" else {"method": "static"}
        m.c["instances"][GONE] = {"app": "sonarr", "mode": "protect"}
        return m

    def test_a_local_library_with_no_folder_says_its_folder_is_gone(self):
        m = self.model("local")
        with mock.patch.object(T, "discover", lambda mm: {}), redirect_stdout(io.StringIO()):
            T.connect(m)
        self.assertEqual(m.connect_errors[GONE], T.APPDATA_GONE_WORDS)
        self.assertIn(GONE, m.unreachable_ro)
        self.assertEqual(T.unreachable_hint(m, GONE), f"{GONE}: configured but {T.APPDATA_GONE_WORDS}")
        self.assertIn(GONE, m.c["instances"])                 # nothing is removed

    def test_an_archived_folder_that_answers_with_a_dead_key_says_so_too(self):
        m = self.model("local")
        with mock.patch.object(T, "discover", lambda mm: {GONE: ("http://127.0.0.1:9/api/v3", "k")}), \
                mock.patch.object(T.Client, "_sleep", staticmethod(lambda s: None)), redirect_stdout(io.StringIO()):
            m.probe_waits = []
            T.connect(m)
        self.assertEqual(m.connect_errors[GONE], T.APPDATA_GONE_WORDS)

    def test_a_static_connection_is_not_told_about_folders(self):
        m = self.model("static")
        with mock.patch.object(T, "discover", lambda mm: {}), redirect_stdout(io.StringIO()):
            T.connect(m)
        self.assertNotIn(GONE, m.connect_errors)


class Pages(unittest.TestCase):
    def test_the_fix_is_remove_on_settings_libraries(self):
        h = S.error_fix_html(T.APPDATA_GONE_WORDS, lib=GONE)
        self.assertIn(f"href='/settings?tab=libraries&amp;remove={GONE}#rmlib-{GONE}'>Remove it on Settings → "
                      "Libraries</a>", h)
        self.assertNotIn("tab=keys", h)
        self.assertEqual(S._why_down(T.APPDATA_GONE_WORDS)[0], "has no appdata folder any more")
        links = S.unreachable_links([GONE], {GONE: T.APPDATA_GONE_WORDS})
        self.assertIn("Remove it on Settings", links)

    def test_setup_step_offers_remove_not_run_now(self):
        st = {"gone_libs": [GONE], "jobs": {}}
        a = S.setup_action("every library reachable", st)
        self.assertIn(f"href='/settings?tab=libraries&amp;remove={GONE}#rmlib-{GONE}'", a)
        self.assertNotIn("tab=keys", a)
        self.assertIn("tab=keys", S.setup_action("every library reachable", {"jobs": {}}))

    def test_remove_row_is_opened_by_its_link(self):
        v = {"modes": {"radarr": {"app": "radarr", "mode": "protect"}, GONE: {"app": "sonarr", "mode": "protect"}},
             "remove": GONE}
        h = S.render_instance_forms(v)
        self.assertIn("<details class=hfold open><summary>Remove a library</summary>", h)
        self.assertIn(f"<tr id='rmlib-{GONE}'>", h)
        self.assertNotIn("hfold open><summary>Remove", S.render_instance_forms(dict(v, remove=None)))


class RemovedLibraries(unittest.TestCase):
    def test_a_stored_report_names_only_libraries_the_config_has(self):
        tmp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, tmp, True)
        with open(os.path.join(tmp, S.REPORTS["fleet"]), "w") as fh:
            json.dump({"at": "2026-12-12T10:00:00", "instances": {}, "unreachable": [GONE, "sonarr"],
                       "connect_errors": {GONE: T.APPDATA_GONE_WORDS, "sonarr": "connection refused"}}, fh)

        class Svc:
            state_dir = tmp
            cfg = {"instances": {"radarr": {}, "sonarr": {}}}
        rep = S.Service.report(Svc(), "fleet")
        self.assertEqual(rep["unreachable"], ["sonarr"])
        self.assertEqual(set(rep["connect_errors"]), {"sonarr"})
        Svc.cfg = {"instances": {"radarr": {}}}
        self.assertEqual(S.Service.report(Svc(), "fleet")["unreachable"], [])   # removed: resolved
        with open(os.path.join(tmp, S.REPORTS["fleet"])) as fh:
            self.assertIn(GONE, fh.read())                                      # the file itself is left as it is
        self.assertEqual(S.current_libs_only({"not_read": [GONE, "radarr"], "unread": {GONE: "x"}},
                                             Svc.cfg)["not_read"], ["radarr"])


class UnderscoreLibraries(unittest.TestCase):
    """arrtool loads every object under instances as a library, "_archive-…" names too (1.0.0's first start seeded
    archived appdata copies that way): the page lists them, marked, with Remove…, instead of hiding them"""
    CFG = {"connection": {"method": "local", "host": "10.0.0.2", "appdata": "/mnt/user/appdata"},
           "instances": {"sonarr": {"app": "sonarr", "mode": "protect"},
                         GONE: {"app": "sonarr", "mode": "protect", "archived": True},
                         "_archive-20261205_binhex-radarr": {"app": "radarr", "mode": "protect", "archived": True}}}

    def load(self, instances):
        """what arrtool itself does with this instances section: the page's idea of a library must match it"""
        import copy
        d = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, d, True)
        with open(I.CONFIG) as fh:
            c = json.load(fh)
        c["instances"] = copy.deepcopy(instances)
        p = os.path.join(d, "instances.json")
        with open(p, "w") as fh:
            json.dump(c, fh)
        return T.Model(config_path=p, overlay_path=os.path.join(d, "o.json"), need_overlay=False)

    def test_the_fixture_is_a_config_arrtool_loads(self):
        self.assertEqual(sorted(self.load(self.CFG["instances"]).c["instances"]), sorted(self.CFG["instances"]))

    def test_arrtool_refuses_a_comment_string_under_instances_and_says_why(self):
        for bad in ("a note", None, ["x"], {"text": "x"}):
            with self.subTest(repr(bad)):
                inst = dict(self.CFG["instances"], _comment=bad)
                with self.assertRaises(T.Abort) as cm:
                    self.load(inst)
                msg = str(cm.exception)
                if isinstance(bad, dict):                # an object is a library, refused for its own missing app
                    self.assertIn("_comment", msg)
                else:
                    self.assertIn("instance _comment must be an object", msg)
                    self.assertNotIn("['e'", msg)

    def test_a_library_object_is_a_library_and_a_comment_is_not(self):
        self.assertTrue(S.config_library(GONE, {"app": "sonarr"}))
        self.assertFalse(S.config_library("_comment", "a note"))
        self.assertFalse(S.config_library("_notes", {"text": "x"}))
        self.assertEqual(S.read_only_libs(self.CFG)[0], ["sonarr", GONE, "_archive-20261205_binhex-radarr"])

    def test_it_can_be_removed_and_is_marked(self):
        import copy
        cfg = copy.deepcopy(self.CFG)
        mutate, what = S.instance_remove_mutation({"instance": GONE}, cfg)
        mutate(cfg)
        self.assertNotIn(GONE, cfg["instances"])
        with self.assertRaises(ValueError):
            S.instance_remove_mutation({"instance": "_comment"}, dict(self.CFG, instances=dict(
                self.CFG["instances"], _comment="a note")))
        h = S.render_instance_forms({"modes": {"sonarr": {"app": "sonarr", "mode": "protect"},
                                               GONE: {"app": "sonarr", "mode": "protect"}}})
        self.assertIn(f"<tr id='rmlib-{GONE}'><td><b>{GONE}</b> <span class='pill p-mut'>archived copy</span>", h)


class JobResult(unittest.TestCase):
    def test_a_long_result_is_one_short_line_with_the_rest_folded(self):
        t = ("binhex-radarr: 48 differences from desired state; binhex-radarr-disney: 49 differences from desired "
             "state; binhex-sonarr: 3 differences; 'Large x264 (legacy import)' missing")
        h = S.job_result_html(t)
        summary = h[h.index("<summary"):h.index("</summary>")]
        self.assertIn("48 formats or scores differ from what Optimizearr set", summary)   # arrtool's "difference(s) from desired state" (7.3)
        self.assertIn("· 3 more", summary)
        self.assertNotIn("disney", summary)
        self.assertEqual(h.count("<li>"), 4)
        self.assertEqual(S.job_result_html("3 libraries read"), "<div class=mut>3 libraries read</div>")
        self.assertEqual(S.job_result_html(""), "")
        jobs = {"drift": {"enabled": True, "summary": "DRIFT: " + t, "rc": 1}}     # rc 1 is findings with its headline
        self.assertIn("<details class=jres>", S.render_jobs(jobs, S.datetime.datetime.now()))


if __name__ == "__main__":
    unittest.main()
