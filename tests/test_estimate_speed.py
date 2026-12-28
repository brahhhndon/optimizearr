"""1.1.2 (60): the Estimate's faster matching and its cache give exactly what the plain evaluate gives.

prepare_cfs groups each format's conditions and joins a format's optional ReleaseTitle / ReleaseGroup patterns into one
search; day_one_estimate keeps each file's matched formats per library while the formats' definitions are unchanged."""
import copy, gzip, json, os, shutil, sys, tempfile, types, unittest
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, ROOT)
sys.path.insert(0, HERE)
import _testenv  # noqa: E402,F401  each test starts clean (tests/_testenv.py)
import arrtool as T  # noqa: E402

CONFIG = os.path.join(ROOT, "tests", "fixtures", "instances.test.json")
OVERLAY = os.path.join(ROOT, "config", "overlay.example.json")


def spec(impl, value, negate=False, required=False):
    return {"name": "c", "implementation": impl, "negate": negate, "required": required,
            "fields": [{"name": "value", "value": value}]}


class PreparedMatchTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.model = T.Model(config_path=CONFIG, overlay_path=OVERLAY)
        with open(os.path.join(HERE, "fixtures.json")) as fh:
            cls.fx = json.load(fh)

    def test_every_fixture_matches_the_same(self):
        """every fixture title, as a release and as a file of several sizes, in every Managed test library"""
        for inst in ("radarr", "radarr-disney", "sonarr", "sonarr-cartoons"):
            cfg = self.model.inst(inst)
            if not cfg or cfg.get("mode") != "tiered":
                continue
            app = cfg["app"]
            R = T.Builder(self.model, inst).build()
            plain, prep = list(R["cfs"].values()), T.prepare_cfs(R["cfs"].values())
            self.assertIsInstance(prep, T.PreparedCFs)
            for case in self.fx[app]:
                ctxs = [case.get("ctx", {}), dict(case.get("ctx", {}), size_gib=1.5, filename=case["t"] + ".mkv"),
                        dict(case.get("ctx", {}), size_gib=9.0, group="SomeOne", release_type=1)]
                for ctx in ctxs:
                    self.assertEqual(T.evaluate(plain, case["t"], app, **ctx),
                                     T.evaluate(prep, case["t"], app, **ctx), (inst, case["t"], ctx))

    def test_joined_patterns_keep_their_meaning(self):
        """a back-reference or an inline flag can't join an alternation: those stay separate searches, and the
        format still matches as the arr would"""
        cfs = [{"name": "A", "specifications": [spec("ReleaseTitleSpecification", r"(\w)\1x"),
                                                spec("ReleaseTitleSpecification", r"(?i)foo"),
                                                spec("ReleaseTitleSpecification", r"\bbar\b"),
                                                spec("ReleaseTitleSpecification", r"\bbaz\b")]},
               {"name": "B", "specifications": [spec("ReleaseTitleSpecification", r"\bqux\b"),
                                                spec("ReleaseTitleSpecification", r"\bquux\b", negate=True)]},
               {"name": "C", "specifications": [spec("ReleaseGroupSpecification", r"^(QxR)$"),
                                                spec("ReleaseGroupSpecification", r"^(Tigole)$"),
                                                spec("ReleaseTitleSpecification", r"1080p", required=True)]}]
        prep = T.prepare_cfs(cfs)
        for title, group in (("aax", ""), ("FOO", ""), ("bar", ""), ("baz.qux", ""), ("quux", ""), ("nothing", ""),
                             ("Movie 1080p", "QxR"), ("Movie 1080p", "Tigole"), ("Movie 720p", "QxR"),
                             ("Movie 1080p", "Other")):
            self.assertEqual(T.evaluate(cfs, title, "radarr", group=group),
                             T.evaluate(prep, title, "radarr", group=group), (title, group))


class EstimateCacheTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.model = T.Model(config_path=CONFIG, overlay_path=OVERLAY)
        self.model.state_dir = self.tmp
        files = []
        names = ["Movie.2019.1080p.BluRay.x265-Prof", "Movie 2019 1080p BluRay x265 10bit [Prof]",
                 "Film.2020.1080p.WEB-DL.DDP5.1.H.264-NTb", "Film.2021.1080p.BluRay.x264-SPARKS",
                 "Show.2018.1080p.AMZN.WEB-DL.H.264-Unknown"]
        for i in range(60):
            n = names[i % len(names)]
            files.append({"item": i + 1, "title": f"T{i}", "name": n, "file": n + ".mkv", "scene": True,
                          "group": n.rsplit("-", 1)[-1], "size": (2 + i % 7) * 1024 ** 3, "res": 1080,
                          "codec": "x265" if "x265" in n else "x264", "profile": "HD-1080p"})
        snap = {"at": "2026-12-20T00:00:00", "instances": {"radarr": {"files": files}}}
        with gzip.open(os.path.join(self.tmp, "snapshot-files.json.gz"), "wt", encoding="utf-8") as fh:
            json.dump(snap, fh)

    def run_est(self, **kw):
        return T.day_one_estimate(self.model, self.tmp, **kw)

    def test_cached_run_matches_a_fresh_one(self):
        fresh = self.run_est(use_cache=False)
        self.assertFalse(os.path.exists(os.path.join(self.tmp, T.ESTIMATE_CACHE)))
        first = self.run_est()
        self.assertTrue(os.path.exists(os.path.join(self.tmp, T.ESTIMATE_CACHE)))
        second = self.run_est()
        self.assertEqual(fresh, first)
        self.assertEqual(fresh, second)
        self.assertGreater(fresh["instances"]["radarr"]["files"], 0)

    def test_a_file_is_matched_by_its_stored_quality(self):
        """1.1.9: as FILES DEMOTED does: the source the arr stored, not only what the file's name says"""
        f = {"name": "Film.2020.1080p.x265-QxR", "group": "QxR", "size": 2 * 1024 ** 3, "res": 1080, "src": "webdl"}
        self.assertEqual((T.listed_kw(f)["source"], "modifier" in T.listed_kw(f)), ("webdl", False))
        self.assertEqual(T.listed_kw(dict(f, src="blurayraw"))["modifier"], 5)
        self.assertNotIn("source", T.listed_kw(dict(f, src=None)))
        ctx = T._demotion_ctx(f)
        self.assertEqual({k: v for k, v in T.listed_kw(f).items() if k in ctx}, {k: v for k, v in ctx.items() if k in T.listed_kw(f)})
        web = {"name": "Mine", "specifications": [spec("SourceSpecification", 7, required=True)]}
        got = {src: bool(T.evaluate([web], f["name"], "radarr", **T.listed_kw(dict(f, src=src)))) for src in ("webdl", "bluray")}
        self.assertEqual(got, {"webdl": True, "bluray": False})

    def test_cache_is_used_and_dropped_when_formats_change(self):
        self.run_est()
        calls = []
        real = T.evaluate

        def counting(*a, **k):
            calls.append(1)
            return real(*a, **k)
        T.evaluate = counting
        try:
            self.run_est()
            self.assertEqual(calls, [], "an unchanged library is read from the cache")
            # another format definition (a score alone would not change it): every file is evaluated again
            path = os.path.join(self.tmp, T.ESTIMATE_CACHE)
            with gzip.open(path, "rt", encoding="utf-8") as fh:
                doc = json.load(fh)
            doc["libraries"]["radarr"]["fp"] = "not-these-formats"
            with gzip.open(path, "wt", encoding="utf-8") as fh:
                json.dump(doc, fh)
            self.run_est()
            # round 2 (S12-O2): each format's own definition is kept too: unchanged ones keep their answers
            self.assertEqual(calls, [])
            with gzip.open(path, "rt", encoding="utf-8") as fh:
                doc = json.load(fh)
            doc["libraries"]["radarr"]["fp"] = "not-these-formats"
            doc["libraries"]["radarr"]["specs"] = {}           # every definition differs: every file again
            with gzip.open(path, "wt", encoding="utf-8") as fh:
                json.dump(doc, fh)
            self.run_est()
            self.assertEqual(len(calls), 60)
        finally:
            T.evaluate = real

    def test_a_bad_cache_is_only_a_slower_run(self):
        fresh = self.run_est(use_cache=False)
        for junk in (b"not gzip", gzip.compress(b"[1,2]"), gzip.compress(b'{"v": 1, "libraries": {"radarr": '
                                                                         b'{"fp": 1, "names": "x", "files": 3}}}')):
            with open(os.path.join(self.tmp, T.ESTIMATE_CACHE), "wb") as fh:
                fh.write(junk)
            self.assertEqual(self.run_est(), fresh)

    def test_cache_holds_no_more_than_the_library(self):
        self.run_est()
        with gzip.open(os.path.join(self.tmp, T.ESTIMATE_CACHE), "rt", encoding="utf-8") as fh:
            doc = json.load(fh)
        lib = doc["libraries"]["radarr"]
        self.assertEqual(set(lib), {"fp", "specs", "names", "files"})
        self.assertLessEqual(len(lib["files"]), 60)
        self.assertTrue(all(isinstance(v, int) and 0 <= v < len(lib["names"]) for v in lib["files"].values()))


