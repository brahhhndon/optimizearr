"""1.0.5, four owner decisions (2026-12-15):

1. the sidebar's To fix badge shows Status' split: a red pill for broken now, an amber one for the more problems, and
   To fix's headline says the same two numbers (one count: problem_split / status_split);
2. number fields show their default as a gray placeholder, "3 (default)", said once (reverses 6.2's "never a
   placeholder");
3. Set to 1080p… (fix-resolution-label) has a page Undo: Undo this run… on Activity log → Undo, through the journal-
   undo gate; its confirm names the button and says file names keep the old label until the next rename;
4. the --broken demo has Plex refusing its token: a failed Plex check on Media servers and a failed Leaving Soon sync.
"""
import os
import re
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.dirname(HERE))
import _testenv  # noqa: E402,F401  each test starts clean (tests/_testenv.py)
import service as S  # noqa: E402
from _bigdemo import big_demo, get  # noqa: E402

RES_J = "res-label-20261214-101010.jsonl"


def st(**kw):
    base = {"jobs": {}, "to_fix": {}, "pending_changes": 0, "problems": [], "fleet": None, "sweep": {}, "strip": {}}
    base.update(kw)
    return base


def nav_of(body):
    return re.search(r"<nav aria-label=Main>.*?</nav>", body, re.S).group(0)


class Split(unittest.TestCase):
    def test_problem_split_counts_each_item_once(self):
        self.assertEqual(S.problem_split(["a", "b"], {"problems": 5, "said_above": 1}), (2, 4))
        self.assertEqual(S.problem_split([], {"problems": 5, "said_above": 1}), (0, 5))   # nothing above to take out
        self.assertEqual(S.problem_split(["a"], {"problems": 1, "said_above": 3}), (1, 0))

    def test_status_verdict_and_split_are_one_count(self):
        s = st(jobs={"audit": {"enabled": True, "rc": 2, "fails": 1, "summary": "KeyError: 'x'"}},
               to_fix={"misscored": 3, "queue": 2})
        b, m = S.status_split(s)
        self.assertEqual((b, m), (1, 5))
        h = S.needs_you_html(s)
        self.assertIn(f"<em>{b}</em> broken now", h)
        self.assertIn(f"{m} more problems", h)

    def test_badge_is_red_then_amber_with_one_sentence(self):
        h = S.fix_split_html((9, 11))
        self.assertLess(h.index("class='n bad' title='9 broken now'>9<"),
                        h.index("class='n warn' title='11 more problems'>+11 more<"))   # 1.0.6 V6: a title each; +11 more (2026-12-19)
        self.assertIn("title='9 broken now, 11 more problems'", h)
        self.assertIn("<span class=sr>9 broken now, 11 more problems</span>", h)
        self.assertIn("aria-hidden=true", h)                              # the pills aren't read twice
        one = S.fix_split_html((0, 11))
        self.assertNotIn("n bad", one)
        self.assertIn("title='11 problems'", one)
        self.assertIn("title='1 broken now'", S.fix_split_html((1, 0)))
        self.assertEqual(S.fix_split_html((0, 0)), "")

    def test_split_replaces_the_one_number_in_the_sidebar(self):
        nav = S.nav_html("/", 20, {"fix_split": (9, 11)})
        self.assertIn("To fix <span class=nsp title='9 broken now, 11 more problems'>", nav)
        self.assertNotIn("20 problems to fix", nav)
        self.assertIn("20 problems to fix", S.nav_html("/", 20, {}))      # without a split: the old badge
        self.assertTrue(re.search(r"nav \.nsp\{margin-left:auto;display:inline-flex", S.CSS))

    def test_to_fix_headline_says_the_split(self):
        counts = {"problem": 9, "queue": 4, "misscored": 3}
        areas = S.FIX_TABS["problems"][1]
        h = S.fix_tab_lead("problems", counts, areas, split=(9, 7))
        self.assertIn("<b><span class=nw>9 broken now</span> · <span class=nw>7 more problems</span></b>", h)
        # 1.1.2 (F1-11): the count only; the section index under it names each area with its number
        self.assertIn("as on <a href='/'>Status</a>.</p>", h)
        self.assertNotIn("downloads that need you (4)", h)
        self.assertNotIn("broken now (9)", h)                            # said once, as the count
        h = S.fix_tab_lead("problems", {"queue": 4}, areas, split=(0, 4))
        self.assertIn("<b>4 problems need you</b>. Start at the top.", h)
        self.assertEqual(S.fix_tab_lead("problems", {}, areas, split=(0, 0)), "")
        self.assertIn("7 things need you", S.fix_tab_lead("problems", {"queue": 7}, areas))   # no split: as before


