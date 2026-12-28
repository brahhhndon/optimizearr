"""Lines arrtool already worded, as the page says them: a job stopped by a STOP / BLOCKED line reads as a button's
refusal does (never "Refused" taken for an app), cmd_act's refusals keep their own sentence (what went through, which
app refused, its words) with the request and code as the exact error, a client's error names that client, and the
smaller wording fixes (refused-key answers, a gateway's 504, a path's full stop, short keys, version advice the config
accepts). A gateway's 502/503/504 to a write is journaled "unknown". Offline. Run: python3 -m unittest discover -s tests"""
import json
import os
import re
import shutil
import sys
import tempfile
import unittest
from types import SimpleNamespace
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.dirname(HERE))
import _testenv  # noqa: E402,F401  each test starts clean (tests/_testenv.py)
import arrtool as T  # noqa: E402
import service as S  # noqa: E402

DOWN = "STOP: not found / not reachable: radarr (connection refused)"
PART = ("STOP: Part of it went through: 1 change was made first (the Activity log lists it); then radarr refused the "
        "next one: Bad Request (POST /command: HTTP 400)")


class StopLinesOnJobRows(unittest.TestCase):
    def test_a_down_arr_names_the_library_not_refused(self):
        ew = S.last_run_words("audit", {"summary": DOWN, "rc": 2})
        self.assertEqual(ew.kind, "down")
        self.assertTrue(ew.said.startswith("radarr isn't answering"), ew.said)
        self.assertNotIn("Refused", ew.said)
        self.assertIn("#lib-radarr", ew.fix)
        self.assertEqual(ew.detail, DOWN[len("STOP: "):])            # arrtool's line, not "Refused: …"
        pw = S.problem_words("job failed: audit", f"audit exited with code 2: {DOWN}")
        self.assertTrue(pw.said.startswith("radarr isn't answering"), pw.said)

    def test_two_jobs_down_on_the_same_arr_are_one_card_named_for_it(self):
        fails = {"audit": f"audit exited with code 2: {DOWN}", "drift": DOWN}
        (cause, names), = S._same_cause(fails)
        self.assertEqual(names, ["audit", "drift"])
        card = S._same_cause_html(cause, names)
        self.assertIn("radarr isn&#x27;t answering · 2 jobs failed", card)
        self.assertIn("#lib-radarr", card)
        self.assertNotIn("Refused", card)
        self.assertNotIn("lib-STOP", card)

    def test_each_library_and_its_own_cause(self):
        ew = S.error_words("STOP: not found / not reachable: radarr (connection refused); sonarr (the arr refused "
                           "the key (HTTP 401): copy it again from the arr (Settings → General → API Key) and save it "
                           "on Settings → Keys)")
        self.assertIn("radarr isn't answering", ew.said)
        self.assertIn("sonarr refused its key", ew.said)
        self.assertEqual(ew.kind, "said")                            # two causes: none made up for both
        self.assertNotIn("Refused", ew.said)

    def test_a_key_refused_and_a_refusal_by_design(self):
        ew = S.last_run_words("audit", {"summary": "STOP: radarr: GET /api/v3/system/status: HTTP 401 (wrong API "
                                                   "key, or a proxy in front wants its own login) "})
        self.assertTrue(ew.said.startswith("radarr refused its key"), ew.said)
        # a version or Read only refusal is never "Something went wrong … open an issue"
        line = ("BLOCKED: POST /api/v3/command on radarr4k: radarr 8.0.1 is newer than this tool was tested on "
                "(radarr 7)")
        ew = S.last_run_words("sweep", {"summary": line})
        self.assertIn("newer than the radarr 7 Optimizearr was tested on", ew.said)
        self.assertNotIn("Something went wrong", ew.said)
        self.assertEqual(ew.said, S.stop_line_words(line))           # the same words as a button
        ew = S.last_run_words("plex-check", {"summary": 'STOP: no "plex" block in the config'})
        self.assertEqual(ew.said, "Plex isn't set up yet. Add it on Settings → Integrations.")
        # safe mode keeps its own words
        self.assertIn("settings file has an error",
                      S.last_run_words("audit", {"summary": "STOP: safe mode: not run while the config is refused"})
                      .said)

    def test_a_client_error_names_that_client(self):
        line = "STOP: Transmission not read: Transmission login failed earlier (HTTP 401); not retried"
        self.assertEqual(S.job_error_app("torrent-audit", line), "transmission")
        ew = S.problem_words("job failed: torrent-audit", line)
        self.assertTrue(ew.said.startswith("Transmission refused the login"), ew.said)
        self.assertIn("int-transmission", ew.fix)
        self.assertNotIn("qBittorrent", ew.said + ew.fix)
        line = "STOP: NZBGet not read: NZBGet not reachable: <urlopen error [Errno 111] Connection refused>"
        self.assertEqual(S.job_error_app("usenet-audit", line), "nzbget")
        self.assertTrue(S.last_run_words("usenet-audit", {"summary": line}).said.startswith("NZBGet isn't answering"))
        self.assertEqual(S.job_error_app("torrent-audit", "STOP: something else"), "qbit")


