"""1.1.3, third live review (alerts), Apps: a download client's findings show and count once, advice fits the library
it is for, and a warning says when it happened. Every name here is made up."""
import datetime
import os
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.dirname(HERE))
import _testenv  # noqa: E402,F401
import arrtool as T  # noqa: E402
import service as S  # noqa: E402

LIBS = {"radarr": {"app": "radarr", "mode": "tiered"}, "radarr-docs": {"app": "radarr", "mode": "protect"},
        "sonarr": {"app": "sonarr", "mode": "tiered"}}
GONE = "left the queue with no import and no failure recorded (removed without a blocklist, or by the client)"


def inst(app="radarr", findings=(), **kw):
    return dict({"app": app, "version": "5", "health": [], "findings": list(findings)}, **kw)


def fleet(instances=None, **kw):
    return S.clean_report("fleet", dict({"at": "2026-12-20T10:00:00", "instances": instances or {
        n: inst(v["app"]) for n, v in LIBS.items()}}, **kw))


def client(**kw):
    return dict({"kind": "qbit", "client": "qBittorrent", "ok": True, "version": "5", "connection": "connected",
                 "queue": 9, "downloading": 9, "stalled": 4}, **kw)


class Cli:
    """an arr answering from a dict of paths ({path: answer})"""
    base = "http://arr:7878/api/v3"

    def __init__(self, answers):
        self.answers = answers

    def get(self, path):
        if path not in self.answers:
            raise RuntimeError("404")
        return self.answers[path]


def lint(answers, app="radarr"):
    model = type("M", (), {"inst": lambda s, n: {}, "d": {}})()
    return T.lint_instance(model, "radarr", app, Cli(answers))[0]


