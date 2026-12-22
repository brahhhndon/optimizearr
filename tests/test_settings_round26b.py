"""Round 26 check, Settings: download-client and Tautulli keys read by the Apps check or the watch audit, and the
layout fixes of the second screenshot check (key status in the field column, amber next steps, phone weights, the
Leaving Soon libraries table, tick-box widths, dates and alert names). Offline.
Run: python3 -m unittest discover -s tests -v"""
import os, sys, unittest
from types import SimpleNamespace

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.dirname(HERE))
import _testenv  # noqa: E402,F401  each test starts clean (tests/_testenv.py)
import service as S  # noqa: E402


def fake(jobs=None, fleet=None):
    return SimpleNamespace(jobs=jobs or {}, report=lambda name: fleet if name == "fleet" else None)


class KeysReadByTheAppsCheck(unittest.TestCase):
    """K3: SABnzbd, qBittorrent and Tautulli keys say works once something read them cleanly"""

    def test_a_download_client_the_apps_check_reached(self):
        r = {"env": "QBIT_API_KEY", "kind": "qbit", "state": "saved", "saved": "2026-12-01T10:00:00",
             "labels": ["qBittorrent API key"]}
        fl = {"at": "2026-12-14T07:00:00", "download_clients": [{"kind": "qbit", "ok": True, "version": "5.1"}]}
        rd = S.Service.key_last_read(fake(jobs={"fleet": {"rc": 0}}, fleet=fl), r)
        self.assertEqual(rd, {"by": S.job_label("fleet")[0], "at": "2026-12-14T07:00:00"})
        bad = {"at": "2026-12-14T07:00:00", "download_clients": [{"kind": "qbit", "ok": False}]}
        self.assertIsNone(S.Service.key_last_read(fake(jobs={"fleet": {"rc": 0}}, fleet=bad), r))
        other = dict(fl, download_clients=[{"kind": "sab", "ok": True, "version": "4"}])
        self.assertIsNone(S.Service.key_last_read(fake(jobs={"fleet": {"rc": 0}}, fleet=other), r))

    def test_several_qbittorrents_count_by_their_own_row(self):
        r = {"env": "QBIT2_USER", "kind": "qbit", "state": "saved", "saved": "2026-12-01T10:00:00",
             "labels": ["qBittorrent user name (server: qbit2)"]}
        fl = {"at": "2026-12-14T07:00:00", "download_clients": [
            {"kind": "qbit", "server": "qbit", "ok": True, "version": "5"},
            {"kind": "qbit", "server": "qbit2", "ok": False}]}
        self.assertIsNone(S.Service.key_last_read(fake(jobs={"fleet": {"rc": 0}}, fleet=fl), r))

    def test_tautulli_read_by_the_watch_audit(self):
        r = {"env": "TAUTULLI_API_KEY", "kind": "tautulli", "state": "saved", "saved": "2026-12-01T10:00:00"}
        rd = S.Service.key_last_read(fake(jobs={"watch-audit": {"last": "2026-12-13T07:30:00", "rc": 0}}), r)
        self.assertEqual(rd["by"], S.job_label("watch-audit")[0])
        self.assertNotIn("watch-audit", S.JOB_NEEDS)          # the Schedule doesn't say it waits for Tautulli


def sched(jobs, **extra):
    v = {"jobs": jobs, "instances": {}, "modes": {}, "ladders": []}
    v.update(extra)
    return S.render_config_tab("schedule", v, True)


class CardKeyStateInTheFieldColumn(unittest.TestCase):
    """K18: the key's state is the first help line under the field, not in the label column; the card's other help
    sits at the field column too"""

    def test_state_under_the_field(self):
        r = {"env": "PLEX_TOKEN", "kind": "plex", "labels": ["Plex token"], "state": "saved",
             "saved": "2026-12-01T10:00:00"}
        h = S.inline_key_forms([r], card="plex")
        lab = h[h.index("<span class=klab>"):h.index("<div class=kctl>")]
        self.assertEqual(lab, "<span class=klab><b>Plex token</b></span>")
        ctl = h[h.index("<div class=kctl>"):]
        self.assertIn("<span class='fhelp kstate'><span class=mut>saved ", ctl)
        self.assertLess(ctl.index("kstate"), ctl.index("</form>") if "</form>" not in ctl else len(ctl))

    def test_css_puts_the_login_block_in_the_field_column(self):
        self.assertIn("fieldset.mslogin>div.lgopts", S.CSS)
        self.assertIn("div.msdf>ul.wneeds", S.CSS)
        self.assertIn(".fhelp:has(+div.keyforms>.kgrid){display:block;margin-left:calc(var(--lw,220px) + 16px)",
                      S.CSS)

    def test_ago_kept_whole(self):
        import datetime
        r = {"env": "X", "kind": "sab", "state": "saved", "saved": "2026-12-01T10:00:00",
             "read": {"by": "Apps check", "at": "2026-12-14T06:00:00"}}
        _, w = S.key_pill(r, now=datetime.datetime(2026, 12, 14, 10, 0))
        self.assertIn("read it <span class=nw>4 h ago)</span>", w)


