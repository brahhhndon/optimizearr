"""1.1.3, the second live review's To fix findings (FIX-1 to FIX-9): a phone's bar shows its Keep the first N ticked,
the torrent tags' advice names what is off, no "tick one there" where there is no switch, a season's row says where
Replace file… is, a row whose files are all marked waits under every section and isn't counted, config findings that
can be done where the page sends you, one Plex scan a library and a page as long as a press, a refusal that names the
row's own button, and advice that starts with what to do. Offline, made-up titles and libraries.
Run: PYTHONPATH=tests python3 -m unittest test_fix113b_fix"""
import json
import os
import re
import sys
import unittest
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.dirname(HERE))
import _testenv  # noqa: E402,F401  each test starts clean (tests/_testenv.py)
import arrtool as T  # noqa: E402
import service as S  # noqa: E402
import test_b1_fix_rows as B1  # noqa: E402
from _bigdemo import big_demo, text  # noqa: E402
from test_fixhub import wj  # noqa: E402

ROOT = os.path.dirname(HERE)
sys.path.insert(0, os.path.join(ROOT, "tools"))
import layout_check as L  # noqa: E402

GONE = "audio is hin; wanted English"


def read(*p):
    with open(os.path.join(ROOT, *p), encoding="utf-8") as fh:
        return fh.read()


class PhoneBar(unittest.TestCase):
    """FIX-1"""

    def test_the_closed_bar_grows_while_it_says_it_is_over(self):
        css = re.sub(r"\s+", "", read("ui", "css", "87-fix113b-fix.css"))
        self.assertIn(":has(>span.qk-over:not(:empty)){max-height:none}", css)
        self.assertIn("qk-over", read("ui", "js", "lib", "quick-bulk.mjs"))

    def test_the_layout_check_looks_at_it(self):
        out = L.rule_bar({"bars": [{"sel": "form#bh-plex", "pos": "sticky", "holder": None, "past": 28,
                                    "text": "Keep the first 20 ticked"}]})
        self.assertEqual([f["rule"] for f in out], ["bar"])
        self.assertIn("Keep the first 20 ticked", out[0]["detail"])
        self.assertIn("28 px past", out[0]["detail"])
        self.assertIn("new Event('oa-ticks')", L.MEASURE_JS_SRC)


class Signals(B1.Base):
    """FIX-2"""

    def row(self, on=False, tick=False, buttons=False, held=()):
        svc = self.service(jobs={"qbit-signals": {"enabled": on, "apply": tick}})
        svc.cfg = dict(svc.cfg, qbit={"url": "http://q:8080"}, qbit_writes={"enabled": buttons})
        wj(self.state, T.SIGNALS_STATE, {"last": {"at": "2026-12-12T08:00:00", "rows": [
            {"hash": c * 40, "name": "Made Up", "signal": "dead", "tag": "dead", "ready": c == "a", "has": False,
             **({"held": T.SIGNAL_NAMED_HOLD} if c in held else {})} for c in "ab"]}})
        return next(i for i in svc.fix_items() if i["id"].endswith("signal:dead"))

    def test_one_only_listed_is_not_promised_a_tag(self):
        d = self.row(on=True, tick=True, buttons=True, held="b")["detail"]
        self.assertIn("1 only listed, never tagged by the job", d)
        self.assertNotIn("still being counted", d)

    def test_only_the_tick_is_off(self):
        r = self.row(on=True, tick=False, buttons=True)
        self.assertTrue(r["fix"].startswith("Tick “add the tags” on the \"Tag dead and unlinked torrents\" job"), r["fix"])
        self.assertIn("Settings → Schedule", r["fix"])
        self.assertNotIn("Integrations", r["fix"])
        self.assertIn("1 would get the tag “dead”", r["detail"])
        self.assertIn("would be tagged once seen", r["detail"])
        self.assertNotIn("next run", r["detail"])

    def test_everything_off_names_each(self):
        r = self.row()
        for w in ("Turn on \"Tag dead", "tick “add the tags” on it", "buttons are off: turn them on at"):
            self.assertIn(w, r["fix"])

    def test_everything_on_promises_the_tag(self):
        r = self.row(True, True, True)
        self.assertTrue(r["fix"].startswith("Filter by the tag in the torrent client"), r["fix"])
        self.assertIn("1 get the tag “dead” on the job's next run", r["detail"])
        self.assertIn("it is tagged once seen", r["detail"])


