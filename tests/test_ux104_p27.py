"""1.0.4 UX, package P27: Settings → Schedule.

- 3.5 (+ext): mover pausing, space pausing and category moves whose config block isn't finished say "Not set up: does
  nothing yet" in gray, with the guide one click away; their keys stay folded; they don't count as "changing things".
- 2.6: a job ticked for an app that isn't set up is gray "Not running: only needed if you use …", not amber.
- 5.F2: a group's summary names a recommended job that is off, and that fold opens. 5.F3: each row has its last run
  (linked to its log) and next run; a save message says what changed.
- 6.F3: a refused save comes back as typed, its group open, the message at the field, in plain words.
- 6.20 / 6.F11: "every 15 minutes", "every hour"; one 24-hour clock style. 6.F12: the pace fields one width, "no
  limit" not cut. 2.F7: When is nowrap at one width (a summary's own text-wrap no longer wins).
- 7.11: Repair imports says it renames files, and where (row and confirm). 7.12: "weekly by default". 7.17: the
  intro covers the boxes under Downloads; their sentence says "the box below".
Offline: a real page server on 127.0.0.1 and the big demo, temp folders, made-up names only."""
import datetime
import os
import re
import sys
import unittest
import urllib.parse

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.dirname(HERE))
import _testenv  # noqa: E402,F401  each test starts clean (tests/_testenv.py)
import service as S  # noqa: E402
import test_settings_config as SCF  # noqa: E402
from _bigdemo import big_demo, get, text  # noqa: E402
from _csscheck import _rules, css_winner  # noqa: E402

DEMO = None


def words(h):
    return re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", h))


def sched(jobs, **extra):
    v = {"jobs": jobs, "instances": {}, "modes": {}, "ladders": []}
    v.update(extra)
    return S.render_config_tab("schedule", v, True)


def row(h, n):
    m = re.search(r"<tr\b[^>]*\bid='job-" + re.escape(n) + r"'[^>]*>.*?</tr>", h, re.S)
    return m.group(0) if m else ""


def fold(h, grp):
    m = re.search(r"<details class=sched( open)?><summary><b>" + re.escape(grp) + r"</b>.*?</details></td>|"
                  r"<details class=sched( open)?><summary><b>" + re.escape(grp) + r"</b>.*?</table></details>", h, re.S)
    return m.group(0) if m else ""


TORRENT_BLOCKS = {"qbit": {"url": "http://qb.example:8080"}}


