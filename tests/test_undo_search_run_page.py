"""Undo this search run… (1.1.2, the owner's approval of 2026-12-21), the page's half: the /undo row offers it only
while the last queue check holds a download the run started (or can't tell), its GET runs arrtool's dry run with
fixed arguments behind Working… and shows a red confirm with one tick box, the confirm's POST needs that tick, the
listed ids and their count (at most SEARCH_UNDO_MAX) before arrtool runs with --apply --understood, and the route is
never a script POST, a Run now job or a webhook job. arrtool's half is tests/test_undo_search_run.py.
Offline; made-up titles. Run: python3 -m unittest tests.test_undo_search_run_page -v"""
import datetime
import json
import os
import re
import subprocess
import sys
import time
import unittest
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.dirname(HERE))
import _testenv  # noqa: E402,F401  each test starts clean (tests/_testenv.py)
import service as S  # noqa: E402
import test_decisions as D  # noqa: E402

PW = "correct horse battery"


def run_name(ts):
    return f"sweep-{datetime.datetime.fromtimestamp(ts):%Y%m%d-%H%M%S}.jsonl"


def search_rows(at, movie=12, inst="radarr"):
    t = datetime.datetime.fromtimestamp(at).isoformat()
    return [{"at": t, "instance": inst, "method": "POST", "path": "/command", "phase": "attempt",
             "body": {"name": "MoviesSearch", "movieIds": [movie]}, "target": f"{inst}:{movie}:"},
            {"at": t, "instance": inst, "method": "POST", "path": "/command", "phase": "ok", "body": None}]


def preview(n=2, more=0):
    return {"ok": True, "preview": {
        "journal": "x", "searched": 3, "more": more, "max": 25,
        "remove": [{"id": f"radarr|dl{i}|files", "instance": "radarr", "title": f"Made Up {i}",
                    "release": f"Made.Up.{i}.2019.1080p.x265-GRP", "protocol": "torrent", "client": "qb",
                    "from_client": True, "files": "the torrent and its downloaded files leave the download client"}
                   for i in range(n)] + [
            {"id": "radarr|sabnzbd_nzo_9|queue", "instance": "radarr", "title": "Made Up Usenet",
             "release": "Made.Up.U.2020.1080p.x265-GRP", "protocol": "usenet", "client": "sab", "from_client": False,
             "files": "only Radarr/Sonarr's queue forgets it: the Usenet download and its files stay in the download "
                      "client"}],
        "finished": [{"instance": "radarr", "release": "Made.Up.Waits.2016.1080p.x265-GRP",
                      "why": "it finished, and waits for its import"}],
        "imported": [{"instance": "radarr", "release": "Made.Up.Done.2018.1080p.x265-GRP", "why": ""}],
        "untied": [{"instance": "radarr", "release": "Made.Up.Rss.2017.1080p.x265-GRP",
                    "why": "grabbed from RSS, not from the run's search"}],
        "gone": [], "protected": [], "unread": []}}


