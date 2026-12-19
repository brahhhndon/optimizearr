"""Guards on the paths that delete or move library files, the side services' writes, and apply's own checks: each
test fails if the one line it covers is removed or loosened.
Offline, in temp folders."""
import argparse
import errno
import io
import json
import os
import shutil
import sys
import tempfile
import unittest
import urllib.error
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import _testenv  # noqa: E402,F401  each test starts clean (tests/_testenv.py)
import arrtool as T  # noqa: E402
import cfcache as CF  # noqa: E402
import test_adversarial as RV  # noqa: E402
import test_integration as I  # noqa: E402
import test_quarantine as QT  # noqa: E402

touch = QT.touch


class TempDir(unittest.TestCase):
    def setUp(self):
        self.tmp = os.path.realpath(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.tmp, True)


class QbitLibraryGuard(TempDir):
    """Remove with files: a torrent's payload is deleted only when it is inside a torrent download folder and holds
    nothing of the library"""

    def setUp(self):
        super().setUp()
        self.dl = os.path.join(self.tmp, "torrents")
        self.pack = os.path.join(self.dl, "Pack")
        touch(os.path.join(self.pack, "e01.mkv"))

    def lib(self, **kw):
        return dict({"why": "", "forbid": [], "arr_roots": [], "dl_roots": [self.dl], "refs": set(), "full": True},
                    **kw)

    def test_a_plain_payload_may_go(self):
        self.assertEqual(T.qbit_library_refusal(self.pack, self.lib()), "")

    def test_a_payload_that_holds_an_arr_root_folder_is_kept(self):
        root = os.path.join(self.pack, "movies")
        os.makedirs(root)
        self.assertIn("root folder", T.qbit_library_refusal(self.pack, self.lib(arr_roots=[root])))

    def test_the_download_folder_itself_is_kept(self):
        self.assertIn("not inside", T.qbit_library_refusal(self.dl, self.lib()))

    def test_unread_arr_files_keep_it_on_a_full_check(self):
        self.assertIn("weren't read", T.qbit_library_refusal(self.pack, self.lib(refs=None)))
        self.assertEqual(T.qbit_library_refusal(self.pack, self.lib(refs=None, full=False)), "")

    def test_an_arr_listed_file_inside_the_payload_keeps_it(self):
        f = os.path.join(self.pack, "e01.mkv")
        self.assertIn("one of its files", T.qbit_library_refusal(self.pack, self.lib(refs={f})))


class QbitLibraryGuardFailsClosed(TempDir):
    """qbit_library_guard: when the library can't be told apart from the torrent folders it sets why, and then
    qbit_library_refusal keeps every payload (Remove with files deletes nothing)"""

    def setUp(self):
        super().setUp()
        self.media = os.path.join(self.tmp, "media")
        self.pack = os.path.join(self.tmp, "torrents", "Pack")
        touch(os.path.join(self.pack, "e01.mkv"))
        self.recs = {"/movie": [{"id": 1, "hasFile": True, "path": "/media/movies/A (2020)"}],
                     "/moviefile?movieId=1": [{"id": 7, "movieId": 1, "path": "/media/movies/A (2020)/A.mkv"}],
                     "/rootfolder": [{"path": "/media/movies"}], "/qualityprofile": [],
                     "/config/mediamanagement": {}}

    def model(self):
        return type("M", (), {"c": {"instances": {"radarr": {"app": "radarr", "mode": "tiered"}},
                                    "storage": {"path_map": {"/media": self.media},
                                                "torrent_roots": [os.path.join(self.tmp, "torrents")]}}})()

    def guard(self, **kw):
        recs = self.recs

        class Cli:
            def get(self, p):
                if p in kw.get("boom", ()):
                    raise RuntimeError(f"GET {p}: HTTP 500")
                return recs.get(p)
        snap = kw.get("snap") or {}
        return T.qbit_library_guard(self.model(), {"radarr": (Cli(), "radarr", "6.0")}, snap)

    def kept(self, g):
        self.assertTrue(g["why"])
        self.assertIn("couldn't run", T.qbit_library_refusal(self.pack, g))

    def test_it_builds_when_everything_is_read(self):
        g = self.guard()
        self.assertEqual(g["why"], "")
        self.assertEqual(T.qbit_library_refusal(self.pack, g), "")

    def test_a_library_file_outside_the_path_map(self):
        self.recs["/moviefile?movieId=1"][0]["path"] = "/elsewhere/A.mkv"
        g = self.guard()
        self.assertIn("outside storage.path_map", g["why"])
        self.kept(g)

    def test_a_root_folder_outside_the_path_map(self):
        self.recs["/rootfolder"] = [{"path": "/elsewhere"}]
        self.kept(self.guard())

    def test_no_root_folder_read(self):
        self.recs["/rootfolder"] = []
        g = self.guard()
        self.assertIn("no app root folder", g["why"])
        self.kept(g)

    def test_an_arr_that_cant_be_read(self):
        self.kept(self.guard(boom=("/movie",)))
        g = T.qbit_library_guard(self.model(), {}, {})                    # not even connected
        self.assertIn("could not be read", g["why"])

    def test_unreadable_qbittorrent_settings_add_no_folder(self):
        class Qb:
            def preferences(self):
                raise T.QbitError("HTTP 403")

            def get(self, p):
                raise T.QbitError("HTTP 403")
        g = self.guard(snap={"clients": {"qbit": Qb()}, "path_maps": {"qbit": {"/downloads": self.tmp}}})
        self.assertEqual(g["why"], "")
        self.assertEqual(g["dl_roots"], [os.path.join(self.tmp, "torrents")])     # torrent_roots only

    def test_payload_files_that_cant_all_be_read_keep_it(self):
        g = self.guard()
        with mock.patch.object(T, "_payload_files", lambda p: None):
            self.assertIn("could not all be read", T.qbit_library_refusal(self.pack, g))


