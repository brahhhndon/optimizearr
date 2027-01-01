"""The sweep, apply, renames and labels: one test per failure mode.
Run from the tool folder:  python3 -m unittest discover -s tests -v"""
import contextlib, copy, html, http.client, io, json, os, re, shutil, subprocess, sys, tempfile, threading, types, unittest
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.dirname(HERE))
import _testenv  # noqa: E402,F401  each test starts clean (tests/_testenv.py)
import arrtool as T  # noqa: E402
import service as S  # noqa: E402
import test_changes as CH  # noqa: E402
import test_integration as I  # noqa: E402
import test_adversarial as RV  # noqa: E402


def model():
    return T.Model(config_path=I.CONFIG, need_overlay=False)


class ReleaseRank(unittest.TestCase):
    """a tier name is matched where the tier formats match it, not anywhere in the title"""

    def test_title_words_are_not_groups(self):
        m = model()
        for t in ("The.Silence.of.the.Lambs.1991.1080p.BluRay.x265-YTS",
                  "Ghost.Rider.2007.1080p.BluRay.x265-MeGusta",
                  "The.Lion.King.2019.1080p.BluRay.x265-RARBG",
                  "Kung.Fu.Panda.2008.1080p.BluRay.x265-ZZNEW"):
            self.assertEqual(T.release_rank(m, t), 1, t)
        qxr = m.d["x265_tiers"]["qxr"]["rank"]
        self.assertEqual(T.release_rank(m, "Film.2020.1080p.BluRay.x265-Silence"), qxr)
        self.assertEqual(T.release_rank(m, "Film.2020.1080p.BluRay.x265-Ghost[TGx]"), qxr)
        self.assertEqual(T.release_rank(m, "Film.2020.1080p.WEB.x265-KIRA"), 1)        # Kira is case-sensitive

    def test_every_group_ranks_in_its_own_tier(self):
        m = model()
        order = ["tigole", "prof", "sev", "sartre", "qxr", "taoe"]
        seen = set()
        for k in order:
            for n in m.d["x265_tiers"][k]["names"]:
                if n.lower() in seen:
                    continue                    # listed in an earlier-checked tier too: that tier wins, by design
                seen.add(n.lower())
                t = f"Some.Film.2020.1080p.BluRay.x265-{n}"
                self.assertEqual(T.release_rank(m, t), m.d["x265_tiers"][k]["rank"], f"{n} ({k})")


class SshGuards(unittest.TestCase):
    def guards(self, reply):
        m = model()
        m.c["connection"] = {"method": "ssh-discovery", "ssh": "root@host"}
        orig = T.ssh_run
        T.ssh_run = lambda model, cmd: reply
        try:
            return {g["guard"]: g["state"] for g in T.host_guards(m, dict(m.c["sweep"]))}
        finally:
            T.ssh_run = orig

    def test_empty_partial_or_failed_reply_waits(self):
        for reply in (None, "", "x 1 2 3 10% /pool\n", "x 1 2 3 10% /pool\nMOVER=0\nmdResyncPos=0\n"):
            self.assertEqual(self.guards(reply), {"cache": "wait", "mover": "wait", "parity": "wait"}, repr(reply))

    def test_each_missing_answer_holds_its_own_guard(self):
        self.assertEqual(self.guards("MOVER=0\nmdResyncPos=0\nGUARDS-END\n")["cache"], "wait")
        self.assertEqual(self.guards("x 1 2 3 10% /pool\nmdResyncPos=0\nGUARDS-END\n")["mover"], "wait")
        self.assertEqual(self.guards("x 1 2 3 10% /pool\nMOVER=0\nGUARDS-END\n")["parity"], "wait")
        self.assertEqual(self.guards("x 1 2 3 10% /pool\nMOVER=0\nmdResyncPos=0\nGUARDS-END\n"),
                         {"cache": "ok", "mover": "ok", "parity": "ok"})
        self.assertEqual(self.guards("x 1 2 3 10% /pool\nMOVER=1\nmdResyncPos=5\nmdResync=1\nGUARDS-END\n"),
                         {"cache": "ok", "mover": "wait", "parity": "wait"})

    def test_a_disabled_array_disk_waits(self):
        """N4-4. The lines are a real server's (Unraid 6.9, one parity disk): its empty second parity slot reads
        DISK_NP_DSBL and mdNumDisabled counts it, on a healthy array"""
        healthy = ("mdState=STARTED\nmdNumDisks=5\nmdNumDisabled=1\nmdNumInvalid=1\nmdResyncPos=0\nmdResync=0\n"
                   + "".join(f"rdevStatus.{i}={s}\n" for i, s in {0: "DISK_OK", 1: "DISK_OK", 5: "DISK_OK",
                                                                 6: "DISK_NP", 29: "DISK_NP_DSBL"}.items()))
        self.assertEqual(T.array_reading(healthy), {"state": "ok", "detail": "idle"})
        self.assertEqual(T.disabled_disks(healthy.replace("rdevStatus.0=DISK_OK", "rdevStatus.0=DISK_NP_DSBL")), [])
        for st in ("DISK_DSBL", "DISK_NP_DSBL", "DISK_DSBL_NEW"):
            g = T.array_reading(healthy.replace("rdevStatus.5=DISK_OK", "rdevStatus.5=" + st))
            self.assertEqual((g["state"], g["disabled"]), ("wait", True), st)
            self.assertIn("array disk 5 is disabled", g["detail"])
        both = healthy.replace("rdevStatus.0=DISK_OK", "rdevStatus.0=DISK_DSBL").replace("29=DISK_NP_DSBL", "29=DISK_DSBL")
        self.assertIn("array parity disk and parity disk 2 are disabled", T.array_reading(both)["detail"])
        dsbl = healthy.replace("rdevStatus.5=DISK_OK", "rdevStatus.5=DISK_DSBL")
        # a rebuild is named as before; the page files the reading under parity, never free disk space
        self.assertNotIn("disabled", T.array_reading(dsbl.replace("mdResync=0", "mdResync=9").replace(
            "mdResyncPos=0", "mdResyncPos=5")))
        self.assertEqual(S.guard_of(T.array_reading(dsbl)["detail"]), "parity")
        self.assertEqual(S.guard_of(T.array_reading(both)["detail"]), "parity")
        # both ways of reading the server; the owner's skip lets it go on; the disk-walking jobs don't wait for it
        self.assertEqual(self.guards("x 1 2 3 10% /pool\nMOVER=0\n" + dsbl + "GUARDS-END\n")["parity"], "wait")
        with tempfile.TemporaryDirectory() as d:
            with open(os.path.join(d, "mdstat"), "w") as fh:
                fh.write(dsbl)
            m = model()
            m.c["connection"] = {"method": "local", "mdstat": fh.name}
            by = {g["guard"]: g for g in T.host_guards(m, {})}
            self.assertEqual(by["parity"]["state"], "wait")
            self.assertEqual(T.storage_parity_running(m), "")
            by = {g["guard"]: g for g in T.host_guards(m, {"skip_guards": ["parity"]})}
            self.assertEqual(by["parity"]["state"], "n/a")

    def test_the_ssh_command_asks_for_the_disks(self):
        seen = []
        m = model()
        m.c["connection"] = {"method": "ssh-discovery", "ssh": "root@host"}
        with mock.patch.object(T, "ssh_run", lambda model, cmd: seen.append(cmd)):
            T.host_guards(m, {})
        rx = re.search(r"grep -E '([^']+)'", seen[0]).group(1)
        self.assertTrue(all(re.search(rx, x) for x in ("mdResyncPos=0", "mdResync=0", "rdevStatus.5=DISK_DSBL")))

    def test_ssh_failure_is_none(self):
        m = model()
        m.c["connection"] = {"method": "ssh-discovery", "ssh": "root@host"}
        orig = T.subprocess.run
        T.subprocess.run = lambda *a, **k: subprocess.CompletedProcess(a, 255, "", "no route")
        try:
            self.assertIsNone(T.ssh_run(m, "true"))
        finally:
            T.subprocess.run = orig


