"""1.0.4 UX, package P14: Apps counts, reachability and health that agree.

- 2.1 Allowed Hosts is an optional note: worded right, said once for every app, never a warning, never in "to look
  at", never amber on Status.
- 1.6 an indexer that is turned off is never "failing" (arrtool skips it; an old report's row is a note with no
  Retest…); a missing-definition error naming only turned-off indexers is a note and Status doesn't call it broken.
- 2.4 (+ext) one row per indexer with one severity for a missing definition; About says rows with a fix button.
- 1.8 "Couldn't read" split into not answering and answered with an error; every configured library has a row; the
  header counts checked and couldn't be read.
- 1.9 / 2.9 (+ext) one warning count per library everywhere, no OK beside a count, sources labeled, headline color
  from apps_look's bad flag, the "N more" fold says its worst.
- 1.F28 Lidarr only in its own section; archived copies of Lidarr, Readarr and Prowlarr left out.
- 1.33 the same indexer-tags cause is one row with numbered steps and the indexers folded.
- 1.F5 / 1.F27 / 1.F29 / 2.5 siblings: "No majority: split evenly", grouped by kind like the matrix, the matrix's
  names, the differing part of long values; matrix "match within each kind"; an even split isn't amber.
- 1.F6 findings carry their names; bullets from them; an old report keeps a trailing "(reason)" apart.
- 1.32 download clients: stalled and unpacking in their own columns, activity apart from the connection."""
import os
import json
import re
import sys
import types
import unittest
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.dirname(HERE))
import _testenv  # noqa: E402,F401  each test starts clean (tests/_testenv.py)
import arrtool as T  # noqa: E402
import service as S  # noqa: E402
import test_adversarial as RV  # noqa: E402
from _bigdemo import big_demo, get, text  # noqa: E402

AH = {"source": "AllowedHostsCheck", "type": "warning", "message": "Allowed Hosts is not set"}


def setUpModule():
    global DEMO
    DEMO = big_demo()


def tearDownModule():
    DEMO.close()


class _Mem:
    def __init__(self, answers):
        self.answers, self.base = answers, ""

    def get(self, path):
        return self.answers.get(str(path).split("?", 1)[0], [])


def rep_with(**kw):
    base = {"at": "2026-12-14T10:00:00", "instances": {
        "radarr": {"app": "radarr", "version": "6.0", "health": [dict(AH)], "findings": [
            T.finding("warn", "propers", "Propers on")]},
        "sonarr": {"app": "sonarr", "version": "4.0", "health": [dict(AH)], "findings": []},
        "lidarr": {"app": "lidarr", "version": "2.1", "read_only": True, "health": [dict(AH)], "findings": [],
                   "settings": {"naming": {}, "mediamanagement": {}}}},
        "prowlarr": {"name": "prowlarr", "health": [dict(AH)], "findings": []}}
    base.update(kw)
    return base


