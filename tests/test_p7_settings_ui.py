"""1.0.7 (P7): Report only (every write gate refuses while it is on), the Ignored downloads list, Queue → Strikes,
the Schedule's minutes and cron line, the "?" field help, on/off switches, the Settings sidebar group and Full width.
Offline: fake selves for the write gates, a real page server on 127.0.0.1 for the pages."""
import datetime, json, os, re, sys, types, unittest
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.dirname(HERE))
import _testenv  # noqa: E402,F401  each test starts clean (tests/_testenv.py)
import arrtool as T  # noqa: E402
import service as S  # noqa: E402
import test_viewer_rollback as VR  # noqa: E402

NS = types.SimpleNamespace


def boom(*a, **k):
    raise AssertionError("reached past the Report only gate")


class ReportOnlyGates(unittest.TestCase):
    """every write sink refuses while Report only is on, before it journals or sends"""

    def setUp(self):
        T.REPORT_ONLY["on"] = True

    def refused(self, fn, *a, **k):
        with self.assertRaises(T.Abort) as e:
            fn(*a, **k)
        self.assertIn("Report only is on", str(e.exception))

    def test_each_sink(self):
        self.refused(T.Client._req, NS(name="films"), "PUT", "/api/v3/movie/1", {})
        self.refused(T.Client._req, NS(name="films"), "DELETE", "/api/v3/queue/1")
        self.refused(T.QbitWriter.write, NS(), "/api/v2/torrents/addTags", {}, "tag")
        self.refused(T._DlWriterMixin.write, NS(what="Transmission"), "torrent-set", {}, "x")
        self.refused(T.PlexClient.put, NS(), "/library/metadata/1/refresh")
        self.refused(T.PlexClient.write, NS(), "PUT", "/library/collections/1")
        self.refused(T.MediaServerClient.write, NS(label="Jellyfin"), "POST", "/Items/1")
        self.refused(T.CrossSeedClient._send, NS(), "POST", "/api/webhook", b"")
        self.refused(T.seerr_write, {}, None, "DELETE", "/api/v1/request/1")
        self.refused(T.side_action, "SABnzbd", {}, None, None, "/api", {}, None, "sab")
        self.refused(T._move_no_replace, "/nowhere/a", "/nowhere/b")
        self.refused(T._unlink_checked, "/nowhere/a", None)
        self.refused(T.quarantine_move, {"src": "/nowhere/a", "dst": "/nowhere/b"}, None, "b1")

    def test_a_read_still_goes(self):
        cli = NS(name="films")
        with mock.patch.object(T.Client, "_move_category_ok", boom, create=True):
            try:
                T.Client._req(cli, "GET", "/api/v3/system/status")
            except T.Abort as e:
                self.assertNotIn("Report only", str(e))
            except Exception:                 # noqa: BLE001  the fake self has no connection: past the gate is enough
                pass

    def test_quarantine_undo_and_expire_gate_before_the_journal(self):
        src = _testenv.arrtool_source()
        for jr in ('j = _ActJournal(jpath, f"Quarantine undo {b}', 'j = _ActJournal(jpath, f"Quarantine: emptied'):
            before = src[:src.index(jr)].rsplit("\n", 3)
            self.assertIn("report_only_gate(", "\n".join(before[-3:]), jr)

    def test_the_model_sets_it_and_the_config_is_checked(self):
        T.REPORT_ONLY["on"] = False
        self.assertTrue(T.report_only_conf_on({"report_only": {"enabled": True}}))
        self.assertFalse(T.report_only_conf_on({"report_only": {"enabled": "yes"}}))
        self.assertEqual(T.report_only_conf_errors({}), [])
        self.assertTrue(T.report_only_conf_errors({"report_only": {"enabled": "yes"}}))
        self.assertTrue(T.report_only_conf_errors({"report_only": {"enabled": True, "other": 1}}))
        self.assertIn("report_only", T.KNOWN_CONFIG_KEYS)


class ReportOnlyService(unittest.TestCase):
    def test_banner_on_every_page_when_on(self):
        page = S.page("Queue", "<p>x</p>")
        on = S.page_prefs_html(page, "", True)
        self.assertIn("id=report-only-on", on)
        self.assertEqual(on.count("id=report-only-on"), 1)
        self.assertEqual(S.page_prefs_html(on, "", True).count("id=report-only-on"), 1)
        self.assertNotIn("id=report-only-on", S.page_prefs_html(page, "", False))

    def test_mutation_and_confirm(self):
        mut, words = S.report_only_mutation({"enabled": "on"}, {})
        c = {}
        mut(c)
        self.assertEqual(c["report_only"], {"enabled": True})
        mut, _ = S.report_only_mutation({"enabled": "off"}, c)
        mut(c)
        self.assertFalse(T.report_only_conf_on(c))

    def test_rollback_lists_report_only_going_off(self):
        on = {"report_only": {"enabled": True}}
        keys = [k for k, _l, _d in S.writers_turned_on(on, {})]
        self.assertIn("report_only", keys)
        self.assertNotIn("report_only", [k for k, _l, _d in S.writers_turned_on({}, on)])

    def test_report_only_is_not_a_run_now_job(self):
        self.assertNotIn("report_only", S.RUN_NOW)


