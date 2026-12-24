"""1.0.9: fixes from an outside review of the 1.0.9 branch (H1-H5, M1-M18, L1-L14 as the review numbered them).
Offline: the test config (made-up names), fake arrs, no network."""
import json
import os
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.dirname(HERE))
import _testenv  # noqa: E402,F401  each test starts clean (tests/_testenv.py)
import arrtool as T  # noqa: E402
import service as S  # noqa: E402
import test_changes as CH  # noqa: E402

TIERS = os.path.join(os.path.dirname(HERE), "data", "tiers.json")


class OrganizeFixes(CH.Base):
    def req(self, **f):
        return self.svc.custom_tier_request(dict({"instance": "radarr"}, **f))

    def live_rank(self, **kw):
        c = self.live_cfg()
        c["instances"]["radarr"]["custom_tiers"] = [dict({"name": "Fav", "groups": ["ZZTOP"], "score": 4100,
                                                          "codec": "any"}, **kw)]
        with open(self.cpath, "w") as fh:
            json.dump(c, fh)

    def test_h1_rows_and_cutoffs_use_the_staged_score(self):
        # a live rank of the owner's staged far down sits where it will be, not where it is
        self.live_rank()
        self.svc.stage_custom_tier(self.req(do="place", key="Fav", place="below:fallback"))
        v = self.svc.organizer_view("radarr")
        eff = [r["after"] if r.get("after") is not None else r["score"] for r in v["rows"] if not r.get("gone")]
        self.assertEqual(eff, sorted(eff, reverse=True))
        fav = next(r for r in v["rows"] if r["kind"] == "own")
        self.assertLess(fav["after"], fav["score"])

    def test_h2_an_add_under_a_staged_renames_old_name_is_refused(self):
        self.live_rank()
        self.svc.stage_custom_tier(self.req(do="edit", key="Fav", name="Bar", groups="ZZTOP", codec="any"))
        with self.assertRaisesRegex(ValueError, "Fav is being renamed to Bar on Changes"):
            self.req(do="add", name="fav", groups="QQONE", place="never")
        self.assertEqual([e["value"]["name"] for e in self.svc.pending_edits() if e["kind"] == "ctier"], ["Bar"])
        # another name still adds
        self.assertEqual(self.req(do="add", name="Other", groups="QQONE", place="never")["value"]["name"], "Other")

    def test_l7_an_unchanged_edit_is_refused_and_dropped_groups_are_named(self):
        self.live_rank(groups=["ZZTOP", "QQTWO"])
        with self.assertRaisesRegex(ValueError, "Nothing changed in your rank Fav"):
            self.req(do="edit", key="Fav", name="Fav", groups="ZZTOP, QQTWO", codec="any")
        r = self.req(do="edit", key="Fav", name="Fav", groups="ZZTOP", codec="any")
        h = S.ctier_confirm_text(r)
        self.assertIn("Taken out, they stay on “no rank” in radarr:</b> QQTWO.", h)

    def test_m7_groups_dedupe_by_case_and_moves_check_together(self):
        r = self.req(do="add", name="Fav", groups="NTb ntb NTB", place="never")
        self.assertEqual(r["value"]["groups"], ["NTb"])
        # each of SEV's groups alone may leave it; all of them together would empty it: refused before the confirm
        rd = self.svc.library_rank_data(self.svc.materialize_moves([]), "radarr")
        sev = list(rd["x265_tiers"]["sev"]["names"])
        for g in sev:
            self.assertIsNone(T.move_refusal(rd, g, "none"), g)
        with self.assertRaisesRegex(ValueError, "is the only group in"):
            self.req(do="add", name="Fav", groups=" ".join(sev), place="never")
        self.assertEqual(self.svc.pending_edits(), [])

    def test_m13_edit_jumps_to_the_ranks_open_fold(self):
        self.live_rank()
        v = self.svc.organizer_view("radarr")
        h = S.render_organizer(v)
        self.assertIn("href='/ladder?lib=radarr&amp;tab=own&amp;open=Fav#own-fav'>Edit ↓</a>", h)     # 1.1.2: on the Ladder
        self.assertNotIn("Edit…", h)
        self.assertIn("<details class=fold id='own-fav'>", h)
        self.assertIn("<details class=fold id='own-fav' open>", S.render_organizer(dict(v, open="fav")))

    def test_m11_the_audit_line_is_no_paragraph_around_a_form(self):
        v = self.svc.organizer_view("radarr")
        h = S.render_organizer(dict(v, files_total=0))
        self.assertIn("<div class=mut>No file counts yet", h)
        self.assertNotIn("<p class=mut>No file counts yet", h)

    def test_m4_a_zero_cutoff_after_apply_counts_against_zero(self):
        import inspect
        src = inspect.getsource(S.Service._organizer_compute)
        self.assertNotIn('c["after"] or c["arr"]', src)
        self.assertIn('c["after"] if c["after"] is not None else c["arr"]', src)

    def test_m6_the_cache_stamp_watches_the_apps_check(self):
        v1 = self.svc.organizer_view("radarr")
        self.assertIsNone(v1["fleet_at"])
        with open(os.path.join(self.svc.state_dir, S.REPORTS["fleet"]), "w") as fh:
            json.dump({"at": "2026-12-17 09:00", "instances": {}}, fh)
        self.assertEqual(self.svc.organizer_view("radarr")["fleet_at"], "2026-12-17 09:00")


