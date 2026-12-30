"""1.3.0 (opt-BEST): how many searches took no better copy, said the same on Filed as fine, a title's page, Why not and
Trends, and never as "none exists". Made-up data, offline.

Run: python3 -m unittest discover -s tests -v"""
import json, os, re, sys, unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.dirname(HERE))
import _testenv  # noqa: E402,F401
import arrtool as T  # noqa: E402
import service as S  # noqa: E402
import test_adversarial as RV  # noqa: E402

FEW = ["0.80 Mbit/s overall: small for 480p, maybe too small: play a minute of it"]


def row(day, result="nothing", lane="x264", **kw):
    return dict({"at": f"2026-{day}T12:00:00Z", "result": result, "lane": lane, "instance": "radarr", "id": 7, "season": ""}, **kw)


def since(*rows, after=None):
    return T.searches_since_better(list(rows), after)


class Count(unittest.TestCase):
    def test_what_counts(self):
        x = since(row("10-12"), row("10-20", "coming"), row("10-28", "unknown"), row("11-02", "other"), row("11-09", lane="missing"),
                  row("11-20"))
        self.assertEqual((x["n"], x["since"], x["last"], x["lost"]), (3, "2026-10-12T12:00:00Z", "2026-11-20T12:00:00Z", None))

    def test_a_better_copy_starts_it_again(self):
        self.assertEqual(since(row("10-12"), row("10-20", "lost"), row("10-28", "better"))["n"], 0)
        self.assertIsNone(since(row("10-20", "lost"), row("10-28", "better"))["lost"])
        self.assertEqual(since(row("10-12"), row("10-28", "better"), row("11-20"))["since"], "2026-11-20T12:00:00Z")
        self.assertEqual(since(row("10-12"), row("10-28", "better", "missing"), row("11-20"))["n"], 1)

    def test_a_file_newer_than_the_search_starts_it_again(self):
        """by hand, or from the app's own feed"""
        x = since(row("10-12"), row("10-20"), after="2026-11-01T00:00:00Z")
        self.assertEqual((x["n"], x["new"]), (0, True))
        self.assertEqual(since(row("10-12"), row("11-20"), after="2026-11-01T00:00:00Z")["n"], 1)
        self.assertEqual(since(row("10-12"), after="2026-10-01T00:00:00Z")["n"], 1)
        # the copy that a search brought and that is no better is that search's own
        self.assertEqual(since(row("10-12"), row("10-20", "other"), after="2026-10-20T14:00:00Z")["n"], 2)
        self.assertEqual(since(row("10-12"), row("10-20", "other"), after="2026-12-20T14:00:00Z")["n"], 0)


class Words(unittest.TestCase):
    def test_the_sentences(self):
        for want, x, kw in (
                ("Radarr took no better copy in 3 searches since October 12, 2026, the last on November 2, 2026.", since(row("10-12"), row("10-20"), row("11-02")), {}),
                ("Radarr took no better copy in the one search on October 12, 2026.", since(row("10-12")), {}),
                ("Radarr took no better copy in 2 searches for this season since October 12, 2026, the last on October 20, 2026.", since(row("10-12"), row("10-20")),
                 {"season": True}),
                ("A search on November 3, 2026 grabbed a copy, but the download never came in.", since(row("11-03", "lost")), {}),
                ("No search for a better copy is noted.", since(), {}),
                ("No search for a better copy is noted since this one came in.",
                 since(row("10-12"), after="2026-11-01T00:00:00Z"), {}),
                ("The upgrade search looked for a better copy on October 12, 2026. How that ended isn't known.",
                 since(row("10-12", "unknown")), {}),
                ("Radarr took no better copy in the one search on October 12, 2026. How the search on October 20, 2026 ended isn't known.",
                 since(row("10-12"), row("10-20", "unknown")), {}),
                ("Radarr took no better copy in the one search on October 20, 2026.", since(row("10-12", "unknown"), row("10-20")), {}),
                ("The upgrade search leaves this file alone: you picked it by hand.", since(), {"held": "you picked it by hand"}),
                ("", None, {}), ("", {"n": "3"}, {})):
            self.assertEqual(S.looked_words(x, "radarr", **kw), want)

    def test_it_never_says_that_none_exists(self):
        for x in (since(), since(row("10-12")), since(row("10-12"), row("10-13")), since(row("10-12", "lost")), since(row("10-12", "coming"))):
            for no in ("exist", "best copy", "you have the best", "no better release"):
                self.assertNotIn(no, S.looked_words(x, "sonarr", True))

    def test_filed_as_fine(self):
        r = {"year": 1994, "looked": dict(since(row("10-12"), row("10-20")), held="")}
        self.assertEqual(S.old_sd_filed("radarr", r, FEW), "An SD file from before 2008. SD is common for a title that old. "
                         "Radarr took no better copy in 2 searches since October 12, 2026, the last on October 20, 2026.")
        self.assertEqual(S.old_sd_filed("radarr", {"year": 1994}, FEW),
                         "An SD file from before 2008. SD is common for a title that old.")            # an older report
        self.assertIsNone(S.old_sd_filed("radarr", dict(r, looked=since(row("10-12", "lost"), row("10-20"))), FEW))
        self.assertTrue(S.old_sd_filed("radarr", dict(r, looked=since(row("10-12", "lost"), row("10-20", "better"))), FEW))
        self.assertIsNone(S.old_sd_filed("radarr", dict(r, year=2015), FEW))
        self.assertIsNone(S.old_sd_filed("radarr", r, FEW + ["no audio track"]))

    def test_why_not_and_the_title_page_say_the_same(self):
        x = since(row("10-12"), row("10-20"), row("11-02"))
        said = "Radarr took no better copy in 3 searches since October 12, 2026, the last on November 2, 2026."
        t = {"instance": "radarr", "app": "radarr", "id": 7, "title": "A", "monitored": True, "targets": [
            {"lane": "x264", "season": "", "skip": "", "streak": 1, "last_search": "2026-11-02T12:00:00", "looked": x}]}
        h = S.why_not_sentence(t)
        self.assertIn(said, h)
        self.assertNotIn("known result", h)                    # the other count, with other numbers, isn't said beside it
        self.assertIn(said, S.title_looked_html({"app": "radarr", "mode": "tiered", "looked": {"": x}}))
        many = S.title_looked_html({"app": "sonarr", "mode": "tiered", "looked": {"2": x, "10": since(), "0": since()}})
        self.assertLess(many.index("Season 2:"), many.index("Season 10: No search for a better copy is noted."))
        self.assertNotIn("Season 0", many)
        for quiet in ({}, {"looked": {"": since()}, "mode": "addon"}, {"looked": {"": since()}, "mode": "tiered", "protected": True}):
            self.assertEqual(S.title_looked_html(dict(quiet, app="radarr")), "")


