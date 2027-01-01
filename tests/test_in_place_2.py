"""1.1.0 in place, part 2 (the owner's answers of 2026-12-18): Search now's own route (decision 8, the one JS_POSTS
route that reaches an app: /act's own code, its answer JSON), Place for your own ranks (decision 9), and the bulk
Hide, review-card Hide, Setup's banner Hide and "No thanks", Run all / Check again, Keep all formats, Score override,
Decision and Keep/Efficient in bulk. Each keeps its own server check, cap and journal, and works as before without
the script's header. Offline. Run: python3 -m unittest tests.test_in_place_2 -v"""
import json, os, re, subprocess, sys, unittest
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)
sys.path.insert(0, ROOT)
import _testenv  # noqa: E402,F401  each test starts clean (tests/_testenv.py)
import service as S  # noqa: E402
import test_settings as TS  # noqa: E402
import test_viewer_rollback as OX  # noqa: E402

FETCH = {"Sec-Fetch-Site": "same-origin", "Sec-Fetch-Mode": "same-origin", "Sec-Fetch-Dest": "empty"}
JS = dict(FETCH, **{S.SCRIPT_HEADER: "1", "Accept": "application/json"})
SEARCH = {"do": "search", "instance": "radarr", "item": "12", "title": "Heat", "back": "/fix"}
# the owner's answer of 2026-12-18: Search season N (one season of one series) and an episode's Search now too
SEASON = {"do": "search", "instance": "sonarr", "item": "7", "title": "Andor", "season": "2", "back": "/fix"}
EPISODE = {"do": "episode-search", "instance": "sonarr", "item": "7", "title": "Andor", "episode": "301", "back": "/fix"}


def search_form(**kw):
    return S.act_form(dict({"do": "search", "instance": "radarr", "item": "12", "title": "Heat",
                            "label": "Search now"}, **kw), "/fix")


# ---------------------------------------------------------------- Search now: the shape
class SearchShape(unittest.TestCase):
    def test_only_search_now_of_one_title_season_or_episode(self):
        ok = S.search_now_refusal
        self.assertEqual(ok(SEARCH), "")
        self.assertEqual(ok({"do": "search", "instance": "radarr", "item": "12"}), "")
        self.assertEqual(ok(SEASON), "")
        self.assertEqual(ok(dict(SEASON, season="0")), "")                  # Specials
        self.assertEqual(ok(EPISODE), "")
        for bad in (dict(SEASON, season=""), dict(SEASON, season="*"), dict(SEASON, season="1,2"),
                    dict(SEASON, season="-1"), dict(SEASON, season="12345"), dict(SEASON, episode="301"),
                    dict(EPISODE, season="2"), dict(EPISODE, episode="0"), dict(EPISODE, episode="1,2"),
                    dict(EPISODE, episode=""), {k: v for k, v in EPISODE.items() if k != "episode"},
                    dict(EPISODE, do="episode-releases"), dict(EPISODE, item="0"), dict(EPISODE, confirmed="1")):
            self.assertTrue(ok(bad), bad)
        for bad in (dict(SEARCH, do="releases"), dict(SEARCH, do="episode-search"), dict(SEARCH, do="grab"),
                    dict(SEARCH, do="delete-file"), dict(SEARCH, episode="5"),
                    dict(SEARCH, guid="x"), dict(SEARCH, confirmed="1"), dict(SEARCH, understood="1"),
                    dict(SEARCH, item="0"), dict(SEARCH, item="1,2"), dict(SEARCH, item=""),
                    dict(SEARCH, instance=""), dict(SEARCH, instance="../x"), {}):
            self.assertTrue(ok(bad), bad)
        self.assertEqual(S.script_form_refusal(S.SEARCH_NOW_POST, SEARCH), "")
        self.assertTrue(S.script_form_refusal(S.SEARCH_NOW_POST, dict(SEARCH, do="refresh")))

    def test_only_search_now_forms_are_marked(self):
        S.PAGE_AUTH_FN = lambda: True
        self.addCleanup(lambda: setattr(S, "PAGE_AUTH_FN", lambda: None))
        now = search_form()
        season = search_form(season="2", label="Search season 2")
        ia = search_form(do="releases", label="Interactive Search")
        ep = search_form(do="episode-search", episode="9")
        ep_ia = search_form(do="episode-releases", episode="9")
        out = S.inplace_forms(now + season + ia + ep + ep_ia)
        forms = re.findall(r"<form\b[^>]*>", out)
        self.assertEqual([("data-inplace" in f) for f in forms], [True, True, False, True, False])
        self.assertIn("action='/act' data-inplace>", out)             # the form still posts to /act without script
        self.assertNotIn(S.SEARCH_NOW_POST, out)
        # the title page's toolbar button too
        tb = S.tb_act({"do": "search", "instance": "radarr", "item": "12", "title": "Heat", "label": "Search now"},
                      "/title/radarr/12", "search")
        self.assertIn("data-inplace", S.inplace_forms(tb))


