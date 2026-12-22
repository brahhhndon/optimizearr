"""1.1.2 live review (core area): the upgrade search has one state and one list of the checks that say wait on every
page (Status' tile, its line, the sidebar and header, Setup, Settings → General, Tasks, Upgrade search), and an
indexer reason is never cut mid-word. Offline, made-up names.
Run: python3 -m unittest tests.test_live_review_core"""
import os, sys, time, unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.dirname(HERE))
import _testenv  # noqa: E402,F401
import service as S  # noqa: E402
import test_container as C  # noqa: E402

IDX = ("radarr-kids: 3 of 5 indexers unavailable after failures (IndexA, IndexB, IndexC)")
PARITY = {"guard": "parity", "state": "wait", "detail": "parity check is running"}


def st(**kw):
    base = {"jobs": {"verify": {"enabled": True, "rc": 0, "run_now": True}}, "to_fix": {}, "pending_changes": 0,
            "problems": [], "fleet": None, "sweep": {}, "strip": {}, "now": "2026-12-21T00:10:00",
            "verify_passed": "2026-12-20T03:30:00"}
    base.update(kw)
    return base


def both():
    """the live case: the search's own line names the indexers, Status' reading of parity says wait too"""
    return st(sweep={"enabled": True, "state": "waiting", "reason": IDX, "waiting_on": S.guard_of(IDX),
                     "waiting_since": "2026-12-21T00:08:00"}, guards=[PARITY])


