"""1.0.8 package B1: the structure of To fix rows. Stable row ids built from report facts, with a one-time carry-over
of hidden rows when an id changes form (N8); group rows with a fold of their members (the "just not first" tip, the
legacy-labeled ones with one Let the upgrade search replace these N…, a season's episodes, one change in several
libraries); "Select all N in this group" and bulk Hide for good (item 13, N9); Looping titles' help said once with a
chain line per row (A1); Filed as fine grouped by reason (A5) and opened by its link (CSS :target); Upgrades' legacy
label chip and filter (A22); Trends' thousands separator and Profiles' Allowed fold (B14).
Offline; made-up titles.

1.1.2 (64, 67-72): To fix's Replaced with worse rows, the confirms' "Left as they are" list, Broken now's Check again
and the slow-page log.

67: Hide on a Replaced with worse row hides that copy, not the title: a new import brings the row back.
68: a one-time "score went down" row gets a plain Search (the bulk Search the ticked… takes it); a real loop keeps
Interactive Search only. 69: a chain a later import put right is no "worse" (an older report too). 70: the grab's own
score is said beside today's when they differ. 71: one "Left as they are" line per title or season, with its files.
72: a failed writer job whose client wasn't reached gets Check again: one read-only connection test, never the job.
64: a request over two seconds is one line in the service log: method, path (no query), seconds, what was running.
Offline; made-up titles only.

To fix: a row reads in short lines (what, why, the release), and a meaning or command every row shares is said
once above the rows, not repeated on each.

1.1.3, the second live review's To fix findings (FIX-1 to FIX-9): a phone's bar shows its Keep the first N ticked,
the torrent tags' advice names what is off, no "tick one there" where there is no switch, a season's row says where
Replace file… is, a row whose files are all marked waits under every section and isn't counted, config findings that
can be done where the page sends you, one Plex scan a library and a page as long as a press, a refusal that names the
row's own button, and advice that starts with what to do. Offline, made-up titles and libraries.

1.1.3, third live review, Problems (PROB-1 to PROB-13, OPS-2): what the tool's own low score does to the upgrade
search's guards and to the rows that list a file, which "replaced with worse" titles really need the owner, and grab
loops said where a title is. For each row this takes off a count, a real case that still counts. Offline; made-up
titles only.

Run: python3 -m unittest discover -s tests -v"""
import datetime, hashlib, json, os, re, subprocess, sys, time, types, unittest
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.dirname(HERE))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, os.path.join(ROOT, "tools"))
import _testenv  # noqa: E402,F401
import arrtool as T  # noqa: E402
import service as S  # noqa: E402
import test_container as C  # noqa: E402
from test_fixhub import wj  # noqa: E402
from _bigdemo import big_demo, get  # noqa: E402
from _bigdemo import text  # noqa: E402
import layout_check as L  # noqa: E402
import test_low_score_real as L_low_score_real  # noqa: E402
import test_ux106_g as G  # noqa: E402
from test_ledger_1_1_2 import CONFIG  # noqa: E402
from test_ledger_1_1_2 import OVERLAY  # noqa: E402


# ---- was test_b1_fix_rows.py

HIN = "first audio track is hin (hin/eng); players start with it"


HIN_JPN = "first audio track is hin (hin/jpn); players start with it"


def lrow(fid, item, title, problem, group="FLUX", season=None, file=None):
    return {"title": title, "year": 2011, "season": season, "item_id": item, "file_id": fid, "group": group,
            "file": file or f"{title}.2011.1080p.BluRay.x264-{group}.mkv", "problems": [problem]}


class Base(C.ServiceBase):
    state = property(lambda self: self.cfg["state_dir"])

    def items(self, svc, area=None):
        return [i for i in svc.fix_items() if area is None or i["area"] == area]


class StableIds(Base):
    def test_language_ids_follow_the_title_and_kind_not_the_number_of_files(self):
        svc = self.service(jobs={})
        wj(self.state, "import-check.json", {"instances": {"radarr": {"rows": [lrow(501, 50, "Made Up One", HIN)]},
                                                           "sonarr": {"rows": [
                                                               lrow(601, 60, "Made Up Show", HIN, season=1),
                                                               lrow(602, 60, "Made Up Show", HIN, season=1)]}}})
        by = {i["id"]: i for i in self.items(svc, "language")}
        self.assertIn("language:radarr:t:50:first", by)                  # one file: the title, never the file id
        self.assertEqual(by["language:radarr:t:50:first"]["was"], ["language:radarr:501"])
        self.assertIn("language:sonarr:t:60:first", by)                  # two files: the same form
        self.assertEqual(by["language:sonarr:t:60:first"]["was"], ["language:sonarr:t:60:audio"])

    def test_a_row_hidden_under_its_old_id_stays_hidden_and_is_not_new(self):
        svc = self.service(jobs={})
        wj(self.state, "import-check.json", {"instances": {"radarr": {"rows": [lrow(501, 50, "Made Up One", HIN)]}}})
        svc.ignored["language:radarr:501"] = "forever"                    # hidden before 1.0.8
        svc.fix_seen = {"ids": ["language:radarr:501", "x:-:y"], "at": "2026-12-01T00:00:00"}
        row = self.items(svc, "language")[0]
        self.assertEqual(row["id"], "language:radarr:t:50:first")
        self.assertTrue(row["ignored"])
        self.assertTrue(row.get("ignored_forever"))
        self.assertEqual(svc.ignored, {"language:radarr:t:50:first": "forever"})    # moved once, not copied
        self.assertFalse(row["new"])
        self.assertTrue(self.items(svc, "language")[0]["ignored"])         # and again: stays hidden
        self.assertNotIn("language", svc.fix_counts())

    def test_a_changed_id_does_not_alert_as_new(self):
        svc = self.service(jobs={})
        wj(self.state, "import-check.json", {"instances": {"radarr": {"rows": [lrow(501, 50, "Made Up One", HIN)]}}})
        svc.fix_seen = {"ids": ["language:radarr:501"], "at": "2026-12-01T00:00:00"}
        self.assertEqual(svc.fix_scan("import-check"), [])
        self.assertIn("language:radarr:t:50:first", svc.fix_seen["ids"])

    def test_usenet_ids_follow_the_report_key_not_its_counting_text(self):
        svc = self.service(jobs={})

        def rep(hours):
            return {"findings": [{"kind": "not_imported", "key": "SABnzbd_nzo_1", "client": "sab",
                                  "text": f"completed {hours} h ago and no arr imported it: a.b.c [tv]"}]}
        wj(self.state, "usenet-audit.json", rep(7))
        a = self.items(svc, "usenet")[0]["id"]
        wj(self.state, "usenet-audit.json", rep(8))
        self.assertEqual(self.items(svc, "usenet")[0]["id"], a)          # the hours moved on, the id didn't
        # a report from before 1.0.8 (no key) keeps the id it had
        wj(self.state, "usenet-audit.json", {"findings": [{"kind": "paused", "text": "SABnzbd is paused"}]})
        old = hashlib.sha1(b"paused|SABnzbd is paused").hexdigest()[:16]
        self.assertEqual(self.items(svc, "usenet")[0]["id"], f"usenet:-:{old}")

    def test_a_download_queue_cleaning_took_off_is_not_sent_to_manual_import(self):
        svc = self.service(jobs={})
        f = {"kind": "not_imported", "key": "SABnzbd_nzo_1", "client": "sab", "text": "completed 9 h ago: a.b.c [tv]"}
        wj(self.state, "usenet-audit.json", {"findings": [f, dict(f, key="SABnzbd_nzo_2", removed="not_upgrade")]})
        plain, off = [i["fix"] for i in self.items(svc, "usenet")]
        self.assertIn("Manual Import", plain)
        self.assertNotIn("Manual Import", off)
        self.assertIn("Queue cleaning took it off", off)

    def test_a_bazarr_with_no_library_is_told_to_tick_them(self):
        row = {"id": 21, "title": "Made Up", "year": 2019, "audio": "kor", "original": "Korean", "dub": False,
               "files": 1, "seasons": [], "subs": "none"}
        for bz, want, no in (({"url": "http://b:6767", "api_key_env": "BZ"}, "names no library", "add a Bazarr"),
                             (None, "No Bazarr covers", "names no library")):
            self.cfg.pop("bazarr", None)
            if bz:
                self.cfg["bazarr"] = bz
            svc = self.service(jobs={})
            wj(self.state, "sub-audit.json", {"instances": {"radarr": {"app": "radarr", "missing": [row]}}})
            fix = self.items(svc, "subs")[0]["fix"]
            self.assertIn(want, fix)
            self.assertNotIn(no, fix)

    def test_a_row_of_a_library_the_check_couldnt_read(self):
        svc = self.service(jobs={})
        r = lrow(501, 50, "Made Up One", HIN)
        wj(self.state, "import-check.json", {"at": "2026-12-15T10:00:00", "instances": {
            "radarr": {"kept_at": "2026-12-14T10:00:00", "not_read": True, "rows": [r]}}})
        (it,) = self.items(svc, "language")
        self.assertTrue(any("radarr didn't answer the last one" in w for w in it["why"]), it["why"])
        rep = svc.report("import-check")
        self.assertEqual(S.report_lib_at(rep, "radarr"), "2026-12-14T10:00:00")
        self.assertEqual(S.report_lib_at(rep, "sonarr"), "2026-12-15T10:00:00")
        self.assertIn("radarr", S.not_read_note(rep))
        self.assertEqual(S.not_read_note(rep, "sonarr"), "")
        up = {"at": "2026-12-15T10:00:00", "days": 30, "instances": {"radarr": {
            "kept_at": "2026-12-14T10:00:00", "not_read": True, "counts": {"up": 1}, "imports": 1}}}
        self.assertIn("Not read by the last check", S.render_upgrades(up))
        self.assertNotIn("Not read by the last check", S.render_upgrades(up, q={"lib": "sonarr"}))

    def test_arrtool_usenet_findings_carry_a_key(self):
        snap = {"queue": {"paused": True, "slots": []}, "history": [
            {"status": "Completed", "category": "tv", "nzo_id": "SABnzbd_nzo_9", "name": "a.b.c", "completed": 1}],
            "settings": {"direct_unpack": "0"}, "warnings": []}
        f = T.usenet_findings(snap, [], set(), now_ts=10 ** 6, exists=lambda p: None)
        keys = {x["kind"]: x.get("key") for x in f}
        self.assertEqual(keys["paused"], "paused")
        self.assertEqual(keys["not_imported"], "SABnzbd_nzo_9")
        self.assertEqual(keys["setting"], "direct_unpack")

    def test_the_rule_is_written_down(self):
        self.assertIn("Never from words this page writes", _testenv.service_source())
        with open(os.path.join(os.path.dirname(S.__file__), "docs", "status-page.md"), encoding="utf-8") as fh:
            self.assertIn("A row's id", fh.read())


class LegacyGroup(Base):
    """item 9: a library's legacy-labeled "just not first" titles are one group row with one button"""

    def report(self, rows):
        wj(self.state, "import-check.json", {"at": "2026-12-15T10:00:00", "instances": {"radarr": {
            "app": "radarr", "rows": rows}}})

    def test_one_group_row_one_button_members_kept(self):
        svc = self.service(jobs={})
        self.report([lrow(1011, 11, "Made Up Ride", HIN, "LEGACY265"), lrow(1012, 12, "Made Up Walk", HIN, "LEGACY264"),
                     lrow(1013, 13, "Made Up Swim", HIN, "FLUX")])
        lang = self.items(svc, "language")
        g = next(i for i in lang if i.get("members"))
        self.assertEqual(g["id"], "language:radarr:first-legacy:English")
        self.assertEqual(g["what"], "2 titles: English is in the file, just not first")
        self.assertEqual(g["gate"], {"action": S.REPLABEL_POST, "fields": {"id": g["id"]}, "cls": "",
                                     "label": "Let the upgrade search replace these 2…"})
        self.assertTrue(g.get("legacy"))
        self.assertEqual(g["members"], ["language:radarr:t:11:first", "language:radarr:t:12:first"])
        for m in lang:
            if m["id"] in g["members"]:
                self.assertEqual((m["grouped"], m["info"]), (g["id"], True))
                self.assertIn("gate", m)                                   # each title keeps its own button
        self.assertEqual(svc.fix_counts().get("language"), 2)             # the group once, the FLUX title once
        # the button names the group; the service turns it into its titles, from its own list
        self.assertEqual(svc.fix_group_members([g["id"], "language:radarr:t:13:first"]),
                         ["language:radarr:t:11:first", "language:radarr:t:12:first", "language:radarr:t:13:first"])
        self.assertEqual(svc.fix_group_members(["language:radarr:first-legacy:Nobody"]),
                         ["language:radarr:first-legacy:Nobody"])         # no such group: left for the gate to refuse
        with mock.patch.object(svc, "auth_on", return_value=True):
            argv, left, over = svc.replabel_argv(svc.fix_group_members([g["id"]]))
        self.assertEqual(argv[-2:], ["--file=radarr:1011:LEGACY265:first-track", "--file=radarr:1012:LEGACY264:first-track"])
        self.assertEqual((left, over), (0, 0))
        with mock.patch.object(svc, "auth_on", return_value=True), self.assertRaises(ValueError):
            svc.replabel_argv([g["id"]])                                  # the gate itself never reads a group id

    def test_an_original_language_never_merges_with_english(self):
        self.cfg["import_check"] = {"languages": ["English", "Japanese"]}
        svc = self.service(jobs={})
        self.report([lrow(1011, 11, "Made Up Ride", HIN, "LEGACY265"), lrow(1012, 12, "Made Up Walk", HIN, "LEGACY265"),
                     lrow(1021, 21, "Made Up Zodiac", HIN_JPN, "LEGACY265"),
                     lrow(1022, 22, "Made Up Dragon", HIN_JPN, "LEGACY265")])
        gs = {i["id"]: i for i in self.items(svc, "language") if i.get("members")}
        self.assertEqual(sorted(gs), ["language:radarr:first-legacy:English", "language:radarr:first-legacy:Japanese"])
        self.assertEqual(len(gs["language:radarr:first-legacy:Japanese"]["members"]), 2)

    def test_a_group_of_one_stays_a_normal_row(self):
        svc = self.service(jobs={})
        self.report([lrow(1011, 11, "Made Up Ride", HIN, "LEGACY265")])
        lang = self.items(svc, "language")
        self.assertEqual(len(lang), 1)
        self.assertFalse(lang[0].get("grouped") or lang[0].get("members"))
        self.assertEqual(lang[0]["gate"]["label"], "Let the upgrade search replace it…")

    def test_a_member_hidden_before_stays_a_hidden_row_of_its_own(self):
        svc = self.service(jobs={})
        self.report([lrow(1011, 11, "Made Up Ride", HIN, "LEGACY265"), lrow(1012, 12, "Made Up Walk", HIN, "LEGACY265"),
                     lrow(1014, 14, "Made Up Hop", HIN, "LEGACY265")])
        svc.ignored["language:radarr:1014"] = "forever"
        lang = self.items(svc, "language")
        g = next(i for i in lang if i.get("members"))
        self.assertEqual(len(g["members"]), 2)
        hop = next(i for i in lang if i["id"] == "language:radarr:t:14:first")
        self.assertTrue(hop["ignored"])
        self.assertFalse(hop.get("grouped"))

    def test_page_group_row_fold_opens_by_css(self):
        svc = self.service(jobs={})
        self.report([lrow(1011, 11, "Made Up Ride", HIN, "LEGACY265"), lrow(1012, 12, "Made Up Walk", HIN, "LEGACY265")])
        items = svc.fix_items()
        h = S.render_fix(items, area="language")
        g = next(i for i in items if i.get("members"))
        gan = S.row_id("grp", g["id"])
        self.assertIn(f"<tbody class=grp id='{gan}'>", h)
        self.assertIn(f"href='#{gan}'", h)
        self.assertIn("See the 2 titles", h)
        self.assertEqual(h.count("class='gm'"), 2)                         # both titles, as rows of the fold
        self.assertIn("Let the upgrade search replace these 2…", h)
        self.assertIn("value='language:radarr:t:11:first'", h)            # members keep their tick boxes
        self.assertIn("(1)", h)                                            # the section counts the group once
        self.assertIn("tbody.grp:not(:target):not(:has(tr.gm:target))>tr.gm{display:none}", S.CSS)


