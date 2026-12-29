"""1.0.8: "Arr settings changed" in plain words (what, why, who, how, the exact text in a fold, Open in <app>), the
tool's own writes filed as fine instead of reported as changed, and safety-relevant changes as Problems rows; the row
id as before, so a hidden row stays hidden. Offline: made-up libraries and indexers. Run:
python3 -m unittest discover -s tests -v"""
import argparse, contextlib, datetime, hashlib, io, json, os, shutil, sys, tempfile, time, unittest
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.dirname(HERE))
import _testenv  # noqa: E402,F401  each test starts clean (tests/_testenv.py)
import arrtool as T  # noqa: E402
import service as S  # noqa: E402
import test_container as C  # noqa: E402
import test_integration as I  # noqa: E402
from test_integrity_and_remove_reports import FakeArr  # noqa: E402

ALL_OFF = [["enableAutomaticSearch", True, False], ["enableInteractiveSearch", True, False],
           ["enableRss", True, False]]


def chg(section, what="changed", name="X", fields=None, **kw):
    return dict({"at": 100, "section": section, "what": what, "name": name, "fields": fields or []}, **kw)


class Words(unittest.TestCase):
    def test_field_and_value_words(self):
        self.assertEqual(S.settings_field_words("enableRss"), "RSS")
        self.assertEqual(S.settings_field_words("enableAutomaticSearch"), "Automatic Search")
        self.assertEqual(S.settings_field_words("fields.baseUrl"), "URL")
        self.assertEqual(S.settings_field_words("seedCriteria.seedRatio"), "Seed Ratio")
        self.assertEqual(S.settings_field_words("removeFailedDownloads"), "Remove Failed")
        self.assertEqual(S.settings_field_words("fields.someNewThing"), "Some new thing")   # never blank
        self.assertEqual(S.settings_field_words(""), "?")
        self.assertEqual((S.settings_value_words(True), S.settings_value_words(False)), ("on", "off"))
        self.assertEqual(S.settings_value_words("disabledForLocalAddresses"), "Disabled for Local Addresses")
        self.assertEqual(S.settings_value_words([1, 2]), "1, 2")
        self.assertEqual(S.settings_value_words(""), "(empty)")

    def test_prowlarr_indexer_switched_off_for_all_searching(self):
        pw = S.settings_change_plain(chg("Indexer", name="Tracker (Prowlarr)", fields=ALL_OFF), "radarr")
        self.assertEqual(pw.what, "Indexer Tracker (Prowlarr): switched off for all searching")
        self.assertEqual(pw.detail, "RSS, Automatic Search and Interactive Search all on → off")
        self.assertIn("no longer searches this indexer at all", pw.why)
        self.assertIn("Radarr", pw.why)
        self.assertIn("Probably Prowlarr", pw.who)
        self.assertIn("after it fails again and again", pw.who)          # it may be automatic
        self.assertIn("in Prowlarr, not in Radarr/Sonarr", pw.fix)
        self.assertTrue(pw.prowlarr)
        self.assertIsNone(pw.safety)
        # the exact text is the one the row id always hashed
        self.assertEqual(pw.exact, T._settings_change_words(chg("Indexer", name="Tracker (Prowlarr)", fields=ALL_OFF)))
        self.assertIn("enableRss: True → False", pw.exact)

    def test_each_kind_says_what_why_who_and_how(self):
        cases = [
            (chg("Indexer", name="Own", fields=[["priority", 25, 10]]), "Indexer Own: Priority changed",
             "Priority 25 → 10", "Settings → Indexers"),
            (chg("Download client", name="qB", fields=[["enable", True, False]]), "Download client qB: switched off",
             "Enabled on → off", "Settings → Download Clients"),
            (chg("Import list", name="List", fields=[["enableAuto", True, False], ["monitor", "all", "none"]]),
             "Import list List: 2 settings changed", "Automatic Add on → off; Monitor all → None",
             "Settings → Import Lists"),
            (chg("Connection", what="added", name="Plex"), "Connection added: Plex", "", "Settings → Connect"),
            (chg("General", name="host settings", fields=[["logLevel", "info", "debug"]]),
             "Host settings: Log Level changed", "Log Level info → debug", "Settings → General"),
            (chg("version", what="updated", name="5.1 → 5.2"), "Radarr updated: 5.1 → 5.2", "", "Config check"),
        ]
        for c, what, detail, fix in cases:
            pw = S.settings_change_plain(c, "radarr")
            self.assertEqual(pw.what, what)
            self.assertEqual(pw.detail, detail)
            self.assertIn(fix, pw.fix)
            self.assertTrue(pw.why and pw.who, c)
            self.assertIsNone(pw.safety, c)

    def test_generic_fallback_is_never_blank(self):
        for c in ({}, chg("Something new", what="moved", name=""), chg("Indexer", what="changed", fields=[]),
                  {"section": None, "what": None, "name": None, "fields": "junk"}):
            pw = S.settings_change_plain(c, None)
            self.assertTrue(pw.what and pw.why and pw.who and pw.fix and pw.exact, (c, pw))

    def test_secret_values_say_so(self):
        pw = S.settings_change_plain(chg("Download client", fields=[["fields.password", "(set)", "(empty)"]]))
        self.assertIn("Password (set) → (empty)", pw.detail)
        self.assertIn("never kept", pw.why)


