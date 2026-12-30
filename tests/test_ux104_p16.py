"""1.0.4 UX, package P16: Upgrade search (/search) and Why not.

- 1.F36 / 1.22: one state word for the pill, the answer line, Tasks and Status' tile; the normal waits (between runs,
  quiet hours, limit reached) are gray and said plainly; a safety check is named only when one holds the search.
- 1.23 / 3.F2: held, an error, paused, off, stopping or stopped by you: no hit rate, no time estimate; held says what
  to do with Open Changes, the check's own line folded. Tasks' Next: "after the config check passes".
- 2.F4 / 7.2 / 1.34: a check with nothing set is "not set up" (never "says wait", "(None)" or a key); the all-OK summary
  "Queue OK (9 of 25) · 3 need Unraid"; the cache tip only with the cache check in use.
- 3.9 / 7.2: caps say where each limit is set, keys on hover; 7.2's other pages keep their keys on hover.
- 1.F11: the Prowlarr budget's lead, "no limit", grab limits, indexers that never hold it, "-" failures.
- 3.10 empty Upgrade search log; 7.15+ext Off said once; 3.F11 About; 5.F4 Titles the search gave up on; 7.23 results.
- 7.1 / 7.14 / 3.F31: Why not in words, "Nothing to do" only for a normal wait, a way back, Check again and the log."""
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
from _bigdemo import big_demo, get, text  # noqa: E402
import test_adversarial as RV  # noqa: E402

SRC = _testenv.service_source()
VERIFY = "verify failed (VERIFY FAILED - the sweep is locked. Why: radarr: Some.Movie (and 2 more))"
ACT = {"days": 30, "libraries": {"radarr": {"searches": 50, "grabbed": 10}}}
MOVER_UNSET = {"guard": "mover", "state": "wait",
               "detail": "cannot check the mover (None): connection.mover_pid is not set"}


def setUpModule():
    global DEMO
    DEMO = big_demo()


def tearDownModule():
    DEMO.close()


def visible(h):
    """the words a reader sees: tags (and their title= hovers) taken out"""
    return re.sub(r"<[^>]+>", " ", h)


def st_for(state, reason="", **kw):
    sw = dict({"enabled": True, "state": state, "reason": reason, "targets": 100, "done": 40, "remaining": 60}, **kw)
    return {"sweep": sw, "sweep_day": {"searches": 48}}


