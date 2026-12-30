"""Round-2 review, batch 7: Changes, Profiles, What if, TRaSH and Templates, Settings, Setup, the wizard
and Login. Made-up names only. Run from the tool folder: python3 -m unittest discover -s tests -v"""
import os, re, sys, unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, ROOT)
sys.path.insert(0, HERE)
import _testenv  # noqa: E402,F401  each test starts clean (tests/_testenv.py)
import service as S  # noqa: E402


def changes_cs(**kw):
    cs = {"edits": [], "describe": [], "files": [], "plan": {}, "apply": {}, "apply_command": None,
          "tiers_source": "image", "tiers_diff": None, "sweep_running": False}
    cs.update(kw)
    return cs


CHOICES = {"decisions": ["require_x264_text"], "libraries": {"radarr": ["prof"]}, "tiers": ["prof", "t1"]}
PLAN_LIB = {"instance": "radarr", "changes": 2, "text": "x",
            "summary": {"created": 0, "adopted": 0, "updated": 1, "deleted": 0, "profiles": 1, "moves": 0, "other": 0},
            "rows": [("Format x264 Tier 2", "update its conditions"), ("Quality profile HD", "score 800")]}


class ChangesInWords(unittest.TestCase):
    def test_staged_lines_read_as_sentences(self):
        self.assertEqual(S.describe_edit({"kind": "score", "instance": "radarr", "key": "legacy264lo", "value": 800}),
                         "radarr: set Legacy import x264 (low bitrate, LEGACY264LO) to 800")
        self.assertEqual(S.describe_edit({"kind": "decision", "key": "require_x264_text", "enabled": True}),
                         "Turn on: Require x264 in the name")

    def test_staged_list_count_links_and_inline_remove(self):
        edits = [{"kind": "move", "group": "PixelForge", "tier": "t1"},
                 {"kind": "score", "instance": "radarr", "key": "prof", "value": 900}]
        html = S.render_changes(changes_cs(edits=edits, describe=[S.describe_edit(e) for e in edits]), CHOICES)
        self.assertIn("<span class=sr>1. </span>Staged changes <span class=mut>(2)</span>", html)
        self.assertIn("<ul class=staged>", html)
        self.assertIn("/what-if?group=PixelForge&amp;tier=t1", html)           # what the move does
        self.assertIn("An x264 rank scores only x264 releases", html)          # the codec caveat on Changes too
        self.assertIn(f"/ladder?lib=radarr#{S.ladder_row_id('prof')}'>Ladder →", html)   # 1.1.2 (S12-O7)
        self.assertIn("<button class='small'>Unstage</button>", html)

    def test_decision_help_lists_only_the_offered_rules(self):
        html = S.decision_help(["require_x264_text"])
        self.assertIn("Require x264 in the name", html)
        self.assertNotIn("Delete formats this tool didn't build", html)

    def test_plan_counts_on_each_fold_no_zero_table(self):
        pl = {"at": "2026-12-09T10:00:00", "rc": 0, "edits": []}
        html = S.render_changes(changes_cs(plan=pl, plan_details={"libraries": [PLAN_LIB]}), CHOICES)
        self.assertIn("<b>radarr</b> · 1 format updated, 1 profile changed</summary>", html)
        self.assertIn("<details class=planlib><summary>", html)                 # folded: the summary says it
        self.assertNotIn("formats adopted (renamed)", html)                     # the table of zeros is gone
        self.assertIn("<section id=plan class='step st-done'><!--nofold-->", html)

    def test_running_plan_dims_the_previous_and_hides_the_old_command(self):
        pl = {"at": "2026-12-09T10:00:00", "rc": 0, "edits": [], "running": True}
        html = S.render_changes(changes_cs(plan=pl, plan_details={"libraries": [PLAN_LIB]},
                                           apply_command="arrtool apply old-plan.json"), CHOICES)
        self.assertIn("<details class='old prevplan'><summary class=mut>From the previous plan (", html)
        self.assertIn("Previous plan", html)
        self.assertIn("Apply waits for the plan that's running now", html)
        self.assertNotIn("old-plan.json", html)                                # never the old plan's command

    def test_out_of_date_said_once_with_its_button(self):
        pl = {"at": "2026-12-09T10:00:00", "rc": 0, "edits": [], "stale": True}
        edits = [{"kind": "move", "group": "PixelForge", "tier": "t1"}]
        html = S.render_changes(changes_cs(plan=pl, edits=edits, describe=["move"], plan_details={"libraries": []},
                                           apply_command="arrtool apply p.json"), CHOICES)
        self.assertEqual(html.count("Plan is out of date:"), 1)
        # live review core-8: the plan's line says "(now out of date)", the one Run plan again is the stepper card's
        self.assertIn("<span class=warn>(now out of date)</span>", html)
        self.assertEqual(html.count(">Run plan again</button>"), 1)

    def test_estimate_lanes_in_words(self):
        sim = {"files_at": "2026-12-09T09:06:00", "instances": {"radarr": {
            "mix": [], "lanes": {"x264": {"files": 3, "size_gb": 9, "est_saved_gb": 4}, "missing": {"files": None}}}}}
        html = S.render_simulate(sim)
        self.assertIn("x264 files that would upgrade to x265", html)
        self.assertIn("Not estimated: missing files", html)
        self.assertNotIn("2026-12-09T09:06:00", html)

    def test_summary_says_libraries(self):
        self.assertEqual(S.summary_text("5 change(s) planned across 3 instances"),
                         S.summary_text("5 change(s) planned across 3 libraries"))
        self.assertIn("1 library", S.summary_text("1 change planned across 1 instance"))

    def test_apply_confirm_counts_in_words_and_backups_link(self):
        html = S.apply_confirm_text({"plan": "2026-12-09T10:00:00"}, {"libraries": [PLAN_LIB]}, {})
        self.assertIn("<b>radarr</b>: 1 format updated, 1 profile changed", html)
        self.assertNotIn("<table><tr><th>library</th>", html)
        self.assertIn("<a href='/backups'>", html)