class AllowedHosts(unittest.TestCase):
    """2.1"""

    def test_worded_as_optional(self):
        self.assertIn("Optional: this app answers to any host name", S.CHECK_MEANS["AllowedHostsCheck"])

    def test_never_counted_or_amber(self):
        rep = rep_with()
        fl = S.fleet_summary(rep)
        self.assertEqual([r["health_warnings"] for r in fl["rows"]], [0, 0, 0])
        probs, bad, _ = S.apps_look(rep, {})
        self.assertEqual(probs, [("i-radarr", "radarr: 1 warning")])
        h = S.render_fleet(rep)
        self.assertIn("Optional, on all 4 apps: Allowed Hosts isn't set", h)
        self.assertEqual(h.count("Optional, on all"), 1)
        self.assertNotIn("Allowed hosts</", h)                          # no per-app row
        st = {"fleet": fl, "apps_look": (probs, bad, 0), "jobs": {}, "strip": {}}
        self.assertIn("<b>1 to look at</b>", S.status_tiles(st))

    def test_counts_only_the_checked_apps(self):
        rep = unread_rep()
        rep["instances"]["radarr"]["health"] = [dict(AH)]
        h = S.allowed_hosts_note(rep)
        self.assertIn("Optional, on 1 app of the 2 checked: Allowed Hosts isn't set, so it answers to any host", h)
        rep["instances"]["sonarr"]["health"] = [dict(AH)]
        self.assertIn("Optional, on all 2 apps checked: Allowed Hosts isn't set, so each answers", S.allowed_hosts_note(rep))
        rep = {"instances": {"radarr": {"app": "radarr", "health": [dict(AH)]}}}
        self.assertIn("Optional, on 1 app: Allowed Hosts isn't set, so it answers", S.allowed_hosts_note(rep))

    def test_names_the_host_to_put_on_the_list(self):
        """1.1.6: the owner listed the browser's name only, and Optimizearr was locked out"""
        rep = {"instances": {"radarr": {"app": "radarr", "health": [dict(AH)], "ui": "http://radarr:7878"},
                             "sonarr": {"app": "sonarr", "health": [dict(AH)], "ui": "http://192.168.1.10:8989/s"}}}
        self.assertIn("put 192.168.1.10 and radarr on the list too", S.allowed_hosts_note(rep))
        self.assertNotIn(":7878 and", S.allowed_hosts_note(rep))
        self.assertIn("or Optimizearr is refused", S.CHECK_MEANS["AllowedHostsCheck"])

    def test_only_notes_is_nothing_to_look_at(self):
        rep = rep_with()
        rep["instances"]["radarr"]["findings"] = []
        self.assertEqual(S.apps_look(rep, {})[0], [])
        self.assertIn("nothing to look at", S.render_fleet(rep))

    def test_big_demo(self):
        t = text(get(DEMO.port, "/apps")[1])
        self.assertIn("Optional, on all 14 apps: Allowed Hosts isn't set", t)
        self.assertNotIn("The app refuses requests by this host name", t)
        st = text(get(DEMO.port, "/")[1])
        self.assertNotIn("lidarr: 1 warning", st)


