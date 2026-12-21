"""1.0.6 UX, package E: Ranks, Media, System and Settings (not the key fields).

H8 Media opens the server with libraries picked; H9 the sweep's pace under its Schedule row in two columns; M24
Indexers' answer time in seconds and buttons in their own column; M25 the grayed Turn on and run now says only it
waits; M26 / L9 / R5 Ranks: no "see Ranks" on Ranks, a color legend, the reading guide folded, Explain labeled;
M29 the weekly report's To fix link, storage counts that add up, the gauge centered on a phone; M30 one zone card on
Schedule; M31 Suggested amber only for Managed; M32 Save buttons say what they save (and submit the same fields);
M33 Other profiles to score on its own line, the language guards legend once; L9 Leaving Soon, About, Tasks; L10
field labels, no auto fold, Close on an open card, one rule card a row, the password form's Save row; P2-4 Profiles'
lead and its changes fold; P2-5 the date fix empty card's column; R5 Tasks' job lines and Profiles' stage note
folded; §9.3 no config key in the weekly report's sentence, Rules' prose said once.
Offline: the big demo (make.py --unraid --big --jellyfin) on 127.0.0.1, made-up names only."""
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

DEMO = None


def setUpModule():
    global DEMO
    DEMO = big_demo(jellyfin=True)


def tearDownModule():
    DEMO.close()


def page(path):
    st, h = get(DEMO.port, path)
    assert st == 200, (path, st)
    return h


def forms(h):
    """each POST form's field names (hidden and visible inputs, selects, textareas), in order"""
    out = []
    for f in re.findall(r"(?s)<form\b[^>]*method=post[^>]*>.*?</form>", h):
        out.append(re.findall(r"<(?:input|select|textarea)\b[^>]*\bname=['\"]?([^'\" >]+)", f))
    return out


class MediaDefault(unittest.TestCase):
    def test_h8_server_with_libraries_first(self):
        cfg = {"plex": {"url": "http://plex:32400"}, "jellyfin": {"url": "http://jf:8096", "sections": ["Movies"]}}
        self.assertEqual(S.media_server_of(None, cfg), "jellyfin")
        self.assertEqual(S.media_server_of("plex", cfg), "plex")
        self.assertEqual(S.media_server_of(None, {"plex": {"url": "http://plex:32400"}}), "plex")
        self.assertEqual(S.media_server_of(None, {}), "plex")

    def test_h8_media_page_opens_jellyfin(self):
        h = page("/media")
        self.assertIn("Jellyfin date fix", text(h).replace("Last Jellyfin date fix run", "Jellyfin date fix"))

    def test_p2_5_empty_card_one_column(self):
        h = page("/media?server=plex")
        self.assertIn("<section class=msempty>", h)
        self.assertIn("section.empty.msempty>:is(p,ul,details){text-align:left", S.CSS)


class Schedule(unittest.TestCase):
    def test_h9_pace_row_two_columns(self):
        h = page("/settings?tab=schedule")
        self.assertIn("id='job-sweep-pace' class=pacerow", h)
        self.assertIn("<a href='#job-sweep-pace'>pace below ↓</a>", h)
        cell = S.sweep_pace_cell({})
        self.assertIn("<div class=pacegrid>", cell)
        self.assertIn("<b class=pacehd>Pace</b>", cell)
        self.assertIn("<b class=pacehd>Fix searches</b>", cell)
        self.assertIn("name=sw_shown", cell)

    def test_m30_l10b_one_zone_card_no_fold(self):
        h = page("/settings?tab=schedule")
        self.assertIn("<section class=solo id=schedule-card><h2>Schedule</h2>", h)
        self.assertLessEqual(h.count("id=tz>"), 1, "one zone card")
        self.assertNotIn("class='mut zone'", h, "no second zone note")

    def test_m25_turn_on_grayed_words(self):
        h = S.turn_on_off_html(2)
        self.assertIn("Only this button waits", h)
        self.assertIn("Settings → Schedule works as usual", h)
        self.assertIn("disabled", h)


class Indexers(unittest.TestCase):
    def test_m24_answer_time(self):
        self.assertEqual(S.answer_time(300), "300 ms")
        self.assertIn("1.5 s", S.answer_time(1500))
        self.assertIn("title='1,500 ms'", S.answer_time(1500))

    def test_m24_buttons_own_column(self):
        h = page("/indexers")
        self.assertIn("average answer time", h)
        self.assertIn("see them below ↓", h)
        rep = {"prowlarr": {"indexer_health": {"days": 30, "rows": [
            {"name": "IdxA", "id": 1, "enable": True, "avg_ms": 1500, "queries": 3, "grabs": 1, "flags": []}]}}}
        fl = S.render_fleet_indexers(rep)
        self.assertIn("<th class=act><span class=sr>actions</span></th>", fl)
        self.assertIn("<td class='act ixact'></td></tr>", fl)


class Ranks(unittest.TestCase):
    def test_m26_l9_r5_ladder(self):
        h = page("/tiers")
        self.assertNotIn("(see <a href='/tiers'>Ranks</a>)", h)
        self.assertIn("class='mut ladleg'", h)
        self.assertIn("<details class='hfold ladguide'><summary>How to read the ladder", h)
        self.assertIn("class='ib lab'", h)


