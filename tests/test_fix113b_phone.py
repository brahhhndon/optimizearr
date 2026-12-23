"""1.1.3, the second live review on a phone and a tablet (PHONE-1 to 7, 9 to 11): a confirm's buttons are never under the
bottom bar, Upgrades' buttons share one edge, wide tables are cards, library names stay whole. Offline; made-up names.
Run: python3 -m unittest discover -s tests -v"""
import base64, json, os, re, sys, unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.dirname(HERE))
sys.path.insert(0, os.path.join(os.path.dirname(HERE), "tools"))
import _testenv  # noqa: E402,F401
import service as S  # noqa: E402
import layout_check as L  # noqa: E402

LIBS = ("homelab-radarr", "homelab-radarr-kids", "radarr")
try:
    CHROME = L.chrome_path()
except Exception:                            # noqa: BLE001
    CHROME = ""


def source(name):
    with open(os.path.join(os.path.dirname(HERE), "service_parts", name), encoding="utf-8") as fh:
        return fh.read()


def shown(body):
    """body in a small page with the real stylesheet and a phone's bottom bar"""
    return ("<!doctype html><html><meta charset=utf-8><meta name=viewport content='width=device-width,initial-scale=1'>"
            f"<style>{S.CSS}</style><body><nav><div class=pbar><a class=pb href='/'><span class=pl>Status</span></a></div>"
            f"</nav><main><div class=content>{body}</div></main></body></html>")


class LibraryNames(unittest.TestCase):
    def names(self, h):
        return S.lib_names_html(h, LIBS)

    def test_a_name_in_text_is_one_piece(self):
        self.assertEqual(self.names("<li>homelab-radarr-kids, homelab-radarr: two</li>"),
                         "<li><bdi class=libn>homelab-radarr-kids</bdi>, <bdi class=libn>homelab-radarr</bdi>: two</li>")
        self.assertEqual(self.names("<b>radarr</b>"), "<b>radarr</b>")               # no hyphen, nothing to keep

    def test_only_text_and_only_the_whole_name(self):
        for h in ("<a href='/title?lib=homelab-radarr'>x-y</a>", "<option value=a>homelab-radarr</option>",
                  "<title>homelab-radarr</title>", "<text x=1>homelab-radarr</text>", "<code>homelab-radarr</code>",
                  "<button>Stage for homelab-radarr</button>", "<td>/media/homelab-radarr/a</td>",
                  "<td>homelab-radarr-old my-homelab-radarr homelab-radarr.json</td>"):
            self.assertEqual(self.names(h), h)

    def test_no_library_no_change(self):
        self.assertEqual(S.lib_names_html("<b>a-b</b>", {}), "<b>a-b</b>")
        self.assertEqual(S.lib_names_html("<b>a-b</b>", {"plain": {}}), "<b>a-b</b>")

    def test_the_queue_keeps_the_name_whole_for_it(self):
        self.assertNotIn("wbr", S._e("homelab-radarr"))
        src = source("09_changes.py")
        self.assertNotIn("qlib>{rel_wbr(", src)


class Cards(unittest.TestCase):
    def test_three_wide_tables_are_cards_with_labels(self):
        h = S.cardify(S.torrent_switch_list({}))
        self.assertIn("<table class='cards swlist'>", h)
        self.assertIn("<td data-label='What it does now'", h)
        h = S.cardify("<table class=snapt><tr><th>section</th><th class=num>items now</th></tr>"
                      "<tr><td>Movies</td><td class=num>75,412</td></tr></table>")
        self.assertIn("<table class='cards snapt'>", h)
        self.assertIn("<td data-label='Items now' class=num>", h)
        self.assertIn("<table class='cards styl'>", S.cardify("<table class=styl><tr><th>title</th></tr>"
                                                              "<tr><td>A</td></tr></table>"))


class Words(unittest.TestCase):
    def test_a_dot_that_may_wrap_is_a_separator_of_its_own(self):
        h = S.apply_undo_line({"backup": "pre-apply-20260102-030405"}, None)
        self.assertIn("then asks</span><span class=dsep> · </span><a class=nw href='/undo'>", h)

    def test_two_links_of_a_history_row_have_a_dot_between_them(self):
        h = S.title_history_row({"event": "downloadFolderImported", "release": "Made.Up.2020.1080p.x265-AAA"}, "radarr",
                                "Made.Up.2020.1080p.x264-BBB")
        self.assertIn("Explain</a> · <a href=", h)

    def test_an_episode_range_stays_on_one_line(self):
        rows = [{"season": 4, "episode": n, "item": 7, "title": "Made Up Show"} for n in range(14, 51)]
        self.assertEqual(S._wanted_ep_span(rows), " · S04E14–E50")
        src = source("19_ui_extras.py")
        self.assertIn("<span class=dsep> · </span><span class=nw>{span[3:]}</span>", src)

    def test_per_title_copies_is_one_row(self):
        h = S.variant_boxes("homelab-radarr", {"app": "radarr", "mode": "tiered", "is_4k": False, "variants": ["Keep"]})
        self.assertIn("<div class=vkrow><input type=hidden", h)


