"""Labels: one name per thing, raw config keys and arr values in words, and the small state fixes
a label needed (a title the upgrade search skips shows Stop skipping everywhere). Made-up names only.
Run: python3 -m unittest discover -s tests -v"""
import datetime, json, os, sys, time, unittest
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.dirname(HERE))
import _testenv  # noqa: E402,F401
import arrtool as T  # noqa: E402
import service as S  # noqa: E402
import test_decisions as D  # noqa: E402

with open(os.path.join(os.path.dirname(HERE), "service.py"), encoding="utf-8") as _fh:
    SRC = _fh.read()


def write_report(svc, kind, data):
    os.makedirs(svc.state_dir, exist_ok=True)
    with open(os.path.join(svc.state_dir, S.REPORTS[kind]), "w") as fh:
        json.dump(data, fh)


class DeleteFileNames(unittest.TestCase):
    def test_two_deletes_two_names(self):
        rep = {"do": "delete-file", "after": "search", "title": "Drive (2011)", "instance": "radarr", "path": "a.mkv"}
        cp = dict(rep, after="unmonitor", title="John Wick (2014)")
        self.assertEqual(S.act_wait_name(rep), "Replace file")
        self.assertEqual(S.act_wait_name(cp), "Delete this copy")
        self.assertEqual(S.delete_file_label(rep), "Replace file")
        self.assertEqual(S.delete_file_label(cp), "Delete this copy")
        page = S.confirm_flat(S.act_confirm_text(rep, {"recycle": "/bin"}))
        self.assertIn("<h2>Replace Drive (2011)'s file?</h2>", page)
        self.assertIn("The arr deletes this file, then searches for a new copy.", page)
        self.assertIn("<h2>Delete this copy of John Wick (2014)?", S.confirm_flat(S.act_confirm_text(cp, {"recycle": "/bin"})))
        self.assertNotIn('"delete-file"', repr(S.ACT_WAIT_NAMES))
        self.assertNotIn('label="Delete file…"', SRC)
        self.assertNotIn('"label": "Delete file…"', SRC)
        self.assertEqual(S.ACT_WAIT_NAMES["episode-search"], "Search now")

    def test_too_soon_names_the_button(self):
        t = datetime.datetime(2026, 12, 11, 0, 34)
        self.assertEqual(S.too_soon_words("Skip 7 days", t, "Edge of Tomorrow"),
                         "Skip 7 days for Edge of Tomorrow was sent at 00:34:00: wait 30 seconds before pressing it "
                         "again.")
        self.assertNotIn("that was just sent at", SRC)

    def test_unmonitor_confirm_names_its_action(self):
        self.assertEqual(S.act_button_label({"do": "unmonitor"}, None), "Unmonitor this title")
        self.assertEqual(S.act_button_label({"do": "monitor"}, None), "Monitor this title")


class SkipState(unittest.TestCase):
    def test_a_skipped_title_shows_stop_skipping(self):
        libs = {"radarr": {"app": "radarr", "mode": "tiered"}}
        r = {"item": 25, "title": "Edge of Tomorrow"}
        self.assertFalse(S.upgrade_snooze("radarr", "radarr", r, libs)["snoozed"])
        t = S.upgrade_snooze("radarr", "radarr", r, libs, {"radarr:25:"})
        self.assertTrue(t["snoozed"])
        self.assertIn("Stop skipping", S.snooze_menu(t, "/fix"))
        self.assertFalse(S.upgrade_snooze("radarr", "radarr", r, libs, {"radarr:26:"})["snoozed"])


