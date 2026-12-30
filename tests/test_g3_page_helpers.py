"""1.0.8 test review M13 and M14: small page helpers with no test of their own: Leaving Soon's switch confirm text on a
corrupt config, the Torrent jobs switch list with no state or no login, "Saved at" words (clock given, so no day
change can fail it), list_text, the Status Disk tile (disk_left) and the severity pill. Offline."""
import datetime
import os
import re
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.dirname(HERE))
import _testenv  # noqa: E402,F401
import service as S  # noqa: E402

NOW = datetime.datetime(2026, 12, 16, 9, 0)


class LsEnableConfirm(unittest.TestCase):
    CORRUPT = (None, {}, [], {"leaving_soon": None}, {"leaving_soon": 5}, {"leaving_soon": "x"}, {"leaving_soon": []},
               {"leaving_soon": {"libraries": ["a", "b"]}}, {"leaving_soon": {"libraries": "x"}},
               {"leaving_soon": {"libraries": None, "grace_days": "x"}},
               {"leaving_soon": {"grace_days": -4}}, {"leaving_soon": {"grace_days": [1]}},
               {"leaving_soon": {"grace_days": True}},
               {"service": {"jobs": "x"}}, {"service": {"jobs": []}}, {"service": 5},
               {"service": {"jobs": {"leaving-soon": {"enabled": "yes", "every_hours": "x"}}}},
               {"service": {"jobs": {"leaving-soon": {"every_hours": -1, "at": "99:99"}}}},
               {"service": {"jobs": {"leaving-soon": 5}}})

    def test_every_corrupt_config_still_gives_a_page_body(self):
        for cfg in self.CORRUPT:
            for want in ("on", "off", None, "<x>", ""):
                t = S.ls_enable_confirm_text(want, cfg)
                self.assertIsInstance(t, str, (cfg, want))
                self.assertIn("<h2>Turn Leaving Soon ", t)
                self.assertNotIn("Traceback", t)
                self.assertNotIn("<x>", t)

    def test_on_and_off_are_told_apart_and_anything_but_on_is_off(self):
        self.assertIn("Turn Leaving Soon on?", S.ls_enable_confirm_text("on", {}))
        for want in ("off", None, "ON", "on ", "1", True):
            self.assertIn("Turn Leaving Soon off?", S.ls_enable_confirm_text(want, {}), repr(want))

    def test_it_names_the_libraries_escaped_and_the_grace_period(self):
        cfg = {"leaving_soon": {"libraries": {"<b>x</b>": {}, "movies": {}}, "grace_days": 14}}
        t = S.ls_enable_confirm_text("on", cfg)
        self.assertIn("&lt;b&gt;x&lt;/b&gt;, movies", t)
        self.assertNotIn("<b>x</b>", t)
        self.assertIn("After the grace period (14 days)", t)
        self.assertIn("After the grace period (14 days)",                       # none set: the default period
                      S.ls_enable_confirm_text("on", {"leaving_soon": {"grace_days": 0}}))

    def test_it_says_what_takes_a_title_out_again(self):
        """1.3.0 (F13-2): not "recently requested titles are left out", which no rule of the form sees to"""
        t = S.ls_enable_confirm_text("on", {})
        self.assertIn("A title that someone plays after it entered is taken out again at the next sync.", t)
        self.assertNotIn("request", t)
        self.assertIn("someone plays, or requests in Seerr, after it", S.ls_enable_confirm_text("on", {"seerr": {"url": "http://s"}}))

    def test_it_says_whether_the_job_is_on_and_never_says_it_wrote_anything_now(self):
        off = S.ls_enable_confirm_text("on", {})
        self.assertIn("it is off: turn it on on Settings → Schedule", off)
        self.assertIn("Nothing is changed by turning this on", off)
        on = S.ls_enable_confirm_text("on", {"service": {"jobs": {"leaving-soon": {"enabled": True}}}})
        self.assertIn("it is on, so its next run changes things", on)


