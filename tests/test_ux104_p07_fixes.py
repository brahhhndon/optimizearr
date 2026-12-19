"""1.0.4 UX, package P07 review fixes: Mis-scored files and the Naming fix.

- 1.F16: step 2 counts as set only when rename-format.json's record is not older than the preview; a preview made
  after the record that still lists a diff (the old format set back, as the Undo says) offers Set the format… again,
  and the Rename confirms' warning comes back.
- 4.F7: the undo lists every field set-format changed: the Rename Episodes/Movies switch and the folder format too.
- 4.5: x265 file matches no rank counts the names that lack the codec and says Rename… adds it.
- 4.F8: the "loses the release group" warning skips WEB-DL, Blu-ray, DTS-HD and the like.
- 3.F18: the pilot's search link says to search by hand when it doesn't open; the address is checked whole.
- 1.10: the filtered lead and To fix say what their counts leave out; the stale banner is valid HTML and its words
  match the button."""
import json
import os
import re
import sys
import tempfile
import types
import unittest
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.dirname(HERE))
import _testenv  # noqa: E402,F401  each test starts clean (tests/_testenv.py)
import arrtool as T  # noqa: E402
import service as S  # noqa: E402
import test_adversarial as RV  # noqa: E402
import test_decisions as D  # noqa: E402
import test_ux104_p07 as P  # noqa: E402

text = P.text


def svc_for(sd):
    svc = types.SimpleNamespace(state_dir=sd, cfg={"instances": {"sonarr": {"app": "sonarr"},
                                                                 "radarr": {"app": "radarr"}}},
                                page_write_state=lambda: {}, auth_on=lambda: True,
                                sweep_alive=lambda: False, sweep_lock_held=lambda: False)
    svc.ms_search_bases = lambda: S.Service.ms_search_bases(svc)
    svc.naming_state = lambda: S.Service.naming_state(svc)
    return svc


def write(sd, name, data):
    with open(os.path.join(sd, name), "w") as fh:
        json.dump(data, fh)


class FormatSetSince(unittest.TestCase):
    """1.F16: a record older than a preview that still lists the diff is not 'set'"""
    def state(self, at, made):
        with tempfile.TemporaryDirectory() as sd:
            write(sd, "rename-plan.json", dict(P.PLAN, made=made))
            write(sd, T.RENAME_FORMAT, {n: {"hash": P.PLAN["hash"][n], "at": at, "old": {}} for n in P.PLAN["hash"]})
            svc = svc_for(sd)
            return S.Service.naming_state(svc), S.Service.naming_format_todo(svc, "sonarr")

    def test_a_preview_after_the_record_that_still_lists_the_diff_is_not_set(self):
        st, todo = self.state("2026-12-09T10:00:00", "2026-12-09T11:00:00.123456")
        self.assertEqual(st["format_set"], [])
        self.assertTrue(todo)                                 # the Rename confirms' amber warning is back
        h = S.render_naming(P.naming_st(format_set=st["format_set"]))
        self.assertIn("Set the format…", h)
        self.assertNotIn("Rename this one…", h)

    def test_a_record_after_the_preview_is_set(self):
        st, todo = self.state("2026-12-09T11:00:00", "2026-12-09T10:00:00.5")
        self.assertEqual(st["format_set"], ["radarr", "sonarr"])
        self.assertFalse(todo)

    def test_the_same_second_counts_as_set(self):
        st, _ = self.state("2026-12-09T10:00:00", "2026-12-09T10:00:00.900000")
        self.assertEqual(st["format_set"], ["radarr", "sonarr"])

    def test_a_time_that_cannot_be_read_is_not_set(self):
        for at, made in (("x", "2026-12-09T10:00:00"), ("2026-12-09T11:00:00", None)):
            st, todo = self.state(at, made)
            self.assertEqual(st["format_set"], [], (at, made))
            self.assertTrue(todo)

    def test_step_three_waits_only_for_libraries_not_set(self):
        plan = dict(P.PLAN, order=[{"instance": "radarr", "id": 2, "title": "Dune", "monitored": True}])
        h = S.render_naming(P.naming_st(plan=plan, order=plan["order"], format_set=["sonarr"]))
        self.assertIn("After step 2 for radarr:", text(h))
        self.assertNotIn("After step 2 for radarr, sonarr", text(h))


