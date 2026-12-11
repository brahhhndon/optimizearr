"""qBittorrent items 58b and 58c: Seed without limit (torrents/setShareLimits: one torrent a write, raise only, the
qB 5.2/5.3 parameters echoed, Undo only where it can't make an arr remove the torrent) and the scheduled qbit-tag job
(addTags only, report-only until apply, held, never Run now). Also the _qb_num / _qb_float split. Offline.
Run: python3 -m unittest discover -s tests -v"""
import json, os, subprocess, sys, time, unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.dirname(HERE))
import _testenv  # noqa: E402,F401  each test starts clean (tests/_testenv.py)
import arrtool as T  # noqa: E402
import service as S  # noqa: E402
import test_changes as CH  # noqa: E402
import test_qbit_writes as QW  # noqa: E402

H1, H2, H3 = QW.H1, QW.H2, QW.H3


def _no_inherited_tests(cls, *bases):
    """run only this class's own tests (the base classes' tests run in their own modules)"""
    for b in bases:
        for name in dir(b):
            if name.startswith("test") and name not in cls.__dict__:
                setattr(cls, name, None)
    return cls


def lim(h, **kw):
    """a private torrent on qB 5.3 with a 1.0 ratio limit it hasn't met"""
    t = QW.tor(h, ratio=0.4, ratio_limit=1.0, seeding_time_limit=-2, inactive_seeding_time_limit=-2,
               share_limit_action="Default", share_limits_mode="Default", private=True, last_activity=0)
    t.update(kw)
    return t


class NumberHelpers(unittest.TestCase):
    def test_qb_num_is_a_type_check(self):
        # availability 0 is the case the low-availability rule is for; a later helper of the same name once made it
        # falsy (and a numeric string truthy, which then failed the comparison)
        for v in (0, 0.0, 1, -1, 2.5):
            self.assertIs(T._qb_num(v), True, v)
        for v in (None, True, "0.5", "2", [], {}):
            self.assertIs(T._qb_num(v), False, v)
        self.assertEqual(T._qb_float("2"), 2.0)
        self.assertEqual(T._qb_float(0), 0.0)
        self.assertIsNone(T._qb_float(True))
        self.assertIsNone(T._qb_float("x"))

    def test_zero_availability_is_low(self):
        cfg = {"categories": {}}
        t = {"state": "downloading", "availability": 0, "progress": 0.2}
        self.assertEqual(T.queue_torrent_rule(t, None, cfg, {"status": "downloading"})[0], "low_availability")
        t["availability"] = "0.5"                       # not a number: not judged, and no TypeError
        self.assertEqual(T.queue_torrent_rule(t, None, cfg, {"status": "downloading"})[0], None)


class ShareShape(unittest.TestCase):
    base = {"hashes": H1, "ratioLimit": "-1", "seedingTimeLimit": "-1", "inactiveSeedingTimeLimit": "-2"}

    def test_allowed(self):
        for extra in ({}, {"shareLimitAction": "Stop"}, {"shareLimitAction": "Default", "shareLimitsMode": "MatchAll"}):
            self.assertEqual(T.qbit_write_refusal("torrents/setShareLimits", dict(self.base, **extra), 20), "", extra)
        self.assertEqual(T.qbit_write_refusal("torrents/setShareLimits", dict(self.base, ratioLimit="1.5",
                                                                               seedingTimeLimit="4320"), 20), "")

    def test_refused(self):
        bad = [dict(self.base, hashes=f"{H1}|{H2}"), dict(self.base, hashes="all"),
               {k: v for k, v in self.base.items() if k != "inactiveSeedingTimeLimit"},
               dict(self.base, shareLimitsMode="MatchAll"),                       # a mode without an action
               dict(self.base, shareLimitAction="Delete"),
               dict(self.base, shareLimitAction="Stop", shareLimitsMode="Both"),
               dict(self.base, ratioLimit="-3"), dict(self.base, ratioLimit="1e9"), dict(self.base, ratioLimit="10000"),
               dict(self.base, seedingTimeLimit="1.5"), dict(self.base, seedingTimeLimit="-5"),
               dict(self.base, extra="1"), dict(self.base, ratioLimit=-1)]
        for params in bad:
            self.assertTrue(T.qbit_write_refusal("torrents/setShareLimits", params, 20), params)


