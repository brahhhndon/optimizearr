"""1.0.8 package C1: the foundation of the low-score path (Let the upgrade search replace…) and monitoring.

1. The reason registry (REPLABEL_REASON_TABLE): one entry per reason replaces the tuple and the ifs; today's
   legacy-only gate gives the same answers as before (the old function is kept here as the reference).
2. "Left as they are" says why and ONE next step: Monitor this title… / Monitor season N… (the existing monitor
   confirm, act do=monitor; no gate of its own), Apply the plan first (a link), nothing for a remux or a Keep title; a
   read-only or add-on library says why it has no button (N16). The monitor confirm says what monitoring turns on and
   what Leaving Soon makes of it (N14).
3. N1: a file whose episodes are all unmonitored (in a monitored season) is left as it is, with its own reason.
4. Building block 7: sub-audit rows carry per-file entries (file id, stored group, season; capped); a report from
   before 1.0.8 has none (no per-file button until the next check).
5. N15: a LEGACYREPLACE file keeps its name at a rename (the naming format carries {Release Group}, so the label would
   reach the file name); rename-plan lists such files with the reason.
Offline (MemArr and fakes). Made-up titles only."""
import json, os, re, sys, unittest
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.dirname(HERE))
import _testenv  # noqa: E402,F401  each test starts clean (tests/_testenv.py)
import arrtool as T  # noqa: E402
import service as S  # noqa: E402
import test_integration as I  # noqa: E402
import test_side_services as SS  # noqa: E402
import test_ux106_g as G  # noqa: E402

LABEL = "LEGACYREPLACE"


def old_replace_reason_problem(reason, f, item, wanted, default_lang, small):
    """the 1.0.7 function: the registry must answer the same (1.1.3: "your …", what it was measured against)"""
    if reason == "first-track":
        return T.audio_order_problem(f, item, wanted, default_lang)
    if reason == "no-language":
        return T.audio_missing_problem(f, item, wanted, default_lang)
    if reason == "small":
        r = (small or {}).get(f.get("id"))
        if r and (f.get("releaseGroup") or "").strip() in ("LEGACY265",):
            return (f"{r['gbh']} GB/h; your LEGACY265 files at {r['res']}p are usually {r['median']} GB/h "
                    f"({r['n']} files)")
    return None


