"""1.1.1: the config review (doctor --config-review, To fix → Suggestions → Your config against this version). Each
check is one function in arrtool.CONFIG_REVIEW_CHECKS: a test per check, the live facts it reads (never a field, an
address or a key), doctor's and verify's lines and file, and the page's rows. Offline; made-up names.
Run: python3 -m unittest tests.test_config_review -v"""
import copy, json, os, shutil, sys, tempfile, unittest
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.dirname(HERE))
import _testenv  # noqa: E402,F401  each test starts clean (tests/_testenv.py)
import arrtool as T  # noqa: E402
import service as S  # noqa: E402
import test_adversarial as RV  # noqa: E402

LOSSLESS = "1080p" + T.SEP + "Lossless"
KEEP = "1080p" + T.SEP + "Keep"


def base_cfg(**over):
    """a small config that says nothing: a notify target, a ceiling on the search, every option chosen"""
    c = {"schema": 1, "notify": {"targets": [{"type": "ntfy", "url_env": "NTFY_URL"}]},
         "decisions": {"require_x264_text": {"enabled": True}},
         "sweep": {"max_searches_per_day": 200, "skip_file_only": False, "repair_quality": False,
                   "lanes": {"language": 0, "hdr": 0, "badfile": 0}},
         "instances": {"radarr": {"app": "radarr", "mode": "tiered", "score_profiles": ["1080p"],
                                  "features": {"variants": ["Keep", "Efficient", "Lossless"]}}}}
    c.update(over)
    return c


def ids(found):
    return [f["id"] for f in found]


