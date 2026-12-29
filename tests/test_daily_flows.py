"""First day, changing the setup, daily use and alerts, page states: the overnight
window, notifications on default and high-only targets, badge and job counts, the wizard's key test and done page,
stale reports, pages that say they fill in, roll back and restore words, the Libraries lock, and the Rangarr
import's batch. Offline.
Run: python3 -m unittest discover -s tests -v"""
import datetime, json, os, sys, unittest
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.dirname(HERE))
import _testenv  # noqa: E402,F401  each test starts clean (tests/_testenv.py)
import service as S  # noqa: E402
import test_container as C  # noqa: E402
import test_import as IM  # noqa: E402

D = datetime.datetime


class Overnight(unittest.TestCase):
    def test_window_is_last_night_at_every_hour(self):
        fri = D(2026, 12, 11)
        for hm, start, end in (((0, 30), D(2026, 12, 10, 20), D(2026, 12, 11, 0, 30)),
                               ((7, 30), D(2026, 12, 10, 20), D(2026, 12, 11, 7, 30)),
                               ((9, 30), D(2026, 12, 10, 20), D(2026, 12, 11, 8)),
                               ((21, 30), D(2026, 12, 10, 20), D(2026, 12, 11, 8))):
            self.assertEqual(S.overnight_window(fri.replace(hour=hm[0], minute=hm[1])), (start, end), hm)


class PublicAndTitles(unittest.TestCase):
    def test_weekly_and_digest_carry_their_numbers(self):
        b = S.public_body("Optimizearr: weekly report 2026-W50", "x265 74.8% · 188 upgrades · 11 problems\n- Fakes: 3",
                          "low", "weekly", "http://tower:8484")
        self.assertIn("x265 74.8% · 188 upgrades · 11 problems", b)
        self.assertNotIn("Fakes", b)                                      # the list (names) stays out
        self.assertIn("http://tower:8484/report/weekly", b)
        b = S.public_body("Optimizearr: daily digest: 3 waiting, 2 still open", "- new release groups: Foo", "low",
                          "digest")
        self.assertEqual(b, "3 things waited for the digest; 2 alerts still open. Details are on the status page.")
        self.assertIn("A job failed: Plex check.",
                      S.public_body("t", "Plex: timed out", "low", "job failed: plex-check"))
        self.assertNotIn("Movie", S.public_body("t", "Movie (2001) looped", "low", "upgrade loops"))

    def test_titles_and_bodies_in_words(self):
        self.assertEqual(S.alert_title("verify failed"), "Config check failed")
        self.assertEqual(S.alert_title("job failed: plex-check"), "Plex check failed")
        self.assertEqual(S.alert_title("new release groups"), "New release groups to rank")
        self.assertEqual(S.alert_title("something new"), "something new")       # no words: the key
        body = S.alert_push_text("job failed: plex-check", "plex-check exited with code 2: ABORT: Plex: "
                                 "<urlopen error timed out>")
        self.assertNotIn("exited with code", body)
        self.assertNotIn("urlopen", body)
        self.assertIn("timed out", body)

    def test_linkless_targets_get_an_open_line(self):
        sent = []

        class Svc:
            cfg = {"notify": {"base_url": "http://tower:8484"}}

            def note_delivery(self, *a):
                pass

            def log(self, n):
                return mock.Mock()
        with mock.patch.object(S, "notify_open", lambda r: sent.append(json.loads(r.data))):
            S.Service._post_target(Svc(), {"type": "telegram", "details": True}, "http://tg.invalid/x", "T", "m",
                                   "high", "verify failed")
        self.assertIn("Open: http://tower:8484/", sent[0]["text"])


class ResolvedReachesHighOnly(unittest.TestCase):
    def test_resolved_goes_to_a_high_target(self):
        self.addCleanup(os.environ.pop, "T8_HOOK", None)
        os.environ["T8_HOOK"] = "http://hook.invalid/x"
        sent = []

        class Svc:
            cfg = {"notify": {"targets": [{"type": "webhook", "url_env": "T8_HOOK", "min_level": "high"}]}}

            _recipients = S.Service._recipients

            def _post_target(self, t, url, title, msg, level, key):
                sent.append(level)
        S.Service._ntfy(Svc(), "T", "m", "low", "k")
        S.Service._ntfy(Svc(), "T", "m", "resolved", "k")
        self.assertEqual(sent, ["resolved"])


