"""Round 26, batches B (shared confirm pages) and C (Status): the fixes the visual review asked for

Visual review round 26, batch D: To fix (/fix) and Review one by one (/fix/review). Offline; made-up titles only.

Visual review round 26, second check: Status (/), To fix (/fix), Review one by one (/fix/review) and their confirm
pages (items R1 to R16). Offline; made-up titles only.

Run: python3 -m unittest discover -s tests -v"""
import os, re, sys, unittest
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.dirname(HERE))
import _testenv  # noqa: E402,F401
import service as S  # noqa: E402
import test_container as C  # noqa: E402
from test_fixhub import wj  # noqa: E402


# ---- was test_round26_bc.py

SRC = _testenv.service_source()


def body(h):
    """a confirm page's dialog card only"""
    return h[h.index("<section class='dlg"):h.index("</section>", h.index("<section class='dlg")) + 10]


class ConfirmChrome(unittest.TestCase):
    """B2, B3"""

    def test_no_hub_tabs_on_a_confirm(self):
        # opened from a hub page (/changes is in a hub), the confirm still has the plain head
        h = S.render_confirm("Discard staged changes", "<h2>Discard 2 staged changes?</h2>", "/changes/discard", {},
                             "Discard staged changes", "/changes", danger=True)
        self.assertNotIn("<div class=hub ", h)
        self.assertIn("Cancel, back to Changes", h)

    def test_discard_from_the_wizard_goes_back_to_it(self):
        self.assertTrue(S.WIZARD_STEP_BACK_RX.match("/wizard?step=1"))
        for bad in ("/wizard?step=1&x=2", "/wizard?step=9", "//evil", "/wizard?step=1\n"):
            self.assertIsNone(S.WIZARD_STEP_BACK_RX.match(bad), bad)
        # the wizard's staged-changes note (step 1, and Review on step 7) posts its own step as back; Setup's has none
        for step, h in (("1", S.wiz_staged_note(2, back="/wizard?step=1")),
                        ("7", S.wiz_staged_note(2, back="/wizard?step=7"))):
            form = h[h.index("action='/changes/discard'"):]
            form = form[:form.index("</form>")]
            self.assertIn(f"name='back' value='/wizard?step={step}'", form)
            self.assertTrue(S.WIZARD_STEP_BACK_RX.match(f"/wizard?step={step}"))
        self.assertNotIn("name='back'", S.wiz_staged_note(2))
        self.assertIn('wiz_staged_note(ctx.get("staged_n"), back="/wizard?step=1")', SRC)
        self.assertIn('wiz_staged_note(ctx.get("staged_n"), back="/wizard?step=7")', SRC)
        h = S.render_confirm("Discard staged changes", "<h2>Discard?</h2>", "/changes/discard",
                             {"back": "/wizard?step=1"}, "Discard staged changes", "/wizard?step=1", danger=True)
        self.assertIn("Cancel, back to Setup wizard", h)
        self.assertNotIn("back to Changes", h)
        # the discard confirm gets the sidebar's badges like every other confirm
        i = SRC.index('elif path == "/changes/discard":')
        self.assertIn("self._readable = True", SRC[i:i + 1500])

    def test_discard_words_have_no_jargon(self):
        t = S.discard_confirm_text(["move PixelForge to x264 Tier 2"])
        self.assertNotIn("staging folder", t)
        self.assertIn("They were never applied.", t)

    def test_phone_footer_stacks(self):
        self.assertIn("@media (max-width:47.5em){.dlg-f{flex-direction:column;align-items:stretch}", S.CSS)
        self.assertIn(".dlg-f>a.btn:first-child{order:3}", S.CSS)


