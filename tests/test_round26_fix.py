"""Visual review round 26, batch D: To fix (/fix) and Review one by one (/fix/review). Offline; made-up titles only.
Run: python3 -m unittest discover -s tests -v"""
import os, sys, unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.dirname(HERE))
import _testenv  # noqa: E402,F401  each test starts clean (tests/_testenv.py)
import service as S  # noqa: E402
import test_container as C  # noqa: E402
from test_fixhub import wj  # noqa: E402


def row(area, what="Harbor Lights", lib="radarr", **kw):
    return dict({"id": f"{area}:{lib or '-'}:{what}", "area": area, "library": lib, "what": what, "detail": "",
                 "fix": "Do the thing.", "cmd": None, "link": None, "overlay": None, "ignored": False}, **kw)


class JobInfo:
    """JOB_INFO_FN for one test: every job checked a while ago and ready for Run now"""
    def __enter__(self):
        self.old = S.JOB_INFO_FN
        S.JOB_INFO_FN = lambda n: {"last": "2026-12-14T08:00:00", "run_now": True, "enabled": True,
                                   "now": "2026-12-14T10:00:00", "every_s": 86400}
        return self

    def __exit__(self, *a):
        S.JOB_INFO_FN = self.old


class CheckLine(unittest.TestCase):
    def test_no_advice_no_empty_box(self):
        # D2: rows with differing advice: no tinted box holding only "checked … Check again"; it sits on the Review
        # one by one line instead
        rows = [row("hdr", f"T{n}", fix=f"Advice {n}.") for n in range(3)]
        with JobInfo():
            html = S.render_fix(rows, area="hdr")
        self.assertNotIn("<div class=howto>", html)
        # review 2 (13): the check is in the section's heading row; Review one by one is a line of its own
        self.assertIn("<p class=rv><span><a href='/fix/review?area=hdr'>Review one by one →</a>", html)
        self.assertIn("<span class='fxsum mut fxsumb'><span class=mut>checked ", html)
        self.assertRegex(html, r"<button form=fxchk-hdr [^>]*>Check again</button></span></summary>")

    def test_shared_advice_keeps_its_box(self):
        rows = [row("hdr", f"T{n}") for n in range(3)]
        with JobInfo():
            html = S.render_fix(rows, area="hdr")
        self.assertIn("<div class=howto>", html)
        self.assertIn("<p class=rv><span><a href='/fix/review?area=hdr'>", html)
        self.assertNotIn("fxchkl", html)

    def test_empty_area_on_one_line(self):
        # D15: "Nothing here now · checked … [Check again]" on one line, and the area listed, bold, in the jump list
        with JobInfo():
            html = S.render_fix([row("keep", info=True)], area="watch")
        # (with a note on the other watch list it says where that is: R10)
        self.assertIn("<div class='btnrow fxchkl'><span>Nothing to free here. Watch history has 1 note", html)
        with JobInfo():
            self.assertIn("<div class='btnrow fxchkl'><span>Nothing here now.</span><span class=fxchk>",
                          S.render_fix([row("hdr", info=True)], area="watch"))
        self.assertIn("<a class='sp cur z' href='/fix?area=watch' aria-current=true>Storage ideas from watch history "
                      "<b class=c>0</b></a>", html)

    def test_css_block(self):
        self.assertIn("div.fxchkl>.fxchk{margin-left:auto;", S.CSS)
        self.assertIn("div.rvacts>details.rvother[open]{flex-basis:100%}", S.CSS)


