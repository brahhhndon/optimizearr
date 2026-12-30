"""1.2.11: Trends' "What is left" says why files wait (M2-2, second step). Offline, made-up names and
numbers.

Run: python3 -m unittest discover -s tests -v"""
import datetime, gzip, json, os, re, shutil, sys, tempfile, unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.dirname(HERE))
import _testenv  # noqa: E402,F401
import arrtool as T  # noqa: E402
import service as S  # noqa: E402
import test_adversarial as RV  # noqa: E402
import test_estimate_speed as E  # noqa: E402

GROUPS = T.FINISH_GROUPS


class OneFile(unittest.TestCase):
    def group(self, score=0, lane="x264", line=(True, 1000), low_q=False, left=False, classes=("",), streak=0):
        return T.finish_group(line, score, lane, low_q, left, list(classes), streak)

    def test_each_group(self):
        for want, kw in (("done", {"score": 1000}), ("profile", {"line": (False, 1000)}), ("profile", {"line": (False, None)}),
                         ("close", {"lane": None}), ("you", {"left": True}), ("you", {"classes": ["skipped by you"]}),
                         ("you", {"classes": ["handpicked"]}), ("waits", {"classes": []}), ("waits", {"classes": ["blocked"]}),
                         ("waits", {"classes": ["lane off"]}), ("waits", {"classes": ["a class of a later version"]}),
                         ("asked", {"streak": 3}), ("asked", {"streak": 5, "classes": ["resting"]}), ("can", {"streak": 2}),
                         ("can", {"classes": ["searched recently"]}), ("can", {"classes": ["resting"]})):
            self.assertEqual(self.group(**kw), want, kw)

    def test_the_first_that_fits(self):
        self.assertEqual(self.group(score=1000, classes=["handpicked"]), "done")
        self.assertEqual(self.group(score=1000, line=(False, 1000)), "done")
        self.assertEqual(self.group(line=(False, 1000), left=True), "profile")
        self.assertEqual(self.group(lane=None, left=True), "close")
        self.assertEqual(self.group(left=True, streak=9), "you")
        self.assertEqual(self.group(classes=["blocked"], streak=9), "waits")
        self.assertEqual(self.group(classes=["blocked", ""]), "can")                      # one of its kinds still searches
        self.assertEqual(self.group(classes=["blocked", "handpicked"]), "waits")

    def test_a_file_the_app_wants_in_a_better_quality_is_not_done(self):
        self.assertEqual(self.group(score=1000, lane=None, low_q=True), "can")
        self.assertEqual(self.group(score=10, lane=None, low_q=True), "can")
        self.assertEqual(self.group(score=1000, line=(False, 1000), low_q=True), "done")  # its profile never upgrades

    def test_every_guard_and_class_has_its_group(self):
        """a new guard, or a new reason to skip, is a wait until somebody says otherwise"""
        for c in {*T.SWEEP_GUARD_ORDER, *(c for _w, c in T.SKIP_CLASSES), "file-only", "other"}:
            want = "can" if c in T.FINISH_OPEN else "you" if c in ("skipped by you", "handpicked") else "waits"
            self.assertEqual(self.group(classes=[c]), want, c)
        self.assertFalse(set(T.FINISH_OPEN) - {"", *(c for _w, c in T.SKIP_CLASSES)})


