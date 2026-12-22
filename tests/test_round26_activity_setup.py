"""Round 26, Batch J: Activity, Setup and the setup wizard.

- J1: step 5's app table stacks full width on a phone; the address example is its own line under the field.
- J2: the NZBGet login note is one child of the key column.
- J3: step 5's rows have one shape (Address, then the key), one key wording and placeholder, one Connected pill.
- J4: step 2 (static): a refused key's pill is amber, the fix is in the row, the library name doesn't wrap.
- J5: Add one by hand: "radarr-4k", Radarr / Sonarr by name, "Optional: key name" above Add.
- J6: Setup's action labels say what they do; the key's way out is one sentence; the head sentence.
- J7: one staged-changes note (count, two buttons), on Setup, step 1 and Review only.
- J8: the runs table on This tool's changes, Writes and Undo only; Run / Changes / Undo; Undo without a fold.
- J9: step 3's lead with nothing marked; one explanation of the types; the 4K reason beside its grayed Managed.
- J10: step 6's backup words, its lead, the static sentence on its own amber line, linked To fix references.
- J11: Next is the primary button; helpers secondary; Update a plain button; the About chip; the page's width.
- J12: step 2's couldn't-read summary is an amber box.
- J13: Overnight's results as pills; the window sentence inside the card.
- J14: "No applies yet"; the Buttons pressed tab and its empty state.
- J15: step 3's Languages legend is short.
- J16: step 4's legend; "you name here" before the profiles are read.
- J17: one private-trackers sentence; no "on Setup" on Setup.
- J18: Setup's next pill amber; no second wizard button once the first steps are done.
- J19: a write's Details fold has a plain line; the undo command fold is named for what it is."""
import os
import re
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.dirname(HERE))
import _testenv  # noqa: E402,F401  each test starts clean (tests/_testenv.py)
import service as S  # noqa: E402
import test_setup_wizard as W  # noqa: E402


def static_cfg():
    c = W.fixture()
    c["connection"] = {"method": "static"}
    return c


def row_of(h, marker):
    i = h.index(marker)
    return h[h.rindex("<tr", 0, i):h.index("</tr>", i)]


class Step5Rows(unittest.TestCase):
    def setUp(self):
        self.cfg = W.local(qbit={"url": "http://10.0.0.2:8080", "api_key_env": "QBIT_KEY"})
        self.d = S.wizard_draft_from_config(self.cfg)

    def page(self, **kw):
        return S._wiz_apps(self.d, W.ctx(self.cfg, **kw))

    def test_connected_row_has_its_address_and_one_pill(self):
        rows = [{"env": "QBIT_KEY", "kind": "qbit", "labels": ["qBittorrent API key"], "state": "saved"}]
        h = self.page(key_rows=rows, app_slots=[], app_slots_unpicked=[])
        r = row_of(h, "id='app-qbit'")
        # 1.0.5 (J3): an address field, saved by the wizard's own Save; no fold, no link away
        self.assertIn("<span class=kl>Address</span> <input name='appurl~qbit' value='http://10.0.0.2:8080'", r)
        self.assertNotIn("change it on", r)
        self.assertNotIn("<summary>change</summary>", r)
        self.assertEqual(r.count("Connected"), 1)
        self.assertNotIn("Saved ✓", r)
        self.assertIn("<span class=kl>API key</span>", r)              # the row names its app: no repeat
        # 1.0.6 M18: a saved key's field says it is saved (never the key)
        self.assertIn("placeholder='paste to replace (saved)'", r)

    def test_refused_key_is_amber(self):
        rows = [{"env": "QBIT_KEY", "kind": "qbit", "labels": ["qBittorrent API key"], "state": "saved",
                 "test": {"ok": False, "at": "2026-12-01T00:00:00"}}]
        r = row_of(self.page(key_rows=rows, app_slots=[], app_slots_unpicked=[]), "id='app-qbit'")
        self.assertIn("<span class='pill p-bad'>saved, refused</span>", r)
        self.assertNotIn("Connected", r)

    def test_unpicked_row_says_when_the_key_is_saved(self):
        slots = [{"env": "PLEX_TOKEN", "kind": "plex", "label": "Plex token", "state": "unpicked"}]
        r = row_of(self.page(key_rows=[], app_slots=[], app_slots_unpicked=slots), "id='app-plex'")
        self.assertIn(S.WIZ_KEY_UNPICKED, r)
        self.assertEqual(S.WIZ_KEY_UNPICKED, "Saved for this address when you press Next")
        self.assertIn("<span class=kl>Token</span>", r)
        self.assertIn("<span class=kl>Address</span>", r)
        self.assertNotIn("type it to save", r)
        self.assertNotIn("type a new one", r)

    def test_example_under_the_field_and_login_note_one_child(self):
        cfg = static_cfg()
        h = S._wiz_apps(S.wizard_draft_from_config(cfg), W.ctx(cfg, key_rows=[], app_slots=[],
                                                               app_slots_unpicked=[]))
        r = row_of(h, "id='app-nzbget'")
        self.assertIn("<span class=fhelp>e.g. http://192.168.1.10:6789; blank: not now</span>", r)
        self.assertIn(f"<div class=wkeys><span class=mut>{S.WIZ_LOGIN_LATER}</span></div>", r)
        self.assertNotIn("<div class='wkeys mut'>", h)

    def test_phone_stacks_the_table(self):
        self.assertIn("form.wform table.wapps td{display:block;width:auto}", S.CSS.replace(
            "table.wapps,table.wapps tbody,table.wapps tr,form.wform table.wapps td{display:block;width:auto}",
            "form.wform table.wapps td{display:block;width:auto}"))
        self.assertIn("table.wapps td:first-child{width:auto}", S.CSS)


