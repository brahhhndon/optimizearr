"""1.2.6, F5-6 and F5-7: Below cutoff says what a file is and what its profile wants, one library's list has a find box, and
a title the last queue check saw in the queue says so. Only reads. Offline: a fake app that answers GETs.
Run: python3 -m unittest tests.test_wanted_rows"""
import datetime, json, os, subprocess, sys, types, unittest
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.dirname(HERE))
import _testenv  # noqa: E402,F401  each test starts clean (tests/_testenv.py)
import arrtool as T  # noqa: E402
import service as S  # noqa: E402
import test_r112_b_wanted as W  # noqa: E402
import test_wanted_unread as U  # noqa: E402

PROFILES = [{"id": 4, "cutoff": 7, "items": [{"quality": {"id": 7, "name": "Bluray-1080p"}, "items": []}]},
            {"id": 5, "cutoff": 1002, "items": [{"id": 1002, "name": "WEB 1080p", "items": [{"quality": {"id": 3, "name": "WEBDL-1080p"}}]}]},
            {"id": 6, "cutoff": 99, "items": []}]


def file(name, **kw):
    return dict(kw, quality={"quality": {"name": name}})


class App:
    """no other method than get, so any write is an AttributeError"""
    write_block = None

    def __init__(self, answers):
        self.answers, self.asked = answers, []

    def get(self, path):
        self.asked.append(path)
        a = next((v for k, v in self.answers.items() if path.startswith(k)), None)
        if isinstance(a, Exception):
            raise a
        return a(path) if callable(a) else a


def movie(i, pid=4, **kw):
    return dict({"id": i, "title": f"Film {i}", "year": 2000, "qualityProfileId": pid, "movieFileId": 100 + i, "hasFile": True}, **kw)


def episode(i, pid=5, **kw):
    return dict({"id": i, "seriesId": 9, "seasonNumber": 1, "episodeNumber": i, "episodeFileId": 100 + i,
                 "series": {"title": "Show", "qualityProfileId": pid}}, **kw)


class HaveAndWant(unittest.TestCase):
    def rows(self, app, recs, **answers):
        self.app = App(dict({"/wanted/cutoff": {"totalRecords": len(recs), "records": recs}, "/qualityprofile": PROFILES},
                            **{"/" + k: v for k, v in answers.items()}))
        return [(r.get("have"), r.get("want")) for r in T._wanted_list(self.app, app, "cutoff", 1)["rows"]]

    def test_radarr_reads_the_files_of_the_page_in_one_call(self):
        got = self.rows("radarr", [movie(1), movie(2), movie(3, pid=6), movie(4)], moviefile=[
            file("WEBDL-720p", id=101, movieId=1), file("Unknown", id=102, movieId=2), file("SDTV", id=103, movieId=3)])
        self.assertEqual(got, [("WEBDL-720p", "Bluray-1080p"), (None, "Bluray-1080p"), ("SDTV", None), (None, "Bluray-1080p")])
        self.assertEqual(self.app.asked[1:], ["/moviefile?movieId=1&movieId=2&movieId=3&movieId=4", "/qualityprofile"])
        self.assertEqual(self.rows("radarr", [movie(1, movieFile=file("DVD"))]), [("DVD", "Bluray-1080p")])
        self.assertEqual(self.app.asked[1:], ["/qualityprofile"])                    # the list had the file: not asked again

    def test_sonarr_gets_the_file_with_the_list(self):
        self.assertEqual(self.rows("sonarr", [episode(1, episodeFile=file("HDTV-720p"))]), [("HDTV-720p", "WEB 1080p")])
        self.assertIn("&includeEpisodeFile=true", self.app.asked[0])
        self.assertEqual(self.app.asked[1:], ["/qualityprofile"])
        self.assertEqual(self.rows("sonarr", [episode(1)], episodefile=[file("HDTV-720p", id=101)]), [("HDTV-720p", "WEB 1080p")])
        self.assertEqual(self.app.asked[1], "/episodefile?episodeFileIds=101")

    def test_what_cannot_be_read_is_left_out(self):
        for bad in (RuntimeError("HTTP 500"), None, {"message": "x"}, [3]):
            self.assertEqual(self.rows("radarr", [movie(1)], moviefile=bad, qualityprofile=bad), [(None, None)], bad)
        self.assertEqual(self.rows("radarr", []), [])
        self.assertEqual(len(self.app.asked), 1)

    def test_the_missing_list_asks_nothing_more(self):
        a = App({"/wanted/missing": {"totalRecords": 1, "records": [movie(1)]}})
        T._wanted_list(a, "radarr", "missing", 1)
        self.assertEqual(len(a.asked), 1)

    def test_the_words_on_the_row(self):
        def page(app, *rows):
            d = dict(W.one("x", app), cutoff={"total": len(rows), "rows": list(rows)})
            return U.words(S.render_wanted(d, "x", ["x"], {"x": {"app": app, "mode": "tiered"}}, tab="cutoff"))
        r = {"item": 1, "title": "Film", "date": "2008-01-01", "have": "WEBDL-720p", "want": "Bluray-1080p"}
        self.assertIn("WEBDL-720p, wants Bluray-1080p", page("radarr", r))
        for odd in (dict(r, have=None), dict(r, want=None), dict(r, want="WEBDL-720p")):
            self.assertNotIn("wants", page("radarr", odd))
        e = [dict(r, title="Show", item=9, season=1, episode=i, ep_id=i) for i in (1, 2)]
        self.assertEqual(page("sonarr", *e).count("wants Bluray-1080p"), 3)          # the show's row, and each episode's
        e[1]["have"] = "SDTV"
        self.assertEqual(page("sonarr", *e).count("wants Bluray-1080p"), 2)          # not one quality: only the episodes say


