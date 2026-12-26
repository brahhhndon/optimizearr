"""Round 16, the action pages: each page and tab opens with a one-line plain answer, the long parts fold, and repeated
sentences are said once. These pin the structure, not the wording."""
import datetime, os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
import _testenv  # noqa: E402,F401  each test starts clean (tests/_testenv.py)
import service as S  # noqa: E402

SRC = _testenv.service_source()
LIBS = {"radarr": {"app": "radarr"}, "sonarr": {"app": "sonarr"}}


class PlainAnswers(unittest.TestCase):
    def test_answer_line_css_exists(self):
        self.assertIn("p.pans{", S.CSS)

    def test_upgrades_answer_and_table(self):
        insts = {"radarr": {"imports": 10, "counts": {"up": 4, "down": 1}},
                 "sonarr": {"imports": 5, "counts": {"up": 2}}}
        h = S.upgrades_summary_html({"days": 30}, insts, 0)
        self.assertTrue(h.startswith("<p class=pans>"))
        self.assertIn("<table class=usum>", h)                       # more than one library: the small table
        self.assertIn("Nothing for you to do", h)
        self.assertIn("Replaced with worse, or back and forth", S.upgrades_summary_html({"days": 30}, insts, 2))

    def test_search_answer(self):
        st = {"sweep": {"state": "running"}}
        act = {"libraries": {"radarr": {"searches": 50, "grabbed": 10}}}
        h = S.search_summary_html(st, act)
        self.assertIn("<p class=pans>", h)
        self.assertIn("1 in 5", h)

    def test_queue_answer_counts_each_group(self):
        by = {"needs_you": [{}], "fake": [{}, {}]}
        h = S.queue_summary_html({"normal": [{}], "delayed": []}, by, "report only", False, [])
        self.assertIn("<p class=pans>", h)
        self.assertIn("4 downloads", h)
        self.assertIn("<b class=ach>Nothing is downloading.</b>", S.queue_summary_html({}, {}, None, False, []))

    def test_storage_hogs_answer_links_free_up_space(self):
        h = S.storage_hogs_summary([{"size": 10e9, "codec": "x264"}, {"size": 5e9, "codec": "x265"}])
        self.assertIn("<p class=pans>", h)
        self.assertIn("href='/storage?view=space'", h)                              # 1.2.0: it has the Storage ideas links
        self.assertEqual(S.storage_hogs_summary([]), "")

    def test_title_verdict_and_movie_ring_gone(self):
        res = {"app": "radarr", "cutoff_score": 5600, "files": [{"score": 2700}], "upgrades": True}
        self.assertIn("<p class='pans tverdict'>", S.title_verdict_html(res))
        self.assertEqual(S.title_ladder_gauge(res), "")
        self.assertEqual(S.release_codec("Heat.1995.1080p.x265-GRP"), "x265")

    def test_why_not_answer_with_details_fold(self):
        t = {"verdict": "held", "targets": [{"queued": True}]}
        self.assertIn("<p class=pans>", S.why_not_sentence(t))
        self.assertNotIn("(held)", S.why_not_sentence(t))           # no bracketed verdict (7.1)
        self.assertIn("<details class=wndet><summary>Details", SRC)

    def test_find_none_is_a_sentence(self):
        h = S.find_none_words("Dune", ["Queue", "To fix"], False)
        self.assertIn("<b>Dune</b>", h)
        self.assertNotIn("Not on", h)

    def test_find_never_clears_a_title_the_audit_has_not_seen(self):
        """IMP-TITLE-5d"""
        h = S.find_none_words("Dune", ["Queue", "To fix"], False, known=False)
        self.assertNotIn("needs you", h)
        self.assertIn("isn't in the last library audit", h)
        now = datetime.datetime.now()
        counts = [("Queue", "/queue", 0)]
        self.assertIn("isn't in the last library audit", S.render_find("dune", [], counts, titles=([], 0), audit_at=now))
        hit = {"title": "Dune", "year": 2021, "lib": "radarr", "item": 1, "app": "radarr"}
        self.assertIn("needs you", S.render_find("dune", [], counts, titles=([hit], 1), audit_at=now))


class GiveUpAndSearch(unittest.TestCase):
    def test_give_up_offers_one_skip_button(self):
        t = {"instance": "radarr", "item": 5, "title": "Heat"}
        h = S.give_up_skip(t, "/search")
        self.assertIn("Skip 90 days", h)
        self.assertNotIn("Stop skipping", h)
        self.assertIn("skipped", S.give_up_skip(dict(t, snoozed=True), "/search"))

    def test_search_key_label_never_raw(self):
        self.assertNotIn("radarr:25:", S.search_key_label("radarr:25:"))