class Step2(unittest.TestCase):
    def test_refused_key_amber_and_fix_in_the_row(self):
        cfg = static_cfg()
        d = S.wizard_draft_from_config(cfg)
        lk = {n: {"env": f"{n.upper()}_KEY", "state": "saved"} for n in cfg["instances"]}
        c = W.ctx(cfg, reach={"radarr": "HTTP 401 Unauthorized", "sonarr": "connection refused"}, lib_keys=lk)
        h = S._wiz_libraries(d, c)
        r = row_of(h, "name='url~radarr'")
        self.assertIn("<span class='pill p-bad'>saved, refused</span>", r)
        self.assertIn("Paste the key again in this row and press Save and test.", r)
        self.assertNotIn("Settings → Keys", r)
        s_ = row_of(h, "name='url~sonarr'")
        self.assertIn("Correct the address in this row, then press Save and test.", s_)
        self.assertNotIn("'pill p-ok'>saved<", s_)                      # no green "saved" on a library not read
        self.assertIn("<td class=nw>radarr</td>", r)
        # J12: the summary is an amber box
        self.assertIn("<section class=warn><p>The last Apps check couldn't read 2 libraries", h)

    def test_add_by_hand(self):
        cfg = static_cfg()
        h = S._wiz_libraries(S.wizard_draft_from_config(cfg), W.ctx(cfg))
        self.assertIn("e.g. radarr-4k", h)
        self.assertNotIn("radarr_4k", h)
        self.assertIn("<option value=radarr>Radarr</option><option value=sonarr>Sonarr</option>", h)
        self.assertLess(h.index("<summary>Optional: key name</summary>"), h.index("<button>Add</button>"))
        self.assertIn("<div class=btnrow><button>Add</button></div>", h)


