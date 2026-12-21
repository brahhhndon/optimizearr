"""1.1.0 PR 7, fewer page loads: the JS_POSTS routes' in-place shapes and JSON answers (the same redirect as before
without the script's header), the confirm dialog (service.confirm_dialog, off by default; framing only for a confirm
page the dialog asked for), and the schedule preview. Offline.
Run: python3 -m unittest tests.test_fewer_page_loads -v"""
import json, os, re, sys, unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)
sys.path.insert(0, ROOT)
import _testenv  # noqa: E402,F401  each test starts clean (tests/_testenv.py)
import datetime  # noqa: E402
import service as S  # noqa: E402
import test_viewer_rollback as OX  # noqa: E402

FETCH = {"Sec-Fetch-Site": "same-origin", "Sec-Fetch-Mode": "same-origin", "Sec-Fetch-Dest": "empty"}
JS = dict(FETCH, **{S.SCRIPT_HEADER: "1", "Accept": "application/json"})
JS_PLAIN = {S.SCRIPT_HEADER: "1", "Accept": "application/json"}          # plain HTTP: no Fetch Metadata
PRESS = {"Sec-Fetch-Site": "same-origin", "Sec-Fetch-Mode": "navigate", "Sec-Fetch-User": "?1",
         "Sec-Fetch-Dest": "document"}
FRAME = {"Sec-Fetch-Site": "same-origin", "Sec-Fetch-Mode": "navigate", "Sec-Fetch-User": "?1",
         "Sec-Fetch-Dest": "iframe"}


def csp_parts(csp):
    return {p.split()[0]: p.split()[1:] for p in (x.strip() for x in csp.split(";")) if p}


