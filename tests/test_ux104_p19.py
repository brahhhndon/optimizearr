"""1.0.4 UX, package P19: Ranks and Explain.

- 7.4 (+ext): the Ranks lead says "rank" (no rung), says # is the order and the "Tier N" in a name is only the format's
  name, says the arr replaces a file only for at least the minimum upgrade step more, counts a group on more than one
  rank once (two spellings of one name together) and says plainly where each spelling is.
- 5.17: only the library's own copies (Per-title copies) get a column, each headed by its profile's name; the copies
  it doesn't use fold under the table.
- 1.F53: the Lossless note counts the ranks that score 0 on this library's own ladder.
- 1.F75: the Ranks search filters Suggested ranks too.
- 1.F52: Explain says why Radarr/Sonarr scores a name 0 when the formats match (a name not tied to a title in the
  library); arrtool's explain answer says whether the arr tied it to a title.
- 3.F22: Explain says "no rank matched" and shows its What if link (arrtool's answer has an empty rank for none).
- 5.F11: a movie release pasted into Find is explained in the Radarr libraries only (an episode in Sonarr's), the
  library holding the title first."""
import copy
import html
import json
import os
import re
import subprocess
import tempfile
import time
import sys
import unittest
import urllib.error
import urllib.parse
import urllib.request
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.dirname(HERE))
import _testenv  # noqa: E402,F401  each test starts clean (tests/_testenv.py)
import arrtool as T  # noqa: E402
import service as S  # noqa: E402
from ladder_facts import read  # noqa: E402
import test_container as C  # noqa: E402
import test_decisions as D  # noqa: E402
import test_integration as I  # noqa: E402


def text(h):
    return re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", h))


ROWS = [{"tier": "sev", "cf": "x265 SEV", "kind": "x265", "groups": ["SEV", "Kira"],
         "scores": {"Standard": 4700, "Efficient": 4700, "Lossless": 4700, "Keep": 4700}},
        {"tier": "taoe", "cf": "x265 Tier 5 (TAoE)", "kind": "x265", "groups": ["TAoE"],
         "scores": {"Standard": 3200, "Efficient": 3200, "Lossless": 0, "Keep": 3200}},
        {"tier": "compact", "cf": "x265 Tier 8 compact", "kind": "x265", "groups": ["Vyndros"],
         "scores": {"Standard": 600, "Efficient": 2200, "Lossless": 0, "Keep": 600}},
        {"tier": "t1", "cf": "x264 Tier 1", "kind": "x264", "groups": ["SEV"],
         "scores": {"Standard": 1800, "Efficient": 1800, "Lossless": 1800, "Keep": 1800}},
        {"tier": "lq_soft", "cf": "LQ groups (last resort)", "kind": "last resort", "groups": ["KIRA"],
         "scores": {"Standard": -100, "Efficient": -100, "Lossless": -100, "Keep": -100}}]


def ladder(own=("Keep",), profiles=("1080p",)):
    return {"library": "radarr", "libraries": ["radarr"], "rows": ROWS, "sole": {},
            "variants": ["Efficient", "Lossless", "Keep"], "own": list(own), "profiles": list(profiles),
            "notes": {"Efficient": "stops upgrading at score 2,200", "Lossless": "2 lower x265 ranks on this ladder "
                      "score 0 (lossless audio wins)", "Keep": "upgrades off: the file it has stays"}}


class RanksLead(unittest.TestCase):
    """7.4 (+ext)"""
    def test_one_word_and_true_facts(self):
        lead = S.tiers_lead(ladder(), "radarr", ["Keep"])
        t = text(lead)
        self.assertNotIn("rung", lead)
        self.assertIn("Higher rows win", t)                                 # E32: no "Top = …; # is the order"
        self.assertNotIn("# is the order", t)
        self.assertIn("at least the profile's minimum upgrade step more", t)
        self.assertNotIn("a higher rung appears", t)
        self.assertNotIn("the rank's name says which", t)          # untrue for a group on two x265 ranks
        self.assertIn("Titles on 1080p use the Standard column", t)
        self.assertEqual(t.strip().count(". "), 2)                         # three short sentences: the rest is in the bullets
        notes = " ".join(S.tiers_notes(ladder(), ["Keep"]))
        self.assertIn("“x265 Tier 5 (TAoE)” is the format's name", notes)   # a name on this ladder, not a fixed one
        self.assertIn("Keep for titles on 1080p · Keep", notes)
        self.assertNotIn("is the format's name", " ".join(S.tiers_notes(dict(ladder(), rows=ROWS[:1]), [])))

    def test_two_spellings_are_one_group_said_once(self):
        t = " ".join(S.tiers_notes(ladder(), []))
        self.assertIn("2 groups are on more than one rank (Kira / KIRA, SEV)", t)
        self.assertIn("(for example WEB or disc, x265 or x264)", t)
        self.assertIn("Kira and KIRA are 2 spellings of one name: Kira is on x265 SEV, KIRA is on LQ, last resort.", t)
        self.assertEqual(S.ladder_spellings(ROWS), [[("Kira", "x265 SEV"), ("KIRA", "LQ, last resort")]])

    def test_three_spellings_and_more_names(self):
        rows = [{"tier": "a", "cf": "A", "groups": ["Kira", "Xa", "Ya", "Za"]},
                {"tier": "b", "cf": "B", "groups": ["KIRA", "XA", "YA", "ZA"]},
                {"tier": "c", "cf": "C", "groups": ["kira"]}]
        t = S.tiers_notes({"rows": rows}, [])
        self.assertIn("Kira, KIRA and kira are 3 spellings of one name: Kira is on A, KIRA is on B, kira is on C.", t)
        self.assertEqual(sum("spellings of one name" in x for x in t), 2)
        self.assertIn("… and 2 more names spelled more than one way.", t)

    def test_a_name_is_escaped(self):
        d = dict(ladder(profiles=["<b>x"]))
        lead = S.tiers_lead(d, "<lib>", ["Keep"])
        self.assertNotIn("<b>x", lead)
        self.assertIn("&lt;b&gt;x", lead)
        self.assertIn("&lt;lib&gt;", lead)
        h = S._ladder_scores({"library": "radarr", "scores": d})
        self.assertNotIn("<b>x", h)
        self.assertIn("&lt;b&gt;x · Keep", h)


class OwnColumns(unittest.TestCase):
    """5.17 and 1.F53"""
    def heads(self, d):
        return [(t.text, t.get("title")) for t in read(S._ladder_scores({"library": "radarr", "scores": d})).all("th")][1:]

    def test_only_keep_gets_a_column_named_after_its_profile(self):
        d = ladder(own=["Keep"])
        self.assertEqual(self.heads(d), [("Standard", "1080p"), ("Keep", "1080p · Keep")])
        h = read(S._ladder_scores({"library": "radarr", "scores": d}))
        self.assertIn(d["notes"]["Keep"], h.text)
        self.assertNotIn(d["notes"]["Efficient"], h.text)
        # the copies this library doesn't use, and what each would change, are on Styles
        fold = read(S.ladder_other_variants(d, ["Efficient", "Lossless"], d["notes"]))
        self.assertIn("/settings?tab=libraries", fold.hrefs)
        self.assertEqual([li.text for li in fold.all("ul", class_="alist")[0].all("li")], ["x265 Tier 8 compact: 2,200"])
        self.assertEqual([li.text for li in fold.all("ul", class_="alist")[1].all("li")],
                         ["x265 Tier 5 (TAoE): 0", "x265 Tier 8 compact: 0"])

    def test_no_copies_no_columns(self):
        self.assertEqual(self.heads(ladder(own=[], profiles=[])), [("Standard", None)])

    def test_lossless_counts_the_ranks_on_this_ladder(self):
        d = S.tiers_data()
        zero = d["variants"]["Lossless"]["zero_tiers"]
        rows = [{"tier": zero[0]}, {"tier": zero[1]}, {"tier": "t1"}]
        self.assertIn("2 lower x265 ranks on this ladder score 0", S.variant_notes(d, rows)["Lossless"])
        self.assertIn("1 lower x265 rank on this ladder scores 0", S.variant_notes(d, rows[:1])["Lossless"])
        self.assertIn(f"{len(zero)} lower x265 ranks score 0", S.variant_notes(d)["Lossless"])


class LadderFromTheService(C.ServiceBase):
    def test_each_library_its_own_copies(self):
        self.cfg["instances"]["sonarr"]["score_profiles"] = ["HD-1080p"]
        svc = self.service({})
        d = svc.tier_ladder("sonarr")
        self.assertEqual(d["own"], ["Efficient", "Keep"])
        self.assertEqual(d["profiles"], ["HD-1080p"])
        self.assertIn("HD-1080p · Efficient", S._ladder_scores({"library": "sonarr", "scores": d}))
        r = svc.tier_ladder("radarr")
        self.assertEqual(r["own"], ["Lossless"])
        on = {x["tier"] for x in r["rows"]}
        n = len([t for t in S.tiers_data()["variants"]["Lossless"]["zero_tiers"] if t in on])
        self.assertIn(f"{n} lower x265 rank", r["notes"]["Lossless"])