class MisScored(C.ServiceBase):
    state = property(lambda self: self.cfg["state_dir"])

    def test_no_rename_row_says_what_helps_and_names_its_title(self):
        # D3, D4: a no stored release name row whose name already carries the group and codec has no Rename…, so its
        # advice doesn't point to one; the row names its title
        svc = self.service(jobs={})
        wj(self.state, "mismatches.json", {"at": "x", "instances": {"sonarr": {"app": "sonarr", "counts": {
            "no_release_name": 1}, "rows": [{"cause": "no_release_name", "title": "Glass Harbor", "season": 2,
                                              "item": 108, "group": "QxR", "name": "Glass.Harbor.S02.1080p.x265-QxR"}]}}})
        it = next(i for i in svc.fix_items() if i["area"] == "misscored")
        self.assertNotIn("rename", it)
        self.assertNotIn("Rename…", it["fix"])
        self.assertIn("Open the title (each one named on the row) and use Replace file…", it["fix"])
        self.assertEqual(it["open_title"], ["sonarr", 108])            # R3: the advice's button leads the row
        self.assertEqual(it["titles"], [["sonarr", 108, "Glass Harbor S02"]])
        html = S.render_fix([dict(it, ignored=False)], area="misscored", libs=svc.libs())
        self.assertIn("<div class=mut>sonarr · <a class=tl href='/title?lib=sonarr&amp;id=108&amp;from=fix-misscored'>"
                      "Glass Harbor S02</a></div>", html)

    def test_rename_row_keeps_rename_and_links_the_naming_fix(self):
        svc = self.service(jobs={})
        wj(self.state, "mismatches.json", {"at": "x", "instances": {"radarr": {"app": "radarr", "counts": {
            "scores_as_x264": 1}, "rows": [{"cause": "scores_as_x264", "title": "Quiet Pines", "year": 2001,
                                             "item": 12, "group": "TAoE", "name": "Quiet.Pines.2001.1080p-TAoE"}]}}})
        it = next(i for i in svc.fix_items() if i["area"] == "misscored")
        self.assertTrue(it.get("rename"))
        self.assertIn("Rename… on the row", it["fix"])
        html = S.render_fix([dict(it, ignored=False)], area="misscored", libs=svc.libs())
        self.assertIn("the <a href='/naming'>Naming fix</a>", html)
        self.assertIn(">Quiet Pines (2001)</a>", html)

    def test_more_than_three_titles_show_two_and_a_count(self):
        rows = [{"cause": "name_lacks_group", "title": f"Film {n}", "year": 2000 + n, "item": n + 1} for n in range(5)]
        t = S.mismatch_row_titles("radarr", "name_lacks_group", rows)
        self.assertEqual(t, [["radarr", 1, "Film 0 (2000)"], ["radarr", 2, "Film 1 (2001)"], ["", 0, "+3 more"]])
        self.assertEqual(S.fix_titles_html({"titles": t}), "Film 0 (2000), Film 1 (2001), +3 more")


class StageButton(unittest.TestCase):
    def test_rank_pick_stage_is_named_for_the_action(self):
        # D5: the button stages the picked rank, so it never names the suggestion; one outlined style
        it = row("newgroups", "Fakers", None, stage={"action": "/changes/move", "fields": {"group": "Fakers"},
                                                      "pick": ["t1", "t2", "lq"], "default": "lq",
                                                      "label": "Stage: block this group"})
        html = S.fix_actions(it)
        # 1.1.2: the rank is picked on the Ladder, the suggestion filled in there; the link is named for the action
        self.assertIn(">Pick its rank on the Ladder →</a>", html)
        self.assertNotIn("Stage: block this group", html)
        self.assertIn("class='btn' href='/ladder?group=Fakers&amp;tier=lq#lmove'", html)
        self.assertNotIn("(suggested)", html)


class BrokenNow(C.ServiceBase):
    def test_alerts_named_and_ordered_as_on_status(self):
        # D6: "Broken now", the place it is fixed first and Check again beside it, never under More; the clear rule
        # said once for the section; the Apps check's FLEET line in words only
        svc = self.service(jobs={})
        svc.problems["verify failed"] = {"since": "2026-12-01T00:00:00", "msg": "two formats differ"}
        svc.problems["fleet problems"] = {"since": "2026-12-01T00:00:00",
                                          "msg": "FLEET: 0 danger, 1 warning, 0 health errors on 2 library(ies); "
                                                 "3 not reachable"}
        items = [i for i in svc.fix_items() if i["area"] == "problem"]
        fleet = next(i for i in items if i["what"] == "App problems")
        self.assertNotIn("FLEET", fleet["detail"])
        self.assertEqual(fleet["fix"], "Press Apps on the row to go where it is fixed, and fix what it says, then "
                                       "press Check apps again.")
        old = S.JOB_INFO_FN
        S.JOB_INFO_FN = lambda n: {"run_now": True, "enabled": True}
        try:
            html = S.render_fix([dict(i, ignored=False) for i in items])
            acts = S.fix_actions(dict(fleet, ignored=False), back="/fix")
        finally:
            S.JOB_INFO_FN = old
        self.assertEqual(S.FIX_AREAS["problem"], "Broken now")
        self.assertIn("<h2>Broken now ", html)
        self.assertEqual(html.count("clears itself when its check passes"), 1)
        # review 6 (F2 5): the button that acts first, then the place it is fixed, as on Status
        self.assertLess(acts.index(">Check apps again</button>"), acts.index(">Apps →</a>"))
        self.assertNotIn("class=rmenu", acts.split(">Check apps again</button>")[0])


