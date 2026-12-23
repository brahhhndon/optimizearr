"""Staging overlay.json Keep/Efficient entries from the pages. The page only stages: the entry goes
through Run plan, then the pasted apply command and verify. Offline.
Run: python3 -m unittest discover -s tests -v"""
import gzip, json, os, re, shutil, sys, unittest, urllib.parse

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.dirname(HERE))
import _testenv  # noqa: E402,F401  each test starts clean (tests/_testenv.py)
from _scripts import assert_scripts_ok  # noqa: E402  the page script contract (1.1.0)
import service as S  # noqa: E402
import test_container as C  # noqa: E402
import test_ui as U  # noqa: E402


def snap(state_dir, files_by_instance):
    os.makedirs(state_dir, exist_ok=True)
    with gzip.open(os.path.join(state_dir, "snapshot-files.json.gz"), "wt", encoding="utf-8") as fh:
        json.dump({"at": "2026-12-06T04:00:00", "instances": {n: {"app": "sonarr", "files": f}
                                                              for n, f in files_by_instance.items()}}, fh)


SHOW = {"item": 42, "title": "Bluey <Kids>", "year": 2018, "season": 1, "tvdbId": 353546, "name": "x.mkv"}


class Base(C.ServiceBase):
    def setUp(self):
        super().setUp()
        self.svc = self.service({"drift": {"enabled": False}, "verify": {"enabled": False},
                                 "audit": {"enabled": False}, "groups-report": {"enabled": False}})
        self.svc.svc["exec_prefix"] = ""
        self.sd = self.svc.state_dir
        snap(self.sd, {"sonarr": [SHOW, dict(SHOW, season=2, name="y.mkv"),
                                  {"item": 7, "title": "Twin", "year": 2001, "tvdbId": 1},
                                  {"item": 8, "title": "Twin", "year": 2001, "tvdbId": 2},
                                  {"item": 9, "title": "No Id", "year": 2003, "tvdbId": None}]})

    def live_overlay(self):
        with open(self.svc.overlay_path) as fh:
            return json.load(fh)

    def pending_overlay(self):
        with open(self.svc.pending_files()["overlay.json"]) as fh:
            return json.load(fh)


class Choices(Base):
    def test_only_writable_libraries_with_the_variant(self):
        self.assertEqual(self.svc.overlay_choices(), {"sonarr": ["Keep", "Efficient"]})

    def test_no_buttons_and_no_staging_on_a_protected_library(self):
        self.cfg["instances"]["sonarr"]["mode"] = "protect"
        svc = self.service({"drift": {"enabled": False}})
        ov = svc.overlay_choices()
        self.assertEqual(ov, {})
        self.assertEqual(S.overlay_buttons(ov, "sonarr", 42, "Bluey", 2018), "")
        self.assertNotIn("Stage as", S.render_why_not(U.WHY, "Heat", ov=ov))
        rep = {"at": "x", "give_up": [{"key": "sonarr:42:1", "lane": "upgrade", "streak": 6}]}
        self.assertNotIn("Stage as", S.render_search(rep, ov))
        with self.assertRaises(ValueError) as cm:
            svc.stage({"kind": "overlay", "instance": "sonarr", "variant": "Keep", "item": "42"})
        self.assertIn("Keep/Efficient can be staged only for", str(cm.exception))
        self.assertEqual(svc.pending_files(), {})
        # a protected library never gets one, even when its features list the variant
        self.assertNotIn("radarr-4k", self.svc.overlay_choices())

    def test_buttons_on_the_four_pages(self):
        ov = self.svc.overlay_choices()
        rep = {"at": "x", "give_up": [{"key": "sonarr:42:1", "lane": "upgrade", "streak": 6},
                                      {"key": "radarr:5:", "lane": "upgrade", "streak": 6}]}
        html = S.render_search(rep, ov)
        self.assertEqual(html.count(">Stage: Keep this copy</button>"), 1)                         # not on the radarr row
        self.assertIn("name='item' value='42'", html)
        up = {"at": "x", "instances": {"sonarr": {"flagged": [{"title": "Bluey <Kids> S01E02", "item": 42,
                                                               "year": 2018, "flags": ["score went down"]}]},
                                       "radarr": {"flagged": [{"title": "Heat", "item": 5, "flags": ["x"]}]}}}
        html = S.render_upgrades(S.clean_report("upgrades", up), "", ov)
        self.assertEqual(html.count(">Stage: Prefer smaller</button>"), 0)                # one copy: To fix's row has it
        self.assertIn("href='/fix?area=loops'", html)
        U.wj(os.path.join(self.sd, "upgrades.json"), up)
        U.wj(os.path.join(self.sd, "search-report.json"), rep)
        items = self.svc.fix_items()
        html = S.render_fix(items, ov=ov, tab="problems") + S.render_fix(items, ov=ov, tab="suggestions")
        self.assertEqual(html.count(">Stage: Keep this copy</button>"), 2)                         # the loop and the give-up row
        why = json.loads(json.dumps(U.WHY))
        why["titles"][1].update(instance="sonarr", id=42)
        html = S.render_why_not(why, "x", ov=ov)
        self.assertEqual(html.count(">Stage: Keep this copy</button>"), 1)                         # sonarr's card, not radarr's
        assert_scripts_ok(self, html)


