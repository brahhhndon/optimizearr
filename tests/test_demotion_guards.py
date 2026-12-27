"""FILES DEMOTED says which files the score-drift guard will hold once the plan is applied (backlog 84): by the guard's
own rule, only when the stored grab history is sure of it, and with the count, the tick and the digest as they were."""
import json
import os
import sys
import time
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.dirname(HERE))
import _testenv  # noqa: E402,F401  each test starts clean (tests/_testenv.py)
import arrtool as T  # noqa: E402
import service as S  # noqa: E402
import test_demotions as TD  # noqa: E402

ADDED = "2026-11-14T10:00:00Z"
AFTER = 650                         # what the demoted file scores after the plan (3760 before it)


class DriftAfterApply(TD.Demotions):
    def setUp(self):
        super().setUp()
        self.before_the_data_change()
        self.snapshot(fid=5, added=ADDED)

    def put(self, name, data):
        with open(T.state_path(self.model, name), "w") as fh:
            json.dump(data, fh)

    def grabbed(self, score, source="Rss", fid=5, release=TD.TIGOLE_UTR):
        rec = {"id": 1, "eventType": "downloadFolderImported", "movieId": self.hacksaw["id"], "date": ADDED,
               "sourceTitle": release, "downloadId": "d1", "data": {"fileId": str(fid),
                                                                          "customFormatScore": str(score)}}
        grab = dict(rec, id=2, eventType="grabbed", data={"customFormatScore": str(score), "releaseSource": source})
        c = T.provenance_update({}, [rec, grab], "radarr", time.time())
        self.put(T.PROV_FILE, {"schema": 1, "instances": {TD.RADARR: dict(c, app="radarr", read=T.PROV_READ,
                                                                         read_to="2026-12-01T00:00:00Z")}})
        return T.provenance_index(c)

    def held(self):
        """(what the plan says holds the file, its demotions, its printed text)"""
        _, plan, out = self.plan()
        d = plan["demotions"]
        self.assertEqual((d["total"], d["needed"]), (1, True), out)
        self.assertIn("--confirm-demotions", out.split("apply with:")[1])
        r = d["instances"][TD.RADARR]
        ex = r["causes"]["format changed"]["examples"][0]
        self.assertEqual((ex["score_from"], ex["score_to"]), (3760, AFTER))
        self.assertEqual(r.get("held") or {}, {ex["held"]: 1} if ex.get("held") else {})
        return ex.get("held"), d, out

    def test_past_the_line_is_marked_and_nothing_else_changes(self):
        got, plain, _ = self.held()                              # no grab history: nothing is known
        self.assertIsNone(got)
        self.grabbed(3760)
        got, d, out = self.held()
        self.assertEqual(got, "moved")
        self.assertEqual(d["digest"], plain["digest"])
        self.assertIn("1 of them held after Apply (the score moved since the grab): the upgrade search leaves them", out)
        h = S.render_demotions(S.plan_demotions_of({"demotions": d}))
        self.assertIn("The upgrade search leaves it alone:", h)
        self.assertIn("held after Apply (the score moved since the grab)", h)
        self.assertIn("RSS has no such guard", h)
        self.assertNotIn("The upgrade search and RSS may", h)

    def test_a_first_apply_gives_no_advice_about_a_rank_move(self):
        """1.2.3 (U1-5): on a library's first full Apply nobody moved a rank; what to do instead is said"""
        dm = S.plan_demotions_of({"demotions": self.held()[1]})
        pd = {"demotions": dm, "libraries": [{"instance": n, "setup": "first"} for n in dm["instances"]]}
        self.assertTrue(S.plan_all_first(pd))
        h = S.render_demotions(dm, first=True)
        self.assertNotIn("undo the rank move", h)
        self.assertIn("<b>Stage: Keep this copy</b>", h)
        self.assertFalse(S.plan_all_first(dict(pd, libraries=[{"instance": n} for n in dm["instances"]])))
        self.assertIn("undo the rank move", S.render_demotions(dm))
        self.assertIn("first full setup here", S.apply_confirm_text({}, pd, {}))

    def test_the_confirm_says_what_its_undo_leaves(self):
        """1.2.3 (F4-1): an Apply that unmonitors titles says, before it, that Restore doesn't turn them on again"""
        lib = {"instance": "radarr", "mode": "tiered", "changes": 2, "summary": {"other": 2}}
        want = "Restore… also monitors the titles again that this Apply unmonitors (Leaving Soon)"
        words = S.plan_other_words({"unmonitor": [{"id": 1}, {"id": 2}]})
        self.assertIn(want, S.apply_confirm_text({}, {"libraries": [dict(lib, other_words=words)]}, {}))
        self.assertNotIn(want, S.apply_confirm_text({}, {"libraries": [dict(lib, other_words=["quality sizes"])]}, {}))

    def test_the_line_is_the_guards_own(self):
        for score in (900, AFTER + T.DRIFT_STEP, AFTER + T.DRIFT_STEP + 1, 3760):
            with self.subTest(grabbed=score):
                index = self.grabbed(score)
                f = {"id": 5, "dateAdded": ADDED, "customFormatScore": AFTER, "customFormats": []}
                guard = dict(T.hold_reasons({}, [f], [f], [f], {"cutoffFormatScore": 3700, "formatItems": []}, "1080p",
                                            {"sw": {}, "prov": index, "compact_names": set()}, "radarr",
                                            self.hacksaw["id"]))
                self.assertEqual(self.held()[0] == "moved", "drift" in guard)
        self.assertIn("drift", guard)

    def test_not_past_the_line_still_warns(self):
        self.grabbed(AFTER + T.DRIFT_STEP)
        got, d, _ = self.held()
        self.assertIsNone(got)
        self.assertIn("The upgrade search and RSS may replace them",
                      S.render_demotions(S.plan_demotions_of({"demotions": d})))

    def test_the_guard_off_never_marks(self):
        self.grabbed(3760)
        self.model.c["sweep"] = dict(self.model.c.get("sweep") or {}, respect_score_drift=False)
        self.assertIsNone(self.held()[0])

    def test_it_works_with_the_hand_picked_guard_off(self):
        self.grabbed(3760)
        self.model.c["sweep"] = dict(self.model.c.get("sweep") or {}, respect_handpicked=False)
        self.assertEqual(self.held()[0], "moved")

    def test_a_hand_picked_file_keeps_its_own_words(self):
        self.grabbed(3760, source="InteractiveSearch")
        self.assertEqual(self.held()[0], "handpicked")

    def test_an_upgrade_the_owner_allowed_is_not_held(self):
        self.grabbed(3760)
        key = f"{TD.RADARR}:{self.hacksaw['id']}:"
        self.put("sweep-meta.json", {key: {"allow": {"guards": ["drift"], "fp": "0" * 16, "at": ADDED}}})
        self.assertIsNone(self.held()[0])
        self.put("sweep-meta.json", {key: {"allow": {"guards": ["compact"], "fp": "0" * 16, "at": ADDED}}})
        self.assertEqual(self.held()[0], "moved")

    def test_another_files_import_marks_nothing(self):
        self.grabbed(3760, fid=6)
        self.assertIsNone(self.held()[0])

    def test_an_audit_that_kept_no_file_date_marks_nothing(self):
        self.grabbed(3760)
        self.snapshot()
        self.assertIsNone(self.held()[0])

    def test_a_format_that_cant_be_judged_offline_may_add_its_points(self):
        self.grabbed(1300)                                       # 650 lower: past the line
        self.assertEqual(self.held()[0], "moved")
        self.radarr.cfs.append({"id": 9001, "name": "Mine German", "includeCustomFormatWhenRenaming": False,
                                "specifications": [{"name": "l", "implementation": "LanguageSpecification",
                                                    "negate": False, "required": True,
                                                    "fields": [{"name": "value", "value": 4}]}]})
        self.prof["formatItems"].append({"format": 9001, "name": "Mine German", "score": 200})
        self.assertIsNone(self.held()[0])                        # it may score 850: not sure, so it warns

    def test_the_tools_own_low_score_is_no_drift(self):
        """the same exception the guard makes (label_cost_reader)"""
        release = "Made.Up.Harbor.2016.1080p.BluRay.x264-CtrlHD"
        self.grabbed(1965, release=release)
        label = T.replace_label(self.model)[1]
        name = "Made Up Harbor (2016) [Bluray-1080p][x264]-CtrlHD.mkv"
        f = {"item": self.hacksaw["id"], "season": None, "fid": 5, "added": ADDED, "name": name, "file": name,
             "scene": False, "group": label, "size": 9 * 1024 ** 3, "res": 1080}
        ask = T.demotion_drift(self.model)
        cost = T.label_cost_reader(self.model, TD.RADARR, "radarr")(
            {"id": 5, "relativePath": name, "releaseGroup": label, "size": f["size"],
             "quality": {"quality": {"resolution": 1080}}}, release, "1080p")
        self.assertGreater(cost, 500)
        self.assertFalse(ask(TD.RADARR, "radarr", None, f, 1965 - cost, "1080p"))
        self.assertTrue(ask(TD.RADARR, "radarr", None, f, 1965 - cost - 501, "1080p"))
        self.assertTrue(ask(TD.RADARR, "radarr", None, dict(f, group="CtrlHD"), 1965 - cost, "1080p"))


