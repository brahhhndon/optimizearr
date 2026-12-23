"""1.1.2 overnight review, round 3: what the pages say is true.

5: Changes says an applied plan was applied (with its count and OK on the Apply card), never "N changes planned".
6: "the update to 1.1.1" only when the version changed; a rebuild with the same number says the code changed.
10: a Queue row's result is said in the row's own group, where Remove… lands.
11: Unstage carries a digest of the change it shows and is refused when the list changed since.
14: Upgrades labels upgrades as part of the imports; Tasks says why the upgrade report's count is above To fix's;
    To fix's Review all says why its number differs from the Problems tab.
17: a download Radarr/Sonarr couldn't match is named by its release, never "?".
Offline; made-up titles only. Run: python3 -m unittest tests.test_r3_truth_pages -v"""
import datetime
import os
import re
import sys
import unittest
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.dirname(HERE))
import _testenv  # noqa: E402,F401  each test starts clean (tests/_testenv.py)
import service as S  # noqa: E402
import test_changes_summary as CS  # noqa: E402
import test_ladder_editor as LE  # noqa: E402
from test_ux_changes_settings import changes_cs, CHOICES  # noqa: E402

LIBS = {"radarr": {"app": "radarr", "mode": "tiered"}, "sonarr": {"app": "sonarr", "mode": "tiered"}}


def ago(minutes):
    return (datetime.datetime.now() - datetime.timedelta(minutes=minutes)).isoformat(timespec="seconds")


def text(h):
    return re.sub(r"\s+", " ", re.sub(r"<[^>]+>", "", h))


def applied_then_moved(moved):
    """the live state: a plan that moved 194 titles in one library, applied OK, then the code changed"""
    pd = {"libraries": [CS.lib("sonarr", changes=194, created=0, adopted=0, updated=0, profiles=0, moves=194)],
          "deletes": [], "foreign": []}
    pl = {"at": ago(400), "rc": 0, "edits": [], "tool_moved": moved, "log": ["moved 194 titles -> 1080p"]}
    ap = {"at": ago(390), "rc": 0, "verify_rc": 0, "plan": pl["at"], "summary": "APPLY OK",
          "log": ["Optimizearr 1.1.1 apply", "APPLY OK"]}
    return changes_cs(plan=pl, apply=ap, plan_details=pd), pl


class AppliedPlan(unittest.TestCase):
    """5 and 6"""

    def test_same_version_says_the_code_changed(self):
        with mock.patch.object(S.arrtool, "tool_sha256", return_value="f" * 64):
            why = S.plan_tool_moved({"sha": "0" * 16, "version": S.arrtool.VERSION})
        self.assertEqual(why, f"Optimizearr's code changed (still version {S.arrtool.VERSION}) after this plan was "
                              "made")
        with mock.patch.object(S.arrtool, "tool_sha256", return_value="f" * 64):
            why = S.plan_tool_moved({"sha": "0" * 16, "version": "1.0.2"})
        self.assertTrue(why.startswith("Optimizearr was updated (1.0.2 → "), why)

    def test_apply_card_names_the_real_cause_and_says_ok(self):
        moved = f"Optimizearr's code changed (still version {S.arrtool.VERSION}) after this plan was made"
        cs, pl = applied_then_moved(moved)
        w = S.html.unescape(S.stale_after_update_words(pl, cs["apply"]))
        self.assertIn("before Optimizearr's code changed", w)
        self.assertNotIn("the update to", w)
        h = S.render_changes(cs, CHOICES)
        self.assertNotIn(f"before the update to {S.arrtool.VERSION}", h)
        t = text(h)
        self.assertIn("applied OK", t)
        self.assertIn("Every change was made and read back.", t)
        # step 2 says it was applied, with what it did, never "planned"
        self.assertNotIn("194 changes planned", t)
        self.assertRegex(t, r"Applied \d+ h ago: 194 titles moved in sonarr")

    def test_a_version_change_still_says_the_update(self):
        cs, pl = applied_then_moved("Optimizearr was updated (1.0.2 → 1.1.1) after this plan was made")
        self.assertIn(f"before the update to {S.arrtool.VERSION}", S.stale_after_update_words(pl, cs["apply"]))

    def test_a_plan_not_applied_is_still_planned(self):
        cs, pl = applied_then_moved("")
        cs["apply"] = {}
        self.assertIn("194 changes planned in 1 library", text(S.render_changes(cs, CHOICES)))

    def test_applied_words_for_several_libraries(self):
        pd = {"libraries": [CS.lib("radarr", changes=3), CS.lib("sonarr", changes=4)]}
        self.assertRegex(S.plan_applied_words(pd, {"at": ago(120)}), r"^Applied 2 h ago: 7 changes in 2 libraries\Z")
        self.assertEqual(S.plan_applied_words({"libraries": []}, {"at": ago(5)}), "")


