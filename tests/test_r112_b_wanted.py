"""1.1.2 batch B, Wanted: every library at once from the last read (one background read, in one arrtool process, gets
anything older again), sort never a read, collection gaps read only for their own tab, a failed read kept a minute,
a library the last Apps check couldn't reach not waited on, and never "Nothing is wanted" when a library failed.
Offline: fake runners that count their calls. Run: python3 -m unittest tests.test_r112_b_wanted"""
import datetime
import io
import json
import os
import subprocess
import sys
import time
import unittest
from contextlib import redirect_stdout

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.dirname(HERE))
import _testenv  # noqa: E402,F401  each test starts clean (tests/_testenv.py)
from _scripts import assert_scripts_ok  # noqa: E402  the page script contract (1.1.0)
import arrtool as T  # noqa: E402
import service as S  # noqa: E402
import test_container as C  # noqa: E402
import test_decisions as D  # noqa: E402
import test_integration as I  # noqa: E402
import test_safe_commands as SC  # noqa: E402


def one(lib, app="radarr", missing=1, cutoff=0, at="2026-12-21T10:00:00"):
    rows = [{"item": 5, "title": f"Title {lib}", "year": 2001, "date": "2026-10-01"}][:missing]
    return {"instance": lib, "app": app, "page": 1, "page_size": 50, "at": at, "sort": "newest", "errors": [],
            "missing": {"total": missing, "rows": rows}, "cutoff": {"total": cutoff, "rows": []}, "calendar": [],
            "collections": None}


class Base(C.ServiceBase):
    def setUp(self):
        super().setUp()
        self.svc = self.service({"drift": {"enabled": False}, "verify": {"enabled": False},
                                 "audit": {"enabled": False}, "groups-report": {"enabled": False}})
        self.svc.svc["exec_prefix"] = ""
        self.ran = []
        self.libs = self.svc.wanted_libs()
        self.assertGreaterEqual(len(self.libs), 2)

    def fake(self, fail=()):
        """answers `wanted --all --libs=…` (and one library's `wanted --instance=…`), counting every call"""
        def run(args):
            self.ran.append(list(args))
            libs = next((a.split("=", 1)[1].split(",") for a in args if a.startswith("--libs=")), None)
            if "--all" in args:
                out = {"libraries": {n: ({"instance": n, "error": f"not found / not reachable: {n} (timed out)"}
                                         if n in fail else one(n, self.app(n))) for n in libs}}
                return subprocess.CompletedProcess(args, 0, json.dumps(out) + "\n", "")
            n = next(a.split("=", 1)[1] for a in args if a.startswith("--instance="))
            if n in fail:
                return subprocess.CompletedProcess(args, 2, "", f"STOP: not found / not reachable: {n} (timed out)\n")
            d = one(n, self.app(n))
            if "--no-collections" not in args and d["app"] == "radarr":
                d["collections"], d["collections_total"] = [{"collection": "Saga", "have": 1, "missing": [
                    {"title": "Saga II", "tmdbId": 9, "year": 2003}], "missing_total": 1}], 1
            return subprocess.CompletedProcess(args, 0, json.dumps(d) + "\n", "")
        self.svc.explain_runner = run

    def app(self, n):
        return ((self.svc.cfg.get("instances") or {}).get(n) or {}).get("app")

    def wait_bg(self):
        st = self.svc._wanted_refresher()
        t = st["thread"]
        if t is not None:
            t.join(10)


class StaleWhileRevalidate(Base):
    def test_expired_entry_is_served_at_once_and_read_again_once(self):
        self.fake()
        old = time.monotonic() - S.WANTED_TTL - 5
        for n in self.libs:
            self.svc.wanted_cache[(n, 1, "newest")] = (old, one(n, self.app(n), at="2026-12-21T09:00:00"))
        t0 = time.monotonic()
        got = self.svc.wanted_every()
        self.assertLess(time.monotonic() - t0, 0.5)                    # never waits on the read
        self.assertTrue(all(isinstance(v, dict) and v.get("reading") for _n, v in got))
        self.svc.wanted_every()                                         # a second view while it reads: no new read
        self.wait_bg()
        alls = [a for a in self.ran if "--all" in a]
        self.assertEqual(len(alls), 1, self.ran)                        # ONE process for every library
        self.assertEqual(len(self.ran), 1)
        self.assertIn("--no-collections", alls[0])
        self.assertEqual(sorted(next(a for a in alls[0] if a.startswith("--libs=")).split("=", 1)[1].split(",")),
                         sorted(self.libs))
        got = self.svc.wanted_every()                                   # fresh now: shown as it is, no read
        self.assertFalse(any(v.get("reading") for _n, v in got))
        self.assertEqual(len(self.ran), 1)
        h = S.render_wanted(None, None, self.libs, self.svc.libs(), every=[(n, dict(v, reading=True)) for n, v in got])
        self.assertIn("reading again…", h)
        self.assertIn(f" data-reading='{' '.join(n for n, _v in got)}'", h)       # 1.3.0: the page script waits for these
        assert_scripts_ok(self, h)

    def test_first_read_waits_and_sort_is_never_a_read(self):
        self.fake()
        got = self.svc.wanted_every()
        self.assertTrue(all(isinstance(v, dict) for _n, v in got))
        self.assertEqual(len(self.ran), 1)
        self.svc.wanted_every()
        self.assertEqual(len(self.ran), 1)                              # sort is done on the page: the same read

    def test_one_library_page_one_past_its_ttl_is_shown_while_read_again(self):
        self.fake()
        n = self.libs[0]
        self.svc.wanted_cache[(n, 1, "newest")] = (time.monotonic() - S.WANTED_TTL - 1, one(n, self.app(n)))
        d = self.svc.wanted(n, 1, "newest")
        self.assertTrue(d.get("reading"))
        self.wait_bg()
        self.assertEqual(len(self.ran), 1)
        self.assertFalse(self.svc.wanted(n, 1, "newest").get("reading"))


