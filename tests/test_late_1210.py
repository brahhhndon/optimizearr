"""1.2.10, the late lane: small faults of the hunt that no other lane took. Each only refuses or holds more, or says more.
Made-up titles, no network."""
import json, os, shutil, sys, tempfile, time, types, unittest
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.dirname(HERE))
import _testenv  # noqa: E402,F401  each test starts clean (tests/_testenv.py)
import arrtool as T  # noqa: E402
import service as S  # noqa: E402
import test_copy_to_go as CG  # noqa: E402
import test_fixhub as FH  # noqa: E402
import test_journal_and_clients as JC  # noqa: E402
import test_library_refs_and_wizard_notes as LR  # noqa: E402
import test_r2_d_changes as RC  # noqa: E402



def only_its_own(cls):
    """the tests a borrowed base class brings run in their own file, not twice"""
    for name in [x for x in dir(cls) if x.startswith("test_") and x not in vars(cls)]:
        setattr(cls, name, None)
    return cls


DAY = 86400
NOW = 1_790_000_000


class LookBack(unittest.TestCase):
    """J3-1: how far back the search's two repairs of recent imports go"""

    def test_never_more_than_30_days(self):
        said = []
        back = lambda since: round((NOW - T.repair_look_back(since, NOW, said.append)) / DAY, 3)          # noqa: E731
        self.assertEqual([back(NOW - 14 * DAY), back(NOW - 30 * DAY)], [14, 30])
        self.assertEqual(said, [])
        self.assertEqual(back(NOW - 200 * DAY), 30)
        self.assertEqual(len(said), 1)
        self.assertIn("200 days ago", said[0])
        self.assertIn("repair-imports --days N", said[0])

    def test_not_known_or_in_the_future_is_three_days(self):
        for since in (None, 0, "x", NOW + DAY):
            self.assertEqual(NOW - T.repair_look_back(since, NOW), 3 * DAY, since)