class Registry(unittest.TestCase):
    def test_the_table_keeps_todays_gate(self):
        self.assertEqual(T.REPLABEL_REASONS, ("first-track", "no-language", "small"))
        self.assertEqual({k: v for k, v in T.REPLABEL_REASON_WORDS.items() if k in T.REPLABEL_REASONS}, {
            "first-track": "a wanted language is in it, but not first",
            "no-language": "no audio track in a wanted language",
            "small": "far smaller than the library's other LEGACY265 files"})
        self.assertEqual(T.REPLABEL_SMALL_FROM, ("LEGACY265",))
        self.assertEqual(T.REPLABEL_FROM, ("LEGACY264", "LEGACY265", "LEGACY264HQ", "LEGACY264LO"))
        # the gate's own pattern is the 1.0.7 one, character for character
        self.assertEqual(T.REPLABEL_FILE_RX.pattern,
                         r"^([A-Za-z0-9_][A-Za-z0-9_.-]{0,100}):([1-9]\d{0,9}):(LEGACY26[45](?:HQ|LO)?):"
                         r"(first-track|no-language|small)\Z")
        for good in ("radarr:11:LEGACY264:first-track", "tv-4k:7:LEGACY265:small", "x:1:LEGACY264LO:no-language"):
            self.assertTrue(T.REPLABEL_FILE_RX.match(good), good)
        for bad in ("radarr:11:FLUX:first-track", "radarr:11:LEGACYREPLACE:small", "radarr:11:LEGACY264:dubbed",
                    "radarr:11:LEGACY264:small\n", "radarr:0:LEGACY264:small"):
            self.assertFalse(T.REPLABEL_FILE_RX.match(bad), bad)

    def test_every_entry_says_everything(self):
        for k, v in T.REPLABEL_REASON_TABLE.items():
            self.assertEqual(set(v), {"words", "lead", "check", "gone", "labels", "keep_fixed", "area", "gate"}, k)
            self.assertIn(v["gate"], (T.REPLABEL_GATE, T.REALLOW_GATE), k)
            if v["gate"] == T.REPLABEL_GATE:
                self.assertTrue(set(v["labels"]) <= set(T.REPLABEL_FROM), k)      # legacy labels only, this gate
                self.assertIn(v["area"], ("language", "size"), k)
            else:                       # 1.0.8 package C2: real release groups, a gate of their own
                self.assertEqual(v["labels"], (), k)
                self.assertIn(v["area"], ("dubbed", "subs", "language"), k)     # language: not-first (1.1.2, 74)
                self.assertFalse(v["keep_fixed"], k)
        # Keep it fixed: no-language alone, by the table
        self.assertEqual(T.REPLABEL_KEEP_FIXED, ("no-language",))
        self.assertEqual([k for k, v in T.REPLABEL_REASON_TABLE.items() if v["keep_fixed"]], ["no-language"])

    def test_a_reason_for_another_gate_never_reaches_this_one(self):
        extra = dict(T.REPLABEL_REASON_TABLE["no-language"], gate="some-later-gate")
        with mock.patch.dict(T.REPLABEL_REASON_TABLE, {"dubbed": extra}):
            reasons = tuple(k for k, v in T.REPLABEL_REASON_TABLE.items() if v["gate"] == T.REPLABEL_GATE)
        self.assertNotIn("dubbed", reasons)
        self.assertNotIn("dubbed", T.REPLABEL_FILE_RX.pattern)

    def test_same_answers_as_before(self):
        def f(i, audio, g="LEGACY264", gb=8):
            return {"id": i, "releaseGroup": g, "size": int(gb * 1e9), "relativePath": f"t{i}.mkv",
                    "quality": {"quality": {"resolution": 1080}},
                    "mediaInfo": {"videoCodec": "x265", "runTime": "2:00:00", "audioLanguages": audio}}
        pairs = [({"id": i, "runtime": 120}, f(i, "eng", "LEGACY265")) for i in range(1, 6)]
        pairs += [({"id": 6, "runtime": 120}, f(6, "eng", "LEGACY265", 1.0)),
                  ({"id": 7, "runtime": 120}, f(7, "eng", "LEGACY264", 1.0))]
        small = T.small_legacy265(pairs)
        files = [f(10, a, g) for a in ("hin/eng", "eng/hin", "hin", "kor", "eng", "rus/kor", "")
                 for g in ("LEGACY264", "LEGACY265", "FLUX", "")] + [p[1] for p in pairs]
        items = [{"originalLanguage": {"name": "English"}}, {"originalLanguage": {"name": "Korean"}}, {}]
        n = 0
        for reason in T.REPLABEL_REASONS + ("other",):
            for fl in files:
                for it in items:
                    for dl in (None, "rus"):
                        for sm in (small, None):
                            self.assertEqual(T.replace_reason_problem(reason, fl, it, ["English"], dl, sm),
                                             old_replace_reason_problem(reason, fl, it, ["English"], dl, sm),
                                             (reason, fl.get("id"), fl["releaseGroup"], it, dl))
                            n += 1
        self.assertGreater(n, 1000)
        self.assertEqual(T.replace_reason_gone("small"),
                         "it is no longer far smaller than the library's other LEGACY265 files")
        self.assertEqual(T.replace_reason_gone("first-track"), "its audio no longer has this problem")

    def test_the_confirm_lead_comes_from_the_table(self):
        p = {"ids": ["size:radarr:3101"], "rows": [{"title": "Made Up Hop (2003)", "name": "x.mkv", "library": "radarr",
                                                    "from": "LEGACY265", "to": LABEL, "problem": "0.4 GB/h",
                                                    "reason": "small"}],
             "refused": [], "left": 0, "more": 0, "needs_plan": [], "format": "f", "label": LABEL, "summary": []}
        h = S.render_replabel_confirm(p)
        self.assertIn("the file is far smaller than your other legacy x265 files", h)
        self.assertIn("href='/fix?area=size'", h)                        # Cancel goes back to the row's area
        self.assertEqual(S.replabel_back(["language:radarr:1", "size:radarr:2"]), "/fix?area=language")
        self.assertEqual(S.replabel_back(["evil:x"]), "/fix?area=language")