class Checks(unittest.TestCase):
    def test_a_config_that_fits_says_nothing(self):
        self.assertEqual(T.config_review(base_cfg()), [])

    def test_two_libraries_with_one_address(self):
        """1.3.0 (S5-6)"""
        def found(url, mode, live=None):
            c = base_cfg()
            c["instances"]["radarr"]["url"] = "http://arr.example:7878/"
            c["instances"]["radarr-b"] = dict(copy.deepcopy(c["instances"]["radarr"]), url=url, mode=mode)
            return [f for f in T.config_review(c, live=live) if f["id"].startswith("one-address")]
        same = found("http://ARR.example:7878", "tiered")
        self.assertEqual([(f["severity"], f["id"]) for f in same], [("problem", "one-address:radarr,radarr-b")])
        self.assertIn("radarr and radarr-b have one address", same[0]["what"])
        self.assertIn("the first Apply can stop halfway", same[0]["why"])
        self.assertNotIn("arr.example", json.dumps(same))
        self.assertIn("also where that one is Read only", found("http://arr.example:7878", "protect")[0]["why"])
        for other in ("http://arr.example:7879", "http://arr.example:7878/b", ""):
            self.assertEqual(found(other, "tiered"), [], other)
        # found by what the check reached (no address in the config), said once; a name no longer in the config is left out
        self.assertEqual(len(found("", "tiered", {"same": [["radarr", "radarr-b"]]})), 1)
        self.assertEqual(len(found("http://arr.example:7878", "tiered", {"same": [["radarr", "radarr-b"]]})), 1)
        self.assertEqual(found("", "tiered", {"same": [["radarr", "gone"], 3]}), [])

    def test_the_live_facts_hold_names_never_an_address(self):
        m = mock.Mock(c={}, connect_urls={"a": "http://arr.example:7878", "b": "http://arr.example:7878/", "c": "http://arr.example:1"})
        m.protected.return_value = True
        cli = mock.Mock()
        cli.get.return_value = []
        facts = T.review_live_facts(m, {n: (cli, "radarr", "6") for n in "abc"})
        self.assertEqual(facts["same"], [["a", "b"]])
        self.assertNotIn("arr.example", json.dumps(facts))

    def test_no_efficient_tip_for_a_smallest_files_library(self):
        """1.2.5: such a library's own order is already smaller than Efficient's"""
        with open(os.path.join(os.path.dirname(HERE), "config", "examples", "smallest-files.json")) as fh:
            order = json.load(fh)["instances"]["radarr"]
        with open(os.path.join(os.path.dirname(HERE), "data", "tiers.json")) as fh:
            self.assertEqual(json.load(fh)["scores"]["qxr"], T.REVIEW_QXR_SCORE)
        order = {k: order[k] for k in ("score_overrides", "large264", "thresholds")}
        for vs in (["Keep"], []):
            c = base_cfg()
            c["instances"]["radarr"].update(copy.deepcopy(order), features={"variants": vs})
            f = [x for x in T.config_review(c) if x["id"] == "new:variants"]
            self.assertEqual(len(f), 0 if vs else 1)
            self.assertNotIn("Efficient", " ".join(x["what"] + x["why"] for x in f))
        c["instances"]["radarr"]["score_overrides"].pop("qxr")            # QxR put back on the Ladder: still that order
        self.assertNotIn("Efficient", next(x["why"] for x in T.config_review(c) if x["id"] == "new:variants"))
        c["instances"]["other"] = dict(base_cfg()["instances"]["radarr"], features={"variants": []})
        f = next(x for x in T.config_review(c) if x["id"] == "new:variants")
        self.assertIn("Only Keep makes sense in radarr (Smallest files).", f["why"])

    def test_variant_named_but_not_listed(self):
        c = base_cfg()
        c["instances"]["radarr"].update(score_profiles=["1080p", LOSSLESS], features={"variants": ["Keep", "Efficient"]})
        f = T.config_review(c)
        self.assertEqual(ids(f), ["variant-unlisted:radarr:Lossless"])
        self.assertEqual(f[0]["severity"], "look")
        self.assertIn("never moves a title into or out of it", f[0]["why"])
        self.assertEqual(f[0]["key"], "instances.radarr.features.variants")
        self.assertIsNone(f[0]["link"])          # 1.1.3 (FIX-6): Settings has no tick box for Lossless
        # a live copy of a named profile that holds titles says the same, once
        c["instances"]["radarr"]["score_profiles"] = ["1080p"]
        live = {"instances": {"radarr": {"profiles": [{"name": "1080p", "titles": 9, "scored": True},
                                                      {"name": LOSSLESS, "titles": 4, "scored": True}]}}}
        def unlisted():
            return [x for x in ids(T.config_review(c, live=live)) if x.startswith("variant-unlisted")]
        self.assertEqual(unlisted(), ["variant-unlisted:radarr:Lossless"])
        live["instances"]["radarr"]["profiles"][1]["titles"] = 0       # an empty copy: nothing to say
        self.assertEqual(unlisted(), [])

    def test_overlay_list_for_a_variant_not_listed_is_a_problem(self):
        c = base_cfg()
        c["instances"]["radarr"]["features"] = {"variants": ["Lossless"]}
        o = {"instances": {"radarr": {"variants": {"Keep": [{"title": "A"}, {"title": "B"}], "Efficient": []}}}}
        f = T.config_review(c, o)
        self.assertEqual(f[0]["id"], "overlay-variant-unlisted:radarr:Keep")
        self.assertEqual(f[0]["severity"], "problem")
        self.assertIn("2 titles under Keep", f[0]["what"])
        self.assertNotIn("overlay-variant-unlisted:radarr:Efficient", ids(f))        # an empty list says nothing

    def test_listed_variant_with_no_copy_yet(self):
        live = {"instances": {"radarr": {"profiles": [{"name": "1080p", "titles": 9, "scored": True},
                                                      {"name": KEEP, "titles": 1, "scored": True}]}}}
        f = T.config_review(base_cfg(), live=live)
        self.assertEqual(ids(f), ["variant-no-copy:radarr"])
        self.assertEqual(f[0]["severity"], "look")
        self.assertIn("no Efficient or Lossless copy of '1080p'", f[0]["what"])
        self.assertIn("first time a title moves", f[0]["why"])
        self.assertEqual(T.config_review(base_cfg()), [])          # no live facts: not said

    def test_example_blocks_left_over(self):
        c = base_cfg(_sab_example={"url": "http://x"}, _plex_example={}, plex={"url": "http://p:32400"},
                     _about="notes stay", _why_example_note="a note")
        c["instances"]["radarr"]["_quality_profiles_example"] = {}
        c["instances"]["radarr"]["_score_profiles_why"] = "a why note stays"
        f = T.config_review(c)
        self.assertEqual(ids(f), ["example-blocks"])
        self.assertEqual(f[0]["items"], ["_sab_example", "_plex_example", "instances.radarr._quality_profiles_example"])
        self.assertIn("The real block plex is set, so its template is left over.", f[0]["why"])
        self.assertNotIn("set for _plex_example", f[0]["why"])     # names the real block, not the template key
        self.assertNotIn("_about", json.dumps(f))
        self.assertNotIn("_score_profiles_why", json.dumps(f))
        self.assertNotIn("http://", json.dumps(f))           # never a value

    def test_template_blocks_setup_wrote(self):
        """1.2.3 (FIRST-4): Setup's own template blocks are no row; a hand-made config's, or a changed one, still are"""
        with open(os.path.join(os.path.dirname(HERE), "config", "instances.example.json"), encoding="utf-8") as fh:
            c = json.load(fh)
        with tempfile.TemporaryDirectory() as d:
            def rows():
                f = [x for x in T.config_review(c, example=T.setup_example(c, d)) if x["id"] == "example-blocks"]
                return f[0]["items"] if f else []
            hand = rows()
            self.assertIn("_sab_example", hand)
            self.assertTrue([k for k in hand if k.startswith("instances.")])
            c["_seeded_by"] = "the first start"
            self.assertEqual(rows(), [])
            del c["_seeded_by"]                          # the wizard's Save takes the mark away
            with open(os.path.join(d, "wizard-draft.json"), "w") as fh:
                json.dump({"done_at": None}, fh)
            self.assertEqual(rows(), hand)
            with open(os.path.join(d, "wizard-draft.json"), "w") as fh:
                json.dump({"done_at": "2026-01-01T00:00:00"}, fh)
            self.assertEqual(rows(), [])
            c["_sab_example"] = {"url": "http://mine"}
            self.assertEqual(rows(), ["_sab_example"])

    def test_old_and_unknown_keys(self):
        c = base_cfg()
        c["decisions"]["survivor_pack_fix"] = True
        c["instances"]["radarr"]["typo_key"] = 1
        c["instances"]["radarr"]["features"]["gone_feature"] = True
        c["service"] = {"port": 8484, "old_service_key": 1}
        f = {x["id"]: x for x in T.config_review(c, extra_known={"service": S.SERVICE_KEYS})}
        self.assertEqual(sorted(f), ["old-key:decisions.survivor_pack_fix", "old-key:instances.radarr.features.gone_feature",
                                     "old-key:instances.radarr.typo_key", "old-key:service.old_service_key"])
        self.assertIn("drop_release_type_specs", f["old-key:decisions.survivor_pack_fix"]["why"])
        self.assertEqual(f["old-key:instances.radarr.typo_key"]["library"], "radarr")

    def test_integration_found_but_not_configured(self):
        live = {"found": {"sab": ["Radarr's download clients"], "jellyfin|emby": ["Sonarr's connections"],
                          "prowlarr": ["Radarr's indexers (synced from Prowlarr)"], "plex": ["a folder"],
                          "nothing-we-know": ["x"]}}
        c = base_cfg(_sab_example={}, plex={"url": "http://p:32400", "token_env": "PLEX_TOKEN"},
                     prowlarr={"url": "", "api_key_env": "P"})
        f = {x["id"]: x for x in T.config_review(c, live=live)}
        self.assertIn("integration:sab", f)
        self.assertIn("usenet-audit", f["integration:sab"]["why"])
        self.assertIn("_sab_example", f["integration:sab"]["why"])
        self.assertIn("Jellyfin or Emby", f["integration:jellyfin|emby"]["what"])
        self.assertIn("integration:prowlarr", f)                    # a block with no url isn't connected
        self.assertNotIn("integration:plex", f)                     # configured
        self.assertNotIn("integration:nothing-we-know", f)
        self.assertEqual(f["integration:sab"]["link"], "/settings?tab=integrations")
        c["sab"] = [{"url": "http://s:8080", "api_key_env": "SAB_API_KEY"}]
        c["jellyfin"] = {"url": "http://j:8096", "api_key_env": "JF"}
        self.assertNotIn("integration:sab", ids(T.config_review(c, live=live)))
        self.assertNotIn("integration:jellyfin|emby", ids(T.config_review(c, live=live)))

    def test_prowlarr_found_by_a_discovery_connection_is_connected(self):
        """live check 2026-12-20: a local connection reads Prowlarr from its appdata folder (no prowlarr.url), and
        the review said it wasn't connected while Apps read it"""
        live = {"found": {"prowlarr": ["Radarr's indexers (synced from Prowlarr)", "a folder in the appdata share"]}}
        c = base_cfg(prowlarr={"api_key_env": "P"}, connection={"method": "local"})
        self.assertNotIn("integration:prowlarr", ids(T.config_review(c, live=live)))
        c["connection"] = {"method": "static"}
        self.assertIn("integration:prowlarr", ids(T.config_review(c, live=live)))
        c["connection"] = {"method": "local"}
        live["found"]["prowlarr"] = ["Radarr's indexers (synced from Prowlarr)"]     # no folder: discovery can't
        self.assertIn("integration:prowlarr", ids(T.config_review(c, live=live)))

    def test_notifications_nowhere(self):
        c = base_cfg(notify={"ntfy_url": None, "targets": []})
        self.assertEqual(ids(T.config_review(c)), ["notify-nowhere"])
        del c["notify"]
        self.assertEqual(ids(T.config_review(c)), ["notify-nowhere"])
        secret = "https://ntfy.example/topic-sekrit?auth=abc"
        c["notify"] = {"ntfy_url": secret}
        found = T.config_review(c)
        self.assertEqual(found, [])
        self.assertNotIn("sekrit", json.dumps(found))

    def test_search_pace_without_a_ceiling(self):
        c = base_cfg()
        c["sweep"].update(max_searches_per_day=0, batch=10, pause=600)
        c["sweep"]["lanes"]["x264"] = None
        f = T.config_review(c)
        self.assertEqual(ids(f), ["search-pace"])
        self.assertIn("1,440 searches a day", f[0]["why"])
        self.assertIn("once it is on", f[0]["why"])
        self.assertIn("may rate-limit", f[0]["why"])
        c["sweep"]["quiet_hours"] = "00:00-12:00"
        self.assertIn("720 searches a day", T.config_review(c)[0]["why"])
        c["sweep"]["max_searches_per_hour"] = 20                    # an hourly cap is a ceiling
        self.assertEqual(T.config_review(c), [])
        c["sweep"]["max_searches_per_hour"] = 0
        c["sweep"]["lanes"]["x264"] = 50                            # every lane capped
        self.assertEqual(T.config_review(c), [])
        self.assertEqual(T.review_day_ceiling({}), 480)

    def test_new_options_only_while_unset(self):
        c = base_cfg(decisions={})
        c["sweep"] = {"max_searches_per_day": 100}
        c["instances"]["radarr"]["features"]["variants"] = ["Lossless"]
        f = {x["id"]: x for x in T.config_review(c)}
        self.assertEqual(sorted(f), ["new:decisions.require_x264_text", "new:sweep.lanes.fix", "new:sweep.repair_quality",
                                     "new:sweep.skip_file_only", "new:variants"])
        self.assertTrue(all(x["severity"] == "new" for x in f.values()))
        self.assertEqual(f["new:variants"]["what"], "Per-title Keep and Efficient copies in radarr")
        self.assertEqual(f["new:variants"]["link"], "/settings?tab=libraries#lib-radarr")
        c2 = copy.deepcopy(c)
        c2["instances"]["sonarr"] = {"app": "sonarr", "mode": "tiered"}
        many = next(x for x in T.config_review(c2) if x["id"] == "new:variants")
        self.assertEqual((many["items"], many["items_noun"]), (["radarr", "sonarr"], "library"))
        self.assertIsNone(many["library"])
        # a choice either way is never offered again
        c["sweep"].update(skip_file_only=False, repair_quality=True, lanes={"language": 0, "hdr": 3, "badfile": 0})
        c["decisions"]["require_x264_text"] = {"enabled": False}
        self.assertEqual(ids(T.config_review(c)), ["new:variants"])

    def test_a_guard_off_is_a_problem(self):
        c = base_cfg()
        c["sweep"].update(respect_handpicked=False, respect_blocked=True, health_guard=False)
        f = T.config_review(c)
        self.assertEqual(ids(f), ["guard-off:respect_handpicked", "guard-off:health_guard"])
        self.assertTrue(all(x["severity"] == "problem" for x in f))
        self.assertIn("picked by hand", f[0]["why"])

    def test_profile_with_many_titles_not_scored(self):
        live = {"instances": {"radarr": {"profiles": [
            {"name": "1080p", "titles": 100, "scored": True}, {"name": "HD-720p", "titles": 40, "scored": False},
            {"name": "Any", "titles": 3, "scored": False}, {"name": "Old", "titles": 50, "scored": True},
            {"name": KEEP, "titles": 20, "scored": False}]}}}
        f = T.config_review(base_cfg(), live=live)
        self.assertEqual([x["id"] for x in f if x["id"].startswith("profile")], ["profile-uncovered:radarr:HD-720p"])
        self.assertIn("40 titles use the profile 'HD-720p'", f[-1]["what"] if f[-1]["id"].startswith("profile")
                      else next(x["what"] for x in f if x["id"].startswith("profile")))
        c = base_cfg()
        c["instances"]["radarr"]["delete_profiles"] = ["HD-720p"]
        self.assertFalse([x for x in T.config_review(c, live=live) if x["id"].startswith("profile")])

    def test_protected_library_with_variants(self):
        c = base_cfg()
        c["instances"]["radarr-4k"] = {"app": "radarr", "mode": "protect", "features": {"variants": ["Keep"]}}
        f = T.config_review(c)
        self.assertEqual(ids(f), ["protect-variants:radarr-4k"])
        self.assertIn("does nothing", f[0]["why"])

    def test_problems_first_and_a_bad_section_is_skipped(self):
        c = base_cfg(notify="not an object")
        c["sweep"]["respect_blocked"] = False
        c["instances"]["radarr"]["features"]["variants"] = ["Lossless"]
        f = T.config_review(c)
        self.assertEqual(f[0]["severity"], "problem")
        self.assertEqual([x["severity"] for x in f], sorted((x["severity"] for x in f),
                                                             key=T.REVIEW_SEVERITIES.index))
        self.assertEqual(T.config_review("garbage"), [])          # never an error

    def test_every_check_is_in_the_table(self):
        self.assertEqual(list(T.CONFIG_REVIEW_CHECKS), ["one-address", "variants", "examples", "old-keys", "integrations", "notify",
                                                        "pacing", "new-options", "guards-off", "profiles",
                                                        "protect-variants"])
        with open(os.path.join(os.path.dirname(HERE), "docs", "diagnostics.md"), encoding="utf-8") as fh:
            doc = fh.read()
        for f in ("one-address", "variant-unlisted", "overlay-variant-unlisted", "example-blocks", "old-key", "integration",
                  "notify-nowhere", "search-pace", "guard-off", "profile-uncovered", "protect-variants"):
            self.assertTrue(f"`{f}" in doc, f)