class StateWords(unittest.TestCase):
    # (stored state, reason, extra sweep fields) -> (word, pill class, words in the answer line, Tasks' Next)
    CASES = [
        ("running", "", {}, "searching", "p-ok", "Searching now", "continuously while on"),
        ("waiting", "restarts at 06:00", {}, "between runs", "p-mut", "Between runs: it starts again by itself at 06:00",
         "at 06:00"),
        ("waiting", "quiet hours (01:00-07:00)", {}, "quiet hours", "p-mut", "Quiet hours until 07:00", "at 07:00"),
        ("waiting", "40 searches in the last 24 h (limit 40)", {}, "limit reached", "p-mut", "Limit reached: 40 "
         "searches a day", "as older searches age out"),
        ("waiting", "room for 13 searches at once, 19 searches in the last hour (limit 20), for sonarr Made Up Show S01", {},
         "making room", "p-mut", "Making room for sonarr Made Up Show S01", "as older searches age out"),
        ("waiting", "30 downloads queued (limit 25)", {}, "waiting on a safety check", "p-find",
         "Waiting on the download queue check", "when the check clears"),
        # held is amber: it waits on purpose (round 26, A14)
        ("error", VERIFY, {"blocked": VERIFY}, "held", "p-find", "Held: the config check failed",
         "after the config check passes"),
        ("stopped", "stopped from the status page; resumes after the next nightly config check passes", {},
         "stopped by you", "p-mut", "Stopped by you", "after the config check passes"),
        ("off", "turn it on under Settings → Schedule (it is off in the config)", {"enabled": False}, "off", "p-mut",
         "Off: it doesn't search until you turn it on", "off"),
    ]

    def test_a_wait_that_is_no_safety_check_keeps_the_indexer_tests_line(self):
        """1.2.2's line on the last indexer test and 1.2.3's "a limit is no safety check", in the same place"""
        line = "radarr: tested again at 14:05: 3 passed"
        for reason, shown in (("quiet hours (01:00-07:00)", False), ("2 of 3 radarr indexers are backing off (A, B)", True)):
            h = S.render_safety([], {"waiting_on": S.guard_of(reason), "waiting_since": "2026-12-20T10:00:00",
                                     "reason": reason, "retest": [line]})
            self.assertIn("Indexers of " + line, h)
            self.assertEqual("upgrade search waiting on" in h, shown, reason)

    def test_only_a_safety_check_is_called_one(self):
        """1.2.3: quiet hours, a limit and room for a costly title are no safety check: the table doesn't say so"""
        for state, reason, _x, word, *_r in self.CASES[1:6]:
            h = S.render_safety([], {"waiting_on": S.guard_of(reason), "waiting_since": "2026-12-20T10:00:00", "reason": reason})
            self.assertEqual("upgrade search waiting on" in h, word == "waiting on a safety check", reason)

    def test_an_outdated_config_check_is_said_before_the_room_it_makes(self):
        """1.2.3: as for the other normal waits (R2 S05-04): that check holds it at its next start"""
        st = st_for("waiting", self.CASES[4][1])
        with mock.patch.object(S, "verify_changed_now", lambda st: ["the settings"]), \
                mock.patch.object(S, "verify_changed_words", lambda *a: "The settings changed"):
            sn = S.sweep_now(st)
        self.assertEqual((sn["held"], sn["reasons"]),
                         (True, ["Held until the config check passes: the settings changed."]))

    def test_one_word_for_pill_answer_and_tasks(self):
        for state, reason, extra, word, pc, said, nxt in self.CASES:
            st = st_for(state, reason, **extra)
            w, plain, _d = S.sweep_reason_words(state, reason)
            self.assertEqual(w, word, (state, reason))
            self.assertIn(word, S.SWEEP_STATE_WORDS)
            self.assertIn(f"<span class='pill {pc}'>{S._e(word)}</span>", S.render_sweep_block(st), (state, reason))
            ans = S.search_summary_html(st, ACT)
            self.assertIn(S._e(said), ans, (state, reason))
            task = S.render_sweep_task(st)
            self.assertIn(f">{S._e(word)}</b>", task)
            self.assertIn(nxt, task, (state, reason))
            if word != "searching":
                self.assertNotIn("continuously", task, (state, reason))

    def test_normal_waits_are_gray_and_name_no_check(self):
        for reason in ("restarts at 06:00", "quiet hours (01:00-07:00)"):
            ans = S.search_summary_html(st_for("waiting", reason), ACT)
            self.assertNotIn("safety check", ans)
            self.assertIn("1 in 5", ans)                     # it goes on by itself: its pace stays
            task = S.render_sweep_task(st_for("waiting", reason))
            self.assertIn("<b class='mut'>", task)
            tiles = S.status_tiles(dict(st_for("waiting", reason), jobs={}))
            tile = tiles[tiles.index("href='/search#sweep'") - 30:]
            self.assertNotIn("tile warn", tile[:tile.index("</a>")])

    def test_stopped_states_have_no_rate_or_estimate(self):
        for state, reason, extra in (("error", VERIFY, {}), ("paused", "nightly verify", {}),
                                     ("off", "", {"enabled": False}), ("error", "STOP: queue not read", {}),
                                     ("stopped", "stopped from the status page; x", {}),
                                     ("running", "", {"stop_requested": True})):
            st = st_for(state, reason, **extra)
            ans = S.search_summary_html(st, ACT)
            for no in ("1 in", "that's normal", "to go", "titles left", "not searched for yet"):
                self.assertNotIn(no, ans, (state, reason))
            block = S.render_sweep_block(st)
            self.assertNotIn("left at this pace", block, (state, reason))
            self.assertIn("40 of 100 titles searched so far", block)

    def test_held_says_what_to_do_and_folds_the_line(self):
        st = st_for("error", VERIFY, blocked=VERIFY)
        block = S.render_sweep_block(st)
        self.assertIn("<a class='btn small' href='/changes#plan'>Open Changes →</a>", block)
        self.assertIn("<b>What to do:</b>", block)
        self.assertIn("<details class=hfold><summary>The exact line</summary>", block)
        fold = block[block.index("The exact line"):]
        self.assertIn("VERIFY FAILED", fold)
        self.assertNotIn("VERIFY FAILED", visible(block[:block.index("The exact line")]))
        self.assertEqual(block[:block.index("The exact line")].count("Why:"), 1)

    def test_off_says_schedule_once(self):
        st = st_for("off", "", enabled=False)
        page = S.render_search({"at": "x", "lanes": {}}, st=st, activity=ACT)
        main = page[page.index("<main"):page.index("Why hasn't this title")]
        self.assertEqual(visible(main).count("Settings → Schedule"), 1, visible(main))

    def test_the_answer_line_is_not_said_twice(self):
        st = st_for("waiting", "quiet hours (01:00-07:00)")
        page = S.render_search({"at": "x", "lanes": {}}, st=st, activity=ACT)
        self.assertEqual(page.count("Quiet hours until 07:00"), 1)

    def test_a_check_not_set_up_names_its_button_and_holds_the_estimate(self):
        st = st_for("waiting", MOVER_UNSET["detail"])
        w, plain, detail = S.sweep_reason_words("waiting", MOVER_UNSET["detail"])
        self.assertEqual(w, "waiting on a safety check")
        self.assertIn("Waiting on the mover check: it isn't set up.", plain)
        self.assertNotIn("(None)", plain)
        self.assertNotIn("mover_pid", plain)
        block = S.render_sweep_block(st)
        self.assertIn("href='/settings?tab=general#guard-mover'>Set up the mover check →</a>", block)
        self.assertNotIn("1 in", S.search_summary_html(st, ACT))
        self.assertIn("once that check is set up", S.render_sweep_task(st))
        # the demo's "mover: …" lead (a guard name before the line) reads the same
        self.assertEqual(S.sweep_wait_unset("mover: " + MOVER_UNSET["detail"]), "mover")


