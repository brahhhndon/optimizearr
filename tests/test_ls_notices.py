"""1.2.7: Leaving Soon's notices are said although a title failed or the run stopped, once each (F13-1), name the season
and each title's own date (F13-4, F13-5). Offline: a made-up Plex, Radarr and Sonarr.
Run: python3 -m unittest discover -s tests -v"""
import os, sys, unittest
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.dirname(HERE))
import _testenv  # noqa: E402,F401  each test starts clean (tests/_testenv.py)
import arrtool as T  # noqa: E402
import service as S  # noqa: E402
import test_container as C  # noqa: E402
import test_integration as I  # noqa: E402
import test_leaving_soon as F  # noqa: E402

NOW, DAY = F.NOW, F.DAY
T_STAY = T.ls_stay_seasons


def said(out, tag):
    return [x.split(": ", 1)[1] for x in out.splitlines() if x.startswith(f"LEAVING SOON {tag}")]


class Run(F.Base):
    def refuse(self, rk):
        """Plex refuses this one title"""
        real = T._ls_add
        return mock.patch.object(T, "_ls_add", lambda pc, j, col, sec, t, r, extra: (False, col, False) if r == rk else
                                 real(pc, j, col, sec, t, r, extra))

    def entry(self, key="tmdb:101", lib="radarr", **kw):
        st = self.state()
        if "deadline" in kw:                    # it entered 14 days (the grace period) before
            kw["entered"] = kw["deadline"] - 14 * DAY
        st["instances"][lib]["entries"][key].update(kw)
        I.wjson(os.path.join(self.cfg["state_dir"], T.LEAVING_SOON_STATE), st)

    def test_a_refused_title_leaves_the_others_said(self):
        self.run_ls(apply=True, only=["radarr"])
        self.radarr.items.append(F.movie(11, "Kilo", 111, 900))
        self.radarr.files.append({"id": 111, "movieId": 11, "size": 5e9, "path": "/m/11.mkv"})
        self.plex.movie(21, "m21", 111, NOW - 700 * DAY)
        self.entry(deadline=int(NOW + 2 * DAY))
        with self.refuse("21"):
            rc, out = self.run_ls(apply=True)
        self.assertEqual(rc, 1, out)
        self.assertEqual(len(said(out, "DUE")), 1)
        self.assertIn("Alpha", said(out, "DUE")[0])
        self.assertIn("Show One", said(out, "NEW")[0])
        rc, out = self.run_ls(apply=True)                          # each once; the refused one enters now
        self.assertEqual((rc, said(out, "DUE")), (0, []), out)
        self.assertEqual(len(said(out, "NEW")), 1)
        self.assertIn("Kilo", said(out, "NEW")[0])
        self.assertNotIn("Show One", said(out, "NEW")[0])

    def test_a_stop_at_the_second_library(self):
        """the first library's titles went in: they are said now, and not again, however long the second one fails"""
        real = T.ls_find_collection

        def find(pc, sec, title):
            if sec["title"] == "TV Shows":
                raise RuntimeError("Plex: HTTP 500")
            return real(pc, sec, title)
        for want in (1, 0):
            with mock.patch.object(T, "ls_find_collection", find):
                rc, out = self.run_ls(apply=True)
            self.assertEqual(rc, 1)
            self.assertIn("LEAVING SOON: stopped", out)
            self.assertEqual(len(said(out, "NEW")), want, out)
        self.assertIsNone(self.state()["instances"]["radarr"]["synced_at"])        # not a whole run
        out = self.run_ls(apply=True)[1]
        self.assertEqual(len(said(out, "NEW")), 1)
        self.assertIn("Show One", said(out, "NEW")[0])

    def test_a_run_cut_off_before_it_said_anything(self):
        with mock.patch.object(T, "ls_hand_over", side_effect=KeyboardInterrupt), \
                mock.patch.object(T, "ls_print_said", lambda rep: None):
            with self.assertRaises(KeyboardInterrupt):
                self.run_ls(apply=True, only=["radarr"])
        out = self.run_ls(apply=True, only=["radarr"])[1]
        self.assertEqual(len(said(out, "NEW")), 1, out)
        self.assertIn("Alpha", said(out, "NEW")[0])
        self.assertEqual(said(self.run_ls(apply=True, only=["radarr"])[1], "NEW"), [])

    def test_a_warning_cut_off_before_it_was_said(self):
        self.run_ls(apply=True, only=["radarr"])
        self.entry(deadline=int(NOW + 2 * DAY))
        with mock.patch.object(T, "ls_print_said", side_effect=KeyboardInterrupt):
            with self.assertRaises(KeyboardInterrupt):
                self.run_ls(apply=True, only=["radarr"])
        for want in (1, 0):
            self.assertEqual(len(said(self.run_ls(apply=True, only=["radarr"])[1], "DUE")), want)

    def test_the_smaller_copy_line_is_said_once(self):
        self.cfg["leaving_soon"]["efficient_first"] = {"enabled": True, "second_grace_days": 30}
        self.write_cfg()
        self.run_ls(apply=True, only=["radarr"])
        self.entry(shrink_at=int(NOW - DAY))
        for want in (1, 0):
            self.assertEqual(len(said(self.run_ls(apply=True, only=["radarr"])[1], "SHRINK")), want)

    def test_the_smaller_copy_date_is_the_titles_own(self):
        """its notice was cut off 12 days ago: the first grace period counts from then"""
        self.cfg["leaving_soon"]["efficient_first"] = {"enabled": True, "second_grace_days": 30}
        self.write_cfg()
        self.run_ls(apply=True, only=["radarr"])
        self.entry(unsaid=True, shrink_at=int(NOW + 2 * DAY))
        line = said(self.run_ls(apply=True, only=["radarr"])[1], "NEW")[0]
        self.assertIn(f" To stage as Efficient after {T._day(NOW + 2 * DAY)}. ", line)
        self.entry(unsaid=True)
        self.entry("tmdb:102", unsaid=True, shrink_at=int(NOW + 14 * DAY))
        line = said(self.run_ls(apply=True, only=["radarr"])[1], "NEW")[0]
        self.assertIn(f" To stage as Efficient after {T._day(NOW + 2 * DAY)} at the earliest. ", line)

    def test_a_show_none_of_whose_seasons_leaves(self):
        """season 1 is in, then somebody watches it, and only season 2 matches: nothing of the show leaves"""
        self.cfg["leaving_soon"]["efficient_first"] = {"enabled": True, "second_grace_days": 30}
        self.write_cfg()
        self.run_ls(apply=True)
        with mock.patch.object(T, "ls_stay_seasons", lambda e, c: "seasons" in e and T_STAY(e, {"seasons": [2]})):
            for seasons, want in (([1], 0), ([1, 2], 1)):
                self.entry("tvdb:501", "sonarr", seasons=seasons, unsaid=True, warned=False, warned_days=[], shrink_said=False,
                           deadline=int(NOW + DAY), shrink_at=int(NOW - DAY))
                self.entry("tvdb:501", "sonarr", entered=int(NOW - 43 * DAY))              # 14 days, and 30 more
                out = self.run_ls(apply=True, only=["sonarr"])[1]
                for tag in ("NEW", "DUE", "SHRINK"):
                    self.assertEqual(len(said(out, tag)), want, (tag, out))
                self.assertEqual(self.state()["instances"]["sonarr"]["entries"]["tvdb:501"]["seasons"], [2] * want)

    def test_a_look_marks_nothing(self):
        self.run_ls(apply=True)
        self.entry(deadline=int(NOW + 2 * DAY))
        was = self.state()
        self.assertNotIn("LEAVING SOON DUE", self.run_ls()[1])
        self.assertEqual(self.state(), was)
        self.assertEqual(len(said(self.run_ls(apply=True)[1], "DUE")), 1)

    def test_an_older_versions_entry_is_not_said_again(self):
        self.run_ls(apply=True)
        for k in ("tmdb:101", "tmdb:102"):
            self.assertNotIn("unsaid", self.state()["instances"]["radarr"]["entries"][k])
        self.assertEqual(said(self.run_ls(apply=True)[1], "NEW"), [])

    def test_the_season_the_dates_and_delete(self):
        self.run_ls(apply=True)
        self.entry(deadline=int(NOW + 2 * DAY))
        self.entry("tmdb:102", deadline=int(NOW + DAY))
        self.entry("tvdb:501", "sonarr", deadline=int(NOW + DAY), seasons=[1])
        with mock.patch.object(T, "ls_stay_seasons", lambda e, c: None):
            out = self.run_ls(apply=True)[1]
        films, shows = said(out, "DUE")
        self.assertEqual(films, f"2 titles in 'Leaving Soon' in Movies leave soon, after {T._day(NOW + DAY)}: Bravo; after "
                                f"{T._day(NOW + 2 * DAY)}: Alpha. A title someone watches before that stays. Nothing is deleted.")
        self.assertIn("1 title in 'Leaving Soon' in TV Shows leaves soon, after", shows)
        self.assertIn(": Show One (season 1).", shows)
        self.cfg["leaving_soon"]["delete"] = {"enabled": True}
        self.write_cfg()
        self.entry(warned=False, warned_days=[])
        out = self.run_ls(apply=True)[1]
        self.assertEqual(len(said(out, "DUE")), 1)
        self.assertNotIn("Nothing is deleted", said(out, "DUE")[0])


