"""1.0.8 item 8: a suggested rank for a new release group from local data only (its grabs' codec, source and size an
hour, the sizes of the groups you rank, the LQ title patterns in data/tiers.json). Shown beside the rank list; picked
in it only when the evidence is strong; never staged on its own; never a top rank. Offline; made-up names only."""
import datetime, json, os, re, sys, unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.dirname(HERE))
import _testenv  # noqa: E402,F401
import arrtool as T  # noqa: E402
import service as S  # noqa: E402
import test_adversarial as RV  # noqa: E402
from test_ux16_report_settings import frow, selected  # noqa: E402

with open(os.path.join(os.path.dirname(HERE), "data", "tiers.json")) as fh:
    D = json.load(fh)


def ev(title, gbh=None, app="radarr", runtime=60):
    return T.grab_evidence("lib", app, title, gbh * 1e9 * runtime / 60 if gbh else None, runtime)


def x265(n, gbh=3.0, src="WEB-DL"):
    return [ev(f"Film.{i}.2024.1080p.{src}.DDP5.1.x265-ZZNEW", gbh) for i in range(n)]


class Evidence(unittest.TestCase):
    def test_reads_codec_source_and_size_an_hour(self):
        e = ev("Film.2024.1080p.BluRay.DTS.x264-ZZNEW", 4.0)
        self.assertEqual((e["codec"], e["source"], e["res"], e["gbh"]), ("x264", "bluray", 1080, 4.0))
        self.assertEqual(ev("Film.2024.2160p.UHD.BluRay.REMUX.HEVC-ZZNEW", 30)["source"], "remux")

    def test_no_size_an_hour_for_a_pack_or_without_a_runtime(self):
        self.assertIsNone(T.grab_evidence("lib", "sonarr", "Show.S01.1080p.WEB-DL.x265-ZZNEW", 20e9, 45)["gbh"])
        self.assertIsNone(T.grab_evidence("lib", "radarr", "Film.2024.1080p.WEB-DL.x265-ZZNEW", 2e9, None)["gbh"])
        self.assertIsNone(T.grab_evidence("lib", "radarr", "Film.2024.1080p.WEB-DL.x265-ZZNEW", None, 90)["gbh"])


