"""Owner-declared profile settings (docs/profiles.md): quality profile cutoff / upgrades / qualities / language,
delay profiles and Sonarr release profiles, through plan -> apply -> verify -> plan-is-empty on MemArr, with drift,
a stale plan, restore, protect mode, and libraries without the config left exactly as before.
Offline. Run: python3 -m unittest discover -s tests -v"""
import copy, glob, json, os, sys, tempfile, unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.dirname(HERE))
import _testenv  # noqa: E402,F401  each test starts clean (tests/_testenv.py)
import arrtool as T  # noqa: E402
import test_integration as I  # noqa: E402

DEFAULT_DELAY = {"id": 1, "enableUsenet": True, "enableTorrent": True, "preferredProtocol": "torrent",
                 "usenetDelay": 0, "torrentDelay": 0, "bypassIfHighestQuality": False,
                 "bypassIfAboveCustomFormatScore": False, "minimumCustomFormatScore": 0, "order": 2147483647,
                 "tags": []}
QP = {"1080p": {"qualities": [{"name": "WEB 1080p", "qualities": ["WEBDL-1080p", "WEBRip-1080p"]},
                              "Bluray-1080p", "HDTV-1080p"],
                "cutoff": "Bluray-1080p", "upgrade_allowed": True}}
DELAYS = [{"tags": [], "preferred_protocol": "usenet", "torrent_delay": 120, "bypass_if_highest_quality": True,
           "bypass_if_above_score": True, "minimum_score": 3700},
          {"tags": ["4k"], "usenet_delay": 60, "enable_torrent": False}]
RELEASES = [{"name": "no hevc", "enabled": False, "ignored": ["x265", "HEVC"]},
            {"name": "Prefer proper", "required": ["/\\bPROPER\\b/i"], "indexer": "NZBgeek", "tags": ["anime"]}]


def config_with(**inst):
    """the test config with extra keys on its instances: {"sonarr": {...}}"""
    with open(I.CONFIG) as fh:
        c = json.load(fh)
    for n, extra in inst.items():
        c["instances"][n].update(extra)
    return c


def model_from(c, overlay=None, keep_in=None):
    """a Model loaded (and validated) from this config; keep_in: a folder to keep the file in (plan/apply hash it)"""
    fd, p = tempfile.mkstemp(suffix=".json", dir=keep_in)
    with os.fdopen(fd, "w") as fh:
        json.dump(c, fh)
    try:
        return T.Model(config_path=p, overlay_path=overlay, need_overlay=False if overlay is None else None)
    finally:
        if keep_in is None:
            os.unlink(p)


