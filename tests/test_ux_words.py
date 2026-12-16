"""The page's words: one name per thing, plain dates and sizes, readable pickers, the glossary and links to forms."""
import datetime
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import _testenv  # noqa: E402,F401
import service as S  # noqa: E402


class Modes(unittest.TestCase):
    def test_one_name_per_mode(self):
        self.assertEqual(S.mode_words("protect"), "Read only")
        self.assertEqual(S.mode_words("tiered", "standard"), "Managed")
        self.assertEqual(S.mode_words("addon"), "Language guards only")
        self.assertEqual(S.mode_words("ladder"), "Managed, own ladder")
        self.assertEqual(S.mode_words(None), "not in the config")
        self.assertEqual(S.mode_words("addon", None, "uhd"), "Managed (4K)")
        self.assertEqual(S.mode_words("addon", None, "anime"), "Managed (anime)")
        for w in ("Read only", "Managed", "Language guards only", "Managed (4K)", "Managed (anime)"):
            self.assertIn(f"<dt>{w}</dt>", S.MODE_HELP)
        self.assertIn("Two things are set in the config file only: a ladder of the library's own, and score changes "
                      "for one library", S.MODE_HELP.replace("&#x27;", "'"))


class Times(unittest.TestCase):
    NOW = datetime.datetime(2026, 12, 9, 13, 0)

    def test_relative_and_short_times(self):
        ago = lambda **k: self.NOW - datetime.timedelta(**k)  # noqa: E731
        self.assertEqual(S.rel_time(ago(hours=3), self.NOW), "3 h ago")
        self.assertEqual(S.rel_time(ago(hours=30), self.NOW), "30 h ago")       # A15: hours under 48 h
        self.assertEqual(S.rel_time(ago(hours=50), self.NOW), "2 days ago")
        self.assertEqual(S.short_when(ago(hours=1), self.NOW), "today 12:00")
        self.assertEqual(S.short_when(datetime.datetime(2026, 12, 8, 4, 7), self.NOW), "yesterday 04:07")
        self.assertEqual(S.short_when(datetime.datetime(2026, 11, 20, 4, 7), self.NOW), "Nov 20 04:07")
        self.assertEqual(S.short_when(datetime.datetime(2025, 11, 20, 4, 7), self.NOW), "Nov 20 2025 04:07")
        self.assertEqual(S.day_label("2026-11-20", self.NOW), "Nov 20")
        self.assertEqual(S.day_label("junk"), "junk")
        self.assertNotIn(">12-08", S.when_cell("2026-12-08T12:50:00", self.NOW))

    def test_weeks(self):
        self.assertEqual(S.weeks_text(7), "about 1 week")
        self.assertEqual(S.weeks_text(21), "about 3 weeks")
        self.assertEqual(S.weeks_text(2), "under a week")
        self.assertEqual(S.weeks_text("x"), "")


class Sizes(unittest.TestCase):
    def test_units_and_no_trailing_zero(self):
        nb = " "
        self.assertEqual(S.size_text(7.9e12), f"7.9{nb}TB")
        self.assertEqual(S.size_text(5.4e9), f"5.4{nb}GB")
        self.assertEqual(S.size_text(4.0e9), f"4{nb}GB")
        self.assertEqual(S.size_delta(-6.4e9), f"6.4{nb}GB smaller")
        self.assertEqual(S.size_delta(1.2e9), f"1.2{nb}GB bigger")
        self.assertEqual(S.size_delta(1e6), "same size")
        self.assertEqual(S.signed(-1900), "−1,900")
        self.assertEqual(S.signed(300), "+300")
        self.assertEqual(S.num_text(9463.0), "9463")


class Pickers(unittest.TestCase):
    def test_ranks_best_first_with_scores(self):
        html = S.tier_options(["t1", "prof", "lq", "none"], "prof")
        self.assertIn("<option value='prof' selected>x265 Prof · ", html)        # the score, not a rank number
        self.assertLess(html.index("x265 Prof"), html.index("x264 Tier 1"))
        self.assertLess(html.index("x264 Tier 1"), html.index("LQ, blocked"))
        self.assertEqual(S.tier_word("prof"), "x265 Prof")

    def test_formats_grouped_in_words(self):
        html = S.score_key_options(["legacy264lo", "prof", "hdr_block", "made_up_key"])
        self.assertIn("<optgroup label='Ranks'><option value='prof'>x265 Prof · 5,200</option>", html)  # its default
        self.assertIn("<option value='legacy264lo'>Legacy import x264 (low bitrate, LEGACY264LO) · 1,050</option>", html)
        self.assertIn("<optgroup label='Other'><option value='made_up_key'>Made up key</option>", html)
        self.assertEqual(S.decision_word("require_x264_text"), "Require x264 in the name")
        self.assertIn("What does each decision do?", S.decision_help())

    def test_filter_values_in_words(self):
        bar = S.filter_bar("/mismatches", {"kind": "name_lacks_group"}, {"radarr"}, ["name_lacks_group"], "cause")
        self.assertIn("<option value='name_lacks_group' selected>Name lacks the release group</option>", bar)
        self.assertEqual(S.filter_word("needs_you"), "Needs you")


class WhatIf(unittest.TestCase):
    def test_no_data_offers_the_audit_not_stage(self):
        r = {"moves": [], "notes": [], "instances": {}, "files_at": None, "grabs_at": None}
        html = S.render_whatif(r, ["prof", "t1"], "Grp", "t1")
        self.assertNotIn("Stage this move", html)
        self.assertIn("Run the library audit", html)
        self.assertIn("<datalist id=wgroups>", html)

    def test_cross_codec_warning(self):
        grabs = [{"name": f"T{i}.2020.1080p.BluRay.x265-Grp", "title": "T", "score_from": 1, "score_to": 2,
                  "from": "a", "to": "b"} for i in range(4)]
        r = {"moves": [], "notes": [], "files_at": "2026-12-09T04:00:00", "grabs_at": None,
             "instances": {"radarr": {"counts": {"files_up": 0, "files_down": 0, "files_checked": 0, "grabs_up": 4,
                                                 "grabs_down": 0, "grabs_checked": 4}, "files": [], "grabs": grabs}}}
        html = S.render_whatif(r, ["prof", "t1"], "Grp", "t1")
        self.assertIn("Most of this group's files and recent grabs are x265", html)
        self.assertIn("Stage this move", html)
        self.assertNotIn("Most of this group", S.render_whatif(r, ["prof", "t1"], "Grp", "prof"))


class Forms(unittest.TestCase):
    def test_not_set_up_pages_link_the_form_and_fold_the_file(self):
        for kind, name in (("qbit", "qBittorrent"), ("sab", "SABnzbd"), ("plex", "Plex")):
            snip = S.setup_snippet(kind)
            self.assertIn(f"Set up {name} on <a href='/settings?tab=integrations&amp;open={kind}#int-{kind}'>", snip)
            self.assertIn("<summary>Config file details</summary>", snip)
        self.assertNotIn("Rename to", S.setup_snippet("qbit"))
        self.assertNotIn("the block to add", S.setup_snippet("sab"))

    def test_leaving_soon_never_says_never_deleted_next_to_delete(self):
        html = S.render_leaving_soon({"enabled": True, "job": {}, "grace_days": 14})
        self.assertNotIn("Nothing is ever deleted", html)
        self.assertIn("Nothing is deleted while Delete is off", html)
        self.assertIn("Everyone who uses that media server sees the collection", html)


if __name__ == "__main__":
    unittest.main()
