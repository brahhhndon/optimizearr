"""The decisions ledger (state/decisions.json) and System → Setup → Recommended setup: every recommendation the page
can make, gathered read-only from the reports; pre-ticked (preferences not); one confirm listing every change, each
through its own existing gate; unticked rows recorded as declined and not offered again unless their inputs change;
Check my setup again; the Status link and the Activity log lines. Offline fakes only.
Run: python3 -m unittest discover -s tests -v"""
import copy, datetime, json, os, shutil, subprocess, sys, tempfile, unittest
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.dirname(HERE))
import _testenv  # noqa: E402,F401  each test starts clean (tests/_testenv.py)
import arrtool as T  # noqa: E402
import service as S  # noqa: E402
import test_apply_to_all as AA  # noqa: E402
import test_safe_commands as SC  # noqa: E402

NOW = datetime.datetime(2026, 12, 15, 12, 0)
SCORECARD = {"at": "2026-12-15T10:00:00", "indexers": [
    {"indexer": "Alpha", "priority": 25, "suggest": 10}, {"indexer": "Beta", "priority": 25, "suggest": 25}],
    "indexer_health": {"rows": [{"name": "Alpha", "id": 5, "privacy": "public"},
                                 {"name": "Beta", "id": 6, "privacy": "public"}]}}
SEARCH = {"fix_lanes": {"language": {"targets": 110}, "badfile": {"targets": 26}, "hdr": {"targets": 0}}}
PLEX_CHECK = {"sections": [{"title": "Movies", "type": "movie", "key": "1", "roots": ["/media/movies"]},
                           {"title": "TV <Shows>", "type": "show", "key": "2", "roots": ["/media/tv"]}],
              "instances": {"rad": {"roots": ["/media/movies"]}, "tv": {"roots": ["/media/tv"]}}}


class Svc:
    """what recommendations() and recommend_apply() use of the Service"""
    def __init__(self, tmp, sweep_on=True):
        self.state_dir = tmp
        self.cfg = {"instances": {"rad": dict(AA.LIBS["rad"]), "tv": dict(AA.LIBS["tv"])},
                    "plex": {"url": "http://plex:32400", "sections": ["Movies"]}, "sweep": {}}
        self.svc = {"jobs": {"sweep": {"enabled": sweep_on}}}
        self.reports = {"fleet": AA.fleet(), "scorecard": SCORECARD, "search": SEARCH}
        self.acts, self.saves, self.previews = [], [], []
        self.fail = set()
        with open(os.path.join(tmp, "plex-check.json"), "w") as fh:
            json.dump(PLEX_CHECK, fh)

    def report(self, kind):
        return copy.deepcopy(self.reports.get(kind))

    def libs(self):
        return {n: {"app": c["app"], "mode": c["mode"]} for n, c in self.cfg["instances"].items()}

    def clock(self):
        return NOW

    def run_now(self, name):
        self.ran_now = getattr(self, "ran_now", []) + [name]
        return "queued"

    def recheck_after(self, kind, key, scope=None, item=None, block=None, back=None, delay=None, refs=None):
        self.rechecks = getattr(self, "rechecks", []) + [(kind, key, block)]
        return S.recheck_jobs(kind, key, block=block)

    def act_preview(self, f):
        self.previews.append(dict(f))
        return {"rows": [{"name": "Media management", "before": "preferAndUpgrade", "after": "doNotPrefer"}]}, 0

    def act(self, f):
        self.acts.append(dict(f))
        if f.get("do") in self.fail:
            raise RuntimeError("Prowlarr answered HTTP 500")
        return {"ok": True, "message": "done"}

    def save_config(self, mutate, what):
        new = copy.deepcopy(self.cfg)
        mutate(new)
        self.cfg = new
        self.saves.append(what)
        return "instances-x.json"


