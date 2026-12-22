"""Jellyfin and Emby now playing and webhooks, Bazarr subtitle scores and language
profile drift, quality sizes through plan -> apply -> verify, and the tag / import-list hygiene audit.
Offline: MemArr, fake Jellyfin/Emby on 127.0.0.1, fake Bazarr. Run: python3 -m unittest discover -s tests -v"""
import contextlib, copy, glob, io, json, os, re, sys, tempfile, time, unittest
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.dirname(HERE))
import _testenv  # noqa: E402,F401  each test starts clean (tests/_testenv.py)
from _scripts import assert_scripts_ok  # noqa: E402  the page script contract (1.1.0)
import arrtool as T  # noqa: E402
import service as S  # noqa: E402
import test_container as C  # noqa: E402
import test_decisions as D  # noqa: E402
import test_integration as I  # noqa: E402
import test_media_servers as MS  # noqa: E402
import test_profiles as P  # noqa: E402
import test_side_services as SS  # noqa: E402
import test_webhooks as W  # noqa: E402
import test_title_page as UX3  # noqa: E402

RADARR_SIZES = {"WEBDL-1080p": {"min": 8, "preferred": 40, "max": 120}, "SDTV": {"max": 30}}
SONARR_SIZES = {"WEBDL-1080p": {"min": 6, "max": 200}, "Bluray-1080p": {"preferred": 60, "max": 300}}


def qd(mem, name):
    return next(q for q in mem.qdefs if q["quality"]["name"] == name)


# =================================================================== quality sizes
class QualitySizeConfig(unittest.TestCase):
    def bad(self, msg, **inst):
        with self.assertRaisesRegex(T.Abort, msg):
            P.model_from(P.config_with(**inst))

    def test_good_config_loads_and_builds(self):
        m = P.model_from(P.config_with(radarr={"quality_sizes": dict(RADARR_SIZES, _note="mine")}))
        self.assertEqual(T.Builder(m, "radarr").build()["quality_sizes"], RADARR_SIZES)
        self.assertIsNone(T.Builder(m, "sonarr").build()["quality_sizes"])           # opt in: none here

    def test_refusals(self):
        self.bad("unknown key", radarr={"quality_sizes": {"WEBDL-1080p": {"mini": 3}}})
        self.bad("min 50 is above max 20", radarr={"quality_sizes": {"WEBDL-1080p": {"min": 50, "max": 20}}})
        self.bad("preferred 90 is above max 80", sonarr={"quality_sizes": {"x": {"preferred": 90, "max": 80}}})
        self.bad("from 0 to 1000", sonarr={"quality_sizes": {"WEBDL-1080p": {"max": 1500}}})   # Sonarr's slider
        self.bad("min is a number", radarr={"quality_sizes": {"WEBDL-1080p": {"min": None}}})
        self.bad("needs at least one", radarr={"quality_sizes": {"WEBDL-1080p": {}}})
        self.bad("quality_sizes is", radarr={"quality_sizes": []})
        self.bad("from 0 to 2000", radarr={"quality_sizes": {"WEBDL-1080p": {"max": True}}})
        self.bad("protected", **{"radarr-archive": {"quality_sizes": {"SDTV": {"max": 5}}}})
        P.model_from(P.config_with(radarr={"quality_sizes": {"Remux-2160p": {"max": 1800, "preferred": None}}}))

    def test_write_paths_describe_and_drift_keys(self):
        ops = {"instance": "r", "app": "radarr", "mode": "tiered", "cf_create": [], "cf_update": [], "cf_delete": [],
               "profile_create": [], "profile_update": [], "profile_delete": [], "qdef_update": None,
               "mm_update": None, "moves": [], "notes": [],
               "qsize_update": [{"id": 1, "quality": "WEBDL-1080p", "changes": {"max": [None, 120]}}],
               "qsize_profile_update": []}
        self.assertEqual(T.count_ops(ops), 1)
        self.assertEqual(T.planned_write_paths(ops), {"/qualitydefinition/update"})
        self.assertIn("QUALITY SIZE WEBDL-1080p: max no limit -> 120 MB/min", T.describe(ops))
        self.assertIn("quality size WEBDL-1080p", T.drift_keys(ops))

        class Son5:                       # the version gate refuses /qualitydefinition/update on Sonarr 5
            write_block = None
            blocked_paths = {"/qualitydefinition/update": "Sonarr 5: sizes live in the profiles"}
        self.assertIn("Sonarr 5", T.write_refusal(Son5(), T.planned_write_paths(ops)))
        ops = dict(ops, qsize_update=[], qsize_profile_update=[{"id": 1, "name": "1080p", "sizes": [
            {"quality": "WEBDL-1080p", "changes": {"min": [None, 6]}}]}])
        self.assertEqual(T.planned_write_paths(ops), {"/qualityprofile"})
        self.assertIsNone(T.write_refusal(Son5(), T.planned_write_paths(ops)))


