"""1.3.0, lane changes, part 2: the pages about a change (Ladder, Changes, Undo, Queue). Offline; made-up titles only"""
import json
import os
import sys
import unittest
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.dirname(HERE))
import _testenv  # noqa: E402,F401  each test starts clean (tests/_testenv.py)
import service as S  # noqa: E402
import test_ladder_tabs as LT  # noqa: E402
import test_r3_ladder_review as RL  # noqa: E402


class OrderNotes(LT.Pages):
    """S14-7"""
    PATH = "/ladder?lib=radarr"

    def odd(self, **scores):
        with open(self.cpath) as fh:
            c = json.load(fh)
        c["instances"]["radarr"]["score_overrides"] = scores
        with open(self.cpath, "w") as fh:
            json.dump(c, fh)
        self.svc.load_model()

    def test_a_sensible_order_shows_nothing(self):
        self.assertEqual(self.get(self.PATH).all(id="lorder"), [])

    def test_a_note_is_folded_and_can_be_on_purpose(self):
        self.odd(lq_soft=4500)
        box = self.get(self.PATH).all("details", id="lorder")[0]
        self.assertNotIn("open", box)
        self.assertEqual(box.all("summary")[0].text, "1 note about the order of these ranks")
        self.assertIn("(a last-resort group, 4,575 points) ranks above", box.text)
        form = box.all("form")[0]
        fields = {i.get("name"): i.get("value") for i in form.all("input")}
        self.assertEqual((form.get("action"), fields["days"]), ("/fix/ignore", "forever"))
        self.assertTrue(S.script_form_refusal("/fix/ignore", fields), "the page around it changes: never in place")
        fields.pop("csrf", None)
        self.assertEqual(self.press("/fix/ignore", fields), self.PATH + "&at=order#lorder")
        box = self.get(self.PATH).all("details", id="lorder")[0]
        self.assertEqual(box.all("summary")[0].text, "The order of these ranks: 1 note, all on purpose")
        self.assertIn("ranks above", box.text)
        # other points: another note, not covered by that answer
        self.odd(lq_soft=5000)
        self.assertEqual(self.get(self.PATH).all("details", id="lorder")[0].all("summary")[0].text,
                         "1 note about the order of these ranks")

    def test_only_the_ladders_own_way_back(self):
        ok = "/ladder?lib=radarr-4k&at=order#lorder"
        self.assertEqual(S.hide_back(ok), ok)
        for bad in (ok + "\n", "/ladder?lib=a/b&at=order#lorder", "//x" + ok, "/ladder?lib=<b>&at=order#lorder"):
            self.assertEqual(S.hide_back(bad), "/fix")