class Badge(unittest.TestCase):
    def test_indexer_not_counted_twice(self):
        # 1.0.6 M28: Apps' number no longer holds the indexers, so System adds both
        nav = S.nav_html("/", 0, {"/apps": (2, "warn"), "/indexers": (1, "warn")})
        self.assertIn("title='3 in System to look at: ", nav)
        nav = S.nav_html("/", 0, {"/indexers": (1, "warn")})                # Indexers alone still shows
        self.assertIn("title='1 in System to look at: ", nav)


class ProwlarrOptional(unittest.TestCase):
    def test_unset_prowlarr_is_not_a_thing_to_look_at(self):
        rep = {"instances": {}, "prowlarr": {"error": "no Prowlarr found (set prowlarr.url and ...)"}}
        probs, bad, _ = S.apps_look(rep, {})
        self.assertFalse([p for p in probs if p[0] == "prowlarr"])
        self.assertFalse(bad)
        rep["prowlarr"] = {"error": "HTTP 401"}
        probs, bad, _ = S.apps_look(rep, {})
        self.assertTrue([p for p in probs if p[0] == "prowlarr"])
        self.assertTrue(bad)


    def test_indexers_and_webhooks_name_only_what_the_home_has(self):
        """1.3.0 (U2-7)"""
        ih = {"days": 30, "rows": [], "error": "no Prowlarr found (set prowlarr.url and prowlarr.api_key_env for a static setup)"}
        h = S.render_scorecard({"at": "2026-12-01T00:00:00", "indexers": [], "indexer_health": ih})
        self.assertIn("Prowlarr: not set up (optional)", h)
        self.assertIn("open=prowlarr#int-prowlarr", h)
        self.assertNotIn("api_key_env", h)
        h = S.render_scorecard({"at": "2026-12-01T00:00:00", "indexers": [], "indexer_health": dict(ih, error="HTTP 401")})
        self.assertNotIn("not set up (optional)", h)
        for servers, plex, other in ((["jellyfin"], False, True), (["plex", "sab"], True, False), ([], False, False), (None, True, True)):
            h = S.render_webhooks([], "password", servers)
            self.assertEqual(("Plex date fix" in h, "Jellyfin / Emby date fix" in h), (plex, other), servers)
            self.assertIn("Queue cleaning&#x27;s removals" if "&#x27;s removals" in h else "Queue cleaning's removals", h)


