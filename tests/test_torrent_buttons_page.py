"""The page: the torrent buttons and jobs as the page says them once Transmission, Deluge and rTorrent have
writes too. Confirm pages name the client the rows are in (a client column when it isn't only qBittorrent); a
client's turn-on confirm lists only the jobs that client can do; the cards' line and the wizard drop "(read only)";
the Schedule and Roll back danger confirms, job notes and To fix say "the torrent client(s)"; Deluge's short stock
password is explained; To fix says why another client's rows have no button; the switch confirm points at the
config's qbit_writes block; an scgi:// rTorrent card asks for no secret. Offline; made-up names only.
Run: python3 -m unittest tests.test_torrent_buttons_page -v"""
import os, re, sys, unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, ROOT)
sys.path.insert(0, HERE)
import _testenv  # noqa: E402,F401  each test starts clean (tests/_testenv.py)
import arrtool as T  # noqa: E402
import service as S  # noqa: E402
import test_decisions as D  # noqa: E402
from test_relabel_ack_gates import write_report  # noqa: E402

H1, H2, H3 = "a1" * 20, "b2" * 20, "c3" * 20


def text(html):
    return re.sub(r"<[^>]+>", " ", html)


class ConfirmNamesTheClient(unittest.TestCase):          # 4-1
    def test_only_the_files_that_go_are_counted(self):       # R4-3
        rows = [{"ok": True, "hash": h, "name": "x", "client": "deluge", "delete_files": h == H1,
                 "why": "" if h == H1 else "torrent only, files kept: made up reason"} for h in (H1, H2, H3)]
        do = {"do": "qbit-remove-done-files"}
        for q, head, label in ((False, "and delete the files of 1?", "Remove 3 torrents, delete the files of 1"),
                               (True, "and move the files of 1 to the quarantine?",
                                "Remove 3 torrents, the files of 1 to quarantine")):
            p = {"rows": rows, "quarantine": q}
            h = S.confirm_flat(S.client_confirm_text(do, p))
            self.assertIn("Remove 3 torrents from Deluge " + head, h)
            self.assertIn("removed, files kept (made up reason)", h)
            self.assertIn("<div class=tresult><table>", h)
            self.assertNotIn("torrent only, files kept", h)
            self.assertEqual(S.client_button_label(do["do"], p), label)
        none = {"rows": rows[1:]}
        h = S.confirm_flat(S.client_confirm_text(do, none))
        self.assertIn("Remove 2 torrents from Deluge and keep their files?", h)
        self.assertNotIn("deleted for good", h)
        self.assertEqual(S.client_button_label(do["do"], none), "Remove 2 torrents, keep the files")

    def test_deluge_row_says_deluge_and_two_clients_have_a_column(self):
        p = {"rows": [{"ok": True, "hash": H1, "name": "Some.Movie.2020", "client": "deluge", "delete_files": True}]}
        h = S.confirm_flat(S.client_confirm_text({"do": "qbit-remove-done-files"}, p))
        self.assertNotIn("qBittorrent", h)
        self.assertIn("Remove 1 torrent from Deluge and delete its files?", h)
        self.assertIn("Deluge removes them from the disk", h)
        self.assertNotIn("<th>client</th>", h)          # the heading names it
        p["rows"].append(dict(p["rows"][0], hash=H2, client="qbit"))
        h = S.confirm_flat(S.client_confirm_text({"do": "qbit-remove-done-files"}, p))
        self.assertIn("<th>client</th>", h)
        self.assertIn("<td>Deluge</td>", h)

    def test_rtorrent_quarantine_and_each_intro(self):
        rows = [{"ok": True, "hash": H1, "name": "x", "client": "rtorrent", "delete_files": True}]
        h = S.confirm_flat(S.client_confirm_text({"do": "qbit-remove-done-files"}, {"rows": rows, "quarantine": True}))
        self.assertNotIn("qBittorrent", h)
        self.assertIn("rTorrent removes the torrent only", h)
        self.assertIn("add it to rTorrent again by hand", h)
        for do in ("qbit-remove-done", "qbit-skip-files", "qbit-tag-tracker", "qbit-unlimit-seed",
                   "qbit-mover-resume", "qbit-space-resume", "qbit-recheck"):
            with self.subTest(do=do):
                h = S.confirm_flat(S.client_confirm_text({"do": do}, {"rows": [dict(rows[0], client="transmission")]}))
                self.assertNotIn("qBittorrent", h)
                self.assertIn("Transmission", h)

    def test_mixed_rows_name_both_and_qbit_alone_stays_as_it_was(self):
        rows = [{"ok": True, "hash": H1, "name": "x", "client": "deluge"}, {"ok": True, "hash": H2, "name": "y"}]
        h = S.confirm_flat(S.client_confirm_text({"do": "qbit-remove-done"}, {"rows": rows}))
        self.assertIn("Remove 2 finished torrents from qBittorrent and Deluge?", h)
        self.assertIn("The torrent client forgets each torrent", h)
        self.assertIn("<td>qBittorrent</td>", h)
        h = S.confirm_flat(S.client_confirm_text({"do": "qbit-remove-done"}, {"rows": rows[1:]}))
        self.assertIn("Remove 1 finished torrent from qBittorrent?", h)
        self.assertNotIn("<th>client</th>", h)


