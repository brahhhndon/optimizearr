"""Round 26, Batch A: the shared CSS and components (the phone toolbar, tab grids, filter rows, pills, button rows,
"Nothing to put back", the UTC card, numbers with separators, relative times, the grayed Turn on button)."""
import datetime, json, os, re, sys, tempfile, unittest
from unittest import mock

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import _testenv  # noqa: E402,F401  each test starts clean (tests/_testenv.py)
import arrtool as T  # noqa: E402
import service as S  # noqa: E402

CSS = S.CSS


class NothingToUndo(unittest.TestCase):
    def test_words(self):
        self.assertEqual(S.nothing_to_undo_words("leaving-soon", ["Nothing to do."]),
                         "Nothing to put back: this run changed only the collection, and the next sync rewrites it.")
        self.assertEqual(S.nothing_to_undo_words("plex-addedat", []),
                         "Nothing to put back: everything this run changed has changed again since, or is gone.")
        self.assertEqual(S.nothing_to_undo_words("plex-addedat", ["0 item(s) would be restored"]),
                         "Nothing to put back: 0 item(s) would be restored")

    def test_ls_undo_rows_keeps_only_what_an_undo_reverses(self):
        rows = [{"instance": "plex", "ls_op": "collection", "phase": "ok"},
                {"instance": "plex", "instance_name": "plex", "ls_op": "add", "key": "1", "phase": "ok"},
                {"instance": "plex", "instance_name": "plex", "ls_op": "remove", "key": "2", "phase": "error"}]
        adds, prom = T.ls_undo_rows(rows)
        self.assertEqual([r["key"] for r in adds], ["1"])
        self.assertEqual(prom, [])
        self.assertEqual(T.ls_undo_rows(rows[:1]), ([], []))

    def _journal(self, rows):
        d = tempfile.mkdtemp()
        p = os.path.join(d, "leaving-soon-20261202-101010.jsonl")
        with open(p, "w") as fh:
            fh.write("".join(json.dumps(r) + "\n" for r in rows))
        return p

    def test_collection_only_journal_gets_words_not_a_button(self):
        p = self._journal([{"instance": "plex", "ls_op": "collection", "phase": "ok"}])
        self.assertTrue(S.ls_journal_nothing(p))
        b = S.undo_button(os.path.basename(p), path=p)
        self.assertNotIn("<form", b)
        self.assertIn("Nothing left to undo: it changed only the collection.", b)

    def test_a_journal_with_adds_keeps_its_button(self):
        p = self._journal([{"instance": "plex", "instance_name": "plex", "ls_op": "add", "key": "9", "phase": "ok"}])
        self.assertFalse(S.ls_journal_nothing(p))
        with mock.patch.object(S, "PAGE_AUTH_FN", lambda: True):
            self.assertTrue(S.undo_button(os.path.basename(p), path=p).startswith("<form"))

    def test_unreadable_journal_keeps_the_button(self):
        self.assertFalse(S.ls_journal_nothing("/nonexistent/leaving-soon-20261202-101010.jsonl"))

    def test_info_flash_is_a_note_not_an_error(self):
        S.PAGE_FLASH.v, S.PAGE_FLASH.info = ("", ""), "Nothing to put back: x"
        try:
            h = S.page_flash_html("<main></main>")
        finally:
            S.PAGE_FLASH.v, S.PAGE_FLASH.info = ("", ""), ""
        self.assertIn("<section class=note id=msg role=status tabindex=-1>", h)
        self.assertNotIn("class=bad", h)
        self.assertIn("section.note{", CSS)


class Numbers(unittest.TestCase):
    def test_int_text(self):
        self.assertEqual(S.int_text(4860), "4,860")
        self.assertEqual(S.int_text(-1200), "-1,200")
        self.assertEqual(S.int_text(""), "")
        self.assertEqual(S.int_text(None), "")
        self.assertEqual(S.num_text(7.0), "7")       # the older helper is untouched

    def test_mb_words(self):
        self.assertEqual(T.mb_words(10000), "10 GB")
        self.assertEqual(T.mb_words(500), "500 MB")


class Times(unittest.TestCase):
    NOW = datetime.datetime(2026, 12, 15, 1, 0)

    def test_hours_under_two_days_then_calendar_days(self):
        self.assertEqual(S.rel_time(self.NOW - datetime.timedelta(hours=27), self.NOW), "27 h ago")
        # 50 h back from 01:00 is Dec 12 23:00: three calendar days back, as the date beside it says
        self.assertEqual(S.rel_time(self.NOW - datetime.timedelta(hours=50), self.NOW), "3 days ago")

    def test_when_rel_html_one_line(self):
        h = S.when_rel_html("2026-12-14T21:21:00", "2026-12-15T01:21:00")
        self.assertIn(">yesterday 21:21</time> · 4 h ago", h)


class Components(unittest.TestCase):
    def test_turn_on_off_is_a_grayed_button_with_no_form(self):
        h = S.turn_on_off_html(2)
        self.assertNotIn("<form", h)
        self.assertIn("disabled", h)
        self.assertIn("until the 2 staged changes", h)
        self.assertRegex(h, S.TURN_ON_OFF_RX)

    def test_verdict_counts_stay_whole(self):
        self.assertEqual(S._nw_join(["26 to decide", "3 <x>"]),
                         "<span class=nw><span class=vdot>· </span>26 to decide</span> <span class=nw><span class=vdot>· </span>3 &lt;x&gt;</span>")

    def test_zone_card(self):
        with mock.patch.object(S, "zone_is_utc", lambda: True):
            h = S.zone_card()
        self.assertIn("<section class=warn id=tz><h2>Times are in UTC</h2>", h)
        self.assertIn("<ol>", h)
        with mock.patch.object(S, "zone_is_utc", lambda: False):
            self.assertEqual(S.zone_card(), "")

    def test_sweep_held_is_amber(self):
        self.assertIn("p-find", S.sweep_pill("error", "held"))
        self.assertEqual(S.sweep_cls("error", "held"), "warn")
        self.assertIn("p-bad", S.sweep_pill("error", "error"))


class SharedCss(unittest.TestCase):
    def test_phone_toolbar_is_not_static(self):
        self.assertNotIn(".toolbar{position:static", CSS)

    def test_tab_grids(self):
        self.assertIn(":is(div.tabs,div.hub)", CSS)
        self.assertIn(".toolbar .tb:has(>:nth-child(7))", CSS)

    def test_filter_rows(self):
        self.assertIn("form.filters>a:not(.btn){display:inline-flex", CSS)
        self.assertIn("form.filters>input[type=search]{flex:1 1 100%}", CSS)

    def test_pills_wrap_and_button_rows(self):
        self.assertIn(".pill{white-space:normal", CSS)
        self.assertIn("div.btnrow{margin:6px 0 10px}", CSS)

    def test_odd_last_tile_spans(self):
        self.assertIn(":is(.tiles,.wtiles)>:last-child:nth-child(odd){grid-column:1/-1}", CSS)

    def test_tick_box_labels_hang(self):
        self.assertIn("label.wchoice:has(>input:first-child:is([type=radio],[type=checkbox]))", CSS)

    def test_flash_target_ring_only_on_focus(self):
        self.assertIn("section#msg:focus-visible", CSS)

    def test_btnrow_holding_a_form_is_a_div(self):
        # a <form> start tag closes an open <p>: a row of forms is a div
        self.assertNotRegex(S.WIZARD_OFFER, r"<p class=btnrow><form")
        self.assertIn("<div class=btnrow>", S.WIZARD_OFFER)


if __name__ == "__main__":
    unittest.main()
