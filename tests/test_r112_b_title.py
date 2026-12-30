"""1.1.2 batch B, the title page and Explain: a title read again within TITLE_TTL comes from memory, a reload while it
is read waits for that read (one arrtool process), a library the last Apps check couldn't reach is not waited on,
an unmonitored title's hero says the same as Why no upgrade, report rows that no longer match the arr are grayed,
and a closed season is only its header (no episode rows until it is opened).
Offline: fake runners that count their calls. Run: python3 -m unittest tests.test_r112_b_title"""
import datetime
import json
import os
import subprocess
import sys
import threading
import time
import unittest
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.dirname(HERE))
import _testenv  # noqa: E402,F401  each test starts clean (tests/_testenv.py)
import service as S  # noqa: E402
import test_container as C  # noqa: E402
import test_decisions as D  # noqa: E402
import test_safe_commands as SC  # noqa: E402
import test_title_page as TP  # noqa: E402

LIBS = {"radarr": {"app": "radarr", "mode": "tiered"}, "sonarr": {"app": "sonarr", "mode": "tiered"}}


class Base(C.ServiceBase):
    def setUp(self):
        super().setUp()
        self.svc = self.service({"drift": {"enabled": False}, "verify": {"enabled": False},
                                 "audit": {"enabled": False}, "groups-report": {"enabled": False}})
        self.svc.svc["exec_prefix"] = ""
        self.ran = []

    def fake(self, delay=0.0, out=None):
        def run(args):
            self.ran.append(list(args))
            if delay:
                time.sleep(delay)
            base = TP.SERIES if "--instance=sonarr" in args else TP.TITLE
            res = out if out is not None else (dict(base, why_not=TP.WHY_ONE) if "--why-not" in args else base)
            return subprocess.CompletedProcess(args, 0, json.dumps(res) + "\n", "")
        self.svc.explain_runner = run


class TitleCache(Base):
    def test_a_second_open_comes_from_memory_and_fresh_reads_again(self):
        self.fake()
        res, age = self.svc.title_lookup("radarr", "5")
        self.assertEqual((res["title"], age), ("Heat <1995>", 0.0))
        res, age = self.svc.title_lookup("radarr", "5")
        self.assertEqual(len(self.ran), 1)                              # from memory
        self.assertGreaterEqual(age, 0.0)
        self.svc.title_lookup("radarr", "5", why=True)                  # Why not is its own read
        self.assertEqual(len(self.ran), 2)
        self.svc.title_lookup("radarr", "5")                            # the read with Why not answers without it
        self.assertEqual(len(self.ran), 2)
        self.svc.title_lookup("radarr", "5", fresh=True)                # Read again
        self.assertEqual(len(self.ran), 3)
        for bad in (("nope", "5"), ("radarr", "0"), ("radarr", "5;x")):
            with self.assertRaises(ValueError):
                self.svc.title_lookup(*bad)
        self.assertEqual(len(self.ran), 3)

    def test_two_opens_at_once_share_one_read_and_neither_is_refused(self):
        self.fake(delay=0.4)
        got, errs = [], []

        def one():
            try:
                got.append(self.svc.title_lookup("radarr", "5")[0]["id"])
            except Exception as e:  # noqa: BLE001
                errs.append(e)
        ts = [threading.Thread(target=one) for _ in range(2)]
        for t in ts:
            t.start()
        for t in ts:
            t.join(10)
        self.assertEqual(errs, [])                                      # no BlockingIOError (429)
        self.assertEqual(got, [5, 5])
        self.assertEqual(len(self.ran), 1)                              # one arrtool process

    def test_another_title_waits_for_the_one_lookup_then_runs(self):
        self.fake(delay=0.3)
        out = []
        t = threading.Thread(target=lambda: out.append(self.svc.title_lookup("radarr", "5")))
        t.start()
        time.sleep(0.05)
        self.svc.title_lookup("sonarr", "42")                           # waits up to LOOKUP_WAIT, not refused
        t.join(10)
        self.assertEqual(len(self.ran), 2)
        self.assertEqual(len(out), 1)

    def test_a_library_down_at_the_last_apps_check_is_not_waited_on(self):
        self.fake()
        with open(os.path.join(self.svc.state_dir, "fleet.json"), "w") as fh:
            json.dump({"at": datetime.datetime.now().isoformat(timespec="seconds"), "instances": {}, "unreachable": ["radarr"],
                       "connect_errors": {"radarr": "timed out"}}, fh)
        with self.assertRaises(S.WantedDown) as cm:
            self.svc.title_lookup("radarr", "5")
        self.assertEqual(self.ran, [])
        self.assertIn("radarr: not read (not answering at the last Apps check", str(cm.exception))
        self.assertEqual(self.svc.title_lookup("radarr", "5", fresh=True)[0]["id"], 5)   # Try anyway
        self.assertEqual(len(self.ran), 1)


    def test_an_old_apps_check_is_not_believed(self):
        # the fleet job runs every few hours: one arr restarting then must not keep its library refused till the next
        self.fake()
        old = datetime.datetime.now() - datetime.timedelta(seconds=S.APPS_DOWN_TRUST + 60)
        with open(os.path.join(self.svc.state_dir, "fleet.json"), "w") as fh:
            json.dump({"at": old.isoformat(timespec="seconds"), "instances": {}, "unreachable": ["radarr"]}, fh)
        self.assertIsNone(self.svc.apps_check_down("radarr"))
        self.assertEqual(self.svc.title_lookup("radarr", "5")[0]["id"], 5)
        self.assertEqual(len(self.ran), 1)

