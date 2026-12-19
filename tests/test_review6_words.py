"""Review 6, section F2 (words): one test per pattern, so the wording can't come back. Most read the screenshot demo
(docs/screenshots/make.py, as shot: staged, not --big; and its broken state) the way the reviewers saw it; the rest
read the words where they are kept.

1. Formats that take points away never "still add points".  2. The update notice is titled by its cause and never
reads as a to-do to run writers.  3. "No stored release name" is said once.  4. "Open the title →", one name.
5. Broken now: "Check apps again" on both pages; a button that acts, then a link that goes, in that order.
6. No alert title starts with "Its".  7. No "arr health" or "the arrs" in page words.  8. "Plex, Radarr and Sonarr
agree".  9. The formats map says "Already the ladder's format".  10. "it" for one title, one size precision, S02
seasons, Keep it fixed's pill as on Tasks, a full stop, one way of naming the apps in a line.  11. Queue's condition
first.  12. One bracket, no run-on lists, one way of saying "or a proxy".  13. Mis-scored group text in one style.
14. Wanted says "up to"."""
import os
import re
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.dirname(HERE))
import _testenv  # noqa: E402,F401  each test starts clean (tests/_testenv.py)
import service as S  # noqa: E402
from _bigdemo import big_demo, get, text  # noqa: E402
from _testenv import service_source  # noqa: E402

PAGES = {}


def setUpModule():
    with big_demo(state="staged", big=False) as d:
        for p in ("/mismatches", "/fix", "/queue", "/wizard?map=1", "/upgrades", "/settings?tab=rules",
                  "/help", "/media"):
            PAGES[p] = get(d.port, p)[1]
    with big_demo(state="staged", big=False, broken=True) as d:
        for p in ("/", "/fix"):
            PAGES["broken" + p] = get(d.port, p)[1]


def page_strings():
    """the string literals of the page's code, comments and docstrings left out (a rough cut: one line each)"""
    out = []
    for line in service_source().splitlines():
        s = line.strip()
        if s.startswith("#") or s.startswith('"""'):
            continue
        out += re.findall(r'"((?:[^"\\]|\\.)*)"', line.split("  #")[0])
    return out


