"""1.1.3 C-03: Upgrade search says what waits (the last plan) and what was searched (the search history), one number
for each wherever it stands. Offline; made-up titles only."""
import datetime, html, json, os, sys, tempfile, shutil, time, types, unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.dirname(HERE))
import _testenv  # noqa: E402,F401  each test starts clean (tests/_testenv.py)
import arrtool as T  # noqa: E402
import service as S  # noqa: E402


class Search(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.tmp, True)
        now = datetime.datetime.now()
        with open(os.path.join(self.tmp, "sweep-history.jsonl"), "w") as fh:
            for h, lane in ((30, "x264"), (20, "x264"), (3, "missing"), (0.5, "x264")):
                fh.write(json.dumps({"at": (now - datetime.timedelta(hours=h)).isoformat(timespec="seconds"),
                                     "instance": "radarr", "title": "T", "id": 1, "result": "searched", "lane": lane}) + "\n")
        self.day = S.sweep_day_counts(self.tmp, now)

    def test_the_day_count_by_kind(self):
        self.assertEqual(self.day, {"searches": 3, "grabs": None, "hour": 1, "lanes": {"x264": 2, "missing": 1}})

    def test_the_plan_is_written_per_kind_and_shown(self):
        row = {"instance": "radarr", "app": "radarr", "id": 9, "title": "Harbor", "year": 2001, "season": "", "gain": 5,
               "score": 1, "reason": "x264 file", "lane": "x264", "gbh": 1.0, "skip": None}
        m = types.SimpleNamespace(c={}, state_dir=self.tmp)
        T.write_sweep_preview(m, {"x264": [row, dict(row, id=10, title="Pier"), dict(row, id=11, skip="snoozed")],
                                  "missing": []})
        with open(os.path.join(self.tmp, T.SWEEP_PREVIEW_FILE)) as fh:
            plan = S.sweep_plan_view(json.load(fh))
        self.assertEqual((plan["waiting"], plan["lanes"]), (2, {"x264": (2, 3), "missing": (0, 0)}))
        rep = {"at": "2026-12-20T10:00:00", "lanes": {"x264": {"per_day": 100, "today": 0}, "missing": {"per_day": 5, "today": 0}},
               "caps": {"per_day": 100, "last_24h": 0, "last_hour": 0}}
        h = S.render_search(rep, st={"sweep_day": self.day, "sweep": {}, "jobs": {}}, plan=plan)
        lanes = h[h.index("id=lanes>"):h.index("id=caps>")]
        self.assertIn("2 titles waiting", lanes)
        self.assertRegex(lanes, r">2 of 3</div></td><td[^>]*><div class=v>2</div></td><td[^>]*><div class=v>100<")
        self.assertIn("Next in line (2 of 2)", lanes)
        self.assertIn("Harbor (2001)", lanes)
        self.assertNotIn("queued", lanes)
        self.assertRegex(h[h.index("id=caps>"):], r"last 24 h</span></div></td><td[^>]*><div class=v>3<")
        self.assertRegex(h[h.index("id=caps>"):], r"last hour</span></div></td><td[^>]*><div class=v>1<")

    def test_a_list_that_cant_be_read_shows_no_older_number_as_now(self):
        """1.3.1: Caps showed the search report's own counts as the last hour and 24 h"""
        rep = {"at": "2026-12-20T10:00:00", "lanes": {"x264": {"per_day": 100, "today": 41}},
               "caps": {"per_day": 100, "last_24h": 41, "last_hour": 7}}
        h = S.render_search(rep, st={"sweep_day": dict.fromkeys(("searches", "grabs", "hour", "lanes")), "sweep": {}, "jobs": {}})
        caps = h[h.index("id=caps>"):]
        self.assertRegex(caps, r"last 24 h</span></div></td><td[^>]*><div class=v>not known<")
        self.assertRegex(caps, r"last hour</span></div></td><td[^>]*><div class=v>not known<")
        lanes = h[h.index("id=lanes>"):h.index("id=caps>")]
        self.assertIn("titles searched in the 24 h before the search report", lanes)          # with that report's time
        self.assertIn("The searches of the last 24 h aren't known", lanes)

    def test_the_date_on_skipped_and_the_words_of_retry_after_release(self):
        """1.3.0 (F6-3, F6-2)"""
        t = int(time.time())
        rows = [{"key": f"radarr:{i}:", "lane": "x264", "streak": 2, "next": n, "turn": turn} for i, n, turn in (
            (1, t + 3 * 86400, t + 20 * 86400), (2, t + 40 * 86400, None), (3, T.SNOOZE_FOREVER, t + 25 * 86400))]
        rep = {"at": "x", "lanes": {}, "snoozed": rows, "caps": {"recent_release_retry": {"hours": 72, "every_hours": 6, "max_per_day": 10}}}
        h = S.render_search(rep, st={"sweep_day": self.day, "sweep": {}, "jobs": {}})
        part = h[h.index("id=skipped"):]
        for days, there in ((20, True), (40, True), (3, False), (25, False)):
            self.assertEqual(f"<div class=v>{S._date(t + days * 86400)}</div>" in part, there, days)
        self.assertIn("<div class=v>you press Stop skipping</div>", part)
        self.assertIn("they use the missing files' own daily limit", html.unescape(h))

    def test_a_kind_that_is_off_has_nothing_waiting(self):
        plan = S.sweep_plan_view({"eligible": 5, "lanes": {"x264": {"waiting": 2, "total": 2},
                                                           "missing": {"waiting": 3, "total": 3}}})
        h = S.render_search({"at": "x", "lanes": {"x264": {"per_day": 9}, "missing": {"per_day": 0}}}, plan=plan)
        self.assertIn("2 titles waiting", h)

    def test_no_plan_yet(self):
        self.assertIsNone(S.sweep_plan_view(None))
        h = S.render_search({"at": "x", "lanes": {}}, st={"sweep_day": self.day, "sweep": {}, "jobs": {}})
        self.assertIn("3 searches in the last 24 h", h)
        old = S.sweep_plan_view({"eligible": 4, "first": []})            # a plan an older version wrote
        self.assertIn("4 titles waiting", S.render_search({"at": "x", "lanes": {"x264": {"today": 0}}}, plan=old))


if __name__ == "__main__":
    unittest.main()
