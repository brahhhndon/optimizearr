"""Result lines and the upgrade search's states in words: summary_text's prefix table, sweep_reason_words (one
sentence for Status, Tasks and Upgrade search) and the Last Apply line. Offline.
Run: python3 -m unittest tests.test_result_lines -v"""
import os, re, sys, unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.dirname(HERE))
import _testenv  # noqa: E402,F401  each test starts clean (tests/_testenv.py)
import service as S  # noqa: E402

# arrtool's and the service's real summary lines (the print sites), each with what the page must keep
LINES = [
    ("SAFETY STOP (nothing removed there): radarr: 9 of 10 would go", "Stopped itself"),
    ("SAFETY STOP: qBittorrent not read", "Stopped itself"),
    ("TIMED OUT: audit ran past its 60-minute limit and was stopped", "took longer than 60 minutes"),
    ("CRASHED: see the traceback above", "a bug, not a setting"),
    ("STOP: this plan was made with a different tool/data/config/overlay. Run plan again.", "Refused"),
    ("STOP: safe mode: not run while the config is refused (bad json)", "Not run"),
    ("BLOCKED before any write: radarr is newer than tested. Nothing was applied.", "Nothing was changed"),
    ("DOCTOR OK", "Setup check passed"),
    ("DOCTOR FAILED: radarr not reachable", "Setup check failed"),
    ("APPLY OK: invariants hold and a re-plan is empty. Next: python3 arrtool.py verify", "Applied"),
    ("APPLY OK: invariants hold, and a re-plan only deletes 'Old one' (radarr), which the app kept. Next: take it off the "
     "library's delete_profiles", "Applied, but the app didn't delete 'Old one' (radarr). Until you take it off the library's "
     "delete_profiles in the config file, or"),
    ("POST-APPLY CHECKS FAILED:", "After Apply, a check failed"),
    ("INVARIANTS FAIL on the planned state (nothing written; fix data/config first):", "break a rank rule"),
    ("QUEUE CLEAN (the page's 3): 2 removed, 1 skipped, 0 failed", "Removed 2 of the 3 you picked"),
    ("QUEUE CLEAN: 3 download(s) would be removed (add --apply), 2 waiting on strikes", "once queue cleaning"),
    ("sweep run finished (state saved; run again to continue)", "finished its round"),
    ("PLEX CHECK: missing in plex 3, stale 2", "3 missing in Plex, 2 stale"),
    ("PLEX CHECK: clean", "Nothing wrong found"),
    ("MEDIA CHECK: clean", "Nothing wrong found"),
    ("FLEET: 1 danger, 2 warning(s), 1 health error(s) on 3 instance(s)", "1 serious"),
    ("SPACE PAUSE: off (qbit_writes.space_pause.enabled); nothing held", "Settings → Rules"),
    ("INTEGRITY SCAN: needs storage.path_map (Radarr and Sonarr's paths as this machine sees them); nothing scanned",
     "Nothing scanned"),
    ("PLEX ADDEDAT: 3 put back, 1 FAILED", "3 dates put back, 1 failed"),
    ("no drift: live matches desired state and all invariants hold", "No edits in Radarr and Sonarr"),
    ("12 change(s) planned; invariants ok on the planned state.", "rank rules"),
    ("could not run audit: [Errno 2] No such file", "Library audit couldn't start"),
    ("verify failed (VERIFY FAILED - the sweep is locked. Why: radarr: Some.Movie (and 2 more))",
     "Config check failed"),
    ("verify failed after Apply (exit 2)", "Config check after Apply failed"),
]


class SummaryLines(unittest.TestCase):
    def test_every_line_is_plain(self):
        for raw, keep in LINES:
            out = S.summary_text(raw)
            self.assertIn(keep, out, raw)
            self.assertNotRegex(out, r"\b[A-Z]{2,}\b[ :]+[A-Z]{2,}\b", raw)     # no run of two capital words
            self.assertNotIn("--apply", out, raw)
            self.assertNotIn("python3", out, raw)
            self.assertNotIn("invariants", out, raw)

    def test_library_names_keep_their_case(self):
        self.assertTrue(S.summary_text("DRIFT: binhex-radarr: 48 differences from desired state")
                        .startswith("binhex-radarr: 48"))
        self.assertTrue(S.summary_text("radarr: 3 missing").startswith("radarr: 3"))
        self.assertEqual(S.summary_text("apply refuses"), "Apply refuses")

    def test_the_wrapped_verify_line_matches_inside(self):
        out = S.summary_text("verify failed (VERIFY FAILED - the sweep is locked. Why: radarr: x (and 2 more))")
        self.assertEqual(out, "Config check failed: the upgrade search waits. Why: radarr: x (and 2 more)")
        self.assertNotIn("VERIFY", out)

    def test_a_job_id_in_a_line_becomes_its_label(self):
        out = S.summary_text("TIMED OUT: audit ran past its 60-minute limit and was stopped")
        self.assertIn(S.job_label("audit")[0], out)
        self.assertNotIn("Audit ran", out)