class SuggestedSearch(unittest.TestCase):
    """1.F75"""
    SUG = [{"group": "Lumenfall", "tier": "t1", "source": "trash", "grabs": 3},
           {"group": "PixelForge", "tier": "t2", "source": "trash", "grabs": 2}]

    def test_the_search_filters_suggested_ranks(self):
        h = S.suggested_ranks_html(self.SUG, False, "lumen", "radarr")
        self.assertIn(">Lumenfall</a>", h)
        self.assertNotIn("PixelForge", h)
        self.assertIn("(1 of 2)", h)
        none = S.suggested_ranks_html(self.SUG, False, "<zz>")
        self.assertIn("No suggested group matches “&lt;zz&gt;”", none)
        self.assertNotIn("Lumenfall", none)
        self.assertIn("(2)</span>", S.suggested_ranks_html(self.SUG, lib="radarr"))

    def test_show_all_keeps_the_library(self):
        many = [{"group": f"Grp{i}", "tier": "t1", "source": "trash", "grabs": 1} for i in range(S.SUGGEST_SHOWN + 2)]
        h = S.suggested_ranks_html(many, False, "grp", "sonarr")
        self.assertIn("href='/ladder?lib=sonarr&amp;tab=groups&amp;sug=all&amp;q=grp#suggested-ranks'", h)
        self.assertIn("href='/ladder?lib=sonarr&amp;tab=groups&amp;sug=all#suggested-ranks'",
                      S.suggested_ranks_html(many, lib="sonarr"))


class FakeCli:
    def __init__(self, answer):
        self.answer = answer

    def get(self, path):
        return self.answer


class ExplainAnswer(unittest.TestCase):
    """1.F52 and 3.F22, arrtool's side"""
    def setUp(self):
        self.model = T.Model(config_path=I.CONFIG)

    def test_no_rank_is_an_empty_rank_and_the_arr_tie_is_said(self):
        live = {"parsedMovieInfo": {"releaseGroup": "NOBODY"}, "customFormats": [], "customFormatScore": 0}
        r = T.explain_title(self.model, "radarr", FakeCli(live), "radarr", "Some.Film.2020.1080p.BluRay.x264-NOBODY")
        self.assertEqual(r["expected"]["tier"], "")
        self.assertIs(r["live"]["matched_title"], False)
        live["movie"] = {"id": 1}
        r = T.explain_title(self.model, "radarr", FakeCli(live), "radarr", "Some.Film.2020.1080p.BluRay.x264-NOBODY")
        self.assertIs(r["live"]["matched_title"], True)

    def test_a_ranked_name_keeps_its_rank(self):
        live = {"parsedMovieInfo": {"releaseGroup": "SEV"}, "customFormats": [{"name": "x265 SEV"}],
                "customFormatScore": 0}
        r = T.explain_title(self.model, "radarr", FakeCli(live), "radarr", "Some.Film.2020.1080p.BluRay.x265-SEV")
        self.assertIn("x265 SEV", r["expected"]["tier"])
        self.assertTrue(T.explain_unscored(r))

    def test_a_change_that_waits_for_an_apply_is_said(self):
        """1.2.6 (C7-1): Smallest files is saved and not applied, and the app still scores as before"""
        cfg = json.load(open(I.CONFIG))
        now = T.Builder(self.model, "radarr").build()
        prof = dict(copy.deepcopy(ReleaseOverFile.PROF), name="HD Bluray + WEB", formatItems=[
            {"format": i, "name": n, "score": now["scores"].get(n, 0)} for i, n in enumerate(sorted({*now["cfs"], *now["scores"]}))])
        T.apply_profile(prof, *T.profile_target(now, prof, T.Builder(self.model, "radarr")), now)        # as the last Apply left it
        q = {"quality": {"id": 7, "name": "Bluray-1080p"}, "revision": {"version": 1}}

        def ask(model, score, fscore):
            live = {"parsedMovieInfo": {"releaseGroup": "PSA", "quality": q}, "customFormats": [], "customFormatScore": score,
                    "movie": {"id": 1, "qualityProfileId": 1, "hasFile": True}}
            got = {"/qualityprofile": [prof], "/moviefile?movieId=1": [{"id": 70, "quality": q, "customFormatScore": fscore}], "/customformat": []}
            cli = type("Cli", (), {"get": staticmethod(lambda p: live if p.startswith("/parse") else got[p])})()
            return T.explain_title(model, "radarr", cli, "radarr", "A.Film.2020.1080p.BluRay.x265-PSA")["file"]
        before = ask(self.model, 100, 2860)
        self.assertEqual(before["words"], "Your file scores 2,860, this one 100: it isn't an upgrade.")
        self.assertNotIn("waits", before)
        S.set_small_files(cfg, "radarr", "smallest")
        with tempfile.TemporaryDirectory() as d:
            path = os.path.join(d, "instances.json")
            with open(path, "w") as fh:
                json.dump(cfg, fh)
            model = T.Model(config_path=path)
            after = ask(model, 100, 2860)
            self.assertIs(after["waits"], True)
            self.assertTrue(after["words"].startswith("It depends on the Apply: this library has changes that wait for one"), after["words"])
            self.assertTrue(after["words"].endswith("Before it: " + before["words"]))
            for gap in ("items", "name"):                                  # an answer cut short: today's words, no error
                with mock.patch.dict(prof):
                    del prof[gap]
                    self.assertNotIn("waits", ask(model, 100, 2860), gap)
            prof["items"][-1]["allowed"], prof["cutoff"] = False, 3         # a refused quality hangs on no points
            self.assertNotIn("waits", ask(model, 100, 2860))

    def test_unscored_only_when_the_formats_match_and_no_title(self):
        base = {"live": {"formats": ["x265 SEV"], "score": 0, "matched_title": False},
                "expected": {"score": 4700}}
        self.assertTrue(T.explain_unscored(base))
        self.assertFalse(T.explain_unscored(dict(base, live=dict(base["live"], matched_title=True))))
        self.assertFalse(T.explain_unscored(dict(base, live=dict(base["live"], score=4700))))
        self.assertFalse(T.explain_unscored(dict(base, live=dict(base["live"], formats=[]))))
        self.assertFalse(T.explain_unscored(dict(base, expected={"score": 0})))
        self.assertFalse(T.explain_unscored({"live": base["live"]}))         # a library this tool doesn't score


def side(quality, score, real=0, version=1, group="A", repack=False):
    return {"quality": quality, "name": "", "score": score, "revision": (real, version), "group": group, "repack": repack}


class ReleaseOverFile(unittest.TestCase):
    """1.2.5 (F9-7): the app's own order. WEB 1080p (3, 15) is one group; Bluray-1080p (7) is over it; HDTV-720p (4) isn't
    allowed"""
    PROF = {"id": 1, "name": "HD", "upgradeAllowed": True, "cutoff": 7, "minFormatScore": 0, "cutoffFormatScore": 5000,
            "minUpgradeFormatScore": 100, "items": [
                {"quality": {"id": 4, "name": "HDTV-720p"}, "allowed": False},
                {"quality": {"id": 5, "name": "WEBDL-720p"}, "allowed": True},
                {"id": 1001, "name": "WEB 1080p", "allowed": True, "items": [
                    {"quality": {"id": 3, "name": "WEBDL-1080p"}, "allowed": True},
                    {"quality": {"id": 15, "name": "WEBRip-1080p"}, "allowed": True}]},
                {"quality": {"id": 7, "name": "Bluray-1080p"}, "allowed": True}]}

    def ask(self, new, old, propers="doNotPrefer", **prof):
        self.asked = []
        return T.release_over_file(dict(self.PROF, **prof), new, old, lambda: self.asked.append(1) or propers)

    def test_the_order(self):
        for new, old, want in (
                (side(7, 4860), side(7, 1895), (True, "score")),
                (side(7, 4860), side(7, 4960), (False, "score")),
                (side(7, 4860), side(7, 4860), (False, "score")),
                (side(7, 1899), side(7, 1800), (False, "step")),
                (side(7, 1900), side(7, 1800), (True, "score")),
                (side(7, 10), side(5, 4900), (True, "quality")),
                (side(5, 4900), side(7, 10), (False, "quality")),
                (side(3, 300), side(15, 100), (True, "score")),              # one group: the score decides
                (side(3, 100), side(15, 100), (False, "score")),
                (side(7, 9000), side(7, 5000), (False, "goal")),
                (side(4, 9000), side(5, 10), (False, "not allowed")),
                (side(5, 10), side(4, 9000), (True, "quality")),             # a file of a quality that isn't allowed
                (side(7, -1), side(7, -500), (False, "minimum")),
                (side(4, 9), None, (False, "not allowed")),
                (side(7, -1), None, (False, "minimum")),
                (side(7, 0), None, (True, "no file")),
                (side(99, 5), side(7, 5), (None, "release")),
                (side(7, None), side(7, 5), (None, "release")),
                (side(7, 5), side(99, 5), (None, "file")),
                (side(7, 5), side(7, None), (None, "file"))):
            self.assertEqual(self.ask(new, old), want, (new, old))
            self.assertEqual(self.asked, [], "the propers setting is read only when it decides")

    def test_goals_apart(self):
        self.assertEqual(self.ask(side(7, 6000), side(3, 10), cutoff=1001), (False, "quality goal"))
        self.assertEqual(self.ask(side(5, 9000), side(5, 5000)), (False, "score goal"))
        self.assertEqual(self.ask(side(7, 9), side(7, 5), cutoff=None), (None, "profile"))

    def test_upgrades_allowed_off(self):
        self.assertEqual(self.ask(side(7, 4860), side(5, 10), upgradeAllowed=False), (False, "off"))
        self.assertEqual(self.ask(side(7, 9), None, upgradeAllowed=False), (True, "no file"))
        new = side(7, 0, version=2)
        self.assertEqual(self.ask(new, side(7, 10), "preferAndUpgrade", upgradeAllowed=False), (True, "proper"))
        self.assertEqual(self.ask(new, side(7, 10), upgradeAllowed=False), (False, "off"))

    def test_propers(self):
        new, old = side(7, 10, version=2), side(7, 5000)
        self.assertEqual(self.ask(new, old, "preferAndUpgrade"), (True, "proper"))      # over a file at the goal too
        self.assertEqual(self.ask(new, old), (False, "score"))
        self.assertEqual(self.ask(new, old, ""), (None, "propers"))
        self.assertEqual(self.ask(side(7, 4000), side(7, 10, version=2), "preferAndUpgrade"), (False, "proper"))
        self.assertEqual(self.ask(side(7, 4000), side(7, 10, version=2)), (True, "score"))
        self.assertEqual(self.ask(side(7, 0, real=1), side(7, 10, version=3), "preferAndUpgrade"), (True, "proper"))
        self.assertEqual(self.ask(new, side(7, 10), "doNotUpgrade"), (True, "propers off"))         # a search takes it
        self.assertEqual(self.ask(dict(new, repack=True), side(7, 10), "doNotUpgrade"), (False, "repack off"))
        # 1.3.0 (C5-5): a new version of an anime episode only from the very same group
        for mine, theirs, want in (("NOVA", "NOVA", (True, "proper")), ("NOVA", "nova", (False, "anime")), ("", "", (False, "anime")),
                                   ("NOVA", "ORBIT", (False, "anime"))):
            got = self.ask(dict(side(7, 9000, version=2, group=mine), anime=True), side(7, 10, group=theirs), "preferAndUpgrade")
            self.assertEqual(got, want, (mine, theirs))
        self.assertEqual(self.ask(dict(side(7, 4000, version=2, group="X"), anime=True), side(7, 10)), (True, "score"))
        # another quality of the same group isn't "the same release again": the setting doesn't stop it
        self.assertEqual(self.ask(side(3, 0, version=2), side(15, 10), "doNotUpgrade"), (True, "proper"))
        # seen on a real Radarr 7.1.2: a repack counts only from the file's own group
        for mine, theirs, want in (("NOVA", "nova", (True, "proper")), ("NOVA", "ORBIT", (False, "repack")), ("", "", (False, "repack")),
                                   ("NOVA", "", (False, "repack"))):
            got = self.ask(side(7, 9000, version=2, group=mine, repack=True), side(7, 10, group=theirs), "preferAndUpgrade")
            self.assertEqual(got, want, (mine, theirs))
        self.assertEqual(self.ask(side(7, 4000, version=2, group="X", repack=True), side(7, 10)), (True, "score"))


