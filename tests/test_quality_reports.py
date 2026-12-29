"""Quality data (extras block, edition traps, versioned repacks), and the read-only
quality reports. Offline. Run: python3 -m unittest discover -s tests -v"""
import copy, io, json, os, sys, tarfile, unittest, urllib.error
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.dirname(HERE))
import _testenv  # noqa: E402,F401  each test starts clean (tests/_testenv.py)
import arrtool as T  # noqa: E402
import service as S  # noqa: E402
import test_features as F  # noqa: E402
import test_integration as I  # noqa: E402
import test_adversarial as RV  # noqa: E402


def model():
    return T.Model(config_path=I.CONFIG, need_overlay=False)


def matched(m, name, title, app=None):
    R = T.Builder(m, name).build()
    return set(T.evaluate(list(R["cfs"].values()), title, app or m.inst(name)["app"]))


# ---------------------------------------------------------------- extras
class Extras(unittest.TestCase):
    def setUp(self):
        self.m = model()

    def test_extras_disc_blocked_title_word_not(self):
        self.assertIn("Extras (block)", matched(self.m, "radarr", "Movie.2010.Extras.1080p.BluRay.x264-GRP"))
        self.assertIn("Extras (block)", matched(self.m, "radarr", "Movie.2010.Bonus.Disc.1080p.BluRay.x264-GRP"))
        self.assertIn("Extras (block)", matched(self.m, "radarr", "Movie 2010 Special Features 1080p BluRay x264-GRP"))
        for t in ("Extras.2005.1080p.BluRay.x264-GRP", "Movie.2010.1080p.BluRay.x264-BONUS",
                  "The.Extra.Man.2010.1080p.BluRay.x264-GRP"):
            self.assertNotIn("Extras (block)", matched(self.m, "radarr", t), t)

    def test_radarr_only(self):
        self.assertNotIn("Extras (block)", T.Builder(self.m, "sonarr").build()["cfs"])
        self.assertEqual(T.Builder(self.m, "radarr").build()["scores"]["Extras (block)"], -10000)


# ---------------------------------------------------------------- edition traps
class EditionTraps(unittest.TestCase):
    def setUp(self):
        self.m = model()

    def test_off_unless_the_feature_is_set(self):
        self.assertFalse([c for c in T.Builder(self.m, "radarr").build()["cfs"] if "Sing-Along" in c])

    def test_kids_library_blocks_and_noir_group_is_safe(self):
        self.m.inst("radarr").setdefault("features", {})["edition_traps"] = True
        blocked = {
            "Frozen.2013.Sing-Along.Edition.1080p.BluRay.x264-GRP": "Sing-Along version (block)",
            "Frozen.2013.Sing.A.Long.1080p.WEB-DL.x264-GRP": "Sing-Along version (block)",
            "Logan.2017.Noir.Edition.1080p.BluRay.x264-GRP": "Black-and-white edition (block)",
            "Movie.2019.Black.and.White.1080p.BluRay.x264-GRP": "Black-and-white edition (block)",
            "Movie.2020.WiTH.ASL.1080p.WEB-DL.x264-GRP": "Sign-language edition (block)"}
        for t, cf in blocked.items():
            self.assertIn(cf, matched(self.m, "radarr", t), t)
        safe = ["Movie.2020.1080p.BluRay.x265-NeoNoir", "Movie.2020.1080p.BluRay.x265-Noir.mkv",
                "Sing.2016.1080p.BluRay.x264-GRP", "Black.and.White.1999.1080p.BluRay.x264-GRP",
                "Noir.Edition.1990.1080p.BluRay.x264-GRP"]
        for t in safe:
            self.assertFalse([c for c in matched(self.m, "radarr", t) if "(block)" in c and "edition" in c.lower()
                              or "Sing-Along" in c], t)

    def test_tv_needs_the_episode_tag_first(self):
        self.m.inst("sonarr").setdefault("features", {})["edition_traps"] = True
        self.assertIn("Sing-Along version (block)",
                      matched(self.m, "sonarr", "Show.S01E01.Sing-Along.1080p.WEB-DL.x264-GRP"))
        self.assertNotIn("Sing-Along version (block)",
                         matched(self.m, "sonarr", "Sing.Along.Show.S01E01.1080p.WEB-DL.x264-GRP"))

    def test_feature_is_known(self):
        self.assertIn("edition_traps", T.KNOWN_FEATURES)


