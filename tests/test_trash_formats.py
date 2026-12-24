"""TRaSH's non-tier custom formats, cf-groups, conflicts.json and quality-size presets: vendored into
data/trash-formats.json by tools/vendor_trash.py from a local checkout (never fetched at run time), shown on the
Templates page and staged into one library's custom_formats or quality_sizes through the pending config (no new
write: plan → Apply writes them). conflicts.json is refused at staging. Offline: no network, no arr.
Run: python3 -m unittest discover -s tests -v"""
import json, os, re, sys, tempfile, shutil, unittest
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "tools"))
import _testenv  # noqa: E402,F401  each test starts clean (tests/_testenv.py)
import arrtool as T  # noqa: E402
import service as S  # noqa: E402
import vendor_trash as V  # noqa: E402
import test_title_page as P3  # noqa: E402

DATA = os.path.join(ROOT, "data", "trash-formats.json")
CAT = T.trash_catalog()


def fid(app, name):
    return next(f["id"] for f in CAT[app]["formats"].values() if f["name"] == name)


def gid(app, name):
    return next(g["id"] for g in CAT[app]["groups"] if g["name"] == name)


class VendoredCopy(unittest.TestCase):
    def test_loads_with_source_and_every_part(self):
        self.assertRegex(CAT["source"]["commit"], r"^[0-9a-f]{40}\Z")
        self.assertRegex(CAT["source"]["date"], r"^\d{4}-\d\d-\d\d\Z")
        for app in ("radarr", "sonarr"):
            a = CAT[app]
            self.assertEqual({f["category"] for f in a["formats"].values()}, set(T.TRASH_CATEGORIES))
            self.assertTrue(a["groups"] and a["conflicts"] and a["sizes"])
            for g in a["groups"]:
                self.assertTrue(all(m["id"] in a["formats"] for m in g["formats"]))

    def test_every_stageable_entry_passes_the_config_check(self):
        n = 0
        for app in ("radarr", "sonarr"):
            for f in CAT[app]["formats"].values():
                errs = T.custom_format_errors([f["entry"]])
                self.assertEqual(bool(errs), bool(f["unusable"]), f["name"])
                self.assertEqual(f["entry"]["_trash_id"], f["id"])
                self.assertEqual(f["entry"]["score"], 0)
                n += not f["unusable"]
        self.assertGreater(n, 150)
        # the .NET-only look-behinds are listed, not staged
        self.assertIn("regex", " ".join(CAT["radarr"]["formats"][fid("radarr", "MA")]["unusable"]))

    def test_sizes_fit_the_arrs_ranges(self):
        for app, top in (("radarr", 2000), ("sonarr", 1000)):
            for z in CAT[app]["sizes"]:
                for q, v in z["qualities"].items():
                    self.assertTrue(0 <= v["min"] <= (v["preferred"] or top) <= (v["max"] or top) <= top, (app, q))
                    self.assertFalse(T.quality_sizes_conf_errors("x", {"app": app, "quality_sizes": {q: v}}))

    def test_file_is_exactly_what_the_tool_writes_and_named_in_notice(self):
        with open(DATA, encoding="utf-8") as fh:
            text = fh.read()
        self.assertEqual(text, V.dumps(json.loads(text)))           # regenerated, not hand-edited
        with open(os.path.join(ROOT, "NOTICE"), encoding="utf-8") as fh:
            notice = fh.read()
        self.assertIn("data/trash-formats.json", notice)
        self.assertIn(CAT["source"]["commit"][:12], notice)

    def test_never_fetched_at_run_time(self):
        for fn in ("arrtool.py", "service.py"):
            src = _testenv.source_text(os.path.join(ROOT, fn))
            self.assertNotRegex(src, r"https?://[^\s'\"]*(cf-groups|conflicts\.json|quality-size)")
        with mock.patch.object(T, "fetch_url", side_effect=AssertionError("fetched")):
            T._TRASH_CACHE.clear()
            self.assertTrue(T.trash_catalog())

    def test_malformed_file_is_left_out(self):
        d = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, d)
        with open(os.path.join(d, T.TRASH_FORMATS_FILE), "w") as fh:
            json.dump({"source": {"commit": "<script>"}, "radarr": {
                "formats": {"x" * 32: {"name": "Bad", "category": "HDR"},
                            "a" * 32: {"name": "Ok", "category": "Nope", "specifications": []},
                            "b" * 32: {"name": "Fine", "category": "HDR", "specifications": [
                                T.spec("x", "ReleaseTitleSpecification", r"\bHDR\b")]}},
                "groups": [{"id": "c" * 32, "name": "G", "category": "HDR", "formats": [{"id": "b" * 32}, {"id": "zz"}]}],
                "conflicts": [[{"id": "b" * 32, "name": "Fine"}], "junk"],
                "sizes": [{"name": "../x", "qualities": []},
                          {"name": "movie", "qualities": [{"quality": "WEBDL-1080p", "min": 1, "preferred": 5000,
                                                           "max": 10}]}]}}, fh)
        c = T.trash_catalog(d)
        self.assertEqual(c["source"]["commit"], "")
        self.assertEqual(list(c["radarr"]["formats"]), ["b" * 32])
        self.assertEqual([m["id"] for m in c["radarr"]["groups"][0]["formats"]], ["b" * 32])
        self.assertEqual(c["radarr"]["conflicts"], [])                 # a set of one is no conflict
        self.assertEqual(c["radarr"]["sizes"], [])                     # out of range: left out
        self.assertEqual(c["sonarr"]["formats"], {})
        self.assertIsNone(T.trash_catalog(os.path.join(d, "missing")))


