"""1.0.4 UX, package P03: the image ships what the pages read; the Jellyfin/Emby page; CSS and number helpers.

- 8.1: the Rank ladder's Explain samples come from data/tier-samples.json (written from tests/fixtures.json by
  tools/gen_samples.py), not from tests/, which the image leaves out; with no samples the Explain column and its
  legend line are gone.
- 8.F1: a Jellyfin or Emby tab that isn't connected always says so and links to the server's Integrations card, even
  when the config example can't be read (the image now ships it too: tests/test_image_files.py).
- 8.F2: a connected Jellyfin/Emby page is laid out as Plex's: the answer, the snapshot, the date fix, the check with
  Check again and its libraries, then the Jobs folded last; headings name the one server.
- The helpers tests/_csscheck.py gives later packages: css_winner and first_number, one worked example each."""
import json
import os
import re
import sys
import unittest
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(ROOT, "tools"))
import _testenv  # noqa: E402,F401  each test starts clean (tests/_testenv.py)
import service as S  # noqa: E402
import gen_samples  # noqa: E402
from _csscheck import css_has_rule, css_winner, first_number, specificity  # noqa: E402

DEMO = None


def setUpModule():
    global DEMO
    from _bigdemo import big_demo
    DEMO = big_demo(jellyfin=True)


def tearDownModule():
    if DEMO:
        DEMO.close()


def demo_get(path):
    from _bigdemo import get
    return get(DEMO.port, path)


def ladder(rows=None):
    return {"library": "radarr", "libraries": ["radarr"], "variants": [], "notes": {},
            "rows": rows or [{"tier": "prof", "cf": "x265 Prof", "groups": ["Prof"], "scores": {"Standard": 5200}},
                             {"tier": "sev", "cf": "x265 SEV", "groups": ["SEV"], "scores": {"Standard": 4700}}]}


class TierSamples(unittest.TestCase):
    """8.1"""

    def setUp(self):
        S._SAMPLES.clear()
        self.addCleanup(S._SAMPLES.clear)

    def test_samples_are_read_from_data_not_tests(self):
        rel = os.path.relpath(S.SAMPLES_PATH, S.HERE).replace(os.sep, "/")
        self.assertEqual(rel, "data/tier-samples.json")
        self.assertFalse(hasattr(S, "FIXTURES_PATH"))
        self.assertIn("x265 Prof", S.tier_samples("radarr"))
        self.assertIn("x265 Prof", S.tier_samples("sonarr"))

    def test_samples_file_is_generated_from_the_fixtures(self):
        with open(os.path.join(ROOT, "tests", "fixtures.json"), encoding="utf-8") as fh:
            want = gen_samples.render(json.load(fh))
        with open(os.path.join(ROOT, "data", "tier-samples.json"), encoding="utf-8") as fh:
            self.assertEqual(fh.read(), want, "run python3 tools/gen_samples.py")

    def test_generator_keeps_the_first_plain_case(self):
        fx = {"radarr": [{"t": "A.ctx", "must": ["F"], "ctx": {"group": "x"}}, {"t": "B", "must": ["F", "G"]},
                         {"t": "C", "must": ["F"]}], "sonarr": "bad"}
        got = gen_samples.samples(fx)
        self.assertEqual(got["radarr"], {"F": "B", "G": "B"})
        self.assertEqual(got["sonarr"], {})

    def test_missing_file_gives_no_samples(self):
        with mock.patch.object(S, "SAMPLES_PATH", os.path.join(ROOT, "no-such-file.json")):
            self.assertEqual(S.tier_samples("radarr"), {})

    def test_ladder_shows_explain_with_samples(self):
        html = S.render_tiers(ladder(), app="radarr")
        self.assertIn("/explain?title=", html)
        self.assertIn("Explain parses a sample release", html)
        self.assertRegex(html, r"<th[^>]*class=act>")

    def test_a_rank_without_a_sample_gets_an_empty_cell_when_others_have_one(self):
        rows = ladder()["rows"] + [{"tier": "zz", "cf": "No such format", "groups": ["Z"], "scores": {"Standard": 1}}]
        html = S.render_tiers(ladder(rows), app="radarr")
        self.assertEqual(len(re.findall(r"<td[^>]*class=act>", html)), 3)
        self.assertEqual(html.count("/explain?title="), 2)

    def test_ladder_drops_the_column_and_legend_without_samples(self):
        with mock.patch.object(S, "tier_samples", lambda app: {}):
            html = S.render_tiers(ladder(), app="radarr")
        self.assertNotIn("/explain?title=", html)
        self.assertNotIn("Explain parses", html)
        self.assertNotRegex(html, r"<t[hd][^>]*class=act>")
        self.assertIn("x265 Prof", html)

    def test_big_demo_ranks_have_explain_links(self):
        st, html = demo_get("/tiers")
        self.assertEqual(st, 200)
        self.assertIn("/explain?title=", html)
        self.assertIn("Explain parses a sample release", html)