class Words(unittest.TestCase):
    def test_seasons(self):
        for ss, want in (([], "X"), ([1], "X (season 1)"), ([1, 2], "X (seasons 1, 2)"), ([0], "X (specials)"),
                         ([0, 3], "X (season 3 and specials)")):
            self.assertEqual(T.ls_title_words({"title": "X", "seasons": ss}), want)

    def test_each_title_its_own_date(self):
        rows = [{"title": f"T{i:02}", "deadline": NOW + (14 if i else 1) * DAY} for i in range(12)]
        got = T.ls_by_date(rows)
        self.assertTrue(got.startswith(f"after {T._day(NOW + DAY)}: T00; after {T._day(NOW + 14 * DAY)}: T01, "), got)
        self.assertTrue(got.endswith("; and 2 more"), got)

    def test_when_a_play_saves_it(self):
        for lib, rule, want in (({}, "watched_more_than_days", True), ({}, "never_played_added_more_than_days", True),
                                ({"tag_schedules": {"7d": 7}}, "tag_schedules: 7d", False),
                                ({"tag_schedules": {"7d": 7}}, "", False), ({"watched_more_than_days": 9}, "", True),
                                ({"exclude_played_within_days": 9}, "tag_schedules: 7d", True)):
            self.assertEqual(T.ls_play_saves(lib, [{"rule": rule}]), want, (lib, rule))

    def test_the_requesters_notice(self):
        comps = {"radarr": {"app": "radarr", "items": {"tmdb:101": F.movie(1, "Alpha", 101, 9),
                                                       "tmdb:102": F.movie(2, "Bravo", 102, 9)}}}
        seerr = {("movie", n): {"last": 0, "by": {"ann"}} for n in (101, 102)}
        rep = {"radarr": {"entered": [{"key": "tmdb:101", "title": "Alpha", "deadline": NOW + 14 * DAY,
                                       "rule": "watched_more_than_days"}],
                          "due": [{"key": "tmdb:102", "title": "Bravo", "deadline": NOW + DAY,
                                   "rule": "watched_more_than_days"}]}}
        ((_, text),) = T.ls_requester_lines(["Ann"], {"collection": "Leaving Soon"}, rep, comps, seerr)
        self.assertIn(f"after {T._day(NOW + DAY)}: Bravo; after {T._day(NOW + 14 * DAY)}: Alpha.", text)
        self.assertIn("is watched before that stays", text)
        self.assertNotIn("requested again", text)                   # no rule here looks at requests
        conf = {"collection": "Leaving Soon", "libraries": {"radarr": {"not_requested_within_days": 90}}}
        self.assertIn("is watched or requested again before", T.ls_requester_lines(["Ann"], conf, rep, comps, seerr)[0][1])


