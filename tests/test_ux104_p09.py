"""1.0.4 UX, package P09: To fix rows whose advice fits the row.

- 4.6 / 7.24 / 1.F40: Audio language rows split into "English is in the file, just not first" (no Search now) and "No
  track in English" (Search now); movie or show by the library's app; language names with repeats collapsed
  (lang_words); a file listed under Audio language and Dubbed is marked on the Dubbed row, with the same buttons, and
  counted once.
- 4.11: Keep ideas in a library with no Keep collapse to one line per library, shown and not counted (Status, the tab
  and "ideas, up to X GB to free"), under "Often-watched titles to protect".
- 4.F5: the import check's kinds are listed worst first, with their counts, above the rows (one row builder).
- 4.F4: "Encodes far smaller" rows name the episode and the file, the group as the ranks spell it, and the red button
  names the episode. 4.14: Replace file…'s confirm says the title stays missing if nothing is found, the file's score,
  and to try Interactive Search first.
- 4.F23 / 4.F24: unreleased requests fold into one line; dubbed and subtitle rows get one Interactive Search per season
  and say "Specials" for season 0.
- 3.6 / 7.13: Remux rows lead in plain words, the command line folds, "File now:" and "Grabbed as:".
- 2.16: one title builder (title_words) never adds a year twice.
- 3.17: loop advice as short steps with links (on the list, Review one by one and the title page); "Open on To fix →"
  lands on the row (its library in the address, so a remembered library filter can't hide it); failed-job advice
  links its places. 3.F15: TRaSH rows the TRaSH page has "nothing to do" for stay off To fix; Review on TRaSH opens the fold.
- 3.F17: media-server rows carry a library (not a Plex section), the file and a link to the title. 7.F19: "5 series"
  with a link to each series."""
import json
import os
import re
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.dirname(HERE))
import _testenv  # noqa: E402,F401  each test starts clean (tests/_testenv.py)
import arrtool as T  # noqa: E402
import service as S  # noqa: E402
import test_container as C  # noqa: E402
from _bigdemo import big_demo, get, text  # noqa: E402

AT = "2026-12-10T03:00:00"


def setUpModule():
    global DEMO
    DEMO = big_demo()


def tearDownModule():
    DEMO.close()


def wj(svc, name, data):
    with open(os.path.join(svc.state_dir, name), "w") as fh:
        json.dump(data, fh)


def plain(h):
    import html as _h
    return " ".join(_h.unescape(re.sub(r"<[^>]+>", " ", str(h))).split())


class Words(unittest.TestCase):
    def test_title_words_never_doubles_the_year(self):
        self.assertEqual(S.title_words("Invasion (2021)", 2021), "Invasion (2021)")
        self.assertEqual(S.title_words("Dune", 2021), "Dune (2021)")
        self.assertEqual(S.title_words("Show", 2021, 2), "Show S02")
        self.assertEqual(S.title_words("Show", None, 0), "Show Specials")
        self.assertEqual(S.title_words("Show", 2001, 19, episode="S19E04"), "Show · S19E04")
        self.assertEqual(S._row_title({"title": "Invasion (2021)", "year": 2021, "app": "sonarr"}), "Invasion (2021)")
        self.assertEqual(S._title({"title": "Top Gear America (2021)", "year": 2021}), "Top Gear America (2021)")

    def test_lang_words_names_and_collapses(self):
        self.assertEqual(S.lang_words("rus/rus/rus/rus/rus/rus/ukr/eng"), "Russian ×6, Ukrainian, English")
        self.assertEqual(S.lang_words(["fre", "ger", "ita", "spa"], limit=2), "French, German, +2 more")
        self.assertEqual(S.lang_words("und"), "unknown")
        self.assertEqual(S.lang_words("en"), "English")
        self.assertEqual(S.lang_words(""), "none")

    def test_language_sentences_read_back(self):
        k, w, who = S.lang_problem_words("first audio track is spa (spa/eng); players start with it")
        self.assertEqual((k, who), ("first", "English"))
        self.assertIn("Spanish (tracks: Spanish, English)", w)
        k, w, _ = S.lang_problem_words("audio is ita; wanted English")
        self.assertEqual((k, w), ("missing", "audio is Italian: no English track"))
        self.assertEqual(S.lang_problem_words('audio is tagged chi, and "Chinese" is a word in the title: probably '
                                              "a wrong tag, not a dub")[0], "tag")

    def test_episode_of_a_file_name(self):
        self.assertEqual(S.episode_of("Show.S19E04.1080p.WEB.x265-GRP.mkv"), "S19E04")
        self.assertEqual(S.episode_of("Show - s1e2 - Pilot.mkv"), "S01E02")
        self.assertEqual(S.episode_of("Movie.2020.1080p.mkv"), "")

    def test_season_list_says_specials(self):
        self.assertEqual(S.season_list_words([0, 1, 2]), "Specials, S1, S2")

    def test_request_blocker_in_words(self):
        self.assertEqual(S.request_blocker_words("radarr: not a sweep target: not released yet", "radarr"),
                         "the upgrade search skips it: not released yet")