class Fake:
    """an arr that answers the review's reads; its download clients carry fields a read must never keep"""

    def __init__(self):
        self.gets = []

    def get(self, path):
        self.gets.append(path)
        if path == "/qualityprofile":
            return [{"id": 1, "name": "1080p", "formatItems": [{"score": 10}]}, {"id": 2, "name": "SD", "formatItems": []}]
        if path == "/movie":
            return [{"id": i, "qualityProfileId": 2 if i < 12 else 1} for i in range(20)]
        if path == "/downloadclient":
            return [{"implementation": "Sabnzbd", "fields": [{"name": "apiKey", "value": "SEKRITKEY"},
                                                             {"name": "host", "value": "10.9.9.9"}]}]
        if path == "/notification":
            return [{"implementation": "MediaBrowser", "fields": [{"name": "apiKey", "value": "SEKRITKEY"}]}]
        if path == "/indexer":
            return [{"name": "Some Tracker (Prowlarr)", "fields": [{"name": "apiKey", "value": "SEKRITKEY"}]}]
        raise RuntimeError("not here")


class LiveFacts(unittest.TestCase):
    def test_reads_names_only(self):
        m = type("M", (), {"c": {"connection": {"method": "static"}}, "protected": lambda self, n: n == "ro"})()
        cli = Fake()
        facts = T.review_live_facts(m, {"radarr": (cli, "radarr", "6.4"), "ro": (Fake(), "radarr", "6.4")})
        self.assertEqual(facts["instances"]["radarr"]["profiles"],
                         [{"name": "1080p", "titles": 8, "scored": True}, {"name": "SD", "titles": 12, "scored": False}])
        self.assertNotIn("ro", facts["instances"])                  # Read only: no profiles read
        self.assertEqual(sorted(facts["found"]), ["jellyfin|emby", "prowlarr", "sab"])
        blob = json.dumps(facts)
        self.assertNotIn("SEKRIT", blob)
        self.assertNotIn("10.9.9.9", blob)

    def test_appdata_folders_by_name(self):
        tmp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, tmp, True)
        for d in ("binhex-sabnzbd", "prowlarr", "radarr"):
            os.makedirs(os.path.join(tmp, d))
        m = type("M", (), {"c": {"connection": {"method": "local", "appdata": tmp}}, "protected": lambda s, n: False})()
        facts = T.review_live_facts(m, {})
        self.assertEqual(sorted(facts["found"]), ["prowlarr", "sab"])


