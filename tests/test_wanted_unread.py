"""1.2.6, F5-1 and F5-2: a Wanted list that couldn't be read says "not read", never 0, and neither a list that failed nor
Check again throws away the last good one. Offline: fake runners and a fake app.
Run: python3 -m unittest tests.test_wanted_unread"""
import json, os, re, subprocess, sys, types, unittest
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.dirname(HERE))
import _testenv  # noqa: E402,F401  each test starts clean (tests/_testenv.py)
import arrtool as T  # noqa: E402
import service as S  # noqa: E402
import test_r112_b_wanted as W  # noqa: E402

AT = "2026-12-21T09:00:00"


def words(h):
    return re.sub(r"\s+", " ", S.html.unescape(re.sub(r"<[^>]+>", " ", h)))


def bad(d, *lists):
    """a read whose named lists failed, as wanted_read gives it"""
    for k in lists:
        d[k] = None if k == "calendar" else {"total": None, "rows": []}
        d["errors"] = d["errors"] + [f"{k}: HTTP 500"]
    return d


class App:
    """answers GETs only; the paths that hold one of the words in down fail"""
    write_block = None

    def __init__(self, *down, odd=None):
        self.down, self.odd, self.asked = down, odd, []

    def get(self, path):
        self.asked.append(path)
        if any(x in path for x in self.down):
            raise RuntimeError("HTTP 500")
        if self.odd is not None and "/missing" in path:
            return self.odd
        return [] if "/calendar" in path or "/qualityprofile" in path else {"totalRecords": 0, "records": []}


class TheRead(unittest.TestCase):
    def read(self, app):
        with mock.patch.object(T, "connect", lambda m, only: {"radarr": (app, "radarr", "6")}):
            return T.wanted_read(types.SimpleNamespace(c={}), "radarr", collections=False)

    def test_a_failed_list_has_no_total(self):
        r = self.read(App("/wanted/missing", "/calendar"))
        self.assertEqual((r["missing"]["total"], r["cutoff"]["total"], r["calendar"]), (None, 0, None))
        self.assertEqual([e.split(":")[0] for e in r["errors"]], ["missing", "calendar"])
        self.assertEqual(self.read(App())["missing"]["total"], 0)                    # read, and nothing on it
        for odd in ({}, {"message": "starting"}, "text", {"records": None}):
            self.assertIsNone(self.read(App(odd=odd))["missing"]["total"], odd)


class ThePage(W.Base):
    def lib_page(self, d, tab=None):
        return words(S.render_wanted(d, "radarr", ["radarr", "sonarr"], self.svc.libs(), tab=tab))

    def test_one_library(self):
        d = bad(W.one("radarr", missing=0, cutoff=120), "missing")
        for tab in (None, "cutoff"):
            w = self.lib_page(d, tab)
            self.assertIn("missing not read and 120 below cutoff in radarr", w)
            self.assertIn("Missing not read Below cutoff 120", w)
            self.assertNotIn("0 missing", w)
        w = self.lib_page(d)
        self.assertIn("radarr's list couldn't be read.", w)
        self.assertNotIn("Nothing on this list", w)
        w = self.lib_page(bad(W.one("radarr", missing=0, cutoff=0), "missing"))
        self.assertNotIn("Nothing is wanted", w)
        self.assertIn("Nothing is wanted in radarr", self.lib_page(W.one("radarr", missing=0)))
        w = self.lib_page(bad(W.one("radarr"), "calendar"), "calendar")
        self.assertIn("The calendar couldn't be read", w)
        self.assertNotIn("Nothing monitored comes out", w)

    def test_every_library(self):
        def page(tab, *every):
            return words(S.render_wanted(None, None, ["radarr", "sonarr"], self.svc.libs(), tab=tab, every=[(d["instance"], d) for d in every]))
        r, s = bad(W.one("radarr", missing=0, cutoff=0), "missing"), W.one("sonarr", "sonarr", missing=0)
        w = page(None, r, s)
        self.assertNotIn("No missing titles in radarr", w)
        self.assertIn("The Missing list of radarr couldn't be read, so it isn't counted.", w)
        self.assertIn("without radarr", w)
        w = page("cutoff", r, s)
        self.assertIn("The Missing list of radarr couldn't be read", w)
        w = page(None, r, bad(s, "missing"))
        self.assertIn("missing not read and 0 below cutoff", w)
        self.assertNotIn("Nothing is wanted", w)
        self.assertEqual(S.wanted_lib_counts([("radarr", r), ("sonarr", W.one("sonarr"))], "missing"), {"sonarr": 1})
        w = page("calendar", bad(r, "calendar"), bad(s, "calendar"))
        self.assertIn("The calendar couldn't be read", w)
        self.assertNotIn("Nothing monitored", w)

    def test_gaps_that_could_not_be_read_are_not_none(self):
        d = dict(W.one("radarr"), collections=None, errors=["collections: HTTP 500"])
        w = self.lib_page(d, "gaps")
        self.assertIn("The collection gaps couldn't be read", w)
        self.assertNotIn("No collection gaps", w)