class WritersNotSetUp(unittest.TestCase):
    """3.5"""
    JOBS = {"mover-pause": {"enabled": True}, "space-pause": {"enabled": False}, "qbit-category": {}}

    def test_unfinished_blocks_say_not_set_up_with_the_guide(self):
        h = sched(self.JOBS, blocks=TORRENT_BLOCKS, writer_setup={})
        for n, anchor in (("mover-pause", "mover-pause-unraid"),
                          ("space-pause", "pause-torrents-when-space-is-low-space-pause"),
                          ("qbit-category", "category-moves-qbit-category")):
            r = row(h, n)
            self.assertIn("<b>Not set up: does nothing yet.</b>", r, n)
            self.assertIn(f"docs/download-clients.md#{anchor}' target=_blank rel=noopener>How to set it up ↗</a>",
                          r, n)
            self.assertIn("<div class='mut wsetup'>", r, n)                # gray, not a warning color
            # the keys stay in their fold, folded
            self.assertIn("<details class=hfold><summary>Config file keys</summary>", r, n)
            self.assertNotIn("<details class=hfold open><summary>Config file keys", r, n)
            self.assertIn("<a href='/settings?tab=integrations'>Settings → Integrations</a>", r, n)
        self.assertNotIn("Until both, it stops nothing", h)

    def test_a_writer_not_set_up_is_not_counted_as_changing_things(self):
        h = sched(self.JOBS, blocks=TORRENT_BLOCKS, writer_setup={})
        self.assertIn("1 of 3 on · 0 can change your apps", words(h))
        h = sched(self.JOBS, blocks=TORRENT_BLOCKS,
                  writer_setup={"mover-pause": True, "space-pause": True, "qbit-category": True})
        self.assertIn("1 of 3 on · 1 can change your apps", words(h))
        r = row(h, "mover-pause")
        self.assertNotIn("Not set up", r)
        self.assertIn(S.PAUSE_JOB_SET_UP, words(r))
        self.assertNotIn("Not set up", row(h, "qbit-category"))

    def test_setup_state_reads_the_config(self):
        st = S.writer_setup_state({})
        self.assertEqual(st, {"mover-pause": False, "space-pause": False, "qbit-category": False})
        c = {"qbit": {"url": "http://qb.example:8080"},
             "qbit_writes": {"enabled": True, "mover_pause": {"enabled": True, "cache_map": {"/data": "/mnt/cache/data"}},
                             "space_pause": {"enabled": True},
                             "category_moves": {"enabled": True, "rules": [{"from": "radarr", "to": "done"}]}}}
        self.assertEqual(S.writer_setup_state(c), {"mover-pause": True, "space-pause": True, "qbit-category": True})
        c["qbit_writes"]["mover_pause"]["cache_map"] = {}            # empty: nothing is stopped
        c["qbit_writes"]["category_moves"]["rules"] = []
        c["qbit_writes"]["space_pause"]["enabled"] = False
        self.assertEqual(S.writer_setup_state(c), {"mover-pause": False, "space-pause": False, "qbit-category": False})
        c["qbit_writes"] = {"enabled": False, "mover_pause": {"enabled": True, "cache_map": {"/a": "/b"}}}
        self.assertFalse(S.writer_setup_state(c)["mover-pause"])         # no client's buttons on



class AppNotSetUp(unittest.TestCase):
    """2.6"""

    def test_a_ticked_job_for_an_app_not_used_is_gray(self):
        h = sched({"media-check": {}, "plex-check": {"enabled": False}}, blocks={})
        r = row(h, "media-check")
        self.assertIn("<div class=mut>Not running: only needed if you use Jellyfin or Emby. <a href='/settings?tab="
                      "integrations&amp;open=jellyfin#int-jellyfin'>Set it up →</a></div>", r)
        self.assertNotIn("class=warn", r)
        self.assertNotIn("Waiting:", h)
        # unticked: the plain "needs …: set it up →" as before
        self.assertIn("needs Plex:", words(row(h, "plex-check")))

    def test_group_summaries_use_the_rows_words(self):
        # the row says "Not running", so its fold's summary does too: not "waiting"
        h = sched({"media-check": {}, "sub-audit": {}, "audit": {}}, blocks={})
        self.assertNotIn("waiting for an app", h)
        self.assertRegex(words(h), r"\d+ of \d+ jobs are ticked but wait for an app you haven(?:'|&#x27;)t set up|"
                                   r"\d+ running, \d+ not running \(app not set up\)")

    def test_a_torrent_writer_without_a_client_points_to_finishing_its_block(self):
        h = sched(WritersNotSetUp.JOBS, blocks={}, writer_setup={})
        for n, anchor in (("mover-pause", "mover-pause-unraid"),
                          ("qbit-category", "category-moves-qbit-category")):
            r = row(h, n)
            self.assertNotIn("Not set up: does nothing yet", r, n)       # the needs-a-client line comes first
            self.assertIn("Then finish its config block: <a href='", r, n)
            self.assertIn(f"docs/download-clients.md#{anchor}' target=_blank rel=noopener>How to set it up ↗</a>",
                          r, n)
        # finished block, no client: only the needs-a-client line
        h = sched(WritersNotSetUp.JOBS, blocks={},
                  writer_setup={"mover-pause": True, "space-pause": True, "qbit-category": True})
        self.assertNotIn("Then finish its config block", h)