class ScheduleRows(unittest.TestCase):
    def test_sch_pill_inside_the_label(self):
        h = sched({"queue-clean": {"enabled": True}}, blocks={})
        self.assertIn("let it remove what it flags <span class=nw><span class='pill p-warn'>changes things</span>"
                      "</span></label>", h)
        self.assertNotIn("</label> <span class='pill p-warn'>", h)

    def test_k17b_requirements_are_amber_not_red(self):
        h = S.writer_parts_html([(True, "a"), (False, "b")])
        self.assertIn("<li class=wtodo><span aria-hidden=true>○</span> <span class=sr>not yet: </span>b</li>", h)
        self.assertNotIn("✗", h)

    def test_sch_writers_summary(self):
        h = sched({"queue-clean": {"enabled": True}}, blocks={})
        self.assertRegex(h, r"Writers: they change things</b> <span class='mut scnt'[^>]*>\d+ of \d+ on · \d+ can change "
                            r"your apps( · off: [^<]+)?</span>")


class PhoneAndTables(unittest.TestCase):
    def test_phone_bold_names_stay_600(self):
        self.assertIn("table.cards td:first-child :is(b,strong){font-weight:600}", S.CSS)

    def test_k28b_leaving_soon_table_label_above_field(self):
        self.assertIn("table.cards.lslibs td:not(:first-child)::before{display:block", S.CSS)
        self.assertIn("table.cards.lslibs td:not(:first-child)+td{margin-top:8px}", S.CSS)


class NotificationsTab(unittest.TestCase):
    def tab(self):
        return S.render_config_tab("notifications", {"notify": {}}, True)

    def test_a17_tick_boxes_capitalized_and_field_wide(self):
        h = self.tab()
        self.assertIn("<input type=checkbox name=details> Include titles and details", h)
        self.assertIn("><span class=fhelp>Two times like 22:00-07:00. Low alerts wait for the digest", h)
        # C5 (1.0.8): the tab has two Save rows, so each says it saves its own card only
        self.assertIn("<div class=saverow><span class='mut cardonly'>Saves this card only</span><button>Add target…"
                      "</button></div></form>", h)
        self.assertIn(">label:has(>input:first-child[type=checkbox]){max-width:440px}", S.CSS)

    def test_notify_log_names_the_alert_and_says_when_relatively(self):
        h = S.render_notify_log([{"at": "2026-12-12T08:00:00", "target": "ntfy", "key": "weekly",
                                  "level": "low", "result": "HTTP 200"}], {})
        self.assertIn("<td title='weekly'>Weekly report</td>", h)
        self.assertNotIn("<code>weekly</code>", h)
        self.assertIn("<time title='2026-12-12 08:00'>", h)

    def test_mute_confirm_for_a_report_says_no_problem(self):
        self.assertNotIn("still shows the problem", S.mute_confirm("weekly", "1"))
        self.assertIn("still shows the problem", S.mute_confirm("verify failed", "1"))


class GeneralAndLibraries(unittest.TestCase):
    def test_k8b_usual_value_is_a_help_line_and_choices_hang(self):
        v = {"method": "local", "host_guards": S.host_guard_conf({}), "guard_state": {}}
        h = S.render_host_guards_form(v)
        if "Usual value" in h:
            self.assertIn("<span class=fhelp>Usual value: <code>", h)
        self.assertIn("<div class=hgread><label class=tick>", h)
        self.assertIn("<span>This server has none (the search won't wait for it)</span></label>", h)
        self.assertIn("fieldset.hguard label.tick{display:grid;grid-template-columns:auto minmax(0,1fr)", S.CSS)

    def test_a8_demo_cache_line_has_a_thousands_separator(self):
        with open(os.path.join(os.path.dirname(HERE), "docs", "screenshots", "make.py"), encoding="utf-8") as fh:
            src = fh.read()
        self.assertNotIn("1123 GB free", src)
        self.assertIn("{S.int_text(1123)} GB free", src)

    def test_a12_lib_paths_stay_whole(self):
        h = S.libraries_ls_note("radarr", {"ls_listed": True, "mode": "manage", "kind": "x265"})
        self.assertIn("<a class=nw href=", h)

    def test_lib_types_fold_styled_and_lead_line(self):
        self.assertIn("details.hmore+details.what dt{font-weight:600;color:var(--hi);margin-top:8px}", S.CSS)
        self.assertIn("details.hmore+details.what dd{margin:2px 0 0}", S.CSS)
        self.assertIn("details.hmore+details.what>summary{padding-left:20px}", S.CSS)
        h = S.render_config_tab("libraries", {"instances": {"radarr": {"app": "radarr", "url": "http://x:1"}},
                                              "modes": {}, "ladders": []}, True)
        # live review (system-17): one lead line; the long words fold under More about this
        self.assertIn(f"<p class=help>{S.LIBRARIES_SAVE_LEAD}</p><details class=hmore><summary>More about this"
                      "</summary><ul class=help><li>Save… changes nothing", h)


if __name__ == "__main__":
    unittest.main()
