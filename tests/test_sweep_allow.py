"""1.1.1: Allow an upgrade… (act --do=sweep-allow) and Hold again (sweep-hold): the owner's release
of one target the upgrade search's guards hold. The allow lifts only the guards it names (hand-picked, score drift,
compact collection), never the until score or a block-scored file, ends by itself once the files change, goes
to the running search's inbox while one runs, is journaled, and its page confirm is amber, names the files and escapes them.
Offline; made-up titles only. Run: python3 -m unittest tests.test_sweep_allow -v"""
import contextlib, json, os, re, subprocess, sys, time, unittest
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.dirname(HERE))
import _testenv  # noqa: E402,F401  each test starts clean (tests/_testenv.py)
import arrtool as T  # noqa: E402
import service as S  # noqa: E402
import test_decisions as D  # noqa: E402
import test_sweep_guards as G  # noqa: E402
from test_sweep_extras import FakeModel, tmpdir  # noqa: E402


def plan(r, meta):
    return T.plan_skip(r, meta, {}, None, set(), {}, time.time())


class Lifting(G._Radarr):
    """Barbershop (3): an x265 file of one compact group, picked by hand: held by hand-picked, then compact"""

    def held_row(self):
        self.movie_x265(3, 600, [self.compact], group="Edge2020")
        self.radarr.history = [G.grab(1, 3, "ABC", 600, "InteractiveSearch"), G.imported(2, 3, "ABC")]
        r = self.row(3)
        self.assertEqual([h[0] for h in r["holds"]], ["handpicked", "compact"])
        self.assertRegex(r["files_fp"], r"^[0-9a-f]{16}\Z")
        self.assertEqual(r["files_n"], 1)
        return r

    def meta(self, r, guards, fp=None):
        return {T.target_key(r): {"allow": {"guards": list(guards), "fp": fp or r["files_fp"], "at": 1}}}

    def test_allow_lifts_only_the_guards_it_names(self):
        r = self.held_row()
        why = plan(dict(r), self.meta(r, ["handpicked"]))
        self.assertTrue(why.startswith("held: "), why)
        self.assertIn("compact group", why)                     # the next guard still holds it
        r2 = dict(r)
        self.assertEqual(plan(r2, self.meta(r, ["handpicked", "compact"])), "")
        self.assertEqual(r2["allowed"], ["handpicked", "compact"])
        self.assertNotIn("guard", r2)
        self.assertTrue(plan(dict(r), {}).startswith("held: "))   # no allow: held as before

    def test_until_score_is_never_lifted(self):
        self.radarr.profiles[0]["cutoffFormatScore"] = 500
        self.movie_x265(3, 600, [self.compact], group="Edge2020")
        r = self.row(3)
        self.assertEqual(r["holds"][0][0], "until")
        for gs in (["compact"], ["until"], ["handpicked", "drift", "compact"]):
            m = self.meta(r, gs)
            self.assertTrue(plan(dict(r), m).startswith("held: "), gs)
        # an allow naming a guard it may not lift is never one: not read, and dropped
        m = self.meta(r, ["until"])
        self.assertIsNone(T.sweep_allow_of(m[T.target_key(r)]))
        plan(dict(r), m)
        self.assertNotIn("allow", m[T.target_key(r)])
        self.assertNotIn("until", T.SWEEP_ALLOW_GUARDS)
        self.assertNotIn("blocked", T.SWEEP_ALLOW_GUARDS)
        self.assertFalse(T.SWEEP_ALLOW_KEY_RX.match("0123456789abcdef-until"))
        self.assertFalse(T.SWEEP_ALLOW_KEY_RX.match("0123456789abcdef-blocked"))

    def test_a_block_scored_file_is_never_lifted(self):
        for fi in self.radarr.profiles[0]["formatItems"]:
            if fi["name"] == "x265 fallback":
                fi["score"] = -10000
        self.movie_x265(3, 600, ["x265 fallback", self.compact], group="Edge2020")
        r = self.row(3)
        self.assertEqual(r["holds"][0][0], "blocked")
        self.assertIn("blocked", plan(dict(r), self.meta(r, ["handpicked", "drift", "compact"])))

    def test_the_allow_ends_when_the_files_change(self):
        r = self.held_row()
        meta = self.meta(r, ["handpicked", "compact"])
        self.assertEqual(plan(dict(r), meta), "")
        # a new copy comes in (another dateAdded): the compact guard holds it again, and the allow is dropped
        self.movie_x265(3, 600, [self.compact], group="Edge2020", added="2026-12-10T10:00:00Z")
        r2 = self.row(3)
        self.assertNotEqual(r2["files_fp"], r["files_fp"])
        self.assertTrue(plan(r2, meta).startswith("held: "))
        self.assertTrue(r2.get("allow_dropped"))
        self.assertNotIn("allow", meta[T.target_key(r)])

    def test_preview_rows_carry_the_holds_and_the_files(self):
        r = self.held_row()
        r["skip"] = plan(r, {})
        out = T._preview_row(r)
        self.assertEqual([h[0] for h in out["holds"]], ["handpicked", "compact"])
        self.assertEqual(out["files_fp"], r["files_fp"])
        self.assertEqual(len(out["files_names"]), 1)
        self.assertNotIn("/", out["files_names"][0])            # a name, never a folder