class YourFile(unittest.TestCase):
    """1.2.5 (F9-7): the reads and the sentence, on a fake app that keeps a log"""
    def cli(self, answers):
        log = []

        class Cli:
            def get(self, path):
                log.append(path)
                a = answers.get(path.split("?")[0])
                if isinstance(a, Exception):
                    raise a
                return a
        return Cli(), log

    def quality(self, i, version=1):
        name = {3: "WEBDL-1080p", 4: "HDTV-720p", 5: "WEBDL-720p", 7: "Bluray-1080p"}[i]
        return {"quality": {"id": i, "name": name}, "revision": {"version": version, "real": 0, "isRepack": False}}

    def movie(self, q, score, fq=None, fscore=None, version=1, mm=None, prof=None, files=None, has=True):
        live = {"movie": {"id": 7, "qualityProfileId": 1, "hasFile": has}, "customFormatScore": score,
                "parsedMovieInfo": {"quality": self.quality(q, version)}}
        if files is None:
            files = [{"id": 70, "quality": self.quality(fq), "customFormatScore": fscore,
                      "dateAdded": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())}] if fq else []
        cli, self.log = self.cli({"/qualityprofile": [dict(ReleaseOverFile.PROF, **(prof or {}))], "/moviefile": files,
                                  "/config/mediamanagement": mm})
        return T.explain_file(cli, "radarr", live)

    def show(self, score, files, eps, full=False):
        live = {"series": {"id": 9, "qualityProfileId": 1}, "episodes": [{"id": i, "seriesId": 9, "seasonNumber": 1, "episodeFileId": e, "airDateUtc": "2020-01-01T00:00:00Z"} for i, e in enumerate(eps)],
                "customFormatScore": score, "parsedEpisodeInfo": {"quality": self.quality(7), "fullSeason": full}}
        cli, self.log = self.cli({"/qualityprofile": [ReleaseOverFile.PROF], "/episodefile": files if isinstance(files, Exception)
                                  else [{"id": i, "quality": self.quality(7), "customFormatScore": s} for i, s in files.items()],
                                  "/episode": live["episodes"]})
        return T.explain_file(cli, "sonarr", live)

    def test_the_sentences_for_a_movie(self):
        for got, up, words in (
                (self.movie(7, 4860, 7, 1895), True, "Your file scores 1,895. This release scores 4,860, so it counts as an upgrade."),
                (self.movie(7, 4860, 7, 4960), False, "Your file scores 4,960, this one 4,860: it isn't an upgrade."),
                (self.movie(7, 4860, 7, 4860), False, "Your file and this release both score 4,860: it isn't an upgrade."),
                (self.movie(7, 1850, 7, 1800), False, "Your file scores 1,800, this one 1,850: less than the profile's smallest "
                 "step (100) apart, so it isn't an upgrade."),
                (self.movie(7, 0, 5, 900), True, "Your file is WEBDL-720p, this is Bluray-1080p: it counts as an upgrade. The "
                 "better quality counts first, whatever the scores."),
                (self.movie(5, 900, 7, 0), False, "Your file is Bluray-1080p, this is WEBDL-720p: it isn't an upgrade. The "
                 "better quality counts first, whatever the scores."),
                (self.movie(7, 9000, 7, 5000), False, "Your file is already at the profile's goal, so nothing replaces it by itself."),
                (self.movie(5, 9000, 5, 5100), False, "Your file scores 5,100, and this profile's goal is 5,000: only a better "
                 "quality replaces it by itself."),
                (self.movie(7, 9000, 3, 10, prof={"cutoff": 1001}), False, "Your file (WEBDL-1080p) already has the quality this "
                 "profile stops at: Bluray-1080p isn't an upgrade."),
                (self.movie(7, 9000, 5, 10, prof={"upgradeAllowed": False}), False,
                 "Upgrades Allowed is off in this profile, so your file stays."),
                (self.movie(7, 20, has=False), True, "You have no file for this yet."),
                (self.movie(7, -20, 7, 10), False, "It scores -20, under this profile's minimum (0), so Radarr refuses it."),
                (self.movie(4, 20, 7, 10), False, "This is HDTV-720p, which the profile doesn't allow, so Radarr refuses it."),
                (self.movie(7, 20, files=[{"id": 70, "customFormatScore": 5}]), None,
                 "Can't tell: Radarr didn't give the file's quality and score."),
                (self.movie(7, 20, files=[]), None, "Can't tell: Radarr didn't give the file."),
                (self.movie(7, 20, files=RuntimeError("500")), None, "Can't tell: Radarr didn't give the file."),
                (self.movie(7, 20, 7, 10, prof={"id": 2}), None, "Can't tell: Radarr didn't give the title's quality profile.")):
            self.assertEqual((got["upgrade"], got["words"]), (up, words))
            self.assertIsInstance(got["read_at"], int)

    def test_a_movie_takes_two_reads_and_a_third_for_a_proper(self):
        self.movie(7, 4860, 7, 1895)
        self.assertEqual(self.log, ["/qualityprofile", "/moviefile?movieId=7"])
        got = self.movie(7, 0, 7, 4000, version=2, mm={"downloadPropersAndRepacks": "preferAndUpgrade"})
        self.assertEqual(self.log[2:], ["/config/mediamanagement"])
        self.assertIs(got["upgrade"], True)
        self.assertNotIn("is set not to", got["words"])
        got = self.movie(7, 0, 7, 4000, version=2, mm={"downloadPropersAndRepacks": "doNotUpgrade"})
        self.assertEqual((got["upgrade"], got["words"]), (
            False, "This is a newer proper or repack of what you have, so it counts as an upgrade, whatever the scores. Radarr is set "
                   "not to upgrade to propers by itself, but a search can still take it."))
        self.assertIn("This is a repack from A, your file is from an unknown group: Radarr takes a repack only from the same group.",
                      T._explain_file_words("Radarr", {}, side(7, 1), side(7, 1, group=""), False, "repack"))
        got = self.movie(7, 0, 7, 4000, version=2, mm=RuntimeError("500"))
        self.assertEqual(got["words"], "Can't tell: Radarr's setting for propers and repacks couldn't be read.")

    def test_one_episode(self):
        got = self.show(4860, {90: 1895}, [90])
        self.assertEqual(got["words"], "Your file scores 1,895. This release scores 4,860, so it counts as an upgrade.")
        self.assertEqual(self.log, ["/qualityprofile", "/episodefile?episodeFileIds=90", "/episode?episodeFileId=90"])
        self.assertEqual(self.show(20, {}, [0])["words"], "You have no file for this yet.")
        self.assertEqual(self.log, ["/qualityprofile"])
        # absolute numbers Sonarr can't place, and a file it names but doesn't give
        self.assertEqual(self.show(20, {}, [])["words"], "Can't tell: Sonarr didn't say which episodes this is.")
        self.assertIsNone(self.show(20, {}, [90])["upgrade"])
        self.assertEqual(self.show(20, RuntimeError("500"), [90])["words"], "Can't tell: Sonarr didn't give the file.")

    def test_a_season_pack(self):
        # every episode has aired (without its date Sonarr says no)
        got = self.show(3000, {90: 100, 91: 4000, 92: 100}, [90, 91, 92, 0], True)
        self.assertEqual(got["words"], "Counts as an upgrade for 3 of 4 episodes. You have no file for 1 of those. Because of the "
                         "others Sonarr may refuse the whole pack: that depends on its version and settings.")
        self.assertEqual((got["upgrade"], got["episodes"], got["upgrades"], got["missing"]), (None, 4, 3, 1))
        self.assertEqual(self.show(3000, {90: 4000, 91: 4000}, [90, 91], True)["words"], "It isn't an upgrade for any of its 2 episodes.")
        self.assertIs(self.show(3000, {90: 4000, 91: 4000}, [90, 91], True)["upgrade"], False)
        self.assertEqual(self.show(3000, {}, [0, 0], True)["words"], "You have no file for any of its 2 episodes yet.")
        self.assertEqual(self.show(3000, {90: 1, 91: 1}, [90, 91], True)["words"], "Counts as an upgrade for all 2 episodes.")
        self.assertIn("Can't tell for 1 of them.", self.show(3000, {90: 1}, [90, 91], True)["words"])
        self.assertIn("under this profile's minimum", self.show(-5, {90: 1, 91: 1}, [90, 91], True)["words"])

    def test_two_episodes_in_one_release(self):
        # one file that holds both, and two files of which one is better: Sonarr refuses the release for the one
        self.assertEqual(self.show(3000, {90: 1}, [90, 90])["words"], "Counts as an upgrade for all 2 episodes.")
        got = self.show(3000, {90: 1, 91: 4000}, [90, 91])
        self.assertEqual((got["upgrade"], got["words"]), (
            False, "Counts as an upgrade for only 1 of its 2 episodes, so Sonarr refuses it."))

        self.assertEqual(self.show(3000, {91: 4000}, [91, 91])["words"], "It isn't an upgrade for any of its 2 episodes.")

    def test_many_names_read_no_files(self):
        import argparse
        import contextlib
        import io
        from unittest import mock
        model, log = T.Model(config_path=I.CONFIG), []

        class Cli:
            def get(self, path):
                log.append(path.split("?")[0])
                return {"movie": {"id": 7, "qualityProfileId": 1}} if path.startswith("/parse") else []
        for titles, want in ((["A.2020.1080p-X"], ["/parse", "/qualityprofile"]), (["A.2020-X", "B.2020-X"], ["/parse"] * 2)):
            log.clear()
            args = argparse.Namespace(title=titles, titles_file=None, offline=False, only=None, fixtures=False, json=False)
            with mock.patch.object(T, "connect", lambda model, only=None: {"radarr": (Cli(), "radarr", "5")}), \
                    contextlib.redirect_stdout(io.StringIO()) as out:
                T.cmd_explain(model, args)
            self.assertEqual(log, want)
            self.assertEqual("your file Can't tell" in out.getvalue(), len(titles) == 1)


