"""1.3.0 (C14-3, 171a): Radarr was rebuilt, so its numbers are other titles' now: the audit notices, and an old Undo, a skip and
a hidden row are held for that library. Nothing is cleared by itself. Offline. Run: python3 -m unittest tests.test_library_rebuilt"""
import contextlib
import io
import json
import os
import shutil
import sys
import tempfile
import time
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.dirname(HERE))
import _testenv  # noqa: E402,F401  each test starts clean (tests/_testenv.py)
import arrtool as T  # noqa: E402
import service as S  # noqa: E402
import test_adversarial as RV  # noqa: E402
import test_container as C  # noqa: E402

FILMS = [{"id": i, "title": f"Film {i}", "year": 2000 + i, "tmdbId": 100 + i} for i in range(1, 6)]
MOVED = [dict(m, id=i) for i, m in enumerate(reversed(FILMS), 1)]          # number 1 is Film 5 now, number 2 Film 4


class Noticed(unittest.TestCase):
    def setUp(self):
        self.model = type("M", (), {"state_dir": tempfile.mkdtemp(), "c": {"sweep": {}}, "tool_info": lambda _s: {}})()
        self.addCleanup(shutil.rmtree, self.model.state_dir, True)

    def note(self, items, n="radarr"):
        return T.note_library_ids(self.model, n, "radarr", items)

    def meta(self, d):
        T.write_json_atomic(os.path.join(self.model.state_dir, "sweep-meta.json"), d)

    def reb(self):
        return T.library_ids(self.model)["radarr"].get("rebuilt")

    def test_many_numbers_with_another_title_are_a_rebuild_and_few_are_not(self):
        self.assertEqual(self.note(FILMS), "")
        self.assertEqual(self.note(FILMS + [{"id": 9, "title": "New", "tmdbId": 9}]), "")      # an added title
        self.assertEqual(self.note([dict(FILMS[0], tmdbId=7), dict(FILMS[1], tmdbId=8)] + FILMS[2:]), "")     # two of five
        self.assertIsNone(self.reb())
        self.note(FILMS)
        self.assertEqual(self.note([]), "")                          # an empty answer says nothing about the numbers
        self.assertEqual(len(T.library_ids(self.model)["radarr"]["ids"]), 6)
        self.assertIn("radarr looks rebuilt", self.note(MOVED))
        at = self.reb()["at"]
        self.assertEqual((self.reb()["moved"], self.reb()["of"]), (4, 5))
        self.note(MOVED)
        self.assertEqual(self.reb()["at"], at)                       # said once: the next audit finds nothing new

    def rows(self):
        return [{"instance": "radarr", "app": "radarr", "id": m["id"], "season": "", "title": m["title"], "lane": "cutoff"}
                for m in MOVED]

    def skipped(self, meta):
        rows = self.rows()
        T.mark_rebuilt(self.model, rows)
        sw = {"recheck_days": 30}
        plan = [r["title"] for r in rows if "skipped" in T.plan_skip(r, meta, {}, None, (), sw, time.time())]
        self.assertEqual(plan, [r["title"] for r in rows if T.owner_skips(meta, r)])
        return plan

    def test_a_skip_holds_its_own_title_and_the_one_that_has_its_number(self):
        far = time.time() + 86400 * 30
        meta = {"radarr:1:": {"next": far, "manual": "30", "ext": 101}, "radarr:2:": {"next": far, "streak": 3}}
        self.meta(meta)
        self.note(FILMS)
        self.assertEqual(self.skipped(meta), ["Film 5"])             # before the audit: by its number only
        self.note(MOVED)
        self.assertEqual(self.reb()["skips"], {"radarr:1:": {"ext": 101, "id": 5, "title": "Film 1 (2001)", "now": "Film 5 (2005)"}})
        self.assertEqual(self.skipped(meta), ["Film 5", "Film 1"])
        meta["radarr:1:"]["ext"] = 105                               # skipped again since: it is for Film 5
        self.assertEqual(self.skipped(meta), ["Film 5"])
        self.assertEqual(self.skipped({}), [])                       # Stop skipping ends both

    def test_a_skip_names_the_title_it_is_for(self):
        self.note(FILMS)
        with contextlib.redirect_stdout(io.StringIO()):
            T.sweep_snooze(self.model, "radarr", "radarr", 2, None, "30", "Film 2", os.path.join(self.model.state_dir, "a.jsonl"))
        with open(os.path.join(self.model.state_dir, "sweep-meta.json")) as fh:
            meta = json.load(fh)
        self.assertEqual(meta["radarr:2:"]["ext"], 102)
        T.note_library_ids(self.model, "tv", "sonarr", [{"id": 4, "title": "Show", "tvdbId": 44}])
        T.sweep_snooze_series(self.model, "tv", "sonarr", 4, "30", "Show", os.path.join(self.model.state_dir, "a.jsonl"))
        with open(os.path.join(self.model.state_dir, "sweep-meta.json")) as fh:
            self.assertEqual(json.load(fh)["tv:4:*"]["ext"], 44)

    def test_where_the_holds_are_used(self):
        """every Undo of labels leaves the older lines out, the search marks its rows, the button brings the numbers"""
        src = _testenv.arrtool_source()
        self.assertEqual(src.count("rows = before_rebuild(model, undo_journal(args."), 4)
        self.assertEqual(src.count("return low_label_undo(model, args, "), 2)          # 1.3.1: two of the undos share one of the four
        self.assertIn("        rows = before_rebuild(model, rows)\n        if not is_run(rows):", src)      # legacy-relabel's, which says it
        self.assertRegex(src, r"\n    mark_rebuilt\(model, rows\)\n    for n in \{r\[.instance.\] for r in rows\}:")
        self.assertIn('set_monitored(cli, app, args.item, do == "monitor", args.season, n, label, model)', src)

    def test_an_older_undo_is_held(self):
        rows = [{"instance": "radarr", "at": "2026-12-01T10:00:00"}, {"instance": "sonarr", "at": "2026-12-01T10:00:00"},
                {"instance": "radarr", "at": "2999-01-01T00:00:00"}]
        self.note(FILMS)
        self.assertEqual(T.before_rebuild(self.model, rows), rows)
        self.note(MOVED)
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            self.assertEqual(T.before_rebuild(self.model, rows), rows[1:])
        self.assertIn("radarr: 1 line(s) of this journal are left alone: they are from before radarr was rebuilt", out.getvalue())

    def test_monitor_by_an_old_number_changes_nothing(self):
        sent = []
        cli = type("Cli", (), {"get": lambda _s, _p: dict(MOVED[0], monitored=True), "put": lambda _s, p, b: sent.append(p)})()

        def press(label):
            return T.set_monitored(cli, "radarr", 1, False, None, "radarr", label, self.model)
        self.assertIn("Film 5", press("Film 1"))                     # no audit yet: as before, the answer names it
        self.note(FILMS)
        for moved in (FILMS, MOVED):                                 # before and after the audit noticed
            self.note(moved)
            with self.assertRaises(T.Abort) as e:
                press("Film 1")
            self.assertIn("Nothing was changed: number 1 in radarr is Film 5 now, not Film 1", str(e.exception))
        press("Film 5")
        self.assertEqual(len(sent), 2)