class SplitServed(unittest.TestCase):
    """the broken demo: Status, the badge on every page and To fix's headline say the same two numbers"""

    @classmethod
    def setUpClass(cls):
        cls.demo = big_demo(unraid=False, big=False, broken=True)

    @classmethod
    def tearDownClass(cls):
        cls.demo.close()

    def test_one_count_everywhere(self):
        _, status = get(self.demo.port, "/")
        b = int(re.search(r"<em>(\d+)</em> broken now", status).group(1))
        m = int(re.search(r"(\d+) more problems</span>", status).group(1))
        self.assertGreater(b, 0)
        self.assertGreater(m, 0)
        words = f"{b} broken now, {m} more problems"
        for path in ("/", "/fix", "/queue", "/settings?tab=schedule"):
            _, page = get(self.demo.port, path)
            self.assertIn(f"To fix <span class=nsp title='{words}'>", nav_of(page), path)
        _, fix = get(self.demo.port, "/fix")
        self.assertIn(f"<b><span class=nw>{b} broken now</span> · <span class=nw>{m} more problems</span></b>", fix)
        # a phone shows the sidebar under Menu: the same markup, so the same two pills
        self.assertIn("<label for=navt class=mbtn>Menu</label>", fix)

    def test_a_filtered_list_keeps_its_own_count(self):
        _, fix = get(self.demo.port, "/fix?q=radarr")
        self.assertNotIn("more problems</span></b>. Broken now comes first", fix)


class Placeholders(unittest.TestCase):
    def test_default_placeholder(self):
        self.assertEqual(S.default_placeholder(3), " placeholder='3 (default)'")
        self.assertEqual(S.default_placeholder(5000), " placeholder='5,000 (default)'")
        self.assertEqual(S.default_placeholder("no limit"), " placeholder='no limit (default)'")
        for dv in (None, True, False, "", [1]):
            self.assertEqual(S.default_placeholder(dv), "", dv)

    def test_cards_show_the_default_once(self):
        card = S._integration_card("tautulli", None, None, None)
        self.assertIn("placeholder='365 (default)'", card)
        self.assertNotIn("Blank: 365 (the default).", card)
        qc = S._integration_card("queue_clean", {}, None, None)
        self.assertIn("placeholder='3 (default)'", qc)                  # strikes
        self.assertNotIn("(the default).", re.sub(r"Blank: [A-Z_]+ \(the default\)\.", "", qc))

    def test_schedule_pace_lanes_and_posters(self):
        pace = S.sweep_pace_cell({})
        for ph in ("5 (default)", "15 (default)", "no limit (default)"):
            self.assertIn(f"placeholder='{ph}'", pace)
        self.assertNotIn("5 titles a batch, 15 min between batches", pace)
        self.assertIn("placeholder='0 (default)'", S.sweep_lanes_cell({}))
        po = S.posters_night_cell({})
        self.assertIn(f"placeholder='{S.arrtool.POSTER_RUN_MAX:,} (default)'", po)
        self.assertNotIn(f"Blank: {S.arrtool.POSTER_RUN_MAX:,}", po)

    def test_placeholder_ink_is_the_muted_token(self):
        # the existing muted ink (4.5:1 in both themes, test_accessibility), never lighter
        self.assertIn("input::placeholder,textarea::placeholder{color:var(--mut);opacity:1}", S.CSS)