class RecommendedOff(unittest.TestCase):
    """5.F2"""

    def test_a_recommended_job_off_is_named_and_its_fold_opens(self):
        h = sched({"verify": {}, "drift": {}, "backup": {"enabled": False}, "arr-settings": {}})
        self.assertIn("<details class=sched open><summary><b>Core checks</b> <span class='mut scnt' data-count-on='3' data-count-jobs='4'>3 of 4 on · 1 "
                      "recommended job off: Format and profile backup</span>", h)

    def test_all_recommended_on_stays_folded(self):
        h = sched({"verify": {}, "drift": {}, "backup": {"enabled": True}})
        self.assertIn("<details class=sched><summary><b>Core checks</b> <span class='mut scnt' data-count-on='3' data-count-jobs='3'>3 of 3 on · all 3 "
                      "recommended jobs are on</span>", h)          # live review (system-22): their state, not a count

    def test_two_off_is_counted(self):
        self.assertIn("2 recommended jobs off: Config check, Format and profile backup",
                      words(sched({"verify": {"enabled": False}, "backup": {"enabled": False}})))


class LastAndNextRun(unittest.TestCase):
    """5.F3"""
    NOW = "2026-12-10T12:00:00"

    def test_the_row_has_its_last_run_linked_to_the_log_and_its_next(self):
        j = {"last": "2026-12-10T09:00:00", "rc": 0, "summary": "VERIFY PASSED", "next": "2026-12-13T07:40:00",
             "enabled": True}
        line = S.schedule_run_line("verify", j, True, self.NOW)
        self.assertIn("last run: <span class='pill p-ok'>OK</span>", line)
        self.assertIn("<a href='/system/logs?job=verify#run-20261210-0900'>", line)
        self.assertIn("3 h ago", line)
        self.assertIn("next: Sun 07:40", line)              # 2026-12-13 is a Sunday
        h = sched({"verify": {}}, job_runs={"verify": j}, now=self.NOW)
        self.assertIn("next: Sun 07:40", row(h, "verify"))

    def test_not_run_yet_and_off(self):
        self.assertIn("last run: not yet · next: tomorrow 04:00",
                      words(S.schedule_run_line("audit", {"next": "2026-12-11T04:00:00"}, True, self.NOW)))
        self.assertEqual(S.schedule_run_line("audit", {}, False, self.NOW), "")
        self.assertIn("next: off", S.schedule_run_line("audit", {"last": "2026-12-09T04:00:00", "rc": 0}, False,
                                                       self.NOW))

    def test_next_words_are_one_clock_style(self):
        now = datetime.datetime(2026, 12, 10, 12, 0)
        self.assertEqual(S.schedule_next_words("2026-12-10T23:47:00", now), "today 23:47")
        self.assertEqual(S.schedule_next_words("2026-12-11T03:05:00", now), "tomorrow 03:05")
        self.assertEqual(S.schedule_next_words("2026-12-13T07:40:00", now), "Sun 07:40")
        self.assertEqual(S.schedule_next_words("2026-12-21T07:40:00", now), "Dec 21 07:40")
        self.assertEqual(S.schedule_next_words(None, now), "")

    def test_saved_words_say_what_changed(self):
        before = {"service": {"jobs": {"backup": {"enabled": False}}}}
        after = {"service": {"jobs": {"backup": {"enabled": True}, "fleet": {"every_hours": 12}}},
                 "sweep": {"quiet_hours": "23:00-07:00"}}
        self.assertEqual(S.schedule_saved_words(before, after),
                         ["Apps check: every 12 hours", "Format and profile backup: on",
                          "Upgrade search: quiet hours default → 23:00-07:00"])      # 1.1.2 (R12-02): the field
        self.assertEqual(S.schedule_saved_words(after, after), [])
        many = {"service": {"jobs": {n: {"enabled": False} for n in ("verify", "drift", "fleet", "audit", "groups-report",
                                                                      "upgrade-report")}}}
        self.assertEqual(S.schedule_saved_words({}, many)[-1], "2 more")