class Audit(RV.Base):
    def test_the_audit_keeps_the_numbers_and_says_a_rebuild(self):
        for i, m in enumerate(self.radarr.items):
            m["tmdbId"] = 500 + i
        for i in range(4):
            self.radarr.items.append(dict(self.radarr.items[0], id=900 + i, title=f"Extra {i}", tmdbId=600 + i))
        rc, out = self.run_cmd(T.cmd_audit)
        self.assertEqual((rc, "looks rebuilt" in out), (0, False), out)
        ids = T.library_ids(self.model)["radarr"]["ids"]
        self.assertEqual(ids["901"], 601)
        for m in self.radarr.items:
            m["tmdbId"] += 1000
        writes = len(self.radarr.writes)
        self.run_cmd(T.cmd_audit)
        self.assertTrue(T.library_ids(self.model)["radarr"]["rebuilt"]["at"])
        self.assertEqual(len(self.radarr.writes), writes)


class Page(C.ServiceBase):
    def rebuilt(self, at="2026-12-01T10:00:00", **kw):
        v = {"app": "radarr", "ids": {"1": 105, "5": 101}, "rebuilt": {"at": at, "moved": 4, "of": 5, "skips": {
            "radarr:1:": {"ext": 101, "id": 5, "title": "Film 1 (2001)", "now": "Film 5 (2005)"}}}}
        self.wj("library-ids.json", {"instances": {"radarr": v}})

    def wj(self, name, d):
        os.makedirs(self.cfg["state_dir"], exist_ok=True)
        with open(os.path.join(self.cfg["state_dir"], name), "w") as fh:
            json.dump(d, fh)

    def row(self, svc):
        return next((i for i in svc.fix_items() if ":rebuilt:" in i["id"]), None)

    def test_one_row_that_carries_the_skips_over(self):
        svc = self.service(jobs={})
        self.wj("library-ids.json", {"instances": {"radarr": {"app": "radarr", "ids": {"1": 101}}}})
        self.assertIsNone(self.row(svc))
        far = time.time() + 86400 * 30
        self.rebuilt()
        self.wj("sweep-meta.json", {"radarr:1:": {"next": far, "manual": "30", "ext": 101}})
        it = self.row(svc)
        self.assertIn("radarr looks rebuilt: 4 of 5 numbers belong to another title now", it["what"])
        self.assertEqual([(a["do"], a["item"], a.get("days")) for a in it["acts"]], [("snooze", "5", "30")])
        self.assertIn("skipped as number 1, which is Film 5 (2005) now", it["files"][0]["note"])
        self.wj("sweep-meta.json", {"radarr:1:": {"next": far, "manual": "30", "ext": 101},
                                    "radarr:5:": {"next": far, "manual": "30", "ext": 101}})
        self.assertEqual([(a["do"], a["item"]) for a in self.row(svc)["acts"]], [("unsnooze", "1")])
        self.assertIn("Stop skipping number 1", S.render_fix(svc.fix_items()))
        self.wj("sweep-meta.json", {"radarr:5:": {"next": far, "manual": "30", "ext": 101}})
        self.assertNotIn("acts", self.row(svc))
        svc.ignore_fix(it["id"], "forever")
        self.assertTrue(self.row(svc)["ignored"])                    # hidden once read; another rebuild is another row

    def test_a_row_hidden_by_its_number_shows_again_until_hidden_again(self):
        svc = self.service(jobs={})
        self.wj("search-report.json", {"give_up": [{"key": "radarr:1:", "streak": 6, "near": [["too small", 3]]}]})
        hid = next(i["id"] for i in svc.fix_items() if i["area"] == "search")

        def look(s):
            return next(i for i in s.fix_items() if i["id"] == hid)
        svc.ignore_fix(hid, "forever")
        svc.ignore_fix("dict:-:Group 7", "forever")
        self.assertTrue(look(svc)["ignored"])
        self.rebuilt()
        svc.fix_items()
        self.assertFalse(look(svc)["ignored"])
        self.assertIn("You hid this row before radarr was rebuilt", " ".join(look(svc)["why"]))
        self.assertIn("dict:-:Group 7", svc.ignored)
        self.assertIn(hid, svc.ignored)                              # held, not cleared
        again = self.service(jobs={})                                # and a restart remembers it
        self.assertFalse(look(again)["ignored"])
        again.ignore_fix(hid, "forever")
        self.assertTrue(look(again)["ignored"])


if __name__ == "__main__":
    unittest.main()
