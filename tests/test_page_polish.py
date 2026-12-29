"""Page polish from the f2f807c review: keyboard focus on tick boxes, color contrast, escaping before slicing, the
filter bar's clear link, Run now's way back, form labels, phone layout, danger confirms and empty states"""
import os, re, sys, unittest
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
sys.path.insert(0, HERE)
import _testenv  # noqa: E402,F401  each test starts clean (tests/_testenv.py)
import service as S  # noqa: E402
import test_access_and_bundle as AB  # noqa: E402
import test_container as C  # noqa: E402

SRC = _testenv.service_source()


def lum(h):
    h = h.lstrip("#")
    h = "".join(c * 2 for c in h) if len(h) == 3 else h
    c = [int(h[i:i + 2], 16) / 255 for i in (0, 2, 4)]
    c = [x / 12.92 if x <= 0.03928 else ((x + 0.055) / 1.055) ** 2.4 for x in c]
    return 0.2126 * c[0] + 0.7152 * c[1] + 0.0722 * c[2]


def ratio(a, b):
    x, y = sorted((lum(a), lum(b)), reverse=True)
    return (x + 0.05) / (y + 0.05)


class Css(unittest.TestCase):
    def test_tick_boxes_and_radios_keep_a_keyboard_ring(self):
        """input:focus drops the outline for text fields; a tick box or radio (danger confirms) gets its own"""
        self.assertRegex(S.CSS, r"input\[type=checkbox\]:focus-visible,input\[type=radio\]:focus-visible\{outline:"
                                r"2px solid var\(--link\)")
        self.assertGreaterEqual(ratio("#5d9cec", "#2a2a2a"), 3)          # dark --link on the dark panel
        self.assertGreaterEqual(ratio("#2a6fbd", "#ffffff"), 3)          # light --link on white

    def test_text_colors_pass_aa(self):
        # fact tags (quality, codec) are outlines in their color, status pills a tint: test_ink_arc checks both
        self.assertIn(".pill.q-hdtv,.pill.c264{--c:var(--x264)}", S.CSS)
        self.assertGreaterEqual(ratio("#e8a33a", "#151c24"), 4.5)         # dark --x264 on a card
        self.assertGreaterEqual(ratio("#9a5b00", "#ffffff"), 4.5)         # light --x264 on white
        light = S.CSS.split("prefers-color-scheme:light")[1]
        self.assertNotIn("#1f8f4f", light)                               # 4.1:1, overrode the 5.4:1 green
        self.assertNotIn("nav .links a[aria-current=page],nav .links a:hover{color:#6fe0a5}", light)


class EscapeThenSlice(unittest.TestCase):
    def test_no_slice_after_escaping(self):
        """slicing escaped text can cut &amp; in half"""
        self.assertIsNone(re.search(r"_e\([^()]*(\([^()]*\))?[^()]*\)\[:\d+\]", SRC))
        self.assertIsNone(re.search(r"_when\([^()]*(\([^()]*\))?\)\[:\d+\]", SRC))


class FilterBar(unittest.TestCase):
    def test_clear_keeps_the_kept_fields(self):
        html_ = S.filter_bar("/queue", {"q": "x"}, ["radarr"], keep={"proto": "usenet"})
        self.assertIn("href='/queue?proto=usenet&amp;lib='>Clear</a>", html_)     # lib= clears the remembered one
        self.assertIn("href='/queue?lib='>Clear</a>", S.filter_bar("/queue", {"q": "x"}, ["radarr"]))


class Forms(unittest.TestCase):
    def test_what_if_and_why_not_inputs_have_names(self):
        w = S.whatif_form(["prof"])
        self.assertIn("aria-label='Release group'", w)
        self.assertIn("aria-label='Rank (best first)'", w)
        y = S.why_not_form()
        self.assertIn("aria-label='Title'", y)
        self.assertIn("aria-label='Season (optional)'", y)

    def test_login_field_has_a_label_and_focus(self):
        # behavior, off the served page (test_g3_login_page.py asks the real /login); here the source is only checked
        # for the label-to-field link the page must keep
        self.assertIn("<label for=login-pw>Password</label>", SRC)
        self.assertIn("id=login-pw name=token autocomplete=current-password autofocus>", SRC)


