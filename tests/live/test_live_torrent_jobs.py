"""The torrent writers and jobs against the real clients (tests/live; opt in: OPTIMIZEARR_LIVE=1 after
`python3 tests/live/harness.py up`). Scratch torrents only, each taken away again; the SPEC torrents are never
written: an rTorrent label stored in two forms put back exactly, a torrent in two clients whose second copy's files
count as in use, rTorrent's erase check on the confirm page, Transmission's own idle limit read as the arrs read it,
and space-pause starting what it can while one held client can't be read."""
import base64
import contextlib
import io
import os
import shutil
import sys
import time
import unittest
import urllib.parse
import xmlrpc.client
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import harness as H  # noqa: E402
import test_live_clients as L  # noqa: E402
import test_live_writes as LW  # noqa: E402

if L.LIVE:
    import arrtool as T  # noqa: E402


def setUpModule():
    L.setUpModule()


class RtLabelForms(LW._Live):
    def test_undo_puts_back_the_rarer_stored_form(self):
        rt = H.Rt(self.c).p
        hs = [self.scratch(kinds=("rtorrent",))["rtorrent"] for _ in range(4)]
        for h, raw in zip(hs, ("tv%20sonarr", "tv%20sonarr", "tv sonarr", "tv sonarr")):
            rt.d.custom1.set(h.upper(), raw)                     # the harness: two ruTorrent-encoded, two plain
        w = T.torrent_writer("rtorrent", self.readers["rtorrent"], T._ActJournal(self.jpath, "live"), 5,
                             category_ok=True)
        w.write("torrents/setCategory", {"hashes": hs[3], "category": "radarr"}, {})
        self.assertEqual(rt.d.custom1(hs[3].upper()), "radarr")
        w.write("torrents/setCategory", {"hashes": hs[3], "category": "tv sonarr"}, {})    # Undo: the old raw
        self.assertEqual(rt.d.custom1(hs[3].upper()), "tv sonarr")


class TwoClients(LW._Live):
    def test_the_second_clients_copy_is_a_user_of_its_files(self):
        tag = os.urandom(3).hex()
        s = dict(LW.scratch_spec("x", tag, H.OK_URL), key=f"w-two-{tag}", payload=f"two-{tag}")
        z = dict(s, source=f"other-{tag}")                       # the same files, another hash (a cross-seed)
        dirs = {"a": f"{LW.SCRATCH}/two-{tag}-a", "b": f"{LW.SCRATCH}/two-{tag}-b"}
        for d in dirs.values():
            self.addCleanup(shutil.rmtree, os.path.join(H.DL, d), True)
            for rel, n in H.files_of(s):
                p = os.path.join(H.DL, d, s["name"], rel)
                os.makedirs(os.path.dirname(p), exist_ok=True)
                with open(p, "wb") as fh:
                    fh.write(H.payload_bytes(s, rel, n))
        blob_y, y = H.make_torrent(s)
        blob_z, zh = H.make_torrent(z)
        self.assertNotEqual(y, zh)
        H.Tr(self.c)("torrent-add", metainfo=base64.b64encode(blob_y).decode(),
                     **{"download-dir": f"{H.CLIENT_ROOT}/{dirs['a']}", "paused": False})
        self.addCleanup(LW.drop_scratch, self.c, "transmission", y)
        for blob, h in ((blob_y, y), (blob_z, zh)):
            H.Rt(self.c).p.load.raw_start_verbose("", xmlrpc.client.Binary(blob),
                                                  f"d.directory.set={H.CLIENT_ROOT}/{dirs['b']}",
                                                  f"d.custom1.set={urllib.parse.quote('radarr')}")
            self.addCleanup(LW.drop_scratch, self.c, "rtorrent", h)
        self.wait(lambda r: (r["transmission"].get(y) or {}).get("progress", 0) >= 1 and
                  all((r["rtorrent"].get(h) or {}).get("progress", 0) >= 1 for h in (y, zh)), "all three complete")
        snap = self.snap()
        self.assertEqual(snap["torrents"][y].get("also_in"), ["rtorrent"])
        self.assertEqual([c["client_kind"] for c in snap["copies"][y]], ["rtorrent"])
        why = T.shared_payload_reason(snap["torrents"][zh], snap)
        self.assertIn("cross-seeded", why)


class RtEraseOnTheConfirmPage(LW._Live):
    def test_the_row_says_why_before_the_press(self):
        h = self.scratch(kinds=("rtorrent",))["rtorrent"]
        H.Rt(self.c).p.d.custom5.set(h.upper(), "1")             # ruTorrent's "delete data" (the harness)
        self.addCleanup(lambda: H.Rt(self.c).p.d.custom5.set(h.upper(), ""))
        r = self.act("qbit-remove-done", h, preview=True)
        row = r["preview"]["rows"][0]
        self.assertFalse(row["ok"])
        self.assertIn("rTorrent", row["why"])
        self.assertIn(h, self.rows()["rtorrent"])


