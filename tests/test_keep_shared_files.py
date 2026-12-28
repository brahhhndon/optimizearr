"""1.2.1 (S4): Remove… on Queue and queue cleaning keep a torrent's files that sit in a Usenet folder, that a torrent
client this tool isn't told about may seed, or that another client reaches under a second path"""
import os
import shutil
import sys
import tempfile
import types
import unittest
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.dirname(HERE))
import _testenv  # noqa: E402,F401  each test starts clean (tests/_testenv.py)
import arrtool as T  # noqa: E402
import service as S  # noqa: E402

A, B = "a" * 40, "b" * 40
GOES = ""


class Qb:
    def __init__(self, *ts):
        self.ts = list(ts)

    sizes = (5,)                      # of the files it lists for any torrent: not the 9 of the film here

    def get(self, path, **kw):
        return {"app/version": "v5.1", "transfer/info": {"connection_status": "connected"}, "torrents/info": self.ts,
                "torrents/categories": {}, "transfer/speedLimitsMode": "0",
                "torrents/files": [{"name": "a", "size": z} for z in self.sizes]}.get(path, {})

    def preferences(self):
        return {}


class Arr:
    def __init__(self, *dcs, roots=()):
        self.dcs, self.roots = list(dcs), roots

    def get(self, path, **kw):
        if path == "/rootfolder":
            return [{"path": r} for r in self.roots] if self.roots is not None else None
        if isinstance(self.dcs[0] if self.dcs else None, Exception):
            raise self.dcs[0]
        return self.dcs if path == "/downloadclient" else []


def dc(name, impl="QBittorrent", host="qb", port=8080, **kw):
    return dict({"name": name, "implementation": impl, "enable": True, "protocol": "torrent",
                 "fields": [{"name": "host", "value": host}, {"name": "port", "value": port}]}, **kw)


def tor(h, path, **kw):
    folder, name = path.rsplit("/", 1)
    return dict({"hash": h, "name": name, "state": "stalledUP", "progress": 1.0, "private": False, "save_path": folder,
                 "content_path": path, "size": 9, "ratio": 9, "seeding_time": 9e9}, **kw)


