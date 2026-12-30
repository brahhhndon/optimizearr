"""The confirm pages as the page serves them: each family of confirm (an act button, a torrent-client button, an Apps
fix button, the bulk rename) is requested over HTTP and its three fixed lines are looked for in the served HTML, in
render_confirm's own markup. A caller that stopped handing its does / keeps / undo on would lose the line here.
(Other tests read a confirm through confirm_flat, which does not go through the page.)
Offline. Run: python3 -m unittest discover -s tests -v"""
import os
import re
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.dirname(HERE))
import _testenv  # noqa: E402,F401  each test starts clean (tests/_testenv.py)
import arrtool  # noqa: E402
import service as S  # noqa: E402
import test_page_routes as PR  # noqa: E402

H1 = "a" * 40
ROWS = {"rows": [{"ok": True, "hash": H1, "id": "0123456789abcdef", "name": "Some.Movie.2020", "category": "radarr", "tracker": "t.example",
                  "size": 3e9}], "cap": 25, "quarantine": False, "expire_days": 30}


class Served(PR.Base):
    def setUp(self):
        super().setUp()
        self.svc.cfg["instances"] = {"radarr": {"app": "radarr", "mode": "tiered", "ladder": "standard"}}
        self.svc.act_preview = lambda f, force_preview=False: (self.preview, 0)
        self.preview = None
        self.svc.cfg["qbit"] = {"url": "http://127.0.0.1:1"}
        self.svc.cfg["qbit_writes"] = {"enabled": True}
        self.svc.cfg["quarantine"] = {"enabled": True, "cleanup_enabled": True}

    def served(self, path, form):
        code, body, h = self.post(path, form)
        self.assertEqual(code, 200, f"{form}: {self.flash(h) if code == 303 else ''}")
        html = body.decode()
        self.assertIn("class='dlg ", html.replace('"', "'"))
        return html

    def assert_three_lines(self, html, what):
        for slot in ("does", "keeps", "undo"):
            m = re.search(rf"<p class=dlg-{slot}><b>[^<]+</b> (.+?)</p>", html, re.S)
            self.assertTrue(m and S._html_words(m.group(1)).strip(), f"{what}: the served page has no {slot} line")

    def test_an_act_button_confirm_has_its_three_lines(self):
        for form, preview in (({"do": "monitor", "instance": "radarr", "title": "Heat", "item": "7"}, None),
                              ({"do": "unmonitor", "instance": "radarr", "title": "Heat", "item": "7"}, None),
                              ({"do": "queue-remove", "instance": "radarr", "title": "Heat", "item": "7", "release": "Heat.1995", "queue": "9"},
                               None)):
            with self.subTest(form["do"]):
                self.preview = preview
                if form["do"] == "queue-remove":
                    self.svc.queue_row_context = lambda i, q: {}
                    self.svc.queue_protocol = lambda i, q: "torrent"
                html = self.served(S.ACT_POST, form)
                self.assert_three_lines(html, form["do"])

    def test_a_delete_confirm_says_its_undo_in_its_own_slot(self):
        self.svc.delete_file_preview = lambda f: {"recycle": ""}
        html = self.served(S.ACT_POST, {"do": "delete-file", "instance": "radarr", "title": "Heat", "item": "7", "path": "/m/h.mkv", "file": "3", "fname": "h.mkv", "after": "search"})
        self.assert_three_lines(html, "delete-file")
        self.assertIn("class=dlg-undo", html)

    def test_a_replace_that_would_miss_an_episode_shows_no_confirm(self):
        self.svc.delete_file_preview = lambda f: {"recycle": "/bin", "refused": "Sonarr didn't say which episodes."}
        form = {"do": "delete-file", "instance": "radarr", "title": "Heat", "item": "7", "path": "/m/h.mkv", "file": "3", "fname": "h.mkv"}
        for after in ("search", "unmonitor"):             # Delete this copy…: the only copy, or another library's file
            code, body, h = self.post(S.ACT_POST, dict(form, after=after))
            said = self.flash(h) if code == 303 else body.decode()
            self.assertNotIn("name=confirmed", said)
            self.assertIn("say which episodes", said)
            self.assertIn("Nothing was deleted", said)

    def test_a_queue_button_takes_every_id_the_arrs_give(self):
        """A1: a queue id is any number under 2^31 (10 digits are normal)"""
        self.svc.queue_row_context = lambda i, q: {}
        self.svc.queue_protocol = lambda i, q: "torrent"
        for do in ("queue-remove", "queue-keep", "force-import", "queue-grab"):
            form = {"do": do, "instance": "radarr", "title": "Heat", "item": "7"}
            for q in ("1", "171788160", "1572910402", "2147483647"):
                with self.subTest(do, q=q):
                    args, _ = self.svc.act_args(dict(form, queue=q))
                    self.assertIn(f"--queue={q}", args)
            for q in ("2147483648", "9999999999", "12345678901", "", "-1", "1x", "1\n", "\u0662", "1572910402 "):
                with self.subTest(do, q=q), self.assertRaises(ValueError) as cm:
                    self.svc.act_args(dict(form, queue=q))
                self.assertEqual(str(cm.exception), "This download's id can't be read. Reload Queue and try again.")
        html = self.served(S.ACT_POST, {"do": "queue-remove", "instance": "radarr", "title": "Heat", "item": "7",
                                        "release": "Heat.1995", "queue": "1572910402"})
        self.assertIn("1572910402", html)

    def test_a_torrent_client_confirm_has_its_three_lines(self):
        for do, target in (("qbit-remove-done", H1), ("qbit-remove-unreg-files", H1), ("qbit-recheck", H1),
                           ("qbit-skip-files", H1), ("qbit-tag-obsolete", H1), ("qbit-mover-resume", "mover"),
                           ("qbit-space-resume", "space"), ("qbit-undo", "qb20261210101010abcd")):
            with self.subTest(do):
                self.preview = dict(ROWS, batch="qb20261210101010abcd")
                html = self.served(S.ACT_POST, {"do": do, "target": target})
                self.assert_three_lines(html, do)

    def test_a_quarantine_confirm_has_its_three_lines(self):
        for do, target in (("quarantine", "0123456789abcdef"), ("quarantine-undo", "qr20261210101010abcd"),
                           ("quarantine-expire", "0123456789abcdef")):
            with self.subTest(do):
                self.preview = dict(ROWS, batch="qr20261210101010abcd")
                html = self.served(S.ACT_POST, {"do": do, "target": target})
                self.assert_three_lines(html, do)

    def test_a_quarantine_is_amber_with_its_tick_and_a_delete_has_the_bin(self):
        """1.3.0 (X11-2): red with the bin is a file that goes; what can be moved back is amber"""
        self.preview = {"rows": [{"id": "0123456789abcdef", "ok": True, "src": "/m/one.mkv", "path": "/m/one.mkv"}], "cap": 25}
        for do, cls in (("quarantine", "dlg dlg-warn"), ("quarantine-expire", "dlg dlg-bad dlg-del")):
            html = self.served(S.ACT_POST, {"do": do, "target": "0123456789abcdef"})
            self.assertIn(f"<section class='{cls}'", html)
            self.assertIn("name=understood value=1 required", html)
        with self.assertRaisesRegex(ValueError, "tick"):          # the service still asks for the tick
            self.svc.act({"do": "quarantine", "target": "0123456789abcdef", "confirmed": "1"})

    def test_a_client_confirm_sends_only_what_it_says_it_does(self):
        """1.2.8 (151): a row shown as left alone isn't in the button's own list; with none left there is no button"""
        a, b = "a" * 40, "b" * 40
        for do in ("qbit-remove-done", "qbit-remove-unreg-files", "qbit-skip-files", "quarantine", "quarantine-expire"):
            key, n = ("id", 16) if do.startswith("quarantine") else ("hash", 40)
            ids = [a[:n], b[:n]]
            rows = [{key: ids[0], "ok": True, "name": "One", "src": "/m/one.mkv", "path": "/m/one.mkv"},
                    {key: ids[1], "ok": False, "why": "still seeding", "name": "Two", "src": "/m/two.mkv", "path": "/m/two.mkv"}]
            with self.subTest(do):
                self.preview = {"rows": rows, "cap": 25}
                html = self.served(S.ACT_POST, {"do": do, "target": ",".join(ids)})
                self.assertIn("still seeding", html)
                self.assertEqual(re.findall(r"name='target' value='([^']*)'", html), [ids[0]])
                self.preview = {"rows": rows[1:], "cap": 25}
                html = self.served(S.ACT_POST, {"do": do, "target": ids[1]})
                self.assertIn("still seeding", html)
                self.assertNotIn("name=confirmed", html)

    def test_an_apps_fix_confirm_has_its_three_lines(self):
        self.preview = [{"name": "Slow", "setting": "Enabled", "before": True, "after": False}]
        html = self.served(S.ACT_POST, {"do": "indexer-disable", "instance": "radarr", "target": "5"})
        self.assert_three_lines(html, "indexer-disable")

    def test_the_bulk_rename_confirm_has_its_three_lines(self):
        self.svc.bulk_rename_preview = lambda picks: (
            [(("radarr", 1, None), "Film", [{"file": 3, "old": "a.mkv", "new": "b.mkv"}])], [])
        html = self.served(S.BULK_RENAME_POST, [("sel", "radarr|1|")])
        self.assert_three_lines(html, "bulk rename")


if __name__ == "__main__":
    unittest.main()