class SweepLock(RV.Base):
    """verify, restore and apply lock the sweep; only a passing verify unlocks it"""

    def applied(self):
        path, _, _ = self.plan()
        rc, out = self.run_cmd(T.cmd_apply, planfile=path)
        self.assertEqual(rc, 0, out)
        rc, out = self.run_cmd(T.cmd_verify)
        self.assertEqual(rc, 0, out)
        self.assertTrue(os.path.exists(self.verified))

    @property
    def verified(self):
        return os.path.join(self.model.state_dir, "verified.json")

    def test_failed_verify_drops_the_old_pass(self):
        self.applied()
        self.radarr.cfs = [c for c in self.radarr.cfs if c["name"] != "x265 Prof"]       # drift: verify now fails
        rc, out = self.run_cmd(T.cmd_verify)
        self.assertEqual(rc, 1, out)
        self.assertFalse(os.path.exists(self.verified))

    def test_restore_apply_needs_understood(self):
        self.applied()
        bdir = _testenv.quiet(T.backup, self.model, {"radarr": self.clients["radarr"]}, "test")
        with self.assertRaises(T.Abort) as e:
            self.run_cmd(T.cmd_restore, dir=bdir, apply=True)
        self.assertIn("--understood", str(e.exception))
        self.assertFalse([d for d in os.listdir(self.model.state_dir) if d.startswith("pre-restore-")])

    def test_the_bluray_bonus_goes_from_one_format_to_two_and_back(self):
        """1.2.5: "x265 Bluray source" keeps its name and its id, one format is added, no release has both. Undo gives the
        old one all its names back, and what it leaves of the new one scores nothing"""
        def names():
            return {c["name"]: c for c in self.radarr.cfs}

        def score(t):
            cfs = T.prepare_cfs(self.radarr.cfs)
            prof = next(p for p in self.radarr.profiles if any(i["score"] for i in p["formatItems"]))
            sc = {i["name"]: i["score"] for i in prof["formatItems"]}
            got = T.evaluate(cfs, t, "radarr")
            return sum(sc.get(n, 0) for n in got), got & set(T.X265_BLURAY_CFS)
        first, second, _trusted = T.X265_BLURAY_CFS
        rel = [f"Copper.Lantern.2021.1080p.BluRay.x265-{g}" for g in ("SEV", "HONE", "TAoE")]
        with mock.patch.object(T.Builder, "split_risky", lambda self, n: (list(n), [])):          # one format, as before
            self.radarr.cfs = [c for c in self.radarr.cfs if c["name"] != second]
            for p in self.radarr.profiles:
                p["formatItems"] = [i for i in p["formatItems"] if i["name"] != second]
            self.applied()
            old, was = names()[first], [score(r) for r in rel]
            self.assertNotIn(second, names())
            self.assertEqual([w[1] for w in was], [{first}] * 3)
        bdir = _testenv.quiet(T.backup, self.model, {"radarr": self.clients["radarr"]}, "test")
        old = json.loads(json.dumps(old))
        self.applied()
        self.assertEqual(names()[first]["id"], old["id"])
        self.assertEqual([c["name"] for c in self.radarr.cfs].count(first), 1)
        now = [score(r) for r in rel]
        self.assertEqual([s for s, _ in now], [s for s, _ in was])
        self.assertEqual([f for _, f in now], [{second}, {second}, {first}])
        rc, out = self.run_cmd(T.cmd_restore, dir=bdir, apply=True, understood=True)
        self.assertEqual(rc, 0, out)
        self.assertEqual([score(r)[0] for r in rel], [s for s, _ in was])
        self.assertEqual([s["name"] for s in names()[first]["specifications"]], [s["name"] for s in old["specifications"]])
        # and an older version's own Apply over the two: the one it doesn't know keeps no score, so nothing counts twice
        self.applied()
        with mock.patch.object(T.Builder, "split_risky", lambda self, n: (list(n), [])):
            self.applied()
        self.assertEqual([score(r)[0] for r in rel], [s for s, _ in was])

    def test_restore_locks_the_sweep(self):
        self.applied()
        bdir = _testenv.quiet(T.backup, self.model, {"radarr": self.clients["radarr"]}, "test")
        rc, out = self.run_cmd(T.cmd_restore, dir=bdir, apply=True, understood=True)
        self.assertEqual(rc, 0, out)
        self.assertFalse(os.path.exists(self.verified))

    def test_restore_brings_back_a_deleted_profile_and_its_titles(self):
        bdir = _testenv.quiet(T.backup, self.model, {"radarr": self.clients["radarr"]}, "test")
        gone = self.radarr.profiles[-1]
        users = sorted(m["id"] for m in self.radarr.items if m["qualityProfileId"] == gone["id"])
        self.assertTrue(users)
        self.radarr.profiles.remove(gone)
        for m in self.radarr.items:
            if m["qualityProfileId"] == gone["id"]:
                m["qualityProfileId"] = self.radarr.profiles[0]["id"]
        rc, out = self.run_cmd(T.cmd_restore, dir=bdir, apply=True, understood=True)
        self.assertEqual(rc, 0, out)
        back = next(p for p in self.radarr.profiles if p["name"] == gone["name"])
        self.assertEqual(sorted(m["id"] for m in self.radarr.items if m["qualityProfileId"] == back["id"]), users)

    def test_restore_says_which_titles_the_arr_refused(self):
        bdir = _testenv.quiet(T.backup, self.model, {"radarr": self.clients["radarr"]}, "test")
        put = self.radarr.put
        moved = next(m for m in self.radarr.items if m["title"] == "Barbershop")
        moved["qualityProfileId"] = next(p["id"] for p in self.radarr.profiles if p["id"] != moved["qualityProfileId"])

        def busy(path, body):
            if path == "/movie/editor":
                raise RuntimeError(f"PUT /movie/editor: HTTP {code}")
            return put(path, body)
        code = 400
        self.radarr.put = busy
        rc, out = self.run_cmd(T.cmd_restore, dir=bdir, apply=True, understood=True)
        self.assertEqual(rc, 1, out)
        # 1.1.10: only the title that is elsewhere, not the others of the refused batch, which never moved
        self.assertIn("restored, except the profile of 1 title(s)", out)
        for m in self.radarr.items:
            self.assertEqual(m["title"] in out.split("not back in the profile they had then")[1], m is moved, m["title"])
        self.assertIn("Barbershop", out.split("not back in the profile they had then")[1])
        code = 504                                             # it may have been done: never "not back"
        rc, out = self.run_cmd(T.cmd_restore, dir=bdir, apply=True, understood=True)
        self.assertEqual(rc, 1, out)
        self.assertIn("Barbershop", out.split("may or may not be back in the profile they had then")[1])
        self.assertIn("restored, the profile of 1 title(s) is not certain: run the restore again", out)
        self.assertNotIn("not back in the profile", out)

    def test_status_knows_a_restore_that_left_some_titles(self):
        """the real output of a restore whose title batch was refused (400) or unclear (504), as the service reads it"""
        bdir = _testenv.quiet(T.backup, self.model, {"radarr": self.clients["radarr"]}, "test")
        put = self.radarr.put
        moved = self.radarr.items[0]                           # 1.1.10: a title that is elsewhere, or nothing is left to do
        moved["qualityProfileId"] = next(p["id"] for p in self.radarr.profiles if p["id"] != moved["qualityProfileId"])
        for code in (400, 504):
            def busy(path, body):
                if path == "/movie/editor":
                    raise RuntimeError(f"PUT /movie/editor: HTTP {code}")
                return put(path, body)
            self.radarr.put = busy
            rc, out = self.run_cmd(T.cmd_restore, dir=bdir, apply=True, understood=True)
            sv = types.SimpleNamespace(
                page_write={"kind": "restore", "rc": rc, "at": "2026-12-12T12:00:00", "meta": {"instance": "radarr"},
                            "summary": S.summary_of(out.splitlines())},
                apply_result={"at": "2026-12-12T10:00:00", "rc": 0}, jobs={})
            self.assertEqual((S.Service.restored_after_apply(sv) or {}).get("instance"), "radarr", (code, out))
            sv.page_write["summary"] = "radarr: RESTORE STOPPED: x"
            self.assertIsNone(S.Service.restored_after_apply(sv))

    def test_restore_stops_on_an_error(self):
        bdir = _testenv.quiet(T.backup, self.model, {"radarr": self.clients["radarr"]}, "test")

        def boom(path, body):
            raise RuntimeError(f"PUT {path}: HTTP 500")
        self.radarr.put = boom
        rc, out = self.run_cmd(T.cmd_restore, dir=bdir, apply=True, understood=True)
        self.assertEqual(rc, 1, out)
        self.assertIn("RESTORE STOPPED", out)

    def test_unreachable_library_fails_verify_and_drift(self):
        self.applied()
        conn = T.connect

        def partial(model, only=None, **kw):
            out = conn(model, only, **kw)
            out.pop("sonarr", None)
            model.unreachable = ["sonarr"]
            return out
        T.connect = partial
        rc, out = self.run_cmd(T.cmd_verify)
        self.assertEqual(rc, 1, out)
        self.assertIn("sonarr: configured but not reachable", out)
        self.assertFalse(os.path.exists(self.verified))
        rc, out = self.run_cmd(T.cmd_drift)
        self.assertEqual(rc, 1, out)

    def test_sweep_stop_file_and_abort(self):
        self.applied()
        self.sonarr.naming = dict({"id": 1}, **T.naming_target(self.model, "sonarr", {}))
        self.radarr.files.append({"id": 14, "movieId": 3, "size": 0.9e9, "releaseGroup": "NTb",
                                  "mediaInfo": I.mi("x264", "AAC")})
        stop = os.path.join(self.model.state_dir, "sweep.stop")
        open(stop, "w").close()
        rc, out = self.run_cmd(T.cmd_sweep, apply=True, batch=None, pause=None, max_batches=1)
        self.assertIn("stop file found", out)
        self.assertFalse(os.path.exists(stop))
        self.assertFalse(os.path.exists(os.path.join(self.model.state_dir, "sweep.lock")))
        # a refused write stops the sweep, not logged as one failed search with the sweep going on
        self.radarr.post = lambda path, body: T.die("BLOCKED: POST /command")
        with self.assertRaises(T.Abort):
            self.run_cmd(T.cmd_sweep, apply=True, batch=None, pause=None, max_batches=1)
        self.assertFalse(os.path.exists(os.path.join(self.model.state_dir, "sweep.lock")))


class SweepHelpers(unittest.TestCase):
    def test_lock_of_a_dead_or_reused_pid_is_stale(self):
        self.assertFalse(T.lock_alive(["999999999"]))
        self.assertFalse(T.lock_alive(["x"]))
        orig = T.proc_start
        T.proc_start = lambda pid: "200"
        try:
            self.assertFalse(T.lock_alive([str(os.getpid()), "100"]))      # same pid, another process
            self.assertTrue(T.lock_alive([str(os.getpid()), "200"]))
            self.assertTrue(T.lock_alive([str(os.getpid()), ""]))          # no start recorded: can't prove reuse
            self.assertTrue(T.lock_alive([str(os.getpid()), "None"]))
            T.proc_start = lambda pid: None
            self.assertTrue(T.lock_alive([str(os.getpid()), "100"]))       # no /proc now: can't prove reuse
        finally:
            T.proc_start = orig
        # a process of another user: kill(pid, 0) says EPERM, but it is alive
        with mock.patch.object(T.os, "kill", side_effect=PermissionError(1, "Operation not permitted")):
            self.assertTrue(T.lock_alive(["1"]))
        with mock.patch.object(T.os, "kill", side_effect=ProcessLookupError(3, "No such process")):
            self.assertFalse(T.lock_alive(["1"]))

    def test_nap_wakes_on_stop_file(self):
        naps = []
        orig = T.time.sleep
        T.time.sleep = naps.append
        try:
            T.nap(900, "/nonexistent/stop")
            self.assertEqual(sum(naps), 900)
            naps.clear()
            T.nap(900, __file__)                    # the stop file exists: no sleep at all
            self.assertEqual(naps, [])
        finally:
            T.time.sleep = orig

    def test_atomic_json(self):
        import tempfile
        d = tempfile.mkdtemp()
        self.addCleanup(__import__("shutil").rmtree, d, True)
        p = os.path.join(d, "s.json")
        T.write_json_atomic(p, {"a": 1})
        with open(p) as fh:
            self.assertEqual(json.load(fh), {"a": 1})
        self.assertEqual(os.listdir(d), ["s.json"])


