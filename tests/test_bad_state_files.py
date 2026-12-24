"""State and config files of another shape never take a page down. A pending.json of
the wrong shape (pages and Discard work), config sections the check refuses (null, a list, "x", 5) with the pages
still showing the refusal, the day-one estimate made in the job thread (never on a page load), history times in any
ISO or number form, verified.json and report files of another shape, bidi controls shown as markers, "size unknown"
for a missing size, a full disk named on the failure page, and plan refusing when no library could be read.
Offline: the screenshot demo and local files only. Run: python3 -m unittest discover -s tests -v"""
import copy
import html
import errno
import gzip
import http.server
import json
import os
import re
import shutil
import sys
import time
import tempfile
import threading
import types
import unittest
import urllib.error
import urllib.parse
import urllib.request
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.dirname(HERE))
sys.path.insert(0, os.path.join(os.path.dirname(HERE), "docs", "screenshots"))
import _testenv  # noqa: E402,F401  each test starts clean (tests/_testenv.py)
import make as M  # noqa: E402  the demo: made-up libraries in a temp folder, no arr, no network
import service as S  # noqa: E402
import arrtool as T  # noqa: E402

ROOT = os.path.dirname(HERE)


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *a, **k):
        return None


class Pages:
    """GET and POST against a served service, redirects not followed"""
    def get(self, path, accept="text/html"):
        req = urllib.request.Request(f"http://127.0.0.1:{self.port}{path}", headers={"Accept": accept})
        try:
            r = urllib.request.build_opener(NoRedirect).open(req, timeout=60)
            return r.status, r.headers, r.read().decode()
        except urllib.error.HTTPError as e:
            return e.code, e.headers, e.read().decode(errors="replace")

    def post(self, path, fields, accept="text/html"):
        req = urllib.request.Request(f"http://127.0.0.1:{self.port}{path}", data=urllib.parse.urlencode(fields).encode(),
                                     headers={"Accept": accept, "Origin": f"http://127.0.0.1:{self.port}",
                                              "Content-Type": "application/x-www-form-urlencoded"})
        try:
            r = urllib.request.build_opener(NoRedirect).open(req, timeout=60)
            return r.status, r.headers, r.read().decode()
        except urllib.error.HTTPError as e:
            return e.code, e.headers, e.read().decode(errors="replace")

    def assert_ok(self, paths):
        bad = [(p, st) for p in paths for st in [self.get(p)[0]] if st != 200]
        self.assertEqual(bad, [])


class Demo(unittest.TestCase, Pages):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.svc = M.build(self.tmp)
        self.svc.page_cache = True      # as the running service has it (main())
        srv = M.serve(self.svc, 0)
        _testenv.serve(srv)
        self.addCleanup(srv.server_close)
        self.addCleanup(srv.shutdown)
        self.port = srv.server_address[1]
        self.sd = self.svc.state_dir

    def write(self, name, text):
        p = os.path.join(self.sd, name)
        os.makedirs(os.path.dirname(p), exist_ok=True)
        data = text.encode()
        with open(p, "wb") as fh:
            fh.write(gzip.compress(data) if name.endswith(".gz") else data)
        return p


