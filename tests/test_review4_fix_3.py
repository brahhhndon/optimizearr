"""Round-4 screenshot review (review4-fix-3): counts that disagree, and Setup.

A1 each page names what it counts (a staged change, a setting, a profile), and the demo's plan holds the profile
settings Profiles lists; A3 Activity's tabs count lines, never "changes"; A4 Setup's next step has no number, its
not-needed steps sit outside the count, the wizard note is one quiet line on Steps; A6 Trends' audit card says each
library total once; D4 Mis-scored files' last card has a heading and says each number once."""
import os
import re
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import _testenv  # noqa: E402,F401  each test starts clean (tests/_testenv.py)
from _bigdemo import big_demo, get, text  # noqa: E402
import service as S  # noqa: E402
from ladder_facts import Ladder  # noqa: E402

DEMO = None


def setUpModule():
    global DEMO
    DEMO = big_demo(state=None, unraid=False, big=False)


def tearDownModule():
    DEMO.close()


def ops(**kw):
    o = {"cf_create": [], "cf_update": [], "cf_delete": [], "profile_create": [], "profile_update": [],
         "profile_delete": [], "qdef_update": None, "mm_update": None, "moves": []}
    o.update(kw)
    return o


class A1Units(unittest.TestCase):
    def test_changes_table_names_profiles_and_other(self):
        o = ops(profile_update=[{"name": "1080p", "changes": ["language: Original -> Any"]},
                                {"name": "HD", "changes": ["language: Original -> Any"]}],
                delay_profiles=[{"id": 1, "label": "default (no tags)", "changes": ["torrentDelay: 60 -> 120"]}])
        self.assertEqual(S.plan_other_words(o), ["1 delay profile"])
        lib = {"changes": 3, "summary": S.plan_summary(o), "other_words": S.plan_other_words(o)}
        cells = S.apply_lib_cells(lib, None)
        self.assertEqual(cells[1], "2 profiles")
        self.assertEqual(cells[2], "1 delay profile")
        # an older plan read without the words still says its count
        self.assertEqual(S.apply_lib_cells(dict(lib, other_words=[]), None)[2], "1 (sizes, naming or settings)")
        self.assertEqual(S.plan_other_words(ops(mm_update={"x": 1}, release_profiles=[{}, {}])),
                         ["2 release profiles", "media management"])
        self.assertEqual(S.plan_other_words(None), [])

    def test_profiles_counts_settings_and_drops_the_rule(self):
        lead = S.profiles_lead([{"instance": "radarr", "app": "radarr", "mode": "tiered",
                                 "live": {"quality": [], "delay": [{"tags": [], "torrent_delay": 60}]},
                                 "want": {"delay_profiles": [{"tags": [], "torrent_delay": 120}]}}])
        self.assertIn("1 setting in 1 library", lead)
        self.assertNotIn("Changes counts", lead)

    def test_organize_says_which_staged_changes_are_its_own(self):
        one = S.organize_staged_html("radarr", 2, ["move PixelForge to x264 Tier 2"])
        w = text(one)
        self.assertIn("2 changes staged.", w)
        self.assertIn("1 of them changes radarr's ladder:", w)
        self.assertIn("The other one is for another library or another setting.", w)
        both = text(S.organize_staged_html("radarr", 2, ["a", "b"]))
        self.assertIn("They change radarr's ladder:", both)
        self.assertNotIn("The other", both)
        none = text(S.organize_staged_html("radarr", 1, []))
        self.assertIn("None of them changes radarr's ladder.", none)
        self.assertNotIn("arrows", none)

    def test_demo_changes_and_profiles_agree(self):
        """the demo's plan holds the settings Profiles lists: radarr's row is no longer "–" under Profiles"""
        d = DEMO.svc.profiles_page()
        diffs = S.profile_diffs(d.get("libraries"))
        libs = {n for n, _ in diffs}
        pd = DEMO.svc.plan_details()
        by = {x["instance"]: x for x in pd["libraries"]}
        for n in libs:
            sm = by[n]["summary"]
            self.assertTrue(sm["profiles"] or sm["other"], n)
        h = get(DEMO.port, "/changes")[1]
        row = re.search(r"<b>radarr</b>(.*?)</tr>", h[h.index("applytab"):]).group(1)
        self.assertIn(">4 profiles<", row)            # 1.1.1: the until 3700 line on two more
        self.assertIn(">1 delay profile<", row)
        p = get(DEMO.port, "/profiles")[1]
        # review 6 (F1-1): and the Efficient copy's Upgrade until score the next Apply sets
        self.assertIn("radarr <span class='pill p-warn'>7 settings</span>", p)
        self.assertIn("7 settings change on the next Apply", text(p))
        self.assertNotIn("Changes counts", text(p))

    def test_demo_organize_lists_what_it_counts(self):
        # 1.1.2: Organize is the Ladder; its Staged list counts every staged change and names each library's
        self.assertEqual(get(DEMO.port, "/tiers/organize?lib=radarr")[0], 303)
        got = Ladder(get(DEMO.port, "/ladder?lib=radarr")[1]).staged_list
        self.assertEqual([(lib, words.split(" (")[0]) for lib, words, _ in got],
                         [("sonarr", "set x265 Tier 8 compact"), ("", "move PixelForge to x264 Tier 2")])