class TransmissionSeedRule(LW._Live):
    def test_its_own_idle_limit_is_total_seeding_time(self):
        h = self.scratch(kinds=("transmission",))["transmission"]
        H.Tr(self.c)("torrent-set", ids=[h], seedRatioMode=2, seedIdleMode=1, seedIdleLimit=1000)
        r = self.wait(lambda r: (r["transmission"][h].get("seeding_time") or 0) > 2 and
                      r["transmission"][h].get("inactive_seeding_time_limit") == 1000, "a few seconds of seeding")
        t = dict(r["transmission"][h], client_kind="transmission")
        prefs = self.readers["transmission"].seed_prefs()
        self.assertIs(T.arr_seed_limit_reached(t, prefs, time.time()), False)     # 1000 minutes: not yet
        st = t["seeding_time"]
        t["inactive_seeding_time_limit"] = (st - 1) / 60                         # just under its seeding time
        self.assertIs(T.arr_seed_limit_reached(t, prefs, time.time()), True)
        # the session's idle limit (mode 0): counts once stopped exactly when the session has it on
        H.Tr(self.c)("torrent-set", ids=[h], seedIdleMode=0)
        r = self.wait(lambda r: r["transmission"][h].get("inactive_seeding_time_limit") == -2, "mode 0", 15)
        t = dict(r["transmission"][h], client_kind="transmission")
        self.assertIs(T.arr_seed_limit_reached(t, prefs, time.time()),
                      True if prefs["max_inactive_seeding_time_enabled"] else False)


class FinishTimes(LW._Live):
    """when a torrent finished, and the category moves that wait on it, with the default settings"""

    def run_moves(self, now_ts=None):
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            T.qbit_category_run(self.m, True, snap=self.snap(), tracked=set(), now_ts=now_ts)
        return out.getvalue()

    def test_each_client_says_when(self):
        t0 = time.time()
        hs = self.scratch()
        rows = self.rows()
        for k, h in hs.items():
            self.assertTrue(t0 - 5 <= rows[k][h]["completion_on"] <= time.time() + 5, (k, rows[k][h]["completion_on"]))
        hs = self.downloading()
        rows = self.rows()
        for k, h in hs.items():
            self.assertIsNone(rows[k][h]["completion_on"], k)

    def test_deluge_and_rtorrent_move_after_the_hour(self):
        self.m.c["qbit_writes"]["category_moves"] = {"enabled": True, "rules": [{"from": "radarr", "to": "live-seeding"}]}
        self.m.c["transmission"]["writes"] = False
        dg, rt = H.Dg(self.c), H.Rt(self.c).p
        dg.login()
        if "live-seeding" not in dg("label.get_labels"):
            dg("label.add", "live-seeding")
        self.addCleanup(dg, "label.remove", "live-seeding")
        holder = self.scratch(kinds=("rtorrent",))["rtorrent"]       # rTorrent knows a label only from a torrent
        rt.d.custom1.set(holder.upper(), "live-seeding")
        hs = self.scratch(kinds=("deluge", "rtorrent"))
        snap = self.snap()
        for h in list(snap["torrents"]):                             # the harness's own torrents are never written
            if h not in set(hs.values()) | {holder}:
                snap["torrents"][h]["ignored"] = True
        with mock.patch.object(self, "snap", lambda: snap):
            self.assertIn("finished less than 1 h ago", self.run_moves())
            self.assertEqual({self.rows()[k][h]["category"] for k, h in hs.items()}, {"radarr"})
            out = self.run_moves(time.time() + 2 * 3600)
        self.assertIn("moved 2 torrents", out)
        rows = self.wait(lambda r: all(r[k][h]["category"] == "live-seeding" for k, h in hs.items()),
                         "both clients to show the new label", 20)
        for k, h in hs.items():                                      # the label alone changed: same place, still there
            self.assertEqual((rows[k][h]["save_path"], rows[k][h]["progress"]),
                             (snap["torrents"][h]["save_path"], 1), k)


class SpacePauseOneClientUnreadable(LW._Live):
    def test_the_others_start_and_its_own_stay_held(self):
        self.m.c["qbit_writes"]["space_pause"] = {"enabled": True, "pause_below_gb": 10, "resume_above_gb": 20}
        hs = self.downloading(kinds=("transmission",))
        T.space_pause_run(self.m, True, free=(5.0, "/x"), readers=self.readers)
        self.wait(lambda r: str(r["transmission"][hs["transmission"]]["state"]) in T.SPACE_PAUSE_STOPPED,
                  "Transmission to show it stopped")
        st = T.space_pause_load(self.m)
        other = "d" * 40
        st["paused"][other] = {"at": "2026-12-11T00:00:00", "name": "x", "sent": True, "client": "deluge"}
        T.write_json_atomic(T.state_path(self.m, T.SPACE_PAUSE_STATE), st, indent=1)
        self.m.c["deluge"]["url"] = "http://127.0.0.1:1"         # nothing listens: Deluge can't be read
        readers = {k: v for k, v in self.readers.items() if k != "deluge"}
        rc = T.space_pause_run(self.m, True, free=(25.0, "/x"), readers=readers)
        self.assertEqual(rc, 1)
        self.assertEqual(sorted(T.space_pause_load(self.m)["paused"]), [other])
        self.wait(lambda r: str(r["transmission"][hs["transmission"]]["state"]) not in T.SPACE_PAUSE_STOPPED,
                  "Transmission to show it started")


if __name__ == "__main__":
    unittest.main()