class SwitchConfirmJobs(unittest.TestCase):              # 4-2, 4-7
    def cfg(self, **jobs):
        return {"qbit": {"url": "http://q:8080"}, "deluge": {"url": "http://d:8112"},
                "transmission": {"url": "http://t:9091"}, "rtorrent": {"url": "scgi://r:5000"},
                "qbit_writes": {"category_moves": {"enabled": True}},
                "service": {"jobs": {n: {"enabled": True, "apply": True} for n in jobs}}}

    def bad(self, h):
        m = re.search(r"<p class=bad>(.*?)</p>", h)
        return m.group(1) if m else ""

    def test_only_jobs_the_client_can_do(self):
        c = self.cfg(**{"qbit-tag": 1, "qbit-signals": 1, "qbit-category": 1})
        for kind in ("deluge", "rtorrent"):
            with self.subTest(kind=kind):
                b = self.bad(S.writer_switch_confirm_text(f"{kind}.writes", "on", c))
                self.assertNotIn("Tag torrents by tracker", b)
                self.assertNotIn("Tag dead and unlinked torrents", b)
                self.assertIn(S._e(S.job_label("qbit-category")[0]), b)
        b = self.bad(S.writer_switch_confirm_text("transmission.writes", "on", c))
        self.assertNotIn(S._e(S.job_label("qbit-category")[0]), b)
        self.assertIn("Tag torrents by tracker", b)
        b = self.bad(S.writer_switch_confirm_text("qbit_writes.enabled", "on", c))
        for n in ("qbit-tag", "qbit-signals", "qbit-category"):
            self.assertIn(S._e(S.job_label(n)[0]), b)
        # nothing to list: no red line at all
        c = self.cfg(**{"qbit-tag": 1})
        self.assertNotIn("class=bad", S.writer_switch_confirm_text("deluge.writes", "on", c))

    def test_policy_is_the_config_files_block(self):
        h = S.writer_switch_confirm_text("deluge.writes", "on", self.cfg())
        self.assertNotIn("qBittorrent's policy", h)
        self.assertIn("<code>qbit_writes</code> block of the config file", h)
        h = S.writer_switch_confirm_text("qbit_writes.enabled", "on", self.cfg())
        self.assertNotIn("The qBittorrent jobs", h)


class Wording(unittest.TestCase):                        # 4-3, 4-4
    def test_cards_and_wizard_line(self):
        for kind in ("transmission", "deluge", "rtorrent"):
            self.assertNotIn("Read only", S.INTEGRATION_WHAT[kind])
            self.assertIn("Torrents", S.INTEGRATION_WHAT[kind])
            card = S._integration_card(kind, {"url": "http://x:1", "writes": True}, None, None)
            self.assertNotIn("(Read only)", card)
        self.assertIn("torrent buttons (off until you turn them on)", S.INTEGRATION_GROUP_WHAT["Download clients"])

    def test_jobs_schedule_and_roll_back(self):
        for n in ("qbit-tag", "qbit-signals", "qbit-category", "space-pause", "mover-pause"):
            with self.subTest(n=n):
                self.assertNotIn("qBittorrent", S.JOB_NOTES[n])
                self.assertNotIn("qBittorrent", S.job_label(n)[1])
        self.assertNotIn("qBittorrent", S.job_label("torrent-audit")[1])
        for n in ("qbit-tag", "qbit-signals", "qbit-category"):
            self.assertNotIn("qBittorrent", S.SCHEDULE_WRITER_DOES[n])
        new = {"service": {"jobs": {n: {"enabled": True, "apply": True}
                                    for n in ("qbit-tag", "qbit-signals", "qbit-category")}}}
        old = {"service": {"jobs": {n: {"enabled": True} for n in ("qbit-tag", "qbit-signals", "qbit-category")}}}
        got = S.writers_turned_on(old, new)
        self.assertEqual(len(got), 3)
        for _k, _lbl, does in got:
            self.assertNotIn("qBittorrent", does)
            self.assertIn("torrent clients", does)
        self.assertIn('("torrents", "Torrent clients: torrents to tidy")', _testenv.service_source())
        self.assertNotIn("qBittorrent", S.render_writer_switch("queue_clean.remove_from_client", True, False))
        self.assertNotIn("qBittorrent", S.writer_switch_confirm_text("queue_clean.remove_from_client", "on", {}))