# ---------------------------------------------------------------- pending.json of another shape
class PendingShapes(Demo):
    BAD = ["[]", '"x"', "5", '{"edits": "abc"}', '{"edits": {"a": 1}}', '{"edits": [1, null, "x"]}',
           '{"edits": [{}]}', '{"edits": [{"kind": null, "op": 5}]}', '{"edits": [{"kind": "decision"}]}',
           '{"edits": [{"kind": "move", "group": 5}]}']

    def test_pages_and_discard_survive_every_shape(self):
        p = os.path.join(self.svc.pending_dir, "pending.json")
        for v in self.BAD:
            with self.subTest(v=v):
                os.makedirs(os.path.dirname(p), exist_ok=True)
                with open(p, "w") as fh:
                    fh.write(v)
                self.assert_ok(["/", "/fix", "/changes", "/settings", "/ladder?tab=groups", "/system/tasks", "/api/status",
                                "/api/changes"])
                st, _, body = self.post("/changes/discard", {})         # the confirm page (or "nothing is staged")
                self.assertIn(st, (200, 303), body[:300])
                st, _, _ = self.post("/changes/discard", {"confirmed": "1"})
                self.assertEqual(st, 303)
                self.assertFalse(os.path.exists(p))                      # Discard recovers it
                self.assertEqual(self.get("/")[0], 200)

    def test_pending_edits_keeps_only_readable_edits(self):
        p = os.path.join(self.svc.pending_dir, "pending.json")
        os.makedirs(os.path.dirname(p), exist_ok=True)
        with open(p, "w") as fh:
            json.dump({"edits": [1, None, {}, {"kind": 5}, {"kind": "move", "group": "A", "tier": "t2"}]}, fh)
        self.assertEqual(self.svc.pending_edits(), [{"kind": "move", "group": "A", "tier": "t2"}])

    def test_describe_edit_falls_back_to_the_raw_edit(self):
        self.assertIn("decision (not readable by this version)", S.describe_edit({"kind": "decision"}))
        self.assertIn('"score"', S.describe_edit({"kind": "score"}))
        self.assertEqual(S.describe_edit({"kind": "decision", "key": "require_x264_text", "enabled": True})[:8],
                         "Turn on:")


# ---------------------------------------------------------------- the Stage message names this request's edit
class StageMessage(Demo):
    def test_the_message_names_the_edit_this_request_built(self):
        mine = {"kind": "move", "group": "GRP02", "tier": "t2"}
        other = {"kind": "move", "group": "GRP27", "tier": "t2"}
        with mock.patch.object(self.svc, "stage", return_value=[mine, other]):   # another click's edit is last
            st, hd, _ = self.post("/changes/move", {"group": "GRP02", "tier": "t2"})
        self.assertEqual(st, 303)
        body = self.get(hd["Location"].split("#")[0])[2]
        self.assertIn("Staged: move GRP02", body)
        self.assertNotIn("Staged: move GRP27", body)


# ---------------------------------------------------------------- config sections of another shape
class ConfigShapes(unittest.TestCase, Pages):
    def service(self, key, value):
        tmp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, tmp, True)
        with open(os.path.join(ROOT, "config", "instances.example.json")) as fh:
            c = json.load(fh)
        c["state_dir"] = os.path.join(tmp, "state")
        c[key] = value
        for i in (c["instances"] or {}).values():
            i["url"] = "http://127.0.0.1:1"
        path = os.path.join(tmp, "instances.json")
        with open(path, "w") as fh:
            json.dump(c, fh)
        svc = S.Service(path, runner=M.DemoRunner(None), notifier=lambda *a, **k: None)
        svc.runner.svc = svc
        svc._post_target = lambda *a, **k: None
        svc.update_check = lambda *a, **k: None
        svc.check_live_config()
        srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), type("H", (M.DemoHandler,), {"service": svc}))
        _testenv.serve(srv)
        self.addCleanup(srv.server_close)
        self.addCleanup(srv.shutdown)
        self.port = srv.server_address[1]
        return svc, path

    def test_the_check_refuses_a_section_that_is_not_an_object(self):
        for key, value in (("decisions", None), ("decisions", []), ("decisions", "x"), ("ladders", 5),
                           ("leaving_soon", "x"), ("fleet", 5), ("prowlarr", []), ("instances", None)):
            with self.subTest(key=key, value=value):
                svc, path = self.service(key, value)
                self.assertIsNotNone(svc.config_refused)
                self.assertIn(f'"{key}" must be', svc.config_refused)
                with self.assertRaises(T.Abort):
                    T.Model(config_path=path, need_overlay=False)

    def test_pages_show_the_refusal(self):
        for key, value in (("decisions", None), ("decisions", "x"), ("ladders", 5), ("leaving_soon", "x")):
            with self.subTest(key=key, value=value):
                self.service(key, value)
                self.assert_ok(["/", "/settings?tab=general", "/settings", "/leaving-soon", "/ladder?tab=groups",
                                "/trends", "/system/tasks", "/system/about", "/search", "/setup", "/api/status"])
                self.assertIn("must be an object", self.get("/")[2])
                self.assertIn(S.CFG_FILE_LEAD, html.unescape(self.get("/changes")[2]))   # its worded refusal

    def test_a_null_decisions_reads_as_none(self):
        m = types.SimpleNamespace(c={"decisions": None})
        self.assertEqual(T.Model.dec.fget(m), {})

    def test_cfg_view_leaves_good_sections_and_the_file_alone(self):
        good = {"schema": 1, "state_dir": "/x", "decisions": {"a": 1}, "instances": {}}
        self.assertIs(S.cfg_view(good), good)
        bad = {"schema": 1, "decisions": None, "ladders": 5, "_note": "x", "unknown": 3}
        self.assertEqual(S.cfg_view(bad), {"schema": 1, "decisions": {}, "ladders": {}, "_note": "x", "unknown": 3})
        self.assertIsNone(bad["decisions"])                                # the dict read is not changed
        several = {"bazarr": [{"name": "a"}]}                              # a list of servers is allowed there
        self.assertIs(S.cfg_view(several), several)

    def test_leaving_soon_conf_reads_a_wrong_block_as_none(self):
        m = types.SimpleNamespace(c={"leaving_soon": "x", "instances": {}})
        self.assertEqual(T.leaving_soon_conf(m)["libraries"], {})


