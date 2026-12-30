"""1.2.7: a push that couldn't be delivered is tried again for up to 24 hours (F18-1), and a "fixed" of quiet hours reaches
the targets that got the problem but take no digest (F18-3). A made-up receiver and clock: no network, no waiting.
Run: python3 -m unittest discover -s tests -v"""
import datetime, http.client, json, os, socket, sys, threading, unittest, urllib.error, urllib.request
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.dirname(HERE))
import _testenv  # noqa: E402,F401  each test starts clean (tests/_testenv.py)
import service as S  # noqa: E402
import test_container as C  # noqa: E402

KEY = "apply from the page failed"
MIN, HOUR = datetime.timedelta(minutes=1), datetime.timedelta(hours=1)


class Answer:
    def __init__(self, status=200):
        self.status = status

    def read(self, _n=None):
        return b"ok"

    def close(self):
        pass


class Base(C.ServiceBase):
    HOOKS = ("PR_ONE", "PR_TWO")

    def setUp(self):
        super().setUp()
        for v in ("PR_ONE", "PR_TWO", "PR_HIGH", "PR_HOME"):
            self.addCleanup(os.environ.pop, v, None)
            os.environ[v] = f"http://{v.lower()}.invalid/secret-path"
        self.cfg["notify"] = {"targets": [{"type": "webhook", "url_env": v, "details": True} for v in self.HOOKS]}
        self.down = {}                  # host -> a status, or an exception to raise
        self.got = []                   # (host, level, title, body) of what a target took
        self.asked = []                 # every host a send went to
        self.during = None              # called while a send is on its way
        p = mock.patch.object(S, "notify_open", self.receive)
        p.start()
        self.addCleanup(p.stop)
        self.svc = self.start()

    def start(self):
        C.I.wjson(self.cpath, self.cfg)
        self.svc = S.Service(self.cpath, runner=C.FakeRunner(None), clock=self.clock)
        return self.svc

    def receive(self, req, timeout=20):
        host = req.host.split(".")[0]
        self.asked.append(host)
        if self.during:
            self.during()
        bad = self.down.get(host)
        if isinstance(bad, Exception):
            raise bad
        if bad:
            raise urllib.error.HTTPError(req.full_url, bad, "no", {}, None)
        d = json.loads(req.data)
        self.got.append((host, d["level"], d["title"], d["body"]))
        return Answer()

    def later(self, delta):
        self.clock.t += delta
        self.svc._push_tick(self.clock())

    def hosts(self, level=None):
        return [g[0] for g in self.got if level in (None, g[1])]