# ---------------------------------------------------------------- config validation (fail closed)
class Validation(unittest.TestCase):
    def bad(self, msg, **inst):
        with self.assertRaisesRegex(T.Abort, msg):
            model_from(config_with(**inst))

    def test_good_config_loads(self):
        m = model_from(config_with(sonarr={"quality_profiles": QP, "delay_profiles": DELAYS,
                                           "release_profiles": RELEASES},
                                   radarr={"quality_profiles": {"1080p": {"cutoff": "1080p"}}}))
        self.assertEqual(T.Builder(m, "sonarr").build()["profile_settings"], QP)

    def test_example_blocks_validate_when_turned_on(self):
        with open(os.path.join(os.path.dirname(HERE), "config", "instances.example.json")) as fh:
            c = json.load(fh)
        son = c["instances"]["sonarr"]
        self.assertFalse({"quality_profiles", "delay_profiles", "release_profiles"} & set(son))   # off as shipped
        for k in ("quality_profiles", "delay_profiles", "release_profiles"):
            son[k] = son.pop("_" + k + "_example")
        m = model_from(c)
        self.assertEqual(T.Builder(m, "sonarr").build()["profile_settings"]["1080p"]["cutoff"], "WEB 1080p")

    def test_refusals(self):
        self.bad("unknown key", sonarr={"quality_profiles": {"1080p": {"cutof": "x"}}})
        self.bad("is not one of its qualities", sonarr={"quality_profiles": {"1080p": {
            "qualities": ["WEBDL-1080p"], "cutoff": "Bluray-1080p"}}})
        self.bad("more than once", sonarr={"quality_profiles": {"1080p": {
            "qualities": ["WEBDL-1080p", {"name": "g", "qualities": ["WEBDL-1080p"]}]}}})
        self.bad("name the base profile", sonarr={"quality_profiles": {"1080p" + T.SEP + "Keep": {"cutoff": "x"}}})
        self.bad("have no language", sonarr={"quality_profiles": {"1080p": {"language": "Any"}}})
        self.bad("keep one", radarr={"quality_profiles": {"1080p": {"language": "Original"}}})   # profile_language_any
        self.bad("upgrade_allowed must be", sonarr={"quality_profiles": {"1080p": {"upgrade_allowed": "yes"}}})
        self.bad("Sonarr only", radarr={"release_profiles": [{"name": "x", "ignored": ["y"]}]})
        self.bad("both be off", sonarr={"delay_profiles": [{"tags": [], "enable_usenet": False,
                                                            "enable_torrent": False}]})
        self.bad("same tags", sonarr={"delay_profiles": [{"tags": ["A"], "usenet_delay": 1},
                                                         {"tags": ["a"], "usenet_delay": 2}]})
        self.bad("needs \"tags\"", sonarr={"delay_profiles": [{"usenet_delay": 1}]})
        self.bad("preferred_protocol", sonarr={"delay_profiles": [{"tags": [], "preferred_protocol": "nzb"}]})
        self.bad("named twice", sonarr={"release_profiles": [{"name": "a", "ignored": ["x"]},
                                                             {"name": "a", "ignored": ["y"]}]})
        self.bad("protected", **{"radarr-archive": {"delay_profiles": [{"tags": [], "usenet_delay": 5}]}})


