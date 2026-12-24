"""1.1.2, the live review of 2026-12-21 (findings-ranks.json), what the first Ladder pass left open: Ranks draws the
Ladder's "Upgrades stop at" line from the Ladder's own lines (ranks-9); score thresholds are staged in one place, the
Ladder, and Profiles only reads them (ranks-15); the Ladder's Move a release group lists only the ranks this library's
Ladder has (ranks-2); a group chip's What if shows the likely moves at once, as GET links (ranks-12). No new write, no
new route. Offline: the test config (made-up names).
Run: python3 -m unittest tests.test_r3_ranks_followup -v"""
import json
import os
import re
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)
sys.path.insert(0, ROOT)
import _testenv  # noqa: E402,F401  each test starts clean (tests/_testenv.py)
import service as S  # noqa: E402
import test_changes as CH  # noqa: E402
from ladder_facts import Ladder, lacks, read  # noqa: E402

HTML = {"Accept": "text/html"}


def set_live(svc, inst, **keys):
    with open(svc.config_path) as fh:
        cfg = json.load(fh)
    cfg["instances"][inst].update(keys)
    with open(svc.config_path, "w") as fh:
        json.dump(cfg, fh)
    svc.reload_if_changed()


class MoveRanks(CH.Base):
    """ranks-2"""

    def test_only_this_ladders_ranks(self):
        every = S.rank_order(self.svc.whatif_tiers())
        self.assertIn("megusta", every)                       # another library's rank (sonarr's)
        v = S.ladder_view(self.svc, "radarr")
        m = S.ladder_move_view(self.svc, {}, "radarr", v["rows"])
        keys = {r["key"] for r in v["rows"] if r["kind"] in ("rank", "x264")}
        self.assertNotIn("megusta", m["tiers"])
        self.assertTrue(set(m["tiers"]) - {"lq", "none"} <= keys)
        self.assertEqual(m["tiers"][-2:], ["lq", "none"])       # LQ, blocked and no rank: rows on this Ladder too
        f = read(S._ladder_move(dict(v, move=m))).all(id="lmove")[0].form("/changes/move")
        self.assertEqual(set(f.offers("tier")) - {S.arrtool.RANK_SHIPPED, ""}, set(m["tiers"]))       # one list: this Ladder's ranks
        # sonarr's Ladder has it
        vs = S.ladder_view(self.svc, "sonarr")
        self.assertIn("megusta", S.ladder_move_view(self.svc, {}, "sonarr", vs["rows"])["tiers"])

    def test_a_link_naming_another_ladders_rank_keeps_it(self):
        v = S.ladder_view(self.svc, "radarr")
        m = S.ladder_move_view(self.svc, {"group": "Foo", "tier": "megusta"}, "radarr", v["rows"])
        self.assertEqual(m["tier"], "megusta")
        self.assertIn("megusta", m["tiers"])

    def test_unit(self):
        rows = [{"kind": "rank", "key": "a"}, {"kind": "rank", "key": "b", "gone": True}, {"kind": "x264", "key": "t1"},
                {"kind": "lq", "key": None, "lq": "soft"}, {"kind": "none", "key": None}]
        self.assertEqual(S.ladder_move_ranks(["a", "b", "t1", "c", "lq", "none"], rows), ["a", "t1", "none"])
        self.assertEqual(S.ladder_move_ranks(["a", "lq"], None), ["a", "lq"])


class Thresholds(CH.Base):
    """ranks-15"""

    def test_profiles_reads_and_links_to_the_ladder(self):
        set_live(self.svc, "radarr", thresholds={"cutoffFormatScore": 4000})
        h = S.render_profiles(dict(self.svc.profiles_page(), lib="radarr"))
        blk = h.split("id='lib-radarr-th'")[1].split("Change them on the Ladder →</a>")[0] + "Change them on the Ladder →</a>"
        self.assertIn(">4,000<", blk)                           # now, config and staged still shown
        self.assertIn(">Upgrade until score<", blk)
        self.assertNotIn("<form", blk)
        self.assertNotIn("name=until_score", blk)
        self.assertIn("href='/ladder?lib=radarr&amp;th=1#lband'>Change them on the Ladder →</a>", blk)

    def test_ladder_form_is_the_one_place(self):
        v = S.ladder_view(self.svc, "radarr")
        self.assertFalse(v["th_set"])
        def form(v):
            return Ladder(S._ladder_band(v)).section("lband").form("/changes/profile", section="thresholds")
        self.assertEqual(form(v).ticks, {})                     # no "back to the defaults" while it has them
        self.assertFalse(Ladder(S._ladder_band(v)).shown("lband"))
        self.assertTrue(Ladder(S._ladder_band(dict(v, th_open=True))).shown("lband"))
        set_live(self.svc, "radarr", thresholds={"cutoffFormatScore": 4000})
        v = S.ladder_view(self.svc, "radarr")
        self.assertTrue(v["th_set"])
        self.assertEqual(form(v).ticks, {"remove": {"1": False}})
        self.assertIn("name=remove value=1", S.threshold_quick_form("radarr", True))
        self.assertNotIn("name=remove", S.threshold_quick_form("radarr"))

    def test_preferences_points_at_the_form(self):
        self.assertEqual(S.threshold_ladder_href("sonarr"), "/ladder?lib=sonarr&th=1#lband")