# ---------------------------------------------------------------- the estimate: made in the job thread only
class EstimateInTheBackground(Demo):
    def test_a_page_load_never_computes_it(self):
        self.svc.simulate_cache = None
        try:
            os.remove(os.path.join(self.sd, S.Service.SIMULATE_FILE))
        except OSError:
            pass
        with mock.patch.object(T, "day_one_estimate", side_effect=AssertionError("computed on a page load")):
            st, _, body = self.get("/changes")
            self.assertEqual(st, 200)
            self.assertIn("Not made yet", body)
            self.assertEqual(self.get("/ladder?tab=groups")[0], 200)
            self.assertEqual(self.svc.simulate(), {"pending": True})

    def test_the_plan_job_makes_it_and_a_restart_reads_it_back(self):
        pr = self.svc.plan_result
        lines = [f"plan file: {pr['file']}", "0 change(s) planned"]
        with mock.patch.object(self.svc, "_run_limited", return_value=(0, lines)), \
                mock.patch.object(T, "day_one_estimate", return_value={"notes": [], "instances": {}, "x": 1}) as d:
            self.assertEqual(self.svc.run_plan(), 0)
        self.assertEqual(d.call_count, 1)
        self.assertEqual(self.svc.simulate()["x"], 1)
        self.svc.simulate_cache = None                                      # as after a restart: the file is read
        self.assertEqual(self.svc.simulate()["x"], 1)
        with mock.patch.object(T, "day_one_estimate", side_effect=AssertionError("computed on a page load")):
            self.assertEqual(self.get("/changes")[0], 200)

    def test_an_error_in_the_estimate_is_kept_as_words(self):
        with mock.patch.object(T, "day_one_estimate", side_effect=RuntimeError("odd")):
            self.assertEqual(self.svc.compute_simulate(), {"error": "odd"})
        self.assertIn("No estimate: odd", self.get("/changes")[2])

    def test_the_real_runner_makes_it_in_an_arrtool_run_of_its_own(self):
        """1.1.2 (60): never in the page's process (it held Python's lock for minutes on a big library), and in a
        thread of its own, so the plan or audit that asked doesn't wait on it either"""
        real = S.Runner([sys.executable, S.ARRTOOL])
        old = self.svc.runner
        self.svc.runner = real
        try:
            # the files the plan was made from, as the run reads them (1.1.3: the plan's own formats count too)
            pr = self.svc.plan_result
            want = T.day_one_estimate(T.Model(data_path=pr.get("data") or self.svc.data_path,
                                              config_path=pr.get("config") or self.svc.config_path,
                                              overlay_path=pr.get("overlay") or self.svc.overlay_path,
                                              moves_path=pr.get("moves") or self.svc.moves_path),
                                      self.sd, self.svc.plan_result["file"], use_cache=False)
            with mock.patch.object(T, "day_one_estimate", side_effect=AssertionError("in the page's process")):
                self.svc.simulate_cache = None
                self.assertIsNone(self.svc.compute_simulate_later())       # returns at once
                self.assertIsNone(self.svc.compute_simulate_later())       # asked again while it runs: once more
                for _ in range(600):
                    with self.svc.simulate_state_lock:
                        if not self.svc.simulate_running:
                            break
                    time.sleep(0.1)
                est = self.svc.simulate()
        finally:
            self.svc.runner = old
        self.assertNotIn("error", est)
        self.assertEqual(est["instances"], want["instances"])
        self.assertFalse(os.path.exists(os.path.join(self.sd, S.Service.SIMULATE_NEXT)))

    def test_a_failed_arrtool_run_is_kept_as_words(self):
        fake = S.Runner([sys.executable, "-c", "import sys; print('boom'); sys.exit(3)"])
        old = self.svc.runner
        self.svc.runner = fake
        try:
            est = self.svc.compute_simulate()
        finally:
            self.svc.runner = old
        self.assertIn("exit 3", est["error"])
        self.assertIn("boom", est["error"])

    def test_a_snapshot_of_another_shape_still_estimates(self):
        for snap in ("[]", '"x"', '{"instances": {"radarr": {"files": 5}}}',
                     '{"instances": {"radarr": {"files": [{"name": true, "size": 5}, {"name": 3, "size": 1}]}}}'):
            with self.subTest(snap=snap):
                self.write("snapshot-files.json.gz", snap)
                est = self.svc.compute_simulate()
                self.assertIsInstance(est, dict)
                self.assertNotIn("error", est)
                self.assertEqual(self.get("/changes")[0], 200)