class Episodes(Base):
    """A14: a season's episodes with the same finding are one group row; an episode row names its episode"""

    def test_size_outliers_of_one_season_group(self):
        svc = self.service(jobs={})
        wj(self.state, "group-audit.json", {"instances": {"sonarr": {"rows": [], "size_outliers": [
            {"title": "Made Up Toon", "year": 2002, "season": 2, "item_id": 5, "file_id": 50 + k, "group": "Sev",
             "group_name": "Sev", "file": f"Made Up Toon - S02E0{k}.mkv", "gbh": 0.3, "median": 1.4, "n": 9,
             "res": 1080, "codec": "x265"} for k in (1, 2, 3)]}}})
        size = self.items(svc, "size")
        g = next(i for i in size if i.get("members"))
        self.assertEqual(g["id"], "size:sonarr:eps:5:2:plain")
        self.assertEqual(g["what"], "Made Up Toon S02 · 3 episodes")
        self.assertEqual(len(g["members"]), 3)
        self.assertEqual(svc.fix_counts().get("size"), 1)
        self.assertTrue(all("S02E0" in m["what"] for m in size if m.get("grouped")))
        h = S.render_fix(svc.fix_items(), area="size")
        self.assertIn("See the 3 episodes", h)

    def test_a_group_says_a_shared_detail_once(self):
        d = ["0.3 GB/h; X is usually 1 GB/h", "0.21 GB/h; X is usually 1 GB/h", "0.25 GB/h; X is usually 1 GB/h"]
        self.assertEqual(S.group_detail(d), "0.21 GB/h to 0.3 GB/h; X is usually 1 GB/h")
        self.assertEqual(S.group_detail(["a"]), "a")
        self.assertEqual(S.group_detail(["a; b", "c; d", "e"]), "a; b; c; d; +1 more")

    def test_import_rows_name_their_episode_and_group_by_kind(self):
        svc = self.service(jobs={})
        rows = [{"title": "Made Up Pup", "year": 1990, "season": 3, "item_id": 8, "file_id": 80 + k,
                 "file": f"Made Up Pup - S03E0{k}.mkv", "problems": ["no audio track"]} for k in (1, 2)]
        rows.append({"title": "Made Up Pup", "year": 1990, "season": 3, "item_id": 8, "file_id": 89,
                     "file": "Made Up Pup - S03E09.mkv", "problems": ["unreadable: x"]})
        wj(self.state, "import-check.json", {"instances": {"sonarr": {"rows": rows}}})
        imp = self.items(svc, "import")
        whats = sorted(i["what"] for i in imp if not i.get("members"))
        self.assertIn("Made Up Pup · S03E01", whats)
        self.assertIn("Made Up Pup · S03E09", whats)
        gs = [i for i in imp if i.get("members")]
        self.assertEqual(len(gs), 1)                                       # two "no sound", one unreadable alone
        self.assertEqual(gs[0]["what"], "Made Up Pup S03 · 2 episodes")
        self.assertTrue(gs[0]["id"].startswith("import:sonarr:eps:8:3:"))
        self.assertEqual(gs[0]["igroup"], next(i for i in imp if i.get("grouped"))["igroup"])


class SettingsGroup(Base):
    def test_one_change_in_several_libraries_is_one_row(self):
        svc = self.service({"drift": {"enabled": False}})
        ch = {"at": 100, "section": "Indexer", "what": "changed", "name": "Made Up Tracker (Prowlarr)",
              "fields": [["enableRss", True, False]]}
        wj(self.state, T.ARR_SETTINGS_REPORT, {"at": "2026-12-15T04:50:00", "recent_days": 7, "instances": {
            n: {"app": "radarr" if n.startswith("radarr") else "sonarr", "recent": [dict(ch, id=k)], "changes": []}
            for k, n in enumerate(("radarr", "radarr-disney", "sonarr"))}})
        st = self.items(svc, "settings")
        g = next(i for i in st if i.get("members"))
        self.assertTrue(g["id"].startswith("settings:-:same:"))
        self.assertTrue(g["what"].endswith(" · in 3 libraries"))
        self.assertEqual(g["library"], "radarr, radarr-disney, sonarr")
        self.assertEqual(svc.fix_counts().get("settings"), 1)
        self.assertTrue(all(m["id"].startswith(("settings:radarr:", "settings:radarr-disney:", "settings:sonarr:"))
                            for m in st if m.get("grouped")))
        # a library filter shows the group and that library's row only
        h = S.render_fix(svc.fix_items(), area="settings", lib="sonarr")
        self.assertIn("See the 1 library", h)


class BulkBar(Base):
    def test_bulk_hide_takes_30_days_or_for_good_only(self):
        svc = self.service(jobs={})
        self.assertEqual(svc.ignore_fix_bulk(["language:radarr:t:1:first", "size:-:x"], "forever"), 2)
        self.assertEqual(svc.ignored["size:-:x"], "forever")
        self.assertEqual(svc.ignore_fix_bulk(["dict:-:y"], "30"), 1)
        self.assertNotEqual(svc.ignored["dict:-:y"], "forever")
        for bad in ("7", "0", "90", "forever ", "365", 30):
            with self.assertRaises(ValueError):
                svc.ignore_fix_bulk(["dict:-:z"], bad)
        self.assertNotIn("dict:-:z", svc.ignored)
        with self.assertRaises(ValueError):
            svc.ignore_fix_bulk([f"dict:-:{k}" for k in range(S.BULK_HIDE_MAX + 1)], "forever")
        with self.assertRaises(ValueError):
            svc.ignore_fix_bulk(["problem:-:x"], "forever")

    def test_the_bar_offers_for_good_and_a_hidden_row_says_it(self):
        h = S.hide_form("/fix", "/fix?area=language#language", False, area="language", fid="bh-language")
        # 1.1.2 (R22-01): the bar's first button; "selected for" folds away on a phone
        self.assertIn("<button name=days value=30 class=bfirst title='At most 200 rows a press'>Hide<span class=bxl> "
                      "selected for</span> 30 days</button>", h)
        self.assertIn("<button name=days value=forever ", h)
        self.assertIn("Hide selected until something new</button>", h)       # 1.3.0 (F2-4): it was "for good"
        self.assertIn("Hide selected for good</button>", S.hide_form("/fix", "/fix?area=hdr#hdr", False, area="hdr"))
        svc = self.service(jobs={})
        wj(self.state, "import-check.json", {"instances": {"radarr": {"rows": [lrow(501, 50, "Made Up One", HIN)]}}})
        svc.ignore_fix_bulk(["language:radarr:t:50:first"], "forever")
        items = svc.fix_items()
        self.assertIn("Hidden (1)", S.render_fix(items, area="language"))
        h = S.render_fix(items, area="language", show_ignored=True)
        self.assertIn("hidden until something new", h)
        self.assertIn(">Show again</button>", h)

    def test_select_all_in_one_advice_band(self):
        svc = self.service(jobs={})
        rows = [lrow(700 + k, 70 + k, f"Made Up Lost {k}", "audio is rus; wanted English") for k in range(2)]
        rows += [lrow(800 + k, 80 + k, f"Made Up Tagged {k}", "audio is tagged eng: probably a wrong tag")
                 for k in range(2)]
        wj(self.state, "import-check.json", {"instances": {"radarr": {"rows": rows}}})
        items = svc.fix_items()
        h = S.render_fix(items, area="language")
        miss = next(i for i in items if i["id"] == "language:radarr:t:70:audio")
        tag = next(i for i in items if i["id"] == "language:radarr:t:80:tag")
        self.assertNotEqual(miss["gkey"], tag["gkey"])
        self.assertIn(f"select_all=language%3A{miss['gkey']}#language'>Select these 2</a>", h)
        h2 = S.render_fix(items, area="language", select_all=f"language:{miss['gkey']}")
        ticked = re.findall(r"value='([^']+)' class=bsel[^>]* checked>", h2)
        self.assertEqual(sorted(ticked), ["language:radarr:t:70:audio", "language:radarr:t:71:audio"])
        self.assertTrue(S.FIX_SELECT_RX.match(f"language:{miss['gkey']}"))
        for bad in ("language:g123", "language:G12345678", "language:g12345678x", "a b", "language:g12345678\n"):
            self.assertFalse(S.FIX_SELECT_RX.match(bad), bad)

    def test_bar_sits_above_filed_as_fine(self):
        svc = self.service(jobs={})
        rows = [lrow(700 + k, 70 + k, f"Made Up Lost {k}", "audio is rus; wanted English") for k in range(2)]
        rows.append(dict(lrow(900, 90, "Made Up Sword", "audio is jpn; wanted English"), orig="Japanese"))
        wj(self.state, "import-check.json", {"instances": {"radarr": {"rows": rows}}})
        h = S.render_fix(svc.fix_items(), area="language")
        self.assertLess(h.index("form id=bh-language"), h.index("class=filed id='filed-language'"))


class LoopsAndFiled(Base):
    def test_looping_titles_say_the_help_once_and_what_replaced_what(self):
        svc = self.service(jobs={})
        chain = [{"date": "2026-11-20T10:00:00Z", "tier": "Tier 1", "score": 2000, "change": "new"},
                 {"date": "2026-11-21T10:00:00Z", "tier": "LQ", "score": -7930, "change": "down",
                  "old_tier": "Tier 1", "old_score": 2000, "old": "Made.Up.Film.1080p.x265-GRP.mkv"}]
        wj(self.state, "upgrades.json", {"at": "x", "instances": {
            "radarr": {"app": "radarr", "flagged": [{"title": f"Made Up Loop {k}", "year": 2001, "item": 10 + k,
                                                     "key": f"radarr:{10 + k}", "flags": ["score went down"],
                                                     "chain": chain} for k in range(3)]}}})
        items = svc.fix_items()
        h = S.render_fix(items, area="loops")
        # the help once, above the rows: 1.1.2 (F5-10) its first step, the rest behind one More
        self.assertEqual(h.count("<ul class=steps>"), 2)
        self.assertEqual(h.count("<details class=fxmore>"), 1)   # the steps' (the advice is short: whole)
        self.assertEqual(h.count("<div class=wasnow>"), 3)                 # each row: what replaced what
        self.assertIn("<b class=wnsc>−7,930</b> <span class='bad sdel'", h)   # one minus sign (mobile-7)
        self.assertIn(">−9,930</span>", h)
        self.assertIn("<b class=wnsc>2,000</b>", h)
        self.assertIn("Replaced", h)                                       # the verdict, not the flags
        self.assertNotIn("radarr · score went down", h)
        self.assertNotIn("replaced a legacy label", h)
        legacy = [dict(c, old="Made.Up.Film.1080p.x264-LEGACY264.mkv") if c["change"] == "down" else c for c in chain]
        self.assertTrue(S.loop_chain_pick({"chain": legacy})["legacy"])

    def test_upgrades_marks_and_filters_legacy_label_downgrades(self):
        down = {"date": "2026-11-21T10:00:00Z", "tier": "no rank", "score": 0, "change": "down",
                "old_tier": "x264 Tier 3", "old_score": 1950, "old": "Made.Up.Old.1080p.x264-LEGACY264.mkv"}
        real = dict(down, tier="LQ", score=-9930, old="Made.Up.Real.1080p.x265-GRP.mkv", old_score=0, old_tier="")
        rep = {"at": "2026-12-15T10:00:00", "days": 30, "instances": {"radarr": {"app": "radarr", "flagged": [
            {"title": "Made Up Old", "item": 1, "key": "radarr:1", "flags": ["score went down"], "chain": [down]},
            {"title": "Made Up Real", "item": 2, "key": "radarr:2", "flags": ["score went down"], "chain": [real]}]}}}
        h = S.render_upgrades(rep, q={})
        self.assertIn("replaced a legacy label</span>", h)
        self.assertLess(h.index("Made Up Real"), h.index("Made Up Old"))   # real downgrades first
        self.assertIn("Scored lower (1)", h)
        self.assertIn("Replaced a legacy label (1)", h)
        only = S.render_upgrades(rep, q={"kind": "real"})
        self.assertIn("Made Up Real", only)
        self.assertNotIn("Made Up Old <span", only)
        leg = S.render_upgrades(rep, q={"kind": "legacy"})
        self.assertIn("Made Up Old <span", leg)
        self.assertNotIn("Made Up Real <span", leg)

    def test_filed_as_fine_says_a_shared_reason_once_and_opens_by_its_link(self):
        rows = [{"id": f"language:radarr:t:{k}:audio", "area": "language", "library": "radarr",
                 "what": f"Made Up Sword {k}", "filed": S.FILED_ORIG_AUDIO.format(orig="Japanese"), "info": True,
                 "ignored": False} for k in range(4)]
        rows.append({"id": "language:radarr:t:9:audio", "area": "language", "library": "radarr",
                     "what": "Made Up Odd", "filed": "A reason of its own.", "info": True, "ignored": False})
        h = S.filed_fold(rows, None, "language")
        self.assertEqual(h.count("original language (Japanese)"), 1)
        self.assertIn("<h3 class=fwhy>4 titles, one reason</h3><p class=fwhyr>", h)
        self.assertIn("A reason of its own.", h)
        self.assertIn("<div class=filed id='filed-language'>", h)
        self.assertIn("href='#filed-language'", h)
        self.assertIn("href='#filed-language-x'", h)
        self.assertIn("div.filed:not(:target)>.fbody", S.CSS)


class SmallPages(unittest.TestCase):
    def test_trends_files_have_thousands_separators(self):
        v = {"files": 37365, "x265_now": 60.0, "x265": [50, 60], "codec": {"x265": 6, "x264": 4},
             "misscored_now": 2, "misscored": [3, 2], "cutoff_now": 0, "cutoff_unmet": [4, 0],
             "burn": {"from": 4, "to": 0, "days": 13}, "free_now": 7.9e12, "free": [8e12, 7.9e12], "days_left": 400}
        h = S.render_trends({"radarr": v}, [])
        self.assertIn("37,365 files", h)

    def test_profiles_allowed_list_folds_past_three(self):
        short = [["Bluray-1080p"], ["WEB 1080p", ["WEBDL-1080p", "WEBRip-1080p"]]]
        self.assertNotIn("<details", S.allowed_cell(short))
        long_ = [["Remux-1080p"], ["1080p", ["WEBDL-1080p", "WEBRip-1080p", "Bluray-1080p"]], ["DVD"], ["SDTV"],
                 ["Unknown"]]
        h = S.allowed_cell(long_)
        self.assertTrue(h.startswith("<details class=pfal><summary><span class=nw>Remux-1080p</span> → "
                                     "<span class=nw>Unknown</span> <span class=mut>(7 qualities)</span></summary>"))
        self.assertIn("<span class=nw>WEBRip-1080p</span>", h)
        self.assertEqual(S.allowed_cell(None), "")


# ---- was test_fix_rows_1_1_2.py

LIBS = {"radarr": {"app": "radarr"}, "sonarr": {"app": "sonarr"}}


def flagged(release, flags=("score went down",), date="2026-12-16T10:00:00Z"):
    return {"title": "Made Up Thief", "item": 7, "key": 7, "flags": list(flags),
            "chain": [{"date": date, "release": release, "score": 70, "old_score": 600, "change": "down",
                       "tier": "(no rank)", "old_tier": "x265 Tier 2", "old": "Made.Up.Thief.mkv"}]}


class HideTiedToTheCopy(Base):
    def report(self, *items):
        wj(self.state, S.REPORTS["upgrades"], {"at": "2026-12-16T12:00:00", "days": 30, "instances": {
            "radarr": {"app": "radarr", "flagged": list(items)}}})

    def row(self, svc):
        return next(i for i in svc.fix_items() if i["area"] == "loops")

    def test_a_new_import_brings_a_hidden_row_back(self):
        svc = self.service(jobs={})
        self.report(flagged("Made.Up.Thief.2015.1080p.WEB-DL.H.264-AAA"))
        r = self.row(svc)
        self.assertTrue(r.get("hide_for"))
        svc.ignore_fix(r["id"], "forever")
        r = self.row(svc)
        self.assertTrue(r["ignored"])
        self.assertIn(r["id"], svc.ignored_for)
        # the same copy: still hidden
        self.report(flagged("Made.Up.Thief.2015.1080p.WEB-DL.H.264-AAA"))
        self.assertTrue(self.row(svc)["ignored"])
        # another import of the title: the row is back, and its Hide is gone
        self.report(flagged("Made.Up.Thief.2015.1080p.WEB-DL.H.264-BBB", date="2026-12-18T10:00:00Z"))
        r = self.row(svc)
        self.assertFalse(r["ignored"])
        self.assertNotIn(r["id"], svc.ignored)
        self.assertNotIn(r["id"], svc.ignored_for)

    def test_a_hide_from_before_is_tied_to_the_copy_it_shows_now(self):
        svc = self.service(jobs={})
        self.report(flagged("Made.Up.Thief.2015.1080p.WEB-DL.H.264-AAA"))
        rid = self.row(svc)["id"]
        svc.ignored[rid] = "forever"                 # hidden by 1.1.1: no copy on record
        svc.ignored_for.clear()
        self.assertTrue(self.row(svc)["ignored"])
        self.assertIn(rid, svc.ignored_for)
        svc.save()
        self.report(flagged("Made.Up.Thief.2015.1080p.WEB-DL.H.264-CCC", date="2026-12-19T10:00:00Z"))
        self.assertFalse(self.row(svc)["ignored"])

    def test_show_again_forgets_the_copy(self):
        svc = self.service(jobs={})
        self.report(flagged("Made.Up.Thief.2015.1080p.WEB-DL.H.264-AAA"))
        rid = self.row(svc)["id"]
        svc.ignore_fix(rid, "30")
        svc.ignore_fix(rid, "0")
        self.assertNotIn(rid, svc.ignored_for)

    def test_the_hide_buttons_say_what_they_hide(self):
        h = S.fix_hide_row("loops:radarr:7", "/fix", "Made Up Thief", tied=True)
        self.assertIn("Hide until a new import", h)
        self.assertIn("Hides this downgrade, not the title", h)
        self.assertNotIn("Hide for good", h)
        self.assertIn("Hide for good", S.fix_hide_row("x:-:1", "/fix", "Other"))


