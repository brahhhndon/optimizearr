"""1.2.7 (C8-1, C8-3): in a Managed Radarr library a movie that only waits to move to its Lossless copy is no failed check
(the owner's yes, 2026-12-28), it is in no search, and a title that arrives between plan and Apply fails neither. Offline.
Run: python3 -m unittest discover -s tests -v"""
import copy, itertools, json, os, sys, unittest
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.dirname(HERE))
import _testenv  # noqa: E402,F401  each test starts clean (tests/_testenv.py)
import arrtool as T  # noqa: E402
import service as S  # noqa: E402
from _csscheck import sentence  # noqa: E402
import test_adversarial as RV  # noqa: E402
import test_container as C  # noqa: E402
import test_file_marker_gate as FM  # noqa: E402

LOSSLESS = "1080p" + T.SEP + "Lossless"
SAID = "1 movie waits to move to its Lossless copy: plan, then Apply"
LEAVES = "1 movie waits to leave its Lossless copy: plan, then Apply"


class LosslessBase(RV.Base):
    up = False

    def setUp(self):
        if self.up:                     # a subtest starts afresh: the real connect goes back first
            self.tearDown()
        self.up = True
        super().setUp()
        self.clients = {"radarr": self.clients["radarr"]}

    def settle(self):
        for _ in range(4):
            path, _plan, out = self.plan()
            if "nothing to apply" in out:
                return
            rc, out = self.run_cmd(T.cmd_apply, planfile=path, confirm_deletes=True)
            self.assertEqual(rc, 0, out)
        self.fail("the library doesn't settle")

    def arrives(self, i=9, audio="DTS-HD MA", **kw):
        self.radarr.items.append(dict({"id": i, "title": f"Quiet Harbor {i}", "year": 2020, "qualityProfileId": 1,
                                       "monitored": True, "hasFile": True, "runtime": 130}, **kw))
        self.radarr.files.append({"id": i * 10, "movieId": i, "size": 14e9, "releaseGroup": "LEGACY264",
                                  "relativePath": f"Quiet Harbor {i}.mkv", "mediaInfo": RV.I.mi("x264", audio)})

    def leaves(self, video="x265", audio="EAC3"):
        """movie 1, in its Lossless copy, got a file that doesn't belong there"""
        next(f for f in self.radarr.files if f["movieId"] == 1).update(size=5e9, releaseGroup="Silence", mediaInfo=RV.I.mi(video, audio))

    def no_copy(self):
        """nothing in the library needs a Lossless copy, and it has none"""
        gone = next(p["id"] for p in self.radarr.profiles if p["name"] == LOSSLESS)
        out = {it["id"] for it in self.radarr.items if it["qualityProfileId"] == gone}
        self.radarr.items = [it for it in self.radarr.items if it["id"] not in out]
        self.radarr.files = [f for f in self.radarr.files if f["movieId"] not in out]
        self.radarr.profiles = [p for p in self.radarr.profiles if p["id"] != gone]

    @property
    def verified(self):
        try:
            with open(os.path.join(self.model.state_dir, "verified.json")) as fh:
                return json.load(fh)
        except OSError:
            return None

    def check(self, passes, says=()):
        rc, out = self.run_cmd(T.cmd_verify)
        self.assertEqual((rc, self.verified is not None), (0, True) if passes else (1, False), out)
        for w in says:
            self.assertIn(w, out)
        return out