class ReportOnlyPages(VR.Base):
    def live(self):
        with open(self.svc.config_path) as fh:
            return json.load(fh)

    def test_on_is_plain_off_is_a_danger_confirm(self):
        self.go()
        ck = self.set_password()
        tab = self.req("GET", "/settings?tab=general", self.html(ck))[1].decode()
        self.assertIn("id=report-only", tab)
        self.assertIn("Pause all changes…", tab)
        on = {"section": "report_only", "enabled": "on"}
        page = self.req("POST", S.CONFIG_POST, self.html(ck), on)[1].decode()
        self.assertNotIn("class='dlg dlg-bad'", page)                       # on is plain
        self.req("POST", S.CONFIG_POST, self.html(ck), dict(on, confirmed="1"))
        self.assertIs(self.live()["report_only"]["enabled"], True)
        self.assertTrue(self.svc.report_only_on())
        status = self.req("GET", "/", self.html(ck))[1].decode()
        self.assertIn("id=report-only-on", status)                           # the banner on every page
        self.assertIsNotNone(self.svc.queue_apply_hold())                    # queue cleaning removes nothing
        off = {"section": "report_only", "enabled": "off"}
        page = self.req("POST", S.CONFIG_POST, self.html(ck), off)[1].decode()
        self.assertIn("class='dlg dlg-bad'", page)
        self.assertIn("name=understood value=1 required", page)
        _, _, h = self.req("POST", S.CONFIG_POST, self.html(ck), dict(off, confirmed="1"))
        self.assertIn("error=", h["Location"])                               # no tick: refused
        self.assertIs(self.live()["report_only"]["enabled"], True)
        # the confirm page's own form (1.1.0: with its single-use token; confirmed=1 alone shows the page again)
        self.req("POST", S.CONFIG_POST, self.html(ck), dict(off, confirmed="1", understood="1"))
        self.assertIs(self.live()["report_only"]["enabled"], True)
        self.req("POST", S.CONFIG_POST, self.html(ck), _testenv.with_ctok(
            self.req, S.CONFIG_POST, self.html(ck), dict(off, confirmed="1", understood="1")))
        self.assertIs(self.live()["report_only"]["enabled"], False)

    def test_write_posts_are_refused_while_on(self):
        self.go()
        ck = self.set_password()
        self.req("POST", S.CONFIG_POST, self.html(ck), {"section": "report_only", "enabled": "on", "confirmed": "1"})
        self.assertTrue(self.svc.report_only_on())
        for p in (S.QUEUE_BULK_POST, S.APPLY_POST):
            code, body, _ = self.req("POST", p, self.html(ck), {"confirmed": "1"})
            self.assertEqual(code, 409, p)
            self.assertIn("All changes are paused", body.decode(), p)

    def test_full_width_cookie(self):
        self.go()
        ck = self.set_password()
        code, _, h = self.req("POST", S.WIDTH_POST, self.html(ck), {"width": "full"})
        self.assertEqual(code, 303)
        self.assertIn("oa_wide=1", h["Set-Cookie"])
        self.assertIn("SameSite=Strict", h["Set-Cookie"])
        wide = {"Cookie": ck["Cookie"] + "; oa_wide=1"}
        self.assertIn("<body class=wide>", self.req("GET", "/queue", self.html(wide))[1].decode())
        self.assertNotIn("<body class=wide>", self.req("GET", "/queue", self.html(ck))[1].decode())


