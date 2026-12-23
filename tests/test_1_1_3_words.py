"""1.1.3's last fixes, the words that said something untrue: a bonus shown as a rank (A4), x265 "never" replacing a
lossless movie (A3), a queue run that "removed downloads" and removed none (A7), the notification URL's sentences (A8),
x264 the search "shrinks" (A10), "0 grabbed" where a grab can't be known (A11), the size bar's color (A12), Score
override's list (B6) and a Cloudflare cache that doesn't answer (B10)."""
import datetime
import json
import os
import re
import sys
import tempfile
import unittest
from html import unescape

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.dirname(HERE))
import _testenv  # noqa: E402,F401
import arrtool as T  # noqa: E402
import service as S  # noqa: E402


def words(h):
    return re.sub(r"\s+", " ", unescape(re.sub(r"<[^>]+>", " ", h))).strip()


BONUS = "x265 Bluray source"
AT = "2026-12-20T10:00:00Z"


def ev(names, score=3800):
    return {"customFormatScore": score, "customFormats": [{"name": n} for n in names]}


def imp(i, tier, old, formats=None, gained=None, lost=None):
    r = {"key": i, "item": i, "title": f"Film {i}", "date": AT, "release": f"Film.{i}.2020.1080p.BluRay.x265-GRP",
         "change": "up", "score": 3860, "old_score": 3700, "tier": tier, "old_tier": old, "by": "arr"}
    if formats is not None:
        r.update(formats=formats, gained=gained or [], lost=lost or [])
    return r


def upgrades(rows, moves, imports=None, flagged=()):
    return {"at": AT, "days": 30, "instances": {"radarr": {
        "app": "radarr", "imports": len(rows) if imports is None else imports, "counts": {"up": len(rows)},
        "moves": moves, "flagged": list(flagged), "recent": rows}}}


class RankIsARank(unittest.TestCase):
    """A4: "x265 Bluray source" is a bonus: it never takes the rank's place"""
    RANKS = T.rank_format_names(S.tiers_data())

    def test_the_event_with_both_gives_the_rank(self):
        for names in ([BONUS, "x265 QxR"], ["x265 QxR", BONUS], ["Season pack (prefer)", BONUS, "x265 QxR"]):
            self.assertEqual(T._arr_score(ev(names), self.RANKS), (3800, "x265 QxR"))
        for bonus in (BONUS, BONUS + " (trusted group)", "x265 (HDR)", "QxR low-bitrate encoders",
                      "Large x264 (Tier 1)", "x264 Bluray source"):
            self.assertEqual(T._arr_score(ev([bonus]), self.RANKS), (3800, None), bonus)

    def test_every_shipped_rank_is_one_and_others_ranks_stay(self):
        d = S.tiers_data()
        for cf in [v["cf"] for v in d["x265_tiers"].values()] + list(d["x264_tier_cf"].values()) + [
                "x265 Sev", "HEVC WEB-DL (untouched)", "WEB Tier 01", "LQ groups (last resort)", "Your rank: Mine"]:
            self.assertEqual(T.rank_of_formats([BONUS, cf], self.RANKS), cf)

    def test_an_old_report_shows_the_real_rank(self):
        rows = [imp(1, BONUS, "x265 QxR", ["Season pack (prefer)", BONUS, "x265 QxR"], [BONUS]),
                imp(2, BONUS, "(no rank)", [BONUS, "x265 Sartre"], [BONUS, "x265 Sartre"]),
                imp(3, "x264 Tier 1", BONUS, ["x264 Tier 1"], ["x264 Tier 1"], [BONUS, "x265 QxR"])]
        moves = [["x265 QxR -> " + BONUS, 1], ["(no rank) -> " + BONUS, 1], [BONUS + " -> x264 Tier 1", 1]]
        chain = [dict(date=AT, tier=BONUS, old_tier="x265 QxR", score=1, change="up")]
        rep = S.clean_report("upgrades", upgrades(rows, moves, flagged=[{"key": 1, "title": "Film 1", "chain": chain,
                                                                         "flags": ["score went down"]}]))
        v = rep["instances"]["radarr"]
        self.assertEqual([(r["old_tier"], r["tier"]) for r in v["recent"]],
                         [("x265 QxR", "x265 QxR"), ("(no rank)", "x265 Sartre"), ("x265 QxR", "x264 Tier 1")])
        self.assertEqual(sorted(v["moves"]), [["(no rank) -> x265 Sartre", 1], ["x265 QxR -> x264 Tier 1", 1],
                                              ["x265 QxR -> x265 QxR", 1]])
        self.assertEqual(v["flagged"][0]["chain"][0]["tier"], "x265 QxR")
        self.assertEqual(S.clean_report("upgrades", rep), rep)
        h = S.render_upgrades(upgrades(rows[:1], moves[:1]))
        self.assertIn(f"<div class=mut>+{BONUS}</div>", h)              # the bonus is the reason, not the rank
        self.assertNotIn(f">{BONUS}<", h)
        h = S.render_recent_upgrades(S.recent_upgrades_feed(rep), datetime.datetime(2026, 12, 21), {"radarr": {}})
        self.assertIn("+" + BONUS, h)
        self.assertNotIn(f">{BONUS}<", h)

    def test_a_garbled_report_still_reads(self):
        row = dict(imp(1, BONUS, BONUS, ["x265 QxR"], [BONUS]), key=[1], date={"a": 1}, gained=5, lost="x")
        S.render_upgrades(upgrades([row], [[["x"], 1], [BONUS, "y"]], flagged=[{"key": {}, "title": "F", "chain": [
            dict(row, date=[2])]}]))

    def test_a_rank_the_old_report_did_not_keep_is_said_so(self):
        rep = S.clean_report("upgrades", upgrades(
            [imp(1, BONUS, "(no rank)")], [["(no rank) -> " + BONUS, 626], ["(no rank) -> x265 QxR", 33]], imports=900))
        v = rep["instances"]["radarr"]
        self.assertEqual(v["recent"][0]["tier"], S.RANK_NOT_KEPT)
        self.assertEqual(v["moves"], [["(no rank) -> " + S.RANK_NOT_KEPT, 626], ["(no rank) -> x265 QxR", 33]])
        w = words(S.render_upgrades(rep))
        self.assertNotIn(BONUS, w)
        self.assertIn("The next Upgrade report names the rank.", w)


