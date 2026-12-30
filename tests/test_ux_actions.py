"""The page's actions and their feedback: the flash banner after every POST, the Working… page for slow buttons,
confirm wording and tones, Apply's confirm and the plan's freshness, the one Stop control, the Queue page's bulk
removal (its write gate in arrtool and in the service), the private-trackers question, Variable fields, Settings'
Save while Changes holds staged edits, and Review one by one. Offline. Run: python3 -m unittest discover -s tests -v"""
import json, os, re, subprocess, sys, threading, time, unittest
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.dirname(HERE))
import _testenv  # noqa: E402,F401  each test starts clean (tests/_testenv.py)
import arrtool as T  # noqa: E402
import service as S  # noqa: E402
import test_container as C  # noqa: E402
import test_decisions as D  # noqa: E402
import test_features as F  # noqa: E402

PW = "correct horse battery"


# ---------------------------------------------------------------- the flash banner
class Flash(unittest.TestCase):
    def tearDown(self):
        S.PAGE_FLASH.v = None

    def test_banner_is_a_status_with_the_anchor(self):
        h = S.flash_html("Saved.", "")
        self.assertIn("id=msg role=status", h)
        h = S.flash_html("", "Refused.")
        self.assertIn("id=msg role=alert", h)

    def test_page_adds_the_flash_once(self):
        S.PAGE_FLASH.v = ("Done: it worked", "")
        html = S.page("Queue", "<p>body</p>")
        self.assertEqual(html.count("id=msg"), 1)
        self.assertIn("Done: it worked", html)
        html = S.page("Queue", S.flash_html("own note", ""))           # the page showed its own: not twice
        self.assertEqual(html.count("id=msg"), 1)
        self.assertNotIn("Done: it worked", html)

    def test_flash_value_is_escaped(self):
        S.PAGE_FLASH.v = ("<script>x</script>", "")
        self.assertNotIn("<script>x", S.page("Queue", "<p>b</p>"))

    def test_flash_ids_and_redirects(self):
        self.assertTrue(S.FLASH_ID_RX.match("0123456789ab"))
        for bad in ("0123456789AB", "0123456789ab\n", "../x", "0123456789abc"):
            self.assertFalse(S.FLASH_ID_RX.match(bad), bad)
        self.assertEqual(S.flash_to("/queue#old", "msg", "0123456789ab"), "/queue?msg=0123456789ab#msg")
        self.assertEqual(S.run_now_words("audit", "audit queued"),
                         "Library audit queued. It runs within a minute; this page updates when it is done. "
                         "Watch it on Tasks (System → Tasks).")
        self.assertEqual(S.run_now_words("audit", "audit is already queued"),
                         "Library audit is already queued or running. This page updates when it is done.")


