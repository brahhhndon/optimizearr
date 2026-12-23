"""1.0.9 (backlog item 9): Apps → Recommendations. Other tools that do one of Optimizearr's jobs, recognized from local
data only (each arr's connections in the arr-settings snapshot, Look for apps' folders and addresses, the warnings the
queue and Check for edits already wrote) against a curated list; each card says what it is, the warnings it can
cause, what turning it off changes and how (in that app). Suggestions only: no network, no write to any app.
"This is mine, stop telling me" hides one in the page's own state, journaled. Offline; made-up names only."""
import json
import os
import re
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.dirname(HERE))
import _testenv  # noqa: E402,F401  each test starts clean (tests/_testenv.py)
import arrtool as T  # noqa: E402
import service as S  # noqa: E402
import test_access_and_bundle as AB  # noqa: E402

MARKED = "marked failed through Sonarr's API by another tool or by hand (blocklisted, searched again)"
GONE = "left the queue with no import and no failure recorded (removed without a blocklist, or by the client)"
LIBS = {"sonarr-a": {"app": "sonarr", "mode": "tiered"}, "radarr-a": {"app": "radarr", "mode": "protect"},
        "_archive-old": {"app": "sonarr", "mode": "tiered"}}


def queue_rep(*loops):
    return {"at": "2026-12-16T03:00:00", "settings": {"grab_loop_days": 7}, "grab_loops": list(loops)}


def loop(inst, *why):
    return {"title": "Example Show", "instance": inst, "grabs": 5, "imported": 0, "why": [list(w) for w in why],
            "hint": T.GRAB_LOOP_OTHER_TOOL.replace("{App}", "Sonarr")}


def snap(*notifications):
    return {"version": "4.0.0", "sections": {"notifications": {str(i): n for i, n in enumerate(notifications)}}}


class Evidence(unittest.TestCase):
    def test_counts_by_library_from_the_grab_loops_and_drift(self):
        ev = S.rec_evidence(queue_rep(loop("sonarr-a", (MARKED, 5), (GONE, 1)), loop("sonarr-b", (MARKED, 3)),
                                      {"instance": "x", "why": ["junk", [1]]}),
                            "DRIFT:\n  sonarr-a: another tool is probably writing this library: x came back")
        self.assertEqual(ev["marked-failed"], {"sonarr-a": 5, "sonarr-b": 3})
        self.assertEqual(ev["left-queue"], {"sonarr-a": 1})
        self.assertEqual(ev["format-drift"], {"sonarr-a": 1})
        self.assertEqual(S.rec_evidence(None), {})
        self.assertEqual(S.rec_evidence({"grab_loops": "nope"}), {})

    def test_seen_words(self):
        self.assertEqual(S.rec_seen_words("marked-failed", {"b": 3, "a": 5}),
                         "in the last 7 days: 5 grabs in a, 3 in b")          # no date known: no "now" (1.1.3)
        self.assertEqual(S.rec_seen_words("format-drift", {"a": 1}), "seen now in a")