# ---------------------------------------------------------------- the shapes script may send
class Shapes(unittest.TestCase):
    def test_every_route_is_one_the_page_takes(self):
        # Search now and a legacy label's Up / Down take an exact shape only (their own tests below and in
        # test_review4_updown)
        for p in S.JS_POSTS - {S.SEARCH_NOW_POST, S.LEGACY_STEP_POST, S.RANK_PLACE_POST}:
            self.assertEqual(S.script_form_refusal(p, {"days": "30", "id": "x", "job": "audit", "do": "up",
                                                       "back": "organize", "group": "g", "tier": "lq",
                                                       "name": "n", "theme": "light"}), "", p)
        self.assertEqual(S.script_form_refusal(S.SEARCH_NOW_POST, {"do": "search", "instance": "radarr",
                                                                   "item": "1"}), "")
        self.assertEqual(S.script_form_refusal(S.LEGACY_STEP_POST, {"do": "up", "instance": "radarr",
                                                                    "key": "legacy264"}), "")
        # 1.1.2 preview: an x265 rank's Up, Down and Place (the Ladder, Organize) take their own fields only
        self.assertEqual(S.script_form_refusal(S.RANK_PLACE_POST, {"do": "up", "instance": "sonarr",
                                                                   "key": "megusta"}), "")
        self.assertTrue(S.script_form_refusal("/changes/discard", {}))
        self.assertTrue(S.script_form_refusal(S.ACT_POST, {"do": "search"}))

    def test_hide(self):
        ok = S.script_form_refusal
        for d in S.FIX_IGNORE_DAYS:
            self.assertEqual(ok("/fix/ignore", {"id": "a:b", "days": d}), "", d)
        self.assertTrue(ok("/fix/ignore", {"id": "a:b", "days": "3"}))
        # part 2 (2026-12-18): Setup's "No thanks" and a review card's Hide go in place too; "No private trackers"
        # (an answer the wizard reads) stays a page load
        self.assertEqual(ok("/fix/ignore", {"id": S.PHONE_ALERTS_ID, "days": "forever"}), "")
        self.assertTrue(ok("/fix/ignore", {"id": S.PHONE_ALERTS_ID, "days": "30"}))
        self.assertTrue(ok("/fix/ignore", {"id": S.PRIVATE_TRACKERS_ID, "days": "forever"}))
        self.assertEqual(ok("/fix/ignore", {"id": "a:b", "days": "30", "review": "group", "i": "1"}), "")
        self.assertTrue(ok("/fix/ignore", {"id": "a:b", "days": "30", "review": "nope", "i": "1"}))
        self.assertTrue(ok("/fix/ignore", {"id": "a:b", "days": "30", "review": "group", "i": "x"}))

    def test_run_now_only_read_only_jobs(self):
        # the read-only checks Run all and a re-check queue (recheck_ok_job); never detect-deletions, which sends
        # Refresh to the arrs, nor backup, posters or profile-templates: their Run now stays a page load
        for j in S.RUN_NOW:
            self.assertEqual(S.script_form_refusal("/jobs/run", {"job": j}) == "", S.recheck_ok_job(j), j)
        for j in S.RECHECK_NOT_CHECKS:
            self.assertTrue(S.script_form_refusal("/jobs/run", {"job": j}), j)
        self.assertTrue(S.script_form_refusal("/jobs/run", {"job": "detect-deletions"}))
        # part 2: Run all, Check all again and Check again (each queues read-only checks only)
        for j in ("run-all-checks", "run-all-fix", "run-all-old", "run-all-update", "run-all-fold-0", S.RECHECK_APPS):
            self.assertEqual(S.script_form_refusal("/jobs/run", {"job": j}), "", j)
        for j in ("sweep", "queue-clean", "repair-imports", "run-all-sweep", "", "apply"):
            self.assertTrue(S.script_form_refusal("/jobs/run", {"job": j}), j)

    def test_ranks_and_staging(self):
        ok = S.script_form_refusal
        for d in ("up", "down", "place"):       # part 2 (decision 9): Place too
            self.assertEqual(ok(S.CTIER_POST, {"do": d, "instance": "radarr", "key": "x"}), "")
        for d in ("add", "edit", "remove", ""):
            self.assertTrue(ok(S.CTIER_POST, {"do": d}), d)
        self.assertEqual(ok(S.LEGACY_POST, {"key": "k", "instance": "radarr", "place": "t1", "back": "organize"}), "")
        self.assertTrue(ok(S.LEGACY_POST, {"instance": "radarr", "preset": "low", "back": "organize"}))
        self.assertTrue(ok(S.LEGACY_POST, {"key": "k", "instance": "radarr", "place": "t1"}))     # Ranks' own block
        self.assertEqual(ok("/changes/move", {"group": "SEV", "tier": "t1"}), "")
        self.assertTrue(ok("/changes/move", {"group": "SEV"}))
        self.assertEqual(ok(S.FMTKEEP_POST, {"instance": "radarr", "name": "x", "choice": "keep"}), "")
        self.assertEqual(ok(S.FMTKEEP_POST, {"instance": "radarr", "all": "1", "choice": "keep"}), "")   # Keep all
        self.assertTrue(ok(S.FMTKEEP_POST, {"instance": "radarr", "all": "1", "choice": "zero"}))
        # Use the recommendations (the owner's answer of 2026-12-18): in place, the form names at most a library
        self.assertEqual(ok(S.FMTKEEP_POST, {"all": "recommended"}), "")
        self.assertEqual(ok(S.FMTKEEP_POST, {"all": "recommended", "instance": "radarr"}), "")
        for bad in ({"all": "recommended", "name": "x"}, {"all": "recommended", "choice": "zero"},
                    {"all": "recommended", "back": "/x"}, {"all": "everything"}):
            self.assertTrue(ok(S.FMTKEEP_POST, bad), bad)
        # the typed Score override and Decision forms; Setup's focused card goes on to Run plan, so it stays a page
        self.assertEqual(ok("/changes/score", {"instance": "radarr", "key": "x", "value": "5"}), "")
        self.assertEqual(ok("/changes/decision", {"key": "require_x264_text", "enabled": "on"}), "")
        self.assertTrue(ok("/changes/decision", {"key": "require_x264_text", "enabled": "on", "then": "plan"}))
        # the bulk bars: their ticked rows are checked by their handlers
        self.assertEqual(ok(S.BULK_HIDE_POST, {"back": "/fix"}), "")
        self.assertEqual(ok(S.BULK_HIDE_POST, {"days": "forever"}), "")
        self.assertTrue(ok(S.BULK_HIDE_POST, {"days": "7"}))
        self.assertEqual(ok(S.BULK_POST, {"variant": "Keep"}), "")
        self.assertTrue(ok(S.BULK_POST, {"variant": "other"}))          # 1.1.1: a style's name passes (Capital first)
        self.assertEqual(ok(S.SETUP_HIDE_POST, {}), "")

    def test_never_a_write_a_confirm_a_switch_or_a_config_save(self):
        never = (set(S.REPORT_ONLY_POSTS) | set(S.SETTINGS_POSTS) | set(S.OPS_POSTS) | set(S.IMPORT_POSTS) |
                 set(S.BULK_SETUP_POSTS) | set(S.SAFE_MODE_POSTS) |
                 {S.APPLY_POST, S.ACT_POST, S.WIZARD_POST, S.WEBHOOK_POST, S.BUNDLE_POST, S.CONFIG_POST, S.REC_POST,
                  S.FIX_BULK_ACT_POST, "/changes/plan", "/changes/discard", "/changes/remove",
                  S.CONVERT_POST, S.TEMPLATE_POST, "/changes/profile", "/login", "/logout"})
        self.assertEqual(S.JS_POSTS & never, set())
        # every one is a route the page takes, and each writes only this tool's state or a staged change, but the one
        # exception the owner approved on 2026-12-18: Search now's own route (an arr's search, /act's own code)
        own_state = {S.WIDTH_POST, S.THEME_POST, "/fix/ignore", "/jobs/run", "/api/stop-sweep", S.BULK_HIDE_POST,
                     S.SETUP_HIDE_POST}
        for p in S.JS_POSTS - own_state - S.JS_APP_WRITES:
            self.assertIn(p, S.CHANGE_POSTS, p)
            self.assertEqual(S.RECHECK_POSTS[p][1], S._STAGES_ONLY, p)
        for p in own_state:
            self.assertEqual(S.RECHECK_POSTS[p][0], (), p)
        self.assertEqual(S.JS_APP_WRITES, frozenset({S.SEARCH_NOW_POST}))


