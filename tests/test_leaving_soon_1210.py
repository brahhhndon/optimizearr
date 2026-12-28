"""1.2.10: Leaving Soon after another Plex library was chosen, a collection it has no records of, and a play of a sibling on
another media server. Offline, made-up titles.
Run: python3 -m unittest discover -s tests -v"""
import os, sys, unittest
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.dirname(HERE))
import _testenv  # noqa: E402,F401
import arrtool as T  # noqa: E402
import test_leaving_soon as L  # noqa: E402

DAY, NOW = L.DAY, L.NOW


class AnotherLibrary(L.Base):
    def switch(self, mine=True):
        """a run with Movies, then the library is Other, which has the same films under other numbers"""
        self.cfg["plex"]["sections"] = ["Movies", "TV Shows", "Other"]
        self.write_cfg()
        self.run_ls(apply=True)
        self.assertEqual(self.plex.members("Leaving Soon", "1"), {"11", "12"})
        self.plex.movie(31, "m31", 101, NOW - 800 * DAY, section="3")
        self.plex.movie(32, "m32", 102, None, section="3")
        if mine:                                                # a title of the owner in the old collection
            self.plex.collections[next(iter(self.plex.collections))]["members"].append("13")
        self.cfg["leaving_soon"]["libraries"]["radarr"]["section"] = "Other"
        self.write_cfg()
        self.plex.writes.clear()
        return self.run_ls(apply=True)

    def test_nothing_counts_as_taken_out_by_hand(self):
        rc, out = self.switch()
        self.assertEqual(rc, 0, out)
        st = self.state()["instances"]["radarr"]
        self.assertEqual(st["held"], {})
        self.assertEqual({k: e["status"] for k, e in st["entries"].items()}, {"tmdb:101": "in", "tmdb:102": "in"})
        self.assertEqual(self.plex.members("Leaving Soon", "3"), {"31", "32"})
        self.assertNotIn("taken out of the collection", out)

    def test_the_old_collection_is_named_and_left_alone(self):
        _rc, out = self.switch(mine=False)
        self.assertIn("The Plex library is Other now, not Movies.", out)
        self.assertIn("there had 2 titles from this tool at its last run", out)
        self.assertEqual(self.plex.members("Leaving Soon", "1"), {"11", "12"})
        self.assertFalse([w for w in self.plex.writes if w[0] == "DELETE"])
        _rc, out = self.run_ls(apply=True)                      # said once
        self.assertNotIn("The Plex library is", out)

    def test_the_owners_own_title_there_keeps_its_hold(self):
        self.plex.collections["890"] = {"title": "Leaving Soon", "section": "1", "smart": False, "members": ["12"]}
        self.cfg["plex"]["sections"] = ["Movies", "TV Shows", "Other"]
        self.write_cfg()
        self.run_ls(apply=True)
        self.assertEqual(self.state()["instances"]["radarr"]["entries"]["tmdb:102"]["status"], "owner")
        self.plex.movie(31, "m31", 101, NOW - 800 * DAY, section="3")
        self.plex.movie(32, "m32", 102, None, section="3")
        self.cfg["leaving_soon"]["libraries"]["radarr"]["section"] = "Other"
        self.write_cfg()
        self.run_ls(apply=True)
        self.assertEqual(list(self.state()["instances"]["radarr"]["held"]), ["tmdb:102"])
        self.assertEqual(self.plex.members("Leaving Soon", "3"), {"31"})

    def test_a_title_starts_with_new_days(self):
        self.switch()
        for e in self.state()["instances"]["radarr"]["entries"].values():
            self.assertGreaterEqual(e["deadline"] - e["entered"], 14 * DAY)
            self.assertFalse(e.get("warned_days"))

    def test_the_same_library_still_holds_one_taken_out(self):
        self.run_ls(apply=True)
        self.plex.collections[next(rk for rk, c in self.plex.collections.items() if c["section"] == "1")]["members"].remove("12")
        _rc, out = self.run_ls(apply=True)
        self.assertIn("tmdb:102", self.state()["instances"]["radarr"]["held"])
        self.assertIn("taken out of the collection in Plex", out)


class NoRecords(L.Base):
    """W3-1: an older /config folder came back, so the state and the journals don't know the titles"""
    def test_they_arent_called_yours_for_certain(self):
        self.run_ls(apply=True)
        sd = self.cfg["state_dir"]
        os.remove(os.path.join(sd, T.LEAVING_SOON_STATE))
        for f in os.listdir(os.path.join(sd, "journals")):
            os.remove(os.path.join(sd, "journals", f))
        _rc, out = self.run_ls(apply=True)
        self.assertIn("aren't in this tool's records (put there by you, or by it before an older /config folder came back)", out)
        self.assertEqual(self.plex.members("Leaving Soon", "1"), {"11", "12"})


class Franchise(unittest.TestCase):
    """L1-7: a play of another film of the collection on another media server"""
    ITEMS = [{"id": i, "title": t, "year": 2001, "tmdbId": 100 + i, "collection": {"tmdbId": 9}} for i, t in ((1, "One"), (2, "Two"))]

    def last(self, others, watch=None):
        return [x[2] for x in T.ls_franchise(self.ITEMS, {}, watch, False, others)[9]]

    def test_its_newest_play_counts(self):
        self.assertEqual(self.last(None), [None, None])
        self.assertEqual(self.last({"jellyfin": {"tmdb:102": [{"last": 50}, {"last": 70}]}}), [None, 70])
        self.assertEqual(self.last({"jellyfin": {"tmdb:102": [{"played": True}]}}), [None, T.LS_PLAY_UNKNOWN])   # 1.2.8's rule: as now

    def test_a_plex_item_with_tautullis_play_of_it(self):
        others = {"plex": {"tmdb:101": [{"rk": "5", "last": 10}]}}
        self.assertEqual(self.last(others, {T._plex_key("5"): {"last": 90}}), [90, None])


if __name__ == "__main__":
    unittest.main()
