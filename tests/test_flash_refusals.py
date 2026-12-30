"""Flash banners, "Not done" pages and arrtool's refusals on the page: plain words first, the exact error kept under
them (never dropped, never cut at 300), a refusal the page wrote itself unchanged, and no link built from an error"""
import html
import re
import unittest
from types import SimpleNamespace

import os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import _testenv  # noqa: F401,E402
import service as S  # noqa: E402

LONG_500 = ("radarr: DELETE /api/v3/queue/12: HTTP 500 {\"message\":\"Object reference not set to an instance of an "
            "object.\",\"description\":\"System.NullReferenceException at NzbDrone.Core.Download.TrackedDownloads"
            ".TrackedDownloadService.GetTrackedDownload(String downloadId) in ./Radarr.Core/Download/TrackedDownloads"
            "/TrackedDownloadService.cs:line 77 at Radarr.Api.V3.Queue.QueueController.Remove(Int32 id)\"}")

# raw errors a flash or a "Not done" page can be handed, as raised today
RAW = (
    "the test failed: <urlopen error [Errno 111] Connection refused>",
    "Remove of Dune: radarr: DELETE /api/v3/queue/12: HTTP 500 {\"message\":\"boom\"}",
    LONG_500,
    "[Errno 13] Permission denied: '/config/instances.json'",
    "[Errno 28] No space left on device: '/config/state/service.json'",
    "radarr: <urlopen error [Errno -2] Name or service not known>",
    "radarr: HTTP Error 401: Unauthorized",
    "sonarr: GET /api/v3/system/status: HTTP 503 Service Unavailable",
    "radarr: GET /api/v3/movie/403: HTTP 404 Not Found",
    "STOP: radarr is protected: import it in the arr (Activity > Queue > Manual Import)",
    "radarr is protected: add the title in the arr itself",
    "STOP: kids is protected without \"rename\": true: its files are not renamed from here",
    "STOP: kids is protected: its files are not replaced from here (delete the file in the arr). Nothing was deleted",
    "STOP: relabel-files: kids is protected (Read only): its files' groups are never changed here",
    "STOP: BLOCKED: POST /command on radarr: Radarr 7.0.1 is newer than this tool was tested on (Radarr 6); it writes "
    "nothing there until decisions.allow_untested_arr_versions lists \"radarr 7\"",
    "STOP: BLOCKED: POST /command on protected instance radarr (no code path may write here)",
    "STOP: BLOCKED: DELETE /queue/3 on sonarr: not one of the page's safe commands",
    "STOP: queue-clean is running now (another run holds its lock); try again when it has finished",
    "STOP: qbit-tag is running now (another run holds its lock)",
    'STOP: no "plex" block in the config',
    "STOP: no seerr block in the config",
    "STOP: no sab block in the config",
    'STOP: no "plex", "jellyfin" or "emby" block in the config',
    "STOP: --page --apply needs --understood (the confirm page's tick box: \"I understand\"); nothing changed",
    "STOP: relabel-files --apply needs --understood (the confirm page's tick box: \"x\"); ",
    "STOP: kids: not a library in the config",
    "STOP: instance kids is not in the config",
    "Traceback (most recent call last):\n  File \"arrtool.py\", line 9\nKeyError: 'indexerId'",
    "sonarr: <urlopen error [SSL: CERTIFICATE_VERIFY_FAILED] certificate verify failed (_ssl.c:1129)>",
    "radarr: GET /api/v3/queue: timed out",
)
# raw words that must never be the plain line (they may sit in the exact error)
RAW_WORDS = ("<urlopen", "[Errno", "STOP:", "BLOCKED:", "is protected", "printed something", "Traceback",
             "allow_untested_arr_versions")
# refusals the page writes itself: unchanged, no exact error
OWN = ("tick \"I understand\" first: nothing was changed",
       "Apply needs a login: set a page password on Settings first",
       "pick the file first",
       "That password isn't right. Check Caps Lock and try again.")


def visible_outside_detail(h):
    """the text of html with the exact error (.errd) taken out"""
    h = re.sub(r"<small class=errd>.*?</small>", "", h, flags=re.S)
    h = re.sub(r"<details class=errd>.*?</details>", "", h, flags=re.S)
    return re.sub(r"<[^>]+>", "", h)