class Told(C.ServiceBase):
    def test_a_failed_run_still_says_its_lines(self):
        svc = self.service({"leaving-soon": {"enabled": True, "at": "02:45"}, "drift": {"enabled": False}})
        svc.cfg["notify"] = {"targets": [{"type": "ntfy", "url_env": "LS_T_ONE", "requester": "ann"}]}
        h = T._ls_user_hash("ann")
        self.runner.rcs = {"leaving-soon": 1}
        long = "; ".join(f"after 2026-12-{d}: A Longer Made Up Title {d}" for d in range(10, 30))
        self.runner.lines = {"leaving-soon": [
            "LEAVING SOON NEW: 1 title entered 'Leaving Soon' in Movies, leaving after 2026-12-20: Alpha.",
            "LEAVING SOON DUE: 1 title in 'Leaving Soon' in Movies leaves soon, after 2026-12-10: Bravo.",
            "LEAVING SOON SHRINK: 1 title(s) in 'Leaving Soon' (radarr) are past the first grace period: Charlie",
            f"LEAVING SOON FOR {h}: {long}", "LEAVING SOON: 2 in the collection, 1 FAILED. Nothing is deleted."]}
        with mock.patch.object(S.Service, "requester_notice") as one:
            svc.run_job("leaving-soon")
        keys = {d["key"]: d["msg"] for d in svc.digest}
        for k, w in (("new", "Alpha"), ("due", "Bravo"), ("shrink", "Charlie")):
            self.assertIn(w, keys[f"leaving soon: {k}"])
        self.assertEqual((svc.jobs["leaving-soon"]["fails"], svc.jobs["leaving-soon"]["runs"][-1]["kind"]), (1, "failed"))
        (to, text), _ = one.call_args
        self.assertEqual(to, h)
        self.assertLessEqual(len(text), 400)
        self.assertTrue(text.endswith("\n… and more"), text)


if __name__ == "__main__":
    unittest.main()
