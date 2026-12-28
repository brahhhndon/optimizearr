"""Undo this search run… (1.1.2, the owner's approval of 2026-12-21): take out of Radarr/Sonarr's queue the downloads
one upgrade-search run started. arrtool's half: its own exact-shape gate (Client._search_undo_ok), which downloads
count (the run's journal, the arr's grab history and the live queue must all agree; anything else is left out and
said), Remove…'s own rules for each (Usenet only leaves the queue and is never blocklisted, a cross-seed stays in the
client, a Read only library only through queue_clean.protected_libraries), the tick box and the cap checked before
anything is read, the dry run sending nothing, and the journal written before each send. Offline; made-up titles.
The page's half is tests/test_undo_search_run_page.py. Run: python3 -m unittest tests.test_undo_search_run -v"""
import datetime
import io
import json
import os
import shutil
import sys
import tempfile
import time
import types
import unittest
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.dirname(HERE))
import _testenv  # noqa: E402,F401  each test starts clean (tests/_testenv.py)
import arrtool as T  # noqa: E402

TOR = "/queue/7?removeFromClient=true&blocklist=false&skipRedownload=false&changeCategory=false"
KEEP = "/queue/7?removeFromClient=false&blocklist=false&skipRedownload=false&changeCategory=false"
RUN = "sweep-20261221-020000.jsonl"


def iso_local(ts):
    return datetime.datetime.fromtimestamp(ts).isoformat()


