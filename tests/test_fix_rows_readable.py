"""To fix: a row reads in short lines (what, why, the release), and a meaning or command every row shares is said
once above the rows, not repeated on each."""
import json, os, sys, unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
sys.path.insert(0, HERE)
import _testenv  # noqa: E402,F401
import service as S  # noqa: E402
import test_container as C  # noqa: E402


def row(t):
    return {"id": f"mislabeled-remux:disney:{t}", "area": "mislabeled-remux", "library": "disney", "what": t,
            "detail": "held as Remux-1080p → should be Bluray-1080p", "fix": S.REMUX_FIX,
            "cmd": "python3 arrtool.py repair-quality --only disney", "link": None, "overlay": None,
            "means": S.REMUX_MEANS, "ignored": False,
            "why": ["Why: The video was encoded with x265 (a Remux is never re-encoded).", f"Release: {t}.1080p.x265"]}


class Readable(unittest.TestCase):
    def test_shared_meaning_and_command_once(self):
        h = S.render_fix([row("A Goofy Movie (1995)"), row("An Extremely Goofy Movie (2000)")], "mislabeled-remux")
        self.assertEqual(h.count("What it means"), 1)
        self.assertEqual(h.count("repair-quality --only disney"), 1)
        self.assertIn("<div class=mut>Why: The video was encoded with x265", h)
        self.assertIn("<div class=mut>Release: A Goofy Movie (1995).<wbr>1080p.<wbr>x265</div>", h)
        self.assertNotIn("<p class=mut>run on the server</p>", h)

    def test_one_row_keeps_its_own(self):
        h = S.render_fix([row("A Goofy Movie (1995)")], "mislabeled-remux")
        self.assertEqual(h.count("What it means"), 1)


    def test_no_empty_paragraph_when_only_the_meaning_is_shared(self):
        h = S.fix_howto("mislabeled-remux", "", "/fix", means="It means this.")
        self.assertNotIn("<p></p>", h)
        self.assertIn("<p class=mut><b>What it means:</b> It means this.</p>", h)
        self.assertIn("<p><b>What to do:</b>", S.fix_howto("mislabeled-remux", "Do this.", "/fix", means="M."))


class TorrentRowsWithButtonsOff(C.ServiceBase):
    def test_storage_ideas_name_no_button_that_isnt_there(self):
        svc = self.service(jobs={})
        st = svc.state_dir
        os.makedirs(st, exist_ok=True)
        with open(os.path.join(st, S.REPORTS["storage"]), "w") as fh:
            json.dump({"at": "2026-12-12T08:00:00", "fs": {"not_linked": [
                {"path": f"/m/Film {i} (2020)/f.mkv", "gb": 9, "instance": "radarr"} for i in range(4)]}}, fh)
        with open(os.path.join(st, S.arrtool.SPACE_PAUSE_STATE), "w") as fh:
            json.dump({"paused": {"a" * 40: {"name": "X", "at": "2026-12-12T08:00:00"}}}, fh)
        with open(os.path.join(st, S.arrtool.SIGNALS_STATE), "w") as fh:
            json.dump({"last": {"at": "2026-12-12T08:00:00", "rows": [
                {"hash": "b" * 40, "name": "Y", "signal": "dead", "tag": "dead", "ready": False, "has": False}]}}, fh)
        svc.cfg = dict(svc.cfg, qbit={"url": "http://q:8080"})
        items = [dict(i, ignored=False) for i in svc.fix_items()]
        html_ = S.render_fix(items, tab="storage")
        self.assertNotIn("on at see", html_)
        # the amber note at the top says there is no Remove… button; the bands don't repeat it (round 26, D8)
        self.assertNotIn("No Remove… button", html_)
        self.assertIn("torrent rows here have no Remove…", html_)
        self.assertIn("remove it in the torrent client.", html_)
        self.assertNotIn("Remove… asks first", html_)
        self.assertNotIn("((", html_)
        self.assertNotIn("…))", html_)
        tor = [i for i in items if i["area"] == "torrents"]
        sig = next(i for i in tor if i["id"].endswith("signal:dead"))
        # 1.1.2 live review (core-16): no sum to work out
        self.assertIn("1 still being counted: it is tagged once seen 3 runs in a row", sig["detail"])
        self.assertTrue(sig["fix"].startswith('The "Tag dead and unlinked torrents" job tags these once it is on'))
        self.assertNotIn("(Turn", sig["fix"])
        self.assertNotIn("0 ready", sig["detail"])
        self.assertEqual(sig["link"], "/settings?tab=schedule&open=qbit-signals#job-qbit-signals")
        html_t = S.render_fix(items, tab=S.FIX_TABS and next(t for t, v in S.FIX_TABS.items() if "torrents" in v[1]))
        self.assertNotIn("on at see", html_t)


if __name__ == "__main__":
    unittest.main()
