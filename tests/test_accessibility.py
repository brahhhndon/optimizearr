"""Layout and accessibility: names that wrap at dots, mid-width grids, row context in aria-labels,
page titles, the confirm page's sidebar item, contrast of dimmed text. Offline; made-up titles only.
Run: python3 -m unittest discover -s tests -v"""
import os, re, sys, unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.dirname(HERE))
import _testenv  # noqa: E402,F401  each test starts clean (tests/_testenv.py)
import service as S  # noqa: E402

LIBS = {"radarr": {"app": "radarr", "mode": "tiered"}, "sonarr": {"app": "sonarr", "mode": "tiered"}}


def media(css, cond):
    """every @media block whose condition contains cond, joined"""
    out = []
    for m in re.finditer(r"@media ([^{]*)\{", css):
        if cond not in m.group(1):
            continue
        i, depth = m.end(), 1
        while depth and i < len(css):
            depth += {"{": 1, "}": -1}.get(css[i], 0)
            i += 1
        out.append(css[m.end():i - 1])
    return "".join(out)


class Names(unittest.TestCase):
    def test_release_name_breaks_at_dots_and_keeps_its_group(self):
        h = S.wrap_name("Some.Film.2016.1080p.BluRay.x265-PixelForge.mkv")
        self.assertIn("Some.<wbr>Film.<wbr>", h)
        self.assertIn("<span class=nwg>-PixelForge.mkv</span>", h)
        self.assertIn(".nwg{white-space:nowrap}", S.CSS)
        self.assertEqual(S.wrap_name("<b>"), "&lt;b&gt;")

    def test_files_table_is_a_phone_card_and_a_mid_width_grid(self):
        h = S.cardify("<table class=tfiles><tr><th>file</th><th>codec</th></tr><tr><td>a</td><td>x265</td></tr></table>")
        self.assertIn("class='cards tfiles'", h)
        self.assertIn("data-label='Codec'", h)
        self.assertIn("table.tfiles tr{display:grid", media(S.CSS, "(min-width:47.5625em) and (max-width:79.9375em)"))

    def test_leaving_soon_rules_are_one_wrapping_pill_each(self):
        h = S.ls_rule_cell({"rule": "per season: watched_more_than_days, tag_schedules: kids", "reason": "r"})
        self.assertIn("<span class=mut>per season:</span> ", h)
        self.assertEqual(h.count("class='pill p-mut pw'"), 2)
        self.assertIn(">Watched long ago</span>", h)                  # words, the key on hover
        self.assertIn("title='watched_more_than_days'", h)
        self.assertIn(".pill.pw{white-space:normal", S.CSS)

    def test_queue_state_keeps_its_bracket_out_of_the_pill(self):
        # a long state never stretches the pill; the bracket goes under it
        h = S.queue_state_html("waiting to unpack (1 h of 24)", {"waiting": True})
        self.assertIn("waiting to unpack</span>", h)
        self.assertIn("<div class=mut>(1 h of 24)</div>", h)


class RowNames(unittest.TestCase):
    """a control that repeats on every row names its row, starting with the words on it (voice control finds it)"""

    def test_the_wizards_library_choices(self):
        import test_library_types as LT
        cfg = LT.anime_cfg()
        h = S._wiz_taste(S.wizard_draft_from_config(cfg), LT.W.ctx(cfg))
        radios = re.findall(r"<input type=radio [^>]*name='mode~[^>]*>", h)
        names = re.findall(r"<input type=radio aria-label='([^']*)' name='mode~", h)
        self.assertGreater(len(radios), 8)
        self.assertEqual((len(names), len(set(names))), (len(radios), len(radios)))
        self.assertIn("Read only: radarr", names)
        self.assertIn("Managed: radarr-4k", names)                              # the grayed one too

    def test_settings_storage_and_upgrades_rows(self):
        m = {"app": "radarr", "mode": "tiered", "kind": "tiered", "variants": ["Keep"], "score_profiles": []}
        self.assertIn("aria-label='Keep: radarr'", S.variant_boxes("radarr", m))
        h = S.libraries_profiles_cell("radarr", m, [{"name": "HD-1080p", "scored": 0}])
        self.assertIn("aria-label='HD-1080p: radarr'", h)
        self.assertIn("aria-label='+ add a profile name: radarr'", h)
        self.assertIn("aria-label='Stage: Efficient: Heat'",
                      S.overlay_buttons({"radarr": ["Efficient"]}, "radarr", 5, "Heat", 1995, short=True))
        self.assertIn("aria-label='Explain both: Heat'",
                      S.loop_explain_link({"title": "Heat", "chain": [{"release": "a"}, {"release": "b"}]}, None))
        self.assertIn("<a class=brand href='/' aria-label='Optimizearr: Status'>", S.nav_html("/"))