class HideTiedToWhatItLists(Base):
    """1.1.9 (P2-1): Hide on a row that sums up several things is for those things: a new one shows the row again"""
    def drift(self, svc, *differs, text="radarr: 1 difference(s) from desired state"):
        def run(name, argv, log, should_abort=None):
            wj(self.state, "drift-history.json", {"differs": {"radarr": list(differs)}})
            return 1, ["DRIFT:", "  " + text]
        with mock.patch.object(svc.runner, "run", run):
            svc.run_job("drift")
        return next(i for i in svc._fix_items_build() if i["area"] == "drift")

    def test_a_later_edit_shows_after_a_hide(self):
        svc = self.service(jobs={"drift": {"at": "04:00"}})
        svc.ignore_fix(self.drift(svc, "a", "b")["id"], "forever")
        self.assertTrue(self.drift(svc, "a", "b")["ignored"])
        self.assertTrue(self.drift(svc, "b")["ignored"])                  # one put right: nothing new
        # the same words and the same number, another edit
        self.assertFalse(self.drift(svc, "b", "c")["ignored"])
        self.assertEqual(svc.ignored, {})

    def test_another_library_shows_and_a_lost_library_is_its_own_row(self):
        svc = self.service(jobs={"drift": {"at": "04:00"}})
        a = self.drift(svc, text="radarr: 1 difference(s) from desired state")
        svc.ignore_fix(a["id"], "forever")
        down = self.drift(svc, text="sonarr: configured but not reachable")
        self.assertNotEqual(down["id"], a["id"])
        self.assertFalse(down["ignored"])
        self.assertFalse(self.drift(svc, text="sonarr: 40 difference(s) from desired state")["ignored"])

    def test_a_hide_from_before_on_such_a_row_ends_once(self):
        svc = self.service(jobs={"drift": {"at": "04:00"}})
        rid = self.drift(svc, "a")["id"]
        svc.ignored[rid] = "forever"                                      # by 1.1.8: what it was for isn't known
        self.assertFalse(self.drift(svc, "a")["ignored"])
        svc.ignore_fix(rid, "forever")
        self.assertTrue(self.drift(svc, "a")["ignored"])

    def mismatches(self, names, count=None):
        wj(self.state, "mismatches.json", {"at": "x", "instances": {"radarr": {
            "app": "radarr", "counts": {"no_tier_match": count or len(names)}, "reencode": [], "remux": [],
            "rows": [{"cause": "no_tier_match", "title": n, "item": 1, "season": None, "group": "G", "tier": "T1",
                      "name": n, "score": 0} for n in names]}}})

    def test_mis_scored_files_of_one_cause(self):
        svc = self.service(jobs={})
        self.mismatches(["Made Up A", "Made Up B"])
        row = lambda: self.items(svc, "misscored")[0]                      # noqa: E731
        svc.ignore_fix(row()["id"], "forever")
        self.assertTrue(row()["ignored"])
        self.mismatches(["Made Up B"])
        self.assertTrue(row()["ignored"])
        self.mismatches(["Made Up B"], count=40)                           # more than the list holds
        self.assertFalse(row()["ignored"])
        svc.ignore_fix(row()["id"], "forever")
        self.mismatches(["Made Up C"])
        self.assertFalse(row()["ignored"])

    def test_a_line_beside_a_hidden_edit_shows(self):
        """1.1.9 (R2-1): also in the row for a profile not scored yet, and when the run's marks can't be read"""
        svc = self.service(jobs={"drift": {"at": "04:00"}})
        for line in ("radarr: 1 difference(s) from desired state", "sonarr: configured but not reachable"):
            svc.ignore_fix(self.drift(svc, "a", text=line)["id"], "forever")
            self.assertTrue(self.drift(svc, "a", text=line)["ignored"])
            self.assertFalse(self.drift(svc, "a", "b", text=line)["ignored"])
        with mock.patch.object(svc, "score_profiles_hint", lambda: "Name a profile"):
            svc.ignore_fix(self.drift(svc, "a")["id"], "forever")
            self.assertTrue(self.drift(svc, "a")["ignored"])
            self.assertFalse(self.drift(svc, "a", "b")["ignored"])
        svc.jobs["drift"].update(differs=None, last="2026-12-24T04:00:00")
        row = lambda: next(i for i in svc._fix_items_build() if i["area"] == "drift")    # noqa: E731
        svc.ignore_fix(row()["id"], "forever")
        self.assertTrue(row()["ignored"])
        svc.jobs["drift"]["last"] = "2026-12-25T04:00:00"                 # the same first lines, another run
        self.assertFalse(row()["ignored"])

    def over(self, names):
        mis = [{"title": n, "item_id": 1, "season": None, "sceneName": n, "group": "G"} for n in names]
        r = T.mismatch_report("radarr", "radarr", mis, [])
        wj(self.state, "mismatches.json", {"at": "x", "instances": {"radarr": r}})
        return r

    def test_a_list_past_500_is_hidden_as_a_whole(self):
        """1.1.9 (R2-5): one gone shows nothing new; a new file past the cut shows the row"""
        svc = self.service(jobs={})
        names = [f"Made Up {k:03}" for k in range(600)]
        self.assertEqual(len(self.over(names)["rows"]), 500)
        row = lambda: self.items(svc, "misscored")[0]                      # noqa: E731
        svc.ignore_fix(row()["id"], "forever")
        for left in (names[1:], names[150:], names):
            self.over(left)                                               # 450 files: the list is whole again
            self.assertTrue(row()["ignored"], len(left))
        self.over(names[1:] + ["Made Up new"])
        self.assertFalse(row()["ignored"])

    def test_the_other_cut_lists_mark_every_row(self):
        rows = [{"id": k, "why": "w", "title": f"T{k}", "hash": f"h{k}", "file": f"f{k}"} for k in range(6)]
        for kind in T.HIDE_THING:
            self.assertIsNone(T.cut_marks(kind, rows, 6))                 # nothing left out: the page marks the rows
        svc = self.service(jobs={})

        def hygiene(rs):
            wj(self.state, T.HYGIENE_REPORT, {"at": "x", "instances": {"sonarr": {
                "anime_type": rs[:3], "anime_marks": T.cut_marks("anime", rs, 3)}}, "pairs": [{
                    "uhd": "radarr-4k", "hd": "radarr", "profile": rs[:3], "profile_marks": T.cut_marks("pair", rs, 3),
                    "counts": {"profile": len(rs), "both": 9}}]})
            wj(self.state, "group-audit.json", {"at": "x", "instances": {"radarr": {"rows": [
                dict(r, stored="", found="G", fix="repair-names") for r in rs[:3]], "marks": [
                    ["", "G", "repair-names", T.cut_marks("group", rs, 3)]] if len(rs) > 3 else []}}})
            wj(self.state, "torrent-audit.json", {"at": "x", "seed_value": {
                "low": rs[:3], "low_marks": T.cut_marks("seed", rs, 3)}})
            got = {i["id"]: i for i in svc.fix_items() if i.get("hide_for")}
            return {k: v for k, v in got.items() if "anime-type" in k or ":profile" in k or k.startswith("group:")
                    or "seed-value" in k}
        ids = list(hygiene(rows[:5]))
        self.assertEqual(len(ids), 4, ids)
        for i in ids:
            svc.ignore_fix(i, "forever")
        for rs, hidden in ((rows[:5], True), (rows[1:5], True), (rows[2:5], True), (rows[2:6], False)):
            for i, r in hygiene(rs).items():
                self.assertEqual(r["ignored"], hidden, (i, len(rs)))

    def test_the_seed_value_row_names_the_last_seeds(self):
        low = [{"hash": "a" * 40, "name": "One", "size": 9e9, "per_gb_month": 0, "idle_days": 40, "seeds": 250},
               {"hash": "b" * 40, "name": "Two", "size": 9e9, "per_gb_month": 0, "idle_days": 40, "seeds": 0},
               {"hash": "c" * 40, "name": "Three", "size": 9e9, "per_gb_month": 0, "idle_days": 40}]
        svc = self.service(jobs={})

        def row(rs):
            wj(self.state, "torrent-audit.json", {"at": "x", "seed_value": {"low": rs}})
            return next(i for i in svc.fix_items() if "seed-value" in i["id"])
        it = row(low)
        self.assertEqual([f.split("idle 40 days")[1] for f in it["files"]], [" · 250 seeds in the swarm", " · no other seed seen", ""])
        self.assertIn("without yours the release may be gone", it["fix"])
        self.assertNotIn("without yours", row(low[:1])["fix"])

    def test_the_reports_store_marks_for_what_they_cut(self):
        class Cli:
            def __init__(self, top):
                self.top = top

            def get(self, path):
                if path == "/tag":
                    return []
                if path == "/qualityprofile":
                    return [{"id": 1, "items": [{"allowed": True, "quality": {"resolution": self.top}}]}]
                return [{"id": k, "tmdbId": k, "title": f"T{k}", "qualityProfileId": 1, "genres": ["Anime"]}
                        for k in range(1, 5)]
        got = T.pair_report(Cli(1080), Cli(1080), "radarr", limit=3)
        self.assertEqual((len(got["profile"]), len(got["profile_marks"])), (3, 4))
        self.assertEqual(len(T.anime_type_check(Cli(1080))), 4)
        old = time.time() - 90 * 86400
        ts = {f"{k}": {"name": f"n{k}", "progress": 1, "size": 9e9, "uploaded": 1, "last_activity": old,
                       "completion_on": old} for k in range(4)}
        got = T.seed_value({"torrents": ts}, limit=3)
        self.assertEqual((len(got["low"]), len(got["low_marks"])), (3, 4))

    def test_a_hide_right_after_a_restart_lasts(self):
        """1.1.9 (R2-8): pressed on a page from before the restart, before To fix was built again"""
        self.mismatches(["Made Up A"])
        rid = self.items(self.service(jobs={}), "misscored")[0]["id"]
        for press in (lambda s: s.ignore_fix(rid, "forever"), lambda s: s.ignore_fix_bulk([rid], "forever")):
            svc = self.service(jobs={})
            press(svc)
            self.assertEqual(svc.hide_tied([rid]), "set")                 # what the answer says
            self.assertTrue(self.items(svc, "misscored")[0]["ignored"])
            self.mismatches(["Made Up B"])
            self.assertFalse(self.items(svc, "misscored")[0]["ignored"])
            self.mismatches(["Made Up A"])

    def test_every_row_that_sums_up_is_tied(self):
        demo = big_demo()
        self.addCleanup(demo.close)
        rows = demo.svc.fix_items()
        seen = {i["area"] for i in rows}
        self.assertTrue({"misscored", "tags"} & seen, seen)
        for area in ("misscored", "group", "tags", "seasons"):
            for i in [i for i in rows if i["area"] == area]:
                self.assertTrue(str(i.get("hide_for")).startswith(S.HIDE_SET), i["id"])

    def test_a_language_hide_is_for_the_files_it_was_pressed_for(self):
        """1.3.0 (F2-4): "for good" also covered another copy, with another language, that came later"""
        def rows(svc, *files):
            wj(self.state, "import-check.json", {"instances": {"radarr": {"rows": [
                lrow(f, 50, "Made Up One", HIN) for f in files]}}})
            return [i["ignored"] for i in svc.fix_items() if i["area"] == "language" and not i.get("members")]
        rid = "language:radarr:t:50:first"
        svc = self.service(jobs={})
        svc.ignored[rid] = "forever"                          # hidden before the update: it stays hidden after it
        self.assertEqual(rows(svc, 501), [True])
        self.assertEqual(rows(svc, 501), [True])
        self.assertEqual(rows(svc, 502), [False])             # another file
        self.assertNotIn(rid, svc.ignored)
        svc.ignore_fix(rid, "forever")
        self.assertEqual(svc.hide_tied([rid]), "set")
        self.assertEqual(rows(svc, 502), [True])

    def test_a_hidden_folder_shows_again_with_another_file(self):
        def rows(svc, *names):
            wj(self.state, "storage-audit.json", {"at": "x", "fs": {"untracked": [
                {"path": f"/m/Made Up One (2001)/{x}.mkv", "gb": 2, "why": "no-title"} for x in names]}})
            return [i for i in svc.fix_items() if "untracked" in i["id"]]
        svc = self.service(jobs={})
        r = rows(svc, "a")
        self.assertEqual(len(r), 1, r)
        svc.ignored[r[0]["id"]] = "forever"
        self.assertEqual([i["ignored"] for i in rows(svc, "a")], [True])
        self.assertEqual([i["ignored"] for i in rows(svc, "a", "b")], [False])

    def test_the_words_say_when_it_comes_back(self):
        h = S.fix_hide_row("drift:-:live", "/fix", "Edits", tied="set")
        self.assertIn("Hide until something new", h)
        self.assertNotIn("Hide for good", h)
        self.assertTrue(S.hide_covers("abc", "abc"))
        self.assertFalse(S.hide_covers("abc", S.hide_set(["a"])))
        self.assertFalse(S.hide_covers(S.hide_set(["a"]), S.hide_set(["a"], 2)))


class CountsAgree(Base):
    """1.1.9 (S5-5): a list's chip and heading say one number, the true one"""
    def remux(self, n):
        r = T.mismatch_report("radarr", "radarr", [], [], [
            {"title": f"Made Up {k}", "item": k, "file": k, "season": None, "name": f"Made.Up.{k}.mkv",
             "quality": "Remux-1080p", "to": "Bluray-1080p", "why": []} for k in range(1, n + 1)])
        wj(self.state, "mismatches.json", {"at": "x", "instances": {"radarr": r}})

    def test_every_mislabeled_remux_counts(self):
        svc = self.service(jobs={})
        self.remux(230)
        rows = svc.fix_items()
        self.assertEqual(svc.fix_counts(rows)["mislabeled-remux"], 230)
        self.assertEqual(S.head_n(self.items(svc, "mislabeled-remux")), "230")
        self.assertEqual(len(svc.remuxlabel_rows()), 230)                 # each row has its button's own row

    def test_a_hide_in_place_gives_the_chip_its_new_words(self):
        svc = self.service(jobs={})
        wj(self.state, T.FILE_ONLY_FILE, {"at": "x", "instances": {"radarr": {"app": "radarr", "count": 456, "rows": [
            {"item": k, "file_id": k, "title": f"Made Up {k}", "year": 2001, "formats": [["MP4", -500]], "gap": 500,
             "penalty": -500} for k in range(1, 201)]}}})
        svc.ignore_fix(self.items(svc, "fileonly")[0]["id"], "forever")
        c = svc.fix_answer_counts("fileonly")
        self.assertEqual((c["chipw"], c["head"]), ("455 not counted", "455 not counted"))
        self.assertIn("455 not counted", S.render_fix(svc.fix_items(), tab="suggestions"))
        with open(os.path.join(ROOT, "ui", "js", "lib", "dialog-inplace.mjs")) as fh:
            self.assertIn("c.chipw", fh.read())


class SearchOnDowngrades(unittest.TestCase):
    def test_a_one_time_drop_gets_a_plain_search_first(self):
        acts = S.upgrade_acts("radarr", "radarr", flagged("Rel-AAA"), LIBS)
        self.assertEqual([a["do"] for a in acts], ["search", "releases"])
        self.assertTrue(all(a["do"] in S.FIX_BULK_ACTS["search"]["dos"] or a["do"] == "releases" for a in acts))
        ep = S.upgrade_acts("sonarr", "sonarr", dict(flagged("Rel-AAA"), key=301), LIBS)
        self.assertEqual([a["do"] for a in ep], ["episode-search", "episode-releases"])

    def test_a_real_loop_keeps_interactive_search_only(self):
        loop = flagged("Rel-AAA", flags=("imported 4 times in 30 days", "score went down"))
        self.assertEqual([a["do"] for a in S.upgrade_acts("radarr", "radarr", loop, LIBS)], ["releases"])
        self.assertEqual([a["do"] for a in S.upgrade_acts("sonarr", "sonarr", dict(loop, key=301), LIBS)],
                         ["episode-releases"])