class UnlimitParams(unittest.TestCase):
    def test_echoes_action_and_mode_and_lifts_inactive(self):
        # the inactive limit goes to -1 too: left at -2 under a global inactive limit (1 minute on the owner's server)
        # the arr still counts the torrent at its goal and removes it
        p, before, why = T.qbit_unlimit_params(lim(H1, inactive_seeding_time_limit=600))
        self.assertEqual(why, "")
        self.assertEqual(p, {"hashes": H1, "ratioLimit": "-1", "seedingTimeLimit": "-1",
                             "inactiveSeedingTimeLimit": "-1", "shareLimitAction": "Default",
                             "shareLimitsMode": "Default"})
        self.assertEqual((before["ratio_limit"], before["inactive_seeding_time_limit"]), (1.0, 600))
        self.assertEqual(T.qbit_unlimit_params(lim(H1))[0]["inactiveSeedingTimeLimit"], "-1")   # never -2
        t = lim(H1, share_limit_action="Stop")
        del t["share_limits_mode"]                                                 # qB 5.2
        self.assertEqual(T.qbit_unlimit_params(t)[0]["shareLimitAction"], "Stop")
        self.assertNotIn("shareLimitsMode", T.qbit_unlimit_params(t)[0])
        del t["share_limit_action"]                                                # qB before 5.2
        self.assertEqual(set(T.qbit_unlimit_params(t)[0]), {"hashes", "ratioLimit", "seedingTimeLimit",
                                                            "inactiveSeedingTimeLimit"})

    def test_never_sends_minus_two_or_lowers(self):
        for t in (lim(H1), lim(H1, ratio_limit=-2, seeding_time_limit=30), lim(H1, ratio_limit=5)):
            p = T.qbit_unlimit_params(t)[0]
            self.assertEqual((p["ratioLimit"], p["seedingTimeLimit"]), ("-1", "-1"))

    def test_refusals(self):
        t = lim(H1)
        del t["inactive_seeding_time_limit"]
        self.assertIn("older than 4.6", T.qbit_unlimit_params(t)[2])
        self.assertIn("already", T.qbit_unlimit_params(lim(H1, ratio_limit=-1, seeding_time_limit=-1,
                                                           inactive_seeding_time_limit=-1))[2])
        # -1 / -1 with the inactive limit still on is not done yet
        self.assertEqual(T.qbit_unlimit_params(lim(H1, ratio_limit=-1, seeding_time_limit=-1))[2], "")
        self.assertIn("unknown share limit action", T.qbit_unlimit_params(lim(H1, share_limit_action="Nuke"))[2])
        self.assertIn("could not be read", T.qbit_unlimit_params(lim(H1, ratio_limit="x"))[2])

    def test_has_seed_limit(self):
        self.assertIs(T.qb_has_seed_limit(lim(H1), {}), True)
        self.assertIs(T.qb_has_seed_limit(lim(H1, ratio_limit=-2), {"max_ratio_enabled": False}), False)
        # a global inactive limit alone stops it too
        self.assertIs(T.qb_has_seed_limit(lim(H1, ratio_limit=-2), {"max_inactive_seeding_time_enabled": True,
                                                                   "max_inactive_seeding_time": 1}), True)
        self.assertIs(T.qb_has_seed_limit(lim(H1, ratio_limit=-2), {"max_ratio_enabled": True}), True)
        self.assertIsNone(T.qb_has_seed_limit(lim(H1, ratio_limit=-2), None))


class UndoRefusal(unittest.TestCase):
    def test_only_with_remove_completed_known_off_and_goal_not_met(self):
        now = lim(H1, ratio_limit=-1, seeding_time_limit=-1, ratio=0.4)
        before = {"ratio_limit": 1.0, "seeding_time_limit": -2}
        self.assertIn("Remove Completed", T.qbit_unlimit_undo_refusal(now, before, {}, True, 0))
        self.assertIn("Remove Completed", T.qbit_unlimit_undo_refusal(now, before, {}, None, 0))
        self.assertEqual(T.qbit_unlimit_undo_refusal(now, before, {}, False, 0), "")
        self.assertIn("seed goal", T.qbit_unlimit_undo_refusal(dict(now, ratio=1.2), before, {}, False, 0))
        self.assertIn("seed goal", T.qbit_unlimit_undo_refusal(now, {"ratio_limit": -2}, None, False, 0))  # unknown
        p, why = T.qbit_unlimit_undo_params(now, before)
        self.assertEqual((p["ratioLimit"], p["seedingTimeLimit"]), ("1", "-2"))   # -2 only on the way back
        self.assertIn("changed since", T.qbit_unlimit_undo_params(dict(now, ratio_limit=3), before)[1])


