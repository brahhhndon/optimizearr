"""1.1.3, the look review of the third round (LOOK-1 to LOOK-15) and what else was out of line on the same pages: a
low-score confirm promises only what the upgrade search will do, one fact a line, the same thing said once, a row's
button level with the row's name, and the two layout_check rules that see that. Offline, made-up titles and libraries.
Run: PYTHONPATH=tests python3 -m unittest test_fix113d_look"""
import base64
import datetime
import html
import json
import os
import re
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path[:0] = [ROOT, os.path.join(ROOT, "tools")]
sys.path.insert(0, HERE)
import _testenv  # noqa: E402,F401  each test starts clean (tests/_testenv.py)
import arrtool as T  # noqa: E402
import service as S  # noqa: E402
import layout_check as L  # noqa: E402
import test_adversarial as RV  # noqa: E402
import test_fix113c_media as M  # noqa: E402
import test_fix113c_sugg as G  # noqa: E402
from test_fixhub import wj  # noqa: E402

CHROME = getattr(L, "CHROME", "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome")
HAND = [["handpicked", "Its file was picked by hand (Interactive Search). The upgrade search never replaces a hand-picked file"]]


def text(h):
    return html.unescape(" ".join(re.sub(r"<[^>]+>", " ", h).split()))


class LowScore(unittest.TestCase):
    """LOOK-1: both low-score confirms, by what a guard still holds"""
    ROW = {"library": "radarr", "file": 51, "item": 5, "title": "Made Up Dub (2001)", "name": "Made.Up.Dub.mkv",
           "from": "MadeUpGrp", "to": "LEGACYREPLACE", "reason": "dubbed", "problem": "original English, but the audio is fre"}

    def pages(self, *held, **kw):
        """(the legacy files' confirm, the real groups' one) for one row per entry, each held or not"""
        rows = [dict(self.ROW, file=51 + k, title=f"Made Up {k} (2001)", **({"held": h} if h else {}))
                for k, h in enumerate(held)]
        p = dict({"ids": ["dubbed:radarr:5"], "rows": rows, "refused": [], "left": 0, "more": 0, "needs_plan": [],
                  "format": "Legacy import (replace)", "label": "LEGACYREPLACE", "switch_on": True, "summary": []}, **kw)
        leg = dict(p, rows=[dict(r, **{"from": "LEGACY265"}, reason="first-track") for r in rows],
                   ids=["language:radarr:t:11:first"])
        return S.render_replabel_confirm(leg), S.render_realow_confirm(p)

    def test_a_held_file_is_never_promised_a_replacement(self):
        for h in self.pages(HAND):
            t = text(h)
            self.assertIn("Give 1 file the low score? The upgrade search still won't replace it yet", t)
            self.assertNotIn("Let the upgrade search replace 1 file?", t)
            self.assertNotIn("so the upgrade search replaces it", t)
            self.assertIn("give this file the low score. The upgrade search still holds it", t)
            self.assertIn("Once no guard holds it, the upgrade search downloads a new copy", t)
            self.assertIn("The upgrade search would still hold this file", t)
            self.assertLess(t.index("would still hold"), t.index("What happens"))            # above the fixed buttons

    def test_some_held_says_how_many(self):
        for h in self.pages(HAND, None, None):
            t = text(h)
            self.assertIn("Give 3 files the low score? The upgrade search still won't replace 1 of them yet", t)
            self.assertIn("so the upgrade search replaces the 2 files it doesn't hold", t)
            self.assertIn("for each file no guard holds, the upgrade search downloads a new copy", t)
            self.assertIn("would still hold 1 file here", t)
            self.assertNotIn("This gives them the low score, so the upgrade search replaces them", t)

    def test_nothing_held_keeps_the_plain_question(self):
        for h in self.pages(None, None):
            t = text(h)
            self.assertIn("Let the upgrade search replace 2 files?", t)
            self.assertIn("so the upgrade search replaces them", t)
            self.assertIn("After that the upgrade search downloads a new copy", t)
            self.assertNotIn("would still hold", t)

    def test_switch_off_and_the_loops_link(self):
        t = text(self.pages(HAND, None, switch_on=False)[1])
        self.assertIn("Turn this on first (2 files listed)", t)
        self.assertNotIn("I checked the list", t)
        h = S.render_realow_confirm({"ids": ["dubbed:radarr:5"], "rows": [dict(self.ROW, grab="Made.Up.Dub-GRP")], "switch_on": True})
        self.assertIn("href='/fix?area=loops'", h)
        self.assertNotIn("area=loop'", h)