class ExplainCache(Base):
    def test_the_same_release_is_explained_once(self):
        ans = {"title": "Heat.1995.1080p.BluRay.x265-GRP", "instance": "radarr", "formats": [], "score": 0}
        self.fake(out=ans)
        a = self.svc.explain_cached("Heat.1995.1080p.BluRay.x265-GRP", "radarr", None, False)
        b = self.svc.explain_cached("Heat.1995.1080p.BluRay.x265-GRP", "radarr", None, False)
        self.assertEqual(a, b)
        self.assertEqual(len(self.ran), 1)
        self.svc.explain_cached("Heat.1995.1080p.BluRay.x265-GRP", "radarr", None, True)
        self.assertEqual(len(self.ran), 2)


class HttpTitle(D.HttpBase):
    set_password = SC.Page.set_password

    def html(self, extra=None):
        return dict(self.origin, Accept="text/html", **(extra or {}))

    def start(self, token=None, **service):
        super().start(token, **service)
        self.addCleanup(lambda: setattr(S, "PAGE_AUTH_FN", lambda: None))
        p = mock.patch.object(S.Handler, "_slow_wrong", staticmethod(lambda *a: None))
        p.start()
        self.addCleanup(p.stop)

    def test_down_library_503_with_try_anyway_and_two_at_once_no_429(self):
        self.start()
        ck = self.set_password()
        ran = []

        def run(args):
            ran.append(args)
            time.sleep(0.3)
            return subprocess.CompletedProcess(args, 0, json.dumps(TP.TITLE) + "\n", "")
        self.svc.explain_runner = run
        codes = []
        ts = [threading.Thread(target=lambda: codes.append(self.req("GET", "/title?lib=radarr&id=5",
                                                                    self.html(ck))[0])) for _ in range(2)]
        for t in ts:
            t.start()
        for t in ts:
            t.join(20)
        self.assertEqual(sorted(codes), [200, 200])
        self.assertEqual(len(ran), 1)
        page = self.req("GET", "/title?lib=radarr&id=5", self.html(ck))[1].decode()
        self.assertIn("read from Radarr", page)
        self.assertIn("/title?lib=radarr&amp;id=5&amp;fresh=1", page)          # Read again
        with open(os.path.join(self.svc.state_dir, "fleet.json"), "w") as fh:
            json.dump({"at": datetime.datetime.now().isoformat(timespec="seconds"), "instances": {}, "unreachable": ["sonarr"]}, fh)
        code, body, _ = self.req("GET", "/title?lib=sonarr&id=42", self.html(ck))
        self.assertEqual(code, 503)
        self.assertIn("/title?lib=sonarr&amp;id=42&amp;fresh=1", body.decode())   # Try anyway
        self.assertEqual(len(ran), 1)

    def test_a_page_refused_by_another_lookup_tries_again_by_itself(self):
        """P3-2: a plain reload of the same address, with a link to stop it"""
        self.start()
        ck = self.set_password()
        with mock.patch.object(S, "LOOKUP_WAIT", 0.05), self.svc.explain_lock:
            code, body, _ = self.req("GET", "/title?lib=radarr&id=5", self.html(ck))
            page = body.decode()
            self.assertEqual(code, 429)
            self.assertIn(f"<meta http-equiv=refresh content={S.TITLE_BUSY_AGAIN}>", page)
            self.assertNotIn("<noscript><meta http-equiv=refresh", page)        # the script would wait for news instead
            self.assertIn("This page tries again by itself.", page)
            self.assertIn("Stop auto-refresh", page)
            page = self.req("GET", "/title?lib=radarr&id=5&norefresh=1", self.html(ck))[1].decode()
        self.assertNotIn("http-equiv=refresh", page)
        self.assertNotIn("tries again by itself", page)