class Safety(unittest.TestCase):
    def test_which_changes_touch_a_safety_rule(self):
        rf = [["removeFailedDownloads", False, True]]
        self.assertEqual(S.settings_safety(chg("Download client", fields=rf, protocol="usenet")), "usenet")
        self.assertEqual(S.settings_safety(chg("Download client", fields=rf, implementation="Sabnzbd")), "usenet")
        self.assertIsNone(S.settings_safety(chg("Download client", fields=rf, protocol="torrent")))
        self.assertIsNone(S.settings_safety(chg("Download client", fields=[["enable", True, False]],
                                                protocol="usenet")))
        self.assertEqual(S.settings_safety(chg("Root folder", what="removed", name="/data/movies")), "root")
        self.assertEqual(S.settings_safety(chg("Remote path mapping", fields=[["localPath", "/a/", "/b/"]])), "path")
        self.assertEqual(S.settings_safety(chg("General", fields=[["authenticationMethod", "forms", "none"]])), "auth")
        self.assertEqual(S.settings_safety(chg("General", fields=[["authenticationRequired", "enabled",
                                                                   "disabledForLocalAddresses"]])), "auth")
        self.assertIsNone(S.settings_safety(chg("General", fields=[["logLevel", "info", "debug"]])))

    def test_safety_words(self):
        pw = S.settings_change_plain(chg("Download client", name="SAB", fields=[["removeFailedDownloads", False, True]],
                                         protocol="usenet"), "sonarr")
        self.assertIn("a blocklisted download counts as failed", pw.why)
        self.assertIn("never blocklists or deletes a Usenet download", pw.why)
        pw = S.settings_change_plain(chg("Download client", name="SAB", fields=[["removeCompletedDownloads", True,
                                                                                  False]], protocol="usenet"))
        self.assertIn("With Remove Completed off", pw.why)
        self.assertEqual(pw.what, "Usenet client SAB: Remove Completed turned off")
        self.assertIn("Quarantine", S.settings_change_plain(chg("Root folder", what="added", name="/m")).why)
        self.assertIn("cross-seed guards",
                      S.settings_change_plain(chg("Remote path mapping", what="removed", name="qb")).why)
        pw = S.settings_change_plain(chg("General", name="host settings",
                                         fields=[["authenticationMethod", "forms", "none"]]))
        self.assertIn("who can open Radarr without a password", pw.why)
        self.assertIn("Authentication Forms (login page) → None", pw.detail)
        self.assertIn("Settings → General → Security", pw.fix)


def write_report(svc, recent, app="radarr"):
    I.wjson(os.path.join(svc.state_dir, T.ARR_SETTINGS_REPORT),
            {"at": "2026-12-15T04:50:00", "recent_days": 7, "instances": {"radarr": {"app": app, "recent": recent,
                                                                                    "changes": recent}}})


