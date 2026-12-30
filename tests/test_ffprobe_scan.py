"""integrity-scan: ffprobe each library file once, read-only, files_per_run at a time,
cached by path + size + mtime; failures land in To fix "Files that fail to decode" with the existing Delete the file
and search button. Off by default, Run now allowed. A missing ffprobe is said plainly and nothing runs. Offline: a fake
ffprobe script on PATH, real (sparse) files in a temp folder. Run: python3 -m unittest discover -s tests -v"""
import json, os, stat, subprocess, sys, unittest
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.dirname(HERE))
import _testenv  # noqa: E402,F401  each test starts clean (tests/_testenv.py)
import arrtool as T  # noqa: E402
import service as S  # noqa: E402
import test_integration as I  # noqa: E402
import test_safe_commands as SC  # noqa: E402
import test_storage_audit as SA  # noqa: E402

ROOT = os.path.dirname(HERE)
FAKE = """#!/bin/sh
for a; do p="$a"; done
echo "$p" >> "$FAKE_FFPROBE_LOG"
case "$p" in
  *Hacksaw*) echo "Invalid data found when processing input" >&2; exit 1;;
  *Barbershop*) echo '{"format": {"duration": "0.000"}}'; exit 0;;
  *Glitch*) echo '{"format": {"duration": "60.0"}}'; echo "[h264] error while decoding MB 3 4" >&2; exit 0;;
esac
echo '{"format": {"duration": "5400.1"}}'
"""