class TurnedOffIndexers(unittest.TestCase):
    """1.6, 2.4"""

    def prowlarr(self, enable):
        ixs = [{"id": 1, "name": "Gone", "enable": enable, "tags": []},
               {"id": 2, "name": "Slowpoke", "enable": enable, "tags": []}]
        status = [{"indexerId": 2, "initialFailure": "2026-12-01T00:00:00Z", "mostRecentFailure": "2026-12-14T00:00:00Z",
                   "disabledTill": "2026-12-20T00:00:00Z"}]
        health = [{"source": "IndexerNoDefinitionCheck", "type": "error",
                   "message": "Indexers have no definition and will not work: Gone. Please remove and (or) re-add"}]
        pcli = _Mem({"/health": health, "/indexer": ixs, "/applications": [], "/tag": [], "/indexerstatus": status})
        now = T.parse_utc("2026-12-14T10:00:00Z")
        return T.prowlarr_report(pcli, {}, 6, now)

    def test_arrtool_skips_failing_when_turned_off(self):
        f, _ = self.prowlarr(False)
        self.assertNotIn("prowlarr-failing", [x["check"] for x in f])
        f, _ = self.prowlarr(True)
        self.assertIn("prowlarr-failing", [x["check"] for x in f])

    def page_rep(self, enable):
        f, summ = self.prowlarr(enable)
        return {"at": "2026-12-14T10:00:00", "instances": {}, "prowlarr": dict(summ, name="prowlarr", findings=f)}

    def test_nodef_all_off_is_a_note_not_broken(self):
        rep = self.page_rep(False)
        self.assertEqual(S.fleet_summary(rep)["prowlarr"]["health_errors"], [])
        self.assertFalse(S.apps_look(rep, {})[1])
        rows = S.prowlarr_display_rows(rep["prowlarr"])
        # one row for the indexer, a note; Prowlarr's own message about it is left out
        self.assertEqual([(r["check"], r["sev"]) for r in rows], [("prowlarr-definition", "info")])
        self.assertIn("It can be deleted", rows[0]["msg"])
        h = S.render_fleet(rep)
        self.assertIn("Delete…", h)                                    # still behind its red confirm
        # 1.0.8 C14: a note's Delete… is the outline button; the red fill is on its confirm page
        self.assertNotIn("class='danger'", h.replace('class=danger', "class='danger'"))
        self.assertIn("class='small del'", h)

    def test_nodef_on_is_one_error_row(self):
        rep = self.page_rep(True)
        self.assertEqual(S.fleet_summary(rep)["prowlarr"]["health_errors"], ["IndexerNoDefinitionCheck"])
        rows = S.prowlarr_display_rows(rep["prowlarr"])
        nodef = [r for r in rows if r.get("key", r.get("check")) in ("IndexerNoDefinitionCheck", "prowlarr-definition")]
        self.assertEqual([r["sev"] for r in nodef], ["error"])
        self.assertTrue(S.apps_look(rep, {})[1])

    def test_nodef_unknown_state_keeps_prowlarr_severity(self):
        # an older or partial report: no ref and no indexers list. The message says it is enabled: an error, never
        # "turned off ... it can be deleted"
        pr = {"name": "prowlarr", "health": [{"source": "IndexerNoDefinitionCheck", "type": "error",
                                              "message": "Indexers have no definition and will not work: Foo. Please"}],
              "findings": [{"sev": "danger", "check": "prowlarr-definition", "msg": "Foo has no definition and is enabled"}]}
        rows = S.prowlarr_display_rows(pr)
        self.assertEqual([(r.get("check"), r["sev"]) for r in rows], [("prowlarr-definition", "error")])
        self.assertNotIn("turned off", rows[0]["msg"])
        self.assertEqual(S.prowlarr_health_errors(pr), ["IndexerNoDefinitionCheck"])
        # neither the message nor a ref says: the finding's own severity and words stay
        pr["findings"] = [{"sev": "danger", "check": "prowlarr-definition", "msg": "Foo has no definition"}]
        rows = S.prowlarr_display_rows(pr)
        self.assertEqual([(r.get("check"), r["sev"]) for r in rows], [("prowlarr-definition", "danger")])
        self.assertEqual(rows[0]["msg"], "Foo has no definition")
        # "(disabled)" in the message: a note
        pr["findings"] = [{"sev": "danger", "check": "prowlarr-definition", "msg": "Foo has no definition (disabled)"}]
        self.assertEqual(S.prowlarr_display_rows(pr)[0]["sev"], "info")

    def test_health_fault_rule(self):
        h = {"source": "IndexerNoDefinitionCheck", "type": "error",
             "message": "Indexers have no definition and will not work: Gone, Other. Please remove"}
        off = [{"name": "Gone", "enable": False}, {"name": "Other", "enable": False}]
        self.assertFalse(T.prowlarr_health_fault(h, off))
        self.assertTrue(T.prowlarr_health_fault(h, [off[0], {"name": "Other", "enable": True}]))
        self.assertTrue(T.prowlarr_health_fault(h, [off[0]]))           # Other's state unknown: still a fault
        self.assertTrue(T.prowlarr_health_fault(h, None))
        self.assertTrue(T.prowlarr_health_fault({"source": "X", "type": "error"}, off))
        self.assertFalse(T.prowlarr_health_fault({"source": "X", "type": "warning"}, off))

    def test_old_report_failing_off_has_no_retest(self):
        rep = {"at": "x", "instances": {}, "prowlarr": {"name": "prowlarr", "health": [], "findings": [
            T.finding("warn", "prowlarr-failing", "Oldie has been failing for 219 h", "test it",
                      ref={"indexer": 5, "enable": False})]}}
        rows = S.fleet_rows("prowlarr", "prowlarr", S.prowlarr_display_rows(rep["prowlarr"]), "", "prowlarr")
        self.assertEqual(rows[0]["sev"], "info")
        self.assertEqual(rows[0]["acts"], [])
        self.assertIn("turned off now: nothing to do", rows[0]["msg"])
        self.assertEqual(S.apps_look(rep, {})[0], [])

    def test_disabled_from_the_page_since_the_check(self):
        rep = {"at": "2026-12-14T10:00:00", "instances": {}, "prowlarr": {
            "name": "prowlarr", "health": [], "indexer_health": {"rows": [{"id": 5, "name": "Oldie", "enable": True}]},
            "findings": [T.finding("warn", "prowlarr-failing", "Oldie has been failing for 9 h", "x",
                                   ref={"indexer": 5, "enable": True})]}}
        import datetime
        out = S.ix_acted_over(rep, {5: (datetime.datetime(2026, 12, 14, 11, 0), "indexer-disable", "off")})
        rows = S.prowlarr_display_rows(out["prowlarr"])
        self.assertEqual(rows[0]["sev"], "info")

    def test_status_not_broken_for_big_demo(self):
        t = text(get(DEMO.port, "/")[1])
        self.assertNotIn("Prowlarr health", t)
        a = text(get(DEMO.port, "/apps")[1])
        self.assertNotIn("Harborline has been failing", a)
        self.assertNotIn("Indexers have no definition and will not work", a)
        # 1.1.2 (F5-5): Prowlarr opens on its warnings; the note is under Every finding
        a = text(get(DEMO.port, "/apps?psev=all")[1])
        self.assertNotIn("Harborline has been failing", a)
        self.assertIn("DriftNZB: turned off, and Prowlarr no longer has its definition", a)
        self.assertNotIn("Indexers have no definition and will not work", a)

    def test_about_matches_buttons(self):
        intro = " ".join(S.PAGE_INTRO["Apps"])
        self.assertIn("A row with a fix button", intro)
        self.assertNotIn("Fix red rows with their fix button", intro)


