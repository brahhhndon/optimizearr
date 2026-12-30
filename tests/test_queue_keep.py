"""Queue's "Remove from the queue, keep the torrent and its files" (queue-keep, the owner's decision 7 of 2026-12-21)
and the two tightened confirms (decision 8): a torrent's Remove… needs its red confirm's tick box in the service and in
arrtool, and Leaving Soon's Turn delete on… is a red danger confirm (tests/test_page_routes.py has its HTTP flow).
The new write: its own exact-shape gate, torrents only (read again inside the gate), protected libraries as Remove…,
journaled attempt -> ok / error, a dry run (--preview) for the amber confirm page. Offline.
Run: python3 -m unittest discover -s tests -v"""
import html
import json
import os
import re
import sys
import unittest
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.dirname(HERE))
import _testenv  # noqa: E402,F401  each test starts clean (tests/_testenv.py)
import arrtool as T  # noqa: E402
import service as S  # noqa: E402
import test_safe_commands as SC  # noqa: E402

KEEP = "/queue/3?removeFromClient=false&blocklist=false&skipRedownload=false&changeCategory=false"


def arr(protocols, protect=True):
    """a page client (safe_actions) whose /queue/details answers one record, its protocol taken from protocols in turn
    (the last one repeats): the record cmd_act reads, then the one the gate reads again"""
    c = SC.client(protect=protect, safe=True)
    seq = list(protocols)

    def send(m, p, d):
        c.sent.append((m, p, json.loads(d) if d else None))
        if m == "GET" and p.startswith("/queue/details"):
            proto = seq.pop(0) if len(seq) > 1 else seq[0]
            if proto == "unreadable":
                raise RuntimeError("HTTP 500")
            return [{"id": 3, "movieId": 12, "protocol": proto, "title": "Parasite.2019.1080p", "downloadId": "ABCDEF",
                     "downloadClient": "qb"}]
        return {}
    c._send = send
    return c


def deletes(c):
    return [x[1] for x in c.sent if x[0] == "DELETE"]


class Gate(unittest.TestCase):
    def test_only_the_bound_exact_shape_of_a_torrent(self):
        c = arr(["torrent"])
        with self.assertRaises(T.Abort):                      # not bound: refused
            c.delete(KEEP)
        c.queue_keep = KEEP
        c.delete(KEEP)
        self.assertEqual(deletes(c), [KEEP])
        for odd in (KEEP.replace("removeFromClient=false", "removeFromClient=true"),
                    KEEP.replace("blocklist=false", "blocklist=true"),
                    KEEP.replace("skipRedownload=false", "skipRedownload=true"),
                    KEEP.replace("changeCategory=false", "changeCategory=true"),
                    KEEP.replace("/queue/3", "/queue/4"), KEEP + "&x=1", "/queue/3"):
            with self.subTest(path=odd):
                c = arr(["torrent"])
                c.queue_keep = odd                            # even bound, another shape is not this gate's
                self.assertFalse(c._queue_keep_ok("DELETE", odd, None))
                with self.assertRaises(T.Abort):
                    c.delete(odd)
                self.assertEqual(deletes(c), [])
        c = arr(["torrent"])
        c.queue_keep = KEEP
        self.assertFalse(c._queue_keep_ok("DELETE", KEEP, {"id": 3}))     # no body
        self.assertFalse(c._queue_keep_ok("PUT", KEEP, None))
        other = KEEP.replace("/queue/3", "/queue/4")
        self.assertFalse(c._queue_keep_ok("DELETE", other, None))          # only the one path bound

    def test_usenet_or_an_unread_record_is_refused_inside_the_gate(self):
        for proto in ("usenet", "unknown", "unreadable"):
            with self.subTest(proto=proto):
                c = arr([proto])
                c.queue_keep = KEEP
                with self.assertRaises(T.Abort):
                    c.delete(KEEP)
                self.assertEqual(deletes(c), [])

    def test_bound_it_never_opens_the_remove_regex(self):
        c = arr(["torrent"])
        c.queue_keep = KEEP
        c.queue_remove = KEEP.replace("removeFromClient=false", "removeFromClient=true")
        with self.assertRaises(T.Abort):                      # Remove…'s path is not reached while keep is bound
            c.delete(c.queue_remove)
        self.assertEqual(deletes(c), [])

    def test_a_protected_library_takes_it_as_it_takes_remove(self):
        for protect in (True, False):
            c = arr(["torrent"], protect=protect)
            c.queue_keep = KEEP
            c.delete(KEEP)
            self.assertEqual(deletes(c), [KEEP], protect)

    def test_the_shape_constant(self):
        self.assertTrue(T.QUEUE_KEEP_RX.match(KEEP))
        self.assertIn("queue-keep", T.CONFIRM_ACTIONS)
        self.assertIn("queue-keep", T.PREVIEW_ACTIONS)
        self.assertNotIn("queue-keep", T.DANGER_ACTIONS)       # amber: nothing is deleted
        self.assertNotIn("queue-keep", T.BULK_ACT_MAX)          # one row a press