class KeepOff(unittest.TestCase):
    """FIX-3"""

    def test_the_link_is_only_where_there_is_a_switch(self):
        cases = {"moviesro": ({"app": "radarr", "mode": "protect"}, "Read only library"),
                 "movies4k": ({"app": "radarr", "mode": "tiered", "uhd": True}, "4K library"),
                 "moviesguard": ({"app": "radarr", "mode": "addon"}, S.MODE_WORDS["addon"])}
        for n, (inst, kind) in cases.items():
            h = S.keep_off_html(n, "Made Up", S.keep_off_words(n, inst))
            self.assertNotIn("href", h)
            self.assertNotIn("Tick one", h)
            self.assertIn(kind, h)
            self.assertIn("pick a profile with upgrades off in Radarr", h)
        ok = S.keep_off_html("movies", "Made Up", S.keep_off_words("movies", {"app": "radarr", "mode": "tiered"}))
        self.assertIn("/settings?tab=libraries#lib-movies", ok)
        self.assertIn("Tick one", ok)

    def test_every_unavailable_reason_with_a_settings_link_has_the_switch(self):
        for inst in ({"mode": "protect"}, {"mode": "addon"}, {"mode": "addon", "pack": "anime"}, {"mode": "tiered"},
                     {"mode": "tiered", "uhd": True}, {"mode": "tiered", "features": []}):
            inst = dict(inst, app="radarr")
            adv = S.variant_unavailable("lib", "Keep", {"lib": inst}, {})
            if str(adv[1]).startswith("/settings"):
                self.assertEqual(S.variants_settable("lib", inst), "", inst)

    def test_steps_of_a_library_with_no_keep_copy(self):
        rows = [{"library": n, "steps": [(S.LOOP_NO_KEEP_STEP, None, f": {n} has no Keep copy.")]} for n in ("a", "b")]
        self.assertIn("a, b have none", str(S.loop_steps_once(rows)))


class SeasonRow(B1.Base):
    """FIX-4"""

    def test_a_season_says_where_replace_file_is(self):
        svc = self.service(jobs={})
        wj(self.state, "group-audit.json", {"instances": {"sonarr": {"rows": [], "size_outliers": [
            {"title": "Made Up Toon", "year": 2002, "season": 2, "item_id": 5, "file_id": 50 + k, "group": "Sev",
             "group_name": "Sev", "file": f"Made Up Toon - S02E0{k}.mkv", "gbh": 0.3, "median": 1.4, "n": 9,
             "res": 1080, "codec": "x265"} for k in (1, 2)] + [
            {"title": "Made Up Film", "year": 2002, "file": "Made Up Film.mkv", "group": "Sev", "gbh": 0.3,
             "median": 1.4, "n": 9, "res": 1080, "codec": "x265"}]}}})
        size = self.items(svc, "size")
        g = next(i for i in size if i.get("members"))
        self.assertIn("Replace file… is on each episode", g["fix"])
        h = text(S.render_fix(svc.fix_items(), area="size"))
        self.assertEqual(h.count("If it looks bad, Replace file…"), 1, h)            # not again under each episode
        film = next(i for i in size if i["what"].startswith("Made Up Film"))
        self.assertFalse(film.get("acts"))
        self.assertIn("No Replace file… here: the audit", film["fix"])


