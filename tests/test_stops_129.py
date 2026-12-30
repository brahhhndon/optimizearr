"""1.2.9: a stop of the service, a button's time limit, a double click and the slow buttons. Offline, made-up titles.
Run: python3 -m unittest discover -s tests -v"""
import datetime, json, os, subprocess, sys, threading, time, unittest
from unittest import mock
HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)
sys.path.insert(0, ROOT)
import _testenv  # noqa: E402,F401
import arrtool  # noqa: E402
import service as S  # noqa: E402
import test_container as C  # noqa: E402
import test_decisions as D  # noqa: E402

SEARCH = {"do": "search", "instance": "radarr", "item": "7", "title": "Fake Movie"}


def until(test, seconds=10):
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        if test():
            return True
        time.sleep(0.01)
    return False


def ok(args, *a, **kw):
    return subprocess.CompletedProcess(args, 0, json.dumps({"ok": True, "message": "done"}), "")


class AStopEndsAJob(C.ServiceBase):
    """P6-1: a check that only reads ends at once on a stop; a writer keeps its 60 seconds"""
    def asked(self, job, seconds):
        svc = self.service(jobs={job: {"at": "05:00"}})
        got = []

        def run(name, args, log, should_abort=lambda: False):
            got.append(should_abort())
            svc.begin_shutdown()
            self.clock.advance(seconds=seconds)
            got.append(should_abort())
            return 0, ["done"]
        self.runner.run = run
        svc.run_job(job)
        return got[:2]

    def test_a_check_ends_at_once(self):
        self.assertTrue(S.recheck_ok_job("audit"))
        self.assertEqual(self.asked("audit", 1), [False, True])

    def test_a_writer_keeps_its_time(self):
        self.assertFalse(S.recheck_ok_job("queue-clean"))
        self.assertEqual(self.asked("queue-clean", 1), [False, False])
        self.assertEqual(self.asked("queue-clean", S.SHUTDOWN_WAIT + 1), [False, True])