class ClientFindings(unittest.TestCase):
    """APPS-1"""
    def qbit(self, *findings):
        return fleet(download_clients=[client()], qbit={"version": "5", "findings": list(findings)})

    def cap(self, kib=2):
        return T.qbit_lint({"excluded_file_names_enabled": True}, {}, {"up_limit": kib * 1024}, {})

    def test_the_cap_shows_and_is_no_warning(self):
        rep = self.qbit(*self.cap())
        h = S.render_fleet(rep, libs=LIBS)
        self.assertIn("Upload is capped at 2 KiB/s", h)
        self.assertIn("Options → Speed", h)
        self.assertEqual(S.apps_look(rep, LIBS)[0], [])

    def test_a_danger_counts_once_everywhere(self):
        rep = self.qbit(T.finding("danger", "qbit-share-limit", "the global share limit removes torrents with their files",
                                  "Set Stop torrent"), *self.cap())
        probs, bad, _ix = S.apps_look(rep, LIBS)
        self.assertEqual(probs, [("clients", "qBittorrent: 1 problem")])
        self.assertTrue(bad)
        self.assertEqual(S.apps_tally(rep, LIBS)["other"], 1)
        self.assertEqual(S.summary_look(S.fleet_summary(rep))[:2], (probs, True))
        self.assertIn("removes torrents with their files", S.render_fleet(rep, libs=LIBS))

    def test_own_row_and_settings_check_are_one_thing(self):
        w = T.finding("warn", "client-x", "a")
        rep = fleet(download_clients=[client(findings=[w])], qbit={"findings": [T.finding("warn", "qbit-category", "b")]})
        self.assertEqual(S.apps_look(rep, LIBS)[0], [("clients", "qBittorrent: 2 warnings")])

    def test_two_servers_and_no_rows(self):
        f = T.finding("warn", "qbit-category", "qBittorrent two: category 'tv' is shared")
        two = [client(client="qBittorrent one"), client(client="qBittorrent two")]
        self.assertEqual(S.client_sevs(fleet(download_clients=two, qbit={"findings": [f]})), [("qBittorrent two", 0, 1)])
        self.assertEqual(S.client_sevs(fleet(qbit={"findings": [f]})), [("qBittorrent", 0, 1)])
        for bad in (None, [], {"findings": "x"}, {"findings": [1]}):
            self.assertEqual(S.client_sevs(fleet(qbit=bad, download_clients="x")), [])

    def test_old_report_has_the_number_in_its_words(self):
        old = {"sev": "info", "check": "qbit-upload", "msg": "upload is capped at 7 KiB/s: stalls are likely"}
        self.assertEqual(S.upload_cap(self.qbit(old)), 7)
        self.assertEqual(S.upload_cap(self.qbit(*self.cap(3))), 3)
        self.assertIsNone(S.upload_cap(self.qbit()))

    def test_queue_says_it_only_while_torrents_stall(self):
        row = {"instance": "radarr", "downloadId": "A1", "title": "Heat", "movieId": 1, "category": "stalled",
               "protocol": "torrent"}
        rep = {"at": "2026-12-20T10:00:00", "rows": [row], "qbit": {"configured": True, "ok": True}}
        h = S.render_queue(rep, None, "cmd", libs=LIBS, cap=2)
        self.assertIn("upload is capped at 2 KiB/s", h)
        self.assertIn("It may be on purpose", h)
        self.assertIn(f"value='{S.UPLOAD_CAP_ID}2'", h)
        for r, cap in (([row], None), ([dict(row, category="failed")], 2), ([dict(row, protocol="usenet")], 2)):
            self.assertNotIn("upload is capped", S.render_queue(dict(rep, rows=r), None, "cmd", libs=LIBS, cap=cap))

    def test_on_purpose_is_kept_for_that_cap(self):
        rep = self.qbit(*self.cap(2))
        svc = type("Svc", (), {"ignored": {}, "report": lambda s, k: rep})()
        self.assertEqual(S.Service.upload_cap_open(svc), 2)
        svc.ignored = {S.UPLOAD_CAP_ID + "2": "forever"}
        self.assertIsNone(S.Service.upload_cap_open(svc))
        self.assertIn("Mention it again", S.render_fleet(rep, libs=LIBS, noted=svc.ignored))
        svc.ignored = {S.UPLOAD_CAP_ID + "9": "forever"}          # another cap since
        self.assertEqual(S.Service.upload_cap_open(svc), 2)
        self.assertEqual([S.hide_back(b) for b in ("/queue", "/apps#clients", "/queue?x", "/apps")],
                         ["/queue", "/apps#clients", "/fix", "/fix"])
        # a page's own form, never sent by script in place
        self.assertTrue(S.script_form_refusal("/fix/ignore", {"id": S.UPLOAD_CAP_ID + "2", "days": "forever"}))


def delay_answers(torrent_delay, usenet=False):
    d = {"id": 1, "preferredProtocol": "usenet", "enableUsenet": True, "enableTorrent": True, "usenetDelay": 0}
    if torrent_delay is not None:
        d["torrentDelay"] = torrent_delay
    return {"/delayprofile": [d], "/downloadclient": [{"protocol": "torrent", "enable": True}] +
            ([{"protocol": "usenet", "enable": True}] if usenet else [])}


