"""1.1.0 (backlog 34): the setup wizard's map of a new owner's own formats onto the ladder. The plan records, read-only,
what it does with each format a library already has (kept, replaced, renamed, deleted, held), its scores now and after,
what the ladder adds (the file-only formats of the 1.0.9 rollout's round 2 apart) and the profiles whose Upgrades
Allowed it turns on, even on a round-1 plan that holds every other change. The page (/wizard?map=1) shows it and links
only to controls that already exist: no form, no write. In-memory arrs and made-up names only.
Run: python3 -m unittest tests.test_wizard_ladder_map -v"""
import copy
import json
import os
import re
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
sys.path.insert(0, HERE)
import _testenv  # noqa: E402,F401  each test starts clean (tests/_testenv.py)
import arrtool as T  # noqa: E402
import service as S  # noqa: E402
import test_adversarial as RV  # noqa: E402
import test_file_marker_gate as FM  # noqa: E402
import test_setup_wizard as W  # noqa: E402

FATES = set(S.WIZ_MAP_FATES)


def own(cf_id, name, specs=None):
    return {"id": cf_id, "name": name, "includeCustomFormatWhenRenaming": False,
            "specifications": specs or [T.spec("x", "ReleaseTitleSpecification", r"\bQuietbay\b")]}


class MapInThePlan(RV.Base):
    def live(self):
        return T.read_live(self.radarr, "radarr")

    def test_every_live_format_has_one_row_with_a_known_fate(self):
        live = self.live()
        ops, _ = T.plan_instance(self.model, "radarr", "radarr", live)
        m = ops["ladder_map"]
        self.assertEqual(sorted(f["name"] for f in m["formats"]), sorted(c["name"] for c in live["cfs"]))
        self.assertTrue(all(f["fate"] in FATES for f in m["formats"]))
        for f in m["formats"]:
            for row in f["scores"]:
                self.assertEqual(len(row), 3)
        self.assertEqual(T.count_ops(ops), T.count_ops(dict(ops, ladder_map=None)))      # a record, never a change

    def test_owners_formats_renamed_deleted_held_kept(self):
        live = self.live()
        # yours, under an old name the ladder adopts ('x265 Sev' -> 'x265 SEV'), with the ladder's one gone
        sev = next(c for c in live["cfs"] if c["name"] == "x265 SEV")
        live["cfs"] = [c for c in live["cfs"] if c["name"] != "x265 SEV"] + [dict(copy.deepcopy(sev), name="x265 Sev")]
        live["cfs"] += [own(9001, "Quietbay scored"), own(9002, "Quietbay unused"), own(9003, "Quietbay mine")]
        for p in live["profiles"]:
            for fi in p["formatItems"]:
                if fi["name"] == "x265 SEV":
                    fi["name"] = "x265 Sev"
            if any(fi["score"] for fi in p["formatItems"]):
                p["formatItems"] += [{"format": 9001, "name": "Quietbay scored", "score": 75},
                                     {"format": 9002, "name": "Quietbay unused", "score": 0},
                                     {"format": 9003, "name": "Quietbay mine", "score": 0}]
        self.model.c["instances"]["radarr"]["keep_formats"] = ["Quietbay mine"]
        self.model.c.setdefault("decisions", {})["delete_unmanaged_formats"] = False
        ops, _ = T.plan_instance(self.model, "radarr", "radarr", live)
        by = {f["name"]: f for f in ops["ladder_map"]["formats"]}
        self.assertEqual((by["x265 Sev"]["fate"], by["x265 Sev"]["to"]), ("renamed", "x265 SEV"))
        self.assertEqual(by["Quietbay scored"]["fate"], "kept_scored")
        self.assertTrue(all(s[1] == 75 and s[2] == 75 for s in by["Quietbay scored"]["scores"]))
        self.assertEqual(by["Quietbay unused"]["fate"], "held_delete")
        self.assertEqual(by["Quietbay mine"]["fate"], "kept_choice")
        self.model.c["decisions"]["delete_unmanaged_formats"] = True
        ops, _ = T.plan_instance(self.model, "radarr", "radarr", live)
        by = {f["name"]: f for f in ops["ladder_map"]["formats"]}
        self.assertEqual(by["Quietbay unused"]["fate"], "deleted")
        self.assertIn("score 0", by["Quietbay unused"]["why"])
        self.assertTrue(all(s[2] is None for s in by["Quietbay unused"]["scores"]))

    def test_read_only_library_has_no_map(self):
        self.model.c["instances"]["radarr"]["mode"] = "protect"
        ops, _ = T.plan_instance(self.model, "radarr", "radarr", self.live())
        self.assertNotIn("ladder_map", ops)