class Marking(unittest.TestCase):
    def test_forms_that_fit_are_marked(self):
        hide = S.post_form("/fix/ignore", {"id": "a:b", "days": "30"}, "Hide 30 days")
        setup = S.post_form("/fix/ignore", {"id": S.PHONE_ALERTS_ID, "days": "forever"}, "No thanks")
        run = S.post_form("/jobs/run", {"job": "audit"}, "Run now")
        run_all = S.post_form("/jobs/run", {"job": "run-all-checks"}, "Run all")
        up = S.post_form(S.CTIER_POST, {"do": "up", "instance": "radarr", "key": "x"}, "Up")
        add = S.post_form(S.CTIER_POST, {"do": "add", "instance": "radarr"}, "Add…")
        typed = "<form class=frow method=post action='/changes/move'><input name=group><button>Stage</button></form>"
        apply_ = S.post_form(S.APPLY_POST, {"plan": "x"}, "Apply…")
        out = S.inplace_forms(hide + setup + run + run_all + up + add + typed + apply_)
        forms = re.findall(r"<form\b[^>]*>", out)
        # part 2: Setup's "No thanks" and Run all go in place too
        self.assertEqual([("data-inplace" in f) for f in forms], [True, True, True, True, True, False, False, False])
        self.assertNotIn("data-dialog", out)
        # detect-deletions' Run now sends Refresh to the arrs: never in place
        dd = S.post_form("/jobs/run", {"job": "detect-deletions"}, "Run now")
        self.assertNotIn("data-inplace", S.inplace_forms(dd))

    def test_dialog_marks_only_act_confirms(self):
        conf = next(iter(S.CONFIRM_ACTS))
        a = (f"<form class=inline method=post action='/act'><input type=hidden name='do' value='{conf}'>"
             "<button>Go…</button></form>")
        b = ("<form class=inline method=post action='/act'><input type=hidden name='do' value='search'>"
             "<button>Search now</button></form>")
        self.assertNotIn("search", S.CONFIRM_ACTS)
        self.assertNotIn("data-dialog", S.inplace_forms(a + b))
        out = S.inplace_forms(a + b, dialog=True)
        self.assertEqual(out.count("data-dialog"), 1)
        self.assertIn(f"value='{conf}'><button>Go…</button></form>", out.split("data-dialog")[1])

    def test_framed_confirm_html(self):
        body = ("<!doctype html><html lang=en data-theme=dark><body><a href='/x'>x</a><form method=post action='/y'>"
                "<button>Go</button></form><a target=_blank href='https://e'>e</a></body></html>")
        out = S.framed_confirm_html(body)
        self.assertIn("<html data-in-dialog lang=en", out)
        self.assertIn("<a target=_top href='/x'>", out)
        self.assertIn("<form target=_top method=post", out)
        self.assertIn("<a target=_blank href='https://e'>", out)          # a link that says where it opens keeps it
        self.assertNotIn("<script", out)


