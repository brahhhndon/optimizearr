"""1.1.2 batch G, item 5: Settings. Managed → Read only → Managed keeps an anime library's own language guards and
codec rules; a Schedule save names only the jobs that changed and the pace field with its values, and comes back to
the upgrade search's row; a failed save never shows "Saved at"; a save's message is the page's #msg anchor.
Offline, made-up names. Run: python3 -m unittest tests.test_r112_g_settings"""
import collections, os, sys, unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.dirname(HERE))
import _testenv  # noqa: E402,F401
import service as S  # noqa: E402


class AnimeRoundTrip(unittest.TestCase):
    def cfg(self, feats=None):
        i = {"app": "sonarr", "url": "http://x:8989", "mode": "tiered", "ladder": "tv"}
        if feats is not None:
            i["features"] = collections.OrderedDict(feats)
        return {"instances": {"sonarr-anime": i}}

    def test_managed_read_only_managed_keeps_the_owners_choice(self):
        c = self.cfg({"language_guards": True, "codec_rules": True})
        S.set_library_mode(c, "sonarr-anime", "protect", None)
        S.set_library_mode(c, "sonarr-anime", "tiered", "tv")
        f = c["instances"]["sonarr-anime"]["features"]
        self.assertIs(f["language_guards"], True)
        self.assertIs(f["codec_rules"], True)

    def test_first_time_managed_gets_the_anime_rule(self):
        c = self.cfg()
        c["instances"]["sonarr-anime"]["mode"] = "protect"
        S.set_library_mode(c, "sonarr-anime", "addon", None)
        f = c["instances"]["sonarr-anime"]["features"]
        self.assertIs(f["language_guards"], False)
        self.assertIs(f["codec_rules"], False)


class ScheduleWords(unittest.TestCase):
    def test_pace_field_by_name_and_value(self):
        self.assertEqual(S.schedule_saved_words({"sweep": {"max_searches_per_day": 30}},
                                                {"sweep": {"max_searches_per_day": 40}}),
                         ["Upgrade search: searches a day 30 → 40"])
        self.assertEqual(S.schedule_changed_job({"sweep": {"max_searches_per_day": 30}},
                                                {"sweep": {"max_searches_per_day": 40}}), "sweep")

    def test_a_job_written_differently_is_not_named(self):
        before = {"service": {"jobs": {"audit": {"at": "05:00"}}}}
        after = {"service": {"jobs": {"audit": {"at": "05:00", "apply": False}}}}
        self.assertEqual(S.schedule_saved_words(before, after), [])
        self.assertIsNone(S.schedule_changed_job(before, after))


class SaveMessages(unittest.TestCase):
    def test_failed_save_shows_no_saved_at_and_the_message_is_the_anchor(self):
        view = {"card_saved": {"general": "2026-12-21T05:27:00"}}
        bad = S.render_settings([], True, err="refused: x", tab="general", view=view)
        self.assertNotIn("cardsaved", bad)
        ok = S.render_settings([], True, msg="Saved.", tab="general", view=view)
        self.assertIn("<section class=ok id=msg role=status tabindex=-1>", ok)
        self.assertIn("<p>Saved.</p>", ok)


if __name__ == "__main__":
    unittest.main()
