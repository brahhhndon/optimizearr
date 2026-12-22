"""1.1.0 screenshot review, round 8 (review8-fix: items 1-13 of the combined list): the To fix headline's names, one
count for the update bar's button, Tasks' Run all checks against its jobs on, and the smaller words and lines. Checked
on the rendered demo pages (docs/screenshots/make.py, served in this process: tests/_bigdemo.py): normal, broken,
empty (the review shots' --empty --state applied) and the big one, each built in its own class so the service's page
hooks are that demo's while its pages are read."""
import os, re, sys, unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, ROOT)
sys.path.insert(0, HERE)
import _testenv  # noqa: E402,F401  each test starts clean (tests/_testenv.py)
import service as S  # noqa: E402
from _bigdemo import big_demo, get, text  # noqa: E402

NB = " "


class Demo(unittest.TestCase):
    KW = {}
    demo = None

    @classmethod
    def setUpClass(cls):
        cls.demo = big_demo(**cls.KW)
        cls.pages = {}

    @classmethod
    def tearDownClass(cls):
        cls.demo.close()

    def page(self, path):
        if path not in self.pages:
            st, h = get(self.demo.port, path)
            self.assertEqual(st, 200, path)
            self.pages[path] = h
        return self.pages[path]


class Normal(Demo):
    KW = dict(state=None, unraid=False, big=False)

    def test_1_problems_headline_names(self):
        h = self.page("/fix")
        # 1.1.2 (F1-11): the count only; the section index under it names each area with its number
        self.assertIn("<p class=pans><b>13 problems need you</b>. Start at the top.</p>", h)
        self.assertNotIn("worse, or back and forth (", h)

    def test_3_run_all_checks_names_the_job_left_out(self):
        t = text(self.page("/system/tasks"))
        # live review (system-10): the Run all time estimate and "never run from here" joined the first line
        # live re-check system-10: one paragraph, the estimate in a few words
        self.assertRegex(t, r"Run all checks runs the 18 jobs that are on and only read, one after another"
                            r"( \(about \d+ minutes?, from their last runs\))?\. The jobs that change things never run from here\. Not in "
                            r"it: Poster cache \(it checks nothing; it runs on its schedule or from its Run now\)\.")
        self.assertIn("22 jobs on", t)
        # live re-check system-3: Settings → Schedule says the same total, and what its folds count besides
        sch = text(self.page("/settings?tab=schedule"))
        m = re.search(r"(\d+) of (\d+) jobs on\W+as Tasks counts them", sch)
        self.assertIsNotNone(m, sch[:400])
        self.assertEqual(m.group(1), "22")
        self.assertIn(f"All {m.group(2)}", t)
        self.assertIn("the upgrade search (on; Tasks gives it its own card) and 3 ticked jobs that wait", sch)
        ra = self.demo.svc.run_all_counts()
        self.assertEqual(ra["not_checks"], ["posters"])
        self.assertEqual(ra["checks"] + len(ra["not_checks"]) + len(self.demo.svc.writers_left()), 22)

    def test_4_quoted_name_kept_whole(self):
        h = self.page("/ladder?lib=radarr")                              # 1.1.2: Organize is the Ladder
        self.assertIn(" · profile “1080p&nbsp;·&nbsp;Efficient”</span>", h)

    def test_5_score_pill_has_no_plus(self):
        h = self.page("/storage")
        self.assertIn("<span class='pill lab spos'>1,965</span>", h)
        self.assertNotRegex(h, r"class='pill lab spos'>\+")
        self.assertEqual(S.score_pill(-50), "<span class='pill lab sneg'>-50</span>")

    def test_6_demo_tells_one_story(self):
        h = self.page("/storage")
        row = h[h.index("Gladiator (2000)"):]
        row = row[:row.index("</tr>")]
        pill = int(re.search(r"class='pill lab spos'>([\d,]+)<", row).group(1).replace(",", ""))
        self.assertGreaterEqual(pill, 1800)                          # an x264 Tier 1 score, as Mis-scored says
        q = text(self.page("/queue"))
        self.assertIn("6.1 GB", q)
        self.assertNotIn("at 5.4 GB", q)

    def test_7_lone_dots(self):
        self.assertIn("<span>sonarr-anime: propers and repacks, 1" + NB + "indexer" + NB + "to" + NB + "look" + NB
                      + "at</span>", self.page("/"))
        # 1.1.2: Profiles shows one library at a time; its heading keeps the shape
        self.assertRegex(self.page("/profiles"), r"<span class=lchg><span class=nw><span class=ldot>· </span>\d+ "
                         r"settings</span> (?:change on the next Apply|differed before the last Apply)</span>")
        css = S.CSS
        self.assertIn("section.fold summary h2 .lchg{display:block}", css)
        h = self.page("/tiers")
        self.assertIn("<th role=columnheader scope=col class=num title='1080p · Efficient'>Efficient <br>"
                      "<span class=mut>1080p</span></th>", h)

    def test_8_words(self):
        m = self.page("/wizard?map=1")
        self.assertIn("<b>Kept</b><br>The format is already the ladder&#x27;s. Only its score in the profiles "
                      "changes.", m)
        self.assertNotIn("Kept: the format", m)
        c = self.page("/changes")
        self.assertIn("<div class=v>2,150 in 1 of 4 profiles (1080p)</div>", c)

    def test_9_one_file_group_singular(self):
        t = text(self.page("/mismatches"))
        self.assertIn("Renaming fixes this one.", t)
        self.assertIn("The name already carries the codec and the group: a rename changes nothing.", t)
        self.assertIn("Or leave it: it still plays fine.", t)

    def test_10_both_apps(self):
        self.assertIn("Nothing changes in Radarr and Sonarr until you apply that plan.", text(self.page("/leaving-soon")))
        self.assertIn("nothing reaches Radarr and Sonarr until you apply it", text(self.page("/fix?tab=suggestions")))

    def test_11_words(self):
        self.assertIn("Below your quality 56 below the quality cutoff", text(self.page("/trends")))
        self.assertIn("x265 share, mis-scored files, below your quality and free space.", text(self.page("/help")))
        self.assertIn("movies: 0 files would score up and 4 down (of 12).", text(self.page("/what-if")))
        self.assertIn("Yes: list private trackers →", self.page("/setup"))
        self.assertNotIn("Yes: list them", self.page("/setup"))

    def test_12_words(self):
        h = self.page("/")
        self.assertIn("22 jobs on · found by: Apps" + NB + "check", h)
        self.assertNotIn("on · with findings", h)
        self.assertIn("look for a better copy of a file that is fine, or a first copy of a missing title.",
                      text(self.page("/search")))

    def test_13_headings_and_lines(self):
        h = self.page("/profiles")
        self.assertIn("<h3>Release profiles</h3><p class=mut>Read here only for Sonarr libraries.", h)
        self.assertIn("<h3>Quality sizes</h3><div><p><b>Suggested:</b> Bluray-1080p preferred size", h)
        f = self.page("/fix")
        self.assertIn("<b>What to do here:</b> <span class=ln>Work down Problems first.</span><span class=ln>A row&#x27;s "
                      "first button fixes it here (Search now, Interactive Search, Search subtitles, Import…, Rename…, Replace "
                      "file…, Unmonitor…, Stage this rank or Stage: block this group) or, for some areas, opens the "
                      "place it&#x27;s fixed.</span>", f)