class Safety(unittest.TestCase):
    def test_not_set_up_row(self):
        h = S.render_safety([MOVER_UNSET, {"guard": "queue", "state": "ok", "detail": "9 downloads in the queues "
                                                                                       "(limit 25)"}], {})
        row = h[h.index("<tr><td>mover</td>"):]
        row = row[:row.index("</tr>")]
        self.assertIn("<span class='pill p-find'>not set up</span>", row)
        self.assertNotIn("says wait", row)
        self.assertNotIn("the mover is running", row)
        self.assertIn(S._e("The search won't start until it is set or turned off."), row)
        self.assertNotIn("(None)", visible(row))
        self.assertNotIn("mover_pid", visible(row))
        self.assertIn("Settings → General → Safety checks →</a>", h)
        self.assertNotIn("General → Connection", h)

    def test_static_summary_counts_the_unraid_checks(self):
        why = "static connection: it needs the local or ssh-discovery connection"
        guards = [{"guard": g, "state": "n/a", "detail": why} for g in ("cache", "mover", "parity")]
        guards.append({"guard": "queue", "state": "ok", "detail": "9 downloads in the queues (limit 25)",
                       "checked": "12:00:00"})
        h = S.render_safety(guards, {})
        self.assertIn("<span class=ok>Queue OK (9 of 25)</span> <span class=mut>· 3 not running (cache, mover, parity): a static connection can't run them</span>", h)
        self.assertNotIn("of 1 OK", h)
        self.assertNotIn("mover runs", h)                     # no cache tip: the cache check isn't in use
        self.assertNotIn("<code>sweep.disk_guards</code>", h)
        guards[0] = {"guard": "cache", "state": "ok", "detail": "cache is 41% full", "checked": "12:00:00"}
        self.assertIn("Unraid's mover runs", S.render_safety(guards, {}))


class CapsAndBudget(unittest.TestCase):
    def test_caps_say_where_each_limit_is_set(self):
        h = S.render_search_caps({"per_hour": 0, "last_hour": 3, "per_day": 0, "last_24h": 30,
                                  "lane_exclude_tags": {"cf_score": ["keep"]}})
        v = visible(h)
        self.assertNotIn("sweep.", v)
        self.assertIn("no overall cap: each kind has its own daily limit", v)
        self.assertIn("no hourly cap", v)
        self.assertIn("Where each limit is set", v)
        self.assertIn("title='Config file: sweep.max_searches_per_day'", h)
        self.assertIn("href='/settings?tab=schedule&amp;open=sweep#job-sweep'>Settings → Schedule</a>", h)
        self.assertIn("x265 below its best rank: keep", v)

    def test_lanes_table_says_where_set(self):
        page = S.render_search({"at": "x", "lanes": {"x264": {"per_day": None, "today": 2}}})
        self.assertIn("no daily limit", page)
        # 1.0.5: the fix kinds on Settings → Schedule (a field each), the upgrade kinds in the config file
        self.assertIn("The fix kinds' daily limits are set on <a href='/settings?tab=schedule&amp;open=sweep#job-sweep'>",
                      page)
        self.assertIn("The upgrade kinds' limits are set in <span title='Config file: sweep.lanes'>the config file", page)

    def test_budget_table(self):
        b = {"wait": None, "stop_share": 0.8, "indexers": [
            {"name": "Limited", "used": 85, "queries": 80, "limit": 100, "unit": "day", "share": 0.85,
             "failed_share": 0.25, "counts": True, "grabs": 9, "grab_limit": 10, "grab_share": 0.9},
            {"name": "Open", "used": 40, "queries": 0, "limit": None, "unit": "day", "share": None,
             "failed_share": 0.0, "counts": True, "grabs": 0},
            {"name": "Other", "used": 5, "queries": 5, "limit": 50, "unit": "hour", "share": 0.1,
             "failed_share": 0.0, "counts": False, "grabs": 1}]}
        h = S.render_budget(b)
        self.assertIn("Queries in the last 24 h from all apps", h)
        self.assertIn("The search waits at 80% of a query or grab limit", h)
        self.assertIn("Failed queries (24 h)", h)
        rows = {n: h[h.index(f"<td>{n}"):][:h[h.index(f"<td>{n}"):].index("</tr>")] for n in ("Limited", "Open", "Other")}
        self.assertIn("100 a day <span class=mut>(85% used)</span>", rows["Limited"])
        self.assertIn("10 a day <span class=mut>(90% used)</span>", rows["Limited"])
        self.assertIn("class='num bad'>25%", rows["Limited"])
        self.assertIn("no limit: never holds the search", rows["Open"])
        self.assertIn(">-</td>", rows["Open"])                      # nothing queried: no failure share
        self.assertNotIn("0%</td>", rows["Open"])
        self.assertIn("not used by the libraries searched", rows["Other"])
        self.assertIn("50 a hour", rows["Other"].replace("an hour", "a hour"))

    def test_arrtool_budget_carries_what_the_page_shows(self):
        class P:
            def get(self, path):
                if path == "/indexer":
                    return [{"id": 1, "name": "A", "enable": True, "fields": []}]
                return {"indexers": [{"indexerId": 1, "numberOfQueries": 0, "numberOfRssQueries": 12,
                                      "numberOfGrabs": 2}]}
        b = T.prowlarr_budget(P(), 0.8)
        self.assertEqual(b["stop_share"], 0.8)
        self.assertEqual((b["indexers"][0]["queries"], b["indexers"][0]["grabs"]), (0, 2))
        self.assertIsNone(b["wait"])


