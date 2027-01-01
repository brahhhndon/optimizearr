"""Leaving Soon's delete after the grace period: the arr client's new gate takes only the
exact shapes, ls-delete re-checks every title (at the confirm page and right before each delete), needs the tick
boxes, stays inside the cap, refuses Keep / owner / held / protected / no-longer-matching titles, journals without
keys or records; the page lists the titles past the grace period and shows the danger confirm. Offline.
Run: python3 -m unittest discover -s tests -v"""
import json, os, re, subprocess, sys, unittest
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.dirname(HERE))
import _testenv  # noqa: E402,F401  each test starts clean (tests/_testenv.py)
from _scripts import assert_scripts_ok  # noqa: E402  the page script contract (1.1.0)
import arrtool as T  # noqa: E402
import service as S  # noqa: E402
import ls_fakes as F  # noqa: E402
import test_media_servers as M  # noqa: E402
import test_safe_commands as SC  # noqa: E402

DAY, NOW = F.DAY, F.NOW


class Gate(unittest.TestCase):
    def client(self, app, paths, safe=True):
        c = F.FakeClient(F.FakeArr(app), app)
        c.safe_actions = safe
        c.ls_delete_paths = set(paths)
        return c

    def test_only_the_exact_shapes_once(self):
        ok = "/movie/5?deleteFiles=true&addImportExclusion=false"
        c = self.client("radarr", [ok])
        self.assertTrue(c._ls_delete_write("DELETE", ok, None))
        self.assertFalse(c._ls_delete_write("DELETE", ok, None))            # each path at most once
        for bad in ("/movie/5?deleteFiles=true", "/movie/5?deleteFiles=true&addImportExclusion=false&x=1",
                    "/movie/5", "/moviefile/5", "/episodefile/5", "/movie/5?deleteFiles=false&addImportExclusion=false",
                    "/series/5?deleteFiles=true&addImportListExclusion=false"):
            c = self.client("radarr", [bad])
            self.assertFalse(c._ls_delete_write("DELETE", bad, None), bad)
        c = self.client("radarr", [ok])
        self.assertFalse(c._ls_delete_write("PUT", ok, None))
        self.assertFalse(c._ls_delete_write("DELETE", ok, {"id": 5}))
        self.assertFalse(self.client("radarr", [ok], safe=False)._ls_delete_write("DELETE", ok, None))
        self.assertFalse(self.client("radarr", [])._ls_delete_write("DELETE", ok, None))
        for good in ("/series/7?deleteFiles=true&addImportListExclusion=false", "/episodefile/9",
                     "/series/7?deleteFiles=true&addImportListExclusion=true"):
            self.assertTrue(self.client("sonarr", [good])._ls_delete_write("DELETE", good, None), good)
        for bad in ("/series/7?deleteFiles=true&addImportExclusion=false", "/episodefile/9?x=1", "/series/7"):
            self.assertFalse(self.client("sonarr", [bad])._ls_delete_write("DELETE", bad, None), bad)

    def test_the_client_refuses_anything_else(self):
        c = self.client("radarr", ["/movie/5?deleteFiles=true&addImportExclusion=false"])
        c.fake.items.append(F.movie(9, "Nine", 909))
        with self.assertRaises(T.Abort):
            c.delete("/movie/9?deleteFiles=true&addImportExclusion=false")
        self.assertEqual(F.LsBase.deletes(None, c.fake), [])
        # the existing gates are unchanged: a plain delete-file shape needs its own one path
        self.assertFalse(c._confirmed_write("DELETE", "/movie/5?deleteFiles=true&addImportExclusion=false", None))


class Delete(F.LsBase):
    def test_preview_lists_titles_sizes_paths_and_bins_and_writes_nothing(self):
        rc, res, out = self.ls_delete("radarr:tmdb:101", "radarr:tmdb:102", preview=True)
        self.assertEqual(rc, 0, res)
        p = res["preview"]
        self.assertEqual([(r["title"], r["size"], r["path"]) for r in p["rows"]],
                         [("Alpha", 1e9, "/movies/Alpha"), ("Bravo", 2e9, "/movies/Bravo")])
        self.assertEqual(p["recycle"], {"radarr": "/recycle"})
        self.assertEqual(p["total"], 3e9)
        self.assertEqual(self.deletes(self.radarr), [])
        self.assertEqual(self.journal(), [])

    def test_needs_the_tick_box(self):
        rc, why, _ = self.ls_delete("radarr:tmdb:101")
        self.assertEqual(rc, 2)
        self.assertIn(T.LS_UNDERSTOOD, why)
        self.assertEqual(self.deletes(self.radarr), [])

    def test_off_by_default_refuses(self):
        self.cfg["leaving_soon"].pop("delete")
        self.write_cfg()
        self.assertFalse(T.leaving_soon_conf(self.model())["delete"]["enabled"])
        rc, why, _ = self.ls_delete("radarr:tmdb:101", understood=True)
        self.assertEqual(rc, 2)
        self.assertIn("delete is off", why)
        self.assertEqual(self.deletes(self.radarr), [])

    def test_cap_per_confirm(self):
        rc, why, _ = self.ls_delete(*[f"radarr:tmdb:{x}" for x in (101, 102, 103, 104)], understood=True)
        self.assertEqual(rc, 2)
        self.assertIn("at most 3 per confirm", why)
        self.assertEqual(self.deletes(self.radarr), [])
        self.assertEqual(T.ls_delete_conf({"max_per_batch": 500})["max_per_batch"], 50)        # hard max
        self.assertIn("max_per_batch", " ".join(T.leaving_soon_conf_errors(
            {"leaving_soon": {"delete": {"max_per_batch": 51}}, "instances": {}})))

    def test_no_recycle_bin_needs_the_second_tick_box(self):
        self.radarr.mm["recycleBin"] = ""
        rc, res, _ = self.ls_delete("radarr:tmdb:101", preview=True)
        self.assertEqual(res["preview"]["recycle"], {"radarr": ""})
        rc, why, _ = self.ls_delete("radarr:tmdb:101", understood=True)
        self.assertEqual(rc, 2)
        self.assertIn(T.LS_NO_RECYCLE, why)
        self.assertEqual(self.deletes(self.radarr), [])
        rc, res, _ = self.ls_delete("radarr:tmdb:101", understood=True, no_recycle_understood=True)
        self.assertEqual(rc, 0, res)
        self.assertIn("none (gone for good)", res["message"])

    def test_deletes_the_exact_shape_journals_and_marks_the_state(self):
        rc, res, _ = self.ls_delete("radarr:tmdb:101", "radarr:tmdb:102", understood=True)
        self.assertEqual(rc, 0, res)
        self.assertEqual(self.deletes(self.radarr), [("DELETE", "/movie/1?deleteFiles=true&addImportExclusion=false"),
                                                     ("DELETE", "/movie/2?deleteFiles=true&addImportExclusion=false")])
        self.assertEqual([x["title"] for x in self.radarr.items], ["Charlie", "Delta"])
        self.assertIn("restore from Radarr/Sonarr's Recycle Bin (radarr: /recycle)", res["message"])
        rows = self.journal()
        self.assertEqual([r["phase"] for r in rows], ["attempt", "ok", "attempt", "ok"])
        self.assertEqual(rows[0]["ls_delete"]["title"], "Alpha")
        self.assertEqual(rows[0]["ls_delete"]["path"], "/movies/Alpha")
        self.assertEqual(rows[0]["ls_delete"]["size"], 1e9)
        self.assertEqual(rows[0]["ls_delete"]["recycle_bin"], "/recycle")
        self.assertEqual(rows[0]["item"], 1)
        text = json.dumps(rows)
        self.assertNotIn(F.ARR_KEY, text)
        self.assertNotIn("qualityProfileId", text)                         # never a record
        self.assertTrue(all(r["body"] is None for r in rows))
        st = self.state()["instances"]["radarr"]["entries"]
        self.assertTrue(st["tmdb:101"]["deleted_at"])
        # deleted once: not again
        rc, why, _ = self.ls_delete("radarr:tmdb:101", understood=True)
        self.assertEqual(rc, 2)
        self.assertIn("already deleted", why)

    def test_it_waits_for_another_delete(self):
        """1.2.6 (S3-6): one lock for every button that deletes a title's file"""
        real = T._run_lock
        with real(os.path.join(self.cfg["state_dir"], "delete-file.lock")) as held, \
                mock.patch.object(T, "_run_lock", lambda p, wait=0: real(p)):
            self.assertTrue(held)
            rc, why, _ = self.ls_delete("radarr:tmdb:101", understood=True)
            self.assertEqual(rc, 2)
            self.assertIn("another file is being deleted right now", why)
            self.assertEqual(self.deletes(self.radarr), [])
            self.assertEqual(self.ls_delete("radarr:tmdb:101", preview=True)[0], 0)                # only a look
        self.assertEqual(self.ls_delete("radarr:tmdb:101", understood=True)[0], 0)
        self.assertEqual(len(self.deletes(self.radarr)), 1)

    def test_a_folder_another_library_uses_is_never_deleted(self):
        # Radarr's delete removes the whole folder and looks only at its own titles
        uhd = self.others["radarr-4k"]
        for path in ("/movies/Alpha", "/movies/Alpha/4k", "/movies"):
            uhd.items = [dict(F.movie(7, "Alpha", 101), path=path,
                              movieFile={"id": 70, "path": "/movies/Alpha/Alpha.2160p.mkv", "size": 5})]
            rc, res, _ = self.ls_delete("radarr:tmdb:101", preview=True)
            self.assertIn("radarr-4k keeps its files", res["preview"]["refused"][0]["why"], path)
            rc, why, _ = self.ls_delete("radarr:tmdb:101", understood=True)
            self.assertEqual((rc, self.deletes(self.radarr)), (2, []), path)
        # this machine sees the folder. 1.2.8 (108): also when the other library's file isn't in it, since that file can have a
        # new name its app hasn't read yet (until 1.2.7 this passed for two apps with a "/movies" of their own)
        d = os.path.join(self.tmp, "movies")
        os.makedirs(os.path.join(d, "Alpha"))
        self.cfg["storage"] = {"path_map": {"/movies": d}}
        self.write_cfg()
        uhd.items[0]["path"] = "/movies/Alpha"
        open(os.path.join(d, "Alpha", "Alpha.2160p.mkv"), "w").close()
        rc, res, _ = self.ls_delete("radarr:tmdb:101", preview=True)
        self.assertEqual(res["preview"]["rows"], [])
        os.remove(os.path.join(d, "Alpha", "Alpha.2160p.mkv"))
        rc, res, _ = self.ls_delete("radarr:tmdb:101", preview=True)
        self.assertIn("Check its folder there first", res["preview"]["refused"][0]["why"])
        self.assertIn(T.SCAN_LAST, res["preview"]["refused"][0]["why"])
        self.assertIn("If radarr-4k means another folder by this path, delete the title in Radarr", res["preview"]["refused"][0]["why"])
        # 1.2.8 (L4-1): its title folder has another name, and is still there: only the title's id tells
        os.makedirs(os.path.join(d, "Alpha (2010)"))
        uhd.items[0].update(path="/movies/Alpha (2010)", movieFile={"id": 70, "path": "/movies/Alpha (2010)/Old.mkv", "size": 5})
        rc, res, _ = self.ls_delete("radarr:tmdb:101", preview=True)
        self.assertIn("Set its new folder there first", res["preview"]["refused"][0]["why"])
        rc, why, _ = self.ls_delete("radarr:tmdb:101", understood=True)
        self.assertEqual((rc, self.deletes(self.radarr)), (2, []), why)
        # 1.3.2 (P2): the answer to a press isn't cut before it says what an early scan does, whatever the title's length
        long = "A Very Long Made Up Title " * 4
        self.entries["radarr"]["tmdb:101"]["title"] = uhd.items[0]["title"] = long.strip()
        self.save_state()
        rc, why, _ = self.ls_delete("radarr:tmdb:101", understood=True)
        self.assertEqual((rc, self.deletes(self.radarr)), (2, []), why)
        self.assertIn(T.SCAN_LAST, why)
        self.assertIn("The missing file: Old.mkv", why)
        # three titles refused at once: each says it
        uhd.items += [dict(F.movie(7 + i, t, tmdb), path=f"/movies/{t} (2010)", movieFile={"id": 70 + i, "path": f"/movies/{t} (2010)/Old.mkv", "size": 5})
                      for i, t, tmdb in ((1, "Bravo", 102), (2, "Charlie", 103))]
        rc, why, _ = self.ls_delete("radarr:tmdb:101", "radarr:tmdb:102", "radarr:tmdb:103", understood=True)
        self.assertEqual((rc, self.deletes(self.radarr)), (2, []), why)
        self.assertEqual(why.count(T.SCAN_LAST), 3, why)
        uhd.items = []
        rc, res, _ = self.ls_delete("radarr:tmdb:101", preview=True)
        self.assertEqual(len(res["preview"]["rows"]), 1)

    def test_a_library_that_cannot_be_read_stops_the_delete(self):
        del self.others["radarr-4k"]
        rc, why, _ = self.ls_delete("radarr:tmdb:101", understood=True)
        self.assertEqual((rc, self.deletes(self.radarr)), (2, []))
        self.assertIn("radarr-4k couldn't be read", why)

    def test_import_exclusion_from_the_config(self):
        self.cfg["leaving_soon"]["delete"]["add_import_exclusion"] = True
        self.write_cfg()
        self.ls_delete("radarr:tmdb:101", understood=True)
        self.assertEqual(self.deletes(self.radarr), [("DELETE", "/movie/1?deleteFiles=true&addImportExclusion=true")])

    def test_refused_titles(self):
        self.entry("radarr", "tmdb:102", 2, "12", status="owner")
        self.entry("radarr", "tmdb:103", 3, "13", deadline=NOW + DAY)          # still in its grace period
        self.save_state(held={"radarr": {"tmdb:104": {"at": NOW, "keep": True, "why": "Keep"}}})
        for k, want in (("tmdb:102", "yourself"), ("tmdb:103", "grace period"), ("tmdb:104", "Keep")):
            rc, why, _ = self.ls_delete(f"radarr:{k}", understood=True)
            self.assertEqual(rc, 2, k)
            self.assertIn(want, why, k)
        self.save_state(held={"radarr": {"tmdb:104": {"at": NOW, "why": "taken out in Plex"}}})
        rc, why, _ = self.ls_delete("radarr:tmdb:104", understood=True)
        self.assertIn("held out", why)
        self.assertEqual(self.deletes(self.radarr), [])

    def test_a_title_in_efficient_and_keep_is_kept(self):
        """1.2.10: Efficient first in the file, still in its base profile: the plan says Keep, so the delete does too"""
        F.I.wjson(self.overlay, {"schema": 1, "instances": {"radarr": {"variants": {
            "Efficient": [{"title": "Alpha", "year": 2001, "tmdbId": 101}], "Keep": [{"title": "Alpha"}]}}}})
        _, res, _ = self.ls_delete("radarr:tmdb:101", preview=True)
        self.assertEqual((res["preview"]["rows"], [("in Keep" in x["why"]) for x in res["preview"]["refused"]]), ([], [True]))

    def test_keep_overlay_tag_and_plays_are_no_longer_matching(self):
        I = F.I
        I.wjson(self.overlay, {"schema": 1, "instances": {"radarr": {"variants": {
            "Keep": [{"title": "Alpha", "year": 2001, "tmdbId": 101}]}}}})
        self.radarr.items[1]["tags"] = [7]
        self.radarr.tags = [{"id": 7, "label": "Keep"}]
        self.plex.items["13"]["lastViewedAt"] = NOW - 2 * DAY                  # played since it entered
        rc, res, _ = self.ls_delete("radarr:tmdb:101", "radarr:tmdb:102", "radarr:tmdb:103", preview=True)
        p = res["preview"]
        self.assertEqual(p["rows"], [])
        why = {x["title"]: x["why"] for x in p["refused"]}
        self.assertIn("in Keep", why["Alpha"])
        self.assertIn("tagged keep", why["Bravo"])
        self.assertIn("no longer matches", why["Charlie"])
        rc, msg, _ = self.ls_delete("radarr:tmdb:101", understood=True)
        self.assertEqual(rc, 2)
        self.assertIn("nothing to delete", msg)
        self.assertEqual(self.deletes(self.radarr), [])

    def test_played_since_it_entered_is_refused(self):
        e = self.entries["radarr"]["tmdb:101"]
        self.assertIn("played since", T.ls_delete_refusal(
            self.model(), T.leaving_soon_conf(self.model()), "radarr", "tmdb:101", e, {},
            {"del_cands": {"tmdb:101": {"id": 1, "last": NOW - DAY}}}, NOW))

    def test_each_recheck_refuses(self):
        m = self.model()
        conf = T.leaving_soon_conf(m)
        e = self.entries["radarr"]["tmdb:101"]
        comp = {"del_cands": {"tmdb:101": {"id": 1}}}

        def why(entry, cands=comp, held=None):
            return T.ls_delete_refusal(m, conf, "radarr", "tmdb:101", entry, held or {}, cands, NOW)
        self.assertEqual(why(e), "")
        self.assertIn("not in Leaving Soon", why(None))
        self.assertIn("not in Leaving Soon now", why(dict(e, status="out")))           # it left Leaving Soon
        self.assertIn("yourself", why(dict(e, status="owner")))
        self.assertIn("already deleted", why(dict(e, deleted_at=NOW)))
        self.assertIn("grace period", why(dict(e, deadline=NOW + DAY)))
        self.assertIn("Keep", why(e, held={"tmdb:101": {"keep": True}}))
        self.assertIn("held out", why(e, held={"tmdb:101": {"why": "taken out"}}))
        self.assertIn("no longer matches", why(e, cands={"del_cands": {}}))
        self.assertIn("id for it changed", why(e, cands={"del_cands": {"tmdb:101": {"id": 2}}}))
        with mock.patch.object(T, "ls_entry_seasons", lambda entry, d: []):
            self.assertIn("seasons no longer match", why(e))

    def test_protected_library_unless_allowed(self):
        m = self.model()
        conf = T.leaving_soon_conf(m)
        comp = {"del_cands": {"tmdb:101": {"id": 1}}}
        e = self.entries["radarr"]["tmdb:101"]
        with mock.patch.object(type(m), "protected", lambda self, n: True):
            self.assertIn("protected", T.ls_delete_refusal(m, conf, "radarr", "tmdb:101", e, {}, comp, NOW))
            conf["delete"]["allow_protected"] = True
            self.assertEqual(T.ls_delete_refusal(m, conf, "radarr", "tmdb:101", e, {}, comp, NOW), "")

    def test_rechecked_right_before_each_delete(self):
        # a keep tag lands between the re-check and the delete: that title is skipped, the other goes
        self.radarr.tags = [{"id": 3, "label": "keep"}]
        self.radarr.on_get["/movie/1"] = lambda it: it.update(tags=[3])
        rc, res, _ = self.ls_delete("radarr:tmdb:101", "radarr:tmdb:102", understood=True)
        self.assertEqual(rc, 0, res)
        self.assertEqual(self.deletes(self.radarr), [("DELETE", "/movie/2?deleteFiles=true&addImportExclusion=false")])
        self.assertIn("FAILED 1", res["message"])
        self.assertIn("tagged keep", res["message"])

    def test_a_new_file_while_the_confirm_page_is_open(self):
        """1.2.11 (deletes-4): the page said 1 GB, Radarr imported a bigger file, and that one would have gone"""
        _rc, res, _ = self.ls_delete("radarr:tmdb:101", "radarr:tmdb:102", preview=True)
        html = S.render_ls_delete_confirm("delete", res["preview"], [], False)
        shown = re.findall("name=seasons value='([^']*)'", html)
        self.assertEqual(shown, ["radarr:tmdb:101=size:1000000000", "radarr:tmdb:102=size:2000000000"])
        self.radarr.items[0].update(sizeOnDisk=40e9)
        self.radarr.items[0].get("movieFile", {}).update(size=40e9)
        rc, res, _ = self.ls_delete("radarr:tmdb:101", "radarr:tmdb:102", shown=shown, understood=True)
        self.assertEqual((rc, self.deletes(self.radarr)), (0, [("DELETE", "/movie/2?deleteFiles=true&addImportExclusion=false")]), res)
        self.assertIn(f"Alpha ({T.LS_SIZE_CHANGED})", res["message"])

    def test_a_new_file_between_the_check_and_the_delete(self):
        self.radarr.on_get["/movie/1"] = lambda it: it.update(sizeOnDisk=40e9)
        rc, res, _ = self.ls_delete("radarr:tmdb:101", understood=True)
        self.assertEqual((rc, self.deletes(self.radarr)), (2, []), res)
        self.assertIn(T.LS_SIZE_CHANGED, res)

    def test_a_press_without_the_size_is_refused(self):
        for shown, why in (([], "didn't list what would be deleted"), (["radarr:tmdb:101=size:unknown"], T.LS_SIZE_CHANGED),
                           (["radarr:tmdb:101=1"], "didn't list what would be deleted"), (["radarr:tmdb:101=size:1.5"], "--shown")):
            rc, res, _ = self.ls_delete("radarr:tmdb:101", shown=shown, understood=True)
            self.assertEqual((rc, self.deletes(self.radarr)), (2, []), shown)
            self.assertIn(why, res)

    def test_a_size_the_app_does_not_tell(self):
        self.assertEqual([T.ls_size_shown(x) for x in (None, True, "5", 0, 5e9)],
                         ["size:unknown"] * 3 + ["size:0", "size:5000000000"])

    def test_sonarr_whole_series(self):
        rc, res, _ = self.ls_delete("sonarr:tvdb:501", understood=True)
        self.assertEqual(rc, 0, res)
        self.assertEqual(self.deletes(self.sonarr), [("DELETE", "/series/1?deleteFiles=true&addImportListExclusion=false")])

    def test_an_unmonitored_title_past_its_grace_period_may_be_deleted(self):
        self.radarr.items[0]["monitored"] = False
        self.entry("radarr", "tmdb:101", 1, "11", status="unmonitored", unmonitored_at=NOW - DAY)
        self.save_state()
        rc, res, _ = self.ls_delete("radarr:tmdb:101", understood=True)
        self.assertEqual(rc, 0, res)
        self.assertEqual(len(self.deletes(self.radarr)), 1)

    def test_never_scheduled(self):
        self.assertNotIn("ls-delete", S.RUN_NOW)
        self.assertNotIn("ls-delete", S.JOB_ARGS)
        self.assertNotIn("ls-delete", S.WEBHOOK_JOBS)
        self.assertNotIn("ls-delete", T.SAFE_ACTIONS)
        self.assertFalse(any("ls-delete" in a for a in S.JOB_ARGS.values()))

    def test_a_play_in_the_grace_period_is_refused(self):
        # entered 20 days ago, deadline 6 days ago, played 10 days ago: measured from the entry, not from the deadline
        m, e = self.model(), self.entries["radarr"]["tmdb:101"]
        self.assertIn("played since it entered", T.ls_delete_refusal(
            m, T.leaving_soon_conf(m), "radarr", "tmdb:101", e, {},
            {"del_cands": {"tmdb:101": {"id": 1, "last": NOW - 10 * DAY}}}, NOW))

    def test_a_folder_that_is_or_holds_a_root_folder_is_refused(self):
        cli = F.FakeClient(self.radarr, "radarr")
        self.radarr.roots = [{"path": "/data/movies"}, {"path": "/data"}]
        self.assertIn("root folder", T.ls_delete_path_refusal(self.model(), cli, {"path": "/data/movies"}))
        self.radarr.roots = [{"path": "/data"}, {"path": "/data/films/movies"}]
        self.assertIn("root folder", T.ls_delete_path_refusal(self.model(), cli, {"path": "/data/films"}))


