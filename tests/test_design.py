"""The design pass: hubs with tabs, the folded intro, poster boxes, the season accordion, the profile
comparison and the labeled staging forms. Layout only: the buttons and endpoints are the ones the other tests check.
Run: python3 -m unittest discover -s tests -v"""
import os, re, sys, unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.dirname(HERE))
import _testenv  # noqa: E402,F401  each test starts clean (tests/_testenv.py)
import service as S  # noqa: E402
import test_title_page as P3  # noqa: E402


class Hubs(unittest.TestCase):
    def test_every_hub_tab_is_a_served_page_with_a_title(self):
        for hub, name, tabs in S.HUB_TABS:
            self.assertIn(hub, {u for u, _ in S.NAV}, hub)                      # a hub is a sidebar link
            for u, _ in tabs:
                self.assertIn(u.split("?", 1)[0], S.NAV_PAGES)
                self.assertTrue(u in S.HUB_TITLE_PATH.values() or "?" in u, u)   # some page title shows its tabs
        self.assertTrue(all(re.match(r"^/[a-z/-]*\Z", u) for u in S.NAV_PAGES))  # fixed paths, no queries

    def test_tabs_on_the_page(self):
        # Explain a release has one home: a tab of the Ladder, beside What if
        self.assertIn("<a href='/explain' aria-current=page>Explain a release</a>",
                      S.page("Explain a release", "<p>x</p>"))
        html = S.page("Templates", "<p>x</p>")
        self.assertIn("<div class=hub role=navigation aria-label='Ladder pages'><a href='/ladder'>Ladder</a>", html)
        self.assertIn("<a href='/templates' aria-current=page>Templates</a>", html)
        self.assertIn("aria-current=page>Logs</a>", S.page("Log: verify", ""))
        self.assertNotIn("class=hub", S.page("Status", ""))
        self.assertNotIn("class=hub", S.page("Settings", ""))

    def test_intro_is_folded(self):
        html = S.page("Queue", "")
        self.assertIn("<details class=intro><summary><b>About this page</b>", html)
        self.assertNotIn("<details class=intro open", html)
        self.assertIn("<b>What to do here:</b>", html)


class Posters(unittest.TestCase):
    def test_placeholder_keeps_the_row_shape(self):
        self.assertEqual(S.poster_initials("The Dark Knight"), "DK")
        self.assertEqual(S.poster_initials("<x>"), "X")
        box = S.poster_box("../bad", 5, "Heat <1995>")
        self.assertEqual(box, "<span class='pst ph' aria-hidden=true>H1</span>")
        self.assertIn("<div class=tw><span class='pst ph'", S.with_poster("radarr", 5, "Heat", "<a>Heat</a>"))
        self.assertNotIn("float:left", S.CSS)


class Seasons(unittest.TestCase):
    def setUp(self):
        S.PAGE_AUTH_FN = lambda: "password"
        self.addCleanup(lambda: setattr(S, "PAGE_AUTH_FN", lambda: None))

    def test_episode_rows_carry_their_file(self):
        self.assertEqual(S.file_episodes("Show.S01E02E03.mkv"), (1, [2, 3]))
        self.assertEqual(S.file_episodes("Show.S02E01-E03.mkv"), (2, [1, 2, 3]))
        self.assertIsNone(S.file_episodes("Movie.2019.mkv"))
        eps = [{"id": 101, "season": 1, "episode": 1, "title": "Pilot", "air": "2020-01-01", "monitored": True,
                "has_file": True, "cutoff_unmet": False}]
        h = S.render_title(dict(P3.SERIES, episodes=eps), {}, [], {"sonarr": {"app": "sonarr", "mode": "tiered"}})
        sec = h.split("<section id=seasons class=seasons>", 1)[1].split("</section>", 1)[0]
        # 1.1.2 (R15-4): nothing missing: closed, and a closed season is only its header, a link that opens it
        self.assertIn("<a class=ssn-shut id='season-1' href='/title?lib=sonarr&amp;id=42&amp;season=1#season-1'", sec)
        self.assertNotIn("Interactive Search season 1", sec)
        h = S.render_title(dict(P3.SERIES, episodes=eps), {}, [], {"sonarr": {"app": "sonarr", "mode": "tiered"}},
                           season=1)
        sec = h.split("<section id=seasons class=seasons>", 1)[1].split("</section>", 1)[0]
        self.assertIn("<details class=ssn id='season-1' open>", sec)              # the season asked for
        self.assertIn("Interactive Search season 1", sec)                            # the season's buttons in its header
        row = sec.split("id='r-ep-sonarr-101", 1)[1].split("</tr>", 1)[0]
        self.assertIn("<div class=fp>", row)                                    # S01E01's file, inline
        self.assertIn("class='pill lab c265'>x265</span>", row)
        self.assertIn("name='do' value='delete-file'", sec)                     # the files stay, folded
        self.assertNotIn("<h2>Files", h)


class Profiles(unittest.TestCase):
    def test_side_by_side_and_labels(self):
        lb = {"instance": "radarr", "app": "radarr", "mode": "tiered", "protected": False,
              "live": {"quality": [{"name": "HD", "cutoff": "Bluray-1080p", "upgrades": True, "allowed": []}]},
              "want": {"quality_profiles": {"HD": {"cutoff": "Bluray-1080p"}}},
              "staged": {"quality_profiles": {"HD": {"cutoff": "WEB <1080p>"}}}}
        html = S.render_profiles({"libraries": [lb]})
        self.assertIn("<th>In Radarr now</th><th>Your config</th><th>Staged</th>", html)
        self.assertIn("<td class='chg'>WEB &lt;1080p&gt;</td>", html)
        self.assertIn("<summary title='the pending instances.json'>Raw JSON: staged on Changes</summary>", html)
        self.assertNotIn("<summary>instances.json asks for", html)
        forms = S.profile_forms(lb)
        self.assertIn("<label class='fl wide'>Allowed qualities, highest first<textarea name=qualities", forms)
        self.assertIn("WEB 1080p: WEBDL-1080p, WEBRip-1080p", forms)
        self.assertNotIn("placeholder=", forms)
        for name in ("cutoff", "tags", "usenet_delay", "minimum_score", "profile"):
            self.assertRegex(forms, f"<label class='fl[^']*'>[^<]+<(input|select) name={name}[ >]")


if __name__ == "__main__":
    unittest.main()