class Phone(unittest.TestCase):
    def test_a_spanning_cell_gets_no_label_and_the_next_one_the_right_label(self):
        out = S.cardify("<table><tr><th>a</th><th>b</th><th>c</th><th>d</th></tr>"
                        "<tr><td>1</td><td colspan=2>wide</td><td>4</td></tr></table>")
        self.assertIn("<td data-span colspan=2><div class=v>wide</div></td>", out)
        self.assertIn("<td data-label='D'><div class=v>4</div></td>", out)
        self.assertIn("table.cards td[data-span]::before{display:none}", S.CSS)

    def test_confirm_footer_wraps(self):
        self.assertIn(".dlg-f{display:flex;flex-wrap:wrap;", S.CSS)

    def test_keys_actions_are_the_action_column(self):
        rows = [{"env": "PLEX_TOKEN", "kind": "plex", "labels": ["Plex token"], "urls": ["http://plex:32400"],
                 "state": "env", "saved": None}]
        out = S.render_settings(rows, True, tab="keys")
        self.assertIn("<th class=act><span class=sr>Actions</span></th>", out)
        self.assertIn("class=act><div class=v><div class=acts>", out)


class DangerConfirms(unittest.TestCase):
    def test_delete_file_has_the_red_banner_and_says_the_undo(self):
        t = S.confirm_flat(S.act_confirm_text({"do": "delete-file", "title": "Heat", "instance": "radarr", "path": "/m/h.mkv"}))
        self.assertIn("<div class='banner bad' role=alert><b>Couldn't read radarr's Recycle Bin setting just now.</b>", t)
        self.assertIn("the file may be gone for good", t)

    def test_seerr_clear_has_the_red_banner(self):
        page = S.render_ls_delete_confirm("seerr", {"title": "Alpha", "requests": 1, "media": 1}, ["r:k"], True)
        self.assertIn("<div class='banner bad' role=alert><b>There is no undo.</b>", page)

    def test_batches_say_their_cap(self):
        page = S.render_ls_delete_confirm("delete", {"rows": [{"title": "Alpha", "size": 1e9}], "recycle": {"r": "/b"},
                                                     "cap": 10}, ["r:k"], False)
        self.assertIn("At most 10 titles a press", page)
        q = S.confirm_flat(S.client_confirm_text({"do": "qbit-remove-done-files"}, {"rows": [{"ok": True, "name": "x"}], "cap": 3}))
        self.assertIn("At most 3 items a press (<code>qbit_writes.max_per_confirm</code>)", q)
        e = S.confirm_flat(S.client_confirm_text({"do": "quarantine-expire"}, {"rows": [], "cap": 5, "expire_days": 30}))
        self.assertIn("<code>quarantine.max_per_confirm</code>", e)
        self.assertNotIn("a press", S.confirm_flat(S.client_confirm_text({"do": "qbit-remove-done"}, {"rows": []})))


class EmptyStates(unittest.TestCase):
    def test_a_storage_view_comes_back_to_itself(self):
        self.assertEqual(S.STORAGE_BACKS, {f"/storage?view={v}" for v in S.STORAGE_VIEWS})
        self.assertEqual(S.turn_on_back("/storage?view=integrity"), "/storage?view=integrity")
        self.assertEqual(S.turn_on_back("/storage?view=evil"), "/settings?tab=schedule")
        seen = []
        with mock.patch.object(S, "empty_state", lambda *a, **k: seen.append(a[3]) or ""):
            S._storage_integrity({"integrity": None}, {})
            S._storage_hogs({"files": None}, {})
            S._storage_copies({"files": None}, {})
        self.assertEqual(seen, ["/storage?view=integrity", "/storage?view=hogs", "/storage?view=copies"])

    def test_keys_empty_state_names_the_arrs(self):
        out = S.render_settings([], True, tab="keys")
        self.assertIn("A Radarr or Sonarr library with a static connection", out)

    def test_settings_tab_row_and_names_its_section(self):
        # the sections are the sidebar's Settings group and, on the page, a tab row as every hub has
        for tab, lbl in S.SETTINGS_TABS:
            out = S.render_settings([], True, tab=tab)
            self.assertNotIn("<div class=tabs>", out, tab)
            self.assertIn("<div class=hub role=navigation aria-label='Settings pages'>", out)
            self.assertIn(f"<a href='/settings?tab={tab}' aria-current=page>{lbl}</a>", out)
            # 1.1.2 (R11-08): the heading names the open tab, Settings a small crumb before it
            self.assertIn("<h1><span class=hubc>Settings<span class=crsep aria-hidden=true> › </span><span class=sr>: "
                          f"</span></span>{lbl}</h1>", out)
            self.assertIn(f"<title>{lbl} · Settings · Optimizearr</title>", out)
        self.assertIn("<title>Libraries · Settings · Optimizearr</title>", S.render_settings([], True))   # 1.0.5
        self.assertIn("<title>Login · Settings · Optimizearr</title>", S.render_settings([], None))     # no password yet: Login first