class ApplyChecks(RV.Base):
    def test_apply_refuses_a_plan_made_from_another_config(self):
        path, _, _ = self.plan()
        self.model.c["decisions"]["size_floor_exact"]["enabled"] = True
        with self.assertRaisesRegex(T.Abort, "made with a different config\\. Run plan again"):
            self.run_cmd(T.cmd_apply, planfile=path)
        self.assertEqual(self.radarr.writes + self.sonarr.writes, [])

    def test_apply_refuses_hand_edited_ops(self):
        path, plan, _ = self.plan()
        ops = plan["instances"]["radarr"]["ops"]
        ops["cf_delete"].append({"id": self.radarr.cfs[0]["id"], "name": self.radarr.cfs[0]["name"], "why": "x"})
        I.wjson(path, plan)
        with self.assertRaisesRegex(T.Abort, "not what plan makes now"):
            self.run_cmd(T.cmd_apply, planfile=path)
        self.assertEqual(self.radarr.writes + self.sonarr.writes, [])

    def test_apply_takes_the_plan_whose_audit_note_plan_added(self):
        # plan says how many x264 files lose their rank (from the last audit); apply works its changes out without it
        self.model.c["decisions"]["require_x264_text"] = {"enabled": True}
        T.write_snapshot(self.model, "snapshot-files.json.gz", {"radarr": {"files": [
            {"codec": "x264", "name": "Movie (2020) [Bluray-1080p]-GRP.mkv"}]}})
        self.assertEqual(T.x264_text_losses(self.model), {"radarr": 1})
        path, plan, _ = self.plan()
        ops = plan["instances"]["radarr"]["ops"]
        self.assertTrue(any("Require x264 in the name is on: 1 " in n for n in ops["notes"]), ops["notes"])
        rc, out = self.run_cmd(T.cmd_apply, planfile=path)
        self.assertEqual(rc, 0, out)
        self.assertTrue(self.radarr.writes)

    def test_profile_scored_only_on_deleted_formats_is_updated(self):
        cid = self.radarr.nid()
        self.radarr.cfs.append({"id": cid, "name": "Not preferred group", "includeCustomFormatWhenRenaming": False,
                                "specifications": [T.spec("x", "ReleaseTitleSpecification", "zzz")]})
        old = copy.deepcopy(self.radarr.profiles[0])
        old.update(id=99, name="Old")
        for fi in old["formatItems"]:
            fi["score"] = 0
        for p in self.radarr.profiles:
            p["formatItems"].append({"format": cid, "name": "Not preferred group", "score": 0})
        old["formatItems"].append({"format": cid, "name": "Not preferred group", "score": 50})
        self.radarr.profiles.append(old)
        path, plan, _ = self.plan()
        self.assertIn("Old", [p["name"] for p in plan["instances"]["radarr"]["ops"]["profile_update"]])
        rc, out = self.run_cmd(T.cmd_apply, planfile=path, confirm_deletes=True)
        self.assertEqual(rc, 0, out)
        old = next(p for p in self.radarr.profiles if p["name"] == "Old")
        self.assertTrue(any(fi["score"] for fi in old["formatItems"]), "the plan's profile update was skipped")

    def test_apply_stops_at_the_first_library_whose_check_fails(self):
        path, _, _ = self.plan()
        put = self.radarr.put

        def drops(p, body):                # answers OK and saves nothing: the read-back finds it
            return [] if p == "/qualitydefinition/update" else put(p, body)
        self.radarr.put = drops
        with mock.patch.object(T, "_settle_sleep", lambda s: None):
            rc, out = self.run_cmd(T.cmd_apply, planfile=path)
        self.assertEqual(rc, 1, out)
        self.assertIn("POST-APPLY CHECKS FAILED:", out)
        self.assertEqual(self.sonarr.writes, [])                       # the next library: not one write
        self.assertIn(f"{T.APPLY_STOPPED_AT} done: none; failed its check: radarr; not touched: sonarr", out)
        self.assertEqual(S.apply_where(out.splitlines()),
                         {"done": [], "how": "failed its check", "at": "radarr", "left": ["sonarr"]})
        self.assertTrue(S.summary_of(out.splitlines()).startswith("POST-APPLY CHECKS FAILED: - radarr"))

    def test_the_log_names_a_library_on_disk_before_its_first_write(self):
        """1.2.3: after a power cut a library that was begun never reads as not touched"""
        path, _, _ = self.plan()
        synced, before, sync = [], {}, os.fsync

        def fsync(fd):
            sync(fd)
            bdir = next((d for d in os.listdir(self.model.state_dir) if d.startswith("pre-apply-")), None)
            log = os.path.join(self.model.state_dir, bdir, "apply.log") if bdir else ""
            if os.path.exists(log) and os.path.samestat(os.fstat(fd), os.stat(log)):
                with open(log) as fh:
                    synced[:] = [ln.split()[2] for ln in fh if ln.startswith("--- applying ")]
        for n, m in (("radarr", self.radarr), ("sonarr", self.sonarr)):
            for verb in ("put", "post", "delete"):
                def call(*a, _f=getattr(m, verb), _n=n, **k):
                    before.setdefault(_n, list(synced))
                    return _f(*a, **k)
                setattr(m, verb, call)
        with mock.patch.object(os, "fsync", fsync):
            rc, out = self.run_cmd(T.cmd_apply, planfile=path)
        self.assertEqual(rc, 0, out)
        self.assertEqual(before, {"radarr": ["radarr"], "sonarr": ["radarr", "sonarr"]})

    def test_a_folder_that_cannot_sync_never_stops_the_apply(self):
        path, _, _ = self.plan()
        sync = os.fsync

        def no(fd):
            bdir = next((d for d in os.listdir(self.model.state_dir) if d.startswith("pre-apply-")), None)
            log = os.path.join(self.model.state_dir, bdir, "apply.log") if bdir else ""
            if os.path.exists(log) and os.path.samestat(os.fstat(fd), os.stat(log)):
                raise OSError(22, "Invalid argument")
            sync(fd)
        with mock.patch.object(os, "fsync", no):
            rc, out = self.run_cmd(T.cmd_apply, planfile=path)
        self.assertEqual(rc, 0, out)

    def test_apply_that_an_app_ends_says_which_libraries_it_did(self):
        path, _, _ = self.plan()

        def dies(p, body):
            raise RuntimeError(f"PUT {p}: HTTP 500 Internal Server Error")
        self.sonarr.put = dies
        rc, out = self.run_cmd(T.cmd_apply, planfile=path)
        self.assertEqual(rc, 1, out)
        w = S.apply_where(out.splitlines())
        self.assertEqual(w, {"done": ["radarr"], "how": "part way", "at": "sonarr", "left": []})
        self.assertIn("HTTP 500", S.summary_of(out.splitlines()))      # the page's line: the error, not the way back
        self.assertEqual(S.apply_where_words({"where": w}), "It stopped at sonarr (part way). Done and checked: radarr. "
                         "No other library was left to do.")

    def read_back_dies(self, err):
        """an Apply whose writes to the first library all land, then nothing answers -> run_cmd's answer"""
        path, _, _ = self.plan()
        exe = T.execute

        def down(p, *a, **k):
            raise err

        def wrote(*a, **k):
            exe(*a, **k)
            if k.get("owners"):                   # not apply's own try-out in memory, before any write
                self.radarr.get = down
        try:
            with mock.patch.object(T, "execute", wrote):
                return self.run_cmd(T.cmd_apply, planfile=path)
        finally:
            self.assertTrue(self.radarr.writes)
            self.assertEqual(self.sonarr.writes, [])
            bdir = next(d for d in os.listdir(self.model.state_dir) if d.startswith("pre-apply-"))
            with open(os.path.join(self.model.state_dir, bdir, "apply.log")) as fh:
                w = S.apply_where(fh.read().splitlines())
            self.assertEqual(w, {"done": [], "how": "sent, not checked", "at": "radarr", "left": ["sonarr"]})
            self.assertIn("couldn't be read back", S.apply_where_words({"where": w}))

    def test_a_read_back_with_no_answer_ends_the_apply_at_that_library(self):
        rc, out = self.read_back_dies(RuntimeError("GET /customformat: HTTP 503"))
        self.assertEqual(rc, 1, out)
        self.assertIn("POST-APPLY CHECKS FAILED:", out)
        self.assertIn("HTTP 503", S.summary_of(out.splitlines()))

    def test_a_stop_during_the_read_back_says_the_same(self):
        with self.assertRaises(T.Terminated):
            self.read_back_dies(T.Terminated("SIGTERM"))

    def test_the_plan_names_the_groups_a_format_gains_and_loses(self):
        path, plan, _ = self.plan()
        ups = plan["instances"]["radarr"]["ops"]["cf_update"]
        t2 = next(u for u in ups if u["old_name"].startswith("x264 Tier 2"))
        self.assertTrue(any(x.startswith("adds group") and "KNiVES" in x for x in t2["diff"]), t2["diff"])
        rows = json.dumps(S.plan_rows(plan["instances"]["radarr"]["ops"]))
        self.assertIn("update its conditions: ", rows)
        self.assertIn("KNiVES", rows)
        for change in (lambda: t2.update(diff=["adds group nobody"]), lambda: t2.pop("diff")):   # edited, or an old plan's
            change()
            I.wjson(path, plan)
            with self.assertRaisesRegex(T.Abort, "not what plan makes now"):
                self.run_cmd(T.cmd_apply, planfile=path)
        self.assertEqual(self.radarr.writes + self.sonarr.writes, [])

    def test_a_format_change_is_read_as_groups(self):
        def cf(rx, name="x", neg=False):
            return {"name": "F", "specifications": [dict(T.spec(name, "ReleaseGroupSpecification", rx), negate=neg)]}
        self.assertEqual(T.cf_change_lines(cf("^(AAA|BBB)$"), cf("^(AAA|CCC)$")),
                         ["adds group CCC", "removes group BBB"])
        self.assertEqual(T.cf_change_lines(cf("^(AAA|BBB)$"), cf("^(BBB|AAA)$")),
                         ["lists the same groups in another order"])
        self.assertTrue(T.cf_change_lines(cf("a.*b"), cf("a.+b"))[0].startswith("changes condition"))

    def test_the_end_anchored_names_read_as_groups_in_both_forms(self):
        """1.2.5 writes them another way (a UTR re-post names its encoder too); a library has the old way until Apply"""
        old = r"(?:\bAAA\b|(?<=[\s.\-_\[(])(?:BBB|(?-i:Kira)|CCC)[\])\s]*(?:x)?$)"
        b = T.Builder(self.model, "radarr")
        new = b.names_regex(["Tigole", "SEV", "Kira", "Sartre", "Ghost"])
        self.assertIn(T.UTR_FORM, new)
        for rx, want in ((old, {"AAA", "BBB", "Kira", "CCC"}), (new, {"Tigole", "SEV", "Kira", "Sartre", "Ghost"})):
            self.assertEqual(T.cf_group_names(T.spec("Group", "ReleaseTitleSpecification", rx)), want)
        # every condition of the three Bluray formats that lists names is read so, whatever it is called
        for cfname in T.X265_BLURAY_CFS:
            for sp in b.build()["cfs"][cfname]["specifications"]:
                if sp["name"].startswith(("Group", "Not an x265-tier name", "Not a name of")):
                    self.assertGreater(len(T.cf_group_names(sp) or ()), 20, (cfname, sp["name"]))

    def test_from_any_group_to_a_list_is_said_as_that(self):
        """1.2.5: the x264 season packs went from any group to listed groups only, and the plan said "adds groups" """
        def rg(name, rx, neg=False, req=True):
            return dict(T.spec(name, "ReleaseGroupSpecification", rx, required=req), negate=neg)

        def lines(old, new):
            return T.cf_change_lines({"specifications": old}, {"specifications": new})
        named, x264 = rg("Named group", "."), T.spec("x264", "ReleaseTitleSpecification", "x264", required=True)
        left = [named, rg("Not left out", "^(OLD|CCC)$", True)]
        self.assertEqual(lines([x264] + left, [x264, rg("Group", "^(AAA|BBB)$")]),
                         ["now only for these groups: AAA, BBB (before: any group not left out)"])
        self.assertEqual(lines([x264], [x264, rg("Group", "^(AAA)$")]),
                         ["now only for this group: AAA (before: any group not left out)"])
        # a group it left out and now lists gets in: that part widens, so it stays; so does another condition
        self.assertEqual(lines(left, [x264, rg("Group", "^(AAA|CCC)$")]),
                         ["now only for these groups: AAA, CCC (before: any group not left out)",
                          "removes group CCC from the ones it leaves out", "adds condition 'x264'"])
        # back to any group
        self.assertEqual(lines([rg("Group", "^(AAA|BBB)$")], left),
                         ["no longer only for these groups: AAA, BBB (now: any group not left out)"])
        self.assertEqual(lines([rg("Group", "^(AAA|CCC)$")], left),
                         ["no longer only for these groups: AAA, CCC (now: any group not left out)",
                          "adds group CCC to the ones it leaves out"])
        many = lines([named], [rg("Group", "^(" + "|".join(f"G{i:02d}" for i in range(50)) + ")$")])
        self.assertIn("G39 and 10 more (before", many[0])
        # a list that grows or shrinks, a list that isn't required, a pattern that can't be read: today's words
        self.assertEqual(lines([rg("Group", "^(AAA|BBB)$")], [rg("Group", "^(AAA|CCC)$")]), ["adds group CCC", "removes group BBB"])
        self.assertEqual(lines([named], [named, rg("Group", "^(AAA)$", req=False)]), ["adds group AAA"])
        self.assertEqual(lines([rg("Group", "a.*b")], [rg("Group", "^(AAA)$")])[0], "adds group AAA")

    def test_protected_library_write_is_refused_by_the_harness(self):
        cli, _, _ = T.connect(self.model)["radarr-archive"]
        with self.assertRaisesRegex(T.Abort, "BLOCKED"):
            cli.put("/qualityprofile/1", {})
        self.assertEqual(self.disney.writes, [])


