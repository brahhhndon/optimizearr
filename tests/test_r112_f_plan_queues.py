"""1.1.2 fix batch F: a stage press plans by itself (debounced), the plan reads only the libraries it may, a change
equal to the config is not staged, a ladder gap is said in plain words. Run from the tool folder:
    python3 -m unittest tests.test_r112_f_plan_queues"""
import json, os, re, sys, unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.dirname(HERE))
import _testenv  # noqa: E402,F401  each test starts clean (tests/_testenv.py)
import service as S  # noqa: E402
import test_changes as CH  # noqa: E402


class Debounce(CH.Base):
    def test_many_presses_queue_one_plan(self):
        for _ in range(5):
            self.assertEqual(self.svc.queue_plan_staged(), "queued")
        self.assertEqual(self.svc.queue.count("plan"), 1)

    def test_a_running_plan_gets_one_more_after_it(self):
        self.svc.running = "plan"
        for _ in range(3):
            self.assertEqual(self.svc.queue_plan_staged(), "superseded")
        self.assertNotIn("plan", self.svc.queue)
        self.svc.running = None
        self.svc.stage({"kind": "score", "instance": "radarr", "key": "av1", "value": "-750"})
        self.svc._plan_superseded = True
        # run_plan clears the mark when it starts: a press during the run sets it again
        self.svc.run_plan()
        self.assertEqual(self.svc.queue.count("plan"), 0)

    def test_nothing_while_apply_waits(self):
        self.svc.queue.append("apply")
        self.assertEqual(self.svc.queue_plan_staged(), "apply")
        self.assertNotIn("plan", self.svc.queue)
        self.assertEqual(S.staged_plan_words("apply"), "Apply is running: run plan once it is done.")


class Scope(CH.Base):
    def good_plan(self, clean):
        self.svc.plan_result = {"at": "2026-12-20T10:00:00", "rc": 0, "edits": [], "others_clean": clean,
                                "live_sig": self.svc._live_sig()}

    def test_full_plan_unless_every_other_library_was_clean(self):
        ed = [{"kind": "score", "instance": "radarr", "key": "av1", "value": -750}]
        self.assertIsNone(self.svc.plan_scope(ed))                       # no plan yet
        self.good_plan(["radarr-disney"])                                # sonarr not known clean
        self.assertIsNone(self.svc.plan_scope(ed))
        managed = [n for n, c in self.svc.cfg["instances"].items() if c.get("mode") != "protect"]
        self.good_plan([n for n in managed if n != "radarr"])
        self.assertEqual(self.svc.plan_scope(ed), ["radarr"])

    def test_shared_changes_always_plan_everything(self):
        managed = [n for n, c in self.svc.cfg["instances"].items() if c.get("mode") != "protect"]
        self.good_plan(managed)
        for e in ({"kind": "decision", "key": "require_x264_text", "enabled": True},
                  {"kind": "move", "group": "X", "tier": "t1"},
                  {"kind": "overlay", "instance": "sonarr", "variant": "Keep", "item": 1}):
            self.assertIsNone(self.svc.plan_scope([e]), e)
        self.assertIsNone(self.svc.plan_scope([{"kind": "score", "instance": "radarr-4k", "key": "av1",
                                                "value": 1}]))           # a protected library
        self.svc.plan_result["rc"] = 1
        self.assertIsNone(self.svc.plan_scope([{"kind": "score", "instance": "radarr", "key": "av1", "value": 1}]))

    def test_the_plan_runs_with_only_when_scoped(self):
        managed = [n for n, c in self.svc.cfg["instances"].items() if c.get("mode") != "protect"]
        self.good_plan([n for n in managed if n != "radarr"])
        self.svc.stage({"kind": "score", "instance": "radarr", "key": "av1", "value": "-750"})
        import json as J, os as O
        pf = O.path.join(self.svc.state_dir, "p.json")
        with open(pf, "w", encoding="utf-8") as fh:
            J.dump({"instances": {"radarr": {"ops": {"cf_delete": []}}}}, fh)
        seen = []
        self.svc._run_limited = lambda name, args: (seen.append(args), (0, [f"plan file: {pf}"]))[1]
        self.svc.plan_tool_moved = lambda: False
        self.svc.run_plan()
        self.assertEqual(len(seen), 1)
        self.assertEqual(seen[0][-2:], ["--only", "radarr"])
        self.assertEqual(self.svc.plan_result["only"], ["radarr"])


    def test_a_saved_config_change_since_the_plan_plans_everything(self):
        # review: a Settings save (no staged change under it) or a hand edit of a file since the last plan
        managed = [n for n, c in self.svc.cfg["instances"].items() if c.get("mode") != "protect"]
        self.good_plan([n for n in managed if n != "radarr"])
        ed = [{"kind": "score", "instance": "radarr", "key": "av1", "value": -750}]
        self.assertEqual(self.svc.plan_scope(ed), ["radarr"])
        with open(self.svc.config_path, "a", encoding="utf-8") as fh:
            fh.write("\n")
        self.assertIsNone(self.svc.plan_scope(ed))
        self.svc.plan_result.pop("live_sig")
        self.assertIsNone(self.svc.plan_scope(ed))

    def test_a_scoped_plan_that_deletes_a_format_is_made_again_in_full(self):
        # review: --only reads no other library's profiles, so a delete there skips the scored-elsewhere check
        import json as J, os as O
        managed = [n for n, c in self.svc.cfg["instances"].items() if c.get("mode") != "protect"]
        self.good_plan([n for n in managed if n != "radarr"])
        self.svc.stage({"kind": "score", "instance": "radarr", "key": "av1", "value": "-750"})
        pf = O.path.join(self.svc.state_dir, "p.json")
        with open(pf, "w", encoding="utf-8") as fh:
            J.dump({"instances": {"radarr": {"ops": {"cf_delete": [{"id": 3, "name": "Mine"}]}}}}, fh)
        seen = []
        self.svc._run_limited = lambda name, args: (seen.append(args), (0, [f"plan file: {pf}"]))[1]
        self.svc.plan_tool_moved = lambda: False
        self.svc.run_plan()
        self.assertEqual(len(seen), 2)
        self.assertEqual(seen[0][-2:], ["--only", "radarr"])
        self.assertNotIn("--only", seen[1])
        self.assertNotIn("only", self.svc.plan_result)
        with open(pf, "w", encoding="utf-8") as fh:
            J.dump({"instances": {"radarr": {"ops": {"cf_delete": []}}}}, fh)
        self.assertIs(S.plan_file_deletes(pf), False)
        self.assertIsNone(S.plan_file_deletes(pf + ".gone"))

    def test_a_press_while_the_plan_reads_the_list_is_not_lost(self):
        # review: the worker marks the plan running before run_plan reads the staged list; a press then must still
        # get one more plan
        self.svc.running = "plan"
        real = self.svc.pending_edits
        def reading():
            self.svc.queue_plan_staged()              # a stage press right as the list is read
            return real()
        self.svc.pending_edits = reading
        self.svc._run_limited = lambda name, args: (0, ["plan file: /x/p.json"])
        self.svc.run_plan()
        self.assertEqual(self.svc.queue.count("plan"), 1)