class PageWords(unittest.TestCase):
    def test_give_up_is_named_and_explained_when_empty(self):
        page = S.render_search({"at": "x", "lanes": {}, "give_up": []})
        self.assertIn("<h2>Titles the search gave up on <span class=mut>(0)</span></h2>", page)
        self.assertIn("Titles searched again and again, and nothing better came in", page)
        self.assertNotIn("Give up?", page)

    def test_result_words(self):
        self.assertEqual(S.SEARCH_RESULT_WORDS, {"searched": "asked Radarr/Sonarr to search",
                                                 "grabbed": "grabbed a better copy",
                                                 "nothing": "nothing good enough found"})
        h = S.render_recent_searches([{"title": "T", "instance": "radarr", "item": 1, "result": "nothing",
                                       "at": "2026-12-01T10:00:00"}])
        self.assertIn("nothing good enough found", h)

    def test_about_promises_only_buttons_the_page_has(self):
        lead, todo = S.PAGE_INTRO["Search"]
        self.assertNotIn("Unmonitor… it here", todo)
        self.assertIn("skip it for 90 days", todo)

    def test_empty_sweep_log_says_where_to_turn_it_on(self):
        with mock.patch.object(S, "tail", lambda *a, **k: []):
            h = S.render_logs("/nonexistent", job="sweep")
        self.assertIn("Settings → Schedule</a>", h)
        self.assertIn("after its first batch", h)
        self.assertNotIn("run it from Tasks", h)

    def test_other_pages_keep_keys_on_hover(self):
        for gone in ("<span class=mut>(quarantine.expire_days)</span>", "<small>(quarantine.expire_days)</small>",
                     "in the config file (fleet.pairs).", "later run (max_per_run).", "run (max_per_run)</td>",
                     "<code class=jkey>service.jobs."):
            self.assertNotIn(gone, SRC)
        with mock.patch.object(S, "ALLOWED_VERSIONS_FN", lambda: ()):
            h = S.version_note_html("radarr", "99.0.0")
        if h:
            self.assertNotIn("<code>", h)