class VendorTool(unittest.TestCase):
    def checkout(self):
        d = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, d)
        for app in ("radarr", "sonarr"):
            b = os.path.join(d, "docs", "json", app)
            for sub in ("cf", "cf-groups", "quality-size"):
                os.makedirs(os.path.join(b, sub))

            def w(path, doc):
                with open(os.path.join(b, path), "w") as fh:
                    json.dump(doc, fh)
            w("cf/hdr.json", {"trash_id": "1" * 32, "name": "HDR", "trash_scores": {"default": 500},
                              "trash_regex": "https://regex101.com/x", "includeCustomFormatWhenRenaming": False,
                              "specifications": [T.spec("HDR", "ReleaseTitleSpecification", r"\bHDR\b")]})
            w("cf/hd-bluray-tier-01.json", {"trash_id": "2" * 32, "name": "HD Bluray Tier 01", "specifications": []})
            w("cf-groups/hdr.json", {"name": "[HDR Formats] HDR", "trash_id": "3" * 32, "default": "true",
                                     "trash_description": "about", "custom_formats": [
                                         {"name": "HDR", "trash_id": "1" * 32, "required": True}]})
            w("cf-groups/tiers.json", {"name": "[Release Groups] HQ", "trash_id": "4" * 32, "custom_formats": [
                {"name": "HD Bluray Tier 01", "trash_id": "2" * 32, "required": False}]})
            w("conflicts.json", {"custom_formats": [{"1" * 32: {"name": "HDR"}, "5" * 32: {"name": "SDR"}}]})
            w("quality-size/movie.json", {"trash_id": "6" * 32, "type": "movie", "qualities": [
                {"quality": "WEBDL-1080p", "min": 1, "preferred": 100, "max": 200}]})
        return d

    def test_build_copies_only_the_named_groups(self):
        doc = V.build(self.checkout(), "a" * 40, "2026-12-08")
        r = doc["radarr"]
        self.assertEqual(list(r["formats"]), ["1" * 32])               # the tier format is not copied
        self.assertEqual(r["formats"]["1" * 32]["score"], 500)
        self.assertNotIn("trash_regex", r["formats"]["1" * 32])
        self.assertEqual([g["name"] for g in r["groups"]], ["[HDR Formats] HDR"])
        self.assertEqual(r["conflicts"], [[{"id": "1" * 32, "name": "HDR"}, {"id": "5" * 32, "name": "SDR"}]])
        self.assertEqual(r["sizes"][0]["qualities"][0]["quality"], "WEBDL-1080p")
        self.assertEqual(doc["source"]["commit"], "a" * 40)

    def test_main_refuses_a_dirty_checkout_and_checks(self):
        src = self.checkout()
        out = os.path.join(tempfile.mkdtemp(), "trash-formats.json")
        self.addCleanup(shutil.rmtree, os.path.dirname(out))
        with mock.patch.object(V, "OUT", out):
            with mock.patch.object(V, "_git", side_effect=lambda p, *a: " M docs/json/x" if a[0] == "status" else "x"):
                with self.assertRaises(SystemExit):
                    V.main([src])
            ans = {"status": "", "rev-parse": "b" * 40, "log": "2026-12-08"}
            with mock.patch.object(V, "_git", side_effect=lambda p, *a: ans[a[0]]):
                self.assertEqual(V.main([src, "--check"]), 1)
                self.assertEqual(V.main([src]), 0)
                self.assertEqual(V.main([src, "--check"]), 0)
            with open(out) as fh:
                self.assertEqual(json.load(fh)["source"]["commit"], "b" * 40)


