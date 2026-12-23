"""1.0.9: files scored down by a format only a stored file can carry (a name that ends in .mp4: a release title never
has an extension). A release of the same file scores higher, so the arr shows an upgrade the replacement can't keep.
Read-only: a report in why-not, audit, sweep --preview and To fix. Offline; made-up fakes.
Run: python3 -m unittest tests.test_file_only_penalty -v"""
import io, json, os, sys, unittest, urllib.parse
from contextlib import redirect_stdout
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.dirname(HERE))
import _testenv  # noqa: E402,F401  each test starts clean (tests/_testenv.py)
import arrtool as T  # noqa: E402

PROFILE = {"id": 1, "name": "HD", "minUpgradeFormatScore": 1, "upgradeAllowed": True,
           "formatItems": [{"format": 1, "name": "x264 Tier 3", "score": 1100}, {"format": 2, "name": "MP4", "score": -500},
                           {"format": 3, "name": "LQ", "score": -25}, {"format": 4, "name": "Bad Audio", "score": -300},
                           {"format": 5, "name": "Large x264 (other group)", "score": 75},
                           {"format": 6, "name": "x264 kept (listed group)", "score": 400},
                           {"format": 7, "name": "File on disk", "score": 0}]}
WILD_SCENE = "The Wilderness 2025 1080p WEB H264-RGB"
WILD_FILE = "The Wilderness (2025) [WEBDL-1080p][x264]-RGB.mp4"


def cf(*names):
    return [{"name": n} for n in names]


class FakeArr:
    """GET only: a write is recorded and fails the test (assert_read_only)"""

    def __init__(self, app, items, files, parse, profiles=None):
        self.app, self.items, self.files, self.parse = app, items, files, parse
        self.profiles = profiles or [PROFILE]
        self.calls, self.writes = [], []

    def get(self, path):
        self.calls.append(("GET", path))
        u = urllib.parse.urlparse(path)
        p, q = u.path, urllib.parse.parse_qs(u.query)
        if p == "/qualityprofile":
            return [dict(x) for x in self.profiles]
        if p.startswith("/qualityprofile/"):
            return next(dict(x) for x in self.profiles if x["id"] == int(p.rsplit("/", 1)[1]))
        if p in ("/movie", "/series"):
            return [dict(x) for x in self.items]
        if p == "/moviefile":
            ids = {int(x) for x in q.get("movieId", [])}
            return [dict(f) for f in self.files if f.get("movieId") in ids]
        if p.startswith("/moviefile/"):
            return dict(next(f for f in self.files if f["id"] == int(p.rsplit("/", 1)[1])))
        if p == "/episodefile":
            return [dict(f) for f in self.files if f.get("seriesId") == int(q["seriesId"][0])]
        if p == "/parse":
            t = q["title"][0]
            if t not in self.parse:
                return {"title": t}
            names, score = self.parse[t]
            return {"title": t, "movie" if self.app == "radarr" else "series": {"id": 1},
                    "customFormats": cf(*names), "customFormatScore": score}
        raise KeyError(path)

    def _write(self, verb):
        def w(*a, **k):
            self.writes.append((verb, a))
        return w

    def __getattr__(self, name):
        if name in ("post", "put", "delete"):
            return self._write(name)
        raise AttributeError(name)


class FakeModel:
    def __init__(self, mode="tiered", state_dir=None):
        self.c = {"instances": {"lib": {"app": "radarr", "mode": mode}}}
        self.state_dir = state_dir

    def inst(self, n):
        return self.c["instances"].get(n)


def movie(fid, title, names, score, scene=None, rel=None, mid=1):
    return {"id": fid, "movieId": mid, "sceneName": scene, "relativePath": rel or f"{title}.mp4",
            "customFormats": cf(*names), "customFormatScore": score}