class Served(SCF.Base):
    """5.F3 save message, 6.F3 refused save"""

    def query(self, h):
        return urllib.parse.parse_qs(urllib.parse.urlsplit(h.get("Location") or "").query)

    def test_the_save_message_names_the_change(self):
        code, _, h = self.save(self.schedule_form(at_verify="02:15", en_backup="on"))
        msg = str(self.svc.flash.get(self.query(h)["msg"][0]))
        self.assertTrue(msg.startswith("Saved: Config check: daily at 02:15; Format and profile backup: on. "), msg)
        self.assertIn(S.BACKUP_KEPT_WORDS, msg)

    def test_a_refused_save_keeps_what_was_typed_and_opens_the_field(self):
        before = self.file()
        form = self.schedule_form(at_verify="02:20", sw_shown="1", sw_quiet="11pm to 7", sw_batch="7")
        code, _, h = self.save(form)
        loc = h["Location"]
        self.assertEqual(code, 303)
        self.assertTrue(loc.startswith("/settings?tab=schedule&open=sweep&error="), loc)
        self.assertTrue(loc.endswith("#job-sweep"), loc)
        self.assertIn("&typed=", loc)
        self.assertEqual(self.file(), before)                            # nothing written
        self.assertIn("What you typed is kept below.", str(self.svc.flash.get(self.query(h)["error"][0])))
        page = self.req("GET", loc.split("#")[0], self.ck)[1].decode()
        r = row(page, "sweep-pace")                      # the pace has its own row (1.0.6 H9)
        self.assertIn("role=alert>Quiet hours: two times like 23:00-07:00, or leave it blank.</div>", r)
        self.assertIn("name=sw_quiet class=pace value='11pm to 7'", r)
        self.assertIn("name=sw_batch min=1 max=50 class=pace value='7'", r)
        self.assertIn("name='at_verify' value='02:20'", page)            # another group's typed value too
        self.assertIn("<details class=sched open><summary><b>Writers: they change things</b>", page)

    def test_a_refused_time_opens_its_change_fold(self):
        code, _, h = self.save(self.schedule_form(at_verify="9pm"))
        loc = h["Location"]
        self.assertIn("&open=verify&", loc)
        page = self.req("GET", loc.split("#")[0], self.ck)[1].decode()
        r = row(page, "verify")
        self.assertIn("<details class=when open>", r)
        self.assertIn("Config check: a time like 0330 or 03:30 (24-hour clock).", r)
        self.assertIn("value='9pm'", r)
        self.assertIn("<details class=sched open><summary><b>Core checks</b>", page)

    def test_typed_values_keep_only_the_schedule_fields(self):
        f = {"section": "schedule", "cfg_stamp": "x", "en_verify": "on", "at_verify": "02:20", "password": "pw",
             "sw_quiet": "a\x01b", "other": "y", "every_fleet": "6"}
        got = S.schedule_typed_values(f, S.ScheduleFieldError("Quiet hours: …", "sweep"))
        self.assertEqual(got, {"en_verify": "on", "at_verify": "02:20", "every_fleet": "6", "_job": "sweep",
                               "_err": "Quiet hours: …"})
        self.assertEqual(S.schedule_typed_values({"section": "schedule"}), {})
        self.assertNotIn("_job", S.schedule_typed_values(f, S.ScheduleFieldError("x", "../etc")))