class TriedAgain(Base):
    def test_no_answer_twice_then_taken(self):
        self.down["pr_two"] = urllib.error.URLError("refused")
        self.svc.alert(KEY, "1 of 5 changes failed")
        self.assertEqual(self.hosts(), ["pr_one"])
        self.assertEqual(len(self.svc.problems[KEY]["sent_to"]), 1)      # only the one that took it
        self.asked.clear()
        self.later(MIN / 2)
        self.assertEqual(self.asked, [])                                  # not yet
        self.later(MIN / 2)
        self.assertEqual(self.asked, ["pr_two"])                          # and never the other one again
        self.down.clear()
        self.later(4 * MIN)
        self.assertEqual(self.asked, ["pr_two"])
        self.later(MIN)
        self.assertEqual(self.hosts(), ["pr_one", "pr_two"])
        self.assertTrue(self.got[1][3].startswith("Sent late: this is from Dec "), self.got[1])
        self.assertIn("1 of 5 changes failed", self.got[1][3])
        self.assertNotIn("Sent late", self.got[0][3])
        self.assertEqual((len(self.svc.problems[KEY]["sent_to"]), self.svc.push_wait), (2, []))
        self.svc.resolve(KEY, "passed")
        self.assertEqual(sorted(self.hosts("resolved")), ["pr_one", "pr_two"])

    def test_the_times_between_the_tries_and_24_hours(self):
        self.down["pr_one"] = 503
        self.svc.alert(KEY, "x")
        t0, tries = self.clock.t, []
        for _ in range(26 * 60):
            n = len(self.asked)
            self.later(MIN)
            if len(self.asked) > n:
                tries.append(round((self.clock.t - t0) / MIN))
        self.assertEqual(tries[:6], [1, 6, 21, 81, 141, 201])
        self.assertLess(tries[-1], 24 * 60)
        self.assertGreater(tries[-1], 22 * 60)
        self.assertEqual(self.svc.push_wait, [])
        with open(os.path.join(self.svc.state_dir, "logs", "service.log"), encoding="utf-8") as fh:
            self.assertIn("not delivered in 24 hours, given up: " + KEY, fh.read())

    def wait_two_hours(self):
        """pr_two is down for two hours with three messages waiting, each then an hour from its next try"""
        self.down["pr_two"] = 500
        for k in ("a", "b"):
            self.svc.alert(k, "x", level="low")
        self.svc.alert(KEY, "x")
        for _ in range(125):
            self.later(MIN)
        self.assertEqual(len(self.svc.push_wait), 3)
        self.assertGreater(min(S.parse_iso(w["next"]) for w in self.svc.push_wait) - self.clock(), 5 * MIN)
        self.got.clear()
        self.down.clear()

    def test_a_new_message_that_arrives_opens_the_way(self):
        """1.2.10 (130)"""
        self.wait_two_hours()
        self.svc.alert("new", "x", level="low")
        self.assertEqual(self.hosts().count("pr_two"), 1)
        self.later(MIN)
        self.assertEqual((self.hosts().count("pr_two"), self.svc.push_wait), (4, []))
        self.later(HOUR)
        self.assertEqual(self.hosts().count("pr_two"), 4)                 # each once

    def test_a_send_test_that_arrives_opens_the_way(self):
        self.wait_two_hours()
        self.svc.test_notify(0)                                           # another target's: nothing moves
        self.later(MIN)
        self.assertNotIn("pr_two", self.hosts())
        with mock.patch.object(S, "delivery_result", return_value=S.WEB_PAGE_RESULT), self.assertRaises(ValueError):
            self.svc.test_notify(1)                                       # a login page took it: no delivery
        self.later(MIN)
        self.got.clear()
        self.svc.test_notify(1)
        self.start()                                                      # it was saved
        self.later(MIN)
        self.assertEqual((self.hosts().count("pr_two"), self.svc.push_wait), (4, []))

    def test_opened_in_quiet_hours(self):
        self.wait_two_hours()
        self.svc.cfg["notify"]["quiet_hours"] = f"{self.clock():%H:%M}-{self.clock() + 3 * HOUR:%H:%M}"
        self.svc.test_notify(1)
        self.got.clear()
        self.later(MIN)
        self.assertEqual([g[:2] for g in self.got], [("pr_two", "high")])
        self.assertEqual(len(self.svc.push_wait), 2)
        self.later(3 * HOUR)
        self.assertEqual(len(self.svc.push_wait), 0)

    def test_open_and_down_again(self):
        self.wait_two_hours()
        self.svc.test_notify(1)
        self.down["pr_two"] = 500
        self.asked.clear()
        for _ in range(55):
            self.later(MIN)
        self.assertEqual(self.asked, ["pr_two"])
        self.assertEqual(len(self.svc.push_wait), 3)

    def test_one_that_may_have_arrived_keeps_its_time(self):
        self.down["pr_two"] = TimeoutError()
        self.svc.alert("a", "x", level="low")
        (w,) = self.svc.push_wait
        self.assertEqual(w["unsure"], 1)
        self.down.clear()
        due = w["next"]
        self.svc.test_notify(1)
        self.assertEqual(self.svc.push_wait[0]["next"], due)

    def test_what_is_tried_again_and_what_not(self):
        for bad, again in ((429, True), (500, True), (503, True), (TimeoutError(), True), (401, False), (403, False),
                           (404, False), (400, False), (ValueError("bad url"), False)):
            with self.subTest(bad=bad):
                self.svc.push_wait, self.svc.problems, self.svc.alerts = [], {}, {}
                self.down = {"pr_one": bad}
                self.svc.alert(KEY, "x")
                self.assertEqual(len(self.svc.push_wait), int(again))
        self.assertFalse(S.delivery_again(S.WEB_PAGE_RESULT) or S.delivery_ok(S.WEB_PAGE_RESULT))

    def test_a_restart_with_something_waiting(self):
        self.down["pr_two"] = 500
        self.svc.alert(KEY, "x")
        with open(self.svc.state_path, encoding="utf-8") as fh:
            raw = fh.read()
        self.assertEqual(len(json.loads(raw)["push_wait"]), 1)
        self.assertNotIn("secret-path", raw)                              # no address, no key
        self.assertNotIn("pr_two.invalid", raw)
        self.down.clear()
        self.start()
        self.later(MIN)
        self.later(HOUR)
        self.start()
        self.later(HOUR)
        self.assertEqual(self.hosts(), ["pr_one", "pr_two"])              # each once

    def test_fixed_while_it_waited(self):
        self.down["pr_two"] = 500
        self.svc.alert(KEY, "x")
        self.down.clear()
        self.svc.resolve(KEY, "passed")
        self.later(HOUR)
        self.assertEqual([g[:2] for g in self.got], [("pr_one", "high"), ("pr_one", "resolved")])

    def test_fixed_while_the_send_was_on_its_way(self):
        """another thread fixes it during the 20 s a send can take: no push of a problem that is over waits"""
        self.down["pr_two"] = 500
        self.during = lambda: self.asked[-1] == "pr_two" and self.svc.problems and self.fix_elsewhere()
        self.svc.alert(KEY, "x")
        self.assertEqual((self.svc.push_wait, self.svc._push_busy), ([], []))

    def fix_elsewhere(self):
        self.during = None
        t = threading.Thread(target=self.svc.resolve, args=(KEY,))
        t.start()
        t.join(10)

    def test_raised_and_fixed_in_one_go(self):
        """both held back until the lock is free: the fixed one follows to who took the first, and nothing waits"""
        self.down["pr_two"] = 500
        with self.svc._quiet_lock():
            self.svc.alert(KEY, "x")
            self.svc.resolve(KEY)
        self.assertEqual([g[:2] for g in self.got], [("pr_one", "high"), ("pr_one", "resolved")])
        self.assertEqual(self.svc.push_wait, [])

    def test_a_reminder_takes_the_place_of_what_waits(self):
        self.down["pr_two"] = 500
        self.svc.alert(KEY, "old words")
        self.clock.t += 25 * HOUR
        self.svc.alert(KEY, "new words")
        self.assertEqual([w["msg"].split(".")[0] for w in self.svc.push_wait], ["new words"])
        self.down.clear()
        self.later(MIN)
        self.assertEqual(self.hosts().count("pr_two"), 1)

    def test_a_fixed_that_waits_goes_when_the_problem_is_back(self):
        self.svc.alert(KEY, "x")
        self.down["pr_two"] = 500
        self.svc.resolve(KEY)
        self.assertEqual([w["level"] for w in self.svc.push_wait], ["resolved"])
        self.svc.alert(KEY, "x again")
        self.assertEqual([w["level"] for w in self.svc.push_wait], ["high"])

    def test_digest_and_weekly_report(self):
        self.down["pr_two"] = 503
        self.svc._to_digest(self.clock(), "new release groups", "2 new groups")
        self.svc.send_digest(self.clock())
        with mock.patch.object(S.Service, "weekly_message", lambda s, d: ("Optimizearr: weekly report", "Quiet week")), \
                mock.patch.object(S.Service, "weekly_data", lambda s, now=None, covers=None: {"week": "2026-W52"}), \
                mock.patch.object(S, "render_weekly", lambda d: "x"):
            self.svc.weekly_report(self.clock())
        self.assertEqual(self.svc.digest, [])
        self.down.clear()
        self.later(MIN)
        late = [g for g in self.got if g[0] == "pr_two"]
        self.assertEqual(len(late), 2)
        self.assertIn("Release groups" if "Release groups" in late[0][3] else "release groups", late[0][3])
        self.assertIn("Quiet week", late[1][3])

    def test_quiet_hours_between_the_tries(self):
        """a low one waits for their end; a high one doesn't"""
        self.svc.cfg["notify"]["quiet_hours"] = "23:00-07:00"
        self.clock.t = self.clock.t.replace(hour=22, minute=58)
        self.down["pr_two"] = 500
        self.svc.alert("new release groups", "2 new groups", level="low")
        self.svc.alert(KEY, "x")
        self.later(MIN)
        self.down.clear()
        self.later(6 * MIN)
        self.assertEqual([g[1] for g in self.got if g[0] == "pr_two"], ["high"])
        self.later(3 * HOUR)
        self.assertEqual(len(self.svc.push_wait), 1)
        self.later(5 * HOUR)
        self.assertEqual([g[1] for g in self.got if g[0] == "pr_two"], ["high", "low"])

    def test_a_dead_target_costs_one_send_a_tick(self):
        self.down["pr_two"] = 500
        for k in ("a", "b", "c"):
            self.svc.alert(k, "x", level="low")
        self.asked.clear()
        self.later(MIN)
        self.assertEqual(self.asked, ["pr_two"])
        self.assertEqual({w["tries"] for w in self.svc.push_wait}, {2})

    def test_todays_settings_decide(self):
        """removed, muted, or high only since: it doesn't go out"""
        targets = self.svc.cfg["notify"]["targets"]
        for change in (lambda: targets.pop(), lambda: targets[1].update(min_level="high"),
                       lambda: targets[1].update(only=["leaving soon"]), lambda: self.svc.set_mute("a", "1")):
            with self.subTest():
                targets[:] = [{"type": "webhook", "url_env": v} for v in self.HOOKS]
                self.svc.push_wait, self.svc.alerts, self.down = [], {}, {"pr_two": 500}
                self.svc.alert("a", "x", level="low")
                self.assertEqual(len(self.svc.push_wait), 1)
                self.down, self.asked[:] = {}, []
                change()
                self.later(MIN)
                self.assertEqual((self.asked, self.svc.push_wait), ([], []))

    def test_a_target_without_details_still_gets_none(self):
        self.svc.cfg["notify"]["targets"] = [{"type": "webhook", "url_env": "PR_ONE"}]
        self.down["pr_one"] = 500
        self.svc.alert(KEY, "Some Film failed")
        self.down.clear()
        self.later(MIN)
        self.assertNotIn("Some Film", self.got[0][3])
        self.assertIn("Sent late", self.got[0][3])

    def test_not_more_than_50_wait_and_high_ones_stay(self):
        self.down["pr_one"] = 500
        self.svc.alert(KEY, "x")
        for i in range(60):
            self.svc.alert(f"low {i}", "x", level="low")
        self.assertEqual(len(self.svc.push_wait), S.PUSH_WAIT_MAX)
        self.assertEqual((self.svc.push_wait[0]["key"], self.svc.push_wait[1]["key"]), (KEY, "low 11"))

    def test_the_tick_does_it_and_a_damaged_file_is_no_crash(self):
        self.down["pr_two"] = 500
        self.svc.alert(KEY, "x")
        self.down.clear()
        self.clock.t += MIN
        self.svc.tick()
        self.assertEqual(self.hosts("high"), ["pr_one", "pr_two"])
        ok = {"id": "a", "key": "k", "level": "low", "title": "t", "msg": "m", "at": "2026-12-01T10:00:00",
              "next": "2026-12-01T10:00:00", "until": None}
        for bad in (None, {}, "x", ["x"], [{}], [dict(ok, at="soon")], [dict(ok, level="loud")], [dict(ok, until="x")],
                    [dict(ok, msg=3)]):
            self.assertEqual(S.push_wait_load(bad, S.parse_iso("2026-12-01T11:00:00")), [], bad)
        self.assertEqual(S.push_wait_load([ok], S.parse_iso("2026-12-01T11:00:00"))[0]["tries"], 0)

    def test_the_clock_goes_back(self):
        self.down["pr_two"] = 500
        self.svc.alert(KEY, "x")
        self.down.clear()
        prev, self.clock.t = self.clock.t, self.clock.t - 5 * HOUR
        self.svc._clock_jumped_back(prev, self.clock())
        self.later(2 * MIN)
        self.assertEqual(self.hosts("high"), ["pr_one", "pr_two"])


