"""1.1.2 fix batch F: one true answer on Changes. Queued is not running, a failed plan names its cause, a failed Apply
has one wording, the confirm names libraries the last Apps check couldn't read, Explain adds your own formats.
    python3 -m unittest tests.test_r112_f_words"""
import os, sys, unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.dirname(HERE))
import _testenv  # noqa: E402,F401  each test starts clean (tests/_testenv.py)
import service as S  # noqa: E402


class Waiting(unittest.TestCase):
    def test_queued_is_not_running(self):
        w = S.plan_wait_words({"ahead": 2, "running": "Audit", "since": None})
        self.assertIn("waiting", w)
        self.assertIn("Audit", w)
        self.assertNotIn("Planning…", w)


class FailedPlan(unittest.TestCase):
    def test_the_libraries_it_couldnt_read_come_first(self):
        pl = {"rc": 2, "log": ["note: configured but not reachable: radarr (timed out), sonarr (HTTP 401 Unauthorized)"],
              "summary": "STOP: nothing reachable"}
        text, extra = S.plan_failed_answer(pl)
        self.assertTrue(text.startswith("The plan couldn't read radarr (it didn't answer) or sonarr (its key was "
                                        "refused)"), text)
        self.assertIn("href='/apps'", extra)
        self.assertIn("href='/settings?tab=keys'", extra)

    def test_no_made_up_cause(self):
        self.assertEqual(S.unread_reason("something odd"), "it couldn't be read")
        self.assertEqual(S.unread_reason("HTTP 503 Service Unavailable"), "it answered HTTP 503")


class FailedApply(unittest.TestCase):
    def test_a_lost_answer_may_or_may_not_have_gone_through(self):
        ap = {"at": "2026-12-20T03:00:00", "rc": 1,
              "summary": "APPLY FAILED: radarr: PUT /customformat/12: timed out"}
        w = S.apply_failed_words(ap, when="3 h ago")[0]
        self.assertIn("may or may not have gone through", w)
        self.assertIn("Run plan again: it shows what is still different.", w)
        # 1.1.8: an answer cut short is unknown too, never "returned an error"
        ap["summary"] = "APPLY FAILED: radarr: PUT /customformat/12: the answer is cut short or can't be read: '{\"id'"
        self.assertIn("may or may not have gone through", S.apply_failed_words(ap, when="3 h ago")[0])

    def test_an_apply_stopped_part_way_names_no_library_and_leaves_no_hole(self):
        ap = {"at": "2026-12-20T03:00:00", "rc": 143, "summary":
              "STOP: ended by SIGTERM part-way through the apply: plan and apply again, or restore with: python3 x"}
        w = S.apply_failed_words(ap, when="3 h ago")[0]
        self.assertIn("What was changed before the error is still in Radarr/Sonarr. Run plan again", w)
        self.assertNotIn("python3", w)
        self.assertIsNone(S.apply_failed_words(dict(ap, summary="STOP: ended by SIGTERM before anything was written. "
                                                                "Nothing was applied.")))

    def test_a_5xx_points_to_the_apps_log(self):
        ap = {"at": "2026-12-20T03:00:00", "rc": 1,
              "summary": "APPLY FAILED: sonarr: PUT /qualityprofile/1: HTTP 502"}
        w = S.apply_failed_words(ap, when="3 h ago")[0]
        self.assertIn("Read the log in Sonarr (System → Logs)", w)


class Health(unittest.TestCase):
    FLEET = {"instances": {"radarr": {"app": "radarr", "version": "9.0.0"}, "sonarr": {"app": "sonarr",
                                                                                      "version": "4.0.1"}},
             "unreachable": ["sonarr"], "connect_errors": {"sonarr": "timed out"}}

    def test_unread_and_untested_libraries(self):
        h = S.changes_lib_health(self.FLEET)
        self.assertEqual(h["sonarr"][0], "unread")
        self.assertEqual(h["radarr"][0], "untested")
        self.assertIn("sonarr", S.lib_health_note("sonarr", h))
        self.assertEqual(S.lib_health_note("radarr-4k", h), "")


class Explain(unittest.TestCase):
    def test_your_own_formats_are_added_in_words(self):
        w = S.explain_kept_words({"kept": {"1080": 300}})
        self.assertIn("+300", w)
        self.assertIn("1080", w)
        self.assertEqual(S.explain_kept_words({"kept": {}}), "")


class Overrides(unittest.TestCase):
    def test_each_override_is_a_row_with_change_and_remove(self):
        h = S.override_rows_html({"radarr": {"av1": -750}}, [], ["radarr"])
        self.assertIn("class=ovlist", h)
        self.assertIn("Remove", h)
        self.assertIn("Change", h)
        self.assertNotIn("<script", h)


class HealthEscaped(unittest.TestCase):
    def test_an_unread_library_name_is_escaped(self):
        h = {"<b>x": ("unread", "<b>x (it didn't answer)")}
        self.assertNotIn("<b>x", S.lib_health_note("<b>x", h))
        self.assertIn("&lt;b&gt;x", S.lib_health_note("<b>x", h))


if __name__ == "__main__":
    unittest.main()