class WhyNot(unittest.TestCase):
    """replabel_why_not_code: every reason a file is left as it is, as a code the page maps to a next step"""

    def setUp(self):
        self.model = T.Model(config_path=I.CONFIG)
        self.prof = {"id": 1, "name": "HD", "upgradeAllowed": True}
        self.ps = {9: 100, 5: 5600}
        self.lf = {"LEGACY264": 5}

    def code(self, f, it, app="sonarr", prof="x", ps=None, eps=None):
        return T.replabel_why_not_code(self.model, app, f, it, self.prof if prof == "x" else prof,
                                       self.ps if ps is None else ps, 9, self.lf, eps)

    def test_codes(self):
        f = {"id": 31, "seriesId": 3, "seasonNumber": 1, "releaseGroup": "LEGACY264"}
        it = {"id": 3, "monitored": True, "seasons": [{"seasonNumber": 1, "monitored": True}]}
        self.assertEqual(self.code(f, it), ("", ""))
        self.assertEqual(self.code(dict(f, releaseGroup="FLUX"), it)[0], "not-legacy")
        self.assertEqual(self.code(dict(f, quality={"quality": {"name": "Remux-1080p"}}), it)[0], "remux")
        self.assertEqual(self.code(f, dict(it, monitored=False))[0], "title-unmonitored")
        self.assertEqual(self.code(f, dict(it, seasons=[{"seasonNumber": 1, "monitored": False}]))[0],
                         "season-unmonitored")
        self.assertEqual(self.code(f, it, prof=None)[0], "no-profile")
        self.assertEqual(self.code(f, it, prof=dict(self.prof, upgradeAllowed=False))[0], "keep")
        self.assertEqual(self.code(f, it, ps={9: 6000, 5: 5600})[0], "needs-plan")
        for c in ("not-legacy", "remux", "title-unmonitored", "season-unmonitored", "episode-unmonitored",
                  "no-profile", "keep", "needs-plan"):
            self.assertIn(c, T.REPLABEL_LEFT_CODES)
        # the words-only function answers as before
        self.assertEqual(T.replabel_why_not(self.model, "sonarr", f, dict(it, monitored=False), self.prof, self.ps, 9,
                                            self.lf),
                         "the title isn't monitored, so the upgrade search never looks for it")

    def test_n1_an_unmonitored_episode_in_a_monitored_season(self):
        f = {"id": 31, "seriesId": 3, "seasonNumber": 1, "releaseGroup": "LEGACY264"}
        it = {"id": 3, "monitored": True, "seasons": [{"seasonNumber": 1, "monitored": True}]}
        off = [{"id": 301, "episodeFileId": 31, "monitored": False}, {"id": 302, "episodeFileId": 32,
                                                                      "monitored": True}]
        code, why = self.code(f, it, eps=off)
        self.assertEqual(code, "episode-unmonitored")
        self.assertIn("its episode isn't monitored (its season is)", why)
        # a file of two episodes, one monitored: the upgrade search finds it through that one
        two = off + [{"id": 303, "episodeFileId": 31, "monitored": True}]
        self.assertEqual(self.code(f, it, eps=two), ("", ""))
        both_off = [{"id": 301, "episodeFileId": 31, "monitored": False},
                    {"id": 303, "episodeFileId": 31, "monitored": False}]
        self.assertIn("none of its episodes is monitored", self.code(f, it, eps=both_off)[1])
        # no episode list (not read, or Radarr): nothing to go on, as before
        self.assertEqual(self.code(f, it, eps=[]), ("", ""))
        self.assertEqual(self.code({"id": 31, "movieId": 3, "releaseGroup": "LEGACY264"}, {"monitored": True},
                                   app="radarr", eps=off), ("", ""))

    def test_episode_reads_are_one_per_series_and_fail_quiet(self):
        calls = []

        class Cli:
            def get(self, path):
                calls.append(path)
                if "seriesId=4" in path:
                    raise RuntimeError("HTTP 500")
                return [{"id": 1, "episodeFileId": 31, "monitored": False}, "junk"]
        cache = {}
        self.assertEqual(len(T._replabel_eps(Cli(), "sonarr", {"seriesId": 3}, cache)), 1)
        T._replabel_eps(Cli(), "sonarr", {"seriesId": 3}, cache)
        self.assertEqual(T._replabel_eps(Cli(), "sonarr", {"seriesId": 4}, cache), [])
        self.assertEqual(T._replabel_eps(Cli(), "radarr", {"movieId": 3}, cache), [])
        self.assertEqual(T._replabel_eps(Cli(), "sonarr", {"seriesId": True}, cache), [])
        self.assertEqual(calls, ["/episode?seriesId=3", "/episode?seriesId=4"])