class Truth(unittest.TestCase):
    def setUp(self):
        S.PAGE_AUTH_FN = lambda: "password"
        self.addCleanup(lambda: setattr(S, "PAGE_AUTH_FN", lambda: None))

    def test_unmonitored_movie_hero_and_why_agree(self):
        res = dict(TP.TITLE, monitored=False)
        st = S.title_state(res)
        words = " ".join(st["words"]) if isinstance(st["words"], list) else st["words"]
        self.assertIn("isn't monitored", words)
        self.assertNotIn("upgrade search keeps looking", words)
        why = {"query": "", "season": None, "errors": [], "unreachable": [], "titles": [
            dict(TP.WHY_ONE["titles"][0], monitored=False, notes=["not monitored in Radarr"],
                 verdict="not a sweep target: not monitored in Radarr")]}
        h = S.render_title(res, {}, [], LIBS, {}, why)
        hero = h.split("<section class='hero'>", 1)[1].split("</section>", 1)[0]
        self.assertIn("isn&#x27;t monitored", hero)
        self.assertIn("not monitored in Radarr", h.split("id=whynot", 1)[1])

    def test_stale_report_rows_are_grayed(self):
        ctx = {"fix": [{"area": "import", "what": "Heat", "id": "x", "fix": "Play it",
                        "detail": "Old.Copy.2019.mkv: no video"}],
               "mismatch": [{"item": 5, "name": "Heat.Old.Copy.x264-OLD.mkv", "now": 100, "should": 1800,
                             "why": "unknown group"}],
               "report_at": {"audit": "2026-12-20T04:00:00"}}
        h = S.render_title(TP.TITLE, ctx, [], LIBS, {})
        diag = h.split("<section id=diag>", 1)[1]
        self.assertNotIn("class=warn><p><b>Scores wrong:", diag)        # its file is gone: not a red claim
        self.assertIn("<div class=mut><p><b>Scores wrong</b> (1 file, from the audit ", diag)
        self.assertIn("the file it names isn&#x27;t on disk now for each, so it no longer applies", diag)
        h = S.render_title(TP.TITLE, dict(ctx, mismatch=[dict(ctx["mismatch"][0], name=TP.TITLE["files"][0]["name"])]),
                           [], LIBS, {})
        self.assertIn("class=warn><p><b>Scores wrong:", h)               # its file is still there: shown as before
        self.assertEqual(S.title_row_stale(TP.TITLE, name="Heat.Old.Copy.x264-OLD.mkv"),
                         "the file it names isn't on disk now")
        self.assertEqual(S.title_row_stale(TP.TITLE, name=TP.TITLE["files"][0]["name"]), "")
        ser = dict(TP.SERIES, episodes=[{"id": 1, "season": 1, "episode": 3, "monitored": False, "has_file": True}])
        self.assertEqual(S.title_row_stale(ser, ["S01E03 below target"]), "those episodes aren't monitored now")
        self.assertEqual(S.title_row_stale(ser, ["season 2: lane x264"]), "Season 2 isn't monitored now")
        moved = dict(TP.TITLE, history=[{"date": "2026-12-21T10:00:00Z", "event": "downloadFolderImported",
                                         "release": "Heat.2160p"}])
        self.assertEqual(S.title_row_stale(moved, ["x"], at="2026-12-20T04:00:00"), "a new copy was imported since")
        self.assertIn("class=stnote", S.stale_note_html("the file it names isn't on disk now", "2026-12-20T04:00:00"))

    GONE = dict(TP.SERIES, episodes=[{"id": n, "season": 1, "episode": n, "monitored": True, "has_file": n == 3,
                                      "cutoff_unmet": False} for n in (1, 2, 3)])

    @staticmethod
    def fx(n, area="loops", **kw):
        return dict({"area": area, "what": f"Show S01E{n:02d}", "id": f"{area}:{n}", "fix": "Pick a release",
                     "detail": "now x264"}, **kw)

    def test_out_of_date_rows_never_say_needs_you(self):
        """1.1.3 (A5): rows about episodes with no file now are counted out, folded, with no advice"""
        ctx = {"fix": [self.fx(1), self.fx(2)], "report_at": {"upgrades": "2026-12-20T05:00:00"}}
        self.assertFalse(S.title_state(self.GONE, ctx)["needs"])
        h = S.render_title(self.GONE, ctx, [], LIBS, {})
        self.assertNotIn("Needs you", h)
        diag = h.split("<section id=diag>", 1)[1]
        self.assertNotIn("<h3>To fix", diag)
        fold = diag.split("<summary>Out of date (2)", 1)[1].split("</details>", 1)[0]
        self.assertIn("those episodes have no file now", fold)
        self.assertNotIn("Pick a release", diag)
        ctx["fix"].append(self.fx(3))                                    # its file is there: that one still counts
        self.assertTrue(S.title_state(self.GONE, ctx)["needs"])
        h = S.render_title(self.GONE, ctx, [], LIBS, {})
        self.assertIn("<h3>To fix <span class=mut>(1)", h)
        self.assertIn("<summary>Out of date (2)", h)
        self.assertEqual(h.count("Pick a release"), 1)

    def test_a_gone_mismatch_never_says_needs_you(self):
        ctx = {"mismatch": [{"item": 5, "name": "Heat.Old.Copy.x264-OLD.mkv", "now": 100, "should": 1800}]}
        self.assertFalse(S.title_state(TP.TITLE, ctx)["needs"])
        ctx["mismatch"][0]["name"] = TP.TITLE["files"][0]["name"]
        self.assertTrue(S.title_state(TP.TITLE, ctx)["needs"])

    def test_an_unmonitored_episodes_broken_file_still_needs_a_look(self):
        ser = dict(self.GONE, episodes=[dict(e, monitored=False) for e in self.GONE["episodes"]])
        for area, live in (("import", 1), ("loops", 1), ("unmonitored", 1), ("search", 0), ("at-quality", 0)):
            got = S.title_fix_split(ser, {"fix": [self.fx(3, area)]})
            self.assertEqual((len(got[0]), len(got[1])), (live, 1 - live), area)

    def test_report_text_and_queue_words(self):
        self.assertEqual(S.report_text("scores -9930 under target 1800"), "scores -9,930 under target 1,800")
        self.assertEqual(S.report_text("x265 Tier 8 compact (NeoNoir, HODL, EmHD"),
                         "x265 Tier 8 compact (NeoNoir, HODL, EmHD…)")
        self.assertIn("1 download stuck</b>: see <a href='#queue'>In the queue</a>", S.title_queue_words([{"category": "stalled"}]))
        self.assertEqual(S.title_queue_words([]), "")

    def test_closed_seasons_are_not_rendered(self):
        eps = [{"id": 100 + n, "season": s, "episode": n, "title": f"E{n}", "air": "2020-01-01", "monitored": True,
                "has_file": True, "cutoff_unmet": False} for s in (1, 2, 3) for n in range(1, 11)]
        ser = dict(TP.SERIES, episodes=eps, seasons=[
            {"season": s, "monitored": True, "files": 10, "episodes": 10, "size": 1e9} for s in (1, 2, 3)])
        h = S.render_seasons(ser, "/title?lib=sonarr&id=42", LIBS)
        self.assertEqual(h.count("<details class=ssn id="), 1)         # the newest season, open
        self.assertIn("<details class=ssn id='season-3' open>", h)
        self.assertEqual(h.count("<a class=ssn-shut "), 2)
        self.assertNotIn("Interactive Search season 1", h)
        self.assertNotIn("Interactive Search season 2", h)
        h = S.render_seasons(ser, "/title?lib=sonarr&id=42&why=1", LIBS, season=1)
        self.assertIn("<details class=ssn id='season-1' open>", h)
        self.assertNotIn("<details class=ssn id='season-3'", h)
        self.assertIn("href='/title?lib=sonarr&amp;id=42&amp;season=3#season-3'", h)   # without &why=1
        small = S.render_seasons(TP.SERIES, "/title?lib=sonarr&id=42", LIBS)
        self.assertIn("<a class=ssn-shut id='season-1'", small)