class WindowsPaths(F.LsBase):
    def test_the_reason_is_the_true_one(self):
        """1.3.0 (U2-5): "gives no folder for it" was said of a Radarr on Windows"""
        cli = self.clients()["radarr"][0]
        for path in ("D:\\Movies\\Alpha (2001)", "\\\\nas\\movies\\Alpha (2001)", "D:/Movies/Alpha (2001)"):
            self.assertIn("runs on Windows", T.ls_delete_path_refusal(self.model(), cli, {"path": path}), path)
        self.assertIn("gives no folder", T.ls_delete_path_refusal(self.model(), cli, {"path": ""}))
        self.radarr.items[0]["path"] = "D:\\Movies\\Alpha (2001)"
        rc, res, _ = self.ls_delete("radarr:tmdb:101", understood=True)
        self.assertEqual((rc, self.deletes(self.radarr)), (2, []))
        self.assertIn("Windows", res)


class FailedSend(F.LsBase):
    """a send that fails never leaves its path allowed on the client (the finally that clears ls_delete_paths)"""

    def capture(self):
        made = {}
        real = self.clients

        def clients():
            made.update(real())
            return made
        self.clients = clients
        return made

    def failing(self, fake, path_part):
        real = fake.handle

        def handle(method, path, body):
            if method == "DELETE" and path_part in path:
                raise RuntimeError(f"DELETE {path}: HTTP 500")
            return real(method, path, body)
        fake.handle = handle

    def test_whole_title_delete_that_fails(self):
        made = self.capture()
        self.failing(self.radarr, "/movie/1?")
        rc, res, _ = self.ls_delete("radarr:tmdb:101", understood=True)
        cli = made["radarr"][0]
        self.assertIsNone(cli.ls_delete_paths)
        ok = "/movie/1?deleteFiles=true&addImportExclusion=false"
        self.assertFalse(cli._ls_delete_write("DELETE", ok, None))     # nothing left to allow it again
        self.assertNotIn("deleted_at", (self.state()["instances"].get("radarr", {}).get("entries", {})
                                        .get("tmdb:101") or {}))

    def test_season_delete_that_fails(self):
        made = self.capture()
        self.failing(self.sonarr, "/episodefile/")
        self.ls_delete(*self.show_sel(), understood=True)
        cli = made["sonarr"][0]
        self.assertIn("attempt", [r["phase"] for r in self.journal()])  # a delete was really tried
        self.assertIsNone(cli.ls_delete_paths)
        self.assertFalse(cli._ls_delete_write("DELETE", "/episodefile/1", None))

    def unclear(self, fake, path_part, applied, err=None):
        """the delete's answer never comes (applied: the arr did it all the same)"""
        real = fake.handle

        def handle(method, path, body):
            if method == "DELETE" and path_part in path:
                if applied:
                    real(method, path, body)
                raise err or TimeoutError("timed out")
            return real(method, path, body)
        fake.handle = handle

    def test_an_unclear_answer_is_looked_up(self):
        for err in (None, RuntimeError("DELETE /movie/1: HTTP 504 gateway"), RuntimeError("not JSON")):
            self.setUp()
            self.unclear(self.radarr, "/movie/1?", True, err)
            rc, res, _ = self.ls_delete("radarr:tmdb:101", understood=True)
            self.assertEqual((rc, res["deleted"]), (0, 1), res)
            self.assertIn("no clear answer, but it is gone", res["message"])
            self.assertTrue(self.state()["instances"]["radarr"]["entries"]["tmdb:101"]["deleted_at"])

    def test_a_proxys_404_is_not_the_arrs(self):
        """the arr restarts: its proxy answers 502 to the delete, then its own 404 (or its own page) to everything"""
        real, down = self.radarr.handle, []

        def handle(method, path, body):
            if method == "DELETE":
                down.append(1)
                raise RuntimeError(f"DELETE {path}: HTTP 502 bad gateway")
            if down:
                raise RuntimeError(f"GET {path}: HTTP 404 <html>not found</html>")
            return real(method, path, body)
        self.radarr.handle = handle
        rc, msg, _ = self.ls_delete("radarr:tmdb:101", understood=True)
        self.assertEqual(rc, 2, msg)
        self.assertIn("may or may not have been deleted", msg)
        self.assertNotIn("deleted_at", self.state()["instances"]["radarr"]["entries"]["tmdb:101"])

    def test_only_the_arrs_own_404_is_gone(self):
        up, gone = {"appName": "Radarr"}, "GET /movie/1: HTTP 404 "
        page, off = "GET /movie/1: HTTP 404 <html>", "GET /system/status: HTTP 404 "
        for answers, want in (([up, gone, up], True),                          # Radarr 7's 404 has no words
                              ([up, gone + '{"message": "NotFound"}', up], True),
                              ([up, {"id": 1}], False), ([up, None], None), ([up, {}], None),
                              ([off], None), ([{}], None), ([{"appName": "Sonarr"}], None), ([up, page, up], None),
                              ([up, gone, off], None), ([up, gone, TimeoutError("x")], None),
                              ([up, "GET /movie/1: HTTP 502 x"], None), ([up, TimeoutError("x")], None)):
            left = list(answers)

            def get(path):
                self.assertEqual(path, "/movie/1" if len(answers) - len(left) == 1 else "/system/status")  # noqa: B023
                a = left.pop(0)                                                 # noqa: B023
                if isinstance(a, (str, Exception)):
                    raise RuntimeError(a) if isinstance(a, str) else a
                return a
            cli = type("C", (), {"app": "radarr", "get": staticmethod(get)})()
            self.assertIs(T.ls_gone_now(cli, "/movie/1"), want, answers)

    def test_an_unclear_answer_and_still_there(self):
        self.unclear(self.radarr, "/movie/1?", False)
        rc, msg, _ = self.ls_delete("radarr:tmdb:101", understood=True)
        self.assertEqual(rc, 2)
        self.assertIn("may or may not have been deleted", msg)
        self.assertNotIn("deleted_at", self.state()["instances"]["radarr"]["entries"]["tmdb:101"])
        self.assertEqual(len(self.deletes(self.radarr)), 0)            # never sent twice

    def show_sel(self):
        st = self.state()["instances"].get("sonarr", {}).get("entries", {})
        return [f"sonarr:{k}" for k in st] or ["sonarr:tvdb:201"]