class F2Words(unittest.TestCase):
    def test_1_negative_formats_never_add_points(self):
        src = service_source()
        self.assertNotRegex(src, r"still \{'adds' if one else 'add'\} points")
        self.assertNotIn("Its points add to the ladder's.", src)
        self.assertIn("take away", S.WIZ_MAP_FATES["kept_scored"][1])
        self.assertIn("take away", S.FMTKEEP_EXPLAIN)

    def test_2_update_notice_names_its_cause_and_asks_nothing(self):
        au = {"version": "9.9.9", "plan": False, "old": 1, "new": [], "old_jobs": [["audit", "apply"]],
              "writers": ["queue-clean"]}
        h = S.after_update_html(au)
        self.assertIn(f"<h3>{S.AFTER_UPDATE_RERUN_TITLE}</h3>", h)       # an Apply, not an update
        self.assertNotIn("Updated to", h)
        self.assertNotIn("Run by you", h)
        self.assertIn("Nothing here needs you to run them.", h)
        self.assertNotIn("that only read are new, or", h)               # the hard first sentence, split

    def test_3_no_stored_release_name_said_once(self):
        self.assertNotIn("no release name", S.MISMATCH_NO_RENAME_FIX["no_release_name"])
        for app_ in ("Radarr", "Sonarr"):
            self.assertNotIn("has no release name", S.no_release_name_words(app_, []))
        mm = text(PAGES["/mismatches"])
        self.assertLessEqual(mm.count("no release name"), mm.count("No stored release name") + 1)

    def test_4_one_name_to_open_a_title(self):
        self.assertNotIn(">Open title →<", service_source())
        self.assertNotIn(">Open title →<", PAGES["/mismatches"])

    def test_5_broken_now_one_name_one_kind_one_order(self):
        self.assertIn(">Check apps again</button>", S.recheck_form())
        self.assertNotIn("Run plan again →", service_source())         # the button acts, Changes → goes
        for p in ("broken/", "broken/fix"):
            h = PAGES[p]
            self.assertNotIn(">Check again</button></form> <a", h)
            # every Broken now row: the button that acts comes before the link that goes
            for m in re.finditer(r"<a class='btn[^']*' href='[^']*'>(Its log|Its settings|Changes) →</a>"
                                 r"\s*<form class=inline method=post", h):
                self.fail(f"{p}: a link before its button: {m.group(0)[:80]}")
        self.assertIn("action='/changes/plan'", PAGES["broken/"])        # Status' Apply failed row: a button

    def test_6_no_alert_title_starts_with_its(self):
        titles = [S.alert_fix(k)[0] for k in ("state not writable",)]
        for t in titles:
            self.assertFalse(t.startswith("Its "), t)
        self.assertIn("Optimizearr can't save its own state", titles)

    def test_7_no_arr_leftovers_in_page_words(self):
        self.assertNotRegex(S.arrtool.STATIC_GUARDS_WORDS, r"(?<![A-Za-z/])arr health")
        for s in page_strings():
            self.assertNotRegex(s, r"(?<![A-Za-z/])arr health|edits-in-the-arrs", s)

    def test_8_list_of_three_apps(self):
        self.assertNotRegex(service_source(), r"[A-Za-z]\}? and Radarr and Sonarr (agree|disagree)")
        self.assertNotIn("Plex and Radarr and Sonarr", text(PAGES["/media"]))

    def test_9_formats_map_in_plain_words(self):
        for _w, t in S.WIZ_MAP_FATES.values():
            self.assertNotIn("of this name", t)
        self.assertNotIn("The ladder's format of this name", text(PAGES["/wizard?map=1"]))

    def test_10_small_words_agree(self):
        self.assertEqual(S.season_suffix(3), " S03")
        self.assertEqual(S.season_suffix("2"), " S02")
        self.assertEqual(S.season_suffix(None), "")
        self.assertNotRegex(text(PAGES["/mismatches"]), r"\bS\d\b")       # S02, never S2
        self.assertEqual(S.gb_signed(-6.4), "−6.4 GB")                   # Status writes "6.4 GB smaller"
        self.assertNotRegex(PAGES["/upgrades"], r"\d\.\d0 GB")
        rules = PAGES["/settings?tab=rules"]
        kf = rules[rules.index("id='int-keep_fixed'"):]
        kf = kf[:kf.index("</summary>")]
        self.assertNotIn(">Off</span>", kf)                                # Tasks says "Reports only for now"
        self.assertRegex(kf, r"<span class=iwhat>[^<]*\.</span>")
        for u, w in S.HELP_PAGE_WORDS.items():
            self.assertFalse("Radarr/Sonarr" in w and "Radarr and Sonarr" in w, u)

    def test_10_one_title_is_it(self):
        src = service_source()
        self.assertNotIn("More ways to fix them on To fix →</a></p>\"", src)

    def test_11_queue_says_the_condition_first(self):
        self.assertNotIn("That happens only while removals are on", service_source())
        q = text(PAGES["/queue"])
        if "its strikes run out" in q:
            self.assertLess(q.index("Queue cleaning removes nothing now."), q.index("its strikes run out"))

    def test_12_one_bracket_and_no_run_ons(self):
        m = S._NOT_APPLIED_RX.match("radarr: live differs from desired (1 change(s))")
        self.assertNotIn(") (", S.not_applied_words(m, more=True))
        # a saved alert in the old words still reads
        for said in ("radarr doesn't match the plan yet (1 change not applied) (and more)",
                     "radarr doesn't match the plan yet (1 change not applied, and more)"):
            self.assertEqual(S.verify_groups(said)[0], [("radarr", "1 change not applied, and more")])
        for k, (_h, tail) in S.ERROR_WORDS.items():
            self.assertFalse(tail.startswith(" (or "), k)               # "Or …" its own sentence on every row
        self.assertNotIn("not applied) (", text(PAGES["broken/fix"]))
        for line in S.MISMATCH_REPAIR_WORDS.split("\0"):
            self.assertLessEqual(len(line), 80, line)
        self.assertNotIn("The buttons on the result act:", S.why_not_form())

    def test_13_mis_scored_one_style(self):
        self.assertNotIn("<p class=mut>Renaming fixes these too", PAGES["/mismatches"])
        self.assertNotIn("<p class=mut>The scene-name repair gives", PAGES["/mismatches"])

    def test_14_wanted_line_is_true(self):
        self.assertIn("Shows up to the first", service_source())


if __name__ == "__main__":
    unittest.main()