def unread_rep():
    return {"at": "2026-12-14T10:00:00", "unreachable": ["sonarr-anime", "sonarr-4k", "radarr-old"],
            "connect_errors": {"sonarr-anime": "GET /api/v3/system/status: HTTP 500 Internal Server Error",
                               "sonarr-4k": "GET /api/v3/system/status: HTTP 401 Unauthorized",
                               "radarr-old": "<urlopen error [Errno 111] Connection refused>"},
            "instances": {"radarr": {"app": "radarr", "version": "6.0", "health": [], "findings": []},
                          "sonarr": {"app": "sonarr", "version": "4.0", "health": [], "findings": []}}}


class FleetNodefAllOff(RV.Base):
    """1.6: the Apps check itself (doctor --fleet) doesn't count a missing-definition error naming only turned-off
    indexers as a new health error, so it exits 0 and raises no fleet problems alert"""

    def setUp(self):
        super().setUp()
        for target, value in (("discover", lambda m: {}),
                              ("indexer_health", lambda *a, **k: {"rows": [], "days": 7})):
            p = mock.patch.object(T, target, value)
            p.start()
            self.addCleanup(p.stop)

    def run_fleet(self, enable):
        ixs = [{"id": 1, "name": "Gone", "enable": enable, "tags": []},
               {"id": 2, "name": "Slowpoke", "enable": enable, "tags": []}]
        health = [{"source": "IndexerNoDefinitionCheck", "type": "error",
                   "message": "Indexers have no definition and will not work: Gone. Please remove and (or) re-add"}]
        mem = _Mem({"/health": health, "/indexer": ixs, "/applications": [], "/tag": [], "/indexerstatus": []})
        with mock.patch.object(T, "prowlarr_client", lambda model, disc: (mem, "prowlarr")):
            rc, out = self.run_cmd(T.cmd_fleet)
        with open(T.state_path(self.model, "fleet.json")) as fh:
            return rc, out, json.load(fh)

    def test_all_off_is_not_new(self):
        rc, out, rep = self.run_fleet(False)
        self.assertNotIn("prowlarr|health|IndexerNoDefinitionCheck", rep["new"])
        self.assertEqual(rep["new"], [], out)
        self.assertEqual(rc, 0, out)
        self.assertIn("0 health error(s)", out.splitlines()[-1])
        self.assertIn("health note    IndexerNoDefinitionCheck", out)

    def test_on_is_new(self):
        rc, out, rep = self.run_fleet(True)
        self.assertIn("prowlarr|health|IndexerNoDefinitionCheck", rep["new"])
        self.assertEqual(rc, 1, out)


