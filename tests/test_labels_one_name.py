"""Labels: one name per thing on the page, and the words say what the button does.
Run: python3 -m unittest discover -s tests -v"""
import os, sys, unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.dirname(HERE))
import _testenv  # noqa: E402,F401
import service as S  # noqa: E402

SRC = _testenv.service_source()


class Labels(unittest.TestCase):
    def test_usenet_is_never_blocklisted_in_the_glossary(self):
        rf = dict(S.GLOSSARY)["Remove Failed"]
        self.assertIn("never blocklists a Usenet download", rf)
        self.assertNotIn("blocklists a Usenet download only", rf)

    def test_one_count_for_problems_everywhere(self):
        tf = {"queue": 4, "misscored": 3, "hdr": 2, "storage": 6}
        h = S.needs_you_html({"to_fix": tf, "jobs": {}})
        # 1.1.2 (decision 6): to decide counts lists (hdr, storage), each a link
        self.assertIn("<em>7</em> problems</span></a></b> <span class=vsub><span class=nw><span class=vdot>· </span>"
                      "<a class=vlk href='/fix?tab=suggestions#to-decide'>2 lists to decide</a></span></span>", h)
        self.assertEqual(S.tab_counts(tf)["problems"], 7)                       # the sidebar badge's number
        self.assertNotIn("things') to fix", SRC)
        self.assertIn("plural(ftc['problems'], 'problem')", SRC)                 # the weekly report's headline

    def test_buttons_carry_their_verb(self):
        self.assertNotIn("Search it again", SRC)
        self.assertNotIn('"Resume them…"', SRC)
        self.assertIn("Start the torrents paused for low space…", SRC)
        self.assertIn("Start the torrents paused for the mover…", SRC)
        self.assertNotIn('"30 d"', SRC)

    def test_one_delete_label_and_area_names(self):
        self.assertNotIn("Delete file and search…", SRC)
        self.assertNotIn('label="Replace corrupt file…"', SRC)
        self.assertEqual(S.FIX_AREAS["decode"], "Files that won't play · integrity scan")
        self.assertEqual(S.FIX_AREAS["problem"], "Broken now")    # the name Status uses (round 26, D6)
        self.assertEqual(S.FIX_TABS["storage"][0], "Storage ideas")

    def test_ladders_and_lanes_in_words(self):
        self.assertEqual(S.mode_words("tiered", "standard"), "Managed")         # plain Managed on the usual ladders
        self.assertEqual(S.mode_words("tiered", "tv"), "Managed")
        self.assertEqual(S.mode_words("tiered", "kids"), "Managed (kids ladder)")  # a ladder of the config's own
        self.assertEqual(S.sweep_lane_words("cf_score"), "x265 below its best rank")
        self.assertEqual(S.search_key_label("sonarr:9:2"), "a title not in the last audit (sonarr, id 9) · season 2")


class AppsExtraSections(unittest.TestCase):
    def test_other_jobs_sections_survive_the_library_rows(self):
        """the library rows' "details ↓" link once had the same name as the other jobs' sections, so Apps ended in a
        stray "· details ↓" and those sections were lost"""
        rep = {"at": "2026-12-10T10:00:00+00:00", "instances": {
            "radarr": {"app": "radarr", "version": "5.28.0", "health": [], "protected": False,
                       "findings": [{"sev": "info", "id": "unused-tag", "msg": "tag 'x' is used by nothing",
                                     "fix": "Settings → Tags: delete it"}]}}}
        h = S.render_fleet(rep, extra=("<section id=xtra><h2>Arr backups</h2><p>EXTRA-SECTION</p></section>",))
        self.assertIn("EXTRA-SECTION", h)
        self.assertEqual(h.count(">1 note ↓</a>"), 1)                 # 1.0.8 C3: the row links its fold once


if __name__ == "__main__":
    unittest.main()