def qrow(i, cat, **kw):
    return dict({"instance": "radarr", "downloadId": f"D{i}", "queue_id": i, "movieId": i, "title": f"Film {i}",
                 "release": f"Film.{i}.1080p.x265-GRP", "protocol": "torrent", "category": cat, "detail": "why"}, **kw)


class Authed(unittest.TestCase):
    def setUp(self):
        self._auth = S.PAGE_AUTH_FN
        S.PAGE_AUTH_FN = lambda: True

    def tearDown(self):
        S.PAGE_AUTH_FN = self._auth


class QueueResultInItsGroup(Authed):
    """10"""

    def rep(self):
        return {"at": "2026-12-09T03:00:00", "rows": [qrow(1, "needs_you"), qrow(3, "fake", act=True),
                                                      qrow(4, "stalled", act=True)],
                "normal": [], "delayed": [], "grab_loops": []}

    def test_the_flash_sits_in_the_open_group(self):
        h = S.render_queue(self.rep(), "report only", "cmd", libs=LIBS, note="Removed Film 4 from the queue.",
                           q={"open": "stalled"})
        self.assertEqual(h.count("id=msg"), 1)
        grp = h.split("id='q-stalled'", 1)[1].split("</section>", 1)[0]
        self.assertIn("Removed Film 4 from the queue.", grp)
        self.assertIn("<details open>", h.split("id='q-stalled'", 1)[1][:200])
        # the rows' way back opens their own group, so the next result lands there too
        self.assertIn("name=back value='/queue?open=stalled#", h.split("id='q-stalled'", 1)[1])
        self.assertIn("name=back value='/queue?open=fake#", h.split("id='q-fake'", 1)[1])
        for b in re.findall(r"name=back value='([^']+)'", h):
            self.assertEqual(S.act_back(S.html.unescape(b)), S.html.unescape(b))

    def test_no_open_group_keeps_the_flash_at_the_top(self):
        h = S.render_queue(self.rep(), "report only", "cmd", libs=LIBS, note="Done.", q={})
        self.assertEqual(h.count("id=msg"), 1)
        self.assertLess(h.index("id=msg"), h.index("id='q-needs_you'"))
        h = S.render_queue(self.rep(), "report only", "cmd", libs=LIBS, err="Refused.", q={"open": "unpacking"})
        self.assertLess(h.index("id=msg"), h.index("id='q-needs_you'"))

    def test_landing_still_goes_to_the_group(self):
        back = "/queue?open=stalled#r-q-radarr-D4"
        self.assertEqual(S.queue_remove_landing(back, S.flash_to(back, "msg", "Removed")),
                         "/queue?open=stalled&msg=Removed#q-stalled")


