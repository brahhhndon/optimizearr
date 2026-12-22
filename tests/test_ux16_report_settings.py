"""Round 16: plain-language summaries on the report pages, Settings tabs and Help. Offline; made-up names only.
Run: python3 -m unittest discover -s tests -v"""
import os, re, sys, unittest
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.dirname(HERE))
import _testenv  # noqa: E402,F401  each test starts clean (tests/_testenv.py)
import service as S  # noqa: E402
import test_apply_page as AP  # noqa: E402
import test_decisions as D  # noqa: E402
import test_settings as ST  # noqa: E402
from test_ux_changes_settings import CHOICES, changes_cs  # noqa: E402


def frow(area, what="Kxz", **kw):
    return dict({"id": f"{area}:-:{what}", "area": area, "library": None, "what": what, "detail": "",
                 "fix": "Do the thing.", "cmd": None, "link": None, "overlay": None, "ignored": False}, **kw)


def selected(html, name="tier"):
    """the value of the selected <option> of the first <select name=...> in html ('' for the blank choice). 1.1.2: a
    To fix row's rank is picked on the Ladder (the owner's decision of 2026-12-21), so a row's link there, filled in,
    stands for its picker: its tier= is the rank it starts on ('' with none)"""
    m = re.search(rf"<select name={name}[^>]*>(.*?)</select>", html, re.S)
    if not m and name == "tier":
        a = re.search(r"href='/ladder\?([^'#]*)#lmove'", html)
        assert a, "no picker"
        t = re.search(r"(?:^|&amp;)tier=([^&]*)", a.group(1))
        return t.group(1) if t else ""
    assert m, "no picker"
    sel = re.search(r"<option value='([^']*)'[^>]* selected", m.group(1))
    return sel.group(1) if sel else None


class SuggestionPicker(unittest.TestCase):
    """To fix → Suggestions: a new group's rank picker starts on the suggested rank, never on the top one"""

    def test_a_group_trash_lists_as_low_quality_starts_on_low_quality(self):
        st = S.new_group_pick("Kxz", {"suggest": None, "known": ["TRaSH: LQ"]})
        self.assertEqual(st["default"], "lq")
        html = S.fix_actions(frow("newgroups", stage=st))
        self.assertEqual(selected(html), "lq")
        # 1.1.2: the rank is picked and staged on the Ladder (the row's link fills it in there)
        self.assertIn(" on the Ladder →</a>", html)

    def test_the_watchers_own_suggestion_wins(self):
        st = S.new_group_pick("Kxz", {"suggest": "t2", "known": ["TRaSH: LQ"]})
        self.assertEqual(selected(S.fix_actions(frow("newgroups", stage=st))), "t2")

    def test_no_suggestion_starts_on_a_blank_choice_the_browser_wont_send(self):
        html = S.fix_actions(frow("newgroups", stage=S.new_group_pick("Kxz", {})))
        self.assertEqual(selected(html), "")
        self.assertIn("href='/ladder?group=Kxz#lmove'", html)          # no rank filled in: never the top one

    def test_the_suggestions_tab_says_stage_only_queues(self):
        st = S.new_group_pick("Kxz", {"known": ["TRaSH: LQ"]})
        html = S.render_fix([frow("newgroups", stage=st)], tab="suggestions")
        self.assertIn("class=lead", html)
        self.assertIn("href='/changes'", html)


class MoveAGroupPicker(D.HttpBase):
    """the Ladder's Move a release group (1.1.2: Changes links there): the rank starts on a blank choice, never the
    top rank"""
    html = AP.ApplyPage.html
    set_password = AP.ApplyPage.set_password

    def test_the_form_starts_on_a_blank_rank_the_browser_wont_send(self):
        m = {"tiers": ["prof", "qxr", "t1", "lq", "none"], "by_lib": [], "libs": ["radarr"], "group": "", "tier": "",
             "one": "", "now": "", "groups": []}
        h = S._ladder_move({"library": "radarr", "move": m})
        form = re.search(r"<form[^>]*action='/changes/move'>.*?</form>", h, re.S).group(0)
        self.assertEqual(selected(form), "")
        self.assertIn("<select name=tier required", form)

    def test_stage_refuses_a_move_with_no_rank(self):
        self.start()
        self.svc.cfg.update(ST.cfg())
        with self.assertRaises(ValueError):
            self.svc.stage({"kind": "move", "group": "ZZNEW", "tier": ""})
        self.assertFalse(self.svc.pending_edits())