class Status(unittest.TestCase):
    def test_run_it_now_is_on_its_sentences_row(self):
        """LOOK-2: a browser ends a <p> where a form starts"""
        h = S.update_lines_html([], [("plan", "tool")], [], {"plan": {}}, None)
        self.assertIn("afterline", h)
        self.assertIsNone(re.search(r"<p\b(?:(?!</p>).)*<form", h, re.S))
        self.assertIn(".afterline{display:flex", S.CSS)


class Guides(G.Guides):
    """LOOK-3 and LOOK-4 (the parent's rows; its own tests run there)"""
    def test_one_fact_a_line_and_the_same_thing_once(self):
        svc = self.svc_()
        for i in self.items(svc, "dict") + self.items(svc, "trash"):
            self.assertNotIn("of 3 agree", i["detail"])
            self.assertNotIn("Nothing to do", i["detail"])
            lines = S.split_top_semis(i["detail"])
            self.assertGreater(len(lines), 1, i["detail"])
            self.assertTrue(all(len(x) < 110 for x in lines), lines)
        self.assertEqual(S.split_top_semis(self.by(svc, "dict")["BothLow"]["detail"])[-1], "You have 2 files from it")

    def test_a_staged_one_names_apply_and_opens_changes(self):
        svc = self.svc_()
        svc._stage({"kind": "move", "group": "BothLow", "tier": "lq"})
        for area in ("dict", "trash"):
            i = self.by(svc, area)["BothLow"]
            self.assertEqual(i["fix"], "Staged: it waits on Changes until you Apply.")
            self.assertNotIn("for a plan", i["fix"])
            self.assertEqual(i["go"], "Open Changes")

    def test_open_what_if_keeps_its_arrow(self):
        """LOOK-14"""
        svc = self.svc_()
        v = svc.guide_views()
        h = S.render_dict(svc.report("dict"), view=lambda r: v("dict", r))
        a = re.findall(r"<a class='?([^'>]*)'? href='[^']*'>Open What if →</a>", h)
        self.assertTrue(a)
        self.assertTrue(all("nw" in x.split() for x in a), a)
        self.assertTrue(all("class=nw" in S.TRASH_KIND_NEXT[k] for k in ("conflict", "lq_vs_ranked")))


class Advice(G.KeepRows):
    def test_keep_says_it_in_one_sentence(self):
        """LOOK-5: a band leaves out a sentence it has said, and the row lost what new episodes do"""
        svc = self.service(jobs={})
        lib = next(n for n, c in svc.cfg["instances"].items() if c.get("app") == "sonarr" and c.get("mode") == "tiered")
        svc.safe_overlay_choices = lambda: {lib: ["Keep", "Efficient"]}
        wj(self.state, "watch-audit.json", {"at": G.AT, "rows": [
            {"kind": "keep", "instance": lib, "app": "sonarr", "id": 3, "title": "Still Moving", "plays": 5, "profile": "1080p"}]})
        i, = self.items(svc, "keep")
        self.assertEqual(i["fix"].count(". "), 0, i["fix"])
        self.assertIn("never replace the copies you watch, and new episodes keep their first copy", i["fix"])


class HeldAndCopies(M.Page):
    def held(self, **x):
        return self.rows("held", sweep_preview={"at": "2026-12-20T10:00:00", "rows": [
            dict({"instance": "radarr", "app": "radarr", "id": 1, "title": "Film 1", "season": "", "files_fp": "ab" * 8,
                  "files_n": 1, "files_names": ["a.mkv"], "guard": "blocked"}, **x)]})

    def test_the_reason_and_the_fix_come_first(self):
        """LOOK-6"""
        why = ("its file carries 'Not original language' (-10,000): a block format, maybe a false match; check it before "
               "letting the search replace it")
        i, = self.held(why=why, holds=[["blocked", why]], lang={"orig": "Korean", "audio": "kor", "stored": ["English"]})
        self.assertIn("a false match: its audio has Korean", i["detail"])
        self.assertNotIn("maybe", i["detail"])
        first = i["fix"].split(". ")[0]
        self.assertIn("Radarr has this file as English, but its audio has Korean", first)
        self.assertIn("set its Languages to Korean", first)

    def test_a_second_copy_is_said_once(self):
        """LOOK-13"""
        i, = self.rows("storage", storage_audit={"at": "2026-12-20T10:00:00", "duplicates": [], "fs": {
            "ran": True, "not_linked": [], "untracked": [{"path": "/media/movies/Harbor (2001)/old.mkv", "gb": 10.0,
                                                          "instances": ["radarr"], "age_days": 9, "owner": "radarr",
                                                          "owner_id": 1, "why": "second", "kept": "new.mkv", "kept_files": ["/k"]}]}})
        self.assertEqual(i["kind"], "second copy")
        self.assertNotIn("second copy", i["detail"])
        self.assertIn("1 file, 10", i["detail"])
        self.assertIn("Kept: ", i["why"][0])
        self.assertIn("Play the kept file first. If it is fine, remove this copy", i["fix"])
        self.assertNotIn("keeps another file", i["fix"])