class UnmatchedDownload(Authed):
    """17"""

    def test_queue_row_and_buttons_use_the_release(self):
        r = qrow(7, "needs_you", title="", release="Made.Up.Thing.2001.2160p.UHD-<GRP>")
        self.assertEqual(S.queue_name(r), "Made.Up.Thing.2001.2160p.UHD-<GRP>")
        self.assertEqual(S.queue_name(dict(r, release="")), "Unmatched download")
        self.assertEqual(S.queue_name(dict(r, title="?")), "Made.Up.Thing.2001.2160p.UHD-<GRP>")
        h = S.render_queue({"at": "2026-12-09T03:00:00", "rows": [r], "normal": [], "delayed": [], "grab_loops": []},
                           "report only", "cmd", libs=LIBS)
        row = h.split("id='" + S.queue_row_id(r) + "'", 1)[1].split("</tr>", 1)[0]
        self.assertIn("couldn't match it to a title", row)
        self.assertIn("&lt;GRP&gt;", row)
        self.assertNotIn("<GRP>", row)
        self.assertNotIn(">?<", row)
        acts = S.queue_acts(r, LIBS)
        self.assertTrue(acts)
        self.assertTrue(all(a["title"] == "Made.Up.Thing.2001.2160p.UHD-<GRP>" for a in acts))

    def test_no_import_button_without_a_title_to_import_it_as(self):
        # Import… imports as the title Radarr/Sonarr matched: with none it could only refuse
        r = qrow(7, "needs_you", protocol="torrent", downloadId="ABC", title="", release="Made.Up.Thing.2001-GRP")
        dos = [a["do"] for a in S.queue_acts(dict(r, movieId=5), LIBS)]
        self.assertIn("import", dos)
        r["movieId"] = None
        self.assertEqual(S.queue_acts(r, LIBS), [])
        h = text(S.render_queue({"at": "2026-12-09T03:00:00", "rows": [r], "normal": [], "delayed": [], "grab_loops": []},
                                "report only", "cmd", import_cmd=lambda *a: "import-as CMD", libs=LIBS))
        self.assertIn("Queue → Manual Import", h)            # the row says where instead
        self.assertNotIn("import-as CMD", h)                 # and the command would need its title too

    def test_to_fix_row_named_by_its_release(self):
        i = {"area": "queue", "what": "?", "acts": [{"release": "Made.Up.Thing.2001.UHD-GRP"}]}
        self.assertEqual(S.fix_named(i)["what"], "Made.Up.Thing.2001.UHD-GRP")
        self.assertEqual(S.fix_named(dict(i, acts=[]))["what"], "Unmatched download")
        other = {"area": "loops", "what": "?"}
        self.assertIs(S.fix_named(other), other)


class Counts(unittest.TestCase):
    """14"""

    def test_upgrade_report_count_said_apart_from_to_fix(self):
        j = {"summary": "UPGRADE REPORT: 163 title(s) looping or downgraded, 4 new", "rc": 0}
        area = "loops"
        note = S.report_todo_note("upgrade-report", "findings", j, {area: 116})
        self.assertIn("163 flagged in all", note)
        self.assertIn("116 still to do on To fix", note)
        self.assertEqual(S.report_todo_note("upgrade-report", "findings", j, {area: 163}), "")
        self.assertEqual(S.report_todo_note("audit", "findings", j, {area: 1}), "")
        self.assertIn("None still to do on To fix", S.report_todo_note("upgrade-report", "findings", j, {}))

    def test_upgrades_lead_counts_imports_then_upgrades(self):
        import test_r112_d_pages as D
        rep = D.report(3)
        insts = rep["instances"]
        imp = sum(S._int(r.get("imports")) for r in insts.values())
        up = sum(S._int((r.get("counts") or {}).get("up")) for r in insts.values())
        h = text(S.upgrades_summary_html(rep, insts, 0))
        if imp > up:
            self.assertIn(f"{imp:,} imports, {up:,} of them upgrades", h)
        else:
            self.assertIn(f"{up:,} upgrade", h)


