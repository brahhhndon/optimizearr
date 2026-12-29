"""1.2.7, the whole-release review: one test for each fault it found. Offline; made-up names only.
Run: python3 -m unittest discover -s tests -v"""
import datetime, json, os, sys, threading, types, unittest
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.dirname(HERE))
import _testenv  # noqa: E402,F401  each test starts clean (tests/_testenv.py)
import arrtool as T  # noqa: E402
import service as S  # noqa: E402
import test_app_down as A  # noqa: E402
import test_container as C  # noqa: E402
import test_ls_notices as N  # noqa: E402
import test_old_readings as O  # noqa: E402
import test_own_score as OS  # noqa: E402
import test_push_retry as P  # noqa: E402

DAY = datetime.timedelta(days=1)


class OwnNumberPage(OS.OwnBase):
    """a series' page with "your own number": it asks Sonarr for few release names, and for none with that search off"""
    N = 40

    def setUp(self):
        super().setUp()
        self.sw = self.model.c["sweep"] = {"own_score_under": {"sonarr-own": 1600}, "lanes": {"own_score": 5}}
        files = [OS.efile(i, 100) for i in range(1, self.N + 1)]
        items, episodes = OS.show(files)
        hist = [r for i in range(1, self.N + 1) for r in OS.grab(
            1, 110, at=OS.NOW - (400 + i) * OS.DAY, item="seriesId", fid=100 + i, release=f"Plain.S01E{i:02d}-GRP")]
        self.arr = OS.OwnArr("sonarr", items, files, episodes=episodes, history=hist)
        self.answer({"id": 1})
        with OS.RV_quiet():
            T.read_provenance(self.model, self.lib(self.arr), self.sw, OS.NOW, always=True)      # as the last search left it

    def answer(self, series, score=110):
        self.arr.parse = {f"Plain.S01E{i:02d}-GRP": {"series": series, "customFormatScore": score} for i in range(1, self.N + 1)}

    def open(self, light=True):
        """-> (the names asked for, title_looks' answer)"""
        self.arr.reads.clear()
        with OS.RV_quiet():
            got = T.why_not(self.model, {"sonarr-own": (self.arr, "sonarr", "4.0.0")}, "", now_ts=OS.NOW,
                            picks=[("sonarr-own", self.arr.items[0])], light=light)["titles"][0]
        return sum(p.startswith("/parse") for p in self.arr.reads), T.title_looks(got)

    def test_few_names_and_not_known_until_all_are(self):
        asked, look = self.open()
        self.assertEqual((asked, look.get("short")), (T.OWN_PARSE_LOOK, True))
        res = {"app": "sonarr", "search": look}
        self.assertTrue(S.search_look(res)["error"])                       # not "leaves them out"
        self.assertIn("isn't known yet", S.search_out_words(S.search_look(res)))
        for _ in range(3):
            asked, look = self.open()
        self.assertEqual((asked, look.get("short")), (T.OWN_PARSE_LOOK, None))
        self.assertEqual(self.open()[0], 0)
        self.assertNotIn("error", S.search_look({"app": "sonarr", "search": look}))

    def test_one_that_is_free_is_said(self):
        self.answer({"id": 1}, 100)                                        # today it scores as the file: nothing holds it
        _asked, look = self.open()
        self.assertTrue(look["short"])
        self.assertTrue(S.search_look({"app": "sonarr", "search": look})["live"])

    def test_none_with_that_search_off(self):
        self.sw["lanes"] = {"own_score": 0}
        self.assertEqual(self.open()[0], 0)
        self.assertNotIn("your number", " ".join(self.open()[1]["left"]))

    def test_another_titles_name_is_remembered_for_the_page(self):
        self.answer({"id": 2})
        self.assertEqual([self.open()[0] for _ in range(5)], [10, 10, 10, 10, 0])
        self.assertEqual(self.open(light=False)[0], self.N)                # Why not and the search ask again
        with mock.patch.object(T, "OWN_PARSE_NO_DAYS", 0):
            self.assertEqual(self.open()[0], T.OWN_PARSE_LOOK)

    def test_the_time_is_in_the_slow_page_log(self):
        cli = types.SimpleNamespace(get=lambda p: [] if "?" in p or p == "/qualityprofile" else {"id": 9, "title": "Oak", "seasons": []})
        with mock.patch.object(T, "why_not", side_effect=RuntimeError("no")), mock.patch.object(sys, "stderr"):
            res = T.title_info(self.model, "sonarr-own", cli, "sonarr", 9)
        self.assertIn("why", res["reads"])
        self.assertEqual(res["search"], {"error": True})


