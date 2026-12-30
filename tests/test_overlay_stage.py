"""Staging overlay.json Keep/Efficient entries from the pages. The page only stages: the entry goes
through Run plan, then the pasted apply command and verify. Offline.
Run: python3 -m unittest discover -s tests -v"""
import gzip, json, os, re, shutil, sys, unittest, urllib.parse
from unittest import mock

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
        self.assertEqual(keep[-1], {"title": "Bluey <Kids>", "year": 2018, "tvdbId": 353546, "since": f"{self.svc.clock():%Y-%m-%d}"})

    def test_an_entry_already_in_the_overlay_resolves_by_title(self):
        ov = self.live_overlay()
        ov["instances"]["sonarr"]["variants"]["Efficient"].append({"title": "Pinned", "year": 1990, "tvdbId": 77})
        U.wj(self.svc.overlay_path, ov)
        self.svc.stage({"kind": "overlay", "instance": "sonarr", "variant": "Keep", "title": "Pinned",
                        "year": "1990"})
        v = self.pending_overlay()["instances"]["sonarr"]["variants"]
        self.assertIn({"title": "Pinned", "year": 1990, "tvdbId": 77, "since": f"{self.svc.clock():%Y-%m-%d}"}, v["Keep"])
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


class DeletedTitles(Base):
    """1.2.8 (M2-1): deleted titles off the per-title lists: staged from the plan's own list, never from the request"""
    def setUp(self):
        super().setUp()
        ov = self.live_overlay()
        self.old = json.loads(json.dumps(ov))
        ov["instances"]["sonarr"]["variants"]["Keep"].append({"title": "Gone <Show>", "year": 1990, "tvdbId": 501})
        ov["instances"]["sonarr"]["variants"]["Efficient"] += [{"title": "Gone Too", "tvdbId": 502}, {"title": "No Id Show"}]
        U.wj(self.svc.overlay_path, ov)
        self.plan([501, 502])

    def plan(self, ids, titles=4, at="2026-12-28T04:00:00", of=3):
        rows = {501: {"list": "Keep", "title": "Gone <Show>", "year": 1990, "id": 501},
                502: {"list": "Efficient", "title": "Gone Too", "year": None, "id": 502},
                503: {"list": "Keep", "title": "Gone Three", "year": None, "id": 503}}
        ops = {"instance": "sonarr", "app": "sonarr", "mode": "tiered", "moves": [], "overlay_gone": {
            "entries": [rows[i] for i in ids], "of": of, "titles": titles}, "notes": [
            "3 overlay titles not found live (deleted or renamed): 'Gone <Show> (1990)', 'Gone Too (None)', 'No Id Show (None)'",
            "OUTBOUND MOVES SUPPRESSED (Efficient/Keep): the overlay has unresolved titles, so no title leaves "
            "Efficient/Keep this run. Fix overlay.json (or run overlay-pin) and re-plan."]}
        for k in ("cf_create", "cf_update", "cf_delete", "profile_create", "profile_update", "profile_delete"):
            ops[k] = []
        ops.update(qdef_update=None, mm_update=None)
        pf = os.path.join(self.sd, "plan-1.json")
        U.wj(pf, {"instances": {"sonarr": {"ops": ops}}})
        self.svc.plan_result = {"at": at, "rc": 0, "file": pf}
        self.at = at

    def held(self):
        return S.held_moves_html(self.svc.plan_details())

    def test_the_button_stages_and_the_lists_wait_for_apply(self):
        h = self.held()
        self.assertIn("action='/changes/unlist'", h)
        self.assertIn(">Take these 2 off the lists</button>", h)
        self.assertIn("<li>Gone &lt;Show&gt; (1990)</li><li>Gone Too</li>", h)
        self.assertIn("Just rebuilt this library&#x27;s app? Wait until all titles are back.", h.replace("'s app", "&#x27;s app"))
        self.assertIn("1 other entry may be a renamed title, so it stays and moves are still held back.", h)
        before = self.live_overlay()
        self.svc.stage({"kind": "unlist", "instance": "sonarr", "plan": self.at})
        self.assertEqual(self.live_overlay(), before)
        self.old["instances"]["sonarr"]["variants"]["Efficient"].append({"title": "No Id Show"})
        self.assertEqual(self.pending_overlay(), self.old)
        self.assertEqual(sorted(self.svc.pending_files()), ["overlay.json"])
        self.assertEqual(self.svc.changes_status()["describe"], [
            "sonarr: take 2 titles it doesn't have any more off its Keep / Efficient lists: Gone <Show> (1990), Gone Too (overlay.json)"])
        self.assertIn("A title taken off a list only leaves that list.", S.render_changes(self.svc.changes_status(), self.svc.change_choices()))
        self.assertNotIn("/changes/unlist", self.held())                       # staged: no second button
        with self.assertRaises(ValueError):
            self.svc.stage({"kind": "unlist", "instance": "sonarr", "plan": self.at})
        self.svc.unstage(0)
        self.assertEqual(self.svc.pending_files(), {})
        self.assertIn("/changes/unlist", self.held())

    def test_many_titles_and_what_is_only_missing(self):
        """1.2.8 (L5-7): the staged line names eight; a title the app doesn't list any more isn't called deleted"""
        e = {"kind": "unlist", "instance": "sonarr", "entries": [{"title": f"T{i}", "id": i} for i in range(300)]}
        self.assertEqual(S.describe_edit(e), "sonarr: take 300 titles it doesn't have any more off its Keep / Efficient lists: "
                         "T0, T1, T2, T3, T4, T5, T6, T7 and 292 more (overlay.json)")
        self.assertIn("<summary>2 listed titles aren't in this library any more</summary>", self.held().replace("&#x27;", "'"))
        self.assertNotIn("deleted from this library", self.held())

    def test_a_second_press_adds_to_the_first(self):
        self.plan([501])
        self.svc.stage({"kind": "unlist", "instance": "sonarr", "plan": self.at})
        self.plan([502], at="2026-12-28T05:00:00")
        self.svc.stage({"kind": "unlist", "instance": "sonarr", "plan": self.at})
        self.assertEqual(len(self.svc.pending_edits()), 1)
        v = self.pending_overlay()["instances"]["sonarr"]["variants"]
        self.assertEqual({x.get("tvdbId") for lst in v.values() for x in lst} & {501, 502}, set())

    def test_a_title_that_came_back_keeps_the_newer_choice(self):
        """1.2.8 (L5-3): taken off, added to the library again, put on a list: neither refused nor undone by the next press"""
        self.svc.stage({"kind": "unlist", "instance": "sonarr", "plan": self.at})
        with mock.patch.object(self.svc, "resolve_overlay_title",
                               lambda *a: {"title": "Gone <Show>", "year": 1990, "tvdbId": 501}):
            self.svc.stage({"kind": "overlay", "instance": "sonarr", "variant": "Keep", "item": "77"})     # live has it in Keep
        keep = lambda: {x.get("tvdbId") for x in self.pending_overlay()["instances"]["sonarr"]["variants"]["Keep"]}  # noqa: E731
        self.assertIn(501, keep())
        with self.assertRaises(ValueError):                                     # the same plan still names it
            self.svc.stage({"kind": "unlist", "instance": "sonarr", "plan": self.at})
        ov = self.live_overlay()
        ov["instances"]["sonarr"]["variants"]["Keep"].append({"title": "Gone Three", "tvdbId": 503})
        U.wj(self.svc.overlay_path, ov)
        self.plan([501, 503], at="2026-12-28T06:00:00")
        self.svc.stage({"kind": "unlist", "instance": "sonarr", "plan": self.at})
        self.assertEqual((501 in keep(), 502 in keep(), 503 in keep()), (True, False, False))
        self.assertEqual([x["id"] for e in self.svc.pending_edits() if e["kind"] == "unlist" for x in e["entries"]], [502, 503])

    def test_a_title_the_library_has_again_stays_on_the_lists(self):
        """1.3.0 (opt-1000 g): deleted, named by a plan, added again, then staged from that older plan: the staged change's
        own plan looks at the library, so the title stays on its list and one more plan follows"""
        self.svc.stage({"kind": "unlist", "instance": "sonarr", "plan": self.at})
        pf, calls, back = os.path.join(self.sd, "plan-2.json"), [], [501]

        def run(name, args, log, should_abort=lambda: False):
            calls.append(args)
            U.wj(pf, {"instances": {"sonarr": {"ops": {}, "back": back}}})
            return 0, ["1 change(s) planned", f"plan file: {pf}"]
        self.runner.run = run
        self.svc.queue = []
        self.svc.run_plan()
        plans = [a for a in calls if "plan" in a]
        self.assertEqual(plans[0][-2:], ["--unlisted", "sonarr=501,502"])
        keep = self.pending_overlay()["instances"]["sonarr"]["variants"]
        self.assertIn(501, {x.get("tvdbId") for x in keep["Keep"]})
        self.assertNotIn(502, {x.get("tvdbId") for x in keep["Efficient"]})
        self.assertIn("plan", self.svc.queue)
        self.assertIsNotNone(self.svc.apply_refusal())                       # never the plan that still takes it off
        back[:], self.svc.queue = [], []
        self.svc.run_plan()                                                  # the next one finds nothing more
        self.assertNotIn("plan", self.svc.queue)
        back[:] = [502]
        self.svc.run_plan()                                                  # the last one came back: nothing is staged
        self.assertEqual((self.svc.pending_edits(), self.svc.pending_files()), ([], {}))

    def test_a_short_answer_or_another_plan_takes_nothing_off(self):
        for titles in (0, 2):                                                  # the last audit saw 4
            self.plan([501, 502], titles=titles)
            self.assertNotIn("/changes/unlist", self.held())
            self.assertIn("Held back until you fix it", self.held())
            with self.assertRaises(ValueError):
                self.svc.stage({"kind": "unlist", "instance": "sonarr", "plan": self.at})
        self.plan([501, 502])
        for bad in ({"plan": "2026-12-27T04:00:00"}, {"plan": None}, {"instance": "radarr"}, {"instance": None}):
            with self.assertRaises(ValueError):
                self.svc.stage(dict({"kind": "unlist", "instance": "sonarr", "plan": self.at}, **bad))
        os.remove(os.path.join(self.sd, "snapshot-files.json.gz"))             # no audit: nothing to compare with
        self.assertNotIn("/changes/unlist", self.held())
        self.assertEqual(self.svc.pending_files(), {})

    def test_the_route(self):
        self.assertNotIn(S.UNLIST_POST, S.JS_POSTS)
        srv = U.Server(self.svc)
        try:
            code, _ = srv.post(S.UNLIST_POST, {"instance": "sonarr", "plan": self.at, "id": "353546"})
        finally:
            srv.close()
        self.assertEqual(code, 303)
        self.assertEqual([x["id"] for x in self.svc.pending_edits()[0]["entries"]], [501, 502])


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