# ---------------------------------------------------------------- confirm wording and tones
class Confirms(unittest.TestCase):
    def test_tones_and_buttons(self):
        html = S.render_confirm("t", "<h2>h</h2>", "/act", {"do": "x"}, "Go", "/", tone="warn")
        self.assertIn("dlg-warn", html)
        self.assertIn("class='amber'", html)
        html = S.render_confirm("t", "<h2>h</h2>", "/act", {"do": "x"}, "Delete", "/", danger=True)
        self.assertIn("class='danger'", html)

    def test_queue_remove_kinds(self):
        self.assertEqual(S.queue_remove_kind({}, {"protocol": "usenet"}), "usenet")
        self.assertEqual(S.queue_remove_kind({"blocklist": "1"}, {"protocol": "torrent"}), "blocklist")
        self.assertEqual(S.queue_remove_kind({}, {"protocol": "torrent"}), "torrent")
        self.assertEqual(S.queue_remove_kind({}, None), "unknown")
        self.assertNotEqual(S.QUEUE_REMOVE_LABEL["torrent"], S.QUEUE_REMOVE_LABEL["blocklist"])

    def test_recycle_bin_decides_the_tick_box(self):
        self.assertEqual(S.delete_file_bin({"recycle": "/bin"}), "/bin")
        self.assertEqual(S.delete_file_bin({"recycle": ""}), "")
        self.assertIsNone(S.delete_file_bin({}))
        self.assertIsNone(S.delete_file_bin(None))

    def test_turn_delete_on_is_amber_and_says_the_undo(self):
        on = S.ls_delete_confirm_text("on")
        self.assertIn("Undo:", on)
        self.assertIn("Nothing is deleted by turning this on", on)
        self.assertIn("Turn deleting off", S.ls_delete_confirm_text("off"))

    def test_apply_confirm_counts_left_alone_and_undo(self):
        pd = {"libraries": [{"instance": "radarr", "changes": 3}, {"instance": "sonarr", "changes": 0}]}
        cfg = {"instances": {"radarr": {"mode": "managed"}, "sonarr": {"mode": "managed"},
                             "radarr4k": {"mode": "protect"}}}
        html = S.apply_confirm_text({"plan": ""}, pd, cfg)
        self.assertIn("Apply 3 changes to radarr?", html)
        self.assertIn("<b>Read only, never changed:</b></p>" + S.sc_chips(["radarr4k"]), html)
        self.assertIn("Undo:", html)
        self.assertEqual(S.apply_confirm_label(pd), "Apply 3 changes")

    def test_plan_freshness(self):
        self.assertEqual(S.plan_freshness({}, {})[0], "none")
        self.assertEqual(S.plan_freshness({}, {"at": "x", "rc": 2})[0], "failed")
        st = S.plan_freshness({"edits": ["a", "b"]}, {"at": "x", "rc": 0, "stale": True, "edits": ["a"]})
        self.assertEqual(st[0], "stale")
        self.assertIn("1 change staged after this plan", st[2])
        self.assertEqual(S.plan_freshness({"edits": ["a"]}, {"at": "x", "rc": 0, "edits": ["a"]})[0], "current")