# ---------------------------------------------------------------- versioned repacks
class Repacks(unittest.TestCase):
    def setUp(self):
        self.m = model()

    def test_each_version_is_its_own_format(self):
        want = {"Movie.2020.1080p.BluRay.x264-DON": set(),
                "Movie.2020.REPACK.1080p.BluRay.x264-DON": {"Repack or proper"},
                "Movie.2020.PROPER.1080p.BluRay.x264-DON": {"Repack or proper"},
                "Movie.2020.REPACK2.1080p.BluRay.x264-DON": {"Repack v2"},
                "Movie.2020.REAL.PROPER.1080p.BluRay.x264-DON": {"Repack v2"},
                "Movie.2020.REPACK3.1080p.BluRay.x264-DON": {"Repack v3"},
                "Movie.2020.REAL.REAL.PROPER.1080p.BluRay.x264-DON": {"Repack v3"}}
        for t, cfs in want.items():
            self.assertEqual({c for c in matched(self.m, "radarr", t) if c.startswith("Repack")}, cfs, t)

    def test_repack2_scores_above_repack(self):
        R = T.Builder(self.m, "radarr").build()
        s = R["scores"]
        self.assertLess(s["Repack or proper"], s["Repack v2"])
        self.assertLess(s["Repack v2"], s["Repack v3"])
        self.assertLess(s["Repack v3"] - s["Repack or proper"], R["thresholds"]["minUpgradeFormatScore"])


class RepackOtherGroup(RV.Base):
    def test_flagged_in_upgrade_report(self):
        now = F.utc()
        tier = [{"name": "x264 Tier 1"}]
        self.radarr.history = [
            {"eventType": "movieFileDeleted", "date": now, "movieId": 1, "data": {"reason": "Upgrade"},
             "sourceTitle": "Fast.Five.2011.1080p.BluRay.x264-DON", "customFormatScore": 1800, "customFormats": tier},
            {"eventType": "downloadFolderImported", "date": now, "movieId": 1, "data": {},
             "sourceTitle": "Fast.Five.2011.REPACK.1080p.BluRay.x264-CtrlHD", "customFormatScore": 1900,
             "customFormats": tier}]
        rows, _ = T.upgrade_ledger(self.model, "radarr", self.radarr, "radarr", 30)
        self.assertTrue(rows[0].get("repack_other_group"), rows)
        rc, out = self.run_cmd(T.cmd_upgrade_report, days=30, loop_min=3)
        self.assertIn("another group's REPACK/PROPER", out)


# ---------------------------------------------------------------- language
class Language(unittest.TestCase):
    def f(self, langs):
        return {"mediaInfo": {"audioLanguages": langs}, "sceneName": "Film.2020.1080p.DUBBED-GRP"}

    def test_rules(self):
        en = {"originalLanguage": {"name": "English"}}
        ko = {"originalLanguage": {"name": "Korean"}}
        self.assertIsNone(T.language_problem(self.f("eng/eng"), en))
        self.assertIsNone(T.language_problem(self.f("kor"), ko))                    # original language: fine
        self.assertIsNone(T.language_problem(self.f("jpn/eng"), {"originalLanguage": {"name": "Japanese"}}))
        self.assertIn("first audio track is rus", T.language_problem(self.f("rus/eng"), en))
        self.assertIn("audio is fre", T.language_problem(self.f("fre"), en))
        self.assertIsNone(T.language_problem(self.f("und"), en))                    # unknown: no verdict
        self.assertIsNone(T.language_problem(self.f(""), en))
        self.assertIsNone(T.language_problem(self.f("arc/eng"), {"originalLanguage": {"name": "Aramaic"}}))
        self.assertIn("wanted Korean or English", T.language_problem(self.f("spa"), ko))
        # 1.0.5: a release name that says nothing of a dub: the film as it was made (TMDB's one language is often the
        # country that made it), not flagged
        self.assertIsNone(T.language_problem({"mediaInfo": {"audioLanguages": "spa"}, "relativePath": "Film.mkv"},
                                             {"originalLanguage": {"name": "French"}}))

    def test_in_import_check(self):
        b = RV.Base("run")
        b.setUp()
        self.addCleanup(b.tearDown)
        b.radarr.items[0]["originalLanguage"] = {"name": "English"}
        b.radarr.files[0]["mediaInfo"]["audioLanguages"] = "ita/eng"
        rc, out = b.run_cmd(T.cmd_import_check, days=0, only=["radarr"])
        self.assertIn("first audio track is ita", out)


