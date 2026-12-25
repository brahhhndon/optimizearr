"""Grab loops say why: what took each grab out of the queue (Optimizearr, another tool, the arr), what the arr said
while it waited (kept by queue-clean per download), one hint, and loops already imported since (a season pack) left
out. Offline. Run: python3 -m unittest discover -s tests -v"""
import json, os, sys, time, unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.dirname(HERE))
import _testenv  # noqa: E402,F401  each test starts clean (tests/_testenv.py)
import arrtool as T  # noqa: E402
import service as S  # noqa: E402
import test_features as F  # noqa: E402
import test_adversarial as RV  # noqa: E402

TBA = "Episode has a TBA title and recently aired"


def grab(dl, ep, rel, h=-30):
    return {"eventType": "grabbed", "date": F.utc(hours=h), "downloadId": dl, "seriesId": 7, "episodeId": ep,
            "series": {"title": "Pride and Prejudice (2026)"}, "sourceTitle": rel, "data": {"indexer": "Uindex"}}


def failed(dl, ep, h=-29, msg="Manually marked as failed"):
    return {"eventType": "downloadFailed", "date": F.utc(hours=h), "downloadId": dl, "seriesId": 7, "episodeId": ep,
            "data": {"message": msg}}


def live_pattern():
    """the live loop: episode 1 grabbed four times, each marked failed through the API ~30 min later"""
    h = []
    for k, rel in enumerate(["P.and.P.2026.S01E01.1080p.WEB.H264-CAKES", "P.and.P.2026.S01E01.1080p.WEB.H264-CAKES",
                             "P.and.P.2026.S01E01.1080p.HEVC.x265-MeGusta", "P.and.P.2026.S01E01.1080p.HEVC.x265-MeGusta"]):
        h += [grab(f"A{k}", 101, rel, h=-40 + k), failed(f"A{k}", 101, h=-39.5 + k)]
    return h


class Why(RV.Base):
    def test_live_pattern_says_another_tool_and_the_arrs_message(self):
        self.sonarr.history = live_pattern()
        L = T.grab_loops(self.sonarr, "sonarr", 7, blocks={"A2": TBA, "A3": TBA})
        (x,) = L.values()
        self.assertEqual(x["failed"], 4)
        self.assertEqual(x["episodes"], "S01E01")                    # 1.1.10: the show alone didn't say which
        self.assertEqual(x["why"], [["marked failed through Sonarr's API by another tool or by hand (blocklisted, "
                                     "searched again)", 4]])
        self.assertEqual(x["said"], [TBA])
        self.assertIn("waits for the episode title", x["hint"])
        self.assertIn("Only for bulk season releases", x["hint"])
        self.assertEqual(x["releases"][0], "P.and.P.2026.S01E01.1080p.HEVC.x265-MeGusta")   # latest first

    def test_no_message_seen_points_at_the_other_tool(self):
        self.sonarr.history = live_pattern()
        (x,) = T.grab_loops(self.sonarr, "sonarr", 7).values()
        self.assertIn("another queue cleaner", x["hint"])
        self.assertEqual(x["said"], [])

    def test_our_own_removals_are_named(self):
        self.sonarr.history = live_pattern()
        ours = {"A0": "queue-clean, stalled", "A1": "queue-clean, stalled"}
        (x,) = T.grab_loops(self.sonarr, "sonarr", 7, ours=ours).values()
        self.assertEqual(dict((w, c) for w, c in x["why"])["removed by Optimizearr: queue-clean, stalled"], 2)

    def test_other_failure_text_and_plain_disappearance(self):
        self.sonarr.history = [grab("B0", 102, "r0"), failed("B0", 102, msg="Download client error"),
                               grab("B1", 102, "r1"), grab("B2", 102, "r2")]
        (x,) = T.grab_loops(self.sonarr, "sonarr", 7).values()
        why = dict((w, c) for w, c in x["why"])
        self.assertEqual(why["Sonarr: Download client error"], 1)
        self.assertEqual(why["left the queue with no import and no failure recorded (removed without a blocklist, "
                             "or by the client)"], 2)

    def test_hint_follows_the_classifier(self):
        self.assertIn("samples", T.grab_loop_hint("radarr", ["Sample"], []))
        self.assertIn("executable", T.grab_loop_hint("radarr", ["Caution: Found executable file with extension: "
                                                                 "'.exe'"], []))
        self.assertIn("upgrades", T.grab_loop_hint("radarr", ["Not an upgrade for existing movie file(s)"], []))
        self.assertEqual(T.grab_loop_hint("radarr", [], []), "")