PROF_LIB = {"instance": "radarr", "app": "radarr", "mode": "tiered", "protected": False,
            "live": {"quality": [{"name": "HD", "cutoff": "Bluray-1080p", "upgrades": True,
                                  "allowed": [["Bluray-1080p"], ["WEB 1080p", ["WEBDL-1080p", "WEBRip-1080p"]]],
                                  "min_score": 0, "until_score": 5600, "min_upgrade": 100}],
                     "delay": [{"tags": [], "torrent_delay": 120, "usenet_delay": 0, "order": 1}]},
            "want": {"delay_profiles": [{"tags": [], "torrent_delay": 60}]}}
QUIET_LIB = {"instance": "radarr-4k", "app": "radarr", "mode": "protect", "protected": True,
             "live": {"quality": [{"name": "UHD", "allowed": []}]}, "want": {}}


class ProfilesMarkDifferences(unittest.TestCase):
    def test_config_not_arr_is_marked_and_counted(self):
        html = S.render_profiles({"libraries": [PROF_LIB, QUIET_LIB]})
        self.assertIn("<td class=chg>60 min <span class='pill p-warn'>after Apply</span></td>", html)
        self.assertIn("1 setting differs: the next Apply sets it", html)
        self.assertIn("<a class='chip on' href='/profiles?lib=radarr#lib-radarr' aria-current=page>radarr "
                      "<span class='pill p-warn'>1 setting</span></a>", html)
        self.assertIn("href='#lib-radarr-cmp'", html)                           # Managed column links the table
        self.assertEqual(S.profile_differs(PROF_LIB), 1)

    def test_three_score_columns_and_commas(self):
        html = S.render_profiles({"libraries": [PROF_LIB]})
        # each header links to Help's entry; the arr's own setting name is the link's hover text
        self.assertIn("<th class=num><a class=gl href='/help#min-score' title='Minimum Custom Format Score'>Min score"
                      "</a></th>", html)
        self.assertIn(">Upgrade until score</a></th><th class=num><a class=gl href='/help#min-score' "
                      "title='Minimum Custom Format Score Increment'>Min upgrade step</a></th>", html)
        self.assertIn("class=num><div class=v>5,600</div>", html)                 # cards on phones: data-label
        self.assertIn("data-label='Quality cutoff' class=q><div class=v>Bluray-1080p</div>", html)

    def test_library_that_manages_nothing_folds(self):
        html = S.render_profiles({"libraries": [PROF_LIB, QUIET_LIB]})
        # 1.1.2 (F6-8): a library not picked is one line under Other libraries
        self.assertNotIn("id='lib-radarr-4k'", html)
        self.assertIn("<li><a href='/profiles?lib=radarr-4k'>radarr-4k</a>", html)
        html = S.render_profiles({"libraries": [PROF_LIB, QUIET_LIB], "lib": "radarr-4k"})
        sec = html.split("id='lib-radarr-4k'", 1)[1]
        self.assertTrue(sec.startswith(" class=fold><details open><summary><h2>"))      # picked: open
        self.assertIn("1 quality profile, nothing managed", sec.split("</summary>", 1)[0])

    def test_datalist_of_live_qualities_and_plain_intro(self):
        forms = S.profile_forms(PROF_LIB)
        self.assertIn("<datalist id='q-radarr'><option value='Bluray-1080p'><option value='WEB 1080p'></datalist>",
                      forms)
        self.assertIn("<input name=cutoff maxlength=80 list='q-radarr'>", forms)
        self.assertNotIn("docs/profiles.md", S.PROFILE_STAGE_NOTE)
        self.assertNotIn("instances.json", S.PROFILE_STAGE_NOTE)

    def test_checkbox_keeps_its_own_width(self):
        self.assertIn("form.frow .ctl :is(input:not([type=checkbox]):not([type=radio]),select){width:200px}", S.CSS)
        self.assertIn("form.frow .ctl select{width:auto;min-width:200px;max-width:100%}", S.CSS)