class StateWrite(unittest.TestCase):
    KEY = "0123456789abcdef-handpicked.compact"

    def setUp(self):
        self.d = tmpdir(self)
        self.m = FakeModel(self.d)
        self.j = os.path.join(self.d, "journals", "actions-x.jsonl")

    def journal(self):
        with open(self.j) as fh:
            return [json.loads(x) for x in fh]

    def test_allow_then_hold_again(self):
        msg = T.sweep_allow(self.m, "sonarr", "sonarr", 42, 3, self.KEY, "Show S03", self.j)
        self.assertIn("may replace it now", msg)
        meta = T.load_meta(self.m)
        a = meta["sonarr:42:3"]["allow"]
        self.assertEqual((a["fp"], a["guards"]), ("0123456789abcdef", ["handpicked", "compact"]))
        self.assertIsNotNone(T.sweep_allow_of(meta["sonarr:42:3"]))
        T.sweep_allow(self.m, "sonarr", "sonarr", 42, 3, None, "Show S03", self.j)
        self.assertNotIn("allow", T.load_meta(self.m)["sonarr:42:3"])
        rows = self.journal()
        self.assertEqual([r["phase"] for r in rows], ["attempt", "ok"] * 2)
        self.assertTrue(all(r["method"] == "STATE" for r in rows))
        self.assertIn("lifts: hand-picked, a compact collection", rows[0]["what"])
        self.assertTrue(rows[2]["what"].startswith("Hold again: "))

    def test_the_gate(self):
        with self.assertRaises(T.Abort):
            T.sweep_allow(self.m, "sonarr", "sonarr", 42, 3, None, "S", self.j)            # nothing to hold again
        for bad in ("0123456789abcdef-until", "0123456789abcdef-blocked", "xyz-compact", "0123456789abcdef",
                    "0123456789abcdef-compact\n"):
            with self.assertRaises(T.Abort, msg=bad):
                T.sweep_allow(self.m, "radarr", "radarr", 5, None, bad, "M", self.j)
        with self.assertRaises(T.Abort):
            T.sweep_allow(self.m, "radarr", "radarr", 5, 1, self.KEY, "M", self.j)        # a movie has no season
        with self.assertRaises(T.Abort):
            T.sweep_allow(self.m, "sonarr", "sonarr", 5, None, self.KEY, "S", self.j)     # a season at a time
        with self.assertRaises(T.Abort):
            T.sweep_allow(self.m, "radarr", "radarr", 5, None, "0123456789abcdef-compact.compact", "M", self.j)
        self.assertFalse(os.path.exists(T.state_path(self.m, "sweep-meta.json")))

    def test_while_a_sweep_runs_it_goes_to_the_inbox(self):
        h = T.take_sweep_lock(T.state_path(self.m, "sweep.lock"), lambda held: "busy")
        try:
            T.sweep_allow(self.m, "radarr", "radarr", 5, None, self.KEY, "M", self.j)
            self.assertFalse(os.path.exists(T.state_path(self.m, "sweep-meta.json")))
            with self.assertRaises(T.Abort):                      # a bad key is refused as always
                T.sweep_allow(self.m, "radarr", "radarr", 5, None, "0123456789abcdef-until", "M", self.j)
            meta = T.load_meta(self.m)
            T.take_sweep_inbox(self.m, meta)
        finally:
            h.release()
        self.assertEqual(T.sweep_allow_of(meta["radarr:5:"])["guards"], ["handpicked", "compact"])
        self.assertEqual([r["phase"] for r in self.journal()], ["attempt", "ok"])

    def test_journal_says_error_when_the_state_cant_be_saved(self):
        with mock.patch.object(T, "save_meta", side_effect=OSError("disk full")):
            with self.assertRaises(T.Abort):
                T.sweep_allow(self.m, "radarr", "radarr", 5, None, self.KEY, "M", self.j)
        self.assertEqual([r["phase"] for r in self.journal()], ["attempt", "error"])

    def test_act_needs_the_tick_box_and_the_key_and_never_connects(self):
        cfg = {"instances": {"radarr": {"app": "radarr", "mode": "tiered"}}}

        class M(FakeModel):
            def inst(self, n):
                return cfg["instances"].get(n)
        m = M(self.d, cfg)
        base = dict(do="sweep-allow", instance="radarr", item=5, season=None, title="M", preview=False, bulk=None,
                    key=self.KEY, understood=False)
        out = []
        with mock.patch.object(T, "connect", side_effect=AssertionError("no arr call")), \
                mock.patch.object(T, "act_print", lambda **k: out.append(k)):
            with self.assertRaises(T.Abort):
                T.cmd_act_send(m, type("A", (), base)())                              # no tick box
            with self.assertRaises(T.Abort):
                T.cmd_act_send(m, type("A", (), dict(base, key=None, understood=True))())  # no key
            T.cmd_act_send(m, type("A", (), dict(base, understood=True))())
            T.cmd_act_send(m, type("A", (), dict(base, do="sweep-hold"))())
        self.assertTrue(all(x.get("ok") for x in out))
        self.assertIn("sweep-allow", T.CONFIRM_ACTIONS)
        self.assertIn("sweep-allow", T.PREVIEW_ACTIONS)
        self.assertNotIn("sweep-hold", T.CONFIRM_ACTIONS)
        self.assertEqual(T.BULK_ACT_MAX["sweep-allow"], 25)
        self.assertNotIn("sweep-allow", T.BULK_REPORT_ONLY_OK)


