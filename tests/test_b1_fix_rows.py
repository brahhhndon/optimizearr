"""1.0.8 package B1: the structure of To fix rows. Stable row ids built from report facts, with a one-time carry-over
of hidden rows when an id changes form (N8); group rows with a fold of their members (the "just not first" tip, the
legacy-labeled ones with one Let the upgrade search replace these N…, a season's episodes, one change in several
libraries); "Select all N in this group" and bulk Hide for good (item 13, N9); Looping titles' help said once with a
chain line per row (A1); Filed as fine grouped by reason (A5) and opened by its link (CSS :target); Upgrades' legacy
label chip and filter (A22); Trends' thousands separator and Profiles' Allowed fold (B14).
Offline; made-up titles. Run: python3 -m unittest discover -s tests -v"""
import hashlib, os, re, sys, unittest
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.dirname(HERE))
import _testenv  # noqa: E402,F401  each test starts clean (tests/_testenv.py)
import arrtool as T  # noqa: E402
import service as S  # noqa: E402
import test_container as C  # noqa: E402
from test_fixhub import wj  # noqa: E402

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
        self.assertIn("Hide selected for good</button>", h)
        svc = self.service(jobs={})
        wj(self.state, "import-check.json", {"instances": {"radarr": {"rows": [lrow(501, 50, "Made Up One", HIN)]}}})
        svc.ignore_fix_bulk(["language:radarr:t:50:first"], "forever")
        items = svc.fix_items()
        self.assertIn("Hidden (1)", S.render_fix(items, area="language"))
        h = S.render_fix(items, area="language", show_ignored=True)
        self.assertIn("hidden for good", h)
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


if __name__ == "__main__":
    unittest.main()