class ThePlansAnswer(OS.OwnBase):
    def test_a_wrong_format_in_a_library_without_ranks(self):
        """the plan leaves the whole series out, so the page and Why not promise nothing"""
        f = dict(OS.efile(1, 100), qualityCutoffNotMet=True, mediaInfo={"videoCodec": "x265"})
        items, episodes = OS.show([f])
        arr = OS.OwnArr("sonarr", items, [f], episodes=episodes)
        ctx = {"sw": {}, "pfull": {1: OS.profile()}, "model": self.model, "tier_names": set()}
        with mock.patch.object(T, "file_misscored", lambda m, names, x: (True, None, {"x264 Tier 1"})):
            notes = []
            self.assertEqual(T.item_wanted("sonarr-own", arr, "sonarr", items[0], ctx, notes, OS.NOW), [])
        self.assertIn(T.UNSAFE_SERIES, notes[0])

    def test_a_damaged_near_misses_file(self):
        arr = OS.OwnArr("radarr", [OS.movie(1, hasFile=False, isAvailable=True)])
        os.makedirs(self.model.state_dir, exist_ok=True)
        with open(T.state_path(self.model, "near-misses.json"), "w") as fh:
            json.dump({"radarr-own:1:": 5}, fh)
        for light in (True, False):
            with OS.RV_quiet():
                got = T.why_not(self.model, self.lib(arr), "", now_ts=OS.NOW, picks=[("radarr-own", arr.items[0])], light=light)
            self.assertEqual([t["lane"] for t in got["titles"][0]["targets"]], ["missing"])