# ---------------------------------------------------------------- the bulk removal gate in arrtool
class BulkGate(F.QueueClean):
    def setUp(self):
        super().setUp()
        self.radarr.queue = [F.blocked(1, "Caution: Found executable file with extension: '.exe'"),
                             F.blocked(2, "Caution: Found executable file with extension: '.exe'", protocol="usenet"),
                             F.qrec(4, "Movie.2020.1080p.BluRay.x264-GRP")]

    def preview(self):
        rc, out = self.run_cmd(T.cmd_queue_clean, apply=False, preview=True, only_ids=None, max=None,
                               understood=False)
        self.assertEqual(rc, 0, out)
        return json.loads(out.strip().splitlines()[-1])

    def bulk(self, ids, **kw):
        a = dict(apply=True, preview=False, only_ids=",".join(ids), max=len(ids), understood=True)
        a.update(kw)
        rc, out = self.run_cmd(T.cmd_queue_clean, **a)
        return rc, json.loads(out.strip().splitlines()[-1]), out

    def ids(self, *names):
        """the ids the confirm page sends for these downloads: library|download|category and what the removal does"""
        by = {x["id"].rsplit("|", 2)[0]: x["id"] for x in self.preview()["preview"]}
        return [by[f"radarr|{n}|malware"] for n in names]

    def dels(self):
        return [p for m, p in self.radarr.writes if m == "DELETE"]

    def test_preview_reads_only_and_saves_nothing(self):
        p = self.preview()
        self.assertEqual(sorted(x["id"].rsplit("|", 2)[0] for x in p["preview"]), ["radarr|D1|malware", "radarr|D2|malware"])
        self.assertTrue(all(T.QUEUE_BULK_ID_RX.match(x["id"]) for x in p["preview"]))
        self.assertEqual(self.dels(), [])
        self.assertEqual(self.radarr.writes, [])
        for f in ("queue-clean.json", "queue-strikes.json"):
            self.assertFalse(os.path.exists(os.path.join(self.model.state_dir, f)), f)
        jdir = os.path.join(self.model.state_dir, "journals")
        self.assertFalse(os.path.isdir(jdir) and any(f.startswith("queue-clean-") for f in os.listdir(jdir)))
        usenet = next(x for x in p["preview"] if x["protocol"] == "usenet")
        self.assertFalse(usenet["blocklist"])                       # never blocklist Usenet
        self.assertFalse(usenet["from_client"])

    def test_removes_only_the_confirmed_ids_and_journals_each(self):
        rc, res, out = self.bulk(self.ids("D1"))
        self.assertEqual(rc, 0, out)
        self.assertEqual(res["removed"], ["radarr|D1|malware"])
        self.assertEqual(len(self.dels()), 1)
        self.assertTrue(self.dels()[0].startswith("/queue/1?"))
        jdir = os.path.join(self.model.state_dir, "journals")
        j = [f for f in os.listdir(jdir) if f.startswith("queue-clean-")]
        with open(os.path.join(jdir, j[0])) as fh:
            phases = [json.loads(x).get("phase") for x in fh if x.strip()]
        self.assertEqual(phases, ["attempt", "ok"])

    def test_usenet_is_never_blocklisted(self):
        self.bulk(self.ids("D2"))
        self.assertEqual(len(self.dels()), 1)
        self.assertIn("removeFromClient=false&blocklist=false", self.dels()[0])

    def test_an_id_not_on_the_confirm_or_changed_is_skipped(self):
        rc, res, out = self.bulk(["radarr|D99|malware|queue|none", "radarr|D1|stalled|queue|none"])
        self.assertEqual(self.dels(), [])
        why = {x["id"]: x["why"] for x in res["skipped"]}
        self.assertEqual(why["radarr|D99|malware"], "no longer in the queue")
        self.assertIn("flagged as malware now, not stalled", why["radarr|D1|stalled"])

    def test_kept_in_client_stays_seeding(self):
        self.model.c["queue_clean"]["keep_in_client_indexers"] = ["PublicIdx"]
        p = self.preview()
        row = next(x for x in p["preview"] if x["id"].startswith("radarr|D1|malware|"))
        self.assertTrue(row["kept"])
        self.assertFalse(row["from_client"])
        self.bulk(self.ids("D1"))
        self.assertTrue(self.dels()[0].startswith("/queue/1?removeFromClient=false&"))

    def test_cross_seed_or_unknown_client_keeps_the_torrent(self):
        # no download client read: a torrent's sharing is unknown, so it stays in the client (fails safe)
        self.bulk(self.ids("D1"))
        self.assertIn("removeFromClient=false", self.dels()[0])

    def test_the_shape_is_refused_before_anything_is_read(self):
        for kw in ({"understood": False}, {"max": 2}, {"apply": False}):
            with self.assertRaises(T.Abort, msg=kw):
                self.bulk(["radarr|D1|malware|queue|none"], **kw)
        with self.assertRaises(T.Abort):
            self.bulk([f"radarr|D{i}|malware|queue|none" for i in range(26)])     # over the cap
        with self.assertRaises(T.Abort):
            self.bulk(["radarr|D1|malware|queue|none", "radarr|D1|malware|files|none"])       # twice
        with self.assertRaises(T.Abort):
            self.bulk(["radarr|D1|malware|queue|none;rm"])              # not an id
        with self.assertRaises(T.Abort):
            self.bulk(["radarr|D1|malware"])                            # it doesn't say what the page promised
        with self.assertRaises(T.Abort):
            self.run_cmd(T.cmd_queue_clean, apply=True, preview=True, only_ids=None, max=None, understood=False)
        with self.assertRaises(T.Abort):
            self.run_cmd(T.cmd_queue_clean, apply=True, preview=False, only_ids=None, max=1, understood=True)
        self.assertEqual(self.radarr.writes, [])

    def test_a_removal_that_would_do_something_else_than_the_page_said_is_skipped(self):
        """1.2.8 (confirms-2): the page showed the torrent staying in the client. By the press it would go with its files"""
        ids = self.ids("D1")
        self.assertEqual(ids[0].split("|")[3], "queue")
        now = "/queue/1?removeFromClient=true&blocklist=%s&skipRedownload=%s&changeCategory=false"
        for path, said, why in (
                (now % ("true", "false"), ids[0], "its files would go now, the page said they stay"),
                ("/queue/1?removeFromClient=false&blocklist=false&skipRedownload=true&changeCategory=false",
                 "radarr|D1|malware|files|none", "it would stay in the client now, the page said it goes"),
                ("/queue/1?removeFromClient=false&blocklist=false&skipRedownload=true&changeCategory=true",
                 "radarr|D1|malware|queue|none", "it would go to its post-import category now, and didn't when the page was made"),
                ("/queue/1?removeFromClient=false&blocklist=false&skipRedownload=true&changeCategory=false",
                 "radarr|D1|malware|move|none", "it wouldn't go to its post-import category now, and did when the page was made"),
                (now % ("true", "false"), "radarr|D1|malware|files|none", "its blocklisting or new search isn't what the page said"),
                (now % ("true", "false"), "radarr|D1|malware|files|block", "its blocklisting or new search isn't what the page said")):
            with self.subTest(said), mock.patch.object(T, "queue_delete_path", lambda r, cfg, rf=None, p=path: p):
                rc, res, out = self.bulk([said])
                self.assertEqual((self.dels(), res["removed"]), ([], []), out)
                self.assertEqual([(x["id"], x["why"]) for x in res["skipped"]], [("radarr|D1|malware", f"held: {why}")])
                self.assertTrue(res["skipped"][0]["title"])
        rc, res, out = self.bulk(ids)
        self.assertEqual(len(self.dels()), 1, out)