class KeepSharedFiles(unittest.TestCase):
    def setUp(self):
        self.root = os.path.realpath(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.root, True)
        self.film = self.put("torrents/Film/a.mkv")

    def put(self, rel, text="x" * 9):
        p = os.path.join(self.root, rel)
        os.makedirs(os.path.dirname(p), exist_ok=True)
        with open(p, "w") as f:
            f.write(text)
        return p

    def both(self, conf, readers, arrs=None, client="qb"):
        """why Remove… keeps torrent A, asked the way the page and queue cleaning ask it (both must say the same)"""
        arrs = arrs or {"radarr": Arr(dc("qb"))}
        allc = {n: (a, "radarr", "5") for n, a in arrs.items()}
        m = types.SimpleNamespace(c=conf, state_dir=self.root)
        real = T.qbit_snapshot
        q = {"id": 1, "downloadId": A.upper(), "protocol": "torrent", "downloadClient": client}
        one = {"radarr": allc["radarr"]}                      # Remove… connects to the one library it was pressed for
        with mock.patch.object(T, "qbit_snapshot", lambda mo, cl: real(mo, cl, readers=readers)), \
                mock.patch.object(T, "every_arr_client", lambda mo, cl, **k: None if "down" in arrs else allc), \
                mock.patch.object(T, "queue_id_owners", lambda mo, cl, **k: {A: {"radarr"}}):
            _torrent, keep, goes = T.queue_remove_keep(m, one, q, "radarr")
            snap = T.qbit_snapshot(m, one)
            why = T.torrent_keep_reason("i", snap["torrents"][A], snap, {"private_indexers": {}, "queue_owners": {A: {"radarr"}}},
                                        dict, "radarr", client)
        self.assertEqual((goes, why), (not keep, keep))
        row = {"queue_id": 1, "category": "stalled", "protocol": "torrent", "indexer": "i", "client": client,
               "keep_in_client": why}
        path = T.queue_delete_path(row, dict(T.QUEUE_CLEAN_DEFAULTS, remove_from_client=True), {client: True})
        self.assertIn(f"removeFromClient={'true' if goes else 'false'}", path)
        if keep:
            self.assertIn("blocklist=false", path)                   # Remove Failed would delete the files all the same
        return keep

    def one(self, **kw):
        return dict({"qbit": {"url": "http://qb:8080", "path_map": {"/data": self.root}}}, **kw)

    def two(self, second):
        return {"qbit": [{"name": "qbit", "url": "http://qb:8080", "path_map": {"/data": self.root}},
                         {"name": "qbit2", "url": "http://qb2:8080", "path_map": second}]}

    def test_a_torrent_of_its_own_still_goes(self):
        self.assertEqual(self.both(self.one(), {"qbit": Qb(tor(A, "/data/torrents/Film"))}), GOES)

    # ------------------------------------------------------------- 1. a Usenet folder
    def test_files_in_a_usenet_folder_stay(self):
        self.put("usenet/complete/Rel/a.mkv")
        self.put("UseNet2/USENET/Rel/a.mkv")
        self.put("nzbdone/Rel/a.mkv")
        os.symlink(os.path.join(self.root, "usenet", "complete"), os.path.join(self.root, "torrents", "link"))
        os.symlink(os.path.join(self.root, "nzbdone"), os.path.join(self.root, "torrents", "link2"))
        sab = {"sab": {"url": "http://s", "path_map": {"/s": os.path.join(self.root, "nzbdone")}}}
        for path, more in (("usenet/complete/Rel", {}), ("UseNet2/USENET/Rel", {}), ("nzbdone/Rel", sab),
                           ("torrents/link/Rel", {}), ("torrents/link2/Rel", sab), ("nzbdone", sab)):
            with self.subTest(path=path):
                self.assertEqual(self.both(self.one(**more), {"qbit": Qb(tor(A, "/data/" + path))}),
                                 "its files are in a Usenet folder")

    def test_the_clients_own_name_for_a_usenet_folder_counts(self):
        """path_map gives the folder another name here: the client's own path still says what it is"""
        conf = {"qbit": {"url": "http://qb:8080", "path_map": {"/data/usenet": os.path.join(self.root, "torrents")}}}
        self.assertEqual(self.both(conf, {"qbit": Qb(tor(A, "/data/usenet/Film"))}), "its files are in a Usenet folder")

    def test_a_payload_that_holds_or_links_a_usenet_folder_stays(self):
        self.put("torrents/Pack/usenet/b.mkv")
        self.put("usenet/complete/Rel/a.mkv")
        self.put("torrents/Linked/a.mkv")
        os.symlink(os.path.join(self.root, "usenet", "complete", "Rel"), os.path.join(self.root, "torrents", "Linked", "sub"))
        for name in ("Pack", "Linked"):
            with self.subTest(name=name):
                self.assertEqual(self.both(self.one(), {"qbit": Qb(tor(A, "/data/torrents/" + name))}),
                                 "some of its files are in a Usenet folder")

    def test_a_payload_around_a_usenet_clients_folder_stays(self):
        self.put("torrents/Box/nzbdone/a.mkv")
        sab = {"sab": {"url": "http://s", "path_map": {"/s": os.path.join(self.root, "torrents", "Box", "nzbdone")}}}
        self.assertEqual(self.both(self.one(**sab), {"qbit": Qb(tor(A, "/data/torrents/Box"))}),
                         "its files are in a Usenet folder")

    def test_one_share_for_both_clients_keeps_only_the_usenet_folder(self):
        """sab.path_map and qbit.path_map both name the whole share, with the Usenet folder beside the torrents: only that
        folder is refused. A setting that covers the torrents with no Usenet folder apart from them is the client's own"""
        sab = {"sab": {"url": "http://s", "path_map": {"/data": self.root}}}
        ask = lambda path, **kw: self.both(self.one(**sab, **kw), {"qbit": Qb(tor(A, "/data/" + path))})   # noqa: E731
        why = ask("torrents/Film")
        self.assertIn("in a Usenet folder, because the Folders setting of SABnzbd or NZBGet covers it", why)
        self.assertIn("client's own download folder (Settings → Integrations)", why)
        self.put("usenet/complete/Rel/a.mkv")
        self.assertEqual(ask("torrents/Film"), GOES)
        self.assertEqual(ask("usenet/complete/Rel"), "its files are in a Usenet folder")
        os.rename(os.path.join(self.root, "usenet"), os.path.join(self.root, "nzb"))     # another name: SABnzbd says which
        self.assertNotEqual(ask("torrents/Film"), GOES)
        T.write_json_atomic(os.path.join(self.root, "usenet-audit.json"), {"settings": {"complete_dir": "/data/nzb/complete"}})
        self.assertEqual(ask("torrents/Film"), GOES)
        self.assertEqual(ask("nzb/complete/Rel"), "its files are in a Usenet folder")
        T.write_json_atomic(os.path.join(self.root, "usenet-audit.json"), {"settings": {"complete_dir": "/data"}})
        os.makedirs(os.path.join(self.root, "usenet"))                 # whatever lies in it: SABnzbd saves right there
        self.assertNotEqual(ask("torrents/Film"), GOES)

    def test_one_rule_for_the_usenet_clients_folders(self):
        """usenet_place, which Delete this copy… asks too: a client's folder stays its own when a storage folder is that
        folder or lies in it"""
        for d in ("complete/sub", "share/media/movies", "share/usenet/complete", "deep/data/usenet", "deep/data/media"):
            os.makedirs(os.path.join(self.root, d))
        at = lambda *x: os.path.join(self.root, *x)                     # noqa: E731
        os.symlink(at("complete"), at("link"))
        plain, setting = "in a Usenet folder", "because the Folders setting"
        for sab, folders, path, want in (
                ("complete", ["complete"], "complete/f.mkv", setting), ("complete", ["complete/sub"], "complete/sub/f.mkv", setting),
                ("complete", ["share"], "complete/f.mkv", plain), ("complete", [], "complete/f.mkv", plain),
                ("complete", ["share"], "link/f.mkv", plain), ("link", ["share"], "complete/f.mkv", plain),
                ("share", ["share"], "share/media/movies/f.mkv", ""), ("share", ["share/media"], "share/media/movies/f.mkv", ""),
                ("share", ["share"], "share/usenet/complete/f.mkv", plain), ("deep", ["deep/data"], "deep/data/media/f.mkv", ""),
                ("share", ["share", "complete"], "complete/f.mkv", "")):
            m = types.SimpleNamespace(c={"sab": {"url": "http://s", "path_map": {"/s": at(sab)}}}, state_dir=self.root)
            got = T.usenet_place(m, [at(path)], [at(x) for x in folders])
            with self.subTest(sab=sab, folders=folders, path=path):
                self.assertEqual(got, want) if want != setting else self.assertIn(want, got)

    def test_nzbget_on_the_whole_share_keeps_its_torrents_and_says_why(self):
        """1.2.8 (106): a folder named usenet beside the torrents says nothing about where NZBGet saves, and NZBGet doesn't tell"""
        os.makedirs(os.path.join(self.root, "usenet"))
        self.put("nzbget/completed/Rel/a.mkv")
        nz = lambda at: {"nzbget": {"url": "http://n", "path_map": {"/data": os.path.join(self.root, at)}}}       # noqa: E731
        ask = lambda path, more: self.both(self.one(**more), {"qbit": Qb(tor(A, "/data/" + path))})             # noqa: E731
        for path in ("nzbget/completed/Rel", "torrents/Film"):
            why = ask(path, nz("."))
            self.assertIn("the Folders setting of NZBGet covers it and NZBGet doesn't tell where", why)
            self.assertIn("Set that to NZBGet's own download folder (Settings → Integrations)", why)
        T.write_json_atomic(os.path.join(self.root, "usenet-audit.json"), {"settings": {"complete_dir": "/data/usenet"}})
        self.assertIn("NZBGet doesn't tell", ask("torrents/Film", nz(".")))                 # an old SABnzbd's word is no word of NZBGet
        # its own folder set: only that one counts
        self.assertEqual(ask("torrents/Film", nz("nzbget")), GOES)
        self.assertEqual(ask("nzbget/completed/Rel", nz("nzbget")), "its files are in a Usenet folder")
        # SABnzbd there has told, so nothing changes for it
        self.assertEqual(ask("torrents/Film", {"sab": nz(".")["nzbget"]}), GOES)

    def test_the_snapshot_names_the_folders_and_the_saved_sizes(self):
        """two merged lines (1.2.7's saved sizes and 1.2.8's 106): the readers fall back in silence when one is missing"""
        m = types.SimpleNamespace(c=self.one(nzbget={"url": "http://n", "path_map": {"/data": self.root}}), state_dir=self.root)
        snap = T.qbit_snapshot(m, {}, readers={"qbit": Qb(tor(A, "/data/torrents/Film"))})
        self.assertEqual(snap["away_sizes"](), os.path.join(self.root, T.AWAY_SIZES))
        self.assertTrue(snap["usenet_untold"])

    def test_two_usenet_clients_on_one_share_keep_both_folders(self):
        """SABnzbd's folder, found by its name or its own word, says nothing about where NZBGet (or a second server) saves"""
        for d in ("usenet/complete", "nzbget/completed", "torrents"):
            os.makedirs(os.path.join(self.root, d), exist_ok=True)
        share, own = {"url": "http://s", "path_map": {"/data": self.root}}, {"url": "http://n", "path_map": {
            "/data/nzbget": os.path.join(self.root, "nzbget")}}
        for label, conf, goes in (("both on the share", {"sab": share, "nzbget": share}, False),
                                  ("two servers", {"sab": [share, dict(share, url="http://s2")]}, False),
                                  ("NZBGet has its own", {"sab": share, "nzbget": own}, True)):
            m = types.SimpleNamespace(c=conf, state_dir=self.root)
            for known in (False, True):
                if known:
                    T.write_json_atomic(os.path.join(self.root, "usenet-audit.json"), {"settings": {"complete_dir": "/data/usenet"}})
                with self.subTest(label=label, known=known):
                    self.assertTrue(T.usenet_place(m, [os.path.join(self.root, "nzbget/completed/f.mkv")], [self.root]))
                    got = T.usenet_place(m, [os.path.join(self.root, "torrents/f.mkv")], [self.root])
                    self.assertEqual(got, "") if goes else self.assertIn("client's own download folder", got)
            os.remove(os.path.join(self.root, "usenet-audit.json"))
        why = self.both(self.one(sab=share, nzbget=share), {"qbit": Qb(tor(A, "/data/nzbget/completed/Rel"))})
        self.assertIn("in a Usenet folder", why)

    def test_the_category_change_leaves_a_usenet_folder_alone(self):
        self.put("usenet/complete/Rel/a.mkv")
        m = types.SimpleNamespace(c=self.one(), state_dir=self.root)
        snap = T.qbit_snapshot(m, {}, readers={"qbit": Qb(tor(A, "/data/usenet/complete/Rel", auto_tmm=False))})
        with mock.patch.object(T, "every_arr_client", lambda mo, cl, **k: {}):
            self.assertEqual(T.category_move_block(snap["torrents"][A], snap, "done"), "its files are in a Usenet folder")

    def test_a_torrent_in_a_usenet_folder_that_links_to_these_files_keeps_them(self):
        os.makedirs(os.path.join(self.root, "usenet", "seed", "B"))
        os.symlink(self.film, os.path.join(self.root, "usenet", "seed", "B", "z.mkv"))
        why = self.both(self.one(), {"qbit": Qb(tor(A, "/data/torrents/Film"), tor(B, "/data/usenet/seed/B"))})
        self.assertEqual(why, "cross-seeded: symlinked from B")

    def test_a_torrent_in_a_usenet_folder_that_cant_be_read_keeps_the_others(self):
        """1.2.6: it may link to these files, and nothing here can tell"""
        both = {"qbit": Qb(tor(A, "/data/torrents/Film"), tor(B, "/data/usenet/seed/B"))}
        untold = "cross-seed check incomplete (a torrent's folder under a usenet folder could not be read)"
        self.assertEqual(self.both(self.one(), both), untold)                     # the folder isn't here (not mounted)
        b = os.path.join(self.root, "usenet", "seed", "B")
        os.makedirs(b)
        self.assertEqual(self.both(self.one(), both), GOES)                       # read, and no link in it
        os.remove(os.path.join(self.root, T.AWAY_SIZES))                          # it remembers the sizes of a hash
        with mock.patch.object(Qb, "sizes", (5, 9)):                              # 1.2.7: empty, and its file could be this one
            self.assertIn("the files of B are missing here", self.both(self.one(), both))
        real = os.scandir

        def denied(p="."):
            if str(p) == b:
                raise PermissionError(13, "denied", b)
            return real(p)
        with mock.patch.object(os, "scandir", denied):
            self.assertEqual(self.both(self.one(), both), untold)
        os.remove(os.path.join(self.root, T.AWAY_SIZES))
        os.rmdir(b)
        self.assertEqual(self.both(self.one(), both), GOES)                       # its files are gone: no link either
        self.put("usenet/seed/B")                                                 # one file
        self.assertEqual(self.both(self.one(), both), GOES)

    def test_a_windows_clients_usenet_folder_counts(self):
        """C:\\usenet\\complete under a path_map that gives the folder another name here"""
        win = "C:\\usenet\\complete"
        conf = {"qbit": {"url": "http://qb:8080", "path_map": {win + "\\Film": self.root + "/torrents/Film"}}}
        t = dict(tor(A, "/x/Film"), save_path=win, content_path=win + "\\Film")
        self.assertEqual(self.both(conf, {"qbit": Qb(t)}), "its files are in a Usenet folder")

    # ------------------------------------------------------------- the library itself
    LIB = "it is in (or holds) an app's root folder: library files are never deleted with a torrent"

    def test_a_torrent_saved_in_the_library_stays(self):
        """1.2.1: the title's only file would go with it"""
        self.put("media/movies/Film/a.mkv")
        self.put("music/Album/a.flac")
        store = {"storage": {"path_map": {"/tv": os.path.join(self.root, "media")}}}
        film, radarr = "/data/media/movies/Film", {"radarr": Arr(dc("qb"), roots=["/data/media/movies/"])}
        for label, path, arrs, more in (
                ("the same path in the app", film, radarr, {}),
                ("the folder itself", "/data/media/movies", radarr, {}),
                ("a torrent that holds the library", "/data/media", radarr, {}),
                ("a path_map that ends below the app's folder", film, radarr, {"qbit": {
                    "url": "http://qb:8080", "path_map": {film: os.path.join(self.root, "media", "movies", "Film")}}}),
                ("holds it, through storage.path_map", "/data/media", {"radarr": Arr(dc("qb"), roots=["/tv/movies"])}, store),
                ("through storage.path_map", film, {"radarr": Arr(dc("qb"), roots=["/tv/movies"])}, store),
                ("another library's folder", "/data/music/Album",
                 {"radarr": Arr(dc("qb")), "lidarr": Arr(dc("qb"), roots=["/data/music"])}, {}),
                ("reached by a symlink", "/data/torrents/lib/Film", {"radarr": Arr(dc("qb"), roots=["/tv/movies"])}, store)):
            if "/lib/" in path:
                os.symlink(os.path.join(self.root, "media", "movies"), os.path.join(self.root, "torrents", "lib"))
            with self.subTest(label=label):
                self.assertEqual(self.both(self.one(**more), {"qbit": Qb(tor(A, path))}, arrs), self.LIB)
        mine = {"qbit": Qb(tor(A, "/data/torrents/Film"))}
        for roots in (["/data/media/movies"], ["/data/tor"], ["/elsewhere"], [None, ""]):
            self.assertEqual(self.both(self.one(**store), mine, {"radarr": Arr(dc("qb"), roots=roots)}), GOES, roots)
        self.assertIn("radarr's root folders couldn't be read", self.both(self.one(), mine, {"radarr": Arr(dc("qb"), roots=None)}))

    def test_undo_this_search_run_asks_for_the_library_too(self):
        self.put("media/movies/Film/a.mkv")
        m = types.SimpleNamespace(c=self.one(), state_dir=self.root)
        allc = {"radarr": (Arr(dc("qb"), roots=["/data/media/movies"]), "radarr", "5")}
        real, q = T.qbit_snapshot, {"downloadId": A, "protocol": "torrent", "downloadClient": "qb"}
        readers = {"qbit": Qb(tor(A, "/data/media/movies/Film"))}
        with mock.patch.object(T, "qbit_snapshot", lambda mo, cl: real(mo, cl, readers=readers)), \
                mock.patch.object(T, "every_arr_client", lambda mo, cl, **k: allc), \
                mock.patch.object(T, "queue_id_owners", lambda mo, cl, **k: {}):
            self.assertEqual(T.queue_remove_keep(m, allc, q, "radarr", partial=False)[1], self.LIB)

    def test_the_library_mounted_at_a_second_path_is_the_library(self):
        self.put("torrents/movies/Film/a.mkv")
        t = self.twin()
        a, b = self.stat_as(t)
        store = {"storage": {"path_map": {"/tv": t}}}
        with a, b:
            self.assertEqual(self.both(self.one(**store), {"qbit": Qb(tor(A, "/data/torrents/movies/Film"))},
                                       {"radarr": Arr(dc("qb"), roots=["/tv/torrents/movies"])}), self.LIB)

    # ------------------------------------------------------------- what the pages say
    def test_the_pages_say_what_to_do_about_a_client_they_cannot_match(self):
        two = "radarr reaches qBittorrent at qb2:8080, Optimizearr at qb:8080"
        new = "radarr's download client 'tr' isn't set up in Optimizearr"
        tail = ", so a cross-seed can't be ruled out"
        self.assertEqual(S.untold_client_help(two + tail)[0], two)
        self.assertIn("use the same address in Radarr, Sonarr and Optimizearr", S.untold_client_help(two + tail)[1])
        self.assertIn("Set it up under Integrations", S.untold_client_help(new + tail)[1])
        self.assertEqual(S.untold_client_help("private torrent"), ("", ""))
        row = {"instance": "radarr", "app": "radarr", "category": "stalled", "title": "M", "protocol": "torrent", "act": True,
               "detail": "d", "keep_in_client": two + tail}
        rep = {"at": T.now().isoformat(), "applied": False, "rows": [dict(row, queue_id=i, downloadId=f"D{i}") for i in (1, 2)]}
        page = S.render_queue(rep, None, "")
        self.assertEqual(page.count("If that is one qBittorrent, use the same address"), 1)          # once, not on each row
        self.assertIn(two, page)
        page = S.render_queue(dict(rep, rows=[dict(row, queue_id=1, downloadId="D1", keep_in_client="private torrent")]), None, "")
        self.assertNotIn("Torrents stay in their client", page)
        help_ = S.untold_client_help(self.LIB)[1]
        self.assertIn("correct the root folder in Radarr or Sonarr", help_)
        page = S.render_queue(dict(rep, rows=[dict(row, queue_id=i, downloadId=f"D{i}", keep_in_client=self.LIB) for i in (1, 2)]),
                              None, "")
        self.assertEqual(page.count("correct the root folder in Radarr or Sonarr"), 1)
        self.assertIn(f"href='{S.FOLDERS_HREF}'>Folders", page)
        self.assertNotIn("Another torrent there may use", page)

    # ------------------------------------------------------------- 2. a client this tool isn't told about
    def test_a_client_only_the_apps_name_keeps_the_files(self):
        mine = {"qbit": Qb(tor(A, "/data/torrents/Film"))}
        qb = dc("qb")
        for label, arrs, client, says in (
                ("another kind", {"radarr": Arr(qb, dc("tr", "Transmission", "tr", 9091))}, "qb", "'tr' isn't set up"),
                ("no reader for it", {"radarr": Arr(qb, dc("ut", "UTorrent", "ut", 80))}, "qb", "'ut' isn't set up"),
                ("turned off there", {"radarr": Arr(qb, dc("old", "Deluge", "de", 8112, enable=False))}, "qb", "'old' isn't"),
                ("a second qBittorrent", {"radarr": Arr(qb, dc("qb2", host="qb2"))}, "qb", "radarr reaches qBittorrent at qb2:8080, Optimizearr at qb:8080"),
                ("the record is that one's", {"radarr": Arr(qb, dc("qb2", host="qb2"))}, "qb2", "radarr reaches qBittorrent at qb2:8080,"),
                ("another port", {"radarr": Arr(qb, dc("qb2", port=8081))}, "qb", "radarr reaches qBittorrent at qb:8081, Optimizearr at qb:8080"),
                ("only another library", {"radarr": Arr(qb), "sonarr": Arr(qb, dc("tr", "Transmission"))}, "qb",
                 "sonarr's download client 'tr' isn't"),
                ("no protocol given", {"radarr": Arr(qb, dc("x", "NewThing", protocol=None))}, "qb", "'x' isn't set up")):
            with self.subTest(label=label):
                why = self.both(self.one(), mine, arrs, client)
                self.assertIn(says, why)
                self.assertTrue(why.endswith(", so a cross-seed can't be ruled out"), why)
                self.assertTrue(S.keep_in_client_words(why).startswith(
                    "can't check whether another torrent shares its files ("), why)

    def test_a_list_that_cannot_be_read_keeps_the_files(self):
        mine = {"qbit": Qb(tor(A, "/data/torrents/Film"))}
        for arrs in ({"radarr": Arr(dc("qb")), "sonarr": Arr(OSError("down"))}, {"radarr": Arr(dc("qb")), "down": Arr()}):
            self.assertIn("list of download clients couldn't be read", self.both(self.one(), mine, arrs))

    def test_the_clients_it_knows_change_nothing(self):
        mine = {"qbit": Qb(tor(A, "/data/torrents/Film"))}
        sab = dc("sab", "Sabnzbd", "sab", 8085, protocol="usenet")
        for label, conf, arrs in (
                ("the same address in both libraries, and Usenet", self.one(),
                 {"radarr": Arr(dc("qb"), sab), "sonarr": Arr(dc("other name"), dict(sab, protocol=None))}),
                ("one address, written another way here", {"qbit": dict(self.one()["qbit"], url="http://10.0.0.5:18080")},
                 {"radarr": Arr(dc("qb")), "sonarr": Arr(dc("qb"))}),
                ("no list at all", self.one(), {"radarr": Arr()})):
            with self.subTest(label=label):
                self.assertEqual(self.both(conf, mine, arrs), GOES)
        both = {"qbit": Qb(tor(A, "/data/torrents/Film")), "qbit2": Qb()}
        self.assertEqual(self.both(self.two({"/x": self.root}), both, {"radarr": Arr(dc("qb"), dc("qb2", host="QB2"))}), GOES)

    def test_the_apps_are_asked_once_and_last(self):
        asked = []
        snap = T.qbit_snapshot(types.SimpleNamespace(c=self.one(), state_dir=self.root), {},
                               readers={"qbit": Qb(tor(A, "/data/torrents/Film"), tor(B, "/data/torrents"))})
        snap["untold"], snap["library_roots"] = lambda: asked.append(1) or [], lambda: asked.append(2) or (set(), set())
        self.assertIn("cross-seeded", T.removal_shared_reason(snap["torrents"][A], snap))
        self.assertEqual(asked, [])
        del snap["torrents"][B], snap["_xseed"]
        self.assertEqual([T.removal_shared_reason(snap["torrents"][A], snap) for _ in range(3)], [""] * 3)
        self.assertEqual(asked, [1, 2])

    # ------------------------------------------------------------- 3. one folder under two paths
    def stat_as(self, twin, dev=None):
        """os.stat and os.lstat as a second mount of self.root at `twin` answers: the same inodes, or another file
        system's (dev) with its own"""
        real, lreal = os.stat, os.lstat

        def through(f):
            def ask(p, *a, **kw):
                s = f(p, *a, **kw)
                if dev and isinstance(p, str) and (p + "/").startswith(twin + "/"):
                    return types.SimpleNamespace(st_mode=s.st_mode, st_nlink=s.st_nlink, st_size=s.st_size,
                                                 st_mtime_ns=s.st_mtime_ns, st_mtime=s.st_mtime, st_dev=dev, st_ino=s.st_ino + 7)
                if isinstance(p, str) and (p + "/").startswith(twin + "/"):
                    return f(self.root + p[len(twin):], *a, **kw)
                return s
            return ask
        return mock.patch.object(os, "stat", through(real)), mock.patch.object(os, "lstat", through(lreal))

    def twin(self):
        t = os.path.realpath(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, t, True)
        shutil.copytree(os.path.join(self.root, "torrents"), os.path.join(t, "torrents"))    # copy2: the same times
        return t

    def test_one_folder_mounted_at_two_paths_is_one_folder(self):
        arrs = {"radarr": Arr(dc("qb"), dc("qb2", host="qb2"))}
        for mine, theirs in (("Film", "Film"), ("Film", "Film/a.mkv"), ("Film/a.mkv", "Film")):
            t = self.twin()
            readers = {"qbit": Qb(tor(A, "/data/torrents/" + mine)), "qbit2": Qb(tor(B, "/x/torrents/" + theirs))}
            a, b = self.stat_as(t)
            with self.subTest(mine=mine, theirs=theirs), a, b:
                self.assertIn("the same files here", self.both(self.two({"/x": t}), readers, arrs))

    def test_two_file_systems_over_one_folder(self):
        """/mnt/user and /mnt/cache on Unraid: other inodes, but the same names, sizes and times"""
        t = self.twin()
        arrs = {"radarr": Arr(dc("qb"), dc("qb2", host="qb2"))}
        readers = {"qbit": Qb(tor(A, "/data/torrents/Film")), "qbit2": Qb(tor(B, "/x/torrents/Film"))}
        a, b = self.stat_as(t, dev=99)
        with a, b:
            self.assertIn("the same files here", self.both(self.two({"/x": t}), readers, arrs))
            with open(os.path.join(t, "torrents", "Film", "a.mkv"), "w") as f:
                f.write("another film of the same name")
            self.assertEqual(self.both(self.two({"/x": t}), readers, arrs), GOES)

    def test_a_copy_of_its_own_on_the_same_disk_is_not_the_same_files(self):
        t = self.twin()
        readers = {"qbit": Qb(tor(A, "/data/torrents/Film")), "qbit2": Qb(tor(B, "/x/torrents/Film"))}
        self.assertEqual(self.both(self.two({"/x": t}), readers, {"radarr": Arr(dc("qb"), dc("qb2", host="qb2"))}), GOES)


if __name__ == "__main__":
    unittest.main()
