"""1.1.3 (A6): Prowlarr writes its own value of Reject Blocklisted Torrent Hashes into its indexers on every sync, so a
fix pressed here doesn't last on them. The Apps finding says where Prowlarr's switch is; a fix a newer Apps check finds
at its old value again says who set it back and has no Undo; Recommended setup stops saying "applied"; Keep it fixed
isn't offered for it and warns. Prowlarr is named only for indexers that come from it. Offline fakes only.
Run: python3 -m unittest discover -s tests -v"""
import datetime, json, os, shutil, sys, tempfile, time, unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.dirname(HERE))
import _testenv  # noqa: E402,F401  each test starts clean (tests/_testenv.py)
import arrtool as T  # noqa: E402
import service as S  # noqa: E402
import test_apply_to_all as AA  # noqa: E402
import test_recommended_setup as RS  # noqa: E402
import test_adversarial as RV  # noqa: E402

FIELD = T.REJECT_BLOCKLISTED_FIELD
LIBS = {"rad": {"app": "radarr", "mode": "tiered"}, "ro": {"app": "radarr", "mode": "protect"}}
NOW = datetime.datetime(2026, 12, 15, 12, 0)
PRESS = "2026-12-15T09:00:00"


def finding(prowlarr="all", ids=(3, 4)):
    ref = {"indexers": list(ids)}
    if prowlarr:
        ref["prowlarr"] = prowlarr
    return T.finding("warn", "indexer-blocklist", "off on 2", T.reject_blocklisted_fix(bool(prowlarr), prowlarr != "all"),
                     ref=ref)


def fleet(at="2026-12-15T10:00:00", libs=("rad",), prowlarr="all", findings=None):
    return {"at": at, "unreachable": [], "instances": {n: {
        "app": "radarr", "version": "5.1", "ui": f"http://{n}:1", "protected": n == "ro", "health": [],
        "findings": [finding(prowlarr)] if findings is None else findings} for n in libs}}


class Svc(RS.Svc):
    """Recommended setup's fake with a journal of its own and the real fix_recent"""
    def __init__(self, tmp, rep, libs=("rad",)):
        super().__init__(tmp)
        self.cfg["instances"] = {n: dict(LIBS[n]) for n in libs}
        self.reports = {"fleet": rep}
        os.makedirs(os.path.join(tmp, "journals"), exist_ok=True)

    def journal(self, before, after, at=PRESS, ids=(3, 4), do="indexer-reject-blocklisted", inst="rad"):
        with open(os.path.join(self.state_dir, "journals", "actions-20261215.jsonl"), "a") as fh:
            for i in ids:
                fh.write(json.dumps({"at": at, "phase": "ok", "what": f"{inst}: ix {i}", "fix": {
                    "do": do, "instance": inst, "target": i, "field": "x", "before": before, "after": after}}) + "\n")

    def fix_recent(self, days=7):
        return S.Service.fix_recent(self, days)


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.tmp, True)


class Finding(RV.Base):
    """arrtool's own finding, from an arr's indexers"""
    def lint(self, *names):
        ixs = [{"id": i, "name": n, "protocol": "torrent", "enableRss": True, "fields": [{"name": FIELD, "value": False}]}
               for i, n in enumerate(names, 1)]

        self.sonarr.indexers = ixs
        out = T.lint_instance(self.model, "sonarr", "sonarr", self.sonarr, time.time())
        return [f for f in out[0] if f["check"] == "indexer-blocklist"][0]

    def test_says_where_prowlarrs_switch_is(self):
        f = self.lint("A (Prowlarr)", "B (Prowlarr)")
        self.assertEqual(f["ref"], {"indexers": [1, 2], "prowlarr": "all"})
        self.assertIn("Prowlarr sets this on every sync", f["fix"])
        self.assertIn("Settings → Apps → the app (Show Advanced)", f["fix"])
        self.assertIn("Sync Reject Blocklisted Torrent Hashes While Grabbing", f["fix"])
        self.assertNotIn("keeps it on", f["fix"])

    def test_only_for_indexers_from_prowlarr(self):
        f = self.lint("Own")
        self.assertNotIn("Prowlarr", f["fix"])
        self.assertNotIn("prowlarr", f["ref"])
        f = self.lint("A (Prowlarr)", "Own")
        self.assertEqual(f["ref"]["prowlarr"], "some")
        self.assertIn("isn't from Prowlarr: Settings → Indexers", f["fix"])