class TheLastGoodOne(W.Base):
    def setUp(self):
        super().setUp()
        self.lib = next(n for n in self.libs if self.app(n) == "radarr")
        self.fake()

    def answer(self, *lists):
        def run(args):
            return subprocess.CompletedProcess(args, 0, json.dumps(bad(W.one(self.lib, missing=0, cutoff=7), *lists)) + "\n", "")
        self.svc.explain_runner = run

    def test_a_failed_list_keeps_the_one_before(self):
        self.svc.wanted_cache[(self.lib, 1, "newest")] = (0, W.one(self.lib, at=AT))
        self.answer("missing")
        d = self.svc.wanted(self.lib, fresh=True)
        self.assertEqual((d["missing"]["total"], d["cutoff"]["total"], d["kept"]), (1, 7, {"missing": AT}))
        w = words(S.render_wanted(d, self.lib, self.libs, self.svc.libs()))
        self.assertIn("the Missing list is from", w)
        self.assertIn("the last read of it failed", w)
        self.assertIn(f"Title {self.lib}", w)
        w = words(S.render_wanted(None, None, self.libs, self.svc.libs(), every=[(self.lib, d)]))
        self.assertIn("the Missing list is from", w)
        self.svc.wanted_forget(self.lib)                             # failed again: still the first age
        self.assertEqual(self.svc.wanted(self.lib, fresh=True)["kept"], {"missing": AT})
        self.svc._wanted_store(self.lib, bad(W.one(self.lib), "missing"))                 # the background read's way in
        self.assertEqual(self.svc.wanted_cache[(self.lib, 1, "newest")][1]["kept"], {"missing": AT})
        self.answer()
        self.svc.wanted_forget(self.lib)
        self.assertNotIn("kept", self.svc.wanted(self.lib, fresh=True))

    def get(self, path):
        class H(S.Handler):
            def __init__(h):
                h.service, h.path, h.headers, h.got = self.svc, path, {}, None

            def _send(h, code, body, ctype="text/plain", **kw):
                h.got = (code, body)
        h = H()
        q = dict(S.urllib.parse.parse_qsl(S.urllib.parse.urlparse(path).query))
        h._wanted_page(q, api=path.startswith("/api/"))
        return h.got

    def test_check_again_keeps_the_lists_when_the_read_fails(self):
        for n in self.libs:
            self.svc.wanted_cache[(n, 1, "newest")] = (S.time.monotonic(), W.one(n, self.app(n), at=AT))
        self.fake(fail=self.libs)
        w = words(self.get(f"/wanted?lib={self.lib}&fresh=1")[1])
        self.assertTrue(self.ran)                                    # it was read again
        self.assertIn(f"Title {self.lib}", w)
        self.assertIn("the last read failed", w)
        self.assertNotIn("Nothing was changed.", w)
        code, body = self.get(f"/api/wanted?lib={self.lib}&fresh=1")
        self.assertEqual((code, json.loads(body)["missing"]["total"]), (200, 1))
        w = words(self.get("/wanted?all=1&fresh=1")[1])
        self.wait_bg()
        for n in self.libs:
            self.assertIn(f"Title {n}", w)
        w = words(self.get("/wanted?all=1")[1])
        self.assertIn("the last read failed", w)
        self.assertNotIn("No library could be read", w)

    def test_with_no_list_from_before_the_error_shows(self):
        self.fake(fail=self.libs)
        self.assertIn("Nothing was changed.", words(self.get(f"/wanted?lib={self.lib}&fresh=1")[1]))
        self.assertEqual(self.get(f"/api/wanted?lib={self.lib}")[0], 502)

    def test_collection_gaps_stay_too(self):
        self.assertIn("Saga", self.get(f"/wanted?lib={self.lib}&tab=gaps")[1])
        good = self.svc.lookup_run

        def run(req, args):
            if req.get("collections"):
                raise RuntimeError("HTTP 500")
            return good(req, args)
        with mock.patch.object(self.svc, "lookup_run", run):
            w = words(self.get(f"/wanted?lib={self.lib}&tab=gaps&fresh=1")[1])
        self.assertIn("Saga", w)
        self.assertIn("the last read of it failed", w)


if __name__ == "__main__":
    unittest.main()