class SetupPage(unittest.TestCase):
    ST = {"checklist": [["page password", True, ""], ["config edited", True, ""], ["fleet job ran", True, ""],
                        ["every library reachable", False, "not reachable: radarr"],
                        ["naming fixed", False, ""], ["sweep enabled", True, ""]],
          "jobs": {"fleet": {"run_now": True}}, "pending_changes": 3}

    def test_labels_and_sentence(self):
        h = S.render_setup(self.ST)
        self.assertIn(">Fix addresses →</a>", h)
        self.assertNotIn("Fix addresses (Settings", h)
        self.assertIn("Wrong key? <a href='/settings?tab=keys'>Settings → Keys</a>", h)
        self.assertNotIn("Work down the list", h)
        self.assertIn(">Pause the upgrade search →</a>", h)
        self.assertNotIn("Pause it (Schedule)", h)
        self.assertIn("Settings → Schedule pauses it", h)
        self.assertIn("<span class='pill p-warn'>next</span>", h)          # J18: amber
        self.assertIn("needs its address fixed on Settings → Libraries", h)

    def test_one_staged_note_and_no_second_wizard_button(self):
        h = S.render_setup(self.ST)
        # review 4 (A4): one quiet line on Steps; the amber note with Review on Changes stays on the wizard
        self.assertIn("The Setup wizard can't save until your 3 staged changes are applied or discarded", h)
        self.assertNotIn("Review on Changes", h)
        self.assertIn("Discard staged changes…", h)
        self.assertNotIn("Run the setup wizard", h)                          # 4 steps done: the tab is the way in
        self.assertIn(S.SETUP_WIZARD_LINE, h)

    def test_private_trackers_one_sentence(self):
        self.assertEqual(S.SETUP_STEPS["private trackers"][1], S.PRIVATE_TRACKERS_ASK)
        cfg = W.local(qbit={"url": "http://10.0.0.2:8080"})
        h = S._wiz_apps(S.wizard_draft_from_config(cfg), W.ctx(cfg))
        self.assertIn(S._e(S.PRIVATE_TRACKERS_ASK), h)
        src = _testenv.service_source()
        self.assertNotIn("No private trackers on Setup", src)


class Staged(unittest.TestCase):
    def test_steps_1_and_7_only(self):
        cfg = W.local()
        d = S.wizard_draft_from_config(cfg)
        note = "waiting on Changes"
        for i in range(1, 8):
            h = S.render_wizard(i, d, W.ctx(cfg, staged=True, staged_n=2))
            if i == 1:
                self.assertIn("You have 2 changes waiting on Changes", h)
            elif i < 7:
                self.assertNotIn(note, h, i)
        # Review: only with something to save
        self.assertNotIn(note, S.render_wizard(7, d, W.ctx(cfg, staged=True, staged_n=2)))
        d2 = W.walk(cfg, W.FULL)
        self.assertIn("You have 2 changes waiting", S.render_wizard(7, d2, W.ctx(cfg, staged=True, staged_n=2)))

    def test_count_unknown(self):
        self.assertIn("You have changes waiting", S.wiz_staged_note(True))
        self.assertIn("You have 1 change waiting", S.wiz_staged_note(1))


class Step3(unittest.TestCase):
    def test_lead_types_and_4k(self):
        cfg = W.local()
        d = S.wizard_draft_from_config(cfg)
        h = S._wiz_taste(d, W.ctx(cfg))
        self.assertNotIn("Nothing is marked Suggested", h)
        self.assertIn("Pick what Optimizearr may change in each library. Not sure? Read only changes nothing.",
                      S.wiz_taste_lead(0, False))
        self.assertEqual(h.count("<summary>What do these types do?</summary>"), 1)
        self.assertNotIn("<ul class=wpick>", h)
        self.assertIn("<i>Pick this for</i>", h)                           # the fold says it, once
        self.assertIn("<fieldset><legend>Languages</legend><p class=mut>For Managed and Language guards only "
                      "libraries.</p>", h)
        if "Managed (4K)" in h:
            self.assertIn(S._e(S.WIZ_4K_GRAY), h)
            self.assertNotIn(": the 1080p ladder would block HDR", h)


class Step4(unittest.TestCase):
    def test_legend_and_named(self):
        cfg = W.local()
        d = W.walk(cfg, W.FULL[:2])
        h = S._wiz_profiles(d, W.ctx(cfg))
        self.assertRegex(h, r"<legend><b>[^<]+</b> <span class=mut>· (Radarr|Sonarr) · ")
        if "Language guards only:" in h:
            self.assertIn("in the profiles you name here", h)
            self.assertNotIn("you tick here", h)