class ServiceGate(unittest.TestCase):
    def svc(self):
        s = S.Service.__new__(S.Service)
        s.cfg = {"instances": {"sonarr": {"app": "sonarr", "mode": "protect"},
                               "radarr": {"app": "radarr", "mode": "tiered"}}}
        return s

    def test_exact_shape(self):
        a, _ = self.svc().act_args({"do": "sweep-allow", "instance": "radarr", "item": "5", "title": "M",
                                    "key": "0123456789abcdef-compact"})
        self.assertEqual(a, ["act", "--do=sweep-allow", "--instance=radarr", "--item=5", "--title=M",
                             "--key=0123456789abcdef-compact"])
        a, _ = self.svc().act_args({"do": "sweep-hold", "instance": "sonarr", "item": "5", "season": "2"})
        self.assertEqual(a, ["act", "--do=sweep-hold", "--instance=sonarr", "--item=5", "--season=2"])
        for bad in ({"key": "0123456789abcdef-until"}, {"key": "x"}, {"season": "1"}):
            with self.assertRaises(ValueError, msg=bad):
                self.svc().act_args(dict({"do": "sweep-allow", "instance": "radarr", "item": "5"}, **bad))
        with self.assertRaises(ValueError):                         # a series: one season at a time
            self.svc().act_args({"do": "sweep-allow", "instance": "sonarr", "item": "5"})
        self.assertNotIn("sweep-allow", S.ACT_REPORT_ONLY_OK)
        self.assertIn("sweep-hold", S.ACT_REPORT_ONLY_OK)
        self.assertNotIn("sweep-allow", S.FIX_BULK_REPORT_ONLY_KINDS)

    def test_act_needs_the_preview_key_and_the_tick_box(self):
        s = self.svc()
        s.press_running = lambda f: contextlib.nullcontext()             # 1.2.9: a started service's own; not what this tests
        f = {"do": "sweep-allow", "instance": "radarr", "item": "5", "title": "M"}
        with self.assertRaisesRegex(ValueError, "confirm page first"):
            s.act(dict(f))
        with self.assertRaisesRegex(ValueError, "tick"):
            s.act(dict(f, key="0123456789abcdef-compact"))

    def test_never_page_script(self):
        self.assertNotIn("/act", S.JS_POSTS)
        self.assertTrue(S.search_now_refusal({"do": "sweep-allow", "instance": "radarr", "item": "5"}))

    def test_buttons(self):
        libs = {"radarr": {"app": "radarr"}, "sonarr": {"app": "sonarr"}}
        hs = [["handpicked", "x"], ["compact", "y"]]
        self.assertEqual([a["do"] for a in S.sweep_allow_target("radarr", None, 5, "", "M", hs, False, libs)],
                         ["sweep-allow"])
        self.assertEqual([a["do"] for a in S.sweep_allow_target("radarr", None, 5, "", "M", hs, True, libs,
                                                                held=False)], ["sweep-hold"])
        self.assertEqual(S.sweep_allow_target("radarr", None, 5, "", "M", [["blocked", "x"]] + hs, False, libs), [])
        self.assertEqual(S.sweep_allow_target("radarr", None, 5, "", "M", [["until", "x"]], False, libs), [])
        self.assertEqual(S.sweep_allow_target("sonarr", None, 5, "", "S", hs, False, libs), [])    # needs a season
        self.assertEqual(S.sweep_allow_target("sonarr", None, 5, 2, "S", hs, False, libs)[0]["season"], "2")

    def test_to_fix_row(self):
        libs = {"radarr": {"app": "radarr"}}
        r = {"instance": "radarr", "id": 5, "title": "<b>M</b>", "year": 2020, "season": "", "guard": "handpicked",
             "why": "picked by hand", "holds": [["handpicked", "picked by hand"], ["compact", "one group"]],
             "files_fp": "0123456789abcdef", "files_n": 3, "files_names": ["a.mkv"]}
        kw = S.held_fix_row("radarr", libs, r)
        self.assertEqual(kw["acts"][0]["do"], "sweep-allow")
        self.assertEqual(kw["acts"][0]["bulk_key"], "0123456789abcdef-handpicked.compact")
        self.assertIn("Files: a.mkv and 2 more files.", kw["why"])
        f = S.fix_row_bulk_fs({"acts": kw["acts"], "id": "held:radarr:5:"}, "sweep-allow")
        self.assertEqual(f[0]["key"], "0123456789abcdef-handpicked.compact")
        self.assertRegex(S.fix_bulk_key(f[0]), S.FIX_BULK_ACT_KEY_RX)
        self.assertIn("a.mkv", S.fix_bulk_what(f[0]))
        blocked = S.held_fix_row("radarr", libs, dict(r, holds=[["blocked", "x"]], guard="blocked"))
        self.assertEqual(blocked["acts"], [])
        self.assertEqual(blocked["fix"], S.HELD_FIX_BLOCKED)


