"""Apps → Same fix in several libraries ("Apply to all"): one press runs the single fix button's own act once per
library (the same exact-shape gate in arrtool, no new shape), each library re-checked right before its send (already
set: skipped and said), journaled on its own, one library's refusal never stopping the others, one fix kind a press,
at most APPS_BULK_MAX libraries, and Undo all from this press. Offline fakes only.
Run: python3 -m unittest discover -s tests -v"""
import datetime, io, json, os, shutil, subprocess, sys, tempfile, unittest
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.dirname(HERE))
import _testenv  # noqa: E402,F401  each test starts clean (tests/_testenv.py)
import arrtool as T  # noqa: E402
import service as S  # noqa: E402
import test_apps_buttons as AB  # noqa: E402
import test_safe_commands as SC  # noqa: E402

F = T.finding


def fleet(libs=("rad", "tv"), extra=None):
    """a fleet report: Propers flagged in each library, Reject Blocklisted in rad only, a Lidarr and an old copy"""
    ins = {}
    for n in libs:
        ins[n] = {"app": "sonarr" if n.startswith("tv") else "radarr", "version": "5.1", "ui": f"http://{n}:1",
                  "protected": n == "rad", "health": [],
                  "findings": [F("warn", "propers", "Propers", "x", ref={"value": "preferAndUpgrade"})]}
    if "rad" in ins:
        ins["rad"]["findings"].append(F("warn", "indexer-blocklist", "off on 2", "x", ref={"indexers": [3, 4]}))
    ins["lid"] = {"app": "lidarr", "read_only": True, "findings": [F("warn", "propers", "P", "x")], "health": []}
    ins["_archive-old"] = {"app": "radarr", "findings": [F("warn", "propers", "P", "x")], "health": []}
    ins.update(extra or {})
    return {"at": "2026-12-15T10:00:00", "instances": ins, "unreachable": []}


LIBS = {"rad": {"app": "radarr", "mode": "protect"}, "tv": {"app": "sonarr", "mode": "tiered"},
        "lid": {"app": "lidarr", "mode": "protect"}, "_archive-old": {"app": "radarr", "mode": "protect",
                                                                      "archived": True}}


class Groups(unittest.TestCase):
    def test_kinds_and_libraries(self):
        gs = {g["kind"]: g for g in S.apps_bulk_groups(fleet(), LIBS)}
        self.assertEqual(sorted(gs), ["indexer-reject-blocklisted", "mm-propers"])
        self.assertEqual([x["lib"] for x in gs["mm-propers"]["libs"]], ["rad", "tv"])     # never Lidarr or an old copy
        self.assertEqual([x["ro"] for x in gs["mm-propers"]["libs"]], [True, False])       # rad is Read only
        self.assertEqual(gs["indexer-reject-blocklisted"]["libs"][0]["acts"],
                         [{"do": "indexer-reject-blocklisted", "instance": "rad", "target": "3,4"}])

    def test_delay_profile_kinds_by_protocol(self):
        rep = fleet(extra={"tv2": {"app": "sonarr", "findings": [F("info", "delay-profile", "d", "x", ref={
            "delay": 4, "protocol": "torrent", "to": "usenet"})], "health": []}})
        rep["instances"]["rad"]["findings"].append(F("info", "delay-profile", "d", "x", ref={
            "delay": 1, "protocol": "usenet", "to": "torrent"}))
        libs = dict(LIBS, tv2={"app": "sonarr", "mode": "protect"})
        kinds = [g["kind"] for g in S.apps_bulk_groups(rep, libs)]
        self.assertIn("delay-protocol:torrent", kinds)
        self.assertIn("delay-protocol:usenet", kinds)

    def test_box_rows_only_for_two_or_more(self):
        S.PAGE_AUTH_FN = lambda: "password"
        self.addCleanup(setattr, S, "PAGE_AUTH_FN", lambda: None)
        html = S.apps_bulk_box(S.apps_bulk_groups(fleet(), LIBS))
        self.assertIn("Propers and Repacks upgrade on their own", html)
        self.assertNotIn("Reject Blocklisted Torrent Hashes is off", html)           # one library: its own button
        self.assertIn("name=lib value='rad' checked", html)
        self.assertIn("rad <span class=mut>Read only</span>", html)
        self.assertIn("Apply to 2 libraries…", html)
        self.assertIn(f"action='{S.APPS_BULK_POST}'", html)
        self.assertEqual(S.apps_bulk_box(S.apps_bulk_groups(fleet(("rad",)), LIBS)), "")

    def test_box_escapes(self):
        rep = fleet(("rad", "tv<b>"))
        libs = dict(LIBS, **{"tv<b>": {"app": "sonarr", "mode": "tiered"}})
        html = S.apps_bulk_box(S.apps_bulk_groups(rep, libs))
        self.assertNotIn("tv<b>", html)
        self.assertIn("tv&lt;b&gt;", html)

    def test_declined_kind_is_not_offered_until_it_changes(self):
        gs = S.apps_bulk_groups(fleet(), LIBS)
        g = next(x for x in gs if x["kind"] == "mm-propers")
        led = {"items": {"apps:mm-propers": {"state": "declined", "fp": g["fp"]}}}
        self.assertEqual(S.apps_bulk_box(gs, led), "")
        # a third library gets it: the inputs changed, so it is offered again
        gs3 = S.apps_bulk_groups(fleet(("rad", "tv", "tv3")), dict(LIBS, tv3={"app": "sonarr", "mode": "tiered"}))
        self.assertIn("Apply to 3 libraries…", S.apps_bulk_box(gs3, led))