class LeavingSoonDeleteFolder(TempDir):
    def model(self, c=None):
        return type("M", (), {"c": c or {}})()

    def cli(self, roots):
        return type("Cl", (), {"get": lambda self, p: [{"path": r} for r in roots] if p == "/rootfolder" else []})()

    def test_unread_root_folders_refuse(self):
        self.assertIn("could not be read",
                      T.ls_delete_path_refusal(self.model(), self.cli([]), {"path": "/movies/A (2020)"}))

    def test_a_folder_that_is_a_root_after_links_are_followed_is_refused(self):
        media = os.path.join(self.tmp, "media")
        os.makedirs(os.path.join(media, "movies"))
        os.symlink(os.path.join(media, "movies"), os.path.join(media, "movies", "A (2020)"))
        m = self.model({"storage": {"path_map": {"/media": media}}})
        why = T.ls_delete_path_refusal(m, self.cli(["/media/movies"]), {"path": "/media/movies/A (2020)"})
        self.assertIn("after links are followed", why)
        os.remove(os.path.join(media, "movies", "A (2020)"))
        os.makedirs(os.path.join(media, "movies", "A (2020)"))
        self.assertEqual(T.ls_delete_path_refusal(m, self.cli(["/media/movies"]),
                                                  {"path": "/media/movies/A (2020)"}), "")

    def test_a_title_folder_linked_into_the_usenet_folders_is_refused(self):
        # AGENTS.md: nothing under usenet/complete is deleted, "after resolving symlinks"
        media, dl = os.path.join(self.tmp, "media"), os.path.join(self.tmp, "usenet", "complete")
        os.makedirs(os.path.join(media, "movies"))
        os.makedirs(os.path.join(dl, "A (2020)"))
        os.symlink(os.path.join(dl, "A (2020)"), os.path.join(media, "movies", "A (2020)"))
        m = self.model({"storage": {"path_map": {"/media": media}}, "sab": {"url": "http://sab", "path_map": {"/dl": dl}}})
        why = T.ls_delete_path_refusal(m, self.cli(["/media/movies"]), {"path": "/media/movies/A (2020)"})
        self.assertIn("Usenet", why)
        self.assertIn("after links are followed", why)

    def test_no_folder_from_the_arr_is_refused(self):
        m = self.model({})
        for rec in ({"path": "relative/x"}, {"path": ""}, {}):
            self.assertTrue(T.ls_delete_path_refusal(m, self.cli(["/media/movies"]), rec), rec)


