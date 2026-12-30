"""The upgrade search's limit in GB a week (1.3.0, M6-5; docs/upgrade-search.md, max_gb_per_week): off unless set, it only makes
the search wait. Made-up names."""
import datetime, os, sys, types, unittest
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.dirname(HERE))
import _testenv  # noqa: E402,F401
import arrtool as T  # noqa: E402
import service as S  # noqa: E402

GB = 10 ** 9
WAIT = "310 GB grabbed by searches in the last 7 days (limit 300 GB, sweep.max_gb_per_week)"


def grab(i, gb=None, src="Search", dl=None):
    d = {} if src is None else {"releaseSource": src}
    return {"id": i, "eventType": "grabbed", "downloadId": dl or f"D{i}", "data": d if gb is None else dict(d, size=str(gb * GB))}


class Cli:
    def __init__(self, answer):
        self.answer, self.asked = answer, []

    def get(self, path):
        self.asked.append(path)
        if isinstance(self.answer, Exception):
            raise self.answer
        return self.answer


def libs(**answers):
    return {n: (Cli(a), n, "6") for n, a in answers.items()}


class Guard(unittest.TestCase):
    def test_what_counts(self):
        c = libs(radarr=[grab(1, 100), grab(2, 50, "UserInvokedSearch"), grab(3, 25, "InteractiveSearch"), grab(4, 900, "Rss"),
                         grab(5, 900, "ReleasePush"), grab(6), grab(7, 5, None)],
                 sonarr={"records": [grab(1, 40, dl="PACK"), grab(2, 40, dl="PACK"), grab(3, 40, dl="PACK")]})
        self.assertEqual(T.searched_gb(c, now_ts=1_800_000_000), (100 + 50 + 25 + T.POOL_GRAB_GB + 5 + 40, ""))
        path = c["radarr"][0].asked[0]
        self.assertIn("eventType=grabbed", path)
        self.assertIn("date=2027-01-08T08%3A00%3A00Z", path)                       # seven days before

    def test_off_reads_nothing(self):
        c = libs(radarr=RuntimeError("down"))
        for sw in ({}, {"max_gb_per_week": 0}, {"max_gb_per_week": None}):
            self.assertIsNone(T.week_gb_guard(c, sw))
        self.assertEqual(c["radarr"][0].asked, [])

    def test_it_waits_at_the_limit(self):
        c = libs(radarr=[grab(1, 310)])
        self.assertEqual(T.week_gb_guard(c, {"max_gb_per_week": 300}), WAIT)
        self.assertIsNotNone(T.week_gb_guard(c, {"max_gb_per_week": 310}))
        self.assertIsNone(T.week_gb_guard(c, {"max_gb_per_week": 311}))

    def test_a_history_that_cant_be_read_holds(self):
        for bad in (RuntimeError("down"), None, "x", [1], {"records": None}, {}):
            with self.subTest(bad):
                self.assertEqual(T.week_gb_guard(libs(radarr=[], sonarr=bad), {"max_gb_per_week": 300}),
                                 "cannot read sonarr history for the weekly limit (sweep.max_gb_per_week)")

    def test_a_library_that_was_down_at_the_start_counts_or_holds(self):
        """connect() leaves it out of the clients: the limit asks it itself, again before each batch"""
        insts = {n: {"app": a, "mode": "manage"} for n, a in (("radarr", "radarr"), ("sonarr", "sonarr"), ("_old-radarr", "radarr"))}
        model = types.SimpleNamespace(c={"instances": insts}, unreachable=["radarr", "_old-radarr"], unreachable_ro=[], connect_errors={},
                                      inst=insts.get)
        sw, up = {"max_gb_per_week": 500, "max_queue": 25}, libs(sonarr=[grab(1, 60)])
        down = Cli(RuntimeError("no route"))
        look = T.sweep_guards
        with mock.patch.object(T, "discover", lambda m: {"radarr": ("http://radarr.test/api/v3", "k")}), \
                mock.patch.object(T, "Client", lambda *a, **kw: down), mock.patch.object(T, "watching_guard", lambda *a: None), \
                mock.patch.object(T, "indexer_guard", lambda *a: "next check"):
            self.assertEqual(look(model, up, sw), "cannot read radarr history for the weekly limit (sweep.max_gb_per_week)")
            down.answer = [grab(9, 480)]                                          # it is back: its GB count
            self.assertIn("540 GB grabbed", look(model, up, sw))
            down.answer = [grab(9, 100)]
            self.assertEqual(look(model, up, sw), "next check")
        model.week_clients = None
        with mock.patch.object(T, "discover", side_effect=T.Abort("no key")):
            self.assertIn("cannot read radarr", T.week_gb_guard({**T.week_readers(model, sw), **up}, sw))
            self.assertEqual(T.week_readers(model, {}), {})                       # no limit: nothing is asked

    def test_the_search_asks_it(self):
        with mock.patch.object(T, "week_gb_guard", lambda c, sw: "over"), mock.patch.object(T, "indexer_guard", lambda *a: None):
            self.assertEqual(T.sweep_guards(None, {}, {"max_queue": 25}, {}), "over")

    def test_the_config(self):
        for ok in (None, 0, 300, 100_000):
            T.sweep_extras_check({"sweep": {"max_gb_per_week": ok}})
        for bad in (-1, "5", True, 2.5, 100_001):
            with self.subTest(bad), self.assertRaises(T.Abort):
                T.sweep_extras_check({"sweep": {"max_gb_per_week": bad}})