class PerSeasonPlex(F.L.FakePlex):
    def handle(self, method, path, q, token):
        parts = path.strip("/").split("/")
        if method == "GET" and len(parts) == 4 and parts[:2] == ["library", "metadata"] and parts[3] == "children":
            return 200, {"MediaContainer": {"Metadata": self.seasons.get(parts[2], [])}}
        return super().handle(method, path, q, token)


class PerSeason(F.LsBase):
    def setUp(self):
        super().setUp()
        self.srv.close()
        old = self.plex
        self.plex = PerSeasonPlex()
        self.plex.items = old.items
        self.plex.seasons = {"51": [{"index": 1, "lastViewedAt": NOW - 800 * DAY},
                                    {"index": 2, "lastViewedAt": NOW - 10 * DAY}]}
        self.srv = F.L.FakePlexServer(self.plex)
        self.addCleanup(self.srv.close)
        self.cfg["plex"]["url"] = self.srv.url
        self.cfg["leaving_soon"]["libraries"]["sonarr"]["per_season"] = True
        self.write_cfg()
        self.entry("sonarr", "tvdb:501", 1, "51", seasons=[1])
        self.save_state()

    def test_a_season_already_unmonitored_does_not_hold_the_series_for_good(self):
        """1.2.8 (L1-6): season 1 was unmonitored by the tool, then per_season went off. The series is offered as new, on its new date"""
        self.plex.seasons["51"][1]["lastViewedAt"] = self.plex.items["51"]["lastViewedAt"] = NOW - 800 * DAY
        self.entry("sonarr", "tvdb:501", 1, "51", seasons=[1], unmonitored_at=NOW - DAY, unmonitored_seasons=[1])
        self.save_state()
        self.cfg["leaving_soon"]["libraries"]["sonarr"]["per_season"] = False
        self.write_cfg()
        rc, _r, out = self.run_cmd(T.cmd_leaving_soon, apply=True, show=0, undo=None, title=None)
        e = self.state()["instances"]["sonarr"]["entries"]["tvdb:501"]
        self.assertEqual((rc, e["status"], "unmonitored_at" in e, "unmonitored_seasons" in e), (0, "in", False, False), out)
        self.assertEqual(self.ls_delete("sonarr:tvdb:501", understood=True)[0], 2)               # its new days have to pass
        self.entries["sonarr"]["tvdb:501"] = dict(e, deadline=NOW - DAY)
        self.save_state()
        rc, res, _ = self.ls_delete("sonarr:tvdb:501", understood=True)
        self.assertEqual((rc, len(self.deletes(self.sonarr))), (0, 1), res)

    def test_per_season_turned_off_starts_a_new_grace_period(self):
        """1.2.8 (H1-4): season 1 was announced, the whole series would leave now, on the old date"""
        self.plex.seasons["51"][1]["lastViewedAt"] = self.plex.items["51"]["lastViewedAt"] = NOW - 800 * DAY
        entry = lambda: self.state()["instances"]["sonarr"]["entries"]["tvdb:501"]            # noqa: E731
        was = entry()
        self.assertLess(was["deadline"], NOW)
        sync = lambda: self.run_cmd(T.cmd_leaving_soon, apply=True, show=0, undo=None, title=None)       # noqa: E731
        sync()
        self.assertEqual((entry()["seasons"], entry()["deadline"]), ([1], was["deadline"]))        # nothing changed: as it was
        self.cfg["leaving_soon"]["libraries"]["sonarr"]["per_season"] = False
        self.write_cfg()
        rc, _r, out = sync()
        got = entry()
        self.assertEqual((rc, got["status"], got["entered"]), (0, "in", was["entered"]), out)
        self.assertNotIn("seasons", got)
        self.assertGreater(got["deadline"], NOW + (self.cfg["leaving_soon"].get("grace_days") or 14) * DAY - 3600)
        self.assertFalse(got["warned"])
        rc, res, _ = self.ls_delete("sonarr:tvdb:501", understood=True)
        self.assertEqual((rc, self.deletes(self.sonarr)), (2, []), res)
        sync()
        self.assertEqual(entry()["deadline"], got["deadline"])                                      # once, not at each sync

    def test_a_season_monitored_again_starts_new_days(self):
        """1.2.11 (soon-5): Leaving Soon unmonitored season 1, somebody monitored it again. Unmonitored by hand later, it could
        be deleted at once"""
        for again in (True, False):
            self.sonarr.items[0]["seasons"][0]["monitored"] = again
            self.entry("sonarr", "tvdb:501", 1, "51", seasons=[1], unmonitored_at=NOW - DAY, unmonitored_seasons=[1])
            self.save_state()
            rc, _r, out = self.run_cmd(T.cmd_leaving_soon, apply=True, show=0, undo=None, title=None)
            e = self.state()["instances"]["sonarr"]["entries"]["tvdb:501"]
            self.assertEqual((rc, e["deadline"] > NOW + DAY, "unmonitored_at" in e), (0, again, not again), out)

    def test_a_file_with_an_unclear_answer_is_looked_up(self):
        real = self.sonarr.handle

        def handle(method, path, body, applied=[True]):
            if path == "/episodefile/70" and method == "GET":
                if any(f["id"] == 70 for f in self.sonarr.files):
                    return {"id": 70}
                raise RuntimeError("GET /episodefile/70: HTTP 404")
            if (method, path) == ("DELETE", "/episodefile/70"):
                if applied[0]:
                    real(method, path, body)
                raise TimeoutError("timed out")
            return real(method, path, body)
        self.sonarr.handle = handle
        rc, res, _ = self.ls_delete("sonarr:tvdb:501", understood=True)
        self.assertEqual(rc, 0, res)
        self.assertEqual([f["id"] for f in self.sonarr.files], [72])
        self.assertEqual(self.state()["instances"]["sonarr"]["entries"]["tvdb:501"]["deleted_seasons"], [1])

    def test_one_unread_series_does_not_stop_the_others(self):
        self.sonarr.items.append(F.series(2, "Show Two", 502, {1: (1, True)}))
        self.sonarr.files.append({"id": 80, "seriesId": 2, "seasonNumber": 1, "dateAdded": F.iso(NOW - 5 * DAY)})
        self.plex.show(52, "Show Two", 502, NOW - 800 * DAY)
        self.plex.seasons["52"] = [{"index": 1, "lastViewedAt": NOW - 800 * DAY}]
        real = self.sonarr.handle

        def handle(method, path, body):
            if path == "/history/series?seriesId=2":
                raise RuntimeError(f"GET {path}: HTTP 500")
            return real(method, path, body)
        self.sonarr.handle = handle
        m = self.model()
        c = T.leaving_soon_compute(m, self.clients(), T.ls_client(m, "plex"), T.leaving_soon_conf(m), ["sonarr"], NOW)
        self.assertEqual(list(c["sonarr"]["cands"]), ["tvdb:501"])
        self.assertIn("could not be read (GET /history/series", c["sonarr"]["why"]["tvdb:502"])

    def test_a_season_plex_stopped_listing_is_not_deleted(self):
        self.plex.seasons["51"][0]["index"] = 2011
        rc, msg, _ = self.ls_delete("sonarr:tvdb:501", understood=True)
        self.assertEqual((rc, self.deletes(self.sonarr)), (2, []), msg)
        self.assertIn("Plex doesn't list season 1", msg)

    def test_deletes_only_the_seasons_files_and_unmonitors_them(self):
        rc, res, _ = self.ls_delete("sonarr:tvdb:501", preview=True)
        self.assertEqual(res["preview"]["rows"][0]["seasons"], [1])
        self.assertEqual(res["preview"]["rows"][0]["size"], 2e9)
        rc, res, _ = self.ls_delete("sonarr:tvdb:501", understood=True)
        self.assertEqual(rc, 0, res)
        self.assertEqual(self.deletes(self.sonarr), [("DELETE", "/episodefile/70"), ("DELETE", "/episodefile/71")])
        self.assertTrue(res["message"].startswith("Deleted 1 season ("), res)              # 1.2.11: not "1 title(s)", the show stays
        self.assertEqual([f["seasonNumber"] for f in self.sonarr.files], [2])
        s = self.sonarr.items[0]
        self.assertTrue(s["monitored"])
        self.assertEqual({x["seasonNumber"]: x["monitored"] for x in s["seasons"]}, {1: False, 2: True})
        self.assertEqual([c for c in self.sonarr.calls if c[0] == "PUT"], [("PUT", "/series/1")])
        e = self.state()["instances"]["sonarr"]["entries"]["tvdb:501"]
        self.assertEqual(e["deleted_seasons"], [1])
        self.assertTrue(e["deleted_at"])

    def two_seasons(self):
        """both seasons are in Leaving Soon and match"""
        self.plex.seasons["51"][1]["lastViewedAt"] = NOW - 800 * DAY
        self.plex.show(51, "Show One", 501, NOW - 800 * DAY)
        for f in self.sonarr.files:
            f["dateAdded"] = F.iso(NOW - 900 * DAY)
        self.entry("sonarr", "tvdb:501", 1, "51", seasons=[1, 2])
        self.save_state()

    def confirm_page(self):
        _rc, res, _ = self.ls_delete("sonarr:tvdb:501", preview=True)
        html = S.render_ls_delete_confirm("delete", res["preview"], ["sonarr:tvdb:501"], False)
        return html, {k: re.findall(rf"name={k} value='([^']*)'", html) for k in ("sel", "seasons")}

    def test_the_press_deletes_only_the_seasons_the_page_listed(self):
        """season 2 was watched yesterday when the page was made, by the media server's answer then. By the press it matches"""
        self.two_seasons()
        self.plex.seasons["51"][1]["lastViewedAt"] = NOW - DAY
        html, form = self.confirm_page()
        self.assertIn("season 1", html.lower())
        self.assertEqual(form, {"sel": ["sonarr:tvdb:501"], "seasons": ["sonarr:tvdb:501=1:2000000000"]})
        self.two_seasons()
        self.assertEqual(self.confirm_page()[1]["seasons"], ["sonarr:tvdb:501=1:2000000000,2:1000000000"])                 # now it would list both
        rc, res, _ = self.ls_delete(*form["sel"], shown=form["seasons"], understood=True)
        self.assertEqual(rc, 0, res)
        self.assertEqual([f["seasonNumber"] for f in self.sonarr.files], [2])
        self.assertIn("2.0 GB", res["message"])
        self.assertEqual({x["seasonNumber"]: x["monitored"] for x in self.sonarr.items[0]["seasons"]}, {1: False, 2: True})

    def test_a_season_listed_on_the_page_that_no_longer_matches_stays(self):
        self.two_seasons()
        form = self.confirm_page()[1]
        self.assertEqual(form["seasons"], ["sonarr:tvdb:501=1:2000000000,2:1000000000"])
        self.plex.seasons["51"][1]["lastViewedAt"] = NOW - 100 * DAY
        rc, res, _ = self.ls_delete(*form["sel"], shown=form["seasons"], understood=True)
        self.assertEqual((rc, [f["seasonNumber"] for f in self.sonarr.files]), (0, [2]), res)

    def test_a_press_without_the_seasons_is_refused(self):
        for shown, why in (([], "didn't list what would be deleted"), (["sonarr:tvdb:501=2:1000000000"], "none of the seasons on the confirm page"),
                           (["sonarr:tvdb:501="], "--shown"), (["sonarr:tvdb:501=1;2"], "--shown"), (["sonarr:tvdb:501=1\n"], "--shown")):
            rc, res, _ = self.ls_delete("sonarr:tvdb:501", shown=shown, understood=True)
            self.assertEqual((rc, self.deletes(self.sonarr)), (2, []), shown)
            self.assertIn(why, res)
        self.cfg["leaving_soon"]["libraries"]["sonarr"]["per_season"] = False         # the page listed a season; now all would go
        self.write_cfg()
        self.entry("sonarr", "tvdb:501", 1, "51")
        self.save_state()
        self.plex.show(51, "Show One", 501, NOW - 800 * DAY)
        rc, res, _ = self.ls_delete("sonarr:tvdb:501", shown=["sonarr:tvdb:501=1:2000000000,2:1000000000"], understood=True)     # every season it has
        self.assertEqual((rc, self.deletes(self.sonarr)), (2, []), res)
        self.assertIn("didn't list what would be deleted now", res)
        rc, res, _ = self.ls_delete("sonarr:tvdb:501", understood=True)
        self.assertEqual((rc, len(self.deletes(self.sonarr))), (0, 1), res)                          # a page that said the whole show

    def test_a_season_whose_size_changed_since_the_page_stays(self):
        """1.3.0 (deletes-4): a better copy came in while the confirm page was open. One season's change keeps the whole press out"""
        self.two_seasons()
        form = self.confirm_page()[1]
        season = self.sonarr.items[0]["seasons"][0]["statistics"]
        season["sizeOnDisk"] = 9e9
        rc, res, _ = self.ls_delete(*form["sel"], shown=form["seasons"], understood=True)
        self.assertEqual((rc, self.deletes(self.sonarr)), (2, []), res)
        self.assertIn("another size", res)
        self.assertEqual(self.confirm_page()[1]["seasons"], ["sonarr:tvdb:501=1:9000000000,2:1000000000"])
        # and once more right before the delete
        form, real = self.confirm_page()[1], T.ls_only_shown

        def then(*a):
            got = real(*a)
            season["sizeOnDisk"] = 8e9
            return got
        with mock.patch.object(T, "ls_only_shown", then):
            rc, res, _ = self.ls_delete(*form["sel"], shown=form["seasons"], understood=True)
        self.assertEqual((rc, self.deletes(self.sonarr)), (2, []), res)
        self.assertIn("another size", res)

    def test_a_confirm_page_from_before_the_update_is_refused(self):
        self.two_seasons()
        rc, res, _ = self.ls_delete("sonarr:tvdb:501", shown=["sonarr:tvdb:501=1,2"], understood=True)
        self.assertEqual((rc, self.deletes(self.sonarr)), (2, []), res)
        self.assertIn("didn't list what would be deleted now: open it again", res)

    def test_a_new_season_does_not_widen_the_delete(self):
        """keep_latest_episodes keeps season 2 on the page. Season 3 arrives before the press, so season 2 matches then"""
        self.cfg["leaving_soon"]["libraries"]["sonarr"]["keep_latest_episodes"] = 1
        self.write_cfg()
        self.two_seasons()
        form = self.confirm_page()[1]
        self.assertEqual(form["seasons"], ["sonarr:tvdb:501=1:2000000000"])
        new = F.series(1, "Show One", 501, {3: (1, True)})["seasons"][0]
        self.sonarr.items[0]["seasons"].append(new)
        self.sonarr.files.append({"id": 73, "seriesId": 1, "seasonNumber": 3, "dateAdded": F.iso(NOW - 0.1 * DAY)})
        self.plex.seasons["51"].append({"index": 3})
        self.assertEqual(self.confirm_page()[1]["seasons"], ["sonarr:tvdb:501=1:2000000000,2:1000000000"])                 # a new page would list both
        rc, res, _ = self.ls_delete(*form["sel"], shown=form["seasons"], understood=True)
        self.assertEqual((rc, [f["seasonNumber"] for f in self.sonarr.files]), (0, [2, 3]), res)

    def test_a_season_leaving_soon_never_unmonitored_is_not_monitored_again(self):
        """a delete that stopped after season 1 was unmonitored: season 2 was monitored all along"""
        self.plex.show(51, "Show One", 501, NOW - 800 * DAY)
        self.sonarr.items[0]["seasons"][0]["monitored"] = False
        for ours, ok in (([1, 2], False), ([1], True)):
            self.entry("sonarr", "tvdb:501", 1, "51", seasons=[1, 2], unmonitored_at=NOW - DAY, unmonitored_seasons=ours)
            self.save_state()
            both = {n: {"added": NOW - 900 * DAY, "last": NOW - 800 * DAY, "played": True} for n in (1, 2)}
            with mock.patch.object(T, "ls_season_data", lambda *a: both), \
                    mock.patch.object(T, "ls_last_played_now", lambda *a, **k: None):
                rc, res, _ = self.ls_delete("sonarr:tvdb:501", understood=True)
            self.assertEqual(rc == 0, ok, res)
            if not ok:
                self.assertIn("monitored again", res)
        self.assertEqual(len(self.deletes(self.sonarr)), 3)
        self.assertEqual(self.state()["instances"]["sonarr"]["entries"]["tvdb:501"]["unmonitored_seasons"], [1, 2])

    def _episodes(self):
        self.sonarr.episodes = [{"id": 900 + i, "seriesId": 1, "seasonNumber": sn, "monitored": True}
                                for i, sn in enumerate((1, 1, 2))]

    def test_season_delete_reads_each_episodes_flag(self):
        self._episodes()
        rc, res, _ = self.ls_delete("sonarr:tvdb:501", understood=True)
        self.assertEqual(rc, 0, res)
        self.assertEqual([(e["seasonNumber"], e["monitored"]) for e in self.sonarr.episodes],
                         [(1, False), (1, False), (2, True)])

    def test_season_delete_refuses_when_an_episode_stays_monitored(self):
        self._episodes()
        self.sonarr.cascade = False             # an arr that moved the season's flag but not its episodes
        rc, res, _ = self.ls_delete("sonarr:tvdb:501", understood=True)
        self.assertEqual(self.deletes(self.sonarr), [])
        self.assertEqual([f["seasonNumber"] for f in self.sonarr.files], [1, 1, 2])
        self.assertIn("still monitored", json.dumps(res))
        # recorded at once: the next sync keeps the title in the list instead of dropping it as "not monitored"
        self.assertTrue(self.state()["instances"]["sonarr"]["entries"]["tvdb:501"].get("unmonitored_at"))

    def test_season_already_unmonitored_with_monitored_episodes_says_the_fix(self):
        # review 1.0.9: the season's flag is already off, so no PUT changes it and Sonarr never sets its episodes;
        # the refusal repeats every run, so it says how to fix it, plainly
        self._episodes()
        for s in self.sonarr.items[0]["seasons"]:
            if s["seasonNumber"] == 1:
                s["monitored"] = False
        rc, res, _ = self.ls_delete("sonarr:tvdb:501", understood=True)
        self.assertEqual(self.deletes(self.sonarr), [])
        self.assertEqual([c for c in self.sonarr.calls if c[0] == "PUT"], [])
        words = json.dumps(res)
        self.assertIn("2 of their episodes are still monitored; no file deleted", words)
        self.assertIn(json.dumps(T.LS_EPISODES_FIX)[1:-1], words)
        self.assertIn("switch those episodes to unmonitored", T.LS_EPISODES_FIX)
        with open(os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "docs",
                               "leaving-soon.md"), encoding="utf-8") as fh:
            doc = fh.read()
        self.assertIn("switch those episodes to unmonitored", doc)
        self.assertIn("That stop repeats every run until you fix it", doc)

    def test_seerr_kept_for_a_season_delete(self):
        self.cfg["seerr"] = {"url": "http://seerr.invalid", "api_key_env": "SEERR_API_KEY"}
        self.write_cfg()
        rc, res, _ = self.ls_delete("sonarr:tvdb:501", understood=True, seerr_clear=True)
        self.assertEqual(rc, 0, res)
        self.assertIn("kept its request", res["message"])