class Recognize(unittest.TestCase):
    def test_from_connections_and_look_for_apps_only(self):
        snaps = {"sonarr-a": snap({"name": "Cleaner", "implementation": "Webhook",
                                   "fields": {"url": "http://cleanuparr:11011"}},
                                  {"name": "Notifiarr", "implementation": "Notifiarr"},
                                  {"name": "Plex", "implementation": "PlexServer"})}
        seen = {"helpers": [{"key": "huntarr", "name": "Huntarr", "folders": ["huntarr2"],
                             "found": [{"address": "http://192.0.2.10:9705"}]},
                            {"key": "solver", "name": "Byparr", "folders": ["byparr"], "found": []}]}
        got = S.rec_found(snaps, seen)
        self.assertEqual(set(got), {"cleanuparr", "notifiarr", "huntarr"})      # Byparr overlaps nothing: not listed
        self.assertIn("a connection named “Cleaner” in sonarr-a (Settings → Connect)", got["cleanuparr"])
        self.assertIn("it answered at http://192.0.2.10:9705 (Look for apps)", got["huntarr"])
        self.assertIn("a folder named huntarr2 in appdata (Look for apps)", got["huntarr"])
        self.assertEqual(S.rec_found(None, None), {})
        self.assertEqual(S.rec_found({"x": "junk", "y": {"sections": {"notifications": "junk"}}}, {"helpers": "x"}), {})

    def test_new_folder_only_helpers_send_nothing(self):
        for k in ("newtarr", "houndarr", "nudgarr", "rangarr", "upgradinatorr", "swaparr", "qbitrr", "qbit_manage"):
            self.assertEqual(T.DETECT_HELPERS[k][2:], ((), []), k)    # no port, no probe: folder names only
            self.assertIn(k, S.HELPER_WORDS)
            self.assertIn(k, S.REC_TOOLS)
        calls = []

        def get(url):
            calls.append(url)
            raise OSError("refused")
        got = T.detect_helpers(type("M", (), {"c": {"connection": {}}})(), ["qbit_manage", "Swaparr-sonarr",
                                                                             "qbittorrent"], get)
        self.assertEqual(sorted(h["key"] for h in got), ["qbit_manage", "swaparr"])
        self.assertEqual(calls, [])

    def test_every_tool_is_complete(self):
        for k, t in list(S.REC_TOOLS.items()) + list(S.REC_UNKNOWN.items()):
            self.assertTrue(S.REC_KEY_RX.match(k), k)
            for f in ("name", "what", "how", "roles"):
                self.assertTrue(t.get(f), (k, f))
            self.assertTrue(set(t["roles"]) <= set(S.REC_ROLES), k)
        for r in S.REC_ROLES.values():
            self.assertTrue(set(r["warns"]) <= set(S.REC_WARNINGS))
        # the guide's sections exist
        with open(os.path.join(os.path.dirname(HERE), "docs", "switching.md")) as fh:
            guide = fh.read()
        slugs = {re.sub(r"[^a-z0-9 _-]", "", h.lower()).replace(" ", "-") for h in re.findall(r"^## (.+)$", guide, re.M)}
        for k, t in S.REC_TOOLS.items():
            if t.get("guide"):
                self.assertIn(t["guide"], slugs, k)