class DelayProfiles(unittest.TestCase):
    """APPS-2 and CHG-8"""
    def groups(self, *delays, **kw):
        ns = list(LIBS)
        rep = fleet({n: inst(LIBS[n]["app"], [f for f in lint(delay_answers(d)) if f["check"] == "delay-profile"], **kw)
                     for n, d in zip(ns, delays)})
        return rep, S.apps_bulk_groups(rep, LIBS)

    def test_no_delay_is_no_fix(self):
        rep, g = self.groups(0, 0, 0)
        self.assertEqual(g, [])
        self.assertIn("No effect now", rep["instances"]["radarr"]["findings"][0]["msg"])
        self.assertEqual(self.recs(rep), [])

    def recs(self, rep):
        svc = type("Svc", (), {"cfg": {}, "report": lambda s, k: rep if k == "fleet" else None, "libs": lambda s: LIBS,
                               "fix_recent": lambda s: [], "state_dir": None, "svc": {}, "ignored": {}})()
        return [r for r in S.recommendations(svc) if r["group"] == "apps"]

    def test_a_real_delay_is_still_recommended(self):
        rep, g = self.groups(0, 90, 30)
        self.assertEqual([(x["kind"], [y["lib"] for y in x["libs"]], x["wait"]) for x in g],
                         [("delay-protocol:torrent", ["radarr-docs", "sonarr"], 90)])
        r = self.recs(rep)
        self.assertTrue(r[0]["ticked"])
        self.assertIn("waits up to 90 minutes", r[0]["reason"])

    def test_an_older_report(self):
        old = {"sev": "info", "check": "delay-profile", "msg": "m", "ref": {"delay": 1, "protocol": "usenet",
                                                                          "to": "torrent"}}
        for prof, kinds in (({"delay": [{"id": 1, "torrent_delay": 0, "usenet_delay": 60}]}, []),
                            ({"delay": [{"id": 1, "torrent_delay": 5}]}, [5]), (None, [None])):
            rep = fleet({"radarr": inst(findings=[old], profiles=prof)})
            self.assertEqual([g.get("wait") for g in S.apps_bulk_groups(rep, LIBS)], kinds)
        r = self.recs(rep)                                 # not known: offered, never ticked, no wait claimed
        self.assertFalse(r[0]["ticked"])
        self.assertNotIn("wait", r[0]["reason"])

    def test_a_usenet_client_is_no_finding(self):
        self.assertEqual([f for f in lint(delay_answers(60, usenet=True)) if f["check"] == "delay-profile"], [])


class MissingSince(unittest.TestCase):
    """APPS-3"""
    def pr(self, missing=("Lime",), **kw):
        return dict({"apps": [{"name": "Films", "syncLevel": "fullSync"}], "sync": [
            {"arr": "radarr", "app": "radarr", "prowlarr_app": "Films", "state": "drift" if missing else "ok",
             "missing": list(missing), "extra": [], "local": [], "priority": []}],
            "findings": [T.finding("warn", "prowlarr-missing", f"radarr lacks {', '.join(missing)} that Prowlarr should "
                                   "sync", "Run Sync App Indexers")] if missing else []}, **kw)

    def test_first_day_then_the_steps(self):
        a = self.pr()
        T.prowlarr_missing_since(a, None, "2026-12-10T08:00:00")
        self.assertEqual(a["missing_since"], {"radarr": {"Lime": "2026-12-10T08:00:00"}})
        self.assertEqual(a["findings"][0]["fix"], "Run Sync App Indexers")
        self.assertTrue(S.fleet_acts("prowlarr", "prowlarr", a["findings"][0]))
        b = self.pr()
        T.prowlarr_missing_since(b, {"at": "2026-12-11T07:00:00", "prowlarr": a}, "2026-12-12T08:00:00")
        f = b["findings"][0]
        self.assertIn("Missing since 2026-12-10", f["msg"])
        self.assertIn("Prowlarr's log", f["fix"])
        self.assertIn("Films", f["fix"])
        self.assertIn("Sync Categories", f["fix"])
        self.assertEqual(S.fleet_acts("prowlarr", "prowlarr", f), [])
        self.assertIn("(since Dec 10", S.render_prowlarr_sync(fleet(prowlarr=b)))

    def test_back_in_step_forgets_and_a_failed_read_keeps(self):
        prev = {"at": "2026-12-11T07:00:00", "prowlarr": {"missing_since": {"radarr": {"Lime": "2026-12-01T00:00:00"}}}}
        ok = self.pr(())
        T.prowlarr_missing_since(ok, prev, "2026-12-12T08:00:00")
        self.assertNotIn("missing_since", ok)
        err = {"error": "not read"}
        T.prowlarr_missing_since(err, prev, "2026-12-12T08:00:00")
        self.assertEqual(err["missing_since"], prev["prowlarr"]["missing_since"])

    def test_an_older_report_starts_at_its_own_time(self):
        b = self.pr()
        T.prowlarr_missing_since(b, {"at": "2026-12-11T07:00:00", "prowlarr": self.pr()}, "2026-12-12T06:00:00")
        self.assertEqual(b["missing_since"]["radarr"]["Lime"], "2026-12-11T07:00:00")
        self.assertNotIn("since", b["findings"][0]["msg"])           # 23 hours

    def test_an_app_prowlarr_never_syncs_is_not_blamed_on_its_syncs(self):
        b = self.pr(apps=[{"name": "Films", "syncLevel": "disabled"}])
        T.prowlarr_missing_since(b, {"at": "2026-12-01T07:00:00", "prowlarr": self.pr()}, "2026-12-12T06:00:00")
        self.assertNotIn("own syncs", b["findings"][0]["msg"])