class Estimate(unittest.TestCase):
    def test_strong_x265(self):
        r = T.estimate_rank(D, "ZZNEW", x265(3))
        self.assertEqual((r["tier"], r["strong"]), ("mid", True))
        self.assertEqual(r["basis"], "3 grabs: x265 WEB-DL, about 3 GB/h")
        self.assertTrue(T.estimate_words(r).startswith("Suggested: x265 Tier 7 (based on 3 grabs: x265 WEB-DL, "
                                                       "about 3 GB/h)"), T.estimate_words(r))

    def test_thin_evidence_is_not_strong(self):
        r = T.estimate_rank(D, "ZZNEW", x265(2))
        self.assertEqual((r["tier"], r["strong"]), ("mid", False))
        self.assertTrue(T.estimate_words(r).startswith("Suggested rank: not enough to suggest (based on 2 grabs"))
        # three grabs with no size can't show a consistent size
        r = T.estimate_rank(D, "ZZNEW", [ev(f"Film.{i}.2024.1080p.WEB-DL.x265-ZZNEW") for i in range(3)])
        self.assertFalse(r["strong"])

    def test_conflicting_codecs_suggest_nothing(self):
        r = T.estimate_rank(D, "ZZNEW", x265(3) + [ev("Film.2024.1080p.BluRay.x264-ZZNEW", 3.0)])
        self.assertIsNone(r["tier"])
        self.assertFalse(r["strong"])
        self.assertIn("mix x264 and x265", T.estimate_words(r))

    def test_conflicting_sizes_or_sources_are_not_strong(self):
        r = T.estimate_rank(D, "ZZNEW", x265(2, 3.0) + x265(1, 0.5))
        self.assertEqual((r["tier"], r["strong"]), ("compact", False))      # leans to the lower rank
        r = T.estimate_rank(D, "ZZNEW", x265(2) + x265(1, src="BluRay"))
        self.assertFalse(r["strong"])

    def test_size_norms_from_the_groups_you_rank(self):
        norms = {"lib": [{"tier": "qxr", "res": 1080, "codec": "x265", "n": 9, "median": 3.5},
                         {"tier": "compact", "res": 1080, "codec": "x265", "n": 9, "median": 1.0}]}
        self.assertEqual(T.estimate_rank(D, "ZZNEW", x265(3, 1.3), norms)["tier"], "compact")
        self.assertEqual(T.estimate_rank(D, "ZZNEW", x265(3, 2.6), norms)["tier"], "mid")

    def test_never_a_top_rank(self):
        # however big, an x264 encode is at most x264 Tier 2 (or no rank: 1.0.9 gives big unknown x264 Bluray
        # releases the other-group lift, and the files you have keep Large x264)
        norms = {"lib": [{"tier": "t1", "res": 1080, "codec": "x264", "n": 9, "median": 5.0},
                         {"tier": "t3", "res": 1080, "codec": "x264", "n": 9, "median": 1.5}]}
        x264 = [ev(f"Film.{i}.2024.1080p.BluRay.x264-ZZNEW", 4.8) for i in range(3)]
        self.assertEqual(T.estimate_rank(D, "ZZNEW", x264, norms)["tier"], "t2")
        big = [ev(f"Film.{i}.2024.1080p.BluRay.x264-ZZNEW", 6.0, runtime=120) for i in range(3)]
        r = T.estimate_rank(D, "ZZNEW", big, norms)
        self.assertEqual(r["tier"], "none")
        self.assertIn("with no rank the files you already have keep Large x264 (2450) and its new Bluray releases get "
                      "the other-group lift (1200, under every ranked x264 group); an x264 rank would score its "
                      "releases higher but its files lower", r["why"])
        self.assertNotIn("already score Large", r["why"])
        for n in (1, 3, 9):
            for g in (0.3, 3, 12):
                r = T.estimate_rank(D, "ZZNEW", x265(n, g), norms)
                self.assertIn(r["tier"], T.ESTIMATE_TIERS)

    def test_lq_title_pattern(self):
        nm, _ = D["lq_title"][0]
        r = T.estimate_rank(D, "ZZNEW", [ev(f"Film.{i}.2024.1080p.WEB-DL.x264.{nm}-ZZNEW", 2) for i in range(3)])
        self.assertEqual((r["tier"], r["strong"]), ("lq", True))
        self.assertIn("LQ title pattern", r["why"])

    def test_a_group_a_rank_holds_gets_none(self):
        ranked = D["x265_tiers"]["tigole"]["names"][0]
        self.assertIsNone(T.estimate_rank(D, ranked, x265(5)))
        self.assertIsNone(T.estimate_rank(D, D["x264_groups"]["br1"][0], x265(5)))

    def test_rank_norms_from_size_bands(self):
        q = D["x265_tiers"]["qxr"]["names"][0].lower()
        t1 = D["x264_groups"]["br1"][0].lower()
        bands = {(q, 1080, "x265"): {"rows": [(3.0, None, None)] * 3},
                 (q.upper().lower(), 720, "x265"): {"rows": [(1.0, None, None)] * 2},
                 (t1, 1080, "x264"): {"rows": [(5.0, None, None)] * 6},
                 ("zznew", 1080, "x265"): {"rows": [(9.0, None, None)] * 9}}
        bands[(q, 1080, "x265")]["rows"] += [(4.0, None, None)] * 3
        got = T.rank_norms(D, "radarr", bands)
        self.assertEqual(got, [{"tier": "t1", "res": 1080, "codec": "x264", "n": 6, "median": 5.0},
                               {"tier": "qxr", "res": 1080, "codec": "x265", "n": 6, "median": 4.0}])


def whole(st):
    """a new group's row: its hint, under its name since 1.1.3 (B4), then its buttons"""
    r = frow("newgroups", stage=st)
    return S.stage_hint_html(r) + S.fix_actions(r)