class Shapes(unittest.TestCase):
    def test_never_a_script_post_a_job_or_a_webhook(self):
        self.assertNotIn(S.SEARCH_UNDO_PATH, S.JS_POSTS)
        for k in list(S.RUN_NOW) + list(S.WEBHOOK_JOBS):
            self.assertNotIn("undo-search", str(k))
            self.assertNotIn("search-undo", str(k))
        self.assertIn(S.SEARCH_UNDO_PATH, S.REPORT_ONLY_POSTS)
        self.assertEqual(S.SEARCH_UNDO_MAX, 25)
        self.assertNotIn("search-undo", S.ACT_REPORT_ONLY_OK)

    def test_confirm_is_red_with_one_tick_and_says_the_undo(self):
        p = dict(preview(2, more=3)["preview"], journal="sweep-20261221-020000.jsonl")
        h = S.render_search_undo_confirm(p)
        self.assertIn("dlg-bad", h)
        self.assertIn(S._e(S.SEARCH_UNDO_UNDERSTOOD), h)
        form = re.search(r"<form\b[^>]*action='" + re.escape(S.SEARCH_UNDO_PATH) + r"'.*?</form>", h, re.S).group(0)
        self.assertEqual(re.findall(r"<input type=checkbox [^>]*>", form),
                         ["<input type=checkbox name=understood value=1 required>"])    # the one tick box
        self.assertNotIn("checked", form)                                # nothing pre-ticked
        self.assertIn("method=post", form)
        self.assertEqual(h.count("name=id value="), 3)
        self.assertIn("name=n value='3'", h)
        self.assertIn("Usenet: only off the queue", h)
        self.assertIn("Already imported: not touched", h)
        self.assertIn("Made.Up.Done.2018", h)
        self.assertIn("Finished, or not certain to be unfinished: left alone", h)
        self.assertIn("Made.Up.Waits.2016", h)
        self.assertIn("Not tied to this run with certainty", h)
        self.assertIn("grabbed from RSS", h)
        self.assertIn("3 more are tied to this run", h)
        self.assertIn("<b>Undo:</b> none", h)
        self.assertIn("no release is blocklisted", h)
        self.assertIn("deleted with the torrent", h)
        h = S.render_search_undo_confirm(dict(preview(0)["preview"], remove=[], journal="sweep-20261221-020000.jsonl"))
        self.assertIn("Nothing to take out of the queue", h)
        self.assertNotIn("name=id", h)
        self.assertNotIn("dlg-bad", h)

    def test_its_own_journal_has_no_undo(self):
        n = "search-undo-20261221-030000.jsonl"
        self.assertIsNone(S.journal_undo(n, "/x/" + n))
        self.assertEqual(S.undo_button(n), "")
        self.assertTrue(S.journal_undo_words(n).startswith("None: a download removed from the queue stays removed"))
        self.assertEqual(S.journal_words(n), "Upgrade search undo, Dec 21 03:00")

    def test_the_rows_offer(self):
        import shutil
        import tempfile
        d = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, d, True)
        t0 = time.time() - 3600
        p = os.path.join(d, run_name(t0))
        with open(p, "w") as fh:
            fh.write("".join(json.dumps(r) + "\n" for r in search_rows(t0)))
        now_iso = datetime.datetime.now().isoformat(timespec="seconds")
        added = datetime.datetime.fromtimestamp(t0 + 120, datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
        self.assertEqual(S.search_undo_offer(p, None), (True, ""))                # no queue check: the dry run decides
        q = {"at": now_iso, "queued_libs": ["radarr"], "queued": []}
        ok, why = S.search_undo_offer(p, q)
        self.assertFalse(ok)
        self.assertIn("nothing it started is still downloading", why)
        q["queued"] = [{"instance": "radarr", "downloadId": "abc", "movieId": 12, "added": added}]
        self.assertEqual(S.search_undo_offer(p, q), (True, ""))
        q["queued"][0]["movieId"] = 13                                            # another title
        self.assertFalse(S.search_undo_offer(p, q)[0])
        q["at"] = datetime.datetime.fromtimestamp(t0 - 60).isoformat()            # a check from before the run
        self.assertTrue(S.search_undo_offer(p, q)[0])
        old = time.time() - 20 * 86400
        p2 = os.path.join(d, run_name(old))
        with open(p2, "w") as fh:
            fh.write("".join(json.dumps(r) + "\n" for r in search_rows(old)))
        ok, why = S.search_undo_offer(p2, None)
        self.assertFalse(ok)
        self.assertIn("days old", why)


class Page(D.HttpBase):
    def start(self, token=None, **service):
        super().start(token, **service)
        self.addCleanup(lambda: setattr(S, "PAGE_AUTH_FN", lambda: None))
        p = mock.patch.object(S.Handler, "_slow_wrong", staticmethod(lambda *a: None))
        p.start()
        self.addCleanup(p.stop)
        self.jd = os.path.join(self.svc.state_dir, "journals")
        os.makedirs(self.jd, exist_ok=True)
        self.name = run_name(time.time() - 3600)
        with open(os.path.join(self.jd, self.name), "w") as fh:
            fh.write("".join(json.dumps(r) + "\n" for r in search_rows(time.time() - 3600)))
        self.ran, self.out = [], preview()

        def run(args, timeout):
            self.ran.append(args)
            out = self.out if "--apply" not in args else {"ok": True, "removed": ["radarr|dl0|files"],
                                                          "skipped": [{"id": "radarr|dl1|files",
                                                                       "why": "no longer in the queue"}],
                                                          "errors": [], "journal": "search-undo-x.jsonl"}
            return subprocess.CompletedProcess(args, 0, "log line\n" + json.dumps(out) + "\n", "")
        self.svc.act_runner = run

    def html(self, extra=None):
        return dict(self.origin, Accept="text/html", **(extra or {}))

    def login(self):
        code, _, h = self.req("POST", "/settings/password", self.html(),
                              {"code": self.svc.setup_code(), "new": PW, "again": PW})
        self.assertEqual(code, 303)
        return {"Cookie": h["Set-Cookie"].split(";")[0]}

    def get(self, ck, name=None):
        return self.req("GET", f"{S.SEARCH_UNDO_PATH}?journal={name or self.name}", self.html(ck))

    def test_off_without_a_password(self):
        self.start()
        code, _, h = self.req("GET", f"{S.SEARCH_UNDO_PATH}?journal={self.name}", self.html())
        self.assertIn(code, (302, 303, 401, 403))
        self.assertEqual(self.ran, [])

    def test_dry_run_then_the_confirmed_removal_with_fixed_arguments(self):
        self.start()
        ck = self.login()
        code, body, _ = self.get(ck)
        body = body.decode()
        self.assertEqual(code, 200, body)
        self.assertEqual(self.ran[0][-2:], ["undo-search-run", f"--journal={self.name}"])     # the dry run
        self.assertNotIn("--apply", self.ran[0])
        self.assertNotIn("--understood", self.ran[0])
        self.assertIn("dlg-bad", body)
        self.assertIn("Made Up 1", body)
        ids = re.findall(r"name=id value='([^']+)'", body)
        self.assertEqual(len(ids), 3)
        code, _, h = self.req("POST", S.SEARCH_UNDO_PATH, self.html(ck),
                              {"journal": self.name, "confirmed": "1", "understood": "1", "id": ids[0], "n": "1"})
        self.assertEqual(code, 303)
        self.assertTrue(h["Location"].startswith("/undo?msg="), h["Location"])
        self.assertEqual(self.ran[1][-6:], ["undo-search-run", f"--journal={self.name}", "--apply", "--understood",
                                            f"--only-ids={ids[0]}", "--max=1"])
        said = list(self.svc.flash.values())[-1]
        self.assertIn("Removed 1 download of the 1 you confirmed", said)
        self.assertIn("no longer in the queue", said)

    def test_a_download_whose_id_cannot_be_used_is_said(self):
        """1.2.8 (removes-1): it was left out without a word, and the page said nothing was downloading"""
        self.start()
        ck = self.login()
        nzb = f"radarr|{'0f3c' * 8}|queue"
        rows = self.out["preview"]["remove"]
        rows[0]["id"], rows[1]["id"] = nzb, "radarr|[redacted]|queue"
        body = self.get(ck)[1].decode()
        self.assertEqual(re.findall(r"name=id value='([^']+)'", body), [nzb, "radarr|sabnzbd_nzo_9|queue"])
        self.assertIn("1 download of this run is still downloading, but its id can't be used here", body)
        for x in rows:
            x["id"] = "radarr|[redacted]|queue"
        self.svc.act_at.clear()
        body = self.get(ck)[1].decode()
        self.assertIn("Nothing to take out of the queue", body)
        self.assertIn("3 downloads of this run are still downloading, but their ids", body)
        self.assertNotIn("None of the downloads", body)

    def test_the_tick_the_count_and_the_ids_are_checked_before_arrtool_runs(self):
        self.start()
        ck = self.login()
        good = {"journal": self.name, "confirmed": "1", "understood": "1", "id": "radarr|dl0|files", "n": "1"}
        for bad in ({"understood": ""}, {"n": "2"}, {"id": "radarr|dl0|blocklist"}, {"id": "../x|y|files"},
                    {"journal": "sweep-repairs-20261221.jsonl"}, {"journal": "sweep-20990101-000000.jsonl"},
                    {"confirmed": ""}):
            code, _, h = self.req("POST", S.SEARCH_UNDO_PATH, self.html(ck), dict(good, **bad))
            self.assertEqual(code, 303, bad)
            self.assertIn("error=", h["Location"], bad)
        self.assertEqual(self.ran, [])
        with self.assertRaises(ValueError):                                  # the cap, in the service
            self.svc.search_undo_args(self.name, [f"radarr|d{i}|files" for i in range(26)],
                                      {"understood": "1", "n": "26"})
        with self.assertRaises(ValueError):                                  # none twice
            self.svc.search_undo_args(self.name, ["radarr|d|files"] * 2, {"understood": "1", "n": "2"})

    def test_a_journal_not_in_the_folder_or_a_path_is_refused(self):
        self.start()
        ck = self.login()
        for name in ("sweep-20990101-000000.jsonl", "../journals/" + self.name, os.path.join(self.jd, self.name),
                     "labels-20261201-101010.jsonl"):
            code, _, h = self.get(ck, name)
            self.assertEqual(code, 303, name)
            self.assertIn("error=", h["Location"])
        self.assertEqual(self.ran, [])

    def test_cross_origin_refused(self):
        self.start()
        ck = self.login()
        code = self.req("POST", S.SEARCH_UNDO_PATH, dict(ck, Accept="text/html"),
                        {"journal": self.name, "confirmed": "1", "understood": "1", "id": "radarr|dl0|files",
                         "n": "1"})[0]
        self.assertEqual(code, 403)
        self.assertEqual(self.ran, [])

    def test_report_only_refuses_the_removal(self):
        self.start()
        ck = self.login()
        with mock.patch.object(self.svc, "report_only_on", return_value=True):
            code, _, h = self.req("POST", S.SEARCH_UNDO_PATH, self.html(ck),
                                  {"journal": self.name, "confirmed": "1", "understood": "1",
                                   "id": "radarr|dl0|files", "n": "1"})
        self.assertNotEqual(code, 200)
        self.assertEqual(self.ran, [])

    def test_a_login_that_can_only_look_starts_no_dry_run(self):
        self.start()
        ck = self.login()
        with mock.patch.object(S.Handler, "_role", lambda s: "viewer"):
            code, body, _ = self.get(ck)
        self.assertEqual((code, self.ran), (403, []))
        self.assertIn("can only look", body.decode())


if __name__ == "__main__":
    unittest.main()