class Queue(unittest.TestCase):
    def test_force_import_goes_under_more(self):
        # two buttons and More, never four in a row
        r = {"instance": "radarr", "downloadId": "D1", "queue_id": 1, "movieId": 1, "title": "Film 1",
             "release": "Film.1.1080p.x265-GRP", "protocol": "torrent", "category": "needs_you", "detail": "why",
             "force_import": True}
        cell = S.queue_act_cell(r, LIBS, None, "q-x")
        before, _, menu = cell.partition("class=rmenu")
        self.assertIn("Import…", before)
        self.assertNotIn("Force import…", before)
        self.assertIn("Force import…", menu)

    def test_wide_columns_fit_two_buttons_more_and_explain(self):
        wide = media(S.CSS, "min-width:80em")
        self.assertIn("col.qc-act{width:300px}", wide)
        self.assertIn("div.rel wbr{display:none}", wide)     # one line with an ellipsis there


class Labels(unittest.TestCase):
    def setUp(self):
        self._auth = S.PAGE_AUTH_FN
        S.PAGE_AUTH_FN = lambda: True

    def tearDown(self):
        S.PAGE_AUTH_FN = self._auth

    def test_run_now_and_log_say_which_job(self):
        h = S.run_now_cell("verify", {"run_now": True}, "/system/tasks")
        self.assertIn("aria-label='Run now: Config check'", h)

    def test_generic_buttons_name_their_row(self):
        # act_form adds the title when the label doesn't carry it
        h = S.act_form({"do": "search", "instance": "sonarr", "title": "Show", "season": "2", "label": "Search"},
                       "/title")
        self.assertIn("aria-label='Search: Show season 2'", h)

    def test_codec_header_keeps_its_small_x(self):
        h = S.sort_th("x265", "codec", "title", "", lambda k, d: "/x")
        self.assertIn(">x265<", h.replace("</a>", "<"))
        self.assertNotIn("X265", h)


class Titles(unittest.TestCase):
    def test_confirm_page_marks_the_page_it_came_from(self):
        # the header says Confirm, the tab title says what, and the sidebar marks the page it came from
        h = S.render_confirm("Remove Film 1?", "<p>x</p>", "/act", {"do": "queue-remove"}, "Remove", "/queue",
                             danger=True, current="/queue")
        self.assertIn("<h1>Confirm</h1>", h)
        self.assertIn("<title>Remove Film 1? · Optimizearr</title>", h)
        self.assertEqual(S.page_current(h), "/queue")

    def test_current_is_a_plain_path_only(self):
        self.assertEqual(S.page_current_attr("/queue"), " data-current='/queue'")
        for bad in ("/queue?x=1", "javascript:x", "/a'b", "", None, "/" + "a" * 80):
            self.assertEqual(S.page_current_attr(bad), "")
        self.assertIsNone(S.page_current("<main id=main tabindex=-1>"))


class Contrast(unittest.TestCase):
    def test_dimmed_text_uses_the_muted_color_not_opacity(self):
        # placeholders and unchecked choices meet 4.5:1 in both themes
        self.assertIn("input::placeholder,textarea::placeholder{color:var(--mut);opacity:1}", S.CSS)

    def test_phone_and_tablet_tap_targets(self):
        self.assertIn("(pointer:coarse) and (min-width:47.5625em)", S.CSS)
        self.assertIn(".rmp :is(.btn,button){height:44px!important}", S.CSS)


class Robust(unittest.TestCase):
    def test_space_hogs_leaves_out_gb_per_hour_below_the_sidebar_width(self):
        # at 768 px
        self.assertIn("table.hogs tr>:nth-child(6):not([colspan]){display:none}",
                      media(S.CSS, "(min-width:47.5625em) and (max-width:63.9375em)"))


if __name__ == "__main__":
    unittest.main()