class WhatStopsIt(unittest.TestCase):
    """1.3.0 (C5): what Radarr and Sonarr refuse whatever the scores, by their own specifications"""
    YES = "Your file scores 1,895. This release scores 4,860, so it counts as an upgrade."

    def quality(self, i=7, **rev):
        return {"quality": {"id": i, "name": "Bluray-1080p"}, "revision": {"version": 1, "real": 0, "isRepack": False, **rev}}

    def ask(self, app, live, fscore=1895, mm=None, prof=None, version="4.0.20", frev=None, file=None, held=None):
        """explain_file over one file (id 70 and up) for each of the title's files; held: Sonarr's rows for /episode"""
        self.log = []
        n = len({e["episodeFileId"] for e in live.get("episodes") or []}) or 1
        files = [dict({"id": 70 + i, "quality": self.quality(**(frev or {})), "customFormatScore": fscore}, **(file or {})) for i in range(n)]

        def get(path):
            self.log.append(path)
            got = {"/qualityprofile": [dict(ReleaseOverFile.PROF, **(prof or {}))], "/config/mediamanagement": mm,
                   "/episode": live.get("episodes") if held is None else held}.get(path.split("?")[0], files)
            if isinstance(got, Exception):
                raise got
            return got
        return T.explain_file(type("Cli", (), {"get": staticmethod(get), "version": version})(), app, live)

    def movie(self, score=4860, info=None, **it):
        return {"movie": dict({"id": 7, "qualityProfileId": 1, "hasFile": True, "monitored": True}, **it), "customFormatScore": score,
                "parsedMovieInfo": dict({"quality": self.quality()}, **(info or {}))}

    def show(self, n=1, score=4860, info=None, eps=None, **it):
        """n episodes, a file each; eps: what each episode has besides"""
        return {"series": dict({"id": 9, "qualityProfileId": 1, "monitored": True, "seriesType": "standard"}, **it), "customFormatScore": score,
                "episodes": [dict({"id": 100 + i, "seriesId": 9, "seasonNumber": 1, "episodeNumber": 1 + i, "monitored": True,
                                   "episodeFileId": 70 + i, "airDateUtc": "2020-01-01T00:00:00Z"}, **(eps or {}).get(i, {}))
                             for i in range(n)],
                "parsedEpisodeInfo": dict({"quality": self.quality()}, **(info or {}))}

    def test_packs_sonarr_never_takes(self):
        alone = " By quality and score alone it would count as an upgrade."
        for info, words, why in (({"fullSeason": True, "isMultiSeason": True}, "This pack holds several seasons, and Sonarr refuses those.",
                                  "several seasons"),
                                 ({"isSplitEpisode": True}, "This is only a part of an episode, and Sonarr refuses those.", "part of an episode")):
            for ver in ("4.0.20", "5.0.0", None):
                got = self.ask("sonarr", self.show(2, info=info), version=ver)
                self.assertEqual((got["upgrade"], got["why"], got["words"]), (False, why, words + alone))
            self.assertEqual(self.ask("sonarr", self.show(1, info=info, eps={0: {"episodeFileId": 0}}))["words"], words)
            self.assertIn(why, T.EXPLAIN_REFUSED)
        # said for an open answer too, never over a plain no
        self.assertIs(self.ask("sonarr", self.show(2, info=info), None)["upgrade"], False)
        self.assertEqual(self.ask("sonarr", self.show(2, info=info), 4900)["words"], "It isn't an upgrade for any of its 2 episodes.")

    def test_the_file_holds_an_episode_the_release_does_not(self):
        live = self.show(1)
        mine = live["episodes"]
        other = [dict(mine[0], id=200 + i, episodeNumber=n) for i, n in enumerate((2, 3, 4, 5))]
        got = self.ask("sonarr", live, held=mine + other[:1])
        self.assertEqual((got["upgrade"], got["why"], got["words"]), (
            False, "more episodes", "Your file also holds S01E02, so Sonarr refuses a release without it. By quality and score alone it "
                                    "would count as an upgrade."))
        self.assertEqual(self.log[-1], "/episode?episodeFileId=70")
        self.assertIn("also holds S01E02, S01E03, S01E04 and more, so", self.ask("sonarr", live, held=mine + other)["words"])
        got = self.ask("sonarr", live)
        self.assertEqual((got["upgrade"], got["words"]), (True, self.YES))
        # not read, or an answer that isn't about this file: can't tell, never a yes
        for held in (RuntimeError("500"), [], {}, "x", other[:1], [dict(mine[0], seriesId=8)], [None]):
            got = self.ask("sonarr", live, held=held)
            self.assertIsNone(got["upgrade"], held)
            self.assertIn("Can't tell if your file holds other episodes too", got["words"])
        # read only for a yes that is no season pack, and once for several files
        for live, score, pack in ((self.show(1), 4900, False), (self.show(2), 1895, True), (self.show(1, eps={0: {"episodeFileId": 0}}), 0, False)):
            live["parsedEpisodeInfo"]["fullSeason"] = pack
            self.ask("sonarr", live, score)
            self.assertFalse([p for p in self.log if p.startswith("/episode?")], (score, pack))
        two = self.show(2)
        self.assertIs(self.ask("sonarr", two)["upgrade"], True)
        self.assertEqual([p for p in self.log if p.startswith("/episode?")], ["/episode?seriesId=9&seasonNumber=1"])
        third = [dict(two["episodes"][1], id=300, episodeNumber=3), dict(two["episodes"][1], id=301, episodeNumber=4, episodeFileId=99)]
        self.assertIn("also holds S01E03, so", self.ask("sonarr", two, held=two["episodes"] + third)["words"])

    def test_a_proper_by_itself_and_in_a_search(self):
        def added(days):
            return {"dateAdded": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(time.time() - days * 86400 - 60))}
        on, off = {"downloadPropersAndRepacks": "preferAndUpgrade"}, {"downloadPropersAndRepacks": "doNotUpgrade"}
        fix = {"quality": self.quality(version=2)}
        for app, live in (("radarr", self.movie(0, fix)), ("sonarr", self.show(1, 0, fix))):
            for days, up in ((0, True), (6, True), (7, None), (8, False), (30, False)):
                got = self.ask(app, live, mm=on, file=added(days))
                self.assertIs(got["upgrade"], up, (app, days))
                self.assertEqual(f"only for a file added in the last 7 days (yours: {days} days ago). A search can still take it."
                                 in got["words"], up is not True)
            for file in ({}, {"dateAdded": "x"}):
                got = self.ask(app, live, mm=on, file=file)
                self.assertIsNone(got["upgrade"])
                self.assertIn("it didn't say when yours was. A search can", got["words"])
            got = self.ask(app, live, mm=off, file=added(0))
            self.assertEqual((got["upgrade"], got["stops"]), (False, ["propers off"]))
            self.assertTrue(got["words"].endswith("not to upgrade to propers by itself, but a search can still take it."))
            # by its score it is no proper to the app: neither the setting nor the age counts
            self.assertIs(self.ask(app, dict(live, customFormatScore=4860), mm={"downloadPropersAndRepacks": "doNotPrefer"}, file=added(30))[
                "upgrade"], True)
        # a repack: refused in a search too
        got = self.ask("radarr", self.movie(0, {"quality": self.quality(version=2, isRepack=True), "releaseGroup": "A"}), mm=off, file={
            "releaseGroup": "A", **added(0)})
        self.assertEqual((got["upgrade"], got["why"]), (False, "repack off"))
        self.assertNotIn("can still take it", got["words"])
        # one episode of two is no proper and no upgrade: no search takes it, so none is promised
        two = self.show(2, 0, fix)
        rows = [{"id": 70, "quality": self.quality(), "customFormatScore": 9, "dateAdded": added(30)["dateAdded"]},
                {"id": 71, "quality": self.quality(version=3), "customFormatScore": 9}]
        cli = type("Cli", (), {"get": staticmethod(lambda p: {"/qualityprofile": [ReleaseOverFile.PROF], "/config/mediamanagement": on}.get(
            p, rows)), "version": "4.0.20"})()
        got = T.explain_file(cli, "sonarr", two)
        self.assertEqual((got["upgrade"], got["words"]), (False, "Counts as an upgrade for only 1 of its 2 episodes, so Sonarr refuses it."))

    def test_a_new_version_of_an_anime_episode(self):
        on = {"downloadPropersAndRepacks": "preferAndUpgrade"}
        fix = {"quality": self.quality(version=2), "releaseGroup": "NOVA"}
        file = {"releaseGroup": "ORBIT", "dateAdded": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())}
        got = self.ask("sonarr", self.show(1, 900, fix, seriesType="anime"), mm=on, file=file)
        self.assertEqual((got["upgrade"], got["words"]), (False, "This is a newer version from NOVA, your file is from ORBIT: for an anime "
                                                                 "series Sonarr takes one only from the same group."))
        self.assertIs(self.ask("sonarr", self.show(1, 900, fix), mm=on, file=file)["upgrade"], True)
        self.assertIs(self.ask("sonarr", self.show(1, 900, fix, seriesType="anime"), mm=on, file=dict(file, releaseGroup="NOVA"))["upgrade"], True)

    def test_the_language_of_a_radarr_profile(self):
        def ask(want, langs, own=(1, "English"), title="", app="radarr"):
            say = lambda x: {"id": x[0], "name": x[1]} if x else None                                       # noqa: E731
            live = self.movie(originalLanguage=say(own)) if app == "radarr" else self.show(1, originalLanguage=say(own))
            got = self.ask(app, dict(live, languages=[say(x) for x in langs], title=title), prof={"language": say(want)})
            self.assertIs(got["upgrade"], got["why"] != "language")
            return got["words"] if got["why"] == "language" else None
        en, de, fr, orig = (1, "English"), (4, "German"), (2, "French"), (-2, "Original")
        alone = " By quality and score alone it would count as an upgrade."
        self.assertEqual(ask(orig, [de]), "By its name this release is in German, and this profile wants English, the original language of the "
                                          "movie, so Radarr refuses it." + alone)
        self.assertEqual(ask(en, [de, fr]), "By its name this release is in German and French, and this profile wants English, so Radarr "
                                            "refuses it." + alone)
        # the right one, any, or something that wasn't read: nothing is said
        for want, langs, own in ((orig, [en], en), (orig, [de, en], en), (orig, [de], de), (en, [en], de), ((-1, "Any"), [de], en), (None, [de], en),
                                 (orig, [], en), (orig, [(0, "Unknown")], en), (orig, [de, None], en), (orig, [de], None), (orig, [de], (0, "Unknown"))):
            self.assertIsNone(ask(want, langs, own), (want, langs, own))
        self.assertIsNone(ask(orig, [de], app="sonarr"))                    # Sonarr's profiles have no language

    def test_a_multi_name_may_hold_more_languages(self):
        live = dict(self.movie(originalLanguage={"id": 1, "name": "English"}), languages=[{"id": 2, "name": "French"}])
        prof = dict(ReleaseOverFile.PROF, language={"id": -2, "name": "Original"})
        file = {"id": 70, "quality": self.quality(), "customFormatScore": 1895}
        cli = type("Cli", (), {"get": staticmethod(lambda p: [prof] if p == "/qualityprofile" else [file])})()
        self.assertIs(T.explain_file(cli, "radarr", live, "A.Film.2020.FRENCH.1080p.BluRay-X")["upgrade"], False)
        self.assertIs(T.explain_file(cli, "radarr", live, "A.Film.2020.MULTi.FRENCH.1080p.BluRay-X")["upgrade"], True)

    def test_a_refusal_waits_for_no_apply_but_the_language_can(self):
        model = T.Model(config_path=I.CONFIG)
        b = T.Builder(model, "radarr")
        R = dict(b.build(), profile_language_any=True)
        prof = dict(copy.deepcopy(ReleaseOverFile.PROF), name="HD Bluray + WEB", language={"id": -2, "name": "Original"}, formatItems=[
            {"format": i, "name": n, "score": s} for i, (n, s) in enumerate(R["scores"].items())])
        self.assertTrue(T.explain_waits(b, R, prof, "language"))
        self.assertFalse(T.explain_waits(b, dict(R, profile_language_any=False), prof, "language"))

    def test_a_season_that_has_not_all_aired(self):
        def day(hours):
            return time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(time.time() + hours * 3600))
        for at, late in ((day(30), True), (None, True), (day(20), False), (day(-30), False), ("soon", False)):
            for ver, up in (("4.0.20", False), ("5.0.0", None), (None, None)):
                got = self.ask("sonarr", self.show(3, info={"fullSeason": True}, eps={2: {"airDateUtc": at}}), version=ver)
                self.assertIs(got["upgrade"], up if late else True, (at, ver))
                self.assertEqual("1 of the 3 episodes in this season pack has not aired yet or has no date" in got["words"], late)
                self.assertEqual("refuses the pack." in got["words"], late and up is False)
        # not a pack: Sonarr doesn't look at the date
        self.assertIs(self.ask("sonarr", self.show(1, eps={0: {"airDateUtc": day(99)}}))["upgrade"], True)

    def test_a_mixed_season_pack_by_version(self):
        live = self.show(4, 3000, {"fullSeason": True}, eps={3: {"episodeFileId": 0}})
        def ask(version, *scores):
            files = [{"id": 70 + i, "quality": self.quality(), "customFormatScore": s} for i, s in enumerate(scores)]
            return T.explain_file(type("Cli", (), {"version": version, "get": staticmethod(
                lambda p: [ReleaseOverFile.PROF] if p == "/qualityprofile" else files)})(), "sonarr", live)
        got = ask("4.0.20", 100, 4000, 100)
        self.assertEqual((got["upgrade"], got["words"]), (False, "Counts as an upgrade for only 3 of its 4 episodes, so Sonarr refuses "
                                                                 "the whole pack."))
        for ver in ("5.0.0", None, ""):                                     # 5 has a setting, and a version not read may be 5
            got = ask(ver, 100, 4000, 100)
            self.assertIsNone(got["upgrade"])
            self.assertIn("may refuse the whole pack: that depends on its version and settings", got["words"])
        # an episode that can't be told isn't one that stops the pack
        got = ask("4.0.20", 100, None, 100)
        self.assertEqual((got["upgrade"], got["words"]), (None, "Counts as an upgrade for 3 of 4 episodes. You have no file for 1 of those. "
                                                                "Can't tell for 1 of them."))

    def test_not_monitored(self):
        self.assertEqual(self.ask("radarr", self.movie()), {"upgrade": True, "why": "score", "words": self.YES, "read_at": mock.ANY})
        got = self.ask("radarr", self.movie(monitored=False))
        self.assertEqual((got["upgrade"], got["words"], got["stops"]), (
            False, self.YES + " This movie isn't monitored, so Radarr won't take it by itself.", ["monitored"]))
        self.assertIn(" This series isn't monitored, so Sonarr", self.ask("sonarr", self.show(monitored=False))["words"])
        self.assertIn(" This episode isn't monitored, so Sonarr", self.ask("sonarr", self.show(eps={0: {"monitored": False}}))["words"])
        got = self.ask("sonarr", self.show(3, info={"fullSeason": True}, eps={1: {"monitored": False}}))
        self.assertEqual((got["upgrade"], got["words"]), (False, "Counts as an upgrade for all 3 episodes. 1 of its 3 episodes is not "
                                                          "monitored, so Sonarr won't take it by itself."))
        # a plain no needs no second reason, and a title that doesn't say is not called unmonitored
        self.assertNotIn("monitored", self.ask("radarr", self.movie(monitored=False), 4900)["words"])
        self.assertIs(self.ask("radarr", self.movie(monitored=None))["upgrade"], True)
        # an open answer stays open
        self.assertIsNone(self.ask("radarr", self.movie(monitored=False), None)["upgrade"])


