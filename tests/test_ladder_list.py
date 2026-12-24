"""The Ladder as a quiet list (1.1.5): one fold a row, the tools on their tabs, the line where upgrades stop and its Move
line, the staged bar with one entry for each press, and the old addresses. Offline, made-up names.
Run: python3 -m unittest tests.test_ladder_list -v"""
import os
import re
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.dirname(HERE))
import _testenv  # noqa: E402,F401  each test starts clean (tests/_testenv.py)
import service as S  # noqa: E402
import test_ladder_facts as LF  # noqa: E402

LIBS = LF.LIBS
CONTROLS = ("a", "button", "select", "summary", "textarea")
TABS = {"ladder": ("lband", "lgroup", "staged", "files"), "groups": ("lmove", "staged"),
        "own": ("own", "staged")}


def closed(n, top):
    """whether a shut fold of `top` hides it (a fold's own summary shows)"""
    under = n
    for x in n.over():
        if x is top:
            break
        if x.tag == "details" and "open" not in x and under.tag != "summary":
            return True
        under = x
    return False


def drawn(L):
    """the ladder's drawn rows: an element of the table's body that holds a rank, a label or a format"""
    return [n for n in L.tables[0].all("tr") if "data-score" in n]


class List(LF.Served):
    def test_one_fold_a_row_and_one_control_at_rest(self):
        for lib in LIBS:
            L = self.ladder("/ladder?lib=" + lib)
            for n in drawn(L):
                rows = n.all("details", class_="lfold")
                rest = [x for x in n.walk() if (x.tag in CONTROLS or x.tag == "input" and x.get("type") != "hidden")
                        and not closed(x, n)]
                name = n.get("data-name")
                self.assertLessEqual(len(rest), 1, (lib, name))
                self.assertEqual(len(rows), 0 if n.get("data-kind") == "lq" or "data-lq" in n else 1, (lib, name))
                for d in rows:
                    self.assertEqual("open" in d, False, name)

    def test_ranks_of_one_level_are_one_row(self):
        for lib in LIBS:
            L = self.ladder("/ladder?lib=" + lib)
            levels = {}
            for r in L.rows:
                if r.level:
                    levels.setdefault(r.level, []).append(r)
            self.assertTrue([v for v in levels.values() if len(v) > 1], lib)
            for rs in levels.values():
                trs = {id(next(x for x in [r.node, *r.node.over()] if x.tag == "tr")) for r in rs}
                self.assertEqual(len(trs), 1, [r.name for r in rs])
                if len(rs) > 1:
                    # the whole level moves through the group move's preview, which reads only (a GET)
                    tr = next(x for x in rs[0].node.over() if x.tag == "tr")
                    want = "&".join("k=" + r.key for r in rs)
                    self.assertTrue([h for h in (a.href for a in tr.links) if want in h], (lib, want))

    def test_a_press_opens_its_rows_fold(self):
        for lib in LIBS:
            L = self.ladder(f"/ladder?lib={lib}&row=qxr")
            self.assertEqual([r.key for r in L.rows if any("open" in d for d in r.node.all("details", class_="lfold"))],
                             ["qxr"])
            shared = next(r for r in L.rows if r.level and r.level != r.key)
            L = self.ladder(f"/ladder?lib={lib}&row={shared.key}")
            self.assertTrue(all("open" in x for x in L.row(shared.key).node.over() if x.tag == "details"))

    def test_the_zones(self):
        """Kept over the line, Replaced under it, the last resorts and what is never grabbed after them"""
        for lib in LIBS:
            L = self.ladder("/ladder?lib=" + lib)
            main = next(x for x in L.lines if x.node.get("data-line") == "main")
            zone, got = None, {}
            for n in L.tables[0].walk():
                if "data-zone" in n:
                    zone = n.get("data-zone")
                elif "data-kind" in n:
                    got[n.get("data-key")] = zone
            for r in L.rows:
                if r.kind != "lq":
                    want = ("keep",) if r.score >= main.at else ("up", "last") if r.score >= 0 else ("last", "never")
                    self.assertIn(got[r.key], want, r.key)

    def test_the_fold_says_which_step_crosses_the_line(self):
        for lib in LIBS:
            L = self.ladder("/ladder?lib=" + lib)
            main = next(x for x in L.lines if x.node.get("data-line") == "main")
            low = [r for r in L.rows if r.kind == "rank" and r.score >= main.at][-1]
            self.assertIn("Down one puts it under the line", low.text)
            self.assertNotIn("Down one puts it under the line", [r for r in L.rows if r.kind == "rank"][0].text)
            self.press(low.move("down"))
            after = self.ladder("/ladder?lib=" + lib).row(low.key)
            self.assertLess(after.score, main.at)
            self.svc.discard()