class DelugePassword(D.HttpBase):                        # 4-5
    def test_lead_says_it_and_the_guard_stays(self):
        lead = S.INTEGRATION_LEAD["deluge"]
        self.assertIn("8 characters or more", lead)
        self.assertIn("set a longer one in Deluge", lead)
        for kind in ("transmission", "rtorrent"):
            self.assertIn("8 characters or more", S.INTEGRATION_LEAD[kind])
        self.start()
        self.svc.cfg["deluge"] = {"url": "http://d:8112", "pass_env": "DELUGE_PASS"}
        with self.assertRaises(ValueError) as e:
            self.svc.save_key("DELUGE_PASS", "deluge")
        self.assertIn("8 characters or more", str(e.exception))
        self.assertIn("Set a longer password in the app", str(e.exception))
        self.svc.save_key("DELUGE_PASS", "a-longer-pass")       # 8 or more: saved as before


class ToFixOtherClient(D.HttpBase):                      # 4-6, and the signals row
    def test_rows_of_a_client_whose_switch_is_off_say_why(self):
        self.start()
        self.svc.cfg["qbit"] = {"url": "http://127.0.0.1:9"}
        self.svc.cfg["deluge"] = {"url": "http://127.0.0.1:9"}
        self.svc.cfg["qbit_writes"] = {"enabled": True}
        write_report(self.svc, "torrents", {"qbit_candidates": {
            "done_seeding": [{"hash": H1, "name": "Q.One", "files_ok": True},
                             {"hash": H2, "name": "D.One", "files_ok": True, "client": "deluge"},
                             {"hash": H3, "name": "D.Two", "files_ok": False, "client": "deluge"}],
            "unregistered": [{"hash": H3, "name": "D.Two", "client": "deluge", "message": "unregistered"}]}})
        rows = [x for x in self.svc.fix_items() if x["area"] == "torrents"]
        done = next(r for r in rows if r["id"] == "torrents:-:done")
        self.assertIn("No button for the Deluge torrents: Deluge's buttons are off", done["fix"])
        self.assertEqual([a["target"] for a in done["acts"]], [H1, H1])
        unreg = next(r for r in rows if r["id"] == f"torrents:-:unreg:{H3}")
        self.assertFalse(unreg.get("acts"))
        self.assertIn("Deluge's buttons are off", unreg["fix"])
        # with every client's buttons on, no such line
        self.svc.cfg["deluge"]["writes"] = True
        rows = [x for x in self.svc.fix_items() if x["area"] == "torrents"]
        self.assertFalse(any("No button for the" in r["fix"] for r in rows))

    def test_signals_row_names_no_config_file_switch(self):
        src = _testenv.service_source()
        self.assertNotIn("buttons in the config file", src)
        self.assertNotIn("The qBittorrent tags job", src)


class RtorrentScgiCard(unittest.TestCase):               # 4-8
    def test_no_secret_to_paste(self):
        rt = S._integration_card("rtorrent", {"url": "scgi://r:5000"}, None, None)
        self.assertNotIn("the next page asks for", rt)
        self.assertIn("there is no password to save", rt)
        rt = S._integration_card("rtorrent", {"url": "http://r/RPC2", "pass_env": "RT_PASS"}, None, None)
        self.assertNotIn("the next page asks for", rt)        # S12: said once, in the Integrations intro


if __name__ == "__main__":
    unittest.main()