class Words(unittest.TestCase):
    """6.20, 6.F11, 7.11, 7.12, 7.17, plain refusals"""

    def test_under_an_hour_reads_in_minutes(self):
        self.assertEqual(S.every_hours_words(0.25), "every 15 minutes")
        self.assertEqual(S.every_hours_words(0.5), "every 30 minutes")
        self.assertEqual(S.every_hours_words(1), "every hour")
        self.assertEqual(S.every_hours_words(6), "every 6 hours")
        self.assertIn("every 15 minutes", sched({"mover-pause": {"every_hours": 0.25}}))

    def test_one_clock_style(self):
        h = sched({"verify": {}, "fleet": {"every_hours": 1}})
        self.assertNotIn("type=time", h)
        self.assertIn("name='at_verify' value='04:00' size=5 maxlength=5 class='w5 hhmm' inputmode=numeric "
                      f"pattern='{S.HHMM_TYPED}'", h)
        self.assertIn("title='24-hour clock, for example 0330 or 03:30'", h)
        self.assertIn("time between runs <input type=number name='every_fleet'", h)   # 1.0.7: hours or minutes
        self.assertNotIn("> hours</label>", h)                          # no "every [1] hours"
        self.assertIn("every hour · Change</summary>", h)

    def test_refusals_are_plain_and_name_their_row(self):
        for f, job, said in (({"sw_shown": "1", "sw_quiet": "25:00-07:00"}, "sweep",
                              "Quiet hours: two times like 23:00-07:00, or leave it blank."),
                             ({"sw_shown": "1", "sw_batch": "0"}, "sweep",
                              "Titles a batch: a whole number from 1 to 50, or leave it blank."),
                             ({"sw_shown": "1", "sw_max_searches_per_day": "-1"}, "sweep",
                              "Searches a day: a whole number from 0 to 5000, or leave it blank for no limit."),
                             ({"sw_shown": "1", "sw_pause_min": "0"}, "sweep",
                              "Minutes between batches: a number from 1 to 1440, or leave it blank."),
                             ({"kind_audit": "at", "at_audit": "4", "en_audit": "on"}, "audit",
                              "Library audit: a time like 0330 or 03:30 (24-hour clock).")):
            with self.assertRaises(S.ScheduleFieldError) as cm:
                S.config_mutation(dict(f, section="schedule"), {})
            self.assertEqual((cm.exception.job, str(cm.exception)), (job, said))
            self.assertNotIn("sweep.", str(cm.exception))

    def test_repair_imports_says_it_renames_and_where(self):
        self.assertIn("renames the file, in every library that isn't Read only", S.job_label("repair-imports")[1])
        self.assertEqual(S.writer_does("repair-imports")[0], S.REPAIR_IMPORTS_DOES)
        self.assertIn(S._e(S.REPAIR_IMPORTS_DOES), S.schedule_danger_text([("repair-imports", "Repair imports")], []))
        h = sched({"repair-imports": {}}, modes={"radarr": {"mode": "tiered"}, "sonarr-ro": {"mode": "protect"},
                                                 "sonarr": {"mode": "addon"}})
        self.assertIn("Renames files in: radarr, sonarr.", words(row(h, "repair-imports")))

    def test_backup_says_weekly_by_default(self):
        self.assertIn("each week", S.job_label("backup")[1])
        self.assertNotIn("nightly", S.job_label("backup")[1])

    def test_the_intro_covers_the_boxes_under_downloads(self):
        # live review (system-22): the tab's lead is one line; the card under it names these boxes, once
        h = sched({}, blocks=TORRENT_BLOCKS)
        self.assertIn("torrent jobs under Downloads", h)
        h = sched({"qbit-tag": {}, "qbit-category": {}}, blocks=TORRENT_BLOCKS, writer_setup={"qbit-category": True})
        for n in ("qbit-tag", "qbit-category"):
            self.assertIn("Only reads until you tick the box below", row(h, n), n)
            self.assertNotIn("Settings → Schedule is ticked", row(h, n), n)
        self.assertNotIn("qbit_writes.category_moves", S.APPLY_TICK["qbit-category"][1])