class MediaNotConnected(unittest.TestCase):
    """8.F1"""

    def d(self, kind):
        return {"now": "2026-12-14T10:00:00", "server": kind, "label": {"jellyfin": "Jellyfin", "emby": "Emby"}[kind],
                "configured": False}

    def test_sentence_and_link_without_the_example_file(self):
        for kind, name in (("jellyfin", "Jellyfin"), ("emby", "Emby")):
            with mock.patch.object(S, "setup_snippet", lambda k: ""):
                html = S.render_media(self.d(kind))
            self.assertIn(f"{name} isn't connected yet", html)
            self.assertIn(f"/settings?tab=integrations&amp;open={kind}#int-{kind}", html)
            self.assertIn(f"Settings → Integrations → {name}", html)

    def test_link_once_with_the_example_file(self):
        html = S.render_media(self.d("emby"))
        self.assertEqual(html.count("open=emby#int-emby"), 1, "the card link, once")
        self.assertIn("Config file details", html)
        self.assertIn("emby", html.split("Config file details", 1)[1])

    def test_setup_link_needs_no_file(self):
        with mock.patch.object(S, "HERE", "/nonexistent"):
            self.assertEqual(S.setup_snippet("jellyfin"), "")
            self.assertIn("#int-jellyfin", S.setup_link_html("jellyfin"))

    def test_no_check_again_for_a_server_not_connected(self):
        # Check again would run the check of the server that is connected, not this one
        st, html = demo_get("/media?server=emby")
        self.assertEqual(st, 200)
        self.assertIn("Emby isn't connected yet", html)
        self.assertIn("open=emby#int-emby", html)
        self.assertNotIn("Check again", html)
        self.assertIn("<title>Emby · Optimizearr</title>", html)