class NoEndlessCopies(Base):
    """a target that takes the message and answers too late: at most two of it, whatever happens"""
    LATE = (TimeoutError(), http.client.RemoteDisconnected("x"), ConnectionResetError(), http.client.IncompleteRead(b""),
            BrokenPipeError())

    def copies(self, hours=26, restart=False):
        for _ in range(hours * 12):
            if restart:
                self.start()
            self.later(5 * MIN)
        return self.asked.count("pr_two")

    def test_at_most_two(self):
        for err in self.LATE:
            for restart in (False, True):
                with self.subTest(err=err, restart=restart):
                    self.svc.push_wait, self.svc.problems, self.svc.alerts = [], {}, {}
                    self.svc.save()
                    self.asked.clear()
                    self.down = {"pr_two": err}
                    self.svc.alert(KEY, "x")
                    self.assertEqual(self.copies(3 if restart else 26, restart), 2)
                    self.assertEqual(self.svc.push_wait, [])
        with open(os.path.join(self.svc.state_dir, "logs", "service.log"), encoding="utf-8") as fh:
            self.assertIn("it may have arrived, and isn't sent again: " + KEY, fh.read())

    def test_not_reached_first_and_late_after(self):
        """tries that never got there don't count: two that may have arrived do"""
        self.down["pr_two"] = urllib.error.URLError("refused")
        self.svc.alert(KEY, "x")
        self.later(MIN)
        self.later(5 * MIN)
        self.assertEqual(self.copies(0), 3)
        self.down["pr_two"] = TimeoutError()
        self.assertEqual(self.copies(), 5)

    def test_it_hears_the_fixed_one(self):
        """it probably has the alert, so it gets the "fixed" too"""
        self.down["pr_two"] = TimeoutError()
        self.svc.alert(KEY, "x")
        self.down.clear()
        self.svc.resolve(KEY)
        self.assertEqual(self.hosts("resolved"), ["pr_one", "pr_two"])
        self.down["pr_two"] = 500                                  # the same when a later try was the late one
        self.svc.alert(KEY, "x")
        self.down["pr_two"] = TimeoutError()
        self.later(MIN)
        self.down.clear()
        self.svc.resolve(KEY)
        self.assertEqual(self.hosts("resolved"), ["pr_one", "pr_two"] * 2)

    def test_urllib_tells_the_two_apart(self):
        """a real listener that takes the request and says nothing, and a port nobody listens on"""
        with socket.create_server(("127.0.0.1", 0)) as srv:
            url = f"http://127.0.0.1:{srv.getsockname()[1]}/x"
            with self.assertRaises(TimeoutError) as late:
                urllib.request.urlopen(url, b"x", timeout=0.2)
        with self.assertRaises(urllib.error.URLError) as gone:
            urllib.request.urlopen(url, b"x", timeout=0.2)
        for e, unsure in ((late.exception, True), (gone.exception, False)):
            res = S.delivery_result(None, e)
            self.assertTrue(S.delivery_again(res), res)
            self.assertEqual(S.delivery_unsure(res), unsure, res)