class Conflicts(unittest.TestCase):
    def test_by_id_name_and_keep(self):
        ca = CAT["radarr"]
        sdr, nowebdl = (CAT["radarr"]["formats"][fid("radarr", n)] for n in ("SDR", "SDR (no WEBDL)"))
        self.assertEqual(T.trash_conflicts(ca, [sdr["entry"]]), [])
        self.assertEqual(len(T.trash_conflicts(ca, [sdr["entry"], nowebdl["entry"]])), 1)
        self.assertEqual(len(T.trash_conflicts(ca, [{"name": "SDR"}], keep=["SDR (no WEBDL)"])), 1)
        self.assertEqual(len(T.trash_conflicts(ca, [{"name": "x265 (HD)"}, {"name": "x265 (no HDR/DV)"}])), 1)


class Stage(P3.Base):
    def pending(self):
        with open(os.path.join(self.svc.pending_dir, "instances.json")) as fh:
            return json.load(fh)["instances"]

    def stage(self, **f):
        return self.svc.stage_trash_formats(dict({"app": "radarr", "instance": "radarr"}, **f))

    def test_stage_a_format_then_rescore_it(self):
        what = self.stage(format=fid("radarr", "HDR"), score="0", specifications="ignored")
        self.assertIn("'HDR' (score 0) for radarr", what)
        cfs = self.pending()["radarr"]["custom_formats"]
        self.assertEqual([c["name"] for c in cfs], ["HDR"])
        self.assertEqual(cfs[0]["_trash_id"], fid("radarr", "HDR"))
        self.assertTrue(cfs[0]["_template"].startswith("TRaSH: HDR (commit "))
        self.assertEqual(cfs[0]["specifications"], CAT["radarr"]["formats"][fid("radarr", "HDR")]["entry"]
                         ["specifications"])
        self.stage(format=fid("radarr", "HDR"), score="-50")
        cfs = self.pending()["radarr"]["custom_formats"]
        self.assertEqual([(c["name"], c["score"]) for c in cfs], [("HDR", -50)])
        self.assertEqual(len(self.svc.pending_edits()), 1)
        self.assertIn("radarr: custom format HDR, score -50 (TRaSH: HDR; instances.json)",
                      self.svc.changes_status()["describe"])
        with open(self.svc.config_path) as fh:
            self.assertNotIn("custom_formats", json.load(fh)["instances"]["radarr"])   # live config untouched

    def test_refusals(self):
        hdr = fid("radarr", "HDR")
        bad = [dict(format="0" * 32), dict(format=hdr, instance="radarr-4k"),          # protected
               dict(format=hdr, instance="sonarr"), dict(app="sonarr", format=hdr, instance="sonarr"),
               dict(format=hdr, score="1e3"), dict(format=hdr, score="20000"), dict(format=hdr, score="5;x"),
               dict(format=fid("radarr", "MA")),                                         # unusable regex
               dict(), dict(app="lidarr", format=hdr), dict(group="0" * 32)]
        for f in bad:
            with self.assertRaises(ValueError, msg=f):
                self.stage(**f)
        with self.assertRaises(ValueError):                                              # a Ladder library
            self.svc.stage_trash_formats({"app": "sonarr", "instance": "sonarr-cartoons",
                                          "format": fid("sonarr", "HDR")})
        self.assertEqual(self.svc.pending_files(), {})

    def test_a_score_that_breaks_the_ladder_is_refused(self):
        # one line with the highest score that fits, never every rule it breaks
        with self.assertRaisesRegex(ValueError, r"^score 5,000 is too high for radarr: the highest that fits is \d"):
            self.stage(format=fid("radarr", "HDR"), score="5000")
        self.assertEqual(self.svc.pending_files(), {})

    def test_conflicts_are_refused(self):
        self.stage(format=fid("radarr", "SDR"))
        with self.assertRaisesRegex(ValueError, "conflicting"):
            self.stage(format=fid("radarr", "SDR (no WEBDL)"))
        self.assertEqual([c["name"] for c in self.pending()["radarr"]["custom_formats"]], ["SDR"])
        self.stage(format=fid("radarr", "SDR (no WEBDL)"), instance="radarr-disney")      # another library: fine
        # a format the arr keeps for another tool (keep_formats) counts too
        self.cfg["instances"]["sonarr"]["keep_formats"] = ["SDR"]
        self.svc = self.service({})
        with self.assertRaisesRegex(ValueError, "conflicting"):
            self.svc.stage_trash_formats({"app": "sonarr", "instance": "sonarr",
                                          "format": fid("sonarr", "SDR (no WEBDL)")})

    def test_stage_a_group(self):
        what = self.svc.stage_trash_formats({"app": "sonarr", "instance": "sonarr-4k",
                                             "group": gid("sonarr", "[Streaming Services] UK")})
        self.assertIn("6 formats at score 0", what)
        cfs = self.pending()["sonarr-4k"]["custom_formats"]
        self.assertEqual(len(cfs), 6)
        self.assertTrue(all(c["score"] == 0 for c in cfs))
        # a group's unusable formats are left out and named
        g = gid("radarr", "[Optional] Language Profiles")
        cat = json.loads(json.dumps(CAT))
        for m in next(x for x in cat["radarr"]["groups"] if x["id"] == g)["formats"]:
            m["default"] = True
        with mock.patch.object(T, "trash_catalog", lambda: cat):
            what = self.svc.stage_trash_formats({"app": "radarr", "instance": "radarr", "group": g})
        self.assertIn("left out, can't be staged: German", what)
        self.assertNotIn("German", [c["name"] for c in self.pending()["radarr"]["custom_formats"]])

    def test_stage_a_size_preset(self):
        # TRaSH's Movie minimum refuses compact x265 encodes: never onto a Managed library
        mode = self.svc.cfg["instances"]["radarr"]["mode"]
        if mode in ("tiered", "ladder"):
            with self.assertRaisesRegex(ValueError, "refuses small x265 encodes, so it isn't for a Managed library"):
                self.svc.stage_trash_sizes({"app": "radarr", "preset": "movie", "instance": "radarr"})
            self.svc.cfg["instances"]["radarr"]["mode"] = "addon"
            self.svc.cfg["instances"]["radarr"].pop("ladder", None)
        what = self.svc.stage_trash_sizes({"app": "radarr", "preset": "movie", "instance": "radarr"})
        self.assertIn("14 qualities", what)
        qs = self.pending()["radarr"]["quality_sizes"]
        self.assertEqual(qs, dict(CAT["radarr"]["sizes"][1]["qualities"]))
        self.svc.cfg["instances"]["sonarr"]["mode"] = "addon"            # Series refuses x265 too: not on Managed
        what = self.svc.stage_trash_sizes({"app": "sonarr", "preset": "series", "instance": "sonarr"},
                                          live_names={"WEBDL-1080p", "HDTV-720p"})
        self.assertIn("2 qualities", what)
        self.assertIn("left out", what)
        self.assertEqual(set(self.pending()["sonarr"]["quality_sizes"]), {"WEBDL-1080p", "HDTV-720p"})
        for f in ({"app": "radarr", "preset": "nope", "instance": "radarr"},
                  {"app": "radarr", "preset": "movie", "instance": "radarr-4k"},
                  {"app": "radarr", "preset": "movie", "instance": "sonarr"}):
            with self.assertRaises(ValueError, msg=f):
                self.svc.stage_trash_sizes(f)

    def test_pages(self):
        self.stage(format=fid("radarr", "HDR"), score="0")
        html = self.svc.trash_templates_page({"show": "formats", "app": "radarr", "cat": "HDR"})
        self.assertIn("action='/changes/trash-format'", html)
        self.assertIn("[HDR Formats] SDR", html)
        self.assertNotIn("[Audio]", html)
        self.assertIn("conflicts with SDR (no WEBDL)", html)
        self.assertIn("radarr (0, staged)", html)
        self.assertIn("<option value='radarr-disney'>", html)
        self.assertNotIn("radarr-4k", html)                                    # protected: never offered
        self.assertIn(CAT["source"]["commit"][:12], html)
        self.assertIn("name=back value='/templates?show=formats&amp;app=radarr&amp;cat=HDR'", html)
        allp = self.svc.trash_templates_page({"show": "formats", "app": "radarr"})
        # a regex only .NET compiles is never shown as a raw error; those formats are named in one quiet fold
        self.assertNotIn("look-behind requires", allp)
        self.assertNotIn("doesn&#x27;t compile", allp.replace("'", "&#x27;"))
        fold = allp.split("id='tf-dotnet'", 1)[1]
        self.assertIn("5 formats can&#x27;t be checked safely here, so they aren&#x27;t offered", fold)       # MA, German, German DL, 2.0, 7.1
        self.assertIn("<details><summary>", fold[:40])                        # folded shut
        for name in ("<li>MA</li>", "<li>2.0 Stereo</li>", "<li>7.1 Surround</li>", "<li>German</li>"):
            self.assertIn(name, fold)
        self.assertNotIn("value='" + fid("radarr", "MA") + "'", allp)         # never offered
        hdr = self.svc.trash_templates_page({"show": "formats", "app": "radarr", "cat": "HDR"})
        self.assertNotIn("tf-dotnet", hdr)                                    # none in this category
        self.assertIn("Stage the group", allp)
        sizes = self.svc.trash_templates_page({"show": "sizes"})
        self.assertIn("action='/changes/trash-sizes'", sizes)
        self.assertIn("Sonarr · Series", sizes)
        self.assertIn("WEBDL-1080p", sizes)
        self.assertIn("href='/templates?show=formats'", S.render_templates(None, {}))
        self.assertIn("no copy of TRaSH", S.render_trash_formats(None, {}, {}))

    def test_wiring(self):
        for p in ("/changes/trash-format", "/changes/trash-sizes"):
            self.assertIn(p, S.CHANGE_POSTS)
        for ok in ("/templates?show=formats", "/templates?show=formats&app=sonarr&cat=Audio", "/templates?show=sizes"):
            self.assertTrue(S.TEMPLATES_BACK_RX.match(ok), ok)
        for bad in ("/templates?show=formats\n", "https://x/", "/templates?show=formats&cat=<b>", "/fix"):
            self.assertFalse(S.TEMPLATES_BACK_RX.match(bad), bad)