class Page(unittest.TestCase):
    def pick(self, est, example="Film.2024.1080p.WEB-DL.x265-ZZNEW", **kw):
        return S.new_group_pick("ZZNEW", dict({"example": example, "estimate": est}, **kw))

    def test_strong_is_picked_with_words_and_what_if(self):
        st = self.pick(T.estimate_rank(D, "ZZNEW", x265(3)))
        self.assertEqual(st["default"], "mid")
        html = whole(st)
        self.assertEqual(selected(html), "mid")
        self.assertIn("class='stagehint mut'>Suggested: x265 Tier 7 (based on 3 grabs: x265 WEB-DL, about 3 GB/h)",
                      html)
        self.assertIn("href='/what-if?group=ZZNEW&amp;tier=mid'", html)
        # still the owner's press, on the Ladder (1.1.2), where leaving it unranked stays in the list
        self.assertIn("href='/ladder?group=ZZNEW&amp;tier=mid#lmove'", html)

    def test_thin_evidence_starts_on_pick_a_rank(self):
        st = self.pick(T.estimate_rank(D, "ZZNEW", x265(2)))
        html = whole(st)
        self.assertEqual(selected(html), "")
        self.assertIn("not enough to suggest", html)

    def test_conflicting_evidence_starts_on_pick_a_rank(self):
        st = self.pick(T.estimate_rank(D, "ZZNEW", x265(3) + [ev("Film.2024.1080p.BluRay.x264-ZZNEW", 3.0)]),
                       example="Film.2024.1080p.WEB-DL.x265-ZZNEW")
        html = whole(st)
        self.assertEqual(selected(html), "")
        self.assertIn("not enough to suggest", html)
        self.assertNotIn("/what-if?", html)

    def test_leave_unranked_is_said_never_picked(self):
        big = [ev(f"Film.{i}.2024.1080p.BluRay.x264-ZZNEW", 6.0, runtime=120) for i in range(3)]
        st = self.pick(T.estimate_rank(D, "ZZNEW", big), example="Film.2024.1080p.BluRay.x264-ZZNEW")
        html = whole(st)
        self.assertEqual(selected(html), "")
        self.assertIn("leave it unranked (scores 0)", html)

    def test_a_watcher_suggestion_wins(self):
        st = self.pick(T.estimate_rank(D, "ZZNEW", x265(3)), known=["TRaSH: LQ"])
        self.assertEqual(st["default"], "lq")
        self.assertNotIn("hint", st)

    def test_a_group_ranked_since_the_report_gets_no_estimate(self):
        ranked = D["x265_tiers"]["tigole"]["names"][0]
        est = T.estimate_rank(D, "ZZNEW", x265(3))
        st = S.new_group_pick(ranked, {"example": "Film.2024.1080p.WEB-DL.x265-X", "estimate": est})
        self.assertEqual(st["default"], "")
        self.assertNotIn("hint", st)

    def test_odd_or_tampered_estimates_are_ignored_and_escaped(self):
        st = self.pick({"tier": "prof", "strong": True, "basis": "x"})        # a top rank is never taken
        self.assertEqual(st["default"], "")
        self.assertNotIn("hint", st)
        st = self.pick({"tier": "mid", "strong": True, "basis": "<b>x</b>", "why": "<i>"})
        html = whole(st)
        self.assertNotIn("<b>x</b>", html)
        self.assertIn("&lt;b&gt;x&lt;/b&gt;", html)
        self.assertEqual(self.pick("nonsense")["default"], "")


class GroupsReport(RV.Base):
    def test_report_carries_the_estimate(self):
        when = (datetime.datetime.utcnow() - datetime.timedelta(days=1)).strftime("%Y-%m-%dT%H:%M:%SZ")
        item = self.radarr.items[0]
        rt = item.get("runtime") or 0
        self.assertTrue(rt, "the fake movie needs a runtime")
        self.radarr.history = [{"eventType": "grabbed", "date": when, "movieId": item["id"],
                                "sourceTitle": f"Film.{i}.2024.1080p.WEB-DL.DDP5.1.x265-ZZNEWGRP",
                                "data": {"size": str(int(3.0e9 * rt / 60))}} for i in range(3)]
        self.sonarr.history = []
        rc, out = self.run_cmd(T.cmd_groups_report, days=30)
        rep = RV.load(os.path.join(self.model.state_dir, "groups-report.json"))
        row = rep["groups"][0]
        self.assertEqual(row["group"], "ZZNEWGRP", out)
        self.assertNotIn("ev", row)
        self.assertEqual((row["estimate"]["tier"], row["estimate"]["strong"]), ("mid", True), row)
        self.assertIn("Suggested: x265 Tier 7 (based on 3 grabs", out)

    def test_never_compact_while_a_library_ranks_small_files_first(self):
        """1.2.5: Tier 8 compact is the top rank there, and an estimate never suggests a top rank"""
        when = (datetime.datetime.utcnow() - datetime.timedelta(days=1)).strftime("%Y-%m-%dT%H:%M:%SZ")
        item = self.radarr.items[0]
        self.radarr.history = [{"eventType": "grabbed", "date": when, "movieId": item["id"],
                                "sourceTitle": f"Film.{i}.2024.1080p.WEB-DL.DDP5.1.x265-ZZNEWGRP",
                                "data": {"size": str(int(0.5e9 * item["runtime"] / 60))}} for i in range(3)]
        self.sonarr.history = []

        def est():
            self.run_cmd(T.cmd_groups_report, days=30)
            e = RV.load(os.path.join(self.model.state_dir, "groups-report.json"))["groups"][0]["estimate"]
            return e["tier"], e["strong"], e["why"]
        self.assertEqual(est()[:2], ("compact", True))
        self.model.c["instances"]["sonarr"]["score_overrides"] = {"compact": 5200, "qxr": 3200}
        self.assertEqual(est(), (None, False, "small x265 encodes, the top rank in sonarr: pick it yourself"))


if __name__ == "__main__":
    unittest.main()