class ActLinesKeepTheirWords(unittest.TestCase):
    def test_part_of_it_went_through_is_said_whole(self):
        w = S.stop_words(PART, button="Unblock and search", rc=2, cmd="act", wrote=True)
        plain, detail = S.split_said(w)
        self.assertIn("1 change was made first (the Activity log lists it)", plain)
        self.assertIn("then radarr refused the next one: Bad Request.", plain)
        self.assertEqual(detail, "POST /command: HTTP 400")
        self.assertNotIn("it refused the request", plain)
        self.assertEqual(S.flash_text(w).fix, "activity")             # the Activity log's button stays

    def test_a_single_refusal_keeps_the_apps_words_once(self):
        plain, detail = S.split_said(S.stop_words(
            "STOP: radarr refused it: Movie 9 does not exist (POST /command: HTTP 400)", rc=2))
        self.assertEqual((plain, detail), ("radarr refused it: Movie 9 does not exist.", "POST /command: HTTP 400"))
        plain, _ = S.split_said(S.stop_words(
            "STOP: radarr answered with an error of its own: Internal Server Error (POST /command: HTTP 500)", rc=2))
        self.assertEqual(plain.count("error of its own"), 1, plain)

    def test_no_words_of_the_apps_own_never_splits_the_bracket(self):
        for line, code in (("STOP: radarr refused it (DELETE /queue/5: HTTP 404)", "DELETE /queue/5: HTTP 404"),
                           ("STOP: Plex refused it (Plex /library/metadata/1: HTTP 401)",
                            "Plex /library/metadata/1: HTTP 401"),
                           ("STOP: qBittorrent refused it (qBittorrent /api/v2/torrents/delete: HTTP 403)",
                            "qBittorrent /api/v2/torrents/delete: HTTP 403")):
            msg = S.act_error_words({"do": "queue-remove", "instance": "radarr", "title": "Dune"},
                                    RuntimeError(S.stop_words(line, rc=2)))
            plain, fix, detail = S.flash_err_parts(msg)
            self.assertEqual(detail, code)
            self.assertEqual(plain.count("("), plain.count(")"), plain)
            self.assertNotIn("That button", plain)
            self.assertTrue(plain.startswith("Remove of Dune: "), plain)             # 1.2.9: this button has a name now
            msg = S.act_error_words({"do": "x", "instance": "radarr", "title": "Dune"}, RuntimeError(S.stop_words(line, rc=2)))
            self.assertTrue(msg.startswith("Dune: "), msg)                           # one without: the title alone
        self.assertIn("removed in the app since", S.act_said_parts("radarr refused it (DELETE /queue/5: HTTP 404)")[0])

    def test_a_named_button_still_leads(self):
        msg = S.act_error_words({"do": "search", "instance": "radarr", "title": "Dune"},
                                RuntimeError(S.stop_words("STOP: radarr refused it: nope (POST /command: HTTP 400)")))
        self.assertTrue(msg.startswith("Search now of Dune: radarr refused it: nope."), msg)
        self.assertEqual(S.act_error_words({"do": "x"}, ValueError("nothing to do")), "nothing to do")