class Http(P3.Http):
    def test_post(self):
        self.start()
        ck = self.set_password()
        code, _, h = self.req("POST", "/changes/trash-format", self.html(ck),
                              {"app": "radarr", "instance": "radarr", "format": fid("radarr", "HDR"), "score": "0",
                               "back": "/templates?show=formats&app=radarr&cat=HDR"})
        self.assertEqual(code, 303)
        self.assertTrue(h["Location"].startswith("/templates?show=formats&app=radarr&cat=HDR&msg="), h["Location"])
        self.assertIn("instances.json", self.svc.pending_files())
        code, _, h = self.req("POST", "/changes/trash-format", self.html(ck),
                              {"app": "radarr", "instance": "radarr", "format": fid("radarr", "SDR"), "score": "0",
                               "back": "https://evil/"})
        self.assertTrue(h["Location"].startswith("/templates?show=formats&msg="), h["Location"])
        code, _, h = self.req("POST", "/changes/trash-format", self.html(ck),
                              {"app": "radarr", "instance": "radarr", "format": fid("radarr", "SDR (no WEBDL)")})
        self.assertTrue(h["Location"].startswith("/templates?show=formats&error="), h["Location"])
        code, _, h = self.req("POST", "/changes/trash-sizes", self.html(ck),
                              {"app": "radarr", "instance": "radarr", "preset": "movie",
                               "back": "/templates?show=sizes"})
        self.assertTrue(h["Location"].startswith("/templates?show=sizes&error="), h["Location"])   # Managed: refused
        code, _, h = self.req("POST", "/changes/trash-sizes", self.html(ck),
                              {"app": "radarr", "instance": "radarr", "preset": "anime",
                               "back": "/templates?show=sizes"})
        self.assertTrue(h["Location"].startswith("/templates?show=sizes&msg="), h["Location"])
        self.assertEqual(self.req("POST", "/changes/trash-format", {"Accept": "text/html"},
                                  {"app": "radarr", "instance": "radarr", "format": fid("radarr", "HDR")})[0], 403)
        for u in ("/templates?show=formats", "/templates?show=sizes", "/templates?show=formats&app=sonarr&cat=Audio"):
            self.assertEqual(self.req("GET", u, ck)[0], 200, u)