class Layout(unittest.TestCase):
    """2.F7, 6.F12"""

    def test_when_does_not_wrap_and_has_one_width(self):
        # the cause: the heading rule's text-wrap:balance on summary set wrapping back on inside the nowrap cell
        self.assertEqual(css_winner("td.when details.when>summary", "summary", "text-wrap"),
                         "td.when details.when>summary")
        widths = [d["width"][0] for sels, d, _o in _rules(S.CSS) if "td.when" in sels and "width" in d]
        self.assertEqual(widths[-1], "22em")

    def test_td_when_is_only_the_schedule_cell(self):
        # the td.when width rule is unscoped: it is safe while the Schedule table is the only one with that cell
        src = _testenv.service_source()
        self.assertEqual(len(re.findall(r"<td class=['\"]?when\b", src)), 1)

    def test_pace_fields_are_one_width_and_no_limit_fits(self):
        h = sched({}, sweep={})
        names = re.findall(r"<input (?:type=number )?name=(sw_\w+)[^>]*class=pace", h)
        self.assertEqual(names, ["sw_quiet", "sw_batch", "sw_pause_min", "sw_max_searches_per_day", "sw_extra_searches_per_day", "sw_max_gb_per_week",
                                 "sw_root_free_margin_gb"])
        # 1.0.5 (owner's call, reversing 6.2): each default is the field's gray placeholder, said once
        self.assertIn("placeholder='no limit (default)'", h)
        self.assertNotIn("no daily limit", h)
        w = [d["width"][0] for sels, d, _o in _rules(S.CSS) if "input.pace" in sels]
        self.assertEqual(w, ["11em"])          # 1.0.5: room for the gray "no limit (default)"
        # on a phone the pace fields keep one width (the cards' number-field cap and auto width don't win)
        m = "(max-width:47.5em)"
        self.assertEqual(css_winner("table.cards td.when label input.pace",
                                    "table.cards td.when label :is(input[type=time],input[type=number],select)",
                                    "width", media=m), "table.cards td.when label input.pace")
        self.assertEqual(css_winner("table.cards td.when label input.pace", "table.cards td.when input[type=number]",
                                    "max-width", media=m), "table.cards td.when label input.pace")


class NoWriterGainsAField(unittest.TestCase):
    def test_the_form_posts_only_the_schedule_fields(self):
        h = sched({n: {} for n in S.JOB_ORDER}, blocks=TORRENT_BLOCKS)
        names = set(re.findall(r"\bname=['\"]?([\w~.-]+)", re.search(r"<form method=post action='/settings/config'>"
                                                                       r".*?</form>", h, re.S).group(0)))
        extra = {x for x in names if not S._SCHED_TYPED_RX.match(x)} - {"section"}
        self.assertEqual(extra, set())
        # 1.1.2 (backlog 46, 50b5c6a4): "searched first" on the upgrade search's row saves sweep.library_priority, the
        # order of the libraries only (no cap, lane share or guard, never a writer switch). 1.2.9: the two holds, which only
        # keep files from being searched for; nothing else joins
        self.assertEqual(S.form_config_paths(h), ["service.jobs", "sweep.quiet_hours", "sweep.batch", "sweep.pause",
                                                  "sweep.max_searches_per_day", "sweep.extra_searches_per_day", "sweep.max_gb_per_week",
                                                  "sweep.skip_file_only", "sweep.wait_while_watching",
                                                  "sweep.library_priority", "sweep.hold_hdr", "sweep.hold_lossless"])


class BigDemo(unittest.TestCase):
    """3.5 and 5.F3 on the big demo"""

    @classmethod
    def setUpClass(cls):
        global DEMO
        DEMO = big_demo()

    @classmethod
    def tearDownClass(cls):
        DEMO.close()

    def test_the_big_demo_shows_not_set_up(self):
        st, page = get(DEMO.port, "/settings?tab=schedule&open=mover-pause")
        self.assertEqual(st, 200)
        r = row(page, "mover-pause")
        self.assertIn("Not set up: does nothing yet.", words(r))
        self.assertNotIn("every 0.25 hours", text(page))
        self.assertIn("every 15 minutes", text(page))

    def test_the_big_demo_rows_have_their_runs(self):
        st, page = get(DEMO.port, "/settings?tab=schedule&open=verify")
        r = row(page, "verify")
        self.assertIn("last run:", r)
        self.assertIn("/system/logs?job=verify", r)
        self.assertIn("next:", words(r))