class Pick(unittest.TestCase):
    CFG_Q = {"service": {"jobs": {"queue-clean": {"apply": True}}}}

    def test_seen_now_and_overlap_and_quiet(self):
        snaps = {"sonarr-a": snap({"name": "Cleanuparr", "implementation": "Webhook"},
                                  {"name": "Notifiarr", "implementation": "Notifiarr"})}
        seen = {"helpers": [{"key": "swaparr", "folders": ["swaparr"], "found": []},
                            {"key": "rangarr", "folders": ["rangarr"], "found": []}]}
        r = S.app_recs({}, LIBS, queue_rep(loop("sonarr-a", (MARKED, 5))), snaps, seen)
        names = [c["name"] for c in r["shown"]]
        # seen now: both queue cleaners (the warning is one either may cause); nothing of Optimizearr's is on, so
        # Rangarr (a searcher) and Notifiarr (only with a drift warning) are quiet
        self.assertEqual(names, ["Cleanuparr", "Swaparr"])
        self.assertTrue(all(c["seen"] for c in r["shown"]))
        self.assertEqual(r["quiet"], ["Rangarr", "Notifiarr"])
        cu = r["shown"][0]
        self.assertIn(("marked-failed", S.REC_WARNINGS["marked-failed"][0], "/queue#q-grab-loops",
                       "in the last 7 days: 5 grabs in sonarr-a"), cu["warns"])
        # the part the warning is seen for overlaps, as its "Or keep it" link says
        self.assertEqual(cu["parts"], ["queue cleaning"])
        # the other way round offers turning off only what is on (1.0.10, 32): queue cleaning, the part the warning
        # was seen for, is off already, so the card says so instead of offering to turn it off
        r2 = S.app_recs({"service": {"jobs": {"sweep": {"enabled": True}}}}, LIBS,
                        queue_rep(loop("sonarr-a", (MARKED, 5))), snaps, seen)
        self.assertEqual([x[0] for x in r2["shown"][0]["instead"]],
                         ["Or keep it, and turn Optimizearr's upgrade search off"])
        self.assertEqual(r2["shown"][0]["off"], ["queue"])
        h2 = S.rec_card_html(r2["shown"][0])
        self.assertNotIn("turn Optimizearr&#x27;s queue cleaning off", h2)
        self.assertIn("Optimizearr&#x27;s queue cleaning is already off here.", h2)
        # Overlaps here names the same two parts, one a line
        self.assertEqual(r2["shown"][0]["parts"], ["queue cleaning", "upgrade search"])
        h = S.rec_card_html(r2["shown"][0])
        self.assertIn("<p><b class=ln>Overlaps here:</b><span class=ln>Optimizearr's queue cleaning.</span>"
                      "<span class=ln>Optimizearr's upgrade search.</span></p>",
                      h)
        # the upgrade search on: Rangarr overlaps it (no warning seen)
        r = S.app_recs({"service": {"jobs": {"sweep": {"enabled": True}}}}, LIBS, queue_rep(), snaps, seen)
        self.assertEqual([(c["name"], c["seen"]) for c in r["shown"]], [("Rangarr", False), ("Cleanuparr", False)])
        self.assertEqual(r["shown"][0]["parts"], ["upgrade search"])

    def test_every_card_offers_turning_off_just_the_parts_it_overlaps(self):
        # each tool's Overlaps here and its "Or keep it, and turn … off" links name the same parts, all of them
        cfg = {"service": {"jobs": {"queue-clean": {"apply": True}, "sweep": {"enabled": True},
                                    "qbit-tag": {"apply": True}}}}
        notes = [{"name": t["name"], "implementation": "Webhook"} for t in S.REC_TOOLS.values()]
        r = S.app_recs(cfg, LIBS, queue_rep(loop("sonarr-a", (MARKED, 5))), {"sonarr-a": snap(*notes)}, None,
                       "sonarr-a: another tool is probably writing this library: x came back")
        self.assertEqual(len(r["shown"]), len(S.REC_TOOLS))
        for c in r["shown"]:
            want = {S.REC_ROLES[x]["instead"] for x in S.REC_TOOLS[c["key"]]["roles"]}
            self.assertEqual({tuple(x) for x in c["instead"]}, want, c["key"])
            self.assertEqual(len(c["parts"]), len(want), c["key"])
            h = S.rec_card_html(c)
            for words, _href in want:
                self.assertIn(S._e(words), h, c["key"])
            for part in c["parts"]:
                self.assertIn(f"Optimizearr's {S._e(part)}.", h, c["key"])

    def test_generic_card_when_no_tool_is_recognized(self):
        r = S.app_recs(self.CFG_Q, LIBS, queue_rep(loop("sonarr-a", (MARKED, 4))), {}, None,
                              "sonarr-a: another tool is probably writing this library: x came back")
        self.assertEqual([c["key"] for c in r["shown"]], ["other-queue", "other-formats"])
        self.assertTrue(all(c["seen"] and not c["found"] for c in r["shown"]))
        # a recognized queue cleaner, even one hidden as "mine", answers for the warning: no generic card
        snaps = {"sonarr-a": snap({"name": "Decluttarr"})}
        r = S.app_recs(self.CFG_Q, LIBS, queue_rep(loop("sonarr-a", (MARKED, 4))), snaps, None,
                              hidden=["decluttarr"])
        self.assertEqual(([c["key"] for c in r["shown"]], [c["key"] for c in r["hidden"]]), ([], ["decluttarr"]))

    def test_a_guards_only_library_keeps_its_format_tool(self):
        libs = {"radarr-a": {"app": "radarr", "mode": "addon"}}
        note = {"radarr-a": snap({"name": "Recyclarr"}, {"name": "Profilarr"})}
        r = S.app_recs({}, libs, None, note, None, guards={"radarr-a": ["Foreign dub (RU/UA)"]})
        self.assertEqual([c["key"] for c in r["shown"]], ["recyclarr", "profilarr"])
        for c in r["shown"]:
            h = S.rec_card_html(c)
            self.assertIn("Keep it", h)
            self.assertIn("radarr-a: Foreign dub (RU/UA)", h)
            for bad in (S.REC_TOOLS[c["key"]]["how"], "Turning it off would change", "set those libraries to Read only"):
                self.assertNotIn(S._e(bad), h)
        # a Managed library beside it: that one still has to go from the tool's config, and the guards are said too
        c = S.app_recs({}, dict(LIBS, **libs, x={"app": "radarr", "mode": "tiered"}), None, note, None)["shown"][0]
        h = S.rec_card_html(c)
        self.assertIn("Take each Managed library out", h)
        self.assertIn("Keep it", h)
        # a pack library is Optimizearr's own formats: an overlap, as before
        self.assertTrue(S.rec_parts_on({}, {"r": {"app": "radarr", "mode": "addon", "pack": "uhd"}})["formats"])

    def test_managed_library_and_archived_copies(self):
        self.assertTrue(S.rec_parts_on({}, LIBS)["formats"])
        self.assertFalse(S.rec_parts_on({}, {"radarr-a": {"app": "radarr", "mode": "protect"},
                                             "_archive-x": {"app": "sonarr", "mode": "tiered"}})["formats"])
        on = S.rec_parts_on(self.CFG_Q, {})
        self.assertTrue(on["queue"] and on["torrents"])
        self.assertFalse(S.rec_parts_on({"report_only": {"enabled": True}, **self.CFG_Q}, {})["queue"])