class FirstButtons(unittest.TestCase):
    def test_search_row_leads_with_unmonitor(self):
        # D7: nothing was found at this quality, so the advice's Unmonitor… is first and Search now under More
        acts = [{"do": "unmonitor", "instance": "radarr", "item": "5", "label": "Unmonitor…"},
                {"do": "search", "instance": "radarr", "item": "5", "label": "Search now"}]
        html = S.fix_actions(row("search", acts=acts), back="/fix")
        self.assertLess(html.index("Unmonitor…"), html.index("class=rmenu"))
        self.assertGreater(html.index("Search now"), html.index("class=rmenu"))

    def test_language_advice_names_the_rows_button(self):
        self.assertIn("Press Search on the row: it looks for a copy", S.LANG_AUDIO_FIX)


class TorrentWords(unittest.TestCase):
    def test_no_brackets_in_brackets(self):
        # D8: the place a switch is turned on is never inside another bracket
        self.assertEqual(S.REMOVE_OFF, "remove it in the torrent client.")
        fix = f"Remove it. No Remove… button: qBittorrent's buttons are off. Turn them on at {S.QBIT_SWITCH_WHERE}."
        h, out = S.storage_ideas_head([{"area": "torrents", "fix": fix}], [{"area": "torrents", "fix": fix}])
        self.assertIn("tbtnoff", h)
        self.assertEqual(out[0]["fix"], "Remove it.")



class TorrentRows(C.ServiceBase):
    def test_untracked_row_names_its_library(self):
        # D8: "in radarr's root folder, but radarr doesn't list it", not "no arr this tool reads owns this file"
        svc = self.service(jobs={})
        wj(svc.state_dir, S.REPORTS["storage"], {"at": "2026-12-12T08:00:00", "fs": {"untracked": [
            {"path": "/m/movies/Quiet Pines (2001)/q.mkv", "gb": 9, "instance": "radarr"},
            {"path": "/m/movies/Loose/x.mkv", "gb": 2}]}})
        rows = {i["what"]: i for i in svc.fix_items() if i["area"] == "storage"}
        self.assertIn("in radarr's root folder, but radarr doesn't list it", rows["Quiet Pines (2001)"]["detail"])
        self.assertIn("may be your only copy: this check didn't look for another one", rows["Loose"]["detail"])

    def test_signals_band_quotes_the_job(self):
        svc = self.service(jobs={})
        wj(svc.state_dir, S.arrtool.SIGNALS_STATE, {"last": {"at": "2026-12-12T08:00:00", "rows": [
            {"hash": "b" * 40, "name": "Y", "signal": "dead", "tag": "dead", "ready": False, "has": False}]}})
        svc.cfg = dict(svc.cfg, qbit={"url": "http://q:8080"})
        it = next(i for i in svc.fix_items() if i["area"] == "torrents")
        self.assertTrue(it["fix"].startswith('Turn on "Tag dead and unlinked torrents"'), it["fix"])
        self.assertIn("(Settings → Schedule). QBittorrent's buttons are off: turn them on at".lower(), it["fix"].lower())


class HdrWords(C.ServiceBase):
    def test_read_only_library_reason_in_words(self):
        # D14: no raw config key for a read-only library: it can't take the fix at all
        svc = self.service(jobs={})
        svc.cfg["instances"]["radarr"]["mode"] = "protect"
        wj(svc.state_dir, S.REPORTS["hdr"], {"instances": {"radarr": {"rows": [
            {"title": "Harbor Lights", "year": 2001, "range": "SDR", "group": "X", "item_id": 12, "file_id": 34,
             "quality_id": 19, "video": "1920x800",
             "problems": ["labeled 2160p but the video is 1920x800: not a 4K file (under 3000 wide)"]}]}}})
        why = [r["why"] for r in svc.reslabel_rows().values()]
        self.assertEqual(why, ["this library is Read only, so this page doesn't change its files"])