class NoOpAndGap(CH.Base):
    def test_a_change_equal_to_the_config_is_not_staged(self):
        with self.assertRaisesRegex(S.NothingToStage, r"\ANothing to stage: Require x264 in the name is already off"):
            self.svc.stage_one({"kind": "decision", "key": "require_x264_text", "enabled": ""})
        self.assertEqual(self.svc.pending_edits(), [])

    def test_putting_a_staged_change_back_unstages_it(self):
        self.svc.stage_one({"kind": "decision", "key": "require_x264_text", "enabled": "on"})
        out = self.svc.stage_one({"kind": "decision", "key": "require_x264_text", "enabled": ""})
        self.assertTrue(out.nothing)
        self.assertTrue(out.note.startswith("Unstaged: "), out.note)
        self.assertEqual(self.svc.pending_edits(), [])

    def test_gap_words_name_both_ranks_and_the_score_that_would_do(self):
        levels = [{"keys": ["qxr"], "lo": 3600, "hi": 3600, "name": "x265 QxR"},
                  {"keys": ["taoe"], "lo": 3200, "hi": 3200, "name": "x265 Tier 5 (TAoE, NAN0, SQS, Vialle)"}]
        self.assertEqual(S.gap_words(levels, "qxr", 500),
                         "x265 QxR at 3,600 would be only 400 above x265 Tier 5 (3,200). x265 ranks stay at least "
                         "500 apart. Pick 3,700 or more.")
        self.assertEqual(S.gap_words(levels, "taoe", 500),
                         "x265 Tier 5 at 3,200 would be only 400 below x265 QxR (3,600). x265 ranks stay at least "
                         "500 apart. Pick 3,100 or less.")
        far = [dict(levels[0], lo=3800, hi=3800), levels[1]]
        self.assertEqual(S.gap_words(far, "qxr", 500), "")

    def test_a_score_too_close_says_so_in_plain_words(self):
        try:
            out = self.svc.stage_one({"kind": "score", "instance": "radarr", "key": "qxr", "value": "3600"})
        except ValueError as e:
            said = str(e)
            self.assertTrue(said.endswith("Nothing was staged."), said)
        else:
            said = out.note
        self.assertIn("would be only 400 above x265 Tier 5 (3,200)", said)
        self.assertIn("Pick 3,700 or more.", said)
        self.assertNotIn("tier gap", said)