class OneSearchState(unittest.TestCase):
    def test_indexer_reason_is_its_own_check_never_cut(self):
        self.assertEqual(S.guard_of(IDX), "indexers")
        self.assertEqual(S.guard_of("cannot read radarr indexers (timeout)"), "indexers")
        self.assertEqual(S.guard_of("parity: parity check is running"), "parity")
        long_ = "some new check nobody named yet says the library is not ready"
        self.assertTrue(long_.startswith(S.guard_of(long_)) and not S.guard_of(long_).endswith(" "))
        self.assertEqual(len(S.guard_of(long_).split()), len(S.guard_of(long_)[:40].split()))

    def test_every_check_that_says_wait_is_named_once_own_first(self):
        wl = S.sweep_wait_list(both())
        self.assertEqual([k for k, _t, _s in wl], ["indexers", "parity"])
        self.assertIn("(IndexA, IndexB, IndexC)", wl[0][1])
        self.assertEqual(wl[0][2], "radarr-kids's indexers")
        sn = S.sweep_now(both())
        said = " ".join(sn["reasons"])
        self.assertIn("3 of 5 indexers unavailable after failures", said)
        self.assertIn("It also waits on: parity check is running.", said)
        self.assertEqual(sn["wait_sub"], "on radarr-kids's indexers +1 more")
        # the same check read twice (the search's own line and Status' reading) is one
        s2 = st(sweep={"enabled": True, "state": "waiting", "reason": "parity: parity check is running",
                       "waiting_on": "parity"}, guards=[PARITY])
        self.assertEqual(len(S.sweep_wait_list(s2)), 1)

    def test_tile_line_and_safety_table_agree(self):
        s = both()
        tiles = "".join(S.status_tiles(s))
        self.assertIn("<b>waiting</b><span>on radarr-kids&#x27;s indexers +1 more</span>", tiles)
        self.assertNotIn("indexers un<", tiles)
        page = S.render(s)
        self.assertIn("parity check is running", page)
        self.assertIn("3 of 5 indexers unavailable after failures", page)
        self.assertEqual(page.count("id=swnow"), 1)
        table = S.render_safety([PARITY], s["sweep"])
        self.assertIn("<td>indexers</td>", table)                    # a row of its own, its reason whole
        self.assertIn("(IndexA, IndexB, IndexC)", table)
        self.assertIn("upgrade search waiting on radarr-kids&#x27;s indexers since", table)
        self.assertNotIn("indexers un ", table)

    def test_a_check_not_set_up_is_named_once(self):
        h = S.render_safety([], {"waiting_on": True, "waiting_since": "2026-12-20T10:00:00", "reason":
                                 "mover: cannot check the mover (no path set): connection.mover_pid is not set"})
        self.assertIn("upgrade search waiting on the mover check since", h)
        self.assertNotIn("waiting on waiting", h)

    def test_never_searching_while_a_check_says_wait(self):
        s = st(sweep={"enabled": True, "state": "running", "reason": ""}, guards=[PARITY],
               sweep_day={"searches": 49})
        sn = S.sweep_now(s)
        self.assertEqual(sn["word"], "waiting on a safety check")
        self.assertTrue(sn["by_itself"])
        self.assertEqual(sn["plain"], "Waiting on the parity check: parity check is running.")
        tiles = "".join(S.status_tiles(s))
        self.assertIn("<b>waiting</b><span>on parity</span>", tiles)
        self.assertNotIn("searching", tiles)
        self.assertIn("The upgrade search is waiting: parity check is running.", S.render(s))
        self.assertIn("Waiting on the parity check", S.search_summary_html(s, {}))
        self.assertIn("Waiting on the parity check", S.render_sweep_task(s))
        # nothing says wait: searching, as before
        s0 = st(sweep={"enabled": True, "state": "running", "reason": ""}, guards=[], sweep_day={"searches": 49})
        self.assertEqual(S.sweep_now(s0)["word"], "searching")

    def test_a_held_wait_names_each_check_once(self):
        s = both()
        s["verify_stale"] = ["tool"]
        sn = S.sweep_now(s)
        said = " ".join(sn["reasons"])
        self.assertEqual(sn["shown"], "held")
        self.assertEqual(said.count("3 of 5 indexers"), 1)
        self.assertIn("It is also waiting on: parity check is running.", said)

    def test_setup_and_general_name_the_same_reasons(self):
        s = both()
        self.assertEqual(S.setup_wait_words(s, [PARITY]),
                         ["radarr-kids: 3 of 5 indexers unavailable after failures (IndexA, IndexB, IndexC)",
                          "parity check is running"])
        h = S.sweep_waits_now_html({"sweep_waits": [t for _k, t, _s in S.sweep_wait_list(s)]})
        self.assertIn("The upgrade search waits now on: radarr-kids: 3 of 5", h)
        self.assertIn(" · parity check is running.", h)                 # one fact apart, never "; " (semicolon walls)
        self.assertEqual(S.sweep_waits_now_html({}), "")