class WhyNot(unittest.TestCase):
    def target(self, **kw):
        return dict({"lane": "cf_score", "season": "", "reason": "x265 below best", "skip": "", "streak": 0,
                     "lane_per_day": 10, "lane_today": 2,
                     "plan": {"at": "2026-12-13 03:00", "position": 41, "eligible": 300}}, **kw)

    def test_no_bracketed_verdict_and_lane_words(self):
        t = {"title": "X", "instance": "radarr", "id": 1, "monitored": True, "targets": [self.target()],
             "verdict": "due in the cf_score lane: number 41 of 300 in the last plan (2026-12-13 03:00)"}
        h = S.why_not_sentence(t)
        self.assertNotIn("cf_score", h)
        self.assertNotIn("(due in", h)
        self.assertIn("41st of 300 in the “x265 below its best rank” line", h)
        self.assertIn("Nothing to do", h)
        card = S.why_not_card(t, {}, {}, "/why-not", buttons=False)
        det = card[card.index("<details class=wndet>"):]
        self.assertNotIn(">cf_score<", det)
        self.assertIn("x265 below its best rank", det)

    def test_the_next_try_counts_the_overall_limit_too(self):
        """1.3.0 (F9-6): 41st in line"""
        for lane, both, want in ((10, None, "in about 5 days"), (10, 5, "in about 9 days"), (5, 10, "in about 9 days"), (None, 20, "in about 3 days"),
                                 (100, 50, "today or tomorrow"), (None, None, None), (None, 0, None)):
            h = S.why_not_sentence({"title": "X", "monitored": True, "targets": [self.target(lane_per_day=lane, all_per_day=both)]})
            self.assertEqual("the next try is" in h, want is not None, (lane, both))
            if want:
                self.assertIn(f"so the next try is {want} at the earliest.", h)

    def test_skipped_and_unmonitored_name_their_button(self):
        t = {"title": "X", "monitored": True,
             "targets": [self.target(skip="skipped by you, until you press Stop skipping")]}
        h = S.why_not_sentence(t)
        self.assertIn("<b>Stop skipping</b>", h)
        self.assertNotIn("Nothing to do", h)
        t = {"title": "X", "monitored": False, "targets": [self.target()]}
        h = S.why_not_sentence(t)
        self.assertIn("<b>Monitor…</b>", h)
        self.assertNotIn("Nothing to do", h)
        t = {"title": "X", "monitored": True, "targets": [self.target(skip="naming fix not applied")]}
        self.assertIn("href='/naming'", S.why_not_sentence(t))

    def test_off_the_list_says_why_in_words(self):
        cases = [("a protected library in sweep.protected_libraries: the sweep searches only its Missing and Cutoff "
                  "Unmet lists", "Read only"),
                 ("a protected library: the sweep never searches it (Read only here)", "never searches it"),
                 ("the sweep only searches tiered and add-on libraries; this one is in protect mode", "Read only"),
                 ("not a sweep target: nothing to upgrade or fetch under the current rules", "nothing to search for"),
                 ("not a sweep target: its profile 'HD' is a Keep variant, and sweep.skip_keep leaves Keep titles "
                  "alone", S._e("the upgrade search's Keep setting"))]
        for verdict, want in cases:
            h = S.why_not_sentence({"title": "X", "targets": [], "notes": [], "verdict": verdict})
            self.assertIn("It isn't on the upgrade search's list: ", h)
            self.assertIn(want, h, verdict)
            v = visible(h)
            self.assertNotIn("sweep.", v, verdict)
            self.assertNotIn("(" + verdict[:10], h)
            self.assertIn("Nothing to do", h)                               # 1.3.0: each ends with its step

    def test_near_misses_that_were_not_kept(self):
        """1.3.0 (F5-5): not "none", which reads as nothing was refused"""
        t = {"title": "X", "instance": "radarr", "id": 1, "monitored": True, "targets": [self.target()]}
        self.assertIn(">not recorded</span>", S.why_not_card(t, {}, {}, "/why-not"))
        t["targets"][0]["near_miss"] = {"at": "2026-12-05T02:05:00", "top": [{"title": "A", "score": 1}], "reasons": []}
        h = S.why_not_card(t, {}, {}, "/why-not")
        self.assertNotIn("not recorded", h)
        self.assertIn("1 rejected", h)

    def test_the_reason_is_said_once(self):
        """1.3.0 (F9-8)"""
        why, more = "its file isn't x264, and Radarr gave no score for it", "the hdr lane won't search it: x"
        t = {"title": "X", "instance": "radarr", "id": 1, "monitored": True, "targets": [], "notes": [why, more],
             "verdict": "not a sweep target: " + why}
        h = visible(S.why_not_card(t, {}, {}, "/why-not"))
        self.assertEqual((h.count("gave no score for it"), h.count("search it: x")), (1, 1))
        self.assertNotIn("<ul>", S.why_not_card(dict(t, notes=[why]), {}, {}, "/why-not", buttons=False))
        # several seasons with one reason stay named, and with a target the notes are the only place
        two = ["season 1: not monitored in Sonarr", "season 2: not monitored in Sonarr"]
        self.assertIn("seasons 1, 2: not monitored", S.why_not_card(dict(t, notes=two, verdict="not a sweep target: " + two[0]), {}, {}, "/why-not"))
        self.assertIn(S.why_words_html(why), S.why_not_card(dict(t, targets=[self.target()], verdict="due"), {}, {}, "/why-not"))

    def test_each_reason_off_the_list_ends_with_its_step(self):
        """1.3.0 (F9-5): every reason arrtool gives, each with a step of its own"""
        for note, step in (("season 1: it would be in the missing lane, which is off (sweep.lanes.missing is 0)", "give that kind of search a daily"),
                           ("its file isn't x264, and the cf_score lane is off (sweep.lanes.cf_score is 0)", "#job-sweep-pace"),
                           ("its profile 'HD' has upgrades turned off, so a search can't replace the file", "href='/profiles'"),
                           ("it has a tag in sweep.exclude_tags", "take that tag off"),
                           ("it has none of the tags in sweep.include_tags", "give it one of those tags"),
                           ("sweep.include_tags / exclude_tags are set and Radarr/Sonarr's tags couldn't be read", "Check again later"),
                           ("its file isn't x264, and Radarr gave no score for it", "Check again later"),
                           ("its file isn't x264, and its profile 'HD' scores no x265 tier", "tick its profile"),
                           ("season(s) 1 hold " + T.UNSAFE_SERIES, "href='/naming'"),
                           ("season 0 (specials): sweep.skip_specials is on", "unless you want specials"),
                           ("2 missing special(s) left out: sweep.skip_specials is on", "unless you want specials"),
                           ("season 2: not monitored in Sonarr", "monitor it in Sonarr"),
                           ("released in the last 3 day(s): left to RSS (sweep.release_grace_days)", "take new releases by themselves"),
                           ("not released yet as Radarr counts it (minimum availability: released)", "Nothing to do until it is out."),
                           ("its file scores 5,000, at or above the best tier its profile reaches (4,860): nothing to upgrade to", "Nothing to do."),
                           ("its file scores 4,800; the best tier its profile reaches is 4,860. The gain of 60 is under sweep.cf_score_min_gain (100)",
                            "Nothing to do."),
                           ("the hdr lane won't search it: x", "Its title page says")):
            t = {"title": "X", "monitored": True, "targets": [], "notes": [note], "verdict": "not a sweep target: " + note}
            h = S.why_not_sentence(t)
            self.assertIn(step, h[h.rindex("<span class=ln>"):], note)
            self.assertNotIn("sweep.", visible(h), note)
        gone = T.leaving_profile({"mode": "tiered", "delete_profiles": ["HD"]}, "HD")
        self.assertEqual(S.why_off_list_step({"verdict": "not a sweep target: " + gone}), "")       # it says it itself
        h = S.why_not_sentence(dict(t, monitored=False))                    # one step: the button's
        self.assertTrue(h.endswith("press <b>Monitor…</b> to change that.</span></p>"), h)

    def test_notes_keep_keys_on_hover(self):
        h = S.why_words_html("would be in the cf_score lane, which is off (sweep.lanes.cf_score is 0)")
        self.assertIn("title='Config file: sweep.lanes.cf_score is 0'", h)
        self.assertNotIn("sweep.", visible(h))
        self.assertIn("“x265 below its best rank” search", h)

    def test_result_page_keeps_a_way_back(self):
        res = {"query": "Heat", "titles": [{"title": "Heat", "instance": "radarr", "id": 1, "targets": []}]}
        h = S.render_why_not(res, title="Heat")
        self.assertIn("<a href='/search'>← Upgrade search</a>", h)
        self.assertIn("<a href='/why-not?title=Heat'>Check again</a>", h)
        self.assertIn("<a href='/system/logs?job=sweep'>Upgrade search log</a>", h)

    def test_sweep_waiting_note_in_words(self):
        res = {"query": "Heat", "titles": [], "sweep_waiting": "quiet hours (01:00-07:00)", "sweep_waiting_at": "x"}
        h = S.render_why_not(res, title="Heat")
        self.assertIn("Quiet hours until 07:00", h)
        self.assertIn("<section class=mut>The upgrade search's last entry", h)