class CouldntRead(unittest.TestCase):
    """1.8"""

    def test_box_split_and_rows_and_header(self):
        h = S.render_fleet(unread_rep())
        self.assertIn("<h3>Couldn't read</h3>", h)
        self.assertNotIn("<h3>Not reachable</h3>", h)
        box = h.split("<h3>Couldn't read</h3>", 1)[1].split("</section>", 1)[0]
        self.assertIn("Not answering (1)", box)
        self.assertIn("Answered with an error (2)", box)
        self.assertLess(box.index("Answered with an error"), box.index("sonarr-anime"))
        t = re.sub(r"<[^>]+>", "", h)
        self.assertIn("5 apps: 2 checked", t)
        self.assertIn("3 couldn't be read", t)
        self.assertIn("Radarr and Sonarr", t)
        for n in ("sonarr-anime", "sonarr-4k", "radarr-old"):
            self.assertIn(f"<span class='adot bad' aria-hidden=true></span>{n}</div>", h)
        # round 26: the row's pill is short; the cause is in the Couldn't read box above (why ↑)
        self.assertRegex(h, r"<span class='pill p-bad'>couldn&#x27;t be read</span></div></td><td[^>]*><div class=v>"
                            r"<a href='#unreachable'>why ↑</a>")
        self.assertNotIn("couldn&#x27;t be read: answered with an error</span>", h)

    def test_summary_look_words(self):
        probs = S.summary_look({"unreachable": ["sonarr-4k"], "rows": []})[0]
        self.assertEqual(probs[0], ("unreachable", "couldn't be read: sonarr-4k"))

    def test_summary_rows(self):
        h = S.fleet_summary_table(S.apps_look(unread_rep(), {})[0], unread_rep())
        self.assertIn("<td class=bad>answered with an error</td>", h)
        self.assertIn("<td class=bad>not answering</td>", h)


class OneCount(unittest.TestCase):
    """1.9, 2.9"""

    def rep(self):
        return {"at": "x", "instances": {
            "docs": {"app": "radarr", "version": "6", "health": [
                {"source": "IndexerStatusCheck", "type": "warning", "message": "m"}],
                "findings": [T.finding("warn", "propers", "p"), T.finding("info", "unused-tag", "t")]},
            "bad": {"app": "sonarr", "version": "4", "health": [
                {"source": "RootFolderCheck", "type": "error", "message": "gone"}], "findings": []}}}

    def test_one_count_everywhere(self):
        rep = self.rep()
        probs = dict(S.apps_look(rep, {})[0])
        self.assertEqual(probs["i-docs"], "docs: 2 warnings")
        h = S.render_fleet(rep)
        row = re.search(r"<span class='adot warn'[^>]*></span>docs</div>.*?</tr>", h).group(0)
        self.assertIn("2 warnings", row)
        self.assertNotIn("OK", row)
        self.assertIn("1 warning", row)                                  # its own health
        fold = re.search(r"id='i-docs'.*?</summary>", h).group(0)
        self.assertIn("2 warnings, 1 note", fold)
        # 1.0.8 C3: no column that repeats the state; the app's own health only while one isn't clear
        self.assertIn("<th>to look at</th><th>app's own health</th></tr>", h)
        self.assertNotIn("Optimizearr's checks", h)

    def test_headline_color_from_bad(self):
        h = S.render_fleet(self.rep())
        # 1.0.10 (16): the count links to the list it counts
        self.assertIn("<span class=nw>· <a href='#look'>2 things to look at ↓</a></span>", h)
        rep = self.rep()
        del rep["instances"]["bad"]
        self.assertIn("<span class=nw>· <a href='#look'>1 thing to look at ↓</a></span>", S.render_fleet(rep))

    def test_more_fold_says_its_worst(self):
        # more rows than FLEET_SUMMARY_ALL: the first FLEET_SUMMARY_SHOWN show and the rest fold
        probs = [(f"i-l{i}", f"l{i}: 1 warning") for i in range(S.FLEET_SUMMARY_ALL)] + [("i-x", "x: 1 problem")]
        # a problem sorts first, so the fold holds warnings
        more = S.FLEET_SUMMARY_ALL + 1 - S.FLEET_SUMMARY_SHOWN
        self.assertIn(f"{more} more <span class=warn>(warnings)</span>", S.fleet_summary_table(probs, {}))
        # up to FLEET_SUMMARY_ALL rows: every one shows, no fold
        self.assertNotIn(" more <span", S.fleet_summary_table(probs[-S.FLEET_SUMMARY_ALL:], {}))

    def test_prowlarr_label_counts_its_rows(self):
        rep = {"at": "x", "instances": {}, "prowlarr": {"name": "prowlarr", "health": [
            {"source": "ApplicationStatusCheck", "type": "error", "message": "m"}],
            "findings": [T.finding("warn", "prowlarr-missing", "a lacks b")]}}
        self.assertIn(("prowlarr", "Prowlarr: 1 problem, 1 warning"), S.apps_look(rep, {})[0])