@only_its_own
class InTheSearch(JC.SweepState):
    def asked(self):
        """the two repairs' look-back in days, in one batch"""
        got = {}

        def repair(name, back):
            def f(model, clients, since, *a, **kw):
                at = T.datetime.datetime.strptime(since, "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=T.datetime.timezone.utc).timestamp()
                got[name] = round((time.time() - at) / DAY)
                return back
            return f
        with mock.patch.object(T, "search_target", self.fake_search), \
                mock.patch.object(T, "repair_recent_imports", repair("imports", 0)), \
                mock.patch.object(T, "repair_quality_recent", repair("quality", (0, 0))):
            rc, out = self.sweep(only=["radarr"])
        self.assertEqual(rc, 0, out)
        return got, out

    def test_both_repairs_after_a_long_pause(self):
        t = time.time()
        T.write_json_atomic(os.path.join(self.model.state_dir, "sweep-state.json"),
                            {"_repair_since": t - 200 * DAY, "_quality_since": t - 200 * DAY})
        got, out = self.asked()
        self.assertEqual(got, {"imports": 30, "quality": 30})
        self.assertEqual(out.count("only the last 30 days"), 1)

    def test_an_app_without_our_formats_isn_t_searched(self):
        """J3-4: the check passed, then Radarr was put back from its own backup"""
        gone = self.radarr.cfs.pop()["name"]
        with mock.patch.object(T, "search_target", self.fake_search), self.assertRaises(T.Abort) as cm:
            self.sweep(only=["radarr"])
        self.assertIn("doesn't hold this tool's formats any more", str(cm.exception))
        self.assertIn(gone, str(cm.exception))
        self.assertEqual(self.sent, [])

    def test_formats_that_wait_or_can_t_be_read(self):
        get = lambda c: {"radarr": (types.SimpleNamespace(get=c), "radarr", "6")}                       # noqa: E731
        names = [c["name"] for c in self.radarr.cfs]
        later = T.marker_formats(T.Builder(self.model, "radarr").build())
        self.assertTrue(later)
        have = [{"name": n} for n in names if n not in later]
        self.assertEqual(T.formats_gone(self.model, get(lambda p: have), {"radarr"}, {})[0], {"radarr": sorted(later)})
        self.assertEqual(T.formats_gone(self.model, get(lambda p: have), {"radarr"}, {"rollout_pending": ["radarr"]}), ({}, set()))

        def down(_p):
            raise RuntimeError("HTTP 500")
        self.assertEqual(T.formats_gone(self.model, get(down), {"radarr"}, {}), ({}, {"radarr"}))
        with mock.patch.object(T, "formats_gone", return_value=({}, {"radarr"})), mock.patch.object(T, "search_target", self.fake_search):
            _rc, out = self.sweep(only=["radarr"])
        self.assertIn("not searched in this run: radarr", out)
        self.assertEqual(self.sent, [])


class ClockAhead(unittest.TestCase):
    """W3-3 and W3-4: a clock that ran ahead for a while"""

    def setUp(self):
        self.d = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.d)
        self.model = types.SimpleNamespace(state_dir=self.d, c={"tautulli": {}, "plex": {}}, tool_info=lambda: {"data_sha": "a"})

    def load(self, now):
        with mock.patch.object(T.time, "time", lambda: now):
            meta = T.load_meta(self.model)
        T.save_meta(self.model, meta)
        return meta["radarr:1:"]

    def test_a_skip_it_ended_holds_again(self):
        till = NOW + 90 * DAY
        T.save_meta(self.model, {"_data_sha": "a", "radarr:1:": {"next": till, "manual": "90", "streak": 0}})
        self.assertNotIn("manual", self.load(NOW + 400 * DAY))
        m = self.load(NOW)
        self.assertEqual((m["manual"], m["next"]), ("90", till))
        self.assertNotIn("was_skipped", m)
        self.assertNotIn("manual", self.load(till + 1))                 # its own date: over, and it stays over
        self.assertNotIn("manual", self.load(till + 2))

    def test_a_skip_that_ends_twice_leaves_the_searchs_own_rest(self):
        """the clock is right, the skip is over and the search has set its own rest; then the clock starts far too far back"""
        till, rest = NOW + 90 * DAY, NOW + 100 * DAY
        T.save_meta(self.model, {"_data_sha": "a", "radarr:1:": {"next": till, "manual": "90", "streak": 0}})
        self.load(till + 1)
        meta = T.load_json(T.state_path(self.model, "sweep-meta.json"), "x")
        meta["radarr:1:"].update(streak=2, next=rest)
        T.save_meta(self.model, meta)
        self.assertEqual(self.load(NOW)["manual"], "90")
        m = self.load(till + 2)
        self.assertEqual((m.get("manual"), m["streak"], m["next"]), (None, 2, rest))
        self.assertNotIn("own_rest", m)

    def test_what_you_pressed_since_stands(self):
        """Stop skipping, Skip and Skip the whole series, each decided by its own command"""
        for days, series in ((None, False), ("7", False), ("7", True)):
            key = "sonarr:1:*" if series else "radarr:1:"
            meta = {"_data_sha": "a", key: {"next": NOW + 5, "was_skipped": ["90", NOW + 90 * DAY], "own_rest": [2, NOW + 80 * DAY]}}
            with mock.patch.object(T, "sweep_meta_change", lambda _m, _k, _j, decide: decide(meta)[0]), \
                    mock.patch.object(T.time, "time", lambda: NOW):
                ch = T.sweep_snooze_series(self.model, "sonarr", "sonarr", 1, days, "x", "") if series else \
                    T.sweep_snooze(self.model, "radarr", "radarr", 1, None, days, "x", "")
            T.sweep_change_apply(meta, ch)
            T.save_meta(self.model, meta)
            with mock.patch.object(T.time, "time", lambda: NOW):
                m = T.load_meta(self.model)[key]
            self.assertEqual((m.get("manual"), m["next"]), (days, NOW + 7 * DAY if days else 0), (days, series))
            self.assertNotIn("own_rest", m)

    def test_plays_kept_from_the_future_are_read_again(self):
        path = lambda f: os.path.join(self.d, f)                                                          # noqa: E731
        kept = {"kv": T.WATCH_KEY_VERSION, "days": 30, "stats": {"old": 1}, "last": {"old": 1}}
        for at, new in ((NOW - 60, False), (NOW + 5 * DAY, True)):
            for f in ("tautulli-watch-stats.json", "tautulli-watch.json", "plex-watch-stats.json"):
                T.write_json_atomic(path(f), dict(kept, at=at))
            with mock.patch.object(T, "tautulli_watch_stats", return_value={"new": 1}), \
                    mock.patch.object(T, "tautulli_history", return_value={"new": 1}), \
                    mock.patch.object(T, "MediaServerClient", return_value=types.SimpleNamespace(oldest_play={})), \
                    mock.patch.object(T, "ms_watch_stats", return_value={"new": 1}):
                got = [T.watch_stats(self.model, 30, NOW), T._tautulli_watch_last(self.model, {}, NOW),
                       T.ms_watch_stats_cached(self.model, "plex", 30, NOW)]
            self.assertEqual(["new" in x for x in got], [new] * 3, at)