class PlanWords(unittest.TestCase):
    """F4-5, F4-6, F4-8, U1-6: a plan's values, and the confirm that names instead of counting"""
    OPS = {"qsize_update": [{"id": 1, "quality": "Bluray-1080p", "changes": {"min": [2, 5], "max": [None, 90.5]}}],
           "qsize_profile_update": [{"name": "HD", "sizes": [{"quality": "SDTV", "changes": {"preferred": [None, 60]}}]}],
           "qdef_update": [{"quality": "WEBDL-1080p", "old": 1, "new": 4, "preferred": [3, 4]}],
           "mm_update": {"downloadPropersAndRepacks": "doNotPrefer"}, "mm_was": {"downloadPropersAndRepacks": "preferAndUpgrade"},
           "unmonitor": [{"title": f"Film {i:02}", "year": 2001} for i in range(12)]}

    def test_the_rows_hold_both_values(self):
        rows = dict(S.plan_rows(self.OPS))
        self.assertEqual(rows["Size limit Bluray-1080p"], "minimum 2 → 5, maximum no limit → 90.5 MB a minute")
        self.assertEqual(rows["Size limits in HD"], "SDTV: preferred no limit → 60 MB a minute")
        self.assertIn("and the preferred size from 3 to 4", rows["Size limit WEBDL-1080p"])
        self.assertEqual(rows["Media management"], "Propers and Repacks: Prefer and Upgrade → Do not Prefer. A repack or proper then "
                         "counts by its format's score only")
        self.assertNotIn("downloadPropers", str(rows))
        old = dict(S.plan_rows({"mm_update": self.OPS["mm_update"], "qsize_update": [{"quality": "SDTV"}]}))      # an older plan's file
        self.assertTrue(old["Media management"].startswith("Propers and Repacks: → Do not Prefer"))
        self.assertEqual(old["Size limit SDTV"], "change the limits")

    def test_settings_are_in_words_on_a_library_already_set_up(self):
        ch = ["minFormatScore: 0 -> 500", "upgradeAllowed: False -> True", "language: English -> Any"] + [f"F{i}: 0 -> 5" for i in range(9)]
        rows = S.plan_rows({"profile_update": [{"name": "HD", "changes": ch}]})
        confirm = S.apply_confirm_profile_lines([{"instance": "a", "profile_lines": [["HD", c] for c in ch]}])
        for h in (S.render_plan_rows({"rows": rows, "text": ""}), confirm, S.render_plan_rows({"rows": rows, "text": "", "setup": "part2"})):
            top = h.split("<details")[0]
            for w in ("Min score (Minimum Custom Format Score): 0", "Upgrades Allowed: off", "Language: English"):
                self.assertIn(w, top)
            self.assertNotIn("FormatScore:", h)
            self.assertNotIn("upgradeAllowed", h)

    def test_the_confirm_says_what_it_counted(self):
        dels = [{"instance": "a", "name": f"Old {i:02}"} for i in range(12)]
        held = ["!! 2 titles not moved into '1080p · Keep' (A, B): Upgrades Allowed is on in it"]
        libs = [{"instance": n, "changes": 5, "summary": {"other": 3}, "rows": S.plan_rows(self.OPS), "notes": held} for n in ("a", "b")]
        h = S.apply_confirm_text({"plan": ""}, {"libraries": libs, "deletes": dels}, {})
        self.assertIn("<li><b>a, b</b>: Size limit Bluray-1080p: minimum 2 → 5", h)
        self.assertIn("Propers and Repacks: Prefer and Upgrade → Do not Prefer", h)
        self.assertIn("<b>a</b>: 12 titles no longer monitored (the files stay): Film 00 (2001), ", h)
        self.assertIn("Film 09 (2001) and 2 more", h)
        self.assertIn("Old 00, Old 01", h)
        self.assertIn("Old 09 and 2 more", h)
        self.assertEqual(h.count("Held back, not in this Apply</b>"), 1)
        self.assertRegex(h, r"\(the plan on Changes says why\):<span class=ln>[^<]*\(a, b\)</span>")
        self.assertNotIn("Held back", S.apply_confirm_text({"plan": ""}, {"libraries": [dict(libs[0], notes=[])]}, {}))

    def test_the_same_change_is_one_line_and_yours_come_first(self):
        cut, av1 = "cutoffFormatScore: 5600 -> 3700", f"{S.tier_word('av1')}: 0 -> -750"
        libs = [{"instance": f"lib{i}", "changes": 2, "summary": {"profiles": 1}, "profile_lines": [["HD", cut]] + (
            [["Any", cut]] if i == 0 else []) + ([["HD", av1]] if i == 1 else [])} for i in range(7)]
        h = S.apply_confirm_text({"plan": ""}, {"libraries": libs}, {}, staged=[
            {"kind": "score", "instance": "lib1", "key": "av1", "value": "-750"}])
        self.assertIn("Upgrade until score (Upgrade Until Custom Format Score): 5600 → 3700: 8 profiles in 7 libraries", h)
        self.assertEqual(h.count("5600 → 3700"), 1)
        first, rest = h.split("<b>From what you staged:</b>")[1].split("<b>Also changes:</b>")
        self.assertIn("-750", first)
        self.assertIn("5600", rest)
        self.assertIn("<b>lib0, lib1, lib2, lib3, lib4, lib5, lib6</b>" if "In each of" not in h else "In each of the 7 libraries", h)
        none = S.apply_confirm_profile_lines(libs)
        self.assertNotIn("Also changes", none)                       # nothing staged: nothing to tell apart
        self.assertFalse(S.staged_change_line([{"kind": "decision", "key": "x"}], "lib1", "HD", av1))