class SettingsSidebar(AB.PageBase):
    def test_the_sidebar_marks_the_section_from_the_query(self):
        self.start()
        ck = self.set_password()
        code, body, _ = self.req("GET", "/settings?tab=schedule", self.html(ck))
        self.assertEqual(code, 200)
        page_ = body.decode()
        self.assertIn("<a href='/settings?tab=schedule' aria-current=page>Schedule</a>", page_)
        self.assertEqual(page_.count("aria-current=page>"), 2)          # the sidebar and the tab row
        code, body, _ = self.req("GET", "/settings?error=x", self.html(ck))     # no tab: Libraries (1.0.5; a key's
        self.assertIn("<a href='/settings?tab=libraries' aria-current=page>Libraries</a>", body.decode())   # refusal says tab=keys)
        code, body, _ = self.req("GET", "/settings", self.html(ck))     # bare: the gear's and sidebar's landing
        self.assertIn(f"<a href='{S.SETTINGS_LANDING_HREF}' aria-current=page>", body.decode())


class RunNowBack(AB.PageBase):
    def test_a_refused_refresh_links_back_to_its_page(self):
        self.start()
        ck = self.set_password()
        with mock.patch.object(self.svc, "run_now", side_effect=ValueError("once per 2 minutes, please")):
            # a browser goes back to the page it came from, the refusal in that page's banner
            code, body, h = self.req("POST", "/jobs/run", self.html(ck), {"job": "audit", "back": "/storage"})
            self.assertEqual(code, 303)
            self.assertRegex(h["Location"], r"^/storage\?error=[0-9a-f]{12}#msg\Z")
            code, body, h = self.req("POST", "/jobs/run", self.html(ck), {"job": "audit", "back": "/elsewhere"})
            self.assertRegex(h["Location"], r"^/system/tasks\?error=[0-9a-f]{12}#msg\Z")


class OldDecisionAndAreaLinks(C.ServiceBase):
    def test_an_old_decision_name_is_not_offered_on_changes(self):
        # survivor_pack_fix is an old name: a config that still has it loads, but it switches nothing, so the
        # Decision picker on Changes must not offer it
        self.cfg.setdefault("decisions", {})["survivor_pack_fix"] = {"enabled": True}
        self.cfg["decisions"]["require_x264_text"] = {"enabled": False}
        ch = self.service().change_choices()
        self.assertNotIn("survivor_pack_fix", ch["decisions"])
        self.assertIn("require_x264_text", ch["decisions"])

    def test_area_links_never_break_inside_a_name(self):
        # 1.0.8 (B2): the area links are one row of pills (section_index), each name on one line. Behavior: render a
        # To fix tab with rows of three areas and read the pills off the page, not off the source text
        rows = [{"id": f"{a}:-:0", "area": a, "library": None, "what": f"{a} 0", "detail": "", "fix": "do it",
                 "cmd": None, "link": None, "overlay": None, "ignored": False} for a in ("drift", "language", "problem")]
        html = S.render_fix(rows, tab="problems")
        row = re.search(r"<div class=sidx role=navigation aria-label='Problems: sections'>(.*?)</div>", html, re.S)
        self.assertIsNotNone(row, "no pill row of the areas")
        pills = re.findall(r"<a class='sp[^']*' href='([^']*)'>([^<]*)", row.group(1))
        self.assertEqual([t for _, t in pills], ["Broken now ", "Edits in Radarr or Sonarr ", "Audio language ", "Top ↑"])
        self.assertTrue(all(h.startswith(("/fix?tab=problems", "#top")) for h, _ in pills))
        for _, t in pills:
            self.assertNotIn("\n", t)
        # the pill style keeps a name on one line (the rule that protects it is pinned in test_b2_design_system)
        self.assertIn("white-space:nowrap", S.CSS[S.CSS.index(".sidx"):][:2500])