class ReportLeads(unittest.TestCase):
    """each report page opens on its plain answer (p.pans): what this is, its state, the one next action"""

    def test_to_fix_problems_tab_opens_on_its_count(self):
        html = S.render_fix([frow("import", library="radarr"), frow("loops", what="B", library="radarr")], tab="problems")
        lead = re.search(r"<p class=pans>(.*?)</p>", html, re.S).group(1)
        self.assertIn("2 things", lead)

    def test_the_arrs_reason_in_words_with_its_own_text_in_small_print(self):
        self.assertIn("probably the whole movie", S.queue_reason_words("Sample (the file is 5.4 GB)", "radarr"))
        self.assertIn("matched this download by its ID",
                      S.queue_reason_words("Found matching movie via grab history, but release was matched to movie "
                                           "by ID. Manual import required.", "radarr"))
        self.assertEqual(S.queue_reason_words("Episode file already imported: S04E01", "sonarr"), "")
        html = S.render_fix([frow("queue", library="radarr", detail="plain", arr_says="Sample")], tab="problems")
        self.assertIn("class='mut arrsays'>Radarr says: Sample", html)

    def test_review_card_folds_the_red_buttons_under_other_actions(self):
        it = frow("queue", library="radarr", acts=[{"do": "queue-remove", "label": "Remove…", "instance": "radarr",
                                                "id": "1", "title": "T"}],
                  link="/queue")
        html = S.fix_actions(it, flat=True)
        self.assertIn("<details class=rvother><summary>Other actions</summary>", html)
        self.assertLess(html.index("Other actions"), html.index("Remove…"))

    def test_plex_opens_on_agree_and_date_fix_and_jobs_fold_last(self):
        d = {"configured": True, "jobs": {"plex-snapshot": {"enabled": False, "last": "2026-12-12T06:31:00"},
                                          "plex-addedat": {"enabled": False}, "plex-check": {"enabled": True}},
             "plex_check": {"at": "2026-12-12T08:31:00", "counts": {}, "instances": {}}}
        html = S.render_plex(d)
        self.assertIn("<b>Plex, Radarr and Sonarr agree</b>", html)
        self.assertIn("Date fix: <b>off</b>", html)
        self.assertLess(html.index("class=pans"), html.index("<h2>Plex check</h2>"))
        self.assertLess(html.index("<h2>Plex check</h2>"), html.index("id=jobs><details>"))
        self.assertIn("The dates snapshot ran ", html)      # the card agrees with the jobs table (H6)
        self.assertNotIn("No snapshot yet", html)

    def test_mismatches_says_how_many_and_which_libraries_it_skips(self):
        mm = {"at": "2026-12-12T00:00:00", "instances": {"radarr": {"rows": [
            {"cause": "name_lacks_group", "title": "T", "name": "n", "group": "G"}], "counts": {"name_lacks_group": 1}}}}
        html = S.render_mismatches(mm, lambda *a: [], libs={"radarr": {"app": "radarr"}, "radarr-4k": {"app": "radarr"}})
        self.assertIn("<b>1 file in 1 group scores wrong</b>", html)
        self.assertIn("not checked: radarr-4k (not in the last audit).", html)

    def test_indexers_names_the_one_to_look_at(self):
        fleet = {"prowlarr": {"indexer_health": {"rows": [
            {"name": "Orbit", "id": 3, "enable": True, "flags": ["SLOW"]}, {"name": "Fine", "id": 4, "enable": True}]}}}
        rep = {"indexers": [{"indexer": "Orbit", "success": 61, "priority": 20, "suggest": 30}]}
        lead = S.indexers_lead(rep, fleet)
        self.assertIn("1 indexer needs a look", lead)
        self.assertIn("only 61% of its grabs import", lead)
        self.assertIn("20 → 30", lead)
        self.assertIn("The 1 indexer works normally", S.indexers_lead(rep, {"prowlarr": {"indexer_health": {
            "rows": [{"name": "Fine", "enable": True}]}}}))

    def test_whatif_leads_with_its_verdict_and_names_lists_in_words(self):
        r = {"files_at": "x", "grabs_at": None, "instances": {"radarr": {"counts": {"files_down": 4}}}}
        self.assertIn("score lower", S.whatif_lead(r, "CtrlHD", "sev"))
        self.assertEqual(S.whatif_pos_word("x264 list br1"), "x264 Tier 1")
        self.assertEqual(S.whatif_pos_word("x264 list sonarr_web2"), "x264 Tier 2 (WEB)")

    def test_ladder_says_how_to_read_it(self):
        d = {"rows": [{"groups": ["A", "B"]}, {"groups": ["A"]}]}
        lead = S.tiers_lead(d, "radarr", ["Efficient"])
        self.assertIn("Higher rows win: radarr prefers files from the ranks near the top.", lead)
        self.assertIn("1 group is on more than one rank (A)", " ".join(S.tiers_notes(d, ["Efficient"])))

    def test_profiles_lead_lists_what_apply_changes(self):
        lb = {"instance": "radarr", "app": "radarr", "live": {"delay": [{"tags": [], "torrent_delay": 60}]},
              "want": {"delay_profiles": [{"tags": [], "torrent_delay": 120}]}}
        lead = S.profiles_lead([lb])
        self.assertIn("1 setting in 1 library will change", lead)
        self.assertIn("60 min → 120 min", lead)
        same = dict(lb, live={"delay": [{"tags": [], "torrent_delay": 120}]})
        self.assertIn("The next Apply changes no profile setting", S.profiles_lead([same]))

    def test_tasks_link_a_finding_to_to_fix_and_ids_are_on_hover(self):
        self.assertIn("href='/fix?tab=problems#misscored'", S.job_findings_link("audit", "findings"))
        self.assertEqual(S.job_findings_link("audit", "ok"), "")
        self.assertIn("title='job id: verify'", S.job_name_html("verify"))
        self.assertNotIn("<code", S.job_name_html("verify"))