class AStopWaitsForAPress(C.ServiceBase):
    """C10-1: a stop waits for a pressed button's work, then ends it, and the next start names it"""
    def pressing(self, form=SEARCH):
        svc = self.service(jobs={})
        go, inside = threading.Event(), threading.Event()
        self.addCleanup(go.set)

        def run(args, *a, **kw):
            inside.set()
            go.wait(10)
            return ok(args)
        svc.act_runner = run
        t = threading.Thread(target=lambda: svc.act(dict(form)), daemon=True)
        t.start()
        self.assertTrue(inside.wait(10))
        return svc, go, t

    def on_file(self, svc):
        with open(os.path.join(svc.state_dir, S.PRESS_FILE)) as fh:
            return json.load(fh)["presses"]

    def test_it_waits_until_the_press_is_done(self):
        svc, go, t = self.pressing()
        self.assertEqual([e["title"] for e in self.on_file(svc)], ["Fake Movie"])
        svc.begin_shutdown()
        naps = []

        def sleep(s):
            naps.append(s)
            self.clock.advance(seconds=s)
            if len(naps) == 3:
                go.set()
                t.join(10)
        svc.finish_shutdown(sleep)
        self.assertEqual(len(naps), 3)
        self.assertEqual(self.on_file(svc), [])                  # nothing for the next start to name
        self.assertEqual(self.service(jobs={}).press_cut(), [])

    def test_after_the_wait_it_is_ended_and_the_next_start_names_it(self):
        svc, go, t = self.pressing()
        child = mock.MagicMock()
        svc.begin_shutdown()
        with mock.patch.object(S, "ACT_PROCS", {child}):
            svc.finish_shutdown(lambda s: self.clock.advance(seconds=s))
        child.terminate.assert_called()
        go.set()
        t.join(10)
        cut = self.service(jobs={}).press_cut()
        self.assertEqual([(e["do"], e["title"], e["item"]) for e in cut], [("search", "Fake Movie", "7")])
        h = S.press_cut_html(cut)
        self.assertIn("Fake Movie</a> was cut off when Optimizearr stopped", h)
        self.assertIn("look before you press it again", h)
        self.assertIn("stopped (pressed ", h)                    # the time it was pressed, not the stop's
        self.clock.advance(hours=24 * S.PRESS_CUT_DAYS + 1)
        self.assertEqual(self.service(jobs={}).press_cut(), [])

    def test_pressed_again_the_line_goes(self):
        svc = self.service(jobs={})
        svc.press_cuts = [{"do": "search", "instance": "radarr", "item": i, "at": S.iso(self.clock())} for i in ("7", "8")]
        svc.act_runner = ok
        svc.act(dict(SEARCH))
        self.assertEqual([e["item"] for e in svc.press_cut()], ["8"])

    def test_the_line_has_a_hide(self):
        """1.3.0: the owner looked and found it done: Status then says so no longer, after a restart too"""
        svc = self.service(jobs={})
        svc.press_cuts = [{"do": "search", "instance": "radarr", "item": i, "at": S.iso(self.clock())} for i in ("7", "8")]
        rows = svc.press_cut()
        h = S.press_cut_html(rows)
        ids = [S.press_cut_id(e) for e in rows]
        self.assertEqual(len(set(ids)), 2)
        for i in ids:
            self.assertIn(f"value='{i}'", h)
        self.assertEqual(h.count(">Hide</button>"), 2)
        svc.hide_press_cut(ids[0])
        self.assertEqual([e["item"] for e in svc.press_cut()], ["8"])
        self.assertEqual([e["item"] for e in self.service(jobs={}).press_cut()], ["8"])
        with self.assertRaises(ValueError):
            svc.hide_press_cut(ids[0])
        self.assertTrue(S.script_form_refusal("/fix/ignore", {"id": ids[1], "days": "forever"}))      # a page load: the line goes

    def test_only_the_same_button_clears_its_line(self):
        """the torrent and quarantine buttons name a target, a season its number: another one's press clears nothing"""
        svc = self.service(jobs={})
        svc.press_cuts = [{"do": "quarantine", "target": t, "at": S.iso(self.clock())} for t in ("a" * 40, "b" * 40)] + [
            {"do": "search", "instance": "sonarr", "item": "7", "season": "1", "at": S.iso(self.clock())}]
        with svc.press_running({"do": "quarantine", "target": "a" * 40}):
            self.assertEqual(self.on_file(svc)[-1]["target"], "a" * 40)
        with svc.press_running({"do": "search", "instance": "sonarr", "item": "7", "season": "2"}):
            pass
        self.assertEqual([(e["do"], e.get("target", "")[:1]) for e in svc.press_cut()], [("quarantine", "b"), ("search", "")])
        self.assertEqual([e.get("target") for e in self.service(jobs={}).press_cut()], ["b" * 40, None])   # kept over a start

    def test_leaving_soons_delete_is_a_press_too(self):
        """Delete ticked and Clear in Seerr: a stop waits for them, one that is cut is named, and none starts once it stops"""
        for args, do, name in ((["ls-delete", "--sel=radarr:tmdb:1"], "ls-delete", "Leaving Soon: Delete ticked"),
                               (["ls-delete", "--seerr-only", "--sel=radarr:tmdb:1"], "ls-seerr", "Leaving Soon: Clear in Seerr")):
            svc, seen = self.service(jobs={}), []
            svc.act_runner = lambda a, *_a, **_kw: seen.append(self.on_file(svc)) or ok(a)
            svc.ls_delete(args, {"understood": "1"})
            self.assertEqual([[(e["do"], e["name"]) for e in rows] for rows in seen], [[(do, name)]])
            self.assertEqual(self.on_file(svc), [])
            self.assertIn(f"<b>{name}</b> was cut off when Optimizearr stopped", S.press_cut_html(seen[0]))
            self.clock.advance(seconds=S.ACT_EVERY + 1)
            svc.begin_shutdown()
            with self.assertRaisesRegex(BlockingIOError, "is stopping"):
                svc.ls_delete(args, {"understood": "1"})
            self.assertEqual(len(seen), 1)

    def test_nothing_new_is_sent_once_it_stops(self):
        svc = self.service(jobs={})
        svc.act_runner = mock.Mock(side_effect=ok)
        svc.begin_shutdown()
        with self.assertRaises(BlockingIOError) as e:
            svc.act(dict(SEARCH))
        self.assertIn("Nothing was sent", str(e.exception))
        svc.act_runner.assert_not_called()

    def test_a_list_that_runs_goes_on_until_the_wait_is_over(self):
        svc = self.service(jobs={})
        with svc.press_running({"do": "fix-bulk"}):
            svc.begin_shutdown()
            with svc.press_running({"do": "search"}):
                pass
            svc.press_shut = True
            with self.assertRaises(BlockingIOError), svc.press_running({"do": "search"}):
                pass

    def test_a_look_is_not_a_press(self):
        svc = self.service(jobs={})
        for do in ("releases", "queue-look", "undo-preview"):
            with svc.press_running({"do": do}):
                self.assertEqual(svc.press_open, {}, do)

    def test_status_says_it_instead_of_the_all_clear(self):
        e = {"do": "replace-corrupt", "name": "Replace file", "title": "Fake <Movie>", "at": S.iso(datetime.datetime.now())}
        h = S.needs_you_html({"press_cut": [e]})
        self.assertIn("Replace file</b> of Fake &lt;Movie&gt; was cut off", h)
        self.assertNotIn("allclear", h)
        self.assertIn("allclear", S.needs_you_html({}))


