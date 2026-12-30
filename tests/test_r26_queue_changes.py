"""Round 26, Batches E and F: the Queue page (Needs you pill, likely-good samples, delay rows, the About fold, the
Usenet view) and Changes, What if and Why not (Add a change layout, a failed Apply said first, one count, Apply in
step 3, the estimate fold, the Apply confirm's library lists, the rank picker, the Why not buttons)"""
import os, sys, unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.dirname(HERE))
import _testenv  # noqa: E402,F401  each test starts clean (tests/_testenv.py)
import arrtool as T  # noqa: E402
import service as S  # noqa: E402

LIBS = {"radarr": {"app": "radarr", "mode": "tiered", "ui": "http://radarr:7878"},
        "sonarr": {"app": "sonarr", "mode": "tiered"}}
AT = "2026-12-08T03:00:00"
SRC = _testenv.service_source()
TSRC = _testenv.arrtool_source()


def qrep(rows, delayed=()):
    return S.clean_report("queue", {"at": AT, "rows": rows, "normal": [], "delayed": list(delayed),
                                    "grab_loops": [], "settings": {"categories": {k: True for k in T.QUEUE_CATEGORIES}}})


SAMPLE = {"instance": "radarr", "downloadId": "ABCDEF0123", "title": "Arrival", "movieId": 31, "queue_id": 329,
          "release": "Arrival.2016.1080p.BluRay.x265-SEV", "category": "needs_you", "detail": "Sample",
          "size": 5_400_000_000, "protocol": "torrent", "status": "completed"}
USENET = {"instance": "radarr", "downloadId": "SABnzbd_nzo_k2", "title": "Prisoners", "movieId": 27, "queue_id": 311,
          "release": "Prisoners.2013.1080p", "category": "needs_you", "detail": "Manual import required.",
          "protocol": "usenet", "status": "completed"}
FAKE = {"instance": "radarr", "downloadId": "C0FFEE12", "title": "Alien", "movieId": 14, "queue_id": 318,
        "release": "Alien.1979.1080p", "category": "fake", "detail": "212 MB", "protocol": "torrent",
        "status": "downloading", "act": True}