class TorrentSwitchList(unittest.TestCase):
    def test_no_state_means_every_switch_off(self):
        for sw in (None, {}, {"unrelated": True}):
            h = S.torrent_switch_list(sw)
            self.assertEqual(h.count("<tr class=wswitch"), len(S.TORRENT_JOB_SWITCHES))
            self.assertEqual(h.count("<span class='pill p-mut'>Off</span>"), len(S.TORRENT_JOB_SWITCHES))
            self.assertNotIn("p-ok", h)
            self.assertNotIn("Turn off…", h)

    def test_on_flips_only_its_own_row_and_asks_to_turn_off(self):
        h = S.torrent_switch_list({S.TORRENT_JOB_SWITCHES[1]: True})
        self.assertEqual(h.count("<span class='pill p-ok'>On</span>"), 1)
        self.assertEqual(h.count("Turn off…"), 1)
        self.assertEqual(h.count("name='enabled' value='off'") + h.count("name=enabled value=off"), 1)

    def test_a_truthy_non_true_value_is_on_only_as_the_page_reads_it(self):
        # the page lists what the config holds; a stored string is not a switch that is on for the writer itself
        self.assertEqual(S.torrent_switch_list({S.TORRENT_JOB_SWITCHES[0]: 0}).count("p-ok"), 0)

    def test_without_a_login_there_are_no_forms_or_buttons(self):
        for sw in (None, {}, {S.TORRENT_JOB_SWITCHES[0]: True}):
            h = S.torrent_switch_list(sw, auth=False)
            self.assertNotIn("<form", h)
            self.assertNotIn("<button", h)
            self.assertEqual(h.count("<tr class=wswitch"), len(S.TORRENT_JOB_SWITCHES))

    def test_with_a_login_each_row_has_one_form_that_posts_to_the_config(self):
        h = S.torrent_switch_list({}, auth=True)
        self.assertNotIn("splitst", h)                                   # the jobs aren't known: nothing said

    def test_both_halves_of_a_torrent_job_are_on_one_line(self):
        """1.3.0 (F17-8)"""
        jobs = {"mover-pause": {"enabled": True}, "space-pause": {"enabled": False},
                "qbit-category": {"enabled": True, "apply": False}}
        h = S.torrent_switch_list({S.TORRENT_JOB_SWITCHES[1]: True}, jobs=jobs)
        said = [re.sub("<[^>]+>", "", x) for x in re.findall(r"<span class='mut splitst'>.*?</span>", h)]
        self.assertEqual(said, ["Switch off · job on. It changes things only with both on.",
                                "Switch on · job off. It changes things only with both on.",
                                "Switch off · job on, its apply tick off"])
        self.assertIn(">job on</a></span>", S.split_state_line(True, "mover-pause", jobs))
        self.assertIn("Removals off", S.split_state_line(False, "queue-clean", {"queue-clean": {}}, "Removals"))

    def test_the_forms_go_to_the_config(self):
        h = S.torrent_switch_list({}, auth=True)
        self.assertEqual(h.count("<form"), len(S.TORRENT_JOB_SWITCHES))
        self.assertIn(S.CONFIG_POST, h)


class SavedAt(unittest.TestCase):
    def test_today_other_day_and_unreadable(self):
        self.assertEqual(S.saved_at_words("2026-12-16T14:05:00", NOW), "Saved at 14:05")
        self.assertEqual(S.saved_at_words("2026-12-03T14:05:00", NOW), "Saved 3 Dec, 14:05")
        self.assertEqual(S.saved_at_words("2025-12-16T14:05:00", NOW), "Saved 16 Dec, 14:05")   # last year: not "today"
        for bad in ("", None, "junk", "2026-13-45T99:00:00", []):
            self.assertEqual(S.saved_at_words(bad, NOW), "", repr(bad))

    def test_the_default_clock_is_read_when_called(self):
        # "Saved at" on the same day, "Saved 3 Dec," on another: never an error, whichever side of midnight this is
        t = datetime.datetime.now().replace(microsecond=0).isoformat()
        self.assertTrue(S.saved_at_words(t).startswith("Saved "))


class SmallText(unittest.TestCase):
    def test_list_text(self):
        self.assertEqual(S.list_text(["a", None, "", "b"]), "a; b")
        self.assertEqual(S.list_text(("x",)), "x")
        self.assertEqual(S.list_text([1, 2]), "1; 2")
        for v in (None, "", 0, [], (), [None, ""]):
            self.assertEqual(S.list_text(v), "", repr(v))
        self.assertEqual(S.list_text("a; b"), "a; b")
        self.assertNotIn("[", S.list_text(["a", "b"]))

    def test_sev_pill(self):
        self.assertIn("p-bad", S.sev_pill_html("danger"))
        self.assertIn("p-warn", S.sev_pill_html("warn"))
        self.assertIn(">warning<", S.sev_pill_html("warn"))
        self.assertIn("p-mut", S.sev_pill_html("info"))
        self.assertIn("p-mut", S.sev_pill_html("warn", checking=True))                       # gray while its fix is checked
        self.assertIn(">note<", S.sev_pill_html(None))
        h = S.sev_pill_html("<img src=x>")
        self.assertNotIn("<img", h)
        self.assertIn("&lt;img", h)
        self.assertNotIn("'p-<", h)                                                          # an unknown value is not a class


class DiskLeft(unittest.TestCase):
    def test_nothing_to_say(self):
        for libs in (None, {}, {"a": {}}, {"a": {"free_now": None}}, {"a": {"free_now": "x"}}, {"a": {"free_now": []}}):
            self.assertIsNone(S.disk_left(libs), libs)

    def test_the_disk_that_fills_first_wins_over_the_one_with_least_free(self):
        libs = {"a": {"free_now": 5, "days_left": 100}, "b": {"free_now": 50, "days_left": 20},
                "c": {"free_now": 1, "days_left": None}}
        self.assertEqual(S.disk_left(libs), {"lib": "b", "free": 50, "days": 20})

    def test_with_no_forecast_the_least_free_space_and_no_days(self):
        libs = {"a": {"free_now": 5}, "b": {"free_now": 3}, "c": {"free_now": 9, "days_left": None}}
        self.assertEqual(S.disk_left(libs), {"lib": "b", "free": 3, "days": None})

    def test_ties_go_to_the_first_name_and_zero_days_counts(self):
        libs = {"b": {"free_now": 3, "days_left": 7}, "a": {"free_now": 9, "days_left": 7}}
        self.assertEqual(S.disk_left(libs)["lib"], "a")
        self.assertEqual(S.disk_left({"a": {"free_now": 0, "days_left": 0}, "b": {"free_now": 1, "days_left": 3}}),
                         {"lib": "a", "free": 0, "days": 0})
        self.assertEqual(S.disk_left({"a": {"free_now": 4}, "b": {"free_now": 4}})["lib"], "a")


if __name__ == "__main__":
    unittest.main()