class Failures(Base):
    def test_a_failed_library_is_kept_a_minute_and_never_nothing_is_wanted(self):
        bad = self.libs[0]
        self.fake(fail={bad})
        got = dict(self.svc.wanted_every())
        self.assertIsInstance(got[bad], str)
        self.assertIn(f"{bad} took too long to answer", got[bad])        # R20-06: the library named, not "it"
        self.assertNotIn("Not found / not reachable", got[bad])
        n = len(self.ran)
        self.svc.wanted_every()
        self.assertEqual(len(self.ran), n)                              # kept WANTED_FAIL_TTL: not read again
        # every library answered nothing wanted but one failed: never "Nothing is wanted" for the whole set
        every = [(k, v) if isinstance(v, str) else (k, dict(v, missing={"total": 0, "rows": []}))
                 for k, v in got.items()]
        h = S.render_wanted(None, None, self.libs, self.svc.libs(), every=every)
        self.assertNotIn("<b>Nothing is wanted</b>", h)
        self.assertNotIn("Nothing is wanted :", h)
        self.assertIn("Nothing is wanted in the libraries that were read", h)
        self.assertIn(f"{bad} couldn't be read, so this covers only", h)
        lead = S.wanted_lead(0, 0, 0, failed=self.libs, read=[])
        self.assertIn("No library could be read", lead)
        self.assertNotIn("Nothing is wanted", lead)

    def test_no_stray_space_before_the_colon(self):
        self.assertIn("<b>Nothing is wanted</b>: every", S.wanted_lead(0, 0, 1))
        self.assertIn("<b>Nothing is wanted in radarr</b>: every", S.wanted_lead(0, 0, 1, "radarr"))

    def test_a_library_down_at_the_last_apps_check_is_not_waited_on(self):
        self.fake()
        down = self.libs[0]
        with open(os.path.join(self.svc.state_dir, "fleet.json"), "w") as fh:
            json.dump({"at": datetime.datetime.now().isoformat(timespec="seconds"), "instances": {}, "unreachable": [down],
                       "connect_errors": {down: "timed out"}}, fh)
        self.svc.report_cache = {} if hasattr(self.svc, "report_cache") else None
        got = dict(self.svc.wanted_every())
        self.assertIsInstance(got[down], S.WantedDown)
        asked = [x for a in self.ran for x in a if x.startswith(("--libs=", "--instance="))]
        self.assertTrue(asked)
        self.assertTrue(all(down not in x.split("=", 1)[1].split(",") for x in asked))   # never read
        h = S.render_wanted(None, None, self.libs, self.svc.libs(), every=list(got.items()))
        self.assertIn(f"{down}: not read (not answering at the last Apps check", h)
        self.assertIn(f"/wanted?all=1&amp;check={down}'>Check again</a>", h)   # R2 S08-08: back to every library
        with self.assertRaises(S.WantedDown):
            self.svc.wanted(down, 1, "newest")
        self.svc.wanted_forget(down)                                   # Check again: read it anyway
        self.assertEqual(self.svc.wanted(down, 1, "newest")["instance"], down)


