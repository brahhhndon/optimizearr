"""Help text the owner can read: help_line / help_list escape what they are given and fold the long tail under More,
Settings → General puts help beside each field, its Mode choices say what they do (each app's usual ladder first),
and the old one-paragraph footer is gone."""
import os, sys, unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
sys.path.insert(0, HERE)
import _testenv  # noqa: E402,F401
import service as S  # noqa: E402


class Helpers(unittest.TestCase):
    def test_help_line_escapes(self):
        self.assertEqual(S.help_line("a <b> & c"), "<span class=fhelp>a &lt;b&gt; &amp; c</span>")
        self.assertEqual(S.help_line(""), "")

    def test_help_list_escapes_points_lead_and_more(self):
        out = S.help_list(["<i>x</i>", ""], ["tail <s>"], lead="lead & <u>")
        self.assertIn("<p class=help>lead &amp; &lt;u&gt;</p>", out)
        self.assertIn("<li>&lt;i&gt;x&lt;/i&gt;</li>", out)
        self.assertEqual(out.count("<li>"), 2)                        # the empty point is dropped
        self.assertIn("<details class=hmore><summary>More", out)
        self.assertIn("<li>tail &lt;s&gt;</li>", out)
        self.assertNotIn("<i>", out)

    def test_html_is_kept_as_built(self):
        out = S.help_list([S.Html("<b>bold</b>")])
        self.assertIn("<li><b>bold</b></li>", out)
        self.assertEqual(S.help_list([]), "")
        self.assertNotIn("<details", S.help_list(["one"]))

    def test_help_text_style_is_readable(self):
        # running text: a wide cap (about 120 characters) with even line ends, never a 75ch column on a wide page
        self.assertIn(".help{color:var(--text);font-size:14px;line-height:1.55;max-width:120ch", S.CSS)
        self.assertNotIn("max-width:75ch", S.CSS)
        self.assertIn("p,li,dd,.help,.mut,.fhelp,td div.mut,.howto{text-wrap:pretty}", S.CSS)
        self.assertIn("h1,h2,h3,summary h2,summary{text-wrap:balance}", S.CSS)
        self.assertIn(".howto{width:fit-content;max-width:min(100%,130ch)", S.CSS)   # a box shrinks to its text
        self.assertIn(".fhelp{display:block;color:var(--text)", S.CSS)


class General(unittest.TestCase):
    def view(self, app="radarr", ladders=("tv", "standard")):
        return {"instances": {"lib": "http://lib:7878"}, "static": True, "ladders": list(ladders),
                "modes": {"lib": {"mode": "protect", "app": app, "score_profiles": ["HD-1080p"]}}}

    def test_mode_labels_and_help(self):
        out = S.render_settings([], True, tab="libraries", view=self.view())
        self.assertIn("<option value=protect selected>Read only</option>", out)      # short: the help says more
        self.assertIn(">Managed</option>", out)
        self.assertIn("What do these types do?", out)
        self.assertIn("the page's Search buttons still work", out.replace("&#x27;", "'"))
        self.assertNotIn("movie ladder", out)                                     # plain Managed
        self.assertIn("name='mode_lib'", out)                         # same field names
        self.assertIn("value='tiered:standard'", out)
        self.assertIn("<option value=protect selected>", out)

    def test_ladder_order_per_app(self):
        # only the app's usual ladder is offered (the other app's, unexplained, is not; one already in use stays)
        out = S.render_settings([], True, tab="libraries", view=self.view("radarr"))
        self.assertIn("value='tiered:standard'", out)
        self.assertNotIn("value='tiered:tv'", out)
        out = S.render_settings([], True, tab="libraries", view=self.view("sonarr", ("standard", "tv")))
        self.assertIn("value='tiered:tv'", out)
        self.assertNotIn("value='tiered:standard'", out)
        v = self.view("sonarr", ("standard", "tv"))
        v["modes"]["lib"].update(mode="tiered", ladder="standard")
        out = S.render_settings([], True, tab="libraries", view=v)
        self.assertLess(out.index("value='tiered:tv'"), out.index("value='tiered:standard' selected"))
        self.assertEqual(S.ladders_for("lidarr", ["b", "a"]), ["b", "a"])
        self.assertEqual(S.ladders_for("sonarr", ["standard"]), ["standard"])

    def test_field_help_replaces_the_footer(self):
        out = S.render_settings([], True, tab="libraries", view=self.view())
        # the table's help is said once, under it, not on every row
        self.assertIn("type the names, separated by commas.", out)
        # the language guards box has its own line under it (5.16), not a line in the fold
        self.assertNotIn("Language guards: a foreign dub", out)
        self.assertIn("A key saved on Settings → Keys is tied to the address", out)
        self.assertIn("takes effect when you plan and Apply there", out)
        self.assertNotIn("Read only: never written, only reported on.", out)
        self.assertNotIn("Quality profiles to score: the profile(s)", out)


if __name__ == "__main__":
    unittest.main()