class AButtonsTimeLimit(C.ServiceBase):
    """C10-2: a button's command is told to stop before it is ended, and says what it did"""
    def ended(self, code, wait=10):
        with mock.patch.object(S, "launch_argv", lambda a: [sys.executable, "-c", code]), \
                mock.patch.object(S, "ACT_END_WAIT", wait), self.assertRaises(subprocess.TimeoutExpired) as e:
            S.Service._run_act(["x"], 1.5)
        self.assertEqual(S.ACT_PROCS, set())
        return e.exception

    def test_it_may_say_what_it_did(self):
        e = self.ended("import signal,sys,time\n"
                       "def end(*a):\n"
                       " print('STOP: ended by SIGTERM (1 change went through, nothing more was sent)', file=sys.stderr)\n"
                       " sys.exit(143)\n"
                       "signal.signal(signal.SIGTERM, end)\ntime.sleep(60)")
        words = S.act_error_words({"do": "delete-file", "instance": "radarr", "title": "Fake Movie"}, e)
        self.assertIn("took too long to answer", words)
        self.assertIn("When it was ended: 1 change went through, nothing more was sent.", words)

    def test_one_that_does_not_end_is_killed(self):
        t = time.monotonic()
        self.ended("import signal,time\nsignal.signal(signal.SIGTERM, signal.SIG_IGN)\ntime.sleep(60)", wait=0.3)
        self.assertLess(time.monotonic() - t, 30)

    def test_a_button_that_sends_something_outlasts_its_app_call(self):
        svc = self.service(jobs={})
        got = []
        svc.act_runner = lambda args, t, **kw: got.append(t) or ok(args)
        svc.act(dict(SEARCH))
        self.assertGreater(got[0], 180)

    def test_arrtool_says_what_went_through(self):
        def sends(model, args):
            arrtool._ActJournal.sent_ok.append("DELETE /moviefile/70")
            arrtool._ActJournal.in_doubt = "POST /command"
            raise arrtool.Terminated("SIGTERM")
        with mock.patch.object(arrtool, "cmd_act_send", sends), mock.patch.dict(arrtool.PART_WAY, words=""), \
                self.assertRaises(arrtool.Terminated):
            try:
                arrtool.cmd_act(None, mock.Mock(instance="radarr"))
            finally:
                words = arrtool.PART_WAY["words"]
                arrtool._ActJournal.sent_ok, arrtool._ActJournal.in_doubt = [], ""
        self.assertEqual(words, "(1 change went through, the last request has no answer yet, nothing more was sent)")