class ReviewAllSaysBrokenNow(Authed):
    """14: the Problems tab counts Broken now's rows; Review all counts To fix's own cards, and says so"""

    def test_review_all_names_broken_now(self):
        import test_e3_lists as E3
        rows = [E3.it("queue", str(k), f"Download {k}") for k in range(5)]
        h = S.render_fix(rows, tab="problems", libs=E3.LIBS,
                         broken={"red": ["<li class='bad'>An app is down</li>"], "amber": [], "split": (1, 5)})
        t = text(h)
        self.assertIn("Review all 5 one by one", t)
        self.assertIn("Broken now (1) above isn't in the cards", t)
        h = S.render_fix(rows, tab="problems", libs=E3.LIBS)
        self.assertNotIn("isn't in the cards", text(h))


class UnmatchedInToFix(Authed):
    """17: the To fix row of a download Radarr couldn't match shows its release name"""

    def test_row_named(self):
        import test_e3_lists as E3
        rows = [E3.it("queue", "x", "?", acts=[{"release": "Made.Up.Thing.2001.UHD-GRP", "do": "queue-remove",
                                                "instance": "radarr", "label": "Remove…"}])]
        t = text(S.render_fix(rows, tab="problems", libs=E3.LIBS))
        self.assertIn("Made.Up.Thing.2001.UHD-GRP", t)