class TheWholeList(unittest.TestCase):
    def ask(self, app, name="radarr"):
        with mock.patch.object(T, "connect", lambda m, only: {name: (app, name, "6")}):
            return T.wanted_whole(types.SimpleNamespace(c={}), name, "missing")

    def test_every_page_and_only_reads(self):
        recs = [movie(i) for i in range(1, 2501)]

        def page(path):
            p = int(path.split("page=")[1].split("&")[0])
            return {"totalRecords": len(recs), "records": recs[(p - 1) * 1000:p * 1000]}
        a = App({"/wanted/missing": page})
        r = self.ask(a)
        self.assertEqual((len(r["rows"]), r["total"], r["cut"], len(a.asked)), (2500, 2500, False, 3))
        self.assertTrue(a.write_block)
        with mock.patch.object(T, "WANTED_WHOLE_PAGES", 2):
            r = self.ask(App({"/wanted/missing": page}))
        self.assertEqual((len(r["rows"]), r["total"], r["cut"]), (2000, 2500, True))

    def test_a_failed_page_is_no_short_list(self):
        with self.assertRaises(RuntimeError):
            self.ask(App({"/wanted/missing": RuntimeError("HTTP 500")}))


class TheBox(W.Base):
    get = U.TheLastGoodOne.get

    def setUp(self):
        super().setUp()
        self.lib = next(n for n in self.libs if self.app(n) == "radarr")
        titles = [("Amélie", 2001), ("Heat", 1995), ("The Heat", 2013), ("<b>Bold", 2020)] + [(f"Other {i}", 2000) for i in range(2996)]
        self.whole = {"instance": self.lib, "app": "radarr", "list": "missing", "at": "2026-12-21T09:00:00", "total": 3000, "cut": False,
                      "rows": [{"item": i, "title": t, "year": y, "date": "2020-01-01"} for i, (t, y) in enumerate(titles, 1)]}
        self.fake()
        page, self.rc = self.svc.explain_runner, 0

        def run(args):
            w = next((a.split("=")[1] for a in args if a.startswith("--whole=")), None)
            if not w:
                return page(args)
            self.ran.append(list(args))
            return subprocess.CompletedProcess(args, self.rc, json.dumps(dict(self.whole, list=w)) + "\n", "STOP: down\n" if self.rc else "")
        self.svc.explain_runner = run

    def reads(self):
        return sum(1 for a in self.ran if any(x.startswith("--whole=") for x in a))

    def find(self, q, more=""):
        return self.get(f"/wanted?lib={self.lib}{more}&q=" + S.urllib.parse.quote(q))[1]

    def test_a_title_with_an_accent_a_year_and_no_match(self):
        w = U.words(self.find("amelie"))
        self.assertIn("“amelie” in the Missing list (1)", w)
        self.assertIn("Looked through 3,000 movies on this list, read", w)
        self.assertIn("Amélie (2001)", w)
        self.assertNotIn("Heat", w)
        self.assertIn("Amélie (2001)", U.words(self.find("AMÉLIE!")))                # as a phone may type it
        w = U.words(self.find("heat 1995"))
        self.assertIn("Heat (1995)", w)
        self.assertNotIn("The Heat (2013)", w)
        w = U.words(self.find("nothing like it"))
        self.assertIn("No title here matches “nothing like it”.", w)
        self.assertIn("Looked through 3,000 movies", w)
        self.assertEqual(self.reads(), 1)                                            # read once, then kept

    def test_a_long_result_and_a_cut_list_are_said(self):
        self.whole["cut"], self.whole["total"] = True, 31000
        w = U.words(self.find("other"))
        self.assertIn("Showing the first 200 of 2,996", w)
        self.assertIn("it holds 31,000", w)

    def test_the_box_is_a_plain_form_and_the_text_is_escaped(self):
        h = self.get(f"/wanted?lib={self.lib}")[1]
        self.assertEqual((h.count("id=wq"), self.reads()), (1, 0))                   # the box alone reads nothing
        self.assertNotIn("id=wq", self.get(f"/wanted?lib={self.lib}&tab=calendar&q=heat")[1])
        self.assertNotIn("id=wq", self.get("/wanted?all=1&q=heat")[1])
        self.assertEqual(self.reads(), 0)
        h = self.find("<b>bold")
        self.assertNotIn("<b>bold", h)
        self.assertNotIn("<b>Bold", h)
        self.find("heat", "&tab=cutoff")
        self.assertIn("--whole=cutoff", self.ran[-1])

    def test_a_button_comes_back_to_the_result(self):
        back = f"/wanted?lib={self.lib}&tab=cutoff&q=" + S.urllib.parse.quote("Amélie & co", safe="")
        self.assertEqual(S.act_back(back), back)
        for bad in (back + "&x=1", back + "\n", "/wanted?lib=a&q=//e.com", "/wanted?q=x"):
            self.assertEqual(S.act_back(bad), "/fix")

    def test_a_failed_read_keeps_the_list_and_says_so(self):
        self.rc = 2
        w = U.words(self.find("heat"))
        self.assertNotIn("Looked through", w)
        self.assertNotIn("No title here", w)
        self.rc = 0
        self.find("heat")
        self.rc = 2
        w = U.words(self.find("heat", "&fresh=1"))
        self.assertIn("Heat (1995)", w)
        self.assertIn("the last read failed", w)


