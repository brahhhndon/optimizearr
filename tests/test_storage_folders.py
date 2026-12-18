"""Settings → General → Folders: storage.path_map from a form (as each client's card has its Folders), saved like any
other setting; the integrity scan, quarantine and the Storage check point at it instead of the config file. Offline.
Run: python3 -m unittest discover -s tests -v"""
import copy, os, sys, unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.dirname(HERE))
import _testenv  # noqa: E402,F401  each test starts clean (tests/_testenv.py)
import service as S  # noqa: E402
import test_container as C  # noqa: E402


def save(f, cfg):
    mutate, what = S.config_mutation(dict(f, section="storage_folders"), cfg)
    c = copy.deepcopy(cfg)
    mutate(c)
    return c, what


class Render(C.ServiceBase):
    def test_general_tab_has_the_folders_field(self):
        svc = self.service(jobs={})
        html = S.render_config_tab("general", S.settings_view(svc), "password")
        self.assertIn("<section id=folders>", html)
        self.assertIn("name=storage_path_map", html)
        self.assertIn("value=storage_folders", html)
        self.assertIn("Until you set them", html)
        svc.cfg = dict(svc.cfg, storage={"path_map": {"/data": "/host/media"}, "max_files": 9})
        html = S.render_config_tab("general", S.settings_view(svc), "password")
        self.assertIn("/data = /host/media</textarea>", html)

    def test_form_locks_on_a_staged_storage_edit_only(self):
        self.assertEqual(S.form_config_paths(S.render_folders_form({})), ["storage"])


class Save(unittest.TestCase):
    def test_saves_path_map_and_keeps_the_rest(self):
        c, what = save({"storage_path_map": "/data = /host/media\n\n/tv = /host/tv"}, {"storage": {"max_files": 9}})
        self.assertEqual(c["storage"], {"max_files": 9, "path_map": {"/data": "/host/media", "/tv": "/host/tv"}})
        self.assertIn("/data = /host/media", what)
        c, _ = save({"storage_path_map": "/data = /host/media"}, {})
        self.assertEqual(c["storage"], {"path_map": {"/data": "/host/media"}})

    def test_comment_keys_in_path_map_stay(self):
        cfg = {"storage": {"path_map": {"_note": "the media share", "/data": "/host/media"}}}
        form = S.render_folders_form(cfg)
        self.assertNotIn("the media share", form)                    # the field shows folders only
        self.assertIn("/data = /host/media</textarea>", form)
        c, _ = save({"storage_path_map": "/data = /host/media\n/tv = /host/tv"}, cfg)
        self.assertEqual(c["storage"]["path_map"], {"_note": "the media share", "/data": "/host/media",
                                                     "/tv": "/host/tv"})
        with self.assertRaises(ValueError):                         # the same folders: still nothing changed
            save({"storage_path_map": "/data = /host/media"}, cfg)

    def test_blank_takes_it_out_only_when_nothing_else_needs_it(self):
        c, _ = save({"storage_path_map": ""}, {"storage": {"path_map": {"/a": "/b"}}})
        self.assertNotIn("storage", c)
        with self.assertRaises(ValueError):
            save({"storage_path_map": ""}, {"storage": {"path_map": {"/a": "/b"}, "torrent_roots": ["/b/t"]}})

    def test_refusals(self):
        for bad in ("data = /host", "/a = ../b", "/a /b", "/a = /x/../y"):
            with self.assertRaises(ValueError, msg=bad):
                save({"storage_path_map": bad}, {})
        with self.assertRaises(ValueError):                         # same as now
            save({"storage_path_map": "/a = /b"}, {"storage": {"path_map": {"/a": "/b"}}})
        with self.assertRaises(ValueError):                         # a block of another shape is the file's
            save({"storage_path_map": "/a = /b"}, {"storage": ["x"]})


class Links(unittest.TestCase):
    def test_needs_setup_links_the_field(self):
        ew = S.last_run_words("integrity-scan", {"rc": 2, "summary": "INTEGRITY SCAN: needs storage.path_map (the "
                                                                     "arrs' paths as this machine sees them); nothing scanned"})
        self.assertIn(f"href='{S.FOLDERS_HREF}'", ew.fix)
        self.assertNotIn("config file", ew.fix)

    def test_snippet_points_at_the_form_and_reads_as_a_sentence(self):
        h = S.setup_snippet("storage")
        self.assertIn(S.FOLDERS_HREF, h)
        self.assertIn("Add this so storage-audit also checks the folders", h)
        self.assertNotIn("<p class=mut>So storage-audit", h)


if __name__ == "__main__":
    unittest.main()