class FixedChainsAndGrabScores(unittest.TestCase):
    def test_a_chain_put_right_is_no_downgrade(self):
        it = {"title": "Made Up Punch", "flags": ["score went down"], "chain": [
            {"change": "down", "score": -8595, "old_score": 1400, "release": "A"},
            {"change": "up", "score": 1405, "old_score": -8595, "release": "B"}]}
        self.assertEqual(S.upgrade_flags(it), [])
        self.assertEqual(S.upgrade_flagged({"flagged": [it]}), [])
        it["chain"][-1]["score"] = 900               # better than the drop, still under the original
        self.assertEqual(S.upgrade_flags(it), ["score went down"])

    def test_the_grab_score_shows_when_it_differs(self):
        it = flagged("Rel-AAA")
        it["chain"][0]["grab_score"] = -9930
        pick = S.loop_chain_pick(it)
        self.assertEqual(pick["grab_score"], -9930)
        h = S.loop_pair_html(pick)
        # 1.1.2 (R04-3): the grab's score is in the fold under the pair, said as the arr's
        self.assertIn("scored the release -9,930 at the grab", h)
        it["chain"][0]["grab_score"] = 70
        self.assertNotIn("at the grab", S.loop_pair_html(S.loop_chain_pick(it)))


class LeftAsTheyAre(unittest.TestCase):
    def test_one_line_per_season_with_its_files(self):
        why = "its profile '1080p · Keep' has upgrades turned off (a Keep title), so no search replaces it"
        refused = [{"library": "sonarr", "title": "Made Up Show (2014) S02", "why": why, "code": "keep", "item": 3,
                    "season": 2, "file": i} for i in range(12)]
        refused.append({"library": "sonarr", "title": "Other Show (2019) S01", "why": why, "code": "keep",
                        "item": 4, "season": 1, "file": 99})
        g = S.left_groups(refused)
        self.assertEqual([(x["title"], c) for x, c in g], [("Made Up Show (2014) S02", 12),
                                                           ("Other Show (2019) S01", 1)])
        html = S.render_replabel_confirm({"rows": [], "refused": refused, "ids": ["language:sonarr:1"]})
        self.assertEqual(html.count("Made Up Show (2014) S02"), 1)
        self.assertIn("(sonarr), 12 files:", html)
        self.assertNotIn("(sonarr), 1 file:", html)


class CheckAgain(Base):
    KEY = "job failed: qbit-signals"
    MSG = "qbit-signals exited with code 2: STOP: qBittorrent not read: <urlopen error [Errno 111] Connection refused>"

    def test_which_rows_get_it(self):
        self.assertEqual(S.problem_recheck_kind(self.KEY, self.MSG), "qbit")
        self.assertIsNone(S.problem_recheck_kind("job failed: audit", self.MSG))           # it has Run again
        self.assertIsNone(S.problem_recheck_kind(self.KEY, "qbit-signals exited with code 2: KeyError: 'x'"))
        self.assertIsNone(S.problem_recheck_kind("verify failed", self.MSG))
        body, btns = S.problem_html(self.KEY, self.MSG)
        self.assertIn(f"action='{S.PROBLEM_RECHECK_POST}'", btns.replace('"', "'"))
        self.assertIn("Check again", btns)
        self.assertNotIn("/jobs/run", btns)

    def test_it_tests_the_client_and_never_runs_the_job(self):
        svc = self.service(jobs={})
        svc.problems[self.KEY] = {"msg": self.MSG, "since": "2026-12-20T10:00:00"}
        asked = []
        svc.test_client = lambda kind, server=None: (asked.append((kind, server)) or True,
                                                     ["  OK     qBittorrent connection: qBittorrent v5.0 answered",
                                                      "TEST KEY: OK qbit"])
        ok, words = svc.problem_recheck(self.KEY)
        self.assertTrue(ok)
        self.assertEqual(asked, [("qbit", None)])
        self.assertEqual(self.runner.calls if hasattr(self.runner, "calls") else [], [])
        r = svc.problem_recheck_result(self.KEY)
        self.assertTrue(r["ok"])
        body, _ = S.problem_html(self.KEY, self.MSG)
        self.assertIn("qBittorrent answers again", body)
        self.assertIn("clears at the job's next run", body)
        with self.assertRaises(ValueError):          # a second press at once is refused, nothing sent
            svc.problem_recheck(self.KEY)
        self.assertEqual(len(asked), 1)
        # a run of the job since the check: the run says it all
        svc.jobs["qbit-signals"] = {"last": "2999-01-01T00:00:00", "rc": 2}
        self.assertIsNone(svc.problem_recheck_result(self.KEY))

    def test_a_row_that_is_gone_or_has_no_check_again_is_refused(self):
        svc = self.service(jobs={})
        svc.test_client = lambda *a, **k: self.fail("no test for a row that isn't there")
        for key in ("job failed: qbit-signals", "job failed: audit", "verify failed", "x"):
            with self.assertRaises(ValueError):
                svc.problem_recheck(key)

    def test_the_route_is_a_same_origin_post(self):
        src = _testenv.service_source()
        allow = re.search(r"unknown = path not in \(\"/api/stop-sweep\".*?\) \+", src, re.S).group(0)
        self.assertIn("PROBLEM_RECHECK_POST", allow)
        bearer = re.search(r"if not self\._same_origin\(\) and not \(path not in \((.*?)\) \+", src, re.S).group(1)
        self.assertIn("PROBLEM_RECHECK_POST", bearer)            # 1.2.10: named among those a bearer token never opens


class SlowPageLog(Base):
    def test_path_only(self):
        self.assertEqual(S.slow_page_path("/why-not?title=Secret+Title&x=1#a"), "/why-not")
        self.assertEqual(S.slow_page_path("/title/radarr/7"), "/title/radarr/7")
        self.assertEqual(S.slow_page_path("/a b<c>"), "/a?b?c?")

    def test_one_line_with_what_was_running(self):
        svc = self.service(jobs={})
        svc.running = "queue-clean"
        svc.simulate_running = True
        h = types.SimpleNamespace(path="/fix?q=Private+Name", command="GET", service=svc)
        S.Handler._log_slow(h, 19.54)
        with open(os.path.join(svc.state_dir, "logs", "service.log")) as fh:
            line = [x for x in fh if "slow page" in x][-1]
        self.assertIn("slow page: GET /fix 19.5 s while: queue-clean, estimate", line)
        self.assertNotIn("Private", line)

    def test_only_slow_requests_are_written(self):
        written = []

        class H(S.Handler):
            def __init__(self, dur):
                self.dur = dur

            def _log_slow(self, took):
                written.append(round(took, 1))
        now = {"t": 100.0}

        def one(self_):                  # the stdlib's request: parse_request stamps _t0, then the page takes dur
            self_._t0 = now["t"]
            now["t"] += self_.dur
        with mock.patch.object(S.http.server.BaseHTTPRequestHandler, "handle_one_request", one), \
                mock.patch.object(S.time, "monotonic", lambda: now["t"]):
            for d in (0.5, 1.9, 3.0):
                H(d).handle_one_request()
        self.assertEqual(written, [3.0])


class FirstTipRefusal(Base):
    """74: Let the upgrade search replace the ticked… on the "English is in the file, just not first" tip says why"""

    def test_the_refusal_names_the_rows_and_why(self):
        # a Read only library's tip rows (a Managed library's real-group files have their own button, 1.1.2 74 part 2:
        # tests/test_not_first_real.py)
        rows = [{"title": f"Made Up Night {k}", "year": 1990 + k, "item_id": 20 + k, "file_id": 30 + k,
                 "file": f"n{k}.mkv", "orig": "English", "group": "FLUX",
                 "problems": ["first audio track is hin (hin/eng); players start with it"]} for k in range(3)]
        wj(self.state, "import-check.json", {"instances": {"radarr-archive": {"rows": rows}}})
        svc = self.service(jobs={})
        svc.auth_on = lambda: True
        items = svc.fix_items()
        tip = next(i for i in items if i["id"].startswith("language:-:first-tip:"))
        ids = svc.fix_group_members([tip["id"]])
        self.assertEqual(len(ids), 3)
        with self.assertRaises(ValueError) as e:
            svc.replabel_argv(ids)
        msg = str(e.exception)
        self.assertIn("No rows ticked that this can act on", msg)
        self.assertIn("3 rows of radarr-archive", msg)
        self.assertIn("nothing to download", msg)
        self.assertIn("MKVToolNix", msg)


# ---- was test_fix_rows_readable.py

def row(t):
    return {"id": f"mislabeled-remux:disney:{t}", "area": "mislabeled-remux", "library": "disney", "what": t,
            "detail": "held as Remux-1080p → should be Bluray-1080p", "fix": S.REMUX_FIX,
            "cmd": "python3 arrtool.py repair-quality --only disney", "link": None, "overlay": None,
            "means": S.REMUX_MEANS, "ignored": False,
            "why": ["Why: The video was encoded with x265 (a Remux is never re-encoded).", f"Release: {t}.1080p.x265"]}


class Readable(unittest.TestCase):
    def test_shared_meaning_and_command_once(self):
        h = S.render_fix([row("A Goofy Movie (1995)"), row("An Extremely Goofy Movie (2000)")], "mislabeled-remux")
        self.assertEqual(h.count("What it means"), 1)
        self.assertEqual(h.count("repair-quality --only disney"), 1)
        self.assertIn("<div class=mut>Why: The video was encoded with x265", h)
        self.assertIn("<div class=mut>Release: A Goofy Movie (1995).<wbr>1080p.<wbr>x265</div>", h)
        self.assertNotIn("<p class=mut>run on the server</p>", h)

    def test_one_row_keeps_its_own(self):
        h = S.render_fix([row("A Goofy Movie (1995)")], "mislabeled-remux")
        self.assertEqual(h.count("What it means"), 1)


    def test_no_empty_paragraph_when_only_the_meaning_is_shared(self):
        h = S.fix_howto("mislabeled-remux", "", "/fix", means="It means this.")
        self.assertNotIn("<p></p>", h)
        self.assertIn("<p class=mut><b>What it means:</b> It means this.</p>", h)
        self.assertIn("<p><b>What to do:</b>", S.fix_howto("mislabeled-remux", "Do this.", "/fix", means="M."))


class TorrentRowsWithButtonsOff(C.ServiceBase):
    def test_storage_ideas_name_no_button_that_isnt_there(self):
        svc = self.service(jobs={})
        st = svc.state_dir
        os.makedirs(st, exist_ok=True)
        with open(os.path.join(st, S.REPORTS["storage"]), "w") as fh:
            json.dump({"at": "2026-12-12T08:00:00", "fs": {"not_linked": [
                {"path": f"/m/Film {i} (2020)/f.mkv", "gb": 9, "instance": "radarr"} for i in range(4)]}}, fh)
        with open(os.path.join(st, S.arrtool.SPACE_PAUSE_STATE), "w") as fh:
            json.dump({"paused": {"a" * 40: {"name": "X", "at": "2026-12-12T08:00:00"}}}, fh)
        with open(os.path.join(st, S.arrtool.SIGNALS_STATE), "w") as fh:
            json.dump({"last": {"at": "2026-12-12T08:00:00", "rows": [
                {"hash": "b" * 40, "name": "Y", "signal": "dead", "tag": "dead", "ready": False, "has": False}]}}, fh)
        svc.cfg = dict(svc.cfg, qbit={"url": "http://q:8080"})
        items = [dict(i, ignored=False) for i in svc.fix_items()]
        html_ = S.render_fix(items, tab="storage")
        self.assertNotIn("on at see", html_)
        # the amber note at the top says there is no Remove… button; the bands don't repeat it (round 26, D8)
        self.assertNotIn("No Remove… button", html_)
        self.assertIn("torrent rows here have no Remove…", html_)
        self.assertIn("remove it in the torrent client.", html_)
        self.assertNotIn("Remove… asks first", html_)
        self.assertNotIn("((", html_)
        self.assertNotIn("…))", html_)
        tor = [i for i in items if i["area"] == "torrents"]
        sig = next(i for i in tor if i["id"].endswith("signal:dead"))
        # 1.1.2 live review (core-16): no sum to work out
        self.assertIn("1 still being counted: it would be tagged once seen 3 runs in a row", sig["detail"])
        self.assertTrue(sig["fix"].startswith('Turn on "Tag dead and unlinked torrents"'))
        self.assertNotIn("(Turn", sig["fix"])
        self.assertNotIn("0 ready", sig["detail"])
        self.assertEqual(sig["link"], "/settings?tab=schedule&open=qbit-signals#job-qbit-signals")
        html_t = S.render_fix(items, tab=S.FIX_TABS and next(t for t, v in S.FIX_TABS.items() if "torrents" in v[1]))
        self.assertNotIn("on at see", html_t)


# ---- was test_fix113b_fix.py

GONE = "audio is hin; wanted English"


def read(*p):
    with open(os.path.join(ROOT, *p), encoding="utf-8") as fh:
        return fh.read()


class PhoneBar(unittest.TestCase):
    """FIX-1"""

    def test_the_closed_bar_grows_while_it_says_it_is_over(self):
        css = re.sub(r"\s+", "", read("ui", "css", "87-fix113b-fix.css"))
        self.assertIn(":has(>span.qk-over:not(:empty)){max-height:none}", css)
        self.assertIn("qk-over", read("ui", "js", "lib", "quick-bulk.mjs"))

    def test_the_layout_check_looks_at_it(self):
        out = L.rule_bar({"bars": [{"sel": "form#bh-plex", "pos": "sticky", "holder": None, "past": 28,
                                    "text": "Keep the first 20 ticked"}]})
        self.assertEqual([f["rule"] for f in out], ["bar"])
        self.assertIn("Keep the first 20 ticked", out[0]["detail"])
        self.assertIn("28 px past", out[0]["detail"])
        self.assertIn("new Event('oa-ticks')", L.MEASURE_JS_SRC)


class Signals(Base):
    """FIX-2"""

    def row(self, on=False, tick=False, buttons=False, held=()):
        svc = self.service(jobs={"qbit-signals": {"enabled": on, "apply": tick}})
        svc.cfg = dict(svc.cfg, qbit={"url": "http://q:8080"}, qbit_writes={"enabled": buttons})
        wj(self.state, T.SIGNALS_STATE, {"last": {"at": "2026-12-12T08:00:00", "rows": [
            {"hash": c * 40, "name": "Made Up", "signal": "dead", "tag": "dead", "ready": c == "a", "has": False,
             **({"held": T.SIGNAL_NAMED_HOLD} if c in held else {})} for c in "ab"]}})
        return next(i for i in svc.fix_items() if i["id"].endswith("signal:dead"))

    def test_one_only_listed_is_not_promised_a_tag(self):
        d = self.row(on=True, tick=True, buttons=True, held="b")["detail"]
        self.assertIn("1 only listed, never tagged by the job", d)
        self.assertNotIn("still being counted", d)

    def test_only_the_tick_is_off(self):
        r = self.row(on=True, tick=False, buttons=True)
        self.assertTrue(r["fix"].startswith("Tick “add the tags” on the \"Tag dead and unlinked torrents\" job"), r["fix"])
        self.assertIn("Settings → Schedule", r["fix"])
        self.assertNotIn("Integrations", r["fix"])
        self.assertIn("1 would get the tag “dead”", r["detail"])
        self.assertIn("would be tagged once seen", r["detail"])
        self.assertNotIn("next run", r["detail"])

    def test_everything_off_names_each(self):
        r = self.row()
        for w in ("Turn on \"Tag dead", "tick “add the tags” on it", "buttons are off: turn them on at"):
            self.assertIn(w, r["fix"])

    def test_everything_on_promises_the_tag(self):
        r = self.row(True, True, True)
        self.assertTrue(r["fix"].startswith("Filter by the tag in the torrent client"), r["fix"])
        self.assertIn("1 get the tag “dead” on the job's next run", r["detail"])
        self.assertIn("it is tagged once seen", r["detail"])


