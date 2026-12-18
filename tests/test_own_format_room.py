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
        self.assertIn("Used: 8, by 2 formats.", h)
        self.assertIn("Left: 12.", h)
        self.assertIn("<td>PMTP</td><td class=num>3</td><td class=mut>only in the arr</td>", h)
        self.assertNotIn("p-warn", h)
        self.assertNotIn("could rank above", h)
        self.assertNotIn("once a plan has read them", h)
        self.assertNotIn("; ", h)

    def test_over_the_room_says_what_can_happen(self):
        h = S.own_room_html({"room": 20, "used": 2800, "left": -2780, "plan": True,
                             "formats": [{"name": "PMTP", "score": 2800, "from": "arr"}]})
        self.assertIn("2,780 over", h)
        self.assertIn("could rank above one from a better rank", h)
        self.assertIn("href='/changes#formats'", h)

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


if __name__ == "__main__":
    unittest.main()