class FailedAndUndo(unittest.TestCase):
    AP = {"at": "2026-12-08T03:00:00", "rc": 1, "summary": "APPLY FAILED: radarr: PUT /customformat/3 HTTP 500 boom"}
    PL = {"at": "2026-12-08T04:00:00", "rc": 0}

    def cs(self, changes=2, **more):
        return dict({"apply": self.AP, "plan": self.PL, "edits": [], "plan_details": {"libraries": [
            {"instance": "radarr", "changes": changes}]}}, **more)

    def test_the_failed_line_and_the_plan_agree(self):
        """U8-5: "run plan again" and "the plan is already current" stood in one box"""
        said = lambda cs: S.apply_failed_words(self.AP, "x", cs["plan"], cs)[0]                          # noqa: E731
        self.assertIn("the plan is already current", said(self.cs()))
        failed = {"last": "2026-12-08T05:00:00", "rc": 1, "passed": "2026-12-01T05:00:00", "diffs": 3}
        cs = self.cs(changes=0, verify_job=failed)
        self.assertIsNotNone(S.check_state(cs))
        self.assertIn("run plan again", said(cs))
        self.assertNotIn("already current", said(cs) + S.apply_failed_html(self.AP, self.PL, cs))
        self.assertNotIn("already current", said(self.cs(edits=[{"kind": "score"}])))                    # staged since
        nothing = said(self.cs(changes=0))
        self.assertIn("finds nothing left to change, so there is nothing to press", nothing)
        self.assertNotIn("press Apply", nothing)

    def test_every_library_of_an_apply_can_be_picked(self):
        """F4-7"""
        libs, name = [f"lib{i}" for i in range(14)], "pre-apply-20261208-030000"
        with mock.patch.object(S, "undo_backup_libs", return_value=(libs, True)):
            code, h = S.render_undo_apply_pick([{"name": name}], name)
        self.assertEqual((code, h.count("<label class=upick>")), (200, 14))
        self.assertIn("This Apply changed 14 libraries", h)


LIBS = {"radarr": {"app": "radarr"}, "sonarr": {"app": "sonarr"}}
HASH = "ab" * 20


def queue(q=None, **rep):
    import test_ux_fix_queue_wanted as Q
    more = {k: rep.pop(k) for k in ("recheck", "extra") if k in rep}
    with mock.patch.object(S, "PAGE_AUTH_FN", lambda: True):                     # a page password: the buttons work
        return S.render_queue(Q.Queue("rep").rep(**rep), "report only", "cmd", libs=LIBS, q=q, **more)


def torrent(**kw):
    return dict({"instance": "radarr", "title": "Harbor Lights", "release": "Harbor.Lights.2001-GRP", "downloadId": HASH.upper(),
                 "protocol": "torrent", "category": "client_error", "act": False, "detail": "qBittorrent stopped it with an error",
                 "queue_id": 5, "movieId": 7, "qb": {"state": "error"}}, **kw)


class QueueWords(unittest.TestCase):
    def test_recheck_on_a_torrent_in_error(self):
        """M1-3: only where that client's buttons are on, and only for the client that has it"""
        on = {"qBittorrent": "qbit"}
        h = queue(rows=[torrent()], recheck=on)
        self.assertIn("name='do' value='qbit-recheck'", h.replace('"', "'"))
        self.assertIn(HASH, h)
        self.assertIn("press Recheck… here", h)
        for row, cl in ((torrent(), {}), (torrent(), None), (torrent(qb={"state": "error", "client": "Deluge"}), on),
                        (torrent(qb={"state": "stalledDL"}), on), (torrent(downloadId="SABnzbd_nzo_1"), on), (torrent(qb=None), on)):
            self.assertNotIn("qbit-recheck", queue(rows=[row], recheck=cl), (row, cl))
        self.assertEqual(S.queue_recheck_act(torrent(category="import_failed", qb={"state": "missingFiles", "client": "Deluge"}),
                                             {"qBittorrent": "qbit", "Deluge": "deluge"})["client"], "deluge")

    def test_the_clients_whose_buttons_are_on(self):
        clients = lambda c: S.Service.recheck_clients(type("X", (), {"cfg": c})())                     # noqa: E731
        box = {"url": "http://qb.example:8080"}
        self.assertEqual(clients({"qbit": box}), {})
        self.assertEqual(clients({"qbit": box, "qbit_writes": {"enabled": True}, "deluge": {"url": "http://d.example", "writes": False}}),
                         {"qBittorrent": "qbit"})
        self.assertEqual(clients(None), {})

    def test_a_series_in_a_grab_loop_can_be_searched(self):
        """M7-3"""
        loop = {"instance": "sonarr", "title": "Quiet Pines", "grabs": 4, "imported": 0, "why": [["failed import", 3]], "releases": []}
        one = queue(grab_loops=[dict(loop, key="8:41", episodes="S01E02")]).replace('"', "'")
        self.assertIn("name='do' value='episode-releases'", one)
        self.assertIn("name='episode' value='41'", one)
        pack = queue(grab_loops=[dict(loop, key="8:41,42", episodes="S03E01-E02")])
        self.assertIn("&amp;season=3#season-3'>Search it on its title page →</a>", pack)
        self.assertNotIn("episode-releases", pack)

    def test_the_client_has_its_own_name(self):
        """M7-4"""
        took = {"at": "2026-12-08T03:00:00", "by": "queue-clean", "left": True, "category": "stalled"}
        row = {"name": "Quiet.Pines-GRP", "category": "tv", "state": "stalledDL", "took_off": took}
        h = queue(rows=[], qb_only=[dict(row, client="Deluge")], arr_only=[{"name": "A", "instance": "sonarr"}],
                  tracker_errors=[{"name": "B", "kind": "unregistered"}])
        self.assertIn("and left it in Deluge", h)
        self.assertIn("Left behind in the download client", h)
        self.assertNotIn("qBittorrent", h[h.index("id='q-tracker_errors'"):])
        self.assertIn("and left it in the download client", S.qb_left_words(row))            # an older report

    def test_that_nothing_goes_now_is_said_once(self):
        """F3-6"""
        rows = [torrent(category=c, downloadId=f"{i:040x}", detail="x") for i, c in enumerate(("stalled", "failed", "fake"))]
        h = queue(rows=rows, settings={"categories": {c: True for c in ("stalled", "failed", "fake")}})
        self.assertEqual(h.count("removes nothing now"), 1)
        self.assertNotIn("When removals are on:", h)
        self.assertIn("Once its strikes run out, it is removed", h)

    def test_the_weekly_reports_are_one_closed_fold(self):
        h = S.queue_reports_fold("<section id='q-blrep'></section>")
        self.assertIn("<section class='fold' id='q-reports'><details><summary><h2>Weekly reports</h2>", h)
        self.assertEqual(S.queue_reports_fold(""), "")