class SecondServer(F.LsBase):
    """1.2.8 (F-1): a play on another media server than the library's own keeps a title, for the rules, on the confirm page and
    right before the delete. KIND is the Jellyfin or Emby beside Plex; OWN the server Leaving Soon's libraries use"""
    KIND, OWN = "jellyfin", "plex"

    def setUp(self):
        super().setUp()
        self.ms = M.FakeMS(self.KIND)
        self.mss = M.FakeMSServer(self.ms)
        self.addCleanup(self.mss.close)
        env = mock.patch.dict(os.environ, {"JELLYFIN_API_KEY": M.KEY["jellyfin"], "EMBY_API_KEY": M.KEY["emby"]})
        env.start()
        self.addCleanup(env.stop)
        self.cfg[self.KIND] = {"url": self.mss.url, "sections": ["Movies", "Shows"]}
        libs = self.cfg["leaving_soon"]["libraries"]
        libs["radarr"]["server"] = libs["sonarr"]["server"] = self.OWN
        if self.OWN != "plex":
            libs["sonarr"]["section"] = "Shows"
        self.write_cfg()
        self.ids = [self.ms.movie(10 + i, t, 100 + i, NOW - 900 * DAY, year=2000 + i)
                    for i, t in enumerate(("Alpha", "Bravo", "Charlie", "Delta"), 1)]
        self.show = self.ms.series(50, "Show One", 501)
        self.eps = [self.ms.episode(60 + i, self.show, s, i, NOW - 900 * DAY) for i, s in ((1, 1), (2, 1), (3, 2))]
        for x in self.ids + self.eps:
            self.ms.play(x, NOW - 800 * DAY)
        if self.OWN != "plex":
            self.plex.movie("31", "Zulu", 199, last=NOW - 800 * DAY, section="3")       # no library there is empty
            for i, x in enumerate(self.ids, 1):
                self.entry("radarr", f"tmdb:{100 + i}", i, x)
            self.entry("sonarr", "tvdb:501", 1, self.show)
            self.save_state()
            self.ms.items[M.hexid(990)] = {"Id": M.hexid(990), "Name": "Leaving Soon", "Type": "BoxSet",
                                           "_members": self.ids + [self.show], "_lib": None}

    def play(self, what, ago=1):
        """watched on the other server: "movie" (Alpha) or "show\""""
        if self.OWN == "plex":
            self.ms.play(self.ids[0] if what == "movie" else self.eps[2], NOW - ago * DAY, uid=M.UID2)
        else:
            self.plex.items["11" if what == "movie" else "51"]["lastViewedAt"] = NOW - ago * DAY

    OTHER = property(lambda self: "Plex" if self.OWN != "plex" else self.KIND.title())

    def refused(self, sel, why):
        rc, res, _ = self.ls_delete(sel, preview=True)
        self.assertEqual((rc, res["preview"]["rows"]), (0, []))
        self.assertIn(why, res["preview"]["refused"][0]["why"])
        rc, res, _ = self.ls_delete(sel, understood=True)
        self.assertEqual(rc, 2)
        self.assertEqual(self.deletes(self.radarr) + self.deletes(self.sonarr), [])

    def test_a_play_on_the_other_server_keeps_it(self):
        for what, sel in (("movie", "radarr:tmdb:101"), ("show", "sonarr:tvdb:501")):
            self.play(what)
            self.refused(sel, f"last played 1 d ago on {self.OTHER}")
        rc, res, _ = self.ls_delete("radarr:tmdb:102", understood=True)            # nobody watched this one anywhere
        self.assertIsInstance(res, dict, res)
        self.assertEqual((rc, res["deleted"]), (0, 1), res)

    def test_a_play_on_an_episode_without_a_file_there_keeps_the_show(self):
        """1.2.8 (short-1): watched, then its file deleted there. Jellyfin leaves that episode out when it is asked for the show's
        episodes, so only the read of the whole library finds the play"""
        if self.OWN == "plex":
            self.play("show")
            self.ms.items[self.eps[2]]["LocationType"] = "Virtual"
            asked = self.ms.query({"ParentId": self.show, "IncludeItemTypes": "Episode"}, M.UID2)["Items"]
            self.assertEqual([x["Id"] for x in asked], self.eps[:2])                                 # the fake answers that way
            self.refused("sonarr:tvdb:501", f"last played 1 d ago on {self.OTHER}")

    def test_the_sync_takes_it_out_again(self):
        self.play("movie")
        rc, _res, out = self.run_cmd(T.cmd_leaving_soon, apply=True, show=0, undo=None, title=None)
        self.assertEqual(rc, 0, out)
        e = self.state()["instances"]["radarr"]["entries"]
        self.assertEqual((e["tmdb:101"]["status"], e["tmdb:102"]["status"]), ("removed", "in"))
        self.assertIn(self.OTHER, e["tmdb:101"]["left_why"])

    def test_a_play_there_keeps_the_other_movies_of_its_collection(self):
        """1.2.8 (deletes-1): keep_franchise_watched_days saw the library's own server and Tautulli only"""
        for it in self.radarr.items[:2]:                                   # Alpha and Bravo
            it["collection"] = {"tmdbId": 9}
        self.play("movie")
        self.assertEqual(self.ls_delete("radarr:tmdb:102", preview=True)[1]["preview"]["refused"], [])       # the rule is off
        self.cfg["leaving_soon"]["libraries"]["radarr"]["keep_franchise_watched_days"] = 90
        self.write_cfg()
        self.refused("radarr:tmdb:102", "Alpha, in the same collection, was played 1 d ago")
        rc, res, _ = self.ls_delete("radarr:tmdb:103", understood=True)            # not of that collection
        self.assertIsInstance(res, dict, res)
        self.assertEqual((rc, res["deleted"]), (0, 1), res)

    def test_a_play_there_never_picks_a_title(self):
        """watched only there, 400 days ago: not "never played", and no "watched over 365 days ago" on its own server"""
        lib = self.cfg["leaving_soon"]["libraries"]["radarr"]
        lib.update(watched_more_than_days=365, never_played_added_more_than_days=180)
        self.write_cfg()
        self.play("movie", 400)
        if self.OWN == "plex":
            self.plex.items["11"]["lastViewedAt"] = None
        else:
            self.ms.played = {k: v for k, v in self.ms.played.items() if k[1] != self.ids[0]}
        self.refused("radarr:tmdb:101", f"last played 400 d ago on {self.OTHER}")

    def test_a_play_while_the_confirm_page_is_open(self):
        """the last read, right before the delete: watched there since the lists were read"""
        comp = T.leaving_soon_compute
        with mock.patch.object(T, "leaving_soon_compute", lambda *a, **k: (comp(*a, **k), self.play("movie", 0))[0]):
            rc, res, _ = self.ls_delete("radarr:tmdb:101", understood=True)
        self.assertEqual((rc, self.deletes(self.radarr)), (2, []))
        self.assertIn("read again just now", res)

    def test_playing_there_right_now(self):
        if self.OWN == "plex":
            self.ms.sessions = [{"NowPlayingItem": {"Id": self.ids[0]}}]
        else:
            self.plex.sessions = [{"ratingKey": "11"}]
        rc, res, _ = self.ls_delete("radarr:tmdb:101", understood=True)
        self.assertEqual((rc, self.deletes(self.radarr)), (2, []))
        self.assertIn("read again just now", res)

    def test_a_server_that_is_off_stops_the_delete_and_says_which(self):
        fake = self.ms if self.OWN == "plex" else self.plex
        real = fake.handle
        lists = "/Items" if self.OWN == "plex" else "/library/sections"
        for case, got in (("down", (500, {})), ("no list", (200, {}))):
            fake.handle = lambda m, p, *a, got=got: got if lists in p else real(m, p, *a)
            for how in ({"preview": True}, {"understood": True}):
                rc, res, _ = self.ls_delete("radarr:tmdb:101", **how)
                self.assertEqual(rc, 2, case)
                self.assertIn(f"{self.OTHER}'s plays couldn't be read, and one there can keep a title", res)
                self.assertIn(f"To leave {self.OTHER} out, turn its Read watch history off on Settings", res)
            rc, _r, out = self.run_cmd(T.cmd_leaving_soon, apply=True, show=0, undo=None, title=None)
            self.assertEqual(rc, 1, case)
            self.assertIn(f"{self.OTHER}'s plays couldn't be read", out)
        self.assertEqual(self.deletes(self.radarr), [])
        self.assertEqual(self.state()["instances"]["radarr"]["entries"]["tmdb:101"]["status"], "in")

    def test_a_server_that_lists_nothing_is_not_one_where_nobody_watched(self):
        """1.2.8 (L1-2): no library at all, or its libraries are empty (their disk is away)"""
        ms, items = self.OWN == "plex", self.ms.items if self.OWN == "plex" else self.plex.items
        fake = self.ms if ms else self.plex
        real, kept = fake.handle, dict(items)
        none = (200, []) if ms else (200, {"MediaContainer": {"size": 0}})
        at = "/Library/VirtualFolders" if ms else "/library/sections"

        def no_library(m, p, *a):
            return none if p.removeprefix("/emby") == at else real(m, p, *a)
        for case, why in (("no library", "it lists no movie or TV library"), ("empty", "its library Movies lists no title (its disk may be away)")):
            if case == "no library":
                fake.handle = no_library
            else:
                fake.handle = real
                items.clear()
            for how in ({"preview": True}, {"understood": True}):
                rc, res, _ = self.ls_delete("radarr:tmdb:101", **how)
                self.assertEqual(rc, 2, case)
                self.assertIn(why, res)
        self.assertEqual(self.deletes(self.radarr), [])
        items.update(kept)
        self.assertEqual(self.ls_delete("radarr:tmdb:101", understood=True)[0], 0)

    def test_the_way_out_is_said_before_a_long_error(self):
        """1.2.8 (L1-3): the confirm page shows the start of the message"""
        with mock.patch.object(T, "ls_plex_section", side_effect=RuntimeError("x" * 300)):
            m = self.model()
            with self.assertRaises(RuntimeError) as cm:
                T.ls_other_plays(m, T.leaving_soon_conf(m), ["radarr"])
        self.assertIn("on Settings → Integrations", str(cm.exception)[:200])

    def test_a_server_with_only_movies_does_not_stop_the_shows(self):
        if self.OWN == "plex":
            self.ms.libs = [x for x in self.ms.libs if x["CollectionType"] != "tvshows"]
        else:
            real = self.plex.handle
            self.plex.handle = lambda m, p, *a: (200, {"MediaContainer": {"Directory": [
                {"key": "1", "title": "Movies", "type": "movie"}]}}) if p == "/library/sections" else real(m, p, *a)
        m = self.model()
        conf = T.leaving_soon_conf(m)
        with self.patched():
            _others, notes = T.ls_other_plays(m, conf, ["radarr", "sonarr"])
        self.assertEqual([(k, w) for _s, k, w, _warn in notes],
                         [("show", f"{self.OTHER} has no TV library, so no play there can keep a title here.")])
        rc, res, _ = self.ls_delete("sonarr:tvdb:501", understood=True)
        self.assertEqual(rc, 0, res)

    def test_a_title_the_other_server_does_not_have(self):
        if self.OWN == "plex":
            self.ms.items.pop(self.ids[0])
        else:
            self.plex.items.pop("11")
        rc, res, _ = self.ls_delete("radarr:tmdb:101", understood=True)
        self.assertEqual((rc, res["deleted"]), (0, 1), res)