class Queue(unittest.TestCase):
    def test_import_confirm_has_a_title_and_undo(self):
        h = S.confirm_flat(S.import_confirm_text({"instance": "radarr", "title": "Heat"},
                                  "  IMPORT Heat.1995.mkv (9.1 GB, Bluray-1080p) -> Heat (1995)"))
        self.assertIn("<h2>", h)
        self.assertIn("Heat", h)
        self.assertIn("Undo", h)
        self.assertIn("<table", h)                                  # one row per file
        self.assertIn("<details", h)                                # import-as's own output folds


class LeavingSoon(unittest.TestCase):
    def test_staged_keep_shows_waiting_on_changes(self):
        h = S.ls_keep_cell("radarr", {"id": 5, "title": "Heat"}, LIBS, None, {"radarr:5"})
        self.assertIn("href='/changes'", h)
        self.assertNotIn("<form", h)

    def test_rules_fold_one_line_each(self):
        h = S.ls_rules_section({"radarr": {"watched_more_than_days": 365}})
        self.assertIn("<details class=lsrules>", h)
        self.assertIn("<ul class=lsr>", h)

    def test_days_in_words(self):
        self.assertNotIn(" d", S.ls_days_text("730 d"))

    def test_nothing_past_grace_is_one_quiet_line(self):
        d = {"enabled": True, "delete": {"enabled": False}, "last_run": {"libraries": []}}
        h = S.render_ls_past_grace(d, LIBS)
        self.assertIn("Turn delete on…", h)
        self.assertNotIn("amber", h)

    def test_answer_line(self):
        d = {"enabled": True, "last_run": {"libraries": [{"instance": "radarr",
                                                          "in": [{"title": "Gravity", "deadline": 1.8e9}]}]}}
        h = S.ls_summary_html(d)
        self.assertIn("<p class=pans>", h)
        self.assertIn("Gravity", h)


class Storage(unittest.TestCase):
    def test_disk_without_totals_is_one_line(self):
        h = S.render_disk([{"location": "/data", "free": 5e11}])
        self.assertIn("class='mut diskline'", h)
        self.assertNotIn("<table", h)

    def test_copies_kept_names_what_stays(self):
        old = S.COPIES_KEPT_FN
        S.COPIES_KEPT_FN = lambda i, it, f: {"frees": 10e9}
        try:
            h = S.copies_kept_html({"instance": "radarr", "item": 1, "file": 2}, live=[["radarr-4k", "Bluray-2160p", 61e9]])
            # the other libraries couldn't be read: no copy is called kept
            self.assertNotIn("Keeps:", S.copies_kept_html({"instance": "radarr", "item": 1, "file": 2}))
        finally:
            S.COPIES_KEPT_FN = old
        self.assertIn("Keeps:", h)
        self.assertIn("radarr-4k", h)

    def test_storage_ideas_say_the_torrent_note_once(self):
        fix = f"Remove it. No Remove… button: qBittorrent's buttons are off. Turn them on at {S.QBIT_SWITCH_WHERE}."
        items = [{"area": "torrents", "fix": fix, "detail": "4.0 GB"}, {"area": "torrents", "fix": fix, "detail": ""}]
        h, out = S.storage_ideas_head(items, items)
        self.assertEqual(h.count("tbtnoff"), 1)
        self.assertTrue(all(S.QBIT_SWITCH_WHERE not in i["fix"] for i in out))

    def test_quarantine_and_integrity_words(self):
        # round 26 (G8): a calm card, the config-file route in its fold
        self.assertIn("<h2>No quarantine yet</h2>", SRC)
        self.assertIn("(or <code>quarantine.roots</code> in the config file)", SRC)


class NamingAndUndo(unittest.TestCase):
    def test_naming_example_is_a_file_name(self):
        n = S.naming_example("{Movie CleanTitle} {(Release Year)} {[Quality Full]}{[Mediainfo VideoCodec]}"
                             "{-Release Group}")
        self.assertTrue(n.endswith(".mkv"))
        self.assertNotIn("{", n)

    def test_naming_example_table_and_tokens_fold(self):
        h = S.naming_example_html({"standardMovieFormat": ["{Movie CleanTitle} {Quality Full}",
                                                           "{Movie CleanTitle} {[Mediainfo VideoCodec]}"]})
        self.assertIn("<table class=nex>", h)
        self.assertIn("The naming formats, token by token", SRC)

    def test_pilot_confirm_lists_files(self):
        st = {"order": [{"instance": "radarr", "title": "Heat"}]}
        h = S.naming_confirm_text("rename-pilot", st, {"i": 0, "files": [{"old": "a.mkv", "new": "b.mkv"}]})
        self.assertIn("<table class=tfiles>", h)
        self.assertNotIn("Backups page", h)

    def test_undo_from_activity_returns_there(self):
        self.assertIn("/activity", S.UNDO_EXTRA_BACKS)

    def test_backups_lead_has_no_jargon(self):
        self.assertNotIn("(<b>pre-apply</b>)", SRC)

    def test_title_keep_lands_back_with_a_link_to_changes(self):
        self.assertIn("changes_review", S.FLASH_FIXES)


if __name__ == "__main__":
    unittest.main()
