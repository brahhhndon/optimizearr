"""The what-if view. A tier move is simulated offline over the snapshots audit and groups-report save; nothing
is written anywhere but the state folder. Run from the tool folder:  python3 -m unittest discover -s tests -v"""
import copy, http.client, json, os, sys, unittest, unittest.mock

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.dirname(HERE))
import _testenv  # noqa: E402,F401  each test starts clean (tests/_testenv.py)
from _scripts import assert_scripts_ok  # noqa: E402  the page script contract (1.1.0)
import arrtool as T  # noqa: E402
import service as S  # noqa: E402
import test_container as C  # noqa: E402
import test_adversarial as RV  # noqa: E402


def snap_file(title, name, group, codec="x265", size=2e9, profile="1080p"):
    return {"item": 1, "title": title, "year": 2020, "season": None, "name": name, "scene": True, "group": group,
            "size": size, "res": 1080, "codec": codec, "monitored": True, "profile": profile}


FILES = {"radarr": {"app": "radarr", "files": [
    snap_file("New Group Film", "New.Group.Film.2020.1080p.BluRay.x265-ZZNEW", "ZZNEW"),
    snap_file("NTb Film", "NTb.Film.2020.1080p.WEB-DL.DDP5.1.H.264-NTb", "NTb", "x264"),
    snap_file("Cas Film", "Cas.Film.2020.1080p.AMZN.WEB-DL.DDP5.1.H.264-CasSt", "CasSt", "x264"),
    snap_file("Other Film", "Other.Film.2020.1080p.WEB-DL.H.264-FLUX", "FLUX", "x264")]}}
GRABS = {"radarr": {"app": "radarr", "grabs": [
    {"title": "Grab.2024.1080p.WEB-DL.x265-ZZNEW", "group": "ZZNEW", "date": "2026-12-01T10:00:00Z"},
    {"title": "Grab.2024.1080p.WEB-DL.H.264-FLUX", "group": "FLUX", "date": "2026-12-01T11:00:00Z"}]}}