class Estimate(unittest.TestCase):
    setUp, run_est = E.EstimateCacheTests.setUp, E.EstimateCacheTests.run_est

    def rows(self, rows):
        T.write_sweep_targets(self.model, {"x264": rows})

    def row(self, i, skip="", **kw):
        return dict({"instance": "radarr", "app": "radarr", "id": i, "title": "T", "season": "", "lane": "x264", "gain": 1, "skip": skip}, **kw)

    def snap(self, change):
        p = os.path.join(self.tmp, "snapshot-files.json.gz")
        with gzip.open(p, "rt", encoding="utf-8") as fh:
            doc = json.load(fh)
        change(doc["instances"]["radarr"])
        with gzip.open(p, "wt", encoding="utf-8") as fh:
            json.dump(doc, fh)

    def test_the_groups_add_up_and_say_why(self):
        self.rows([self.row(3), self.row(4), self.row(5, "skipped by you until Dec 30"), self.row(8, "held: x", guard="blocked"),
                   self.row(9, "resting until Dec 30 (4 empty searches)")])
        self.searched({9: 4, 4: 2})

        def change(lib):
            next(f for f in lib["files"] if f["item"] == 10)["monitored"] = False
        self.snap(change)
        v = self.run_est()["instances"]["radarr"]
        f = v["finish"]
        self.assertEqual((sum(f.values()), tuple(f)), (v["files"], GROUPS))
        x264 = [i for i in range(1, 61) if (i - 1) % 5 >= 2]
        self.assertEqual((f["can"], f["asked"], f["you"]), (2, 1, 2), f)                  # 3 and 4, 9, 5 and 10
        self.assertEqual(f["can"] + f["asked"] + f["waits"] + f["you"],
                         v["lanes"]["x264"]["files"] + v["lanes"]["cf_score"]["files"] + v["unmon_files"])
        self.assertGreaterEqual(f["waits"], len(x264) - 5)
        self.assertIs(v["finish_quality"], False)

    def searched(self, by):
        """{title id: how many searches of it brought nothing}, in the last days"""
        with open(os.path.join(self.tmp, T.RESULTS_FILE), "w") as fh:
            for i, n in by.items():
                for d in range(n, 0, -1):
                    at = (T.utcnow() - datetime.timedelta(days=d)).strftime("%Y-%m-%dT%H:%M:%SZ")
                    fh.write(json.dumps({"at": at, "instance": "radarr", "id": i, "season": "", "lane": "x264", "result": "nothing"}) + "\n")

    def test_the_searches_are_counted_from_their_results(self):
        """1.3.0 (opt-BEST): the one count (searches_since_better), no longer the rests' own number, and since the file came in"""
        self.rows([self.row(3), self.row(4)])
        with open(os.path.join(self.tmp, "sweep-meta.json"), "w") as fh:
            json.dump({"_data_sha": self.model.tool_info().get("data_sha"), "radarr:3:": {"streak": 5}}, fh)
        self.assertEqual(self.run_est()["instances"]["radarr"]["finish"]["asked"], 0)
        self.searched({3: 3, 4: 3})
        self.assertEqual(self.run_est()["instances"]["radarr"]["finish"]["asked"], 2)

        def change(lib):
            next(f for f in lib["files"] if f["item"] == 4)["added"] = T.utcnow().strftime("%Y-%m-%dT%H:%M:%SZ")
        self.snap(change)
        self.assertEqual(self.run_est()["instances"]["radarr"]["finish"]["asked"], 1)

    def test_files_below_the_quality_cutoff(self):
        self.rows([self.row(i, lane="cutoff") for i in range(1, 61)])
        before = self.run_est()["instances"]["radarr"]["finish"]

        def change(lib):
            lib["low_q_read"] = True
            for f in lib["files"]:
                f["low_q"] = True
        self.snap(change)
        v = self.run_est()["instances"]["radarr"]
        self.assertGreater(before["done"] + before["close"], 0)
        self.assertEqual((v["finish"]["done"] + v["finish"]["close"], v["finish"]["can"], v["finish_quality"]), (0, 60, True))

    def test_no_list_or_one_of_an_older_version(self):
        self.assertIsNone(self.run_est()["instances"]["radarr"]["finish"])
        with open(os.path.join(self.tmp, "sweep-targets.csv"), "w") as fh:
            fh.write("instance,app,id,title,season,gbh,lane,gain,reason,skip\nradarr,radarr,3,A,,1,x264,1,r,\n")
        self.assertIsNone(self.run_est()["instances"]["radarr"]["finish"])

    def test_the_missing_episodes_of_a_season_are_not_its_files(self):
        self.rows([self.row(3, lane="missing"), self.row(4, season=2)])
        self.assertEqual(T.finish_targets(self.tmp), {"radarr:4:2": [""]})

    def test_what_the_audit_keeps_of_a_file(self):
        for f, want in (({"id": 5, "qualityCutoffNotMet": True}, True), ({"id": 5, "qualityCutoffNotMet": False}, None), ({"id": 5}, None)):
            self.assertIs(T.snapshot_file({"id": 1, "title": "A", "monitored": True}, f, {}).get("low_q"), want)


class Audit(RV.Base):
    def test_whether_the_app_said_anything_about_the_quality(self):
        """True and False both count as said. An app that never sends it: Trends says these files aren't counted"""
        for val, want in ((None, False), (False, True), (True, True)):
            for f in (*self.radarr.files, *self.sonarr.files):
                f.pop("qualityCutoffNotMet", None)
                if val is not None:
                    f["qualityCutoffNotMet"] = val
            rc, out = self.run_cmd(T.cmd_audit)
            self.assertEqual(rc, 0, out)
            insts = T.read_snapshot(self.model.state_dir, "snapshot-files.json.gz")["instances"]
            self.assertEqual((insts["radarr"]["low_q_read"], insts["sonarr"]["low_q_read"]), (want, want), val)
            self.assertEqual(any(f.get("low_q") for f in insts["sonarr"]["files"]), val is True)


def est(quality=True, **why):
    f = dict(dict.fromkeys(GROUPS, 0), **why)
    n = sum(f.values())
    return {"files_at": "2026-12-20T05:00:00", "instances": {"radarr": {
        "files": n, "noup_files": 0, "unmon_files": 0, "mix": [], "finish": f, "finish_quality": quality,
        "lanes": {"x264": {"files": 0}, "cf_score": {"files": 0}}}}}


class Page(unittest.TestCase):
    ALL = {"done": 4000, "close": 11, "can": 300, "asked": 70, "waits": 60, "profile": 5, "you": 8}

    def text(self, h):
        return re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", h))

    def test_why_the_rest_waits(self):
        h = S.what_is_left_html(est(**self.ALL), {})
        t = self.text(h)
        for w in ("4,454", "4,011", "11 too close to its best", "<a href='/search'>300</a>", "<a href='/profiles'>13</a>",
                  "5 on profiles with upgrades off", "8 not monitored, specials, skipped or picked by you"):
            self.assertIn(w, h + t)
        self.assertIn("the last three searches or more found nothing better", t)
        for no in ("no better release", "By score only", "better quality"):
            self.assertNotIn(no, t)

    def test_an_audit_that_did_not_ask_about_the_quality(self):
        self.assertIn("radarr: not counting the files Radarr or Sonarr want in a better quality",
                      self.text(S.what_is_left_html(est(quality=False, **self.ALL), {})))

    def test_groups_that_do_not_add_up_show_the_three_numbers(self):
        for change in ({"done": 1}, {"done": "4000"}, {"can": None}):
            e = est(**self.ALL)
            e["instances"]["radarr"]["finish"].update(change)
            h = S.what_is_left_html(e, {})
            self.assertIn("nothing left to gain", h)
            self.assertNotIn("asked 3 times", h)


if __name__ == "__main__":
    unittest.main()