def ix(name, done, ok, priority=25, grabs=None, prowlarr=None):
    return {"indexer": name, "resolved": done, "success": ok, "median_h": 1, "priority": priority,
            "grabs": grabs or done, "prowlarr": {"grabs": prowlarr} if prowlarr else None}


class Priorities(unittest.TestCase):
    """APPS-4"""
    def test_enough_grabs_and_a_clear_gap(self):
        rows = [ix("good", 400, 88), ix("mid", 400, 60), ix("bad", 200, 30), ix("few", 42, 95)]
        self.assertEqual(T.suggest_priorities(rows), {"good": 10, "mid": 25, "bad": 40})

    def test_within_chance_nothing_moves(self):
        self.assertEqual(T.suggest_priorities([ix("a", 60, 74), ix("b", 60, 66)]), {})
        # the two at the top can't be told apart: one number
        self.assertEqual(T.suggest_priorities([ix("a", 90, 85), ix("b", 90, 80), ix("c", 90, 30)]),
                         {"a": 10, "b": 10, "c": 40})

    def test_an_order_already_right_stays(self):
        self.assertEqual(T.suggest_priorities([ix("a", 400, 88, 12), ix("b", 400, 60, 20), ix("c", 300, 30, 33)]), {})
        self.assertEqual(T.suggest_priorities([ix("a", 400, 88, 30), ix("b", 400, 60, 20)]), {"a": 10, "b": 40})

    def test_counts_far_apart_are_no_guide(self):
        odd = ix("odd", 60, 90, grabs=60, prowlarr=900)
        self.assertEqual(T.priority_no_guide(odd), "counts")
        self.assertNotIn("odd", T.suggest_priorities([odd, ix("a", 400, 60), ix("b", 400, 30)]))
        self.assertEqual(T.priority_no_guide(ix("fine", 60, 90, prowlarr=200)), "")

    def rep(self, *rows):
        return {"at": "2026-12-20T10:00:00", "days": 30, "grabs": 9, "groups": [], "lq_candidates": [], "indexers": list(rows),
                "indexer_health": {"rows": [{"id": i + 1, "name": r["indexer"], "enable": True}
                                            for i, r in enumerate(rows)]}}

    def test_an_older_report_page_and_tool_agree(self):
        rep = self.rep(dict(ix("few", 42, 74), suggest=21), dict(ix("a", 400, 88), suggest=10),
                       dict(ix("odd", 60, 90, prowlarr=900), suggest=12))
        self.assertEqual(S.scorecard_batch_list(rep), ["a"])
        self.assertEqual([n for n, _ in S.scorecard_left_out(rep)], ["few", "odd"])
        h = S.render_scorecard(rep)
        self.assertIn("Prowlarr counts 900 grabs, Radarr and Sonarr recorded 60", h)
        self.assertIn("only decides between releases that score the same", h)
        import json
        import os
        import tempfile
        with tempfile.TemporaryDirectory() as d:
            with open(os.path.join(d, "scorecard.json"), "w") as fh:
                json.dump(rep, fh)
            old, T.state_path = T.state_path, lambda m, *p: os.path.join(d, *p)
            try:
                self.assertEqual([m["name"] for m in T.suggested_priority_moves(None)[1]], ["a"])
            finally:
                T.state_path = old


