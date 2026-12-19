"""1.1.0 screenshot review, round 5 (review5-fix-1: B1-B8 of the combined list). Queue's Download column and release
names that break only between their parts; To fix's What to do boxes one look and 4K HDR's Set all N in its group's
box; the wide-screen pill strip's fade; phone links inside a sentence; Organize's phone legacy row and its pills; the
smaller items (a To fix section's double rule, Changes' short counts, Storage's Quality line, Help's names, the phone
Menu, Templates' one-format group, the Leaving Soon README shot); and the
Mis-scored fold open in the demo. The CSS is in ui/css/33-review5-layout.css: the rules are checked here, the look in
a browser."""
import os, re, sys, unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
sys.path.insert(0, HERE)
import _testenv  # noqa: E402,F401  each test starts clean (tests/_testenv.py)
import service as S  # noqa: E402
import test_p6_reslabel_all as P6  # noqa: E402

ROOT = os.path.dirname(HERE)
CSS = _testenv.read(os.path.join(ROOT, "ui", "css", "33-review5-layout.css"))
PHONE4 = _testenv.read(os.path.join(ROOT, "ui", "css", "31-review4-phone.css"))
MAKE = _testenv.read(os.path.join(ROOT, "docs", "screenshots", "make.py"))


class Served(unittest.TestCase):
    def test_the_file_is_served(self):
        self.assertIn("33-review5-layout.css", S.css_files())
        self.assertIn(CSS.splitlines()[-1], S.CSS)


class ReleaseNames(unittest.TestCase):
    """B1: a release name breaks after a dot between its parts, never inside a codec or channel token"""

    def test_codec_and_channel_tokens_stay_whole(self):
        h = S.wrap_name("Slow.Horses.S04.1080p.ATVP.WEB-DL.DDP5.1.H.264-FLUX")
        self.assertIn("DDP5.1.<wbr>H.264<span class=nwg>-FLUX</span>", h)
        self.assertNotIn("H.<wbr>", h)
        self.assertNotIn("5.<wbr>1", h)
        for tok in ("H.265", "h.264", "AAC2.0", "DDP7.1", "TrueHD.7.1"):
            h = S.wrap_name(f"Film.2016.{tok}.BluRay-GRP")
            self.assertIn(tok.replace("TrueHD.", "TrueHD.<wbr>") + ".<wbr>BluRay", h, tok)

    def test_other_dots_still_break(self):
        h = S.wrap_name("Film.1.1080p.x265-GRP")
        self.assertIn("Film.<wbr>1.<wbr>1080p.<wbr>", h)            # a title's "1" and the year/resolution parts
        self.assertIn("Show.<wbr>S04.<wbr>1080p", S.wrap_name("Show.S04.1080p.x265-GRP"))
        self.assertIn("Old.<wbr>1979.<wbr>Cut", S.wrap_name("Old.1979.Cut.x264-GRP"))
        self.assertEqual(S.wrap_name("<b>.H.264"), "&lt;b&gt;.<wbr>H.264")

    def test_queue_download_column_at_1400(self):
        self.assertIn("@media (min-width:1400px){col.qc-dl{width:20%}}", CSS)
        self.assertNotIn("qc-st", CSS)                         # State keeps its 13em (part 30)


class WhatToDo(unittest.TestCase):
    """B2: every group's What to do in a To fix section is the tinted box"""

    def test_every_band_is_the_box(self):
        self.assertIn("table.fixt tr.grp div.bgrp{padding:8px 12px;background:var(--surf2);"
                      "border-left:3px solid var(--line2)}", CSS)
        self.assertIn("table.fixt tr.grp>td{padding:12px 0 10px;border-left:0;background:transparent}", CSS)
        self.assertIn("@media (max-width:760px){table.fixt.cards tr.grp>td{padding:12px 0 10px}}", CSS)


class SetAllInItsGroup(P6.All):
    """B2: 4K HDR's Set all N to 1080p… and Keep it fixed sit in the What to do box of the rows they set, naming the
    section's form; the bar keeps Set the ticked… only"""

    def test_in_the_band_not_the_bar(self):
        self.start()
        items = [i for i in self.svc.fix_items() if i["area"] == "hdr"]
        S.PAGE_AUTH_FN = lambda: True
        h = S.render_fix(items, tab="suggestions")
        band_at = h.index("<span class=bwhole>")
        self.assertLess(band_at, h.index("<tr id='r-fix-hdr-"))            # before the first row it acts on
        self.assertIn("<button form=bh-hdr class=whole formaction='/fix/res-label' name=all value=1080 ", h)
        self.assertEqual(h.count("Set all 2 to 1080p…</button>"), 1)
        self.assertIn("Keep it fixed</a></span>", h)
        bar = h[h.index("<form id=bh-hdr"):]
        bar = bar[:bar.index("</form>")]
        self.assertNotIn("class=whole", bar)
        self.assertNotIn("class=kfl", bar)
        self.assertIn("Set the ticked to their real size…", bar)
        self.assertNotIn("\x00", h)

    def test_whole_buttons_alone(self):
        self.start()
        items = [i for i in self.svc.fix_items() if i["area"] == "hdr"]
        for auth in (lambda: True, lambda: None):
            S.PAGE_AUTH_FN = auth
            full = S.reslabel_bulk_button(items)
            self.assertTrue(full.startswith(S.reslabel_bulk_button(items, whole=False)))
            w = S.reslabel_whole_buttons(items, "bh-hdr")
            self.assertIn("<button form=bh-hdr class=whole ", w)
            self.assertEqual(S.reslabel_whole_buttons(items, "x' onclick='y"), "")
        self.assertEqual(S.reslabel_whole_buttons([], "bh-hdr"), "")