# ---------------------------------------------------------------- Search now: the route
class SearchRoute(TS.Page):
    def setUp(self):
        super().setUp()
        self.start()
        self.addCleanup(lambda: setattr(S, "PAGE_AUTH_FN", lambda: None))
        self.svc.cfg["instances"]["radarr"]["app"] = "radarr"
        self.ran = []

        def run(args, timeout, **kw):
            self.ran.append(args)
            return subprocess.CompletedProcess(args, 0, json.dumps({"ok": True, "message": "radarr: search sent for "
                                                                     "Heat"}) + "\n", "")
        self.svc.act_runner = run

    def js(self, form, ck, h=JS):
        code, body, hd = self.req("POST", S.SEARCH_NOW_POST, dict(self.origin, **ck, **h), form)
        self.assertEqual(hd.get("Content-Type"), "application/json", body)
        return code, json.loads(body)

    def log(self):
        p = os.path.join(self.svc.state_dir, "logs", "service.log")
        return _testenv.read(p) if os.path.exists(p) else ""

    def test_search_now_in_place_runs_acts_own_command(self):
        ck = self.set_password()
        code, a = self.js(SEARCH, ck)
        self.assertEqual(code, 200, a)
        self.assertTrue(a["ok"])
        self.assertIn("search sent", a["message"])
        self.assertEqual(len(self.ran), 1)
        argv = self.ran[0]
        self.assertIn("act", argv)
        self.assertIn("--do=search", argv)
        self.assertIn("--instance=radarr", argv)
        self.assertIn("--item=12", argv)
        self.assertIn("page command act --do=search --instance=radarr --item=12", self.log())
        # the same press through /act (an API client) runs exactly the same command: one path, arrtool journals it
        self.svc.act_at.clear()
        code, _, _ = self.req("POST", S.ACT_POST, dict(self.origin, **ck), SEARCH)
        self.assertEqual(code, 200)
        self.assertEqual(self.ran[1], argv)

    def test_a_season_and_an_episode_run_acts_own_command(self):
        ck = self.set_password()
        self.svc.cfg["instances"]["sonarr"] = {"app": "sonarr", "url": "http://s:8989"}
        code, a = self.js(SEASON, ck)
        self.assertEqual(code, 200, a)
        self.assertTrue(a["ok"])
        self.assertIn("--do=search", self.ran[-1])
        self.assertIn("--season=2", self.ran[-1])
        self.assertIn("--item=7", self.ran[-1])
        code, a = self.js(EPISODE, ck)
        self.assertEqual(code, 200, a)
        self.assertIn("--do=episode-search", self.ran[-1])
        self.assertIn("--episode=301", self.ran[-1])
        self.assertEqual(len(self.ran), 2)
        # the same presses through /act run exactly the same commands: one path, arrtool journals each
        season_argv, ep_argv = self.ran
        self.svc.act_at.clear()
        self.assertEqual(self.req("POST", S.ACT_POST, dict(self.origin, **ck), SEASON)[0], 200)
        self.svc.act_at.clear()
        self.assertEqual(self.req("POST", S.ACT_POST, dict(self.origin, **ck), EPISODE)[0], 200)
        self.assertEqual(self.ran[2:], [season_argv, ep_argv])
        # an episode on a Radarr library: /act's own check refuses it (Service.act_args), nothing is sent
        code, a = self.js(dict(EPISODE, instance="radarr"), ck)
        self.assertFalse(a["ok"])
        self.assertIn("episode", a["error"])
        self.assertEqual(len(self.ran), 4)

    def test_a_slow_season_search_names_the_season(self):
        ck = self.set_password()
        self.svc.cfg["instances"]["sonarr"] = {"app": "sonarr", "url": "http://s:8989"}
        self.svc.act_start = lambda f, back, fn=None: ("0123456789abcdef", False)
        # cr2 Fable 5: "is on its way", never "was sent" (arrtool may still be connecting, and can still refuse)
        a = self.js(SEASON, ck)[1]
        self.assertIn("Search now of Andor, season 2 is on its way: the link shows the result once it is in.",
                      a["message"])
        self.assertNotIn("was sent", a["message"])
        self.assertIn("Andor, one episode is on its way", self.js(EPISODE, ck)[1]["message"])

    def test_its_limits_are_acts(self):
        ck = self.set_password()
        self.assertEqual(self.js(SEARCH, ck)[0], 200)
        code, a = self.js(SEARCH, ck)                     # the same title again inside ACT_EVERY
        self.assertFalse(a["ok"])
        self.assertEqual(len(self.ran), 1)
        self.assertTrue(a["error"])

    def test_refused_shapes_send_nothing(self):
        ck = self.set_password()
        for form in (dict(SEARCH, do="releases"), dict(SEARCH, do="delete-file", file="1", after="search"),
                     dict(SEARCH, season="x"), dict(SEARCH, guid="g", indexer="1"), dict(SEARCH, extra="1"),
                     dict(EPISODE, do="episode-releases"), dict(EPISODE, season="1"), dict(EPISODE, episode="0"),
                     dict(SEARCH, instance="nope!"), dict(SEARCH, item="x")):
            code, a = self.js(form, ck)
            self.assertEqual(code, 403, form)
            self.assertFalse(a["ok"])
            self.assertIn("Nothing was done", a["error"])
        # two titles in one press
        two = [("do", "search"), ("instance", "radarr"), ("item", "12"), ("item", "13")]
        code, body, _ = self.req("POST", S.SEARCH_NOW_POST, dict(self.origin, **ck, **JS), two)
        self.assertEqual(code, 403)
        self.assertIn("more than once", json.loads(body)["error"])
        # a confirm or a danger tick box: never from script
        for extra in ({"confirmed": "1"}, {"understood": "1"}):
            code, _, _ = self.req("POST", S.SEARCH_NOW_POST, dict(self.origin, **ck, **JS), dict(SEARCH, **extra))
            self.assertEqual(code, 403, extra)
        self.assertEqual(self.ran, [])

    def test_library_checks_are_acts(self):
        ck = self.set_password()
        # a library not in the config: Service.act_args refuses it, as on /act
        code, a = self.js(dict(SEARCH, instance="sonarr4k"), ck)
        self.assertFalse(a["ok"])
        self.assertIn("library", a["error"])
        # a protect-mode library: as /act does (Search now is a one-click command on any library; arrtool's
        # safe_actions gate decides), the same command
        self.svc.cfg["instances"]["radarr"]["mode"] = "protect"
        code, a = self.js(SEARCH, ck)
        self.assertEqual(code, 200, a)
        self.assertEqual(len(self.ran), 1)

    def test_no_password_report_only_and_viewer(self):
        code, a = self.js(SEARCH, {})                     # no page password: these buttons reach the arrs
        self.assertFalse(a["ok"])
        self.assertIn("page password", a["error"])
        ck = self.set_password()
        self.svc.report_only_on = lambda: True
        code, a = self.js(SEARCH, ck)
        self.assertEqual(code, 409)
        self.assertFalse(a["ok"])
        self.assertEqual(self.ran, [])

    def test_only_the_page_script_uses_this_route(self):
        ck = self.set_password()
        # a person's form, curl or an API client: /act, as ever
        for h in ({"Accept": "text/html"}, {}):
            code, _, _ = self.req("POST", S.SEARCH_NOW_POST, dict(self.origin, **ck, **h), SEARCH)
            self.assertEqual(code, 404, h)
        # another origin: refused before the login, bearer token or not
        code, _, _ = self.req("POST", S.SEARCH_NOW_POST, dict(ck, **JS, Origin="http://evil"), SEARCH)
        self.assertEqual(code, 403)
        self.assertEqual(self.ran, [])
        # /act stays out of JS_POSTS: a script's /act is refused as before
        code, _, _ = self.req("POST", S.ACT_POST, dict(self.origin, **ck, **JS), SEARCH)
        self.assertEqual(code, 403)
        self.assertEqual(self.ran, [])

    def test_a_slow_search_says_where_its_result_shows(self):
        ck = self.set_password()
        self.svc.act_start = lambda f, back, fn=None: ("0123456789abcdef", False)
        code, a = self.js(SEARCH, ck)
        self.assertEqual(code, 200)
        self.assertTrue(a["ok"])
        self.assertEqual(a["link"]["href"], S.ACT_WAIT_PATH + "?t=0123456789abcdef")