class WhatIf(DriftAfterApply):
    """What if counts the files the score-drift guard will hold, by the same rule"""
    def counts(self, own=None, **row):
        name = "Made.Up.Harbor.2016.1080p.BluRay.x265-SEV"
        r = dict({"item": self.hacksaw["id"], "title": "Made Up Harbor", "year": 2016, "season": None, "name": name,
                  "file": name + ".mkv", "scene": False, "group": "SEV", "size": 8 * 1024 ** 3, "res": 1080, "codec": "x265",
                  "profile": "1080p", "monitored": True, "src": "bluray", "fid": 5, "added": ADDED}, **row)
        lib = {"app": "radarr", "files": [r]}
        if own is not False:
            lib["own"] = dict({"formats": [], "scores": {}, "unread": []}, **(own or {}))
        T.write_snapshot(self.model, "snapshot-files.json.gz", {TD.RADARR: lib})
        got = T.what_if(self.model, [("SEV", "none")], self.model.state_dir)["instances"][TD.RADARR]
        self.assertEqual(got["counts"]["files_down"], 1)
        self.to = got["files"][0]["score_to"]
        return got["counts"].get("files_down_held", 0)

    def test_what_if_counts_a_file_the_guard_will_hold(self):
        self.assertEqual(self.counts(), 0)                       # no grab history: nothing is known
        self.grabbed(4200)
        self.assertEqual(self.counts(), 1)
        self.grabbed(T.DRIFT_FROM_MIN - 1)                       # the guard's own floor
        self.assertEqual(self.counts(), 0)
        self.grabbed(T.DRIFT_FROM_MIN)
        self.assertEqual(self.counts(), 1)
        self.grabbed(4200, fid=6)                                # another file's import
        self.assertEqual(self.counts(), 0)

    def test_what_if_stays_unsure_where_the_plan_does(self):
        self.grabbed(4200)
        self.counts()
        room = 4200 - T.DRIFT_STEP - self.to
        self.assertEqual(self.counts(own={"scores": {"1080p": {"Mine": room}}}), 0)       # its own format may add as much
        self.assertEqual(self.counts(own={"scores": {"1080p": {"Mine": -room}}}), 1)
        self.assertEqual(self.counts(own={"unread": ["Mine German"]}), 0)
        self.assertEqual(self.counts(own=False), 0)              # an audit from before those were kept
        self.model.c["sweep"] = dict(self.model.c.get("sweep") or {}, respect_score_drift=False)
        self.assertEqual(self.counts(), 0)


for _n in [n for n in dir(DriftAfterApply) if n.startswith("test_") and n not in vars(WhatIf)]:
    setattr(WhatIf, _n, None)

# the inherited cases run in their own module
for _n in [n for n in dir(TD.Demotions) if n.startswith("test_")]:
    setattr(DriftAfterApply, _n, None)
del _n

if __name__ == "__main__":
    unittest.main()