def only_own_tests(cls):
    """a test class that borrows a parent's fixture runs only its own tests (the parent's run in their own file)"""
    own = set(vars(cls))
    for name in dir(cls):
        if name.startswith("test") and name not in own:
            setattr(cls, name, None)
    return cls


@only_own_tests
class Command(G.Command):
    """the command itself, on a Sonarr library: the episode check, and the codes and seasons the page needs"""

    def setUp(self):
        super().setUp()
        silo = next(s for s in self.sonarr.items if s["id"] == 3)
        silo["originalLanguage"] = {"name": "English"}
        self.sonarr.files.append({"id": 31, "seriesId": 3, "seasonNumber": 1, "size": 2e9, "releaseGroup": "LEGACY264",
                                  "relativePath": "Season 1/Made Up - S01E01.mkv",
                                  "mediaInfo": {"videoCodec": "x264", "audioLanguages": "hin/eng",
                                                "runTime": "0:50:00"}})
        self.sonarr.episodes = [{"id": 301, "seriesId": 3, "seasonNumber": 1, "episodeFileId": 31,
                                 "monitored": True}]

    def run_sonarr(self, **kw):
        kw.setdefault("file", ["sonarr:31:LEGACY264:first-track"])
        rc, out = self.run_cmd(T.cmd_relabel_replace, **self.args(**kw))
        return self.last(out)

    def test_episode_check_and_codes(self):
        self.plan_apply()
        res = self.run_sonarr()
        self.assertEqual([(r["file"], r["reason"]) for r in res["rows"]], [(31, "first-track")], res)
        self.assertEqual(res["rows"][0]["season"], 1)
        self.sonarr.episodes[0]["monitored"] = False
        res = self.run_sonarr()
        self.assertEqual(res["rows"], [])
        x = res["refused"][0]
        self.assertEqual((x["code"], x["season"], x["item"], x["library"]), ("episode-unmonitored", 1, 3, "sonarr"))
        self.assertIn("its episode isn't monitored", x["why"])
        # never written, even with the tick box
        res = self.run_sonarr(apply=True, understood=True)
        self.assertEqual(res["rows"], [])
        self.assertEqual(self.writes(), [])
        self.sonarr.episodes[0]["monitored"] = True
        silo = next(s for s in self.sonarr.items if s["id"] == 3)
        silo["seasons"][0]["monitored"] = False
        self.assertEqual(self.run_sonarr()["refused"][0]["code"], "season-unmonitored")
        silo["monitored"] = False
        self.assertEqual(self.run_sonarr()["refused"][0]["code"], "title-unmonitored")

    def test_the_command_adds_its_own_codes(self):
        self.plan_apply()
        res = self.run_sonarr(file=["sonarr:31:LEGACY265:first-track"])
        self.assertEqual(res["refused"][0]["code"], "changed")
        hin = self.sonarr.files[-1]
        hin["mediaInfo"]["audioLanguages"] = "eng"
        self.assertEqual(self.run_sonarr()["refused"][0]["code"], "problem-gone")

    def test_needs_plan_code(self):
        # the profile scores the new label no lower than the old one yet (the plan not applied)
        fmt = next(c["id"] for c in self.sonarr.cfs if c["name"] == G.FMT)
        for p in self.sonarr.profiles:
            for fi in p.get("formatItems") or []:
                if fi.get("format") == fmt:
                    fi["score"] = 99999
        res = self.run_sonarr()
        self.assertEqual(res["refused"][0]["code"], "needs-plan")

    def test_keep_fixed_never_takes_another_reason(self):
        import inspect
        src = inspect.getsource(T.kf_files)
        self.assertIn("REPLABEL_KEEP_FIXED", src)
        self.assertNotIn('reason=["no-language"]', src)