class Tabs(LF.Served):
    def test_each_tab_holds_its_tools(self):
        for lib in LIBS:
            for tab, tools in TABS.items():
                L = self.ladder(f"/ladder?lib={lib}&tab={tab}")
                for t in tools:
                    self.assertTrue(L.shown(t) or L.section(t), (tab, t))
                self.assertEqual(bool(L.tables), tab == "ladder")
                on = [a.href for a in L.links if a.current and "tab=" in a.href or a.current and "/ladder?" in a.href]
                self.assertTrue(on, tab)

    def test_the_old_addresses(self):
        """an address from before the tabs opens the tab its tool is on now, or has a link there"""
        for lib in LIBS:
            for q, tab in (("at=move", "groups"), ("groups=1", "groups"), ("open=Mine", "own"), ("th=1", "ladder"),
                           ("", "ladder"), ("tab=nonsense", "ladder")):
                L = self.ladder(f"/ladder?lib={lib}&{q}")
                for t in TABS[tab]:
                    L.section(t)
            L = self.ladder(f"/ladder?lib={lib}")
            self.assertTrue(self.ladder(f"/ladder?lib={lib}&th=1").shown("lband"))
            for old in ("lmove", "suggested-ranks", "ranks-in-use", "own", "ladd", "lpreset"):
                to = L.section(old).links[0].href
                self.assertEqual(to.split("#")[1], old)
                self.assertFalse(self.ladder(to).tables, old)                  # the other tab, not this one again


class Bar(LF.Served):
    def test_one_entry_a_press(self):
        """a move in every library is one entry with one Unstage, which takes all of it back"""
        L = self.ladder("/ladder?lib=radarr")
        L = self.press(L.row("qxr").move("down"))
        self.assertEqual([x[0] for x in L.staged_list], ["radarr"])
        self.svc.discard()
        at = L.row("qxr").move("place").offers()[0]
        L = self.ladder(f"/ladder?lib=radarr&k=qxr&to={at}&every=1")
        L = self.press(L.section("lprev").forms[0])
        touched = {e["instance"] for e in self.svc.pending_edits()}
        self.assertGreaterEqual(touched, set(LIBS))
        self.assertEqual(len(L.staged_list), 1, [x[1] for x in L.staged_list])
        self.assertEqual(L.staged_list[0][0], "")
        self.press(L.staged_list[0][2])
        self.assertEqual(self.svc.pending_edits(), [])

    def test_two_presses_are_two_entries(self):
        L = self.press(self.ladder("/ladder?lib=radarr").row("qxr").move("down"))
        L = self.press(self.ladder("/ladder?lib=sonarr").row("qxr").move("down"))
        self.assertEqual(sorted(x[0] for x in L.staged_list), sorted(LIBS))
        L = self.press(next(f for who, _, f in L.staged_list if who == "sonarr"))
        self.assertEqual([x[0] for x in L.staged_list], ["radarr"])

    def test_nothing_staged(self):
        L = self.ladder("/ladder?lib=radarr")
        self.assertEqual(L.staged_list, [])
        self.assertEqual(L.section("staged").forms, [])


class MoveLine(LF.Served):
    def line_form(self, L):
        main = [x for x in L.lines if x.node.get("data-line") == "main"]
        self.assertEqual(len(main), 1)
        return main[0], main[0].node.forms[0]

    def test_it_posts_what_the_profile_form_posts(self):
        for lib in LIBS:
            L = self.ladder("/ladder?lib=" + lib)
            _, f = self.line_form(L)
            band = L.section("lband").form("/changes/profile")
            self.assertEqual((f.action, f.method, f.inplace), (band.action, band.method, band.inplace))
            self.assertEqual(f.sends(until_score="1"), band.sends(until_score="1"))

    def test_every_stop_it_offers_stages_and_moves_the_line(self):
        for lib in LIBS:
            for stop in self.line_form(self.ladder("/ladder?lib=" + lib))[1].offers("until_score"):
                L = self.press(self.line_form(self.ladder("/ladder?lib=" + lib))[1], until_score=stop)
                self.assertEqual(self.line_form(L)[0].at, int(stop), (lib, stop))
                self.assertEqual(len(L.staged_list), 1)
                self.svc.discard()

    def test_the_stop_it_has_is_not_offered(self):
        for lib in LIBS:
            x, f = self.line_form(self.ladder("/ladder?lib=" + lib))
            self.assertNotIn(str(x.at), f.offers("until_score"))


class Escaped(LF.Served):
    def test_a_name_of_the_owners_is_text(self):
        """your rank's name and its groups in the row, the fold and the staged bar"""
        c = self.live_cfg()
        c["instances"]["radarr"]["custom_tiers"] = [
            {"name": "A <b>&'\"", "groups": ["AAAx"], "codec": "x265", "score": 2600}]
        self.write(c)
        for tab in TABS:
            _, body, _ = self.req("GET", "/ladder?lib=radarr&tab=" + tab)
            self.assertNotIn(b"A <b>", body, tab)

    def test_no_inline_script_or_style(self):
        _, body, _ = self.req("GET", "/ladder?lib=radarr")
        main = body.decode().split("<main", 1)[1].split("</main>")[0]
        self.assertEqual(re.findall(r"<script|\son\w+=|<style", main), [])
        self.assertTrue(S.LADDER_TABS)


if __name__ == "__main__":
    unittest.main()