# ---------------------------------------------------------------- the routes, over HTTP
class Routes(OX.Base):
    """the page has no login in these tests, so every request is the owner's"""

    def setUp(self):
        super().setUp()
        self.go()

    def post(self, path, form, h):
        return self.req("POST", path, dict(self.origin, **h), form)

    def js(self, path, form, h=JS):
        code, body, hd = self.post(path, form, h)
        self.assertEqual(hd.get("Content-Type"), "application/json", (path, body))
        return code, json.loads(body)

    def test_hide_and_show_again_in_place(self):
        code, a = self.js("/fix/ignore", {"id": "groups:SEV", "days": "30", "back": "/fix"})
        self.assertEqual(code, 200)
        self.assertTrue(a["ok"])
        self.assertTrue(a["hidden"])
        self.assertIn("groups:SEV", self.svc.ignored)
        self.assertEqual(a["undo"]["path"], "/fix/ignore")
        self.assertEqual(a["undo"]["fields"], {"id": "groups:SEV", "days": "0", "back": "/fix"})
        self.assertIn(a["undo"]["path"], S.JS_POSTS)
        # the toast's Undo is that same form: Show again, in place too, with no Undo of its own
        code, a = self.js(a["undo"]["path"], a["undo"]["fields"], JS_PLAIN)
        self.assertEqual(code, 200)
        self.assertTrue(a["ok"])
        self.assertIsNone(a["undo"])
        self.assertNotIn("groups:SEV", self.svc.ignored)

    def test_hide_without_script_is_as_before(self):
        for h in ({"Accept": "text/html"}, dict(PRESS, Accept="text/html")):
            code, _, hd = self.post("/fix/ignore", {"id": "groups:SEV", "days": "30"}, h)
            self.assertEqual(code, 303, h)
            self.assertIn("msg=", hd["Location"])

    def test_a_shape_script_may_not_send_is_refused_and_nothing_changes(self):
        for path, form in (("/fix/ignore", {"id": S.PRIVATE_TRACKERS_ID, "days": "forever"}),
                           ("/fix/ignore", {"id": "groups:SEV", "days": "30", "review": "groups", "i": "x"}),
                           ("/jobs/run", {"job": "run-all-nope"}), ("/jobs/run", {"job": "queue-clean"}),
                           (S.CTIER_POST, {"do": "add", "instance": "radarr", "key": "x"}),
                           (S.LEGACY_POST, {"instance": "radarr", "preset": "low", "back": "organize"}),
                           (S.FMTKEEP_POST, {"all": "recommended", "name": "x", "choice": "zero"}),
                           ("/changes/decision", {"key": "require_x264_text", "enabled": "on", "then": "plan"}),
                           ("/changes/move", {"group": "SEV"})):
            code, a = self.js(path, form)
            self.assertEqual(code, 403, (path, form))
            self.assertFalse(a["ok"])
            self.assertIn("Nothing was done", a["error"])
        self.assertEqual(self.svc.ignored.get(S.PRIVATE_TRACKERS_ID), None)
        self.assertNotIn("queue-clean", self.svc.queue)
        self.assertEqual(self.svc.changes_status()["describe"], [])

    def test_script_never_confirms_on_these_routes(self):
        for path, form in (("/fix/ignore", {"id": "groups:SEV", "days": "30", "confirmed": "1"}),
                           ("/changes/move", {"group": "SEV", "tier": "t1", "understood": "1"})):
            code, _, _ = self.post(path, form, JS)
            self.assertEqual(code, 403, path)
        self.assertNotIn("groups:SEV", self.svc.ignored)

    def test_run_now_in_place(self):
        code, a = self.js("/jobs/run", {"job": "audit", "back": "/system/tasks"})
        self.assertEqual(code, 200)
        self.assertTrue(a["ok"])
        self.assertEqual(a["job"], "audit")
        self.assertIn("audit", self.svc.queue)
        # its once-every limit is the same, said as JSON
        code, a = self.js("/jobs/run", {"job": "audit"})
        self.assertIn(code, (200, 429))
        # without the script's header: as before (a redirect for a page, JSON for an API client)
        code, _, hd = self.post("/jobs/run", {"job": "drift"}, {"Accept": "text/html"})
        self.assertEqual(code, 303)
        code, body, _ = self.post("/jobs/run", {"job": "verify"}, {})
        self.assertEqual(json.loads(body)["message"], "verify queued")

    def test_stop_sweep_in_place(self):
        code, a = self.js("/api/stop-sweep", {})
        self.assertEqual(code, 200)
        self.assertTrue(a["ok"])
        self.assertTrue(a["stop_requested"])
        self.assertIn("Stop requested", a["message"])
        self.assertEqual(self.post("/api/stop-sweep", {}, {"Accept": "text/html"})[0], 303)

    def test_staging_in_place(self):
        code, a = self.js("/changes/move", {"group": "SEV", "tier": "t1"})
        self.assertEqual(code, 200, a)
        self.assertTrue(a["ok"])
        self.assertIn("Staged", a["message"])
        self.assertEqual(a["link"], {"href": "/changes", "label": "Changes"})
        self.assertEqual(len(self.svc.changes_status()["describe"]), 1)
        # a refusal is JSON too, its words redacted, nothing staged
        code, a = self.js("/changes/move", {"group": "SEV", "tier": "no-such-tier"})
        self.assertEqual(code, 400)
        self.assertFalse(a["ok"])
        self.assertTrue(a["error"])
        self.assertEqual(len(self.svc.changes_status()["describe"]), 1)
        # without the header: the same redirect as before
        code, _, hd = self.post("/changes/move", {"group": "TAoE", "tier": "t1"}, {"Accept": "text/html"})
        self.assertEqual(code, 303)
        self.assertIn("/changes?at=staged", hd["Location"])

    def test_pages_mark_their_in_place_forms(self):
        page = self.req("GET", "/system/tasks", {"Accept": "text/html"})[1].decode()
        self.assertIn("action='/jobs/run'", page)
        self.assertRegex(page, r"action='/jobs/run' data-inplace>")
        self.assertNotIn("data-dialog", page)
        self.assertNotIn(S.DIALOG_META, page)