class Detection(unittest.TestCase):
    def check(self, f, parse, prof=PROFILE):
        cli = FakeArr("radarr", [], [f], parse)
        hit = T.file_only_penalty(cli, f, prof, {})
        self.assertEqual(cli.writes, [])
        return hit, cli

    def test_wilderness_mp4_is_flagged(self):
        f = movie(11, "w", ["x264 Tier 3", "MP4", "File on disk"], 600, WILD_SCENE, WILD_FILE)
        hit, _ = self.check(f, {WILD_SCENE: (["x264 Tier 3"], 1100)})
        self.assertEqual(hit["formats"], [["MP4", -500]])
        self.assertEqual((hit["file_score"], hit["release_score"], hit["gap"], hit["penalty"]), (600, 1100, 500, -500))

    def test_bobby_jones_yify_mp4_flags_only_the_mp4(self):
        scene = "Bobby Jones Stroke of Genius 2004 1080p BluRay x264-YIFY"
        f = movie(12, "b", ["LQ", "MP4", "File on disk"], -525, scene, "Bobby Jones (2004) [Bluray-1080p]-YIFY.mp4")
        hit, _ = self.check(f, {scene: (["LQ"], -25)})
        self.assertEqual(hit["formats"], [["MP4", -500]])      # LQ is on the release too: not file-only
        self.assertEqual(hit["gap"], 500)

    def test_penalty_the_release_also_carries_is_not_flagged(self):
        f = movie(13, "a", ["x264 Tier 3", "Bad Audio"], 800, "A 2020 1080p WEB H264-RGB")
        self.assertIsNone(self.check(f, {"A 2020 1080p WEB H264-RGB": (["x264 Tier 3", "Bad Audio"], 800)})[0])
        # a higher release score with the same penalty on both sides is a real upgrade, not this
        self.assertIsNone(self.check(f, {"A 2020 1080p WEB H264-RGB": (["x264 Tier 3", "Bad Audio"], 1300)})[0])

    def test_positive_file_only_bonus_is_never_flagged_and_not_parsed(self):
        f = movie(14, "k", ["x264 Tier 3", "Large x264 (other group)", "x264 kept (listed group)", "File on disk"],
                  1575, "K 2020 1080p BluRay x264-GRP")
        hit, cli = self.check(f, {"K 2020 1080p BluRay x264-GRP": (["x264 Tier 3"], 1100)})
        self.assertIsNone(hit)
        self.assertFalse([c for c in cli.calls if c[1].startswith("/parse")])
        # even an owner's negative override on the tool's own file-only formats is not this check's to flag
        prof = dict(PROFILE, formatItems=[dict(x, score=-500) if x["name"].startswith("Large x264") else x
                                          for x in PROFILE["formatItems"]])
        f2 = movie(15, "k", ["x264 Tier 3", "Large x264 (other group)"], 600, "K 2020 1080p BluRay x264-GRP")
        self.assertIsNone(self.check(f2, {"K 2020 1080p BluRay x264-GRP": (["x264 Tier 3"], 1100)}, prof)[0])

    def test_gap_below_the_upgrade_step_is_not_flagged(self):
        f = movie(16, "w", ["x264 Tier 3", "MP4"], 600, WILD_SCENE)
        prof = dict(PROFILE, minUpgradeFormatScore=600)
        self.assertIsNone(self.check(f, {WILD_SCENE: (["x264 Tier 3"], 1100)}, prof)[0])
        self.assertEqual(T.profile_upgrade_step(prof), 600)
        self.assertEqual(T.profile_upgrade_step({"minUpgradeFormatScore": 0}), 1)

    def test_no_scene_name_parses_the_file_name_without_its_extension(self):
        base = WILD_FILE[:-4]
        f = movie(17, "w", ["x264 Tier 3", "MP4"], 600, None, "The Wilderness (2025)/" + WILD_FILE)
        self.assertEqual(T.file_release_name(f), base)
        hit, cli = self.check(f, {base: (["x264 Tier 3"], 1100)})
        self.assertEqual(hit["formats"], [["MP4", -500]])
        self.assertIn(("GET", "/parse?title=" + urllib.parse.quote(base)), cli.calls)
        # only a media extension comes off: a dotted name keeps its last part
        self.assertEqual(T.file_release_name({"relativePath": "Movie.2020.1080p"}), "Movie.2020.1080p")
        self.assertEqual(T.file_release_name({}), "")

    def test_a_name_parse_cannot_match_is_not_flagged(self):
        f = movie(18, "w", ["x264 Tier 3", "MP4"], 600, WILD_SCENE)
        self.assertIsNone(self.check(f, {})[0])