class RestoreSaysWhatItDoes(RV.Base):
    """Restore's dry run names each value that goes back, and a restore reads back before it says restored"""

    def setUp(self):
        super().setUp()
        p = mock.patch.object(T, "_settle_sleep", lambda s: None)
        p.start()
        self.addCleanup(p.stop)
        self.dp = {"id": 1, "order": 1, "enableUsenet": True, "enableTorrent": True, "preferredProtocol": "usenet",
                   "usenetDelay": 0, "torrentDelay": 60, "tags": []}
        self.radarr.delayprofile = [dict(self.dp)]
        self.radarr.naming["renameMovies"] = True
        self.bdir = _testenv.quiet(T.backup, self.model, {"radarr": self.clients["radarr"]}, "test")
        p = self.radarr.profiles[0]
        self.was = (p["formatItems"][0]["name"], p["formatItems"][0]["score"], p["minFormatScore"])
        p["formatItems"][0]["score"], p["minFormatScore"] = 1234, 77
        self.radarr.naming["renameMovies"] = False
        self.radarr.delayprofile[0]["torrentDelay"] = 5
        self.gone = self.radarr.cfs.pop()["name"]
        self.radarr.cfs[0]["specifications"] = [T.spec("x", "ReleaseTitleSpecification", "zzz")]

    def restore(self, **kw):
        return self.run_cmd(T.cmd_restore, dir=self.bdir, **dict({"apply": False, "understood": False}, **kw))

    def test_the_dry_run_lists_every_value_now_to_backup(self):
        rc, out = self.restore()
        self.assertEqual((rc, self.radarr.writes), (0, []), out)
        vals = S.restore_values(out)
        self.assertIsNotNone(vals, out)
        name = self.radarr.profiles[0]["name"]
        for want in (f"quality profile '{name}': score of '{self.was[0]}': 1234 -> {self.was[1]}",
                     f"quality profile '{name}': Minimum custom format score: 77 -> {self.was[2]}",
                     f"custom format '{self.gone}': made again",
                     "delay profile 'the default': Torrent delay: 5 -> 60"):
            self.assertIn(want, vals)
        self.assertTrue(any(v.startswith("naming: Rename movies: ") for v in vals), vals)
        self.assertTrue(any(v.startswith(f"custom format '{self.radarr.cfs[0]['name']}': now only for this group: ") for v in vals), vals)
        h = S.restore_dry_run_html(out, "radarr")
        self.assertIn(f"put {len(vals)} values in radarr back", h)
        self.assertIn("1234 → ", h)

    def test_a_shipped_list_reads_as_names(self):
        """1.2.5: the shipped lists spell some groups as patterns, which only the group aliases turn back into names:
        the season packs from listed groups only back to any group, as a backup from before 1.2.5 has them"""
        pack = next(b for n, b in T.Builder(self.model, "sonarr").build()["cfs"].items() if n == "x264 Bluray season pack")
        cf = self.radarr.cfs[0]
        cf["specifications"] = [T.spec("Named group", "ReleaseGroupSpecification", ".", required=True)]
        self.bdir = _testenv.quiet(T.backup, self.model, {"radarr": self.clients["radarr"]}, "any-group")
        cf["specifications"] = copy.deepcopy(pack["specifications"])
        out = self.restore()[1]
        line = next(v for v in S.restore_values(out) if v.startswith(f"custom format '{cf['name']}'"))
        self.assertRegex(line, r"': no longer only for these groups: .+ and \d+ more \(now: any group not left out\)")
        self.assertNotIn("Listed x264 group", line)
        with mock.patch.object(self.radarr, "put", lambda p, b: {}):          # nothing is saved: the list after a restore
            rc, out = self.restore(apply=True, understood=True)
        self.assertEqual(rc, 1, out)
        self.assertIn("no longer only for these groups: ", out.partition(T.RESTORE_LEFT_HEAD)[2])

    def test_nothing_to_do_says_so(self):
        self.restore(apply=True, understood=True)
        rc, out = self.restore()
        self.assertEqual((rc, S.restore_values(out)), (0, []), out)

    def test_a_restore_reads_back_and_says_restored_and_checked(self):
        rc, out = self.restore(apply=True, understood=True)
        self.assertEqual(rc, 0, out)
        self.assertIn("radarr: restored and checked", out)

    def test_an_app_that_drops_a_save_is_said_and_exits_1(self):
        put = self.radarr.put
        self.radarr.put = lambda p, b: {} if p.startswith("/config/naming") else put(p, b)
        rc, out = self.restore(apply=True, understood=True)
        self.assertEqual(rc, 1, out)
        self.assertIn(T.RESTORE_LEFT_HEAD, out)
        self.assertIn("naming: Rename movies: ", out)
        self.assertIn("radarr: restored, but 1 thing is not as in the backup", out)

    def test_a_read_back_that_fails_is_not_restored_and_checked(self):
        for err in (RuntimeError("GET /tag: HTTP 503"), T.Abort("a login page"), IndexError("x")):
            with mock.patch.object(T, "restore_left", side_effect=err):
                rc, out = self.restore(apply=True, understood=True)
            self.assertEqual(rc, 1, out)
            self.assertIn("couldn't be read back to check", out)
            self.assertNotIn("restored and checked", out)

    def test_what_a_restore_leaves_alone_is_no_failure(self):
        extra = dict(copy.deepcopy(self.radarr.profiles[0]), id=77, name="Made since")
        self.radarr.profiles.append(extra)
        self.radarr.delayprofile.append(dict(self.dp, id=9, order=2, tags=[1]))
        slow, get = [2], self.radarr.get

        def late(p, *a, **k):                 # the app answers the sizes it had, twice, after the write
            r = get(p, *a, **k)
            if p == "/qualitydefinition" and slow[0] and any("/qualitydefinition" in w[1] for w in self.radarr.writes):
                slow[0] -= 1
                r = [dict(x, minSize=99) for x in r]
            return r
        self.radarr.get = late
        rc, out = self.restore(apply=True, understood=True)
        self.assertEqual(rc, 0, out)
        self.assertEqual(slow, [0])
        rc, out = self.restore()
        self.assertIn("left in place, made since the backup: quality profile 'Made since'", out)
        self.assertIn("1 delay profile", out)

    def journal(self, folder, *rows):
        """an Apply's own journal in a backup folder beside this one, written as Apply writes it"""
        d = os.path.join(os.path.dirname(self.bdir), folder)
        j = T.SummaryJournal(os.path.join(d, "journal.jsonl"))
        for inst, path, body, phase in rows:
            j.write(inst, "PUT", path, body, phase="attempt")
            j.write(inst, "PUT", path, None, phase=phase)
        return d

    def test_titles_an_apply_unmonitored_are_said_to_stay_so(self):
        """1.2.3 (F4-1): a backup holds no monitored state, so the restore names what it leaves"""
        off = lambda ids: {"movieIds": ids, "monitored": False}  # noqa: E731
        rc, out = self.restore()
        self.assertNotIn("unmonitored", out)
        self.bdir = shutil.move(self.bdir, os.path.join(os.path.dirname(self.bdir), "pre-apply-20261201-010101"))
        self.journal("pre-apply-20261201-010101", ("radarr", "/movie/editor", off([1, 2]), "ok"),
                     ("radarr", "/movie/editor", {"movieIds": [8], "qualityProfileId": 4}, "ok"),
                     ("sonarr", "/series/editor", {"seriesIds": [5], "monitored": False}, "ok"))
        self.journal("pre-apply-20261130-010101", ("radarr", "/movie/editor", off([7]), "ok"))          # before it
        self.journal("pre-apply-20261202-010101", ("radarr", "/movie/editor", off(list(range(1000, 1150))), "ok"),
                     ("radarr", "/movie/editor", off([3]), "error"))                                    # after it
        want = "  not restored: 152 titles an Apply unmonitored (Leaving Soon): turn monitoring on again in Radarr"
        rc, out = self.restore()
        self.assertEqual((rc, self.radarr.writes), (0, []), out)
        self.assertIn(want, out)
        self.assertIn("152 titles an Apply unmonitored", S.restore_dry_run_html(out, "radarr"))
        rc, out = self.restore(apply=True, understood=True)
        self.assertEqual(rc, 0, out)
        self.assertIn(want, out)
        self.assertIn("radarr: restored and checked", out)
        self.assertFalse([w for w in self.radarr.writes if "monitored" in str(w)])              # said, never written

    def test_seasons_an_apply_unmonitored_are_said_too(self):
        d = self.journal("pre-apply-20261201-010101", ("sonarr", "/series/12", {"id": 12, "x": "y" * 400}, "ok"),
                         ("sonarr", "/series/12", {"id": 12}, "ok"), ("sonarr", "/series/13", {"id": 13}, "error"))
        self.assertIn("seasons of 1 series an Apply unmonitored", T.restore_unmonitored_words(d, "sonarr", "sonarr"))
        self.assertEqual(T.restore_unmonitored_words(d, "radarr", "radarr"), "")

    def test_an_apply_whose_journal_cannot_be_read_is_not_taken_for_none(self):
        """1.3.0 (C15-6)"""
        off = {"movieIds": [1, 2], "monitored": False}
        d = self.journal("pre-apply-20261201-010101", ("radarr", "/movie/editor", off, "ok"))
        p, log = os.path.join(d, "journal.jsonl"), os.path.join(d, "apply.log")

        def words(n="radarr"):
            return T.restore_unmonitored_words(d, "radarr", n)
        unsure = ("couldn't tell whether an Apply unmonitored titles (Leaving Soon): its journal can't be read. "
                  "Look in Radarr")
        with open(p, encoding="utf-8") as fh:
            whole = fh.read()
        with open(p, "a", encoding="utf-8") as fh:
            fh.write('{"cut')                                    # a crash: nothing was sent before a row is whole
        self.assertNotIn("couldn't tell", words())
        with open(p, "w", encoding="utf-8") as fh:
            fh.write("damaged\n" + whole)
        self.assertEqual(words(), "2 titles an Apply unmonitored (Leaving Soon): turn monitoring on again in Radarr where "
                                  "you want it; " + unsure)
        os.remove(p)
        os.mkdir(p)                                              # there, and can't be read
        self.assertEqual(words(), unsure)
        with open(log, "w", encoding="utf-8") as fh:
            fh.write("--- applying radarr (3 changes)\n--- applying tv (0 changes)\n")
        self.assertEqual((words(), words("tv"), words("other")), (unsure, "", ""))
        os.rmdir(p)                                              # gone, though the log says this Apply wrote
        self.assertEqual((words(), words("tv"), words("other")), (unsure, "", ""))
        os.remove(log)                                           # no Apply ran here at all: a plain backup
        self.assertEqual(words(), "")

    def test_an_answer_of_the_wrong_shape_is_never_no_difference(self):
        get = self.radarr.get
        self.radarr.get = lambda p, *a, **k: {} if p == "/qualityprofile" else get(p, *a, **k)
        with self.assertRaises((RuntimeError, T.Abort)):
            self.restore()