class TheCheck(LosslessBase):
    def test_such_a_movie_alone_passes(self):
        for copy_there in (True, False):
            with self.subTest(copy_there=copy_there):
                self.setUp()
                self.settle()
                if not copy_there:
                    self.no_copy()
                self.check(True)
                self.arrives()
                out = self.check(True, ["VERIFY PASSED", SAID])
                self.assertEqual(self.verified["to_lossless"], {"radarr": 1})
                said = S.summary_text(out.strip().splitlines()[-1])
                self.assertIn("The upgrade search leaves it alone until then", said)
                rc, out = self.run_cmd(T.cmd_drift)
                self.assertEqual(rc, 0, out)
                self.assertIn(SAID, out)
                self.assertIn("by library: radarr a move waits", out)
                # the move stays in the plan: only Apply makes it
                _path, plan, _out = self.plan()
                self.assertEqual([m["to"] for m in plan["instances"]["radarr"]["ops"]["moves"]], [LOSSLESS])

    def test_any_other_fault_beside_it_stays_locked(self):
        def score():
            next(f for f in self.radarr.profiles[0]["formatItems"] if f["score"])["score"] += 5

        def fmt():
            next(c for c in self.radarr.cfs if c["name"].startswith("x265 "))["specifications"][0]["negate"] = True

        def cutoff():
            self.radarr.profiles[0]["cutoffFormatScore"] += 7

        def size():
            self.radarr.qdefs[0]["minSize"] = 1
        for fault, which in itertools.product((score, fmt, cutoff, size), (self.arrives, self.leaves)):
            with self.subTest(fault=fault.__name__, which=which.__name__):
                self.setUp()
                self.settle()
                which()
                fault()
                self.check(False, ["VERIFY FAILED"])
                rc, out = self.run_cmd(T.cmd_drift)
                self.assertEqual(rc, 1, out)
                self.assertNotIn("a move waits", out)

    def test_one_that_waits_to_leave_passes_too(self):
        """1.3.1 (opt-140): alone, and beside one that waits to move in"""
        self.settle()
        self.leaves()
        out = self.check(True, ["VERIFY PASSED", LEAVES])
        self.assertEqual((self.verified["from_lossless"], self.verified.get("to_lossless")), ({"radarr": 1}, None))
        said = S.summary_text(out.strip().splitlines()[-1])
        self.assertIn("1 movie waits to leave its Lossless copy: Changes, Run plan, then Apply. The upgrade search leaves it alone", said)
        rc, out = self.run_cmd(T.cmd_drift)
        self.assertEqual(rc, 0, out)
        self.assertIn(LEAVES, out)
        self.assertIn("by library: radarr a move waits", out)
        _path, plan, _out = self.plan()                              # only Apply moves it
        self.assertEqual([(m["from"], m["to"]) for m in plan["instances"]["radarr"]["ops"]["moves"]], [(LOSSLESS, "1080p")])
        self.arrives()
        out = self.check(True, [SAID, LEAVES])
        self.assertEqual((self.verified["from_lossless"], self.verified["to_lossless"]), ({"radarr": 1}, {"radarr": 1}))
        self.assertIn("1 movie waits to move to its Lossless copy and 1 movie waits to leave its Lossless copy",
                      S.summary_text(out.strip().splitlines()[-1]))
        self.assertEqual(self.run_cmd(T.cmd_drift)[0], 0)
        self.settle()                                                # Apply moves both, and nothing waits any more
        self.check(True)
        self.assertEqual((self.verified.get("from_lossless"), self.verified.get("to_lossless")), (None, None))

    def test_only_a_move_between_a_base_and_its_lossless_copy(self):
        """one into Keep still locks, and so does one the read doesn't prove"""
        there = [{"id": 1, "name": "1080p"}, {"id": 2, "name": LOSSLESS}, {"id": 3, "name": RV.KEEP}, {"id": 4, "name": "Other"}]
        lossless, x265, unread = RV.I.mi("x264", "TrueHD"), RV.I.mi("x265", "EAC3"), RV.I.mi("x265", "")

        def found(which, a, b, mi, profiles=there):
            pid = next(p["id"] for p in there if p["name"] == a)
            live = {"profiles": profiles, "items": [{"id": 5, "qualityProfileId": pid, "movieFile": mi and {"mediaInfo": mi}}]}
            return len(which(self.model, "radarr", "radarr", live, {"moves": [{"id": 5, "title": "x", "from": a, "to": b}]}))
        for a, b in ((RV.KEEP, LOSSLESS), ("1080p", RV.KEEP), (LOSSLESS, "1080p"), (LOSSLESS, RV.KEEP), ("Other", LOSSLESS)):
            self.assertEqual(found(T.lossless_waiting, a, b, lossless), 0, (a, b))
        for a, b in ((LOSSLESS, RV.KEEP), (LOSSLESS, "Other"), (RV.KEEP, "1080p"), ("1080p", LOSSLESS), ("1080p", "Other")):
            self.assertEqual(found(T.lossless_leaving, a, b, x265), 0, (a, b))
        self.assertEqual(found(T.lossless_waiting, "1080p", LOSSLESS, lossless), 1)
        self.assertEqual(found(T.lossless_leaving, LOSSLESS, "1080p", x265), 1)
        for mi in (lossless, unread, {}, None):                      # still lossless, or not read
            self.assertEqual(found(T.lossless_leaving, LOSSLESS, "1080p", mi), 0, mi)
        self.assertEqual(found(T.lossless_leaving, LOSSLESS, "1080p", x265, there[1:]), 0)     # no base profile to go back to
        with mock.patch.object(self.model, "protected", lambda n: True):
            self.assertEqual(found(T.lossless_leaving, LOSSLESS, "1080p", x265), 0)

    def test_a_wrong_or_incomplete_read_never_opens_it(self):
        self.settle()
        self.arrives()
        self.wrong_reads()

    def test_nor_for_one_that_leaves(self):
        self.settle()
        self.leaves()
        self.radarr.items.append(self.radarr.items.pop(next(i for i, m in enumerate(self.radarr.items) if m["id"] == 1)))
        self.wrong_reads()

    def wrong_reads(self):
        real = type(self.radarr).get

        def reads(change):
            def get(arr, path):
                got = real(arr, path)
                return change(copy.deepcopy(got)) if path == "/movie" else got
            return mock.patch.object(type(self.radarr), "get", get)

        def stop(_got):
            raise RuntimeError("GET /movie: HTTP 502")
        for name, change in (
                ("a title in a profile that isn't in the list", lambda g: g + [dict(g[0], id=77, qualityProfileId=99)]),
                ("the same movie twice", lambda g: g + [g[-1]]),
                ("not a list", lambda g: {"page": "login"}), ("the read breaks off", stop)):
            with self.subTest(name), reads(change):
                try:
                    rc, out = self.run_cmd(T.cmd_verify)
                except (T.Abort, RuntimeError, KeyError) as e:
                    rc, out = 1, str(e)
                self.assertEqual((rc, self.verified), (1, None), out)
        self.check(True)

    def test_queue_cleaning_keeps_its_hold_there(self):
        """a pass with a waiting move is no word that Radarr's "not an upgrade" is right in that library"""
        self.settle()
        self.arrives()
        _rc, out = self.run_cmd(T.cmd_drift)
        libs = S.drift_libraries(0, out.splitlines())
        self.assertEqual(libs, {"radarr": "move"})
        svc = type("Svc", (), {k: getattr(S.Service, k) for k in ("not_upgrade_hold", "not_upgrade_libs", "not_upgrade_args")})()
        svc.jobs = {"drift": {"rc": 0, "libraries": libs}}
        args = svc.not_upgrade_args()
        self.assertEqual(args[-2:], ["--not-upgrade-libs", "radarr=move"])
        per = T.not_upgrade_libs(type("A", (), {"hold_not_upgrade": args[1], "not_upgrade_libs": args[-1]}))
        self.assertIn("waits to move to its Lossless copy", T.not_upgrade_lib_hold("radarr", args[1], per, ""))
        svc.jobs = {"drift": {"rc": 0, "libraries": {"radarr": "clean"}}}
        self.assertEqual(svc.not_upgrade_args(), [])