class StillQueued(RV.Base):
    def test_downloads_waiting_in_the_queue_are_no_loop(self):
        self.sonarr.history = [grab(f"Q{k}", 101, f"r{k}", h=-1) for k in range(8)]
        q = [f"Q{k}" for k in range(8)]
        self.assertEqual(T.grab_loops(self.sonarr, "sonarr", 7, queued=q), {})
        self.assertEqual(T.grab_loops(self.sonarr, "sonarr", 7, queued=q[2:]), {})       # two gone: not yet a loop
        (x,) = T.grab_loops(self.sonarr, "sonarr", 7, queued=q[3:]).values()
        self.assertEqual((x["grabs"], x["failed"]), (8, 3))


class Resolved(RV.Base):
    def test_season_pack_import_ends_the_episode_loops(self):
        h = live_pattern()
        # a season pack, another download, imported after the last failed grab: the loop is over
        h.append(grab("PACK", 101, "P.and.P.2026.S01.1080p.WEB.H264-CAKES", h=-20))
        h.append({"eventType": "downloadFolderImported", "date": F.utc(hours=-19), "downloadId": "PACK",
                  "seriesId": 7, "episodeId": 101})
        self.sonarr.history = h
        self.assertEqual(T.grab_loops(self.sonarr, "sonarr", 7), {})

    def test_import_before_the_last_failure_keeps_the_loop(self):
        h = live_pattern()
        h.append({"eventType": "downloadFolderImported", "date": F.utc(hours=-45), "downloadId": "OLD",
                  "seriesId": 7, "episodeId": 101})
        self.sonarr.history = h
        self.assertEqual(len(T.grab_loops(self.sonarr, "sonarr", 7)), 1)

    def test_resolved_loop_no_longer_stops_a_research(self):
        now = F.utc
        hist = [{"eventType": "grabbed", "date": now(hours=-10 + k), "downloadId": f"L{k}", "movieId": 2,
                 "movie": {"title": "Hacksaw Ridge"}} for k in range(4)]
        self.radarr.history = hist
        cfg = T.queue_clean_settings(self.model)
        self.radarr.queue = [F.blocked(9, "No files found are eligible for import", downloadId="L3", movieId=2)]
        rows = T.queue_clean(self.model, "radarr", self.radarr, "radarr", cfg, {}, time.time(), {"loops_on": True})
        self.assertIn("no_research", rows[0])
        self.radarr.history = hist + [{"eventType": "downloadFolderImported", "date": now(hours=-1),
                                       "downloadId": "OTHER", "movieId": 2}]
        rows = T.queue_clean(self.model, "radarr", self.radarr, "radarr", cfg, {}, time.time(), {"loops_on": True})
        self.assertNotIn("no_research", rows[0])


