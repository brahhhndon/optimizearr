"""Round-2 review, batch 4: tables, layout and phones. Offline; made-up titles only.
Run: python3 -m unittest discover -s tests -v"""
import os, re, sys, unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.dirname(HERE))
import _testenv  # noqa: E402,F401  each test starts clean (tests/_testenv.py)
import service as S  # noqa: E402

LIBS = {"radarr": {"app": "radarr", "mode": "tiered"}, "sonarr": {"app": "sonarr", "mode": "tiered"}}


def qrow(i, cat, **kw):
    return dict({"instance": "radarr", "downloadId": f"D{i}", "queue_id": i, "movieId": i, "title": f"Film {i}",
                 "release": f"Film.{i}.1080p.x265-GRP", "protocol": "torrent", "category": cat, "detail": "why"}, **kw)


class Authed(unittest.TestCase):
    def setUp(self):
        self._auth = S.PAGE_AUTH_FN
        S.PAGE_AUTH_FN = lambda: True

    def tearDown(self):
        S.PAGE_AUTH_FN = self._auth


class Queue(Authed):
    def rep(self, **kw):
        return dict({"at": "2026-12-09T03:00:00", "rows": [qrow(1, "needs_you"), qrow(3, "fake", act=True)],
                     "normal": [], "delayed": [], "grab_loops": []}, **kw)

    def test_every_table_shares_the_columns(self):
        # QW2, QW3: the action column has its own <col>; the delay and blocklisted tables use the same set
        self.assertIn("<col class=qc-act>", S.QUEUE_COLS)
        h = S.render_queue(self.rep(delayed=[qrow(4, "delay", status="delay")]), "report only", "cmd", libs=LIBS,
                           blocked={"at": "x", "instances": {"radarr": {"stalled_good_tier": [
                               {"title": "Film 5", "release": "Film.5.x265-GRP", "tier": 2, "item": 5, "id": 9}]}}})
        for sid in ("q-needs_you", "q-fake", "q-delayed", "q-blocklisted"):
            part = h.split(f"id='{sid}'", 1)[1].split("</table>", 1)[0]
            self.assertIn("<colgroup class=qcols>", part, sid)
        part = h.split("id='q-delayed'", 1)[1].split("</table>", 1)[0]
        self.assertEqual(len(re.findall(r"<th[ >]", part)), 5)            # five header cells, like the groups

    def test_report_only_tables_line_up_their_first_columns(self):
        h = S.render_queue(self.rep(qb_only=[{"name": "Quiet Pines", "category": "radarr"}]), "report only", "cmd",
                           libs=LIBS)
        # live review core-11: the name and a quiet "category radarr" line under it; 1.3.0: Now and Next beside it
        part = h.split("id='q-qb_only'", 1)[1]
        self.assertEqual(part.split("</table>", 1)[0].count("<th"), 3)
        self.assertIn("Quiet Pines<div class='mut qwhere'>category radarr</div>", part)

    def test_release_name_is_one_line_with_the_whole_name_on_hover(self):
        # QW8
        h = S.render_queue(self.rep(), "report only", "cmd", libs=LIBS)
        # it breaks only after a dot where it wraps, and the -GROUP stays whole
        self.assertIn("<div class='mut rel' title='Film.1.1080p.x265-GRP'>Film.<wbr>1.<wbr>1080p.<wbr>x265"
                      "<span class=nwg>-GRP</span></div>", h)
        self.assertIn("table:has(>colgroup.qcols) div.rel", S.CSS)
        self.assertIn("text-overflow:ellipsis", S.CSS.split("table:has(>colgroup.qcols) div.rel", 1)[1][:200])

    def test_a_row_has_at_most_two_buttons_and_more(self):
        # QW2, LY14: a torrent needing a decision has Import…, Remove… and Remove and blocklist… under More
        cell = S.queue_act_cell(qrow(1, "needs_you"), LIBS, None, "q-x")
        self.assertIn("Import…", cell)
        self.assertIn("class=rmenu", cell)
        before_menu = cell.split("class=rmenu", 1)[0]
        self.assertNotIn("Remove and blocklist…", before_menu)
        self.assertIn("Remove and blocklist…", cell.split("class=rmenu", 1)[1])
        # review 3 (B2): a Fake row's Remove and blocklist… goes under More too, beside Remove…
        two = S.queue_act_cell(qrow(3, "fake"), LIBS, None, "q-y")
        self.assertIn("class=rmenu", two)
        self.assertIn("Remove…", two.split("class=rmenu", 1)[0])
        self.assertNotIn("Remove and blocklist…", two.split("class=rmenu", 1)[0])
        self.assertIn("Remove and blocklist…", two.split("class=rmenu", 1)[1])

    def test_state_pills_wrap_and_mid_width_rows_are_a_grid(self):
        # QW1, LY2, LY3
        # a state pill stays on one line beside the phone; on a phone card it wraps
        self.assertIn("@media (max-width:47.5em){table:has(>colgroup.qcols) td .pill{white-space:normal", S.CSS)
        self.assertIn("@media (min-width:47.5625em) and (max-width:79.9375em){table:has(>colgroup.qcols){display:block}", S.CSS)
        self.assertIn("table:has(>colgroup.qcols) td.act.fx{grid-column:1/-1", S.CSS)