# ---------------------------------------------------------------- history times and numbers
class HistoryShapes(Demo):
    URLS = ["/", "/trends", "/system/tasks", "/system/about", "/report/weekly", "/api/summary", "/metrics"]

    def history_file(self):
        hd = os.path.join(self.sd, "history")
        return os.path.join(hd, sorted(os.listdir(hd))[-1])

    def test_any_iso_or_number_time_and_odd_numbers(self):
        p = self.history_file()
        with open(p) as fh:
            orig = fh.read()
        last = json.loads(orig.splitlines()[-1])
        for at in (last["at"] + "Z", last["at"] + "+00:00", last["at"] + "-05:00", last["at"][:10], 5, 1.7e9,
                   last["at"].replace("T", " "), None, [1], True):
            for extra in ({}, {"codec": {"x265": "a", "x264": 3}}, {"codec": 5, "files": "x", "cutoff_unmet": [1]},
                          {"misscored": {"a": 1}, "free_bytes": "big"}):
                with self.subTest(at=at, extra=extra):
                    with open(p, "w") as fh:
                        fh.write(orig + json.dumps(dict(last, at=at, **extra)) + "\n")
                    self.assert_ok(self.URLS)

    def test_parse_iso(self):
        import datetime
        # zoned times come back as this machine's local time, so compare with the same instant in local time (the
        # test passes on any TZ, not only UTC)
        utc = datetime.timezone.utc
        local = datetime.datetime(2026, 12, 10, 4, 7, tzinfo=utc).astimezone().replace(tzinfo=None)
        self.assertEqual(S.parse_iso("2026-12-10T04:07:00"), datetime.datetime(2026, 12, 10, 4, 7))
        self.assertEqual(S.parse_iso("2026-12-10T04:07:00Z"), local)
        self.assertEqual(S.parse_iso("2026-12-10T06:07:00+02:00"), local)
        self.assertIsNone(S.parse_iso("2026-12-10T06:07:00+02:00").tzinfo)
        self.assertEqual(S.parse_iso(0), datetime.datetime(1970, 1, 1, tzinfo=utc).astimezone().replace(tzinfo=None))
        for bad in (None, "", "x", [], {}, True, 10 ** 30):
            self.assertIsNone(S.parse_iso(bad))

    def test_x265_share_counts_numbers_only(self):
        self.assertIsNone(S.x265_share({"codec": {"x265": "a"}}))
        self.assertEqual(S.x265_share({"codec": {"x265": "a", "x264": 4}}), 0.0)
        self.assertEqual(S.x265_share({"codec": {"x265": 1, "x264": 3, "z": True}}), 25.0)