class RestoreMonitorsAgain(RV.Base):
    """1.2.6 (F4-1): an Apply saves which titles and seasons it unmonitors; a Restore over that Apply turns exactly those
    on again, last, and only once the library read back right"""
    HEAD = "  " + T.RESTORE_AGAIN

    def setUp(self):
        super().setUp()
        p = mock.patch.object(T, "_settle_sleep", lambda s: None)
        p.start()
        self.addCleanup(p.stop)
        for m in self.radarr.items:
            m["tmdbId"] = 500 + m["id"]
        for m in self.sonarr.items:
            m["tvdbId"] = 700 + m["id"]
        self.sonarr.episodes = [{"id": 10 * s + e, "seriesId": 1, "seasonNumber": s, "episodeNumber": e, "monitored": True}
                                for s in (0, 1) for e in (1, 2, 3)]
        self.sent = []                                          # (library, path, body) of each PUT, in order
        for n, m in (("radarr", self.radarr), ("sonarr", self.sonarr)):
            def put(path, body, _f=m.put, _m=m, _n=n):
                self.sent.append((_n, path, copy.deepcopy(body)))
                hit = re.match(r"/series/(\d+)\Z", path)
                if hit:                                         # MemArr has no series PUT
                    i = next(k for k, x in enumerate(_m.items) if x["id"] == int(hit.group(1)))
                    _m.items[i] = copy.deepcopy(body)
                    return body
                return _f(path, body)
            m.put = put
        self.bdir = self.folder("20261201-010101")

    def folder(self, stamp, libs=("radarr", "sonarr")):
        d = _testenv.quiet(T.backup, self.model, {n: self.clients[n] for n in libs}, "x")
        return shutil.move(d, os.path.join(os.path.dirname(d), "pre-apply-" + stamp))

    def unmonitor(self, n, rows, folder=None):
        """as an Apply does it: rows (id, or (id, seasons)) -> its UnmonitorList"""
        cli, app, _v = T.connect(self.model)[n]
        folder = folder or self.bdir
        cli.journal = T.SummaryJournal(os.path.join(folder, "journal.jsonl"))
        key = lambda i: f"tmdb:{500 + i}" if app == "radarr" else f"tvdb:{700 + i}"  # noqa: E731  as plan's rows have it
        ops = {"instance": n, "app": app, "unmonitor": [
            {"id": r[0], "key": key(r[0]), "title": "t", "seasons": r[1]} if isinstance(r, tuple) else
            {"id": r, "key": key(r), "title": "t"} for r in rows]}
        saved = T.UnmonitorList(folder, n, app)
        try:
            T.execute_unmonitor(cli, ops, lambda s: None, saved=saved)
        finally:
            cli.journal = None
            self.sent.clear()
        return saved

    def restore(self, apply=True, only=None, folder=None):
        rc, out = self.run_cmd(T.cmd_restore, dir=folder or self.bdir, apply=apply, understood=apply, only=only)
        return rc, out

    def on(self, m):
        return {x["id"]: x["monitored"] for x in m.items}

    def monitoring(self):
        """the PUTs that write a monitored flag"""
        return [x for x in self.sent if "monitored" in x[2]]

    def test_movies(self):
        self.radarr.items[2]["monitored"] = False                # off before the Apply: not its doing
        self.unmonitor("radarr", [1, 2, 3])
        rc, out = self.restore(apply=False)
        self.assertEqual((rc, self.sent), (0, []), out)
        self.assertIn(self.HEAD + "2 titles an Apply unmonitored (Leaving Soon). Radarr looks for them again and may "
                      "download", out)
        self.assertIn("    + Fast Five\n    + Hacksaw Ridge\n", out)
        self.assertNotIn("turn monitoring on again in", out)
        rc, out = self.restore()
        self.assertEqual(rc, 0, out)
        self.assertEqual(self.on(self.radarr), {1: True, 2: True, 3: False})
        self.assertEqual(self.monitoring(), [("radarr", "/movie/editor", {"movieIds": [1, 2], "monitored": True})])
        self.assertEqual(self.sent[-1][0], "sonarr")              # radarr's was radarr's last write
        self.assertEqual([x for x in self.sent if x[0] == "radarr"][-1], self.monitoring()[0])
        self.assertIn(self.HEAD + "2 titles. To undo that: Unmonitor… on the title", out)
        self.assertIn("radarr: restored and checked", out)

    def test_a_whole_series_and_seasons_only(self):
        self.unmonitor("sonarr", [2, (1, [1])])
        self.assertEqual(self.sonarr.items[0]["seasons"][1]["monitored"], False)
        rc, out = self.restore(apply=False)
        self.assertIn(self.HEAD + "1 title and seasons of 1 series an Apply", out)
        self.assertIn("    + Example Sitcom\n    + Example Keep Show: season 1, every episode\n", out)
        rc, out = self.restore()
        self.assertEqual(rc, 0, out)
        self.assertEqual(self.on(self.sonarr), {1: True, 2: True, 3: True})
        self.assertEqual([s["monitored"] for s in self.sonarr.items[0]["seasons"]], [True, True])
        got = self.monitoring()
        self.assertEqual([x[1] for x in got], ["/series/1", "/series/editor"])
        self.assertEqual(got[1][2], {"seriesIds": [2], "monitored": True})

    def test_201_titles_go_in_two_requests(self):
        self.radarr.items += [{"id": i, "title": f"M{i}", "tmdbId": 500 + i, "qualityProfileId": 1, "monitored": True}
                              for i in range(4, 202)]
        self.radarr.files = [{"id": 900 + i, "movieId": i} for i in range(1, 202)]
        self.unmonitor("radarr", list(range(1, 202)))
        rc, out = self.restore(only=["radarr"])
        self.assertEqual(rc, 0, out)
        self.assertEqual([len(x[2]["movieIds"]) for x in self.monitoring()], [200, 1])
        self.assertTrue(all(self.on(self.radarr).values()))

    def test_only_the_same_title_that_is_still_off(self):
        self.unmonitor("radarr", [1, 2, 3])
        self.radarr.items[0]["tmdbId"] = 999                       # another title under the same number
        self.radarr.items[1]["monitored"] = True                   # by hand, since
        del self.radarr.items[2]                                   # gone
        rc, out = self.restore(only=["radarr"])
        self.assertEqual(rc, 0, out)
        self.assertEqual(self.monitoring(), [])
        self.assertEqual(self.on(self.radarr), {1: False, 2: True})
        self.assertIn("not restored: monitoring of 1 title no longer in Radarr", out)
        self.assertIn("not restored: monitoring of 1 title: Radarr has another title under its number now", out)
        self.assertNotIn(self.HEAD, out)

    def test_this_apply_and_the_later_ones_not_an_earlier(self):
        early, late = self.folder("20261130-010101"), self.folder("20261202-010101")
        self.unmonitor("radarr", [1], early)
        self.unmonitor("radarr", [2])
        self.unmonitor("radarr", [3], late)
        self.assertEqual(self.restore(only=["radarr"])[0], 0)
        self.assertEqual(self.on(self.radarr), {1: False, 2: True, 3: True})

    def test_once_turned_on_again_it_is_done_with(self):
        """the undo of this is Unmonitor… on the title: a second restore of the same backup leaves that alone"""
        self.unmonitor("radarr", [1, 2])
        self.restore(only=["radarr"])
        self.radarr.items[0]["monitored"] = False
        self.sent.clear()
        rc, out = self.restore(only=["radarr"])
        self.assertEqual((rc, self.monitoring(), self.on(self.radarr)[1]), (0, [], False), out)
        self.assertNotIn("not restored", out)
        self.unmonitor("radarr", [2], self.folder("20261203-010101"))        # a new Apply is a new row
        self.restore(only=["radarr"])
        self.assertEqual(self.on(self.radarr), {1: False, 2: True, 3: True})

    def test_on_already_is_done_with_too(self):
        """the review's three cases: a restore that finds the title on notes it, so the owner's later "off" stays"""
        def then_off():
            self.radarr.items[0]["monitored"] = False
            self.sent.clear()
            rc, out = self.restore(only=["radarr"])
            self.assertEqual((rc, self.monitoring(), self.on(self.radarr)[1]), (0, [], False), out)
        # cut off right after the app took the write
        self.unmonitor("radarr", [1])
        with mock.patch.object(T, "restore_noted", side_effect=lambda ag, n, app, key, on=None: (_ for _ in ()).throw(
                KeyboardInterrupt()) if key == "rows" else None), self.assertRaises(KeyboardInterrupt):
            self.restore(only=["radarr"])
        self.assertTrue(self.on(self.radarr)[1])
        self.assertEqual(self.restore(only=["radarr"])[0], 0)
        then_off()
        # sent, but not read back; then a good restore
        self.radarr.items[0]["monitored"] = True
        self.unmonitor("radarr", [1], self.folder("20261203-010101"))
        read = T.read_until

        def unread(*a, **k):
            if self.on(self.radarr)[1]:
                raise RuntimeError("no answer")
            return read(*a, **k)
        with mock.patch.object(T, "read_until", unread):
            rc, out = self.restore(only=["radarr"])
        self.assertEqual((rc, self.on(self.radarr)[1]), (1, True), out)
        self.assertEqual(self.restore(only=["radarr"])[0], 0)
        then_off()
        # turned on by hand, then a restore; the dry run notes nothing
        self.radarr.items[0]["monitored"] = True
        saved = self.unmonitor("radarr", [1], self.folder("20261204-010101"))
        self.radarr.items[0]["monitored"] = True
        with open(saved.path, encoding="utf-8") as fh:
            before = fh.read()
        self.restore(False, ["radarr"])
        with open(saved.path, encoding="utf-8") as fh:
            self.assertEqual(fh.read(), before)
        self.restore(only=["radarr"])
        then_off()

    def test_a_season_turned_on_by_hand_is_done_with(self):
        self.unmonitor("sonarr", [(1, [0, 1])])
        self.sonarr.items[0]["seasons"][1]["monitored"] = True
        self.restore(only=["sonarr"])                               # turns season 0 on, notes both
        self.assertEqual([s["monitored"] for s in self.sonarr.items[0]["seasons"]], [True, True])
        self.sonarr.items[0]["seasons"][1]["monitored"] = False
        self.sent.clear()
        self.restore(only=["sonarr"])
        self.assertEqual((self.monitoring(), self.sonarr.items[0]["seasons"][1]["monitored"]), ([], False))

    def test_a_season_that_had_an_episode_off_stays_off(self):
        """Sonarr turns every episode on with its season: such a season is named and left, the others go back"""
        self.sonarr.episodes[4]["monitored"] = False                 # season 1, episode 2: off by the owner
        saved = self.unmonitor("sonarr", [(1, [0, 1])])
        with open(saved.path, encoding="utf-8") as fh:
            self.assertEqual([json.loads(x).get("off") for x in fh], [{"0": [], "1": [2]}, None])
        words = ("not restored: monitoring of Example Keep Show, season 1: episode 2 was off before that Apply, and Sonarr "
                 "turns on every episode with the season. Turn the season on in Sonarr, then that one off again")
        rc, out = self.restore(False, ["sonarr"])
        self.assertIn(words, out)
        self.assertIn("    + Example Keep Show: season 0, every episode\n", out)
        self.assertIn(f"<li>{html.escape(words)}</li>", S.restore_dry_run_html(out, "sonarr"))
        rc, out = self.restore(only=["sonarr"])
        self.assertEqual(rc, 0, out)
        self.assertIn(words, out)
        self.assertEqual([s["monitored"] for s in self.sonarr.items[0]["seasons"]], [True, False])
        self.assertEqual([x[1] for x in self.monitoring()], ["/series/1"])

    def test_a_season_whose_episodes_are_not_known_stays_off(self):
        """no "off" in the list, the read refused, a season without episodes, a damaged answer, or a value that is no
        list of numbers: left and named, and the Apply itself goes on"""
        get, eps = T.Client.get, self.sonarr.episodes
        saved = self.unmonitor("sonarr", [(1, [1])])
        with open(saved.path, encoding="utf-8") as fh:
            rows = [json.loads(x) for x in fh]
        def again(first):
            with open(saved.path, "w", encoding="utf-8") as fh:
                fh.write("".join(json.dumps(x) + "\n" for x in (first, rows[1])))
        def left():
            self.sent.clear()
            rc, out = self.restore(only=["sonarr"])
            self.assertEqual((rc, self.monitoring(), self.sonarr.items[0]["seasons"][1]["monitored"]), (0, [], False), out)
            self.assertIn("season 1: which of its episodes were off before that Apply isn't known", out)
        for off in ({}, {"off": None}, {"off": {"1": None}}, {"off": {"1": ["2"]}}, {"off": [1]}):
            again({k: v for k, v in rows[0].items() if k != "off"} | off)
            left()
        cli = T.connect(self.model)["sonarr"][0]
        for bad in ([], [dict(eps[3], monitored=None)], {"error": "x"}):
            with mock.patch.object(cli, "get", lambda p, b=bad: b if p.startswith("/episode?") else get(cli, p)):
                self.assertEqual(T.seasons_off(cli, 1, [1]), {})
        with mock.patch.object(cli, "get", side_effect=RuntimeError("GET /episode: HTTP 500")):
            self.assertEqual(T.seasons_off(cli, 1, [1]), {})

    def test_episodes_are_read_only_for_a_series_with_a_season_on_the_list(self):
        asked, get = [], self.sonarr.get
        with mock.patch.object(self.sonarr, "get", lambda p: asked.append(p) or get(p)):
            self.unmonitor("sonarr", [2, 3])
            self.assertEqual([p for p in asked if p.startswith("/episode?")], [])

    def test_a_read_only_library_is_never_written(self):
        saved = T.UnmonitorList(self.bdir, "radarr", "radarr")
        saved.write("planned", [(1, "tmdb:501", "Fast Five", None)])
        saved.write("done", [(1, "tmdb:501", "Fast Five", None)])
        self.radarr.items[0]["monitored"] = False
        with mock.patch.object(self.model, "protected", lambda n: n in ("radarr", "radarr-archive")):
            rc, out = self.restore(only=["radarr"])
        self.assertIn("radarr: protected, skipped", out)
        self.assertEqual((self.sent, self.on(self.radarr)[1]), ([], False))

    def test_a_restore_that_stops_turns_nothing_on(self):
        """library 1 of 2 doesn't come back right: no monitor write in it, and none in the next"""
        self.unmonitor("radarr", [1])
        self.unmonitor("sonarr", [2])
        self.radarr.profiles[0]["minFormatScore"] = 77
        put = self.radarr.put
        cli = T.connect(self.model)["radarr"][0]
        for broken in (lambda p, b: {}, lambda p, b: (_ for _ in ()).throw(RuntimeError("PUT /x: HTTP 500"))):
            with mock.patch.object(cli, "put", lambda p, b, f=broken: f(p, b) if p.startswith("/qualityprofile/") else put(p, b)):
                rc, out = self.restore()
            self.assertEqual((rc, self.monitoring()), (1, []), out)
            self.assertFalse(self.on(self.radarr)[1] or self.on(self.sonarr)[2])

    def test_report_only_sends_nothing(self):
        self.unmonitor("radarr", [1])
        with mock.patch.object(T, "report_only_gate", side_effect=T.Abort("Report only is on")), \
                self.assertRaisesRegex(T.Abort, "Report only"):
            self.restore()
        self.assertEqual((self.sent, self.on(self.radarr)[1]), ([], False))

    def test_a_backup_without_a_list_keeps_the_count(self):
        self.unmonitor("radarr", [1, 2])
        os.remove(os.path.join(self.bdir, T.UNMONITORED_FILE))
        rc, out = self.restore(only=["radarr"])
        self.assertEqual((rc, self.monitoring()), (0, []), out)
        self.assertIn("not restored: 2 titles an Apply unmonitored (Leaving Soon): turn monitoring on again in Radarr", out)

    def test_an_apply_that_was_cut_off(self):
        """a title with no "done" row, or with the last line cut: named, never turned on"""
        saved = self.unmonitor("radarr", [1, 2, 3])
        with open(saved.path, encoding="utf-8") as fh:
            rows = fh.readlines()
        self.assertEqual([json.loads(x)["phase"] for x in rows], ["planned"] * 3 + ["done"] * 3)
        with open(saved.path, "w", encoding="utf-8") as fh:
            fh.write("".join(rows[:4]) + rows[4][:40])
        rc, out = self.restore(only=["radarr"])
        self.assertEqual(rc, 0, out)
        self.assertEqual(self.on(self.radarr), {1: True, 2: False, 3: False})
        self.assertIn("not restored: monitoring of 2 titles: that Apply was cut off", out)
        self.assertIn("Look in Radarr: Barbershop, Hacksaw Ridge", out)
        with open(saved.path, "w", encoding="utf-8") as fh:
            fh.write("".join(rows[:3]) + "{}\n" + "".join(rows[4:]))
        self.assertIn("not restored: monitoring in 1 line of the Apply's list", self.restore(False, ["radarr"])[1])

    def test_the_list_is_on_the_disk_before_the_write(self):
        saved = T.UnmonitorList(self.bdir, "radarr", "radarr")
        cli, ops = T.connect(self.model)["radarr"][0], {"instance": "radarr", "app": "radarr", "unmonitor": [{"id": 1, "key": "tmdb:501"}]}
        with mock.patch.object(T, "append_line", side_effect=OSError(28, "No space left")), self.assertRaises(OSError):
            T.execute_unmonitor(cli, ops, lambda s: None, saved=saved)
        self.assertEqual((self.sent, self.on(self.radarr)[1]), ([], True))
        with mock.patch.object(cli, "put", side_effect=RuntimeError("PUT /movie/editor: HTTP 500")), \
                self.assertRaises(RuntimeError):
            T.execute_unmonitor(cli, ops, lambda s: None, saved=saved)
        self.assertEqual(T.restore_saved(self.bdir, "radarr"), ({(1, "tmdb:501", None): ["Fast Five", "planned", []]}, 0))

    def test_an_app_that_refuses_or_drops_it(self):
        self.unmonitor("radarr", [1])
        self.unmonitor("sonarr", [2])
        cli, put = T.connect(self.model)["radarr"][0], self.radarr.put
        for how in (lambda: {}, lambda: (_ for _ in ()).throw(RuntimeError("PUT /movie/editor: HTTP 400 no"))):
            self.sent.clear()
            with mock.patch.object(cli, "put", lambda p, b, h=how: h() if "monitored" in b and "editor" in p else put(p, b)):
                rc, out = self.restore()
            self.assertEqual(rc, 1, out)
            self.assertIn("radarr: restored, but 1 title is not monitored again: run the restore again", out)
            self.assertIn("still not monitored: Fast Five", out)
            self.assertIn(f"{T.APPLY_STOPPED_AT} done: none; failed its check: radarr; not touched: sonarr", out)
            self.assertEqual([x for x in self.sent if x[0] == "sonarr"], [])
        rc, out = self.restore()                                    # run again: it is still in the list
        self.assertEqual((rc, self.on(self.radarr)[1], self.on(self.sonarr)[2]), (0, True, True), out)

    def no_file(self, rows, **more):
        """Sonarr's own counts: {series id: {season number: files}}"""
        for m in self.sonarr.items:
            if m["id"] in rows:
                m["statistics"] = {"episodeFileCount": sum(rows[m["id"]].values()), **more}
                for s in m.get("seasons") or []:
                    if s["seasonNumber"] in rows[m["id"]]:
                        s["statistics"] = {"episodeFileCount": rows[m["id"]][s["seasonNumber"]]}

    def test_a_movie_whose_file_is_gone_stays_off(self):
        """1.3.1 (H4-1): turned on, the app would download it again. The confirm and the result name it"""
        self.radarr.items[0]["title"] = "Fast <b>Five"
        self.unmonitor("radarr", [1, 2])
        self.radarr.files = [{"id": 902, "movieId": 2}]
        out = self.restore(False, ["radarr"])[1]
        self.assertIn(self.HEAD + "1 title an Apply unmonitored", out)
        h = S.restore_dry_run_html(out, "radarr")
        self.assertIn("<b>Monitored again:</b> 1 title an Apply unmonitored", h)
        self.assertIn("<ul class=rvals><li>Hacksaw Ridge</li></ul>", h)
        self.assertIn("<b>Stays unmonitored:</b> 1 title an Apply unmonitored (Leaving Soon) without a file now", h)
        self.assertIn("<details open><summary>Which ones</summary><ul class=rvals><li>Fast &lt;b&gt;Five</li></ul>", h)
        self.assertTrue(S.restore_understood(out).endswith(", and 1 title is monitored again"))
        rc, out = self.restore(only=["radarr"])
        self.assertEqual((rc, self.monitoring()), (0, [("radarr", "/movie/editor", {"movieIds": [2], "monitored": True})]), out)
        self.assertEqual((self.on(self.radarr)[1], self.on(self.radarr)[2]), (False, True))
        self.assertIn("  " + T.RESTORE_STAY + "1 title ('Fast <b>Five'). To have a new copy looked for: Monitor… on the title", out)
        self.assertIn("radarr: restored and checked", out)

    def test_with_every_file_gone_nothing_is_turned_on(self):
        self.unmonitor("radarr", [1, 2])
        self.radarr.files = []
        out = self.restore(False, ["radarr"])[1]
        h = S.restore_dry_run_html(out, "radarr")
        self.assertIn("<b>Stays unmonitored:</b> 2 titles", h)
        self.assertNotIn("onitored again", h + S.restore_understood(out))
        rc, out = self.restore(only=["radarr"])
        self.assertEqual((rc, self.monitoring()), (0, []), out)
        cut = self.restore(False, ["radarr"])[1].partition(T.RESTORE_STAY_HEAD)[0] + "\n\n" + S.RESTORE_CUT
        self.assertIn("too many to show here", S.restore_dry_run_html(cut, "radarr"))

    def test_a_series_and_a_season_whose_files_are_gone_stay_off(self):
        self.unmonitor("sonarr", [2, 3, (1, [0, 1])])
        self.no_file({1: {0: 3, 1: 0}, 2: {}, 3: {1: 4}})
        out = self.restore(False, ["sonarr"])[1]
        h = S.restore_dry_run_html(out, "sonarr")
        self.assertIn("<b>Monitored again:</b> 1 title and seasons of 1 series", h)
        self.assertIn("<b>Stays unmonitored:</b> 1 title and seasons of 1 series", h)
        self.assertIn("<li>Example Sitcom</li><li>Example Keep Show: season 1</li></ul>", h)
        rc, out = self.restore(only=["sonarr"])
        self.assertEqual(rc, 0, out)
        self.assertEqual(self.on(self.sonarr), {1: True, 2: False, 3: True})
        self.assertEqual([s["monitored"] for s in self.sonarr.items[0]["seasons"]], [True, False])
        self.assertEqual([x[1] for x in self.monitoring()], ["/series/1", "/series/editor"])

    def test_a_season_without_a_file_says_so_and_not_to_turn_it_on(self):
        """it had an episode off before the Apply too: the missing file is the reason that is said"""
        self.sonarr.episodes[4]["monitored"] = False
        self.unmonitor("sonarr", [(1, [1])])
        self.no_file({1: {0: 3, 1: 0}})
        out = self.restore(False, ["sonarr"])[1]
        self.assertIn("    + Example Keep Show: season 1\n", out)
        self.assertNotIn("Turn the season on in Sonarr", out)

    def test_only_a_clear_no_file_counts(self):
        gone = {"hasFile": False}
        season = lambda **st: {"seasons": [{"seasonNumber": 1, "statistics": st}]}  # noqa: E731
        for it, part, want in ((gone, None, True), ({**gone, "statistics": {"movieFileCount": 0, "sizeOnDisk": 0}}, None, True),
                               ({**gone, "movieFile": {"id": 1}}, None, False), ({**gone, "movieFileId": 7}, None, False),
                               ({**gone, "statistics": {"movieFileCount": 1}}, None, False), ({}, None, False), ({"hasFile": None}, None, False),
                               ({"statistics": {"episodeFileCount": 0}}, None, True), ({"statistics": {}}, None, False),
                               ({"statistics": {"episodeFileCount": 0, "sizeOnDisk": 9}}, None, False), ({"statistics": None}, None, False),
                               ({"statistics": {"episodeFileCount": False}}, None, False),
                               (season(episodeFileCount=0), 1, True), (season(episodeFileCount=3), 1, False),
                               (season(), 1, False), ({"seasons": []}, 1, False)):
            with self.subTest(it=it, part=part):
                self.assertIs(bool(T.restore_no_file(it, part)), want)
        self.unmonitor("radarr", [1])                               # the app doesn't say: on again, as before
        get = self.radarr.get
        with mock.patch.object(self.radarr, "get", lambda p: [
                {k: v for k, v in m.items() if k not in ("hasFile", "movieFile")} for m in get(p)] if p == "/movie" else get(p)):
            self.assertEqual(self.restore(only=["radarr"])[0], 0)
        self.assertTrue(self.on(self.radarr)[1])

    def test_an_app_that_cannot_be_read_turns_nothing_on(self):
        self.unmonitor("radarr", [1])
        with mock.patch.object(T, "restore_again", side_effect=RuntimeError("GET /movie: HTTP 502")):
            rc, out = self.restore(only=["radarr"])
        self.assertEqual((rc, self.monitoring(), self.on(self.radarr)[1]), (1, [], False), out)

    def test_the_confirm_names_them(self):
        self.radarr.items[0]["title"] = "Fast <b>Five"
        self.unmonitor("radarr", [1, 2])
        out = self.restore(False, ["radarr"])[1]
        h = S.restore_dry_run_html(out, "radarr")
        self.assertIn("<b>Monitored again:</b> 2 titles an Apply unmonitored", h)
        self.assertIn("may download", h)
        self.assertIn("Unmonitor… on the title", h)
        self.assertIn("<details><summary>Which ones</summary><ul class=rvals><li>Fast &lt;b&gt;Five</li><li>Hacksaw Ridge</li>", h)
        self.assertTrue(S.restore_understood(out).endswith(", and 2 titles are monitored again"))
        self.assertEqual(S.restore_values(out), [])
        cut = out[:out.index(T.RESTORE_AGAIN_HEAD)] + "\n\n" + S.RESTORE_CUT
        self.assertIn("too many to show here", S.restore_dry_run_html(cut, "radarr"))
        self.assertIn("monitored again", S.restore_understood(cut))
        self.radarr.items[0]["monitored"] = self.radarr.items[1]["monitored"] = True
        out = self.restore(False, ["radarr"])[1]
        self.assertNotIn("onitored again", S.restore_dry_run_html(out, "radarr") + S.restore_understood(out))


