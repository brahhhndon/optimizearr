"""1.1.0 decision 5: Setup's checklist links the formats-and-ladder map (/wizard?map=1) with one line that isn't a
step: it never changes "N of M steps done" or the sidebar's Setup count, and it shows only while the map can say
something (a saved library that isn't Read only). Made-up names only."""
import os, re, sys, unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
sys.path.insert(0, HERE)
import _testenv  # noqa: E402,F401  each test starts clean (tests/_testenv.py)
import service as S  # noqa: E402
import test_container as C  # noqa: E402

LINK = f"<a href='{S.WIZARD_MAP_PATH}'>{S.SETUP_MAP_WORDS} →</a>"


def counts(page):
    """Setup's own words for how many steps are done, and how many table rows it lists"""
    m = re.search(r"(\d+) of (\d+) (?:needed )?steps done", page)
    return (m.groups() if m else None, page.count("<tr"))


class Helper(unittest.TestCase):
    def test_libraries_the_map_can_say_something_about(self):
        cfg = {"instances": {"radarr": {"app": "radarr", "mode": "tiered"},
                             "sonarr": {"app": "sonarr", "mode": "protect"},
                             "kids": {"app": "radarr", "mode": "addon"},
                             "_comment": "x"}}
        self.assertEqual(S.wizard_map_libraries(cfg), ["radarr", "kids"])
        for cfg in (None, {}, {"instances": []}, {"instances": {"sonarr": {"app": "sonarr", "mode": "protect"}}}):
            self.assertEqual(S.wizard_map_libraries(cfg), [], cfg)

    def test_the_line_only_with_a_library_to_map(self):
        self.assertEqual(S.setup_map_line({}), "")
        self.assertEqual(S.setup_map_line({"ladder_map": False}), "")
        self.assertIn(LINK, S.setup_map_line({"ladder_map": True}))
        self.assertNotIn("<tr", S.setup_map_line({"ladder_map": True}))       # a line, never a checklist row
        self.assertNotIn("class=stn", S.setup_map_line({"ladder_map": True}))  # never numbered


class OnSetup(C.ServiceBase):
    def test_managed_library_shows_the_line_and_counts_stay(self):
        svc = self.service()
        st = svc.status()
        self.assertTrue(st["ladder_map"])                     # the test config has Managed libraries
        progress = svc._setup_progress
        page = S.render_setup(st)
        self.assertIn(LINK, page)
        self.assertEqual(page.count(S.SETUP_MAP_WORDS), 1)
        without = S.render_setup(dict(st, ladder_map=False))
        self.assertNotIn(S.SETUP_MAP_WORDS, without)
        self.assertEqual(counts(page), counts(without))       # same "N of M", same rows
        self.assertEqual(svc._setup_progress, progress)       # the sidebar's Setup count reads this
        self.assertEqual(svc.status()["checklist"], st["checklist"])

    def test_every_library_read_only_omits_it(self):
        for c in self.cfg["instances"].values():
            if isinstance(c, dict):
                c["mode"] = "protect"
        st = self.service().status()
        self.assertFalse(st["ladder_map"])
        self.assertNotIn(S.SETUP_MAP_WORDS, S.render_setup(st))

    def test_shown_when_every_step_is_done_too(self):
        st = self.service().status()
        st["checklist"] = [(k, True, h) for k, _, h in st["checklist"]]
        page = S.render_setup(st)
        self.assertIn("steps done", page)
        self.assertIn(LINK, page)


if __name__ == "__main__":
    unittest.main()