class Resolve(Base):
    def test_ids_that_cannot_be_resolved_are_refused(self):
        for item, why in (("9", "can't find the TVDB id"), ("1234", "can't find the TVDB id")):
            with self.assertRaises(ValueError) as cm:
                self.svc.stage({"kind": "overlay", "instance": "sonarr", "variant": "Keep", "item": item})
            self.assertIn(why, str(cm.exception))
            self.assertIn("Run the audit again", str(cm.exception))
        with self.assertRaises(ValueError) as cm:
            self.svc.stage({"kind": "overlay", "instance": "sonarr", "variant": "Keep", "title": "Twin",
                            "year": "2001"})
        self.assertIn("matches 2 titles", str(cm.exception))
        os.remove(os.path.join(self.sd, "snapshot-files.json.gz"))
        with self.assertRaises(ValueError):
            self.svc.stage({"kind": "overlay", "instance": "sonarr", "variant": "Keep", "item": "42"})
        self.assertEqual(self.svc.pending_files(), {})
        for bad in ({"instance": "radarr", "variant": "Keep"}, {"instance": "sonarr", "variant": "Lossless"},
                    {"instance": "nope", "variant": "Keep"}):
            with self.assertRaises(ValueError):
                self.svc.stage(dict(bad, kind="overlay", item="42"))

    def test_an_id_from_the_request_is_never_used(self):
        self.svc.stage({"kind": "overlay", "instance": "sonarr", "variant": "Keep", "item": "42",
                        "tvdbId": "999", "title": "Something Else"})
        keep = self.pending_overlay()["instances"]["sonarr"]["variants"]["Keep"]
        self.assertEqual(keep[-1], {"title": "Bluey <Kids>", "year": 2018, "tvdbId": 353546})

    def test_an_entry_already_in_the_overlay_resolves_by_title(self):
        ov = self.live_overlay()
        ov["instances"]["sonarr"]["variants"]["Efficient"].append({"title": "Pinned", "year": 1990, "tvdbId": 77})
        U.wj(self.svc.overlay_path, ov)
        self.svc.stage({"kind": "overlay", "instance": "sonarr", "variant": "Keep", "title": "Pinned",
                        "year": "1990"})
        v = self.pending_overlay()["instances"]["sonarr"]["variants"]
        self.assertIn({"title": "Pinned", "year": 1990, "tvdbId": 77}, v["Keep"])
        self.assertNotIn(77, [x.get("tvdbId") for x in v["Efficient"]])         # moved, not copied
        with self.assertRaises(ValueError) as cm:
            self.svc.discard()
            self.svc.stage({"kind": "overlay", "instance": "sonarr", "variant": "Efficient", "title": "Pinned"})
        self.assertIn("already in sonarr's Efficient list", str(cm.exception))