class Step6(unittest.TestCase):
    def test_words(self):
        cfg = static_cfg()
        h = S._wiz_jobs(S.wizard_draft_from_config(cfg), W.ctx(cfg))
        self.assertIn(S._e(S.WIZ_JOBS_LEAD), h)
        self.assertIn("Doesn&#x27;t change Radarr and Sonarr: saves a copy", h)
        self.assertNotIn("Only reads (it only writes", h)
        self.assertIn(f"<section class=warn><p>{S._e(S.arrtool.STATIC_GUARDS_WORDS)}</p></section>", h)
        self.assertIn("<a href='/fix?area=tags'>", h)                        # To fix references are links
        self.assertNotIn("[[", h)


class Buttons(unittest.TestCase):
    def test_next_primary_helpers_secondary_chip_width(self):
        cfg = W.local()
        d = S.wizard_draft_from_config(cfg)
        h = S.render_wizard(2, d, W.ctx(cfg))
        self.assertIn("class=pri name=go value=next>Next ›</button>", h)
        self.assertNotIn("class=nav name=go value=next", h)
        self.assertIn("<button name=go value=find>", h)
        self.assertIn("About this page", h)
        self.assertIn("Setup wizard", S.PAGE_INTRO)
        self.assertIn(".wizcol{max-width:none}", S.CSS)
        h5 = S.render_wizard(5, d, W.ctx(cfg))
        self.assertIn("<button name=go value=update>Update</button>", h5)
        h4 = S._wiz_profiles(d, W.ctx(cfg))
        self.assertNotIn("<button class='pri'>Read the profiles", h4)


EV = [{"at": "2026-12-14T10:00:00", "kind": "write", "what": "plex: changed the Leaving Soon collection",
       "result": "ok", "call": "PUT /library/collections", "lib": "plex", "journal": "leaving-soon-20261214-100000.jsonl"}]


class Activity(unittest.TestCase):
    def test_runs_table_only_on_three_tabs(self):
        files = [{"journal": "queue-20261214-100000.jsonl", "path": "/nowhere/queue-20261214-100000.jsonl",
                  "rows": 2, "unknown": 0}]
        for k, _ in S.HISTORY_KINDS:
            h = S.render_history(EV, k, files=files, cmd=lambda a: "x")
            shown = "<th>Run</th><th>Changes</th><th>Undo</th>" in h
            self.assertEqual(shown, k in ("", "write") or (k == "undo" and "queue-2026" in h), k)
        h = S.render_history(EV, "", files=files, cmd=lambda a: "x")
        self.assertIn(f"<summary><h2>{S.HISTORY_RUNS_ALL} <span class=mut>(1)</span></h2></summary>", h)
        self.assertNotIn("Journals and their undo", h)

    def test_undo_tab_without_fold(self):
        files = [{"journal": "plex-addedat-20261214-100000.jsonl", "path": "/nowhere/plex-addedat-20261214-100000.jsonl",
                  "rows": 2, "unknown": 0}]
        h = S.render_history([], "undo", files=files, cmd=lambda a: "x")
        self.assertIn(f"<section><h2>{S.HISTORY_RUNS_TITLE}</h2><table class='cards jtab'>", h)
        self.assertNotIn(f"<summary>{S.HISTORY_RUNS_TITLE}", h)
        self.assertIn("<a class=nw href='/backups'>Changes → Undo an apply</a>", h)

    def test_overnight_pills_and_window_in_card(self):
        import datetime
        now = datetime.datetime(2026, 12, 15, 7, 0)
        searches = [{"at": "2026-12-15T02:00:00", "result": "grabbed", "instance": "radarr", "title": "Dune",
                     "release": "Dune.2021.x265-GRP"},
                    {"at": "2026-12-15T01:00:00", "result": "searched", "instance": "radarr", "title": "Heat"}]
        night, a, b = S.overnight_events([], {}, [], now, searches)
        h = S.render_history([], "overnight", now=now, overnight=(night, a, b))
        self.assertNotIn("see the searches", h)
        self.assertIn("<span class='pill p-mut'>searched</span>", h)
        self.assertIn("<span class='pill p-run'>grabbed</span> Dune.<wbr>2021.<wbr>x265-GRP", h)
        self.assertRegex(h, r"<section class=hist><p class=mut><span class=ln>From [^<]*</span>.*?</p>(<div class='qf sortp'>.*?</div>)?<table")

    def test_empty_states_and_tab_names(self):
        self.assertEqual(S.HISTORY_EMPTY["apply"][0], "No applies yet")
        self.assertEqual(dict(S.HISTORY_KINDS)["command"], "Buttons pressed")
        self.assertEqual(S.HISTORY_EMPTY["command"][0], "No buttons pressed yet")

    def test_call_words_and_command_fold(self):
        h = S.render_history(EV, libs={})
        self.assertIn("<p class=cwords>Changed the Leaving Soon collection in Plex</p><code>PUT /library/collections"
                      "</code>", h)
        self.assertEqual(S.call_words({"call": "PATCH /odd"}), "")
        self.assertIn(f"<summary>{S.HISTORY_CMD_FOLD}</summary>", S.undo_cmd("x", "", S.HISTORY_CMD_FOLD))
        self.assertIn("<summary>Show the command</summary>", S.undo_cmd("x"))     # other pages keep theirs