class FixedAndOpenAgain(Base):
    def test_a_fixed_that_failed_while_the_problem_came_back(self):
        self.svc.alert(KEY, "x")
        self.down["pr_two"] = 500

        def back():
            self.during = None
            t = threading.Thread(target=self.svc.alert, args=(KEY, "x again"))
            t.start()
            t.join(10)
        self.during = lambda: self.asked[-1] == "pr_two" and back()
        self.svc.resolve(KEY)
        self.assertIn(KEY, self.svc.problems)
        self.assertEqual([w["level"] for w in self.svc.push_wait], ["high"])
        self.down.clear()
        self.later(HOUR)
        self.assertEqual([g[1] for g in self.got if g[0] == "pr_two"], ["high", "high"])


    def test_a_disk_problem_has_two_names(self):
        """the "fixed" of "Disk nearly full" waits, and the same problem opens again as "disk running out" """
        self.svc.alert(S.DISK_ALERT, "disk1 is 97% full", part=S.DISK_LOW_ALERT)
        self.svc.problems[S.DISK_ALERT].update(part=S.DISK_LOW_ALERT, days_told=False)              # as the disk check keeps it
        self.down["pr_two"] = 500
        self.svc.resolve(S.DISK_ALERT)
        self.assertEqual([(w["key"], w["level"]) for w in self.svc.push_wait], [(S.DISK_LOW_ALERT, "resolved")])
        self.svc.alert(S.DISK_ALERT, "disk1 is full in 3 days")
        self.down.clear()
        self.later(HOUR)
        self.assertEqual([g[1] for g in self.got if g[0] == "pr_two"], ["high", "high"])