class FakeSvc:
    """what apps_bulk_* use of the Service: the fleet report, the libraries, act_preview/act (here the real arrtool
    act against fake apps, through ActFixBase.run_act), the clock and the state folder"""
    def __init__(self, base, rep, libs, state_dir):
        self.base, self.rep, self._libs, self.state_dir = base, rep, libs, state_dir
        self.previews, self.acts, self.refuse, self.queued = [], [], set(), []
        self.cfg = {"instances": dict(libs)}

    def report(self, kind):
        return self.rep if kind == "fleet" else None

    def libs(self):
        return self._libs

    def clock(self):
        return datetime.datetime.now()

    def run_now(self, name):
        self.queued.append(name)
        return "queued"

    def _kw(self, f):
        return {k: f[k] for k in ("do", "instance", "target", "value") if f.get(k)}

    def act_preview(self, f):
        self.previews.append(dict(f))
        try:
            return self.base.run_act(preview=True, **self._kw(f))["preview"], 0
        except T.Abort as e:
            return str(e), 2

    def act(self, f):
        self.acts.append(dict(f))
        if f.get("instance") in self.refuse:
            raise RuntimeError(f"{f['instance']} answered HTTP 500")
        try:
            return self.base.run_act(**self._kw(f))
        except T.Abort as e:
            raise RuntimeError(str(e))

    def fix_recent(self, days=7, cap=60):
        return S.Service.fix_recent(self, days, cap)