class ActRefusalsInArrtool(unittest.TestCase):
    def test_arr_message_is_never_our_own_hint_or_a_web_page(self):
        self.assertEqual(T.arr_message("GET /x: HTTP 401 (wrong API key, or a proxy in front wants its own login) "),
                         "")
        self.assertEqual(T.arr_message("POST /command: HTTP 504 <html><head><title>504 Gateway Time-out</title>"), "")
        self.assertEqual(T.arr_message('POST /command: HTTP 400 [{"errorMessage": "Must be unique"}]'),
                         "Must be unique")
        self.assertEqual(T.arr_message("GET /x: HTTP 401 (wrong API key, or a proxy in front wants its own login) "
                                       "Unauthorized"), "Unauthorized")

    def test_a_gateway_answer_may_have_been_applied(self):
        err = RuntimeError("POST /command: HTTP 504 <html><title>504 Gateway Time-out</title></html>")
        with mock.patch.object(T, "cmd_act_send", side_effect=err):
            with self.assertRaises(T.Abort) as cm:
                T.cmd_act(None, SimpleNamespace(instance="radarr", do="search"))
        msg = str(cm.exception)
        self.assertIn("may or may not have done it", msg)
        self.assertTrue(msg.endswith("(POST /command: HTTP 504)"), msg)
        self.assertNotIn("<html", msg)
        plain, detail = S.split_said(S.stop_words("STOP: " + msg, rc=2))
        self.assertIn("may or may not have done it", plain)
        self.assertEqual(detail, "POST /command: HTTP 504")