class MediaConnectedLayout(unittest.TestCase):
    """8.F2, on the big demo with a connected Jellyfin (make.py --jellyfin)"""

    @classmethod
    def setUpClass(cls):
        st, cls.html = demo_get("/media?server=jellyfin")
        assert st == 200, st

    def test_follows_plex_order(self):
        h = self.html
        main = h[h.index("<div class=content>"):]         # below the toolbar (its own Check again stays too)
        at = {k: main.find(v) for k, v in (
            ("lead", "<p class=pans>"), ("snapshot", "<h2>Snapshot</h2>"), ("fix", "<h2>Last Jellyfin date fix run"),
            ("check", "<h2>Jellyfin check</h2>"),
            ("libs", ">not in Jellyfin</th>"), ("jobs", "<section class=fold id=jobs>"))}
        self.assertTrue(all(v >= 0 for v in at.values()), at)
        order = sorted(at, key=at.get)
        self.assertEqual(order, ["lead", "snapshot", "fix", "check", "libs", "jobs"])
        # S18 (1.0.6 fix pass 2): Check again is the toolbar's only, not a second one in the check card
        self.assertNotIn(">Check again</button>", main)
        self.assertIn("Check again", h[:h.index("<div class=content>")])
        self.assertIn("<details><summary><h2>Jobs", main)        # folded, as Plex's

    def test_headings_name_the_one_server(self):
        self.assertIn("<title>Jellyfin · Optimizearr</title>", self.html)
        heads = re.findall(r"<h[12][^>]*>(.*?)</h[12]>", self.html, re.S)
        self.assertTrue(heads)
        self.assertFalse([x for x in heads if "Jellyfin / Emby" in x], heads)
        self.assertIn("Jellyfin and Radarr and Sonarr disagree on 2 items", re.sub(r"<[^>]+>", "", self.html))
        self.assertIn("Settings → Integrations → Jellyfin", self.html)

    def test_lead_count_matches_the_check(self):
        # first_number's worked example: the answer's count and the check's own line agree
        self.assertEqual(first_number(self.html, "disagree on {n} items"), 2)
        self.assertEqual(first_number(self.html, "{n} not in Jellyfin"), 2)
        self.assertEqual(first_number(self.html, "disagree on {n} items"), first_number(self.html, "{n} not in Jellyfin"))

    def test_plex_page_unchanged(self):
        st, html = demo_get("/media?server=plex")
        self.assertEqual(st, 200)
        self.assertIn("<h2>Plex check</h2>", html)

    def test_jellyfin_flag_needs_big_and_is_off_by_default(self):
        import random
        import tempfile
        import make as M
        self.assertTrue(M.VARIANT["jellyfin"])
        self.assertIn("jellyfin", DEMO.svc.cfg)
        # reset_variant on copies of make's shared tables: the demo this module serves keeps its own
        with mock.patch.multiple(M, VARIANT=dict(M.VARIANT), UI=dict(M.UI), APP=dict(M.APP),
                                 JOB_RESULTS=dict(M.JOB_RESULTS), BIG_MODES={}, BIG_INDEX={},
                                 BIG_REENCODED=type(M.BIG_REENCODED)(), rnd=random.Random(), NOW=M.NOW):
            M.reset_variant(jellyfin=True)            # without --big the flag does nothing
            self.assertFalse(M.VARIANT["jellyfin"])
            M.reset_variant(unraid=True, big=True)    # --big alone: no Jellyfin
            self.assertFalse(M.VARIANT["jellyfin"])
            with tempfile.TemporaryDirectory() as sd:
                M.big_media(None, sd)                 # writes nothing for Jellyfin without the flag
                self.assertEqual(os.listdir(sd), [])

    def test_jobs_fold_says_what_the_jellyfin_jobs_last_did(self):
        # the snapshot and the check ran (their reports are on the page): the Jobs fold says so, with a result
        jobs = self.html.split("<section class=fold id=jobs>", 1)[1]
        rows = {n: r for r in re.split(r"<tr\b", jobs)[1:] for n in ("media-snapshot", "media-check", "media-addedat")
                if f"job id: {n}'" in r}
        for n in ("media-snapshot", "media-check"):
            self.assertIn(n, rows, rows.keys())
            self.assertNotIn("not run yet", rows[n], n)
        self.assertIn("not run yet", rows["media-addedat"])         # off: its dry run was typed by hand

    def test_snapshot_items_agree_with_the_check(self):
        # Movies: the snapshot's items now = radarr's files less the two the check found missing
        def cells(html):
            return [re.sub(r"<[^>]+>", "|", r) for r in re.split(r"<tr\b", html)]
        main = " ".join(re.sub(r"\|+", "|", c) for c in cells(self.html[self.html.index("<h2>Snapshot</h2>"):]))
        movies = re.search(r"\|Movies\|movie\|(\d+)\|", main)
        self.assertIsNotNone(movies)
        libs = re.search(r"\|radarr\|(\d+)\|(\d+)\|", main)
        self.assertIsNotNone(libs)
        self.assertEqual(int(movies.group(1)), int(libs.group(1)) - int(libs.group(2)))

    def test_render_media_unit(self):
        d = {"now": "2026-12-14T10:00:00", "server": "emby", "label": "Emby", "configured": True, "jobs": {},
             "snapshot": None, "state": {}, "last_run": None, "undo": None, "check": None, "dry_run": "arrtool x"}
        html = S.render_media(d)
        self.assertIn("<b>Not checked yet</b>", html)
        self.assertIn("<h2>Emby date fix</h2>", html)         # one empty card for snapshot, run and undo
        self.assertIn("<h2>Emby check</h2>", html)
        # the page's own words name Emby only (the shared job's name, Jellyfin / Emby check, is a hover label)
        body = html.split("<p class=pans>", 1)[1].split("<section class=fold id=jobs>")[0]
        self.assertNotIn("Jellyfin", re.sub(r"<[^>]+>", " ", body))

    def unit(self, **kw):
        d = {"now": "2026-12-14T10:00:00", "server": "emby", "label": "Emby", "configured": True, "jobs": {},
             "snapshot": None, "state": {}, "last_run": None, "undo": None, "check": None, "dry_run": None}
        d.update(kw)
        return d

    @staticmethod
    def lead(html):
        return html.split("<p class=pans>", 1)[1].split("</p>", 1)[0]

    def check_section(self, html):
        return html.split("<h2>Emby check</h2>", 1)[1].split("</section>", 1)[0]

    def run_media(self, d, job=None):
        job = job or {"rc": 0, "summary": "MEDIA CHECK: clean", "run_now": True}
        with mock.patch.object(S, "JOB_INFO_FN", lambda n: dict(job) if n == "media-check" else {}):
            return S.render_media(d)

    def test_lead_when_the_report_holds_an_error(self):
        html = self.run_media(self.unit(check={"at": "2026-12-13T10:00:00", "error": "Emby <answered> 401"}))
        self.assertIn("<b>Emby was not read</b> in the last check", self.lead(html))
        sec = self.check_section(html)
        self.assertIn("errbox", sec)
        self.assertNotIn("<answered>", html)                      # escaped
        self.assertNotIn("not in Emby</th>", sec)                 # no libraries table from a report that failed
        self.assertNotIn(">Check again</button>", sec)            # S18: the toolbar's Check again only

    def test_lead_when_the_server_and_arrs_agree(self):
        chk = {"at": "2026-12-13T10:00:00", "counts": {"missing": 0, "stale": 0}, "watch_read": True,
               "instances": {"radarr": {"files": 10, "missing": 0, "in_plex_roots": True}}}
        html = self.run_media(self.unit(check=chk))
        self.assertIn("<b>Emby and Radarr and Sonarr agree</b> (checked ", self.lead(html))
        sec = self.check_section(html)
        self.assertIn("Clean: Emby and Radarr and Sonarr agree.", sec)
        self.assertIn("not in Emby</th>", sec)
        self.assertNotIn(">Check again</button>", sec)            # S18: the toolbar's Check again only

    def test_check_now_before_any_check(self):
        sec = self.check_section(self.run_media(self.unit()))
        self.assertIn(">Check now</button>", sec)
        self.assertNotIn("Check again", sec)

    def test_date_fix_on_needs_no_schedule_link(self):
        lead = self.lead(self.run_media(self.unit(jobs={"media-addedat": {"enabled": True}})))
        self.assertIn("Date fix: <b>on</b>", lead)
        self.assertNotIn("Settings → Schedule", lead)

    def test_date_fix_off_links_the_row_to_turn_on_next(self):
        lead = self.lead(self.run_media(self.unit()))
        self.assertIn("Date fix: <b>off</b>", lead)
        self.assertIn(S.schedule_href("media-snapshot"), lead)
        self.assertIn("turn on its dates snapshot, then the date fix", lead)
        lead = self.lead(self.run_media(self.unit(jobs={"media-snapshot": {"enabled": True}})))
        self.assertIn(S.schedule_href("media-addedat"), lead)
        self.assertNotIn(S.schedule_href("media-snapshot"), lead)

    def test_lead_says_the_newest_check_failed_before_an_older_clean_report(self):
        chk = {"at": "2026-12-10T10:00:00", "counts": {"missing": 0}, "watch_read": True, "instances": {}}
        failed = {"rc": 2, "summary": "MEDIA CHECK: Emby isn't answering", "run_now": True}
        html = self.run_media(self.unit(check=chk), failed)
        lead = self.lead(html)
        self.assertTrue(lead.startswith("<span class=ln><b>The last Emby check failed</b>"), lead)
        self.assertIn("The last good check (4 days ago) found they agree.", lead)
        self.assertNotIn("and Radarr and Sonarr agree", lead)
        self.assertIn("The last check failed:", self.check_section(html))
        # an older report that found problems still links them
        chk["counts"] = {"missing": 3}
        lead = self.lead(self.run_media(self.unit(check=chk), failed))
        self.assertIn("found they disagree on 3 items", lead)
        self.assertIn("/fix?area=plex", lead)
        # no report at all: only the failure
        lead = self.lead(self.run_media(self.unit(), failed))
        self.assertIn("<b>The last Emby check failed</b>", lead)
        self.assertNotIn("last good check", lead)
        self.assertNotIn("Not checked yet", lead)

    def test_not_connected_intro_has_no_toolbar_actions(self):
        self.assertNotIn("Jellyfin / Emby" + S.NO_ACTIONS_SUFFIX, S.PAGE_ACTIONS)
        self.assertIn("Jellyfin / Emby", S.PAGE_ACTIONS)
        self.assertEqual(S.toolbar_actions("Jellyfin / Emby" + S.NO_ACTIONS_SUFFIX), "")