class UnstageDigest(LE.Pages):
    """11"""

    def test_forms_carry_the_digest_and_a_moved_list_is_refused(self):
        self.svc.stage({"kind": "score", "instance": "radarr", "key": "av1", "value": "-750"})
        self.svc.stage({"kind": "score", "instance": "sonarr", "key": "megusta", "value": "900"})
        edits = self.svc.pending_edits()
        h = self.req("GET", "/ladder?lib=sonarr")[1].decode()
        fs = LE.forms(h, "/changes/remove")
        self.assertEqual(len(fs), 2)
        for f in fs:
            i = int(re.search(r"name='index' value='(\d+)'", f).group(1))
            self.assertIn(f"name='digest' value='{S.edit_digest(edits[i])}'", f)
        h = self.req("GET", "/changes")[1].decode()
        self.assertIn(f"name='digest' value='{S.edit_digest(edits[1])}'", h)
        # the list changes in another tab: index 1 now names another change
        old = S.edit_digest(edits[1])
        self.svc.unstage(0)
        self.svc.stage({"kind": "score", "instance": "radarr", "key": "av1", "value": "-500"})
        code, _, r = self.post("/changes/remove", {"index": "1", "digest": old})
        self.assertEqual(code, 303)
        self.assertIn("error=", r.getheader("Location"))
        self.assertIn("The staged list changed", self.req("GET", r.getheader("Location"))[1].decode())
        self.assertEqual(len(self.svc.pending_edits()), 2)
        # a junk digest is refused the same way, nothing unstaged
        code, _, r = self.post("/changes/remove", {"index": "0", "digest": "<x>"})
        self.assertIn("error=", r.getheader("Location"))
        self.assertEqual(len(self.svc.pending_edits()), 2)
        # the right digest unstages that change
        cur = self.svc.pending_edits()
        code, _, r = self.post("/changes/remove", {"index": "0", "digest": S.edit_digest(cur[0])})
        self.assertNotIn("error=", r.getheader("Location"))
        self.assertEqual(self.svc.pending_edits(), cur[1:])
        # an old form without a digest still unstages by index
        code, _, r = self.post("/changes/remove", {"index": "0"})
        self.assertNotIn("error=", r.getheader("Location"))
        self.assertEqual(self.svc.pending_edits(), [])

    def test_unstage_in_place(self):
        # 1.1.2 (decision 5): with script, Unstage answers JSON: the index taken off and how many are left; a list that
        # changed since is refused with the same words as the form, and nothing is unstaged
        import json
        self.svc.stage({"kind": "score", "instance": "radarr", "key": "av1", "value": "-750"})
        self.svc.stage({"kind": "score", "instance": "sonarr", "key": "megusta", "value": "900"})
        edits = self.svc.pending_edits()
        h = self.req("GET", "/changes")[1].decode()
        fs = LE.forms(h, "/changes/remove")
        self.assertEqual(len(fs), 2)
        self.assertTrue(all("data-inplace" in f for f in fs), fs)       # Changes' Unstage goes in place
        lad = LE.forms(self.req("GET", "/ladder?lib=sonarr")[1].decode(), "/changes/remove")
        self.assertTrue(lad and not any("data-inplace" in f for f in lad))   # the Ladder's own script opts in
        stale = S.edit_digest(edits[1])
        code, body, _ = self.post("/changes/remove", {"index": "0", "digest": S.edit_digest(edits[0])}, script=True)
        a = json.loads(body)
        self.assertEqual(code, 200, a)
        self.assertTrue(a["ok"])
        self.assertEqual((a["unstaged"], a["staged"]), (0, 1))
        self.assertIn("1 change left", a["message"])
        self.assertEqual(self.svc.pending_edits(), edits[1:])
        # the page still says index 1 for the second change; the server's list moved: refused, nothing unstaged
        code, body, _ = self.post("/changes/remove", {"index": "1", "digest": stale}, script=True)
        a = json.loads(body)
        self.assertEqual(code, 400)
        self.assertFalse(a["ok"])
        self.assertEqual(a["error"], S.UNSTAGE_MOVED)
        self.assertEqual(len(self.svc.pending_edits()), 1)
        # script never unstages by index alone (the form's old shape): refused before the handler, nothing unstaged
        code, _, _ = self.post("/changes/remove", {"index": "0"}, script=True)
        self.assertEqual(code, 403)
        code, _, _ = self.post("/changes/remove", {"index": "0", "digest": stale, "confirmed": "1"}, script=True)
        self.assertEqual(code, 403)
        self.assertEqual(len(self.svc.pending_edits()), 1)
        # the page's renumbered form (index 0, its own digest) unstages the last one
        code, body, _ = self.post("/changes/remove", {"index": "0", "digest": stale}, script=True)
        self.assertEqual((json.loads(body)["unstaged"], json.loads(body)["staged"]), (0, 0))
        self.assertEqual(self.svc.pending_edits(), [])

    def test_unstage_script_hook(self):
        # the in-place code: Changes' route, its refusal on the row, the counts and the hook the Ladder can call
        src = _testenv.read(os.path.join(os.path.dirname(HERE), "ui", "js", "lib", "dialog-inplace.mjs"))
        self.assertIn('export const UNSTAGE = "/changes/remove";', src)
        self.assertIn("export async function unstageInPlace(form, button = null)", src)
        self.assertIn("export function afterUnstage(form, a)", src)
        self.assertIn("refuseUnstage(form, a.error)", src)
        self.assertIn("window.scrollTo(window.scrollX, y)", src)

    def test_a_script_post_only_with_its_digest(self):
        # 1.1.2 (the owner's decision 5 of 2026-12-21): Unstage joins JS_POSTS, always with the change's digest
        self.assertIn("/changes/remove", S.JS_POSTS)
        self.assertEqual(S.UNSTAGE_POST, "/changes/remove")
        dg = "0123456789ab"
        self.assertEqual(S.script_form_refusal(S.UNSTAGE_POST, {"index": "0", "digest": dg}), "")
        self.assertEqual(S.script_form_refusal(S.UNSTAGE_POST, {"index": "3", "digest": dg, "back": "ladder",
                                                                "lib": "sonarr"}), "")
        for bad in ({"index": "0"}, {"index": "0", "digest": "<x>"}, {"index": "x", "digest": dg},
                    {"index": "0", "digest": dg, "confirmed": "1"}, {"index": "0", "digest": dg, "back": "/fix"},
                    {"index": "0", "digest": dg, "lib": "../x"}):
            self.assertTrue(S.script_form_refusal(S.UNSTAGE_POST, bad), bad)


if __name__ == "__main__":
    unittest.main()
