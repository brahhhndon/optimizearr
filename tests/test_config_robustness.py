"""Config-model and reply-shape robustness: instance names, the overlay beside --config, addon libraries with a
"_comment" ladder, an old decision name, 32-bit scores, non-object replies, restore's snapshot check and
usenet-audit's per-client days. Offline. Run: python3 -m unittest discover -s tests -v"""
import argparse, contextlib, copy, io, json, os, shutil, sys, tempfile, unittest
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)
sys.path.insert(0, ROOT)
import _testenv  # noqa: E402,F401  each test starts clean (tests/_testenv.py)
import arrtool as T  # noqa: E402
import cfcache  # noqa: E402

with open(os.path.join(ROOT, "config", "instances.example.json"), encoding="utf-8") as _fh:
    EXAMPLE = json.load(_fh)


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.tmp, True)

    def model(self, cfg, overlay=None, **kw):
        p = os.path.join(self.tmp, "instances.json")
        with open(p, "w") as fh:
            json.dump(cfg, fh)
        if overlay is not None:
            with open(os.path.join(self.tmp, "overlay.json"), "w") as fh:
                json.dump(overlay, fh)
        err = io.StringIO()
        with contextlib.redirect_stderr(err):
            m = T.Model(config_path=p, **kw)
        m.stderr = err.getvalue()
        return m

    def cfg(self):
        return copy.deepcopy(EXAMPLE)


class InstanceNames(Base):
    def test_the_example_names_load(self):
        self.model(self.cfg())

    def test_names_that_break_files_or_pages_are_refused(self):
        for bad in ("a/b", "../x", "x..y", "-x", ".hidden", "radarr 4k", "radärr", "x" * 102):
            c = self.cfg()
            c["instances"][bad] = c["instances"].pop("radarr")
            with self.subTest(bad=bad), self.assertRaises(T.Abort) as e:
                self.model(c)
            self.assertIn("instance name", str(e.exception))

    def test_plain_and_archive_names_still_load(self):
        for good in ("radarr-4k", "radarr_kids", "r.2", "_archive-radarr"):
            c = self.cfg()
            c["instances"][good] = c["instances"].pop("radarr")
            c["instances"][good]["uhd"] = False          # a 4K-looking name that is a 1080p library
            with self.subTest(good=good):
                self.assertIn(good, self.model(c).c["instances"])

    def test_the_schema_has_the_same_rule(self):
        with open(os.path.join(ROOT, "config", "schema", "instances.schema.json")) as fh:
            pn = json.load(fh)["properties"]["instances"]["propertyNames"]
        self.assertEqual(pn["pattern"], "^" + T.INSTANCE_NAME_RX.pattern.replace("\\Z", "$"))
        self.assertEqual(pn["not"], {"pattern": "\\.\\."})


class OverlayBesideConfig(Base):
    def test_the_overlay_next_to_the_config_is_read_without_overlay(self):
        m = self.model(self.cfg(), overlay={"schema": 1, "instances": {"radarr": {"Keep": ["Some Title"]}}})
        self.assertEqual(m.overlay_path, os.path.join(self.tmp, "overlay.json"))
        self.assertFalse(m.overlay_missing)
        self.assertIn("radarr", m.o["instances"])

    def test_an_explicit_overlay_still_wins(self):
        other = os.path.join(self.tmp, "elsewhere.json")
        m = self.model(self.cfg(), overlay_path=other)
        self.assertEqual(m.overlay_path, other)
        self.assertTrue(m.overlay_missing)


class AddonLadders(Base):
    def addon(self, ladders):
        c = self.cfg()
        c["ladders"] = ladders
        c["instances"] = {"radarr-4k": {"app": "radarr", "mode": "addon"}}
        return c

    def test_a_comment_first_under_ladders_builds(self):
        lad = dict(self.cfg()["ladders"])
        c = self.addon(dict([("_comment", "why these ladders")] + list(lad.items())))
        m = self.model(c)
        R = T.Builder(m, "radarr-4k").build()
        self.assertTrue(set(R["cfs"]) & set(T.ADDON_LANGUAGE))

    def test_only_comments_under_ladders_is_a_stop(self):
        with self.assertRaises(T.Abort) as e:
            self.model(self.addon({"_comment": "nothing yet"}))
        self.assertIn("addon", str(e.exception))

    def test_an_empty_ladder_is_a_stop(self):
        c = self.cfg()
        c["ladders"]["empty"] = []
        with self.assertRaises(T.Abort) as e:
            self.model(c)
        self.assertIn("non-empty", str(e.exception))

    def test_a_comment_key_is_not_a_ladder_to_name(self):
        c = self.cfg()
        c["ladders"]["_comment"] = "x"
        c["instances"]["radarr"]["ladder"] = "_comment"
        with self.assertRaises(T.Abort):
            self.model(c)