class Controls(unittest.TestCase):
    def test_fields_buttons_and_selects_line_up(self):
        # LY10, LY11, LY12
        self.assertIn("input,select,textarea{line-height:1.3}", S.CSS)
        self.assertIn("form.filters :is(button,a.btn){height:32px", S.CSS)
        self.assertIn("form.filters:has(label>select){align-items:flex-end}", S.CSS)

    def test_wanted_row_buttons_fit_side_by_side(self):
        # LY13, QW41
        self.assertIn("table:has(td.act.fx button .wt) td.act.fx", S.CSS)

    def test_small_spacing(self):
        # LY23, LY25, LY44, LY8
        for rule in ("form.bulk.stick{padding-left:12px;padding-right:12px}",
                     "details.icard>summary::before{margin-right:0}", "details.cmd{margin-bottom:10px}",
                     "section pre{max-width:100%;overflow-x:auto}"):
            self.assertIn(rule, S.CSS)

    def test_scroll_shadow_when_a_table_scrolls(self):
        # LY9: CSS only, the shadows scroll with the content
        self.assertIn("no-repeat local", S.CSS)
        self.assertIn("radial-gradient(farthest-side at 0 50%", S.CSS)


class Phone(unittest.TestCase):
    def phone(self):
        return "".join(re.findall(r"@media \(max-width:47.5em\)\{(.*?)\}\}", S.CSS, re.S))

    def test_tap_targets_and_fields(self):
        # PH-14, PH-17, PH-18, LY16
        p = self.phone()
        self.assertIn("{height:40px;font-size:14px;padding:0 14px}", p)
        self.assertIn("input,select,textarea{font-size:16px}", p)
        self.assertIn("label.rmb{height:40px", p)
        self.assertIn("input[type=checkbox],input[type=radio]{width:22px;height:22px}", S.CSS)

    def test_header_and_toolbar_take_less_room(self):
        # PH-19, PH-20: Find and the icons share a row; the toolbar's buttons sit beside the heading; About is ⓘ
        p = self.phone()
        self.assertIn("header.top form.find{flex:1 1 150px;min-width:0;order:1}", p)
        self.assertIn(".toolbar .tb{width:auto;margin-left:auto}", p)
        self.assertIn(".toolbar details.intro>summary{font-size:0", p)

    def test_to_fix_tick_box_sits_beside_the_title(self):
        # batch 5's leftover: no card line of its own, no "item" label under it
        p = self.phone()
        self.assertIn("table.cards tr:has(>td.pk){display:grid", p)
        self.assertIn("table.cards td.pk+td::before{display:none}", p)
        self.assertNotIn("float:left", S.CSS)