class UrgentFirst(Base):
    """an urgent alert doesn't wait for the hour that older messages are at"""
    def setUp(self):
        super().setUp()
        self.down["pr_two"] = 500
        self.svc.alert("low 1", "x", level="low")
        for _ in range(120):                        # its tries are an hour apart by now
            self.later(MIN)

    def test_it_starts_the_times_again_for_all_that_wait(self):
        self.svc.alert(KEY, "urgent")
        t0, tries = self.clock.t, []
        self.assertEqual(len({w["next"] for w in self.svc.push_wait}), 1)
        for _ in range(150):
            n = len(self.asked)
            self.later(MIN)
            if len(self.asked) > n:
                self.assertEqual(len(self.asked) - n, 1)                       # one failed send a try, for both
                tries.append(round((self.clock.t - t0) / MIN))
        self.assertEqual(tries, [1, 6, 21, 81, 141])

    def test_it_arrives_after_a_minute(self):
        self.svc.alert(KEY, "urgent")
        self.down.clear()
        self.later(MIN)
        self.assertEqual([g[1] for g in self.got if g[0] == "pr_two"], ["low", "high"])

    def test_a_low_one_joins_the_others(self):
        was = self.svc.push_wait[0]["next"]
        self.svc.alert("low 2", "x", level="low")
        self.assertEqual([w["next"] for w in self.svc.push_wait], [was, was])
        self.assertGreater(self.svc.push_wait[0]["tries"], 3)

    def test_the_24_hours_of_the_others_go_on(self):
        until = self.svc.push_wait[0]["until"]
        self.svc.alert(KEY, "urgent")
        self.assertEqual(self.svc.push_wait[0]["until"], until)


