"""1.3.0 (S14-4, M5-5): what a change costs before it is staged: files, GB to download, GB freed, searches and days, one
function for the Estimate, What if and the confirm that makes a library Managed. Made-up data, offline.

Run: python3 -m unittest discover -s tests -v"""
import gzip, json, os, sys, types, unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.dirname(HERE))
import _testenv  # noqa: E402,F401
import arrtool as T  # noqa: E402
import service as S  # noqa: E402
import test_container as C  # noqa: E402

GB = 10 ** 9
SWEEP = {"batch": 5, "pause": 900, "max_searches_per_day": 150, "lanes": {"x264": None, "cf_score": 5}}


def lane(files=40, gb=400.0, saved=148.0, est=None, est_gb=None, target=30, searches=None):
    return {"files": files, "searches": files if searches is None else searches, "size_gb": gb, "est_saved_gb": saved,
            "target_files": target, "est_files": files if est is None else est, "est_size_gb": gb if est_gb is None else est_gb}


def found(better, judged):
    return {"results": {"kinds": {"x264": {"better": better, "nothing": judged - better}}}}


class Words(unittest.TestCase):
    def say(self, lanes, got=None, sw=None):
        return " ".join(S.price_words(lanes, got, sw)).replace("\xa0", " ")

    def test_download_and_freed(self):
        self.assertEqual(self.say({"x264": lane()}), "40 files (400 GB now) can be replaced. If every one finds a copy, that is about "
                         "252 GB to download, to free about 148 GB.")

    def test_larger_is_said_as_plainly_as_smaller(self):
        self.assertIn("about 500 GB to download, and the files are about 100 GB larger in all.", self.say({"cf_score": lane(saved=-100.0)}))
        self.assertIn("about 398 GB to download, for files of about the same size.", self.say({"cf_score": lane(saved=2.0)}))

    def test_only_what_can_be_measured_counts(self):
        t = self.say({"x264": lane(est=30, est_gb=300.0), "cf_score": lane(files=10, gb=80.0, saved=None, est=0, est_gb=0, target=2)})
        self.assertIn("50 files (480 GB now)", t)
        self.assertIn("about 152 GB to download", t)
        self.assertIn("That counts 30 of the 50: the others can't be measured.", t)

    def test_not_known_says_the_counts(self):
        t = self.say({"x264": lane(files=5, gb=20.0, saved=None, est=0, est_gb=0, target=3)})
        self.assertEqual(t, "5 files (20 GB now) can be replaced. How much that downloads and frees isn't known: 3 files to measure by, "
                         "and it takes 5 with a known running time on each side.")
        for bad in ({}, None, {"x264": lane(files=0)}, {"cutoff": {"files": None, "size_gb": None}}):
            self.assertEqual(self.say(bad), "")

    def test_the_low_end_by_what_searches_found(self):
        self.assertIn("So far 30 of 60 searches here found one. At that rate, asking once downloads about 126 GB.",
                      self.say({"x264": lane()}, found(30, 60)))
        self.assertNotIn("far apart", self.say({"x264": lane()}, found(30, 60)))
        self.assertIn("about 25.2 GB. The two are far apart, so go by neither.", self.say({"x264": lane()}, found(6, 60)))
        self.assertIn("can't be said yet: 12 of 50 searches here have a known result.", self.say({"x264": lane()}, found(6, 12)))
        self.assertIn("asking once downloads nothing.", self.say({"x264": lane()}, found(0, 60)))

    def test_the_days_of_searching(self):
        for by, sw, want in (({"x264": 40}, SWEEP, "is 40 searches (one a movie or a season): by searching, at least 1 day at"),
                             ({"x264": 400}, SWEEP, "at least 3 days"), ({"x264": 40, "cf_score": 40}, SWEEP, "at least 8 days"),
                             ({"x264": 1}, SWEEP, "Asking for it once is 1 search ")):
            self.assertIn(want, S.search_days_words(by, sw))
        off = S.search_days_words({"x264": 1, "cf_score": 4}, dict(SWEEP, lanes={"x264": 0}))
        self.assertIn("4 searches", off)
        self.assertIn("The search for x264 files is off, so 1 title or season of these waits", off)
        for no in (({}, SWEEP), ({"x264": 0}, SWEEP), ({"x264": 4}, None)):
            self.assertEqual(S.search_days_words(*no), "")
        self.assertNotRegex(self.say({"x264": lane()}, None, SWEEP), r"done in|finished")

    def test_what_if_says_gb_and_days(self):
        h = S.whatif_line_html({"counts": {"files_start": 12, "files_stop": 3, "bytes_start": 34 * GB, "bytes_stop": 5 * GB},
                                "searches": {"cf_score": 12}}, SWEEP).replace("\xa0", " ")
        self.assertIn("better releases can replace 12 more files (34 GB now) and 3 files (5 GB now) can no longer be replaced", h)
        self.assertIn("at least 3 days", h)
        old = S.whatif_line_html({"counts": {"files_start": 12, "files_stop": 0}})
        self.assertNotIn("GB", old + S.whatif_line_html({"counts": {}}))

    def test_the_estimate_shows_it(self):
        sim = {"instances": {"radarr": {"files": 60, "mix": [], "lanes": {"x264": lane()}}}}
        h = S.render_simulate(sim, beside={"radarr": found(30, 60)}, conf=SWEEP).replace("\xa0", " ")
        for w in ("about 252 GB to download", "about 126 GB", "at least 1 day"):
            self.assertIn(w, h)