class Ledger(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.tmp, True)

    def test_record_read_and_log(self):
        led, ok = S.decisions_read(self.tmp)
        self.assertTrue(ok)
        self.assertEqual(led["items"], {})
        S.decisions_record(self.tmp, [{"id": "apps:mm-propers", "state": "declined", "fp": "abc", "what": "P"},
                                      {"id": "lanes:badfile", "state": "accepted", "fp": "d", "what": "B"}], NOW)
        led, ok = S.decisions_read(self.tmp)
        self.assertEqual(led["items"]["apps:mm-propers"], {"state": "declined", "at": "2026-12-15T12:00:00",
                                                           "fp": "abc", "what": "P"})
        self.assertEqual([x["id"] for x in led["log"]], ["apps:mm-propers", "lanes:badfile"])
        self.assertFalse(S.decision_open(led, "apps:mm-propers", "abc"))
        self.assertTrue(S.decision_open(led, "apps:mm-propers", "changed"))     # its inputs changed: offered again
        self.assertTrue(S.decision_open(led, "lanes:badfile", "d"))
        self.assertTrue(S.decision_pending(led, "lanes:badfile", "d", NOW))
        self.assertFalse(S.decision_pending(led, "lanes:badfile", "d", NOW + datetime.timedelta(days=2)))
        self.assertEqual([x["id"] for x in S.decisions_recent(self.tmp)], ["lanes:badfile", "apps:mm-propers"])
        self.assertEqual([f for f in os.listdir(self.tmp) if "tmp" in f], [])        # written in one step

    def test_refuses_bad_entries_and_never_writes_over_an_unreadable_file(self):
        with self.assertRaises(ValueError):
            S.decisions_record(self.tmp, [{"id": "../x", "state": "declined"}], NOW)
        with self.assertRaises(ValueError):
            S.decisions_record(self.tmp, [{"id": "apps:x", "state": "maybe"}], NOW)
        path = os.path.join(self.tmp, S.DECISIONS_FILE)
        with open(path, "w") as fh:
            fh.write("{not json")
        with self.assertRaises(ValueError):
            S.decisions_record(self.tmp, [{"id": "apps:x", "state": "declined", "fp": "1"}], NOW)
        with open(path) as fh:
            self.assertEqual(fh.read(), "{not json")

    def test_log_is_capped(self):
        for i in range(S.DECISIONS_LOG_KEEP + 5):
            S.decisions_record(self.tmp, [{"id": f"apps:k{i}", "state": "declined", "fp": "1"}], NOW)
        led, _ = S.decisions_read(self.tmp)
        self.assertEqual(len(led["log"]), S.DECISIONS_LOG_KEEP)

    def test_activity_lines(self):
        S.decisions_record(self.tmp, [{"id": "apps:mm-propers", "state": "declined", "fp": "1", "what": "Set <b>"}],
                           NOW)
        html = S.render_decisions_log(S.decisions_recent(self.tmp), S.iso(NOW))
        self.assertIn("Set &lt;b&gt;", html)
        self.assertIn("declined", html)
        self.assertEqual(S.render_decisions_log([]), "")