class DiskClearIsParity(unittest.TestCase):
    """live re-check 2026-12-21: with parity and free disk space both holding the search, the parity guard's reading
    "disk clear is running …" was put down to the free disk space check (it starts with "disk "): Tasks named free
    disk space, Status parity, Setup said the reason twice and the library's Upgrade search headline blamed free disk
    space. Each check is named with its own reason on every page"""
    CLEAR = "disk clear is running (a new disk is being cleared)"
    DISK = {"guard": "disk", "state": "wait", "detail": "disk /mnt/disk3 is 97% full (limit 95%)"}

    def case(self):
        par = {"guard": "parity", "state": "wait", "detail": self.CLEAR}
        return st(sweep={"enabled": True, "state": "waiting", "reason": self.CLEAR,
                         "waiting_on": S.guard_of(self.CLEAR), "waiting_since": "2026-12-21T00:08:00"},
                  guards=[par, self.DISK]), par

    def test_each_reading_is_its_own_check(self):
        for r in (self.CLEAR, "disk rebuild is running", "parity sync is running",
                  "parity sync or disk rebuild is running", "parity check is running", "parity: " + self.CLEAR):
            self.assertEqual(S.guard_of(r), "parity", r)
        self.assertEqual(S.guard_of(self.DISK["detail"]), "disk")
        self.assertEqual(S.guard_of("cannot read disk /mnt/x: gone"), "disk")
        self.assertEqual(S.guard_of("disk: disk /mnt/x is 99% full"), "disk")

    def test_every_page_names_parity_with_its_reason(self):
        s, par = self.case()
        word, plain, _d = S.sweep_reason_words("waiting", self.CLEAR)
        self.assertEqual(plain, "Waiting on the parity check: disk clear is running (a new disk is being cleared).")
        self.assertNotIn("free disk space", plain)
        sn = S.sweep_now(s)
        self.assertEqual(sn["wait_sub"], "on parity")
        self.assertEqual([k for k, _t, _s in sn["wait_list"]], ["parity"])
        for html in (S.render_sweep_task(s), S.search_summary_html(s, {}), "".join(S.status_tiles(s))):
            self.assertNotIn("free disk space check", html)
        self.assertIn("Waiting on the parity check", S.render_sweep_task(s))
        self.assertIn("Waiting on the parity check", S.search_summary_html(s, {}))
        self.assertIn("<b>waiting</b><span>on parity</span>", "".join(S.status_tiles(s)))

    def test_setup_says_each_reason_once(self):
        s, par = self.case()
        said = S.setup_wait_words(s, [par, self.DISK])
        self.assertEqual(said.count(self.CLEAR), 1)
        self.assertEqual(said, [self.CLEAR, self.DISK["detail"]])     # the full disk is named with its own reason


class OldPlanNote(unittest.TestCase):
    def test_an_old_plans_overlay_note_is_one_paragraph_without_the_file_name(self):
        # live re-check core-21: a plan made before the fix kept the old words, which the page split into bullets
        old = ("129 titles stay in the Keep/Efficient profile Sonarr has them in, though overlay.json doesn't list "
               "them: the overlay only adds. To move one back, set its profile in Sonarr, or list it under "
               "\"Standard\" in overlay.json.")
        items = S.plan_note_items([old])
        self.assertEqual(len(items), 1)
        h = S.plan_notes_html(items)
        self.assertNotIn("overlay.json", h)
        self.assertNotIn("fxlines", h)                      # never split into a list
        self.assertIn("129 titles stay in the Keep/Efficient profile Sonarr has them in because", h)
        self.assertIn("To move one back change its profile in Sonarr.", h)


class LatestImports(unittest.TestCase):
    def test_arrow_starts_the_target_line_and_the_legend_is_one_line(self):
        # live re-check core-17
        h = S.tier_move("x264 Tier 2", "x265 Tier 1")
        self.assertRegex(h, r"^<span class=tmove><span class='?[^>]*>.*?</span><span class=nw><span class=tarr "
                            r"aria-hidden=true>→</span>")
        self.assertTrue(h.endswith("</span></span></span>"))
        rows = [{"title": "T", "instance": "r", "date": "2026-12-21T03:00:00", "size_gb": 1.2, "size_delta_gb": -2.0,
                 "codec": "x265", "score": 1840, "score_delta": 90}]
        r = S.render_recent_upgrades(rows)
        key = r[r.index("<span class=sbkey>"):]
        key = key[:key.index("</span></span>") + 14]
        self.assertEqual(key.count("<span class=ln>"), 1)


class SidebarAndHeader(C.ServiceBase):
    def test_foot_and_pill_follow_the_last_reading(self):
        svc = self.service({"sweep": {"enabled": True}})
        svc.sweep.update(enabled=True, state="running", reason="")
        svc._guards_cache = (time.monotonic(), ([PARITY], None))
        self.assertEqual(svc.nav_foot_state()["sweep"], "waiting")
        self.assertNotEqual(svc._nav_state_build().get("running"), "upgrade search")
        # an old reading says nothing about now
        svc._guards_cache = (time.monotonic() - S.GUARDS_SIDEBAR_MAX_S - 5, ([PARITY], None))
        self.assertEqual(svc.nav_foot_state()["sweep"], "running")
        self.assertEqual(svc._nav_state_build().get("running"), "upgrade search")
        # a wait a stale config check holds is "held" there, as Status' tile says
        svc.sweep.update(state="waiting", reason="parity: parity check is running")
        svc.verify_stale = lambda: ("tool",)
        self.assertEqual(svc.nav_foot_state()["sweep"], "held")