class FullUndo(RV.Base):
    """4.F7: the Rename switch and the folder format are in the record and the Undo"""
    def test_record_keeps_the_switch_and_the_folder(self):
        want = {"standardEpisodeFormat": "{Series Title} [x265]-{Release Group}", "renameEpisodes": True,
                "seriesFolderFormat": "{Series Title} {tvdb-{TvdbId}}"}
        T.rename_format_record(self.model, "sonarr", want, {"standardEpisodeFormat": "{Series Title}",
                                                           "renameEpisodes": False,
                                                           "seriesFolderFormat": "{Series Title}", "x": None})
        rec = T.read_json_quiet(T.state_path(self.model, T.RENAME_FORMAT))["sonarr"]
        self.assertEqual(rec["old"], {"standardEpisodeFormat": "{Series Title}", "renameEpisodes": False,
                                      "seriesFolderFormat": "{Series Title}"})
        h = S.naming_undo_html({"sonarr": rec["old"]}, ["sonarr"])
        t = text(h)
        self.assertIn("sonarr, Rename episodes: was off", t)
        self.assertIn("sonarr, Series folder: {Series Title}", t)
        self.assertIn("sonarr, Episode file name: {Series Title}", t)
        self.assertLess(t.index("Episode file name"), t.index("Series folder"))
        self.assertLess(t.index("Series folder"), t.index("Rename episodes"))

    def test_state_reads_bools_from_the_record(self):
        with tempfile.TemporaryDirectory() as sd:
            write(sd, "rename-plan.json", P.PLAN)
            write(sd, T.RENAME_FORMAT, {"sonarr": {"hash": "h", "at": "2026-12-09T11:00:00",
                                                   "old": {"renameEpisodes": False, "seriesFolderFormat": "f"}}})
            st = S.Service.naming_state(svc_for(sd))
        self.assertEqual(st["format_old"], {"sonarr": {"renameEpisodes": False, "seriesFolderFormat": "f"}})

    def test_confirm_undo_is_built_from_the_whole_diff(self):
        pend = {"sonarr": {"standardEpisodeFormat": ["{Series Title}", "{Series Title} [x265]-G"],
                           "renameEpisodes": [False, True],
                           "seriesFolderFormat": ["{Series Title}", "{Series Title} {tvdb-{TvdbId}}"]}}
        t = text(S.naming_confirm_text("rename-format", P.naming_st(pending_format=pend), {}))
        self.assertIn("Rename episodes: was off", t)
        self.assertIn("Series folder: {Series Title}", t)
        self.assertIn("Episode file name: {Series Title}", t)


def no_rank_report():
    rows = [P.row("no_tier_match", "Has Both", 1),
            P.row("no_tier_match", "No Codec", 2, name="No.Codec.1080p.BluRay-SEV")]
    return {"at": "2026-12-01T00:00:00+00:00", "instances": {
        "radarr": {"app": "radarr", "counts": {"no_tier_match": 2}, "rows": rows}}}


class NoRankSplit(unittest.TestCase):
    """4.5: renaming is said to help only the names that lack the codec"""
    def test_split_counts_names_with_both(self):
        self.assertEqual(S.no_rank_split(no_rank_report()["instances"]["radarr"]["rows"]), (1, 2))

    def test_fold_and_lead_say_the_rest_lack_the_codec(self):
        mm = no_rank_report()
        h = S.render_mismatches(mm, lambda n, c, r: [], None, "", {}, P.LIBS, full=mm)
        t = text(h)
        self.assertIn("1 of them already carry the codec and the release group: renaming won't help those.", t)
        self.assertIn("The rest lack the codec in the name: Rename… on the row adds it.", t)
        self.assertNotIn("renaming won't change that", t)
        self.assertIn("2 files matched no rank: 1 of them already carry the codec and the group. The rest lack the "
                      "codec in the name (Rename… adds it)", t)
        nc = h[h.index(">No Codec</a>"):]
        self.assertIn(">Rename…</button>", nc[:nc.index("</tr>")])      # lacks the codec: Rename… on its row

    def test_all_with_both_keeps_the_old_words(self):
        mm = no_rank_report()
        mm["instances"]["radarr"]["rows"] = mm["instances"]["radarr"]["rows"][:1]
        mm["instances"]["radarr"]["counts"] = {"no_tier_match": 1}
        t = text(S.render_mismatches(mm, lambda n, c, r: [], None, "", {}, P.LIBS, full=mm))
        self.assertIn("They already carry the codec and the release group, so renaming won't change that.", t)
        self.assertIn("1 file already carries the codec and the group but matched no rank", t)


class NoRankToFix(D.HttpBase):
    def test_to_fix_advice_follows_the_rows(self):
        self.start()
        os.makedirs(self.svc.state_dir, exist_ok=True)
        write(self.svc.state_dir, S.REPORTS["mismatches"], no_rank_report())
        r = next(x for x in self.svc.fix_items() if x["area"] == "misscored")
        self.assertEqual(r["fix"], S.MISMATCH_NO_RANK_MIXED_FIX)
        mm = no_rank_report()
        mm["instances"]["radarr"]["rows"] = mm["instances"]["radarr"]["rows"][:1]
        write(self.svc.state_dir, S.REPORTS["mismatches"], mm)
        r = next(x for x in self.svc.fix_items() if x["area"] == "misscored")
        self.assertEqual(r["fix"], S.MISMATCH_CAUSE_FIX["no_tier_match"])