# ---------------------------------------------------------------- pure helpers
class Layout(unittest.TestCase):
    def prof(self):
        return {"id": 1, "name": "1080p", "cutoff": 1000, "upgradeAllowed": False, "items": I.quality_items(),
                "language": {"id": 1, "name": "English"}, "formatItems": []}

    def test_layout_cutoff_upgrades_and_idempotence(self):
        p = self.prof()
        ch = T.profile_settings_apply(p, QP["1080p"])
        self.assertEqual(T.allowed_layout(p["items"]), "WEB 1080p (WEBDL-1080p+WEBRip-1080p), Bluray-1080p, "
                                                       "HDTV-1080p")
        self.assertEqual(T.cutoff_name(p), "Bluray-1080p")
        self.assertTrue(p["upgradeAllowed"])
        self.assertEqual(len(ch), 3, ch)
        self.assertEqual(p["items"][0]["quality"]["name"], "BR-DISK")             # unlisted: kept, below, off
        self.assertFalse(p["items"][0]["allowed"])
        grp = p["items"][-1]
        self.assertEqual((grp["name"], grp["id"]), ("WEB 1080p", 1001))           # a new group: next free id
        self.assertEqual(T.profile_settings_apply(p, QP["1080p"]), [])            # a second pass changes nothing

    def test_keep_keeps_upgrades_off_and_unknown_names_stop(self):
        p = self.prof()
        T.profile_settings_apply(p, {"upgrade_allowed": True}, {"upgradeAllowed": False})
        self.assertFalse(p["upgradeAllowed"])
        with self.assertRaisesRegex(T.Abort, "not in this profile"):
            T.profile_settings_apply(self.prof(), {"qualities": ["Remux-2160p"]})
        with self.assertRaisesRegex(T.Abort, "not an allowed"):
            T.profile_settings_apply(self.prof(), {"cutoff": "BR-DISK"})
        with self.assertRaisesRegex(T.Abort, "add \"cutoff\""):           # the old cutoff group is gone
            T.profile_settings_apply(self.prof(), {"qualities": ["WEBDL-1080p"]})

    def test_language(self):
        p = self.prof()
        self.assertEqual(T.profile_settings_apply(p, {"language": "Original"}), ["language: English -> Original"])
        self.assertEqual(p["language"], {"id": -2, "name": "Original"})
        self.assertEqual(T.profile_settings_apply(p, {"language": "Any"}, {"language": {"id": -2}}), [])

    def test_sonarr5_item_sizes_and_unlisted_groups_are_kept(self):
        p = self.prof()
        p["items"].insert(0, {"id": 1005, "name": "2160p", "allowed": True, "items": [
            {"quality": {"id": 18, "name": "WEBDL-2160p"}, "items": [], "allowed": True, "minSize": 20}]})
        for it in T.leaf_items(p):
            it.setdefault("minSize", 10)
            it.update(maxSize=400, preferredSize=95)
        T.profile_settings_apply(p, QP["1080p"])
        for it in T.leaf_items(p):
            self.assertEqual(it["maxSize"], 400, it)
        uhd = next(it for it in p["items"] if it.get("name") == "2160p")
        self.assertFalse(uhd["allowed"])
        self.assertEqual(uhd["items"][0]["minSize"], 20)
        self.assertEqual(next(it for it in p["items"] if it.get("name") == "WEB 1080p")["id"], 1006)

    def test_write_paths_and_counts(self):
        ops = {"instance": "s", "app": "sonarr", "mode": "tiered", "cf_create": [], "cf_update": [], "cf_delete": [],
               "profile_create": [], "profile_update": [], "profile_delete": [], "qdef_update": None,
               "mm_update": None, "moves": [], "notes": [],
               "delay_profiles": [{"id": 1, "label": "default (no tags)", "body": {}, "changes": ["usenetDelay: 0 -> 5"]}],
               "release_profiles": [{"id": None, "name": "x", "body": {}, "changes": ["enabled: (new) True"]}]}
        self.assertEqual(T.count_ops(ops), 2)
        self.assertEqual(T.planned_write_paths(ops), {"/delayprofile", "/releaseprofile"})
        d = T.describe(ops)
        self.assertIn("DELAY PROFILE default (no tags):", d)
        self.assertIn("CREATE RELEASE PROFILE 'x':", d)
        self.assertIn("delay profile default (no tags): usenetDelay", T.drift_keys(ops))

        class C:
            write_block = None
            blocked_paths = {"/releaseprofile": "not on this version"}
        self.assertEqual(T.write_refusal(C(), T.planned_write_paths(ops)), "not on this version")

    def test_no_brdisk_leaves_the_cutoff_allowed(self):
        p = {"name": "1080p", "cutoff": 22, "formatItems": [],
             "items": [{"quality": {"id": 22, "name": "BR-DISK"}, "items": [], "allowed": True}]}
        T.apply_profile(p, {}, {}, {}, {"no_brdisk": True})
        self.assertTrue(p["items"][0]["allowed"])

    def test_a_plan_of_sizes_only_counts_as_a_change(self):
        ops = {k: [] for k in ("cf_create", "cf_update", "cf_delete", "profile_create", "profile_update", "profile_delete",
                               "moves")}
        ops.update(qdef_update=None, mm_update=None, qsize_profile_update=[{"id": 1}])
        self.assertEqual(T.count_ops(ops), 1)