class Compare(unittest.TestCase):
    def test_an_import_links_to_explain_beside_the_copy_before(self):
        hist = [{"date": "2026-12-10T10:00:00Z", "event": "downloadFolderImported", "release": "Heat.1995.x265-NEW"},
                {"date": "2026-12-09T10:00:00Z", "event": "grabbed", "release": "Heat.1995.x265-NEW"},
                {"date": "2026-01-01T10:00:00Z", "event": "downloadFolderImported", "release": "Heat.1995.x264-OLD"}]
        self.assertEqual(S.title_history_prev(hist), ["Heat.1995.x264-OLD", None, None])
        h = S.render_title(dict(TP.TITLE, history=hist), {}, [], LIBS, {})
        self.assertIn("/explain?titles=Heat.1995.x265-NEW%0AHeat.1995.x264-OLD&amp;instance=radarr", h)
        self.assertEqual(h.count("Compare with the copy before"), 1)


class Find(unittest.TestCase):
    def test_a_page_name_is_offered_first(self):
        self.assertEqual(S.find_page_match("queue"), ("/queue", "Queue"))
        self.assertEqual(S.find_page_match("  To   FIX "), ("/fix", "To fix"))
        self.assertEqual(S.find_page_match("keys"), ("/settings?tab=keys", "Keys"))
        self.assertIsNone(S.find_page_match("Heat"))
        self.assertIsNone(S.find_page_match("x" * 60))


class Words(unittest.TestCase):
    def test_gone_and_not_reachable_say_what_happened(self):
        w = S.stop_words("STOP: radarr: no movie with id 5\n", rc=2)
        self.assertIn("is no longer in radarr", w)
        w = S.stop_words("STOP: not found / not reachable: radarr (timed out)\n", rc=2)
        self.assertIn("radarr took too long to answer", w)


if __name__ == "__main__":
    unittest.main()
