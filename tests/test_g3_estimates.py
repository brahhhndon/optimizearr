"""1.0.8 test review M9: the numeric helpers behind the suggested rank for a new group and the import check's runtime
cross-check, on empty, zero, missing, negative and odd input. None of them may raise; they return None / "" / the
no-suggestion answer. Offline."""
import json
import os
import sys
import types
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.dirname(HERE))
import _testenv  # noqa: E402,F401
import arrtool as T  # noqa: E402

with open(os.path.join(os.path.dirname(HERE), "data", "tiers.json")) as fh:
    D = json.load(fh)

TITLE = "Film.1.2024.1080p.WEB-DL.x265-ZZNEW"
NORMS = {"lib": [{"tier": "qxr", "res": 1080, "codec": "x265", "n": 9, "median": 3.5},
                 {"tier": "compact", "res": 1080, "codec": "x265", "n": 9, "median": 1.0}]}
NORMS264 = {"lib": [{"tier": "t1", "res": 1080, "codec": "x264", "n": 9, "median": 3.0}]}


def ev(gbh, title=TITLE, codec=None):
    e = T.grab_evidence("lib", "radarr", title, gbh * 1e9 if gbh is not None else None, 60)
    return dict(e, codec=codec) if codec else e


class EstimateRank(unittest.TestCase):
    def test_empty_and_odd_evidence(self):
        for evidence in (None, [], [None], [5, "x", [], {}], [{}]):
            r = T.estimate_rank(D, "ZZNEW", evidence)
            self.assertIsNone(r["tier"], evidence)
            self.assertFalse(r["strong"])
            self.assertEqual(r["grabs"], 0)
            T.estimate_words(r)                                                  # words for it never raise
        self.assertIsNone(T.estimate_rank(D, 123, []))                           # not a group name
        self.assertIsNone(T.estimate_rank(D, None, []))
        self.assertIsNone(T.estimate_rank(D, "Edge2020", [ev(3.0)] * 3))         # a group a rank already holds

    def test_norms_that_are_not_a_dict_or_hold_junk(self):
        for norms in (None, [], "x", 5, {"lib": None}, {"lib": "x"}, {"other": []}):
            self.assertEqual(T.estimate_rank(D, "ZZNEW", [ev(3.0)] * 3, norms)["tier"], "mid", norms)

    def test_no_size_never_raises_and_is_not_strong(self):
        for gbh in (None, float("nan")):
            for norms in (None, NORMS):
                r = T.estimate_rank(D, "ZZNEW", [dict(ev(3.0), gbh=gbh)] * 3, norms)
                self.assertFalse(r["strong"], (gbh, norms))
                self.assertEqual(r["tier"], "mid")

    def test_zero_runtime_or_zero_size_without_norms(self):
        for size, runtime in ((0, 60), (1, 60), (3e9, 0), (3e9, -5), (-3e9, 60), (3e9, None)):
            e = T.grab_evidence("lib", "radarr", TITLE, size, runtime)
            r = T.estimate_rank(D, "ZZNEW", [e] * 3)
            self.assertFalse(r["strong"] and not e["gbh"], (size, runtime))

    def test_zero_size_an_hour_with_group_audit_sizes_is_no_size(self):
        # Fixed in 1.0.8 (found by the ship review, in arrtool._nearest): a grab so small its size an hour rounds to 0.0, with
        # group-audit sizes to compare against, runs math.log(0) and raises ValueError, which stops groups-report.
        # Input: T.grab_evidence("lib", "radarr", "Film.1.2024.1080p.WEB-DL.x265-ZZNEW", 1, 60) -> gbh 0.0.
        e = T.grab_evidence("lib", "radarr", TITLE, 1, 60)
        self.assertIsNone(e["gbh"])          # a size that rounds to 0 an hour is no size at all
        T.estimate_rank(D, "ZZNEW", [e] * 3, NORMS)   # and no longer raises
        x264 = T.grab_evidence("lib", "radarr", "Film.1.2024.1080p.BluRay.x264-ZZNEW", 1, 60)
        self.assertIn(T.estimate_rank(D, "ZZNEW", [x264] * 3, NORMS264)["tier"], ("t2", "t3"))

    def test_huge_and_infinite_sizes(self):
        for gbh in (1e30, float("inf")):
            r = T.estimate_rank(D, "ZZNEW", [dict(ev(3.0), gbh=gbh)] * 3, NORMS)
            self.assertEqual(r["tier"], "mid", gbh)

    def test_estimate_words_on_junk(self):
        for est in (None, 5, "x", [], {}, {"tier": "nope", "basis": 5}, {"tier": "mid", "strong": 1}):
            self.assertIsInstance(T.estimate_words(est), str)
        self.assertEqual(T.estimate_words(None), "")