class FlashWords(unittest.TestCase):
    def test_every_raw_error_has_a_plain_line_and_keeps_the_exact_error(self):
        for raw in RAW:
            with self.subTest(raw=raw[:60]):
                t = S.flash_text(raw)
                plain, fix, detail = S.flash_err_parts(t)
                self.assertNotEqual(plain.strip(), raw.strip())
                self.assertTrue(detail)
                h = S.flash_html("", t)
                self.assertIn("class=errp", h)
                self.assertRegex(h, r"class=errd")
                self.assertLess(h.index("errp"), h.index("errd"))
                outside = visible_outside_detail(h)
                for w in RAW_WORDS:
                    self.assertNotIn(w, outside)

    def test_the_exact_error_is_not_cut_at_300(self):
        h = S.flash_html("", S.flash_text(LONG_500))
        self.assertIn("The exact error", h)
        self.assertIn("TrackedDownloadService.cs:line 77", h.replace("<wbr>", ""))   # wb_text: break chances only
        self.assertIn("<details class=errd>", h)               # a long one folds

    def test_flash_error_keeps_the_whole_message(self):
        # the stored flash is not cut at 300: a long exact error reaches error_detail_html whole and folds there
        svc = SimpleNamespace(lock=S.threading.Lock(), flash=S.collections.OrderedDict())
        msg = S.said_with("Plain words.", "x" * 1500 + " END")
        k = S.Service.flash_error(svc, msg)
        t = svc.flash[k]
        self.assertTrue(t.detail.endswith(" END"))
        self.assertIn("<details class=errd>", S.flash_html("", t))
        long_raw = S.flash_text(S.arrtool.redact(LONG_500 + " " + "y" * 600 + " TAIL"))
        self.assertIn("TAIL", S.flash_err_parts(long_raw)[2])

    def test_a_refusal_the_page_wrote_is_unchanged(self):
        for own in OWN:
            with self.subTest(own=own):
                h = S.flash_html("", S.flash_text(own))
                self.assertIn(S._e(own), h)
                self.assertNotIn("errd", h)

    def test_said_with_round_trips_through_flash_and_redact(self):
        msg = S.said_with("Plain words.", "raw: HTTP 500")
        t = S.flash_text(S.arrtool.redact(msg))
        self.assertEqual(str(t), "Plain words.")
        self.assertEqual(t.detail, "raw: HTTP 500")
        self.assertEqual(S.split_said("no detail"), ("no detail", ""))

    def test_no_link_is_built_from_the_error_text(self):
        evil = "radarr: <urlopen error [Errno 111] Connection refused> http://evil.example/x'><a href='//evil'"
        h = S.flash_html("", S.flash_text(evil))
        for href in re.findall(r"href='([^']*)'", h):
            self.assertTrue(href.startswith("/"), href)
            self.assertNotIn("evil", href)

    def test_a_note_is_never_translated(self):
        note = "Apply done: radarr: PUT /api/v3/customformat/12 sent"
        self.assertIn(S._e(note), S.flash_html(note))


class StopWords(unittest.TestCase):
    def test_read_only_says_read_only_and_names_the_library(self):
        for line, verb in (("kids is protected: import it in the arr (Activity > Queue > Manual Import)", "import"),
                           ("kids is protected: add the title in the arr itself", "add titles"),
                           ("kids is protected without \"rename\": true: its files are not renamed from here",
                            "rename"),
                           ("relabel-files: kids is protected (Read only): its files' groups are never changed here",
                            "relabel")):
            w = S.stop_line_words(line)
            self.assertTrue(w.startswith("kids is a Read only library"), w)
            self.assertIn(verb, w)
            self.assertIn("Settings → Libraries", w)

    def test_a_running_job_is_named_by_its_label(self):
        w = S.stop_line_words("queue-clean is running now (another run holds its lock)")
        self.assertTrue(w.startswith(S.job_label("queue-clean")[0]), w)
        self.assertNotIn("queue-clean", w)

    def test_stop_words_keeps_the_line_and_uses_the_exit_code_without_one(self):
        p, d = S.split_said(S.stop_words("noise\nSTOP: no seerr block in the config\n", rc=2, cmd="x"))
        self.assertIn("isn't set up yet", p)
        self.assertEqual(d, "no seerr block in the config")
        p, d = S.split_said(S.stop_words("", button="Why not", rc=2, cmd="why-not"))
        self.assertTrue(p.startswith("Why not: it refused or couldn't read something"), p)
        self.assertEqual(d, "why-not: exit code 2")
        self.assertNotIn("failed (exit", p)

    def test_an_unknown_stop_line_is_shown_as_it_is(self):
        p, d = S.split_said(S.stop_words("STOP: the plan file is older than the config", rc=2))
        self.assertEqual(p, "the plan file is older than the config")
        self.assertEqual(d, "")

    def test_tool_output_it_couldnt_read(self):
        p, d = S.split_said(S.tool_garbled_words("why-not"))
        self.assertIn("couldn't read from its own tool", p)
        self.assertNotIn("printed something", p)
        self.assertIn("why-not", d)