def refused(code, **kw):
    return dict({"library": "sonarr", "file": 31, "item": 3, "title": "Made Up (2020) S01", "why": "w", "code": code,
                 "season": 1}, **kw)


class ConfirmNextStep(unittest.TestCase):
    def setUp(self):
        self.addCleanup(setattr, S, "PAGE_AUTH_FN", S.PAGE_AUTH_FN)
        S.PAGE_AUTH_FN = lambda: True

    def page(self, rows, **kw):
        return S.render_replabel_confirm(dict({"ids": ["language:sonarr:x"], "rows": [], "refused": rows, "left": 0,
                                               "more": 0, "needs_plan": [], "format": "f", "label": LABEL,
                                               "summary": []}, **kw))

    def test_monitor_this_title_opens_the_existing_monitor_confirm(self):
        h = S.replabel_next_step(refused("title-unmonitored", season=None), "/fix?area=language")
        self.assertIn(f"action='{S.ACT_POST}'", h)
        for k, v in (("do", "monitor"), ("instance", "sonarr"), ("item", "3"), ("title", "Made Up (2020)")):
            self.assertIn(f"name='{k}' value='{v}'", h)
        self.assertIn("name=back value='/fix?area=language'", h)
        self.assertNotIn("name='season'", h)
        self.assertIn("Monitor this title…", h)
        self.assertIn("press Let the upgrade search replace… again", h)
        self.assertIn("monitor", S.CONFIRM_ACTS)                      # the button asks first, on its own page
        # a season
        h = S.replabel_next_step(refused("season-unmonitored"), "/fix?area=language")
        self.assertIn("name='season' value='1'", h)
        self.assertIn("Monitor season 1…", h)
        # without a page password: the button is off, as every act button
        S.PAGE_AUTH_FN = lambda: None
        self.assertIn("disabled", S.replabel_next_step(refused("title-unmonitored"), "/fix?area=language"))

    def test_one_step_per_reason(self):
        back = "/fix?area=language"
        ep = S.replabel_next_step(refused("episode-unmonitored"), back)
        self.assertIn("Monitor the episode in Sonarr", ep)
        self.assertIn("not one episode", ep)                           # why there is no button
        self.assertIn(S._e(S.title_href("sonarr", 3)), ep)
        self.assertNotIn("<form", ep)
        plan = S.replabel_next_step(refused("needs-plan"), back)
        self.assertIn("href='/changes#plan'>Apply the plan first</a>", plan)
        for c in ("remux", "keep"):
            h = S.replabel_next_step(refused(c), back)
            self.assertIn("Nothing to do", h)
            self.assertNotIn("<form", h)
        for c in ("not-legacy", "no-profile", "changed", "problem-gone", "", None, "<x>"):
            self.assertEqual(S.replabel_next_step(refused(c), back), "")
        # a monitor code without an item or a season: no button rather than a wrong one
        self.assertEqual(S.replabel_next_step(refused("title-unmonitored", item=None), back), "")
        self.assertEqual(S.replabel_next_step(refused("season-unmonitored", season=None), back), "")

    def test_on_the_page_escaped(self):
        h = self.page([refused("title-unmonitored", title="<b>x</b> S01"), refused("remux", title="R")])
        self.assertIn("Left as they are:", h)
        self.assertIn("&lt;b&gt;x&lt;/b&gt;", h)
        self.assertNotIn("<b>x</b>", h)
        self.assertIn("Monitor this title…", h)
        self.assertIn("Nothing to do", h)

    def test_n16_rows_left_out_say_why(self):
        h = self.page([], left=2, left_why=[["radarr-archive", "this library is Read only, so this page doesn't "
                                                                "change its files"], ["tv", "<an add-on>"]])
        self.assertIn("2 ticked rows can't be given the low score here:", h)
        self.assertIn("radarr-archive", h)
        self.assertIn("Read only", h)
        self.assertIn("&lt;an add-on&gt;", h)
        h = self.page([], left=1)                                        # an older caller: the general sentence
        self.assertIn("a library this page doesn't change", h)

    def test_n14_the_monitor_confirm_says_what_monitoring_turns_on(self):
        for f in ({"do": "monitor", "instance": "sonarr", "item": "3", "title": "Made Up"},
                  {"do": "monitor", "instance": "sonarr", "item": "3", "title": "Made Up", "season": "1"}):
            t = S.act_confirm_text(f)
            body = str(t) + json.dumps(getattr(t, "slots", {}))
            self.assertIn("missing episodes (or a missing film)", body)
            self.assertIn("RSS", body)
            # 1.2.7 (H4-2): it said "Leaving Soon never deletes it after that", and after a sync it can be offered again
            self.assertNotIn("never deletes", body)
            self.assertIn("offer it again later", body)
            self.assertIn("press Stage: Keep this copy on its row once the Leaving Soon page lists it again", body)
        t = S.act_confirm_text({"do": "unmonitor", "instance": "sonarr", "item": "3", "title": "Made Up"})
        self.assertNotIn("Leaving Soon", str(t) + json.dumps(getattr(t, "slots", {})))