class Words(unittest.TestCase):
    def test_trash_refs_in_words(self):
        self.assertEqual(S.known_ref_words("TRaSH: tiered (radarr/web-tier-02)"), "TRaSH: WEB tier 2")
        self.assertEqual(S.known_ref_words("TRaSH: tiered (radarr/hd-bluray-tier-01, radarr/web-tier-01)"),
                         "TRaSH: HD Bluray tier 1, WEB tier 1")
        self.assertEqual(S.known_ref_words("TRaSH: LQ (radarr/lq)"), "TRaSH: low quality")
        self.assertEqual(S.known_ref_words("Dictionarry: 1080p Quality Tier 5"), "Dictionarry: 1080p Quality Tier 5")

    def test_job_name_mid_sentence(self):
        self.assertEqual(S.mid_sentence("File integrity scan"), "file integrity scan")
        self.assertEqual(S.mid_sentence("Plex check"), "Plex check")
        self.assertEqual(S.mid_sentence("TRaSH watch"), "TRaSH watch")

    def test_leaving_soon_rules_in_words(self):
        self.assertEqual(S.ls_rule_words("watched_more_than_days"), "Watched long ago")
        self.assertEqual(S.ls_rule_words("tag_schedules: kids-temp"), "Tag schedule (kids-temp)")
        self.assertEqual(S.ls_rule_words("per season: never_played_added_more_than_days, watched_more_than_days"),
                         "Per season: Never played, Watched long ago")
        self.assertEqual(S.ls_rule_words("something_new"), "something_new")
        self.assertTrue(set(S.LS_RULE_SHOWN) <= set(S.LS_RULE_WORDS))
        cell = S.ls_rule_cell({"rule": "watched_more_than_days", "reason": "last played 900 d ago"})
        self.assertIn("title='watched_more_than_days'>Watched long ago</span>", cell)
        sec = S.ls_rules_section({"radarr": {"watched_more_than_days": 730}})
        self.assertIn("Watched over <b>2 years</b> ago", sec)                        # one sentence a rule
        self.assertNotIn("<code class=mut>watched_more_than_days</code>", sec)    # page words, no config key

    def test_arr_values_in_the_arrs_words(self):
        self.assertEqual(T.arr_value_words("preferAndUpgrade"), "Prefer and Upgrade")
        self.assertEqual(T._fix_value_words("doNotPrefer"), "Do not Prefer")
        self.assertEqual(S._fix_words("bulkSeasonReleases"), "Only for Bulk Season Releases")
        self.assertEqual(S._fix_words("torrent"), "Torrent")
        self.assertEqual(S._fix_words("somethingElse"), "somethingElse")
        self.assertEqual(S._fix_words(None), "(not set)")
        page = S.confirm_flat(S.fix_confirm_text({"do": "mm-propers", "instance": "sonarr-anime"},
                                  {"title": "Change Propers and Repacks in sonarr-anime?", "rows": [
                                      {"name": "Media management", "setting": "Propers and Repacks",
                                       "before": "preferAndUpgrade", "after": "doNotPrefer"}]}))
        self.assertIn("Prefer and Upgrade", page)
        self.assertIn("<b>Do not Prefer</b>", page)
        self.assertNotIn("preferAndUpgrade", page)

    def test_journal_as_a_run(self):
        self.assertEqual(S.journal_words("leaving-soon-20261210-163400.jsonl"), "Leaving Soon sync, Dec 10 16:34")
        self.assertEqual(S.journal_words("actions-20261210.jsonl"), "Page buttons, Dec 10")
        self.assertEqual(S.journal_words("odd.jsonl"), "odd.jsonl")
        self.assertIn("title='plex-addedat-20261201-010203.jsonl'>Plex date fix, Dec 1 01:02",
                      S.journal_html("plex-addedat-20261201-010203.jsonl"))

    def test_summary_words(self):
        self.assertEqual(S.summary_text("VERIFY PASSED"), "Config check passed")
        self.assertEqual(S.summary_text("DRIFT: no drift"), "No edits in the arrs")
        self.assertIn("6 skipped in upgrade search", S.summary_text("SEARCH REPORT: 6 snoozed, 1 to give up on"))

    def test_codec_heading_keeps_lower_case(self):
        h = S.sort_th("x265", "x265", "", "asc", lambda k, d: "/x")
        self.assertIn(">x265</a>", h)
        self.assertIn("title='Sort by x265'", h)
        self.assertIn(">Group</a>", S.sort_th("group", "group", "", "asc", lambda k, d: "/x"))

    def test_config_diff_says_not_set(self):
        self.assertEqual(S.diff_value_words("instances.a.features.language_guards", None), "(not set: on)")
        self.assertEqual(S.diff_value_words("instances.a.url", None), "(not set)")
        self.assertEqual(S.diff_value_words("x", False), "false")

    def test_size_presets_and_units(self):
        self.assertEqual(S.size_preset_words("sqp-uhd"), "SQP UHD")
        self.assertIn("Min (MB/min)", S._qs_rows([], {}))

    def test_lq_rows_and_mode_words(self):
        self.assertEqual(S.LQ_ROW_WORDS, {"lq": "LQ, blocked", "lq_soft": "LQ, last resort"})
        self.assertEqual(S.TIER_LABELS["lq"], "LQ, blocked (never grabbed)")
        out = S.apply_confirm_text({}, {"libraries": [{"instance": "radarr", "changes": 2}]},
                                   {"instances": {"radarr": {"mode": "tiered"}, "radarr-4k": {"mode": "protect"},
                                                  "sonarr-4k": {"mode": "addon"}}})
        self.assertIn("<b>Nothing to change:</b></p>" + S.sc_chips(["sonarr-4k (Language guards only)"]), out)
        self.assertIn("<b>Read only, never written:</b></p>" + S.sc_chips(["radarr-4k"]), out)
        self.assertIn("reads them back to make sure they took, and runs the config check", out)

    def test_notify_types_in_words(self):
        self.assertEqual(S.NOTIFY_TYPE_WORDS["discord"], "Discord")
        self.assertEqual(set(S.NOTIFY_TYPE_WORDS), set(S.NOTIFY_TYPES))

    def test_queue_footer_and_report_only_line(self):
        self.assertIn("never blocklisted (a blocklisted download counts as failed", SRC)
        self.assertNotIn("not blocklisted either unless", SRC)
        self.assertIn('f" Removals turn on under {sched}." if str(hold).startswith("report only")', SRC)