class ActErrors(unittest.TestCase):
    F = {"do": "queue-remove", "instance": "radarr", "title": "Dune", "label": "Remove…"}

    def test_every_error_leads_with_the_button_and_title(self):
        for e in (RuntimeError(S.stop_words("STOP: radarr: DELETE /api/v3/queue/12: HTTP 500 x", rc=2)),
                  RuntimeError(S.stop_words("", rc=1, cmd="queue-remove", wrote=True)),
                  ValueError("tick \"x\" first: nothing was changed"),
                  RuntimeError(S.tool_garbled_words("queue-remove", wrote=True)),
                  BlockingIOError(S.busy_words(None, 3)),
                  S.subprocess.TimeoutExpired("x", 1)):
            with self.subTest(e=type(e).__name__):
                w = S.act_error_words(self.F, e)
                self.assertTrue(w.startswith("Remove of Dune: "), w)
                self.assertNotIn("queue-remove failed", w)

    def test_a_write_that_timed_out_may_still_finish(self):
        w = S.act_error_words(self.F, S.subprocess.TimeoutExpired("x", 1))
        self.assertIn("may still finish", w)
        r = S.act_error_words(dict(self.F, do="releases"), S.subprocess.TimeoutExpired("x", 1))
        self.assertIn("Nothing was changed", r)

    def test_busy_words_say_nothing_was_sent(self):
        self.assertIn("nothing was sent", S.busy_words("Explain"))
        self.assertIn("nothing was sent", S.busy_words(None, 3))


class Pages(unittest.TestCase):
    def test_api_caller_refusals_lead_with_plain_words(self):
        for raw, want in (("use POST", "only works from a button"), ("method not allowed", "only works from a button"),
                          ("cross-origin request refused: this button was sent from a page at another address than "
                           "this one.", "its own address"),
                          ("send the form with a Content-Length", "didn't arrive whole"),
                          ("request too large", "didn't arrive whole")):
            with self.subTest(raw=raw):
                h = html.unescape(S.refusal_html(raw))
                self.assertIn(want, h)
                self.assertLess(h.index("errp"), h.index("errd"))
                self.assertIn(raw, h)                       # the API caller's words kept as the exact error

    def test_error_page_titles(self):
        h = S.Handler.__new__(S.Handler)
        h.path, h.headers = "/x", {"Accept": "text/html", "Referer": ""}
        h.command, h._readable = "POST", True              # logged in: a visitor who isn't gets the words alone
        body, _ = S.Handler._error_page(h, 400, "use POST", "text/plain")
        body = html.unescape(body)
        self.assertIn("Not done", body)
        h.command = "GET"
        body, _ = S.Handler._error_page(h, 400, "area: one of the To fix areas, or all", "text/plain")
        body = html.unescape(body)
        self.assertIn("Can't show this", body)
        self.assertIn("That To fix list doesn't exist", body)

    def test_send_error_adds_a_plain_sentence(self):
        for code in (431, 414, 501):
            self.assertTrue(S.SEND_ERROR_WORDS[code].endswith("."))


class SafeMode(unittest.TestCase):
    def test_banner_leads_plain_with_no_path(self):
        why = "/config/instances.json is not valid JSON: Expecting ',' delimiter: line 24 column 3 (char 512)"
        old = S.SAFE_MODE_FN
        try:
            S.SAFE_MODE_FN = lambda: {"why": why, "path": "/config/instances.json", "restarting": False}
            h = S.safe_mode_html()
        finally:
            S.SAFE_MODE_FN = old
        first = re.sub(r"<[^>]+>", "", h.split("<span class=errp>", 1)[1].split("</span>", 1)[0])
        self.assertNotIn("/", first.replace("Settings → General → Roll back…", ""))
        self.assertIn("instances.json, line 24: a comma is missing", h)
        self.assertIn("Expecting &#x27;,&#x27; delimiter", h)       # the parser's text kept, small

    def test_refusals_do_not_repeat_the_cause(self):
        self.assertNotIn("(", S.SAFE_MODE_REFUSAL)
        self.assertEqual(S.stop_line_words("safe mode: not run while the config is refused (x)"), S.SAFE_MODE_REFUSAL)