class MonitorAgainGate(unittest.TestCase):
    """1.2.6: the gate of that write, on the real client"""
    SHOW = {"id": 5, "title": "Show", "monitored": True, "path": "/tv/x", "statistics": {"sizeOnDisk": 1}, "seasons": [
        {"seasonNumber": 1, "monitored": False}, {"seasonNumber": 2, "monitored": False}, {"seasonNumber": 3, "monitored": True}]}

    def cli(self, app="radarr", protect=False, bound=True):
        c = T.Client("http://fake", "k" * 32, app, "lib", protect, retry_waits=[])
        c.sent = []
        c._send = lambda m, p, d: copy.deepcopy(self.SHOW) if m == "GET" else c.sent.append((m, p)) or {}
        if bound:
            c.monitor_again = {"titles": set(range(1, 300)), "seasons": {5: {1}}}
        return c

    def refused(self, c, *a, method="put"):
        n = len(c.sent)
        with self.assertRaisesRegex(T.Abort, "BLOCKED"):
            getattr(c, method)(*a)
        self.assertEqual(len(c.sent), n)

    def show(self, *on, **other):
        r = copy.deepcopy(self.SHOW)
        r.pop("statistics")
        for s in r["seasons"]:
            s["monitored"] = s["monitored"] or s["seasonNumber"] in on
        return dict(r, **other)

    def test_the_editor(self):
        path = "/movie/editor"
        for c in (self.cli(bound=False), self.cli(protect=True)):
            self.refused(c, path, {"movieIds": [1], "monitored": True})
        page = self.cli()
        page.safe_actions = True
        self.refused(page, path, {"movieIds": [1], "monitored": True})
        for c in (page, self.cli(protect=True)):                    # its own word, whatever the gates around it say
            self.assertFalse(c._monitor_again_write("PUT", path, {"movieIds": [1], "monitored": True}))
        c = self.cli()
        for body in ({"movieIds": [1, 300], "monitored": True}, {"movieIds": [1, 1], "monitored": True},
                     {"movieIds": [], "monitored": True}, {"movieIds": list(range(1, 202)), "monitored": True},
                     {"movieIds": [1], "monitored": 1}, {"movieIds": [1], "monitored": False}, {"seriesIds": [1], "monitored": True},
                     {"movieIds": [1], "monitored": True, "qualityProfileId": 1}, {"movieIds": ["1"], "monitored": True}):
            self.refused(c, path, body)
        self.refused(c, "/series/editor", {"seriesIds": [1], "monitored": True})
        self.refused(c, "/command", {"name": "MoviesSearch", "movieIds": [1]}, method="post")      # nothing else while bound
        self.refused(c, "/customformat/1", method="delete")
        c.put(path, {"movieIds": [1, 2], "monitored": True})
        self.refused(c, path, {"movieIds": [2], "monitored": True})                                # each once
        self.assertEqual(c.sent, [("PUT", path)])

    def test_the_seasons(self):
        c = self.cli("sonarr")
        path = "/series/5"
        off = self.show(1)
        off["seasons"][2]["monitored"] = False
        more = self.show(1)
        more["seasons"][0]["images"] = []
        for body in (self.show(1, 2), self.show(2), self.show(), off, more, self.show(1, monitored=False), self.show(1, path="/tv/y"),
                     self.show(1, id=6), self.show(1, seasons=self.show(1)["seasons"][:1])):
            self.refused(c, path, body)
        self.refused(c, "/series/6", self.show(1, id=6))
        c.put(path, self.show(1))
        self.refused(c, path, self.show(1))
        self.refused(self.cli("sonarr", protect=True), path, self.show(1))