class A3ActivityTabs(unittest.TestCase):
    def test_no_tab_is_named_changes(self):
        for _k, label in S.HISTORY_KINDS:
            self.assertNotIn("change", label.lower(), label)
        self.assertEqual(dict(S.HISTORY_KINDS)[""], "All entries")
        self.assertEqual(dict(S.HISTORY_KINDS)["write"], "Done by jobs")

    def test_demo_says_what_the_numbers_count(self):
        # the demo dates its job runs from now, so how many fall in last night (20:00 to 08:00) depends on the hour
        # the suite runs (an evening run had none): five runs of one job inside tonight's window, for this check only,
        # make Last night outnumber All entries at any hour
        start, end = S.overnight_window(DEMO.svc.clock())
        name = sorted(DEMO.svc.jobs)[0]
        job = DEMO.svc.jobs[name]
        saved = list(job.get("runs") or [])
        step = (end - start) / 6
        job["runs"] = saved + [{"at": (start + step * i).isoformat(timespec="seconds"), "rc": 0, "kind": "ok"}
                               for i in range(1, 6)]
        try:
            self._numbers_count()
        finally:
            job["runs"] = saved

    def _numbers_count(self):
        h = get(DEMO.port, "/activity")[1]
        bar = h[h.index("<div class='qf kinds'"):]
        bar = bar[:bar.index("</div>")]
        self.assertIn(">All entries<", bar)
        night = re.search(r">Last night<span class=sr> </span><span class=c>(\d+)<", bar)
        every = re.search(r">All entries<span class=sr> </span><span class=c>(\d+)<", bar)
        # 1.1.2 (R19-10): All entries holds Last night's job runs too, so it never counts less than Last night, and
        # the five runs that worked are one row there (R03-12)
        self.assertIsNotNone(night, bar)
        self.assertIsNotNone(every, bar)
        self.assertGreaterEqual(int(every.group(1)), int(night.group(1)), bar)
        self.assertNotIn("Last night also lists job runs", text(h))
        self.assertRegex(text(get(DEMO.port, "/activity?kind=overnight")[1]), r": \d+ runs(, all worked| worked)")