class SlowButtons(C.ServiceBase):
    """X8-2: every button that may take minutes has its Working page, and a second press opens the first one's"""
    def test_each_slow_button_has_its_words(self):
        for do in ("plex-fix-date", "ms-fix-date", "prowlarr-retest", "arr-retest", "indexer-reject-blocklisted",
                   "indexer-suggested", "queue-remove") + arrtool.CLIENT_ACTIONS:
            self.assertIn(do, S.SLOW_ACTS)
            self.assertIn(do, S.ACT_WAIT_WORDS)

    def test_the_same_button_opens_the_running_one(self):
        svc = self.service(jobs={})
        go, calls = threading.Event(), []
        self.addCleanup(go.set)

        def run(args, *a, **kw):
            calls.append(args)
            go.wait(10)
            return ok(args)
        svc.act_runner = run
        with mock.patch.object(S, "ACT_WAIT_FIRST", 0.05):
            tok, done = svc.act_start(dict(SEARCH), "/")
            self.assertFalse(done)
            self.assertEqual(svc.act_start(dict(SEARCH), "/"), (tok, False))
            self.assertTrue(until(lambda: calls))
            other, _ = svc.act_start(dict(SEARCH, item="8"), "/")
            self.assertNotEqual(other, tok)
            self.assertTrue(until(lambda: len(calls) == 2))
            go.set()
            self.assertTrue(until(lambda: svc.act_peek(tok)["done"]))
        self.assertEqual(len(calls), 2)


    def test_two_presses_of_one_that_ends_soon_both_get_its_result(self):
        svc = self.service(jobs={})
        go = threading.Event()
        self.addCleanup(go.set)
        svc.act_runner = lambda args, *a, **kw: go.wait(10) and ok(args)
        with mock.patch.object(S, "ACT_WAIT_FIRST", 0.05):
            tok, _ = svc.act_start(dict(SEARCH), "/")
            self.assertEqual(svc.act_start(dict(SEARCH), "/")[0], tok)
            other, _ = svc.act_start(dict(SEARCH, item="8"), "/")
        go.set()
        self.assertTrue(until(lambda: svc.act_peek(tok)["done"] and svc.act_peek(other)["done"]))
        self.assertTrue(svc.act_take(tok)["res"]["ok"])
        self.assertTrue(svc.act_peek(tok))                       # the other press still finds it
        svc.act_take(other)
        self.assertIsNone(svc.act_peek(other))

    def test_a_button_is_refused_while_its_own_command_runs(self):
        svc = self.service(jobs={})
        go, inside, calls = threading.Event(), threading.Event(), []
        self.addCleanup(go.set)
        press = dict(SEARCH, do="monitor")

        def run(args, *a, **kw):
            calls.append(args)
            if len(calls) == 1:
                inside.set()
                go.wait(10)
                raise subprocess.TimeoutExpired(args, 200)
            return ok(args)
        svc.act_runner = run

        def first():
            with self.assertRaises(subprocess.TimeoutExpired):
                svc.act(dict(press))
        t = threading.Thread(target=first, daemon=True)
        t.start()
        self.assertTrue(inside.wait(10))
        self.clock.advance(seconds=S.ACT_EVERY + 5)               # longer than "wait 30 seconds"
        with self.assertRaises(BlockingIOError) as e:
            svc.act(dict(press))
        self.assertEqual(str(e.exception), "Monitor of Fake Movie is still running. Nothing was sent for this press.")
        svc.act(dict(press, item="8"))                            # another title isn't held up
        self.assertEqual(len(calls), 2)
        go.set()
        t.join(10)
        self.clock.advance(seconds=S.ACT_EVERY + 5)
        svc.act(dict(press))                                      # ended, even at its limit: free again
        self.assertEqual(len(calls), 3)


