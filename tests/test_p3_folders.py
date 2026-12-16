"""1.0.7 (automatic setup, layers 1-2): folder mappings worked out from what the checks read and proposed pre-filled
on a blank Folders field (never saved for the owner, never replacing a set one), a set one that looks wrong said so,
and the cache pool check's candidate pools. Offline, made-up paths only. Run from the tool folder:
python3 -m unittest discover -s tests -v"""
import json, os, sys, unittest
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.dirname(HERE))
import _testenv  # noqa: E402,F401  each test starts clean (tests/_testenv.py)
import arrtool as T  # noqa: E402
import service as S  # noqa: E402
import test_container as C  # noqa: E402
import test_integration as I  # noqa: E402

DIRS = {"/host/media", "/host/media/torrents", "/host/media/torrents/movies", "/host/media/torrents/movies/Film.A.2020",
        "/host/media/torrents/tv", "/host/media/media", "/host/media/media/movies", "/host/media/media/tv"}


def ld(d):
    return sorted({x[len(d) + 1:].split("/")[0] for x in DIRS if x.startswith(d + "/")})


class Propose(unittest.TestCase):
    def test_torrent_save_paths_by_their_own_names(self):
        got = T.propose_path_map(["/data/movies/Film.A.2020", "/data/movies"], isdir=DIRS.__contains__, listdir=ld,
                                 exists=DIRS.__contains__)
        self.assertEqual(dict(got), {"/data": "/host/media/torrents"})

    def test_a_category_folder_in_two_places_is_not_guessed(self):
        self.assertEqual(dict(T.propose_path_map(["/data/movies"], isdir=DIRS.__contains__, listdir=ld)), {})

    def test_media_server_folders_against_the_arrs_root_folders(self):
        got = T.propose_path_map(["/media/movies", "/media/tv"],
                                 targets=["/library/media/movies", "/library/media/tv"])
        self.assertEqual(dict(got), {"/media": "/library/media"})
        self.assertEqual(dict(T.propose_path_map(["/movies"], targets=["/data/media/movies"])),
                         {"/movies": "/data/media/movies"})
        self.assertEqual(dict(T.propose_path_map(["/media/films"], targets=["/data/movies"])), {})

    def test_an_arr_remote_path_mapping_wins(self):
        cli = mock.Mock()
        cli.get.side_effect = lambda p: [{"remotePath": "/data/", "localPath": "/library/torrents/"}] \
            if p == "/remotepathmapping" else []
        pairs = T.rpm_pairs({"radarr": (cli, "radarr", "5")}, ["/data/movies"], {"/library": "/host/media"},
                            isdir=DIRS.__contains__)
        self.assertEqual(pairs, [("/data/movies", "/host/media/torrents/movies")])
        got = T.propose_path_map(["/data/movies"], strong=pairs, isdir=DIRS.__contains__, listdir=ld)
        self.assertEqual(dict(got), {"/data": "/host/media/torrents"})


class TorrentCheckWritesThem(unittest.TestCase):
    def test_needs_setup_run_still_reads_save_paths_and_suggests(self):
        import io, shutil, tempfile
        from contextlib import redirect_stdout
        tmp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, tmp, True)
        media = os.path.join(tmp, "media")
        os.makedirs(os.path.join(media, "torrents", "movies", "Film.A.2020"))
        os.makedirs(os.path.join(media, "library", "movies"))
        m = T.Model(config_path=I.CONFIG, need_overlay=False)
        m.c["qbit"] = {"url": "http://192.0.2.5:8080"}
        m.c["state_dir"] = os.path.join(tmp, "state")
        m.state_dir = m.c["state_dir"]
        snap = {"ok": True, "torrents": {"h1": {"save_path": "/data/movies", "name": "Film.A.2020", "progress": 1},
                                         "h2": {"save_path": "/data/usenet/x", "name": "U", "progress": 1}}}
        with mock.patch.object(T, "connect", return_value={}), mock.patch.object(T, "qbit_snapshot",
                                                                                 return_value=snap), \
                mock.patch.object(T, "FOLDER_ROOTS", (media,)), mock.patch.object(T, "state_path", lambda _m, *p:
                                                                                  os.path.join(tmp, *p)), \
                redirect_stdout(io.StringIO()) as buf:
            rc = T.cmd_torrent_audit(m, type("A", (), {"only": None})())
        self.assertEqual(rc, 2)                       # still "needs setup": nothing is saved for the owner
        self.assertIn(f"suggested: qbit.path_map /data = {media}/torrents", buf.getvalue())
        with open(os.path.join(tmp, T.FOLDER_DETECT_REPORT)) as fh:
            rep = json.load(fh)
        self.assertEqual(rep["clients"]["qbit"]["proposal"], {"/data": f"{media}/torrents"})
        self.assertEqual(rep["clients"]["qbit"]["save_paths"], ["/data/movies"])     # Usenet left out