@only_own_tests
class PageRows(G.Page):
    """To fix: a legacy row of a read-only library says why it has no button (N16); the press says why it left a
    ticked row out"""

    def test_n16_on_the_row(self):
        it = self.lang_items()
        self.assertNotIn("gate", it["language:radarr-archive:t:21:first"])
        self.assertIn("No Let the upgrade search replace… button here: this library is Read only",
                      it["language:radarr-archive:t:21:first"]["fix"])
        self.assertNotIn("No Let the upgrade search replace", it["language:radarr:t:11:first"]["fix"])
        self.assertNotIn("No Let the upgrade search replace", it["language:radarr:t:12:first"]["fix"])   # FLUX: not legacy

    def test_left_why(self):
        self.assertEqual(self.svc.replabel_left_why(["language:radarr:t:11:first", "language:radarr-archive:t:21:first",
                                                     "language:radarr:t:12:first"]),
                         [("radarr-archive", "this library is Read only, so this page doesn't change its files"),
                          # FLUX in a Managed library: its own button since 1.1.2 (74, relabel-real's not-first)
                          ("radarr", S.FIRST_TIP_OWN_BUTTON)])
        self.login()
        p = self.svc.replabel_preview(["language:radarr:t:11:first", "language:radarr-archive:t:21:first"])
        self.assertEqual(p["left"], 1)
        self.assertEqual(p["left_why"][0][0], "radarr-archive")