class NoBlurayNames(Base):
    def test_no_x265_bluray_names_means_no_bonus_for_every_x265_bluray(self):
        c = self.cfg()
        m = self.model(c)
        b = T.Builder(m, "radarr")
        with mock.patch.object(T.Builder, "x265br_names", lambda self: []):
            R = b.build()
        self.assertFalse(set(T.X265_BLURAY_CFS[:2]) & set(R["cfs"]))
        tg = R["cfs"].get("x265 Bluray source (trusted group)")
        if tg is not None:                 # the trusted-group bonus still matches, by group
            self.assertFalse([s["name"] for s in tg["specifications"] if s["name"].startswith("Not an x265-tier name")])

    def test_with_names_of_one_kind_only_the_other_format_is_left_out(self):
        """1.2.5: an empty name list is a regex that matches every title, in either of the two formats"""
        b = T.Builder(self.model(self.cfg()), "radarr")
        for kept, left_out, gone, conds in (
                (["TAoE"], T.X265_BLURAY_CFS[0], T.X265_BLURAY_CFS[1], ["Not an x265-tier name"]),
                (["SEV"], T.X265_BLURAY_CFS[1], T.X265_BLURAY_CFS[0], ["Not an x265-tier name (at the end)"])):
            with mock.patch.object(T.Builder, "x265br_names", lambda self, k=kept: list(k)):
                R = b.build()
            self.assertIn(left_out, R["cfs"])
            self.assertNotIn(gone, R["cfs"])
            self.assertNotIn("(?:)", json.dumps([R["cfs"][n] for n in T.X265_BLURAY_CFS if n in R["cfs"]]))
            self.assertEqual([s["name"] for s in R["cfs"][T.X265_BLURAY_CFS[2]]["specifications"]
                              if s["name"].startswith("Not an x265-tier name")], conds)
            # the checks of the scores count it by itself too, in a library without trusted groups
            alone = dict(R, scores={n: v for n, v in R["scores"].items() if n != T.X265_BLURAY_CFS[2]})
            self.assertEqual(T.bonus_stack(alone), T.bonus_stack(b.build()))

    def test_the_usual_ladder_keeps_the_bonus(self):
        R = T.Builder(self.model(self.cfg()), "radarr").build()
        self.assertIn("x265 Bluray source", R["cfs"])


class OldDecision(Base):
    def test_survivor_pack_fix_still_loads_with_a_note(self):
        c = self.cfg()
        c.setdefault("decisions", {})["survivor_pack_fix"] = True
        m = self.model(c)
        self.assertIn("survivor_pack_fix is an old name", m.stderr)

    def test_it_is_not_a_known_decision_or_in_the_schema(self):
        self.assertNotIn("survivor_pack_fix", T.KNOWN_DECISIONS)
        with open(os.path.join(ROOT, "config", "schema", "instances.schema.json")) as fh:
            self.assertNotIn("survivor_pack_fix", json.load(fh)["properties"]["decisions"]["properties"])

    def test_other_unknown_decisions_still_stop(self):
        c = self.cfg()
        c.setdefault("decisions", {})["require_x264_txt"] = True
        with self.assertRaises(T.Abort):
            self.model(c)

    def test_ds_store_is_ignored(self):
        for f in (".gitignore", ".dockerignore"):
            with open(os.path.join(ROOT, f)) as fh:
                self.assertTrue(any(l.strip().endswith(".DS_Store") for l in fh), f)


class ScoreRange(Base):
    def test_scores_past_32_bits_are_refused(self):
        c = self.cfg()
        c["instances"]["radarr"]["score_overrides"] = {}
        errs = T.score_override_errors(T.load_json(os.path.join(ROOT, "data", "tiers.json"), "d"), "radarr",
                                       {"mode": "tiered", "score_overrides": {"x": 1 << 31}})
        self.assertTrue(any("out of range" in e for e in errs), errs)
        errs = T.score_override_errors({}, "kids", {"mode": "ladder", "tiers": ["a"], "scores": {"a": -(1 << 31) - 1}})
        self.assertTrue(errs)
        self.assertEqual(T.score_override_errors({}, "kids", {"mode": "ladder", "tiers": ["a"],
                                                               "scores": {"a": -(1 << 31)}}), [])