def wi_row(title, season, name, sf=3800, st=2300):
    return {"title": title, "season": season, "name": name, "score_from": sf, "score_to": st,
            "from": "x265 Fjordrip", "to": "x265 Tier 7"}


class WhatIfAnswers(unittest.TestCase):
    def result(self, files, grabs_at=None, unused=True):
        inst = {"sonarr": {"counts": {"files_up": 0, "files_down": len(files), "files_checked": len(files),
                                      "grabs_up": 0, "grabs_down": 0, "grabs_checked": 0},
                           "files": files, "grabs": []}}
        if unused:
            inst["radarr"] = {"counts": {"files_up": 0, "files_down": 0, "files_checked": 0, "grabs_up": 0,
                                         "grabs_down": 0, "grabs_checked": 0}, "files": [], "grabs": []}
        return {"moves": [{"group": "Fjordrip", "now": ["prof"]}], "notes": [], "instances": inst,
                "files_at": "2026-12-09T04:00:00", "grabs_at": grabs_at}

    def test_keeps_its_tabs_and_names_tiers(self):
        html = S.render_whatif(self.result([]), ["prof", "t1"], "Fjordrip", "t1")
        self.assertIn("<h1>What if Fjordrip moved to x264 Tier 1</h1>", html)
        self.assertIn("A dry run: what would move", html)                    # its About, filed under What if
        self.assertIn("is now in: " + S.tier_word("prof"), html)
        self.assertNotIn("is now in: prof<", html)

    def test_episodes_group_and_zero_libraries_are_one_line(self):
        files = [wi_row("Fjord Show", 2, f"Fjord.Show.S02E{i:02d}.1080p.x265-Fjordrip") for i in range(1, 14)]
        html = S.render_whatif(self.result(files), ["prof", "t1"], "Fjordrip", "t1")
        self.assertEqual(html.count("Fjord Show S02<details class=names><summary>13 episodes</summary>"), 1)
        self.assertIn("Not used in radarr.", html)
        self.assertNotIn("<h2>radarr</h2>", html)

    def test_stage_after_the_evidence_and_grabs_button(self):
        files = [wi_row("Fjord Show", 1, "Fjord.Show.S01E01.x265-Fjordrip")]
        html = S.render_whatif(self.result(files), ["prof", "t1"], "Fjordrip", "t1")
        self.assertGreater(html.rindex("Stage this move"), html.index("Files on disk"))   # ranks-12: the button; a link also tops the page
        self.assertIn("Read recent grabs", html)
        # files are x265 and the rank is x264: the note counts files too
        many = [wi_row("Fjord Show", 1, f"Fjord.Show.S01E{i:02d}.x265-Fjordrip") for i in range(1, 5)]
        self.assertIn("Most of this group's files and recent grabs are x265",
                      S.render_whatif(self.result(many), ["prof", "t1"], "Fjordrip", "t1"))

    def test_nothing_uses_the_group(self):
        r = self.result([])
        r["instances"].pop("sonarr")
        html = S.render_whatif(r, ["prof", "t1"], "Fjordrip", "t1")
        self.assertIn("Nothing in your libraries uses this group yet", html)
        self.assertNotIn("Stage this move</button>", html.split("Nothing in your libraries")[0])


class LadderAndTrash(unittest.TestCase):
    def test_trash_in_words_with_a_next_step_and_folds(self):
        rep = {"at": "2026-12-09T03:00:00", "rows": [
            {"kind": "conflict", "group": "Fjordrip", "trash": ["lq"], "ours": ["prof"]},
            {"kind": "regex_changed", "group": "Sitcomz", "trash": ["x"]},
            {"kind": "new_lq", "group": "Grainy", "trash": ["lq"], "new": True}]}
        html = S.render_guides(rep, None)
        self.assertNotIn("2026-12-09T03:00:00", html)
        self.assertNotIn(">LQ ", html)
        self.assertIn("Open What if →", html)                                    # a kind with no Stage still has a step
        self.assertIn("Nothing to do.", html)
        self.assertIn("<section class='fold' id='t-conflict'><details open>", html)   # the first opens
        self.assertIn("<section class='fold' id='t-new_lq'><details>", html)          # the rest fold, counted


def sched_view(**kw):
    v = {"jobs": {"verify": {"at": "03:30"}, "audit": {"at": "04:00"}, "plex-check": {"at": "05:00"},
                  "repair-imports": {"enabled": False, "at": "02:00"}, "mover-pause": {"every_hours": 0.25},
                  "trash-watch": {"at": "06:00"}},
         "blocks": {"qbit": {}}, "verify_ok": True}
    v.update(kw)
    return v


