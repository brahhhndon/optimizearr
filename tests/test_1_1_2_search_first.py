"""1.1.2, the owner's decision of 2026-12-21 (item 10): Upgrade search (/search) → Searched first. Each library the
upgrade search searches has a button that saves sweep.library_priority, and only that key: a plain confirm page,
then the config save (the model check first, the old file in state/config-backups, a journal line before and
after). Same origin only, a fixed shape, a library not in the config refused, a value changed since the page was drawn
refused. Not a writer switch: it orders the search only. Offline; made-up library names only."""
import glob, json, os, re, sys, unittest
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.dirname(HERE))
import _testenv  # noqa: E402,F401  each test starts clean (tests/_testenv.py)
import service as S  # noqa: E402
import test_decisions as D  # noqa: E402
import test_settings as ST  # noqa: E402


def cfg(prio=None, **inst):
    c = {"instances": {"radarr": {"app": "radarr", "mode": "managed"}, "sonarr": {"app": "sonarr", "mode": "managed"},
                       "lidarr": {"app": "lidarr"}, "radarr-kids": {"app": "radarr", "mode": "protect"}}}
    c["instances"].update(inst)
    if prio is not None:
        c["sweep"] = {"library_priority": prio}
    return c


class Units(unittest.TestCase):
    def test_new_order(self):
        self.assertEqual(S.search_first_new(cfg(), "sonarr", "first"), ({"sonarr": 1}, True))
        self.assertEqual(S.search_first_new(cfg({"radarr": 1}), "sonarr", "first"), ({"radarr": 1, "sonarr": 2}, True))
        self.assertEqual(S.search_first_new(cfg({"sonarr": 2, "radarr": 1}), "sonarr", "first"),
                         ({"sonarr": 2, "radarr": 1}, False))                    # already first: nothing changes
        self.assertEqual(S.search_first_new(cfg({"sonarr": 1, "radarr": 1}), "sonarr", "first"),
                         ({"sonarr": 2, "radarr": 1}, True))                     # a tie: one above it
        self.assertEqual(S.search_first_new(cfg({"sonarr": 1}), "sonarr", "unfirst"), (None, True))
        self.assertEqual(S.search_first_new(cfg({"sonarr": 1, "radarr": 3}), "sonarr", "unfirst"),
                         ({"radarr": 3}, True))
        self.assertEqual(S.search_first_new(cfg({"radarr": 3}), "sonarr", "unfirst"), ({"radarr": 3}, False))
        self.assertEqual(S.search_first_new(cfg({"_note": "x"}), "sonarr", "first"), ({"_note": "x", "sonarr": 1}, True))

    def test_refusals(self):
        for lib in ("nope", "lidarr", "radarr-kids", ""):           # not in the config, not searched, protected
            with self.subTest(lib=lib):
                with self.assertRaisesRegex(ValueError, "isn't one of your libraries"):
                    S.search_first_new(cfg(), lib, "first")
        # a protected library the sweep may search (sweep.protected_libraries) is offered
        c = cfg()
        c["sweep"] = {"protected_libraries": ["radarr-kids"]}
        self.assertEqual(S.search_first_new(c, "radarr-kids", "first"), ({"radarr-kids": 1}, True))
        with self.assertRaisesRegex(ValueError, "already at 9"):
            S.search_first_new(cfg({"radarr": 9}), "sonarr", "first")
        with self.assertRaisesRegex(ValueError, "Fix it by hand"):
            S.search_first_new(cfg(["radarr"]), "sonarr", "first")
        with self.assertRaises(ValueError):
            S.search_first_new(cfg(), "sonarr", "on")

    def test_section_and_confirm(self):
        S.PAGE_AUTH_FN = lambda: "password"
        self.addCleanup(lambda: setattr(S, "PAGE_AUTH_FN", lambda: None))
        h = S.search_first_html(cfg({"sonarr": 1}))
        self.assertIn("<section id=searched-first><h2>Searched first</h2>", h)
        self.assertIn("the others wait until it has nothing left there", h)              # 1.3.0 (F6-5), said in both places
        self.assertIn("The other libraries wait in a kind until this one has nothing left", S.SWEEP_FIRST_WORDS)
        self.assertIn("<p>Now: sonarr, then every other library.</p>", h)
        seen = S.search_first_seen(cfg({"sonarr": 1}))
        self.assertRegex(seen, S.SEARCH_FIRST_SEEN_RX)
        self.assertIn(f"action='{S.SEARCH_FIRST_POST}'><input type=hidden name='lib' value='radarr'><input "
                      f"type=hidden name='do' value='first'><input type=hidden name='seen' value='{seen}'>", h)
        self.assertIn(">Search this library first…</button>", h)
        self.assertIn(">Stop searching first…</button>", h)
        self.assertNotIn("lidarr", h)
        # a Read only library has no row and no button; live review (library-22) names it under the table
        self.assertNotIn("value='radarr-kids'", h)
        self.assertIn("so they aren't listed: radarr-kids.", h)
        self.assertEqual(S.search_first_html({"instances": {}}), "")
        c = S.search_first_confirm(cfg({"sonarr": 1}), "radarr", "first", seen)
        self.assertIn("Search radarr first?", c)
        self.assertIn("sonarr, then every other library → <b>radarr, then sonarr, then every other library</b>", c)
        self.assertIn("dlg-info", c)
        self.assertNotIn("name=understood", c)                 # a plain confirm: no tick box, not a writer switch
        self.assertIn("sweep.library_priority", c)
        c = S.search_first_confirm(cfg({"sonarr": 1}), "sonarr", "first", seen)
        self.assertIn("Nothing changes", c)
        self.assertNotIn("<button", c)
        # the fingerprint follows the value only
        self.assertNotEqual(S.search_first_seen(cfg({"sonarr": 1})), S.search_first_seen(cfg({"sonarr": 2})))
        self.assertEqual(S.search_first_seen(cfg()), S.search_first_seen({"sweep": {}}))

    def test_not_a_writer_switch_nor_a_script_post(self):
        self.assertNotIn(S.SEARCH_FIRST_POST, S.JS_POSTS)
        with open(os.path.join(os.path.dirname(HERE), "AGENTS.md"), encoding="utf-8") as fh:
            src = fh.read()
        self.assertNotIn("library_priority", src.split("## Refusals")[0])       # not in the writer-switch list
        with open(os.path.join(os.path.dirname(HERE), "docs", "write-gates.md"), encoding="utf-8") as fh:
            gates = fh.read()
        self.assertIn(S.SEARCH_FIRST_POST, gates)