class Suggestions(unittest.TestCase):
    D = {"x265_tiers": {"prof": {"names": ["Prof"]}}, "x264_groups": {"t1": ["Placed"]}, "lq_groups": ["Bad"],
         "lq_soft": []}

    def test_suggest_rank(self):
        s = T.suggest_rank(["TRaSH: tiered (radarr/web-tier-02, radarr/hd-bluray-tier-03)",
                            "Dictionarry: 1080p Quality Tier 2"])
        self.assertEqual((s["tier"], s["source"], s["second"]), ("t2", "TRaSH", "Dictionarry agrees"))
        self.assertEqual(s["label"], "x264 Tier 2 (TRaSH)")
        s = T.suggest_rank(["TRaSH: LQ (radarr/lq)", "Dictionarry: 1080p Quality Tier 1"])
        self.assertEqual((s["tier"], s["second"]), ("lq", "Dictionarry says x264 Tier 1"))
        s = T.suggest_rank(["Dictionarry: Banned Groups"])
        self.assertEqual((s["tier"], s["source"], s["second"]), ("lq", "Dictionarry", None))
        self.assertIsNone(T.suggest_rank(["Dictionarry: 1080p Efficient Tier 1", "TRaSH: tiered (x)"]))
        self.assertIsNone(T.suggest_rank([]))

    def test_unplaced(self):
        groups = {"groups": [{"group": "GrabA", "grabs": 4, "known": ["Dictionarry: 1080p Quality Tier 3"]},
                             {"group": "Placed", "grabs": 9, "known": ["TRaSH: LQ (radarr/lq)"]},
                             {"group": "NoIdea", "grabs": 2, "known": []}]}
        trash = {"rows": [{"group": "TrA", "kind": "unknown_tier", "trash": ["sonarr/web-tier-01"]},
                          {"group": "TrAck", "kind": "unknown_tier", "trash": ["sonarr/web-tier-01"], "ack": True},
                          {"group": "TrL", "kind": "new_lq", "trash": ["radarr/lq"]},
                          {"group": "Prof", "kind": "conflict", "trash": ["radarr/lq"]},
                          {"group": "<b>", "kind": "new_lq", "trash": ["radarr/lq"]}]}
        known = {"groups": {"tra": [{"source": "Dictionarry", "list": "1080p Quality Tier 2"}],
                            "dz": [{"source": "Dictionarry", "list": "2160p Quality Tier 1"}],
                            "bad": [{"source": "Dictionarry", "list": "Banned"}],
                            "eff": [{"source": "Dictionarry", "list": "1080p Efficient Tier 1"}]}}
        rows = T.unplaced_suggestions(self.D, groups, trash, known)
        self.assertEqual([(r["group"], r["tier"], r["source"]) for r in rows],
                         [("GrabA", "t3", "Dictionarry"), ("TrA", "t1", "TRaSH"), ("TrL", "lq", "TRaSH"),
                          ("dz", "t1", "Dictionarry")])
        self.assertEqual(rows[0]["grabs"], 4)
        self.assertEqual(rows[1]["second"], "Dictionarry says x264 Tier 2")
        self.assertEqual(T.unplaced_suggestions(self.D, None, None, None), [])
        self.assertEqual(len(T.unplaced_suggestions(self.D, None, trash, known, most=1)), 1)

    def test_to_fix_row_and_stage(self):
        d = {"group": "Kxz", "grabs": 3, "instances": ["radarr"], "known": ["TRaSH: tiered (radarr/web-tier-02)"],
             "suggest": "t2", "suggest_from": "TRaSH", "suggest_second": "Dictionarry agrees"}
        self.assertIn("suggested: x264 Tier 2 (TRaSH); Dictionarry agrees", S.new_group_detail(d))
        st = S.new_group_stage("Kxz", d)
        self.assertEqual((st["fields"], st["label"]), ({"group": "Kxz", "tier": "t2"}, "Stage as x264 Tier 2"))

    def test_ranks_section(self):
        rows = [{"group": "Grp%d" % i, "tier": "t1", "source": "TRaSH", "second": None, "grabs": i, "staged": None}
                for i in range(30)]
        rows[0]["staged"] = "lq"                  # never grabbed: in the fold, still saying it is staged
        rows[1]["staged"] = "lq"
        html = S.suggested_ranks_html(rows)
        self.assertIn("Suggested ranks", html)
        self.assertIn("<td>x264 Tier 1 (TRaSH)</td>", html)
        self.assertIn("staged: LQ, blocked", html)
        # 1.1.2: Ranks only reads (each a link to the Ladder, filled in); the Ladder's own list has the Stage buttons
        self.assertEqual(html.count("action='/changes/move'"), 0)
        self.assertEqual(html.count("#lmove'"), S.SUGGEST_SHOWN - 1)
        self.assertEqual(S.suggested_ranks_html(rows, ladder="radarr").count("action='/changes/move'"),
                         S.SUGGEST_SHOWN - 1)
        self.assertIn("Show all 29", html)
        self.assertNotIn("Show all", S.suggested_ranks_html(rows, True))
        self.assertEqual(S.suggested_ranks_html([]), "")


