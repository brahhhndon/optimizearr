"""Write paths, pages and deploy: the sweep lock, snooze expiry, fail-closed sweeps, the Prowlarr version gate, quarantine undo"""
import datetime, io, json, os, shutil, sys, tempfile, time, unittest
from contextlib import redirect_stdout
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, ROOT)
sys.path.insert(0, HERE)
import _testenv  # noqa: E402,F401  each test starts clean (tests/_testenv.py)
import arrtool as T  # noqa: E402
import service as S  # noqa: E402
import test_apps_buttons as AF  # noqa: E402
import test_container as C  # noqa: E402


class FakeModel:
    def __init__(self, d):
        self.state_dir = d


class SweepLock(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.m = FakeModel(self.tmp)

    def test_holder(self):
        self.assertIsNone(T.sweep_lock_holder(self.m))
        with open(os.path.join(self.tmp, "sweep.lock"), "w") as fh:
            fh.write(f"{os.getpid()} {T.proc_start(os.getpid()) or ''}".strip())
        self.assertEqual(T.sweep_lock_holder(self.m), str(os.getpid()))
        with open(os.path.join(self.tmp, "sweep.lock"), "w") as fh:
            fh.write("999999999")                                   # gone: stale
        self.assertIsNone(T.sweep_lock_holder(self.m))

    def test_apply_checks_it_before_any_write(self):
        src = _testenv.arrtool_source()
        i = src.index("def cmd_apply")
        body = src[i:src.index("\ndef ", i + 10)]
        self.assertLess(body.index("sweep_lock_holder(model)"), body.index("bdir = backup("))

    def test_probe_takes_the_lock(self):
        src = _testenv.arrtool_source()
        i = src.index("def cmd_sweep(model, args):")
        body = src[i:src.index("\ndef _cmd_sweep", i)]
        self.assertIn('if not (args.apply or getattr(args, "probe", None)):', body)
        self.assertIn("take_sweep_lock(lock", body)


class ManualSnoozeExpires(unittest.TestCase):
    def test_expired_manual_snooze_is_the_sweeps_again(self):
        tmp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, tmp, True)
        m = FakeModel(tmp)
        m.tool_info = lambda: {"data_sha": "x"}
        with open(os.path.join(tmp, "sweep-meta.json"), "w") as fh:
            json.dump({"_data_sha": "x", "a:1:": {"manual": "7", "next": time.time() - 10, "streak": 2},
                       "b:2:": {"manual": "30", "next": time.time() + 9999}}, fh)
        meta = T.load_meta(m)
        self.assertNotIn("manual", meta["a:1:"])
        self.assertEqual((meta["a:1:"]["streak"], meta["a:1:"]["next"]), (0, 0))
        self.assertEqual(meta["b:2:"]["manual"], "30")                 # still running: the owner's date stands


class SweepFailsClosed(unittest.TestCase):
    def test_history_and_queue_errors_are_seen(self):
        src = _testenv.arrtool_source()
        self.assertIn('recent_grabs(clients, sw.get("skip_recent_grab_days", 3), hist_failed)', src)
        self.assertIn("inq = queued_targets(clients, q_failed, queue_stuck_ids(model))", src)


class ProwlarrVersionGate(unittest.TestCase):
    setUp, run_act = AF.ActFix.setUp, AF.ActFix.run_act

    def test_untested_major_writes_nothing(self):
        self.prowlarr.status_version = "4.0.0.1"
        with self.assertRaises(T.Abort) as e:
            self.run_act(do="indexer-priority", target="5")
        self.assertIn("newer than this tool was tested on", str(e.exception))
        self.assertEqual(self.prowlarr.records["/indexer/5"]["priority"], 25)

    def test_prowlarr_3_is_tested(self):
        # Prowlarr 3.x (stable since 3.0): the v1 provider, indexer, indexerstats and command routes and shapes the
        # fix buttons use are the same as 2.x
        self.assertEqual(T.TESTED_MAJOR["prowlarr"], 3)
        for v in ("2.3.0.5236", "3.1.0.5799"):
            self.assertEqual(T.version_gate(None, "prowlarr", v), (None, {}), v)


class QuarantineUndoAgain(C.ServiceBase):
    def test_part_done_undo_keeps_the_rest(self):
        svc = self.service(jobs={})
        jdir = os.path.join(self.tmp, "j")
        os.makedirs(jdir)
        b = f"q-{svc.clock():%Y%m%d%H%M%S}"
        rows = [{"phase": "ok", "quarantine": {"batch": b, "src": f"/m/{x}", "dst": f"/m/.q/{x}"}} for x in "abc"]
        rows.append({"phase": "ok", "quarantine": {"batch": "u1", "undo_of": b, "src": "/m/.q/a", "dst": "/m/a"}})
        with open(os.path.join(jdir, f"actions-{svc.clock():%Y%m%d}.jsonl"), "w") as fh:
            fh.write("\n".join(json.dumps(r) for r in rows))
        got = svc._undo_batches(jdir, "quarantine", 7)
        self.assertEqual([q["dst"] for q in got[b]], ["/m/.q/b", "/m/.q/c"])