class SameServer(F.LsBase):
    """1.3.2 (opt-150): the same movie in a second library of the library's own Plex (4K beside HD)"""
    def setUp(self):
        super().setUp()
        self.plex.movie("911", "Alpha in another name", 101, last=NOW - 800 * DAY, section="3")

    def preview(self, sel="radarr:tmdb:101"):
        rc, res, _ = self.ls_delete(sel, preview=True)
        self.assertEqual(rc, 0, res)
        p = res["preview"]
        return [r["key"] for r in p["rows"]], [r["why"] for r in p["refused"]]

    def test_a_play_in_the_other_library_keeps_it(self):
        self.assertEqual(self.preview(), (["tmdb:101"], []))
        self.plex.items["911"]["lastViewedAt"] = NOW - DAY
        rows, why = self.preview()
        self.assertEqual(rows, [])
        self.assertIn("last played 1 d ago in another library on Plex", why[0])
        rc, _res, _ = self.ls_delete("radarr:tmdb:101", understood=True)
        self.assertEqual((rc, self.deletes(self.radarr)), (2, []))
        self.assertEqual(self.preview("radarr:tmdb:102"), (["tmdb:102"], []))
        rc, _res, out = self.run_cmd(T.cmd_leaving_soon, apply=True, show=0, undo=None, title=None)
        self.assertEqual(rc, 0, out)
        self.assertEqual(self.state()["instances"]["radarr"]["entries"]["tmdb:101"]["status"], "removed")

    def test_it_never_picks_a_title_and_an_undated_play_keeps_it(self):
        self.plex.items["11"]["lastViewedAt"] = NOW - DAY
        self.assertEqual(self.preview()[0], [])                        # played here, long ago there
        self.plex.items["11"]["lastViewedAt"] = NOW - 800 * DAY
        self.plex.items["911"].update(lastViewedAt=None, viewCount=1)
        self.assertIn("another library on Plex has it too and can't say when it was last played", self.preview()[1][0])

    def test_a_play_while_the_confirm_page_is_open(self):
        comp = T.leaving_soon_compute
        for now_ in ("played", "playing"):
            def late(*a, now_=now_, **k):
                got = comp(*a, **k)
                if now_ == "played":
                    self.plex.items["911"]["lastViewedAt"] = NOW
                else:
                    self.plex.items["911"]["lastViewedAt"] = NOW - 800 * DAY
                    self.plex.sessions = [{"ratingKey": "911"}]
                return got
            with mock.patch.object(T, "leaving_soon_compute", late):
                rc, res, _ = self.ls_delete("radarr:tmdb:101", understood=True)
            self.assertEqual((rc, self.deletes(self.radarr)), (2, []), now_)
            self.assertIn("read again just now", res)
            self.plex.items["911"]["lastViewedAt"] = NOW - 800 * DAY

    def test_an_unread_library_stops_and_an_empty_one_is_said(self):
        self.plex.items.pop("911")
        rc, res, _ = self.ls_delete("radarr:tmdb:101", preview=True)
        self.assertEqual((rc, len(res["preview"]["rows"])), (0, 1))
        self.assertIn("Plex's library Other lists no title, so no play there can keep a title here.", str(res["preview"]))
        real = self.plex.handle
        self.plex.handle = lambda m, p, *a: (500, {}) if p == "/library/sections/3/all" else real(m, p, *a)
        for how in ({"preview": True}, {"understood": True}):
            rc, res, _ = self.ls_delete("radarr:tmdb:101", **how)
            self.assertEqual(rc, 2)
            self.assertIn("Plex's other libraries couldn't be read, and a play there can keep a title", res)
        self.assertEqual(self.deletes(self.radarr), [])

    def test_plex_with_its_watch_history_off_gives_only_its_own_library(self):
        self.plex.items["911"]["lastViewedAt"] = NOW - DAY
        self.cfg["plex"]["watch_history"] = False
        self.write_cfg()
        self.assertEqual(self.preview(), (["tmdb:101"], []))

    def test_the_page_has_words_for_it(self):
        self.assertEqual(S.ls_skip_words("last played N d ago in another library on Plex"), "played in another library of your media server")
        self.assertEqual(S.ls_skip_words("another library on Plex has it too and can't say when it was last played"),
                         "another library of your media server has it and keeps no date of its last play")


class NoListOfLibraries:
    """for the classes whose other server is a Jellyfin or an Emby"""
    def test_an_answer_without_a_list_of_libraries_is_said_as_that(self):
        """1.2.8: not "no library": the message says what was wrong with the answer"""
        real = self.ms.handle
        self.ms.handle = lambda m, p, *a: (200, {}) if p.removeprefix("/emby") == "/Library/VirtualFolders" else real(m, p, *a)
        rc, res, _ = self.ls_delete("radarr:tmdb:101", understood=True)
        self.assertEqual((rc, self.deletes(self.radarr)), (2, []))
        self.assertIn("the answer has no list of libraries", res)


class SecondServerEmby(NoListOfLibraries, SecondServer):
    KIND = "emby"


class SecondServerPlex(SecondServer):
    """the libraries are on Jellyfin, and Plex is the other one"""
    OWN = "jellyfin"

    def test_a_play_in_another_library_on_the_same_jellyfin_keeps_it(self):
        """1.3.2 (opt-150)"""
        self.ms.libs.append({"Name": "Movies 4K", "CollectionType": "movies", "ItemId": "d" * 32, "Locations": ["/4k"]})
        twin = self.ms.movie(77, "Alpha", 101, NOW - 900 * DAY, year=2001)
        self.ms.items[twin]["_lib"] = "d" * 32
        self.ms.play(twin, NOW - 800 * DAY)
        self.assertEqual(self.ls_delete("radarr:tmdb:101", preview=True)[1]["preview"]["refused"], [])
        self.ms.play(twin, NOW - DAY, uid=M.UID2)
        self.refused("radarr:tmdb:101", "last played 1 d ago in another library on Jellyfin")

    def test_a_library_on_the_same_jellyfin_that_is_not_read_is_said(self):
        """1.3.2 (S3): as on another server, by the sync and on the Delete confirm"""
        self.ms.libs += [{"Name": "Everything", "CollectionType": None, "ItemId": "e" * 32, "Locations": ["/a"]},
                         {"Name": "Home", "CollectionType": "homevideos", "ItemId": "f" * 32, "Locations": ["/h"]}]
        said = [f"Jellyfin's library {x}: it isn't read, so no play there can keep a title here." for x in
                ("Everything mixes movies and TV", "Home is one for home videos")]
        got = self.ls_delete("radarr:tmdb:101", preview=True)[1]["preview"]
        self.assertEqual([got["uncounted"].count(x) for x in said], [1, 1], got["uncounted"])
        rc, _r, out = self.run_cmd(T.cmd_leaving_soon, apply=True, show=0, undo=None, title=None)
        self.assertEqual(rc, 0, out)
        for x in said:
            self.assertIn(x, out)

    def leave_plex_out(self, off=False):
        self.cfg["plex"]["watch_history"] = off
        self.write_cfg()

    def test_plex_left_out_is_not_asked_and_the_pages_say_so(self):
        """1.2.8: Read watch history off. A Plex that is off no longer stops the sync or the delete"""
        self.play("movie")
        asked = []
        self.plex.handle = lambda m, p, *a: (asked.append(p), (500, {}))[1]
        self.leave_plex_out()
        said = "Plays on Plex aren't counted for libraries on Jellyfin: Read watch history is off for it. " + T.LS_PLEX_NOW
        rc, res, _ = self.ls_delete("radarr:tmdb:101", preview=True)
        self.assertEqual((rc, [r["key"] for r in res["preview"]["rows"]], res["preview"]["uncounted"]), (0, ["tmdb:101"], [said]))
        self.assertIn(S._e(said), S.render_ls_delete_confirm("delete", res["preview"], ["radarr:tmdb:101"], False))
        self.assertIn(S._e(said), S.render_leaving_soon({"enabled": True, "grace_days": 14, "uncounted": T.ls_uncounted_plays(self.cfg)}))
        rc, _r, out = self.run_cmd(T.cmd_leaving_soon, apply=True, show=0, undo=None, title=None)
        self.assertEqual((rc, asked), (0, []), out)
        with mock.patch.object(T, "ls_judge", return_value=(True, "old", 1)):         # no answer: it stops nothing, and is asked once
            rc, res, _ = self.ls_delete("radarr:tmdb:101", "radarr:tmdb:102", understood=True)
        self.assertEqual((rc, res["deleted"], asked), (0, 2, ["/status/sessions"]), res)

    def test_a_title_playing_on_a_plex_that_was_left_out_is_not_deleted(self):
        self.leave_plex_out()
        self.plex.items["11"]["title"] = "Another Name"
        ep = {"type": "episode", "ratingKey": "990", "grandparentRatingKey": "51"}
        for case, sel, now in (
                ("by its id", "radarr:tmdb:101", {"type": "movie", "ratingKey": "11", "title": "Another Name"}),
                ("by its name", "radarr:tmdb:101", {"type": "movie", "ratingKey": "9999", "title": "Alpha", "year": 2001}),
                ("an episode", "sonarr:tvdb:501", dict(ep, grandparentTitle="Another Name")),
                ("beside one that can't be told", "sonarr:tvdb:501", [{"type": "episode", "grandparentRatingKey": "9999"}, ep])):
            self.plex.sessions = now if isinstance(now, list) else [now]
            rc, res, _ = self.ls_delete(sel, understood=True)
            self.assertEqual((rc, self.deletes(self.radarr) + self.deletes(self.sonarr)), (2, []), case)
            self.assertIn("it is playing on Plex now; not deleted", res, case)
        self.plex.sessions = [{"type": "movie", "ratingKey": "12", "title": "Bravo", "year": 2002}]
        rc, res, _ = self.ls_delete("radarr:tmdb:101", understood=True)            # another title plays
        self.assertEqual((rc, res["deleted"]), (0, 1), res)

    def test_the_look_at_what_plays_comes_before_the_last_read_of_the_library(self):
        self.leave_plex_out()
        order, look, read = [], T.ls_playing_on_plex, T.ls_last_played_now
        with mock.patch.object(T, "ls_playing_on_plex", lambda *a, **k: (order.append("Plex"), look(*a, **k))[1]), \
                mock.patch.object(T, "ls_last_played_now", lambda *a, **k: (order.append("library"), read(*a, **k))[1]):
            self.assertEqual(self.ls_delete("radarr:tmdb:102", understood=True)[0], 0)
        self.assertEqual(order, ["Plex", "library"])

    def test_the_untouched_switch_sends_no_extra_request(self):
        real, asked = self.plex.handle, []
        self.plex.handle = lambda m, p, *a: (asked.append(p), real(m, p, *a))[1]
        self.assertEqual(self.ls_delete("radarr:tmdb:102", understood=True)[0], 0)
        self.assertEqual(asked.count("/status/sessions"), 1)                       # the read every server gets (ls_last_played_now)

    def test_plex_is_left_out_only_by_false(self):
        self.play("movie")
        for on in (None, True):
            self.leave_plex_out(on)
            self.refused("radarr:tmdb:101", "last played 1 d ago on Plex")
        for bad in ("no", 0):
            self.leave_plex_out(bad)
            with self.assertRaises(T.Abort) as cm:
                self.model()
            self.assertIn("plex.watch_history must be true or false", str(cm.exception))

    def test_tautullis_play_still_counts_by_name_with_plex_left_out(self):
        self.leave_plex_out()
        self.cfg["tautulli"] = {"url": "http://t", "api_key_env": "TAUTULLI_API_KEY"}
        self.assertEqual(T.ls_uncounted_plays(self.cfg), [
            "Plex's own plays aren't counted for libraries on Jellyfin: Read watch history is off for it. Plays that Tautulli has still "
            "count when the title has the same name there. " + T.LS_PLEX_NOW])
        self.cfg.pop("tautulli")
        m = self.model()
        conf = T.leaving_soon_conf(m)
        with self.patched():
            clients = T.connect(m, ["radarr"])
            title = next((x["title"], x["year"]) for x in clients["radarr"][0].get("/movie") if x["tmdbId"] == 101)
            for last, kept in ((NOW - DAY, True), (None, False)):
                watch = {T._watch_key("movie", *title): {"last": last, "plays": 1}} if last else {}
                comp = T.leaving_soon_compute(m, clients, T.ls_client(m, "jellyfin"), conf, ["radarr"], NOW, watch,
                                              None, {"more": T._ls_more_inputs(m, conf, ["radarr"], NOW)})
                self.assertEqual("tmdb:101" not in comp["radarr"]["cands"], kept, comp["radarr"]["why"])

    def test_played_on_a_day_plex_does_not_know(self):
        self.plex.items["11"].update(lastViewedAt=None, viewCount=2)
        self.refused("radarr:tmdb:101", "Plex has it too and can't say when it was last played")


    def test_titles_without_an_id_there_are_counted(self):
        """1.2.8 (plays-2)"""
        self.plex.items["11"]["Guid"] = [{"id": "imdb://tt0000101"}]
        self.play("movie")
        _rc, res, _ = self.ls_delete("radarr:tmdb:101", preview=True)
        self.assertIn("1 movie(s) with no tmdb id in Plex: a play of one there can't keep a title here.", res["preview"]["uncounted"])

    def test_tautullis_play_of_the_item_counts_when_the_names_differ(self):
        """1.2.8 (plays-5): someone else watched it on Plex, where it has another title"""
        plex = {"tmdb:101": [{"rk": "11", "last": None, "played": False}]}
        seen = []

        def own(*a, **k):
            seen.append((a[-1] or {}).get("last_now"))
            return (False, "played", None) if seen[-1] else (True, "old", 1)
        with mock.patch.object(T, "_ls_judge_own", own):
            for watch, want in (({T._plex_key("11"): {"last": NOW - DAY}}, (False, "last played 1 d ago on Plex", None)),
                                ({T._plex_key("12"): {"last": NOW - DAY}}, (True, "old", 1)), (None, (True, "old", 1))):
                got = T.ls_judge(None, "radarr", "radarr", {"tmdbId": 101}, {}, {}, {}, watch, None, NOW, 365, {"others": {"plex": plex}})
                self.assertEqual(got, want)
        self.assertEqual(seen, [None, NOW - DAY, None, None])

    def test_the_plays_of_other_plex_accounts_are_not_seen_without_tautulli(self):
        """1.2.8 (L1-1): Plex dates only the token's account's plays, so the confirm page says it"""
        words = ("On Plex only the plays of the account its token belongs to are counted for libraries on Jellyfin. Add Tautulli to "
                 "count everyone's.")
        _rc, res, _ = self.ls_delete("radarr:tmdb:101", preview=True)
        self.assertEqual(res["preview"]["uncounted"][0], words)
        self.assertIn(S._e(words), S.render_ls_delete_confirm("delete", res["preview"], ["radarr:tmdb:101"], False))
        self.assertEqual(T.ls_uncounted_plays(dict(self.cfg, tautulli={"url": "http://t"})), [])


