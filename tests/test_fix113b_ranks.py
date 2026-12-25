"""1.1.3, second live review, ranks and staging (RANKS-1 to RANKS-10). Offline.
Run: python3 -m unittest tests.test_fix113b_ranks -v"""
import json
import os
import re
import shutil
import subprocess
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)
sys.path.insert(0, ROOT)
import _testenv  # noqa: E402,F401  each test starts clean (tests/_testenv.py)
import service as S  # noqa: E402
import test_changes as CH  # noqa: E402
import test_container as C  # noqa: E402
import test_format_choices_clear as FC  # noqa: E402
from ladder_facts import Ladder, lacks, read  # noqa: E402

HTML = {"Accept": "text/html"}
JS = {"Sec-Fetch-Site": "same-origin", "Sec-Fetch-Mode": "same-origin", "Sec-Fetch-Dest": "empty",
      S.SCRIPT_HEADER: "1", "Accept": "application/json"}


def live_profile(name="1080p", cutoff="WEB 1080p", until=4700, allowed=None, upgrades=True):
    return {"name": name, "cutoff": cutoff, "until_score": until, "upgrades": upgrades,
            "allowed": allowed or [["Bluray-1080p", None], ["WEB 1080p", ["WEBDL-1080p", "WEBRip-1080p"]]]}


class Page(CH.Pages):
    """a served page with the Apps check's read of one library"""
    test_stage_through_forms = None

    def fleet(self, inst="sonarr", profiles=(), sizes=("Bluray-1080p", "WEBDL-1080p", "WEBRip-1080p", "HDTV-720p")):
        with open(os.path.join(self.svc.state_dir, "fleet.json"), "w") as fh:
            json.dump({"at": "2026-12-20T10:00:00", "instances": {inst: {"profiles": {
                "quality": list(profiles), "delay": [], "release": [],
                "sizes": [{"quality": q, "min": 0, "preferred": 50, "max": 100} for q in sizes]}}}}, fh)

    def post(self, path, body, script=False):
        return self.req("POST", path, body, dict(self.origin, **(JS if script else HTML)))

    def follow(self, r):
        loc = r.getheader("Location")
        return loc, self.req("GET", loc.split("#")[0])[1].decode()

    def staged(self):
        return self.svc.pending_edits()


for _n in [n for n in dir(CH.Pages) if n.startswith("test")]:
    setattr(Page, _n, None)                       # CH.Pages' own tests run in their own file