class StageDiffDiscard(Base):
    def test_stage_diff_and_discard(self):
        before = self.live_overlay()
        self.svc.stage({"kind": "overlay", "instance": "sonarr", "variant": "Keep", "item": "42"})
        self.assertEqual(sorted(self.svc.pending_files()), ["overlay.json"])
        self.assertEqual(self.live_overlay(), before)                            # live untouched
        self.assertEqual(self.svc.overlay_diff(), [{"instance": "sonarr", "title": "Bluey <Kids>", "year": 2018,
                                                    "from": None, "to": "Keep"}])
        cs = self.svc.changes_status()
        self.assertEqual(cs["describe"], ["sonarr: Bluey <Kids> (2018) to Keep (overlay.json)"])
        html = S.render_changes(cs, self.svc.change_choices())
        self.assertIn("<h3>Keep / Efficient lists</h3>", html)
        self.assertIn("Bluey &lt;Kids&gt;", html)
        self.assertNotIn("Bluey <Kids>", html)
        # staging it again as Efficient replaces the edit, and the entries already there are kept
        self.svc.stage({"kind": "overlay", "instance": "sonarr", "variant": "Efficient", "item": "42"})
        self.assertEqual(len(self.svc.pending_edits()), 1)
        v = self.pending_overlay()["instances"]["sonarr"]["variants"]
        self.assertEqual([x["title"] for x in v["Keep"]], ["Example Keep Show"])
        self.assertEqual([x["title"] for x in v["Efficient"]], ["Example Sitcom", "Bluey <Kids>"])
        self.assertEqual(self.svc.overlay_diff()[0]["to"], "Efficient")
        # with a tier move staged too, removing the overlay edit leaves the move and drops overlay.json
        self.svc.stage({"kind": "move", "group": "ZZNEW", "tier": "qxr"})
        self.svc.unstage(0)
        self.assertEqual(sorted(self.svc.pending_files()), ["rank-moves.json"])
        self.assertEqual(self.svc.overlay_diff(), [])
        self.svc.stage({"kind": "overlay", "instance": "sonarr", "variant": "Keep", "item": "42"})
        self.svc.discard()
        self.assertEqual(self.svc.pending_files(), {})
        self.assertEqual(self.live_overlay(), before)

    def test_plan_and_command_carry_the_overlay(self):
        self.svc.stage({"kind": "overlay", "instance": "sonarr", "variant": "Keep", "item": "42"})
        pf = os.path.join(self.sd, "plan-1.json")
        U.wj(pf, {})
        calls = []

        def run(name, args, log, should_abort=lambda: False):
            calls.append(args)
            return 0, ["1 change(s) planned", f"plan file: {pf}"]
        self.runner.run = run
        self.svc.run_plan()
        planned = os.path.join(self.sd, "planned", os.listdir(os.path.join(self.sd, "planned"))[0], "overlay.json")
        self.assertEqual(calls[0][:4], ["--config", self.cpath, "--overlay", planned])
        cmd = self.svc.apply_command()
        steps = cmd.split(" && ")
        self.assertIn(f"--overlay {planned}", steps[0])
        self.assertIn(f"apply {pf}", steps[0])
        self.assertIn(f"cp {planned} {self.svc.overlay_path}", steps)
        self.assertTrue(steps[-1].endswith("verify"))
        self.assertIn(f"--overlay {self.svc.overlay_path}", steps[-1])
        self.assertNotIn("instances.json", " ".join(s for s in steps if s.startswith("cp ")))
        # once the copy is in place the staged change is done
        shutil.copyfile(planned, self.svc.overlay_path)
        self.assertTrue(self.svc.pending_promoted())
        self.assertEqual(self.svc.pending_files(), {})


class Csrf(Base):
    def test_post_needs_the_same_origin(self):
        srv = U.Server(self.svc)
        try:
            form = urllib.parse.urlencode({"instance": "sonarr", "variant": "Keep", "item": "42"})
            hdr = {"Content-Type": "application/x-www-form-urlencoded", "Host": srv.host, "Accept": "text/html"}
            code, _ = srv.req("POST", "/changes/overlay", form, hdr)               # no Origin
            self.assertEqual(code, 403)
            code, _ = srv.req("POST", "/changes/overlay", form, dict(hdr, Origin="http://evil.example"))
            self.assertEqual(code, 403)
            self.assertEqual(self.svc.pending_files(), {})
            code, _ = srv.post("/changes/overlay", {"instance": "sonarr", "variant": "Keep", "item": "42"})
            self.assertEqual(code, 303)
            self.assertEqual(sorted(self.svc.pending_files()), ["overlay.json"])
            code, _ = srv.post("/changes/overlay", {"instance": "sonarr", "variant": "Keep", "item": "9"})
            self.assertEqual(code, 303)                                          # refused: back to Changes
            code, body = srv.req("GET", "/changes")
            self.assertIn("Bluey &lt;Kids&gt;", body)
            code, _ = srv.req("GET", "/changes/overlay")
            self.assertNotEqual(code, 200)
        finally:
            srv.close()
        self.assertEqual(self.runner.calls, [])                                  # nothing ran, nothing applied


if __name__ == "__main__":
    unittest.main()