class LidarrAndArchives(unittest.TestCase):
    """1.F28"""

    def test_lidarr_only_in_its_section(self):
        h = S.render_fleet(rep_with())
        arrs, _, ro = h.partition("id='readonly-apps'")
        self.assertNotIn("Lidarr 2.1", arrs)
        self.assertIn("Lidarr 2.1", ro)
        self.assertRegex(re.sub(r"<[^>]+>", "", h), r"Radarr and Sonarr libraries\s*\(?2\)?")

    def test_archived_other_apps_left_out(self):
        rep = rep_with()
        rep["instances"]["_archived-readarr"] = {"app": "readarr", "health": [], "findings": [
            T.finding("warn", "unreachable", "not read")]}
        out = S.fleet_archived_apart(rep, {"radarr": {"app": "radarr"}})
        self.assertNotIn("_archived-readarr", out["instances"])
        self.assertIn("_archived-readarr", out["archived"])

    def test_arrtool_leaves_archived_folders_out(self):
        self.assertTrue(T._archived_folder("_archive-20260101_readarr"))
        read = []
        with mock.patch.object(T, "other_arr_read", lambda n, app, base, key, mc=None, missed=None: read.append(n) or {"app": app}):
            out = T.other_arrs(types.SimpleNamespace(c={}), {"_archive-1_readarr": ("http://a:8787/api/v3", "k"),
                                                             "lidarr": ("http://a:8686/api/v3", "k")})
        self.assertEqual(sorted(out), ["lidarr"])
        self.assertEqual(read, ["lidarr"])                              # the archived copy is never even read

    def test_prowlarr_client_prefers_a_live_one(self):
        model = types.SimpleNamespace(c={})
        both = {"_archive-1_prowlarr": ("http://a:9697/api/v3", "k"), "prowlarr": ("http://b:9696/api/v3", "k")}
        cli, name = T.prowlarr_client(model, both)
        self.assertEqual(name, "prowlarr")
        self.assertIsNotNone(cli)
        cli, name = T.prowlarr_client(model, {"_archive-1_prowlarr": ("http://a:9697/api/v3", "k")})
        self.assertEqual(name, "_archive-1_prowlarr")                  # used only when it is all there is
        self.assertIsNotNone(cli)

    def test_find_libraries_archived(self):
        v = {"found": {"at": "2026-12-14T10:00:00", "found": [
            {"name": "_archive-x_readarr", "app": "readarr", "archived": True, "answering": False}]}, "modes": {}}
        h = S.render_find_libraries(v)
        self.assertIn("an archived copy: never read or used for any check", h)
        self.assertNotIn("cross-seed", h)

    def test_big_demo(self):
        t = text(get(DEMO.port, "/apps")[1])
        self.assertIn("Radarr and Sonarr libraries (12)", t)
        self.assertIn("Lidarr, Readarr and Whisparr (1)", t)
        arrs = t.split("Lidarr, Readarr and Whisparr", 1)[0]
        self.assertNotIn("lidarr 2.13", arrs)
        self.assertIn("14 apps checked", t)                            # 12 libraries, Lidarr and Prowlarr


class IndexerTags(unittest.TestCase):
    """1.33"""

    def test_grouped_with_steps(self):
        fs = [T.finding("warn", "prowlarr-tags", f"IX{i} is tagged hd for some apps, but also syncs to every untagged "
                        "app: radarr, sonarr", "x", names=["radarr", "sonarr"]) for i in range(8)]
        rows = S._tags_group_rows(fs)
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]["fold"][1], [f"IX{i}" for i in range(8)])
        h = S._findings_table(rows)
        self.assertIn("Prowlarr sends 8 indexers tagged hd", h)
        self.assertIn("<ol class=steps><li>Decide which apps", h)
        self.assertIn("<summary>The 8 indexers</summary>", h)

    def test_big_demo_one_row(self):
        a = get(DEMO.port, "/apps")[1]
        self.assertEqual(a.count("Prowlarr sends 8 indexers tagged hd"), 1)
        self.assertNotIn("is tagged hd for some apps", a)