class A4Setup(unittest.TestCase):
    CL = [["page password", True, ""], ["config edited", True, ""], ["fleet job ran", True, ""],
          ["every library reachable", False, "x"], ["first audit done", True, ""], ["guards working", True, ""],
          ["sweep enabled", False, ""]]

    def test_next_step_has_no_number_and_the_count_stays_apart(self):
        h = S.render_setup({"checklist": self.CL, "setup_na": {"guards working": "fixed addresses"}, "jobs": {}})
        self.assertIn("4 of 6 steps done.", h)
        self.assertIn("1 more step is not needed here (not in the 6).", h)
        cur = h[h.index("class=cur"):]
        cur = cur[:cur.index("</tr>")]
        self.assertIn("<span class='stn stnext' aria-hidden=true>•</span>", cur)
        self.assertNotRegex(cur, r"class=stn aria-hidden=true>\d")
        self.assertIn("after the next step", h)
        self.assertIn("<h2>Done (4)</h2>", h)      # no ✓ while a step is open
        self.assertIn("<h2>Not needed here (1)</h2>", h)

    def test_staged_note_is_quiet_on_steps_and_amber_on_the_wizard(self):
        h = S.render_setup({"checklist": self.CL, "setup_na": {}, "jobs": {}, "pending_changes": 2})
        self.assertIn("<div class='mut st-staged' data-count-staged='2'><span>The Setup wizard can't save until your 2 staged "
                      "changes are applied or discarded on <a href='/changes'>Changes</a>.</span>", h)
        self.assertNotIn("<section class=warn>", h)
        self.assertNotIn("Review on Changes", h)
        form = h[h.index("action='/changes/discard'"):]
        self.assertIn("name='back' value='/setup'", form[:form.index("</form>")])      # J7 still comes back here
        self.assertIn("<section class=warn>", S.wiz_staged_note(2, back="/wizard"))

    def test_quiet_line_css(self):
        self.assertIn("32-review4-counts.css", S.css_files())
        self.assertIn("div.st-staged{display:flex;", S.CSS)

    def test_demo_setup(self):
        h = get(DEMO.port, "/setup")[1]
        w = text(h)
        self.assertNotIn("Review on Changes", w)
        self.assertIn("st-staged", h)
        self.assertNotRegex(w, r"\d+ done, \d+ not needed ✓")


class A6TrendsAudit(unittest.TestCase):
    def test_one_total_and_the_fold_says_more(self):
        a = {"file": "audit-20261201-010000.md", "libraries": {
            "radarr": {"misscored": 2, "protected": False}, "sonarr": {"misscored": 1, "protected": False},
            "anime": {"misscored": 0, "protected": False}, "radarr-4k": {"misscored": 0, "protected": True},
            "sonarr-4k": {"misscored": 0, "protected": False}}}
        t = text(S.render_status_audit(a, unchecked={"sonarr-4k": "not_audited"}))
        self.assertIn("3 mis-scored files in 2 libraries", t)
        self.assertIn("3 more libraries: anime with none mis-scored, sonarr-4k and radarr-4k not checked", t)
        self.assertNotIn("libraries it read", t)
        self.assertNotIn("The other", t)

    def test_burn_line_says_the_column_name(self):
        self.assertEqual(S.burn_text({"from": 4, "to": 0, "days": 13}),
                         "<div class=ok>nothing below your quality ✓</div>")


class D4MisScoredLastCard(unittest.TestCase):
    IC = {"at": "2026-12-16T01:00:00", "instances": {"radarr": {"checked": 900, "rows": [
        {"title": "T1", "problems": ["runs 5 min, expected about 100 (cut short, or a sample)"]},
        {"title": "T2", "problems": ["runs 5 min, expected about 100 (cut short, or a sample)"]},
        {"title": "L1", "problems": ["audio is French"]}]}}}

    def test_heading_and_each_number_once(self):
        h = S.render_import_check(self.IC, None, {"import": {"rows": 2, "todo": 2}, "language": {"rows": 1, "todo": 1}})
        self.assertIn("<h2>Also on To fix</h2>", h)
        t = text(h)
        self.assertIn("Files that look broken · import check : 2 to look at (runtime, audio, bitrate or resolution)", t)
        self.assertIn("Audio language : 1 to look at (only an audio-language note)", t)
        self.assertNotIn("To fix has them as", t)
        self.assertNotIn("last report lists", t)

    def test_differing_counts_still_say_where_the_rest_went(self):
        h = S.render_import_check(self.IC, None, {"import": {"rows": 2, "todo": 1, "hidden": 1},
                                                  "language": {"rows": 1, "todo": 1}})
        t = text(h)
        self.assertIn("The import check's last report lists 2 files that look broken", t)
        self.assertIn("To fix has them as 2 rows: 1 to look at, 1 hidden.", t)

    def test_demo_page(self):
        t = text(get(DEMO.port, "/mismatches")[1])
        self.assertIn("Also on To fix", t)
        self.assertEqual(t.count("2 to look at"), 1)


if __name__ == "__main__":
    unittest.main()