class Page(unittest.TestCase):
    def recs(self):
        snaps = {"sonarr-a": snap({"name": "Clean<er>", "implementation": "Webhook",
                                   "fields": {"url": "http://cleanuparr:11011"}})}
        return S.app_recs({"service": {"jobs": {"queue-clean": {"apply": True}}}}, LIBS,
                                 queue_rep(loop("sonarr-a", (MARKED, 5))), snaps, None, hidden=["other-formats"])

    def test_card_says_what_why_change_and_how(self):
        h = S.render_app_recs(self.recs())
        self.assertIn("<section class='fold' id='recommendations'><details open><summary><h2>Recommendations", h)
        self.assertIn("<details class=icard id='rec-cleanuparr' open>", h)
        self.assertIn("<span class='pill p-warn'>seen lately</span>", h)
        self.assertIn("Clean&lt;er&gt;", h)
        self.assertNotIn("Clean<er>", h)
        self.assertIn("<b>Overlaps here:</b> Optimizearr's queue cleaning", h)
        self.assertIn("<b class=ln>Turning it off would change:</b><span class=ln>Only one tool removes stuck "
                      "downloads. ", h)                     # one change a line (1.0.10)
        self.assertIn("<b>How, in Cleanuparr:</b> Turn off its Queue Cleaner", h)
        self.assertIn("switching.md#cleanuparr", h)
        self.assertIn("/settings?tab=schedule&amp;open=queue-clean#job-queue-clean", h)
        self.assertIn("never changes another app's settings or logins", h)
        self.assertIn(f"action='{S.REC_POST}'", h)
        self.assertIn("This is mine, stop telling me", h)
        self.assertIn("<div class=warn>in the last 7 days: 5 grabs in sonarr-a</div>", h)
        # Found by: one way a line when there are several
        c = dict(self.recs()["shown"][0], found=["a connection named X in sonarr", "a folder named x in appdata"])
        self.assertIn("<p><b class=ln>Found by:</b><span class=ln>a connection named X in sonarr.</span>"
                      "<span class=ln>a folder named x in appdata.</span></p>",
                      S.rec_card_html(c))
        self.assertIn("<p><b>Found by:</b> one way.</p>", S.rec_card_html(dict(c, found=["one way"])))
        self.assertEqual(S.render_app_recs({"shown": [], "hidden": [], "quiet": ["X"]}), "")
        self.assertEqual(S.render_app_recs(None), "")

    def test_summary_line_never_counts_as_a_thing_to_look_at(self):
        self.assertIn("<a href='#recommendations'>1 recommendation about other apps ↓</a>",
                      S.rec_summary_html(self.recs()))
        self.assertEqual(S.rec_summary_html(None), "")
        page = S.render_fleet({"at": "2026-12-16T03:00:00", "instances": {}}, recs=self.recs())
        self.assertIn("id='recommendations'", page)
        self.assertIn("1 recommendation about other apps", page)
        page = S.render_fleet({}, recs=self.recs())          # no app check yet: still shown
        self.assertIn("id='recommendations'", page)

    def test_grab_loop_hint_is_a_recommendation_line(self):
        rep = {"at": "x", "rows": [], "grab_loops": [loop("sonarr-a", (MARKED, 4))]}
        page = S.render_queue(rep, "report only", "cmd")
        self.assertIn("<div class=recnote><b>Recommendation:</b> Something besides Optimizearr marks these failed", page)
        self.assertIn("<a href='/apps#recommendations'>See Apps → Recommendations</a>", page)
        # a hint about the arr's own setting: the same line, no link to Recommendations
        rep["grab_loops"] = [dict(loop("sonarr-a", ("removed by Optimizearr: x", 3)),
                                  hint="The releases carry executable files")]
        page = S.render_queue(rep, "report only", "cmd")
        self.assertIn("<div class=recnote><b>Recommendation:</b> The releases carry executable files</div>", page)