class QueueRows(unittest.TestCase):
    def test_e1_waiting_for_you_is_amber(self):
        self.assertIn("pill p-warn", S.queue_state_html("waiting for you", {"category": "needs_you"}))
        self.assertIn("pill p-mut", S.queue_state_html("kept", {"category": "unpacking"}))

    def test_e2_a_big_sample_is_likely_the_film(self):
        w = S.queue_reason_words("Sample", "radarr", 5_400_000_000)
        self.assertIn("at 5.4\u00a0GB it is probably the whole movie: Import… shows the file", w)
        self.assertNotIn("Import…", S.queue_reason_words("import rejected: Sample", "radarr", 5_400_000_000, False))
        # a real sample (small, or no size known) is still called one
        self.assertIn("not the movie", S.queue_reason_words("Sample", "radarr", 120_000_000))
        self.assertIn("not the movie", S.queue_reason_words("Sample", "radarr"))
        # the fixture's own words still work
        self.assertIn("probably the whole movie", S.queue_reason_words("Sample (the file is 5.4 GB)", "radarr"))

    def test_e2_the_row_says_it_plainly_and_keeps_the_arrs_words(self):
        h = S.render_queue(qrep([SAMPLE]), "report only", "cmd", libs=LIBS)
        self.assertIn("Radarr thinks this is a sample clip, but at 5.4\u00a0GB it is probably the whole movie", h)
        self.assertIn("<div class='mut qsaid'>Radarr says: Sample</div>", h)

    def test_e2_remove_confirm_says_it_is_probably_fine(self):
        self.assertEqual(S.queue_keep_words(SAMPLE, "radarr"),
                         "This download is probably fine: Import… on its row keeps it.")
        self.assertIn("import it in Radarr first (Activity → Queue → Manual Import)",
                      S.queue_keep_words(USENET, "radarr"))
        self.assertEqual(S.queue_keep_words(FAKE, "radarr"), "")

    def test_e3_the_fake_intro_fits_movies_and_episodes(self):
        # 1.2.11 (128): a movie is never a fake by its date, an episode only with a second sign
        self.assertIn("with a second sign that it isn't real, or a download far too small", T.QUEUE_CATEGORIES["fake"][3])
        self.assertNotIn("days before the episode aired", T.QUEUE_CATEGORIES["fake"][3])

    def test_e4_remove_on_a_delayed_row_is_not_red(self):
        d = {"instance": "sonarr", "title": "Severance", "seriesId": 103, "queue_id": 421, "status": "delay",
             "downloadId": "delay-421", "protocol": "usenet"}
        rm = [a for a in S.queue_acts(d, LIBS) if a.get("do") == "queue-remove"]
        self.assertTrue(rm and rm[0].get("neutral"))
        rm = [a for a in S.queue_acts(FAKE, LIBS) if a.get("do") == "queue-remove"]
        self.assertFalse(rm[0].get("neutral"))

    def test_e5_e6_the_removal_rule_is_in_the_about_fold(self):
        h = S.render_queue(qrep([FAKE, USENET]), "report only", "cmd", libs=LIBS, trackers="Private trackers?")
        about = h[h.index("<summary>About queue cleaning</summary>"):]
        about = about[:about.index("</details>")]
        self.assertIn("Usenet downloads are only taken off the queue", about)
        self.assertIn("Torrents are removed from the client with their files", about)
        self.assertNotIn("<p class='mut qnote'>", h)
        self.assertIn("<b>Private trackers?</b>", h)
        h = S.render_queue(qrep([USENET]), "report only", "cmd", libs=LIBS, trackers="Private trackers?",
                           q={"proto": "usenet"})
        self.assertNotIn("<b>Private trackers?</b>", h)
        self.assertIn("Usenet downloads are only taken off the queue", h)
        self.assertNotIn("Torrents are removed from the client", h)

    def test_e7_the_about_fold_names_the_bulk_button_plainly(self):
        h = S.render_queue(qrep([FAKE]), "report only: queue_clean.apply is off", "cmd", libs=LIBS,
                           bulk_off=S.QUEUE_RULES_UNSAVED)
        self.assertIn("To remove every flagged download in one press, save the", h)
        self.assertIn("once (the defaults are fine): a Remove the flagged downloads… button then appears here.", h)
        self.assertNotIn("No Remove the flagged downloads… button", h)
        self.assertNotIn("Next runs only report", h)
        self.assertIn("That run removed nothing. Removals turn on under", h)

    def test_e8_a_usenet_row_with_open_in_the_arr_has_no_second_line(self):
        h = S.render_queue(qrep([USENET]), "report only", "cmd", libs=LIBS)
        self.assertNotIn("qnoimp", h)
        self.assertIn("so import those in Radarr/Sonarr (Activity → Queue → Manual Import)", h)
        self.assertIn("title='Import it there: Activity → Queue → Manual Import (opens in a new tab)'>Open in Radarr ↗",
                      h)
        # with no address for the arr, the row still says where to import it
        libs = {"radarr": {"app": "radarr", "mode": "tiered"}}
        self.assertIn("qnoimp", S.render_queue(qrep([USENET]), "report only", "cmd", libs=libs))


FAILED = {"at": "2026-12-08T03:00:00", "rc": 1, "verify_rc": None,
          "summary": "APPLY FAILED: radarr: PUT /customformat/12: HTTP 500 Internal Server Error"}
PD = {"libraries": [{"instance": "radarr", "changes": 3, "summary": {"created": 0, "adopted": 2, "updated": 1}},
                    {"instance": "sonarr", "changes": 4, "summary": {"updated": 1, "profiles": 3}}]}


