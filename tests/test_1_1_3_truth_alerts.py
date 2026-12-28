"""1.1.3 (U7-01, U7-02, U7-04): the Apps check's alert is "fixed" only when nothing is left, a library that stays down
is alerted on after a second look, and the 7-day upgrade count is the whole count. Offline; made-up names only."""
import datetime, json, os, sys, unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, ROOT)
sys.path.insert(0, HERE)
import _testenv  # noqa: E402,F401  each test starts clean (tests/_testenv.py)
import arrtool as T  # noqa: E402
import service as S  # noqa: E402
import test_container as C  # noqa: E402
import test_fleet_guards as FG  # noqa: E402
import test_integration as I  # noqa: E402


def line(health=0, new=0, danger=0, down=0, what="radarr health"):
    return (f"FLEET: {danger} danger, 19 warning(s), {health} health error(s) on 13 instance(s), {new} new"
            + (f": {what}" if new else "") + (f"; {down} not reachable" if down else ""))


class FleetAlert(C.ServiceBase):
    def svc(self):
        svc = self.service(jobs={"fleet": {"every_hours": 6}})
        self.got = []
        svc.notifier = lambda title, msg: self.got.append((title, msg))
        return svc

    def run_fleet(self, svc, rc, *lines):
        svc.runner.rcs["fleet"], svc.runner.lines = rc, {"fleet": list(lines)}
        svc.run_job("fleet")

    def test_errors_that_remain_keep_the_problem_open(self):
        svc = self.svc()
        self.run_fleet(svc, 1, line(26, 26))
        self.clock.advance(hours=6)
        self.run_fleet(svc, 0, line(26, 0))
        self.assertIn("fleet problems", svc.problems)
        self.run_fleet(svc, 0, line(3, 0))
        self.assertIn("3 app health errors", svc.problems["fleet problems"]["msg"])       # today's words
        self.assertEqual(len(self.got), 1, self.got)                                      # and no push for them
        self.run_fleet(svc, 0, line(0, 0, danger=1))
        self.assertIn("fleet problems", svc.problems)
        self.run_fleet(svc, 0, line(0, 0, down=1))                                        # a library wasn't read
        self.assertIn("fleet problems", svc.problems)
        self.run_fleet(svc, 0, line(0, 0))
        self.assertNotIn("fleet problems", svc.problems)
        self.assertIn("fixed: App problems", self.got[-1][0])

    def test_what_was_not_checked_is_not_solved(self):
        """1.2.10 (S10-3)"""
        svc = self.svc()
        self.run_fleet(svc, 1, line(1, 1))
        self.run_fleet(svc, 0, "NOT CHECKED: prowlarr", line(0, 0))
        self.assertIn("fleet problems", svc.problems)
        self.assertEqual(len(self.got), 1, self.got)
        self.run_fleet(svc, 0, line(0, 0))
        self.assertNotIn("fleet problems", svc.problems)

    def test_no_problem_open_and_nothing_new_says_nothing(self):
        svc = self.svc()
        self.run_fleet(svc, 0, line(26, 0))
        self.assertEqual((self.got, svc.problems), ([], {}))

    def test_something_new_is_pushed_while_another_problem_is_open(self):
        svc = self.svc()
        self.run_fleet(svc, 1, line(26, 26))
        since = svc.problems["fleet problems"]["since"]
        self.clock.advance(hours=6)
        self.run_fleet(svc, 1, line(27, 1))
        self.assertEqual(len(self.got), 2)
        self.assertEqual(svc.problems["fleet problems"]["since"], since)

    def test_a_library_down_is_looked_at_again_soon_then_alerted(self):
        svc = self.svc()
        self.run_fleet(svc, 0, "LOOK AGAIN: radarr-4k", line(down=1))
        self.assertEqual(self.got, [])
        self.assertLessEqual((svc.next["fleet"] - self.clock()).total_seconds(), S.FLEET_LOOK_AGAIN)
        t = self.clock().isoformat(timespec="seconds")
        self.clock.advance(minutes=4)
        self.run_fleet(svc, 1, f"NOT ANSWERING: radarr-4k | Radarr | {t} | connection refused",
                       line(new=1, down=1, what="radarr-4k unreachable"))
        self.assertIn(f"Radarr (radarr-4k) is not answering since {t[11:16]}: connection refused.", self.got[0][1])
        self.assertGreater((svc.next["fleet"] - self.clock()).total_seconds(), 3600)      # back to its schedule