class KeepOff(unittest.TestCase):
    """FIX-3"""

    def test_the_link_is_only_where_there_is_a_switch(self):
        cases = {"moviesro": ({"app": "radarr", "mode": "protect"}, "Read only library"),
                 "movies4k": ({"app": "radarr", "mode": "tiered", "uhd": True}, "4K library"),
                 "moviesguard": ({"app": "radarr", "mode": "addon"}, S.MODE_WORDS["addon"])}
        for n, (inst, kind) in cases.items():
            h = S.keep_off_html(n, "Made Up", S.keep_off_words(n, inst))
            self.assertNotIn("href", h)
            self.assertNotIn("Tick one", h)
            self.assertIn(kind, h)
            self.assertIn("pick a profile with upgrades off in Radarr", h)
        ok = S.keep_off_html("movies", "Made Up", S.keep_off_words("movies", {"app": "radarr", "mode": "tiered"}))
        self.assertIn("/settings?tab=libraries#lib-movies", ok)
        self.assertIn("Tick one", ok)

    def test_every_unavailable_reason_with_a_settings_link_has_the_switch(self):
        for inst in ({"mode": "protect"}, {"mode": "addon"}, {"mode": "addon", "pack": "anime"}, {"mode": "tiered"},
                     {"mode": "tiered", "uhd": True}, {"mode": "tiered", "features": []}):
            inst = dict(inst, app="radarr")
            adv = S.variant_unavailable("lib", "Keep", {"lib": inst}, {})
            if str(adv[1]).startswith("/settings"):
                self.assertEqual(S.variants_settable("lib", inst), "", inst)

    def test_steps_of_a_library_with_no_keep_copy(self):
        rows = [{"library": n, "steps": [(S.LOOP_NO_KEEP_STEP, None, f": {n} has no Keep copy.")]} for n in ("a", "b")]
        self.assertIn("a, b have none", str(S.loop_steps_once(rows)))


class SeasonRow(Base):
    """FIX-4"""

    def test_a_season_says_where_replace_file_is(self):
        svc = self.service(jobs={})
        wj(self.state, "group-audit.json", {"instances": {"sonarr": {"rows": [], "size_outliers": [
            {"title": "Made Up Toon", "year": 2002, "season": 2, "item_id": 5, "file_id": 50 + k, "group": "Sev",
             "group_name": "Sev", "file": f"Made Up Toon - S02E0{k}.mkv", "gbh": 0.3, "median": 1.4, "n": 9,
             "res": 1080, "codec": "x265"} for k in (1, 2)] + [
            {"title": "Made Up Film", "year": 2002, "file": "Made Up Film.mkv", "group": "Sev", "gbh": 0.3,
             "median": 1.4, "n": 9, "res": 1080, "codec": "x265"}]}}})
        size = self.items(svc, "size")
        g = next(i for i in size if i.get("members"))
        self.assertIn("the buttons for one file are on each episode", g["fix"])
        h = text(S.render_fix(svc.fix_items(), area="size"))
        self.assertEqual(h.count("If it looks bad, Replace file…"), 1, h)            # not again under each episode
        film = next(i for i in size if i["what"].startswith("Made Up Film"))
        self.assertFalse(film.get("acts"))
        self.assertIn("No Replace file… here: the audit", film["fix"])


class Waiting(Base):
    """FIX-5"""

    def rows(self, on):
        wj(self.state, "import-check.json", {"at": "2026-12-20T10:00:00", "instances": {
            "sonarr": {"app": "sonarr", "rows": [lrow(601, 60, "Made Up Show", GONE, "LEGACYREPLACE", season=1)]},
            "radarr": {"app": "radarr", "rows": [lrow(501, 50, "Made Up Film", GONE, "LEGACYREPLACE")]}}})

        def miss(i, title, fid, group, **kw):
            return dict({"id": i, "title": title, "year": 2011, "audio": "hin", "original": "English", "dub": True,
                         "files": 1, "file_rows": [{"file_id": fid, "group": group}]}, **kw)
        # the subtitle check ran before the press: it still has the old group
        wj(self.state, S.REPORTS["subs"], {"at": "2026-12-19T10:00:00", "instances": {
            "sonarr": {"app": "sonarr", "missing": [miss(60, "Made Up Show", 601, "FLUX", seasons=[1]),
                                                    miss(61, "Made Up Other", 611, "FLUX", seasons=[1])]},
            "radarr": {"app": "radarr", "missing": [miss(50, "Made Up Film", 501, "LEGACYREPLACE")]}}})
        svc = self.service(jobs={})
        with mock.patch.object(type(svc), "sweep_job_on", lambda self: on):
            its = svc._fix_items_build()
        return svc, {i["id"]: i for i in its}

    def test_the_same_season_says_the_same_and_isnt_counted(self):
        _svc, by = self.rows(True)
        for k in ("language:sonarr:t:60:audio", "dubbed:sonarr:60", "dubbed:radarr:50", "language:radarr:t:50:audio"):
            self.assertTrue(by[k]["fix"].startswith("Nothing to do here"), (k, by[k]["fix"]))
            self.assertIs(by[k].get("info"), True, k)
            self.assertNotIn("counted once, there", str(by[k].get("why")))
            self.assertTrue(by[k].get("link_first"), k)
            self.assertFalse(by[k].get("gate"), k)
        self.assertFalse(by["dubbed:sonarr:61"].get("info"))              # not marked: still to do
        self.assertTrue(by["dubbed:sonarr:61"]["fix"].startswith("Press Interactive Search"))

    def test_with_the_search_off_it_still_counts(self):
        _svc, by = self.rows(False)
        r = by["language:sonarr:t:60:audio"]
        self.assertFalse(r.get("info"))
        self.assertTrue(r["fix"].startswith("Turn the upgrade search on"))
        self.assertTrue(by["dubbed:sonarr:60"]["fix"].startswith("Turn the upgrade search on"))

    def test_the_review_cards_search_is_not_the_green_button(self):
        svc, by = self.rows(False)
        with mock.patch.object(S, "PAGE_AUTH_FN", lambda: True):
            h = S.fix_actions(by["language:sonarr:t:60:audio"], "/fix?area=language", flat=True) \
                if "flat" in S.fix_actions.__code__.co_varnames else ""
        self.assertTrue(h)
        self.assertNotRegex(h.split("Search season 1")[0], r"class='[^']*\bpri\b")


class Config(unittest.TestCase):
    """FIX-6"""

    def found(self, **insts):
        c = {"schema": 1, "notify": {"targets": [{"type": "ntfy"}]}, "sweep": {"max_searches_per_day": 9},
             "decisions": {"require_x264_text": {}}, "instances": insts}
        return {f["id"]: f for f in T.config_review(c)}

    TIER = {"app": "radarr", "mode": "tiered", "score_profiles": ["1080p"],
            "features": {"variants": ["Keep", "Efficient"]}}

    def test_no_hdr_lane_without_a_managed_4k_library(self):
        f = self.found(movies=self.TIER, movies4k={"app": "radarr", "mode": "protect", "uhd": True})["new:sweep.lanes.fix"]
        self.assertNotIn("hdr", f["what"] + f["why"])
        self.assertIn("language and badfile", f["what"])
        f = self.found(movies=self.TIER, movies4k={"app": "radarr", "mode": "addon", "pack": "uhd"})["new:sweep.lanes.fix"]
        self.assertIn("hdr", f["what"])

    def test_file_only_changes_have_no_settings_link(self):
        got = self.found(movies=dict(self.TIER, score_profiles=["1080p", "1080p" + T.SEP + "Lossless"]),
                         cartoons={"app": "sonarr", "mode": "protect", "features": {"variants": ["Keep"]}})
        for k in ("protect-variants:cartoons", "variant-unlisted:movies:Lossless", "new:sweep.repair_quality"):
            self.assertIsNone(got[k]["link"], k)
            self.assertIn("config/instances.json", got[k]["where"])
        self.assertTrue(got["protect-variants:cartoons"]["harmless"])
        self.assertNotIn("harmless", got["variant-unlisted:movies:Lossless"])

    def test_a_4k_library_is_never_offered_copies(self):
        self.assertNotIn("new:variants", self.found(movies4k={"app": "radarr", "mode": "tiered", "uhd": True}))

    def test_the_page_says_file_only_and_leaves_harmless_ones_uncounted(self):
        import test_config_review as CR
        page = CR.Page()
        page.setUp()
        self.addCleanup(page.doCleanups)
        c = CR.base_cfg()
        c["instances"]["cartoons"] = {"app": "sonarr", "mode": "protect", "features": {"variants": ["Keep"]}}
        c["sweep"]["health_guard"] = False
        by = {r["id"]: r for r in page.rows(c)}
        r = by["config:cartoons:protect-variants:cartoons"]
        self.assertTrue(r["info"])
        self.assertTrue(r["fix"].startswith("Nothing to do unless"))
        self.assertIn("in the config file only", r["fix"])
        self.assertIsNone(r["link"])
        g = by["config:-:guard-off:health_guard"]
        self.assertFalse(g.get("info"))
        self.assertTrue(g["fix"].startswith("Change it in the config file only"))


class Plex(Base):
    """FIX-7"""

    def rows(self, n=3):
        svc = self.service(jobs={})
        svc.cfg = dict(svc.cfg, plex={"url": "http://p:32400"})
        stale = [{"section": sec, "section_key": k, "title": f"Made Up {j}", "episode": f"S01E{j:02d}", "year": 2001,
                  "rk": str(100 + j), "path": f"/data/{sec}/{j}.mkv", "on_disk": False}
                 for sec, k in (("TV", "2"), ("Cartoons", "3")) for j in range(1, n + 1)]
        wj(self.state, "plex-check.json", {"at": "x", "counts": {}, "sections": [], "stale": stale})
        return [i for i in svc.fix_items() if i["area"] == "plex"]

    def test_one_instruction_a_library_and_what_the_button_does(self):
        its = self.rows()
        fixes = {i["fix"] for i in its}
        self.assertEqual(len(fixes), 2)
        for lib in ("TV", "Cartoons"):
            f = next(x for x in fixes if f"the {lib} library" in x)
            self.assertTrue(f.startswith("In Plex, scan"), f)
            self.assertIn("Scan Library Files", f)
            self.assertIn("One scan covers every row", f)
            self.assertIn("Refresh in Plex on a row reads that one item again", f)

    def test_a_page_holds_what_one_press_takes(self):
        self.assertEqual(S.fix_page_size("plex"), S.FIX_BULK_ACTS["plex-refresh"]["max"])
        self.assertEqual(S.fix_page_size("language"), S.FIX_PAGE)
        with mock.patch.object(S, "PAGE_AUTH_FN", lambda: True):
            h = S.render_fix(self.rows(20), area="plex")
        self.assertEqual(len(re.findall(r"<input type=checkbox form=bh-plex name=id ", h)), 20)


class Refusals(unittest.TestCase):
    """FIX-8"""

    def test_every_button_is_named_as_its_row_has_it(self):
        for k in S.FIX_BULK_ACTS:
            w = S.fix_row_refuses({"id": "x:y:1", "area": "storage", "library": "y"}, k)
            self.assertNotIn("Let the upgrade search", w)
        self.assertIn("Allow an upgrade… button", S.fix_row_refuses({"id": "x:y:1", "area": "loops"}, "sweep-allow"))

    def test_a_blocked_file_says_why(self):
        r = S.held_fix_row("movies", {"movies": {"app": "radarr", "mode": "tiered"}},
                           {"id": 3, "title": "Made Up", "year": 2001, "guard": "blocked", "why": "x",
                            "holds": [["blocked", "scores -10000"]]})
        self.assertIn("scored as blocked", S.fix_row_refuses(dict(r, area="held", id="held:movies:3:"), "sweep-allow"))


# how a line that says what to do may start (FIX-9): a verb, or the place to do it. A new advice text joins by starting
# with one
STARTS = re.compile(
    r"^(Add|Approve|Change|Check|Choose|Compare|Decide|Delete|Do|Filter|Fix|Free|Give|Hide|If|In|Keep|Leave|Let|Look|"
    r"Make|Mark|Move|Name|Nothing|Once|Open|Pick|Place|Play|Plex|Press|Raise|Read|Remove|Rename|Resume|Run|Safe to leave|"
    r"Scan|Search|Seed|Set|Skip|Stage|Start|Tag|Tick|Turn|Undo|Unmonitor|Use)\b")


class ActionFirst(unittest.TestCase):
    """FIX-9"""

    def test_every_advice_of_the_big_demo_starts_with_what_to_do(self):
        bad = set()
        for state in ("applied", "before"):
            try:
                demo = big_demo(state)
            except (KeyError, ValueError, SystemExit):
                continue
            with demo:
                for i in demo.svc.fix_items():
                    f = str(i.get("fix") or "")
                    if f and not STARTS.match(f):
                        bad.add((i["area"], f[:110]))
        self.assertEqual(sorted(bad), [])

    def test_every_advice_text_in_the_code(self):
        names = ["LANG_AUDIO_FIX", "LANG_TAG_FIX", "LANG_ORIG_NOT_FIRST_FIX", "LANG_RELABEL_MISSING_FIX", "LANG_MARKED_WAITS",
                 "LANG_MARKED_OFF", "LANG_FIRST_LEGACY_LEAD", "LANG_SERVER_HOW_ANY", "IMPORT_FIX_DEFAULT", "REMUX_FIX",
                 "REMUX_FIX_NO", "HEALTH_GROUP_FIX", "LOOP_FIX", "LOOP_FIX_SKIPPING", "HELD_FIX", "HELD_FIX_UNREAD",
                 "HELD_FIX_BLOCKED", "HELD_FIX_CHOICE", "HELD_FIX_CHOICE_MORE", "MONITOR_LOW_FIX", "EFFREFUSE_FIX", "SUBS_OLD_REPORT", "SUBS_UNCHECKED_FIX",
                 "REQUEST_APPROVAL_FIX", "MS_STALE_UNSURE", "MISMATCH_FIX_DEFAULT", "MISMATCH_NO_RANK_MIXED_FIX"]
        texts = [(n, getattr(S, n)) for n in names]
        texts += [(f"import {rx.pattern}", t) for rx, t in S.IMPORT_PROBLEM_FIX]
        texts += [(k, t) for d in (S.MISMATCH_CAUSE_FIX, S.MISMATCH_NO_RENAME_FIX, S.MS_STALE_GONE, S.LANG_SERVER_HOW)
                  for k, t in d.items()]
        texts += [(k, v[1]) for k, v in S.UNMANAGED_WHY.items()]
        texts += [("hdr", S.hdr_fix(["not a 4K file"])), ("hdr", S.hdr_fix(["not a 4K file"], "x"))]
        self.assertEqual([(k, t[:90]) for k, t in texts if not STARTS.match(t)], [])


# ---- was test_fix113c_prob.py

LABEL = "LEGACYREPLACE"


LONG = "Allow an upgrade…"


def at(days=0.0):
    return (datetime.datetime.now().astimezone() - datetime.timedelta(days=days)).isoformat(timespec="seconds")


def text_fix113c_prob(h):
    return re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", h))


def link(days, release, score, was=None, **kw):
    """one import of a chain"""
    ch = "new" if was is None else "up" if score > was else "same" if score == was else "down"
    return dict({"date": at(days), "release": release, "score": score, "old_score": was, "change": ch, "by": "arr",
                 "tier": "(no rank)", "old_tier": "(no rank)", "old": "" if was is None else "Old.Copy-AAA.mkv"}, **kw)


def title(*chain, flags=("score went down",), item=7, **kw):
    return dict({"title": "Made Up Harbor", "item": item, "key": item, "season": None, "flags": list(flags),
                 "imports": len(chain), "gap": 100, "managed": True, "chain": list(chain)}, **kw)