# ---------------------------------------------------------------- the bulk removal in the service
def preview_out(n=2, more=0):
    rows = [{"id": f"radarr|D{i}|malware|" + ("queue|none" if i == 2 else "files|search"), "instance": "radarr", "title": f"Movie {i}", "release": f"R{i}",
             "category": "malware", "detail": "exe", "protocol": "usenet" if i == 2 else "torrent",
             "indexer": "X", "from_client": i != 2, "blocklist": i != 2, "search": True, "kept": None,
             "not_blocklisted": None} for i in range(1, n + 1 + more)]
    return {"ok": True, "preview": rows, "safety_stop": [], "not_upgrade_hold": None, "max": 25}


class BulkService(D.HttpBase):
    def start(self, token=None, **service):
        super().start(token, **service)
        self.addCleanup(lambda: setattr(S, "PAGE_AUTH_FN", lambda: None))
        p = mock.patch.object(S.Handler, "_slow_wrong", staticmethod(lambda *a: None))
        p.start()
        self.addCleanup(p.stop)
        self.svc.cfg["queue_clean"] = {"min_hours": 0}
        self.ran = []
        self.out = preview_out()

        def run(args, timeout):
            self.ran.append(args)
            out = self.out if "--preview" in args else {
                "ok": True, "removed": ["radarr|D1|malware"], "skipped": [{"id": "radarr|D2|malware",
                                                                           "why": "no longer in the queue"}],
                "errors": [], "safety_stop": []}
            return subprocess.CompletedProcess(args, 0, "log line\n" + json.dumps(out) + "\n", "")
        self.svc.act_runner = run

    def html(self, extra=None):
        return dict(self.origin, Accept="text/html", **(extra or {}))

    def login(self):
        code, _, h = self.req("POST", "/settings/password", self.html(),
                              {"code": self.svc.setup_code(), "new": PW, "again": PW})
        self.assertEqual(code, 303)
        return {"Cookie": h["Set-Cookie"].split(";")[0]}

    def test_off_without_a_password_or_rules(self):
        self.start()
        self.assertIn("page password", self.svc.queue_bulk_off())
        code, _, h = self.req("POST", S.QUEUE_BULK_POST, self.html(), {})
        self.assertEqual(code, 303)
        self.assertIn("error=", h["Location"])
        self.assertEqual(self.ran, [])
        self.login()
        self.svc.cfg.pop("queue_clean")
        # in words since 1.0.4 (1.F65): one saved rule turns it on
        self.assertIn("Queue cleaning rules turns it on", self.svc.queue_bulk_off())

    def test_confirm_lists_each_download_then_sends_the_exact_ids(self):
        self.start()
        ck = self.login()
        self.assertIsNone(self.svc.queue_bulk_off())
        code, body, _ = self.req("POST", S.QUEUE_BULK_POST, self.html(ck), {})
        body = body.decode()
        self.assertEqual(code, 200, body)
        self.assertEqual(self.ran[0][-2:], ["queue-clean", "--preview"])
        self.assertIn("dlg-bad", body)
        self.assertIn("Remove these 2 downloads?", body)
        self.assertIn(S._e(S.QUEUE_BULK_UNDERSTOOD), body)
        self.assertIn("Undo:", body)
        self.assertIn("Usenet: only off the queue", body)            # the Usenet row has its own group
        self.assertIn(">not blocklisted; a new search starts</div>", body)    # only what arrtool said
        ids = re.findall(r"name=id value='([^']+)'", body)
        self.assertEqual(ids, ["radarr|D1|malware|files|search", "radarr|D2|malware|queue|none"])
        form = [("confirmed", "1"), ("n", "2"), ("understood", "1")] + [("id", i) for i in ids]
        code, _, h = self.req("POST", S.QUEUE_BULK_POST, self.html(ck), form)
        self.assertEqual(code, 303)
        self.assertTrue(h["Location"].startswith("/queue?msg="), h["Location"])
        args = self.ran[1]
        self.assertEqual(args[-5:], ["queue-clean", "--apply", "--only-ids=radarr|D1|malware|files|search,"
                                     "radarr|D2|malware|queue|none", "--max=2", "--understood"])
        msg = list(self.svc.flash.values())[-1]
        self.assertIn("Removed 1 download of the 2 you confirmed", msg)
        self.assertIn("Skipped 1", msg)

    def test_from_the_page_to_the_removal(self):
        """1.2.8 (confirms-9): the confirm's own fields, posted to the real queue-clean"""
        self.start()
        ck = self.login()
        g = BulkGate("test_usenet_is_never_blocklisted")
        g.setUp()
        self.addCleanup(g.doCleanups)
        self.addCleanup(g.tearDown)

        def run(args, timeout):
            o = T.cli_parser().parse_args(args[args.index("queue-clean"):])
            rc, out = g.run_cmd(T.cmd_queue_clean, **vars(o))
            return subprocess.CompletedProcess(args, rc, out, "")
        self.svc.act_runner = run
        body = self.req("POST", S.QUEUE_BULK_POST, self.html(ck), {})[1].decode()
        form = [("id", i) for i in re.findall(r"name=id value='([^']+)'", body)]
        self.assertEqual(len(form), 2, body)
        real = T.queue_delete_path
        with mock.patch.object(T, "queue_delete_path", lambda r, cfg, rf=None: real(r, cfg, rf).replace(
                "removeFromClient=false", "removeFromClient=true") if r["downloadId"] == "D1" else real(r, cfg, rf)):
            code, _, h = self.req("POST", S.QUEUE_BULK_POST, self.html(ck), form + [("n", "2"), ("confirmed", "1"),
                                                                                    ("understood", "1")])
        self.assertIn("msg=", h["Location"])
        self.assertEqual([p.split("?")[0] for p in g.dels()], ["/queue/2"])
        self.assertIn("held: its files would go now, the page said they stay", list(self.svc.flash.values())[-1])

    def test_the_confirm_says_when_no_new_search_starts(self):
        """1.1.9 (backlog 86): a slow one that is blocklisted, but was searched for often enough"""
        self.start()
        self.out["preview"][0].update(category="slow", search=False, no_search="3 slow downloads removed without an import in 30 d")
        body = self.req("POST", S.QUEUE_BULK_POST, self.html(self.login()), {})[1].decode()
        self.assertIn("release blocklisted; no new search: 3 slow downloads removed without an import in 30 d", body)

    def test_confirmed_needs_the_tick_box_and_the_listed_count(self):
        self.start()
        ck = self.login()
        base = [("confirmed", "1"), ("id", "radarr|D1|malware|files|search")]
        for extra in ([("n", "1")], [("n", "2"), ("understood", "1")]):
            code, _, h = self.req("POST", S.QUEUE_BULK_POST, self.html(ck), base + extra)
            self.assertEqual(code, 303)
            self.assertIn("error=", h["Location"])
        too_many = [("confirmed", "1"), ("understood", "1"), ("n", "26")] + \
            [("id", f"radarr|D{i}|malware|files|search") for i in range(26)]
        self.assertIn("error=", self.req("POST", S.QUEUE_BULK_POST, self.html(ck), too_many)[2]["Location"])
        bad = [("confirmed", "1"), ("understood", "1"), ("n", "1"), ("id", "radarr|D1|malware|files|search\nx")]
        old = [("confirmed", "1"), ("understood", "1"), ("n", "1"), ("id", "radarr|D1|malware")]    # it says no outcome
        self.assertIn("error=", self.req("POST", S.QUEUE_BULK_POST, self.html(ck), old)[2]["Location"])
        self.assertIn("error=", self.req("POST", S.QUEUE_BULK_POST, self.html(ck), bad)[2]["Location"])
        self.assertEqual(self.ran, [])

    def test_cap_on_the_confirm(self):
        self.start()
        ck = self.login()
        self.out = preview_out(25, more=5)
        body = self.req("POST", S.QUEUE_BULK_POST, self.html(ck), {})[1].decode()
        self.assertEqual(len(re.findall(r"name=id value=", body)), 25)
        self.assertIn("5 more are flagged", body)

    def test_cross_origin_and_never_a_job(self):
        self.start()
        ck = self.login()
        self.assertEqual(self.req("POST", S.QUEUE_BULK_POST, dict(ck, Accept="text/html"), {})[0], 403)
        self.assertNotIn("queue-bulk", S.RUN_NOW)
        self.assertEqual(self.ran, [])

    def test_a_token_alone_is_refused(self):
        self.start(D.TOKEN)
        code = self.req("POST", S.QUEUE_BULK_POST, {"Authorization": f"Bearer {D.TOKEN}"},
                        {"confirmed": "1", "id": "radarr|H|malware"})[0]
        self.assertEqual((code, self.ran), (403, []))


