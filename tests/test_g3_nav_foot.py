"""1.0.8 test review (page_chrome note): the sidebar's foot (upgrade search state, Report only, free space) is tested
where it is drawn (nav_foot, a table) and where its numbers come from (nav_foot_state: the sweep state, the stop file,
the Report only setting). The older chrome test strips "foot" before it compares; this is the foot's own check. Offline."""
import os
import sys
import unittest
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.dirname(HERE))
import _testenv  # noqa: E402,F401
import service as S  # noqa: E402
import test_container as C  # noqa: E402


class NavFootHtml(unittest.TestCase):
    def test_nothing_to_show(self):
        for foot in (None, {}, [], "x", 5, {"sweep": "", "other": 1}):
            self.assertEqual(S.nav_foot(foot), "", foot)

    def test_sweep_words_and_dots(self):
        for word, dot in (("off", ""), ("running", "ok"), ("error", "bad"), ("stopping", "warn"), ("idle", "")):
            h = S.nav_foot({"sweep": word})
            self.assertIn(f"Upgrade search: {word}</a>", h)
            self.assertIn(f"<i class='dot {dot}'", h)

    def test_report_only_on_is_marked_amber_with_a_word(self):
        on, off = S.nav_foot({"report_only": True}), S.nav_foot({"report_only": False})
        self.assertIn("Pause all changes: on", on)
        self.assertIn("class=ron", on)
        self.assertIn("dot warn", on)
        self.assertIn("Pause all changes: off", off)
        self.assertNotIn("ron", off)
        self.assertNotIn("dot warn", off)
        self.assertIn("Pause all changes: off", S.nav_foot({"report_only": None}))               # not a switch that is on

    def test_disk_row_forecast_only_when_soon(self):
        h = S.nav_foot({"disk": {"lib": "a", "free": 5e12, "days": None}})
        self.assertIn("Disk: ", h)
        self.assertNotIn("left", h)
        self.assertNotIn("dot warn", h)
        h = S.nav_foot({"disk": {"lib": "a", "free": 5e12, "days": 20}})
        self.assertIn("left", h)
        self.assertIn("dot warn", h)
        h = S.nav_foot({"disk": {"lib": "a", "free": 5e12, "days": S.DISK_SOON_DAYS}})
        self.assertNotIn("dot warn", h)                                                  # the limit itself is not "soon"
        for junk in ({"free": "x"}, {"free": None}, "x", 5, []):
            self.assertNotIn("Disk:", S.nav_foot({"sweep": "off", "disk": junk}), junk)

    def test_values_are_escaped(self):
        h = S.nav_foot({"sweep": "<img src=x>"})
        self.assertNotIn("<img", h)


class NavFootState(C.ServiceBase):
    def foot(self, svc):
        return svc.nav_state()["badges"]["foot"]

    def test_the_sweep_word_follows_the_service(self):
        svc = self.service(jobs={})
        svc.sweep["enabled"] = False
        self.assertEqual(self.foot(svc)["sweep"], "off")
        svc.sweep["enabled"], svc.sweep["state"] = True, "running"
        self.assertEqual(self.foot(svc)["sweep"], "running")
        svc.sweep["state"] = "error"
        self.assertEqual(self.foot(svc)["sweep"], "error")
        os.makedirs(os.path.dirname(svc.stop_file), exist_ok=True)
        with open(svc.stop_file, "w"):
            pass
        self.addCleanup(lambda: os.path.exists(svc.stop_file) and os.remove(svc.stop_file))
        self.assertEqual(self.foot(svc)["sweep"], "stopping")                             # the stop file wins

    def test_report_only_follows_the_setting_and_a_failing_read_leaves_it_out(self):
        svc = self.service(jobs={})
        with mock.patch.object(svc, "report_only_on", return_value=True):
            self.assertIs(self.foot(svc)["report_only"], True)
        with mock.patch.object(svc, "report_only_on", return_value=False):
            self.assertIs(self.foot(svc)["report_only"], False)
        with mock.patch.object(svc, "report_only_on", side_effect=OSError("config unreadable")):
            self.assertNotIn("report_only", self.foot(svc))                               # no row, and no error page

    def test_disk_row_comes_from_trends_and_a_failing_read_is_left_out(self):
        svc = self.service(jobs={})
        with mock.patch.object(S, "trends", return_value=({"a": {"free_now": 5e12, "days_left": 30}}, [])):
            svc._nav_disk = None
            self.assertEqual(self.foot(svc)["disk"], {"lib": "a", "free": 5e12, "days": 30})
        svc._nav_disk = None
        with mock.patch.object(S, "trends", side_effect=ValueError("bad history")):
            self.assertNotIn("disk", self.foot(svc))


if __name__ == "__main__":
    unittest.main()