class LosslessCopy(unittest.TestCase):
    """A3: a few top x265 ranks still score in a Lossless copy, so the words never say x265 can't replace the file"""

    def test_the_ranks_named_are_the_ones_the_data_scores(self):
        d = S.tiers_data()
        zero = d["variants"]["Lossless"]["zero_tiers"]
        top = [v["cf"][len("x265 "):] for k, v in d["x265_tiers"].items() if k not in zero]
        self.assertTrue(top)
        said = f"the top x265 ranks ({', '.join(top)})"
        self.assertEqual(S.lossless_top_words(), said)
        texts = [S.prefs_copy_words({"name": "Lossless"}), " ".join(S.WIZ_LOSSLESS), " ".join(S.WIZ_FILES_KEEP)] + [
            " ".join(lines) for k, _n, lines in S.WIZ_PRESETS if k in ("small", "keep")]
        for t in texts:
            self.assertIn(said, t)
            self.assertNotIn("x265 never replaces", t)
            self.assertNotIn("{top}", t)
            self.assertNotIn("won't swap", t)
        self.assertIn("Lower x265 ranks score 0.", texts[0])
        self.assertNotIn("score nothing, so lossy", texts[0])


class QueueRun(unittest.TestCase):
    """A7: what the last queue check did, counted from its own rows"""

    def test_counts_not_the_switch(self):
        rows = [{"waiting": True, "removed": False}] * 23
        n = S.queue_run_counts(rows)
        self.assertEqual(S.queue_run_words(True, n), "That run removed none. 23 are waiting.")
        rows += [{"removed": True}, {"removed": True}, {"error": "no answer"}]
        self.assertEqual(S.queue_run_words(True, S.queue_run_counts(rows)),
                         "That run removed 2 downloads. 1 couldn't be removed. 23 are waiting.")
        self.assertEqual(S.queue_run_words(True, S.queue_run_counts([])), "That run removed none.")
        self.assertEqual(S.queue_run_words(False, n), "That run removed nothing.")

    def test_a_filter_does_not_change_the_count(self):
        row = {"instance": "radarr", "id": 1, "title": "Film.2020.1080p.x265-GRP", "reason": "stalled", "waiting": True,
               "removed": False}
        rep = {"at": AT, "applied": True, "rows": [row, dict(row, id=2, instance="sonarr")], "unreachable": []}
        got = S.filter_queue(rep, {"lib": "radarr"})[0]
        self.assertEqual(len(got["rows"]), 1)
        w = words(S.render_queue(got, None, "cmd"))
        self.assertIn("That run removed none. 2 are waiting.", w)
        self.assertNotIn("That run removed downloads", w)

    def test_the_older_reports_say_their_date(self):
        self.assertEqual(S.when_date("2026-12-20T21:05:00"), "Dec 20 21:05")
        self.assertEqual(S.when_date(None), "the last check")


