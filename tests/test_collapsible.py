"""long sections and tables fold on the page: <details> headings and a "Show N more" tick box, no JS"""
import os
import re
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.dirname(HERE))
import _testenv  # noqa: E402,F401  each test starts clean (tests/_testenv.py)
from _scripts import assert_scripts_ok  # noqa: E402  the page script contract (1.1.0)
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
        assert_scripts_ok(self, out)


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
        # 1.0.8 A25: a closed library fold says its figures in its heading
        self.assertIn("<section class='fold' id='u-binhex-radarr'><details><summary><h2>binhex-radarr <span class=mut>"
                      "3 imports · 1 upgrade</span></h2>", out)
        self.assertIn("<section class='fold' id='u-binhex-sonarr'>", out)
        # 1.1.2 (F4-01): the list is To fix's; Upgrades shows its first few rows and the way to the rest
        self.assertIn("<b>40</b> in the report", out)
        self.assertIn(f"All 40 on To fix →", out)
        self.assertEqual(out[out.index("id=needs"):].count("<tr id='r-u-"), S.UPGRADE_NEEDS_ROWS)

    def test_a_long_chain_stays_on_to_fix(self):
        # 1.1.2 (F4-01): a row on Upgrades is one line: the chain of imports is on To fix's row, not here
        out = S.render_upgrades(self.rep(1, chain=6))
        self.assertNotIn("earlier imports", out)
        self.assertIn("<span class=mut>Before</span>", out)


class LongTablesFold(unittest.TestCase):
    """Leaving Soon's past-grace list, the media servers' date fix runs and a title's history fold past 20 rows"""
    @staticmethod
    def past_grace(n):
        rep = {"at": "2026-12-08T02:45:00", "mode": "apply", "libraries": [
            {"instance": "radarr", "section": "Movies", "added": [], "removed": [], "in": [], "waiting": [],
             "failed": [], "skipped": {}, "past_grace": [
                 {"key": f"tmdb:{100 + i}", "id": i + 1, "title": f"T{i}", "status": "in", "deadline": 1,
                  "size": 4e9, "path": f"/movies/T{i} (2001)/T{i}.mkv", "reason": "not played", "ok": True,
                  "why": ""} for i in range(n)]}]}
        d = {"now": "2026-12-08T09:00:00", "enabled": True, "last_run": S.clean_ls_report(rep),
             "delete": {"enabled": True, "max_per_batch": 10}, "auth": True}
        return S.render_ls_past_grace(d, {"radarr": {"app": "radarr", "mode": "tiered"}})

    def test_past_grace_folds_and_keeps_every_tick_box(self):
        h = self.past_grace(40)
        self.assertEqual(h.count("class=foldt"), 1)
        self.assertEqual(h.count("form=lsdel name=sel"), 40)                 # folded rows still post
        self.assertIn("<div class=path>/<wbr>movies/<wbr>T0 (2001)/<wbr>T0.<wbr>mkv</div>", h)
        self.assertNotIn("class=foldt", self.past_grace(10))

    def test_a_folded_table_keeps_its_column_widths(self):
        cols = "<colgroup class=mmcols><col class=mm-file><col class=mm-grp></colgroup>"
        rows = "<tr><td>a</td><td>b</td></tr>"
        t = f"<table>{cols}<tr><th>file</th><th>group</th></tr>{rows * 200}</table>"
        h = S.auto_fold(f"<div>{t}</div>")
        self.assertIn(f"class=moret><table>{cols}<tbody><tr><th>file</th>", h)
        self.assertEqual(h.count("<colgroup"), 1)
        self.assertEqual(h.count("<td>a</td>"), 200)
        short = S.fold_rows("k", cols + "<tr><th>file</th></tr>", [rows])
        self.assertTrue(short.startswith("<table>" + cols + "<tr><th>"), short)

    @staticmethod
    def date_rows(n):
        return [{"title": f"T{i}", "instance": "radarr", "section": "Movies", "upgraded": 1, "old": 1, "new": 1,
                 "source": "snapshot", "result": "put back"} for i in range(n)]

    def test_plex_date_fix_folds(self):
        for n, folded in ((40, True), (10, False)):
            d = {"configured": True, "jobs": {}, "last_run": {"at": "2026-12-08T09:00:00", "mode": "apply", "days": 2,
                                                              "rows": self.date_rows(n)}}
            self.assertEqual("class=foldt" in S.render_plex(d, None), folded, n)

    def test_jellyfin_date_fix_folds(self):
        for n, folded in ((40, True), (10, False)):
            d = {"configured": True, "server": "jellyfin", "label": "Jellyfin", "jobs": {},
                 "last_run": {"at": "2026-12-08T09:00:00", "mode": "apply", "days": 2, "rows": self.date_rows(n)}}
            self.assertEqual("class=foldt" in S.render_media(d), folded, n)

    def test_title_history_folds(self):
        for n, folded in ((40, True), (10, False)):
            hist = [{"date": "2026-12-01T10:00:00Z", "event": "grabbed", "release": f"T.2001.1080p.x265-G{i}",
                     "quality": "Bluray-1080p", "score": 100} for i in range(n)]
            res = {"instance": "radarr", "id": 5, "app": "radarr", "title": "T", "files": [], "history": hist}
            h = S.render_title(res, {}, [], {"radarr": {"app": "radarr"}}, {})
            self.assertEqual("class=foldt" in h, folded, n)
            self.assertEqual(h.count("aria-label='Explain T.2001"), n)            # every row is still there


if __name__ == "__main__":
    unittest.main()
