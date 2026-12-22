"""R2-E: Upgrades, Storage, Queue and Weekly say one number for one list, keep their place, and fit a phone.

S07-03 / S10-09 / S05-07: Upgrades' lead, list, button and per-library line count To fix's to-do rows. S07-05: Show
all opens every row and every link on it keeps all=1. S02-R2-18: Queue's Remove… comes back to its open group.
S01-7 / S07-07: Space hogs folds at 10 rows and has a phone's two lines. S10-07 / S07-04: Weekly's To decide leaves
out the lists from before the update, as Status does. S07-08, S07-09, S07-10, S10-15, S12-O11: wording. Offline;
made-up titles only."""
import datetime, os, re, sys, unittest
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.dirname(HERE))
import _testenv  # noqa: E402,F401  each test starts clean (tests/_testenv.py)
import service as S  # noqa: E402
import test_b1_fix_rows as B1  # noqa: E402
from test_r112_d_pages import LIBS, report  # noqa: E402


def ids(rep, keep):
    """To fix's ids of the flagged titles whose index is in keep (the rows still to do)"""
    fl = rep["instances"]["radarr"]["flagged"]
    return frozenset(S.upgrade_loop_fix_id("radarr", fl[i]) for i in keep)


class UpgradesOneCount(unittest.TestCase):
    def test_lead_list_button_and_library_line_count_the_rows_to_do(self):
        rep = report(18)
        loops = {"todo": 17, "resolved": 1, "rows": 18, "ids": ids(rep, range(1, 18))}
        h = S.render_upgrades(rep, libs=LIBS, loops=loops)
        t = re.sub(r"<[^>]+>", "", h)
        self.assertIn("17 titles to look at (1 more was resolved since the scan): 17 replaced with a lower-scoring "
                      "copy.", t)
        self.assertIn("All 17 on To fix →", h)
        self.assertIn(f"{17 - S.UPGRADE_NEEDS_ROWS} more titles there", h)
        self.assertIn("17 titles to do under Replaced with worse", t)
        self.assertNotIn("18 titles to look at", t)
        sec = h[h.index("id=needs"):h.index("id=titles")]
        self.assertNotIn(">Made Up 0<", sec)                      # the resolved one isn't a row to do
        self.assertIn("<b>17</b> to do · 1 resolved since the scan · 18 in the report", sec)

    def test_nothing_to_do_says_so_with_the_report_count(self):
        rep = report(1)
        h = S.render_upgrades(rep, libs=LIBS, loops={"todo": 0, "resolved": 1, "rows": 1, "ids": frozenset()})
        t = re.sub(r"<[^>]+>", "", h)
        self.assertIn("Nothing to do (1 title in the report: 1 resolved since the scan).", t)
        self.assertNotIn("1 title to look at", t)
        self.assertNotIn("id=needs", h)

    def test_without_to_fix_the_report_count_stands_in(self):
        t = re.sub(r"<[^>]+>", "", S.render_upgrades(report(3), libs=LIBS))
        self.assertIn("3 titles to look at: 3 replaced with a lower-scoring copy.", t)


class ShowAllKeepsItsPlace(unittest.TestCase):
    def test_show_all_does_not_fold_and_every_link_keeps_all(self):
        rep = report(0, recent=40)
        h = S.render_upgrade_titles(rep, {"all": "1", "lib": "radarr"}, LIBS)
        self.assertNotIn("more imports", h)
        self.assertEqual(h.count("<tr id='r-ut-"), 40)
        for href in re.findall(r"href='(/upgrades\?[^']*)'", h):
            self.assertIn("all=1", href, href)
        b = S.upgrades_back_base({"lib": "radarr", "within": "7d", "all": "1"})
        self.assertEqual(b, "/upgrades?lib=radarr&within=7d&all=1")
        self.assertEqual(S.act_back(b + "#r-ut-radarr-1-x"), b + "#r-ut-radarr-1-x")
        self.assertIsNone(S.UPGRADES_BACK_RX.match("/upgrades?all=2"))
        # without Show all: the first 10 open
        self.assertIn("Show 30 more imports", S.render_upgrade_titles(rep, {}, LIBS))


class QueueRemoveLands(unittest.TestCase):
    def test_back_keeps_the_open_group_and_lands_on_it(self):
        b = S.queue_back_base({"open": "stalled"})
        self.assertEqual(b, "/queue?open=stalled")
        self.assertEqual(S.queue_back_base({"open": "Stalled<x"}), "/queue")
        back = b + "#r-q-radarr-ABC-123456"
        self.assertEqual(S.act_back(back), back)
        loc = S.flash_to(back, "msg", "Removed")
        self.assertEqual(S.queue_remove_landing(back, loc), "/queue?open=stalled&msg=Removed#q-stalled")
        # no open group: the flash at the top, as before
        self.assertEqual(S.queue_remove_landing("/queue#r-q-x", "/queue?msg=Removed#msg"), "/queue?msg=Removed#msg")