class Medians(unittest.TestCase):
    def test_est_median(self):
        self.assertIsNone(T._est_median([]))
        self.assertEqual(T._est_median([3]), 3)
        self.assertEqual(T._est_median([5, 1, 3]), 3)
        self.assertEqual(T._est_median([2, 1]), 2)                               # the upper middle, as before

    def test_nearest(self):
        self.assertEqual(T._nearest(1.0, [(1.0, "a"), (4.0, "b")]), "a")
        self.assertEqual(T._nearest(3.0, [(1.0, "a"), (4.0, "b")]), "b")
        self.assertEqual(T._nearest(2.0, [(1.0, "a"), (4.0, "b")]), "a")        # tie: the first


class ReadRankNorms(unittest.TestCase):
    def model(self, doc):
        import tempfile
        tmp = tempfile.mkdtemp()
        self.addCleanup(__import__("shutil").rmtree, tmp, True)
        m = types.SimpleNamespace(state_dir=tmp)
        if doc is not None:
            with open(os.path.join(tmp, "group-audit.json"), "w") as fh:
                fh.write(doc if isinstance(doc, str) else json.dumps(doc))
        return m

    def test_empty_missing_and_junk(self):
        for doc in (None, "", "{not json", [], "null", {}, {"instances": []}, {"instances": "x"},
                    {"instances": {"a": None, "b": {"rank_norms": "x"}, "c": {}}}):
            m = self.model(doc)
            out = T.read_rank_norms(m)
            self.assertEqual(out, {}, doc)

    def test_keeps_only_rows_with_a_positive_number(self):
        rows = [{"median": 2.5}, {"median": 0}, {"median": -1}, {"median": "3"}, {"median": True}, {"median": None},
                5, None, {"tier": "x"}]
        out = T.read_rank_norms(self.model({"instances": {"lib": {"rank_norms": rows}}}))
        self.assertEqual([x["median"] for x in out["lib"]][:1], [2.5])
        self.assertNotIn(0, [x["median"] for x in out["lib"]])
        self.assertNotIn(-1, [x["median"] for x in out["lib"]])
        self.assertNotIn("3", [x["median"] for x in out["lib"]])


def f_with(run):
    return {"mediaInfo": {"runTime": run}}


class RuntimeSuspect(unittest.TestCase):
    def test_table(self):
        cases = [
            (f_with("0:05:00"), 100, True),
            (f_with("1:00:00"), 100, False),
            (f_with("0:50:00"), 100, False),                 # exactly half is not short
            (f_with("0:49:59"), 100, True),
            (f_with("0:05:00"), 14, False),                  # an expected runtime under 15 min proves nothing
            (f_with("0:05:00"), 15, True),
            (f_with("0:05:00"), 0, False),
            (f_with("0:05:00"), None, False),
            (f_with("0:05:00"), -50, False),
            (f_with("0:05:00"), True, False),                # True is 1 minute: under 15
            (f_with("0:05:00"), float("nan"), False),
            (f_with("0:00:00"), 100, False),                 # a zero runtime is "no runtime", not "cut short"
            (f_with("0:00:05"), 100, False),                 # under 0.1 minute
            (f_with(""), 100, False),
            (f_with(None), 100, False),
            (f_with("x"), 100, False),
            ({"mediaInfo": None}, 100, False),
            ({"mediaInfo": []}, 100, False),
            ({}, 100, False),
            (None, 100, False),
        ]
        for f, expected, want in cases:
            self.assertIs(T.runtime_suspect(f, expected), want, (f, expected))