class Scan(SA.StorageBase):
    def setUp(self):
        super().setUp()
        T.host_guards = lambda model, sw: []                        # no Unraid here: no parity check running
        self.bin = os.path.join(self.tmp, "bin")
        os.makedirs(self.bin)
        self.log = os.path.join(self.tmp, "ffprobe.log")
        self._env = {k: os.environ.get(k) for k in ("PATH", "FAKE_FFPROBE_LOG")}
        os.environ["FAKE_FFPROBE_LOG"] = self.log
        os.environ["PATH"] = self.bin + os.pathsep + "/usr/bin" + os.pathsep + "/bin"

    def tearDown(self):
        for k, v in self._env.items():
            if v is None:
                os.environ.pop(k, None)
            else:
                os.environ[k] = v
        super().tearDown()

    def install(self):
        p = os.path.join(self.bin, "ffprobe")
        with open(p, "w") as fh:
            # the log's path is written into the script: ffprobe runs with a minimal environment (no other variable)
            fh.write(FAKE.replace('"$FAKE_FFPROBE_LOG"', "'" + self.log.replace("'", "") + "'"))
        os.chmod(p, os.stat(p).st_mode | stat.S_IEXEC)

    def calls(self):
        try:
            with open(self.log) as fh:
                return [x for x in fh.read().splitlines() if x]
        except OSError:
            return []

    def scan(self):
        rc, out = self.run_cmd(T.cmd_integrity_scan)
        with open(os.path.join(self.model.state_dir, "integrity-scan.json")) as fh:
            return rc, out, json.load(fh)

    def test_missing_ffprobe_does_nothing(self):
        rc, out, rep = self.scan()
        self.assertEqual(rc, 0, out)                 # a scheduled run isn't a failure
        self.assertEqual(rep["skipped"], "ffprobe not installed")
        self.assertIn("ffprobe not installed", out)
        self.assertFalse(os.path.exists(os.path.join(self.model.state_dir, T.INTEGRITY_CACHE)))

    def test_only_new_results_are_written_while_it_runs(self):
        """1.3.0: the whole cache is written once at the end, and not at all when nothing changed"""
        self.install()
        wrote, real = [], T.write_json_atomic

        def write(p, d, *a, **kw):
            wrote.append((os.path.basename(p), len(d.get("new", d))))
            return real(p, d, *a, **kw)
        step = os.path.join(self.model.state_dir, T.INTEGRITY_STEP)
        with mock.patch.object(T, "write_json_atomic", write), mock.patch.object(T, "INTEGRITY_SAVE_SECS", 0):
            self.scan()
            names = [n for n, _ in wrote]
            self.assertGreater(names.count(T.INTEGRITY_STEP), 1)
            bad = sum(1 for v in T.read_json_quiet(os.path.join(self.model.state_dir, T.INTEGRITY_CACHE)).values() if not v["ok"])
            self.assertLessEqual(names.count(T.INTEGRITY_CACHE), bad + 1)       # at once for a file found bad, then at the end
            self.assertFalse(os.path.exists(step))
            wrote.clear()
            self.scan()
            self.assertNotIn(T.INTEGRITY_CACHE, [n for n, _ in wrote])

    def test_what_a_killed_run_found_is_taken_in(self):
        self.install()
        self.scan()
        cp = os.path.join(self.model.state_dir, T.INTEGRITY_CACHE)
        full = T.read_json_quiet(cp)
        lp = next(p for p, v in full.items() if v["ok"])
        T.write_json_atomic(cp, {k: v for k, v in full.items() if k != lp})
        T.write_json_atomic(os.path.join(self.model.state_dir, T.INTEGRITY_STEP), {"new": {lp: full[lp]}, "tries": {}})
        os.remove(self.log)
        self.scan()
        self.assertNotIn(lp, self.calls())
        self.assertEqual(set(T.read_json_quiet(cp)), set(full))

    def test_failures_cache_and_budget(self):
        self.install()
        n_files = len(self.radarr.files) + len(self.sonarr.files)
        before = SA.tree(self.md)
        rc, out, rep = self.scan()
        self.assertEqual(rc, 1, out)
        self.assertEqual(SA.tree(self.md), before)                     # read-only
        kinds = {x["title"]: x["kind"] for x in rep["failures"]}
        self.assertEqual(kinds, {"Barbershop": "zero_duration"})
        # an ffprobe that couldn't open it is "couldn't check", not a failure
        self.assertEqual({x["title"]: x["kind"] for x in rep["unchecked"]}, {"Hacksaw Ridge": "probe_failed"})
        f = next(x for x in rep["unchecked"] if x["title"] == "Hacksaw Ridge")
        self.assertEqual((f["instance"], f["app"]), ("radarr", "radarr"))
        self.assertTrue(f["item"] and f["file"] and f["path"].startswith(self.md))
        self.assertIn("Invalid data", f["error"])
        self.assertIn("INTEGRITY SCAN:", out)
        self.assertIn("It only reads: nothing was changed.", out)
        probed = len(self.calls())
        self.assertGreaterEqual(probed, n_files)
        # second run: everything cached but the unchecked one, which is tried again; failures kept
        rc, out, rep = self.scan()
        self.assertEqual(len(self.calls()), probed + 1)
        self.assertEqual(rep["scanned"], 1)
        self.assertEqual(len(rep["failures"]), 1)
        # a changed file (size) is probed again
        mv = next(m for m in self.radarr.items if m["title"] == "Fast Five")
        fp = os.path.join(self.md, f"media/movies/Fast Five ({mv['year']})/Fast Five ({mv['year']}).mkv")
        SA.mk(fp, 3 * SA.MB)
        rc, out, rep = self.scan()
        self.assertEqual(rep["scanned"], 2)
        self.assertIn(fp, self.calls()[-2:])

    def test_known_bad_files_stay_in_the_report_when_a_run_reads_less(self):
        self.install()
        bad = {(x["title"], x["at"]) for x in self.scan()[2]["failures"]}
        self.assertEqual(len(bad), 1)
        # its library is down; then a run for the other library only; then a parity check
        real = T.storage_read

        def down(cli, app):
            if app == "radarr":
                raise RuntimeError("down")
            return real(cli, app)
        T.storage_read = down
        self.addCleanup(setattr, T, "storage_read", real)
        rc, out, rep = self.scan()
        self.assertEqual({(x["title"], x["at"]) for x in rep["failures"]}, bad)
        self.assertTrue(rep["failures"][0]["file"] and rep["failures"][0]["app"] == "radarr")
        self.assertIn("its library was not read this time", out)
        T.storage_read = real
        rc, out = self.run_cmd(T.cmd_integrity_scan, only=["sonarr"])
        with open(os.path.join(self.model.state_dir, "integrity-scan.json")) as fh:
            self.assertEqual({(x["title"], x["at"]) for x in json.load(fh)["failures"]}, bad)
        was, T.storage_parity_running = T.storage_parity_running, lambda m: "a parity check is running"
        self.addCleanup(setattr, T, "storage_parity_running", was)
        rc, out, rep = self.scan()
        self.assertEqual({(x["title"], x["at"]) for x in rep["failures"]}, bad)
        self.assertEqual(rep["skipped"], "a parity check is running")

    def test_a_disk_rebuild_is_remembered_and_said(self):
        self.install()
        guard = lambda words: lambda m, c: [{"guard": "parity", "state": "wait", "detail": words}]  # noqa: E731
        for words in ("parity check is running", "disk rebuild is running"):
            with mock.patch.object(T, "host_guards", guard(words)):
                rc, out, rep = self.scan()
            self.assertEqual(rep["skipped"], "parity check running")
        with open(os.path.join(self.model.state_dir, T.INTEGRITY_STATE)) as fh:
            at = json.load(fh)["rebuilt"]
        rc, out, rep = self.scan()
        self.assertEqual(rep["rebuilt"], at)
        d = {"integrity": rep}
        self.assertIn("A disk rebuild ran", S._storage_integrity(d, {}))
        self.assertNotIn("A disk rebuild ran", S._storage_integrity(dict(d, recheck_on=True), {}))
        self.assertNotIn("A disk rebuild ran", S._storage_integrity({"integrity": dict(rep, rebuilt=at - 90 * 86400)}, {}))
        with mock.patch.object(T, "host_guards", guard("parity check is running")):
            os.remove(os.path.join(self.model.state_dir, T.INTEGRITY_STATE))
            self.scan()
        self.assertFalse(os.path.exists(os.path.join(self.model.state_dir, T.INTEGRITY_STATE)))

    def test_files_per_run(self):
        self.install()
        self.model.c["integrity_scan"] = {"files_per_run": 2}
        rc, out, rep = self.scan()
        self.assertEqual(rep["scanned"], 2)
        self.assertEqual(len(self.calls()), 2)
        self.assertGreater(rep["left"], 0)
        rc, out, rep = self.scan()
        self.assertEqual(len(self.calls()), 4)                         # the next two, not the first two again
        c = self.calls()               # the next two, not the first two again (an unchecked one is tried again)
        self.assertEqual([x for x in set(c) if c.count(x) > 1 and "Hacksaw" not in x], [])

    def test_needs_path_map(self):
        self.install()
        del self.model.c["storage"]
        rc, out, rep = self.scan()
        self.assertEqual(rc, 2)
        self.assertEqual(rep["skipped"], "no storage.path_map")
        self.assertEqual(self.calls(), [])