class RunNow(unittest.TestCase):
    def svc(self, enabled=True, last=None):
        now = S.datetime.datetime(2026, 12, 12, 14, 5)
        s = SimpleNamespace(queue=[], running=None, run_now_at={"fleet": last} if last else {}, manual=set(),
                            lock=S.threading.Lock(), safe_mode=None, clock=lambda: now,
                            job_spec=lambda n: {"enabled": enabled}, job_waits_setup=lambda n: False,
                            log=lambda n: SimpleNamespace(write=lambda t: 0))
        return s

    def test_refusals_name_the_job_by_its_label(self):
        with self.assertRaises(ValueError) as cm:
            S.Service.run_now(self.svc(enabled=False), "fleet")
        p, d = S.split_said(str(cm.exception))
        self.assertTrue(p.startswith(S.job_label("fleet")[0]), p)
        self.assertNotIn("service.jobs", p)
        self.assertEqual(d, "service.jobs.fleet.enabled")
        with self.assertRaises(ValueError) as cm:
            S.Service.run_now(self.svc(last=S.datetime.datetime(2026, 12, 12, 14, 2)), "fleet", 600)
        self.assertIn("at 14:02", str(cm.exception))
        self.assertIn("wait until 14:12", str(cm.exception))
        self.assertNotIn("fleet", str(cm.exception))


class Leftovers(unittest.TestCase):
    def test_is_not_set_is_an_unset_key(self):
        for t in ("environment variable PLEX_TOKEN (the Plex token) is not set",
                  "environment variable (api_key_env not set) (the Seerr API key) is not set"):
            self.assertEqual(S.error_words(t).kind, "unset", t)
        self.assertNotEqual(S.error_words("connection.cache_pool is not set").kind, "unset")

    def test_apps_check_count_has_no_zero_counts(self):
        ew = S.problem_words("fleet problems",
                             "FLEET: 0 danger, 1 warning(s), 0 health error(s) on 2 library(ies); 3 not reachable")
        self.assertIn("1 warning across 2 libraries", ew.said)
        self.assertNotIn("0 ", ew.said)
        self.assertTrue(ew.detail.startswith("FLEET:"))

    def test_status_shows_queue_cleaning_once(self):
        st = {"problems": [{"key": "queue clean safety stop", "msg": "SAFETY STOP: 14 of 18 downloads would be "
                            "removed, more than the limit of 5 a run. Nothing was removed.", "since": "2026-12-12T10:00"}],
              "jobs": {"queue-clean": {"enabled": True, "rc": 1, "fails": 1, "last": "2026-12-12T10:00",
                                       "summary": "SAFETY STOP: 14 of 18 downloads would be removed"}}}
        broken = S.status_lists(st)[0]
        self.assertEqual(sum("Queue cleaning" in b for b in broken), 1, broken)

    def test_apply_failed_leads_plain(self):
        st = {"apply_failed": "APPLY FAILED: radarr: PUT /customformat/12: HTTP 500 Internal Server Error"}
        row = next(b for b in S.status_lists(st)[0] if "Apply failed" in b)
        outside = visible_outside_detail(row)
        self.assertNotIn("PUT /customformat", outside)
        self.assertIn("PUT /customformat/12", row.replace("<wbr>", ""))
        # the row's button is Run plan again: the words say the same, not "check again"
        self.assertIn("then run plan again.", row)
        self.assertNotIn("then check again", row)

    def test_to_fix_apply_failed_ends_on_run_plan_again(self):
        # To fix → Broken now words the alert like Status: its button is Run plan again
        ew = S.problem_words("apply from the page failed",
                             "APPLY FAILED: radarr: PUT /customformat/12: HTTP 500 Internal Server Error")
        self.assertIn("then run plan again.", ew.said)
        self.assertNotIn("check again", ew.said)
        self.assertNotIn("APPLY FAILED", ew.detail)
        self.assertIn("PUT /customformat/12", ew.detail)

    def test_tasks_apps_check_count_in_words(self):
        # Tasks' result column words the Apps check's count line the way Status does, no "0 ..." counts
        t = S.summary_text("FLEET: 0 danger, 1 warning(s), 0 health error(s) on 2 library(ies); 3 not reachable")
        self.assertEqual(t, "1 warning across 2 libraries. 3 libraries couldn't be read: their rows on Apps say why.")
        self.assertEqual(S.summary_text("FLEET: 0 danger, 0 warning(s), 0 health error(s) on 2 library(ies)"),
                         "Nothing wrong on the 2 libraries it read.")

    def test_tasks_queue_stop_in_words(self):
        # queue cleaning's SAFETY STOP on Tasks: the plain sentence, arrtool's line kept as the exact error
        line = "SAFETY STOP (nothing removed there): radarr: 14 downloads would go (limit 5)"
        ew = S.last_run_words("queue-clean", {"summary": line, "rc": 1})
        self.assertIn("Nothing was removed", ew.head)
        self.assertNotIn("SAFETY STOP", ew.head)
        self.assertEqual(ew.detail, line)


if __name__ == "__main__":
    unittest.main()