def act_ok(args, timeout, **kw):
    return subprocess.CompletedProcess(args, 0, json.dumps({"ok": True, "message": "sent"}) + "\n", "")


class ConfirmPage(D.HttpBase):
    PW = "correct horse battery"

    def setUp(self):
        super().setUp()
        self.start()
        self.addCleanup(lambda: setattr(S, "PAGE_AUTH_FN", lambda: None))
        self.ran = []
        self.svc.cfg.setdefault("instances", {}).setdefault("radarr", {"app": "radarr", "url": "http://r"})
        prev = {"ok": True, "preview": {"key": "0123456789abcdef-handpicked", "title": "M",
                                        "holds": [["handpicked", "its file was <i>picked</i> by hand"]],
                                        "files": ["<script>x</script>.mkv"], "files_n": 1}}

        def run(args, timeout, **kw):
            self.ran.append(args)
            if "--preview" in args:
                return subprocess.CompletedProcess(args, 0, json.dumps(prev) + "\n", "")
            return act_ok(args, timeout)
        self.svc.act_runner = run

    def login(self):
        hd = dict(self.origin, Accept="text/html")
        code, _, h = self.req("POST", "/settings/password", hd,
                              {"code": self.svc.setup_code(), "new": self.PW, "again": self.PW})
        self.assertEqual(code, 303)
        return dict(hd, Cookie=h["Set-Cookie"].split(";")[0])

    def test_amber_confirm_names_the_file_and_the_guard_then_sends(self):
        ck = self.login()
        f = {"do": "sweep-allow", "instance": "radarr", "item": "5", "title": "M <&>", "back": "/fix",
             "key": "ffffffffffffffff-compact"}                   # a key from the form is never used
        code, body, _ = self.req("POST", "/act", ck, f)
        body = body.decode()
        self.assertEqual(code, 200, body[:500])
        self.assertIn("dlg-warn", body)                             # amber
        self.assertNotIn("dlg-bad", body)
        self.assertIn("&lt;script&gt;x&lt;/script&gt;.mkv", body)  # the file, escaped
        self.assertNotIn("<script>x", body)
        self.assertIn("&lt;i&gt;picked&lt;/i&gt;", body)
        self.assertIn("M &lt;&amp;&gt;", body)
        self.assertIn("hand-picked", body)
        self.assertIn(S.SWEEP_ALLOW_CHECK, body)
        self.assertIn("name=understood value=1 required", body)
        self.assertIn("value='0123456789abcdef-handpicked'", body)  # the preview's key
        self.assertNotIn("ffffffffffffffff", body)
        self.assertEqual(len(self.ran), 1)
        self.assertIn("--preview", self.ran[0])
        # confirmed without the tick box: nothing sent
        self.svc.act_times.clear()
        self.svc.act_at.clear()
        code, _, _ = self.req("POST", "/act", ck, dict(f, key="0123456789abcdef-handpicked", confirmed="1"))
        self.assertEqual(len(self.ran), 1)
        code, _, _ = self.req("POST", "/act", ck, dict(f, key="0123456789abcdef-handpicked", confirmed="1",
                                                      understood="1"))
        self.assertEqual(code, 303)
        self.assertEqual(len(self.ran), 2)
        a = self.ran[1]
        self.assertIn("--key=0123456789abcdef-handpicked", a)
        self.assertIn("--understood", a)

    def test_refused_under_report_only_but_hold_again_works(self):
        ck = self.login()
        self.svc.cfg["report_only"] = {"enabled": True}
        f = {"do": "sweep-allow", "instance": "radarr", "item": "5", "title": "M", "back": "/fix"}
        code, body, _ = self.req("POST", "/act", ck, f)
        self.assertEqual(code, 409)
        self.assertEqual(self.ran, [])
        code, body, _ = self.req("POST", "/act", ck, dict(f, do="sweep-hold"))
        self.assertNotEqual(code, 409)
        self.assertEqual(len(self.ran), 1)
        self.assertIn("--do=sweep-hold", self.ran[0])


if __name__ == "__main__":
    unittest.main()