class Waiting(B1.Base):
    """FIX-5"""

    def rows(self, on):
        wj(self.state, "import-check.json", {"at": "2026-12-20T10:00:00", "instances": {
            "sonarr": {"app": "sonarr", "rows": [B1.lrow(601, 60, "Made Up Show", GONE, "LEGACYREPLACE", season=1)]},
            "radarr": {"app": "radarr", "rows": [B1.lrow(501, 50, "Made Up Film", GONE, "LEGACYREPLACE")]}}})

        def miss(i, title, fid, group, **kw):
            return dict({"id": i, "title": title, "year": 2011, "audio": "hin", "original": "English", "dub": True,
                         "files": 1, "file_rows": [{"file_id": fid, "group": group}]}, **kw)
        # the subtitle check ran before the press: it still has the old group
        wj(self.state, S.REPORTS["subs"], {"at": "2026-12-19T10:00:00", "instances": {
            "sonarr": {"app": "sonarr", "missing": [miss(60, "Made Up Show", 601, "FLUX", seasons=[1]),
                                                    miss(61, "Made Up Other", 611, "FLUX", seasons=[1])]},
            "radarr": {"app": "radarr", "missing": [miss(50, "Made Up Film", 501, "LEGACYREPLACE")]}}})
        svc = self.service(jobs={})
        with mock.patch.object(type(svc), "sweep_job_on", lambda self: on):
            its = svc._fix_items_build()
        return svc, {i["id"]: i for i in its}

    def test_the_same_season_says_the_same_and_isnt_counted(self):
        _svc, by = self.rows(True)
        for k in ("language:sonarr:t:60:audio", "dubbed:sonarr:60", "dubbed:radarr:50", "language:radarr:t:50:audio"):
            self.assertTrue(by[k]["fix"].startswith("Nothing to do here"), (k, by[k]["fix"]))
            self.assertIs(by[k].get("info"), True, k)
            self.assertNotIn("counted once, there", str(by[k].get("why")))
            self.assertTrue(by[k].get("link_first"), k)
            self.assertFalse(by[k].get("gate"), k)
        self.assertFalse(by["dubbed:sonarr:61"].get("info"))              # not marked: still to do
        self.assertTrue(by["dubbed:sonarr:61"]["fix"].startswith("Press Interactive Search"))

    def test_with_the_search_off_it_still_counts(self):
        _svc, by = self.rows(False)
        r = by["language:sonarr:t:60:audio"]
        self.assertFalse(r.get("info"))
        self.assertTrue(r["fix"].startswith("Turn the upgrade search on"))
        self.assertTrue(by["dubbed:sonarr:60"]["fix"].startswith("Turn the upgrade search on"))

    def test_the_review_cards_search_is_not_the_green_button(self):
        svc, by = self.rows(False)
        with mock.patch.object(S, "PAGE_AUTH_FN", lambda: True):
            h = S.fix_actions(by["language:sonarr:t:60:audio"], "/fix?area=language", flat=True) \
                if "flat" in S.fix_actions.__code__.co_varnames else ""
        self.assertTrue(h)
        self.assertNotRegex(h.split("Search season 1")[0], r"class='[^']*\bpri\b")