class SweepStates(unittest.TestCase):
    CASES = [("running", "", "searching"), ("off", "turn it on under Settings → Schedule (it is off in the config)", "off"),
             ("stopped", "ended cleanly", "between runs"),
             ("stopped", "stopped from the status page; resumes after the next nightly config check passes",
              "stopped by you"),
             ("paused", "nightly verify", "paused"), ("paused", "a plan is being applied from the page", "paused"),
             ("waiting", "restarts at 14:20", "between runs"), ("waiting", "queue guard: 12 waiting", "waiting on a safety check"),
             ("stopping", "ending its batch for the nightly verify", "stopping"),
             ("error", "verify failed (VERIFY FAILED - the sweep is locked. Why: radarr: Some.Movie (and 2 more))",
              "held"), ("error", "STOP: queue not read", "error")]

    def test_words(self):
        for state, reason, word in self.CASES:
            w, plain, detail = S.sweep_reason_words(state, reason)
            self.assertEqual(w, word, (state, reason))
            self.assertTrue(plain, (state, reason))
            self.assertNotIn("VERIFY", plain)
            self.assertNotIn("nightly verify", plain)
            self.assertNotRegex(plain, r"\bstopped stopped\b|\bpaused nightly\b")

    def test_a_failed_check_names_why_and_keeps_the_line(self):
        w, plain, detail = S.sweep_reason_words(
            "error", "verify failed (VERIFY FAILED - the sweep is locked. Why: radarr: Some.Movie (and 2 more))")
        self.assertIn("the config check failed", plain)
        self.assertIn("radarr", plain)
        self.assertIn("VERIFY FAILED - the sweep is locked", detail)

    def test_an_unknown_reason_is_kept_not_invented(self):
        w, plain, detail = S.sweep_reason_words("stopped", "something new")
        self.assertIn("something new", plain.lower())

    def test_three_places_say_the_same_sentence(self):
        sw = {"enabled": True, "state": "error", "reason": self.CASES[-2][1], "blocked": self.CASES[-2][1]}
        word, plain, detail = S.sweep_reason_words("error", sw["reason"])
        block = S.render_sweep_block({"sweep": sw})
        task = S.render_sweep_task({"sweep": sw})
        self.assertIn(S._e(plain), block)
        self.assertIn(S._e(plain), task)
        self.assertIn(f">{word}<", block)
        self.assertIn(f">{word}</b>", task)
        self.assertEqual(S.sweep_pill("error", word).count(word), 1)
        # the stored state is untouched
        self.assertEqual(sw["state"], "error")

    def test_running_and_waiting_rows(self):
        h = S.render_sweep_task({"sweep": {"enabled": True, "state": "waiting", "reason": "restarts at 14:20"}})
        self.assertIn("starts again by itself at 14:20", h)
        self.assertNotIn("when it can", h)


class LastApply(unittest.TestCase):
    BASE = {"at": "2026-12-10T10:00:00", "by": "page"}

    def test_a_sentence_and_the_raw_line_in_a_fold(self):
        for raw, want in [("STOP: this plan was made with a different tool/data/config/overlay. Run plan again.",
                           "Nothing was applied: the settings or the rank data changed"),
                          ("STOP: radarr changed since the plan was made. Run plan again.",
                           "radarr was edited after this plan was made"),
                          ("STOP: BLOCKED before any write: radarr is newer than tested. Nothing was applied.",
                           "Nothing was applied: radarr is newer than tested."),
                          ("refused: the upgrade search is running: stop it after its batch",
                           "it pauses the search first")]:
            h = S.render_apply_state(dict(self.BASE, rc=None, summary=raw))
            self.assertIn(want, h, raw)
            m = re.search(r"<details[^>]*><summary>What Apply printed, line by line \(last 60\)</summary>(.*?)</details>",
                          h, re.S)
            self.assertTrue(m, raw)
            self.assertIn(S._e(raw), m.group(1))
            self.assertNotIn("STOP:", h.split("<details")[0])

    def test_a_passed_apply_reads_plainly(self):
        raw = "APPLY OK: invariants hold and a re-plan is empty. Next: python3 arrtool.py verify"
        h = S.render_apply_state(dict(self.BASE, rc=0, verify_rc=None, summary=raw, log=[raw]))
        self.assertIn("Every change was made and read back", h)
        self.assertNotIn("python3", h.split("<details")[0])
        self.assertIn(S._e(raw), h.split("<details")[1])

    def test_an_unknown_line_is_never_invented(self):
        h = S.render_apply_state(dict(self.BASE, rc=1, summary="something odd happened"))
        self.assertIn("Something odd happened", h)


if __name__ == "__main__":
    unittest.main()