# ---------------------------------------------------------------- verified.json and report shapes
class ReportShapes(Demo):
    def test_verified_json_of_another_shape(self):
        for v in ("null", "[]", '"x"', "5"):
            with self.subTest(v=v):
                self.write("verified.json", v)
                self.assert_ok(["/", "/api/status", "/search", "/setup", "/system/about", "/trends", "/system/tasks",
                                "/api/summary", "/metrics"])
                self.assertEqual(self.svc.read_verified(), {})

    def test_report_files_of_another_inner_shape(self):
        fix = ["/fix", "/fix?tab=storage", "/fix/review?area=storage&i=0", "/api/fix", "/report/weekly"]
        cases = [
            ("mismatches.json", '"x"', fix + ["/mismatches"]),
            ("mismatches.json", "5", fix + ["/mismatches"]),
            ("groups-report.json", '"x"', fix + ["/ladder?tab=groups"]),
            ("groups-report.json", '{"groups": 5}', fix + ["/ladder?tab=groups"]),
            ("snapshot-files.json.gz", '"x"', fix + ["/changes"]),
            ("snapshot-files.json.gz", "[]", fix + ["/changes"]),
            ("snapshot-files.json.gz", '{"instances": {"radarr": {"files": 1.5}, "sonarr": 3}}', fix),
            ("storage-files.json.gz", '{"at": "x", "files": [{"lib": ["a"], "size": 1}, {"lib": {"a": 1}}, '
             '{"lib": "radarr", "item": 1, "title": "T", "size": 5e9, "hours": 2, "gbh": 2.5, "res": 1080, '
             '"hdr": true, "audio": 1.5}]}',
             ["/storage", "/storage?show=holdouts", "/storage/export?fmt=csv"]),
            ("fleet.json", '{"instances": {}, "download_clients": 1.5, "clients_down": 2}',
             ["/", "/apps", "/trends", "/system/tasks", "/search"]),
            ("upgrades.json", '{"instances": {"radarr": {"recent": 1.5, "space": {"30": 5}}}}',
             ["/api/summary", "/metrics"]),
            ("import-proposal.json", None, ["/settings?tab=import"]),
        ]
        for name, text, urls in cases:
            if text is None:
                p = os.path.join(self.sd, name)
                if not os.path.exists(p):
                    continue
                with open(p) as fh:
                    d = json.load(fh)
                r = d.get("result") if isinstance(d.get("result"), dict) else {}
                d["result"] = dict(r, blockers=True, warnings=5, mapped=[1, True], unmapped={"a": 1},
                                   proposal={"blocks": 5, "instances": []})
                text = json.dumps(d)
            with self.subTest(name=name, text=text[:60]):
                self.write(name, text)
                self.assert_ok(urls)

    def test_storage_duplicates_with_odd_instances(self):
        p = os.path.join(self.sd, "storage-audit.json")
        with open(p) as fh:
            d = json.load(fh)
        fs = d.get("fs") if isinstance(d.get("fs"), dict) else {}
        for k, rows in fs.items():
            if isinstance(rows, list):
                for r in rows:
                    if isinstance(r, dict):
                        r.pop("instance", None)
                        r["instances"] = [True, 3]
        with open(p, "w") as fh:
            json.dump(d, fh)
        self.assert_ok(["/fix", "/fix?tab=storage", "/api/fix", "/report/weekly"])


# ---------------------------------------------------------------- "size unknown", never "None GB"
class NoneGB(Demo):
    def test_a_missing_size_reads_size_unknown(self):
        p = os.path.join(self.sd, "storage-audit.json")
        with open(p) as fh:
            d = json.load(fh)

        def strip(o):
            if isinstance(o, dict):
                return {k: strip(v) for k, v in o.items() if k not in ("gb", "gbh", "gb_reclaimable")}
            return [strip(x) for x in o] if isinstance(o, list) else o
        with open(p, "w") as fh:
            json.dump(strip(d), fh)
        for u in ("/fix?tab=storage", "/api/fix"):
            body = self.get(u)[2]
            self.assertNotIn("None GB", body)
        self.assertIn("size unknown", self.get("/api/fix", accept="application/json")[2])
        self.assertEqual(S.gb_words(None), "size unknown")
        self.assertEqual(S.gb_words(2.5), "2.5 GB")
        self.assertEqual(S.gb_words(True), "size unknown")