class FixRows(D.HttpBase):
    def test_hardlink_fix_fits_the_cause(self):
        self.start()
        write_report(self.svc, "storage", {"fs": {"not_linked": [
            {"instance": "radarr", "path": "/m/movies/CleanTree (2020)/CleanTree.mkv", "why_code": "usenet",
             "why": "the arr imported this file from a Usenet download",
             "torrent": "/m/torrents/CleanTree.2020.1080p-Grp/CleanTree.mkv", "gb": 4.0},
            {"instance": "radarr", "path": "/m/movies/OldTree (2019)/OldTree.mkv", "why_code": "mounts",
             "why": "two mounts", "torrent": "/m/torrents/OldTree.2019-Grp/OldTree.mkv", "gb": 3.0}]}})
        rows = {r["what"]: r for r in self.svc.fix_items() if r["area"] == "storage"}
        self.assertIn("Once the torrent stops seeding, remove it", rows["CleanTree (2020)"]["fix"])
        self.assertNotIn("Normal for an import made before hardlinks worked", rows["CleanTree (2020)"]["fix"])
        self.assertIn("Normal for an import made before hardlinks worked", rows["OldTree (2019)"]["fix"])

    def test_looping_title_skipped_by_the_search_shows_one_state(self):
        self.start()
        lib = next(n for n, v in self.svc.libs().items() if v.get("app") == "radarr")
        write_report(self.svc, "upgrades", {"at": "2026-12-10T10:00:00", "instances": {lib: {
            "app": "radarr", "flagged": [{"key": "25", "item": 25, "title": "Edge of Tomorrow", "flags": ["loop"]}]}}})
        write_report(self.svc, "search", {"at": "2026-12-10T10:00:00", "give_up": [], "snoozed": [
            {"key": f"{lib}:25:", "next": int(time.time()) + 86400, "manual": True}]})
        row = next(r for r in self.svc.fix_items() if r["area"] == "loops")
        self.assertTrue(row["snooze"]["snoozed"])
        self.assertIn("The upgrade search is skipping it for now", row["fix"])
        self.assertIn("Stop skipping", [s[0] for s in row["steps"]])


if __name__ == "__main__":
    unittest.main()