class Queue(unittest.TestCase):
    def test_the_upload_cap_is_a_note_above_the_torrents(self):
        """LOOK-7: amber here, a note on Apps"""
        row = {"instance": "radarr", "downloadId": "A1", "title": "Heat", "movieId": 1, "category": "stalled", "protocol": "torrent"}
        h = S.render_queue({"at": "2026-12-20T10:00:00", "rows": [row], "qbit": {"configured": True, "ok": True}}, None, "cmd",
                           libs={"radarr": {"app": "radarr", "mode": "tiered"}}, cap=2)
        m = re.search(r"<section class=note id=q-upcap>.*?</section>", h, re.S)
        self.assertIsNotNone(m)
        self.assertIn("capped at 2 KiB/s", m.group(0))
        self.assertIn("It's on purpose", text(m.group(0)))
        self.assertLess(m.start(), h.index("Heat"))
        self.assertEqual(h.count("capped at 2 KiB/s"), 1)

    def test_a_grab_loop_says_how_many_days(self):
        """LOOK-8"""
        rep = {"grab_loops": [{"instance": "radarr", "key": "7", "grabs": 23, "imported": 0}]}
        g = S.grab_loop_of(rep, "radarr", "radarr", 7)
        self.assertIn(f"23 grabs in the last {T.QUEUE_CLEAN_DEFAULTS['grab_loop_days']} days, none imported", text(S.grab_loop_html(g)))
        g = S.grab_loop_of(dict(rep, settings={"grab_loop_days": 3}), "radarr", "radarr", 7)
        self.assertIn("in the last 3 days", text(S.grab_loop_html(g)))
        self.assertNotIn("in the last days", text(S.grab_loop_html({"grabs": 4})))

    def test_a_titles_grab_loop_is_its_own_paragraph(self):
        res = {"app": "radarr", "id": 3, "title": "Film 3", "monitored": True, "files": [], "instance": "radarr"}
        ctx = {"grab_loop": {"grabs": 4, "hint": "Look first.", "days": 7}}
        ps = re.findall(r"<p class='pans tverdict'>(.*?)</p>", S.title_verdict_html(res, ctx))
        self.assertEqual(len(ps), 3, ps)
        self.assertTrue(text(ps[0]).endswith("none imported. Look first."), ps[0])
        self.assertTrue(text(ps[1]).startswith("Another search would likely end the same way"), ps[1])
        self.assertEqual(len(re.findall("<p ", S.title_verdict_html(res, {}))), 1)

    def test_no_brackets_in_brackets(self):
        """LOOK-9"""
        w = S.loop_again_words(S.loop_chain_pick(self.again([["Not (an) MP4", -500]])))
        self.assertIn("your own format \u201cNot (an) MP4\u201d takes 500 off", w)
        self.assertNotIn("(-500)", w)
        w = S.loop_again_words(S.loop_chain_pick(self.again([["One", -300], ["Two", -200]])))
        self.assertIn("your own formats \u201cOne\u201d takes 300 and \u201cTwo\u201d takes 200 off", w)

    @staticmethod
    def again(own):
        import test_fix113c_prob as P
        a = P.Standing.A
        return P.title(P.link(12, a, 1850, 1350, grab_score=1850), P.link(5, a, 1850, 1350, grab_score=1850),
                       flags=("imported 3 times in 30 days",), now_score=1350, now_file=a + ".mp4", now_own=own)

    def test_strikes_break_only_between_day_and_ago(self):
        """LOOK-15"""
        now = datetime.datetime(2026, 12, 20, 12, 0)
        h = S._strike_time("2026-12-20T05:00:00", now.timestamp())
        self.assertEqual(h.count("<span class=nw>"), 2, h)
        self.assertRegex(text(h), r"^today 05:00 · 7 h ago$")
        self.assertEqual(S._strike_time(None), "<td class=mut>-</td>")
        r = {"instance": "radarr", "title": "Heat", "release": "Made.Up.Long.Release.2020.1080p-GRP", "category": "stalled",
             "strikes": 7, "strikes_need": 3, "strike_log": [[1.0, "stalled", 1]], "queue_id": 1, "downloadId": "A",
             "protocol": "torrent"}
        h = S.render_queue_strikes({"at": "2026-12-20T10:00:00", "rows": [r]}, None)
        self.assertIn("Release.<wbr>", h.replace("<wbr/>", "<wbr>"))