class GroupLosses(unittest.TestCase):
    """4.F8: quality, audio and year words are no release group"""
    def test_hyphenated_quality_words_are_no_group(self):
        for old in ("Movie 2019 1080p WEB-DL.mkv", "Movie 2019 Blu-ray.mkv", "Movie 2019 DTS-HD.mkv",
                    "Movie 2019 AAC-LC.mkv", "Movie 2019 DTS-HD MA-ES.mkv", "Movie.2019-1080p.mkv", "Movie-2019.mkv"):
            self.assertEqual(S.rename_losses(old, "Movie (2019) Bluray-1080p.mkv"), [], old)
        self.assertEqual(S.rename_losses("Movie 2019 x265-SEV.mkv", "Movie (2019).mkv"),
                         ["the release group (SEV)", "the codec (x265)"])


class PilotFind(unittest.TestCase):
    """3.F18"""
    def test_link_with_a_plain_fallback_and_the_title(self):
        h = S.pilot_find_html("Silo", [("Plex", "http://plex.local:32400")])
        self.assertIn("href='http://plex.local:32400/web/index.html#!/search?query=Silo'", h)
        self.assertIn("if the link doesn't open, open Plex yourself and search for Silo", text(h))

    def test_the_address_is_checked_whole(self):
        self.assertTrue(S.MS_BASE_RX.match("http://jf.local:8096/jellyfin"))
        for bad in ("http://plex.local:32400\nx", "http://plex.local/a?b=1", "http://plex.local/a b", "ftp://x"):
            self.assertIsNone(S.MS_BASE_RX.match(bad), bad)
            self.assertNotIn("href=", S.pilot_find_html("Silo", [("Plex", bad)]))


class CountsAndBanner(unittest.TestCase):
    """1.10 nits"""
    def test_to_fix_says_shown_of_all_when_rows_are_left_out(self):
        items = [{"area": "misscored", "id": f"m:{n}", "nfiles": k, "ignored": n == "b", "what": n, "detail": "",
                  "fix": "f", "library": n, "new": False} for n, k in (("a", 3), ("b", 4))]
        h = S.render_fix(items, area="misscored")
        self.assertIn("3 files in 1 group shown (7 files in 2 groups in all)", text(h))
        items[1]["ignored"] = False
        h = S.render_fix(items, area="misscored")
        self.assertIn("7 files in 2 groups.", text(h))
        self.assertNotIn("in all", text(h))

    def page(self, info):
        mm = P.report()
        with mock.patch.object(S, "JOB_INFO_FN", lambda n: info):
            return S.render_mismatches(mm, lambda n, c, r: [], None, "", {}, P.LIBS,
                                       applied_at="2026-12-02T00:00:00+00:00", full=mm)

    def test_stale_banner_has_no_form_in_a_paragraph(self):
        h = self.page({"run_now": True})
        sec = re.search(r"<section class=warn>.*?</section>", h, re.S).group(0)
        self.assertNotRegex(sec, r"<p>[^<]*<form")
        self.assertIn("<div class=btnrow>", sec)
        self.assertIn("Check again runs the audit now", text(sec))

    def test_stale_banner_words_follow_the_button(self):
        sec = re.search(r"<section class=warn>.*?</section>", self.page({"run_now": True, "run_now_wait": 90}),
                        re.S).group(0)
        self.assertNotIn("Check again runs the audit now", text(sec))
        self.assertIn("when the button's wait ends", text(sec))
        sec = re.search(r"<section class=warn>.*?</section>", self.page({}), re.S).group(0)
        self.assertNotIn("Check again", text(sec))
        self.assertIn("The nightly audit will redo it", text(sec))


class PageWriteBox(unittest.TestCase):
    """4.F25 outside the Naming fix: Backups' box shows only the running restore, not the last run's output"""
    def test_backups_shows_only_the_running_restore(self):
        run = {"kind": "restore", "rc": 0, "at": "2026-12-09T09:00:00", "lines": ["old restore output"],
               "summary": "restored", "running": True}
        h = S.page_write_html(run, ("restore",))
        self.assertIn("is running", h)
        self.assertNotIn("old restore output", h)
        run["running"] = False
        self.assertIn("old restore output", S.page_write_html(run, ("restore",)))


if __name__ == "__main__":
    unittest.main()