class RestoreStopsAtTheFirstThatIsNotRight(RV.Base):
    """1.2.3: three libraries, a Read only one between them. The second doesn't come back right: nothing is sent to the
    third, and the result names those done, not right and not touched"""

    def setUp(self):
        super().setUp()
        p = mock.patch.object(T, "_settle_sleep", lambda s: None)
        p.start()
        self.addCleanup(p.stop)
        self.tv2 = copy.deepcopy(self.sonarr)
        self.clients["tv2"] = (self.tv2, "sonarr", "4.0.20")
        self.clients["radarr2"] = self.clients.pop("radarr-archive")        # Read only, between radarr and sonarr
        for new, old in (("tv2", "sonarr"), ("radarr2", "radarr-archive")):
            self.model.c["instances"][new] = copy.deepcopy(self.model.c["instances"][old])
        self.assertTrue(self.model.protected("radarr2"))
        self.bdir = _testenv.quiet(T.backup, self.model, self.clients, "test")
        for m in (self.radarr, self.sonarr, self.tv2):
            m.profiles[0]["minFormatScore"] = 77
        self.asked = []                                         # every request, in order, by library
        for n, m in (("radarr", self.radarr), ("sonarr", self.sonarr), ("tv2", self.tv2)):
            for verb in ("get", "put", "post", "delete"):
                def call(path, *a, _f=getattr(m, verb), _n=n, _v=verb, **k):
                    self.asked.append((_n, _v, path))
                    return _f(path, *a, **k)
                setattr(m, verb, call)

    def restore(self, **kw):
        return self.run_cmd(T.cmd_restore, dir=self.bdir, **dict({"apply": True, "understood": True}, **kw))

    def stopped(self, how, summary, rest="tv2"):
        rc, out = self.restore()
        self.assertEqual(rc, 1, out)
        self.assertIn(f"{T.APPLY_STOPPED_AT} done: radarr; {how}: sonarr; not touched: {rest}", out)
        self.assertEqual(S.apply_where(out.splitlines()), {"done": ["radarr"], "how": how, "at": "sonarr", "left": [rest]})
        self.assertIn(f"run the same restore again, or only what is left with --only {rest}. To undo it, go back to the "
                      "backup it took first: python3 arrtool.py restore ", out)
        first = next(i for i, x in enumerate(self.asked) if x[1] != "get")      # before it: the backup it takes first
        self.assertEqual([x for x in self.asked[first:] if x[0] == "tv2"], [])
        self.assertEqual(self.tv2.profiles[0]["minFormatScore"], 77)
        self.assertIn("radarr: restored and checked\n  radarr2: protected, skipped\n", out)
        self.assertIn(summary, S.summary_of(out.splitlines()))
        h = S.page_write_html({"kind": "restore", "at": "2026-12-12T12:00:00", "rc": rc, "lines": out.splitlines()[-40:],
                               "summary": S.summary_of(out.splitlines())})
        self.assertIn(f"done: radarr; {how}: sonarr; not touched: {rest}", h)
        self.assertIn(html.escape(summary), h)

    def put_answers(self, path, answer):
        put = self.sonarr.put

        def other(p, b):
            if not p.startswith(path):
                return put(p, b)
            if isinstance(answer, Exception):
                raise answer
            return answer
        self.sonarr.put = other

    def test_one_that_reads_back_different(self):
        self.put_answers("/qualityprofile/", {})                # answers OK and saves nothing
        self.stopped("failed its check", "sonarr: restored, but ")

    def test_one_that_cannot_be_read_back(self):
        left = T.restore_left
        with mock.patch.object(T, "restore_left", lambda cli, app, *a, **k: left(cli, app, *a, **k) if app == "radarr"
                               else (_ for _ in ()).throw(RuntimeError("GET /tag: HTTP 503"))):
            self.stopped("sent, not checked", "couldn't be read back to check")

    def test_one_with_a_title_that_did_not_return(self):
        moved = self.sonarr.items[0]
        moved["qualityProfileId"] = next(p["id"] for p in self.sonarr.profiles if p["id"] != moved["qualityProfileId"])
        self.put_answers("/series/editor", RuntimeError("PUT /series/editor: HTTP 400"))
        self.stopped("failed its check", "restored, except the profile of 1 title(s)")

    def test_one_that_refuses_a_write(self):
        self.put_answers("/qualityprofile/", RuntimeError("PUT /qualityprofile/1: HTTP 500"))
        self.stopped("part way", "sonarr: RESTORE STOPPED: PUT /qualityprofile/1: HTTP 500")

    def test_one_that_is_down_before_its_first_write(self):
        get = self.sonarr.get

        def down(p, *a, **k):
            if any(v != "get" for _n, v, _p in self.asked):     # up for the backup, then gone
                raise RuntimeError(f"GET {p}: HTTP 503")
            return get(p, *a, **k)
        self.sonarr.get = down
        self.stopped("part way", "sonarr: RESTORE STOPPED: GET /customformat: HTTP 503")

    def test_a_stop_signal_in_the_read_back_says_where(self):
        left, buf = T.restore_left, io.StringIO()

        def stop(cli, app, *a, **k):
            if app == "sonarr":
                raise T.Terminated("SIGTERM")
            return left(cli, app, *a, **k)
        with mock.patch.object(T, "restore_left", stop), contextlib.redirect_stdout(buf), self.assertRaises(T.Terminated):
            T.cmd_restore(self.model, types.SimpleNamespace(dir=self.bdir, apply=True, understood=True, only=None))
        self.assertEqual(S.apply_where(buf.getvalue().splitlines()),
                         {"done": ["radarr"], "how": "sent, not checked", "at": "sonarr", "left": ["tv2"]})

    def test_a_stop_signal_between_two_libraries_says_where(self):
        """1.2.3 review: at the first read of the second one, before anything was sent to it"""
        get, buf = self.sonarr.get, io.StringIO()

        def stop(p, *a, **k):
            if any(v != "get" for _n, v, _p in self.asked):     # the backup is taken, radarr is written
                raise T.Terminated("SIGTERM")
            return get(p, *a, **k)
        self.sonarr.get = stop
        with contextlib.redirect_stdout(buf), self.assertRaises(T.Terminated):
            T.cmd_restore(self.model, types.SimpleNamespace(dir=self.bdir, apply=True, understood=True, only=None))
        self.assertEqual(S.apply_where(buf.getvalue().splitlines()),
                         {"done": ["radarr"], "how": "part way", "at": "sonarr", "left": ["tv2"]})
        self.assertIn("run the same restore again", buf.getvalue())

    def test_only_what_is_left_goes_on_from_there(self):
        self.put_answers("/qualityprofile/", {})
        self.assertEqual(self.restore()[0], 1)
        rc, out = self.restore(only=["tv2"])
        self.assertEqual(rc, 0, out)
        self.assertIn("tv2: restored and checked", out)
        self.assertNotEqual(self.tv2.profiles[0]["minFormatScore"], 77)
        rc, out = self.restore(only=["sonarr"])                 # one library: none was left
        self.assertEqual(rc, 1, out)
        self.assertIn("done: none; failed its check: sonarr; not touched: none", out)
        self.assertNotIn("--only", out)

    def test_a_dry_run_still_shows_every_library(self):
        rc, out = self.restore(apply=False, understood=False)
        self.assertEqual(rc, 0, out)
        for n in ("radarr", "sonarr", "tv2"):
            self.assertIn(f"===== {n}: ", out)
        self.assertNotIn(T.APPLY_STOPPED_AT, out)
        self.assertEqual([x for x in self.asked if x[1] != "get"], [])

    def test_all_right_restores_all_three(self):
        rc, out = self.restore()
        self.assertEqual(rc, 0, out)
        for n in ("radarr", "sonarr", "tv2"):
            self.assertIn(f"{n}: restored and checked", out)
        self.assertNotIn(T.APPLY_STOPPED_AT, out)