class Rows(C.ServiceBase):
    def svc(self):
        s = self.service(jobs={})
        os.makedirs(s.state_dir, exist_ok=True)
        return s

    def area(self, svc, a):
        return [i for i in svc.fix_items() if i["area"] == a]

    def test_language_rows_split_by_kind_with_their_own_buttons(self):
        svc = self.svc()
        wj(svc, "import-check.json", {"at": AT, "instances": {
            "radarr": {"app": "radarr", "rows": [
                {"title": "Film A", "year": 2001, "item_id": 5, "file_id": 50, "file": "Film.A.mkv",
                 "problems": ["first audio track is spa (spa/eng); players start with it"]},
                {"title": "Film B", "year": 2002, "item_id": 6, "file_id": 60, "file": "Film.B.mkv",
                 "problems": ["audio is rus/rus/ukr; wanted English"]}]},
            "sonarr": {"app": "sonarr", "rows": [
                {"title": "Show C", "season": 1, "item_id": 7, "file_id": 70, "file": "Show.C.S01E01.mkv",
                 "problems": ["audio is ita; wanted English"]}]}}})
        rows = {i["what"]: i for i in self.area(svc, "language")}
        a, b, c = rows["Film A (2001)"], rows["Film B (2002)"], rows["Show C S01"]
        self.assertTrue(a["fix"].startswith(S.LANG_SERVER_HOW_ANY.format(who="English")))
        self.assertFalse(a.get("acts"))                                  # nothing to search for
        self.assertEqual(a.get("ref"), ("radarr", 5))
        self.assertIn("Spanish", a["detail"])
        self.assertTrue(b["fix"].startswith("Press Search on the row: it looks for a copy with English audio"))
        self.assertIn("If the movie was made", b["fix"])
        self.assertIn("If the show was made", c["fix"])
        self.assertEqual(b["detail"], "audio is Russian ×2, Ukrainian: no English track")
        self.assertIn("Search now", [x["label"] for x in b["acts"]])
        h = S.render_fix(svc.fix_items(), area="language")
        t = plain(h)
        self.assertNotIn("Advanced: the right track", t.split("no track in English")[1].split("Select")[0])
        self.assertIn("Advanced: the right track is in the file", t)        # under the "just not first" group

    def test_a_file_in_language_and_dubbed_is_marked_and_counted_once(self):
        svc = self.svc()
        wj(svc, "import-check.json", {"at": AT, "instances": {"radarr": {"app": "radarr", "rows": [
            {"title": "Film B", "year": 2002, "item_id": 6, "file_id": 60, "file": "Film.B.mkv",
             "problems": ["audio is fre; wanted English"]}]}}})
        wj(svc, "sub-audit.json", {"at": AT, "bazarr": {}, "instances": {"radarr": {"app": "radarr", "missing": [
            {"title": "Film B", "year": 2002, "id": 6, "audio": "fre", "subs": "none", "original": "English",
             "dub": True, "seasons": []}]}}})
        d = self.area(svc, "dubbed")[0]
        self.assertTrue(d.get("info"))
        self.assertIn("Also under Audio language", " ".join(d["why"]))
        self.assertIn("Search now", [x["label"] for x in d["acts"]])
        self.assertNotIn("dubbed", svc.fix_counts())
        self.assertEqual(svc.fix_counts().get("language"), 1)
        self.assertIn("See it under Audio language", S.render_fix(svc.fix_items(), area="dubbed"))

    def test_keep_ideas_without_keep_fold_into_one_uncounted_row(self):
        svc = self.svc()
        rows = [{"kind": "keep", "instance": "radarr", "id": 10 + i, "title": f"Film {i}", "year": 2000,
                 "plays": 3 + i, "gb": 5} for i in range(30)]
        rows.append({"kind": "keep", "instance": "sonarr", "id": 99, "title": "Show K", "year": 2010, "plays": 9})
        wj(svc, "watch-audit.json", {"at": AT, "rows": rows, "totals": {}})
        keep = self.area(svc, "keep")
        radarr = [i for i in keep if i["library"] == "radarr"]
        self.assertEqual(len(radarr), 1)
        self.assertTrue(radarr[0]["info"])
        self.assertIn("30 often-watched titles could get Keep", radarr[0]["what"])
        self.assertEqual(len(radarr[0]["files"]), 30)
        self.assertEqual(svc.fix_counts().get("keep"), 1)                # sonarr has Keep: its row counts
        son = [i for i in keep if i["library"] == "sonarr"][0]
        self.assertEqual(son["id"], "watch:sonarr:keep:99")             # the id it always had: a Hide stays
        self.assertEqual(S.FIX_AREAS["keep"], "Often-watched titles to protect")
        # 1.1.2 live review core-16: the list is on Suggestions now (protecting a copy isn't a storage idea)
        h = S.render_fix(svc.fix_items(), tab="suggestions")
        self.assertIn("1 suggestion , none", plain(h))                    # the folded row isn't one to count
        self.assertIn("30 titles", plain(h))

    def test_import_kinds_listed_worst_first(self):
        svc = self.svc()
        rows = [{"title": f"Show {i}", "season": 1, "item_id": 100 + i, "file_id": 1000 + i, "file": f"s{i}.mkv",
                 "problems": ["runs 20 min, expected about 45 (cut short, or a sample)"]} for i in range(5)]
        rows += [{"title": "Low", "season": 1, "item_id": 200, "file_id": 2000, "file": "low.mkv",
                  "problems": ["1.10 Mbit/s overall: small for 1080p"]},
                 {"title": "Bad", "season": 1, "item_id": 201, "file_id": 2001, "file": "bad.mkv",
                  "problems": ["no runtime: the file may be unreadable"]}]
        wj(svc, "import-check.json", {"at": AT, "instances": {"sonarr": {"app": "sonarr", "rows": rows}}})
        imp = self.area(svc, "import")
        self.assertEqual([i["igroup"] for i in imp[:2]], ["Unreadable", "Low bitrate"])
        t = plain(S.render_fix(svc.fix_items(), area="import"))
        self.assertIn("3 kinds here, worst first: Unreadable 1 · Low bitrate 1 · Shorter than expected 5", t)
        self.assertLess(t.index("Bad S01"), t.index("Show 0 S01"))

    def test_size_rows_name_the_episode_and_the_file(self):
        svc = self.svc()
        wj(svc, "group-audit.json", {"at": AT, "instances": {"sonarr": {"app": "sonarr", "rows": [], "size_outliers": [
            {"title": "Show Z", "season": 19, "group": "sev", "group_name": "SEV", "res": 1080, "codec": "x265",
             "gbh": 0.2, "median": 0.8, "n": 40, "file": "Show.Z.S19E04.1080p.x265-SEV.mkv", "item_id": 3,
             "file_id": 30}]}, "radarr": {"app": "radarr", "rows": [], "size_outliers": [
            {"title": "Film Y", "year": 1999, "season": None, "group": "oddgrp", "group_name": "OddGrp", "res": 1080,
             "codec": "x265", "gbh": 0.2, "median": 0.8, "n": 40, "file": "Film.Y.mkv", "item_id": 4,
             "file_id": 40}]}}})
        rows = {i["library"]: i for i in self.area(svc, "size")}
        self.assertEqual(rows["sonarr"]["what"], "Show Z · S19E04")
        self.assertEqual(rows["sonarr"]["acts"][0]["label"], "Replace file…")     # the row names the episode
        self.assertIn("File: Show.Z.S19E04.1080p.x265-SEV.mkv", rows["sonarr"]["why"])
        self.assertEqual(rows["radarr"]["what"], "Film Y (1999)")
        self.assertIn("OddGrp is usually", rows["radarr"]["detail"])

    def test_requests_not_out_yet_fold_into_one_line(self):
        svc = self.svc()
        req = [{"id": i, "title": f"Future {i}", "year": 2030, "instances": ["radarr"],
                "blocker": "radarr: not a sweep target: not released yet as Radarr counts it"} for i in range(4)]
        req.append({"id": 9, "title": "Now", "year": 2020, "instances": ["radarr"],
                    "blocker": "radarr: not a sweep target: unmonitored"})
        wj(svc, "requests-audit.json", {"at": AT, "requests": req})
        rows = self.area(svc, "requests")
        self.assertEqual(len(rows), 2)
        fold = next(i for i in rows if i.get("info"))
        self.assertEqual(fold["what"], "4 requests aren't released yet")
        other = next(i for i in rows if not i.get("info"))
        self.assertEqual(other["detail"].split(" · ")[0], "the upgrade search skips it: unmonitored")
        self.assertEqual(svc.fix_counts().get("requests"), 1)

    def test_dubbed_and_subs_rows_search_each_season(self):
        svc = self.svc()
        wj(svc, "sub-audit.json", {"at": AT, "bazarr": {}, "instances": {"sonarr": {"app": "sonarr", "missing": [
            {"title": "Show D (2021)", "year": 2021, "id": 8, "audio": "ita", "subs": "none", "original": "English",
             "dub": True, "seasons": [1, 2, 3], "files": 20},
            {"title": "Show E", "year": 2015, "id": 9, "audio": "jpn", "subs": "none", "original": "Japanese",
             "dub": False, "seasons": [0, 1]}]}}})
        d = self.area(svc, "dubbed")[0]
        self.assertEqual(d["what"], "Show D (2021) (S1, S2, S3)")
        self.assertEqual([a["label"] for a in d["acts"]],
                         ["Interactive Search season 1", "Interactive Search season 2", "Interactive Search season 3"])
        # one Interactive Search on the row, the other seasons under More (round 26, D7)
        self.assertNotIn("acts_shown", d)
        s = self.area(svc, "subs")[0]
        self.assertEqual(s["what"], "Show E (2015) (Specials, S1)")
        self.assertIn("Interactive Search: Specials", [a["label"] for a in s["acts"]])
        h = S.fix_actions(d, back="/fix")
        menu = h[h.index("class=rmenu"):]
        self.assertNotIn("Interactive Search season 1", menu)
        self.assertIn("Interactive Search season 2", menu)
        self.assertIn("Interactive Search season 3", menu)

    def test_remux_rows_in_plain_words(self):
        svc = self.svc()
        wj(svc, "mismatches.json", {"at": AT, "instances": {"radarr": {"app": "radarr", "counts": {}, "rows": [],
            "remux": [{"title": "Film R", "item": 4, "file": 41, "name": "Film.R.Remux.mkv",
                       "quality": "Remux-1080p", "to": "Bluray-1080p",
                       "why": ["the release name doesn't say Remux: Film.R.1080p.BluRay.x265-GRP",
                               "GRP is an x265 encoder (tier 2)"]}]}}})
        r = self.area(svc, "mislabeled-remux")[0]
        self.assertTrue(r["fix"].startswith("Press Fix the label… to set each file's quality"))
        self.assertNotIn("--apply", r["fix"])
        self.assertIn("File now: Film.R.Remux.mkv", r["why"])
        self.assertIn("Grabbed as: Film.R.1080p.BluRay.x265-GRP", r["why"])
        h = S.render_fix(svc.fix_items(), area="mislabeled-remux")
        self.assertIn("<summary>Command line</summary>", h)
        self.assertIn("arr's label for the file", plain(h))

    def test_loop_rows_give_steps_with_links(self):
        svc = self.svc()
        wj(svc, "upgrades.json", {"at": AT, "instances": {"radarr": {"app": "radarr", "flagged": [
            {"title": "Film L", "year": 2010, "item": 12, "key": "radarr:12", "flags": ["score went down"]}]}}})
        r = self.area(svc, "loops")[0]
        self.assertEqual(r["fix"], S.LOOP_FIX)
        two = S.render_fix([dict(r, ignored=False), dict(r, id=r["id"] + "x", ignored=False)], area="loops")
        # the same steps said once: 1.1.2 (F5-10) the first one, the rest behind one More
        self.assertEqual(two.count("<ul class=steps>"), 2)
        self.assertEqual(two.count("<details class=fxmore>"), 1)   # the steps' (the advice is short: whole)
        self.assertEqual("/upgrades?lib=radarr&q=Film%20L#needs", r["link"])
        h = S.fix_steps_html(r["steps"])
        self.assertIn("<a href='/settings?tab=libraries#lib-radarr'>Settings → Libraries</a>", h)  # no Keep there
        self.assertEqual(S.LOOPS_NAME, S.FIX_AREAS["loops"])
        href = S.fix_row_href(r)
        self.assertTrue(href.startswith("/fix?area=loops&q=Film%20L%20%282010%29&lib=radarr#r-fix-loops-"), href)
        self.assertIn("<a href='/upgrades?lib=radarr&amp;q=Film%20L#needs'>See the grabs</a>", h)
        self.assertNotIn("steps follow", S.LOOP_FIX + S.LOOP_FIX_SKIPPING)

    def test_trash_rows_with_nothing_to_do_stay_off(self):
        svc = self.svc()
        wj(svc, "trash-watch.json", {"at": AT, "rows": [
            {"kind": "regex_changed", "group": "GrpA", "note": "spec ReleaseTitleSpecification: /x/ -> /y/"},
            {"kind": "new_lq", "group": "GrpB", "note": "listed as LQ"}]})
        rows = self.area(svc, "trash")
        self.assertEqual([i["what"] for i in rows], ["GrpB"])
        self.assertEqual(rows[0]["detail"], "Low quality in TRaSH, in none of your lists: listed as LQ")
        self.assertEqual(rows[0]["link"], "/trash?open=t-new_lq#t-new_lq")
        rep = {"at": AT, "rows": [{"kind": "new_lq", "group": "GrpB"}, {"kind": "conflict", "group": "GrpC"}]}
        h = S.render_guides(rep, None, open_kind="t-new_lq")
        self.assertIn("id='t-new_lq'><details open>", h)
        self.assertIn("id='t-conflict'><details open>", h)                # the first one opens as before
        self.assertNotIn("<details open>", S.render_guides(rep, None, open_kind="t-new_lq'x").split("t-new_lq")[1][:20])

    def test_media_server_rows_carry_a_library_the_file_and_the_title(self):
        svc = self.svc()
        wj(svc, "plex-check.json", {"at": AT, "sections": [{"key": "1", "title": "Films", "instances": ["radarr"]},
                                                           {"key": "2", "title": "Mixed", "instances": None}],
                                    "missing": [{"instance": "radarr", "title": "Film M", "year": 2001, "id": 33,
                                                 "path": "/movies/Film M/f.mkv"}],
                                    "unmatched": [{"section": "Films", "title": "Film U", "year": 2003,
                                                   "files": ["/movies/Film U/u.mkv"], "rk": "9"}],
                                    "duplicates": [{"section": "Mixed", "title": "Film D", "year": 2004,
                                                    "files": ["/a.mkv", "/b.mkv", "/c.mkv"], "rk": "8"}],
                                    "stale": [], "watched_lost": []})
        rows = {i["what"]: i for i in self.area(svc, "plex")}
        m = rows["Film M (2001)"]
        self.assertEqual((m["library"], m["link"]), ("radarr", "/title?lib=radarr&id=33"))
        u = rows["Film U (2003)"]
        self.assertEqual(u["library"], "radarr")                          # the section's one library
        self.assertIn("File: /movies/Film U/u.mkv", u["why"])
        self.assertTrue(u["id"].startswith("plex:Films:"))                  # the id it always had
        dd = rows["Film D (2004)"]
        self.assertIsNone(dd["library"])
        self.assertIn("Plex library Mixed", dd["detail"])
        self.assertEqual(len(dd["files"]), 3)

    def test_anime_series_fold_says_series_with_links(self):
        svc = self.svc()
        wj(svc, T.HYGIENE_REPORT, {"at": AT, "instances": {"sonarr": {"app": "sonarr", "anime_type": [
            {"id": 4, "title": f"Anime {k}", "year": 2010, "type": "standard", "why": "genre Anime",
             "slug": f"anime-{k}"} for k in range(5)]}}})
        r = self.area(svc, "setup")[0]
        self.assertEqual(r["files_noun"], "series")
        h = S.render_fix(svc.fix_items(), area="setup")
        self.assertIn("<summary>5 series</summary>", h)
        self.assertIn("href='/title?lib=sonarr&amp;id=4'", h)

    def test_replace_confirm_says_it_may_stay_missing(self):
        f = {"do": "delete-file", "after": "search", "title": "Show · S19E04", "instance": "sonarr", "item": "3",
             "file": "30", "path": "x.mkv"}
        ct = S.act_confirm_text(f, {"score": 1200, "recycle": "/bin"})
        t = plain(str(ct))
        self.assertIn("Until a new copy downloads, it is gone from your media server", t)
        self.assertIn("it stays missing (it shows on Wanted)", t)
        self.assertIn("This file scores 1,200 now", t)
        self.assertIn("Interactive Search", t)
        self.assertNotIn("stays missing", plain(str(S.act_confirm_text(dict(f, after="unmonitor"), {}))))

    def test_failed_job_advice_links_its_places(self):
        ew = S.last_run_words("queue-clean", {"summary": "SAFETY STOP: radarr: 14 of 20 at once (limit 10)"})
        self.assertIn("<a href='/queue'>Look at Queue</a>", ew.fix)
        self.assertIn("open=queue_clean", ew.fix)