class GrabLoopDates(unittest.TestCase):
    """APPS-5"""
    NOW = datetime.datetime(2026, 12, 20, 12, 0, tzinfo=datetime.timezone.utc).timestamp()

    def loops(self, recs, **kw):
        old, T.history_since = T.history_since, lambda *a, **k: recs
        try:
            return T.grab_loops(None, "radarr", 7, now_ts=self.NOW, **kw)
        finally:
            T.history_since = old

    @staticmethod
    def grab(dl, day):
        return {"eventType": "grabbed", "downloadId": dl, "movieId": 5, "date": f"2026-12-{day}T10:00:00Z",
                "movie": {"title": "Heat"}, "sourceTitle": dl}

    def test_a_failure_has_its_own_date(self):
        recs = [self.grab(x, 15) for x in "ABC"] + [
            {"eventType": "downloadFailed", "downloadId": x, "movieId": 5, "date": f"2026-12-1{i}T11:00:00Z",
             "data": {"message": "Manually marked as failed"}} for i, x in enumerate("ABC", 6)]
        L = self.loops(recs)["5"]
        self.assertEqual(list(L["last"].values()), ["2026-12-18T11:00:00Z"])

    def test_one_that_just_left_gets_the_checks_time(self):
        gone = {}
        recs = [self.grab(x, 18) for x in "ABC"]
        L = self.loops(recs, left={"A", "B", "C", "D"}, queued=["d"], gone=gone)["5"]
        self.assertEqual(set(gone), {"A", "B", "C"})
        self.assertEqual(L["last"], {GONE: "2026-12-20T12:00:00Z"})
        self.assertEqual(self.loops(recs)["5"]["last"], {})            # no check saw it go: nothing said
        # grabbed again after the last known loss, and gone unseen: that one may be the last
        self.assertEqual(self.loops(recs + [self.grab("E", 19)], gone={"A": "2026-12-18T12:00:00Z"})["5"]["last"], {})

    def test_what_the_last_report_knew(self):
        prev = {"queued_libs": ["radarr"], "queued": [{"instance": "radarr", "downloadId": "aa"},
                                                      {"instance": "sonarr", "downloadId": "bb"}],
                "gone": {"radarr": {"OLD": "2026-12-01T00:00:00Z", "NEW": "2026-12-19T00:00:00Z"}}}
        self.assertEqual(T.queue_gone_load(prev, 7, self.NOW), ({"radarr": {"AA"}}, {"radarr": {
            "NEW": "2026-12-19T00:00:00Z"}}))
        for bad in (None, [], {"queued": 1, "queued_libs": 2, "gone": 3}):
            self.assertEqual(T.queue_gone_load(bad, 7, self.NOW), ({}, {}))

    def words(self, last, together=0, why=GONE):
        x = {"instance": "radarr", "why": [[why, 4]], "together": together}
        if last:
            x["last"] = {why: last}
        now = datetime.datetime(2026, 12, 20, 12, 0)
        c = S.app_recs({}, LIBS, {"grab_loops": [x], "settings": {"grab_loop_days": 7}}, {}, None, now=now)["shown"][0]
        return c, next(w[3] for w in c["warns"] if w[3])

    def test_seen_now_only_for_the_last_day(self):
        c, w = self.words("2026-12-20T09:00:00")
        self.assertTrue(c["now"] and w.startswith("seen now: 4 grabs in radarr"))
        c, w = self.words("2026-12-16T09:00:00")
        self.assertFalse(c["now"])
        self.assertIn("last seen Dec 16 09:00: 4 grabs in radarr", w)
        self.assertIn("goes away by Dec 23", w)
        self.assertIn("seen lately", S.rec_card_html(c))
        c, w = self.words(None)                                  # a report from before 1.1.3
        self.assertEqual((c["now"], c["seen"], w), (False, True, "in the last 7 days: 4 grabs in radarr"))

    def test_one_clear_out_is_said(self):
        self.assertIn("26 downloads left at the same time", self.words("2026-12-19T01:00:00", 26)[1])
        self.assertNotIn("same time", self.words("2026-12-19T01:00:00")[1])