class WriterRequirementsEachSaid(unittest.TestCase):
    """1.0.5: "It needs (1)… (2)…" didn't say which of the two was met"""

    def test_parts_from_the_config(self):
        p = S.writer_setup_parts({})["mover-pause"]
        self.assertEqual([ok for ok, _ in p], [False, False])
        self.assertIn("none yet", p[0][1])
        self.assertIn("off (<span title='qbit_writes.mover_pause.enabled'>not turned on there yet</span>)", p[1][1])
        c = {"qbit": {"url": "http://qb.example:8080"},
             "qbit_writes": {"enabled": True, "mover_pause": {"enabled": True}}}
        p = S.writer_setup_parts(c)["mover-pause"]
        self.assertEqual([ok for ok, _ in p], [True, False])
        self.assertIn("qBittorrent", p[0][1])
        self.assertIn("on, but it has <span title='qbit_writes.mover_pause.cache_map'>no cache map (the folders on the cache) yet</span>", p[1][1])
        c["qbit_writes"]["mover_pause"]["cache_map"] = {"/data": "/mnt/cache/data"}
        self.assertEqual([ok for ok, _ in S.writer_setup_parts(c)["mover-pause"]], [True, True])

    def test_the_row_marks_each(self):
        parts = S.writer_setup_parts({"qbit": {"url": "http://qb.example:8080"}, "qbit_writes": {"enabled": True}})
        h = sched(WritersNotSetUp.JOBS, blocks=TORRENT_BLOCKS, writer_setup={}, writer_parts=parts)
        r = row(h, "mover-pause")
        self.assertIn("Not set up: does nothing yet.", words(r))
        self.assertIn("<li class=wok><span aria-hidden=true>✓</span> <span class=sr>done: </span>A torrent client "
                      "with its buttons on: qBittorrent.</li>", r)
        # K17b: a step still to do is the amber ○, not the red ✗ of a failed check
        self.assertIn("<li class=wtodo><span aria-hidden=true>○</span> <span class=sr>not yet: </span>Mover pause", r)


class CompareJobsSayWhatAndWhere(unittest.TestCase):
    """1.0.5: "Compares … with TRaSH" said neither what, whether it writes, nor where to read it"""

    def test_rows(self):
        h = sched({"trash-watch": {}, "dict-watch": {}}, blocks={})
        t, d = row(h, "trash-watch"), row(h, "dict-watch")
        self.assertIn("Only reads.", words(t))
        self.assertIn("<a href='/trash'>See its results →</a>", t)
        self.assertIn("<a href='/dict'>See its results →</a>", d)
        self.assertIn("Nothing changes unless you stage a fix", words(d))