class YourFileAndSize(unittest.TestCase):
    """1.2.5, after review: /parse scores a name as if the release had no size, but a profile can give points for size.
    With the shipped formats an unknown x264 Blu-ray scores 75 by name and 1,365 at 9 GB; DON's 1,875 can be 1,815"""
    Q = {"radarr": {"bluray": (7, "bluray"), "webdl": (3, "webdl"), "webrip": (15, "webrip")},
         "sonarr": {"bluray": (7, "bluray"), "webdl": (3, "web"), "webrip": (15, "webRip")}}
    NOBODY = "A.Film.2020.1080p.BluRay.DTS.x264-NOBODY"

    @classmethod
    def setUpClass(cls):
        model = T.Model(config_path=I.CONFIG)
        cls.built = {a: T.Builder(model, a).build() for a in ("radarr", "sonarr")}

    def live(self, app, title, **more):
        """what the app's /parse says of a name: its formats and score without a size, and what it read"""
        R, ctx = self.built[app], T._parse_ctx(T.release_title(title))
        cfs = more.pop("cfs", None) or list(R["cfs"].values())
        got = T.evaluate(cfs, title, app, size_gib=0)
        i, src = self.Q[app][ctx["source"]]
        info = {"releaseGroup": ctx["group"], "quality": {"quality": {
            "id": i, "name": "x", "source": src, "resolution": ctx["resolution"], "modifier": "none"}, "revision": {"version": 1}}}
        who = {"movie": {"id": 1, "qualityProfileId": 1, "hasFile": True}, "parsedMovieInfo": info} if app == "radarr" else {
            "series": {"id": 1, "qualityProfileId": 1}, "episodes": [{"id": 5, "seriesId": 1, "episodeFileId": 70}],
            "parsedEpisodeInfo": dict(info, releaseType="seasonPack" if ctx["release_type"] == 3 else "singleEpisode")}
        return dict(who, title=title, customFormats=[{"name": n} for n in got],
                    customFormatScore=sum(R["scores"].get(n, 0) for n in got), **more)

    def ask(self, app, live, *files, cfs=None, sized=True, **prof):
        R, self.log = self.built[app], []
        cfs = list(R["cfs"].values()) if cfs is None else cfs
        items = [{"name": n, "score": s} for n, s in R["scores"].items()
                 if sized or not any(x["implementation"] == "SizeSpecification" for x in R["cfs"].get(n, {}).get("specifications", ()))]
        prof = dict(ReleaseOverFile.PROF, minUpgradeFormatScore=1, **dict({"formatItems": items}, **prof))
        q = {"quality": {"id": 7, "name": "Bluray-1080p"}, "revision": {"version": 1}}

        def get(path):
            self.log.append(path.split("?")[0])
            if path == "/customformat":
                if isinstance(cfs, Exception):
                    raise cfs
                return cfs
            if path == "/episode?episodeFileId=70":
                return live["episodes"]
            return [prof] if path == "/qualityprofile" else [
                {"id": 70 + i, "quality": q, "customFormatScore": s} for i, s in enumerate(files)]
        return T.explain_file(type("Cli", (), {"get": staticmethod(get)})(), app, live)

    def test_a_no_that_size_can_turn_into_a_yes(self):
        live = self.live("radarr", self.NOBODY)
        self.assertEqual(live["customFormatScore"], 75)
        got = self.ask("radarr", live, 600)
        self.assertEqual((got["upgrade"], got["why"], got["words"]), (None, "size", (
            "Can't tell without the release's size: by its name it scores 75, and its size can bring that up to 1,365. "
            "Your file scores 600.")))
        self.assertIsNone(self.ask("radarr", live, 1364)["upgrade"])
        # over what any size gives it, the plain no stays
        self.assertEqual(self.ask("radarr", live, 1365)["words"], "Your file scores 1,365, this one 75: it isn't an upgrade.")

    def test_a_yes_that_size_can_turn_into_a_no(self):
        live = self.live("radarr", "A.Film.2020.1080p.BluRay.DTS.x264-DON")
        self.assertEqual(live["customFormatScore"], 1875)
        got = self.ask("radarr", live, 1850)
        self.assertEqual((got["upgrade"], got["words"]), (None, (
            "Can't tell without the release's size: by its name it scores 1,875, and with its size that can be 1,815 to 1,965. "
            "Your file scores 1,850.")))
        self.assertIs(self.ask("radarr", live, 1814)["upgrade"], True)
        self.assertIs(self.ask("radarr", live, 1965)["upgrade"], False)

    def test_the_minimum_and_no_file(self):
        live = self.live("radarr", self.NOBODY)
        none = dict(live, movie=dict(live["movie"], hasFile=False))
        self.assertEqual(self.ask("radarr", none)["words"], "You have no file for this yet.")
        got = self.ask("radarr", none, minFormatScore=100)
        self.assertEqual((got["upgrade"], got["words"].partition("1,365. ")[2]), (None, "This profile's minimum is 100."))
        got = self.ask("radarr", live, 600, minFormatScore=100)
        self.assertEqual(got["words"].partition("1,365. ")[2], "Your file scores 600 and this profile's minimum is 100.")
        # any size beats this file, so only the minimum is named
        got = self.ask("radarr", live, 10, minFormatScore=100)
        self.assertEqual(got["words"].partition("1,365. ")[2], "This profile's minimum is 100.")
        self.assertIn("under this profile's minimum (1,400)", self.ask("radarr", live, 600, minFormatScore=1400)["words"])
        # a file at the goal stays, whatever the minimum says of the name
        self.assertIn("already at the profile's goal", self.ask("radarr", live, 5000, minFormatScore=100)["words"])

    def test_without_points_for_size_the_plain_answer_stays(self):
        live = self.live("radarr", self.NOBODY)
        got = self.ask("radarr", live, 600, sized=False)
        self.assertEqual((got["upgrade"], got["words"]), (False, "Your file scores 600, this one 75: it isn't an upgrade."))
        self.assertIn("/customformat", self.log)
        self.ask("radarr", live, 600, formatItems=[{"name": "x", "score": 0}])
        self.assertNotIn("/customformat", self.log)                          # no format has points: nothing to read
        # an x265 name matches no format with a size
        self.assertIs(self.ask("radarr", self.live("radarr", "A.Film.2020.1080p.BluRay.x265-SEV"), 4859)["upgrade"], True)

    def test_formats_that_cant_be_read(self):
        live = self.live("radarr", self.NOBODY)
        for bad in (RuntimeError("500"), {}):
            got = self.ask("radarr", live, 600, cfs=bad)
            self.assertEqual((got["upgrade"], got["why"], got["words"]), (None, "formats", (
                "Can't tell: Radarr's custom formats couldn't be read, and points for the release's size could change the answer.")))

    def test_a_size_condition_turned_round(self):
        """a "not" size condition holds for a name without a size, so /parse counts it already"""
        size = T.spec("Not big", "SizeSpecification", None, required=True)
        size.update(negate=True, fields=[{"name": "min", "value": 10}, {"name": "max", "value": 100}])
        cfs = [{"name": "x265 SEV", "specifications": [size]}]
        live = self.live("radarr", self.NOBODY, cfs=cfs)
        items = [{"name": "x265 SEV", "score": 500}]
        live["customFormatScore"] = 500
        got = self.ask("radarr", live, 400, cfs=cfs, formatItems=items)
        self.assertIn("by its name it scores 500, and its size can take that down to 0. Your file scores 400.", got["words"])

    def test_a_condition_that_cant_be_told_counts_both_ways(self):
        size = T.spec("Big", "SizeSpecification", None, required=True)
        size["fields"] = [{"name": "min", "value": 10}, {"name": "max", "value": 100}]
        flag = T.spec("Flag", "IndexerFlagSpecification", 1, required=True)
        live = self.live("radarr", self.NOBODY, cfs=[{"name": "none", "specifications": [flag]}])
        live["customFormatScore"] = 500
        for other, points, words in ((flag, -200, "take that down to 300"), (flag, 200, "bring that up to 700"),
                                     (T.spec("G", "ReleaseGroupSpecification", "^OTHER$", required=True), 200, "isn't an upgrade"),
                                     (T.spec("L", "ReleaseGroupSpecification", "(?<=a+)NOBODY", required=True), 200, "up to 700")):
            got = self.ask("radarr", live, 400 if points < 0 else 600, cfs=[{"name": "F", "specifications": [size, other]}],
                           formatItems=[{"name": "F", "score": points}])
            self.assertIn(words, got["words"])

    def test_a_size_and_a_language(self):
        """1.2.10 (120): the app's own list for the matched title says which languages it has, by id"""
        size = T.spec("Big", "SizeSpecification", None, required=True)
        size["fields"] = [{"name": "min", "value": 10}, {"name": "max", "value": 100}]
        french, english = {"id": 2, "name": "French"}, {"id": 1, "name": "English"}
        for want, other, negate, langs, orig, up in (
                (1, False, False, [french], french, False), (2, False, False, [french], french, None),
                (-2, False, False, [french], french, None), (-2, False, False, [english], french, False),
                (1, False, True, [french], french, None), (2, True, True, [french], french, None),
                (2, True, True, [french, english], french, False), (1, False, False, None, french, None),
                (1, False, False, [], french, None), (1, False, False, [{"name": "French"}], french, None),
                (-2, False, False, [english], None, None), (-2, False, False, [english], {"id": 0, "name": "Unknown"}, None)):
            lang = T.spec("L", "LanguageSpecification", want, negate=negate, required=True)
            lang["fields"].append({"name": "exceptLanguage", "value": other})
            live = self.live("radarr", self.NOBODY)
            live["customFormatScore"], live["customFormats"], live["languages"] = 500, [], langs
            live["movie"]["originalLanguage"] = orig
            live["parsedMovieInfo"]["languages"] = [english]            # from before the app's own corrections: not used
            got = self.ask("radarr", live, 600, cfs=[{"name": "F", "specifications": [size, lang]}], formatItems=[{"name": "F", "score": 200}])
            self.assertIs(got["upgrade"], up, (want, other, negate, langs, orig))

    def test_points_for_a_big_season_pack_only(self):
        size = T.spec("Big", "SizeSpecification", None, required=True)
        size["fields"] = [{"name": "min", "value": 10}, {"name": "max", "value": 100}]
        cfs = [{"name": "F", "specifications": [size, T.spec("Pack", "ReleaseTypeSpecification", 3, required=True)]}]
        for ep, up in (("S01", None), ("S01E02", False)):
            live = self.live("sonarr", f"A.Show.{ep}.1080p.BluRay.DTS.x264-NOBODY")
            live["customFormatScore"] = 500
            got = self.ask("sonarr", live, 600, cfs=cfs, formatItems=[{"name": "F", "score": 200}])
            self.assertIs(got["upgrade"], up, ep)

    def test_episodes_and_a_season_pack(self):
        live = self.live("sonarr", "A.Show.S01E02.1080p.BluRay.DTS.x264-NOBODY")
        self.assertIn("without the release's size", self.ask("sonarr", live, 600)["words"])
        live["episodes"] = [{"episodeFileId": 70}, {"episodeFileId": 71}]
        got = self.ask("sonarr", live, 600, 700)
        self.assertEqual((got["upgrade"], got["why"], got["words"]), (None, "size", (
            "Can't tell without the release's size: for each of its 2 episodes the points for size can change the answer.")))
        got = self.ask("sonarr", live, 600, 10)
        self.assertEqual(got["words"], "Counts as an upgrade for 1 of 2 episodes. Can't tell for 1 of them, as its size is not known.")

    def test_the_span_is_what_the_formats_give_over_every_size(self):
        """against the evaluator itself, over many sizes, for the standing list of names"""
        import json
        with open(os.path.join(HERE, "score_names.json"), encoding="utf-8") as fh:
            names = [x for x in json.load(fh)["names"] if re.search("1080p", x["t"]) and "remux" not in x["t"].lower()]
        sizes = [x / 4 for x in range(1, 130)] + [100, 150, 200, 220, 500, 1200, 20000]
        moved = 0
        names += [{"app": "sonarr", "t": f"A.Show.{x}.1080p.BluRay.DTS.x264-{g}"} for x in ("S01", "S01E02") for g in ("DON", "NOBODY")]
        for x in names:
            app = {"r": "radarr", "s": "sonarr"}.get(x["app"], x["app"])
            title = T.release_title(x["t"])
            ctx = T._parse_ctx(title)
            if ctx["source"] not in self.Q[app]:
                continue
            R = self.built[app]
            cfs = [c for c in R["cfs"].values() if any(s["implementation"] == "SizeSpecification" for s in c["specifications"])]
            live = self.live(app, title)
            rest = live["customFormatScore"] - sum(R["scores"].get(n, 0) for n in T.evaluate(cfs, title, app, size_gib=0))
            true = [rest + sum(R["scores"].get(n, 0) for n in T.evaluate(cfs, title, app, size_gib=g)) for g in sizes]
            cli = type("Cli", (), {"get": staticmethod(lambda p, cfs=cfs: cfs)})()
            prof = {"formatItems": [{"name": n, "score": s} for n, s in R["scores"].items()]}
            info = live.get("parsedMovieInfo") or live["parsedEpisodeInfo"]
            self.assertEqual(T.explain_size_span(cli, app, prof, live, info, title), (min(true), max(true)), title)
            moved += min(true) != max(true)
        self.assertGreater(moved, 10)


