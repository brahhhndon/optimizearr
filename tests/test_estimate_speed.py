"""1.1.2 (60): the Estimate's faster matching and its cache give exactly what the plain evaluate gives.

prepare_cfs groups each format's conditions and joins a format's optional ReleaseTitle / ReleaseGroup patterns into one
search; day_one_estimate keeps each file's matched formats per library while the formats' definitions are unchanged."""
import copy, gzip, json, os, shutil, sys, tempfile, unittest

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


if __name__ == "__main__":
    unittest.main()