class Collections(Base):
    def test_no_collections_unless_the_gaps_tab(self):
        self.fake()
        rad = next(n for n in self.libs if self.app(n) == "radarr")
        d = self.svc.wanted(rad, 2, "oldest")
        self.assertIn("--no-collections", self.ran[-1])
        self.assertIsNone(d["collections"])
        g = self.svc.wanted_gaps(rad)
        self.assertNotIn("--no-collections", self.ran[-1])
        self.assertEqual(g["collections_total"], 1)
        n = len(self.ran)
        self.svc.wanted_gaps(rad)                                       # 30 minutes, no page or sort in its key
        self.assertEqual(len(self.ran), n)
        self.assertIs(self.svc.wanted_gaps_cached(rad), g)
        h = S.render_wanted(dict(d, collections=None), rad, self.libs, self.svc.libs())
        self.assertIn("Collection gaps<span class=sr> </span><span class='c cmut'>not counted yet</span>", h)


class Chips(unittest.TestCase):
    def test_a_long_show_folds_past_five_and_the_chip_says_missing(self):
        eps = [{"item": 7, "title": "30 for 30", "year": 2009, "season": 4, "episode": e, "ep_id": 7400 + e,
                "date": f"2023-0{1 + e % 9}-01"} for e in range(1, 37)]
        d = {"instance": "sonarr", "app": "sonarr", "page": 1, "page_size": 50, "at": "2026-12-21T10:00:00",
             "errors": [], "missing": {"total": 36, "rows": eps}, "cutoff": {"total": 0, "rows": []}, "calendar": []}
        libs = {"sonarr": {"app": "sonarr", "mode": "tiered"}, "radarr": {"app": "radarr", "mode": "protect"}}
        h = S.render_wanted(None, None, ["sonarr", "radarr"], libs, every=[("sonarr", d)])
        self.assertIn("<summary>The 36 episodes</summary>", h)     # R2 S01-5: one row a show, all folded
        self.assertIn("· 36 episodes<span class=dsep> · </span><span class=nw>S04E01–E36</span>", h)
        # the folded episodes are a list, never a table inside the list's table (that kept the whole list from being
        # a phone's cards and from the table's roles)
        self.assertIn("<ul class=wgt><li id='r-w-sonarr-7-", h)
        self.assertEqual(h.count("<table"), 1)
        self.assertEqual(S.cardify(h).count("<table class=cards"), 1)
        self.assertIn("<span class=c>36</span><span class=cw> missing</span>", h)

    def test_cutoff_split_by_scored_and_read_only(self):
        libs = {"sonarr": {"app": "sonarr", "mode": "tiered"}, "radarr": {"app": "radarr", "mode": "protect"}}
        mk = lambda n, app, c: {"instance": n, "app": app, "at": "2026-12-21T10:00:00", "errors": [],  # noqa: E731
                                "missing": {"total": 0, "rows": []}, "cutoff": {"total": c, "rows": []},
                                "calendar": []}
        h = S.render_wanted(None, None, ["sonarr", "radarr"], libs,
                            every=[("sonarr", mk("sonarr", "sonarr", 823)), ("radarr", mk("radarr", "radarr", 95))])
        self.assertIn("Below cutoff: 823 in scored libraries (Trends counts these", h)
        self.assertIn("95 in Read only ones.", h)


class ArrtoolAll(unittest.TestCase):
    setUp, tearDown = I.Integration.setUp, I.Integration.tearDown   # its fake arrs, not its tests

    def test_wanted_all_reads_every_library_in_one_run_and_no_collections(self):
        seen = []
        get = self.radarr.get

        def spy(path):
            seen.append(path)
            return get(path)
        self.radarr.get = spy
        args = type("A", (), {"only": None, "instance": None, "page": 1, "sort": "newest", "no_collections": True,
                              "all": True, "libs": "radarr,sonarr"})()
        buf = io.StringIO()
        with redirect_stdout(buf):
            self.assertEqual(T.cmd_wanted(self.model, args), 0)
        d = json.loads(buf.getvalue().strip().splitlines()[-1])
        self.assertEqual(sorted(d["libraries"]), ["radarr", "sonarr"])
        self.assertEqual(d["libraries"]["radarr"]["app"], "radarr")
        self.assertFalse(any(p.startswith(("/collection", "/movie?", "/movie\0")) or p == "/movie" for p in seen))
        args.libs = "radarr,nope"
        with self.assertRaises(T.Abort):
            T.cmd_wanted(self.model, args)


class ApiWanted(D.HttpBase):
    set_password = SC.Page.set_password

    def html(self, extra=None):
        return dict(self.origin, Accept="text/html", **(extra or {}))

    def test_no_lib_is_a_400_that_names_the_libraries(self):
        self.start()
        ck = self.set_password()
        self.svc.explain_runner = lambda args: self.fail(f"no read for a bad request: {args}")
        code, body, _ = self.req("GET", "/api/wanted", dict(self.origin, **ck))
        self.assertEqual(code, 400)
        err = json.loads(body.decode())["error"]
        self.assertTrue(err.startswith("lib: one of "), err)


if __name__ == "__main__":
    unittest.main()