class RenameConfirm(unittest.TestCase):
    """B4"""

    def test_old_name_has_its_label_on_a_phone(self):
        done = [(("radarr", 1, None), "Gladiator", [{"old": "a.mkv", "new": "b.mkv"}])]
        t = S.confirm_flat(S.bulk_rename_confirm_text(done, []))
        self.assertIn("<td class='mut rnow'>a.mkv</td>", t)
        self.assertIn("The new names come from each app's own rename preview. Only these files change. Each title is "
                      "renamed separately and logged in the Activity log.", t)
        h = S.page("Confirm", t)
        self.assertIn("data-label='Now' class='mut rnow'", h)
        self.assertIn("table.cards td.rnow::before{display:block}", S.CSS)

    def test_single_rename(self):
        t = S.confirm_flat(S.act_confirm_text({"do": "rename", "instance": "radarr", "title": "Gladiator"},
                                              {"files": [{"old": "a.mkv", "new": "b.mkv"}]}))
        self.assertIn("class='mut rnow'", t)
        self.assertIn("Only these files change.", t)


class ImportConfirms(unittest.TestCase):
    """B5"""

    def test_same_heading_and_undo(self):
        f = {"do": "force-import", "instance": "radarr", "title": "Arrival"}
        fi = S.confirm_flat(S.force_import_confirm_text(f, {"target": "Arrival (2016)", "files": [
            {"file": "Arrival.mkv", "quality": "Bluray-1080p", "size": 5_400_000_000, "blocked": "Sample"}]}))
        im = S.confirm_flat(S.import_confirm_text({"do": "import", "instance": "radarr", "title": "Arrival"}, ""))
        self.assertIn("<h2>Force import Arrival into radarr?</h2>", fi)
        self.assertIn("<h2>Import Arrival into radarr?</h2>", im)
        undo = "none from this page. To undo, delete the file in radarr: the title → Files → Delete."
        self.assertIn(undo, fi)
        self.assertIn(undo, im)
        # a movie: no empty Episodes column
        self.assertNotIn("Episodes", fi)
        self.assertIn("as <b>Arrival (2016)</b>:", fi)

    def test_the_file_it_replaces_is_named(self):
        f = {"do": "force-import", "instance": "radarr", "title": "Arrival"}
        row = {"file": "new.mkv", "size": 5e9, "blocked": "MatchedToMovieById",
               "replaces": [{"id": 5, "file": "Arrival.good.mkv", "size": 8_000_000_000, "quality": "Bluray-1080p"}]}
        for recycle, says, undo in (("/bin", "Recycle Bin (<code>/bin</code>)", "move the old one from the Recycle Bin"),
                                    ("", "gone for good", "can't be brought back"),
                                    (None, "couldn't be read", "maybe none at all")):
            t = S.confirm_flat(S.force_import_confirm_text(f, {"files": [row], "recycle": recycle}))
            self.assertIn("This replaces the file your library has now.", t)
            self.assertIn("<code>Arrival.good.mkv</code> · Bluray-1080p · 8.0 GB", t)
            self.assertIn("The current file is deleted first.", t)
            self.assertIn(says, t)
            self.assertIn(undo, t)
        two = [row, dict(row, replaces=row["replaces"] + [{"id": 6, "file": "b.mkv", "episodes": "S01E02"}])]
        t = S.confirm_flat(S.force_import_confirm_text(f, {"files": two, "recycle": ""}))
        self.assertIn("This replaces 2 files your library has now.", t)          # one file named by two rows counts once
        self.assertIn("<code>b.mkv</code> · S01E02", t)
        t = S.confirm_flat(S.force_import_confirm_text(f, {"files": [dict(row, replaces=[])], "recycle": None}))
        self.assertNotIn("replaces", t)
        self.assertNotIn("deleted first", t)

    def test_series_keeps_episodes(self):
        fi = S.confirm_flat(S.force_import_confirm_text({"instance": "sonarr", "title": "Dark"}, {"files": [
            {"file": "Dark.S01E01.mkv", "episodes": "S01E01"}]}))
        self.assertIn("<th>Episodes</th>", fi)
        self.assertIn("<td>S01E01</td>", fi)