class OrganizePure(unittest.TestCase):
    def test_m5_upgrades_off_profiles_have_no_cutoff_line(self):
        fleet = {"instances": {"radarr": {"profiles": {"quality": [
            {"name": "HD-1080p", "until_score": 5600, "upgrades": True},
            {"name": "HD-1080p · Keep", "until_score": 9000, "upgrades": False}]}}}}
        d = _testenv.load_json(TIERS)
        c = S.organizer_cutoffs(fleet, "radarr", {"score_profiles": ["HD-1080p"]},
                                {"thresholds": {"cutoffFormatScore": 5600}}, d)
        self.assertEqual([x["profiles"] for x in c], [["HD-1080p"]])
        # only upgrades-off profiles: no line at all (not the config's fallback line)
        fleet["instances"]["radarr"]["profiles"]["quality"] = [{"name": "HD-1080p", "until_score": 5600,
                                                                 "upgrades": False}]
        self.assertEqual(S.organizer_cutoffs(fleet, "radarr", {"score_profiles": ["HD-1080p"]},
                                             {"thresholds": {"cutoffFormatScore": 5600}}, d), [])

    def test_l8_places_read_best_first(self):
        L = {"cutoff": 5600, "gap": 100, "levels": [{"keys": ["a"], "name": "A", "score": 5000},
                                                    {"keys": ["b"], "name": "B", "score": 3000}]}
        orig = S.legacy_place_score
        try:
            S.legacy_place_score = lambda lv, t, c, g: {"above:a": 5100, "below:a": 4900, "above:b": 3100,
                                                        "below:b": 2900}[t]
            p = S.organizer_places(L)
        finally:
            S.legacy_place_score = orig
        self.assertEqual([x[2] for x in p], [5600, 5100, 4900, 3100, 2900])

    def test_l9_and_m12_counts_name_what_they_count(self):
        row = S._org_cut_row({"arr": 500, "apply": 500, "read": True, "profiles": ["HD"], "files": 1, "below": 1})
        self.assertIn("1 of 1 file is below the score where upgrades stop (500) now.", row)
        row = S._org_cut_row({"arr": 500, "apply": 500, "read": True, "profiles": ["HD"], "files": 5, "below": 2})
        self.assertIn("2 of 5 files are below the score where upgrades stop (500) now.", row)
        self.assertEqual(S._org_files_cell({"files": 1}), "1<span class=fwd> file</span>")
        self.assertEqual(S._org_files_cell({"files": 5, "files_after": 1}), "5 → <b>1</b><span class=fwd> file</span>")
        self.assertNotIn("::after{content:' files'}", S.CSS)
        self.assertIn("table.cards tr:not(.cutrow)>td:nth-child(4)>.v{white-space:nowrap}", S.CSS)


def css_context(sel):
    """the at-rules (or rules) a CSS text sits inside, outermost first"""
    css = S.CSS
    i = css.find(sel)
    assert i >= 0, sel
    out, pre = [], 0
    for n, ch in enumerate(css[:i]):
        if ch == "{":
            out.append(css[pre:n].strip())
            pre = n + 1
        elif ch == "}":
            if out:
                out.pop()
            pre = n + 1
    return out