class Cards(C.ServiceBase):
    def detect(self, svc, clients):
        os.makedirs(svc.state_dir, exist_ok=True)
        I.wjson(os.path.join(svc.state_dir, T.FOLDER_DETECT_REPORT), {"at": "2026-12-15T03:00:00", "clients": clients})

    def plex_check(self, svc, locs, roots):
        os.makedirs(svc.state_dir, exist_ok=True)
        I.wjson(os.path.join(svc.state_dir, "plex-check.json"), {
            "at": "2026-12-15T03:00:00", "sections": [{"key": "1", "title": "Films", "type": "movie", "roots": locs}],
            "instances": {"radarr": {"roots": roots}}})

    def test_blank_qbit_folders_are_pre_filled_with_the_suggestion(self):
        self.cfg["qbit"] = {"url": "http://192.0.2.5:8080"}
        svc = self.service()
        self.detect(svc, {"qbit": {"save_paths": ["/data/movies"], "proposal": {"/data": "/host/media/torrents"},
                                   "set": {}}})
        v = S.settings_view(svc)
        html = S.render_config_tab("integrations", v, "password")
        self.assertIn("These look like the same folder: use <code>/data = /host/media/torrents</code>?", html)
        self.assertRegex(html, r"<textarea name='path_map'[^>]*>/data = /host/media/torrents</textarea>")

    def test_a_set_mapping_is_never_replaced_and_a_wrong_one_is_said(self):
        self.cfg["qbit"] = {"url": "http://192.0.2.5:8080", "path_map": {"/data": "/nowhere-p3/torrents"}}
        svc = self.service()
        self.detect(svc, {"qbit": {"save_paths": ["/data/movies"], "proposal": {"/data": "/host/media/torrents"},
                                   "set": {}}})
        html = S.render_config_tab("integrations", S.settings_view(svc), "password")
        self.assertNotIn("These look like the same folder", html)
        self.assertNotIn("/host/media/torrents", html)
        self.assertIn("looks wrong: this container can&#x27;t see it", html.replace("&#39;", "&#x27;"))

    def test_plex_folders_from_its_libraries_and_the_arrs_root_folders(self):
        self.cfg["plex"] = {"url": "http://192.0.2.6:32400", "token_env": "PLEX_TOKEN"}
        svc = self.service()
        self.plex_check(svc, ["/media/movies"], ["/library/media/movies"])
        sug = S.folder_suggestions(svc.state_dir, svc.cfg)
        self.assertEqual(sug["plex"]["map"], {"/media": "/library/media"})
        # folders that meet already need nothing
        self.plex_check(svc, ["/library/media/movies"], ["/library/media/movies"])
        self.assertNotIn("plex", S.folder_suggestions(svc.state_dir, svc.cfg))

    def test_plex_mapping_that_meets_no_root_folder_looks_wrong(self):
        self.assertEqual(S.folder_problems("plex", {"/media": "/elsewhere"}, ["/library/media/movies"]),
                         [("/media", "/elsewhere", "no Radarr or Sonarr root folder is in it or holds it")])
        self.assertEqual(S.folder_problems("plex", {"/media": "/library/media"}, ["/library/media/movies"]), [])

    def test_wizard_step5_names_the_suggestion_and_its_card(self):
        note = S.wiz_folder_note("qbit", {"url": "http://192.0.2.5:8080"},
                                 {"qbit": {"map": {"/data": "/host/media/torrents"}}})
        self.assertIn("/data = /host/media/torrents", note)
        self.assertIn("open=qbit#int-qbit", note)
        self.assertEqual(S.wiz_folder_note("qbit", {"url": "u", "path_map": {"/d": "/x"}},
                                           {"qbit": {"map": {"/data": "/y"}}}), "")

    def test_escaped(self):
        html = S.folder_hint_html("qbit", {"map": {"/d<x>": "/y'z"}, "from": "a<b"}, True, [], "q")
        self.assertNotIn("<x>", html)
        self.assertNotIn("a<b", html)


class Pools(C.ServiceBase):
    def test_safety_checks_list_pools_and_where_downloads_land(self):
        v = {"method": "local", "host_guards": S.host_guard_conf({}), "guard_state": {},
             "pools": [{"path": "/host/cache", "whole": True, "fs": "btrfs", "dev": "0:44"}],
             "dl_pool": {"here": "/host/cache/torrents", "pool": "/host/cache"}}
        html = S.render_host_guards_form(v)
        self.assertIn("Pools this container can see: <code>/host/cache</code>", html)
        self.assertIn("Downloads land on <code>/host/cache</code>", html)
        v["pools"], v["dl_pool"] = [], {}
        self.assertIn("This container sees no pool mounted yet", S.render_host_guards_form(v))

    def test_downloads_pool_from_the_detect_report(self):
        svc = self.service()
        os.makedirs(svc.state_dir, exist_ok=True)
        pool = os.path.join(self.tmp, "pool")
        os.makedirs(os.path.join(pool, "torrents", "movies"))
        I.wjson(os.path.join(svc.state_dir, T.FOLDER_DETECT_REPORT), {"clients": {"qbit": {
            "save_paths": ["/data/movies"], "proposal": {}, "set": {"/data": os.path.join(pool, "torrents")}}}})
        got = S.downloads_pool(svc, [{"path": pool, "dev": "x"}])
        self.assertEqual(got, {"here": os.path.join(pool, "torrents", "movies"), "pool": pool})
        self.assertEqual(S.downloads_pool(svc, [])["share"], True)


if __name__ == "__main__":
    unittest.main()
