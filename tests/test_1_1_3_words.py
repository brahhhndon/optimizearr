"""1.1.3's last fixes, the words that said something untrue: a bonus shown as a rank (A4), x265 "never" replacing a
lossless movie (A3), a queue run that "removed downloads" and removed none (A7), the notification URL's sentences (A8),
x264 the search "shrinks" (A10), "0 grabbed" where a grab can't be known (A11), the size bar's color (A12), Score
override's list (B6) and a Cloudflare cache that doesn't answer (B10)."""
import datetime
import json
import os
import re
import tempfile
import unittest
from html import unescape

from tests import _testenv  # noqa: F401
import arrtool as T
import service as S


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

    def test_a_rank_the_old_report_did_not_keep_is_said_so(self):
        rep = S.clean_report("upgrades", upgrades(
            [imp(1, BONUS, "(no rank)")], [["(no rank) -> " + BONUS, 626], ["(no rank) -> x265 QxR", 33]], imports=900))
        v = rep["instances"]["radarr"]
        self.assertEqual(v["recent"][0]["tier"], S.RANK_NOT_KEPT)
        self.assertEqual(v["moves"], [["(no rank) -> " + S.RANK_NOT_KEPT, 626], ["(no rank) -> x265 QxR", 33]])
        w = words(S.render_upgrades(rep))
        self.assertNotIn(BONUS, w)
        self.assertIn("The next Upgrade report names the rank.", w)


if __name__ == "__main__":
    unittest.main()