class Messages(RV.Base):
    def test_queue_clean_keeps_the_arrs_message_per_download(self):
        self.sonarr.history = live_pattern()
        self.sonarr.queue = []
        self.radarr.queue = [F.blocked(9, "Not an upgrade for existing movie file(s)", downloadId="Q1", movieId=2)]
        self.run_cmd(T.cmd_queue_clean, apply=False, hold_not_upgrade="")
        with open(os.path.join(self.model.state_dir, "queue-messages.json")) as fh:
            d = json.load(fh)
        self.assertEqual(d["radarr"]["Q1"]["msg"], "Not an upgrade for existing movie file(s)")
        # later runs keep it after the download leaves the queue, until grab_loop_days pass
        self.radarr.queue = []
        self.run_cmd(T.cmd_queue_clean, apply=False, hold_not_upgrade="")
        with open(os.path.join(self.model.state_dir, "queue-messages.json")) as fh:
            self.assertIn("Q1", json.load(fh)["radarr"])

    def test_prune_by_age_and_size(self):
        t = time.time()
        old = T.utc_from_ts(t - 9 * 86400).isoformat(timespec="seconds")
        new = T.utc_from_ts(t).isoformat(timespec="seconds")
        d = {"r": {"A": {"msg": "x" * 500, "at": new}, "B": {"msg": "y", "at": old}, "C": "junk"}, "s": "junk"}
        out = T.queue_messages_prune(d, 7, t)
        self.assertEqual(list(out), ["r"])
        self.assertEqual(list(out["r"]), ["A"])
        self.assertEqual(len(out["r"]["A"]["msg"]), 200)

    def test_block_message_is_the_first_text(self):
        self.assertEqual(T.queue_block_message([{"statusMessages": [{"title": "f", "messages": ["", TBA]}]}]), TBA)
        self.assertEqual(T.queue_block_message([{"statusMessages": "junk"}, {}]), "")


class Ours(RV.Base):
    def test_journals_name_queue_clean_and_the_page(self):
        jd = T.state_path(self.model, "journals", "x")
        os.makedirs(os.path.dirname(jd), exist_ok=True)
        at = T.now().isoformat()
        with open(T.state_path(self.model, "journals", "queue-clean-20990101-000000.jsonl"), "w") as fh:
            fh.write(json.dumps({"at": at, "instance": "sonarr", "method": "DELETE", "path": "/queue/1", "phase": "ok",
                                 "old": {"downloadId": "abc", "category": "stalled", "detail": "no seeds"}}) + "\n")
        j = T._ActJournal(T.state_path(self.model, "journals", f"actions-{T.now():%Y%m%d}.jsonl"),
                          "Remove from queue + blocklist: sonarr: X", {"downloadId": "DEF"})
        j.write("sonarr", "DELETE", "/queue/2?removeFromClient=true", None, phase="ok")
        j = T._ActJournal(T.state_path(self.model, "journals", f"actions-{T.now():%Y%m%d}.jsonl"),
                          "Remove from queue, keep the torrent: sonarr: Y", {"downloadId": "FED"})
        j.write("sonarr", "DELETE", "/queue/3?removeFromClient=false", None, phase="ok")
        ours = T.loop_our_removals(self.model, 7)
        self.assertEqual(ours["FED"], "the page's Remove from the queue, keep the torrent…")   # decision 7
        self.assertEqual(ours["ABC"], "queue-clean, stalled (no seeds)")
        self.assertEqual(ours["DEF"], "the page's Remove and blocklist…")


class Page(unittest.TestCase):
    def test_why_column_escaped(self):
        rep = {"at": "x", "rows": [], "grab_loops": [{
            "title": "<b>P</b>", "instance": "binhex-sonarr", "grabs": 4, "imported": 0, "app_name": "Sonarr",
            "releases": ["r1", "r2", "r3", "r4"], "why": [["marked failed through Sonarr's API <x>", 4], "junk"],
            "said": [TBA, 5], "hint": "Set Episode Title Required <i>"}]}
        page = S.render_queue(rep, "report only", "cmd")
        self.assertIn("marked failed through Sonarr&#x27;s API &lt;x&gt; ×4", page)
        self.assertIn(f"Sonarr said: {TBA}", page)
        self.assertIn("Set Episode Title Required &lt;i&gt;", page)
        self.assertIn("r3", page)
        self.assertNotIn("r4", page)
        self.assertNotIn("<b>P</b>", page)

    def test_old_report_without_reasons(self):
        rep = {"at": "x", "rows": [], "grab_loops": [{"title": "P", "instance": "s", "grabs": 4, "imported": 0,
                                                      "releases": ["a"]}]}
        self.assertIn("unknown", S.render_queue(rep, "report only", "cmd"))


if __name__ == "__main__":
    unittest.main()