class Unlimit(QW.Act):
    def test_off_by_default(self):
        self.m.c.pop("qbit_writes")
        with self.assertRaises(T.Abort):
            self.act("qbit-unlimit-seed", H1, self.snap(lim(H1)))
        self.assertEqual(self.fake.posts, [])

    def test_write_journal_and_cap(self):
        snap = self.snap(lim(H1), lim(H2, ratio_limit=-1, seeding_time_limit=-1, inactive_seeding_time_limit=-1))
        self.act("qbit-unlimit-seed", f"{H1},{H2}", snap, preview=True)
        rows = {r["hash"]: r for r in self.out[-1]["preview"]["rows"]}
        self.assertTrue(rows[H1]["ok"])
        self.assertFalse(rows[H2]["ok"])
        self.assertEqual(self.fake.posts, [])                                      # a preview sends nothing
        self.act("qbit-unlimit-seed", f"{H1},{H2}", snap)
        self.assertEqual([p[0] for p in self.fake.posts], ["torrents/setShareLimits"])
        self.assertEqual(self.fake.posts[0][1]["ratioLimit"], "-1")
        self.assertIn("Undo id", self.out[-1]["message"])
        j = self.journal()
        self.assertEqual([r["phase"] for r in j], ["attempt", "ok"])
        self.assertEqual(j[0]["qbit"]["before"]["ratio_limit"], 1.0)
        with self.assertRaises(T.Abort):                                           # max_per_confirm 3
            self.act("qbit-unlimit-seed", ",".join(f"{i:040x}" for i in range(4)), snap)

    def run_undo(self, remove_completed, ratio=0.4):
        self.act("qbit-unlimit-seed", H1, self.snap(lim(H1)))
        batch = self.out[-1]["batch"]
        now = self.snap(lim(H1, ratio_limit=-1, seeding_time_limit=-1, ratio=ratio))
        T._qbit_undo(now, now["clients"]["qbit"], self.jpath, batch, False, lambda **r: self.out.append(r),
                     "qb20261209000000abcd", remove_completed=remove_completed)
        return self.out[-1]["message"]

    def test_undo_puts_the_limits_back_when_safe(self):
        msg = self.run_undo(False)
        self.assertIn("undid", msg)
        self.assertEqual(self.fake.posts[-1][1], {"hashes": H1, "ratioLimit": "1", "seedingTimeLimit": "-2",
                                                  "inactiveSeedingTimeLimit": "-2", "shareLimitAction": "Default",
                                                  "shareLimitsMode": "Default"})

    def test_undo_refused_with_remove_completed_on(self):
        msg = self.run_undo(True)
        self.assertEqual([p[0] for p in self.fake.posts], ["torrents/setShareLimits"])   # the forward write only
        self.assertIn("Remove Completed", msg)

    def test_undo_refused_with_remove_completed_unknown(self):
        msg = self.run_undo(None)
        self.assertEqual(len(self.fake.posts), 1)
        self.assertIn("Remove Completed", msg)

    def test_undo_restores_the_inactive_limit_it_lifted(self):
        self.act("qbit-unlimit-seed", H1, self.snap(lim(H1, inactive_seeding_time_limit=600)))
        batch = self.out[-1]["batch"]
        now = self.snap(lim(H1, ratio_limit=-1, seeding_time_limit=-1, inactive_seeding_time_limit=-1,
                            last_activity=int(time.time())))          # active now: not at its goal
        T._qbit_undo(now, now["clients"]["qbit"], self.jpath, batch, False, lambda **r: self.out.append(r),
                     "qb20261209000000abcd", remove_completed=False)
        self.assertEqual(self.fake.posts[-1][1]["inactiveSeedingTimeLimit"], "600")

    def test_undo_refusal_counts_the_inactive_limit(self):
        # with the old -2 inactive limit back under a 1-minute global one, a torrent idle for an hour is at its goal
        t = lim(H1, ratio_limit=-1, seeding_time_limit=-1, inactive_seeding_time_limit=-1, last_activity=0)
        before = {"ratio_limit": 1.0, "seeding_time_limit": -2, "inactive_seeding_time_limit": -2}
        prefs = {"max_inactive_seeding_time_enabled": True, "max_inactive_seeding_time": 1}
        self.assertIn("seed goal", T.qbit_unlimit_undo_refusal(t, before, prefs, False, now_ts=3600))
        self.assertEqual(T.qbit_unlimit_undo_refusal(t, before, {"max_inactive_seeding_time_enabled": False},
                                                     False, now_ts=3600), "")

    def test_undo_refused_when_it_would_be_at_its_goal(self):
        msg = self.run_undo(False, ratio=1.5)
        self.assertEqual(len(self.fake.posts), 1)
        self.assertIn("seed goal", msg)