class SuggestionsService(P3.Base):
    def test_groups_report_and_tiers_page(self):
        with open(os.path.join(self.sd, "groups-report.json"), "w") as fh:
            json.dump({"groups": [{"group": "MadeUpGrp", "grabs": 3, "known": ["TRaSH: tiered (radarr/web-tier-03)"],
                                   "suggest": "t3", "suggest_from": "TRaSH"}], "new": ["MadeUpGrp"]}, fh)
        rows = self.svc.rank_suggestions()
        self.assertEqual([(r["group"], r["tier"]) for r in rows], [("MadeUpGrp", "t3")])
        self.svc.stage({"kind": "move", "group": "MadeUpGrp", "tier": "t2"})
        self.assertEqual(self.svc.rank_suggestions()[0]["staged"], "t2")


class SuggestionsHttp(P3.Http):
    def test_tiers_page_shows_them(self):
        self.start()
        ck = self.set_password()
        with open(os.path.join(self.svc.state_dir, "known-groups.json"), "w") as fh:
            json.dump({"groups": {"madeupgrp": [{"source": "Dictionarry", "list": "1080p Quality Tier 1"}]}}, fh)
        # live review (ranks-19): Ranks says how many there are in one line and links the Ladder, the one place
        # the suggestions are listed and staged
        code, body, _ = self.req("GET", "/tiers", ck)
        self.assertEqual(code, 200)
        self.assertIn("<b>Suggested ranks</b>: 1 release group your ranks don&#x27;t place", body.decode())
        self.assertIn("#suggested-ranks'>See and stage them on the Ladder →</a>", body.decode())
        code, body, _ = self.req("GET", "/ladder?tab=groups", ck)
        self.assertEqual(code, 200)
        self.assertIn(">x264 Tier 1 (Dictionarry)<", body.decode())
        self.assertNotIn("suggested: x264", body.decode())


if __name__ == "__main__":
    unittest.main()
