"""1.3.0, the pages of the lists that only read: To fix's Had a better copy before and Shows still downloading that nobody
watches (M2-5, I5-3), the day, the reason and the second look of a Keep or Efficient choice (M2-6), the requested titles on
Free up space (I5-5), and Report only's reminder (I5-6), which never turns a writer on. Offline.
Run: python3 -m unittest discover -s tests -v"""
import datetime, json, os, sys, unittest
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.dirname(HERE))
import _testenv  # noqa: E402,F401  each test starts clean (tests/_testenv.py)
import arrtool as T  # noqa: E402
import service as S  # noqa: E402
import test_overlay_stage as OS_  # noqa: E402
import test_p7_settings_ui as P7  # noqa: E402
from test_fixhub import wj  # noqa: E402
from test_free_space import words  # noqa: E402

GB = 10 ** 9


class Rows(OS_.Base):
    def rows(self, area):
        return [i for i in self.svc.fix_items() if i["area"] == area]

    def test_a_better_copy_before_is_a_suggestion(self):
        wj(self.sd, "upgrades.json", {"at": "2026-12-06T04:00:00", "instances": {"sonarr": {"app": "sonarr", "imports": 1, "counts": {}, "worse": [
            {"key": 5, "title": "Harbor S01E02", "item": 42, "season": 1, "until": "2026-11-02", "best": "best.mkv", "best_score": 3700,
             "now": "now.mkv", "now_score": 900}, 7]}}})
        (r,) = self.rows("worse")
        self.assertIn("had best.mkv (scores 3,700 today)", r["detail"])
        self.assertIn("now now.mkv (scores 900)", r["detail"])
        self.assertIn("42", r["link"])
        self.assertEqual(S.FIX_TAB_OF["worse"], "suggestions")
        self.assertIsNone(r["cmd"])
        self.assertFalse(r.get("acts"))                                   # it only shows

    def test_a_show_nobody_watches(self):
        idle = lambda **k: dict({"instance": "sonarr", "id": 42, "title": "Harbor", "year": 2012, "bytes": 71 * GB, "files": 9, "last": None,     # noqa: E731
                                 "never": False, "next": "2027-01-04"}, **k)
        for r, said in ((idle(), "no play known since Feb 1"), (idle(never=True), "never played"),
                        (idle(last=int(datetime.datetime(2026, 3, 1, 12).timestamp())), "last played")):
            wj(self.sd, "watch-audit.json", {"at": "2026-12-06T04:00:00", "rows": [], "quiet": {"why": "", "since": "2026-02-01", "idle": [r, None]}})
            (i,) = self.rows("idle")
            self.assertIn("71 GB in the last 90 days (9 files)", words(i["detail"]))
            self.assertRegex(i["detail"], r"next episode Jan 4( 2027)?$")
            self.assertIn(said, i["detail"])
            self.assertEqual("never" in i["detail"], r["never"])
            self.assertFalse(i.get("acts"))
        self.assertTrue({"worse", "idle"} <= S.FIX_ALERTED)               # no new alert after an update