class QualitySizesRadarr(unittest.TestCase):
    setUp_base = I.Integration.setUp
    tearDown = I.Integration.tearDown
    run_cmd = I.Integration.run_cmd
    plan = P.EndToEnd.plan

    def setUp(self):
        self.setUp_base()
        self.model = P.model_from(P.config_with(radarr={"quality_sizes": RADARR_SIZES}), self.overlay, self.tmp)
        self.model.state_dir = os.path.join(self.tmp, "state")
        self.before = copy.deepcopy(self.radarr.qdefs)

    def test_plan_apply_verify_drift_restore(self):
        pf, out = self.plan()
        self.assertIn("QUALITY SIZE WEBDL-1080p: min 4 -> 8, preferred no limit -> 40, max no limit -> 120", out)
        self.assertIn("QUALITY SIZE SDTV: max no limit -> 30", out)
        self.assertIn("quality_sizes sets a min under the size floor (10 MB/min) for WEBDL-1080p", out)
        with open(pf) as fh:
            plan = json.load(fh)
        ops = plan["instances"]["radarr"]["ops"]
        self.assertEqual(len(ops["qsize_update"]), 2)
        self.assertFalse(any(q["quality"] == "WEBDL-1080p" for q in ops["qdef_update"] or []))   # the floor skips it
        self.assertNotIn("qsize_update", plan["instances"]["sonarr"]["ops"])     # not configured there
        rc, out = self.run_cmd(T.cmd_apply, planfile=pf)
        self.assertEqual(rc, 0, out)
        self.assertIn("quality sizes set: ", out)
        w = qd(self.radarr, "WEBDL-1080p")
        self.assertEqual((w["minSize"], w["preferredSize"], w["maxSize"]), (8, 40, 120))
        self.assertEqual(qd(self.radarr, "SDTV")["maxSize"], 30)
        self.assertEqual(qd(self.radarr, "SDTV")["minSize"], 2)                 # undeclared keys kept
        self.assertEqual(qd(self.radarr, "WEBRip-1080p")["minSize"], 10)        # the floor still raises the rest
        ops, _ = T.plan_instance(self.model, "radarr", "radarr", T.read_live(self.radarr, "radarr"))
        self.assertEqual(T.count_ops(ops), 0, T.describe(ops))
        self.assertEqual(self.run_cmd(T.cmd_drift)[0], 0)
        rc, out = self.run_cmd(T.cmd_verify)
        self.assertEqual(rc, 0, out)
        w["maxSize"] = 400                                                       # a hand edit in Radarr
        rc, out = self.run_cmd(T.cmd_drift)
        self.assertEqual(rc, 1, out)
        self.assertIn("quality size WEBDL-1080p: max 400 -> 120", out)
        self.assertEqual(self.run_cmd(T.cmd_verify)[0], 1)
        # the pre-apply backup holds the quality definitions; restore puts them back
        bdir = sorted(glob.glob(os.path.join(self.model.state_dir, "pre-apply-*")))[-1]
        with open(os.path.join(bdir, "radarr.json")) as fh:
            self.assertEqual(json.load(fh)["qualitydefinition"], self.before)
        rc, out = self.run_cmd(T.cmd_restore, dir=bdir, apply=True, understood=True, only=["radarr"])
        self.assertEqual(rc, 0, out)
        self.assertEqual(self.radarr.qdefs, self.before)

    def test_hand_edit_between_plan_and_apply_is_refused(self):
        pf, _ = self.plan()
        qd(self.radarr, "SDTV")["maxSize"] = 99
        with self.assertRaisesRegex(T.Abort, "changed since the plan"):
            self.run_cmd(T.cmd_apply, planfile=pf)
        self.assertEqual(self.radarr.writes, [])

    def test_unknown_quality_or_out_of_order_stops_the_plan(self):
        self.model.c["instances"]["radarr"]["quality_sizes"] = {"Remux-2160p": {"max": 500}}
        with self.assertRaisesRegex(T.Abort, r"names \['Remux-2160p'\], which radarr doesn't have"):
            T.plan_instance(self.model, "radarr", "radarr", T.read_live(self.radarr, "radarr"))
        self.model.c["instances"]["radarr"]["quality_sizes"] = {"Bluray-1080p": {"max": 20}}   # min is 25 live
        with self.assertRaisesRegex(T.Abort, "out of order"):
            T.plan_instance(self.model, "radarr", "radarr", T.read_live(self.radarr, "radarr"))

    def test_order_is_checked_against_the_size_floor_raise(self):
        live = T.read_live(self.radarr, "radarr")
        self.assertLess(qd(self.radarr, "WEBRip-1080p")["minSize"] or 0, 5)    # the floor (10) will raise it
        self.model.c["instances"]["radarr"]["quality_sizes"] = {"WEBRip-1080p": {"max": 5}}
        with self.assertRaisesRegex(T.Abort, "out of order"):
            T.plan_instance(self.model, "radarr", "radarr", live)
        self.model.c["instances"]["radarr"]["quality_sizes"] = {"WEBRip-1080p": {"max": 50}}
        ops, _ = T.plan_instance(self.model, "radarr", "radarr", live)
        self.assertEqual([q["quality"] for q in ops["qsize_update"]], ["WEBRip-1080p"])

    def test_non_finite_sizes_are_refused(self):
        self.assertFalse(T._qs_num(float("nan")))
        self.assertFalse(T._qs_num(float("inf")))
        self.assertTrue(T._qs_num(5.5))

    def test_readback_mismatch_stops(self):
        pf, _ = self.plan()
        real = self.radarr.put

        def put(path, body):               # an arr that keeps its own max
            if path == "/qualitydefinition/update":
                body = [dict(q, maxSize=None) for q in body]
            return real(path, body)
        self.radarr.put = put
        rc, out = self.run_cmd(T.cmd_apply, planfile=pf)
        self.assertEqual(rc, 1, out)
        self.assertIn("read-back mismatch for the quality size", out)

    def test_protected_library_never_planned(self):
        self.model.c["instances"]["radarr-archive"]["quality_sizes"] = {"SDTV": {"max": 5}}
        ops, _ = T.plan_instance(self.model, "radarr-archive", "radarr", T.read_live(self.disney, "radarr"))
        self.assertEqual(T.count_ops(ops), 0)
        self.assertNotIn("qsize_update", ops)


