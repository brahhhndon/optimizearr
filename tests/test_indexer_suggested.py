"""Indexers → Set the suggested priorities…: the numbers come from arrtool's own scorecard (the request carries only
the report's time), each indexer is re-read before its write and read back after, an indexer changed in Prowlarr since
is left alone, and each write is an indexer-priority change in the journal, so its Undo is that button's."""
import json, os, sys, unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.dirname(HERE))
import _testenv  # noqa: E402,F401
import arrtool as T  # noqa: E402
import service as S  # noqa: E402
import test_apps_buttons as AB  # noqa: E402
import test_container as C  # noqa: E402

AT = "2026-12-13T07:20:05"


class Suggested(AB.ActFixBase):
    def setUp(self):
        super().setUp()
        self.prowlarr.fail_test = set()
        self.prowlarr.records["/indexer/8"] = AB.indexer(8, "Fast")
        self.prowlarr.records["/indexer/9"] = AB.indexer(9, "Moved", priority=3)
        rep = {"at": AT, "indexers": [
            {"indexer": "Fast", "priority": 25, "suggest": 10}, {"indexer": "Slow", "priority": 25, "suggest": 40},
            {"indexer": "Moved", "priority": 25, "suggest": 20}, {"indexer": "Same", "priority": 25, "suggest": 25},
            {"indexer": "Ghost", "priority": 25, "suggest": 30}],
            "indexer_health": {"rows": [{"id": 8, "name": "Fast"}, {"id": 5, "name": "Slow"},
                                        {"id": 9, "name": "Moved"}, {"id": 11, "name": "Same"}]}}
        with open(os.path.join(self.tmp, "scorecard.json"), "w") as fh:
            json.dump(rep, fh)

    def test_preview_then_set_then_undo(self):
        stamp = T.scorecard_stamp(AT)
        self.assertEqual(stamp, "20261213072005")
        p = self.run_act(do="indexer-suggested", target=stamp, preview=True)["preview"]
        self.assertEqual([(r["name"], r["before"], r["after"]) for r in p["rows"]],
                         [("Fast", 25, 10), ("Slow", 25, 40), ("Moved", 3, 3)])
        self.assertIn("Left as they are", p["note"])
        self.assertEqual(self.prowlarr.sent, [])                                  # a preview writes nothing
        res = self.run_act(do="indexer-suggested", target=stamp)
        self.assertIn("Fast 10, Slow 40", res["message"])
        self.assertEqual([self.prowlarr.records[f"/indexer/{i}"]["priority"] for i in (8, 5, 9)], [10, 40, 3])
        fx = [r["fix"] for r in self.journal() if r.get("phase") == "ok"]
        self.assertEqual([(f["do"], f["target"], f["before"], f["after"]) for f in fx],
                         [("indexer-priority", 8, 25, 10), ("indexer-priority", 5, 25, 40)])
        self.run_act(do="indexer-priority", target="8", value="25")              # Undo, through its own gate
        self.assertEqual(self.prowlarr.records["/indexer/8"]["priority"], 25)

    def test_an_indexer_gone_from_prowlarr_is_skipped_and_named(self):
        del self.prowlarr.records["/indexer/5"]                                   # Slow, deleted in Prowlarr since
        stamp = T.scorecard_stamp(AT)
        p = self.run_act(do="indexer-suggested", target=stamp, preview=True)["preview"]
        self.assertEqual([r["name"] for r in p["rows"]], ["Fast", "Moved"])
        self.assertIn("No longer in Prowlarr: Slow.", p["note"])
        res = self.run_act(do="indexer-suggested", target=stamp)
        self.assertIn("no longer in Prowlarr: Slow", res["message"])
        self.assertEqual(res["done"], [{"id": 8, "name": "Fast", "after": 10}])
        self.assertEqual(self.prowlarr.records["/indexer/8"]["priority"], 10)

    def test_one_prowlarr_refuses_to_save_is_named_and_the_rest_go_on(self):
        self.prowlarr.fail_test = {8}                                             # the first of the batch
        res = self.run_act(do="indexer-suggested", target=T.scorecard_stamp(AT))
        self.assertEqual([self.prowlarr.records[f"/indexer/{i}"]["priority"] for i in (8, 5)], [25, 40])
        self.assertEqual(res["done"], [{"id": 5, "name": "Slow", "after": 40}])   # what the page lays over the scorecard
        self.assertIn("Not changed: Fast (Prowlarr tested it and refused the save: Unable", res["message"])
        self.prowlarr.fail_test, self.prowlarr.records["/indexer/5"]["priority"] = {5, 8}, 25
        with self.assertRaisesRegex(T.Abort, "Not changed: Fast, Slow"):
            self.run_act(do="indexer-suggested", target=T.scorecard_stamp(AT))

    def test_another_read_error_stops_it(self):
        real = self.prowlarr.get

        def get(path, *a, **k):
            if path == "/indexer/5":
                raise RuntimeError("GET /indexer/5: HTTP 500 boom")
            return real(path, *a, **k)
        self.prowlarr.get = get
        with self.assertRaises(T.Abort):
            self.run_act(do="indexer-suggested", target=T.scorecard_stamp(AT), preview=True)
        self.assertEqual(self.prowlarr.sent, [])

    def test_a_preview_with_nothing_to_change_is_refused(self):
        for i, pr in ((8, 3), (5, 3)):                    # both changed in Prowlarr since: every row would stay
            self.prowlarr.records[f"/indexer/{i}"]["priority"] = pr
        with self.assertRaises(T.Abort):
            self.run_act(do="indexer-suggested", target=T.scorecard_stamp(AT), preview=True)
        self.assertEqual(self.prowlarr.sent, [])

    def test_an_older_page_is_refused(self):
        with self.assertRaises(T.Abort):
            self.run_act(do="indexer-suggested", target="20261201000000")
        with self.assertRaises(T.Abort):
            self.run_act(do="indexer-suggested", target="")
        self.assertEqual(self.prowlarr.sent, [])

    def test_page_sends_only_the_stamp(self):
        svc = S.Service.__new__(S.Service)
        svc.cfg = {}
        args, _ = svc.act_args({"do": "indexer-suggested", "target": "20261213072005"})
        self.assertEqual(args, ["act", "--do=indexer-suggested", "--target=20261213072005"])
        for bad in ("8=10", "20261213", "8,5"):
            with self.assertRaises(ValueError):
                svc.act_args({"do": "indexer-suggested", "target": bad})
        with self.assertRaises(ValueError):
            svc.act_args({"do": "indexer-suggested", "target": "20261213072005", "value": "10"})

    def test_more_than_a_batch_takes_two_presses(self):
        # 25 suggestions: the first press sets 20, the second the other 5 (the 20 already set don't use it up)
        rows, health = [], []
        for i in range(100, 125):
            self.prowlarr.records[f"/indexer/{i}"] = AB.indexer(i, f"ix{i}")
            rows.append({"indexer": f"ix{i}", "priority": 25, "suggest": 30})
            health.append({"id": i, "name": f"ix{i}"})
        with open(os.path.join(self.tmp, "scorecard.json"), "w") as fh:
            json.dump({"at": AT, "indexers": rows, "indexer_health": {"rows": health}}, fh)
        stamp = T.scorecard_stamp(AT)
        first = self.run_act(do="indexer-suggested", target=stamp)
        self.assertEqual(len(first["done"]), T.FIX_TARGETS_MAX)
        second = self.run_act(do="indexer-suggested", target=stamp)
        self.assertEqual([d["name"] for d in second["done"]], [f"ix{i}" for i in range(120, 125)])
        acted = {d["id"]: d["after"] for d in first["done"]}
        rep = {"at": AT, "indexers": [dict(r, set_now=True) if int(r["indexer"][2:]) in acted else r for r in rows],
               "indexer_health": {"rows": health}}
        self.assertEqual(S.scorecard_batch_list(rep), [f"ix{i}" for i in range(120, 125)])   # the page's count agrees