class ResLabelUndo(unittest.TestCase):
    def tearDown(self):
        S.PAGE_AUTH_FN = lambda: None

    def test_spec_only_a_runs_own_journal(self):
        sp = S.undo_spec(RES_J)
        self.assertEqual(sp["argv"], ["fix-resolution-label", "--undo"])
        self.assertEqual(sp["job"], "fix-resolution-label")
        for bad in ("res-label-undo-20261214-101010.jsonl", "../" + RES_J, RES_J + "\n", "/x/" + RES_J,
                    "res-label-2026121-101010.jsonl"):
            self.assertIsNone(S.undo_spec(bad), bad)

    def test_activity_shows_the_button(self):
        S.PAGE_AUTH_FN = lambda: True
        b = S.undo_button(RES_J, back="/activity")
        self.assertIn(f"action='{S.UNDO_POST}'", b)
        self.assertIn(f"name=journal value='{RES_J}'", b)
        self.assertIn("name=back value='/activity'", b)
        S.PAGE_AUTH_FN = lambda: None
        self.assertIn("disabled", S.undo_button(RES_J))                 # off until a page password is set

    def test_set_confirm_names_the_button_and_the_rename(self):
        p = {"rows": [{"title": "Made Up Ride (2011)", "name": "Made Up Ride (2011) [Bluray-2160p]-GRP.mkv",
                       "library": "radarr", "video": "1920x800", "from": "Bluray-2160p", "to": "Bluray-1080p"}],
             "ids": ["hdr:radarr:x"]}
        h = S.render_reslabel_confirm(p)
        self.assertIn("dlg-warn", h)                                     # still amber, with its tick box and cap
        self.assertIn(S._e(S.reslabel_check_words(1)), h)        # M14: one file
        self.assertIn(f"At most {S.RESLABEL_MAX} files a press", h)
        self.assertIn("<b>Undo this run…</b> on <a href='/activity?kind=undo'>Activity log → Undo</a>", h)
        self.assertNotIn("not from the page", h)
        self.assertIn("“[Bluray-2160p]”", h)
        self.assertIn("keeps the old one until the file is next renamed", h)
        self.assertIn("<a href='/mismatches'>Mis-scored files</a>", h)

    def test_undo_confirm_says_its_own_undo(self):
        p = {"journal": RES_J, "label": "the quality labels", "back": "/activity",
             "rows": [{"title": "Made Up Ride (2011)", "change": "quality label (radarr)", "from": "Bluray-1080p",
                       "to": "Bluray-2160p"}]}
        h = S.render_undo_confirm(p)
        self.assertIn("dlg-bad", h)
        self.assertIn("put back 1 change to the quality labels?", h)
        self.assertIn("Set to 1080p… on <a href='/fix?area=hdr'>To fix → 4K HDR</a> sets a label again", h)
        self.assertNotIn("held", h)
        self.assertIn("held", S.render_undo_confirm(dict(p, journal="leaving-soon-20261214-101010.jsonl")))

    def test_write_gates_names_the_page_undo(self):
        with open(os.path.join(os.path.dirname(HERE), "docs", "write-gates.md"), encoding="utf-8") as fh:
            doc = fh.read()
        self.assertIn("`fix-resolution-label --undo <journal> --page`, then `… --apply --understood`", doc)
        self.assertNotIn("there is no Undo button", doc)


class BrokenDemoMediaAndLeavingSoon(unittest.TestCase):
    """one demo at a time: a demo's service sets the page's module-wide job lookups (JOB_INFO_FN)"""

    def setUp(self):
        self.broken = big_demo(unraid=False, big=False, broken=True)
        self.addCleanup(self.broken.close)

    def plain_page(self, path):
        self.broken.close()
        with big_demo(unraid=False, big=False) as plain:
            return plain.svc, get(plain.port, path)[1]

    def test_media_servers_shows_the_failed_check_and_its_fix(self):
        _, h = get(self.broken.port, "/media?server=plex")
        self.assertIn("<b>The last Plex check failed</b>", h)
        self.assertIn("The last check failed: <span class=errp>Plex refused its key", h)
        self.assertIn("href='/settings?tab=keys#key-PLEX_TOKEN'", h)
        self.assertIn("aria-label='Check again: Plex check'", h)
        self.assertNotIn("<b>Plex, Radarr and Sonarr agree</b>", h)
        _, p = self.plain_page("/media?server=plex")
        self.assertNotIn("The last check failed", p)
        self.assertIn("<b>Plex, Radarr and Sonarr agree</b>", p)

    def test_leaving_soon_shows_the_failed_sync_and_its_fix(self):
        _, h = get(self.broken.port, "/leaving-soon")
        self.assertIn("<b>The last sync stopped</b>", h)
        self.assertIn("(stopped)</span>", h)
        self.assertIn("Plex refused its key", h)
        self.assertIn("href='/settings?tab=keys#key-PLEX_TOKEN'", h)
        self.assertNotIn("No title is in Leaving Soon right now", h)
        _, p = self.plain_page("/leaving-soon")
        self.assertNotIn("The last sync stopped", p)
        self.assertNotIn("errbox", p)

    def test_status_lists_both(self):
        _, h = get(self.broken.port, "/")
        # review 6 (F1-13): one row, Plex's check leading, the sync under it (one key failure is one red row)
        self.assertIn("Plex check failed", h)
        self.assertIn("Failed because of it too: <span class=chip>Leaving Soon sync</span>", h)
        self.assertNotIn("<b>Leaving Soon sync failed</b>", h)
        for n in ("plex-check", "leaving-soon"):
            self.assertIn(f"job failed: {n}", self.broken.svc.problems)
        svc, _ = self.plain_page("/")
        self.assertEqual(svc.problems_now(), {})


if __name__ == "__main__":
    unittest.main()