class ItemFirst(unittest.TestCase):
    """B6"""

    def test_unmonitor_has_no_stray_library_line(self):
        t = S.act_confirm_text({"do": "unmonitor", "instance": "radarr", "title": "Drive"})
        self.assertNotIn("<p>In <b>radarr</b>.</p>", S.confirm_flat(t))
        self.assertIn("<b>radarr</b> stops searching for it", t.slots["does"])

    def test_queue_remove_leads_with_the_item(self):
        f = {"do": "queue-remove", "instance": "radarr", "title": "Arrival", "release": "Arrival.2016-SEV",
             "queue": "9", "blocklist": "1"}
        t = S.act_confirm_text(f, {"protocol": "torrent", "why": "Sample"})
        h = S.render_confirm("Confirm", t, "/act", {}, "Remove", "/queue", danger=True, **t.slots)
        card = body(h)
        lead = card.index("<p class=dlg-lead>")
        self.assertLess(lead, card.index("What happens:"))
        self.assertIn("</code> in <b>radarr</b>. <b>On the list because:</b> Sample</p>", card)
        self.assertNotIn("<p>In <b>radarr</b>.</p>", card)
        self.assertNotIn("this page's Unblock", card)
        self.assertIn("<a href='/queue#q-blrep'>Queue → Blocklist, by reason</a>", card)


class ReplaceAndLabel(unittest.TestCase):
    """B7"""

    def test_replace_names_the_episode_and_offers_interactive_search(self):
        f = {"do": "delete-file", "instance": "sonarr", "item": "107", "title": "Dark", "file": "5",
             "after": "search", "path": "/tv/Dark/Season 03/Dark.S03E01.1080p.mkv"}
        self.assertIn("<h2>Replace S03E01 of Dark?</h2>", str(S.act_confirm_text(f, None)))
        self.assertEqual(S.replace_file_aside(f), (S.title_href("sonarr", 107), "Interactive Search instead"))
        h = S.render_confirm("Confirm", "<h2>x</h2>", "/act", {}, "Replace file", "/fix", danger=True,
                             aside=S.replace_file_aside(f))
        self.assertIn("class='btn dlg-alt'", h)
        self.assertIn(">Interactive Search instead</a>", h)
        # only Replace file…; never another confirm, and never an off-site link
        self.assertIsNone(S.replace_file_aside(dict(f, after="unmonitor")))
        self.assertNotIn("dlg-alt", S.render_confirm("C", "<h2>x</h2>", "/act", {}, "Go", "/", aside=("http://x", "y")))

    def test_movie_heading_unchanged(self):
        f = {"do": "delete-file", "instance": "radarr", "item": "1", "title": "Drive (2011)", "file": "5",
             "after": "search", "path": "/m/Drive.2011.mkv"}
        self.assertIn("<h2>Replace Drive (2011)'s file?</h2>", str(S.act_confirm_text(f, None)))

    def test_quality_names_never_break_at_the_hyphen(self):
        h = S.render_reslabel_confirm({"rows": [{"title": "Whiplash", "name": "w.mkv", "library": "radarr",
                                                 "video": "1920x800", "from": "Bluray-2160p", "to": "Bluray-1080p"}],
                                       "ids": ["x"]})
        self.assertIn("to Bluray‑1080p?", h)
        self.assertIn("<span class=nw>Bluray-2160p</span> → <b class=nw>Bluray-1080p</b>", h)