class SecretUrl(unittest.TestCase):
    """A8: the sentences a find-and-replace broke"""

    def test_no_broken_sentence_left(self):
        src = _testenv.service_source()
        self.assertNotIn("never changed anything in the settings", src)
        self.assertNotIn("settings file is created once", src)
        self.assertNotIn("config file is created once", src)
        self.assertIn("so it is never saved in the settings file", src)
        self.assertIn("saved in one go", S.WIZ_SAVE_STEPS)


class StorageHeadline(unittest.TestCase):
    """A10: the x264 in libraries the search covers is a size, never a promise"""
    F = [{"lib": "a", "app": "radarr", "size": int(30e9), "codec": "x264"},
         {"lib": "b", "app": "radarr", "size": int(10e9), "codec": "x264"},
         {"lib": "b", "app": "radarr", "size": int(5e9), "codec": "x265"}]

    @staticmethod
    def libs(a, b):
        return {"a": {"mode": a}, "b": {"mode": b}}

    def test_every_mix(self):
        w = words(S.storage_hogs_summary(self.F, self.libs("tiered", "protect"), (int(2e9), 30)))
        self.assertIn("40 GB of it is x264: 30 GB in libraries the upgrade search covers, and 10 GB in libraries "
                      "it doesn't search", w)
        self.assertIn("The upgrades after its searches saved 2 GB in 30 days.", w)
        for libs in (self.libs("tiered", "tiered"), self.libs("protect", "protect"), None, {}):
            self.assertNotIn("shrink", words(S.storage_hogs_summary(self.F, libs)))
        self.assertIn("x264, in libraries the upgrade search covers", words(
            S.storage_hogs_summary(self.F, self.libs("tiered", "tiered"))))
        # no library is searched: nothing about the search's savings
        self.assertNotIn("saved", words(S.storage_hogs_summary(self.F, self.libs("protect", "protect"), (5, 30))))

    def test_saved_only_when_something_was(self):
        self.assertIsNone(S.upgrade_search_saved(None))
        rep = {"days": 30, "instances": {"a": {"sweep": {"saved": -5}}, "b": {"sweep": None}}}
        self.assertIsNone(S.upgrade_search_saved(rep))
        rep["instances"]["b"]["sweep"] = {"saved": 9}
        self.assertEqual(S.upgrade_search_saved(rep), (4, 30))


class GrabsThatCantBeKnown(unittest.TestCase):
    """A11: Radarr/Sonarr's own search grabs later, so the log can't say "0 grabbed" """
    NOW = datetime.datetime(2026, 12, 20, 12, 0, 0)

    def state(self, results):
        d = tempfile.mkdtemp()
        with open(os.path.join(d, "sweep-history.jsonl"), "w") as fh:
            for i, r in enumerate(results):
                fh.write(json.dumps({"at": f"2026-12-20T10:{i:02d}:00", "instance": "radarr", "id": i, "title": f"F{i}",
                                     "result": r, "lane": "x264"}) + "\n")
        return d

    def act(self, results, imported=None):
        a = S.sweep_activity(self.state(results), now=self.NOW)
        if imported is not None:
            a["imported"] = {"radarr": {"upgrades": imported, "searches": len(results), "yield_days": 3, "days": 33}}
        return a

    def test_known_or_not(self):
        self.assertIsNone(S.known_grabs(["searched", "nothing"]))
        self.assertEqual(S.known_grabs(["nothing"]), 0)
        self.assertEqual(S.known_grabs(["searched", "grabbed"]), 1)
        self.assertEqual(S.known_grabs([]), 0)

    def test_upgrade_search(self):
        a = self.act(["searched"] * 4, 3)
        self.assertEqual(S.search_totals_words(a), "4 searches, 3 upgrades imported after them")
        h = words(S.render_sweep_activity(a))
        self.assertNotIn("grabbed", h)
        self.assertIn("radarr 4 3 -", h)
        self.assertEqual(S.search_totals_words(self.act(["searched"] * 4)), "4 searches")
        self.assertEqual(S.search_totals_words(self.act(["searched"] * 4, 0)),
                         "4 searches, no upgrade imported after them yet")
        self.assertEqual(S.search_totals_words(self.act(["nothing", "grabbed"])), "2 searches, 1 grabbed")
        st = {"sweep": {"state": "running", "enabled": True}}
        self.assertNotIn("no better copy", S.search_summary_html(st, self.act(["searched"] * 4)))

    def test_tasks_and_last_night(self):
        for results, known in ((["searched"] * 3, False), (["nothing"] * 3, True)):
            day = S.sweep_day_counts(self.state(results), self.NOW)
            self.assertEqual((day["searches"], day["grabs"]), (3, 0 if known else None))
            h = S.render_sweep_task({"sweep": {"state": "waiting", "enabled": True, "reason": "parity check is running",
                                               "waiting_on": "parity"}, "sweep_day": day, "jobs": {}})
            self.assertEqual("grabs <span" in h, known)
            self.assertIn(f"<td colspan={6 if known else 5} class=mut>", h)
            self.assertEqual(h.count("<th"), 6 if known else 5)
        night = [{"at": "2026-12-20T03:00:00", "instance": "radarr", "title": "F", "result": "searched"}]
        ev_ = S.overnight_events([], {}, [], self.NOW, night)[0]
        self.assertEqual([e["what"] for e in ev_ if e["kind"] == "upgrade search"], ["Upgrade search: 1 title searched"])