class BigDemo(unittest.TestCase):
    """the states the big demo has: the mover check not set up, Prowlarr limits, a give-up, Why not"""

    def test_search_page(self):
        st, page = get(DEMO.port, "/search")
        self.assertEqual(st, 200)
        words = text(page)
        self.assertIn("Waiting on the mover check: it isn't set up.", words)
        self.assertIn("not set up", words)
        said = words.split("The exact line")[0] + words.split("Last 10 searches", 1)[1]    # the raw line is folded
        self.assertNotIn("(None)", said)
        self.assertNotIn("mover_pid", said)
        self.assertNotIn("Waiting for a safety check", words)
        self.assertNotIn("1 in 1 searches", words)               # held by a check nobody set up: no pace
        self.assertIn("Titles the search gave up on (1)", words)
        self.assertIn("Queries in the last 24 h from all apps", words)
        self.assertIn("no limit: never holds the search", words)
        self.assertIn("Where each limit is set", words)
        self.assertNotIn("(sweep.", words)
        self.assertIn("nothing grabbed", said)                 # 1.2.4: how each search ended, not only what was sent

    def test_tasks_row(self):
        st, page = get(DEMO.port, "/system/tasks")
        row = page[page.index("<section id=job-sweep>"):]
        row = row[:row.index("</section>")]
        self.assertIn("after two things: the config check passes", row)
        self.assertIn(", and the mover check is set up", row)
        self.assertNotIn("continuously", row)

    def test_why_not_page(self):
        # a title with an x264 file (the demo's Why not follows the title's own files since round 26)
        st, page = get(DEMO.port, "/why-not?title=The%20Dark%20Knight")
        self.assertEqual(st, 200)
        words = text(page)
        self.assertNotIn("(waiting:", words)
        self.assertIn("x264 files", words)
        self.assertIn("← Upgrade search", words)
        self.assertIn("Check again", words)
        self.assertIn("nothing grabbed", words)                # 1.2.4: how the search ended