class OwnRoom(RV.Base):
    def test_past_the_room_the_sums_are_one_line_and_the_rest_folds(self):
        """LOOK-10"""
        import test_fix113c_chg as C
        r = T.own_format_room(self.model, "radarr", [C.fmt(), C.fmt("Mine two", 200)])
        h = S.own_room_html(r)
        top, fold = h.split("<details", 1)
        self.assertLessEqual(top.count("<li>"), 6, top)
        self.assertIn("They add 500 points together", text(top))
        self.assertNotIn("recommended: ", top)
        self.assertIn("Mine two", top)
        for w in ("Room for your own formats:", "Used: 500 points", "Left: none"):
            self.assertNotIn(w, text(top))
            self.assertIn(w, text(fold))


class Season(unittest.TestCase):
    def test_see_the_files_is_with_the_buttons(self):
        """LOOK-11: two buttons on two rows: Open the title goes under More, See the N files stays first"""
        i = {"area": "language", "what": "Made Up Show", "id": "language:sonarr:t:60:audio", "link": "/title/sonarr/60",
             "instance": "sonarr", "app": "sonarr", "item": 60, "detail": "x", "acts": []}
        see = "<a class=btn href='#f'>See the 3 files</a>"
        h = S.fix_actions(i, None, None, "/fix", "", see=see)
        self.assertIn("<span class=gsee>" + see, h)
        head = h.split("rmenu")[0]
        self.assertIn("See the 3 files", head)
        self.assertNotIn("Open the title", text(head))


class SizeRows(G.SizeRows):
    def test_the_heading_and_the_legacy_words(self):
        """LOOK-12"""
        self.assertEqual(dict(S.FIX_AREAS)["size"], "Files far smaller than usual")
        i, = self.rows(G.outlier())
        self.assertIn("your older live action x265 imports (LEGACY265) are usually 2.1 GB/h", i["detail"])
        i, = self.rows(G.outlier(group="tinyenc", group_name="TinyEnc"))
        self.assertIn("TinyEnc", i["detail"])
        self.assertNotIn("your older", i["detail"])


for _c in (Guides, Advice, SizeRows):           # a borrowed fixture runs only its own tests
    for _n in dir(_c):
        if _n.startswith("test") and _n not in vars(_c):
            setattr(_c, _n, None)


class LayoutRules(unittest.TestCase):
    def test_level_by_how_far_off(self):
        def f(off):
            return L.rule_level({"level": [{"sel": "x", "off": off, "text": "Go", "name": "Heat"}]})
        self.assertEqual([bool(f(x)) for x in (0, 3, 4.5, -8, 14, 20)], [False, False, True, True, True, False])
        self.assertIn("8px above", f(-8)[0]["detail"])

    def test_button_by_how_far_past(self):
        def f(past):
            return L.rule_button({"buttons": [{"sel": "x", "past": past, "h": 28, "text": "Go"}]})
        self.assertEqual([bool(f(x)) for x in (0.4, 1, 3)], [False, False, True])
        self.assertIn(L.rule_level, L.RULES)
        self.assertIn(L.rule_button, L.RULES)