# ---------------------------------------------------------------- the confirm dialog
class Dialog(OX.Base):
    def page(self, h):
        code, body, hd = self.req("GET", "/system/tasks", dict({"Accept": "text/html"}, **h))
        self.assertEqual(code, 200)
        return body.decode(), hd

    def logout(self, h):
        return self.req("POST", "/logout", dict(self.origin, Accept="text/html", **h), {})

    def test_off_by_default(self):
        self.assertIs(S.service_config({})["confirm_dialog"], False)
        on = {"confirm_dialog": True, "fetch_metadata_gate": "enforce"}
        self.assertIs(S.service_config({"service": on})["confirm_dialog"], True)
        # never in report mode (the default): script on the page could press the framed confirm, and only enforce
        # refuses a confirm no person pressed
        for gate in ({}, {"fetch_metadata_gate": "report"}):
            with self.assertRaisesRegex(ValueError, 'confirm_dialog needs service.fetch_metadata_gate "enforce"'):
                S.service_config({"service": dict(gate, confirm_dialog=True)})
        self.assertIs(S.service_config({"service": {"confirm_dialog": False}})["confirm_dialog"], False)
        for bad in ("yes", 1, None, "true"):
            with self.assertRaisesRegex(ValueError, "confirm_dialog", msg=bad):
                S.service_config({"service": {"confirm_dialog": bad}})
        self.assertIn("confirm_dialog", S.SERVICE_KEYS)
        self.go()
        body, hd = self.page(PRESS)
        self.assertNotIn(S.DIALOG_META, body)
        self.assertEqual(hd["Content-Security-Policy"], S.CSP_SCRIPT)
        # a confirm the iframe asks for stays unframeable while it is off
        code, body, hd = self.logout(FRAME)
        self.assertEqual(code, 200)
        self.assertEqual(hd["X-Frame-Options"], "DENY")
        self.assertEqual(hd["Content-Security-Policy"], S.CSP)
        self.assertNotIn(b"target=_top", body)

    def test_on_needs_fetch_metadata(self):
        self.go(confirm_dialog=True, fetch_metadata_gate="enforce")
        body, hd = self.page({})                          # plain HTTP: no Fetch Metadata, no dialog
        self.assertNotIn(S.DIALOG_META, body)
        self.assertEqual(hd["Content-Security-Policy"], S.CSP_SCRIPT)
        body, hd = self.page(PRESS)
        self.assertIn(S.DIALOG_META, body)
        self.assertIn(S.script_html() + S.DIALOG_META, body)
        self.assertEqual(hd["Content-Security-Policy"], S.CSP_SCRIPT_DIALOG)
        self.assertEqual(hd["X-Frame-Options"], "DENY")    # the page itself is never framed
        p = csp_parts(hd["Content-Security-Policy"])
        self.assertEqual(p["frame-src"], ["'self'"])
        self.assertEqual(p["frame-ancestors"], ["'none'"])
        self.assertEqual(p["script-src"], ["'self'"])
        # a 304 for that page repeats the CSP it was sent with (asserted, never skipped: a 200 here fails)
        code, _, hd2 = self.req("GET", "/system/tasks", dict({"Accept": "text/html", "If-None-Match": hd["ETag"]},
                                                              **PRESS))
        self.assertEqual(code, 304)
        self.assertEqual(hd2["Content-Security-Policy"], S.CSP_SCRIPT_DIALOG)

    def test_off_in_report_mode_even_if_the_config_check_is_passed_by(self):
        # the page checks too: a service whose config holds confirm_dialog in report mode shows no dialog and frames
        # no confirm
        self.go(confirm_dialog=True, fetch_metadata_gate="report")
        body, hd = self.page(PRESS)
        self.assertNotIn(S.DIALOG_META, body)
        self.assertEqual(hd["Content-Security-Policy"], S.CSP_SCRIPT)
        code, body, hd = self.logout(FRAME)
        self.assertEqual(hd["X-Frame-Options"], "DENY")
        self.assertNotIn(b"data-in-dialog", body)

    def test_only_a_confirm_page_is_framed(self):
        self.go(confirm_dialog=True, fetch_metadata_gate="enforce")
        code, body, hd = self.logout(FRAME)
        self.assertEqual(code, 200)
        page = body.decode()
        self.assertTrue(S.CONFIRM_PAGE_RX.search(page))
        self.assertEqual(hd["X-Frame-Options"], "SAMEORIGIN")
        self.assertEqual(hd["Content-Security-Policy"], S.CSP_FRAMED)
        p = csp_parts(hd["Content-Security-Policy"])
        self.assertEqual(p["frame-ancestors"], ["'self'"])
        self.assertNotIn("script-src", p)                 # the confirm page still loads no script
        self.assertNotIn("<script", page)
        self.assertIn("<html data-in-dialog", page)
        self.assertRegex(page, r"<form target=_top class=inline method=post action='/logout'>")
        self.assertNotRegex(page, r"<form(?![^>]*target=)")
        # the same confirm asked for as a page, or from another site's frame: not framed
        for h in (PRESS, dict(FRAME, **{"Sec-Fetch-Site": "cross-site"}), dict(FRAME, **{"Sec-Fetch-Dest": "embed"})):
            code, body, hd = self.logout(h)
            self.assertEqual(hd["X-Frame-Options"], "DENY", h)
            self.assertIn("frame-ancestors 'none'", hd["Content-Security-Policy"], h)
            self.assertNotIn(b"data-in-dialog", body)
        # any other page, even one the frame asks for: never framed
        body, hd = self.page(dict(FRAME))
        self.assertEqual(hd["X-Frame-Options"], "DENY")
        self.assertIn("frame-ancestors 'none'", hd["Content-Security-Policy"])
        code, _, hd = self.req("GET", "/api/status", FRAME)
        self.assertEqual(hd["X-Frame-Options"], "DENY")

    def test_the_framed_confirm_still_needs_a_press(self):
        self.go(confirm_dialog=True, fetch_metadata_gate="enforce")
        # the dialog's Confirm is a top-level navigation a person pressed: it goes through
        code, _, hd = self.req("POST", "/logout", dict(self.origin, Accept="text/html", **PRESS), {"confirmed": "1"})
        self.assertEqual(code, 303)
        # a script's confirm from the page (or the frame) is refused, as everywhere
        for h in (dict(JS, Accept="text/html"), dict(FRAME, **{"Sec-Fetch-User": "?0"}, Accept="text/html")):
            code, _, _ = self.req("POST", "/logout", dict(self.origin, **h), {"confirmed": "1"})
            self.assertEqual(code, 403, h)

    def test_an_act_confirm_that_cant_open_says_why_in_the_frame(self):
        self.go(confirm_dialog=True, fetch_metadata_gate="enforce")
        conf = next(iter(S.CONFIRM_ACTS))
        h = dict(self.origin, Accept="text/html", **FRAME)
        code, body, hd = self.req("POST", S.ACT_POST, h, {"do": conf, "instance": "radarr", "back": "/fix"})
        self.assertEqual(code, 200)
        page = body.decode()
        self.assertTrue(S.CONFIRM_PAGE_RX.search(page))
        self.assertIn("This can't be done now", page)
        self.assertIn("page password", page)
        self.assertNotIn("name=confirmed", page)            # nothing to confirm: no button
        self.assertEqual(hd["X-Frame-Options"], "SAMEORIGIN")
        # the same press as a page: the redirect with its reason, as before
        h = dict(self.origin, Accept="text/html", **PRESS)
        self.assertEqual(self.req("POST", S.ACT_POST, h, {"do": conf, "instance": "radarr", "back": "/fix"})[0], 303)