class Scan(unittest.TestCase):
    def radarr(self):
        items = [{"id": 1, "title": "The Wilderness", "year": 2025, "qualityProfileId": 1, "hasFile": True},
                 {"id": 2, "title": "Fine Movie", "year": 2020, "qualityProfileId": 1, "hasFile": True},
                 {"id": 3, "title": "No File", "year": 2021, "qualityProfileId": 1, "hasFile": False}]
        files = [movie(11, "w", ["x264 Tier 3", "MP4"], 600, WILD_SCENE, WILD_FILE, mid=1),
                 movie(12, "f", ["x264 Tier 3"], 1100, "Fine 2020 1080p WEB H264-RGB", mid=2)]
        return FakeArr("radarr", items, files, {WILD_SCENE: (["x264 Tier 3"], 1100)})

    def test_protected_library_is_read_and_never_written(self):
        cli = self.radarr()
        res = T.file_only_scan(FakeModel("protect"), "lib", cli, "radarr")
        self.assertEqual([r["title"] for r in res["rows"]], ["The Wilderness"])
        self.assertEqual(cli.writes, [])
        self.assertEqual({c[0] for c in cli.calls}, {"GET"})

    def test_other_modes_are_left_out(self):
        self.assertIsNone(T.file_only_scan(FakeModel("addon"), "lib", self.radarr(), "radarr"))

    def test_parse_budget_counts_what_it_left(self):
        res = T.file_only_scan(FakeModel(), "lib", self.radarr(), "radarr", limit=0)
        self.assertEqual((res["rows"], res["unchecked"]), ([], 1))
        self.assertIn("1 more file(s) not checked", "\n".join(T.file_only_audit_lines("lib", res)))

    def test_sonarr_episode(self):
        scene = "Harbor Lights S01E02 1080p WEB H264-RGB"
        items = [{"id": 5, "title": "Harbor Lights", "year": 2001, "qualityProfileId": 1}]
        files = [{"id": 51, "seriesId": 5, "seasonNumber": 1, "sceneName": scene,
                  "relativePath": "Season 1/Harbor Lights - S01E02 [WEBDL-1080p][x264]-RGB.mp4",
                  "customFormats": cf("x264 Tier 3", "MP4"), "customFormatScore": 600},
                 {"id": 52, "seriesId": 5, "seasonNumber": 1, "sceneName": "x",
                  "relativePath": "Season 1/Harbor Lights - S01E03.mkv", "customFormats": cf("x264 Tier 3"),
                  "customFormatScore": 1100}]
        cli = FakeArr("sonarr", items, files, {scene: (["x264 Tier 3"], 1100)})
        res = T.file_only_scan(FakeModel(), "lib", cli, "sonarr")
        self.assertEqual(len(res["rows"]), 1)
        r = res["rows"][0]
        self.assertEqual((r["season"], r["file_id"], r["formats"]), (1, 51, [["MP4", -500]]))
        self.assertEqual(cli.writes, [])

    def test_audit_lines_and_why_not_words(self):
        res = T.file_only_scan(FakeModel(), "lib", self.radarr(), "radarr")
        text = "\n".join(T.file_only_audit_lines("lib", res))
        self.assertIn("- scored down by a file-only format: 1 file(s) in 1 title(s)", text)
        self.assertIn("  - The Wilderness: MP4 (-500), a release scores 500 higher", text)
        w = T.file_only_words("radarr", res["rows"][0])
        self.assertEqual(w[0], "This file is scored down by MP4 (-500), which its release name doesn't show.")
        self.assertIn("Its own release scores 500 higher", w[1])
        self.assertIn("An MKV from another group", w[2])       # 1.1.3 (FIX-9): what to do comes first
        self.assertIn("in Radarr", w[3])
        self.assertIn("your call", w[4])

    def test_why_not_item_check_reads_the_scored_file(self):
        cli = self.radarr()
        it = cli.items[0]
        listed = [{k: v for k, v in cli.files[0].items() if k not in ("customFormats", "customFormatScore")}]
        rows = T.file_only_for_item(FakeModel(), "lib", cli, "radarr", it, listed)
        self.assertEqual([r["formats"] for r in rows], [[["MP4", -500]]])
        self.assertEqual({c[0] for c in cli.calls}, {"GET"})

    def test_preview_tag_from_the_last_audit(self):
        import tempfile
        d = tempfile.mkdtemp()
        m = FakeModel(state_dir=d)
        res = T.file_only_scan(m, "lib", self.radarr(), "radarr")
        T.write_json_atomic(os.path.join(d, T.FILE_ONLY_FILE), {"at": "x", "instances": {"lib": res}})
        with mock.patch.object(T, "state_path", lambda model, *p: os.path.join(d, *p)):
            fl = T.file_only_flagged(m)
        self.assertIn("a search can't fix it", T.file_only_preview_tag(fl, {"instance": "lib", "id": 1}))
        self.assertEqual(T.file_only_preview_tag(fl, {"instance": "lib", "id": 2}), "")
        buf = io.StringIO()
        with redirect_stdout(buf):
            T.print_preview({"x264": [{"instance": "lib", "title": "The Wilderness", "season": "", "id": 1, "gbh": 4.0,
                                       "reason": "x264", "skip": None}]}, {"x264": 5}, 10, None, None, fl)
        self.assertIn("scored down by MP4 (-500)", buf.getvalue())


# ------------------------------------------------------------ why-not and audit end to end (MemArr fixture)
import test_adversarial as RV  # noqa: E402