# ---------------------------------------------------------------- HDR, group parse, prefixes
def f4k(rt, group="GRP", res=2160):
    return {"releaseGroup": group, "relativePath": f"M.2160p-{group}.mkv", "quality": {"quality": {"resolution": res}},
            "mediaInfo": {"videoDynamicRangeType": rt, "resolution": "3840x2160" if res >= 2160 else "1920x1080"}}


class Audits(unittest.TestCase):
    def setUp(self):
        self.m = model()

    def test_hdr_rows(self):
        it = {"title": "M", "year": 2020}
        files = [(it, f4k("DV")), (it, f4k("DV HDR10")), (it, f4k("DV HDR10", "Flights")), (it, f4k("")),
                 (it, f4k("HDR10Plus", "BiTOR")), (it, f4k("", res=1080))]
        rows, kinds = T.hdr_rows(self.m, [it], files)
        probs = [p for r in rows for p in r["problems"]]
        self.assertEqual(sum(kinds.values()), 5)                                    # the 1080p file isn't counted
        self.assertTrue(any("no HDR10 fallback" in p for p in probs))
        self.assertTrue(any(p.startswith("Flights:") for p in probs))
        self.assertTrue(any(p.startswith("BiTOR:") for p in probs))
        self.assertTrue(any("SDR at 2160p" in p for p in probs))
        self.assertEqual(len(rows), 4)                                              # plain DV HDR10 is fine

    def test_group_audit(self):
        it = {"title": "M"}
        files = [(it, {"releaseGroup": "", "relativePath": "M (2020) [Bluray-1080p]-QxR.mkv"}),
                 (it, {"releaseGroup": "10bit-HDS", "relativePath": "M.x265-10bit-HDS.mkv"}),
                 (it, {"releaseGroup": "QxR", "relativePath": "M (2020)-QxR.mkv"}),
                 (it, {"releaseGroup": "", "relativePath": "M (2020)-UNKNOWNGRP.mkv"})]
        rows, empty = T.group_audit_rows(self.m, "radarr", [it], files)
        self.assertEqual(empty, 2)
        self.assertEqual([(r["stored"], r["found"], r["fix"]) for r in rows],
                         [("", "QxR", "repair-names"), ("10bit-HDS", "HDS", "relabel-groups (group_relabel)")])


# ---------------------------------------------------------------- doctor checks
class DoctorChecks(RV.Base):
    def test_web_page_instead_of_json(self):
        msg = T.not_json_hint("GET", "/system/status", b"<!DOCTYPE html><html>login", "http://x/login?returnUrl=/")
        self.assertIn("got a web page, not JSON (redirected to http://x/login", msg)
        self.assertIn("not JSON", T.not_json_hint("GET", "/x", b"garbage"))

    def test_duplicate_names_and_zero_size(self):
        cfs = [{"name": "LQ", "specifications": []}, {"name": "lq", "specifications": []},
               {"name": "Big", "specifications": [{"name": "Size", "implementation": "SizeSpecification",
                                                   "negate": False, "fields": [{"name": "min", "value": 0},
                                                                               {"name": "max", "value": 0}]}]}]
        self.radarr.get_orig = self.radarr.get
        self.radarr.get = lambda p: cfs if p == "/customformat" else self.radarr.get_orig(p)
        F_, _ = T.lint_instance(self.model, "radarr", "radarr", self.radarr)
        checks = {f["check"] for f in F_}
        self.assertIn("cf-duplicate", checks)
        self.assertIn("cf-size-zero", checks)

    def test_built_formats_never_have_a_zero_size_max(self):
        R = T.Builder(self.model, "radarr").build()
        self.assertFalse([f for f in T.invariants(self.model, "radarr", R, [], []) if "size condition" in f])
        R["cfs"]["Bad"] = {"name": "Bad", "specifications": [T.size_spec("S", 0, 0)]}
        self.assertTrue([f for f in T.invariants(self.model, "radarr", R, [], []) if "size condition" in f])