class ExplainOrder(unittest.TestCase):
    """5.F11: arrtool lists the library whose arr tied the name to a title first"""
    def test_the_holding_library_first(self):
        import argparse
        import contextlib
        import io
        import json
        from unittest import mock
        model = T.Model(config_path=I.CONFIG)
        clients = {"radarr": (None, "radarr", "5"), "radarr-disney": (None, "radarr", "5")}

        def fake(model, n, cli, app, title):
            return {"instance": n, "app": app, "live": {"formats": [], "score": 0, "matched_title": n == "radarr-disney"}}
        args = argparse.Namespace(title=["Some.Film.2020.1080p.BluRay.x265-SEV"], titles_file=None, offline=False,
                                  only=None, fixtures=False, json=True)
        out = io.StringIO()
        with mock.patch.object(T, "connect", lambda model, only=None: clients), \
                mock.patch.object(T, "explain_title", fake), contextlib.redirect_stdout(out):
            T.cmd_explain(model, args)
        res = json.loads(out.getvalue().strip().splitlines()[-1])
        self.assertEqual([r["instance"] for r in res["instances"]], ["radarr-disney", "radarr"])


class ExplainPage(unittest.TestCase):
    """1.F52, 3.F22 and 5.F11, the page's side"""
    def one(self, tier, score=75, matched=False):
        return {"instances": [{"instance": "radarr", "app": "radarr", "parsed_group": "NOBODY",
                               "live": {"formats": ["x264 Bluray source"], "score": score, "matched_title": matched},
                               "expected": {"formats": ["x264 Bluray source"], "score": 75, "tier": tier,
                                            "scores": {"x264 Bluray source": 75}}, "mismatch": []}]}

    def test_no_rank_matched_and_its_what_if_link(self):
        for tier in ("", "(no rank)"):
            h = S.render_explain(self.one(tier, 75, True), "A.Film.2020.1080p.BluRay.x264-NOBODY", None, ["radarr"])
            self.assertIn("no rank matched", h, tier)
            self.assertIn("href='/what-if?group=NOBODY'>place it in What if →</a>", h, tier)
            self.assertNotIn("A name gets a score", h)

    def test_a_ranked_answer_says_its_rank(self):
        h = S.render_explain(self.one("x265 SEV", 4700, True), "A.Film.2020.1080p.BluRay.x265-SEV", None, ["radarr"])
        self.assertIn("<b>x265 SEV</b>", h)
        self.assertNotIn("place it in What if", h)

    def test_zero_from_the_arr_is_explained(self):
        h = S.render_explain(self.one("", 0, False), "A.Film.2020.1080p.BluRay.x264-NOBODY", None, ["radarr"])
        self.assertIn("A name gets a score in Radarr only for a title that is in the library. This name isn't tied to one of "
                      "the titles in radarr, so it says 0", html.unescape(text(h)))
        self.assertIn("(Radarr says 0: the title isn't in this library)", h[h.index("<p class=verdict>"):])

    def test_the_reason_is_said_once_for_every_library(self):
        res = self.one("", 0, False)
        res["instances"] += [dict(res["instances"][0], instance=n) for n in ("radarr-kids", "radarr-4k")]
        res["instances"].append(dict(res["instances"][0], instance="radarr-uhd",
                                     live=dict(res["instances"][0]["live"], score=75, matched_title=True)))
        h = S.render_explain(res, "A.Film.2020.1080p.BluRay.x264-NOBODY", None, ["radarr"])
        self.assertEqual(h.count("A name gets a score"), 1)
        self.assertIn("A name gets a score in Radarr only", text(h))
        self.assertIn("the titles in 3 libraries (radarr, radarr-kids, radarr-4k), so they say 0", text(h))
        self.assertEqual(h.count("(Radarr says 0: the title isn't in this library)"), 3)
        self.assertLess(h.index("A name gets a score"), h.index("<h2>radarr</h2>"))

    def test_two_apps_in_one_sentence(self):
        rows = [dict(self.one("", 0, False)["instances"][0], app=a, instance=a) for a in ("radarr", "sonarr")]
        self.assertIn("A name gets a score in Radarr and Sonarr only for", text(S.explain_unscored_note(rows)))

    def test_your_file_first_and_the_other_libraries_folded(self):
        """1.2.5 (F9-7)"""
        res = self.one("x265 SEV", 4860, True)
        res["instances"][0]["file"] = {"upgrade": True, "why": "score", "words": "Your <file> scores 1.", "read_at": int(time.time())}
        res["instances"] += [dict(self.one("", 0, False)["instances"][0], instance=n) for n in ("radarr-kids", "sonarr")]
        t, libs = "A.Film.2020.1080p.BluRay.x265-SEV", ["radarr", "radarr-kids", "sonarr"]
        h = S.render_explain(res, t, None, libs)
        self.assertIn("<p class=yourfile><b>Your &lt;file&gt; scores 1.</b></p><p class=mut>" + S.EXPLAIN_FILE_ONLY + "</p>", h)
        fold = h.index("<details class=hfold id=elsewhere><summary>2 other libraries: the title isn't there</summary>")
        self.assertLess(h.index("class=yourfile"), h.index("class=verdict"))
        self.assertLess(h.index("<h2>radarr</h2>"), fold)
        self.assertLess(fold, h.index("<h2>radarr-kids</h2>"))
        self.assertLess(fold, h.index("A name gets a score"))                  # their reason is in the fold with them
        self.assertEqual(h.count("<details"), h.count("</details>"))
        # a library picked by you, or the title in none of them: nothing is folded
        self.assertNotIn("id=elsewhere", S.render_explain(res, t, "radarr", libs))
        res["instances"] = res["instances"][1:]
        h = S.render_explain(res, t, None, libs)
        self.assertNotIn("id=elsewhere", h)
        self.assertNotIn("yourfile", h)

    def test_two_libraries_with_the_title_answer_each(self):
        res = self.one("x265 SEV", 4860, True)
        res["instances"].append(dict(res["instances"][0], instance="radarr-kids"))
        for i, r in enumerate(res["instances"]):
            r["file"] = {"words": f"Answer {i}.", "read_at": int(time.time())}
        h = S.render_explain(res, "A.Film.2020.1080p.BluRay.x265-SEV", None, ["radarr", "radarr-kids"])
        self.assertIn("Answer 0.", h)
        self.assertIn("Answer 1.", h)
        self.assertNotIn("id=elsewhere", h)

    def test_an_older_answer_says_when_the_file_was_read(self):
        res = self.one("x265 SEV", 4860, True)
        res["instances"][0]["file"] = {"words": "W.", "read_at": int(time.time()) - 185}
        h = S.render_explain(res, "A.Film-SEV", None, ["radarr"])
        self.assertIn("Your file was read 3 min ago (<a href='/explain?title=A.Film-SEV&amp;fresh=1'>read it again</a>).", h)

    def test_a_library_this_tool_does_not_score_gets_the_score_only(self):
        r = {"live": {"score": 30, "formats": []}}
        v = S.explain_verdict(r)
        self.assertIn("+30", v)
        self.assertNotIn("no rank matched", v)

    def test_the_app_note_links_every_library(self):
        h = S.render_explain(self.one(""), "A.Film.2020.1080p.BluRay.x264-NOBODY", None, ["radarr"], app="radarr")
        self.assertIn("This looks like a movie release, so only the Radarr libraries explain it.", h)
        self.assertIn("href='/explain?title=A.Film.2020.1080p.BluRay.x264-NOBODY'>Explain it in every library</a>",
                      h)
        h = S.render_explain(self.one(""), "Show.S01E02.1080p.WEB.x265-SEV", None, ["sonarr"], app="sonarr")
        self.assertIn("an episode or season release, so only the Sonarr libraries", h)

    def test_which_app_a_release_is(self):
        for t in ("Show.S01E02.1080p.WEB.x265-SEV", "Show.S02.1080p.BluRay.x265-SEV", "Show.1x02.720p.HDTV.x264-GRP",
                  "Daily.Show.2024.01.15.1080p.WEB.h264-GRP", "Show.Season.2.1080p.WEB.x265-GRP",
                  "Show.S01E01E02.1080p-G", "Show.S01E01-E02.1080p.WEB-G", "Show.S01E01-02.1080p.WEB-G",
                  "Show.E05.1080p.WEB.x265-GRP", "Show.Series.1.1of6.720p.x264-G", "Show.2010.S01E01.1080p-G"):
            self.assertEqual(S.release_app(t), "sonarr", t)
        for t in ("Dune.2021.1080p.BluRay.x265-SEV", "Se7en.1995.1080p.BluRay.x264-GRP", "Heat.1995.2160p.WEB-DL-X",
                  "Blade.Runner.2049.2017.1080p.BluRay.x265-G", "A.Film.2019.1080p.BluRay.E-AC3.x265-G"):
            self.assertEqual(S.release_app(t), "radarr", t)
        # unclear: no year and no episode mark (absolute numbering), or a year and a 1x02 a movie can have
        for t in ("One.Piece.1071.1080p.WEB.x265-GRP", "10x10.2018.1080p.BluRay.x264-GRP", "Some.Name.1080p.WEB-G"):
            self.assertIsNone(S.release_app(t), t)
        self.assertEqual(S.explain_href("A.B.1080p", app="radarr"), "/explain?title=A.B.1080p&app=radarr")
        self.assertEqual(S.explain_href("A.B.1080p", "radarr", app="radarr"), "/explain?title=A.B.1080p&instance=radarr")
        self.assertEqual(S.explain_href("A.B.1080p", app="lidarr"), "/explain?title=A.B.1080p")


