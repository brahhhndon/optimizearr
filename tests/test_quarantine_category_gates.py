"""Three gates: qBittorrent Remove with files into the quarantine (torrent removed only, files moved, Undo moves them
back), a kept torrent moved to its download client's post-import category (changeCategory=true, its own binding), and
Refresh in Jellyfin/Emby for one item (one fixed POST /Items/{id}/Refresh). Offline: fakes and temp folders.
Run: python3 -m unittest discover -s tests -v"""
import argparse, contextlib, io, json, os, sys, unittest
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.dirname(HERE))
import _testenv  # noqa: E402,F401  each test starts clean (tests/_testenv.py)
import arrtool as T  # noqa: E402
import service as S  # noqa: E402
import test_media_servers as MS  # noqa: E402
import test_dl_writes as W  # noqa: E402
import test_qbit_writes as QW  # noqa: E402

H1, H2 = QW.H1, QW.H2


# ----------------------------------------------------------------------------------- item 39: Remove with files
class RemoveToQuarantine(QW.Act):
    def setUp(self):
        super().setUp()
        self.m.c["quarantine"] = {"enabled": True, "roots": [self.tmp]}

    def move_folder(self, name):
        d = os.path.join(self.tdir, name)
        os.makedirs(os.path.join(d, "Subs"))
        for f in ("movie.mkv", os.path.join("Subs", "en.srt")):
            with open(os.path.join(d, f), "w") as fh:
                fh.write("x" * 50)
        self.fake.files[H1] = [{"name": f"{name}/{f}", "size": 50, "progress": 1, "priority": 1}
                               for f in ("movie.mkv", "Subs/en.srt")]
        return d

    def in_quarantine(self):
        return sorted(f for _, _, fs in os.walk(os.path.join(self.tmp, T.QUARANTINE_DIR)) for f in fs)

    def test_only_the_torrents_own_files_move(self):
        # a torrent with no top folder: its content path is the save folder, with someone else's files in it
        d = self.move_folder("T aaaa")
        self.fake.files[H1] = [{"name": "movie.mkv", "size": 50, "progress": 1, "priority": 1},
                               {"name": "skipped.nfo", "size": 5, "progress": 0, "priority": 0}]
        self.act("qbit-remove-done-files", H1, self.snap(QW.tor(H1)), understood=True)
        self.assertEqual(self.in_quarantine(), ["movie.mkv"])
        self.assertTrue(os.path.isfile(os.path.join(d, "Subs", "en.srt")))

    def test_a_list_that_doesnt_match_or_cant_be_read_keeps_the_files(self):
        d = self.move_folder("T aaaa")
        for files in ([], [{"name": "T aaaa/other.mkv", "size": 50, "progress": 1, "priority": 1}],
                      [{"name": "../movie.mkv", "size": 50, "progress": 1, "priority": 1}]):
            self.fake.files[H1] = files
            self.act("qbit-remove-done-files", H1, self.snap(QW.tor(H1)), preview=True)
            row = self.out[-1]["preview"]["rows"][0]
            self.assertEqual((row["ok"], row["delete_files"], row["quarantine_files"]), (True, False, 0), files)
        self.assertTrue(os.path.isfile(os.path.join(d, "movie.mkv")))

    def test_one_file_in_a_folder(self):
        # qBittorrent's content path of a one-file torrent is the file itself, folder or not
        self.move_folder("T aaaa")
        self.fake.files[H1] = self.fake.files[H1][:1]
        self.act("qbit-remove-done-files", H1, self.snap(QW.tor(H1, content_path="/data/torrents/T aaaa/movie.mkv")),
                 understood=True)
        self.assertEqual(self.in_quarantine(), ["movie.mkv"])

    def test_torrent_only_then_files_to_the_quarantine_and_undo(self):
        d = self.move_folder("T aaaa")
        snap = self.snap(QW.tor(H1))
        self.act("qbit-remove-done-files", H1, snap, preview=True)
        p = self.out[-1]["preview"]
        self.assertTrue(p["quarantine"])
        self.assertEqual(p["rows"][0]["quarantine_files"], 2)
        self.assertNotIn("quarantine", p["rows"][0])               # the rows' paths stay off the page
        self.assertEqual(self.fake.posts, [])
        with self.assertRaises(T.Abort):                            # still the danger confirm's tick box
            self.act("qbit-remove-done-files", H1, snap)
        self.act("qbit-remove-done-files", H1, snap, understood=True)
        self.assertEqual([(x[0], x[1]) for x in self.fake.posts], [("torrents/delete",
                                                                     {"hashes": H1, "deleteFiles": "false"})])
        self.assertFalse(os.path.exists(os.path.join(d, "movie.mkv")))
        qdir = os.path.join(self.tmp, T.QUARANTINE_DIR)
        moved = [os.path.join(r, f) for r, _, fs in os.walk(qdir) for f in fs]
        self.assertEqual(sorted(os.path.basename(x) for x in moved), ["en.srt", "movie.mkv"])
        msg = self.out[-1]["message"]
        batch = next(w for w in msg.replace(",", " ").split() if w.startswith("qr"))
        self.assertIn("can't come back", msg)
        j = self.journal()
        self.assertEqual([r["phase"] for r in j if "quarantine" in r], ["attempt", "ok"] * 2)
        self.assertEqual([r["phase"] for r in j if "quarantine" not in r], ["attempt", "ok"])
        args = argparse.Namespace(do="quarantine-undo", target=batch, preview=False, understood=False)
        T.act_quarantine(self.m, args, self.jpath, lambda **r: self.out.append(r))
        self.assertTrue(os.path.isfile(os.path.join(d, "movie.mkv")))
        self.assertTrue(os.path.isfile(os.path.join(d, "Subs", "en.srt")))

    def test_an_unclear_remove_says_its_files_were_not_moved(self):
        d = self.move_folder("T aaaa")
        self.fake.fail_write = 504
        self.act("qbit-remove-done-files", H1, self.snap(QW.tor(H1)), understood=True)
        self.assertIn("may or may not have been removed: look in qBittorrent. Its files were not moved to the quarantine; "
                      "0 torrents not sent", self.out[-1]["message"])
        self.assertEqual(self.in_quarantine(), [])
        self.assertTrue(os.path.isfile(os.path.join(d, "movie.mkv")))

    def test_a_file_that_cant_move_keeps_all_files(self):
        self.move_folder("T aaaa")
        os.symlink("/nowhere", os.path.join(self.tdir, "T aaaa", "link.nfo"))    # a symlink is never moved
        snap = self.snap(QW.tor(H1))
        self.act("qbit-remove-done-files", H1, snap, understood=True)
        self.assertEqual(self.fake.posts[0][1]["deleteFiles"], "false")
        self.assertTrue(os.path.isfile(os.path.join(self.tdir, "T aaaa", "movie.mkv")))
        self.assertFalse(os.path.exists(os.path.join(self.tmp, T.QUARANTINE_DIR)))

    def test_refs_unreadable_keeps_the_files(self):
        self.move_folder("T aaaa")
        snap = self.snap(QW.tor(H1))

        class Down:
            def get(self, path):
                if path.startswith("/queue"):
                    return {"records": [], "totalRecords": 0}
                raise RuntimeError("down")
        with mock.patch.object(T, "storage_read", side_effect=RuntimeError("down")):
            self.act("qbit-remove-done-files", H1, snap, understood=True)
        self.assertEqual(self.fake.posts[0][1]["deleteFiles"], "false")
        self.assertTrue(os.path.isfile(os.path.join(self.tdir, "T aaaa", "movie.mkv")))

    def test_false_or_quarantine_off_is_todays_delete(self):
        self.payload("T aaaa")
        for conf in ({"remove_files_to_quarantine": False}, {}):
            self.fake.posts.clear()
            self.m.c["qbit_writes"] = dict({"enabled": True, "max_per_confirm": 3}, **conf)
            if not conf:
                self.m.c["quarantine"]["enabled"] = False
            self.assertFalse(T.qbit_quarantine_mode(self.m))
            self.act("qbit-remove-done-files", H1, self.snap(QW.tor(H1)), preview=True)
            self.assertFalse(self.out[-1]["preview"]["quarantine"])
        self.act("qbit-remove-done-files", H1, self.snap(QW.tor(H1)), understood=True)
        self.assertEqual(self.fake.posts[0][1]["deleteFiles"], "true")

    def test_the_quarantine_turned_off_since_the_page_deletes_nothing(self):
        """1.2.8: the page said its files go to the quarantine; at the press they would be deleted for good"""
        d = self.move_folder("T aaaa")
        snap = self.snap(QW.tor(H1))
        self.act("qbit-remove-done-files", H1, snap, preview=True)
        keep = S.client_confirm_keep({"do": "qbit-remove-done-files"}, self.out[-1]["preview"])
        self.assertEqual(keep, "q")
        self.m.c["quarantine"]["enabled"] = False
        with self.assertRaises(T.Abort) as e:
            self.act("qbit-remove-done-files", H1, snap, understood=True, keep_files=keep)
        self.assertIn("that is off now, so they would be deleted: nothing was sent", str(e.exception))
        self.assertEqual(self.fake.posts, [])
        self.m.c["quarantine"]["enabled"] = True
        self.act("qbit-remove-done-files", H1, snap, understood=True, keep_files=keep)
        self.assertEqual(self.in_quarantine(), ["en.srt", "movie.mkv"])
        self.assertFalse(os.path.exists(os.path.join(d, "movie.mkv")))

    def test_a_client_whose_hashes_come_in_capitals(self):
        """1.2.8: rTorrent's. What the page said stays is kept whichever way the hash is written"""
        self.m.c["rtorrent"] = {"url": "http://rutorrent/RPC2", "writes": True}
        self.payload("T aaaa", link_to_lib=True)
        rt = W.FakeRt()
        cl = W.rt_client(rt)
        t = dict(W.row(H1, "rtorrent"), hash=cl._row({"hash": H1.upper()})["hash"])

        def snap():                     # read anew for the page and for each press, as the app does
            return dict(self.snap(dict(t)), clients={"rtorrent": cl}, torrent_roots=[self.tdir],
                        path_maps={"rtorrent": {"/data/torrents": self.tdir}})
        files = [{"name": "T aaaa", "size": 100, "progress": 1, "priority": 1}]
        with mock.patch.object(cl, "get", lambda path, **kw: files if path == "torrents/files" else []):
            self.act("qbit-remove-done-files", H1.upper(), snap(), preview=True)
            p = self.out[-1]["preview"]
            self.assertEqual([(r["ok"], r["delete_files"]) for r in p["rows"]], [(True, False)], p)
            p["rows"][0]["hash"] = p["rows"][0]["hash"].upper()
            f = {"do": "qbit-remove-done-files", "target": H1.upper()}
            target, keep = S.client_confirm_target(f, p), S.client_confirm_keep(f, p)
            self.assertEqual((target, keep), (H1.upper(), f"q,{H1[:12]}"))
            os.remove(os.path.join(self.lib, "T aaaa"))
            self.act("qbit-remove-done-files", target, snap(), understood=True, keep_files=keep)
            self.assertIn(T.QBIT_KEPT_AS_SAID, self.out[-1]["message"])
            self.assertEqual((rt.writes, self.in_quarantine()), ([("d.erase", (H1.upper(),))], []))
            self.act("qbit-remove-done-files", target, snap(), understood=True)            # without the page's word they would go
            self.assertEqual(self.in_quarantine(), ["T aaaa"], self.out[-1])

    def test_setting_checked(self):
        self.assertIn("remove_files_to_quarantine", T.QBIT_WRITES_DEFAULTS)
        errs = T.qbit_writes_conf_errors({"qbit_writes": {"remove_files_to_quarantine": "yes"}})
        self.assertTrue(any("remove_files_to_quarantine" in e for e in errs))
        self.assertTrue(T.qbit_quarantine_mode(self.m))            # unset: on with the quarantine