class GroupAuditCut(RV.Base):
    def test_a_cut_list_keeps_a_mark_for_each_file(self):
        """1.1.9 (R2-5): To fix's Hide is for every file of the row, not the first 500"""
        rows = [{"title": "Made Up", "file": f"f{k}.mkv", "stored": "", "found": "G", "fix": "repair-names"} for k in range(600)]
        for n, want in ((600, [600]), (500, [])):
            with mock.patch.object(T, "group_audit_rows", lambda *a: (rows[:n], 0)):  # noqa: B023
                self.run_cmd(T.cmd_group_audit)
            v = T.load_json(T.state_path(self.model, "group-audit.json"), "x")["instances"]["radarr"]
            self.assertEqual((len(v["rows"]), [len(x[3]) for x in v["marks"]]), (500, want))


# ---------------------------------------------------------------- trash-watch v2, bad dual groups
def gspec(g):
    return {"name": g, "implementation": "ReleaseGroupSpecification", "negate": False, "fields": {"value": f"^({g})$"}}


def tspec(name, rx):
    return {"name": name, "implementation": "ReleaseTitleSpecification", "negate": False, "fields": {"value": rx}}


class TrashWatchDiff(RV.Base):
    def fetcher(self, files):
        def get(url):
            app, name = url.split("/json/")[1].split("/cf/")
            key = f"{app}/{name[:-5]}"
            if key not in files:
                raise urllib.error.HTTPError(url, 404, "nf", {}, None)
            return json.dumps({"specifications": files[key]}).encode()
        return get

    def watch(self, files):
        orig = T.fetch_url
        T.fetch_url = self.fetcher(files)
        try:
            rc, out = self.run_cmd(T.cmd_trash_watch)
        finally:
            T.fetch_url = orig
        with open(os.path.join(self.model.state_dir, "trash-watch.json")) as fh:
            return rc, out, json.load(fh)

    def test_value_change_file_gone_and_mismatch(self):
        d = self.model.d
        t1 = d["x264_groups"]["br1"][0]
        ranked = d["x264_groups"]["br1"][1]
        files = {"radarr/lq": [gspec(d["lq_groups"][0])],
                 "radarr/hd-bluray-tier-02": [gspec(t1)],
                 "radarr/extras": [tspec("Extras", r"\bExtras\b")],
                 "radarr/lq-release-title": [tspec("Catches ranked", rf"-{ranked}$")],
                 "radarr/upscaled": [tspec("Upscaled", r"\bUpscale\b")]}
        rc, out, rep = self.watch(files)
        kinds = {(r["kind"], r["group"]) for r in rep["rows"]}
        self.assertIn(("tier_mismatch", t1), kinds)
        self.assertIn(("lq_vs_ranked", ranked), kinds)
        self.assertIn("radarr/extras", rep["specs"])
        # next run: a regex changed under the same name, a condition added, a seen file gone
        files["radarr/extras"] = [tspec("Extras", r"\bExtras?\b"), tspec("Bonus", r"\bBonus\b")]
        del files["radarr/upscaled"]
        rc, out, rep = self.watch(files)
        self.assertEqual(rc, 1, out)
        kinds = {(r["kind"], r["group"]) for r in rep["rows"]}
        self.assertIn(("regex_changed", "radarr/extras: Extras"), kinds)
        self.assertIn(("spec_added", "radarr/extras: Bonus"), kinds)
        self.assertIn(("file_gone", "radarr/upscaled"), kinds)
        self.assertNotIn("radarr/upscaled", rep["specs"])
        # unchanged since: nothing new
        rc, out, rep = self.watch(files)
        self.assertEqual(rc, 0, out)

    def test_acknowledged_and_x265_lq_are_silent(self):
        x265 = self.model.d["x265_tiers"]["tigole"]["names"][0]
        self.model.c["trash_watch"] = {"acknowledged": ["ZZOK"]}
        rc, out, rep = self.watch({"radarr/lq": [gspec(x265), gspec("ZZOK")]})
        rc, out, rep = self.watch({"radarr/lq": [gspec(x265), gspec("ZZOK"), gspec("ZZNEW")]})
        self.assertEqual(rc, 1, out)
        self.assertIn("ZZNEW", out)
        self.assertNotIn("ZZOK ", out)
        self.assertNotIn(x265 + " ", out)
        self.assertIn("2 acknowledged", out)