class EveryRowSaysWhatItDoes(unittest.TestCase):
    """1.0.5: a first-time user knows what each job looks at, what it does and where to see it; every page or setting
    named is a link"""
    ALL = {n: {} for n in S.JOB_ORDER}

    def page(self, **extra):
        jobs = dict(self.ALL, sweep={})
        return sched(jobs, blocks={}, **extra)

    def test_every_job_has_words_and_they_lead_with_reads_or_changes(self):
        for n in ["sweep"] + list(S.JOB_ORDER):
            line = S.job_label(n)[1]
            self.assertTrue(line.strip(), n)
            if n == "posters":
                continue
            # Round 26 J10: the backup writes only its own folder, so it says plainly it doesn't change the arrs
            self.assertRegex(line, r"^(Only reads|Changes things|Doesn't change Radarr and Sonarr:)", n)
            self.assertNotIn("[[", line, n)
            self.assertIn(n, S.JOB_WORDS)

    def test_no_settings_arrow_outside_a_link(self):
        for extra in ({}, {"writer_setup": {"qbit-category": True, "mover-pause": True, "space-pause": True}},
                      {"rules_on": {"leaving_soon": "off"}}):
            h = self.page(**extra)
            for n in ["sweep"] + list(S.JOB_ORDER):
                r = row(h, n)
                self.assertTrue(r, n)
                bare = re.sub(r"<a\b[^>]*>.*?</a>", "", r, flags=re.S)
                self.assertNotIn("Settings →", words(bare), n)

    def test_every_marker_resolves_to_a_served_page(self):
        served = set(S.NAV_PAGES) | {"/", "/fix", "/settings", "/system/logs", "/activity", "/leaving-soon", "/search",
                                     "/templates", "/dict", "/trash", "/backups", "/mismatches", "/profiles/lidarr"}
        texts = list(S.JOB_WORDS.values()) + [v[1] for v in S.APPLY_TICK.values()] + list(S.APPLY_TICK_NEEDS.values())
        keys = set()
        for t in texts:
            keys |= {m.group(1) for m in S._MARKER_RX.finditer(t)}
        self.assertTrue(keys)
        for k in keys:
            href, ext = S.marker_href(k)
            self.assertTrue(href, k)
            if ext:
                self.assertTrue(href.startswith(S.REPO_URL + "/blob/main/docs/"), k)
            else:
                self.assertIn(urllib.parse.urlsplit(href).path, served, k)

    def test_guide_anchors_exist(self):
        for k, (doc, anchor) in S.SCHEDULE_GUIDES.items():
            with open(os.path.join(os.path.dirname(HERE), "docs", doc), encoding="utf-8") as fh:
                heads = [re.sub(r"^#+\s*", "", x).strip() for x in fh.read().splitlines() if re.match(r"#+ ", x)]
            slugs = {re.sub(r"[^a-z0-9 _-]", "", h.lower()).replace(" ", "-") for h in heads}
            self.assertIn(anchor, slugs, k)

    def test_markers_never_let_text_make_html(self):
        self.assertEqual(S.marked_html("<b>x</b> [[nope|a]]"), "&lt;b&gt;x&lt;/b&gt; a")
        self.assertIn("<a href='/queue'>Queue</a>", S.marked_html("see [[queue|Queue]]"))

    def test_torrent_rows_explain_the_jargon(self):
        sig = S.job_label("qbit-signals")[1]
        for part in ("unlinked", "no copy of its files in your library", "dead", "tracker error"):
            self.assertIn(part, sig)
        self.assertNotIn("qbit_manage", " ".join(S.job_label(n)[1] for n in S.JOB_ORDER))
        t = S.job_label("torrent-audit")[1]
        self.assertIn("To fix → Torrent clients", t)

    def test_apply_tick_says_what_ticking_does_and_where_undo_is(self):
        h = sched({"qbit-tag": {}}, blocks=TORRENT_BLOCKS)
        r = row(h, "qbit-tag")
        self.assertIn("add the tags (unticked: it only lists what it would tag, in its log)", r)
        self.assertIn("Undo: <a href='/fix?area=torrents'>To fix → Torrent clients: torrents to tidy</a>", r)

    def test_category_says_its_requirements_once(self):
        h = sched({"qbit-category": {}}, blocks=TORRENT_BLOCKS, writer_setup={},
                  writer_parts={"qbit-category": S.writer_setup_parts({})["qbit-category"]})
        r = words(row(h, "qbit-category"))
        self.assertEqual(r.count("whose buttons are on"), 0)
        self.assertIn("Not set up: does nothing yet.", r)
        h = sched({"qbit-category": {}}, blocks=TORRENT_BLOCKS, writer_setup={"qbit-category": True})
        self.assertIn("by the rules on their own card", words(row(h, "qbit-category")))

    def test_results_link_not_doubled(self):
        h = self.page()
        for n in ("drift", "import-check", "trash-watch", "dict-watch"):
            r = row(h, n)
            href = S.SCHEDULE_RESULTS_PAGE.get(n) or S.FINDINGS_LINK[n]
            self.assertEqual(r.count(f"href='{S._e(href)}'"), 1, n)


if __name__ == "__main__":
    unittest.main()