class MapOnRoundOne(FM.Base):
    def test_round_one_holds_the_changes_but_keeps_the_map(self):
        rc, out = self.run_cmd(T.cmd_plan)
        self.assertEqual(rc, 0, out)
        ops = self.plan_ops(out)
        self.assertEqual(ops["rollout"]["stage"], "P0")
        self.assertEqual(ops["profile_update"], [])                       # held until round 2
        m = ops["ladder_map"]
        self.assertIn(T.FILE_MARKER_CF, m["file_only"])
        self.assertIn(FM.KEPT, m["file_only"])                            # round 2's file-only format
        self.assertIn(FM.KEPT, m["added"])
        t2 = self.model.d["x264_tier_cf"]["t2"]
        row = next(f for f in m["formats"] if f["name"] == t2)
        self.assertEqual(row["scores"][0][1], FM.PRE_109_SCORES["t2"])
        self.assertNotEqual(row["scores"][0][2], row["scores"][0][1])     # round 2 re-scores it
        # apply re-derives the same ops, map included: round 1 still applies
        rc, out = self.run_cmd(T.cmd_apply, planfile=self.plan_file(out))
        self.assertEqual(rc, 0, out)


def lib(**kw):
    m = {"formats": [{"name": "x265 Sev", "scores": [["HD-1080p", 1900, 2100]], "fate": "renamed", "to": "x265 SEV"},
                     {"name": "Old LQ", "scores": [["HD-1080p", -100, None]], "fate": "deleted",
                      "why": "superseded by 'LQ'"},
                     {"name": "Quietbay unused", "scores": [], "fate": "held_delete"},
                     {"name": "Quietbay scored", "scores": [["HD-1080p", 75, 75]], "fate": "kept_scored"},
                     {"name": "LQ", "scores": [["HD-1080p", -10000, -10000]], "fate": "ladder"}],
         "more": 0, "added": ["x265 Prof", T.FILE_MARKER_CF, FM.KEPT], "file_only": [T.FILE_MARKER_CF, FM.KEPT],
         "upgrades_on": ["HD-1080p"]}
    return dict({"instance": "radarr", "mode": "tiered", "map": m, "rollout": {"stage": "P0", "held": True},
                 "own": [{"name": "x265 Sev", "to": "x265 SEV", "how": "renamed"},
                         {"name": "Old LQ", "to": None, "how": "deleted", "why": "superseded by 'LQ'"}]}, **kw)


PD = {"libraries": [lib(), {"instance": "radarr4k", "mode": "protect"}],
      "foreign": [{"instance": "radarr", "name": "Quietbay scored", "profiles": [["HD-1080p", 75]]}], "deletes": []}
CFG = {"instances": {"radarr": {"app": "radarr", "mode": "tiered"}, "radarr4k": {"app": "radarr", "mode": "protect"}}}


def text(h):
    return re.sub(r"\s+", " ", S.html.unescape(re.sub(r"<[^>]+>", " ", h)))


