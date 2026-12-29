"""1.2.7: a library the audit no longer reads isn't in today's totals (F1-3); why a job failed is on Last night (F16-3); the
footer says which jobs change things by themselves (U6-1)"""
import datetime, html, json, os, re, shutil, sys, tempfile, unittest, unittest.mock

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.dirname(HERE))
import _testenv  # noqa: E402,F401
import arrtool as T  # noqa: E402
import service as S  # noqa: E402
import test_container as C  # noqa: E402

NOW = datetime.datetime(2026, 12, 27, 9, 0)              # a Sunday


def text(h):
    h = re.sub(r"(?s)<(style|script|title)\b.*?</\1>", "", h)
    return re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", h)))


class OldReadings(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.dir, True)

    def history(self, **libs):
        """libs: name -> (days ago of its newest audit, cutoff unmet), a row a night back to 34 days ago"""
        by = {}
        for n, (last, cut) in libs.items():
            for ago in range(last, 34):
                t = NOW.replace(hour=3) - datetime.timedelta(days=ago)
                by.setdefault(f"{t:%Y-%m}", []).append(
                    {"at": t.isoformat(timespec="seconds"), "instance": n, "files": 100, "misscored": 0, "cutoff_unmet": cut,
                     "missing": 0, "free_bytes": 5 * 10**12, "total_bytes": 10**13, "codec": {"x265": 50, "x264": 50}})
        os.makedirs(os.path.join(self.dir, "history"), exist_ok=True)
        for m, rows in by.items():
            with open(os.path.join(self.dir, "history", m + ".jsonl"), "w", encoding="utf-8") as fh:
                fh.write("".join(json.dumps(r) + "\n" for r in sorted(rows, key=lambda r: r["at"])))

    def weekly(self, now=NOW, **kw):
        libs = S.weekly_numbers(self.dir, now)
        y, w, _ = now.isocalendar()
        return libs, text(S.render_weekly(dict({"week": f"{y}-W{w:02d}", "at": S.iso(now), "headline": "", "libraries": libs,
                                                "needs_you": [], "to_fix": {}, "robots": []}, **kw)))

    def test_trends_leaves_the_old_one_out_of_the_totals(self):
        self.history(radarr=(12, 488), sonarr=(0, 200))
        libs, shared = S.trends(self.dir, 90, NOW)
        self.assertEqual((libs["radarr"]["old"], libs["sonarr"]["old"]), ("2026-12-15", None))
        page = text(S.render_trends(libs, shared))
        self.assertNotIn("688", page)
        self.assertRegex(page, r"Below your quality 200 below the quality cutoff, as of Dec 27")
        self.assertIn("Left out of the totals: radarr (last read Dec 15", page)
        self.assertRegex(page, r"radarr 100 files last read Dec 15")
        self.assertNotIn("last read", text(S.render_trends({"sonarr": libs["sonarr"]}, [])))

    def test_the_shared_disk_is_still_said_once(self):
        self.history(radarr=(12, 488), sonarr=(0, 200), anime=(0, 10))
        libs, shared = S.trends(self.dir, 90, NOW)
        self.assertEqual([sorted(ns) for ns in shared], [["anime", "sonarr"]])
        self.assertIn("one share for every library", text(S.render_trends(libs, shared)))
        self.assertIn("one share for every library", self.weekly()[1])

    def test_an_old_free_space_is_no_forecast(self):
        self.history(radarr=(12, 488), sonarr=(0, 200))
        self.assertRegex(self.weekly()[1], r"radarr last read Dec 15 50.0% - 488 - - sonarr")

    def test_two_nights_missed_is_not_old(self):
        self.history(radarr=(2, 488), sonarr=(0, 200))
        self.assertEqual([v["old"] for v in S.trends(self.dir, 90, NOW)[0].values()], [None, None])
        self.assertEqual([v["old"] for v in S.weekly_numbers(self.dir, NOW).values()], [None, None])

    def test_the_weekly_report(self):
        self.history(radarr=(12, 488), sonarr=(0, 200))
        libs, page = self.weekly()
        self.assertEqual((libs["radarr"]["cutoff_7d"], libs["radarr"]["x265_4w"]), (None, None))
        self.assertEqual(libs["sonarr"]["cutoff_7d"], 200)
        self.assertIn("Below your quality 200", page)
        self.assertIn("Left out of the totals: radarr (last read Dec 15", page)
        self.assertRegex(page, r"radarr last read Dec 15 50.0% - 488 - ")

    def test_nobody_was_read_this_week(self):
        self.history(radarr=(12, 488))
        page = self.weekly()[1]
        self.assertIn("no library read this week", page)
        self.assertNotIn("since last week", page)
        self.assertIn("last read Dec 15", page)
        page = self.weekly(now=datetime.datetime(2026, 12, 20 + 7, 23, 59, 59), past=True)[1]
        self.assertIn("No audit history for this week yet", page)
        self.assertNotIn("488", page)

    def test_monday_morning_before_the_audit(self):
        self.history(radarr=(0, 488))
        libs = S.weekly_numbers(self.dir, NOW + datetime.timedelta(hours=16))
        self.assertIsNone(libs["radarr"]["old"])