class StagedGroups(LT.Pages):
    """F10-3"""

    def lists(self):
        box = self.get("/ladder?lib=radarr&tab=groups&groups=1").all(id="lgroups")[0]
        return {n.get("id"): n.text for n in box.all("li") if str(n.get("id")).startswith("lg-")}

    def test_a_staged_move_shows_in_both_ranks(self):
        was = self.lists()
        self.assertNotIn("staged", " ".join(was.values()))
        self.svc.stage({"kind": "move", "group": "edge2020", "tier": "qxr"})
        self.svc.stage({"kind": "move", "group": "MadeUpGrp", "tier": "lq"})
        now = self.lists()
        old = next(k for k, t in was.items() if "edge2020" in t.lower())
        self.assertRegex(now[old], r"(?i)-1 group after Apply.*edge2020 to x265 QxR, staged")
        self.assertRegex(now["lg-qxr"], r"(?i)\+1 group after Apply.*edge2020 staged")
        self.assertIn("MadeUpGrp staged", now["lg-lq"])
        self.assertEqual([k for k in now if k not in (old, "lg-qxr", "lg-lq") and now[k] != was[k]], [])


class UnknownGroup(LT.Pages):
    """F10-4"""

    def flash(self, group, tier="qxr"):
        _, _, r = self.req("POST", "/changes/move", {"group": group, "tier": tier, "back": "ladder", "lib": "radarr"},
                           dict(self.origin, **LT.HTML))
        return self.get(r.getheader("Location")).text

    def test_a_name_nothing_has_is_staged_and_said(self):
        self.assertIn("Careful: no rank list has a group named NoSuchGrp", self.flash("NoSuchGrp"))
        self.assertEqual([e["group"] for e in self.svc.pending_edits()], ["NoSuchGrp"])

    def test_the_nearest_name_is_offered(self):
        self.assertIn("Did you mean Tigole?", self.flash("Tigolle"))

    def test_a_known_name_is_quiet(self):
        with mock.patch.object(self.svc, "_files_snapshot", return_value={"instances": {
                "radarr": {"files": [{"group": "OnDisk"}]}}}):
            for g in ("edge2020", "OnDisk"):
                self.assertNotIn("Careful: no rank list", self.flash(g, "sev"), g)
            self.assertIn("no rank list and no file of yours has a group named Neither", self.flash("Neither", "sev"))

    def test_the_field_offers_the_names(self):
        page = self.get("/ladder?lib=radarr&tab=groups")
        names = {o.get("value") for o in page.all("datalist", id="lmgroups")[0].all("option")}
        self.assertIn("Tigole", names)
        self.assertGreater(len(names), 100)