class BulkQueuePage(unittest.TestCase):
    def rep(self):
        return {"at": "2026-12-09T10:00:00", "rows": [{"instance": "radarr", "downloadId": "D1", "category": "malware",
                                                       "act": True, "title": "M", "release": "R", "detail": "exe"}],
                "settings": {}}

    def test_button_only_when_the_gate_is_on(self):
        html = S.render_queue(self.rep(), "report only: x", "cmd", bulk_off=None)
        self.assertIn(f"action='{S.QUEUE_BULK_POST}'", html)
        self.assertIn("Remove the 1 flagged download…", html)
        html = S.render_queue(self.rep(), "report only: x", "cmd", bulk_off="set a page password first")
        self.assertNotIn(S.QUEUE_BULK_POST, html)
        html = S.render_queue(self.rep(), None, "cmd", bulk_off=None)            # the service removes them itself
        self.assertNotIn(S.QUEUE_BULK_POST, html)


# ---------------------------------------------------------------- private trackers, Variable fields, Save, Review
class Trackers(C.ServiceBase):
    def test_setup_step_banner_and_answers(self):
        self.cfg["qbit"] = {"url": "http://qb:8080"}
        svc = self.service()
        row = next(x for x in svc.status()["checklist"] if x[0] == "private trackers")
        self.assertFalse(row[1])
        self.assertIn("ratio", svc.private_trackers_note())
        self.assertIn("id=trackers", S.render_queue(None, None, "cmd", trackers=svc.private_trackers_note()))
        self.assertIn(S.PRIVATE_TRACKERS_HREF, S.setup_action("private trackers", {}))
        svc.ignore_fix(S.PRIVATE_TRACKERS_ID, "forever")                     # "No private trackers"
        self.assertTrue(svc.private_trackers_answered())
        self.assertEqual(svc.private_trackers_note(), "")

    def test_listed_or_no_torrent_client_is_done(self):
        svc = self.service()
        self.assertTrue(svc.private_trackers_answered())                    # no torrent client
        self.cfg["qbit"] = {"url": "http://qb:8080"}
        self.cfg["queue_clean"] = {"keep_in_client_indexers": ["Tracker (Prowlarr)"]}
        self.assertTrue(self.service().private_trackers_answered())

    def test_field_saves_a_list_and_suggests_names(self):
        mutate, what = S.integration_mutation({"block": "queue_clean", "keep_in_client_indexers": "A (Prowlarr)\nB, C (Prowlarr)\nA (Prowlarr)"},
                                              {})
        c = {}
        mutate(c)
        self.assertEqual(c["queue_clean"]["keep_in_client_indexers"], ["A (Prowlarr)", "B, C (Prowlarr)"])
        html = S.render_integration_forms({"blocks": {}, "indexer_names": ["TrackerX (Prowlarr)"]}, rules=True)
        self.assertIn("<input type=checkbox name='keep_in_client_indexers~0' value='TrackerX (Prowlarr)'>", html)
        self.assertIn("name='keep_in_client_indexers'", html)