class Pages(CH.Base):
    def setUp(self):
        super().setUp()
        self.srv = S.make_server(self.svc, 0, "127.0.0.1")
        self.port = self.srv.server_address[1]
        _testenv.serve(self.srv)

    def tearDown(self):
        self.srv.shutdown()
        self.srv.server_close()
        super().tearDown()

    req = CH.Pages.req
    origin = CH.Pages.origin

    def get(self, path):
        code, body, _ = self.req("GET", path)
        self.assertEqual(code, 200, path)
        return body.decode()

    def test_ranks_draws_the_ladders_cut_line(self):
        """ranks-9: the same lines as the Ladder, each above the first rank scoring under it"""
        lines = S.ladder_cut_lines(self.svc, "radarr")
        self.assertTrue(lines)
        h = self.get("/tiers?lib=radarr")
        lad = self.get("/ladder?lib=radarr")
        def cuts(page):
            return [(int(n.get("data-cut")), n.get("data-profiles")) for n in read(page).all(data_cut=True)]
        self.assertEqual(cuts(h), cuts(lad))
        self.assertEqual([at for at, _ in cuts(h)], [c["at"] for c in lines])
        L = Ladder(lad)
        self.assertEqual([(L.row(k).score, k in L.lines[0].above) for k in ("qxr", "taoe")], [(3700, True), (3200, False)])
        # above the first rank under it: qxr is 3,700 (at the line), taoe 3,200 (under it)
        tbl = h.split("<section class='ladder fold'>")[1]
        cut = tbl.index("data-cut=3700")
        self.assertLess(tbl.index("x265 QxR"), cut)
        self.assertLess(cut, tbl.index("x265 Tier 5"))
        self.assertIn("Upgrades stop at <b>3,700</b>", tbl)
        # a filter hides ranks: no line
        self.assertNotIn("class='lcut", self.get("/tiers?lib=radarr&q=MeGusta"))

    def test_css_is_the_ladders(self):
        with open(os.path.join(ROOT, "ui", "css", "72-ladder-review.css"), encoding="utf-8") as fh:
            c = fh.read()
        self.assertIn("section.ladder table tr.lcut>td{padding:.1em .45em;border-bottom:0;border-top:2px dashed "
                      "var(--amber)", c)

    def test_ladder_threshold_press_lands_on_the_open_form(self):
        code, _, r = self.req("POST", "/changes/profile",
                              {"section": "thresholds", "instance": "radarr", "until_score": "4200", "back": "ladder"},
                              dict(self.origin, **HTML))
        self.assertEqual(code, 303)
        loc = r.getheader("Location")
        self.assertTrue(loc.startswith("/ladder?lib=radarr&th=1"), loc)
        self.assertTrue(loc.endswith("#lband"), loc)
        L = Ladder(self.get(loc.split("#")[0]))
        self.assertTrue(L.shown("lband"))
        self.assertEqual((lacks(L.said[0], "4200"), [p["until"] for p in L.profiles.values() if p["staged"]][:1]), ([], [4200]))

    def test_whatif_chip_shows_the_moves_at_once(self):
        """ranks-12: GET links, the group's rank now, and the Ladder's move form filled in; nothing posts"""
        h = self.get("/what-if?group=QxR&lib=radarr")
        self.assertIn("QxR is now in: <b>x265 QxR</b>", h)
        self.assertIn("href='/what-if?group=QxR&amp;tier=sartre&amp;lib=radarr'>one rank up: x265 Sartre →</a>", h)
        self.assertIn("href='/what-if?group=QxR&amp;tier=taoe&amp;lib=radarr'>one rank down: x265 Tier 5 →</a>", h)
        self.assertIn("tier=lq&amp;lib=radarr'>block it:", h)
        self.assertIn("href='/ladder?lib=radarr&amp;group=QxR#lmove'>Stage a move on the Ladder →</a>", h)
        main = h.split("<p class=wichoice>")[1].split("</p>")[0]
        self.assertNotIn("<form", main)
        # each link answers at once
        self.assertEqual(self.req("GET", "/what-if?group=QxR&tier=taoe&lib=radarr")[0], 200)


if __name__ == "__main__":
    unittest.main()
