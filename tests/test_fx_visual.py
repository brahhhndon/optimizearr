"""1.0.7 visual review fixes: the page's shape for the findings the review shots showed (phone "?" circles, Page
width's own card, Report only's "?" in its line, and the rest). Offline. Run: python3 -m unittest discover -s tests"""
import os, re, sys, unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.dirname(HERE))
import _testenv  # noqa: E402,F401
import service as S  # noqa: E402
from _csscheck import sentence  # noqa: E402


class FieldHelpOnPhones(unittest.TestCase):
    def test_help_is_one_column_and_a_circle(self):
        css = S.CSS if hasattr(S, "CSS") else _testenv.service_source()
        self.assertIn("@media (max-width:47.5em){form>label>:is(details.fq,.mut,.fhelp){grid-column:1}}", css)
        self.assertIn("details.fq>summary{width:40px;height:40px;min-height:0}", css)

    def test_ignored_downloads_shows_the_syntax(self):
        h = S.render_ignored_downloads({"ignored": {}})
        self.assertIn("Downloads to leave alone, one a line", h)
        self.assertIn("<code>tag: keep</code>", h)


class GeneralCards(unittest.TestCase):
    def test_page_width_is_its_own_card(self):
        h = S.width_form(False)
        self.assertTrue(h.startswith("<section id=page-width-card><h2>Page width</h2>"))
        self.assertNotIn("class=inline", h)
        self.assertIn("<div class=saverow><button>Set</button></div>", h)

    def test_report_only_help_sits_in_its_line(self):
        h = S.render_report_only_switch({"report_only": False}, True)
        self.assertNotRegex(h, r"<p>[^<]*(<b>[^<]*</b>[^<]*)?<details")
        self.assertIn("<div class=ropara>The pause is <b>off</b>", h)
        # review 3 (B10): its meaning is the link beside it, never a "?" too; the help is plain lines under it
        self.assertNotIn("details class=", h)
        self.assertIn("<p class='mut ronote'>A pause for every writer at once, for troubleshooting. The config file and the logs call it "
                      "report only.</p>", h)



class ReportOnlyFirst(unittest.TestCase):
    """V7: with Report only on, the upgrade search says so first, never "waiting on a safety check" """
    def test_sweep_words(self):
        old = S.REPORT_ONLY_FN
        self.addCleanup(setattr, S, "REPORT_ONLY_FN", old)
        self.assertEqual(S.sweep_reason_words("waiting", "mover: mover is running")[0], "waiting on a safety check")
        S.REPORT_ONLY_FN = lambda: True
        word, said, _ = S.sweep_reason_words("waiting", "mover: mover is running")
        self.assertEqual(word, "paused")
        self.assertIn("All changes are paused", said)
        self.assertEqual(S.sweep_reason_words("off", "")[0], "off")


class OutOfDate(unittest.TestCase):
    """V8 and V15: one count for out-of-date results (Run all's), and a short amber pill"""
    def test_pill(self):
        j = {"rc": 1, "summary": "DRIFT: radarr: 2 difference(s) from desired state", "stale": True}
        kind, pill = S.job_pill("drift", j)
        self.assertEqual(kind, "old")
        self.assertIn("p-warn nw", pill)
        self.assertIn(">out of date</span>", pill)

    def test_tally_uses_the_run_all_count(self):
        jobs = {"drift": {"enabled": True, "rc": 1, "summary": "DRIFT: radarr: 2 difference(s) from desired state",
                          "stale": True, "last": "2026-12-15T04:00:00"},
                "audit": {"enabled": True, "rc": 0, "summary": "AUDIT: fine", "last": "2026-12-15T04:00:00"}}
        h = S.render_jobs(jobs, "2026-12-15T10:00:00", old_n=3)
        self.assertIn("<p class='mut tood'>3 out of date.</p>", sentence(h))
        self.assertNotIn("from before the update or the last Apply,", h)