class QualitySizesSonarr5(unittest.TestCase):
    setUp_base = I.Integration.setUp
    tearDown = I.Integration.tearDown
    run_cmd = I.Integration.run_cmd
    plan = P.EndToEnd.plan

    def setUp(self):
        self.setUp_base()
        old = self.sonarr
        self.sonarr = T.MemArr("sonarr", old.cfs, old.profiles, old.qdefs, items=old.items, files=old.files,
                               version="5.0.0")
        self.clients["sonarr"] = (self.sonarr, "sonarr", "5.0.0")
        self.model = P.model_from(P.config_with(sonarr={"quality_sizes": SONARR_SIZES}), self.overlay, self.tmp)
        self.model.state_dir = os.path.join(self.tmp, "state")

    def test_sizes_go_into_every_profile_never_the_definitions(self):
        pf, out = self.plan()
        self.assertIn("QUALITY SIZE profile '1080p': ", out)
        with open(pf) as fh:
            ops = json.load(fh)["instances"]["sonarr"]["ops"]
        self.assertTrue(ops["qsize_profile_update"])
        self.assertEqual(ops["qsize_update"], [])
        self.assertNotIn("/qualitydefinition/update", T.planned_write_paths(ops))
        rc, out = self.run_cmd(T.cmd_apply, planfile=pf)
        self.assertEqual(rc, 0, out)
        self.assertNotIn(("PUT", "/qualitydefinition/update"), self.sonarr.writes)
        self.assertGreaterEqual(len(self.sonarr.profiles), 3)                   # Keep was created from its base
        for p in self.sonarr.profiles:
            got = {it["quality"]["name"]: it for it in T.leaf_items(p)}
            w, b = got["WEBDL-1080p"], got["Bluray-1080p"]
            self.assertEqual((w["minSize"], w["maxSize"]), (6, 200), p["name"])  # declared: under the floor, wins
            self.assertEqual((b["minSize"], b["preferredSize"], b["maxSize"]), (10, 60, 300), p["name"])
            self.assertEqual(got["WEBRip-1080p"]["minSize"], 10)                 # the size floor on the rest
        ops, _ = T.plan_instance(self.model, "sonarr", "sonarr", T.read_live(self.sonarr, "sonarr"))
        self.assertEqual(T.count_ops(ops), 0, T.describe(ops))
        self.assertEqual(self.run_cmd(T.cmd_drift, only=["sonarr"])[0], 0)
        next(it for it in T.leaf_items(self.sonarr.profiles[0]) if it["quality"]["name"] == "Bluray-1080p")[
            "preferredSize"] = 70
        rc, out = self.run_cmd(T.cmd_drift, only=["sonarr"])
        self.assertEqual(rc, 1, out)
        self.assertIn("quality size Bluray-1080p", out)


class QualitySizeStaging(UX3.Base):
    def pending(self):
        with open(os.path.join(self.svc.pending_dir, "instances.json")) as fh:
            return json.load(fh)["instances"]

    def test_form_stage_describe_and_refusals(self):
        e = S.profile_form_edit({"section": "sizes", "instance": "radarr", "quality": "WEBDL-1080p", "min": "8",
                                 "preferred": "40.5", "max": "none"})
        self.assertEqual(e["value"], {"min": 8, "preferred": 40.5, "max": None})
        self.svc.stage(e)
        self.assertEqual(self.pending()["radarr"]["quality_sizes"],
                         {"WEBDL-1080p": {"min": 8, "preferred": 40.5, "max": None}})
        with open(self.svc.config_path) as fh:
            self.assertNotIn("quality_sizes", json.load(fh)["instances"]["radarr"])    # live config untouched
        self.assertTrue(any("quality size WEBDL-1080p" in S.describe_edit(x) for x in self.svc.pending_edits()))
        self.svc.stage(S.profile_form_edit({"section": "sizes", "instance": "radarr", "quality": "WEBDL-1080p",
                                            "remove": "1"}))
        self.assertEqual(self.svc.pending_files(), {})                    # back to the live config: nothing pending
        bad = [{"section": "sizes", "instance": "radarr-4k", "quality": "SDTV", "max": "5"},     # protected
               {"section": "sizes", "instance": "radarr", "quality": "SDTV", "min": "50", "max": "20"},   # model
               {"section": "sizes", "instance": "sonarr", "quality": "SDTV", "max": "1500"},     # Sonarr's 1000
               {"section": "sizes", "instance": "radarr", "quality": "SDTV", "min": "none"},
               {"section": "sizes", "instance": "radarr", "quality": "SDTV", "max": "5;rm"},
               {"section": "sizes", "instance": "radarr", "quality": "SDTV"},                   # sets nothing
               {"section": "sizes", "instance": "radarr", "quality": "", "max": "5"}]
        for f in bad:
            with self.assertRaises(ValueError, msg=f):
                self.svc.stage(S.profile_form_edit(f))

    def test_profiles_page_shows_sizes_and_the_form(self):
        fleet = copy.deepcopy(UX3.FLEET)
        fleet["instances"]["radarr"]["profiles"].update(sizes_in_profiles=False, sizes=[
            {"quality": "WEBDL-1080p <x>", "min": 4, "preferred": 95, "max": None}])
        fleet["instances"]["sonarr"]["profiles"].update(sizes_in_profiles=True, profile_sizes={
            "1080p": [{"quality": "Bluray-1080p", "min": 10, "preferred": 60, "max": 300}]})
        I.wjson(os.path.join(self.sd, "fleet.json"), fleet)
        d = self.svc.profiles_page()
        html = S.render_profiles(d) + S.render_profiles(dict(d, lib="sonarr"))     # 1.1.2: one library a page
        self.assertIn("Quality sizes", html)
        self.assertIn("WEBDL-1080p &lt;x&gt;", html)
        self.assertIn("95 <span class=mut>(5.7 GB per hour)</span>", html)
        self.assertIn("no limit", html)
        self.assertIn("name=section value=sizes", html)
        self.assertIn("Profile 1080p", html)
        assert_scripts_ok(self, html)
        sec = S.render_profiles(dict(d, lib="radarr-4k")).split("id='lib-radarr-4k'")[1].split("</section>")[0]
        self.assertNotIn("value=sizes", sec)                                     # protected: no form

    def test_profiles_view_reads_sizes(self):
        arr = T.MemArr("radarr", [], [], [{"id": 1, "quality": {"id": 3, "name": "WEBDL-1080p"}, "title": "WEB",
                                           "minSize": 4, "maxSize": None, "preferredSize": 95.5}])
        v = T.profiles_view("radarr", arr)
        self.assertEqual(v["sizes"], [{"quality": "WEBDL-1080p", "title": "WEB", "min": 4.0, "preferred": 95.5,
                                       "max": None}])
        son = T.MemArr("sonarr", [], [{"id": 1, "name": "1080p", "items": I.quality_items(), "formatItems": []}], [],
                       version="5.0.0")
        v = T.profiles_view("sonarr", son)
        self.assertTrue(v["sizes_in_profiles"])
        self.assertEqual(v["profile_sizes"]["1080p"][0], {"quality": "WEBDL-1080p", "min": None, "preferred": None,
                                                          "max": None})