class ADoubleClick(D.HttpBase):
    """X8-1: a confirmed button with no single-use token, clicked twice, shows the first click's result"""
    FORM = {"do": "monitor", "instance": "radarr", "item": "7", "title": "Fake Movie", "confirmed": "1", "back": "/"}

    def html(self, extra=None):
        return dict(self.origin, Accept="text/html", **(extra or {}))

    def set_password(self):
        pw = "made-up password 129"
        code, _, h = self.req("POST", "/settings/password", self.html(),
                              {"code": self.svc.setup_code(), "new": pw, "again": pw})
        self.assertEqual(code, 303)
        return {"Cookie": h["Set-Cookie"].split(";")[0]}

    def press(self, ck):
        return self.req("POST", S.ACT_POST, self.html(ck), dict(self.FORM))

    def ready(self, run):
        self.start()
        self.svc.act_runner = run
        return self.set_password()

    def test_the_second_click_shows_the_first_ones_result(self):
        calls = []
        ck = self.ready(lambda args, *a, **kw: calls.append(args) or ok(args))
        one, two = self.press(ck), self.press(ck)
        self.assertEqual(one[0], 303)
        self.assertNotIn("error=", one[2]["Location"])
        self.assertEqual(two[2]["Location"], one[2]["Location"])
        self.assertEqual(len(calls), 1)
        clock = self.svc.first_press.clock
        self.clock.advance(seconds=S.ACT_EVERY + 1)
        with mock.patch.object(self.svc.first_press, "clock", lambda: clock() + S.ACT_EVERY + 1):
            self.press(ck)
        self.assertEqual(len(calls), 2)                          # later it is a press of its own

    def test_the_same_form_a_little_later_is_not_shown_an_old_result(self):
        """Monitor, Unmonitor, Monitor: the third sends nothing (30 seconds), and says so"""
        calls = []
        ck = self.ready(lambda args, *a, **kw: calls.append(args) or ok(args))
        one = self.press(ck)[2]["Location"]
        clock = self.svc.first_press.clock
        self.clock.advance(seconds=S.PRESS_AGAIN + 1)
        with mock.patch.object(self.svc.first_press, "clock", lambda: clock() + S.PRESS_AGAIN + 1):
            again = self.press(ck)[2]["Location"]
        self.assertNotIn("error=", one)
        self.assertIn("error=", again)
        self.assertEqual(len(calls), 1)

    def test_a_failed_one_can_be_pressed_again_at_once(self):
        calls = []

        def run(args, *a, **kw):
            calls.append(args)
            return subprocess.CompletedProcess(args, 2, "", "STOP: radarr refused it") if len(calls) == 1 else ok(args)
        ck = self.ready(run)
        self.assertIn("error=", self.press(ck)[2]["Location"])
        time.sleep(0.05)
        self.assertNotIn("error=", self.press(ck)[2]["Location"])
        self.assertEqual(len(calls), 2)

    def test_a_slow_one_that_failed_is_a_new_try(self):
        """the first press opened a Working page, and its work failed after that: the second click sends again"""
        calls = []

        def run(args, *a, **kw):
            calls.append(args)
            time.sleep(0.3)
            return subprocess.CompletedProcess(args, 2, "", "STOP: radarr refused it") if len(calls) == 1 else ok(args)
        ck = self.ready(run)
        with mock.patch.object(S, "ACT_WAIT_FIRST", 0.01), mock.patch.object(S, "SLOW_ACTS", tuple(S.SLOW_ACTS) + ("monitor",)):
            one = self.press(ck)[2]["Location"]
            self.assertTrue(one.startswith(S.ACT_WAIT_PATH + "?t="), one)
            self.assertTrue(until(lambda: self.svc.act_peek(one.partition("?t=")[2])["done"]))
            two = self.press(ck)[2]["Location"]
        self.assertNotEqual(one, two)
        self.assertTrue(until(lambda: len(calls) == 2))