class ReviewTitleAndLinks(C.ServiceBase):
    """the fixer's pass: Review one by one and the title page show what the list shows; a hidden or resolved language
    row leaves its Dubbed row counted; a series stays counted; Open on To fix → carries the row's library"""
    def svc(self):
        s = self.service(jobs={})
        os.makedirs(s.state_dir, exist_ok=True)
        return s

    def area(self, svc, a):
        return [i for i in svc.fix_items() if i["area"] == a]

    def review(self, svc, area):
        return S.render_fix_review(svc.fix_items(), area, 0, libs=svc.libs())

    def test_review_card_loop_row_has_its_steps(self):
        svc = self.svc()
        wj(svc, "upgrades.json", {"at": AT, "instances": {"radarr": {"app": "radarr", "flagged": [
            {"title": "Film L", "year": 2010, "item": 12, "key": "radarr:12", "flags": ["score went down"]}]}}})
        h = self.review(svc, "loops")
        self.assertIn("<ul class=steps>", h)
        self.assertIn("See the grabs</a>", h)
        self.assertNotIn("steps follow", plain(h))

    def test_review_card_missing_language_row_has_no_mkvtoolnix_and_names_the_file(self):
        svc = self.svc()
        wj(svc, "import-check.json", {"at": AT, "instances": {"radarr": {"app": "radarr", "rows": [
            {"title": "Film B", "year": 2002, "item_id": 6, "file_id": 60, "file": "Film.B.mkv",
             "problems": ["audio is rus; wanted English"]}]}}})
        t = plain(self.review(svc, "language"))
        self.assertIn("no track in English", t)
        self.assertNotIn("Advanced: the right track", t)
        self.assertIn("File: Film.B.mkv", t)

    def test_review_card_remux_row_folds_its_command_with_what_it_does(self):
        svc = self.svc()
        wj(svc, "mismatches.json", {"at": AT, "instances": {"radarr": {"app": "radarr", "counts": {}, "rows": [],
            "remux": [{"title": "Film R", "item": 4, "file": 41, "name": "Film.R.Remux.mkv",
                       "quality": "Remux-1080p", "to": "Bluray-1080p",
                       "why": ["the release name doesn't say Remux: Film.R.1080p.BluRay.x265-GRP"]}]}}})
        self.assertTrue(self.area(svc, "mislabeled-remux")[0].get("cmd"))
        h = self.review(svc, "mislabeled-remux")
        self.assertIn("<summary>Command line</summary>", h)
        self.assertIn("repair-quality --undo", plain(h))
        self.assertIn("Grabbed as: Film.R.1080p.BluRay.x265-GRP", plain(h))

    def test_review_card_lists_series_with_links_not_a_dict(self):
        svc = self.svc()
        wj(svc, T.HYGIENE_REPORT, {"at": AT, "instances": {"sonarr": {"app": "sonarr", "anime_type": [
            {"id": 4, "title": f"Anime {k}", "year": 2010, "type": "standard", "why": "genre Anime",
             "slug": f"anime-{k}"} for k in range(5)]}}})
        h = self.review(svc, "setup")
        self.assertIn("<summary>5 series</summary>", h)
        self.assertIn("href='/title?lib=sonarr&amp;id=4'", h)
        self.assertNotIn("{&#x27;text&#x27;", h)
        self.assertNotIn("'text':", plain(h))

    def test_title_page_loop_row_shows_its_steps(self):
        svc = self.svc()
        wj(svc, "upgrades.json", {"at": AT, "instances": {"radarr": {"app": "radarr", "flagged": [
            {"title": "Film L", "year": 2010, "item": 12, "key": "radarr:12", "flags": ["score went down"]}]}}})
        r = self.area(svc, "loops")[0]
        res = {"instance": "radarr", "id": 12, "app": "radarr", "title": "Film L", "files": []}
        h = S.render_title(res, {"fix": [r]}, [], {"radarr": {"app": "radarr"}}, {})
        self.assertIn("<ul class=steps>", h)
        self.assertIn("See the grabs</a>: the chain of copies on Upgrades.", h)
        self.assertNotIn("steps follow", plain(h))

    def lang_and_dub(self, svc, app="radarr", lib="radarr"):
        wj(svc, "import-check.json", {"at": AT, "instances": {lib: {"app": app, "rows": [
            {"title": "Film B", "year": 2002, "item_id": 6, "file_id": 60, "file": "Film.B.mkv",
             "season": 1 if app == "sonarr" else None, "problems": ["audio is fre; wanted English"]}]}}})
        wj(svc, "sub-audit.json", {"at": AT, "bazarr": {}, "instances": {lib: {"app": app, "missing": [
            {"title": "Film B", "year": 2002, "id": 6, "audio": "fre", "subs": "none", "original": "English",
             "dub": True, "files": 40 if app == "sonarr" else 1,
             "seasons": [1, 2, 3] if app == "sonarr" else []}]}}})

    def test_hidden_language_row_leaves_the_dubbed_row_counted(self):
        svc = self.svc()
        self.lang_and_dub(svc)
        lr = self.area(svc, "language")[0]
        svc.ignored[lr["id"]] = "forever"
        d = self.area(svc, "dubbed")[0]
        self.assertFalse(d.get("info"))
        self.assertFalse(d.get("also"))
        self.assertEqual(svc.fix_counts().get("dubbed"), 1)

    def test_a_series_in_both_areas_stays_counted_with_a_link(self):
        svc = self.svc()
        self.lang_and_dub(svc, app="sonarr", lib="sonarr")
        d = self.area(svc, "dubbed")[0]
        self.assertFalse(d.get("info"))
        self.assertEqual(svc.fix_counts().get("dubbed"), 1)
        why = " ".join(d["why"])
        self.assertIn("Also under Audio language", why)
        self.assertNotIn("the same file", why)
        self.assertTrue(d["also"].startswith("/fix?area=language&q="), d["also"])
        self.assertIn("&lib=sonarr#", d["also"])
        labels = [a["label"] for a in d["acts"]]
        self.assertEqual(sum(1 for x in labels if x.startswith("Interactive Search")), 3)   # each season's button

    def test_a_movie_in_both_areas_gets_both_buttons_once(self):
        svc = self.svc()
        self.lang_and_dub(svc)
        d = self.area(svc, "dubbed")[0]
        self.assertTrue(d.get("info"))
        self.assertIn("the same movie", " ".join(d["why"]))
        labels = [a["label"] for a in d["acts"]]
        self.assertIn("Search now", labels)
        self.assertEqual(len(labels), len(set(json.dumps(a, sort_keys=True) for a in d["acts"])))

    def test_original_language_behind_says_so(self):
        svc = self.svc()
        wj(svc, "import-check.json", {"at": AT, "instances": {"radarr": {"app": "radarr", "rows": [
            {"title": "Film O", "year": 2003, "item_id": 8, "file_id": 80, "file": "Film.O.mkv",
             "problems": ["first audio track is rus (rus/jpn); players start with it"]}]}}})
        r = self.area(svc, "language")[0]
        self.assertTrue(r["fix"].startswith("Pick the original language in your player's audio menu"),
                        r["fix"])
        self.assertNotIn("isn't needed", r["fix"])

    def test_notes_only_tab_is_in_the_bar_and_notes_never_alert(self):
        svc = self.svc()
        rows = [{"kind": "keep", "instance": "radarr", "id": 10 + i, "title": f"Film {i}", "year": 2000,
                 "plays": 3 + i, "gb": 5} for i in range(3)]
        wj(svc, "watch-audit.json", {"at": AT, "rows": rows, "totals": {}})
        items = svc.fix_items()
        self.assertTrue(all(i.get("info") for i in items if i["area"] == "keep"))
        h = S.render_fix(items, tab="problems")
        bar = h.split("<div class=tabs>")[1].split("</div>")[0]
        self.assertIn("Storage ideas", plain(bar))
        self.assertIn("1 note", plain(bar))
        svc.fix_seen = {"ids": ["something-else"]}
        self.assertEqual([i for i in svc.fix_scan() if i.get("info")], [])