class SetupRows(C.ServiceBase):
    def test_the_next_step_keeps_the_normal_size_and_hints_have_no_commands(self):
        svc = self.service()
        html = S.render_setup(svc.status())
        self.assertIn("<tr class=cur>", html)                    # the next step is marked
        self.assertNotIn("<tr class=grp>", html)                 # the group-heading style is smaller
        self.assertIn("tr.cur td{background:var(--panel2)}", S.CSS)       # the shipped CSS, not the source text
        for gone in ("docker exec", "arrtool.py", "VERIFY PASSED"):
            self.assertNotIn(gone, html)


class MismatchesTidy(unittest.TestCase):
    def setUp(self):
        S.PAGE_AUTH_FN = lambda: True

    def tearDown(self):
        S.PAGE_AUTH_FN = lambda: None

    def ic(self):
        rows = [{"title": "Heat", "file": "Heat.mkv", "problems": ["no audio track"]},
                {"title": "Dumbo", "file": "Dumbo.mkv", "problems": ["first audio track is fre (fre/eng); players start with it"]},
                {"title": "Aria", "file": "Aria.mkv", "problems": ["audio is ita; wanted English", "runtime 12 min of 90"]}]
        return {"at": "2026-12-09T03:00:00", "instances": {"radarr": {"checked": 10, "rows": rows},
                                                          "sonarr": {"checked": 5, "rows": []}}}

    def test_broken_files_count_per_library_and_send_to_to_fix(self):
        h = S.render_import_check(self.ic())
        # one line: the rows and their buttons are To fix's (one copy of each)
        self.assertIn("2 files look broken", h)                    # Heat and Aria; Dumbo is only a language note
        self.assertIn("href='/fix?area=import'", h)
        self.assertIn("1 file with only an audio-language note", h)
        self.assertIn("/fix?area=language", h)
        self.assertIn("<section id=broken class=mut>", h)
        self.assertNotIn("Heat", h)
        self.assertEqual(S.render_import_check({"at": "x", "instances": {"radarr": {"checked": 3, "rows": []}}}), "")

    def test_each_library_folds_and_the_bar_finds_its_form(self):
        libs = {"radarr": {"app": "radarr", "mode": "tiered"}, "radarr2": {"app": "radarr", "mode": "tiered"}}
        row = {"title": "Heat", "item": 5, "cause": "naming", "name": "Heat.mkv", "group": "G", "tier": "t1"}
        two = [dict(row), dict(row, title="Ronin", item=6, name="Ronin.mkv")]      # M19: the bar needs 2 rows
        mm = {"at": "x", "instances": {n: {"counts": {"naming": 2}, "rows": [dict(r) for r in two]} for n in libs}}
        h = S.render_mismatches(mm, lambda *a: [], ic=self.ic(), libs=libs, q={})
        for n in libs:
            fid = S.section_form_id("mm", n)
            self.assertIn(f"<section class=fold id='s-{fid}'><details open>", h)  # a short list: every library open
            self.assertEqual(h.count(f"id={fid} ") + h.count(f"id='{fid}'"), 1)   # only the form carries the id
        self.assertLess(h.index("s-" + S.section_form_id("mm", "radarr")), h.index("id=broken "))  # naming first
        one = S.render_mismatches({"at": "x", "instances": {"radarr": mm["instances"]["radarr"]}}, lambda *a: [],
                                  libs=libs, q={})
        self.assertIn("<details open>", one)