class SmallPoints(Base):
    def test_an_address_that_cant_be_read_for_a_moment(self):
        self.down["pr_two"] = 500
        self.svc.alert(KEY, "x")
        url = os.environ.pop("PR_TWO")
        self.down.clear()
        self.later(MIN)
        self.later(HOUR)
        self.assertEqual((len(self.svc.push_wait), self.hosts()), (1, ["pr_one"]))
        os.environ["PR_TWO"] = url
        self.later(MIN)
        self.assertEqual((self.svc.push_wait, self.hosts()), ([], ["pr_one", "pr_two"]))

    def test_it_doesnt_wait_for_an_address_for_ever(self):
        """also one held back by quiet hours, which has no 24 hours of its own yet"""
        tid = S.target_id(self.svc.cfg["notify"]["targets"][1])
        self.svc._push_add(tid, KEY, "resolved", "t", "m", self.clock(), held=True)
        os.environ.pop("PR_TWO")
        self.later(MIN)
        self.later(23 * HOUR)
        self.assertEqual(len(self.svc.push_wait), 1)
        self.later(2 * HOUR)
        self.assertEqual(self.svc.push_wait, [])

    def test_a_private_trackers_address_is_sent_and_kept_as_its_host(self):
        self.down["pr_two"] = 500
        line = "made-up torrent: http://tracker.invalid:8080/abc123passkey/announce said no"
        self.svc.alert(KEY, line)
        self.svc.alert("queue_clean", line, level="digest")
        lib = self.svc._lib_names()[0]
        self.svc.jobs["fleet"] = {"lib_down": {"libs": [lib], "at": S.iso(self.clock())}}
        self.svc._app_down("fleet", self.clock(), f"{lib} can't be read: {line}")
        self.assertIn("[address hidden]", self.svc.problems[S.APP_DOWN_ALERT]["lead"])
        tid = S.target_id(self.svc.cfg["notify"]["targets"][1])
        self.svc._push_add(tid, KEY, "low", line, line, self.clock())
        self.svc.save()
        self.assertTrue(self.got and self.svc.push_wait)
        said = [str(self.got), str(self.svc.push_wait), str(self.svc.problems), str(self.svc.digest)]
        for d, _, names in os.walk(self.cfg["state_dir"]):
            for n in names:
                with open(os.path.join(d, n), errors="replace") as fh:
                    said.append(n + ": " + fh.read())
        self.assertIn("tracker.invalid:8080/[address hidden]", said[0])
        self.assertEqual([x[:200] for x in said if "abc123passkey" in x], [])

    def test_a_long_digest_ends_at_a_line(self):
        self.down["pr_two"] = 500
        text = "\n".join(f"- line {i:04} of the made-up digest" for i in range(300))
        self.svc._ntfy("Optimizearr: digest", text, "low", "digest")
        kept = self.svc.push_wait[0]["msg"]
        self.assertLessEqual(len(kept), 4000)
        self.assertTrue(kept.endswith("\n… and more"), kept[-60:])
        self.assertTrue(kept[:-len("\n… and more")].endswith("of the made-up digest"), kept[-60:])

    def test_a_dead_target_leaves_room_in_the_delivery_log(self):
        """eight waiting messages that began at different times cost one failed row a try, not eight"""
        self.down["pr_two"] = 500
        for i in range(8):
            self.svc.alert(f"low {i}", "x", level="low")
            self.later(7 * MIN)
        self.asked.clear()
        for _ in range(22 * 12):                                     # an hour is left of the 24 they wait
            self.later(5 * MIN)
        self.assertLessEqual(len(self.asked), 25)
        self.assertEqual(len({w["next"] for w in self.svc.push_wait}), 1)
        self.assertEqual(len(self.svc.push_wait), 8)
        self.down.clear()
        self.got.clear()
        self.later(HOUR)
        self.assertEqual(self.hosts(), ["pr_two"] * 8)
        self.assertEqual(self.svc.push_wait, [])

    def test_the_clock_went_back_while_the_service_was_off(self):
        self.down["pr_two"] = 500
        self.svc.alert(KEY, "made-up words")
        t0 = self.clock.t
        for back, kept in ((datetime.timedelta(hours=20), 1), (datetime.timedelta(days=300), 0)):
            self.clock.t = t0 - back
            self.start()
            self.assertEqual(len(self.svc.push_wait), kept)
        self.svc._push_tick(self.clock())
        with open(self.svc.state_path, encoding="utf-8") as fh:
            self.assertEqual(json.load(fh)["push_wait"], [])