class QueueCleaning(C.ServiceBase):
    """the owner's yes is for the upgrade search alone: what the failed check paused before stays paused"""
    WAITS = "VERIFY PASSED - sweep unlocked for this exact tool/data/config (1 movie waits to move to its Lossless copy: plan, then Apply)"
    CLEAN = "VERIFY PASSED - sweep unlocked for this exact tool/data/config"

    def passed(self, line, **ver):
        svc = self.svc = self.service(jobs={"queue-clean": {"every_hours": 0.5, "apply": True}, "verify": {"at": "03:30"}})
        self.runner.rcs, self.runner.lines = {}, {"verify": [line]}
        svc.config_unedited = lambda: False
        RV.I.wjson(os.path.join(svc.state_dir, "verified.json"), dict({"at": "2026-12-28T03:30:00", "desired_hash": "x"}, **ver))
        svc.run_job("verify")
        self.assertEqual((svc.jobs["verify"]["rc"], svc.sweep["blocked"]), (0, None))
        return svc

    def applied(self, svc):
        seen, run = [], self.runner.run

        def spy(name, args, log, should_abort=lambda: False):
            seen.append(list(args))
            return run(name, args, log, should_abort)
        with mock.patch.object(self.runner, "run", spy):
            svc.run_job("queue-clean")
        return "--apply" in seen[-1]

    def test_removals_stay_paused_while_a_movie_waits(self):
        # the check's line is cut at 200 characters: verified.json alone holds too, and so does the line alone
        for line, ver in ((self.WAITS, {"to_lossless": {"radarr": 1}}), (self.WAITS, {}), (self.CLEAN, {"to_lossless": {"radarr": 1}}),
                          (self.CLEAN, {"to_lossless": ["odd"]})):
            with self.subTest(line=line[-30:], ver=ver):
                svc = self.passed(line, **ver)
                self.assertTrue(svc.queue_apply_hold().startswith("removals paused: 1 movie waits to move to its Lossless copy"))
                self.assertFalse(self.applied(svc))
        svc = self.passed(self.CLEAN, to_lossless={"radarr": 2, "kids": 1})
        self.assertIn("3 movies wait to move to their Lossless copy", svc.queue_apply_hold())

    def test_and_while_one_waits_to_leave_it(self):
        """1.3.1 (opt-140): the yes is for the search alone, so what the failed check paused stays paused"""
        line = self.CLEAN + ". (1 movie waits to leave its Lossless copy: plan, then Apply)"
        for said, ver in ((line, {"from_lossless": {"radarr": 1}}), (line, {}), (self.CLEAN, {"from_lossless": {"kids": 1}}),
                          (self.CLEAN, {"from_lossless": ["odd"]})):
            with self.subTest(line=said[-30:], ver=ver):
                svc = self.passed(said, **ver)
                hold = svc.queue_apply_hold()
                self.assertTrue(hold.startswith("removals paused: 1 movie waits to leave its Lossless copy, and a removal"), hold)
                self.assertNotIn("holds the move back", hold)
                self.assertTrue(S.is_lossless_hold(hold))
                self.assertFalse(self.applied(svc))
        self.assertIn("1 movie waits to move to its Lossless copy and 2 movies wait to leave their Lossless copy",
                      self.passed(self.WAITS, from_lossless={"radarr": 2}).queue_apply_hold())

    def test_and_while_a_title_cannot_move_to_keep(self):
        """1.2.8: its move is held, so it stays where a removal could have it searched. 1.2.7 paused through the failed check"""
        said = self.CLEAN + ". (1 title can't move to Keep: run plan)"
        for line, ver in ((said, {"to_keep": {"radarr": 1}}), (said, {}), (self.CLEAN, {"to_keep": {"kids": 1}}), (self.CLEAN, {"to_keep": ["odd"]})):
            with self.subTest(line=line[-30:], ver=ver):
                svc = self.passed(line, **ver)
                hold = svc.queue_apply_hold()
                self.assertTrue(hold.startswith("removals paused: 1 title on your Keep list can't move to Keep"))
                self.assertFalse(self.applied(svc))
        h = S.render_queue({"at": "2026-12-28T04:00:00", "rows": [], "applied": False}, hold, "x")
        self.assertIn("<section class=warn><p>Removals paused: 1 title on your Keep list can&#x27;t move to Keep", h)
        self.assertIn("href='/changes'>Changes to apply", h)

    def test_without_one_they_run(self):
        svc = self.passed(self.CLEAN)
        self.assertIsNone(svc.queue_apply_hold())
        self.assertTrue(self.applied(svc))

    def test_the_queue_page_says_why_and_what_to_do(self):
        svc = self.passed(self.WAITS, to_lossless={"radarr": 1})
        rep = {"at": "2026-12-28T04:00:00", "rows": [], "applied": False}
        h = S.render_queue(rep, svc.queue_apply_hold(), "x")
        self.assertIn("<section class=warn><p>Removals paused: 1 movie waits to move to its Lossless copy", h)
        self.assertIn("href='/changes'>Changes to apply", h)
        self.assertNotIn("Config backups →", h)

    def test_the_config_checks_line_says_it(self):
        for line in (self.WAITS, self.CLEAN + ". (1 title can't move to Keep: run plan)"):
            self.assertIn("queue cleaning's own removals are paused", S.summary_text(line))
        self.assertNotIn("queue cleaning", S.summary_text(self.CLEAN))

    def test_a_plan_still_reads_every_library(self):
        """a plan of one library alone would leave the waiting move of another out"""
        ed = [{"kind": "score", "instance": "radarr", "key": "av1", "value": -750}]
        for line, ver, drift, want in ((self.CLEAN, {}, {}, ["radarr"]), (self.WAITS, {}, {}, None),
                                       (self.CLEAN, {"to_lossless": {"kids": 1}}, {}, None),
                                       (self.CLEAN, {"from_lossless": {"kids": 1}}, {}, None),
                                       (self.CLEAN, {}, {"rc": 0, "libraries": {"radarr": "move"}}, None),
                                       (self.CLEAN, {}, {"rc": 0, "libraries": {"radarr": "keep"}}, None)):
            with self.subTest(line=line[-30:], ver=ver, drift=drift):
                svc = self.passed(line, **ver)
                svc.jobs["drift"] = drift
                managed = [n for n, c in svc.cfg["instances"].items() if c.get("mode") != "protect"]
                svc.plan_result = {"at": "2026-12-20T10:00:00", "rc": 0, "edits": [], "live_sig": svc._live_sig(),
                                   "others_clean": [n for n in managed if n != "radarr"]}
                self.assertEqual(svc.plan_scope(ed), want)