class ProblemsSettle(C.ServiceBase):
    def test_turned_off_job_resolves_its_problem(self):
        svc = self.service(jobs={"drift": {"enabled": False}})
        svc.problems["job failed: drift"] = {"since": S.iso(svc.clock()), "reminders": 0, "msg": "x"}
        svc.problems["config unreadable"] = {"since": S.iso(svc.clock()), "reminders": 0, "msg": "x"}
        svc._settle_problems()
        self.assertEqual(svc.problems, {})

    def test_a_raised_event_pushes_but_opens_no_problem(self):
        svc = self.service(jobs={})
        svc.cfg["notify"] = dict(svc.cfg.get("notify") or {}, levels={"drift found": "high"})
        self.assertTrue(svc.alert("drift found", "x"))
        self.assertNotIn("drift found", svc.problems)
        self.assertFalse(svc.alert("drift found", "x"))                 # once a day, like a low one
        self.assertTrue(S.resolvable("verify failed") and S.resolvable("job failed: fleet"))


class PageFixes(unittest.TestCase):
    def test_mismatch_counts_are_the_reports(self):
        mm = {"instances": {"radarr": {"rows": [{"cause": "naming", "title": "x"}] * 3, "counts": {"naming": 900}}}}
        got = S.filter_mismatches(mm, {})[0]["instances"]["radarr"]["counts"]
        self.assertEqual(got, {"naming": 900})
        got = S.filter_mismatches(mm, {"kind": "naming"})[0]["instances"]["radarr"]["counts"]
        self.assertEqual(got, {"naming": 3})                             # a filter counts what it shows

    def test_episode_air_in_local_time(self):
        soon = (datetime.datetime.now(datetime.timezone.utc) + datetime.timedelta(hours=2)).strftime(
            "%Y-%m-%dT%H:%M:%SZ")
        past = (datetime.datetime.now(datetime.timezone.utc) - datetime.timedelta(hours=2)).strftime(
            "%Y-%m-%dT%H:%M:%SZ")
        self.assertEqual(S.episode_state({"air": soon, "monitored": True})[0], "not aired yet")
        self.assertEqual(S.episode_state({"air": past, "monitored": True})[0], "missing")

    def test_wrong_type_service_values_are_value_errors(self):
        for c in ({"service": {"jobs": {"fleet": {"every_hours": None}}}}, {"service": {"port": [8484]}}):
            with self.assertRaises(ValueError):
                S.service_config(c)

    def test_webhook_url_carries_the_url_base(self):
        src = _testenv.service_source()
        self.assertIn("{self._url_base()}{WEBHOOK_PREFIX}{source}/{secret}", src)

    def test_utc_times_are_shown_local(self):
        src = _testenv.service_source()
        for raw in ("{_e(str(r['failing_since'])[:16]", "{_e(str(p.get('date') or '')[:16]"):
            self.assertNotIn(raw, src)


class ReadFixes(unittest.TestCase):
    def test_sonarr_remux_is_bluray_raw(self):
        ctx = T._parse_ctx("Show.S01E01.1080p.BluRay.REMUX.AVC.DTS-HD.MA.5.1-GRP")
        spec = lambda v: {"implementation": "SourceSpecification", "fields": [{"name": "value", "value": v}]}  # noqa
        self.assertEqual([T.spec_matches(spec(v), ctx, "sonarr") for v in (6, 7)], [False, True])
        ctx = T._parse_ctx("Show.S01E01.1080p.BluRay.x264-GRP")
        self.assertEqual([T.spec_matches(spec(v), ctx, "sonarr") for v in (6, 7)], [True, False])

    def test_ssh_discovery_names_missing_keys(self):
        m = mock.Mock()
        m.c = {"connection": {"method": "ssh-discovery"}}
        with self.assertRaises(T.Abort) as e:
            T.discover(m)
        self.assertIn("needs ssh and appdata", str(e.exception))


class CiFixes(unittest.TestCase):
    def test_a_released_version_is_never_moved(self):
        wf = _testenv.read(os.path.join(ROOT, ".github", "workflows", "image.yml"))
        self.assertLess(wf.index('gh release view "v${ver}"'), wf.index("imagetools inspect"))


if __name__ == "__main__":
    unittest.main()