class Apply(AB.ActFixBase):
    def setUp(self):
        super().setUp()
        self.tv.records["/config/mediamanagement/1"]["downloadPropersAndRepacks"] = "preferAndUpgrade"
        self.svc = FakeSvc(self, fleet(), {"rad": LIBS["rad"], "tv": LIBS["tv"]}, self.tmp)

    def test_each_librarys_own_gate_and_journal(self):
        res = S.apps_bulk_apply(self.svc, "mm-propers", ["rad", "tv"])
        self.assertTrue(res["ok"], res)
        self.assertEqual([r["outcome"] for r in res["rows"]], ["ok", "ok"])
        # the single button's act, exactly its fields, once per library (no new shape)
        self.assertEqual(self.svc.acts, [{"do": "mm-propers", "instance": "rad"}, {"do": "mm-propers", "instance": "tv"}])
        for app in (self.rad, self.tv):
            self.assertEqual(app.records["/config/mediamanagement/1"]["downloadPropersAndRepacks"], "doNotPrefer")
            self.assertEqual([(m, p) for m, p, _ in app.sent], [("PUT", "/config/mediamanagement/1")])
        rows = self.journal()
        # one journal row set per library: attempt then ok, each naming its own library
        self.assertEqual([(r["phase"], r["fix"]["instance"]) for r in rows if r.get("fix")],
                         [("attempt", "rad"), ("ok", "rad"), ("attempt", "tv"), ("ok", "tv")])
        # the Apps check reads again by itself (the button's re-check, once, from these rows): no second run now
        self.assertEqual(self.svc.queued, [])
        self.assertEqual(res["refs"], [{"scope": "rad", "do": "mm-propers", "item": None},
                                       {"scope": "tv", "do": "mm-propers", "item": None}])
        led, ok = S.decisions_read(self.tmp)
        self.assertTrue(ok)
        self.assertEqual(led["items"]["apps:mm-propers"]["state"], "accepted")

    def test_one_refusal_doesnt_stop_the_others(self):
        self.svc.refuse = {"rad"}
        res = S.apps_bulk_apply(self.svc, "mm-propers", ["rad", "tv"])
        self.assertFalse(res["ok"])
        self.assertEqual([(r["lib"], r["outcome"]) for r in res["rows"]], [("rad", "error"), ("tv", "ok")])
        self.assertIn("HTTP 500", res["rows"][0]["words"])
        self.assertEqual(self.tv.records["/config/mediamanagement/1"]["downloadPropersAndRepacks"], "doNotPrefer")
        self.assertEqual(self.rad.records["/config/mediamanagement/1"]["downloadPropersAndRepacks"], "preferAndUpgrade")
        self.assertIn("1 not done", res["message"])

    def test_already_set_is_skipped_and_said(self):
        self.tv.records["/config/mediamanagement/1"]["downloadPropersAndRepacks"] = "doNotPrefer"
        res = S.apps_bulk_apply(self.svc, "mm-propers", ["rad", "tv"])
        self.assertEqual([(r["lib"], r["outcome"]) for r in res["rows"]], [("rad", "ok"), ("tv", "skipped")])
        self.assertEqual([a["instance"] for a in self.svc.acts], ["rad"])     # re-checked: nothing sent to tv
        self.assertEqual(self.tv.sent, [])
        self.assertIn("1 already set", res["message"])

    def test_indexer_setting_takes_the_reports_ids(self):
        rep = fleet()
        rep["instances"]["tv"]["findings"].append(F("warn", "indexer-blocklist", "x", "x", ref={"indexers": [3]}))
        self.svc.rep = rep
        self.tv.records["/indexer/3"] = AB.indexer(3, "T (Prowlarr)")
        res = S.apps_bulk_apply(self.svc, "indexer-reject-blocklisted", ["rad", "tv"])
        self.assertEqual([r["outcome"] for r in res["rows"]], ["ok", "ok"])
        self.assertEqual(self.svc.acts[0], {"do": "indexer-reject-blocklisted", "instance": "rad", "target": "3,4"})
        for i in (3, 4):
            f = {x["name"]: x["value"] for x in self.rad.records[f"/indexer/{i}"]["fields"]}
            self.assertIs(f[T.REJECT_BLOCKLISTED_FIELD], True)

    def test_cap_and_one_kind(self):
        with self.assertRaises(ValueError):
            S.apps_bulk_apply(self.svc, "mm-propers,indexer-delete", ["rad"])
        with self.assertRaises(ValueError):
            S.apps_bulk_apply(self.svc, "indexer-delete", ["rad"])           # never a Prowlarr or delete button
        with self.assertRaises(ValueError):
            S.apps_bulk_apply(self.svc, "mm-propers", [f"l{i}" for i in range(S.APPS_BULK_MAX + 1)])
        with self.assertRaises(ValueError):
            S.apps_bulk_apply(self.svc, "mm-propers", [])
        with self.assertRaises(ValueError):
            S.apps_bulk_apply(self.svc, "mm-propers", ["rad", "lid"])        # not flagged there (Lidarr: read-only)
        with self.assertRaises(ValueError):
            S.apps_bulk_apply(self.svc, "indexer-reject-blocklisted", ["tv"])    # the report doesn't flag tv
        self.assertEqual(self.svc.acts, [])

    def test_undo_all_from_this_press(self):
        res = S.apps_bulk_apply(self.svc, "mm-propers", ["rad", "tv"])
        pid = res["press"]["id"]
        self.assertTrue(res["press"]["undo"])
        press, acts, left = S.apps_undo_plan(self.svc, pid)
        self.assertEqual(sorted((a["instance"], a["value"]) for a in acts),
                         [("rad", "preferAndUpgrade"), ("tv", "preferAndUpgrade")])
        page = S.confirm_flat(S.apps_undo_all_confirm(press, acts, left))
        self.assertIn("Prefer and Upgrade", page)
        self.svc.acts.clear()
        out = S.apps_undo_all(self.svc, pid)
        self.assertTrue(out["ok"], out)
        self.assertEqual(sorted(a["instance"] for a in self.svc.acts), ["rad", "tv"])
        for app in (self.rad, self.tv):
            self.assertEqual(app.records["/config/mediamanagement/1"]["downloadPropersAndRepacks"], "preferAndUpgrade")
        with self.assertRaises(ValueError):
            S.apps_undo_plan(self.svc, "../../etc")

    def many(self, libs, each):
        """`libs` Radarr libraries with `each` torrent indexers, all flagged"""
        apps = {f"r{i}": AB.FakeApp("radarr", f"r{i}", False, {f"/indexer/{k}": AB.indexer(k, f"X{k}")
                                                               for k in range(1, each + 1)}) for i in range(libs)}
        rep = {"at": "2026-12-15T10:00:00", "unreachable": [], "instances": {n: {
            "app": "radarr", "version": "5.1", "ui": f"http://{n}:1", "health": [], "findings": [
                F("warn", "indexer-blocklist", "x", "x", ref={"indexers": list(range(1, each + 1))})]} for n in apps}}
        self.model.c["instances"] = {n: {"app": "radarr", "mode": "tiered"} for n in apps}
        self.svc = FakeSvc(self, rep, dict(self.model.c["instances"]), self.tmp)
        clients = {n: (a, "radarr", "5.0") for n, a in apps.items()}

        def act(preview=False, **kw):
            out = io.StringIO()
            with mock.patch.object(T, "connect", lambda model, only=None, **k: {n: clients[n] for n in only}), \
                    mock.patch.object(sys, "stdout", out):
                T.cmd_act(self.model, AB.args(preview=preview, **kw))
            return json.loads(out.getvalue().strip().splitlines()[-1])
        self.run_act = act
        return apps

    def on(self, apps):
        return {n: sum(1 for r in a.records.values() if T.fix_get(r, "fields." + T.REJECT_BLOCKLISTED_FIELD)[1])
                for n, a in apps.items()}

    def test_undo_all_covers_a_press_of_more_than_60_changes(self):
        """C14-1: the page lists 60 changes; Undo all read the same list and put back only what was on it"""
        apps = self.many(8, 10)
        res = S.apps_bulk_apply(self.svc, "indexer-reject-blocklisted", list(apps))
        self.assertEqual(set(self.on(apps).values()), {10})
        self.assertEqual(len(self.svc.fix_recent()), 60)                        # the page's list stays short
        press, acts, left = S.apps_undo_plan(self.svc, res["press"]["id"])
        self.assertEqual((len(acts), left), (8, []))
        self.assertTrue(all(len(a["target"].split(",")) <= T.FIX_TARGETS_MAX for a in acts))
        out = S.apps_undo_all(self.svc, press["id"])
        self.assertTrue(out["ok"], out)
        self.assertEqual(set(self.on(apps).values()), {0})

    def test_undo_all_splits_at_the_gates_cap_and_names_what_it_leaves(self):
        apps = self.many(2, 1)
        n = T.FIX_TARGETS_MAX + 5
        res = S.apps_bulk_apply(self.svc, "indexer-reject-blocklisted", list(apps))
        press = res["press"]
        rows = [{"at": press["start"], "do": "indexer-reject-blocklisted", "instance": "r0", "what": f"r0: X{i}", "why": "",
                 "undo": {"do": "indexer-reject-blocklisted", "instance": "r0", "target": str(i), "value": "false"}}
                for i in range(1, n + 1)]
        _p, acts, left = S.apps_undo_plan(self.svc, press["id"], rows)
        self.assertEqual([len(a["target"].split(",")) for a in acts], [T.FIX_TARGETS_MAX, 5])
        self.assertEqual(left, ["r1: nothing of this press can be put back"])
        with mock.patch.object(self.svc, "fix_recent", lambda days=7, cap=60: rows[:1]):
            out = S.apps_undo_all(self.svc, press["id"])
        self.assertEqual([(r["lib"], r["outcome"]) for r in out["rows"]], [("r0", "ok"), ("r1", "skipped")])

    def test_a_refused_indexer_is_named_and_the_press_goes_on(self):
        """C3-1: Radarr tests an enabled indexer before it saves it"""
        apps = self.many(3, 3)
        apps["r0"].fail_test, apps["r1"].fail_test = {2}, {1, 2, 3}
        res = S.apps_bulk_apply(self.svc, "indexer-reject-blocklisted", list(apps))
        self.assertEqual(self.on(apps), {"r0": 2, "r1": 0, "r2": 3})
        self.assertEqual([r["outcome"] for r in res["rows"]], ["part", "error", "ok"])
        self.assertIn("changed. Not changed: X2 (r0 tested it and refused the save", res["rows"][0]["words"])
        self.assertIn("Not changed: X1, X2, X3 (r1 tested it and refused", res["rows"][1]["words"])
        self.assertFalse(res["ok"])
        self.assertIn("1 done only in part", res["message"])
        self.assertEqual(res["press"]["ok"], ["r0", "r2"])
        page = S.render_apps_bulk_result(res)
        self.assertIn("<section id=msg class='warn'", page)
        self.assertIn("Not changed: X2 (r0 tested it and refused the save", page)
        # Undo all: a refused one is named, every other library goes back
        apps["r0"].fail_test = {1}
        out = S.apps_undo_all(self.svc, res["press"]["id"])
        self.assertEqual(self.on(apps), {"r0": 1, "r1": 0, "r2": 0})
        self.assertFalse(out["ok"])
        self.assertIn("put back. Not changed: X1 (r0 tested it and refused the save",
                      {r["lib"]: r["words"] for r in out["rows"]}["r0"])
        # R4-2: done in part is amber both ways; red is only for a library where nothing was done
        self.assertEqual({r["lib"]: r["outcome"] for r in out["rows"]}["r0"], "part")
        for r in (page, S.render_apps_bulk_result(out, undo_done=True)):
            self.assertIn("<span class='pill p-warn'>done in part</span>", r)

    def test_a_refusal_doesnt_stop_the_librarys_other_changes(self):
        """a library with two flagged delay profiles is two acts: the first refused, the second is still sent"""
        rep = fleet(("rad",))
        rep["instances"]["rad"]["findings"] = [F("info", "delay-profile", "d", "x", ref={
            "delay": i, "protocol": "usenet", "to": "torrent"}) for i in (1, 2)]
        self.svc.rep = rep
        self.rad.records["/delayprofile/2"] = dict(self.rad.records["/delayprofile/1"], id=2, tags=[1])
        real = self.svc.act

        def act(f):
            if f["target"] == "1":
                raise RuntimeError(f"Not changed: delay profile 1 (rad {T.SAVE_REFUSED})")
            return real(f)
        with mock.patch.object(self.svc, "act", act):
            res = S.apps_bulk_apply(self.svc, "delay-protocol:torrent", ["rad"])
        self.assertEqual([self.rad.records[f"/delayprofile/{i}"]["preferredProtocol"] for i in (1, 2)],
                         ["usenet", "torrent"])
        self.assertIn("Not changed: delay profile 1", res["rows"][0]["words"])

    def test_a_library_that_failed_part_way_is_in_undo_all(self):
        apps = self.many(2, 3)
        real = apps["r0"]._send

        def send(m, p, d):
            if m == "PUT" and p == "/indexer/2":
                raise RuntimeError("PUT /indexer/2: HTTP 500 oops")
            return real(m, p, d)
        with mock.patch.object(apps["r0"], "_send", send):
            res = S.apps_bulk_apply(self.svc, "indexer-reject-blocklisted", list(apps))
        self.assertEqual(self.on(apps), {"r0": 1, "r1": 3})
        S.apps_undo_all(self.svc, res["press"]["id"])
        self.assertEqual(self.on(apps), {"r0": 0, "r1": 0})

    def test_result_page(self):
        res = S.apps_bulk_apply(self.svc, "mm-propers", ["rad", "tv"])
        S.PAGE_AUTH_FN = lambda: "password"
        self.addCleanup(setattr, S, "PAGE_AUTH_FN", lambda: None)
        html = S.render_apps_bulk_result(res)
        self.assertIn("Propers and Repacks set to Do not Prefer: 2 libraries done", html)
        self.assertIn(S.APPS_BULK_UNDO_ALL, html)
        self.assertIn(f"value='{res['press']['id']}'", html)
        self.assertNotIn("http-equiv=refresh", html)
        self.assertNotIn(S.APPS_BULK_UNDO_ALL, S.render_apps_bulk_result(res, undo_done=True))