class FixedInQuietHours(Base):
    HOOKS = ("PR_ONE",)

    def setUp(self):
        super().setUp()
        self.svc.cfg["notify"]["targets"].append(
            {"type": "webhook", "url_env": "PR_HIGH", "min_level": "high", "details": True})
        self.svc.cfg["notify"]["quiet_hours"] = "23:00-07:00"
        self.clock.t = self.clock.t.replace(hour=22, minute=0)
        self.svc.alert(KEY, "x")
        self.assertEqual(sorted(self.hosts()), ["pr_high", "pr_one"])
        self.got.clear()
        self.clock.t += 2 * HOUR

    def test_the_high_only_target_hears_it_when_they_end(self):
        self.svc.resolve(KEY, "passed")
        self.later(HOUR)
        self.assertEqual(self.got, [])
        self.start_again()
        self.later(6 * HOUR)
        self.assertEqual([g[:2] for g in self.got], [("pr_high", "resolved")])      # the other one has it in its digest
        self.assertIn("held back by quiet hours", self.got[0][3])
        self.svc.send_digest(self.clock())
        self.assertEqual(self.hosts(), ["pr_high", "pr_one"])
        self.assertIn("Fixed: ", self.got[1][3])

    def start_again(self):
        self.cfg["notify"] = self.svc.cfg["notify"]
        self.start()

    def test_it_is_back_before_they_end(self):
        self.svc.resolve(KEY)
        self.svc.alert(KEY, "x again")
        self.got.clear()
        self.later(8 * HOUR)
        self.assertEqual(self.got, [])

    def test_muted_or_a_target_that_never_got_it(self):
        self.svc.set_mute(KEY, "1") if KEY in {r["key"] for r in self.svc.notify_log()} else self.fail("not in the log")
        self.svc.resolve(KEY)
        self.assertEqual(self.svc.push_wait, [])
        self.svc._save_mutes({})
        self.down["pr_high"] = 401
        self.svc.alert(KEY, "x")
        self.down.clear()
        self.svc.resolve(KEY)
        self.assertEqual(self.svc.push_wait, [])


class FailingTarget(Base):
    """F18-6: a target that takes no messages is a row on To fix, and its own row on Notifications says so"""

    def rows(self):
        return [i for i in self.svc.fix_items() if i["area"] == "notify"]

    def test_three_in_a_row(self):
        self.down["pr_two"] = 401
        for n, k in enumerate(("a", "b", "c")):
            self.assertEqual(self.rows(), [], n)
            self.svc.alert(k, "x")
        (row,) = self.rows()
        self.assertEqual(row["what"], "The webhook takes no messages")
        self.assertIn("Its last 3 messages didn't arrive. The webhook refused it: the token or webhook URL is wrong",
                      row["detail"])
        self.assertEqual(row["notify_test"], 1)                                     # that one, not the first webhook
        self.assertNotIn("pr_two.invalid", json.dumps(row))
        self.assertEqual(self.svc.fix_counts().get("notify"), 1)
        h = S.fix_actions(row)
        self.assertIn("action='/settings/notify-test'", h)
        self.assertIn("Send test", h)
        with self.assertRaises(ValueError):
            self.svc.test_notify(1)                                                 # still down: it stays
        self.assertEqual(len(self.rows()), 1)
        self.down.clear()
        self.svc.test_notify(1)
        self.assertEqual(self.rows(), [])

    def test_a_day_without_one(self):
        self.svc.alert("a", "x")
        self.down["pr_two"] = 503
        self.clock.t += 23 * HOUR
        self.svc.alert("b", "x")
        self.assertEqual(self.rows(), [])
        self.clock.t += HOUR
        self.svc.alert("c", "x")
        (row,) = self.rows()
        self.assertIn("2 messages wait and are sent again for up to 24 hours.", row["detail"])

    def test_not_for_a_removed_target_or_an_old_log(self):
        self.down["pr_two"] = 401
        for k in ("a", "b", "c"):
            self.svc.alert(k, "x")
        gone = self.svc.cfg["notify"]["targets"].pop()
        self.assertEqual(self.rows(), [])
        self.svc.cfg["notify"]["targets"].append(gone)
        self.assertEqual(len(self.rows()), 1)
        rows = [dict(r, id="") for r in self.svc.notify_log()]                      # as 1.2.6 wrote them
        self.assertEqual(S.target_health(rows), {})

    def test_the_targets_own_row(self):
        self.svc.alert("a", "x")
        self.down["pr_two"] = 500
        self.svc.alert("b", "x")
        self.svc.alert("c", "x")
        view = S.settings_view(self.svc)
        one, two = [t["health"] for t in view["target_saved"]]
        self.assertEqual((one["failed"], one["bad"], one.get("waits")), (0, False, None))
        self.assertEqual((two["failed"], two["bad"], two["waits"]), (2, False, 2))
        h = S.target_health_html(two)
        for w in ("Last 2 messages failed", "Last delivered ", "2 messages wait to be sent again"):
            self.assertIn(w, h)
        self.assertNotIn("failed", S.target_health_html(one))
        self.assertEqual(S.target_health_html(None), "")

    def test_the_old_ntfy_address(self):
        self.svc.cfg["notify"] = {"ntfy_url": "http://pr_one.invalid/secret-path"}
        self.down["pr_one"] = 403
        for k in ("a", "b", "c"):
            self.svc.alert(k, "x")
        (row,) = self.rows()
        self.assertEqual((row["what"], "notify_test" in row), ("ntfy takes no messages", False))
        self.assertNotIn("Send test", row["fix"])
        self.down["pr_one"] = 503
        self.svc.alert("d", "x")
        self.assertIn("1 message waits and is sent again", self.rows()[0]["detail"])       # one id in the log and the queue