# =================================================================== Jellyfin / Emby now playing
class SessionsMS(MS.FakeMS):
    def __init__(self, kind):
        super().__init__(kind)
        self.sessions = []

    def handle(self, method, path, q, headers, body):
        p = path[len("/emby"):] if self.kind == "emby" and path.startswith("/emby/") else path
        if method == "GET" and p == "/Sessions" and self.authed(headers):
            self.requests.append(f"{method} {p}")
            return 200, self.sessions
        return super().handle(method, path, q, headers, body)


class NowPlayingJellyfin(MS.Base):
    KIND = "jellyfin"

    def setUp(self):
        super().setUp()
        self.srv.close()
        self.ms = SessionsMS(self.KIND)
        self.srv = MS.FakeMSServer(self.ms)
        self.cfg[self.KIND]["url"] = self.srv.url
        self.write_cfg()
        self.ms.sessions = [
            {"Id": "s1", "UserId": MS.UID, "UserName": "owner-name", "RemoteEndPoint": "10.0.0.7",
             "NowPlayingItem": {"Name": "Keepy Uppy", "Type": "Episode", "SeriesName": "Bluey",
                                "ParentIndexNumber": 1, "IndexNumber": 4}},
            {"Id": "s2", "UserId": MS.UID2, "UserName": "kid-name",
             "NowPlayingItem": {"Name": "Heat", "Type": "Movie", "ProductionYear": 1995}},
            {"Id": "s3", "UserId": MS.UID2, "UserName": "kid-name"}]           # idle: no NowPlayingItem

    def now_playing(self):
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            rc = T.cmd_now_playing(self.model(), type("A", (), {})())
        self.assertEqual(rc, 0)
        return out.getvalue(), json.loads(out.getvalue())

    def test_sessions_titles_and_a_count_only(self):
        raw, d = self.now_playing()
        self.assertFalse(d["plex"])
        self.assertEqual(d["servers"], [{"server": MS.MS_LABEL[self.KIND] if hasattr(MS, "MS_LABEL") else
                                         T.MS_LABEL[self.KIND], "error": None}])
        self.assertEqual([(s["title"], s["server"]) for s in d["sessions"]],
                         [("Bluey", T.MS_LABEL[self.KIND]), ("Heat", T.MS_LABEL[self.KIND])])
        self.assertEqual((d["sessions"][0]["season"], d["sessions"][0]["episode"]), (1, 4))
        self.assertEqual(d["sessions"][1]["year"], 1995)
        self.assertEqual(d["users"], 2)
        for secret in ("owner-name", "kid-name", "10.0.0.7", MS.UID, MS.KEY[self.KIND]):
            self.assertNotIn(secret, raw)
        self.assertEqual([r for r in self.ms.requests if "Sessions" in r], ["GET /Sessions"])
        self.assertEqual(self.ms.writes, [])
        h = S.now_playing_html(d)
        self.assertIn("Bluey S01E04", h)
        self.assertIn(f"2 people watching on {T.MS_LABEL[self.KIND]}", h)

    def test_unreadable_server_is_said_and_plex_still_read(self):
        self.cfg[self.KIND]["url"] = "http://127.0.0.1:9"
        self.cfg["plex"] = {"url": "http://plex.invalid:32400"}
        self.write_cfg()

        class PC:
            def __init__(self, conf):
                pass

            def get(self, path):
                return {"Metadata": [{"type": "movie", "title": "Heat", "year": 1995, "User": {"id": 7}}]}
        with mock.patch.object(T, "PlexClient", PC):
            raw, d = self.now_playing()
        self.assertTrue(d["plex"])
        self.assertIsNone(d["error"])
        bad = [s for s in d["servers"] if s["error"]]
        self.assertEqual([s["server"] for s in bad], [T.MS_LABEL[self.KIND]])
        self.assertEqual([s["server"] for s in d["sessions"]], ["Plex"])
        h = S.now_playing_html(d)
        self.assertIn("watching on Plex", h)
        self.assertIn(f"{T.MS_LABEL[self.KIND]} was not read", h)
        self.assertNotIn(MS.KEY[self.KIND], raw)

    def test_a_plex_answer_in_the_wrong_shape_is_plexs_error_only(self):
        self.cfg["plex"] = {"url": "http://plex.invalid:32400"}
        self.write_cfg()

        class PC:
            def __init__(self, conf):
                pass

            def get(self, path):
                return ["not", "a", "container"]                      # .get() on it raised AttributeError before
        with mock.patch.object(T, "PlexClient", PC):
            raw, d = self.now_playing()
        self.assertIn("unexpected answer", d["error"])
        self.assertEqual([s["server"] for s in d["servers"] if s["error"]], ["Plex"])
        self.assertEqual([s["title"] for s in d["sessions"]], ["Bluey", "Heat"])   # the other server still read


class NowPlayingEmby(NowPlayingJellyfin):
    KIND = "emby"