class R1UnderTheLine(Page):
    def press(self, script=False, key="taoe"):
        return self.post(S.RANK_PLACE_POST, {"do": "up", "instance": "sonarr", "key": key, "from": "ladder"}, script)

    def test_a_rank_that_falls_under_the_stop_is_said_and_staged(self):
        L = Ladder(self.follow(self.press()[2])[1])
        self.assertTrue(self.staged())                                 # a warning, never a refusal
        words = r"Careful: x265 QxR drops from 3,700 to 3,200 in sonarr, under the line where upgrades stop"
        said, at = L.said                                              # the "Careful:" line: its exact words, twice
        self.assertRegex(said, words)
        self.assertEqual(at, "lr-taoe")
        box = L.main.text.replace(said, "")                             # over the table too, while it is staged
        self.assertRegex(box, words)
        self.assertIn("are upgrade targets", box)
        self.assertIn("pick “same level as x265 QxR” in x265 Tier 5's move to… list", box)
        r = L.row("qxr")
        self.assertEqual((r.now, r.score, "qxr" in L.lines[0].above), (3700, 3200, False))      # and it is so

    def test_in_place_says_it_too(self):
        got = json.loads(self.press(script=True)[1])
        self.assertTrue(got["ok"])
        self.assertIn("Careful: x265 QxR drops from", json.dumps(got, ensure_ascii=False))

    def test_the_way_out_works_and_warns_of_nothing(self):
        self.post(S.RANK_PLACE_POST, {"do": "place", "instance": "sonarr", "key": "taoe", "place": "with:qxr",
                                      "from": "ladder"})
        self.assertTrue(self.staged())
        self.assertEqual(S.ladder_staged_drops(self.svc, self.svc.load_model(), self.staged()), [])
        L = Ladder(self.req("GET", "/ladder?lib=sonarr")[1].decode())
        self.assertEqual(lacks(L.main.text, "Careful:"), ["Careful:"])
        self.assertEqual((L.row("taoe").level, L.row("qxr").level), ("qxr", "qxr"))

    def test_a_long_move_is_said_whole(self):
        """three ranks trading places made a line over 200 characters, cut in the middle of a rank's name"""
        words = "radarr: " + ", ".join(f"x265 Tier {n} (Group One, Group Two, Group Three) moved" for n in range(9)) + " END"
        L = Ladder(S._ladder_staged({"library": "radarr", "edits": [(0, "radarr", words, "")]}))
        self.assertEqual([(lib, w) for lib, w, _ in L.staged_list], [("radarr", words[len("radarr: "):])])

    def test_words_and_counts(self):
        x = {"lib": "tv", "cf": "x265 A", "key": "a", "name": "x265 A", "was": 5000, "now": 4500, "until": 4700,
             "profiles": ["1080p"], "keeps": False, "tie": None}
        self.assertEqual(S.ladder_drop_words(x, 4644), "x265 A drops from 5,000 to 4,500 in tv, under the line where "
                         "upgrades stop (4,700 in “1080p”). After Apply its 4,644 files are upgrade targets: they can be "
                         "searched for and downloaded again.")
        self.assertIn("After Apply its 1 file is an upgrade target: it can", S.ladder_drop_words(x, 1))
        self.assertIn("No file stands on it now", S.ladder_drop_words(x, 0))
        self.assertIn("After Apply its files are upgrade targets", S.ladder_drop_words(x))        # not counted: no number
        self.assertIn("a profile that never upgrades stay", S.ladder_drop_words(dict(x, keeps=True), 3))
        v = {"library": "tv", "files": {"labels": {"x265 A": 3}, "total": 9, "by": {("x265 A", "1080p", 4500): 3},
                                        "change": {("x265 A", 5000, "x265 A", 4500, "1080p"): 3}},
             "ends": {"1080p": (False, 4700, 0)}, "ends_was": {"1080p": (False, 4700, 0)}}
        self.assertIn("its 3 files", S._ladder_drop_html(x, v))
        self.assertIn("its files", S._ladder_drop_html(dict(x, lib="other"), v))         # another library's files
        self.assertIn("&lt;b&gt;", S._ladder_drop_html(dict(x, name="<b>"), v))

    def test_the_preview_says_it_before_it_is_staged(self):
        L = Ladder(self.req("GET", "/ladder?lib=sonarr&k=taoe&to=above%3Aqxr")[1].decode())
        pv = L.section("lprev")
        self.assertIn("Careful: x265 QxR drops from 3,700 to 3,200", pv.text)
        self.assertEqual(lacks(pv.text, "unstage"), ["unstage"])       # nothing is staged yet
        drop, = pv.all(data_key="qxr")
        self.assertEqual((drop.get("data-now"), drop.get("data-score")), ("3700", "3200"))
        self.assertEqual(self.staged(), [])

    def test_a_raised_line_over_a_rank_is_said_too(self):
        """1.1.4: the rank keeps its score, but the line where upgrades stop goes up over it"""
        h = self.follow(self.post("/changes/profile", {"section": "thresholds", "instance": "sonarr",
                                                       "until_score": "5200", "from": "ladder"})[2])[1]
        self.assertTrue(self.staged())
        got = S.ladder_staged_drops(self.svc, self.svc.load_model(), self.staged())
        self.assertEqual([(x["was"], x["now"], x["raised"], x["until"]) for x in got if x["name"] == "x265 QxR"],
                         [(3700, 3700, 3700, 5200)])
        self.assertIn("Careful: In sonarr the line where upgrades stop goes up from 3,700 to 5,200", h)

    def test_a_rank_already_said_is_not_said_again(self):
        self.press()
        before = S.ladder_staged_drops(self.svc, self.svc.load_model(), self.staged())
        self.assertTrue(before)
        self.assertEqual(S.ladder_drops_said(self.svc, before), "")