class ProbedSeconds(unittest.TestCase):
    PATH = "/local/media/tv/Show/Season 1/Show - S01E01.mkv"

    def look(self, entry, size=1000, conf=True, cache=None):
        import shutil
        import tempfile
        tmp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, tmp, True)
        m = types.SimpleNamespace(state_dir=tmp, c={"storage": {"path_map": {"/data/media": "/local/media"}}}
                                  if conf else {})
        if cache is not None or entry is not None:
            with open(os.path.join(tmp, T.INTEGRITY_CACHE), "w") as fh:
                json.dump(cache if cache is not None else {self.PATH: entry}, fh)
        f = {"path": "/data/media/tv/Show/Season 1/Show - S01E01.mkv", "size": size}
        return T.probed_seconds(m)({}, f)

    def test_a_good_entry(self):
        self.assertEqual(self.look({"key": "1000:1", "ok": True, "duration": 1290.0}), 1290.0)
        self.assertEqual(self.look({"key": "1000:1", "ok": True, "duration": 1290}), 1290.0)

    def test_empty_cache_no_storage_or_no_entry(self):
        self.assertIsNone(self.look(None))
        self.assertIsNone(self.look(None, cache={}))
        self.assertIsNone(self.look({"key": "1000:1", "ok": True, "duration": 5}, conf=False))
        self.assertIsNone(self.look(None, cache=["x"]))
        self.assertIsNone(self.look(None, cache={"/other": {"key": "1000:1", "ok": True, "duration": 5}}))

    def test_missing_negative_zero_odd_or_not_ok_duration(self):
        for dur in (None, 0, -5, -0.1, True, False, "1290", [], {}, float("nan")):
            r = self.look({"key": "1000:1", "ok": True, "duration": dur})
            self.assertIsNone(r, dur)
        self.assertIsNone(self.look({"key": "1000:1", "ok": True}))                       # no duration key at all
        self.assertIsNone(self.look({"key": "1000:1", "ok": False, "duration": 1290.0}))   # a failed read
        self.assertIsNone(self.look({"key": "1000:1", "duration": 1290.0}))               # "ok" missing

    def test_huge_duration_is_a_float_not_an_error(self):
        self.assertEqual(self.look({"key": "1000:1", "ok": True, "duration": 1e12}), 1e12)

    def test_a_replaced_file_is_not_the_one_probed(self):
        self.assertIsNone(self.look({"key": "999:1", "ok": True, "duration": 1290.0}))   # size differs
        self.assertIsNone(self.look({"key": "", "ok": True, "duration": 1290.0}))
        self.assertIsNone(self.look({"key": None, "ok": True, "duration": 1290.0}))
        self.assertIsNone(self.look("not a dict", cache={self.PATH: "not a dict"}))

    def test_a_file_with_no_path(self):
        import shutil
        import tempfile
        tmp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, tmp, True)
        m = types.SimpleNamespace(state_dir=tmp, c={"storage": {"path_map": {"/data/media": "/local/media"}}})
        with open(os.path.join(tmp, T.INTEGRITY_CACHE), "w") as fh:
            json.dump({self.PATH: {"key": "1000:1", "ok": True, "duration": 5}}, fh)
        self.assertIsNone(T.probed_seconds(m)(None, {"size": 1000}))
        self.assertIsNone(T.probed_seconds(m)({}, {"size": 1000, "relativePath": "x.mkv"}))


class MediaDurations(unittest.TestCase):
    def model(self, **files):
        import shutil
        import tempfile
        tmp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, tmp, True)
        for name, doc in files.items():
            with open(os.path.join(tmp, name.replace("_", "-") + ".json"), "w") as fh:
                fh.write(doc if isinstance(doc, str) else json.dumps(doc))
        return types.SimpleNamespace(state_dir=tmp)

    def test_non_dict_reports_are_ignored(self):
        for doc in (None, [], "x", 5, {"durations": []}, {"durations": "x"}, {"at": "2026-12-01T00:00:00"},
                    {"durations": {"/p": 1}, "at": "garbage"}, {"durations": {"/p": 1}}):
            kw = {} if doc is None else {"plex_check": doc}
            self.assertEqual(T.media_durations(self.model(**kw)), {}, doc)
        self.assertEqual(T.media_durations(self.model(plex_check="{broken")), {})
        for mc in ({"servers": []}, {"servers": "x"}, {"servers": {"j": None}}, {"servers": {"j": []}}, []):
            self.assertEqual(T.media_durations(self.model(media_check=mc)), {}, mc)

    def test_bad_values_are_dropped_and_good_ones_kept(self):
        rep = {"at": "2026-12-01T00:00:00", "label": "Plex", "durations": {
            "/a": 1290.0, "/b": 0, "/c": -4, "/d": True, "/e": "5", "/f": None, "/g": 1e9}}
        out = T.media_durations(self.model(plex_check=rep))
        self.assertEqual(sorted(out), ["/a", "/g"])
        self.assertEqual(out["/a"][:2], (1290.0, "Plex"))

    def test_the_newest_report_wins_a_path_and_a_long_label_is_cut(self):
        mc = {"servers": {"jf": {"at": "2026-12-02T00:00:00", "label": "J" * 50, "durations": {"/a": 5, "/b": 7}}}}
        pc = {"at": "2026-12-01T00:00:00", "durations": {"/a": 9}}
        out = T.media_durations(self.model(plex_check=pc, media_check=mc))
        self.assertEqual(out["/a"][0], 5.0)   # the newer report (2026-12-02) wins over the older one
        self.assertEqual(out["/b"][1], "J" * 20)


class MeasuredFullLength(unittest.TestCase):
    def test_no_expected_runtime_or_zero_probe(self):
        f = f_with("0:10:00")
        for exp in (None, 0):
            self.assertIsNone(T.measured_full_length(f, exp, 1300.0, None))
        self.assertIsNone(T.measured_full_length(f, 22, 0, None))                 # a zero probe is no measurement
        self.assertIsNone(T.measured_full_length(f, 22, None, None))
        self.assertIsNone(T.measured_full_length({}, 22, 600.0, None))            # the probe agrees it is short
        self.assertIn("integrity scan measured 21:30", T.measured_full_length(f, 22, 1290.0, None))
        self.assertIn("stored runtime (?)", T.measured_full_length({}, 22, 1290.0, None))   # the arr has no runtime at all


if __name__ == "__main__":
    unittest.main()