class TheSearch(LosslessBase):
    def row(self, i, lane):
        return {"instance": "radarr", "app": "radarr", "id": i, "title": f"t{i}", "season": "", "gbh": 5, "lane": lane, "gain": 900,
                "reason": "r", "path": None, "score": 5}

    def test_in_no_lane_also_with_an_own_number(self):
        self.settle()
        self.arrives()
        self.arrives(10, audio="AC3")
        lanes = [L for L in T.LANE_ORDER]
        for lane in lanes:
            rows = [self.row(9, lane), self.row(10, lane)]
            none = lambda *a, **k: []  # noqa: E731
            sw = {"own_score_under": {"radarr": 9999}, "lanes": {L: 5 for L in lanes}}
            with self.subTest(lane=lane), mock.patch.object(T, "sweep_targets", lambda *a: rows if lane in ("x264", "cf_score") else []), \
                    mock.patch.object(T, "wanted_targets", lambda m, c, s, L, p: rows if L == lane else []), \
                    mock.patch.object(T, "fix_lane_targets", lambda *a, **k: (rows if lane in T.FIX_LANES else [], [])), \
                    mock.patch.dict(T.LANE_TARGETS, {T.OWN_SCORE: (lambda *a, **k: rows) if lane == T.OWN_SCORE else none}):
                plan = T.sweep_plan(self.model, self.clients, sw, {}, {})
                self.assertEqual({r["id"]: r["skip"] for r in plan[lane]}, {9: T.LOSSLESS_WAIT_SKIP, 10: ""})
                self.assertEqual([r["id"] for r in T.interleave(plan)], [10])

    def test_one_that_waits_to_leave_is_in_no_search_and_the_others_are(self):
        """1.3.1 (opt-140): the whole run. One waits from the start, one gets another file after the run made its list"""
        for late in (False, True):
            with self.subTest(late=late):
                self.setUp()
                self.settle()
                self.arrives(10, audio="AC3")
                if not late:
                    self.leaves()
                    self.check(True, [LEAVES])
                else:
                    self.check(True)
                rows = [self.row(1, "x264"), self.row(10, "x264")]
                held = [r.get("to_lossless") for r in T.hold_lossless(self.model, self.clients, copy.deepcopy(rows))]
                self.assertEqual(held, [None if late else T.LOSSLESS_LEAVE_SKIP, None])
                real, sent = T.interleave, []

                def listed(plan, *a):
                    got = real(plan, *a)
                    if late:
                        self.leaves()
                    return got
                with mock.patch.object(T, "sweep_targets", lambda *a: rows), mock.patch.object(T, "interleave", listed), \
                        mock.patch.object(T, "files_changed", lambda *a: ""), mock.patch.object(
                        T, "search_target", lambda m, c, a, r, near: sent.append(r["id"]) or ("searched", None, True)):
                    rc, out = self.run_cmd(T.cmd_sweep, apply=True, batch=None, pause=None, max_batches=1, preview=None, probe=None)
                self.assertEqual(sent, [10], out)
                self.assertEqual("not searched, " + T.LOSSLESS_LEAVE_SKIP in out, late, out)

    def test_a_base_profile_on_the_delete_list_is_not_what_apply_moves_it_to(self):
        """no plan makes that move, so the search doesn't say "plan, then Apply" of it: as before 1.3.1"""
        self.settle()
        self.leaves()
        self.model.c["instances"]["radarr"]["delete_profiles"] = ["1080p"]
        cli = self.clients["radarr"][0]
        self.assertEqual(T.lossless_waiting_ids(self.model, "radarr", cli, "radarr"), {})

    def test_a_copy_that_is_on_the_delete_list(self):
        """1.2.8: no plan moves it there, so "plan, then Apply" isn't the way out. It is held all the same"""
        self.settle()
        self.arrives()
        self.arrives(10, audio="AC3")
        self.model.c["instances"]["radarr"]["delete_profiles"] = [LOSSLESS]
        said = T.LOSSLESS_GONE_SKIP.format(to=LOSSLESS)
        self.assertIn(f"its Lossless copy '{LOSSLESS}' is in the library's delete_profiles", said)
        rows = T.hold_lossless(self.model, self.clients, [self.row(9, "x264"), self.row(10, "x264")])
        self.assertEqual([r.get("to_lossless") for r in rows], [said, None])
        it = next(x for x in self.radarr.items if x["id"] == 9)
        movie = {**it, "movieFile": next(f for f in self.radarr.files if f["movieId"] == 9)}
        self.assertEqual(T.lossless_waiting_ids(self.model, "radarr", self.clients["radarr"][0], "radarr", [movie]), {9: said})

    def test_a_copy_that_nothing_scores(self):
        """1.2.8: a base profile that has scores and isn't named in score_profiles, and a hand-made Lossless copy without any:
        an ordinary upgrade could replace the lossless sound there. The movie stays, and no search looks for it"""
        self.settle()
        base = copy.deepcopy(self.radarr.profiles[0])
        base.update(id=70, name="Mine")
        bare = copy.deepcopy(base)
        bare.update(id=71, name="Mine" + T.SEP + "Lossless", formatItems=[dict(f, score=0) for f in base["formatItems"]])
        self.assertTrue(any(f["score"] for f in base["formatItems"]))
        self.radarr.profiles += [base, bare]
        self.arrives(9, qualityProfileId=70)
        self.arrives(10, qualityProfileId=70, audio="AC3")
        ops, _R = T.plan_instance(self.model, "radarr", "radarr", T.read_live(self.clients["radarr"][0], "radarr"))
        self.assertNotIn(9, [m["id"] for m in ops["moves"]])
        self.assertIn(f"1 title not moved into '{bare['name']}'", str(ops["notes"]))
        self.assertIn(f"'{bare['name']}' has the name of a Lossless copy, but nothing scores it here", str(ops["notes"]))
        rows = T.hold_lossless(self.model, self.clients, [self.row(9, "x264"), self.row(10, "x264")])
        self.assertEqual([r.get("to_lossless") for r in rows], [T.LOSSLESS_BARE_SKIP.format(to=bare["name"], base="Mine"), None])
        bare["formatItems"][0]["score"] = 5                              # it has scores of its own: as before
        rows = T.hold_lossless(self.model, self.clients, [self.row(9, "x264")])
        self.assertEqual(rows[0]["to_lossless"], T.LOSSLESS_WAIT_SKIP)

    def test_a_held_move_still_counts_as_waiting(self):
        """1.2.8 (writes-3): no plan moves it, its sound can be replaced all the same: the check, the drift and queue cleaning's
        pause go on as they did for a planned one"""
        self.settle()
        self.arrives()
        self.model.c["instances"]["radarr"]["delete_profiles"] = [LOSSLESS]
        out = self.check(True, [SAID, f"warn  radarr: 1 title not moved into '{LOSSLESS}'"])
        self.assertIn(f"({SAID})", out.strip().splitlines()[-1])
        self.assertEqual(self.verified["to_lossless"], {"radarr": 1})
        self.assertTrue(S.lossless_hold(out.strip().splitlines()[-1], {}))
        self.assertIn("when the plan holds the move back, it says what to change first", S.lossless_hold("", self.verified))
        rc, out = self.run_cmd(T.cmd_drift)
        self.assertEqual(rc, 0, out)
        self.assertIn("radarr a move waits", out)

    def test_allow_an_upgrade_does_not_let_it_go(self):
        r = dict(self.row(9, "x264"), to_lossless=T.LOSSLESS_WAIT_SKIP)
        self.assertEqual(T.plan_skip(r, {T.target_key(r): {"allow": {"at": 1}}}, {}, None, set(), {}, 1), T.LOSSLESS_WAIT_SKIP)

    def test_not_known_is_not_searched(self):
        self.settle()
        with mock.patch.object(T, "plan_moves", side_effect=RuntimeError("HTTP 502")):
            rows = T.hold_lossless(self.model, self.clients, [self.row(3, "x264")])
        self.assertIn("couldn't be read", T.plan_skip(rows[0], {}, {}, None, set(), {}, 1))

    def test_asked_again_right_before_the_search(self):
        self.settle()
        self.arrives()
        self.arrives(10, audio="AC3")
        arr = self.radarr
        got = {it["id"]: it for it in arr.get("/movie")}

        class Now:
            def get(self, path):
                if path.startswith("/movie/"):
                    return got[int(path.rsplit("/", 1)[1])]
                return arr.get(path)
        self.assertEqual(T.lossless_now(self.model, "radarr", Now(), "radarr", self.row(9, "x264")), T.LOSSLESS_WAIT_SKIP)
        self.assertEqual(T.lossless_now(self.model, "radarr", Now(), "radarr", self.row(10, "x264")), "")
        got[10] = {}
        self.assertTrue(T.lossless_now(self.model, "radarr", Now(), "radarr", self.row(10, "x264")))

    def test_a_run_leaves_it_alone(self):
        """the whole run: one waits from the start, one's file is read as lossless after the run made its list"""
        for late in (False, True):
            with self.subTest(late=late):
                self.setUp()
                self.settle()
                self.arrives()
                self.arrives(10, audio="AC3")
                self.check(True, [SAID])
                real = T.interleave

                def listed(plan, *a):
                    got = real(plan, *a)
                    self.assertIn(10, [r["id"] for r in got])
                    if late:
                        next(f for f in self.radarr.files if f["movieId"] == 10)["mediaInfo"] = RV.I.mi("x264", "TrueHD")
                    return got
                sent = []
                with mock.patch.object(T, "interleave", listed), mock.patch.object(
                        T, "search_target", lambda m, c, a, r, near: sent.append(r["id"]) or ("searched", None, True)):
                    rc, out = self.run_cmd(T.cmd_sweep, apply=True, batch=None, pause=None, max_batches=1, preview=None, probe=None)
                self.assertEqual((9 in sent, 10 in sent), (False, not late), out)
                self.assertEqual("not searched, " + T.LOSSLESS_WAIT_SKIP in out, late, out)

    def test_why_not_says_so(self):
        self.settle()
        self.arrives()
        res = T.why_not(self.model, self.clients, "Quiet Harbor 9")
        ts = res["titles"][0]["targets"]
        self.assertTrue(ts, res)
        self.assertEqual({t["skip"] for t in ts}, {T.LOSSLESS_WAIT_SKIP})
        self.assertIn("Lossless copy", res["titles"][0]["verdict"])
        h = S.why_not_sentence(res["titles"][0], buttons=True)
        self.assertIn("Run plan on <a href='/changes#plan'>Changes</a>, then press Apply.", h)
        self.assertNotIn("Search now", h)

    def test_why_not_names_the_way_out_of_each_and_offers_no_search(self):
        """1.2.8: a copy that is on the delete list, and one that nothing scores"""
        libs = {"radarr": {"app": "radarr"}}
        plan = "plan on <a href='/changes#plan'>Changes</a>, then press Apply."
        for why, words in ((T.LOSSLESS_WAIT_SKIP, "Run " + plan), (T.LOSSLESS_LEAVE_SKIP, "Run " + plan),
                           (T.LOSSLESS_GONE_SKIP.format(to=LOSSLESS), "Take that copy off <code>delete_profiles</code>"),
                           (T.LOSSLESS_BARE_SKIP.format(to=LOSSLESS, base="1080p"), "Tick its profile under")):
            t = {"id": 9, "instance": "radarr", "title": "Quiet Harbor 9", "year": 2020, "monitored": True,
                 "targets": [{"lane": "x264", "skip": why}]}
            h = S.why_not_card(t, libs, None, "/why-not")
            with self.subTest(why=why):
                self.assertIn(words, h)
                self.assertIn(plan, h)
                self.assertNotIn("Search now", h)
                self.assertNotIn("Nothing to do", h)
                self.assertIn("Interactive Search", h)
        t["targets"][0]["skip"] = "searched in the last 7 days"
        self.assertIn("Search now", S.why_not_card(t, libs, None, "/why-not"))

    def test_the_pages_say_it_in_amber(self):
        line = "VERIFY PASSED - sweep unlocked for this exact tool/data/config. (2 movies wait to move to their Lossless copy: plan, then Apply)"
        self.assertTrue(S.verify_lossless_said(line))
        job = {"rc": 0, "summary": line}
        kind, pill = S.job_pill("verify", job)
        self.assertEqual(kind, "ok")
        for w in ("p-warn", "href='/changes#plan'", ">2 movies wait<", "removals are paused"):
            self.assertIn(w, pill)
        tiles = S.status_tiles({"jobs": {"verify": job}, "strip": {"verify_age_h": 1}})
        tiles = tiles if isinstance(tiles, str) else "".join(tiles)
        self.assertIn("2 movies wait for Apply, removals paused", tiles)
        self.assertRegex(tiles, "<a class='tile warn' href='/changes#plan'[^>]*><span>Config check<")
        self.assertEqual([sentence(x) for x in S.tasks_tally_lines([(9, 0, "verify", job, kind, pill)], {"ok": 1})], ["1 OK (Config check: 2 movies wait for Apply)"])
        line = line[:-1] + ") (1 movie waits to leave its Lossless copy: plan, then Apply)"      # 1.3.1: both ways, counted together
        self.assertIn(">3 movies wait<", S.job_pill("verify", dict(job, summary=line))[1])