class PlayingWarnings(unittest.TestCase):
    def setUp(self):
        self.addCleanup(lambda: setattr(S, "NOW_PLAYING_FN", lambda wait=False: None))

    def test_confirm_pages_warn_for_jellyfin_and_emby(self):
        S.NOW_PLAYING_FN = lambda wait=False: {"plex": False, "servers": [{"server": "Jellyfin", "error": None}],
                                               "sessions": [{"title": "Heat", "year": 1995, "server": "Jellyfin"}]}
        body = "<h2>Delete the file?</h2><p>x</p>"
        for do in ("delete-file", "rename", "ms-fix-date", "plex-fix-date"):
            w = S.with_playing_warning(body, {"do": do, "title": "Heat (1995)"})
            self.assertIn("Playing on Jellyfin right now", w, do)
        self.assertEqual(S.with_playing_warning(body, {"do": "search", "title": "Heat"}), body)
        p = {"rows": [{"title": "Heat", "year": 1995, "instance": "radarr", "size": 1e9, "path": "/m/Heat"},
                      {"title": "Other <b>", "year": 2001, "instance": "radarr", "size": 1e9, "path": "/m/O"}],
             "recycle": {"radarr": "/recycle"}, "total": 2e9}
        html = S.render_ls_delete_confirm("delete", p, ["radarr|1"], False)
        self.assertIn("Playing right now</b>:<ul class=alist><li>Heat on Jellyfin</li>", html)
        self.assertNotIn("Other &lt;b&gt; on", html)
        S.NOW_PLAYING_FN = lambda wait=False: None
        self.assertNotIn("Playing right now", S.render_ls_delete_confirm("delete", p, ["radarr|1"], False))

    def test_strip_without_any_server_and_old_answers(self):
        self.assertEqual(S.now_playing_html({"plex": False, "servers": []}), "")
        h = S.now_playing_html({"plex": True, "users": 1, "sessions": [{"title": "Heat", "year": 1995}]})
        self.assertIn("1 person watching on Plex", h)
        h = S.now_playing_html({"plex": True, "error": "boom <x>", "sessions": []})
        self.assertIn("Plex was not read: boom &lt;x&gt;", h)



class NowPlayingService(C.ServiceBase):
    def test_read_with_only_jellyfin(self):
        self.cfg.pop("plex", None)
        svc = self.service({"drift": {"enabled": False}})
        self.assertIsNone(svc.now_playing(wait=True))                         # no server: nothing is read
        ran = []
        ans = {"plex": False, "sessions": [], "users": 0, "servers": [{"server": "Jellyfin", "error": None}]}
        svc.np_runner = lambda args: ran.append(args) or type("R", (), {"returncode": 0, "stdout": json.dumps(ans)})()
        svc.cfg["jellyfin"] = {"url": "http://jellyfin.invalid:8096"}
        self.assertEqual(svc.now_playing(wait=True), ans)
        self.assertEqual(ran[0][-1], "now-playing")


# =================================================================== Jellyfin / Emby webhooks
class MediaWebhooks(C.ServiceBase):
    def svc_with(self, **jobs):
        svc = self.service(dict({"drift": {"enabled": False}}, **jobs))
        svc.queue.clear()
        for n in svc.next:
            svc.next[n] = None
        return svc

    def test_classify(self):
        self.assertEqual(S.webhook_classify("jellyfin", {"NotificationType": "ItemAdded", "ItemId": "ab" * 16}),
                         ("ItemAdded", ("media-check", "media-addedat"), {}))
        self.assertEqual(S.webhook_classify("jellyfin", {"NotificationType": "PlaybackStop"})[1], ("watch-audit",))
        self.assertEqual(S.webhook_classify("emby", {"Event": "library.new", "Item": {"Name": "x; rm"}})[:2],
                         ("library.new", ("media-check", "media-addedat")))
        self.assertEqual(S.webhook_classify("emby", {"Event": "playback.stop"})[1], ("watch-audit",))
        self.assertEqual(S.webhook_classify("emby", {"Event": "system.notificationtest"})[1], ())
        self.assertEqual(S.webhook_classify("jellyfin", {"NotificationType": "<script>"})[:2], ("other", ()))
        for src in ("jellyfin", "emby"):
            self.assertIn(src, S.WEBHOOK_SOURCES)
            self.assertIn(src, S.WEBHOOK_LABELS)
        for j in ("media-check", "watch-audit"):
            self.assertIn(j, S.RUN_NOW)
            self.assertNotIn("--apply", S.JOB_ARGS[j])
        self.assertIn("media-addedat", S.WEBHOOK_WRITERS)
        for never in ("apply", "plan", "sweep", "leaving-soon", "ls-delete", "hygiene-audit"):
            self.assertNotIn(never, S.WEBHOOK_JOBS)

    def test_writer_only_when_turned_on(self):
        svc = self.svc_with()
        rec = svc.webhook_event("jellyfin", {"NotificationType": "ItemAdded"})
        self.assertEqual(rec["queued"], ["media-check"])
        self.assertIn("once you turn it on", rec["skipped"]["media-addedat"])
        rec = svc.webhook_event("emby", {"Event": "playback.stop"})
        self.assertEqual(rec["queued"], ["watch-audit"])
        self.clock.advance(seconds=S.WEBHOOK_SETTLE_JOB["media-check"] + 1)
        for _ in range(3):
            svc.tick()
        self.assertEqual(sorted(self.runner.calls), ["media-check", "watch-audit"])
        svc = self.svc_with(**{"media-addedat": {"enabled": True, "every_hours": 1}})
        svc.next["media-addedat"] = None
        rec = svc.webhook_event("emby", {"Event": "library.new"})
        self.assertEqual(rec["queued"], ["media-check", "media-addedat"])


