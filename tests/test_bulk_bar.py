"""1.0.9 items 15 and 1: one shared bulk bar, the To fix bulk forms of the one-title commands (FIX_BULK_ACT_POST), and
the bulk form of relabel-real (Dubbed / Foreign-language: Let the upgrade search replace the ticked…).

Each bulk form keeps its single command's rules: the rows' commands come from the service's own To fix list, a
confirm page lists them first, each is sent as the single command (Service.act: checks, rate limits, journal), at
most a cap a press, checked in the service and in arrtool (--bulk). Offline; made-up titles only."""
import inspect, json, os, re, subprocess, sys, unittest
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.dirname(HERE))
import _testenv  # noqa: E402,F401  each test starts clean (tests/_testenv.py)
import arrtool as T  # noqa: E402
import service as S  # noqa: E402
import test_decisions as D  # noqa: E402

ROOT = os.path.dirname(HERE)


def row(n, area="search", **kw):
    base = {"id": f"{area}:radarr:{n}", "area": area, "library": "radarr", "what": f"Made Up {n}", "fix": "",
            "detail": "", "ignored": False,
            "acts": [{"do": "search", "instance": "radarr", "item": str(n), "title": f"Made Up {n}",
                      "label": "Search now"},
                     {"do": "unmonitor", "instance": "radarr", "item": str(n), "title": f"Made Up {n}",
                      "label": "Unmonitor…"},
                     {"do": "releases", "instance": "radarr", "item": str(n), "title": f"Made Up {n}",
                      "label": "Interactive Search"}],
            "snooze": {"instance": "radarr", "item": n, "season": "", "title": f"Made Up {n}"}}
    base.update(kw)
    return base