class StatusBroken(unittest.TestCase):
    """C1, C3, C6"""

    def test_broken_rows_read_as_text(self):
        self.assertIn("ol.todo>li.bad{color:var(--text)}", S.CSS)
        self.assertIn("ol.todo>li.bad .tdw a{color:var(--link);text-decoration:none}", S.CSS)
        self.assertIn("ol.todo>li.bad .tdw>b:first-child", S.CSS)

    def test_each_item_counted_once(self):
        st = {"jobs": {}, "to_fix": {"problem": 7, "queue": 4, "loops": 1, "misscored": 3, "import": 2,
                                     "language": 1},
              "problems": [{"key": "verify failed", "msg": "VERIFY FAILED: x", "since": "2026-12-14T10:00:00"}]}
        h = S.needs_you_html(st)
        self.assertIn("broken now", h)
        self.assertIn("· </span><a class=vlk href='/fix?tab=problems'>11 more problems</a>", h)
        self.assertNotIn("18", re.sub(r"<[^>]+>", "", h))
        self.assertNotIn("of them under Broken now", h)

    def test_no_broken_counts_all_problems(self):
        st = {"jobs": {}, "to_fix": {"queue": 4, "loops": 1}}
        h = S.needs_you_html(st)
        self.assertIn("<em>5</em> problems", h)
        self.assertNotIn("Problems <b>", h)              # 1.1.2 (decision 6): one line, the areas on To fix

    def test_notifications_note_is_one_sentence(self):
        self.assertIn("ol.todo>li.foot{display:block}", S.CSS)


class StatusSafetyCard(unittest.TestCase):
    """C2, C4, C5"""

    GUARDS = [{"guard": "mover", "state": "wait", "detail": "cannot read /host/run/mover.pid"}]

    def test_card(self):
        h = S.guard_gaps_card(self.GUARDS)
        self.assertIn("<h2>The upgrade search is waiting for the mover check</h2>", h)
        self.assertIn("<ol class=gsteps><li>Add the Host /var/run path in Unraid → Docker → Optimizearr → Edit → Show "
                      "more settings, restart the container", h)
        self.assertIn("<li>Or, if this server has no Unraid mover, pick <b>This server has none</b> there.</li>", h)
        self.assertEqual(h.count("class='btn small'"), 1)
        self.assertIn("title='Settings → General → Safety checks'>Open Safety checks →</a>", h)   # 1.0.6 V11
        self.assertNotIn("Connection", h)

    def test_gaps_only_while_the_search_is_on(self):
        self.assertEqual(S.status_guard_gaps({"sweep": {"enabled": False}, "guards": self.GUARDS}), [])
        self.assertEqual(S.status_guard_gaps({"sweep": {"enabled": True}, "guards": self.GUARDS}), self.GUARDS)

    def test_setup_banner_hidden_while_the_card_shows(self):
        i = SRC.index("def render(st, libs=None):")
        part = SRC[i:i + 2500]
        self.assertIn("gaps = status_guard_gaps(st)", part)
        self.assertIn("gaps and not setup_sweep_warning(cl, na=na)", part)

    def test_waiting_tile_is_one_word(self):
        st = {"sweep": {"enabled": True, "state": "waiting", "reason": ""}, "jobs": {}}
        tiles = S.status_tiles(st)
        tile = tiles[tiles.index("href='/search#sweep'"):]
        tile = tile[:tile.index("</a>")]
        self.assertIn("<b>waiting</b><span>on a safety check</span>", tile)

    def test_setup_banner_stacks_on_a_phone(self):
        self.assertIn("section.setup1 div.s1top>span{flex:1 1 100%}", S.CSS)
        self.assertIn("<a class='mut nw' href='/setup'>all steps</a>", SRC)


# ---- was test_round26_fix.py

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


# ---- was test_round26_check_status_fix.py

class TabCounts(unittest.TestCase):
    def test_pill_stays_whole_on_a_phone(self):
        # R1: only the label wraps; the count pill is never split into "23/0"
        self.assertIn("div.tabs .c{margin-left:0;white-space:nowrap;flex:none}", S.CSS)
        self.assertIn(":is(div.tabs,div.hub)>a{gap:2px 5px}", S.CSS)