class Commands(RV.Base):
    def test_doctor_says_the_counts_and_writes_the_file(self):
        rc, out = self.run_cmd(T.cmd_doctor)
        self.assertIn("  review  your config against", out)
        self.assertIn("doctor --config-review lists them", out)
        p = os.path.join(self.model.state_dir, T.CONFIG_REVIEW_FILE)
        with open(p) as fh:
            d = json.load(fh)
        self.assertEqual(d["version"], T.VERSION)
        self.assertIn("radarr", d["live"]["instances"])
        self.assertEqual({x["id"] for x in d["findings"]},
                         {x["id"] for x in T.config_review(self.model.c, self.model.o, d["live"])})
        # the full list: why and where for each
        rc2, out2 = self.run_cmd(T.cmd_doctor, config_review=True)
        self.assertEqual(rc, rc2)
        self.assertIn("change it:", out2)
        self.assertNotIn("doctor --config-review lists them", out2)

    def test_doctor_verdict_is_its_own(self):
        with mock.patch.object(T, "config_review", side_effect=RuntimeError("boom")):
            rc, out = self.run_cmd(T.cmd_doctor)
        self.assertIn("review  not worked out", out)
        rc0, _ = self.run_cmd(T.cmd_doctor)
        self.assertEqual(rc, rc0)

    def test_verify_writes_it_and_says_nothing(self):
        before = copy.deepcopy(self.radarr.profiles)
        rc, out = self.run_cmd(T.cmd_verify)
        self.assertNotIn("review", out)
        self.assertTrue(os.path.exists(os.path.join(self.model.state_dir, T.CONFIG_REVIEW_FILE)))
        self.assertEqual(self.radarr.profiles, before)          # only reads
        self.assertEqual(self.radarr.writes, [])
        os.remove(os.path.join(self.model.state_dir, T.CONFIG_REVIEW_FILE))
        self.run_cmd(T.cmd_verify, only=["radarr"])             # a partial verify leaves it
        self.assertFalse(os.path.exists(os.path.join(self.model.state_dir, T.CONFIG_REVIEW_FILE)))