class Config(unittest.TestCase):
    """FIX-6"""

    def found(self, **insts):
        c = {"schema": 1, "notify": {"targets": [{"type": "ntfy"}]}, "sweep": {"max_searches_per_day": 9},
             "decisions": {"require_x264_text": {}}, "instances": insts}
        return {f["id"]: f for f in T.config_review(c)}

    TIER = {"app": "radarr", "mode": "tiered", "score_profiles": ["1080p"],
            "features": {"variants": ["Keep", "Efficient"]}}

    def test_no_hdr_lane_without_a_managed_4k_library(self):
        f = self.found(movies=self.TIER, movies4k={"app": "radarr", "mode": "protect", "uhd": True})["new:sweep.lanes.fix"]
        self.assertNotIn("hdr", f["what"] + f["why"])
        self.assertIn("language and badfile", f["what"])
        f = self.found(movies=self.TIER, movies4k={"app": "radarr", "mode": "addon", "pack": "uhd"})["new:sweep.lanes.fix"]
        self.assertIn("hdr", f["what"])

    def test_file_only_changes_have_no_settings_link(self):
        got = self.found(movies=dict(self.TIER, score_profiles=["1080p", "1080p" + T.SEP + "Lossless"]),
                         cartoons={"app": "sonarr", "mode": "protect", "features": {"variants": ["Keep"]}})
        for k in ("protect-variants:cartoons", "variant-unlisted:movies:Lossless", "new:sweep.repair_quality"):
            self.assertIsNone(got[k]["link"], k)
            self.assertIn("config/instances.json", got[k]["where"])
        self.assertTrue(got["protect-variants:cartoons"]["harmless"])
        self.assertNotIn("harmless", got["variant-unlisted:movies:Lossless"])

    def test_a_4k_library_is_never_offered_copies(self):
        self.assertNotIn("new:variants", self.found(movies4k={"app": "radarr", "mode": "tiered", "uhd": True}))

    def test_the_page_says_file_only_and_leaves_harmless_ones_uncounted(self):
        import test_config_review as CR
        page = CR.Page()
        page.setUp()
        self.addCleanup(page.doCleanups)
        c = CR.base_cfg()
        c["instances"]["cartoons"] = {"app": "sonarr", "mode": "protect", "features": {"variants": ["Keep"]}}
        c["sweep"]["health_guard"] = False
        by = {r["id"]: r for r in page.rows(c)}
        r = by["config:cartoons:protect-variants:cartoons"]
        self.assertTrue(r["info"])
        self.assertTrue(r["fix"].startswith("Nothing to do unless"))
        self.assertIn("in the config file only", r["fix"])
        self.assertIsNone(r["link"])
        g = by["config:-:guard-off:health_guard"]
        self.assertFalse(g.get("info"))
        self.assertTrue(g["fix"].startswith("Change it in the config file only"))


class Plex(B1.Base):
    """FIX-7"""

    def rows(self, n=3):
        svc = self.service(jobs={})
        svc.cfg = dict(svc.cfg, plex={"url": "http://p:32400"})
        stale = [{"section": sec, "section_key": k, "title": f"Made Up {j}", "episode": f"S01E{j:02d}", "year": 2001,
                  "rk": str(100 + j), "path": f"/data/{sec}/{j}.mkv", "on_disk": False}
                 for sec, k in (("TV", "2"), ("Cartoons", "3")) for j in range(1, n + 1)]
        wj(self.state, "plex-check.json", {"at": "x", "counts": {}, "sections": [], "stale": stale})
        return [i for i in svc.fix_items() if i["area"] == "plex"]

    def test_one_instruction_a_library_and_what_the_button_does(self):
        its = self.rows()
        fixes = {i["fix"] for i in its}
        self.assertEqual(len(fixes), 2)
        for lib in ("TV", "Cartoons"):
            f = next(x for x in fixes if f"the {lib} library" in x)
            self.assertTrue(f.startswith("In Plex, scan"), f)
            self.assertIn("Scan Library Files", f)
            self.assertIn("One scan covers every row", f)
            self.assertIn("Refresh in Plex on a row reads that one item again", f)

    def test_a_page_holds_what_one_press_takes(self):
        self.assertEqual(S.fix_page_size("plex"), S.FIX_BULK_ACTS["plex-refresh"]["max"])
        self.assertEqual(S.fix_page_size("language"), S.FIX_PAGE)
        with mock.patch.object(S, "PAGE_AUTH_FN", lambda: True):
            h = S.render_fix(self.rows(20), area="plex")
        self.assertEqual(len(re.findall(r"<input type=checkbox form=bh-plex name=id ", h)), 20)