class R2FocusAfterAStage(unittest.TestCase):
    def test_the_page_own_focus_does_not_hold_the_reload(self):
        # behavior: dev/js/test/fix113b-focus.test.mjs; here: both modules use it
        with open(os.path.join(ROOT, "ui/js/lib/ladder-edit.mjs")) as fh:
            self.assertIn("pageFocus(el, dropFocus)", fh.read())
        with open(os.path.join(ROOT, "ui/js/lib/live-pulse.mjs")) as fh:
            self.assertIn("act !== ownFocus && act.matches(TYPING)", fh.read())


class R3AndR4Cutoff(Page):
    def cut(self, cutoff, **kw):
        return self.post("/changes/profile", dict({"section": "quality", "instance": "sonarr", "profile": "1080p",
                                                   "upgrade_allowed": "on", "cutoff": cutoff, "qualities": ""}, **kw))[2]

    def test_a_name_the_profile_does_not_have_is_refused_in_the_open_form(self):
        self.no_merge()
        self.fleet(profiles=[live_profile()])
        r = self.cut("Blueray-1080p")
        loc, h = self.follow(r)
        self.assertRegex(loc, r"^/profiles\?lib=sonarr&at=form&error=[0-9a-f]{12}#lib-sonarr-form\Z")
        self.assertNotIn("Blueray", loc)                               # the typed text never in the address
        self.assertEqual(self.staged(), [])
        self.assertIn("sonarr has no quality called Blueray-1080p in profile 1080p. Pick Bluray-1080p or WEB 1080p.", h)
        fold = h[h.index("id='lib-sonarr-form' open"):]
        self.assertLess(fold.index("Blueray-1080p in profile"), fold.index("name=cutoff"))      # over its own form
        self.assertRegex(fold, r"<input name=cutoff[^>]* value='Blueray-1080p'>")               # kept as typed
        self.assertEqual({f.picked["upgrade_allowed"] for f in read(h).all(id="lib-sonarr-form")[0].forms
                          if f.hidden.get("section") == "quality"}, {"on"})
        self.assertIn("one of: Bluray-1080p, WEB 1080p", fold)

    def no_merge(self):
        with open(self.svc.config_path) as fh:
            c = json.load(fh)
        c["instances"]["sonarr"]["merge_qualities"] = False
        with open(self.svc.config_path, "w") as fh:
            json.dump(c, fh)
        self.svc.reload_if_changed()

    def test_the_names_are_the_ones_after_the_plans_merge(self):
        self.fleet(profiles=[live_profile()])
        h = self.follow(self.cut("Bluray-1080p"))[1]
        self.assertEqual(self.staged(), [])
        self.assertIn("so it can&#x27;t be the cutoff by itself. Pick 1080p.", h)
        self.assertIn("one of: 1080p<", h)
        self.follow(self.cut("1080p"))
        self.assertEqual(self.staged()[0]["value"]["cutoff"], "1080p")

    def test_a_name_it_has_stages(self):
        self.no_merge()
        self.fleet(profiles=[live_profile()])
        self.follow(self.cut("Bluray-1080p"))
        self.assertEqual(self.staged()[0]["value"]["cutoff"], "Bluray-1080p")

    def test_the_names_offered_are_the_configs_own_list_when_it_has_one(self):
        lb = {"instance": "tv", "app": "sonarr", "mode": "tiered", "live": {"quality": [live_profile()]},
              "merges": {"merge": True}, "want": {"quality_profiles": {"1080p": {"qualities": [
                  {"name": "WEB", "qualities": ["WEBDL-1080p"]}, "Bluray-1080p"]}}}}
        self.assertIn("one of: Bluray-1080p, WEB<", S.profile_forms(lb))
        self.assertIn("one of: 1080p<", S.profile_forms(dict(lb, want={})))

    def test_a_library_with_no_form_says_it_at_the_top(self):
        r = self.post("/changes/profile", {"section": "delay", "instance": "radarr-4k", "tags": "",
                                           "torrent_delay": "30"})[2]
        h = self.follow(r)[1]
        self.assertEqual(h.count("id=msg role=alert"), 1)

    def test_not_read_stages_and_says_it_was_not_checked(self):
        h = self.follow(self.cut("Blueray-1080p"))[1]
        self.assertTrue(self.staged())
        self.assertIn("couldn&#x27;t be checked", h)

    def test_a_copy_that_lacks_it_is_named(self):
        got = S.profile_cutoff_check("tv", "1080p", {"cutoff": "WEB 1080p"}, {"cutoff"}, [
            live_profile(), live_profile("1080p · Efficient", allowed=[["Bluray-1080p", None]])])
        self.assertIn("in profile 1080p · Efficient. Pick Bluray-1080p.", got[0])

    def test_a_group_named_in_the_same_form_holds(self):
        e = {"cutoff": "Web", "qualities": [{"name": "Web", "qualities": ["WEBDL-1080p"]}, "Bluray-1080p"]}
        known = {"WEBDL-1080p", "Bluray-1080p"}
        self.assertEqual(S.profile_cutoff_check("tv", "1080p", e, set(e), [live_profile()], None, known), ("", ""))
        self.assertIn("Pick Web or Bluray-1080p", S.profile_cutoff_check(
            "tv", "1080p", dict(e, cutoff="WEB 1080p"), set(e), [live_profile()], None, known)[0])
        self.assertIn("no quality called Bluray-108p", S.profile_cutoff_check(
            "tv", "1080p", {"qualities": ["Bluray-108p"]}, {"qualities"}, [live_profile()], None, known)[0])
        # the live cutoff left out of a new list: the plan would stop there
        self.assertIn("is WEB 1080p, and your list", S.profile_cutoff_check(
            "tv", "1080p", {"qualities": ["Bluray-1080p"]}, {"qualities"}, [live_profile()], None, known)[0])

    def test_other_fields_are_never_held_by_it(self):
        self.assertEqual(S.profile_cutoff_check("tv", "1080p", {"cutoff": "Gone", "upgrade_allowed": True},
                                                {"upgrade_allowed"}, [live_profile()]), ("", ""))

    def test_the_configs_own_words_are_not_in_front(self):
        self.assertEqual(S.profile_refusal_words("that change doesn't build: config: instance tv quality_profiles "
                                                 "'1080p': cutoff 'X' isn't one of its qualities"),
                         "tv, 1080p: cutoff 'X' isn't one of its qualities. Nothing was staged.")
        self.assertEqual(S.profile_refusal_words("Library: pick one."), "Library: pick one.")

    def test_kept_values_are_escaped(self):
        h = S.form_kept("<input name=cutoff size=9><textarea name=qualities rows=2></textarea>",
                        {"cutoff": "'><b>", "qualities": "</textarea><b>", "instance": "x"})
        self.assertNotIn("<b>", h)