class Units(unittest.TestCase):
    def setUp(self):
        self.addCleanup(lambda: setattr(S, "PAGE_AUTH_FN", lambda: None))

    def test_caps_match_arrtool_and_stay_small(self):
        for kind, spec in S.FIX_BULK_ACTS.items():
            self.assertEqual(spec["max"], min(T.BULK_ACT_MAX[d] for d in spec["dos"]), kind)
            self.assertLessEqual(spec["max"], 50)
            for d in spec["dos"]:
                self.assertIn(d, T.SAFE_ACTIONS)
        # never a delete, a move, a removal or a grab
        for d in T.BULK_ACT_MAX:
            self.assertNotIn(d, ("delete-file", "queue-remove", "grab", "quarantine", "import",
                                 "force-import", "add-title") + T.DANGER_ACTIONS)
        # a monitor turned on only as Monitor the ticked… (1.1.1, the owner's approval of 2026-12-19): red confirm
        self.assertEqual([k for k, v in S.FIX_BULK_ACTS.items() if "monitor" in v["dos"]], ["monitor"])
        self.assertTrue(S.FIX_BULK_ACTS["monitor"].get("danger"))
        self.assertEqual([k for k, v in S.FIX_BULK_ACTS.items() if v.get("danger")], ["monitor"])
        self.assertLessEqual(S.FIX_BULK_ACTS["search"]["max"], S.ACT_BURST[0])

    def test_arrtool_needs_the_tick_box_with_bulk(self):
        # arrtool refuses act --bulk without --understood before it reads, journals or sends anything
        src = inspect.getsource(T.cmd_act_send)
        self.assertLess(src.index("BULK_ACT_UNTICKED"), src.index("act_fix(model"))
        for do in [d for d in T.BULK_ACT_MAX if d not in T.BULK_ACT_NO_TICK]:
            with self.subTest(do=do):
                args = mock.Mock(do=do, instance=None, item=1, bulk=2, understood=False, preview=False)
                with mock.patch.object(T, "state_path", lambda *a: "/nonexistent/actions.jsonl"), \
                        mock.patch.object(T, "act_fix", side_effect=AssertionError("went past the check")), \
                        mock.patch.object(T, "die", side_effect=SystemExit) as die:
                    with self.assertRaises(SystemExit):
                        T.cmd_act_send(mock.Mock(inst=lambda n: None), args)
                self.assertIn("--understood", die.call_args[0][0])

    def test_no_tick_box_for_search_subtitles_and_refresh(self):
        # the owner's decision of 2026-12-21: bulk Search, Search subtitles, Rescan and Refresh in Plex delete
        # nothing, so their confirm has no tick box; arrtool takes --bulk without --understood for exactly these
        self.assertEqual(T.BULK_ACT_NO_TICK, ("search", "episode-search", "subs", "refresh", "plex-refresh"))
        self.assertEqual([k for k in S.FIX_BULK_ACTS if not S.fix_bulk_ticks(k)],
                         ["search", "subs", "refresh", "plex-refresh"])
        for do in T.BULK_ACT_NO_TICK:
            with self.subTest(do=do):
                args = mock.Mock(do=do, instance=None, item=1, bulk=2, understood=False, preview=False)
                with mock.patch.object(T, "state_path", lambda *a: "/nonexistent/actions.jsonl"), \
                        mock.patch.object(T, "die", side_effect=SystemExit) as die:
                    try:
                        T.cmd_act_send(mock.Mock(inst=lambda n: None), args)
                    except (SystemExit, Exception):     # noqa: BLE001  past the gate; the mock model stops it later
                        pass
                for c in die.call_args_list:
                    self.assertNotEqual(str(c[0][0]), T.BULK_ACT_UNTICKED)

    def test_arrtool_report_only_refuses_every_bulk_but_skip(self):
        # owner decision 1.0.9: arrtool checks it too, before anything is read, journaled or sent
        src = inspect.getsource(T.cmd_act_send)
        self.assertLess(src.index("BULK_REPORT_ONLY_OK"), src.index("act_fix(model"))
        self.assertEqual(T.BULK_REPORT_ONLY_OK, ("snooze", "snooze-series"))
        self.addCleanup(T.REPORT_ONLY.__setitem__, "on", T.REPORT_ONLY["on"])
        T.REPORT_ONLY["on"] = True
        for do in [d for d in T.BULK_ACT_MAX if d not in T.BULK_REPORT_ONLY_OK]:
            with self.subTest(do=do):
                args = mock.Mock(do=do, instance=None, item=1, bulk=2, understood=True, preview=False)
                with mock.patch.object(T, "state_path", lambda *a: "/nonexistent/actions.jsonl"), \
                        mock.patch.object(T, "act_fix", side_effect=AssertionError("went past the check")), \
                        mock.patch.object(T, "die", side_effect=SystemExit) as die:
                    with self.assertRaises(SystemExit):
                        T.cmd_act_send(mock.Mock(inst=lambda n: None), args)
                self.assertIn("BLOCKED", die.call_args[0][0])
                self.assertIn("Report only", die.call_args[0][0])
        for do in T.BULK_REPORT_ONLY_OK:
            with self.subTest(do=do):
                args = mock.Mock(do=do, instance=None, item=1, bulk=2, understood=True, preview=False)
                with mock.patch.object(T, "state_path", lambda *a: "/nonexistent/actions.jsonl"), \
                        mock.patch.object(T, "act_fix", side_effect=SystemExit), \
                        mock.patch.object(T, "die", side_effect=SystemExit) as die:
                    try:
                        T.cmd_act_send(mock.Mock(inst=lambda n: None), args)
                    except (SystemExit, Exception):     # noqa: BLE001  past the gate; the mock model stops it later
                        pass
                for c in die.call_args_list:
                    self.assertNotIn("BLOCKED", str(c[0][0]))

    def test_arrtool_refusal(self):
        self.assertIsNone(T.bulk_act_refusal("search", None))
        self.assertIsNone(T.bulk_act_refusal("search", 10))
        self.assertIn("at most 10", T.bulk_act_refusal("search", 11))
        self.assertIn("at most", T.bulk_act_refusal("search", 0))
        self.assertIn("no bulk form", T.bulk_act_refusal("delete-file", 1))
        self.assertIn("no bulk form", T.bulk_act_refusal("queue-remove", 1))
        self.assertIn("at most 25", T.bulk_act_refusal("monitor", 26))
        src = inspect.getsource(T.cmd_act_send)
        # checked before anything is read, journaled or sent
        self.assertLess(src.index("bulk_act_refusal("), src.index("act_fix(model"))

    def test_row_commands_come_from_the_row(self):
        r = row(5)
        self.assertEqual(S.fix_row_bulk_fs(r, "search"),
                         [{"do": "search", "instance": "radarr", "item": "5", "title": "Made Up 5"}])
        self.assertEqual(S.fix_row_bulk_fs(r, "unmonitor")[0]["do"], "unmonitor")
        self.assertEqual(S.fix_row_bulk_fs(r, "snooze"),
                         [{"do": "snooze", "instance": "radarr", "item": "5", "title": "Made Up 5", "days": "30"}])
        self.assertEqual(S.fix_row_bulk_fs(r, "subs"), [])
        self.assertEqual(S.fix_row_bulk_fs(dict(r, ignored=True), "search"), [])          # hidden
        self.assertEqual(S.fix_row_bulk_fs(dict(r, area="problem"), "search"), [])        # Broken now
        self.assertEqual(S.fix_row_bulk_fs(dict(r, snooze=dict(r["snooze"], snoozed=True)), "snooze"), [])
        whole = S.fix_row_bulk_fs(dict(r, snooze={"instance": "sonarr", "item": 7, "season": "*", "series": True,
                                                  "title": "S"}), "snooze")
        self.assertEqual(whole, [{"do": "snooze-series", "instance": "sonarr", "item": "7", "title": "S",
                                  "days": "30"}])
        season = S.fix_row_bulk_fs(dict(r, snooze={"instance": "sonarr", "item": 7, "season": 2, "title": "S"}),
                                   "snooze")
        self.assertEqual(season[0]["season"], "2")
        self.assertRegex(S.fix_bulk_key(season[0]), S.FIX_BULK_ACT_KEY_RX)
        self.assertEqual(S.fix_bulk_key(S.fix_row_bulk_fs(r, "search")[0]), "search|radarr|5||||")
        self.assertTrue(S.FIX_BULK_ACT_KEY_RX.pattern.endswith("\\Z"))

    def test_buttons_only_where_a_row_offers_them(self):
        S.PAGE_AUTH_FN = lambda: True
        h = S.fix_bulk_extra("search", [row(1)])
        self.assertIn(f"formaction='{S.FIX_BULK_ACT_POST}' name=kind value='search'", h)
        self.assertIn("Unmonitor the ticked…", h)
        self.assertIn("Skip the ticked for 30 days…", h)
        self.assertNotIn("Search subtitles", h)
        self.assertNotIn("Rescan", h)
        self.assertEqual(S.fix_bulk_extra("search", [dict(row(1), acts=[], snooze=None)]), "")
        S.PAGE_AUTH_FN = lambda: None                              # no page password: shown, off
        h = S.fix_bulk_extra("search", [row(1)])
        self.assertIn("<button disabled", h)
        self.assertNotIn("formaction", h)

    def test_one_shared_bar(self):
        S.PAGE_AUTH_FN = lambda: True
        h = S.hide_form("/fix?area=search", "/fix?area=search#search", False, fid="bh-x", area="search",
                        extra=S.fix_bulk_extra("search", [row(1)]))
        # 1.1.2 (R22-01): a To fix bar is one line on a phone, its other buttons behind More actions (bmbar)
        self.assertTrue(h.startswith("<form id=bh-x class='bulk inline stick bmbar' method=post "
                                     "action='/fix/ignore-bulk'>"))
        self.assertIn("<span class=tkn></span>", h)                                     # "N ticked" by CSS
        self.assertIn("Hide selected for good", h)
        self.assertIn("Search the ticked…", h)
        self.assertIn("select_all=search", h)                                           # select all in the section
        b = S.bulk_bar("bx", "/x", "/fix", ["<button>A</button> ", "", "<button>B</button> "], "<span>n</span>")
        self.assertEqual(b, "<form id=bx class='bulk inline stick' method=post action='/x'><input type=hidden "
                            "name=back value='/fix'><span class=tkn></span><span class='mut tksel'>"
                            "Selected in this section:</span> <button>A</button> <button>B</button> <span>n</span>"
                            "</form>")
        # adding a bulk action is one line: FIX_BULK_BUTTONS holds every section's extra buttons
        self.assertEqual([a for a, _f, _c in S.FIX_BULK_BUTTONS][-1], None)
        self.assertIn(("dubbed", "subs"), [a for a, _f, _c in S.FIX_BULK_BUTTONS])

    def test_confirm_lists_every_command(self):
        cmds = [(f"search:radarr:{n}", f"Made Up {n}", "radarr", S.fix_row_bulk_fs(row(n), "search")[0])
                for n in (1, 2)]
        p = {"kind": "search", "ids": ["search:radarr:1", "search:radarr:2", "x"], "cmds": cmds,
             "left": [("Made Up 3", "this row has no Search button")], "over": 1}
        h = S.render_fix_bulk_confirm(p, "/fix?area=search")
        self.assertIn("Search 2 titles?", h)
        self.assertIn("At most 10 a press", h)
        self.assertRegex(h, r"Made Up 1</div></td><td [^>]*><div class=v>radarr</div></td><td [^>]*><div class=v>Search<")
        self.assertIn("1 more are not in this press", h)
        self.assertIn("Made Up 3: this row has no Search button", h)
        self.assertIn("name=cmd value='search|radarr|1||||'", h)
        self.assertIn("name=id value='x'", h)
        self.assertIn("a search can&#x27;t be taken back", h)                               # the undo, said plainly
        self.assertIn(">Search 2 titles</button>", h)
        self.assertIn("dlg-info", h)
        self.assertNotIn("dlg-bad", h)
        # no tick box for a bulk search (the owner's decision of 2026-12-21: it deletes nothing)
        self.assertNotIn("name=understood", h)
        self.assertNotIn("I checked the list", h)
        self.assertNotIn("type=password", h)
        self.assertNotIn("role=alert", h)
        # the tick box the go button needs for the other kinds (owner's choice: a second deliberate step)
        um = [(r, t, lib, dict(f, do="unmonitor")) for r, t, lib, f in cmds]
        h = S.render_fix_bulk_confirm(dict(p, kind="unmonitor", cmds=um), "/fix?area=search")
        self.assertIn("<input type=checkbox name=understood value=1 required> I checked the list: unmonitor these 2 "
                      "titles</label>", h)
        h = S.render_fix_bulk_confirm(dict(p, kind="unmonitor", cmds=um[:1]), "/fix?area=search",
                                      error=S.FIX_BULK_UNTICKED)
        self.assertIn("I checked the list: unmonitor this title</label>", h)
        self.assertIn(f"<div class='banner warn' role=alert>{S._e(S.FIX_BULK_UNTICKED)}</div>", h)
        self.assertNotIn("\n", S.FIX_BULK_UNTICKED)
        # seasons and the other kinds' words
        sea = [("r", "Made Up 9", "sonarr", {"do": "search", "instance": "sonarr", "item": "9", "season": "2"})] * 3
        self.assertEqual(S.fix_bulk_check("search", sea), "I checked the list: search these 3 titles or seasons")
        self.assertEqual(S.fix_bulk_check("snooze", cmds),
                         "I checked the list: skip these 2 titles in the upgrade search for 30 days")
        self.assertEqual(S.fix_bulk_check("plex-refresh", cmds[:1]), "I checked the list: refresh this title in Plex")
        # nothing to send: no button, so no tick box
        h = S.render_fix_bulk_confirm(dict(p, cmds=[]), "/fix?area=search")
        self.assertNotIn("name=understood", h)