class BigDemo(unittest.TestCase):
    def test_open_on_to_fix_lands_on_the_row_with_another_library_remembered(self):
        import urllib.request
        items = [i for i in DEMO.svc.fix_items() if i["area"] == "loops" and i.get("library") and not i["ignored"]]
        self.assertTrue(items)
        i = items[0]
        other = next(n for n in DEMO.svc.libs() if n != i["library"] and S.FIX_LIB_RX.match(n))
        href = S.fix_row_href(i)
        path, _, anchor = href.partition("#")
        r = urllib.request.Request(f"http://127.0.0.1:{DEMO.port}{path}",
                                   headers={"Accept": "text/html", "Cookie": f"oa_lib_fix={other}"})
        with urllib.request.build_opener(urllib.request.ProxyHandler({})).open(r, timeout=120) as x:
            body = x.read().decode()
        self.assertIn(f"id='{anchor}'", body)

    def test_review_cards_on_the_big_demo(self):
        t = text(get(DEMO.port, "/fix/review?area=loops")[1])
        self.assertNotIn("steps follow", t)
        self.assertIn("See the grabs", t)

    def test_language_rows_split_twelve_and_twelve(self):
        t = text(get(DEMO.port, "/fix?area=language")[1])
        self.assertIn("What to do: Press Let the upgrade search replace…", t)          # no count in the band (R9)
        self.assertIn("English is in the file, just not first", t)
        self.assertIn("Change one player setting", t)              # 1.0.6 V5: each band says which rows
        # 1.0.8 B1: the tip's 3 titles are rows of its group's fold (each with its detail), no longer filed as fine
        self.assertEqual(t.count("the first audio track is"), 12)
        self.assertIn("audio is French, German, Italian, +9 more: no English track", t)
        self.assertNotIn("(spa/eng)", t)

    def test_storage_ideas_fold_keep_and_status_leaves_it_out(self):
        t = text(get(DEMO.port, "/fix?tab=storage")[1])
        self.assertIn("11 ideas", t)
        self.assertNotIn("Often-watched titles to protect", t)         # core-16: on Suggestions now
        t = text(get(DEMO.port, "/fix?tab=suggestions")[1])
        self.assertIn("Often-watched titles to protect 2 notes", t)     # an area of notes is still listed
        h = get(DEMO.port, "/fix?area=keep")[1]
        self.assertEqual(len(re.findall(r"id='r-fix-keep-[a-z-]*-keep-off-", h)), 2)                  # one row per library
        self.assertIn("145 often-watched titles could get Keep", text(h))
        # 1.1.2 (decision 6): Status counts lists; the notes-only list (Keep) is not one of them
        st_ = get(DEMO.port, "/")[1]
        dec = re.search(r"data-count-decide='(\d+)'", st_).group(1)
        self.assertIn(f"data-count-decide='{dec}'><b>{S.decide_words(dec)}</b>", get(DEMO.port, "/fix?tab=storage")[1])
        self.assertIn("2 lists on Storage ideas", get(DEMO.port, "/fix?tab=storage")[1])

    def test_size_rows_and_dubbed_row(self):
        t = text(get(DEMO.port, "/fix?area=size")[1])
        self.assertRegex(t, r"· S02E01 sonarr")
        self.assertIn("Replace file…", t)
        self.assertNotIn("Replace S02E01's file…", t)                  # the row title names the episode (R6)
        t = text(get(DEMO.port, "/fix?area=dubbed")[1])
        self.assertIn("Also under Audio language", t)
        self.assertIn("Interactive Search season 3", t)

    def test_import_kinds_and_requests_fold(self):
        t = text(get(DEMO.port, "/fix?area=import")[1])
        # 1.1.2 (R04-8): the rows to do, as the heading counts them (a resolved one is not a kind to do)
        self.assertIn("3 kinds here, worst first: Unreadable 1 · Low bitrate 49", t)
        t = text(get(DEMO.port, "/fix?area=requests")[1])
        self.assertIn("24 requests aren't released yet", t)
        self.assertNotIn("not a sweep target", t)


if __name__ == "__main__":
    unittest.main()