class FailedApply(unittest.TestCase):
    def test_status_says_some_may_be_done_only_when_something_was_sent(self):
        """1.1.9: a refused Apply wrote nothing, and Changes already said so"""
        for ap, want in (("APPLY FAILED: radarr: PUT /customformat/12: HTTP 500", True), (S.CUT_APPLY, True),
                         ("STOP: radarr changed since the plan was made. Run plan again", False),
                         ("Nothing was applied: x.", False)):
            self.assertEqual("Some changes may have gone through" in str(S.status_lists({"apply_failed": ap})), want, ap)

    def test_a_plan_the_apps_moved_on_from_is_spent(self):
        """1.1.9: only when Apply would refuse that very plan; a refusal for another reason leaves it ready"""
        pl = {"at": "2026-12-08T02:00:00", "rc": 0}
        moved = dict(FAILED, plan=pl["at"], summary="STOP: radarr changed since the plan was made. Run plan again")
        for ap, want in ((moved, True), (dict(FAILED, plan=pl["at"]), True), (dict(moved, plan="another"), False),
                         (dict(moved, rc=0), False), (dict(moved, summary="refused: the upgrade search is running"), False),
                         (None, False)):
            self.assertEqual(S.apply_spent(ap, pl), want, ap)

    def test_f3_plain_words_for_a_write_that_failed(self):
        w = S.apply_failed_words(FAILED, "3 h ago")
        # 1.1.2 (R20-07): an HTTP 5xx is Radarr's own error: its log first
        self.assertEqual(w[0], "The last Apply failed 3 h ago in radarr: Radarr returned an error (HTTP 500) while "
                               "saving a format. What was changed before the error is still in Radarr. Read the log "
                               "in Radarr (System → Logs), then run plan again and Apply, or put Radarr back with "
                               "Restore… on Undo an apply.")
        self.assertEqual(w[1], FAILED["summary"])
        # a refusal that wrote nothing, a check after a good write, a good Apply: nothing to say first
        for ap in (dict(FAILED, summary="refused: the upgrade search is running"),
                   dict(FAILED, summary="POST-APPLY CHECKS FAILED: - x"), dict(FAILED, rc=0),
                   dict(FAILED, running=True)):
            self.assertIsNone(S.apply_failed_words(ap))

    def test_f3_step_3_reads_plain_and_ends_without_four_dots(self):
        h = S.render_apply_state(FAILED)
        self.assertIn("<span class='pill p-bad'>failed</span> in radarr. Radarr returned an error (HTTP 500) while saving a format.", h)
        self.assertNotIn("Apply failed: radarr", h)
        self.assertNotIn("Restore….", h)
        self.assertIn("APPLY FAILED: radarr: PUT /customformat/12", h)        # the exact line, in the fold

    def test_f3_the_lead_card_and_the_confirm_say_it_first(self):
        h = S.apply_failed_html(FAILED)
        self.assertTrue(h.startswith("<div class=applyfail><p><b class=bad>The last Apply failed <time"))
        self.assertIn("<a href='/backups'>Undo an apply</a>", h)
        c = S.apply_confirm_text({"plan": ""}, PD, {"instances": {}}, failed=h)
        self.assertLess(c.index("The last Apply failed"), c.index("What happens:"))


