"""1.0.7 visual review fixes: the page's shape for the findings the review shots showed (phone "?" circles, Page
width's own card, Report only's "?" in its line, and the rest). Offline. Run: python3 -m unittest discover -s tests"""
import os, re, sys, unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.dirname(HERE))
import _testenv  # noqa: E402,F401
import service as S  # noqa: E402


class FieldHelpOnPhones(unittest.TestCase):
    def test_help_is_one_column_and_a_circle(self):
        css = S.CSS if hasattr(S, "CSS") else open(S.__file__, encoding="utf-8").read()
        self.assertIn("@media (max-width:760px){form>label>:is(details.fq,.mut,.fhelp){grid-column:1}}", css)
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
        # a <details> inside a <p> would close the paragraph: the line is a div
        self.assertNotRegex(h, r"<p>[^<]*(<b>[^<]*</b>[^<]*)?<details")
        self.assertIn("<div class=ropara>Report only is <b>off</b>", h)
        self.assertLess(h.index("details class="), h.index("</div>"))



class ReportOnlyFirst(unittest.TestCase):
    """V7: with Report only on, the upgrade search says so first, never "waiting on a safety check" """
    def test_sweep_words(self):
        old = S.REPORT_ONLY_FN
        self.addCleanup(setattr, S, "REPORT_ONLY_FN", old)
        self.assertEqual(S.sweep_reason_words("waiting", "mover: mover is running")[0], "waiting on a safety check")
        S.REPORT_ONLY_FN = lambda: True
        word, said, _ = S.sweep_reason_words("waiting", "mover: mover is running")
        self.assertEqual(word, "paused")
        self.assertIn("Report only is on", said)
        self.assertEqual(S.sweep_reason_words("off", "")[0], "off")