class MapPage(unittest.TestCase):
    def test_each_format_its_fate_and_scores(self):
        h = S.render_wizard_map(PD, CFG, plan_at="2026-12-17T09:00:00", plan_rc=0)
        t = text(h)
        for words in ("x265 Sev", "Becomes the ladder's x265 SEV", "HD-1080p: 1,900 → 2,100",
                      "Deleted: the ladder's LQ replaces it", "HD-1080p: -100 → deleted",
                      "deleting unused formats is off", "Its points add to or take away from the ladder's", "kept, no change (already the ladder's)",
                      "1 format: renamed", "1 format: held", "This plan is round 1 of 2",
                      "Round 2 makes the changes listed here", "Upgrades Allowed turned on",
                      "Read only, so not planned: radarr4k", "Nothing is sent until you press Apply on Changes"):
            self.assertIn(words, t)
        # the file-only formats are said apart from the rest the ladder adds
        self.assertIn("The ladder adds 1 format", t)
        self.assertIn("File-only formats round 2 adds (1)", t)           # the marker is round 1's, said above
        self.assertIn("Round 1 adds only File on disk", t)

    def test_links_to_existing_controls_and_no_form(self):
        h = S.render_wizard_map(PD, CFG, plan_rc=0)
        h = h[h.index("<div class=content>"):h.index("</main>")]          # the page's own part, not its frame
        self.assertNotIn("<form", h)
        self.assertNotIn("<button", h)
        self.assertIn("href='/changes#own-radarr-0'", h)                   # Keep mine separate on its row
        self.assertIn("href='/changes#fmt-radarr-0'", h)                   # Keep it scored / stop scoring
        for href in ("/changes#own-formats", "/changes#formats", "/what-if", "/changes#add", "/changes#plan"):
            self.assertIn(f"href='{href}'", h)

    def test_states_before_a_map(self):
        self.assertIn("A plan is being made", text(S.render_wizard_map(None, CFG, busy=True)))
        self.assertIn("No plan yet", text(S.render_wizard_map(None, CFG)))
        self.assertIn("The plan didn't finish", text(S.render_wizard_map(None, CFG, plan_rc=1)))
        ro = {"instances": {"radarr": {"app": "radarr", "mode": "protect"}}}
        self.assertIn("Nothing is managed yet", text(S.render_wizard_map(None, ro)))
        old = {"libraries": [lib(map=None)]}
        self.assertIn("Make a new plan on Changes", text(S.render_wizard_map(old, CFG, plan_rc=0)))

    def test_an_old_plan_is_said_once_at_the_top(self):
        # A5: every library of a 1.0.10 plan has no map: one notice with a link, not one sentence a card
        a, b = lib(map=None), lib(map=None)
        b["instance"] = "sonarr"
        h = S.render_wizard_map({"libraries": [a, b]}, CFG, plan_rc=0)
        t = text(h)
        self.assertEqual(t.count("Make a new plan"), 2)                   # the heading and its one link
        self.assertIn("Not shown: radarr, sonarr.", t)
        self.assertEqual(h.count("href='/changes#plan'"), 1)
        self.assertNotIn("This plan was made before", t)

    def test_plan_time_in_the_pages_date_style(self):
        h = S.render_wizard_map(PD, CFG, plan_at="2026-12-17T09:00:00", plan_rc=0)
        self.assertIn("title='2026-12-17 09:00'", h)
        self.assertNotIn("Plan made 2026-12-17 09:00", text(h))

    def test_heading_matches_the_link_to_it(self):
        self.assertIn(f"<h1>{S.SETUP_MAP_WORDS}</h1>", S.render_wizard_map(PD, CFG, plan_rc=0))
        self.assertIn("A plan was applied before", text(S.render_wizard_map(PD, CFG, plan_rc=0, applied=True)))

    def test_rounds_in_words(self):
        self.assertEqual(S.wiz_map_rollout({"stage": "P2", "held": False}, []), [])
        self.assertIn("Round 1 is applied.", S.wiz_map_rollout({"stage": "P1", "held": True}, []))
        self.assertIn("round 2", " ".join(S.wiz_map_rollout({"stage": "P1", "held": False}, [])))
        self.assertIn("This plan adds them.", S.wiz_map_rollout(None, ["x"])[-1])
        # code review 2 (new 2): an update's new marker formats are not "round 2" of the 1.0.9 rollout
        held = S.wiz_map_rollout({"stage": "P1", "held": True, "update": True}, ["x"])
        self.assertEqual(held[0], "New formats in this update rely on the file marker.")
        self.assertFalse(any("ound 1" in x or "ound 2" in x for x in held), held)
        checked = S.wiz_map_rollout({"stage": "P1", "held": False, "update": True}, [])
        self.assertIn("The file marker was checked on your library. This plan adds them.", checked)
        self.assertFalse(any("round 2" in x for x in checked), checked)

    def test_done_page_links_the_map(self):
        st = {"jobs": {}, "audit": {}, "checklist": []}
        h = S.render_wizard_done(st, {}, {}, [], ["radarr"], {"rc": 0, "libraries": []})
        self.assertNotIn("part 1 of 2", h)
        # UI-FIRSTRUN-5.3: the first plan is one of two, said where its change total is
        lib = {"instance": "radarr", "changes": 1, "rollout": {"stage": "P1", "held": True}}
        self.assertIn("part 1 of 2", S.render_wizard_done(st, {}, {}, [], ["radarr"], {"rc": 0, "libraries": [lib]}))
        lib["rollout"]["held"] = False
        self.assertNotIn("part 1 of 2", S.render_wizard_done(st, {}, {}, [], ["radarr"], {"rc": 0, "libraries": [lib]}))
        self.assertIn(f"href='{S.WIZARD_MAP_PATH}'", h)


class MapRoute(W.Page):
    def test_get_reads_the_plan_file_and_writes_nothing(self):
        self.start(W.local())
        ops = {"instance": "radarr", "app": "radarr", "mode": "tiered", "cf_create": [], "cf_update": [],
               "cf_delete": [], "profile_create": [], "profile_update": [], "profile_delete": [], "qdef_update": None,
               "mm_update": None, "moves": [], "notes": [], "ladder_map": lib()["map"],
               "rollout": {"stage": "P2", "held": False}}
        path = os.path.join(self.svc.state_dir, "plan-test.json")
        with open(path, "w") as fh:
            json.dump({"instances": {"radarr": {"ops": ops}}}, fh)
        self.svc.plan_result = {"file": path, "rc": 0, "at": "2026-12-17T09:00:00"}
        before = _testenv.read(self.svc.config_path)
        c, body, _ = self.req("GET", "/wizard?map=1", self.h)
        self.assertEqual(c, 200)
        t = text(body.decode())
        self.assertIn(S.SETUP_MAP_WORDS, t)
        self.assertIn("Becomes the ladder's x265 SEV", t)
        self.assertEqual(_testenv.read(self.svc.config_path), before)
        with self.svc.lock:
            self.assertNotIn("apply", list(self.svc.queue))


if __name__ == "__main__":
    unittest.main()
