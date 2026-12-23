"""Changes from the page. Edits are staged in /config/pending, `plan` (read-only) runs against them, and the page
prints the one command that applies, promotes and verifies. Nothing here writes to an arr. Also: explain (the arr's
own /parse), the mismatch report, and the editable tiers copy. Run from the tool folder:
    python3 -m unittest discover -s tests -v"""
import http.client, json, os, shlex, shutil, subprocess, sys, unittest, urllib.parse
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.dirname(HERE))
import _testenv  # noqa: E402,F401  each test starts clean (tests/_testenv.py)
from _scripts import assert_scripts_ok  # noqa: E402  the page script contract (1.1.0)
import arrtool as T  # noqa: E402
import service as S  # noqa: E402
import test_container as C  # noqa: E402
import test_adversarial as RV  # noqa: E402


class Explain(RV.Base):
    def test_live_versus_expected(self):
        title = "Movie.2020.1080p.BluRay.x265-Prof"
        rc, out = self.run_cmd(T.cmd_explain, title=title, json=True)
        self.assertEqual(rc, 0, out)
        res = json.loads(out.strip().splitlines()[-1])
        self.assertEqual(res["title"], title)
        r = {x["instance"]: x for x in res["instances"]}["radarr"]
        self.assertEqual(r["parsed_group"], "Prof")
        self.assertIn("x265 Prof", r["expected"]["tier"])
        self.assertIsInstance(r["mismatch"], list)
        path, _, _ = self.plan()
        rc, out = self.run_cmd(T.cmd_apply, planfile=path, confirm_deletes=True)
        self.assertEqual(rc, 0, out)
        rc, out = self.run_cmd(T.cmd_explain, title=title, json=True)
        r = {x["instance"]: x for x in json.loads(out.strip().splitlines()[-1])["instances"]}["radarr"]
        self.assertEqual(r["mismatch"], [])
        self.assertEqual(sorted(r["live"]["formats"]), r["expected"]["formats"])
        writes = list(self.radarr.writes)
        rc, out = self.run_cmd(T.cmd_explain, title=title, json=False)
        self.assertEqual(rc, 0, out)
        self.assertEqual(self.radarr.writes, writes)                    # explain never writes

    def test_audit_writes_mismatch_report(self):
        rc, out = self.run_cmd(T.cmd_audit)
        self.assertEqual(rc, 0, out)
        with open(os.path.join(self.model.state_dir, "mismatches.json")) as fh:
            mm = json.load(fh)
        self.assertIn("radarr", mm["instances"])
        r = mm["instances"]["radarr"]
        self.assertEqual(set(r["counts"]) - set(T.MISMATCH_CAUSES), set())
        self.assertEqual(sum(r["counts"].values()), len(r["rows"]))

    def test_reencode_suspects(self):
        files = [{"title": "A", "codec": "x265", "group": "X", "name": "A.2020.1080p.BluRay.x264-X"},
                 {"title": "B", "codec": "x265", "group": "X", "name": "B.2020.1080p.BluRay.x265-X"},
                 {"title": "C", "codec": "x264", "group": "X", "name": "C.2020.1080p.BluRay.x264-X"}]
        r = T.mismatch_report("radarr", "radarr", [], files)
        self.assertEqual([x["title"] for x in r["reencode"]], ["A"])


class Base(C.ServiceBase):
    def setUp(self):
        super().setUp()
        self.svc = self.service({"drift": {"enabled": False}, "verify": {"enabled": False},
                                 "audit": {"enabled": False}, "groups-report": {"enabled": False}})
        self.svc.svc["exec_prefix"] = ""

    def live_cfg(self):
        with open(self.cpath) as fh:
            return json.load(fh)