_no_inherited_tests(Unlimit, QW.Act)


class Candidates(QW.Act):
    def test_listed_only_for_private_torrents_short_of_a_limit(self):
        cl = {"radarr": (self.arr, "radarr", "6")}
        snap = self.snap(lim(H1), lim(H2, private=False), lim(H3, ratio_limit=-1, seeding_time_limit=-1))
        c = T.qbit_candidates(snap, cl, T.qbit_writes_conf(self.m), model=self.m)
        self.assertEqual([r["hash"] for r in c["seed_limited"]], [H1])


_no_inherited_tests(Candidates, QW.Act)


class QbitTagJob(QW.Act):
    def journal(self):
        jdir = os.path.dirname(self.jpath)
        out = []
        for f in sorted(os.listdir(jdir)):
            with open(os.path.join(jdir, f)) as fh:
                out += [json.loads(x) for x in fh]
        return out

    def test_report_only_without_apply(self):
        snap = self.snap(QW.tor(H1), QW.tor(H2, tags="tracker.example.org"))
        T.qbit_tag_run(self.m, False, snap=snap)
        self.assertEqual(self.fake.posts, [])
        self.assertFalse(os.path.exists(os.path.dirname(self.jpath)))

    def test_apply_adds_missing_tags_only_and_undo_works(self):
        snap = self.snap(QW.tor(H1), QW.tor(H2, tags="tracker.example.org"),
                         QW.tor(H3, tracker="https://t.example.net/abcdef0123456789/announce"))
        T.qbit_tag_run(self.m, True, snap=snap)
        self.assertEqual({p[0] for p in self.fake.posts}, {"torrents/addTags"})
        self.assertEqual(sorted(p[1]["tags"] for p in self.fake.posts), ["t.example.net", "tracker.example.org"])
        self.assertNotIn("abcdef0123456789", json.dumps(self.journal()))             # never the passkey
        self.assertTrue(all(r["qbit"]["do"] == "qbit-tag-tracker" for r in self.journal()))
        self.act("qbit-undo", self.journal()[0]["qbit"]["batch"], snap)
        self.assertEqual(self.fake.posts[-1][0], "torrents/removeTags")

    def test_capped_and_needs_writes_on(self):
        snap = self.snap(*[QW.tor(f"{i:040x}", added_on=i) for i in range(5)])
        T.qbit_tag_run(self.m, True, snap=snap)
        self.assertEqual(len(self.fake.posts), 3)                                    # max_per_confirm 3, newest first
        self.assertEqual(self.fake.posts[0][1]["hashes"], f"{4:040x}")
        self.m.c["qbit_writes"]["enabled"] = False
        with self.assertRaises(T.Abort):
            T.qbit_tag_run(self.m, True, snap=snap)
        T.qbit_tag_run(self.m, False, snap=snap)                                     # the report still runs
        self.assertEqual(len(self.fake.posts), 3)


_no_inherited_tests(QbitTagJob, QW.Act)