class Page(unittest.TestCase):
    def test_the_wait_in_words(self):
        word, said, _d = S.sweep_reason_words("waiting", WAIT)
        self.assertEqual(word, "weekly limit")
        self.assertIn(word, S.SWEEP_NORMAL_WAITS)
        self.assertIn(word, S.SWEEP_STATE_WORDS)
        self.assertIn("searches grabbed 310 GB in the last 7 days, of 300 GB", said)
        self.assertEqual({S.guard_of(WAIT), S.guard_of(WAIT.replace("310", "1,310"))}, {"weekly limit"})

    def test_days_of_it_send_no_alert(self):
        now, said = datetime.datetime(2026, 12, 20, 12), []
        for days, n in ((3, 0), (7, 0), (9, 1)):
            sw = {"proc": object(), "wait_guard": "weekly limit", "wait_since": now - datetime.timedelta(days=days), "reason": WAIT}
            me = types.SimpleNamespace(sweep=sw, report_only_on=lambda: False, alert=lambda k, m, **kw: said.append(k))
            said.clear()
            with mock.patch.object(S, "proc_ended", lambda p: None):
                S.Service._sweep_poll(me, now)
            self.assertEqual(len(said), n, days)

    def test_the_field(self):
        K = "max_gb_per_week"
        self.assertRegex(S.sweep_pace_cell({}), r"name=sw_max_gb_per_week min=0 max=100000 class=pace value='' "
                                                r"placeholder='no limit \(default\)'")
        self.assertIn("value='300'", S.sweep_pace_cell({K: 300}))
        form = lambda raw, sw=None: S.sweep_pace_form({"sw_shown": "1", "sw_" + K: raw}, {"sweep": sw or {}}).get(K, "same")  # noqa: E731
        self.assertEqual([form("300"), form("", {K: 300}), form(""), form("300", {K: 300}), form("100000")], [300, None, "same", "same", 100000])
        self.assertNotIn(K, S.sweep_pace_form({"sw_shown": "1"}, {"sweep": {K: 300}}))
        for bad in ("-1", "x", "100001", "1.5"):
            with self.subTest(bad), self.assertRaises(S.ScheduleFieldError):
                form(bad)

    def test_setup_asks_for_it(self):
        h = S.setup_action("private trackers", {})
        self.assertIn(S.WEEK_GB_ASK, h)
        self.assertIn("tab=schedule&amp;open=sweep#job-sweep-pace", h)


if __name__ == "__main__":
    unittest.main()