def act_ok(args, timeout, **kw):
    return subprocess.CompletedProcess(args, 0, json.dumps({"ok": True, "message": "sent"}) + "\n", "")


class Http(D.HttpBase):
    PW = "correct horse battery"

    def setUp(self):
        super().setUp()
        self.start()
        self.addCleanup(lambda: setattr(S, "PAGE_AUTH_FN", lambda: None))
        self.ran = []
        self.rows = [row(n) for n in range(1, 13)]
        self.svc.fix_items = lambda: [dict(r) for r in self.rows]
        self.svc.cfg.setdefault("instances", {}).setdefault("radarr", {"app": "radarr", "url": "http://r"})

        def run(args, timeout, **kw):
            self.ran.append(args)
            return act_ok(args, timeout)
        self.svc.act_runner = run

    def html(self):
        return dict(self.origin, Accept="text/html")

    def login(self):
        code, _, h = self.req("POST", "/settings/password", self.html(),
                              {"code": self.svc.setup_code(), "new": self.PW, "again": self.PW})
        self.assertEqual(code, 303)
        return dict(self.html(), Cookie=h["Set-Cookie"].split(";")[0])

    def post(self, hd, pairs):
        return self.req("POST", S.FIX_BULK_ACT_POST, hd, pairs)

    def test_preview_then_send_each_single_command(self):
        code, _, h = self.post(self.html(), [("kind", "search"), ("id", "search:radarr:1")])
        self.assertIn(code, (303, 401, 403))                     # no page password: refused
        ck = self.login()
        ids = [("id", f"search:radarr:{n}") for n in range(1, 13)]
        code, body, _ = self.post(ck, [("kind", "search"), ("back", "/fix?area=search")] + ids)
        body = body.decode()
        self.assertEqual(code, 200, body)
        self.assertEqual(self.ran, [])                            # the confirm page sends nothing
        self.assertIn("Search 10 titles?", body)                  # the cap
        self.assertIn("2 more are not in this press", body)
        keys = re.findall(r"name=cmd value='([^']+)'", body)
        self.assertEqual(len(keys), 10)
        # a command the confirm didn't list is never sent; a row fixed since is left out
        self.rows = [r for r in self.rows if r["id"] != "search:radarr:2"]
        code, _, h = self.post(ck, [("kind", "search"), ("back", "/fix?area=search"), ("confirmed", "1"),
                                    ("understood", "1")] + ids +
                               [("cmd", k) for k in keys if k != "search|radarr|3||||"])
        self.assertEqual(code, 303)
        self.assertTrue(h["Location"].startswith("/fix?area=search"), h["Location"])
        self.assertEqual(len(self.ran), 8, (h["Location"], list(self.svc.flash.values())[-1:]))
        for a in self.ran:
            self.assertIn("--do=search", a)
            self.assertIn("--bulk=8", a)                         # arrtool checks the press's size too
            self.assertNotIn("--understood", a)                  # no tick box for a search (2026-12-21)
        self.assertNotIn("--item=11", sum(self.ran, []))
        self.assertNotIn("--item=2", sum(self.ran, []))
        self.assertNotIn("--item=3", sum(self.ran, []))
        msg = list(self.svc.flash.values())[-1]
        self.assertIn("Search: 8 commands sent.", msg)

    def test_confirmed_without_the_tick_box_is_refused(self):
        # confirmed=1 alone isn't enough: the confirm page again with one line, and nothing is sent
        ck = self.login()
        ids = [("id", "search:radarr:1"), ("id", "search:radarr:2")]
        code, body, _ = self.post(ck, [("kind", "unmonitor"), ("back", "/fix?area=search")] + ids)
        keys = re.findall(r"name=cmd value='([^']+)'", body.decode())
        self.assertEqual(len(keys), 2)
        for extra in ([], [("understood", "0")], [("understood", "yes")]):
            code, body, _ = self.post(ck, [("kind", "unmonitor"), ("back", "/fix?area=search"), ("confirmed", "1")] +
                                      extra + ids + [("cmd", k) for k in keys])
            body = body.decode()
            self.assertEqual(code, 200, extra)
            self.assertIn(S._e(S.FIX_BULK_UNTICKED), body)
            self.assertIn("Unmonitor 2 titles?", body)
            self.assertEqual(re.findall(r"name=cmd value='([^']+)'", body), keys)     # the same list as before
            self.assertIn("I checked the list: unmonitor these 2 titles", body)
        self.assertEqual(self.ran, [])
        # a forged list without the tick: refused back to To fix, nothing sent
        code, _, h = self.post(ck, [("kind", "unmonitor"), ("back", "/fix?area=search"), ("confirmed", "1"),
                                    ("cmd", "../x")] + ids)
        self.assertEqual(code, 303)
        # not from a page (JSON): refused with the message
        code, body, _ = self.post(dict(ck, Accept="application/json"),
                                  [("kind", "unmonitor"), ("confirmed", "1")] + ids + [("cmd", k) for k in keys])
        self.assertEqual(code, 400)
        self.assertIn("I checked the list", body.decode())
        self.assertEqual(self.ran, [])
        # with the tick: sent, each command with --understood
        code, _, _ = self.post(ck, [("kind", "unmonitor"), ("back", "/fix?area=search"), ("confirmed", "1"),
                                    ("understood", "1")] + ids + [("cmd", k) for k in keys])
        self.assertEqual(code, 303)
        self.assertEqual(len(self.ran), 2)
        for a in self.ran:
            self.assertIn("--understood", a)
        # the service's own send and act() refuse without it too
        with self.assertRaises(ValueError):
            self.svc.fix_bulk_send("unmonitor", ["search:radarr:1"], keys, "/fix")
        with self.assertRaises(ValueError) as e:
            self.svc.act({"do": "unmonitor", "instance": "radarr", "item": "1", "title": "Made Up 1", "bulk": "1"})
        self.assertEqual(str(e.exception), S.FIX_BULK_UNTICKED)

    def test_search_sends_without_the_tick_box(self):
        # the owner's decision of 2026-12-21: the bulk Search confirm has no tick box; confirmed=1 with the confirm's
        # list sends, without --understood, and the cap, the list check and the journal (arrtool act) stay
        ck = self.login()
        ids = [("id", "search:radarr:1"), ("id", "search:radarr:2")]
        code, body, _ = self.post(ck, [("kind", "search"), ("back", "/fix?area=search")] + ids)
        body = body.decode()
        self.assertNotIn("name=understood", body)
        keys = re.findall(r"name=cmd value='([^']+)'", body)
        self.assertEqual(len(keys), 2)
        code, _, h = self.post(ck, [("kind", "search"), ("back", "/fix?area=search"), ("confirmed", "1")] + ids +
                               [("cmd", k) for k in keys])
        self.assertEqual(code, 303, h)
        self.assertEqual(len(self.ran), 2)
        for a in self.ran:
            self.assertIn("--bulk=2", a)
            self.assertNotIn("--understood", a)
        # act() takes a bulk search without the tick, but still checks the count
        self.svc.act_times.clear()
        self.svc.act_at.clear()
        with self.assertRaises(ValueError):
            self.svc.act({"do": "search", "instance": "radarr", "item": "1", "title": "Made Up 1", "bulk": "11"})

    def test_a_forged_or_oversized_cmd_list_refuses_the_whole_press(self):
        # 1.0.9 review (M1): docs/write-gates.md promises it; one good fingerprint beside junk, a fingerprint twice,
        # or more than the cap sends nothing (it used to drop the bad ones and send the rest)
        ck = self.login()
        ids = [("id", f"search:radarr:{n}") for n in range(1, 13)]
        code, body, _ = self.post(ck, [("kind", "search"), ("back", "/fix?area=search")] + ids)
        keys = re.findall(r"name=cmd value='([^']+)'", body.decode())
        self.assertEqual(len(keys), 10)
        go = [("kind", "search"), ("back", "/fix?area=search"), ("confirmed", "1"), ("understood", "1")] + ids
        for bad in ([keys[0], "../x"], [keys[0], keys[0]], keys + ["search|radarr|11||||"]):
            code, _, h = self.post(ck, go + [("cmd", k) for k in bad])
            self.assertEqual(code, 303, bad)
            self.assertIn("error=", h["Location"])
            self.assertEqual(self.ran, [], bad)
            # unticked: the same strict check (back to To fix, not the confirm again)
            code, _, h = self.post(ck, go[:3] + ids + [("cmd", k) for k in bad])
            self.assertEqual(code, 303, bad)
            self.assertEqual(self.ran, [], bad)
        for bad in ([keys[0], "../x"], [keys[0], keys[0]]):
            with self.assertRaisesRegex(ValueError, "didn't come from the confirm page"):
                self.svc.fix_bulk_send("search", ["search:radarr:1"], bad, "/fix", understood=True)
        self.assertEqual(self.ran, [])

    def test_refusals(self):
        ck = self.login()
        # a kind that isn't one, nothing ticked, a forged command list: nothing runs
        for pairs in ([("kind", "delete-file"), ("id", "search:radarr:1")],
                      [("kind", "search")],
                      [("kind", "search"), ("id", "search:radarr:1"), ("confirmed", "1"), ("cmd", "../x")],
                      [("kind", "search"), ("id", "search:radarr:1"), ("confirmed", "1")]):
            code, _, h = self.post(ck, pairs)
            self.assertEqual(code, 303, pairs)
        self.assertEqual(self.ran, [])
        # cross-origin
        code, _, _ = self.post({"Cookie": ck["Cookie"], "Accept": "text/html", "Origin": "http://evil.example"},
                               [("kind", "search"), ("id", "search:radarr:1")])
        self.assertEqual(code, 403)
        # Report only is checked by kind in the handler (owner decision 1.0.9: Skip still works), not by path
        self.assertNotIn(S.FIX_BULK_ACT_POST, S.REPORT_ONLY_POSTS)
        self.assertEqual(S.FIX_BULK_REPORT_ONLY_KINDS, {"snooze"})

    def test_report_only_lets_the_single_skip_through(self):
        # owner decision 1.0.9: the row's own Skip and Stop skipping work under Report only (this tool's own state,
        # never an app); every other /act that isn't a read is refused, an unknown do included
        ck = self.login()
        self.svc.cfg["report_only"] = {"enabled": True}
        self.svc.cfg["instances"]["sonarr"] = {"app": "sonarr", "url": "http://s"}
        base = {"instance": "radarr", "item": "3", "title": "Made Up 3", "back": "/fix"}
        tv = {"instance": "sonarr"}
        for do, extra in (("snooze", {"days": "30"}), ("unsnooze", {}), ("snooze-series", dict(tv, days="30")),
                          ("unsnooze-series", tv), ("sweep-hold", {})):
            with self.subTest(do=do):
                self.ran = []
                self.svc.act_times.clear()
                self.svc.act_at.clear()
                code, body, _ = self.req("POST", "/act", ck, dict(base, do=do, **extra))
                self.assertNotIn("All changes are paused", body.decode(), do)
                self.assertNotEqual(code, 409, do)
                self.assertEqual(len(self.ran), 1, (do, code, body[:300]))     # sent to arrtool, as ever
                self.assertIn(f"--do={do}", self.ran[0])
        self.ran = []
        for do in ("search", "subs", "refresh", "plex-refresh", "unmonitor", "monitor", "delete-file", "grab",
                   "sweep-allow", "nope", ""):
            with self.subTest(do=do):
                code, body, _ = self.req("POST", "/act", ck, dict(base, do=do))
                self.assertEqual(code, 409, do)
                self.assertIn("All changes are paused", body.decode())
        self.assertEqual(self.ran, [])
        # 1.1.1: Hold again only puts the upgrade search's guards back; Allow an upgrade… is refused
        self.assertEqual(S.ACT_REPORT_ONLY_OK, ("snooze", "unsnooze", "snooze-series", "unsnooze-series", "sweep-hold"))
        # arrtool agrees: these write sweep-meta.json and the journal only (no connect, no client), and a bulk
        # press of them passes its Report only check
        src = inspect.getsource(T.cmd_act_send)
        skip = src[src.index('if do in ("snooze-series", "unsnooze-series"):'):src.index('if do == "ls-keep":')]
        self.assertNotIn("connect(", skip)
        for fn in (T.sweep_snooze, T.sweep_snooze_series):
            body = inspect.getsource(fn)
            self.assertNotIn("connect(", body)
            self.assertNotIn("Client(", body)
            self.assertIn("sweep_meta_change(", body)
        body = inspect.getsource(T.sweep_meta_change)            # the one place both save through
        self.assertNotIn("connect(", body)
        self.assertNotIn("Client(", body)
        self.assertIn("save_meta(", body)
        self.assertTrue(set(T.BULK_REPORT_ONLY_OK) <= set(S.ACT_REPORT_ONLY_OK))

    def test_report_only_lets_only_skip_through(self):
        # owner decision 1.0.9: under Report only, Skip the ticked for 30 days… works (it writes only this tool's
        # own state, never an app); every other kind, and a kind that isn't one, is refused, confirm page included
        ck = self.login()
        self.svc.cfg["report_only"] = {"enabled": True}
        self.assertTrue(self.svc.report_only_on())
        ids = [("id", "search:radarr:1"), ("id", "search:radarr:2")]
        for kind in [k for k in S.FIX_BULK_ACTS if k != "snooze"] + ["delete-file", ""]:
            with self.subTest(kind=kind):
                for extra in ([], [("confirmed", "1"), ("understood", "1"), ("cmd", "search|radarr|1||||")]):
                    code, body, _ = self.post(ck, [("kind", kind)] + ids + extra)
                    self.assertEqual(code, 409, kind)
                    self.assertIn("All changes are paused", body.decode())
                with self.assertRaisesRegex(ValueError, "All changes are paused"):
                    self.svc.fix_bulk_send(kind, ["search:radarr:1"], ["search|radarr|1||||"], "/fix",
                                           understood=True)
        self.assertEqual(self.ran, [])
        # Skip: the confirm page, then each listed command, with the tick box, cap and --bulk as ever
        code, body, _ = self.post(ck, [("kind", "snooze")] + ids)
        self.assertEqual(code, 200)
        keys = re.findall(r"name=cmd value='([^']+)'", body.decode())
        self.assertEqual(len(keys), 2)
        code, _, _ = self.post(ck, [("kind", "snooze"), ("confirmed", "1")] + ids + [("cmd", k) for k in keys])
        self.assertEqual(code, 200)                                       # unticked: the confirm again
        self.assertEqual(self.ran, [])
        code, _, _ = self.post(ck, [("kind", "snooze"), ("confirmed", "1"), ("understood", "1")] + ids +
                               [("cmd", k) for k in keys])
        self.assertEqual(code, 303)
        self.assertEqual(len(self.ran), 2)
        for a in self.ran:
            self.assertIn("--do=snooze", a)
            self.assertIn("--bulk=2", a)
            self.assertIn("--understood", a)

    def test_snooze_and_unmonitor(self):
        ck = self.login()
        code, body, _ = self.post(ck, [("kind", "unmonitor"), ("id", "search:radarr:3")])
        self.assertIn("Unmonitor 1 title?", body.decode())
        self.assertIn("Monitor… on each title", body.decode())
        code, body, _ = self.post(ck, [("kind", "snooze"), ("id", "search:radarr:3"), ("id", "search:radarr:4")])
        keys = re.findall(r"name=cmd value='([^']+)'", body.decode())
        self.assertEqual(keys, ["snooze|radarr|3||||30", "snooze|radarr|4||||30"])
        code, _, _ = self.post(ck, [("kind", "snooze"), ("confirmed", "1"), ("understood", "1"),
                                    ("id", "search:radarr:3"), ("id", "search:radarr:4")] + [("cmd", k) for k in keys])
        self.assertEqual(code, 303)
        self.assertEqual([a[a.index("act"):] for a in self.ran],
                         [["act", "--do=snooze", "--instance=radarr", "--item=3", "--title=Made Up 3", "--days=30",
                           "--bulk=2", "--understood"],
                          ["act", "--do=snooze", "--instance=radarr", "--item=4", "--title=Made Up 4", "--days=30",
                           "--bulk=2", "--understood"]])


    def test_every_kind_confirms_then_sends(self):
        # review 1.0.9: Refresh the ticked in Plex… names no library (plex-refresh||||rk||), and its confirmed press
        # used to drop every command. Each kind in FIX_BULK_ACTS: a confirm page, then each listed command sent
        self.svc.cfg["plex"] = {"url": "http://plex"}
        self.svc.cfg["jellyfin"] = {"url": "http://jellyfin"}
        self.svc.cfg.setdefault("bazarr", {"url": "http://bazarr"})
        extra = {"subs": {"do": "subs", "instance": "radarr", "label": "Search subtitles"},
                 "refresh": {"do": "refresh", "instance": "radarr", "label": "Rescan files"},
                 "plex-refresh": {"do": "plex-refresh", "label": "Refresh in Plex"},
                 "ms-refresh": {"do": "ms-refresh", "server": "jellyfin", "label": "Refresh in Jellyfin"},
                 "monitor": {"do": "monitor", "instance": "radarr", "label": "Monitor…"},
                 "sweep-allow": {"do": "sweep-allow", "instance": "radarr", "label": "Let the upgrade search replace "
                                 "this…", "bulk_key": "0123456789abcdef-handpicked", "bulk_files": "M.mkv"}}

        def rows_for(n):
            r = row(n)
            for kind, a in extra.items():
                a = dict(a, title=f"Made Up {n}")
                a.update({"rk": str(900 + n)} if kind == "plex-refresh" else {"rk": f"{n:032x}"} if kind == "ms-refresh" else
                         {"item": str(n)})
                r["acts"] = r["acts"] + [a]
            return r
        self.rows = [rows_for(n) for n in (1, 2)]
        ck = self.login()
        ids = [("id", "search:radarr:1"), ("id", "search:radarr:2")]
        self.assertEqual(set(S.FIX_BULK_ACTS), {"search", "subs", "refresh", "plex-refresh", "ms-refresh", "unmonitor", "monitor",
                                                "snooze", "unsnooze", "sweep-allow"})
        for kind, spec in S.FIX_BULK_ACTS.items():
            with self.subTest(kind=kind):
                self.ran = []
                # 1.3.0: Stop skipping the ticked… is offered on rows the upgrade search skips now
                self.rows = [dict(r, snooze=dict(r["snooze"], snoozed=kind == "unsnooze")) for r in self.rows]
                self.svc.act_times.clear()
                self.svc.act_at.clear()
                code, body, _ = self.post(ck, [("kind", kind), ("back", "/fix?area=search")] + ids)
                body = body.decode()
                self.assertEqual(code, 200, body[:500])
                keys = re.findall(r"name=cmd value='([^']+)'", body)
                self.assertEqual(len(keys), 2, body[:2000])
                for k in keys:
                    self.assertRegex(k, S.FIX_BULK_ACT_KEY_RX)
                self.assertEqual(self.ran, [])
                if S.fix_bulk_ticks(kind):
                    self.assertIn(f"I checked the list: {spec['check'].format(these='these 2 titles')}</label>", body)
                else:
                    self.assertNotIn("name=understood", body)
                self.assertIn(">" + spec["go"].format(n="2 titles") + "</button>", body)
                code, _, h = self.post(ck, [("kind", kind), ("back", "/fix?area=search"), ("confirmed", "1"),
                                            ("understood", "1")] + ids + [("cmd", k) for k in keys])
                self.assertEqual(code, 303)
                msg = list(self.svc.flash.values())[-1]
                self.assertEqual(len(self.ran), 2, msg)
                self.assertIn(f"{spec['verb']}: 2 commands sent.", msg)
                for a in self.ran:
                    self.assertIn("--bulk=2", a)
                    self.assertTrue(any(x.startswith("--do=") and x[5:] in spec["dos"] for x in a), a)
        self.assertEqual(S.fix_bulk_key({"do": "plex-refresh", "rk": "901"}), "plex-refresh|||||901|")

    def test_jellyfin_and_emby_take_20_a_press(self):
        """1.3.0 (M7-1): each item is still the single command, and its fingerprint names the server and that server's id"""
        self.assertEqual((T.BULK_ACT_MAX["ms-refresh"], T.bulk_act_refusal("ms-refresh", 20)), (20, None))
        self.assertTrue(T.bulk_act_refusal("ms-refresh", 21))
        self.assertTrue(S.fix_bulk_ticks("ms-refresh"))
        k = S.fix_bulk_key({"do": "ms-refresh", "server": "emby", "rk": "12345"})
        self.assertEqual(k, "ms-refresh|emby||||12345|")
        rx = S.FIX_BULK_ACT_KEY_RX
        self.assertTrue(rx.match(k) and rx.match(f"ms-refresh|jellyfin||||{'a' * 32}|"))
        for bad in (f"ms-refresh|plexy||||{'a' * 32}|", f"ms-refresh|||||{'a' * 32}|", f"search|jellyfin||||{'a' * 32}|",
                    f"ms-refresh|jellyfin||||{'a' * 31}|", f"ms-refresh|jellyfin||||{'a' * 32}|\n"):
            self.assertFalse(rx.match(bad), bad)
        self.assertEqual(S.fix_bulk_what({"do": "ms-refresh", "server": "emby"}), "Refresh in Emby")

    def test_21_ticked_items_never_go_out_in_one_press(self):
        """1.3.0 (M7-1): the limit holds on the server, whatever the page or a forged form sends"""
        self.rows = [dict(row(n), acts=[{"do": "ms-refresh", "server": "jellyfin", "rk": f"{n:032x}", "title": f"Made Up {n}",
                                         "label": "Refresh in Jellyfin/Emby…"}]) for n in range(1, 22)]
        ck = self.login()
        self.svc.cfg["jellyfin"] = {"url": "http://jf:8096"}
        form = [("kind", "ms-refresh"), ("back", "/fix?area=search")] + [("id", r["id"]) for r in self.rows]
        code, body, _ = self.post(ck, form)
        self.assertEqual(code, 200)
        keys = re.findall(r"name=cmd value='([^']+)'", body.decode())
        self.assertEqual(len(keys), 20)                                 # the confirm page lists 20, the 21st waits
        every = [S.fix_bulk_key({"do": "ms-refresh", "server": "jellyfin", "rk": f"{n:032x}"}) for n in range(1, 22)]
        self.assertEqual(set(keys), set(every[:20]))
        self.post(ck, form + [("confirmed", "1"), ("understood", "1")] + [("cmd", k) for k in every])
        self.assertEqual(self.ran, [])                                  # 21 in a forged list: the whole press is refused
        self.assertIn("nothing was sent", list(self.svc.flash.values())[-1])
        self.post(ck, form + [("confirmed", "1")] + [("cmd", k) for k in keys])
        self.assertEqual(self.ran, [])                                  # without the tick box: nothing
        self.post(ck, form + [("confirmed", "1"), ("understood", "1")] + [("cmd", k) for k in keys])
        self.assertEqual(len(self.ran), 20)

    def test_key_library_agrees_with_arrtool_instance_names(self):
        # the confirm's library part is arrtool's own instance-name pattern: what one accepts, the other does
        rx = S.FIX_BULK_ACT_KEY_RX
        for name in ("radarr", "a" * 101, "Sonarr_4K.x-1"):
            self.assertTrue(T.INSTANCE_NAME_RX.match(name), name)
            self.assertTrue(rx.match(f"search|{name}|5||||"), name)
        for name in ("a" * 102, ".x", "-x", "a b", "a/b"):
            self.assertFalse(T.INSTANCE_NAME_RX.match(name), name)
            self.assertFalse(rx.match(f"search|{name}|5||||"), name)
        # an empty library: Refresh in Plex only
        self.assertTrue(rx.match("plex-refresh|||||901|"))
        for do in ("search", "unmonitor", "snooze", "refresh", "plex-refres", "plex-refreshx"):
            self.assertFalse(rx.match(f"{do}||5||||"), do)

    def test_skip_cap_fits_the_page_rate_limit(self):
        # one press never asks for more than the page sends in ACT_BURST's window
        for kind, spec in S.FIX_BULK_ACTS.items():
            self.assertLessEqual(spec["max"], S.ACT_BURST[0], kind)
        self.assertEqual(S.FIX_BULK_ACTS["snooze"]["max"], S.ACT_BURST[0])