# ---------------------------------------------------------------- the other routes in place
class Routes(OX.Base):
    def setUp(self):
        super().setUp()
        self.go()

    def js(self, path, form):
        code, body, hd = self.req("POST", path, dict(self.origin, **JS), form)
        self.assertEqual(hd.get("Content-Type"), "application/json", (path, body))
        return code, json.loads(body)

    def test_bulk_hide_in_place(self):
        form = [("days", "30"), ("back", "/fix"), ("id", "groups:SEV"), ("id", "groups:TAoE")]
        code, a = self.js(S.BULK_HIDE_POST, form)
        self.assertEqual(code, 200, a)
        self.assertTrue(a["ok"])
        self.assertEqual(a["hidden"], 2)
        self.assertIn("Hid 2 rows", a["message"])
        self.assertIn("groups:SEV", self.svc.ignored)
        self.assertIn("groups:TAoE", self.svc.ignored)
        # its own checks: a stale days value or nothing ticked, said as JSON, nothing hidden
        code, a = self.js(S.BULK_HIDE_POST, [("days", "30"), ("back", "/fix")])
        self.assertFalse(a["ok"])
        code, a = self.js(S.BULK_HIDE_POST, [("days", "7"), ("id", "groups:X")])
        self.assertEqual(code, 403)
        self.assertNotIn("groups:X", self.svc.ignored)
        # its cap is the handler's: a press over BULK_HIDE_MAX is refused whole
        many = [("days", "30")] + [("id", f"groups:G{i}") for i in range(S.BULK_HIDE_MAX + 1)]
        code, a = self.js(S.BULK_HIDE_POST, many)
        self.assertFalse(a["ok"])
        self.assertNotIn("groups:G0", self.svc.ignored)
        # without the header: the redirect, as before
        code, _, hd = self.req("POST", S.BULK_HIDE_POST, dict(self.origin, Accept="text/html"),
                               [("days", "30"), ("back", "/fix"), ("id", "groups:Y")])
        self.assertEqual(code, 303)
        self.assertIn("msg=", hd["Location"])

    def test_the_undo_is_its_own_press_with_two_tabs(self):
        """1.3.1 (ACC-3): another tab's press between this one's save and its answer gave this answer the other one's Undo"""
        real, other = self.svc.save, ["groups:TAoE"]

        def save(*a, **k):
            real(*a, **k)
            if other:
                self.svc.ignore_fix_bulk([other.pop()], "30")
        for script in (True, False):
            other[:] = ["groups:TAoE"]
            with self.subTest(script), mock.patch.object(self.svc, "save", save):
                form = [("days", "30"), ("back", "/fix"), ("id", "groups:SEV")]
                if script:
                    tok = self.js(S.BULK_HIDE_POST, form)[1]["undo"]["fields"]["undo"]
                else:
                    self.req("POST", S.BULK_HIDE_POST, dict(self.origin, Accept="text/html"), form)
                    tok = list(self.svc.flash.values())[-1].undo[1]
            self.svc.undo_fix_bulk(tok)
            self.assertEqual({"groups:SEV", "groups:TAoE"} & set(self.svc.ignored), {"groups:TAoE"})
            self.svc.show_fix_bulk(["groups:TAoE"])

    def test_bulk_hide_has_its_undo(self):
        """1.3.0 (F2-5): the answer's own Undo, and Show the ticked again; the filter stays in the way back"""
        ids = ["groups:SEV", "groups:TAoE"]
        back = "/fix?q=made&area=group"
        _c, a = self.js(S.BULK_HIDE_POST, [("days", "30"), ("back", back)] + [("id", i) for i in ids])
        self.assertEqual((a["undo"]["path"], a["undo"]["fields"]["back"]), (S.BULK_HIDE_POST, back))
        code, a = self.js(a["undo"]["path"], list(a["undo"]["fields"].items()))
        self.assertEqual((code, a["ok"]), (200, True), a)
        self.assertFalse(set(ids) & set(self.svc.ignored))
        self.js(S.BULK_HIDE_POST, [("days", "forever")] + [("id", i) for i in ids])
        code, a = self.js(S.BULK_HIDE_POST, [("days", "show")] + [("id", i) for i in ids])
        self.assertEqual((a["hidden"], a.get("undo")), (2, None))
        self.assertIn("2 rows shown on To fix again", a["message"])
        self.assertFalse(set(ids) & set(self.svc.ignored))
        self.assertEqual(self.js(S.BULK_HIDE_POST, [("days", "show"), ("undo", "../x")])[0], 403)
        # with script off: the page's own Undo button, on the same filtered list
        code, _, hd = self.req("POST", S.BULK_HIDE_POST, dict(self.origin, Accept="text/html"),
                               [("days", "30"), ("back", back)] + [("id", i) for i in ids])
        self.assertTrue(hd["Location"].startswith(back), hd["Location"])
        t = list(self.svc.flash.values())[-1]
        self.assertIn("Undo: show them again", S.flash_fix_html(t))
        self.assertIn(f"value='{t.undo[1]}'", S.flash_fix_html(t))

    def test_review_card_hide_in_place(self):
        code, a = self.js("/fix/ignore", {"id": "group:SEV", "days": "30", "review": "group", "i": "3"})
        self.assertEqual(code, 200, a)
        self.assertTrue(a["ok"])
        self.assertEqual(a["link"], {"href": "/fix/review?area=group&i=3", "label": "Next card"})
        self.assertIn("group:SEV", self.svc.ignored)
        # without the header: back to the card, as before
        code, _, hd = self.req("POST", "/fix/ignore", dict(self.origin, Accept="text/html"),
                               {"id": "group:TAoE", "days": "30", "review": "group", "i": "3"})
        self.assertEqual(code, 303)
        self.assertIn("/fix/review?area=group&i=3", hd["Location"])

    def test_review_hide_skips_no_card(self):
        """1.2.7: Hide on the first, a middle and the last card, with and without the script, and a card that left by a
        check: the next one is the one that comes after, and the last one ends the review"""
        names = ["Alpha", "Bravo", "Charlie", "Delta"]

        def rows(_h=None):
            return [r for r in ({"id": f"hdr:{n}", "area": "hdr", "what": n, "library": "radarr", "detail": "", "fix": "x",
                                 "ignored": None, "link": None, "cmd": None, "new": False} for n in names)
                    if r["id"] not in self.svc.ignored]

        def card(url):
            page = self.req("GET", url, dict(self.origin, Accept="text/html"))[1].decode()
            m = re.search(r"<section class='card rvcard'>.*?<h3>(?:<a[^>]*>)?(\w+)", page, re.S)     # not the line above it
            return m.group(1) if m else "done" if "reviewed." in page else page
        with mock.patch.object(S.Handler, "_fix_rows", rows):
            for script in (True, False):
                for at, want in ((0, "Bravo"), (2, "Delta"), (3, "done")):
                    with self.subTest(script=script, at=at):
                        self.svc.ignored.clear()
                        form = {"id": f"hdr:{names[at]}", "days": "30", "review": "hdr", "i": str(at)}
                        if script:
                            a = self.js("/fix/ignore", form)[1]
                            self.assertEqual(a["link"]["label"], "Finish" if want == "done" else "Next card")
                            url = a["link"]["href"]
                        else:
                            url = self.req("POST", "/fix/ignore", dict(self.origin, Accept="text/html"), form)[2]["Location"]
                        self.assertEqual(card(url), want)
            # 1.2.8: rows answered before stay on the list, so they count: none is passed over, and the end is the end
            for sent, at, want in (({"Alpha"}, 2, "Delta"), (set(names), 3, "done"), (set(names), 0, "Bravo")):
                with self.subTest(sent=sorted(sent), at=at), mock.patch.object(
                        S, "fix_done_html", lambda r, *a, _s=sent, **k: ("sent", True) if r["what"] in _s else ("", False)):
                    self.svc.ignored.clear()
                    a = self.js("/fix/ignore", {"id": f"hdr:{names[at]}", "days": "30", "review": "hdr", "i": str(at)})[1]
                    self.assertEqual((card(a["link"]["href"]), a["link"]["label"]), (want, "Finish" if want == "done" else "Next card"))
            self.svc.ignored.clear()
            page = self.req("GET", "/fix/review?area=hdr&i=1", dict(self.origin, Accept="text/html"))[1].decode()
            nxt, prev = (re.search(rf"/fix/review\?area=hdr&amp;i=\d+&amp;{w}=[0-9a-f]{{12}}", page).group(0).replace("&amp;", "&")
                         for w in ("after", "before"))
            self.assertEqual((card(nxt), card(prev)), ("Charlie", "Alpha"))
            self.svc.ignored["hdr:Bravo"] = "2099-01-01T00:00:00"                 # it left the list: Next goes on from it
            self.assertEqual(card(nxt), "Charlie")
            self.svc.ignored["hdr:Alpha"] = "2099-01-01T00:00:00"
            self.assertEqual(card(nxt), "Delta")                                  # its place, when the card itself is gone too
            with mock.patch.object(S, "render_fix_review", return_value="") as drawn:
                for q in ("after=<x>&before=" + "g" * 12, "after=" + "a" * 13, "did=<x>&row=" + "g" * 12, ""):
                    self.req("GET", "/fix/review?area=hdr&i=0&" + q, dict(self.origin, Accept="text/html"))
                    self.assertEqual(drawn.call_args[0][9:13], ("", "", "", ""), q)
                self.req("GET", "/fix/review?area=hdr&i=0&after=" + "a" * 12, dict(self.origin, Accept="text/html"))
                self.assertEqual(drawn.call_args[0][9:13], ("a" * 12, "", "", ""))

    REVIEWED = ["Alpha", "Bravo", "Charlie", "Delta"]

    def review(self, sent=None, ids=(1, 2, 3, 4)):
        """rows of four files, the answers sent (library, id) -> phase, and a reader of the card a page shows. ids: the
        title each row is of"""
        def rows(_h=None):
            return [r for r in ({"id": f"hdr:{n}", "area": "hdr", "what": n, "library": "radarr", "detail": "", "fix": "x",
                                 "ignored": None, "link": None, "cmd": None, "new": False,
                                 "acts": [{"do": "search", "instance": "radarr", "item": k, "title": n, "label": "Search now"}]}
                                for k, n in zip(ids, self.REVIEWED)) if r["id"] not in self.svc.ignored]
        marks = {} if sent is None else sent
        self.enterContext(mock.patch.object(S.Handler, "_fix_rows", rows))
        self.enterContext(mock.patch.object(S.Service, "commands_sent", lambda _s, keep=None: {
            ("radarr", k): {"what": "Search: x", "at": "2026-12-28T00:00:00", "phase": p} for k, p in marks.items()}))

        self.ck = self.set_password()

        def get(url):
            page = self.req("GET", url, dict(self.origin, **self.ck, Accept="text/html"))[1].decode()
            m = re.search(r"<section class='card rvcard'>.*?<h3>(?:<a[^>]*>)?(\w+)", page, re.S)
            return (m.group(1) if m else "done"), page
        return get, marks

    def answer(self, page, code=0, message="radarr: searching"):
        """press the card's Search now, as a browser with or without script does -> the address it goes to"""
        form = next(f for f in re.findall(r"<form.*?</form>", page, re.S) if "value='search'" in f)
        self.assertNotIn("data-inplace", form)                            # a page load: the next card, never a toast
        fields = dict(re.findall(r"name='?(\w+)'? value='([^']*)'", form))
        fields = {k: v.replace("&amp;", "&") for k, v in fields.items()}

        def act(_s, _f):
            if code:
                raise ValueError(message)
            return {"ok": True, "message": message}
        with mock.patch.object(S.Service, "act", act):
            return self.req("POST", "/act", dict(self.origin, **self.ck, Accept="text/html"), fields)[2]["Location"]

    def test_an_answer_goes_on_to_the_next_card(self):
        """1.2.8 (X2-1): the card after the answered one, with what was done above it; a refusal stays on its card"""
        get, sent = self.review()
        with mock.patch.object(S, "PAGE_AUTH_FN", lambda: True):
            name, page = get("/fix/review?area=hdr&i=1")
            self.assertEqual(name, "Bravo")
            url = self.answer(page)
            name, after = get(url)
            self.assertEqual(name, "Charlie")                             # the row keeps its place: no label yet
            self.assertIn("radarr: searching", after)
            sent[2] = "ok"                                                # now it carries the list's label
            self.assertEqual(get(url)[0], "Charlie")
            name, last = get("/fix/review?area=hdr&i=1")                  # and keeps its place
            self.assertEqual(name, "Bravo")
            self.assertRegex(last, r"<div class=rvdone> <span class='pill p-run'>Search sent")
            url = self.answer(page, 1, "no route")
            name, again = get(url)
            self.assertEqual(name, "Bravo")
            self.assertIn("no route", again)
            # after the last card: how many were answered, and how many weren't
            url = self.answer(get("/fix/review?area=hdr&i=3")[1])
            name, end = get(url)
            self.assertEqual(name, "done")
            self.assertIn("All 4 rows reviewed. 2 of them were answered a short time ago", end)
            self.assertIn(" 2 have no answer yet.", end)
            self.assertIn("/fix/review?area=hdr&amp;i=0'>Go to the first without an answer", end)
            self.assertEqual(get("/fix/review?area=hdr")[0], "Alpha")
            for i in (0, 2):
                url = self.answer(get(f"/fix/review?area=hdr&i={i}")[1])
            self.assertEqual(get(url)[0], "Delta")
            end = get("/fix/review?area=hdr&i=4&did=" + S.review_row_id({"id": "hdr:Delta"}))[1]
            self.assertIn("4 of them were answered a short time ago", end)
            self.assertNotIn("no answer yet", end)
            self.assertIn("/fix/review?area=hdr&amp;i=0'>Look at them again", end)

    def test_a_gates_button_comes_back_to_its_card(self):
        """1.3.0 (X2-4): Set to 1080p… and the title link led out of the review, with no way back"""
        self.review()
        real = S.Handler._fix_rows
        self.enterContext(mock.patch.object(S.Handler, "_fix_rows", lambda h, *a, **k: [
            dict(r, gate={"action": S.RESLABEL_POST, "fields": {"id": r["id"]}, "label": "Set to 1080p…"}) for r in real(h, *a, **k)]))
        me = S.review_row_id({"id": "hdr:Bravo"})
        card = f"/fix/review?area=hdr&i=1&row={me}"
        rows = [{"title": "Bravo", "name": "b.mkv", "library": "radarr", "video": "1920x1080", "from": "a", "to": "b"}]
        with mock.patch.object(S, "PAGE_AUTH_FN", lambda: True), mock.patch.object(S.Service, "auth_on", lambda _s: True),                 mock.patch.object(S.Service, "reslabel_argv", lambda _s, ids: []),                 mock.patch.object(S.Service, "reslabel_preview", lambda _s, ids: {"ids": ids, "rows": rows, "files": ["radarr:1:a"]}),                 mock.patch.object(S.Service, "reslabel_rows", lambda _s: []),                 mock.patch.object(S, "files_shown", lambda *a: None),                 mock.patch.object(S.Service, "reslabel_apply", lambda _s, *a: {"ok": True, "message": "label set"}):
            hd = dict(self.origin, **self.ck, Accept="text/html")
            page = self.req("GET", "/fix/review?area=hdr&i=1", hd)[1].decode()
            form = next(f for f in re.findall(r"<form.*?</form>", page, re.S) if S.RESLABEL_POST in f)
            fields = {k: v.replace("&amp;", "&") for k, v in re.findall(r"name='?(\w+)'? value='([^']*)'", form)}
            self.assertEqual(fields["back"], card)
            sure = self.req("POST", S.RESLABEL_POST, hd, fields)[1].decode()
            self.assertIn(f"href='{card.replace('&', '&amp;')}'", sure)                           # Cancel
            self.assertRegex(sure, f"name='?back'? value='{re.escape(card.replace('&', '&amp;'))}'")
            to = self.req("POST", S.RESLABEL_POST, hd, dict(fields, confirmed="1", understood="1"))[2]["Location"]
            self.assertTrue(to.startswith(f"/fix/review?area=hdr&i=1&did={me}"), to)               # on to the next card
            for bad in ("https://evil.example/", "/fix/review?area=nope&i=1", "/settings", ""):
                to = self.req("POST", S.RESLABEL_POST, hd, dict(fields, back=bad, confirmed="1", understood="1"))[2]["Location"]
                self.assertTrue(to.startswith("/fix?area=hdr&"), (bad, to))

    def test_a_title_opened_from_a_card_goes_back_to_it(self):
        row = S.review_row_param("hdr", 3, "a" * 12)
        self.assertEqual(S.title_back("review", None, None, row), ("/fix/review?area=hdr&i=3&row=" + "a" * 12, "Review"))
        self.assertEqual(S.title_from_q("review", row), f"&from=review&row={row}")
        for bad in (None, "r-rv-3-zz-hdr", "r-rv-3-" + "a" * 12 + "-nope", "r-fix-x"):
            self.assertEqual(S.title_back("review", None, None, bad), ("/fix", "To fix"))
        self.review()
        with mock.patch.object(S, "PAGE_AUTH_FN", lambda: True):
            page = self.req("GET", "/fix/review?area=hdr&i=1", dict(self.origin, **self.ck, Accept="text/html"))[1].decode()
        self.assertIn(f"&amp;from=review&amp;row={S.review_row_param('hdr', 1, S.review_row_id({'id': 'hdr:Bravo'}))}'", page)

    def test_no_card_is_passed_over(self):
        """1.2.8: an answer counts for its row, not for its title: here Alpha and Charlie are two files of one series"""
        get, sent = self.review(ids=(7, 2, 7, 4))
        with mock.patch.object(S, "PAGE_AUTH_FN", lambda: True):
            seen, url = [], "/fix/review?area=hdr"
            for press in (False, False, True, True):                      # Next, Next, then two answers
                name, page = get(url)
                seen.append(name)
                if press:
                    url = self.answer(page)
                    sent[{"Charlie": 7, "Delta": 4}[name]] = "ok"
                else:
                    url = re.search(r"class='btn nav next' href='([^']+)'", page).group(1).replace("&amp;", "&")
            self.assertEqual(seen, self.REVIEWED)
            name, end = get(url)
            self.assertEqual(name, "done")
            self.assertIn("2 have no answer yet", end)
            # Alpha has its title's label, but nobody answered it: a review opened again starts there
            name, page = get("/fix/review?area=hdr")
            self.assertEqual(name, "Alpha")
            self.assertIn("Search sent", page)
            # a second press is refused, on its own card, and Next goes on from there
            url = self.answer(page)
            self.assertEqual(get(url)[0], "Bravo")
            name, page = get(self.answer(page, 1, "too soon"))
            self.assertEqual(name, "Alpha")
            nxt = re.search(r"class='btn nav next' href='([^']+)'", page).group(1).replace("&amp;", "&")
            self.assertEqual(get(nxt)[0], "Bravo")
            # looking at answered ones again: each is shown, also after an answer
            self.answer(get("/fix/review?area=hdr&i=1")[1])
            self.assertEqual(get("/fix/review?area=hdr")[0], "Alpha")
            self.assertEqual(get(self.answer(get("/fix/review?area=hdr&i=0")[1]))[0], "Bravo")

    def test_a_rename_that_was_refused_stays_on_its_card(self):
        self.review()
        back = "/fix/review?area=hdr&i=1&row=" + "a" * 12
        form = {"confirmed": "1", "understood": "1", "back": back, "t0": S.rename_pick(("radarr", 1, None), [3])}
        with mock.patch.object(S.Service, "auth_on", lambda _s: True):
            for said, want in (("Renamed 0 titles. Not renamed (1): Bravo: no files", back), ("Renamed 1 title.", S.review_answered(back))):
                with mock.patch.object(S.Service, "bulk_rename", lambda _s, _p, understood=False, m=said: m):
                    url = self.req("POST", S.BULK_RENAME_POST, dict(self.origin, **self.ck, Accept="text/html"), form)[2]["Location"]
                self.assertTrue(url.startswith(want + "&"), url)
        self.assertIn("a" * 12, self.svc.review_seen())

    def test_a_card_is_found_again_when_a_row_before_it_left(self):
        """1.2.8: a refusal names its row: the place in the address may be another row's by then"""
        rows = [{"id": f"hdr:{n}"} for n in self.REVIEWED]
        for k, r in enumerate(rows):
            self.assertEqual(S.review_at(rows, 0, row=S.review_row_id(r)), k)
        self.assertEqual(S.review_at(rows, 2, row="0" * 12), 2)

    def test_a_quick_answer_goes_on_too(self):
        """one that isn't waited for (not in SLOW_ACTS) has a way back of its own"""
        self.review()
        back = "/fix/review?area=hdr&i=1&row=" + "a" * 12
        self.assertNotIn("unmonitor", S.SLOW_ACTS)
        with mock.patch.object(S.Service, "act", lambda _s, _f: {"ok": True, "message": "done"}):
            url = self.req("POST", "/act", dict(self.origin, **self.ck, Accept="text/html"), {
                "do": "unmonitor", "instance": "radarr", "item": "2", "title": "Bravo", "confirmed": "1", "back": back})[2]["Location"]
        self.assertTrue(url.startswith(S.review_answered(back) + "&"), url)
        self.assertIn("a" * 12, self.svc.review_seen())

    def test_an_answer_that_failed_still_waits(self):
        get, _ = self.review({1: "error", 2: "unknown"})
        for n in ("Alpha", "Bravo"):
            self.svc.review_seen("/fix/review?area=hdr&i=0&row=" + S.review_row_id({"id": f"hdr:{n}"}))
        self.assertEqual(get("/fix/review?area=hdr")[0], "Alpha")          # answered, but the command failed since
        self.assertEqual([get(f"/fix/review?area=hdr&i={k}")[0] for k in range(4)], self.REVIEWED)
        self.assertIn("Search failed", get("/fix/review?area=hdr&i=0")[1])
        checking = {"state": "checking", "job": "import-check"}
        after = {"state": "after", "job": "import-check", "ran": "2026-12-28T00:00:00"}
        with mock.patch.object(S, "RECHECK_FIX_JOBS", {"hdr": "import-check"}):
            for st, first in ((checking, "Bravo"), (after, "Alpha")):      # still found after the fix: it waits again
                with mock.patch.object(S, "recheck_state", lambda job, scope=None, do=None, item=None, row=None, s=st:
                                       s if row == "hdr:Alpha" else None):
                    self.assertEqual(get("/fix/review?area=hdr")[0], first)

    def test_hide_says_which_row_and_offers_undo(self):
        get, _ = self.review()
        page = get("/fix/review?area=hdr&i=1")[1]
        hide = next(f for f in re.findall(r"<form.*?</form>", page, re.S) if "/fix/ignore" in f)
        self.assertNotIn("data-inplace", hide)
        url = self.req("POST", "/fix/ignore", dict(self.origin, **self.ck, Accept="text/html"),
                       {"id": "hdr:Bravo", "days": "30", "review": "hdr", "i": "1"})[2]["Location"]
        name, page = get(url)
        self.assertEqual(name, "Charlie")
        self.assertIn("Bravo: hidden for 30 days", page)
        self.assertRegex(page, r"value='hdr:Bravo'>.*?Undo: show it again")

    def test_the_bar_has_the_main_answer_hide_and_next(self):
        with mock.patch.object(S, "PAGE_AUTH_FN", lambda: True):
            page = self.review()[0]("/fix/review?area=hdr&i=1")[1]
        bar = page.split("<div class='acts revnav'>", 1)[1].split("</div>", 1)[0]
        self.assertEqual(re.findall(r">([^<>]+)</(?:button|a)>", bar), ["Search now", "Hide 30 days", "Next ›"])
        self.assertIn("aria-label=Previous", bar)
        self.assertIn("Hide for good", page.split("<div class='acts rvacts'>", 1)[1].split("<div class='acts revnav'>")[0])
        self.assertIn("section.rvcard div.revnav{position:sticky", S.CSS)

    def test_a_staged_answer_goes_on_too(self):
        back = "/fix/review?area=hdr&i=1&row=" + "a" * 12
        self.assertIn(f"value='{S._e(back)}'", S.overlay_buttons({"radarr": ["Keep"]}, "radarr", 5, "Bravo", back=back))
        self.assertEqual(S.review_answered(back), "/fix/review?area=hdr&i=1&did=" + "a" * 12)
        for other in ("/fix?tab=problems", "/fix/review?area=hdr&i=1", "/queue"):
            self.assertEqual(S.review_answered(other), other)
        self.assertEqual(S.act_back(back), back)
        for bad in (back + "0", back[:-1], back.replace("aa", "G", 1), back + "\n"):
            self.assertEqual(S.act_back(bad), "/fix", bad)
        with mock.patch.object(S.Service, "stage_one", lambda *_a, **_k: {}), \
                mock.patch.object(S.Service, "queue_plan_staged", lambda *_a: None):
            url = self.req("POST", "/changes/overlay", dict(self.origin, Accept="text/html"), {
                "instance": "sonarr", "variant": "Keep", "item": "5", "title": "Bravo", "back": back})[2]["Location"]
        self.assertTrue(url.startswith(S.review_answered(back) + "&"), url)

    def test_setup_no_thanks_in_place(self):
        code, a = self.js("/fix/ignore", {"id": S.PHONE_ALERTS_ID, "days": "forever"})
        self.assertEqual(code, 200, a)
        self.assertEqual(a["message"], S.PHONE_ALERTS_NOTED)
        self.assertEqual(a["link"]["href"], "/setup")
        self.assertIn(S.PHONE_ALERTS_ID, self.svc.ignored)
        # "No private trackers" stays a page load
        code, a = self.js("/fix/ignore", {"id": S.PRIVATE_TRACKERS_ID, "days": "forever"})
        self.assertEqual(code, 403)
        self.assertNotIn(S.PRIVATE_TRACKERS_ID, self.svc.ignored)

    def test_setup_banner_hide_in_place(self):
        self.svc._setup_progress = (2, 7)
        code, a = self.js(S.SETUP_HIDE_POST, {})
        self.assertEqual(code, 200, a)
        self.assertTrue(a["ok"])
        self.assertTrue(os.path.exists(os.path.join(self.svc.state_dir, S.SETUP_HIDE_FILE)))
        # its own refusal, as JSON
        self.svc._setup_progress = None
        code, a = self.js(S.SETUP_HIDE_POST, {})
        self.assertFalse(a["ok"])

    def test_run_all_and_check_again_in_place(self):
        code, a = self.js("/jobs/run", {"job": "run-all-checks", "back": "/system/tasks"})
        self.assertEqual(code, 200, a)
        self.assertTrue(a["ok"])
        self.assertTrue(self.svc.queue)                   # the jobs it queued: the loop below checks each
        self.assertTrue(set(self.svc.queue) <= set(S.RUN_NOW), self.svc.queue)
        for n in self.svc.queue:
            self.assertTrue(S.recheck_ok_job(n), n)
        # Check again on Apps: the demo has the Apps check off, so its refusal comes back as JSON and queues nothing
        self.assertFalse(((self.svc.cfg.get("service") or {}).get("jobs") or {}).get("fleet", {}).get("enabled"))
        before = list(self.svc.queue)
        code, a = self.js("/jobs/run", {"job": S.RECHECK_APPS, "back": "/"})
        self.assertEqual(code, 400, a)
        self.assertFalse(a["ok"])
        self.assertIn("Apps check is off", a["error"])
        self.assertEqual(list(self.svc.queue), before)
        self.assertTrue(set(self.svc.queue) <= set(S.RUN_NOW), self.svc.queue)

    def test_score_and_decision_stage_only(self):
        cfg_before = _testenv.read(self.svc.config_path)
        choices = self.svc.change_choices()
        # the demo has a decision and a library with scores to stage: asserted, so a fixture change fails here
        # instead of skipping both checks
        self.assertTrue(choices["decisions"], choices)
        key = choices["decisions"][0]
        code, a = self.js("/changes/decision", {"key": key, "enabled": "on"})
        self.assertEqual(code, 200, a)
        self.assertTrue(a["ok"])
        self.assertIn("Staged", a["message"])
        lib = next(iter(choices["libraries"]), None)
        self.assertTrue(lib and choices["libraries"][lib], choices["libraries"])
        got = []
        for k in sorted(choices["libraries"][lib]):      # the first score this ladder takes 7 for
            code, a = self.js("/changes/score", {"instance": lib, "key": k, "value": "7"})
            got.append((code, a))
            if a["ok"]:
                break
        self.assertTrue(got[-1][1]["ok"], got[-1])
        self.assertTrue(all(c == 400 and not a_["ok"] for c, a_ in got[:-1]))     # refusals said as JSON
        # a bad value is the handler's refusal, as JSON
        code, a = self.js("/changes/score", {"instance": "nope", "key": "x", "value": "7"})
        self.assertFalse(a["ok"])
        # staging writes the pending files only: the config is the same file
        self.assertEqual(_testenv.read(self.svc.config_path), cfg_before)

    def test_use_the_recommendations_in_place_stages_only_and_counts(self):
        cfg_before = _testenv.read(self.svc.config_path)
        staged, asked = [], []
        self.svc.fmt_recommended_picks = lambda inst=None: asked.append(inst) or [
            ("radarr", "Foo", "keep"), ("radarr", "Bar", "zero"), ("radarr", "Baz", "zero")]
        self.svc.stage = lambda e: staged.append(e) or [e]
        code, a = self.js(S.FMTKEEP_POST, {"all": "recommended"})
        self.assertEqual(code, 200, a)
        self.assertTrue(a["ok"])
        self.assertTrue(a["message"].startswith("Staged 3 recommendations: 1 kept scored, 2 to stop scoring."),
                        a["message"])
        self.assertEqual(a["link"]["href"], "/changes")
        # the choices come from the server's own list, never the form; each is one staged fmtkeep
        self.assertEqual(asked, [None])
        self.assertEqual([(e["kind"], e["name"], e["choice"]) for e in staged],
                         [("fmtkeep", "Foo", "keep"), ("fmtkeep", "Bar", "zero"), ("fmtkeep", "Baz", "zero")])
        code, a = self.js(S.FMTKEEP_POST, {"all": "recommended", "instance": "radarr"})
        self.assertEqual(asked[-1], "radarr")
        # nothing left to decide: the handler's own refusal, as JSON
        self.svc.fmt_recommended_picks = lambda inst=None: []
        code, a = self.js(S.FMTKEEP_POST, {"all": "recommended"})
        self.assertFalse(a["ok"])
        self.assertIn("nothing left to decide", a["error"])
        # a form that names a format or a choice is not this button: refused before anything is staged
        n = len(staged)
        code, a = self.js(S.FMTKEEP_POST, {"all": "recommended", "name": "Foo", "choice": "zero"})
        self.assertEqual(code, 403)
        self.assertEqual(len(staged), n)
        self.assertEqual(_testenv.read(self.svc.config_path), cfg_before)
        # without script: the page load as before (back to Changes with the long words)
        self.svc.fmt_recommended_picks = lambda inst=None: [("radarr", "Foo", "keep")]
        code, _, hd = self.req("POST", S.FMTKEEP_POST, dict(self.origin, Accept="text/html"), {"all": "recommended"})
        self.assertEqual(code, 303)
        self.assertIn("/changes", hd["Location"])

    def test_bulk_stage_refuses_as_its_handler(self):
        code, a = self.js(S.BULK_POST, [("variant", "Keep"), ("back", "/upgrades")])
        self.assertFalse(a["ok"])                         # nothing ticked: stage_bulk says so
        self.assertIn("tick", a["error"])
        code, a = self.js(S.BULK_POST, [("variant", "nope"), ("sel", "radarr|1")])
        self.assertEqual(code, 403)                       # not a list's name at all: the script gate refuses it
        code, a = self.js(S.BULK_POST, [("variant", "Nope"), ("sel", "radarr|1")])
        self.assertFalse(a["ok"])                         # 1.1.1: a style's shape, but no such style: the handler

    def test_never_a_confirm_on_the_new_routes(self):
        for path, form in ((S.BULK_HIDE_POST, [("days", "30"), ("id", "groups:Z"), ("confirmed", "1")]),
                           (S.SETUP_HIDE_POST, {"understood": "1"}),
                           ("/changes/decision", {"key": "x", "enabled": "on", "confirmed": "1"}),
                           (S.BULK_POST, [("variant", "Keep"), ("sel", "radarr|1"), ("understood", "1")])):
            code, _, _ = self.req("POST", path, dict(self.origin, **JS), form)
            self.assertEqual(code, 403, path)
        self.assertNotIn("groups:Z", self.svc.ignored)

    def test_bulk_forms_may_be_long(self):
        # a bulk bar's ticked rows: up to the handler's own limit, not SCRIPT_FORM_MAX
        self.assertEqual(S.SCRIPT_FORM_MAX_FOR[S.BULK_HIDE_POST], S.BULK_HIDE_FORM_MAX)
        self.assertEqual(S.SCRIPT_FORM_MAX_FOR[S.BULK_POST], S.BULK_FORM_MAX)
        ids = [("id", f"groups:{'G' * 60}{i}") for i in range(150)]
        self.assertGreater(len("&".join(f"{k}={v}" for k, v in ids)), S.SCRIPT_FORM_MAX)
        code, a = self.js(S.BULK_HIDE_POST, [("days", "30")] + ids)
        self.assertEqual(code, 200, a)
        self.assertEqual(a["hidden"], 150)