# ---------------------------------------------------------------- the schedule preview
class SchedulePreview(OX.Base):
    NOW = datetime.datetime(2026, 12, 16, 12, 0)        # a Wednesday

    def test_words_and_next_run(self):
        p = S.schedule_preview
        got = p("audit", {"kind": "at", "at": "04:20"}, self.NOW)
        self.assertEqual(got, {"ok": True, "words": "daily at 04:20", "next": "Thu 17 Dec 04:20"})
        got = p("audit", {"kind": "at", "at": "13:00", "wd": "sun"}, self.NOW)
        self.assertEqual(got, {"ok": True, "words": "every Sun at 13:00", "next": "Sun 20 Dec 13:00"})
        got = p("audit", {"kind": "cron", "cron": "*/15 * * * *"}, self.NOW)
        self.assertEqual(got["next"], "Wed 16 Dec 12:15")
        self.assertIn("cron */15", got["words"])
        got = p("audit", {"kind": "every", "every": "30", "unit": "minutes"}, self.NOW)
        self.assertTrue(got["ok"])
        self.assertIn("every 30 minutes", got["words"])
        self.assertIsNone(got["next"])

    def test_the_saves_own_refusals(self):
        p = S.schedule_preview
        for q, words in (({"kind": "at", "at": "25:00"}, "03:30"), ({"kind": "at", "at": "04:00", "wd": "xyz"},
                                                                   "day of the week"),
                         ({"kind": "every", "every": "500", "unit": "hours"}, "0.25 to 168"),
                         ({"kind": "cron", "cron": "nope"}, "five fields"), ({"kind": "other"}, "pick")):
            got = p("audit", q, self.NOW)
            self.assertFalse(got["ok"], q)
            self.assertIn(words, got["error"], q)
        self.assertFalse(p("sweep", {"kind": "at", "at": "04:00"}, self.NOW)["ok"])
        self.assertFalse(p("no-such-job", {"kind": "at", "at": "04:00"}, self.NOW)["ok"])
        self.assertFalse(p(None, {}, self.NOW)["ok"])

    def test_the_route_reads_only(self):
        self.go()
        before = json.dumps(self.svc.cfg, sort_keys=True)
        code, body, hd = self.req("GET", S.SCHEDULE_PREVIEW_PATH + "?job=audit&kind=at&at=04%3A20&wd=tue")
        self.assertEqual(code, 200)
        self.assertEqual(hd["Content-Type"], "application/json")
        self.assertEqual(hd["X-Content-Type-Options"], "nosniff")
        got = json.loads(body)
        self.assertTrue(got["ok"])
        self.assertEqual(got["words"], "every Tue at 04:20")
        self.assertEqual(json.dumps(self.svc.cfg, sort_keys=True), before)
        # a GET only: no POST route of that name
        self.assertEqual(self.req("POST", S.SCHEDULE_PREVIEW_PATH, dict(self.origin, **JS), {"job": "audit"})[0], 404)


if __name__ == "__main__":
    unittest.main()