class Refusals(unittest.TestCase):
    """FIX-8"""

    def test_every_button_is_named_as_its_row_has_it(self):
        for k in S.FIX_BULK_ACTS:
            w = S.fix_row_refuses({"id": "x:y:1", "area": "storage", "library": "y"}, k)
            self.assertNotIn("Let the upgrade search", w)
        self.assertIn("Allow an upgrade… button", S.fix_row_refuses({"id": "x:y:1", "area": "loops"}, "sweep-allow"))

    def test_a_blocked_file_says_why(self):
        r = S.held_fix_row("movies", {"movies": {"app": "radarr", "mode": "tiered"}},
                           {"id": 3, "title": "Made Up", "year": 2001, "guard": "blocked", "why": "x",
                            "holds": [["blocked", "scores -10000"]]})
        self.assertIn("scored as blocked", S.fix_row_refuses(dict(r, area="held", id="held:movies:3:"), "sweep-allow"))


# how a line that says what to do may start (FIX-9): a verb, or the place to do it. A new advice text joins by starting
# with one
STARTS = re.compile(
    r"^(Add|Approve|Change|Check|Choose|Compare|Decide|Delete|Do|Filter|Fix|Free|Give|Hide|If|In|Keep|Leave|Let|Look|"
    r"Make|Mark|Move|Name|Nothing|Once|Open|Pick|Place|Play|Plex|Press|Raise|Read|Remove|Rename|Resume|Run|Safe to leave|"
    r"Scan|Search|Seed|Set|Skip|Stage|Start|Tag|Tick|Turn|Undo|Unmonitor|Use)\b")


class ActionFirst(unittest.TestCase):
    """FIX-9"""

    def test_every_advice_of_the_big_demo_starts_with_what_to_do(self):
        bad = set()
        for state in ("applied", "before"):
            try:
                demo = big_demo(state)
            except (KeyError, ValueError, SystemExit):
                continue
            with demo:
                for i in demo.svc.fix_items():
                    f = str(i.get("fix") or "")
                    if f and not STARTS.match(f):
                        bad.add((i["area"], f[:110]))
        self.assertEqual(sorted(bad), [])

    def test_every_advice_text_in_the_code(self):
        names = ["LANG_AUDIO_FIX", "LANG_TAG_FIX", "LANG_ORIG_NOT_FIRST_FIX", "LANG_RELABEL_MISSING_FIX", "LANG_MARKED_WAITS",
                 "LANG_MARKED_OFF", "LANG_FIRST_LEGACY_LEAD", "LANG_SERVER_HOW_ANY", "IMPORT_FIX_DEFAULT", "REMUX_FIX",
                 "REMUX_FIX_NO", "HEALTH_GROUP_FIX", "LOOP_FIX", "LOOP_FIX_SKIPPING", "HELD_FIX", "HELD_FIX_UNREAD",
                 "HELD_FIX_BLOCKED", "MONITOR_LOW_FIX", "EFFREFUSE_FIX", "SUBS_OLD_REPORT", "SUBS_UNCHECKED_FIX",
                 "REQUEST_APPROVAL_FIX", "MS_STALE_UNSURE", "MISMATCH_FIX_DEFAULT", "MISMATCH_NO_RANK_MIXED_FIX"]
        texts = [(n, getattr(S, n)) for n in names]
        texts += [(f"import {rx.pattern}", t) for rx, t in S.IMPORT_PROBLEM_FIX]
        texts += [(k, t) for d in (S.MISMATCH_CAUSE_FIX, S.MISMATCH_NO_RENAME_FIX, S.MS_STALE_GONE, S.LANG_SERVER_HOW)
                  for k, t in d.items()]
        texts += [(k, v[1]) for k, v in S.UNMANAGED_WHY.items()]
        texts += [("hdr", S.hdr_fix(["not a 4K file"])), ("hdr", S.hdr_fix(["not a 4K file"], "x"))]
        self.assertEqual([(k, t[:90]) for k, t in texts if not STARTS.match(t)], [])


if __name__ == "__main__":
    unittest.main()