class Confirm(unittest.TestCase):
    def test_now_after_with_a_tick_box_per_library(self):
        p = {"kind": "indexer-reject-blocklisted", "do": "indexer-reject-blocklisted", "label": "Turn it on", "libs": [
            {"lib": "rad", "ro": True, "error": "", "set": False, "rows": [
                {"name": "A<x>", "setting": "Reject", "before": False, "after": True},
                {"name": "B", "setting": "Reject", "before": True, "after": True}]},
            {"lib": "tv", "ro": False, "error": "", "set": True, "rows": [
                {"name": "C", "setting": "Reject", "before": True, "after": True}]},
            {"lib": "tv2", "ro": False, "error": "HTTP 401", "set": False, "rows": []}]}
        text, todo = S.apps_bulk_confirm(p)
        flat = S.confirm_flat(text)
        self.assertEqual([x["lib"] for x in todo], ["rad"])
        self.assertIn("Turn on Reject Blocklisted Torrent Hashes in 1 library?", flat)
        self.assertIn("form=bulkf name=lib value='rad' checked", flat)
        self.assertNotIn("value='tv'", flat)                                   # already set: no box
        self.assertIn("already set: skipped", flat)
        self.assertIn("can't be read now: HTTP 401", flat)
        self.assertIn("A&lt;x&gt;", flat)
        self.assertIn("Read only", flat)
        self.assertIn(S.APPS_BULK_UNDO_ALL, flat)
        html = S.render_confirm("Confirm", text, S.APPS_BULK_POST, {"kind": p["kind"]}, "Apply", "/apps",
                                form_id="bulkf", **text.slots)
        self.assertIn("<form id=bulkf class=inline method=post action='/apps/apply-all'>", html)
        self.assertIn("dlg-info", html)                                         # the single button's color