class Ignored(unittest.TestCase):
    def test_matches_each_kind(self):
        c = {"ignored_downloads": {"hashes": ["ABC123"], "tags": ["Keep"], "categories": ["seed-only"],
                                   "trackers": ["tracker.example.org"], "clients": ["qbit-2"]}}
        self.assertEqual(T.ignored_downloads_errors(c), [])
        self.assertIn("hash", T.download_ignored(c, "abc123"))
        self.assertIn("tag keep", T.download_ignored(c, None, {"tags": "keep, other"}))
        self.assertIn("category", T.download_ignored(c, None, {"category": "Seed-Only"}))
        self.assertIn("tracker", T.download_ignored(c, None, {"tracker": "https://a.tracker.example.org/announce"}))
        self.assertIn("client", T.download_ignored(c, None, None, "QBIT-2"))
        self.assertEqual(T.download_ignored(c, "zzz", {"tags": "other", "category": "films"}, "sab"), "")
        self.assertEqual(T.download_ignored({}, "abc123"), "")

    def test_bad_config_refused(self):
        self.assertTrue(T.ignored_downloads_errors({"ignored_downloads": {"nope": []}}))
        self.assertTrue(T.ignored_downloads_errors({"ignored_downloads": {"tags": ["a,b"]}}))
        self.assertTrue(T.ignored_downloads_errors({"ignored_downloads": {"tags": "keep"}}))
        self.assertIn("ignored_downloads", T.KNOWN_CONFIG_KEYS)

    def test_a_torrent_button_refuses_an_ignored_torrent(self):
        ok, why, _ = T.qbit_check("pause", {"hash": "h1", "ignored": "ignored: tag keep (x)"}, {}, {})
        self.assertFalse(ok)
        self.assertIn("ignored", why)

    def test_form_save(self):
        mut, words = S.ignored_downloads_mutation({"ignored": "tag: keep\nTRACKER: https://t.example.org/a\n"
                                                              "tag: KEEP\nclient: qbit\n"}, {})
        c = {}
        mut(c)
        self.assertEqual(c["ignored_downloads"], {"tags": ["keep"], "trackers": ["t.example.org"], "clients": ["qbit"]})
        self.assertIn("3 entries", words)
        self.assertEqual(T.ignored_downloads_errors(c), [])
        mut, _ = S.ignored_downloads_mutation({"ignored": ""}, c)
        mut(c)
        self.assertNotIn("ignored_downloads", c)
        for bad in ("keep", "color: red", "tag: a,b"):
            with self.assertRaises(ValueError, msg=bad):
                S.ignored_downloads_mutation({"ignored": bad}, {})
        self.assertEqual(S.ignored_text({"tags": {"keep"}, "hashes": {"ab"}}), "hash: ab\ntag: keep")

    def test_rules_card_and_no_title_sentence(self):
        html = S.render_ignored_downloads({"ignored": {"tags": {"<k>"}}})
        self.assertIn("id=ignored-downloads", html)
        self.assertIn("tag: &lt;k&gt;", html)
        self.assertIn("never removed automatically", S.QC_NO_TITLE_WORDS)


class Strikes(unittest.TestCase):
    REP = {"at": "2026-12-10T12:00:00Z", "rows": [
        {"instance": "films", "title": "Demo <Film>", "release": "Demo.Film.2020", "category": "stalled",
         "strikes": 2, "strikes_need": 3, "hours_need": 6, "act": False, "waiting": "strike 2/3",
         "first_seen": "2026-12-10T10:00:00Z", "strike_log": [[1765360800.0, "stalled", 1], [1765364400.0, "stalled", 2]]},
        {"instance": "shows", "title": "Demo Show", "category": "failed_import", "strikes": 3, "strikes_need": 3,
         "act": True, "strike_log": [[1765368000.0, "failed_import", 3]]},
        {"instance": "shows", "title": "Never", "category": "needs_you", "strikes": 1, "strikes_need": 0},
    ]}

    def test_entries_newest_first_and_pills(self):
        ents = S.strike_entries(S.clean_report("queue", self.REP))
        self.assertEqual([r["title"] for _t, r, _l in ents], ["Demo Show", "Demo <Film>"])
        self.assertIn("p-bad", S.strike_pill("failed_import"))
        self.assertIn("p-warn", S.strike_pill("stalled"))
        self.assertIn("p-mut", S.strike_pill("metadata_stuck"))

    def test_page_escapes_and_says_when(self):
        page = S.render_queue_strikes(self.REP, None)
        self.assertIn("Demo &lt;Film&gt;", page)
        self.assertNotIn("Demo <Film>", page)
        self.assertNotIn("class=mono", page)                       # V12: the app's time words, not ISO
        self.assertIn("<time title=", page)
        self.assertIn("<th>removed when</th>", page)
        self.assertLess(page.index("<th>download</th>"), page.index("<th>last strike</th>"))
        self.assertIn("after 1 more strike", page)
        self.assertIn("on the next run", page)
        self.assertIn("aria-label='Queue pages'", page)
        self.assertIn("No queue check yet", S.render_queue_strikes(None, None))
        self.assertIn("No strikes", S.render_queue_strikes({"at": "2026-12-10T12:00:00Z", "rows": []}, None))

    def test_recent_card(self):
        card = S.render_strike_recent(self.REP, None)
        self.assertIn("Recent strikes", card)
        self.assertIn("href='/queue/strikes'", card)
        self.assertEqual(S.render_strike_recent({"rows": []}, None), "")


