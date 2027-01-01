"""What counts against the upgrade search's daily and hourly limit (1.3.1): searches sent from the page (S5), and those of the
real last day while the server's clock runs ahead (S7). docs/upgrade-search.md, "Pace". Made-up names."""
import datetime, json, os, sys, time, unittest
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.dirname(HERE))
import _testenv  # noqa: E402,F401
import arrtool as T  # noqa: E402
import service as S  # noqa: E402
import test_sweep_batch_checks as SB  # noqa: E402

DAY = 86400


class Page(SB._Sweep):
    def pressed(self, *agos, name="MoviesSearch", phase="attempt"):
        d = os.path.join(self.model.state_dir, "journals")
        os.makedirs(d, exist_ok=True)
        for ago in agos:
            at = datetime.datetime.fromtimestamp(time.time() - ago)
            with open(os.path.join(d, f"actions-{at:%Y%m%d}.jsonl"), "a") as fh:
                fh.write(json.dumps({"at": at.isoformat(), "path": "/command", "phase": phase, "body": {"name": name}}) + "\n")

    def test_page_searches_use_up_the_daily_limit(self):
        self.pressed(60, 7200)
        self.pressed(60, phase="ok")
        self.pressed(60, name="RefreshMovie")
        self.pressed(DAY + 60)
        out = self.sweep(max_searches_per_day=3, max_searches_per_hour=0)
        self.assertEqual(self.calls, ["radarr:3:"], out)
        self.assertIn("3 searches in the last 24 h (limit 3); the rest of this batch waits", out)
        with open(self.st_path) as fh:
            self.assertFalse([k for k in json.load(fh) if k.startswith(T.PAGE_KEY)])      # never saved as the search's own

    def test_and_the_hourly_one(self):
        self.pressed(60, 7200)
        out = self.sweep(max_searches_per_day=0, max_searches_per_hour=2)
        self.assertEqual(self.calls, ["radarr:3:"], out)

    def test_one_sent_from_the_page_during_a_batch_counts_at_once(self):
        def search(model, cli, app, r, near):
            self.pressed(0)
            return self.search(model, cli, app, r, near)
        out = self.sweep(search, max_searches_per_day=2, max_searches_per_hour=0)
        self.assertEqual(self.calls, ["radarr:3:"], out)

    def test_not_countable_holds_a_search_with_a_limit_and_says_why(self):
        name = f"actions-{datetime.date.today():%Y%m%d}.jsonl"
        os.makedirs(os.path.join(self.model.state_dir, "journals", name))             # can't be read as a file
        why = T.with_page_searches(self.model, {})
        self.assertIn(f"journals/{name} can't be read", why)
        for sw in ({"max_searches_per_day": 5}, {"max_searches_per_hour": 5}):
            self.assertEqual(T.sweep_guards(self.model, {}, sw, why), why)
            self.assertEqual(T.cap_room(why, sw, 1), ("full", why))
        self.assertEqual(T.cap_room(why, {}, 1), ("ok", ""))
        word, plain, _ = S.sweep_reason_words("waiting", why)
        self.assertIn("the searches sent from the page can't be counted", plain)
        self.assertEqual(word, "waiting on a safety check")
        out = self.sweep(max_searches_per_day=0, max_searches_per_hour=0)             # no limit: nothing to keep
        self.assertEqual(self.calls, ["radarr:3:", "radarr:1:"], out)

    def test_a_damaged_line_of_a_search_counts(self):
        self.pressed(60)
        d = os.path.join(self.model.state_dir, "journals")
        with open(os.path.join(d, os.listdir(d)[0]), "a") as fh:
            fh.write('{"path": "/command", "phase": "attempt", "body": {"name": "MoviesSearch"\n')
        self.assertEqual(len(T.page_searches(self.model.state_dir, time.time() - DAY)), 2)

    def test_one_stamped_by_a_clock_that_ran_ahead_counts_for_one_day_only(self):
        """not all the time until its date comes (a day again then), and not at once as if it was never sent"""
        real, off, sd = time.time, [0], self.model.state_dir
        self.pressed(-60 * DAY, -60 * DAY)
        d = os.path.join(sd, "journals")
        with open(os.path.join(d, os.listdir(d)[0]), "a") as fh:         # and a damaged one from that day
            fh.write('{"path": "/command", "phase": "attempt", "body": {"name": "MoviesSearch"\n')
        self.pressed(60)
        with mock.patch("time.time", lambda: real() + off[0]):
            count = lambda **kw: len(T.page_searches(sd, time.time() - DAY, **kw))                 # noqa: E731
            self.assertEqual(count(), 4)
            self.assertFalse(os.path.exists(os.path.join(sd, T.PAGE_AHEAD_FILE)))                  # who only looks writes nothing
            self.assertEqual(count(note=True), 4)
            for days, n in ((0.9, 4), (1.1, 0), (30, 0), (58.5, 0), (60.01, 3), (70, 0)):
                off[0] = days * DAY
                self.assertEqual(count(note=days != 30), n, days)
            self.assertEqual(T.load_json(os.path.join(sd, T.PAGE_AHEAD_FILE), "x"), {})

    def test_a_clock_that_was_behind_hides_no_search_of_today(self):
        """every right row looked ahead then, and was noted as first seen days ago"""
        real, off, sd = time.time, [0], self.model.state_dir
        self.pressed(3600, 7200)
        d = os.path.join(sd, "journals")
        with open(os.path.join(d, sorted(os.listdir(d))[-1]), "a") as fh:        # a damaged one too
            fh.write('{"path": "/command", "phase": "attempt", "body": {"name": "MoviesSearch"\n')
        with mock.patch("time.time", lambda: real() + off[0]):
            for behind in (2 * DAY, 2000 * DAY):
                off[0] = -behind
                self.assertEqual(S.searches_last_day(sd, time.time()), 3)
                off[0] = 300
                self.assertEqual(S.searches_last_day(sd, time.time()), 3, behind)
                self.assertEqual(len(T.page_searches(sd, time.time() - DAY, note=True)), 3)

    def test_the_search_and_the_page_write_down_when_it_was_first_seen(self):
        self.pressed(-60 * DAY)
        p = os.path.join(self.model.state_dir, T.PAGE_AHEAD_FILE)
        self.sweep(max_searches_per_day=5, max_searches_per_hour=0)
        self.assertEqual(len(T.load_json(p, "x")), 1)
        os.remove(p)
        self.assertEqual(S.searches_last_day(self.model.state_dir, time.time()), 3)                # two of them the run's own
        self.assertEqual(len(T.load_json(p, "x")), 1)

    def test_the_reason_says_how_many_came_from_the_page(self):
        self.pressed(60, 60)
        st = T.with_page_searches(self.model, {"radarr:9:": time.time() - 7200})
        why = T.sweep_guards(self.model, {}, {"max_searches_per_day": 3}, st)
        self.assertEqual(why, "3 searches in the last 24 h (limit 3, 2 from the page)")
        self.assertIn("Limit reached: 3 searches a day, with the 2 sent from the page.", S.sweep_reason_words("waiting", why)[1])
        why = T.sweep_guards(self.model, {}, {"max_searches_per_hour": 2}, st)
        self.assertIn("Limit reached: 2 searches an hour, with the 2 sent from the page.", S.sweep_reason_words("waiting", why)[1])
        self.assertIn("Limit reached: 3 searches a day. It", S.sweep_reason_words("waiting", "3 searches in the last 24 h (limit 3)")[1])