def old_id(lib, c):
    words = T._settings_change_words(dict(c, section=str(c.get("section") or "?"), what=str(c.get("what") or "?"),
                                          name=str(c.get("name") or "?")))
    return f"settings:{lib}:" + hashlib.sha1(f"{c.get('at')}|{words}".encode()).hexdigest()[:16]


def new_id(lib, c):
    """1.0.8 N8: the row id hashes the change's facts, never its words"""
    return f"settings:{lib}:" + hashlib.sha1(json.dumps([c.get("at"), c.get("id")] + S.settings_change_facts(c),
                                                        sort_keys=True, default=str).encode()).hexdigest()[:16]


class ToFix(C.ServiceBase):
    RECENT = [chg("Indexer", name="Tracker (Prowlarr)", fields=ALL_OFF),
              chg("Download client", name="SAB", fields=[["removeFailedDownloads", False, True]], protocol="usenet",
                  implementation="Sabnzbd"),
              chg("Indexer", name="Other (Prowlarr)", fields=[["priority", 25, 50]],
                  ours={"all": True, "fields": ["priority"], "at": "2026-12-14T09:12:00", "do": "indexer-priority",
                        "via": "keep-fixed"})]

    def items(self, svc):
        return {i["id"]: i for i in svc.fix_items() if i["area"] in ("settings", "safety")}

    def test_rows_areas_ids_and_counts(self):
        svc = self.service({"drift": {"enabled": False}})
        write_report(svc, self.RECENT)
        it = self.items(svc)
        ids = [new_id("radarr", c) for c in self.RECENT]
        self.assertEqual(sorted(it), sorted(ids))                    # one id form in every area, from facts (N8)
        a, b, c = (it[i] for i in ids)
        self.assertEqual([x["was"] for x in (a, b, c)], [[old_id("radarr", x)] for x in self.RECENT])
        self.assertEqual(a["area"], "settings")
        self.assertEqual(a["what"], "Indexer Tracker (Prowlarr): switched off for all searching")
        self.assertEqual(a["exact"], T._settings_change_words(self.RECENT[0]))
        self.assertTrue(any(w.startswith("Who likely did it: Probably Prowlarr") for w in a["why"]))
        self.assertEqual(a["arr_path"], "/settings/indexers")
        self.assertEqual(b["area"], "safety")                         # a Problems row of its own
        self.assertEqual(S.FIX_TAB_OF["safety"], "problems")
        self.assertIn("safety", S.FIX_SOURCES["arr-settings"])
        self.assertEqual(c["area"], "settings")                      # the tool's own: filed as fine
        self.assertEqual(c["filed"], "Made by Optimizearr at 2026-12-14 09:12 (Keep it fixed). Nothing to do.")
        self.assertTrue(c["info"])
        counts = svc.fix_counts()
        self.assertEqual((counts.get("safety"), counts.get("settings")), (1, 1))    # the filed row isn't counted
        self.assertEqual(S.tab_counts(counts)["problems"], svc.fix_problem_count(counts))
        self.assertGreaterEqual(svc.fix_problem_count(counts), 1)
        self.assertIn("1 change touches a safety rule", svc.settings_safety_words())

    def test_a_hidden_row_stays_hidden(self):
        svc = self.service({"drift": {"enabled": False}})
        write_report(svc, self.RECENT)
        sid = old_id("radarr", self.RECENT[1])
        svc.ignore_fix(sid, "forever")                               # hidden before 1.0.8 (as a Suggestion)
        nid = new_id("radarr", self.RECENT[1])
        self.assertTrue(self.items(svc)[nid]["ignored"])             # N8: the Hide moved to the new id, once
        self.assertEqual(svc.ignored.get(nid), "forever")
        self.assertNotIn(sid, svc.ignored)
        self.assertNotIn("safety", svc.fix_counts())
        self.assertTrue(self.items(svc)[nid]["ignored"])             # and stays

    def test_partly_ours_and_open_in_prowlarr(self):
        svc = self.service({"drift": {"enabled": False}})
        I.wjson(os.path.join(svc.state_dir, "fleet.json"), {"prowlarr": {"ui": "http://prowlarr.invalid:9696"}})
        c = chg("Indexer", name="Tracker (Prowlarr)", fields=[["priority", 25, 50], ["enableRss", True, False]],
                ours={"all": False, "fields": ["priority"], "at": "2026-12-14T09:12:00", "do": "indexer-priority"})
        write_report(svc, [c])
        row = self.items(svc)[new_id("radarr", c)]
        self.assertNotIn("filed", row)
        self.assertIn("Priority set by Optimizearr at 2026-12-14 09:12; the rest wasn't.", row["why"])
        self.assertEqual(row["ext"], [("Open in Prowlarr", "http://prowlarr.invalid:9696/")])

    def test_page_shows_plain_words_and_the_exact_fold(self):
        svc = self.service({"drift": {"enabled": False}})
        c = chg("Indexer", name="<b>X</b> (Prowlarr)", fields=ALL_OFF)
        write_report(svc, [c, self.RECENT[1], self.RECENT[2]])
        h = S.render_fix(svc.fix_items(), tab="suggestions")
        self.assertIn("switched off for all searching", h)
        self.assertIn("<details class=errd><summary>The exact change</summary><code>Indexer changed: "
                      "&lt;b&gt;X&lt;/b&gt; (Prowlarr) (enableAutomaticSearch: True → False", h)
        self.assertNotIn("<b>X</b>", h)
        self.assertIn("Filed as fine (1)", h)
        self.assertIn("Made by Optimizearr at 2026-12-14 09:12", h)
        p = S.render_fix(svc.fix_items(), tab="problems")
        self.assertIn("Radarr/Sonarr settings that touch the safety rules", p)
        self.assertIn("a blocklisted download counts as failed", p)