class StickyBar(unittest.TestCase):
    """H3: a sticky bulk bar sticks only to its nearest scroll container; a section with one has none"""
    def test_a_section_with_a_sticky_bar_is_no_scroll_container(self):
        self.assertEqual(css_context("section:has(form.bulk.stick){overflow:visible}"), [])      # every width
        self.assertNotIn("section.fold:has(input.bsel:checked){overflow:visible}", S.CSS)       # not only ticked
        self.assertIn("div.bx{overflow-x:auto;max-width:100%}", S.CSS)
        # nothing scrolls the bar sideways any more: a long label wraps on a phone (the layout check found one)
        self.assertIn("@media (max-width:760px){form.bulk.stick button{white-space:normal;max-width:100%;", S.CSS)
        self.assertIn(":not(div.bx table)>tbody>tr:first-child:has(>th)>th{", S.CSS)          # no sticky th in one

    def test_on_a_phone_it_sticks_only_while_ticked(self):
        # unticked, a phone's bar sits at the end of its list (it covered the first rows) and drops its caps line;
        # a wide window's bar sticks ticked or not
        for rule in ("section:not(:has(input.bsel:checked)) form.bulk.stick{position:static}",
                     "section:not(:has(input.bsel:checked)) form.bulk.stick>span.caps{display:none}"):
            self.assertEqual(css_context(rule), ["@media (max-width:760px)"], rule)
        self.assertEqual(css_context("form.bulk.stick{position:sticky;bottom:0;"), [])
        # the one other: with script, unticked, on every width (1.1.0 review A2); script off keeps the rules above
        self.assertEqual(S.CSS.count("form.bulk.stick{position:static"), 2)
        self.assertEqual(S.CSS.count("html.js section.fold:not(:has(input.bsel:checked)) form.bulk.stick{position:static"), 1)
        self.assertEqual(S.CSS.count("span.caps{display:none}"), 1)

    def test_its_tables_get_their_own_sideways_scroller(self):
        bar = S.bulk_bar("bh", "/fix/ignore-bulk", "/fix", ["<button>Hide</button>"])
        self.assertIn(S.STICK_MARK, bar)
        h = S.page("To fix", f"<section id=a><h2>A</h2><table><tr><th>x</th></tr><tr><td>1</td></tr></table>{bar}"
                             "</section><section id=b><h2>B</h2><table><tr><td>2</td></tr></table></section>")
        a = h[h.index("<section id=a>"):h.index("<section id=b>")]
        b = h[h.index("<section id=b>"):]
        self.assertRegex(a, r"<div class=bx>(<div class=sortp[^>]*>.*?</div>)?<table class=cards>")
        self.assertIn("</table></div>", a)
        self.assertNotIn("class=bx", b)                                    # no bar: no wrapper
        # Leaving Soon's bar is one of them
        self.assertIn(S.STICK_MARK, S.bulk_form("bulk-ls", {"radarr": ["Keep"]}, ["radarr"], "/leaving-soon",
                                                section=True, hint=False))