class BulkBar(unittest.TestCase):
    def test_tick_words_and_sort_label(self):
        # D10: the bar says what the tick boxes are for; one sort label on both widths
        html = S.render_fix([row("hdr", "A"), row("hdr", "B", "radarr-4k")], area="hdr")
        self.assertIn("<span class='mut tkoff'>Tick rows first. </span>", html)
        self.assertIn("<span class='mut caps'>Per press, at most: 200 to hide</span>", html)   # the cap: its own line
        self.assertIn("<th><span class=srts>Sort:</span> <a class='srt' href='/fix?area=hdr&amp;sort=what' "
                      "title='Sort by Title'>Title</a>", html)
        self.assertIn(">Library</a> · <a class='srt' href='/fix?area=hdr&amp;sort=new'>Newest</a> · "
                      "<a class='on' href='/fix?area=hdr'>Suggested order</a>", html)
        self.assertIn("data-label='Title'", html)                       # a phone card's label leaves "Sort:" out


class ReviewCard(unittest.TestCase):
    def test_no_more_hint_and_one_main_style(self):
        # D11: "(More)" goes when every button is on the card; the first action solid, other green ones outlined
        self.assertEqual(S.fix_steps_html([("Keep this copy", None, " (More): stops it.")], flat=True),
                         "<ul class=steps><li>Keep this copy: stops it.</li></ul>")
        self.assertIn("(More)", S.fix_steps_html([("Keep this copy", None, " (More): stops it.")]))
        it = row("misscored", rename=["radarr:12:"])
        old = S.PAGE_AUTH_FN
        S.PAGE_AUTH_FN = lambda: True
        try:
            h = S.fix_actions(it, back="/fix/review?area=misscored&i=0", flat=True)
        finally:
            S.PAGE_AUTH_FN = old
        self.assertIn("<button class='pri' title=", h)
        self.assertNotIn("rowpri", h)

    def test_shown_delete_stays_on_the_card(self):
        # D11: Duplicates' Delete the other copy… is on the list's row, so it is on the card too
        acts = [{"do": "delete-file", "instance": "radarr", "item": "4", "file": "9", "label": "Delete radarr's copy…"}]
        old = S.PAGE_AUTH_FN
        S.PAGE_AUTH_FN = lambda: True
        try:
            h = S.fix_actions(row("storage", acts=acts, link="/title?lib=radarr&id=4"), back="/x", flat=True)
        finally:
            S.PAGE_AUTH_FN = old
        self.assertNotIn("rvother", h)
        self.assertIn("Delete radarr&#x27;s copy…", h)

    def test_heading_is_short(self):
        # D12: the heading is the link's name; the card names the area
        html = S.render_fix_review([row("hdr", f"T{n}") for n in range(3)], "hdr")
        self.assertIn("<h1>Review one by one</h1>", html)
        self.assertIn("<h2>4K HDR <span class=mut>1 of 3</span></h2>", html)


class Tags(unittest.TestCase):
    def test_storage_kinds_are_pills(self):
        # D13
        self.assertEqual(S.kind_tag({"kind": "not in any app"}), "<span class='pill p-note'>not in any app</span>")
        self.assertEqual(S.kind_tag({"kind": "rule: big"}), "<span class=kind>rule: big</span>")


class Suggestions(unittest.TestCase):
    def test_jump_links_in_one_row_of_pills(self):
        # D14, then 1.0.8 (B2): the four links are one row of pills, in the tab's order
        html = S.render_fix([row(a, f"T{a}", None) for a in ("hdr", "newgroups", "search", "lqcand")],
                            tab="suggestions")
        self.assertEqual(html.count("<a class='sp' href='/fix?tab=suggestions&amp;at="), 4)
        self.assertLess(html.index("at=hdr#hdr"), html.index("at=lqcand#lqcand"))


class NothingTicked(unittest.TestCase):
    def test_message_and_frame(self):
        # D16: the reason first, the tabs and filter right under it
        html = S.render_fix([row("hdr", "A")], area="hdr", err="No rows ticked that this can fix.")
        self.assertLess(html.index("No rows ticked"), html.index("<div class=tabs>"))
        self.assertIn("<form class=filters", html)


if __name__ == "__main__":
    unittest.main()