@only_own_tests
class SubFiles(SS.SubAudit):

    def test_rows_carry_their_files(self):
        r = self.audit()["instances"]["radarr"]
        parasite = next(x for x in r["missing"] if x["title"] == "Parasite")
        self.assertEqual(parasite["file_rows"], [{"file_id": 121, "group": "", "season": None}])
        self.assertEqual(parasite["files_more"], 0)
        # the other keys every consumer reads are unchanged
        for k in ("title", "year", "id", "audio", "files", "seasons", "subs", "original", "dub", "slug"):
            self.assertIn(k, parasite)

    def test_series_rows_list_each_file_capped(self):
        show = next(s for s in self.sonarr.items if s["title"] == "Silo")
        show["originalLanguage"] = {"name": "Korean"}
        self.sonarr.files += [{"id": 600 + i, "seriesId": 3, "seasonNumber": 1 + i % 2, "size": 1e9,
                               "releaseGroup": "MadeUpGrp", "mediaInfo": SS.mi("kor")} for i in range(5)]
        r = self.audit()["instances"]["sonarr"]
        silo = next(x for x in r["missing"] if x["title"] == "Silo")
        self.assertEqual(silo["files"], 5)
        self.assertEqual([(e["file_id"], e["season"]) for e in silo["file_rows"]],
                         [(600, 1), (602, 1), (604, 1), (601, 2), (603, 2)])
        self.assertEqual({e["group"] for e in silo["file_rows"]}, {"MadeUpGrp"})
        with mock.patch.object(T, "SUB_FILES_MAX", 2):
            silo = next(x for x in self.audit()["instances"]["sonarr"]["missing"] if x["title"] == "Silo")
        self.assertEqual((len(silo["file_rows"]), silo["files_more"], silo["files"]), (2, 3, 5))

    def test_entries_are_checked(self):
        ents, more = T.sub_file_entries([{"id": 0}, {"id": True}, {"id": "7"}, {"id": 8, "seasonNumber": True,
                                                                                "releaseGroup": " G "}])
        self.assertEqual((ents, more), ([{"file_id": 8, "group": "G", "season": None}], 0))


class SubFilesService(unittest.TestCase):
    def test_old_and_new_rows(self):
        self.assertIsNone(S.sub_row_files({"title": "x", "files": 2}))        # before 1.0.8: no per-file button
        self.assertIn("before 1.0.8", S.SUB_FILES_OLD)
        self.assertEqual(S.sub_row_files({"file_rows": [{"file_id": 5, "group": "LEGACY265", "season": 2},
                                                        {"file_id": -1}, "x", {"file_id": 6, "season": "1"}]}),
                         [(5, "LEGACY265", 2), (6, "", None)])
        self.assertEqual(S.sub_row_files({"file_rows": "nope"}), None)

    def test_to_fix_rows_keep_them(self):
        svc = S.Service.__new__(S.Service)
        rep = {"instances": {"radarr": {"app": "radarr", "bazarr": None, "missing": [
            {"title": "Made Up Dub", "year": 2001, "id": 5, "audio": "fre", "files": 1, "seasons": [], "subs": "none",
             "original": "English", "dub": True, "file_rows": [{"file_id": 51, "group": "LEGACY264", "season": None}]},
            {"title": "Made Up Old", "year": 2002, "id": 6, "audio": "kor", "files": 1, "seasons": [], "subs": "none",
             "original": "Korean", "dub": False}]}}}
        items = []

        def add(area, lib, ident, what, *a, **kw):
            items.append({"id": f"{area}:{lib}:{ident}", "area": area})
            return items[-1]
        with mock.patch.object(S.Service, "report", lambda self, k: rep if k == "subs" else {}), \
                mock.patch.object(S.Service, "_interactive", lambda self, *a: []), \
                mock.patch.object(S.Service, "_act_ok", lambda self, n: False), \
                mock.patch.object(S.Service, "_subscore_fix_items", lambda self, *a: None), \
                mock.patch.object(S.Service, "_hygiene_fix_items", lambda self, *a: None), \
                mock.patch.object(S.Service, "_settings_fix_items", lambda self, *a: None):
            svc.cfg = {}
            svc._side_fix_items(add)
        by = {i["id"]: i for i in items}
        self.assertEqual(by["dubbed:radarr:5"]["sub_files"], [(51, "LEGACY264", None)])
        self.assertNotIn("sub_files", by["subs:radarr:6"])               # an older report: nothing to act on yet