class Shown(unittest.TestCase):
    REP = {"at": AT, "indexers": [{"indexer": "Fast, Ltd", "priority": 25, "suggest": 10},
                                  {"indexer": "Slow", "priority": 20, "suggest": 30}],
           "indexer_health": {"rows": [{"id": 8, "name": "Fast, Ltd"}, {"id": 5, "name": "Slow"}]}}

    def test_set_priorities_show_at_once_by_id(self):
        import datetime
        later, earlier = datetime.datetime(2026, 12, 13, 18, 0), datetime.datetime(2026, 12, 13, 6, 0)
        r = S.scorecard_acted_over(self.REP, {8: (later, "indexer-priority", "10")})
        self.assertEqual((r["indexers"][0]["priority"], r["indexers"][0]["set_now"]), (10, True))   # ", " survives
        old = S.scorecard_acted_over(self.REP, {8: (earlier, "indexer-priority", "10")})
        self.assertEqual(old["indexers"][0]["priority"], 25)
        # Disable… is not a priority
        self.assertNotIn("set_now", S.scorecard_acted_over(self.REP, {8: (later, "indexer-disable", "off")})["indexers"][0])

    def test_the_count_is_arrtools_rule(self):
        rep = {"at": AT, "indexers": [{"indexer": "Fast, Ltd", "priority": 25, "suggest": 10},
                                      {"indexer": "Twin", "priority": 20, "suggest": 30},
                                      {"indexer": "Wild", "priority": 20, "suggest": 99}],
               "indexer_health": {"rows": [{"id": 8, "name": "Fast, Ltd"}, {"id": 5, "name": "Twin"},
                                           {"id": 6, "name": "Twin"}, {"id": 7, "name": "Wild"}]}}
        # two Prowlarr indexers share "Twin" and 99 is no priority: arrtool sets neither, so the button doesn't count them
        self.assertEqual(S.scorecard_batch_list(rep), ["Fast, Ltd"])
        self.assertIn("Set the suggested priorities (1)…", S.render_scorecard(rep))
        many = {"at": AT, "indexers": [{"indexer": f"I{k}", "priority": 25, "suggest": 10} for k in range(30)],
                "indexer_health": {"rows": [{"id": k + 1, "name": f"I{k}"} for k in range(30)]}}
        self.assertEqual(len(S.scorecard_batch_list(many)), T.FIX_TARGETS_MAX)
        self.assertIn(f"Set the suggested priorities ({T.FIX_TARGETS_MAX})…", S.render_scorecard(many))

    def test_row_button_only_without_the_batch_button(self):
        fl = {"prowlarr": {"indexer_health": {"rows": [{"id": 5, "name": "Slow", "enable": True, "priority": 20,
                                                        "flags": ["SLOW"]}]}}}
        h = S.render_scorecard(self.REP, fleet=fl)
        self.assertIn("id=suggested", h)
        self.assertIn("Set the suggested priorities (2)…", h)
        table = h[h.index("<h2>" + S.IX_RESULTS_HEAD):h.index("id=suggested")]
        self.assertNotIn("value='indexer-priority'", table)
        lead = S.indexers_lead(self.REP, fl)
        # the lead points to the button; what it sets (and that the row's button sets 50) is said under the table
        # round 26 (I7): the lead names every priority the button sets, not only this indexer's
        self.assertIn("2 suggested priority changes", lead)
        self.assertIn(": <a href='#suggested'>see them below ↓</a>.", lead)            # M24 (1.0.6)
        self.assertNotIn("…</a>.", lead)
        self.assertNotIn("Suggested: priority", lead)
        # Set priority to 50 (lowest)… is explained once, under the health table, not again under the scorecard
        self.assertNotIn("Set priority to 50 (lowest)… on an indexer&#x27;s health row sets 50, the lowest, instead", h)
        # no ids in the scorecard: no batch button, the row's own button and the old words stay
        no_stamp = dict(self.REP, at="")
        h3 = S.render_scorecard(no_stamp, fleet=fl)
        self.assertNotIn("id=suggested", h3)
        self.assertIn("Set priority to 50 (lowest)…", h3)
        self.assertNotIn("#suggested", S.indexers_lead(no_stamp, fl))