class MediaWebhooksHttp(W.Http):
    locals().update({n: None for n in dir(W.Http) if n.startswith("test")})     # W.Http's own tests run there

    def test_jellyfin_and_emby_urls(self):
        self.start()
        ck = self.login()
        for src, body, ev in (("jellyfin", {"NotificationType": "ItemAdded"}, "ItemAdded"),
                              ("emby", {"Event": "library.new"}, "library.new")):
            path, created = self.make(ck, src)
            self.assertIn("not shown again", created)
            self.assertIn("application/json", created)
            code, ans = self.hook(path, body)
            self.assertEqual(code, 200, ans)
            self.assertEqual(json.loads(ans), {"ok": True, "event": ev, "queued": ["media-check"]})
            self.assertEqual(self.hook(path.replace(f"/{src}/", "/radarr/"), body)[0], 404)   # another source's
            self.assertEqual(self.hook(path, body, headers={"X-Forwarded-For": "1.2.3.4"})[0], 403)
        settings = self.req("GET", "/settings", ck)[1].decode()
        self.assertIn("Jellyfin", settings)
        self.assertIn("Emby", settings)


# =================================================================== Bazarr scores and language profiles
MOVIE_HIST = [
    {"radarrId": 21, "title": "Parasite", "language": {"name": "English", "code2": "en"}, "score": "62.5%",
     "provider": "opensubtitlescom", "action": 1, "subtitles_path": "/movies/Parasite.en.srt"},
    {"radarrId": 21, "title": "Parasite", "language": {"name": "English", "code2": "en"}, "score": "99%",
     "action": 1, "subtitles_path": "/movies/old.srt"},                       # older row: the newest one counts
    {"radarrId": 22, "title": "Oldboy", "language": {"name": "English", "code2": "en"}, "score": "95.0%",
     "action": 3, "subtitles_path": "/movies/Oldboy.en.srt"},
    {"radarrId": 23, "title": "Amelie", "language": {"name": "English", "code2": "en"}, "score": "40%",
     "action": 1, "subtitles_path": "/movies/gone.srt"},                     # no longer Bazarr's subtitle
    {"radarrId": 24, "title": "Mystery", "language": {"name": "English", "code2": "en"}, "score": "10%",
     "action": 0}]                                                             # deleted


class BazarrPure(unittest.TestCase):
    def test_scores(self):
        self.assertEqual(T._bazarr_score("92.5%"), 92.5)
        self.assertEqual(T._bazarr_score(70), 70.0)
        for bad in (None, "", "abc", True, 357, "-3%"):
            self.assertIsNone(T._bazarr_score(bad), bad)
        cur = {21: {"/movies/Parasite.en.srt"}, 23: {"/movies/Amelie.en.srt"}}
        rows = T.bazarr_low_scores(MOVIE_HIST, "radarr", 80, cur, {21: True})
        self.assertEqual([(r["title"], r["score"], r["missing"]) for r in rows], [("Parasite", 62.5, True)])
        self.assertEqual(rows[0]["providers"], ["opensubtitlescom"])
        self.assertEqual([r["title"] for r in T.bazarr_low_scores(MOVIE_HIST, "radarr", 96, cur)],
                         ["Parasite", "Oldboy"])
        eps = [{"sonarrSeriesId": 3, "sonarrEpisodeId": e, "seriesTitle": "Silo", "language": "en",
                "score": f"{s}%", "action": 1} for e, s in ((1, 50), (2, 70), (3, 99))]
        r = T.bazarr_low_scores(eps, "sonarr", 80)
        self.assertEqual((r[0]["title"], r[0]["episodes"], r[0]["score"]), ("Silo", 2, 50.0))

    def test_profile_drift_and_between_bazarrs(self):
        profiles = {1: {"name": "English", "langs": [["en", False, False]]},
                    2: {"name": "Korean+English", "langs": [["en", False, False], ["ko", False, False]]}}
        items = [{"id": i, "title": f"K{i}", "rootFolderPath": "/movies/korean", "originalLanguage": {"name": "Korean"}}
                 for i in range(1, 6)] + [{"id": 9, "title": "Solo", "rootFolderPath": "/movies/other",
                                           "originalLanguage": {"name": "Korean"}}]
        bz = [{"radarrId": i, "profileId": 2} for i in (1, 2, 3, 4)] + [{"radarrId": 5, "profileId": 1},
                                                                       {"radarrId": 9, "profileId": None}]
        rows = T.bazarr_profile_drift(items, bz, "radarr", profiles)
        self.assertEqual([(r["title"], r["profile"], r["usual"], r["share"]) for r in rows],
                         [("K5", "English", "Korean+English", "4 of 5")])     # Solo: a group of one, no norm
        bz[3]["profileId"] = None
        rows = T.bazarr_profile_drift(items, bz, "radarr", profiles)
        self.assertEqual(sorted((r["title"], r["profile"]) for r in rows), [("K4", None), ("K5", "English")])
        bz = [{"radarrId": i, "profileId": p} for i, p in zip(range(1, 6), (1, 1, 2, 2, None))]
        self.assertEqual(T.bazarr_profile_drift(items, bz, "radarr", profiles), [])   # no clear usual profile
        d = T.bazarr_instance_drift({"bazarr": profiles, "bazarr-kr": {7: {"name": "English", "langs": [
            ["en", False, True]]}}})
        self.assertEqual(d, [{"profile": "English", "bazarr": {"bazarr": ["en"], "bazarr-kr": ["en+hi"]}}])
        self.assertEqual(T.bazarr_instance_drift({"a": profiles, "b": profiles}), [])

    def test_min_score_config(self):
        c = {"instances": {"radarr": {}}, "bazarr": {"url": "http://bazarr:6767", "api_key_env": "BZ",
                                                     "min_score": 120}}
        self.assertTrue(any("min_score" in e for e in T.side_conf_errors(c)))
        c["bazarr"]["min_score"] = 70
        self.assertEqual(T.side_conf_errors(c), [])
        self.assertEqual(T.bazarr_min_score(c["bazarr"]), 70.0)
        self.assertEqual(T.bazarr_min_score({}), float(T.BAZARR_MIN_SCORE))


BZ_CONF = [{"name": "bazarr", "url": "http://bazarr:6767", "api_key_env": "BZ_TEST", "instances": ["radarr"],
            "min_score": 75}]