class Pages(CH.Base):
    def setUp(self):
        super().setUp()
        self.srv = S.make_server(self.svc, 0, "127.0.0.1")
        self.port = self.srv.server_address[1]
        _testenv.serve(self.srv)

    def tearDown(self):
        self.srv.shutdown()
        self.srv.server_close()
        super().tearDown()

    req = CH.Pages.req
    origin = CH.Pages.origin

    def test_stage_press_queues_a_plan_and_says_so(self):
        code, _, r = self.req("POST", "/changes/score", {"instance": "radarr", "key": "av1", "value": "-750"},
                              dict(self.origin, Accept="text/html"))
        self.assertEqual(code, 303)
        self.assertIn("plan", self.svc.queue)
        body = self.req("GET", r.getheader("Location"))[1].decode()
        self.assertIn("Planning now (only reads Radarr and Sonarr)", body)

    def test_discard_and_unstage_say_what_happened(self):
        self.svc.stage({"kind": "score", "instance": "radarr", "key": "av1", "value": "-750"})
        self.svc.stage({"kind": "decision", "key": "require_x264_text", "enabled": "on"})
        code, _, r = self.req("POST", "/changes/remove", {"index": "0"}, dict(self.origin, Accept="text/html"))
        self.assertEqual(code, 303)
        self.assertTrue(r.getheader("Location").startswith("/changes?at=staged"), r.getheader("Location"))
        body = self.req("GET", r.getheader("Location"))[1].decode()
        self.assertRegex(body, r"Unstaged: [^<]*\. 1 change left\.")
        code, _, r = self.req("POST", "/changes/discard", {"confirmed": "1"}, dict(self.origin, Accept="text/html"))
        body = self.req("GET", r.getheader("Location"))[1].decode()
        self.assertIn("Discarded 1 staged change. Nothing reached Radarr/Sonarr.", body)

    def test_discard_takes_only_the_list_its_confirm_showed(self):
        html = dict(self.origin, Accept="text/html")
        self.svc.stage({"kind": "score", "instance": "radarr", "key": "av1", "value": "-750"})
        page = self.req("POST", "/changes/discard", {}, html)[1].decode()
        shown = re.search(r"name='list' value='([0-9a-f]+)'", page).group(1)
        self.svc.stage({"kind": "decision", "key": "require_x264_text", "enabled": "on"})
        code, body, _ = self.req("POST", "/changes/discard", {"confirmed": "1", "list": shown}, html)
        body = body.decode()
        self.assertEqual((code, len(self.svc.pending_edits())), (200, 2))
        self.assertIn("The staged list changed while this page was open. Nothing was discarded yet", body)
        self.assertIn("Discard 2 staged changes?", body)
        now = re.search(r"name='list' value='([0-9a-f]+)'", body).group(1)
        self.assertEqual(self.req("POST", "/changes/discard", {"confirmed": "1", "list": now}, html)[0], 303)
        self.assertEqual(self.svc.pending_edits(), [])

    def test_a_change_for_a_library_taken_out_by_hand_is_refused_in_words(self):
        self.svc.stage({"kind": "score", "instance": "radarr", "key": "av1", "value": "-750"})
        with open(self.svc.config_path) as fh:
            c = json.load(fh)
        del c["instances"]["radarr"]
        with open(self.svc.config_path, "w") as fh:
            json.dump(c, fh)
        self.svc.reload_if_changed()
        with self.assertRaisesRegex(ValueError, "radarr, which is not in the config any more"):
            self.svc.stage({"kind": "decision", "key": "require_x264_text", "enabled": "on"})
        self.assertEqual(self.req("GET", "/changes")[0], 200)
        self.svc.unstage(0)
        self.svc.stage({"kind": "decision", "key": "require_x264_text", "enabled": "on"})
        self.assertEqual(len(self.svc.pending_edits()), 1)

    def test_the_step_strip_comes_before_the_formats_block(self):
        self.svc.stage({"kind": "score", "instance": "radarr", "key": "av1", "value": "-750"})
        h = self.req("GET", "/changes")[1].decode()
        self.assertIn("<div class=stepstrip", h)
        if "id=formats" in h:
            self.assertLess(h.index("<div class=stepstrip"), h.index("id=formats"))
        strip = h[h.index("<div class=stepstrip"):h.index("</ol>", h.index("<div class=stepstrip")) + 400]
        self.assertTrue(re.search(r"Run plan|Planning|waiting", strip), strip)


if __name__ == "__main__":
    unittest.main()