class Choices(OS_.Base):
    """M2-6"""
    def setUp(self):
        super().setUp()
        f = lambda i, prof, **k: dict({"item": i, "title": f"Show {i}", "year": 2001, "tvdbId": i, "profile": prof, "codec": "x264",      # noqa: E731
                                       "group": "G", "size": GB, "season": 1, "added": "2020-01-01T00:00:00Z"}, **k)
        OS_.snap(self.sd, {"sonarr": [f(1, "1080p · Keep"), f(2, "1080p · Keep"), f(3, "1080p · Efficient"), f(4, "1080p")]})
        wj(self.sd, "watch-audit.json", {"at": "2026-12-06T04:00:00", "rows": [], "quiet": {"looks": {"sonarr": {
            "1": {"plays": 0, "last": None, "quiet": "since"}, "3": {"plays": 6, "last": 1}}}}})

    def test_the_day_and_the_reason_are_kept(self):
        self.svc.stage_bulk("Keep", ["sonarr|4"], note="  the  good \n audio ")
        (e,) = self.svc.pending_edits()
        today = f"{self.svc.clock():%Y-%m-%d}"
        self.assertEqual((e["since"], e["note"]), (today, "the good audio"))
        ov = self.svc.materialize_overlay([e])
        self.assertEqual(dict(ov["instances"]["sonarr"]["variants"]["Keep"][-1]),
                         {"title": "Show 4", "year": 2001, "tvdbId": 4, "since": today, "note": "the good audio"})
        self.svc.stage_bulk("Keep", ["sonarr|4"])
        self.assertNotIn("note", self.svc.pending_edits()[0])
        with self.assertRaises(ValueError):
            self.svc.stage_bulk("Keep", ["sonarr|4"], note="x" * 101)

    def test_an_entry_from_before_gets_no_day(self):
        e = {"kind": "overlay", "instance": "sonarr", "variant": "Keep", "title": "Old", "year": 1999, "id_key": "tvdbId", "id": 9, "key": "tvdbId:9"}
        self.assertEqual(list(self.svc.materialize_overlay([e])["instances"]["sonarr"]["variants"]["Keep"][-1]), ["title", "year", "tvdbId"])

    def test_the_filter(self):
        v = self.svc.styles_view("sonarr", "Keep", look=True)
        self.assertEqual([r["title"] for r in v["rows"]], ["Show 1"])
        w = words(S.render_styles(v))
        self.assertIn("no play in the known watch history", w)
        self.assertNotIn("never played", w)
        self.assertEqual(self.svc.styles_view("sonarr", "Keep")["total"], 2)
        (r,) = self.svc.styles_view("sonarr", "Efficient", look=True)["rows"]
        self.assertEqual(r["looks"], ["played 6 times, and small on purpose"])

    def test_a_replaced_file_needs_a_known_day_and_a_movie(self):
        e = {"since": "2026-05-01"}
        self.assertEqual(len(S.style_looks("radarr", "Keep", "2026-05-02", e, None)), 1)
        for app, style, came, ent in (("radarr", "Keep", "2026-05-01", e), ("radarr", "Keep", "2026-05-02", {}), ("sonarr", "Keep", "2026-05-02", e),
                                      ("radarr", "Efficient", "2026-05-02", e), ("radarr", "Keep", "2026-05-02", {"since": "soon"}),
                                      ("radarr", "Keep", "", e)):
            self.assertEqual(S.style_looks(app, style, came, ent, None), [], (app, style, came, ent))

    def test_the_page_has_the_reason_field_and_shows_what_it_kept(self):
        ov = self.live_overlay()
        ov["instances"].setdefault("sonarr", {}).setdefault("variants", {})["Keep"] = [
            {"title": "Show 1", "year": 2001, "tvdbId": 1, "since": "2026-05-01", "note": "<b>x</b>"}]
        with open(self.svc.overlay_path, "w") as fh:
            json.dump(ov, fh)
        h = S.render_styles(self.svc.styles_view("sonarr", "Keep"))
        self.assertIn("name=note", h)
        self.assertIn("&lt;b&gt;x&lt;/b&gt;", h)
        self.assertNotIn("<b>x</b>", h)


class Asked(unittest.TestCase):
    """I5-5"""
    def test_the_line(self):
        q = lambda **k: {"why": "", "asked": dict({"titles": 3, "bytes": 40 * GB, "unsure": 2, "why": ""}, **k)}                     # noqa: E731
        w = words(S.asked_never_played_html(q()))
        self.assertIn("3 requested titles, 40 GB, have never been played.", w)
        self.assertIn("2 more can't be told", w)
        self.assertIn("/leaving-soon#rules", S.asked_never_played_html(q()))
        self.assertIn("1 requested title, 40 GB, has never", words(S.asked_never_played_html(q(titles=1, unsure=1))))
        self.assertIn("Seerr wasn't read", words(S.asked_never_played_html(q(why="HTTP 500"))))
        for none in (None, {}, {"why": "too young"}, q(why="off"), q(titles=0, unsure=0)):
            self.assertEqual(S.asked_never_played_html(none), "")