class ExplainApp(C.ServiceBase):
    """5.F11: the service asks arrtool for one app's libraries, nothing else changes"""
    def test_app_goes_to_arrtool(self):
        svc = self.service({})
        ran = []

        def run(args):
            ran.append(args)
            return subprocess.CompletedProcess(args, 0, '{"title": "x", "instances": []}\n', "")
        svc.explain_runner = run
        svc.explain("Dune.2021.1080p.BluRay.x265-SEV", None, "radarr")
        self.assertEqual(ran[-1][-2:], ["--app", "radarr"])
        svc.explain("Dune.2021.1080p.BluRay.x265-SEV", "radarr", "sonarr")
        self.assertEqual(ran[-1][-2:], ["--only", "radarr"])                 # a library picked wins
        with self.assertRaises(ValueError):
            svc.explain("Dune.2021.1080p.BluRay.x265-SEV", None, "lidarr")
        self.assertEqual(len(ran), 2)

    def test_bench_respects_app(self):
        model = T.Model(config_path=I.CONFIG)
        model.cli_app = "sonarr"
        res = T.bench_titles(model, ["Dune.2021.1080p.BluRay.x265-SEV"])
        self.assertTrue(res[0]["instances"])
        self.assertEqual({r["app"] for r in res[0]["instances"]}, {"sonarr"})