class Outage(A.Night):
    def test_stopped_while_the_push_is_on_its_way(self):
        svc = self.start({"fleet": {"every_hours": 6}, "audit": {"at": "04:00"}, "verify": {"at": "03:30"}})
        disk, free = [], []

        def notifier(title, _msg):
            if "answering" in title:
                with open(svc.state_path, encoding="utf-8") as fh:
                    disk.append(json.load(fh)["problems"][A.KEY])
                t = threading.Thread(target=lambda: free.append(svc.lock.acquire(timeout=2) and (svc.lock.release() or True)))
                t.start()
                t.join(5)
        svc.notifier = notifier
        self.stop(5.9, 8)
        self.until(7)
        self.assertEqual(disk[0]["libs"], ["radarr", "sonarr"])
        self.assertTrue(disk[0]["jobs"])
        self.assertEqual(free[0], True)                                    # a slow push holds nothing else up

    def both(self):
        svc = self.start({"fleet": {"every_hours": 6}, "audit": {"at": "04:00"}, "verify": {"at": "03:30"}})
        self.stop(5.9, 60)
        self.until(12, 30)
        self.assertIn("Radarr is not answering", svc.problems[A.KEY]["lead"])
        return svc

    def test_one_of_two_is_back(self):
        svc = self.both()
        svc._libs_back(self.clock(), ["radarr"])
        self.assertTrue(svc.problems[A.KEY]["msg"].startswith("sonarr hasn't answered since"), svc.problems[A.KEY])

    def test_one_of_two_is_taken_out(self):
        svc = self.both()
        del svc.cfg["instances"]["radarr"]
        svc._settle_problems()
        self.assertTrue(svc.problems[A.KEY]["msg"].startswith("sonarr hasn't answered since"), svc.problems[A.KEY])

    def test_one_row_for_one_outage(self):
        """the problem says "Radarr" once the Apps check has looked twice; the library is "radarr\""""
        svc = self.start({"fleet": {"every_hours": 6}, "verify": {"at": "03:30"}}, ("radarr", "sonarr"))
        self.stop(5.9, 60, "radarr")
        self.until(7)
        self.assertIn("Radarr is not answering", svc.problems[A.KEY]["msg"])
        rows = [i["what"] for i in svc.fix_items() if i["area"] == "problem"]
        self.assertEqual([w for w in rows if "answering" in w], ["radarr isn't answering"])
        svc._setup_progress_at = None
        self.assertEqual(sum("answering" in r for r in S.status_lists(svc.status())[0]), 1)

    def refused(self, why=lambda n: "refused the key (HTTP 401): copy it again"):
        """the Apps check's own line says why it couldn't read a library (why: None for one that isn't answering)"""
        real = self.answer

        def answer(name):
            rc, lines = real(name)
            return rc, [x.replace("connection refused", why(x.split(" |")[0].split(": ")[1]) or "connection refused")
                        if x.startswith("NOT ANSWERING") else x for x in lines]
        self.answer = answer

    def test_the_refused_key_is_named_once_it_is_known(self):
        """the config check found it first and can't tell why: the reason came with the reminder, a day later"""
        svc = self.start({"verify": {"at": "03:30"}, "fleet": {"every_hours": 6}})
        self.refused()
        self.stop(3.4, 60)
        self.until(4)
        self.assertEqual(len(self.pushes), 1)
        self.assertNotIn("key", self.pushes[0][1])
        self.until(7)
        self.assertEqual(len(self.pushes), 2)
        self.assertIn("Radarr can't be read", self.pushes[1][1])
        self.assertIn("Sonarr can't be read", self.pushes[1][1])
        self.assertIn("refused the key", self.pushes[1][1])
        self.until(23)                                                     # two more looks
        self.assertGreaterEqual([n for n, _a in self.ran].count("fleet"), 4)
        self.assertEqual(len(self.pushes), 2)
        self.assertEqual(S.problem_words(A.KEY, svc.problems[A.KEY]["msg"]).fix, "")

    def test_one_library_alone_with_a_refused_key(self):
        self.start({"verify": {"at": "03:30"}, "fleet": {"every_hours": 6}})
        self.refused()
        self.stop(3.4, 60, "radarr")
        self.until(4)
        self.assertEqual(len(self.pushes), 1)
        self.until(23)
        self.assertEqual(len(self.pushes), 2)
        self.assertTrue(self.pushes[1][1].startswith("Radarr can't be read"), self.pushes[1])
        self.assertNotIn("onarr", self.pushes[1][1].partition(" Failed because")[0])

    def test_a_reason_is_said_once_for_each_library(self):
        """radarr is back and sonarr's key is still refused: that was said"""
        self.start({"verify": {"at": "03:30"}, "fleet": {"every_hours": 6}})
        self.refused(lambda n: "refused the key (HTTP 401)" if n == "sonarr" else None)
        self.stop(3.4, 60, "sonarr")
        self.stop(3.4, 11, "radarr")
        self.until(7)
        self.assertEqual(len(self.pushes), 2)
        self.until(23)
        self.assertEqual(self.svc.problems[A.KEY]["libs"], ["sonarr"])
        self.assertEqual(len(self.pushes), 2)

    def test_a_plain_outage_is_still_one_push(self):
        self.start({"verify": {"at": "03:30"}, "fleet": {"every_hours": 6}})
        self.stop(3.4, 60)
        self.until(23)
        self.assertEqual(len(self.pushes), 1)
        self.assertEqual(S.problem_words(A.KEY, self.svc.problems[A.KEY]["msg"]).fix, "Check that it is running.")

    def test_a_long_list_of_jobs_leaves_room_for_the_rest(self):
        svc = self.start(self.night())
        self.stop(3.3, 7)
        self.until(6, 50)
        p = svc.problems[A.KEY]
        self.assertRegex(p["msg"], r"Config check.* and \d+ more\. The upgrade search waits until the config check passes\. Most "
                                   r"checks that only read run again by themselves once they answer\.\Z")

    def test_the_lead_has_no_key(self):
        svc = self.start({"verify": {"at": "03:30"}})
        svc.jobs["fleet"] = {"lib_down": {"libs": ["radarr"], "at": S.iso(self.clock())}}
        key = "0123456789abcdef" * 2
        svc._app_down("fleet", self.clock(), words=f"Radarr can't be read: http://host/api?apikey={key}.")
        self.assertTrue(svc.problems[A.KEY]["lead"])
        self.assertNotIn(key, json.dumps(svc.problems[A.KEY]))

    def test_the_fixed_message_spells_the_library_the_same(self):
        self.assertTrue(S.resolved_text(A.KEY, "2 h", "radarr answers again").startswith("radarr answers again;"))
        self.assertTrue(S.resolved_text("verify failed", "2 h", "the config check passed").startswith("The config"))


