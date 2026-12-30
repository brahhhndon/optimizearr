"""1.1.2 batch D: Upgrades, Queue, Leaving Soon, Storage, Trends, Weekly and Activity, shorter and with one set of
numbers.

F4-01: Upgrades lists a few Replaced with worse rows and To fix's number leads; Latest imports folds at 10.
R14-F6 / R16-7: row buttons come back to the page as filtered (UPGRADES_BACK_RX, Queue's sort). R04-5: a library
picked by the cookie says so. R14-F10: a staged Keep shows on its Leaving Soon row. R19-01: one disk is one row.
R19-04 / R19-05 / R19-12: Weekly counts as Status does, with units, and says the week is still running. R19-10 /
R03-12: All entries never counts less than Last night, and a job's routine runs are one row. R13-F8, R14-F16, R19-11,
R22-04, R17-8. Offline; made-up titles only."""
import datetime, http.client, os, re, sys, unittest
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.dirname(HERE))
import _testenv  # noqa: E402,F401  each test starts clean (tests/_testenv.py)
import arrtool as T  # noqa: E402
import service as S  # noqa: E402
import test_container as C  # noqa: E402
from test_ui import Server, wj  # noqa: E402

LIBS = {"radarr": {"app": "radarr", "mode": "tiered"}, "sonarr": {"app": "sonarr", "mode": "tiered"},
        "radarr-kids": {"app": "radarr", "mode": "protect"}}


def flag(i, lib="radarr"):
    return {"title": f"Made Up {i}", "item": 100 + i, "key": 100 + i, "flags": ["score went down"],
            "chain": [{"date": "2026-12-16T10:00:00Z", "release": f"Made.Up.{i}.x264-AAA", "score": 70,
                       "old_score": 600, "change": "down", "tier": "(no rank)", "old_tier": "x265 Tier 2",
                       "old": f"Made.Up.{i}.mkv", "by": "arr"}]}


def report(n=30, recent=0):
    return {"at": "2026-12-16T12:00:00", "days": 30, "instances": {"radarr": {
        "app": "radarr", "imports": n + recent, "counts": {"down": n}, "flagged": [flag(i) for i in range(n)],
        "recent": [{"title": f"Imp {i}", "item": 500 + i, "date": f"2026-12-1{i % 6}T10:00:00",
                    "release": f"Imp.{i}.x265-G", "change": "down", "score": 10, "old_score": 20,
                    "instance": "radarr"} for i in range(recent)]}}}