class Downloading(unittest.TestCase):
    NOW = datetime.datetime(2026, 12, 21, 10, 0)
    REP = {"at": "2026-12-21T09:48:00", "queued": [{"instance": "radarr", "movieId": 5}, {"instance": "sonarr", "seriesId": 9, "episodes": [31, 32]}]}

    def test_only_the_queued_ones_say_it(self):
        q = S.wanted_queued(self.REP, self.NOW)
        d = dict(W.one("radarr"), missing={"total": 2, "rows": [{"item": 5, "title": "A", "date": "2020-01-01"}, {"item": 6, "title": "B", "date": "2020-01-01"}]})
        libs = {n: {"app": n, "mode": "tiered"} for n in ("radarr", "sonarr")}
        w = U.words(S.render_wanted(d, "radarr", list(libs), libs, queued=q))
        self.assertEqual(w.count(" in the queue "), 1)
        self.assertIn("“In the queue” is as the Queue check saw it", w)
        self.assertNotIn("not in the queue", w)
        self.assertNotIn("in_queue", d["missing"]["rows"][0])                     # the kept read stays as it was
        e = [{"item": 9, "title": "S", "season": 1, "episode": i, "ep_id": 30 + i, "date": "2020-01-01"} for i in (1, 2, 3)]
        w = U.words(S.render_wanted(None, None, list(libs), libs, queued=q, every=[("radarr", d), (
            "sonarr", dict(W.one("sonarr", "sonarr"), missing={"total": 3, "rows": e}))]))
        self.assertIn("2 in the queue", w)
        self.assertEqual(w.count("“In the queue” is as"), 1)
        self.assertNotIn("“In the queue” is as", U.words(S.render_wanted(d, "radarr", list(libs), libs)))

    def test_an_old_or_missing_report_says_nothing(self):
        self.assertEqual(S.wanted_queued(dict(self.REP, kept={"radarr": "x"}), self.NOW)["movies"], set())
        for rep in (None, {}, dict(self.REP, at=None), dict(self.REP, at="2026-12-21T03:00:00"), dict(self.REP, queued=[])):
            self.assertIsNone(S.wanted_queued(rep, self.NOW), rep)


if __name__ == "__main__":
    unittest.main()
