"""1.1.0 backlog 29, read-only: the room a Managed library leaves for the owner's own formats (about 20 on Radarr and
40 on Sonarr since the 1.0.9 scoring), which of the owner's own formats use it (custom_formats in the config, and
formats only in the arr that still carry a positive score in a scored profile), in the plan's JSON and on Profiles.
Made-up names only. Nothing here writes."""
import copy, os, sys, unittest
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
sys.path.insert(0, HERE)
import _testenv  # noqa: E402,F401  each test starts clean (tests/_testenv.py)
import arrtool as T  # noqa: E402
import service as S  # noqa: E402
import test_adversarial as RV  # noqa: E402


def own_cf(name, score):
    return {"name": name, "score": score, "specifications": [
        T.spec("Example", "ReleaseTitleSpecification", r"\bEXAMPLEOWN\b")]}


class Room(RV.Base):
    def test_room_is_the_headroom_with_no_own_format_counted(self):
        for n in ("radarr", "sonarr"):
            r = T.own_format_room(self.model, n)
            self.assertEqual(r["room"], T.cf_score_headroom(self.model, n), n)
            self.assertEqual((r["used"], r["left"], r["formats"]), (0, r["room"], []), n)
            self.assertTrue(0 < r["room"] < 100, (n, r["room"]))        # 1.0.9: tens, not hundreds

    def test_config_formats_use_the_room_and_negatives_dont(self):
        empty = T.own_format_room(self.model, "radarr")["room"]
        self.model.c["instances"]["radarr"]["custom_formats"] = [own_cf("Mine A", 5), own_cf("Mine B", 3),
                                                                 own_cf("Mine C", -50)]
        r = T.own_format_room(self.model, "radarr")
        self.assertEqual(r["room"], empty)                              # the room doesn't move with what uses it
        self.assertEqual(r["used"], 8)
        self.assertEqual(r["left"], empty - 8)
        self.assertEqual(r["left"], T.cf_score_headroom(self.model, "radarr"))
        self.assertEqual([(f["name"], f["score"], f["from"]) for f in r["formats"]],
                         [("Mine A", 5, "config"), ("Mine B", 3, "config")])

    def test_formats_only_in_the_arr_count_at_their_highest_score_unless_zeroed(self):
        empty = T.own_format_room(self.model, "radarr")["room"]
        foreign = [{"name": "PMTP - Example", "profiles": [["HD", 2800], ["UHD", 10]]},
                   {"name": "Low one", "profiles": [["HD", -100]]},
                   {"name": "Zeroed", "profiles": [["HD", 400]], "zeroed": True}]
        r = T.own_format_room(self.model, "radarr", foreign)
        self.assertEqual([(f["name"], f["score"], f["from"]) for f in r["formats"]], [("PMTP - Example", 2800, "arr")])
        self.assertEqual(r["left"], empty - 2800)
        self.assertLess(r["left"], 0)

    def test_none_outside_a_managed_library(self):
        self.model.c["instances"]["radarr"]["mode"] = "protect"
        self.assertIsNone(T.own_format_room(self.model, "radarr"))
        self.assertIsNone(T.own_format_room(self.model, "no-such-library"))

    def test_the_plan_json_carries_it(self):
        _, plan, _ = self.plan()
        for n in ("radarr", "sonarr"):
            got = plan["instances"][n]["ops"]["own_room"]
            self.assertEqual(got["room"], T.cf_score_headroom(self.model, n), n)
        self.assertEqual(T.count_ops(plan["instances"]["radarr"]["ops"]),
                         T.count_ops(dict(plan["instances"]["radarr"]["ops"], own_room=None)))   # not a change

    def test_the_plan_lists_a_scored_format_only_in_the_arr(self):
        path, _, _ = self.plan()
        rc, out = self.run_cmd(T.cmd_apply, planfile=path, confirm_deletes=True)
        self.assertEqual(rc, 0, out)
        live = T.read_live(self.radarr, "radarr")
        live["cfs"].append({"id": 9999, "name": "PMTP - Example", "specifications": []})
        for p in live["profiles"]:
            if any(fi["score"] for fi in p["formatItems"]):
                p["formatItems"].append({"format": 9999, "name": "PMTP - Example", "score": 40})
        ops, _ = T.plan_instance(self.model, "radarr", "radarr", live)
        self.assertEqual([f["name"] for f in ops["own_room"]["formats"]], ["PMTP - Example"])
        self.assertEqual(ops["own_room"]["left"], ops["own_room"]["room"] - 40)