class Profiles(unittest.TestCase):
    def test_p2_4_lead_and_fold(self):
        h = page("/profiles")
        if "details class='hfold pchg'" in h:
            # 1.1.1: "What differed" when the profiles were read before the last Apply and no newer plan finds a change
            # 1.1.2 (batch E): read before the last Apply, it says when: "What differed when they were read (N)"
            self.assertRegex(h, r"<summary>What (changes|differed|differed when they were read) \(\d+\)</summary>")
        self.assertNotIn("your settings ✓", h)
        # review 2 (19): how staging works opens each library's Stage a profile setting fold, not a second fold
        self.assertNotIn("How to stage a profile setting", h)
        self.assertRegex(h, r"<summary>Stage a profile setting</summary>.*?Each form changes one setting in your config")


class Libraries(unittest.TestCase):
    def test_m31_suggested_tone(self):
        src = _testenv.service_source()
        self.assertIn('tone = "p-warn" if picked == "tiered" else "p-mut"', src)

    def test_m33_other_profiles_and_legend(self):
        h = page("/settings?tab=libraries")
        self.assertIn("<label class=othsp>", h)
        # C28 (1.0.8): the word links to its Help entry
        self.assertEqual(h.count("Language guards</a></b>:"), 1)
        self.assertIn("class='mut fhelp libleg'", h)

    def test_m32_save_labels_keep_fields(self):
        h = page("/settings?tab=libraries")
        self.assertIn("Save libraries…", h)
        # the label is the button's text only (the button has no name), and Read only rows still post sp_<name>
        self.assertNotRegex(h, r"<button[^>]*name=[^>]*>Save libraries")
        posted = [n for f in forms(h) for n in f]
        self.assertTrue(any(n.startswith("sp_") for n in posted))


class SaveLabels(unittest.TestCase):
    def test_m32_scoped_saves(self):
        g = page("/settings?tab=general")
        for w in ("Save general…", "Save folders…", "Save connection…"):
            self.assertIn(w, g)
        r = page("/settings?tab=rules")
        self.assertIn("Save queue rules…", r)
        self.assertEqual(S.RULE_SAVE_WORDS["leaving_soon"], "Save Leaving Soon rules…")
        # a scoped label is the button's text only: the buttons carry no name, so each form posts what it did
        self.assertNotRegex(r, r"<button[^>]*\bname=[^>]*>Save [a-z]")

    def test_l10d_rules_one_card_a_row(self):
        self.assertIn("<div class='igrid rgrid'>", page("/settings?tab=rules"))
        self.assertIn("div.igrid.rgrid{grid-template-columns:minmax(0,1fr)}", S.CSS)

    def test_l10c_close_on_open_card(self):
        h = page("/settings?tab=integrations")
        self.assertIn(S.ICARD_CLOSE, h)

    def test_l10e_password_save_row(self):
        h = page("/settings?tab=login")
        self.assertRegex(h, r"<div class=saverow><button>Change password</button></div></form>")

    def test_l10a_labels(self):
        self.assertEqual(S._EDIT_TIMEOUT[2], "Timeout (seconds)")
        labels = S._config_labels()
        self.assertTrue(labels["queue_clean.slow_min_kbps"].endswith(": Slow: under this speed"))
        self.assertTrue(labels["queue_clean.never_above_percent"].endswith(": Leave alone past (percent done)"))
        self.assertTrue(labels["queue_clean.categories.metadata_stuck"].endswith(": Remove: stuck fetching metadata"))


class Weekly(unittest.TestCase):
    def test_m29_to_fix_link(self):
        h = page("/report/weekly")
        self.assertIn("<a class=h2link href='/fix'>To fix →</a>", h)
        self.assertNotIn("(To fix)</a>", h)
        self.assertIn("div.wtop.wkly{justify-content:center}", S.CSS)

    def test_s93_weekly_at_on_hover(self):
        h = S.weekly_when_html("Mon 08:30")
        self.assertNotIn("<code>notify</code>", h)
        self.assertIn("title='Config file: notify.weekly_at'", h)


class Tasks(unittest.TestCase):
    def test_r5_first_sentence(self):
        self.assertEqual(S.job_line_split("Only reads. A b c. D e."), ("Only reads. A b c.", "D e."))
        self.assertEqual(S.job_line_split("Only reads. Just this."), ("Only reads. Just this.", ""))
        self.assertEqual(S.job_line_split("One (a. B) two. Three."), ("One (a. B) two.", "Three."))

    def test_r5_tasks_page_folds_the_rest(self):
        h = page("/system/tasks")
        self.assertIn("<details class=jmore><summary>More</summary>", h)
        self.assertIn("table.cards.tasks tr>td:last-child::before{display:none}", S.CSS)


class SmallFixes(unittest.TestCase):
    def test_l9_about_checkbox(self):
        h = S.support_bundle_html(True)
        self.assertIn("Include library titles", h)
        self.assertNotIn("(and overlay.json)", h)
        self.assertNotIn("never holds secrets.json", h)

    def test_l9_leaving_soon_table(self):
        self.assertIn("table.lsout{width:auto", S.CSS)
        self.assertIn("details.lsskip{margin-top:12px}", S.CSS)

    def test_s93_rules_prose_once(self):
        h = page("/settings?tab=rules")
        self.assertLessEqual(text(h).count("removals by the job stay off"), 1)


if __name__ == "__main__":
    unittest.main()