class ReplyShapes(Base):
    def test_connect_skips_a_library_whose_status_is_not_an_object(self):
        m = self.model(self.cfg())
        m.probe_waits = []
        with mock.patch.object(T, "discover", lambda model: {"radarr": ("http://r:7878/api/v3", "k")}), \
                mock.patch.object(T.Client, "get", lambda self, path, **k: "<html>login</html>"), \
                contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
            try:
                found = T.connect(m, ["radarr"])
            except T.Abort as e:
                found = {}
                self.assertNotIn("AttributeError", str(e))
        self.assertNotIn("radarr", found)

    def test_read_live_stops_on_a_reply_of_the_wrong_shape(self):
        class Cli:
            name, version = "radarr", "6.0"

            def get(self, path):
                return {"/customformat": "", "/config/mediamanagement": {}}.get(path, [])
        with self.assertRaises(T.Abort) as e:
            T.read_live(Cli(), "radarr")
        self.assertIn("cfs", str(e.exception))

    def test_read_live_takes_the_usual_shapes(self):
        class Cli:
            name, version = "radarr", "6.0"

            def get(self, path):
                return {} if path == "/config/mediamanagement" else []
        self.assertEqual(T.read_live(Cli(), "radarr")["cfs"], [])

    def tautulli(self, body):
        class R(io.BytesIO):
            def __enter__(self):
                return self

            def __exit__(self, *a):
                return False
        m = mock.Mock(c={"tautulli": {"url": "http://t:8181", "api_key_env": "TAUTULLI_API_KEY"}})
        with mock.patch.dict(os.environ, {"TAUTULLI_API_KEY": "abcdef0123456789"}), \
                mock.patch.object(T._SIDE_OPENER, "open", lambda *a, **k: R(body)):
            return T.test_key(m, "TAUTULLI_API_KEY")

    def test_tautulli_html_or_a_list_is_not_a_pass(self):
        for body in (b"<html>login</html>", b"[]", b'{"response": []}'):
            with self.subTest(body=body):
                res = self.tautulli(body)
                self.assertFalse(res[0][1])
                self.assertIn("not its JSON API", res[0][2])

    def test_tautulli_success_still_passes(self):
        res = self.tautulli(b'{"response": {"result": "success", "data": {"tautulli_version": "2.15"}}}')
        self.assertTrue(res[0][1])
        self.assertIn("2.15", res[0][2])

    def test_cfcache_selftest_reports_an_html_error_page(self):
        import urllib.error

        def boom(req, timeout=None):
            raise urllib.error.HTTPError(req.full_url, 502, "Bad Gateway", {}, io.BytesIO(b"<html>502</html>"))
        with mock.patch.object(cfcache.urllib.request, "urlopen", boom), contextlib.redirect_stdout(io.StringIO()) as o:
            rc = cfcache.selftest("http://cache:8191", "https://example.org/")
        self.assertEqual(rc, 1)
        self.assertIn("HTTP 502", o.getvalue())


class RecycleBin(Base):
    def test_a_managed_recycle_bin_needs_a_usable_path_and_days(self):
        good = {"manage": True, "path_template": "/data/recycle/{instance}/", "cleanup_days": 0}
        for bad, word in (({"manage": True}, "path_template"), (dict(good, path_template="/x/{name}"), "path_template"),
                          (dict(good, path_template="/x/{"), "path_template"),
                          (dict(good, path_template=""), "path_template"),
                          (dict(good, cleanup_days=None), "cleanup_days"), (dict(good, cleanup_days=-1), "cleanup_days"),
                          (dict(good, cleanup_days="3"), "cleanup_days"), ("on", "recycle_bin")):
            c = self.cfg()
            c["decisions"]["recycle_bin"] = bad
            with self.subTest(bad=bad), self.assertRaisesRegex(T.Abort, word):
                self.model(c)
        c = self.cfg()
        c["decisions"]["recycle_bin"] = good
        self.assertEqual(T.Builder(self.model(c), "radarr").build()["mediamanagement"]["recycleBin"], "/data/recycle/radarr/")
        c["decisions"]["recycle_bin"] = {"manage": False}
        self.model(c)