class AResultNobodySaw(D.HttpBase):
    """X8-3: a slow button's result that came after you left is one line on the next page"""
    html, set_password = ADoubleClick.html, ADoubleClick.set_password

    def finished(self, run, form=SEARCH):
        svc = self.svc
        svc.act_runner = lambda args, *a, **kw: time.sleep(0.3) or run(args)
        with mock.patch.object(S, "ACT_WAIT_FIRST", 0.01):
            tok, done = svc.act_start(dict(form), "/")
        self.assertFalse(done)
        self.assertTrue(until(lambda: svc.act_peek(tok)["done"]))
        return tok

    def line(self, ck, path="/system/tasks"):
        m = S.re.search(r"<p class='[a-z]+' id=act-unseen.*?</p>", self.req("GET", path, self.html(ck))[1].decode(), S.re.S)
        return m.group(0) if m else ""

    def refused(self, args):
        return subprocess.CompletedProcess(args, 2, "", "STOP: radarr refused it")

    def test_a_failure_stays_until_it_is_opened(self):
        self.start()
        ck = self.set_password()
        self.assertEqual(self.line(ck), "")
        tok = self.finished(self.refused)
        for _ in range(2):
            h = self.line(ck)
            self.assertIn("Search now of Fake Movie <b>ended with an error or only in part.</b> Look before you press it again.", h)
            self.assertIn(f"/act/wait?t={tok}", h)
        self.assertIn("error=", self.req("GET", f"/act/wait?t={tok}", self.html(ck))[2]["Location"])
        self.assertEqual(self.line(ck), "")

    def test_a_success_is_said_once(self):
        self.start()
        ck = self.set_password()
        self.finished(ok, dict(SEARCH, title="Fake <Show>", season="2"))
        self.assertIn("Fake &lt;Show&gt;, season 2 is done.", self.line(ck))
        self.assertEqual(self.line(ck), "")

    def test_the_message_that_waits_for_it_says_it(self):
        self.start()
        ck = self.set_password()
        tok = self.finished(self.refused)
        self.assertNotIn("act", self.svc.pulse_view(tok, act=False))         # a viewer isn't told, and it stays unseen
        self.assertIn("ended with an error", self.line(ck))
        got = json.loads(self.req("GET", f"/ui/api/pulse?t={tok}", dict(self.origin, **ck))[1])["act"]
        self.assertEqual((got["done"], got["ok"]), (True, False))
        self.assertEqual(self.line(ck), "")

    def test_a_dry_run_that_was_left_is_no_news(self):
        self.start()
        ck = self.set_password()
        for do in ("undo-preview", "queue-bulk-preview"):
            with mock.patch.object(S, "ACT_WAIT_FIRST", 0.01):
                tok, done = self.svc.act_start({"do": do}, "/", lambda: time.sleep(0.3) or {"ok": True})
            self.assertFalse(done)
            self.assertTrue(until(lambda: self.svc.act_peek(tok)["done"]))
            self.assertEqual(self.line(ck), "", do)

    def test_one_answered_at_once_is_not_owed(self):
        self.start()
        self.svc.act_runner = ok
        _, done = self.svc.act_start(dict(SEARCH), "/")
        self.assertTrue(done)
        self.assertEqual(self.svc.act_unseen(), [])

    def test_a_page_asked_again_with_its_etag_still_says_it(self):
        self.start()
        ck = self.set_password()
        self.svc.page_cache = True
        tag = self.req("GET", "/system/tasks", self.html(ck))[2]["ETag"]
        self.finished(self.refused)
        code, body, _ = self.req("GET", "/system/tasks", dict(self.html(ck), **{"If-None-Match": tag}))
        self.assertEqual(code, 200)
        self.assertIn(b"id=act-unseen", body)


if __name__ == "__main__":
    unittest.main()