class QbitTagService(CH.Base):
    def setUp(self):
        super().setUp()
        self.args = []
        real = self.runner.run

        def run(name, args, log, should_abort=lambda: False):
            self.args.append(args)
            return real(name, args, log, should_abort)
        self.runner.run = run

    def test_registered_off_and_never_run_now(self):
        self.assertEqual(S.DEFAULTS["jobs"]["qbit-tag"], {"enabled": False, "apply": False, "every_hours": 6})
        self.assertNotIn("--apply", S.JOB_ARGS["qbit-tag"])
        for lst in (S.RUN_NOW, S.WEBHOOK_JOBS, S.CATCH_UP_JOBS):
            self.assertNotIn("qbit-tag", lst)
        self.assertIn("qbit-tag", S.TURN_ON_NEVER)
        self.assertIn("qbit-tag", S.CONFIG_HELD_WRITERS)
        self.assertFalse(S.turn_on_ok("qbit-tag"))
        self.assertFalse(self.svc.job_spec("qbit-tag")["enabled"])

    def test_apply_only_with_both_switches(self):
        self.svc.svc["jobs"]["qbit-tag"] = {"enabled": True, "apply": False, "every_hours": 6}
        self.svc.cfg["qbit"] = {"url": "http://qb:8080"}
        self.svc.run_job("qbit-tag")
        self.assertNotIn("--apply", self.args[-1])
        self.svc.svc["jobs"]["qbit-tag"]["apply"] = True
        self.svc.run_job("qbit-tag")                                      # qbit_writes.enabled still off
        self.assertNotIn("--apply", self.args[-1])
        self.svc.cfg["qbit_writes"] = {"enabled": True}
        self.assertIsNone(self.svc.qbit_tag_apply_hold())
        self.svc.run_job("qbit-tag")
        self.assertEqual(self.args[-1][-2:], ["qbit-tag", "--apply"])
        self.svc.config_error = "bad json"
        self.assertIn("paused", self.svc.qbit_tag_apply_hold())

    def test_apply_key_only_for_its_jobs(self):
        S._service_config({"service": {"jobs": {"qbit-tag": {"apply": True}}}})
        with self.assertRaises(ValueError):
            S._service_config({"service": {"jobs": {"fleet": {"apply": True}}}})
        with self.assertRaises(ValueError):
            S._service_config({"service": {"jobs": {"qbit-tag": {"apply": "yes"}}}})


class Page(QW.Page):
    def test_unlimit_confirm(self):
        self.start()
        self.setup_qbit()
        self.assertEqual(self.svc.act_args({"do": "qbit-unlimit-seed", "target": H1})[0],
                         ["act", "--do=qbit-unlimit-seed", f"--target={H1}"])
        with self.assertRaises(ValueError):
            self.svc.act_args({"do": "qbit-unlimit-seed", "target": f"{H1},{H2},{H3}"})    # max_per_confirm 2
        ck = self.set_password()
        self.svc.act_runner = lambda args, t: subprocess.CompletedProcess(args, 0, json.dumps(
            {"ok": True, "preview": {"rows": [dict(T.qbit_summary(lim(H1)), ok=True,
                                                   before={"ratio_limit": 1.0, "seeding_time_limit": -2})]}}
            if "--preview" in args else {"ok": True, "message": "ok"}) + "\n", "")
        page = self.req("POST", "/act", self.html(ck), {"do": "qbit-unlimit-seed", "target": H1,
                                                        "back": "/fix?area=torrents"})[1].decode()
        self.assertIn("no ratio or time limit (now ratio 1, time global)", page)
        self.assertIn("Remove Completed", page)
        self.assertNotIn("name=understood", page)

    def test_button_on_to_fix(self):
        self.start()
        self.svc.cfg["qbit"] = {"url": "http://qb:8080"}
        self.svc.cfg["qbit_writes"] = {"enabled": True}
        rep = {"orphans": [], "qbit_candidates": {"done_seeding": [], "unregistered": [], "skip_files": [],
                                                  "tag_tracker": [], "obsolete": [],
                                                  "seed_limited": [T.qbit_summary(lim(H1))]}}
        os.makedirs(self.svc.state_dir, exist_ok=True)
        with open(os.path.join(self.svc.state_dir, "torrent-audit.json"), "w") as fh:
            json.dump(rep, fh)
        items = {i["id"]: i for i in self.svc.fix_items() if i["area"] == "torrents"}
        self.assertEqual([a["do"] for a in items["torrents:-:seed_limited"]["acts"]], ["qbit-unlimit-seed"])
        # qbit_unlimit_params lifts the inactive limit too, so the row's words must not say it stays.
        fix = items["torrents:-:seed_limited"]["fix"]
        self.assertIn("no ratio, seeding-time or inactive limit", fix)
        self.assertNotIn("inactive limit stays", fix)
        self.assertEqual(T.qbit_unlimit_params(lim(H1))[0]["inactiveSeedingTimeLimit"], "-1")


_no_inherited_tests(Page, QW.Page)


if __name__ == "__main__":
    unittest.main()