# ---------------------------------------------------------------- bidi controls
class Bidi(Demo):
    PAYLOAD = "Harmless.Movie.2024.1080p.‮vkm.exe"

    def test_escape_shows_each_control_as_a_marker(self):
        self.assertEqual(S._e(self.PAYLOAD), "Harmless.Movie.2024.1080p.⟨U+202E⟩vkm.exe")
        for c in ("‎", "‏", "؜", "‪", "‫", "‬", "‭", "⁦", "⁧", "⁨",
                  "⁩"):
            self.assertNotIn(c, S._e(f"a{c}b"))
        self.assertEqual(S._e("שלום (2020) <b>"), "שלום (2020) &lt;b&gt;")      # RTL letters stay
        self.assertIn("unicode-bidi:isolate", S.CSS if hasattr(S, "CSS") else _testenv.service_source())

    def test_a_queue_release_name_never_reaches_the_page_raw(self):
        p = os.path.join(self.sd, "queue-clean.json")
        with open(p) as fh:
            txt = fh.read()
        m = re.search(r'"(title|release)": "([^"]+)"', txt)
        txt = txt.replace(m.group(0), f'"{m.group(1)}": {json.dumps(self.PAYLOAD)}', 1)
        with open(p, "w") as fh:
            fh.write(txt)
        for u in ("/queue", "/queue?open=stalled", "/api/status"):
            st, _, body = self.get(u)
            self.assertEqual(st, 200)
            self.assertNotIn("‮", body)


# ---------------------------------------------------------------- full disk
class FullDisk(Demo):
    def test_the_failure_page_names_the_full_disk(self):
        err = OSError(errno.ENOSPC, "No space left on device", "/config/pending/pending.json")
        # _stage: Changes' own forms stage through stage_one (1.1.2), the other pages through stage; both reach it
        with mock.patch.object(self.svc, "_stage", side_effect=err):
            st, _, body = self.post("/changes/move", {"group": "ZZZ", "tier": "t2"})
        self.assertEqual(st, 500)
        self.assertIn("full or read-only (No space left on device)", body)
        self.assertNotIn("the details are in the service log", body)

    def test_words(self):
        self.assertIn("full or read-only", S.disk_full_words(OSError(errno.EROFS, "Read-only file system")))
        self.assertEqual(S.disk_full_words(ValueError("x")), "")
        with mock.patch.dict(S.STATE_WRITE_ERRORS, {"/config/state/service.json": "No space left on device"}):
            self.assertIn("No space left on device", S.disk_full_words(ValueError("x")))


# ---------------------------------------------------------------- plan with no library read
class PlanNoLibrary(unittest.TestCase):
    def model(self):
        tmp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, tmp, True)
        with open(os.path.join(ROOT, "config", "instances.example.json")) as fh:
            c = json.load(fh)
        c["state_dir"] = os.path.join(tmp, "state")
        path = os.path.join(tmp, "instances.json")
        with open(path, "w") as fh:
            json.dump(c, fh)
        return T.Model(config_path=path, need_overlay=False)

    def test_every_library_down_is_a_stop_and_writes_no_plan(self):
        m = self.model()
        managed = [n for n, c in m.c["instances"].items() if c["mode"] != "protect"]

        def connect(model, only, need_all_listed=False):
            model.unreachable = list(managed)
            model.connect_errors = {n: "got a web page, not JSON" for n in managed}
            return {}
        with mock.patch.object(T, "connect", connect):
            with self.assertRaises(T.Abort) as cm:
                T.cmd_plan(m, types.SimpleNamespace(only=None))
        self.assertIn("no library could be read", str(cm.exception))
        self.assertIn("got a web page, not JSON", str(cm.exception))
        sd = m.state_dir
        self.assertFalse(os.path.isdir(sd) and any(f.startswith("plan-") for f in os.listdir(sd)))

    def test_only_given_keeps_its_own_refusal(self):
        m = self.model()

        def connect(model, only, need_all_listed=False):
            model.unreachable, model.connect_errors = [], {}
            return {}
        with mock.patch.object(T, "connect", connect), mock.patch.object(T, "banner", lambda *a: None):
            self.assertEqual(T.cmd_plan(m, types.SimpleNamespace(only=["radarr"])), 0)


if __name__ == "__main__":
    unittest.main()