KOREAN = [{"id": i, "title": t, "year": y, "qualityProfileId": 1, "monitored": True, "rootFolderPath": "/movies",
           "originalLanguage": {"name": "Korean"}}
          for i, t, y in ((21, "Parasite", 2019), (22, "Oldboy", 2003), (23, "Mother", 2009), (24, "Burning", 2018))]


def fake_bazarr():
    return SS.FakeSide({
            "/api/movies": {"data": [
                {"radarrId": 21, "profileId": 2, "missing_subtitles": [],
                 "subtitles": [{"code2": "en", "name": "English", "path": "/movies/Parasite.en.srt"}]},
                {"radarrId": 22, "profileId": 2, "missing_subtitles": [{"code2": "en"}], "subtitles": []},
                {"radarrId": 23, "profileId": 2, "subtitles": []},
                {"radarrId": 24, "profileId": 1, "subtitles": []}], "total": 4},
            "/api/movies/history": {"data": MOVIE_HIST[:3] + [
                {"radarrId": 22, "title": "Oldboy", "language": {"name": "Korean", "code2": "ko"}, "score": "50%",
                 "action": 2}], "total": 4},
            "/api/system/languages/profiles": [{"profileId": 1, "name": "English", "items": [{"language": "en"}]},
                                               {"profileId": 2, "name": "Korean+English", "items": [
                                                   {"language": "en"}, {"language": "ko"}]}],
            "/api/movies/wanted": {"data": [], "total": 0}, "/api/episodes/wanted": {"data": [], "total": 0},
            "/api/system/health": {"data": []}, "/api/providers": {"data": []}})


class BazarrAudit(SS.Base):
    def setUp(self):
        super().setUp()
        self.radarr.items += copy.deepcopy(KOREAN)
        self.model.c["bazarr"] = copy.deepcopy(BZ_CONF)
        self.bz = fake_bazarr()

    def test_findings_in_the_report(self):
        rep = T.sub_audit(self.model, {"radarr": self.clients["radarr"]}, make_bazarr=lambda conf: self.bz)
        r = rep["instances"]["radarr"]
        self.assertEqual(r["min_score"], 75.0)
        self.assertEqual([(x["title"], x["score"], x["missing"]) for x in r["low_scores"]],
                         [("Oldboy", 50.0, True), ("Parasite", 62.5, False)])
        self.assertEqual([(x["title"], x["profile"], x["usual"]) for x in r["profile_drift"]],
                         [("Burning", "English", "Korean+English")])
        paths = {c[0] for c in self.bz.calls}
        self.assertNotIn("/api/system/settings", paths)                    # it holds the providers' passwords
        self.assertTrue(all(not p.startswith(("/api/system/settings",)) for p in paths))


class BazarrFix(C.ServiceBase):
    def test_to_fix_rows(self):
        """To fix: Suggestions, with Bazarr's search only where it still wants a subtitle"""
        model = P.model_from(dict(P.config_with(), bazarr=copy.deepcopy(BZ_CONF)))
        arr = T.MemArr("radarr", items=copy.deepcopy(KOREAN), version="6.4.4")
        rep = T.sub_audit(model, {"radarr": (arr, "radarr", "6.4.4")}, make_bazarr=lambda conf: fake_bazarr())
        self.cfg["bazarr"] = copy.deepcopy(BZ_CONF)
        svc = self.service({"drift": {"enabled": False}})
        I.wjson(os.path.join(svc.state_dir, S.REPORTS["subs"]), rep)
        items = [i for i in svc.fix_items() if i["area"] == "subscore"]
        by = {i["id"]: i for i in items}
        old, par, burn = by["subscore:radarr:low:22"], by["subscore:radarr:low:21"], by["subscore:radarr:prof:24"]
        self.assertEqual([a["do"] for a in old.get("acts") or []], ["subs"])
        self.assertFalse(par.get("acts"))
        self.assertIn("62.5%", par["what"])
        self.assertIn("Korean+English", burn["detail"])
        self.assertIn(["Open bazarr", "http://bazarr:6767/movies/24"], burn["ext"])
        self.assertEqual(S.FIX_TAB_OF["subscore"], "suggestions")
        html = S.render_fix(svc.fix_items(), tab="suggestions")
        self.assertIn("Subtitle scores and Bazarr language profiles", html)


# =================================================================== tags and import lists
class FakeArr:
    """a GET-only arr: /tag/detail, /importlist (with a secret in its settings), /movie"""
    def __init__(self, app="radarr"):
        self.app = app
        self.calls = []
        self.tags = [{"id": 1, "label": "trakt-pop", "importListIds": [10], "movieIds": [1, 2, 3, 4, 5, 6]},
                     {"id": 2, "label": "kids", "movieIds": [7]},
                     {"id": 3, "label": "old-unused", "movieIds": [], "delayProfileIds": []},
                     {"id": 4, "label": "4k", "indexerIds": [2]},
                     {"id": 5, "label": "shared", "importListIds": [10, 11]}]
        self.lists = [{"id": 10, "name": "Trakt Popular", "enabled": True, "tags": [1, 5],
                       "fields": [{"name": "accessToken", "value": "TRAKT-SECRET-TOKEN"}]},
                      {"id": 11, "name": "IMDb list", "enabled": True, "tags": [5],
                       "fields": [{"name": "listId", "value": "ls123"}]}]
        self.items = [{"id": i, "title": f"Movie {i}", "year": 2000 + i, "tmdbId": 100 + i, "tags": [1],
                       "movieFile": {"size": i * 1e9}} for i in range(1, 7)] + \
            [{"id": 7, "title": "Bluey Movie", "year": 2025, "tmdbId": 107, "tags": [2]}]

    def get(self, path):
        self.calls.append(path)
        return copy.deepcopy({"/tag/detail": self.tags, "/importlist": self.lists,
                              "/movie": self.items}.get(path))