class RequestedSince(F.LsBase):
    """1.3.0 (F13-2): no rule here looks at requests"""

    def test_a_request_after_it_entered_stops_its_delete(self):
        for last, why in ((NOW - DAY, "requested in Seerr since it entered Leaving Soon"), (0, "requested in Seerr, date unknown")):
            self.seerr = {("movie", 101): {"last": last, "by": {"ann"}}, ("movie", 102): {"last": NOW - 30 * DAY, "by": {"ann"}}}
            _rc, res, _ = self.ls_delete("radarr:tmdb:101", "radarr:tmdb:102", preview=True)
            self.assertEqual([r["key"] for r in res["preview"]["rows"]], ["tmdb:102"])
            self.assertEqual(res["preview"]["refused"][0]["why"], why)
        rc, res, _ = self.ls_delete("radarr:tmdb:101", understood=True)
        self.assertEqual((rc, self.deletes(self.radarr)), (2, []))
        self.assertIn(why, res)


    def test_a_request_made_while_the_batch_runs_keeps_the_title(self):
        """1.3.1 (state-4): Seerr was read once, before the first delete"""
        self.seerr, asked = {}, []

        def now(model):
            asked.append(len(self.deletes(self.radarr)))
            return {("movie", 102): {"last": NOW, "by": {"ann"}}} if asked[-1] else {}
        with self.patched_now(now):
            rc, res, _ = self.ls_delete("radarr:tmdb:101", "radarr:tmdb:102", understood=True)
        self.assertEqual((rc, res["deleted"], res["failed"], asked), (0, 1, 1, [0, 1]), res)
        self.assertIn("Bravo: requested in Seerr since it entered Leaving Soon; not deleted", res["message"])
        self.assertEqual([c[1].split("?")[0] for c in self.deletes(self.radarr)], ["/movie/1"])

    def patched_now(self, fn):
        real = self.run_cmd

        def run(f, **kw):
            def inner(*a):
                with mock.patch.object(T, "ls_seerr_now", fn):
                    return f(*a)
            return real(inner, **kw)
        return mock.patch.object(self, "run_cmd", run)

    def test_a_seerr_that_stops_answering_keeps_the_rest(self):
        self.seerr = {}

        def down(model):
            raise RuntimeError("Seerr: HTTP 502")
        with self.patched_now(down):
            rc, res, _ = self.ls_delete("radarr:tmdb:101", understood=True)
        self.assertEqual((rc, self.deletes(self.radarr)), (2, []))
        self.assertIn("its requests in Seerr could not be read again (Seerr: HTTP 502); not deleted", res)


class PassedBetweenRuns(F.LsBase):
    """1.3.1 (state-3): a title that entered under an old date, and the clock is right again with no sync since"""

    def test_nothing_of_it_is_deleted_before_a_sync(self):
        self.save_state()
        st = self.state()
        old = NOW - 400 * DAY
        st["instances"]["radarr"].update(synced_at=old + 3600)
        st["instances"]["radarr"]["entries"]["tmdb:101"].update(entered=old, deadline=old + 14 * DAY)
        st["instances"]["radarr"]["entries"]["tmdb:102"].update(entered=old - 20 * DAY, deadline=old)
        F.I.wjson(os.path.join(self.cfg["state_dir"], T.LEAVING_SOON_STATE), st)
        _rc, res, _ = self.ls_delete("radarr:tmdb:101", "radarr:tmdb:102", preview=True)
        self.assertEqual([r["key"] for r in res["preview"]["rows"]], ["tmdb:102"])
        self.assertIn("run Leaving Soon first", res["preview"]["refused"][0]["why"])
        rc, _res, _ = self.ls_delete("radarr:tmdb:101", understood=True)
        self.assertEqual((rc, self.deletes(self.radarr)), (2, []))


class KeepsNothing(F.LsBase):
    """1.2.8 (L3-9): a label, collection or tag the rules keep titles by that is gone keeps nothing, and that is said"""

    def setUp(self):
        super().setUp()
        self.labels, real = [{"title": "Never delete", "key": "7"}], self.plex.handle

        def handle(m, p, *a):
            if p.partition("?")[0] == "/library/sections/1/label":
                return 200, {"MediaContainer": {"Directory": self.labels}} if self.labels is not None else {}
            if p.startswith("/library/sections/1/all") and "label=7" in p + str(a):
                return 200, {"MediaContainer": {"totalSize": 1, "Metadata": [{"ratingKey": "12"}]}}
            return real(m, p, *a)
        self.plex.handle = handle
        self.lib = self.cfg["leaving_soon"]["libraries"]["radarr"]

    def said(self, **rules):
        self.lib.update(rules)
        self.write_cfg()
        rc, res, _ = self.ls_delete("radarr:tmdb:101", preview=True)
        self.assertEqual(rc, 0, res)
        return res["preview"]

    def test_the_run_the_page_and_the_confirm_say_it(self):
        words = "No label 'Never delete' in Movies: it keeps nothing."
        self.assertEqual(self.said(labels_not_in=["Never delete"])["keeps_nothing"], [])
        self.labels = []
        p = self.said()
        self.assertEqual(p["keeps_nothing"], [words])
        self.assertEqual([r["key"] for r in p["rows"]], ["tmdb:101"])                       # said, not stopped
        self.assertIn(S._e(words), S.render_ls_delete_confirm("delete", p, ["radarr:tmdb:101"], False))
        self.assertNotIn("keeps nothing", S.render_ls_delete_confirm("delete", dict(p, keeps_nothing=[]), [], False))
        rc, _r, out = self.run_cmd(T.cmd_leaving_soon, apply=True, show=0, undo=None, title=None)
        self.assertEqual(rc, 0, out)
        self.assertIn(words, out)
        rep = T.load_json(os.path.join(self.cfg["state_dir"], T.LEAVING_SOON_REPORT), "report")
        self.assertIn(words, [x for lb in rep["libraries"] for x in lb.get("notes") or []])

    def test_labels_that_cannot_be_read_still_stop_it(self):
        self.lib["labels_not_in"] = ["Never delete"]
        self.write_cfg()
        self.labels = None
        rc, _res, _ = self.ls_delete("radarr:tmdb:101", understood=True)
        self.assertEqual((rc, self.deletes(self.radarr)), (2, []))

    def test_a_collection_and_a_tag(self):
        p = self.said(skip_in_collections=["Classics"], keep_tags=["keep", "Mine"])
        self.assertEqual(p["keeps_nothing"], ["No collection 'Classics' that holds a title of Movies: it keeps nothing.",
                                              "No title in Movies has the tag 'Mine': it keeps nothing."])
        self.plex.collections["99"] = {"title": "classics", "section": "1", "smart": False, "members": ["12"]}
        self.assertEqual(self.said(keep_tags=["keep"])["keeps_nothing"], [])


class SecondServerJellyfin(NoListOfLibraries, SecondServer):
    def test_one_empty_library_beside_a_full_one_stops_it(self):
        """1.3.0 (deletes-2): its disk may be away, so its plays aren't known. Until 1.2.12 it was only named"""
        self.ms.libs.append({"Name": "More movies", "CollectionType": "movies", "ItemId": "d" * 32, "Locations": ["/n"]})
        words = "its library More movies lists no title (its disk may be away)"
        for how in ({"preview": True}, {"understood": True}):
            rc, res, _ = self.ls_delete("radarr:tmdb:101", **how)
            self.assertEqual((rc, self.deletes(self.radarr)), (2, []), res)
            self.assertIn(words, res)
            self.assertIn("To leave Jellyfin out, turn its Read watch history off", res)
        rc, _r, out = self.run_cmd(T.cmd_leaving_soon, apply=True, show=0, undo=None, title=None)
        self.assertEqual(rc, 1, out)
        self.assertIn(words, out)
        self.assertEqual(self.state()["instances"]["radarr"]["entries"]["tmdb:101"]["status"], "in")
        self.ms.libs.pop()
        self.assertEqual(self.ls_delete("radarr:tmdb:101", understood=True)[0], 0)

    def test_what_is_not_read_there_is_said(self):
        """1.2.8 (L1-2): a library of movies and TV in one, and movies without an id"""
        self.ms.libs.append({"Name": "Everything", "CollectionType": None, "ItemId": "e" * 32, "Locations": ["/m"]})
        self.ms.items[self.ids[3]]["ProviderIds"] = {}
        rc, _r, out = self.run_cmd(T.cmd_leaving_soon, apply=True, show=0, undo=None, title=None)
        self.assertEqual(rc, 0, out)
        self.assertIn("1 movie(s) with no tmdb id in Jellyfin: a play of one there can't keep a title here.", out)
        self.assertIn("Jellyfin's library Everything mixes movies and TV: it isn't read", out)

    def box(self, *members):
        self.ms.items[M.hexid(700)] = {"Id": M.hexid(700), "Name": "A set", "Type": "BoxSet", "_members": list(members), "_lib": None,
                                       "ProviderIds": {"Tmdb": "9999"}}

    def test_a_title_in_a_collection_on_jellyfin_12(self):
        """1.2.8 (plays-1): a list asked without a user holds the collection in the place of the titles in it, unless it is told not to"""
        self.ms.swaps = True
        self.box(self.ids[0], self.show)
        q = {"ParentId": M.LIB_M, "IncludeItemTypes": "Movie"}
        self.assertNotIn(self.ids[0], [x["Id"] for x in self.ms.query(q)["Items"]])                      # the fake answers that way
        self.assertIn(self.ids[0], [x["Id"] for x in self.ms.query(dict(q, CollapseBoxSetItems="false"))["Items"]])
        self.ms.requests.clear()
        for what, sel in (("movie", "radarr:tmdb:101"), ("show", "sonarr:tvdb:501")):
            self.play(what)
            self.refused(sel, "last played 1 d ago on Jellyfin")
        # the library's own list gave both: nothing had to be asked for by its id (the second net)
        self.assertEqual([r for r in self.ms.requests if "Ids=" in r and "userId" not in r], [])

    def test_a_play_the_library_list_does_not_hold_is_never_dropped(self):
        """1.2.8 (plays-1, the second net): the server swaps whatever it is told. The movie counts by the id its users' lists give"""
        self.ms.swaps = True
        real = self.ms.query
        self.ms.query = lambda q, uid=None: real({k: v for k, v in q.items() if k != "CollapseBoxSetItems"}, uid)
        self.box(self.ids[0])
        self.play("movie")
        self.refused("radarr:tmdb:101", "last played 1 d ago on Jellyfin")
        self.box(self.show)
        self.ms.series(51, "Another", 777)
        self.play("show")
        series = {"IncludeItemTypes": "Series", "ParentId": M.LIB_T, "Recursive": "true", "CollapseBoxSetItems": "false"}
        self.assertNotIn(self.show, [x["Id"] for x in self.ms.query(series)["Items"]])      # missing from the library's list
        self.ms.requests.clear()
        self.refused("sonarr:tvdb:501", "last played 1 d ago on Jellyfin")                 # asked for by its item id: found
        asked = [r for r in self.ms.requests if f"Ids={self.show}" in r and "userId" not in r]
        self.assertTrue(asked)
        self.assertTrue(all("Recursive=true" in r for r in asked), asked)
        self.ms.items[self.show]["ProviderIds"] = {}                                         # found, and no id there
        _rc, res, _ = self.ls_delete("sonarr:tvdb:501", preview=True)
        # 2: the show and the collection the list holds in its place
        self.assertEqual(res["preview"]["uncounted"], ["2 series with no tvdb id in Jellyfin: a play of one there can't keep a title "
                                                       "here."])

    def test_a_played_show_the_server_no_longer_knows(self):
        """1.2.8: its old episodes are still listed. Said on the page; only a lookup that fails stops the read"""
        self.ms.series(51, "Another", 777)
        self.play("show")
        del self.ms.items[self.show]
        words = "3 played episodes in Jellyfin under no show: a play of one there can't keep a title here."
        rc, res, _ = self.ls_delete("sonarr:tvdb:501", preview=True)
        self.assertEqual((rc, res["preview"]["uncounted"]), (0, [words]))
        self.assertIn(S._e(words), S.render_ls_delete_confirm("delete", res["preview"], ["sonarr:tvdb:501"], False))
        real = self.ms.handle
        self.ms.handle = lambda m, p, q, *a: (500, {}) if "Ids" in q and "userId" not in q else real(m, p, q, *a)
        rc, res, _ = self.ls_delete("sonarr:tvdb:501", understood=True)
        self.assertEqual((rc, self.deletes(self.sonarr)), (2, []))
        self.assertIn("Jellyfin's plays couldn't be read", res)

    def test_a_played_episode_under_no_show_is_said(self):
        """1.2.8 (plays-4)"""
        self.ms.items[self.eps[2]]["SeriesId"] = None
        self.play("show")
        words = "1 played episode in Jellyfin under no show: a play of one there can't keep a title here."
        _rc, res, _ = self.ls_delete("sonarr:tvdb:501", preview=True)
        self.assertIn(words, res["preview"]["uncounted"])

    def test_a_date_or_a_position_without_a_count_is_a_play(self):
        """1.2.8 (plays-3): another version was watched, or a sync tool brought the state in"""
        none = {"Played": False, "PlayCount": 0}
        for ud, why in (({"LastPlayedDate": M.iso(NOW - DAY)}, "last played 1 d ago on Jellyfin"),
                        ({"PlaybackPositionTicks": 5}, "can't say when it was last played")):
            self.ms.played[(M.UID2, self.ids[0])] = dict(none, **ud)
            self.refused("radarr:tmdb:101", why)
            m = self.model()
            last = T.ls_last_played_now(m, m.c["leaving_soon"], "radarr", "radarr", self.ids[0], None, 365, NOW, "jellyfin")
            self.assertGreaterEqual(last, NOW - DAY - 1)
        self.assertFalse(T.ms_was_played(dict(none, LastPlayedDate=None, PlaybackPositionTicks=0)))
        # Watch audit and the watch statistics keep counting as they did: only Leaving Soon's client asks for this
        sec = {"key": M.LIB_M, "type": "movie"}
        self.ms.play(self.ids[0], NOW - 800 * DAY)
        self.ms.played = {k: v for k, v in self.ms.played.items() if k != (M.UID, self.ids[0])}
        self.assertNotIn(self.ids[0], T.ms_played(T.MediaServerClient("jellyfin", self.cfg["jellyfin"]), sec))
        self.assertIn(self.ids[0], T.ms_played(T.ls_client(m, "jellyfin"), sec))

    def test_a_skipped_library_is_named_and_one_without_an_id_stops(self):
        """1.2.8 (plays-6)"""
        self.ms.libs.append({"Name": "Home", "CollectionType": "homevideos", "ItemId": "e" * 32, "Locations": ["/h"]})
        words = "Jellyfin's library Home is one for home videos: it isn't read, so no play there can keep a title here."
        _rc, res, _ = self.ls_delete("radarr:tmdb:101", preview=True)
        self.assertEqual(res["preview"]["uncounted"], [words, "Plex's library Other lists no title, so no play there can keep a title here."])
        self.ms.libs.append({"Name": "New", "CollectionType": "movies", "Locations": ["/n"]})
        rc, res, _ = self.ls_delete("radarr:tmdb:101", understood=True)
        self.assertEqual((rc, self.deletes(self.radarr)), (2, []))
        self.assertIn("Jellyfin gives no id for its library New", res)

    def test_no_users_list_holds_it(self):
        self.ms.play(self.ids[0], None)
        self.ms.played = {k: dict(v, LastPlayedDate=None) for k, v in self.ms.played.items()}
        self.refused("radarr:tmdb:101", "Jellyfin has it too and can't say when it was last played")

    def test_a_season_of_a_show_kept_by_season(self):
        """a play there counts for every season"""
        out = T.ls_judge
        rows = {"jellyfin": {"tvdb:501": [{"rk": "x", "last": NOW - DAY, "played": True}]}}
        seen = []

        def own(*a, **k):
            seen.append((a[-1] or {}).get("last_now"))
            return (False, "no season matches", None) if seen[-1] else (True, "S1", 1)
        with mock.patch.object(T, "_ls_judge_own", own):
            got = out(None, "sonarr", "sonarr", {"tvdbId": 501}, {}, {}, {}, None, None, NOW, 365, {"others": rows})
        self.assertEqual((got[0], got[1], seen), (False, "last played 1 d ago on Jellyfin", [None, NOW - DAY]))

    def test_watch_history_off_leaves_it_out_and_the_pages_say_so(self):
        self.play("movie")
        self.cfg["jellyfin"]["watch_history"] = False
        self.write_cfg()
        self.ms.requests.clear()
        _rc, res, _ = self.ls_delete("radarr:tmdb:101", preview=True)
        self.assertEqual(([r["key"] for r in res["preview"]["rows"]], self.ms.requests), (["tmdb:101"], []))
        said = ["Plays on Jellyfin aren't counted for libraries on Plex: Read watch history is off for it."]
        self.assertEqual(res["preview"]["uncounted"], [*said, "Plex's library Other lists no title, so no play there can keep a title here."])
        words = "Plays on Jellyfin aren&#x27;t counted for libraries on Plex: Read watch history is off for it."
        self.assertIn(words, S.render_ls_delete_confirm("delete", res["preview"], ["radarr:tmdb:101"], False))
        self.assertNotIn("aren&#x27;t counted", S.render_ls_delete_confirm("delete", dict(res["preview"], uncounted=[]), [], False))
        page = S.render_leaving_soon({"enabled": True, "grace_days": 14, "uncounted": said})
        self.assertIn(words, page)
        self.assertIn("a play on a server whose watch history", page)
        page = S.render_leaving_soon({"enabled": True, "grace_days": 14, "uncounted": []})
        self.assertNotIn("counted for libraries", page)
        self.assertNotIn("a play on a server whose watch history", page)

    def test_which_plays_are_not_counted(self):
        px, on, off = {"url": "http://p"}, {"url": "http://j"}, {"url": "http://j", "watch_history": False}
        for case, conf, libs, want in (
                ("every server is asked", {"plex": px, "jellyfin": on}, {"a": {}}, []),
                ("off", {"plex": px, "jellyfin": off}, {"a": {}}, ["Jellyfin aren't counted for libraries on Plex"]),
                ("its own library still reads it", {"plex": px, "jellyfin": off, "tautulli": {"url": "x"}}, {"a": {"server": "jellyfin"}}, []),
                ("two libraries", {"plex": px, "jellyfin": on, "emby": off, "tautulli": {"url": "x"}}, {"a": {}, "b": {"server": "jellyfin"}},
                 ["Emby aren't counted for libraries on Plex and Jellyfin"]),
                ("Plex off", {"plex": dict(px, watch_history=False), "jellyfin": on}, {"a": {"server": "jellyfin"}},
                 ["Plex aren't counted for libraries on Jellyfin"]),
                ("a library on Plex still reads it", {"plex": dict(px, watch_history=False), "jellyfin": on}, {"a": {}}, []),
                ("no library", {"plex": px, "jellyfin": off}, {}, [])):
            got = T.ls_uncounted_plays(dict(conf, leaving_soon={"libraries": libs}))
            self.assertEqual(got, [f"Plays on {w}: Read watch history is off for it." + (f" {T.LS_PLEX_NOW}" if w.startswith("Plex") else "")
                                   for w in want], case)
        self.assertEqual(T.ls_uncounted_plays(None), [])