class FleetReport(FG.Fleet):
    test_file_loss_alarm_fires_once = test_old_losses_are_only_info = test_doctor_fleet_dispatches = None
    test_fleet_writes_nothing_and_reads_protected_ones = test_qbittorrent_and_prowlarr_both_set_up = None

    def run_down(self, err="<urlopen error [Errno 61] Connection refused>", ago=0):
        """one Apps check with radarr down; ago: move the last report's times back this many seconds"""
        p = T.state_path(self.model, "fleet.json")
        if ago:
            with open(p) as fh:
                rep = json.load(fh)
            back = (datetime.datetime.fromisoformat(rep["at"]) - datetime.timedelta(seconds=ago)).isoformat()
            rep["at"], rep["unreachable_since"] = back, {k: back for k in rep["unreachable_since"]}
            I.wjson(p, rep)
        real = T.connect

        def connect(model, *a, **k):
            out = real(model, *a, **k)
            if err:
                out.pop("radarr", None)
                model.unreachable, model.connect_errors = ["radarr"], {"radarr": err}
            return out
        T.connect = connect
        try:
            return self.fleet()
        finally:
            T.connect = real

    def test_first_look_waits_second_alerts_once(self):
        rc, out, rep = self.run_down()
        self.assertEqual(rc, 0, out)
        self.assertIn("LOOK AGAIN: radarr", out)
        self.assertIn("1 not reachable", out.splitlines()[-1])
        rc, out, _ = self.run_down()                         # seconds later (a restart): not yet
        self.assertEqual(rc, 0, out)
        rc, out, rep = self.run_down(ago=300)
        self.assertEqual(rc, 1, out)
        self.assertIn(f"NOT ANSWERING: radarr | Radarr | {rep['unreachable_since']['radarr']} | connection refused", out)
        self.assertEqual(S.fleet_open_count(out.splitlines()[-1]), 1)
        self.assertIn("New: radarr, not answering.", S.fleet_alert_words(out.splitlines()[-1]))
        rc, out, _ = self.run_down(ago=300)
        self.assertEqual(rc, 0, out)                         # the same outage: once
        rc, out, rep = self.run_down(err=None)
        self.assertEqual((rc, rep["unreachable_since"]), (0, {}), out)
        self.assertNotIn("not reachable", out.splitlines()[-1])

    def test_a_missing_key_or_a_removed_app_is_not_a_library_down(self):
        for err in ("RADARR_API_KEY is not set", T.APPDATA_GONE_WORDS):
            self.run_down(err)
            rc, out, _ = self.run_down(err)
            self.assertEqual(rc, 0, out)
            self.assertNotIn("LOOK AGAIN", out)
            self.assertEqual(S.fleet_open_count(out.splitlines()[-1]), 0)      # so an open alert can still clear

    def test_errors_of_a_library_that_was_down_are_not_new_when_it_is_back(self):
        self.radarr.health = [FG.DL_DOWN]
        rc, out, _ = self.run_down(err=None)
        self.assertEqual(rc, 1, out)
        self.run_down()
        rc, out, _ = self.run_down(err=None)
        self.assertEqual(rc, 0, out)


class UpgradeWeek(C.ServiceBase):
    def rows(self, n, hours):
        t = T.utcnow()
        return [{"date": (t - datetime.timedelta(hours=hours * i / n)).strftime("%Y-%m-%dT%H:%M:%SZ"),
                 "change": "up" if i % 4 else "same", "title": f"Made Up {i}", "release": f"Made.Up.{i}"}
                for i in range(n)]

    def test_the_report_counts_the_whole_week_and_the_page_reads_it(self):
        model = T.Model(config_path=I.CONFIG, need_overlay=False)
        model.state_dir = self.cfg["state_dir"]
        os.makedirs(model.state_dir, exist_ok=True)
        rows = self.rows(200, 6 * 24)
        args = type("A", (), {"only": None, "days": 30, "loop_min": 3})()
        with FG.mock.patch.object(T, "connect", lambda m, *a, **k: {"radarr": (None, "radarr", "6")}), \
                FG.mock.patch.object(T, "upgrade_ledger", lambda *a: (rows, [])), FG.redirect_stdout(FG.io.StringIO()):
            T.cmd_upgrade_report(model, args)
        svc = self.service(jobs={})
        rep = svc.report("upgrades")
        self.assertEqual(len(rep["instances"]["radarr"]["recent"]), T.UPGRADE_RECENT_KEEP)
        self.assertEqual(svc.summary()["upgrades_7d"], 150)
        # the Activity log's Last night: every import of the last 36 h, not only the newest 50
        self.assertEqual(len(S.recent_upgrades_feed(rep, 2000, more=True)), 51)
        busy = {"instances": {"radarr": {"recent": self.rows(50, 2), "recent_more": self.rows(30, 3)}}}
        self.assertEqual((len(S.recent_upgrades_feed(busy, None)), len(S.recent_upgrades_feed(busy, None, more=True))),
                         (50, 80))

    def test_an_older_report_uses_its_own_seven_day_number(self):
        self.assertEqual(S.upgrades_in_week({"recent": [], "space": {"7": {"up": {"sized": 189}}}}), 189)
        for bad in (None, {}, {"space": {"7": None}}, {"space": {"7": {"up": 3}}}):
            self.assertEqual(S.upgrades_in_week(bad), 0)


if __name__ == "__main__":
    unittest.main()