class Schedule(unittest.TestCase):
    def test_cron_parse_and_next(self):
        now = datetime.datetime(2026, 12, 14, 10, 7)          # a Monday
        self.assertEqual(S.cron_next("*/15 * * * *", now), datetime.datetime(2026, 12, 14, 10, 15))
        self.assertEqual(S.cron_next("30 3 * * 1-5", now), datetime.datetime(2026, 12, 15, 3, 30))
        self.assertEqual(S.cron_next("0 4 * * 0", now), datetime.datetime(2026, 12, 20, 4, 0))
        self.assertEqual(S.cron_next("0 4 * * 7", now), datetime.datetime(2026, 12, 20, 4, 0))
        self.assertEqual(S.cron_next("0 0 1 * *", now), datetime.datetime(2027, 1, 1, 0, 0))
        for bad in ("* * * *", "60 * * * *", "* 24 * * *", "a * * * *", "*/0 * * * *", "5-1 * * * *", "* * * * 8"):
            with self.assertRaises(ValueError, msg=bad):
                S.cron_parse(bad)

    def test_next_run_and_config(self):
        now = datetime.datetime(2026, 12, 14, 10, 7)
        self.assertEqual(S.next_run({"cron": "0 * * * *"}, now), datetime.datetime(2026, 12, 14, 11, 0))
        out = S.service_config({"service": {"jobs": {"drift": {"cron": "0 */2 * * *"}}}})
        self.assertNotIn("every_hours", out["jobs"]["drift"])
        with self.assertRaises(ValueError):
            S.service_config({"service": {"jobs": {"drift": {"cron": "nope"}}}})
        with self.assertRaises(ValueError):
            S.service_config({"service": {"jobs": {"sweep": {"cron": "* * * * *"}}}})
        self.assertEqual(S.job_cadence({"cron": "0 4 * * *"}), "")

    def form(self, **over):
        f = {"section": "schedule", "en_drift": "on"}
        f.update(over)
        return f

    def saved(self, f):
        mut, _ = S.config_mutation(f, {})
        c = {}
        mut(c)
        return (((c.get("service") or {}).get("jobs") or {}).get("drift") or {})

    def test_minutes_and_cron_save(self):
        self.assertEqual(self.saved(self.form(kind_drift="every", every_drift="30", unit_drift="minutes")),
                         {"every_hours": 0.5})
        self.assertEqual(self.saved(self.form(kind_drift="every", every_drift="2", unit_drift="hours")),
                         {"every_hours": 2.0})
        self.assertEqual(self.saved(self.form(kind_drift="cron", cron_drift=" 0  */2 * * * ")), {"cron": "0 */2 * * *"})
        for bad in ({"kind_drift": "every", "every_drift": "5", "unit_drift": "minutes"},
                    {"kind_drift": "cron", "cron_drift": "61 * * * *"}):
            with self.assertRaises(S.ScheduleFieldError):
                S.config_mutation(self.form(**bad), {})
        self.assertIn("cron_drift", S.schedule_typed_values({"cron_drift": "* * * * *", "unit_drift": "minutes"}))


class PageParts(unittest.TestCase):
    def test_field_help_short_inline_long_folded(self):
        self.assertEqual(S.field_help("Short."), S.help_line("Short."))
        long_ = "x" * (S.FIELD_HELP_SHORT + 1)
        h = S.field_help(long_ + "<b>")
        self.assertTrue(h.startswith("<details class='fq'><summary"))
        self.assertIn("&lt;b&gt;", h)
        self.assertIn("<span class=sr>help</span>", h)
        self.assertIn("class='fq fqb'", S.field_help(long_, block=True))
        self.assertEqual(S.field_help(""), "")

    def test_switch_and_css(self):
        self.assertIn("input[type=checkbox].sw:focus-visible{outline:2px solid var(--focus)", S.CSS)
        self.assertIn("@media (forced-colors:active){input[type=checkbox].sw", S.CSS)
        self.assertIn("body.wide .content,body.wide>footer{max-width:none}", S.CSS)
        self.assertIn("details.fq>summary:focus-visible", S.CSS)

    def test_settings_group_icon(self):
        self.assertIn("nav summary.gp.gi-settings{", S.CSS)

    def test_wide_cookie(self):
        self.assertTrue(S.cookie_wide("a=b; oa_wide=1"))
        self.assertFalse(S.cookie_wide("a=b"))
        self.assertFalse(S.cookie_wide("oa_wide=0"))
        self.assertIn("<body class=wide>", S.page_prefs_html("<body><div class=content>", "oa_wide=1"))


if __name__ == "__main__":
    unittest.main()