class DamagedState(C.ServiceBase):
    def test_a_wrong_shape_stops_nothing(self):
        svc = self.service(jobs={})
        svc.save()
        with open(svc.state_path, encoding="utf-8") as fh:
            st = json.load(fh)
        st["problems"] = {A.KEY: 5, "verify failed": {"since": S.iso(self.clock()), "msg": "x", "reminders": 0}}
        st["push_wait"] = [{"id": "a", "key": "k", "level": "high", "title": "t", "msg": "m", "at": S.iso(self.clock()),
                            "next": S.iso(self.clock()), "tries": float("inf")}]
        C.I.wjson(svc.state_path, st)
        svc = S.Service(self.cpath, runner=self.runner, clock=self.clock)
        self.assertEqual(set(svc.problems), {"verify failed"})
        svc._settle_problems()

    def test_a_mark_with_libraries_that_are_no_list(self):
        self.assertEqual(S.down_mark({"lib_down": {"libs": 5, "back": "x"}})["libs"], ["5"])
        self.assertEqual(S.down_mark({"lib_down": {"libs": ["radarr", 5, None]}})["libs"], S._strs(["radarr", 5, None]))

    def test_the_clock_goes_back(self):
        svc = self.service(jobs={})
        now = self.clock()
        svc.disk_steady_told = {"radarr": S.iso(now + 90 * DAY), "sonarr": S.iso(now - DAY)}
        svc._clock_jumped_back(now + 90 * DAY, now)
        self.assertEqual(svc.disk_steady_told, {"radarr": S.iso(now), "sonarr": S.iso(now - DAY)})

    def test_what_was_told_is_never_changed_in_place(self):
        """save() reads it from another thread"""
        svc = self.service(jobs={})
        svc.disk_steady_told = told = {}
        libs = {"radarr": {"days_left": 9, "steady": True, "judged": True, "free_now": 10 ** 12}}
        with mock.patch.object(svc, "trends", lambda *a, **k: (libs, [])), mock.patch.object(svc, "alert"):
            svc.disk_check()
        self.assertEqual((told, list(svc.disk_steady_told)), ({}, ["radarr"]))


class Readings(C.ServiceBase):
    def test_a_reading_from_a_night_the_clock_was_ahead(self):
        now = O.NOW
        libs = {"radarr": {"at": S.iso(now + 400 * DAY)}, "sonarr": {"at": S.iso(now - DAY)}}
        self.assertIsNone(S.mark_old_readings(libs, now)["sonarr"]["old"])
        libs["anime"] = {"at": S.iso(now - 9 * DAY)}
        self.assertTrue(S.mark_old_readings(libs, now)["anime"]["old"])

    def test_the_disk_alert_says_when_it_was_last_read(self):
        svc = self.service(jobs={})
        self.clock.t = O.NOW
        v = {"days_left": 6, "pace": "before", "judged": True, "free_now": 10 ** 12}
        libs = {"radarr": dict(v, old="2026-12-23"), "sonarr": dict(v, old=None)}
        with mock.patch.object(svc, "trends", lambda *a, **k: (libs, [])), mock.patch.object(svc, "alert") as al:
            svc.disk_check()
        said = al.call_args[0][1]
        self.assertIn("radarr was last read Dec 23, so its free space is from that day.", said)
        self.assertIn("sonarr: free space jumped lately", said)
        self.assertNotIn("sonarr was last read", said)