class BitDepthGroup(unittest.TestCase):
    def test_10bit_prefix_still_matches_the_group(self):
        m = model()
        R = T.Builder(m, "radarr").build()
        g = m.d["x264_groups"]["br1"][0]
        rx = next(sp for sp in R["cfs"]["x264 Tier 1"]["specifications"]
                  if sp["implementation"] == "ReleaseGroupSpecification" and sp["name"] == g)["fields"][0]["value"]
        import re
        for x in (g, f"10bit-{g}", f"8bit-{g}"):
            self.assertTrue(re.search(rx, x, re.I), x)
        for x in (f"x{g}", f"10bit-{g}x", f"12bit-{g}"):
            self.assertFalse(re.search(rx, x, re.I), x)


class SizeFingerprint(unittest.TestCase):
    def test_outlier_below_its_group(self):
        def f(group, gb, codec="x265"):
            return ({"title": f"M{gb}", "runtime": 120},
                    {"releaseGroup": group, "size": gb * 1e9, "quality": {"quality": {"resolution": 1080}},
                     "mediaInfo": {"runTime": "2:00:00", "videoCodec": codec}})
        files = [f("Sev", x) for x in (12, 13, 14, 13.5, 12.5, 4)] + [f("LEGACY265", 1)] * 6 + [f("Tiny", 1)] * 2
        out = T.size_outliers(T.size_bands(files, ["LEGACY265"]))
        self.assertEqual([(r["title"], r["group"]) for r in out], [("M4", "sev")])
        self.assertEqual(T.size_outliers(T.size_bands(files[:4])), [])               # under 5 files: no band


class Streaming(unittest.TestCase):
    def test_new_services_and_title_words(self):
        m = model()
        for n in ("radarr", "sonarr"):
            for t in ("Movie.2020.1080p.iP.WEB-DL.AAC2.0.H.264-GRP", "Show.S01E01.1080p.NOW.WEB-DL.DDP5.1.H.264-GRP",
                      "Movie.2020.1080p.CRAV.WEB-DL.DDP5.1.H.264-GRP", "Movie.2020.1080p.ROKU.WEB-DL.DDP5.1.H.264-GRP"):
                self.assertIn("Streaming service", matched(m, n, t), (n, t))
            for t in ("Ip.Man.2008.1080p.WEB-DL.x264-GRP", "Now.You.See.Me.2013.1080p.BluRay.x264-GRP",
                      "Movie.2020.1080p.CBC.BluRay.x264-GRP"):
                self.assertNotIn("Streaming service", matched(m, n, t), (n, t))


def tarball(top, files):
    buf = io.BytesIO()
    with tarfile.open(fileobj=buf, mode="w:gz") as tf:
        for name, text in files.items():
            b = text.encode()
            ti = tarfile.TarInfo(f"{top}/{name}")
            ti.size = len(b)
            tf.addfile(ti, io.BytesIO(b))
    return buf.getvalue()


SCHEMA = """CREATE TABLE regular_expressions (name TEXT PRIMARY KEY, pattern TEXT);
CREATE TABLE custom_format_conditions (custom_format_name TEXT, name TEXT, type TEXT, arr_type TEXT, negate INT,
  required INT, PRIMARY KEY (custom_format_name, name));
CREATE TABLE condition_patterns (custom_format_name TEXT, condition_name TEXT, regular_expression_name TEXT,
  PRIMARY KEY (custom_format_name, condition_name));
"""