class Staging(Base):
    def test_move_score_decision_write_pending_only(self):
        before = self.live_cfg()
        self.svc.stage({"kind": "move", "group": "ZZNEW", "tier": "qxr"})
        # only the move is staged, never a copy of the tier data
        self.assertEqual(sorted(self.svc.pending_files()), ["rank-moves.json"])
        with open(self.svc.pending_files()["rank-moves.json"]) as fh:
            # schema 1 (no library move): a version before 1.0.8 still reads it; written_by names the writer
            self.assertEqual(json.load(fh), {"schema": 1, "written_by": T.VERSION,
                                             "moves": {"ZZNEW": {"to": "qxr", "shipped": []}}})
        self.svc.stage({"kind": "score", "instance": "radarr", "key": "av1", "value": "-750"})
        self.svc.stage({"kind": "decision", "key": "require_x264_text", "enabled": "on"})
        self.assertEqual(sorted(self.svc.pending_files()), ["instances.json", "rank-moves.json"])
        with open(self.svc.pending_files()["instances.json"]) as fh:
            p = json.load(fh)
        self.assertEqual(p["instances"]["radarr"]["score_overrides"]["av1"], -750)
        self.assertIs(p["decisions"]["require_x264_text"]["enabled"], True)
        self.assertEqual(self.live_cfg(), before)                       # live config untouched
        self.assertFalse(os.path.exists(self.svc.tiers_copy))
        self.assertFalse(os.path.exists(self.svc.moves_path))
        self.assertEqual(len(self.svc.pending_edits()), 3)
        # same key replaces; removing the move leaves only instances.json
        self.svc.stage({"kind": "move", "group": "zznew", "tier": "t1"})
        self.assertEqual(len(self.svc.pending_edits()), 3)
        self.svc.unstage(0)
        self.svc.unstage(1)
        self.assertEqual(sorted(self.svc.pending_files()), ["instances.json"])
        self.assertEqual(self.runner.calls, [])                         # nothing ran

    def test_bad_input_refused(self):
        for e in ({"kind": "move", "group": "bad group!", "tier": "t1"},
                  {"kind": "move", "group": "NTb", "tier": "tier9"},
                  {"kind": "score", "instance": "radarr-4k", "key": "av1", "value": 1},     # protected
                  {"kind": "score", "instance": "radarr", "key": "nope", "value": 1},
                  {"kind": "score", "instance": "radarr", "key": "av1", "value": "abc"},
                  {"kind": "score", "instance": "radarr", "key": "av1", "value": 999999},
                  {"kind": "decision", "key": "naming", "enabled": "on"},
                  {"kind": "rm", "path": "/"}):
            with self.assertRaises(ValueError, msg=e):
                self.svc.stage(e)
        self.assertFalse(os.path.exists(self.svc.pending_dir))

    def test_no_op_change_discards(self):
        self.svc.stage({"kind": "decision", "key": "require_x264_text", "enabled": "off"})   # already off
        self.assertEqual(self.svc.pending_edits(), [])
        self.assertFalse(os.path.exists(self.svc.pending_dir))

    def test_change_that_does_not_build_is_refused(self):
        with mock.patch.object(T.Builder, "build", side_effect=T.Abort("boom")):
            with self.assertRaises(ValueError):
                self.svc.stage({"kind": "move", "group": "ZZNEW", "tier": "qxr"})
        self.assertEqual(self.svc.pending_edits(), [])