class MoverPauseConfirm(unittest.TestCase):
    """V9: the dry run in words and a list, the mover script warning not under "can't be undone", a comma"""
    def test_confirm(self):
        prev = {"lines": ["mover-pause: off; mover idle; schedule daily at 03:40, next Thu 03:40; 0 torrents held",
                          "would stop 2 seeding torrents on the cache before the mover at 03:40",
                          "  Some.Movie.2014.1080p.BluRay.x265-GRP", "  Other.Show.S01E01.1080p.WEB-DL.H.264-GRP",
                          '{"ok": true}']}
        h = S.torrent_job_switch_confirm_text("qbit_writes.mover_pause.enabled", "on", {}, preview=prev)
        self.assertNotIn("<pre", h)
        self.assertNotIn("{&quot;ok", h)
        self.assertIn("<li>Some.Movie.2014.1080p.BluRay.x265-GRP</li>", h)
        self.assertIn("<p class=mut>Would stop 2 seeding torrents", h)
        self.assertIn("hours, whatever the mover says", h)
        self.assertNotIn("dlg-risk", h)
        self.assertIn(S.mover_script_html(), h)


class TorrentJobsCard(unittest.TestCase):
    """V11: Torrent jobs is one card with a header bar; the switches sit apart from mover pause's Save"""
    def test_card(self):
        h = S.render_torrent_jobs({"switches": {}})
        self.assertTrue(h.startswith("<section id=int-torrent_jobs class=tjobs><h2>Torrent jobs</h2>"))
        self.assertLess(h.index("Save mover pause…"), h.index("<h3 id=torrent-job-switches>"))
        self.assertLess(h.index("<h3 id=torrent-job-switches>"), h.index("Turn space pause on…"))
        self.assertNotIn("class=igrp", h)


class FiledAsFine(unittest.TestCase):
    """V13: a compact table, each reason once, the seasons of one series on one line"""
    def test_table(self):
        rows = [{"what": f"Made Up Show S0{k} · 7 episodes", "library": "sonarr", "detail": "all 7 run 20 min",
                 "filed": "All 7 episodes of this season run 20 min.", "ref": ["sonarr", 5]} for k in (1, 2, 3)]
        rows.append({"what": "Made Up Film (2001)", "library": "radarr", "filed": "Original audio."})
        h = S.filed_fold(rows)
        self.assertIn("Filed as fine (4)", h)
        self.assertIn("<table class=filedt", h)
        self.assertEqual(h.count("All 7 episodes of this season run 20 min."), 1)
        self.assertIn("S01, S02, S03 · 21 episodes", h)
        self.assertNotIn("all 7 run 20 min", h)
        self.assertEqual(h.count("<tr>"), 3)


class KeepThisFixedLink(unittest.TestCase):
    """V14: Keep it fixed is a link beside the bulk button, not a second button"""
    def test_link(self):
        h = S.with_keep_fixed("<button>Set all</button>", "fake_4k_labels")
        self.assertIn("<a class=kfl href=", h)
        self.assertNotIn("btn small' href", h)
        self.assertEqual(S.with_keep_fixed("", "fake_4k_labels"), "")


class SmallWords(unittest.TestCase):
    """V16: lower case after a colon, one count on the Recommended confirm, nowrap times and cron, one wording"""
    def test_after_colon(self):
        self.assertEqual(S.after_colon("A release you removed"), "a release you removed")
        self.assertEqual(S.after_colon("SABnzbd says"), "SABnzbd says")
        self.assertEqual(S.after_colon("HDR10 only"), "HDR10 only")

    def test_recommend_count(self):
        tick = [{"changes": ["a", "b", "c"]}, {"changes": ["d"]}]
        self.assertEqual(S.recommend_count_words(tick), "2 recommendations (4 changes)")
        self.assertEqual(S.recommend_count_words([{"changes": ["a"]}]), "1 recommendation")
        t = [{"id": "apps:x", "title": "T", "group": S.RECOMMEND_GROUPS[0][0], "changes": ["a", "b"], "writer": False}]
        text, _ = S.recommend_confirm(t, [], [])
        self.assertIn("<h2>Apply 1 recommendation (2 changes)?</h2>", text)

    def test_cron_nowrap(self):
        self.assertIn("<code class=nw>40 3 * * *</code>", S.render_torrent_jobs({"switches": {}}))

    def test_after_update_padding(self):
        self.assertIn("section.afterup{padding-bottom:14px}", S.CSS if hasattr(S, "CSS") else S.SITE_CSS)