class Act(SC.Act):
    def test_a_torrent_is_taken_off_and_journaled(self):
        c = arr(["torrent"])
        res = self.run_act({"kr": (c, "radarr", "5.0")}, do="queue-keep", queue=3)    # kr is protected
        self.assertTrue(res["ok"])
        self.assertIn("stay in the download client", res["message"])
        self.assertEqual(deletes(c), [KEEP])
        rows = [r for r in self.journal() if r.get("method") == "DELETE"]
        self.assertEqual([r["phase"] for r in rows], ["attempt", "ok"])
        self.assertEqual(rows[0]["what"], "Remove from queue, keep the torrent: Parasite: Parasite.2019.1080p")
        self.assertEqual(rows[0]["downloadId"], "ABCDEF")
        self.assertEqual(rows[0]["path"], KEEP)

    def test_usenet_is_refused_before_anything_is_journaled_or_sent(self):
        for proto in ("usenet", "unknown"):
            c = arr([proto])
            with self.assertRaises(T.Abort) as cm:
                self.run_act({"kr": (c, "radarr", "5.0")}, do="queue-keep", queue=3)
            self.assertIn("only a torrent", str(cm.exception))
            self.assertEqual(deletes(c), [])
        self.assertFalse(os.path.isdir(os.path.join(self.tmp, "journals")) and self.journal())

    def test_the_gate_reads_it_again_right_before_the_send(self):
        c = arr(["torrent", "usenet"])                       # a torrent when checked, Usenet by the send
        with self.assertRaises(T.Abort):
            self.run_act({"kr": (c, "radarr", "5.0")}, do="queue-keep", queue=3)
        self.assertEqual(deletes(c), [])

    def test_another_titles_download_is_refused(self):
        c = arr(["torrent"])
        with self.assertRaises(T.Abort):
            self.run_act({"kr": (c, "radarr", "5.0")}, do="queue-keep", queue=3, item=13)
        self.assertEqual(deletes(c), [])

    def test_preview_only_reads(self):
        c = arr(["torrent"])
        res = self.run_act({"kr": (c, "radarr", "5.0")}, do="queue-keep", queue=3, preview=True)
        self.assertEqual(res["preview"]["protocol"], "torrent")
        self.assertEqual(res["preview"]["sends"], f"DELETE {KEEP}")
        self.assertEqual([x for x in c.sent if x[0] != "GET"], [])

    def test_an_error_answer_is_journaled(self):
        c = arr(["torrent"])
        base = c._send

        def send(m, p, d):
            if m == "DELETE":
                raise RuntimeError("HTTP 500")
            return base(m, p, d)
        c._send = send
        with self.assertRaises(T.Abort):                      # cmd_act turns the arr's error into its words
            self.run_act({"kr": (c, "radarr", "5.0")}, do="queue-keep", queue=3)
        self.assertEqual([r["phase"] for r in self.journal() if r.get("method") == "DELETE"], ["attempt", "error"])

    def test_remove_with_files_needs_the_tick_in_arrtool(self):
        c = arr(["torrent"])
        snap = {"configured": True, "ok": True, "label": "qBittorrent", "torrents": {"abcdef": {"hash": "abcdef"}}}
        with mock.patch.object(T, "qbit_snapshot", lambda *a, **k: snap), \
                mock.patch.object(T, "shared_payload_reason", lambda t, s: ""), \
                mock.patch.object(T, "queue_id_owners", lambda m, cl, **k: {"abcdef": {"kr"}}):
            with self.assertRaises(T.Abort) as cm:
                self.run_act({"kr": (c, "radarr", "5.0")}, do="queue-remove", queue=3)
            self.assertIn(T.QUEUE_REMOVE_FILES_UNTICKED, str(cm.exception))
            self.assertEqual(deletes(c), [])
            self.assertFalse(os.path.isdir(os.path.join(self.tmp, "journals")) and self.journal())
            self.run_act({"kr": (c, "radarr", "5.0")}, do="queue-remove", queue=3, understood=True)
        self.assertEqual(deletes(c), [KEEP.replace("removeFromClient=false", "removeFromClient=true")])

    def test_a_download_named_after_its_address(self):
        """1.2.8: SABnzbd names one it still fetches by its address, the indexer's key included"""
        for proto, do in (("usenet", "queue-remove"), ("torrent", "queue-keep")):
            with self.subTest(do=do):
                c = arr([proto])
                c._send = lambda m, p, d, _send=c._send: [dict(x, title="fetch https://ix.example/api?r=MadeUpKey77aa") for x in a] \
                    if isinstance(a := _send(m, p, d), list) else a
                kw = dict(do=do, queue=3)
                said = [json.dumps(self.run_act({"kr": (c, "radarr", "5.0")}, preview=True, **kw)),
                        json.dumps(self.run_act({"kr": (c, "radarr", "5.0")}, **kw)), json.dumps(self.journal())]
                for x in said:
                    self.assertIn("https://ix.example/[address hidden]", x)
                    self.assertNotIn("MadeUpKey77aa", x)

    KEPT = "cross-seeded: B uses the same files"

    def act_remove(self, why, rf=None, **kw):
        """queue-remove with the shared check answering why and Remove Failed rf -> (result, the DELETEs)"""
        c = arr(["torrent"])
        snap = {"configured": True, "ok": True, "label": "qBittorrent", "torrents": {"abcdef": {"hash": "abcdef"}}}
        with mock.patch.object(T, "qbit_snapshot", lambda *a, **k: snap), \
                mock.patch.object(T, "shared_payload_reason", lambda t, s: why), \
                mock.patch.object(T, "act_remove_failed", lambda cli, n: rf), \
                mock.patch.object(T, "queue_id_owners", lambda m, cl, **k: {"abcdef": {"kr"}}):
            res = self.run_act({"kr": (c, "radarr", "5.0")}, do="queue-remove", queue=3, **kw)
        self.assertEqual([x for x in c.sent if x[0] not in ("GET", "DELETE")], [])
        return res, deletes(c)

    def test_the_press_asks_remove_failed_again(self):
        """1.2.11 (press-3): a form that says "kept" is only a wish"""
        for rf, bl in ((False, "true"), (True, "false"), (None, "false")):
            _, sent = self.act_remove(self.KEPT, rf, blocklist=True, keep_torrent=True)
            self.assertIn(f"removeFromClient=false&blocklist={bl}", sent[0])

    def test_the_dry_run_says_what_the_removal_will_do(self):
        """1.1.3 (B-07): the same checks, only reads; the plan it shows is what the removal then does"""
        for why, rf, bl, want in (("", None, False, (None, True, False)), ("", None, True, (None, True, True)),
                                  (self.KEPT, None, False, (self.KEPT, False, False)),
                                  (self.KEPT, True, True, (self.KEPT, False, False)),
                                  (self.KEPT, None, True, (self.KEPT, False, False)),
                                  (self.KEPT, False, True, (self.KEPT, False, True))):
            with self.subTest(why=why, rf=rf, bl=bl):
                res, sent = self.act_remove(why, rf, blocklist=bl, preview=True)
                p = res["preview"]
                self.assertEqual((p["keep"], p["from_client"], p["blocklist"]), want)
                self.assertEqual(bool(p["not_blocklisted"]), bl and not want[2])
                self.assertIs(p["finished"], False)
                self.assertEqual(sent, [])
                self.assertFalse(os.path.isdir(os.path.join(self.tmp, "journals")) and self.journal())
        for why, rf, bl in (("", None, True), (self.KEPT, True, True), (self.KEPT, False, True)):
            p = self.act_remove(why, rf, blocklist=bl, preview=True)[0]["preview"]
            _, sent = self.act_remove(why, rf, blocklist=bl, understood=True)
            self.assertIn(f"removeFromClient={'true' if p['from_client'] else 'false'}&blocklist="
                          f"{'true' if p['blocklist'] else 'false'}", sent[0])

    def test_said_to_stay_it_stays_even_when_it_could_go_now(self):
        res, sent = self.act_remove("", keep_torrent=True, understood=True)
        self.assertEqual(sent, [KEEP])
        self.assertIn(T.QUEUE_REMOVE_KEPT_AS_SAID, res["message"])
        _, sent = self.act_remove("", True, keep_torrent=True, blocklist=True)       # Remove Failed on: no blocklist
        self.assertEqual(sent, [KEEP])

    def test_said_to_go_it_still_stays_when_shared_by_then(self):
        _, sent = self.act_remove(self.KEPT, understood=True)
        self.assertEqual(sent, [KEEP])

    def test_a_usenet_remove_needs_no_tick(self):
        c = arr(["usenet"])
        self.run_act({"kr": (c, "radarr", "5.0")}, do="queue-remove", queue=3)
        self.assertEqual(deletes(c), [KEEP])