class SetBack(Base):
    def test_a_fix_found_again_has_no_undo_and_says_who(self):
        svc = Svc(self.tmp, fleet())
        svc.journal(False, True)
        rows = svc.fix_recent()
        self.assertEqual([r["undo"] for r in rows], [None, None])
        self.assertEqual(rows[0]["why"], "nothing to undo: Prowlarr's sync set it back")
        html = S.render_fix_recent(rows)
        self.assertIn("Prowlarr&#x27;s sync set it back", html)
        self.assertNotIn("Undo is per indexer", html)

    def test_not_when_the_check_is_older_or_found_nothing(self):
        for rep in (fleet(at="2026-12-15T08:00:00"), fleet(findings=[]), None, {"at": 5, "instances": []}):
            svc = Svc(tempfile.mkdtemp(dir=self.tmp), rep)
            svc.journal(False, True)
            self.assertTrue(all(isinstance(r["undo"], dict) for r in svc.fix_recent()), rep)

    def test_only_the_indexers_found_again(self):
        svc = Svc(self.tmp, fleet(findings=[finding(ids=(3,))]))
        svc.journal(False, True)
        self.assertEqual(sorted((r["undo"] or {}).get("target", "") for r in svc.fix_recent()), ["", "4"])

    def test_prowlarr_is_named_only_when_all_come_from_it(self):
        for p in ("some", None):
            svc = Svc(tempfile.mkdtemp(dir=self.tmp), fleet(prowlarr=p))
            svc.journal(False, True)
            self.assertEqual(svc.fix_recent()[0]["why"], "nothing to undo: something set it back")

    def test_an_undo_is_not_called_set_back(self):
        svc = Svc(self.tmp, fleet())
        svc.journal(True, False)                       # the owner put it off again: the check finds it off, as asked
        self.assertTrue(all(isinstance(r["undo"], dict) for r in svc.fix_recent()))

    def test_another_setting_and_another_value(self):
        f = T.finding("warn", "propers", "P", "x", ref={"value": "doNotUpgrade"})
        svc = Svc(self.tmp, fleet(findings=[f]))
        svc.journal("preferAndUpgrade", "doNotPrefer", ids=("",), do="mm-propers")
        self.assertIsInstance(svc.fix_recent()[0]["undo"], dict)            # a third value: the old one can still go back
        f["ref"]["value"] = "preferAndUpgrade"
        self.assertEqual(svc.fix_recent()[0]["back"], "something")

    def test_undo_all_goes_with_the_last_undo(self):
        svc = Svc(self.tmp, fleet())
        svc.journal(False, True)
        S.apps_press_save(svc, {"id": "a" * 16, "kind": "indexer-reject-blocklisted", "do": "indexer-reject-blocklisted",
                                "label": "Turn it on", "start": PRESS, "end": PRESS, "ok": ["rad"], "undo": True})
        since = "2026-12-14"
        box = S.apps_bulk_box([], None, S.apps_presses_open(svc, since), NOW)
        self.assertNotIn(S.APPS_BULK_UNDO_ALL, box)
        self.assertIn("Nothing to undo: Prowlarr&#x27;s sync set it back", box)
        svc.reports["fleet"] = fleet(findings=[])
        self.assertIn(S.APPS_BULK_UNDO_ALL, S.apps_bulk_box([], None, S.apps_presses_open(svc, since), NOW))
        svc.journal(True, False, at="2026-12-15T11:00:00")                  # undone one by one: not listed
        self.assertEqual(S.apps_presses_open(svc, since), [])