class Page(unittest.TestCase):
    def test_a_folder_that_was_not_there_is_said(self):
        rep = {"at": "2026-12-08T05:40:00", "files": 9, "failures": [], "per_library": {
            "radarr": {"files": 9, "checked": 4, "unreadable": 9}, "sonarr": {"files": 3, "checked": 3}}}
        html = S._storage_integrity({"integrity": rep}, {})
        self.assertIn("radarr (9 of 9 files not there)", html)
        self.assertNotIn("sonarr (", html)


class Probe(unittest.TestCase):
    def fake(self, rc=0, out="", err=""):
        return lambda args, **kw: subprocess.CompletedProcess(args, rc, out, err)

    def test_kinds(self):
        ok = T.ffprobe_file("ffprobe", "/x.mkv", 60, run=self.fake(out='{"format": {"duration": "12.5"}}'))
        self.assertEqual((ok["ok"], ok["duration"]), (True, 12.5))
        self.assertEqual(T.ffprobe_file("ffprobe", "/x", 60, run=self.fake(1, err="moov atom not found"))["kind"],
                         "probe_failed")
        self.assertEqual(T.ffprobe_file("ffprobe", "/x", 60, run=self.fake(out="{}"))["kind"], "zero_duration")
        self.assertEqual(T.ffprobe_file("ffprobe", "/x", 60, run=self.fake(
            out='{"format": {"duration": "9"}}', err="error while decoding"))["kind"], "decode_errors")

        def slow(args, **kw):
            raise subprocess.TimeoutExpired(args, kw.get("timeout"))
        self.assertEqual(T.ffprobe_file("ffprobe", "/x", 5, run=slow)["kind"], "timeout")
        seen = []
        T.ffprobe_file("ffprobe", "/x.mkv", 60, run=lambda a, **kw: seen.append(a) or self.fake()(a))
        self.assertEqual(seen[0], ["ffprobe", "-v", "error", "-protocol_whitelist", "file", "-show_entries",
                                   "format=duration", "-show_streams", "-of", "json", "/x.mkv"])                              # an argv list, no shell

    def test_config_checked(self):
        self.assertEqual(T.integrity_conf_errors({}), [])
        self.assertTrue(T.integrity_conf_errors({"integrity_scan": {"files_per_run": 0}}))
        self.assertTrue(T.integrity_conf_errors({"integrity_scan": {"apply": True}}))
        self.assertEqual(T.INTEGRITY_DEFAULTS["files_per_run"], 200)