class ShortSentences(unittest.TestCase):
    def test_the_long_ones_are_short_now(self):
        """1.3.0 (U6-8): four sentences nobody could follow"""
        low = S.rule_switch_confirm_text("sub_audit.low_score_real_groups", "on", {})
        risk = re.search(r"<p class=dlg-risk><b>.*?</b> (.*?)</p>", low, re.S)
        keep = S.act_confirm_text({"do": "queue-keep", "title": "Heat", "instance": "radarr"})
        texts = {"risk": risk.group(1) if risk else re.search(r"The new copy may.*?second\.", low).group(0),
                 "slow": S.QC_CATEGORY_HINT["slow"], "upgrades": S.PAGE_INTRO["Upgrades"][1],
                 "keep": ". ".join(str(getattr(keep, "slots", {}).get(k)) for k in ("does", "keeps", "undo"))}
        for k, t in texts.items():
            for x in re.split(r"[.:?] ", t):
                self.assertLessEqual(len(x.split()), 26, (k, x))
        self.assertIn("For torrents only.", texts["keep"])
        self.assertIn("None needed; Radarr/Sonarr may grab it again.", texts["keep"])


class ScheduleFolds(unittest.TestCase):
    def test_jobs_fold_by_kind_with_on_counts(self):
        html = S.render_config_tab("schedule", sched_view(), True)
        self.assertIn("<details class=sched><summary><b>Core checks</b> <span class='mut scnt' data-count-on='2' data-count-jobs='2'>2 of 2 on", html)  # all fold
        self.assertIn("<b>Writers: they change things</b>", html)
        self.assertIn("<details class=sched><summary><b>Library reports</b>", html)
        # Plex isn't set up: its jobs wait in their own fold with the way to set it up
        needs = html.split("Needs an app first", 1)[1]
        self.assertIn("id='job-plex-check'", needs)
        self.assertIn("/settings?tab=integrations&amp;open=plex#int-plex", needs)
        self.assertIn("<div class=saverow><button>Save schedule…</button></div>", html)

    def test_backup_job_names_say_whose(self):
        """the two arr backups name what they keep; the General section is Config backups; ids stay"""
        self.assertEqual(S.job_label("backup")[0], "Format and profile backup")
        self.assertIn("for Undo an apply", S.job_label("backup")[1])
        self.assertEqual(S.job_label("arr-settings")[0], "Radarr and Sonarr settings snapshot")
        self.assertIn("backup", S.JOB_ORDER)
        self.assertIn("arr-settings", S.JOB_ORDER)
        self.assertIn("<h2>Config backups</h2>", S.render_config_backups([]))
        src = _testenv.service_source()
        for old in ("Settings backup", "Arr settings snapshot", "Optimizearr config backups"):
            self.assertNotIn(old, src)

    def test_qbit_writers_sit_under_downloads(self):
        """the qBittorrent taggers and category mover are download jobs (report only until their apply is on)"""
        for n in ("qbit-tag", "qbit-signals", "qbit-category"):
            self.assertEqual(S.schedule_group(n), "Downloads", n)
            self.assertIn("Only reads until you tick its box on Settings → Schedule", S.job_label(n)[1], n)
        self.assertNotIn("qbit_manage", S.job_label("qbit-tag")[1])

    def test_two_jobs_that_belong_together_are_one_entry(self):
        """1.3.0 (I6-7): the date snapshot sits with the date fix it is for, the two tag jobs together; every job keeps its own
        tick, time and address, and the folds count both"""
        v = sched_view(blocks={"qbit": {}, "plex": {}})
        v["jobs"] = {n: {"enabled": True, "every_hours": 6} for n in (
            "plex-check", "plex-snapshot", "plex-addedat", "qbit-tag", "qbit-signals")}
        h = S.render_config_tab("schedule", v, True)
        folds = {re.search(r"<summary><b>(.*?)</b>", x).group(1): x for x in h.split("<details class=sched")[1:]}
        writers = next(x for k, x in folds.items() if k.startswith("Writers"))
        self.assertEqual(re.findall(r"<tr id='job-(\S+?)' class=(pair\d)>", writers), [("plex-snapshot", "pair1"), ("plex-addedat", "pair2")])
        self.assertIn("<div class=pairhd>Keep the original date added in Plex</div>", writers)
        self.assertEqual(re.findall(r"<tr id='job-(\S+?)' class=pair", folds["Downloads"]), ["qbit-tag", "qbit-signals"])
        self.assertIn("<div class=pairhd>Tag torrents</div>", folds["Downloads"])
        for n in v["jobs"]:
            self.assertEqual(h.count(f"id='job-{n}'"), 1, n)
            self.assertEqual(h.count(f"name='en_{n}'"), 1, n)
            self.assertEqual(h.count(f"name='every_{n}'"), 1, n)
        self.assertIn("1 can change your apps", writers)                       # the snapshot only reads
        self.assertIn(", and Plex dates snapshot (Writers). Nothing", folds["Media server"])     # Run these now still runs it
        for a, (b, _name, _w) in S.SCHEDULE_PAIRS.items():
            self.assertEqual(S.JOB_ORDER.index(b), S.JOB_ORDER.index(a) + 1)
        del v["jobs"]["plex-addedat"]                                          # alone: an entry of its own, in its own fold
        self.assertNotIn("Keep the original date added in Plex", S.render_config_tab("schedule", v, True))

    def test_a_time_of_your_own_names_the_default(self):
        """1.3.0 (X4-2)"""
        v = sched_view()
        v["jobs"] = {"audit": {"at": "02:00"}, "verify": {"at": "03:30"}, "hdr-audit": {"every_hours": 6}}
        h = S.render_config_tab("schedule", v, True)
        self.assertEqual(re.findall(r"<div class=mut>(default: .*?)</div>", h), ["default: daily at 04:00", "default: every Sun at 06:00"])

    def test_under_an_hour_reads_in_minutes(self):
        self.assertIn("(15 min)", S.every_minutes(0.25))
        self.assertEqual(S.every_minutes(6), "")
        # 1.0.7: under an hour, the field itself is in minutes
        h = S.render_config_tab("schedule", sched_view(), True)
        self.assertRegex(h, r"name='every_[a-z-]+' min=0.25 step=any class=w5 value='15'")
        self.assertIn("<option value=minutes selected>minutes</option>", h)

    def test_staged_edits_lock_the_fields_and_say_why(self):
        html = S.render_config_tab("schedule", sched_view(staged=True), True)
        self.assertIn("<fieldset disabled class=locked>", html)
        self.assertIn("<span class='mut why'>Off: Changes holds a staged edit of the same setting (see above)</span>", html)
        self.assertIn("</fieldset></form>", html)
        # General holds Config backups now, and a save button: the banner
        self.assertIn("staged-save", S.render_config_tab("general", {"staged": True, "backup_rows": []}, True))

    def test_unchosen_timing_dims(self):
        self.assertIn("td.when label:has(>input[type=radio]:not(:checked)){opacity:.45}", S.CSS)