class PlanAndCommand(Base):
    def fake_plan(self, lines):
        def run(name, args, log, should_abort=lambda: False):
            self.runner.calls.append((name, args))
            log.write("\n".join(lines) + "\n")
            return 0, lines
        self.runner.run = run

    def plan_file(self):
        pf = os.path.join(self.cfg["state_dir"], "plan-1.json")
        os.makedirs(self.cfg["state_dir"], exist_ok=True)
        with open(pf, "w") as fh:
            fh.write("{}")
        return pf

    def test_plan_runs_against_pending_and_command_promotes(self):
        self.svc.stage({"kind": "move", "group": "ZZNEW", "tier": "qxr"})
        self.svc.stage({"kind": "decision", "key": "require_x264_text", "enabled": "on"})
        pf = self.plan_file()
        self.fake_plan(["3 change(s) planned", f"plan file: {pf}", f"apply with: arrtool.py apply {pf}"])
        self.assertIsNone(self.svc.apply_command())
        self.svc.queue_plan()
        self.svc.queue_plan()                                           # once
        self.svc.tick()
        (name, args), = self.runner.calls
        # the plan reads a copy of the staged files made for it, and the command promotes that same copy
        snap = os.path.join(self.cfg["state_dir"], "planned", os.listdir(os.path.join(self.cfg["state_dir"], "planned"))[0])
        pend = {n: os.path.join(snap, n) for n in ("instances.json", "rank-moves.json")}
        for n, p in pend.items():
            self.assertEqual(_testenv.read(p), _testenv.read(self.svc.pending_files()[n]))
        # the image's tiers, with the planned rank moves beside the planned config (arrtool reads them from there)
        # and the live saved keys by their path (1.1.3: the copy's folder has none)
        self.assertEqual(args, ["--config", pend["instances.json"], "--overlay", self.svc.overlay_path,
                                "--data", S.IMAGE_TIERS, "--secrets", self.svc.secrets_path, "plan"])
        cmd = self.svc.apply_command()
        self.assertIn(f"apply {pf}", cmd)
        self.assertNotIn("--confirm-deletes", cmd)
        self.assertIn(f"cp {pend['rank-moves.json']} {self.svc.moves_path}", cmd)
        self.assertIn(f"cp {pend['instances.json']} {self.cpath}", cmd)
        self.assertNotIn(self.svc.tiers_copy, cmd)
        verify = cmd.split(" && ")[-1]
        self.assertTrue(verify.endswith("verify"), cmd)
        self.assertIn(f"--config {self.cpath}", verify)
        self.assertNotIn("--data", verify)
        self.assertEqual(shlex.split(cmd)[0], sys.executable)      # outside a container: the Python this page runs on
        st = self.svc.changes_status()
        self.assertEqual(st["plan"]["changes"], "3 change(s) planned")
        self.assertFalse(st["plan"]["stale"])
        # change the staged edit -> the command goes away until plan runs again
        self.svc.stage({"kind": "move", "group": "ZZNEW", "tier": "sev"})
        self.assertIsNone(self.svc.apply_command())
        self.assertTrue(self.svc.changes_status()["plan"]["stale"])
        # and the planned copy still holds what was planned (qxr), not the newer staged sev
        self.assertEqual(_testenv.load_json(pend["rank-moves.json"])["moves"]["ZZNEW"]["to"], "qxr")

    def test_confirm_deletes_failed_plan_and_docker_prefix(self):
        pf = self.plan_file()
        self.fake_plan([f"plan file: {pf}", f"apply with: arrtool.py apply {pf} --confirm-deletes"])
        self.svc.run_plan()                                             # nothing staged: the live files
        cmd = self.svc.apply_command()
        self.assertIn("--confirm-deletes", cmd)
        self.assertNotIn("cp ", cmd)
        self.svc.svc["exec_prefix"] = "docker exec -u 99:100 optimizearr"
        cmd = self.svc.apply_command()
        self.assertTrue(cmd.startswith("docker exec -u 99:100 optimizearr sh -c '"), cmd)
        self.assertEqual(shlex.split(shlex.split(cmd)[-1])[0], "python3")      # the container's own Python
        self.runner.run = lambda *a, **k: (1, ["STOP: no"])
        self.svc.run_plan()
        self.assertIsNone(self.svc.apply_command())
        os.remove(pf)
        self.assertIsNone(self.svc.apply_command())

    def test_promotion_clears_pending_and_reloads(self):
        self.svc.stage({"kind": "decision", "key": "require_x264_text", "enabled": "on"})
        self.svc.stage({"kind": "move", "group": "ZZNEW", "tier": "qxr"})
        files = self.svc.pending_files()
        shutil.copy(files["rank-moves.json"], self.svc.moves_path)     # what the generated command does
        shutil.copy(files["instances.json"], self.cpath)
        os.utime(self.cpath, (1, 1))
        self.svc.tick()
        self.assertFalse(os.path.exists(self.svc.pending_dir))
        self.assertIs(self.svc.cfg["decisions"]["require_x264_text"]["enabled"], True)
        self.assertEqual(self.svc.data_path, S.IMAGE_TIERS)                # the image's tiers stay the base
        self.assertNotIn("--data", self.svc.flags())
        self.assertIn("ZZNEW", self.svc.load_model().d["x265_tiers"]["qxr"]["names"])