class Drift(unittest.TestCase):
    """PROB-1: the low score's own drop is no score drift; every other drop, and every other guard, still holds"""
    ADDED = "2026-11-14T10:00:00Z"
    REL = "Made.Up.Harbor.2016.1080p.BluRay.x265-QxR"

    @classmethod
    def setUpClass(cls):
        cls.model = T.Model(config_path=CONFIG, overlay_path=OVERLAY)
        cls.lib = "radarr"

    def hold(self, group, score, grabbed):
        f = {"id": 5, "relativePath": f"{self.REL}.mkv", "sceneName": self.REL, "customFormatScore": score,
             "customFormats": [], "dateAdded": self.ADDED, "size": 4 * 1024 ** 3, "releaseGroup": group,
             "quality": {"quality": {"resolution": 1080}}, "mediaInfo": {"videoCodec": "x265", "resolution": "1920x1080"}}
        rec = {"id": 1, "eventType": "downloadFolderImported", "movieId": 7, "date": self.ADDED, "sourceTitle": self.REL,
               "downloadId": "d1", "data": {"fileId": "5", "customFormatScore": str(grabbed)}}
        idx = T.provenance_index(T.provenance_update({}, [rec], "radarr", time.time()))
        ctx = {"sw": {}, "prov": idx, "compact_names": set(),
               "label_cost": lambda g, _r, _p: 1700 if T.tool_set_label(self.model, g["releaseGroup"]) else 0}
        return dict(T.hold_reasons({}, [f], [f], [f], {"cutoffFormatScore": 9000, "formatItems": []}, "p", ctx, "radarr", 7))

    def test_only_the_labels_own_drop_is_left_out(self):
        self.assertNotIn("drift", self.hold(LABEL, 100, 1800))           # held before the fix
        self.assertIn("drift", self.hold("QxR", 100, 1800))              # any other file: still held
        w = self.hold(LABEL, 100, 3800)                                  # fell by more than the label makes: still held
        self.assertIn("left out", w["drift"])
        self.assertIn("1,800", w["drift"])

    def test_the_cost_is_worked_out_from_the_library_and_is_0_for_every_other_file(self):
        cost = T.label_cost_reader(self.model, self.lib, "radarr")
        rel, pname = "Made.Up.Harbor.2016.1080p.BluRay.x264-CtrlHD", "HD"
        f = {"relativePath": f"{rel}.mkv", "size": 9 * 1024 ** 3, "releaseGroup": LABEL,
             "quality": {"quality": {"resolution": 1080}}}
        self.assertGreater(cost(f, rel, pname), 500)
        self.assertEqual(cost(dict(f, releaseGroup="CtrlHD"), rel, pname), 0)
        self.assertEqual(cost(dict(f, relativePath="Made Up Harbor.mkv"), None, pname), 0)     # no group known
        with mock.patch.object(type(self.model), "protected", lambda self, n: True):
            self.assertEqual(T.label_cost_reader(self.model, self.lib, "radarr")(f, rel, pname), 0)

    def test_docs(self):
        for doc in ("write-gates.md", "commands.md"):
            with open(os.path.join(os.path.dirname(HERE), "docs", doc), encoding="utf-8") as fh:
                self.assertIn("the drop the low score itself makes", re.sub(r"\s+", " ", fh.read()), doc)


@L_low_score_real.only_own_tests
class DryRunHolds(G.Command):
    """PROB-1: the dry run of the press says which files a guard would still hold"""
    NF = "radarr:12:not-first:Silence"

    def run_real(self):
        rc, out = self.run_cmd(T.cmd_relabel_real, file=[self.NF], max=T.REALLOW_MAX, page=True, apply=False,
                               understood=False, undo=None, only=None)
        self.assertEqual(rc, 0)
        return self.last(out)["rows"][0]

    def test_unknown_none_and_held(self):
        self.plan_apply()
        self.assertIsNone(self.run_real()["held"])                       # the history was never read: not known
        for holds, want in (([], []), ([["handpicked", "its file was picked by hand"]],) * 2):
            with mock.patch.object(T, "label_holds_reader", lambda *a, _h=holds: lambda f, it: _h):
                self.assertEqual(self.run_real()["held"], want)
        self.assertEqual(self.writes(), [])


class ConfirmNamesHeld(unittest.TestCase):
    ROW = {"library": "radarr", "file": 31, "item": 21, "title": "Made Up Night (2001)", "name": "Made.Up.Night.mkv",
           "from": "FLUX", "to": LABEL, "reason": "not-first", "problem": "first audio track is hin (hin/eng)"}

    def test_both_confirms(self):
        rows = [dict(self.ROW, held=[["handpicked", "its file was picked by hand (sweep.respect_handpicked)"]]),
                dict(self.ROW, file=32, title="Made Up Day (2002)", held=[]), dict(self.ROW, file=33, held=None)]
        h = S.label_held_html(rows)
        self.assertIn("would still hold 1 file", text_fix113c_prob(h))
        self.assertIn("Made Up Night (2001)", h)
        self.assertNotIn("Made Up Day", h)
        self.assertIn("Its file was picked by hand.", h)
        self.assertIn(LONG, h)
        self.assertIn("isn't known yet", h)
        self.assertEqual(S.label_held_html([dict(self.ROW), dict(self.ROW, held=[])]), "")
        blocked = S.label_held_html([dict(self.ROW, held=[["blocked", "x"]])])
        self.assertNotIn(LONG, blocked)                                  # no press lifts it: never advised
        p = {"ids": ["x"], "rows": rows, "refused": [], "left": 0, "more": 0, "needs_plan": [], "format": "f",
             "label": LABEL, "switch_on": True, "summary": []}
        self.assertIn("would still hold 1 file", text_fix113c_prob(S.render_realow_confirm(p)))
        self.assertIn("would still hold 1 file", text_fix113c_prob(S.render_replabel_confirm(p)))


class Marked(Base):
    """PROB-2, 9, 10: the rows of files with the low score"""

    def build(self, on=True, group=LABEL, rep_at=None, holds=(), meta=None, seasons=(1,)):
        wj(self.state, "import-check.json", {"at": rep_at or at(), "instances": {
            "sonarr": {"app": "sonarr", "rows": [lrow(600 + s, 60, "Made Up Show", GONE, group, season=s)
                                                 for s in seasons]},
            "radarr": {"app": "radarr", "rows": [lrow(501, 50, "Made Up Film", GONE, group)]}}})
        wj(self.state, T.SWEEP_PREVIEW_FILE, {"at": at(), "rows": [dict(
            {"instance": n, "id": i, "season": sn, "guard": g, "why": w, "holds": [[g, w]], "files_fp": "fp1", "files_n": 1,
             "files_names": ["x.mkv"], "title": "x"}) for n, i, sn, g, w in holds]})
        if meta:
            wj(self.state, "sweep-meta.json", meta)
        svc = self.service(jobs={})
        with mock.patch.object(type(svc), "sweep_job_on", lambda self: on):
            return svc, {i["id"]: i for i in svc._fix_items_build()}
    HAND = "its file was picked by hand; the upgrade search never replaces it"
    MOV = "language:radarr:t:50:audio"
    TV = "language:sonarr:t:60:audio"

    def test_a_held_file_is_never_told_to_wait(self):
        _s, by = self.build(holds=[("radarr", 50, "", "handpicked", self.HAND)])
        r = by[self.MOV]
        self.assertFalse(r.get("info"))                                  # counts: nothing replaces it by itself
        self.assertNotIn("Nothing to do", r["fix"])
        self.assertIn("picked by hand", r["fix"])
        self.assertIn(LONG, r["fix"])
        self.assertEqual(r["acts"][0]["do"], "sweep-allow")
        self.assertTrue(by[self.TV].get("info"))                         # not held: waits, and isn't counted
        self.assertTrue(by[self.TV]["fix"].startswith("Nothing to do here"))

    def test_any_held_season_counts_and_an_until_row_holds_nothing(self):
        _s, by = self.build(seasons=(1, 2), holds=[("sonarr", 60, 2, "drift", "scored 1,800, now 0"),
                                                   ("radarr", 50, "", "until", "at its until score")])
        self.assertFalse(by[self.TV].get("info"))
        self.assertTrue(by[self.MOV].get("info"))

    def test_a_guard_no_press_lifts(self):
        _s, by = self.build(holds=[("radarr", 50, "", "blocked", "a block format")])
        self.assertFalse(by[self.MOV].get("info"))
        self.assertNotIn(LONG, by[self.MOV]["fix"])

    def test_the_press_marks_its_rows_at_once(self):
        d = os.path.join(self.state, "journals")
        os.makedirs(d, exist_ok=True)

        def journal(name, when, group):
            with open(os.path.join(d, name), "w", encoding="utf-8") as fh:
                for ph in ("attempt", "ok"):
                    fh.write(json.dumps({"at": when, "instance": "radarr", "phase": ph, "path": "/moviefile/501",
                                         "body": {"releaseGroup": group}}) + "\n")
        rep = at(0.2)
        _s, by = self.build(group="FLUX", rep_at=rep)
        self.assertFalse(by[self.MOV].get("info"))
        journal("replace-real-20261222-100000.jsonl", at(0.1), LABEL)
        _s, by = self.build(group="FLUX", rep_at=rep)
        self.assertTrue(by[self.MOV].get("info"), by[self.MOV]["fix"])
        self.assertFalse(by[self.TV].get("info"))                        # not pressed: still to do
        journal("replace-real-undo-20261222-110000.jsonl", at(0.05), "FLUX")
        _s, by = self.build(group="FLUX", rep_at=rep)
        self.assertFalse(by[self.MOV].get("info"))                       # the Undo takes it off again
        os.remove(os.path.join(d, "replace-real-undo-20261222-110000.jsonl"))
        _s, by = self.build(group="FLUX", rep_at=at(0.01))               # the check has read it since: its own word
        self.assertFalse(by[self.MOV].get("info"))

    def test_the_press_runs_the_import_check_again(self):
        with open(os.path.join(os.path.dirname(HERE), "service_parts", "19_ui_extras.py"), encoding="utf-8") as fh:
            self.assertIn('"realow": (("sub-audit", "import-check"), "")', fh.read())

    def test_scores_the_same_is_not_said_of_a_marked_file(self):
        self.assertIn("language_marked", T.FIX_CANT)
        self.assertNotIn("scores the same", T.FIX_CANT["language_marked"])


class Standing(unittest.TestCase):
    """PROB-3, 5, 7, 11: what is no problem, each beside the real one it must not hide"""
    A, B, C = "Made.Up.Harbor.1080p.x265-AAA", "Made.Up.Harbor.1080p.x265-BBB", "Made.Up.Harbor.1080p.x265-CCC"

    def test_a_low_import_score_waits_for_the_audit(self):
        it = title(link(0.2, self.A, 0, 1800, grab_score=2200))
        self.assertEqual(T.loop_standing(it), "waiting")
        for real in (dict(it, managed=False),                            # no audit scores it
                     title(link(9, self.A, 0, 1800, grab_score=2200)),   # waited long enough
                     title(link(0.2, self.A, 0, 1800, grab_score=900)),  # the release itself was worse
                     dict(it, now_score=0)):                             # the audit did score it low
            self.assertIsNone(T.loop_standing(real))

    def test_settled_and_a_real_loop(self):
        fl = ("imported 3 times in 30 days",)
        ch = (link(20, self.A, 1000, 900), link(15, self.B, 900, 1000), link(10, self.C, 2000, 900))
        self.assertEqual(T.loop_standing(title(*ch, flags=fl, now_score=2000)), "settled")
        self.assertIsNone(T.loop_standing(title(*ch, flags=fl, now_score=500)))              # worse than it had
        self.assertIsNone(T.loop_standing(title(*ch[:2], link(1, self.C, 2000, 900), flags=fl, now_score=2000)))
        back = ch[:2] + (link(10, self.A, 1000, 900),)                                       # A came back: a loop
        self.assertIsNone(T.loop_standing(title(*back, flags=fl, now_score=1000)))

    def test_the_same_release_again_and_a_real_loss_before_it(self):
        same = link(10, self.A, -500, 0, old=self.A + ".mkv", size=1000, old_size=1000)
        self.assertEqual(T.loop_standing(title(same, now_score=0)), "same")
        self.assertIsNone(T.loop_standing(title(dict(same, old_size=3000), now_score=-500)))     # another file
        self.assertIsNone(T.loop_standing(title(link(12, self.B, 1800), same, now_score=0)))    # a better copy lost

    def test_a_marked_file_is_no_loss_and_a_real_loss_is(self):
        it = title(link(10, self.A, 100, 1800), now_score=1850)
        self.assertEqual(T.loop_standing(dict(it, now_marked=True)), "marked")
        self.assertIsNone(T.loop_standing(dict(it, now_score=100)))
        # a marked title that is a loop is still one
        loop = title(link(9, self.A, 900, 1000), link(6, self.B, 1000, 900), link(4, self.A, 900, 1000),
                     flags=("imported 3 times in 30 days",), now_score=900, now_marked=True)
        self.assertIsNone(T.loop_standing(loop))

    def test_the_same_release_that_keeps_coming_back_says_why(self):
        it = title(link(12, self.A, 1850, 1350, grab_score=1850), link(5, self.A, 1850, 1350, grab_score=1850),
                   flags=("imported 3 times in 30 days",), now_score=1350, now_file=self.A + ".mp4",
                   now_own=[["Not an MP4", -500]])
        self.assertIsNone(T.loop_standing(it))                           # PROB-6: still counts
        w = S.loop_again_words(S.loop_chain_pick(it))
        self.assertIn(".mp4 file scores 500 less than its name", w)
        self.assertIn("your own format “Not an MP4” takes 500 off", w.replace("−", "-"))
        self.assertIn("Skip it in the upgrade search", w)
        self.assertEqual(S.loop_again_words(S.loop_chain_pick(dict(it, now_score=1850))), "")

    def test_the_audit_scores_a_marked_file_by_its_own_group(self):
        model = T.Model(config_path=CONFIG, overlay_path=OVERLAY)
        name = "Made.Up.Harbor.2016.1080p.BluRay.x265-QxR"

        def judged(group):
            it = title(link(10, name, 100, 1800))
            T.flagged_now_scores(model, "radarr", "radarr", [it], {"at": at(), "instances": {"radarr": {
                "app": "radarr", "read_at": at(), "unsure": [], "files": [{
                    "item": 7, "title": "x", "name": name, "file": name + ".mkv", "group": group, "size": 4 * 1024 ** 3,
                    "res": 1080, "codec": "x265", "profile": "", "season": None}]}}})
            return it
        a, b = judged(LABEL), judged("QxR")
        self.assertTrue(a["now_marked"])
        self.assertNotIn("now_marked", b)
        self.assertEqual(a["now_score"], b["now_score"])

    def test_an_older_report_still_renders(self):
        old = title(link(10, self.A, 1000, 1800))
        for k in ("gap", "managed"):
            old.pop(k)
        self.assertIsNone(T.loop_standing(old))
        self.assertEqual(S.loop_kind(old["flags"], S.loop_chain_pick(old)), "down")


class LoopRows(Base):
    """PROB-4, 8, 11 on To fix"""
    REL = "Made.Up.Harbor.1080p.x265-AAA"

    def rows(self, *items, rest=(), queue=None, on=True, holds=()):
        wj(self.state, "upgrades.json", {"at": at(), "days": 30, "instances": {"radarr": {"app": "radarr",
                                                                                      "flagged": list(items)}}})
        wj(self.state, S.REPORTS["queue"], {"at": at(), "grab_loops": queue or []})
        wj(self.state, T.SWEEP_PREVIEW_FILE, {"at": at(), "rows": [
            {"instance": "radarr", "id": 7, "season": "", "guard": g, "why": "picked by hand", "holds": [[g, "picked by hand"]],
             "files_fp": "f", "files_n": 1, "files_names": [], "title": "x"} for g in holds]})
        svc = self.service(jobs={})
        until = time.time() + 5 * 86400
        with mock.patch.object(type(svc), "loop_rested", lambda self: {k: until for k in rest}), \
                mock.patch.object(type(svc), "sweep_job_on", lambda self: on):
            return svc, [i for i in svc._fix_items_build() if i["area"] == "loops"]

    def keys(self, it):
        """the rest key of the title, as the page asks for it"""
        return ["radarr:7:"]

    def test_a_rest_hides_no_clear_loss(self):
        bad = title(link(5, self.REL, 1000, 2600), now_score=770)
        ok = title(link(5, self.REL, 1000, 2600), now_score=2590)
        svc, r = self.rows(bad, rest=self.keys(bad))
        self.assertFalse(r[0].get("filed"), r[0].get("filed"))
        h = text_fix113c_prob(S.render_fix(r, area="loops"))
        self.assertIn("Had a copy that scored 2,600, now 770", h)
        self.assertIn("Stop skipping", h)
        _s, r = self.rows(ok, rest=self.keys(ok))
        self.assertTrue(r[0].get("filed"))

    def test_a_grab_loop_is_said_first_and_a_search_isnt_the_button(self):
        bad = title(link(5, self.REL, 0, 1800), now_score=0)
        _s, r = self.rows(bad, queue=[{"instance": "radarr", "key": "7", "grabs": 23, "imported": 0, "hint": "Look first."}])
        h = text_fix113c_prob(S.render_fix(r, area="loops"))
        self.assertIn("23 grabs in the last 7 days, none imported", h)
        self.assertEqual([a["do"] for a in r[0]["acts"]], ["releases"])
        self.assertNotIn("rowpri", S.render_fix(r, area="loops").split("none imported")[1].split("</li>")[0])
        _s, r = self.rows(bad, queue=[{"instance": "radarr", "key": "8", "grabs": 23, "imported": 0}])
        self.assertNotIn("none imported", S.render_fix(r, area="loops"))                    # another title's

    def test_a_marked_file_is_filed_only_while_the_search_can_replace_it(self):
        it = title(link(5, self.REL, 100, 1800), now_score=1850, now_marked=True)
        self.assertTrue(self.rows(it)[1][0].get("filed"))
        held = self.rows(it, holds=("handpicked",))[1][0]
        self.assertFalse(held.get("filed"))
        h = text_fix113c_prob(S.render_fix([held], area="loops"))
        self.assertIn("won't replace it yet: picked by hand", h.replace("&#x27;", "'"))
        self.assertNotIn("at its normal pace", h)
        self.assertFalse(self.rows(it, on=False)[1][0].get("filed"))