class Page(SC.Page):
    def setup_fleet(self, rep=None):
        self.svc.cfg["instances"] = {"rad": dict(LIBS["rad"]), "tv": dict(LIBS["tv"])}
        with open(os.path.join(self.svc.state_dir, "fleet.json"), "w") as fh:
            json.dump(rep or fleet(), fh)

    def act_fake(self, before="preferAndUpgrade"):
        self.ran = []

        def run(args, timeout, **kw):
            self.ran.append(args)
            inst = next((a.split("=", 1)[1] for a in args if a.startswith("--instance=")), "")
            out = ({"ok": True, "preview": {"title": "Change", "rows": [
                {"id": 1, "name": "Media management", "setting": "Propers and Repacks", "before": before,
                 "after": "doNotPrefer"}]}} if "--preview" in args else {"ok": True, "message": f"{inst}: done"})
            return subprocess.CompletedProcess(args, 0, json.dumps(out) + "\n", "")
        self.svc.act_runner = run

    def test_box_on_apps_confirm_then_run(self):
        self.start()
        ck = self.set_password()
        self.setup_fleet()
        self.act_fake()
        page = self.req("GET", "/apps", ck)[1].decode()
        self.assertIn("Same fix in several libraries", page)
        self.assertIn("Apply to 2 libraries…", page)
        form = [("kind", "mm-propers"), ("lib", "rad"), ("lib", "tv")]
        code, body, h = self.req("POST", S.APPS_BULK_POST, self.html(ck), form)
        if code == 303:                                    # the Working… page: follow it
            body = self.req("GET", h["Location"], ck)[1]
        page = body.decode()
        self.assertIn("Set Propers and Repacks to Do not Prefer in 2 libraries?", page)
        self.assertIn("form=bulkf name=lib value='tv' checked", page)
        self.assertTrue(all("--preview" in a for a in self.ran), self.ran)   # only reads before the confirm
        self.ran.clear()
        code, body, h = self.req("POST", S.APPS_BULK_POST, self.html(ck), [("kind", "mm-propers"), ("lib", "tv"),
                                                                           ("confirmed", "1")])
        if code == 303:
            body = self.req("GET", h["Location"], ck)[1]
        page = body.decode()
        self.assertIn("1 library done", page)
        sent = [a for a in self.ran if "--preview" not in a]
        self.assertEqual([a[-3:] for a in sent], [["act", "--do=mm-propers", "--instance=tv"]])   # unticked rad: not sent

    def test_refusals(self):
        self.start()
        ck = self.set_password()
        self.setup_fleet()
        self.act_fake()
        for form in ([("kind", "indexer-delete"), ("lib", "rad")], [("kind", "mm-propers")],
                     [("kind", "mm-propers"), ("lib", "nope")], [("kind", "mm-propers'"), ("lib", "rad")]):
            code, _, h = self.req("POST", S.APPS_BULK_POST, self.html(ck), form + [("confirmed", "1")])
            self.assertEqual(code, 303, form)
            self.assertIn("error=", h["Location"])
        self.assertEqual(self.ran, [])
        # cross-site and logged out: refused before anything
        self.assertEqual(self.req("POST", S.APPS_BULK_POST, {"Accept": "text/html"} | ck,
                                  [("kind", "mm-propers"), ("lib", "rad")])[0], 403)
        self.assertEqual(self.req("POST", S.APPS_BULK_POST, self.origin, [("kind", "mm-propers")])[0], 401)


class FixedJustNowLeftOut(unittest.TestCase):
    """V4: a library fixed just now (its re-check not run yet) is not offered again by the Same fix box"""
    def test_left_out_until_the_check(self):
        libs = {"rad": LIBS["rad"], "tv": LIBS["tv"]}
        old = S.RECHECK_STATE_FN
        self.addCleanup(setattr, S, "RECHECK_STATE_FN", old)
        S.RECHECK_STATE_FN = lambda job, scope=None, do=None, item=None, row=None: (
            {"state": "checking"} if scope == "rad" and do == "mm-propers" else None)
        g = {x["kind"]: x for x in S.apps_bulk_groups(fleet(), libs)}["mm-propers"]
        self.assertEqual([x["lib"] for x in g["libs"]], ["tv"])
        S.RECHECK_STATE_FN = lambda job, scope=None, do=None, item=None, row=None: (
            {"state": "after"} if scope == "rad" else None)
        g = {x["kind"]: x for x in S.apps_bulk_groups(fleet(), libs)}["mm-propers"]
        self.assertEqual([x["lib"] for x in g["libs"]], ["rad", "tv"])


if __name__ == "__main__":
    unittest.main()