class Job(unittest.TestCase):
    def test_off_by_default_run_now_read_only(self):
        self.assertFalse(S.DEFAULTS["jobs"]["integrity-scan"]["enabled"])
        self.assertIn("integrity-scan", S.RUN_NOW)
        self.assertEqual(S.JOB_ARGS["integrity-scan"], ["integrity-scan"])
        self.assertNotIn("--apply", S.JOB_ARGS["integrity-scan"])

    def test_image_has_ffmpeg(self):
        with open(os.path.join(ROOT, "Dockerfile")) as fh:
            self.assertRegex(fh.read(), r"apk add [^\n]*\bffmpeg\b")
        with open(os.path.join(ROOT, "AGENTS.md")) as fh:
            self.assertIn("ffprobe", fh.read())


class ToFix(SC.Page):
    def test_decode_rows_get_delete_and_search(self):
        self.start()
        rep = {"failures": [{"instance": "kr", "item": 12, "file": 7, "app": "radarr", "title": "Parasite",
                             "year": 2019, "path": "/host/media/media/movies/Parasite (2019)/Parasite.mkv",
                             "kind": "decode_errors", "error": "moov atom not found <b>"},
                            {"instance": "elsewhere", "item": 3, "file": 4, "app": "radarr", "title": "Other",
                             "path": "/x/Other.mkv", "kind": "zero_duration", "error": "slow"}]}
        os.makedirs(self.svc.state_dir, exist_ok=True)
        I.wjson(os.path.join(self.svc.state_dir, "integrity-scan.json"), rep)
        items = [i for i in self.svc.fix_items() if i["area"] == "decode"]
        self.assertEqual(len(items), 2)
        kr = next(i for i in items if i.get("instance") == "kr" or "Parasite" in str(i))
        acts = kr["acts"]
        self.assertEqual([a["do"] for a in acts], ["delete-file", "refresh"])
        self.assertEqual((acts[0]["file"], acts[0]["after"], acts[0]["item"]), ("7", "search", "12"))
        self.assertEqual(acts[0]["fname"], next(x["path"] for x in rep["failures"] if x["file"] == 7).split("/")[-1])
        other = next(i for i in items if i is not kr)
        self.assertFalse(other.get("acts"))                              # not a configured library: no button

    def test_a_file_that_changed_on_the_disk_has_no_replace_button(self):
        self.start()
        os.makedirs(self.svc.state_dir, exist_ok=True)
        I.wjson(os.path.join(self.svc.state_dir, "integrity-scan.json"), {"failures": [], "unchecked": [], "reread": 4, "changed": [
            {"instance": "kr", "item": 12, "file": 7, "app": "radarr", "title": "Made Up", "kind": "changed", "at": 5,
             "path": "/host/media/Made Up/f.mkv"}]})
        (it,) = [i for i in self.svc.fix_items() if i["area"] == "decode"]
        self.assertIn("changed on the disk, though its size and date are the same", str(it))
        self.assertEqual([a["do"] for a in it["acts"]], ["refresh"])
        code, body, _ = self.req("GET", "/storage?view=integrity", self.html())
        self.assertIn("4 old files read again last time, 1 changed on the disk", body.decode())
        self.assertIn("most small damage is missed", body.decode())

    def test_a_file_that_wont_open_twice_says_look_at_it_yourself(self):
        self.start()
        row = {"instance": "kr", "item": 12, "file": 7, "app": "radarr", "title": "Parasite", "kind": "probe_failed",
               "path": "/host/media/media/movies/Parasite (2019)/Parasite.mkv", "error": "moov atom not found"}
        os.makedirs(self.svc.state_dir, exist_ok=True)
        for nights, said in ((1, "couldn't check (probe failed)"), (2, "won't open, two nights in a row: moov atom")):
            I.wjson(os.path.join(self.svc.state_dir, "integrity-scan.json"), {"failures": [], "unchecked": [dict(row, nights=nights)]})
            (it,) = [i for i in self.svc.fix_items() if i["area"] == "decode"]
            self.assertIn(said, str(it))
            self.assertEqual("Look at it yourself" in str(it), nights == 2)
            self.assertEqual([a["do"] for a in it["acts"]], ["refresh"])        # never a Replace button: it may be the disk
        self.assertEqual(S.FIX_TAB_OF["decode"], "problems")
        code, body, _ = self.req("GET", "/fix?area=decode", self.html())
        page = body.decode()
        self.assertEqual(code, 200)
        self.assertIn("Files that won&#x27;t play · integrity scan", page)
        self.assertNotIn("not found <b>", page)                          # escaped


if __name__ == "__main__":
    unittest.main()