class OnProfiles(unittest.TestCase):
    def test_fits_is_calm(self):
        h = S.own_room_html({"room": 20, "used": 8, "left": 12, "plan": True,
                             "formats": [{"name": "Mine A", "score": 5, "from": "config"},
                                         {"name": "PMTP", "score": 3, "from": "arr"}]})
        self.assertIn("Room for your own formats:</b> 20 points together.", h)
        self.assertIn("Used: 8 points, by 2 formats.", h)
        self.assertIn("Left: 12 points.", h)
        self.assertIn("<td>PMTP</td><td class=num>3</td><td class=mut>only in Radarr/Sonarr</td>", h)
        self.assertNotIn("p-warn", h)
        self.assertNotIn("could rank above", h)
        self.assertNotIn("once a plan has read them", h)
        self.assertNotIn("; ", h)

    def test_over_the_room_says_what_can_happen(self):
        h = S.own_room_html({"room": 20, "used": 2800, "left": -2780, "plan": True,
                             "formats": [{"name": "PMTP", "score": 2800, "from": "arr"}]})
        self.assertIn("2,780 points over", h)
        self.assertIn("could rank above one from a better rank", h)
        self.assertIn("href='/changes?at=formats#formats'", h)

    def test_no_formats_and_no_plan(self):
        h = S.own_room_html({"room": 40, "used": 0, "left": 40, "formats": [], "plan": False})
        self.assertIn("40 points together", h)
        self.assertIn("None of your own formats adds points here.", h)
        self.assertIn("once a plan has read them", h)
        self.assertNotIn("Which formats use it", h)
        self.assertIn("none. A positive score", S.own_room_html({"room": 0, "used": 0, "left": 0, "formats": []}))
        for bad in (None, {}, {"room": "x"}, []):
            self.assertEqual(S.own_room_html(bad), "")

    def test_escaped(self):
        h = S.own_room_html({"room": 20, "used": 1, "left": 19, "plan": True,
                             "formats": [{"name": "<b>x</b>", "score": 1, "from": "arr"}]})
        self.assertNotIn("<b>x</b>", h)
        self.assertIn("&lt;b&gt;x&lt;/b&gt;", h)

    def test_render_profiles_shows_it_for_a_managed_library(self):
        lib = {"instance": "radarr", "app": "radarr", "mode": "tiered", "protected": False, "want": {},
               "staged": None, "live": None, "score_profiles": [],
               "own_room": {"room": 20, "used": 0, "left": 20, "formats": [], "plan": True}}
        page = S.render_profiles({"libraries": [lib, dict(lib, instance="sonarr", app="sonarr", own_room=None)]})
        self.assertEqual(page.count("Room for your own formats"), 1)


class ServiceRooms(RV.Base):
    def svc(self, plan_details):
        s = S.Service.__new__(S.Service)
        s.load_model = lambda: self.model
        s.plan_details = lambda: plan_details
        return s

    def test_from_the_config_and_the_last_plan(self):
        pd = {"libraries": [{"instance": "radarr"}],
              "foreign": [{"instance": "radarr", "name": "PMTP - Example", "profiles": [["HD", 15]]},
                          {"instance": "sonarr", "name": "Other", "profiles": [["HD", 7]]}]}
        got = self.svc(pd).own_format_rooms(["radarr"])
        self.assertEqual(set(got), {"radarr"})
        r = got["radarr"]
        self.assertTrue(r["plan"])
        self.assertEqual([f["name"] for f in r["formats"]], ["PMTP - Example"])
        self.assertEqual(r["left"], T.cf_score_headroom(self.model, "radarr") - 15)

    def test_no_plan_says_so_and_a_broken_config_leaves_it_out(self):
        got = self.svc(None).own_format_rooms(["radarr", "sonarr"])
        self.assertFalse(got["radarr"]["plan"])
        self.assertEqual(self.svc(None).own_format_rooms([]), {})
        s = self.svc(None)
        s.load_model = mock.Mock(side_effect=OSError("gone"))
        self.assertEqual(s.own_format_rooms(["radarr"]), {})

    def test_reads_nothing_from_an_arr(self):
        before = (copy.deepcopy(self.radarr.profiles), copy.deepcopy(self.sonarr.profiles))
        self.svc({}).own_format_rooms(["radarr", "sonarr"])
        self.assertEqual((self.radarr.profiles, self.sonarr.profiles), before)