class VariableFields(unittest.TestCase):
    def test_placeholder_hint_and_refusal(self):
        html = S.render_integration_forms({"blocks": {}})
        # 1.0.6 R3: the names sit in each card's Advanced fold, made for the owner when blank
        self.assertIn("Blank: QBIT_PASSWORD, made for you when you paste one", html)
        self.assertIn("Blank: PLEX_TOKEN, made for you.", html)
        for bad in ("hunter2", "abc-def", "Qbit_PASS", "QBIT PASS", "PATH"):
            with self.assertRaises(ValueError) as e:
                S.integration_mutation({"block": "qbit", "url": "http://qb:8080", "pass_env": bad}, {})
            self.assertNotIn(bad, str(e.exception))                       # never echoed back
        m, _ = S.integration_mutation({"block": "qbit", "url": "http://qb:8080", "pass_env": "QBIT_PASSWORD"}, {})
        c = {}
        m(c)
        self.assertEqual(c["qbit"]["pass_env"], "QBIT_PASSWORD")


class SaveWhileStaged(unittest.TestCase):
    def test_save_buttons_are_off_with_the_reason(self):
        v = {"blocks": {}, "staged": True}
        html = S.render_config_tab("integrations", v, True)
        self.assertIn("Some saves here are off for now", html)
        self.assertIn("href='/changes'", html)
        self.assertNotIn("Discard staged changes…", html)
        saves = re.findall(r"<form[^>]*action='/settings/config'.*?</form>", html, re.S)
        self.assertTrue(saves)
        for f in saves:
            self.assertNotRegex(f, r"<button(?![^>]*disabled)")
        html = S.render_config_tab("integrations", {"blocks": {}}, True)
        self.assertNotIn(" disabled", html)