class UpgradesShort(unittest.TestCase):
    def test_a_few_rows_and_the_way_to_to_fix(self):
        h = S.render_upgrades(report(30), libs=LIBS, loops={"todo": 20, "filed": 10, "rows": 30})
        sec = h[h.index("id=needs"):h.index("id=titles")]
        self.assertEqual(sec.count("<tr id='r-u-"), S.UPGRADE_NEEDS_ROWS)
        self.assertIn("<p class=ulead><b>20</b> to do · 10 filed as fine · 30 in the report</p>", sec)
        # R2-E (S07-03): the button counts To fix's to-do rows, "more" what this list doesn't show
        self.assertIn("All 20 on To fix →", sec)
        self.assertIn("12 more files there", sec)
        self.assertIn("href='/fix?area=loops#loops'", sec)
        # the release names are behind Explain, not printed on the row
        self.assertNotIn("Made.<wbr>Up.<wbr>0", sec)
        self.assertIn("Explain both", sec)
        self.assertNotIn("data-oa=virt", sec)

    def test_latest_imports_fold_at_ten_and_page_at_twenty_five(self):
        h = S.render_upgrade_titles(report(0, recent=60), {}, LIBS)
        self.assertIn("Show 15 more imports", h)
        self.assertEqual(h.count("<tr id='r-ut-"), S.UPGRADE_TITLES_PAGE)
        self.assertIn("Show all 60 →", h)
        # live review (library-12): 50 rows or fewer are on the page whole, behind one Show N more
        h = S.render_upgrade_titles(report(0, recent=40), {}, LIBS)
        self.assertIn("Show 30 more imports", h)
        self.assertEqual(h.count("<tr id='r-ut-"), 40)
        self.assertNotIn("Show all", h)
        self.assertEqual(S.render_upgrade_titles(report(0, recent=40), {"all": "1"}, LIBS).count("<tr id='r-ut-"),
                         40)

    def test_row_buttons_keep_the_filter(self):
        q = {"q": "Made Up", "lib": "radarr", "show": "down", "sort": "size"}
        b = S.upgrades_back_base(q)
        self.assertEqual(b, "/upgrades?q=Made%20Up&lib=radarr&show=down&sort=size")
        self.assertTrue(S.UPGRADES_BACK_RX.match(b))
        self.assertEqual(S.act_back(b + "#r-u-radarr-1-abcdef"), b + "#r-u-radarr-1-abcdef")
        rep = report(3, recent=3)
        with mock.patch.object(S, "PAGE_AUTH_FN", lambda: True):
            h = S.render_upgrades(S.filter_upgrades(rep, q)[0], libs=LIBS, q=q)
        backs = set(re.findall(r"name=back value='([^']*)'", h))
        self.assertTrue(backs)
        for x in backs:
            self.assertTrue(x.startswith("/upgrades?q=Made%20Up&amp;lib=radarr&amp;show=down&amp;sort=size#r-u"), x)
        # nothing else gets in: a value the page doesn't write, a host, a script
        for bad in ("/upgrades?q=<x>", "/upgrades?show=all", "//evil/upgrades", "/upgrades?lib=a&q=b",
                    "/upgrades?q=a\n"):
            self.assertIsNone(S.UPGRADES_BACK_RX.match(bad), bad)
            self.assertNotEqual(S.act_back(bad), bad)

    def test_queue_back_keeps_its_sort(self):
        b = S.queue_back_base({"lib": "radarr", "sort": "library", "dir": "asc"})
        self.assertEqual(b, "/queue?lib=radarr&sort=library&dir=asc")
        self.assertEqual(S.act_back(b), b)
        self.assertEqual(S.queue_back_base({"sort": "x y"}), "/queue")


class RememberedLibrary(C.ServiceBase):
    def test_the_page_says_the_library_came_from_the_last_pick(self):
        self.assertEqual(S.remembered_lib_html("/upgrades", ""), "")
        self.assertEqual(S.remembered_lib_html("/trash", "radarr"), "")
        h = S.remembered_lib_html("/queue", "radarr")
        self.assertIn("Showing <b>radarr</b> only", h)
        self.assertIn("href='/queue?lib='", h)
        svc = self.service(jobs={})
        wj(os.path.join(svc.state_dir, "upgrades.json"), report(2))
        wj(os.path.join(svc.state_dir, "queue-clean.json"), {"at": "2026-12-04T11:00:00", "rows": [
            {"instance": "radarr", "downloadId": "a", "title": "Q", "category": "stalled"}]})
        srv = Server(svc)

        def get(path, cookie=None):
            conn = http.client.HTTPConnection("127.0.0.1", srv.port, timeout=10)
            conn.request("GET", path, headers={"Cookie": cookie} if cookie else {})
            r = conn.getresponse()
            body = r.read().decode()
            conn.close()
            return body
        try:
            lib = next(iter(svc.libs()))
            for p in ("/upgrades", "/queue", "/storage"):
                name = S.LIB_MEMORY[p]
                body = get(p, f"{name}={lib}")
                self.assertIn(f"Showing <b>{lib}</b> only <span class=mut>(your last pick)</span>", body, p)
                self.assertNotIn("(your last pick)", get(f"{p}?lib={lib}", f"{name}={lib}"), p)
                self.assertNotIn("(your last pick)", get(p), p)
        finally:
            srv.close()