class RemoveToQuarantinePage(QW.Page):
    def test_banner_says_quarantine_and_no_torrent_undo(self):
        import subprocess
        self.start()
        self.setup_qbit()
        ck = self.set_password()

        def run(args, timeout):
            out = {"ok": True, "preview": {"quarantine": True, "rows": [
                {"hash": H1, "name": "Movie", "ok": True, "delete_files": True, "quarantine_files": 2,
                 "category": "radarr", "tracker": "t", "size": 4e9}]}}
            return subprocess.CompletedProcess(args, 0, json.dumps(out) + "\n", "")
        self.svc.act_runner = run
        page = self.req("POST", "/act", self.html(ck), {"do": "qbit-remove-done-files", "target": H1,
                                                        "back": "/fix?area=torrents"})[1].decode()
        self.assertIn("quarantine", page)
        self.assertIn("can't come back", page)
        self.assertIn("name=understood value=1 required", page)


for _c in (RemoveToQuarantine, RemoveToQuarantinePage):        # run only this file's own tests, not the base's
    for _k in [k for k in dir(_c) if k.startswith("test") and k not in vars(_c)]:
        setattr(_c, _k, None)


# ----------------------------------------------------------------------------------- item 40: post-import category
def dcs(cat="radarr", imported="radarr-imported", name="qBittorrent", app="radarr"):
    f = T.IMPORTED_CATEGORY_FIELD[app]
    return [{"name": name, "fields": [{"name": f[1], "value": cat}, {"name": f[0], "value": imported}]}]