class ChangesPage(unittest.TestCase):
    def test_f1_f2_add_a_change_buttons_and_phone_fields(self):
        src = S.CSS
        self.assertIn("div.addc form.frow{grid-template-columns:170px minmax(0,1fr) minmax(140px,max-content)}", src)
        self.assertIn("div.addc form.frow .ctl>:is(select,input:not([type=checkbox]):not([type=radio])){width:100%;"
                      "min-width:0;max-width:100%}", src)
        self.assertIn("div.addc form.frow .ctl>span.mut{display:none}", src)

    def test_f4_one_count_everywhere(self):
        self.assertEqual(S.plan_total_words(PD), "7 changes planned in 2 libraries")
        self.assertEqual(S.plan_total_words(dict(PD, deletes=[{"name": "x"}])),
                         "7 changes planned in 2 libraries; 1 format delete")
        self.assertEqual(S.plan_total_words({"libraries": [{"instance": "radarr", "changes": 0}]}), "nothing to change")
        self.assertEqual(S.plan_total_words({}), "")
        self.assertTrue(S.changes_ready_words(PD, {}).startswith("Apply will make 7 changes in 2 libraries"))
        self.assertEqual(S.apply_confirm_label(PD), "Apply 7 changes")

    def test_f5_step_3_has_the_same_apply_form(self):
        cs = {"apply": {}, "plan_details": {}, "edits": []}
        pl = {"at": "2026-12-08T03:00:00"}
        h = S.render_apply_form(cs, pl, short=True)
        self.assertIn("<form method=post action='/changes/apply' class=applyform>", h)
        self.assertIn("name=plan value='2026-12-08T03:00:00'", h)
        self.assertIn("<button>Apply…</button>", h)        # 1.0.6 V1: secondary; the top holds the filled one
        self.assertNotIn("Backups first", h)
        self.assertIn("Backups first", S.render_apply_form(cs, pl))
        src = SRC
        self.assertNotIn("↑ Apply… is at the top, under What Apply changes", src)

    def test_f6_the_unknown_estimate_fold_is_short(self):
        sim = {"files_at": AT, "instances": {"radarr": {"lanes": {"cf_score": {"files": 18, "size_gb": 40,
                                                                               "est_saved_gb": None,
                                                                               "target_files": 0}}}}}
        h = S.render_simulate(sim)
        self.assertIn("<summary>Why unknown?</summary>", h)
        self.assertIn("An estimate needs at least 5 files on each side", h)
        self.assertIn("<table class=simwhy>", h)
        self.assertNotIn("Est. change is unknown where", h)

    def test_f8_details_say_only_which_button(self):
        src = SRC
        self.assertIn('f"We recommend <b>{_e(rec_w)}</b>."]) + "</div></details>"', src)   # its own line (1.0.10)

    def test_f9_the_confirm_names_two_kinds_of_untouched_library(self):
        cfg = {"instances": {"radarr": {"mode": "tiered"}, "sonarr": {"mode": "tiered"},
                             "radarr-anime": {"mode": "tiered"}, "radarr-4k": {"mode": "protect"},
                             "sonarr-4k": {"mode": "addon"}}}
        h = S.apply_confirm_text({"plan": ""}, PD, cfg)
        self.assertIn("<b>Nothing to change:</b></p>" + S.sc_chips(["radarr-anime", "sonarr-4k (Language guards only)"]), h)
        self.assertIn("<b>Read only, never changed:</b></p>" + S.sc_chips(["radarr-4k"]), h)
        self.assertNotIn("Left alone", h)
        self.assertGreater(h.index("<summary>Details</summary>"), h.index("Read only, never changed"))
        pd = dict(PD, foreign=[{"instance": "radarr", "name": "MP4"}])
        self.assertIn("1 format you didn't build stays as it is (you can decide them on Changes).",
                      S.render_plan_summary(pd, words=True))

    def test_f11_decision_help_is_a_glossary_and_no_config_keys(self):
        self.assertIn("<dl class=gloss>", S.decision_help())
        self.assertNotIn("keep_formats", S.FMTKEEP_EXPLAIN)
        self.assertNotIn("zero_formats", S.FMTKEEP_EXPLAIN)


TIERS = ["prof", "sev", "t1", "t2", "t3", "megusta", "lq", "none"]