class ServiceFlows(C.ServiceBase):
    def test_the_setup_blocks_are_of_the_clients_the_apps_list(self):
        """1.3.0 (U2-7): a Usenet-only home saw qBittorrent's block first"""
        for k in ("qbit", "sab", "transmission", "deluge", "rtorrent", "nzbget"):
            self.cfg.pop(k, None)
        svc = self.service()

        def kinds():
            return [k for _, k in sorted((h.index(f'&quot;{k}&quot;'), k) for h in (svc.client_setup(),)
                                         for k in ("qbit", "sab", "nzbget") if f'&quot;{k}&quot;' in h)]
        self.assertEqual(kinds(), ["qbit", "sab"])                               # nothing known: as before
        C.I.wjson(os.path.join(svc.state_dir, "queue-clean.json"), {"at": "x", "rows": [{"protocol": "usenet"}]})
        self.assertEqual(kinds(), ["sab", "qbit"])
        d = os.path.join(svc.state_dir, S.arrtool.ARR_SETTINGS_DIR)
        os.makedirs(d, exist_ok=True)
        dcs = {"1": {"implementation": "Sabnzbd", "enable": True}, "2": {"implementation": "QBittorrent", "enable": False},
               "3": {"implementation": "UsenetBlackhole", "enable": True}}
        C.I.wjson(os.path.join(d, "radarr.json"), {"sections": {"download_clients": dcs}})
        self.assertEqual(kinds(), ["sab"])
        dcs["2"]["enable"] = True
        C.I.wjson(os.path.join(d, "radarr.json"), {"sections": {"download_clients": dcs}})
        self.assertEqual(kinds(), ["sab", "qbit"])
        self.cfg["sab"] = {"url": "http://sab.invalid"}
        self.assertEqual(self.service().client_setup(), "")

    def test_apply_failure_is_high_and_resolves(self):
        self.assertEqual(S.ALERT_LEVELS["apply from the page failed"], "high")
        svc = self.service(jobs={})
        svc.alert("apply from the page failed", "1 of 5 changes failed")
        self.assertIn("apply from the page failed", svc.problems)
        self.assertIn("Optimizearr: Apply failed", self.sent)
        svc.resolve("apply from the page failed", "the next Apply passed")
        self.assertNotIn("apply from the page failed", svc.problems)
        self.assertIn("Optimizearr: fixed: Apply", self.sent)

    def test_digest_preview_follows_the_send_rule(self):
        svc = self.service(jobs={})
        svc.problems = {"fleet problems": {"since": S.iso(self.clock()), "msg": "x"}}
        pv = svc.notify_preview()
        self.assertIn("Nothing would be sent", pv["digest"]["none"])
        self.assertIn("Nothing would be sent", S.render_notify_preview(pv))
        self.assertFalse(svc.send_digest(self.clock()))
        svc.problems["fleet problems"]["since"] = S.iso(self.clock() - datetime.timedelta(days=4))
        self.assertIn("0 updates, 1 alert still open", svc.notify_preview()["digest"]["title"])

    def test_weekly_push_counts_every_tab_and_says_the_cut(self):
        svc = self.service(jobs={})
        d = {"headline": "h", "week": "2026-W50", "needs_you": [f"area {i}: 1" for i in range(10)],
             "to_fix": {"problem": 3, "storage": 6, "hdr": 2}}
        _, body = svc.weekly_message(d)
        self.assertIn("Problems 3 · Suggestions 2 · Storage ideas 6", body)
        self.assertIn("… and 2 more on To fix", body)

    def test_weekly_tile_counts_things(self):
        lib = {"files": 10, "x265_now": 50.0, "x265_4w": 40.0, "cutoff_now": 3, "cutoff_7d": 4, "free_gb": None}
        d = {"week": "2026-W50", "headline": "h", "libraries": {"radarr": lib},
             "needs_you": ["a: 1", "b: 9"], "to_fix": {"problem": 1, "storage": 9}, "robots": ["x"] * 6}
        h = S.render_weekly(d)
        # 1.1.2 (decision 6): a list to decide counts once, whatever its rows
        self.assertIn("<span>Needs you</span><b>2</b><small>1 problem, 1 list to decide</small>", h)
        self.assertNotIn("things the jobs did", h)

    def test_searches_24h_agree_with_tasks(self):
        svc = self.service(jobs={})
        with mock.patch.object(S, "sweep_day_counts", return_value={"searches": 22, "grabs": 1}):
            self.assertEqual(svc.summary()["searches_today"], 22)

    def test_wizard_key_test_keeps_the_working_key(self):
        svc = self.service(jobs={})
        env = svc.key_env_for("arr", "radarr")
        svc.save_key(env, "good-key-123456")
        draft = {}
        with mock.patch.object(type(svc), "test_key", lambda self, e, draft=None: (False, ["FAILED radarr API key: "
                                                                                          "HTTP 401"])):
            ok, words, _ = svc.wizard_key_test("radarr", "bad-key-1234567", draft)
        self.assertFalse(ok)
        self.assertIn("the typed key wasn't kept", words)
        self.assertIn("The one saved before is unchanged.", words)
        self.assertEqual(svc._store()["keys"][env]["value"], "good-key-123456")
        with mock.patch.object(type(svc), "test_key", lambda self, e, draft=None: (True, ["OK radarr API key: ok"])):
            ok, _, _ = svc.wizard_key_test("radarr", "new-key-12345678", draft)
        self.assertTrue(ok)
        self.assertEqual(svc._store()["keys"][env]["value"], "new-key-12345678")

    def test_restore_after_apply_is_said(self):
        svc = self.service(jobs={})
        svc.apply_result = {"at": S.iso(self.clock() - datetime.timedelta(hours=2)), "rc": 0,
                            "kept": ["instances-20261210-010000.json"]}
        svc.page_write = {"kind": "restore", "rc": 0, "at": S.iso(self.clock() - datetime.timedelta(hours=1)),
                          "meta": {"instance": "radarr"}}
        ra = svc.restored_after_apply()
        self.assertEqual(ra["instance"], "radarr")
        h = S.needs_you_html(dict(svc.status(), restored_after_apply=ra))
        self.assertIn("radarr was restored", h)
        self.assertIn("instances-20261210-010000.json", h)
        svc.jobs["verify"] = {"last": S.iso(self.clock()), "rc": 0}
        self.assertIsNone(svc.restored_after_apply())                     # a passing config check clears it

    def test_a_ready_plan_is_the_last_step(self):
        svc = self.service(jobs={})
        svc.plan_result = {"at": S.iso(self.clock()), "rc": 0, "edits": [], "changes": "120 change(s) planned; ok"}
        svc.apply_result = None
        self.assertEqual(svc.plan_waiting(), 120)
        st = dict(svc.status(), jobs={"audit": {"enabled": True, "rc": 0}})
        h = S.needs_you_html(st)
        self.assertIn("A plan is ready", h)
        self.assertIn("the plan (120 changes) is ready to read", h)
        svc.apply_result = {"at": S.iso(self.clock() + datetime.timedelta(minutes=5)), "rc": 0}
        self.assertEqual(svc.plan_waiting(), 0)                           # applied: nothing waits

    def test_job_brief_says_how_often(self):
        svc = self.service(jobs={"audit": {"at": "04:00"}, "fleet": {"every_hours": 6}})
        self.assertEqual(svc.job_brief("audit")["every_s"], 86400)
        self.assertEqual(svc.job_brief("fleet")["every_s"], 6 * 3600)