class LeavingSoonSync(unittest.TestCase):
    def test_a_sync_from_the_future_offers_nothing(self):
        d = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, d)
        entry = {"title": "Quarry Lane", "id": 1, "status": "in", "entered": NOW - 40 * DAY, "deadline": NOW - DAY}
        it = {"id": 1, "title": "Quarry Lane", "tmdbId": 77, "monitored": True}
        conf = {"enabled": True, "unmonitor": True, "collection": "Leaving Soon", "libraries": {"radarr": {}}}
        model = types.SimpleNamespace(state_dir=d, c={}, protected=lambda n: False)
        for synced, offered in ((NOW - 60, 1), (NOW + 60, 1), (NOW + 2 * 3600, 0), (NOW + 5 * DAY, 0)):      # + 60: a clock set back a little
            st = {"instances": {"radarr": {"synced_at": synced, "entries": {"tmdb:77": entry}, "held": {}}}}
            with mock.patch.object(T, "leaving_soon_conf", return_value=conf), mock.patch.object(T, "read_ls_state", return_value=st), \
                    mock.patch.object(T, "_overlay_variant", return_value=None), \
                    mock.patch.object(T, "ls_rows_in_collection", side_effect=lambda m, c, n, rows, e: (rows, [])):      # no media server here
                rows, notes = T.leaving_soon_unmonitor(model, "radarr", "radarr", {"items": [it]}, NOW)
            self.assertEqual((len(rows), len(notes)), (offered, 1 - offered), synced)


class OwnSettings(unittest.TestCase):
    """K3-2: a library's own number and language go with it"""

    def cfg(self):
        return dict(LR.two_libs(), sweep={"own_score_under": {"radarr-old": 1600, "radarr": 5}},
                    import_check={"library_language": {"radarr-old": "German"}},
                    leaving_soon={"enabled": False, "libraries": {"radarr-old": {"section": "Movies"}}})

    def test_remove_takes_them_out_and_says_so(self):
        c = self.cfg()
        m, what = S.instance_remove_mutation({"instance": "radarr-old"}, c)
        self.assertIn(", with its number for the Your own scores search, its language and its Leaving Soon rules (Leaving Soon is "
                      "off). Every job", what)
        m(c)
        self.assertNotIn("radarr-old", json.dumps(c))
        self.assertEqual(c["sweep"], {"own_score_under": {"radarr": 5}})
        _m, what = S.instance_remove_mutation({"instance": "radarr-old"}, LR.two_libs())
        self.assertNotIn(", with", what)

    def test_a_name_that_still_has_them_starts_without(self):
        """a library that an older version removed left both behind"""
        c, form = self.cfg(), {"new_name": "radarr-old", "new_app": "radarr", "new_url": "http://n:7878"}
        for k in ("instances", ("leaving_soon", "libraries")):
            (c[k] if isinstance(k, str) else c[k[0]][k[1]]).pop("radarr-old")
        m, what = S.instance_add_mutation(form, c)
        self.assertIn("from an earlier library of that name: its number for the Your own scores search and its language", what)
        m(c)
        self.assertEqual(c["instances"]["radarr-old"]["mode"], "protect")
        self.assertEqual((c["sweep"], c["import_check"]), ({"own_score_under": {"radarr": 5}}, {}))
        c["instances"].pop("radarr-old")
        self.assertNotIn("Taken out first", S.instance_add_mutation(form, c)[1])

    def test_the_two_holds_go_with_it_too(self):
        def cfg():
            return dict(LR.two_libs(), sweep={"hold_hdr": {"radarr-old": True, "radarr": True}, "hold_lossless": {"radarr-old": True}})
        words = "its hold on files with HDR and its hold on files with lossless sound"
        c = cfg()
        m, what = S.instance_remove_mutation({"instance": "radarr-old"}, c)
        self.assertIn(words, what)
        m(c)
        self.assertEqual(c["sweep"], {"hold_hdr": {"radarr": True}})
        c = cfg()                                               # removed by an older version: both were left behind
        c["instances"].pop("radarr-old")
        m, what = S.instance_add_mutation({"new_name": "radarr-old", "new_app": "radarr", "new_url": "http://n:7878"}, c)
        self.assertIn(words, what)
        m(c)
        self.assertEqual(c["sweep"], {"hold_hdr": {"radarr": True}})

    def test_stop_checking_takes_them_out_too(self):
        c = self.cfg()
        svc = S.Service.__new__(S.Service)
        svc.cfg, svc.last_config_backup = c, "b"
        svc.report, svc.libs = (lambda k: {}), (lambda: c["instances"])
        svc._fix_journal, svc.stop_checking_keys = (lambda *a, **k: None), (lambda n: [])
        svc.save_config = lambda mutate, what: mutate(c) or "b"
        with mock.patch.object(S, "stop_checking_ok", return_value=True):
            svc.stop_checking("radarr-old")
        self.assertNotIn("radarr-old", json.dumps(c))


