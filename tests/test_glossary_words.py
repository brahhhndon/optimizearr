"""Help's glossary covers the words pills and headers use, its headwords carry no internal word, a page whose buttons
are off for want of a password says so in words, and meaning that was hover-only is on the page too."""
import os
import re
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.dirname(HERE))
import _testenv  # noqa: E402,F401  each test starts clean (tests/_testenv.py)
import service as S  # noqa: E402
from test_library_pages import LIBS, NOW, upgrades  # noqa: E402

_TAG_RX = re.compile(r"<[^>]+>")


def visible(html):
    """the words a phone shows: tags and hover titles dropped, entities as written by _e"""
    return re.sub(r"\s+", " ", _TAG_RX.sub(" ", html)).replace("&#x27;", "'").replace("&amp;", "&")


class Glossary(unittest.TestCase):
    def test_pill_and_header_words_have_an_entry(self):
        heads = [t.lower() for t, _ in S.GLOSSARY]
        for w in ("Findings", "held", "report only", "strike", "lane", "cutoff", "rank", "Read only", "LQ",
                  "arr", "indexer", "blocklist", "RSS", "monitored", "grab", "buttons"):
            self.assertTrue(any(w.lower() in h for h in heads), w)

    def test_headwords_carry_no_internal_word_or_path(self):
        for t, d in S.GLOSSARY:
            for bad in ("(fleet)", "(sweep)", "(verify)", "(drift)", "(guards)", "/"):
                self.assertNotIn(bad, t)
        # the internal word moved to the end of its definition, where logs and the config file still find it
        g = dict(S.GLOSSARY)
        self.assertNotIn("fleet", g["Apps"])                 # round 4 (D2): a developer word, plain words only
        self.assertTrue(g["Upgrade search"].endswith("In logs and the config file: sweep."))

    def test_every_page_with_an_intro_has_its_words(self):
        for title in ("Search", "Apps", "Tasks", "Activity log", "Undo an apply", "Naming fix", "Trends", "Wanted",
                      "Explain a release", "Plex", "Jellyfin / Emby", "Settings", "Find", "Title"):
            self.assertIn(title, S.PAGE_GLOSS, title)
            self.assertIn("Words on this page:", S.intro_html(title), title)
            for _, gid in S.PAGE_GLOSS[title]:
                self.assertIn(gid, S.GLOSSARY_IDS, (title, gid))

    def test_help_explains_the_buttons(self):
        h = S.render_help()
        self.assertIn("<dt id='buttons'>", h)
        self.assertIn("ends in … shows what it will do on the next page", visible(h))
        self.assertIn("href='/help#buttons'>a button ending in … asks first</a>", S.page("Status", ""))


class NoPassword(unittest.TestCase):
    def tearDown(self):
        S.PAGE_AUTH_FN = lambda: None

    def body(self):
        return ("<section><h2>Rows</h2><table><tr><th>title</th><th></th></tr><tr><td>A</td><td>" +
                S.act_form({"do": "search", "label": "Search now", "instance": "radarr", "item": "1"}, "/fix") +
                "</td></tr></table></section>")

    def test_the_reason_is_said_once_before_the_first_table(self):
        S.PAGE_AUTH_FN = lambda: None
        h = S.page("To fix", self.body() + self.body())
        self.assertEqual(h.count(S.NOPASS_LINE), 1)
        self.assertLess(h.index(S.NOPASS_LINE), h.index("<table"))
        self.assertIn("href='/settings?tab=login'>Set a page password →</a>", h)
        self.assertIn(f"disabled title='{S.NOPASS_TIP}'", h)                      # the hover stays

    def test_no_line_with_a_password_or_without_off_buttons(self):
        S.PAGE_AUTH_FN = lambda: None
        self.assertNotIn(S.NOPASS_LINE, S.page("To fix", "<table><tr><td>x</td></tr></table>"))
        S.PAGE_AUTH_FN = lambda: "password"
        self.assertNotIn(S.NOPASS_LINE, S.page("To fix", self.body()))

    def test_every_off_builder_is_seen(self):
        S.PAGE_AUTH_FN = lambda: None
        for html in (S.gate_form("/x", {}, "Relabel…"), S.fix_rename_form(["radarr:1"], "/fix"),
                     S.tb_act({"do": "search", "label": "Search now"}, "/", "search"),
                     S.undo_button("plex-addedat-20261201-010101.jsonl")):
            if html:
                self.assertIn(S.NOPASS_LINE, S.page("To fix", html), html)


class VisibleMeaning(unittest.TestCase):
    """what a title= says is on the page in words too (a phone shows no title)"""

    def test_controls(self):
        S.PAGE_AUTH_FN = lambda: "password"
        try:
            t = {"instance": "radarr", "item": "7", "season": "", "title": "Glass Harbor"}
            cases = (
                (S.snooze_menu(t, "/fix", inline=True), "nothing changes in Radarr/Sonarr"),
                (S.fix_hide_row("x1", "/fix", "Glass Harbor"), "Only here. Nothing else changes"),
                (S._call_line({"call": "PUT /library/collections/9", "what": "Leaving Soon"}),
                 "PUT /library/collections/9"),
                (S.REPORT_ONLY_PILL, "report only"),
            )
        finally:
            S.PAGE_AUTH_FN = lambda: None
        for html, words in cases:
            self.assertIn(words, visible(html), html)
        self.assertEqual(S._call_line({"call": "PUT /x", "what": "did PUT /x"}), "")    # said already

    def test_sidebar_says_off_in_words(self):
        nav = S.nav_html("/apps")
        for m in re.finditer(r"<span class=offw>([^<]*)</span>", nav):
            self.assertIn(m.group(1), ("off", "not set up"))

    def test_safety_check_words(self):
        self.assertIn(">says wait<", S.guard_pill("wait"))
        self.assertIn(">couldn&#x27;t check<", S.guard_pill("error"))


class UpgradesWords(unittest.TestCase):
    def test_strip_says_better_and_worse(self):
        h = S.render_upgrades(upgrades(), "", None, LIBS, "", "", {}, NOW)
        strip = "".join(re.findall(r"<div class='strip ustats'>.*?</div>", h))
        self.assertTrue(strip)
        words = visible(strip)
        self.assertNotRegex(words, r"\d (up|down)\b")
        for w in ("29 better", "1 worse", "3 same score", "8 first copies", "points per upgrade"):
            self.assertIn(w, words)
        self.assertIn("Better / worse: the new file scores higher / lower than the one it replaced.", visible(h))


if __name__ == "__main__":
    unittest.main()