def iso_utc(ts):
    return datetime.datetime.fromtimestamp(ts, datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


class Model:
    def __init__(self, d, c):
        self.state_dir, self.c = d, c
        self.config_path = os.path.join(d, "instances.json")

    def protected(self, n):
        return ((self.c.get("instances") or {}).get(n) or {"mode": "protect"}).get("mode") == "protect"

    def inst(self, n):
        return (self.c.get("instances") or {}).get(n)


class Arr:
    """a fake Radarr: grab and import history, the queue, and what it was sent"""

    def __init__(self, name="films", protect=False):
        self.cli = T.Client("http://arr/api/v3", "k", "radarr", name, protect, retry_waits=[],
                            allow_queue_delete=protect)
        self.history, self.queue, self.sent, self.reads = [], [], [], 0
        self.cli._send = self.send
        self.flip = None                       # a protocol the record turns into after the first read

    def send(self, m, p, d):
        self.sent.append((m, p, json.loads(d) if d else None))
        if m != "GET":
            return {}
        if p.startswith("/history/since"):
            ev = p.split("eventType=")[1].split("&")[0]
            return [r for r in self.history if r["eventType"] == ev]
        if p.startswith("/queue/details"):
            self.reads += 1
            recs = [dict(q) for q in self.queue]
            if self.flip and self.reads > 1:
                for q in recs:
                    q["protocol"] = self.flip
            return recs
        if p.startswith("/queue"):
            return {"totalRecords": len(self.queue), "records": [dict(q) for q in self.queue]}
        return {}

    def writes(self):
        return [x for x in self.sent if x[0] != "GET"]


def grab(movie, dl, at, src="Search", title="Parasite.2019.1080p.x265-GRP"):
    return {"id": hash((movie, dl, at, src)) & 0xffff, "eventType": "grabbed", "movieId": movie, "downloadId": dl, "date": iso_utc(at),
            "sourceTitle": title, "data": {"releaseSource": src}}


def imported(movie, dl, at):
    return {"id": 0x10000 + (hash((movie, dl, at)) & 0xffff), "eventType": "downloadFolderImported", "movieId": movie, "downloadId": dl, "date": iso_utc(at)}


def queued(movie, dl, proto="torrent", qid=7):
    return {"id": qid, "movieId": movie, "downloadId": dl, "protocol": proto, "title": "Parasite.2019.1080p.x265-GRP",
            "downloadClient": "qb", "movie": {"title": "Parasite"}, "status": "downloading",
            "trackedDownloadState": "downloading", "size": 8e9, "sizeleft": 3e9}


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.jdir = os.path.join(self.tmp, "journals")
        os.makedirs(self.jdir)
        self.t0 = time.time() - 3600
        self.cfg = {"instances": {"films": {"app": "radarr", "mode": "tiered"}}}
        self.arr = Arr()
        self.keep = ""                         # act_cross_seed_keep's answer

    def journal(self, rows, name=RUN):
        with open(os.path.join(self.jdir, name), "w") as fh:
            for r in rows:
                fh.write(json.dumps(r) + "\n")

    def search_rows(self, movie=12, at=None, inst="films"):
        at = self.t0 if at is None else at
        body = {"name": "MoviesSearch", "movieIds": [movie]}
        return [{"at": iso_local(at), "instance": inst, "method": "POST", "path": "/command", "body": body,
                 "phase": "attempt", "target": f"{inst}:{movie}:"},
                {"at": iso_local(at + 1), "instance": inst, "method": "POST", "path": "/command", "body": None,
                 "phase": "ok", "target": f"{inst}:{movie}:"}]

    def go(self, apply=False, ids=None, understood=None, mx=None, arrs=None):
        args = types.SimpleNamespace(journal=RUN, apply=apply, understood=apply if understood is None else understood,
                                     only_ids=",".join(ids) if ids is not None else None,
                                     max=(len(ids) if ids is not None else None) if mx is None else mx)
        arrs = arrs or {"films": self.arr}
        out = io.StringIO()
        self.connected = []

        def connect(model, only=None, **kw):
            self.connected.append((only, kw))
            return {n: (a.cli, "radarr", "5.0") for n, a in arrs.items() if not only or n in only}
        with mock.patch.object(T, "connect", connect), \
                mock.patch.object(T, "act_cross_seed_keep", lambda *a, **k: self.keep), \
                mock.patch.object(T, "sweep_lock_holder", lambda m: None), \
                mock.patch.object(sys, "stdout", out):
            T.cmd_undo_search_run(Model(self.tmp, self.cfg), args)
        return json.loads(out.getvalue().strip().splitlines()[-1])

    def undo_journal(self):
        rows = []
        for f in os.listdir(self.jdir):
            if f.startswith("search-undo-"):
                with open(os.path.join(self.jdir, f)) as fh:
                    rows += [json.loads(x) for x in fh]
        return rows


class Gate(unittest.TestCase):
    def client(self, proto="torrent", dl="ABC"):
        a = Arr()
        a.queue = [queued(12, dl, proto)]
        return a

    def test_only_the_bound_exact_shape(self):
        a = self.client()
        with self.assertRaises(T.Abort):                         # bound to nothing: every write refused
            a.cli.search_undo = {}
            a.cli.delete(TOR)
        a.cli.search_undo = {"path": TOR, "downloadId": "abc"}
        a.cli.delete(TOR)
        self.assertEqual(a.writes(), [("DELETE", TOR, None)])
        for odd in (TOR.replace("blocklist=false", "blocklist=true"),
                    TOR.replace("skipRedownload=false", "skipRedownload=true"),
                    TOR.replace("changeCategory=false", "changeCategory=true"),
                    TOR + "&x=1", "/queue/7", TOR.replace("/queue/7", "/queue/8")):
            with self.subTest(path=odd):
                a = self.client()
                a.cli.search_undo = {"path": odd, "downloadId": "ABC"}     # even bound: not this gate's shape
                self.assertFalse(a.cli._search_undo_ok("DELETE", odd, None))
                with self.assertRaises(T.Abort):
                    a.cli.delete(odd)
                self.assertEqual(a.writes(), [])
        a = self.client()
        a.cli.search_undo = {"path": TOR, "downloadId": "ABC"}
        self.assertFalse(a.cli._search_undo_ok("DELETE", TOR, {"x": 1}))        # no body
        self.assertFalse(a.cli._search_undo_ok("PUT", TOR, None))
        with self.assertRaises(T.Abort):                         # nothing else while bound
            a.cli.post("/command", {"name": "MoviesSearch", "movieIds": [12]})
        self.assertEqual(a.writes(), [])

    def test_the_record_is_read_again_inside_the_gate(self):
        a = self.client(proto="usenet")                         # a Usenet download never leaves its client
        a.cli.search_undo = {"path": TOR, "downloadId": "ABC"}
        with self.assertRaises(T.Abort):
            a.cli.delete(TOR)
        a.cli.search_undo = {"path": KEEP, "downloadId": "ABC"}
        a.cli.delete(KEEP)                                      # only off the queue: allowed
        self.assertEqual(a.writes(), [("DELETE", KEEP, None)])
        a = self.client(dl="OTHER")                             # another download under that queue id now
        a.cli.search_undo = {"path": KEEP, "downloadId": "ABC"}
        with self.assertRaises(T.Abort):
            a.cli.delete(KEEP)
        a = self.client()
        a.queue = []                                            # gone
        a.cli.search_undo = {"path": KEEP, "downloadId": "ABC"}
        with self.assertRaises(T.Abort):
            a.cli.delete(KEEP)
        self.assertEqual(a.writes(), [])

    def test_a_finished_one_is_refused_in_the_gate_too(self):
        for left in (KEEP, TOR):
            a = self.client()
            a.queue[0].update(status="completed", trackedDownloadState="importPending", sizeleft=0)
            a.cli.search_undo = {"path": left, "downloadId": "ABC"}
            with self.assertRaises(T.Abort):
                a.cli.delete(left)
            self.assertEqual(a.writes(), [])

    def test_a_protected_library_takes_it_only_through_queue_clean_protected_libraries(self):
        a = Arr(protect=True)                                   # allow_queue_delete: listed there
        a.queue = [queued(12, "ABC")]
        a.cli.search_undo = {"path": TOR, "downloadId": "ABC"}
        a.cli.delete(TOR)
        self.assertEqual(len(a.writes()), 1)
        a = Arr(protect=True)
        a.cli.allow_queue_delete = False                        # not listed: protect mode refuses it
        a.queue = [queued(12, "ABC")]
        a.cli.search_undo = {"path": TOR, "downloadId": "ABC"}
        with self.assertRaises(T.Abort):
            a.cli.delete(TOR)
        self.assertEqual(a.writes(), [])

    def test_shapes(self):
        self.assertTrue(T.SEARCH_UNDO_PATH_RX.match(TOR) and T.SEARCH_UNDO_PATH_RX.match(KEEP))
        self.assertFalse(T.SEARCH_UNDO_PATH_RX.match(TOR.replace("blocklist=false", "blocklist=true")))
        self.assertEqual(T.SEARCH_UNDO_MAX, 25)
        self.assertNotIn("undo-search-run", T.SAFE_ACTIONS + T.CONFIRM_ACTIONS)


class Match(Base):
    def m(self, grabs, queue=(), imports=(), others=(), searches=None):
        s = T.search_rows_of(searches if searches is not None else self.search_rows())
        return T.search_undo_match("films", "radarr", s, list(grabs), list(imports), list(others), list(queue))

    def test_tied_only_when_title_time_and_source_agree(self):
        out = self.m([grab(12, "ABC", self.t0 + 120)], [queued(12, "ABC")])
        self.assertEqual([t["downloadId"] for t in out["tied"]], ["abc"])
        for g, why in ((grab(12, "ABC", self.t0 + 120, "Rss"), "RSS"),
                       (grab(12, "ABC", self.t0 + 120, "InteractiveSearch"), "by hand"),
                       (grab(12, "ABC", self.t0 + 120, ""), "doesn't say"),
                       (grab(12, "ABC", self.t0 + 3 * 3600), "minutes after")):
            with self.subTest(why=why):
                out = self.m([g], [queued(12, "ABC")])
                self.assertEqual(out["tied"], [])
                self.assertIn(why, out["untied"][0]["why"])
        out = self.m([grab(13, "ABC", self.t0 + 120)], [queued(13, "ABC")])     # another title: not listed at all
        self.assertEqual(out, {"tied": [], "untied": [], "imported": [], "gone": []})
        out = self.m([grab(12, "ABC", self.t0 - 600)], [queued(12, "ABC")])     # before the search: never the run's
        self.assertEqual(out["tied"] + out["untied"], [])

    def test_a_release_named_by_its_address_keeps_no_key(self):
        """1.2.10: hidden before the cut, in every list, not only in the one that can be removed"""
        key = "9f3a71c4e8b25d60a7f41c93e6d80b52"
        for shape in (f"tracker.example/{key}/announce", f"https://ix.example/get/{key}/x"):
            for pad in range(220, 300):
                rel = "w" * pad + " " + shape
                for source, queue, where in (("Rss", [queued(12, "ABC")], "untied"), ("Search", [], "gone"), ("Search", [queued(12, "ABC")], "tied")):
                    out = self.m([dict(grab(12, "ABC", self.t0 + 120, source), sourceTitle=rel)], queue)
                    said = out[where][0]["release"]
                    self.assertTrue(said.startswith("w" * pad))
                    self.assertEqual([key[i:i + 4] for i in range(29) if key[i:i + 4] in said], [], (where, pad))

    def test_another_search_in_between_unties_it(self):
        other = T.search_rows_of(self.search_rows(at=self.t0 + 60))
        out = self.m([grab(12, "ABC", self.t0 + 120)], [queued(12, "ABC")], others=other)
        self.assertEqual(out["tied"], [])
        self.assertIn("another search", out["untied"][0]["why"])

    def test_imported_and_gone(self):
        out = self.m([grab(12, "ABC", self.t0 + 120)], [queued(12, "ABC")], imports=[imported(12, "ABC", self.t0 + 900)])
        self.assertEqual((out["tied"], len(out["imported"])), ([], 1))
        out = self.m([grab(12, "ABC", self.t0 + 120)], [])
        self.assertEqual((out["tied"], len(out["gone"])), ([], 1))

    def test_a_release_grab_needs_its_target(self):
        rows = [{"at": iso_local(self.t0), "instance": "films", "method": "POST", "path": "/release",
                 "body": {"indexerId": 3}, "phase": "attempt", "target": "films:12:"},
                {"at": iso_local(self.t0), "instance": "films", "method": "POST", "path": "/release", "body": None,
                 "phase": "ok", "target": "films:12:"}]
        out = self.m([grab(12, "ABC", self.t0 + 5, "InteractiveSearch")], [queued(12, "ABC")], searches=rows)
        self.assertEqual(len(out["tied"]), 1)
        out = self.m([grab(12, "ABC", self.t0 + 5, "Search")], [queued(12, "ABC")], searches=rows)
        self.assertEqual(out["tied"], [])                       # the run's own grab is an interactive pick
        old = [{k: v for k, v in r.items() if k != "target"} for r in rows]     # an older journal: no title
        self.assertEqual([s["kind"] for s in T.search_rows_of(old)], ["untied"])
        out = self.m([grab(12, "ABC", self.t0 + 5, "InteractiveSearch")], [queued(12, "ABC")], searches=old)
        self.assertEqual(out["tied"], [])

    def test_unsent_searches_dont_count(self):
        rows = self.search_rows()
        rows[1]["phase"] = "error"
        self.assertEqual(T.search_rows_of(rows), [])


class Command(Base):
    def setUp(self):
        super().setUp()
        self.journal(self.search_rows(12) + self.search_rows(13, at=self.t0 + 30))
        self.arr.history = [grab(12, "ABC", self.t0 + 120), grab(13, "DEF", self.t0 + 150),
                            imported(13, "DEF", self.t0 + 900)]
        self.arr.queue = [queued(12, "ABC"), queued(13, "DEF", qid=8)]

    def test_dry_run_lists_and_sends_nothing(self):
        res = self.go()
        self.assertTrue(res["ok"])
        p = res["preview"]
        self.assertEqual([x["id"] for x in p["remove"]], ["films|abc|files"])
        self.assertTrue(p["remove"][0]["from_client"])
        self.assertIn("downloaded files leave", p["remove"][0]["files"])
        self.assertEqual([x["release"] for x in p["imported"]], ["Parasite.2019.1080p.x265-GRP"])  # not touched
        self.assertEqual(self.arr.writes(), [])
        self.assertEqual(self.undo_journal(), [])

    def test_an_nzbget_download_keeps_its_id(self):
        """1.2.8 (removes-1): Radarr and Sonarr give one an id of 32 hex characters (NzbgetProxy.cs, its "drone" parameter), as long as
        an API key, so it was hidden and the page dropped the row"""
        dl, key = "0f3c" * 8, "ab12" * 8
        for r in self.arr.history:
            if r.get("downloadId") in ("abc", "ABC"):
                r["downloadId"] = dl
        self.arr.queue = [dict(queued(12, dl, "usenet"), title=f"Parasite.2019.{key}")]
        p = self.go()["preview"]
        want = f"films|{dl}|queue"
        self.assertEqual([x["id"] for x in p["remove"]], [want])
        self.assertNotIn(key, json.dumps(p))                                    # everything else is still redacted
        self.assertEqual(self.go(apply=True, ids=[want])["removed"], [want])
        self.assertEqual([x[1] for x in self.arr.writes()], [KEEP])
        gone = f"films|{'dead' * 8}|queue"
        self.assertEqual([x["id"] for x in self.go(apply=True, ids=[gone])["skipped"]], [gone])
        T.add_secret(dl)
        self.addCleanup(T._KNOWN_SECRETS.discard, dl)
        self.assertNotIn(dl, json.dumps(self.go()))                             # a key this run knows never goes out

    def test_apply_needs_the_tick_and_the_cap_before_anything_is_read(self):
        for kw in ({"ids": ["films|abc|files"], "understood": False},
                   {"ids": [f"films|d{i}|files" for i in range(26)]},
                   {"ids": ["films|abc|files"], "mx": 2},
                   {"ids": ["films|abc|files", "films|abc|files"]},
                   {"ids": ["films|abc|blocklist"]}, {"ids": []}):
            with self.subTest(kw=kw):
                with self.assertRaises(T.Abort):
                    self.go(apply=True, **kw)
                self.assertEqual(self.connected, [])
                self.assertEqual(self.arr.sent, [])

    def test_a_journal_name_never_a_path(self):
        for bad in ("../sweep-20261221-020000.jsonl", "sweep-repairs-20261221.jsonl", "actions-20261221.jsonl", ""):
            with self.assertRaises(T.Abort):
                T._search_undo_args(types.SimpleNamespace(journal=bad, apply=False, only_ids=None, max=None))

    FINISHED = ({"status": "completed"}, {"trackedDownloadState": "importPending"}, {"trackedDownloadState": "importBlocked"},
                {"trackedDownloadState": "importing"}, {"status": "warning", "sizeleft": 0})
    UNKNOWN = ({"status": None}, {"trackedDownloadState": None}, {"size": None}, {"sizeleft": "3"})

    def test_a_finished_download_is_left_alone(self):
        """the confirm says finished ones are skipped, and one that waited for its import went with its files"""
        for proto in ("torrent", "usenet"):
            for change in self.FINISHED + self.UNKNOWN:
                with self.subTest(proto=proto, change=change):
                    self.arr.sent = []
                    self.arr.queue = [dict(queued(12, "ABC", proto), **change)]
                    p = self.go()["preview"]
                    self.assertEqual((p["remove"], len(p["finished"])), ([], 1))
                    self.assertIn("it finished" if change in self.FINISHED else "doesn't say how far", p["finished"][0]["why"])
                    how = "files" if proto == "torrent" else "queue"
                    res = self.go(apply=True, ids=[f"films|abc|{how}"])
                    self.assertEqual((res["removed"], self.arr.writes()), ([], []))
                    self.assertIn("(finished, imported", res["skipped"][0]["why"])

    def test_each_state_in_words_that_are_true_for_it(self):
        rec = dict(queued(12, "ABC"))
        for state, words in (("importPending", "it finished, and waits for its import"), ("importing", "it finished, and is being imported"),
                             ("importBlocked", "it finished, and its import needs you"), ("imported", "it is imported already"),
                             ("importFailed", "it finished, and its import failed"), ("failedPending", "it failed"),
                             ("failed", "it failed"), ("ignored", "Radarr/Sonarr was told to ignore it"), ("downloading", "")):
            self.assertEqual(T.download_finished(dict(rec, trackedDownloadState=state)), words, state)

    def test_a_magnet_link_without_its_files_yet_is_not_finished(self):
        self.arr.queue = [dict(queued(12, "ABC"), size=0, sizeleft=0)]
        self.assertEqual(len(self.go()["preview"]["remove"]), 1)

    def test_one_that_finishes_after_the_confirm_is_left_alone(self):
        def details(m, p, d, real=self.arr.send):
            if p.startswith("/queue/details"):                  # only the read right before the send sees it
                self.arr.queue[0].update(status="completed", sizeleft=0)
            return real(m, p, d)
        self.arr.cli._send = details
        res = self.go(apply=True, ids=["films|abc|files"])
        self.assertEqual((res["removed"], self.arr.writes(), self.undo_journal()), ([], [], []))
        self.assertIn("it finished", res["skipped"][0]["why"])

    def test_the_torrent_client_is_asked_too(self):
        def snap(torrents=None, ok=True):
            return {"configured": True, "ok": ok, "label": "qBittorrent", "why": "HTTP 403", "torrents": torrents or {}}
        for s, why in ((snap({"abc": {"progress": 1}}), "has all of it"), (snap({"abc": {}}), "doesn't say how far"),
                       (snap(ok=False), "couldn't be read")):
            with self.subTest(why=why), mock.patch.object(T, "qbit_snapshot", lambda *a, _s=s: _s):
                p = self.go()["preview"]
                self.assertEqual(p["remove"], [])
                self.assertIn(why, p["finished"][0]["why"])
                self.assertEqual(self.go(apply=True, ids=["films|abc|files"])["removed"], [])
        with mock.patch.object(T, "qbit_snapshot", lambda *a: snap({"abc": {"progress": 0.99}})):
            self.assertEqual(len(self.go()["preview"]["remove"]), 1)
        self.assertEqual(self.arr.writes(), [])
        answers = [snap({"abc": {"progress": 0.99}}), snap({"abc": {"progress": 1}})]     # done since the list was made
        with mock.patch.object(T, "qbit_snapshot", lambda *a: answers.pop(0)):
            res = self.go(apply=True, ids=["films|abc|files"])
        self.assertEqual((res["removed"], self.arr.writes(), answers), ([], [], []))

    def test_journal_first_then_the_one_removal(self):
        res = self.go(apply=True, ids=["films|abc|files"])
        self.assertEqual(res["removed"], ["films|abc|files"])
        self.assertEqual(self.arr.writes(), [("DELETE", TOR, None)])
        rows = self.undo_journal()
        self.assertEqual([r["phase"] for r in rows], ["attempt", "ok"])
        self.assertEqual(rows[0]["downloadId"], "abc")
        self.assertEqual(rows[0]["run"], RUN)
        self.assertIn("Undo search run: remove from queue with its files: Parasite", rows[0]["what"])
        self.assertTrue(T.SEARCH_UNDO_PATH_RX.match(rows[0]["path"]))

    def test_journaled_before_the_send(self):
        seen = []
        send = self.arr.send

        def spy(m, p, d):
            if m == "DELETE":
                seen.append([r["phase"] for r in self.undo_journal()])
            return send(m, p, d)
        self.arr.cli._send = spy
        self.go(apply=True, ids=["films|abc|files"])
        self.assertEqual(seen, [["attempt"]])

    def test_usenet_only_leaves_the_queue_and_is_never_blocklisted(self):
        self.arr.queue = [queued(12, "SABnzbd_nzo_1", "usenet")]
        self.arr.history = [grab(12, "SABnzbd_nzo_1", self.t0 + 120)]
        p = self.go()["preview"]
        self.assertEqual([x["id"] for x in p["remove"]], ["films|sabnzbd_nzo_1|queue"])
        self.assertIn("Usenet download and its files stay", p["remove"][0]["files"])
        self.go(apply=True, ids=["films|sabnzbd_nzo_1|queue"])
        self.assertEqual(self.arr.writes(), [("DELETE", KEEP, None)])
        for _, path, _ in self.arr.writes():
            self.assertIn("removeFromClient=false", path)
            self.assertIn("blocklist=false", path)

    def test_a_forged_files_id_for_usenet_is_skipped(self):
        self.arr.queue = [queued(12, "SAB1", "usenet")]
        self.arr.history = [grab(12, "SAB1", self.t0 + 120)]
        res = self.go(apply=True, ids=["films|sab1|files"])
        self.assertEqual(res["removed"], [])
        self.assertIn("changed since the confirm", res["skipped"][0]["why"])
        self.assertEqual(self.arr.writes(), [])

    def test_a_cross_seed_stays_in_the_client(self):
        self.keep = "another torrent shares its files"
        p = self.go()["preview"]
        self.assertEqual([x["id"] for x in p["remove"]], ["films|abc|queue"])
        self.assertIn("stays in the download client", p["remove"][0]["files"])
        self.go(apply=True, ids=["films|abc|queue"])
        self.assertEqual(self.arr.writes(), [("DELETE", KEEP, None)])

    def test_files_decision_changed_since_the_confirm_is_skipped(self):
        self.keep = "the torrent client can't be read"
        res = self.go(apply=True, ids=["films|abc|files"])
        self.assertEqual(res["removed"], [])
        self.assertEqual(self.arr.writes(), [])

    def test_the_gate_reads_the_record_again_before_the_send(self):
        self.arr.flip = "usenet"                    # a torrent when listed, Usenet by the send: refused in the gate
        with self.assertRaises(T.Abort):
            self.go(apply=True, ids=["films|abc|files"])
        self.assertEqual(self.arr.writes(), [])

    def test_already_imported_is_never_touched(self):
        res = self.go(apply=True, ids=["films|def|files"])     # imported: a forged id is skipped
        self.assertEqual(res["removed"], [])
        self.assertIn("no longer one this run started", res["skipped"][0]["why"])
        self.assertEqual(self.arr.writes(), [])

    def test_an_item_not_tied_to_the_run_is_left_out(self):
        self.arr.history = [grab(12, "ABC", self.t0 + 120, "Rss")]
        p = self.go()["preview"]
        self.assertEqual(p["remove"], [])
        self.assertIn("RSS", p["untied"][0]["why"])
        res = self.go(apply=True, ids=["films|abc|files"])
        self.assertEqual((res["removed"], self.arr.writes()), ([], []))

    def test_protected_library(self):
        self.cfg["instances"]["films"]["mode"] = "protect"
        p = self.go()["preview"]
        self.assertEqual(p["remove"], [])
        self.assertIn("queue_clean.protected_libraries", p["protected"][0]["why"])
        res = self.go(apply=True, ids=["films|abc|files"])
        self.assertEqual((res["removed"], self.arr.writes()), ([], []))
        self.cfg["queue_clean"] = {"protected_libraries": ["films"]}
        self.arr = Arr(protect=True)                    # connect(queue_clean=True) gives it allow_queue_delete
        self.arr.history = [grab(12, "ABC", self.t0 + 120)]
        self.arr.queue = [queued(12, "ABC")]
        self.go(apply=True, ids=["films|abc|files"])
        self.assertEqual(self.arr.writes(), [("DELETE", TOR, None)])
        self.assertEqual(self.connected[-1][1], {"queue_clean": True})

    def test_a_missing_or_stale_run(self):
        os.remove(os.path.join(self.jdir, RUN))
        with self.assertRaises(T.Abort) as cm:
            self.go()
        self.assertIn("no such upgrade-search run", str(cm.exception))
        old = time.time() - (T.SEARCH_UNDO_MAX_DAYS + 1) * 86400
        self.journal(self.search_rows(12, at=old))
        with self.assertRaises(T.Abort) as cm:
            self.go()
        self.assertIn("days old", str(cm.exception))
        self.assertEqual(self.arr.sent, [])

    def test_report_only_refuses_before_reading(self):
        with mock.patch.object(T, "report_only_gate", side_effect=T.Abort("BLOCKED: Report only is on")):
            with self.assertRaises(T.Abort):
                self.go(apply=True, ids=["films|abc|files"])
        self.assertEqual(self.arr.sent, [])


class SweepJournal(unittest.TestCase):
    def test_the_sweeps_rows_name_their_target(self):
        d = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, d, True)
        j = T.SummaryJournal(os.path.join(d, RUN))
        j.target = "films:12:"
        j.write("films", "POST", "/release", {"guid": "secret-guid", "indexerId": 3}, phase="attempt")
        j.target = None
        j.write("films", "POST", "/command", {"name": "RefreshMovie", "movieIds": [1]}, phase="attempt")
        with open(os.path.join(d, RUN)) as fh:
            rows = [json.loads(x) for x in fh]
        self.assertEqual(rows[0]["target"], "films:12:")
        self.assertNotIn("guid", rows[0]["body"])               # never the guid
        self.assertNotIn("target", rows[1])


if __name__ == "__main__":
    unittest.main()