class Page(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.addCleanup(lambda: setattr(S, "PAGE_AUTH_FN", lambda: None))

    def rows(self, cfg, live=None, overlay=None):
        svc = S.Service.__new__(S.Service)
        svc.state_dir = self.tmp
        svc.cfg = cfg
        svc.overlay_path = os.path.join(self.tmp, "overlay.json")
        if overlay is not None:
            with open(svc.overlay_path, "w") as fh:
                json.dump(overlay, fh)
        with open(os.path.join(self.tmp, T.CONFIG_REVIEW_FILE), "w") as fh:
            json.dump({"at": "x", "live": live, "findings": []}, fh)
        rows = []

        def add(area, lib, ident, what, detail="", fix="", **kw):
            rows.append(dict(kw, id=f"{area}:{lib or '-'}:{ident}", area=area, library=lib, what=what, detail=detail,
                             fix=fix))
            return rows[-1]
        svc.config_review_rows(add)
        return rows

    def test_rows_from_the_config_as_it_is_now(self):
        c = base_cfg(_sab_example={})
        c["sweep"]["respect_blocked"] = False
        live = {"found": {"sab": ["Radarr's download clients"]}}
        rows = self.rows(c, live)
        by = {r["id"]: r for r in rows}
        self.assertEqual(list(by), ["config:-:guard-off:respect_blocked", "config:-:example-blocks",
                                    "config:-:integration:sab"])
        g = by["config:-:guard-off:respect_blocked"]
        self.assertEqual(g["kind"], "problem")
        self.assertEqual(g["link"], T.REVIEW_SCHEDULE_PACE)
        self.assertEqual(g["go"], "Settings")
        self.assertIn("(sweep.respect_blocked)", g["fix"])
        self.assertEqual(by["config:-:example-blocks"]["files"], ["_sab_example"])
        self.assertEqual(by["config:-:example-blocks"]["files_noun"], "key")
        for r in rows:
            self.assertLess(len(r["detail"]), 220, r["detail"])            # no wall of text
            for w in r.get("why") or []:
                self.assertLess(len(w), 220, w)
        # fixed in the config: gone at once, no job needed
        c["sweep"]["respect_blocked"] = True
        self.assertNotIn("config:-:guard-off:respect_blocked", [r["id"] for r in self.rows(c, live)])
        self.assertEqual(S.FIX_TAB_OF["config"], "suggestions")
        self.assertIn("config", S.FIX_ALERTED)                         # never a "new to fix" alert
        self.assertEqual(S.fix_check_job("config"), "verify")

    def test_page_shows_the_section_escaped_with_its_pill_and_hide(self):
        c = base_cfg()
        c["instances"]["<b>x</b>"] = {"app": "radarr", "mode": "protect", "features": {"variants": ["Keep"]}}
        c["sweep"]["respect_handpicked"] = False
        rows = [dict(r, ignored=False) for r in self.rows(c)]
        S.PAGE_AUTH_FN = lambda: True
        html = S.render_fix(rows, tab="all")
        self.assertIn(S.CONFIG_REVIEW_NAME, html)
        self.assertIn("<span class='pill p-warn'>problem</span>", html)
        self.assertIn("<span class='pill p-note'>worth a look</span>", html)
        self.assertNotIn("<b>x</b>", html)
        self.assertIn("&lt;b&gt;x&lt;/b&gt;", html)
        self.assertIn("/fix/ignore", html)                            # Hide, as every To fix row

    def test_overlay_is_read_and_a_broken_file_is_no_error(self):
        c = base_cfg()
        c["instances"]["radarr"]["features"]["variants"] = ["Efficient", "Lossless"]
        rows = self.rows(c, overlay={"instances": {"radarr": {"variants": {"Keep": [{"title": "A"}]}}}})
        self.assertIn("config:radarr:overlay-variant-unlisted:radarr:Keep", [r["id"] for r in rows])
    def test_nothing_until_a_check_wrote_the_file(self):
        c = base_cfg(notify={})
        self.assertTrue(self.rows(c))
        os.remove(os.path.join(self.tmp, T.CONFIG_REVIEW_FILE))
        svc = S.Service.__new__(S.Service)
        svc.state_dir, svc.cfg, svc.overlay_path = self.tmp, c, os.path.join(self.tmp, "overlay.json")
        got = []
        svc.config_review_rows(lambda *a, **k: got.append(a))
        self.assertEqual(got, [])
        with open(os.path.join(self.tmp, T.CONFIG_REVIEW_FILE), "w") as fh:
            fh.write("{not json")
        svc.config_review_rows(lambda *a, **k: got.append(a))          # no error, no rows
        self.assertEqual(got, [])


if __name__ == "__main__":
    unittest.main()