class Strip(unittest.TestCase):
    def test_wide_strip_fades_while_it_scrolls(self):
        self.assertIn("@media (min-width:1024px) and (min-height:501px){div.sidx{padding-right:64px;", CSS)
        self.assertIn("animation:oa-edge2 auto linear both;animation-timeline:scroll(self inline)}}}", CSS)
        self.assertIn("@keyframes oa-edge2", S.CSS)


class PhoneLinks(unittest.TestCase):
    """B4: a link inside a sentence on a phone: its padding is matched by an equal negative margin, so no gap shows
    around the word; any later padding on ul.alist a must keep the pair"""

    def test_padding_and_margin_pair(self):
        self.assertIn("ul.alist a{padding:6px 3px}", PHONE4)
        self.assertIn("@media (max-width:760px){ul.alist a{margin-inline:-3px}}", CSS)
        pads = re.findall(r"ul\.alist a\{padding:[^}]*\}", S.CSS)
        self.assertEqual(pads, ["ul.alist a{padding:6px 3px}"])


class Organize(unittest.TestCase):
    def test_phone_name_spans_to_the_score(self):
        self.assertIn("grid-template-columns:minmax(0,1fr) auto auto auto;grid-template-areas:'name name name score' "
                      "'kind files act act'}", CSS)

    def test_both_pills_right_after_the_score(self):
        c = {"arr": 4800, "apply": 2200, "read": True, "differs": True, "profiles": ["HD"], "files": 0}
        row = S._org_cut_row(c)
        self.assertIn("<span class=cutl><b>Upgrades stop at 4,800</b></span> <span class='pill p-mut'>today</span>"
                      "<span class=cutl> · profile “HD”</span>", row)
        ghost = S._org_ghost_row(c)
        self.assertIn("<b>Upgrades stop at 2,200</b></span> <span class='pill p-warn'>after Apply</span> · profile “HD”", ghost)
        self.assertNotIn("today</span>", S._org_cut_row(dict(c, differs=False)))


class Smaller(unittest.TestCase):
    def test_css(self):
        self.assertIn("section.fold>details>:is(summary,summary+form.fxchkf)+div.bx>table.fixt "
                      "tr:first-child+tr:not(.grp)>td{border-top:0}", CSS)
        self.assertIn("table.applytab td:is(:nth-child(3),:nth-child(4)){white-space:nowrap}", CSS)
        self.assertIn("@media (min-width:1400px){table.hogs td[data-label=Quality] div.mut{white-space:nowrap}}", CSS)
        self.assertIn("@media (min-width:761px){dl.where>dt{padding-right:28px}}", CSS)
        self.assertIn("nav label.mbtn{display:flex;align-items:center;justify-content:center;padding-block:0}", CSS)

    def test_templates_one_format_group_has_one_stage(self):
        import copy
        import arrtool as T
        cat = copy.deepcopy(T.trash_catalog())
        ca = cat["radarr"]

        def ok(m):
            return not ca["formats"][m["id"]]["unusable"] and not S.trash_dotnet_only(ca["formats"][m["id"]])
        g = next(g for g in ca["groups"] if sum(1 for m in g["formats"] if ok(m)) >= 2)
        two = [dict(m, required=True) for m in g["formats"] if ok(m)][:2]
        ca["groups"] = [g]
        btn = "<button class=stg>Stage the group</button>"
        g["formats"] = two[:1]
        h = S.render_trash_formats(cat, {"radarr": ["radarr"]}, {}, q={"app": "radarr"})
        self.assertNotIn(btn, h)
        self.assertIn("<button class=stg>Stage</button>", h)              # the row's own Stage
        g["formats"] = two
        self.assertIn(btn, S.render_trash_formats(cat, {"radarr": ["radarr"]}, {}, q={"app": "radarr"}))

    def test_demo_shots(self):
        self.assertIn('DEMO_OPEN_DEFAULT = {"/mismatches": ("mmcause",)}', MAKE)
        self.assertIn('("leaving-soon.png", "/leaving-soon", 925, "dark", 1280)', MAKE)


if __name__ == "__main__":
    unittest.main()