class WhatIfAndWhyNot(unittest.TestCase):
    def test_f10_no_rank_picked_at_first_and_blocked_ranks_last(self):
        o = S.whatif_options(TIERS)
        self.assertTrue(o.startswith("<option value='' selected disabled>pick a rank…</option>"))
        by = [("radarr", ["prof", "sev", "t1", "t2", "t3", "lq", "none"]),
              ("sonarr", ["prof", "sev", "megusta", "t1", "t2", "t3", "lq", "none"])]
        o = S.whatif_options(TIERS, by_lib=by)
        self.assertTrue(o.startswith("<option value='' selected disabled>pick a rank…</option>"))
        self.assertLess(o.index("value='megusta'"), o.index("value='lq'"))
        self.assertLess(o.index("value='t3'"), o.index("value='megusta'"))
        self.assertIn("<optgroup label='Blocked or no rank'>", o)
        # a rank asked for is picked, with no blank above it
        self.assertNotIn("pick a rank…", S.whatif_options(TIERS, "sev", by_lib=by))
        h = S.whatif_form(TIERS)
        self.assertIn("<h2>What if</h2>", h)
        self.assertIn("<select name=tier required", h)

    def test_f7_why_not_says_what_the_buttons_do(self):
        h = S.why_not_form()
        self.assertNotIn("Nothing is searched or changed", h)
        for line in ("Search now and Rescan files on the result act at once.", "Unmonitor… asks first.",
                     "Stage buttons wait on Changes to apply."):
            self.assertIn(f"<span class=ln>{line}</span>", h)       # review 6 (F2 12): one fact a line

    def test_f7_buttons_in_two_named_rows_and_a_series_target(self):
        t = {"title": "Severance", "year": 2022, "instance": "sonarr", "id": 103, "app": "sonarr", "monitored": True,
             "targets": [{"season": None, "lane": "x264", "reason": "x264 file"}]}
        ov = {"sonarr": ["Keep", "Efficient"]}
        h = S.why_not_card(t, LIBS, ov, "/why-not?title=Severance")
        self.assertIn("<div class=wnrow><span class=wnk>Act now</span><div class=acts>", h)
        self.assertIn("<div class=wnrow><span class=wnk>Stage on Changes</span><div class=ovb>", h)
        self.assertLess(h.index("Act now"), h.index("Stage on Changes"))
        self.assertIn("<tr><td>series<div class=mut>x264 file</div>", h)
        t = dict(t, instance="radarr", app="radarr", id=31)
        self.assertIn("<tr><td>movie<div class=mut>", S.why_not_card(t, LIBS, None, "/why-not"))