class Apps(unittest.TestCase):
    def test_settings_changed_in_plain_words(self):
        ours = {"all": True, "fields": ["priority"], "at": "2026-12-14T09:12:00", "do": "indexer-priority"}
        rep = {"at": "2026-12-15T04:50:00", "recent_days": 7, "instances": {"r": {"app": "sonarr", "recent": [
            chg("Indexer", name="T (Prowlarr)", fields=ALL_OFF),
            chg("Indexer", name="O (Prowlarr)", fields=[["priority", 25, 50]], ours=ours),
            chg("Root folder", what="removed", name="/tv")]}}}
        h = S.render_settings_changes(rep)
        self.assertIn("Indexer T (Prowlarr): switched off for all searching", h)
        self.assertIn(">made by Optimizearr</span>", h)
        self.assertIn("Made by Optimizearr at 2026-12-14 09:12 (a fix button on Apps or Indexers)", h)
        self.assertIn("<a class='pill p-warn' href='/fix?area=safety'", h)
        self.assertEqual(h.count("The exact change"), 3)


def journal(state_dir, rows):
    """rows -> the day files of the actions journal, each row in the file of its own date (so a test that runs across
    local midnight, or with an old row, still finds each row where the tool looks for it)"""
    d = os.path.join(state_dir, "journals")
    os.makedirs(d, exist_ok=True)
    for at, fx in rows:
        day = str(at)[:10].replace("-", "")
        with open(os.path.join(d, f"actions-{day}.jsonl"), "a") as fh:
            fh.write(json.dumps({"at": at, "instance": "prowlarr", "method": "PUT", "path": "/indexer/7",
                                 "phase": "ok", "fix": fx}) + "\n")


class PrioArr(FakeArr):
    def __init__(self, prio=25, rss=True, **kw):
        super().__init__(**kw)
        self.prio, self.rss = prio, rss

    def get(self, path):
        if path == "/indexer":
            return [{"id": 3, "name": "Tracker (Prowlarr)", "enableRss": self.rss, "priority": self.prio,
                     "implementation": "Torznab", "protocol": "torrent", "fields": []}]
        return super().get(path)