class SizeBarAndOverride(unittest.TestCase):
    """A12 and B6"""

    def test_the_bar_is_gray(self):
        src = _testenv.service_source()
        self.assertNotIn("amber to the right", src)
        self.assertIn("gray to the right bigger", src)
        with open(os.path.join(os.path.dirname(S.__file__), "ui", "css", "13-settings-1.0.6.css")) as fh:
            self.assertIn(".sgrow{color:var(--x264)}", fh.read())     # the gray the words name

    def test_score_override_is_two_sentences(self):
        src = _testenv.service_source()
        self.assertNotIn("Other scores that differ from the default", src)
        self.assertIn("Leave it blank to remove your", src)


class CloudflareDown(unittest.TestCase):
    """B10: a cache that doesn't answer is down, never "a check that isn't set up" """
    RAW = "cannot read the Cloudflare cache's stats at http://cache:8191 (<urlopen error [Errno 61] refused>)"
    G = {"guard": "cloudflare", "state": "wait", "detail": RAW}

    def st(self, *more):
        return {"guards": [self.G, *more], "jobs": {}, "sweep": {
            "enabled": True, "state": "waiting", "reason": self.RAW, "waiting_on": "cloudflare", "waiting_since": AT}}

    def test_the_card(self):
        h = S.guard_gaps_card([self.G])
        self.assertIn("The upgrade search is waiting: the Cloudflare cache doesn't answer</h2>", unescape(h))
        self.assertNotIn("set up", h)
        self.assertNotIn("/settings", h)
        open_, fold = h.split("<details", 1)
        self.assertNotIn("urlopen", open_)
        self.assertIn("&lt;urlopen error", fold)                         # the exact error, folded and escaped
        odd = dict(self.G, detail=self.RAW.replace("<urlopen error [Errno 61] refused>", "HTTP Error 404: Not Found"))
        self.assertIn("answers, but its numbers can't be read", unescape(S.guard_gaps_card([odd])))
        both = unescape(S.guard_gaps_card([{"guard": "mover"}, self.G]))
        self.assertIn("waiting for the mover check, and the Cloudflare cache doesn't answer</h2>", both)
        self.assertIn("can't be read</h2>", unescape(S.guard_gaps_card(
            [{"guard": "queue", "state": "wait", "detail": "cannot read radarr queue (timed out)"}])))
        self.assertNotIn("set up", S.guard_gaps_card([self.G], report_only=True))

    def test_every_page_says_it_plainly(self):
        st = self.st()
        self.assertEqual(S.sweep_wait_list(st)[0][:2], ("cloudflare", S.CF_DOWN))
        self.assertEqual(S.sweep_reason_words("waiting", self.RAW)[2], self.RAW)     # the exact line is kept
        for h in (S.sweep_status_line(st), " ".join(S.sweep_now(st)["reasons"]), " ".join(S.setup_wait_words(st, [self.G]))):
            self.assertNotIn("urlopen", h)
            self.assertIn("the Cloudflare cache doesn't answer", unescape(h))
        t = S.render_safety([self.G], st["sweep"])
        self.assertIn("the cache is down, or a site is backing off", t)
        self.assertNotIn("it says no", t)
        self.assertNotIn("urlopen", words(t))
        self.assertIn("urlopen", t)                                      # on hover

    def test_a_backed_off_site_keeps_its_words(self):
        d = "the Cloudflare cache is backing off example.org (12 min left)"
        self.assertEqual(S.guard_plain(d), d)


if __name__ == "__main__":
    unittest.main()