class Warnings(unittest.TestCase):
    """1.1.0 decision 4b: doctor's and verify's lines for own formats past the room"""
    def room(self, **kw):
        return dict({"room": 20, "used": 2830, "left": -2810,
                     "formats": [{"name": "PMTP - Example", "score": 2800, "from": "arr"},
                                 {"name": "Mine A", "score": 30, "from": "config"}]}, **kw)

    def test_one_fact_a_line_naming_library_room_total_and_formats(self):
        w = T.own_room_warnings("radarr", self.room())
        self.assertTrue(all(x.startswith("radarr: ") for x in w), w)
        self.assertIn("radarr: room for your own formats: 20 points together", w)
        self.assertIn("radarr: your own formats add up to 2830 points (2810 over)", w)
        self.assertIn("radarr: 'PMTP - Example' adds 2800 (only in Radarr/Sonarr)", w)
        self.assertIn("radarr: 'Mine A' adds 30 (in the config)", w)
        self.assertTrue(any("decide 'PMTP - Example'" in x and "stop scoring it" in x and "lower its score" in x for x in w), w)
        self.assertTrue(any("how many isn't known" in x for x in w), w)            # 1.1.3 (CHG-1): no file list here
        self.assertFalse([x for x in w if "; " in x], w)

    def test_quiet_when_it_fits_or_only_config_formats_are_over(self):
        self.assertEqual(T.own_room_warnings("radarr", self.room(used=10, left=10)), [])
        self.assertEqual(T.own_room_warnings("radarr", self.room(left=0)), [])
        cfg_only = self.room(formats=[{"name": "Mine A", "score": 30, "from": "config"}], used=30, left=-10)
        self.assertEqual(T.own_room_warnings("radarr", cfg_only), [])     # plan and verify already fail on these
        for bad in (None, {}, {"left": "x"}, []):
            self.assertEqual(T.own_room_warnings("radarr", bad), [])

    def test_a_long_list_is_counted(self):
        fs = [{"name": f"F{i:02}", "score": 5, "from": "arr"} for i in range(T.OWN_ROOM_LIST_MAX + 3)]
        w = T.own_room_warnings("sonarr", self.room(formats=fs))
        self.assertEqual(sum(1 for x in w if x.startswith("sonarr: 'F")), T.OWN_ROOM_LIST_MAX)
        self.assertIn("sonarr: 3 more format(s) add points too", w)


class DoctorAndVerify(RV.Base):
    def add_foreign(self, score=2800):
        self.radarr.cfs.append({"id": 9999, "name": "PMTP - Example", "specifications": []})
        for p in self.radarr.profiles:
            if any(fi["score"] for fi in p["formatItems"]):
                p["formatItems"].append({"format": 9999, "name": "PMTP - Example", "score": score})

    def applied(self):
        path, _, _ = self.plan()
        rc, out = self.run_cmd(T.cmd_apply, planfile=path, confirm_deletes=True)
        self.assertEqual(rc, 0, out)

    def test_verify_warns_and_still_passes(self):
        self.applied()
        rc0, out0 = self.run_cmd(T.cmd_verify)
        self.assertEqual(rc0, 0, out0)
        self.assertNotIn("room for your own formats", out0)
        self.add_foreign()
        before = copy.deepcopy(self.radarr.profiles)
        rc, out = self.run_cmd(T.cmd_verify)
        self.assertEqual(rc, rc0, out)
        self.assertIn("VERIFY PASSED", out)
        self.assertIn("  warn  radarr: your own formats can add more points than this library leaves room for", out)
        self.assertIn("  warn  radarr: 'PMTP - Example' adds 2800 (only in Radarr/Sonarr)", out)
        self.assertRegex(out, r"  warn  radarr: room for your own formats: \d+ points together")
        self.assertNotIn("  warn  sonarr: your own formats", out)
        self.assertEqual(self.radarr.profiles, before)                    # read-only

    def test_doctor_warns_and_does_not_fail_for_it(self):
        self.applied()
        rc0, out0 = self.run_cmd(T.cmd_doctor)
        self.add_foreign()
        rc, out = self.run_cmd(T.cmd_doctor)
        self.assertEqual(rc, rc0, out)
        self.assertIn("  room    WARNING: radarr: 'PMTP - Example' adds 2800 (only in Radarr/Sonarr)", out)
        self.assertNotIn("PMTP", out.split("DOCTOR")[-1])                # not a reason for doctor to fail
        self.assertNotIn("room    WARNING", out0)

    def test_a_small_score_inside_the_room_says_nothing(self):
        self.applied()
        self.add_foreign(score=1)
        rc, out = self.run_cmd(T.cmd_verify)
        self.assertNotIn("room for your own formats", out)


if __name__ == "__main__":
    unittest.main()