class TakenOut:
    """1.2.7: a title someone took out of the collection by hand, with no sync since. The state still calls it "in". Each
    subclass is one server and one kind of title; collection() changes what its server lists"""
    SEL, N, KEY, SERVER = "radarr:tmdb:101", "radarr", "tmdb:101", "Plex"

    def members(self, rks):
        """the collection's members now; None: there is no such collection"""
        rk = "890" if self.N == "radarr" else "891"
        if rks is None:
            self.plex.collections.pop(rk)
        else:
            self.plex.collections[rk]["members"] = list(rks)

    def hook(self, what):
        """from now on the server answers the read of the collection's members with what(the real answer)"""
        real = self.plex.handle

        def handle(method, path, q, token):
            got = real(method, path, q, token)
            return what(got) if path.startswith("/library/collections/") and path.endswith("/children") else got
        self.plex.handle = handle

    def cut(self, got):
        d = got[1]["MediaContainer"]
        return 200, {"MediaContainer": dict(d, totalSize=50, Metadata=d["Metadata"] if not self.reads else [])}

    def writes(self):
        return [c for c in self.arr(self.N).calls if c[0] != "GET"]

    def refused(self, why):
        """the confirm page says why, and the press sends nothing"""
        rc, res, _ = self.ls_delete(self.SEL, preview=True)
        self.assertEqual((rc, res["preview"]["rows"]), (0, []))
        self.assertIn(why, res["preview"]["refused"][0]["why"])
        rc, res, _ = self.ls_delete(self.SEL, understood=True)
        self.assertEqual(rc, 2)
        self.assertIn(why, res)
        self.assertEqual(self.writes(), [])
        self.assertFalse(self.state()["instances"][self.N]["entries"][self.KEY].get("deleted_at"))

    def test_taken_out_by_hand_is_kept(self):
        self.members(["99"])
        self.refused(f"taken out of the 'Leaving Soon' collection in {self.SERVER}")
        self.members([])
        self.refused("taken out of the 'Leaving Soon' collection")

    def test_no_such_collection_any_more_keeps_it(self):
        self.members(None)
        self.refused(f"{self.SERVER} has no 'Leaving Soon' collection now")

    def test_still_in_it_is_deleted(self):
        rc, res, _ = self.ls_delete(self.SEL, understood=True)
        self.assertEqual((rc, res["deleted"]), (0, 1), res)
        self.assertTrue(self.deletes(self.arr(self.N)))

    def test_taken_out_while_the_batch_runs(self):
        """in it on the confirm page and at the press's first look, out right before its own delete"""
        real, seen = T.ls_last_played_now, []

        def late(*a, **k):
            seen.append(1)
            self.members(["99"])
            return real(*a, **k)
        with mock.patch.object(T, "ls_last_played_now", late):
            rc, res, _ = self.ls_delete(self.SEL, understood=True)
        self.assertEqual((rc, bool(seen)), (2, True))
        self.assertIn("FAILED 1", res)
        self.assertIn("taken out of the 'Leaving Soon' collection", res)
        self.assertEqual(self.writes(), [])

    def test_a_collection_that_cannot_be_read_in_full_keeps_it(self):
        """never the list as it was: an error, an answer with no list, one that stops short of its own total"""
        real = self.server().handle
        for case, what in (("down", lambda got: (500, {})), ("no list", lambda got: (200, {})), ("cut short", self.cut)):
            self.server().handle, self.reads = real, 0

            def counted(got, what=what):
                try:
                    return what(got)
                finally:
                    self.reads += 1
            self.hook(counted)
            with self.subTest(case):
                self.refused(f"the 'Leaving Soon' collection in {self.SERVER} couldn't be read just now")

    def server(self):
        return self.plex

    KIND = "movie"


class TakenOutPlexMovie(TakenOut, F.LsBase):
    def test_a_smart_collection_or_two_of_one_name_keep_it(self):
        self.plex.collections["890"]["smart"] = True
        self.refused("is a smart one now")
        self.plex.collections["890"]["smart"] = False
        self.plex.collections["892"] = dict(self.plex.collections["890"])
        self.refused("couldn't be read just now")

    def test_one_leaving_soon_took_out_itself_may_go(self):
        """unmonitored after its grace period: the sync took it out of the collection"""
        self.entry("radarr", "tmdb:101", 1, "11", status="unmonitored", unmonitored_at=NOW - DAY)
        self.radarr.items[0]["monitored"] = False
        self.save_state()
        self.assertNotIn("11", self.plex.members())
        rc, res, _ = self.ls_delete(self.SEL, understood=True)
        self.assertEqual((rc, res["deleted"]), (0, 1), res)

    def test_one_read_for_a_whole_confirm_page(self):
        asked = []
        real = self.plex.handle
        self.plex.handle = lambda m, p, q, t: (asked.append(p), real(m, p, q, t))[1]
        self.ls_delete("radarr:tmdb:101", "radarr:tmdb:102", preview=True)
        self.assertEqual(asked.count("/library/collections/890/children"), 1)

    def test_each_plex_library_has_its_own_collection_on_one_confirm_page(self):
        """opt-152 (soon-9): one read per library, and never one library's answer for the other"""
        asked, real = [], self.plex.handle
        self.plex.handle = lambda m, p, q, t: (asked.append(p), real(m, p, q, t))[1]
        for gone, kept in (("891", "890"), ("890", "891")):
            self.save_state()
            self.plex.collections[gone]["members"] = []
            asked.clear()
            _rc, res, _ = self.ls_delete("radarr:tmdb:101", "sonarr:tvdb:501", preview=True)
            self.assertEqual([r["instance"] for r in res["preview"]["rows"]], ["radarr" if kept == "890" else "sonarr"])
            self.assertEqual([asked.count(f"/library/collections/{rk}/children") for rk in ("890", "891")], [1, 1])

    def press(self, *sels):
        """the confirm page of these ticked titles, then its button: only the page's own fields are sent -> (page, the arrs' deletes)"""
        _rc, res, _ = self.ls_delete(*sels, preview=True)
        html = S.render_ls_delete_confirm("delete", res["preview"], list(sels), False)
        self.undo_it()
        self.ls_delete(*re.findall(r"name=sel value='([^']*)'", html), understood=True)
        return html, [c[1].split("?")[0] for c in self.deletes(self.radarr) + self.deletes(self.sonarr)]

    def test_the_press_never_deletes_one_the_page_shows_as_kept(self):
        """its collection couldn't be read just for the page, or it was put back in before the press"""
        real, both = self.plex.handle, ("radarr:tmdb:101", "sonarr:tvdb:501")

        def unread(m, p, q, t):
            return (500, {}) if p == "/library/collections/891/children" else real(m, p, q, t)
        self.plex.handle = unread
        self.undo_it = lambda: setattr(self.plex, "handle", real)
        html, gone = self.press(*both)
        self.assertIn("Show One", html[html.index("Not deleted"):])
        self.assertEqual(gone, ["/movie/1"])

    def test_one_put_back_before_the_press_stays_too(self):
        self.members(["12"])
        self.undo_it = lambda: self.members(["11", "12"])
        html, gone = self.press("radarr:tmdb:101", "radarr:tmdb:102")
        self.assertIn("Alpha", html[html.index("Not deleted"):])
        self.assertEqual(gone, ["/movie/2"])

    def test_the_id_saved_at_entry_is_another_title_now(self):
        """Plex matched item 11 to another film, which is in the collection; Alpha is item 77, which isn't"""
        old = self.plex.items.pop("11")
        self.plex.movie(77, "Alpha", 101, NOW - 800 * DAY)
        self.plex.movie(11, "Someone Else", 999, NOW - 800 * DAY)
        self.assertIn("lastViewedAt", old)
        self.assertIn("11", self.plex.collections["890"]["members"])
        self.refused("taken out of the 'Leaving Soon' collection")
        self.members(["77"])
        rc, res, _ = self.ls_delete(self.SEL, understood=True)
        self.assertEqual((rc, res["deleted"]), (0, 1), res)

    def test_only_the_one_taken_out_stays(self):
        self.members(["12", "13", "14"])
        rc, res, _ = self.ls_delete("radarr:tmdb:101", "radarr:tmdb:102", understood=True)
        self.assertEqual((rc, res["deleted"]), (0, 1))
        self.assertIn("Alpha (taken out of the 'Leaving Soon' collection in Plex)", res["message"])
        self.assertEqual([c[1].split("?")[0] for c in self.deletes(self.radarr)], ["/movie/2"])


class TakenOutPlexShow(TakenOut, F.LsBase):
    SEL, N, KEY, KIND = "sonarr:tvdb:501", "sonarr", "tvdb:501", "show"


class TakenOutMs(TakenOut):
    """the same on Jellyfin and Emby, whose one collection holds movies and shows"""
    MS = "jellyfin"

    def setUp(self):
        super().setUp()
        self.ms = M.FakeMS(self.MS)
        srv = M.FakeMSServer(self.ms)
        self.addCleanup(srv.close)
        env = mock.patch.dict(os.environ, {"JELLYFIN_API_KEY": M.KEY["jellyfin"], "EMBY_API_KEY": M.KEY["emby"]})
        env.start()
        self.addCleanup(env.stop)
        self.cfg.pop("plex")
        self.cfg[self.MS] = {"url": srv.url, "sections": {"Movies": ["radarr"], "Shows": ["sonarr"]}}
        libs = self.cfg["leaving_soon"]["libraries"]
        libs["radarr"].update(server=self.MS)
        libs["sonarr"].update(server=self.MS, section="Shows", per_season=self.KIND == "season")
        self.write_cfg()
        a, s = self.ms.movie(1, "Alpha", 101, NOW - 900 * DAY, year=2001), self.ms.series(50, "Show One", 501)
        for x in [a] + [self.ms.episode(60 + i, s, sn, i, NOW - 900 * DAY) for i, sn in ((1, 1), (2, 1), (3, 2))]:
            self.ms.play(x, NOW - 800 * DAY)
        self.entries = {"radarr": {}, "sonarr": {}}
        self.entry("radarr", "tmdb:101", 1, a)
        self.entry("sonarr", "tvdb:501", 1, s, **({"seasons": [1]} if self.KIND == "season" else {}))
        self.save_state()
        self.box = M.hexid(990)
        self.ms.items[self.box] = {"Id": self.box, "Name": "Leaving Soon", "Type": "BoxSet", "_members": [a, s], "_lib": None}

    def server(self):
        return self.ms

    def members(self, rks):
        if rks is None:
            self.ms.items.pop(self.box)
        else:                                                # another title is still in it
            self.ms.items[self.box]["_members"] = [M.hexid(60)] if rks else []

    def hook(self, what):
        real = self.ms.handle

        def handle(method, path, q, *a):
            got = real(method, path, q, *a)
            return what(got) if q.get("ParentId") == self.box else got
        self.ms.handle = handle

    def cut(self, got):
        return 200, {"Items": got[1]["Items"] if not self.reads else [], "TotalRecordCount": 50}