class ReviewFixes(unittest.TestCase):
    """the review's findings on P16: held's way out by cause, no estimate while a check isn't set up, the exact
    unreadable-check readings only, a set-but-unreadable row, one word for the search's kinds, and the small words"""

    def held(self, reason):
        return S.render_sweep_block(st_for("error", reason, blocked=reason))

    def test_held_what_to_do_follows_the_cause(self):
        cases = [
            (VERIFY, "/changes#plan", "Open Changes", "Radarr/Sonarr's formats or scores differ from your config"),
            ("verify failed (VERIFY FAILED - the sweep is locked.)", "/changes#plan", "Open Changes",
             "Radarr/Sonarr's formats or scores differ from your config"),
            ("verify failed after Apply (radarr: configured but not reachable)", "/apps", "Open Apps",
             "a library didn't answer"),
            ("verify failed (STOP: environment variable RADARR_API_KEY not set)", "/settings?tab=keys",
             "Save the key on Settings → Keys", "a key the config check needs isn't saved"),
            ("verify failed (exit 2)", "/system/logs?job=verify&amp;level=error", "Config check log",
             "the config check stopped on an error"),
        ]
        for reason, href, label, words in cases:
            b = self.held(reason)
            self.assertIn(f"<a class='btn small' href='{href}'>{S._e(S.nav_words(label))}</a>", b, reason)
            self.assertIn(words, b, reason)
            if href != "/changes#plan":
                self.assertNotIn("Radarr/Sonarr's formats or scores differ from your config", b, reason)
                self.assertIn("href='/changes#plan'>Changes → Run plan</a>", b, reason)   # the second link

    def test_held_fold_has_only_the_line(self):
        b = self.held(VERIFY)
        fold = b[b.index("The exact line"):]
        self.assertNotIn("The check's own line", b)
        self.assertIn("<code>VERIFY FAILED - the sweep is locked.", fold)

    def test_a_check_not_set_up_shows_no_estimate_in_the_block(self):
        st = st_for("waiting", MOVER_UNSET["detail"], targets=300, done=20, remaining=280)
        st["sweep_day"] = {"searches": 100}
        block = S.render_sweep_block(st)
        self.assertNotIn("left at this pace", block)
        self.assertIn("20 of 300 titles searched so far.", block)
        # a real wait keeps its pace
        st2 = st_for("waiting", "30 downloads queued (limit 25)")
        self.assertIn("40 of 100 titles searched this round", S.render_sweep_block(st2))

    def test_only_the_exact_unreadable_readings_count(self):
        for raw, g in (("cannot read cache pool /mnt/pool: [Errno 2] No such file", "cache"),
                       ("cannot read the cache pool: sweep.cache_pool is not set (doctor lists your pools)", "cache"),
                       ("cannot check the mover (/host/run/mover.pid): /host/run is empty", "mover"),
                       ("mover: cannot check the mover (None): connection.mover_pid is not set", "mover"),
                       ("cannot read parity state (/x): [Errno 2] No such file", "parity")):
            self.assertEqual(S.sweep_wait_unset(raw), g, raw)
        for raw in ("cannot read radarr indexers (cache miss full)", "cannot read radarr health (HTTP 500: mover)",
                    "cannot read moviesfull queue (timed out)", "mover is running", "parity check is running"):
            self.assertEqual(S.sweep_wait_unset(raw), "", raw)
            w, plain, _d = S.sweep_reason_words("waiting", raw)
            self.assertNotIn("Safety checks", plain, raw)
            self.assertNotIn("cache pool check", plain, raw)
            self.assertNotIn("Set up the", S.render_sweep_block(st_for("waiting", raw)), raw)
            self.assertNotIn("once that check is set up", S.render_sweep_task(st_for("waiting", raw)), raw)

    def test_set_but_unreadable_says_check_its_path(self):
        raw = "cannot check the mover (/host/run/mover.pid): /host/run is empty (mount the host's /var/run there)"
        _w, plain, _d = S.sweep_reason_words("waiting", raw)
        self.assertIn("Waiting on the mover check: it can't be read. Check its path or mount", plain)
        self.assertNotIn("Pick one", plain)

    def test_safety_row_for_a_set_but_unreadable_check(self):
        for g in ({"guard": "mover", "state": "wait",
                   "detail": "cannot check the mover (/host/run/mover.pid): /host/run is empty"},
                  {"guard": "parity", "state": "wait", "detail": "cannot read parity state (/x): [Errno 2] No such"}):
            h = S.render_safety([g], {})
            row = h[h.index(f"<tr><td>{g['guard']}</td>"):]
            row = row[:row.index("</tr>")]
            self.assertIn("<span class='pill p-find'>can't be read</span>", row)
            self.assertNotIn("says wait", row)
            self.assertNotIn("the mover is running", row)
            self.assertNotIn("a parity check runs", row)
            self.assertIn("always, until it can be read or is turned off", row)
            self.assertIn(f"title='{S._e(g['detail'])}'", row)                 # the raw reading on hover
            self.assertNotIn("Errno", visible(row))

    def test_names_keep_their_capital(self):
        _w, plain, _d = S.sweep_reason_words("waiting", "Prowlarr: Example at 85% of its daily queries")
        self.assertIn("Waiting on a safety check: Prowlarr", plain)
        _w, plain, _d = S.sweep_reason_words("waiting", "30 downloads queued (limit 25)")
        self.assertIn("download queue check: 30 downloads", plain)

    def test_min_tier_key_has_words_and_modes_with_a_dash(self):
        self.assertEqual(S.why_words("below decisions.sweep_min_tier")[0], "below the lowest rank it grabs")
        w = S.why_off_list_words({"verdict": "the sweep only searches tiered and add-on libraries; this one is in "
                                             "rename-only mode"})
        self.assertIn("this one is rename-only", w)
        self.assertNotIn("nothing to upgrade or fetch", w)

    def test_one_word_for_the_search_kind(self):
        page = S.render_search({"at": "x", "lanes": {"x264": {"per_day": None, "today": 2}},
                                "give_up": [{"key": "radarr:1:", "lane": "x264", "streak": 6}],
                                "snoozed": [{"key": "radarr:2:", "lane": "missing", "next": 9999999999}]})
        for bad in ("<th>lane</th>", "<th>what</th><th>searched", "Cutoff lane"):
            self.assertNotIn(bad, page)
        self.assertIn("<th>kind</th><th>what it looks for</th><th title='Titles each kind searched in the 24 h before this search report'>titles searched</th>", page)
        self.assertNotIn("<th>search</th>", SRC[SRC.index("def why_not_card"):SRC.index("def why_not_card") + 6000])

    def test_small_words(self):
        h = S.render_safety([{"guard": "cache", "state": "n/a", "detail": "static connection: needs Unraid"}], {})
        self.assertIn("title='Config file: sweep.disk_guards'", h)
        self.assertNotIn("code.jkey", S.CSS)
        self.assertIn("(each run takes a set number, set in the config file)", SRC)
        self.assertNotIn("(a run takes a", SRC)

    def test_status_tile_and_banner_for_a_check_not_set_up(self):
        st = dict(st_for("waiting", MOVER_UNSET["detail"]), jobs={})
        st["sweep"]["waiting_on"] = "mover"
        tiles = S.status_tiles(st)
        tile = tiles[tiles.index("href='/search#sweep'"):]
        tile = tile[:tile.index("</a>")]
        # round 26 C4: the big value is one word, what it waits on goes on the small line
        self.assertIn("<b>waiting</b><span>on the mover check: not set up</span>", tile)
        self.assertNotIn("on mover", tile)

    def test_budget_hour_words(self):
        h = S.render_budget({"wait": None, "stop_share": 0.8, "indexers": [
            {"name": "Hourly", "used": 5, "queries": 5, "limit": 50, "unit": "hour", "share": 0.1, "counts": True}]})
        self.assertIn("50 an hour", h)
        self.assertNotIn("a hour", h)