class SmallFixes(unittest.TestCase):
    def test_h4_out_of_date_list_spacing_on_every_width(self):
        self.assertEqual(css_context("ul.oodlist{margin:6px 0"), [])

    def test_h5_no_left_after_no_estimate(self):
        h = S.run_batch_head({"jobs": [{"job": "a"}], "pending": 2, "unknown": True, "kinds": []})
        self.assertIn("2 checks still to run, no estimate yet.", h)
        self.assertNotIn("one after another", h)                         # one check
        h = S.run_batch_head({"jobs": [{"job": "a"}, {"job": "b"}], "pending": 1, "left": 300, "kinds": []})
        self.assertIn("1 check still to run, about 5 minutes left.", h)
        self.assertIn("one after another", h)

    def test_l10_one_check_and_one_job_read_right(self):
        self.assertIn("Queued 1 check: ", S.run_all_words(["audit"], []))
        self.assertNotIn("They run one after another", S.run_all_words(["audit"], []))
        self.assertIn("They run one after another", S.run_all_words(["audit", "fleet"], []))
        self.assertEqual(S.BATCH_KIND_WORDS[S.RUN_ALL_UPDATE], S.UPDATE_RUN_LABEL)

    def test_m8_a_read_more_switch_leaves_the_tab_order_once_read(self):
        self.assertIn("input.rmt:checked{display:none}", S.CSS)

    def test_m9_repeated_recommended_buttons_are_quiet(self):
        self.assertNotIn("div.fcards table td .fcard button.pri{background:var(--pri)", S.CSS)
        self.assertNotIn("table.fmttab td button.pri.fkrec{background:var(--pri)", S.CSS)
        self.assertNotIn("table.fixt tr:has(div.lrow) button.pri.rowpri{background:var(--pri)", S.CSS)
        self.assertIn("'small pri rowpri fkrec'", S.fmtkeep_buttons("radarr", "X", "decide", ["keep", "zero"],
                                                                  first="keep"))

    def test_m9_the_recommended_format_choice_is_still_told_apart(self):
        # quiet (never filled); the facts above Changes' table say how to spot it: by its words (review 3, B4: the
        # green outline is overridden in 29-review3-pages.css, tests/test_review3_fix_3.py)
        self.assertIn("table.fmttab td button.pri.rowpri.fkrec,table.fmttab td button.pri.rowpri.fkrec:hover"
                      "{color:var(--accent);border-color:color-mix(in srgb,var(--accent) 55%,var(--line2))}", S.CSS)
        src = _testenv.service_source()
        self.assertNotIn("The filled button on each row", src)
        self.assertNotIn("The button marked (recommended) on each row is the choice we recommend.", src)   # review 5 (C8)

    def test_m10_running_and_queued_is_phone_cards(self):
        h = S.page("Tasks", S.run_queue_html([{"job": "audit", "state": "waiting", "pos": 1, "src": "Run all"}],
                                            None))
        self.assertIn("<table class='cards rq'>", h)

    def test_m15_one_command_names_what_it_is(self):
        p = {"kind": "search", "cmds": [("r", "Show", "sonarr", {"do": "search", "instance": "sonarr", "item": "1",
                                                                 "season": "2"})], "left": [], "over": 0, "ids": ["r"]}
        h = S.render_fix_bulk_confirm(p, "/fix")
        self.assertIn("Search 1 season?", h)
        self.assertIn("<p>1 command. At most", h)
        self.assertNotIn("title or season", h)
        self.assertIn("search this season", S.fix_bulk_check("search", p["cmds"]))

    def test_m16_counts_and_keys_in_words(self):
        self.assertNotIn("(score_profiles)", S.REC_TOOLS["profilarr"]["how"])
        c = {"elsewhere": 3, "uhd": "radarr-4k", "hd": "radarr", "app": "radarr", "matched_by": "TMDb",
             "elsewhere_titles": [{"uhd_title": "A", "hd_title": "B", "uhd_key": 1, "hd_key": 2, "how": []}]}
        h = S.coverage_elsewhere_html(c)
        self.assertIn("<b>3 titles</b> with the other copy", h)
        self.assertIn("<li class=mut>and 2 more</li>", h)                  # L3: the rest counted, not shown

    def test_l2_report_only_holds_the_upgrade_search_too(self):
        cfg = {"service": {"jobs": {"sweep": {"enabled": True}}}}
        self.assertTrue(S.rec_parts_on(cfg, {})["search"])
        self.assertFalse(S.rec_parts_on(dict(cfg, report_only={"enabled": True}), {})["search"])

    def test_l4_one_name_in_two_unicode_forms_is_one_folder(self):
        import unicodedata
        nfd = unicodedata.normalize("NFD", "Amélie (2001)")
        self.assertEqual(T._cov_folder({"path": "/m/" + nfd}), T._cov_folder({"path": "/m/Amélie (2001)"}))
        self.assertEqual(T._cov_title({"title": nfd, "year": 2001}), T._cov_title({"title": "Amélie (2001)",
                                                                                  "year": 2001}))

    def test_l5_a_null_notify_section_saves(self):
        for f in ({"section": "notify", "base_url": "http://192.168.1.10:8484", "digest_at": "", "quiet_hours": ""},
                  {"section": "notify_add", "type": "discord", "url_env": "DISCORD_URL", "min_level": "low"}):
            mutate = S.config_mutation(f, {"notify": None})[0]
            c = {"notify": None}
            mutate(c)
            self.assertIsInstance(c["notify"], dict, f["section"])

    def test_l6_an_episode_without_an_id_is_no_type_error(self):
        class Cli:
            def get(self, path):
                return [{"id": 5, "seasonNumber": 1, "monitored": True}, {"seasonNumber": 1, "monitored": True},
                        {"id": 2, "seasonNumber": 1, "monitored": True}, {"id": 9, "seasonNumber": 2,
                                                                          "monitored": True}]
        self.assertEqual(T.season_episodes_monitored(Cli(), 1, [1]), [2, 5, None])
        src = _testenv.arrtool_source()
        self.assertIn("cli.monitor_target = None               # a failed unmonitor never leaves the PUT allowed", src)

    def test_l9_l10_tally_says_needs_for_one(self):
        jobs = {"integrity-scan": {"enabled": True, "rc": 2, "summary": "INTEGRITY SCAN: needs storage.path_map "
                                                                       "(Radarr and Sonarr's paths); nothing scanned"}}
        import datetime
        import re
        h = S.render_jobs(jobs, datetime.datetime(2026, 12, 13, 12, 0))
        self.assertIn("<li>1 needs setup", h)
        self.assertNotIn("1 need setup", re.sub(r"<[^>]+>", " ", h))

    def test_l11_changes_names_organize_and_instead_links_point(self):
        self.assertIn("What if, the Ladder, TRaSH compare or To fix", S.PAGE_INTRO["Changes"][1])
        recs = S.app_recs({"service": {"jobs": {"queue-clean": {"apply": True}}}}, {}, None,
                          {"sonarr-a": {"sections": {"notifications": {"0": {"name": "Cleanuparr"}}}}}, None)
        h = S.rec_card_html(recs["shown"][0])
        self.assertRegex(h, r"<a href='[^']+'>Or keep it, and turn Optimizearr&#x27;s queue cleaning off →</a>")

    def test_l12_l13_dead_rule_gone_and_tokens_used(self):
        self.assertNotIn("span.fkrecp", S.CSS)
        self.assertIn(".sc .sc-warn{margin:12px 0 0;padding:8px 12px;border-left:3px solid var(--warn);"
                      "border-radius:0 var(--rs) var(--rs) 0;", S.CSS)
        self.assertIn(".rnwait{display:block;font-size:12px;", S.CSS)