class RestoreSnapshots(Base):
    def snap(self, **kw):
        s = {"instance": "radarr", "app": "radarr", "version": "6.0", "customformat": [], "qualityprofile": [],
             "qualitydefinition": [], "config/naming": {}, "config/mediamanagement": {}, "profile_map": {}}
        s.update(kw)
        return {k: v for k, v in s.items() if v is not None}

    def test_a_backup_snapshot_passes(self):
        self.assertIsNone(T.restore_snapshot_problem(self.snap()))

    def test_bad_snapshots_are_named(self):
        for s, word in ((["x"], "object"), (self.snap(instance="../x"), "instance"),
                        (self.snap(app="lidarr"), "lidarr"), (self.snap(customformat=None), "customformat"),
                        (self.snap(**{"config/naming": []}), "config/naming"), (self.snap(profile_map=[]), "profile_map"),
                        # an id goes into a request's path
                        (self.snap(**{"config/naming": {"id": "../host/1"}}), "settings id"),
                        (self.snap(delayprofile=[{"id": "1/../2"}]), "delayprofile"),
                        (self.snap(qualityprofile=[{"id": True, "name": "x"}]), "qualityprofile"),
                        (self.snap(customformat=["x"]), "customformat"),
                        (self.snap(profile_map={"1": "../2"}), "profile_map"), (self.snap(profile_map={"a": 2}), "profile_map")):
            with self.subTest(word=word):
                self.assertIn(word, T.restore_snapshot_problem(s))

    def run_restore(self, snap, live_app="radarr"):
        d = os.path.join(self.tmp, "bk")
        os.makedirs(d, exist_ok=True)
        with open(os.path.join(d, "radarr.json"), "w") as fh:
            json.dump(snap, fh)
        m = self.model(self.cfg())
        cli = mock.Mock(write_block=None)
        args = argparse.Namespace(dir=d, only=None, apply=True)
        with mock.patch.object(T, "connect", lambda model, only: {"radarr": (cli, live_app, "6.0")}), \
                mock.patch.object(T, "banner", lambda *a: None), contextlib.redirect_stdout(io.StringIO()):
            with self.assertRaises(T.Abort) as e:
                T.cmd_restore(m, args)
        self.assertFalse(cli.put.called or cli.post.called or cli.delete.called)
        return str(e.exception)

    def test_a_file_that_is_not_a_backup_writes_nothing(self):
        self.assertIn("not a backup", self.run_restore(self.snap(qualityprofile=None)))

    def test_a_backup_of_another_app_writes_nothing(self):
        self.assertIn("the backup is of a radarr", self.run_restore(self.snap(), live_app="sonarr"))


class UsenetDays(Base):
    def test_each_client_reads_its_own_days(self):
        c = self.cfg()
        c["sab"] = {"url": "http://sab:8080", "api_key_env": "SAB_API_KEY", "days": 3}
        c["nzbget"] = {"url": "http://nzbget:6789", "user_env": "NG_U", "pass_env": "NG_P", "days": 14}
        m = self.model(c)
        seen = {}
        with mock.patch.object(T, "SideClient", lambda *a, **k: object()), \
                mock.patch.object(T, "dl_client", lambda model, kind: (object(), None)), \
                mock.patch.object(T, "sab_snapshot", lambda sab, days: seen.update(sab=days) or {"ok": True}), \
                mock.patch.object(T, "nzbget_snapshot",
                                  lambda ng, days: seen.update(ng=days) or {"ok": False, "why": "test"}), \
                mock.patch.object(T, "banner", lambda *a: None), contextlib.redirect_stdout(io.StringIO()):
            rc = T.cmd_usenet_audit(m, argparse.Namespace(days=None, only=None))
        self.assertEqual(rc, 2)
        self.assertEqual(seen, {"sab": 3, "ng": 14})


class FourKNeverTiered(Base):
    """a 4K library can't be Managed (tiered): the 1080p ladder's HDR/DV block (-20000) would refuse every HDR
    release. "uhd": false says a 4K-looking name is really 1080p"""

    def test_model_refuses_and_names_the_4k_way(self):
        for name, extra in (("radarr-4k", {}), ("films", {"uhd": True})):
            c = self.cfg()
            c["instances"][name] = dict(c["instances"].pop("radarr"), **extra)
            with self.subTest(name=name), self.assertRaises(T.Abort) as e:
                self.model(c)
            self.assertIn("can't be \"mode\": \"tiered\"", str(e.exception))
            self.assertIn('"mode": "addon"', str(e.exception))
            self.assertIn('"pack": "uhd"', str(e.exception))
        c = self.cfg()
        c["instances"]["radarr-4k"] = dict(c["instances"].pop("radarr"), mode="addon")
        c["instances"]["radarr-4k"].pop("ladder", None)
        self.model(c)

    def test_plan_refuses_too(self):
        c = self.cfg()
        c["instances"]["radarr-4k"] = dict(c["instances"].pop("radarr"), uhd=False)
        m = self.model(c)
        m.c["instances"]["radarr-4k"]["uhd"] = True        # past the model check somehow
        with self.assertRaisesRegex(T.Abort, "4K library"):
            T.plan_instance(m, "radarr-4k", "radarr", {"cfs": [], "profiles": [], "qdefs": [], "mm": {}, "items": []})


if __name__ == "__main__":
    unittest.main()