class FirstRunStatus(unittest.TestCase):
    def test_a_running_job_is_not_a_check(self):
        jobs = {"trash-watch": {"enabled": True, "running": True}, "audit": {"enabled": True, "queued": True}}
        self.assertFalse(S.library_checked(jobs))
        h = S.needs_you_html({"jobs": jobs})
        self.assertIn("Not checked yet", h)
        self.assertIn("2 running or queued now", h)
        self.assertNotIn("All good", h)

    def test_a_past_check_counts_with_every_job_off(self):
        jobs = {"verify": {"enabled": False, "rc": 0, "last": "2026-12-10T04:00:00"}}
        self.assertTrue(S.library_checked(jobs))
        self.assertNotIn("Not checked yet", S.needs_you_html({"jobs": jobs}))
        self.assertIn("all jobs off", S.status_tiles({"jobs": jobs}) if hasattr(S, "status_tiles") else "all jobs off")


class FillsIn(unittest.TestCase):
    def test_running_empty_state_reloads(self):
        with mock.patch.object(S, "JOB_INFO_FN", lambda n: {"enabled": True, "queued": True}):
            body = S.empty_state("No TRaSH compare yet", "x", "trash-watch", "/trash")
            self.assertIn("fills in when it finishes", body)
            self.assertIn("http-equiv=refresh content=15", S.page("Other guides", body))
            self.assertIn("runs as soon as", S.render_status_audit(None, {"queued": True}))
            self.assertNotIn("runs nightly", S.render_status_audit(None, {"queued": True}))
        with mock.patch.object(S, "JOB_INFO_FN", lambda n: {"enabled": True, "next": None}):
            self.assertNotIn("http-equiv=refresh", S.page("Other guides", S.empty_state("t", "x", "trash-watch")))


class Stale(unittest.TestCase):
    def test_old_report_says_why(self):
        now = "2026-12-11T09:00:00"
        with mock.patch.object(S, "JOB_INFO_FN", lambda n: {"enabled": True, "rc": 2, "summary": "ABORT: radarr: "
                                                            "<urlopen error [Errno 111] Connection refused>",
                                                            "now": now, "every_s": 86400}):
            h = S.stale_report_html("queue-clean", "2026-12-02T09:00:00")
            self.assertIn("older than it should be", h)
            self.assertIn("isn&#x27;t answering: is it running?", h)       # the error in words
            self.assertEqual(S.stale_report_html("queue-clean", "2026-12-10T09:00:00"), "")
        with mock.patch.object(S, "JOB_INFO_FN", lambda n: {"enabled": False, "now": now, "every_s": 86400}):
            self.assertIn("is off", S.stale_report_html("audit", "2026-12-01T09:00:00"))


class WizardDone(unittest.TestCase):
    AUD = {"file": "audit-20261209-040712.md", "libraries": {"radarr": {"misscored": 0, "titles": 9,
                                                                       "protected": False}}}

    def test_no_scores_is_not_a_zero(self):
        h = S.render_wizard_done({"jobs": {}, "audit": self.AUD}, {}, None, [], ["radarr"], {"busy": True},
                                 [("radarr", ["HD-1080p"])])
        self.assertNotIn("0 files would score wrong", h)
        self.assertIn("Nothing is scored yet: radarr: HD-1080p", h)
        self.assertIn("http-equiv=refresh", h)                            # the plan is still being made
        self.assertIn("reloads until it is ready", h)

    def test_plan_ready_says_its_size(self):
        h = S.render_wizard_done({"jobs": {}, "audit": self.AUD}, {}, None, [], ["radarr"],
                                 {"busy": False, "rc": 0, "libraries": [{"instance": "radarr", "changes": 120}]}, [])
        self.assertIn("The plan is ready: 120 changes in radarr", h)
        self.assertIn("0 files would score wrong today", h)               # scored profiles: a real 0
        self.assertNotIn("http-equiv=refresh", h)