class Page(SC.Page):
    def queue_report(self, protocol):
        os.makedirs(self.svc.state_dir, exist_ok=True)
        with open(os.path.join(self.svc.state_dir, "queue-clean.json"), "w") as fh:
            json.dump({"rows": [{"instance": "kr", "queue_id": 7, "downloadId": "abc", "title": "CleanTree",
                                 "category": "stalled", "detail": "", "protocol": protocol, "movieId": 12}]}, fh)

    def form(self, **kw):
        return dict({"do": "queue-keep", "instance": "kr", "item": "12", "queue": "7", "title": "CleanTree",
                     "release": "CleanTree.2020", "back": "/queue"}, **kw)

    def test_the_amber_confirm_runs_the_dry_run_then_the_command(self):
        self.start()
        ck = self.set_password()
        self.queue_report("torrent")
        self.fake_runner({"ok": True, "preview": {"protocol": "torrent", "release": "CleanTree.2020", "client": "qb",
                                                  "sends": "DELETE " + KEEP}})
        code, body, _ = self.req("POST", "/act", self.html(ck), self.form())
        page = body.decode()
        self.assertEqual(code, 200)
        self.assertIn("class='dlg dlg-warn'", page)                         # amber: nothing is deleted
        self.assertIn("class='amber'", page)
        self.assertNotIn("name=understood", page)                           # no tick box
        self.assertIn(S._e(S.QUEUE_KEEP_LABEL), page)
        self.assertIn("Radarr/Sonarr may grab it again", page)              # the stated undo
        self.assertEqual(self.ran[-1][-1], "--preview")                     # only the dry run ran
        self.assertEqual(len(self.ran), 1)
        self.fake_runner({"ok": True, "message": "kr: took it off the queue"})
        code, _, h = self.req("POST", "/act", self.html(ck), self.form(confirmed="1"))
        self.assertEqual(code, 303)
        self.assertEqual(self.ran[-1][-6:], ["act", "--do=queue-keep", "--instance=kr", "--item=12",
                                             "--title=CleanTree", "--queue=7"])
        page = self.req("GET", "/queue", ck)[1].decode()
        self.assertIn("taken off the queue just now", page)

    def test_a_refused_dry_run_shows_no_button(self):
        self.start()
        ck = self.set_password()
        self.queue_report("torrent")
        self.fake_runner({"ok": False}, rc=2)
        code, _, h = self.req("POST", "/act", self.html(ck), self.form())
        self.assertEqual(code, 303)
        self.assertIn("error=", h["Location"])
        self.assertTrue(all("--preview" in a for a in self.ran))

    def test_the_service_refuses_usenet_and_any_blocklist(self):
        self.start()
        ck = self.set_password()
        self.queue_report("usenet")
        with self.assertRaises(ValueError):
            self.svc.act_args(self.form())
        self.queue_report("torrent")
        with self.assertRaises(ValueError):
            self.svc.act_args(self.form(blocklist="1"))
        args, _ = self.svc.act_args(self.form())
        self.assertNotIn("--blocklist", args)
        self.assertIn("--queue=7", args)

    def test_the_queue_row_offers_it_only_for_a_torrent(self):
        libs = {"kr": {"app": "radarr", "mode": "protect"}}
        r = {"instance": "kr", "category": "stalled", "movieId": 12, "queue_id": 7, "protocol": "torrent",
             "title": "CleanTree"}
        acts = [a for a in S.queue_acts(r, libs) if a["do"] == "queue-keep"]
        self.assertEqual(len(acts), 1)
        self.assertNotIn("blocklist", acts[0])
        self.assertEqual([a for a in S.queue_acts(dict(r, protocol="usenet"), libs) if a["do"] == "queue-keep"], [])

    def test_remove_with_files_needs_the_tick_in_the_service(self):
        self.start()
        ck = self.set_password()
        self.queue_report("torrent")
        f = {"do": "queue-remove", "instance": "kr", "item": "12", "queue": "7", "title": "CleanTree"}
        page = self.req("POST", "/act", self.html(ck), dict(f, back="/queue"))[1].decode()
        self.assertEqual([a[-1] for a in self.ran], ["--preview"])          # 1.1.3 (B-07): the confirm's dry run
        self.ran.clear()
        self.assertIn("class='dlg dlg-bad dlg-del'", page)
        self.assertIn("name=understood value=1 required", page)
        self.assertIn(S._e(S.QUEUE_REMOVE_FILES_UNDERSTOOD), page)
        with self.assertRaises(ValueError):
            self.svc.act(f)
        self.assertEqual(self.ran, [])
        self.svc.act(dict(f, understood="1"))
        self.assertIn("--understood", self.ran[-1])
        # a Usenet download (as the last report saw it) has no tick box; arrtool still reads the live record
        self.queue_report("usenet")
        page = self.req("POST", "/act", self.html(ck), dict(f, back="/queue"))[1].decode()
        self.assertNotIn("name=understood", page)
        self.svc.act_at.clear()
        self.svc.act(f)
        self.assertNotIn("--understood", self.ran[-1])

    def confirm(self, plan, **kw):
        self.start()
        ck = self.set_password()
        self.queue_report("torrent")
        self.fake_runner({"ok": True, "preview": dict({"protocol": "torrent", "release": "CleanTree.2020", "client": "qb",
                                                       "keep": None, "from_client": True, "blocklist": False,
                                                       "not_blocklisted": None}, **plan)})
        f = dict({"do": "queue-remove", "instance": "kr", "item": "12", "queue": "7", "title": "CleanTree"}, **kw)
        # a form can't say keep (a row's button never does); with blocklist=1 it is refused at once (1.2.11)
        said = {} if f.get("blocklist") else {"keep": "1"}
        return f, self.req("POST", "/act", self.html(ck), dict(f, back="/queue", **said))[1].decode(), ck

    def test_a_torrent_that_stays_gets_an_amber_confirm_with_the_reason(self):
        """1.1.3 (B-07)"""
        why = "its files aren't readable here, so a hardlinked cross-seed can't be ruled out"
        f, page, ck = self.confirm({"keep": why, "from_client": False})
        self.assertIn("class='dlg dlg-warn'", page)
        self.assertNotIn("name=understood", page)
        self.assertIn(S._e(why), page)
        self.assertIn("name='keep' value='1'", page)
        self.assertNotIn("delete its", page)
        self.assertIn("remove it in qb itself", page)
        self.fake_runner({"ok": True, "message": "kr: removed"})
        self.assertEqual(self.req("POST", "/act", self.html(ck), dict(f, back="/queue", keep="1", confirmed="1"))[0], 303)
        self.assertIn("--keep-torrent", self.ran[-1])
        self.assertNotIn("--understood", self.ran[-1])
        self.assertIn("the torrent stays", self.req("GET", "/queue", ck)[1].decode())

    def test_a_check_that_is_not_done_says_to_ask_again(self):
        """1.2.7: after this button no next check follows, so the confirm never says that one does"""
        for i, end in enumerate((f"(3 file lists {T.KEEP_LATE}", f"(the file list of Theirs {T.KEEP_UNREAD}")):
            if i:
                self.tearDown()
                self.setUp()
            _, page, _ = self.confirm({"keep": "cross-seed check incomplete " + end, "from_client": False})
            self.assertIn("<p>Cancel and press Remove… again in a minute", page)
            self.assertNotIn("the next check", page.lower())
            self.assertNotIn("have to do anything", page.replace("&#x27;", "'"))

    def test_one_client_at_two_addresses_says_what_to_do(self):
        """1.2.1"""
        two = "radarr reaches qBittorrent at qb2:8080, Optimizearr at qb:8080, so a cross-seed can't be ruled out"
        _, page, _ = self.confirm({"keep": two, "from_client": False})
        self.assertIn("If that is one qBittorrent, use the same address", page)

    def test_kept_and_blocklist(self):
        _, page, _ = self.confirm({"keep": "cross-seeded: B", "from_client": False, "blocklist": True}, blocklist="1")
        self.assertIn("class='dlg dlg-warn'", page)
        self.assertIn("The release is blocklisted", page)
        self.assertNotIn("use the same address", page)
        self.assertIn("name='blocklist' value='kept'", page)

    def press(self, page, ck):
        """the confirm page's own form, sent as it is -> (the command, the page that follows)"""
        form = dict(re.findall(r"<input type=hidden name='([^']+)' value='([^']*)'>", page.split("class=dlg-acts")[0]))
        form.update(confirmed="1", understood="1" if "name=understood" in page else "")
        self.fake_runner({"ok": True, "message": "kr: removed"})
        self.svc.act_at.clear()
        n = len(self.ran)
        out = self.req("POST", "/act", self.html(ck), {k: html.unescape(v) for k, v in form.items() if v})[1].decode()
        return [x for x in self.ran[n:] if "--preview" not in x], out

    def test_the_press_blocklists_only_what_its_page_said(self):
        """1.2.11 (press-3): "It can't be blocklisted here" stood on the page, and its form asked for it all the same"""
        no = {"keep": "cross-seeded: B", "from_client": False, "not_blocklisted": "not blocklisted (the setting is unknown)"}
        for plan, want in ((no, (True, False)), (dict(no, blocklist=True, not_blocklisted=None), (True, True)),
                           ({"blocklist": True}, (False, True))):
            with self.subTest(plan):
                _, page, ck = self.confirm(plan, blocklist="1")
                self.assertEqual("name='blocklist'" in page, want[1])
                (cmd,), _ = self.press(page, ck)
                self.assertEqual(("--keep-torrent" in cmd, "--blocklist" in cmd), want)
            self.tearDown()
            self.setUp()

    def test_a_form_that_does_not_say_which_is_refused(self):
        f, _, ck = self.confirm({"keep": "cross-seeded: B", "from_client": False, "blocklist": True}, blocklist="1")
        self.fake_runner({"ok": True, "message": "kr: removed"})
        self.svc.act_at.clear()
        n = len(self.ran)
        out = self.req("POST", "/act", self.html(ck), dict(f, back="/queue", keep="1", confirmed="1"))[1].decode()
        self.assertEqual(self.ran[n:], [])
        with self.assertRaisesRegex(ValueError, "open Remove and blocklist… again. Nothing was removed"):
            self.svc.act_args(dict(f, keep="1"))
        # "kept" says nothing about one that doesn't stay
        self.assertNotIn("--blocklist", self.svc.act_args(dict(f, blocklist="kept"))[0])


    def test_kept_and_not_blocklistable_says_why(self):
        _, page, _ = self.confirm({"keep": "cross-seeded: B", "from_client": False, "not_blocklisted":
                                   "not blocklisted (Radarr/Sonarr's Remove Failed would delete it from the client)"},
                                  blocklist="1")
        self.assertIn(S._e("It can't be blocklisted here: Radarr/Sonarr's Remove Failed would delete it from the client."
                           ).replace("It can&#x27;t", "It can't"), page)
        self.assertNotIn("The release is blocklisted", page)

    def test_files_that_go_stay_red_and_a_form_cannot_say_keep(self):
        _, page, _ = self.confirm({})
        self.assertIn("class='dlg dlg-bad dlg-del'", page)
        self.assertIn("name=understood value=1 required", page)
        self.assertNotIn("name='keep'", page)                               # only the dry run sets it

    def test_no_dry_run_says_it_could_not_be_checked(self):
        self.start()
        ck = self.set_password()
        self.queue_report("torrent")
        self.fake_runner({"ok": False}, rc=2)
        f = {"do": "queue-remove", "instance": "kr", "item": "12", "queue": "7", "title": "CleanTree"}
        page = self.req("POST", "/act", self.html(ck), dict(f, back="/queue"))[1].decode()
        self.assertIn("class='dlg dlg-bad dlg-del'", page)
        self.assertIn("couldn't be checked just now", page.replace("&#x27;", "'"))
        self.assertIn("name=understood value=1 required", page)


class LeavingSoonDeleteOn(unittest.TestCase):
    def test_the_tick_words(self):
        self.assertIn("gone for good", S.LS_DELETE_UNDERSTOOD)


if __name__ == "__main__":
    unittest.main()