class LadderFromTheEstimate(unittest.TestCase):
    """1.2.9 (P9-2): the Ladder's count takes the answers the Estimate saved, per format and per file, and only those
    that still hold"""
    setUp = EstimateCacheTests.setUp

    def files(self):
        return T.read_snapshot(self.tmp, "snapshot-files.json.gz")["instances"]["radarr"]["files"]

    def count(self, saved):
        """ladder_file_matches -> (its answer, how many formats each file was matched against, in all)"""
        b = T.Builder(self.model, "radarr")
        R, asked, real = b.build(), [], T.evaluate
        with mock.patch.object(T, "evaluate", lambda cfs, *a, **kw: (asked.append(len(cfs)), real(cfs, *a, **kw))[1]):
            m = T.ladder_file_matches(self.model, "radarr", self.files(), built=(b, R),
                                      saved=T.saved_answers(self.tmp, "radarr", R) if saved else None)
        return m, sum(asked)

    def change(self, fn):
        path = os.path.join(self.tmp, T.ESTIMATE_CACHE)
        with gzip.open(path, "rt", encoding="utf-8") as fh:
            doc = json.load(fh)
        fn(doc["libraries"]["radarr"])
        with gzip.open(path, "wt", encoding="utf-8") as fh:
            json.dump(doc, fh)

    def test_nothing_is_matched_again(self):
        want, n = self.count(False)
        self.assertGreater(n, 0)
        self.assertEqual(self.count(True)[0], want)              # no saved answers yet
        T.day_one_estimate(self.model)
        self.assertEqual(self.count(True), (want, 0))

    def test_a_changed_format_and_a_new_file_are_matched_again(self):
        want, _n = self.count(False)
        T.day_one_estimate(self.model)

        def stale(lib):
            names = sorted({n for x in lib["names"] for n in x})[:2]
            lib["specs"].update({n: "another" for n in names})   # their definitions changed since
            lib["names"] = [[n for n in x if n not in names] for x in lib["names"]]
            for sig in list(lib["files"])[::2]:
                del lib["files"][sig]                            # files the Estimate hasn't seen
        self.change(stale)
        got, n = self.count(True)
        self.assertEqual(got, want)
        self.assertGreater(n, 0)

    def test_a_damaged_answer_is_never_used(self):
        want, _n = self.count(False)
        for bad in (lambda v: v.update(names="x"), lambda v: v.update(names=[7] * len(v["names"])),
                    lambda v: v.update(files={k: 10 ** 6 for k in v["files"]}), lambda v: v.pop("specs")):
            T.day_one_estimate(self.model, use_cache=False)
            T.day_one_estimate(self.model)
            self.change(bad)
            self.assertEqual(self.count(True)[0], want)
            os.remove(os.path.join(self.tmp, T.ESTIMATE_CACHE))

    def test_the_command_reads_them(self):
        T.day_one_estimate(self.model)
        out = os.path.join(self.tmp, "m.json")
        args = types.SimpleNamespace(library="radarr", state_dir=self.tmp, prior=None, plan=None, out=out)
        with mock.patch.object(T, "evaluate", side_effect=AssertionError("matched again")):
            self.assertEqual(T.cmd_ladder_matches(self.model, args), 0)


if __name__ == "__main__":
    unittest.main()