class Pages(unittest.TestCase):
    def test_profiles_library_chips_are_not_a_sidebar(self):
        # a <nav> takes the sidebar's fixed position: the chips were drawn over it
        lib = {"instance": "radarr", "app": "radarr", "live": {}, "config": {}}
        h = S.render_profiles({"libraries": [lib, dict(lib, instance="sonarr", app="sonarr")]})
        self.assertIn("<div class=chips role=navigation aria-label='Libraries'>", h)
        self.assertNotIn("<nav class=chips", h)

    def test_copies_fold_per_title_most_space_back_first(self):
        # LY38, LB34
        def f(lib, size, tmdb, title):
            return {"lib": lib, "app": "radarr", "tmdb": tmdb, "title": title, "year": 2001, "size": size,
                    "item": 1, "file": 1, "path": "/m/x.mkv", "score": 100, "points": "same", "res": "1920x1080"}
        files = [f("hd", 10e9, 1, "Big Pair"), f("uhd", 60e9, 1, "Big Pair"),       # 10 GB back
                 f("hd", 20e9, 2, "Even Pair"), f("uhd", 25e9, 2, "Even Pair")]     # 20 GB back
        g = [x for x in S.storage_copies(files) if x["id"] == 1][0]
        self.assertEqual(S.copies_reclaim(g), 10e9)
        h = S._storage_copies({"files": {"files": files, "at": "x"}, "libs": {}}, {})
        self.assertLess(h.index("Even Pair"), h.index("Big Pair"))                # most back first
        self.assertIn("<section class='fold copies'", h)
        self.assertIn("The hd copy: 10.0\xa0GB back", h)            # which copy, and what it frees

    def test_settings_libraries_and_keys_fit(self):
        # SW38, SW45, LY7, LY15
        self.assertIn("libs", S._CARD_TABLE_RX.pattern)
        self.assertIn("<table class='cards libs'>", S.cardify("<table class=libs><tr><th>Library</th><th>Mode</th></tr>"
                                                             "<tr><td>radarr</td><td>x</td></tr></table>"))
        self.assertIn("td.act .acts>form.keyform{display:contents}", S.CSS)

    def test_phone_cards_leave_out_secondary_cells(self):
        # LY43: Tasks' took, Space hogs' hours and GB/h; short numbers two to a line
        self.assertIn("table.cards td.m-hide", S.CSS)
        h = S.render_jobs({"audit": {"enabled": True, "duration": 12}}, None)
        self.assertIn("<td class='num m-hide took'>", h)
        self.assertIn("table.cards td.sc{display:inline-grid", S.CSS)

    def test_settings_matrix_has_phone_cards(self):
        # AM8
        def inst(v):
            return {"app": "radarr", "matrix": {"downloadPropersAndRepacks": v}}
        h = S.render_matrix({"instances": {"radarr": inst("prefer"), "radarr-b": inst("prefer"),
                                           "radarr-c": inst("off")}})
        self.assertIn("<div class=mxphone>", h)
        phone = h.split("<div class=mxphone>", 1)[1]
        self.assertEqual(phone.count("<div class=mxcard>"), 3)
        self.assertIn("All other settings match.", phone)
        self.assertIn("section#matrix div:has(>table.matrix),section#matrix details.hmore,section#matrix p.mxwide"
                      "{display:none}section#matrix div.mxphone{display:block}", S.CSS)

    def test_mid_width_fits(self):
        # Copies, To fix's area links, Libraries' address field, Keys' action column between 761 and 1099 px
        self.assertIn("table.sbs{width:100%;table-layout:fixed}", S.CSS)
        self.assertIn("p.btnrow,div.btnrow{display:flex", S.CSS)                         # LY18
        self.assertIn("ul.arealinks{grid-auto-columns:minmax(0,1fr)}", S.CSS)
        self.assertIn("ul.arealinks>li,ul.arealinks a{white-space:normal}", S.CSS)   # a long area name wraps at 1100
        self.assertIn("table.libs input[name^=url_]{width:100%", S.CSS)
        self.assertIn("@media (min-width:68.75em){table:has(form.keyform) td.act{min-width:440px}}", S.CSS)

    def test_help_has_a_letter_index(self):
        # LY40
        h = S.help_index()
        self.assertIn("role=navigation", h)
        first = S.glossary_az()[0][0]                                   # listed A–Z
        # C27 (1.0.8): a chip per letter goes to that letter's heading
        self.assertIn(f"href='#g-{first[0].lower()}'", h)
        self.assertIn(f"<h3 class=glet id='g-{first[0].lower()}'>", S.render_help())
        self.assertIn(h, S.render_help())


if __name__ == "__main__":
    unittest.main()