def dict_ops(groups):
    """one Tier 5 format and one Banned format with the given {format: [groups]}"""
    out = []
    for cf, gs in groups.items():
        rx = "(?<=^|[\\s.-])(" + "|".join(gs) + ")\\b"
        out.append(f"insert into regular_expressions (name, pattern) values ('{cf} rx', '{rx}');")
        out.append(f"INSERT INTO custom_format_conditions VALUES ('{cf}', 'g', 'release_group', 'all', 0, 0);")
        out.append(f"INSERT INTO condition_patterns VALUES ('{cf}', 'g', '{cf} rx');")
    return "\n".join(out)


class DictWatch(RV.Base):
    def fetch(self, groups):
        db = tarball("database-2", {"pcd.json": json.dumps({"dependencies": {
            "https://github.com/Dictionarry-Hub/schema": "1.1.0"}}), "ops/1.data.sql": dict_ops(groups)})
        schema = tarball("schema-1.1.0", {"ops/0.schema.sql": SCHEMA})
        return lambda url: db if "database" in url else schema

    def watch(self, groups):
        orig = T.fetch_url
        T.fetch_url = self.fetch(groups)
        try:
            return self.run_cmd(T.cmd_dict_watch)
        finally:
            T.fetch_url = orig

    def test_debounced_changes_and_disagreements(self):
        ranked = self.model.d["x264_groups"]["br1"][0]
        lq = self.model.d["lq_groups"][0]
        g = {"1080p Quality Tier 5": ["AAA", lq], "Banned Groups": [ranked]}
        rc, out = self.watch(g)
        self.assertEqual(rc, 0, out)                                     # first run: the baseline
        self.assertIn(f"{ranked}", out)
        self.assertIn("Dictionarry bans it", out)
        self.assertIn("you list it as LQ", out)
        g2 = {"1080p Quality Tier 5": ["AAA", "BBB", lq], "Banned Groups": [ranked]}
        rc, out = self.watch(g2)
        self.assertEqual(rc, 0, out)                                     # seen once: waits for a second run
        self.assertIn("1 change(s) waiting", out)
        rc, out = self.watch(g)                                          # flip-flopped back: nothing
        self.assertEqual(rc, 0, out)
        self.watch(g2)
        rc, out = self.watch(g2)                                         # twice in a row: real
        self.assertEqual(rc, 1, out)
        self.assertIn("ADDED    BBB", out)
        with open(os.path.join(self.model.state_dir, "known-groups.json")) as fh:
            self.assertIn("bbb", json.load(fh)["groups"])

    def test_unreadable_database_stops(self):
        orig = T.fetch_url
        T.fetch_url = lambda url: b"not a tarball"
        try:
            with self.assertRaisesRegex(T.Abort, "can't read the database"):
                self.run_cmd(T.cmd_dict_watch)
        finally:
            T.fetch_url = orig

    def test_groups_report_says_who(self):
        T.write_json_atomic(T.state_path(self.model, "known-groups.json"),
                            {"groups": {"zzgrp": [{"source": "Dictionarry", "list": "1080p Quality Tier 2"}]}})
        self.assertEqual(T.who_is(self.model)["zzgrp"], ["Dictionarry: 1080p Quality Tier 2"])
        self.assertEqual(T.suggest_tier(["Dictionarry: 1080p Quality Tier 2"]), "t2")
        self.assertEqual(T.suggest_tier(["TRaSH: LQ (radarr/lq)"]), "lq")
        self.assertIsNone(T.suggest_tier(["Dictionarry: 1080p Quality Tier 6"]))