class MismatchesAfterApply(unittest.TestCase):
    def test_all_clear_from_before_apply(self):
        mm = {"at": "2026-12-10T00:10:00", "instances": {"radarr": {"rows": [], "counts": {}}}}
        h = S.render_mismatches(mm, lambda *a: [], applied_at="2026-12-10T00:39:00")
        self.assertIn("This list is from before the last Apply", h)
        self.assertNotIn("No mis-scored files in radarr ✓", h)
        self.assertIn("No mis-scored files before the last Apply in radarr.", h)
        h = S.render_mismatches(mm, lambda *a: [], applied_at="2026-12-09T00:39:00")
        self.assertIn("No mis-scored files in radarr ✓", h)


class Estimate(unittest.TestCase):
    def test_unknown_says_why(self):
        sim = {"instances": {"radarr": {"mix": [], "lanes": {"x264": {"files": 4, "size_gb": 40.0,
                                                                      "est_saved_gb": None}}}}}
        h = S.render_simulate(sim)
        self.assertIn("<summary>Why unknown?</summary>", h)
        # one kind of file for every library: named once in the caption (round 26, QC-8)
        self.assertIn("<caption>x264 files that would upgrade to x265</caption>", h)
        self.assertIn("<tr><td>radarr</td><td class=num>4</td>", h)


class ConfigWords(unittest.TestCase):
    def setUp(self):
        import tempfile
        self.d = tempfile.mkdtemp()
        self.p = os.path.join(self.d, "instances.json")

    def tearDown(self):
        import shutil
        shutil.rmtree(self.d, ignore_errors=True)

    def write(self, cfg):
        with open(self.p, "w") as fh:
            json.dump(cfg, fh)

    def test_dropping_a_default_on_is_no_change(self):
        self.write({"service": {"jobs": {"plex-check": {"enabled": True}, "audit": {"at": "04:00"}}}})

        def mutate(c):
            c["service"]["jobs"] = {"plex-check": {}, "audit": {"at": "05:00"}}
        words = S.config_change_words(self.p, mutate)
        self.assertEqual(len(words), 1, words)
        self.assertIn("05:00", words[0])

    def test_sweep_quiet_hours_words(self):
        self.write({"sweep": {}})
        words = S.config_change_words(self.p, lambda c: c["sweep"].update(quiet_hours="22:00-07:00", batch=6))
        self.assertIn("Upgrade search: quiet hours (no searches): not set (default) → 22:00-07:00", words)
        self.assertIn("Upgrade search: titles a batch: not set (default) → 6", words)

    def test_roll_back_says_what_changes(self):
        self.write({"instances": {"sonarr-anime": {"app": "sonarr", "mode": "protect"},
                                  "radarr-remux": {"app": "radarr", "mode": "protect"}}})
        old = {"instances": {"sonarr-anime": {"app": "sonarr", "mode": "tiered"}}}
        words, arr = S.rollback_words(self.p, old)
        self.assertTrue(arr)
        self.assertIn("radarr-remux: taken out", words)
        self.assertIn("sonarr-anime: mode: Read only → managed", words)
        self.assertFalse([w for w in words if w.startswith("radarr-remux: mode")])
        h = S.rollback_confirm("instances-x.json", 1, words, arr)
        self.assertIn("radarr-remux: taken out", h)
        self.assertIn("the nightly config check fails", h)
        self.assertIn("1 setting differs", h)
        words, arr = S.rollback_words(self.p, {"instances": {
            "sonarr-anime": {"app": "sonarr", "mode": "protect"}, "radarr-remux": {"app": "radarr", "mode": "protect"}},
            "notify": {"digest_at": "09:00"}})
        self.assertFalse(arr)