class TiersCopy(Base):
    def test_diff_and_upstream_commands(self):
        self.assertIsNone(self.svc.tiers_diff())
        self.assertIsNone(self.svc.changes_status()["upstream"])
        shutil.copy(S.IMAGE_TIERS, self.svc.tiers_copy)
        self.assertEqual(self.svc.tiers_diff(), [])
        with open(S.IMAGE_TIERS) as fh:
            d = json.load(fh)
        d = T.apply_moves(d, [("NTb", "t3"), ("ZZNEW", "qxr")])
        with open(self.svc.tiers_copy, "w") as fh:
            json.dump(d, fh)
        diff = {x["group"]: x for x in self.svc.tiers_diff()}
        self.assertEqual(set(diff), {"NTb", "ZZNEW"})
        self.assertEqual(diff["ZZNEW"]["image"], [])
        up = self.svc.changes_status()["upstream"]
        self.assertEqual(up[0], f"cp {self.svc.tiers_copy} data/tiers.json")
        self.svc.svc["exec_prefix"] = "docker exec -u 99:100 optimizearr"
        self.svc.cfg["connection"] = {"host": "192.168.1.10"}
        up = self.svc.upstream_commands()
        self.assertEqual(up[0], f"ssh root@192.168.1.10 'docker exec -u 99:100 optimizearr cat "
                                f"{self.svc.tiers_copy}' > data/tiers.json")
        self.assertTrue(any(x.startswith("git add data/tiers.json") for x in up))


class ConfigReloadAndUnblock(Base):
    def test_reload_and_unblock(self):
        cfg = self.live_cfg()
        cfg["service"]["allowed_hosts"] = ["tower.local"]
        with open(self.cpath, "w") as fh:
            json.dump(cfg, fh)
        os.utime(self.cpath, (5, 5))
        self.svc.tick()
        self.assertIn("tower.local", self.svc.allowed_hosts)
        self.svc._block("verify failed")
        self.assertEqual(self.svc.sweep["blocked"], "verify failed")
        self.svc.sweep["enabled"] = True
        self.svc.sweep["blocked_verified"] = 0
        os.makedirs(self.cfg["state_dir"], exist_ok=True)
        with open(os.path.join(self.cfg["state_dir"], "verified.json"), "w") as fh:
            fh.write("{}")
        self.svc._sweep_maybe_start(self.clock())
        self.assertIsNone(self.svc.sweep["blocked"])

    def test_explain_validation_and_subprocess(self):
        for bad in ("", "x" * 301, "a\nb"):
            with self.assertRaises(ValueError):
                self.svc.explain(bad)
        with self.assertRaises(ValueError):
            self.svc.explain("Movie.2020.1080p-X", "nope")
        seen = []
        self.svc.explain_runner = lambda a: seen.append(a) or subprocess.CompletedProcess(
            a, 0, '{"title": "t", "instances": []}\n', "")
        self.assertEqual(self.svc.explain("Movie.2020.1080p-X", "radarr")["instances"], [])
        self.assertIn("explain", seen[0])
        self.assertEqual(seen[0][-2:], ["--only", "radarr"])
        self.svc.explain_runner = lambda a: subprocess.CompletedProcess(
            a, 2, "", "STOP: radarr: 401 apikey=0123456789abcdef0123456789abcdef\n")
        with self.assertRaises(RuntimeError) as cm:
            self.svc.explain("Movie.2020.1080p-X")
        self.assertNotIn("0123456789abcdef", str(cm.exception))
        self.svc.explain_lock.acquire()
        try:
            with self.assertRaises(BlockingIOError):
                self.svc.explain("Movie.2020.1080p-X")
        finally:
            self.svc.explain_lock.release()