class R5AfterAnUpdate(CH.Base):
    def test_an_applied_plan_and_an_update_says_nothing_may_change(self):
        svc = self.svc
        svc.plan_result = {"rc": 0, "at": "t1", "changes": "3 change(s) planned"}
        svc.apply_result = {"plan": "t1", "rc": 0}
        svc.plan_tool_moved = lambda: True
        self.assertIn("often there is nothing to apply", svc.changes_badge()[2])
        svc.apply_result = None                                        # not applied: its changes still wait
        self.assertIn("run plan and Apply", svc.changes_badge()[2])
        self.assertIn("with nothing to apply", S.PLAN_AFTER_UPDATE)


class R6TheMoveFormStartsHere(unittest.TestCase):
    def test_the_select(self):
        libs = ["films", "tv"]
        h = S.whatif_lib_select(libs, "tv", name="library", here="tv")
        self.assertEqual([(o.get("value"), "selected" in o) for o in read(h).all("option")],
                         [("tv", True), ("", False), ("films", False)])
        h = S.whatif_lib_select(libs, "", name="library", here="tv")
        self.assertEqual([o.get("value") for o in read(h).all("option") if "selected" in o], [""])

    def test_the_links(self):
        self.assertEqual(S.ladder_move_href("GRP", "qxr", lib="tv"), "/ladder?lib=tv&group=GRP&tier=qxr#lmove")
        self.assertEqual(S.ladder_move_href("GRP", "qxr", "tv", S.LADDER_EVERY),
                         "/ladder?lib=tv&group=GRP&tier=qxr&library=%2A#lmove")