class AnotherWriter(unittest.TestCase):
    def test_back_twice_after_a_fix(self):
        h = {}
        k = {"format 'LQ'"}
        self.assertEqual(T.writer_suspects(h, "r", k), [])          # drifts once
        self.assertEqual(T.writer_suspects(h, "r", k), [])          # still the same drift, not a new one
        self.assertEqual(T.writer_suspects(h, "r", set()), [])      # fixed
        self.assertEqual(T.writer_suspects(h, "r", k), ["format 'LQ'"])   # back again

    def test_the_line_names_a_hand_edit_too(self):
        """1.1.2 (56): a score changed by hand in the arr comes back the same way as another tool's write"""
        line = T.writer_suspect_line("sonarr-b", "sonarr", ["profile '1080p': x265 QxR"], 2)
        self.assertTrue(line.startswith("sonarr-b: another tool is probably writing this library: "
                                        "profile '1080p': x265 QxR came back after being fixed (2 times)."), line)
        self.assertIn("changed by hand in Sonarr: the next Apply puts Optimizearr's value back", line)
        self.assertIn("stop its schedule for this library", line)
        import service as S
        self.assertEqual(S.DRIFT_WRITER_RX.search(line).group(1), "sonarr-b")   # the page still finds the library
        self.assertIn("by hand in Radarr", T.writer_suspect_line("r", "radarr", ["x"], 3))
        # a Language guards only library: its tool stays, and gets the guards' names
        line = T.writer_suspect_line("r", "radarr", ["x"], 3, ["AI dub (block)", "Foreign dub (RU/UA)"])
        self.assertEqual(S.DRIFT_WRITER_RX.search(line).group(1), "r")
        self.assertIn("Keep that tool", line)
        self.assertIn("AI dub (block), Foreign dub (RU/UA)", line)
        self.assertNotIn("stop its schedule", line)

    def test_a_value_change_stays_until_the_update_that_brings_it(self):
        row = {"kind": "regex_changed", "group": "radarr/lq: X", "trash": ["radarr/lq"], "ours": [], "note": "a -> b"}
        first = T.trash_value_kept([dict(row)], None)
        again = T.trash_value_kept([], first)
        self.assertEqual([(r["group"], r["at"], r["kept"]) for r in again], [(row["group"], first[0]["at"], True)])
        self.assertEqual(len(T.trash_value_kept([dict(row, note="b -> c")], again)), 1)      # the newer change only
        with mock.patch.object(T, "VERSION", "99.0.0"):
            self.assertEqual(T.trash_value_kept([], again), [])
        self.assertIn("TRaSH changed this", S.render_guides({"at": "2026-12-20T10:00:00", "rows": again, "notes": []}, None))

    def test_keys(self):
        ops = {"cf_update": [{"old_name": "LQ", "body": {"name": "LQ"}}], "cf_create": [], "profile_update": [
            {"name": "1080p", "changes": ["Streaming service: Hulu (penalty): 0 -> -700"]}], "qdef_update": None, "mm_update": {}}
        self.assertEqual(T.drift_keys(ops), {"format 'LQ'", "profile '1080p': Streaming service: Hulu (penalty)"})


class TrashPage(unittest.TestCase):
    def test_new_kinds_and_ack(self):
        rep = {"at": "x", "rows": [
            {"group": "SoLaR", "kind": "tier_mismatch", "trash": ["radarr/hd-bluray-tier-02"], "note": "TRaSH tier 2"},
            {"group": "radarr/extras: Extras", "kind": "regex_changed", "trash": ["radarr/extras"], "note": "a -> b"},
            {"group": "Tigole", "kind": "conflict", "trash": ["radarr/lq"], "ack": True}]}
        page = S.render_guides(rep, None)
        self.assertIn("Stage as x264 Tier 2", page)
        self.assertIn("TRaSH changed a condition", page)
        self.assertIn("1 acknowledged", page)
        self.assertNotIn(">Tigole<", page)


class BadDual(unittest.TestCase):
    def test_short_names_are_exact_group_specs(self):
        m = model()
        self.assertIn("LQ groups (block)", matched(m, "radarr", "Movie.2020.1080p.BluRay.x264-FF"))
        self.assertNotIn("LQ groups (block)", matched(m, "radarr", "Movie.2020.1080p.BluRay.x264-FFT"))
        self.assertNotIn("LQ groups (block)", matched(m, "radarr", "FF.Movie.2020.1080p.BluRay.x264-DON"))
        self.assertIn("LQ groups (block)", matched(m, "radarr", "Movie.2020.1080p.WEB-DL.x264-Will1869"))


if __name__ == "__main__":
    unittest.main()