class CssWinner(unittest.TestCase):
    """css_winner's worked example and the cases later packages fix"""

    def test_specificity(self):
        self.assertEqual(specificity("div.qf>a"), (0, 1, 2))
        self.assertEqual(specificity("#x .y:hover::before"), (1, 2, 1))
        self.assertEqual(specificity("a:where(.x, #y)"), (0, 0, 1))
        self.assertEqual(specificity("form.addtarget:has(option[value=discord]:checked) label.f-token"), (0, 4, 3))

    def test_later_rule_wins_a_tie_and_important_beats_specificity(self):
        css = "a.x{color:red}a.y{color:blue}#i a{color:green !important}@media (max-width:760px){a.x{color:pink}}"
        self.assertEqual(css_winner("a.x", "a.y", "color", css=css), "a.y")
        self.assertEqual(css_winner("a.x", "#i a", "color", css=css), "#i a")
        self.assertEqual(css_winner("a.y", "a.x", "color", css=css, media="(max-width:760px)"), "a.x")
        self.assertIsNone(css_winner("a.x", "a.z", "color", css=css))

    def test_worked_example_on_the_page_css(self):
        # the quick-filter pills: the child rule is written later at the same specificity, so its padding wins
        self.assertEqual(css_winner("div.qf a", "div.qf>a", "padding"), "div.qf>a")

    SEL_6_1 = ("form.addtarget:has(option[value=discord]:checked) label.f-token",
               "form:not(.inline):not(.find):not(.filters)>label:has(>input:not([type=checkbox]):not([type=radio])"
               ":not([type=hidden]),>select,>textarea)")

    def test_expected_failures_still_check_real_rules(self):
        # the two expectedFailure tests below compare rules that exist: a renamed selector fails here, loudly, instead
        # of leaving an expected failure that checks nothing
        for sel in self.SEL_6_1:
            self.assertTrue(css_has_rule(sel, "display"), sel)
        for sel in ("div.sortp", "div.qf"):
            self.assertTrue(css_has_rule(sel, "display"), sel)
        self.assertFalse(css_has_rule("div.no-such-thing", "display"))

    def test_6_1_notification_field_hide_rule_wins(self):
        # 6.1 (package P28): the add-target form's hide rule must beat the form grid rule; it loses today
        self.assertEqual(css_winner(
            "form.addtarget:has(option[value=discord]:checked) label.f-token",
            "form:not(.inline):not(.find):not(.filters)>label:has(>input:not([type=checkbox]):not([type=radio])"
            ":not([type=hidden]),>select,>textarea)", "display"),
            "form.addtarget:has(option[value=discord]:checked) label.f-token")

    def test_2_f2_sort_pills_hidden_on_wide_screens(self):
        # 2.F2 (package P31): div.sortp{display:none} must beat div.qf's display on a wide screen
        self.assertEqual(css_winner("div.sortp", "div.qf", "display"), "div.sortp")


class FirstNumber(unittest.TestCase):
    def test_reads_numbers_where_the_phrase_says(self):
        page = "<p><b>1,234 missing</b> and <b>56</b> below</p><h2>Problems <span>(665)</span></h2>"
        self.assertEqual(first_number(page, "{n} missing"), 1234)
        self.assertEqual(first_number(page, "Problems ({n})"), 665)
        self.assertEqual(first_number(page, "missing and"), 56)
        self.assertIsNone(first_number(page, "{n} wanted"))
        self.assertIsNone(first_number(page, "nowhere"))
        # a phrase written with doubled spaces or a line break reads the number right after it
        self.assertEqual(first_number("<p>Problems found:   7 today</p>", "Problems  \n found:"), 7)
        self.assertEqual(first_number("<p>ab 12 cd 34</p>", "ab   12   cd"), 34)


if __name__ == "__main__":
    unittest.main()