class NotificationsTab(unittest.TestCase):
    def test_where_alerts_go_first_short_labels_and_one_line_when_empty(self):
        html = S.render_config_tab("notifications", {"notify": {}}, True)
        self.assertLess(html.index("<h2>Notification targets</h2>"), html.index("<h2>When and how</h2>"))
        self.assertIn("<label class=f-token data-types='ntfy gotify pushover telegram'>Name for its token <input "
                      "name=token_env", html)      # 1.0.6 R3: in Advanced
        self.assertIn("No notifications sent yet.", html)
        self.assertIn("<h2>Muted alerts</h2>", html)           # 5.F7: shown with an empty log too

    def test_each_type_shows_only_its_fields(self):
        self.assertIn("form.addtarget:has(option[value=pushover]:checked) label.f-url{display:none!important}", S.CSS)
        self.assertIn("form.addtarget:has(option[value=ntfy]:checked) label.f-chat{display:none!important}", S.CSS)
        self.assertNotIn("form.addtarget:has(option[value=telegram]:checked) label.f-chat{", S.CSS)
        self.assertIn("@supports selector(:has(*)){", S.CSS)                   # older browsers: every field shows


class IntegrationCards(unittest.TestCase):
    def test_queue_rules_show_their_defaults_and_where_removals_turn_on(self):
        html = S._integration_card("queue_clean", None, None, None)
        # 1.0.5 (owner's call): the default is the field's gray placeholder, said once
        self.assertIn("name='strikes' value='' size=20 type=number min=1 max=50 placeholder='3 (default)'>", html)
        self.assertNotIn("Blank: 3 (the default).", html)
        self.assertIn("<option value=default selected>default (on)</option>", html)    # remove_from_client
        self.assertIn("Removals stay off until you turn them on", html)
        self.assertIn("#job-queue-clean", html)

    def test_qbit_says_which_fields_and_shows_examples(self):
        html = S._integration_card("qbit", None, None, None)
        self.assertIn("Either an API key (qBittorrent 5.2 and later) or a user name and password", html)
        self.assertIn("e.g. http://192.168.1.10:8080", html)              # examples under the field (6.2)
        self.assertIn("e.g. /downloads = /mnt/user/downloads", html)
        # no gray example; only the number field's default (1.0.5)
        self.assertEqual(re.findall(r"placeholder='([^']*)'", html), ["20 (default)"])

    def test_seen_indexers_are_tick_boxes_merged_on_save(self):
        mutate, what = S.integration_mutation({"block": "queue_clean", "keep_in_client_indexers": "Fjordtrack",
                                               "keep_in_client_indexers~0": "Grainytrack (Prowlarr)"}, {})
        cfg = {}
        mutate(cfg)
        self.assertEqual(cfg["queue_clean"]["keep_in_client_indexers"], ["Fjordtrack", "Grainytrack (Prowlarr)"])

    def test_leaving_soon_card_says_what_it_holds(self):
        self.assertIn("The collection's name, the grace period", S.INTEGRATION_WHAT["leaving_soon"])