class Recommendations(unittest.TestCase):
    GONE = "left the queue with no import and no failure recorded (removed without a blocklist, or by the client)"

    def test_m3_a_left_queue_loop_alone_has_its_card(self):
        rep = {"settings": {"grab_loop_days": 7}, "grab_loops": [
            {"title": "X", "instance": "sonarr-a", "grabs": 3, "why": [[self.GONE, 3]], "hint": "h"}]}
        r = S.app_recs({}, {}, rep, {}, None)
        self.assertEqual([c["key"] for c in r["shown"]], ["other-queue"])

    def test_m2_every_writer_library_reaches_recommendations(self):
        svc = types_service()
        out = ["DRIFT:", "  radarr: 3 difference(s) from desired state",
               "  radarr: another tool is probably writing this library: a came back after being fixed (2 times).",
               "  sonarr: 1 difference(s) from desired state",
               "  sonarr: another tool is probably writing this library: b came back after being fixed (3 times)."]
        self.assertEqual(S.summary_of(out).count("another tool"), 1)        # the summary keeps a few lines only
        self.assertEqual(S.DRIFT_WRITER_RX.findall("\n".join(out)), ["radarr", "sonarr"])
        import inspect
        self.assertIn('job["writers"]', inspect.getsource(S.Service.run_job))
        svc.jobs = {"drift": {"rc": 1, "summary": S.summary_of(out), "writers": ["radarr", "sonarr"]}}
        svc.drift_stale = lambda: False
        svc.guard_formats = lambda libs: {}
        captured = {}
        orig = S.app_recs
        try:
            S.app_recs = lambda *a, **k: captured.setdefault("drift", a[5])
            S.Service.app_recs(svc)
        finally:
            S.app_recs = orig
        self.assertEqual(S.rec_evidence(None, captured["drift"])["format-drift"], {"radarr": 1, "sonarr": 1})


def types_service():
    import tempfile
    import threading
    import types
    tmp = tempfile.mkdtemp()
    svc = types.SimpleNamespace(state_dir=tmp, cfg={}, lock=threading.Lock(), ignored={})
    svc.libs = lambda: {}
    svc.detect_cached = lambda: None
    svc.report = lambda kind: None
    return svc


class RealowDedupe(unittest.TestCase):
    def test_l1_an_id_twice_counts_its_more_once(self):
        import types
        svc = types.SimpleNamespace(cfg={})
        svc.realow_argv = lambda ids: (["x"], 0, 0)
        svc._undo_exec = lambda argv, t: {"rows": [{"a": 1}]}
        svc.realow_rows = lambda: {"r1": {"more": 4, "ok": True}}
        svc.realow_left_why = lambda ids: []
        out = S.Service.realow_preview(svc, ["r1", "r1"])
        self.assertEqual(out["series_more"], 4)
        self.assertEqual(out["ids"], ["r1"])


if __name__ == "__main__":
    unittest.main()