class OwnWrites(unittest.TestCase):
    def setUp(self):
        self.tmp = os.path.realpath(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.m = T.Model(config_path=I.CONFIG, need_overlay=False)
        self.m.state_dir = os.path.join(self.tmp, "state")
        os.makedirs(self.m.state_dir)
        self.m.c["instances"] = {"r": {"app": "radarr", "mode": "protect"}}

    def run_(self, arr):
        out = io.StringIO()
        with mock.patch.object(T, "connect", return_value={"r": (arr, "radarr", "5.1")}), \
                contextlib.redirect_stdout(out):
            rc = T.cmd_arr_settings(self.m, argparse.Namespace(only=None))
        return rc, out.getvalue(), T.read_json_quiet(os.path.join(self.m.state_dir, T.ARR_SETTINGS_REPORT))

    def test_diff_carries_id_protocol_and_kind_but_not_in_the_words(self):
        a = T.arr_settings_snapshot(PrioArr(), "5.1")
        b = T.arr_settings_snapshot(PrioArr(prio=50), "5.1")
        c = T.arr_settings_diff(a, b)[0]
        self.assertEqual((c["id"], c["protocol"], c["implementation"]), ("3", "torrent", "Torznab"))
        self.assertEqual(T._settings_change_words(c), "Indexer changed: Tracker (Prowlarr) (priority: 25 → 50)")

    def test_a_prowlarr_priority_set_from_the_page_is_filed_as_ours(self):
        self.assertEqual(self.run_(PrioArr())[0], 0)                      # first snapshot
        now = datetime.datetime.now().isoformat()          # one clock reading; the journal files it by its own date
        journal(self.m.state_dir, [(now, {"do": "indexer-priority", "via": "keep-fixed", "instance": "", "target": 7,
                                          "name": "Tracker", "field": "priority", "before": 25, "after": 50})])
        rc, out, rep = self.run_(PrioArr(prio=50))
        self.assertEqual(rc, 0, out)                                         # nothing changed by someone else
        self.assertIn("OURS", out)
        self.assertIn("0 change(s) since the last run (1 more made by Optimizearr itself, filed as fine)", out)
        c = rep["instances"]["r"]["changes"][0]
        self.assertEqual((c["ours"]["all"], c["ours"]["via"], c["ours"]["fields"]), (True, "keep-fixed", ["priority"]))

    def test_another_value_or_another_field_is_not_ours(self):
        self.run_(PrioArr())
        now = datetime.datetime.now().isoformat()
        journal(self.m.state_dir, [(now, {"do": "indexer-priority", "instance": "", "target": 7, "name": "Tracker",
                                          "field": "priority", "before": 25, "after": 50})])
        rc, out, rep = self.run_(PrioArr(prio=30))                           # someone set 30, not the page's 50
        self.assertEqual(rc, 1)
        self.assertNotIn("ours", rep["instances"]["r"]["changes"][0])
        rc, out, rep = self.run_(PrioArr(prio=50, rss=False))                # 50 is ours, RSS off isn't
        self.assertEqual(rc, 1)
        ours = rep["instances"]["r"]["changes"][0]["ours"]
        self.assertEqual((ours["all"], ours["fields"]), (False, ["priority"]))

    def test_matching_rules(self):
        w = lambda **k: dict({"ts": 1.0, "at": "2026-12-14T09:12:00", "via": "", "instance": "", "target": "7",  # noqa
                              "name": "Tracker", "field": "", "after": None}, **k)
        disable = [w(do="indexer-disable", after=False)]
        self.assertTrue(T.settings_change_own(chg("Indexer", name="Tracker (Prowlarr)", fields=ALL_OFF), "r",
                                              disable)["all"])
        self.assertTrue(T.settings_change_own(chg("Indexer", what="removed", name="Tracker (Prowlarr)"), "r",
                                              disable)["all"])
        self.assertIsNone(T.settings_change_own(chg("Indexer", what="added", name="Tracker (Prowlarr)"), "r", disable))
        self.assertIsNone(T.settings_change_own(chg("Indexer", name="Tracker", fields=ALL_OFF), "r", disable))
        rb = [w(do="indexer-reject-blocklisted", instance="r", target="3", name="Own",
                after=True)]
        f = [["fields." + T.REJECT_BLOCKLISTED_FIELD, False, True]]
        self.assertTrue(T.settings_change_own(chg("Indexer", name="Own", fields=f, id="3"), "r", rb)["all"])
        self.assertIsNone(T.settings_change_own(chg("Indexer", name="Own", fields=f, id="3"), "other", rb))
        self.assertIsNone(T.settings_change_own(chg("Download client", name="Own", fields=f), "r", rb))
        pa = [w(do="prowlarr-app-reject", instance="r", target="1", name="Radarr", after=True)]        # 1.1.10
        self.assertTrue(T.settings_change_own(chg("Indexer", name="Any (Prowlarr)", fields=f), "r", pa)["all"])
        for name, inst, fields in (("Own", "r", f), ("Any (Prowlarr)", "other", f), ("Any (Prowlarr)", "r", ALL_OFF),
                                   ("Any (Prowlarr)", "r", [[f[0][0], True, False]])):
            self.assertIsNone(T.settings_change_own(chg("Indexer", name=name, fields=fields), inst, pa), (name, inst))
        self.assertIn("prowlarr-app-reject", T.SETTINGS_OWN_DOS)

    def test_journal_window_and_rows_read(self):
        NOW = datetime.datetime.now().isoformat()           # read once: every row below uses this one reading
        journal(self.m.state_dir, [
            ("2020-01-01T00:00:00", {"do": "indexer-priority", "instance": "", "name": "Old", "after": 50}),
            (NOW, {"do": "mm-propers", "instance": "r", "after": "doNotPrefer"}),
            (NOW, {"do": "indexer-priority", "instance": "", "name": "New", "after": 50})])
        got = T.settings_own_writes(os.path.join(self.m.state_dir, "journals"), time.time() - 3600, time.time() + 60)
        self.assertEqual([g["name"] for g in got], ["New"])
        self.assertEqual(T.settings_own_writes(os.path.join(self.tmp, "nope"), 0, time.time()), [])

class OnePush(C.ServiceBase):
    """F18-5: one changed setting is one push, the one that names it"""
    def setUp(self):
        super().setUp()
        self.svc = self.service(jobs={"arr-settings": {"at": "04:50"}})
        self.got = []
        self.svc.notifier = lambda t, m, level=None, key=None: self.got.append((key, m))

    def night(self, *names, section="Indexer"):
        rows = [chg(section, name=n, fields=[["priority", 25, 50]], at=S.iso(self.clock())) for n in names]
        write_report(self.svc, rows)
        self.svc.runner.rcs["arr-settings"] = 1 if rows else 0
        self.svc.runner.lines = {"arr-settings": [f"ARR SETTINGS: {len(rows)} change(s) since the last run."]}
        self.svc.run_job("arr-settings")
        self.clock.advance(days=1)

    def test_only_the_push_that_names_the_change(self):
        self.night()
        self.night("Indexer One")
        self.assertEqual([k for k, _m in self.got], ["new to fix: arr-settings"])
        self.assertIn("Indexer One", self.got[0][1])
        self.assertNotIn("safety rule", self.got[0][1])

    def test_it_says_a_safety_rule_is_touched(self):
        self.night()
        self.night("/media/films", section="Root folder")
        self.assertEqual([k for k, _m in self.got], ["new to fix: arr-settings"])
        self.assertIn("1 change touches a safety rule: see Problems on To fix.", self.got[0][1])

    def test_a_change_no_other_push_names_is_still_said(self):
        self.night("Indexer One")                                   # the first check after an update: a baseline
        self.assertEqual([k for k, _m in self.got], ["arr settings changed"])
        with mock.patch.object(self.svc, "fix_scan", side_effect=ValueError("a damaged report")):
            self.night("Indexer Two")
        self.assertEqual([k for k, _m in self.got], ["arr settings changed"] * 2)


if __name__ == "__main__":
    unittest.main()