class Round26Check(unittest.TestCase):
    """the round 26 check of Activity, Setup and the wizard (screens in review2/shots/activity-setup)"""

    def test_a5_kinds_bar_is_a_grid_on_a_phone(self):
        h = S.render_history(EV, "undo", files=[], cmd=lambda a: "x")
        self.assertIn("<div class='qf kinds' aria-label='Activity kinds'>", h)
        css = S.CSS
        i = css.index("div.qf.kinds{display:grid;grid-template-columns:repeat(3,minmax(0,1fr))")
        # inside a phone rule, and after the shared bar's sideways scroller so it wins
        self.assertGreater(i, css.index("div.qf,div.qf.sortp{flex-wrap:nowrap;overflow-x:auto"))
        self.assertIn("@media (max-width:760px){", css[css.rindex("\n", 0, i):i])

    def test_a12_title_link_wraps_as_text(self):
        self.assertIn("main:has(div.qf.kinds) table.cards td a.tl{display:inline;padding:0;margin:0}", S.CSS)
        self.assertIn('return _e(head + ":") + "&nbsp;" + title_link(label, lib, item, libs)', SRC_TEXT)

    def test_j7_setup_discard_comes_back_to_setup(self):
        h = S.render_setup({"checklist": [["page password", False, ""]], "pending_changes": 2})
        form = h[h.index("action='/changes/discard'"):]
        self.assertIn("name='back' value='/setup'", form[:form.index("</form>")])
        self.assertTrue(S.WIZARD_STEP_BACK_RX.match("/setup"))
        for bad in ("/setup?x=1", "/setupx", "/setup\n", "//setup"):
            self.assertIsNone(S.WIZARD_STEP_BACK_RX.match(bad), bad)

    def test_j1_phone_rows_unindented(self):
        self.assertIn("table.wapps div.wkeys>span.mut{padding-left:0}table.wapps label.waddr{display:block}", S.CSS)
        self.assertIn("table.wapps label.waddr input{width:100%;box-sizing:border-box}", S.CSS)

    def test_j5_key_name_fold_on_the_grid(self):
        self.assertIn("form>details.hmore.flat.waddmore{margin:4px 0 6px}", S.CSS)
        self.assertIn("form>details.hmore.flat.waddmore>summary,form>details.waddmore+div.btnrow"
                      "{margin-left:calc(var(--lw,220px) + 16px)}", S.CSS)
        self.assertIn("form>details.waddmore>label{display:grid;", S.CSS)

    def test_hyphenated_names_keep_together(self):
        self.assertIn("K\u2011drama", S.WIZ_LANG_YES[0])
        h = S.wiz_reach_html("sonarr-anime", "GET /api/v3/system/status: HTTP 500 Internal Server Error")
        self.assertIn("<span class=nw>sonarr-anime</span>", h)
        self.assertNotIn("=<span", h)                                     # never inside an attribute
        self.assertEqual(S.nw_name("<a href='/x#lib-a-b'>a-b</a> a-bc", "a-b"),
                         "<a href='/x#lib-a-b'><span class=nw>a-b</span></a> a-bc")
        self.assertIn("at once.<br><span class=nw>How to set them up:</span>", str(S.HISTORY_EMPTY["webhook"][1]))

    def test_setup_table_columns_and_next_edge(self):
        css = S.CSS
        self.assertIn("table.setupt :is(th,td):first-child{width:7.5em}", css)
        self.assertIn("table.setupt tr.cur>td:first-child{box-shadow:inset 3px 0 0 var(--warn)}", css)
        self.assertIn("table.setupt tr.cur{border-left:3px solid var(--warn)}", css)

    def test_review_says_why_step_2_is_amber(self):
        cfg = static_cfg()
        d = S.wizard_draft_from_config(cfg)
        c = W.ctx(cfg, reach={"radarr": "HTTP 401 Unauthorized", "sonarr": "connection refused"})
        h = S._wiz_review(d, c)
        self.assertIn("Step 2 still needs you: 2 libraries couldn&#x27;t be read at the last Apps check. "
                      "<a href='/wizard?step=2'>‹ Back to step 2</a>", h)
        self.assertNotIn("Step 2 still needs you", S._wiz_review(d, W.ctx(cfg)))

    def test_import_results_are_pills_and_break_at_dots(self):
        import datetime
        now = datetime.datetime(2026, 12, 15, 7, 0)
        ups = [{"date": "2026-12-15T02:00:00", "change": "up", "instance": "radarr", "title": "Arrival",
                "release": "Arrival.2016.BluRay"},
               {"date": "2026-12-15T03:00:00", "instance": "sonarr", "title": "Slow Horses", "release": "SH.S04"}]
        night, a, b = S.overnight_events([], {}, ups, now)
        h = S.render_history([], "overnight", now=now, overnight=(night, a, b))
        # live re-check system-15: the release under the title (breaking at its dots), the Result its pill alone
        self.assertIn("<div class='mut hchg'>Arrival.<wbr>2016.<wbr>BluRay</div>", h)
        self.assertIn("<span class='pill p-ok'>upgraded</span></div></td>", h)
        self.assertIn("<div class='mut hchg'>SH.<wbr>S04</div>", h)
        self.assertIn("<span class='pill p-mut'>imported</span></div></td>", h)

    def test_j11_not_now_is_a_link_and_not_on_a_done_review(self):
        self.assertIn("button.wquiet{background:none;border:0;padding:2px 0;color:var(--link);", S.CSS)
        done = S._wiz_page(7, S.post_form(S.WIZARD_POST, {"step": 7, "go": "dismiss", "to": "setup"},
                                          "Done: back to Setup", "pri"))
        self.assertNotIn("Not now: finish later from Setup", done)
        self.assertIn("Not now: finish later from Setup", S._wiz_page(7, "<p>Save…</p>"))
        self.assertIn("Not now: finish later from Setup", S._wiz_page(3, "<p>x</p>"))

    def test_small_wording(self):
        self.assertNotIn("This applies to", S.WIZ_LANG_YES[2])
        self.assertNotIn("turned on on its own", S.SRC if hasattr(S, "SRC") else SRC_TEXT)
        self.assertIn("turned on from its own page", SRC_TEXT)
        self.assertIn("the list goes on Settings → Rules → Queue cleaning rules, or press No private trackers.", SRC_TEXT)
        self.assertIn(".wizcol fieldset>details.hfold>summary{color:var(--link)", S.CSS)
        self.assertIn("form.wform label>input[name^='ptext~']{margin-left:8px}", S.CSS)


SRC_TEXT = _testenv.service_source()


if __name__ == "__main__":
    unittest.main()