class LibrariesTab(unittest.TestCase):
    def view(self, **kw):
        v = {"instances": {"radarr": "http://192.168.1.10:7878", "films-4k": "http://192.168.1.10:7879"},
             "modes": {"radarr": {"mode": "tiered", "ladder": "standard", "app": "radarr", "score_profiles": []},
                       "films-4k": {"mode": "protect", "app": "radarr", "score_profiles": []}},
             "ladders": ["standard", "tv"], "static": True, "live_profiles": {}}
        v.update(kw)
        return v

    def test_short_modes_other_ladder_marked_and_no_profile_warning(self):
        html = S.render_config_tab("libraries", self.view(), True)
        self.assertNotIn("value='tiered:tv'", html)            # the other app's ladder isn't offered unless in use
        self.assertNotIn("(other)", html)
        self.assertIn("<option value='addon:uhd'>Managed (4K)</option>", html)          # films-4k: 4K by name
        self.assertIn("disabled>Managed (1080p only, not for 4K)", html)
        self.assertIn("no profile: nothing scored", html)
        self.assertIn("<th>Library</th>", html)
        # the app under every name (one shape per row, the same as the wizard's step 3)
        self.assertIn("<b>films-4k</b><div class=mut>Radarr</div>", html)
        self.assertIn("<b>radarr</b><div class=mut>Radarr</div>", html)
        self.assertIn("table.libs td :is(select,input:not([type=checkbox]):not([type=radio])){max-width:100%}", S.CSS)

    def test_remove_is_a_table_and_examples_agree(self):
        html = S.render_instance_forms(self.view())
        self.assertIn("<table class=rmlib><tr id='rmlib-radarr'><td><b>radarr</b>", html)
        self.assertIn("<span class=fhelp>e.g. radarr-4k</span>", html)     # an example is a line, not a placeholder
        self.assertIn("radarr-4k: RADARR_4K_API_KEY", html)


class KeysAndWebhooks(unittest.TestCase):
    def test_no_password_shows_only_the_way_to_set_one(self):
        html = S.render_settings([{"env": "FJORD_API_KEY", "labels": ["fjord"], "urls": [], "state": "missing"}],
                                 None, tab="keys", hooks=[])
        self.assertIn("set a password on", html)
        self.assertNotIn("<h2>Keys</h2>", html)
        self.assertNotIn("<h2>Webhooks</h2>", html)

    def test_key_form_flexes_and_create_waits_for_the_source(self):
        hooks = [{"source": "tautulli", "label": "Tautulli", "set": False, "ready": False, "count": 0},
                 {"source": "radarr", "label": "Radarr", "set": False, "ready": True, "count": 0}]
        html = S.render_webhooks(hooks, "password")
        # C22 (1.0.8): no grayed Create that looks like the live one: the step that comes first, as a link
        # live review (system-19): a source not set up has no row, only its step under the table
        self.assertIn("These can send one once they are set up: <a class='whneed nw' "
                      "href='/settings?tab=integrations&amp;open=tautulli#int-tautulli'>Set up Tautulli →</a>", html)
        self.assertNotIn("<tr><td>Tautulli</td>", html)
        self.assertEqual(html.count("<button disabled"), 0)
        self.assertEqual(html.count(">Create</button>"), 1)
        self.assertNotIn("docs/integrations.md", html)
        self.assertIn("form.keyform{display:inline-flex", S.CSS)
        rows = [{"env": "FJORD_API_KEY", "labels": ["fjord"], "urls": ["http://x:1"], "state": "saved",
                 "saved": "2026-12-01T10:00:00Z"}]
        html = S.render_settings(rows, "password", tab="keys", hooks=[])
        self.assertIn("<form class='inline keyform' method=post action='/settings/key'>", html)
        self.assertIn("<time title='", html)


class SettingsDaily(unittest.TestCase):
    def test_wizard_offer_only_while_seeded_and_phone_tabs_scroll(self):
        plain = S.render_settings([], "password", tab="libraries", view={"seeded": False})
        seeded = S.render_settings([], "password", tab="libraries", view={"seeded": True})
        self.assertNotIn("Run the setup wizard", plain)
        self.assertIn("Run the setup wizard", seeded)
        # on a phone the tabs are one scrolling rail with the current tab moved first (1.0.6 R6), not a wrap
        self.assertNotIn("div.hub[aria-label='Settings pages']{flex-wrap:wrap}", S.CSS)