class Clock(SB._Sweep):
    def test_a_jump_ahead_starts_no_new_day(self):
        self.seed_state(1)
        real, off = time.time, [0]

        def search(*a):
            off[0] = 26 * 3600
            return self.search(*a)
        with mock.patch("time.time", lambda: real() + off[0]):
            out = self.sweep(search, max_searches_per_day=2, max_searches_per_hour=0)
        self.assertEqual(self.calls, ["radarr:3:"], out)
        self.assertIn("the server's clock jumped ahead by 26.0 hours", out)

    def test_nor_for_the_number_of_one_kind(self):
        real, off = time.time, [0]

        def search(*a):
            off[0] = 26 * 3600
            return self.search(*a)
        with mock.patch("time.time", lambda: real() + off[0]):
            out = self.sweep(search, max_searches_per_day=0, max_searches_per_hour=0, lanes={"x264": 1})
        self.assertEqual(self.calls, ["radarr:3:"], out)


class Day(unittest.TestCase):
    def setUp(self):
        self.wall, self.timer, self.boot, self.state = 1.8e9, 5000.0, 77, {}
        for name, fn in (("running_timer", lambda: self.timer), ("boot_number", lambda: self.boot)):
            p = mock.patch.object(T, name, fn)
            p.start()
            self.addCleanup(p.stop)
        for p in (mock.patch("time.time", lambda: self.wall), mock.patch("builtins.print")):
            p.start()
            self.addCleanup(p.stop)

    def go(self, seconds, jump=0):
        self.wall += seconds + jump
        self.timer += seconds

    def day(self):
        return T.SweepDay(None, self.state)

    def test_a_right_clock_changes_nothing(self):
        d = self.day()
        self.go(3 * DAY)
        self.assertEqual(d.now(), self.wall)
        self.go(60, jump=300)                          # a small correction
        self.assertEqual(d.now(), self.wall)

    def test_a_jump_is_taken_off_until_the_clock_is_set_back(self):
        d = self.day()
        self.go(60, jump=30 * 3600)
        self.assertEqual(d.now(), self.wall - 30 * 3600)
        self.go(3600)
        self.assertEqual(d.now(), self.wall - 30 * 3600)
        self.go(60, jump=-30 * 3600)
        self.assertEqual(d.now(), self.wall)

    def test_or_for_a_day_so_a_sleeping_server_is_never_held_for_good(self):
        d = self.day()
        self.go(60, jump=400 * DAY)
        d.now()
        self.go(DAY - 1)
        self.assertEqual(d.now(), self.wall - 400 * DAY)
        self.go(2)
        self.assertEqual(d.now(), self.wall)

    def test_a_next_run_knows_it_unless_the_machine_was_started_again(self):
        self.day()
        self.go(3600, jump=30 * 3600)                  # while no search ran
        self.assertEqual(self.day().now(), self.wall - 30 * 3600)
        self.assertEqual(self.day().now(), self.wall - 30 * 3600)
        self.assertTrue(all(isinstance(v, (int, float)) and k.startswith("_") for k, v in self.state.items()))
        self.assertEqual(T.searches_today(self.state), 0)
        self.boot, self.timer = 78, 10.0
        self.assertEqual(self.day().now(), self.wall)
        self.boot = None
        self.assertEqual(self.day().now(), self.wall)

    def test_a_clock_ahead_deletes_none_of_the_real_searches(self):
        T.note_searches(self.state, "radarr:1:", self.wall, 3)
        T.note_searches(self.state, "radarr:2:", self.wall + 3 * DAY)      # sent while the clock was ahead
        T.stamps_to_now(self.state, {}, self.wall)
        self.assertEqual(T.searches_today(self.state, self.wall), 4)
        T.note_searches(self.state, "radarr:2:", self.wall + 9 * DAY)
        self.assertEqual(sorted(self.state), ["radarr:1:", "radarr:2:"])


if __name__ == "__main__":
    unittest.main()