class RenameAndLabels(RV.Base):
    def setUp(self):
        super().setUp()
        self.radarr.naming = dict({"id": 1}, **T.naming_target(self.model, "radarr", {}))
        os.makedirs(self.model.state_dir, exist_ok=True)
        I.wjson(os.path.join(self.model.state_dir, "rename-plan.json"), {"order": []})

    def rename(self, **kw):
        args = dict(set_format=False, pilot=None, affected=False, every_title=False, limit=0, pause=0, apply=False,
                    all_instances=False)
        args.update(kw)
        return self.run_cmd(T.cmd_rename_apply, **args)

    def test_rename_without_apply_writes_nothing(self):
        rc, out = self.rename(pilot="Fast Five")
        self.assertEqual(rc, 0, out)
        self.assertEqual([w for w in self.radarr.writes if w[0] != "GET"], [])
        self.assertFalse([c for c in self.radarr.commands if c.get("name") == "RenameFiles"])

    def test_a_deleted_title_does_not_stop_the_batch(self):
        """1.3.0 (F7-6): skipped only when the app itself says that it has no such title"""
        first = self.radarr.items[0]
        I.wjson(os.path.join(self.model.state_dir, "rename-plan.json"), {"order": [
            {"instance": "radarr", "id": i, "title": t, "monitored": True} for i, t in ((777, "Gone"), (first["id"], first["title"]))]})
        real, why = self.radarr.get, {"/movie/777": "HTTP 404 NotFound"}

        def get(path, *a, **k):
            if path in ("/rename?movieId=777", "/movie/777"):
                raise RuntimeError(f"GET {path}: " + why.get(path, "HTTP 404 NotFound"))
            return real(path, *a, **k)
        self.radarr.get = get
        rc, out = self.rename(affected=True)
        self.assertEqual(rc, 0, out)
        self.assertIn("Gone (radarr): not in radarr any more; skipped", out)
        self.assertIn(f"{first['title']} (radarr): ", out)
        for said in ("HTTP 502 Bad Gateway", "HTTP 404 <html>proxy</html>", "timed out"):
            why["/movie/777"] = said
            with self.assertRaises(RuntimeError, msg=said):
                self.rename(affected=True)

    def test_pilot_in_two_libraries_needs_only(self):
        self.model.c["instances"]["radarr-archive"]["rename"] = True
        self.disney.items = [{"id": 1, "title": "Fast Five", "year": 2011, "qualityProfileId": 1}]
        self.disney.naming = dict({"id": 1}, **T.naming_target(self.model, "radarr", {}))
        with self.assertRaisesRegex(T.Abort, "pick one with --only"):
            self.rename(pilot="Fast Five", apply=True)

    def journal(self, rows):
        p = os.path.join(self.model.state_dir, "j.jsonl")
        with open(p, "w") as fh:
            for r in rows:
                fh.write(json.dumps(dict({"at": "x", "method": "PUT"}, **r)) + "\n")
        return p

    def test_undo_labels(self):
        f12 = next(f for f in self.radarr.files if f["id"] == 12)
        f12["releaseGroup"] = "NEW"
        f13 = next(f for f in self.radarr.files if f["id"] == 13)
        f13["releaseGroup"] = "SOMEONE-ELSE"                          # changed since the journaled run
        j = self.journal([
            {"instance": "radarr", "path": "/moviefile/12", "body": {"releaseGroup": "NEW"},
             "old": {"releaseGroup": "Silence"}},
            {"instance": "radarr", "path": "/moviefile/13", "body": {"releaseGroup": "NEW"},
             "old": {"releaseGroup": "LEGACY264"}},
            {"instance": "radarr", "path": "/moviefile/99", "body": {"releaseGroup": "NEW"},
             "old": {"releaseGroup": "X"}},
            {"instance": "sonarr", "path": "/episodefile/21", "body": {"releaseGroup": "NEW"},
             "old": {"releaseGroup": "Y"}}])
        get = self.radarr.get

        def get404(path):
            if path == "/moviefile/99":
                raise RuntimeError("GET /moviefile/99: HTTP 404 Not Found")
            return get(path)
        self.radarr.get = get404
        rc, out = self.run_cmd(T.cmd_undo_labels, journal=j, apply=True, only=["radarr"])
        self.assertEqual(rc, 0, out)
        self.assertIn("1 record(s) restored; 1 left alone (changed since); 1 no longer exist", out)
        self.assertEqual(f12["releaseGroup"] if False else next(f for f in self.radarr.files if f["id"] == 12)
                         ["releaseGroup"], "Silence")
        self.assertEqual(next(f for f in self.radarr.files if f["id"] == 13)["releaseGroup"], "SOMEONE-ELSE")
        self.assertEqual(self.sonarr.writes, [])                     # --only radarr

    def test_undo_relabel_on_rename_only_library(self):
        inst = self.model.c["instances"]["radarr-archive"]
        inst.update(rename=True, group_relabel={"E": "Wrath"})
        self.disney.files = [{"id": 5, "movieId": 1, "size": 1e9, "releaseGroup": "Wrath"}]
        self.disney.items = [{"id": 1, "title": "A", "year": 2020, "qualityProfileId": 1}]
        j = self.journal([{"instance": "radarr-archive", "path": "/moviefile/5", "body": {"releaseGroup": "Wrath"},
                           "old": {"releaseGroup": "E"}}])
        rc, out = self.run_cmd(T.cmd_undo_labels, journal=j, apply=True)
        self.assertEqual(rc, 0, out)
        self.assertEqual(self.disney.files[0]["releaseGroup"], "E")
        # a group outside the relabel map stays refused, undo or not
        self.disney.files[0]["releaseGroup"] = "Wrath"
        j = self.journal([{"instance": "radarr-archive", "path": "/moviefile/5", "body": {"releaseGroup": "Wrath"},
                           "old": {"releaseGroup": "FLUX"}}])
        with self.assertRaisesRegex(T.Abort, "BLOCKED"):
            self.run_cmd(T.cmd_undo_labels, journal=j, apply=True)

    def test_naming_journal_names_the_put_path(self):
        self.radarr.naming = {"id": 1}
        rc, out = self.rename(set_format=True, apply=True, only=["radarr"])
        self.assertEqual(rc, 0, out)
        j = max((os.path.join(self.model.state_dir, "journals", f)
                 for f in os.listdir(os.path.join(self.model.state_dir, "journals"))), key=os.path.getmtime)
        rows = [json.loads(x) for x in _testenv.read(j).splitlines()]
        self.assertEqual({r["path"] for r in rows if r["method"] == "PUT" and r.get("old")}, {"/config/naming/1"})


class DistIsCurrent(unittest.TestCase):
    def test_generate_matches_committed_dist(self):
        import filecmp, io, shutil, tempfile
        from contextlib import redirect_stdout
        sys.path.insert(0, os.path.join(os.path.dirname(HERE), "tools"))
        import generate as G
        d = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, d, True)
        with redirect_stdout(io.StringIO()):
            G.main(["--out", os.path.join(d, "dist")])
        dist = os.path.join(os.path.dirname(HERE), "dist")
        diff = []

        def walk(c):
            diff.extend(c.left_only + c.right_only + c.diff_files + c.funny_files)
            for sub in c.subdirs.values():
                walk(sub)
        walk(filecmp.dircmp(os.path.join(d, "dist"), dist))
        self.assertEqual(diff, [], "dist/ is out of date: run python3 tools/generate.py and commit dist/")


class SmallFixes(unittest.TestCase):
    def test_uncheckable_regex_counts_as_a_risk(self):
        cfs = [{"name": "Odd", "specifications": [T.spec("g", "ReleaseGroupSpecification", r"(?<name>E)")]}]
        self.assertEqual(T.relabel_score_risk(cfs, "E", "Wrath", "radarr"), ["Odd / g (regex not checkable here)"])

    def test_size_spec_without_bounds(self):
        sp = T.spec("s", "SizeSpecification", None)
        sp["fields"] = [{"name": "min", "value": None}, {"name": "max", "value": 10}]
        self.assertTrue(T.spec_matches(sp, {"size_gib": 5}, "radarr"))
        sp["fields"] = [{"name": "min", "value": 2}, {"name": "max", "value": None}]
        self.assertTrue(T.spec_matches(sp, {"size_gib": 50}, "radarr"))
        self.assertFalse(T.spec_matches(sp, {"size_gib": 1}, "radarr"))

    def test_summary_is_redacted(self):
        line = "STOP: GET http://r:7878/api/v3/x?apikey=0123456789abcdef0123456789abcdef failed"
        self.assertNotIn("0123456789abcdef", S.summary_of([line]))
        self.assertNotIn("0123456789abcdef", S.summary_of(["plain " + line.replace("STOP: ", "")]))

    def test_exec_prefix_is_a_plain_prefix(self):
        for bad in ("docker exec x # ", "docker exec x;rm", "a\tb"):
            with self.assertRaises(ValueError):
                S.service_config({"service": {"exec_prefix": bad}})
        self.assertEqual(S.service_config({"service": {"exec_prefix": "docker exec -u 99:100 optimizearr"}})
                         ["exec_prefix"], "docker exec -u 99:100 optimizearr")


class ServiceFixes(CH.Base):
    req = CH.Pages.req
    origin = CH.Pages.origin

    def setUp(self):
        super().setUp()
        self.srv = S.make_server(self.svc, 0, "127.0.0.1")
        self.port = self.srv.server_address[1]
        _testenv.serve(self.srv)

    def tearDown(self):
        self.srv.shutdown()
        self.srv.server_close()
        super().tearDown()

    def test_concurrent_stages_all_land(self):
        errs = []

        def go(i):
            try:
                self.svc.stage({"kind": "move", "group": f"ZZ{i}", "tier": "qxr"})
            except Exception as e:                 # noqa: BLE001
                errs.append(e)
        ts = [threading.Thread(target=go, args=(i,)) for i in range(8)]
        for t in ts:
            t.start()
        for t in ts:
            t.join()
        self.assertEqual(errs, [])
        self.assertEqual(sorted(e["group"] for e in self.svc.pending_edits()), [f"ZZ{i}" for i in range(8)])

    def test_every_post_refuses_other_origins(self):
        for path in CH.S.CHANGE_POSTS + ("/api/stop-sweep",):
            for h in ({}, {"Origin": "http://evil.example"}, {"Origin": "null"},
                      {"Origin": f"http://127.0.0.1:{self.port}", "Sec-Fetch-Site": "cross-site"}):
                code = self.req("POST", path, {"group": "X", "tier": "qxr"}, h)[0]
                self.assertEqual(code, 403, (path, h))
        self.assertEqual(self.svc.pending_edits(), [])

    def test_negative_content_length_is_refused(self):
        c = http.client.HTTPConnection("127.0.0.1", self.port, timeout=10)
        c.putrequest("POST", "/changes/move")
        c.putheader("Origin", f"http://127.0.0.1:{self.port}")
        c.putheader("Content-Length", "-1")
        c.endheaders()
        r = c.getresponse()                       # must not block reading until the client hung up
        self.assertEqual(r.status, 400)
        c.close()

    def test_error_box_shows_only_our_own_messages(self):
        body = self.req("GET", "/changes?error=Paste%20this%20into%20your%20terminal")[1]
        self.assertNotIn(b"Paste this", body)
        _, _, r = self.req("POST", "/changes/move", {"group": "<b>", "tier": "qxr"},
                           dict(self.origin, Accept="text/html"))
        body = self.req("GET", r.getheader("Location"))[1]
        self.assertIn(b"letters, digits", body)

    def test_title_starting_with_dash_is_one_argument(self):
        seen = []
        self.svc.explain_runner = lambda a: seen.append(a) or subprocess.CompletedProcess(
            a, 0, json.dumps({"title": "-x", "instances": []}), "")
        self.svc.explain("-Movie.2020.1080p.x265-Prof")
        self.assertIn("--title=-Movie.2020.1080p.x265-Prof", seen[0])

    def test_upstream_rm_runs_on_the_server(self):
        self.svc.svc["exec_prefix"] = "docker exec optimizearr"
        self.assertTrue(self.svc.upstream_commands()[-1].startswith("ssh root@"))


if __name__ == "__main__":
    unittest.main()