class ConfirmCard(unittest.TestCase):
    def test_the_layout_checks_card_is_the_pages_own(self):
        def bones(h):
            h = h[h.index("<section class='dlg"):]
            return re.findall(r"class=(?:'[^']*'|[\w-]+)", h[h.index("<div class=dlg-f>"):h.index("</section>")])
        real = S.render_confirm("Confirm", "<h2>Replace this file?</h2>", "/act", {"do": "x"}, "Replace file", "/",
                                danger=True, check="I understand", aside=("/title", "Interactive Search instead"))
        self.assertEqual(bones(real)[:-1], bones(L.confirm_html(2, True, True))[:-1])
        self.assertIn("<div class=dlg-b>", real)


@unittest.skipUnless(CHROME and os.path.exists(CHROME), "no Chrome here")
class Boxes(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.ch = L.Chrome()

    @classmethod
    def tearDownClass(cls):
        cls.ch.close()

    def show(self, body, width, page=shown):
        self.ch.viewport(width)
        self.ch.load("data:text/html;base64," + base64.b64encode(page(body).encode()).decode())

    def test_a_confirms_buttons_are_never_under_the_bottom_bar(self):
        for width in (320, 390, 1280):
            for name, *shape in L.CONFIRM_SHAPES:
                self.show(L.confirm_html(*shape), width)
                self.assertEqual(L.rule_confirm(self.ch.evaluate(L.CONFIRM_JS + "()"), name), [], (width, name))

    def test_the_check_finds_a_footer_stuck_under_the_bar(self):
        self.show(L.confirm_html(40, True, True), 390, lambda b: shown(b).replace("</style>", ".dlg>.dlg-f{position:sticky!important}</style>"))
        m = self.ch.evaluate(L.CONFIRM_JS + "()")
        found = " ".join(f["detail"] for f in L.rule_confirm(m, "long"))
        self.assertIn("'Cancel, back to Status' is covered", found)
        self.assertIn("stuck footer covers", found)

    def test_the_selection_bars_words_are_level_with_its_buttons(self):
        bar = ("<section><input type=checkbox class=bsel checked><form class='bulk inline stick bmbar'>"
               "<span class=qk-sel>1 selected:</span><button class=bfirst>Hide selected for 30 days</button>"
               "<span class=bmx><button>Hide selected for good</button><span class='mut caps'>Per press, at most: 200 to hide"
               "</span><span class=bsall><a href='/'>Select all 25 on this page</a></span><span class='mut qk-hint'>"
               "Shift-click ticks a run of rows.</span></span></form></section>")
        def off(page=shown):
            self.show(bar, 1600, page)
            m = json.loads(self.ch.evaluate(L.MEASURE_JS + "(false)"))
            return [f["detail"] for f in L.rule_bar(m) if "middle of the buttons" in f["detail"]]
        self.assertEqual(off(), [])
        old = off(lambda b: shown(b).replace("</style>", "form.bulk.bmbar>span.bmx>*{align-self:flex-start!important}</style>"))
        self.assertEqual(len(old), 1, old)                              # the check finds what 1.1.3 first shipped
        self.assertIn("above the middle", old[0])

    def test_upgrades_buttons_share_the_texts_edge(self):
        def row(label, exp):
            return ("<tr class='urow f-bad'><td><a class=tl href='/'>Made Up</a></td><td><span class=ubn>Before</span></td>"
                    f"<td class=act><div class='acts uacts'><form class=inline><button class=small>{label}</button></form>"
                    f"<a class=fexp href='/'>{exp}</a></div></td></tr>")
        self.show("<section><table class=uneeds><tr><th>title</th><th>before</th><th>do</th></tr>" + row("Search", "Explain "
                  "both") + row("Interactive Search (1–2 min)", "Explain the 5 releases") + "</table></section>", 390)
        left = ("[...document.querySelectorAll('tr.urow a.tl, tr.urow button, tr.urow a.fexp')]"
                ".map(e => Math.round(e.getBoundingClientRect().left))")
        self.assertEqual(len(set(self.ch.evaluate(left))), 1)
        self.show("<section><table class=uneeds>" + row("Search", "Explain both") + row(
            "Interactive Search (1–2 min)", "Explain the 5 releases") + "</table></section>", 800)
        xs = self.ch.evaluate(left.replace("tr.urow a.tl, ", ""))
        self.assertEqual(len(set(xs)), 1)

    def test_a_stage_button_wraps_inside_its_card(self):
        self.show(S.cardify("<section><table><tr><th>group</th><th>stage</th></tr><tr><td>Harbor</td><td><a class='btn small' "
                            "href='/'>Stage: no rank (0 points) on the Ladder →</a></td></tr></table></section>"), 390)
        self.assertLessEqual(self.ch.evaluate("document.querySelector('a.btn').getBoundingClientRect().right"), 380)

    def test_a_ranks_name_and_groups_start_at_the_cards_edge_on_a_phone(self):
        self.show(S.cardify("<section class=ladder><table><tr><th>#</th><th>rank</th><th>groups</th></tr><tr><td class=num>1</td>"
                            "<td class=lfull>x265 Made</td><td class=lfull><div class=chips><a class=chip>Up</a></div></td></tr>"
                            "</table></section>"), 390)
        xs = self.ch.evaluate("['td.num', '.chips'].map(s => Math.round(document.querySelector(s)"
                              ".getBoundingClientRect().left))")
        self.assertEqual(xs[0], xs[1])

    def test_a_state_pill_never_breaks_inside_a_word(self):
        self.show("<section>" + S.cardify("<table><colgroup class=qcols><col><col><col><col></colgroup><tr><th>a</th><th>b</th>"
                  "<th>c</th><th>State</th></tr><tr><td>A</td><td class=qlib>homelab-radarr</td><td>w</td><td>"
                  "<span class='pill p-bad'>would be removed</span></td></tr></table>") + "</section>", 768)
        # it may take two lines, each word whole
        cut = self.ch.evaluate("(() => { const n = document.querySelector('.pill').firstChild, r = document.createRange();"
                               " return [...n.data.matchAll(/\\S+/g)].filter(m => { r.setStart(n, m.index);"
                               " r.setEnd(n, m.index + m[0].length); return r.getClientRects().length > 1; }).length; })()")
        self.assertEqual(cut, 0)

    def test_the_title_pages_buttons_keep_their_words_on_a_tablet(self):
        self.show("<div class=toolbar><h1>A</h1><div class=tb><form class=tba><button class=small>"
                  "Rescan files</button></form><a class='btn small' href='/'>Why no upgrade?</a></div></div>"
                  "<section class=hero>A</section>", 768)
        self.assertNotIn("0px", self.ch.evaluate("[...document.querySelectorAll('.tb :is(a,button)')]"
                                                 ".map(e => getComputedStyle(e).fontSize)"))

    def test_a_files_group_lines_up_with_the_other_values_on_a_phone(self):
        self.show("<section>" + S.cardify("<table class=tfiles><tr><th>file</th><th>codec</th><th>group</th></tr><tr><td>"
                  "A.mkv</td><td>x265</td><td class=tgrp>AAA</td></tr></table>") + "</section>", 390)
        xs = self.ch.evaluate("[...document.querySelectorAll('td .v')].slice(-2).map(e => { const r = document.createRange();"
                              " r.selectNodeContents(e); return Math.round(r.getBoundingClientRect().left); })")
        self.assertEqual(len(set(xs)), 1)

    def test_a_name_moves_to_the_next_line_whole(self):
        h = S.lib_names_html("<section style='width:230px;box-sizing:border-box'><p>Some words first homelab-radarr-kids</p>"
                             "</section>", LIBS)
        js = ("(() => { const n = document.querySelector('.libn'), r = document.createRange(); r.selectNodeContents(n);"
              " return new Set([...r.getClientRects()].map(b => b.top)).size; })()")
        self.show(h, 390)
        self.assertEqual(self.ch.evaluate(js), 1)
        self.show(h.replace("230px", "110px"), 390)                    # wider than its place: it wraps, no sideways scroll
        self.assertGreater(self.ch.evaluate(js), 1)
        self.assertLessEqual(self.ch.evaluate("document.documentElement.scrollWidth"), 390)


if __name__ == "__main__":
    unittest.main()