class TitlePage(unittest.TestCase):
    """PROB-3 and PROB-8 on a title's page"""

    def res(self, live):
        def h(d, ev, score):
            return {"event": ev, "date": at(d), "score": score, "release": "Made.Up.Harbor.1080p.x265-AAA"}
        return {"app": "radarr", "instance": "radarr", "history": [h(1, "imported", 0), h(9, "imported", 1800)],
                "files": [{"id": 1, "score": live}]}

    def test_the_live_score_decides(self):
        with mock.patch.object(S, "IMPORT_EVENTS", ("imported",)), \
                mock.patch.object(S, "title_replaced", lambda res, hist, i: (hist[1], None)):
            up = S.title_event_words(self.res(2200))
            self.assertIn("(score 1,800 → 2,200)", up)
            self.assertNotIn("lower", up)
            self.assertIn("Replaced by a lower-scoring copy", S.title_event_words(self.res(0)))     # a real drop

    def test_a_grab_loop_leads_and_nothing_to_do_is_gone(self):
        g = S.grab_loop_of({"grab_loops": [{"instance": "sonarr", "key": "9:41,42", "grabs": 12, "imported": 0}]},
                           "sonarr", "sonarr", 9, 42)
        self.assertEqual(g["grabs"], 12)
        self.assertIsNone(S.grab_loop_of({"grab_loops": [{"instance": "sonarr", "key": "9:41", "grabs": 12,
                                                          "imported": 0}]}, "sonarr", "sonarr", 9, 42))
        self.assertIsNone(S.grab_loop_of({"grab_loops": [{"instance": "sonarr", "key": "9:42", "grabs": 12,
                                                          "imported": 1}]}, "sonarr", "sonarr", 9, 42))
        with mock.patch.object(S, "title_state_tail", lambda *a: "Nothing to do."), \
                mock.patch.object(S, "title_event_words", lambda r: ""):
            h = S.title_verdict_html({"app": "sonarr", "instance": "sonarr"}, {"grab_loop": g},
                                     {"key": "ok", "words": "x", "needs": False})
        self.assertIn("none imported", h)
        self.assertNotIn("Nothing to do.", h)


class Words(unittest.TestCase):
    """PROB-12, 13"""

    def test_the_funnel_splits_scored_lower(self):
        h = text_fix113c_prob(S.upgrade_funnel_html(150, 150, 49, {"open": 13, "filed": 137}, split={"worse": 13, "gone": 51, "fine": 37}))
        self.assertNotIn("really worse", h)
        self.assertIn("101 scored lower: 13 still worse or looping, 51 with no file any more, 37 better now or no real drop",
                      h)

    def test_a_reencode_suspect_says_what_is_true_of_it(self):
        x = {"item": 5, "season": 6, "score": 0, "size": 200_000_000}
        h = text_fix113c_prob(S.reencode_now("sonarr", x, {"sonarr:5:6": [["drift", "w"]]}))
        self.assertIn("scores 0", h)
        self.assertIn("0.2 GB", h)
        self.assertIn("Held by the upgrade search (the whole season)", h)
        self.assertNotIn("Held", S.reencode_now("sonarr", x, {}))
        self.assertIn("not in this report", S.reencode_now("sonarr", {"item": 5}, {}))      # an older report
        with open(os.path.join(os.path.dirname(HERE), "service_parts", "09_changes.py"), encoding="utf-8") as fh:
            self.assertNotIn("keeps trying to upgrade it", fh.read())

    def test_the_report_carries_score_and_size(self):
        f = {"title": "Made Up Show", "item": 5, "season": 6, "group": "X", "codec": "x265", "size": 9,
             "name": "Made.Up.Show.S06E06.1080p.WEB.h264-X", "arr_score": 0}
        r = T.mismatch_report("sonarr", "sonarr", [], [f, dict(f, codec="x264")])
        self.assertEqual([(x["score"], x["size"]) for x in r["reencode"]], [(0, 9)])


# ---- 1.1.6: a row ends when it is fixed, and only then

class RowsEnd(Base):
    """1.1.6: raise the cause, do the advice, run only the checks the press queued: the row ends on To fix, the count,
    Status and the alert. A row that isn't fixed stays"""
    LIBS = {"radarr": {"app": "radarr", "mode": "tiered"}, "sonarr": {"app": "sonarr", "mode": "tiered"}}
    BACKS = ("/fix?tab=problems", "/fix/review?area=all&i=0", "/title?lib=radarr&id=5")

    def world(self, job, name, rep):
        """a service whose check `job` writes self.now_says, run once"""
        svc = self.service(jobs={job: {"at": "05:00"}, "verify": {"at": "03:30"}})
        svc.libs = lambda: self.LIBS
        self.now_says, real = rep, self.runner.run

        def run(n, args, log, should_abort=lambda: False):
            if n == job:
                wj(self.state, name, dict(self.now_says, at=self.clock().isoformat(timespec="seconds")))
            return real(n, args, log, should_abort)
        self.runner.run = run
        self.addCleanup(setattr, S, "PAGE_AUTH_FN", S.PAGE_AUTH_FN)
        S.PAGE_AUTH_FN = lambda: "password"
        svc.run_job(job)
        svc.page_changed()
        return svc

    def press(self, svc, act, back, after):
        def sent(args, timeout=None, stdin=None):
            self.now_says = after
            return subprocess.CompletedProcess(args, 0, json.dumps({"ok": True, "message": "done"}) + "\n", "")
        svc.act_runner = sent
        self.clock.advance(minutes=5)
        svc.act(dict({k: v for k, v in act.items() if k not in ("label", "pri")}, back=back, understood="1"))
        self.clock.advance(minutes=2)
        svc._recheck_tick(self.clock())
        ran = list(svc.queue)
        for j in ran:
            svc.queue.remove(j)
            svc.run_job(j, manual=True)
        svc.page_changed()
        return ran

    def ends(self, job, name, area, do, broken, fixed, backs=BACKS, **more):
        for back in backs:
            with self.subTest(area=area, back=back):
                svc = self.world(job, name, broken)
                row = next(i for i in self.items(svc, area) if S.fix_row_open(i))
                act = next(a for a in row["acts"] if a["do"] == do)
                n = svc.fix_counts().get(area, 0)
                self.assertEqual(n, 0 if S.fix_row_fact(row) else 1)
                ran = self.press(svc, dict(act, **more), back, fixed)
                self.assertIn(job, ran)
                self.assertEqual([i["id"] for i in self.items(svc, area) if S.fix_row_open(i)], [])
                self.assertEqual(svc.fix_counts().get(area, 0), 0)
                self.assertNotIn(S._e(row["what"]), S.render_fix(svc.fix_items(), area=area))
                self.assertNotIn(row["id"], str(svc.broken_now()))
                sent = len(self.sent)
                svc.fix_scan(job)
                self.assertEqual(self.sent[sent:], [])

    def lib(self, *rows, key="rows", app="radarr"):
        return {"instances": {app: {"app": app, key: list(rows)}}}

    def test_replace_file_ends_its_row_from_every_page(self):
        self.ends("import-check", "import-check.json", "import", "delete-file", self.lib(
            {"title": "Made Up", "year": 2020, "item_id": 5, "file_id": 50, "file": "Made.Up.2020.1080p.x265-AAA.mkv",
             "problems": ["no audio track"]}), self.lib())

    def test_unmonitored_and_at_quality(self):
        low = {"item": 5, "title": "Made Up", "year": 2001, "until": 5600, "score": 3700, "profile": "1080p", "files": 1,
               "quality": "Bluray-1080p", "cutoff_quality": "Bluray-1080p"}
        self.ends("audit", T.MONITOR_REVIEW_FILE, "unmonitored", "monitor", self.lib(low, key="low"), self.lib(key="low"))
        self.ends("audit", T.MONITOR_REVIEW_FILE, "at-quality", "unmonitor", self.lib(dict(low, score=5700), key="done"),
                  self.lib(key="done"))

    def test_add_to_ends_the_folders_row(self):
        self.ends("storage-audit", "storage-audit.json", "storage", "add-title", {"fs": {"untracked": [
            {"path": "/media/movies/Made Up (2020)/x.mkv", "gb": 2.0, "instances": ["radarr"], "why": "no-title"}]}},
            {"fs": {"untracked": []}}, key="tmdb:12", profile="4", monitored="yes")

    def test_every_row_of_the_demo_has_its_check_run_again(self):
        """each button of each row, pressed on the tab: when it re-checks anything, its own row's check is among them"""
        demo, n = big_demo(), 0
        self.addCleanup(demo.close)
        svc = demo.svc
        with mock.patch.object(type(svc), "_recheck_on", lambda self_, j: True):
            for i in svc.fix_items():
                own = S.RECHECK_FIX_JOBS.get(i["area"])
                for a in i.get("acts") or []:
                    if own in (None, "integrity-scan") or not S.recheck_ok_job(own) or not (a.get("item") or a.get("target")):
                        continue
                    ran = svc.recheck_after("act", a["do"], scope=a.get("instance"), item=a.get("item") or a.get("target"),
                                            back="/fix?tab=" + S.FIX_TAB_OF[i["area"]])
                    if ran:
                        n += 1
                        self.assertIn(own, ran, (i["id"], a["do"]))
        self.assertGreater(n, 20)

    def test_the_slow_scan_is_never_queued_by_a_press(self):
        svc = self.service(jobs={"integrity-scan": {"at": "05:00"}})
        row = {"id": "decode:radarr:x", "area": "decode", "acts": [{"do": "replace-corrupt", "instance": "radarr",
                                                                   "item": "5"}]}
        with mock.patch.object(type(svc), "fix_items", lambda self_: [row]):
            self.assertEqual(svc._recheck_row_jobs("replace-corrupt", "radarr", "5", ("audit",)), ())

    def test_add_to_checks_the_folder_list_again(self):
        svc = self.service(jobs={"storage-audit": {"at": "05:00"}})
        row = {"id": "storage:-:folder:x", "area": "storage", "acts": [{"do": "add-title", "instance": "radarr",
                                                                       "target": "ab" * 8}]}
        with mock.patch.object(type(svc), "fix_items", lambda self_: [row]):
            self.assertEqual(svc.recheck_after("act", "add-title", scope="radarr", item="ab" * 8), ("storage-audit",))
            self.assertEqual(svc.recheck_after("act", "add-title", scope="radarr", item="cd" * 8), ())

    # ---- G6-1
    def season(self, *eps):
        self.rows_ = [{"title": "Made Up Pup", "year": 1990, "season": s, "item_id": 8, "file_id": 100 * s + e,
                       "file": f"Made Up Pup - S{s:02d}E{e:02d}.mkv", "problems": ["no audio track"]} for s, e in eps]
        svc = self.world("import-check", "import-check.json", self.lib(*self.rows_, app="sonarr"))
        self.clock.advance(minutes=5)
        return svc

    def came(self, svc, *eps):
        svc.webhook_event("sonarr", {"eventType": "Download", "series": {"id": 8}, "episodes": [
            {"seasonNumber": s, "episodeNumber": e} for s, e in eps]})
        svc.page_changed()
        return sorted(i["what"] for i in self.items(svc, "import") if S.fix_row_live(i) and not i.get("members"))

    def test_an_import_clears_only_the_episode_it_replaced(self):
        svc = self.season((1, 1), (2, 1))
        self.assertEqual(self.came(svc), ["Made Up Pup · S01E01", "Made Up Pup · S02E01"])      # names no episode
        self.assertEqual(self.came(svc, (3, 4)), ["Made Up Pup · S01E01", "Made Up Pup · S02E01"])
        self.assertEqual(self.came(svc, (1, 1)), ["Made Up Pup · S02E01"])
        self.assertEqual(self.came(svc, (2, 1)), [])
        self.assertEqual(svc.fix_counts().get("import", 0), 0)

    def test_files_known_only_by_their_season(self):
        self.assertFalse(S.import_covers([(1, None), (1, None)], {(1, 3): 1}))
        # R3-1: two imports of the season may both be new episodes: only the check knows
        self.assertFalse(S.import_covers([(1, None), (1, None)], {(1, 3): 1, (1, 4): 1}))
        self.assertTrue(S.import_covers([(1, 3), (1, 4)], {(1, 3): 1, (1, 4): 1}))
        self.assertFalse(S.import_covers([(1, None)], {(2, 3): 1}))
        self.assertFalse(S.import_covers([(1, 3), (1, None)], {(1, 3): 1}))
        self.assertFalse(S.import_covers([(None, None)], {(1, 3): 1}))
        self.assertFalse(S.import_covers(None, {(1, 3): 1}))
        self.assertEqual(S.webhook_episodes("sonarr", {"episodes": [{"seasonNumber": "1", "episodeNumber": 2}, 7]}), [])

    # ---- R3-1
    def dubbed(self, *eps, **more):
        rows = [{"file_id": 100 * s + (e or k), "group": "AAA", "season": s, "episode": e}
                for k, (s, e) in enumerate(eps)]
        svc = self.world("sub-audit", S.REPORTS["subs"], {"instances": {"sonarr": {"app": "sonarr", "missing": [dict({
            "title": "Made Up Pup", "year": 1990, "id": 8, "dub": True, "original": "Korean", "audio": "eng",
            "files": len(rows), "seasons": sorted({s for s, _e in eps}), "file_rows": rows, "files_more": 0}, **more)]}}})
        self.clock.advance(minutes=5)
        return svc

    def dubbed_after(self, svc, *eps):
        svc.webhook_event("sonarr", {"eventType": "Download", "isUpgrade": False, "series": {"id": 8}, "episodes": [
            {"seasonNumber": s, "episodeNumber": e} for s, e in eps]})
        svc.page_changed()
        return svc.fix_counts().get("dubbed", 0)

    def test_a_new_episode_ends_no_row_about_another_file(self):
        for eps, more in ((((2, None),), {}), (((2, 1),), {}), (((2, None), (2, None)), {}),
                          (((2, 1),), {"files_more": 3})):
            with self.subTest(eps=eps, more=more):
                svc = self.dubbed(*eps, **more)
                self.assertEqual(self.dubbed_after(svc, (2, 9), (2, 10)), 1)
        svc = self.dubbed((2, 1), (2, 3))
        row = next(i for i in self.items(svc, "dubbed"))
        self.assertIn("Episodes: S02E01, S02E03", row["why"])
        self.assertEqual(self.dubbed_after(svc, (2, 1)), 1)
        self.assertEqual(self.dubbed_after(svc, (2, 3)), 0)

    def test_an_import_that_may_have_ended_a_row_has_its_check_run(self):
        svc = self.dubbed((2, None))
        svc.cfg = dict(svc.cfg, bazarr={"url": "http://127.0.0.1:1"})   # the Subtitle check's app is set up
        self.assertEqual(svc.fix_check_imports(), [])
        self.dubbed_after(svc, (2, 9))
        self.assertEqual(svc.fix_check_imports(), ["sub-audit"])
        self.assertIn("sub-audit", svc.recheck_due)
        self.assertEqual(svc.fix_check_imports(), [])                  # once for one import, whatever its check says
        self.clock.advance(minutes=2)
        svc._recheck_tick(self.clock())
        self.assertIn("sub-audit", svc.queue)
        svc.queue.remove("sub-audit")
        svc.run_job("sub-audit", manual=True)                          # it still finds the file: the row stays
        svc.page_changed()
        self.assertEqual((svc.fix_counts().get("dubbed", 0), svc.fix_check_imports()), (1, []))
        self.clock.advance(minutes=5)
        self.dubbed_after(svc, (2, 10))
        self.assertEqual(svc.fix_check_imports(), ["sub-audit"])       # the next import asks again, an hour later
        self.assertGreater(svc.recheck_due["sub-audit"], self.clock() + S.datetime.timedelta(minutes=45))
        # a row that knows its episodes asks nothing
        svc = self.dubbed((2, 1))
        svc.cfg = dict(svc.cfg, bazarr={"url": "http://127.0.0.1:1"})
        self.dubbed_after(svc, (2, 9))
        self.assertEqual(svc.fix_check_imports(), [])

    def test_the_check_reads_the_episode_from_the_files_name(self):
        ents, _more = T.sub_file_entries([
            {"id": 1, "seasonNumber": 2, "relativePath": "Season 02/Made Up Pup - S02E09 - x.mkv"},
            {"id": 2, "seasonNumber": 2, "relativePath": "Season 02/Made Up Pup - 021.mkv"},
            {"id": 3, "seasonNumber": 2, "relativePath": "Season 02/Made Up Pup - S01E09.mkv"},
            {"id": 4, "relativePath": "Made Up Film.mkv"}])
        self.assertEqual([e.get("episode") for e in ents], [9, None, None, None])

    # ---- G12-4
    def test_no_alert_for_a_row_solved_already(self):
        svc = self.season((1, 1))
        svc.fix_seen = {"ids": [], "at": "x", "first": {}, "base": {"import-check": S.RESULTS_REV, "-": S.RESULTS_REV}}
        self.came(svc, (1, 1))
        n = len(self.sent)
        self.assertEqual(svc.fix_scan("import-check"), [])
        self.assertEqual(self.sent[n:], [])
        # the next check still finds it: now it is new
        self.clock.advance(minutes=5)
        self.now_says = self.lib(*self.rows_, app="sonarr")
        with mock.patch.object(type(svc), "fix_scan", lambda *a, **k: []):
            svc.run_job("import-check", manual=True)
        svc.page_changed()
        self.assertEqual(len(svc.fix_scan("import-check")), 1)

    # ---- P2-7
    def test_nothing_to_do_is_never_counted(self):
        svc, h = self.service(jobs={}), "ab" * 20
        wj(self.state, T.MOVER_PAUSE_STATE, {"paused": {h: {"name": "x", "at": "2026-12-04T11:00:00"}}, "last": {}})
        wj(self.state, S.REPORTS["torrents"], {"at": "2026-12-04T11:00:00", "qbit_candidates": {
            "unreg_waiting": [{"hash": h, "name": "x"}]}})
        wj(self.state, S.REPORTS["subs"], {"at": "2026-12-04T11:00:00", "instances": {}, "bazarr": {
            "bz": {"providers": [{"name": "p", "status": "throttled"}]}}})
        rows = svc.fix_items()
        ids = {i["id"] for i in rows if i["fix"].startswith("Nothing to do") and i.get("info")}
        self.assertEqual(len(ids), 3, [(i["id"], i["fix"][:40]) for i in rows])
        demo = big_demo()
        self.addCleanup(demo.close)
        for i in rows + demo.svc.fix_items():
            if S.fix_row_live(i) and not i["fix"].startswith("Nothing to do if"):
                self.assertFalse(i["fix"].startswith("Nothing to do"), i["id"])

    # ---- S5-1
    def test_a_cut_list_says_so_and_counts_the_whole(self):
        svc = self.service(jobs={})
        wj(self.state, T.FILE_ONLY_FILE, {"at": "x", "instances": {"radarr": {"app": "radarr", "count": 456, "rows": [
            {"item": k, "file_id": k, "title": f"Made Up {k}", "year": 2001, "formats": [["MP4", -500]], "gap": 500,
             "penalty": -500} for k in range(1, 201)]}}})
        rows = svc.fix_items()
        only = [i for i in rows if i["area"] == "fileonly"]
        self.assertEqual(len(only), 50)
        self.assertEqual(S.head_n(only), "456 not counted")
        self.assertIn("456", S.fix_more_todo(only[:3], only, "/x"))
        for h in (S.render_fix(rows, area="fileonly"), S.render_fix(rows, tab="suggestions")):
            self.assertIn("showing the first 50 of 456", h)
            self.assertIn("456 not counted", h)
            self.assertNotIn("50 not counted", h)
        self.assertEqual(S.fix_answer_counts(rows, "fileonly")["head"], "456 not counted")
        self.assertNotIn("456", S.fix_answer_counts(rows, "fileonly", q="Made Up 7")["head"])
        self.assertEqual(svc.fix_area_tally(("fileonly",))["fileonly"], {"rows": 456, "notes": 456})