class SettingsAndHelp(unittest.TestCase):
    def test_every_settings_tab_has_its_own_lead_and_no_page_wide_about(self):
        for k, _ in S.SETTINGS_TABS:
            self.assertIn(k, S.SETTINGS_TAB_LEAD)
            html = S.render_settings([], "password", tab=k, view={})
            self.assertIn("<p class=pans>", html, k)
            self.assertNotIn("<details class=intro>", html, k)

    def test_staged_note_is_short_and_not_on_notifications(self):
        # review 7 (15): "staged", the word Status and Organize use for the same changes
        self.assertIn("You have 2 staged changes on <a href='/changes'>Changes</a>.", S.staged_note_html("rules", 2))
        self.assertLessEqual(S.staged_note_html("rules", 2).count("<p>"), 2)
        self.assertEqual(S.staged_note_html("notifications", 2), "")

    def test_schedule_folds_every_group_marks_recommended_and_waiting(self):
        v = {"jobs": {"verify": {"at": "03:30"}, "audit": {"at": "04:00"}, "sub-audit": {"at": "05:00"}},
             "blocks": {}, "verify_ok": True}
        html = S.render_config_tab("schedule", v, True)
        self.assertNotIn("<details class=sched open>", html)
        self.assertIn("pill p-rec", html)
        self.assertIn("<details class=when><summary>daily at 03:30", html)
        self.assertRegex(html, r"jobs? (?:is|are) ticked but waits? for an app you haven(?:'|&#x27;)t set up|ticked\. Each needs an app first")

    def test_usenet_or_unknown_indexers_are_not_offered_as_private_trackers(self):
        rows = [{"name": "TL", "protocol": "torrent"}, {"name": "NZB", "protocol": "usenet"}, {"name": "Old"}]
        svc = mock.Mock()
        svc.report = lambda n: {"prowlarr": {"indexer_health": {"rows": rows}}} if n == "fleet" else None
        self.assertEqual(S.Service.indexer_names(svc), ["TL (Prowlarr)"])

    def test_help_has_where_is_what_a_readme_link_and_sorted_words(self):
        html = S.render_help()
        self.assertIn("id=where", html)
        self.assertIn("optimizearr#readme'", html)
        words = re.findall(r"<dt id='[^']*'>([^<]*)</dt>", html)
        self.assertEqual(words, sorted(words, key=str.lower))

    def test_about_puts_checksums_in_a_fold(self):
        html = S.render_about({"versions": {"tool": "1.0.2", "tool_sha": "abc123"}, "connection": "static"},
                              {"config": "/config/instances.json"})
        self.assertIn("Checksums (for a bug report)", html)
        self.assertNotIn("(sha abc123)", html)
        self.assertIn("Static (a fixed address", html)

    def test_import_parts_read_as_words_with_the_json_folded(self):
        words = S.import_part_words("queue_clean", [{"from": "max_strikes", "to": "queue_clean.strikes",
                                                     "value": 3, "note": "Strikes: 3"}])
        self.assertIn("<b>3</b>", words)                            # the note only repeated the value
        self.assertIn("from max_strikes", words)



if __name__ == "__main__":
    unittest.main()