class Marking(unittest.TestCase):
    def test_own_rank_place_is_marked(self):
        place = ("<form class='inline lgpick' method=post action='/changes/custom-tier'><input type=hidden name='do' "
                 "value='place'><input type=hidden name='instance' value='radarr'><input type=hidden name='key' "
                 "value='Mine'><select name=place></select><button class=small>Place</button></form>")
        self.assertIn("data-inplace", S.inplace_forms(place))

    def test_bulk_bars_are_marked(self):
        bar = S.hide_form("/fix", "/fix", False, area="group")
        self.assertIn("data-inplace", S.inplace_forms(bar))
        stage = S.bulk_form("bk", {"radarr": ["Keep"]}, ["radarr"], "/upgrades", section=True)
        self.assertIn("data-inplace", S.inplace_forms(stage))

    def test_keep_all_and_setup_hide_are_marked(self):
        keep = S.post_form(S.FMTKEEP_POST, {"instance": "radarr", "all": "1", "choice": "keep"}, "Keep all")
        rec = S.post_form(S.FMTKEEP_POST, {"all": "recommended"}, "Use the recommendations")
        out = S.inplace_forms(keep + rec + S.setup_hide_form())
        self.assertEqual([("data-inplace" in f) for f in re.findall(r"<form\b[^>]*>", out)], [True, True, True])
        # the Changes page's own button (fmt_bulk_button), for every library or one
        for n in (None, "radarr"):
            self.assertIn("data-inplace", S.inplace_forms(S.fmt_bulk_button(n, 3)))


if __name__ == "__main__":
    unittest.main()