class OddFileNames(Base):
    """1.1.6 (C5-1): a file name that isn't UTF-8 stops no report and no page"""
    ODD = "/m/Made Up \udce9t\udce9/x.mkv"

    def test_a_check_that_prints_one_is_read_to_its_end(self):
        lines = []
        code = "import os,sys; os.write(1, b'  ORPHAN Caf\\xe9.mkv\\nSUMMARY: 1\\n')"
        log = types.SimpleNamespace(write=lambda s: None)
        with mock.patch.object(S, "launch_argv", lambda a: [sys.executable, "-c", code]):
            p = S.Proc([], log, lines.append)
            p.p.wait(20)
            p.t.join(20)
        self.assertEqual(lines, ["  ORPHAN Caf\\xe9.mkv", "SUMMARY: 1"])

    def test_arrtool_prints_one_whatever_the_locale(self):
        code = ("import sys, arrtool as T\n"
                "T.main = lambda: print('a \\udce9 b') or 0\nT.run_script()\n")
        r = subprocess.run([sys.executable, "-c", code], capture_output=True, cwd=ROOT, timeout=60,
                           env=dict(os.environ, PYTHONIOENCODING="utf-8:strict"))
        self.assertEqual((r.returncode, r.stdout), (0, b"a \\udce9 b\n"), r.stderr[-300:])

    def test_the_ids_and_links(self):
        self.assertEqual(len(T.quarantine_id(self.ODD)), 16)
        self.assertEqual(T.quarantine_id("/m/\u00e9"), hashlib.sha1("/m/\u00e9".encode()).hexdigest()[:16])
        S.page_url("/fix", q=self.ODD).encode()
        self.assertEqual(S._e(self.ODD), "/m/Made Up \u27e8E9\u27e9t\u27e8E9\u27e9/x.mkv")

    def test_the_pages_and_the_download(self):
        svc = self.service(jobs={})
        wj(self.state, "storage-audit.json", {"at": "2026-12-15T10:00:00", "fs": {"untracked": [
            {"path": self.ODD, "gb": 1.5, "instances": ["radarr"], "why": "no-title"}]}})
        rows = self.items(svc, "storage")
        self.assertTrue(rows)
        self.assertIn("\u27e8E9\u27e9", S.render_fix(rows, tab="storage"))
        got = {}
        h = S.Handler.__new__(S.Handler)
        h.service, h.path, h.command, h.headers = svc, "/x", "GET", {}
        h.send_response = lambda c: got.update(code=c)
        h.send_header = lambda k, v: None
        h.end_headers = lambda: None
        h.wfile = types.SimpleNamespace(write=lambda b: got.update(body=b))
        h._send(200, self.ODD, "text/csv; charset=utf-8")
        self.assertEqual(got, {"code": 200, "body": b"/m/Made Up \\udce9t\\udce9/x.mkv"})

    def test_each_page_and_file_of_the_running_service(self):
        demo = big_demo()
        self.addCleanup(demo.close)
        name, d = os.path.join(demo.svc.state_dir, "storage-audit.json"), {}
        with open(name) as fh:
            d = json.load(fh)
        d["fs"]["untracked"].insert(0, {"path": self.ODD, "gb": 9.5, "instances": ["radarr"], "why": "no-title"})
        wj(demo.svc.state_dir, "storage-audit.json", d)
        demo.svc.page_changed()
        for path in ("/", "/fix?tab=storage", "/fix?area=storage", "/fix?area=storage&q=Made", "/find?q=Made+Up",
                     "/fix/export?format=csv", "/fix/export?format=json", "/fix/review?area=storage", "/storage"):
            code, body = get(demo.port, path)
            self.assertEqual(code, 200, path)
        self.assertIn("Made Up", get(demo.port, "/fix?area=storage&q=Made")[1])


class AnswersOnTheRow(Base):
    """1.3.0 (X2-2, X2-3, X2-5, F2-6, F2-7, F2-8): a row's own answers beside each other, where to play the file, what looks
    broken counted apart, and a review in the page's order"""
    def imports(self, svc, *problems):
        wj(self.state, "import-check.json", {"at": "x", "instances": {"radarr": {"app": "radarr", "rows": [
            lrow(500 + k, 50 + k, f"Made Up {k}", p) for k, p in enumerate(problems)]}}})
        return self.items(svc, "import")

    def test_looks_fine_is_on_the_row_that_asks(self):
        svc = self.service(jobs={})
        with mock.patch.object(svc, "ms_search_bases", return_value=[("Plex", "http://plex.example:32400")]):
            rows = self.imports(svc, "runs 20 min, expected about 45 (cut short, or a sample)")
        self.assertEqual(len(rows), 1, rows)
        r = rows[0]
        self.assertTrue(r["judge"])
        self.assertIn("press Looks fine", r["fix"])
        S.PAGE_AUTH_FN = lambda: True
        self.addCleanup(lambda: setattr(S, "PAGE_AUTH_FN", lambda: None))
        h = S.render_fix([r], area="import")
        self.assertIn(">Looks fine</button>", h)
        self.assertLess(h.index(">Looks fine</button>"), h.index("Replace file…</button>"))
        self.assertNotIn("rmr", h[h.index(">Looks fine</button>"):h.index("Replace file…</button>")])      # side by side, not under More
        self.assertIn("href='http://plex.example:32400/web/index.html#!/search?query=Made%20Up%200'", h)
        self.assertIn("Find it in Plex ↗", h)
        form = next(f for f in re.findall(r"<form\b.*?</form>", h, re.S) if "Looks fine" in f)
        self.assertIn("action='/fix/ignore'", form)
        self.assertIn("value='forever'", form)
        card = S.render_fix_review([r], "import", 0)
        self.assertIn(">Looks fine</button>", card)
        self.assertIn("Find it in Plex", card)
        self.assertNotIn("Hide for good</button>", card)                 # Looks fine is that answer
        svc.ignore_fix(r["id"], "forever")
        self.assertNotIn(">Looks fine</button>", S.render_fix(self.items(svc, "import"), area="import", show_ignored=True))

    def test_a_file_that_is_empty_is_never_called_fine(self):
        rows = self.imports(self.service(jobs={}), "only 1 MB: the file is empty or a stub")
        for r in rows:
            if r["igroup"] == "Empty or far too small":
                self.assertFalse(r.get("judge"))
        self.assertEqual(S.looks_fine_form({"id": "import:x", "what": "x"}, {}), "")

    def test_the_count_says_what_may_be_fine(self):
        one = [{"igroup": "Unreadable"}, {"igroup": "Low bitrate"}, {"igroup": "Low bitrate"}]
        t = text(S.fix_kinds_line("import", one, 0, 1, None))
        self.assertIn("1 looks broken, 2 may be fine: play one to know. 2 kinds here, worst first", t)
        self.assertNotIn("may be fine", S.fix_kinds_line("import", [{"igroup": "Unreadable"}, {"igroup": "Damaged"}], 0, 1, None))

    def test_a_worse_copy_shows_its_two_answers(self):
        S.PAGE_AUTH_FN = lambda: True
        self.addCleanup(lambda: setattr(S, "PAGE_AUTH_FN", lambda: None))
        act = lambda do, label: {"do": do, "instance": "radarr", "item": "5", "title": "Made Up", "label": label}  # noqa: E731
        row = {"id": "loops:radarr:5", "area": "loops", "what": "Made Up", "acts": [
            act("search", "Search now"), act("releases", "Interactive Search")],
            "overlay": {"instance": "radarr", "item": 5, "title": "Made Up", "year": 2001}}
        main, more = S.fix_actions(row, {"radarr": ["Keep", "Efficient"]}, None, "/fix", flat="bar")
        beside, more = more.split("<details class=rvother>")
        main += beside
        self.assertIn("Search now", main)
        self.assertIn("Stage: Keep this copy", main)
        self.assertNotIn("Efficient", main)
        self.assertNotIn("Interactive Search", main)
        self.assertIn("Efficient", more)
        self.assertIn("Interactive Search", more)

    def test_a_review_goes_in_the_pages_order(self):
        def it(area, k):
            return {"id": f"{area}:{k}", "area": area, "what": f"Made Up {k}", "library": "radarr", "detail": "", "fix": "",
                    "ignored": False, "new": False}
        tab = "problems"
        areas = [a for a in S.FIX_TABS[tab][1] if a not in S.FIX_BROKEN_AREAS][:6]
        items = [it(a, k) for n, a in enumerate(areas) for k in range(n + 1)]
        counts = S.collections.Counter(i["area"] for i in items)
        want = sorted(areas, key=lambda a: S.fix_area_rank(tab, a, counts, set()))
        key = next(k for k, v in S.FIX_REVIEW_TABS.items() if v == tab)
        with mock.patch.object(S, "old_fix_areas", return_value=set()):
            got = list(dict.fromkeys(i["area"] for i in S.fix_review_rows(items, key)))
        self.assertEqual(got, want)

    def test_too_many_to_review_starts_with_one_list(self):
        def it(area, k):
            return {"id": f"{area}:{k}", "area": area, "what": f"Made Up {k}", "library": "radarr", "detail": "", "fix": "",
                    "ignored": False, "new": False}
        items = [it("import", k) for k in range(S.FIX_REVIEW_ALL_MAX + 5)]
        self.assertIn("href='/fix/review?area=import'>Review the first list one by one", S.render_fix(items, tab="problems"))


class BulkHideAndBack(Base):
    """1.3.0 (F2-5): Hide selected has an Undo, the Hidden view shows several rows again, and a filtered list is kept"""
    def three(self):
        svc = self.service(jobs={})
        wj(self.state, "import-check.json", {"at": "x", "instances": {"radarr": {"app": "radarr", "rows": [
            lrow(500 + k, 50 + k, f"Made Up {k}", "runs 20 min, expected about 45 (cut short, or a sample)")
            for k in range(3)]}}})
        return svc, [i["id"] for i in self.items(svc, "import")]

    def test_the_undo_puts_back_what_was(self):
        svc, ids = self.three()
        svc.ignore_fix(ids[0], "forever")                     # hidden before the press: it stays hidden after the Undo
        svc.ignore_fix_bulk(ids, "30")
        tok = svc.bulk_undo_last
        self.assertRegex(tok, S.BULK_UNDO_RX)
        svc.ignore_fix(ids[1], "forever")                     # hidden again since, its own way: kept
        self.assertEqual(svc.undo_fix_bulk(tok), 3)
        self.assertEqual({k: v for k, v in svc.ignored.items() if k in ids}, {ids[0]: "forever", ids[1]: "forever"})
        with self.assertRaises(ValueError):
            svc.undo_fix_bulk(tok)                            # once

    def test_the_undo_after_a_rebuilt_library_shows_the_row(self):
        """its old Hide was for the title that had the number before: the row was shown, so Undo shows it again"""
        svc, ids = self.three()
        svc.ignore_fix(ids[0], "forever")
        svc.rebuilt_hides = {"radarr": {"ids": [ids[0]]}}
        svc.ignore_fix_bulk(ids, "forever")
        self.assertTrue(all(i["ignored"] for i in self.items(svc, "import")))
        svc.undo_fix_bulk(svc.bulk_undo_last)
        self.assertEqual([i["ignored"] for i in self.items(svc, "import")], [False] * 3)

    def test_show_the_ticked_again(self):
        svc, ids = self.three()
        svc.ignore_fix_bulk(ids, "forever")
        rows = svc.fix_items()
        h = S.render_fix(rows, area="import", show_ignored=True)
        self.assertIn("(3 hidden)", h)
        self.assertIn("<button name=days value=show", h)
        self.assertNotIn("value=forever title=", h)
        self.assertEqual(len(re.findall(r"name=id value='import:[^']*' class=bsel", h)), 3)
        self.assertEqual(svc.show_fix_bulk(ids[:2]), 2)
        self.assertEqual([i["ignored"] for i in self.items(svc, "import")].count(True), 1)
        self.assertIn("(2 to do", S.render_fix(svc.fix_items(), area="import", show_ignored=True).replace("(2, 1 hidden)", "(2 to do"))
        for bad in ([], ["problem:x"], ["x" * 401], [f"import:{k}" for k in range(S.BULK_HIDE_MAX + 1)]):
            with self.assertRaises(ValueError):
                svc.show_fix_bulk(bad)

    def test_the_way_back_of_a_filtered_list(self):
        ok = "/fix?lib=radarr&q=made%20up&area=import"
        self.assertEqual(S.fix_list_back(ok), ok)
        self.assertEqual(S.fix_list_back("/fix?tab=problems"), "/fix?tab=problems")
        self.assertEqual(S.fix_bulk_at("/fix?lib=radarr&tab=problems", ["import:x"]), "/fix?lib=radarr&tab=problems&at=import")
        self.assertEqual(S.fix_bulk_at(ok, ["import:x"]), ok)
        for bad in ("//evil.example/fix?area=import", "https://evil.example/", "/fix?lib=a&area=nosuch", "/fix?q=<x>&tab=problems",
                    "/fix?q=" + "a" * 1201 + "&tab=problems", "/fix?lib=radarr&tab=problems\n", "/settings", None):
            self.assertEqual(S.fix_list_back(bad), "", bad)


if __name__ == "__main__":
    unittest.main()