# ---------------------------------------------------------------- end to end on MemArr
class EndToEnd(unittest.TestCase):
    setUp_base = I.Integration.setUp
    tearDown = I.Integration.tearDown
    run_cmd = I.Integration.run_cmd

    def setUp(self, **extra):
        self.setUp_base()
        self.model = model_from(config_with(sonarr={"quality_profiles": QP, "delay_profiles": DELAYS,
                                                    "release_profiles": RELEASES}), self.overlay, self.tmp)
        self.model.state_dir = os.path.join(self.tmp, "state")
        s = self.sonarr
        s.tag = [{"id": 1, "label": "anime"}, {"id": 2, "label": "4k"}]
        s.delayprofile = [copy.deepcopy(DEFAULT_DELAY),
                          dict(copy.deepcopy(DEFAULT_DELAY), id=2, order=1, tags=[1], torrentDelay=30)]
        s.releaseprofile = [{"id": 1, "name": "no hevc", "enabled": True, "required": [], "ignored": ["x265"],
                             "indexerId": 0, "tags": []},
                            {"id": 2, "name": "mine", "enabled": True, "required": ["foo"], "ignored": [],
                             "indexerId": 0, "tags": []}]
        s.indexers = [{"id": 5, "name": "NZBgeek", "fields": [{"name": "apiKey", "value": "SECRET-NOT-IN-PLAN"}]}]
        for p in s.profiles:
            p["upgradeAllowed"] = False
        self.radarr.delayprofile = [copy.deepcopy(DEFAULT_DELAY)]
        self.sonarr_before = copy.deepcopy((s.profiles, s.delayprofile, s.releaseprofile))
        self.radarr_before = copy.deepcopy((self.radarr.delayprofile,))

    def plan(self):
        rc, out = self.run_cmd(T.cmd_plan)
        self.assertEqual(rc, 0, out)
        return out.split("plan file: ")[1].split()[0], out

    def test_plan_apply_verify_drift_restore(self):
        pf, out = self.plan()
        with open(pf) as fh:
            raw = fh.read()
        self.assertNotIn("SECRET-NOT-IN-PLAN", raw)                       # indexer settings never kept
        ops = json.loads(raw)["instances"]["sonarr"]["ops"]
        self.assertIn("DELAY PROFILE default (no tags):", out)
        self.assertIn("CREATE DELAY PROFILE tags 4k:", out)
        self.assertIn("RELEASE PROFILE 'no hevc':", out)
        self.assertIn("CREATE RELEASE PROFILE 'Prefer proper':", out)
        self.assertIn("1 delay profile(s) not in the config, left as they are", out)
        self.assertIn("release profile(s) not in the config, left as they are: ['mine']", out)
        self.assertIn("cutoff: 1080p -> Bluray-1080p", out)
        self.assertEqual(len(ops["delay_profiles"]), 2)
        self.assertEqual(len(ops["release_profiles"]), 2)
        self.assertNotIn("keeps only one indexer", out)
        live = dict(T.read_live(self.sonarr, "sonarr"), sizes_in_profiles=True)       # Sonarr 5
        self.assertIn("keeps only one indexer", " ".join(T.plan_release_profiles(
            "sonarr", [dict(RELEASES[0], indexer="NZBgeek"), RELEASES[1]], live)[1]))
        self.assertTrue({"/delayprofile", "/releaseprofile", "/qualityprofile"} <= T.planned_write_paths(ops))
        self.assertNotIn("delay_profiles", json.loads(raw)["instances"]["radarr"]["ops"])   # not configured there
        rc, out = self.run_cmd(T.cmd_apply, planfile=pf)
        self.assertEqual(rc, 0, out)
        self.assertIn("APPLY OK", out)
        s = self.sonarr
        d = {x["id"]: x for x in s.delayprofile}
        self.assertEqual((d[1]["preferredProtocol"], d[1]["torrentDelay"], d[1]["usenetDelay"],
                          d[1]["bypassIfHighestQuality"], d[1]["minimumCustomFormatScore"], d[1]["order"]),
                         ("usenet", 120, 0, True, 3700, 2147483647))      # undeclared fields kept
        self.assertEqual(d[2], self.sonarr_before[1][1])                  # not in the config: untouched
        new = next(x for x in s.delayprofile if x["tags"] == [2])
        self.assertEqual((new["usenetDelay"], new["enableTorrent"], new["enableUsenet"]), (60, False, True))
        r = {x["name"]: x for x in s.releaseprofile}
        self.assertEqual((r["no hevc"]["enabled"], r["no hevc"]["ignored"]), (False, ["x265", "HEVC"]))
        self.assertEqual((r["Prefer proper"]["indexerId"], r["Prefer proper"]["tags"]), (5, [1]))
        self.assertEqual(r["mine"], self.sonarr_before[2][1])
        by = {p["name"]: p for p in s.profiles}
        for n in ("1080p", "1080p" + T.SEP + "Efficient", "1080p" + T.SEP + "Keep"):
            self.assertEqual(T.cutoff_name(by[n]), "Bluray-1080p", n)
            self.assertEqual(T.allowed_layout(by[n]["items"]),
                             "WEB 1080p (WEBDL-1080p+WEBRip-1080p), Bluray-1080p, HDTV-1080p", n)
        self.assertTrue(by["1080p"]["upgradeAllowed"])
        self.assertFalse(by["1080p" + T.SEP + "Keep"]["upgradeAllowed"])  # the variant rule wins
        # Radarr has no such config: its delay profile, cutoff and layout are as they were
        self.assertEqual(self.radarr.delayprofile, self.radarr_before[0])
        self.assertFalse([w for w in self.radarr.writes if "delayprofile" in w[1] or "releaseprofile" in w[1]])
        self.assertEqual({T.cutoff_name(p) for p in self.radarr.profiles}, {"1080p"})
        ops, _ = T.plan_instance(self.model, "sonarr", "sonarr", T.read_live(s, "sonarr"))
        self.assertEqual(T.count_ops(ops), 0, T.describe(ops))
        rc, out = self.run_cmd(T.cmd_verify)
        self.assertEqual(rc, 0, out)
        rc, out = self.run_cmd(T.cmd_drift)
        self.assertEqual(rc, 0, out)
        # hand edits are drift
        d[1]["torrentDelay"] = 5
        by["1080p"]["upgradeAllowed"] = False
        rc, out = self.run_cmd(T.cmd_drift)
        self.assertEqual(rc, 1, out)
        self.assertIn("delay profile default (no tags): torrentDelay: 5 -> 120", out)
        self.assertIn("'1080p' upgradeAllowed: False -> True", out)
        rc, out = self.run_cmd(T.cmd_verify)
        self.assertEqual(rc, 1, out)
        # restore the pre-apply backup: settings back, what the apply created is left in place and listed
        bdir = sorted(glob.glob(os.path.join(self.model.state_dir, "pre-apply-*")))[-1]
        rc, out = self.run_cmd(T.cmd_restore, dir=bdir, apply=True, understood=True, only=["sonarr"])
        self.assertEqual(rc, 0, out)
        self.assertIn("delayprofile: 1 restored; 1 made since the backup left in place", out)
        self.assertIn("releaseprofile: 1 restored; 1 made since the backup left in place", out)
        d = {x["id"]: x for x in s.delayprofile}
        self.assertEqual(d[1], self.sonarr_before[1][0])
        self.assertEqual({x["name"]: x for x in s.releaseprofile}["no hevc"], self.sonarr_before[2][0])
        p = {x["name"]: x for x in s.profiles}["1080p"]
        old = {x["name"]: x for x in self.sonarr_before[0]}["1080p"]
        self.assertEqual((T.cutoff_name(p), T.quality_layout(p["items"]), p["upgradeAllowed"]),
                         (T.cutoff_name(old), T.quality_layout(old["items"]), False))

    def test_stale_plan_is_refused(self):
        pf, _ = self.plan()
        self.sonarr.delayprofile[1]["usenetDelay"] = 7                    # an undeclared profile edited by hand
        with self.assertRaisesRegex(T.Abort, "changed since the plan"):
            self.run_cmd(T.cmd_apply, planfile=pf)
        self.assertEqual(self.sonarr.writes, [])

    def test_unknown_tag_or_indexer_stops_the_plan(self):
        self.sonarr.tag = [{"id": 1, "label": "anime"}]
        with self.assertRaisesRegex(T.Abort, r"tag\(s\) \['4k'\] that don't exist"):
            self.run_cmd(T.cmd_plan)
        self.sonarr.tag.append({"id": 2, "label": "4k"})
        self.sonarr.indexers = []
        with self.assertRaisesRegex(T.Abort, "names indexer 'NZBgeek'"):
            self.run_cmd(T.cmd_plan)

    def test_readback_mismatch_stops(self):
        pf, _ = self.plan()
        real = self.sonarr.put

        def put(path, body):              # an arr that ignores the torrent delay
            if path.startswith("/delayprofile/"):
                body = dict(body, torrentDelay=0)
            return real(path, body)
        self.sonarr.put = put
        rc, out = self.run_cmd(T.cmd_apply, planfile=pf)
        self.assertEqual(rc, 1, out)
        self.assertIn("read-back mismatch for delay profile default (no tags)", out)

    def test_protected_instance_is_never_written(self):
        arc = self.disney
        arc.delayprofile = [copy.deepcopy(DEFAULT_DELAY)]
        self.model.c["instances"]["radarr-archive"]["delay_profiles"] = [{"tags": [], "usenet_delay": 99}]
        ops, _ = T.plan_instance(self.model, "radarr-archive", "radarr", T.read_live(arc, "radarr"))
        self.assertEqual(T.count_ops(ops), 0)
        self.assertNotIn("delay_profiles", ops)
        c = _testenv.offline_client("http://127.0.0.1:9", "k", "radarr", "radarr-archive", True)
        with self.assertRaisesRegex(T.Abort, "protected"):
            c.put("/delayprofile/1", {})
        with self.assertRaisesRegex(T.Abort, "protected"):
            c.post("/releaseprofile", {})
        self.assertEqual(arc.writes, [])