class SetupPage(unittest.TestCase):
    CL = [["page password", True, ""], ["config edited", True, ""], ["fleet job ran", True, ""],
          ["every library reachable", False, "waits for the Apps check"], ["first audit done", False, "runs at 04:00"],
          ["guards working", True, "static"], ["private trackers", True, ""], ["sweep enabled", False, ""]]

    def test_private_trackers_does_not_wait_and_x264_names_the_flow(self):
        """the private-trackers answer has its buttons while an earlier step is open; step 8's action names
        the whole flow"""
        cl = [["page password", True, ""], ["config edited", True, ""], ["naming fixed", False, ""],
              ["x264 text required", False, ""], ["private trackers", False, ""], ["sweep enabled", False, ""]]
        html = S.render_setup({"checklist": cl, "setup_na": {}, "jobs": {}})
        row = html.split("Private trackers?", 1)[1].split("</tr>", 1)[0]
        self.assertIn("Yes: list private trackers →", row)       # review 8 (11): Queue's words
        self.assertIn("No private trackers", row)
        self.assertNotIn("after step", row)
        sweep = html.split("Turn on the upgrade search", 1)[1].split("</tr>", 1)[0]
        self.assertIn("after the next step", sweep)                                  # the others still wait
        self.assertIn(">Stage it on Changes →</a>", S.setup_action("x264 text required", {}))

    def test_only_the_next_step_acts_and_done_rows_fold(self):
        st = {"checklist": self.CL, "setup_na": {"guards working": "fixed addresses", "private trackers": "no client"},
              "jobs": {}}
        html = S.render_setup(st)
        self.assertIn("3 of 6 steps done.</span> <span class=ln>Next: ", html)
        self.assertIn("2 more steps are not needed here (not in the 6).", html)                # not needed isn't counted
        self.assertIn("<span class='pill p-mut'>not needed here</span>", html)
        self.assertIn("<span class=mut>after the next step</span>", html)
        self.assertEqual(html.count("class=cur"), 1)
        self.assertNotIn("runs at 04:00", html)                               # hints only on the next step
        self.assertIn("<h2>Done (3)</h2>", html)               # the same counts as the gauge
        self.assertIn("<h2>Not needed here (2)</h2>", html)
        done = html.split("st-done", 1)[1].split("</tr>", 1)[0]       # 3.F41: the title is the one link
        self.assertEqual(done.count("<a "), 1)
        self.assertNotIn("Open →", done)
        self.assertNotIn("Start with the wizard", html)

    def test_wizard_leads_early_and_sweep_before_x264_warns(self):
        st = {"checklist": [["page password", False, ""], ["sweep enabled", True, ""],
                            ["x264 text required", False, ""]], "jobs": {}}
        html = S.render_setup(st)
        self.assertIn("Start with the wizard", html)
        self.assertIn("The upgrade search is on before the x264 step is done", html)   # only the open step
        self.assertNotIn("naming", html.split("class=warn", 1)[1].split("</section>", 1)[0])

    def test_apps_check_comes_before_connect(self):
        src = _testenv.service_source()
        self.assertLess(src.index('["fleet job ran", (jobs.get("fleet")'),
                        src.index('["every library reachable", bool(inst)'))


class LoginBare(unittest.TestCase):
    def test_bare_page_has_no_chrome(self):
        html = S.page("Log in", "<section class=login>x</section>", bare=True)
        self.assertIn("<body class=bare>", html)
        self.assertNotIn("<header class=top>", html)
        self.assertNotIn("<footer>", html)
        self.assertTrue(html.endswith("</body></html>"))
        self.assertIn("body.bare{padding-left:0}", S.CSS)

    def test_login_has_a_hidden_user_name_for_password_managers(self):
        src = _testenv.service_source()
        self.assertIn("<input type=text name=username value=owner autocomplete=username hidden", src)