class R6Served(Page):
    def test_the_page_library_first_and_kept(self):
        def pick(path):
            f = Ladder(self.req("GET", path)[1].decode()).section("lmove").form("/changes/move")
            return f.offers("library")[0], f.picked["library"]          # the first one it lists, the one picked
        self.assertEqual(pick("/ladder?lib=sonarr&at=move"), ("sonarr", "sonarr"))
        self.assertEqual(pick("/ladder?lib=sonarr&library=*&at=move")[1], "")
        # a link that names a group and no ladder means every library, as before
        self.assertEqual(pick("/ladder?group=ZZNEW&tier=qxr")[1], "")
        r = self.post("/changes/move", {"group": "ZZNEW", "tier": "qxr", "library": "sonarr", "back": "ladder",
                                        "lib": "sonarr"})[2]
        self.assertRegex(r.getheader("Location"), r"[?&]library=sonarr(&|#|\Z)")


class R7BackToAConfirm(Page):
    def test_post_only_addresses_go_to_their_page(self):
        for path, to in (("/changes/apply", "/changes#apply"), ("/changes/profile", "/changes"),
                         ("/backups/restore", "/backups"), ("/settings/config", "/settings"),
                         ("/undo/run", "/undo"), ("/fix/ignore", "/fix")):
            code, _, r = self.req("GET", path)
            self.assertEqual((code, r.getheader("Location")), (303, to), path)
        self.assertEqual(self.req("GET", "/changes/nothing-here")[0], 404)

    def test_every_post_route_has_a_page(self):
        for p in S.CHANGE_POSTS + S.SETTINGS_POSTS + S.OPS_POSTS + S.IMPORT_POSTS + tuple(S.POST_ONLY_HOME):
            self.assertTrue(S.post_only_home(p), p)


class R8AfterAnUnstage(Page):
    def test_what_is_left_plans_itself(self):
        for g in ("ZZONE", "ZZTWO"):
            self.svc.stage({"kind": "move", "group": g, "tier": "qxr"})
        calls = []
        self.svc.queue_plan_staged = lambda: calls.append(1) or "queued"
        self.svc.plan_result = None

        def unstage():
            f = read(self.req("GET", "/changes")[1].decode()).forms_to("/changes/remove")[0]
            self.post(f.action, f.sends())
        unstage()
        self.assertEqual((len(self.staged()), len(calls)), (1, 1))
        unstage()
        self.assertEqual((len(self.staged()), len(calls)), (0, 1))     # nothing left: nothing to plan

    def test_the_words(self):
        with open(os.path.join(ROOT, "service_parts/09_changes.py")) as fh:
            self.assertIn('("plan that holds them." if new else "new plan.")', fh.read())