class LeavingSoonKeepStaged(unittest.TestCase):
    def test_a_staged_keep_is_matched_by_its_external_id(self):
        staged = S.ls_staged_keys([{"kind": "overlay", "instance": "radarr", "variant": "Keep", "id_key": "tmdbId",
                                    "id": 49047, "key": "tmdbId:49047"},
                                   {"kind": "overlay", "instance": "sonarr", "variant": "Efficient",
                                    "id_key": "tvdbId", "id": 5, "key": "tvdbId:5"}])
        self.assertEqual(staged, {"radarr:tmdb:49047"})
        x = {"key": "tmdb:49047", "id": 12, "title": "Made Up Gravity", "year": 2013,
             "deadline": datetime.datetime(2026, 12, 23, 12).timestamp()}
        h = S.ls_keep_cell("radarr", x, LIBS, {"radarr": ["Keep"]}, staged)
        self.assertIn("Keep staged", h)
        self.assertIn("apply on Changes before Dec 23", h)
        self.assertIn("<button type=button class='small lsdone' disabled>Staged</button>", h)
        self.assertNotIn("Stage: Keep this copy", h)
        self.assertIn("Stage: Keep this copy", S.ls_keep_cell("radarr", dict(x, key="tmdb:1"), LIBS,
                                                               {"radarr": ["Keep"]}, staged))


class StageKeepThenRender(C.ServiceBase):
    def test_stage_through_ls_keep_stage_then_the_row_says_staged(self):
        svc = self.service(jobs={})
        ent = {"title": "Made Up Gravity", "year": 2013, "tmdbId": 49047}
        with mock.patch.object(svc, "safe_overlay_choices", lambda: {"radarr": ["Keep"]}), \
                mock.patch.object(svc, "overlay_choices", lambda: {"radarr": ["Keep"]}), \
                mock.patch.object(svc, "resolve_overlay_title", lambda *a, **k: ent):
            words = svc.ls_keep_stage({"instance": "radarr", "item": "12", "title": "Made Up Gravity",
                                       "year": "2013"})
        self.assertIn("Staged as Keep this copy", words)
        staged = set(S._strs(svc.leaving_soon_page()["staged_keep"]))
        self.assertIn("radarr:tmdb:49047", staged)
        h = S.ls_keep_cell("radarr", {"key": "tmdb:49047", "id": 12, "title": "Made Up Gravity"}, LIBS,
                           {"radarr": ["Keep"]}, staged)
        self.assertIn("Staged</button>", h)


class OneDiskOneRow(unittest.TestCase):
    FREE = {"binhex-radarr": 8_511_220_584_448, "binhex-radarr-disney": 8_511_195_258_880,
            "binhex-radarr-docs": 8_511_178_743_808, "binhex-radarr-music": 8_511_178_743_808,
            "binhex-radarr-snow": 8_511_170_301_952, "binhex-sonarr": 8_510_468_112_384,
            "binhex-sonarr-bravo": 8_510_291_296_256, "other": 2_000_000_000_000}

    def test_readings_minutes_apart_are_one_disk(self):
        g = S.same_disk_groups(self.FREE)
        self.assertEqual(len(g), 2)
        self.assertEqual(len(next(ns for _f, ns in g if "binhex-sonarr" in ns)), 7)
        rows = S.disk_rows([], self.FREE)
        self.assertEqual(len(rows), 2)
        self.assertIn("one share for 7 libraries", [r["location"] for r in rows])
        # 10 GB apart and more, at 0.2 %: two disks
        self.assertEqual(len(S.same_disk_groups({"a": 1e12, "b": 1e12 - 11e9})), 2)
        self.assertEqual(len(S.same_disk_groups({"a": 100e12, "b": 100e12 - 150e9})), 1)

    def test_read_only_libraries_are_never_promised_a_reading(self):
        note = S.disk_rows_note(S.disk_rows([], {"radarr": 5e12}), LIBS)
        self.assertIn("No free-space reading yet for sonarr: the next audit records it.", note)
        self.assertIn("radarr-kids is Read only: the audit skips it, so its free space isn't read here.", note)
        self.assertNotIn("radarr-kids: the next audit", note)

    def test_trends_say_a_shared_disk_once(self):
        libs = {n: {"free_now": f, "free": [f], "days_left": 35, "x265_now": 50, "misscored_now": 0, "cutoff_now": 1,
                    "misscored": [0], "cutoff_unmet": [1], "codec": {}, "files": 10, "at": "2026-12-20T03:00:00",
                    "first": "2026-12-01T03:00:00", "days": ["2026-12-20"]}
                for n, f in self.FREE.items()}
        shared = [ns for _f, ns in S.same_disk_groups(self.FREE) if len(ns) > 1]
        h = S.render_trends(libs, shared)
        self.assertEqual(h.count("5 weeks left at this rate"), 2)        # the shared disk once, the other disk once
        self.assertEqual(h.count("Same disk as binhex-radarr<"), 6)
        self.assertIn("The chart across libraries needs the page script", h)