class TakenOutPlexSeason(TakenOut, PerSeason):
    SEL, N, KEY, KIND = "sonarr:tvdb:501", "sonarr", "tvdb:501", "season"

    def test_the_collection_is_the_last_read_before_the_first_write(self):
        """opt-152 (soon-9): someone takes it out while the list of its files is read"""
        real = T.get_list

        def files(cli, path, *a, **k):
            if path.startswith("/episodefile"):
                self.members([])
            return real(cli, path, *a, **k)
        with mock.patch.object(T, "get_list", files):
            rc, res, _ = self.ls_delete(self.SEL, understood=True)
        self.assertEqual((rc, self.writes()), (2, []), res)
        self.assertIn("taken out of the 'Leaving Soon' collection", res)


for _t in [x for x in dir(PerSeason) if x.startswith("test_") and not hasattr(TakenOut, x)]:
    setattr(TakenOutPlexSeason, _t, None)                    # its setup only: those tests run in their own class
for _ms in ("jellyfin", "emby"):
    for _kind, _sel in (("movie", ("radarr:tmdb:101", "radarr", "tmdb:101")), ("show", ("sonarr:tvdb:501", "sonarr", "tvdb:501")),
                        ("season", ("sonarr:tvdb:501", "sonarr", "tvdb:501"))):
        _name = f"TakenOut{_ms.title()}{_kind.title()}"
        globals()[_name] = type(_name, (TakenOutMs, F.LsBase), {"MS": _ms, "SERVER": _ms.title(), "KIND": _kind, "SEL": _sel[0],
                                                              "N": _sel[1], "KEY": _sel[2], "__module__": __name__})


class Page(SC.Page):
    def ls_cfg(self, enabled=True, seerr=True):
        self.svc.cfg["instances"] = {"radarr": {"app": "radarr", "mode": "tiered"}}
        self.svc.cfg["plex"] = {"url": "http://plex.invalid"}
        self.svc.cfg["leaving_soon"] = {"enabled": True, "delete": {"enabled": enabled, "max_per_batch": 2},
                                        "libraries": {"radarr": {"section": "Movies", "watched_more_than_days": 9}}}
        if seerr:
            self.svc.cfg["seerr"] = {"url": "http://seerr.invalid", "api_key_env": "SEERR_API_KEY"}

    def fake_run(self, preview):
        self.ran = []

        def run(args, timeout):
            self.ran.append(args)
            out = {"ok": True, "preview": preview} if "--preview" in args else {"ok": True, "message": "Deleted 1"}
            return subprocess.CompletedProcess(args, 0, json.dumps(out) + "\n", "")
        self.svc.act_runner = run

    PREVIEW = {"rows": [{"instance": "radarr", "key": "tmdb:101", "id": 1, "title": "<Alpha>", "year": 2001,
                         "size": 4e9, "path": "/movies/Alpha", "seasons": None}],
               "refused": [{"title": "Bravo", "why": "kept (Keep on the Leaving Soon page)"}],
               "recycle": {"radarr": "/recycle"}, "total": 4e9, "seerr": True, "cap": 2}

    def test_every_title_refused_says_what_an_early_scan_does(self):
        """1.3.2 (Q1): then there is no confirm page, and this message is all the owner sees"""
        self.start()
        ck = self.set_password()
        self.ls_cfg()
        why = ("b lists a file of it that isn't there, so it may be one in this folder, renamed or moved. " +
               T._missing_words({"b": ["Old.mkv"]}))
        for n in (1, 4):
            self.fake_run(dict(self.PREVIEW, rows=[], refused=[{"title": f"Made Up {i}", "why": why} for i in range(n)]))
            with self.assertRaises(ValueError) as e:
                self.svc.ls_delete_preview(["ls-delete", "--sel=radarr:tmdb:101"])
            self.assertEqual(str(e.exception).count(T.SCAN_LAST), n, e.exception)
            self.svc.flash.clear()
            code, _, h = self.req("POST", S.LS_DELETE_POST, self.html(ck), [("op", "delete"), ("sel", "radarr:tmdb:101")])
            self.assertIn("error=", h["Location"])
            self.assertEqual(str(list(self.svc.flash.values())).count("forget the file, and then this delete goes ahead"), n)       # the box holds it too

    def test_danger_confirm_then_the_command(self):
        self.start()
        ck = self.set_password()
        self.ls_cfg()
        self.fake_run(self.PREVIEW)
        form = [("op", "delete"), ("sel", "radarr:tmdb:101")]
        code, body, _ = self.req("POST", S.LS_DELETE_POST, self.html(ck), form)
        page = body.decode()
        self.assertEqual(code, 200, page)
        self.assertIn("Delete 1 title and its files?", page)
        self.assertIn("banner bad", page)
        self.assertIn("&lt;Alpha&gt;", page)
        self.assertIn("/movies/Alpha", page)
        self.assertIn("4 GB", page)
        self.assertIn("Recycle Bin <code>/recycle</code>", page)
        self.assertIn("name=understood value=1 required", page)
        self.assertNotIn("name=no_recycle", page)
        self.assertIn("name=seerr value=1>", page)                         # unchecked unless the owner ticks it
        self.assertIn("Bravo", page)
        self.assertIn("class='danger'", page)
        self.assertEqual(self.ran[-1][-3:], ["ls-delete", "--sel=radarr:tmdb:101", "--preview"])
        n = len(self.ran)
        code, _, h = self.req("POST", S.LS_DELETE_POST, self.html(ck), form + [("confirmed", "1")])
        self.assertIn("error=", h["Location"])                              # no tick: nothing ran
        self.assertEqual(len(self.ran), n)
        code, _, h = self.req("POST", S.LS_DELETE_POST, self.html(ck),
                              form + [("confirmed", "1"), ("understood", "1"), ("seerr", "1")])
        self.assertEqual(code, 303)
        self.assertIn("msg=", h["Location"])
        self.assertEqual(self.ran[-1][-4:], ["ls-delete", "--sel=radarr:tmdb:101", "--understood", "--seerr-clear"])

    def test_no_recycle_bin_shows_the_second_tick_box(self):
        self.start()
        ck = self.set_password()
        self.ls_cfg()
        self.fake_run(dict(self.PREVIEW, recycle={"radarr": ""}))
        page = self.req("POST", S.LS_DELETE_POST, self.html(ck), [("op", "delete"), ("sel", "radarr:tmdb:101")])[1]
        page = page.decode()
        self.assertIn("name=no_recycle value=1 required", page)
        self.assertIn("gone for good", page)
        self.req("POST", S.LS_DELETE_POST, self.html(ck), [("op", "delete"), ("sel", "radarr:tmdb:101"),
                                                           ("confirmed", "1"), ("understood", "1"),
                                                           ("no_recycle", "1")])
        self.assertIn("--no-recycle-understood", self.ran[-1])

    def test_refusals(self):
        self.start()
        ck = self.set_password()
        self.ls_cfg()
        self.fake_run(self.PREVIEW)
        for form in ([("op", "delete")], [("op", "delete"), ("sel", "nope:tmdb:1")],
                     [("op", "delete"), ("sel", "radarr:imdb:1")],
                     [("op", "delete"), ("sel", "radarr:tmdb:1"), ("sel", "radarr:tmdb:2"), ("sel", "radarr:tmdb:3")],
                     [("op", "wipe"), ("sel", "radarr:tmdb:1")]):
            code, _, h = self.req("POST", S.LS_DELETE_POST, self.html(ck), form)
            self.assertIn("error=", h["Location"], form)
        self.assertEqual(self.ran, [])
        self.ls_cfg(enabled=False)
        code, _, h = self.req("POST", S.LS_DELETE_POST, self.html(ck), [("op", "delete"), ("sel", "radarr:tmdb:1")])
        self.assertIn("error=", h["Location"])
        self.assertEqual(self.ran, [])
        # cross-origin and no login
        self.assertEqual(self.req("POST", S.LS_DELETE_POST, {"Accept": "text/html"},
                                  [("op", "delete"), ("sel", "radarr:tmdb:1")])[0], 403)

    def test_needs_a_page_password(self):
        self.start()
        self.ls_cfg()
        self.fake_run(self.PREVIEW)
        code, _, h = self.req("POST", S.LS_DELETE_POST, self.html(), [("op", "delete"), ("sel", "radarr:tmdb:101")])
        self.assertIn("error=", h["Location"])
        self.assertEqual(self.ran, [])


class AddedAgain(F.LsBase):
    """the preview says which monitored Radarr collection may bring a deleted movie back"""
    COLS = [{"title": "The <Greek> Set", "monitored": True, "movies": [{"tmdbId": 101}, {"tmdbId": 9}]},
            {"title": "Off", "monitored": False, "movies": [{"tmdbId": 102}]}]

    def rows(self, answer):
        real = self.radarr.handle

        def handle(method, path, body):
            if path == "/collection":
                if isinstance(answer, Exception):
                    raise answer
                return answer
            return real(method, path, body)
        self.radarr.handle = handle
        rc, res, _ = self.ls_delete("radarr:tmdb:101", "radarr:tmdb:102", preview=True)
        self.assertEqual(rc, 0, res)
        return res["preview"]

    def html(self, p):
        return S.render_ls_delete_confirm("delete", p, ["radarr:tmdb:101"], False)

    def test_a_monitored_collection_is_named(self):
        p = self.rows(self.COLS)
        self.assertEqual([r["collection"] for r in p["rows"]], ["The <Greek> Set", ""])
        html = self.html(p)
        self.assertIn("in the monitored collection <b>The &lt;Greek&gt; Set</b>", html)
        self.assertIn("Radarr can add 1 movie below again and download it:", html)
        self.assertIn("leaving_soon.delete.add_import_exclusion", html.replace("<wbr>", ""))
        self.assertEqual(self.deletes(self.radarr), [])

    def test_unread_collections_say_so(self):
        p = self.rows(RuntimeError("HTTP 500"))
        self.assertIn("collections couldn't be read", self.html(p))
        self.assertIn("An import list can also add a title again", self.html(p))

    def test_exclusions_on_need_no_note(self):
        self.cfg["leaving_soon"]["delete"]["add_import_exclusion"] = True
        self.write_cfg()
        html = self.html(self.rows(self.COLS))
        self.assertNotIn("monitored collection", html)
        self.assertNotIn("An import list can", html)


class Render(unittest.TestCase):
    REP = {"at": "2026-12-08T02:45:00", "mode": "apply", "libraries": [
        {"instance": "radarr", "section": "Movies", "added": [], "removed": [], "in": [], "waiting": [],
         "failed": [], "skipped": {}, "notes": ["disk_tiers: 4% free is below 5%: the rules use 15 days"],
         "past_grace": [
             {"key": "tmdb:101", "id": 1, "title": "<Alpha>", "status": "in", "deadline": NOW - DAY, "size": 4e9,
              "path": "/movies/Alpha", "reason": "last played 800 d ago", "ok": True, "why": ""},
             {"key": "tmdb:102", "id": 2, "title": "Bravo", "status": "unmonitored", "deadline": NOW - DAY,
              "ok": False, "why": "kept (Keep on the Leaving Soon page)"}]}]}

    def page(self, delete, seerr=True):
        d = {"now": "2026-12-08T09:00:00", "enabled": True, "collection": "Leaving Soon", "grace_days": 14,
             "unmonitor": True, "job": {"enabled": True}, "last_run": S.clean_ls_report(self.REP), "undo": None,
             "delete": {"enabled": delete, "max_per_batch": 10}, "seerr": seerr, "auth": True}
        return S.render_leaving_soon(d, {"radarr": {"app": "radarr", "mode": "tiered"}})

    def test_off_explains_and_has_no_delete_button(self):
        html = self.page(False)
        self.assertIn("Past the grace period", html)
        self.assertIn("Deleting is <b>off</b>", html)
        self.assertIn("Turn delete on…", html)
        self.assertNotIn("Delete ticked", html)
        self.assertNotIn("name=sel value=", html)
        self.assertIn("Nothing is deleted while Delete is off", html)
        self.assertIn("&lt;Alpha&gt;", html)
        self.assertIn("Disk tiers: 4% free", html)            # R4-8: the rule's name, not its config key

    def test_on_has_tick_boxes_for_matching_titles_only(self):
        html = self.page(True)
        self.assertIn("form=lsdel name=sel value='radarr:tmdb:101'", html)
        self.assertNotIn("value='radarr:tmdb:102' class=bsel", html)
        self.assertIn("not offered: kept", html)
        self.assertIn("Delete ticked…", html)
        self.assertIn(f"action='{S.LS_DELETE_POST}'", html)
        self.assertIn("Clear in Seerr…", html)                              # Bravo was unmonitored by plan
        assert_scripts_ok(self, html)

    def test_a_request_is_named_only_with_seerr(self):
        """1.3.0 (F13-2)"""
        self.assertIn("Watching a title, or requesting it in Seerr, takes it out again at the next sync.", self.page(True))
        html = self.page(True, seerr=False)
        self.assertIn("Watching a title takes it out again at the next sync.", html)
        self.assertNotIn("requesting", html)

    def test_no_seerr_no_clear_button(self):
        self.assertNotIn("Clear in Seerr…", self.page(True, seerr=False))

    def test_settings_toggle_is_one_value(self):
        cfg = {"leaving_soon": {"enabled": True, "libraries": {}}, "plex": {"url": "http://plex:32400"}}
        mutate, what = S.config_mutation({"section": "ls_delete", "enabled": "on"}, cfg)
        mutate(cfg)
        self.assertEqual(cfg["leaving_soon"]["delete"], {"enabled": True})
        self.assertIn("ON", what)
        with self.assertRaises(ValueError):
            S.config_mutation({"section": "ls_delete", "enabled": "yes"}, cfg)
        cfg.pop("plex")                     # no Plex: Leaving Soon needs it for now, so turning delete on is refused
        with self.assertRaises(ValueError):
            S.config_mutation({"section": "ls_delete", "enabled": "on"}, cfg)


if __name__ == "__main__":
    unittest.main()
