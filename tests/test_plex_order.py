"""Plex's last plays put titles played lately first in the upgrade search when no Tautulli is set up (1.3.0, M7-5;
docs/integrations.md): the order only, kept 6 hours. Made-up names."""
import ast, os, shutil, sys, tempfile, types, unittest
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)
sys.path.insert(0, ROOT)
import _testenv  # noqa: E402,F401
import arrtool as T  # noqa: E402
import service as S  # noqa: E402

NOW = 1_800_000_000
DAY = 86400


class PlexOrder(unittest.TestCase):
    def setUp(self):
        d = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, d, True)
        self.conf = {"url": "http://plex:1"}
        self.model = types.SimpleNamespace(c={"plex": self.conf}, state_dir=d)
        self.libs = [{"key": "1", "type": "movie", "title": "Movies"}, {"key": "2", "type": "show", "title": "Shows"},
                     {"key": "3", "type": "artist", "title": "Music"}]
        self.items = {"1": [{"title": "Made Up One", "year": 2001, "lastViewedAt": NOW - 3 * DAY},
                            {"title": "Made Up Two", "year": 2002, "lastViewedAt": NOW - 200 * DAY},
                            {"title": "Made Up Old", "year": 2003, "lastViewedAt": NOW - 500 * DAY},
                            {"title": "Made Up After", "year": 2004, "lastViewedAt": NOW}],
                      "2": [{"title": "Made Up Show", "lastViewedAt": NOW - DAY}, {"title": "Never"}]}
        self.asked, me = [], self

        class Plex:
            def __init__(self, conf):
                if me.items is None:
                    raise T.Abort("environment variable PLEX_TOKEN (the Plex token) is not set")

            def get(self, path, **kw):
                return {"Directory": me.libs}

            def paged(self, path, **kw):
                me.asked.append((path, kw))
                if isinstance(me.items, Exception):
                    raise me.items
                return iter(me.items[path.split("/")[3]])
        p = mock.patch.object(T, "PlexClient", Plex)
        p.start()
        self.addCleanup(p.stop)
        p = mock.patch("builtins.print")
        self.said = p.start()
        self.addCleanup(p.stop)

    def test_the_last_plays(self):
        k = T._watch_key
        self.assertEqual(T.watch_data(self.model, NOW), {k("movie", "Made Up One", 2001): NOW - 3 * DAY,
                                                         k("movie", "Made Up Two", 2002): NOW - 200 * DAY,
                                                         k("show", "Made Up Show"): NOW - DAY})          # the read ended at a year ago
        self.assertEqual(self.asked, [("/library/sections/1/all", {"type": 1, "sort": "lastViewedAt:desc"}),
                                      ("/library/sections/2/all", {"type": 2, "sort": "lastViewedAt:desc"})])
        with open(T.state_path(self.model, "plex-watch.json")) as fh:
            self.assertNotIn("Made Up", fh.read())                                                        # no title is kept
        T.watch_data(self.model, NOW + 5 * 3600)
        self.assertEqual(len(self.asked), 2)
        T.watch_data(self.model, NOW + 7 * 3600)
        self.assertEqual(len(self.asked), 4)

    def test_the_order(self):
        rows = [{"app": "radarr", "title": t, "year": y} for t, y in (("Never", 1999), ("Made Up Two", 2002), ("Made Up One", 2001))]
        self.assertEqual([r["title"] for r in T.watch_order(rows, T.watch_data(self.model, NOW), 90, NOW)],
                         ["Made Up One", "Made Up Two", "Never"])

    def test_only_the_chosen_libraries(self):
        self.conf["sections"] = ["Shows"]
        self.assertEqual(len(T.watch_data(self.model, NOW)), 1)

    def test_with_tautulli_or_turned_off_plex_isnt_asked(self):
        self.model.c["tautulli"] = {"url": "http://t"}
        for last in ({}, None):
            with mock.patch.object(T, "_tautulli_watch_last", lambda *a: last):
                T.watch_data(self.model, NOW)
        del self.model.c["tautulli"]
        self.conf["watch_history"] = False
        self.assertIsNone(T.watch_data(self.model, NOW))
        self.assertEqual(self.asked, [])

    def test_a_plex_that_doesnt_answer_changes_nothing(self):
        for bad in (RuntimeError("down"), T.PlexNoAnswer("down"), None, {"1": [3], "2": []}, {}):
            with self.subTest(bad):
                self.items = bad
                self.assertIsNone(T.watch_data(self.model, NOW))
                self.assertIn("Plex not read", str(self.said.call_args))
        self.assertFalse(os.path.exists(T.state_path(self.model, "plex-watch.json")))

    def test_nothing_else_reads_it(self):
        """never for Leaving Soon, storage ideas or a delete: only watch_data asks, and only the search's two plans ask that"""
        uses = {"_plex_watch_last": set(), "plex_last_plays": set(), "watch_data": set()}
        for f in sorted(os.listdir(os.path.join(ROOT, "arrtool_parts"))):
            if f.endswith(".py"):
                with open(os.path.join(ROOT, "arrtool_parts", f), encoding="utf-8") as fh:
                    tree = ast.parse(fh.read())
                for fn in [x for x in tree.body if isinstance(x, ast.FunctionDef)]:
                    for x in ast.walk(fn):
                        if isinstance(x, ast.Name) and x.id in uses:
                            uses[x.id].add(fn.name)
        self.assertEqual(uses["_plex_watch_last"], {"watch_data"})
        self.assertEqual(uses["plex_last_plays"], {"_plex_watch_last"})
        self.assertEqual(uses["watch_data"], {"missing_again", "sweep_plan"})

    def test_the_page_says_what_tautulli_does(self):
        self.assertIn("searches titles played lately first", S.KEY_USED_BY["tautulli"][0])


if __name__ == "__main__":
    unittest.main()