class Pages(Base):
    def setUp(self):
        super().setUp()
        self.srv = S.make_server(self.svc, 0, "127.0.0.1")
        self.port = self.srv.server_address[1]
        _testenv.serve(self.srv)

    def tearDown(self):
        self.srv.shutdown()
        self.srv.server_close()
        super().tearDown()

    def req(self, method, path, body=None, headers=None):
        c = http.client.HTTPConnection("127.0.0.1", self.port, timeout=10)
        h = dict(headers or {})
        if body is not None:
            body = urllib.parse.urlencode(body)
            h["Content-Type"] = "application/x-www-form-urlencoded"
        c.request(method, path, body=body, headers=h)
        r = c.getresponse()
        out = r.read()
        c.close()
        return r.status, out, r

    @property
    def origin(self):
        return {"Origin": f"http://127.0.0.1:{self.port}"}

    def test_stage_through_forms(self):
        code, body, _ = self.req("GET", "/changes")
        self.assertEqual(code, 200)
        self.assertIn(b"Nothing staged", body)
        assert_scripts_ok(self, body)
        code, _, r = self.req("POST", "/changes/move", {"group": "ZZNEW", "tier": "qxr"},
                              dict(self.origin, Accept="text/html"))
        # the result lands in step 1 (the staged list), a refusal back at Add a change: each where it was pressed
        self.assertEqual(code, 303)
        self.assertRegex(r.getheader("Location"), r"^/changes\?at=staged&msg=[0-9a-f]{12}#staged\Z")
        code, body, _ = self.req("GET", r.getheader("Location").split("#")[0])
        # staged is not applied: step 1 keeps its plain number, never a tick or "(done)"
        self.assertIn(b"<span class=stn aria-hidden=true>1</span><span class=sr>1. </span>Staged change "
                      b"<span class=mut>(1)</span></h2><section class=ok id=msg", body)
        self.assertIn("Staged: move ZZNEW to".encode(), body)
        code, _, r = self.req("POST", "/changes/move", {"group": "<b>", "tier": "qxr"},
                              dict(self.origin, Accept="text/html"))
        self.assertEqual(code, 303)
        self.assertRegex(r.getheader("Location"), r"^/changes\?at=add&error=[0-9a-f]{12}#add\Z")
        body = self.req("GET", r.getheader("Location").split("#")[0])[1]
        self.assertIn(b"<div id=add class=addc><h3>Add a change</h3><section class=bad id=msg role=alert", body)
        self.assertEqual(body.count(b"role=alert"), 1)
        self.assertEqual(self.req("POST", "/changes/score", {"instance": "radarr", "key": "av1", "value": "x"},
                                  self.origin)[0], 400)
        code, body, _ = self.req("GET", "/changes")
        self.assertIn(b"ZZNEW", body)
        self.assertIn(b"Run plan", body)
        st = json.loads(self.req("GET", "/api/changes")[1])
        self.assertEqual(st["edits"], [{"kind": "move", "group": "ZZNEW", "tier": "qxr"}])
        self.assertIn("radarr", st["choices"]["libraries"])
        self.assertEqual(self.req("POST", "/changes/plan", {}, self.origin)[0], 200)
        self.assertEqual(self.svc.queue, ["plan"])
        # Discard asks first: without confirmed=1 nothing goes (a script gets 400, a browser the confirm page)
        self.assertEqual(self.req("POST", "/changes/discard", {}, self.origin)[0], 400)
        self.assertTrue(os.path.exists(self.svc.pending_dir))
        self.assertEqual(self.req("POST", "/changes/discard", {"confirmed": "1"}, self.origin)[0], 200)
        self.assertFalse(os.path.exists(self.svc.pending_dir))
        self.assertEqual(self.radarr_writes(), [])

    def radarr_writes(self):
        return [c for c in self.runner.calls if c not in ("plan",)]

    def test_posts_need_origin_and_known_host(self):
        self.assertEqual(self.req("POST", "/changes/move", {"group": "ZZNEW", "tier": "qxr"})[0], 403)
        self.assertEqual(self.req("POST", "/changes/move", {"group": "ZZNEW", "tier": "qxr"},
                                  {"Origin": "http://evil.example"})[0], 403)
        self.assertEqual(self.req("POST", "/changes/move", {"group": "ZZNEW", "tier": "qxr"},
                                  dict(self.origin, Host="evil.example"))[0], 421)
        self.assertEqual(self.req("POST", "/changes/apply", {}, self.origin)[0], 400)      # no login: no Apply
        self.assertNotIn("apply", self.svc.queue)
        self.assertEqual(self.req("POST", "/changes/move", {"group": "x" * 5000}, self.origin)[0], 400)
        self.assertFalse(os.path.exists(self.svc.pending_dir))

    def test_explain_and_mismatch_pages(self):
        self.assertIn(b"Release name", self.req("GET", "/explain")[1])
        self.assertEqual(self.req("GET", "/api/explain?title=")[0], 400)
        self.svc.explain_runner = lambda a: subprocess.CompletedProcess(a, 0, json.dumps({"title": "t", "instances": [
            {"instance": "radarr", "app": "radarr", "parsed_group": "<i>Prof</i>",
             "live": {"formats": ["x265 Prof"], "score": 5200},
             "expected": {"formats": ["x265 Prof"], "score": 5200, "tier": "x265 Prof", "scores": {"x265 Prof": 5200}},
             "mismatch": []}]}) + "\n", "")
        code, body, _ = self.req("GET", "/explain?title=Movie.2020.1080p.x265-Prof&instance=radarr")
        self.assertEqual(code, 200)
        self.assertIn(b"&lt;i&gt;Prof", body)
        self.assertIn(b"+5,200", body)
        self.assertIn(b"No mis-scored files report yet", self.req("GET", "/mismatches")[1])
        os.makedirs(self.cfg["state_dir"], exist_ok=True)
        with open(os.path.join(self.cfg["state_dir"], "mismatches.json"), "w") as fh:
            json.dump({"at": "2026-12-04T04:00:00", "instances": {"radarr": {
                "app": "radarr", "counts": {"scores_as_x264": 1}, "reencode_suspects": 0, "reencode": [],
                "rows": [{"cause": "scores_as_x264", "title": "Fast Five", "season": None, "group": "Prof",
                          "tier": "x265 Prof", "name": "Fast Five (2011).mkv"}]}}}, fh)
        code, body, _ = self.req("GET", "/mismatches")
        self.assertIn(b"Fast Five", body)
        self.assertIn(b"<a href='/naming'>Naming fix</a> sets the naming format", body)  # the page has the buttons
        self.assertIn(b"repair-names --only radarr", body)                                  # only what has none
        self.assertNotIn(b"--pilot=", body)
        self.assertEqual(json.loads(self.req("GET", "/api/mismatches")[1])["instances"]["radarr"]["counts"],
                         {"scores_as_x264": 1})

    def test_nav_and_pending_banner(self):
        self.svc.stage({"kind": "move", "group": "ZZNEW", "tier": "qxr"})
        body = self.req("GET", "/")[1]
        # the sidebar's count opens Changes at the top, where the step strip names the step and its button (R2-D)
        self.assertIn(b"<a href='/changes'>Changes to apply <span class='n warn'", body)
        self.assertIn(b"<b>Plan and apply</b> the 1 staged change", body)  # Status' last step
        self.assertIn(b"Run the library audit", self.req("GET", "/what-if?group=ZZNEW&tier=qxr")[1])
        self.assertIn(b"action='/what-if'", self.req("GET", "/what-if")[1])


if __name__ == "__main__":
    unittest.main()