class Messages(P.FailingTarget):
    """one message that is tried again and again is one message"""

    def test_one_message_tried_again(self):
        self.svc.alert("before", "x")
        self.down["pr_two"] = 503
        self.svc.alert(P.KEY, "one message")
        for _ in range(4):
            self.later(61 * P.MIN)
        h = S.settings_view(self.svc)["target_saved"][1]["health"]
        self.assertEqual((h["failed"], h["bad"], self.asked.count("pr_two")), (1, False, 6))
        self.assertIn("Last message failed", S.target_health_html(h))
        self.assertEqual(self.rows(), [])

    def test_one_that_never_took_any_for_a_day(self):
        self.down["pr_two"] = 503
        self.svc.alert(P.KEY, "x")
        self.clock.t += 25 * P.HOUR
        self.svc.alert("other", "x")
        (row,) = self.rows()
        self.assertIn("Its last 2 messages didn't arrive.", row["detail"])
        self.assertIn("If it goes on, look at that service.", row["fix"])

    def test_a_first_failure_that_is_over(self):
        """it opens no problem, so nothing ended it: it arrived hours after the job had worked again"""
        self.down["pr_two"] = 503
        self.svc.alert("job failed: audit", "no answer")
        self.assertEqual([w["level"] for w in self.svc.push_wait], ["low"])
        self.svc.resolve("job failed: audit", "it ran again without an error")
        self.assertEqual(self.svc.push_wait, [])
        with open(self.svc.state_path, encoding="utf-8") as fh:
            self.assertFalse(json.load(fh).get("push_wait"))

    def test_a_fixed_message_still_waits(self):
        """every later good run calls resolve again: the "fixed" that waits under the same key stays"""
        key = "job failed: audit"
        self.svc.alert(key, "no answer", level="high")
        self.down["pr_two"] = 503
        self.svc.resolve(key, "it ran again without an error")
        self.svc.resolve(key, "it ran again without an error")
        self.assertEqual([(w["key"], w["level"]) for w in self.svc.push_wait], [(key, "resolved")])


for _n in [n for n in dir(P.FailingTarget) if n.startswith("test_")]:      # they run in their own file
    setattr(Messages, _n, None)


class Night(C.ServiceBase):
    def test_a_reason_without_words_is_shown_itself(self):
        why = "STOP: could not read http://radarr.invalid:7878/api/v3/movie: bad answer"
        self.assertEqual(S.last_run_words("audit", {"summary": why, "rc": 2}).kind, "unknown")
        self.assertEqual(S.run_why_words("audit", {"why": why, "rc": 2}), why[len("STOP: "):])

    def test_a_library_that_is_down_is_named(self):
        """169e (1.3.0): "It isn't answering" left out which one, though the reason names it"""
        def said(why, libs=("radarr", "radarr-4k", "sonarr")):
            return S.run_why_words("audit", {"why": why, "rc": 2}, libs)
        one = "STOP: not found / not reachable: radarr-4k (connection refused)"
        self.assertEqual(said(one), "radarr-4k isn't answering: is it running?")
        plain = "ERROR radarr-4k: <urlopen error [Errno 61] Connection refused>"        # no word before the name says it is one
        self.assertEqual(said(plain, ()), "It isn't answering: is it running?")
        self.assertEqual(said(plain), "radarr-4k isn't answering: is it running?")
        self.assertEqual(said("STOP: not reachable: radarr (connection refused), sonarr (connection refused)"),
                         "radarr (and sonarr) isn't answering: is it running?")
        self.assertEqual(said("STOP: http://radarr:7878: connection refused"), "It isn't answering: is it running?")
        rec = {"n": {"failed": [1, "2026-12-15T02:00:00"]}, "failed": [{"at": "2026-12-15T02:00:00", "rc": 2, "why": plain}]}
        for j in ({"night": {"2026-12-14": rec}}, {"runs": [dict(rec["failed"][0], kind="failed")]}):
            rows, _a, _b = S.overnight_events([], {"audit": j}, [], datetime.datetime(2026, 12, 15, 9, 0), libs=("radarr-4k",))
            self.assertEqual([r["change"] for r in rows], ["radarr-4k isn't answering: is it running?"])

    def test_a_footer_that_cant_name_the_jobs(self):
        def broken():
            raise RuntimeError("no")
        with mock.patch.object(S, "WRITERS_ON_FN", broken):
            self.assertIn("off until you turn them on", S.footer_changes_html())
        with mock.patch.object(S, "WRITERS_ON_FN", lambda: ["Queue cleaning"]):
            self.assertIn("<a href='/system/tasks'>on now</a>: Queue cleaning", S.footer_changes_html())