class FindRedirect(D.HttpBase):
    """5.F11, the handler: Find narrows to one app only when the config has both, and Explain ignores another app="""
    def location(self, q):
        code, _b, h = self.req("GET", "/find?q=" + urllib.parse.quote(q))
        self.assertEqual(code, 303)
        return h["Location"]

    def test_both_apps_narrow_a_clear_name_only(self):
        self.start()
        self.assertTrue(self.location("Dune.2021.1080p.BluRay.x265-SEV").endswith("&app=radarr"))
        self.assertTrue(self.location("Show.S01E01E02.1080p.WEB.x265-SEV").endswith("&app=sonarr"))
        self.assertNotIn("app=", self.location("One.Piece.1071.1080p.WEB.x265-SEV"))     # unclear: every library

    def test_one_app_config_never_narrows(self):
        self.cfg["instances"] = {n: c for n, c in self.cfg["instances"].items() if c.get("app") == "radarr"}
        self.assertTrue(self.cfg["instances"])
        self.start()
        for q in ("Dune.2021.1080p.BluRay.x265-SEV", "Show.S01E02.1080p.WEB.x265-SEV"):
            self.assertNotIn("app=", self.location(q), q)

    def test_explain_ignores_another_app(self):
        self.start()
        ran = []

        def run(args):
            ran.append(args)
            return subprocess.CompletedProcess(args, 0, '{"title": "x", "instances": []}\n', "")
        self.svc.explain_runner = run
        code, body, _h = self.req("GET", "/explain?title=Dune.2021.1080p.BluRay.x265-SEV&app=bogus")
        self.assertEqual(code, 200)
        self.assertTrue(ran)
        self.assertNotIn("--app", ran[-1])
        self.assertNotIn("bogus", body.decode())
        self.req("GET", "/explain?title=Dune.2021.1080p.BluRay.x265-SEV&app=radarr")
        self.assertEqual(ran[-1][-2:], ["--app", "radarr"])


class BigDemo(unittest.TestCase):
    """the [demo hides it] states on the big demo"""
    @classmethod
    def setUpClass(cls):
        from _bigdemo import big_demo
        cls.demo = big_demo()

    @classmethod
    def tearDownClass(cls):
        cls.demo.close()

    def location(self, path):
        class NoRedirect(urllib.request.HTTPRedirectHandler):
            def redirect_request(self, *a, **k):
                return None
        op = urllib.request.build_opener(NoRedirect)
        try:
            op.open(f"http://127.0.0.1:{self.demo.port}{path}", timeout=30)
        except urllib.error.HTTPError as e:
            return e.code, e.headers.get("Location")
        return 200, None

    def test_ranks_shows_only_the_library_copies(self):
        from _bigdemo import get
        # review 6 (F1-9): the demo's radarr has an Efficient copy now (Keep, Lossless, Efficient); sonarr has Keep
        # and Efficient, not Lossless: its ladder has no Lossless column and folds Lossless under the table
        st, h = get(self.demo.port, "/ladder?lib=sonarr&scores=1")
        self.assertEqual(st, 200)
        sec = read(h).all(id="lscores")[0]
        self.assertEqual([(t.text, t.get("title")) for t in sec.all("th")][2:],
                         [("Efficient", "1080p · Efficient"), ("Keep", "1080p · Keep")])            # 5.17
        st, h = get(self.demo.port, "/ladder?lib=radarr&scores=1")
        t = read(h).all(id="lscores")[0].text
        self.assertNotIn("rung", t)
        m = re.search(r"(\d+) lower x265 ranks on this ladder score 0", t)                            # 1.F53
        self.assertTrue(m)
        zero = set(S.tiers_data()["variants"]["Lossless"]["zero_tiers"])
        on = [r for r in self.demo.svc.tier_ladder("radarr")["rows"] if r["tier"] in zero]
        self.assertEqual(int(m.group(1)), len(on))
        t = read(get(self.demo.port, "/ladder?lib=radarr&tab=groups")[1]).all(id="lgroups")[0].text
        self.assertIn("Kira and KIRA are 2 spellings of one name", t)                                 # 7.4+ext

    def test_the_groups_search_filters_suggested(self):
        from _bigdemo import get
        st, h = get(self.demo.port, "/ladder?lib=radarr&tab=groups&q=Lumen")
        self.assertEqual(st, 200)
        sec = read(h).all(id="suggested-ranks")[0].text
        self.assertIn("(1 of 18)", sec)                                      # 1.F75
        self.assertNotIn("PixelForge", sec)

    def test_find_sends_a_movie_release_to_radarr_libraries(self):
        import make as M
        where = {}
        for lib, _i, t in M.DEMO_TITLES:
            where.setdefault(t, set()).add(lib)
        # a movie the main Radarr library doesn't hold but another Radarr library does
        movie = next(t for t, libs in sorted(where.items()) if "radarr" not in libs and "radarr-kids" in libs)
        rel = ".".join(re.findall(r"[A-Za-z0-9]+", movie)) + ".2019.1080p.BluRay.x265-SEV"
        st, loc = self.location(f"/find?q={urllib.request.quote(rel)}")
        self.assertEqual(st, 303)
        self.assertTrue(loc.endswith("&app=radarr"), loc)                    # 5.F11
        from _bigdemo import get, plain_names
        st, h = get(self.demo.port, loc)
        self.assertEqual(st, 200)
        h = plain_names(h)
        heads = re.findall(r"<section><h2>([^<]+)</h2>(?:<p class=yourfile>.*?</p><p class=mut>.*?</p>)?<p class=verdict>", h)
        self.assertTrue(heads)
        self.assertTrue(all(x.startswith("radarr") for x in heads), heads)
        held = [x in where[movie] for x in heads]
        self.assertTrue(held[0], heads)                                      # the libraries holding the title first
        self.assertEqual(held, sorted(held, reverse=True), heads)
        self.assertIn("radarr", heads)
        self.assertIn("This looks like a movie release", h)
        # 1.F52: the other Radarr libraries don't hold it and say 0, with the reason
        self.assertIn("only for a title that is in the library", h)
        # 1.2.5 (F9-7): those are folded, under the one that says what the release means for your file
        self.assertIn(f"{held.count(False)} other libraries: the title isn't there</summary>", h)
        self.assertEqual(h.count("class=yourfile"), held.count(True))
        st, loc = self.location("/find?q=Some.Show.S01E02.1080p.WEB.x265-SEV")
        self.assertTrue(loc.endswith("&app=sonarr"), loc)


if __name__ == "__main__":
    unittest.main()