class Siblings(unittest.TestCase):
    """1.F5, 1.F27, 1.F29, 2.5"""

    def test_drift_by_kind_and_split(self):
        insts = {"radarr": {"app": "radarr", "settings": {"x": 1}}, "radarr-b": {"app": "radarr", "settings": {"x": 2}},
                 "radarr-4k": {"app": "radarr", "settings": {"x": 3}}}
        d = T.sibling_drift(insts)
        self.assertEqual(len(d), 1)
        self.assertEqual(d[0]["role"], "radarr")
        self.assertTrue(d[0]["split"])
        self.assertNotIn("radarr-4k", d[0]["outliers"])

    def test_no_null_and_names(self):
        h = S.render_siblings([{"app": "sonarr", "key": "seriesFolderFormat", "majority": None,
                                "outliers": {"a": "{Series Title}", "b": "{Series TitleYear}"}}])
        self.assertNotIn("null", h)
        self.assertIn("No majority: split evenly", h)
        self.assertIn("Series folder format", h)
        self.assertIn("title='seriesFolderFormat'", h)

    def test_long_values_show_the_difference(self):
        a = "{Movie CleanTitle} {(Release Year)} " + "x" * 120 + " {-Release Group}"
        b = "{Movie CleanTitle} {(Release Year)} " + "x" * 120 + " {Quality Full}"
        shown, whole = S._diff_part(a, [a, b])
        self.assertTrue(shown.startswith("…"))
        self.assertIn("Release Group", shown)
        self.assertEqual(whole, a)

    def test_matrix_split_is_not_amber(self):
        def inst(v, f=()):
            return {"app": "sonarr", "matrix": {"downloadPropersAndRepacks": v}, "findings": list(f)}
        rep = {"instances": {"sonarr": inst("doNotPrefer"), "sonarr-anime": inst("preferAndUpgrade")}}
        h = S.render_matrix(rep)
        self.assertNotIn("class='warn'", h)
        self.assertIn("sonarr and sonarr-anime differ on this", h)
        rep["instances"]["sonarr-anime"] = inst("preferAndUpgrade", [T.finding("warn", "propers", "p")])
        h = S.render_matrix(rep)
        self.assertEqual(len(re.findall(r"<td class='warn'[^>]*>[^<]*<span[^>]*>\u2248", h)), 1)   # only the flagged one
        self.assertIn("a check on this page flags this one", h)

    def test_matrix_help_says_what_it_colors(self):
        h = S.render_matrix({"instances": {"a": {"app": "radarr", "matrix": {"rssSyncInterval": 15}},
                                           "b": {"app": "radarr", "matrix": {"rssSyncInterval": 15}}}})
        self.assertNotIn("or one a check on this page flags", h)
        self.assertIn("only a side a check on this page flags is amber", h)
        # every MATRIX_CHECK column can fire: it is one the matrix compares for an even split
        self.assertLessEqual(set(S.MATRIX_CHECK), set(S.MATRIX_TIE_COLS))

    def test_null_majority_and_uneven_tie(self):
        insts = {n: {"app": "radarr", "settings": {"x": v}} for n, v in
                 (("a", None), ("b", None), ("c", None), ("d", "y"))}
        d = T.sibling_drift(insts)
        self.assertEqual(len(d), 1)
        self.assertFalse(d[0]["split"])
        self.assertIsNone(d[0]["majority"])
        self.assertEqual(d[0]["outliers"], {"d": "y"})
        h = S.render_siblings(d)
        self.assertIn("(not set)", h)
        self.assertNotIn("No majority", h)
        # 2/2/1: no majority, but not an even split
        insts = {n: {"app": "radarr", "settings": {"x": v}} for n, v in
                 (("a", 1), ("b", 1), ("c", 2), ("d", 2), ("e", 3))}
        d = T.sibling_drift(insts)
        self.assertTrue(d[0]["split"])
        h = S.render_siblings(d)
        self.assertIn("No majority</span>", h)
        self.assertNotIn("split evenly", h)

    def test_kind_named_as_the_matrix(self):
        h = S.render_siblings([{"app": "radarr", "role": "radarr 4K", "key": "k", "majority": 1, "split": False,
                                "outliers": {"radarr-4k": 2}}])
        self.assertIn("<td>Radarr 4K</td>", h)
        self.assertNotIn("from before the update", h)
        h = S.render_siblings([{"app": "radarr", "key": "k", "majority": 1, "outliers": {"radarr-4k": 2}}])
        self.assertIn("from before the update", h)

    def test_matrix_footer(self):
        def inst(v, w):
            return {"app": "radarr", "matrix": {"rssSyncInterval": v, "copyUsingHardlinks": w}}
        h = S.render_matrix({"instances": {"a": inst(15, True), "b": inst(15, True), "c": inst(20, True)}})
        self.assertIn("match within each kind", h)
        self.assertNotIn("match everywhere", h)