class WizardSteps(unittest.TestCase):
    CFG = {"instances": {"films": {"app": "radarr", "mode": "tiered", "ladder": "standard"},
                         "shows-anime": {"app": "sonarr", "mode": "tiered", "ladder": "tv"},
                         "films-4k": {"app": "radarr", "mode": "protect"}},
           "ladders": {"standard": {}, "tv": {}}}

    def ctx(self, **kw):
        c = {"auth": "password", "cfg": self.CFG}
        c.update(kw)
        return c

    def test_step_bar_links_reached_steps_only(self):
        html = S._wiz_progress(3)
        self.assertIn("<a href='/wizard?step=2'>", html)
        self.assertIn("<a href='/wizard?step=3'>", html)
        self.assertNotIn("/wizard?step=4", html)

    def test_profiles_skip_read_only_and_show_real_mode(self):
        html = S._wiz_profiles({"libs": {}}, self.ctx())
        self.assertIn("<summary>1 Read only library isn&#x27;t scored</summary><ul><li>films-4k</li></ul>", html)
        self.assertIn("Managed", html)
        self.assertNotIn("movie ladder", html)
        self.assertNotIn("name='pshown~films-4k'", html)

    def test_the_answer_sets_the_guards_never_the_name(self):
        forms = S.wizard_forms({"originals": "no", "libs": {}}, dict(self.CFG, instances={
            "films": {"app": "radarr", "mode": "tiered", "ladder": "standard", "features": {"language_guards": False}},
            "shows-anime": {"app": "sonarr", "mode": "tiered", "ladder": "tv"}}))
        gen = next(f for f in forms if f.get("section") == "general")
        self.assertEqual(gen.get("lg~films"), "on")
        self.assertNotIn("lgshown~shows-anime", gen)             # already on, as Mostly English asks: no change
        words = " ".join(S.wizard_words({"originals": "no", "libs": {}}, dict(self.CFG, instances={
            "shows-anime": {"app": "sonarr", "mode": "tiered", "ladder": "tv"}})))
        self.assertNotIn("shows-anime: language guards", words)

    def test_review_warns_without_profiles_and_names_the_step(self):
        html = S._wiz_review({"libs": {}, "jobs": ["backup"]}, self.ctx())
        self.assertIn("films, shows-anime are Managed but no quality profile is picked", html)
        self.assertIn("href='/wizard?step=4'", html)
        self.assertEqual(S.wizard_err_step("films: quality profile Fjord not found", {}, {}), 4)
        self.assertEqual(S.wizard_err_step("qBittorrent: an address first", {}, {}), 5)
        self.assertEqual(S.wizard_err_step("name: letters, digits", {}, {}), 2)

    def test_staged_change_said_on_step_one_and_jobs_rows_toggle(self):
        html = S._wiz_welcome(self.ctx(staged=True))
        self.assertIn("Discard staged changes…", html)
        self.assertIn("Review on Changes", html)
        html = S._wiz_jobs({"jobs": []}, self.ctx())
        self.assertIn("<label class=wchoice><input type=checkbox name='job~", html)
        last = S._wiz_page(7, "x")
        self.assertNotIn("Nothing is changed until", last)


class WizardDone(unittest.TestCase):
    def test_done_page_lists_keys_still_needed(self):
        rows = [{"env": "FJORD_API_KEY", "labels": ["fjord"], "state": "unset"},
                {"env": "GRAIN_API_KEY", "labels": ["grain"], "state": "saved"}]
        html = S.render_wizard_done({"jobs": {}}, {}, None, rows)
        self.assertIn("<h2>Keys still needed</h2>", html)
        self.assertIn("/settings?tab=keys#key-FJORD_API_KEY", html)
        self.assertNotIn("GRAIN_API_KEY", html)


class WizardStaticAddresses(unittest.TestCase):
    CFG = {"connection": {"method": "static"}, "_seeded_by": "first start",
           "instances": {"radarr": {"app": "radarr", "mode": "protect", "url": "http://radarr:7878",
                                    "api_key_env": "RADARR_API_KEY"}}}

    def ctx(self):
        return {"auth": "password", "cfg": self.CFG}

    def test_step_two_fixes_the_example_address(self):
        html = S._wiz_libraries({}, self.ctx())
        self.assertIn("name='url~radarr' value='http://radarr:7878'", html)
        self.assertIn("same as the example: check it", html)
        d = S.wizard_update(2, {"url~radarr": "http://192.168.7.20:7878"}, {}, self.ctx())
        self.assertEqual(d["libs"]["radarr"]["url"], "http://192.168.7.20:7878")
        d = S.wizard_clean({"draft": d})["draft"]
        self.assertEqual(d["libs"]["radarr"]["url"], "http://192.168.7.20:7878")
        new, forms, err = S.wizard_preview(d, self.CFG)
        self.assertIsNone(err)
        self.assertEqual(new["instances"]["radarr"]["url"], "http://192.168.7.20:7878")
        self.assertIn("radarr address: http://radarr:7878 → http://192.168.7.20:7878.", S.wizard_words(d, self.CFG))
        with self.assertRaises(ValueError):
            S.wizard_update(2, {"url~radarr": "ftp://x"}, {}, self.ctx())

    def test_step_five_takes_addresses_on_a_static_server(self):
        html = S._wiz_apps({}, self.ctx())
        self.assertIn("name='appurl~qbit'", html)
        self.assertIn("<legend>Private trackers?</legend>", html)
        d = S.wizard_update(5, {"appurl~plex": "http://192.168.7.20:32400"}, {}, self.ctx())
        self.assertEqual(d["apps"], {"plex": "http://192.168.7.20:32400"})


if __name__ == "__main__":
    unittest.main()