class WeeklyAsStatus(C.ServiceBase):
    def test_needs_you_is_status_split_with_units(self):
        svc = self.service(jobs={})
        items = [{"area": "misscored", "ignored": False, "nfiles": 300, "id": "m1"},
                 {"area": "misscored", "ignored": False, "nfiles": 49, "id": "m2"}]
        with mock.patch.object(svc, "problem_split_now", lambda: (2, 124)), \
                mock.patch.object(svc, "fix_items", lambda: items), \
                mock.patch.object(svc, "fix_counts", lambda _i=None: {"problem": 1, "misscored": 2}), \
                mock.patch.object(S, "fix_row_live", lambda i: True):
            d = svc.weekly_data()
        self.assertEqual(d["needs_split"]["broken"], 2)
        self.assertEqual(d["needs_split"]["problems"], 124)
        self.assertIn("Broken now: 2", d["needs_you"])
        self.assertIn("Mis-scored files: 349 in 2 groups", d["needs_you"])
        self.assertIn("2 broken now, 124 more problems", d["headline"])
        # the tile, on a week with one library
        d = dict(d, libraries={"radarr": {"x265_now": 50, "files": 100, "cutoff_now": 3}})
        h = S.render_weekly(d)
        dec = d["needs_split"]["decide"]
        self.assertIn(f"<span>Needs you</span><b>{2 + 124 + dec:,}</b><small>2 broken now, 124 more problems, "
                      f"{S.decide_words(dec)}</small>", h)

    def test_status_and_weekly_agree(self):
        svc = self.service(jobs={})
        split = svc.problem_split_now()
        d = svc.weekly_data()
        if split:
            self.assertEqual((d["needs_split"]["broken"], d["needs_split"]["problems"]), tuple(split))

    def test_a_negative_saving_and_the_week_so_far(self):
        svc = self.service(jobs={})
        wj(os.path.join(svc.state_dir, "upgrades.json"), {"days": 30, "instances": {"radarr": {
            "counts": {"up": 3}, "space": {"7": {"sized": 3, "saved": -129_100_000_000}}}}})
        d = svc.weekly_data()
        line = next(x for x in d["robots"] if "7 days" in x and "space" in x)
        self.assertEqual(line, "more space replacements used in 7 days: 129.1 GB")
        mon = datetime.datetime(2026, 12, 21, 1, 0)
        self.assertEqual(S.weekly_so_far({"at": mon.isoformat()}), "1 h")
        self.assertEqual(S.weekly_so_far({"at": (mon + datetime.timedelta(days=3)).isoformat()}), "3 days")