class AfterRestart(C.ServiceBase):
    def test_set_just_now_comes_from_the_journal(self):
        import datetime
        self.clock.t = datetime.datetime(2026, 12, 13, 9, 0)
        svc = self.service(jobs={})                               # a fresh Service: nothing in memory
        rep = {"at": AT, "indexers": [{"indexer": "Fast", "priority": 25, "suggest": 10},
                                      {"indexer": "Slow", "priority": 25, "suggest": 40}],
               "indexer_health": {"rows": [{"id": 8, "name": "Fast"}, {"id": 5, "name": "Slow"}]}}
        os.makedirs(os.path.join(svc.state_dir, "journals"), exist_ok=True)
        with open(os.path.join(svc.state_dir, "scorecard.json"), "w") as fh:
            json.dump(rep, fh)
        self.assertEqual(len(S.scorecard_batch_list(svc.report("scorecard"))), 2)
        fix = {"do": "indexer-priority", "via": "indexer-suggested", "instance": "", "target": 8, "name": "Fast",
               "field": "priority", "before": 25, "after": 10}
        lines = [{"at": "2026-12-13T08:00:00", "phase": "attempt", "fix": fix},
                 {"at": "2026-12-13T08:00:01", "phase": "ok", "fix": fix},
                 # older than the scorecard: already in it, so not "set just now"
                 {"at": "2026-12-13T07:00:00", "phase": "ok", "fix": dict(fix, target=5, name="Slow", after=40)}]
        with open(os.path.join(svc.state_dir, "journals", "actions-20261213.jsonl"), "w") as fh:
            fh.write("".join(json.dumps(x) + "\n" for x in lines))
        got = svc.report("scorecard")
        fast = next(r for r in got["indexers"] if r["indexer"] == "Fast")
        self.assertEqual((fast["priority"], fast.get("set_now")), (10, True))
        self.assertFalse(next(r for r in got["indexers"] if r["indexer"] == "Slow").get("set_now"))
        self.assertEqual(S.scorecard_batch_list(got), ["Slow"])                     # the count is reduced
        h = S.render_scorecard(got)
        self.assertIn("Set the suggested priorities (1)…", h)
        self.assertIn("set just now", h)


if __name__ == "__main__":
    unittest.main()