class LongMessages(unittest.TestCase):
    """F18-7: a target's own limit cuts at the end of a line, says so, and the link stays"""
    BASE = "http://192.0.2.7:8484"

    def text(self, t, body, link=True, level="low"):
        if link and t["type"] != "pushover":
            body += f"\nOpen: {self.BASE}/"
        return json.loads(S.target_request(t, "http://x.invalid/y", "Daily digest", body, level, "digest", self.BASE).data)

    def test_a_5000_character_digest(self):
        lines = [f"Line {i}: a_title (2020) with *stars* and more" for i in range(110)]
        body = "\n".join(lines)
        self.assertGreater(len(body), 4800)
        for t, get, room, esc in (
                ({"type": "discord"}, lambda d: d["content"], 2000, S.discord_escape),
                ({"type": "discord", "embeds": True}, lambda d: d["embeds"][0]["description"], 4000, S.discord_escape),
                ({"type": "telegram", "chat_id": "1"}, lambda d: d["text"], 4096, str),
                ({"type": "slack"}, lambda d: d["text"], 3900, S.slack_escape),
                ({"type": "pushover"}, lambda d: d["message"], 1024, str)):
            with self.subTest(t=t):
                d = self.text(t, body)
                got = get(d)
                self.assertLessEqual(len(got), room)
                self.assertGreater(len(got), room - 120)
                rows = got.split("\n")
                if t["type"] == "pushover":
                    self.assertEqual(d["url"], self.BASE + "/")
                else:
                    self.assertEqual(rows.pop(), f"Open: {self.BASE}/")
                self.assertEqual(rows.pop(), "… and more on the status page")
                self.assertIn(rows[-1], [esc(x) for x in lines])             # a whole line
                short = get(self.text(t, "Two\nlines"))
                self.assertNotIn("and more", short)
                self.assertIn("Two\nlines", short)

    def test_one_long_line_and_one_long_word(self):
        got = self.text({"type": "discord"}, "Failed:\n" + "some_word " * 600)["content"]
        self.assertGreater(len(got), 1900)
        self.assertIn("some\\_word\n… and more on the status page\nOpen: ", got)
        for n in range(1990, 2002):                                         # never half of an escaped character
            got = self.text({"type": "discord"}, "a" * (n % 2) + "_" * n)["content"]
            word = got.split("\n")[1]
            self.assertEqual(len(word.lstrip("a")) % 2, 0, n)
            self.assertLessEqual(len(got), 2000)

    def test_the_household_is_not_sent_to_a_page_it_cant_open(self):
        got = self.text({"type": "pushover", "only": ["leaving soon"]}, "One title\n" * 200)["message"]
        self.assertTrue(got.endswith("One title\n… and more"), got[-60:])


if __name__ == "__main__":
    unittest.main()