class PostImportCategory(unittest.TestCase):
    KEEP = "/queue/7?removeFromClient=false&blocklist=false&skipRedownload=false&changeCategory=false"

    def test_read_from_the_download_client(self):
        self.assertEqual(T.post_import_categories(dcs(), "radarr"), {"qBittorrent": "radarr-imported"})
        self.assertEqual(T.post_import_categories(dcs(imported=""), "radarr"), {"qBittorrent": False})
        self.assertEqual(T.post_import_categories(dcs(imported="radarr"), "radarr"), {"qBittorrent": False})
        self.assertEqual(T.post_import_categories(dcs(app="sonarr", cat="tv", imported="tv-done"), "sonarr"),
                         {"qBittorrent": "tv-done"})
        self.assertIsNone(T.post_import_categories(dcs(), "lidarr"))
        self.assertIsNone(T.post_import_categories({"x": 1}, "radarr"))

    def test_used_only_for_a_kept_torrent_whose_client_has_one(self):
        cats = {"qBittorrent": "radarr-imported", "Other": False}
        row = {"protocol": "torrent", "keep_in_client": "private tracker", "client": "qBittorrent",
               "downloadId": "ABC"}
        ok = {"ok": True}
        with mock.patch.object(T, "category_move_block", lambda t, snap, target: ""):
            self.assertEqual(T.with_change_category(self.KEEP, dict(row), cats, ok), self.KEEP
                             .replace("changeCategory=false", "changeCategory=true"))
            for bad in ({"protocol": "usenet"}, {"keep_in_client": ""}, {"client": "Other"}, {"client": "Gone"}):
                self.assertEqual(T.with_change_category(self.KEEP, dict(row, **bad), cats, ok), self.KEEP)
            self.assertEqual(T.with_change_category(self.KEEP, dict(row), None, ok), self.KEEP)
            taken = self.KEEP.replace("removeFromClient=false", "removeFromClient=true")
            self.assertEqual(T.with_change_category(taken, dict(row), cats, ok), taken)   # never out of the client
            r = dict(row)
            self.assertEqual(T.with_change_category(self.KEEP, r, cats), self.KEEP)       # no snapshot: never
            self.assertIn("wasn't read", r["category_kept"])
        with mock.patch.object(T, "category_move_block", lambda t, snap, target: "cross-seeded"):
            r = dict(row)
            self.assertEqual(T.with_change_category(self.KEEP, r, cats, ok), self.KEEP)
            self.assertEqual(r["category_kept"], "category not changed: cross-seeded")

    def cli(self, proto="torrent"):
        c = T.Client("http://arr/api/v3", "k" * 32, "radarr", "radarr", False, retry_waits=[])
        c.sent = []
        c._send = lambda m, p, d: c.sent.append((m, p))
        self.qr = mock.patch.object(T, "queue_record", lambda cli, qid, *a: {"id": qid, "protocol": proto})
        self.qr.start()
        self.addCleanup(self.qr.stop)
        return c

    def test_gate_takes_only_the_bound_path_of_a_torrent(self):
        move = self.KEEP.replace("changeCategory=false", "changeCategory=true")
        c = self.cli()
        with self.assertRaises(T.Abort):
            c.delete(move)                                      # not bound
        c.queue_move_category = move
        c.delete(move)
        self.assertEqual(c.sent, [("DELETE", move)])
        other = move.replace("/queue/7", "/queue/8")
        with self.assertRaises(T.Abort):
            c.delete(other)                                     # another id
        c.queue_remove = other                                  # Remove…'s own binding never takes this shape
        c.safe_actions = True
        with self.assertRaises(T.Abort):
            c.delete(other)
        bad = move.replace("removeFromClient=false", "removeFromClient=true")
        c.queue_move_category = bad
        with self.assertRaises(T.Abort):
            c.delete(bad)                                       # out of the client is never a category move
        c = self.cli("usenet")
        c.queue_move_category = move
        with self.assertRaises(T.Abort):
            c.delete(move)                                      # never Usenet
        c = T.Client("http://arr/api/v3", "k" * 32, "radarr", "radarr", True, allow_queue_delete=True,
                     retry_waits=[])
        c._send = lambda m, p, d: None
        with mock.patch.object(T, "queue_record", lambda cli, qid, *a: {"id": qid, "protocol": "torrent"}):
            with self.assertRaises(T.Abort):
                c.delete(move)                                  # protected: only when bound
            c.queue_move_category = move
            c.delete(move)

    def test_setting(self):
        self.assertIs(T.QUEUE_CLEAN_DEFAULTS["change_category"], False)
        self.assertTrue(T.change_category_on(QW.model(queue_clean={"change_category": True})))
        self.assertFalse(T.change_category_on(QW.model()))