class SearchReportBudget(RV.Base):
    def test_search_report_marks_indexers_the_libraries_dont_use(self):
        # 1.F11: the search-report job counts only the indexers the libraries searched use, as the sweep does
        seen = {}

        class P(T.Client):
            def __init__(self):
                pass

        def budget(pcli, share=0.8, now_ts=None, used_ids=None):
            seen["used"] = used_ids
            return {"wait": None, "indexers": []}
        libs = {"radarr": (object(), "radarr", "5.0")}
        with mock.patch.object(T, "discover", return_value={}), \
                mock.patch.object(T, "prowlarr_client", return_value=(P(), "")), \
                mock.patch.object(T, "connect", return_value=libs), \
                mock.patch.object(T, "prowlarr_ids_used", return_value=({7}, "")) as ids, \
                mock.patch.object(T, "prowlarr_budget", side_effect=budget):
            self.model._pcli = None
            rc, out = self.run_cmd(T.cmd_search_report)
        self.assertEqual(rc, 0, out)
        rep = T.load_json(T.state_path(self.model, "search-report.json"), "x")
        self.assertEqual(seen.get("used"), {7}, (out, rep.get("budget")))
        self.assertIs(ids.call_args[0][1], libs)               # the libraries' clients, from connect

    def test_search_report_counts_every_indexer_when_the_libraries_cant_be_read(self):
        seen = {}

        class P(T.Client):
            def __init__(self):
                pass

        def budget(pcli, share=0.8, now_ts=None, used_ids=None):
            seen["used"] = used_ids
            return {"wait": None, "indexers": []}
        with mock.patch.object(T, "discover", return_value={}), \
                mock.patch.object(T, "prowlarr_client", return_value=(P(), "")), \
                mock.patch.object(T, "connect", side_effect=T.Abort("no library answered")), \
                mock.patch.object(T, "prowlarr_budget", side_effect=budget):
            self.model._pcli = None
            rc, out = self.run_cmd(T.cmd_search_report)
        self.assertEqual(rc, 0, out)
        self.assertIsNone(seen["used"])                        # fail closed: every indexer counts


if __name__ == "__main__":
    unittest.main()