class Job(RV.Base):
    def results(self, *rows):
        with open(T.state_path(self.model, T.RESULTS_FILE), "w") as fh:
            fh.writelines(json.dumps(r) + "\n" for r in rows)

    def old_sd(self):
        """the first movie with a file, as an old SD copy with a low bitrate"""
        f = self.radarr.files[0]
        it = next(x for x in self.radarr.items if x["id"] == f["movieId"])
        it.update(year=1994, runtime=100)
        f.update(size=150_000_000, dateAdded="2026-01-01T00:00:00Z",
                 mediaInfo={"videoCodec": "XviD", "width": 640, "height": 480, "resolution": "640x480", "runTime": "1:40:00",
                            "audioCodec": "MP3", "audioChannels": 2, "audioLanguages": "eng"},
                 quality={"quality": {"name": "DVD", "resolution": 480, "source": "dvd"}})
        return it

    def looked(self):
        rc, out = self.run_cmd(T.cmd_import_check, days=0)
        self.assertEqual(rc, 0, out)
        with open(T.state_path(self.model, "import-check.json")) as fh:
            return [r.get("looked") for r in json.load(fh)["instances"]["radarr"]["rows"] if r["year"] == 1994]

    def test_the_import_check_keeps_the_count_and_asks_no_indexer(self):
        it = self.old_sd()
        at = f"{T.utcnow():%Y-%m-%d}T00:00:00Z"
        self.results(dict(row("10-12", id=it["id"]), at=at), dict(row("10-12", id=999), at=at))
        got = self.looked()
        self.assertEqual([(x["n"], x["since"], x["held"]) for x in got], [(1, at, "")])
        for arr in (self.radarr, self.sonarr):
            self.assertFalse([c for c in getattr(arr, "calls", []) if re.search(r"/release", str(c))])

    def test_a_held_title_says_why(self):
        it = self.old_sd()
        T.write_sweep_targets(self.model, {"x264": [{"instance": "radarr", "app": "radarr", "id": it["id"], "season": "", "lane": "x264",
                                                     "skip": "held: made up", "guard": "handpicked"}]})
        self.assertEqual([(x["n"], x["held"]) for x in self.looked()], [(0, "held: made up")])

    def test_results_that_cannot_be_opened_are_no_missing_searches(self):
        it, said = self.old_sd(), "What the searches for a better copy found can't be read: the file with their results doesn't open."
        files = [{"seasonNumber": sn, "dateAdded": None} for sn in (1, 2)]
        looks = lambda: T.title_looked(self.model.state_dir, "sonarr", 20, "sonarr", files)               # noqa: E731
        self.assertEqual({S.looked_words(v, "sonarr") for v in looks().values()}, {"No search for a better copy is noted."})    # no file yet
        os.mkdir(T.state_path(self.model, T.RESULTS_FILE))
        self.assertEqual({S.looked_words(v, "sonarr", True) for v in looks().values()}, {said})
        h = S.title_looked_html({"app": "sonarr", "mode": "tiered", "looked": looks()})
        self.assertEqual((h.count("be read:"), "Season" in h), (1, False))
        x = self.looked()
        self.assertEqual([S.looked_words(v, "radarr", held=v["held"]) for v in x], [said])
        self.assertIn(said, S.old_sd_filed("radarr", {"year": it["year"], "looked": x[0]}, FEW))

    def test_one_titles_rows_by_season(self):
        at = lambda d: (T.utcnow() - T.datetime.timedelta(days=d)).strftime("%Y-%m-%dT%H:%M:%SZ")          # noqa: E731
        rows = [dict(row("10-12", id=20, season=sn), instance="sonarr", at=at(d)) for sn, d in ((1, 30), (1, 20), (2, 10))]
        self.results(*rows, dict(rows[0], id=201), dict(rows[0], instance="other"), dict(rows[0], season=3, at=at(500)))
        files = [{"seasonNumber": 1, "dateAdded": at(90)}, {"seasonNumber": 1, "dateAdded": at(5)}, {"seasonNumber": 2, "dateAdded": at(5)},
                 {"seasonNumber": 3, "dateAdded": None}]
        got = T.title_looked(self.model.state_dir, "sonarr", 20, "sonarr", files)
        self.assertEqual({k: v["n"] for k, v in got.items()}, {"1": 2, "2": 0, "3": 0})
        self.assertEqual(T.searches_since_better(T.title_searches(self.model)["sonarr", 20, 1])["n"], 2)


if __name__ == "__main__":
    unittest.main()