class Http(AB.PageBase):
    def test_hide_and_show_again_journaled_state_only(self):
        self.start()
        ck = self.set_password()
        st = self.svc.state_dir
        os.makedirs(os.path.join(st, T.ARR_SETTINGS_DIR), exist_ok=True)
        lib = next(n for n, c in self.svc.libs().items() if c.get("app") in ("radarr", "sonarr"))
        with open(os.path.join(st, T.ARR_SETTINGS_DIR, f"{lib}.json"), "w") as fh:
            json.dump(snap({"name": "Cleanuparr", "implementation": "Webhook"}), fh)
        with open(os.path.join(st, "queue-clean.json"), "w") as fh:
            json.dump(queue_rep(loop(lib, (MARKED, 5))), fh)
        body = self.req("GET", "/apps", self.html(ck))[1].decode()
        self.assertIn("id='rec-cleanuparr'", body)
        # a form with an unknown key, an extra field or a bad value is refused, and nothing is hidden
        for bad in ({"key": "nope", "hide": "1"}, {"key": "cleanuparr", "hide": "2"},
                    {"key": "cleanuparr", "hide": "1", "x": "1"}, {"key": "../x", "hide": "1"}):
            self.assertEqual(self.req("POST", S.REC_POST, self.html(ck), bad)[0], 400, bad)
        self.assertNotIn("rec:cleanuparr", self.svc.ignored)
        code, _, h = self.req("POST", S.REC_POST, self.html(ck), {"key": "cleanuparr", "hide": "1"})
        self.assertEqual(code, 303)
        self.assertRegex(h["Location"], r"^/apps\?msg=[0-9a-f]{12}#msg\Z")
        self.assertEqual(self.svc.ignored.get("rec:cleanuparr"), "forever")
        body = self.req("GET", h["Location"].split("#")[0], self.html(ck))[1].decode()
        self.assertIn("Hidden: Cleanuparr is yours", body)
        self.assertNotIn("id='rec-cleanuparr'", body)
        self.assertIn("Hidden: 1 recommendation you marked as yours", body)
        self.assertNotIn("id='rec-other-queue'", body)           # it was recognized: no generic card
        jd = os.path.join(st, "journals")
        rows = []
        for f in os.listdir(jd):
            if f.startswith("actions-"):
                with open(os.path.join(jd, f)) as fh:
                    rows += [json.loads(x) for x in fh]
        self.assertEqual([(r["method"], r["phase"], r["what"]) for r in rows],
                         [("STATE", "ok", "Hide recommendation: Cleanuparr")])
        self.assertEqual(self.req("POST", S.REC_POST, self.html(ck), {"key": "cleanuparr", "hide": "0"})[0], 303)
        self.assertNotIn("rec:cleanuparr", self.svc.ignored)
        self.assertIn("id='rec-cleanuparr'", self.req("GET", "/apps", self.html(ck))[1].decode())
        # cross-origin and logged out: refused like every other POST
        self.assertEqual(self.req("POST", S.REC_POST, {"Accept": "text/html", "Cookie": ck["Cookie"],
                                                       "Origin": "http://evil.example"},
                                  {"key": "cleanuparr", "hide": "1"})[0], 403)
        code, _, h = self.req("POST", S.REC_POST, self.html(), {"key": "cleanuparr", "hide": "1"})
        self.assertTrue(code != 303 or h.get("Location", "").startswith("/login"), (code, h.get("Location")))
        self.assertNotIn("rec:cleanuparr", self.svc.ignored)

    def test_look_for_apps_answer_is_kept_for_recommendations(self):
        self.start()
        self.svc.note_apps_seen({"apps": [], "helpers": [
            {"key": "swaparr", "name": "Swaparr", "folders": ["swaparr"], "found": [], "extra": "x"},
            {"key": "../bad", "folders": ["x"]}]})
        with open(os.path.join(self.svc.state_dir, S.APPS_SEEN_FILE)) as fh:
            d = json.load(fh)
        self.assertEqual(d["helpers"], [{"key": "swaparr", "name": "Swaparr", "folders": ["swaparr"], "found": []}])
        self.svc.note_apps_seen({"apps": [], "suggest_only": True})            # no helpers looked for: kept
        self.svc.note_apps_seen({"apps": [], "helpers": [], "error": "x"})
        with open(os.path.join(self.svc.state_dir, S.APPS_SEEN_FILE)) as fh:
            self.assertEqual(json.load(fh)["helpers"][0]["key"], "swaparr")


if __name__ == "__main__":
    unittest.main()