@only_its_own
class Unscanned(CG.Rule):
    """L4-3: the copy beside a damaged one, when the integrity scan hasn't read it"""

    def test_to_fix_and_copies_say_it(self):
        bad, good = dict(CG.movie(10, 900), bad=True), dict(CG.movie(4, 100), unscanned=True)
        words = "radarr-classics's copy hasn't been scanned yet: play it first"
        _d, row, page, _h = self.both(CG.per(radarr=[bad], radarr_classics=[good]))
        self.assertIn(words, row["detail"])
        self.assertEqual(self.named(page), [("radarr", "damaged: 10.0 GB back")])
        self.assertEqual(page.count("not scanned yet: play it first"), 1)
        _d, row, page, _h = self.both(CG.per(radarr=[bad], radarr_classics=[CG.movie(4, 100)]))
        self.assertNotIn("scanned yet", row["detail"] + page)

    def test_the_mark(self):
        d = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, d)
        model = types.SimpleNamespace(state_dir=d, c={"storage": {"path_map": {"/media": d}}})
        rows = {}
        for n in ("radarr", "radarr_b"):
            p = os.path.join(d, n, "Quarry Lane (Bluray-1080p).mkv")
            os.makedirs(os.path.dirname(p))
            with open(p, "wb") as fh:
                fh.write(b"x" * 9)
            rows[n] = (os.path.realpath(p), f"9:{int(os.stat(p).st_mtime)}")
        a, b = rows["radarr"], rows["radarr_b"]
        hurt = {a[0]: {"ok": False, "kind": "decode_errors", "key": a[1]}}
        for case, cache, want in (("not in the scan", hurt, ["radarr-b"]), ("plays", dict(hurt, **{b[0]: {"ok": True, "key": b[1]}}), []),
                                  ("changed since", dict(hurt, **{b[0]: {"ok": True, "key": "1:1"}}), ["radarr-b"]),
                                  ("couldn't check", dict(hurt, **{b[0]: {"ok": False, "kind": "timeout", "key": b[1]}}), ["radarr-b"]),
                                  ("none is damaged", {a[0]: {"ok": True, "key": a[1]}}, [])):
            files = CG.per(radarr=[CG.movie(10)], radarr_b=[CG.movie(4)])
            FH.wj(d, T.INTEGRITY_CACHE, cache)
            T.storage_damaged(files, model)
            self.assertEqual([r["lib"] for r in T.storage_files_rows(files) if r.get("unscanned")], want, case)


class BackupTitles(unittest.TestCase):
    def test_a_library_set_up_again_compares_by_the_titles_own_ids(self):
        """L2-8: the app gave its titles new numbers"""
        a = {"profile_map": {"1": "HD", "2": "HD"}, "title_ids": {"1": [501, "Elm"], "2": [502, "Oak"]}}
        b = {"profile_map": {"1": "HD", "2": "UHD"}, "title_ids": {"1": [502, "Oak"], "2": [503, "Fir"]}}
        self.assertEqual(T.backup_diff(a, b)["titles"], {"moved": 0, "added": 1, "removed": 1})
        b.pop("title_ids")                                       # an older backup: by the app's numbers, as before
        self.assertEqual(T.backup_diff(a, b)["titles"], {"moved": 1, "added": 0, "removed": 0})


@only_its_own
class PlanWaits(RC.PlanScope):
    def test_a_library_that_waits_is_not_clean(self):
        """L2-6: it has 0 changes because nothing was worked out"""
        pd = {"libraries": [{"instance": "a", "changes": 0}, {"instance": "b", "changes": 0, "unproven": {"names": ["x"]}}]}
        with mock.patch.object(self.svc, "plan_details", lambda: pd):
            self.assertEqual(self.svc._plan_clean_after({}, None), ["a"])


class ConfirmOrder(unittest.TestCase):
    def test_imports_and_lists_come_first(self):
        """L5-8: Apply's confirm lists ten changes, then "and N more\""""
        staged = [{"kind": "score", "instance": "radarr", "key": f"k{i}", "value": i} for i in range(12)] + [
            {"kind": "unlist", "instance": "radarr", "key": "gone", "items": []}]
        with mock.patch.object(S, "describe_row", lambda es: es[0]["key"]), mock.patch.object(S, "staged_rows", lambda es: [(0, [e]) for e in es]):
            h = S.apply_confirm_text({}, {"libraries": []}, {}, staged=staged)
        self.assertIn("<li>gone</li><li>k0</li>", h)
        self.assertIn("and 3 more", h)


if __name__ == "__main__":
    unittest.main()