class Broken(Demo):
    KW = dict(state=None, unraid=False, big=False, broken=True)

    def test_1_broken_headline_names(self):
        h = self.page("/fix")
        self.assertIn("Broken now comes first, as on <a href='/'>Status</a>.</p>", h)     # 1.1.2 (F1-11)
        self.assertNotIn("worse, or back and forth (", h)


class Empty(Demo):
    KW = dict(state="applied", unraid=False, big=False, empty=True)

    def test_2_same_count_on_status_and_to_fix(self):
        st = re.findall(r"Run new and out of date checks \((\d+)\)", self.page("/"))
        fx = re.findall(r"Run new and out of date checks \((\d+)\)", self.page("/fix"))
        # 1.1.1: the Apps check too (its profile read is from before the Apply, AFTER_APPLY_JOBS)
        self.assertEqual(st, ["3"])
        self.assertEqual(fx, ["3"])
        self.assertIn("3 checks behind this list are out of date or not run yet: Edits in Radarr or Sonarr, Apps check, "
                      "Library audit.", text(self.page("/fix")))
        self.assertEqual(self.demo.svc.update_run_count(), len(self.demo.svc.update_jobs()))

    def test_2_without_a_service_the_job_views_count(self):
        real = S.UPDATE_RUN_N_FN
        S.UPDATE_RUN_N_FN = lambda: None
        try:
            self.assertIn("Run new and out of date checks (", S.fix_update_run_html())
        finally:
            S.UPDATE_RUN_N_FN = real
        S.UPDATE_RUN_N_FN = lambda: 0
        try:
            self.assertEqual(S.fix_update_run_html(), "")
        finally:
            S.UPDATE_RUN_N_FN = real


class Units(unittest.TestCase):
    def test_lead_split_path(self):
        lead = S.fix_tab_lead("problems", {"loops": 1, "queue": 2}, S.FIX_TABS["problems"][1], split=(0, 3))
        self.assertIn("<b>3 problems need you</b>. Start at the top.", lead)        # 1.1.2 (F1-11)
        self.assertNotIn("worse, or", lead)

    def test_one_score_words(self):
        self.assertEqual(S.one_score_words("2,150", "1080p", 4), "2,150 in 1 of 4 profiles (1080p)")
        self.assertEqual(S.one_score_words("2,150", "1080p", 1), "1080p: 2,150")
        self.assertEqual(S.one_score_words("2,150", "1080p"), "1080p: 2,150")

    def test_intro_lines(self):
        self.assertEqual(S._intro_lines("one. two."), "one. two.")
        self.assertEqual(S._intro_lines("a<b\0c"), "<span class=ln>a&lt;b</span><span class=ln>c</span>")

    def test_run_all_row_names_not_checks(self):
        h = S.run_all_row({"checks": 3, "not_checks": ["posters", "backup"]})
        self.assertIn("Not in it: Poster cache, ", h)
        self.assertIn("(they check nothing; they run on their schedule or from their Run now).", h)
        self.assertNotIn("Not in it", S.run_all_row({"checks": 3}))


if __name__ == "__main__":
    unittest.main()