class NoConfigNoChange(unittest.TestCase):
    """the shipped test config (no profile settings): plan holds no new keys and the profiles' cutoffs, layouts and
    delay/release profiles come out of a full apply as they went in"""
    setUp = I.Integration.setUp
    tearDown = I.Integration.tearDown
    run_cmd = I.Integration.run_cmd

    def test_untouched(self):
        self.sonarr.delayprofile = [copy.deepcopy(DEFAULT_DELAY)]
        self.sonarr.releaseprofile = [{"id": 1, "name": "x", "enabled": True, "required": [], "ignored": ["y"],
                                       "indexerId": 0, "tags": []}]
        before = copy.deepcopy((self.sonarr.delayprofile, self.sonarr.releaseprofile))
        for n, mem, app in (("radarr", self.radarr, "radarr"), ("sonarr", self.sonarr, "sonarr")):
            ops, R = T.plan_instance(self.model, n, app, T.read_live(mem, app))
            self.assertFalse({"delay_profiles", "release_profiles"} & set(ops), n)
            self.assertEqual(R["profile_settings"], {})
        rc, out = self.run_cmd(T.cmd_plan)
        pf = out.split("plan file: ")[1].split()[0]
        rc, out = self.run_cmd(T.cmd_apply, planfile=pf)
        self.assertEqual(rc, 0, out)
        self.assertEqual((self.sonarr.delayprofile, self.sonarr.releaseprofile), before)
        self.assertFalse([w for w in self.sonarr.writes if "delayprofile" in w[1] or "releaseprofile" in w[1]])
        for p in self.sonarr.profiles + self.radarr.profiles:
            self.assertEqual(T.cutoff_name(p), "1080p", p["name"])        # merges as before, cutoff the same group


if __name__ == "__main__":
    unittest.main()