class Tags(unittest.TestCase):
    """APPS-6"""
    @staticmethod
    def f(name, tags, apps):
        return T.finding("warn", "prowlarr-tags", f"{name} is tagged {tags} for some apps, but also syncs to every "
                         f"untagged app: {', '.join(apps)}", "Tag the apps", names=apps)

    def test_one_app_without_a_tag_is_one_row(self):
        rows = S.prowlarr_display_rows({"findings": [self.f("One", "music, video", ["Book Shelf"]),
                                                     self.f("Two", "video", ["Book Shelf"])]})
        self.assertEqual(len(rows), 1)
        self.assertEqual(S.sev_counts(rows)[1], 1)
        self.assertIn("give Book Shelf that same tag", " ".join(rows[0]["steps"]))
        self.assertIn("book-shelf", rows[0]["steps"][0])
        self.assertNotIn("each of those apps", " ".join(rows[0]["steps"]))

    def test_other_apps_are_another_row(self):
        rows = S.prowlarr_display_rows({"findings": [
            self.f("One", "video", ["Book Shelf"]), self.f("Two", "video", ["Book Shelf", "Tunes"]),
            self.f("Three", "music", ["Book Shelf", "Tunes"])]})
        self.assertEqual(len(rows), 2)
        self.assertIn("each of those apps the tag it needs", " ".join(rows[1]["steps"]))


class Propers(unittest.TestCase):
    """1.3.0 (F15-4): Do not Prefer is advised only where a profile in use scores a Repack format above 0"""
    def answers(self, score):
        return {"/config/mediamanagement": {"id": 1, "downloadPropersAndRepacks": "preferAndUpgrade"},
                "/customformat": [{"id": 3, "name": "Repack/Proper"}, {"id": 4, "name": "Other"}],
                "/qualityprofile": [{"id": 7, "name": "P", "formatItems": [{"format": 3, "score": score},
                                                                           {"format": 4, "score": 50}]}]}

    def props(self, answers):
        return [f for f in lint(answers) if f["check"] == "propers"]

    def test_only_a_format_that_scores(self):
        self.assertEqual([self.props(self.answers(n)) for n in (0, -10, None)], [[], [], []])
        self.assertEqual(self.props(self.answers(5))[0]["ref"], {"value": "preferAndUpgrade", "profiles": [7]})

    def test_only_a_profile_in_use(self):
        got = {}
        for k, items in (("used", [{"qualityProfileId": 7}]), ("other", [{"qualityProfileId": 1}]), ("unread", None)):
            got[k] = self.props(self.answers(5))
            T.propers_titles(got[k], items)
        self.assertEqual({k: len(v) for k, v in got.items()}, {"used": 1, "other": 0, "unread": 1})

    def test_profiles_not_read_keep_the_last_warning(self):
        self.assertIn("propers", T.LINT_READS["/qualityprofile"][1])