class RenameHeld(I.Integration):
    """N15: what the rename does with a LEGACYREPLACE file. The naming format must carry {Release Group} (rename-plan
    refuses one without), and the arr writes the stored group there, so a rename would put the label in the file
    name: rename-apply keeps such a file's name, and rename-plan lists it with the reason"""

    def rename(self, **kw):
        args = dict(set_format=False, pilot=None, affected=False, every_title=False, limit=0, pause=0, apply=False,
                    all_instances=False)
        args.update(kw)
        return self.run_cmd(T.cmd_rename_apply, **args)

    def setUp(self):
        super().setUp()
        os.makedirs(self.model.state_dir, exist_ok=True)
        with open(T.state_path(self.model, "rename-plan.json"), "w") as fh:
            json.dump({"order": []}, fh)

    def preview(self, mem, key, rows):
        real = mem.get

        def get(path):
            if path.startswith("/rename?") and key in path:
                return [dict(r) for r in rows]
            return real(path)
        mem.get = get

    def test_the_naming_format_always_carries_the_group(self):
        nm = dict(self.model.dec.get("naming") or {})
        self.assertIn("Release Group}", nm["radarr_movie"])
        bad = dict(nm, radarr_movie=re.sub(r"\{-?Release Group\}", "", nm["radarr_movie"]))
        with mock.patch.dict(self.model.dec, {"naming": bad}), self.assertRaises(T.Abort):
            T.naming_target(self.model, "radarr", {})

    def test_rename_apply_keeps_the_name_of_a_low_scored_file(self):
        self.sonarr.naming = dict({"id": 1}, **T.naming_target(self.model, "sonarr", {}, "sonarr"))
        next(f for f in self.sonarr.files if f["id"] == 22)["releaseGroup"] = LABEL
        self.preview(self.sonarr, "seriesId=1", [
            {"episodeFileId": 21, "existingPath": "a.mkv", "newPath": "Example Keep Show - S01E01 [x264]-LEGACY264.mkv"},
            {"episodeFileId": 22, "existingPath": "b.mkv", "newPath": f"Example Keep Show - S01E02 [x264]-{LABEL}.mkv"}])
        rc, out = self.rename(pilot="Example Keep Show", only=["sonarr"])
        self.assertIn("1 file(s) to rename; 1 keep their names", out)
        self.assertIn("given the low score on purpose", out)
        rc, out = self.rename(pilot="Example Keep Show", only=["sonarr"], apply=True)
        self.assertEqual(rc, 0, out)
        ren = [c for c in self.sonarr.commands if c.get("name") == "RenameFiles"]
        self.assertEqual([c["files"] for c in ren], [[21]])               # never 22
        self.assertNotIn(LABEL, json.dumps([c for c in self.sonarr.commands]))

    def test_a_title_with_only_held_files_renames_nothing(self):
        self.radarr.naming = dict({"id": 1}, **T.naming_target(self.model, "radarr", {}, "radarr"))
        next(f for f in self.radarr.files if f["id"] == 11)["releaseGroup"] = LABEL
        self.preview(self.radarr, "movieId=1", [{"movieFileId": 11, "existingPath": "a.mkv",
                                                 "newPath": f"Fast Five (2011) [x264]-{LABEL}.mkv"}])
        rc, out = self.rename(pilot="Fast Five", only=["radarr"], apply=True)
        self.assertEqual(rc, 0, out)
        self.assertFalse([c for c in self.radarr.commands if c.get("name") == "RenameFiles"])

    def test_rename_plan_lists_them_and_never_as_affected(self):
        for f in self.radarr.files:
            if f["id"] == 13:
                f["releaseGroup"] = LABEL
        rc, out = self.run_cmd(T.cmd_rename_plan, all_instances=True)
        self.assertEqual(rc, 0, out)
        with open(T.state_path(self.model, "rename-plan.json")) as fh:
            rp = json.load(fh)
        held = rp["tool_labels"].get("radarr") or []
        self.assertEqual([(r["item"], r["group"]) for r in held], [(3, LABEL)])
        self.assertIn("a rename would write that label into the file name", held[0]["why"])
        self.assertNotIn(13, [m["file_id"] for m in rp["affected"]])
        self.assertIn(f"labeled {LABEL} keep their names", out)


if __name__ == "__main__":
    unittest.main()