class ChangesBadgeAndPage(unittest.TestCase):
    def test_a_step_is_a_mark_not_a_count(self):
        words = "1 step to do: the plan is out of date, so run plan and Apply"
        b = {"/changes": (1, "warn", words, "/changes")}
        sp = S.nav_badge_spec("/changes", None, b)
        self.assertEqual(sp["n"], "!")
        self.assertEqual(sp["w"], words)
        self.assertIn("<span aria-hidden=true>!</span>", S.nav_badge_html(sp))
        self.assertIn(">!</span>", S.nav_bar_badge_html(S.nav_bar_spec("/changes", None, b)))
        # staged changes stay a count
        b2 = {"/changes": (2, "warn", "2 changes staged, not applied yet", "/changes")}
        self.assertEqual(S.nav_badge_spec("/changes", None, b2)["n"], 2)

    def test_last_plan_is_never_ok_beside_out_of_date(self):
        pill = "<span class='pill p-warn'>out of date</span>"
        h = S.plan_result_html({"at": "2026-12-20T07:00:00", "rc": 0}, "", pill)
        self.assertNotIn(">ok<", h)
        self.assertIn("out of date", h)
        self.assertIn(">ok<", S.plan_result_html({"at": "2026-12-20T07:00:00", "rc": 0}, "",
                                                 "<span class='pill p-ok'>current</span>"))

    def test_apply_line_after_an_update_says_when_not_what_to_do_again(self):
        w = S.stale_after_update_words({"tool_moved": "Optimizearr's code changed (still version x)"},
                                       {"at": "2026-12-20T07:00:00", "rc": 0})
        self.assertIn("before Optimizearr&#x27;s code changed.", w)
        self.assertNotIn("run plan again", w)


class RecheckLine(unittest.TestCase):
    def test_the_row_names_its_own_check(self):
        st_ = {"state": "after", "job": "import-check", "ran": "2026-12-21T05:15:00"}
        # live review core-14: the check's name is the line's hover title (the visible line is short)
        self.assertIn("title='The audio language check, part of the Broken file check, ran again at 05:15",
                      S.recheck_fix_line(st_, "language"))
        self.assertIn("Broken file check ran again at 05:15", S.recheck_fix_line(st_, "import"))


class QueueAndImports(unittest.TestCase):
    def test_strikes_in_words(self):
        self.assertEqual(S.queue_wait_words("strike 7/3, 3/6 h"),
                         "7 strikes (limit 3 reached), stuck 3 of the 6 h it needs")
        self.assertEqual(S.queue_wait_words("strike 1/3, 0/0 h; active 0.2 d ago"),
                         "1 strike (limit 3), stuck 0 of the 0 h it needs; active 0.2 d ago")
        self.assertEqual(S.queue_wait_words(""), "")
        self.assertEqual(S.strike_count_words({"strikes": 7, "strikes_need": 3}), "7 <span class=mut>(limit 3)</span>")

    def test_release_names_break_at_dots(self):
        self.assertEqual(S.rel_wbr("A.B-C"), "A.<wbr>B-<wbr>C")
        self.assertNotIn("<script", S.rel_wbr("<script>.x"))

    def test_same_size_is_gray(self):
        self.assertEqual(S.size_delta_cls(-0.01), "mut")
        self.assertEqual(S.size_delta_cls(-2.0), "ok")
        self.assertEqual(S.size_delta_cls(2.0), "sgrow")


if __name__ == "__main__":
    unittest.main()