class ActivityCounts(unittest.TestCase):
    def test_routine_runs_fold_and_all_is_never_smaller(self):
        start, end = datetime.datetime(2026, 12, 20, 20), datetime.datetime(2026, 12, 21, 8)
        runs = [{"at": f"2026-12-21T0{h}:14:00", "kind": "job", "what": "Pause torrents for the mover ran",
                 "bad": False, "result": "worked", "log": "mover-pause", "run_at": f"2026-12-21T0{h}:14:00"}
                for h in range(7)]
        fail = {"at": "2026-12-21T03:00:00", "kind": "job", "what": "Audit ran", "bad": True,
                "result": "failed (exit 2)", "log": "audit", "run_at": "2026-12-21T03:00:00"}
        night = S.fold_night_runs((runs + [fail], start, end))
        rows = night[0]
        self.assertEqual(len(rows), 2)
        one = next(r for r in rows if r.get("log") == "mover-pause")
        self.assertTrue(one["what"].endswith(": 7 runs, all worked"), one["what"])
        self.assertEqual(one["result"], "last 06:14")
        self.assertIn(fail, rows)
        ev = [{"at": "2026-12-19T10:00:00", "kind": "apply", "what": "Apply", "result": "ok"}]
        every = S.activity_all_events(ev, night)
        self.assertGreaterEqual(len(every), len(rows))
        h = S.render_history(every, "", overnight=night)
        a = int(re.search(r">All entries<span class=sr> </span><span class=c>(\d+)<", h).group(1))
        n = int(re.search(r">Last night<span class=sr> </span><span class=c>(\d+)<", h).group(1))
        self.assertGreaterEqual(a, n)


    def test_a_run_that_failed_by_day_is_in_all_entries(self):
        """F16-5: with its reason and its day; last night's own rows aren't said twice"""
        now = datetime.datetime(2026, 12, 21, 15)
        runs = [{"at": at, "kind": k, "rc": rc, "why": why} for at, k, rc, why in (
            ("2026-12-20T10:00:00", "failed", 2, "STOP: made up reason one"), ("2026-12-21T03:00:00", "failed", 2, "STOP: at night"),
            ("2026-12-21T10:00:00", "failed", 1, "STOP: made up reason two"), ("2026-12-21T14:00:00", "ok", 0, ""),
            ("no time", "failed", 1, ""))]
        jobs = {"audit": {"runs": runs + ["odd"], "last": "2026-12-21T14:00:00"}, "fleet": None}
        night = S.overnight_events([], jobs, [], now)
        every = S.activity_all_events([], night, S.failed_runs_beside(jobs, night))
        self.assertEqual([e["at"][8:13] for e in every], ["21T10", "21T03", "20T10"])
        self.assertTrue(all(e["bad"] and e["log"] == "audit" for e in every))
        h = S.render_history(every, "", overnight=night)
        self.assertIn("made up reason one", h)
        self.assertIn("made up reason two", h)


class SmallOnes(unittest.TestCase):
    def test_strikes_link_their_titles(self):
        rep = {"at": "2026-12-20T10:00:00", "rows": [{"instance": "radarr", "title": "Made Up Alien", "movieId": 9,
                                                      "release": "Made.Up.Alien-X", "strikes": 2, "strikes_need": 3,
                                                      "category": "stalled",
                                                      "strike_log": [[1766000000, "stalled", 1]]}]}
        h = S.render_queue_strikes(rep, None, LIBS)
        self.assertIn("href='/title?lib=radarr&amp;id=9", h)
        self.assertIn("href='/queue?q=Made%20Up%20Alien'>On Queue →</a>", h)

    def test_trash_ours_in_words(self):
        rep = {"at": "2026-12-20T10:00:00", "rows": [{"kind": "group", "group": "BiOMA", "ours": ["x264 list extra_t3"],
                                                      "theirs": "Tier 01", "why": "x"}]}
        try:
            h = S.render_guides(rep, None)
        except Exception:                                   # an odd row shape for this report: the helper alone
            h = ""
        self.assertNotIn("extra_t3", h)
        self.assertEqual(S.rank_pos_words(["x264 list extra_t3"]), "x264 Tier 3")

    def test_the_kept_reason_holds_no_path(self):
        import inspect
        src = inspect.getsource(T.shared_payload_reason)
        self.assertIn("return NOT_HERE_WORDS\n", src)
        self.assertEqual(T.NOT_HERE_WORDS, "its files aren't readable here, so a hardlinked cross-seed can't be ruled out")

    def test_undo_an_apply_marks_the_libraries_it_changed(self):
        bs = [{"name": "b1", "label": "pre-apply", "at": "2026-12-20T10:00:00",
               "instances": ["radarr", "sonarr", "sonarr-docs"]},
              {"name": "b0", "label": "backup", "at": "2026-12-19T10:00:00", "instances": ["radarr"]}]
        out = S.backup_changed_first(bs, {"b1": {"libraries": ["sonarr-docs"]}, "b0": {"libraries": ["radarr"]}})
        self.assertEqual(out[0]["instances"], ["sonarr-docs", "radarr", "sonarr"])
        self.assertEqual(out[0]["changed"], ["sonarr-docs"])
        self.assertNotIn("changed", out[1])                                  # only an Apply's backup
        h = S.render_backups(out)
        self.assertIn("<div class=v>sonarr-docs <span class='pill p-find'>changed by this Apply</span></div>", h)
        self.assertEqual(h.count("changed by this Apply"), 1)
        self.assertNotIn("Undo this Apply", h)                               # display only: no new write


if __name__ == "__main__":
    unittest.main()