@unittest.skipUnless(os.path.exists(CHROME), "no Chrome here")
class RealRows(unittest.TestCase):
    """the page's own stylesheet on small pieces of the pages, in Chrome"""
    @classmethod
    def setUpClass(cls):
        cls.ch = L.Chrome()

    @classmethod
    def tearDownClass(cls):
        cls.ch.close()

    def show(self, width, body, css=None):
        self.ch.viewport(width)
        page = "<!doctype html><meta charset=utf-8><meta name=viewport content='width=device-width'>" \
            f"<style>{S.CSS if css is None else css}</style><body><main class=content>{body}</main>"
        self.ch.load("data:text/html;base64," + base64.b64encode(page.encode()).decode())

    def measure(self, width, body, css=None):
        self.show(width, body, css)
        m = json.loads(self.ch.evaluate(L.MEASURE_JS + "(false)"))
        return [f["detail"] for f in L.rule_level(m) + L.rule_button(m)]

    def boxes(self, sel):
        return self.ch.evaluate(f"[...document.querySelectorAll({json.dumps(sel)})].map(e=>{{const b=e.getBoundingClientRect();"
                                "return [b.left,b.top,b.right,b.bottom]})")

    def test_the_rules_see_a_low_button_and_cut_words_and_nothing_else(self):
        css = ("td{vertical-align:top;padding:8px;font:14px/20px sans-serif}button{height:28px;margin:0;padding:0 8px;"
               "font:14px/20px sans-serif}.mid td{vertical-align:middle}")
        row = "<table{}><tr><td>{}</td><td{}><button{}>{}</button></td></tr></table>"
        bad = self.measure(1400, row.format("", "Heat", "", "", "Open"), css)
        self.assertEqual(len(bad), 1, bad)
        self.assertIn("4px below its row's name 'Heat'", bad[0])
        ok = (row.format("", "Heat", " style='padding-top:4px'", "", "Open"),
              row.format("", "<span aria-hidden=true style='display:block;height:4px;overflow:hidden'>HE</span>Heat", "", "", "Open"),
              row.format(" class=mid", "Heat<br>two<br>three", "", "", "Open"))      # centered on the row, not on a line
        for h in ok:
            self.assertEqual(self.measure(1400, h, css), [], h)
        cut = row.format("", "Heat", " style='padding-top:4px'", " style='width:80px'", "Interactive Search now")
        self.assertTrue(any("past the edge of a 28px high button" in x for x in self.measure(1400, cut, css)))

    def test_to_fix_and_your_formats_rows_are_level(self):
        form = "<form class=inline><button class=small>{}</button>{}</form>"
        fix = ("<table class='cards fixt'><tr><td></td><td><div class=v><b>Heat</b><div class=mut>radarr</div></div></td>"
               f"<td class='act fx'><div class=v><div class=acts>{form.format('Import…', '')}</div></div></td></tr></table>")
        fmt = ("<table class='cards fmttab'><tr><td><div class=v><b>Mine</b><div class=mut>why</div></div></td>"
               f"<td class='act fx'><div class=v><div class=acts>{form.format('Keep it', '')}"
               f"{form.format('Stop scoring it', '<div class=mut>(recommended)</div>')}</div></div></td></tr></table>")
        for h in (fix, fmt):
            self.assertEqual(self.measure(1400, h), [], h)

    def test_every_backup_has_its_columns_in_the_same_places(self):
        def t(name):
            return (f"<div class=bkgrp><table><tr><th>library</th><th>files</th><th></th></tr><tr><td>{name}</td><td>4</td>"
                    "<td><button class=small>Restore…</button></td></tr></table></div>")
        self.show(1400, t("radarr") + t("sonarr-daily-news-and-talk-shows-from-everywhere"))
        lefts = [round(b[0]) for b in self.boxes(".bkgrp td")]
        self.assertEqual(lefts[:3], lefts[3:])

    def test_the_ladders_rank_list_ends_inside_its_card_on_a_phone(self):
        opt = "<option>x265 Tier 7 (HEVC by trusted WEB and x264 groups, a long name) · 2,200 points</option>"
        self.show(390, "<section id=lmove class=lmove><form class=frow><b>Move a group</b><span class=ctl><input name=group>"
                       f"<label class=lmto><span class=mut>to</span><select name=tier>{opt}</select></label><select name=library>"
                       "<option>in sonarr-daily-news-and-talk only</option></select></span><button class=pri>Stage move</button>"
                       "</form></section>")
        (card,), (sel,) = self.boxes("#lmove"), self.boxes("select[name=tier]")
        self.assertLessEqual(sel[2], card[2])

    def test_a_confirms_table_fits_its_card_at_768(self):
        row = dict(LowScore.ROW, name="Made.Up.Dub.2001.1080p.BluRay.x265-MadeUpGrp.mkv", reason="no-subtitle",
                   problem="no subtitle in English", grab="Made.Up.Dub.2001.1080p.BluRay.DDP5.1.x265.10bit-MadeUpGrp")
        h = S.render_realow_confirm({"ids": ["dubbed:radarr:5"], "rows": [row], "switch_on": True, "label": "LEGACYREPLACE"})
        self.show(768, re.search(r"<body>(.*)</body>", h, re.S).group(1))
        (card,), (tab,) = self.boxes(".dlg-b"), self.boxes(".dlg-b table")
        self.assertLessEqual(tab[2], card[2])


if __name__ == "__main__":
    unittest.main()