class BrokenNowAgrees(C.ServiceBase):
    def test_down_libraries_one_row_each_as_on_status(self):
        # R2: a library that is down is one To fix row, as on Status; the Apps check's "not reachable" alert is said
        # under them, so both pages count the same
        svc = self.service(jobs={})
        wj(self.cfg["state_dir"], "fleet.json", {"at": "2026-12-14T08:00:00", "instances": {},
                                                 "unreachable": ["radarr", "sonarr"],
                                                 "connect_errors": {"radarr": "connection refused",
                                                                    "sonarr": "HTTP Error 401: Unauthorized"}})
        svc.problems["fleet problems"] = {"since": "2026-12-01T00:00:00",
                                          "msg": "FLEET: 0 danger, 0 warning, 0 health errors on 0 library(ies); "
                                                 "2 not reachable"}
        items = [i for i in svc.fix_items() if i["area"] == "problem"]
        self.assertEqual([i["id"] for i in items], ["problem:radarr:down:radarr", "problem:sonarr:down:sonarr"])
        self.assertNotIn("App problems", [i["what"] for i in items])
        self.assertTrue(items[0]["what"].startswith("radarr "))
        self.assertTrue(all(i.get("run") == "fleet" and i["fix"].endswith("then press Check apps again.")
                            for i in items))
        self.assertEqual(items[0]["link"], "/settings?tab=libraries#lib-radarr")

    def test_down_and_back_as_on_status(self):
        """1.2.3 (U8-2, U8-4): a warning that only names the library keeps its row; once the app answers again, what
        failed meanwhile is one row in the past tense"""
        svc = self.service(jobs={})
        why = "ABORT: radarr: <urlopen error [Errno 111] Connection refused>"
        rep = {"at": "2026-12-14T08:00:00", "instances": {}, "unreachable": ["radarr"],
               "connect_errors": {"radarr": "connection refused"}}
        wj(self.cfg["state_dir"], "fleet.json", rep)
        svc.problems["job failed: audit"] = {"since": "2026-12-14T07:00:00", "msg": why}
        svc.problems["disk full soon"] = {"since": "2026-12-14T07:00:00", "msg": "radarr: 12 GB left on /media"}
        svc.jobs["audit"] = {"last": "2026-12-14T07:00:00", "rc": 2, "summary": why}
        ids = [i["id"] for i in svc.fix_items() if i["area"] == "problem"]
        self.assertEqual(len(ids), 2, ids)
        self.assertIn("problem:radarr:down:radarr", ids)
        self.assertTrue(any(i.endswith("disk full soon") for i in ids), ids)
        wj(self.cfg["state_dir"], "fleet.json", {"at": "2026-12-14T09:00:00", "unreachable": [], "connect_errors": {},
                                                 "instances": {"radarr": {"app": "radarr", "health": [], "findings": []}}})
        got = {i["id"]: i for i in svc.fix_items() if i["area"] == "problem"}
        self.assertEqual(len(got), 2, got)
        x = got["problem:radarr:was-down:radarr"]
        self.assertEqual(x["what"], "1 check or job failed while radarr was down")
        self.assertIn("radarr answers again.", x["detail"])
        self.assertIn("It runs again at its next time.", x["fix"])
        svc.job_spec = lambda n: {"enabled": False}                    # off: nothing says it runs again
        x = next(i for i in svc.fix_items() if i["id"] == "problem:radarr:was-down:radarr")
        self.assertIn("No schedule, so not again by itself: ", x["fix"])
        self.assertNotIn("next time", x["fix"])
        self.assertNotIn("run", x)

    def test_full_disk_goes_to_about_on_both_pages(self):
        # R2: one place on Status and To fix. Review 7 (3): About (it names the State folder), not Storage, which
        # shows the media folders' free space
        ew = S.problem_words("state not writable", "[Errno 28] No space left on device: '/config/state/x.json'")
        self.assertEqual(S.alert_place("state not writable", ew, "/storage", "Storage"), ("/system/about", "About"))
        self.assertEqual(ew.kind, "disk")
        self.assertTrue(ew.fix.startswith("This is the disk your /config folder is on, not your media disk."))
        _, btns = S.problem_html("state not writable", "[Errno 28] No space left on device")
        self.assertIn("href='/system/about'>About →</a>", btns)
        self.assertNotIn("/storage", btns)
        self.assertEqual(S.alert_place("verify failed", ew, "/x", "X"), ("/x", "X"))