class Cutoff(unittest.TestCase):
    """APPS-7 and CHG-11"""
    MSG = "profile 'Big': cutoff score 9000 is above the 500 its formats can reach together, so it never stops upgrading"

    def finding(self, **ref):
        return T.finding("warn", "cutoff-score", self.MSG, "Lower it", ref=dict({"profile": 7, "cutoff": 9000, "max": 500},
                                                                                **ref))

    def test_used_warns_unused_is_a_note(self):
        a, b, c = self.finding(), self.finding(), self.finding()
        T.cutoff_titles([a], [{"monitored": True, "qualityProfileId": 7}])
        T.cutoff_titles([b], [{"monitored": True, "qualityProfileId": 1}, {"monitored": False, "qualityProfileId": 7}])
        T.cutoff_titles([c], None)                          # the titles weren't read: still a warning
        self.assertEqual([x["sev"] for x in (a, b, c)], ["warn", "info", "warn"])
        self.assertEqual(a["ref"]["titles"], 1)
        self.assertIn("No monitored title uses this profile", b["msg"])
        self.assertNotIn("never stops", b["msg"])
        ro = {"radarr-docs": LIBS["radarr-docs"]}
        self.assertTrue(S.fleet_acts("arr", "radarr-docs", a, ro))
        self.assertEqual(S.fleet_acts("arr", "radarr-docs", b, ro), [])

    def test_an_older_report(self):
        def sev(**m):
            return fleet({"radarr": inst(findings=[self.finding()], matrix=m)})["instances"]["radarr"]["findings"][0]["sev"]
        self.assertEqual(sev(profile="Small", profile_share=100, titles=60), "info")
        for m in ({"profile": "Big", "profile_share": 100, "titles": 60}, {"profile": "Small", "profile_share": 98,
                                                                         "titles": 60}, {},
                  {"profile": "Small", "profile_share": 100, "titles": 900}):
            self.assertEqual(sev(**m), "warn")

    def test_profiles_says_what_apps_says(self):
        def page(f):
            return S.render_profiles({"at": "2026-12-20T10:00:00", "libraries": [{
                "instance": "radarr-docs", "app": "radarr", "mode": "protect", "protected": True, "want": {},
                "staged": None, "cutoffs": {7: f} if f else {}, "live": {"quality": [
                    {"id": 7, "name": "Big", "allowed": [], "until_score": 9000, "min_score": 0, "min_upgrade": 1}]}}]})
        h = page(self.finding(titles=3))
        self.assertIn("<div class=warn>Its formats reach 500 at most", h)
        self.assertIn("open=radarr-docs#i-radarr-docs", h)
        self.assertIn("No monitored title uses it", page(dict(self.finding(titles=0), sev="info")))
        self.assertNotIn("Its formats reach", page(None))


class ProwlarrFirst(unittest.TestCase):
    """APPS-8"""
    def box(self, back):
        f = T.finding("warn", "indexer-blocklist", "off", "x", ref={"indexers": [1], "prowlarr": "all"})
        rep = fleet({n: inst(LIBS[n]["app"], [f]) for n in LIBS}, prowlarr={
            "ui": "http://prowlarr:9696", "sync": [{"arr": "radarr", "prowlarr_app": "Films"},
                                                   {"arr": "sonarr", "prowlarr_app": "Shows"}]})
        return S.apps_bulk_box(S.apps_bulk_groups(rep, LIBS), None, (), datetime.datetime(2026, 12, 20), back, rep)

    def test_set_back_by_prowlarr_leads_there(self):
        h = self.box({"indexer-reject-blocklisted": {"at": "2026-12-19T10:00:00", "back": S.SET_BACK_PROWLARR}})
        self.assertIn("http://prowlarr:9696/settings/applications", h)
        self.assertIn("Films, Shows", h)
        self.assertLess(h.index("Turn it on in Prowlarr"), h.index("<details class=hmore>"))
        self.assertLess(h.index("<details class=hmore>"), h.index("name=kind"))

    def test_never_set_back_or_by_something_else_keeps_the_button(self):
        for back in ({}, {"indexer-reject-blocklisted": {"at": "2026-12-19T10:00:00", "back": S.SET_BACK_OTHER}}):
            h = self.box(back)
            self.assertNotIn("<details class=hmore>", h)
            self.assertIn("name=kind", h)


if __name__ == "__main__":
    unittest.main()