class NameLists(unittest.TestCase):
    """1.F6"""

    def test_names_list_keeps_commas(self):
        names = ["That's It, That's All (2008)", "B (1999)", "C (2001)", "D (2002)", "E (2003)"]
        msg = "5 folders in the root folders that no title owns: " + ", ".join(names)
        h = S.finding_msg_html(msg, names)
        self.assertEqual(h.count("<li>"), 5)
        self.assertIn("<li>That&#x27;s It, That&#x27;s All (2008)</li>", h)

    def test_cut_list_says_so(self):
        names = [f"F{i}" for i in range(8)]
        h = S.finding_msg_html("9 folders in the root folders that no title owns: " + ", ".join(names) + " …", names)
        self.assertIn("Showing the first 8. The rest are in the app.", h)

    def test_names_then_reason(self):
        names = ["A", "B", "C", "Uindex"]
        msg = "off on 4 indexers: A, B, C, Uindex (a removed release can come straight back)"
        h = S.finding_msg_html(msg, names)
        self.assertIn("<li>Uindex</li>", h)
        self.assertIn("A removed release can come straight back.", h)

    def test_old_report_splits_before_the_reason(self):
        h = S.finding_msg_html("off on 4 indexers: A, B, C, Uindex (a removed release can come straight back)")
        self.assertIn("<li>Uindex</li>", h)
        self.assertNotIn("<li>Uindex (a removed", h)
        h = S.finding_msg_html("4 folders: A, B, C, Velvet Signal (2019)")    # a year is a name, not a reason
        self.assertIn("<li>Velvet Signal (2019)</li>", h)

    def test_arrtool_sends_names(self):
        f = T.finding("info", "unmapped-folders", "m", names=["a, b", "c"])
        self.assertEqual(f["names"], ["a, b", "c"])
        self.assertNotIn("names", T.finding("info", "x", "m"))

    def test_big_demo_folder_names(self):
        a = get(DEMO.port, "/apps")[1]
        self.assertIn("<li>Crimson, Harbor (2004)</li>", a)


class Clients(unittest.TestCase):
    """1.32"""

    def test_columns(self):
        rep = {"download_clients": [
            {"client": "qBittorrent", "ok": True, "connection": "connected", "queue": 5, "downloading": 2,
             "stalled": 3},
            {"client": "SABnzbd", "ok": True, "connection": "downloading", "queue": 2, "downloading": 1,
             "post_processing": 4}]}
        h = S.render_fleet_clients(rep)
        self.assertIn("<th class=num>stalled</th><th class=num>unpacking</th>", h)
        self.assertIn("<td class='num warn'><a href='/queue'>3</a></td>", h)
        self.assertIn("<td class=ok>connected</td><td>downloading</td>", h)
        self.assertNotIn("stalled / post-processing", h)


class OldReport(unittest.TestCase):
    def test_old_fleet_json_still_renders(self):
        rep = {"at": "x", "instances": {"radarr": {"app": "radarr", "health": [], "findings": [
            {"sev": "info", "check": "unmapped-folders", "msg": "5 folder(s): a, b, c, d, e"}]}},
            "drift": [{"app": "radarr", "key": "k", "majority": None, "outliers": {"a": 1, "b": 2}}],
            "prowlarr": {"name": "p", "health": [], "findings": [{"sev": "warn", "check": "prowlarr-tags",
                                                                 "msg": "odd message"}]}}
        h = S.render_fleet(rep)
        self.assertIn("No majority: split evenly", h)
        self.assertIn("odd message", h)


if __name__ == "__main__":
    unittest.main()