class TheApply(LosslessBase):
    def go(self, between, before=None):
        """a plan, what happens then, and its Apply"""
        self.radarr.profiles[0]["cutoffFormatScore"] += 7
        path, plan, _out = self.plan()
        between()
        writes = len(self.radarr.writes)
        try:
            rc, out = self.run_cmd(T.cmd_apply, planfile=path, confirm_deletes=True)
        except T.Abort as e:
            rc, out = "refused", str(e)
        return rc, out, len(self.radarr.writes) - writes

    def test_a_movie_arrives_between_plan_and_apply(self):
        for part in ("the copy is there", "no copy yet"):
            with self.subTest(part):
                self.setUp()
                self.settle()
                if part == "no copy yet":
                    self.no_copy()
                rc, out, wrote = self.go(self.arrives)
                self.assertEqual(rc, 0, out)
                self.assertTrue(wrote)
                self.assertIn("APPLY OK", out)
                self.assertIn("1 title(s) arrived or moved since the plan: the next plan moves it", out)
                # it wasn't in the plan the owner saw: not moved
                self.assertEqual(next(it for it in self.radarr.items if it["id"] == 9)["qualityProfileId"], 1)

    def test_a_movie_arrives_before_part_1(self):
        """a first setup's part 1 counts what it holds back: one more held move is no difference"""
        held = FM.Base("setUp")
        try:
            held.setUp()
            self.part_1(held)
        finally:
            held.doCleanups()           # its own connect goes before this class puts the real one back

    def part_1(self, held):
        _rc, out = held.run_cmd(T.cmd_plan)
        path = held.plan_file(out)
        n = held.plan_ops(out)["rollout"]["held_other"]
        held.mem.items.append({"id": 9, "title": "Quiet Harbor", "year": 2020, "qualityProfileId": 1, "monitored": True,
                               "hasFile": True, "runtime": 130})
        held.mem.files.append({"id": 90, "movieId": 9, "size": 14e9, "releaseGroup": "LEGACY264",
                               "mediaInfo": RV.I.mi("x264", "DTS-HD MA")})
        now, _x = T.plan_instance(held.model, "radarr", "radarr", T.read_live(held.mem, "radarr"))
        self.assertEqual(now["rollout"]["held_other"], n + 1)
        rc, out = held.run_cmd(T.cmd_apply, planfile=path)
        self.assertEqual(rc, 0, out)
        self.assertIn("APPLY OK", out)

    def test_a_late_title_hides_no_real_leftover(self):
        """1.2.8: the late move is no fault, and what the app put back beside it still is"""
        self.settle()
        real = T.execute

        def put_back(*a, **k):
            real(*a, **k)
            if k.get("readback", True):                    # the Apply itself, not the plan's rehearsal in memory
                self.radarr.profiles[0]["cutoffFormatScore"] += 5
        with mock.patch.object(T, "execute", put_back):
            rc, out, _ = self.go(self.arrives)
        self.assertEqual(rc, 1, out)
        self.assertIn("1 title(s) arrived or moved since the plan", out)
        self.assertIn("re-plan after apply still shows 1 change(s)", out)

    def test_one_more_held_title_is_no_difference(self):
        """1.2.8: how many titles a move is held for is words: a title that comes to it since the plan doesn't refuse the Apply"""
        self.settle()
        base = dict(copy.deepcopy(self.radarr.profiles[0]), id=70, name="Mine")
        bare = dict(copy.deepcopy(base), id=71, name="Mine" + T.SEP + "Lossless")
        bare["formatItems"] = [dict(f, score=0) for f in base["formatItems"]]
        self.radarr.profiles += [base, bare]
        self.arrives(9, qualityProfileId=70)
        rc, out, wrote = self.go(lambda: self.arrives(10, qualityProfileId=70))
        self.assertEqual(rc, 0, out)
        self.assertTrue(wrote)
        ops, _R = T.plan_instance(self.model, "radarr", "radarr", T.read_live(self.clients["radarr"][0], "radarr"))
        self.assertIn("2 titles not moved into 'Mine", str(ops["held_moves"]))       # one when the plan was made

    def test_a_late_title_while_the_sizes_are_read_again(self):
        """1.2.8: each new read leaves the late move out too, or it could never come to nothing"""
        self.settle()
        with mock.patch.object(T, "only_size_ops", lambda ops: True), mock.patch.object(T.time, "sleep", lambda s: None):
            rc, out, _ = self.go(self.arrives)
        self.assertEqual(rc, 0, out)
        self.assertIn("APPLY OK", out)

    def test_a_planned_title_that_left_is_said(self):
        self.settle()
        self.no_copy()
        self.arrives()

        def leaves():
            self.radarr.items = [it for it in self.radarr.items if it["id"] != 9]
        rc, out, wrote = self.go(leaves)
        self.assertEqual((rc, wrote), ("refused", 0), out)
        self.assertIn("left or moved since the plan", out)
        self.assertNotIn("edited by hand", out)

    def test_an_edited_plan_is_still_refused(self):
        self.settle()
        self.radarr.profiles[0]["cutoffFormatScore"] += 7
        path, plan, _out = self.plan()
        plan["instances"]["radarr"]["ops"]["profile_update"][0]["changes"].append("x: 1 -> 2")
        RV.I.wjson(path, plan)
        self.arrives()
        with self.assertRaises(T.Abort) as cm:
            self.run_cmd(T.cmd_apply, planfile=path, confirm_deletes=True)
        self.assertIn("edited by hand", str(cm.exception))

    def waiting_plan(self):
        """a plan that moves movie 9 to its Lossless copy, and changes a score -> (its file, the plan)"""
        self.settle()
        self.arrives()
        self.radarr.profiles[0]["cutoffFormatScore"] += 7
        path, plan, _out = self.plan()
        self.assertEqual([m["id"] for m in plan["instances"]["radarr"]["ops"]["moves"]], [9])
        return path, plan

    def test_a_planned_move_taken_out_of_the_file_by_hand_fails(self):
        path, plan = self.waiting_plan()
        plan["instances"]["radarr"]["ops"]["moves"] = []
        RV.I.wjson(path, plan)
        rc, out = self.run_cmd(T.cmd_apply, planfile=path, confirm_deletes=True)
        self.assertEqual(rc, 1, out)
        self.assertIn("POST-APPLY CHECKS FAILED", out)
        self.assertNotIn("arrived or moved since the plan", out)

    def test_a_keep_staged_after_the_plan_makes_it_an_old_plan(self):
        """the title itself didn't change: its new move is the owner's, and the plan on the page doesn't show it"""
        self.settle()
        self.radarr.profiles[0]["cutoffFormatScore"] += 7
        path, plan, _out = self.plan()
        it = next(x for x in self.radarr.items if x["qualityProfileId"] == 1)
        with open(self.overlay, encoding="utf-8") as fh:
            ov = json.load(fh)
        lists = ov["instances"].setdefault("radarr", {}).setdefault("variants", {})
        lists["Keep"] = [*(lists.get("Keep") or []), {"title": it["title"], "year": it["year"]}]
        RV.I.wjson(self.overlay, ov)
        state, self.model = self.model.state_dir, T.Model(config_path=RV.I.CONFIG, overlay_path=self.overlay)
        self.model.state_dir = state
        n = len(self.radarr.writes)
        with self.assertRaisesRegex(T.Abort, "made with a different overlay"):
            self.run_cmd(T.cmd_apply, planfile=path, confirm_deletes=True)
        self.assertEqual(len(self.radarr.writes), n)

    def test_a_plan_without_its_own_list_calls_no_move_late(self):
        self.settle()
        self.radarr.profiles[0]["cutoffFormatScore"] += 7
        path, plan, _out = self.plan()
        del plan["instances"]["radarr"]["moved"]
        RV.I.wjson(path, plan)
        self.arrives()
        rc, out = self.run_cmd(T.cmd_apply, planfile=path, confirm_deletes=True)
        self.assertEqual(rc, 1, out)
        self.assertIn("POST-APPLY CHECKS FAILED", out)

    def test_a_title_moved_by_something_else_during_the_apply_fails(self):
        """another tool puts a movie of the Lossless copy back in the base profile while the Apply writes"""
        self.settle()
        gone = next(p["id"] for p in self.radarr.profiles if p["name"] == LOSSLESS)
        it = next(x for x in self.radarr.items if x["qualityProfileId"] == gone)
        self.radarr.profiles[0]["cutoffFormatScore"] += 7
        path, plan, _out = self.plan()
        self.assertEqual(plan["instances"]["radarr"]["ops"]["moves"], [])

        class Writes(list):
            def append(me, x):
                it["qualityProfileId"] = 1
                super().append(x)
        self.radarr.writes = Writes(self.radarr.writes)
        rc, out = self.run_cmd(T.cmd_apply, planfile=path, confirm_deletes=True)
        self.assertEqual(it["qualityProfileId"], 1)
        self.assertEqual(rc, 1, out)
        self.assertIn("POST-APPLY CHECKS FAILED", out)

    def test_the_files_a_late_title_would_demote_are_no_difference(self):
        """a plan with nothing to confirm isn't refused for a movie that came after it"""
        self.settle()
        self.radarr.profiles[0]["cutoffFormatScore"] += 7
        path, plan, _out = self.plan()
        self.arrives()
        rows, real = [], T.demotions_report

        def report(model, dem_rows, *a, **kw):
            rows.append({n: [m["id"] for m in r[2].get("moves") or []] for n, r in dem_rows.items()})
            return real(model, dem_rows, *a, **kw)
        with mock.patch.object(T, "demotions_report", report):
            rc, out = self.run_cmd(T.cmd_apply, planfile=path, confirm_deletes=True)
        self.assertEqual(rc, 0, out)
        self.assertEqual(rows[0], {"radarr": []})

    def test_a_move_the_apply_did_not_make_still_fails(self):
        before = {"profiles": [{"id": 1, "name": "1080p"}], "items": [{"id": 9, "qualityProfileId": 1, "movieFile": {"id": 90}}]}
        mv = {"id": 9, "title": "x", "from": "1080p", "to": LOSSLESS}
        other = dict(before, items=[dict(before["items"][0], movieFile={"id": 91})])
        self.assertEqual(T.late_moves({"moves": [mv]}, {"moves": [mv]}, [], before, other), [])
        self.assertEqual(T.late_moves({"moves": [mv]}, {"moves": []}, [], before, other), [mv])
        # planned and not made, or there all along and not planned: a fault of this Apply
        self.assertEqual(T.late_moves({"moves": [mv]}, {"moves": [mv]}, [], before, copy.deepcopy(before)), [])
        self.assertEqual(T.late_moves({"moves": [mv]}, {"moves": []}, [], before, copy.deepcopy(before)), [])
        self.assertEqual(T.late_moves({"moves": [mv]}, {"moves": []}, [], dict(before, items=[]), before), [mv])


if __name__ == "__main__":
    unittest.main()