class Http(D.HttpBase):
    def setUp(self):
        super().setUp()
        self.start()
        self.origin = dict(self.origin, **ST.Page.set_password(self))       # it needs a login (1.1.6)
        self.addCleanup(lambda: setattr(S, "PAGE_AUTH_FN", lambda: None))

    html = ST.Page.html

    def saved(self):
        with open(self.svc.config_path, encoding="utf-8") as fh:
            return json.load(fh)

    def libs(self):
        return S.sweep_first_libraries(self.svc.cfg)

    def test_confirm_then_save_only_that_key(self):
        libs = self.libs()
        self.assertTrue(libs)
        lib = libs[0]
        before = self.saved()
        page = self.req("GET", "/search", self.html())[1].decode()
        self.assertIn("id=searched-first", page)
        seen = re.search(r"name='lib' value='" + re.escape(lib) + r"'><input type=hidden name='do' value='first'>"
                         r"<input type=hidden name='seen' value='([0-9a-f]{16})'>", page).group(1)
        form = {"lib": lib, "do": "first", "seen": seen}
        code, body, _ = self.req("POST", S.SEARCH_FIRST_POST, self.html(), form)
        self.assertEqual(code, 200, body[:300])
        self.assertIn(f"Search {lib} first?", body.decode())
        self.assertEqual(self.saved(), before)                                   # the confirm writes nothing
        backups = os.path.join(self.svc.state_dir, "config-backups")
        n_before = len(glob.glob(os.path.join(backups, "*")))
        code, _, h = self.req("POST", S.SEARCH_FIRST_POST, self.html(), dict(form, confirmed="1"))
        self.assertEqual(code, 303)
        self.assertTrue(h["Location"].startswith("/search?msg="), h["Location"])
        self.assertTrue(h["Location"].endswith("#searched-first"))
        after = self.saved()
        self.assertEqual(after["sweep"]["library_priority"], {lib: 1})
        after["sweep"].pop("library_priority")
        if not after["sweep"] and "sweep" not in before:
            after.pop("sweep")
        self.assertEqual(after, before)                                          # nothing else changed
        self.assertEqual(len(glob.glob(os.path.join(backups, "*"))), n_before + 1)   # the old file kept
        rows = []
        for p in glob.glob(os.path.join(self.svc.state_dir, "journals", "page-config-*.jsonl")):
            with open(p, encoding="utf-8") as fh:
                rows += [json.loads(x) for x in fh]
        self.assertEqual([r["phase"] for r in rows], ["attempt", "ok"])
        self.assertEqual(rows[0]["path"], "sweep.library_priority")
        self.assertEqual(rows[0]["body"], {lib: 1})
        # the same press again: the page it came from is out of date now, refused in words
        code, _, h = self.req("POST", S.SEARCH_FIRST_POST, self.html(), dict(form, confirmed="1"))
        self.assertEqual(code, 303)
        self.assertIn("error=", h["Location"])
        self.assertIn("order changed", self.svc.flash[re.search(r"error=([^&#]+)", h["Location"]).group(1)])
        # take it out again: the key goes
        seen2 = S.search_first_seen(self.svc.cfg)
        code, _, h = self.req("POST", S.SEARCH_FIRST_POST, self.html(),
                              {"lib": lib, "do": "unfirst", "seen": seen2, "confirmed": "1"})
        self.assertEqual(code, 303)
        self.assertNotIn("library_priority", self.saved().get("sweep") or {})

    def test_refusals(self):
        lib = self.libs()[0]
        seen = S.search_first_seen(self.svc.cfg)
        before = self.saved()
        ok = {"lib": lib, "do": "first", "seen": seen, "confirmed": "1"}
        # cross-origin: refused before anything is read, a bearer token too (it is for Run now and Stop only)
        self.assertEqual(self.req("POST", S.SEARCH_FIRST_POST, {"Accept": "text/html"}, ok)[0], 403)
        with mock.patch.object(S.Handler, "_bearer_ok", lambda self: True):
            self.assertEqual(self.req("POST", S.SEARCH_FIRST_POST, {"Accept": "text/html"}, ok)[0], 403)
        for bad in (dict(ok, lib="no-such-library"), dict(ok, lib="../x"), dict(ok, do="on"),
                    dict(ok, seen="zz"), dict(ok, extra="1"), dict(ok, back="https://elsewhere.invalid/")):
            with self.subTest(bad=bad):
                code, body, _ = self.req("POST", S.SEARCH_FIRST_POST, self.origin, bad)
                self.assertEqual(code, 400, body)
        self.assertEqual(self.saved(), before)
        self.assertFalse(glob.glob(os.path.join(self.svc.state_dir, "journals", "page-config-*.jsonl")))


if __name__ == "__main__":
    unittest.main()