class Round26Check(unittest.TestCase):
    """the round 26 screenshot check of Queue and Changes (QC-1 to QC-12)"""
    def test_qc1_the_grayed_turn_on_is_not_a_green_button(self):
        h = S.turn_on_off_html(2)
        self.assertIn("<button type=button disabled>Turn on and run now…</button>", h)
        self.assertNotIn("class=pri", h)
        self.assertIn("div.offbtn button[disabled]{background:var(--btn);border-color:var(--btnb);color:var(--mut)}",
                      S.CSS)
        self.assertIn("@media (max-width:47.5em){div.offbtn{display:flex;flex-direction:column", S.CSS)

    def test_qc2_why_has_room_and_the_size_is_said_once(self):
        css = S.CSS
        self.assertIn("col.qc-dl{width:21%}col.qc-lib{width:10%}", css)
        self.assertIn("col.qc-act{width:300px}col.qc-st{width:180px}", css)   # 1.0.7: "held by the delay profile" fits
        row = dict(SAMPLE, detail="Sample (the file is 5.4 GB)")
        h = S.render_queue(qrep([row]), "report only", "cmd", libs=LIBS)
        self.assertIn("it is probably the whole movie", h)
        self.assertIn("<div class='mut qsaid'>Radarr says: Sample</div>", h)
        self.assertNotIn("(the file is 5.4 GB)", h)

    def test_qc3_apply_table_widths(self):
        css = S.CSS
        self.assertIn("table.applytab col.c-pr{width:8%}table.applytab col.c-ot{width:8%}", css)
        self.assertIn("table.applytab col.c-sp{width:18%}", css)
        self.assertIn("table.applytab td:nth-child(6){white-space:normal}", css)        # 1.1.8 (X2-1): never past the card

    def test_qc4_qc5_confirm_heading_and_one_plan_time(self):
        libs = [{"instance": f"radarr-{i}", "changes": 1, "summary": {"updated": 1}} for i in range(5)]
        h = S.apply_confirm_text({"plan": "2026-12-08T01:00:00"}, {"libraries": libs}, {"instances": {}},
                                 plan_at="2026-12-08T03:00:00")
        self.assertIn("<h2>Apply 5 changes to 5 libraries?</h2>", h)
        self.assertIn("title='2026-12-08 03:00'", h)            # the plan job's time, as Changes shows it
        self.assertNotIn("title='2026-12-08 01:00'", h)
        few = S.apply_confirm_text({"plan": ""}, {"libraries": libs[:2]}, {"instances": {}})
        self.assertIn("Apply 2 changes to radarr\u20110, radarr\u20111?", few)    # a hyphen that never breaks

    def test_qc6_queue_on_a_phone(self):
        h = S.render_queue(qrep([FAKE]), "report only", "cmd", libs=LIBS, trackers="Private trackers?")
        self.assertIn("keep seeding.<div class=btnrow><a class='btn small'", h)
        self.assertIn("<a href='/setup' class=nw>or answer on Setup</a></div>", h)
        self.assertNotIn("<div class='qf sortp'>", S.cardify(h))          # one row: nothing to sort
        two = S.cardify(S.render_queue(qrep([FAKE, dict(FAKE, downloadId="C0FFEE13", title="Aliens")]),
                                       "report only", "cmd", libs=LIBS))
        self.assertIn("<div class='qf sortp'>", two)
        self.assertIn("<span class=nw>queue-clean</span> <span class=nw>--apply</span>",
                      S.cmd_block("python3 /app/arrtool.py --config /config/instances.json --overlay "
                                  "/config/overlay.json queue-clean --apply"))
        css = S.CSS
        self.assertIn("table:has(>colgroup.qcols) td.act a.ib::after{content:none}", css)
        self.assertIn("form.filters:has(>select~select)>select{order:2;flex:1 1 calc(50% - 4px)}", css)

    def test_qc7_changes_on_a_phone(self):
        self.assertNotIn("last two columns", SRC)
        h = S.render_apply_form({"apply": {}, "plan_details": {}, "edits": []}, {"at": AT}, short=True)
        self.assertIn("<span class='mut bhint'>a confirm page comes next · <a href='#summary' class=nw>", h)
        css = S.CSS
        self.assertTrue("span.bhint{display:block" in css)
        self.assertTrue("details:is(.planlib,.estimate)>summary{font-size:14px;font-weight:400;padding-left:17px;"
                        "text-indent:-17px}" in css)

    def test_qc8_staged_rows_and_plan_folds(self):
        e = {"kind": "move", "group": "PixelForge", "tier": "t2"}
        link = S.staged_edit_links(e)
        self.assertTrue(link.startswith("<span class='mut blk'>An x264 rank scores only x264 releases. <a "))
        self.assertIn("What if →</a> shows where its x265 files land.</span>", link)
        sim = {"files_at": AT, "instances": {n: {"lanes": {"cf_score": {"files": 18, "size_gb": 40,
                                                                         "est_saved_gb": None, "target_files": 0}}}
                                             for n in ("radarr", "sonarr")}}
        h = S.render_simulate(sim)
        self.assertIn("<details class=planlib><summary>Why unknown?</summary>", h)
        self.assertIn("<caption>Below their profile&#x27;s upgrade until score</caption>", h)
        self.assertEqual(h.count("below their profile"), 0)
        self.assertEqual(S.lane_label("x264"), "x264 files that would upgrade to x265")

    def test_qc9_a_plan_newer_than_the_failed_apply_says_press_apply(self):
        w = S.apply_failed_words(FAILED, "3 h ago", {"at": "2026-12-08T04:00:00", "rc": 0})
        self.assertIn("then press Apply again: the plan is already current.", w[0])     # 1.1.2 (R20-07)
        self.assertNotIn("run plan again", w[0])
        old = S.apply_failed_words(FAILED, "3 h ago", {"at": "2026-12-08T02:00:00", "rc": 0})
        self.assertIn("then run plan again and Apply", old[0])
        self.assertIn('tone=None if dmo else "warn" if failed else None', SRC)

    def test_qc10_one_import_path_on_the_usenet_remove_confirm(self):
        w = S.queue_keep_words(USENET, "radarr")
        self.assertIn("import it in Radarr first (Activity → Queue → Manual Import)", w)
        self.assertNotIn("keeps it", w)

    def test_qc11_scores_with_separators_and_a_named_unmonitor(self):
        self.assertIn("its lowest episode scores {low:,}, at or above the best tier its", TSRC)
        self.assertIn("profile reaches ({b:,})", TSRC)
        self.assertIn("its file scores {sc:,}, at or above the best tier its profile reaches ({b:,})", TSRC)
        t = S.act_confirm_text({"do": "unmonitor", "instance": "sonarr", "item": "7", "title": "Severance"})
        self.assertIn("Unmonitor Severance (the whole series)?", str(t))
        self.assertIn("Monitor… on <a href='/title?lib=sonarr&amp;id=7'>its title page</a>", str(t.slots))
        m = S.act_confirm_text({"do": "unmonitor", "instance": "radarr", "item": "3", "title": "Heat"})
        self.assertNotIn("whole series", str(m))

    def test_qc12_what_if_on_a_phone(self):
        f = S.whatif_form(["prof", "t1"], by_lib=[("radarr", ["prof"])])
        self.assertIn("<form method=get action='/what-if' class=whatif><span class=wlab>move release group</span>", f)
        self.assertIn("<span class=wto>to</span>", f)
        self.assertNotIn("Each list holds", f)
        self.assertIn("form.whatif>span.wto{display:none}", S.CSS)