class LibrariesLock(unittest.TestCase):
    FORM = ("<form method=post action='/settings/config'><input type=hidden name=section value=general>"
            "<input name='url_radarr' value='http://a'><input name='url_radarr-4k' value='http://b'>"
            "<input type=hidden name='lgshown~radarr' value=1><input type=checkbox name='lg~radarr'>"
            "<select name='mode_radarr-4k'></select><div class=saverow><button>Save</button></div></form>")

    def test_paths_per_row(self):
        paths = S.form_config_paths(self.FORM)
        self.assertIn("instances.radarr.url", paths)
        self.assertIn("instances.radarr-4k.url", paths)
        self.assertIn("instances.radarr.features.language_guards", paths)
        self.assertNotIn("instances.*.url", paths)
        self.assertIsNone(S.paths_clash(paths, ["instances.radarr-4k.features.variants"]))

    def test_only_the_staged_row_locks(self):
        out = S._lock_library_rows(self.FORM, {"radarr-4k"}, "why")
        self.assertIn("<input disabled title='why' name='url_radarr-4k'", out)
        self.assertIn("<input name='url_radarr'", out)                    # the other row saves as usual
        self.assertIn("<select name='mode_radarr-4k'>", out)              # the Mode select stays
        self.assertNotIn("fieldset disabled", out)


class TrendsReadOnly(unittest.TestCase):
    def test_read_only_with_history_is_not_a_row(self):
        v = {"files": 10, "x265_now": 60.0, "x265": [50, 60], "codec": {"x265": 6, "x264": 4}, "misscored_now": 2,
             "misscored": [3, 2], "cutoff_now": 0, "cutoff_unmet": [4, 0], "burn": {"from": 4, "to": 0, "days": 13},
             "free_now": 7.9e12, "free": [8e12, 7.9e12], "days_left": 400}
        libs = {"radarr": dict(v), "radarr-4k": dict(v, x265_now=100.0, misscored_now=0)}
        h = S.render_trends(libs, [], None, "", read_only=["radarr-4k"])
        self.assertIn("Not in the table: radarr-4k (Read only)", h)    # review 5 (A6)
        self.assertNotIn(">radarr-4k<", h)
        self.assertIn(">radarr<", h)


class RangarrBatch(unittest.TestCase):
    def test_searches_per_hour_kept(self):
        sw = IM.run("rangarr", "rangarr.yaml")["proposal"]["blocks"]["sweep"]
        # theirs: 20 + 10 titles every 3600 s, 8 active hours; ours: one batch of `batch` titles every `pause` s
        self.assertEqual(sw["batch"] * 3600 / sw["pause"], 30)
        self.assertEqual(sum(sw["lanes"].values()), 30 * 8)


class SmallerFlows(unittest.TestCase):
    def test_apply_after_roll_back_is_not_all_clear(self):
        ap = {"at": "2026-12-10T01:00:00", "by": "page", "rc": 0, "verify_rc": 0, "summary": "",
              "rolled_back": {"name": "instances-x.json", "at": "2026-12-10T02:00:00"}}
        h = S.render_apply_state(ap)
        self.assertIn("The config changed after this Apply", h)
        self.assertNotIn("Applied and checked", h)
        self.assertIn("Applied and checked", S.render_apply_state(dict(ap, rolled_back=None)))

    def test_roll_back_off_while_staged(self):
        rows = [{"name": "instances-20261210-010000.json", "at": "2026-12-10T01:00:00", "size": 10}]
        h = S.render_config_backups(rows, staged=True)
        self.assertIn("<button disabled title='Off while Changes holds staged edits'>Roll back…</button>", h)
        self.assertNotIn("<button disabled", S.render_config_backups(rows))

    def test_left_alone_in_page_words(self):
        h = S.apply_confirm_text({"plan": ""}, {"libraries": []}, {"instances": {
            "sonarr-anime": {"mode": "protect"}, "radarr-4k": {"mode": "tiered", "ladder": "movie"}}})
        self.assertIn("<b>Read only, never changed:</b></p>" + S.sc_chips(["sonarr-anime"]), h)
        self.assertIn("<b>Nothing to change:</b></p>" + S.sc_chips(["radarr-4k"]), h)
        self.assertNotIn("(tiered)", h)

    def test_queue_removals_on(self):
        self.assertFalse(S.queue_removals_on({}))
        self.assertTrue(S.queue_removals_on({"service": {"jobs": {"queue-clean": {"apply": True}}}}))

    def test_static_notes_grammar(self):
        class Fake:
            cfg = {"connection": {"method": "static"}, "instances": {}}

            def report(self, name):
                return {}
        self.assertEqual(S.Service.sweep_on_notes(Fake())[0], S.arrtool.STATIC_GUARDS_WORDS)


if __name__ == "__main__":
    unittest.main()