class ImportCheckAccuracy(C.ServiceBase):
    def test_a_language_word_in_the_title_is_a_wrong_tag_not_a_dub(self):
        import arrtool as A
        mi = {"audioLanguages": "chi", "audioCodec": "AAC", "audioChannels": 2}
        f = {"relativePath": "S6/Sitcom - S06E04 - The Chinese Woman [HDTV-1080p][h265]-LEGACY265.mkv", "mediaInfo": mi}
        p = A.language_problem(f, {"originalLanguage": {"name": "English"}})
        self.assertIn("probably a wrong tag", p)
        self.assertTrue(S.LANG_RX.search(p))                     # still an Audio language row
        dub = dict(f, relativePath="S6/Sitcom - S06E05 - The Couch [HDTV-1080p].mkv")
        self.assertEqual(A.language_problem(dub, {"originalLanguage": {"name": "English"}}), "audio is chi; wanted English")
        tagged = dict(f, relativePath="Chinese.Puzzle.2013.[Bluray-1080p].mkv",
                      mediaInfo=dict(mi, audioLanguages="chi/eng"))
        self.assertNotIn("wrong tag", A.language_problem(tagged, {"originalLanguage": {"name": "English"}}) or "")

    def test_a_wanted_language_named_in_the_title_is_not_flagged(self):
        """1.0.6: "Johnny English" tagged eng is right; the title-word check only explains an unwanted tag"""
        import arrtool as A
        for tag in ("eng", "en", "eng/eng"):
            f = {"relativePath": "Johnny English (2003) [Bluray-1080p][x264]-Grp.mkv",
                 "mediaInfo": {"audioLanguages": tag, "audioCodec": "AAC", "audioChannels": 2}}
            self.assertIsNone(A.language_problem(f, {"originalLanguage": {"name": "English"}}), tag)
            self.assertIsNone(A.language_problem(f, {"originalLanguage": {"name": "English"}}, wanted=("English",)), tag)

    def test_a_reunion_or_special_may_be_short(self):
        import arrtool as A
        mi = {"runTime": "22:00", "audioCodec": "AAC", "audioChannels": 2}
        f = {"relativePath": "Island Show - S39E14 - The Reunion [HDTV-720p].mkv", "mediaInfo": mi,
             "size": 900_000_000}
        self.assertEqual(A.file_problems(f, 50, "sonarr"), [])
        cut = dict(f, relativePath="Island Show - S39E13 - Final Four [HDTV-720p].mkv")
        self.assertIn("runs 22 min, expected about 50 (cut short, or a sample)", A.file_problems(cut, 50, "sonarr"))

    def test_a_series_in_another_language_is_one_row(self):
        rows = [{"title": "Fjord Show", "season": s_, "item_id": 7, "file_id": 70 + s_ * 10 + e,
                 "file": f"Fjord Show - S0{s_}E0{e}.mkv", "problems": ["audio is nob; wanted English"]}
                for s_ in (1, 2) for e in (1, 2, 3)]
        rows.append({"title": "Sitcom", "season": 6, "item_id": 9, "file_id": 900, "file": "Sitcom - S06E04.mkv",
                     "problems": ['audio is tagged chi, and "Chinese" is a word in the title: probably a wrong tag, '
                                  "not a dub"]})
        from test_ui import wj
        os.makedirs(self.cfg["state_dir"], exist_ok=True)
        wj(os.path.join(self.cfg["state_dir"], "import-check.json"), {"at": "t", "instances": {"sonarr": {"checked": 9, "rows": rows}}})
        items = [i for i in self.service().fix_items() if i["area"] == "language"]
        self.assertEqual(len(items), 2)
        lily = next(i for i in items if "Fjord Show" in i["what"])
        self.assertIn("6 episodes (S1, S2)", lily["what"])
        self.assertIn("Hide it for good", lily["fix"])
        sein = next(i for i in items if "Sitcom" in i["what"])
        self.assertIn("--set language=eng", S.FIX_AREA_CMD["language"][1])
        self.assertIn("only its label is wrong", sein["fix"])


if __name__ == "__main__":
    unittest.main()