class Pages(Base):
    def test_the_apps_row(self):
        svc = Svc(self.tmp, fleet())
        svc.journal(False, True)
        libs = {n: dict(v) for n, v in LIBS.items()}
        row = S.fleet_rows("arr", "rad", [finding()], "", "radarr", libs, recent=svc.fix_recent())[0]
        self.assertIn("Prowlarr's sync set it back", row["note"])
        self.assertNotIn("link", row)                                       # Keep it fixed would fight Prowlarr
        self.assertNotIn("note", S.fleet_rows("arr", "rad", [finding()], "", "radarr", libs)[0])
        own = S.fleet_rows("arr", "rad", [finding(None)], "", "radarr", libs)[0]
        self.assertEqual(own["link"][1], "Keep it fixed")
        self.assertNotIn("link", S.fleet_rows("arr", "ro", [finding(None)], "", "radarr", libs)[0])   # Read only

    def test_the_confirm_warns(self):
        f = {"do": "indexer-reject-blocklisted", "instance": "rad", "target": "3"}
        row = {"name": "A (Prowlarr)", "setting": "Reject", "before": False, "after": True}
        warn = S._e(S.PROWLARR_REJECT_WARN)
        self.assertIn(warn, S.confirm_flat(S.fix_confirm_text(f, {"rows": [row]})))
        self.assertNotIn(warn, S.confirm_flat(S.fix_confirm_text(f, {"rows": [dict(row, name="Own")]})))
        p = {"do": f["do"], "label": "Turn it on", "kind": f["do"],
             "libs": [{"lib": "rad", "ro": False, "rows": [row], "set": False, "error": ""}]}
        self.assertIn(warn, S.confirm_flat(S.apps_bulk_confirm(p)[0]))

    def test_recommended_setup_ends_applied(self):
        svc = Svc(self.tmp, fleet(at="2026-12-15T08:00:00"))
        svc.journal(False, True)
        rec = [r for r in S.recommendations(svc) if r["kind"] == "apps"][0]
        S.decisions_record(self.tmp, [{"id": rec["id"], "state": "accepted", "fp": rec["fp"], "what": "x"}],
                           datetime.datetime(2026, 12, 15, 9, 0))
        led = S.decisions_read(self.tmp)[0]

        def page():
            return S.render_recommended(S.recommendations(svc), led, now=NOW)
        self.assertIn(">applied<", page())                                  # the check hasn't run since
        self.assertEqual([r for r in S.recommend_open(svc) if r["kind"] == "apps"], [])
        svc.reports["fleet"] = fleet()                                      # it ran after, and still finds it
        h = page()
        self.assertNotIn(">applied<", h)
        self.assertIn("Prowlarr&#x27;s sync set it back", h)
        got = [r for r in S.recommend_open(svc) if r["kind"] == "apps"]
        self.assertEqual([r["ticked"] for r in got], [False])               # not ticked: it wouldn't hold

    def test_keep_it_fixed_warns(self):
        def h(name, down=()):
            row = {"switch": "reject_blocklisted", "library": "rad", "id": 3, "name": name, "before": False, "after": True,
                   "state": "left", "why": "w"}
            return S.render_keep_fixed({"switches": {"keep_fixed.reject_blocklisted": True}, "keep_fixed": {"switches": {
                "reject_blocklisted": {"rows": [row], "stood_down": list(down)}}}})
        self.assertIn(S._e(T.PROWLARR_REJECT_FIX), h("A (Prowlarr)", ["rad"]))
        self.assertNotIn("off and on again", h("A (Prowlarr)", ["rad"]))
        self.assertNotIn(S._e(T.PROWLARR_REJECT_FIX), h("Own"))
        self.assertIn("off and on again", h("Own", ["rad"]))
        self.assertIn("Prowlarr sets it back on its next sync", S.KEEP_FIXED_INFO["reject_blocklisted"][1])


if __name__ == "__main__":
    unittest.main()