class QuarantineChecks(unittest.TestCase):
    setUp = QT.Move.setUp
    act = QT.Move.act
    ids = QT.Move.ids

    def journal(self):
        if not os.path.exists(self.jpath):
            return []
        with open(self.jpath) as fh:
            return [json.loads(x) for x in fh]

    def test_a_row_whose_place_in_the_quarantine_is_taken_is_not_ok(self):
        dst = T.quarantine_dest(self.root, self.stray, "20261208")
        touch(dst, "other")
        row = T.quarantine_row(self.stray, [self.root], set(), "20261208")
        self.assertFalse(row["ok"])
        self.assertIn("already at its place", row["why"])

    def test_a_move_whose_place_was_taken_since_writes_nothing(self):
        row = T.quarantine_row(self.stray, [self.root], set(), "20261208")
        self.assertTrue(row["ok"], row)
        touch(row["dst"], "other")
        j = T._ActJournal(self.jpath, "t")
        self.assertIn("already at its place", T.quarantine_move(row, j, "qr1"))
        self.assertTrue(os.path.exists(self.stray))
        self.assertEqual([r for r in self.journal() if r.get("quarantine")], [])

    def test_undo_checks_the_old_place_again_right_before_the_move(self):
        self.act("quarantine", self.ids(self.stray), understood=True)
        batch = self.out[-1]["batch"]
        real_journal = T._ActJournal

        def journal_then_a_file_appears(path, label):
            touch(self.stray, "new since")
            return real_journal(path, label)
        n = len(self.journal())
        with mock.patch.object(T, "_ActJournal", journal_then_a_file_appears):
            self.act("quarantine-undo", batch)
        self.assertIn("at its old place again", self.out[-1]["message"])
        self.assertEqual(len(self.journal()), n)                      # no attempt for a move never tried
        with open(self.stray) as fh:
            self.assertEqual(fh.read(), "new since")

    def test_undo_moves_back_only_from_a_quarantine_folder(self):
        self.act("quarantine", self.ids(self.stray), understood=True)
        batch = self.out[-1]["batch"]
        q = os.path.join(self.root, ".optimizearr-quarantine")
        os.rename(q, os.path.join(self.root, "elsewhere"))
        os.symlink(os.path.join(self.root, "elsewhere"), q)            # the folder is a link to a normal folder now
        self.act("quarantine-undo", batch, preview=True)
        row = self.out[-1]["preview"]["rows"][0]
        self.assertFalse(row["ok"])
        self.assertIn("not in a quarantine folder", row["why"])

    def test_enabled_must_be_true_itself(self):
        for v in ("false", "true", 1, "yes", [1]):
            self.assertFalse(T.quarantine_conf({"quarantine": {"enabled": v}})["enabled"], v)
            self.assertFalse(T.quarantine_conf({"quarantine": {"cleanup_enabled": v}})["cleanup_enabled"], v)
        self.assertTrue(T.quarantine_conf({"quarantine": {"enabled": True}})["enabled"])


class ExpiredDelete(TempDir):
    def test_unlink_refuses_a_file_that_was_swapped(self):
        a = touch(os.path.join(self.tmp, "q", "a.mkv"))
        b = touch(os.path.join(self.tmp, "q", "b.mkv"))
        with self.assertRaises(OSError) as cm:
            T._unlink_checked(a, os.lstat(b))
        self.assertEqual(cm.exception.errno, errno.ESTALE)
        self.assertTrue(os.path.exists(a))
        T._unlink_checked(a, os.lstat(a))
        self.assertFalse(os.path.exists(a))

    def test_empty_folders_are_removed_only_up_to_the_dated_folder(self):
        q = os.path.join(self.tmp, "media", ".optimizearr-quarantine")
        day = os.path.join(q, "20260101")
        os.makedirs(os.path.join(day, "movies", "A"))
        T._rmdir_empty_up_to(os.path.join(day, "movies", "A"), day)
        self.assertFalse(os.path.exists(day))
        self.assertTrue(os.path.isdir(q))                       # never above the dated folder
        # a start outside the dated folder removes nothing
        os.makedirs(os.path.join(q, "x"))
        T._rmdir_empty_up_to(os.path.join(q, "x"), day)
        self.assertTrue(os.path.isdir(os.path.join(q, "x")))
        self.assertTrue(os.path.isdir(os.path.join(self.tmp, "media")))