class Gather(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.svc = Svc(self.tmp)

    def recs(self):
        return {r["id"]: r for r in S.recommendations(self.svc)}

    def test_every_group(self):
        rs = self.recs()
        self.assertEqual(sorted(rs), sorted([
            "apps:indexer-reject-blocklisted", "apps:mm-propers", "indexers:suggested", "lanes:language",
            "lanes:badfile", next(k for k in rs if k.startswith("datefix:plex:")), "notify:targets"]))
        self.assertEqual(rs["lanes:language"]["value"], 10)              # 110 titles waiting
        self.assertEqual(rs["lanes:badfile"]["value"], 5)                # 26
        self.assertTrue(rs["lanes:badfile"]["writer"])
        self.assertEqual(rs["indexers:suggested"]["changes"], ["Alpha: Priority 25 → 10"])
        dfix = next(r for k, r in rs.items() if k.startswith("datefix:"))
        self.assertEqual(dfix["section"], "TV <Shows>")                    # Movies is ticked already
        self.assertEqual(rs["notify:targets"]["kind"], "link")
        self.assertTrue(all(r["ticked"] for r in rs.values() if r["kind"] != "link"))

    def test_preference_unticked_and_a_value_you_set_is_kept(self):
        self.svc.reports["fleet"]["instances"]["tv"]["findings"].append(
            T.finding("info", "episode-title", "always", "x", ref={"value": "always"}))
        self.svc.cfg["sweep"] = {"lanes": {"badfile": 3}}
        rs = self.recs()
        self.assertFalse(rs["apps:mm-episode-title"]["ticked"])
        self.assertTrue(rs["lanes:badfile"]["custom"])                    # the owner's 3 a day: never "corrected"
        self.assertNotIn("lanes:badfile", [r["id"] for r in S.recommend_open(self.svc)])

    def test_priorities_you_may_have_set_are_not_ticked(self):
        """1.2.10 (F15-1): the row was ticked over priorities set by hand"""
        r = self.recs()["indexers:suggested"]
        self.assertEqual((r["ticked"], r["note"]), (True, ""))
        rep = self.svc.reports["scorecard"] = copy.deepcopy(SCORECARD)
        rep["indexers"][0].update(priority=12)
        r = self.recs()["indexers:suggested"]
        self.assertFalse(r["ticked"])
        self.assertIn("you may have chosen their priority: Alpha.", r["note"])
        rep["indexers"][0].update(priority=25)
        for v in ("private", "semiPrivate", None):                              # None: not read is not public
            rep["indexer_health"]["rows"][0]["privacy"] = v
            r = self.recs()["indexers:suggested"]
            self.assertFalse(r["ticked"], v)
            self.assertIn("Not known to be public: Alpha.", r["note"])
        h = S.render_recommended(S.recommendations(self.svc), {}, now=NOW)
        self.assertIn("name=rec value='indexers:suggested'>", h)                 # not checked
        self.assertIn("Not known to be public: Alpha.", h)

    def test_declined_priorities_stay_declined_when_the_numbers_change(self):
        r = self.recs()["indexers:suggested"]
        S.decisions_record(self.tmp, [{"id": r["id"], "state": "declined", "fp": r["fp"], "what": r["title"]}], NOW)
        rep = self.svc.reports["scorecard"] = copy.deepcopy(SCORECARD)
        rep["indexers"][0].update(suggest=14)
        self.assertNotEqual(self.recs()[r["id"]]["fp"], r["fp"])
        self.assertNotIn(r["id"], [x["id"] for x in S.recommend_open(self.svc)])
        led, _ = S.decisions_read(self.tmp)
        self.assertIn(f"name=id value='{r['id']}'", S.render_recommend_declined(S.recommendations(self.svc), led, NOW))

    def test_no_fix_searches_while_the_upgrade_search_is_off(self):
        self.svc.svc = {"jobs": {"sweep": {"enabled": False}}}
        self.assertFalse([k for k in self.recs() if k.startswith("lanes:")])

    def test_declined_stays_declined_until_its_inputs_change(self):
        rs = self.recs()
        S.decisions_record(self.tmp, [{"id": "apps:mm-propers", "state": "declined",
                                       "fp": rs["apps:mm-propers"]["fp"]}], NOW)
        self.assertNotIn("apps:mm-propers", [r["id"] for r in S.recommend_open(self.svc)])
        self.svc.reports["fleet"] = AA.fleet(("rad", "tv", "tv3"))
        self.svc.cfg["instances"]["tv3"] = {"app": "sonarr", "mode": "tiered"}
        self.assertIn("apps:mm-propers", [r["id"] for r in S.recommend_open(self.svc)])

    def test_folder_link_when_no_library_meets_a_folder(self):
        pc = copy.deepcopy(PLEX_CHECK)
        for x in pc["sections"]:
            x["roots"] = ["/elsewhere"]
        with open(os.path.join(self.tmp, "plex-check.json"), "w") as fh:
            json.dump(pc, fh)
        rs = self.recs()
        self.assertEqual(rs["folders:plex"]["kind"], "link")
        self.assertFalse([k for k in rs if k.startswith("datefix:")])

    def test_page(self):
        S.PAGE_AUTH_FN = lambda: "password"
        self.addCleanup(setattr, S, "PAGE_AUTH_FN", lambda: None)
        self.svc.reports["fleet"]["instances"]["tv"]["findings"].append(
            T.finding("info", "episode-title", "always", "x", ref={"value": "always"}))
        led, _ = S.decisions_read(self.tmp)
        html = S.render_recommended(S.recommendations(self.svc), led, now=NOW)
        self.assertIn("name=rec value='apps:mm-propers' checked", html)
        self.assertIn("name=rec value='apps:mm-episode-title'>", html)            # a preference: not ticked
        self.assertIn("name=quiet value='notify:targets'", html)
        self.assertIn("Add TV &lt;Shows&gt; to Plex", html)
        self.assertIn("starts searching on its own", html)
        self.assertIn("<button form=recf class=pri>Apply the ticked…</button>", html)
        self.assertIn("Check my setup again", html)
        for gk, name in S.RECOMMEND_GROUPS:
            if gk != "folders":
                self.assertIn(f"id='rec-{gk}'", html)
        # Check my setup again: what was seen; ?new=1 shows only what's new since
        S.decisions_mark_seen(self.tmp, S.recommend_open(self.svc), NOW)
        led, _ = S.decisions_read(self.tmp)
        self.assertIn("Nothing to recommend that&#x27;s new", S.render_recommended(S.recommendations(self.svc), led, True,
                                                                             now=NOW))


class ApplyRecs(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.svc = Svc(self.tmp)

    def test_each_through_its_gate_and_the_rest_declined(self):
        rs = {r["id"]: r for r in S.recommendations(self.svc)}
        dfix = next(k for k in rs if k.startswith("datefix:"))
        picks = ["apps:mm-propers", "indexers:suggested", "lanes:badfile", dfix, "notify:targets"]
        declined = ["lanes:language", "apps:indexer-reject-blocklisted"]
        tick, dec, left = S.recommend_pick(self.svc, picks, declined)
        self.assertEqual([r["id"] for r in tick], picks[:4])
        self.assertEqual(sorted(r["id"] for r in dec), sorted(declined + ["notify:targets"]))  # a link: noted, never applied
        text, writer = S.recommend_confirm(tick, dec, left)
        self.assertTrue(writer)
        flat = S.confirm_flat(text)
        self.assertIn("Upgrade search → Broken files: off → 5 a day", flat)
        self.assertIn("Alpha: Priority 25 → 10", flat)
        self.assertIn("Fix searches start searching on their own", flat)
        with self.assertRaises(ValueError):
            S.recommend_apply(self.svc, tick, dec)                          # the writer needs the tick box
        self.assertEqual(self.svc.acts, [])
        res = S.recommend_apply(self.svc, tick, dec, understood=True)
        self.assertTrue(res["ok"], res)
        self.assertEqual([a for a in self.svc.acts if a["do"] == "indexer-suggested"],
                         [{"do": "indexer-suggested", "target": "20261215100000"}])
        self.assertEqual([a["instance"] for a in self.svc.acts if a["do"] == "mm-propers"], ["rad", "tv"])
        self.assertEqual(self.svc.cfg["sweep"]["lanes"], {"badfile": 5})
        self.assertEqual(self.svc.cfg["plex"]["sections"], ["Movies", "TV <Shows>"])
        self.assertEqual(len(self.svc.saves), 2)
        # the date fix save re-checks as the Plex card's save does; the Apps check isn't run twice (its re-check)
        self.assertEqual(self.svc.rechecks, [("section", "integration", "plex")])
        self.assertIn("plex-check", S.recheck_jobs("section", "integration", block="plex"))
        self.assertEqual(getattr(self.svc, "ran_now", []), [])
        self.assertEqual({r["scope"] for r in res["refs"]}, {"rad", "tv"})
        led, _ = S.decisions_read(self.tmp)
        self.assertEqual({k: v["state"] for k, v in led["items"].items()},
                         dict({p: "accepted" for p in picks[:4]}, **{p: "declined" for p in declined + ["notify:targets"]}))
        # what was declined isn't offered again; what was accepted shows as applied until the checks catch up
        left_now = [r["id"] for r in S.recommend_open(self.svc)]
        self.assertFalse(set(left_now) & set(declined + ["apps:mm-propers", "indexers:suggested"]))

    def test_one_error_doesnt_stop_the_others(self):
        self.svc.fail = {"indexer-suggested"}
        tick, dec, _ = S.recommend_pick(self.svc, ["indexers:suggested", "apps:mm-propers"], [])
        res = S.recommend_apply(self.svc, tick, dec)
        self.assertFalse(res["ok"])
        self.assertEqual([r["outcome"] for r in res["rows"]], ["error", "ok"])
        led, _ = S.decisions_read(self.tmp)
        self.assertNotIn("indexers:suggested", led["items"])          # not done: offered again
        self.assertIn("HTTP 500", S.render_recommend_result(res))

    def test_done_in_part_is_amber_and_offered_again(self):      # R4-2
        tick, dec, _ = S.recommend_pick(self.svc, ["apps:mm-propers"], [])
        rows = [{"lib": "rad", "outcome": "ok", "words": "changed"}, {"lib": "tv", "outcome": "part", "words": "one refused"}]
        with mock.patch.object(S, "apps_bulk_apply", lambda *a, **k: {"rows": rows, "refs": [], "message": "x."}):
            res = S.recommend_apply(self.svc, tick, dec)
        self.assertEqual((res["ok"], res["rows"][0]["outcome"]), (False, "part"))
        self.assertIn("p-warn'>done in part</span> x. tv: one refused", S.render_recommend_result(res))
        self.assertNotIn("apps:mm-propers", S.decisions_read(self.tmp)[0]["items"])

    def test_a_value_set_since_is_left(self):
        tick, dec, _ = S.recommend_pick(self.svc, ["lanes:badfile"], [])
        self.svc.cfg["sweep"] = {"lanes": {"badfile": 7}}                 # the owner set it after the page was drawn
        res = S.recommend_apply(self.svc, tick, dec, understood=True)
        self.assertEqual(res["rows"][0]["outcome"], "error")
        self.assertEqual(self.svc.cfg["sweep"]["lanes"], {"badfile": 7})

    def test_pick_refuses_odd_ids_and_drops_stale_ones(self):
        with self.assertRaises(ValueError):
            S.recommend_pick(self.svc, ["apps:<x>"], [])
        with self.assertRaises(ValueError):
            S.recommend_pick(self.svc, [f"apps:k{i}" for i in range(S.RECOMMEND_MAX + 1)], [])
        tick, dec, left = S.recommend_pick(self.svc, ["apps:gone"], [])
        self.assertEqual((tick, dec, left), ([], [], ["apps:gone"]))


class DetectedFolders(unittest.TestCase):
    """W1: the Folders the torrent check worked out (folder-detect.json) are offered pre-ticked; a set one never"""
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.svc = Svc(self.tmp)
        self.svc.cfg["qbit"] = {"url": "http://qbit:8080"}
        with open(os.path.join(self.tmp, S.arrtool.FOLDER_DETECT_REPORT), "w") as fh:
            json.dump({"clients": {"qbit": {"save_paths": ["/downloads/movies"],
                                            "proposal": {"/downloads": "/data/torrents"}}}}, fh)

    def test_offered_applied_and_never_over_a_set_one(self):
        rows = S.detected_folder_mappings(self.svc)
        self.assertEqual([(m["block"], m["name"], m["map"]) for m in rows],
                         [("qbit", "qbit", {"/downloads": "/data/torrents"})])
        rec = {r["id"]: r for r in S.recommendations(self.svc)}["folders:qbit"]
        self.assertEqual((rec["kind"], rec["ticked"], rec["writer"]), ("folders", True, False))
        self.assertIn("Folders: /downloads = /data/torrents", rec["changes"])
        tick, dec, _ = S.recommend_pick(self.svc, ["folders:qbit"], [])
        res = S.recommend_apply(self.svc, tick, dec)
        self.assertTrue(res["ok"], res)
        self.assertEqual(self.svc.cfg["qbit"], {"url": "http://qbit:8080", "path_map": {"/downloads": "/data/torrents"}})
        self.assertIn(("section", "integration", "qbit"), self.svc.rechecks)
        # set now: not offered again, and a save over a value set since is refused
        self.assertEqual(S.detected_folder_mappings(self.svc), [])
        with self.assertRaises(ValueError):
            S.folders_mutation("qbit", "qbit", {"/x": "/y"})(copy.deepcopy(self.svc.cfg))

    def test_a_named_server_in_a_list(self):
        self.svc.cfg["qbit"] = [{"url": "http://a"}, {"url": "http://b"}]
        with open(os.path.join(self.tmp, S.arrtool.FOLDER_DETECT_REPORT), "w") as fh:
            json.dump({"clients": {"qbit2": {"proposal": {"/dl": "/data/sb"}}}}, fh)
        rows = S.detected_folder_mappings(self.svc)
        self.assertEqual([(m["block"], m["name"]) for m in rows], [("qbit", "qbit2")])
        rid = S.folder_rec_id(rows[0])
        self.assertTrue(S.DECISION_ID_RX.match(rid), rid)
        c = copy.deepcopy(self.svc.cfg)
        S.folders_mutation("qbit", "qbit2", rows[0]["map"])(c)
        self.assertEqual(c["qbit"][1]["path_map"], {"/dl": "/data/sb"})
        self.assertNotIn("path_map", c["qbit"][0])


class OneNotifyAnswer(unittest.TestCase):
    """W3: Setup's No thanks and Recommended setup's declined notifications row are the same answer"""
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.svc = Svc(self.tmp)
        self.svc.ignored = {}

    def test_either_sets_both(self):
        self.assertFalse(S.notify_declined(self.svc))
        self.assertIn("notify:targets", [r["id"] for r in S.recommendations(self.svc)])
        self.svc.ignored = {S.PHONE_ALERTS_ID: {"until": None}}            # Setup's No thanks
        self.assertTrue(S.notify_declined(self.svc))
        self.assertNotIn("notify:targets", [r["id"] for r in S.recommendations(self.svc)])
        self.svc.ignored = {}
        tick, dec, _ = S.recommend_pick(self.svc, [], ["notify:targets"])     # declined on Recommended setup
        S.recommend_apply(self.svc, tick, dec)
        self.assertTrue(S.notify_declined(self.svc))                        # Setup's step reads as answered
        self.assertFalse(S.notify_declined(type("X", (), {"state_dir": None})()))


class Page(SC.Page):
    def prep(self):
        self.svc.cfg["instances"] = {"rad": dict(AA.LIBS["rad"]), "tv": dict(AA.LIBS["tv"])}
        for name, rep in (("fleet.json", AA.fleet()), ("scorecard.json", SCORECARD)):
            with open(os.path.join(self.svc.state_dir, name), "w") as fh:
                json.dump(rep, fh)

    def test_page_confirm_status_and_activity(self):
        self.start()
        ck = self.set_password()
        self.prep()
        page = self.req("GET", S.RECOMMEND_PATH, ck)[1].decode()
        self.assertIn("aria-current=page>Recommended setup</a>", page)
        self.assertIn("name=rec value='apps:mm-propers' checked", page)
        self.assertIn("Recommended setup →", self.req("GET", "/?stay=1", ck)[1].decode())
        form = [("op", "apply"), ("rec", "apps:mm-propers"), ("shown", "apps:mm-propers"),
                ("shown", "indexers:suggested"), ("quiet", "notify:targets")]
        code, body, _ = self.req("POST", S.RECOMMEND_POST, self.html(ck), form)
        page = body.decode()
        self.assertEqual(code, 200)
        self.assertIn("Apply 1 recommendation (", page)                    # V16: and its changes
        self.assertIn("name='picks' value='apps:mm-propers'", page)
        self.assertIn("name='declined' value='indexers:suggested,notify:targets'", page)
        self.assertNotIn("name=understood", page)                       # no writer turned on: not red
        self.assertEqual(self.ran, [])                                   # the confirm reads only reports
        code, body, h = self.req("POST", S.RECOMMEND_POST, self.html(ck), {
            "op": "apply", "picks": "apps:mm-propers", "declined": "indexers:suggested,notify:targets",
            "confirmed": "1"})
        if code == 303:
            body = self.req("GET", h["Location"], ck)[1]
        self.assertIn("declined", body.decode())
        self.assertTrue(any("--do=mm-propers" in a for a in self.ran), self.ran)
        act = self.req("GET", "/activity", ck)[1].decode()
        self.assertIn("Recommended setup: your decisions", act)
        # declined: gone from the page
        page = self.req("GET", S.RECOMMEND_PATH, ck)[1].decode()
        self.assertNotIn("name=rec value='indexers:suggested'", page)

    def test_check_again_and_refusals(self):
        self.start()
        ck = self.set_password()
        self.prep()
        code, _, h = self.req("POST", S.RECOMMEND_POST, self.html(ck), {"op": "recheck"})
        self.assertEqual(code, 303)
        self.assertTrue(h["Location"].startswith(S.RECOMMEND_PATH + "?new=1"))
        led, _ = S.decisions_read(self.svc.state_dir)
        self.assertIn("apps:mm-propers", led["seen"])
        self.assertIn("Nothing to recommend that&#x27;s new", self.req("GET", h["Location"].split("#")[0], ck)[1].decode())
        for form in ({"op": "apply"}, {"op": "nope"}, {"op": "apply", "rec": "apps:<x>"}):
            code, _, h = self.req("POST", S.RECOMMEND_POST, self.html(ck), form)
            self.assertIn("error=", h["Location"], form)
        self.assertEqual(self.req("POST", S.RECOMMEND_POST, {"Accept": "text/html"} | ck, {"op": "recheck"})[0], 403)

    def test_report_only_refuses_apply_but_not_check_again(self):
        self.start()
        ck = self.set_password()
        self.prep()
        self.svc.cfg["report_only"] = {"enabled": True}
        for path in (S.REMUX_POST, S.APPS_BULK_POST, S.APPS_UNDO_ALL_POST):
            self.assertIn(path, S.REPORT_ONLY_POSTS)
        code, body, _ = self.req("POST", S.RECOMMEND_POST, self.html(ck), {
            "op": "apply", "picks": "apps:mm-propers", "confirmed": "1"})
        self.assertEqual(code, 409)
        self.assertIn("All changes are paused", body.decode())
        self.assertFalse(any("--do=mm-propers" in a for a in self.ran), self.ran)
        code, body, _ = self.req("POST", S.APPS_BULK_POST, self.html(ck), {"confirmed": "1"})
        self.assertEqual(code, 409)
        code, _, h = self.req("POST", S.RECOMMEND_POST, self.html(ck), {"op": "recheck"})
        self.assertEqual(code, 303)
        self.assertTrue(h["Location"].startswith(S.RECOMMEND_PATH + "?new=1"))

    def test_offer_again_exact_shape(self):
        """APPS-2: Offer it again takes exactly op and id, works under Report only and never reaches an app"""
        self.start()
        ck = self.set_password()
        self.prep()
        rid = "apps:mm-propers"
        S.decisions_record(self.svc.state_dir, [{"id": rid, "state": "declined", "fp": "a", "what": "Propers"}],
                           self.svc.clock())
        for bad in ([("op", "offer")], [("op", "offer"), ("id", rid), ("rec", "x")],
                    [("op", "offer"), ("id", rid), ("id", rid)], [("op", "offer"), ("id", "<x>")]):
            _c, _b, h = self.req("POST", S.RECOMMEND_POST, self.html(ck), bad)
            self.assertIn("error=", h["Location"], bad)
        self.assertIn(rid, S.decisions_read(self.svc.state_dir)[0]["items"])
        self.svc.cfg["report_only"] = {"enabled": True}                   # it writes this page's own ledger only
        code, _b, h = self.req("POST", S.RECOMMEND_POST, self.html(ck), [("op", "offer"), ("id", rid)])
        self.assertEqual(code, 303)
        self.assertIn("msg=", h["Location"])
        self.assertNotIn(rid, S.decisions_read(self.svc.state_dir)[0]["items"])
        self.assertEqual(self.ran, [])                                    # nothing reached an app


class No4kLane(unittest.TestCase):
    """V3: no Managed 4K library: the 4K HDR fix search is never recommended (the Schedule grays it)"""
    def test_hdr_lane(self):
        tmp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, tmp, True)
        svc = Svc(tmp)
        svc.reports["search"] = {"fix_lanes": {"language": {"targets": 0}, "badfile": {"targets": 0},
                                               "hdr": {"targets": 9}}}
        self.assertNotIn("lanes:hdr", [r["id"] for r in S.recommendations(svc)])
        svc.cfg["instances"]["uhd"] = {"app": "radarr", "mode": "tiered", "uhd": True}
        self.assertIn("lanes:hdr", [r["id"] for r in S.recommendations(svc)])


if __name__ == "__main__":
    unittest.main()