class NoReleaseName(unittest.TestCase):
    def test_open_the_title_leads(self):
        # R3: the advice says "Open the title": that is the first button, Open Mis-scored files under More
        it = row("misscored", "1 file: no stored release name", "sonarr", link="/mismatches?lib=sonarr",
                 open_title=["sonarr", 108])
        h = S.fix_actions(it, back="/fix")
        first = h.split("<span class=rmenu>")[0]
        self.assertIn("<a class=btn href='/title?lib=sonarr&amp;id=108'>Open the title →</a>", first)
        self.assertNotIn("Open Mis-scored files", first)
        self.assertIn("Open Mis-scored files", h)


class CheckedLine(unittest.TestCase):
    def test_files_line_carries_the_check(self):
        # review 2 (13): "checked …" and Check again are in the heading row, as in every section; the files line
        # ("2 files in 2 groups") stays a line of its own
        rows = [row("misscored", "1 file: x", nfiles=1, fix="A."), row("misscored", "1 file: y", nfiles=1, fix="B.")]
        with JobInfo():
            html = S.render_fix(rows, area="misscored")
        self.assertIn("<p class=mut data-count-files='2' data-count-groups='2'>2 files in 2 groups", html)
        self.assertRegex(html, r"</h2> <span class='fxsum mut fxsumb'><span class=mut>checked [^\n]*?>Check again"
                               r"</button></span></summary>")
        self.assertNotIn("fxchkl", html)

    def test_heading_carries_the_check_when_there_is_no_line(self):
        # R5: nothing to sit beside: the section's heading row says when it was checked
        rows = [row("queue", "A", fix="One."), row("queue", "B", fix="Two.")]
        old = S.JOB_INFO_FN
        import datetime as _dt
        recent = (_dt.datetime.now() - _dt.timedelta(hours=1)).isoformat(timespec="seconds")
        S.JOB_INFO_FN = lambda n: {"last": recent}     # recent, so the list isn't flagged as old whatever today is
        try:
            html = S.render_fix(rows, area="queue")
        finally:
            S.JOB_INFO_FN = old
        self.assertRegex(html, r"</h2> <span class='fxsum mut'><span class=mut>checked <time[^>]*>[^<]+</time></span></span></summary>")
        self.assertIn("section>details>summary>.fxsum{margin-left:auto;", S.CSS)

    def test_band_has_no_count(self):
        # R9: "What to do:" on every band, never "What to do (3):" on the first only
        rows = [row("hdr", f"T{n}", fix="Same.") for n in range(2)] + [row("hdr", "T9", fix="Other.")]
        with JobInfo():
            html = S.render_fix(rows, area="hdr")
        self.assertNotRegex(html, r"What to do \(\d+\):")


class Verdict(unittest.TestCase):
    def test_side_counts_drop_their_dots_on_a_phone(self):
        # R7: the dot is its own span, hidden on a phone where the counts wrap as a spaced row
        self.assertEqual(S._nw_join(["17 to decide"]), "<span class=nw><span class=vdot>· </span>17 to decide</span>")
        self.assertIn("section.needs.hero .vsub .vdot{display:none}", S.CSS)

    def test_steps_left_stays_whole(self):
        st = {"checklist": [["a", True, ""], ["b", False, ""], ["c", False, ""]]}
        with mock.patch.object(S, "setup_left", lambda st: ["b", "c"]):
            h = S.setup_next_line(st)
        self.assertIn("<span class=nw>2 steps left</span>", h)


class AboutWords(unittest.TestCase):
    def test_intro_names_stage_this_rank(self):
        # R8
        self.assertIn("Unmonitor…, Stage this rank or Stage: block this group)", S.render_fix([row("hdr")]))


class WatchEmpty(unittest.TestCase):
    def test_says_where_the_notes_are(self):
        # R10: an empty watch-history list says its notes are on the other list, with the link
        with JobInfo():
            html = S.render_fix([row("keep", info=True), row("keep", "B", info=True)], area="watch")
        self.assertIn("Nothing to free here. Watch history has 2 notes on often-watched titles to protect: "
                      "<a href='/fix?area=keep'>see them →</a>", html)