class R9AllDecided(unittest.TestCase):
    PL = {"at": "2026-12-10T10:00:00", "rc": 0}

    def test_only_choices_staged_since_ask_for_a_plan(self):
        k, mv = FC.keep("lib-a", "X"), {"kind": "move", "group": "G", "tier": "t1"}
        self.assertFalse(S.fmt_choices_moved({"edits": [k, mv]}, dict(self.PL, edits=[k])))
        self.assertTrue(S.fmt_choices_moved({"edits": [k, mv]}, dict(self.PL, edits=[])))
        self.assertFalse(S.fmt_choices_moved({"edits": [k]}, {}))

    def test_kept_formats_and_another_change_fold_to_one_line(self):
        edits = [FC.keep(f["instance"], f["name"]) for f in FC.SIX]
        cs = FC.changes_cs(plan=dict(self.PL, edits=edits), plan_details=FC.SIXPD, simulate=FC.SIM,
                           edits=edits + [{"kind": "move", "group": "G", "tier": "t1"}], describe=["x"] * 7)
        h = S.render_changes(cs, FC.CHOICES)
        self.assertNotIn("to see what they change", h)
        self.assertIn("all decided <span class=mut>(6 staged to keep scored)</span>", h)
        # kept by the config already, nothing staged about them
        pd = dict(FC.SIXPD, foreign=[dict(f, kept=True) for f in FC.SIXPD["foreign"]])
        self.assertIn("all decided, kept as they are", S.fmt_block(pd, {}, "", {})[0])


def pattern_values():
    """every pattern attribute the page or its script writes, with its constants and quoted regexes put in"""
    out = []
    for d in ("service_parts", "ui/js", "ui/js/lib"):
        for n in sorted(os.listdir(os.path.join(ROOT, d))):
            if not n.endswith((".py", ".mjs", ".js")):
                continue
            with open(os.path.join(ROOT, d, n), encoding="utf-8") as fh:
                src = fh.read()
            for m in re.finditer(r"""\bpattern=(?:\\?(['"])(.*?)\\?\1|\{(\w+)\})""", src):
                out.append((f"{d}/{n}:{src.count(chr(10), 0, m.start()) + 1}", m.group(2) or "{" + m.group(3) + "}"))
    return out


def resolve(p):
    """the attribute's text as the browser gets it: {NAME} constants in, f-string and string escapes undone"""
    p = re.sub(r"\{(?:_e\()?([A-Z][A-Z0-9_]+)(?:\.pattern)?\)?\}", lambda m: str(getattr(getattr(S, m.group(1)), "pattern",
                                                                                  getattr(S, m.group(1)))), p)
    return p.replace("{{", "{").replace("}}", "}").replace("\\\\", "\\")


def v_flag_faults(p):
    """what the browser's v flag refuses inside a character class: these characters unescaped, or a doubled one"""
    out = []
    for m in re.finditer(r"(?<!\\)\[\^?((?:\\.|[^\]\\])*)\]", p):
        c = re.sub(r"\\.", "a", m.group(1))
        c = re.sub(r"[^-]-[^-]", "a", c)                               # a range
        if re.search(r"[()\[\]{}/|-]", c) or re.search(r"([&!#$%*+,.:;<=>?@^`~])\1", c):
            out.append(m.group(0))
    return out


class R10Patterns(unittest.TestCase):
    def test_every_pattern_compiles_under_the_v_flag(self):
        got = pattern_values()
        self.assertGreater(len(got), 12, got)
        full = [(w, resolve(p)) for w, p in got]
        self.assertEqual([(w, p) for w, p in full if v_flag_faults(p)], [])
        self.assertEqual(v_flag_faults("[A-Za-z0-9._+-]+"), ["[A-Za-z0-9._+-]"])          # the one that was wrong
        for w, p in full:
            re.compile(p)
        if shutil.which("node"):
            js = "for(const p of JSON.parse(process.argv[1])){new RegExp('^(?:'+p+')$','v')}"
            r = subprocess.run(["node", "-e", js, json.dumps([p for _, p in full])], capture_output=True, text=True)
            self.assertEqual(r.returncode, 0, r.stderr[-400:])

    def test_the_group_box_still_takes_a_group(self):
        p = resolve(next(p for w, p in pattern_values() if "07_help" in w))
        for g in ("Q-R", "a.b_c+d", "GRP"):
            self.assertTrue(re.fullmatch(p, g), g)


del C                                             # its own tests run in their own file

if __name__ == "__main__":
    unittest.main()