class OwnAppsWords(unittest.TestCase):
    """1.3.0 (opt-1018): a waiting download is said in its own app's words"""
    MUSIC = {"instance": "music", "app": "lidarr", "downloadId": "AB12", "artistId": 4, "title": "Made Up Band",
             "release": "Made.Up.Band-Album-FLAC", "protocol": "usenet", "category": "needs_you", "detail": "Has unmatched tracks"}

    def test_the_app(self):
        for want, r, libs in (("Lidarr", self.MUSIC, {}), ("Lidarr", {"instance": "lidarr"}, None),
                              ("Sonarr", {"instance": "tv"}, {"tv": {"app": "sonarr"}}), ("Radarr/Sonarr", {"instance": "x"}, {})):
            self.assertEqual(S.queue_app(r, libs), want)

    def test_music_names_lidarr_and_no_button_it_lacks(self):
        q = {"at": "2026-12-20T10:00:00", "rows": [self.MUSIC], "settings": {}}
        h = S.render_queue(q, {}, "cmd", libs={})
        row = h[h.index("Made.Up.Band"):]
        row = row[:row.index("</tr>")]
        self.assertIn("Import it in Lidarr: Activity → Queue → Manual Import.", row)
        self.assertIn(S._e("Lidarr isn't sure which album this is"), row)
        for no in ("Import…", "Radarr", "Sonarr"):
            self.assertNotIn(no, row)
        self.assertIn("Import by hand in Lidarr", h)

    def test_to_fix_starts_with_a_button_the_row_has(self):
        self.assertTrue(S.queue_fix_words("Radarr", True).startswith("Press Import…"))
        for app in ("Lidarr", "Sonarr"):
            w = S.queue_fix_words(app, False)
            self.assertNotIn("Import…", w)
            self.assertIn(f"in {app}: Activity → Queue → Manual Import", w)


if __name__ == "__main__":
    unittest.main()