class ReviewCardMain(unittest.TestCase):
    def test_first_action_is_solid_in_every_area(self):
        # R11: a plain first button or link turns solid on the card
        it = row("loops", link="/upgrades", acts=[{"do": "releases", "instance": "radarr", "item": "4",
                                                   "title": "T", "label": "Interactive Search"}])
        old = S.PAGE_AUTH_FN
        S.PAGE_AUTH_FN = lambda: True
        try:
            h = S.fix_actions(it, back="/fix/review?area=loops&i=0", flat=True)
            h2 = S.fix_actions(row("storage", link="/title?lib=radarr&id=4"), back="/x", flat=True)
        finally:
            S.PAGE_AUTH_FN = old
        self.assertRegex(h, r"^<form[^>]*>.*?<button class='pri'")
        self.assertTrue(h2.startswith("<a class=btn href='/title?lib=radarr&amp;id=4'>"))   # §9.2: a link stays secondary


class ConfirmLead(unittest.TestCase):
    def test_file_comes_first(self):
        # R12: Replace file… and Delete this copy… name the file before What happens and Undo
        for after in ("search", "unmonitor"):
            t = S.act_confirm_text({"do": "delete-file", "instance": "radarr", "item": "4", "file": "9",
                                    "title": "Harbor Lights", "after": after, "path": "/m/Harbor.mkv"}, {})
            self.assertIn("<p class=dlg-lead>In <b>radarr</b>: <code>/m/Harbor.mkv</code></p>", t)
            page = S.render_confirm("Confirm", t, "/act", {}, "Go", "/fix", **t.slots)
            self.assertLess(page.index("dlg-lead"), page.index("What happens:"))


class TorrentNote(unittest.TestCase):
    def test_sentence_then_its_button(self):
        # R13: the sentence, then the button on its own line; the band's repeat of it goes
        fix = (f"Start them now. Its button is off while qBittorrent's buttons are off: turn them on at "
               f"{S.QBIT_SWITCH_WHERE}, or start them in the torrent client.")
        h, out = S.storage_ideas_head([{"area": "torrents", "fix": fix}], [{"area": "torrents", "fix": fix}])
        self.assertIn("<div class=tbtnoff><p class=warn>", h)
        self.assertIn("<p class=btnrow><a class='btn small'", h)
        self.assertNotIn("each asks first there", h)
        self.assertEqual(out[0]["fix"], "Start them now. Until then, start them in the torrent client.")
        self.assertNotIn("see the note at the top", out[0]["fix"])


class StagePick(unittest.TestCase):
    def test_count_and_one_row(self):
        # R14: "(1 to do, 1 staged)", never "(1, 1 staged)"; the list, Stage this rank and More one row
        self.assertEqual(S.head_n([{"staged": True}, {}]), "1 to do, 1 staged")
        self.assertIn("td.act.fx .acts>form.stagepick{display:contents}", S.CSS)


class ReplaceLabel(C.ServiceBase):
    def test_short_label_and_phone_wait_note(self):
        # R6: the row names the episode, so the button is "Replace file…"; a wait note goes under the words on a
        # phone so More fits beside the button
        self.assertIn("td.act.fx .acts button .wt{display:block;", S.CSS)
        self.assertNotIn("'s file…\" if ep", _testenv.service_source())


class JumpLinks(unittest.TestCase):
    def test_long_name_wraps_in_its_column(self):
        # R16
        # 1.0.6 V12: the label wraps in its column and its count follows the last word
        self.assertIn("ul.arealinks>li{min-width:0;white-space:normal;display:block;padding-right:12px}", S.CSS)
        self.assertIn("ul.arealinks a{overflow-wrap:anywhere;white-space:normal;min-width:0}", S.CSS)


if __name__ == "__main__":
    unittest.main()