class SideServiceWrites(unittest.TestCase):
    def setUp(self):
        self.opened = []
        os.environ["KILLS_SIDE_KEY"] = "side-key-for-tests-1"
        self.addCleanup(os.environ.pop, "KILLS_SIDE_KEY", None)
        self.tmp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.j = T.Journal(os.path.join(self.tmp, "j.jsonl"))
        self.conf = {"url": "http://side.invalid", "api_key_env": "KILLS_SIDE_KEY"}

    def opener(self, req, timeout=None):
        self.opened.append(req.full_url)
        return io.BytesIO(b'{"status": true}')

    def test_only_the_fixed_path_and_parameters(self):
        bad = [("Bazarr", "X-API-KEY", None, "/api/system/settings", {}),
               ("Bazarr", "X-API-KEY", None, "/api/movies", {}),
               ("Bazarr", "X-API-KEY", None, "/api/movies", {"radarrid": 1, "action": "search-missing", "x": 1}),
               ("SABnzbd", None, "apikey", "/api", {}),
               ("SABnzbd", None, "apikey", "/api/other", {"mode": "resume", "output": "json"}),
               ("SABnzbd", None, "apikey", "/api", {"mode": "resume", "output": "json", "name": "x"})]
        with mock.patch.object(T._SIDE_OPENER, "open", self.opener):
            for what, header, query, path, params in bad:
                with self.assertRaisesRegex(T.Abort, "BLOCKED", msg=(what, path, params)):
                    T.side_action(what, self.conf, header, query, path, params, self.j, "x")
        self.assertEqual(self.opened, [])

    def test_the_seerr_key_is_hidden(self):
        def gone(req, timeout=None):
            raise urllib.error.HTTPError(req.full_url, 404, "gone", {}, io.BytesIO(b""))
        os.environ["KILLS_SIDE_KEY"] = "seerr-plain-key-q7"
        with mock.patch.object(T._SIDE_OPENER, "open", gone):
            self.assertEqual(T.seerr_write(self.conf, self.j, "DELETE", "/api/v1/request/5"), "gone")
        self.assertNotIn("seerr-plain-key-q7", T.redact("a log line with seerr-plain-key-q7 in it"))


class ApplyOwnChecks(RV.Base):
    def test_apply_drops_the_verified_stamp(self):
        path, _, _ = self.plan()
        v = T.state_path(self.model, "verified.json")
        I.wjson(v, {"ok": True})
        rc, out = self.run_cmd(T.cmd_apply, planfile=path, confirm_deletes=True)
        self.assertEqual(rc, 0, out)
        self.assertFalse(os.path.exists(v), "a sweep could run on a config verify hasn't passed")

    def test_apply_refuses_a_title_move_added_by_hand(self):
        path, plan, _ = self.plan()
        ops = plan["instances"]["sonarr"]["ops"]
        planned = {(m["id"], m["to"]) for m in ops["moves"]}
        pname = {p["id"]: p["name"] for p in self.sonarr.profiles}
        it = self.sonarr.items[0]
        other = next(p["name"] for p in self.sonarr.profiles if p["id"] != it["qualityProfileId"] and
                     (it["id"], p["name"]) not in planned)
        ops["moves"].append({"id": it["id"], "title": it["title"], "from": pname[it["qualityProfileId"]],
                             "to": other})
        I.wjson(path, plan)
        with self.assertRaisesRegex(T.Abort, "not what plan makes now"):
            self.run_cmd(T.cmd_apply, planfile=path, confirm_deletes=True)
        self.assertEqual(self.radarr.writes + self.sonarr.writes, [])


class CookieDomains(unittest.TestCase):
    def test_a_lookalike_domain_is_not_related(self):
        self.assertTrue(CF.domains_related("www.example.com", "example.com"))
        self.assertFalse(CF.domains_related("evilexample.com", "example.com"))
        self.assertFalse(CF.domains_related("example.com", "evilexample.com"))


if __name__ == "__main__":
    unittest.main()