class StatusAndTheSummary(C.ServiceBase):
    def test_the_same_totals_as_trends(self):
        svc = self.service(jobs={})
        x = OldReadings()
        x.dir = svc.state_dir
        self.clock.t = NOW
        x.history(radarr=(12, 488), sonarr=(0, 200))
        with unittest.mock.patch.object(svc, "trends", lambda *a, **k: S.trends(svc.state_dir, 30, NOW)):
            d = svc.summary()
            self.assertEqual((d["cutoff_unmet"], [r["name"] for r in d["libraries"]]), (200, ["radarr", "sonarr"]))
            seen = []
            with unittest.mock.patch.object(S, "disk_rows", lambda g, libs, pool, sizes: seen.append(libs)), \
                    unittest.mock.patch.object(S, "disk_left", lambda libs: seen.append(libs)):
                svc._nav_disk = None
                svc.disk_left_cached()
                svc.disk_space([])
            self.assertEqual([list(v) for v in seen], [["sonarr"], ["sonarr"]])


    def test_the_tile_names_who_is_left_out(self):
        svc = self.service(jobs={})
        x = OldReadings()
        x.dir = svc.state_dir
        self.clock.t = NOW
        for libs, want in (({"radarr": (12, 488), "sonarr": (0, 200)}, "of your files, without radarr (last read Dec 15)"),
                           ({"radarr": (0, 488), "sonarr": (0, 200)}, "of your files"),
                           ({"radarr": (12, 488), "sonarr": (13, 1), "anime": (0, 200)},
                            "of your files, without 2 libraries not read lately")):
            with self.subTest(want=want), \
                    unittest.mock.patch.object(svc, "trends", lambda *a, **k: S.trends(svc.state_dir, 30, NOW)):
                _testenv.new_history(svc.state_dir)
                x.history(**libs)
                h = S.status_tiles({"strip": svc._safe_summary()})
                h = h if isinstance(h, str) else "".join(h)
                tile = next(t for t in re.findall(r"(?s)<a class='tile.*?</a>", h) if "x265 share" in t)
                self.assertIn(f"<span>{want}</span>", html.unescape(tile))
                self.assertEqual("title=" in tile, want != "of your files")
                if "2 lib" in want:
                    self.assertIn("without radarr (last read Dec 15) and sonarr (last read Dec 14)", html.unescape(tile))


class TheHeadline(C.ServiceBase):
    def test_it_names_no_old_number(self):
        svc = self.service(jobs={})
        x = OldReadings()
        x.dir = svc.state_dir
        self.clock.t = NOW
        x.history(radarr=(12, 488), sonarr=(0, 200))
        d = svc.weekly_data(NOW)
        self.assertIn("1 library not read lately", d["headline"])
        self.assertNotIn("radarr", d["headline"])
        _testenv.new_history(svc.state_dir)
        x.history(radarr=(12, 488))
        self.assertTrue(svc.weekly_data(NOW)["headline"].startswith("no library read this week"))


