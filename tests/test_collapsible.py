"""long sections and tables fold on the page: <details> headings and a "Show N more" tick box, no JS"""
import os
import re
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.dirname(HERE))
import _testenv  # noqa: E402,F401  each test starts clean (tests/_testenv.py)
import service as S  # noqa: E402

HEAD = "<tr><th>title</th><th>library</th></tr>"


def rows(n, rid=None):
    return [f"<tr{f' id={rid}' if rid and i == n - 1 else ''}><td>t{i}</td><td>lib</td></tr>" for i in range(n)]


class FoldSection(unittest.TestCase):
    def test_heading_is_the_summary(self):
        out = S.fold_section("u-radarr", S._e("<radarr>"), "<p>body</p>", count=1634)
        self.assertEqual(out, "<section class='fold' id='u-radarr'><details open><summary><h2>&lt;radarr&gt; "
                              "<span class=mut>(1,634)</span></h2></summary><p>body</p></details></section>")

    def test_closed_and_classes(self):
        out = S.fold_section("x'><script>", "T", "b", open_=False, cls="warn")
        self.assertIn("<details><summary>", out)                       # starts closed
        self.assertIn("class='fold warn'", out)
        self.assertNotIn("<script>", out)                               # the id is escaped
        self.assertNotIn("(", S.fold_section("", "T", "b"))             # no count, no id: none shown
        self.assertNotIn(" id=", S.fold_section("", "T", "b"))


class FoldRows(unittest.TestCase):
    def test_short_table_is_left_whole(self):
        out = S.fold_rows("k", HEAD, rows(S.FOLD_ROWS + 5))
        self.assertTrue(out.startswith("<table>"))
        self.assertNotIn("moret", out)

    def test_long_table_shows_the_first_n(self):
        out = S.fold_rows("k", HEAD, rows(60))
        first, rest = out.split("<tbody class=more>")
        self.assertEqual(first.count("<tr>") - 1, S.FOLD_ROWS)          # header + 20
        self.assertEqual(rest.count("<tr>"), 40)
        self.assertIn("<span class=mo>Show 40 more</span>", out)
        self.assertIn("<span class=le>Show fewer</span>", out)
        fid = re.search(r"<input type=checkbox id=(mo-[0-9a-f]{10}) class=moret>", out).group(1)
        self.assertIn(f"<label for={fid} class=morel>", out)
        self.assertNotEqual(fid, re.search(r"id=(mo-\w+)", S.fold_rows("other", HEAD, rows(60))).group(1))

    def test_a_folded_row_a_back_link_points_at_shows_the_table(self):
        # the server never sees #fragment: CSS opens the fold when a row in it is the :target
        out = S.fold_rows("k", HEAD, rows(60, rid="r-x-1"))
        self.assertIn("<tr id=r-x-1>", out.split("<tbody class=more>")[1])
        self.assertIn("div.foldt:not(:has(>input.moret:checked)):not(:has(tr:target)) tbody.more{display:none}", S.CSS)
        self.assertIn("div.foldt:not(:has(tr:target))>label.morel{display:inline-block", S.CSS)
        self.assertIn("div.foldt>label.morel{display:none}", S.CSS)     # no :has: every row shows, no button


class AutoFold(unittest.TestCase):
    def table(self, n, head=HEAD, extra=""):
        return f"<table>{extra}{head}{''.join(rows(n))}</table>"

    def test_long_tables_fold_short_ones_stay(self):
        out = S.auto_fold("<section>" + self.table(60) + "</section><section>" + self.table(25) + "</section>")
        self.assertEqual(out.count("class=moret"), 1)
        self.assertIn("Show 40 more", out)

    def test_left_alone(self):
        for body in (self.table(60, head=""),                                         # no header row
                     self.table(60, extra="<!--nofold-->"),                            # the renderer's choice
                     self.table(60) + "<div class=pager role=navigation>",            # paged already
                     "<section class='dlg dlg-bad'>" + self.table(60) + "</section>",      # a confirm page
                     self.table(60, extra="<tr><th>x</th></tr><tr><td><select></select></td></tr>"),
                     S.fold_rows("k", HEAD, rows(60))):                                # folded already
            self.assertEqual(S.auto_fold(body), body)

    def test_a_section_with_a_long_table_gets_a_folding_heading(self):
        body = ("<section id=sweep class=warn><h2>Head <span class=mut>(3)</span></h2><p>x</p>" + self.table(15) +
                "</section><section><h2>Short</h2>" + self.table(5) + "</section>"
                "<section class=empty><h2>Empty</h2>" + self.table(40) + "</section>")
        out = S.auto_fold(body)
        self.assertIn("<section class='fold warn' id=sweep><details open><summary><h2>Head <span class=mut>(3)</span>"
                      "</h2></summary><p>x</p><table>", out)
        self.assertIn("<section><h2>Short</h2>", out)                     # short: as it was
        self.assertIn("<section class=empty><h2>Empty</h2>", out)         # an empty state never folds
        self.assertEqual(out.count("<details open>"), 1)

    def test_page_folds_and_cardifies_and_has_no_script(self):
        out = S.page("Upgrades", "<section>" + self.table(60) + "</section>")
        self.assertIn("<table class=cards>", out)
        self.assertIn("<tbody class=more>", out)
        self.assertNotIn("<script", out.lower())


class Upgrades(unittest.TestCase):
    def rep(self, flagged, chain=2):
        ch = [{"date": f"2026-12-0{i + 1}", "tier": "LQ", "score": -9930, "release": f"R{i}", "change": "up"}
              for i in range(chain)]
        return {"at": "2026-12-09T00:00:00", "days": 30, "instances": {
            "binhex-radarr": {"app": "radarr", "imports": 3, "counts": {"up": 1},
                              "flagged": [{"title": f"T{i}", "flags": ["score went down"], "item": i + 1, "chain": ch}
                                          for i in range(flagged)]},
            "binhex-sonarr": {"app": "sonarr", "imports": 0, "counts": {}}}}

    def test_each_library_folds_and_the_looping_list_too(self):
        out = S.render_upgrades(self.rep(40))
        self.assertIn("<section class='fold' id='u-binhex-radarr'><details><summary><h2>binhex-radarr</h2>", out)
        self.assertIn("<section class='fold' id='u-binhex-sonarr'>", out)
        self.assertIn("Looping titles <span class=mut>(40)</span>", out)
        self.assertIn("Show 20 more", out)

    def test_a_long_chain_shows_three_imports(self):
        out = S.render_upgrades(self.rep(1, chain=6))
        self.assertIn("<summary>3 earlier imports</summary>", out)
        self.assertNotIn("earlier imports", S.render_upgrades(self.rep(1, chain=3)))


if __name__ == "__main__":
    unittest.main()
