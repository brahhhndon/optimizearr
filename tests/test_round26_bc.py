"""Round 26, batches B (shared confirm pages) and C (Status): the fixes the visual review asked for"""
import os
import re
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.dirname(HERE))
import _testenv  # noqa: E402,F401
import service as S  # noqa: E402

SRC = open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "service.py"), encoding="utf-8").read()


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
        self.assertIn("@media (max-width:760px){.dlg-f{flex-direction:column;align-items:stretch}", S.CSS)
        self.assertIn(".dlg-f>a.btn:first-child{order:3}", S.CSS)


class RenameConfirm(unittest.TestCase):
    """B4"""

    def test_old_name_has_its_label_on_a_phone(self):
        done = [(("radarr", 1, None), "Gladiator", [{"old": "a.mkv", "new": "b.mkv"}])]
        t = S.confirm_flat(S.bulk_rename_confirm_text(done, []))
        self.assertIn("<td class='mut rnow'>a.mkv</td>", t)
        self.assertIn("The new names come from each arr's own rename preview. Only these files change. Each title is "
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
        self.assertIn("· </span>11 more problems", h)
        self.assertIn("Problems <b>11</b> <span class=mut>wrong now</span>", h)
        self.assertNotIn("18", re.sub(r"<[^>]+>", "", h))
        self.assertNotIn("of them under Broken now", h)

    def test_no_broken_counts_all_problems(self):
        st = {"jobs": {}, "to_fix": {"queue": 4, "loops": 1}}
        h = S.needs_you_html(st)
        self.assertIn("<em>5</em> problems", h)
        self.assertIn("Problems <b>5</b>", h)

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


if __name__ == "__main__":
    unittest.main()