class Hygiene(C.ServiceBase):
    def test_unused_tags_and_list_roi(self):
        arr = FakeArr()
        stats = {T._watch_key("movie", "Movie 1", 2001): {"last": 1, "plays": 2, "transcodes": 0}}
        ls = {"tmdb:102": {"status": "in"}, "tmdb:150": {"status": "left", "deleted": "title"}}
        seen = {"10": {"tmdb:150": 1}}                                   # added earlier, deleted since
        res, new = T.hygiene_instance("radarr", "radarr", arr, stats, ls, seen, time.time())
        self.assertEqual([t["label"] for t in res["unused_tags"]], ["old-unused"])
        lists = {x["name"]: x for x in res["lists"]}
        t = lists["Trakt Popular"]
        self.assertEqual(t["tag"], "trakt-pop")
        self.assertEqual((t["added"], t["present"], t["watched"], t["never_watched"], t["leaving_soon"],
                          t["deleted"], t["gone"]), (7, 6, 1, 5, 2, 1, 1))
        self.assertEqual(t["never_watched_gb"], 20.0)                    # 2+3+4+5+6 GB
        self.assertEqual(t["unwatched_sample"][0]["title"], "Movie 6")    # biggest first
        self.assertIn("no tag of its own", lists["IMDb list"]["note"])
        self.assertEqual(set(new), {"10"})
        self.assertNotIn("TRAKT-SECRET-TOKEN", json.dumps(res))
        self.assertTrue(all(p in ("/tag/detail", "/importlist", "/movie") for p in arr.calls))
        res, _ = T.hygiene_instance("radarr", "radarr", arr, None, {}, {}, time.time())
        self.assertIsNone(res["lists"][0]["watched"])                    # no play data: no watch numbers

    def test_command_report_state_and_to_fix(self):
        cfg = P.config_with()
        cfg["state_dir"] = os.path.join(self.tmp, "state")
        m = P.model_from(cfg, keep_in=self.tmp)
        arr = FakeArr()
        out = io.StringIO()
        with mock.patch.object(T, "connect", lambda model, only=None, **k: {"radarr": (arr, "radarr", "6.4.4")}), \
                contextlib.redirect_stdout(out):
            rc = T.cmd_hygiene_audit(m, type("A", (), {"only": None})())
        self.assertEqual(rc, 1, out.getvalue())
        self.assertIn("UNUSED TAGS (1): old-unused", out.getvalue())
        self.assertIn("without watch numbers", out.getvalue())
        with open(T.state_path(m, T.HYGIENE_REPORT)) as fh:
            rep = json.load(fh)
        with open(T.state_path(m, T.HYGIENE_STATE)) as fh:
            self.assertEqual(len(json.load(fh)["radarr"]["10"]), 6)
        self.assertNotIn("TRAKT-SECRET-TOKEN", json.dumps(rep))
        # To fix: tags (Suggestions) and lists (Storage); with play data, a list mostly unwatched is a finding
        rep["watch_data"] = True
        lst = rep["instances"]["radarr"]["lists"][0]
        lst.update(watched=1, never_watched=5)
        svc = self.service({"drift": {"enabled": False}})
        I.wjson(os.path.join(svc.state_dir, T.HYGIENE_REPORT), rep)
        items = {i["id"]: i for i in svc.fix_items() if i["area"] in ("tags", "lists")}
        self.assertIn("old-unused", items["tags:radarr:unused"]["detail"])
        self.assertIn("1 watched", items["lists:radarr:list:10"]["detail"])
        self.assertIn("can't be measured", items["lists:radarr:list:11:tag"]["what"])
        self.assertEqual((S.FIX_TAB_OF["tags"], S.FIX_TAB_OF["lists"]), ("suggestions", "storage"))
        lst.update(watched=5, never_watched=1)
        I.wjson(os.path.join(svc.state_dir, T.HYGIENE_REPORT), rep)
        self.assertNotIn("lists:radarr:list:10", {i["id"] for i in svc.fix_items()})
        # new seasons that won't be grabbed (Sonarr), and arr settings changes: Suggestions rows
        rep["instances"]["radarr"]["seasons"] = [{"id": 4, "title": "Show", "year": 2020, "slug": "show",
                                                  "why": "Monitor New Seasons is None", "season": 3, "plays": 2}]
        I.wjson(os.path.join(svc.state_dir, T.HYGIENE_REPORT), rep)
        I.wjson(os.path.join(svc.state_dir, T.ARR_SETTINGS_REPORT), {"instances": {"radarr": {"recent": [
            {"at": 100, "section": "Indexer", "what": "removed", "name": "Tracker", "fields": []}]}}})
        items = [i for i in svc.fix_items() if i["area"] in ("seasons", "settings")]
        self.assertEqual(sorted(i["area"] for i in items), ["seasons", "settings"])
        sea = [i for i in items if i["area"] == "seasons"][0]
        self.assertEqual(sea["arr_path"], "/series/show")
        self.assertIn("2 plays", sea["means"] if "means" in sea else json.dumps(sea))
        self.assertEqual((S.FIX_TAB_OF["seasons"], S.FIX_TAB_OF["settings"]), ("suggestions", "suggestions"))
        S.render_fix(svc.fix_items(), tab="suggestions")

    def test_job_is_read_only_and_off_by_default(self):
        self.assertIn("hygiene-audit", S.RUN_NOW)
        self.assertIn("hygiene-audit", S.JOB_ORDER)
        self.assertEqual(S.JOB_ARGS["hygiene-audit"], ["hygiene-audit"])
        self.assertIs(S.DEFAULTS["jobs"]["hygiene-audit"]["enabled"], False)
        self.assertIn("hygiene-audit", S.JOB_BLURB)
        self.assertTrue(S.turn_on_ok("hygiene-audit"))
        self.assertNotIn("hygiene-audit", S.WEBHOOK_JOBS)
        self.assertEqual(S.FIX_SOURCES["hygiene-audit"], ("tags", "lists", "seasons", "setup"))


if __name__ == "__main__":
    unittest.main()