# ----------------------------------------------------------------------------------- item 47: Refresh in Jellyfin/Emby
class Refresh(MS.Base):
    def setUp(self):
        super().setUp()
        self.a = self.ms.movie(11, "Alpha", 100, MS.NOW - 9 * MS.DAY)
        self.ms.items["e" * 32] = {"Id": "e" * 32, "Name": "Song", "Type": "Audio", "_lib": "f" * 31 + "3"}
        self.ms.libs.append({"Name": "Music", "CollectionType": "music", "ItemId": "f" * 31 + "3", "Locations": []})
        orig, ms = self.ms.handle, self.ms

        def handle(method, path, q, headers, body):
            p = path[len("/emby"):] if self.KIND == "emby" and path.startswith("/emby/") else path
            parts = p.strip("/").split("/")
            if len(parts) == 3 and parts[0] == "Items" and parts[2] in ("Ancestors", "Refresh") and \
                    ms.authed(headers) and (self.KIND != "emby" or path.startswith("/emby/")):
                ms.requests.append(f"{method} {path}?")
                x = ms.items.get(parts[1])
                if x is None:
                    return 404, {}
                if method == "GET" and parts[2] == "Ancestors":
                    # without a user both list the folders on disk, never the library (Jellyfin 12.4, Emby 4.10)
                    lib = [{"Id": x["_lib"]}] if q.get("UserId" if self.KIND == "emby" else "userId") else []
                    return 200, lib + [{"Id": "1" * 32}]
                if method == "POST" and parts[2] == "Refresh":
                    ms.writes.append((method, p, dict(q), body))
                    return 204, None
            return orig(method, path, q, headers, body)
        self.ms.handle = handle

    def act(self, rk, server=None):
        args = argparse.Namespace(do="ms-refresh", server=server or self.KIND, rk=rk, instance=None, item=None,
                                  preview=False, title=None, season=None)
        out = io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(io.StringIO()):
            T.cmd_act(self.model(), args)
        return json.loads(out.getvalue().strip().splitlines()[-1])

    def test_one_item_fixed_params_journaled(self):
        res = self.act(self.a)
        self.assertTrue(res["ok"], res)
        self.assertIn("Alpha", res["message"])
        self.assertEqual(self.ms.writes, [("POST", f"/Items/{self.a}/Refresh", T.MS_REFRESH_PARAMS[self.KIND], None)])
        js = self.journals("actions-*.jsonl")
        with open(js[0]) as fh:
            j = [json.loads(x) for x in fh]
        self.assertEqual([r["phase"] for r in j], ["attempt", "ok"])
        self.assertNotIn(MS.KEY[self.KIND], json.dumps(j))

    def test_refused_outside_the_sections_and_for_bad_ids(self):
        with self.assertRaises(T.Abort):
            self.act("e" * 32)                                  # Music: not in <kind>.sections
        with self.assertRaises(T.Abort):
            self.act("../../Users")
        self.assertEqual(self.ms.writes, [])

    def test_gate_shape(self):
        mc = T.MediaServerClient(self.KIND, self.cfg[self.KIND])
        params = dict(T.MS_REFRESH_PARAMS[self.KIND])
        path = f"/Items/{self.a}/Refresh"
        self.assertIsNotNone(mc.write_refusal("POST", path, params))           # not bound
        mc.refresh_id = self.a
        self.assertIsNone(mc.write_refusal("POST", path, params))
        k = next(iter(params))
        for bad in (("POST", path, dict(params, **{k: "FullRefresh"}), None),
                    ("POST", path, dict(params, replaceAllImages="true"), None),
                    ("POST", path, params, {"x": 1}),
                    ("DELETE", path, params, None),
                    ("POST", f"/Items/{'0' * 32}/Refresh", params, None)):
            self.assertIsNotNone(mc.write_refusal(*bad), bad)
        self.assertEqual(T.MS_REFRESH_PARAMS["jellyfin"]["replaceAllMetadata"], "false")
        self.assertEqual(T.MS_REFRESH_PARAMS["emby"]["ReplaceAllImages"], "false")

    def test_page_args_confirm_and_buttons(self):
        svc = S.Service.__new__(S.Service)
        svc.cfg = self.cfg
        self.assertEqual(svc.act_args({"do": "ms-refresh", "server": self.KIND, "rk": self.a})[0],
                         ["act", "--do=ms-refresh", f"--server={self.KIND}", f"--rk={self.a}"])
        other = "emby" if self.KIND == "jellyfin" else "jellyfin"
        for bad in ({"server": other}, {"rk": "1; rm"}, {"server": "plex"}):
            with self.assertRaises(ValueError):
                svc.act_args(dict({"do": "ms-refresh", "server": self.KIND, "rk": self.a}, **bad))
        self.assertNotIn("ms-refresh", S.CONFIRM_ACTS)              # 1.3.0 (the owner's yes, 2026-12-29): one press
        self.assertIn("ms-refresh", T.SAFE_ACTIONS)
        self.assertNotIn("ms-refresh", S.RUN_NOW)
        txt = S.confirm_flat(S.act_confirm_text({"do": "ms-refresh", "server": self.KIND, "title": "<Alpha>"}, None))
        self.assertIn("<b>Undo:</b> none needed", txt)
        self.assertIn("&lt;Alpha&gt;", txt)
        self.assertEqual(S.ms_refresh_acts(self.KIND, "../x", "t"), [])
        html = S.ms_row_acts(self.KIND, {"rk": self.a, "section_key": MS.LIB_M, "title": "Alpha",
                                         "result": "put back"})
        self.assertIn(f"Refresh in {T.MS_LABEL[self.KIND]}", html)
        self.assertNotIn("Put the date back", html)


class RefreshEmby(Refresh):
    KIND = "emby"


if __name__ == "__main__":
    unittest.main()