class WhyItFailed(C.ServiceBase):
    KEY = "0123456789abcdef0123456789abcdef"

    def night(self, svc):
        rows, a, b = S.overnight_events([], svc.jobs_now(), [], datetime.datetime(2026, 12, 22, 13, 0))
        return rows, text(S.render_history([], "overnight", overnight=(rows, a, b)))

    def test_the_reason_stays_after_a_run_that_worked(self):
        svc = self.service(jobs={"audit": {"at": "02:00"}})
        self.clock.t = datetime.datetime(2026, 12, 22, 2, 0)
        self.runner.rcs, self.runner.lines = {"audit": 2}, {"audit": ["STOP: not found / not reachable: radarr (connection refused)"]}
        svc.run_job("audit")
        self.clock.t = datetime.datetime(2026, 12, 22, 7, 30)
        self.runner.rcs, self.runner.lines = {}, {"audit": ["AUDIT: 0 mis-scored file(s) in 0 title(s)"]}
        svc.run_job("audit")
        rows, page = self.night(svc)
        self.assertEqual([r["change"] for r in rows if r["bad"]], ["radarr isn't answering: is it running?"])
        self.assertIn("radarr isn't answering", page)
        self.assertIn("Failed: Library audit.", page)

    def test_no_key_and_no_long_line(self):
        svc = self.service(jobs={"audit": {"at": "02:00"}})
        self.clock.t = datetime.datetime(2026, 12, 22, 2, 0)
        for at in (0, 150, 185, 195):
            line = "STOP: " + "x" * at + f" http://host/api?apikey={self.KEY} X-Api-Key: {self.KEY} " + "y" * 300
            self.runner.rcs, self.runner.lines = {"audit": 2}, {"audit": [line]}
            svc.run_job("audit")
            kept = [svc.jobs["audit"]["runs"][-1]["why"], svc.jobs["audit"]["night"]["2026-12-21"]["failed"][-1]["why"]]
            for why in kept + [S.run_why(line)]:
                self.assertLessEqual(len(why), S.RUN_WHY_MAX)
                self.assertNotIn(self.KEY[:8], why)

    def test_a_key_where_the_line_is_cut_goes_whole(self):
        T.add_secret(self.KEY)
        for at in (170, 180, 190, 199):
            self.assertNotIn(self.KEY[:1], S.run_why("x" * at + self.KEY + "y" * 50))

    def test_a_run_from_before_has_none(self):
        self.assertEqual(S.run_why_words("audit", {"at": "2026-12-22T02:00:00", "rc": 2}), "")


class Footer(C.ServiceBase):
    def footer(self, jobs, **cfg):
        self.cfg.update(cfg)
        svc = self.service(jobs=jobs)
        svc.job_waits_setup = lambda n: False
        self.assertEqual(S.WRITERS_ON_FN(), svc.writers_on())              # the footer asks this service
        return text(S.page("Status", "").partition("<footer>")[2])

    def test_it_names_what_is_on(self):
        self.addCleanup(setattr, S, "WRITERS_ON_FN", S.WRITERS_ON_FN)
        off = self.footer({"sweep": {"enabled": False}, "queue-clean": {"apply": False}})
        self.assertIn("off until you turn them on.", off)
        self.assertNotIn("on now", off)
        self.assertNotIn("only when you press", off)
        on = self.footer({"sweep": {"enabled": True}, "queue-clean": {"enabled": True, "apply": True}})
        self.assertRegex(on, r"on now : Upgrade search, .*Queue cleaning")
        held = self.footer({"sweep": {"enabled": True}, "queue-clean": {"enabled": True, "apply": True}}, report_only={"enabled": True})
        self.assertNotIn("on now", held)

    def test_the_report_only_card_lists_them(self):
        """1.3.0 (X4-4): what acts without a press, each a link to its row; a switch that only allows a button is left out"""
        self.addCleanup(setattr, S, "WRITERS_ON_FN", S.WRITERS_ON_FN)
        jobs = {"sweep": {"enabled": True}, "queue-clean": {"enabled": True, "apply": True}, "qbit-tag": {"apply": True}}
        def card(**cfg):
            self.cfg.update(cfg)
            svc = self.service(jobs=jobs)
            svc.job_waits_setup = lambda n: n == "qbit-tag"            # its app isn't set up: it does nothing
            return S.render_report_only_switch(S.settings_view(svc), True)
        h = card(qbit_writes={"enabled": True})
        self.assertIn("<b>On now, without a press:</b> <a href='/settings?tab=schedule&amp;open=sweep#job-sweep'>Upgrade search</a>", h)
        self.assertIn("open=queue-clean#job-queue-clean'>Queue cleaning</a>", h)
        self.assertNotIn("qBittorrent", h)
        self.assertNotIn("open=qbit-tag", h)
        held = card(report_only={"enabled": True})
        self.assertIn("<b>Held now, on again when report only goes off:</b> <a", held)
        jobs = {"sweep": {"enabled": False}, "queue-clean": {"apply": False}}
        self.assertIn("no job that changes things on its own", card(report_only={"enabled": False}))
        self.assertNotIn("On now", S.render_report_only_switch({"report_only": False}, True))         # not known


if __name__ == "__main__":
    unittest.main()