class ScoreBox(LT.Pages):
    """F10-5"""

    def refused(self, key, value):
        with self.assertRaises(ValueError) as cm:
            self.svc.stage_ladder_score(key, "radarr", value)
        self.assertEqual(self.svc.pending_edits(), [])
        return str(cm.exception)

    def test_a_low_score_names_the_limit_once(self):
        sc = S.arrtool.Builder(self.svc.load_model(), "radarr").scores()
        said = self.refused("tigole", "0")
        self.assertEqual(said.count("x264 rank"), 1, said)
        top = int(said.split("Type more than ")[1].split(".")[0].replace(",", ""))
        self.assertTrue(said.endswith(f"Type more than {top:,}. Nothing was staged."), said)
        self.assertGreaterEqual(top, sc["t1"])
        self.svc.stage_ladder_score("tigole", "radarr", f"{top + 100:,}")             # and that works, comma and all
        self.assertEqual(self.svc.pending_edits()[0]["value"], top + 100)

    def test_a_high_x264_score_says_less(self):
        sc = S.arrtool.Builder(self.svc.load_model(), "radarr").scores()
        self.assertIn(f"Type less than {sc['tigole']:,}. Nothing was staged.", self.refused("t1", str(sc["tigole"])))

    def test_only_a_well_written_comma_counts(self):
        self.assertEqual([S.typed_score(x) for x in ("2,500", " -10,000 ", "25,00", "2.500", "")],
                         ["2500", "-10000", "25,00", "2.500", ""])
        self.assertIn("a whole number", self.refused("tigole", "25,00"))
        for ok in ("2,500", "2500", "-10,000", "20,000", ""):
            self.assertRegex(ok, "^(?:" + S.LADDER_SCORE_PATTERN + ")$")
        for bad in ("20,001", "25,00", "2,5000"):
            self.assertNotRegex(bad, "^(?:" + S.LADDER_SCORE_PATTERN + ")$")


class PlaceList(unittest.TestCase):
    """F10-6"""
    OPTS = [("above:sev", "just above x265 SEV", 4700), ("below:prof", "just below x265 Prof", 4700), ("top", "top", 5700),
            ("with:sev", "with x265 SEV", 4200), ("below:sev", "just below x265 SEV", 4100), ("default", "its default place", 4650)]

    def test_one_place_is_named_once_and_ties_come_after(self):
        places, ties = S.ladder_place_list(self.OPTS)
        self.assertEqual(places, [("top", "top", 5700), ("above:sev", "between x265 Prof and x265 SEV", 4700),
                                  ("default", "its default place", 4650), ("below:sev", "just below x265 SEV", 4100)])
        self.assertEqual(ties, [("with:sev", "same level as x265 SEV", 4200)])

    def test_the_form_has_one_list_and_one_group_of_ties(self):
        h = S._ladder_place_form("/x", {}, self.OPTS, {"name": "R"})
        self.assertEqual(h.count("<optgroup"), 1)
        self.assertLess(h.index("just below x265 SEV"), h.index("<optgroup"))
        self.assertNotIn("below:prof", h)


class LadderCounts(RL.AC.Base):
    """1.3.0 (F10-2): the line where upgrades stop in the app isn't the config's yet"""
    config, files_are, fleet, page, ghosts, said = (getattr(RL.RealCounts, k) for k in (
        "config", "files_are", "fleet", "page", "ghosts", "said"))
    film, careful = staticmethod(RL.RealCounts.film), staticmethod(RL.RealCounts.careful)

    def app_line(self, until):
        self.config(score_profiles=["1080p"], thresholds={"cutoffFormatScore": 3700})
        p = "1080p"
        self.files_are([self.film(i, "Ghost" if i % 2 else "edge2020", p) for i in range(6)])
        self.fleet([{"name": p, "upgrades": True, "until_score": until}])
        self.svc.stage({"kind": "move", "group": "Ghost", "tier": "compact", "instance": "radarr"})
        self.svc.stage({"kind": "move", "group": "edge2020", "tier": "qxr", "instance": "radarr"})
        return self.page()[1]

    def test_the_line_of_the_app_has_one_count_and_no_bracket(self):
        L = self.app_line(5600)
        line = next(n for n in L.all(data_below=True) if n.get("data-cut") == "5600")
        self.assertIsNone(line.get("data-starts"))
        self.assertNotIn("more can be replaced", line.text)
        self.assertIn("6 files in this profile score below it today · after Apply: 3", line.text)

    def test_files_the_app_replaces_today_stay_targets(self):
        L = self.app_line(5600)
        self.assertEqual(self.careful(L), [0])
        self.assertIn("3 files stay upgrade targets", self.said(L)[0])
        self.assertNotIn("become upgrade targets", self.said(L)[0])

    def test_at_the_same_line_they_become_targets(self):
        L = self.app_line(3700)
        self.assertEqual(self.careful(L), [3])
        self.assertIn("After Apply 3 files", self.said(L)[0])
        self.assertIn("3 more can be replaced and 3 no longer", L.main.text)


if __name__ == "__main__":
    unittest.main()