class RealowBulk(unittest.TestCase):
    """item 1: the Dubbed / Foreign-language bars' button, the same gate as the row's (REALLOW_POST)"""

    def setUp(self):
        self.addCleanup(lambda: setattr(S, "PAGE_AUTH_FN", lambda: None))

    def rows(self, area="dubbed"):
        return [{"id": f"{area}:radarr:{n}", "area": area, "gate": S.realow_gate(f"{area}:radarr:{n}", 1)}
                for n in (1, 2)]

    def test_the_bar_button(self):
        S.PAGE_AUTH_FN = lambda: True
        h = S.fix_bulk_extra("dubbed", self.rows())
        self.assertIn(f"formaction='{S.REALLOW_POST}'", h)
        self.assertIn("Let the upgrade search replace the ticked…", h)
        self.assertIn(f"at most {S.REALLOW_MAX} files a press", h)
        self.assertIn("try other copies of the ticked…", S.fix_bulk_extra("subs", self.rows("subs")))
        self.assertEqual(S.fix_bulk_extra("dubbed", [dict(r, ignored=True) for r in self.rows()]), "")
        self.assertEqual(S.realow_bulk_button([{"id": "x", "gate": {"action": S.REPLABEL_POST}}]), "")
        S.PAGE_AUTH_FN = lambda: None
        self.assertIn("<button disabled", S.fix_bulk_extra("dubbed", self.rows()))

    def test_the_gate_takes_a_bar_of_ticks(self):
        # the bar sends up to BULK_HIDE_MAX row ids; the gate reads them all, caps files at REALLOW_MAX (50) in the
        # service and arrtool, and its confirm stays red with the tick box and Undo this run…
        self.assertGreaterEqual(S.REALLOW_FORM_MAX, S.BULK_HIDE_FORM_MAX)
        self.assertLessEqual(S.REALLOW_MAX, 50)
        self.assertEqual(S.REALLOW_MAX, T.REALLOW_MAX)
        src = inspect.getsource(S.Handler._realow_post)
        self.assertIn('[v for k, v in got if k == "id"][:BULK_HIDE_MAX]', src)
        self.assertIn("realow_on(", src)                       # still behind sub_audit.low_score_real_groups
        self.assertFalse(T.realow_on({}))