class LeavingSoon(N.F.Base):
    entry = N.Run.entry

    def test_the_notices_are_the_last_lines(self):
        """the service keeps the end of a run's lines: a long second library must not push the first one's out"""
        self.run_ls(apply=True)
        self.entry(deadline=int(N.NOW + 2 * N.DAY))
        real = T.leaving_soon_sync

        def sync(*a, **k):
            u, r, c = real(*a, **k)
            if "sonarr" in r:
                r["sonarr"]["in"] = r["sonarr"]["in"][:1] * (S.PROC_KEEP_LINES + 50)
            return u, r, c
        with mock.patch.object(T, "leaving_soon_sync", sync):
            _rc, out = self.run_ls(apply=True)
        self.assertGreater(len(out.splitlines()), S.PROC_KEEP_LINES)
        kept = "\n".join(out.splitlines()[-S.PROC_KEEP_LINES:])
        self.assertIn("Alpha", " ".join(N.said(kept, "DUE")))

    def test_a_show_with_no_season_left_is_not_marked(self):
        self.run_ls(apply=True)
        self.entry("tvdb:501", "sonarr", seasons=[1], warned=False, warned_days=[], deadline=int(N.NOW + N.DAY))
        with mock.patch.object(T, "ls_stay_seasons", lambda e, c: e.update(seasons=[]) if "seasons" in e else None):
            self.assertEqual(N.said(self.run_ls(apply=True, only=["sonarr"])[1], "DUE"), [])
        self.assertFalse(self.state()["instances"]["sonarr"]["entries"]["tvdb:501"].get("warned_days"))

    def test_a_title_monitored_again_starts_over(self):
        """the Monitor… confirm said that Leaving Soon never deletes it after that"""
        def offered():
            return [r["id"] for r in T.leaving_soon_unmonitor(self.model(), "radarr", "radarr", {"items": self.radarr.get("/movie")})[0]]
        film = next(m for m in self.radarr.items if m["id"] == 1)
        self.run_ls(apply=True, only=["radarr"])
        self.entry(deadline=int(N.NOW - N.DAY))
        self.assertIn(1, offered())
        T.ls_mark_unmonitored(self.model(), "radarr", [{"key": "tmdb:101"}], N.NOW)
        film["monitored"] = False
        self.run_ls(apply=True, only=["radarr"])
        film["monitored"] = True
        self.run_ls(apply=True, only=["radarr"])
        self.assertNotIn(1, offered())                                     # a whole new grace period
        self.entry(deadline=int(N.NOW - N.DAY))
        self.assertIn(1, offered())
        self.assertNotIn("never deletes", S.MONITOR_ALSO_WORDS)
        self.assertIn("Leaving Soon can offer it again later", S.MONITOR_ALSO_WORDS)
        self.assertIn("it can offer it again later", S.FIX_BULK_ACTS["monitor"]["keeps"])


if __name__ == "__main__":
    unittest.main()