class ReviewOneByOne(unittest.TestCase):
    def test_one_primary_and_one_way_forward(self):
        items = [{"id": f"dubbed:{i}", "area": "dubbed", "what": f"T{i}", "fix": "x"} for i in range(2)]
        with mock.patch.object(S, "fix_review_rows", lambda its, area: its):
            html = S.render_fix_review(items, "dubbed", 0)
        nav = html.split("revnav'>", 1)[1].split("</div>", 1)[0]
        self.assertNotIn(">Skip<", nav)
        self.assertIn("Next ›", nav)
        self.assertNotIn("btn pri", nav)


# ---------------------------------------------------------------- the Working… page
class Working(C.ServiceBase):
    def test_slow_button_waits_then_shows_the_result(self):
        svc = self.service()
        gate = threading.Event()

        def slow():
            gate.wait(5)
            return {"ok": True, "message": "done"}
        with mock.patch.object(S, "ACT_WAIT_FIRST", 0.05):
            tok, done = svc.act_start({"do": "queue-bulk"}, "/queue", slow)
        self.assertFalse(done)
        self.assertTrue(S.ACT_WAIT_RX.match(tok))
        self.assertFalse(svc.act_peek(tok)["done"])
        gate.set()
        for _ in range(100):
            if svc.act_peek(tok)["done"]:
                break
            time.sleep(0.02)
        self.assertEqual(svc.act_take(tok)["res"]["message"], "done")
        self.assertIsNone(svc.act_peek(tok))

    def test_wait_labels(self):
        self.assertEqual(S.ACT_WAIT_WORDS["releases"][1], "1–2 min")
        for k in ("queue-bulk", "queue-bulk-preview"):
            self.assertIn(k, S.ACT_WAIT_WORDS)


class NoRecycleBinIsSaidPlainly(unittest.TestCase):
    """1.3.0 (U6-3): "The file is gone for good. this app has no Recycle Bin" """

    def test_the_library_is_named(self):
        f = {"do": "delete-file", "instance": "kr", "item": "12", "file": "7", "title": "Parasite"}
        for h in (S.act_confirm_text(f, {"recycle": ""}), S.replace_corrupt_confirm_text(f, {"recycle": ""})):
            h = S.confirm_flat(h)
            self.assertIn("The file will be gone for good:</b> kr has no Recycle Bin set", h)
            self.assertNotIn("this app has no", h)


if __name__ == "__main__":
    unittest.main()