class Switch(C.ServiceBase):
    def svc_with(self, files):
        os.makedirs(self.cfg["state_dir"], exist_ok=True)
        if files is not None:
            with gzip.open(os.path.join(self.cfg["state_dir"], "snapshot-files.json.gz"), "wt") as fh:
                json.dump({"at": "2026-12-01T00:00:00", "instances": {"addon": {"app": "sonarr", "files": files}}}, fh)
        return types.SimpleNamespace(state_dir=self.cfg["state_dir"], cfg={"sweep": SWEEP, "instances": {
            "addon": {"app": "sonarr", "mode": "addon"}, "was": {"app": "radarr", "mode": "tiered"}, "ro": {"app": "radarr", "mode": "protect"}}})

    def rows(self, n, codec, size, **kw):
        return [dict({"item": i // 2, "season": 1, "codec": codec, "size": size, "hours": 1.0, "res": 1080, "monitored": True}, **kw)
                for i in range(n)]

    def test_from_the_last_audit_by_codec(self):
        svc = self.svc_with(self.rows(10, "x264", 4 * GB) + self.rows(6, "x265", GB) + self.rows(3, "h264", GB, monitored=False))
        said = S.switch_price_words([{"instance": "addon", "mode": "tiered"}], svc)[0].replace("\xa0", " ")
        for w in ("addon: by the last audit, counting only its x264 files: 10 files (40 GB now)", "about 10 GB to download, to free about 30 GB",
                  "5 searches", "The plan's Estimate counts by rank."):
            self.assertIn(w, said)

    def test_a_library_no_audit_listed(self):
        for svc in (self.svc_with(None), self.svc_with([])):
            said, = S.switch_price_words([{"instance": "ro", "mode": "tiered"}], svc)
            self.assertIn("isn't known: the last audit has no list of its files", said)

    def test_only_a_library_that_becomes_managed(self):
        svc = self.svc_with([])
        self.assertEqual(S.switch_price_words([{"instance": "was", "mode": "tiered"}, {"instance": "addon", "mode": "protect"},
                                               {"instance": "addon", "mode": None}], svc), [])


class WhatIf(unittest.TestCase):
    def test_a_season_is_one_search(self):
        rows = [{"of": (1, 1), "size": GB, "hours": 1.0, "res": 1080}] * 8 + [{"of": (1, 2), "size": GB, "hours": 1.0, "res": 1080}]
        got = T.lane_price(rows, rows)
        self.assertEqual((got["files"], got["searches"], got["est_saved_gb"]), (9, 2, 0.0))


if __name__ == "__main__":
    unittest.main()