def hog_files(n):
    return [{"lib": "radarr", "app": "radarr", "item": 900 + i, "title": f"Made Up Hog {i}", "year": 2001,
             "path": f"/movies/Made Up Hog {i}/Made.Up.Hog.{i}.2001.1080p.BluRay.x264-AAA.mkv",
             "size": (40 - i) * 10 ** 9, "codec": "x264", "quality": "Bluray-1080p", "res": "1920x1080",
             "audio": "EAC3 5.1", "runtime": 120, "score": 1965} for i in range(n)]


class StorageFolds(unittest.TestCase):
    def test_ten_rows_open_and_a_phone_line_per_row(self):
        d = {"view": "hogs", "files": {"files": hog_files(25)}, "libs": {"radarr": {"app": "radarr"}}}
        h = S.render_storage(d, {})
        # live review (library-12): Per page 25 shows the 25 rows, no Show N more
        self.assertNotIn("more files", h)
        self.assertIn("class='cards hogs'", h)
        h = S.render_storage(d, {"per": "all"})
        self.assertIn("Show 15 more files", h)
        h = S.render_storage(d, {})
        self.assertEqual(h.count("class='mut hogm'"), 25)
        self.assertIn("radarr · x264 · 1,965 points", h)
        self.assertIn("<summary>File details</summary>", h)
        css = S.CSS
        self.assertIn("table.hogs.cards tr>td:not(:first-child):not(.act){display:none}", css)


class WeeklyDecideIsStatus(B1.Base):
    def test_one_number_for_one_state(self):
        svc = self.service(jobs={})
        fixc = {"newgroups": 2, "hdr": 3, "storage": 4}
        with mock.patch.object(type(svc), "fix_counts", lambda self_, items=None: dict(fixc)), \
                mock.patch.object(type(svc), "result_is_old", lambda self_, n: n == "groups-report"):
            w = svc.weekly_data()
        jobs = {"groups-report": {"old": True}}
        counts = S.status_lists({"jobs": jobs, "to_fix": dict(fixc), "pending_changes": 0, "problems": [],
                                 "fleet": None, "sweep": {}, "strip": {}})[3]
        self.assertEqual(counts["decide"], 2)             # 1.1.2 (decision 6): hdr and storage, a list each
        self.assertEqual(w["needs_split"]["decide"], counts["decide"])
        self.assertIn(f"{S.FIX_AREAS['newgroups']}: 2 (from before the update, not counted)", w["needs_you"])
        # the page's fallback (no split) leaves them out too
        d = dict(w, needs_split=None)
        h = S.render_weekly(d)
        self.assertIn("2 lists to decide", h)


class Words(unittest.TestCase):
    def test_disk_row_and_note(self):
        rows = S.disk_rows([], {f"lib{i}": 4e12 + i * 1e6 for i in range(5)})
        self.assertEqual(rows[0]["location"], "one share for 5 libraries")
        self.assertIn("within 10 GB, or 0.2% of a bigger disk", S.disk_rows_note(rows))

    def test_no_rank_without_parentheses(self):
        rep = report(0, recent=1)
        rep["instances"]["radarr"]["recent"][0].update(old_tier="(no rank)", tier="x265 Tier 2")
        h = S.render_upgrade_titles(rep, {}, LIBS)
        self.assertNotIn("(no rank)", h)
        self.assertIn(">no rank<", h)

    def test_latest_imports_say_their_own_time(self):
        now = datetime.datetime(2026, 12, 21, 12, 0)
        feed = [{"title": "Made Up", "instance": "radarr", "date": "2026-12-21T11:51:00", "release": "Made.Up-AAA",
                 "codec": "x265", "score": 10, "change": "up", "score_delta": 5, "tier": "x265 Tier 2"}]
        h = S.render_recent_upgrades(feed, now=now)
        self.assertNotIn("last night", h)
        self.assertIn("From the upgrade report: the newest import 9 min ago.", h)

    def test_one_name_for_low_quality(self):
        self.assertEqual(S.DICT_STAGE["dict_tier_lq"][1], "Stage: no rank (0 points)")
        self.assertIn("Low quality (LQ)", S.DICT_NONE_NOTE)
        self.assertIn("you list as Low quality (LQ)", dict(S.DICT_LABELS)["dict_tier_lq"])


if __name__ == "__main__":
    unittest.main()