def mp4_wrap(mem):
    """Fast Five (movie 1) as a .mp4 scored down by an 'MP4' format that a release of it never lists"""
    orig = mem.get

    def get(path):
        out = orig(path)
        p = urllib.parse.urlparse(path).path
        if p.startswith("/qualityprofile"):
            for pr in (out if isinstance(out, list) else [out]):
                pr["formatItems"] = list(pr.get("formatItems") or []) + [{"format": 999, "name": "MP4", "score": -500}]
                pr["minUpgradeFormatScore"] = 1
        if p.startswith("/moviefile"):
            for f in (out if isinstance(out, list) else [out]):
                if f.get("movieId") == 1:
                    f.update(sceneName="Fast.Five.2011.1080p.BluRay.x264-GRP", customFormatScore=-400,
                             customFormats=list(f.get("customFormats") or []) + [{"name": "MP4"}])
        if p == "/parse" and "Fast.Five" in path:
            out = dict(out, movie={"id": 1}, customFormatScore=100,
                       customFormats=[c for c in out.get("customFormats") or [] if c.get("name") != "MP4"])
        return out
    mem.get = get


class EndToEnd(RV.Base):
    def setUp(self):
        super().setUp()
        self.model.c["sweep"] = {"skip_keep": True, "skip_specials": True}
        self.writes = []
        for mem in (self.radarr, self.sonarr, self.disney):
            for verb in ("post", "put", "delete"):
                setattr(mem, verb, lambda *a, _v=verb, **k: self.writes.append((_v, a)))
        mp4_wrap(self.radarr)

    def tearDown(self):
        self.assertEqual(self.writes, [], "a check that only reads must not write")
        super().tearDown()

    def test_why_not_says_it_plainly(self):
        r = T.why_not(self.model, {"radarr": self.clients["radarr"]}, "Fast Five")
        t = r["titles"][0]
        self.assertEqual([x["formats"] for x in t["file_only"]], [[["MP4", -500]]])
        self.assertEqual([x["lane"] for x in t["targets"]], ["x264"])    # the lane is unchanged: no skip logic
        rc, out = self.run_cmd(T.cmd_why_not, title="Fast Five", season=None, json=False, only=["radarr"])
        self.assertEqual(rc, 0, out)
        self.assertIn("This file is scored down by MP4 (-500), which its release name doesn't show.", out)
        self.assertIn("An MKV from another group would not carry it", out)
        self.assertIn("flagged: scored down by a file-only format", out)

    def test_audit_section_and_state_file(self):
        rc, out = self.run_cmd(T.cmd_audit)
        self.assertEqual(rc, 0, out)
        self.assertIn("- scored down by a file-only format: 1 file(s) in 1 title(s)", out)
        self.assertIn("  - Fast Five: MP4 (-500), a release scores 500 higher", out)
        with open(T.state_path(self.model, T.FILE_ONLY_FILE)) as fh:
            d = json.load(fh)
        self.assertEqual([r["title"] for r in d["instances"]["radarr"]["rows"]], ["Fast Five"])
        self.assertEqual(d["instances"]["radarr"]["count"], 1)


# ------------------------------------------------------------ the page
import service as S  # noqa: E402
import test_container as C  # noqa: E402
from test_fixhub import wj  # noqa: E402


class Page(C.ServiceBase):
    def test_to_fix_suggestion_rows(self):
        svc = self.service(jobs={})
        lib = next(iter(self.cfg.get("instances") or {"radarr": 1}))
        wj(self.cfg["state_dir"], T.FILE_ONLY_FILE, {"at": "x", "instances": {lib: {"app": "radarr", "rows": [
            {"item": 4, "file_id": 9, "title": "Harbor <Lights>", "year": 2001, "season": "", "file": "h.mp4",
             "formats": [["MP4", -500]], "gap": 500, "penalty": -500}]},
            "gone-lib": {"app": "radarr", "rows": [{"item": 1, "title": "X", "formats": [["MP4", -500]], "gap": 500}]}}})
        rows = [i for i in svc.fix_items() if i["area"] == "fileonly"]
        self.assertEqual(len(rows), 1)                                   # a library the config lost is left out
        it = rows[0]
        self.assertEqual(S.FIX_TAB_OF["fileonly"], "suggestions")
        self.assertEqual(it["what"], "Harbor <Lights> (2001)")
        self.assertIn("MP4 (-500)", it["detail"])
        self.assertIn("An MKV from another group would not carry it", it["fix"])
        self.assertEqual(it["link"], S.title_href(lib, 4))
        html = S.render_fix([dict(it, ignored=False)], tab="suggestions")
        self.assertIn("Harbor &lt;Lights&gt;", html)
        self.assertNotIn("<Lights>", html)

    def test_why_not_page_section(self):
        t = {"app": "radarr", "file_only": [{"file": "a<b>.mp4", "formats": [["MP4", -500]], "gap": 500}]}
        html = S.why_not_file_only_html(t)
        self.assertIn("Scored down by a file-only format", html)
        self.assertIn("a&lt;b&gt;.mp4", html)
        self.assertEqual(html.count("<li>"), 5)
        self.assertEqual(S.why_not_file_only_html({"file_only": "junk"}), "")


if __name__ == "__main__":
    unittest.main()