class Moves(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.d = T.Model(config_path=C.I.CONFIG, need_overlay=False).d

    def test_move_leaves_old_lists_and_joins_target(self):
        before = copy.deepcopy(self.d)
        new = T.apply_moves(self.d, [("NTb", "t3")])
        self.assertEqual(self.d, before)                                   # pure
        self.assertIn("NTb", new["x264_groups"]["br3"])
        for k, lst in new["x264_groups"].items():
            if k not in ("br3", "no_trusted265_extra"):
                self.assertNotIn("ntb", [x.lower() for x in lst], k)
        self.assertEqual(new["x264_groups"]["no_trusted265_extra"], self.d["x264_groups"]["no_trusted265_extra"])
        new = T.apply_moves(self.d, [("ZZNEW", "qxr"), ("Tigole", "none")])
        self.assertIn("ZZNEW", new["x265_tiers"]["qxr"]["names"])
        self.assertFalse(T.group_position(new, "Tigole"))
        self.assertIn("lq_groups", T.group_position(T.apply_moves(self.d, [("FLUX", "lq")]), "FLUX"))

    def test_bad_moves_stop(self):
        for mv in ([("NTb", "tier9")], [("bad group!", "t1")], [("", "t1")]):
            with self.assertRaises(T.Abort):
                T.apply_moves(self.d, mv)
        with self.assertRaises(T.Abort):
            T.parse_moves(["NTb"])
        self.assertEqual(T.parse_moves(["NTb = T3"]), [("NTb", "t3")])


class WhatIf(RV.Base):
    def write_snaps(self):
        T.write_snapshot(self.model, "snapshot-files.json.gz", FILES)
        T.write_snapshot(self.model, "snapshot-grabs.json.gz", GRABS)

    def test_a_snapshot_without_its_date_still_answers(self):
        # an older or hand-made snapshot with no "at": the page asked What if and got a 500 (KeyError)
        import gzip
        self.write_snaps()
        for fname in ("snapshot-files.json.gz", "snapshot-grabs.json.gz"):
            path = T.state_path(self.model, fname)
            with gzip.open(path, "rt", encoding="utf-8") as fh:
                d = json.load(fh)
            d.pop("at")
            with gzip.open(path, "wt", encoding="utf-8") as fh:
                json.dump(d, fh)
        r = T.what_if(self.model, [("ZZNEW", "qxr")])
        self.assertIsNone(r["files_at"])
        self.assertIsNone(r["grabs_at"])
        self.assertEqual(r["instances"]["radarr"]["counts"]["files_up"], 1)

    def line_counts(self, moves, files, **snap):
        T.write_snapshot(self.model, "snapshot-files.json.gz", {"radarr": dict({"app": "radarr", "files": files}, **snap)})
        c = T.what_if(self.model, moves)["instances"]["radarr"]["counts"]
        return {k: c[k] for k in ("files_down", "files_start", "files_stop", "files_down_kept")}

    def test_each_file_goes_by_its_own_profile(self):
        """1.1.9 (P3-6): the line of a file's own profile, and a profile that never upgrades"""
        keep = "1080p" + T.SEP + "Keep"
        f = [snap_file("Film A", "Film.A.2020.1080p.BluRay.x265-Kira", "Kira"),
             snap_file("Film B", "Film.B.2020.1080p.BluRay.x265-Kira", "Kira", profile=keep)]
        self.assertEqual(self.line_counts([("Kira", "compact")], f),
                         {"files_down": 2, "files_start": 1, "files_stop": 0, "files_down_kept": 1})
        # to a rank that is over the line too
        self.assertEqual(self.line_counts([("Kira", "prof")], f)["files_start"], 0)
        prof = [snap_file("Film C", "Film.C.2020.1080p.BluRay.x265-ZZNEW", "ZZNEW")]
        self.assertEqual(self.line_counts([("ZZNEW", "sev")], prof)["files_stop"], 1)
        self.assertEqual(self.line_counts([("ZZNEW", "qxr")], prof)["files_stop"], 0)   # 1.2.10: movies stop at 4100, over QxR

    def test_the_verdict_promises_no_replacement_that_cannot_come(self):
        """1.1.9: files that score lower and are still over their line are never replaced"""
        c = {"files_down": 3, "files_down_kept": 3, "files_start": 0}
        r = {"files_at": "x", "instances": {"radarr": {"counts": c}}}
        self.assertIn("No better score replaces them", S.whatif_lead(r, "GRP", "t3"))
        c.update(files_down_kept=1, files_start=2)
        self.assertIn("may replace 2 of them", S.whatif_lead(r, "GRP", "t3"))

    def test_the_owners_own_format_counts_in_the_whole_score(self):
        """1.1.9 (P3-6): points of a format only the arr has can keep a file over its line"""
        f = [snap_file("Film A", "Film.A.2020.1080p.BluRay.x265-Ghost", "Ghost")]
        cf = {"name": "Mine", "specifications": [{"name": "m", "implementation": "ReleaseTitleSpecification", "negate": False,
                                                  "required": True, "fields": [{"name": "value", "value": "BluRay"}]}]}
        own = {"scores": {"1080p": {"Mine": 9000}}, "formats": [cf]}
        self.assertTrue(T.snapshot_foreign(own))
        self.assertEqual(self.line_counts([("Ghost", "compact")], f, own=own)["files_down_kept"], 1)

    def test_new_group_into_qxr_scores_up_only_where_involved(self):
        self.write_snaps()
        r = T.what_if(self.model, [("ZZNEW", "qxr")])
        res = r["instances"]["radarr"]
        self.assertEqual(res["counts"], {"files_up": 1, "files_down": 0, "grabs_up": 1, "grabs_down": 0,
                                         "files_checked": 1, "grabs_checked": 1, "files_changed": 1,
                                         "grabs_changed": 1, "files_stacked": 0, "grabs_stacked": 0,
                                         "files_start": 0, "files_stop": 0, "files_down_kept": 0})
        f = res["files"][0]
        self.assertEqual((f["title"], f["from"], f["to"]), ("New Group Film", "(no rank)", "x265 QxR"))
        self.assertGreater(f["score_to"], f["score_from"])
        self.assertEqual(res["grabs"][0]["to"], "x265 QxR")

    def test_demotion_and_alias(self):
        self.write_snaps()
        res = T.what_if(self.model, [("NTb", "t3")])["instances"]["radarr"]
        self.assertEqual([(x["title"], x["from"], x["to"]) for x in res["files"]],
                         [("NTb Film", "x264 Tier 1", "x264 Tier 3")])
        self.assertLess(res["files"][0]["score_to"], res["files"][0]["score_from"])
        # CasStudio's alias regex covers the truncated "CasSt" tag, so the move reaches that file
        res = T.what_if(self.model, [("CasStudio", "lq")])["instances"]["radarr"]
        self.assertEqual([x["title"] for x in res["files"]], ["Cas Film"])
        self.assertEqual(res["files"][0]["to"], "LQ groups (block)")

    def test_no_snapshot_says_so(self):
        r = T.what_if(self.model, [("NTb", "t3")])
        self.assertEqual(r["instances"], {})
        self.assertIn("no snapshot", r["notes"][0])

    def test_audit_and_groups_report_write_the_snapshots(self):
        rc, out = self.run_cmd(T.cmd_audit)
        self.assertEqual(rc, 0, out)
        snap = T.read_snapshot(self.model.state_dir, "snapshot-files.json.gz")
        self.assertEqual(len(snap["instances"]["radarr"]["files"]), 3)
        self.assertEqual({f["group"] for f in snap["instances"]["radarr"]["files"]}, {"LEGACY264", "Silence"})
        self.assertNotIn("radarr-archive", snap["instances"])             # protected: audit skips it
        self.radarr.history = C.GroupsReport.history(None, "Film.2024.1080p.WEB-DL.H.264-NTb")
        rc, out = self.run_cmd(T.cmd_groups_report, days=30)
        grabs = T.read_snapshot(self.model.state_dir, "snapshot-grabs.json.gz")
        self.assertEqual(grabs["instances"]["radarr"]["grabs"][0]["group"], "NTb")

    def test_cli_changes_nothing(self):
        self.write_snaps()
        before = {f: os.path.getmtime(os.path.join(self.model.state_dir, f)) for f in os.listdir(self.model.state_dir)}
        rc, out = self.run_cmd(T.cmd_what_if, move=["ZZNEW=qxr"], show=5)
        self.assertEqual(rc, 0, out)
        self.assertIn("x265 QxR", out)
        self.assertIn("nothing was changed", out)
        self.assertEqual(self.radarr.writes + self.sonarr.writes, [])
        self.assertEqual(before, {f: os.path.getmtime(os.path.join(self.model.state_dir, f))
                                  for f in os.listdir(self.model.state_dir)})


class WhatIfPage(C.ServiceBase):
    def setUp(self):
        super().setUp()
        self.svc = self.service({"drift": {"enabled": False}})
        model = T.Model(config_path=self.cpath, overlay_path=os.path.join(self.tmp, "overlay.json"))
        model.state_dir = self.cfg["state_dir"]
        T.write_snapshot(model, "snapshot-files.json.gz", FILES)
        T.write_snapshot(model, "snapshot-grabs.json.gz", GRABS)
        self.srv = S.make_server(self.svc, 0, "127.0.0.1")
        self.port = self.srv.server_address[1]
        _testenv.serve(self.srv)

    def tearDown(self):
        self.srv.shutdown()
        self.srv.server_close()
        super().tearDown()

    def test_a_busy_or_failed_run_is_said_with_the_form(self):
        """1.1.3 (N-01): What if's own arrtool run can fail, or its turn never come: never a 500"""
        for err, code, api in ((S.WhatIfBusy(S.WHATIF_BUSY), 503, 429), (RuntimeError("it stopped (exit 2)"), 502, 502)):
            with unittest.mock.patch.object(self.svc, "what_if", side_effect=err):
                st, body = self.req("GET", "/what-if?group=NTb&tier=t3")[:2]
                self.assertEqual(st, code)
                self.assertIn("Can&#x27;t show this now: " + str(err), body if isinstance(body, str) else body.decode())
                self.assertEqual(self.req("GET", "/api/what-if?group=NTb&tier=t3")[0], api)

    def req(self, method, path, headers=None):
        c = http.client.HTTPConnection("127.0.0.1", self.port, timeout=10)
        c.request(method, path, headers=headers or {})
        r = c.getresponse()
        body = r.read()
        c.close()
        return r.status, body

    def test_page_and_json(self):
        code, page = self.req("GET", "/what-if")
        self.assertEqual(code, 200)
        self.assertIn(b"action='/what-if'", page)
        self.assertIn(b"<option value='qxr'>", page)
        code, body = self.req("GET", "/what-if?group=ZZNEW&tier=qxr")
        self.assertEqual(code, 200)
        self.assertIn(b"New Group Film", body)
        self.assertIn(b"x265 QxR", body)
        assert_scripts_ok(self, body)
        code, body = self.req("GET", "/api/what-if?group=NTb&tier=t3")
        self.assertEqual(code, 200)
        self.assertEqual(json.loads(body)["instances"]["radarr"]["counts"]["files_down"], 1)

    def test_bad_input_and_methods(self):
        for q in ("group=NTb&tier=tier9", "group=%3Cscript%3E&tier=t1", "group=&tier=t1", "tier=t1"):
            self.assertEqual(self.req("GET", "/what-if?" + q)[0], 400, q)
        self.assertEqual(self.req("POST", "/what-if?group=NTb&tier=t3",
                                  {"Origin": f"http://127.0.0.1:{self.port}"})[0], 404)
        self.assertEqual(self.req("GET", "/what-if?group=NTb&tier=t3", {"Host": "evil.example"})[0], 421)

    def test_titles_are_escaped(self):
        files = copy.deepcopy(FILES)
        files["radarr"]["files"][0]["title"] = "<img src=x onerror=alert(1)>"
        model = T.Model(config_path=self.cpath, overlay_path=os.path.join(self.tmp, "overlay.json"))
        model.state_dir = self.cfg["state_dir"]
        T.write_snapshot(model, "snapshot-files.json.gz", files)
        body = self.req("GET", "/what-if?group=ZZNEW&tier=qxr")[1]
        self.assertNotIn(b"<img src=x", body)                 # the page's own logo is an <img>; the title isn't
        self.assertIn(b"&lt;img src=x onerror=alert(1)&gt;", body)


if __name__ == "__main__":
    unittest.main()