class GatewayWritesAreUnknown(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.path = os.path.join(self.tmp, "j.jsonl")

    def phases(self):
        with open(self.path) as fh:
            return [json.loads(x)["phase"] for x in fh if x.strip()]

    def test_client_writes(self):
        for code, phase in ((504, "unknown"), (502, "unknown"), (503, "unknown"), (500, "error"), (400, "error")):
            if os.path.exists(self.path):
                os.remove(self.path)
            c = T.Client("http://arr/api/v3", "k", "radarr", "radarr", False, T.Journal(self.path), retry_waits=[])
            with mock.patch.object(c, "_send", side_effect=RuntimeError(f"POST /command: HTTP {code} x")):
                with self.assertRaises(RuntimeError):
                    c.post("/command", {"name": "RefreshMovie"})
            self.assertEqual(self.phases(), ["attempt", phase], code)

    def test_journaled_write_and_never_a_gate(self):
        class C:
            journal = None

            def __init__(s, e):
                s.e = e

            def put(s, path, body):
                raise s.e
        for e, phase in ((RuntimeError("PUT /x: HTTP 504 Gateway Time-out"), "unknown"),
                         (T.Abort("BLOCKED: PUT /x on radarr: HTTP 504"), "error"),
                         (RuntimeError("PUT /x: HTTP 500 boom"), "error")):
            if os.path.exists(self.path):
                os.remove(self.path)
            with self.assertRaises(type(e)):
                T.journaled_write(C(e), T.Journal(self.path), "radarr", "PUT", "/x", {}, {"a": 1}, {"a": 0})
            self.assertEqual(self.phases(), ["attempt", phase])


class SmallerWords(unittest.TestCase):
    def test_tautulli_and_sab_wrong_keys(self):
        for app, line in (("tautulli", "Tautulli: Invalid apikey"), ("sab", "SABnzbd: API Key Incorrect")):
            ew = S.error_words(line, app)
            self.assertEqual(ew.kind, "key", line)
            self.assertIn("settings?tab=keys", ew.fix)
        self.assertTrue(T.conn_words("Tautulli", "Tautulli: Invalid apikey", kind="tautulli")
                        .startswith("Tautulli refused the key."))

    def test_a_504_is_the_same_cause_everywhere(self):
        ew = S.error_words("GET /api/v3/system/status: HTTP 504 Gateway Timeout", lib="radarr")
        self.assertEqual(ew.kind, "starting")
        self.assertIn("starting up", ew.said)
        self.assertEqual(S.error_words("<urlopen error timed out>").kind, "timeout")

    def test_a_path_at_the_end_of_a_sentence(self):
        ew = S.error_words("STOP: permission denied: /config/state/logs/audit.log. this tool runs as uid 99")
        self.assertIn("/config/state/logs/audit.log.", ew.said)
        self.assertNotIn("..", ew.said)

    def test_no_brackets_the_page_doesnt_show(self):
        t = T.conn_words("Radarr", "GET /api/v3/system/status: HTTP 400 Invalid host", kind="radarr")
        self.assertIn("in the brackets", t)                          # the CLI prints the bracket
        h = S.conn_test_html(t, lib="radarr")
        self.assertNotIn("brackets", h)
        self.assertIn("Its own words are below.", h)

    def test_version_advice_is_a_value_the_config_takes(self):
        w, key = T.version_words("radarr", "8.0")
        self.assertIn('"radarr 8"', w)
        self.assertEqual(key, "decisions.allow_untested_arr_versions")
        self.assertTrue(T.ALLOW_VERSION_RX.match("radarr 8"))
        w, key = T.version_words("prowlarr", f"{T.TESTED_MAJOR['prowlarr'] + 1}.0")
        self.assertIsNone(key)                                       # the config check refuses "prowlarr N"
        self.assertIn("until an Optimizearr update is tested", w)
        self.assertFalse(T.ALLOW_VERSION_RX.match(f"prowlarr {T.TESTED_MAJOR['prowlarr'] + 1}"))
        block, _ = T.version_gate(SimpleNamespace(dec={}), "prowlarr", f"{T.TESTED_MAJOR['prowlarr'] + 1}.0")
        self.assertTrue(block)                                       # the gate itself is unchanged
        self.assertNotIn("allow_untested_arr_versions", block)
        block, _ = T.version_gate(SimpleNamespace(dec={}), "radarr", "8.0")
        self.assertIn('allow_untested_arr_versions lists "radarr 8"', block)

    def test_a_short_key_gets_advice_for_its_kind(self):
        arr = S.short_key_words({"kind": "arr", "label": "radarr API key", "app": "radarr"})
        self.assertIn("API key", arr)
        self.assertIn("Settings → General → API Key", arr)
        self.assertNotIn("Deluge", arr)
        self.assertNotIn("output could not hide", arr)
        self.assertIn("Deluge", S.short_key_words({"kind": "deluge", "label": "Deluge password"}))
        self.assertNotIn("Deluge", S.short_key_words({"kind": "plex", "label": "Plex token"}))

    def test_queue_cleaning_says_its_stop_once(self):
        line = "SAFETY STOP (nothing removed there): radarr: 14 downloads would go (limit 5)"
        push = S.queue_stop_words(line)
        self.assertTrue(push.startswith("Queue cleaning stopped itself"))       # a push keeps its head
        ew = S.problem_words("queue clean safety stop", push)
        self.assertTrue(ew.said.startswith("It wanted to remove 14 of radarr's downloads"), ew.said)
        self.assertNotIn("max_removals", ew.said)
        ew = S.last_run_words("queue-clean", {"summary": line})
        self.assertNotIn("Queue cleaning stopped itself", ew.said)
        self.assertNotIn("max_removals", ew.said)
        self.assertEqual(ew.detail, line)
        # 1.2.10: held downloads count, and a long hold can keep the stop on: the alert, To fix and Queue say how many
        part = "radarr: 26 downloads would go, 24 of them held as not an upgrade (limit 25)"
        line = f"SAFETY STOP (nothing removed there): {part}; sonarr: 14 downloads would go (limit 5)"
        for said in (S.queue_stop_words(line), S.last_run_words("queue-clean", {"summary": line}).said):
            self.assertIn("anted to remove 26 of radarr's downloads at once, 24 of them held as not an upgrade (the limit is 25); "
                          "14 of sonarr's downloads at once (the limit is 5). Nothing was removed there.", said)
        rep = {"at": "x", "applied": False, "settings": {}, "rows": [], "safety_stop": [part]}
        self.assertIn(part, S.render_queue(rep, "", "cmd"))

    def test_the_setup_line_names_no_cause(self):
        st = {"jobs": {}, "sweep": {"enabled": True, "state": "running", "reason": "", "searches": [],
                                    "stop_requested": False, "waiting_on": None, "waiting_since": None},
              "guards": [], "audit": None, "groups": None, "versions": {"tool": "1.0.0", "data_version": "x"},
              "to_fix": {}, "pending_changes": 0,
              "checklist": [("page password", True), ("every library reachable", False)],
              "fleet": {"unreachable": ["radarr-4k", "sonarr-4k"]}}
        page = S.render(st)
        self.assertIn("radarr-4k, sonarr-4k can't be read: their rows are under Broken now.", page)
        self.assertNotIn("isn't answering: is it running? Its row", page)
        st["fleet"]["unreachable"] = ["radarr-4k"]
        self.assertIn("radarr-4k can't be read: its row is under Broken now.", S.render(st))


if __name__ == "__main__":
    unittest.main()