class TickCount(unittest.TestCase):
    """1.0.9: the bar counts the ticks live (a CSS counter per section) and says each button's cap in one line, built
    from the constants the gates check; Leaving Soon's bar shows with nothing ticked too, saying so"""

    def setUp(self):
        self.addCleanup(lambda: setattr(S, "PAGE_AUTH_FN", lambda: None))

    def test_the_counter_counts_per_section(self):
        css = S.CSS
        # each section that holds a bar starts its own count; a ticked box in it adds one; the bar shows the total
        self.assertIn("section:has(form.bulk){counter-reset:tk}section:has(form.bulk) input.bsel:checked"
                      "{counter-increment:tk}", css)
        self.assertIn("section:has(input.bsel:checked) form.bulk span.tkn::before{content:counter(tk) ' ticked'}", css)
        self.assertIn("form.bulk span.tkn::after{content:':'}", css)
        # a closed fold's rows can't be counted by CSS: the bar says so rather than show a count that looks whole
        self.assertIn("section:has(details:not([open]) input.bsel:checked) form.bulk span.tkn::after{content:' in open "
                      "lists, more in a closed one:'}", css)
        self.assertIn("form.bulk>span.caps{flex-basis:100%;", css)               # the caps: a line of their own
        # one bar per To fix section: each its own form, inside its own section, so each counts only its own ticks
        S.PAGE_AUTH_FN = lambda: True
        h = S.render_fix([row(1), row(2), row(3, area="subs", acts=[])], tab="all")
        self.assertEqual(h.count("<span class=tkn></span>"), h.count("class='bulk inline stick"))
        self.assertGreaterEqual(h.count("<span class=tkn></span>"), 1)

    def test_caps_line_comes_from_the_constants(self):
        acts = S.FIX_BULK_ACTS
        self.assertEqual(S.fix_bulk_caps("search", [row(1)]),
                         [("to search", acts["search"]["max"]), ("to unmonitor", acts["unmonitor"]["max"]),
                          ("to skip", acts["snooze"]["max"])])
        # each kind's cap is the one arrtool checks (never a second copy)
        for k, spec in acts.items():
            self.assertEqual(spec["max"], min(T.BULK_ACT_MAX[d] for d in spec["dos"]))
            self.assertTrue(spec["cap"])
        S.PAGE_AUTH_FN = lambda: True
        h = S.hide_form("/fix?area=search", "/fix?area=search#search", False, fid="bh-x", area="search",
                        extra=S.fix_bulk_extra("search", [row(1)]), caps=S.fix_bulk_caps("search", [row(1)]))
        # buttons that share a cap share one entry: search and unmonitor
        self.assertEqual(acts["search"]["max"], acts["unmonitor"]["max"])
        want = (f"Per press, at most: {S.BULK_HIDE_MAX} to hide · {acts['search']['max']} to search or unmonitor · "
                f"{acts['snooze']['max']} to skip")
        self.assertIn(f"<span class='mut caps'>{want}</span>", h)
        # the relabel buttons' caps are their gates' own (files)
        rl = [{"id": f"dubbed:radarr:{n}", "area": "dubbed", "gate": S.realow_gate(f"dubbed:radarr:{n}", 1)}
              for n in (1, 2)]
        self.assertEqual(S.fix_bulk_caps("dubbed", rl), [("files to replace", S.REALLOW_MAX)])
        self.assertEqual(S.fix_bulk_caps("dubbed", [dict(r, ignored=True) for r in rl]), [])   # no button, no cap
        line = S.bulk_caps_line([("to hide", 200), ("to stage", 50), ("files to replace", 50), ("to search", 10),
                                 ("to rescan", 20), ("to search", 10), ("to unmonitor", 10), ("x", 0)])
        self.assertEqual(line, "<span class='mut caps'>Per press, at most: 200 to hide · 50 to stage · 50 files to "
                               "replace · 10 to search or unmonitor · 20 to rescan</span>")
        self.assertEqual(S.bulk_caps_line([]), "")

    def test_each_button_names_its_cap_in_its_tip(self):
        S.PAGE_AUTH_FN = lambda: True
        h = S.fix_bulk_extra("search", [row(1)])
        for k in ("search", "unmonitor", "snooze"):
            self.assertIn(f"at most {S.FIX_BULK_ACTS[k]['max']} a press", h)
        h = S.hide_form("/fix", "/fix?area=x#x", False, ov={"radarr": ["Keep"]}, stageable=["radarr"], area="x")
        self.assertIn(f"title='At most {S.BULK_HIDE_MAX} rows a press'>Hide<span class=bxl> selected for</span> 30 "
                      "days", h)
        self.assertIn(f"At most {S.BULK_MAX} titles a press", h)
        self.assertIn(f"{S.BULK_MAX} to stage", h)

    def test_leaving_soon_bar_shows_unticked(self):
        h = S.bulk_form("bulk-ls", {"radarr": ["Keep", "Efficient"]}, ["radarr"], "/leaving-soon", section=True,
                        hint=False)
        self.assertTrue(h.startswith(f"<form id=bulk-ls class='bulk inline stick' method=post action='{S.BULK_POST}'>"))
        self.assertIn("<span class=tkn></span>", h)                                    # the count, as the others
        self.assertIn("<span class='mut tkoff'>Tick titles first.</span>", h)                # nothing ticked yet: said
        self.assertIn(f"Per press, at most: {S.BULK_MAX} to stage", h)
        self.assertIn("name=variant value='Keep'", h)
        self.assertIn("name=variant value='Efficient'", h)
        css = S.CSS
        # no longer hidden until a title is ticked (H12's earlier choice); quiet and not pressable by pointer instead
        self.assertNotIn("form#bulk-ls{display:none}", css)
        self.assertIn("section:not(:has(input.bsel:checked)) form#bulk-ls button{opacity:.5;pointer-events:none}", css)
        self.assertIn("section:not(:has(input.bsel:checked)) form#bulk-ls>span.tksel{display:none}", css)
        # a press with nothing ticked anyway (keyboard) stages nothing: the service refuses it before reading anything
        svc = S.Service.__new__(S.Service)
        with self.assertRaisesRegex(ValueError, "tick at least one title first"):
            svc.stage_bulk("Keep", [])


class Docs(unittest.TestCase):
    def test_write_gates(self):
        with open(os.path.join(ROOT, "docs", "write-gates.md"), encoding="utf-8") as fh:
            wg = fh.read()
        for want in ("`/fix/bulk-act`", "BULK_ACT_MAX", "--bulk", "Let the upgrade search replace the ticked…",
                     "Search the ticked…", "Unmonitor the ticked…", "Skip the ticked for 30 days…"):
            self.assertIn(want, wg)


if __name__ == "__main__":
    unittest.main()