class Reminder(P7.ReportOnlyPages):
    """I5-6. The inherited tests are its base's: this class only borrows the server"""
    test_on_is_plain_off_is_a_danger_confirm = None

    def test_the_day_is_checked(self):
        for bad in ("2027-02-30", "soon", 5, "2027-1-1"):
            self.assertTrue(T.report_only_conf_errors({"report_only": {"enabled": True, "until": bad}}), bad)
        self.assertEqual(T.report_only_conf_errors({"report_only": {"enabled": True, "until": "2027-01-31"}}), [])
        with self.assertRaises(ValueError):
            S.report_only_mutation({"enabled": "on", "until": "soon"}, {})

    def test_the_form_the_banner_and_the_way_back(self):
        self.go()
        ck = self.set_password()
        on = {"section": "report_only", "enabled": "on", "until": "2099-01-31"}
        page = self.req("POST", S.CONFIG_POST, self.html(ck), on)[1].decode()
        self.assertIn("never turns a writer back on", page)
        self.req("POST", S.CONFIG_POST, self.html(ck), dict(on, confirmed="1"))
        self.assertEqual(self.live()["report_only"], {"enabled": True, "until": "2099-01-31"})
        self.assertIn("You asked to be reminded on Jan 31 2099.", self.req("GET", "/", self.html(ck))[1].decode())
        tab = self.req("GET", "/settings?tab=general", self.html(ck))[1].decode()
        self.assertIn("value='2099-01-31'", tab)
        self.assertIn("Save the reminder…", tab)
        mut, _ = S.report_only_mutation({"enabled": "off", "until": "2099-01-31"}, {})
        c = self.live()
        mut(c)
        self.assertEqual(c["report_only"], {"enabled": False})

    def test_one_notice_on_the_day_and_nothing_is_turned_on(self):
        self.go()
        got = []
        self.svc.alert = lambda key, msg, **k: got.append((key, msg))
        self.svc.cfg["report_only"] = {"enabled": True, "until": "2027-01-31"}
        day = lambda d, h=9: datetime.datetime(2027, 1, d, h)                # noqa: E731
        self.svc._report_only_tick(day(30))
        self.assertEqual(got, [])
        for h in (0, 9, 10):
            self.svc._report_only_tick(day(31, h))
        self.svc.report_only_said = None                                      # a restart
        self.svc._report_only_tick(day(31, 12))
        self.assertEqual([k for k, _m in got], [S.REPORT_ONLY_ALERT])
        self.assertIn("Nothing was turned on", got[0][1])
        self.assertTrue(self.svc.report_only_on())
        self.assertEqual(S.ALERT_FIX[S.REPORT_ONLY_ALERT][1], "/settings?tab=general#report-only")
        # quiet hours, then a disk that is full for a moment: it waits, and is said once
        self.svc.cfg["report_only"]["until"], self.svc.cfg["notify"] = "2027-02-01", {"quiet_hours": "22:00-07:00"}
        for h in (0, 6):
            self.svc._report_only_tick(datetime.datetime(2027, 2, 1, h))
        self.assertEqual(len(got), 1)
        with mock.patch.object(S.arrtool, "write_json_atomic", side_effect=OSError("disk full")), self.assertRaises(OSError):
            self.svc._report_only_tick(datetime.datetime(2027, 2, 1, 7))
        for h in (7, 8):
            self.svc._report_only_tick(datetime.datetime(2027, 2, 1, h))
        self.assertEqual(len(got), 2)
        got.pop()
        self.svc.cfg["report_only"] = {"enabled": False, "until": "2027-02-01"}
        self.svc._report_only_tick(datetime.datetime(2027, 2, 2))
        self.assertEqual(len(got), 1)


if __name__ == "__main__":
    unittest.main()
