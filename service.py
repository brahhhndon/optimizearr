#!/usr/bin/env python3
"""
service.py - runs the hands-off parts of arrtool.py on a schedule and serves the status page
(it reads by default; anything it changes needs a login and a confirm).

    python3 service.py --config /config/instances.json

Jobs (verify, drift, audit, groups-report, repair-imports, queue-clean, upgrade-report, import-check, trash-watch,
dict-watch, search-report, requests-audit, usenet-audit, and weekly hdr-audit, group-audit, sub-audit,
storage-audit and watch-audit) run
as `arrtool.py <cmd>` subprocesses, one at a time.
The upgrade search, when enabled, is one long `arrtool.py sweep --apply`, restarted after it ends cleanly and left stopped
(with an alert) when it ends on an error. Nightly verify first asks the upgrade search to stop (sweep.stop), waits for it,
and only restarts it if verify passed.

Nothing scheduled applies format or profile changes, renames or restores; the page's Apply button applies a plan it
has just shown, behind the login and a confirm page (docs/write-gates.md, "Formats and profiles"). The scheduled writers are the upgrade search,
repair-imports and queue-clean, each only after the owner turns it on in the config (queue-clean's `apply`, which the
service holds back while the config can't be read or the last verify failed). The page is for the LAN; set
OPTIMIZEARR_TOKEN to protect it when it is reachable from elsewhere. plex-addedat also writes, to Plex only (its
date-added fixes) and leaving-soon (its "Leaving Soon" collection), once turned on; they and repair-imports are held
while the config can't be read. The page's other writes are "Stop sweep after this batch", staging edits in /config/pending/ and queueing a read-only plan.

Standard library only, like arrtool.py.
"""
import argparse, ast, collections, contextlib, copy, csv, datetime, errno, hashlib, html, http.server, ipaddress, json, os, pickle, re, shlex, shutil, signal, subprocess, sys
import base64, concurrent.futures, gzip, hmac, inspect, io, itertools, secrets, socket, stat, tempfile, threading, time, traceback, unicodedata, urllib.parse, urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import arrtool  # noqa: E402
import statedb  # noqa: E402  the state database (1.1.0); every call falls back to the files
import importlib.machinery  # noqa: E402  _load_part: each part's compiled .pyc, as an import uses its own


# 1.1.0: the code lives in service_parts/, one file per area of the page, run in the order of the _load_part lines below
# into this module's own namespace. It stays one module: service.X, mock.patch("service.X") and a pickle reach every
# part as before, a traceback names the part's file and line, and each part loads from its .pyc the way an imported
# module does (the image compiles them at build time). tests/_testenv.service_source() joins them back into one text.
def _load_part(name):
    path = os.path.join(HERE, "service_parts", name + ".py")
    exec(importlib.machinery.SourceFileLoader("service_parts." + name, path).get_code("service_parts." + name),
         globals())


_load_part("01_helpers")
class Service:
    def __init__(self, config_path, runner=None, clock=datetime.datetime.now, notifier=None, overlay_path=None,
                 safe_mode_ok=False):
        self.config_path = os.path.abspath(config_path)
        self.overlay_path = overlay_path or os.path.join(os.path.dirname(self.config_path), "overlay.json")
        # a config that won't load at start (main passes safe_mode_ok) no longer stops the service: it comes up
        # in safe mode on a stand-in config with every job off, so the page and Roll back… can be reached
        self.safe_mode = None                    # why the config was refused at start, or None
        self.restart_wanted = None               # safe mode: when the config loaded again (main then restarts)
        try:
            self.cfg, self.svc, derived = load_start_config(self.config_path)
        except (OSError, ValueError) as e:
            if not safe_mode_ok:
                raise
            self.safe_mode = arrtool.redact(str(e)).strip()[:SAFE_MODE_WHY_MAX] or type(e).__name__
            self.cfg = safe_mode_config(self.config_path)
            self.svc = service_config(self.cfg)
            derived = config_derived(self.cfg, self.svc)
        global SAFE_MODE_FN, REPORT_ONLY_FN
        SAFE_MODE_FN = self.safe_mode_info
        REPORT_ONLY_FN = self.report_only_on
        self.allowed_hosts = derived["allowed_hosts"]
        self.cfg = cfg_view(self.cfg)                # checked as read above; the pages read the view
        self.state_dir = os.path.expanduser(self.cfg.get("state_dir") or "~/arrtool-state")
        os.makedirs(os.path.join(self.state_dir, "logs"), exist_ok=True)
        # the zones this service has run in: a stored time without a zone reads in the one it was written in
        arrtool.zone_history_init(self.state_dir, record=True)
        self.clock = clock
        # job time limits count on this clock only: a wall clock that steps forward must not kill a job as timed out
        self.mono = getattr(clock, "mono", None) or time.monotonic
        self.side_retry, self.side_err = {}, {}     # tick's side tasks (digest, weekly...): retry time after an error
        self.last_wall = None                        # the last tick's clock: a jump back reschedules every job
        self.signaled = False                       # set by the SIGTERM handler, which does nothing else
        self.state_path = os.path.join(self.state_dir, "service.json")
        # optional page token, from the environment only; never written, logged or shown
        self.token = (os.environ.get(TOKEN_ENV) or os.environ.get(TOKEN_ENV_OLD) or "").strip() or None
        arrtool.add_secret(self.token)         # never in a log or on a page, even inside an error's text
        self.secrets_path = arrtool.secrets_path(self.config_path)
        self.secrets_lock = threading.Lock()
        self.setup_lock = threading.Lock()
        self.key_test_lock = threading.Lock()
        self.key_runner = self._run_key_test
        global PAGE_AUTH_FN, NAV_OFF_FN, JOB_INFO_FN, KEY_ENV_FN, VERIFY_STALE_FN
        PAGE_AUTH_FN = self.auth_kind          # read per page: deleting the password takes effect at once
        VERIFY_STALE_FN = self.verify_stale
        KEY_ENV_FN = self.key_env_for
        global STAGED_FN
        STAGED_FN = lambda: len(self.pending_edits())    # noqa: E731  how many (0: none)
        global ALLOWED_VERSIONS_FN
        ALLOWED_VERSIONS_FN = lambda: allowed_versions(self.cfg)   # noqa: E731
        global SAVED_SECRET_FN
        NAV_OFF_FN, JOB_INFO_FN, SAVED_SECRET_FN = self.off_pages, self.job_brief, self.saved_secret
        global THEME_FN, TOOLBAR_STATE_FN
        THEME_FN, TOOLBAR_STATE_FN = self.ui_theme, self.toolbar_state
        self.config_write_lock = threading.Lock()
        self.proxy_seen = None
        self.proxy_untrusted = None          # (proxy address, when): in memory only, for the status page
        st = {}
        if os.path.exists(self.state_path):
            try:
                with open(self.state_path) as fh:
                    st = json.load(fh)
            except (OSError, ValueError):
                st = {}
        self.runner = runner or Runner([sys.executable, ARRTOOL])
        if self.safe_mode:
            self.runner = SafeModeRunner(self.safe_mode)       # belt and braces: tick runs nothing in safe mode
        self.config_dir = os.path.dirname(self.config_path)
        # an old full copy of the tier data (what a rank move saved before rank-moves.json): read until the owner
        # applies its conversion, never dropped silently
        self.tiers_copy = os.path.join(self.config_dir, "tiers.json")
        self.moves_path = os.path.join(self.config_dir, arrtool.RANK_MOVES_FILE)   # the owner's rank moves only
        self.pending_dir = os.path.join(self.config_dir, "pending")
        try:
            self.cfg_mtime = os.path.getmtime(self.config_path)
            self.cfg_stamp = config_stamp(self.config_path)
        except OSError:
            if not self.safe_mode:
                raise
            self.cfg_mtime = self.cfg_stamp = None             # unreadable: safe mode looks again every tick
        self.plan_result = st.get("plan")
        self.apply_result = st.get("apply")      # the last Apply from the page
        self.apply_req = None                    # (plan id, who) of the Apply waiting in the queue
        self.page_write = st.get("page_write")  # the last restore / naming step run from the page
        self.pw_req = None                       # the one waiting in the queue: {kind, args, meta, who}
        self.notifier = notifier or self._ntfy
        self.lock = threading.RLock()
        self.pending_lock = threading.RLock()    # stage/unstage/discard/plan snapshot: one at a time
        self.wizard_key_errs = {}               # step 5: {variable: why its key was refused}, never a value
        self.flash = collections.OrderedDict()  # error id -> message, so /changes?error= shows only our own text
        self.typed = collections.OrderedDict()  # id -> (block, {field: text}): a refused card's typed values
        self.logs = {}
        self.jobs = {n: dict((st.get("jobs") or {}).get(n) or {}) for n in JOB_ORDER}
        self.alerts = dict(st.get("alerts") or {})
        self.problems = dict(st.get("problems") or {})
        # the version that wrote the state: a different one (or none, from before 1.0.4) over results that exist is
        # an update. Its time is kept, so results without this version's "ver" stamp show as from before the update
        prev_ver = st.get("tool_version") if isinstance(st.get("tool_version"), str) else None
        self.ver_changed_at = st.get("ver_changed_at") if isinstance(st.get("ver_changed_at"), str) else None
        updated = prev_ver != arrtool.VERSION and any(isinstance(j, dict) and j.get("rc") is not None
                                                      for j in self.jobs.values())
        if updated:
            self.ver_changed_at = iso(clock())
        self.cfcache = None              # the running Cloudflare cache server (main() sets it), or None
        self.state_size = None
        self.proxy_seen = st.get("proxy_seen")
        self.proxy_last = st.get("proxy_last") or self.proxy_seen
        self.ignored = prune_ignored(st.get("ignored"), clock())
        self.fix_seen = dict(st.get("fix_seen") or {})
        self.digest = list(st.get("digest") or [])
        self.last_digest = st.get("last_digest") or iso(clock())
        self.last_weekly = st.get("last_weekly")
        self.update_info = st.get("update_check") if isinstance(st.get("update_check"), dict) else None
        self._update_running = False
        register_targets(self.cfg)
        self.queue = []
        self.manual = set()              # queued from the page's Run now
        self.queued_at = {}              # job -> when the schedule queued it
        self.run_now_at = {}
        self.queue_src = {}              # job -> what queued it ("Run now", "Run all out of date", a webhook...)
        self.running_src = None
        self.running_at = None           # when the running job started
        self.run_batch = None            # the last Run all: {"at", "kinds", "jobs"} (Tasks' queue panel)
        # when a saved key last tested OK (older missing-key failures are stale), kept across a restart
        self.key_ok_at = parse_iso(st.get("key_ok_at")) if isinstance(st.get("key_ok_at"), str) else None
        self.running = None
        now = self.clock()
        self.next = {n: next_run(self.job_spec(n), now, parse_iso(self.jobs[n].get("last")), n in CATCH_UP_JOBS)
                     for n in JOB_ORDER}
        sw = dict(self.cfg.get("sweep") or {})
        self.sweep_pause = int(sw.get("pause") or 900)
        self.config_error = None
        self.sweep = {"enabled": self.svc["jobs"]["sweep"].get("enabled") is True, "proc": None, "state": "off",
                      "reason": "", "started": None, "restart_at": now, "blocked": None, "user_stopped": False,
                      "user_stopped_at": None,
                      "stopping_for_verify": False, "wait_guard": None, "wait_since": None, "blocked_verified": 0,
                      "searches": collections.deque(st.get("sweep_searches") or [], maxlen=15)}
        hold = st.get("sweep_hold") if isinstance(st.get("sweep_hold"), dict) else {}
        if hold.get("user_stopped"):        # a Stop from the page outlasts a restart (a nightly backup stops it)
            self.sweep["user_stopped"] = True
            self.sweep["user_stopped_at"] = parse_iso(hold.get("user_stopped_at")) or now
        if isinstance(hold.get("blocked"), str) and hold["blocked"]:      # so does a sweep that stopped on an error
            self.sweep["blocked"] = hold["blocked"][:400]
            self.sweep["blocked_verified"] = float(hold.get("blocked_verified") or 0)
        self.shutdown_at = None
        self.whatif_lock = threading.Lock()
        self.simulate_lock = threading.Lock()    # the day-one estimate: its own lock, so /tiers never waits on it
        self.simulate_cache = None               # ([plan file, snapshot mtime], estimate)
        self.whatif_cache = {}
        self.ladder_cache = {}
        self.explain_lock = threading.Lock()
        self.explain_runner = self._run_explain
        self.act_runner = self._run_act if not self.safe_mode else self._safe_mode_act
        self.act_slots = threading.BoundedSemaphore(ACT_AT_ONCE)
        self.act_at, self.act_times = {}, collections.deque()
        self._ui_extras_init()
        # Prowlarr indexer id -> (when, do, value read back): Try it last…, Disable…, an Undo and Set the
        # suggested priorities… alike; laid over the Apps check and the scorecard until each reads Prowlarr again
        self.ix_acted = {}
        self.queue_acted = {}      # "instance:queue id" / "instance:download id" -> (when, what): the Queue page's marks
        self._webhook_init(st)
        self.sandbox_lock = threading.Lock()
        self.sandbox_cache = {}
        self.regex_runner = run_regex_child
        self.bundle_lock = threading.Lock()
        stop = self.stop_file
        if os.path.exists(stop):       # left over from a run that ended before reading it: it would stop the next one
            os.remove(stop)            # (a Stop from the page is kept in service.json's sweep_hold, not in this file)
        remove_tmp_leftovers([self.state_dir, os.path.dirname(self.config_path)])
        self._recheck_init()
        if updated:
            self.settle_after_update(prev_ver)
            if not self.safe_mode:
                self.queue_after_update(now)

    def settle_after_update(self, prev_ver):
        """once, on the first start of a new version: a report job whose last run exited 1 with its own headline
        found something; an older version may have counted it as failures (1.0.1). Its failure count goes back to 0
        and its "job failed" problem is closed quietly (no push: nothing was broken). The new version is then saved,
        so this runs only once per update"""
        now = self.clock()
        with self.lock:
            for n, j in self.jobs.items():
                if not job_found_something(n, j):
                    continue
                if _int(j.get("fails")):
                    j["fails"] = 0
                runs = j.get("runs")
                if isinstance(runs, list) and runs and isinstance(runs[-1], dict) and runs[-1].get("kind") == "failed" \
                        and runs[-1].get("rc") == 1:
                    runs[-1] = dict(runs[-1], kind="findings")
                key = f"job failed: {n}"
                if self.problems.pop(key, None) is not None:
                    self.alerts.pop(key, None)
                    self.log("service").write(f"{now:%m-%d %H:%M} after the update from {prev_ver or 'an older version'}"
                                              f": {key} closed (its last run found something; it didn't fail)\n")
        self.save()

    # -- safe mode
    def safe_mode_info(self):
        """for every page's banner: None, or {why, path, restarting}"""
        if not self.safe_mode:
            return None
        return {"why": self.safe_mode, "path": self.config_path, "restarting": bool(self.restart_wanted)}

    def _safe_mode_act(self, args, timeout, stdin=None):
        raise RuntimeError(said_with(SAFE_MODE_REFUSAL, f"safe mode: no command runs ({self.safe_mode})"))

    def _safe_mode_tick(self):
        """tick in safe mode: no job, upgrade search, webhook, digest or alert; only a look at the config file. Once
        it loads (Roll back…, or a fix by hand), restart_wanted is set and main restarts the service on it"""
        self.last_tick = time.monotonic()
        self.take_signal()
        with self.lock:
            self._maybe_reload(self.clock())

    def _safe_mode_recheck(self, now, force=False):
        try:
            m, stamp = os.path.getmtime(self.config_path), config_stamp(self.config_path)
        except OSError:
            m = stamp = None
        if not force and (m, stamp) == (self.cfg_mtime, self.cfg_stamp):
            return
        self.cfg_mtime, self.cfg_stamp = m, stamp
        try:
            load_start_config(self.config_path)
        except (OSError, ValueError) as e:
            why = arrtool.redact(str(e)).strip()[:SAFE_MODE_WHY_MAX] or type(e).__name__
            if why != self.safe_mode:
                self.safe_mode = why
                self.log("service").write(f"{now:%m-%d %H:%M} safe mode: the config is still refused: {why}\n")
            return
        if not self.restart_wanted:
            self.restart_wanted = now
            self.log("service").write(f"{now:%m-%d %H:%M} safe mode: the config loads again; the service restarts "
                                      "on it to leave safe mode\n")

    # -- config / paths
    def verify_ok(self):
        """the config check has passed (verified.json) and its last run didn't fail: the upgrade search may be
        turned on from the page"""
        last = self.jobs.get("verify") or {}
        return os.path.exists(os.path.join(self.state_dir, "verified.json")) and last.get("rc") in (None, 0)

    def keep_fixed_after(self, lines, end):
        """after a keep-fixed run: date_fix_libraries (this service's own config save: the model check and backup
        of every Settings save, journaled first), then one notice listing the run's changes, and a low alert for each
        switch that stood down"""
        done = [x.strip()[len("KEEP FIXED DONE:"):].strip() for x in lines if x.strip().startswith("KEEP FIXED DONE:")]
        stood = [x.strip()[len("KEEP FIXED STOOD DOWN:"):].strip() for x in lines
                 if x.strip().startswith("KEEP FIXED STOOD DOWN:")]
        try:
            added, stood_df = self.keep_fixed_date_fix(end)
        except Exception as e:                # noqa: BLE001  the arr switches' notice still goes out
            added, stood_df = "", []
            self.log("service").write(f"{end:%m-%d %H:%M} keep fixed: the date fix's libraries: "
                                      f"{arrtool.redact(str(e))[:200]}\n")
        if added:
            done.append(added)
        try:
            self.keep_fixed_record(added, end)
        except Exception as e:                # noqa: BLE001  the notice still goes out
            self.log("service").write(f"{end:%m-%d %H:%M} keep fixed: the decisions log: "
                                      f"{arrtool.redact(str(e))[:200]}\n")
        for s_ in stood + stood_df:
            self.alert("keep fixed stood down", SECRET_RX.sub("[redacted]", s_)[:400], "low")
        if done:
            self.alert("keep fixed", SECRET_RX.sub("[redacted]", "Keep it fixed " + "; ".join(done))[:400], "low")

    def keep_fixed_record(self, added, end):
        """after a keep-fixed run that changed something: each switch's changes in the decisions log (state "auto",
        Activity log's "your decisions") and the check behind each fix queued again, its rows saying "Fixed just
        now" (the single button's own re-check, RECHECK_ACTS)"""
        sws = keep_fixed_view(self, {})["switches"]
        entries = []
        for sw, (do, _) in KEEP_FIXED_RECHECK.items():
            rows = [r for r in (sws.get(sw) or {}).get("rows") or [] if r.get("state") == "set"]
            if not rows:
                continue
            words = arrtool.kf_summary_words(sw, rows)
            entries.append({"id": f"keepfixed:{sw}", "state": "auto", "fp": decision_fp([sw, iso(end)]),
                            "what": f"Keep it fixed: {words}"})
            self.recheck_after("act", do, refs=[{"scope": r.get("library"), "item": r.get("id"), "do": do}
                                                for r in rows])
        if added:
            entries.append({"id": "keepfixed:date_fix_libraries", "state": "auto",
                            "fp": decision_fp(["date_fix_libraries", iso(end)]), "what": f"Keep it fixed: {added}"})
            for srv in DATE_FIX_SERVER_WORDS:
                if f"the {srv} date fix" in added:
                    self.recheck_after("section", "integration", scope=srv, block=srv)
        decisions_record(self.state_dir, entries, end, via="keep-fixed")

    def keep_fixed_date_fix(self, now):
        """date_fix_libraries: add the libraries an arr newly feeds to the date fix's list, at most its cap a run.
        -> (the change in words, or "", [the servers it stood down for this run])"""
        cfg = self.cfg or {}
        st = _kf_cfg_state(self.state_dir)
        on = arrtool.keep_fixed_on(cfg, "date_fix_libraries")
        before = set(st["stood_down"])
        rows = date_fix_plan(cfg, media_known_libraries(self.state_dir), st, on)
        stood = [f"Date fix: newly fed libraries in {DATE_FIX_SERVER_WORDS.get(k, k)}"
                 for k in sorted(set(st["stood_down"]) - before)] if on else []
        todo = [r for r in rows if r["state"] == "would"][:arrtool.KEEP_FIXED_CAPS["date_fix_libraries"]]
        words = ""
        if on and todo and self.report_only_on():
            todo = []                         # Report only: the dry run's rows stand, the config is never saved
        if on and todo:
            jr = arrtool.Journal(os.path.join(self.state_dir, "journals", f"keep-fixed-{now:%Y%m%d}.jsonl"))
            add = {}
            for r in todo:
                add.setdefault(r["library"], []).append(r["id"])
            what = "Keep it fixed: date fix libraries: " + "; ".join(f"{k} + {', '.join(v)}" for k, v in add.items())
            for k, v in add.items():
                jr.write("", "CONFIG", f"{k}.sections", {"add": v}, None, phase="attempt", what=what[:200])

            def mutate(c):
                for k, v in add.items():
                    b = c.get(k)
                    if not isinstance(b, dict) or not isinstance(b.get("sections"), list) or not b["sections"]:
                        raise ValueError(f"{k}: the date fix's library list changed since this run read it")
                    have = {str(x).strip().lower() for x in b["sections"]}
                    b["sections"] = list(b["sections"]) + [t for t in v if t.strip().lower() not in have]
            try:
                backup = self.save_config(mutate, what)
            except (ValueError, OSError) as e:
                for k, v in add.items():
                    jr.write("", "CONFIG", f"{k}.sections", {"add": v}, None, phase="error",
                             error=str(e)[:200], what=what[:200])
                raise
            for k, v in add.items():
                jr.write("", "CONFIG", f"{k}.sections", {"add": v}, None, phase="ok", what=what[:200],
                         backup=backup or None)
                for t in v:
                    st["items"][f"{k}:{t.strip().lower()}"] = {"at": iso(now), "title": t}
            words = "added " + "; ".join(f"{', '.join(v)} to the {k} date fix's libraries" for k, v in add.items())
        tmp = os.path.join(self.state_dir, KEEP_FIXED_CONFIG_STATE)
        arrtool.write_json_atomic(tmp, st, indent=1, sort_keys=True)
        return words, stood

    def report_only_on(self):
        """Settings → General → Report only: no writer sends anything while it is on"""
        return arrtool.report_only_conf_on(self.cfg or {})

    def queue_apply_hold(self):
        """None when queue-clean may remove downloads this run; else why it runs report-only"""
        if self.job_spec("queue-clean").get("apply") is not True:
            return "report only: nothing is removed until you turn it on"
        if self.report_only_on():
            return REPORT_ONLY_HOLD
        if getattr(self, "config_error", None):
            return "removals paused: " + self.config_error
        last = self.jobs.get("verify") or {}
        if not last.get("passed") or last.get("rc") != 0:
            return "removals paused: no passing config check yet (it runs nightly and right after each Apply; or press Check config on Status)"
        if self.sweep.get("blocked"):
            # "not an upgrade" is the arr's verdict; with the live formats wrong it would blocklist good releases
            return "removals paused: the last config check failed, so the live formats may be wrong"
        return None

    def qbit_tag_apply_hold(self):
        """None when qbit-tag may add tags this run; else why it runs report-only"""
        if self.job_spec("qbit-tag").get("apply") is not True:
            return ("report only: no tag is added until you tick “add the tags” on its row on Settings → "
                    "Schedule")
        if self.report_only_on():
            return REPORT_ONLY_HOLD
        if getattr(self, "config_error", None):
            return "tagging paused: " + self.config_error
        if not arrtool.qbit_writes_conf(self.cfg or {})["any"]:
            return f"report only: {torrent_off_words(self.cfg)[0]} ({torrent_off_words(self.cfg)[1]})"
        return None

    def qbit_job_apply_hold(self, name):
        """None when qbit-signals / qbit-category may write this run; else why it runs report-only"""
        if self.job_spec(name).get("apply") is not True:
            return (f"report only: nothing is written until you tick “{APPLY_TICK[name][0].split(' (')[0]}” on its "
                    "row on Settings → Schedule")
        if self.report_only_on():
            return REPORT_ONLY_HOLD
        if getattr(self, "config_error", None):
            return "writes paused: " + self.config_error
        if not arrtool.qbit_writes_conf(self.cfg or {})["any"]:
            return f"report only: {torrent_off_words(self.cfg)[0]} ({torrent_off_words(self.cfg)[1]})"
        if name == "qbit-category" and not arrtool.category_moves_conf(self.cfg or {})["enabled"]:
            return ("report only: category moves are off (set in the config file: qbit_writes.category_moves, "
                    "docs/download-clients.md)")
        return None

    def _torrent_job_fix_items(self, add):
        """To fix → torrents: space-pause's held downloads, and qbit-signals' last report (report rows only: the tags
        themselves are the job's, and each run's Undo is listed with the other qBittorrent changes)"""
        def load(name):
            try:
                with open(os.path.join(self.state_dir, name), encoding="utf-8") as fh:
                    v = json.load(fh)
                return v if isinstance(v, dict) else {}
            except (OSError, ValueError):
                return {}
        sp = load(arrtool.SPACE_PAUSE_STATE)
        held = sp.get("paused") if isinstance(sp.get("paused"), dict) else {}
        if held:
            last = sp.get("last") if isinstance(sp.get("last"), dict) else {}
            add("torrents", None, "space-pause", f"{plural(len(held), 'torrent')} stopped while free space was low",
                f"since {self._ago(min((str(v.get('at') or '') for v in held.values() if isinstance(v, dict)), default=''))}"
                + (f" · {last.get('message')}" if last.get("message") else ""),
                # H5: the button is named only where the row has it
                "Pausing for low space starts them again once free space is back above its limit. "
                + ("Start the torrents paused for low space… starts them now (turning that pause off leaves them "
                   "stopped)." if arrtool.qbit_writes_conf(self.cfg or {})["any"] else
                   "To start them sooner, start them in the torrent client: there is no Start button here while "
                   "%s (turn them on at %s)." % torrent_off_words(self.cfg)),
                acts=[{"do": "qbit-space-resume", "target": "space", "label": "Start the torrents paused for low space…"}]
                if arrtool.qbit_writes_conf(self.cfg or {})["any"] else None,
                files=[str(v.get("name") or h) for h, v in sorted(held.items()) if isinstance(v, dict)][:200])
        sg = load(arrtool.SIGNALS_STATE)
        last = sg.get("last") if isinstance(sg.get("last"), dict) else {}
        rows = [r for r in last.get("rows") or [] if isinstance(r, dict)] if isinstance(last.get("rows"), list) else []
        for k in arrtool.SIGNAL_KINDS:
            rs = [r for r in rows if r.get("signal") == k and not r.get("has")]
            if not rs:
                continue
            tag = str(rs[0].get("tag") or "")
            ready = sum(1 for r in rs if r.get("ready"))
            try:
                checks = arrtool.signals_conf(self.cfg or {})["checks"]
            except Exception:                            # a config that doesn't load: no number, the row still shows
                checks = None
            wait = len(rs) - ready
            add("torrents", None, f"signal:{k}", f"{plural(len(rs), 'torrent')} {arrtool.SIGNAL_WORDS[k]}",
                # H5: the tag's name in quotes, and what the no-hardlink one means
                f"as of {self._ago(last.get('at'))}" + (f" · {ready} ready for the tag “{tag}”" + (
                    " (no hardlink)" if k == "nohl" else "") if ready else "") +
                (f" · {wait} seen {k if k != 'tracker_error' else 'with a tracker error'} so far: "
                 f"{'it is' if wait == 1 else 'they are'} tagged after "
                 + (f"{checks} runs in a row" if checks else "a few runs in a row") if wait else ""),
                # the job's name in quotes, never read as a verb; no place inside brackets inside brackets (D8)
                ("The \"Tag dead and unlinked torrents\" job tags these once it is on (Settings → Schedule) and %s "
                 "buttons are on (Settings → Integrations); until then it only reports.%s A tag changes nothing else: "
                 "filter by it in the torrent client and decide there." % (
                     "qBittorrent's" if torrent_off_words(self.cfg)[1] == QBIT_SWITCH_WHERE else "the client's",
                     "".join(f" {arrtool.DL_CLIENT_LABELS[k]} has no tags, so its torrents are only listed here."
                             for k in ("deluge", "rtorrent") if isinstance((self.cfg or {}).get(k), dict)))),
                # the no-hardlink row's own line, so the advice above is one band for every kind (§9.3); it names
                # the list that says why, never rows a filtered page may not show (H5)
                why=["A torrent with no library hardlink is either not imported, imported by copy, or left after an "
                     "upgrade: Duplicates and disk used twice (Storage ideas) says which."] if k == "nohl" else None,
                files=[f"{r.get('name')} · {r.get('why')}"[:240] for r in rs][:200],
                link=schedule_url("qbit-signals"), go="Open Schedule settings")   # V11: nav_words adds the →

    def job_timeout(self, name):
        """minutes a job may run before it is killed"""
        return float(self.job_spec(name).get("timeout_min") or JOB_TIMEOUT_MIN.get(name, JOB_TIMEOUT_DEFAULT))

    def job_spec(self, name):
        spec = dict(self.svc["jobs"].get(name) or {})
        if name == "repair-imports" and self.svc["jobs"]["sweep"].get("enabled") is True:
            spec["enabled"] = False                     # the upgrade search repairs imports itself every batch
        if name in ("repair-imports", "plex-snapshot", "plex-addedat", "leaving-soon", "media-snapshot",
                    "media-addedat", "detect-deletions", "mover-pause", "qbit-tag", "qbit-signals", "qbit-category",
                    "space-pause") and \
                spec.get("enabled") is not True:
            spec["enabled"] = False                     # writers (and their snapshot) run only when turned on
        return spec

    def tiers_legacy(self):
        """an old full copy of the tier data is in /config and its conversion to rank-moves.json isn't applied yet:
        it is still the tier data in use (a page from before rank-moves.json saved every rank move that way)"""
        return os.path.exists(self.tiers_copy) and not os.path.exists(self.moves_path)

    @property
    def data_path(self):
        """the tier data file in use: the image's (the owner's rank moves in rank-moves.json are laid on it when it
        loads), or an old full copy in /config until its conversion is applied"""
        return self.tiers_copy if self.tiers_legacy() else IMAGE_TIERS

    def flags(self, config=None, data=None, overlay=None, moves=None):
        config = config or self.config_path
        f = ["--config", config, "--overlay", overlay or self.overlay_path]
        data = data or (self.tiers_copy if self.tiers_legacy() else None)
        moves = moves or self.moves_path
        # arrtool reads rank-moves.json beside the config by itself: named only when it is another file (a plan made
        # from a staged instances.json still uses the live rank moves)
        same = os.path.abspath(moves) == os.path.join(os.path.dirname(os.path.abspath(config)), arrtool.RANK_MOVES_FILE)
        return f + (["--data", data] if data else []) + ([] if same else ["--rank-moves", moves])

    def live_tier_data(self):
        """the tier data in use, as every arrtool command loads it (the rank moves laid on)"""
        return arrtool.load_tier_data(self.data_path, self.moves_path)[0]

    def read_verified(self):
        """state/verified.json as a dict ({} when missing, unreadable or another shape: a hand edit never takes
        Status down)"""
        try:
            with open(os.path.join(self.state_dir, "verified.json")) as fh:
                ver = json.load(fh)
        except (OSError, ValueError):
            return {}
        return ver if isinstance(ver, dict) else {}

    def verify_stale(self):
        """True when the last passing config check vouched for another tool/data/config/overlay than the one on disk
        now (a Settings save, a staged change promoted, an update): the upgrade search refuses until a check passes
        again (arrtool's sweep compares the same desired_hash). False when it matches, no check passed, or the stamp
        has no hash (an older or hand-made one: nothing to compare); never fails a page"""
        h = self.read_verified().get("desired_hash")
        if not isinstance(h, str) or not h:
            return False
        key = [h]
        for p in (self.config_path, self.overlay_path, self.data_path, self.moves_path, arrtool.TOOL_PATH):
            try:
                st_ = os.stat(p)
                key.append((p, st_.st_mtime_ns, st_.st_size))
            except (OSError, TypeError):
                key.append((p, None))
        c = getattr(self, "_verify_stale_cache", None)
        if c and c[0] == key:
            return c[1]
        try:
            cur = arrtool.desired_hash(self.load_model())
            stale = cur != h
        except (arrtool.Abort, Exception):           # noqa: BLE001  a config that won't load says so elsewhere
            stale = False
        self._verify_stale_cache = (key, stale)
        return stale

    @property
    def verified_mtime(self):
        p = os.path.join(self.state_dir, "verified.json")
        return os.path.getmtime(p) if os.path.exists(p) else 0

    def _block(self, reason):
        self.sweep["blocked"] = reason
        self.sweep["blocked_verified"] = self.verified_mtime

    def _maybe_reload(self, now, force=False):
        """the config changed on disk (an applied change was promoted, or the owner edited it): pick it up. Called
        under self.lock (tick, and save_config through _quiet_lock): it replaces what tick and the page read.
        Everything is read and checked first; only a config that reads whole replaces the running one. In safe mode
        a config that loads is never swapped in: the service restarts on it (main)."""
        if getattr(self, "safe_mode", None):
            return self._safe_mode_recheck(now, force)
        try:
            m, stamp = os.path.getmtime(self.config_path), config_stamp(self.config_path)
        except OSError:
            return
        if not force and (m, stamp) == (self.cfg_mtime, getattr(self, "cfg_stamp", None)):
            return
        self.cfg_mtime, self.cfg_stamp = m, stamp
        try:
            with open(self.config_path, encoding="utf-8") as fh:
                try:
                    cfg = json.load(fh)
                except ValueError as e:
                    raise ValueError(f"{self.config_path} is not valid JSON: {e}") from None
            svc = service_config(cfg)
            derived = config_derived(cfg, svc)
        except (OSError, ValueError) as e:
            # keep running on the old settings, but nothing that removes or changes anything: the owner may have
            # been turning removals off when the edit went wrong
            self.config_error = f"config changed but can't be read: {e}"
            self.log("service").write(f"{now:%m-%d %H:%M} {self.config_error}; queue removals and the upgrade search are "
                                      "paused until it reads again\n")
            if self.sweep_alive():
                self.request_stop()
            self.alert("config unreadable", f"{self.config_error}. Queue removals and the upgrade search are paused; reports "
                       "keep running on the old settings until the file reads again.")
            return
        if self.config_error:
            self.resolve("config unreadable", "the config reads again")
        self.config_error = None
        if (cfg.get("cloudflare") or {}) != (self.cfg.get("cloudflare") or {}):
            self.log("service").write(f"{now:%m-%d %H:%M} the cloudflare block changed: restart the container to "
                                      "apply it (the Cloudflare cache reads it once, at start)\n")
        old_sweep = self.cfg.get("sweep")
        self.cfg, self.svc = cfg_view(cfg), svc
        self.allowed_hosts = derived["allowed_hosts"]
        self.sweep_pause = derived["sweep_pause"]
        enabled = derived["sweep_enabled"]
        if self.sweep["enabled"] and not enabled and self.sweep_alive():
            self.request_stop()
        elif enabled and self.sweep_alive() and (cfg.get("sweep") or {}) != (old_sweep or {}):
            # a running sweep read its settings once, at its start: tighter quiet hours or caps would not reach it.
            # It ends after its current search and starts again on the new ones after its pause.
            self.request_stop()
            self.log("service").write(f"{now:%m-%d %H:%M} the upgrade search block changed: the running sweep ends after its "
                                      f"current search and starts again with it in about "
                                      f"{max(1, self.sweep_pause // 60)} minutes\n")
        self.sweep["enabled"] = enabled
        for n in JOB_ORDER:
            if n not in self.queue and self.running != n:
                self.next[n] = next_run(self.job_spec(n), now, parse_iso(self.jobs[n].get("last")))
        self.log("service").write(f"{now:%m-%d %H:%M} config reloaded\n")
        self.cfg_reloaded_at = now          # a drift result from before this read the old config (drift_stale)
        self.check_live_config()

    def check_live_config(self):
        """the arrtool model check on the live file (what every job loads first): a hand edit it refuses opens a
        problem and keeps Setup's "Tell it about your libraries" open, instead of only failing each job. The
        service keeps the file it read; the jobs refuse it themselves."""
        try:
            arrtool.Model(data_path=self.data_path, config_path=self.config_path, overlay_path=self.overlay_path,
                          need_overlay=False, moves_path=self.moves_path)
            err = None
        except arrtool.Abort as e:
            err = str(e).replace("STOP: ", "", 1).strip() or "the config check failed"
        except Exception as e:                     # an odd shape the check didn't expect: still a refusal
            err = f"the config check failed: {type(e).__name__}: {e}"
        self.config_refused = err
        if err:
            self.log("service").write(f"{self.clock():%m-%d %H:%M} the config is refused: {err}\n")
            self.alert("config refused", f"{config_refusal_words(err, 'file')} Fix the file, or roll back to a "
                       "backup on Settings → General → Config backups; the page picks the edit up within a minute.")
        else:
            self.resolve("config refused", "the config passes its check")

    @property
    def stop_file(self):
        return os.path.join(self.state_dir, "sweep.stop")

    def log(self, name):
        lg = self.logs.get(name)
        if lg is None:      # setdefault: two threads asking at once share one RotatingLog (and so one lock)
            lg = self.logs.setdefault(name, RotatingLog(os.path.join(self.state_dir, "logs", f"{name}.log")))
        return lg

    # -- alerts
    def _ntfy(self, title, msg, level="low", key=None):
        """the legacy notify.ntfy_url: a private topic, so it gets the details (as before). A target with "only" (a
        household target: ["leaving soon"]) gets only alerts whose kind starts with one of them, and level
        "household" (_alert's push of a digest-level one) goes to those targets only. A resolved message goes to
        the targets its problem was sent to."""
        sent_to = None
        if level == "resolved":
            sent_to = (getattr(self, "_resolved_to", None) or {}).pop(key, None)
        for _tid, t, u, lvl in Service._recipients(self, level, key, sent_to):   # stand-in services in tests too
            self._post_target(t, u, title, msg, lvl, key)

    def _recipients(self, level, key, sent_to=None):
        """(target id, target, url, level to post) for every target a push of this level and key goes to. A
        resolved message goes to every target in sent_to (the ones its problem was pushed to), whatever their
        min_level; with no sent_to (a problem opened before it was kept) to every target a high push reaches."""
        out = []
        url = (self.cfg.get("notify") or {}).get("ntfy_url")
        if url and level != "household" and (level != "resolved" or sent_to is None or LEGACY_TARGET_ID in sent_to):
            out.append((LEGACY_TARGET_ID, {"type": "ntfy", "details": True}, url, level))
        for t in (self.cfg.get("notify") or {}).get("targets") or []:
            if not isinstance(t, dict):
                continue
            only = target_only(t)
            if not target_takes(t, key):
                continue
            if level == "household":
                if only is not None or t.get("requester"):
                    u = target_url(t)
                    if u:
                        out.append((target_id(t), t, u, "low"))
                continue
            if level == "resolved" and sent_to is not None:
                takes = target_id(t) in sent_to
            else:
                # with no record, a resolved message closes a problem that was pushed as high
                rank = LEVEL_RANK["high"] if level == "resolved" else LEVEL_RANK.get(level, 1)
                takes = rank >= LEVEL_RANK.get(t.get("min_level") or "low", 1)
            if takes:
                u = target_url(t)
                if u:
                    out.append((target_id(t), t, u, level))
        return out

    def _high_sent_to(self, key, before=()):
        """the targets a high push of key reaches now, added to before: kept on the problem so its resolved message
        goes to exactly those. Nothing while the key is muted or a custom notifier sends"""
        if self.muted(key) or getattr(self.notifier, "__func__", None) is not Service._ntfy:
            return list(before)
        return sorted(set(before) | {tid for tid, _t, _u, _l in self._recipients("high", key)})

    def _post_target(self, t, url, title, msg, level, key):
        n = self.cfg.get("notify") or {}
        base = str(n.get("base_url") or "").rstrip("/")
        body = msg if t.get("details") else public_body(title, msg, level, key, base)
        kind = str(t.get("type") or "ntfy").lower()
        if kind in LINKLESS_TARGETS and base.startswith(("http://", "https://")) and key != "weekly" \
                and level in ("high", "low", "resolved"):
            body += f"\nOpen: {base}/"
        try:
            r = notify_open(target_request(t, url, title, body, level, key, n.get("base_url")))
            self.note_delivery(kind, key, level, delivery_result(r))
        except Exception as e:     # the error text can carry the URL, whose path is the secret topic
            self.note_delivery(kind, key, level, delivery_result(None, e))
            self.log("service").write(f"{datetime.datetime.now():%m-%d %H:%M} {t.get('type') or 'ntfy'} failed: "
                                      f"{arrtool.redact(e)}\n")

    @contextlib.contextmanager
    def _quiet_lock(self):
        """self.lock, with every notification it causes held back until the lock is released: a push can take 20 s
        per target, and the page's requests wait on this lock. Nested uses send when the outermost one ends."""
        me = threading.get_ident()
        if getattr(self, "_defer_tid", None) == me:
            with self.lock:
                yield
            return
        try:
            with self.lock:
                self._defer_tid = me
                try:
                    yield
                finally:
                    self._defer_tid = None
        finally:
            with self.lock:
                out, self._outbox = list(getattr(self, "_outbox", [])), []
            for a in out:
                self._deliver(*a)

    def _send(self, title, msg, level, key):
        if getattr(self, "_defer_tid", None) == threading.get_ident():
            self._outbox = getattr(self, "_outbox", []) + [(title, msg, level, key)]
            return
        self._deliver(title, msg, level, key)

    def _deliver(self, title, msg, level, key):
        """an injected notifier (tests, or one set later) may take only (title, msg). A muted key (Settings →
        Notifications) is logged as muted and not sent."""
        if self.muted(key):
            self.note_delivery("-", key, level, "muted")
            return
        if getattr(self.notifier, "__func__", None) is not Service._ntfy:
            self.note_delivery("custom", key, level, "handed to the notifier")
        try:
            takes = "level" in inspect.signature(self.notifier).parameters
        except (TypeError, ValueError):
            takes = False
        if takes:
            self.notifier(title, msg, level=level, key=key)
        else:
            self.notifier(title, msg)

    def alert_level(self, key, default=None):
        """high pushes now (and says when it is resolved), low pushes quietly, digest waits for the daily digest.
        notify.levels moves any kind, also one whose caller names a level (default); "resolved" is not a level
        an alert can have"""
        over = ((self.cfg.get("notify") or {}).get("levels") or {})
        for k in (key, key.split(":")[0]):
            if over.get(k) in LEVEL_RANK and over.get(k) != "resolved" and key not in ALWAYS_PUSH:
                return over[k]
        if default:
            return default
        if key in ALERT_LEVELS:
            return ALERT_LEVELS[key]
        if key.startswith("job failed: "):
            name = key[len("job failed: "):]
            return "high" if (self.jobs.get(name) or {}).get("fails", 0) >= 2 else "low"
        return "low"

    def quiet(self, now):
        return arrtool.in_quiet_hours((self.cfg.get("notify") or {}).get("quiet_hours"), now)

    def _to_digest(self, now, key, msg):
        self.digest = [d for d in self.digest if d.get("key") != key] + [{"at": iso(now), "key": key, "msg": msg[:400]}]

    def alert(self, key, msg, level=None):
        """a high alert opens a problem: one push, reminders at 24 h and 72 h, then the digest only, and a
        'resolved' push when its check passes again. Low alerts push at most once a day per key; digest alerts
        (and low ones in notify.quiet_hours) wait for the daily digest. The bookkeeping is under self.lock (the
        page's threads read and save it); the push goes out after the lock is released."""
        with self._quiet_lock():
            return self._alert(key, msg, level)

    def _alert(self, key, msg, level=None):
        now = self.clock()
        level = self.alert_level(key, level)
        msg = arrtool.redact(msg)
        if level == "high" and not resolvable(key):
            level = "high once"                           # notify.levels raised an event: pushed, no open problem
        if level == "high":
            p = self.problems.get(key)
            if p:
                since = parse_iso(p.get("since")) or now          # a hand-edited service.json: not a crash
                due = sum(1 for s in REMIND_AFTER if (now - since).total_seconds() >= s)
                if due <= p.get("reminders", 0):
                    if p.get("msg") != msg[:400]:
                        # no push, but the page says why it fails now (an arr down, then its key refused)
                        p["msg"] = msg[:400]
                        self.save()
                    return False
                p["reminders"], p["msg"] = due, msg[:400]
                if "sent_to" in p:
                    p["sent_to"] = self._high_sent_to(key, p["sent_to"])
                self.alerts[key] = iso(now)
                self.log("service").write(f"{now:%m-%d %H:%M} ALERT (reminder {due}) {key}: {msg}\n")
                self._send(f"Optimizearr: still open: {alert_title(key)}", alert_push_text(key, msg), "high", key)
                self.save()
                return True
            self.problems[key] = {"since": iso(now), "reminders": 0, "msg": msg[:400],
                                  "sent_to": self._high_sent_to(key)}
        else:
            last = parse_iso(self.alerts.get(key))
            if last and (now - last).total_seconds() < ALERT_EVERY and key not in EVERY_RUN_ALERTS:
                return False
        self.alerts[key] = iso(now)
        self.log("service").write(f"{now:%m-%d %H:%M} ALERT {key}: {msg}\n")
        if level == "high once":
            level = "high"
        if level == "digest" or (level == "low" and self.quiet(now)):
            self._to_digest(now, key, msg)
            if getattr(self.notifier, "__func__", None) is Service._ntfy and \
                    any(any(str(key).startswith(p) for p in target_only(t) or ())
                        for t in (self.cfg.get("notify") or {}).get("targets") or [] if isinstance(t, dict)):
                self._send(LS_HOUSEHOLD_TITLE.get(key) or f"Optimizearr: {alert_title(key)}", msg, "household",
                           key)      # a household target: now, not later
        else:
            self._send(f"Optimizearr: {alert_title(key)}", alert_push_text(key, msg), level, key)
        self.save()
        return True

    def requester_notice(self, h, msg):
        """one Seerr requester's Leaving Soon notice (titles and counts only): to the targets whose requester hashes
        to h, now. Logged by hash, never by name"""
        key = LS_FOR + h
        with self._quiet_lock():
            self.log("service").write(f"{self.clock():%m-%d %H:%M} requester notice {h}\n")
            if any(isinstance(t, dict) and target_takes(t, key)
                   for t in (self.cfg.get("notify") or {}).get("targets") or []):
                self._send(LS_REQUESTER_TITLE, msg, "household", key)

    def _settle_problems(self):
        """problems whose own check can no longer pass: the job or the upgrade search was turned off, or the config reads
        (a restart read it fine, so its mtime never changed). Without this they stayed open, and in the digest, for
        ever."""
        for key in list(self.problems):
            if key.startswith("job failed: ") and self.job_spec(key[len("job failed: "):]).get("enabled") is False:
                self._resolve(key, "the job is turned off")
            elif key == "config unreadable" and not self.config_error:
                self._resolve(key, "the config reads")
            elif key == "config refused" and not getattr(self, "config_refused", None):
                self._resolve(key, "the config passes its check")
            elif key == "sweep stopped on an error" and not self.sweep.get("enabled"):
                self._resolve(key, "the upgrade search is turned off")
            elif key == "space pause: torrents still stopped" and self.job_spec("space-pause").get("enabled") is False:
                self._settle_space_pause(key)

    def _settle_space_pause(self, key):
        """space-pause is turned off, so it never runs again to resolve its own alert. Its state holds no
        torrent it stopped: resolved. Otherwise the problem stays up and names them (no push: To fix's Start them
        the torrents paused for low space… or qBittorrent starts them, and the next tick resolves it). An unreadable state keeps it."""
        try:
            with open(os.path.join(self.state_dir, arrtool.SPACE_PAUSE_STATE), encoding="utf-8") as fh:
                st = json.load(fh)
        except FileNotFoundError:
            st = {}
        except (OSError, ValueError):
            return
        held = st.get("paused", {}) if isinstance(st, dict) else None
        if not isinstance(held, dict):
            return
        if not held:
            self._resolve(key, "Pausing for low space is turned off and holds no stopped torrents")
            return
        names = [str(v.get("name") or h) if isinstance(v, dict) else str(h) for h, v in sorted(held.items())]
        msg = (f"Pausing for low space is turned off and still holds {plural(len(names), 'torrent')} it stopped: "
               + ", ".join(names[:5]) + (f" and {len(names) - 5} more" if len(names) > 5 else "")
               + ". Start them with To fix → Start the torrents paused for low space…, or in the torrent client.")[:400]
        msg = arrtool.redact(msg)
        p = self.problems.get(key)
        if p is not None and p.get("msg") != msg:
            p["msg"] = msg
            self.save()

    def resolve(self, key, why=""):
        """the check behind an open problem passed again: one low push with how long it lasted"""
        with self._quiet_lock():
            return self._resolve(key, why)

    def _resolve(self, key, why=""):
        p = self.problems.pop(key, None)
        if not p:
            return False
        now = self.clock()
        self.alerts.pop(key, None)
        lasted = fmt_duration((now - (parse_iso(p.get("since")) or now)).total_seconds())
        self.log("service").write(f"{now:%m-%d %H:%M} RESOLVED {key}: resolved after {lasted}"
                                  + (f" ({why})" if why else "") + "\n")
        body = resolved_text(key, lasted, why)
        if self.quiet(now):
            self._to_digest(now, f"resolved: {key}", body)
        else:
            if "sent_to" in p and getattr(self.notifier, "__func__", None) is Service._ntfy and not self.muted(key):
                if not hasattr(self, "_resolved_to"):
                    self._resolved_to = {}
                self._resolved_to[key] = list(p["sent_to"])      # read (and dropped) by _ntfy when it goes out
            self._send(f"Optimizearr: fixed: {alert_noun(key)}", body, "resolved", key)
        self.save()
        return True

    def send_digest(self, now):
        """one push a day (notify.digest_at) with what waited: digest-level alerts and quiet-hours ones, and the
        problems still open past their last reminder (from then on they are in the digest only)"""
        with self._quiet_lock():
            return self._send_digest(now)

    def _send_digest(self, now):
        self.last_digest = iso(now)
        if not digest_due(self.digest, self.problems, now):
            self.save()
            return False
        title, body = digest_message(self.digest, self.problems)
        self._send(title, body, "low", "digest")
        self.digest = []
        self.save()
        return True

    def _maybe_digest(self, now):
        at = parse_hhmm((self.cfg.get("notify") or {}).get("digest_at") or "08:00")
        if at is None:
            return
        due = now.replace(hour=at[0], minute=at[1], second=0, microsecond=0)
        last = parse_iso(self.last_digest)
        if now >= due and (last is None or last < due) and not self.quiet(now):
            self.send_digest(now)

    def housekeep(self):
        """after the nightly audit, remove state files past service.retention; logged, never the newest backup"""
        # 1.1.0: a dated copy of the state database by Connection.backup() (never a file copy of a live WAL file),
        # so a file-level backup of /config holds a consistent one; the newest statedb.BACKUP_KEEP are kept
        statedb.backup(self.state_dir, now=self.clock())
        ret = self.svc.get("retention")
        if not ret:
            return []
        now = self.clock()
        gone, freed = [], 0
        for p in retention_plan(self.state_dir, ret, now):
            try:
                size = tree_size(p) if os.path.isdir(p) else os.path.getsize(p)
                shutil.rmtree(p) if os.path.isdir(p) else os.remove(p)
            except OSError as e:
                self.log("service").write(f"{now:%m-%d %H:%M} retention: could not remove {p}: {e}\n")
                continue
            gone.append(os.path.relpath(p, self.state_dir))
            freed += size
            forget_journal_rows(self.state_dir, p, now)
        if gone:
            self.log("service").write(f"{now:%m-%d %H:%M} retention removed {len(gone)} old state file(s), "
                                      f"{freed / 1e6:.1f} MB: {', '.join(gone[:10])}{' …' if len(gone) > 10 else ''}\n")
        self.state_size = tree_size(self.state_dir)
        return gone

    def disk_check(self):
        """alert when a library's free space runs out within notify.disk_days (14) at the 30-day rate"""
        days = float((self.cfg.get("notify") or {}).get("disk_days") or 14)
        try:
            libs, _ = trends(self.state_dir, 30, now=self.clock())
        except Exception:
            return
        low = sorted((v["days_left"], n) for n, v in libs.items()
                     if v.get("days_left") is not None and v["days_left"] < days)
        if low:
            self.alert("disk running out", "; ".join(f"{n}: about {d:.0f} days left" for d, n in low[:6]) +
                       " at the last 30 days' rate (linear; a share's free space is the sum across its disks). "
                       "Free some space, or let the upgrade search shrink files (Storage).")
        else:
            self.resolve("disk running out", "the forecast is above " + f"{days:g} days")

    def proxy_untrusted_warning(self):
        """the address of a reverse proxy the page is reached through while it has a login but the proxy isn't a
        listed service.trusted_proxy (seen in the last day), or None. Every login through it then seems to come from
        the proxy's one address, so a few wrong passwords from anyone out there make everyone's login wait."""
        seen = self.proxy_untrusted
        if not seen or (self.clock() - seen[1]).total_seconds() > 86400:
            return None
        return seen[0]

    def proxy_warning(self):
        """when the page was first reached through a reverse proxy, while that is still happening (a request through
        one in the last PROXY_WARN_DAYS); one stray X-Forwarded-For no longer warns for ever"""
        last = parse_iso(self.proxy_last)
        if not self.proxy_seen or last is None or (self.clock() - last).total_seconds() > PROXY_WARN_DAYS * 86400:
            return None
        return self.proxy_seen

    # -- persistence
    # -- the opt-in new-release check (service.update_check): one GET a day, in a thread of its own
    def _maybe_update_check(self, now):
        if not self.svc.get("update_check") or self._update_running:
            return
        last = parse_iso((self.update_info or {}).get("at"))
        if last and abs(now - last) < UPDATE_EVERY:
            return
        self._update_running = True
        threading.Thread(target=self.update_check, args=(now,), daemon=True, name="update-check").start()

    def update_check(self, now):
        """ask GitHub for this project's latest release. Sends nothing but the request itself (no key, no library,
        no host name); the answer is kept in state.json and shown on About"""
        info = {"at": iso(now)}
        try:
            req = urllib.request.Request(UPDATE_URL, headers={"Accept": "application/vnd.github+json",
                                                              "User-Agent": f"optimizearr/{arrtool.VERSION}"})
            with UPDATE_FETCH(req, timeout=15) as r:
                d = json.loads(r.read(500000).decode("utf-8", "replace"))
            tag = str(d.get("tag_name") or "") if isinstance(d, dict) else ""
            if not VERSION_TAG_RX.match(tag):
                raise ValueError("the latest release has no version tag")
            info["latest"] = tag.lstrip("v")
            url = str(d.get("html_url") or "")
            info["url"] = url if url.startswith(RELEASES_PAGE + "/") and len(url) < 300 else RELEASES_PAGE
        except urllib.error.HTTPError as e:
            info["error"] = "no release published yet" if e.code == 404 else f"GitHub answered HTTP {e.code}"
        except Exception as e:
            info["error"] = arrtool.redact(str(e))[:200] or type(e).__name__
        with self.lock:
            self.update_info = info
            self._update_running = False
        self.save()
        return info

    def problems_now(self):
        """a copy of the open problems, taken under the lock: a page or report thread iterating the live dict while a
        job thread alerts raised: the dictionary changed size during iteration"""
        with self.lock:
            return dict(self.problems)

    def jobs_now(self):
        """a copy of the jobs' last results, taken under the lock (run_job swaps a job's result in under it)"""
        with self.lock:
            return dict(self.jobs)

    def save(self):
        if getattr(self, "safe_mode", None):
            return          # state stays as the last good start left it: safe mode runs on a stand-in config
        with self.lock:
            self.ignored = prune_ignored(self.ignored, self.clock())
            data = {"jobs": self.jobs, "alerts": self.alerts, "problems": self.problems, "digest": self.digest,
                    "last_digest": self.last_digest, "last_weekly": self.last_weekly, "ignored": self.ignored,
                    "update_check": self.update_info, "tool_version": arrtool.VERSION,
                    "ver_changed_at": getattr(self, "ver_changed_at", None),
                    "fix_seen": self.fix_seen, "sweep_searches": list(self.sweep["searches"]),
                    "next": {n: iso(t) for n, t in self.next.items()}, "plan": self.plan_result,
                    "apply": self.apply_result, "page_write": self.page_write,
                    "key_ok_at": iso(getattr(self, "key_ok_at", None)),
                    "proxy_seen": self.proxy_warning(), "proxy_last": self.proxy_last, "token_set": self.auth_on(),
                    "sweep_hold": {"user_stopped": bool(self.sweep.get("user_stopped")),
                                   "user_stopped_at": iso(self.sweep.get("user_stopped_at")),
                                   "blocked": self.sweep.get("blocked"),
                                   "blocked_verified": self.sweep.get("blocked_verified") or 0}}
            data.update(self._webhook_state())
            tmp = self.state_path + ".tmp"
            try:
                with open(tmp, "w") as fh:
                    json.dump(data, fh, indent=1)
                    fh.flush()
                    os.fsync(fh.fileno())
                os.replace(tmp, self.state_path)
            except OSError as e:               # a full or read-only disk: the service keeps running (tick alerts)
                note_write(self.state_path, e)
                try:
                    os.remove(tmp)
                except OSError:
                    pass
                return
            note_write(self.state_path)

    # -- the upgrade search
    def sweep_alive(self):
        p = self.sweep["proc"]
        return p is not None and p.poll() is None

    def on_sweep_line(self, line):
        now = self.clock()
        with self.lock:
            m = re.search(r"waiting: (.*)$", line)
            if m:
                g = guard_of(m.group(1))
                if g != self.sweep["wait_guard"]:
                    self.sweep["wait_guard"], self.sweep["wait_since"] = g, now
                self.sweep["state"], self.sweep["reason"] = "waiting", m.group(1).strip()
                return
            if re.search(r"\b(searched|grabbed .+|nothing at the minimum (?:tier|rank)): ", line):     # tier: older logs
                self.sweep["searches"].append(line.strip())
                self.sweep["wait_guard"] = self.sweep["wait_since"] = None
                self.sweep["state"], self.sweep["reason"] = "running", ""

    def request_stop(self, by_user=False):
        """ask the upgrade search to end after its current search (it reads sweep.stop between searches). The file can't be
        written on a full or read-only disk: then the upgrade search is ended at once instead (SIGTERM). A stop must never
        fail, it is how a bad config, a shutdown or the owner pauses it."""
        try:
            with open(self.stop_file, "w") as fh:
                fh.write(f"{iso(self.clock())} {'status page' if by_user else 'service'}\n")
            note_write(self.stop_file)
        except OSError as e:
            note_write(self.stop_file, e)
            p = self.sweep.get("proc")
            if p is not None and p.poll() is None:
                try:
                    p.p.terminate()
                except OSError:
                    pass
        if by_user:
            with self.lock:
                self.sweep["user_stopped"] = True
                self.sweep["user_stopped_at"] = self.clock()
            self.log("service").write(f"{self.clock():%m-%d %H:%M} stop requested from the status page\n")
            self.save()                    # kept across a restart

    def _sweep_poll(self, now):
        sw = self.sweep
        p = sw["proc"]
        if p is not None:
            rc = p.poll()
            if rc is None:
                if sw["wait_guard"] and sw["wait_since"] and not self.report_only_on() and \
                        (now - sw["wait_since"]).total_seconds() > GUARD_WAIT_ALERT:
                    # not while Report only is on: the search is being stopped for that, not held by the check
                    self.alert(f"sweep waiting: {sw['wait_guard']}",
                               f"The upgrade search has waited on the {sw['wait_guard']} safety check since "
                               f"{sw['wait_since']:%m-%d %H:%M}: {str(sw['reason']).rstrip('.')}. Nothing is "
                               "wrong unless that really takes this long; the search goes on by itself when the "
                               "check clears.")
                return
            lines = p.snapshot() if hasattr(p, "snapshot") else list(getattr(p, "lines", []))
            sw["proc"] = None
            if rc == 0:
                sw["state"], sw["reason"] = "stopped", "ended cleanly"
                sw["restart_at"] = now + datetime.timedelta(seconds=self.sweep_pause)
            else:
                why = next((x for x in reversed(lines) if "STOP:" in x), None) or (lines[-1] if lines else f"exit {rc}")
                self._block(why.strip())
                sw["state"], sw["reason"] = "error", sw["blocked"]
                why = plain_error(sw["blocked"]).rstrip(".")
                # a settings save since the last check is a wait the pages show in amber, not an error to push
                if not SWEEP_CONFIG_CHANGED_RX.match(str(sw["blocked"])):
                    self.alert("sweep stopped on an error",
                               f"The upgrade search stopped: {why}. It starts again after the next config check "
                               f"passes (Status → Check config again). (exit {rc})")
            sw["wait_guard"] = sw["wait_since"] = None
            if os.path.exists(self.stop_file) and not sw["user_stopped"]:
                os.remove(self.stop_file)
            self.save()

    def _sweep_maybe_start(self, now):
        sw = self.sweep
        if not sw["enabled"]:
            sw["state"], sw["reason"] = "off", "turn it on under Settings → Schedule (it is off in the config)"
            return
        if self.report_only_on():
            # Report only: a running search ends after its current target (its own process read the config before
            # report only went on), and none starts until it is off again
            if sw["proc"] is not None and not os.path.exists(self.stop_file):
                self.request_stop()
            if sw["proc"] is None:
                sw["state"], sw["reason"] = "paused", SWEEP_REPORT_ONLY
            return
        if sw["proc"] is not None or self.shutdown_at is not None:
            return
        if sw["user_stopped"]:
            sw["state"], sw["reason"] = "stopped", "stopped from the status page; resumes after the next nightly " \
                                                   "config check passes"
            return
        if getattr(self, "config_error", None):
            sw["state"], sw["reason"] = "paused", self.config_error      # never restarted on a config that won't read
            return
        if sw["blocked"] and self.verified_mtime > sw["blocked_verified"]:
            sw["blocked"] = None                 # a verify ran since (the CLI, or the generated apply command)
        if sw["blocked"]:
            sw["state"], sw["reason"] = "error", sw["blocked"]
            return
        if sw["stopping_for_verify"] or "verify" in self.queue or self.running == "verify":
            sw["state"], sw["reason"] = "paused", "nightly verify"
            return
        if "apply" in self.queue or self.running == "apply":
            sw["state"], sw["reason"] = "paused", "a plan is being applied from the page"
            return
        if "page-write" in self.queue or self.running == "page-write":
            sw["state"], sw["reason"] = "paused", "a restore or rename runs from the page"
            return
        if now < sw["restart_at"]:
            sw["state"], sw["reason"] = "waiting", f"restarts at {sw['restart_at']:%H:%M}"
            return
        if os.path.exists(self.stop_file):
            os.remove(self.stop_file)
        sw["proc"] = self.runner.spawn(self.flags() + ["sweep", "--apply"], self.log("sweep"), self.on_sweep_line)
        sw["started"], sw["state"], sw["reason"] = now, "running", ""
        self.resolve("sweep stopped on an error", "the upgrade search is running again")

    # -- jobs
    def run_job(self, name, manual=False):
        """manual: queued from the page's Run now. A manual verify unblocks the upgrade search like the nightly one, but only
        the scheduled verify resumes a sweep stopped from the page (no page button restarts a writer)"""
        start = self.clock()
        if name in CONFIG_HELD_WRITERS and getattr(self, "config_error", None):
            # the owner may have been turning it off when the edit went wrong: no write until the config reads
            self.log(name).write(f"{start:%m-%d %H:%M} HELD: {name} not run: {self.config_error}\n")
            self.jobs[name] = dict(self.jobs.get(name) or {}, last=iso(start), rc=0, duration=0, held=iso(start),
                                   ver=arrtool.VERSION, summary=f"HELD: not run while the config can't be read ({self.config_error})")
            self.next[name] = next_run(self.job_spec(name), start, start)
            self.queued_at.pop(name, None)
            self.running = None
            self.save()
            return 0
        self.running = name
        self.job_started = time.monotonic()
        t0 = self.mono()
        limit = self.job_timeout(name)
        timed_out = []

        def should_abort():
            self.take_signal()
            if self.shutdown_at is not None and (self.clock() - self.shutdown_at).total_seconds() > SHUTDOWN_WAIT:
                return True
            # elapsed time on the monotonic clock only: a wall clock stepped forward (NTP, the owner) is not a job
            # running past its limit, and a writer killed for it mid-send leaves half its work done
            if self.mono() - t0 > limit * 60:
                timed_out.append(True)
                return True
            return False
        try:
            extra = ["--apply"] if name == "queue-clean" and self.queue_apply_hold() is None else []
            if name == "qbit-tag" and self.qbit_tag_apply_hold() is None:
                extra = ["--apply"]
            if name in ("qbit-signals", "qbit-category") and self.qbit_job_apply_hold(name) is None:
                extra = ["--apply"]
            if name == "keep-fixed" and keep_fixed_apply_hold(self.cfg, getattr(self, "config_error", None)) is None:
                extra = ["--apply"]
            if name == "posters" and _poster_night_ok(self.job_spec("posters").get("per_night")):
                extra = ["--max", str(self.job_spec("posters")["per_night"])]
            if extra and name == "queue-clean" and (self.jobs.get("drift") or {}).get("rc") == 1:
                extra += ["--hold-not-upgrade", "the last Edits in the arrs check found formats edited in Radarr/Sonarr, so 'not an upgrade' can't be trusted yet"]
            argv = JOB_ARGS[name] + extra
            if self.report_only_on() and "--apply" in argv:
                # Report only: a writer runs as its own dry run (arrtool refuses any write anyway)
                argv = [a for a in argv if a != "--apply"]
                self.log(name).write(f"{start:%m-%d %H:%M} Report only is on: {name} runs as a report, nothing "
                                     "is sent\n")
            rc, lines = self.runner.run(name, self.flags() + argv, self.log(name),
                                        should_abort=should_abort)
        except Exception as e:
            rc, lines = 99, [f"{job_label(name)[0]} could not start: {e}"]
            self.log(name).write(lines[0] + "\n")
        finally:
            self.running = None
        end = self.clock()
        if timed_out:
            rc = 124
            lines = list(lines) + [f"TIMED OUT: {name} ran past its {limit:g}-minute limit and was stopped"]
            self.log(name).write(lines[-1] + "\n")
        summ = summary_of(lines)
        passed_before = (self.jobs.get(name) or {}).get("passed")
        fails = (self.jobs.get(name) or {}).get("fails", 0)
        runs_before = [r for r in (self.jobs.get(name) or {}).get("runs") or [] if isinstance(r, dict)]
        # built whole, then swapped in under the lock: save() and the page read self.jobs from other threads, and
        # a dict that gains keys while json.dump walks it raises
        job = {"last": iso(start), "rc": rc, "duration": round(self.mono() - t0, 1),
               "summary": summ, "ver": arrtool.VERSION}    # the version that made it (result_is_old)
        if name == "verify":
            job["passed"] = iso(start) if rc == 0 else passed_before
        if name == "drift":          # a fresh arr: Setup and To fix say which profiles to name, not just "DRIFT"
            job["score_profiles"] = [ln.strip()[:400] for ln in lines
                                     if "no quality profile carries format scores" in ln][:4]
            # (1.0.9 review, M2) every library "another tool is probably writing", from the whole output: the
            # summary keeps a few lines only, and Apps' Recommendations need each one
            job["writers"] = list(dict.fromkeys(m.group(1) for ln in lines for m in [DRIFT_WRITER_RX.search(ln)]
                                                if m))[:50]
        job["fails"] = fails
        with self.lock:
            self.jobs[name] = job
        queued_at = self.queued_at.pop(name, None) if not manual else None
        if not manual or self.next.get(name) is None:
            # a Run now keeps the schedule: one that ran across the nightly time doesn't take the nightly run's place
            self.next[name] = next_run(self.job_spec(name), end, start)
        failed = False
        if name == "verify":
            self.sweep["stopping_for_verify"] = False
            if rc == 0:
                self.sweep["blocked"] = None
                self.sweep["restart_at"] = end
                at = self.sweep.get("user_stopped_at")
                # a verify already queued when Stop was pressed doesn't count: the next one queued after it does
                with self.lock:                 # against a Stop pressed on the page right now
                    resume = self.sweep["user_stopped"] and not manual and at is not None and \
                        (queued_at or start) >= at and self.sweep.get("user_stopped_at") == at
                    if resume:
                        self.sweep["user_stopped"], self.sweep["user_stopped_at"] = False, None
                        if os.path.exists(self.stop_file):
                            os.remove(self.stop_file)
                if resume:
                    self.log("service").write(f"{end:%m-%d %H:%M} nightly verify passed: the upgrade search stopped from the "
                                              "status page resumes\n")
                self.resolve("verify failed", "the config check passed")
                self.resolve("apply from the page failed", "the config check passed")
            else:
                self._block(f"verify failed ({summ or 'exit ' + str(rc)})")
                if getattr(self, "verify_quiet_once", False):
                    # the setup wizard's first check, before any check passed: said on its done page, not pushed
                    self.log("service").write(f"{end:%m-%d %H:%M} the setup wizard's config check didn't pass yet "
                                              "(no alert: none has passed before)\n")
                elif not self.config_unedited():
                    self.alert("verify failed", f"Config check failed: {verify_reason(lines, summ)}. The upgrade "
                                                "search waits until it passes.")
            self.verify_quiet_once = False          # one check only: the next one alerts as always
        elif name == "drift" and rc == 1:
            self.alert("drift found", summ or "live differs from the desired state")
        elif name == "keep-fixed" and rc == 0:
            self.keep_fixed_after(lines, end)
        elif name == "arr-settings" and rc == 1 and summ.startswith("ARR SETTINGS:"):
            self.alert("arr settings changed", summ + self.settings_safety_words())   # low: once a day per key
        elif name == "fleet" and rc == 1 and summ.startswith("FLEET:"):
            self.alert("fleet problems", fleet_alert_words(summ))
        elif name == "fleet" and rc == 0:
            self.resolve("fleet problems", "the Apps check found nothing")
        elif name == "groups-report" and rc == 1:
            self.alert("new release groups", summ)
        elif name == "upgrade-report" and rc == 1 and summ.startswith("UPGRADE REPORT:"):
            self.alert("upgrade loops", summ)
        elif name == "trash-watch" and rc == 1 and summ.startswith("TRASH WATCH:"):
            self.alert("TRaSH lists changed", summ)
        elif (name, rc) in (("plex-check", 1), ("media-check", 1)) and summ.startswith(("PLEX CHECK:", "MEDIA CHECK:")):
            pass                                        # findings are on the To fix page; not a failed job
        elif rc == 1 and name in AUDIT_HEADLINES and summ.startswith(AUDIT_HEADLINES[name]):
            pass                                        # the read-only audits: findings go to To fix, not alerts
        elif name == "leaving-soon" and rc == 0:
            # digest lines: titles that entered the collection, and titles near their grace deadline
            for tag, key in (("LEAVING SOON NEW:", "leaving soon: new"), ("LEAVING SOON DUE:", "leaving soon: due"),
                             ("LEAVING SOON SHRINK:", "leaving soon: shrink")):
                found = [x.strip()[len(tag):].strip() for x in lines if x.strip().startswith(tag)]
                if found:
                    self.alert(key, SECRET_RX.sub("[redacted]", "\n".join(found))[:400], "digest")
            # the per-requester notice: pushed now, only to the target set for that requester (never the digest)
            for x in lines:
                m = re.match(r"^LEAVING SOON FOR ([0-9a-f]{16}): (.{1,600})\Z", x.strip())
                if m:
                    self.requester_notice(m.group(1), SECRET_RX.sub("[redacted]", m.group(2))[:400])
        elif name == "dict-watch" and rc == 1 and summ.startswith("DICT WATCH:"):
            self.alert("Dictionarry lists changed", summ)
        elif name == "queue-clean" and rc == 1 and any(x.startswith("SAFETY STOP") for x in lines):
            stop = next(x for x in reversed(lines) if x.startswith("SAFETY STOP"))
            self.alert("queue clean safety stop", queue_stop_words(SECRET_RX.sub("[redacted]", stop.strip())[:300]))
        elif name == "mover-pause" and rc == 1 and any(x.startswith(("MOVER PAUSE RESUME FAILED",
                                                                       "MOVER PAUSE RESUME HELD")) for x in lines):
            mp = next(x for x in reversed(lines) if x.startswith(("MOVER PAUSE RESUME FAILED", "MOVER PAUSE RESUME HELD")))
            self.alert("mover pause: torrents still stopped",
                       pause_held_words(SECRET_RX.sub("[redacted]", mp.strip())[:300], "mover"))
        elif name == "space-pause" and rc == 1 and any(x.startswith(("SPACE PAUSE RESUME FAILED",
                                                                       "SPACE PAUSE RESUME HELD")) for x in lines):
            sp = next(x for x in reversed(lines) if x.startswith(("SPACE PAUSE RESUME FAILED", "SPACE PAUSE RESUME HELD")))
            self.alert("space pause: torrents still stopped",
                       pause_held_words(SECRET_RX.sub("[redacted]", sp.strip())[:300], "space"))
        elif name == "queue-clean" and rc == 0 and any(x.startswith("GRAB LOOP NEW:") for x in lines):
            gl = next(x for x in reversed(lines) if x.startswith("GRAB LOOP NEW:"))
            self.alert("grab loops", SECRET_RX.sub("[redacted]", gl.strip())[:300])
        elif needs_setup({"rc": rc, "summary": summ}):
            pass                                        # a setting to fill in: Tasks says which; not an alert
        elif rc != 0:
            failed = True
        # a failure is what fell through to here: rc 1 with a report's own headline is "found something"
        # the last JOB_RUNS_KEPT runs (time, exit code, how it went) for Tasks' dots; each links to its log
        run = {"at": iso(start), "rc": rc, "kind": "failed" if failed else "setup" if needs_setup({"rc": rc, "summary": summ})
               else "findings" if rc or report_findings(name, summ) else "ok"}
        with self.lock:
            self.jobs[name] = dict(self.jobs[name], fails=fails + 1 if failed else 0,
                                   runs=(runs_before + [run])[-JOB_RUNS_KEPT:])
        if failed and not self.config_unedited():        # a fresh install's jobs fail until the config is edited
            self.alert(f"job failed: {name}", f"{summ or 'it gave no reason'} (exit code {rc})")
        if not failed:
            # a run stopped for a missing setting didn't run "without an error": it is said as what it is now
            self.resolve(f"job failed: {name}", "it now needs a setting: Tasks says which"
                         if run["kind"] == "setup" else "it ran again without an error")
            if name == "queue-clean" and not any(x.startswith("SAFETY STOP") for x in lines):
                self.resolve("queue clean safety stop", "queue cleaning ran without stopping itself")
            if name == "mover-pause" and rc == 0 and (any(x.startswith("MOVER PAUSE: started") for x in lines) or
                                                       (lines and lines[0].endswith("; 0 torrents held"))):
                self.resolve("mover pause: torrents still stopped", "the torrents were started again")
            if name == "space-pause" and rc == 0 and (any(x.startswith("SPACE PAUSE: started") for x in lines) or
                                                       any(x.endswith("; 0 torrents held") for x in lines[:1])):
                self.resolve("space pause: torrents still stopped", "the torrents were started again")
            if name == "audit":
                self.disk_check()
                self.housekeep()
                self.compute_simulate()    # a new snapshot: the estimate for the last plan is made again, here
            if name in FIX_SOURCES:
                try:
                    self.fix_scan(name)
                except Exception as e:       # a malformed report must not stop the scheduler
                    self.log("service").write(f"{self.clock():%m-%d %H:%M} to-fix scan failed: {arrtool.redact(e)}\n")
        self.save()
        return rc

    def _state_writes(self):
        """alert while the state or a log can't be written (a full or read-only disk), resolve when it can again"""
        with STATE_WRITE_LOCK:
            bad = dict(STATE_WRITE_ERRORS)
        if bad:
            path, why = sorted(bad.items())[0]
            self.alert("state not writable", f"The service can't write {path} ({why})" +
                       (f" and {len(bad) - 1} more file(s)" if len(bad) > 1 else "") + ". Free space on the disk that "
                       "holds /config, or fix its permissions (PUID/PGID). Jobs keep running, but their logs and "
                       "results may be lost; writers stop on their own journal writes.")
        elif "state not writable" in self.problems:
            self.resolve("state not writable", "the state folder can be written again")

    def take_signal(self):
        """the SIGTERM handler only sets self.signaled (it may run while this thread holds a lock the shutdown
        needs: the log's, the state-write lock); the shutdown itself starts here, outside the handler"""
        if self.signaled and self.shutdown_at is None:
            self.begin_shutdown()

    def _side(self, name, fn, now):
        """one of tick's side tasks (promotion, digest, weekly report, update check). An error in one (a full disk
        under state/reports, a bad report file) is logged and tried again in SIDE_RETRY: it must never stop the
        job loop after it, or every scheduled job stops with it"""
        at = self.side_retry.get(name)
        if at is not None and now < at:
            return
        try:
            fn(now) if name != "pending_promoted" else fn()
        except Exception as e:
            self.side_retry[name] = now + SIDE_RETRY
            key = getattr(e, "filename", None) if isinstance(e, OSError) else None
            if key:
                self.side_err[name] = key
                note_write(key, e)
            try:
                self.log("service").write(f"{now:%m-%d %H:%M} {name} failed ({type(e).__name__}: "
                                          f"{arrtool.redact(e)[:200]}); tried again in "
                                          f"{int(SIDE_RETRY.total_seconds() // 60)} minutes, jobs run on\n")
            except Exception:
                pass
            return
        self.side_retry.pop(name, None)
        key = self.side_err.pop(name, None)
        if key:
            note_write(key)

    def _clock_jumped_back(self, prev, now):
        """the clock went back (NTP after a start with a wrong clock, the owner setting it): times worked out
        against the old clock would wait for it to come round again, with nothing running and nothing said. Every
        job is rescheduled from now, and stamps in the future (run-now and webhook limits, the upgrade search's restart, the
        last digest and weekly report) are brought back to now."""
        back = prev - now
        with self.lock:
            for n in JOB_ORDER:
                if self.next.get(n) is not None:
                    self.next[n] = next_run(self.job_spec(n), now, min(parse_iso((self.jobs.get(n) or {}).get("last"))
                                                                       or now, now))
            ra = self.sweep.get("restart_at")
            if ra is not None and ra > now:
                self.sweep["restart_at"] = max(now, ra - back)
            for d in (self.run_now_at, getattr(self, "webhook_ran", {})):
                for k in [k for k, t in d.items() if t > now]:
                    d[k] = now
            for k, t in list(getattr(self, "webhook_due", {}).items()):
                if t > now:
                    self.webhook_due[k] = max(now, t - back)
            for k, dq in list(getattr(self, "webhook_calls", {}).items()):
                self.webhook_calls[k] = collections.deque((min(t, now) for t in dq), maxlen=dq.maxlen)
            for attr in ("last_digest", "last_weekly"):
                t = parse_iso(getattr(self, attr, None))
                if t is not None and t > now:
                    setattr(self, attr, iso(now))
            self.side_retry.clear()
        self.log("service").write(f"{now:%m-%d %H:%M} the clock went back {back} (it read {prev:%Y-%m-%d %H:%M}): "
                                  "every job rescheduled from now\n")

    def tick(self):
        if getattr(self, "safe_mode", None):
            return self._safe_mode_tick()
        self.last_tick = time.monotonic()
        self.drop_idle_caches()
        now = self.clock()
        self.take_signal()
        prev, self.last_wall = self.last_wall, now
        if prev is not None and prev - now > CLOCK_BACK_SLACK:
            self._clock_jumped_back(prev, now)
        with self._quiet_lock():          # pushes wait until the lock is released (they can take 20 s a target)
            self._state_writes()
            self._maybe_reload(now)
            if not hasattr(self, "config_refused"):     # the first tick checks the config the service started on
                self.check_live_config()
            self._settle_problems()
            self._side("pending_promoted", self.pending_promoted, now)
            self._sweep_poll(now)
            self._side("digest", self._maybe_digest, now)
            self._side("weekly report", self._maybe_weekly, now)
            self._side("update check", self._maybe_update_check, now)
            if self.shutdown_at is not None:
                return
            self._webhook_tick(now)
            self._recheck_tick(now)
            for n in JOB_ORDER:
                t = self.next.get(n)
                if t is not None and now >= t:
                    if n not in self.queue:
                        self.queue.append(n)
                    self.manual.discard(n)           # a Run now still waiting becomes the scheduled run
                    self.queued_at[n] = now
                    self.next[n] = None              # set again when it has run
            job = self.queue[0] if self.queue else None
            if job == "verify" and self.sweep_alive():
                if not self.sweep["stopping_for_verify"]:
                    self.sweep["stopping_for_verify"] = True
                    self.request_stop()
                elif not os.path.exists(self.stop_file):
                    # removed under it (a second container starting on this /config did that): ask again, or the
                    # verify and every job queued behind it wait until the upgrade search ends on its own, hours later
                    self.request_stop()
                self.sweep["state"], self.sweep["reason"] = "stopping", "ending its batch for the nightly verify"
                return
            # claimed under the lock: a Run now arriving between the pop and the run queues a run of its own
            manual = False
            if job:
                self.queue.pop(0)
                manual = job in self.manual
                self.manual.discard(job)
                self.running_src = self.queue_src.pop(job, None) or self._src_words(job, manual)
                self.running_at = self.clock()
                # plan and apply too: between the pop and the run a second Apply could otherwise be queued
                self.running = job
        if job == "plan":
            self.run_plan()
            now = self.clock()
        elif job == "apply":
            self.run_apply()
            now = self.clock()
        elif job == "page-write":
            self.run_page_write()
            now = self.clock()
        elif job:
            self.run_job(job, manual=manual)
            now = self.clock()
        with self._quiet_lock():
            self._sweep_maybe_start(now)

    def recover_after_error(self):
        """after a tick that raised: no job stays marked running, and a job taken off the schedule for its run gets
        its next time again (its interval from now), so one error can't stop it for good"""
        now = self.clock()
        with self.lock:
            self.running = None
            for n in JOB_ORDER:
                if self.next.get(n) is None and n not in self.queue:
                    self.next[n] = next_run(self.job_spec(n), now, now)

    def begin_shutdown(self):
        if self.shutdown_at is None:
            self.shutdown_at = self.clock()
            if self.sweep_alive():
                self.request_stop()
            self.log("service").write(f"{self.shutdown_at:%m-%d %H:%M} SIGTERM: stopping\n")

    def finish_shutdown(self, sleep=time.sleep):
        """after SIGTERM: wait up to 60 s for the upgrade search to end its batch, then end it (SIGTERM, then SIGKILL): the
        service exiting must not leave a sweep running on its own, still searching with nothing watching it"""
        while self.sweep_alive() and (self.clock() - self.shutdown_at).total_seconds() < SHUTDOWN_WAIT:
            sleep(1)
        p = self.sweep.get("proc")
        if p is not None and p.poll() is None:
            self.log("service").write(f"{self.clock():%m-%d %H:%M} the upgrade search didn't end within {SHUTDOWN_WAIT} s: "
                                      "ending it\n")
            for end in (p.p.terminate, p.p.kill):
                try:
                    end()
                    p.p.wait(5)
                    break
                except (OSError, subprocess.TimeoutExpired):
                    continue
        self.save()

    # -- status
    # -- staged changes (written to /config/pending only; nothing here talks to an arr)
    def _read_json(self, path):
        with open(path, encoding="utf-8") as fh:
            return json.load(fh, object_pairs_hook=collections.OrderedDict)

    @staticmethod
    def _write_json(path, data):
        os.makedirs(os.path.dirname(path), exist_ok=True)
        tmp = path + ".tmp"
        try:
            with open(tmp, "w", encoding="utf-8") as fh:
                json.dump(data, fh, indent=1, ensure_ascii=False)
                fh.write("\n")
                fh.flush()
                os.fsync(fh.fileno())
            os.replace(tmp, path)
        except BaseException:
            try:
                os.remove(tmp)
            except OSError:
                pass
            raise

    def pending_edits(self):
        p = os.path.join(self.pending_dir, "pending.json")
        try:
            d = self._read_json(p)
        except (OSError, ValueError):
            return []
        # a hand edit, a restore or another version may leave another shape: keep only edits this version can read,
        # so Status, Changes and Settings still show and Discard can clear the file
        edits = d.get("edits") if isinstance(d, dict) else None
        return [e for e in edits if isinstance(e, dict) and isinstance(e.get("kind"), str)] \
            if isinstance(edits, list) else []

    def change_choices(self):
        """what the forms may set: tiered libraries and their score keys, decisions with an on/off switch, tiers"""
        model = self.load_model()
        libs = {n: arrtool.score_override_keys(model.d, c) for n, c in model.c["instances"].items()
                if c["mode"] == "tiered"}
        # only the decisions this version knows: an old name still in a config (survivor_pack_fix) switches nothing
        decisions = sorted(k for k, v in (model.c.get("decisions") or {}).items()
                           if isinstance(v, dict) and "enabled" in v and k in arrtool.KNOWN_DECISIONS)
        # what they are set to now, for the forms: each decision on or off, each library's score overrides
        dec_on = {k: bool(model.decision(k)) for k in decisions}
        overrides = {n: {k: v for k, v in (c.get("score_overrides") or {}).items() if k in (libs.get(n) or ())}
                     for n, c in model.c["instances"].items() if n in libs and isinstance(c.get("score_overrides"), dict)}
        return {"libraries": libs, "decisions": decisions, "decision_on": dec_on, "overrides": overrides,
                "tiers": arrtool.whatif_targets(self._read_json(IMAGE_TIERS))}

    def overlay_choices(self):
        """{instance: [Keep, Efficient]}: the overlay lists a page may stage a title into. Only libraries this tool
        may write (never mode protect) whose features list that variant: elsewhere the entry would do nothing. Not a
        Language guards only (addon) library either: arrtool builds no variant profile there, whatever it lists."""
        model = self.load_model()
        out = {}
        for n, c in model.c["instances"].items():
            if c.get("mode") in ("protect", "addon") or c.get("app") not in OVERLAY_ID:
                continue
            vs = [v for v in OVERLAY_VARIANTS if v in ((c.get("features") or {}).get("variants") or [])]
            if vs:
                out[n] = vs
        return out

    def safe_overlay_choices(self):
        try:
            return self.overlay_choices()
        except Exception:                     # a config that doesn't load: no buttons, the page still shows
            return {}

    def live_overlay(self):
        try:
            ov = self._read_json(self.overlay_path)
        except FileNotFoundError:
            ov = collections.OrderedDict([("schema", 1), ("instances", collections.OrderedDict())])
        if not isinstance(ov, dict) or not isinstance(ov.get("instances", {}), dict):
            raise ValueError("overlay.json is not an overlay (no instances block): fix it by hand first")
        ov.setdefault("instances", collections.OrderedDict())
        return ov

    def resolve_overlay_title(self, instance, app, item=None, title=None, year=None, snap=None):
        """-> {title, year, <tvdbId|tmdbId>: id} from the last audit's snapshot (by the arr's item id, else title and
        year) or from an entry already in overlay.json. Never from the request: an id the page can't confirm is
        refused."""
        idk = OVERLAY_ID[app]
        title = (title or "").strip()
        try:
            year = int(year) if year not in (None, "") else None
        except (TypeError, ValueError):
            year = None
        try:
            item = int(item) if item not in (None, "") else None
        except (TypeError, ValueError):
            item = None
        found = {}
        if snap is None:
            snap = self._overlay_snapshot()
        files = ((snap.get("instances") or {}).get(instance) or {}).get("files") or []
        for f in files if isinstance(files, list) else []:
            if not isinstance(f, dict) or not f.get(idk):
                continue
            hit = (f.get("item") == item) if item is not None else \
                (str(f.get("title") or "").lower() == title.lower() and (year is None or f.get("year") == year))
            if hit:
                found[f[idk]] = (str(f.get("title") or title), f.get("year"))
        if not found and title:
            block = ((self.live_overlay()["instances"].get(instance) or {}).get("variants") or {})
            for lst in block.values() if isinstance(block, dict) else []:
                for e in lst if isinstance(lst, list) else []:
                    if isinstance(e, dict) and e.get(idk) and str(e.get("title") or "").lower() == title.lower() \
                            and (year is None or e.get("year") == year):
                        found[e[idk]] = (e.get("title"), e.get("year"))
        what = f"{title or 'item ' + str(item)}{f' ({year})' if year else ''}"
        if not found:
            raise ValueError(f"{instance}: can't find the {'TVDB' if idk == 'tvdbId' else 'TMDB'} id of {what} in the "
                             "last audit or overlay.json. Run the audit again (it records the ids), or add the title "
                             "to overlay.json by hand.")
        if len(found) > 1:
            raise ValueError(f"{instance}: {what} matches {len(found)} titles; stage it from a row that names one")
        (eid, (t, y)), = found.items()
        return collections.OrderedDict([("title", t), ("year", y), (idk, eid)])

    def _files_snapshot(self):
        """the last audit's file list ({} when missing, unreadable or another shape): each library a dict whose
        "files" is a list of dicts"""
        try:
            snap = arrtool.read_snapshot(self.state_dir, "snapshot-files.json.gz") or {}
        except (OSError, ValueError, EOFError):
            return {}
        if not isinstance(snap, dict):
            return {}
        inst = snap.get("instances") if isinstance(snap.get("instances"), dict) else {}
        return dict(snap, instances={str(k): dict(v, files=[f for f in v["files"] if isinstance(f, dict)]
                                                  if isinstance(v.get("files"), list) else [])
                                     for k, v in inst.items() if isinstance(v, dict)})

    def materialize_overlay(self, edits):
        """the live overlay.json with the staged Keep/Efficient edits applied"""
        ov = self.live_overlay()
        for e in edits:
            if e["kind"] != "overlay":
                continue
            idk = e["id_key"]
            inst = ov["instances"].setdefault(e["instance"], collections.OrderedDict())
            block = inst.setdefault("variants", collections.OrderedDict())
            for v in list(block):
                if isinstance(block[v], list):
                    block[v] = [x for x in block[v] if not (isinstance(x, dict) and (
                        x.get(idk) == e["id"] or (str(x.get("title") or "").lower() == e["title"].lower() and
                                                  x.get("year") == e["year"])))]
            block.setdefault(e["variant"], []).append(
                collections.OrderedDict([("title", e["title"]), ("year", e["year"]), (idk, e["id"])]))
        return ov

    def overlay_diff(self):
        """the staged overlay against the live one: [{instance, title, year, from, to}]"""
        p = os.path.join(self.pending_dir, "overlay.json")
        if not os.path.exists(p):
            return []
        try:
            new, live = self._read_json(p), self.live_overlay()
        except (OSError, ValueError):
            return [{"instance": "?", "title": "overlay.json can't be read", "year": None, "from": None, "to": None}]

        def where(ov):
            out = {}
            for n, inst in (ov.get("instances") or {}).items():
                for v, lst in ((inst or {}).get("variants") or {}).items() if isinstance(inst, dict) else []:
                    for x in lst if isinstance(lst, list) else []:
                        if isinstance(x, dict):
                            k = (n, x.get("tvdbId") or x.get("tmdbId") or f"{str(x.get('title')).lower()}|{x.get('year')}")
                            out[k] = (v, x.get("title"), x.get("year"))
            return out
        a, b = where(live), where(new)
        rows = []
        for k in sorted(set(a) | set(b), key=str):
            if a.get(k, (None,))[0] != b.get(k, (None,))[0]:
                t = b.get(k) or a.get(k)
                rows.append({"instance": k[0], "title": t[1], "year": t[2], "from": a.get(k, (None,))[0],
                             "to": b.get(k, (None,))[0]})
        return rows

    @staticmethod
    def _edit_key(e):
        return (e["kind"], str(e.get("group") or "").lower(), e.get("instance"), e.get("key"))

    def live_moves(self):
        """the live rank-moves.json, checked; a new empty one when there is none. ValueError when it doesn't read"""
        try:
            doc = arrtool.load_rank_moves(self.moves_path)
        except arrtool.Abort as e:
            raise ValueError(str(e).replace("STOP: ", "", 1).strip())
        return doc or arrtool.new_rank_moves()

    @staticmethod
    def _converting(edits):
        return any(e.get("kind") == "convert" for e in edits)

    def materialize_moves(self, edits):
        """the live rank moves with the staged moves recorded, each against the image's tiers (so only the owner's
        moves are saved, never a copy of the tier data). None while an old full copy is in use and its conversion
        isn't staged: nothing is laid on that copy"""
        if self.tiers_legacy() and not self._converting(edits):
            return None
        doc = self.live_moves()
        shipped = self._read_json(IMAGE_TIERS)
        insts = (self.cfg or {}).get("instances") if isinstance((self.cfg or {}).get("instances"), dict) else {}
        for e in edits:
            if e["kind"] == "move":
                lib = e.get("instance")
                # a library move keeps a fingerprint of the server the library points to (never the address): a
                # library added later under the same name on another server doesn't pick it up
                arrtool.set_rank_move(doc, shipped, e["group"], e["tier"], library=lib,
                                      where=arrtool.library_where(insts.get(lib)) if lib else None)
        return doc

    def library_rank_data(self, moves, lib):
        """the tier data library lib would use with this rank-moves document: the image's tiers with the moves for
        every library, then lib's own, laid on"""
        base = arrtool.apply_rank_moves(self._read_json(IMAGE_TIERS), moves)[0]
        return arrtool.library_tier_data(base, moves, lib)[0]

    def materialize(self, edits):
        """the tier data and config the edits make, from the live files (rebuilt from live every time, so an image
        update or a hand edit underneath is kept): the image's tiers with the rank moves laid on (or the old full
        copy, while it is in use), and the config. -> (data, config)"""
        moves = self.materialize_moves(edits)
        data = self._read_json(self.tiers_copy) if moves is None else \
            arrtool.apply_rank_moves(self._read_json(IMAGE_TIERS), moves)[0]
        cfg = self._read_json(self.config_path)
        for e in edits:
            if e["kind"] in ("move", "convert"):
                continue
            elif e["kind"] == "score":
                ov = cfg["instances"][e["instance"]].setdefault("score_overrides", collections.OrderedDict())
                if e["value"] is None:
                    ov.pop(e["key"], None)
                else:
                    ov[e["key"]] = e["value"]
            elif e["kind"] == "decision":
                cfg["decisions"][e["key"]]["enabled"] = bool(e["enabled"])
            elif e["kind"] == "profile":
                materialize_profile(cfg["instances"][e["instance"]], e)
            elif e["kind"] == "import":
                materialize_import(cfg, e)
            elif e["kind"] == "cformat":
                materialize_cformat(cfg["instances"][e["instance"]], e)
            elif e["kind"] == "ctier":
                materialize_ctier(cfg["instances"][e["instance"]], e)
            elif e["kind"] == "mode":
                set_library_mode(cfg, e["instance"], e["mode"], e.get("ladder"), e.get("pack"))
            elif e["kind"] == "fmtkeep":
                materialize_fmtkeep(cfg["instances"][e["instance"]], e)
            elif e["kind"] == "ack":
                tw = cfg.get("trash_watch") if isinstance(cfg.get("trash_watch"), dict) else collections.OrderedDict()
                cfg["trash_watch"] = tw
                lst = [x for x in tw.get("acknowledged") or [] if str(x).lower() != e["key"]] \
                    if isinstance(tw.get("acknowledged"), list) else []
                tw["acknowledged"] = lst + ([e["key"]] if e["on"] else [])
        return data, cfg

    def stage(self, edit):
        """add or replace one edit, check the result loads and builds, write the pending files. ValueError if not."""
        with self.pending_lock:
            return self._stage(edit)

    def _stage(self, edit):
        try:
            choices = self.change_choices()
        except arrtool.Abort as e:
            raise ValueError(f"the current config doesn't load: {e}")
        k = edit.get("kind")
        if k == "move":
            if not re.match(r"^[A-Za-z0-9._+-]{1,40}\Z", edit.get("group") or ""):
                raise ValueError("Group: use letters, digits and . _ + - only (up to 40 characters).")
            # a move for one library only (rank-moves.json schema 2): a Managed library of the config, never a
            # Read only one (its ranks are never planned)
            lib = edit.get("instance") or None
            if lib is not None and lib not in choices["libraries"]:
                raise ValueError("Library: pick one of your Managed libraries from the list (a Read only or Language "
                                 "guards only library has no ranks to move). Nothing was staged.")

            def has_move(doc):
                mm = doc["moves"] if lib is None else (doc.get("libraries") or {}).get(lib) or {}
                return any(g.lower() == edit["group"].lower() for g in mm)
            if edit.get("tier") == arrtool.RANK_SHIPPED:
                # back to this version's rank: only for a group with a move of the owner's, live or staged
                mv = self.materialize_moves(self.pending_edits()) or arrtool.new_rank_moves()
                if not has_move(mv) and not has_move(self.live_moves()):
                    raise ValueError(f"{edit['group']} has no rank move of yours: it has this version's rank already"
                                     if lib is None else f"{edit['group']} has no rank move of yours for {lib}: it "
                                     "has the rank every library uses already")
            elif not edit.get("tier"):
                raise ValueError("Pick a rank for the group first: nothing was staged")
            elif edit.get("tier") not in choices["tiers"]:
                raise ValueError("Rank: pick one of the ranks in the list.")
            else:
                # a move that would leave an x265 rank with no group (it would then match every x265 release) is
                # refused in words, on the rank data the staged moves make (the library's own, for a library move)
                if lib is None:
                    d_ = self.materialize(self.pending_edits())[0]
                else:
                    mv = self.materialize_moves(self.pending_edits())
                    if mv is None:
                        raise ValueError("an old full copy of the tier data is in use: convert it on Changes first, "
                                         "then move a group for one library. Nothing was staged.")
                    d_ = self.library_rank_data(mv, lib)
                why = arrtool.move_refusal(d_, edit["group"], edit["tier"])
                if why:
                    raise ValueError(why + ". Nothing was staged.")
            edit = {"kind": "move", "group": edit["group"], "tier": edit["tier"]}
            if lib is not None:
                edit["instance"] = lib
        elif k == "score":
            if edit.get("instance") not in choices["libraries"]:
                raise ValueError("Library: pick one of your libraries from the list.")
            if edit.get("key") not in choices["libraries"][edit["instance"]]:
                raise ValueError("Score: pick one of that library's scores from the list.")
            v = edit.get("value")
            if v not in (None, ""):
                try:
                    v = int(v)
                except (TypeError, ValueError):
                    raise ValueError("Score: a whole number from -20000 to 20000, or leave it empty to remove your override.")
                if not -20000 <= v <= 20000:
                    raise ValueError("Score: a whole number from -20000 to 20000, or leave it empty to remove your override.")
            place = edit.get("place")
            edit = {"kind": "score", "instance": edit["instance"], "key": edit["key"], "value": None if v in (None, "") else v}
            # Ranks → Legacy labels names where the score puts the label (its words on Changes); never from a form
            if isinstance(place, str) and LEGACY_PLACE_RX.match(place) and place != "default" \
                    and edit["value"] is not None and edit["key"] in legacy_label_keys(self._read_json(IMAGE_TIERS)):
                edit["place"] = place
        elif k == "ctier":
            edit = self._ctier_edit(edit, choices)
        elif k == "overlay":
            edit = self._overlay_edit(edit)
        elif k == "profile":
            edit = self._profile_edit(edit)
        elif k == "ack":
            edit = self._ack_edit(edit)
        elif k == "fmtkeep":
            edit = self._fmtkeep_edit(edit)
        elif k == "import":
            edit = self._import_edit(edit)
        elif k == "mode":
            edit = self._mode_edit(edit)
            if edit["mode"] is None:                 # the live mode again: a staged one for it goes
                edits = [e for e in self.pending_edits() if self._edit_key(e) != self._edit_key(edit)]
                self._write_pending(edits)
                return edits
        elif k == "decision":
            if edit.get("key") not in choices["decisions"]:
                raise ValueError("Setting: pick one of the settings in the list.")
            edit = {"kind": "decision", "key": edit["key"], "enabled": edit.get("enabled") in (True, "on", "true", "1")}
        else:
            raise ValueError(STALE_FORM)
        before = self.pending_edits()
        edits = [e for e in before if self._edit_key(e) != self._edit_key(edit)] + [edit]
        if k == "move":
            # a move (back to this version's rank too) must not leave another saved move unused: putting a group back
            # in a rank can make another move the one that empties it
            self._refuse_new_unused_moves(before, edits, edit["group"])
        if k == "move" and self.tiers_legacy() and not self._converting(edits):
            # an old full copy is in use: a move goes into rank-moves.json, so the copy's own moves come along as
            # the staged conversion (each listed on Changes), never left behind
            edits = self._with_conversion(edits)
        self._write_pending(edits)
        return edits

    def _refuse_new_unused_moves(self, before, after, group, removing=False):
        """ValueError when the staged rank moves after this change leave a move out (apply_rank_moves) that the
        moves before it didn't: said in words, nothing staged. removing: the change is Remove on Changes (_unstage),
        so taking a staged move away can't leave a move staged after it unused either"""
        try:
            shipped = self._read_json(IMAGE_TIERS)
            mb, ma = self.materialize_moves(before), self.materialize_moves(after)
        except (OSError, ValueError, KeyError, TypeError, arrtool.Abort):
            return                        # the model check in _write_pending has the last word
        if not isinstance(shipped, dict) or ma is None:
            return
        def unused(doc):
            base, sk = arrtool.apply_rank_moves(shipped, doc)
            out = [(g, None, why) for g, _, why in sk]
            for lib in (doc or {}).get("libraries") or {}:
                out += [(g, lib, why) for g, _, why in arrtool.library_tier_data(base, doc, lib)[1]]
            return out
        old = {(g.lower(), lib) for g, lib, _ in unused(mb)} if mb is not None else set()
        new = [(g + (f" for {lib}" if lib else ""), why) for g, lib, why in unused(ma) if (g.lower(), lib) not in old]
        if new:
            g, why = new[0]
            if removing:
                raise ValueError(f"without the staged change for {group}, your move of {g} could no longer be used: "
                                 f"{why}. Nothing was removed: remove the change for {g} first.")
            raise ValueError(f"with this change for {group}, your move of {g} could no longer be used: {why}. "
                             "Nothing was staged.")

    # -- the old full copy of the tier data (/config/tiers.json) -> rank-moves.json, staged like any change
    def conversion_edits(self):
        """the staged conversion of the old full copy: (the convert edit, a move edit per group the copy ranks
        differently from the image, where one move makes it). What no single move makes is listed in the convert
        edit, so the owner sees every difference: nothing is dropped without a line saying so"""
        copy_d, shipped = self._read_json(self.tiers_copy), self._read_json(IMAGE_TIERS)
        if not isinstance(copy_d, dict) or "x265_tiers" not in copy_d:
            raise ValueError(f"{self.tiers_copy} is not tier data: fix or remove it by hand")
        moves, other = arrtool.rank_moves_from_copy(copy_d, shipped)
        conv = {"kind": "convert", "copy_version": str(copy_d.get("version") or "?")[:20],
                "shipped_version": str(shipped.get("version") or "?")[:20], "moves": len(moves),
                "other": [[g, pc, ps] for g, pc, ps in other][:CONVERT_OTHER_MAX], "other_count": len(other)}
        return conv, [{"kind": "move", "group": g, "tier": t, "from_copy": True} for g, t in moves]

    def _with_conversion(self, edits):
        conv, moves = self.conversion_edits()
        keys = {self._edit_key(e) for e in edits}
        return [conv] + [m for m in moves if self._edit_key(m) not in keys] + \
            [e for e in edits if e.get("kind") != "convert"]

    def stage_conversion(self):
        """Changes' Stage the conversion: the old copy's moves into the pending rank-moves.json. -> moves staged"""
        with self.pending_lock:
            if not self.tiers_legacy():
                raise ValueError("there is no old tiers copy in use in /config: nothing to convert")
            edits = self.pending_edits()
            if self._converting(edits):
                raise ValueError("the conversion is staged already: see step 1")
            edits = self._with_conversion(edits)
            self._write_pending(edits)
            return sum(1 for e in edits if e.get("from_copy"))

    def conversion_view(self, edits=None):
        """Changes and the Ranks panel: the old copy's conversion, staged or not; None when no old copy is in use"""
        if not self.tiers_legacy():
            return None
        edits = self.pending_edits() if edits is None else edits
        conv = next((e for e in edits if e.get("kind") == "convert"), None)
        if conv is None:
            try:
                conv = self.conversion_edits()[0]
            except (OSError, ValueError, KeyError, TypeError, AttributeError) as e:
                return {"staged": False, "error": arrtool.redact(e)[:200]}
        return dict(conv, staged=self._converting(edits),
                    from_copy=sum(1 for e in edits if e.get("from_copy")))

    def rank_moves_view(self):
        """the Ranks panel: the owner's rank moves (live), each with this version's rank then and now"""
        try:
            doc = arrtool.load_rank_moves(self.moves_path)
            shipped = self._read_json(IMAGE_TIERS)
            insts = (self.cfg or {}).get("instances")
            rows = arrtool.rank_moves_rows(shipped, doc, insts if isinstance(insts, dict) else {})
        except (arrtool.Abort, OSError, ValueError, KeyError, TypeError) as e:
            return {"rows": [], "error": arrtool.redact(str(e).replace("STOP: ", "", 1))[:300]}
        return {"rows": rows, "error": None, "file": doc is not None}

    def tiers_source(self):
        if self.tiers_legacy():
            return "copy in /config"
        try:
            doc = arrtool.load_rank_moves(self.moves_path)
        except arrtool.Abort:
            return "moves"
        return "moves" if doc and doc["moves"] else "image"

    def _migrate_pending(self):
        """pending/ from before rank-moves.json held a whole staged tiers.json, and staged moves while an old copy is
        in use need the conversion: make pending/ again in today's shape (under pending_lock)"""
        old = os.path.join(self.pending_dir, "tiers.json")
        edits = self.pending_edits()
        moves = any(e.get("kind") == "move" for e in edits)
        need_conv = moves and self.tiers_legacy() and not self._converting(edits)
        if not (os.path.exists(old) or need_conv):
            return
        try:
            self._write_pending(self._with_conversion(edits) if need_conv else edits)
        except (ValueError, OSError, KeyError, TypeError, arrtool.Abort) as e:
            self.log("service").write(f"{self.clock():%m-%d %H:%M} the staged changes could not be made again in "
                                      f"the rank-moves shape: {arrtool.redact(e)}\n")

    def mode_staged(self, n):
        """the mode change staged for library n, or None"""
        return next((e for e in self.pending_edits() if e.get("kind") == "mode" and e.get("instance") == n), None)

    def mode_edit_words(self, e):
        """a Libraries Mode pick on the confirm page, in words: what is staged (or taken out), and what waits for it"""
        n = e["instance"]
        i = ((self.cfg or {}).get("instances") or {}).get(n) or {}
        app = APP_NAMES.get(i.get("app"), "the arr")
        if e["mode"] is None:
            return (f"{n}: back to {inst_mode_words(i)}: the staged type change is taken out "
                    "of Changes") if self.mode_staged(n) else ""
        extra = ""
        if e["mode"] == "tiered" and i.get("mode") != "tiered":
            # what Managed brings, in words (variants were hidden in the config diff before)
            extra = " " + " ".join(managed_features_words(n, i, managed_feats(self.cfg, n)))
        elif e.get("pack"):
            # what to know before a pack goes on (docs/tiers.md, "Before you turn a pack on")
            extra = " " + " ".join(kind_caveats(e["pack"], i.get("app")))
        return (f"{n}: {inst_mode_words(i)} → {mode_words(e['mode'], e.get('ladder'), e.get('pack'))}, "
                f"staged on Changes. Nothing is written to {app} until you plan and Apply.{extra.rstrip()}")

    def _mode_edit(self, edit):
        """a library's mode, staged: a library in the config whose live mode is read only or managed (anything else is
        set in the file), read only or managed with one of the config's ladders. mode None: back to the live one"""
        n = edit.get("instance")
        i = ((self.cfg or {}).get("instances") or {}).get(n)
        if not config_library(n, i):
            raise ValueError("library: one in the config")
        if lib_kind(i) is None:
            raise ValueError(f"{n}: its type is changed in the file only")
        mode, lad, pack = edit.get("mode"), edit.get("ladder"), edit.get("pack")
        if mode is None:
            return {"kind": "mode", "instance": n, "mode": None, "ladder": None}
        if mode in ("protect", "addon") and pack in (None, "uhd", "anime") and (mode == "addon" or pack is None):
            lad = None
        elif mode != "tiered" or pack is not None or lad not in set((self.cfg or {}).get("ladders") or {}):
            raise ValueError(f"{n}: Read only, Language guards only, Managed with one of the ladders, Managed (4K) "
                             "or Managed (anime)")
        why = kind_refusal(n, i, mode, pack, self.cfg)
        if why:
            raise ValueError(why)
        out = {"kind": "mode", "instance": n, "mode": mode, "ladder": lad}
        if pack:
            out["pack"] = pack
        return out

    def trash_ack_choices(self):
        """-> (keys TRaSH lists now that may be acknowledged, keys acknowledged in the config): "kind:group", lower
        case, from the trash-watch report and the config this service read (never from the request)"""
        tr = clean_report("trash", self.report("trash") or {}) or {}
        now = {f"{r.get('kind')}:{str(r.get('group')).lower()}" for r in tr.get("rows") or []
               if isinstance(r.get("group"), str) and not r.get("ack")}
        tw = (self.cfg or {}).get("trash_watch") if isinstance((self.cfg or {}).get("trash_watch"), dict) else {}
        acked = {str(x).lower() for x in tw.get("acknowledged") or []} if isinstance(tw.get("acknowledged"), list) \
            else set()
        return ({k for k in now if TRASH_ACK_RX.match(k)}, {k for k in acked if TRASH_ACK_RX.match(k)})

    def fmtkeep_choices(self):
        """{library: {format name: "foreign" | "own"}}: the formats the last good plan reports for a Managed library,
        that the owner may keep scored, stop scoring (foreign only) or leave for later, plus the ones the config
        already keeps or zeroes (so a choice can be taken back)"""
        out = collections.defaultdict(dict)
        pd = self.plan_details() or {}
        for f in pd.get("foreign") or []:
            if isinstance(f, dict) and f.get("name"):
                out[str(f.get("instance"))][str(f["name"])] = "foreign"
        for lib in pd.get("libraries") or []:
            for o in lib.get("own") or [] if isinstance(lib, dict) else []:
                if o.get("name") and o.get("why") != "retired format":
                    out[str(lib.get("instance"))].setdefault(str(o["name"]), "own")
        for n, ic in ((self.cfg or {}).get("instances") or {}).items():
            if isinstance(ic, dict):
                for key in ("keep_formats", "zero_formats"):
                    for x in ic.get(key) or [] if isinstance(ic.get(key), list) else []:
                        out[n].setdefault(str(x), "config")
        return out

    def fmt_recommended_picks(self, inst=None):
        """[(library, format, recommended choice)] for every format the last plan lists that has no choice yet (none
        staged, not in keep_formats / zero_formats), in Managed libraries only: worked out here from the plan file,
        never from the form. inst: one library, else all. At most 200"""
        staged = {(e.get("instance"), e.get("key")): e.get("choice") for e in self.pending_edits()
                  if isinstance(e, dict) and e.get("kind") == "fmtkeep"}
        insts = (self.cfg or {}).get("instances") or {}
        out = []
        for n, left in fmt_undecided(self.plan_details() or {}, staged).items():
            if (inst is not None and n != inst) or (insts.get(n) or {}).get("mode") != "tiered":
                continue
            ic = insts[n]
            done = {str(x) for k in ("keep_formats", "zero_formats") for x in
                    (ic.get(k) if isinstance(ic.get(k), list) else [])}
            out += [(n, nm, c) for nm, c in left if nm not in done]
        return out[:200]

    def _fmtkeep_edit(self, edit):
        """keep a format scored as it is (keep_formats), stop scoring it (zero_formats: a format this tool didn't
        build, 0 in the profiles it scores) or decide later (out of both): only a Managed library's format the last
        plan named, or one its config lists already"""
        n, name, choice = edit.get("instance"), str(edit.get("name") or ""), edit.get("choice")
        ic = ((self.cfg or {}).get("instances") or {}).get(n)
        if not isinstance(ic, dict) or ic.get("mode") != "tiered":
            raise ValueError("library: a Managed library of this config")
        if choice not in FMTKEEP_WORDS:
            raise ValueError(f"choice: one of {', '.join(FMTKEEP_WORDS)}")
        if not 0 < len(name) <= 120 or re.search(r"[\x00-\x1f\x7f]", name):
            raise ValueError("format: a format name, up to 120 characters")
        kind = self.fmtkeep_choices().get(n, {}).get(name)
        if kind is None:
            raise ValueError(f"{name} is not a format the last plan named for {n}: run plan again")
        if choice == "zero" and kind == "own":
            raise ValueError(f"{name} is one of the formats the plan takes over: keep it, or let the plan replace it")
        return {"kind": "fmtkeep", "instance": n, "key": name, "choice": choice}

    def _ack_edit(self, edit):
        """TRaSH "I disagree on purpose" (on) or Un-acknowledge (off): the key must be a row the last trash-watch
        listed (on) or an entry of trash_watch.acknowledged (off)"""
        key, on = str(edit.get("key") or "").lower()[:80], edit.get("on") in (True, "1", "on", "true")
        listed, acked = self.trash_ack_choices()
        if on and key not in listed:
            raise ValueError("that difference is not on the TRaSH page any more: run the TRaSH check again")
        if not on and key not in acked:
            raise ValueError("that entry is not in trash_watch.acknowledged")
        return {"kind": "ack", "key": key, "on": on}

    def _overlay_edit(self, edit, ov=None, model=None, snap=None):
        """a Keep/Efficient edit, checked: a library this tool may write whose features list the variant, the title's
        TVDB/TMDB id from the last audit (never from the request), and not already in that list"""
        ov = self.overlay_choices() if ov is None else ov
        n, v = edit.get("instance"), edit.get("variant")
        if n not in ov:
            raise ValueError(f"library: Keep/Efficient can be staged only for {', '.join(ov) or 'no library'} "
                             "(not Read only, and it has that variant)")
        if v not in ov[n]:
            raise ValueError(f"variant: one of {', '.join(ov[n])}")
        if len(str(edit.get("title") or "")) > 300:
            raise ValueError("title: up to 300 characters")
        app = (model or self.load_model()).c["instances"][n]["app"]
        ent = self.resolve_overlay_title(n, app, edit.get("item"), edit.get("title"), edit.get("year"), snap)
        idk = OVERLAY_ID[app]
        live = ((self.live_overlay()["instances"].get(n) or {}).get("variants") or {}).get(v) or []
        if any(isinstance(x, dict) and x.get(idk) == ent[idk] for x in live):
            raise ValueError(f"{ent['title']} is already in {n}'s {v} list")
        return {"kind": "overlay", "instance": n, "variant": v, "title": str(ent["title"]), "year": ent["year"],
                "id_key": idk, "id": ent[idk], "key": f"{idk}:{ent[idk]}"}

    def _profile_edit(self, edit):
        """a quality_profiles / delay_profiles / release_profiles override for one library (docs/profiles.md), checked
        here for shape; the model check in _write_pending then runs arrtool's own profile_conf_errors. Never on a
        protected library, and value None only stops managing the entry: the arr's profile stays as it is (nothing
        ever deletes a delay or release profile)"""
        n, sec = edit.get("instance"), edit.get("section")
        ic = ((self.cfg or {}).get("instances") or {}).get(n)
        if not isinstance(ic, dict) or ic.get("app") not in ("radarr", "sonarr"):
            raise ValueError("library: a Radarr or Sonarr library in the config")
        if ic.get("mode") == "protect":
            raise ValueError(f"{n} is read only: its profiles are never written, so nothing can be "
                             "staged for it")
        if sec not in PROFILE_KEYS:
            raise ValueError("section: quality_profiles, quality_sizes, delay_profiles or release_profiles")
        if sec == "release_profiles" and ic.get("app") != "sonarr":
            raise ValueError("release profiles are managed on Sonarr only")
        val = edit.get("value")
        if val is not None and (not isinstance(val, dict) or not val):
            raise ValueError("set at least one field, or tick Stop managing")
        if sec == "quality_profiles":
            m = str(edit.get("match") or "").strip()
            if not m or len(m) > 120 or any(ord(c) < 32 for c in m) or m.startswith("_"):
                raise ValueError("profile: the base profile's name (up to 120 characters)")
            if arrtool.variant_of(m):
                raise ValueError(f"profile: name the base profile ('{arrtool.base_of(m)}'); its variants follow it")
            if isinstance(val, dict) and "language" in val and \
                    ((ic.get("features") or {}) if isinstance(ic.get("features") or {}, dict) else {}).get(
                        "profile_language_any"):
                raise ValueError(f"{n}: its profile language is set to Any by Managed (the language formats decide); "
                                 "leave Language blank")
            label = m
        elif sec == "quality_sizes":
            m = str(edit.get("match") or "").strip()
            if not m or len(m) > 60 or any(ord(c) < 32 for c in m) or m.startswith("_"):
                raise ValueError("quality: a quality's name as the arr shows it (up to 60 characters)")
            if val is not None and (set(val) - set(arrtool.QS_FIELDS) or not all(
                    v is None or (isinstance(v, (int, float)) and not isinstance(v, bool)) for v in val.values())):
                raise ValueError("sizes: min, preferred and max in MB per minute")
            label = m
        elif sec == "delay_profiles":
            tags = edit.get("match")
            if not isinstance(tags, list) or len(tags) > 20 or not all(
                    isinstance(t, str) and re.match(r"^[A-Za-z0-9 ._-]{1,60}\Z", t) for t in tags):
                raise ValueError("tags: tag names, letters, digits and . _ - (none: the default profile)")
            m = sorted({t.strip().lower() for t in tags})
            label = ",".join(m)
            if val is not None:
                val = dict(val, tags=sorted({t.strip() for t in tags}, key=str.lower))
        else:
            m = str(edit.get("match") or "").strip()
            if not m or len(m) > 120 or any(ord(c) < 32 for c in m):
                raise ValueError("name: the release profile's name (up to 120 characters)")
            label = m
            if val is not None:
                val = dict(val, name=m)
        return {"kind": "profile", "instance": n, "section": sec, "match": m, "value": val,
                "key": f"{sec}:{label}"}

    def stage_bulk(self, variant, picks, keep_guard=False):
        """Stage selected as Keep / Efficient: several (library, arr id) at once into the pending overlay.json, each
        resolved and checked as one /changes/overlay is, then one model check. -> (staged, [why each was skipped]).
        keep_guard (a variant rule's Stage these…): a title in Keep, live or staged, is never staged as Efficient"""
        picks = list(dict.fromkeys(picks))
        if not picks:
            raise ValueError("tick at least one title first")
        if len(picks) > BULK_MAX:
            raise ValueError(f"at most {BULK_MAX} titles at once (you ticked {len(picks)})")
        if variant not in OVERLAY_VARIANTS:
            raise ValueError(f"variant: one of {', '.join(OVERLAY_VARIANTS)}")
        with self.pending_lock:
            try:
                ov, model = self.overlay_choices(), self.load_model()
            except arrtool.Abort as e:
                raise ValueError(f"the current config doesn't load: {e}")
            new, skipped = collections.OrderedDict(), []
            snap = self._overlay_snapshot()
            pend = self.pending_edits() if keep_guard else []
            for p in picks:
                m = re.match(r"^([^|\x00-\x1f]{1,100})\|([1-9]\d{0,8})\Z", str(p))
                if not m:
                    raise ValueError("a ticked row is not one title")
                try:
                    e = self._overlay_edit({"kind": "overlay", "instance": m.group(1), "variant": variant,
                                            "item": m.group(2)}, ov, model, snap)
                except ValueError as ex:
                    skipped.append(str(ex)[:200])
                    continue
                if keep_guard and variant == "Efficient" and self._kept(e, pend):
                    skipped.append(f"{e['title']} is in Keep (a rule never moves a kept title to Efficient)")
                    continue
                new[self._edit_key(e)] = e
            if not new:
                raise ValueError("nothing staged: " + "; ".join(skipped[:3]))
            edits = [e for e in self.pending_edits() if self._edit_key(e) not in new] + list(new.values())
            self._write_pending(edits)
        return len(new), skipped

    def _kept(self, e, pending):
        """is this overlay edit's title in its library's Keep list, live or staged?"""
        n = e["instance"]
        live = ((self.live_overlay()["instances"].get(n) or {}).get("variants") or {}).get("Keep") or []
        if any(isinstance(x, dict) and x.get(e["id_key"]) == e["id"] for x in live):
            return True
        return any(isinstance(p, dict) and p.get("kind") == "overlay" and p.get("instance") == n and
                   p.get("variant") == "Keep" and p.get("key") == e["key"] for p in pending)

    def stage_template(self, f):
        """Stage one profile template (the Templates page's Stage) for one library's base profile: the template is
        looked up again in profile-templates.json by its id (the form names it, never carries its value), then it is
        one quality_profiles edit, checked by _profile_edit and the model like any staged profile. -> its name"""
        tid = str(f.get("template") or "")
        if not TEMPLATE_ID_RX.match(tid):
            raise ValueError("template: not one this page listed")
        rep = clean_templates(read_json_or_none(os.path.join(self.state_dir, REPORTS["templates"])))
        t = next((x for x in (rep or {}).get("templates") or [] if x["id"] == tid), None)
        if not t:
            raise ValueError("that template is not in the last profile-templates read: run it again")
        if t["unusable"]:
            raise ValueError(f"{t['name']} can't be staged: " + "; ".join(t["unusable"]))
        tgt = str(f.get("target") or "")
        if tgt:
            inst, _, prof = tgt.partition("|")
        else:
            inst, prof = str(f.get("instance") or ""), str(f.get("profile") or "")
        ic = ((self.cfg or {}).get("instances") or {}).get(inst)
        if not isinstance(ic, dict) or ic.get("app") != t["app"]:
            raise ValueError(f"{t['name']} is a {APP_NAMES.get(t['app'], t['app'])} template: pick a "
                             f"{APP_NAMES.get(t['app'], t['app'])} library")
        val = collections.OrderedDict((k, v) for k, v in t["value"].items() if k in arrtool.QP_KEYS)
        extra = ""
        if "language" in val and (ic.get("features") or {}).get("profile_language_any"):
            val.pop("language")              # the library's features.profile_language_any already sets it
            extra = " (its language left out: Managed sets this library's profile language to Any)"
        val["_template"] = f"{t['source']}: {t['name']} ({tid}, read {rep.get('at') or '?'})"[:200]
        self.stage({"kind": "profile", "instance": inst, "section": "quality_profiles", "match": prof.strip(),
                    "value": val})
        return f"{t['source']} '{t['name']}' for {inst} · {prof.strip()}{extra}"

    # -- Settings → Import
    @staticmethod
    def _run_import(args, data):
        return subprocess.run(launch_argv(args), input=data, capture_output=True, timeout=IMPORT_TIMEOUT, cwd=HERE,
                              env=dict(os.environ, ARRTOOL_NO_NOTIFY="1"))

    def import_options(self):
        """the libraries an import may target: {app: [names]} (Radarr/Sonarr, not protected)"""
        out = {"radarr": [], "sonarr": []}
        for n, c in ((self.cfg or {}).get("instances") or {}).items():
            if isinstance(c, dict) and c.get("app") in out and c.get("mode") != "protect":
                out[c["app"]].append(n)
        return out

    def import_preview(self, source, data, opts):
        """run arrtool import on the uploaded bytes (stdin) -> the stored record {id, at, source, result}. The file
        itself is never written; only arrtool's proposal (keys and addresses already dropped) is kept"""
        if source not in arrtool.IMPORT_SOURCES:
            raise ValueError("pick the tool the file comes from")
        if not data:
            raise ValueError("pick the file first")
        if len(data) > arrtool.IMPORT_MAX_DB_BYTES or (data[:16] != arrtool.SQLITE_MAGIC and
                                                         len(data) > arrtool.IMPORT_MAX_BYTES):
            raise ValueError("the file is too large to be a settings file (1 MB, 8 MB for a database)")
        args = [sys.executable, ARRTOOL] + self.flags() + ["import", "--from", source, "-", "--json"]
        libs = self.import_options()
        for app in ("radarr", "sonarr"):
            v = str(opts.get(f"{app}_library") or "")
            if v:
                if v not in libs[app]:
                    raise ValueError(f"{APP_NAMES.get(app, app)} library: one of {', '.join(libs[app]) or 'none'}")
                args += [f"--{app}-library", v]
        for k in ("movies_section", "tv_section"):
            v = str(opts.get(k) or "").strip()
            if v:
                if not IMPORT_SECTION_RX.match(v):
                    raise ValueError("library name: up to 100 characters, no < or >")
                args += ["--" + k.replace("_", "-"), v]
        try:
            r = self._run_import(args, data)
        except subprocess.TimeoutExpired:
            raise ValueError(said_with("Reading the file took too long, so nothing was imported. Nothing was changed.",
                                       f"import --from {source}: over {IMPORT_TIMEOUT} s"))
        out = (r.stdout or b"").decode("utf-8", "replace") if isinstance(r.stdout, bytes) else (r.stdout or "")
        err = (r.stderr or b"").decode("utf-8", "replace") if isinstance(r.stderr, bytes) else (r.stderr or "")
        if r.returncode != 0:
            why = [x.split("STOP:", 1)[1].strip() for x in err.splitlines() if "STOP:" in x]
            raise ValueError(said_with(import_refused_words(source),
                                       arrtool.redact(why[-1] if why else f"import --from {source}: exit code "
                                                      f"{r.returncode}")[:ERR_DETAIL_MAX]))
        try:
            res = json.loads(out.strip().splitlines()[-1])
        except (ValueError, IndexError):
            raise ValueError(said_with(import_refused_words(source), f"import --from {source}: printed no result"))
        if not isinstance(res, dict) or not isinstance(res.get("proposal"), dict):
            raise ValueError(said_with(import_refused_words(source), f"import --from {source}: printed no result"))
        scrub_import_result(res)
        rec = {"id": secrets.token_hex(8), "at": iso(self.clock()), "source": source, "result": res}
        self._write_json(os.path.join(self.state_dir, IMPORT_PROPOSAL), rec)
        return rec

    def import_last(self):
        """the last import's record, or None"""
        try:
            rec = self._read_json(os.path.join(self.state_dir, IMPORT_PROPOSAL))
        except (OSError, ValueError):
            return None
        if not isinstance(rec, dict) or not IMPORT_ID_RX.match(str(rec.get("id") or "")) or \
                rec.get("source") not in arrtool.IMPORT_SOURCES or not isinstance(rec.get("result"), dict):
            return None
        if scrub_import_result(rec["result"]):
            # saved by an older version: a couldn't-map row could hold a credential; rewrite the file without it
            try:
                self._write_json(os.path.join(self.state_dir, IMPORT_PROPOSAL), rec)
            except OSError:
                pass
        return rec

    def _ago(self, when):
        """a state file's time in a plain-text line, the page's one date style: '3 h ago' (the local date and time
        when it is far off), '?' when unknown; never the raw ISO string"""
        return (rel_time(when, self.clock()) or when_plain(when)) if local_dt(when) else "?"

    def stage_import(self, f, picks):
        """Stage these: the ticked parts of the last import (named by its id, never carried in the form) as one
        staged change. -> what was staged"""
        rec = self.import_last()
        if not rec or str(f.get("id") or "") != rec["id"]:
            raise ValueError("that import is not the last one read: read the file again")
        prop = rec["result"].get("proposal") or {}
        blocks = {k: v for k, v in (prop.get("blocks") or {}).items() if f"block:{k}" in picks}
        insts = {k: v for k, v in (prop.get("instances") or {}).items() if f"lib:{k}" in picks}
        if not blocks and not insts:
            raise ValueError("tick at least one part to stage")
        todo = [str(b) for b in rec["result"].get("blockers") or [] if str(b).split(".", 1)[0] in blocks]
        if todo:
            raise ValueError("set these first, then read the file again: " + "; ".join(todo)[:300])
        self.stage({"kind": "import", "source": rec["source"], "id": rec["id"], "blocks": blocks,
                    "instances": insts})
        return ", ".join(list(blocks) + [f"{k} ({', '.join(v)})" for k, v in insts.items()])

    def _import_edit(self, edit):
        """an import: only the blocks and library keys an import may set, on libraries this tool may write, and no
        writer switch anywhere (AGENTS.md rule 8)"""
        src = edit.get("source")
        if src not in arrtool.IMPORT_SOURCES:
            raise ValueError("import: unknown tool")
        blocks, insts = edit.get("blocks") or {}, edit.get("instances") or {}
        if not isinstance(blocks, dict) or not isinstance(insts, dict) or not (blocks or insts):
            raise ValueError("import: nothing to stage")
        bad = [k for k in blocks if k not in arrtool.IMPORT_BLOCKS or not isinstance(blocks[k], dict)]
        if bad:
            raise ValueError(f"import: {', '.join(map(str, bad))} can't be staged from an import")
        cfg_i = ((self.cfg or {}).get("instances") or {})
        for n, v in insts.items():
            ic = cfg_i.get(n)
            if not isinstance(ic, dict) or ic.get("app") not in ("radarr", "sonarr"):
                raise ValueError(f"import: {n} is not a Radarr or Sonarr library in the config")
            if ic.get("mode") == "protect":
                raise ValueError(f"import: {n} is read only: nothing can be staged for it")
            if not isinstance(v, dict) or any(k not in arrtool.IMPORT_INSTANCE_KEYS for k in v):
                raise ValueError(f"import: {n}: only quality_profiles, quality_sizes and keep_formats")
            for k in ("quality_profiles", "quality_sizes"):
                if k in v and not isinstance(v[k], dict):
                    raise ValueError(f"import: {n}.{k} must be a map")
            kf = v.get("keep_formats")
            if kf is not None and not (isinstance(kf, list) and all(isinstance(x, str) and 0 < len(x) <= 120
                                                                    for x in kf)):
                raise ValueError(f"import: {n}.keep_formats must be a list of format names")

        def never(o, path):
            if isinstance(o, dict):
                for k, v in o.items():
                    if str(k) in arrtool.IMPORT_NEVER:
                        raise ValueError(f"import: {'.'.join(path + [str(k)])} turns a writer on or names "
                                         "read-only libraries: set it yourself on Settings")
                    never(v, path + [str(k)])
            elif isinstance(o, list):
                for x in o:
                    never(x, path)
        never(blocks, [])
        never(insts, ["instances"])
        if len(json.dumps([blocks, insts])) > IMPORT_EDIT_MAX:
            raise ValueError("import: too large to stage at once")
        iid = str(edit.get("id") or "")
        return {"kind": "import", "source": src, "id": iid if IMPORT_ID_RX.match(iid) else "", "blocks": blocks,
                "instances": insts, "key": f"import:{src}"}

    # ------------------------------------------------------------ TRaSH formats and size presets (vendored copy)
    def trash_format_libraries(self, app):
        """the libraries a TRaSH custom format may be staged for: this app, tiered or add-on (the modes that build
        custom_formats), never protected"""
        return [n for n, c in ((self.cfg or {}).get("instances") or {}).items()
                if isinstance(c, dict) and c.get("app") == app and c.get("mode") in ("tiered", "addon")]

    def trash_size_libraries(self, app):
        """the libraries a size preset may be staged for: this app, never protected"""
        return [n for n, c in ((self.cfg or {}).get("instances") or {}).items()
                if isinstance(c, dict) and c.get("app") == app and c.get("mode") in ("tiered", "ladder", "addon")]

    def stage_trash_formats(self, f):
        """Stage one TRaSH custom format (format=<trash id>, with the owner's score) or the required and default
        formats of one cf-group (group=<trash id>, each at score 0) into one library's custom_formats. Everything
        comes from the vendored catalog by id (the form never carries a format's conditions); conflicts.json is
        checked against the library's formats after the change, and the model check in _write_pending refuses a
        name the tool builds, a regex it can't compile and a score that breaks the ladder. -> what was staged"""
        app = str(f.get("app") or "")
        cat = arrtool.trash_catalog()
        if app not in ("radarr", "sonarr") or not cat:
            raise ValueError("TRaSH formats: no vendored copy to stage from (data/trash-formats.json)")
        ca = cat[app]
        inst = str(f.get("instance") or "")
        if inst not in self.trash_format_libraries(app):
            raise ValueError(f"library: a Managed or Language guards only {APP_NAMES.get(app, app)} library "
                             "(read-only libraries and libraries with their own ladder take no custom formats)")
        fid, gid = str(f.get("format") or ""), str(f.get("group") or "")
        if fid:
            if fid not in ca["formats"]:
                raise ValueError("format: not one the Templates page lists")
            raw = str(f.get("score") or "0").strip()
            if not re.match(r"^-?\d{1,5}\Z", raw) or not -10000 <= int(raw) <= 10000:
                raise ValueError("score: a whole number from -10000 to 10000 (0 marks releases without scoring them)")
            picks, score = [ca["formats"][fid]], int(raw)
            what = f"TRaSH format '{picks[0]['name']}' (score {score}) for {inst}"
        elif gid:
            g = next((x for x in ca["groups"] if x["id"] == gid), None)
            if not g:
                raise ValueError("group: not one the Templates page lists")
            picks = [ca["formats"][m["id"]] for m in g["formats"] if m["required"] or m["default"]]
            if not picks:
                raise ValueError(f"{g['name']} has no required or default format: stage its formats one by one")
            score = 0
            what = f"TRaSH {g['name']}: {plural(len(picks), 'format')} at score 0 for {inst}"
        else:
            raise ValueError("pick a format or a group")
        bad = [p["name"] for p in picks if p["unusable"]]
        if bad and fid:
            raise ValueError(f"{bad[0]} can't be staged: " + "; ".join(picks[0]["unusable"]))
        picks = [p for p in picks if not p["unusable"]]
        if not picks:
            raise ValueError("none of the group's formats can be staged: " + ", ".join(bad))
        edits = []
        for p in picks:
            val = json.loads(json.dumps(p["entry"]))
            val["score"] = score
            edits.append({"kind": "cformat", "instance": inst, "key": f"custom_formats:{p['name']}", "value": val})
        with self.pending_lock:
            pend = self.pending_edits()
            keys = {self._edit_key(e) for e in edits}
            after = [e for e in pend if self._edit_key(e) not in keys] + edits

            def clashes(es):
                ic = (self.materialize(es)[1].get("instances") or {}).get(inst) or {}
                keep = ic.get("keep_formats") if isinstance(ic.get("keep_formats"), list) else []
                return set(arrtool.trash_conflicts(ca, ic.get("custom_formats") or [], keep))
            new = clashes(after) - clashes(pend)
            if new:
                raise ValueError("TRaSH lists these as conflicting (use one of each): " + "; ".join(sorted(new)) +
                                 f". Nothing staged for {inst}.")
            try:
                self._write_pending(after)
            except ValueError as e:
                # a score too high for the ladder: one line with the highest that fits, not every rule it breaks
                if not (fid and score > 0 and str(e).startswith("that change breaks a scoring rule")):
                    raise
                top = self.trash_format_headroom(inst, pend, picks[0]["name"])
                if top is None:
                    raise
                raise ValueError(f"score {fmt_n(score)} is too high for {inst}: " + (
                    f"the highest that fits is {fmt_n(top)}" if top > 0 else "no positive score fits there now") +
                    ". All your formats' bonuses together must stay under the gap between two x265 ranks and under the "
                    "room an unknown group's x264 release has below the listed x264 groups, and a blocked release "
                    "must stay blocked. Nothing was staged.")
        return what + (f" (left out, can't be staged: {', '.join(bad)})" if bad else "")

    def trash_format_headroom(self, inst, edits=None, fmt=None):
        """the highest score a TRaSH format staged for library inst can have (arrtool.cf_score_headroom) with the
        edits staged (default: what is staged now); fmt: the format's name, whose own current score is left out.
        None when no limit applies or the config doesn't load."""
        try:
            m = self._staged_model(self.pending_edits() if edits is None else edits)
            return arrtool.cf_score_headroom(m, inst, fmt=fmt)
        except (arrtool.Abort, OSError, ValueError, KeyError, TypeError):
            return None

    def stage_trash_sizes(self, f, live_names=None):
        """Stage one TRaSH quality-size preset into one library's quality_sizes: one entry per quality, each through
        _profile_edit, then one model check. live_names: the qualities the Apps check read from that library (a
        quality it doesn't have is left out and named); None when it hasn't read any. -> what was staged"""
        app = str(f.get("app") or "")
        cat = arrtool.trash_catalog()
        if app not in ("radarr", "sonarr") or not cat:
            raise ValueError("TRaSH size presets: no vendored copy to stage from (data/trash-formats.json)")
        z = next((x for x in cat[app]["sizes"] if x["name"] == str(f.get("preset") or "")), None)
        if not z:
            raise ValueError("preset: not one the Templates page lists")
        inst = str(f.get("instance") or "")
        if inst not in self.trash_size_libraries(app):
            raise ValueError(f"library: a {APP_NAMES.get(app, app)} library that isn't read only")
        why = trash_size_fit(z, inst, ((self.cfg or {}).get("instances") or {}).get(inst))
        if why:
            raise ValueError(f"{inst}: TRaSH's {size_preset_words(z['name'])} preset {why}. Nothing was staged.")
        qs = list(z["qualities"].items())
        skipped = [q for q, _ in qs if live_names is not None and q not in live_names]
        qs = [(q, v) for q, v in qs if q not in skipped]
        if not qs:
            raise ValueError(f"{inst} has none of the preset's qualities")
        edits = [self._profile_edit({"instance": inst, "section": "quality_sizes", "match": q, "value": dict(v)})
                 for q, v in qs]
        with self.pending_lock:
            keys = {self._edit_key(e) for e in edits}
            self._write_pending([e for e in self.pending_edits() if self._edit_key(e) not in keys] + edits)
        return (f"TRaSH size preset '{z['name']}' for {inst}: {plural(len(qs), 'quality', 'qualities')}"
                + (f" (left out, {inst} doesn't have them: {', '.join(skipped)})" if skipped else ""))

    def live_quality_names(self, inst):
        """the quality names the Apps check last read from one library (its sizes, and on Sonarr 5 each profile's),
        or None when it has read none"""
        for lb in (self.profiles_page() or {}).get("libraries") or []:
            if isinstance(lb, dict) and lb.get("instance") == inst:
                live = lb.get("live") or {}
                names = {str(r.get("quality")) for r in live.get("sizes") or [] if isinstance(r, dict)}
                per = live.get("profile_sizes") if isinstance(live.get("profile_sizes"), dict) else {}
                names |= {str(r.get("quality")) for rows in per.values() if isinstance(rows, list)
                          for r in rows if isinstance(r, dict)}
                names.discard("None")
                return names or None
        return None

    def trash_templates_page(self, q):
        """/templates?show=formats|sizes, from the vendored catalog and the config this service read"""
        cat = arrtool.trash_catalog()
        note, err = self.flash.get(q.get("msg", ""), ""), self.flash.get(q.get("error", ""), "")
        if q.get("show") == "sizes":
            libs = {a: self.trash_size_libraries(a) for a in ("radarr", "sonarr")}
            have = {n: dict(c.get("quality_sizes") or {}) for n, c in ((self.cfg or {}).get("instances") or {}).items()
                    if isinstance(c, dict) and isinstance(c.get("quality_sizes"), dict)}
            return render_trash_sizes(cat, libs, have, note, err, (self.cfg or {}).get("instances") or {})
        libs = {a: self.trash_format_libraries(a) for a in ("radarr", "sonarr")}
        room = {}
        try:
            m = self.load_model()             # the live config: a GET writes nothing (staging checks the staged one)
            for n in sorted({n for ls in libs.values() for n in ls}):
                room[n] = arrtool.cf_score_headroom(m, n)
        except (arrtool.Abort, OSError, ValueError, KeyError, TypeError):
            room = {}
        pend = self.pending_edits()
        return render_trash_formats(cat, libs, trash_formats_in_use(self.cfg, pend), q, note, err,
                                    room=room, pending=pend)

    def unstage(self, index):
        with self.pending_lock:
            self._unstage(index)

    def _unstage(self, index):
        edits = self.pending_edits()
        if not 0 <= index < len(edits):
            raise ValueError("no such change")
        before = list(edits)
        gone = edits.pop(index)
        if gone.get("kind") == "move":
            # the same check as staging: removing a move must not leave a move staged after it unused
            self._refuse_new_unused_moves(before, edits, str(gone.get("group") or ""), removing=True)
        if gone.get("kind") == "convert" and self.tiers_legacy():
            # the moves from the old copy go with it (the copy stays in use); a move staged since needs it
            edits = [e for e in edits if not e.get("from_copy")]
            if any(e.get("kind") == "move" for e in edits):
                raise ValueError("a rank move you staged needs the conversion (an old full copy can't take a move): "
                                 "remove your moves first, or Discard all")
        self._write_pending(edits)

    def _staged_model(self, edits):
        """the Model the plan would load with these edits staged: the image's tiers and the staged rank-moves.json
        (or the old full copy, while it is in use), the staged config and overlay. Abort when it doesn't load."""
        cfg = self.materialize(edits)[1]
        ov = self.materialize_overlay(edits)
        moves = self.materialize_moves(edits)
        tmpdir = os.path.join(self.pending_dir, ".check")
        os.makedirs(tmpdir, exist_ok=True)
        cpath, opath = os.path.join(tmpdir, "instances.json"), os.path.join(tmpdir, "overlay.json")
        mpath = os.path.join(tmpdir, arrtool.RANK_MOVES_FILE)
        self._write_json(cpath, cfg)
        self._write_json(opath, ov)
        if moves is not None:
            self._write_json(mpath, arrtool.rank_moves_to_save(moves))
        try:
            return arrtool.Model(data_path=IMAGE_TIERS if moves is not None else self.tiers_copy, config_path=cpath,
                                 overlay_path=opath, moves_path=mpath if moves is not None else False)
        finally:
            shutil.rmtree(tmpdir, ignore_errors=True)

    def _write_pending(self, edits):
        cfg = self.materialize(edits)[1]
        ov = self.materialize_overlay(edits)
        moves = self.materialize_moves(edits)
        converting = self._converting(edits)
        live_cfg = self._read_json(self.config_path)
        live_ov = self.live_overlay()
        live_moves = self.live_moves() if moves is not None else None
        try:
            # the check loads what the plan will load
            m = self._staged_model(edits)
            broken = set()
            for n, c in m.c["instances"].items():
                if c["mode"] in ("tiered", "ladder", "addon"):
                    R = arrtool.Builder(m, n).build()
                    if c["mode"] == "tiered":
                        broken |= set(arrtool.tiered_score_invariants(m, n, R))
        except arrtool.Abort as e:
            raise ValueError(ctier_type_refusal(e) or f"that change doesn't build: {e}")
        # a staged score must keep the ladder's promises (verify checks the same): only problems this change adds
        # are refused, so a config that already breaks one can still take an unrelated change
        new = broken - self._ladder_problems()
        if new:
            raise ValueError("that change breaks a scoring rule: " + "; ".join(sorted(new)))
        # the tier data follows from the rank moves (or is the old copy, unchanged): the moves are compared, not it
        same_moves = _same_json(moves, live_moves)
        if not edits or (cfg == live_cfg and ov == live_ov and same_moves and not converting):
            self.discard()
            return
        for name, new, changed in ((arrtool.RANK_MOVES_FILE, moves, moves is not None and (not same_moves or converting)),
                                   ("instances.json", cfg, cfg != live_cfg), ("overlay.json", ov, ov != live_ov)):
            path = os.path.join(self.pending_dir, name)
            if changed:
                self._write_json(path, arrtool.rank_moves_to_save(new) if name == arrtool.RANK_MOVES_FILE else new)
            elif os.path.exists(path):
                os.remove(path)
        old = os.path.join(self.pending_dir, "tiers.json")       # a whole staged copy, from before rank-moves.json
        if os.path.exists(old):
            os.remove(old)
        self._write_json(os.path.join(self.pending_dir, "pending.json"),
                         {"updated": iso(self.clock()), "edits": edits})

    def _ladder_problems(self):
        """the tiered score checks that already fail on the live config (none when it doesn't load)"""
        try:
            live = self.load_model()
            return {f for n, c in live.c["instances"].items() if c["mode"] == "tiered"
                    for f in arrtool.tiered_score_invariants(live, n, arrtool.Builder(live, n).build())}
        except Exception:
            return set()

    def discard(self):
        with self.pending_lock:
            shutil.rmtree(self.pending_dir, ignore_errors=True)

    # ------------------------------------------------------------ Settings: saved keys and the page password
    def _store(self):
        """the saved store; raises ValueError when secrets.json exists but can't be read"""
        try:
            return arrtool.read_secrets(self.secrets_path, strict=True)
        except arrtool.SecretsUnreadable as e:
            raise ValueError(str(e)) from None

    def _save_store(self, d):
        """secrets.json, written whole, readable by the container's user only (0600), never logged"""
        tmp = self.secrets_path + ".tmp"
        fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as fh:
                json.dump(d, fh, indent=1)
                fh.flush()
                os.fsync(fh.fileno())     # XFS/btrfs can leave a renamed, never-flushed file empty after a power cut
            os.chmod(tmp, 0o600)
            os.replace(tmp, self.secrets_path)
            fsync_dir(self.secrets_path)
        except BaseException:
            try:
                os.unlink(tmp)
            except OSError:
                pass
            raise

    def password_set(self):
        """True also when secrets.json can't be read: fail closed (locked), never "no login" """
        try:
            d = self._store()
        except ValueError:
            return True
        pw = d.get("page")
        return isinstance(pw, dict) and bool(pw.get("hash")) and bool(d.get("session"))

    def auth_kind(self):
        """"token", "password" or None, now (not cached: the owner may delete the password from secrets.json)"""
        return "token" if self.token else ("password" if self.password_set() else None)

    def auth_on(self):
        """the page asks for a login: OPTIMIZEARR_TOKEN is set, or a password was set on Settings"""
        return bool(self.token) or self.password_set()

    def session_secret(self):
        if self.token:
            return self.token
        try:
            s = self._store().get("session")
        except ValueError:
            return None
        return s if isinstance(s, str) and len(s) >= 32 else None

    def session_nonce(self):
        """the server-side part of the session cookie, kept in secrets.json with the session secret: /logout makes a
        new one, which ends every session (every browser) at once"""
        try:
            n = self._store().get("session_nonce")
        except ValueError:
            return ""
        return n if isinstance(n, str) and re.fullmatch(r"[0-9a-f]{32}", n) else ""

    def end_sessions(self):
        """Log out: a new nonce, so no session cookie made before it (in any browser) is valid any more"""
        with self.secrets_lock:
            d = self._store()
            d["schema"] = 1
            d["session_nonce"] = secrets.token_hex(16)
            self._save_store(d)

    def _rehash(self, key, given, pw):
        """a right password hashed with fewer PBKDF2 rounds than PASSWORD_ROUNDS: hashed again at the new count,
        with a new salt. The session secret is kept, so nobody is logged out (for the viewer password, its salt is
        the viewer sessions' tag: those viewers log in again once)."""
        try:
            if int(pw.get("rounds") or 0) >= PASSWORD_ROUNDS:
                return
            salt = secrets.token_bytes(16)
            h = hashlib.pbkdf2_hmac("sha256", given.encode(), salt, PASSWORD_ROUNDS)
            with self.secrets_lock:
                d = self._store()
                cur = d.get(key)
                if not isinstance(cur, dict) or cur.get("hash") != pw.get("hash"):
                    return                              # changed meanwhile
                d[key] = dict(cur, salt=salt.hex(), hash=h.hex(), rounds=PASSWORD_ROUNDS)
                self._save_store(d)
        except (OSError, ValueError, TypeError):
            pass                                        # the old hash still works; try again at the next login

    def setup_code_path(self):
        return os.path.join(self.state_dir, SETUP_CODE_FILE)

    def setup_code(self, announce=False):
        """the one-time code that sets the first page password, while the page has no login: made when missing,
        kept 0600 in the state folder, and printed once to the container log (stdout) when made. Never in
        service.log, /api/status or the support bundle. None once a password or token exists."""
        if self.auth_on():
            return None
        p = self.setup_code_path()
        with self.setup_lock:
            try:
                with open(p, encoding="ascii") as fh:
                    code = fh.read().strip()
                if SETUP_CODE_RX.match(code):
                    if announce:
                        self._announce_setup_code(code, p)
                    return code
            except (OSError, UnicodeDecodeError):
                pass
            code = "-".join("".join(secrets.choice(SETUP_CODE_ALPHABET) for _ in range(4)) for _ in range(4))
            os.makedirs(self.state_dir, exist_ok=True)
            tmp = f"{p}.tmp{os.getpid()}"
            try:
                fd = os.open(tmp, os.O_CREAT | os.O_TRUNC | os.O_WRONLY, 0o600)
                with os.fdopen(fd, "w", encoding="ascii") as fh:
                    fh.write(code + "\n")
                os.chmod(tmp, 0o600)
                os.replace(tmp, p)
            except OSError:
                try:
                    os.unlink(tmp)
                except OSError:
                    pass
                raise
        self._announce_setup_code(code, p)
        return code

    @staticmethod
    def _announce_setup_code(code, path):
        """to stdout only (the container log): never service.log, which the support bundle carries. Only in the
        running service (main sets ANNOUNCE_SETUP_CODE), not when a test or a script builds a Service."""
        if not ANNOUNCE_SETUP_CODE:
            return
        print(f"Optimizearr: the page has no password yet. Setup code for the first password: {code} "
              f"(also in {path}; it works once)", flush=True)

    def setup_code_ok(self, given):
        """the code typed on Settings for the first password; any case, spaces and dashes ignored"""
        try:
            want = self.setup_code()
        except OSError:
            return False                              # can't be written or read: no first password until it can
        norm = lambda c: re.sub(r"[\s-]", "", str(c or "")).upper()   # noqa: E731
        return bool(want) and hmac.compare_digest(norm(given).encode(), norm(want).encode())

    def _drop_setup_code(self):
        with self.setup_lock:
            try:
                os.unlink(self.setup_code_path())
            except OSError:
                pass

    def set_password(self, new, again, first=False):
        """first run, or a change by someone logged in (the handler checks that). A new password ends every
        session: the session secret is new too."""
        if self.token:
            raise ValueError(f"the page uses {TOKEN_ENV}; a password can't be set while it is")
        if new != again:
            raise ValueError("the two passwords differ")
        if not PASSWORD_MIN <= len(new) <= 200:
            raise ValueError(f"use at least {PASSWORD_MIN} characters")
        if self.check_viewer_password(new):    # the owner is tried first at login: a viewer would log in as the owner
            raise ValueError("use a different password from the viewer password")
        salt = secrets.token_bytes(16)
        h = hashlib.pbkdf2_hmac("sha256", new.encode(), salt, PASSWORD_ROUNDS)
        with self.secrets_lock:
            d = self._store()
            if first and isinstance(d.get("page"), dict) and d["page"].get("hash"):
                raise ValueError("a password is already set: log in to change it")      # two first-run posts at once
            d["schema"] = 1
            d["page"] = {"salt": salt.hex(), "hash": h.hex(), "rounds": PASSWORD_ROUNDS}
            d["session"] = secrets.token_hex(32)
            self._save_store(d)
        self.log("service").write(f"{self.clock():%m-%d %H:%M} the page password was set on Settings\n")
        self._drop_setup_code()             # used once: a later first password needs a new code

    def check_password(self, given):
        try:
            pw = self._store().get("page")
        except ValueError:
            return False
        if not isinstance(pw, dict) or not pw.get("hash"):
            return False
        try:
            h = hashlib.pbkdf2_hmac("sha256", given.encode(), bytes.fromhex(pw["salt"]), int(pw.get("rounds") or 0))
        except (ValueError, TypeError, KeyError):
            return False
        ok = hmac.compare_digest(h.hex(), str(pw["hash"]))
        if ok:
            self._rehash("page", given, pw)
        return ok

    def wizard_key_rows(self):
        """key_rows, or [] when they can't be read (the done page goes on without the list)"""
        try:
            return self.key_rows()
        except (ValueError, OSError):
            return []

    def key_rows(self):
        """the Settings table: one row per variable the config uses, with where its value comes from. No value."""
        store, rows, seen = self._store(), [], {}
        asked = self.login_asked_kinds()
        for s in arrtool.secret_slots(self.cfg):
            if s["env"] in seen:
                seen[s["env"]]["labels"].append(s["label"])
                continue
            r = {"env": s["env"], "kind": s["kind"], "app": s.get("app"), "labels": [s["label"]],
                 "urls": arrtool.slot_urls(self.cfg, s["env"]),
                 "state": arrtool.saved_key_state(self.cfg, store, s["env"]),
                 "saved": ((store.get("keys") or {}).get(s["env"]) or {}).get("saved")}
            if key_is_optional(r) and r["kind"] in asked:
                r["login_asked"] = True
            t = self.key_test_result(s["env"])
            # the last test, if it ran after the key was saved: a refused key stays said after the flash is gone
            if t and (not r["saved"] or str(t.get("at") or "") >= str(r["saved"])):
                r["test"] = t
            seen[s["env"]] = r
            rows.append(r)
        for r in rows:
            rd = self.key_last_read(r)
            if rd:
                r["read"] = rd
        return rows

    def key_last_read(self, r):
        """K3: the latest job run that read this key without failing, after it was saved: {"by": the job's name,
        "at": iso}, or None. Libraries and Prowlarr: the Apps check's report read them (named there, not
        unreachable); a download client: the Apps check's row for it answered (KEY_DL_KINDS); the other apps (and the
        download clients too): a job that needs or reads that app (JOB_NEEDS, KEY_READ_JOBS) finished with exit code 0.
        Never a value"""
        if r.get("state") not in ("saved", "env") or key_is_notify(r):
            return None
        saved, got = str(r.get("saved") or ""), []
        kind = r.get("kind")
        if kind in ("arr", "prowlarr") + KEY_DL_KINDS:
            try:
                fl = self.report("fleet") or {}
            except Exception:                                   # noqa: BLE001  only words
                fl = {}
            at = str(fl.get("at") or "") if isinstance(fl, dict) else ""
            if at and (self.jobs.get("fleet") or {}).get("rc") in (0, None):
                if kind in KEY_DL_KINDS:
                    # K3: the Apps check reads each download client with its own key or login: its row answered
                    lbl = " ".join(str(x) for x in r.get("labels") or [])
                    rows_ = [x for x in fl.get("download_clients") or [] if isinstance(x, dict)
                             and x.get("kind") == kind and x.get("ok") and x.get("version")
                             and (not x.get("server") or f"(server: {x['server']})" in lbl)]
                    if rows_:
                        got.append(("fleet", at))
                elif kind == "prowlarr":
                    p_ = fl.get("prowlarr")
                    if isinstance(p_, dict) and p_.get("version"):
                        got.append(("fleet", at))
                else:
                    insts = fl.get("instances") if isinstance(fl.get("instances"), dict) else {}
                    bad = {str(x.get("name") if isinstance(x, dict) else x) for x in fl.get("unreachable") or []}
                    libs = [arrtool.slot_library(lb) for lb in r.get("labels") or []]
                    if libs and all(n and isinstance(insts.get(n), dict) and insts[n].get("version") and n not in bad
                                    for n in libs):
                        got.append(("fleet", at))
        if kind not in ("arr", "prowlarr"):
            for j, apps in list(JOB_NEEDS.items()) + list(KEY_READ_JOBS.items()):
                jb = self.jobs.get(j) or {}
                if kind in apps and jb.get("rc") == 0 and jb.get("last"):
                    got.append((j, str(jb["last"])))
        got = [(j, at) for j, at in got if local_dt(at) and (not saved or at >= saved)]
        if not got:
            return None
        j, at = max(got, key=lambda x: x[1])
        return {"by": job_label(j)[0], "at": at}

    def key_row(self, env):
        """the Keys row of one variable the config uses (key_rows), or None"""
        return next((r for r in self.key_rows() if r["env"] == env), None) if isinstance(env, str) else None

    def login_asked_kinds(self):
        """the download clients known to ask for a login: the Apps check's last row for one refused with HTTP 401 or
        403 (reports only, nothing is read here)"""
        try:
            fl = self.report("fleet") or {}
            rows = fl.get("download_clients") if isinstance(fl, dict) else None
            return {r["kind"] for r in rows if isinstance(r, dict) and r.get("kind") in LOGIN_OPTIONAL_KINDS
                    and not r.get("ok") and re.search(r"\b(?:401|403)\b", str(r.get("why") or ""))} \
                if isinstance(rows, list) else set()
        except Exception:                                   # noqa: BLE001  only words
            return set()

    def key_env_for(self, kind, name=None):
        """the variable that holds a library's (kind "arr", name) or an app's (kind, a config block) key: its name only,
        for a link to its row on Settings → Keys. None when the config names none."""
        try:
            c = self.cfg if isinstance(self.cfg, dict) else {}
            b = (c.get("instances") or {}).get(name) if kind == "arr" else c.get(kind)
            v = (b.get("api_key_env") or b.get("token_env") or b.get("pass_env")) if isinstance(b, dict) else None
            return v if isinstance(v, str) and _ENV_ANCHOR_RX.match(v) else None
        except Exception:
            return None

    def wizard_app_slots(self, draft):
        """the key slots of the apps picked on the wizard's step 5 that the config doesn't have yet, as the saved config
        will name them: [{env, kind, labels, url, state, login}] (no value). qBittorrent's login (WIZ_LOGIN_ENVS) is
        offered whether or not one is saved yet: its variables go in the config once one is"""
        cfg = self.cfg or {}
        # 1.0.5 (J3): an app in the config given a new address on step 5: its own slots, at the new address, so a key
        # typed in its row is saved for the address Save writes (as a picked app's is), never carried to it
        readdr = wizard_readdr(draft, cfg)
        if not (draft or {}).get("apps") and not readdr:
            return []
        draft = dict(draft, logins=sorted(set(draft.get("logins") or []) |
                                          {b for b in WIZ_LOGIN_BLOCKS if b in (draft.get("apps") or {})}))
        try:
            new, _f, err = wizard_preview(draft, cfg)
        except (ValueError, TypeError, KeyError):
            return []
        if err or not isinstance(new, dict):
            return []
        # a hand-added library's variable (step 2) is never an app's: its key isn't offered or saved here
        have = {s["env"] for s in arrtool.secret_slots(cfg)} | \
            {m.get("env") for m in draft.get("manual") or [] if isinstance(m, dict)}
        store, rows = self._store(), []
        asked = self.login_asked_kinds() | {
            a.get("block") for a in (self.detect_cached() or {}).get("apps") or [] if isinstance(a, dict)
            and any(isinstance(x, dict) and x.get("login") is True and x.get("address") in
                    (lambda p: p if isinstance(p, list) else [p])((draft.get("apps") or {}).get(a.get("block")))
                    for x in a.get("found") or [])}
        own = {(s["kind"], s["env"]) for s in arrtool.secret_slots(cfg) if s["kind"] in readdr}
        for sl in arrtool.secret_slots(new):
            mine = (sl["kind"], sl["env"]) in own
            if not mine and (sl["env"] in have or sl["kind"] not in (draft.get("apps") or {})) or \
                    any(r["env"] == sl["env"] for r in rows):
                continue
            login = sl["env"] in WIZ_LOGIN_ENVS.get(sl["kind"], {}).values()
            r = {"env": sl["env"], "kind": sl["kind"], "label": sl["label"],
                 "labels": [f"{sl['label']} at {sl['url']}" + (" (only if its web UI asks for a login)"
                                                                if login else "")],
                 "url": sl["url"], "state": arrtool.saved_key_state(new, store, sl["env"]), "login": login}
            if login and sl["kind"] in asked:
                r["login_asked"] = True
            rows.append(r)
        return rows

    def wizard_app_slots_unpicked(self, draft):
        """step 5's key fields for the apps not picked yet (and not in the config), shown from the start: the slots
        each would have once an address is picked in its row ([{env, kind, label, state: "unpicked", login}], no
        address, no value). A key typed in one is saved with the step's form after its pick goes in the draft, for
        that address; with no pick it is refused on its row. Bazarr (one key per server) and a local connection's
        Prowlarr (key from appdata) are left out"""
        cfg = self.cfg or {}
        draft = draft or {}
        apps = dict(draft.get("apps") or {})
        todo = [b for b in WIZARD_APP_BLOCKS if not cfg.get(b) and b not in apps
                and b not in WIZARD_MANY and not (b == "prowlarr" and not _wiz_static(cfg))]
        if not todo:
            return []
        # documentation addresses (RFC 5737), one port each: only the variable names are wanted, never a read
        apps.update({b: f"http://192.0.2.1:{20000 + k}" for k, b in enumerate(todo)})
        try:
            rows = self.wizard_app_slots(dict(draft, apps=apps))
        except (ValueError, TypeError, KeyError, OSError):
            return []
        # a variable the container sets wins over a saved key: its row says so, as a picked row does, with no field
        return [dict(r, state="env" if os.environ.get(r["env"]) else "unpicked", url=None,
                     labels=[r.get("label") or r["env"]]) for r in rows if r.get("kind") in todo]

    def wizard_app_key(self, env, value, draft):
        """step 5's Save for an app picked there: the key saved under the variable the saved config will name, for
        the address picked (bound to it as every saved key is). Not tested yet: arrtool reads the config, which
        doesn't name the app until Save; Settings → Keys tests it then."""
        if any(isinstance(m, dict) and m.get("env") == env for m in (draft or {}).get("manual") or []):
            raise ValueError(f"{env} is the key variable of a library added by hand on step 2, not an app's")
        rows = {r["env"]: r for r in self.wizard_app_slots(draft)}
        if env not in rows:
            raise ValueError("pick an address in this row first: a key is saved for the address it goes with "
                             "(type it again then)")
        if os.environ.get(env):
            # the container's variable wins over a saved key: one saved here would never be used (4.10)
            raise ValueError(f"{key_service_name({'labels': [rows[env].get('label') or env], 'env': env})} "
                             f"is set in the container, which wins over a key saved here: change or clear it there "
                             f"({UNRAID_EDIT_WORDS}{env})")
        value = (value or "").strip()
        if not value or len(value) > 512 or any(not 32 <= ord(ch) < 127 for ch in value):
            raise ValueError("a key is 1 to 512 printable characters")
        # a user name may be short, as on Settings → Keys (save_key); a key or password may not
        user = rows[env].get("login") and env == WIZ_LOGIN_ENVS.get(rows[env]["kind"], {}).get("user_env")
        if len(value) < 8 and not user:
            raise ValueError(short_key_words(rows[env]))
        if rows[env].get("login"):
            draft = dict(draft, logins=sorted(set(draft.get("logins") or []) | {rows[env]["kind"]}))
        new = wizard_preview(draft, self.cfg or {})[0]
        arrtool.add_secret(value)
        with self.secrets_lock:
            d = self._store()
            d["schema"] = 1
            d.setdefault("keys", {})[env] = {"value": value, "urls": arrtool.slot_urls(new, env),
                                            "saved": iso(self.clock())}
            self._save_store(d)
        self.log("service").write(f"{self.clock():%m-%d %H:%M} {env} was saved in the setup wizard\n")
        return rows[env]

    def wizard_step_keys(self, f, draft):
        """step 5's key fields, posted with the step's form (Next, Back, Update) once its picks are in the draft:
        appkey~ENV through wizard_app_key (an app picked here: the variable the saved config will name, for the
        address picked), cfgkey~ENV through the Keys gate (save_key, then its test) for an app already in the config.
        A blank field changes nothing. -> (saved variable names, {variable: why it was refused}, words); the
        refusals name the variable and the reason, never the value"""
        saved, errs, words = [], {}, []
        cfg_apps = {r["env"] for r in self.key_rows() if r.get("kind") in INTEGRATION_ORDER}
        for k in sorted(f):
            pre = next((p for p in WIZ_ROW_KEY_PREFIX.values() if k.startswith(p)), None)
            v = str(f.get(k) or "").strip()
            if not pre or not v:
                continue
            env = k[len(pre):]
            if not _wiz_env_ok(env):
                continue
            try:
                if pre == WIZ_ROW_KEY_PREFIX["pick"]:
                    row = self.wizard_app_key(env, v, draft)
                    st = self.wizard_load()
                    d2 = dict(st.get("draft") or draft, started=True)
                    if row.get("login"):              # a login saved: Save names its variables in the config
                        d2["logins"] = sorted(set(d2.get("logins") or []) | {row["kind"]})
                    self.wizard_store(dict(st, draft=d2, appkeys=list(st.get("appkeys") or []) + [env]))
                    saved.append(env)
                else:
                    if env not in cfg_apps:
                        raise ValueError("that is not a key of an app on this step")
                    ok, lines, kept_old, _t = self.save_and_test_key(env, v)
                    if ok:
                        self.after_key_ok()
                        saved.append(env)
                        words.append(key_test_words(lines))
                    else:
                        errs[env] = ("Not saved: its test failed, so the key saved before is still in use. "
                                     if kept_old else "Saved, but its test failed. ") + \
                            (key_test_words(lines) or KEY_TEST_TIMEOUT)
            except ValueError as e:
                errs[env] = arrtool.redact(str(e))[:200]
        with self.lock:
            self.wizard_key_errs = dict(errs)
        return saved, errs, " ".join(w for w in words if w)

    def block_keys_going(self, name, mutate):
        """Remove… on an Integrations card: the saved keys (variable names only) of that block that the config would
        no longer name after mutate, so its confirm page can say they go too"""
        cfg = self.cfg if isinstance(self.cfg, dict) else {}
        mine = {s_["env"] for s_ in arrtool.secret_slots(cfg) if s_["kind"] == name}
        if not mine:
            return []
        after = copy.deepcopy(cfg)
        mutate(after)
        used = {s_["env"] for s_ in arrtool.secret_slots(after)}
        saved = (self._store().get("keys") or {})
        return sorted(e for e in mine - used if e in saved)

    def keys_going_after(self, mutate):
        """Remove… on Settings → Libraries and Stop checking: the saved keys (variable names only) the config names
        now and would no longer name after mutate, so the confirm page can say they go too (block_keys_going's rule
        for a library: a key another library or app still names stays)"""
        cfg = self.cfg if isinstance(self.cfg, dict) else {}
        now = {s_["env"] for s_ in arrtool.secret_slots(cfg)}
        if not now:
            return []
        after = copy.deepcopy(cfg)
        mutate(after)
        used = {s_["env"] for s_ in arrtool.secret_slots(after)}
        saved = (self._store().get("keys") or {})
        return sorted(e for e in now - used if e in saved)

    def unused_key_rows(self):
        """Settings → Keys' second table: keys saved in secrets.json that no setting names (a library or app taken out
        by hand, or a key saved on the setup wizard's step 5 whose Save hasn't run), so none is left where the page
        can't see or remove it. [{env, saved, wizard}]: names and dates only, never a value"""
        used = {s_["env"] for s_ in arrtool.secret_slots(self.cfg or {})}
        try:
            keys = self._store().get("keys") or {}
            st = self.wizard_load()
        except (ValueError, OSError):
            return []
        pending = set(st.get("appkeys") or [])
        return [{"env": str(e), "saved": (v.get("saved") if isinstance(v, dict) else None), "wizard": e in pending}
                for e, v in sorted(keys.items(), key=lambda kv: str(kv[0])) if e not in used]

    def wizard_drop_unused_keys(self, envs, why="saved in the setup wizard for an app its Save didn't connect"):
        """the wizard's Save: a key saved on step 5 whose app the saved config doesn't name (set to Not now after it
        was saved) is removed from secrets.json, so the file holds only keys the config uses. Remove… on an
        Integrations card uses it the same way for the block's keys (why: what the log line says). Each removal is
        said in the service log by its variable name, as Settings → Keys' Remove is. -> the variables removed"""
        used = {s_["env"] for s_ in arrtool.secret_slots(self.cfg or {})}
        gone = []
        with self.secrets_lock:
            d = self._store()
            for env in envs or ():
                if env not in used and env in (d.get("keys") or {}):
                    del d["keys"][env]
                    gone.append(env)
            if gone:
                self._save_store(d)
        for env in gone:
            self.log("service").write(f"{self.clock():%m-%d %H:%M} {env} was removed: {why}\n")
        return gone

    def save_key(self, env, value, draft=None, manual=None):
        """the Keys gate: one variable the config uses, saved for the addresses that use it. draft (the setup
        wizard): {library: address} typed on its step 2 for libraries already in the config; the key is then
        saved for those addresses, so it is used once the wizard's Save writes them (and not before). manual: one
        library added by hand on that step (the draft's entry): its variable counts as the config's, at its address,
        as the wizard's Save will write it"""
        if manual:
            # a hand-added library's key never replaces one another library or app reads (a draft saved before
            # Add by hand checked this, or a config changed since)
            if not isinstance(manual, dict) or manual.get("env") != env:
                raise ValueError("that is not the key variable of the library added by hand")
            why = key_env_taken(self.cfg or {}, env, str(manual.get("name")))
            if why:
                raise ValueError(why)
        cfg_ = wizard_cfg(self.cfg, None, [manual] if manual else None)
        if env not in {s["env"] for s in arrtool.secret_slots(cfg_)}:
            raise ValueError("that is not a key this config uses")
        if os.environ.get(env):
            # the container's variable wins over a saved key: one saved here would never be used (4.10)
            raise ValueError(f"{key_service_name({'labels': [s_['label'] for s_ in arrtool.secret_slots(cfg_) if s_['env'] == env], 'env': env})} "
                             f"is set in the container, which wins over a key saved here: change or clear it there "
                             f"({UNRAID_EDIT_WORDS}{env})")
        user = any(s["env"] == env and s["label"].endswith("user name") for s in arrtool.secret_slots(cfg_))
        # the same rules for a value pasted on a save's confirm page (paste_take): a short one is refused on purpose,
        # since redaction hides only values of 8+ characters (arrtool.add_secret), so it would show in logs
        value = key_value_check(value, next(s for s in arrtool.secret_slots(cfg_) if s["env"] == env), user=user)
        arrtool.add_secret(value)
        with self.secrets_lock:
            d = self._store()
            d["schema"] = 1
            d.setdefault("keys", {})[env] = {"value": value, "urls": arrtool.slot_urls(
                wizard_cfg(self.cfg, draft, [manual] if manual else None), env),
                                            "saved": iso(self.clock())}
            self._save_store(d)
        self.log("service").write(f"{self.clock():%m-%d %H:%M} {env} was saved on Settings\n")

    def paste_offered(self, f):
        """R3: the secrets this save's confirm page asks for (paste_slots, on the live config and the saved store);
        none when the store can't be read (save_key would refuse anyway)"""
        try:
            store = self._store()
        except ValueError:
            return []
        return paste_slots(f, self.cfg or {}, store)

    def save_pasted(self, items):
        """R3: the secrets pasted on a save's confirm page, after that save: each through the Keys gate's own
        save_key (the config names it now), then one test for the app (a notification secret isn't tested: Send
        test sends one). None of them replaces a working key: paste_slots asks only for one not saved for this
        address. -> the answer's words, by name only, never a value"""
        said, test_env, saved = [], None, []
        for o, v in items:
            try:
                self.save_key(o["env"], v)
            except (ValueError, OSError) as e:
                # the config is saved already: said by name (redacted), and the rest still go through
                said.append(f"{paste_label(o)} not saved: {arrtool.redact(str(e))[:200]}.")
                continue
            saved.append(o)
            if o.get("kind") != "notify":
                test_env = o["env"]
        if not saved:
            return " ".join(said)
        names = " and ".join(paste_label(o) for o in saved)
        if test_env is None:
            said.insert(0, f"{names} saved. Press Send test on its row to try it.")
            return " ".join(said)
        try:
            ok, lines = self.test_key(test_env)
        except (ValueError, OSError):
            said.insert(0, f"{names} saved, not tested yet: press Test on its card.")
            return " ".join(said)
        if ok:
            self.after_key_ok()
        reason = key_reason(lines)
        said.insert(0, f"{names} saved and tested. {reason or 'It works.'}" if ok else
                    f"{names} saved, but the test failed. {reason}".strip())
        return " ".join(said)

    def remove_key(self, env):
        with self.secrets_lock:
            d = self._store()
            if env in (d.get("keys") or {}):
                del d["keys"][env]
                self._save_store(d)
                self.log("service").write(f"{self.clock():%m-%d %H:%M} {env} was removed on Settings\n")

    def saved_secret(self, env):
        """a value saved on Settings for env, if the config still uses it at the address it was saved for"""
        try:
            store = self._store()
        except Exception:
            return None
        if arrtool.saved_key_state(self.cfg, store, env) != "saved":
            return None
        v = store["keys"][env]["value"]
        arrtool.add_secret(v)
        return v

    # ------------------------------------------------------------ the page writes its own config (Settings)
    def _keep_config_copy(self, raw, prefix, now):
        """keep raw (a config file's old text) as state/config-backups/<prefix>-<stamp>.json, under a name no backup
        has (a rollback in the same second as its backup must not overwrite it), and prune that prefix to
        CONFIG_BACKUPS_KEEP. -> the backup's name, or ValueError"""
        bdir = os.path.join(self.state_dir, "config-backups")
        os.makedirs(bdir, exist_ok=True)
        for step in range(3600):
            bname = f"{prefix}-{now + datetime.timedelta(seconds=step):%Y%m%d-%H%M%S}.json"
            try:
                fh = open(os.path.join(bdir, bname), "xb")
            except FileExistsError:
                continue
            break
        else:
            raise ValueError("could not name a config backup: state/config-backups is full of future names")
        try:
            with fh:
                fh.write(raw if isinstance(raw, bytes) else raw.encode("utf-8"))   # bytes: kept exactly as they were
                fh.flush()
                os.fsync(fh.fileno())
        except OSError:
            # an empty or half-written backup would count toward CONFIG_BACKUPS_KEEP and push out a good one
            try:
                os.remove(os.path.join(bdir, bname))
            except OSError:
                pass
            raise
        for old in sorted(f for f in os.listdir(bdir) if f.startswith(prefix + "-"))[:-CONFIG_BACKUPS_KEEP]:
            os.remove(os.path.join(bdir, old))
        return bname

    def _note_config_backup(self, name, summary):
        """keep one line about the save that made a config backup (CONFIG_SUMMARIES in the state folder: names of the
        areas and a count, never a value), for Config backups' list. A note that can't be written costs only the
        line: the save goes on"""
        path = os.path.join(self.state_dir, CONFIG_SUMMARIES)
        try:
            notes = arrtool.read_json_quiet(path)
            notes = notes if isinstance(notes, dict) else {}
            have = set(os.listdir(os.path.join(self.state_dir, "config-backups")))
            notes = {k: v for k, v in notes.items() if k in have and isinstance(v, str)}
            notes[name] = str(summary)[:200]
            arrtool.write_json_atomic(path, notes)
        except (OSError, ValueError, TypeError):
            pass

    def config_backup_notes(self):
        notes = arrtool.read_json_quiet(os.path.join(self.state_dir, CONFIG_SUMMARIES))
        return {k: v for k, v in notes.items() if isinstance(v, str)} if isinstance(notes, dict) else {}

    def reload_if_changed(self):
        """a page that draws config forms (Settings, the setup wizard) picks up a hand edit of the file at once, the
        way the next tick would: the forms then carry the stamp of the file as it is, so they aren't refused as stale
        for a cycle. _maybe_reload compares the stamp, so an unchanged file costs one stat"""
        if not hasattr(self, "lock") or not getattr(self, "config_path", None):
            return
        try:
            with self._quiet_lock():
                self._maybe_reload(self.clock())
        except Exception as e:                          # the tick tries again; the page still draws
            self.log("service").write(f"{datetime.datetime.now():%m-%d %H:%M} reload on page draw failed: "
                                      f"{arrtool.redact(e)}\n")

    def drawn_stamp(self):
        """the cfg_stamp for a Settings form drawn now: the config the page shows (as loaded) and the staged edits"""
        return settings_stamp(getattr(self, "cfg_stamp", None), self.pending_edits())

    def file_stamp(self):
        """config_stamp of the file as it is now, or None when it can't be read"""
        try:
            return config_stamp(self.config_path)
        except OSError:
            return None

    def save_config(self, mutate, what, allow_corrupt_cur=False, expect_stamp=None):
        """change Optimizearr's own config from the page: mutate(cfg) edits a copy; the result must pass the same
        checks as at start (service block and the arrtool model) before anything is written. The old file is kept
        in state/config-backups first, the new one replaces it in one step, and the service reloads it at once.
        Never touches an arr. -> the backup's file name when something changed (taken under the write lock, so a
        second save at the same moment can't swap it), else False. mutate may raise ValueError to refuse: it sees
        the file as it is under the lock. allow_corrupt_cur (a rollback only): a live file that isn't a JSON object
        is kept as state/config-backups/corrupt-instances-<stamp>.json and mutate starts from {}. expect_stamp: the
        file's config_stamp the form was checked against (a Settings form's cfg_stamp); a file changed since is
        refused. The file is read as bytes, kept as those bytes, and must be UTF-8."""
        # pending_lock, then config_write_lock: the order Apply's promotion takes them in. Nothing can be staged and
        # promoted between the check and the write, and the two never write instances.json at once
        with self.pending_lock:
            edits = self.pending_edits()
            with self.config_write_lock:
                if expect_stamp is not None and self.file_stamp() != expect_stamp:
                    raise ValueError(STALE_SETTINGS)
                with open(self.config_path, "rb") as fh:
                    raw = fh.read()
                try:
                    cur = json.loads(raw.decode("utf-8"))           # strict: a byte that isn't UTF-8 is refused
                except UnicodeDecodeError:
                    if not allow_corrupt_cur:
                        raise ValueError(f"{self.config_path} is not UTF-8 text (a hand edit saved in another "
                                         "encoding?): fix the file by hand; nothing was changed") from None
                    cur = None
                except ValueError:
                    cur = None
                corrupt = not isinstance(cur, dict)
                if corrupt and not allow_corrupt_cur:
                    raise ValueError(f"{self.config_path} is not a valid JSON object: fix it by hand, or roll back "
                                     "to a backup under Settings → General → Config backups")
                new = {} if corrupt else copy.deepcopy(cur)
                try:
                    mutate(new)
                except (KeyError, TypeError, AttributeError, IndexError) as e:
                    # the file isn't what the form was checked against (a hand edit since): refused, never a 500
                    self.log("service").write(f"{self.clock():%m-%d %H:%M} a Settings save was refused: the file "
                                              f"changed under it ({type(e).__name__})\n")
                    raise ValueError(STALE_SETTINGS) from None
                if not corrupt and new == cur:
                    return False
                if edits:
                    # only a save that sets what a staged change sets waits for it; any other save
                    # goes ahead, and the staged files are made again from the new config below
                    clash = self._staged_clash(cur, new, edits)
                    if clash:
                        raise ValueError("This wasn't saved: a change waiting on Changes sets the same thing "
                                         f"({clash_words(clash)}). Apply or discard it there first, then save "
                                         "again, so the two don't overwrite each other.")
                self.config_model_check(new)                           # ValueError says what is wrong
                text = json.dumps(new, indent=2, ensure_ascii=False) + "\n"
                now = self.clock()
                # a corrupt file is kept apart from the rollback list: it can't be rolled back to, and it must not
                # push a good backup out of CONFIG_BACKUPS_KEEP
                backup = self.last_config_backup = self._keep_config_copy(
                    raw, "corrupt-instances" if corrupt else "instances", now)
                tmp = self.config_path + ".page-tmp"
                try:
                    with open(tmp, "w", encoding="utf-8") as fh:
                        fh.write(text)
                        fh.flush()
                        os.fsync(fh.fileno())
                    try:
                        os.chmod(tmp, stat.S_IMODE(os.stat(self.config_path).st_mode))
                    except OSError:
                        pass
                    os.replace(tmp, self.config_path)
                except BaseException:
                    try:
                        os.remove(tmp)
                    except OSError:
                        pass
                    raise
                if not corrupt:
                    # after the replace: a save that failed leaves no "Before a save" line for itself
                    self._note_config_backup(backup, ("Before a roll back: " if str(what).startswith(
                        "rolled back to") else "Before a save: ") + config_save_summary(cur, new))
            if edits:
                self._restage_after_save(edits)
        self.log("service").write(f"{now:%m-%d %H:%M} config saved from Settings: {what} (old copy in "
                                  "state/config-backups)\n")
        with self._quiet_lock():            # tick reads cfg, next and the upgrade search under this lock
            self._maybe_reload(now, force=True)
        self.want_verify()                  # the config check runs by itself once nothing is staged
        return backup or True

    def staged_paths(self):
        """the config keys the staged edits set (["*"]: they can't be laid on the live config, so every form locks)"""
        edits = self.pending_edits()
        if not edits:
            return []
        try:
            return config_paths(self._read_json(self.config_path), self.materialize(edits)[1])
        except Exception:                    # noqa: BLE001  fail closed
            return ["*"]

    def _staged_clash(self, cur, new, edits):
        """the first config key a save changes that the staged edits change too (or a key inside the other), else
        None. Staged edits that can't be laid on the live config count as touching everything: fail closed."""
        try:
            staged = config_paths(cur, self.materialize(edits)[1])
        except Exception:                    # noqa: BLE001  anything that can't be compared is a clash
            return "the same settings"
        return paths_clash(config_paths(cur, new), staged)

    def _restage_after_save(self, edits):
        """a save that went ahead under staged edits: pending/ is made again from the new live config, and the last
        plan (made from the old one) is marked out of date, so Apply waits for a new plan"""
        try:
            self._write_pending(edits)
        except (ValueError, OSError, KeyError, TypeError) as e:
            self.log("service").write(f"{self.clock():%m-%d %H:%M} the staged changes could not be made again "
                                      f"after a Settings save: {arrtool.redact(e)}\n")
        if isinstance(self.plan_result, dict) and self.plan_result.get("at"):
            self.plan_result = dict(self.plan_result, config_moved=True)

    # ------------------------------------------------------------ Apps: Stop checking an old copy, and its undo
    def _fix_journal(self, what, fix, phase, error=None, file="instances.json"):
        """one row in today's actions journal (History shows it): no config text, only what changed"""
        j = arrtool._ActJournal(os.path.join(self.state_dir, "journals", f"actions-{self.clock():%Y%m%d}.jsonl"),
                                what)
        extra = {"phase": phase, "fix": fix}
        if error:
            extra["error"] = arrtool.redact(error)[:200]
        j.write("optimizearr", "CONFIG", file, None, **extra)

    def stop_checking_check(self, n):
        fl = self.report("fleet")
        if not stop_checking_ok(n, self.libs(), archived_down(fl if isinstance(fl, dict) else {})):
            raise ValueError("Stop checking is only for a library in the config that the last app check could not "
                             "reach and that is marked \"archived\": true (or named _archive…)")
        why = config_refs_refusal(getattr(self, "cfg", None) or {}, n)   # Remove…'s rule: nothing else may name it
        if why:
            raise ValueError(why)

    def stop_checking(self, n):
        """take one unreachable old copy out of this tool's own config (save_config: checked, backed up, reloaded).
        Never touches the arr. Its saved key goes too, unless another library or app still names it. -> (the
        backup's name (its undo puts it back), the saved keys removed)"""
        self.stop_checking_check(n)
        what = f"Stop checking {n}"
        self._fix_journal(what, {"do": "stop-checking", "instance": n}, "attempt")

        def mutate(c):
            why_ = config_refs_refusal(c, n)                # again, on the file as it is under the write lock
            if why_:
                raise ValueError(why_)
            (c.get("instances") or {}).pop(n, None)
        going = self.stop_checking_keys(n)
        try:
            changed = self.save_config(mutate, f"stop checking {n} (taken out of instances)")
        except (ValueError, OSError) as e:
            self._fix_journal(what, {"do": "stop-checking", "instance": n}, "error", str(e))
            raise
        if not changed:
            self._fix_journal(what, {"do": "stop-checking", "instance": n}, "error", "nothing changed")
            raise ValueError(f"{n} is not in the config any more")
        b = changed if isinstance(changed, str) else self.last_config_backup
        self._fix_journal(what, {"do": "stop-checking", "instance": n, "backup": b}, "ok")
        # its saved key goes with it (secrets.json holds only keys the config names), as Remove… does
        gone = self.wizard_drop_unused_keys(going, why=f"its library was taken out by Stop checking ({n})") \
            if going else []
        return b, gone

    def stop_checking_keys(self, n):
        """the saved keys Stop checking n would remove (names only), for its confirm page"""
        def mutate(c):
            (c.get("instances") or {}).pop(n, None)
        try:
            return self.keys_going_after(mutate)
        except (ValueError, OSError):
            return []

    def _stop_backup(self, n, backup):
        """(the backup's config, the config now) for Stop checking's undo, checked: the journal's own backup for n,
        and nothing else in the config changed since"""
        if not re.fullmatch(r"instances-\d{8}-\d{6}\.json", backup or ""):
            raise ValueError("backup: the name Stop checking gave")
        if not any(isinstance(r.get("undo"), dict) and r["undo"].get("backup") == backup and
                   r["undo"].get("instance") == n for r in self.fix_recent()):
            raise ValueError(f"{backup} is not the latest Stop checking of {n}: put it back by hand from "
                             "state/config-backups")
        try:
            with open(os.path.join(self.state_dir, "config-backups", backup), encoding="utf-8") as fh:
                old = json.load(fh)
            with open(self.config_path, encoding="utf-8") as fh:
                cur = json.load(fh)
        except (OSError, ValueError):
            raise ValueError(f"{backup} can't be read any more (backups are rotated): put {n} back by hand")
        if not isinstance(old, dict) or n not in (old.get("instances") or {}):
            raise ValueError(f"{backup} has no {n}")
        want = copy.deepcopy(old)
        del want["instances"][n]
        if want != cur:
            raise ValueError(f"the config changed since {n} was taken out: put it back by hand from "
                             f"state/config-backups/{backup}")
        return old

    def stop_checking_undo(self, n, backup):
        old = self._stop_backup(n, backup)
        what = f"Undo Stop checking {n}"
        fix = {"do": "stop-checking-undo", "instance": n, "backup": backup}
        self._fix_journal(what, fix, "attempt")

        def mutate(c):
            want = copy.deepcopy(old)
            del want["instances"][n]
            if want != c:                      # checked again under the write lock: a Settings save in between
                raise ValueError(f"the config changed since {n} was taken out: put it back by hand from "
                                 f"state/config-backups/{backup}")
            c.clear()
            c.update(copy.deepcopy(old))
        try:
            self.save_config(mutate, f"put {n} back from {backup} (undo Stop checking)")
        except (ValueError, OSError) as e:
            self._fix_journal(what, fix, "error", str(e))
            raise
        self._fix_journal(what, fix, "ok")
        return f"{n} is back in the config (from {backup})."

    def ix_acted_journal(self, days=7):
        """the Prowlarr priorities set from the page (Try it last…, Set the suggested priorities…, their Undo),
        read back from the actions journals the way fix_recent reads them -> {Prowlarr id: (time, "indexer-priority",
        "N")}, the newest ok write of each id: what ix_acted held before a restart. Retention stays the journals'.
        Pages read reports many times each, so the answer is kept until a journal file's name, size or time changes;
        only lines naming indexer-priority are parsed, and none is skipped for being early in a long day"""
        d = os.path.join(self.state_dir, "journals")
        since = (self.clock() - datetime.timedelta(days=days)).strftime("%Y%m%d")
        try:
            names = sorted(f for f in os.listdir(d) if re.fullmatch(r"actions-\d{8}\.jsonl", f) and f[8:16] >= since)
        except OSError:
            return {}
        key = []
        for f in names:
            try:
                st = os.stat(os.path.join(d, f))
            except OSError:
                continue
            key.append((f, st.st_mtime_ns, st.st_size))
        key = (d, tuple(key))
        cached = getattr(self, "_ix_journal_cache", None)
        if cached and cached[0] == key:
            return dict(cached[1])
        out = {}
        for f, _m, _s in key[1]:
            try:
                with open(os.path.join(d, f), errors="replace") as fh:
                    lines = [x for x in fh if '"indexer-priority"' in x]
            except OSError:
                continue
            for line in lines[-IX_JOURNAL_LINES:]:
                try:
                    r = json.loads(line)
                except ValueError:
                    continue
                fx = r.get("fix") if isinstance(r, dict) and r.get("phase") == "ok" else None
                if not isinstance(fx, dict) or fx.get("do") != "indexer-priority":
                    continue
                t, v, at = fx.get("target"), fx.get("after"), local_dt(r.get("at"))
                t = int(t) if isinstance(t, str) and re.fullmatch(r"\d{1,9}", t) else t
                if not (isinstance(t, int) and not isinstance(t, bool) and isinstance(v, int)
                        and not isinstance(v, bool) and at):
                    continue
                if t not in out or out[t][0] <= at:
                    out[t] = (at, "indexer-priority", str(v))
        self._ix_journal_cache = (key, dict(out))
        return out

    def fix_recent(self, days=7):
        """the Apps fix buttons' writes of the last days, newest first, each with its Undo: the same action with the
        old value (only the latest change of that setting), or the config backup Stop checking made"""
        d = os.path.join(self.state_dir, "journals")
        since = (self.clock() - datetime.timedelta(days=days)).strftime("%Y%m%d")
        try:
            names = sorted((f for f in os.listdir(d) if re.fullmatch(r"actions-\d{8}\.jsonl", f) and f[8:16] >= since),
                           reverse=True)
        except OSError:
            return []
        rows, failed = [], []
        for f in names:
            try:
                with open(os.path.join(d, f), errors="replace") as fh:
                    lines = fh.readlines()[-2000:]
            except OSError:
                continue
            for line in lines:
                try:
                    r = json.loads(line)
                except ValueError:
                    continue
                if isinstance(r, dict) and r.get("phase") == "ok" and isinstance(r.get("fix"), dict):
                    rows.append(r)
                elif isinstance(r, dict) and r.get("phase") == "error" and isinstance(r.get("fix"), dict) and \
                        str(r.get("error") or "").startswith("read back"):
                    failed.append((str(r.get("at") or ""), json.dumps(r["fix"], sort_keys=True, default=str)))
        rows.sort(key=lambda r: str(r.get("at") or ""), reverse=True)
        seen, out = set(), []
        for r in rows:
            fx = r["fix"]
            fk = json.dumps(fx, sort_keys=True, default=str)
            if any(k == fk and at >= str(r.get("at") or "") for at, k in failed):
                # the write went through but its read back didn't show the new value: no Undo for it
                out.append({"at": str(r.get("at") or ""), "what": arrtool.redact(str(r.get("what") or ""))[:200],
                            "undo": None, "why": "not read back: look in the app"})
                continue
            do = str(fx.get("do") or "")
            k = (do.replace("-undo", ""), str(fx.get("instance") or ""), str(fx.get("target") or ""),
                 str(fx.get("field") or ""))
            latest = k not in seen
            seen.add(k)
            undo, why = None, ""
            if do in arrtool.FIX_FIELD_ACTIONS or do in arrtool.FIX_COMPUTED_ACTIONS:
                v = fix_undo_value(fx.get("before"))
                try:
                    ok = v is not None and arrtool.fix_value(do, v) is not None
                except arrtool.Abort:
                    ok = False
                # the media-management buttons take no target (one record per app): their Undo sends none either
                tgt = "" if do in arrtool.FIX_NO_TARGET_ACTIONS else str(fx.get("target") or "")
                if not latest:
                    why = "changed again since"
                elif not ok or not (do in arrtool.FIX_NO_TARGET_ACTIONS or re.fullmatch(r"\d{1,9}", tgt)):
                    why = "no old value to put back"
                else:
                    undo = {"do": do, "target": tgt, "value": v,
                            "label": "Put the old host back…" if do == "proxy-host" else "Undo…"}
                    if not tgt:
                        del undo["target"]
                    if do not in arrtool.FIX_PROWLARR_ACTIONS:
                        undo["instance"] = str(fx.get("instance") or "")
            elif do == "stop-checking":
                if latest and re.fullmatch(r"instances-\d{8}-\d{6}\.json", str(fx.get("backup") or "")):
                    undo = {"form": "config", "section": "stop_checking_undo", "instance": str(fx.get("instance")),
                            "backup": str(fx["backup"]), "label": "Put it back…"}
                else:
                    why = "put back since" if not latest else "no backup"
            elif do in arrtool.FIX_DANGER_ACTIONS:
                why = "can't be undone"
            elif do in ("config-rollback", "moves-rollback"):
                why = "roll back to " + str(fx.get("saved_as") or "the copy it kept") + " on Settings → General → Config backups"
            else:
                why = "nothing to undo" if do != "stop-checking-undo" else "put back"
            out.append({"at": str(r.get("at") or ""), "what": arrtool.redact(str(r.get("what") or do))[:200],
                        "undo": undo, "why": why, "do": do, "instance": str(fx.get("instance") or "")})
        return out[:60]

    def config_backups(self):
        d = os.path.join(self.state_dir, "config-backups")
        try:
            return sorted((f for f in os.listdir(d) if f.startswith("instances-")), reverse=True)
        except OSError:
            return []

    def test_notify(self, index):
        """Notifications → Send test: one push to one target, now, whatever its min_level. -> message"""
        ts = (self.cfg.get("notify") or {}).get("targets") or []
        if not (isinstance(index, int) and 0 <= index < len(ts) and isinstance(ts[index], dict)):
            raise ValueError("no such notification target")
        t = ts[index]
        u = target_url(t)
        if not u:
            miss = [t.get(k) for k, _ in TARGET_VARS if t.get(k) and not target_secret(t.get(k))]
            raise ValueError(f"not ready yet: save {', '.join(miss) or t.get('url_env') or 'its URL'} under Keys, or "
                             "set it on the container" + (" (and check the chat id)" if not miss else ""))
        kind = str(t.get("type") or "ntfy").lower()
        try:
            r = notify_open(target_request(t, u, "Optimizearr test", "A test from Settings → Notifications.",
                                           "low", "test", (self.cfg.get("notify") or {}).get("base_url")))
            self.note_delivery(kind, "test", "low", delivery_result(r))
        except Exception as e:
            res = delivery_result(None, e)
            self.note_delivery(kind, "test", "low", res)
            # the words first (built from the status alone, never the URL), then the exact error, redacted
            words = delivery_words(res, kind)
            raise ValueError((f"The test didn't arrive. {words + ' ' if words else ''}"
                              f"The exact error: {arrtool.redact(e)}")[:400])
        return f"Test sent to the {NOTIFY_TYPE_WORDS.get(kind, kind)} target."

    def test_key(self, env, draft=None, manual=None):
        """arrtool test-key in a subprocess (saved keys load there): one read per service -> (ok, lines). draft: the
        wizard's typed addresses ({library: address}), tested there instead of the config's; manual: a library added
        by hand on the wizard's step 2 (arrtool's --draft-lib: in that run's config only)"""
        if env not in {s["env"] for s in arrtool.secret_slots(wizard_cfg(self.cfg, None, [manual] if manual else None))}:
            raise ValueError("that is not a key this config uses")
        if not self.key_test_lock.acquire(blocking=False):
            raise ValueError(KEY_TEST_BUSY)
        try:
            r = self.key_runner([sys.executable, ARRTOOL] + self.flags() + ["test-key", env] + draft_url_args(draft)
                                + draft_lib_args(manual))
        except subprocess.TimeoutExpired:
            return False, [KEY_TEST_TIMEOUT]
        finally:
            self.key_test_lock.release()
        lines = [SECRET_RX.sub("[redacted]", x.strip())[:KEY_TEST_LINE] for x in (r.stdout or "").splitlines()
                 if x.strip().startswith(("OK", "FAILED", "SAVED", "TEST KEY"))]
        if r.returncode not in (0, 1) and not lines:
            lines = [SECRET_RX.sub("[redacted]", x.strip())[:KEY_TEST_LINE]
                     for x in (r.stdout + (r.stderr or "")).splitlines() if "STOP:" in x][-1:] or \
                    [key_test_exit_words(r.returncode)]
        if not draft and not manual:
            self.note_key_test(env, r.returncode == 0, key_test_words(lines))
        return r.returncode == 0, lines

    def save_and_test_key(self, env, value):
        """Save and test (Settings → Keys, an Integrations card, the setup wizard's step 5 for an app already in the
        config): save_key, then one test. When the test fails and a key was in use before (saved for this address),
        that entry is put back under the same lock, so a mistyped key never replaces a working one (4.F1); with none
        in use before, the new key stays and its row says the test failed. A notification secret isn't tested here
        (Send test on Notifications sends one). -> (ok, lines, kept_old, tested). Never a value in a log or an
        answer"""
        slots = [s_ for s_ in arrtool.secret_slots(self.cfg or {}) if s_["env"] == env]
        notify = bool(slots) and all(s_["kind"] == "notify" for s_ in slots)
        if not notify and self.key_test_lock.locked():
            # another test is running (another row, the wizard, a second tab): refuse before saving, so an untested
            # key never replaces a working one
            raise ValueError(KEY_TEST_BUSY)
        with self.secrets_lock:
            store = self._store()
            had = env in (store.get("keys") or {})
            raw_prev = copy.deepcopy((store.get("keys") or {}).get(env))
            used = arrtool.saved_key_state(self.cfg or {}, store, env) == "saved"
        prev = raw_prev if used and isinstance(raw_prev, dict) and isinstance(raw_prev.get("value"), str) \
            and raw_prev["value"] else None
        self.save_key(env, value)
        if notify:
            return True, [], False, False
        prev_test = self.key_test_result(env)
        try:
            ok, lines = self.test_key(env)
        except Exception:
            # the test didn't run (a test started meanwhile, the runner failed): the store goes back to what it held
            # before this save, so the answer's "nothing was saved" is true
            self._undo_key_save(env, (value or "").strip(), had, raw_prev)
            raise
        kept_old = False
        if not ok and prev is not None:
            new = (value or "").strip()
            with self.secrets_lock:
                d = self._store()
                keys = d.setdefault("keys", {})
                cur = keys.get(env)
                # only the entry this save wrote: a save that came in meanwhile is left as it is
                if isinstance(cur, dict) and cur.get("value") == new:
                    keys[env] = prev
                    self._save_store(d)
                    kept_old = True
            if kept_old:
                # the row goes on saying what the old key's own last test said, not the new key's failure
                self.put_key_test(env, prev_test)
                self.log("service").write(f"{self.clock():%m-%d %H:%M} {env}: the new key failed its test, so the "
                                          "one saved before was put back\n")
        return ok, lines, kept_old, True

    def _undo_key_save(self, env, new, had, raw_prev):
        """put the store's entry for env back as it was before a save whose test never ran: only while it still
        holds the entry that save wrote (a save that came in meanwhile is left as it is). Never a value in a log"""
        with self.secrets_lock:
            d = self._store()
            keys = d.setdefault("keys", {})
            cur = keys.get(env)
            if not (isinstance(cur, dict) and cur.get("value") == new):
                return False
            if had:
                keys[env] = raw_prev
            else:
                keys.pop(env, None)
            self._save_store(d)
        self.log("service").write(f"{self.clock():%m-%d %H:%M} {env}: its test couldn't run, so the save was undone\n")
        return True

    def put_key_test(self, env, rec):
        """state/key-tests.json: put one variable's last test back as it was (rec None: none)"""
        p = os.path.join(self.state_dir, KEY_TESTS)
        with self.lock:
            try:
                with open(p, encoding="utf-8") as fh:
                    d = json.load(fh)
            except (OSError, ValueError):
                d = {}
            d = d if isinstance(d, dict) else {}
            if isinstance(rec, dict):
                d[str(env)] = rec
            else:
                d.pop(str(env), None)
            try:
                arrtool.write_json_atomic(p, d)
            except OSError:
                pass

    def key_uses(self, env):
        """what reads the key in env (Remove…'s confirm, 4.F32): job names and pages, in words. Names only"""
        out = []
        for s_ in arrtool.secret_slots(self.cfg or {}):
            if s_["env"] != env:
                continue
            k = s_["kind"]
            if k == "arr":
                lib = arrtool.slot_library(s_["label"]) or "this library"
                out.append(f"every job that reads the library {lib}: the audit, the Apps check, the upgrade search, "
                           "queue checks and the rest")
            elif k == "prowlarr":
                out.append("the Apps check's Prowlarr rows and the Indexers page")
            elif k == "notify":
                out.append("this notification target: alerts and reports sent to it")
            else:
                jobs = [job_label(j)[0] for j, apps in JOB_NEEDS.items() if k in apps]
                out += [f"the {j} job" for j in jobs]
                out += [x for x in KEY_USED_BY.get(k, ())]
                if k in arrtool.CONN_LOGIN_KINDS or k == "sab":
                    out.append("the Apps check's download client rows")
        seen = []
        for x in out:
            if x not in seen:
                seen.append(x)
        return seen

    def note_key_test(self, env, ok, words):
        """keep a key's last test (state/key-tests.json): its time, passed or not, and the test's words (no key)"""
        p = os.path.join(self.state_dir, KEY_TESTS)
        with self.lock:
            try:
                with open(p, encoding="utf-8") as fh:
                    d = json.load(fh)
            except (OSError, ValueError):
                d = {}
            d = d if isinstance(d, dict) else {}
            d[str(env)] = {"at": iso(self.clock()), "ok": bool(ok),
                           "words": arrtool.redact(str(words or ""))[:KEY_TEST_LINE]}
            try:
                arrtool.write_json_atomic(p, d)
            except OSError:
                pass

    def key_test_result(self, env):
        try:
            with open(os.path.join(self.state_dir, KEY_TESTS), encoding="utf-8") as fh:
                d = json.load(fh)
        except (OSError, ValueError):
            return None
        t = d.get(str(env)) if isinstance(d, dict) else None
        return t if isinstance(t, dict) else None

    def check_client_kind(self, kind, server=None):
        """a card's Test: kind from the fixed list; server (NZBGet only) one of its servers' names in the config,
        needed when there are several"""
        if kind not in CLIENT_ROW_TEST_KINDS:
            raise ValueError("no such download client card")
        if kind in arrtool.LIST_OK_SECTIONS:
            confs = arrtool.block_confs(self.cfg or {}, kind)
            if server not in (None, "") and not (isinstance(server, str) and arrtool.CLIENT_ARG_RX.match(server)):
                raise ValueError("no such server")
            b = arrtool.block_conf(self.cfg or {}, kind, server or None)
            if b is None and len(confs) > 1:
                raise ValueError(f"which {INTEGRATION_EDITORS[kind][0]}: test it from its own row")
        else:
            if server not in (None, ""):
                raise ValueError("no such server")
            b = (self.cfg or {}).get(kind)
        if not isinstance(b, dict) or not b.get("url"):
            raise ValueError(f"{INTEGRATION_EDITORS[kind][0]} isn't set up: save its address first")
        return kind

    def test_client(self, kind, server=None):
        """arrtool test-client in a subprocess (saved keys load there): one read-only call to a Transmission, Deluge,
        rTorrent or NZBGet block -> (ok, lines). kind is one of CLIENT_TEST_KINDS, server a name check_client_kind
        found in the config (a fixed argument list)"""
        kind = self.check_client_kind(kind, server)
        if not self.key_test_lock.acquire(blocking=False):
            raise ValueError("a test is running; try again in a moment")
        try:
            r = self.key_runner([sys.executable, ARRTOOL] + self.flags() + ["test-client", kind]
                                + ([f"--client={server}"] if server else []))
        except subprocess.TimeoutExpired:
            return False, [KEY_TEST_TIMEOUT]
        finally:
            self.key_test_lock.release()
        lines = [SECRET_RX.sub("[redacted]", x.strip())[:KEY_TEST_LINE] for x in (r.stdout or "").splitlines()
                 if x.strip().startswith(("OK", "FAILED", "TEST KEY"))]
        if r.returncode not in (0, 1) and not lines:
            lines = [SECRET_RX.sub("[redacted]", x.strip())[:KEY_TEST_LINE]
                     for x in (r.stdout + (r.stderr or "")).splitlines() if "STOP:" in x][-1:] or \
                    [key_test_exit_words(r.returncode)]
        return r.returncode == 0, lines

    @staticmethod
    def _run_key_test(args):
        return subprocess.run(launch_argv(args), capture_output=True, text=True, timeout=60, cwd=HERE,
                              env=dict(os.environ, ARRTOOL_NO_NOTIFY="1"))

    # ------------------------------------------------------------ event webhooks (see WEBHOOK_JOBS)
    def _webhook_init(self, st):
        self.webhook_due = {}            # job -> when a webhook's run of it goes into the queue (debounce)
        self.webhook_ran = {}            # job -> when a webhook last queued it
        self.webhook_calls = {}          # source -> deque of call times (rate limit)
        stats = st.get("webhook_stats") if isinstance(st.get("webhook_stats"), dict) else {}
        self.webhook_stats = {s: dict(stats[s]) for s in WEBHOOK_SOURCES if isinstance(stats.get(s), dict)}
        ev = st.get("webhook_events") if isinstance(st.get("webhook_events"), list) else []
        self.webhook_events = collections.deque([e for e in ev if isinstance(e, dict)], maxlen=WEBHOOK_EVENTS_KEEP)

    def _webhook_state(self):
        if not hasattr(self, "webhook_events"):
            return {}
        return {"webhook_stats": self.webhook_stats, "webhook_events": list(self.webhook_events)}

    @staticmethod
    def _hook_hash(secret):
        # fixed hash input: changing it would invalidate saved webhook URLs
        return hashlib.sha256(("optimize-arr webhook:" + secret).encode()).hexdigest()

    def _hooks(self, d):
        h = d.get("webhooks")
        return h if isinstance(h, dict) else {}

    def webhook_rows(self):
        """Settings: one row per source; whether it has a URL, when it was made, last call and count. Never the URL:
        only its hash is saved."""
        try:
            hooks = self._hooks(self._store())
        except ValueError:
            hooks = {}
        rows = []
        for s in WEBHOOK_SOURCES:
            h = hooks.get(s) if isinstance(hooks.get(s), dict) else {}
            st = self.webhook_stats.get(s) or {}
            cfg = self.cfg or {}
            if s in ("radarr", "sonarr"):
                ready = any(isinstance(i, dict) and i.get("app") == s
                            for n, i in (cfg.get("instances") or {}).items())
            else:
                ready = bool(cfg.get(s))
            rows.append({"source": s, "label": WEBHOOK_LABELS[s], "set": bool(h.get("sha256")), "ready": ready,
                         "created": h.get("created"), "last": st.get("last"), "count": int(st.get("count") or 0),
                         "event": st.get("event")})
        return rows

    def create_webhook(self, source):
        """a new secret for one source (create or rotate: the old URL stops working at once). -> the secret, which
        the caller shows once. Only its hash is saved, in secrets.json."""
        if source not in WEBHOOK_SOURCES:
            raise ValueError("unknown webhook source")
        if not self.auth_on():
            raise ValueError("set a password first: webhooks are made only on a page that has a login")
        secret = secrets.token_urlsafe(32)
        arrtool.add_secret(secret)               # in case it ever reaches a log or a page: [redacted]
        with self.secrets_lock:
            d = self._store()
            hooks = self._hooks(d)
            rotated = source in hooks
            hooks[source] = {"sha256": self._hook_hash(secret), "created": iso(self.clock())}
            d["schema"], d["webhooks"] = 1, hooks
            self._save_store(d)
        with self.lock:
            self.webhook_stats[source] = {"count": 0}
            self.webhook_calls.pop(source, None)
        self.log("service").write(f"{self.clock():%m-%d %H:%M} the {source} webhook was "
                                  f"{'rotated' if rotated else 'created'} on Settings\n")
        self.save()
        return secret

    def remove_webhook(self, source):
        if source not in WEBHOOK_SOURCES:
            raise ValueError("unknown webhook source")
        with self.secrets_lock:
            d = self._store()
            hooks = self._hooks(d)
            if source in hooks:
                del hooks[source]
                d["webhooks"] = hooks
                self._save_store(d)
                self.log("service").write(f"{self.clock():%m-%d %H:%M} the {source} webhook was removed on "
                                          "Settings\n")

    def webhook_match(self, source, given):
        """True when given is the saved secret for source. An unreadable secrets.json matches nothing."""
        got = self._hook_hash(given or "")
        try:
            h = self._hooks(self._store()).get(source) if source in WEBHOOK_SOURCES else None
        except ValueError:
            h = None
        want = str(h.get("sha256") or "") if isinstance(h, dict) else ""
        return hmac.compare_digest(got, want) if want else False

    # ------------------------------------------------------------ the read-only viewer
    @staticmethod
    def _viewer_hash(secret):
        # fixed hash input: changing it would invalidate saved viewer tokens
        return hashlib.sha256(("optimize-arr viewer:" + secret).encode()).hexdigest()

    def viewer_state(self):
        """Settings: whether a viewer token and a viewer password are set, and when. Never a value or a hash."""
        try:
            d = self._store()
        except ValueError:
            return {"token": False, "password": False, "unreadable": True}
        vt, vp = d.get("viewer"), d.get("viewer_password")
        return {"token": isinstance(vt, dict) and bool(vt.get("sha256")),
                "token_created": vt.get("created") if isinstance(vt, dict) else None,
                "password": isinstance(vp, dict) and bool(vp.get("hash")),
                "password_created": vp.get("created") if isinstance(vp, dict) else None}

    def create_viewer_token(self):
        """a new viewer token (create or rotate: the old one stops working at once) -> the token, which the caller
        shows once. Only its hash is saved, in secrets.json; it is registered as a secret so no log or page shows it."""
        if not self.auth_on():
            raise ValueError("set a password first: a viewer token is made only on a page that has a login")
        tok = secrets.token_urlsafe(32)
        arrtool.add_secret(tok)
        with self.secrets_lock:
            d = self._store()
            rotated = isinstance(d.get("viewer"), dict) and bool(d["viewer"].get("sha256"))
            d["schema"], d["viewer"] = 1, {"sha256": self._viewer_hash(tok), "created": iso(self.clock())}
            self._save_store(d)
        self.log("service").write(f"{self.clock():%m-%d %H:%M} the viewer token was "
                                  f"{'rotated' if rotated else 'created'} on Settings\n")
        return tok

    def remove_viewer_token(self):
        with self.secrets_lock:
            d = self._store()
            if "viewer" in d:
                del d["viewer"]
                self._save_store(d)
                self.log("service").write(f"{self.clock():%m-%d %H:%M} the viewer token was removed on Settings\n")

    def viewer_token_match(self, given):
        """True when given is the saved viewer token. An unreadable secrets.json matches nothing."""
        if not given:
            return False
        try:
            v = self._store().get("viewer")
        except ValueError:
            v = None
        want = str(v.get("sha256") or "") if isinstance(v, dict) else ""
        return hmac.compare_digest(self._viewer_hash(given), want) if want else False

    def set_viewer_password(self, new, again):
        """a password for people who may look but not change anything. Hashed like the page password; a new one ends
        every viewer session (the session tag is its salt)."""
        if not self.auth_on():
            raise ValueError("set a password first: a viewer password is made only on a page that has a login")
        if new != again:
            raise ValueError("the two passwords differ")
        if not PASSWORD_MIN <= len(new) <= 200:
            raise ValueError(f"use at least {PASSWORD_MIN} characters")
        if (self.token and hmac.compare_digest(new.encode(), self.token.encode())) or self.check_password(new):
            raise ValueError("use a different password from the owner's login")
        salt = secrets.token_bytes(16)
        h = hashlib.pbkdf2_hmac("sha256", new.encode(), salt, PASSWORD_ROUNDS)
        with self.secrets_lock:
            d = self._store()
            d["schema"] = 1
            d["viewer_password"] = {"salt": salt.hex(), "hash": h.hex(), "rounds": PASSWORD_ROUNDS,
                                    "created": iso(self.clock())}
            self._save_store(d)
        self.log("service").write(f"{self.clock():%m-%d %H:%M} the viewer password was set on Settings\n")

    def remove_viewer_password(self):
        with self.secrets_lock:
            d = self._store()
            if "viewer_password" in d:
                del d["viewer_password"]
                self._save_store(d)
                self.log("service").write(f"{self.clock():%m-%d %H:%M} the viewer password was removed on "
                                          "Settings\n")

    def check_viewer_password(self, given):
        try:
            pw = self._store().get("viewer_password")
        except ValueError:
            return False
        if not isinstance(pw, dict) or not pw.get("hash"):
            return False
        try:
            h = hashlib.pbkdf2_hmac("sha256", given.encode(), bytes.fromhex(pw["salt"]), int(pw.get("rounds") or 0))
        except (ValueError, TypeError, KeyError):
            return False
        ok = hmac.compare_digest(h.hex(), str(pw["hash"]))
        if ok:
            self._rehash("viewer_password", given, pw)
        return ok

    def viewer_session_tag(self):
        """the viewer password's salt: part of a viewer's session cookie, so a new or removed viewer password ends
        every viewer session. "" when there is no viewer password (no viewer cookie is then valid)."""
        try:
            pw = self._store().get("viewer_password")
        except ValueError:
            return ""
        s = pw.get("salt") if isinstance(pw, dict) and pw.get("hash") else ""
        return s if isinstance(s, str) and re.fullmatch(r"[0-9a-f]{32}", s) else ""

    # ------------------------------------------------------------ notification delivery log and mutes
    @property
    def notify_log_path(self):
        return os.path.join(self.state_dir, "notify-log.jsonl")

    @property
    def mutes_path(self):
        return os.path.join(self.state_dir, "notify-mutes.json")

    def note_delivery(self, target, key, level, result):
        """one row in the bounded delivery log: when, the target's kind (never its URL or topic), the alert key, the
        level and the HTTP status, error kind or "muted". Kept to NOTIFY_LOG_KEEP rows."""
        rec = {"at": iso(self.clock()), "target": target if target in NOTIFY_LOG_TARGETS else "other",
               "key": arrtool.redact(str(key or ""))[:NOTIFY_KEY_MAX], "level": str(level or "")[:12],
               "result": arrtool.redact(str(result or ""))[:120]}
        lock = self.__dict__.setdefault("_notify_log_lock", threading.Lock())
        with lock:
            try:
                with open(self.notify_log_path, "a", encoding="utf-8") as fh:
                    fh.write(json.dumps(rec) + "\n")
                if os.path.getsize(self.notify_log_path) > NOTIFY_LOG_KEEP * 80:
                    with open(self.notify_log_path, encoding="utf-8", errors="replace") as fh:
                        lines = fh.readlines()
                    if len(lines) > NOTIFY_LOG_KEEP * 3 // 2:          # at most 1.5 x KEEP rows on disk
                        tmp = self.notify_log_path + ".tmp"
                        with open(tmp, "w", encoding="utf-8") as fh:
                            fh.writelines(lines[-NOTIFY_LOG_KEEP:])
                        os.replace(tmp, self.notify_log_path)
            except OSError:
                pass                        # a full disk never stops a push

    def notify_log(self, n=NOTIFY_LOG_KEEP):
        """the delivery log, newest first"""
        try:
            with open(self.notify_log_path, encoding="utf-8", errors="replace") as fh:
                lines = fh.readlines()[-n:]
        except OSError:
            return []
        out = []
        for line in reversed(lines):
            try:
                r = json.loads(line)
            except ValueError:
                continue
            if isinstance(r, dict):
                out.append({k: str(r.get(k) or "") for k in ("at", "target", "key", "level", "result")})
        return out

    def _read_mutes(self):
        try:
            with open(self.mutes_path, encoding="utf-8") as fh:
                d = json.load(fh)
        except (OSError, ValueError):
            return {}
        m = d.get("mutes") if isinstance(d, dict) else None
        return {k: v for k, v in m.items() if isinstance(k, str) and isinstance(v, dict)} if isinstance(m, dict) else {}

    def mutes(self):
        """{key: {"until": iso or None (until unmuted), "at": iso}} for the mutes still in force"""
        now = self.clock()
        out = {}
        for k, v in self._read_mutes().items():
            until = v.get("until")
            if until is None or (parse_iso(until) is not None and parse_iso(until) > now):
                out[k] = {"until": until, "at": v.get("at")}
        return out

    def muted(self, key):
        """a push for key is held back: the owner muted exactly that key (its reminders and its "resolved" push go
        with it). The alerts notify.levels can't lower are never muted."""
        key = str(key or "")
        if not key or key in ALWAYS_PUSH:
            return False
        return key in self.mutes()

    def mute_check(self, key, days=None):
        """the key and duration a Mute… form may save: a key the delivery log lists (or one muted now), never an
        alert that always pushes. -> (key, days) or ValueError"""
        key = str(key or "")
        if not key or len(key) > NOTIFY_KEY_MAX or any(ord(c) < 32 for c in key):
            raise ValueError("no such alert key")
        if key in ALWAYS_PUSH:
            raise ValueError(f"\"{key}\" is always sent: it can't be muted")
        if key not in {r["key"] for r in self.notify_log()} | set(self._read_mutes()):
            raise ValueError("mute only an alert key the delivery log lists")
        if days is not None and days not in MUTE_DAYS:
            raise ValueError("mute for 1, 7 or 30 days, or until unmuted")
        return key, days

    def _save_mutes(self, m):
        tmp = self.mutes_path + ".tmp"
        with open(tmp, "w", encoding="utf-8") as fh:
            json.dump({"schema": 1, "mutes": m}, fh, indent=1)
            fh.flush()
            os.fsync(fh.fileno())
        os.replace(tmp, self.mutes_path)

    def set_mute(self, key, days):
        key, days = self.mute_check(key, days)
        if days not in MUTE_DAYS:             # the confirm page always sends one; a bare POST is refused, not a 500
            raise ValueError("mute for 1, 7 or 30 days, or until unmuted")
        now = self.clock()
        n = MUTE_DAYS[days]
        lock = self.__dict__.setdefault("_mutes_lock", threading.Lock())
        with lock:
            m = self.mutes()
            m[key] = {"until": iso(now + datetime.timedelta(days=n)) if n else None, "at": iso(now)}
            self._save_mutes(m)
        self.log("service").write(f"{now:%m-%d %H:%M} notifications for {arrtool.redact(key)} muted "
                                  f"{'for ' + plural(n, 'day') if n else 'until unmuted'} on Settings\n")
        return (f"Muted \"{key}\" " + (f"for {plural(n, 'day')}." if n else "until you unmute it.") +
                " Its alerts are still logged, as muted.")

    def unmute(self, key):
        key, _ = self.mute_check(key)
        lock = self.__dict__.setdefault("_mutes_lock", threading.Lock())
        with lock:
            m = self.mutes()
            if key not in m:
                raise ValueError(f"\"{key}\" is not muted")
            del m[key]
            self._save_mutes(m)
        self.log("service").write(f"{self.clock():%m-%d %H:%M} notifications for {arrtool.redact(key)} unmuted on "
                                  "Settings\n")
        return f"\"{key}\" is no longer muted."

    # ------------------------------------------------------------ config backups: list, diff, roll back
    def config_backup_rows(self):
        """Settings → General → Config backups: each backup's name, time and size, newest first"""
        d = os.path.join(self.state_dir, "config-backups")
        out = []
        for name in self.config_backups():
            if not CONFIG_BACKUP_RX.match(name):
                continue
            p = os.path.join(d, name)
            try:
                st = os.lstat(p)
            except OSError:
                continue
            if not stat.S_ISREG(st.st_mode):
                continue
            out.append({"name": name, "at": _stamp_iso(name), "size": st.st_size})
        notes = self.config_backup_notes() if out else {}
        for r in out:
            r["summary"] = notes.get(r["name"])
        return out

    def _config_backup(self, name):
        """a backup's config, by a name the list gives (never a path from the request): a regular file in
        state/config-backups, a JSON object. -> dict or ValueError"""
        if not isinstance(name, str) or not CONFIG_BACKUP_RX.match(name) or \
                name not in {r["name"] for r in self.config_backup_rows()}:
            raise ValueError("no such config backup")
        try:
            with open(os.path.join(self.state_dir, "config-backups", name), encoding="utf-8") as fh:
                d = json.load(fh)
        except (OSError, ValueError) as e:
            raise ValueError(f"{name} can't be read ({type(e).__name__})")
        if not isinstance(d, dict):
            raise ValueError(f"{name} is not a config")
        return d

    def config_model_check(self, new):
        """the checks a Settings save runs: the service block, then the arrtool model on a temporary copy"""
        try:
            service_config(new)
        except ValueError as e:
            raise ValueError(config_refusal_words(str(e))) from None
        # a file of its own per call: a rollback preview and a Settings save can check at the same time
        fd, chk = tempfile.mkstemp(prefix=".config-check-", suffix=".json", dir=self.state_dir)
        with os.fdopen(fd, "w", encoding="utf-8") as fh:
            fh.write(json.dumps(new, indent=2, ensure_ascii=False) + "\n")
        try:
            arrtool.Model(data_path=self.data_path, config_path=chk, overlay_path=self.overlay_path,
                          need_overlay=False, moves_path=self.moves_path)
        except arrtool.Abort as e:
            raise ValueError(config_refusal_words(str(e)))
        finally:
            try:
                os.remove(chk)
            except FileNotFoundError:
                pass

    def config_backup_diff(self, name):
        """what rolling back to name would change: one row per setting (dotted path) with the live value and the
        backup's, redacted the support bundle's way (keys, passwords, tokens, URL paths and host names hidden)"""
        old = self._config_backup(name)
        try:
            with open(self.config_path, encoding="utf-8") as fh:
                cur = json.load(fh)
        except (OSError, ValueError):
            cur = None
        rows = []
        if not isinstance(cur, dict):
            # a live file that can't be read: every setting comes from the backup, which is what rollback is for
            rows.append({"key": "(the live config file)", "live": "not a valid JSON object",
                         "backup": "a config that loads"})
            cur = {}
        fo, fc = _flat_config(old), _flat_config(cur)
        sc = Scrubber()
        for r in _dict_diff(fc, fo, skip=()):
            leaf = r["key"].rsplit(".", 1)[-1]
            hide = lambda v: None if v is None else sc.config({leaf: v})[leaf]  # noqa: E731
            rows.append({"key": arrtool.redact(r["key"]), "live": hide(r["old"]), "backup": hide(r["new"])})
        return rows[:CONFIG_DIFF_CAP]

    def config_rollback(self, name):
        """put a backup back as the config: it must load (save_config's checks), the current file is backed up
        first, the write is atomic, and History journals it. secrets.json and config/pending are never touched.
        -> message"""
        old = self._config_backup(name)
        what = f"Roll the config back to {name}"
        fix = {"do": "config-rollback", "backup": name}
        self._fix_journal(what, fix, "attempt")

        def mutate(c):
            c.clear()
            c.update(copy.deepcopy(old))
        try:
            changed = self.save_config(mutate, f"rolled back to {name}", allow_corrupt_cur=True)
        except (ValueError, OSError) as e:
            self._fix_journal(what, fix, "error", str(e))
            raise
        if not changed:
            self._fix_journal(what, fix, "error", "nothing changed")
            return f"Nothing changed: the config already matches {name}."
        saved = changed if isinstance(changed, str) else self.last_config_backup
        self._fix_journal(what, dict(fix, saved_as=saved), "ok")
        if isinstance(self.apply_result, dict) and self.apply_result.get("at"):
            self.apply_result = dict(self.apply_result, rolled_back={"name": name, "at": iso(self.clock())})
            self.save()
        # one fact a line (1.0.9 item 17): flash_html shows each on its own line
        return (f"Rolled back to {name}.\nThe config it replaced is state/config-backups/{saved}; "
                "roll back to that one to undo." +
                ("\nThe config loads, so the service restarts on it within a few seconds and leaves safe mode."
                 if getattr(self, "safe_mode", None) and getattr(self, "restart_wanted", None) else ""))

    # -- the rank-moves.json copies Apply keeps (_keep_config_copy), listed and rolled back like instances-*
    def moves_backup_rows(self):
        """Settings → General → Config backups: each rank-moves copy's name, time and size, newest first"""
        d = os.path.join(self.state_dir, "config-backups")
        try:
            names = sorted((f for f in os.listdir(d) if MOVES_BACKUP_RX.match(f)), reverse=True)
        except OSError:
            return []
        out = []
        for name in names:
            try:
                st = os.lstat(os.path.join(d, name))
            except OSError:
                continue
            if stat.S_ISREG(st.st_mode):
                out.append({"name": name, "at": _stamp_iso(name), "size": st.st_size})
        return out

    def _moves_backup(self, name):
        """a rank-moves copy, by a name the list gives (never a path from the request), checked as a rank-moves
        file. -> (its text, the checked document), or ValueError"""
        if not isinstance(name, str) or not MOVES_BACKUP_RX.match(name) or \
                name not in {r["name"] for r in self.moves_backup_rows()}:
            raise ValueError("no such rank-moves copy")
        try:
            with open(os.path.join(self.state_dir, "config-backups", name), encoding="utf-8") as fh:
                text = fh.read()
            return text, arrtool.check_rank_moves(json.loads(text), name)
        except (OSError, ValueError) as e:
            raise ValueError(f"{name} can't be read ({type(e).__name__})")
        except arrtool.Abort as e:
            raise ValueError(str(e).replace("STOP: ", ""))

    def _live_moves(self):
        """rank-moves.json as it is now: (its text or None when there is none, its moves {group: rank})"""
        try:
            with open(self.moves_path, encoding="utf-8", errors="replace") as fh:
                raw = fh.read()
        except FileNotFoundError:
            return None, {}
        try:
            doc = json.loads(raw)
        except ValueError:
            return raw, {}
        return raw, moves_by_label(doc if isinstance(doc, dict) else {})

    def moves_model_check(self, doc):
        """the checks a rank-moves roll back runs before anything is written: the live config loads in the arrtool
        model with these moves laid on the shipped tier data"""
        fd, chk = tempfile.mkstemp(prefix=".moves-check-", suffix=".json", dir=self.state_dir)
        with os.fdopen(fd, "w", encoding="utf-8") as fh:
            fh.write(json.dumps(arrtool.rank_moves_to_save(doc), indent=2, ensure_ascii=False) + "\n")
        try:
            arrtool.Model(data_path=IMAGE_TIERS, config_path=self.config_path, overlay_path=self.overlay_path,
                          need_overlay=False, moves_path=chk)
        except arrtool.Abort as e:
            raise ValueError(config_refusal_words(str(e)))
        finally:
            try:
                os.remove(chk)
            except FileNotFoundError:
                pass

    def moves_rollback_words(self, name):
        """what rolling rank-moves.json back to name changes, one line a group, in the page's words"""
        _text, doc = self._moves_backup(name)
        _raw, cur = self._live_moves()
        old = moves_by_label(doc)
        out = []
        for g in sorted(set(cur) | set(old), key=str.lower):
            a, b = cur.get(g), old.get(g)
            if a != b:
                out.append(f"{g}: " + (f"moved to {a}" if a else "its shipped rank") + " → "
                           + (f"moved to {b}" if b else "its shipped rank"))
        return out

    def moves_rollback(self, name):
        """put a rank-moves copy back as rank-moves.json: refused while a change is staged, the copy must check and
        the live config must load with it (moves_model_check), the current file is kept in state/config-backups
        first, the write is atomic, and the actions journal records it (attempt -> ok / error). Never touches an
        arr, instances.json, overlay.json or secrets.json. -> message"""
        text, doc = self._moves_backup(name)
        what = f"Roll the rank moves back to {name}"
        fix = {"do": "moves-rollback", "backup": name}
        self._fix_journal(what, fix, "attempt", file=arrtool.RANK_MOVES_FILE)
        saved = None
        try:
            with self.pending_lock:
                if self.pending_edits():
                    raise ValueError("a change is staged on Changes: apply or discard it first (a roll back leaves "
                                     "config/pending alone, so the two would overwrite each other)")
                with self.config_write_lock:
                    raw, _cur = self._live_moves()
                    try:
                        same = raw is not None and json.loads(raw) == json.loads(text)
                    except ValueError:
                        same = False
                    if same:
                        self._fix_journal(what, fix, "error", "nothing changed", file=arrtool.RANK_MOVES_FILE)
                        return f"Nothing changed: the rank moves already match {name}."
                    self.moves_model_check(doc)
                    if raw is not None:
                        saved = self._keep_config_copy(raw, "rank-moves", self.clock())
                    tmp = self.moves_path + ".page-tmp"
                    try:
                        with open(tmp, "w", encoding="utf-8") as fh:
                            fh.write(text)              # the copy as Apply kept it, byte for byte
                            fh.flush()
                            os.fsync(fh.fileno())
                        if raw is not None:
                            try:
                                os.chmod(tmp, stat.S_IMODE(os.stat(self.moves_path).st_mode))
                            except OSError:
                                pass
                        os.replace(tmp, self.moves_path)
                    except BaseException:
                        try:
                            os.remove(tmp)
                        except OSError:
                            pass
                        raise
        except (ValueError, OSError) as e:
            self._fix_journal(what, fix, "error", str(e), file=arrtool.RANK_MOVES_FILE)
            raise
        self._fix_journal(what, dict(fix, saved_as=saved), "ok", file=arrtool.RANK_MOVES_FILE)
        self.log("service").write(f"{self.clock():%m-%d %H:%M} rank moves rolled back to {name} from Settings (old "
                                  "copy in state/config-backups)\n")
        if isinstance(self.apply_result, dict) and self.apply_result.get("at"):
            self.apply_result = dict(self.apply_result, rolled_back={"name": name, "at": iso(self.clock())})
            self.save()
        return (f"Rank moves rolled back to {name}." + (f"\nThe file it replaced is state/config-backups/{saved}; "
                                                       "roll back to that one to undo." if saved else ""))

    def webhook_rate_ok(self, source):
        """at most WEBHOOK_RATE[0] calls per source in WEBHOOK_RATE[1] seconds"""
        n, window = WEBHOOK_RATE
        now = self.clock()
        with self.lock:
            q = self.webhook_calls.setdefault(source, collections.deque())
            while q and (now - q[0]).total_seconds() >= window:
                q.popleft()
            if len(q) >= n:
                return False
            q.append(now)
            return True

    def webhook_refusal(self, name):
        """None when a webhook may queue this job now; else why not. Never more than the schedule could run."""
        if name not in WEBHOOK_JOBS or name not in JOB_ARGS:
            return "not a webhook job"
        spec = self.job_spec(name)
        if name in WEBHOOK_WRITERS and spec.get("enabled") is not True:
            return f"off: it writes, so it runs only once you turn it on (service.jobs.{name}.enabled)"
        if spec.get("enabled") is False:
            return f"off (service.jobs.{name}.enabled)"
        if name in CONFIG_HELD_WRITERS and getattr(self, "config_error", None):
            return "held: the config can't be read"
        return None

    def webhook_event(self, source, body):
        """one authenticated call: note it and debounce its jobs (the tick queues them when they are due). -> the
        event record (no body text, no secret)"""
        event, jobs, ids = webhook_classify(source, body)
        now = self.clock()
        queued, skipped = [], {}
        with self.lock:
            for j in jobs:
                # an arr's import or rename names the Jellyfin/Emby jobs too: nothing to do without either server
                why = ("not set up: no jellyfin or emby block in the config" if source in ("radarr", "sonarr")
                       and j.startswith("media-") and not any((self.cfg or {}).get(k) for k in arrtool.MS_KINDS)
                       else self.webhook_refusal(j))
                if why:
                    skipped[j] = why
                    continue
                queued.append(j)
                if j in self.webhook_due:
                    continue                     # already waiting: this event rides along
                at = now + datetime.timedelta(seconds=WEBHOOK_SETTLE_JOB.get(j, WEBHOOK_SETTLE))
                last = self.webhook_ran.get(j)
                if last is not None:
                    at = max(at, last + datetime.timedelta(seconds=WEBHOOK_JOB_EVERY_JOB.get(j, WEBHOOK_JOB_EVERY)))
                self.webhook_due[j] = at
            st = self.webhook_stats.setdefault(source, {})
            st.update(count=int(st.get("count") or 0) + 1, last=iso(now), event=event)
            rec = {"at": iso(now), "source": source, "event": event, "ids": ids, "queued": queued, "skipped": skipped}
            self.webhook_events.appendleft(rec)
        self.log("service").write(f"{now:%m-%d %H:%M} webhook from {source}: {event}; " +
                                  (f"queues {', '.join(queued)}" if queued else "nothing to run") + "\n")
        self.save()
        return rec

    def _webhook_tick(self, now):
        """(under self.lock, from tick) move due webhook jobs into the queue, once each, as Run now does"""
        for j, due in list(self.webhook_due.items()):
            if now < due or self.running == j:
                continue
            del self.webhook_due[j]
            if self.webhook_refusal(j) or j in self.queue:
                continue                         # turned off meanwhile, or already queued: coalesced
            self.queue.append(j)
            self.manual.add(j)                   # keeps the job's own schedule, like Run now
            self.queue_src[j] = "a webhook"
            self.webhook_ran[j] = now

    def keep_typed(self, block, f, vals=None):
        """a refused Integrations Save…: what was typed in the card (typed_card_values: never a key) kept here under
        an id, so the card comes back filled in rather than empty. vals: values already picked out (a refused
        Schedule save: schedule_typed_values)"""
        vals = typed_card_values(block, f) if vals is None else vals
        if not vals:
            return ""
        with self.lock:
            k = hashlib.sha256(f"typed{block}{time.time()}{os.getpid()}".encode()).hexdigest()[:12]
            self.typed[k] = (block, vals)
            while len(self.typed) > 20:
                self.typed.popitem(last=False)
        return k

    def typed_for(self, k):
        with self.lock:
            got = self.typed.get(str(k or ""))
        return {got[0]: got[1]} if got else {}

    def precheck_config(self, mutate):
        """the model check a save runs, before the confirm page: a form whose result wouldn't load is refused now,
        in its own card, not after the owner pressed Save on the confirm page. Writes nothing."""
        try:
            with open(self.config_path, encoding="utf-8") as fh:
                cur = json.load(fh)
        except (OSError, ValueError):
            return                       # save_config says what is wrong with the file itself
        if not isinstance(cur, dict):
            return
        new = copy.deepcopy(cur)
        try:
            mutate(new)
        except (KeyError, TypeError, AttributeError, IndexError):
            raise ValueError(STALE_SETTINGS) from None
        if new != cur:
            self.config_model_check(new)

    def flash_error(self, msg, fix="", undo=None):
        """keep the message here and hand out an id: a link can't put its own words in the error box. fix names a
        FLASH_FIXES key (the one link the box may carry; guessed from the words when not given), undo a Show again
        button (flash_text checks its shape); both chosen by this code, never by a request"""
        with self.lock:
            k = hashlib.sha256(f"{msg}{time.time()}{os.getpid()}".encode()).hexdigest()[:12]
            self.flash[k] = flash_text(arrtool.redact(msg)[:ERR_DETAIL_MAX + 600], fix, undo)
            while len(self.flash) > 20:
                self.flash.popitem(last=False)
        return k

    def pending_files(self):
        return {n: os.path.join(self.pending_dir, n) for n in PENDING_FILES
                if os.path.exists(os.path.join(self.pending_dir, n))}

    def pending_promoted(self):
        """after the generated command copied the pending files into place, the pending change is done"""
        with self.pending_lock:
            return self._pending_promoted()

    def _pending_promoted(self):
        files = self.pending_files()
        if not files:
            return False
        try:
            live = self.live_files()
            same = all(_same_json(self._read_json(p), self._read_json(live[n])) for n, p in files.items())
        except (OSError, ValueError):
            return False
        if same:
            self.discard()
            self.log("service").write(f"{self.clock():%m-%d %H:%M} staged change is now live; pending cleared\n")
        return same

    def run_now(self, name, every=RUN_NOW_EVERY):
        """the page's Run now: queue one read-only job (RUN_NOW only). -> what happened, for the page. every: the
        seconds between two starts from the page (a toolbar's Refresh passes TOOLBAR_REFRESH_EVERY)"""
        label = job_label(name)[0] if isinstance(name, str) else "That job"
        if name not in RUN_NOW or name not in JOB_ARGS:
            raise ValueError(said_with(f"{label} can't be started from the page with Run now: it changes things, so it "
                                       "runs only on its schedule or from its own button.", f"job id: {str(name)[:40]}")
                             if name in JOB_ARGS or name in PLAN_APPLY_WORDS else
                             said_with("That can't be started from the page: it isn't a job the page knows.",
                                       f"job id: {str(name)[:40]}"))
        if getattr(self, "safe_mode", None):
            raise ValueError(SAFE_MODE_REFUSAL)
        if self.job_spec(name).get("enabled") is False:
            raise ValueError(said_with(f"{label} is off. Turn it on under Settings → Schedule.",
                                       f"service.jobs.{name}.enabled"))
        now = self.clock()
        with self.lock:
            if name in self.queue or self.running == name:
                return f"{name} is already queued"
            last = self.run_now_at.get(name)
            if last is not None and (now - last).total_seconds() < every:
                nxt = last + datetime.timedelta(seconds=every)
                raise ValueError(f"{label} was already started from this page at {last:%H:%M}. It can be started once "
                                 f"every {plural(max(1, every // 60), 'minute')}: wait until {nxt:%H:%M}, or watch it "
                                 "on Tasks.")
            self.run_now_at[name] = now
            self.queue.append(name)
            self.manual.add(name)
            self.queue_src[name] = "Run now"
        self.log("service").write(f"{now:%m-%d %H:%M} {name} queued from the status page (Run now)\n")
        return f"{name} queued"

    def recheck_apps(self):
        """Status' Check again on an app that is down: Run now of the Apps check, and of the config check and Check
        for edits when they failed (an app that was down fails them too). -> what was queued, in words"""
        with self.lock:
            views = {n: self._job_view(n) for n in ("verify", "drift")}
        names = ["fleet"] + [n for n in ("verify", "drift") if job_pill(n, views[n])[0] == "failed" or
                              (n == "verify" and "verify failed" in self.problems_now())]
        done, errs = [], []
        for n in names:
            try:
                self.run_now(n)
                done.append(job_label(n)[0])
            except ValueError as e:
                errs.append(e)
        if not done:
            raise errs[0]
        return ", ".join(done)

    def after_key_ok(self):
        """a key that tested OK. Every read-only job (RUN_NOW) whose last run stopped on a missing key runs
        again now, without waiting for Run now's limit, and the plan too when it stopped the same way. A writer is
        never queued: its old failure shows as "key saved since" until its next run (key_ok_at). -> names queued"""
        now = self.clock()
        queued = []
        with self.lock:
            self.key_ok_at = now
            for n in RUN_NOW:
                j = self.jobs.get(n) or {}
                if n not in JOB_ARGS or self.job_spec(n).get("enabled") is False or j.get("rc") in (None, 0) or \
                        not _ERR_UNSET_RX.search(str(j.get("summary") or "")) or n in self.queue or self.running == n:
                    continue
                self.run_now_at.pop(n, None)
                self.queue.append(n)
                self.manual.add(n)
                self.queue_src[n] = "a saved key tested OK"
                queued.append(n)
            pr = self.plan_result or {}
        if pr.get("rc") not in (None, 0) and _ERR_UNSET_RX.search(str(pr.get("summary") or "")):
            self.queue_plan()
            queued.append("plan")
        if queued:
            self.log("service").write(f"{now:%m-%d %H:%M} a key tested OK: {', '.join(queued)} queued again\n")
        self.save()
        return queued

    def queue_plan(self):
        with self.lock:
            if "plan" not in self.queue and self.running != "plan":
                self.queue.append("plan")

    # -- re-check by itself after a fix or a save (RECHECK_*): the read-only check behind a change, queued as Run now
    # would queue it, a minute later; the recent fixes are kept in state/recent-fixes.json for the rows' lines
    def _recheck_init(self):
        self.recheck_path = os.path.join(self.state_dir, RECHECK_FILE)
        self.recheck_due = {}          # job -> when the service queues it (a fix, a save, an Apply or an update)
        self.recent_fixes = []         # [{"job", "scope", "do", "item", "at"}], oldest first
        self.verify_wanted = None      # a save's time: the config check runs once nothing is staged
        try:
            with open(self.recheck_path, encoding="utf-8") as fh:
                d = json.load(fh)
        except (OSError, ValueError):
            d = {}
        d = d if isinstance(d, dict) else {}
        for n, at in (d.get("due") or {}).items() if isinstance(d.get("due"), dict) else ():
            t = parse_iso(at) if isinstance(at, str) else None
            if t is not None and recheck_ok_job(n):
                self.recheck_due[n] = t
        self.recent_fixes = [e for e in d.get("fixes") or [] if isinstance(e, dict) and isinstance(e.get("job"), str)
                             and isinstance(e.get("at"), str)][-RECHECK_FIXES_MAX:]
        vw = d.get("verify_wanted")
        self.verify_wanted = parse_iso(vw) if isinstance(vw, str) else None
        global RECHECK_STATE_FN
        RECHECK_STATE_FN = self.fix_state

    def _recheck_save(self):
        with self.lock:
            data = {"due": {n: iso(t) for n, t in self.recheck_due.items()}, "fixes": list(self.recent_fixes),
                    "verify_wanted": iso(self.verify_wanted)}
        try:
            self._write_json(self.recheck_path, data)
        except OSError as e:
            note_write(self.recheck_path, e)

    def _recheck_on(self, n):
        """a read-only check that is on, whose app is set up (one that needs an app first would only say so)"""
        cfg = self.cfg or {}
        return recheck_ok_job(n) and self.job_spec(n).get("enabled") is not False and \
            job_missing_app(n, {k for k in JOB_NEEDS_APPS if cfg.get(k)}) is None

    def recheck_after(self, kind, key, scope=None, item=None, block=None, back=None, delay=None, refs=None):
        """a page write or a save worked: queue the checks it names (recheck_jobs) in `delay` seconds; a check already
        due keeps its earlier time, so several presses in a row run it once. scope (a library or app) and item (an
        arr id) are kept for the row's "Fixed just now" line. refs: a slow or bulk button's confirmed rows instead,
        [{"scope", "item", "do", "row"}] (row: a To fix row's id; do: the row's own button). -> the jobs"""
        if getattr(self, "safe_mode", None) or not hasattr(self, "recheck_due"):
            return ()
        jobs = tuple(n for n in recheck_jobs(kind, key, block=block, back=back) if self._recheck_on(n))
        if not jobs:
            return ()
        now = self.clock()
        at = now + datetime.timedelta(seconds=RECHECK_DEBOUNCE if delay is None else delay)
        with self.lock:
            do_ = f"{kind}:{key}" if kind != "act" else str(key)
            rows = [r for r in refs if isinstance(r, dict)][:RECHECK_REFS_MAX] if refs is not None else \
                [{"scope": scope, "item": item}]
            for n in jobs:
                if n not in self.recheck_due or self.recheck_due[n] > at:
                    self.recheck_due[n] = at
                for r in rows:
                    e = {"job": n, "scope": str(r["scope"])[:100] if r.get("scope") else None,
                         "do": str(r.get("do") or do_)[:40],
                         "item": str(r["item"])[:20] if r.get("item") else None, "at": iso(now)}
                    if r.get("row"):
                        e["row"] = str(r["row"])[:600]     # a To fix row, by its id
                    self.recent_fixes.append(e)
            cut = now - datetime.timedelta(seconds=RECHECK_KEEP)
            self.recent_fixes = [e for e in self.recent_fixes if (parse_iso(e.get("at")) or cut) > cut or
                                 e.get("at") == iso(now)][-RECHECK_FIXES_MAX:]
        self._recheck_save()
        self.log("service").write(f"{now:%m-%d %H:%M} {kind} {key}: {', '.join(jobs)} checks again at {at:%H:%M}\n")
        return jobs

    def want_verify(self):
        """a config save: the config check runs by itself once nothing is staged (a minute later; never marked passed
        without running). Only once a config check has passed before: during the first setup there is nothing it
        would unblock, and Setup's own steps run it"""
        if getattr(self, "safe_mode", None) or not hasattr(self, "recheck_due") or not self.read_verified().get("at"):
            return
        with self.lock:
            self.verify_wanted = self.clock()
        self._recheck_save()

    def _recheck_tick(self, now):
        """(under the tick's lock) move due re-checks into the queue, once each, as Run now does: a job running now
        waits for its next turn (that run started before the fix), one already queued needs nothing more"""
        changed = False
        for n, due in list(self.recheck_due.items()):
            if now < due or self.running == n:
                continue
            del self.recheck_due[n]
            changed = True
            if n in self.queue or not self._recheck_on(n):
                continue
            self.queue.append(n)
            self.manual.add(n)                   # keeps the job's own schedule, like Run now
            self.queue_src[n] = "a re-check after a fix, a save or an update"
        vw = self.verify_wanted
        if vw is not None and (now - vw).total_seconds() >= RECHECK_DEBOUNCE and self.running != "verify":
            if not self.pending_edits():         # staged changes first: the check runs on the config as it will be
                self.verify_wanted = None
                changed = True
                if "verify" not in self.queue and self._recheck_on("verify"):
                    self.queue.append("verify")
                    self.manual.add("verify")
                    self.queue_src["verify"] = "a re-check after a settings save"
        if changed:
            self._recheck_save()

    def fix_state(self, job, scope=None, do=None, item=None, row=None):
        """the newest recent fix of job (for scope, do and item when given): {"state": "checking"} until the job ran
        after it, then {"state": "after", "ran"}; None when there is none (or it is older than RECHECK_KEEP)"""
        now = self.clock()
        with self.lock:
            hit = None
            for e in reversed(self.recent_fixes):
                if e.get("job") != job or (scope is not None and e.get("scope") not in (None, scope)) or \
                        (do is not None and e.get("do") != do) or \
                        (item is not None and str(e.get("item") or "") != str(item)) or \
                        (row is not None and e.get("row") != row):
                    continue
                hit = e
                break
            if not hit:
                return None
            at = parse_iso(hit.get("at"))
            if at is None or (now - at).total_seconds() > RECHECK_KEEP:
                return None
            j = self.jobs.get(job) or {}
            last = parse_iso(j.get("last"))
            pending = job in self.recheck_due or job in self.queue or self.running == job
        if last is None or last <= at or (pending and last <= at + datetime.timedelta(seconds=1)):
            if (now - at).total_seconds() > RECHECK_CHECKING_MAX or not self._recheck_on(job):
                return None
            return {"state": "checking", "job": job, "at": iso(at)}
        return {"state": "after", "job": job, "at": iso(at), "ran": j.get("last"), "rc": j.get("rc")}

    def _ood_reason(self, n, v):
        """why job n's result is out of date: "update" (an older version made it), "apply" (it ran before the last
        Apply), "settings" (a key, a folder or the config changed since), or "" (current, never run, queued, running,
        off or not a read-only check). v: its job view"""
        if n not in RUN_NOW or v.get("queued") or v.get("running") or v.get("rc") is None or not self._recheck_on(n):
            return ""
        ap = self.apply_result or {}
        applied = parse_iso(ap.get("at")) if ap.get("rc") == 0 and not ap.get("promote_error") else None
        last = parse_iso(v.get("last"))
        if v.get("old"):
            return "update"
        if n in AFTER_APPLY_JOBS and applied is not None and last is not None and last < applied:
            return "apply"
        if (n == "drift" and v.get("stale")) or v.get("key_fixed") or v.get("setup_fixed"):
            return "settings"
        return ""

    def out_of_date_jobs(self):
        """the read-only checks that are on and whose result is out of date: from before the update, from before the
        last Apply (Edits in the arrs, the audit), or stopped on a setting saved since (a key, a path map). Not ones
        queued or running"""
        with self.lock:
            return [n for n in RUN_NOW if self._ood_reason(n, self._job_view(n))]

    def out_of_date_reasons(self):
        """{job: reason} for out_of_date_jobs, in Tasks' order"""
        with self.lock:
            return {n: self._job_view(n)["ood"] for n in RUN_NOW if self._job_view(n).get("ood")}

    def new_jobs(self):
        """the read-only checks that are on and have never run (an update added them), not queued or running"""
        out = []
        with self.lock:
            for n in RUN_NOW:
                if self._recheck_on(n):
                    v = self._job_view(n)
                    if v.get("rc") is None and not v["queued"] and not v["running"]:
                        out.append(n)
        return out

    def update_jobs(self):
        """what the update bar's button runs: new checks, then the out of date ones"""
        new = self.new_jobs()
        return new + [n for n in self.out_of_date_jobs() if n not in new]

    def writers_left(self):
        """the jobs that change things and are on: they never run from a button on a page; each runs on its schedule
        or from its own page. In Tasks' order"""
        with self.lock:
            return [n for n in JOB_ORDER if n not in RUN_NOW and n in JOB_ARGS and
                    self.job_spec(n).get("enabled") is not False and schedule_group(n) == SCHEDULE_WRITERS_GROUP]

    def run_all_jobs(self, kind):
        """the jobs a Run all button queues (RUN_ALL_*), before skipping queued and running ones"""
        if kind == RUN_ALL_OLD:
            return self.out_of_date_jobs()
        if kind == RUN_ALL_UPDATE:
            return self.update_jobs()
        if kind == RUN_ALL_CHECKS:
            return [n for n in RUN_NOW if self._recheck_on(n)]
        if kind == RUN_ALL_FIX:
            return [n for n in FIX_SOURCES if self._recheck_on(n)]
        if kind.startswith(RUN_ALL_FOLD) and kind[len(RUN_ALL_FOLD):].isdigit():
            i = int(kind[len(RUN_ALL_FOLD):])
            if i < len(SCHEDULE_GROUPS):
                g = SCHEDULE_GROUPS[i]
                return [n for n in JOB_ORDER if self._recheck_on(n) and schedule_group(n) == g]
        return []

    def run_all_counts(self):
        """what each Run all button would queue now (not counting jobs already queued or running), and the rough time
        of all read-only checks from their last run times: {"old", "checks", "fix", "minutes"}"""
        with self.lock:
            busy = set(self.queue) | {self.running}
            dur = {n: (self.jobs.get(n) or {}).get("duration") for n in RUN_NOW}
        out = {}
        for k, kind in (("old", RUN_ALL_OLD), ("checks", RUN_ALL_CHECKS), ("fix", RUN_ALL_FIX)):
            out[k] = len([n for n in self.run_all_jobs(kind) if n not in busy])
        secs = sum(float(dur[n]) for n in self.run_all_jobs(RUN_ALL_CHECKS) if n not in busy and
                   isinstance(dur.get(n), (int, float)) and not isinstance(dur.get(n), bool))
        out["minutes"] = max(1, int(round(secs / 60))) if secs else 0
        reasons = self.out_of_date_reasons()
        out["old_jobs"] = [(n, reasons[n]) for n in reasons if n not in busy]
        out["new"] = [n for n in self.new_jobs() if n not in busy]       # an update's new checks: as Status' bar
        return out

    def _src_words(self, n, manual=False):
        """what queued job n, in words (call with self.lock held)"""
        return self.queue_src.get(n) or ("a page button" if n in ("plan", "apply", "page-write") else
                                         "Run now" if manual or n in self.manual else "its schedule")

    def run_queue_view(self):
        """Tasks' Running and queued section: every job running or waiting now, whatever queued it: [{"job", "src",
        "state", "pos", "started", "elapsed"}], running first, then in queue order. Read from what the service already
        holds (the queue, the running job, when it started)"""
        with self.lock:
            now = self.clock()
            out = []
            if self.running:
                at = getattr(self, "running_at", None)
                out.append({"job": self.running, "src": getattr(self, "running_src", None) or "its schedule",
                            "state": "running", "pos": 0, "started": iso(at) if at else None,
                            "elapsed": max(0, int((now - at).total_seconds())) if at else None})
            for i, n in enumerate(self.queue, 1):
                if n == self.running:
                    continue
                out.append({"job": n, "src": self._src_words(n), "state": "waiting", "pos": i, "started": None,
                            "elapsed": None})
            return out

    def run_batch_view(self):
        """Tasks' queue panel: the jobs the last Run all queued, in the order they run, each waiting / running / done /
        failed / not run, with a rough time (their own last run time; the jobs ahead of it count). None when there is
        no batch, or it finished more than an hour ago. Reads only"""
        with self.lock:
            b = self.run_batch
            if not b:
                return None
            now = self.clock()
            ahead = ([self.running] if self.running else []) + list(self.queue)
            dur = lambda n: (lambda d: float(d) if isinstance(d, (int, float)) and not isinstance(d, bool) else None)(  # noqa: E731
                (self.jobs.get(n) or {}).get("duration"))
            rows, pending, cum, unknown = [], 0, 0.0, False
            for n in ahead:
                d = dur(n)
                cum += d or 0.0
                unknown = unknown or d is None
                if n in b["jobs"]:
                    pending += 1
                    rows.append({"job": n, "state": "running" if n == self.running else "waiting", "left": cum,
                                 "known": not unknown, "rc": None})
            ahead_pos = {r["job"]: i for i, r in enumerate(rows)}
            at = parse_iso(b["at"])
            out = []
            for n in b["jobs"]:
                if n in ahead_pos:
                    out.append(rows[ahead_pos[n]])
                    continue
                j = self.jobs.get(n) or {}
                last = parse_iso(j.get("last"))
                if last is not None and at is not None and last >= at:
                    st = "done" if j.get("rc") in (0, None) or str(j.get("summary") or "").startswith("HELD") \
                        else "failed"
                else:
                    st = "not run"
                out.append({"job": n, "state": st, "left": 0.0, "known": True, "rc": j.get("rc"),
                            "took": j.get("duration")})
            if not pending:
                ends = [parse_iso((self.jobs.get(n) or {}).get("last")) for n in b["jobs"]]
                ends = [e for e in ends if e is not None]
                if now - (max(ends) if ends else at) > datetime.timedelta(hours=1):
                    self.run_batch = None
                    return None
            return {"at": b["at"], "kinds": list(b["kinds"]), "jobs": out, "pending": pending,
                    "left": cum if pending else 0.0, "unknown": unknown and bool(pending)}

    def run_all(self, kind):
        """a Run all button: queue every job of `kind` (read-only checks only), skipping ones queued, running, or
        started from the page in the last RUN_NOW_EVERY seconds. -> what was queued, in words (nothing changes, so
        there is no confirm page)"""
        if not RUN_ALL_RX.match(str(kind or "")):
            raise ValueError("That isn't a Run all button the page knows.")
        if getattr(self, "safe_mode", None):
            raise ValueError(SAFE_MODE_REFUSAL)
        now = self.clock()
        queued, skipped = [], []
        names = self.run_all_jobs(kind)
        with self.lock:
            for n in names:
                if not recheck_ok_job(n):                     # belt and braces: never a writer
                    continue
                last = self.run_now_at.get(n)
                if n in self.queue or self.running == n or (last is not None and
                                                            (now - last).total_seconds() < RUN_NOW_EVERY):
                    skipped.append(n)
                    continue
                self.run_now_at[n] = now
                self.queue.append(n)
                self.manual.add(n)
                self.queue_src[n] = BATCH_KIND_WORDS.get(kind, "Run all")
                queued.append(n)
        if queued:
            self.log("service").write(f"{now:%m-%d %H:%M} Run all ({kind}): {', '.join(queued)} queued\n")
            with self.lock:
                b = self.run_batch
                if b and any(n in self.queue or self.running == n for n in b["jobs"]):
                    # one still going: the new jobs join it, in the order they will run
                    b["jobs"] = [n for n in b["jobs"] if n not in queued] + queued
                    b["kinds"] = b["kinds"] + [kind] if kind not in b["kinds"] else b["kinds"]
                else:
                    self.run_batch = {"at": iso(now), "kinds": [kind], "jobs": list(queued)}
        return run_all_words(queued, skipped)

    def queue_after_update(self, now=None):
        """after an update: every read-only report from before it runs again by itself, a minute apart (the first a
        minute after the start), so a week after an update no page shows the old version's findings"""
        now = now or self.clock()
        with self.lock:
            olds = [n for n in RUN_NOW if self._recheck_on(n) and self.result_is_old(n)]
            for i, n in enumerate(olds):
                self.recheck_due.setdefault(n, now + datetime.timedelta(seconds=UPDATE_STAGGER * (i + 1)))
        if olds:
            self._recheck_save()
            self.log("service").write(f"{now:%m-%d %H:%M} updated: {', '.join(olds)} run again, a minute apart\n")
        return olds

    def after_update(self):
        """Status' notice after an update: {"version", "plan": True while no Apply passed since the update (and a
        library is Managed), "old": out-of-date reports} or None"""
        vc = parse_iso(getattr(self, "ver_changed_at", None))
        ap = self.apply_result or {}
        passed = parse_iso(ap.get("at")) if ap.get("rc") == 0 and ap.get("verify_rc") in (0, None) and \
            not ap.get("promote_error") else None
        managed = any(isinstance(i, dict) and i.get("mode") != "protect"
                      for i in ((self.cfg or {}).get("instances") or {}).values())
        plan = bool(vc and managed and (passed is None or passed < vc))
        reasons = self.out_of_date_reasons()
        new = self.new_jobs()
        old = len(reasons)
        if not plan and not old and not new:
            return None
        return {"version": arrtool.VERSION, "plan": plan, "old": old, "new": new, "old_jobs": list(reasons.items()),
                "writers": self.writers_left() if (old or new) else []}

    def changes_badge(self):
        """the sidebar's Changes to apply badge: (n, "warn", words) while changes are staged, the plan is out of date
        (the tool or rank data changed, or the settings), a plan holds changes not applied yet, or an update waits for
        its Apply; else None"""
        edits = self.pending_edits()
        staged = len(edits)
        # 1.0.10 (16): the words name what is counted, and the link opens where it is listed
        if staged:
            return staged, "warn", named_count_words(
                staged, "change staged, not applied yet", "changes staged, not applied yet",
                [describe_edit(e).split(" (")[0] for e in edits if isinstance(e, dict)], cap=5), "/changes#staged"
        pr = self.plan_result or {}
        if pr.get("rc") == 0 and pr.get("at"):
            # 1.0.9 (16): a 1 that is a step, not a count of changes, says so
            if pr.get("config_moved") or self.plan_tool_moved():
                return 1, "warn", "1 step to do: the plan is out of date, so run plan and Apply", "/changes#plan"
            m = re.search(r"\b([1-9]\d*) change\(s\) planned", str(pr.get("changes") or ""))
            ap = self.apply_result or {}
            applied = str(ap.get("plan") or "") == str(pr.get("at")) and ap.get("rc") == 0
            if m and not applied:
                return (_int(m.group(1)), "warn", plural(_int(m.group(1)), "change") + " planned, not applied yet: "
                        "the plan's summary on Changes lists them", "/changes#summary")
        au = self.after_update()
        if au and au.get("plan"):
            return 1, "warn", f"1 step to do: updated to {arrtool.VERSION}, so run plan and Apply", "/changes#plan"
        return None

    def run_plan(self):
        """`plan` (read-only on the arrs) against the pending files if any, else the live ones. The pending files are
        copied to state/planned/<time>/ first and the plan, the apply command and its cp all use that copy: staging
        again after the plan can no longer change what the printed command promotes."""
        start = self.clock()
        with self.pending_lock:
            self._migrate_pending()
            edits = self.pending_edits()
            files = {}
            if os.path.exists(os.path.join(self.pending_dir, "tiers.json")):
                self.plan_result = {"at": iso(start), "rc": 2, "file": None, "pending": True, "edits": edits,
                                    "promote": [], "summary": "STOP: the staged changes are from an older version and "
                                    "could not be made again: Discard all on Changes and stage them again"}
                self.save()
                return 2
            if self.pending_files():
                snap = os.path.join(self.state_dir, "planned", f"{start:%Y%m%d-%H%M%S}")
                os.makedirs(snap, exist_ok=True)
                for n, src in self.pending_files().items():
                    shutil.copyfile(src, os.path.join(snap, n))
                    files[n] = os.path.join(snap, n)
                self._prune_planned()
        config = files.get("instances.json") or self.config_path
        converting = self._converting(edits)
        # the image's tiers with the rank moves laid on (the staged ones when staged); an old full copy only while
        # it is in use and its conversion isn't staged
        data = self.tiers_copy if self.tiers_legacy() and not converting else IMAGE_TIERS
        moves = files.get(arrtool.RANK_MOVES_FILE) or self.moves_path
        overlay = files.get("overlay.json") or self.overlay_path
        self.running = "plan"
        self.plan_started = start
        try:
            rc, lines = self._run_limited("plan", self.flags(config, data, overlay, moves) + ["plan"])
        finally:
            self.running = None
        # the whole rest of the line: a state_dir with a space in it is still one path
        pf = next((m.group(1) for m in (re.search(r"^plan file: (.+?)\s*\Z", x) for x in lines) if m), None)
        self.plan_result = {"at": iso(start), "rc": rc, "file": pf, "pending": bool(files), "edits": edits,
                            "config": config, "data": data, "overlay": overlay, "moves": moves,
                            "convert": converting, "promote": sorted(files),
                            "confirm_deletes": any("--confirm-deletes" in x for x in lines if x.startswith("apply with")),
                            "summary": summary_of(lines),
                            "changes": next((x.strip() for x in lines if re.search(r"change\(s\) planned", x)), "")}
        self.save()
        if rc == 0:
            self.compute_simulate()        # here, in the job thread: /changes only reads it
        return rc

    def _prune_planned(self, keep=5):
        root = os.path.join(self.state_dir, "planned")
        for d in sorted(os.listdir(root))[:-keep]:
            shutil.rmtree(os.path.join(root, d), ignore_errors=True)

    def exec_prefix(self):
        if "exec_prefix" in self.svc:
            return self.svc["exec_prefix"]
        if os.path.exists("/.dockerenv"):        # in the container: run as the service's user, not root
            return f"docker exec -u {os.getuid()}:{os.getgid()} {container_name()}"
        return ""

    def wrap(self, steps):
        """one copy-paste line: the steps joined with &&, inside `docker exec ... sh -c` when in the container"""
        line = " && ".join(" ".join(shlex.quote(a) for a in st) for st in steps)
        pre = self.exec_prefix()
        return f"{pre} sh -c {shlex.quote(line)}" if pre else line

    def plan_nothing_left(self):
        """the last plan ran ok, holds every staged change, was made by this tool and plans nothing: there is nothing
        to apply, so only the config check can finish setup's Apply step"""
        pr = self.plan_result or {}
        if not pr.get("at") or pr.get("rc") != 0 or pr.get("edits") != self.pending_edits() or \
                pr.get("config_moved") or self.plan_tool_moved():
            return False
        return plan_has_nothing(self.plan_details(), pr)

    def plan_tool_moved(self):
        """why the last good plan was made by another tool or rank data than the one running now, or "": its plan
        file's recorded fingerprint (read once per plan file)"""
        pr = self.plan_result or {}
        f = pr.get("file")
        if not f or pr.get("rc") != 0:
            return ""
        c = getattr(self, "_plan_tool_cache", None)
        if not c or c[0] != f:
            try:
                with open(f, encoding="utf-8") as fh:
                    tool = (json.load(fh) or {}).get("tool")
            except (OSError, ValueError, AttributeError):
                tool = None
            c = self._plan_tool_cache = (f, tool)
        return plan_tool_moved(c[1])

    def apply_command(self):
        """the exact command that makes the planned change real: apply the plan (with the same files it was made
        from), copy the pending files into place, verify. None if there is no current, successful plan."""
        pr = self.plan_result
        if not pr or pr.get("rc") != 0 or not pr.get("file") or not os.path.exists(pr["file"]):
            return None
        if pr.get("edits") != self.pending_edits():
            return None                                   # the staged change moved on since this plan
        if self.plan_tool_moved():
            return None                                   # made by another version or rank data: apply would stop
        promote = pr.get("promote", [])
        if any(n not in PENDING_FILES for n in promote):
            return None                                   # a plan from before rank-moves.json: plan again
        if not all(os.path.exists(pr[k]) for k in ("config", "data") if pr.get(k)) or \
                ("overlay.json" in promote and not os.path.exists(pr.get("overlay") or "")) or \
                (arrtool.RANK_MOVES_FILE in promote and not os.path.exists(pr.get("moves") or "")):
            return None                                   # its copy of the staged files is gone
        py = "python3"
        steps = [[py, ARRTOOL] + self.flags(pr["config"], pr["data"], pr.get("overlay"), pr.get("moves")) +
                 ["apply", pr["file"]] + (["--confirm-deletes"] if pr.get("confirm_deletes") else [])]
        src = self.plan_sources(pr)
        for n, dst in self.live_files().items():
            if n in promote:
                steps.append(["cp", src[n], dst])
        if pr.get("convert") and os.path.exists(self.tiers_copy):
            # the old full copy stops being read: kept in state/config-backups, as the page's Apply keeps it
            bdir = os.path.join(self.state_dir, "config-backups")
            steps.append(["mkdir", "-p", bdir])
            steps.append(["mv", self.tiers_copy, os.path.join(bdir, f"tiers-{self.clock():%Y%m%d-%H%M%S}.json")])
        steps.append([py, ARRTOOL] + self.flags(self.config_path, IMAGE_TIERS if pr.get("convert") else None) +
                     ["verify"])
        return self.wrap(steps)

    def live_files(self):
        """the live file each staged file replaces on Apply"""
        return {arrtool.RANK_MOVES_FILE: self.moves_path, "instances.json": self.config_path,
                "overlay.json": self.overlay_path}

    @staticmethod
    def plan_sources(pr):
        """the plan's own copy of each staged file"""
        return {arrtool.RANK_MOVES_FILE: pr.get("moves"), "instances.json": pr.get("config"),
                "overlay.json": pr.get("overlay")}

    # -- Apply from the page (docs/write-gates.md, "Formats and profiles"): the one write the page may start
    def sweep_lock_held(self):
        """the pid in arrtool's sweep.lock when that process is alive (a sweep run from the CLI holds it too), else
        None. A lock file that can't be read counts as held: fail closed."""
        return arrtool.lock_holder(os.path.join(self.state_dir, "sweep.lock"))

    def _promote_stale(self, pr):
        """-> the staged file whose live original changed since the plan (copying it into place would overwrite a
        hand edit), or None. The plan's copy must still be what the staged edits make of the live files now."""
        promote = pr.get("promote") or []
        if not promote:
            return None
        try:
            edits = pr.get("edits") or []
            cfg = self.materialize(edits)[1]
            mv = self.materialize_moves(edits)
            want = {arrtool.RANK_MOVES_FILE: None if mv is None else arrtool.rank_moves_to_save(mv), "instances.json": cfg,
                    "overlay.json": self.materialize_overlay(edits)}
            src = self.plan_sources(pr)
            for n in promote:
                if n not in want or want[n] is None or \
                        json.loads(json.dumps(self._read_json(src[n]))) != json.loads(json.dumps(want[n])):
                    return n
        except Exception:                    # anything that can't be compared is a change: fail closed
            return "the live config files"
        return None

    def apply_refusal(self, plan_id=None, at_run=False):
        """-> why the shown plan can't be applied from the page now, or None. Checked when the button is pressed and
        again when the job runs (at_run: the Apply job itself is then the one running). apply itself still refuses a
        stale plan, a changed instance, a hand-edited plan and protect mode; these are the page's own rules on top."""
        pr = self.plan_result or {}
        if not self.auth_on():
            return "Apply needs a login: set a page password on Settings first"
        if not at_run and ("page-write" in self.queue or self.running == "page-write"):
            return "a restore or rename from the page is waiting or running: wait for it to finish"
        if self.apply_command() is None:
            return "there is no current plan to apply: run plan again"
        ap = self.apply_result or {}
        if ap.get("plan") == pr.get("at") and ap.get("rc") == 0:
            return "this plan was applied already: run plan again for a new change"
        if plan_id is not None and plan_id != pr.get("at"):
            return "this is not the plan the page showed (a newer plan ran): reload Changes and read it first"
        if pr.get("confirm_deletes"):
            return said_with("This plan would delete formats that still have a score, so Apply is not offered here. "
                             "Read the list under FORMAT DELETES in the plan; if you agree, run the command shown "
                             "there on the server",
                             "this plan deletes formats that still carry a score: the page never passes "
                             "--confirm-deletes. Read the FORMAT DELETES block and run the command on the server")
        if self.sweep_alive():
            return "the upgrade search is running: stop it after its batch on the Status page, then apply"
        pid = self.sweep_lock_held()
        if pid:
            return said_with("an upgrade search started outside the page (from the command line?) is still running: "
                             "let it end or stop it, then apply", f"sweep.lock is held by pid {pid}")
        busy = self.running if self.running in ("plan", "apply") else None
        if busy == "apply" and at_run:
            busy = None
        if busy or "plan" in self.queue:
            return f"{PLAN_APPLY_WORDS[busy or 'plan']} is running: wait for it to finish, then apply"
        stale = self._promote_stale(pr)
        if stale:
            # one sentence, no guess at why it changed
            return said_with("a settings file changed after this plan was made: run plan again, then Apply",
                             f"{stale} changed since the plan")
        return None

    def queue_apply(self, plan_id, who):
        with self.lock:
            if "apply" in self.queue:
                raise ValueError("an Apply is already waiting to run")
            why = self.apply_refusal(plan_id)
            if why:
                raise ValueError(why)
            self.apply_req = (plan_id, who)
            self.queue.append("apply")
        self.log("service").write(f"{self.clock():%m-%d %H:%M} Apply of the plan from {plan_id} queued from the "
                                  f"status page ({who})\n")

    def _time_limit(self, name, start, t0, timed_out):
        """should_abort for a job the scheduler runs itself (plan, apply, the verify after Apply): its
        JOB_TIMEOUT_MIN limit, or a shutdown that has waited SHUTDOWN_WAIT"""
        limit = self.job_timeout(name)

        def should_abort():
            self.take_signal()
            if self.shutdown_at is not None and (self.clock() - self.shutdown_at).total_seconds() > SHUTDOWN_WAIT:
                return True
            if self.mono() - t0 > limit * 60:          # monotonic only, as run_job
                timed_out.append(f"TIMED OUT: {name} ran past its {limit:g}-minute limit and was stopped")
                return True
            return False
        return should_abort

    def _run_limited(self, name, args):
        """-> (rc, lines) for plan / apply / verify run by the scheduler itself, with the job's time limit and
        job_started set (so /healthz knows a long run is not a stuck scheduler)"""
        start, t0, timed_out = self.clock(), self.mono(), []
        self.job_started = time.monotonic()
        try:
            rc, lines = self.runner.run(name, args, self.log(name),
                                        should_abort=self._time_limit(name, start, t0, timed_out))
        except Exception as e:
            rc, lines = 99, [f"could not run {name}: {arrtool.redact(e)}"]
            self.log(name).write(lines[0] + "\n")
        if timed_out:
            rc, lines = 124, list(lines) + timed_out[:1]
            self.log(name).write(timed_out[0] + "\n")
        return rc, lines

    @staticmethod
    def _replace_file(src, dst):
        """copy src over dst atomically: a temp file next to dst, then a rename. A crash or a full disk leaves the
        old file whole, never half of the new one (and _maybe_reload never reads a half-written config)"""
        tmp = f"{dst}.tmp-apply"
        try:
            shutil.copyfile(src, tmp)
            if os.path.exists(dst):
                shutil.copymode(dst, tmp)
            os.replace(tmp, dst)
        except BaseException:
            try:
                os.unlink(tmp)
            except OSError:
                pass
            raise

    def _record_verify(self, start, rc, lines):
        """the verify after a page Apply counts like any verify: queue-clean's hold, the upgrade search's block and the
        "verify failed" problem follow it. It never resumes a sweep stopped from the page (only the nightly one does)"""
        summ = summary_of(lines)
        prev = self.jobs.get("verify") or {}
        self.jobs["verify"] = dict(prev, last=iso(start), rc=rc, summary=summ,
                                   passed=iso(start) if rc == 0 else prev.get("passed"))
        if rc == 0:
            self.sweep["blocked"] = None
            self.resolve("verify failed", "the config check after Apply passed")
        else:
            self._block(f"verify failed after Apply ({summ or 'exit ' + str(rc)})")
            self.alert("verify failed", f"Config check after Apply failed: {verify_reason(lines, summ)}. The "
                                        "upgrade search waits until it passes.")

    def run_apply(self):
        """apply the plan (same files it was made from), copy the staged files into place, verify: what the printed
        command does, as subprocesses so the keys never enter this process."""
        start = self.clock()
        plan_id, who = self.apply_req or (None, "?")
        self.apply_req = None
        res = {"at": iso(start), "plan": plan_id, "by": who, "rc": None, "verify_rc": None, "promoted": []}
        self.running = "apply"            # tick() set it already, under the lock; a direct call sets it here
        self.apply_started = start
        try:
            why = self.apply_refusal(plan_id, at_run=True)
            if why:
                p_, d_ = split_said(why)
                res.update(rc=None, summary="refused: " + p_ + (f" ({d_})" if d_ else ""))
                self.apply_result = res
                self.log("service").write(f"{start:%m-%d %H:%M} Apply refused when it came to run: {why}\n")
                self.save()
                return None
            pr = dict(self.plan_result)
            rc, lines = self._run_limited("apply", self.flags(pr["config"], pr["data"], pr.get("overlay"),
                                                                    pr.get("moves")) +
                                          ["apply", pr["file"]])
            res.update(rc=rc, summary=summary_of(lines))
            bk = apply_backup_from(lines)
            if bk:
                res["backup"] = bk                # the Applied card's Undo names it
            if rc == 0:
                try:
                    # pending_lock, then config_write_lock (save_config's order): a Settings save can't write
                    # instances.json while the plan's copy replaces it
                    with self.pending_lock, self.config_write_lock:
                        stale = self._promote_stale(pr)
                        if stale:
                            raise OSError(f"{stale} changed while the plan was applied; not "
                                          "overwritten")
                        live, src = self.live_files(), self.plan_sources(pr)
                        for n in pr.get("promote") or []:
                            if os.path.exists(live[n]):
                                # the same rule as a Settings save: keep the file this replaces
                                with open(live[n], encoding="utf-8") as fh:
                                    old_text = fh.read()
                                kept = self._keep_config_copy(old_text, n.split(".")[0], self.clock())
                                res.setdefault("kept", []).append(kept)
                            else:
                                kept, old_text = None, None
                            self._replace_file(src[n], live[n])
                            res["promoted"].append(n)
                            if kept and n == "instances.json":
                                # Config backups lists this copy: say which save replaced it (after the
                                # replace, so a failed one leaves no note for a save that never happened)
                                self._note_config_backup(kept, apply_config_note(old_text, live[n]))
                        if pr.get("convert") and arrtool.RANK_MOVES_FILE in res["promoted"] and \
                                os.path.exists(self.tiers_copy):
                            # rank-moves.json is live, so the old full copy is no longer read: kept, then taken away
                            with open(self.tiers_copy, encoding="utf-8", errors="replace") as fh:
                                res["retired"] = self._keep_config_copy(fh.read(), "tiers", self.clock())
                            os.remove(self.tiers_copy)
                except (OSError, ValueError) as e:
                    res["promote_error"] = arrtool.redact(f"copying the staged files into place failed: {e}")[:300]
                    self.log("apply").write(f"PROMOTE FAILED: {res['promote_error']}\n")
                vstart = self.clock()
                vrc, vlines = self._run_limited("verify", self.flags(self.config_path) + ["verify"])
                res.update(verify_rc=vrc, verify_summary=summary_of(vlines))
                self._record_verify(vstart, vrc, vlines)
                self.pending_promoted()
        finally:
            self.running = None
        self.apply_result = res
        self.log("service").write(
            f"{self.clock():%m-%d %H:%M} Apply ({who}) of the plan from {plan_id}: exit {res['rc']}"
            + (f", verify exit {res['verify_rc']}" if res["verify_rc"] is not None else "")
            + (f"; {res['promote_error']}" if res.get("promote_error") else "") + "\n")
        if res["rc"] != 0 or res["verify_rc"] not in (0, None) or res.get("promote_error"):
            # Status shows it under Broken now, so it pushes like the other broken things
            self.alert("apply from the page failed", res.get("promote_error") or res.get("verify_summary") or
                       res.get("summary") or "")
        elif res["rc"] == 0:
            self.resolve("apply from the page failed", "the next Apply passed")
            # Edits in the arrs and the audit are from before this Apply now: they run again by themselves
            self.recheck_after("post", APPLY_POST, delay=5)
        self.save()
        return res["rc"]

    # -- Restore and the naming fix from the page (docs/write-gates.md, "Restore and rename from the page"): arrtool
    # commands with fixed argument lists, queued like Apply (one at a time, never under the upgrade search), each behind a
    # confirm page the owner presses. Never in RUN_NOW, a schedule or a webhook.
    def page_write_busy(self):
        if "page-write" in self.queue or self.running == "page-write":
            return "a restore or rename from the page is already waiting or running"
        busy = self.running if self.running in ("plan", "apply") else None
        if busy or "apply" in self.queue:
            return f"{PLAN_APPLY_WORDS[busy or 'apply']} is running: wait for it to finish"
        return None

    def page_write_refusal(self, kind, meta, at_run=False):
        """-> why this restore / naming step can't run now, or None. Checked on the button and again when it runs."""
        if not self.auth_on():
            return "this needs a login: set a page password on Settings first"
        if not at_run:
            why = self.page_write_busy()
            if why:
                return why
        if kind != "rename-plan":                 # rename-plan only reads
            if self.sweep_alive():
                return "the upgrade search is running: stop it after its batch on the Status page, then try again"
            pid = self.sweep_lock_held()
            if pid:
                return said_with("an upgrade search started outside the page (from the command line?) is still "
                                 "running: let it end or stop it, then try again", f"sweep.lock is held by pid {pid}")
        if kind == "restore":
            return self.restore_refusal(meta.get("backup"), meta.get("instance"))
        if kind in ("rename-format", "rename-pilot", "rename-batch"):
            return self.naming_refusal(kind, meta)
        return None

    def queue_page_write(self, kind, args, meta, who):
        with self.lock:
            why = self.page_write_refusal(kind, meta)
            if why:
                raise ValueError(why)
            self.pw_req = {"kind": kind, "args": list(args), "meta": dict(meta), "who": who}
            self.queue.append("page-write")
        self.log("service").write(f"{self.clock():%m-%d %H:%M} page {kind} queued ({who}): "
                                  f"{arrtool.redact(' '.join(args))}\n")

    def run_page_write(self):
        start = self.clock()
        req, self.pw_req = self.pw_req or {}, None
        kind, meta = req.get("kind"), req.get("meta") or {}
        res = {"at": iso(start), "kind": kind, "meta": meta, "by": req.get("who"), "rc": None}
        self.running = "page-write"
        try:
            why = self.page_write_refusal(kind, meta, at_run=True) if kind else "nothing was queued"
            if why:
                res["summary"] = "refused: " + why
            else:
                before = {b["name"] for b in self.backups()}
                rc, lines = self._run_limited("page-write", self.flags() + req["args"])
                res.update(rc=rc, summary=summary_of(lines) or (lines[-1].strip()[:200] if lines else ""),
                           lines=[arrtool.redact(x)[:300] for x in lines[-40:]])
                if kind == "restore":
                    made = [b for b in self.backups() if b["name"] not in before and b["label"] == "pre-restore"]
                    if made:
                        res["undo"] = {"backup": made[0]["name"], "instance": meta.get("instance")}
        finally:
            self.running = None
        self.page_write = res
        self.log("service").write(f"{self.clock():%m-%d %H:%M} page {kind}: "
                                  f"{'exit ' + str(res['rc']) if res['rc'] is not None else res.get('summary')}\n")
        if kind != "rename-plan" and res["rc"] not in (0, None):
            self.alert("page restore or rename failed", res.get("summary") or
                       f"the {kind} stopped with an error (exit code {res['rc']})", "low")
        elif res["rc"] == 0 and kind:
            self.recheck_after("page-write", kind, scope=meta.get("instance"))
        self.save()
        return res["rc"]

    def page_write_state(self):
        return dict(self.page_write or {}, queued="page-write" in self.queue, running=self.running == "page-write",
                    queued_kind=(self.pw_req or {}).get("kind"))

    # restore: one backup, one library
    def restore_refusal(self, name, instance):
        b = next((x for x in self.backups() if x["name"] == name), None)
        if b is None or not instance or instance not in b["instances"]:
            return "backup: pick a library of a backup Undo an apply lists"
        ic = ((self.cfg or {}).get("instances") or {}).get(instance)
        if not isinstance(ic, dict):
            return f"{instance} is not in the config now"
        if ic.get("mode") == "protect":
            return f"{instance} is read only: restore never writes to it"
        snap = self.backup_snapshot(name, instance)
        if not isinstance(snap, dict):
            return "that backup's file can't be read"
        if snap.get("app") != ic.get("app"):
            return f"this backup is of a {snap.get('app')}, {instance} is a {ic.get('app')}"
        return None

    def restore_args(self, name, instance, apply=False):
        b = next(x for x in self.backups() if x["name"] == name)
        return ["restore", b["path"], "--only", instance] + (["--apply", "--understood"] if apply else [])

    def restore_preview(self, name, instance):
        """the restore's dry run (reads only) for its confirm page -> (text, ok)"""
        why = self.restore_refusal(name, instance)
        if why:
            raise ValueError(why)
        if not self.act_slots.acquire(blocking=False):
            raise BlockingIOError(busy_words(None, ACT_AT_ONCE))
        try:
            r = self.act_runner([sys.executable, ARRTOOL] + self.flags() + self.restore_args(name, instance), 180)
        finally:
            self.act_slots.release()
        out = arrtool.redact(((r.stdout or "") + (r.stderr or "")).strip())[-6000:]
        return out, r.returncode == 0

    # the naming fix: rename-plan -> set the format -> one pilot, checked by the owner -> capped batches
    def naming_state(self):
        rp = arrtool.read_json_quiet(os.path.join(self.state_dir, "rename-plan.json"))
        rp = current_libs_only(rp, self.cfg) if isinstance(rp, dict) else None
        pilots = arrtool.read_json_quiet(os.path.join(self.state_dir, arrtool.RENAME_PILOT))
        pilots = pilots if isinstance(pilots, dict) else {}
        checked = arrtool.read_json_quiet(os.path.join(self.state_dir, RENAME_CHECKED))
        checked = checked if isinstance(checked, dict) else {}
        order = [t for t in (rp or {}).get("order") or [] if isinstance(t, dict)][:NAMING_ORDER_MAX]
        ok = {n for n, p_ in pilots.items() if isinstance(p_, dict) and p_.get("hash") and checked.get(n) == p_["hash"]}
        pend = {n: d for n, d in ((rp or {}).get("naming") or {}).items() if d}
        # the format step, kept on disk by arrtool (rename-format.json): a library whose format was set under the
        # plan's own hash stays done after later steps run, so the steps never go backwards
        fr = arrtool.read_json_quiet(os.path.join(self.state_dir, arrtool.RENAME_FORMAT))
        fr = {n: v for n, v in fr.items() if isinstance(v, dict)} if isinstance(fr, dict) else {}
        hashes = (rp or {}).get("hash") if isinstance((rp or {}).get("hash"), dict) else {}
        # ...but only when the record is not older than the preview: a preview made after Set the format that still
        # lists a diff means the format is not set any more (the owner set the old one back, as the Undo says)
        made = local_dt((rp or {}).get("made"))
        made = made.replace(microsecond=0) if made else None

        def set_since(n):
            at = local_dt((fr.get(n) or {}).get("at"))
            return bool(made and at and at >= made)
        fset = sorted(n for n in pend if hashes.get(n) and (fr.get(n) or {}).get("hash") == hashes.get(n)
                      and set_since(n))
        return {"plan": rp, "order": order, "pilots": pilots, "checked": checked, "pilot_ok": sorted(ok),
                "pending_format": pend, "format_set": fset,
                "format_old": {n: {k: v for k, v in (r.get("old") or {}).items()
                                   if isinstance(v, (str, bool))}
                               for n, r in fr.items() if isinstance(r.get("old"), dict) and r["old"]},
                "format_at": {n: r.get("at") for n, r in fr.items() if r.get("at")},
                "ms_search": self.ms_search_bases(),
                "run": self.page_write_state(), "auth_on": self.auth_on(),
                "sweep_busy": bool(self.sweep_alive() or self.sweep_lock_held())}

    def ms_search_bases(self):
        """[(name, address)] of the media servers set up under Settings → Integrations (http(s) only), for the pilot's
        search link"""
        out = []
        for k, label in (("plex", "Plex"), ("jellyfin", "Jellyfin"), ("emby", "Emby")):
            url = str(((self.cfg or {}).get(k) or {}).get("url") or "").rstrip("/")
            if MS_BASE_RX.match(url):
                out.append((label, url))
        return out

    def naming_format_todo(self, n):
        """True when the Naming fix's preview says library n's naming format still lacks the codec or group and it
        hasn't been set since; False when it is set (or needs nothing); None when no preview covers n"""
        try:
            st = self.naming_state()
        except Exception:
            return None
        rp = st.get("plan") or {}
        if n not in (rp.get("naming") or {}):
            return None
        return n in st["pending_format"] and n not in st["format_set"]

    def naming_refusal(self, kind, meta):
        st = self.naming_state()
        if st["plan"] is None:
            return "run rename-plan first (it only reads)"
        if kind == "rename-pilot":
            i = meta.get("i")
            if not isinstance(i, int) or not 0 <= i < len(st["order"]):
                return "pick a title from the list"
        if kind == "rename-batch":
            if meta.get("limit") not in NAMING_BATCHES:
                return f"a batch is {', '.join(map(str, NAMING_BATCHES))} titles"
            if not st["pilot_ok"]:
                return ("rename a pilot and tick that you checked it in your media server first: nothing is renamed "
                        "in bulk before that")
        return None

    def naming_pilot_files(self, i):
        """the pilot title's rename preview, for its confirm page: [{"old", "new"}] from act rename --preview (reads
        only), or None when it can't be read"""
        try:
            t = self.naming_state()["order"][i]
            p, rc = self.act_preview({"do": "rename", "instance": str(t.get("instance") or ""),
                                      "item": str(_int(t.get("id"))), "title": str(t.get("title") or "")[:200]})
        except (ValueError, IndexError, KeyError, RuntimeError, BlockingIOError, OSError,
                subprocess.TimeoutExpired):
            return None
        if rc != 0 or not isinstance(p, dict):
            return None
        return [x for x in p.get("files") or [] if isinstance(x, dict)][:50]

    def naming_args(self, kind, meta):
        if kind == "rename-plan":
            return ["rename-plan"]
        if kind == "rename-format":
            return ["rename-apply", "--set-format", "--apply"]
        st = self.naming_state()
        if kind == "rename-pilot":
            t = st["order"][meta["i"]]
            return ["rename-apply", f"--pilot={t['title']}", "--only", t["instance"], "--apply"]
        if kind == "rename-batch":
            return ["rename-apply", "--affected", "--limit", str(meta["limit"]), "--only"] + st["pilot_ok"] + \
                ["--apply", "--understood"]
        raise ValueError("unknown naming step")

    def naming_pilot_checked(self, instance):
        """the owner ticked "I checked the pilot": record it for the format that pilot was renamed under"""
        st = self.naming_state()
        p_ = st["pilots"].get(instance)
        if not isinstance(p_, dict) or not p_.get("hash"):
            raise ValueError("no pilot renamed in that library yet")
        cur = dict(st["checked"])
        cur[instance] = p_["hash"]
        arrtool.write_json_atomic(os.path.join(self.state_dir, RENAME_CHECKED), cur)
        self.log("service").write(f"{self.clock():%m-%d %H:%M} the owner checked the rename pilot in {instance} "
                                  f"({str(p_.get('title'))[:80]})\n")

    def tiers_diff(self):
        """how the old full copy in /config (while in use) differs from the image's tiers: [(group, image position,
        copy position)]"""
        if not self.tiers_legacy():
            return None
        a, b = self._read_json(IMAGE_TIERS), self._read_json(self.tiers_copy)
        if a == b:
            return []
        groups = set()
        for d in (a, b):
            for t in d["x265_tiers"].values():
                groups.update(t["names"])
            for k, lst in d["x264_groups"].items():
                groups.update(lst)
            groups.update(d["lq_groups"] + d["lq_soft"])
        out = []
        for g in sorted(groups, key=str.lower):
            pa, pb = arrtool.group_position(a, g), arrtool.group_position(b, g)
            if pa != pb:
                out.append({"group": g, "image": pa, "copy": pb})
        other = {k for k in set(a) | set(b) if k not in ("x265_tiers", "x264_groups", "lq_groups", "lq_soft")
                 and a.get(k) != b.get(k)}

        def tiers_but_names(d):
            return {k: {kk: vv for kk, vv in t.items() if kk != "names"} if isinstance(t, dict) else t
                    for k, t in d["x265_tiers"].items()}
        if tiers_but_names(a) != tiers_but_names(b):     # a tier's score, regex or label changed, not only who is in it
            other.add("x265_tiers")
        if other:
            out.append({"group": "(other sections)", "image": [], "copy": sorted(other)})
        return out

    def upstream_commands(self):
        """to make the /config copy the repo's tiers: run in your clone of the repo"""
        host = (self.cfg.get("connection") or {}).get("host")
        pre = self.exec_prefix()
        ssh = shlex.quote(f"root@{host}") if host else "root@<server>"    # the config's host, quoted for the shell
        path = shlex.quote(self.tiers_copy)           # quoted for the remote shell too
        fetch = (f"ssh {ssh} {shlex.quote(pre + ' cat ' + path)} > data/tiers.json" if pre
                 else f"cp {path} data/tiers.json")
        return [fetch, "python3 -m unittest discover -s tests && python3 tools/generate.py",
                'git add data/tiers.json dist && git commit -m "tiers: changes made in the app" && git push',
                "# once the new image runs, use the image's tiers again:",
                (f"ssh {ssh} {shlex.quote(pre + ' rm ' + path)}" if pre else f"rm {path}")]

    def plan_details(self):
        """the plan file itself, per library, with every format delete: the last lines of plan.log could cut off a long
        FORMAT DELETES block. -> dict or None"""
        pr = self.plan_result or {}
        f = pr.get("file")
        if not f or pr.get("rc") != 0:
            return None
        try:
            with open(f, encoding="utf-8") as fh:
                plan = json.load(fh)
            insts = plan["instances"]
            scored = {(d["instance"], d["id"]): d.get("scored") or [] for d in plan.get("scored_deletes") or []}
            deletes = [{"instance": n, "name": c.get("name"), "why": c.get("why"),
                        "scored": scored.get((n, c.get("id")), [])}
                       for n, inst in insts.items() for c in inst["ops"]["cf_delete"]]
            libs = [{"instance": n, "changes": arrtool.count_ops(inst["ops"]), "text": arrtool.describe(inst["ops"]),
                     "summary": plan_summary(inst["ops"]), "rows": plan_rows(inst["ops"]),
                     "mode": inst["ops"].get("mode"), "upgrades_on": plan_upgrades_on(inst["ops"]),
                     # 1.0.6 M16: a format of the owner's renamed in (adopted) is said apart from one updated
                     "updated_names": [str((u.get("body") or {}).get("name") or u.get("old_name"))
                                       for u in inst["ops"].get("cf_update") or [] if isinstance(u, dict)
                                       and not _cf_adopted(u)],
                     "renamed_names": [f"{u.get('old_name') or '?'} → {(u.get('body') or {}).get('name')}"
                                       for u in inst["ops"].get("cf_update") or [] if isinstance(u, dict)
                                       and _cf_adopted(u)],
                     "own": [o for o in inst["ops"].get("own_replaced") or [] if isinstance(o, dict)],
                     # 1.1.0 (backlog 29): the room for the owner's own formats, as the plan worked it out
                     "own_room": inst["ops"].get("own_room") if isinstance(inst["ops"].get("own_room"), dict)
                     else None,
                     # 1.1.0 (backlog 34): the setup wizard's map of the library's own formats, and the rollout
                     "map": inst["ops"].get("ladder_map") if isinstance(inst["ops"].get("ladder_map"), dict) else None,
                     "rollout": inst["ops"].get("rollout") if isinstance(inst["ops"].get("rollout"), dict) else None,
                     "pack": inst["ops"].get("pack"),
                     "notes": [str(x) for x in inst["ops"].get("notes") or [] if isinstance(x, (str, int, float))]}
                    for n, inst in insts.items()]
            foreign = [dict(f, instance=n) for n, inst in insts.items()
                       for f in inst["ops"].get("foreign_scored") or [] if isinstance(f, dict)]
        except (OSError, ValueError, KeyError, TypeError, AttributeError) as e:
            return {"error": f"cannot read the plan file: {e}", "deletes": [], "libraries": [], "foreign": []}
        return {"deletes": deletes, "libraries": libs, "foreign": foreign}

    def plan_started_at(self):
        """when the plan running now started (ISO), else None"""
        st = getattr(self, "plan_started", None)
        return iso(st) if st and self.running == "plan" else None

    def plan_nothing_state(self):
        """{"at": the last good plan's time, "nothing": it found nothing to change} (Profiles and Changes compare it with
        the profiles the Apps check read, profiles_plan_note)"""
        pr = self.plan_result or {}
        if not pr.get("at") or pr.get("rc") != 0:
            return {}
        try:
            return {"at": pr.get("at"), "nothing": plan_has_nothing(self.plan_details(), pr)}
        except Exception:                    # an odd plan file only loses the note
            return {}

    def profiles_pending(self):
        """{"n", "libs", "at"}: the managed profile settings Profiles lists as differing (profile_diffs), for Changes"""
        try:
            d = self.profiles_page()
        except Exception:                    # an odd report only loses the note
            return {}
        diffs = profile_diffs(d.get("libraries"))
        return {"n": len(diffs), "libs": len({n for n, _ in diffs}), "at": d.get("at"), "plan": d.get("plan")}

    def changes_status(self):
        with self.pending_lock:
            self._migrate_pending()
        edits = self.pending_edits()
        pr = self.plan_result or {}
        moved = self.plan_tool_moved()
        with self.lock:
            vjob = self._job_view("verify")
        return {"edits": edits, "files": sorted(self.pending_files()),
                "describe": [describe_edit(e) for e in edits],
                "plan": dict(pr, tool_moved=moved,
                             stale=bool(pr) and (pr.get("edits") != edits or bool(pr.get("config_moved")) or bool(moved)),
                             queued="plan" in self.queue, running=self.running == "plan",
                             started=self.plan_started_at(),
                             log=tail(os.path.join(self.state_dir, "logs", "plan.log"), 60)) if pr or "plan" in self.queue
                else {"queued": "plan" in self.queue, "running": self.running == "plan",
                      "started": self.plan_started_at()},
                "apply_command": self.apply_command(), "sweep_running": self.sweep_alive(),
                "apply_block": self.apply_refusal() if pr else None, "auth_on": self.auth_on(),
                "apply": dict(self.apply_result or {}, queued="apply" in self.queue, running=self.running == "apply",
                              backup=self.apply_backup_name(),
                              started=iso(self.apply_started) if getattr(self, "apply_started", None) and
                              self.running == "apply" else None,
                              config_changed=self.verify_stale(), verify_job=vjob,
                              log=tail(os.path.join(self.state_dir, "logs", "apply.log"), 60)),
                "plan_details": self.plan_details() if pr else None,
                "simulate": self.simulate() if pr else None,
                "first_apply": not os.path.exists(os.path.join(self.state_dir, "verified.json")),
                # nothing left to apply yet no config check passed (an Apply whose check after it tripped): step 3
                # offers the check's Run now
                "verify_needed": not self.read_verified().get("at"), "verify_job": vjob,
                "tiers_source": self.tiers_source(), "conversion": self.conversion_view(edits),
                "overlay_diff": self.overlay_diff(),
                "tiers_diff": self.tiers_diff(), "upstream": self.upstream_commands()
                if self.tiers_legacy() else None,
                # the libraries the plan never lists, so Changes can say why they are missing
                "read_only": readonly_libraries(self.libs()),
                # what Profiles lists as differing: said under a plan that found nothing (G1 S4)
                "profiles": self.profiles_pending() if pr else {}}

    # -- explain (the arr's own parser, via a read-only arrtool subprocess: keys never enter this process)
    def explain(self, title, instance=None, app=None):
        """app: radarr or sonarr, only that app's libraries (a pasted release from Find); with instance, ignored"""
        title = (title or "").strip()
        if not title or len(title) > 300 or any(ord(c) < 32 for c in title):
            raise ValueError("title: a release name, up to 300 characters")
        if instance and instance not in (self.cfg.get("instances") or {}):
            raise ValueError("library: not one in the config")
        if app not in (None, "radarr", "sonarr"):
            raise ValueError("app: radarr or sonarr")
        if not self.explain_lock.acquire(blocking=False):
            raise BlockingIOError(busy_words("Explain"))
        try:
            # "--title=…": a release name starting with "-" was read as an option
            args = [sys.executable, ARRTOOL] + self.flags() + ["explain", f"--title={title}", "--json"] + \
                (["--only", instance] if instance else ["--app", app] if app else [])
            r = self.explain_runner(args)
        finally:
            self.explain_lock.release()
        if r.returncode != 0:
            raise RuntimeError(stop_words(r.stdout + r.stderr, rc=r.returncode, cmd="explain"))
        return tool_json(r.stdout.strip().splitlines()[-1])

    def why_not(self, title, season=None):
        """`arrtool.py why-not --json` as a subprocess (the API keys never enter this process), one at a time with
        explain. -> its JSON; ValueError for bad input, BlockingIOError when busy, RuntimeError with the STOP line"""
        title = (title or "").strip()
        if not title or len(title) > WHY_NOT_MAX or any(ord(c) < 32 for c in title):
            raise ValueError(f"title: a movie or series name, up to {WHY_NOT_MAX} characters")
        if season not in (None, ""):
            try:
                season = int(str(season).strip())
            except ValueError:
                raise ValueError("season: a number") from None
            if not 0 <= season <= 999:
                raise ValueError("season: a number from 0 to 999")
        else:
            season = None
        if not self.explain_lock.acquire(blocking=False):
            raise BlockingIOError(busy_words("title lookup"))
        try:
            # "--title=…": a name starting with "-" is not read as an option
            args = [sys.executable, ARRTOOL] + self.flags() + ["why-not", f"--title={title}", "--json"] + \
                (["--season", str(season)] if season is not None else [])
            r = self.explain_runner(args)
        finally:
            self.explain_lock.release()
        out = r.stdout or ""
        start = next((i for i, line in enumerate(out.splitlines()) if line.startswith("{")), None)
        if r.returncode not in (0, 1) or start is None:
            raise RuntimeError(stop_words(out + (r.stderr or ""), rc=r.returncode, cmd="why-not"))
        res = tool_json("\n".join(out.splitlines()[start:]))
        if not isinstance(res, dict):
            raise RuntimeError(tool_garbled_words("why-not"))
        return res

    # -- /title: one movie or series (a read-only arrtool subprocess, like why-not: keys never enter this process)
    def title_info(self, lib, item, why=False):
        """`arrtool.py title-info` for one title -> its JSON. ValueError for a library not in the config or a bad
        id, BlockingIOError while another lookup runs, RuntimeError with the STOP line"""
        if not isinstance(lib, str) or lib not in ((self.cfg or {}).get("instances") or {}):
            raise ValueError("lib: not a library in the config")
        if ((self.cfg or {}).get("instances") or {}).get(lib, {}).get("app") not in ("radarr", "sonarr"):
            raise ValueError("lib: not a Radarr or Sonarr library")
        if not re.match(r"^[1-9]\d{0,8}\Z", str(item or "")):
            raise ValueError("id: the arr's id for the movie or series")
        if not self.explain_lock.acquire(blocking=False):
            raise BlockingIOError(busy_words("title lookup"))
        try:
            args = [sys.executable, ARRTOOL] + self.flags() + ["title-info", f"--instance={lib}", f"--item={item}"] + \
                (["--why-not"] if why else [])
            r = self.explain_runner(args)
        finally:
            self.explain_lock.release()
        if r.returncode != 0:
            raise RuntimeError(stop_words((r.stdout or "") + (r.stderr or ""), rc=r.returncode, cmd="title-info"))
        res = tool_json(((r.stdout or "").strip().splitlines() or [""])[-1])
        if not isinstance(res, dict) or res.get("instance") != lib or res.get("id") != int(item):
            raise RuntimeError(tool_garbled_words("title-info"))
        return res

    def title_context(self, lib, item, title="", year=None, app=None, ids=None):
        """what the reports already hold about one title (no arr call): its open To fix rows, queue entries, the page's
        commands for it, the upgrade ledger, the upgrade search, Leaving Soon and Plex. ids: the title's TMDB/TVDB
        ids ({"tmdbId": …}): its Keep/Efficient entries in overlay.json and those staged on Changes"""
        item = _int(item)
        low = str(title or "").lower()
        out = {"fix": [], "queue": [], "commands": [], "upgrades": [], "search": [], "leaving": [], "plex": [],
               "mismatch": [], "overlay": self.title_overlay(lib, app, ids)}
        mm = self.mismatches() if hasattr(self, "mismatches") else None
        r_ = ((mm or {}).get("instances") or {}).get(lib) if isinstance(mm, dict) else None
        if isinstance(r_, dict):
            out["mismatch"] = [x for x in r_.get("rows") or [] if isinstance(x, dict) and _int(x.get("item")) == item
                               and item > 0][:20]
        try:
            out["fix"] = [i for i in self.fix_items() if not i["ignored"] and not i.get("members")
                          and fix_ref(i) == (lib, item)]
        except Exception:
            pass
        q = self.report("queue") or {}
        for r in (q.get("rows") or []) + (q.get("delayed") or []):
            if r.get("instance") == lib and queue_item(r) == item:
                out["queue"].append(r)
        out["queue_marks"] = self.queue_marks(q.get("at"))
        rows, _ = journal_rows(self.state_dir, 1000)

        def mine(r):
            # by the library and the arr's id journaled with the command; a row journaled before the id was (no
            # "item") only when its label is exactly this title (or one of its seasons / episodes)
            if r.get("item") is not None:
                return r["item"] == item
            label = r["what"].split(": ", 1)[-1].lower()
            return bool(low) and (label == low or re.match(re.escape(low) + r" s\d", label) is not None)
        out["commands"] = [r for r in rows if r["journal"].startswith("actions-") and r["instance"] == lib and
                           r["phase"] in ("ok", "error", "unknown", "") and mine(r)][:15]
        up = ((self.report("upgrades") or {}).get("instances") or {}).get(lib) or {}
        out["upgrades"] = [dict(r, flags=upgrade_flags(r)) for r in up.get("flagged") or []
                           if isinstance(r, dict) and _int(r.get("item")) == item
                           and (upgrade_flags(r) or not _strs(r.get("flags")))]
        sr = self.report("search") or {}
        # a Skip pressed since the last search report shows at once: the live sweep-meta.json (the Skip's own
        # file, read only) says what is snoozed now
        meta = read_json_or_none(os.path.join(self.state_dir, "sweep-meta.json"))
        meta = meta if isinstance(meta, dict) else None
        now_ts = time.time()

        def live_snoozed(k):
            m = meta.get(k) if meta is not None else None
            return isinstance(m, dict) and bool(m.get("manual")) and _int(m.get("next")) > now_ts
        for k in ("give_up", "snoozed"):
            for r in sr.get(k) or []:
                if isinstance(r, dict) and key_item(r.get("key")) == (lib, item):
                    if k == "snoozed" and meta is not None and not live_snoozed(str(r.get("key"))):
                        continue                                     # woken (Stop skipping) since the report
                    out["search"].append(dict(r, list=k))
        have = {str(r.get("key")) for r in out["search"] if r.get("list") == "snoozed"}
        for k, m in sorted((meta or {}).items()):
            if isinstance(k, str) and k not in have and key_item(k) == (lib, item) and live_snoozed(k):
                out["search"].append({"key": k, "lane": m.get("lane"), "next": _int(m.get("next")), "list": "snoozed"})
        ls = read_json_or_none(os.path.join(self.state_dir, arrtool.LEAVING_SOON_REPORT))
        try:
            lsc = arrtool.leaving_soon_conf(type("M", (), {"c": self.cfg or {}})())
        except Exception:
            lsc = {}
        if lsc.get("enabled") and lib in (lsc.get("libraries") or {}) and str(title or "").strip():
            out["ls_why"] = self.cli_line(["leaving-soon", "--title", str(title).strip()[:200], "--only", lib])
        for lb in (clean_ls_report(ls) if isinstance(ls, dict) else {}).get("libraries") or []:
            if lb["instance"] == lib:
                for k in ("in", "added"):
                    out["leaving"] += [dict(x, list=k) for x in lb[k] if _int(x.get("id")) == item]
        px = self.report("plex") or {}
        # a Plex row is this title's only when it names this library, or has its title AND year in a section of the
        # app's kind (movie: Radarr, show: Sonarr). A row matched by name alone is another title's (a remake, a
        # same-named show): never shown here, and never the item a button refreshes.
        stype = {str(x.get("key")): x.get("type") for x in px.get("sections") or [] if isinstance(x, dict)}
        want = {"radarr": "movie", "sonarr": "show"}.get(app)
        for k in ("missing", "stale", "unmatched", "duplicates", "watched_lost"):
            for r in px.get(k) or [] if isinstance(px.get(k), list) else []:
                if not isinstance(r, dict):
                    continue
                if r.get("instance") is not None:
                    # a row naming this library is this title's only by its arr id, or else by its title (and its
                    # year, when both have one): plex-check's "missing" rows name the library for every title
                    if r.get("instance") == lib:
                        if r.get("item") is not None or r.get("id") is not None:
                            mine = _int(r.get("item") if r.get("item") is not None else r.get("id")) == item
                        else:
                            mine = bool(low) and str(r.get("title") or "").lower() == low and \
                                (not year or r.get("year") in (None, "") or _int(r.get("year")) == _int(year))
                        if mine:
                            out["plex"].append(dict(r, kind=k))
                    continue
                if low and str(r.get("title") or "").lower() == low and year and _int(r.get("year")) == _int(year) \
                        and want and stype.get(str(r.get("section_key"))) == want:
                    out["plex"].append(dict(r, kind=k))
        return out

    def title_overlay(self, lib, app, ids):
        """{"live": variants overlay.json lists this title in, "staged": variants staged for it on Changes}, matched
        by its TMDB (Radarr) or TVDB (Sonarr) id; empty when the id is unknown or a file can't be read"""
        out = {"live": [], "staged": []}
        idk = OVERLAY_ID.get(app)
        want = (ids or {}).get(idk) if idk else None
        if not want:
            return out
        try:
            vs = ((self.live_overlay()["instances"].get(lib) or {}).get("variants") or {})
            out["live"] = sorted(str(v) for v, lst in vs.items() if isinstance(lst, list) and
                                 any(isinstance(x, dict) and x.get(idk) == want for x in lst))
        except (OSError, ValueError, AttributeError):
            pass
        try:
            out["staged"] = sorted({str(e.get("variant")) for e in self.pending_edits()
                                    if e.get("kind") == "overlay" and e.get("instance") == lib
                                    and e.get("id_key") == idk and e.get("id") == want})
        except (OSError, ValueError):
            pass
        return out

    def title_links(self, lib, res):
        """the title's own pages elsewhere: its arr (from the fleet report's ui) and the Bazarr that follows it"""
        out = []
        a = self.arr_links().get(lib) or {}
        slug = str(res.get("slug") or "")
        if str(a.get("ui") or "").startswith(("http://", "https://")) and re.match(r"^[A-Za-z0-9._~-]{1,200}\Z", slug):
            kind = "movie" if res.get("app") == "radarr" else "series"
            out.append((f"Open in {APP_NAMES.get(res.get('app'), lib)}",
                        str(a["ui"]).rstrip("/") + f"/{kind}/{urllib.parse.quote(slug)}"))
        for b in arrtool.bazarr_confs(type("M", (), {"c": self.cfg or {}})()):
            if isinstance(b, dict) and lib in (b.get("instances") or []) and \
                    str(b.get("url") or "").startswith(("http://", "https://")):
                out.append((f"Open in {b.get('name') or 'Bazarr'}", str(b["url"]).rstrip("/") +
                            (f"/movies/{_int(res.get('id'))}" if res.get("app") == "radarr" else
                             f"/series/{_int(res.get('id'))}")))
        return out

    # -- UI extras: Find over every library, posters, Wanted, Plex now playing, the backup check
    def _ui_extras_init(self):
        global POSTER_FN, TITLE_NAME_FN, NOW_PLAYING_FN
        POSTER_FN, TITLE_NAME_FN, NOW_PLAYING_FN = self.poster_exists, self.title_name, self.now_playing
        global COPIES_KEPT_FN
        COPIES_KEPT_FN = self.copies_kept
        self.find_cache = (None, None)        # (snapshot mtime, index)
        self.find_lock = threading.Lock()
        self.extras_lock = threading.Lock()   # one Wanted read at a time
        self.wanted_cache = {}                # (lib, page, sort) -> (monotonic time, result)
        self.discover_cache = None            # (monotonic time, `arrtool.py discover` result)
        self.detect_cache = None              # (monotonic time, `arrtool.py detect-apps` result)
        self.profile_usage_cache = None       # (monotonic time, names, `arrtool.py profile-usage` result)
        self.host_hint = None                 # (monotonic time, host_suggestion() result)
        self.host_probe = probe_arr_host      # ports -> the address the arrs answer at (tests replace it)
        # url -> the status its /ping answers (no key, no redirect): the wizard's step 2 check of a typed address
        self.url_ping = lambda u: _ping_status(str(u).rstrip("/") + "/ping")
        self.wizard_lock = threading.Lock()   # the setup wizard's draft file
        self.np_lock = threading.Lock()
        self.np_cache = (None, None)          # (monotonic time, result)
        # a service built with a test runner never starts a real subprocess on its own (a Status view would)
        self.np_runner = self._run_np if isinstance(self.runner, Runner) else (
            lambda args: subprocess.CompletedProcess(args, 0, json.dumps({"plex": True, "sessions": [], "users": 0}),
                                                     ""))

    @staticmethod
    def _run_np(args):
        return subprocess.run(launch_argv(args), capture_output=True, text=True, timeout=20, cwd=HERE,
                              env=dict(os.environ, ARRTOOL_NO_NOTIFY="1"))

    def poster_exists(self, lib, item):
        p = self.poster_file_path(lib, item)
        return bool(p) and os.path.isfile(p) and not os.path.islink(p)

    def poster_file_path(self, lib, item):
        """state/posters/<lib>/<id>.jpg for a library in the config and a plain id; never a path from the request"""
        if not isinstance(lib, str) or lib not in ((self.cfg or {}).get("instances") or {}):
            return None
        if not re.match(r"^[1-9]\d{0,8}\Z", str(item or "")):
            return None
        p = arrtool.poster_path(self.state_dir, lib, int(item))
        if not p:
            return None
        root = os.path.realpath(os.path.join(self.state_dir, arrtool.POSTER_DIR))
        real = os.path.realpath(p)
        return p if real.startswith(root + os.sep) else None

    def poster_bytes(self, lib, item):
        """(bytes, content type) of a cached poster, or None: a regular file, not a link, under the poster folder,
        at most POSTER_MAX, starting with a JPEG or PNG signature"""
        p = self.poster_file_path(lib, item)
        if not p or os.path.islink(p) or not os.path.isfile(p):
            return None
        try:
            if os.path.getsize(p) > arrtool.POSTER_MAX:
                return None
            with open(p, "rb") as fh:
                data = fh.read(arrtool.POSTER_MAX + 1)
        except OSError:
            return None
        kind = arrtool.poster_kind(data)
        return (data, kind) if kind and len(data) <= arrtool.POSTER_MAX else None

    def find_index(self):
        """every title of the last audit's file list: [{lib, item, title, year, app, files, size, codec, tvdbId,
        tmdbId}], one entry per title (so it is bounded by the library's titles, not its files), cached by the
        snapshot's mtime and size. The overlay staging resolves ids from it too (_overlay_snapshot)."""
        p = os.path.join(self.state_dir, "snapshot-files.json.gz")
        try:
            st = os.stat(p)
        except OSError:
            return []
        key = (st.st_mtime_ns, st.st_size)
        with self.find_lock:
            if self.find_cache[0] == key:
                return self.find_cache[1]
        # 1.1.0: the state database's title index when it was built from this same snapshot (no 200 MB read)
        dbkey = f"{key[0]}:{key[1]}"
        got = statedb.titles(self.state_dir, dbkey)
        if got is not None:
            with self.find_lock:
                self.find_cache = (key, got)
            return got
        snap = self._files_snapshot()
        idx = collections.OrderedDict()
        for lib, d in sorted(((snap or {}).get("instances") or {}).items()):
            if not isinstance(d, dict):
                continue
            for f in d.get("files") or []:
                if not isinstance(f, dict) or _int(f.get("item")) <= 0 or not f.get("title"):
                    continue
                k = (lib, _int(f["item"]))
                t = idx.get(k)
                if t is None:
                    t = idx[k] = {"lib": lib, "item": k[1], "title": str(f["title"])[:300], "app": d.get("app"),
                                  "year": _int(f.get("year")) or None, "files": 0, "size": 0, "codec": None,
                                  "tvdbId": f.get("tvdbId"), "tmdbId": f.get("tmdbId")}
                t["files"] += 1
                t["size"] += _int(f.get("size"))
                t["codec"] = t["codec"] or f.get("codec")
                t["tvdbId"] = t["tvdbId"] or f.get("tvdbId")
                t["tmdbId"] = t["tmdbId"] or f.get("tmdbId")
        snap = None
        out = list(idx.values())
        with self.find_lock:
            self.find_cache = (key, out)
        statedb.put_titles(self.state_dir, dbkey, [dict(t, flat=find_flat(t)) for t in out])
        return out

    def _overlay_snapshot(self):
        """the snapshot's shape for resolve_overlay_title, built from the per-title find index: staging a title no
        longer loads every file of the last audit (about 1 s and 200 MB on a large library) per request"""
        inst = {}
        for t in self.find_index():
            inst.setdefault(t["lib"], {"files": []})["files"].append(t)
        return {"instances": inst}

    def find_titles(self, q, limit=None):
        """titles whose name holds every word of q -> (first `limit` hits, how many)"""
        words = find_words(q)
        if not words:
            return [], 0
        # every word starts a word of the title (or is its year); accents and punctuation ignored (find_match)
        index = self.find_index()
        # 1.1.0: the state database narrows the titles first (FTS5 trigram, or a substring scan): every find_match
        # hit holds each word in its find_flat text, so the check below still decides
        try:
            st = os.stat(os.path.join(self.state_dir, "snapshot-files.json.gz"))
            cand = statedb.search_titles(self.state_dir, f"{st.st_mtime_ns}:{st.st_size}", words) if index else None
        except OSError:
            cand = None
        hits = [t for t in (index if cand is None else cand)
                if find_match(words, f"{t['title']} {t['year'] or ''}") is not None]
        low = " ".join(words)
        hits.sort(key=lambda t: (" ".join(find_words(t["title"])) != low,
                                 not " ".join(find_words(t["title"])).startswith(low), t["title"].lower(), t["lib"]))
        return hits[:limit or FIND_MAX], len(hits)

    def audit_at(self):
        """when the last audit's file list was written (local time), or None"""
        try:
            return datetime.datetime.fromtimestamp(os.stat(os.path.join(self.state_dir, "snapshot-files.json.gz")).st_mtime)
        except (OSError, ValueError, OverflowError):
            return None

    def find_other_titles(self, q, skip=(), limit=None):
        """titles matching q that the audit's list doesn't hold (no file yet, or added since): from the queue, the
        upgrade report, To fix and the Wanted lists already read (no arr is asked). skip: {(lib, item)} already
        shown. -> [{lib, item, title, where: [page names]}], by title"""
        words = find_words(q)
        if not words:
            return []
        libs = self.libs()
        found = collections.OrderedDict()

        def add(lib, item, title, where):
            lib, title = str(lib or ""), re.sub(r"(?: ·)? S\d+E\d+\Z", "", str(title or ""))[:300]
            if not title or find_match(words, title) is None:
                return
            item = item if isinstance(item, int) and not isinstance(item, bool) and item > 0 else None
            # a row with no arr id is matched to an audit hit by its name (the year left out), so a title is never
            # listed twice
            if (lib, item) in skip or (not item and (lib, find_name_key(title)) in skip):
                return
            k = (lib, item) if item else (lib, title.lower())
            t = found.setdefault(k, {"lib": lib, "item": item, "title": title, "where": []})
            if where not in t["where"]:
                t["where"].append(where)
        qr = self.report("queue")
        for r in (qr.get("rows") or []) if isinstance(qr, dict) and isinstance(qr.get("rows"), list) else []:
            if isinstance(r, dict):
                add(r.get("instance"), r.get("movieId") or r.get("seriesId"), r.get("title"), "Queue")
        for r in recent_upgrades_feed(self.report("upgrades"), n=100000):
            add(r["instance"], r.get("item"), r["title"], "Upgrades")
        try:
            items = self.fix_items()
        except Exception:                        # noqa: BLE001  Find still answers without To fix
            items = []
        for i in items:
            ref = fix_ref(i)
            if ref and not i.get("ignored"):
                add(ref[0], ref[1], i.get("what"), "To fix")
        with self.lock:
            cached = [v[1] for v in self.wanted_cache.values()]
        for res in cached:
            for which in ("missing", "cutoff", "calendar"):
                part = res.get(which)
                rows = part.get("rows") if isinstance(part, dict) else part
                for r in rows if isinstance(rows, list) else []:
                    if isinstance(r, dict):
                        add(res.get("instance"), r.get("item"), r.get("title"), "Wanted")
        out = [t for t in found.values() if not t["lib"] or t["lib"] in libs]
        out.sort(key=lambda t: (t["title"].lower(), t["lib"]))
        return out[:limit or FIND_MAX]

    def title_name(self, lib, item):
        """"Heat (1995)" for a library and id the last audit read, else None"""
        item = _int(item)
        for t in self.find_index():
            if t["lib"] == lib and t["item"] == item:
                return t["title"] + (f" ({t['year']})" if t.get("year") else "")
        return None

    def wanted_libs(self):
        return [n for n, c in sorted(((self.cfg or {}).get("instances") or {}).items())
                if isinstance(c, dict) and c.get("app") in ("radarr", "sonarr")]

    def wanted_unlisted(self):
        """how many Radarr/Sonarr the last fleet run found that the config doesn't list (Wanted can't show them)"""
        fl = self.report("fleet") or {}
        cfg = (self.cfg or {}).get("instances") or {}
        return sum(1 for n, v in (fl.get("instances") or {}).items()
                   if isinstance(v, dict) and v.get("app") in ("radarr", "sonarr") and n not in cfg)

    def wanted_forget(self, lib=None):
        """drop the cached Wanted reads of one library (every library: None), so the next view reads the arr again"""
        with self.lock:
            for k in [k for k in self.wanted_cache if lib is None or k[0] == lib]:
                self.wanted_cache.pop(k, None)

    def wanted(self, lib, page_n=1, sort="newest"):
        """`arrtool.py wanted` for one library -> its JSON (reused for WANTED_TTL seconds). ValueError for a library
        not in the config or a sort it doesn't know, BlockingIOError while another read runs, RuntimeError with the
        STOP line"""
        if lib not in self.wanted_libs():
            raise ValueError("lib: not a Radarr or Sonarr library in the config")
        page_n = _int(page_n)
        if page_n < 1 or page_n > arrtool.WANTED_PAGES_MAX:
            raise ValueError("page: 1 or more")
        if sort not in arrtool.WANTED_SORTS:
            raise ValueError("sort: newest, oldest or title")
        now = time.monotonic()
        with self.lock:
            hit = self.wanted_cache.get((lib, page_n, sort))
        if hit and now - hit[0] < WANTED_TTL:
            return hit[1]
        if not self.extras_lock.acquire(blocking=False):
            raise BlockingIOError(busy_words("Wanted read"))
        try:
            args = [sys.executable, ARRTOOL] + self.flags() + ["wanted", f"--instance={lib}", f"--page={page_n}",
                                                                f"--sort={sort}"]
            r = self.explain_runner(args)
        finally:
            self.extras_lock.release()
        if r.returncode != 0:
            raise RuntimeError(stop_words((r.stdout or "") + (r.stderr or ""), rc=r.returncode, cmd="wanted"))
        res = tool_json(((r.stdout or "").strip().splitlines() or [""])[-1])
        if not isinstance(res, dict) or res.get("instance") != lib:
            raise RuntimeError(tool_garbled_words("wanted"))
        with self.lock:                        # two page requests may finish at once
            self.wanted_cache[(lib, page_n, sort)] = (now, res)
            for k in [k for k, v in self.wanted_cache.items() if now - v[0] >= WANTED_TTL]:
                self.wanted_cache.pop(k, None)
        return res

    def discover_arrs(self, fresh=False, host=None):
        """`arrtool.py discover` -> its JSON (reused for DISCOVER_TTL seconds unless fresh): every arr the local or SSH
        discovery finds, for Settings → Libraries → Find libraries. Read-only; never a key. BlockingIOError while another
        read runs, RuntimeError with the STOP line"""
        now = time.monotonic()
        with self.lock:
            hit = self.discover_cache
        if hit and not fresh and now - hit[0] < DISCOVER_TTL:
            return hit[1]
        if not self.extras_lock.acquire(blocking=False):
            raise BlockingIOError(busy_words("read from the apps"))
        try:
            r = self.explain_runner([sys.executable, ARRTOOL] + self.flags() + ["discover"] + host_args(host))
        finally:
            self.extras_lock.release()
        if r.returncode != 0:
            raise RuntimeError(stop_words((r.stdout or "") + (r.stderr or ""), rc=r.returncode, cmd="discover"))
        res = tool_json(((r.stdout or "").strip().splitlines() or [""])[-1])
        if not isinstance(res, dict) or not isinstance(res.get("found"), list):
            raise RuntimeError(tool_garbled_words("discover"))
        with self.lock:
            self.discover_cache = (now, res)
        return res

    def discover_cached(self):
        """the last Find libraries answer while it is still fresh, or None: shown without reading again"""
        with self.lock:
            hit = self.discover_cache
        return hit[1] if hit and time.monotonic() - hit[0] < DISCOVER_TTL else None

    def detect_apps(self, fresh=False, host=None):
        """`arrtool.py detect-apps` -> its JSON (reused for DISCOVER_TTL seconds unless fresh): the download clients,
        media servers and helpers on the server, for Settings → Integrations. Read-only; never a key. BlockingIOError
        while another read runs, RuntimeError with the STOP line"""
        now = time.monotonic()
        with self.lock:
            hit = self.detect_cache
        if hit and not fresh and now - hit[0] < DISCOVER_TTL:
            return hit[1]
        if not self.extras_lock.acquire(blocking=False):
            raise BlockingIOError(busy_words("read from the apps"))
        try:
            r = self.explain_runner([sys.executable, ARRTOOL] + self.flags() + ["detect-apps"] + host_args(host))
        finally:
            self.extras_lock.release()
        if r.returncode != 0:
            raise RuntimeError(stop_words((r.stdout or "") + (r.stderr or ""), rc=r.returncode, cmd="detect-apps"))
        res = tool_json(((r.stdout or "").strip().splitlines() or [""])[-1])
        if not isinstance(res, dict) or not isinstance(res.get("apps"), list):
            raise RuntimeError(tool_garbled_words("detect-apps"))
        with self.lock:
            self.detect_cache = (now, res)
        self.note_apps_seen(res)
        return res

    def note_apps_seen(self, res):
        """keep Look for apps' other apps (names, folders, addresses: what it already read) for Apps →
        Recommendations, past DISCOVER_TTL. Only an answer that looked for them (a server to look on) replaces it"""
        if not isinstance(res, dict) or not isinstance(res.get("helpers"), list) or res.get("error"):
            return
        keep = []
        for h in res["helpers"][:40]:
            if isinstance(h, dict) and REC_KEY_RX.match(str(h.get("key") or "")):
                keep.append({"key": str(h["key"]), "name": str(h.get("name") or "")[:60],
                             "folders": [str(f)[:100] for f in h.get("folders") or [] if isinstance(f, str)][:5],
                             "found": [{"address": str(x.get("address"))[:200]} for x in h.get("found") or []
                                       if isinstance(x, dict) and x.get("address")][:3]})
        try:
            arrtool.write_json_atomic(os.path.join(self.state_dir, APPS_SEEN_FILE),
                                      {"at": iso(self.clock()), "helpers": keep})
        except (OSError, TypeError, ValueError):
            pass                                # a page aid only: Look for apps itself still answered

    def app_recs(self):
        """Apps → Recommendations (app_recs()) from local data only: the config, the queue report, each
        Radarr/Sonarr's arr-settings snapshot, Look for apps' last answer and Check for edits' last summary"""
        libs = self.libs()
        snaps = {}
        for n, c in sorted((libs or {}).items()):
            if isinstance(c, dict) and c.get("app") in ("radarr", "sonarr") and _REC_LIB_RX.match(str(n)) and \
                    not is_archived(n, libs):
                s = read_json_or_none(os.path.join(self.state_dir, arrtool.ARR_SETTINGS_DIR, f"{n}.json"))
                if isinstance(s, dict):
                    snaps[n] = s
        seen = self.detect_cached()
        if not isinstance(seen, dict) or not isinstance(seen.get("helpers"), list):
            seen = read_json_or_none(os.path.join(self.state_dir, APPS_SEEN_FILE))   # a static answer has none
        drift = ""
        dj = self.jobs.get("drift") or {}
        try:
            if dj.get("rc") == 1 and not self.drift_stale():
                drift = str(dj.get("summary") or "")
                ws = [w for w in dj.get("writers") or [] if isinstance(w, str)] \
                    if isinstance(dj.get("writers"), list) else []
                if ws:                        # every library the whole output named (the summary keeps a few)
                    drift = "; ".join(f"{w}: another tool is probably writing" for w in ws)
        except Exception:                     # noqa: BLE001  no drift evidence then
            drift = ""
        with self.lock:
            hidden = [k[len(REC_ID_PREFIX):] for k in self.ignored if str(k).startswith(REC_ID_PREFIX)]
        return app_recs(self.cfg or {}, libs, self.report("queue"), snaps, seen, drift, hidden)

    def rec_hide(self, key, hide):
        """Apps → Recommendations' "This is mine, stop telling me" (hide True) or Show again: the page's own state
        only (the ignored map, as To fix's Hide for good), one journal row. Nothing is sent to any app"""
        if key not in REC_KEYS:
            raise ValueError("not a recommendation this page knows: reload Apps and press it again")
        rid = REC_ID_PREFIX + key
        with self.lock:
            if hide:
                self.ignored[rid] = "forever"
            else:
                self.ignored.pop(rid, None)
        self.save()
        name = (REC_TOOLS.get(key) or REC_UNKNOWN.get(key) or {}).get("name") or key
        try:
            arrtool.Journal(os.path.join(self.state_dir, "journals", f"actions-{self.clock():%Y%m%d}.jsonl")).write(
                "optimizearr", "STATE", "service.json", {"recommendation": key, "hidden": bool(hide)}, None,
                phase="ok", what=("Hide recommendation: " if hide else "Show recommendation again: ") + name)
        except OSError:
            pass                                # the hide itself is saved; the journal is the record of it
        return name

    def detect_cached(self):
        """the last Look for apps answer while it is still fresh, or None"""
        with self.lock:
            hit = self.detect_cache
        return hit[1] if hit and time.monotonic() - hit[0] < DISCOVER_TTL else None

    # ------------------------------------------------------------ the setup wizard
    def profile_usage(self, names, fresh=False, draft=None, host=None):
        """`arrtool.py profile-usage --names …` -> its JSON (reused for DISCOVER_TTL seconds for the same names unless
        fresh): each library's quality profiles and how many titles use each, for the wizard's profiles step.
        Read-only; never a key. draft: the wizard's typed addresses, read there. BlockingIOError while
        another read runs, RuntimeError with the STOP line"""
        extra = draft_url_args(draft) + host_args(host)
        names = tuple(sorted(names))
        if not names or len(names) > arrtool.PROFILE_USAGE_MAX or \
                not all(arrtool.INSTANCE_NAME_RX.match(n) and ".." not in n for n in names):
            raise ValueError("no libraries to read")
        now = time.monotonic()
        with self.lock:
            hit = self.profile_usage_cache
        if hit and not fresh and hit[1] == names and now - hit[0] < DISCOVER_TTL:
            return hit[2]
        if not self.extras_lock.acquire(blocking=False):
            raise BlockingIOError(busy_words("read from the apps"))
        try:
            r = self.explain_runner([sys.executable, ARRTOOL] + self.flags() +
                                    ["profile-usage", "--names", ",".join(names)] + extra)
        finally:
            self.extras_lock.release()
        if r.returncode != 0:
            raise RuntimeError(stop_words((r.stdout or "") + (r.stderr or ""), rc=r.returncode, cmd="profile-usage"))
        res = tool_json(((r.stdout or "").strip().splitlines() or [""])[-1])
        if not isinstance(res, dict) or not isinstance(res.get("libraries"), dict):
            raise RuntimeError(tool_garbled_words("profile-usage"))
        with self.lock:
            self.profile_usage_cache = (now, names, res)
        return res

    def profile_usage_cached(self):
        with self.lock:
            hit = self.profile_usage_cache
        return hit[2] if hit and time.monotonic() - hit[0] < DISCOVER_TTL else None

    def wizard_path(self):
        return os.path.join(self.state_dir, WIZARD_FILE)

    def wizard_load(self):
        """the wizard's state file, cleaned (wizard_clean: names, addresses, choices; never a key) or {}"""
        try:
            with open(self.wizard_path(), encoding="utf-8") as fh:
                raw = json.load(fh)
        except (OSError, ValueError):
            return {}
        return wizard_clean(raw, self.cfg if isinstance(self.cfg, dict) else None)

    def wizard_store(self, d):
        """write the wizard's state, cleaned first: only this page's own state file"""
        d = wizard_clean(d, self.cfg if isinstance(self.cfg, dict) else None)
        with self.wizard_lock:
            tmp = self.wizard_path() + ".tmp"
            with open(tmp, "w", encoding="utf-8") as fh:
                json.dump(d, fh, indent=1)
            os.replace(tmp, self.wizard_path())
        return d

    def wizard_auto_open(self):
        return wizard_auto_open(self.cfg or {}, self.wizard_load())

    def host_suggestion(self):
        """for a local connection with no server address: the one the arrs answer /ping at from this container
        (probe_arr_host: the default gateway, then 127.0.0.1; no key), read at most every HOST_HINT_TTL seconds,
        or None"""
        con = (self.cfg or {}).get("connection") if isinstance((self.cfg or {}).get("connection"), dict) else {}
        if con.get("method") != "local" or con.get("host") or not con.get("appdata"):
            return None
        with self.lock:
            hit = getattr(self, "host_hint", None)
        if hit and time.monotonic() - hit[0] < HOST_HINT_TTL:
            return hit[1]
        ports = {}
        try:
            seed_arrs(str(con["appdata"]), ports) if os.path.isdir(str(con["appdata"])) else None
            h = self.host_probe([ports[n] for n in sorted(ports)]) if ports else None
        except Exception:                                   # noqa: BLE001  only a suggestion
            h = None
        with self.lock:
            self.host_hint = (time.monotonic(), h)
        return h

    def wizard_current(self):
        """(state, draft): the saved draft once the wizard was started, else one that says what the config says now"""
        st = self.wizard_load()
        d = st.get("draft") or {}
        if not d.get("started"):
            d = wizard_draft_from_config(self.cfg or {}, PRIVATE_TRACKERS_ID in (self.ignored or {}))
        return st, d

    def wizard_context(self):
        """what the wizard's pages read besides the draft: the config, the last Find libraries / Look for apps /
        profile lookups (only what was already read; nothing is read here), the indexer names and the login state"""
        cfg = self.cfg or {}
        return {"cfg": cfg, "found": self.discover_cached(), "detected": self.detect_cached(),
                "host_hint": self.host_suggestion() if self.auth_on() else None,
                "usage": self.profile_usage_cached(), "indexers": self.indexer_names(),
                "private_indexers": self.private_indexer_names(),
                "auth": self.auth_on(), "token": bool(self.token), "staged": bool(self.pending_edits()),
                "staged_n": len(self.pending_edits() or []),
                "setup_code_path": self.setup_code_path() if not self.auth_on() else None,
                "no_trackers": PRIVATE_TRACKERS_ID in (self.ignored or {}),
                **self.arr_dl_kinds(),
                "key_rows": self.key_rows() if self.auth_on() else [],
                "app_slots": self.wizard_app_slots((self.wizard_load() or {}).get("draft") or {})
                if self.auth_on() else [],
                "app_slots_unpicked": self.wizard_app_slots_unpicked((self.wizard_load() or {}).get("draft") or {})
                if self.auth_on() else [],
                "lib_keys": self.wizard_lib_keys() if self.auth_on() else {},
                "key_errs": dict(getattr(self, "wizard_key_errs", None) or {}),
                "public_indexers": self.public_indexer_names(),
                # 1.0.7: the Folders a blank card could have (shown on step 5 with a link to the card)
                "folder_sug": folder_suggestions(getattr(self, "state_dir", None), cfg), **self.wizard_reach()}

    def wizard_reach(self):
        """{"reach": {library: why the last Apps check couldn't read it}, "reach_at": that check's time, "prowlarr_read":
        the Apps check read Prowlarr}: from its last report, nothing is read here (step 2's rows and step dot, step 5's
        Prowlarr row)"""
        fl = self.report("fleet") or {}
        if not isinstance(fl, dict):
            return {"reach": {}, "prowlarr_read": False}
        errs = fl.get("connect_errors") if isinstance(fl.get("connect_errors"), dict) else {}
        insts = _wiz_insts(self.cfg or {})
        # a damaged or old report (not a list, odd items) marks nothing, rather than failing every step
        names = fl.get("unreachable") if isinstance(fl.get("unreachable"), list) else []
        reach = {n: str(errs.get(n) or "") for n in names if isinstance(n, str) and n in insts}
        pr = fl.get("prowlarr")
        at = fl.get("at") if isinstance(fl.get("at"), str) else None
        return {"reach": reach, "reach_at": at, "prowlarr_read": isinstance(pr, dict) and not pr.get("error")}

    def arr_dl_kinds(self):
        """{"arr_dl_kinds": the download client kinds Radarr's and Sonarr's own download clients use, "arr_dl_read":
        whether the Apps check has read them}: from its last report, nothing is read here"""
        fl = self.report("fleet") or {}
        insts = fl.get("instances") if isinstance(fl, dict) and isinstance(fl.get("instances"), dict) else {}
        rows = [r for r in insts.values() if isinstance(r, dict) and isinstance(r.get("dl_kinds"), list)]
        kinds = sorted({k for r in rows for k in r["dl_kinds"] if k in arrtool.ARR_DL_IMPL})
        return {"arr_dl_kinds": kinds, "arr_dl_read": bool(rows)}

    def wizard_lib_keys(self):
        """step 2's key column: per library in the config, its key variable, the key's state for the address
        the draft has for it ("saved" when a key is saved for exactly that address) and its last test there"""
        try:
            state, draft = self.wizard_current()
            urls = wizard_draft_urls(draft, self.cfg or {})
            wcfg = wizard_cfg(self.cfg or {}, urls)
            store = self._store()
        except (ValueError, OSError):
            return {}
        tests = state.get("keytest") or {}
        out = {}
        man = {m["name"]: m for m in (draft or {}).get("manual") or [] if isinstance(m, dict)}
        wcfg = wizard_cfg(wcfg, None, list(man.values()))
        for n, i in _wiz_insts(wcfg).items():
            env = self.key_env_for("arr", n) or (man.get(n) or {}).get("env")
            if not env:
                continue
            t = tests.get(n) or {}
            here = t.get("url") == str(i.get("url") or "")
            out[n] = {"env": env, "state": arrtool.saved_key_state(wcfg, store, env),
                      "test": t.get("ok") if here else None, "test_at": t.get("at") if here else None}
        return out

    def wizard_key_test(self, name, value, draft):
        """step 2's Save and test for one library: the typed key (if any) saved for the address typed for it,
        then tested at that address. -> (ok, words, address tested)"""
        urls = wizard_draft_urls(draft, self.cfg or {})
        # a library added by hand on this step: its key goes through the same save and test, for its own address
        man = wizard_manual(draft, self.cfg or {}, name)
        env = man["env"] if man else self.key_env_for("arr", name)
        if not (man or name in _wiz_insts(self.cfg)) or not env:
            raise ValueError(f"{str(name)[:60]}: not a library on this step with a key variable")
        prev = None
        if value:
            # a typed key is kept only if its test passes; a refused one puts back the key saved before (or
            # none), so a working key never goes because of a typo
            with self.secrets_lock:
                prev = copy.deepcopy(((self._store().get("keys") or {}).get(env)))
            self.save_key(env, value, draft=urls, **({"manual": man} if man else {}))
        ok, lines = self.test_key(env, draft=urls, **({"manual": man} if man else {}))
        words = key_test_words(lines)
        if value and not ok:
            with self.secrets_lock:
                d = self._store()
                keys = d.setdefault("keys", {})
                if prev:
                    keys[env] = prev
                else:
                    keys.pop(env, None)
                self._save_store(d)
            self.log("service").write(f"{self.clock():%m-%d %H:%M} {env}: the typed key failed its test and was not "
                                      "kept\n")
            # the library's name, what happened to the typed key, then the test's own sentence (its label left out:
            # the name already says which)
            said = _KEY_FAILED_LEAD_RX.sub("", words or "", count=1) or "Its test failed."
            words = (f"{name}: the typed key wasn't kept" + ("; the one saved before is unchanged. " if prev else
                                                             ", and no key is saved for it yet. ") + said)
        if ok and name not in urls and not man:
            self.after_key_ok()            # the config's own address: the jobs can use it now
        url = str((wizard_cfg(self.cfg or {}, urls, [man] if man else None).get("instances") or {}).get(name, {})
                  .get("url") or "")
        return ok, words, url

    def wizard_save(self):
        """the wizard's Save: one write of Optimizearr's own config through save_config (the model check, the copy
        in state/config-backups, the reload), then the read-only first look (Apps check, audit, a plan). Never an
        arr write and never a writer switch: wizard_forms only uses Settings sections that refuse them."""
        d = self.wizard_load()
        if not d.get("draft"):
            raise ValueError("the wizard has nothing to save: start it again")
        forms = wizard_forms(d["draft"], self.cfg or {})
        noted = PRIVATE_TRACKERS_ID in (self.ignored or {})
        if not forms and not wizard_notes_no_trackers(d["draft"], noted):
            raise ValueError("nothing to change: the config already says all of this")

        def mutate(c):
            for f in forms:
                m, _what = config_mutation(f, c)
                m(c)
        changed = self.save_config(mutate, "the setup wizard") if forms else False
        self.wizard_drop_unused_keys(d.get("appkeys") or [])
        if wizard_notes_no_trackers(d["draft"], noted):
            self.ignore_fix(PRIVATE_TRACKERS_ID, "forever")
        started = []
        for job in WIZARD_FIRST_LOOK:
            try:
                self.run_now(job, every=0)
                started.append(job)
            except ValueError:
                pass
        self.queue_plan()
        if any(t.get("ok") for t in (d.get("keytest") or {}).values()):
            # keys tested on step 2 are live now: what stopped on a missing key runs again (or reads as stale)
            self.after_key_ok()
        # 1.0.7: the wizard done, the config check runs by itself (read-only, queued after the plan as Run now
        # queues it; never marked passed without running). A pass clears the upgrade search's hold as any check
        # does: if the search is on (and Report only off, its safety checks clear) it starts then, by its own rules.
        # Before any check has passed, a failure here is no push (it is expected before Apply): the done page and
        # Setup say it
        try:
            first = not self.read_verified().get("at")
            self.run_now("verify", every=0)
            started.append("verify")
            if first:
                self.verify_quiet_once = True
        except ValueError:
            pass
        d = dict(d, done_at=iso(self.clock()), dismissed=False, draft={}, step=1, started=started, appkeys=[],
                 warned=[], typed=None)
        self.wizard_store(d)
        return changed

    def now_playing(self, wait=False):
        """Plex's, Jellyfin's and Emby's now playing (titles and a user count), at most NOW_PLAYING_TTL old. Read in
        the background: a page gets the last answer at once (None before the first). wait: read now (tests, the
        confirm page)"""
        if not any(isinstance((self.cfg or {}).get(k), dict) and (self.cfg or {})[k].get("url")
                   for k in ("plex", "jellyfin", "emby")):
            return None
        at, res = self.np_cache
        if at is not None and time.monotonic() - at < NOW_PLAYING_TTL:
            return res
        if wait:
            self._np_refresh()
        elif not self.np_lock.locked():
            threading.Thread(target=self._np_refresh, daemon=True, name="now-playing").start()
        return self.np_cache[1]

    def _np_refresh(self):
        if not self.np_lock.acquire(blocking=False):
            return
        try:
            r = self.np_runner([sys.executable, ARRTOOL] + self.flags() + ["now-playing"])
            res = tool_json(((r.stdout or "").strip().splitlines() or [""])[-1]) if r.returncode == 0 else None
            if not isinstance(res, dict):
                res = {"plex": True, "sessions": [], "users": 0, "error": f"now-playing failed (exit {r.returncode})"}
            self.np_cache = (time.monotonic(), res)
        except Exception as e:
            self.np_cache = (time.monotonic(), {"plex": True, "sessions": [], "users": 0,
                                                "error": SECRET_RX.sub("[redacted]", str(e))[:200]})
        finally:
            self.np_lock.release()

    def backup_check(self):
        return clean_backup_check(read_json_or_none(os.path.join(self.state_dir, arrtool.BACKUP_CHECK_REPORT)))

    def commands_sent(self, keep=None):
        """{(library, id): newest actions-journal row} of the page's commands in the last `keep` seconds"""
        rows, _ = journal_rows(self.state_dir, 500)
        now = self.clock()
        out = {}
        for r in rows:
            if not str(r.get("journal") or "").startswith("actions-") or r.get("item") is None or \
                    r.get("phase") not in ("ok", "error", "unknown"):
                continue
            at = local_dt(r.get("at"))
            if not at or (now - at).total_seconds() > (keep or COMMAND_SENT_KEEP):
                continue
            k = (r.get("instance"), _int(r.get("item")))
            if k not in out or str(r.get("at")) > str(out[k].get("at")):
                out[k] = r
        return out

    # -- /tiers: the ladder, offline from the tier data and the config (arrtool's own Builder; no arr call)
    def tier_ladder(self, lib=None):
        model = self.load_model()
        tiered = [n for n, c in model.c["instances"].items() if c.get("mode") == "tiered"]
        if lib not in tiered:
            lib = tiered[0] if tiered else None
        stamp = tuple(os.path.getmtime(p) if os.path.exists(p) else 0
                      for p in (model.data_path, self.config_path, self.overlay_path, self.moves_path))
        key = (lib, stamp)
        with self.whatif_lock:
            if key not in self.ladder_cache:
                if len(self.ladder_cache) > 10:
                    self.ladder_cache.clear()
                self.ladder_cache[key] = tier_ladder_rows(model, lib) if lib else None
            rows = self.ladder_cache[key]
        # a group that is the only one in its x265 rank can't be moved (move_refusal): its chip says so, no link
        sole = {}
        ld = model.d_for(lib) if lib else model.d                # the library's own rank moves laid on
        for k, tt in ld["x265_tiers"].items():
            for g in tt.get("names") or []:
                if isinstance(g, str) and k in arrtool.sole_group_ranks(ld, g):
                    sole[g.lower()] = tt.get("cf") or k
        allv = [v for v in ("Efficient", "Lossless", "Keep") if v in model.d.get("variants", {})]
        ic = model.c["instances"].get(lib) or {} if lib else {}
        return {"library": lib, "libraries": tiered, "rows": rows, "sole": sole,
                "variants": allv, "notes": variant_notes(model.d, rows),
                # the library's own copies (Per-title copies on Settings → Libraries) and its scored profiles: the
                # page shows only those columns, each named after its profile; the rest fold
                "own": ladder_own_variants(ic, allv), "profiles": ladder_profiles(ic)}

    # -- Ranks → Legacy labels: where each label sits, and placing it (stages the usual score override)
    def _legacy_ladders(self, model):
        """{library: legacy_ladder} for each library a score override may change a legacy label in (Managed only:
        change_choices; never a Read only or Language guards only one), cached per config and data stamp"""
        keys = legacy_label_keys(model.d)
        libs = [n for n, c in model.c["instances"].items() if c.get("mode") == "tiered"
                and set(keys) & set(arrtool.score_override_keys(model.d, c) or ())]
        stamp = tuple(os.path.getmtime(p) if os.path.exists(p) else 0
                      for p in (model.data_path, self.config_path, self.moves_path))
        with self.whatif_lock:
            c = getattr(self, "_legacy_cache", None)
            if not c or c[0] != stamp:
                c = (stamp, {})
                self._legacy_cache = c
            for n in libs:
                if n not in c[1]:
                    c[1][n] = legacy_ladder(model, n)
            return collections.OrderedDict((n, c[1][n]) for n in libs)

    def _staged_scores(self):
        """{(library, key): value} of the score overrides staged on Changes (None: its removal is staged)"""
        return {(e.get("instance"), e.get("key")): e.get("value") for e in self.pending_edits()
                if e.get("kind") == "score"}

    def legacy_view(self, lib=None):
        """the Legacy labels block on Ranks: each label's score in every Managed library (default, your override,
        staged), where it sits on lib's ladder, the placements lib's ladder offers, and what the preset would stage.
        Offline: the rank data and the config, no arr call. {} when no library can take a legacy override"""
        model = self.load_model()
        lads = self._legacy_ladders(model)
        if not lads:
            return {}
        lib = lib if lib in lads else next(iter(lads))
        labels = legacy_label_keys(model.d)
        shipped = model.d["scores"]
        staged = self._staged_scores()
        rows = []
        for k, (cf, tag) in labels.items():
            per = collections.OrderedDict()
            for n, L in lads.items():
                ov = (model.c["instances"][n].get("score_overrides") or {})
                per[n] = {"score": L["scores"].get(k), "override": k in ov,
                          "staged": (n, k) in staged, "staged_value": staged.get((n, k))}
            L = lads[lib]
            fixed = k in LEGACY_FIXED_KEYS
            where = (LEGACY_FIXED_WORDS if fixed and L["scores"].get(k) is not None else
                     legacy_where_words(L["scores"].get(k), L["levels"], L["cutoff"], L["gap"]))
            if per.get(lib, {}).get("staged") and not fixed:
                # S6: a place staged on Changes: where it will sit once applied (the staged score; a staged removal
                # is the default score), not the score it has today
                sv = per[lib]["staged_value"]
                sv = shipped.get(k) if sv is None else sv
                where = "staged: " + legacy_where_words(sv, L["levels"], L["cutoff"], L["gap"]).replace(
                    "sits above", "will sit above", 1) + " once applied"
            rows.append({"key": k, "name": cf, "tag": tag, "default": shipped.get(k), "libs": per, "fixed": fixed,
                         "where": where})
        L = lads[lib]
        opts = [(f"above:{lv['keys'][0]}", f"just above {lv['name']}",
                 legacy_place_score(L["levels"], f"above:{lv['keys'][0]}", L["cutoff"], L["gap"])) for lv in L["levels"]]
        opts += [(f"below:{lv['keys'][0]}", f"just below {lv['name']}",
                  legacy_place_score(L["levels"], f"below:{lv['keys'][0]}", L["cutoff"], L["gap"])) for lv in L["levels"]]
        other = [n for n, c in model.c["instances"].items() if c.get("app") in ("radarr", "sonarr") and n not in lads]
        return {"library": lib, "libraries": list(lads), "labels": rows, "options": opts, "cutoff": L["cutoff"],
                "gap": L["gap"], "large": L["large"], "preset": self._legacy_preset(model, lads, staged),
                "preset_at": next((lv["name"] for lv in L["levels"] if LEGACY_PRESET_AT in lv["keys"]), None),
                "others": other}

    @staticmethod
    def _legacy_preset(model, lads, staged):
        """Prefer legacy files over low ranks: [(library, key, score now, new score)] for each preset label whose
        score (staged, else live) is under just above Tier 7 on its library. It only raises: a label already higher
        (LEGACY265 at the cutoff, LEGACY264HQ like Large x264) is left as it is"""
        out = []
        keys = legacy_label_keys(model.d)
        for n, L in lads.items():
            if _legacy_level_of(L["levels"], LEGACY_PRESET_AT) is None:
                continue
            to = legacy_place_score(L["levels"], f"above:{LEGACY_PRESET_AT}", L["cutoff"], L["gap"])
            for k in LEGACY_PRESET_KEYS:
                if k not in keys or L["scores"].get(k) is None:
                    continue
                now = staged.get((n, k)) if staged.get((n, k)) is not None else (
                    model.d["scores"][k] if (n, k) in staged else L["scores"][k])
                if isinstance(now, int) and now < to:
                    out.append((n, k, now, to))
        return out

    def stage_legacy(self, key, instance, place):
        """Ranks → Legacy labels: stage the score that puts one label where `place` says (legacy_place_score), in one
        Managed library or ("*") each one that uses the label. Each goes through stage() as kind "score", the same
        edit, checks and file as Changes → Score override. A score equal to the shipped default stages the override's
        removal (or nothing, when there is none). -> [staged-change words]"""
        model = self.load_model()
        labels = legacy_label_keys(model.d)
        if key not in labels:
            raise ValueError("Label: pick one of the legacy labels on Ranks.")
        if key in LEGACY_FIXED_KEYS:
            raise ValueError(f"{labels[key][1]} marks files to be replaced: its score stays below every rank, so it "
                             "has no place to pick. Nothing was staged.")
        if not LEGACY_PLACE_RX.match(str(place or "")):
            raise ValueError("Place: pick one of the places in the list.")
        lads = self._legacy_ladders(model)
        if instance == "*":
            libs = [n for n, L in lads.items() if L["scores"].get(key) is not None]
            if not libs:
                raise ValueError(f"no Managed library uses {labels[key][1]}: nothing was staged")
        else:
            if instance not in lads:
                raise ValueError("Library: pick one of your Managed libraries. Read only and Language guards only "
                                 "libraries keep their own scores.")
            libs = [instance]
        todo = []
        for n in libs:
            L = lads[n]
            try:
                v = legacy_place_score(L["levels"], place, L["cutoff"], L["gap"])
            except ValueError:
                if instance != "*":
                    raise
                continue                        # a rank another library's ladder doesn't have: that one is skipped
            todo.append((n, v))
        if not todo:
            raise ValueError("that rank isn't on any library's ladder: nothing was staged")
        return self._stage_scores(key, [(n, v, place) for n, v in todo], model)

    def stage_legacy_preset(self, instance):
        """the Prefer legacy files over low ranks preset: what legacy_view's preset lists, for one library or "*",
        staged the same way. -> [staged-change words]"""
        model = self.load_model()
        lads = self._legacy_ladders(model)
        if instance != "*" and instance not in lads:
            raise ValueError("Library: pick one of your Managed libraries. Read only and Language guards only "
                             "libraries keep their own scores.")
        rows = [r for r in self._legacy_preset(model, lads, self._staged_scores()) if instance in ("*", r[0])]
        if not rows:
            raise ValueError("every legacy label there already ranks above x265 Tier 7: nothing was staged")
        out = []
        with self.pending_lock:
            before = self.pending_edits()
            try:
                for k in dict.fromkeys(r[1] for r in rows):
                    out += self._stage_scores(k, [(n, to, f"above:{LEGACY_PRESET_AT}") for n, kk, _, to in rows
                                                  if kk == k], model)
            except (ValueError, arrtool.Abort):
                self._write_pending(before)
                raise
        return out

    def _stage_scores(self, key, todo, model):
        """[(library, score or None, place)] staged as score overrides of key, all or none (a refusal puts the staged
        list back as it was). -> [words]"""
        out = []
        with self.pending_lock:
            before = self.pending_edits()
            staged = {(e.get("instance"), e.get("key")) for e in before if e.get("kind") == "score"}
            try:
                for n, v, place in todo:
                    has = key in (model.c["instances"][n].get("score_overrides") or {})
                    if v is None or v == model.d["scores"].get(key):
                        if has:
                            e = {"kind": "score", "instance": n, "key": key, "value": None}
                        elif (n, key) in staged:      # only a staged one: it comes off the list
                            self._write_pending([x for x in self.pending_edits()
                                                 if self._edit_key(x) != ("score", "", n, key)])
                            out.append(f"{n}: {score_key_word(key)} back to its default "
                                       f"({fmt_n(model.d['scores'].get(key))})")
                            continue
                        else:
                            out.append(f"{n}: {score_key_word(key)} is at its default already")
                            continue
                    else:
                        e = {"kind": "score", "instance": n, "key": key, "value": v, "place": place}
                    edits = self._stage(e)
                    mine = [x for x in edits if self._edit_key(x) == self._edit_key(e)]
                    out.append(describe_edit(mine[-1]) if mine else describe_edit(e))
            except (ValueError, arrtool.Abort):
                self._write_pending(before)
                raise
        return out

    # -- Ranks → Organize: one library's ladder with the owner's own ranks, the cutoff lines and before / after counts
    def organizer_libs(self):
        """the Managed libraries the Organize page shows (their ranks are planned); [] when the config doesn't load"""
        try:
            return [n for n, c in self.load_model().c["instances"].items() if c.get("mode") == "tiered"]
        except Exception:
            return []

    def _organizer_staged(self):
        """(the staged Model, the staged edits) when something is staged, else (None, [])"""
        edits = self.pending_edits()
        if not edits:
            return None, []
        with self.pending_lock:
            return self._staged_model(edits), edits

    def organizer_view(self, lib=None):
        """the Organize page's data for one Managed library, offline (no arr call): every row of its ladder (this
        version's ranks, its legacy labels, the owner's own ranks) by score, best first, with the staged score beside
        the live one; each scored profile's cutoff (the arr's, from the last Apps check, and the one Apply sets);
        the files on each row and under each cutoff, now and with the staged changes (the last audit's snapshot)"""
        model = self.load_model()
        libs = [n for n, c in model.c["instances"].items() if c.get("mode") == "tiered"]
        if lib not in libs:
            lib = libs[0] if libs else None
        if lib is None:
            return {"library": None, "libraries": []}
        try:
            staged, edits = self._organizer_staged()
        except (arrtool.Abort, ValueError, OSError, KeyError, TypeError) as e:
            staged, edits = None, []
            stage_err = arrtool.redact(e)
        else:
            stage_err = None
        if staged is not None and (staged.inst(lib) or {}).get("mode") != "tiered":
            staged = None                          # a staged change makes it Read only: nothing of it to compare
        snap = os.path.join(self.state_dir, "snapshot-files.json.gz")
        stamp = tuple(os.path.getmtime(x) if os.path.exists(x) else 0 for x in
                      (snap, model.data_path, self.config_path, self.overlay_path, self.moves_path,
                       os.path.join(self.pending_dir, "pending.json"),
                       os.path.join(self.state_dir, REPORTS["fleet"])))       # the cutoffs come from the Apps check
        key = ("organize", lib, stamp)
        with self.whatif_lock:
            got = self.ladder_cache.get(key)
        if got is None:
            got = self._organizer_compute(model, staged, lib)
            with self.whatif_lock:
                if len(self.ladder_cache) > 10:
                    self.ladder_cache.clear()
                self.ladder_cache[key] = got
        out = dict(got, library=lib, libraries=libs, staged_count=len(edits), stage_error=stage_err,
                   staged_here=[describe_edit(e) for e in edits if e.get("instance") in (None, lib)
                                and e.get("kind") in ("move", "score", "ctier", "convert")])
        return out

    def _organizer_compute(self, model, staged, lib):
        b = arrtool.Builder(model, lib)
        R = b.build()
        L = legacy_ladder(model, lib)
        Rs = arrtool.Builder(staged, lib).build() if staged is not None else None
        Ls = legacy_ladder(staged, lib) if staged is not None else None
        d = model.d_for(lib)
        rows = organizer_rows(d, R, b.cfg, L)
        rows_s = organizer_rows(staged.d_for(lib), Rs, arrtool.Builder(staged, lib).cfg, Ls) \
            if staged is not None else None
        # the staged score beside the live one, row by row (a row only one side has is new or going)
        if rows_s is not None:
            by = {r["cf"]: r for r in rows_s}
            for r in rows:
                x = by.pop(r["cf"], None)
                r["after"] = x["score"] if x else None
                r["gone"] = x is None
            for x in by.values():
                rows.append(dict(x, score=None, after=x["score"], new=True))
        # one key for the order and the cutoff lines: the score once the staged changes are applied (what the
        # arrows show), else the live one (a row that goes keeps its live place)
        rows.sort(key=lambda r: -(r["after"] if r.get("after") is not None else
                                  r["score"] if r["score"] is not None else -10 ** 9))
        cuts = organizer_cutoffs(self.report("fleet"), lib, b.cfg, R, model.d)
        files = ((self._files_snapshot().get("instances") or {}).get(lib) or {}).get("files") or []
        now = arrtool.ladder_file_scores(model, lib, files) if files else []
        after = arrtool.ladder_file_scores(staged, lib, files) if files and staged is not None else None
        count = collections.Counter(lb for lb, _, _ in now)
        count_s = collections.Counter(lb for lb, _, _ in after) if after is not None else None
        for r in rows:
            r["files"] = count.get(r["cf"], 0)
            r["files_after"] = count_s.get(r["cf"], 0) if count_s is not None else None
        for c in cuts:
            c["below"] = sum(1 for _, sc, pr in now if pr in c["profiles"] and sc < c["arr"])
            c["below_after"] = (sum(1 for _, sc, pr in after if pr in c["profiles"] and sc < (c["after"] if c["after"] is not None else c["arr"]))
                                if after is not None else None)
            c["files"] = sum(1 for _, _, pr in now if pr in c["profiles"])
        L_ = Ls or L
        places = organizer_places(L_)
        return {"rows": rows, "cutoffs": cuts, "places": places, "cutoff": L["cutoff"], "gap": L["gap"],
                "levels": L_["levels"], "files_total": len(now), "files_at": (self._files_snapshot() or {}).get("at"),
                "fleet_at": (self.report("fleet") or {}).get("at"), "staged": staged is not None,
                "own": organizer_own(Rs if Rs is not None else R,
                                     (arrtool.Builder(staged, lib) if staged is not None else b).custom_tiers())}

    # -- the owner's own ranks (custom_tiers): the Organize page's gate, POST /changes/custom-tier
    def _ctier_live(self, lib):
        """the library's own ranks as the staged config has them (the live ones when nothing is staged)"""
        cfg = self.materialize(self.pending_edits())[1]
        ic = (cfg.get("instances") or {}).get(lib) or {}
        cts = ic.get("custom_tiers")
        return [ct for ct in cts if isinstance(ct, dict)] if isinstance(cts, list) else []

    def custom_tier_request(self, f):
        """the Organize page's form, checked, as what staging it would do: {do, instance, key, value (the new entry,
        None for a removal), moves: [(group, where its rank data has it)], where (words)}. ValueError in words for
        anything the gate refuses; nothing is written here"""
        do = str(f.get("do") or "")
        if do not in CTIER_DO:
            raise ValueError(STALE_FORM)
        lib = str(f.get("instance") or "")
        model = self.load_model()
        if (model.inst(lib) or {}).get("mode") != "tiered":
            raise ValueError("Library: pick one of your Managed libraries. Your own ranks are only for a Managed "
                             "library (a Read only or Language guards only library keeps its own formats). Nothing "
                             "was staged.")
        have = self._ctier_live(lib)
        key = str(f.get("key") or "")
        cur = next((ct for ct in have if str(ct.get("name") or "").lower() == key.lower()), None) if key else None
        if do != "add" and cur is None:
            raise ValueError(f"{lib} has no rank of yours named {key[:40] or '(none)'} (staged or live): open the "
                             "Organize page again. Nothing was staged.")
        if do == "add" and len(have) >= arrtool.CUSTOM_TIERS_MAX:
            raise ValueError(f"{lib} has {arrtool.CUSTOM_TIERS_MAX} ranks of yours already, the most a library "
                             "takes: remove one first. Nothing was staged.")
        out = {"do": do, "instance": lib, "key": (cur or {}).get("name") or "", "moves": [], "old": cur}
        if do == "remove":
            out["value"] = None
            return out
        with self.pending_lock:
            lad = legacy_ladder(self._staged_model(self.pending_edits()) if self.pending_edits() else model, lib)
        new = dict(cur or {})
        if do in ("add", "edit"):
            name = str(f.get("name") or "").strip()
            if not arrtool.CUSTOM_TIER_NAME_RX.match(name):
                raise ValueError("Name: 1 to 40 letters, digits, spaces and . _ + - ( ), starting with a letter or "
                                 "digit. Nothing was staged.")
            if any(str(ct.get("name") or "").lower() == name.lower() for ct in have if ct is not cur):
                raise ValueError(f"{lib} has a rank of yours named {name} already: pick another name. Nothing was "
                                 "staged.")
            if do == "add":
                # a staged rename keeps its live name as its key: an add under that name would take the rename's
                # place on Changes, and the rename would be gone without a word
                ren = next((e for e in self.pending_edits() if e.get("kind") == "ctier" and e.get("instance") == lib
                            and str(e.get("key") or "") == name.lower() and isinstance(e.get("value"), dict)
                            and str(e["value"].get("name") or "").lower() != name.lower()), None)
                if ren:
                    live = (model.inst(lib) or {}).get("custom_tiers")
                    name = next((str(ct.get("name")) for ct in live if isinstance(ct, dict)
                                 and str(ct.get("name") or "").lower() == name.lower()), name) \
                        if isinstance(live, list) else name
                    raise ValueError(f"{name} is being renamed to {ren['value'].get('name')} on Changes: pick another "
                                     "name, or remove that change first. Nothing was staged.")
            # one entry per group, case aside (NTb and ntb are one group): the first spelling given stays
            groups, seen = [], set()
            for g in re.split(r"[\s,]+", str(f.get("groups") or "")):
                if g and g.lower() not in seen:
                    seen.add(g.lower())
                    groups.append(g)
            if not groups or len(groups) > arrtool.CUSTOM_TIER_GROUPS_MAX or \
                    not all(arrtool.CUSTOM_TIER_GROUP_RX.match(g) for g in groups):
                raise ValueError(f"Groups: 1 to {arrtool.CUSTOM_TIER_GROUPS_MAX} release group names, separated by "
                                 "commas or spaces (letters, digits and . _ + - only). Nothing was staged.")
            others = {g.lower(): ct.get("name") for ct in have if ct is not cur for g in ct.get("groups") or []}
            clash = next((g for g in groups if g.lower() in others), None)
            if clash:
                raise ValueError(f"{clash} is in your rank {others[clash.lower()]} already: a group goes in one rank. "
                                 "Nothing was staged.")
            tags = {t.lower() for _, t in legacy_label_keys(model.d).values()}
            lab = next((g for g in groups if g.lower() in tags), None)
            if lab:
                raise ValueError(f"{lab} is a legacy label: place it with Up, Down or Place in the ladder above, not "
                                 "in a rank of your own. Nothing was staged.")
            codec = str(f.get("codec") or "any")
            if codec not in arrtool.CUSTOM_TIER_CODECS:
                raise ValueError("Codec: pick one from the list. Nothing was staged.")
            new.update(name=name, groups=groups, codec=codec)
            # a group the library's rank data still ranks goes out of that rank, in this library only (a staged move
            # to no rank, the same as What if's): never a file scoring two ranks
            mv = self.materialize_moves(self.pending_edits())
            if mv is None:
                raise ValueError("an old full copy of the tier data is in use: convert it on Changes first. Nothing "
                                 "was staged.")
            rd = self.library_rank_data(mv, lib)
            # each move checked on the rank data the moves before it leave (two groups that are a rank's last two
            # would empty it): refused here, before the confirm page, not after Confirm
            for g in groups:
                pos = arrtool.rank_positions(rd, g)
                if pos:
                    why = arrtool.move_refusal(rd, g, "none")
                    if why:
                        raise ValueError(why + ". Nothing was staged.")
                    out["moves"].append((g, rank_pos_words(pos)))
                    rd = arrtool.apply_moves(rd, [(g, "none")])
        place = str(f.get("place") or "")
        if do in ("up", "down"):
            sc = (cur or {}).get("score")
            pts = sorted({v for _, _, v in organizer_places(lad)})
            nxt = [v for v in pts if v > sc] if do == "up" else [v for v in pts if v < sc]
            if not nxt:
                raise ValueError(f"{key} is at the {'top' if do == 'up' else 'bottom'} place already: nothing was "
                                 "staged.")
            new["score"] = nxt[0] if do == "up" else nxt[-1]
        elif place:
            if not LEGACY_PLACE_RX.match(place) or place == "default":
                raise ValueError("Place: pick one of the places in the list. Nothing was staged.")
            new["score"] = legacy_place_score(lad["levels"], place, lad["cutoff"], lad["gap"])
        elif do == "add" or do == "place":
            raise ValueError("Place: pick where your rank sits on the ladder. Nothing was staged.")
        new = collections.OrderedDict((k, new[k]) for k in ("name", "groups", "score", "codec") if k in new)
        if do == "edit" and cur is not None:
            def norm(ct):
                return (str(ct.get("name") or ""), [str(g) for g in ct.get("groups") or []], ct.get("score"),
                        ct.get("codec") or "any")
            if norm(new) == norm(cur):
                raise ValueError(f"Nothing changed in your rank {cur.get('name')}: change its name, groups, codec or "
                                 "place first. Nothing was staged.")
        errs = arrtool.custom_tier_errors([new])
        if errs:
            raise ValueError("; ".join(errs[:3]) + ". Nothing was staged.")
        out["value"] = new
        out["where"] = legacy_where_words(new["score"], lad["levels"], lad["cutoff"], lad["gap"])
        return out

    def stage_custom_tier(self, req):
        """stage what custom_tier_request worked out: a library move to no rank for each ranked group, then the rank
        itself (kind "ctier", pending instances.json), all or nothing, journaled (attempt, then ok or error). Nothing
        reaches an arr until Run plan and Apply. -> words for the page"""
        lib, val = req["instance"], req.get("value")
        what = f"{CTIER_DO_WORDS[req['do']]} your rank {(val or {}).get('name') or req['key']} in {lib}"
        fix = {"do": "custom-tier:" + req["do"], "instance": lib, "name": (val or {}).get("name") or req["key"],
               "score": (val or {}).get("score"), "moves": [g for g, _ in req.get("moves") or []]}
        self._fix_journal(what, fix, "attempt", file="pending/instances.json")
        try:
            with self.pending_lock:
                before = self.pending_edits()
                try:
                    for g, _ in req.get("moves") or []:
                        self._stage({"kind": "move", "group": g, "tier": "none", "instance": lib})
                    self._stage({"kind": "ctier", "instance": lib, "key": str(req["key"] or "").lower(),
                                 "value": val})
                except (ValueError, arrtool.Abort):
                    self._write_pending(before)
                    raise
        except (ValueError, arrtool.Abort, OSError) as e:
            self._fix_journal(what, fix, "error", str(e), file="pending/instances.json")
            raise ValueError(str(e))
        self._fix_journal(what, fix, "ok", file="pending/instances.json")
        return what

    def _ctier_edit(self, edit, choices):
        """a staged own-rank change, checked: a Managed library, the entry's shape (custom_tier_errors). The model
        check in _write_pending then builds it (a group still ranked there stops it, in words)"""
        lib = edit.get("instance")
        if lib not in choices["libraries"]:
            raise ValueError("Library: pick one of your Managed libraries. Nothing was staged.")
        key = str(edit.get("key") or "").lower()[:40]
        val = edit.get("value")
        if val is not None:
            errs = arrtool.custom_tier_errors([val])
            if errs:
                raise ValueError("; ".join(errs[:3]) + ". Nothing was staged.")
            val = collections.OrderedDict((k, val[k]) for k in ("name", "groups", "score", "codec") if k in val)
        elif not key:
            raise ValueError(STALE_FORM)
        return {"kind": "ctier", "instance": lib, "key": key or str(val["name"]).lower(), "value": val}

    # -- /profiles: the live quality, delay and release profiles (the fleet job reads them) next to the config
    def profiles_page(self):
        fl = self.report("fleet") or {}
        cfg = (self.cfg or {}).get("instances") or {}
        pend = None
        pp = os.path.join(self.pending_dir, "instances.json")
        if os.path.exists(pp):
            try:
                pend = (self._read_json(pp).get("instances") or {})
            except (OSError, ValueError, AttributeError):
                pend = None
        out = {"at": fl.get("at"), "libraries": [], "plan": self.plan_nothing_state()}
        for n, c in cfg.items():
            if not isinstance(c, dict) or c.get("app") not in ("radarr", "sonarr"):
                continue
            fi = fl.get("instances") if isinstance(fl.get("instances"), dict) else {}
            live = fi.get(n).get("profiles") if isinstance(fi.get(n), dict) else None
            if isinstance(live, dict):          # a section of the wrong type (another version, a hand edit): left out
                live = {k: v for k, v in live.items()
                        if k not in ("quality", "delay", "release", "sizes") or isinstance(v, list)}
                live["quality"] = [dict(p, allowed=p["allowed"] if isinstance(p.get("allowed"), list) else [])
                                   if isinstance(p, dict) else p for p in live.get("quality") or []]
            want = {k: c.get(k) for k in PROFILE_KEYS if c.get(k) is not None}
            staged = None
            if pend is not None and isinstance(pend.get(n), dict):
                st = {k: pend[n].get(k) for k in PROFILE_KEYS if pend[n].get(k) is not None}
                staged = st if st != want else None
            out["libraries"].append({"instance": n, "app": c["app"], "mode": c.get("mode"),
                                     "protected": c.get("mode") == "protect",
                                     # Managed sets the profile language to Any itself: the form doesn't offer it
                                     "lang_any": bool((c.get("features") or {}).get("profile_language_any"))
                                     if isinstance(c.get("features") or {}, dict) else False,
                                     # the profiles Apply scores (and turns Upgrades Allowed on in): a Managed
                                     # library's score_profiles, as arrtool's plan reads them
                                     "score_profiles": [x for x in c.get("score_profiles") or [] if isinstance(x, str)]
                                     if c.get("mode") == "tiered" and isinstance(c.get("score_profiles"), list)
                                     else [],
                                     "live": live if isinstance(live, dict) else None, "want": want, "staged": staged})
        rooms = self.own_format_rooms([lb["instance"] for lb in out["libraries"] if lb.get("mode") == "tiered"])
        for lb in out["libraries"]:
            if lb["instance"] in rooms:
                lb["own_room"] = rooms[lb["instance"]]
        return out

    def own_format_rooms(self, names):
        """1.1.0 (backlog 29), read-only: {library: arrtool.own_format_room} for the Managed libraries names, from the
        config as it is now and the formats only in the arr that the last good plan read ("plan": False when there
        is no plan to read them from). A library whose room can't be worked out is left out."""
        if not names:
            return {}
        try:
            m = self.load_model()             # the live config: a GET writes nothing
        except (arrtool.Abort, OSError, ValueError, KeyError, TypeError):
            return {}
        pd = self.plan_details() or {}
        have_plan = bool(pd.get("libraries"))
        foreign = collections.defaultdict(list)
        for f in pd.get("foreign") or []:
            if isinstance(f, dict):
                foreign[str(f.get("instance"))].append(f)
        out = {}
        for n in names:
            r = arrtool.own_format_room(m, n, foreign.get(n))
            if isinstance(r, dict):
                out[n] = dict(r, plan=have_plan)
        return out

    @staticmethod
    def _run_explain(args):
        # ARRTOOL_INTERACTIVE: someone waits on the page, so a library that is down is skipped at once (no retry
        # waits, short timeouts) instead of holding the lookup, and every other one behind its lock, for minutes
        return subprocess.run(launch_argv(args), capture_output=True, text=True, timeout=120, cwd=HERE,
                              env=dict(os.environ, ARRTOOL_NO_NOTIFY="1", **{arrtool.INTERACTIVE_ENV: "1"}))

    def mismatch_commands(self, n, cause, rows):
        """the command line for a cause, folded once per library: only what the page has no button for (the naming
        fix itself is the Naming fix page; every write stays the owner's to run)"""
        arr = lambda *a: self.wrap([["python3", ARRTOOL] + self.flags() + list(a)])  # noqa: E731
        if cause in ("scores_as_x264", "name_lacks_group", "no_tier_match"):
            return [(MISMATCH_REPAIR_WORDS, arr("repair-names", "--only", n))]
        if cause == "no_release_name":
            return [(MISMATCH_REPAIR_WORDS, arr("repair-names", "--only", n))]
        return []

    def mismatches(self):
        """mismatches.json, or None when missing, unreadable or not an object (a hand edit never takes To fix down)"""
        try:
            with open(os.path.join(self.state_dir, "mismatches.json")) as fh:
                mm = json.load(fh)
        except (OSError, ValueError):
            return None
        if not isinstance(mm, dict):
            return None
        inst = mm.get("instances") if isinstance(mm.get("instances"), dict) else {}
        return dict(mm, instances={str(k): v for k, v in inst.items() if isinstance(v, dict)})

    FILE_ONLY_FIX_MAX = 50           # To fix rows per library for files scored down by a file-only format

    def file_only_fix_rows(self, add):
        """To fix → Suggestions: files the last audit found scored down by a format only a stored file can carry
        (arrtool file-only-penalty.json). Words only: no button, nothing to send (a search can't fix these)"""
        try:
            with open(os.path.join(self.state_dir, arrtool.FILE_ONLY_FILE)) as fh:
                d = json.load(fh)
        except (OSError, ValueError):
            return
        insts = (self.cfg or {}).get("instances") if isinstance(self.cfg, dict) else None
        for n, v in sorted(d.get("instances").items()) if isinstance(d, dict) and isinstance(d.get("instances"),
                                                                                              dict) else []:
            if not isinstance(v, dict) or not isinstance(v.get("rows"), list) or \
                    (isinstance(insts, dict) and n not in insts):
                continue
            app = v.get("app") if v.get("app") in ("radarr", "sonarr") else "the arr"
            for r in [x for x in v["rows"] if isinstance(x, dict)][:self.FILE_ONLY_FIX_MAX]:
                words = arrtool.file_only_words(app, r)
                sn = f" S{_int(r.get('season')):02d}" if _int(r.get("season")) else ""
                yr = f" ({_int(r.get('year'))})" if _int(r.get("year")) else ""
                add("fileonly", n, f"{_int(r.get('item'))}:{_int(r.get('file_id'))}",
                    f"{str(r.get('title') or '?')[:200]}{yr}{sn}", words[0], " ".join(words[2:]),
                    link=title_href(n, r["item"]) if _int(r.get("item")) > 0 else None,
                    why=words[1:2] + ([f"File: {str(r.get('file'))[:200]}"] if r.get("file") else []))

    def report(self, kind):
        """the last result a report job saved (queue, upgrades, import-check, trash), or None"""
        try:
            with open(os.path.join(self.state_dir, REPORTS[kind])) as fh:
                rep = json.load(fh)
        except (OSError, ValueError):
            return None
        rep = current_libs_only(clean_report(kind, rep), self.cfg, kind)
        ia = getattr(self, "ix_acted", None)
        if kind in ("scorecard", "fleet") and report_has_prowlarr_rows(kind, rep):
            # the priorities set before a restart come from the journal; a press since (in memory) is newer
            jr = getattr(self, "ix_acted_journal", None)
            ia = {**(jr() if callable(jr) else {}), **(ia or {})}
        if kind == "scorecard" and ia and isinstance(rep, dict):
            rep = scorecard_acted_over(rep, ia)
        return ix_acted_over(rep, ia) if kind == "fleet" and ia else rep

    def copies_kept(self, inst, item, file):
        """Delete this copy…'s confirm words, from storage-audit's file list (no arr call): the file's size and the
        other libraries' copies of the same title that stay -> {"frees": bytes or None, "keeps": [(library, quality,
        bytes)]}, or {} when the list doesn't have it"""
        d = self.storage_files() or {}
        rows = [r for r in d.get("files") or [] if isinstance(r, dict)]
        me = next((r for r in rows if r.get("lib") == inst and _int(r.get("item")) == _int(item)
                   and _int(r.get("file")) == _int(file)), None)
        if not me:
            return {}
        k = "tmdb" if me.get("app") == "radarr" else "tvdb"
        tid = me.get(k)
        by = collections.OrderedDict()
        if isinstance(tid, int) and tid > 0:
            for r in rows:
                if r.get("app") == me.get("app") and r.get(k) == tid and r.get("lib") != inst:
                    by.setdefault(str(r.get("lib")), []).append(r)
        keeps = [(n, str(max(rs, key=lambda r: _int(r.get("size"))).get("quality") or ""),
                  sum(_int(r.get("size")) for r in rs)) for n, rs in by.items()]
        return {"frees": me.get("size") if isinstance(me.get("size"), (int, float)) else None, "keeps": keeps[:4]}

    def storage_files(self):
        """storage-audit's file list (storage-files.json.gz), read again only when the file changed"""
        p = os.path.join(self.state_dir, arrtool.STORAGE_FILES)
        try:
            st = os.stat(p)
        except OSError:
            return None
        key = (st.st_mtime_ns, st.st_size)
        got = getattr(self, "_storage_files_cache", None)
        self._storage_files_used = time.monotonic()
        if got and got[0] == key:
            return got[1]
        self._storage_files_cache = None            # the old list goes before the new one is read, not after
        d = arrtool.read_storage_files(self.state_dir)
        if d:
            # a row whose library isn't a name (a hand edit, another version) is left out, never a page error
            d["files"] = [r for r in d["files"] if r.get("lib") is None or isinstance(r.get("lib"), str)]
            # the same few library, codec and quality names repeat on every row: one string each, not one per row
            for r in d["files"]:
                for k in STORAGE_INTERN:
                    if isinstance(r.get(k), str):
                        r[k] = sys.intern(r[k])
        self._storage_files_cache = (key, d)
        return d

    def drop_idle_caches(self, idle=None):
        """forget storage-audit's file list when no page has read it for STORAGE_CACHE_IDLE seconds (it can be a few
        hundred MB on a large library; the next Storage page reads it again). Called from tick."""
        idle = STORAGE_CACHE_IDLE if idle is None else idle
        used = getattr(self, "_storage_files_used", None)
        if getattr(self, "_storage_files_cache", None) and used is not None and time.monotonic() - used > idle:
            self._storage_files_cache = None

    def storage_page(self, view):
        """the Storage page's data (read-only: report files and, for the quarantine view, a listing of the quarantine
        folders). No arr call."""
        out = {"view": view, "now": iso(self.clock()), "libs": self.libs(), "ov": {}, "files": None,
               # no storage block: storage-audit reads only the arrs (no folder checks); the block to paste
               "setup": "" if arrtool.storage_set((self.cfg or {}).get("storage")) else setup_snippet("storage")}
        if view in ("hogs", "copies"):
            out["files"] = self.storage_files()
            out["arrs"] = self.arr_links()           # Copies: a series' Open in Sonarr ↗
            ov = self.safe_overlay_choices()
            out["ov"] = {n: ["Efficient"] for n, vs in ov.items() if "Efficient" in vs}     # Stage: Efficient only
            # titles a newer file was imported for after the list was made: their rows are out of date (movies only:
            # an episode import names the series, not which of its files it replaced)
            at = local_dt((out["files"] or {}).get("at"))
            apps = {n: v.get("app") for n, v in out["libs"].items()}
            out["replaced"] = {f"{lib}|{item}": iso(t) for (lib, item), t in self.import_times().items()
                               if at and t > at and apps.get(lib) == "radarr"}
        if view == "integrity":
            out["integrity"] = self.report("integrity")
            sf = self.storage_files()
            out["lib_files"] = dict(collections.Counter(str(r.get("lib")) for r in sf["files"])) if sf else {}
            # Folders (storage.path_map) filled in now: a run skipped for want of it checks next time
            st_ = (self.cfg or {}).get("storage")
            out["folders_set"] = bool(isinstance(st_, dict) and st_.get("path_map"))
        if view == "quarantine":
            qc = arrtool.quarantine_conf(self.cfg or {})
            today = self.clock().date()
            out["quarantine"] = {"conf": {k: qc[k] for k in ("enabled", "cleanup_enabled", "expire_days",
                                                             "max_per_confirm", "roots")},
                                 "folders": arrtool.quarantine_inventory(qc["roots"], arrtool.quarantine_forbid(
                                     self.cfg or {}), today, qc["expire_days"]),
                                 # the moves To fix → Storage ideas offers Move back… for (the same journal ids, the
                                 # same 30 days), shown by their dated folder here too; only while quarantine is on,
                                 # as the button's gate
                                 "undo": self.quarantine_undo_batches() if qc["enabled"] else {}}
        return out

    def plex_page(self):
        """/plex and /api/plex: what the Plex jobs left in the state folder. No Plex call, no config secrets: the
        snapshot's counts, plex-addedat's state and last run, and plex-check's counts."""
        sd = self.state_dir
        out = {"now": iso(self.clock()), "configured": bool(self.cfg.get("plex")),
               # libraries picked on Plex's card (plex.sections): without one the snapshot and date fix save nothing
               "sections_set": bool(arrtool.plex_sections_conf(self.cfg.get("plex")))
               if isinstance(self.cfg.get("plex"), dict) else None,
               # the dry-run line starts with the exec prefix: where to paste it (ms_dry_run_fold)
               "exec_prefix": bool(self.exec_prefix())}
        snap = read_json_or_none(os.path.join(sd, arrtool.ADDEDAT_SNAPSHOT))
        if isinstance(snap, dict) and isinstance(snap.get("sections"), dict):
            secs = [{"key": str(k), "title": str(v.get("title") or k), "type": str(v.get("type") or ""),
                     "seen": _int(v.get("seen")),
                     "remembered": len(v["items"]) if isinstance(v.get("items"), dict) else 0}
                    for k, v in snap["sections"].items() if isinstance(v, dict)]
            at = local_dt(snap.get("at"))
            out["snapshot"] = {"at": iso(at), "age_h": round((self.clock() - at).total_seconds() / 3600, 1) if at
                               else None, "sections": secs, "items": sum(x["remembered"] for x in secs)}
        else:
            out["snapshot"] = None
        st = read_json_or_none(os.path.join(sd, arrtool.ADDEDAT_STATE))
        st = st if isinstance(st, dict) else {}
        last_ok = local_dt(st.get("last_ok")) if isinstance(st.get("last_ok"), (int, float)) else None
        out["state"] = {"last_ok": iso(last_ok), "undo_held": len(st["undone"]) if isinstance(st.get("undone"), dict)
                        else 0}
        out["jobs"] = {}
        with self.lock:
            for n in ("plex-snapshot", "plex-addedat", "plex-check"):
                j = dict(self.jobs.get(n) or {})
                out["jobs"][n] = {"enabled": self.job_spec(n).get("enabled") is not False, "last": j.get("last"),
                                  "rc": j.get("rc"), "summary": SECRET_RX.sub("[redacted]", str(j.get("summary") or "")),
                                  "next": iso(self.next.get(n)), "fails": _int(j.get("fails")),
                                  "cadence": job_cadence(self.job_spec(n))}
        rep = read_json_or_none(os.path.join(sd, arrtool.ADDEDAT_REPORT))
        out["last_run"] = clean_addedat_report(rep) if isinstance(rep, dict) else None
        out["undo"] = self.addedat_undo()
        pc = self.report("plex")
        out["plex_check"] = None if not isinstance(pc, dict) else {
            "at": pc.get("at") if isinstance(pc.get("at"), str) else None, "counts": {str(k): _int(v) for k, v in (pc.get("counts") or {}).items()}
            if isinstance(pc.get("counts"), dict) else {},
            "instances": {n: {"files": _int(v.get("files")), "missing": _int(v.get("missing")),
                              "in_plex_roots": bool(v.get("in_plex_roots", True))}
                          for n, v in (pc.get("instances") if isinstance(pc.get("instances"), dict) else {}).items()
                          if isinstance(v, dict)}}
        return out

    def media_page(self, kind=None):
        """/media and /api/media: what the Jellyfin/Emby jobs left in the state folder, for one server (?server=).
        No server call, no config secrets: media-snapshot's counts, media-addedat's state, last run and newest
        journal, and media-check's report."""
        cfg = self.cfg or {}
        conf_kinds = [k for k in arrtool.MS_KINDS if cfg.get(k)]
        kind = kind if kind in arrtool.MS_KINDS else (conf_kinds[0] if conf_kinds else arrtool.MS_KINDS[0])
        sd, f = self.state_dir, arrtool.ms_files(kind)
        out = {"now": iso(self.clock()), "server": kind, "label": arrtool.MS_LABEL[kind],
               "configured": bool(cfg.get(kind)), "servers": {k: bool(cfg.get(k)) for k in arrtool.MS_KINDS}}
        snap = read_json_or_none(os.path.join(sd, f["snapshot"]))
        if isinstance(snap, dict) and isinstance(snap.get("sections"), dict):
            secs = [{"key": str(k), "title": str(v.get("title") or k), "type": str(v.get("type") or ""),
                     "seen": _int(v.get("seen")),
                     "remembered": len(v["items"]) if isinstance(v.get("items"), dict) else 0}
                    for k, v in snap["sections"].items() if isinstance(v, dict)]
            at = local_dt(snap.get("at"))
            out["snapshot"] = {"at": iso(at), "age_h": round((self.clock() - at).total_seconds() / 3600, 1) if at
                               else None, "sections": secs, "items": sum(x["remembered"] for x in secs)}
        else:
            out["snapshot"] = None
        st = read_json_or_none(os.path.join(sd, f["state"]))
        st = st if isinstance(st, dict) else {}
        last_ok = local_dt(st.get("last_ok")) if isinstance(st.get("last_ok"), (int, float)) else None
        out["state"] = {"last_ok": iso(last_ok), "undo_held": len(st["undone"]) if isinstance(st.get("undone"), dict)
                        else 0}
        out["jobs"] = {}
        with self.lock:
            for n in ("media-snapshot", "media-addedat", "media-check"):
                j = dict(self.jobs.get(n) or {})
                out["jobs"][n] = {"enabled": self.job_spec(n).get("enabled") is not False, "last": j.get("last"),
                                  "rc": j.get("rc"), "summary": SECRET_RX.sub("[redacted]", str(j.get("summary") or "")),
                                  "next": iso(self.next.get(n)), "fails": _int(j.get("fails")),
                                  "cadence": job_cadence(self.job_spec(n))}
        rep = read_json_or_none(os.path.join(sd, f["report"]))
        out["last_run"] = clean_addedat_report(rep) if isinstance(rep, dict) else None
        d = os.path.join(sd, "journals")
        try:
            names = [x for x in os.listdir(d) if MS_JOURNAL_RX[kind].match(x)]
        except OSError:
            names = []
        out["undo"] = None
        if names:
            name = max(names)              # <kind>-addedat-YYYYmmdd-HHMMSS: the name sorts by time
            out["undo"] = {"journal": name, "command": self.cli_line(journal_undo(name, os.path.join(d, name)))}
        mc = read_json_or_none(os.path.join(sd, arrtool.MS_CHECK_REPORT))
        pc = ((mc.get("servers") or {}).get(kind) if isinstance(mc, dict) and isinstance(mc.get("servers"), dict)
              else None)
        if not isinstance(pc, dict):
            out["check"] = None
        elif pc.get("error"):
            out["check"] = {"at": str(mc.get("at") or "") or None, "error": arrtool.redact(str(pc["error"]))[:300],
                            "counts": {}, "instances": {}}
        else:
            out["check"] = {
                "at": str(pc.get("at") or mc.get("at") or "") or None, "error": None,
                "watch_read": bool(pc.get("watch_read")),
                "counts": {str(k): _int(v) for k, v in (pc.get("counts") or {}).items()}
                if isinstance(pc.get("counts"), dict) else {},
                "instances": {str(n): {"files": _int(v.get("files")), "missing": _int(v.get("missing")),
                                       "in_plex_roots": bool(v.get("in_plex_roots", True))}
                              for n, v in (pc.get("instances") or {}).items() if isinstance(v, dict)}
                if isinstance(pc.get("instances"), dict) else {}}
        out["dry_run"] = self.cli_line(["media-addedat", f"--server={kind}", "--days", "2"])
        out["exec_prefix"] = bool(self.exec_prefix())
        # no library ticked on its card: the snapshot and the date fix save nothing (said on the page, as Plex's)
        out["sections_set"] = bool(arrtool.plex_sections_conf(cfg.get(kind))) if isinstance(cfg.get(kind), dict) \
            else None
        return out

    def leaving_soon_page(self):
        """/leaving-soon and /api/leaving-soon: the last leaving-soon run (dry or applied) from the state folder, and
        the job. No Plex or arr call."""
        conf = arrtool.leaving_soon_conf(type("M", (), {"c": self.cfg or {}})())
        out = {"now": iso(self.clock()), "enabled": bool(conf.get("enabled")), "collection": str(conf["collection"]),
               "grace_days": conf.get("grace_days"), "unmonitor": bool(conf.get("unmonitor")),
               "libraries": sorted(conf["libraries"]),
               "rules": {n: {k: v for k, v in lib.items() if not str(k).startswith("_")}
                         for n, lib in conf["libraries"].items() if isinstance(lib, dict)}}
        with self.lock:
            j = dict(self.jobs.get("leaving-soon") or {})
            out["job"] = {"enabled": self.job_spec("leaving-soon").get("enabled") is not False, "last": j.get("last"),
                          "rc": j.get("rc"), "summary": SECRET_RX.sub("[redacted]", str(j.get("summary") or "")),
                          "next": iso(self.next.get("leaving-soon"))}
        rep = read_json_or_none(os.path.join(self.state_dir, arrtool.LEAVING_SOON_REPORT))
        out["last_run"] = clean_ls_report(rep) if isinstance(rep, dict) else None
        # titles staged as Keep this copy and not applied yet: their rows say so instead of offering Keep again
        out["staged_keep"] = sorted({f"{e.get('instance')}:{_int(e.get('item'))}" for e in self.pending_edits()
                                     if e.get("kind") == "overlay" and e.get("variant") == "Keep"
                                     and _int(e.get("item")) > 0})
        d = os.path.join(self.state_dir, "journals")
        try:
            names = [f for f in os.listdir(d) if LS_JOURNAL_RX.match(f)]
        except OSError:
            names = []
        out["undo"] = None
        if names:
            name = max(names)              # leaving-soon-YYYYmmdd-HHMMSS: the name sorts by time
            out["undo"] = {"journal": name, "command": self.cli_line(["leaving-soon", "--undo", os.path.join(d, name)]),
                           "nothing": ls_journal_nothing(os.path.join(d, name))}
        out["dry_run"] = self.cli_line(["leaving-soon"])
        out["delete"] = {k: conf["delete"][k] for k in ("enabled", "max_per_batch", "allow_protected")}
        out["seerr"] = bool((self.cfg or {}).get("seerr"))
        out["auth"] = self.auth_on()
        out["plex_owner_plays_only"] = ls_plex_owner_plays_only(self.cfg)
        out["needs_server"] = ls_needs_server(self.cfg)
        out["servers"] = sorted(set(ls_lib_servers(self.cfg).values()))
        out["ms_kinds"] = ls_ms_kinds(self.cfg)
        out["promote_plex_only"] = bool(any(arrtool.ls_promote_flags(conf)) and
                                        set(ls_lib_servers(self.cfg).values()) - {"plex"})
        return out

    def ls_delete_args(self, op, sels):
        """Delete ticked… / Clear in Seerr… -> ls-delete's arguments, every value checked here (arrtool checks them,
        and every title, again): Leaving Soon and its delete on, titles of Leaving Soon's libraries, the cap"""
        conf = arrtool.leaving_soon_conf(type("M", (), {"c": self.cfg or {}})())
        if op not in ("delete", "seerr"):
            raise ValueError("not one of Leaving Soon's buttons")
        if not conf.get("enabled"):
            raise ValueError("Leaving Soon is off: nothing was deleted")
        if op == "delete" and not conf["delete"]["enabled"]:
            raise ValueError("Leaving Soon's delete is off (Turn delete on… on Leaving Soon): nothing was deleted")
        if op == "seerr" and not (self.cfg or {}).get("seerr"):
            raise ValueError("no seerr block in the config")
        clean = []
        for s in sels:
            m = arrtool.LS_SEL_RX.match(s or "")
            if not m or m.group(1) not in conf["libraries"]:
                raise ValueError("a ticked title is not one Leaving Soon lists; look at the page again")
            if s not in clean:
                clean.append(s)
        if not clean:
            raise ValueError("tick at least one title first")
        cap = min(conf["delete"]["max_per_batch"], arrtool.LS_DELETE_HARD_MAX)
        if op == "seerr" and len(clean) != 1:
            raise ValueError("Clear in Seerr: one title at a time")
        if len(clean) > cap:
            raise ValueError(f"{len(clean)} titles ticked: at most {cap} per confirm "
                             "(leaving_soon.delete.max_per_batch); nothing was deleted")
        return ["ls-delete"] + (["--seerr-only"] if op == "seerr" else []) + [f"--sel={s}" for s in clean]

    def _ls_delete_exec(self, args, timeout):
        if not self.act_slots.acquire(blocking=False):
            raise BlockingIOError(busy_words(None, ACT_AT_ONCE))
        try:
            r = self.act_runner([sys.executable, ARRTOOL] + self.flags() + args, timeout)
        finally:
            self.act_slots.release()
        if r.returncode != 0:
            raise ValueError(stop_words(r.stdout + r.stderr, rc=r.returncode, cmd="ls-delete", wrote=True))
        res = tool_json((r.stdout.strip().splitlines() or [""])[-1])
        if not isinstance(res, dict) or not res.get("ok"):
            raise RuntimeError(tool_garbled_words("ls-delete", wrote=True))
        return res

    def ls_delete_preview(self, args):
        """the confirm page's facts: ls-delete --preview (reads only; each title re-checked, size, path, bins)"""
        res = self._ls_delete_exec(args + ["--preview"], 300)
        if not isinstance(res.get("preview"), dict):
            raise RuntimeError("ls-delete --preview printed no preview")
        p = res["preview"]
        if "--seerr-only" not in args and not p.get("rows"):
            raise ValueError("nothing to delete: " + "; ".join(
                f"{x.get('title')}: {x.get('why')}" for x in p.get("refused") or [] if isinstance(x, dict))[:400])
        return p

    def ls_delete(self, args, f):
        """the confirmed button: the tick boxes become ls-delete's flags (it refuses without them too)"""
        if "--seerr-only" in args:
            if f.get("understood") != "1":
                raise ValueError(f"tick \"{arrtool.LS_SEERR_UNDERSTOOD}\" first: nothing was cleared")
            args = args + ["--understood"]
        else:
            if f.get("understood") != "1":
                raise ValueError(f"tick \"{arrtool.LS_UNDERSTOOD}\" first: nothing was deleted")
            args = args + ["--understood"] + (["--no-recycle-understood"] if f.get("no_recycle") == "1" else []) + \
                (["--seerr-clear"] if f.get("seerr") == "1" and (self.cfg or {}).get("seerr") else [])
        now = self.clock()
        with self.lock:
            last = self.act_at.get(("ls-delete",))
            if last is not None and (now - last).total_seconds() < ACT_EVERY:
                raise BlockingIOError(too_soon_words("Delete ticked", last))
            self.act_at[("ls-delete",)] = now
        what = " ".join(args)
        try:
            res = self._ls_delete_exec(args, LS_DELETE_TIMEOUT)
        except (ValueError, RuntimeError) as e:
            self.log("service").write(f"{now:%m-%d %H:%M} page command {arrtool.redact(what)}: {arrtool.redact(e)}\n")
            raise
        self.log("service").write(f"{now:%m-%d %H:%M} page command {arrtool.redact(what)}: ok\n")
        return res

    def addedat_undo(self):
        """the newest plex-addedat journal and its dry-run undo, found by name in our own journals folder (the
        report's path is only a hint: a page never uses a path it was handed)"""
        d = os.path.join(self.state_dir, "journals")
        try:
            names = [f for f in os.listdir(d) if ADDEDAT_JOURNAL_RX.match(f)]
        except OSError:
            return None
        if not names:
            return None
        name = max(names)                   # plex-addedat-YYYYmmdd-HHMMSS: the name sorts by time
        path = os.path.join(d, name)
        return {"journal": name, "path": path, "command": self.cli_line(journal_undo(name, path))}

    def undo_journal(self, name):
        """Undo this run…: the journal's spec and path, only when the name is an undoable run's journal that our own
        journals folder lists (a page never uses a path it was handed), a page password is set, and that job isn't
        running now"""
        if not self.auth_on():
            raise ValueError("set a page password first (Settings → Login): an undo changes your media server or "
                             "your arr")
        spec = undo_spec(name)
        if not spec:
            raise ValueError("journal: the name of a Plex, Jellyfin/Emby, Leaving Soon or Set to 1080p… run's journal")
        d = os.path.join(self.state_dir, "journals")
        try:
            listed = set(os.listdir(d))
        except OSError:
            listed = set()
        if name not in listed:
            raise ValueError(f"no journal named {name} in the journals folder")
        with self.lock:
            busy = self.running == spec["job"]
        if busy:
            raise BlockingIOError(f"{spec['job']} is running now: undo it when that run has finished")
        return spec, os.path.join(d, name)

    def _undo_exec(self, args, timeout):
        """an --undo --page run with fixed arguments as a subprocess (the keys stay in arrtool) -> its last line"""
        if not self.act_slots.acquire(blocking=False):
            raise BlockingIOError(busy_words(None, ACT_AT_ONCE))
        try:
            r = self.act_runner([sys.executable, ARRTOOL] + self.flags() + args, timeout)
        finally:
            self.act_slots.release()
        res = tool_json((r.stdout.strip().splitlines() or [""])[-1])
        if not isinstance(res, dict):
            raise ValueError(stop_words(r.stdout + r.stderr, rc=r.returncode, cmd="undo", wrote=True))
        if res.get("busy"):
            raise BlockingIOError("another run of that job is going: try again when it has finished (nothing changed)")
        return res

    def undo_preview(self, name):
        """the confirm page's list: the undo's dry run (reads only, writes nothing)"""
        spec, path = self.undo_journal(name)
        res = self._undo_exec(spec["argv"] + [path, "--page"], UNDO_TIMEOUT)
        rows = [x for x in res.get("rows") or [] if isinstance(x, dict)]
        if not rows:
            raise NothingToUndo(nothing_to_undo_words(spec.get("job"), res.get("summary")))
        return {"journal": name, "label": spec["label"], "back": spec["back"], "rows": rows,
                "more": _int(res.get("more")), "summary": [str(x) for x in res.get("summary") or []][:4]}

    def undo_apply(self, name, f):
        """the confirmed button: the undo with --apply --understood (arrtool reads every item back first and leaves
        any that changed since) -> {"ok", "message"}"""
        if f.get("understood") != "1":
            raise ValueError(f"tick \"{UNDO_UNDERSTOOD}\" first: nothing was changed")
        spec, path = self.undo_journal(name)
        now = self.clock()
        with self.lock:
            last = self.act_at.get(("undo", name))
            if last is not None and (now - last).total_seconds() < ACT_EVERY:
                raise BlockingIOError(too_soon_words("Undo this run", last))
            self.act_at[("undo", name)] = now
        args = spec["argv"] + [path, "--page", "--apply", "--understood"]
        what = " ".join(spec["argv"][:-1] + ["--undo", name, "--apply"])
        try:
            res = self._undo_exec(args, UNDO_TIMEOUT)
        except (ValueError, RuntimeError, BlockingIOError) as e:
            self.log("service").write(f"{now:%m-%d %H:%M} page command {what}: {arrtool.redact(e)}\n")
            raise
        n = len([x for x in res.get("rows") or [] if isinstance(x, dict)]) + _int(res.get("more"))
        msg = "; ".join(map(str, res.get("summary") or [])) or f"{plural(n, 'change')} put back"
        self.log("service").write(f"{now:%m-%d %H:%M} page command {what}: {'ok' if res.get('ok') else 'failed'}\n")
        return {"ok": bool(res.get("ok")), "message": (f"Undo of {name}: " + msg)[:600]}

    def relabel_rows(self):
        """To fix "Release group stored wrong" rows Relabel… may act on: {row id: (library, stored, found)}, from the
        group-audit report this service read. Only a Radarr/Sonarr library in the config that isn't protected, and
        only values arrtool's own checks accept; the request names a row, never a library or a group."""
        out = {}
        ga = self.report("group-audit") or {}
        insts = (self.cfg or {}).get("instances") or {}
        for n, v in sorted((ga.get("instances") or {}).items() if isinstance(ga.get("instances"), dict) else []):
            ic = insts.get(n)
            if not isinstance(ic, dict) or ic.get("app") not in ("radarr", "sonarr") or ic.get("mode") == "protect" \
                    or not isinstance(v, dict):
                continue
            for r in v.get("rows") or [] if isinstance(v.get("rows"), list) else []:
                if not isinstance(r, dict):
                    continue
                st, fd = str(r.get("stored") or ""), str(r.get("found") or "")
                if st.strip().upper() in TOOL_LABELS or fd.strip().upper() in TOOL_LABELS:
                    continue          # the low score set on purpose (an older report may list it): never undone here
                if arrtool.RELABEL_STORED_RX.match(st) and arrtool.RELABEL_GROUP_RX.match(fd) and \
                        st.lower() != fd.lower():
                    out[f"group:{n}:{st}>{fd}"] = (n, st, fd)
        return out

    def relabel_target(self, row):
        """the (library, stored, found) a Relabel… row names, or ValueError; only with a page password set"""
        if not self.auth_on():
            raise ValueError("set a page password first (Settings → Login): a relabel changes your arr")
        t = self.relabel_rows().get(str(row or "")[:200])
        if not t:
            raise ValueError("That row is not on To fix any more (or its library is read only): check again")
        return t

    def _relabel_argv(self, t):
        n, st, fd = t
        # "--x=value": a value can never be read as an option
        return ["relabel-files", f"--library={n}", f"--stored={st}", f"--found={fd}", "--page",
                f"--max={RELABEL_MAX}"]

    def relabel_preview(self, row):
        """the confirm page's list: relabel-files --page without --apply (reads only, writes nothing)"""
        t = self.relabel_target(row)
        res = self._undo_exec(self._relabel_argv(t), RELABEL_TIMEOUT)
        rows = [x for x in res.get("rows") or [] if isinstance(x, dict)]
        if not rows:
            raise ValueError("nothing to relabel: a fresh read finds no file stored that way now")
        return {"row": str(row), "library": t[0], "stored": t[1], "found": t[2], "rows": rows,
                "more": _int(res.get("more")), "summary": [str(x) for x in res.get("summary") or []][:4]}

    def relabel_apply(self, row, f):
        """the confirmed button: relabel-files --page --apply --understood (each file read again before its write)"""
        if f.get("understood") != "1":
            raise ValueError(f"tick \"{RELABEL_UNDERSTOOD}\" first: nothing was changed")
        t = self.relabel_target(row)
        now = self.clock()
        with self.lock:
            last = self.act_at.get(("relabel", row))
            if last is not None and (now - last).total_seconds() < ACT_EVERY:
                raise BlockingIOError(too_soon_words("Relabel files", last))
            self.act_at[("relabel", row)] = now
        what = f"relabel-files {t[0]} {t[1] or '(nothing)'} -> {t[2]} --apply"
        try:
            res = self._undo_exec(self._relabel_argv(t) + ["--apply", "--understood"], RELABEL_TIMEOUT)
        except (ValueError, RuntimeError, BlockingIOError) as e:
            self.log("service").write(f"{now:%m-%d %H:%M} page command {what}: {arrtool.redact(e)}\n")
            raise
        self.log("service").write(f"{now:%m-%d %H:%M} page command {what}: {'ok' if res.get('ok') else 'failed'}\n")
        j = str(res.get("journal") or "")
        msg = "; ".join(map(str, res.get("summary") or [])) or "done"
        if re.match(r"^labels-\d{8}-\d{6}\.jsonl\Z", j):
            msg += f". Undo: undo-labels journals/{j} --apply (the command line; Activity log lists the journal)"
        return {"ok": bool(res.get("ok")), "message": f"Relabel in {t[0]}: {msg}"[:600]}

    def remuxlabel_rows(self):
        """To fix → Encodes the arr holds as Remux rows -> {row id: {"library", "files": [(file id, quality to set)],
        "ok", "why"}}, from the audit's mismatches report this service read. ok: repair-quality's library rule
        (arrtool.quality_repair_writable) for a Radarr/Sonarr library in the config; why says how to allow it where
        it isn't. The request names a row, never a library, a file or a quality."""
        out = {}
        cfg = self.cfg or {}
        insts = cfg.get("instances") if isinstance(cfg.get("instances"), dict) else {}
        shim = _CfgModel(cfg)
        mm = self.mismatches() or {}
        for n, v in sorted((mm.get("instances") or {}).items() if isinstance(mm.get("instances"), dict) else []):
            if not isinstance(v, dict) or not isinstance(v.get("remux"), list):
                continue
            ic = insts.get(n)
            if not isinstance(ic, dict) or ic.get("app") not in ("radarr", "sonarr"):
                ok, why = False, "this library is not a Radarr or Sonarr in the config (read only)"
            else:
                ok, why = arrtool.quality_repair_writable(shim, n)
                if not ok:
                    why = (f"this library takes only renames. To allow Fix the label… here, tick Quality label fix "
                           f"for it on {RO_EXCEPTIONS_PLACE}" if shim.rename_ok(n) else
                           "this library is Read only, so this page doesn't change its files. To allow Fix the "
                           f"label… here, let it take renames, then tick Quality label fix for it on "
                           f"{RO_EXCEPTIONS_PLACE} (or make it Managed)")
            for r in v["remux"][:200]:
                if not isinstance(r, dict):
                    continue
                fid, to = r.get("file"), str(r.get("to") or "")
                files = [(fid, to)] if isinstance(fid, int) and not isinstance(fid, bool) and fid > 0 and \
                    arrtool.REMUX_LABEL_FILE_RX.match(f"{n}:{fid}:{to}") else []
                out[f"mislabeled-remux:{n}:{r.get('file') or r.get('name')}"] = {
                    "library": n, "files": files, "ok": ok and bool(files),
                    "why": why if not ok else "" if files else "the audit that found it gave no file id: press Check "
                                                               "again first"}
        return out

    def remuxlabel_argv(self, ids):
        """the To fix row ids pressed (one row, or the ticked ones) -> (repair-quality's fixed argv, rows left out,
        files over the cap). Only rows remuxlabel_rows offers; at most REMUX_LABEL_MAX files (the rest counted, for
        another press); ValueError when none is left"""
        if not self.auth_on():
            raise ValueError("set a page password first (Settings → Login): this changes your arr")
        rows = self.remuxlabel_rows()
        picks, seen, left, over = [], set(), 0, 0
        for i in ids:
            r = rows.get(str(i or "")[:600])
            if not r or not r["ok"]:
                left += 1
                continue
            for fid, to in r["files"]:
                if (r["library"], fid) in seen:
                    continue
                seen.add((r["library"], fid))
                if len(picks) >= REMUX_LABEL_MAX:
                    over += 1
                    continue
                picks.append(f"--file={r['library']}:{fid}:{to}")
        if not picks:
            raise ValueError("No rows ticked that this can fix. Tick a row with Fix the label…, then press it again.")
        return ["repair-quality", "--page", f"--max={REMUX_LABEL_MAX}"] + picks, left, over

    def remuxlabel_preview(self, ids):
        """the confirm page's list: repair-quality --page without --apply (reads only, writes nothing)"""
        argv, left, over = self.remuxlabel_argv(ids)
        res = self._undo_exec(argv, REMUX_LABEL_TIMEOUT)
        rows = [x for x in res.get("rows") or [] if isinstance(x, dict)]
        refused = [x for x in res.get("refused") or [] if isinstance(x, dict)]
        if not rows and not refused:
            raise ValueError("nothing to fix: a fresh read finds none of these files as the audit saw them; press "
                             "Check again")
        return {"ids": [str(i)[:600] for i in ids][:BULK_HIDE_MAX], "rows": rows, "refused": refused,
                "left": left, "more": over + _int(res.get("more")),
                "summary": [str(x) for x in res.get("summary") or []][:4]}

    def remuxlabel_apply(self, ids, f):
        """the confirmed button: repair-quality --page --apply --understood (each file read again before its write;
        one changed since is left alone)"""
        if f.get("understood") != "1":
            raise ValueError(f"tick \"{REMUX_LABEL_UNDERSTOOD}\" first: nothing was changed")
        argv, left, over = self.remuxlabel_argv(ids)
        now = self.clock()
        with self.lock:
            last = self.act_at.get(("remuxlabel",))
            if last is not None and (now - last).total_seconds() < ACT_EVERY:
                raise BlockingIOError(too_soon_words("Fix the label", last))
            self.act_at[("remuxlabel",)] = now
        what = f"repair-quality {len(argv) - 3} file(s) --apply"
        try:
            res = self._undo_exec(argv + ["--apply", "--understood"], REMUX_LABEL_TIMEOUT)
        except (ValueError, RuntimeError, BlockingIOError) as e:
            self.log("service").write(f"{now:%m-%d %H:%M} page command {what}: {arrtool.redact(e)}\n")
            raise
        self.log("service").write(f"{now:%m-%d %H:%M} page command {what}: {'ok' if res.get('ok') else 'failed'}\n")
        j = str(res.get("journal") or "")
        summ = [str(x) for x in res.get("summary") or []]
        msg = "Fix the label: " + "; ".join(summ[1:] or summ or ["done"]) + "."
        msg += " These rows leave the list at the next audit: press Check again to see it now."
        if QUALITY_JOURNAL_RX.match(j):
            msg += (" Undo: Undo this run… on Activity log → Undo (Runs you can undo) puts these labels back, after "
                    "its own confirm.")
        return {"ok": bool(res.get("ok")), "message": msg[:900]}

    def reslabel_rows(self):
        """To fix → 4K HDR rows of the kind "labeled 2160p but the video is WxH: not a 4K file" -> {row id: {"library",
        "res" (the resolution it becomes), "files": [(file id, quality id, "WxH")], "ok", "why"}}, from the 4K HDR
        check's report this service read. ok: repair-quality's library rule (arrtool.quality_repair_writable) for a
        Radarr/Sonarr library in the config, and the report has what arrtool checks each file against (an older one
        doesn't). The request names a row, never a library, a file or a quality."""
        out = {}
        cfg = self.cfg or {}
        insts = cfg.get("instances") if isinstance(cfg.get("instances"), dict) else {}
        shim = _CfgModel(cfg)
        for n, hid, sn, pr, rs in hdr_fix_groups(self.report("hdr")):
            if "not a 4K file" not in pr:
                continue
            m = re.search(r"the video is (\d{1,5}x\d{1,5})", pr)
            res = arrtool.measured_res({"resolution": m.group(1)}) if m else 0
            if res not in (1080, 720, 480):
                continue
            ic = insts.get(n)
            if not isinstance(ic, dict) or ic.get("app") not in ("radarr", "sonarr"):
                ok, why = False, "this library is not a Radarr or Sonarr in the config (read only)"
            else:
                ok, why = arrtool.quality_repair_writable(shim, n)
                if not ok:
                    # in words, by what the library is (round 26, D14): a read-only one can't take it at all (the
                    # config check refuses it in the list), a rename-only one once the config file lists it
                    why = ("this library takes only renames. To let it take this fix too, tick Quality label fix "
                           f"for it on {RO_EXCEPTIONS_PLACE}"
                           if shim.rename_ok(n) else
                           "this library is Read only, so this page doesn't change its files")
            files = []
            for r in rs:
                fid, qid, video = r.get("file_id"), r.get("quality_id"), str(r.get("video") or "")
                if _int(fid) > 0 and _int(qid) > 0 and isinstance(fid, int) and isinstance(qid, int) and \
                        re.match(r"^[1-9]\d{1,4}x[1-9]\d{1,4}\Z", video):
                    files.append((fid, qid, video))
            if ok and len(files) != len(rs):
                ok, why = False, "the 4K HDR check that found it ran on an older version (press Check again first)"
            out[f"hdr:{n}:{hid}"] = {"library": n, "res": res, "files": files, "ok": ok, "why": why}
        return out

    def reslabel_all_ids(self, res):
        """Set all N to 1080p…: the row ids of every 4K HDR row reslabel_rows can set to this size, in the report's
        order (at most BULK_HIDE_MAX rows; reslabel_argv caps the files at RESLABEL_MAX)"""
        return [k for k, r in self.reslabel_rows().items() if r["ok"] and r["res"] == res][:BULK_HIDE_MAX]

    def reslabel_argv(self, ids):
        """the To fix row ids pressed (one row, or the ticked ones) -> (fix-resolution-label's fixed argv, rows left
        out, files over the cap). Only rows reslabel_rows offers; at most RESLABEL_MAX files (the rest counted, for
        another press); ValueError when none is left"""
        if not self.auth_on():
            raise ValueError("set a page password first (Settings → Login): this changes your arr")
        rows = self.reslabel_rows()
        picks, seen, left, over = [], set(), 0, 0
        for i in ids:
            r = rows.get(str(i or "")[:600])
            if not r or not r["ok"]:
                left += 1
                continue
            for fid, qid, video in r["files"]:
                if (r["library"], fid) in seen:
                    continue
                seen.add((r["library"], fid))
                if len(picks) >= RESLABEL_MAX:
                    over += 1
                    continue
                # "--x=value": a value can never be read as an option
                picks.append(f"--file={r['library']}:{fid}:{qid}:{video}")
        if not picks:
            raise ValueError("No rows ticked that this can fix. Tick a row with Set to 1080p… (or 720p…), then press "
                             "it again.")
        return ["fix-resolution-label", "--page", f"--max={RESLABEL_MAX}"] + picks, left, over

    def reslabel_preview(self, ids):
        """the confirm page's list: fix-resolution-label --page without --apply (reads only, writes nothing)"""
        argv, left, over = self.reslabel_argv(ids)
        res = self._undo_exec(argv, RESLABEL_TIMEOUT)
        rows = [x for x in res.get("rows") or [] if isinstance(x, dict)]
        refused = [x for x in res.get("refused") or [] if isinstance(x, dict)]
        if not rows and not refused:
            raise ValueError("nothing to set: a fresh read finds none of these files as the 4K HDR check saw them; "
                             "press Check again")
        return {"ids": [str(i)[:600] for i in ids][:BULK_HIDE_MAX], "rows": rows, "refused": refused,
                "left": left, "more": over + _int(res.get("more")),
                "summary": [str(x) for x in res.get("summary") or []][:4]}

    def reslabel_apply(self, ids, f):
        """the confirmed button: fix-resolution-label --page --apply --understood (each file read again before its
        write; one changed since is left alone)"""
        if f.get("understood") != "1":
            raise ValueError(f"tick \"{RESLABEL_UNDERSTOOD}\" first: nothing was changed")
        argv, left, over = self.reslabel_argv(ids)
        now = self.clock()
        with self.lock:
            last = self.act_at.get(("reslabel",))
            if last is not None and (now - last).total_seconds() < ACT_EVERY:
                raise BlockingIOError(too_soon_words("Set the quality label", last))
            self.act_at[("reslabel",)] = now
        what = f"fix-resolution-label {len(argv) - 3} file(s) --apply"
        try:
            res = self._undo_exec(argv + ["--apply", "--understood"], RESLABEL_TIMEOUT)
        except (ValueError, RuntimeError, BlockingIOError) as e:
            self.log("service").write(f"{now:%m-%d %H:%M} page command {what}: {arrtool.redact(e)}\n")
            raise
        self.log("service").write(f"{now:%m-%d %H:%M} page command {what}: {'ok' if res.get('ok') else 'failed'}\n")
        j = str(res.get("journal") or "")
        done = [x for x in res.get("rows") or [] if isinstance(x, dict) and x.get("result") == "set"]
        summ = [str(x) for x in res.get("summary") or []]
        msg = "Set the quality label: " + "; ".join(summ[1:] or summ or ["done"]) + "."
        if done:
            msg += " " + ", ".join(f"{x.get('title')}: {x.get('from')} → {x.get('to')}" for x in done[:3]) + (
                " …" if len(done) > 3 else ".")
            msg += " These rows leave the 4K HDR list at its next check: press Check again to see it now."
        if re.match(r"^res-label-\d{8}-\d{6}\.jsonl\Z", j):
            msg += (" Undo: Undo this run… on Activity log → Undo (Runs you can undo) puts these labels back, after "
                    "its own confirm.")
        return {"ok": bool(res.get("ok")), "message": msg[:900]}

    def replabel_rows(self, groups=None):
        """the To fix rows Let the upgrade search replace… may act on, and their legacy-labeled files -> {To fix row
        id: {"library", "files": [(file id, label, reason)], "ok", "why"}}, from the reports this service read: Audio
        language rows (the import check's; reason "first-track": a wanted language in the file, not first;
        "no-language": no wanted language, as language_problem reports it) and Encodes far smaller rows of LEGACY265
        files (group-audit's size_outliers; reason "small"). groups: language_fix_groups' answer, when the caller has
        it. ok: a Radarr/Sonarr library in the config that isn't read only or add-on (relabel-replace checks again);
        a report from before 1.0.6 says no label per file, so it offers nothing. The request names a row, never a
        library, a file, a label or a reason."""
        cfg = self.cfg or {}
        insts = cfg.get("instances") if isinstance(cfg.get("instances"), dict) else {}
        if groups is None:
            groups = language_fix_groups(self.report("import-check") or {}, self.import_languages(), self.libs())

        def lib_ok(n):
            ic = insts.get(n)
            if not isinstance(ic, dict) or ic.get("app") not in ("radarr", "sonarr"):
                return False, "this library is not a Radarr or Sonarr in the config"
            if ic.get("mode") == "protect":
                return False, "this library is Read only, so this page doesn't change its files"
            if ic.get("mode") == "addon":
                return False, "an add-on library: the plan doesn't build the legacy labels' formats there"
            return True, ""

        def good_id(fid):
            return isinstance(fid, int) and not isinstance(fid, bool) and fid > 0
        out = {}
        for n, app, key, kind, grp, has_missing in groups:
            if kind == "tag":
                continue
            files = []
            for r, _, _, who in grp:
                fid, g = r.get("file_id"), str(r.get("group") or "")
                if not good_id(fid) or g not in arrtool.REPLABEL_FROM:
                    continue
                probs = [x for x in _strs(r.get("problems")) if LANG_RX.search(x)]
                if any(_LANG_MISSING_RX.match(x) for x in probs):
                    files.append((fid, g, "no-language"))
                elif who and any(_LANG_FIRST_RX.match(x) for x in probs):
                    files.append((fid, g, "first-track"))
            if files:
                ok, why = lib_ok(n)
                out[f"language:{n}:{language_row_ident(key, kind, grp, has_missing)}"] = {
                    "library": n, "files": files, "ok": ok, "why": why}
        ga = self.report("group-audit") or {}
        for n, v in sorted((ga.get("instances") or {}).items() if isinstance(ga.get("instances"), dict) else []):
            if not isinstance(v, dict):
                continue
            for r in v.get("size_outliers") or [] if isinstance(v.get("size_outliers"), list) else []:
                if not isinstance(r, dict) or str(r.get("group_name") or "") not in arrtool.REPLABEL_SMALL_FROM or \
                        not good_id(r.get("file_id")):
                    continue
                ok, why = lib_ok(n)
                out[f"size:{n}:{size_row_ident(r)}"] = {
                    "library": n, "files": [(r["file_id"], str(r["group_name"]), "small")], "ok": ok, "why": why}
        return out

    def replabel_argv(self, ids, only=None):
        """the To fix row ids pressed (one row, or the ticked ones) -> (relabel-replace's fixed argv, rows left out, files
        over the cap). Only rows replabel_rows offers; at most REPLABEL_MAX files (the rest counted, for another
        press); ValueError when none is left. only: the confirmed press's LIB:FILE:LABEL:REASON list, the files its
        confirm page showed: a file the reports offer now but the page didn't show is left out (counted)"""
        if not self.auth_on():
            raise ValueError("set a page password first (Settings → Login): this changes your arr")
        rows = self.replabel_rows()
        picks, seen, left, over = [], set(), 0, 0
        for i in ids:
            r = rows.get(str(i or "")[:600])
            if not r or not r["ok"]:
                left += 1
                continue
            for fid, g, why in r["files"]:
                if (r["library"], fid) in seen:
                    continue
                seen.add((r["library"], fid))
                spec = f"{r['library']}:{fid}:{g}:{why}"
                if only is not None and spec not in only:
                    over += 1                     # not on the confirm page: never written on this press
                    continue
                if len(picks) >= REPLABEL_MAX:
                    over += 1
                    continue
                # "--x=value": a value can never be read as an option
                picks.append(f"--file={spec}")
        if not picks and only is not None:
            raise ValueError("None of the files the confirm page listed can still be given the low score as listed: "
                             "nothing was changed. Press the button again for a fresh list.")
        if not picks:
            raise ValueError("No rows ticked that this can act on. Tick a row with Let the upgrade search replace…, "
                             "then press it again.")
        return ["relabel-replace", "--page", f"--max={REPLABEL_MAX}"] + picks, left, over

    def replabel_left_why(self, ids):
        """[(library, why)] for each pressed row Let the upgrade search replace… leaves out: a read-only or add-on
        library's own reason (replabel_rows "why"), else that the row has no legacy-labeled file in the reports, or
        that the row is no longer on the page"""
        rows, out, known = self.replabel_rows(), [], None
        for i in ids or []:
            i = str(i or "")[:600]
            r = rows.get(i)
            if r and r["ok"]:
                continue
            # a To fix row with no legacy file names its library from this service's own list; an id that is no row
            # at all says so, never with a library name taken from the posted id (N2)
            known = known if known is not None else self._fix_row_libraries()
            if r:
                out.append((str(r["library"])[:100], r["why"]))
            elif i in known:
                out.append((str(known[i] or "")[:100],
                            "no legacy-labeled file in it, as the last check saw it (Check again to refresh)"))
            else:
                out.append(("", ROW_GONE_WORDS))
        return out[:50]

    def replabel_preview(self, ids):
        """the confirm page's list: relabel-replace --page without --apply (reads only, writes nothing)"""
        argv, left, over = self.replabel_argv(ids)
        res = self._undo_exec(argv, REPLABEL_TIMEOUT)
        rows = [x for x in res.get("rows") or [] if isinstance(x, dict)]
        refused = [x for x in res.get("refused") or [] if isinstance(x, dict)]
        if not rows and not refused and not res.get("needs_plan"):
            raise ValueError("nothing to do: a fresh read finds none of these files as the import check saw them; "
                             "press Check again")
        return {"ids": [str(i)[:600] for i in ids][:BULK_HIDE_MAX], "rows": rows, "refused": refused,
                "left": left, "left_why": self.replabel_left_why(ids) if left else [],
                "more": over + _int(res.get("more")),
                "needs_plan": [str(x) for x in res.get("needs_plan") or []][:20],
                "format": str(res.get("format") or ""), "label": str(res.get("label") or ""),
                "summary": [str(x) for x in res.get("summary") or []][:4]}

    def replabel_apply(self, ids, f, shown=None):
        """the confirmed button: relabel-replace --page --apply --understood (each file read again before its write;
        one changed since is left alone). shown: the LIB:FILE:LABEL:REASON list the confirm page carried (its dry
        run's rows, checked with REPLABEL_FILE_RX): only those, and only while the reports still offer them"""
        if f.get("understood") != "1":
            raise ValueError(f"tick \"{REPLABEL_UNDERSTOOD}\" first: nothing was changed")
        shown = replabel_shown(shown)
        argv, left, over = self.replabel_argv(ids, only=shown)
        now = self.clock()
        with self.lock:
            last = self.act_at.get(("replabel",))
            if last is not None and (now - last).total_seconds() < ACT_EVERY:
                raise BlockingIOError(too_soon_words("Let the upgrade search replace", last))
            self.act_at[("replabel",)] = now
        what = f"relabel-replace {len(argv) - 3} file(s) --apply"
        try:
            res = self._undo_exec(argv + ["--apply", "--understood"], REPLABEL_TIMEOUT)
        except (ValueError, RuntimeError, BlockingIOError) as e:
            self.log("service").write(f"{now:%m-%d %H:%M} page command {what}: {arrtool.redact(e)}\n")
            raise
        self.log("service").write(f"{now:%m-%d %H:%M} page command {what}: {'ok' if res.get('ok') else 'failed'}\n")
        j = str(res.get("journal") or "")
        done = [x for x in res.get("rows") or [] if isinstance(x, dict) and x.get("result") == "set"]
        summ = [str(x) for x in res.get("summary") or []]
        msg = "Let the upgrade search replace: " + "; ".join(summ[1:] or summ or ["done"]) + "."
        if done:
            msg += (" The upgrade search looks for new copies of these at its normal pace; each new copy replaces the "
                    "file when it is imported.")
        if REPLABEL_JOURNAL_RX.match(j):
            msg += (" Undo: Undo this run… on Activity log → Undo (Runs you can undo) puts the old labels back on the "
                    "files not replaced yet, after its own confirm.")
        return {"ok": bool(res.get("ok")), "message": msg[:900]}

    def _fix_row_libraries(self):
        """{To fix row id: its library} from this service's own To fix list ({} when it can't be built)"""
        try:
            return {i["id"]: i.get("library") for i in self.fix_items() if isinstance(i, dict) and i.get("id")}
        except Exception:
            return {}

    def search_activity(self):
        """/search's last days per library (sweep_activity), with the libraries the upgrade report lists (only those
        have a fold on Upgrades to link to)"""
        act = sweep_activity(self.state_dir, recheck_days=((self.cfg or {}).get("sweep") or {}).get("recheck_days", 30))
        up = self.report("upgrades") or {}
        act["upgrade_libs"] = sorted(str(k) for k in (up.get("instances") or {})) \
            if isinstance(up.get("instances"), dict) else []
        return act

    def realow_rows(self):
        """the To fix rows Let the upgrade search replace… for a real release group may act on -> {To fix row id:
        {"library", "files": [(file id, reason, stored group)], "ok", "why", "other": files left out (a legacy label,
        no group, a group this gate doesn't pass)}}, from the subtitle check's report this service read: Dubbed rows
        (reason "dubbed") and Foreign-language rows whose original language the check knew (reason "no-subtitle").
        A row from a report before 1.0.8 names no files: nothing. ok: a Radarr/Sonarr library in the config that
        isn't read only or add-on (relabel-real checks again). The request names a row, never a library, a file, a
        group or a reason."""
        cfg = self.cfg or {}
        insts = cfg.get("instances") if isinstance(cfg.get("instances"), dict) else {}

        def lib_ok(n):
            ic = insts.get(n)
            if not isinstance(ic, dict) or ic.get("app") not in ("radarr", "sonarr"):
                return False, "this library is not a Radarr or Sonarr in the config"
            if ic.get("mode") == "protect":
                return False, "this library is Read only, so this page doesn't change its files"
            if ic.get("mode") == "addon":
                return False, "an add-on library: the plan doesn't build the low score's format there"
            return True, ""
        sa = self.report("subs") or {}
        out = {}
        for n, v in sorted((sa.get("instances") or {}).items() if isinstance(sa.get("instances"), dict) else []):
            if not isinstance(v, dict) or not isinstance(v.get("missing"), list):
                continue
            for r in v["missing"]:
                if not isinstance(r, dict) or "dub" not in r or _int(r.get("id")) <= 0:
                    continue
                if r.get("dub"):
                    area, reason = "dubbed", "dubbed"
                elif r.get("original"):
                    area, reason = "subs", "no-subtitle"
                else:
                    continue
                ents = sub_row_files(r)
                if ents is None:
                    continue
                files, other = [], 0
                for fid, g, _sn in ents:
                    g = str(g or "").strip()
                    if realow_group_ok(g):
                        files.append((fid, reason, g))
                    else:
                        other += 1
                if files or other:
                    ok, why = lib_ok(n)
                    # files past SUB_FILES_MAX: the check counted them, not listed (they show after the next check,
                    # which lists the files an earlier press relabeled last)
                    out[f"{area}:{n}:{_int(r.get('id'))}"] = {"library": n, "files": files, "ok": ok and bool(files),
                                                              "why": why, "other": other, "lib_ok": ok,
                                                              "more": max(0, _int(r.get("files_more")))}
        return out

    def realow_argv(self, ids, only=None):
        """the To fix row ids pressed -> (relabel-real's fixed argv, rows left out, files over the cap). Only rows
        realow_rows offers; at most REALLOW_MAX files. only: the confirmed press's LIB:FILE:REASON:GROUP list, the
        files its confirm page showed: a file the report offers now but the page didn't show is left out"""
        if not self.auth_on():
            raise ValueError("set a page password first (Settings → Login): this changes your arr")
        rows = self.realow_rows()
        picks, seen, left, over = [], set(), 0, 0
        for i in ids:
            r = rows.get(str(i or "")[:600])
            if not r or not r["ok"]:
                left += 1
                continue
            for fid, why, g in r["files"]:
                if (r["library"], fid) in seen:
                    continue                      # the same file under two rows (or pressed twice): once
                seen.add((r["library"], fid))
                spec = f"{r['library']}:{fid}:{why}:{g}"
                if not arrtool.REALLOW_FILE_RX.match(spec):
                    continue
                if only is not None and spec not in only:
                    over += 1
                    continue
                if len(picks) >= REALLOW_MAX:
                    over += 1
                    continue
                picks.append(f"--file={spec}")
        if not picks and only is not None:
            raise ValueError("None of the files the confirm page listed can still be given the low score as listed: "
                             "nothing was changed. Press the button again for a fresh list.")
        if not picks:
            raise ValueError("Nothing here this button can act on (no file with a real release group, or a library "
                             "this page doesn't change). Check again to refresh the list.")
        return ["relabel-real", "--page", f"--max={REALLOW_MAX}"] + picks, left, over

    def realow_left_why(self, ids):
        """[(library, why)] for each pressed row the button leaves out"""
        rows, out, known = self.realow_rows(), [], None
        for i in ids or []:
            i = str(i or "")[:600]
            r = rows.get(i)
            if r and r["ok"]:
                continue
            # a To fix row this button doesn't act on names its library from this service's own list; an id that is
            # no row at all says so, never with a library name taken from the posted id (N2)
            if not r:
                known = known if known is not None else self._fix_row_libraries()
            lib = r["library"] if r else (known.get(i) or "")
            why = r["why"] if r and r["why"] else (
                "no file with a real release group in it (a legacy label has its own button on Audio language)"
                if r or i in known else ROW_GONE_WORDS)
            out.append((str(lib)[:100], why))
        return out[:50]

    def realow_preview(self, ids):
        """the confirm page's list: relabel-real --page without --apply (reads only, writes nothing)"""
        ids = list(dict.fromkeys(str(i)[:600] for i in ids or ()))      # an id twice counts once (its "more" too)
        argv, left, over = self.realow_argv(ids)
        res = self._undo_exec(argv, REALLOW_TIMEOUT)
        rows = [x for x in res.get("rows") or [] if isinstance(x, dict)]
        refused = [x for x in res.get("refused") or [] if isinstance(x, dict)]
        if not rows and not refused and not res.get("needs_plan"):
            raise ValueError("nothing to do: a fresh read finds none of these files as the subtitle check saw them; "
                             "press Check again")
        more_ = sum(_int((self.realow_rows().get(str(i)[:600]) or {}).get("more")) for i in ids)
        if not rows and refused and all(x.get("code") == "already" for x in refused):
            # a second press on the same list: every file it names has the low score already
            raise ValueError("Nothing was changed: every file this button lists already has the low score from "
                             "an earlier press, and the upgrade search replaces them at its normal pace."
                             + (realow_more_words(more_) + " Press Check again to list them now."
                                if more_ else " The row goes away after the next subtitle check."))
        return {"ids": [str(i)[:600] for i in ids][:BULK_HIDE_MAX], "rows": rows, "refused": refused,
                "left": left, "left_why": self.realow_left_why(ids) if left else [],
                "more": over + _int(res.get("more")), "series_more": more_,
                "needs_plan": [str(x) for x in res.get("needs_plan") or []][:20],
                "format": str(res.get("format") or ""), "label": str(res.get("label") or ""),
                "switch_on": arrtool.realow_on(self.cfg or {}),
                "summary": [str(x) for x in res.get("summary") or []][:4]}

    def realow_apply(self, ids, f, shown=None):
        """the confirmed button: relabel-real --page --apply --understood (each file read again before its write).
        Refused while the writer switch is off (arrtool refuses too). shown: the confirm page's file list"""
        if f.get("understood") != "1":
            raise ValueError(f"tick \"{REALLOW_UNDERSTOOD}\" first: nothing was changed")
        if not arrtool.realow_on(self.cfg or {}):
            raise ValueError(arrtool.REALLOW_OFF)
        shown = realow_shown(shown)
        argv, left, over = self.realow_argv(ids, only=shown)
        now = self.clock()
        with self.lock:
            last = self.act_at.get(("realow",))
            if last is not None and (now - last).total_seconds() < ACT_EVERY:
                raise BlockingIOError(too_soon_words("Let the upgrade search replace", last))
            self.act_at[("realow",)] = now
        what = f"relabel-real {len(argv) - 3} file(s) --apply"
        try:
            res = self._undo_exec(argv + ["--apply", "--understood"], REALLOW_TIMEOUT)
        except (ValueError, RuntimeError, BlockingIOError) as e:
            self.log("service").write(f"{now:%m-%d %H:%M} page command {what}: {arrtool.redact(e)}\n")
            raise
        self.log("service").write(f"{now:%m-%d %H:%M} page command {what}: {'ok' if res.get('ok') else 'failed'}\n")
        j = str(res.get("journal") or "")
        done = [x for x in res.get("rows") or [] if isinstance(x, dict) and x.get("result") == "set"]
        summ = [str(x) for x in res.get("summary") or []]
        msg = "Let the upgrade search replace: " + "; ".join(summ[1:] or summ or ["done"]) + "."
        if done:
            msg += (" The upgrade search looks for new copies of these at its normal pace; each new copy replaces the "
                    "file when it is imported. Looping titles shows a title that gets the same release again.")
        if REALLOW_JOURNAL_RX.match(j):
            msg += (" Undo: Undo this run… on Activity log → Undo (Runs you can undo) puts the old release groups "
                    "back on the files not replaced yet, after its own confirm.")
        return {"ok": bool(res.get("ok")), "message": msg[:900]}

    def ls_why(self, title, lib):
        """Leaving Soon → Why is it in, or not?: `leaving-soon --title=T --only LIB` (read-only: no --apply, so it
        writes nothing) as a subprocess, one at a time with Explain -> its lines from the first title on"""
        title = str(title or "").strip()
        if not LS_WHY_TITLE_RX.match(title):
            raise ValueError("title: a movie or series name, up to 120 characters")
        conf = arrtool.leaving_soon_conf(type("M", (), {"c": self.cfg or {}})())
        if lib not in (conf.get("libraries") or {}) or lib not in ((self.cfg or {}).get("instances") or {}):
            raise ValueError("library: one of the Leaving Soon libraries")
        if not self.explain_lock.acquire(blocking=False):
            raise BlockingIOError(busy_words("Explain"))
        try:
            r = self.explain_runner([sys.executable, ARRTOOL] + self.flags() +
                                    ["leaving-soon", f"--title={title}", "--only", lib])
        finally:
            self.explain_lock.release()
        lines = [arrtool.redact(x) for x in (r.stdout or "").splitlines()]
        if not any(x.startswith("LEAVING SOON TITLE:") for x in lines):
            raise RuntimeError(stop_words(r.stdout + r.stderr, rc=r.returncode, cmd="leaving-soon --title"))
        start = next((i for i, x in enumerate(lines) if x.startswith("## ") or x.startswith("LEAVING SOON TITLE:")),
                     0)
        return [SECRET_RX.sub("[redacted]", x) for x in lines[start:]][:400]

    def queue_bulk_off(self):
        """why Queue's "Remove the N flagged downloads…" is not offered, or None. Off unless the config has
        queue_clean rules and a page password is set; never while the service removes downloads itself."""
        cfg = self.cfg or {}
        if not self.auth_on():
            return "set a page password first"
        if not (isinstance(cfg.get("queue_clean"), dict) and cfg["queue_clean"]):
            return QUEUE_RULES_UNSAVED
        if self.queue_apply_hold() is None:
            return "the service removes them on its own runs"
        return None

    def _queue_bulk_exec(self, extra):
        """queue-clean with fixed arguments as a subprocess (the keys stay in arrtool) -> its last line's JSON"""
        if not self.act_slots.acquire(blocking=False):
            raise BlockingIOError(busy_words(None, ACT_AT_ONCE))
        try:
            r = self.act_runner([sys.executable, ARRTOOL] + self.flags() + ["queue-clean"] + extra, QUEUE_BULK_TIMEOUT)
        finally:
            self.act_slots.release()
        res = tool_json((r.stdout.strip().splitlines() or [""])[-1])
        if not isinstance(res, dict) or not res.get("ok"):
            raise ValueError(stop_words(r.stdout + r.stderr, rc=r.returncode, cmd="queue-clean", wrote=True))
        return res

    def mover_pause_preview(self):
        """1.0.7: mover pause's dry run for its turn-on confirm: `mover-pause` without --apply (reads only: the
        schedule, the mover and the torrents) -> {"lines"} or {"error"}"""
        if not self.act_slots.acquire(blocking=False):
            return {"error": busy_words(None, ACT_AT_ONCE)}
        try:
            r = self.act_runner([sys.executable, ARRTOOL] + self.flags() + ["mover-pause"], MOVER_PREVIEW_TIMEOUT)
        except Exception as e:                       # noqa: BLE001  the confirm still shows, saying why
            return {"error": arrtool.redact(str(e))[:300]}
        finally:
            self.act_slots.release()
        out = arrtool.redact(str(getattr(r, "stdout", "") or ""))
        lines = [ln.rstrip() for ln in out.splitlines() if ln.strip() and not ln.startswith("=")][:40]
        if getattr(r, "returncode", 1) not in (0, 1) or not lines:
            return {"error": stop_words(out + str(getattr(r, "stderr", "") or ""), rc=getattr(r, "returncode", 1),
                                        cmd="mover-pause")}
        return {"lines": lines}

    def queue_bulk_preview(self):
        """the confirm page's list: queue-clean --preview (reads only, saves nothing) -> {"rows", "more", ...}"""
        off = self.queue_bulk_off()
        if off:
            raise ValueError(f"Remove the flagged downloads is off: {off}")
        res = self._queue_bulk_exec(["--preview"])
        rows = [x for x in res.get("preview") or [] if isinstance(x, dict)
                and arrtool.QUEUE_BULK_ID_RX.match(str(x.get("id") or ""))]
        if not rows:
            raise ValueError("nothing to remove: a fresh check of the queue flags no download for removal now" +
                             (" (safety stop: " + "; ".join(map(str, res.get("safety_stop"))) + ")"
                              if res.get("safety_stop") else ""))
        return {"rows": rows[:QUEUE_BULK_MAX], "more": max(0, len(rows) - QUEUE_BULK_MAX),
                "safety_stop": [str(x) for x in res.get("safety_stop") or []][:10],
                "not_upgrade_hold": res.get("not_upgrade_hold")}

    def queue_bulk_ids(self, ids, f):
        """the confirmed form -> the arrtool arguments. Refused unless the tick box is ticked, the ids are well
        formed, none twice, 1 to QUEUE_BULK_MAX, and as many as the confirm said (n)"""
        off = self.queue_bulk_off()
        if off:
            raise ValueError(f"Remove the flagged downloads is off: {off}")
        if f.get("understood") != "1":
            raise ValueError(f"tick \"{QUEUE_BULK_UNDERSTOOD}\" first: nothing was removed")
        if not ids or len(ids) > QUEUE_BULK_MAX:
            raise ValueError(f"1 to {QUEUE_BULK_MAX} downloads per confirm: nothing was removed")
        if len(set(ids)) != len(ids) or not all(arrtool.QUEUE_BULK_ID_RX.match(x) for x in ids):
            raise ValueError("a download id is not one the confirm page lists: nothing was removed")
        if f.get("n") != str(len(ids)):
            raise ValueError("the confirm page's count doesn't match its list: nothing was removed")
        args = ["--apply", "--only-ids=" + ",".join(ids), f"--max={len(ids)}", "--understood"]
        if (self.jobs.get("drift") or {}).get("rc") == 1:      # as the job: the live formats differ from the config
            args += ["--hold-not-upgrade", "the last Edits in the arrs check found formats edited in Radarr/Sonarr, so 'not an upgrade' can't be trusted yet"]
        return args

    def queue_bulk(self, args):
        """the confirmed button: one queue-clean run limited to the listed ids (arrtool re-checks each, journals each
        removal) -> {"ok", "message"}"""
        now = self.clock()
        with self.lock:
            last = self.act_at.get(("queue-bulk",))
            if last is not None and (now - last).total_seconds() < ACT_EVERY:
                raise BlockingIOError(too_soon_words("Remove the flagged downloads", last))
            self.act_at[("queue-bulk",)] = now
        n = len(args[1].split("=", 1)[1].split(","))
        try:
            res = self._queue_bulk_exec(args)
        except (ValueError, RuntimeError) as e:
            self.log("service").write(f"{now:%m-%d %H:%M} page command queue-clean ({n} confirmed): "
                                      f"{arrtool.redact(e)}\n")
            raise
        done = [x for x in res.get("removed") or [] if isinstance(x, str)]
        skipped = [x for x in res.get("skipped") or [] if isinstance(x, dict)]
        errs = [x for x in res.get("errors") or [] if isinstance(x, dict)]
        self.log("service").write(f"{now:%m-%d %H:%M} page command queue-clean ({n} confirmed): {len(done)} removed, "
                                  f"{len(skipped)} skipped, {len(errs)} failed\n")
        msg = f"Removed {plural(len(done), 'download')} of the {n} you confirmed."
        if skipped:
            msg += f" Skipped {len(skipped)} (checked again first): " + "; ".join(
                f"{str(x.get('id', '')).split('|')[0]}: {str(x.get('why') or '')[:80]}" for x in skipped[:3]) + \
                ("…" if len(skipped) > 3 else "") + "."
        if errs:
            msg += f" Failed {len(errs)}: " + "; ".join(str(x.get("error") or "")[:80] for x in errs[:2]) + "."
        if res.get("safety_stop"):
            msg += " Safety stop: " + "; ".join(map(str, res["safety_stop"]))[:200] + "."
        return {"ok": not errs, "message": msg + " Each removal is in the Activity log (Queue cleaning)."}

    def queue_clean_command(self):
        return self.wrap([["python3", ARRTOOL] + self.flags() + ["queue-clean", "--apply"]])

    @staticmethod
    def _run_act(args, timeout, stdin=None):
        """stdin: a Grab's release guid (one line), kept out of the argument list other processes can read"""
        return subprocess.run(launch_argv(args), capture_output=True, text=True, timeout=timeout, cwd=HERE, input=stdin,
                              env=dict(os.environ, ARRTOOL_NO_NOTIFY="1"))

    def act_args(self, f):
        """a button's form -> (arrtool arguments, rate-limit key), every value checked here (arrtool checks again)"""
        do = f.get("do", "")
        if do not in PAGE_ACTS:
            raise ValueError("not one of the page's commands")
        text = lambda k, n: (f.get(k) or "") if len(f.get(k) or "") <= n and not \
            has_line_break_or_control(f.get(k) or "") else None                              # noqa: E731
        num = lambda k: re.match(r"^\d{1,9}\Z", f.get(k, "")) is not None                    # noqa: E731
        if do in ("sab-resume", "nzbget-resume"):
            # which server: a name the config gives one (arrtool.block_confs), checked here and again in arrtool;
            # without one only when there is exactly one server (the old button's shape)
            blk = "sab" if do == "sab-resume" else "nzbget"
            confs = [x for x in arrtool.block_confs(self.cfg or {}, blk) if x.get("url")]
            title = arrtool.MANY_LABEL[blk]
            if not confs:
                raise ValueError(f"no {title} in the config")
            cl = f.get("client")
            if cl in (None, ""):
                if len(confs) != 1:
                    raise ValueError(f"there are {len(confs)} {title} servers: this button must name one")
                return ["act", f"--do={do}"], (do,)
            if not (isinstance(cl, str) and arrtool.CLIENT_ARG_RX.match(cl)) or cl not in {x["name"] for x in confs}:
                raise ValueError(f"no {title} server of that name in the config")
            return ["act", f"--do={do}", f"--client={cl}"], (do, cl)
        if do in ("plex-refresh", "plex-fix-date"):
            if not (self.cfg or {}).get("plex"):
                raise ValueError("no Plex in the config")
            if not re.match(r"^\d{1,10}\Z", f.get("rk", "")):
                raise ValueError("rk: Plex's id for the item")
            if do == "plex-fix-date" and not re.match(r"^\d{1,6}\Z", f.get("section", "")):
                raise ValueError("section: the Plex section's id")
            return (["act", f"--do={do}", f"--rk={f['rk']}"] +
                    ([f"--section={f['section']}"] if do == "plex-fix-date" else []), (do, f["rk"]))
        if do == "ms-refresh":
            kind = f.get("server", "")
            if kind not in arrtool.MS_KINDS or not (self.cfg or {}).get(kind):
                raise ValueError("server: a jellyfin or emby block in the config")
            if not arrtool.MS_ID_RX.match(f.get("rk", "")):
                raise ValueError(f"rk: {arrtool.MS_LABEL[kind]}'s id for the item")
            return ["act", f"--do={do}", f"--server={kind}", f"--rk={f['rk']}"], (do, kind, f["rk"])
        if do == "ms-fix-date":
            kind = f.get("server", "")
            if kind not in arrtool.MS_KINDS or not (self.cfg or {}).get(kind):
                raise ValueError("server: a jellyfin or emby block in the config")
            if not arrtool.MS_ID_RX.match(f.get("rk", "")):
                raise ValueError(f"rk: {arrtool.MS_LABEL[kind]}'s id for the item")
            if not arrtool.MS_SECTION_RX.match(f.get("section", "")):
                raise ValueError(f"section: the {arrtool.MS_LABEL[kind]} library's id")
            return (["act", f"--do={do}", f"--server={kind}", f"--rk={f['rk']}", f"--section={f['section']}"],
                    (do, kind, f["rk"]))
        if do in arrtool.FIX_ACTIONS:
            return self._fix_act_args(f, do)
        if do in arrtool.CLIENT_ACTIONS:
            return self._client_act_args(f, do)
        inst = f.get("instance", "")
        icfg = ((self.cfg or {}).get("instances") or {}).get(inst)
        if not icfg:
            raise ValueError("library: not one in the config")
        if do == "import":
            if icfg.get("mode") == "protect":
                raise ValueError(f"{inst} is read only: import it in the arr (Activity → Queue → Manual Import)")
            if not re.match(r"^[A-Za-z0-9_.:-]{1,100}\Z", f.get("download", "")):
                raise ValueError("download: the download client's id for it")
            return (["import-as", f"--instance={inst}", f"--download={f['download']}"],
                    (do, inst, f["download"]))
        if do == "add-title":
            return self._add_title_args(f, inst, icfg)
        if not num("item"):
            raise ValueError("item: the arr's id for the title")
        args = ["act", f"--do={do}", f"--instance={inst}", f"--item={f['item']}"]
        if f.get("season"):
            if not re.match(r"^\d{1,4}\Z", f["season"]):
                raise ValueError("season: a number")
            args.append(f"--season={f['season']}")
        title, release, guid = text("title", 200), text("release", 300), text("guid", arrtool.SAFE_GUID_MAX)
        if title is None or release is None or guid is None or text("path", 400) is None:
            raise ValueError("a field is too long or has control characters")
        if title:
            args.append(f"--title={title}")
        if do == "grab":
            if not guid or not num("indexer"):
                raise ValueError("pick a release from an Interactive Search")
            args += [f"--guid={guid}", f"--indexer={f['indexer']}"] + ([f"--release={release}"] if release else [])
        if do == "queue-remove":
            if not num("queue"):
                raise ValueError("queue: the arr's queue id")
            args += [f"--queue={f['queue']}"] + (["--blocklist"] if f.get("blocklist") == "1" else [])
        if do in arrtool.REPLACE_ACTIONS:
            if icfg.get("mode") == "protect":
                raise ValueError(f"{inst} is read only: its files are not replaced from here (delete it in the arr)")
            if not num("file"):
                raise ValueError("file: the arr's id for the file that fails to decode")
            args.append(f"--file={f['file']}")
        if do == "force-import":
            if icfg.get("mode") == "protect":
                raise ValueError(f"{inst} is read only: import it in the arr (Activity → Queue → Manual Import)")
            if not num("queue"):
                raise ValueError("queue: the arr's queue id")
            args.append(f"--queue={f['queue']}")
            if f.get("key"):
                if not arrtool.FORCE_IMPORT_KEY_RX.match(f["key"]):
                    raise ValueError("key: the confirm page's fingerprint of the files")
                args.append(f"--key={f['key']}")
        if do == "delete-file":
            if not num("file") or f.get("after") not in ("search", "unmonitor"):
                raise ValueError("file: the arr's file id, and what to do after it")
            if f.get("blocklist") not in (None, "", "1") or (f.get("blocklist") == "1" and f["after"] != "search"):
                raise ValueError("blocklist: only with Replace file… (delete the file, then search)")
            args += [f"--file={f['file']}", f"--after={f['after']}"] + (["--blocklist"] if f.get("blocklist") == "1"
                                                                       else [])
        app = icfg.get("app")
        if do in ("episode-search", "episode-releases"):
            if app != "sonarr" or not num("episode"):
                raise ValueError("episode: the Sonarr id of one episode")
            args.append(f"--episode={f['episode']}")
        if do == "queue-grab":
            if not num("queue"):
                raise ValueError("queue: the arr's queue id")
            args.append(f"--queue={f['queue']}")
        if do == "unblock":
            if not num("blk") or f.get("after") not in (None, "", "search"):
                raise ValueError("blk: the arr's blocklist id (after: search or nothing)")
            args += [f"--blk={f['blk']}"] + (["--after=search"] if f.get("after") == "search" else [])
        if do == "rename":
            if icfg.get("mode") == "protect" and icfg.get("rename") is not True:
                raise ValueError(f"{inst} is read only and its renames are off (\"rename\": true in the config): "
                                 "rename it in the arr")
            if app == "radarr" and f.get("season"):
                raise ValueError("a movie has no season")
            if f.get("files"):
                ids = f["files"].split(",")
                if len(ids) > arrtool.SAFE_RENAME_MAX or not all(re.match(r"^\d{1,9}\Z", x) for x in ids):
                    raise ValueError("files: the file ids the rename preview listed")
                args.append(f"--files={f['files']}")
        if do in ("snooze-series", "unsnooze-series"):
            # the whole series: one "library:id:*" key in the sweep's own state, never an arr call
            if app != "sonarr" or f.get("season"):
                raise ValueError("a whole series is skipped on a Sonarr library, without a season")
            if do == "snooze-series":
                if f.get("days") not in arrtool.SNOOZE_DAYS:
                    raise ValueError(f"days: one of {', '.join(arrtool.SNOOZE_DAYS)}")
                args.append(f"--days={f['days']}")
        if do in ("snooze", "unsnooze"):
            if (app == "sonarr") != bool(f.get("season")):
                raise ValueError("season: a series is skipped one season at a time; a movie has none")
            if do == "snooze":
                if f.get("days") not in arrtool.SNOOZE_DAYS:
                    raise ValueError(f"days: one of {', '.join(arrtool.SNOOZE_DAYS)}")
                args.append(f"--days={f['days']}")
        if do == "ls-keep":
            if not re.match(r"^(tmdb|tvdb):\d{1,10}\Z", f.get("key", "")):
                raise ValueError("key: Leaving Soon's key for the title")
            args.append(f"--key={f['key']}")
        return args, (do, inst, f["item"], f.get("season", ""), guid if do == "grab" else "", f.get("queue", ""),
                      f.get("file", ""), f.get("episode", ""), f.get("blk", ""), f.get("after", "") if do == "unblock"
                      else "", f.get("days", ""))

    @staticmethod
    def _add_title_args(f, inst, icfg):
        """Add to Radarr/Sonarr…: an untracked folder's id from the last storage-audit (never a path), and on the
        confirm page the owner's match, quality profile and monitored choice. arrtool checks all of it again."""
        app = icfg.get("app")
        if app not in arrtool.ADD_TITLE_PATH:
            raise ValueError(f"{inst}: only a Radarr or Sonarr library takes a title from here")
        if icfg.get("mode") == "protect":
            raise ValueError(f"{inst} is read only: add the title in the arr itself")
        tgt = f.get("target", "")
        if not arrtool.QUARANTINE_ID_RX.match(tgt):
            raise ValueError("target: the id of an untracked folder from the last storage-audit")
        args = ["act", "--do=add-title", f"--instance={inst}", f"--target={tgt}"]
        if f.get("key") or f.get("profile") or f.get("monitored"):
            if not arrtool.ADD_TITLE_KEY_RX[app].match(f.get("key", "")):
                raise ValueError("pick one of the matches")
            if not re.match(r"^\d{1,9}\Z", f.get("profile", "")):
                raise ValueError("pick a quality profile")
            if f.get("monitored") not in ("yes", "no"):
                raise ValueError("monitored: yes or no")
            args += [f"--key={f['key']}", f"--profile={f['profile']}", f"--monitored={f['monitored']}"]
        return args, ("add-title", inst, tgt)

    def _client_act_args(self, f, do):
        """a qBittorrent button or a quarantine move, or their undo: only while its block is
        on in the config; the target is torrent hashes, file ids from the last report, or an undo id, never a path.
        arrtool checks all of it again, against qBittorrent and the file system."""
        tgt = f.get("target", "")
        if do in arrtool.QBIT_ACTIONS:
            qc = arrtool.qbit_writes_conf(self.cfg or {})
            if not qc["any"]:
                raise ValueError("%s: they are turned on at %s" % torrent_off_words(self.cfg))
            if do == "qbit-undo":
                if not arrtool.QBIT_BATCH_RX.match(tgt):
                    raise ValueError("target: the id of a tag or skip-files change")
            elif do == "qbit-mover-resume":
                if tgt != "mover":
                    raise ValueError("target: mover")
            elif do == "qbit-space-resume":
                if tgt != "space":
                    raise ValueError("target: space")
            else:
                hs = tgt.split(",")
                most = 1 if do == "qbit-recheck" else qc["max_per_confirm"]
                if not tgt or len(hs) > most or len(set(hs)) != len(hs) or \
                        not all(arrtool._QB_HASH.match(x) for x in hs):
                    raise ValueError(f"target: up to {most} torrent hashes, comma-separated")
                # which server the press is for (several qBittorrents): a fixed field, one of the config's torrent
                # servers whose writes are on; arrtool checks again that every torrent is in that server
                cl = f.get("client")
                if cl not in (None, ""):
                    if not (isinstance(cl, str) and arrtool.CLIENT_ARG_RX.match(cl)) or \
                            cl not in arrtool.torrent_ids(self.cfg or {}):
                        raise ValueError("client: not a torrent client in the config")
                    if cl not in qc["kinds"]:
                        raise ValueError(f"{arrtool.client_label(cl, qc.get('many_qbit'))}'s buttons are off")
                    return ["act", f"--do={do}", f"--target={tgt}", f"--client={cl}"], (do, tgt, cl)
        elif do == "quarantine-expire":
            # Empty expired…: its own switch; ids of expired files the Storage page listed,
            # never a path; arrtool finds each again in the quarantine and checks it again right before the delete
            qc = arrtool.quarantine_conf(self.cfg or {})
            if not qc["cleanup_enabled"]:
                raise ValueError("Empty expired… is off: turn it on on Settings → Rules → Quarantine rules")
            ids = tgt.split(",")
            if not tgt or len(ids) > qc["max_per_confirm"] or len(set(ids)) != len(ids) or \
                    not all(arrtool.QUARANTINE_ID_RX.match(x) for x in ids):
                raise ValueError(f"target: up to {qc['max_per_confirm']} ids of expired files in the quarantine")
        else:
            qc = arrtool.quarantine_conf(self.cfg or {})
            if not qc["enabled"]:
                raise ValueError("quarantine is off: set quarantine.enabled in the config")
            if do == "quarantine-undo":
                if not arrtool.QUARANTINE_BATCH_RX.match(tgt):
                    raise ValueError("target: the id of a quarantine move")
            else:
                ids = tgt.split(",")
                if not tgt or len(ids) > qc["max_per_confirm"] or len(set(ids)) != len(ids) or \
                        not all(arrtool.QUARANTINE_ID_RX.match(x) for x in ids):
                    raise ValueError(f"target: up to {qc['max_per_confirm']} file ids from the last report")
        return ["act", f"--do={do}", f"--target={tgt}"], (do, tgt)

    def _fix_act_args(self, f, do):
        """an Apps fix button: Prowlarr's, or one Radarr/Sonarr in the config (protect
        mode too; never Lidarr, Readarr or Whisparr). The target is one id (a few for indexer-reject-blocklisted),
        the value only an Undo's old value; arrtool checks both again against the app's record."""
        args = ["act", f"--do={do}"]
        tgt, val, inst = f.get("target", ""), f.get("value", ""), ""
        if do not in arrtool.FIX_PROWLARR_ACTIONS:
            inst = f.get("instance", "")
            icfg = ((self.cfg or {}).get("instances") or {}).get(inst)
            if not isinstance(icfg, dict):
                raise ValueError("library: not one in the config")
            if icfg.get("app") not in ("radarr", "sonarr"):
                app = APP_NAMES.get(icfg.get("app"), str(icfg.get("app") or "an app"))
                raise ValueError(f"{inst} is {app}, which Optimizearr only reads: these fix buttons are for Radarr and "
                                 "Sonarr. Nothing was sent.")
            if do == "mm-episode-title" and icfg.get("app") != "sonarr":
                raise ValueError("Episode Title Required is a Sonarr setting")
            args.append(f"--instance={inst}")
        if do in ("prowlarr-sync", "arr-retest") + arrtool.FIX_NO_TARGET_ACTIONS:
            if tgt:
                raise ValueError("this button takes no target")
        elif do == "indexer-suggested":
            # the scorecard's time, as the button had it: arrtool reads the numbers from its own report
            if not re.fullmatch(r"\d{14}", tgt):
                raise ValueError("target: the scorecard's time")
            args.append(f"--target={tgt}")
        elif do == "prowlarr-retest":
            if tgt not in ("", "all") and not re.fullmatch(r"\d{1,9}", tgt):
                raise ValueError("target: one indexer's id, or all")
            args.append(f"--target={tgt or 'all'}")
        else:
            ids = tgt.split(",")
            most = arrtool.FIX_TARGETS_MAX if do == "indexer-reject-blocklisted" else 1
            if not tgt or len(ids) > most or len(set(ids)) != len(ids) or \
                    not all(re.fullmatch(r"\d{1,9}", x) for x in ids):
                raise ValueError("target: the record's id" + (" (or a few, comma-separated)" if most > 1 else ""))
            args.append(f"--target={tgt}")
        if val:
            if do not in arrtool.FIX_FIELD_ACTIONS and do not in arrtool.FIX_COMPUTED_ACTIONS:
                raise ValueError("this button takes no value")
            try:
                arrtool.fix_value(do, val)
            except arrtool.Abort as e:
                raise ValueError(str(e))
            args.append(f"--value={val}")
        return args, (do, inst, tgt, val)

    def act_preview(self, f, force_preview=False):
        """the confirm page's text for a Manual Import: import-as without --apply (read-only). For unblock, rename and
        plex-fix-date: act --preview (read-only) -> (its preview dict, 0), or (why, rc) when it refused"""
        args, _ = self.act_args(f)
        preview = f.get("do") in arrtool.PREVIEW_ACTIONS or force_preview
        if preview:
            args = [a for a in args if not a.startswith("--files=")] + ["--preview"]
        # every preview counts against the commands running at once (an import's plan reads the queue, the files
        # and the arr's parse of each, like any other)
        if not self.act_slots.acquire(blocking=False):
            raise BlockingIOError(busy_words(None, ACT_AT_ONCE))
        try:
            r = self.act_runner([sys.executable, ARRTOOL] + self.flags() + args, 240 if preview else 90)
        finally:
            self.act_slots.release()
        if preview:
            if r.returncode != 0:
                return stop_words(r.stdout + r.stderr, rc=r.returncode, cmd=f"{f.get('do')} --preview"), r.returncode
            res = tool_json((r.stdout.strip().splitlines() or [""])[-1])
            if not isinstance(res, dict) or not isinstance(res.get("preview"), dict):
                return tool_garbled_words(f"{f.get('do')} --preview"), 2
            if f.get("do") in arrtool.CLIENT_ACTIONS:      # the confirm page says the cap the service enforces
                cap = (arrtool.quarantine_conf(self.cfg or {}) if f.get("do") in arrtool.QUARANTINE_ACTIONS
                       else arrtool.qbit_writes_conf(self.cfg or {}))["max_per_confirm"]
                return dict(res["preview"], cap=cap), 0
            return res["preview"], 0
        return arrtool.redact((r.stdout + r.stderr).strip())[-4000:], r.returncode

    def delete_file_preview(self, f):
        """Delete the file's confirm page facts: act delete-file --preview, read-only -> {"blocklist" (may it offer
        "also blocklist the release"?), "recycle", "recycle_days", "freed_words" (the space it really frees), ...}.
        None when it can't be had: the confirm page is shown all the same, with no blocklist tick box (the delete
        checks everything again)."""
        try:
            args, _ = self.act_args(f)
        except ValueError:
            return None
        if not self.act_slots.acquire(blocking=False):
            return None
        try:
            r = self.act_runner([sys.executable, ARRTOOL] + self.flags() + args + ["--preview"], 120)
        except Exception:                                  # noqa: BLE001  the page still asks; this is only a fact
            return None
        finally:
            self.act_slots.release()
        if getattr(r, "returncode", 1) != 0:
            return None
        res = tool_json(((getattr(r, "stdout", "") or "").strip().splitlines() or [""])[-1])
        return res["preview"] if isinstance(res, dict) and isinstance(res.get("preview"), dict) else None

    def _rename_title(self, n, item, season):
        """the title the mismatch report gives a (library, item), for the confirm page"""
        mm = self.mismatches() if hasattr(self, "mismatches") else None
        r = ((mm or {}).get("instances") or {}).get(n) if isinstance(mm, dict) else None
        for x in (r or {}).get("rows") or []:
            if isinstance(x, dict) and _int(x.get("item")) == _int(item):
                return str(x.get("title") or "")[:200]
        return f"#{item}"

    def bulk_rename_preview(self, picks):
        """[(library, item, season)] -> ([((library, item, season), title, files)], [why one is left out]). Each pick
        passes the single Rename's checks and gets the arr's own rename preview (read-only)"""
        done, refused = [], []
        for n, item, season in picks[:BULK_RENAME_MAX]:
            title = self._rename_title(n, item, season)
            f = {"do": "rename", "instance": n, "item": item, "season": season, "title": title}
            try:
                self.act_args(f)
                prev, rc = self.act_preview(f)
            except ValueError as e:
                refused.append(f"{title}: {arrtool.redact(e)}"[:200])
                continue
            if rc != 0 or not isinstance(prev, dict):
                refused.append(f"{title}: {str(prev)[:150]}")
                continue
            fs = [x for x in prev.get("files") or [] if isinstance(x, dict) and _int(x.get("file")) > 0]
            if not fs:
                refused.append(f"{title}: the names already match")
                continue
            if len(fs) > arrtool.SAFE_RENAME_MAX:
                refused.append(f"{title}: more than {arrtool.SAFE_RENAME_MAX} files; rename it on its own")
                continue
            done.append(((n, item, season), title, fs))
        return done, refused

    def bulk_rename(self, picks):
        """[(library, item, season, file ids)] from the confirm page: each one is the single Rename (act re-checks
        it, rate-limits it and arrtool journals it). One refusal doesn't stop the others. -> the message"""
        ok, bad = 0, []
        for n, item, season, files in picks[:BULK_RENAME_MAX]:
            title = self._rename_title(n, item, season)
            if not files:
                bad.append(f"{title}: no files")
                continue
            try:
                res = self.act({"do": "rename", "instance": n, "item": item, "season": season, "title": title,
                                "files": files})
            except (ValueError, RuntimeError, BlockingIOError) as e:
                bad.append(f"{title}: {arrtool.redact(e)}"[:200])
                continue
            if isinstance(res, dict) and res.get("ok") is False:
                bad.append(f"{title}: {str(res.get('message') or 'refused')[:150]}")
            else:
                ok += 1
        return (f"Renamed {plural(ok, 'title')}." + (f" Not renamed ({len(bad)}): " + "; ".join(bad[:3]) if bad else ""))

    def slow_recheck(self, f, res):
        """a slow button's own re-check (RECHECK_ACTS) after it worked: the rows it changed (the result's refs, else
        the rows it was pressed for), each with its own "Fixed just now" line; a bulk press with an error still
        re-checks the rows it did change. Never fails the button"""
        if not isinstance(res, dict) or not (res.get("ok") or res.get("refs")):
            return
        try:
            self.recheck_after("act", f.get("do"),
                               refs=res["refs"] if isinstance(res.get("refs"), list) else f.get("refs"))
        except Exception:                          # noqa: BLE001  never the button's result
            pass

    def act_start(self, f, back, fn=None):
        """a slow button (SLOW_ACTS, the Queue's bulk removal): run act() (or fn()) on its own thread. -> (token,
        done within ACT_WAIT_FIRST seconds)"""
        tok = secrets.token_hex(8)
        job = {"f": dict(f), "back": back, "start": time.monotonic(), "wall": int(time.time()), "done": False,
               "res": None, "err": ""}
        with self.lock:
            jobs = self.__dict__.setdefault("act_jobs", collections.OrderedDict())
            now = time.monotonic()
            for k in [k for k, j in jobs.items() if j["done"] and now - j["start"] > ACT_WAIT_KEEP]:
                del jobs[k]
            while len(jobs) >= ACT_WAIT_MAX:
                jobs.popitem(last=False)
            jobs[tok] = job

        def run():
            try:
                res, err = (fn() if fn else self.act(f)), ""
            except subprocess.TimeoutExpired as e:
                res, err = None, act_error_words(f, e)
            except (ValueError, RuntimeError, BlockingIOError) as e:
                res, err = None, act_error_words(f, e)
            except Exception as e:                         # noqa: BLE001  logged; the page says it failed
                res, err = None, act_error_words(f, said_with(
                    "it stopped on an error inside Optimizearr. Nothing more was sent; the service log has the details.",
                    f"{type(e).__name__} · service log {self.clock():%m-%d %H:%M}"))
                self.log("service").write(f"button {f.get('do')} failed: {arrtool.redact(repr(e))}\n")
            if fn:
                self.slow_recheck(f, res)
            with self.lock:
                job.update(res=res, err=err, done=True)

        t = threading.Thread(target=run, name=f"act-{f.get('do')}", daemon=True)
        t.start()
        t.join(ACT_WAIT_FIRST)
        return tok, job["done"]

    def act_peek(self, tok):
        """a slow button's state for its Working… page (a copy), or None"""
        with self.lock:
            j = (getattr(self, "act_jobs", None) or {}).get(tok)
            return dict(j, age=time.monotonic() - j["start"]) if j else None

    def act_take(self, tok):
        """a slow button that finished within the POST: its result, then forgotten"""
        with self.lock:
            return (getattr(self, "act_jobs", None) or {}).pop(tok, None)

    def act(self, f):
        """one command from a page button (arrtool act, or import-as --apply; a subprocess: the keys stay out of this
        process). The confirm page comes first for CONFIRM_ACTS (the handler's job). -> {"ok", "message"} or, for an
        Interactive Search, the releases"""
        args, key = self.act_args(f)
        do = f.get("do", "")
        if do == "import":
            args = args + ["--apply"]
        if do in arrtool.DANGER_ACTIONS:
            if f.get("understood") != "1":
                # the same sentence the confirm page's box showed (Remove with files names where the files go)
                raise ValueError(f"tick \"{danger_check(do, arrtool.qbit_quarantine_mode(self.cfg or {}))}\" "
                                 "first: nothing was changed")
            args = args + ["--understood"]
        if do == "delete-file" and f.get("understood") == "1":
            args = args + ["--understood"]   # arrtool refuses a delete with no recycle bin without it
        if do == "rename" and not f.get("files"):
            raise ValueError("files: confirm the rename on its preview page first")
        if do == "force-import" and not f.get("key"):
            raise ValueError("look at the files on the confirm page first: nothing was imported")
        if do == "add-title" and not (f.get("key") and f.get("profile") and f.get("monitored")):
            raise ValueError("pick a match, a quality profile and monitored or not on the confirm page first")
        if f.get("bulk") not in (None, ""):
            # one command of a To fix bulk press (FIX_BULK_ACT_POST): how many the press sends, checked here and by
            # arrtool against the command's own cap (arrtool.BULK_ACT_MAX)
            n_ = int(f["bulk"]) if re.match(r"^[1-9]\d{0,2}\Z", str(f["bulk"])) else 0
            why_ = arrtool.bulk_act_refusal(do, n_) if n_ else "bulk: how many commands the press sends"
            if why_:
                raise ValueError(why_)
            if f.get("understood") != "1":
                raise ValueError(FIX_BULK_UNTICKED)     # the bulk confirm's tick box; arrtool requires it too
            args = args + [f"--bulk={n_}"] + ([] if "--understood" in args else ["--understood"])
        now = self.clock()

        def limited():
            last = self.act_at.get(key)
            if last is not None and (now - last).total_seconds() < ACT_EVERY:
                raise BlockingIOError(too_soon_words(
                    act_wait_name(f) or str(f.get("label") or "").rstrip("…. ") or "That button", last,
                    f.get("title")))
            while self.act_times and (now - self.act_times[0]).total_seconds() > ACT_BURST[1]:
                self.act_times.popleft()
            if len(self.act_times) >= ACT_BURST[0]:
                raise BlockingIOError(f"That's {ACT_BURST[0]} buttons in {ACT_BURST[1] // 60} minutes, the most this page sends. Wait a "
                                      "few minutes; nothing was sent for this one.")
        with self.lock:
            limited()
        if not self.act_slots.acquire(blocking=False):      # refused here: no stamp, so a retry isn't held back
            raise BlockingIOError(busy_words(None, ACT_AT_ONCE))
        try:
            with self.lock:                                 # stamped only once a slot is ours
                limited()
                self.act_at[key] = now
                self.act_times.append(now)
            # a Grab's guid goes on stdin, not in the argv (ps and /proc/<pid>/cmdline show argv to any process;
            # many indexers put a key or a session id in it): the argv carries a fixed --guid-stdin instead
            guid = next((a[len("--guid="):] for a in args if a.startswith("--guid=")), None)
            argv = [a for a in args if not a.startswith("--guid=")] + (["--guid-stdin"] if guid is not None else [])
            timeout = 240 if do in ("releases", "episode-releases", "plex-fix-date", "ms-fix-date", "prowlarr-retest",
                                    "arr-retest") + arrtool.CLIENT_ACTIONS else 90
            r = self.act_runner([sys.executable, ARRTOOL] + self.flags() + argv, timeout,
                                **({"stdin": guid + "\n"} if guid is not None else {}))
        finally:
            self.act_slots.release()
        what = " ".join(a for a in args if not a.startswith("--guid="))
        if r.returncode != 0:
            with self.lock:                                 # a failed command may be sent again at once
                if self.act_at.get(key) == now:
                    del self.act_at[key]
            why = stop_words(r.stdout + r.stderr, rc=r.returncode, cmd=do, wrote=do not in ACT_READS)
            self.log("service").write(f"{now:%m-%d %H:%M} page command {arrtool.redact(what)}: "
                                      f"{split_said(why)[1] or why}\n")
            raise RuntimeError(why)
        self.log("service").write(f"{now:%m-%d %H:%M} page command {arrtool.redact(what)}: ok\n")
        if do == "import":
            last = next((x for x in reversed(r.stdout.splitlines()) if x.strip()), "import sent")
            self.mark_queue_acted(f, "import sent")
            self.recheck_after("act", do, scope=f.get("instance"), back=f.get("back"))
            return {"ok": True, "message": arrtool.redact(last.strip())[:300]}
        res = tool_json((r.stdout.strip().splitlines() or [""])[-1])
        if not isinstance(res, dict) or not res.get("ok"):
            raise RuntimeError(tool_garbled_words(do, wrote=True))
        if do in ("queue-remove", "queue-grab"):
            self.mark_queue_acted(f, "removed just now" if do == "queue-remove" else "grabbed just now")
        if do == "indexer-suggested":
            # what arrtool wrote, as data ({"id", "name", "after"} each; the message is only for the flash): by
            # Prowlarr id, like the row buttons, so a later press or an Undo of the same indexer replaces it
            with self.lock:
                for d_ in res.get("done") or [] if isinstance(res.get("done"), list) else []:
                    if isinstance(d_, dict) and isinstance(d_.get("id"), int) and not isinstance(d_.get("id"), bool) \
                            and isinstance(d_.get("after"), int) and not isinstance(d_.get("after"), bool):
                        self.ix_acted[d_["id"]] = (self.clock(), "indexer-priority", str(d_["after"]))
        if do in ("indexer-disable", "indexer-priority"):
            m = re.search(r"\bis now (on|off|\d{1,3}) for ", str(res.get("message") or ""))
            if m:
                with self.lock:
                    for t in str(f.get("target") or "").split(","):
                        if t.strip().isdigit():
                            self.ix_acted[int(t)] = (self.clock(), do, m.group(1))
        if do == "ls-keep":
            res = dict(res, message=str(res.get("message") or "") + self.ls_keep_stage(f))
        # the check behind the button runs again by itself (RECHECK_ACTS); the row says "Fixed just now" until then
        self.recheck_after("act", do, scope=f.get("instance") or ("prowlarr" if do in arrtool.FIX_PROWLARR_ACTIONS
                                                                  else None),
                           item=f.get("item") or f.get("target"), back=f.get("back"))
        return res

    def mark_queue_acted(self, f, what):
        """the Queue page shows this row as done (instead of its buttons) until the next queue-clean report"""
        now = self.clock()
        with self.lock:
            for k in ("queue", "download"):
                if f.get(k):
                    self.queue_acted[f"{f.get('instance', '')}:{f[k]}"] = (now, what)
            for k, (at, _) in list(self.queue_acted.items()):
                if (now - at).total_seconds() > QUEUE_ACTED_KEEP:
                    del self.queue_acted[k]

    def queue_protocol(self, instance, queue_id):
        """"torrent" / "usenet" for one queue entry as the last queue report saw it, or None (not in it, or the
        report can't be read): only for the confirm page's words; arrtool reads the live record before it removes"""
        try:
            qid = int(str(queue_id))
            q = self.report("queue") or {}
            for r in (q.get("rows") or []) + (q.get("delayed") or []):
                if isinstance(r, dict) and r.get("instance") == instance and r.get("queue_id") == qid:
                    p = str(r.get("protocol") or "").lower()
                    return p if p in ("torrent", "usenet") else None
        except (ValueError, TypeError, AttributeError):
            pass
        return None

    def queue_row_context(self, instance, queue_id):
        """{"why", "private"} for one queue entry as the last queue report saw it ({} when it isn't there): why it was
        flagged and whether its torrent is private, for the confirm page's words only"""
        try:
            qid = int(str(queue_id))
            q = self.report("queue") or {}
            for r in q.get("rows") or []:
                if isinstance(r, dict) and r.get("instance") == instance and r.get("queue_id") == qid:
                    qb = r.get("qb") if isinstance(r.get("qb"), dict) else {}
                    # a Needs you download: the plain why, and that it is probably fine (Import… keeps it)
                    ny = r.get("category") == "needs_you"
                    app = str(((self.libs() or {}).get(instance) or {}).get("app") or "") if ny else ""
                    plain_ = queue_reason_words(r.get("detail"), instance, r.get("size"), False) if ny else ""
                    why = " ".join(x for x in (plain_ or str(r.get("detail") or "")[:300], queue_keep_words(r, app))
                                   if x)
                    return {"why": why, "private": bool(qb.get("private")),
                            "unpacking": r.get("category") == "unpacking"}
        except (ValueError, TypeError, AttributeError):
            pass
        return {}

    def queue_marks(self, rep_at=None):
        """{"instance:queue id" or "instance:download id": what} acted on after the report was written"""
        at = local_dt(rep_at) if rep_at else None
        now = self.clock()
        with self.lock:
            return {k: w for k, (t, w) in self.queue_acted.items()
                    if (now - t).total_seconds() <= QUEUE_ACTED_KEEP and (at is None or t >= at)}

    def ls_keep_stage(self, f):
        """Leaving Soon Keep, step two: stage the title as Keep in pending overlay.json (the /changes/overlay path),
        then the plan → Apply makes it permanent. -> the words added to the button's message"""
        n = f.get("instance", "")
        if "Keep" not in (self.safe_overlay_choices().get(n) or []):
            return f". Keep can't be staged for {n} (its features have no Keep variant): the hold stays until you " \
                   "add the title to overlay.json yourself"
        try:
            self.stage({"kind": "overlay", "instance": n, "variant": "Keep", "item": f.get("item"),
                        "title": f.get("title", "")[:300], "year": f.get("year") or None})
        except (ValueError, arrtool.Abort) as e:
            return f". Not staged as Keep: {str(e)[:200]}"
        return ". Staged as Keep this copy on Changes: plan and Apply it to make it stay"

    def import_as_command(self, instance, download_id):
        """the read-only check for a needs-you download (add --apply after reading it). None for a library this
        tool may not write (protected or not in the config): import that one in the arr itself."""
        inst = (self.cfg.get("instances") or {}).get(instance) if isinstance(instance, str) else None
        if not inst or inst.get("mode") == "protect" or not download_id:
            return None
        return self.wrap([["python3", ARRTOOL] + self.flags() + ["import-as", "--instance", instance,
                                                                  "--download", str(download_id)]])

    def explain_batch(self, titles, instance=None, offline=False, app=None):
        """several release names at once (up to 50), read-only; offline = this tool's formats only, no arr call;
        app: radarr or sonarr, only that app's libraries (with instance, ignored)"""
        if app not in (None, "radarr", "sonarr"):
            raise ValueError("app: radarr or sonarr")
        titles = [" ".join(t.replace("\t", " ").split()) for t in titles if t.strip()]
        if not titles or len(titles) > 50 or any(len(t) > 300 or any(ord(c) < 32 for c in t) for t in titles):
            raise ValueError("titles: 1 to 50 release names, one per line, up to 300 characters each")
        if instance and instance not in (self.cfg.get("instances") or {}):
            raise ValueError("library: not one in the config")
        if not self.explain_lock.acquire(blocking=False):
            raise BlockingIOError(busy_words("Explain"))
        try:
            args = [sys.executable, ARRTOOL] + self.flags() + ["explain", "--json"] + \
                [f"--title={t}" for t in titles] + (["--offline"] if offline else []) + \
                (["--only", instance] if instance else ["--app", app] if app else [])
            r = self.explain_runner(args)
        finally:
            self.explain_lock.release()
        if r.returncode != 0:
            raise RuntimeError(stop_words(r.stdout + r.stderr, rc=r.returncode, cmd="explain"))
        res = tool_json(r.stdout.strip().splitlines()[-1])
        if not isinstance(res, dict):
            raise RuntimeError(tool_garbled_words("explain"))
        if "results" not in res:                       # one title: the single-result shape
            res = {"results": [res], "fixtures": arrtool.fixture_entries(None, [res])}
        return res

    def sandbox(self, titles, instance=None, regex=""):
        """the regex sandbox (Explain): pasted release titles against THIS tool's formats (data/tiers.json and the
        config, the offline evaluator), the total score per profile variant, and optionally the owner's own regex.
        No arr is called. The custom regex runs in a child process with a time limit, so it can't hang the page."""
        titles = [" ".join(t.replace("\t", " ").split()) for t in titles if t.strip()]
        if not titles or len(titles) > SANDBOX_MAX_TITLES or \
                any(len(t) > 300 or any(ord(c) < 32 for c in t) for t in titles):
            raise ValueError(f"titles: 1 to {SANDBOX_MAX_TITLES} release names, one per line, up to 300 characters each")
        if instance and instance not in (self.cfg.get("instances") or {}):
            raise ValueError("library: not one in the config")
        regex = regex or ""
        if len(regex) > REGEX_MAX or any(ord(c) < 32 for c in regex):
            raise ValueError(f"regex: up to {REGEX_MAX} characters on one line")
        if regex.strip():
            try:
                re.compile(regex, re.I)
            except (re.error, RecursionError, OverflowError) as e:
                raise ValueError(f"regex does not compile: {e}") from None
        if not self.sandbox_lock.acquire(blocking=False):
            raise BlockingIOError(busy_words("sandbox check"))
        try:
            builds = self._sandbox_builds(instance)
            rows = []
            for t in titles:
                for n, (app, b, R) in builds.items():
                    names = arrtool.evaluate(list(R["cfs"].values()), t, app)
                    var = [("", dict(R["scores"]), dict(R["thresholds"]))]
                    for v in R.get("variants") or []:
                        sc, th, _ = b.variant_scores(R, v)
                        var.append((v, dict(R["scores"], **sc), dict(R["thresholds"], **th)))
                    scores = []
                    for v, sc, th in var:
                        tot = sum(sc.get(c, 0) for c in names)
                        mn = th.get("minFormatScore")
                        scores.append({"variant": v or "main", "score": tot,
                                       "rejected": isinstance(mn, (int, float)) and tot < mn})
                    rows.append({"title": t, "instance": n, "app": app, "tier": arrtool._label(names, R),
                                 "formats": [{"name": c, "score": R["scores"].get(c, 0)} for c in sorted(names)],
                                 "scores": scores})
            out = {"libraries": list(builds), "rows": rows, "regex": None}
            if regex.strip():
                try:
                    hits = self.regex_runner(regex, titles)
                    out["regex"] = {"pattern": regex, "matches": dict(zip(titles, hits))}
                except subprocess.TimeoutExpired:
                    out["regex"] = {"pattern": regex, "error": f"stopped after {REGEX_TIMEOUT} s: the pattern backtracks "
                                                               "too much (nested repeats such as (a+)+)"}
                except (RuntimeError, ValueError, OSError) as e:
                    out["regex"] = {"pattern": regex, "error": str(e)[:200]}
            return out
        finally:
            self.sandbox_lock.release()

    # -- Backups page (read-only): arrtool's pre-apply / pre-restore / backup snapshots in the state folder
    def backups(self):
        """[{name, label, at, path, instances}] newest first. Only folders named the way arrtool names them; the
        instance files are the *.json inside (journal.jsonl and apply.log are not snapshots)."""
        try:
            names = os.listdir(self.state_dir)
        except OSError:
            return []
        out = []
        for d in names:
            m = BACKUP_DIR_RX.match(d)
            path = os.path.join(self.state_dir, d)
            if not m or not os.path.isdir(path) or os.path.islink(path):
                continue
            try:
                inst = sorted(f[:-5] for f in os.listdir(path) if BACKUP_FILE_RX.match(f))
            except OSError:
                inst = []
            ts = m.group("ts")
            out.append({"name": d, "label": m.group("label"), "path": path, "instances": inst,
                        "at": f"{ts[:4]}-{ts[4:6]}-{ts[6:8]} {ts[9:11]}:{ts[11:13]}:{ts[13:15]}", "ts": ts})
        out.sort(key=lambda b: b["ts"], reverse=True)
        return out[:200]

    def with_backup_summaries(self, bs):
        """bs (from backups()) with each backup's "summary" (backup_run_summary), for the Undo an apply list and
        /api/backups only. Kept per folder while its apply.log and journal.jsonl are unchanged (size and mtime), so
        a page that refreshes reads them once, not on every draw"""
        cache = self.__dict__.setdefault("_backup_summary_cache", {})
        seen = set()
        for x in bs:
            key = [x["name"]]
            for f in ("apply.log", "journal.jsonl"):
                try:
                    st_ = os.stat(os.path.join(x["path"], f))
                    key.append((st_.st_size, st_.st_mtime_ns))
                except OSError:
                    key.append(None)
            key = tuple(key)
            seen.add(key)
            if key not in cache:
                cache[key] = backup_run_summary(x["path"])
            x["summary"] = cache[key]
        for k in [k for k in cache if k not in seen]:                  # a folder pruned or written since
            del cache[k]
        return bs

    def activity_backups(self, limit=60):
        """the newest backups for the Activity log, each with "detail" (backup_run_detail: the Apply or Restore it was
        taken before), kept per folder while its journal.jsonl and apply.log are unchanged. Read only"""
        bs = self.backups()[:limit]
        cache = self.__dict__.setdefault("_backup_detail_cache", {})
        seen = set()
        for x in bs:
            key = [x["name"]]
            for f in ("apply.log", "journal.jsonl"):
                try:
                    st_ = os.stat(os.path.join(x["path"], f))
                    key.append((st_.st_size, st_.st_mtime_ns))
                except OSError:
                    key.append(None)
            key = tuple(key)
            seen.add(key)
            if key not in cache:
                cache[key] = backup_run_detail(x["path"]) if x["label"] in ("pre-apply", "pre-restore") else None
            x["detail"] = cache[key]
        for k in [k for k in cache if k not in seen]:
            del cache[k]
        return bs

    def apply_backup_name(self):
        """the backup the last Apply took first: the name its run printed, else (an Apply from before that was kept)
        the first pre-apply backup taken in the two hours after it started. None when there is none"""
        ap = self.apply_result or {}
        if ap.get("backup") and BACKUP_DIR_RX.match(str(ap["backup"])):
            return str(ap["backup"])
        at = parse_iso(ap.get("at"))
        if at is None or "backup" in ap or ap.get("rc") is None:
            return None                         # looked up once already (None: none was found), or never ran
        at = at.replace(tzinfo=None)
        found = None
        for x in reversed(self.backups()):                  # oldest first
            if x["label"] != "pre-apply":
                continue
            try:
                t = datetime.datetime.strptime(x["ts"], "%Y%m%d-%H%M%S")
            except ValueError:
                continue
            if at - datetime.timedelta(minutes=1) <= t <= at + datetime.timedelta(hours=2):
                found = x["name"]
                break
        if self.apply_result is ap:
            # kept with the result, so Changes and Status don't list the state folder on every draw
            ap["backup"] = found
        return found

    def backup_snapshot(self, name, instance):
        """one instance's snapshot from a backup the listing shows: the name and the instance are looked up in what
        is on disk, never used as a path from the request. -> dict or None"""
        b = next((x for x in self.backups() if x["name"] == name), None)
        if b is None or instance not in b["instances"]:
            return None
        path = os.path.join(b["path"], instance + ".json")
        try:
            if os.path.islink(path) or os.path.getsize(path) > BACKUP_MAX_BYTES:
                return None
            with open(path, encoding="utf-8") as fh:
                d = json.load(fh)
        except (OSError, ValueError):
            return None
        return d if isinstance(d, dict) else None

    def backup_compare(self, a, b, instance):
        """Undo an apply's diff: backup a against backup b. b = "next" (the next newer backup that holds that library,
        the default) or "latest" (the newest one that holds it). Never a backup with itself, and only a library both
        hold. -> {a, b, instance, diff, restore} ; CompareNote when there is nothing to compare (said, not an error);
        ValueError for a name the listing doesn't show"""
        bs = self.backups()
        if not arrtool.INSTANCE_NAME_RX.match(instance or "") or ".." in instance:
            raise ValueError("instance: one of the backup's libraries")
        names = {x["name"] for x in bs}
        if a not in names:
            raise ValueError("backup: pick one the list shows")
        ba = next(x for x in bs if x["name"] == a)
        if instance not in ba["instances"]:
            raise CompareNote(f"{a} has no copy of {instance}: pick a library it holds.")
        holding = [x for x in bs if instance in x["instances"]]          # newest first
        if b in ("next", "latest", ""):
            newer = [x for x in holding if x["ts"] > ba["ts"]]
            pick = (newer[-1] if b != "latest" else newer[0]) if newer else None
            if pick is None:
                raise CompareNote(f"{a} is the newest backup of {instance}: there is no newer one to compare it with. "
                                  "To see what Restore… would change now, press Restore…: its page shows a dry run "
                                  "first and changes nothing until you confirm.")
            b = pick["name"]
        if b not in names:
            raise ValueError("backup: pick one the list shows")
        if b == a:
            raise CompareNote("Pick two different backups: a backup compared with itself shows no difference. To see "
                              "what Restore… would change now, press Restore…: its page shows a dry run first.")
        bb = next(x for x in bs if x["name"] == b)
        if instance not in bb["instances"]:
            raise CompareNote(f"{b} has no copy of {instance}, so the two can't be compared for it. Pick a library "
                              "both backups hold.")
        sa, sb = self.backup_snapshot(a, instance), self.backup_snapshot(b, instance)
        if sa is None or sb is None:
            raise ValueError(f"{instance}'s file in {a if sa is None else b} can't be read")
        path = next(x["path"] for x in bs if x["name"] == a)
        return {"a": a, "b": b, "instance": instance, "app": sa.get("app"), "version_a": sa.get("version"),
                "version_b": sb.get("version"), "diff": backup_diff(sa, sb),
                "restore": self.cli_line(["restore", path, "--only", instance])}

    # -- Redacted support bundle (System → About): a zip for an issue report. Never secrets.json, a key or the token.
    def support_bundle(self, include_titles=False):
        """-> (file name, zip bytes). The config with secrets, hosts and IPs replaced; versions; the last verify and
        drift results; job states; the last BUNDLE_LOG_LINES of each log, redacted; no library titles unless
        include_titles. One at a time."""
        import io
        import platform
        import zipfile
        if not self.bundle_lock.acquire(blocking=False):
            raise BlockingIOError("A support bundle is being made. Try again in a moment; it takes a few seconds.")
        try:
            titles = set()
            if not include_titles:
                for f in sorted(set(REPORTS.values()) | {"mismatches.json", "groups-report.json", "fleet.json"}):
                    p = os.path.join(self.state_dir, f)
                    try:
                        if os.path.getsize(p) <= 32 * 1024 * 1024:
                            with open(p, encoding="utf-8") as fh:
                                collect_titles(json.load(fh), titles)
                    except (OSError, ValueError):
                        pass
                try:
                    collect_titles(arrtool.read_snapshot(self.state_dir, "snapshot-files.json.gz"), titles)
                except Exception:
                    pass
                try:
                    with open(self.overlay_path, encoding="utf-8") as fh:
                        collect_titles(json.load(fh), titles)
                except (OSError, ValueError):
                    pass
            sc = Scrubber(config_hosts(self.cfg), titles, include_titles)
            files = collections.OrderedDict()
            files["config.json"] = json.dumps(sc.config(self.cfg), indent=1)
            ti = None
            try:
                ti = self.load_model().tool_info()        # not guards(): no SSH session for a download
            except (arrtool.Abort, Exception):
                ti = None
            ver = {}
            try:
                with open(os.path.join(self.state_dir, "verified.json")) as fh:
                    v = json.load(fh)
                ver = {k: v.get(k) for k in ("at", "desired_hash") if isinstance(v, dict)}
            except (OSError, ValueError):
                pass
            files["versions.json"] = json.dumps({
                "tool": arrtool.VERSION, "python": sys.version.split()[0], "platform": platform.platform(terse=True),
                "data_version": (ti or {}).get("data_version"), "data_sha": (ti or {}).get("data_sha"),
                "tool_sha": (ti or {}).get("tool_sha") or (ti or {}).get("sha"),
                "connection": (self.cfg.get("connection") or {}).get("method"), "last_verify_pass": ver,
                "container": os.path.exists("/.dockerenv")}, indent=1, default=str)
            with self.lock:
                jobs = {n: {k: (self.jobs.get(n) or {}).get(k) for k in ("last", "rc", "duration", "fails", "summary")}
                        for n in JOB_ORDER}
                for n, j in jobs.items():
                    j["enabled"] = self.job_spec(n).get("enabled") is not False
                    j["summary"] = sc.text(j["summary"]) if j["summary"] else j["summary"]
                sweep = {"enabled": self.sweep["enabled"], "state": self.sweep["state"],
                         "reason": sc.text(self.sweep["reason"])}
            files["jobs.json"] = json.dumps({"jobs": jobs, "sweep": sweep,
                                             "problems": sorted(self.problems_now())}, indent=1, default=str)
            for n in ("verify", "drift"):
                lines = tail(os.path.join(self.state_dir, "logs", f"{n}.log"), BUNDLE_LOG_LINES)
                files[f"last-{n}.txt"] = "\n".join(sc.text(x) for x in lines) + "\n"
            logs = os.path.join(self.state_dir, "logs")
            try:
                names = sorted(f for f in os.listdir(logs) if re.fullmatch(r"[a-z0-9][a-z0-9.-]{0,60}\.log", f))
            except OSError:
                names = []
            for f in names[:60]:
                lines = tail(os.path.join(logs, f), BUNDLE_LOG_LINES)
                files[f"logs/{f}"] = "\n".join(sc.text(x) for x in lines) + "\n"
            if include_titles:
                try:
                    with open(self.overlay_path, encoding="utf-8") as fh:
                        files["overlay.json"] = json.dumps(sc.config(json.load(fh)), indent=1)
                except (OSError, ValueError):
                    pass
            files["README.txt"] = (
                "Optimizearr support bundle\n\nWhat is inside: config.json (keys, tokens, passwords, user names and "
                "webhook paths replaced; every host name and IP address replaced by host-N / ip-N; URL paths "
                "dropped), versions.json, jobs.json (each job's last result), last-verify.txt and last-drift.txt, "
                f"and the last {BUNDLE_LOG_LINES} lines of each log, passed through the same redaction.\n"
                "Never inside: secrets.json, any API key, the page token or password.\n" +
                ("Library titles are INCLUDED (the box was ticked), with overlay.json.\n" if include_titles else
                 "Library titles were removed as far as the tool knows them ([title] / [release]); read the files "
                 "before you share them.\n"))
            bad = [x for x in (self.token,) if x]
            buf = io.BytesIO()
            with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
                for name, text in files.items():
                    for x in bad:
                        text = text.replace(x, "[redacted]")
                    z.writestr(name, text)
            fname = f"optimizearr-support-{self.clock():%Y%m%d-%H%M%S}.zip"
            self.log("service").write(f"{self.clock():%m-%d %H:%M} a support bundle was downloaded"
                                      f"{' (with titles)' if include_titles else ''}\n")
            return fname, buf.getvalue()
        finally:
            self.bundle_lock.release()

    def _sandbox_builds(self, instance=None):
        """{library: (app, builder, desired state)} for the tiered/addon libraries, cached until the tier data, the
        config or the overlay changes"""
        model = self.load_model()
        stamp = tuple(os.path.getmtime(p) if os.path.exists(p) else 0
                      for p in (model.data_path, self.config_path, self.overlay_path, self.moves_path))
        key = (instance or "", stamp)
        if key not in self.sandbox_cache:
            if len(self.sandbox_cache) > 8:
                self.sandbox_cache.clear()
            out = collections.OrderedDict()
            for n, c in model.c["instances"].items():
                if c.get("mode") in ("tiered", "addon") and (not instance or n == instance):
                    b = arrtool.Builder(model, n)
                    out[n] = (c["app"], b, b.build())
            self.sandbox_cache[key] = out
        return self.sandbox_cache[key]

    def x264_losses(self):
        """{library: x264 files the last audit saw with no x264, h264 or AVC in their name} (arrtool.x264_text_losses),
        kept until the snapshot or the config changes; {} without an audit or a model"""
        p = os.path.join(self.state_dir, "snapshot-files.json.gz")
        try:
            mt = os.stat(p).st_mtime
        except OSError:
            return {}
        c = getattr(self, "_x264_loss", None)
        if c and c[0] == mt and c[1] is self.cfg:
            return c[2]
        try:
            val = arrtool.x264_text_losses(self.load_model(), arrtool.read_snapshot(self.state_dir,
                                                                                    "snapshot-files.json.gz"))
        except (arrtool.Abort, OSError, ValueError, EOFError, KeyError, TypeError):
            val = {}
        self._x264_loss = (mt, self.cfg, val)
        return val

    def load_model(self):
        return arrtool.Model(data_path=self.data_path, config_path=self.config_path, overlay_path=self.overlay_path,
                             moves_path=self.moves_path)

    SIMULATE_FILE = "day-one-estimate.json"

    def _simulate_key(self):
        """(plan file, snapshot mtime) of the last good plan, or None when there is none"""
        pr = self.plan_result or {}
        if not pr.get("file") or pr.get("rc") != 0:
            return None
        snap = os.path.join(self.state_dir, "snapshot-files.json.gz")
        try:
            return [pr["file"], os.path.getmtime(snap) if os.path.exists(snap) else 0]
        except OSError:
            return [pr["file"], 0]

    def compute_simulate(self):
        """make the day-one estimate for the last good plan (arrtool.day_one_estimate: offline, read-only, no keys)
        from the config, tiers and overlay that plan used, and keep it (in memory and in
        state/day-one-estimate.json). Runs in the job thread after a plan or an audit: at 20k files it takes
        seconds to minutes, so a page never computes it. -> the estimate, or None with no good plan"""
        key = self._simulate_key()
        if key is None:
            return None
        pr = self.plan_result or {}
        with self.simulate_lock:
            try:
                model = arrtool.Model(data_path=pr.get("data") or self.data_path,
                                      config_path=pr.get("config") or self.config_path,
                                      overlay_path=pr.get("overlay") or self.overlay_path,
                                      moves_path=pr.get("moves") or self.moves_path)
                est = arrtool.day_one_estimate(model, self.state_dir, pr["file"])
            except Exception as e:           # a bad snapshot or plan file: an estimate never fails a job or a page
                est = {"error": arrtool.redact(e)[:200]}
            if not isinstance(est, dict):
                est = {"error": "the estimate came back empty"}
            self.simulate_cache = (key, est)
            try:
                self._write_json(os.path.join(self.state_dir, self.SIMULATE_FILE), {"key": key, "estimate": est})
            except (OSError, TypeError, ValueError):
                pass                         # kept in memory; made again after the next plan or audit
            return est

    def simulate(self):
        """the kept day-one estimate for the last good plan, read only: None with no good plan, {"pending": True}
        until the job thread has made it (after the next plan or audit). Never computed here, on a page load."""
        key = self._simulate_key()
        if key is None:
            return None
        got = getattr(self, "simulate_cache", None)
        if got and got[0] == key:
            return clean_estimate(got[1])
        try:
            doc = self._read_json(os.path.join(self.state_dir, self.SIMULATE_FILE))
        except (OSError, ValueError):
            doc = None
        if isinstance(doc, dict) and doc.get("key") == key and isinstance(doc.get("estimate"), dict):
            self.simulate_cache = (key, clean_estimate(doc["estimate"]))
            return self.simulate_cache[1]
        return {"pending": True}

    def what_if(self, group, tier, library=None):
        """offline tier-move simulation over the last audit / groups-report snapshots (no arr calls). Cached until
        a snapshot, the tier data or the config changes; one computation at a time. library: the move for that
        Managed library only (scored there only)"""
        if not re.match(r"^[A-Za-z0-9._+-]{1,40}\Z", group or ""):
            raise ValueError("What if moves one release group by its name: letters, digits and . _ + - only, up to "
                             "40 characters. A rank entry that is a pattern (like de[42]) can't be moved here")
        model = self.load_model()
        library = library or None
        if library is not None and library not in self.whatif_libs():
            raise ValueError("Library: pick one of your Managed libraries from the list")
        tier = (tier or "").lower()
        if tier not in arrtool.whatif_targets(model.d):
            raise ValueError("pick one of the ranks in the list")
        why = arrtool.move_refusal(model.d if library is None else model.d_for(library), group, tier)
        if why:
            raise ValueError(why)
        stamp = tuple(os.path.getmtime(p) if os.path.exists(p) else 0 for p in
                      (os.path.join(self.state_dir, "snapshot-files.json.gz"),
                       os.path.join(self.state_dir, "snapshot-grabs.json.gz"), model.data_path, self.config_path,
                       self.overlay_path, self.moves_path))
        key = (group.lower(), tier, library, stamp)
        with self.whatif_lock:
            if key not in self.whatif_cache:
                if len(self.whatif_cache) > 20:
                    self.whatif_cache.clear()
                self.whatif_cache[key] = arrtool.what_if(model, [(group, tier)], self.state_dir, limit=100,
                                                         library=library)
            return self.whatif_cache[key]

    def config_unedited(self):
        """the config is still what first start wrote (seeded, or the shipped example): its jobs fail, and that is
        expected, so they don't alert"""
        c = self.cfg or {}
        if c.get("_seeded_by"):
            return True
        inst = c.get("instances") or {}
        urls = sorted(str((v or {}).get("url") or "") for v in inst.values() if isinstance(v, dict))
        # the shipped example copied as is. Its urls are also right for arrs on a shared Docker network, so it counts
        # as edited as soon as a library names a quality profile to score (the example names none)
        named = any(isinstance(v, dict) and v.get("score_profiles") for v in inst.values())
        return (sorted(inst) == ["radarr", "sonarr"] and urls == ["http://radarr:7878", "http://sonarr:8989"]
                and not named)

    def score_profiles_hint(self):
        """the drift job's "no quality profile carries format scores" lines (a fresh Radarr/Sonarr) in the page's own
        words: the library names come from those lines, never arrtool's sentence (it names a config key and a JSON
        line). None when no library says so"""
        dj = self.jobs.get("drift") or {}
        rows = [str(x) for x in dj.get("score_profiles") or []]
        if not rows or dj.get("rc") != 1:
            return None
        cfg_i = (self.cfg or {}).get("instances") or {}
        unnamed, named = [], []
        for r in rows:
            m = _NO_SCORED_PROFILE_RX.match(r)
            if not m or m.group(1) not in cfg_i:
                continue
            (named if m.group(2) else unnamed).append(m.group(1))
        out = []
        if unnamed:
            out.append(f"{', '.join(unnamed[:4])} {'has' if len(unnamed) == 1 else 'have'} no quality profile picked "
                       "for scoring. Pick the profile your titles use on Settings → Libraries (or the wizard's step "
                       "4), then Run plan on Changes.")
        if named:
            out.append(f"{', '.join(named[:4])}: the picked profile carries no scores yet. Run plan on Changes, then "
                       "Apply.")
        return " ".join(out) or None

    def drift_stale(self):
        """the last drift result predates what it is about: the config changed after it ran (it read the old one,
        e.g. the first start's placeholder addresses), or a verify passed since. Its next run says what is true."""
        dj = self.jobs.get("drift") or {}
        ran = parse_iso(dj.get("last"))
        if ran is None:
            return False
        reloaded = getattr(self, "cfg_reloaded_at", None)
        if reloaded is not None and reloaded > ran:
            return True
        vj = self.jobs.get("verify") or {}
        vt = parse_iso(vj.get("last"))
        return vj.get("rc") == 0 and vt is not None and vt > ran

    def sweep_on_notes(self):
        """what turning the upgrade search on must say first: a static connection runs only the queue check
        (and sweep.disk_guards), and libraries whose file names still lack codec or group (the naming step)"""
        out = []
        if str(((self.cfg or {}).get("connection") or {}).get("method") or "static") == "static":
            disk = (self.cfg.get("sweep") or {}).get("disk_guards") if isinstance(self.cfg.get("sweep"), dict) else None
            out.append(arrtool.STATIC_GUARDS_WORDS + (" Your free-space floors (sweep.disk_guards) do too." if disk
                                                      else ""))
        inst = (self.report("fleet") or {}).get("instances") or {}
        cfg_i = (self.cfg or {}).get("instances") or {}
        unnamed = []
        for n, i in sorted(cfg_i.items()):
            if not isinstance(i, dict) or i.get("mode") == "protect" or i.get("app") not in ("radarr", "sonarr"):
                continue
            m = inst.get(n).get("matrix") if isinstance(inst.get(n), dict) else None
            if isinstance(m, dict) and not (m.get("naming_codec") and m.get("naming_group")):
                unnamed.append(n)
        if unnamed:
            out.append(Html("File names in " + _e(", ".join(unnamed)) + " still lack the codec or release group "
                            "(Setup's naming step): the search may replace good files it can't tell apart. "
                            "<a href='/naming'>Fix the names first →</a>"))
        return out

    def job_when(self, name):
        """how often a job runs, from its schedule, with no clock time (the owner may move it): "every 6 h",
        "nightly", "daily", "weekly"; "nightly" when the schedule can't be read"""
        try:
            spec = self.job_spec(name)
        except Exception:                    # noqa: BLE001
            spec = {}
        if spec.get("cron"):
            return "on its cron line"
        if isinstance(spec.get("every_hours"), (int, float)) and spec["every_hours"] > 0:
            return every_hours_words(spec["every_hours"])
        if spec.get("weekday") in WEEKDAYS:
            return "weekly"
        m = _HHMM.match(spec["at"]) if isinstance(spec.get("at"), str) else None
        if m and 7 <= int(m.group(1)) < 20:
            return "daily"
        return "nightly"

    def checklist(self, st):
        """first-run steps, each [label, done, what to do next]. The status page shows them until all are done."""
        fl = self.report("fleet") or {}
        inst = fl.get("instances") or {}
        unreach = [str(x) for x in fl.get("unreachable") or []]
        errs_ = fl.get("connect_errors") if isinstance(fl.get("connect_errors"), dict) else {}
        # a library whose appdata folder is gone: no address or key fixes it, so the step says to remove it
        gone = [n for n in unreach if "appdata folder is gone" in str(errs_.get(n) or "")]
        st["gone_libs"] = gone
        guards = st.get("guards") or []
        # "n/a": a static connection (no Unraid cache, mover or parity to read) or a guard turned off in
        # sweep.skip_guards. Nothing to wait for, so the step is done; only a guard that can't be read waits.
        waiting = [g.get("guard") for g in guards if g.get("state") not in ("ok", "n/a")]
        static = str(((self.cfg or {}).get("connection") or {}).get("method") or "static") == "static"
        jobs = st.get("jobs") or {}
        sp = self.score_profiles_hint()
        cfg_i = (self.cfg or {}).get("instances") or {}
        managed = [n for n, i in sorted(cfg_i.items()) if isinstance(i, dict) and i.get("mode") != "protect"
                   and i.get("app") in ("radarr", "sonarr")]
        # the naming fix: every managed library's file names carry codec and group (the Apps check reads the format)
        unread = [n for n in managed if n not in inst]
        def matrix(n):                  # a library's block or matrix of the wrong type reads as not named
            m = inst.get(n).get("matrix") if isinstance(inst.get(n), dict) else None
            return m if isinstance(m, dict) else {}
        unnamed = [n for n in managed if not matrix(n).get("naming_codec") or not matrix(n).get("naming_group")]
        x264 = ((self.cfg or {}).get("decisions") or {}).get("require_x264_text")
        x264_text = x264.get("enabled") if isinstance(x264, dict) else x264
        # a seeded config manages nothing yet (every library protect), so there is nothing to rename or require:
        # those two steps wait for the config step instead of showing as done
        edited = not self.config_unedited()
        return [
            ["page password", self.auth_on(), "set one on Settings with the setup code from the container's log: "
                                              "every page then asks for it"],
            ["config edited", not self.config_unedited() and not getattr(self, "config_refused", None),
             f"the config is refused: {self.config_refused}" if getattr(self, "config_refused", None) else
             # the config file's path is on About this page, not here: the two ways on the page come first
             "run the setup wizard (seven short steps). Or do it by hand on Settings → Libraries: pick the "
             "libraries to manage, name the quality profile(s) their titles use, and press Start the jobs at the top"
             if (self.cfg or {}).get("_seeded_by") else
             # after the wizard's Save there is no Start the jobs: what keeps this step open is the example setup
             # itself (every library Read only, no quality profile named)
             "make one library Managed and name the quality profile(s) its titles use: setup wizard steps 3 and 4, "
             "or by hand on Settings → Libraries"],
            # done once it ran through (exit 1 is "new findings", a finished run); a failed run says why
            ["fleet job ran", (jobs.get("fleet") or {}).get("rc") in (0, 1),
             ("the last Apps check failed: " + said_mid(last_run_words("fleet", jobs.get("fleet")).said))
             if (jobs.get("fleet") or {}).get("rc") not in (None, 0, 1) else
             f"runs at start, then {self.job_when('fleet')}; Run now starts it"],
            ["every library reachable", bool(inst) and not unreach,
             ("; ".join(x for x in (
                 ("its appdata folder is gone (deleted or archived), so remove it on Settings → Libraries: "
                  + ", ".join(gone)) if gone else "",
                 ("not reachable: " + ", ".join(n for n in unreach if n not in gone)) if len(gone) < len(unreach)
                 else "") if x)) if unreach else
             "waiting for the Apps check (it runs at start; Run now starts it). If a library can't be reached, fix "
             "its address on Settings → Libraries or its key on Settings → Keys"],
            ["first audit done", st.get("audit") is not None,
             f"runs on its own {self.job_when('audit')}, or press Run now"],
            ["VERIFY PASSED", bool(st.get("verify_passed")), sp or "on Changes: read What Apply changes, then press "
             "Apply…; the config check runs right after and marks this done"],
            ["naming fixed", edited and not unnamed, ("after the first Apps check reads each library's naming "
             "format") if unread else ("file names without codec or group: " + ", ".join(unnamed) +
             ". Preview, set the format, check one title, then rename the rest, step by step on Naming fix")
             if unnamed else "" if edited else "after the config step"],
            ["x264 text required", edited and (bool(x264_text) or not managed),
             x264_step_words(unnamed, self.x264_losses() if not x264_text and not unnamed else {},
                             os.path.exists(os.path.join(self.state_dir, "snapshot-files.json.gz")))
             if edited else "after the config step"],
            ["guards working", bool(guards) and not waiting,
             # a check that can't be read: what is wrong and the two ways out (Settings → General → Connection)
             (guard_choices_words(guard_gaps(guards)[0]) if len(guard_gaps(guards)) == 1 else
              " ".join(guard_gap_words(g) for g in guards if g.get("state") not in ("ok", "n/a")
                       and guard_not_set_up(g)))
             or ("waiting: " + ", ".join(str(w) for w in waiting)) if waiting else
             arrtool.STATIC_GUARDS_WORDS if static and guards else "no safety check reading yet"],
            ["private trackers", self.private_trackers_answered(),
             "the list goes on Settings → Rules → Queue cleaning rules, or press No private trackers."],
            ["phone alerts", bool(st.get("notify_on")) or notify_declined(self),
             "add a target on Settings → Notifications (an ntfy topic is the quickest), or press No thanks."],
            # on in the config, and not stopped by the owner (or on an error): the step follows the search's real state,
            # as Status' Upgrade search tile says it (B2: "done" here, "stopped by you" there)
            ["sweep enabled", bool((st.get("sweep") or {}).get("enabled")) and not sweep_stopped_word(st.get("sweep")),
             sweep_stopped_hint(st.get("sweep")) or
             "once the plan is applied and the safety checks work: turn it on here or on Settings → Schedule"],
        ]

    def guards(self):
        """host guards, cached for 60 s, so the status page and API don't run them (an SSH session with
        ssh-discovery) on every request, nor on the Docker healthcheck's poll every minute"""
        now = time.monotonic()
        c = getattr(self, "_guards_cache", None)
        if c and now - c[0] < GUARDS_TTL:
            return c[1]
        val = self._guards()
        # when the readings were taken: the Safety checks table says it (cached, so it can be a minute old)
        at = f"{self.clock():%H:%M}"
        if isinstance(val, tuple) and isinstance(val[0], list):
            val = ([dict(g, checked=at) if isinstance(g, dict) else g for g in val[0]],) + tuple(val[1:])
        self._guards_cache = (now, val)
        return val

    def healthz(self, live=False):
        """-> (ok, reason). Alive = the scheduler ticked recently, or the job holding it is within its time limit,
        and the config reads. Cheap: no arr, SSH or disk access. live (a liveness probe): a config edit that can't be
        read doesn't fail it. The service keeps running on the last good config, and a restart would not get past
        the bad file. In safe mode (the config was refused at start) it fails too, except as a liveness probe:
        the page stays up there so the owner can roll the config back."""
        now = time.monotonic()
        if getattr(self, "safe_mode", None) and not live:
            return False, f"safe mode: the config was refused at start: {self.safe_mode}"
        if getattr(self, "config_error", None) and not live:
            return False, self.config_error
        last = getattr(self, "last_tick", None)
        if last is None:
            return True, "starting"
        if now - last < HEALTH_TICK_MAX:
            return True, "ok"
        js = getattr(self, "job_started", None)
        if self.running and js is not None and now - js < self.job_timeout(self.running) * 60 + HEALTH_TICK_MAX:
            return True, f"running {self.running}"
        return False, f"scheduler has not ticked for {int(now - last)} s"

    def _guards(self):
        try:
            model = self.load_model()
            sw = dict({"max_cache_pct": 75}, **(self.cfg.get("sweep") or {}))
            bg = arrtool.cloudflare_check(model, sw)
            extra = [{k: bg[k] for k in ("guard", "state", "detail")}] if bg else []
            return arrtool.host_guards(model, sw) + extra, model.tool_info()
        except (arrtool.Abort, Exception) as e:
            return [{"guard": "config", "state": "wait", "detail": f"cannot load the config: {e}"}], None

    def sweep_progress(self):
        out = {"targets": None, "done": None, "remaining": None}
        tpath = os.path.join(self.state_dir, "sweep-targets.csv")
        spath = os.path.join(self.state_dir, "sweep-state.json")
        try:
            with open(tpath, newline="") as fh:
                rows = list(csv.DictReader(fh))
        except OSError:
            return out
        try:
            with open(spath) as fh:
                st = json.load(fh)
            st = st if isinstance(st, dict) else {}
        except (OSError, ValueError):
            st = {}
        days = (self.cfg.get("sweep") or {}).get("recheck_days", 30)
        cutoff = time.time() - days * 86400
        done = sum(1 for r in rows if _num(st.get(f"{r['instance']}:{r['id']}:{r['season']}")) >= cutoff)
        out.update(targets=len(rows), done=done, remaining=len(rows) - done)
        return out

    def audit_numbers(self):
        files = sorted(f for f in os.listdir(self.state_dir) if re.match(r"^audit-\d{8}-\d{6}\.md\Z", f))
        if not files:
            return None
        out = {"file": files[-1], "libraries": {}}
        cur = None
        with open(os.path.join(self.state_dir, files[-1]), errors="replace") as fh:
            for line in fh:
                m = re.match(r"^## (\S+)", line)
                if m:
                    cur = m.group(1)
                    out["libraries"][cur] = {"misscored": None, "titles": None, "protected": "PROTECTED" in line}
                m = re.match(r"^- mis-scored x265 files: (\d+) in (\d+) titles", line)
                if m and cur:
                    out["libraries"][cur].update(misscored=int(m.group(1)), titles=int(m.group(2)))
        return out

    def whatif_tiers(self):
        try:
            return arrtool.whatif_targets(self.load_model().d)
        except Exception:
            return []

    def whatif_libs(self):
        """the Managed libraries a rank move can be made for alone (What if's and Changes' library list); [] when the
        config doesn't load"""
        try:
            return [n for n, c in self.load_model().c["instances"].items() if c.get("mode") == "tiered"]
        except Exception:
            return []

    def whatif_by_lib(self):
        """[(the Managed libraries sharing a ladder, the What if ranks that ladder uses)] for What if's grouped
        list; [] when the config doesn't load (the list is then one, best first)"""
        try:
            model = self.load_model()
            targets = arrtool.whatif_targets(model.d)
            out = collections.OrderedDict()
            for n, c in model.c["instances"].items():
                if c.get("mode") != "tiered":
                    continue
                lad = tuple(t for t in arrtool.Builder(model, n).ladder() if t in targets)
                out.setdefault(lad, []).append(n)
            return [(", ".join(ns[:4]) + (f" and {len(ns) - 4} more" if len(ns) > 4 else ""), list(lad))
                    for lad, ns in out.items() if lad]
        except Exception:
            return []

    def whatif_refusal(self, group):
        """why What if can't move this group to any rank, in words, or '': a name that isn't a group (a pattern
        entry such as de[42]) or the only group in its x265 rank (move_refusal refuses every move then)"""
        if not WHATIF_GROUP_RX.match(group or ""):
            return ("What if moves one release group by its name: letters, digits and . _ + - only, up to 40 "
                    "characters. A rank entry that is a pattern (like de[42]) can't be moved here")
        try:
            d = self.load_model().d
            # refused for every rank: then for "none" (out of every list) too, which only an emptying move refuses
            return arrtool.move_refusal(d, group, "none") or "" if arrtool.sole_group_ranks(d, group) else ""
        except Exception:
            return ""

    def whatif_now(self, group, library=None):
        """the What if rank that holds the group now ('none' when nothing ranks it), or '' when no single rank does
        (a WEB or scene list) or the config doesn't load. library: in that library (its own rank moves laid on)"""
        if not WHATIF_GROUP_RX.match(group or ""):
            return ""
        try:
            m = self.load_model()
            return arrtool.rank_target(m.d_for(library) if library else m.d, group) or ""
        except Exception:
            return ""

    def groups(self):
        """groups-report.json, or None when missing, unreadable or not an object"""
        try:
            with open(os.path.join(self.state_dir, "groups-report.json")) as fh:
                rep = json.load(fh)
        except (OSError, ValueError):
            return None
        if not isinstance(rep, dict):
            return None
        rep = dict(rep)
        rep["groups"] = [g for g in rep.get("groups") or [] if isinstance(g, dict)] \
            if isinstance(rep.get("groups"), list) else []
        return rep

    def rank_suggestions(self):
        """arrtool.unplaced_suggestions over the last groups-report, trash-watch and dict-watch (known-groups.json)
        reports and the tier data in use, each row marked with a staged move of its group; [] when the config
        doesn't load"""
        try:
            d = self.load_model().d
        except Exception:                     # a config that doesn't load: no suggestions, the page still shows
            return []
        rows = arrtool.unplaced_suggestions(d, self.groups(), self.report("trash"),
                                            read_json_or_none(os.path.join(self.state_dir, "known-groups.json")))
        moves = {str(e.get("group") or "").lower(): e.get("tier") for e in self.pending_edits()
                 if isinstance(e, dict) and e.get("kind") == "move"}
        for r in rows:
            r["staged"] = moves.get(r["group"].lower())
        return rows

    def _safe_summary(self):
        try:
            s = self.summary()
            return {k: s.get(k) for k in ("ok", "verify_age_h", "searches_today", "x265_pct", "saved_gb_30d")}
        except Exception:
            return {}

    def summary(self):
        """flat numbers for Homepage, Uptime Kuma and the like: files this service already wrote, no arr call"""
        now = self.clock()
        ver = self.read_verified()
        va = parse_iso(ver.get("at"))
        libs, _ = trends(self.state_dir, 30)
        # the same 24 h count as Status' tile and Tasks (sweep-history), not the lanes' calendar-day tally
        today = sweep_day_counts(self.state_dir, now)["searches"]
        q = self.report("queue") or {}
        up = self.report("upgrades") or {}
        cut = (now - datetime.timedelta(days=7)).isoformat()
        ups = sum(1 for v in (up.get("instances") or {}).values() if isinstance(v, dict)
                  for r in (v.get("recent") if isinstance(v.get("recent"), list) else [])
                  if isinstance(r, dict) and r.get("change") == "up" and str(r.get("date") or "") >= cut)
        saved = [_int(v["space"]["30"].get("saved")) for v in (up.get("instances") or {}).values()
                 if isinstance(v, dict) and isinstance(v.get("space"), dict) and isinstance(v["space"].get("30"), dict)]
        # G1 S2: the x265 share, mis-scored and cutoff counts over the scored libraries only, by the same function
        # Trends and the weekly report use (a Read only library isn't audited: its old history is not counted)
        ro_now = set(read_only_libs(self.cfg)[0])
        scored = {n: v for n, v in libs.items() if n not in ro_now}
        open_alerts = sum(1 for t in list(self.alerts.values()) if parse_iso(t) and (now - parse_iso(t)).total_seconds() < 86400)
        failing = [n for n, j in self.jobs_now().items() if job_failing(n, j) and self.job_spec(n).get("enabled") is not False]
        verify_age = round((now - va).total_seconds() / 3600, 1) if va else None
        # the Read only libraries the audit doesn't score (weekly_data's list): absent from the numbers, not 0
        not_checked = list(read_only_libs(self.cfg)[0])
        return {"ok": bool(va) and verify_age < 48 and not failing, "verify_age_h": verify_age,
                "sweep_state": self.sweep.get("state"), "searches_today": today,
                "misscored": sum(v["misscored_now"] or 0 for v in scored.values()),
                "queue_needs_you": sum(1 for r in q.get("rows") or [] if r.get("category") == "needs_you"),
                "upgrades_7d": ups, "x265_pct": libs_x265_share(scored),
                "saved_gb_30d": round(sum(saved) / 1e9, 1) if saved else None,
                "cutoff_unmet": sum(v["cutoff_now"] or 0 for v in scored.values()), "open_alerts": open_alerts,
                "failing_jobs": failing, "open_problems": (probs := sorted(self.problems_now())),
                # the same two in the page's words, for a dashboard or a phone (the two above are stable ids)
                "failing_jobs_text": [job_label(n)[0] for n in failing],
                "open_problems_text": [alert_title(k) for k in probs],
                "to_fix": sum((tf := self._safe_fix_counts()).values()), "to_fix_by_area": tf,
                "libraries": [{"name": n, "x265_pct": v["x265_now"], "misscored": v["misscored_now"],
                               "cutoff_unmet": v["cutoff_now"], "files": v["files"],
                               "free_gb": round(v["free_now"] / 1e9) if v["free_now"] is not None else None,
                               "free_bytes": v["free_now"], "days_left": v["days_left"]} for n, v in libs.items()],
                "not_checked": not_checked}

    def metrics(self):
        """Prometheus text format, optimizearr_ prefix, library and job labels only (no titles or groups)"""
        s = self.summary()
        L = []

        def m(name, help_, typ, vals):
            L.append(f"# HELP optimizearr_{name} {help_}")
            L.append(f"# TYPE optimizearr_{name} {typ}")
            for labels, v in vals:
                if v is None:
                    continue
                lab = ",".join(f'{k}="{prom_label(x)}"' for k, x in labels.items())
                L.append(f"optimizearr_{name}{{{lab}}} {prom_value(v)}" if lab else
                         f"optimizearr_{name} {prom_value(v)}")
        m("up", "1 when verify passed in the last 48 h and no job crashed", "gauge", [({}, 1 if s["ok"] else 0)])
        m("verify_age_hours", "hours since the last verify passed", "gauge", [({}, s["verify_age_h"])])
        m("searches_24h", "sweep searches in the last 24 h", "gauge", [({}, s["searches_today"])])
        m("queue_needs_you", "queued downloads that need a manual import", "gauge", [({}, s["queue_needs_you"])])
        m("upgrades_7d", "upgrades imported in the last 7 days", "gauge", [({}, s["upgrades_7d"])])
        m("space_saved_30d_bytes", "bytes upgrades freed in 30 days (negative when they grew the library)", "gauge",
          [({}, s["saved_gb_30d"] * 1e9 if s["saved_gb_30d"] is not None else None)])
        m("open_alerts", "alerts sent in the last 24 h", "gauge", [({}, s["open_alerts"])])
        m("open_problems", "high alerts not resolved yet", "gauge", [({}, len(s["open_problems"]))])
        m("to_fix", "items on the To fix page (ignored ones left out)", "gauge",
          [({"area": a}, n) for a, n in s["to_fix_by_area"].items()] or [({"area": "none"}, 0)])
        libs = s["libraries"]
        m("files", "files per library", "gauge", [({"library": x["name"]}, x["files"]) for x in libs])
        m("x265_ratio", "share of files that are x265", "gauge",
          [({"library": x["name"]}, x["x265_pct"] / 100 if x["x265_pct"] is not None else None) for x in libs])
        m("misscored", "x265 files scored as something else", "gauge",
          [({"library": x["name"]}, x["misscored"]) for x in libs])
        m("cutoff_unmet", "titles below the profile cutoff", "gauge",
          [({"library": x["name"]}, x["cutoff_unmet"]) for x in libs])
        m("free_bytes", "free space where the library lives", "gauge",
          [({"library": x["name"]}, x.get("free_bytes") if x.get("free_bytes") is not None else
            (x["free_gb"] * 1e9 if x["free_gb"] is not None else None)) for x in libs])
        m("disk_days_left", "days until the library's disk is full at the last 30 days' rate (absent: not filling)",
          "gauge", [({"library": x["name"]}, x.get("days_left")) for x in libs])
        m("info", "this Optimizearr's version (the value is always 1)", "gauge", [({"version": arrtool.VERSION}, 1)])
        m("job_last_rc", "exit code of each job's last run", "gauge",
          [({"job": n}, j.get("rc")) for n, j in sorted(self.jobs_now().items()) if isinstance(j, dict)])
        m("job_fails", "1 when the job's last run failed (as the status page counts it), else 0", "gauge",
          [({"job": n}, 1 if job_failing(n, j) else 0) for n, j in sorted(self.jobs_now().items())
           if isinstance(j, dict) and j.get("rc") is not None])
        m("job_last_run_timestamp_seconds", "when each job last ran", "gauge",
          [({"job": n}, parse_iso(j.get("last")).timestamp() if parse_iso(j.get("last")) else None)
           for n, j in sorted(self.jobs_now().items()) if isinstance(j, dict)])
        return "\n".join(L) + "\n"

    def weekly_past(self, weeks_ago, now=None):
        """an earlier week of the weekly report: only its library numbers, from the audit history (the rest of the
        report is today's reports and isn't kept per week), as they stood at the end of that week (Sunday 23:59:59):
        the same Monday-to-Sunday weeks history_weeks_back counts, so "‹" never leads to a week with no history"""
        cur = now or self.clock()
        then = cur - datetime.timedelta(weeks=weeks_ago)
        sunday = then.date() + datetime.timedelta(days=6 - then.weekday())
        now = min(cur, datetime.datetime.combine(sunday, datetime.time(23, 59, 59)))
        every = weekly_numbers(self.state_dir, now)
        # the current week's rule: a Read only library isn't checked, so it is never in a share (the weeks compare)
        ro, _ = read_only_libs(self.cfg)
        libs = {n: v for n, v in every.items() if n not in set(ro)}
        y, w, _ = now.isocalendar()
        return {"week": f"{y}-W{w:02d}", "at": iso(now), "headline": "", "libraries": libs, "past": True,
                "not_checked": [n for n in ro if n not in libs],
                # the audit ran that week, on Read only libraries alone: not an empty week
                "only_read_only": bool(every) and not libs,
                "weeks_back": history_weeks_back(self.state_dir, cur, skip=ro)}

    def weekly_data(self, now=None):
        """the weekly report as data; /report/weekly renders it, the Sunday push carries the headline"""
        now = now or self.clock()
        libs = weekly_numbers(self.state_dir, now)
        _ro_now, _ = read_only_libs(self.cfg)
        libs = {n: v for n, v in libs.items() if n not in set(_ro_now)}       # not checked, never a share
        up = self.report("upgrades") or {}
        q = self.report("queue") or {}
        cnt = collections.Counter()
        for v in (up.get("instances") or {}).values() if isinstance(up.get("instances"), dict) else []:
            c = v.get("counts") if isinstance(v, dict) else None
            for k, x in (c.items() if isinstance(c, dict) else []):
                cnt[k] += _int(x)
        try:
            with open(os.path.join(self.state_dir, "sweep-state.json")) as fh:
                ss = json.load(fh)
        except (OSError, ValueError):
            ss = {}
        wk = time.time() - 7 * 86400
        searched = sum(1 for k, v in (ss.items() if isinstance(ss, dict) else [])
                       if not k.startswith("_") and isinstance(v, (int, float)) and v >= wk)
        qrows = q.get("rows") if isinstance(q, dict) and isinstance(q.get("rows"), list) else []
        removals = collections.Counter(str(r.get("category"))[:40] for r in qrows
                                       if isinstance(r, dict) and r.get("act"))
        items = self.fix_items()
        fixc = self.fix_counts(items)
        needs = [f"{FIX_AREAS[a]}: {n}" + (f" ({k} new this week)" if (k := sum(
            1 for x in items if x["area"] == a and not x["ignored"] and x.get("new"))) else "")
                 for a, n in fixc.items()]
        needs_areas = list(fixc)
        wsaved = [_int(((v.get("space") or {}).get("7") or {}).get("saved")) for v in (up.get("instances") or {}).values()
                  if isinstance(v, dict) and isinstance(v.get("space"), dict) and isinstance(v["space"].get("7"), dict)]
        # the upgrade report counts its own window (30 days by default): its numbers say so, never "this week"
        up_days = _int(up.get("days")) if _int(up.get("days")) > 0 else 30
        robots = [f"titles searched by the upgrade search in 7 days: {searched}",
                  f"upgrades imported in {up_days} days: " + (", ".join(f"{cnt[k]} {w}" for k, w in UPGRADE_KIND_WORDS
                                                                     if cnt.get(k)) or "nothing imported")]
        links = ["/search", "/upgrades"]
        if removals:
            robots.append(f"queue clean-up, last run ({'removed' if q.get('applied') else 'report only, would remove'}): "
                          + ", ".join(f"{k} {v}" for k, v in removals.most_common()))
            links.append("/queue")
        # "on" as Tasks and Status count it: turned on, and its app is set up (render_jobs' rule)
        conf = sorted(k for k in JOB_NEEDS_APPS if self.cfg.get(k))
        on = {n: j for n, j in self.jobs_now().items()
              if isinstance(j, dict) and self.job_spec(n).get("enabled") is not False
              and not job_missing_app(n, conf)}
        ok_jobs = sum(1 for n, j in on.items() if j.get("rc") is not None and not job_failing(n, j))
        robots.append(f"jobs that are on and worked last time: {ok_jobs} of {len(on)}")
        links.append("/system/tasks")
        # each failing job by name, its line opening its log (the count above says how many)
        for n in sorted(n for n, j in on.items() if job_failing(n, j)):
            robots.append(f"failed last time: {job_label(n)[0]}")
            links.append(page_url("/system/logs", job=n))
        if wsaved:
            robots.insert(1, f"space saved by upgrades in 7 days: {arrtool.fmt_bytes_signed(sum(wsaved))}")
            links.insert(1, "/upgrades")
        sa, rq, us = self.report("subs") or {}, self.report("requests") or {}, self.report("usenet") or {}
        nosub = sum(_int(x.get("files")) for v in (sa.get("instances") or {}).values() if isinstance(v, dict)
                    for x in v.get("missing") or [] if isinstance(x, dict)) if isinstance(sa.get("instances"), dict) else 0
        if sa:
            robots.append(f"files with no subtitle in your language: {nosub}")
            links.append("")
        if rq:
            robots.append(f"open Seerr requests not in your media server yet: {len(rq.get('requests') or [])}")
            links.append("")
        if us:
            robots.append(f"Usenet download client findings: {len(us.get('findings') or [])}")
            links.append("")
        sto, wat = self.report("storage") or {}, self.report("watch") or {}
        if sto:
            fsr = sto.get("fs") if isinstance(sto.get("fs"), dict) else {}

            def fs_count(k):
                # M29 (1.0.6): the report's count, else its list's length (a report with only the lists said 0
                # here while To fix listed them), so this line adds up to Needs you's storage count
                v = fsr.get(f"{k}_count")
                return _int(v) if isinstance(v, int) and not isinstance(v, bool) else \
                    len(fsr.get(k)) if isinstance(fsr.get(k), list) else 0
            robots.append(f"storage: {plural(len(sto.get('duplicates') or []), 'duplicate')}, "
                          f"{plural(fs_count('untracked'), 'untracked file')}, "
                          f"{fs_count('not_linked')} not hardlinked")
            links.append("/storage")
        if wat and isinstance(wat.get("totals"), dict):
            t = wat["totals"]
            robots.append(f"watch history: {_int(t.get('efficient'))} for Efficient "
                          f"(about {t.get('gb_reclaimable')} GB), {_int(t.get('keep'))} for Keep")
            links.append("")
        sc = self.report("scorecard") or {}
        ranked = [r for r in sc.get("indexers") or [] if isinstance(r, dict) and isinstance(r.get("success"), int)
                  and _int(r.get("resolved")) >= arrtool.SCORE_MIN_GRABS]
        if len(ranked) >= 2:
            ranked.sort(key=lambda r: -r["success"])
            robots.append(f"indexers (30 days, share of grabs imported): best {ranked[0].get('indexer')} "
                          f"{ranked[0]['success']}%, worst {ranked[-1].get('indexer')} {ranked[-1]['success']}%")
            links.append("/indexers")
        files = sum(v.get("files") or 0 for v in libs.values())
        share = round(sum((v["x265_now"] or 0) * (v.get("files") or 0) for v in libs.values()) / files, 1) \
            if files else None
        then_files = sum(v.get("files") or 0 for v in libs.values() if v.get("x265_4w") is not None)
        then = round(sum(v["x265_4w"] * (v.get("files") or 0) for v in libs.values() if v.get("x265_4w") is not None)
                     / then_files, 1) if then_files else None
        y, w, _ = now.isocalendar()
        ro, managed = read_only_libs(self.cfg)
        ro = [n for n in ro if n not in libs]
        # Read only libraries aren't audited: "not checked", never a 0 or "no history yet" that reads as pending
        head = (f"x265 {share}%" + (f" ({share - then:+.1f} pts in 4 weeks)" if share is not None and then is not None
                                    else "") if share is not None else
                "x265 not checked (every library is Read only)" if ro and not managed else "no audit history yet")
        ftc = tab_counts(fixc)          # the sidebar's Problems and Status' To decide, the same numbers
        head += (f" · {plural(cnt.get('up', 0), 'upgrade')} in {up_days} days · {plural(ftc['problems'], 'problem')}"
                 f" · {ftc['suggestions'] + ftc['storage']} to decide")
        return {"week": f"{y}-W{w:02d}", "at": iso(now), "headline": head, "x265_pct": share, "x265_pct_4w": then,
                "libraries": libs, "not_checked": ro, "needs_you": needs, "needs_areas": needs_areas, "to_fix": fixc, "robots": robots, "upgrades": dict(cnt),
                "upgrades_days": up_days, "robot_links": links, "saved_7d": sum(wsaved) if wsaved else None,
                "weeks_back": history_weeks_back(self.state_dir, now, skip=_ro_now)}

    def weekly_message(self, d):
        """the weekly push's (title, body) from weekly_data()"""
        # every tab's count first, so an area cut from the list below is still counted, and the cut is said
        needs = d["needs_you"] or []
        ftc = tab_counts(d.get("to_fix") if isinstance(d.get("to_fix"), dict) else {})
        tabs = " · ".join(f"{w} {ftc[t]}" for t, w in (("problems", "Problems"), ("suggestions", "Suggestions"),
                                                      ("storage", "Storage ideas")) if ftc.get(t))
        body = d["headline"] + (f"\n{tabs}" if tabs else "") + \
            ("\n" + "\n".join("- " + x for x in needs[:8]) if needs else "") + \
            (f"\n… and {len(needs) - 8} more on To fix" if len(needs) > 8 else "")
        base = (self.cfg.get("notify") or {}).get("base_url")
        if base:
            body += f"\n{str(base).rstrip('/')}/report/weekly"
        return f"Optimizearr: weekly report {d['week']}", body[:4000]

    def notify_preview(self):
        """Settings -> Notifications: what the daily digest and the weekly report would send now. Read-only: builds
        the same text the senders build, sends nothing and changes no state (no digest is emptied, no time
        recorded). Redacted like every page."""
        with self.lock:
            digest, problems = list(self.digest), dict(self.problems)
        out = {"digest": None, "weekly": None}
        if digest_due(digest, problems, self.clock()):      # the senders' own rule, so a preview is what goes
            t, b = digest_message(digest, problems)
            out["digest"] = {"title": t, "body": SECRET_RX.sub("[redacted]", b), "items": len(digest),
                             # S2: the open alerts' titles, one bullet each (a title can hold ", " itself)
                             "open": [SECRET_RX.sub("[redacted]", alert_title(k)) for k in sorted(problems)]}
        elif problems:
            out["digest"] = {"title": "", "body": "", "items": 0, "none": "Nothing would be sent: open problems are "
                             "pushed on their own (with reminders at 24 h and 72 h) and join the digest after that."}
        try:
            t, b = self.weekly_message(self.weekly_data())
            out["weekly"] = {"title": t, "body": SECRET_RX.sub("[redacted]", b)}
        except Exception as e:                  # a report file in a shape weekly_data can't read: say so, no crash
            out["weekly"] = {"title": "", "body": "", "error": SECRET_RX.sub("[redacted]", str(e))[:200]}
        return out

    def weekly_report(self, now):
        """write state/reports/<year>-W<nn>.html and push the headline (one low push, with a link if base_url)"""
        d = self.weekly_data(now)
        os.makedirs(os.path.join(self.state_dir, "reports"), exist_ok=True)
        path = os.path.join(self.state_dir, "reports", f"{d['week']}.html")
        with open(path + ".tmp", "w", encoding="utf-8") as fh:
            fh.write(render_weekly(d))
            fh.flush()
            os.fsync(fh.fileno())
        os.replace(path + ".tmp", path)
        self.last_weekly = iso(now)
        title, body = self.weekly_message(d)
        self._send(title, body, "low", "weekly")
        self.save()
        return d

    def _maybe_weekly(self, now):
        spec = (self.cfg.get("notify") or {}).get("weekly_at", "Sun 09:00")
        m = re.match(r"^\s*(Mon|Tue|Wed|Thu|Fri|Sat|Sun)\w*\s+(\d{1,2}):(\d{2})\s*\Z", str(spec or ""), re.I)
        if not m or int(m.group(2)) > 23 or int(m.group(3)) > 59:
            return
        dow = ["mon", "tue", "wed", "thu", "fri", "sat", "sun"].index(m.group(1).lower())
        due = (now - datetime.timedelta(days=(now.weekday() - dow) % 7)).replace(
            hour=int(m.group(2)), minute=int(m.group(3)), second=0, microsecond=0)
        if due > now:
            due -= datetime.timedelta(days=7)
        last = parse_iso(self.last_weekly)
        if last is None:                         # a fresh install: start counting from now, no report at once
            self.last_weekly = iso(now)
            return
        if last < due <= now:
            self.weekly_report(now)

    def fix_items(self):
        """every open thing to fix (_fix_items_build), once per change of what it reads when the page cache is on; each
        caller gets its own copy"""
        return self.page_memo("fix_items", self._fix_items_build, _page_copy)

    def _fix_items_build(self):
        """every open thing to fix, from every report this service keeps; ignored ones are marked, not dropped"""
        items = []

        def add(area, lib, ident, what, detail="", fix="", cmd=None, link=None, overlay=None, files=None, kind=None,
                path=None, arr_path=None, ext=None, acts=None, snooze=None, means=None, stage=None, rule=None,
                gate=None, go=None, arr_says=None, why=None, setup_variant=None, filed=None, lines=None):
            items.append({"id": f"{area}:{lib or '-'}:{ident}", "area": area, "library": lib, "what": what,
                          "detail": detail, "fix": fix, "cmd": cmd, "link": link, "overlay": overlay})
            if filed:
                # 1.0.7: filed as fine, with the reason: shown in its section's "Filed as fine (N)" fold, never
                # counted (a note), never hidden without a word
                items[-1].update(filed=str(filed), info=True)
            for k_, v_ in (("files", files), ("kind", kind), ("path", path), ("arr_path", arr_path), ("ext", ext),
                           ("acts", acts), ("snooze", snooze), ("means", means), ("stage", stage), ("rule", rule),
                           ("gate", gate), ("go", go), ("arr_says", arr_says), ("why", why),
                           ("setup_variant", setup_variant), ("lines", lines)):
                if v_:
                    items[-1][k_] = v_
            return items[-1]
        jobs_now = self.jobs_now()
        probs_now = self.problems_now()
        # one library that is down is one row, as on Status → Broken now (round 26, R2): the Apps check's "not
        # reachable" alert and the checks that failed because of it are said under it, not as rows of their own
        fl_ = fleet_summary(self.report("fleet")) or {}
        errs_ = fl_.get("connect_errors") if isinstance(fl_.get("connect_errors"), dict) else {}
        tied_ = set()
        for lib in [str(x) for x in fl_.get("unreachable") or []][:20]:
            tied = [k for k, p in sorted(probs_now.items()) if k not in tied_ and (
                _lib_named(lib, p.get("msg")) or (k == "fleet problems" and "not reachable" in str(p.get("msg") or "")))]
            tied_.update(tied)
            also = sorted({"Config check" if k == "verify failed" else job_label(k[len("job failed: "):])[0]
                           for k in tied if k == "verify failed" or k.startswith("job failed: ")} |
                          {job_label(n)[0] for n, j in jobs_now.items() if isinstance(j, dict)
                           and job_pill(n, j)[0] == "failed" and _lib_named(lib, j.get("summary"))})
            ew = error_words(errs_.get(lib) or "not answering", lib=lib)
            named = ew.kind in ERROR_WORDS and _lib_named(lib, ew.head)
            head = ew.head if named else f"{lib} isn't answering"
            tail = re.sub(r"^\((.*)\)$", r"\1", ew.tail.strip(" :;,.")).strip() if named else ew.said
            how = ew.fix_text.rstrip(". ")
            if not how and tail:            # the words say what to do ("look at its own log …, then check again")
                how, tail = re.sub(r",? then check again\.?$", "", tail).rstrip(". "), ""
            detail = ((lambda t_: t_ if t_[-1:] in ".?!" else t_ + ".")(sentence(tail)) if tail else "") + (
                f" {' and '.join([', '.join(also[:-1]), also[-1]]) if len(also) > 1 else also[0]} failed because of "
                "it too." if also else "") + (f" The exact error: {ew.detail}" if ew.detail else "")
            how = how or "Check that it is running, and its address and key on Settings"
            add("problem", lib, f"down:{lib}", head, detail.strip(), how + ", then press Check apps again.",
                link=f"/settings?tab=libraries#lib-{lib}" if _LIB_ANCHOR_RX.match(lib) else "/apps",
                go="Its settings" if _LIB_ANCHOR_RX.match(lib) else "Apps")
            items[-1]["run"] = "fleet"
        for k, p in sorted(probs_now.items()):
            jn = k[len("job failed: "):] if k.startswith("job failed: ") else None
            if jn and job_found_something(jn, jobs_now.get(jn)):
                # an older version's "job failed" for a report that only found something: not broken, and left
                # out here as Status → Broken now leaves it out, so the counts agree (the next start closes it)
                continue
            if k in tied_:
                continue                    # said under the row of the library that is down, above
            words, href, label = alert_fix(k)
            job = problem_job(k)
            # the same words as Status → Broken now (problem_words): the plain line, then the exact error
            ew = problem_words(k, p.get("msg"))
            how = ew.fix_text.rstrip(". ")
            stage = None
            href, label = alert_place(k, ew, href, label)
            # the words name only buttons the row shows: the place it is fixed first, Run again beside it (round 26,
            # D6: as on Status, never under More)
            if k == "apply from the page failed":
                # Changes' own Run plan again (the same button and POST, read-only on the arrs), then Changes
                stage = {"action": "/changes/plan", "fields": {}, "label": "Run plan again"}
                href, label = "/changes#plan", "Changes"
                what_do = "Press Run plan again on the row, read the new plan on Changes, then Apply"
            elif how:
                what_do = how
            elif "/system/logs" in str(href):
                what_do = f"Open {label or 'Its log'} on the row and fix what it says"
            elif href and label:
                what_do = f"Press {label} on the row to go where it is fixed, and fix what it says"
            else:
                what_do = "Fix what it says"
            # the Apps check's "FLEET: 0 danger, 1 warning, …" line is said in words already: no raw line after it
            detail_ = "" if k == "fleet problems" and _FLEET_SUM_RX.match(str(ew.detail or "").strip()) else ew.detail
            # "each row clears itself when its check passes" is said once, in the section's intro (D6)
            # a list (one library a line) is shown as lines on the row; the detail keeps it whole for search
            lead_, lines_ = problem_lines(k, ew, p.get("msg"))
            if k == "verify failed" and ew.kind == "said" and verify_lines(ew.said):
                lead_, lines_ = "", [(None, x) for x in verify_lines(ew.said)]
            if k == "apply from the page failed" and lines_:
                detail_ = ""                # the raw "- a; - b" line says the same as the lines
            add("problem", None, k, sentence(words),
                ew.said + (f" The exact error: {detail_}" if detail_ else ""),
                what_do + (f", then press {RUN_AGAIN_WORDS.get(job, 'Run again')}" if job else "") + ".",
                link=href or "/", go=label or None, stage=stage,
                lines=[lead_] * bool(lead_) + [f"{n}: {w}" if n else w for n, w in lines_] if lines_ else None)
            if job:
                items[-1]["run"] = job
        q = self.report("queue") or {}
        qmarks = self.queue_marks(q.get("at"))
        for r in q.get("rows") or []:
            if r.get("category") == "needs_you":
                raw = str(r.get("detail") or r.get("release") or "")
                plain_ = queue_reason_words(raw, r.get("instance"))
                add("queue", r.get("instance"), r.get("downloadId") or r.get("id") or r.get("title"),
                    str(r.get("title") or "?"), plain_ or raw,
                    "These finished downloading, but Radarr/Sonarr didn't import them. Import… shows what it would "
                    "import and asks first; one without it is imported by hand in the arr (Activity → Queue → Manual "
                    "Import).",
                    link=f"/queue#{queue_row_id(r)}", acts=queue_acts(r, self.libs(), qmarks),
                    arr_says=raw if plain_ else None)
        if not q.get("applied") and self.job_spec("queue-clean").get("apply") is not True:
            for r in q.get("rows") or []:
                if r.get("category") == "needs_you" or r.get("removed") or not (r.get("act") or _strikes_out(r)):
                    continue
                cat = str(r.get("category") or "")
                why = "a fake" if cat == "fake" else "its strikes ran out"
                add("queue", r.get("instance"), "rm:" + str(r.get("downloadId") or r.get("id") or r.get("title")),
                    str(r.get("title") or "?"), f"Would be removed ({why}): {r.get('detail') or r.get('release') or ''}",
                    # H5: the button each row has (Remove…); a torrent's blocklist one is under More
                    "Queue cleaning would remove these, but it only reports for now. Remove… on the row takes one "
                    "out (asks first). For a torrent, Remove and blocklist… under More also stops the arr grabbing it "
                    "again, and the arr searches for another copy.",
                    link=f"/queue#{queue_row_id(r)}", acts=queue_acts(r, self.libs(), qmarks))
        dj = self.jobs.get("drift") or {}
        if dj.get("rc") == 1 and not self.drift_stale():
            sp = self.score_profiles_hint()
            summ = str(dj.get("summary") or "")
            if sp:
                add("drift", None, "live", "No quality profile is scored yet", sp,
                    "Name the profile(s) on Settings, Libraries (quality profiles to score), then review the plan on "
                    "Changes and apply it.", cmd=self.cli_line(["doctor"]), link="/changes")
            elif only_unreachable(summ):
                add("drift", None, "live", "A library can't be reached", summ,
                    "Check its address and key (Settings, Libraries and Keys), then run the Apps check.",
                    link="/apps#unreachable")
            else:
                add("drift", None, "live", "A format or score was changed in the arr by hand",
                    summary_text(dj.get("summary") or ""),
                    "Nothing is broken: the owner decides whether to keep it. To put the config's version back, Plan "
                    "it on Changes, then Apply. To keep the arr's edit, put it in config/overlay.json or stage a "
                    "score override instead.", cmd=self.cli_line(["plan"]), link="/changes#plan")
        fl = self.report("fleet") or {}
        for n, v in sorted((fl.get("instances") or {}).items()):
            for h in v.get("health") or []:
                if str(h.get("type")).lower() == "error":
                    src = str(h.get("source") or "")
                    add("health", n, f"h:{h.get('source')}", src or "health",
                        str(h.get("message") or ""), f"Open {n} ↗: its System → Status page shows this message. "
                        "Fix the cause there, then check again on Apps.", link="/apps",
                        means=CHECK_MEANS.get(src), arr_path=open_path("arr", src))
            for f in v.get("findings") or []:
                if f.get("sev") == "danger":
                    ck = str(f.get("check") or "")
                    add("health", n, f"f:{f.get('check')}", ck or "finding", str(f.get("msg") or ""),
                        str(f.get("fix") or ""), link="/apps", means=CHECK_MEANS.get(ck),
                        arr_path=open_path("arr", ck))
        mm = self.mismatches() or {}
        remuxl = self.remuxlabel_rows()
        for n, v in sorted((mm.get("instances") or {}).items() if isinstance(mm.get("instances"), dict) else []):
            if not isinstance(v, dict) or not isinstance(v.get("counts") or {}, dict):
                continue                  # a library's block from another version or a hand edit: skipped, not a 500
            for cause, c in sorted((v.get("counts") or {}).items(), key=lambda kv: -_int(kv[1])):
                if _int(c):
                    long_ = arrtool.MISMATCH_CAUSES.get(cause, cause)
                    fix = MISMATCH_CAUSE_FIX.get(cause, MISMATCH_FIX_DEFAULT)
                    if cause == "no_tier_match" and isinstance(v.get("rows"), list):
                        gc, nr = no_rank_split(x for x in v["rows"] if isinstance(x, dict) and x.get("cause") == cause)
                        fix = fix if gc >= nr else MISMATCH_NO_RANK_MIXED_FIX
                    add("misscored", n, cause, f"{plural(c, 'file')}: {MISMATCH_CAUSE_SHORT.get(cause, long_)}", "",
                        fix,
                        link=page_url("/mismatches", lib=n, kind=cause), means=long_)
                    items[-1]["nfiles"] = _int(c)      # the files this row stands for (To fix's "N files in M groups")
                    # the titles Rename… would fix, for Rename selected… (the same gate, at most 10, each
                    # previewed on its confirm page) right on the row
                    if cause in MISMATCH_RENAME_CAUSES:
                        picks = []
                        for x in v.get("rows") or [] if isinstance(v.get("rows"), list) else []:
                            k = rename_key(n, x, self.libs()) if isinstance(x, dict) and x.get("cause") == cause \
                                else None
                            if k and rename_pick(k) not in picks:
                                picks.append(rename_pick(k))
                        if picks:
                            items[-1]["rename"] = picks[:BULK_RENAME_MAX]
                            items[-1]["rename_more"] = len(picks) > BULK_RENAME_MAX
                        else:
                            # no Rename… on the row (the names carry the group and codec already, or the library
                            # can't be renamed from the page): the advice says what helps instead (round 26, D3)
                            items[-1]["fix"] = MISMATCH_NO_RENAME_FIX.get(cause, fix)
                    # the titles the row stands for, by name (round 26, D4): "Gladiator (2000)", or two and "+N more"
                    items[-1]["titles"] = mismatch_row_titles(n, cause, v.get("rows"))
                    one = [t for t in items[-1]["titles"] if t[0]]
                    if cause == "no_release_name" and len(one) == 1 and one[0][1]:
                        items[-1]["open_title"] = one[0][:2]     # its advice: open the title, use Replace file…
                    if _int(c) == 1:                            # G1: one file is "this file", not "these files"
                        items[-1]["fix"] = one_file_fix(items[-1]["fix"])
            for r in (v.get("remux") or [])[:200]:
                if not isinstance(r, dict):
                    continue
                # the name it was grabbed as is said once, on its own line ("Grabbed as:"), not inside a reason; the
                # file's own name is "File now:" (it may say Remux: that is the arr's label, copied into the name)
                grabbed = next((m.group(1) for m in (_REMUX_REL_RX.match(x) for x in _strs(r.get("why"))) if m), "")
                why = "; ".join(_REMUX_REL_RX.sub("the name it was grabbed as doesn't say Remux", x)
                                for x in _strs(r.get("why")))
                rl = remuxl.get(f"mislabeled-remux:{n}:{r.get('file') or r.get('name')}")
                add("mislabeled-remux", n, r.get("file") or r.get("name"), _title(r),
                    f"labeled {r.get('quality') or '?'}; it is an encode, so it should be {r.get('to') or '?'}",
                    REMUX_FIX if rl and rl["ok"] else REMUX_FIX_NO + (rl["why"] if rl else "press Check again") + ".",
                    gate={"action": REMUX_POST, "fields": {"id": f"mislabeled-remux:{n}:{r.get('file') or r.get('name')}"},
                          "label": "Fix the label…", "cls": "pri"} if rl and rl["ok"] else None,
                    why=([f"Why: {why[:1].upper() + why[1:]}."] if why else [])
                    + ([f"File now: {r.get('name')}"] if r.get("name") else [])
                    + ([f"Grabbed as: {grabbed}"] if grabbed else []),
                    cmd=self.cli_line(["repair-quality", "--only", n]),
                    link=title_href(n, r["item"]) if _int(r.get("item")) > 0 else None, means=REMUX_MEANS)
        self.file_only_fix_rows(add)
        ic = self.report("import-check") or {}
        wanted = self.import_languages()
        broken, lang_rows = [], []        # every library's rows, then added worst first (import) / missing first
        groups = language_fix_groups(ic, wanted, self.libs(), broken)
        audio_relabel = replace = self.replabel_rows(groups)
        for n, app, key, kind, grp, has_missing in groups:
            kw = self._language_fix_row(n, app, key, kind, grp, has_missing, wanted, audio_relabel)
            lang_rows.append((("missing", "first", "tag").index(kind), kw))
            who = next((w for _, _, _, w in grp if w), "")
            g_ = kw.get("gate")
            if kind == "first" and not kw.get("filed"):
                if isinstance(g_, dict) and g_.get("action") == REPLABEL_POST:
                    # 1.0.8 item 9: a library's legacy-labeled "just not first" titles, by who is in the file (an
                    # original language is a who of its own, never merged with English), are one group row with one
                    # Let the upgrade search replace these N… (fix_group_rows)
                    kw["gspec"] = {"id": f"language:{n}:first-legacy:{who or '-'}"[:300], "kind": "first-legacy",
                                   "who": who}
                elif who and not g_:
                    # 1.0.7: one tip for them all (the media server's preferred audio language, one setting); 1.0.8:
                    # the titles in the group row's own fold (the id it always had)
                    kw["gspec"] = {"id": "language:-:" + f"first-tip:{who}"[:80], "kind": "first-tip", "who": who}
        for _, kw in sorted(lang_rows, key=lambda x: x[0]):
            ref = kw.pop("ref", None)
            extra_ = {k_: kw.pop(k_) for k_ in ("was", "gspec", "replabel_n") if k_ in kw}
            add(**kw)
            items[-1].update({k_: v_ for k_, v_ in extra_.items() if v_})
            if ref:
                items[-1]["ref"] = ref        # the title it is about, for a Dubbed row of the same file (1.F40)
        for kw in self._import_fix_rows(broken, self.search_near_keys()) + import_filed_rows(ic):
            grp_ = kw.pop("igroup", None)
            gs_ = kw.pop("gspec", None)
            add(**kw)
            items[-1]["igroup"] = grp_
            if gs_:
                items[-1]["gspec"] = gs_
        reslabel = self.reslabel_rows()
        for n, hid, sn, pr, rs in hdr_fix_groups(self.report("hdr")):
            r, c = rs[0], len(rs)
            rng = f"{r.get('range')} · " if r.get("range") else ""
            rl = reslabel.get(f"hdr:{n}:{hid}")
            # a row the library rule (or an older report) leaves out says why instead of the button
            fix = hdr_fix(_strs(r.get("problems")), rl["why"] if rl and not rl["ok"] else None)
            add("hdr", n, hid, _title(r) + (f" ({c} files)" if c > 1 else ""),
                # L6: the release group named as one ("group NTb"), never a bare code
                f"{rng}{('group ' + str(r['group'])) if r.get('group') else 'no group'} · {pr}", fix,
                acts=self._interactive(n, r.get("item_id"), _title(r), [sn] if isinstance(sn, int) else ()),
                link=title_href(n, r["item_id"]) if _int(r.get("item_id")) > 0 else None,
                go="Open the title" if "not a 4K file" in pr else None,
                gate={"action": RESLABEL_POST, "fields": {"id": f"hdr:{n}:{hid}"}, "label": f"Set to {rl['res']}p…",
                      "cls": "pri"} if rl and rl["ok"] else None)
            if rl and rl["ok"]:
                items[-1]["reslabel"] = [rl["res"], len(rl["files"])]   # the section's Set all N to 1080p…
        ga = self.report("group-audit") or {}
        relabel = self.relabel_rows()
        for n, v in sorted((ga.get("instances") or {}).items()):
            by = collections.OrderedDict()
            for r in v.get("rows") or []:
                by.setdefault((r.get("stored") or "", r.get("found") or "", r.get("fix") or ""), []).append(r)
            for (st, fd, fx), rs in by.items():
                cmd_name = "repair-names" if fx.startswith("repair-names") else "relabel-groups"
                add("group", n, f"{st}>{fd}", f"{plural(len(rs), 'file')} named …-{fd}, stored as {st or '(nothing)'}",
                    ", ".join(_title(r) for r in rs[:5]) + (" …" if len(rs) > 5 else ""),
                    "Formats score the stored group, so these score as the wrong group. Relabel… lists each file "
                    "and asks first; or run the command: dry run first, add --apply when the list looks right.",
                    cmd=self.cli_line([cmd_name, "--only", n]),
                    gate={"action": RELABEL_POST, "fields": {"row": f"group:{n}:{st}>{fd}"}, "label": "Relabel…"}
                    if f"group:{n}:{st}>{fd}" in relabel else None)
            for r in v.get("size_outliers") or [] if isinstance(v.get("size_outliers"), list) else []:
                if isinstance(r, dict):
                    acts = []
                    # the episode (from the file's name) in the title and on the red button, the year on a movie,
                    # the group as the ranks spell it (or as the arr stored it)
                    ep = episode_of(r.get("file"))
                    name = title_words(r.get("title"), r.get("year"),
                                       r.get("season") if isinstance(r.get("season"), int) else None, episode=ep)
                    if ep and r.get("year") and not re.search(r" S\d{1,4}E\d{1,4}\Z", str(r.get("title") or "")):
                        name = f"{title_words(r.get('title'), r.get('year'))} · {ep}"   # "Show (2019) · S02E01"
                    gname = group_display_name(r.get("group_name") or r.get("group"))
                    # a legacy-labeled file (LEGACY265's own band, 1.0.6) gets only Let the upgrade search
                    # replace it…, never the red Replace file…: before 1.0.6 no legacy row was listed here
                    legacy = str(r.get("group_name") or "").upper() in LEGACY_GROUPS
                    if not legacy and self._act_ok(n) and _int(r.get("item_id")) > 0 and _int(r.get("file_id")) > 0:
                        acts = [{"do": "delete-file", "instance": n, "item": str(_int(r["item_id"])),
                                 "title": name[:200], "file": str(_int(r["file_id"])), "after": "search",
                                 "path": str(r.get("file") or "")[:400],
                                 "label": "Replace file…"}]   # the row names the episode (R6)
                    rid = f"size:{n}:{size_row_ident(r)}"
                    rl = replace.get(rid)
                    nob = replabel_no_button(rl["why"]) if legacy and rl and not rl["ok"] else ""
                    # the gate only for the very file this row is about (its file id among the gate's files)
                    rl = rl if rl and rl["ok"] and any(f[0] == r.get("file_id") for f in rl["files"]) else None
                    add("size", n, size_row_ident(r), name,
                        f"{r.get('gbh')} GB/h; {gname} is usually {r.get('median')} GB/h "
                        f"({r.get('res')}p {r.get('codec')}, {r.get('n')} files)",
                        ("Compare it in your player." + SIZE_RELABEL_FIX) if legacy and rl else
                        ("Compare it in your player." + nob if legacy else
                         "Compare it in your player. If it looks bad, Replace file… deletes it and searches for a new "
                         "copy (asks first)."),
                        acts=acts, why=[f"File: {r.get('file')}"] if r.get("file") else None,
                        link=title_href(n, r["item_id"]) if _int(r.get("item_id")) > 0 else None,
                        gate=replace_gate(rid, 1) if rl else None)
                    if rl:
                        items[-1]["replabel_n"] = 1
                    sn_ = r.get("season")
                    if ep and isinstance(sn_, int) and not isinstance(sn_, bool) and _int(r.get("item_id")) > 0:
                        # 1.0.8 A14: a season's episodes with this finding are one group row (fix_group_rows)
                        items[-1]["gspec"] = {"id": f"size:{n}:eps:{_int(r['item_id'])}:{sn_}:"
                                                    f"{'legacy' if legacy else 'plain'}", "kind": "episodes",
                                              "title": title_words(re.sub(r"\s*S\d{1,4}E\d{1,4}\Z", "",
                                                                         str(r.get("title") or "")), None, sn_)}
        up = self.report("upgrades") or {}
        ovc = self.safe_overlay_choices()
        skipped = self.sweep_skipped_keys()   # the sweep's skip state, so one title shows one state
        loop_rest = self.loop_rested()
        for n, v in sorted((up.get("instances") or {}).items()):
            # Keep this copy is advised only where the library has a Keep profile
            has_keep = "Keep" in (ovc.get(n) or ())
            for r in upgrade_flagged(v):          # a steady climb an older report still flagged: no loop
                r = dict(r, flags=upgrade_flags(r))
                sn = upgrade_snooze(n, v.get("app"), r, self.libs(), skipped)
                skipping = bool(sn and sn.get("snoozed"))
                tname = re.sub(r" S\d+E\d+$", "", str(r.get("title") or ""))
                # short steps, each with its place (the row's own buttons, Settings, the chain on Upgrades)
                steps = [("Interactive Search", None, ": pick one release yourself.")]
                steps.append(("Keep this copy", None, " (More): the copy you have stops being replaced.")
                             if has_keep else
                             ("Settings → Libraries", f"/settings?tab=libraries#lib-{urllib.parse.quote(str(n), safe='-_.')}",
                              f": tick a Keep profile for {n} first; Keep this copy then shows here."))
                steps.append(("Stop skipping", None, " (More): lets the upgrade search try it again.")
                             if skipping else
                             ("Skip in upgrade search", None, " (More): stops the loop for a while."))
                # the chain of grabs: a step with its link (Upgrades, filtered to this title), and the row's own link
                grabs = page_url("/upgrades", lib=n, q=tname) + "#needs"
                steps.append(("See the grabs", grabs, ": the chain of copies on Upgrades."))
                lk = f"{sn['instance']}:{sn['item']}:{sn['season']}" if sn else None
                rest_until = loop_rest.get(lk) if lk else None
                # N8: the report's key; without one, the arr's id (an older report), never the title's words
                lid = r.get("key") or (f"{n}:{_int(r.get('item'))}" if _int(r.get("item")) > 0 else _title(r))
                it_ = add("loops", n, lid, _title(r), "; ".join(_strs(r.get("flags"))) or
                          str(r.get("why") or ""), LOOP_FIX_SKIPPING if skipping else LOOP_FIX,
                          filed=FILED_LOOP_REST.format(until=_date(rest_until)) if rest_until else None,
                          link=grabs,
                          acts=upgrade_acts(n, v.get("app"), r, self.libs()), snooze=sn,
                          overlay={"instance": n, "item": r.get("item"), "title": tname,
                                   "year": r.get("year")} if r.get("item") is not None else None)
                it_["steps"] = steps
                if lid != (r.get("key") or _title(r)):
                    it_["was"] = [f"loops:{n}:{_title(r)}"]
                # A1: the one fact the row needs, what replaced what, as Upgrades says it
                ch_ = loop_chain_pick(r)
                if ch_:
                    it_["chain"] = ch_
        g = self.groups() or {}
        detail = {str(r.get("group") or "").lower(): r for r in g.get("groups") or []
                  if isinstance(g.get("groups"), list) and isinstance(r, dict)}
        # a group already staged on Changes is marked "staged", and no longer counted (as a resolved row)
        moves = {str(e.get("group") or "").lower(): e.get("tier") for e in self.pending_edits()
                 if isinstance(e, dict) and e.get("kind") == "move"}
        # a codec, audio or language tag the report took for a group (AC3, BR, ENG) is no group to place; the most
        # grabbed come first
        newg = [x.get("group") if isinstance(x, dict) else str(x)
                for x in (g.get("new") or [] if isinstance(g.get("new"), list) else [])]
        newg = [x for x in newg if x and not arrtool.not_a_group(x)]
        newg.sort(key=lambda x: -_int((detail.get(str(x).lower()) or {}).get("grabs")))
        for name in newg:
            d = detail.get(str(name).lower()) or {}
            ai = new_group_ai_dub(d)
            words = new_group_detail(d)
            if ai:
                # 1.0.7: a group whose grab is named as an AI dub starts on LQ, blocked, with the reason; staging it
                # is still the owner's press (and nothing reaches the arrs until Apply)
                d = dict(d, suggest="lq")
            add("newgroups", None, str(name).lower(), str(name),
                (f"its grab is named as an AI dub ({ai}): LQ, blocked is picked for you · " if ai else "") + words,
                "Stage it in a rank or as LQ, blocked, or leave it unranked: that is fine, a group nothing ranks "
                "scores 0.",
                link="/changes", go="Open Changes",
                stage=(new_group_pick(name, d) or new_group_stage(name, d)) if ai else
                new_group_stage(name, d) or new_group_pick(name, d))
            if str(name).lower() in moves:
                items[-1]["staged"] = tier_word(moves[str(name).lower()])
                items[-1].pop("stage", None)
        sc = self.report("scorecard") or {}
        for r in sc.get("lq_candidates") or [] if isinstance(sc.get("lq_candidates"), list) else []:
            if isinstance(r, dict) and r.get("group"):
                add("lqcand", None, str(r["group"]).lower(), str(r["group"]), str(r.get("why") or ""),
                    "Stage it as LQ, blocked (it is never grabbed again), or leave it.", link="/indexers",
                    stage={"action": "/changes/move", "fields": {"group": str(r["group"]), "tier": "lq"},
                           "label": LQ_STAGE})
        srcs = [("plex", "Plex", self.report("plex") or {})]
        mc = read_json_or_none(os.path.join(self.state_dir, arrtool.MS_CHECK_REPORT))
        for kind in arrtool.MS_KINDS:            # media-check.json: Jellyfin and Emby, one report each
            r = ((mc or {}).get("servers") or {}).get(kind) if isinstance(mc, dict) and \
                isinstance(mc.get("servers"), dict) else None
            if isinstance(r, dict) and not r.get("error"):
                srcs.append((kind, arrtool.MS_LABEL[kind], r))
        sec_lib = {}                     # (server, its library's name) -> the one arr library it holds
        for src, _sv, px in srcs:
            for sc_ in px.get("sections") or [] if isinstance(px, dict) and isinstance(px.get("sections"), list) else []:
                ins_ = _strs(sc_.get("instances")) if isinstance(sc_, dict) else []
                if len(ins_) == 1 and sc_.get("title"):
                    sec_lib[(src, str(sc_["title"]))] = ins_[0]
        ids_by = {}

        def title_ids(lib, title, year):
            """the arr id of a title by its library, name and year (the audit's file list), or None"""
            if not ids_by:
                for t_ in self.find_index():
                    ids_by.setdefault((t_["lib"], str(t_["title"]).casefold(), str(t_.get("year") or "")),
                                      t_["item"])
                ids_by.setdefault(None, None)
            t = re.sub(r"\s*\(\d{4}\)\Z", "", str(title or "")).casefold()
            return ids_by.get((lib, t, str(year or ""))) or ids_by.get((lib, str(title or "").casefold(),
                                                                        str(year or "")))
        for src, sv, px in srcs:
            if not isinstance(px, dict):
                continue
            plex = src == "plex"
            web = ms_web_item_url(src, ((self.cfg or {}).get(src) or {}).get("url")) if not plex else None
            for k, what, fix in (
                    ("missing", "in {i}, not in {s}", "Scan that {s} library, or check {k}.path_map if many are "
                                                      "listed."),
                    ("stale", "in {s} at a path no arr has",
                     "Usually an old name after a rename: scan the library and empty its trash in {s}." if plex else
                     "Usually an old name after a rename: scan the library in {s}; the old item goes once its file "
                     "is gone (there is nothing else to empty)."),
                    ("unmatched", "unmatched in {s}", "{s} → the item → ⋯ → Fix Match." if plex else
                     "{s} → the item → ⋯ → Identify."),
                    ("duplicates", "several versions in {s}", "Check which file the arr keeps; delete the other in "
                                                              "the arr, not in {s}."),
                    ("watched_lost", "watched before, unwatched now", "A rename may have made {s} create a new item: "
                                                                      "mark it watched, or check the rename pilot.")):
                for r in px.get(k) or [] if isinstance(px.get(k), list) else []:
                    if not isinstance(r, dict):
                        continue
                    old_lib = r.get("instance") or r.get("section")
                    # the library column holds a library (the Library filter picks it): the row's own, or the one
                    # library its media-server library maps to; else none, and the section is named in the row
                    lib = r.get("instance") or sec_lib.get((src, str(r.get("section") or ""))) or None
                    ident = f"{k}:{r.get('path') or ''}:{r.get('title')}:{r.get('episode') or ''}"
                    if src != "plex":
                        ident = f"{src}:{ident}"
                    name = title_words(r.get("title"), r.get("year"), episode=r.get("episode")) \
                        if r.get("episode") and re.match(r"^S\d{1,4}E\d{1,4}\Z", str(r.get("episode"))) else \
                        f"{r.get('title') or '?'}" + (f" {r['episode']}" if r.get("episode") else "") + \
                        (f" ({r['year']})" if r.get("year") and not _TITLE_YEAR_RX.search(str(r.get("title") or ""))
                         else "")
                    sect = (f" · {sv} library {r['section']}" if r.get("section") and not r.get("instance") else "")
                    fl = [str(x) for x in r.get("files") or [] if isinstance(x, str)] \
                        if isinstance(r.get("files"), list) else []
                    item_ = (_int(r.get("id")) if r.get("instance") and _int(r.get("id")) > 0 else
                             title_ids(lib, r.get("title"), r.get("year")) if lib else None)
                    it = add("plex", lib, hashlib.sha1(ident.encode()).hexdigest()[:16], name,
                        what.format(i=r.get("instance") or "an arr", s=sv) +
                        (f": {r['path']}" if r.get("path") else "") + sect, fix.format(s=sv, k=src),
                        why=[f"File: {x}" for x in fl[:2]] if fl and len(fl) <= 2 else None,
                        files=fl if len(fl) > 2 else None,
                        acts=plex_refresh_acts(r.get("rk"), name) if src == "plex" and (self.cfg or {}).get("plex")
                        else ms_refresh_acts(src, r.get("rk"), name) if (self.cfg or {}).get(src) else None,
                        link=title_href(lib, item_) if item_ else "/media" if src != "plex" else None,
                        go="Open the title" if item_ else None,
                        ext=[(f"Open in {sv}", web(r["rk"]))] if web and k == "unmatched" and
                        arrtool.MS_ID_RX.match(str(r.get("rk") or "")) else None)
                    if isinstance(it, dict):
                        it["id"] = f"plex:{old_lib or '-'}:{hashlib.sha1(ident.encode()).hexdigest()[:16]}"
                        if item_:
                            it["ref"] = (lib, item_)
        # 1.0.7: a library an arr feeds that the date fix's saved list leaves out: offered, never ticked for the owner
        for srv, title, feeds in datefix_unticked(self.cfg, media_known_libraries(getattr(self, "state_dir", None))):
            sv_ = INTEGRATION_EDITORS[srv][0]
            add("plex", None, f"datefix-unticked:{srv}:{hashlib.sha1(title.lower().encode()).hexdigest()[:12]}",
                f"{title} is fed by {', '.join(feeds)} but not ticked for {sv_}'s date fix",
                f"The date fix puts back the original added dates only in the {sv_} libraries ticked on its card, "
                "and this one isn't.", "Add it? Tick it on the card and press Save libraries…; or leave it out on "
                "purpose and hide this row.",
                link=f"/settings?tab=integrations&open={srv}#int-{srv}-libs", go=f"{sv_}'s libraries")
        tr = self.report("trash") or {}
        dw = self.report("dict") or {}
        # A13: a group listed under both TRaSH and Dictionarry says so on each row
        in_dict = {str(r.get("group")).lower() for r in dw.get("rows") or [] if isinstance(r, dict)} \
            if isinstance(dw.get("rows"), list) else set()
        in_trash = {str(r.get("group")).lower() for r in tr.get("rows") or [] if isinstance(r, dict) and
                    r.get("kind") not in TRASH_NOTHING_TO_DO and not r.get("ack")} \
            if isinstance(tr.get("rows"), list) else set()
        for r in tr.get("rows") or []:
            # a change TRaSH made to a condition reaches you with this tool's next release: the TRaSH page says
            # "nothing to do", so To fix doesn't list it
            if not isinstance(r, dict) or r.get("kind") in TRASH_NOTHING_TO_DO:
                continue
            if not r.get("ack"):
                key = f"{r.get('kind')}:{str(r.get('group')).lower()}"
                kind_ = str(r.get("kind") or "")
                lbl_ = TRASH_KIND_LABELS.get(kind_)
                it_ = add("trash", None, key, str(r.get("group")),
                          (f"{lbl_}: " if lbl_ else "") + rank_named_note(r, kind_ if not lbl_ else ""),
                          "Stage the change on the TRaSH page, or, if you "
                          "disagree on purpose, stage I disagree on purpose: it stops being listed.",
                          link=(page_url("/trash", open=f"t-{kind_}") + f"#t-{kind_}") if kind_ in TRASH_KIND_LABELS
                          else "/trash", go="Open on the TRaSH page",
                          stage={"action": TRASH_ACK_POST, "fields": {"key": key, "on": "1"},
                                 "label": "I disagree on purpose"} if TRASH_ACK_RX.match(key) else None,
                          why=["Also listed under Differences from Dictionarry."]
                          if str(r.get("group")).lower() in in_dict else None)
                # the TRaSH page is where the change is staged: its link is the row's first button (A13)
                it_["link_first"] = True
        for r in dw.get("rows") or [] if isinstance(dw.get("rows"), list) else []:
            if isinstance(r, dict):
                add("dict", None, f"{r.get('kind')}:{str(r.get('group')).lower()}", str(r.get("group")),
                    rank_named_note(r), "Decide: stage the move here or on the Dictionarry tab (then plan and "
                    "apply it on Changes), or Hide it here.", link="/dict", stage=dict_stage(r),
                    why=["Also listed under Differences from TRaSH."] if str(r.get("group")).lower() in in_trash
                    else None)
        sr = self.report("search") or {}
        names = None
        for r in sr.get("give_up") or []:
            if isinstance(r, dict):
                key = str(r.get("key") or "")
                lib, item, season = (key.rsplit(":", 2) + ["", "", ""])[:3]
                if names is None:
                    names = {(t["lib"], t["item"]): t["title"] + (f" ({t['year']})" if t.get("year") else "")
                             for t in self.find_index()}
                what = names.get((lib, _int(item))) or unknown_title_name(lib, item)
                what += f" S{_int(season)}" if re.match(r"^\d{1,4}\Z", season) else ""
                # Unmonitor… first, as the advice says (nothing was found at this quality, so searching again is
                # the least likely fix); Search now under More (round 26, D7)
                acts = sorted(self._key_acts(key, what), key=lambda a: a.get("do") != "unmonitor")
                sn = key_snooze(key, self.libs(), _int(r.get("next")) > time.time())
                add("search", lib if lib in (self.cfg.get("instances") or {}) else None, r.get("key"), what,
                    f"searched {r.get('streak')} times with nothing grabbed"
                    + (": " + "; ".join(str(x[0] if isinstance(x, list) else x) for x in r.get("near") or [])
                       if r.get("near") else ""),
                    ("The upgrade search has stopped trying it for now. Unmonitor it (asks first), stage Keep this "
                     "copy, or change its profile; Stop skipping lets it be tried again." if sn and sn.get("snoozed")
                     else "It may not exist at this quality: unmonitor it (asks first), skip it in the upgrade "
                     "search, or change its profile."),
                    link="/search", acts=acts, snooze=sn,
                    overlay=dict(zip(("instance", "item"), key_item(r.get("key")))) if key_item(r.get("key"))[0]
                    else None)
                items[-1]["id"] = f"search:-:{r.get('key')}"     # the id it always had: a Hide stays hidden
        self._side_fix_items(add)
        self._storage_fix_items(add)
        self._client_fix_items(add)
        # an open problem that only sums up an area with rows of its own is said there, not twice
        has = {it["area"] for it in items}
        items = [it for it in items if not (it["area"] == "problem" and PROBLEM_AREA.get(it["id"].split(":", 2)[2])
                                            in has)]
        now = self.clock()
        imports = self.import_times()
        report_at = {}
        self.fix_row_carry(items)
        seen_ = set(self.fix_seen.get("ids") or [])
        for it in items:
            # 8.3: a row about a file Optimizearr labeled LEGACY264/265/HQ/LO gets the legacy import tag
            if LEGACY_RX.search(" ".join(str(it.get(k) or "") for k in ("what", "detail", "path"))
                                + " " + " ".join(_strs(it.get("why")))):
                it["legacy"] = True
            self._fix_row_state(it, now, seen_)
            # a file finding about one title goes stale when a newer file was imported after its report ran
            src = FIX_RESOLVED_BY_IMPORT.get(it["area"])
            ref = fix_ref(it) if src and imports else None
            if ref and ref in imports:
                if src not in report_at:
                    report_at[src] = local_dt((self.report(src) or {}).get("at"))
                if report_at[src] and imports[ref] > report_at[src]:
                    it["resolved"] = iso(imports[ref])
        self._fold_dubbed_into_language(items)
        items = fix_group_rows(items, self.cfg, lambda it: self._fix_row_state(it, now, seen_))
        for it in items:
            it["gkey"] = fix_group_key(it)
        return items

    def _fix_row_state(self, it, now, seen):
        """a To fix row's hidden state ("forever" or until a date) and whether it is new since the last scan (seen:
        the ids of that scan; a row seen under an earlier id, or a group row whose titles were seen, is not new)"""
        until = self.ignored.get(it["id"])
        it["ignored"] = bool(until) and (until == "forever" or (parse_iso(until) or now) > now)
        if it["ignored"] and until != "forever" and parse_iso(until):
            it["ignored_until"] = f"{parse_iso(until):%b} {parse_iso(until).day}"
        if it["ignored"] and until == "forever":
            it["ignored_forever"] = True
        # hidden together with its group row (Hide on a group row stores its members too): it still joins that group,
        # and stays hidden on its own if the group later breaks up
        gs = it.get("gspec")
        gid = gs.get("id") if isinstance(gs, dict) else None
        if it["ignored"] and isinstance(gid, str) and gid and self.ignored.get(gid) == until:
            it["ignored_with_group"] = True
        it["new"] = not fix_seen_before(it, seen) and bool(seen)

    def fix_row_carry(self, items):
        """N8's one-time carry-over: a row whose id changed form (it lists its earlier ids in "was") takes over the
        Hide its old id had, once: the old entry is moved, so it never applies twice. State only; saved when one moved"""
        moved = False
        with self.lock:                  # save() walks self.ignored under the lock from other threads
            for it in items:
                if it["id"] in self.ignored:
                    continue
                for w in it.get("was") or ():
                    if isinstance(w, str) and w != it["id"] and w in self.ignored:
                        self.ignored[it["id"]] = self.ignored.pop(w)
                        moved = True
                        break
        if moved:
            try:
                self.save()
            except OSError:
                pass                     # the move is still in memory; the next save writes it

    def _fold_dubbed_into_language(self, items):
        """a movie both Audio language (a problem) and Dubbed (a suggestion) list: the Dubbed row says so, gets the
        language row's buttons too, and isn't counted again (one number per thing). Only beside a live language row
        (not hidden, not resolved since the scan): else the Dubbed row stays counted. A series keeps its Dubbed row
        counted (its episodes under Audio language may be a few of its files) and only gets the link. The "missing"
        row is preferred when a title has several (they are added missing first) (1.F40)"""
        lang_at = {}
        for it in items:
            if it["area"] == "language" and it.get("ref") and not it.get("ignored") and not it.get("resolved"):
                lang_at.setdefault(tuple(it["ref"]), it)
        if not lang_at:
            return
        libs = self.libs()
        for it in items:
            if it["area"] != "dubbed":
                continue
            ident = it["id"].split(":", 2)[2] if it["id"].count(":") >= 2 else ""
            ref = fix_ref(it) or ((it.get("library"), int(ident)) if re.match(r"^[1-9]\d{0,8}\Z", ident) else None)
            lr = lang_at.get(tuple(ref)) if ref else None
            if lr is None:
                continue
            it["also"] = fix_row_href(lr)
            if (libs.get(it.get("library")) or {}).get("app") != "radarr":
                it["why"] = ["Also under Audio language (Problems), from the import check: some of its files are "
                             "listed there too."] + _strs(it.get("why"))
                continue
            # N3: the two checks agree about this movie: it is counted once (there), and this row says so
            it["why"] = ["Also under Audio language (Problems), from the import check: the two checks agree about "
                         "the same movie, so it is counted once, there."] + _strs(it.get("why"))
            # both rows' buttons, each once: the Dubbed row's Interactive Search first, as its advice says, and
            # Search now from the language row under More (round 26, D7)
            acts, seen = [], set()
            for a in list(it.get("acts") or []) + list(lr.get("acts") or []):
                k = json.dumps(a, sort_keys=True, default=str)
                if k not in seen:
                    seen.add(k)
                    acts.append(dict(a))
            it["acts"] = acts
            it["info"] = True

    def import_times(self):
        """{(library, arr id): the newest import (local time)} from the upgrade report's imports and the arrs'
        Download webhooks since (a webhook names only the app, so it counts where one library has that app). No arr
        is asked."""
        out = {}

        def note(lib, item, when):
            t = local_dt(when)
            if lib and isinstance(item, int) and not isinstance(item, bool) and item > 0 and t:
                if out.get((lib, item)) is None or t > out[(lib, item)]:
                    out[(lib, item)] = t
        for r in recent_upgrades_feed(self.report("upgrades"), n=100000):
            note(r["instance"], r.get("item"), r["date"])
        by_app = collections.defaultdict(list)
        for n, v in self.libs().items():
            by_app[v.get("app")].append(n)
        with self.lock:
            events = list(getattr(self, "webhook_events", []) or [])
        for e in events:
            if not str(e.get("event") or "").startswith("Download") or e.get("source") not in ("radarr", "sonarr"):
                continue
            libs = by_app.get(e["source"]) or []
            ids = e.get("ids") if isinstance(e.get("ids"), dict) else {}
            item = ids.get("movie" if e["source"] == "radarr" else "series")
            if len(libs) == 1:
                note(libs[0], item, e.get("at"))
        return out

    def libs(self):
        """{library: {"app", "mode"}} for the libraries in the config: which page buttons each row may have"""
        return {n: {"app": c.get("app"), "mode": c.get("mode"), "rename": c.get("rename") is True,
                    "archived": c.get("archived") is True} for n, c in
                ((self.cfg or {}).get("instances") or {}).items() if isinstance(c, dict)}

    def _act_ok(self, n):
        """may a page button send a safe command to this library? Only one in the config (protect mode too)"""
        return n in ((self.cfg or {}).get("instances") or {})

    def _key_acts(self, key, title=""):
        """Search now and Unmonitor… for a sweep target key ("library:id:season")"""
        parts = key.rsplit(":", 2)
        if len(parts) != 3 or not self._act_ok(parts[0]) or not re.match(r"^\d{1,9}\Z", parts[1]):
            return []
        season = parts[2] if re.match(r"^\d{1,4}\Z", parts[2]) else ""
        base = {"instance": parts[0], "item": parts[1], "season": season, "title": (title or key)[:200]}
        return [dict(base, do="search", label="Search now"), dict(base, do="unmonitor", label="Unmonitor…")]

    def _search_now(self, n, item, title, seasons=()):
        """Search now for one title: the movie, or each season named (up to 4) of a series"""
        if not self._act_ok(n) or _int(item) <= 0:
            return []
        app = ((self.cfg or {}).get("instances") or {}).get(n, {}).get("app")
        base = {"do": "search", "instance": n, "item": str(_int(item)), "title": str(title)[:200]}
        if app == "radarr":
            return [dict(base, label="Search now")]
        seasons = [x for x in seasons if isinstance(x, int) and x >= 0][:SEASON_BUTTONS]
        return [dict(base, season=str(x), label="Search Specials" if x == 0 else f"Search season {x}")
                for x in seasons]

    def _interactive(self, n, item, title, seasons=()):
        """Interactive Search buttons for one title: one for a movie, one per season (up to 4) for a series"""
        if not self._act_ok(n) or _int(item) <= 0:
            return []
        app = ((self.cfg or {}).get("instances") or {}).get(n, {}).get("app")
        base = {"do": "releases", "instance": n, "item": str(_int(item)), "title": str(title)[:200]}
        if app == "radarr":
            return [dict(base, label="Interactive Search")]
        seasons = [x for x in seasons if isinstance(x, int) and x >= 0][:SEASON_BUTTONS]
        return [dict(base, season=str(x), label="Interactive Search: Specials" if x == 0 else
                     f"Interactive Search season {x}") for x in seasons]

    def import_languages(self):
        """the languages the import check wants (import_check.languages), English when none is set"""
        v = ((self.cfg or {}).get("import_check") or {}).get("languages")
        v = [str(x).strip() for x in v if isinstance(x, str) and x.strip()] if isinstance(v, list) else []
        return v or ["English"]

    def _language_fix_row(self, n, app, key, kind, grp, has_missing, wanted, relabel=None):
        """one Audio language row (add()'s arguments): kind "missing" (no track in a wanted language: Search now),
        "first" (a wanted or the original language is in the file, behind another track: no search; the media
        server's preferred audio language, the player or MKVToolNix; for legacy-labeled files also Let the upgrade
        search replace…, relabel: replabel_rows) or "tag" (a wrong label: Rescan files after fixing it). grp:
        [(row, words, file id, who)]"""
        r = grp[0][0]
        item = _int(r.get("item_id"))
        link = title_href(n, item) if item > 0 else None
        seas = sorted({x.get("season") for x, _, _, _ in grp if isinstance(x.get("season"), int)})
        name = _title(r)
        ident, gate = language_row_ident(key, kind, grp, has_missing), None
        if kind == "tag":
            acts = [{"do": "refresh", "instance": n, "item": str(item), "title": name[:200], "label": "Rescan files"}] \
                if self._act_ok(n) and item > 0 else []
            fix = LANG_TAG_FIX
        elif kind == "first":
            acts = []
            who = next((w for _, _, _, w in grp if w), "")
            fix = LANG_NOT_FIRST_FIX.format(who=who, how=lang_server_how(self.cfg, who)) if who else \
                LANG_ORIG_NOT_FIRST_FIX
        else:
            acts = self._search_now(n, item, name, seas) + self._interactive(n, item, name, seas)
            fix = LANG_AUDIO_FIX.format(want=" or ".join(wanted), what={"radarr": "movie", "sonarr": "show"}.get(
                app, "movie or show"))
        al = (relabel or {}).get(f"language:{n}:{ident}") if kind != "tag" else None
        if al and al["ok"]:
            # the files with a legacy label: a low score, so the upgrade search replaces them (relabel-replace)
            if kind == "first":
                fix = LANG_FIRST_LEGACY_LEAD + fix + LANG_RELABEL_FIX
            else:
                fix = LANG_RELABEL_MISSING_FIX.format(want=" or ".join(wanted), what={
                    "radarr": "movie", "sonarr": "show"}.get(app, "movie or show"))
            gate = replace_gate(f"language:{n}:{ident}", len(al["files"]))
        elif kind == "first":
            fix = LANG_FIRST_PLAIN_LEAD + fix       # V5: says how it differs from the legacy block's
        if al and not al["ok"]:
            fix += replabel_no_button(al["why"])      # N16: a legacy-labeled row with no button says why
        ref = (n, item) if item > 0 else None
        orig = orig_audio_fine(grp) if kind in ("missing", "first") else ""
        filed = FILED_ORIG_AUDIO.format(orig=orig) if orig else None
        was = [f"language:{n}:{w}" for w in language_row_was(key, kind, grp, has_missing)]
        if al and al["ok"]:
            files_n = len(al["files"])
        else:
            files_n = 0
        if len(grp) == 1:
            x, ws, fid, _ = grp[0]
            return dict(area="language", lib=n, ident=ident, what=name, detail="; ".join(ws), fix=fix, link=link,
                        acts=acts, gate=gate, why=[f"File: {x.get('file')}"] if x.get("file") else None, ref=ref,
                        filed=filed, was=was, replabel_n=files_n)
        notes = list(dict.fromkeys(w for _, ws, _, _ in grp for w in ws))
        files = [str(x.get("file") or "") for x, _, _, _ in grp if x.get("file")]
        return dict(area="language", lib=n, ident=ident, gate=gate, filed=filed, was=was, replabel_n=files_n,
                    what=f"{title_words(r.get('title'), None if seas else r.get('year'))} · {len(grp)} "
                         f"{'episodes' if seas else 'files'}" + (f" ({season_list_words(seas)})" if seas else ""),
                    detail="; ".join(notes[:3]) + (f"; +{len(notes) - 3} more" if len(notes) > 3 else ""),
                    fix=fix, link=link, acts=acts, files=files[:200] or None, ref=ref)

    def _import_fix_rows(self, broken, near=()):
        """the import check's broken-file rows (add()'s arguments), worst kind first (unreadable, no sound, smaller
        than its label, low bitrate, then shorter than expected: import_problem_kind), each kind in the report's
        order; "igroup" names its kind for the list at the top. broken: [(library, row, problems, file id)]. One
        function builds them, so a fold (a season's files as one row) has one place to go"""
        out = []
        broken, folded = fold_short_seasons(broken)
        for n, key, season, rows in folded:
            r0 = rows[0][1]
            mins = [m for m in (_SHORT_RX.match(str(o[0])) for _, _, o, _ in rows) if m]
            lo, hi = min(int(m.group(1)) for m in mins), max(int(m.group(1)) for m in mins)
            said = int(mins[0].group(2))
            run = f"about {lo} min" if hi - lo <= 3 else f"{lo} to {hi} min"
            files = [str(r.get("file") or "") for _, r, _, _ in rows if r.get("file")]
            out.append((IMPORT_KIND_RANK["Shorter than expected"], dict(
                area="import", lib=n, ident=f"season:{key}:{season}",
                what=f"{title_words(r0.get('title'), None, season)} · {len(rows)} episodes",
                detail=f"all {len(rows)} run {run}; Sonarr lists the series at {said} min per episode",
                fix=(f"These {len(rows)} episodes of this season all run {run}, while Sonarr lists the series at "
                     f"{said} min per episode: they are probably fine and the series' runtime is what's off (a show "
                     "whose later seasons run shorter, or a wrong runtime in Sonarr). Play one to the end. If they are "
                     "whole, Hide this for good; if one stops early, its title page has Replace file… for that "
                     "episode."),
                link=title_href(n, r0["item_id"]) if _int(r0.get("item_id")) > 0 else None,
                files=files[:200] or None, acts=[], igroup="Shorter than expected",
                # 1.0.7: shown under Filed as fine, not counted: a whole season of the same length is the series'
                # runtime in Sonarr, not cut-short files
                filed=FILED_SHORT_SEASON.format(n=len(rows), run=run))))
        for n, r, other, fid in broken:
            acts = []
            if self._act_ok(n) and _int(r.get("item_id")) > 0 and _int(r.get("file_id")) > 0:
                base = {"instance": n, "item": str(_int(r["item_id"])), "title": _title(r)[:200]}
                acts = [dict(base, do="delete-file", file=str(_int(r["file_id"])), after="search",
                             path=str(r.get("file") or "")[:400], label="Replace file…"),
                        dict(base, do="refresh", label="Rescan files")]
            rank, kind = import_problem_kind(other)
            filed = FILED_OLD_SD.format(year=FILED_OLD_SD_YEAR) if old_sd_best(n, r, other, near) else None
            # 1.0.8 A14: an episode's row names its episode ("Show (2001) · S02E04"), so two rows of one season never
            # read as the same row; a season's episodes of one kind are one group row (fix_group_rows)
            sn_, ep = r.get("season"), episode_of(r.get("file"))
            tw_ = re.sub(r"\s*S\d{1,4}E\d{1,4}\Z", "", str(r.get("title") or ""))
            what = (title_words(tw_, r.get("year"), episode=ep) if ep and isinstance(sn_, int)
                    and not isinstance(sn_, bool) else _title(r))
            gspec = ({"id": f"import:{n}:eps:{_int(r['item_id'])}:{sn_}:{IMPORT_KIND_CODE.get(kind, 'other')}",
                      "kind": "episodes", "title": title_words(tw_, None, sn_), "igroup": kind}
                     if ep and isinstance(sn_, int) and not isinstance(sn_, bool) and _int(r.get("item_id")) > 0
                     else None)
            # one advice per kind of problem, so the rows group under it; the file on its own line
            out.append((rank, dict(area="import", lib=n, ident=fid, what=what, detail="; ".join(other), filed=filed,
                                   fix=import_problem_fix(other),
                                   why=[f"File: {r.get('file')}"] if r.get("file") else None,
                                   link=title_href(n, r["item_id"]) if _int(r.get("item_id")) > 0 else None,
                                   acts=acts, igroup=kind, gspec=gspec)))
        return [kw for _, kw in sorted(out, key=lambda x: x[0])]

    def settings_safety_words(self):
        """the arr-settings alert's tail: how many of the last run's changes touch a safety rule (Problems on To fix)"""
        try:
            rep = self.report("arr-settings") or {}
            n = sum(1 for v in (rep.get("instances") or {}).values() if isinstance(v, dict)
                    for c in v.get("changes") or [] if isinstance(c, dict) and settings_safety(c)
                    and not (isinstance(c.get("ours"), dict) and c["ours"].get("all") is True))
        except (AttributeError, TypeError):
            return ""
        return (f" {plural(n, 'change')} {'touches' if n == 1 else 'touch'} a safety rule: see Problems on To fix."
                if n else "")

    def _settings_fix_items(self, add):
        """arr-settings' changes of the last recent_days, read-only findings in plain words (1.0.8): a Suggestion
        each (Arr settings changed); one that touches a safety rule (a Usenet client's Remove Completed/Failed, a
        root folder, a remote path mapping, who can log in) a Problems row of its own (Arr settings that touch the
        safety rules); one the tool made itself (an Apps fix, Keep it fixed) filed as fine. The row's id hashes the
        exact text, as before 1.0.8, in every area: a row hidden before stays hidden"""
        rep = self.report("arr-settings") or {}
        fl = self.report("fleet") or {}
        pr = fl.get("prowlarr") if isinstance(fl, dict) and isinstance(fl.get("prowlarr"), dict) else {}
        pui = str(pr.get("ui") or "")
        pui = pui.rstrip("/") + "/" if pui.startswith(("http://", "https://")) else ""
        for n, v in sorted((rep.get("instances") or {}).items() if isinstance(rep.get("instances"), dict) else []):
            if not isinstance(v, dict):
                continue
            for c in v.get("recent") or [] if isinstance(v.get("recent"), list) else []:
                if not isinstance(c, dict):
                    continue
                pw = settings_change_plain(c, v.get("app"))
                ours = c.get("ours") if isinstance(c.get("ours"), dict) else None
                filed = settings_ours_words(ours) if ours and ours.get("all") is True else None
                why = [x for x in (f"Why it matters: {pw.why}" if pw.why else "",
                                   f"Who likely did it: {pw.who}" if pw.who and not filed else "") if x]
                if ours and not filed and isinstance(ours.get("fields"), list) and ours["fields"]:
                    why.append(f"{', '.join(settings_field_words(f) for f in ours['fields'][:6])} set by Optimizearr "
                               f"at {when_plain(ours.get('at'))}; the rest wasn't.")
                # N8: the id hashes the change's own facts (when, which section and record, the fields and their
                # values), never the words; the id it had before (the hash of its exact text) carries a Hide over
                facts = settings_change_facts(c)
                ident = hashlib.sha1(json.dumps([c.get("at"), c.get("id")] + facts, sort_keys=True, default=str).encode(
                    "utf-8", "replace")).hexdigest()[:16]
                old_ = hashlib.sha1(f"{c.get('at')}|{pw.exact}".encode()).hexdigest()[:16]
                area = "safety" if pw.safety and not filed else "settings"
                it = add(area, n, ident, pw.what, pw.detail, pw.fix,
                         arr_path=FIX_SETTINGS_PATH.get(str(c.get("section"))), why=why, filed=filed,
                         ext=[("Open in Prowlarr", pui)] if pw.prowlarr and pui else None)
                it["id"] = f"settings:{n or '-'}:{ident}"       # one prefix whatever the area, as before 1.0.8
                if old_ != ident:
                    it["was"] = [f"settings:{n or '-'}:{old_}"]
                it["exact"] = pw.exact[:400]
                # A14: the same change in several libraries (a Prowlarr indexer synced to each) is one group row
                it["gspec"] = {"id": "settings:-:same:" + hashlib.sha1(json.dumps([area] + facts, sort_keys=True,
                               default=str).encode("utf-8", "replace")).hexdigest()[:16], "kind": "libraries"}

    def _hygiene_fix_items(self, add):
        """hygiene-audit's rows: tags nothing uses (Suggestions) and import lists whose titles mostly go
        unwatched, or that can't be measured (Storage). Read-only findings: deleting a tag or a list is done in the
        arr, by the owner."""
        rep = self.report("hygiene") or {}
        low = rep.get("low_watched") if isinstance(rep.get("low_watched"), (int, float)) else 0.25
        least = _int(rep.get("min_titles")) or 5
        for n, v in sorted((rep.get("instances") or {}).items() if isinstance(rep.get("instances"), dict) else []):
            if not isinstance(v, dict):
                continue
            tags = [t for t in v.get("unused_tags") or [] if isinstance(t, dict)]
            if tags:
                add("tags", n, "unused", f"{n}: {plural(len(tags), 'tag')} nothing uses",
                    ", ".join(str(t.get("label")) for t in tags[:40]) + (" …" if len(tags) > 40 else ""),
                    "No title, delay or release profile, indexer, download client, import list, notification or "
                    "auto-tag uses them. Delete the ones you don't need in the arr (Settings → Tags); this page never "
                    "deletes a tag.", arr_path="/settings/tags")
            for x in v.get("seasons") or [] if isinstance(v.get("seasons"), list) else []:
                if not isinstance(x, dict):
                    continue
                add("seasons", n, f"season:{_int(x.get('id'))}", _title(dict(x, season=None)), str(x.get("why") or ""),
                    "Sonarr won't grab the next season of this continuing series by itself. If you still watch it, "
                    "set Monitor New Seasons to All (or monitor the latest season) on the series in Sonarr"
                    + (f". {plural(_int(x.get('plays')), 'play')} so far." if _int(x.get("plays")) else "."),
                    arr_path=f"/series/{x['slug']}" if re.match(r"^[a-z0-9-]{1,200}\Z", str(x.get("slug") or ""))
                    else None)
            for x in v.get("lists") or [] if isinstance(v.get("lists"), list) else []:
                if not isinstance(x, dict):
                    continue
                if x.get("note"):
                    add("lists", n, f"list:{_int(x.get('id'))}:tag", f"{n}: import list {x.get('name')} can't be "
                        "measured", str(x["note"]), "Give the list a tag only it applies; the next run counts what "
                        "it adds from then on.", arr_path="/settings/importlists")
                    continue
                pres, w = _int(x.get("present")), x.get("watched")
                if not isinstance(w, int) or isinstance(w, bool) or pres < least or w >= low * pres:
                    continue
                sample = ", ".join(_title(s) for s in x.get("unwatched_sample") or [] if isinstance(s, dict))
                add("lists", n, f"list:{_int(x.get('id'))}", f"{n}: import list {x.get('name')}",
                    f"added {_int(x.get('added'))} (tag {x.get('tag')}): {pres} still here, {w} watched, "
                    f"{_int(x.get('never_watched'))} never watched ({_num_txt(x.get('never_watched_gb'))} GB); "
                    f"{_int(x.get('leaving_soon'))} went to Leaving Soon, {_int(x.get('deleted'))} deleted there, "
                    f"{_int(x.get('gone'))} gone" + (f". Biggest unwatched: {sample}" if sample else ""),
                    "Few of its titles get watched: consider a stricter list (minimum rating, fewer items), turning "
                    "off its automatic add, or Leaving Soon rules for its tag. Nothing is changed from here.",
                    arr_path="/settings/importlists")
            at = [x for x in v.get("anime_type") or [] if isinstance(x, dict)] \
                if isinstance(v.get("anime_type"), list) else []
            if at:
                ui = str((self.arr_links().get(n) or {}).get("ui") or "").rstrip("/")
                ui = ui if ui.startswith(("http://", "https://")) else ""
                app_ = APP_NAMES.get((self.libs().get(n) or {}).get("app"), "Sonarr")
                it = add("setup", n, "anime-type", f"{n}: {plural(len(at), 'series', 'series')} that look like anime "
                         f"set to {'Standard' if all(str(x.get('type')) == 'standard' for x in at) else 'Standard or Daily'}",
                         ", ".join(f"{_title(x)} ({x.get('why')})" for x in at[:40]) + (" …" if len(at) > 40 else ""),
                         "Sonarr numbers a Standard series' episodes by season, so anime releases numbered by absolute "
                         "episode may not import. If a series is anime, set its Series Type to Anime in Sonarr (Edit). "
                         "Nothing is changed from here.",
                         files=[{"text": _title(x), "note": x.get("why"),
                                 "href": title_href(n, x["id"]) if _int(x.get("id")) > 0 and self._act_ok(n) else None,
                                 "ext": [f"Open in {app_}", f"{ui}/series/{x['slug']}"]
                                 if ui and re.match(r"^[a-z0-9-]{1,200}\Z", str(x.get("slug") or "")) else None}
                                for x in at][:200])
                if isinstance(it, dict):
                    it["files_noun"] = "series"           # "5 series", not "5 files"
        for p in rep.get("pairs") or [] if isinstance(rep.get("pairs"), list) else []:
            if not isinstance(p, dict):
                continue
            un, hn = str(p.get("uhd") or "?"), str(p.get("hd") or "?")
            c = p.get("counts") if isinstance(p.get("counts"), dict) else {}
            prof = [x for x in p.get("profile") or [] if isinstance(x, dict)] if isinstance(p.get("profile"), list) else []
            if prof:
                add("setup", un, f"pair:{hn}:profile", f"{un} / {hn}: {plural(len(prof), 'title')} with profiles "
                    "that don't fit the library", f"{_int(c.get('both'))} titles are in both",
                    "A title in the 4K library whose profile stops at 1080p, or one in the 1080p library whose profile "
                    "allows 2160p, ends up with the same file twice or the wrong one. Change the profile in the arr; "
                    "nothing is changed from here.", files=[f"{_title(x)} · {x.get('why')}" for x in prof][:200])
            for side, other, k in ((un, hn, "uhd_only"), (hn, un, "hd_only")):
                rows = [x for x in p.get(k) or [] if isinstance(x, dict)] if isinstance(p.get(k), list) else []
                if rows:
                    add("setup", side, f"pair:{hn}:{k}", f"{side}: {plural(_int(c.get(k)) or len(rows), 'title')} "
                        f"not in {other}", "A report: in one library of the pair only",
                        "Often on purpose (no 4K release, or 4K only for some titles). Add the ones you want in the "
                        "other library from there; nothing is changed from here.",
                        files=[_title(x) for x in rows][:200])

    def _subscore_fix_items(self, add, sa, bz_url):
        """sub-audit's Bazarr findings: subtitles with a low score, titles whose Bazarr language profile
        differs from their siblings', and a profile name two Bazarrs fill differently. Search subtitles only where
        Bazarr still wants one for the title (its search fills missing subtitles, it doesn't replace one)."""
        for n, v in sorted((sa.get("instances") or {}).items() if isinstance(sa.get("instances"), dict) else []):
            if not isinstance(v, dict):
                continue
            movie = v.get("app") == "radarr"
            bname = v.get("bazarr")
            base = str(bz_url.get(bname) or "").rstrip("/") if bname else ""
            web = base if base.startswith(("http://", "https://")) else ""
            if v.get("bazarr_note"):
                add("subscore", n, "note", f"{n}: Bazarr scores not read", str(v["bazarr_note"]),
                    "Check that Bazarr answers; the next Subtitle check reads it again.")
            for r in v.get("low_scores") or [] if isinstance(v.get("low_scores"), list) else []:
                if not isinstance(r, dict) or _int(r.get("id")) <= 0:
                    continue
                acts, ext = [], []
                if r.get("missing") and self._act_ok(n):
                    acts.append({"do": "subs", "instance": n, "item": str(_int(r["id"])),
                                 "title": str(r.get("title") or "?")[:200], "label": "Search subtitles", "pri": True})
                if web:
                    ext.append([f"Open {bname}", web + (f"/movies/{_int(r['id'])}" if movie else
                                                        f"/series/{_int(r['id'])}")])
                eps = f" in {plural(r.get('episodes'), 'episode')}" if _int(r.get("episodes")) else ""
                add("subscore", n, f"low:{_int(r['id'])}", f"{r.get('title') or '?'}: subtitle score "
                    f"{_num_txt(r.get('score'))}%",
                    f"lowest {_num_txt(r.get('score'))}% (under {_num_txt(v.get('min_score'))}%){eps}; "
                    f"{'/'.join(_strs(r.get('languages'))) or '?'}"
                    + (f" from {'/'.join(_strs(r.get('providers')))}" if _strs(r.get("providers")) else ""),
                    ("Search subtitles (Bazarr still wants one for this title), or open it in Bazarr and pick a "
                     "better match by hand.") if acts else
                    "Open it in Bazarr and search manually for a better match (a low score is often the wrong "
                    "release's timing); Bazarr's upgrade setting replaces it on its own when it finds a better one.",
                    ext=ext, acts=acts or None)
            for r in v.get("profile_drift") or [] if isinstance(v.get("profile_drift"), list) else []:
                if not isinstance(r, dict) or _int(r.get("id")) <= 0:
                    continue
                ext = [[f"Open {bname}", web + (f"/movies/{_int(r['id'])}" if movie else f"/series/{_int(r['id'])}")]] \
                    if web else []
                add("subscore", n, f"prof:{_int(r['id'])}", _title(r) + ": Bazarr language profile",
                    f"{r.get('profile') or 'no profile'}, while {r.get('share')} titles in {r.get('root')} "
                    f"({r.get('language')}) use {r.get('usual')}",
                    "If that's not on purpose, set the title's language profile in Bazarr (Edit in its row) to "
                    f"{r.get('usual')}.", ext=ext)
        for d in sa.get("profile_drift") or [] if isinstance(sa.get("profile_drift"), list) else []:
            if isinstance(d, dict) and isinstance(d.get("bazarr"), dict):
                txt = "; ".join(f"{b}: {', '.join(_strs(x)) or 'none'}" for b, x in sorted(d["bazarr"].items()))
                add("subscore", None, "bz:" + hashlib.sha1(str(d.get("profile")).encode()).hexdigest()[:12],
                    f"Bazarr language profile '{d.get('profile')}' differs between Bazarrs", txt,
                    "Make the profile hold the same languages in each Bazarr (Settings → Languages), or give one "
                    "of them another name.")

    def _side_fix_items(self, add):
        """sub-audit, requests-audit and usenet-audit rows for the To fix page"""
        sa = self.report("subs") or {}
        bz_url = {b.get("name"): b.get("url") for b in arrtool.bazarr_confs(type("M", (), {"c": self.cfg or {}})())
                  if isinstance(b, dict)}
        realow = self.realow_rows()            # the real-group low score's rows (relabel-real)
        for n, v in sorted((sa.get("instances") or {}).items() if isinstance(sa.get("instances"), dict) else []):
            if not isinstance(v, dict):
                continue
            movie = v.get("app") == "radarr"
            for r in v.get("missing") or [] if isinstance(v.get("missing"), list) else []:
                if not isinstance(r, dict):
                    continue
                seas = sorted({s for s in r.get("seasons") or [] if isinstance(s, int) and not isinstance(s, bool)
                               and s >= 0})
                files = f", {_int(r.get('files'))} files" if _int(r.get("files")) > 1 else ""
                page_ = f"/{'movie' if movie else 'series'}/{r['slug']}" if r.get("slug") else None
                orig = f"original {r['original']}" if r.get("original") else ""
                # the year once (a Sonarr title may carry it already), then each season named: Specials, S1, S2
                base_ = title_words(r.get("title"), r.get("year"))
                name = base_ + (f" ({season_list_words(seas)})" if seas else "")
                acts = self._interactive(n, r.get("id"), base_, seas)
                more_s = ([f"Seasons past the first {SEASON_BUTTONS}: Interactive Search on the title page."]
                          if len(seas) > SEASON_BUTTONS and acts else None)
                audio_w = lang_words(str(r.get("audio") or "")) if r.get("audio") else "?"
                subs_w = lang_words(str(r.get("subs"))) if r.get("subs") and r.get("subs") != "none" else "none"
                sub_files = sub_row_files(r)       # per-file entries (None: a report from before 1.0.8)
                if r.get("dub"):
                    it = add("dubbed", n, f"{r.get('id')}", name,
                             f"{orig}, but the audio is {audio_w}{files}; subtitles in the file: {subs_w}",
                        "Replace the file: Interactive Search, then Grab a release in the original language (avoid "
                             "MULTI, FRENCH, RUS…). The arr swaps the old file out when the new one imports. If the "
                             "audio tag looks odd (cpe, und), play it first: the label may be wrong.",
                             arr_path=page_, acts=acts, why=more_s)
                    if isinstance(it, dict) and sub_files is not None:
                        it["sub_files"] = sub_files
                    realow_on_row(it, realow.get(f"dubbed:{n}:{_int(r.get('id'))}"), sub_files, DUB_RELABEL_FIX)
                    # one Interactive Search on the row (the first season), the other seasons under More: a button
                    # per season squeezed the item column (round 26, D7)
                    continue
                if "original" not in r and "dub" not in r:
                    # an older sub-audit report: it could not tell a dub from a foreign original, so the subtitle
                    # advice would be a guess. The area's box says so once, with Check again
                    add("subs", n, f"{r.get('id')}", name,
                        f"audio {audio_w}{files}; subtitles: {subs_w} — dub or foreign "
                        "original? Check again to tell", SUBS_OLD_REPORT, arr_path=page_, acts=acts)
                    continue
                ext = []
                if v.get("bazarr") and self._act_ok(n) and _int(r.get("id")) > 0:
                    acts = [{"do": "subs", "instance": n, "item": str(r["id"]), "title": base_[:200],
                             "label": "Search subtitles", "pri": True}] + acts
                if v.get("bazarr") and str(bz_url.get(v["bazarr"]) or "").startswith(("http://", "https://")):
                    ext.append([f"Open {v['bazarr']}", str(bz_url[v["bazarr"]]).rstrip("/") +
                                (f"/movies/{r.get('id')}" if movie else f"/series/{r.get('id')}")])
                it = add("subs", n, f"{r.get('id')}", name,
                    (orig + "; " if orig else "") + f"audio {audio_w}{files}; subtitles in the file: "
                    f"{subs_w}",
                    ("Search subtitles (Bazarr looks for this title now). If Bazarr finds nothing, use "
                     "Interactive Search for a release with subtitles built in.") if ext else
                    ("No Bazarr covers this library: use Interactive Search in the arr for a release with subtitles "
                     "in your language, or add a Bazarr for it (one Bazarr follows one Radarr and one Sonarr)."),
                    arr_path=page_, ext=ext, acts=acts, why=more_s)
                if isinstance(it, dict) and sub_files is not None:
                    it["sub_files"] = sub_files
                realow_on_row(it, realow.get(f"subs:{n}:{_int(r.get('id'))}"), sub_files, SUB_RELABEL_FIX)
                if isinstance(it, dict) and sum(1 for a in acts if a.get("do") == "releases") > 1:
                    it["acts_shown"] = len(acts)          # Search subtitles and one Interactive Search per season
        self._subscore_fix_items(add, sa, bz_url)
        self._hygiene_fix_items(add)
        self._settings_fix_items(add)
        for name, b in sorted((sa.get("bazarr") or {}).items() if isinstance(sa.get("bazarr"), dict) else []):
            if not isinstance(b, dict):
                continue
            if b.get("error"):
                add("subs", name, "error", f"Bazarr {name} not read", str(b["error"]),
                    "Check its address and key on Settings → Integrations → Bazarr.",
                    link="/settings?tab=integrations&open=bazarr#int-bazarr")
            for h in _strs(b.get("health")):
                add("subs", name, "h:" + hashlib.sha1(h.encode()).hexdigest()[:12], f"Bazarr {name}: health", h,
                    "Fix it in Bazarr (System → Status).")
            for pv in b.get("providers") or [] if isinstance(b.get("providers"), list) else []:
                if isinstance(pv, dict):
                    add("subs", name, f"p:{pv.get('name')}", f"Bazarr provider {pv.get('name')}",
                        f"{pv.get('status')}" + (f" (retry {pv.get('retry')})" if pv.get("retry") else ""),
                        "Usually clears itself; if it stays, check the provider's account in Bazarr.")
        rq = self.report("requests") or {}
        unreleased = collections.OrderedDict()     # library -> the requests not out yet: one line, nothing to do
        for r in rq.get("requests") or [] if isinstance(rq.get("requests"), list) else []:
            if not isinstance(r, dict):
                continue
            ins = _strs(r.get("instances"))
            title = str(r.get("title") or "?")
            name = title_words(title, r.get("year")) + (" [4K]" if r.get("is4k") else "")
            blocker = request_blocker_words(r.get("blocker"), ins[0] if ins else None)
            if REQUEST_UNRELEASED_RX.search(str(r.get("blocker") or "")):
                unreleased.setdefault(ins[0] if ins else "", []).append(name)
                continue
            # A29: a request waiting for approval is decided in Seerr: the row says so and opens Seerr's requests
            approval = "approval in Seerr" in str(r.get("blocker") or "")
            seerr_url = str(((self.cfg or {}).get("seerr") or {}).get("url") or "") \
                if isinstance((self.cfg or {}).get("seerr"), dict) else ""
            add("requests", ins[0] if ins else None, f"{r.get('id')}", name,
                blocker + f" · requested {r.get('created') or '?'}"
                + (f" by {r['requested_by']}" if r.get("requested_by") else ""),
                REQUEST_APPROVAL_FIX if approval else
                "Act on the reason shown; the Why not page has the upgrade search's detail for a title in an arr.",
                link="/why-not?title=" + urllib.parse.quote(title) if ins and not approval else None,
                ext=[("Open in Seerr", seerr_url.rstrip("/") + "/requests")]
                if approval and seerr_url.startswith(("http://", "https://")) else None)
        for lib, names in unreleased.items():
            it = add("requests", lib or None, "unreleased",
                     f"{plural(len(names), 'request')} {'is' if len(names) == 1 else 'are'}n't released yet",
                     "Nothing to do: the arr grabs each one by itself once it is out. "
                     + ", ".join(names[:3]) + (" …" if len(names) > 3 else ""),
                     "Nothing to do until they are released.", files=names[:200])
            if isinstance(it, dict):
                it["info"] = True             # shown, not counted: there is nothing to do yet
                it["files_noun"] = "title"
        us = self.report("usenet") or {}
        fixes = {"paused": "Resume SABnzbd once there is room (it pauses itself when its disk is low).",
                 "failed": "Check the server/provider in SABnzbd; the arr will try another release.",
                 "not_imported": "Open the arr's Activity → Queue or import it by hand (Manual Import).",
                 "arr_stuck": "Radarr/Sonarr → Activity → Queue: the item's message says what blocks the import.",
                 "setting": "SABnzbd → Config → Switches → Direct Unpack."}
        for f in us.get("findings") or [] if isinstance(us.get("findings"), list) else []:
            if isinstance(f, dict) and f.get("kind") != "unpacking":     # waiting to unpack: nothing to fix yet
                txt = str(f.get("text") or "")
                ng = txt.startswith("NZBGet")
                acts = None
                if f.get("kind") == "paused":
                    acts = usenet_resume_acts(self.cfg or {}, "nzbget" if ng else "sab", f.get("client"))
                inq = f.get("kind") in ("failed", "not_imported", "arr_stuck")    # it is in the arrs' queues
                # N8: the finding's kind, client and the report's own key (a download id, a setting), never its
                # text, which counts hours and gigabytes; a report from before 1.0.8 has no key: its text, as before
                old_ = hashlib.sha1(f"{f.get('kind')}|{txt}".encode()).hexdigest()[:16]
                ident = hashlib.sha1(f"{f.get('kind')}|{f.get('client') or ''}|{f['key']}".encode(
                    "utf-8", "replace")).hexdigest()[:16] if isinstance(f.get("key"), str) and f["key"] else old_
                it_ = add("usenet", None, ident,
                          USENET_KIND_WORDS.get(f.get("kind"), str(f.get("kind") or "finding").replace("_", " ")), txt,
                          ("Resume NZBGet once there is room (it pauses itself when its disk is low)." if ng and
                           f.get("kind") == "paused" else fixes.get(f.get("kind"), "Look at it in SABnzbd.")),
                          acts=acts, link="/queue" if inq else None, arr_path="/activity/queue" if inq else None)
                if ident != old_ and isinstance(it_, dict):
                    it_["was"] = [f"usenet:-:{old_}"]

    def _stored_twice_acts(self, rs):
        """a "stored twice" row's qBittorrent buttons: the existing remove-done gate (Remove…, and Remove with
        files… where torrent-audit found the files safe to delete) for the torrents whose name is a folder or file of
        the torrent copies' paths and whose seed goal is met. Only with qbit_writes on; the hashes come from
        torrent-audit's report, and arrtool checks each torrent again on the confirm. [] otherwise."""
        qc = arrtool.qbit_writes_conf(self.cfg or {})
        if not qc["any"]:
            return []
        ta = self.report("torrents") or {}
        cand = ta.get("qbit_candidates") if isinstance(ta.get("qbit_candidates"), dict) else {}
        done = [r for r in cand.get("done_seeding") or [] if isinstance(r, dict)
                and arrtool._QB_HASH.match(str(r.get("hash"))) and str(r.get("name") or "").strip()
                and str(r.get("client") or "qbit") in qc["kinds"]] \
            if isinstance(cand.get("done_seeding"), list) else []
        # a torrent is this row's copy when its name is the copy's file (a one-file torrent) or the folder right above
        # it (a folder torrent), never a folder further up: a category or download folder ("movies", "complete") is
        # never a match, even when a torrent happens to have that name (torrent-audit keeps no paths to compare)
        cats = {str(r.get("category") or "").strip().casefold() for r in done} - {""}
        parts = set()
        for r in rs:
            seg = [x for x in str(r.get("torrent") or "").replace("\\", "/").split("/") if x]
            if seg:
                parts.add(seg[-1])
            if len(seg) >= 2 and seg[-2].casefold() not in cats and not STORED_TWICE_GENERIC_RX.match(seg[-2]):
                parts.add(seg[-2])
        hit = [r for r in done if str(r["name"]).strip() in parts][:qc["max_per_confirm"]]
        if not hit:
            return []
        hs, fok = ",".join(r["hash"] for r in hit), ",".join(r["hash"] for r in hit if r.get("files_ok"))
        n = plural(len(hit), "torrent")
        many = bool(qc.get("many_qbit"))
        where = " + ".join(arrtool.client_label(k, many) for k in sorted({str(r.get("client") or "qbit") for r in hit},
                                                                         key=arrtool.id_order))
        cl = torrent_act_client(hit, many)
        return [dict({"do": "qbit-remove-done", "target": hs, "label": f"Remove the {n} from {where}…"}, **cl)] + \
            ([dict({"do": "qbit-remove-done-files", "target": fok, "label": "Remove with files…"},
                   **torrent_act_client([r for r in hit if r.get("files_ok")], many))] if fok else [])

    def _storage_fix_items(self, add):
        """storage-audit and watch-audit rows for the To fix page (suggestions: nothing is removed for you)"""
        st = self.report("storage") or {}
        for d in st.get("duplicates") or [] if isinstance(st.get("duplicates"), list) else []:
            if not isinstance(d, dict):
                continue
            cps = [c for c in d.get("copies") or [] if isinstance(c, dict)] if isinstance(d.get("copies"), list) else []
            acts = []
            for c in cps:
                ci = str(c.get("instance") or "")
                if not self._act_ok(ci) or _int(c.get("item")) <= 0:
                    continue
                base = {"instance": ci, "item": str(_int(c["item"])), "title": f"{_title(d)} in {ci}"[:200]}
                if d.get("app") == "radarr" and _int(c.get("file")) > 0:
                    acts.append(dict(base, do="delete-file", file=str(_int(c["file"])), after="unmonitor",
                                     path=short_path(str(c.get("path") or ""))[:400],
                                     label=f"Delete {ci}'s copy…"))
                else:
                    acts.append(dict(base, do="unmonitor", label=f"Unmonitor in {ci}…"))
            add("storage", None, f"dup:{d.get('app')}:{d.get('id')}", _title(d),
                "in " + ", ".join(f"{c.get('instance')} ({gb_words(c.get('gb'))})" for c in cps),
                "Keep one copy: Delete the other copy here (asks first; it is unmonitored there too), or in its arr "
                "(the title → Delete, with its files).", acts=acts)
        fs = st.get("fs") if isinstance(st.get("fs"), dict) else {}
        for k, what, fix in (
                ("untracked", "no arr this tool reads owns this file",
                 "Check first: it may belong to a library this tool doesn't read. If not, it is a leftover from a failed "
                 "move or rename: import it with the arr's Manual Import, or delete it by hand."),
                ("not_linked", "library file and torrent copy are separate files (disk used twice)",
                 "Normal for an import made before hardlinks worked: once the torrent stops seeding, " + REMOVE_ASKS)):
            rows = [r for r in fs.get(k) or [] if isinstance(r, dict) and r.get("path")] \
                if isinstance(fs.get(k), list) else []
            # files in one title's folder are one row: 30 stray episodes of a show are one decision, not 30
            by = collections.OrderedDict()
            for r in rows:
                by.setdefault(title_folder(str(r["path"])), []).append(r)
            for folder, rs in by.items():
                libs = sorted({str(x) for r in rs for x in ([r["instance"]] if r.get("instance") else
                                                            _strs(r.get("instances")))})
                lib = ", ".join(libs) or None
                # one file or many, a row reads the same: the title's folder, its size, then the files
                gb = round(sum(_num(r.get("gb")) for r in rs), 1)
                # N8: the title's folder, however many files are in it (a row of one file had its file's path
                # before 1.0.8: carried over in "was")
                ident = f"{k}-dir:" + hashlib.sha1(folder.encode()).hexdigest()[:16]
                was_ = [f"storage:{lib or '-'}:{k}:" + hashlib.sha1(str(rs[0]["path"]).encode()).hexdigest()[:16]] \
                    if len(rs) == 1 else []
                acts, link, nobtn = None, None, ""
                if k == "untracked":
                    acts = (self._quarantine_acts([str(r["path"]) for r in rs]) or []) + \
                        self._add_title_acts(folder, libs)
                else:
                    acts = self._stored_twice_acts(rs)
                    # never a link to an empty torrents area; the row says why it has no button
                    if not acts:
                        # said once in the group's What to do band (the same words on every such row)
                        nobtn = (" No Remove… button: %s. Turn them on at %s." % torrent_off_words(self.cfg)
                                 if not arrtool.qbit_writes_conf(self.cfg or {})["any"] else
                                 " No Remove… yet: its torrent is still seeding (seed goal not met), so there is "
                                 "nothing to do until it finishes.")
                # why there is no Quarantine… button: it is off (the owner turns it on in the config)
                qoff = STORAGE_QOFF if k == "untracked" and \
                    not arrtool.quarantine_conf(self.cfg or {})["enabled"] else ""
                row_fix = fix
                if k == "not_linked":
                    # "made before hardlinks worked" fits only the mount and file-system causes
                    codes = collections.Counter(str(r.get("why_code")) for r in rs if r.get("why_code"))
                    if codes and codes.most_common(1)[0][0] not in ("mounts", "fs"):
                        row_fix = "Once the torrent stops seeding, " + REMOVE_ASKS
                    row_fix = hardlink_why_text(rs) + row_fix
                # a file in a library's root folder that the library doesn't list says so by name (round 26, D8)
                what_ = what
                if k == "untracked" and libs:
                    what_ = (f"in {libs[0]}'s root folder, but {libs[0]} doesn't list it" if len(libs) == 1 else
                             f"in the root folders of {', '.join(libs)}, but none of them lists it")
                it_ = add("storage", lib, ident, f"{os.path.basename(folder) or folder}",
                          f"{plural(len(rs), 'file')}, {gb} GB · {what_}{qoff}", row_fix + nobtn,
                          kind=STORAGE_KINDS[k], path=short_path(folder),
                          files=[f"{os.path.relpath(str(r['path']), folder)}"
                                 + (f" ({r['gb']} GB)" if isinstance(r.get("gb"), (int, float)) else "") for r in rs],
                          acts=acts or None, link=link)
                if was_ and isinstance(it_, dict):
                    it_["was"] = was_
        wa = self.report("watch") or {}
        choices = self.safe_overlay_choices()
        keep_off = collections.OrderedDict()     # library -> (why no Keep button, its rows): one row per library
        for r in wa.get("rows") or [] if isinstance(wa.get("rows"), list) else []:
            if not isinstance(r, dict) or r.get("kind") not in ("efficient", "keep", "transcoded_4k", "rule"):
                continue
            seen = f"last watched {r['last_watched']}" if r.get("last_watched") else "not watched in the window"
            if r["kind"] == "rule":
                v = r.get("variant") if r.get("variant") in OVERLAY_VARIANTS else None
                name = str(r.get("rule") or "a rule")[:60]
                if not v or r.get("id") is None or not r.get("instance"):
                    continue
                ov = {"instance": r.get("instance"), "item": r.get("id"), "title": r.get("title"),
                      "year": r.get("year")}
                add("watch", r.get("instance"), f"rule:{_int(r.get('rule_index'))}:{r.get('id')}", _title(r),
                    f"your rule {name}: {gb_words(r.get('gb'))}, {gb_words(r.get('gbh'), 'GB/h')}, played {plural(r.get('plays'), 'time')}, "
                    f"{seen}", f"Matches your rule {name}: stage it as {v}, alone or with the rule's Stage button.",
                    overlay=ov, kind=f"rule: {name}",
                    rule={"name": name, "variant": v} if r.get("stageable") else None)
                continue
            if r["kind"] == "efficient":
                what, fix = (f"{gb_words(r.get('gb'))}, {seen}; about {gb_words(r.get('gb_reclaimable'))} back as Efficient",
                             "Stage it as Efficient if nobody will miss the bigger copy.")
            elif r["kind"] == "keep":
                what, fix = (f"played {r.get('plays')} times; {seen}",
                             "Stage it as Keep so upgrades never replace the copy you watch.")
            else:
                what, fix = (f"4K only, transcoded {plural(r.get('transcodes'), 'time')}" +
                             (f"; add it to {r['suggest_in']}" if r.get("suggest_in") else ""),
                             "Add a 1080p copy so 1080p screens stop transcoding the 4K file.")
            ov = {"instance": r.get("instance"), "item": r.get("id"), "title": r.get("title"), "year": r.get("year")} \
                if r["kind"] in ("efficient", "keep") and r.get("instance") and r.get("id") is not None else None
            want = "Keep" if r["kind"] == "keep" else "Efficient" if r["kind"] == "efficient" else None
            libs_cfg = (self.cfg or {}).get("instances") or {}
            adv = variant_unavailable(r.get("instance"), want, libs_cfg, choices) if want else None
            if want and ov:
                ov = dict(ov, only=want)                 # a Keep row never shows Efficient's button, nor the reverse
            if adv and ov:
                # no button can stage it there: the advice says why, by what the library is, and what to do first
                fix = adv[0]
                if not adv[1]:
                    ov = None                            # Read only or 4K: nothing to stage, no link
            if want == "Keep" and adv:
                # Keep isn't available in that library yet: one row for the library, not one per title
                keep_off.setdefault(str(r.get("instance") or ""), [adv, []])[1].append(r)
                continue
            area_ = "keep" if want == "Keep" else "watch"
            it = add(area_, r.get("instance"), f"{r['kind']}:{r.get('id')}", _title(r), what, fix, overlay=ov,
                     setup_variant={"variant": want, "href": adv[1], "words": adv[2]} if adv and ov else None)
            if area_ == "keep" and isinstance(it, dict):
                it["id"] = f"watch:{r.get('instance') or '-'}:{r['kind']}:{r.get('id')}"   # a Hide stays hidden
        for lib, (adv, rs) in keep_off.items():
            rs = sorted(rs, key=lambda x: -_int(x.get("plays")))
            top = ", ".join(_title(x) for x in rs[:3]) + (" …" if len(rs) > 3 else "")
            it = add("keep", lib or None, "keep-off",
                     f"{plural(len(rs), 'often-watched title')} could get Keep" +
                     (": turn Keep on for this library first" if adv[1] else ""),
                     f"Keep frees no space: it stops upgrades replacing a copy people watch. Played the most: {top}",
                     adv[0], link=adv[1] or None, go=adv[2] or None,
                     files=[f"{_title(x)} · played {plural(x.get('plays'), 'time')}" for x in rs][:200])
            if isinstance(it, dict):
                it["info"] = True             # nothing to do on this page yet: shown, not counted
                it["files_noun"] = "title"

    def _quarantine_acts(self, paths):
        """Quarantine… for files of the last storage-audit or torrent-audit (by id: the page never sends a path), while
        quarantine.enabled is on; at most quarantine.max_per_confirm a press"""
        qc = arrtool.quarantine_conf(self.cfg or {})
        paths = [p for p in paths if not set(arrtool.QUARANTINE_DIRS) & set(str(p).split("/"))]   # already quarantined
        if not qc["enabled"] or not paths:
            return None
        ids = [arrtool.quarantine_id(p) for p in paths][:qc["max_per_confirm"]]
        more = f" (first {len(ids)} of {len(paths)})" if len(paths) > len(ids) else ""
        return [{"do": "quarantine", "target": ",".join(ids), "label": f"Quarantine {plural(len(ids), 'file')}…{more}"}]

    def _add_title_acts(self, folder, libs):
        """Add to Radarr/Sonarr… for an untracked title folder: one button per Radarr/Sonarr library (not protected)
        whose root folder holds it; the id is the folder's, never its path"""
        acts = []
        insts = (self.cfg or {}).get("instances") or {}
        if not folder.startswith("/") or arrtool.usenet_forbidden(folder):
            return acts
        for n in libs:
            ic = insts.get(n)
            if isinstance(ic, dict) and ic.get("app") in arrtool.ADD_TITLE_PATH and ic.get("mode") != "protect":
                acts.append({"do": "add-title", "instance": n, "target": arrtool.quarantine_id(folder),
                             "title": (os.path.basename(folder) or folder)[:200], "label": f"Add to {n}…"})
        return acts

    def _client_fix_items(self, add):
        """what the qBittorrent buttons would act on (torrent-audit's list), torrent-audit's
        orphaned files (Quarantine…), the quarantine and qBittorrent changes that Undo can still take back, the
        media mount's read-only warning, and integrity-scan's files that fail to decode"""
        jdir = os.path.join(self.state_dir, "journals")
        qc = arrtool.qbit_writes_conf(self.cfg or {})
        on, cap, kinds = qc["any"], qc["max_per_confirm"], qc["kinds"]
        ta = self.report("torrents") or {}
        cand = ta.get("qbit_candidates") if isinstance(ta.get("qbit_candidates"), dict) else {}
        off = "" if on else (" No buttons: %s. Turn them on at %s." % torrent_off_words(self.cfg))

        def rows(k):
            return [r for r in cand.get(k) or [] if isinstance(r, dict) and arrtool._QB_HASH.match(str(r.get("hash")))] \
                if isinstance(cand.get(k), list) else []

        def mine(rs):
            """the rows whose client's buttons are on: only those get a button"""
            return [r for r in rs if str(r.get("client") or "qbit") in kinds]

        many = bool(qc.get("many_qbit"))

        def offc(rs):
            """4-6: with one client's buttons on, why another client's rows here have no button"""
            if not on:
                return ""
            ks = {str(r.get("client") or "qbit") for r in rs} - set(kinds)
            nm = [arrtool.client_label(k, many) for k in sorted(ks, key=arrtool.id_order)]
            if not nm:
                return ""
            if len(nm) > 1:
                return (f" No button for the {' and '.join(nm)} torrents: their buttons are off. Turn them on at "
                        "Settings → Integrations, on each client's card.")
            return (f" No button for the {nm[0]} torrents: {nm[0]}'s buttons are off. Turn them on at Settings → "
                    f"Integrations → {nm[0]} (Turn {nm[0]} buttons on…).")

        def names(rs):
            return [f"{r.get('name')} · {r.get('category') or '-'} · {r.get('tracker') or '-'}" +
                    (f" · {arrtool.client_label(r.get('client'), many)}" if r.get("client") or many else "")
                    for r in rs][:200]

        def gb(rs):
            return round(sum(_num(r.get("size")) for r in rs) / 1e9, 1)

        def bulk(do, rs, label):
            rs = mine(rs)
            hs = [r["hash"] for r in rs][:cap]
            more = f" (first {len(hs)} of {len(rs)})" if len(rs) > len(hs) else ""
            return dict({"do": do, "target": ",".join(hs), "label": f"{label} {plural(len(hs), 'torrent')}…{more}"},
                        **torrent_act_client(rs[:cap], many))
        done = rows("done_seeding")
        if done:
            fok = [r for r in done if r.get("files_ok")]
            acts = ([bulk("qbit-remove-done", done, "Remove")] +
                    ([bulk("qbit-remove-done-files", fok, "Remove with files:")] if mine(fok) else [])) \
                if mine(done) else None
            add("torrents", None, "done", f"{plural(len(done), 'torrent')} met their seed goal",
                f"{gb(done)} GB; {len(fok)} could go with their files (not shared, not in the library)",
                "Remove them from the torrent client: the torrent only, or with files where no other torrent and no library "
                "file uses them (asks first)." + off + offc(done), acts=acts, files=names(done))
        sv = ta.get("seed_value") if isinstance(ta.get("seed_value"), dict) else {}
        low = [r for r in sv.get("low") or [] if isinstance(r, dict)] if isinstance(sv.get("low"), list) else []
        if low:
            add("torrents", None, "seed-value", f"{plural(len(low), 'finished torrent')} earn little for their space",
                f"{gb(low)} GB idle {arrtool.SEED_IDLE_DAYS}+ days, uploading under "
                f"{arrtool.SEED_LOW_PER_GB_MONTH:g} GB per GB a month",
                "A report: check the tracker's rules (hit-and-run, minimum seeding) before removing any in the "
                "torrent client. "
                "Nothing here is changed.",
                files=[f"{r.get('name')} · {r.get('tracker') or '-'} · {_num(r.get('size')) / 1e9:.1f} GB · "
                       f"{_num(r.get('per_gb_month')):.3f} GB uploaded per GB a month · idle {_num(r.get('idle_days')):.0f} days"
                       for r in low][:200])
        for r in rows("unregistered"):
            acts = None
            if mine([r]):
                cl = torrent_act_client([r], many)
                acts = [dict({"do": "qbit-recheck", "target": r["hash"], "label": "Recheck…"}, **cl),
                        dict({"do": "qbit-remove-unreg", "target": r["hash"], "label": "Remove…"}, **cl)] + \
                       ([dict({"do": "qbit-remove-unreg-files", "target": r["hash"], "label": "Remove with files…"},
                              **cl)] if r.get("files_ok") else [])
            add("torrents", r.get("category"), f"unreg:{r['hash']}", str(r.get("name") or r["hash"]),
                f"tracker: {r.get('message') or 'unregistered'}" + (f"; {r['why']}" if r.get("why") else ""),
                "The tracker dropped it: remove it (with its files only where nothing else uses them)." + off + offc([r]),
                acts=acts)
        outs = [r for r in cand.get("unreg_outages") or [] if isinstance(r, dict)] \
            if isinstance(cand.get("unreg_outages"), list) else []
        for r in outs:
            add("torrents", None, f"unreg-outage:{str(r.get('tracker'))[:80]}",
                f"tracker {r.get('tracker') or '?'}: many torrents say unregistered",
                str(r.get("why") or "tracker outage likely"),
                "Nothing to do yet: when many of a tracker's torrents say unregistered at once, the tracker is usually "
                "down or changing its software. Remove unregistered waits while more than "
                f"{_num(qc.get('unregistered_outage_share')) * 100:.0f}% of a tracker's torrents say so "
                "(qbit_writes.unregistered_outage_share).")
        wait = rows("unreg_waiting")
        if wait and not outs:
            add("torrents", None, "unreg-waiting", f"{plural(len(wait), 'torrent')} newly unregistered",
                f"waiting {plural(_int(qc.get('unregistered_wait_hours')), 'hour')} before Remove is offered "
                "(qbit_writes.unregistered_wait_hours)",
                "A tracker sometimes says unregistered for a few hours and then works again, so Remove waits.",
                files=names(wait))
        for k, what, fix, do, label in (
                ("skip_files", "with sample, .nfo, .exe or other files to skip", "Skip them: the torrent client stops "
                 "downloading those files (the skip list: sample, .nfo, .exe and the like, qbit_writes.skip_patterns); "
                 "Undo puts them back.", "qbit-skip-files", "Skip files in"),
                ("tag_tracker", "not tagged with their tracker", "Tag each with its tracker host, to sort and filter by "
                 "tracker in the torrent client (qBittorrent, or Transmission's labels); Undo takes the tags off.", "qbit-tag-tracker", "Tag"),
                ("obsolete", "no library file links to (upgraded or deleted in the arr)", "Tag them "
                 f"{qc['obsolete_tag']!r} to find them in the torrent client; remove them there when their seeding is done. "
                 "Undo takes the tag off.", "qbit-tag-obsolete", "Tag"),
                ("seed_limited", "on private trackers that a ratio or time limit will stop early", "Seed them "
                 "with no ratio, seeding-time or inactive limit, so a tracker's minimum seeding (hit and run) is met. "
                 "Undo puts the limits back only where no arr could then remove them.",
                 "qbit-unlimit-seed", "Seed without limit:")):
            rs = rows(k)
            if rs:
                add("torrents", None, k, f"{plural(len(rs), 'torrent')} {what}", f"{gb(rs)} GB", fix + off + offc(rs),
                    acts=[bulk(do, rs, label)] if mine(rs) else None,
                    files=[f"{n}" + (f" · {', '.join(str(x) for x in r.get('files')[:3])}" if isinstance(
                        r.get("files"), list) else "") for n, r in zip(names(rs), rs)])
        if on:
            for b, rs in self._undo_batches(jdir, "qbit", 14).items():
                kinds = {str(q.get("do")) for q in rs}
                if not kinds & set(arrtool.QBIT_UNDOABLE):
                    continue
                srv = sorted({str(q.get("client") or "qbit") for q in rs}, key=arrtool.id_order)
                srv_w = (" in " + " + ".join(arrtool.client_label(x, many) for x in srv)) if many else ""
                add("torrents", None, f"undo:{b}", f"Changed from this page: {arrtool.QBIT_WORDS.get(sorted(kinds)[0])}",
                    f"{plural(len(rs), 'torrent')}{srv_w} on {b[2:6]}-{b[6:8]}-{b[8:10]} {b[10:12]}:{b[12:14]} ({b})",
                    "Undo puts it back as it was (asks first).",
                    acts=[{"do": "qbit-undo", "target": b, "label": "Undo…"}], files=[str(q.get("name")) for q in rs][:100])
            cut_off = collections.OrderedDict()   # sent, but the run stopped before it heard back: no Undo offered
            for e, q in arrtool.journal_rows(jdir, "qbit", days=15, interrupted=True):
                if e.get("phase") == "attempt" and isinstance(q.get("batch"), str):
                    cut_off.setdefault(q["batch"], []).append(q)
            for b, rs in cut_off.items():
                add("torrents", None, f"unknown:{b}", "A torrent client change from this page may not have finished",
                    f"{plural(len(rs), 'torrent')} in {b}", "The run stopped before the torrent client answered, so it "
                    "is unknown whether the change was made. Check these torrents in the client; Undo is not offered "
                    "for them.", files=[str(q.get("name")) for q in rs][:100])
        # mover-pause: the torrents it stopped for the Unraid mover and still holds (it starts them itself once the
        # mover is done; Start the torrents paused for the mover… starts them now)
        try:
            with open(os.path.join(self.state_dir, arrtool.MOVER_PAUSE_STATE), encoding="utf-8") as fh:
                mp = json.load(fh)
        except (OSError, ValueError):
            mp = {}
        held = mp.get("paused") if isinstance(mp, dict) and isinstance(mp.get("paused"), dict) else {}
        if held:
            last = mp.get("last") if isinstance(mp.get("last"), dict) else {}
            add("torrents", None, "mover-pause", f"{plural(len(held), 'torrent')} stopped for the Unraid mover",
                f"since {self._ago(min((str(v.get('at') or '') for v in held.values() if isinstance(v, dict)), default=''))}"
                + (f" · {last.get('message')}" if last.get("message") else ""),
                "Pausing for the mover starts them again once the mover is done (or after its longest hold, "
                "max_pause_hours in the config file). Start the torrents paused for the mover… starts them now." + off,
                acts=[{"do": "qbit-mover-resume", "target": "mover", "label": "Start the torrents paused for the mover…"}] if on else None,
                files=[str(v.get("name") or h) for h, v in sorted(held.items()) if isinstance(v, dict)][:200])
        self._torrent_job_fix_items(add)
        # quarantine: torrent-audit's orphaned files, the moves Undo can take back, and the mount
        qr = arrtool.quarantine_conf(self.cfg or {})
        for o in ta.get("orphans") or [] if isinstance(ta.get("orphans"), list) else []:
            if not isinstance(o, dict) or not isinstance(o.get("path"), str):
                continue
            add("storage", None, "orphan:" + arrtool.quarantine_id(o["path"]), os.path.basename(o["path"]),
                f"{gb_words(o.get('gb'))}, {o.get('age_days')} days old · in a torrent folder, no torrent has it" +
                (" (hardlinked: the library may still use it)" if o.get("hardlinked") else ""),
                "Left behind by a removed torrent. Check it, then quarantine it (a file) or delete it by hand.",
                kind="orphaned in a torrent folder", path=short_path(o["path"]),
                acts=self._quarantine_acts([o["path"]]) if o.get("file") and not o.get("hardlinked") else None)
        if qr["enabled"]:
            ro = [r for r in qr["roots"] if not arrtool.quarantine_writable(r)]
            if ro:
                add("storage", None, "quarantine-mount", "The media share is read-only in this container",
                    "Quarantine moves files, so it needs " + ", ".join(ro) + " read/write.", quarantine_mount_fix(ro))
            for b, rs in self._undo_batches(jdir, "quarantine", QUARANTINE_UNDO_DAYS).items():
                if not any(os.path.lexists(str(q.get("dst") or "")) for q in rs[:200]):
                    continue                     # moved back by hand, or emptied after it expired: nothing to undo
                add("storage", None, f"qundo:{b}", f"Quarantined {plural(len(rs), 'file')}",
                    f"{round(sum(_num(q.get('size')) for q in rs) / 1e9, 1)} GB on {b[2:6]}-{b[6:8]}-{b[8:10]} "
                    f"({b})", "Move them back with Move back…, or leave them: Storage → Quarantine lists them. "
                    + quarantine_expire_words(qr.get("expire_days"), qr.get("cleanup_enabled")),
                    kind="in the quarantine", acts=[{"do": "quarantine-undo", "target": b, "label": "Move back…"}],
                    files=[short_path(str(q.get("src"))) for q in rs][:200])
        # integrity-scan: files ffprobe can't decode
        ig = self.report("integrity") or {}
        fails = [r for r in ig.get("failures") or [] if isinstance(r, dict)] \
            if isinstance(ig.get("failures"), list) else []
        fails += [r for r in ig.get("unchecked") or [] if isinstance(r, dict)] \
            if isinstance(ig.get("unchecked"), list) else []
        for r in fails:
            n = str(r.get("instance") or "")
            acts = []
            if r.get("kind") not in arrtool.INTEGRITY_FAIL_KINDS:
                # a timeout or an ffprobe that couldn't open it: nothing certain about the file, so no Delete button
                add("decode", n or None, f"chk:{_int(r.get('file'))}:"
                    f"{hashlib.sha1(str(r.get('path')).encode()).hexdigest()[:8]}", _title(r),
                    f"couldn't check ({str(r.get('kind') or 'unknown').replace('_', ' ')}): {r.get('error') or ''}",
                    "ffprobe could not finish reading it, which says nothing certain about the file. The next run tries "
                    "again; play it to check.", path=short_path(str(r.get("path") or "")),
                    acts=[{"instance": n, "item": str(_int(r["item"])), "title": _title(r)[:200], "do": "refresh",
                           "label": "Rescan files"}] if self._act_ok(n) and _int(r.get("item")) > 0 and r.get("app") != "lidarr"
                    else None)
                continue
            if r.get("app") == "lidarr":
                # Lidarr is read-only here: no Delete or Refresh button, the fix is made in Lidarr
                add("decode", n or None, f"{_int(r.get('file'))}:{hashlib.sha1(str(r.get('path')).encode()).hexdigest()[:8]}",
                    _title(r), f"{str(r.get('kind') or 'fails').replace('_', ' ')}: {r.get('error') or ''}",
                    "ffprobe can't read this track cleanly: it is likely corrupt or cut short. Lidarr is read-only "
                    "here: delete the track in Lidarr and search for the album again, or play it to check.",
                    path=short_path(str(r.get("path") or "")))
                continue
            if self._act_ok(n) and _int(r.get("item")) > 0 and _int(r.get("file")) > 0:
                base = {"instance": n, "item": str(_int(r["item"])), "title": _title(r)[:200]}
                acts = [replace_corrupt_act(self.cfg, n, base, r) or
                        dict(base, do="delete-file", file=str(_int(r["file"])), after="search",
                             path=short_path(str(r.get("path") or ""))[:400], label="Replace file…"),
                        dict(base, do="refresh", label="Rescan files")]
            add("decode", n or None, f"{_int(r.get('file'))}:{hashlib.sha1(str(r.get('path')).encode()).hexdigest()[:8]}",
                _title(r), f"{str(r.get('kind') or 'fails').replace('_', ' ')}: {r.get('error') or ''}",
                "ffprobe can't read it cleanly: it is likely corrupt or cut short. Delete it and search for another "
                "copy (asks first), or play it to check. The next scan checks the new file first.",
                path=short_path(str(r.get("path") or "")), acts=acts or None)

        for r in ig.get("replacements") or [] if isinstance(ig.get("replacements"), list) else []:
            if not isinstance(r, dict) or r.get("result") != "fails too":
                continue
            n = str(r.get("instance") or "")
            add("decode", n or None, f"repl:{_int(r.get('item'))}:{_int(r.get('season'))}:{_int(r.get('at'))}",
                _title(r), "the new copy fails to decode too",
                "A file that failed was deleted and searched for again, and the copy that came in fails as well. The "
                "same release (or a bad upload of it) may have been grabbed again: look at the title's history and "
                "pick another release.", path=short_path(str(r.get("old_path") or "")))

    def quarantine_undo_batches(self):
        """{batch id: {"files", "bytes", "dsts"}} of the quarantine moves Move back… can still take back: the same
        list (and the same 30 days) as To fix → Storage ideas' rows, newest first. Reads the journal only"""
        jdir = os.path.join(self.state_dir, "journals")
        out = collections.OrderedDict()
        for b, rs in self._undo_batches(jdir, "quarantine", QUARANTINE_UNDO_DAYS).items():
            if not any(os.path.lexists(str(q.get("dst") or "")) for q in rs[:200]):
                continue                     # moved back by hand, or emptied after it expired: nothing to undo
            out[b] = {"files": len(rs), "bytes": sum(_num(q.get("size")) for q in rs),
                      "dsts": [str(q.get("dst") or "") for q in rs[:200]]}
        return out

    def _undo_batches(self, jdir, key, days):
        """{batch id: [journaled summaries]} of the page's qBittorrent or quarantine changes in the last days that
        were not undone yet (newest first)"""
        cut = f"{self.clock() - datetime.timedelta(days=days):%Y%m%d%H%M%S}"
        got, undone, back = collections.OrderedDict(), set(), collections.defaultdict(set)
        for e, q in arrtool.journal_rows(jdir, key, days=days + 1, interrupted=key == "quarantine"):
            if e.get("phase") == "attempt" and not (not q.get("undo_of") and arrtool.quarantine_moved(q)):
                continue                  # a move cut off before its ok line counts only when the file did move
            if q.get("undo_of"):
                undone.add(str(q["undo_of"]))
                back[str(q["undo_of"])].add(str(q.get("src") or ""))
            elif isinstance(q.get("batch"), str) and q["batch"][2:16] >= cut:
                got.setdefault(q["batch"], []).append(q)
        if key == "quarantine":           # a part-done undo keeps the files not moved back yet (Undo again for them)
            got = {b: [q for q in rs if str(q.get("dst") or "") not in back[b]] for b, rs in got.items()}
            undone = {b for b, rs in got.items() if not rs}
        return collections.OrderedDict(sorted(((b, rs) for b, rs in got.items() if b not in undone),
                                              key=lambda x: x[0][2:], reverse=True))

    def fix_counts(self, items=None):
        items = self.fix_items() if items is None else items
        c = collections.Counter(i["area"] for i in items if not i["ignored"] and not i.get("resolved")
                                and not i.get("staged") and not i.get("info"))
        return {a: c[a] for a in FIX_AREAS if c[a]}

    def fix_area_tally(self, areas, lib=None):
        """{area: {"todo", "rows", "hidden", "filed", "resolved", "staged"}} of To fix's rows in areas (one library's
        and the rows tied to none, under a library filter, as To fix filters): "todo" is the number To fix's link and
        Status show (fix_row_live), the rest say where the other rows went. Mis-scored files and Upgrades name To fix's
        number from here, so a page that links to To fix says the count it will find (B1, A8)"""
        out = {a: collections.Counter() for a in areas}
        try:
            items = self.fix_items()
        except Exception:                    # an odd report only loses the counts beside the link
            return {}
        for i in items:
            a = i.get("area")
            if a not in out or (lib and not fix_lib_match(i, lib)):
                continue
            c = out[a]
            c["rows"] += 1
            if fix_row_live(i):
                c["todo"] += 1
            elif i.get("grouped"):
                c["grouped"] += 1          # one of a group row's titles: the group row counts it (1.0.8)
            elif i.get("ignored"):
                c["hidden"] += 1
            elif i.get("resolved"):
                c["resolved"] += 1
            elif i.get("staged"):
                c["staged"] += 1
            elif i.get("filed"):
                c["filed"] += 1
            else:
                c["notes"] += 1
        return {a: dict(c) for a, c in out.items()}

    def _safe_mismatch_counts(self):
        """mismatch_counts of the last audit (Status says "N files in M groups" beside To fix's row count)"""
        try:
            return mismatch_counts(self.mismatches() or {}, self.libs())
        except Exception:                    # a hand-edited report never takes Status down
            return {}

    def _safe_fix_counts(self):
        try:
            return self.fix_counts()
        except Exception:                    # one odd report must not take the status page down
            return {}

    def fix_problem_count(self, counts=None):
        """the sidebar badge's number: To fix's Problems less the lists from before the update (old_problem_areas),
        the number Status' Problems and To fix's Problems tab show"""
        if counts is None:
            return self.page_memo("fix_problem_count", lambda: self.fix_problem_count(self._safe_fix_counts()))
        c = counts
        old = old_problem_areas(c, lambda n: {"old": self.result_is_old(n)})
        return tab_counts(c)["problems"] - sum(_int(c.get(a)) for a in old)

    def fix_scan(self, job=None):
        """after a job: alert (low) on items new since the last scan, in the areas that job feeds and that no other
        alert covers. The first scan is the baseline: nothing alerts."""
        items = self.fix_items()
        ids = {i["id"] for i in items}
        first = not self.fix_seen.get("ids")
        prev = set(self.fix_seen.get("ids") or [])
        areas = set(FIX_SOURCES.get(job, ())) if job else set(FIX_AREAS) - FIX_ALERTED
        # a note (info: shown, not counted) is no new finding
        new = [i for i in items if not fix_seen_before(i, prev) and i["area"] in areas and not i["ignored"]
               and not i.get("info")]
        self.fix_seen = {"ids": sorted(ids), "at": iso(self.clock())}
        if new and not first:
            by = collections.Counter(FIX_AREAS[i["area"]] for i in new)
            msg = "; ".join(f"{k}: {v}" for k, v in by.most_common()) + ". First: " + \
                "; ".join(f"{i['what']}" for i in new[:3]) + "."
            self.alert(f"new to fix: {job or 'scan'}", msg, "low")
        self.save()
        return new

    def fix_overlay_picks(self, ids):
        """To fix rows ticked for Stage selected, by their To fix id -> each row's "library|arr id" from this service's
        own To fix list (never from the request); a row that takes no Keep or Efficient is left out"""
        ids = list(dict.fromkeys(str(i) for i in ids if i))[:BULK_HIDE_MAX]
        if not ids:
            return []
        by = {i.get("id"): i for i in self.fix_items() if isinstance(i, dict)}
        out = []
        for i in ids:
            o = (by.get(i) or {}).get("overlay")
            if isinstance(o, dict) and o.get("instance") and re.match(r"^[1-9]\d{0,8}\Z", str(o.get("item"))):
                out.append(f"{o['instance']}|{int(o['item'])}")
        return out

    def fix_group_members(self, ids):
        """the To fix row ids a press names, with each group row's id (fix_group_rows) replaced by its members' ids
        from this service's own To fix list, never from the request; order kept, each once, at most BULK_HIDE_MAX.
        An id that is no group row stays as it is (the gate then checks it as ever)"""
        ids = [str(i) for i in ids if i]
        if not any(":first-legacy:" in i or ":eps:" in i or ":same:" in i or ":first-tip:" in i for i in ids):
            return ids[:BULK_HIDE_MAX]
        groups = {i["id"]: i.get("members") or [] for i in self.fix_items() if i.get("members")}
        out = []
        for i in ids:
            for m in groups.get(i) or [i]:
                if m not in out:
                    out.append(m)
        return out[:BULK_HIDE_MAX]

    def ignore_fix_bulk(self, ids, days):
        """hide several To fix rows at once (state only). Every id is checked as ignore_fix checks one; any bad id
        refuses the whole request, so nothing is half done. -> how many"""
        ids = list(dict.fromkeys(i for i in ids if i))
        if not ids:
            raise ValueError("No rows ticked. Tick the rows to hide, then press Hide selected again.")
        if len(ids) > BULK_HIDE_MAX:
            raise ValueError(f"at most {BULK_HIDE_MAX} rows at once")
        for i in ids:
            if i.startswith("problem:") or len(i) > 400:
                raise ValueError("an open problem can't be hidden: it clears when fixed")
        # N9: for 30 days or for good, the two the bar offers (the single row's Hide has both too); nothing else
        if days not in BULK_HIDE_DAYS:
            raise ValueError(STALE_FORM)
        until = "forever" if days == "forever" else iso(self.clock() + datetime.timedelta(days=int(days)))
        members = self._fix_hide_members(ids)
        with self.lock:
            for i in ids:
                self.ignored[i] = until
                for m in members.get(i) or ():
                    self.ignored[m] = until   # a group's titles stay hidden if the group later breaks up
        self.save()
        return len(ids)

    def fix_bulk_plan(self, kind, ids, only=None):
        """a To fix bulk press (FIX_BULK_ACT_POST) -> {"kind", "ids", "cmds": [(row id, title, library, /act form)],
        "left": [(title, why)], "over"}. Each ticked row's commands come from this service's own To fix list (its own
        acts, fix_row_bulk_fs), never from the request; a group row stands for its titles. At most the kind's cap.
        only: the confirmed press's command list (fix_bulk_key each): a command the list now offers but the confirm
        page didn't show is left out (counted in over)"""
        spec = FIX_BULK_ACTS.get(kind)
        if not spec:
            raise ValueError(STALE_FORM)
        if not self.auth_on():
            raise ValueError("Set a page password on Settings first: these buttons reach your arrs")
        ids = list(dict.fromkeys(str(i) for i in ids if i))
        if not ids:
            raise ValueError(FIX_BULK_NONE)
        if len(ids) > BULK_HIDE_MAX or any(len(i) > 400 for i in ids):
            raise ValueError(f"at most {BULK_HIDE_MAX} rows at once: untick some")
        by = {i.get("id"): i for i in self.fix_items() if isinstance(i, dict)}
        cmds, left, seen, over = [], [], set(), 0
        for rid in self.fix_group_members(ids):
            row = by.get(rid)
            if row is None:
                left.append(("", ROW_GONE_WORDS))
                continue
            title = str(row.get("what") or "")[:200]
            fs = fix_row_bulk_fs(row, kind)
            if not fs:
                left.append((title, "this row has no " + spec["verb"] + " button" +
                             (" (hidden rows and Broken now rows are left out)" if row.get("ignored") or
                              row.get("area") == "problem" else "")))
                continue
            for f in fs:
                k = fix_bulk_key(f)
                if k in seen:
                    continue                       # the same command under two rows (a group and its title): once
                seen.add(k)
                if (only is not None and k not in only) or len(cmds) >= spec["max"]:
                    over += 1
                    continue
                cmds.append((rid, title, str(row.get("library") or "")[:100], f))
        return {"kind": kind, "ids": ids, "cmds": cmds, "left": left[:50], "over": over}

    def fix_bulk_send(self, kind, ids, only, back, understood=False):
        """the confirmed bulk press: plans again from this service's own To fix list (each row re-checked now), keeps
        only the commands the confirm page listed, then sends each as the single command (act(): its own checks, rate
        limits and arrtool's journal line, attempt first). One refusal doesn't stop the others. understood: the
        confirm's tick box was ticked (refused without it; each command passes --understood with --bulk).
        -> {"ok", "message", "refs"}"""
        if understood is not True:
            raise ValueError(FIX_BULK_UNTICKED)
        if kind not in FIX_BULK_REPORT_ONLY_KINDS and self.report_only_on():
            raise ValueError(REPORT_ONLY_REFUSAL)
        only = fix_bulk_only(kind, only, "this press didn't come from the confirm page's list: nothing was sent. "
                                         "Press the button again for a fresh list.")
        p = self.fix_bulk_plan(kind, ids, only=only)
        if not p["cmds"]:
            raise ValueError("none of the commands the confirm page listed is on To fix now (fixed, hidden or gone "
                             "since): nothing was sent")
        spec, n = FIX_BULK_ACTS[kind], len(p["cmds"])
        self.log("service").write(f"{self.clock():%m-%d %H:%M} page bulk {kind}: {n} command(s) to send\n")
        ok, bad = [], []
        for _rid, title, _lib, f in p["cmds"]:
            try:
                res = self.act(dict(f, bulk=str(n), back=back, understood="1"))
            except (ValueError, RuntimeError, BlockingIOError, subprocess.TimeoutExpired) as e:
                bad.append(f"{title}: {split_said(arrtool.redact(e))[0]}"[:200])
                continue
            if isinstance(res, dict) and res.get("ok") is False:
                bad.append(f"{title}: {str(res.get('message') or 'refused')[:150]}")
            else:
                ok.append(title)
        msg = f"{spec['verb']}: {plural(len(ok), 'command')} sent."
        if bad:
            msg += f" Not sent ({len(bad)}): " + "; ".join(bad[:3]) + ("; …" if len(bad) > 3 else "") + "."
        if p["over"]:
            msg += f" {p['over']} more were left for another press."
        msg += " The Activity log lists each one."
        refs = [(f.get("instance"), _int(f.get("item"))) for _r, _t, _l, f in p["cmds"] if f.get("instance")]
        return {"ok": bool(ok), "message": msg[:900], "refs": [list(r) for r in refs][:50]}

    def _fix_hide_members(self, ids):
        """{group row id: its members' ids} for the group rows among ids, from this service's own To fix list (never
        from the request): Hide on a group row stores its titles too. {} when no id looks like a group row"""
        ids = [str(i) for i in ids if i]
        if not any(":first-legacy:" in i or ":eps:" in i or ":same:" in i or ":first-tip:" in i for i in ids):
            return {}
        try:
            items = self.fix_items()
        except Exception:                    # an odd report: the group id alone is hidden, as before
            return {}
        want = set(ids)
        return {i["id"]: [m for m in i.get("members") or [] if isinstance(m, str)] for i in items
                if i.get("members") and i.get("id") in want}

    def ignore_fix(self, item_id, days):
        """hide one item (writes state only). Broken now rows can't be hidden: they clear when fixed."""
        if not item_id or item_id.startswith("problem:") or len(item_id) > 400:
            raise ValueError("this item can't be ignored")
        until = None if days == "0" else "forever" if days == "forever" else \
            iso(self.clock() + datetime.timedelta(days=int(days)))
        members = self._fix_hide_members([item_id]).get(item_id) or []
        with self.lock:                  # save() walks self.ignored under the lock from other threads
            if until is None:
                was = self.ignored.pop(item_id, None)
                for m in members:        # Show again on a group row: its titles hidden with it come back too
                    if was is not None and self.ignored.get(m) == was:
                        self.ignored.pop(m, None)
            else:
                self.ignored[item_id] = until
                for m in members:
                    self.ignored[m] = until
        self.save()

    def _job_view(self, n):
        """one job as the page shows it (call with self.lock held)"""
        j = dict({"last": None, "rc": None, "duration": None, "summary": None}, **(self.jobs.get(n) or {}))
        j["enabled"] = self.job_spec(n).get("enabled") is not False
        j["next"] = iso(self.next.get(n))
        j["queued"] = n in self.queue
        j["running"] = self.running == n
        j["run_now"] = n in RUN_NOW and j["enabled"]
        last_rn = self.run_now_at.get(n)
        j["run_now_wait"] = (max(0, int(RUN_NOW_EVERY - (self.clock() - last_rn).total_seconds()))
                             if j["run_now"] and last_rn is not None else 0)
        # it stopped on a missing key, and a key has tested OK since: not "failing" any more, only stale
        ko, last = getattr(self, "key_ok_at", None), parse_iso(j.get("last"))
        j["key_fixed"] = bool(ko and last and j.get("rc") not in (None, 0) and last < ko
                              and _ERR_UNSET_RX.search(str(j.get("summary") or "")))
        # made by an older version (after an update), or Edits in the arrs from before the last Apply: not current
        j["old"] = self.result_is_old(n)
        if n == "drift":
            j["stale"] = self.drift_stale()
        # Tasks' badge: what it does now (a writer whose writing switch is off only reports)
        w, why = job_write_state(n, self.cfg or {})
        if w is not None:
            j["writes"], j["writes_off"] = w, why
        # it stopped for missing folders (path_map) and they are saved now: probably fixed, runs again on its turn
        j["setup_fixed"] = self.setup_saved_since(j)
        # the config check passed, but for settings (or a tool, tiers) that changed since: the upgrade search waits
        if n == "verify" and j.get("rc") == 0:
            j["config_changed"] = self.verify_stale()
        j["ood"] = self._ood_reason(n, j)       # why its result is out of date ("" when it is current)
        return j

    def result_is_old(self, n):
        """job n's last result is from before the update (see result_is_old): other pages mark it the same way"""
        return result_is_old(self.jobs.get(n) or {}, getattr(self, "ver_changed_at", None))

    def setup_saved_since(self, j):
        """a needs-setup run (needs <block>.path_map) whose folders are in the config now"""
        if not needs_setup(j):
            return False
        ms = _NEEDS_SECTIONS_RX.match(str(j.get("summary") or ""))
        if ms:
            # libraries picked on the media server's card since: its next run has something to read
            blk = (self.cfg or {}).get(ms.group(1).lower())
            return isinstance(blk, dict) and bool(arrtool.plex_sections_conf(blk))
        m = _NEEDS_PATH_MAP_RX.match(str(j.get("summary") or ""))
        if not m:
            return False
        named = m.group(1).lower()
        # the torrent audit names qbit.path_map but reads any torrent client's folders: one saved for any counts.
        # (No check of the save time against the run: had the folders been there, the run wouldn't have asked)
        blocks = TORRENT_BLOCKS if named in TORRENT_BLOCKS and m.group(0).startswith("torrent-audit ") else (named,)
        cfg = self.cfg or {}
        return any(bool(x.get("path_map")) for b in blocks for x in
                   (arrtool.block_confs(cfg, b) if b in arrtool.LIST_OK_SECTIONS else
                    [cfg[b]] if isinstance(cfg.get(b), dict) else []))

    def job_runs(self):
        """{job: its page view} for every scheduled job: Settings → Schedule's last and next run (5.F3)"""
        with self.lock:
            return {n: self._job_view(n) for n in JOB_ORDER}

    def job_brief(self, n):
        """an empty page's line about the job that fills it: None for a job this service doesn't know"""
        if n not in JOB_ARGS:
            return None
        with self.lock:
            j = self._job_view(n)
            spec = self.job_spec(n)
        j["now"] = iso(self.clock())
        # how often it runs, so a page can tell a report that is late from one that is only from last night
        j["every_s"] = int(float(spec.get("every_hours")) * 3600) if isinstance(spec.get("every_hours"), (int, float)) \
            else 7 * 86400 if spec.get("weekday") else 86400
        return j

    def arr_links(self):
        """{library: {ui, app}} from the last fleet report: where the To fix page's Open buttons go"""
        try:
            ins = (self.report("fleet") or {}).get("instances") or {}
            return {n: {"ui": v.get("ui") or "", "app": v.get("app") or ""} for n, v in ins.items()
                    if isinstance(v, dict)}
        except Exception:                    # an odd report only loses the buttons
            return {}

    def ui_theme(self):
        """service.ui_theme: dark (the default), light or auto"""
        t = (self.svc or {}).get("ui_theme", "dark")
        return t if t in UI_THEMES else "dark"

    def toolbar_state(self):
        """what decides the conditional toolbar buttons: Stop sweep (only while it runs) and Discard (only when
        something is staged). From memory and the pending folder: no arr or disk call."""
        with self.lock:
            sw = self.sweep
            run = bool(sw.get("enabled")) and sw.get("state") in ("running", "waiting")
        cfg = self.cfg or {}
        # Check again only where it would do something: a job that is on, and whose app is in the config
        return {"sweep_running": run and not os.path.exists(self.stop_file), "staged": len(self.pending_edits()),
                "jobs_off": sorted(n for n in TOOLBAR_JOBS if self.job_spec(n).get("enabled") is False),
                "configured": sorted(k for k in JOB_NEEDS_APPS if cfg.get(k))}

    def search_near_keys(self):
        """the upgrade search's keys ("library:id:season") that a release turned up for and was turned down (a near
        miss, in its last report): a better copy is known to exist for them"""
        sr0 = self.report("search") or {}
        return {str(x.get("key")) for x in list(sr0.get("snoozed") or []) + list(sr0.get("give_up") or [])
                if isinstance(x, dict) and x.get("near")}

    def loop_rested(self):
        """{sweep key: until (epoch)} of the titles the upgrade search rests after looping (arrtool.rest_looping),
        from its last report"""
        sr0, now0 = self.report("search") or {}, time.time()
        return {str(x.get("key")): _int(x.get("next")) for x in sr0.get("snoozed") or []
                if isinstance(x, dict) and x.get("loop_rest") and _int(x.get("next")) > now0}

    def sweep_skipped_keys(self):
        """the upgrade search's keys ("library:id:season") skipped now (snoozed by you, or resting after it gave up),
        from its last report: To fix's and Upgrades' Skip menus show Stop skipping for these"""
        sr0, now0 = self.report("search") or {}, time.time()
        return {str(x.get("key")) for x in list(sr0.get("snoozed") or []) + list(sr0.get("give_up") or [])
                if isinstance(x, dict) and _int(x.get("next")) > now0}

    # -- the page cache (PAGE_CACHE_MAX_AGE)
    page_cache = False                   # main() turns it on for the running service

    def page_changed(self):
        """something a page shows may have changed with no file or job showing it yet (a POST): every cached value and
        early ETag is worked out again"""
        with _PAGE_MEMO_LOCK:
            self._page_gen = getattr(self, "_page_gen", 0) + 1

    def page_state_key(self):
        """a digest of what the cached values read: every file in the state folder and one folder down (name, time,
        size, inode; not the poster cache, nor SQLite's -shm), the config folder and pending/, the config, overlay and secrets files,
        the service's in-memory job, queue, problem, sweep and Hide state, the config object loaded, a counter every
        POST moves, and the minute (for "5 min ago" words)"""
        rows = []

        def scan(d, depth):
            try:
                it = os.scandir(d)
            except OSError:
                rows.append((d, None))
                return
            with it:
                for e in it:
                    # optimizearr.db and its -wal change with every write; its -shm changes when it is only read
                    if e.name in PAGE_CACHE_SKIP or e.name.endswith("-shm"):
                        continue
                    try:
                        st = e.stat(follow_symlinks=False)
                    except OSError:
                        continue
                    rows.append((e.path, st.st_mtime_ns, st.st_size, st.st_ino))
                    if depth and stat.S_ISDIR(st.st_mode):
                        scan(e.path, depth - 1)
        scan(self.state_dir, 1)
        for d in (getattr(self, "config_dir", None), getattr(self, "pending_dir", None)):
            if d and os.path.abspath(d) != os.path.abspath(self.state_dir):
                scan(d, 0)
        for p in (self.config_path, getattr(self, "overlay_path", None), getattr(self, "secrets_path", None)):
            if p:
                try:
                    st = os.stat(p)
                    rows.append((p, st.st_mtime_ns, st.st_size, st.st_ino))
                except OSError:
                    rows.append((p, None))
        with self.lock:
            sw = {k: (v is not None if k == "proc" else len(v) if k == "searches" else v)
                  for k, v in (getattr(self, "sweep", None) or {}).items()}
            mem = repr((self.running, list(self.queue), self.jobs, self.problems, getattr(self, "alerts", None),
                        self.ignored, self.fix_seen, getattr(self, "plan_result", None),
                        getattr(self, "apply_result", None), getattr(self, "page_write", None),
                        getattr(self, "next", None), sw, getattr(self, "ix_acted", None),
                        getattr(self, "queue_acted", None), getattr(self, "update_info", None),
                        getattr(self, "wanted_last", None), (getattr(self, "np_cache", None) or (None,))[0],
                        getattr(self, "_setup_progress", None), id(self.cfg)))
        with _PAGE_MEMO_LOCK:
            gen = getattr(self, "_page_gen", 0)
        minute = str(self.clock())[:16]
        return hashlib.sha1(repr((rows, mem, gen, minute)).encode("utf-8", "replace")).hexdigest()

    def page_memo(self, name, build, copy_out=None):
        """build(), or the value it gave under the same page_state_key within PAGE_CACHE_MAX_AGE seconds when the
        page cache is on. copy_out: each caller gets its own copy (the cached one stays as built). Two requests at
        once may both build it; the later one is kept. Nothing is held locked while it builds."""
        if not getattr(self, "page_cache", False):
            return build()
        key = self.page_state_key()                # before building: a change while it builds is seen next time
        now = time.monotonic()
        with _PAGE_MEMO_LOCK:
            got = self.__dict__.setdefault("_page_memo", {}).get(name)
        if got is not None and got[0] == key and 0 <= now - got[1] <= PAGE_CACHE_MAX_AGE:
            val = got[2]
        else:
            val = build()
            with _PAGE_MEMO_LOCK:
                self._page_memo[name] = (key, now, val)
        return copy_out(val) if copy_out else val

    def page_etag_lookup(self, req):
        """-> (the state key now, the ETag this same request (req: its digest) was answered with under that state key
        within PAGE_CACHE_MAX_AGE seconds, or None)"""
        sk = self.page_state_key()
        with _PAGE_MEMO_LOCK:
            got = (getattr(self, "_page_etags", None) or {}).get(req)
        if got is not None and got[0] == sk and 0 <= time.monotonic() - got[1] <= PAGE_CACHE_MAX_AGE:
            return sk, got[2]
        return sk, None

    def page_etag_store(self, req, sk, etag):
        """the ETag a request was answered with under state key sk (taken before the page was built); the
        PAGE_ETAG_KEEP latest requests are kept"""
        with _PAGE_MEMO_LOCK:
            d = self.__dict__.setdefault("_page_etags", collections.OrderedDict())
            d[req] = (sk, time.monotonic(), etag)
            d.move_to_end(req)
            while len(d) > PAGE_ETAG_KEEP:
                d.popitem(last=False)

    def nav_state(self):
        """the sidebar badges and the header's running pill (_nav_state_build), once per change of what it reads
        when the page cache is on"""
        return self.page_memo("nav_state", self._nav_state_build, copy.deepcopy)

    def _nav_state_build(self):
        """the sidebar badges and the header's running pill: {"badges": {path: (n, color)}, "running": name or None}.
        Read from the reports the jobs already wrote; no arr call."""
        badges = {}
        with self.lock:
            running = self.running
            sweep_on = self.sweep.get("state") == "running"
        if running is None and sweep_on and not os.path.exists(self.stop_file):
            running = "upgrade search"
        # downloads waiting for you are To fix problems already (its badge counts them): no second count on Queue
        # amber, like To fix's warn count (1.0.7): changes staged, a plan out of date or not applied, or an update
        # whose new formats wait for plan and Apply
        try:
            cb = self.changes_badge()
        except Exception:                    # noqa: BLE001  a sidebar never fails over its badge
            cb = None
        if cb:
            badges["/changes"] = cb
        # the Setup count is built with Status (the checklist needs it): rebuilt here when it is older than
        # SETUP_BADGE_MAX_AGE or a POST may have answered a step since, so every page's sidebar says what Setup says
        sp_at = getattr(self, "_setup_progress_at", None)
        if sp_at is None or time.monotonic() - sp_at > SETUP_BADGE_MAX_AGE:
            try:
                self.status()
            except Exception:
                pass
        sp = getattr(self, "_setup_progress", None)
        if sp and sp[0] < sp[1]:
            badges["setup"] = sp
            try:
                if self.setup_banner_hidden() == list(sp):
                    badges["setup_hidden"] = True
            except Exception:
                pass
        wl = getattr(self, "wanted_last", None)
        if wl and wl in self.wanted_libs():
            badges["wanted"] = wl
        # one count (apps_look): Apps' "N things to look at", and Indexers' own number beside it (M28: an amber badge
        # of its own, never rolled into Apps' number)
        probs, bad, ix = apps_look(self.report("fleet"), self.libs())
        # the same number Apps' heading and Status' Apps tile say (one per app); System's sum is the sum of what shows
        n_look = look_count(probs, (self.report("fleet") or {}).get("unreachable"))
        if n_look:
            # 1.0.9 (16): the words name the apps it counts, as Apps' summary does
            badges["/apps"] = (n_look, "bad" if bad else "warn", named_count_words(
                n_look, "thing to look at on Apps", "things to look at on Apps",
                look_names(probs, (self.report("fleet") or {}).get("unreachable"))), "/apps#look")
        if ix:
            badges["/indexers"] = (ix, "warn", named_count_words(ix, "indexer to look at", "indexers to look at",
                                                                 indexers_to_look_names(self.report("fleet"))))
        with self.lock:
            views = {n: self._job_view(n) for n in JOB_ORDER}
            failing = sorted(n for n, v in views.items() if (v["enabled"] or n == "verify")
                             and job_pill(n, v)[0] == "failed" and not v.get("key_fixed"))
        if failing:
            # 1.0.9 (16): the words name the jobs it counts (Tasks lists them first, in the same order)
            badges["/system/tasks"] = (len(failing), "bad", named_count_words(
                len(failing), "job failing", "jobs failing", [job_label(n)[0] for n in failing]),
                # 1.0.10 (16): the link opens the jobs it counts (one job: its own row)
                f"/system/tasks#job-{failing[0]}" if len(failing) == 1 else "/system/tasks?show=failed")
        # To fix's badge: Status' split, broken now (red) and the more problems beside it (1.0.5)
        split = self.problem_split_now()
        if split is not None and any(split):
            badges["fix_split"] = split
        badges["foot"] = self.nav_foot_state()
        return {"badges": badges, "running": running}

    def nav_foot_state(self):
        """the sidebar foot's numbers (nav_foot): read from what the service holds; the free space from the audit
        history, read at most every NAV_FOOT_DISK_S seconds"""
        foot = {}
        with self.lock:
            sw = dict(self.sweep)
        foot["sweep"] = ("off" if not sw.get("enabled") else "stopping" if os.path.exists(self.stop_file)
                         else str(sw.get("state") or ""))
        try:
            foot["report_only"] = bool(self.report_only_on())
        except Exception:
            pass
        c = getattr(self, "_nav_disk", None)
        if c is None or time.monotonic() - c[0] > NAV_FOOT_DISK_S:
            try:
                d = disk_left(trends(self.state_dir, 30)[0])
            except Exception:
                d = None
            c = self._nav_disk = (time.monotonic(), d)
        if c[1]:
            foot["disk"] = c[1]
        return foot

    def pulse_state(self):
        """a short digest of what the pages show that only a job, the queue, the upgrade search or a config save
        changes (each job's last run and result, the running job and the queue, the config and overlay files): the
        page script says "Updated" when it moves. Not the minute, nor a log line, nor the page's own POSTs"""
        with self.lock:
            jobs = [(n, (self.jobs.get(n) or {}).get("last"), (self.jobs.get(n) or {}).get("rc")) for n in JOB_ORDER]
            run = (self.running, list(self.queue), (getattr(self, "sweep", None) or {}).get("enabled"),
                   (getattr(self, "sweep", None) or {}).get("state"))
        files = []
        for p_ in (self.config_path, getattr(self, "overlay_path", None)):
            try:
                st = os.stat(p_) if p_ else None
                files.append((st.st_mtime_ns, st.st_size) if st else None)
            except OSError:
                files.append(None)
        return hashlib.sha1(repr((jobs, run, files)).encode("utf-8", "replace")).hexdigest()[:16]

    def pulse_view(self, tok=None, act=True):
        """GET /ui/api/pulse (the page script polls it, with its ETag): the sidebar's badges, the menu's To fix count,
        the sidebar foot and the header's running pill, each as the page draws them (nav_badge_spec, menu_fix_spec,
        nav_foot_rows, running_spec); Tasks' Running and queued rows (run_queue_rows) and the last Run all's lines;
        "state" (pulse_state) and "gen" (a digest of the rest). tok: a slow button's Working… page asks whether its
        result is in (act=False for a viewer: that page is the owner's). No key, path, title or setting: only what
        the sidebar and Tasks already show"""
        ns = self.nav_state() or {}
        badges = ns.get("badges") or {}
        try:
            fix_count = self.fix_problem_count()
        except Exception:                    # noqa: BLE001  the sidebar never fails over its badge
            fix_count = None
        links = {}
        for u, _ in NAV_MAIN + tuple(x for _, xs in NAV_MORE for x in xs):
            sp = nav_badge_spec(u, fix_count, badges)
            if sp:
                links[u] = sp
        try:
            rq, rb = self.run_queue_view(), self.run_batch_view()
        except Exception:                    # noqa: BLE001
            rq, rb = [], None
        out = {"v": 1, "state": self.pulse_state(), "running": running_spec(ns.get("running")),
               "nav": {"links": links, "groups": [nav_group_spec(g, [u for u, _ in xs], badges) for g, xs in NAV_MORE],
                       "mfix": menu_fix_spec(fix_count, badges)},
               "foot": nav_foot_rows(badges.get("foot")), "queue": run_queue_rows(rq, rb),
               "batch": run_batch_words(rb)}
        if tok and act and ACT_WAIT_RX.match(str(tok)):
            j = self.act_peek(tok)
            out["act"] = {"done": bool(j.get("done")), "started": _int(j.get("wall"))} if j else None
        out["gen"] = hashlib.sha1(json.dumps(out, sort_keys=True).encode()).hexdigest()[:16]
        return out

    def disk_space(self, guards=None):
        """the Disk Space panel's rows, from what is already gathered: the guards' readings (the cache pool and
        sweep.disk_guards; given, or the cached ones) and each library's root-folder free space from the history the
        audit writes. No new arr or disk call."""
        if guards is None:
            c = getattr(self, "_guards_cache", None)
            guards = c[1][0] if c and isinstance(c[1], tuple) else []
        try:
            libs = trends(self.state_dir, 30)[0]
        except Exception:
            libs = {}
        cfg = self.cfg or {}
        # the cache pool by its name (the guard that read it may say only "cache")
        pool = next((str(b.get("cache_pool")) for b in (cfg.get("connection"), cfg.get("sweep"))
                     if isinstance(b, dict) and isinstance(b.get("cache_pool"), str) and b.get("cache_pool")), "")
        return disk_rows(guards, {n: v.get("free_now") for n, v in libs.items()}, pool)

    def torrent_client_set_up(self):
        cfg = self.cfg or {}
        return any(cfg.get(k) for k in ("qbit", "transmission", "deluge", "rtorrent"))

    def setup_not_needed(self):
        """Setup steps that don't apply to this server -> {key: why}: shown gray as "not needed", not as done"""
        out = {}
        try:
            if not self.torrent_client_set_up():
                out["private trackers"] = "no torrent client is set up, so no torrent ever leaves one"
        except Exception:
            pass
        if str(((self.cfg or {}).get("connection") or {}).get("method") or "static") == "static":
            out["guards working"] = arrtool.STATIC_GUARDS_WORDS
        insts = [i for n, i in ((self.cfg or {}).get("instances") or {}).items()
                 if config_library(n, i) and i.get("app") in INSTANCE_APPS]
        if insts and not any(i.get("mode") == "tiered" for i in insts):
            # the naming fix and "x264 in the name" serve the Managed ladder's scores; a Language guards only or
            # Read only library keeps its own naming and formats
            why = SETUP_NOT_MANAGED + ": this step serves the x265 ladder's scores, and your own naming stays"
            out["naming fixed"] = why
            out["x264 text required"] = why
        return out

    def private_trackers_answered(self):
        """Setup's private-trackers step: done once private trackers are listed, the owner said there are none, no
        torrent client is in the config (then no torrent ever leaves its client), or torrents never leave it"""
        qc = (self.cfg or {}).get("queue_clean") if isinstance((self.cfg or {}).get("queue_clean"), dict) else {}
        return bool(qc.get("keep_in_client_indexers")) or PRIVATE_TRACKERS_ID in (self.ignored or {}) or \
            not self.torrent_client_set_up() or qc.get("remove_from_client") is False

    def private_trackers_note(self):
        """the Queue page's banner while the question is open, else """""
        return "" if self.private_trackers_answered() or self.every_tracker_public() else (
            "Do you use private trackers? " + queue_trackers_words(queue_removals_on(self.cfg)) + " Torrents also "
            "stay when qBittorrent marks them private or Prowlarr lists their indexer as private: list a private "
            "tracker that isn't in Prowlarr.")

    def private_indexer_names(self):
        """the Prowlarr indexers its own list marks private or semi-private (the Apps check's rows), as the arrs name
        them ("X (Prowlarr)"). Reads reports only."""
        fl = self.report("fleet") or {}
        pr = fl.get("prowlarr") if isinstance(fl, dict) else None
        ih = pr.get("indexer_health") if isinstance(pr, dict) else None
        ih = ih.get("rows") if isinstance(ih, dict) else []
        # torrent indexers only: "kept seeding" means nothing for a Usenet one (an older report without the
        # protocol ticks nothing)
        return {f"{r['name'].strip()} (Prowlarr)"[:100] for r in ih if isinstance(ih, list) and isinstance(r, dict)
                and isinstance(r.get("name"), str) and r["name"].strip() and r.get("privacy") in
                ("private", "semiPrivate") and r.get("protocol") == "torrent"} if isinstance(ih, list) else set()

    def public_indexer_names(self):
        """the Prowlarr torrent indexers its own list marks public (no ratio to keep), as the arrs name them. Reads
        reports only; an indexer whose privacy isn't known is in neither this nor private_indexer_names"""
        fl = self.report("fleet") or {}
        pr = fl.get("prowlarr") if isinstance(fl, dict) else None
        ih = pr.get("indexer_health") if isinstance(pr, dict) else None
        ih = ih.get("rows") if isinstance(ih, dict) else []
        return {f"{r['name'].strip()} (Prowlarr)"[:100] for r in ih if isinstance(r, dict)
                and isinstance(r.get("name"), str) and r["name"].strip() and r.get("privacy") == "public"
                and r.get("protocol") == "torrent"} if isinstance(ih, list) else set()

    def every_tracker_public(self):
        """every torrent indexer seen in the queues and Prowlarr is one Prowlarr marks public (and at least one was
        seen): nothing to list as a private tracker, so the Queue page stops asking"""
        names = self.indexer_names()
        return bool(names) and set(names) <= self.public_indexer_names()

    def indexer_names(self):
        """indexer names as Radarr/Sonarr give them (the queue check's rows, Prowlarr's from the Apps check): the
        private-trackers field's suggestions. Reads reports only."""
        names = set()
        for r in ((self.report("queue") or {}).get("rows") or []) if isinstance(self.report("queue"), dict) else []:
            if isinstance(r, dict) and r.get("protocol") == "torrent" and isinstance(r.get("indexer"), str):
                names.add(r["indexer"].strip())
        fl = self.report("fleet") or {}
        pr = fl.get("prowlarr") if isinstance(fl, dict) else None
        ih = pr.get("indexer_health") if isinstance(pr, dict) else None
        ih = ih.get("rows") if isinstance(ih, dict) else []
        for r in ih if isinstance(ih, list) else []:
            # torrent indexers only: a Usenet one (or one whose protocol the report doesn't say) is never offered as
            # a private tracker
            if isinstance(r, dict) and isinstance(r.get("name"), str) and r["name"].strip() and \
                    r.get("protocol") == "torrent":
                names.add(f"{r['name'].strip()} (Prowlarr)")
        return sorted(x[:100] for x in names if x)[:60]

    def client_setup(self):
        """Queue: the qBittorrent and SABnzbd blocks to paste when no download client is in the config, else "" """
        cfg = self.cfg or {}
        if any(cfg.get(k) for k in ("qbit", "sab", "transmission", "deluge", "rtorrent", "nzbget")):
            return ""
        return setup_snippet("qbit") + setup_snippet("sab")

    def off_pages(self):
        """sidebar pages for features that aren't set up: {path: why}. They stay reachable (each says how to turn
        it on), only dimmed."""
        cfg = self.cfg or {}
        off = {}
        if not any(cfg.get(k) for k in MEDIA_SERVERS):
            off["/media"] = "no media server is set up (no plex, jellyfin or emby block in the config)"
        if not any(cfg.get(k) for k in arrtool.LS_SERVERS):
            off["/leaving-soon"] = "needs Plex, Jellyfin or Emby"
        else:
            try:
                ls = arrtool.leaving_soon_conf(type("M", (), {"c": cfg})())
            except Exception:
                ls = {}
            if not ls.get("enabled"):
                off["/leaving-soon"] = "Leaving Soon is off"
        return off

    def cli_line(self, args):
        return self.wrap([["python3", ARRTOOL] + self.flags() + list(args)])

    def status(self):
        guards, ti = self.guards()
        with self.lock:
            sw = self.sweep
            jobs = {}
            for n in JOB_ORDER:
                j = self._job_view(n)
                j["log"] = tail(os.path.join(self.state_dir, "logs", f"{n}.log"))
                jobs[n] = j
            sweep = {"enabled": sw["enabled"], "state": sw["state"], "reason": SECRET_RX.sub("[redacted]", sw["reason"]),
                     "started": iso(sw["started"]), "waiting_on": sw["wait_guard"], "waiting_since": iso(sw["wait_since"]),
                     "searches": list(sw["searches"])[-10:], "stop_requested": os.path.exists(self.stop_file),
                     "blocked": SECRET_RX.sub("[redacted]", str(sw.get("blocked") or "")),
                     "log": tail(os.path.join(self.state_dir, "logs", "sweep.log"))}
            sweep.update(self.sweep_progress())
        ver = self.read_verified()
        st = {
            "now": iso(self.clock()),
            # why the config was refused at start (the service runs nothing until it loads), else null
            "safe_mode": getattr(self, "safe_mode", None),
            "versions": {"tool": arrtool.VERSION, "tool_sha": ti and ti["sha"], "data_version": ti and ti["data_version"],
                         "data_sha": ti and ti["data_sha"], "config_sha": ti and ti["config_sha"]},
            "verify_passed": ver.get("at"),
            # it passed for other settings (a save since): the upgrade search waits for the next check
            "verify_stale": bool(ver.get("at")) and self.verify_stale(),
            # Setup's step 6 when Apply left nothing to do but no config check passed: Run the check, not Changes
            "plan_nothing_left": False if ver.get("at") else self.plan_nothing_left(),
            "connection": (self.cfg.get("connection") or {}).get("method"),
            # which app blocks the config has (Tasks marks a job whose app isn't set up instead of offering Run now)
            "configured": sorted(k for k in JOB_NEEDS_APPS if self.cfg.get(k)),
            "jobs": jobs,
            "security": {"token": bool(self.token), "password": self.password_set(),
                         "token_for": self.svc.get("token_for", "all"),
                         "proxy_seen": self.proxy_warning(),
                         "forward_auth": bool((self.svc.get("trusted_proxy") or {}).get("header")),
                         "forward_auth_wide": list((self.svc.get("trusted_proxy") or {}).get("wide") or []),
                         "proxy_untrusted": self.proxy_untrusted_warning(),
                         "token_short": bool(self.token) and len(self.token) < TOKEN_MIN},
            "sweep": sweep,
            "guards": guards,
            "disk": self.disk_space(guards),
            "audit": self.audit_numbers(),
            "codec": {n: v.get("codec") for n, v in trends(self.state_dir, 30)[0].items()},
            "disk_left": disk_left(trends(self.state_dir, 30)[0]),
            "strip": self._safe_summary(),
            "groups": self.groups(),
            "whatif_tiers": self.whatif_tiers(),
            "pending_changes": len(self.pending_edits()),
            "fleet": fleet_summary(self.report("fleet")),
            "apps_look": apps_look(self.report("fleet"), self.libs()),
            "recent_upgrades": recent_upgrades_feed(self.report("upgrades")),
            # the whole report's count, not the capped feed's: "N more" counts what Upgrades lists (1.F63)
            "recent_upgrades_total": len(recent_upgrades_feed(self.report("upgrades"), n=None)),
            "recent_searches": recent_searches(self.state_dir),
            "sweep_day": sweep_day_counts(self.state_dir, self.clock()),
            "sweep_quiet": str((self.cfg.get("sweep") or {}).get("quiet_hours") or "")[:20],
            "problems": [{"key": k, "since": p.get("since"), "msg": p.get("msg")} for k, p in sorted(self.problems_now().items())],
            "digest_waiting": len(self.digest),
            "to_fix": self._safe_fix_counts(),
            "misscored": self._safe_mismatch_counts(),
            "state_mb": round(self.state_size / 1e6, 1) if self.state_size is not None else None,
            "state_db": {k: v for k, v in statedb.status(self.state_dir).items() if k in ("ok", "wal", "fts")},
            "apply_failed": self.apply_failed(),
            "restored_after_apply": self.restored_after_apply(),
            "plan_waiting": self.plan_waiting(),
            # "each was pushed once" only when something can be pushed to
            "notify_on": bool((self.cfg.get("notify") or {}).get("ntfy_url") or
                              [t for t in (self.cfg.get("notify") or {}).get("targets") or [] if isinstance(t, dict)]),
        }
        st["checklist"] = self.checklist(st)
        st["setup_na"] = self.setup_not_needed()
        # the sidebar's Setup badge reads this (nav_state runs on every page and can't build the checklist itself)
        counted = setup_counted(st["checklist"], st["setup_na"])                # as Setup counts them
        self._setup_progress = (sum(1 for x in counted if x[1]), len(counted))
        self._setup_progress_at = time.monotonic()
        st["setup_hidden"] = self.setup_banner_hidden() == list(self._setup_progress)
        # the sidebar's To fix badge and To fix's headline read this: Status' own split, from this same st (1.0.5)
        try:
            self._status_split = status_split(st)
        except Exception:
            self._status_split = None
        return st

    def problem_split_now(self):
        """(broken now, more problems) as Status counts them (status_split), rebuilt with Status when it is older
        than SETUP_BADGE_MAX_AGE (or a POST may have changed it, as the Setup count); None when it can't be built"""
        at = getattr(self, "_setup_progress_at", None)
        if at is None or time.monotonic() - at > SETUP_BADGE_MAX_AGE:
            try:
                self.status()
            except Exception:
                return None
        sp = getattr(self, "_status_split", None)
        return sp if isinstance(sp, tuple) and len(sp) == 2 else None

    def plan_waiting(self):
        """the changes in a plan that is ready and current (made from the live config with nothing staged since,
        no Apply after it), else 0"""
        pr = self.plan_result if isinstance(self.plan_result, dict) else {}
        if pr.get("rc") != 0 or pr.get("config_moved") or pr.get("edits") or self.pending_edits():
            return 0
        ap = parse_iso((self.apply_result or {}).get("at"))
        made = parse_iso(pr.get("at"))
        if made is None or (ap is not None and ap >= made):
            return 0
        m = re.match(r"^(\d{1,7}) change\(s\) planned", str(pr.get("changes") or ""))
        return int(m.group(1)) if m else 0

    def restored_after_apply(self):
        """a Restore… from Undo an apply that ran after the last Apply: the arr is back as it was, but the config
        still asks for what that Apply set, so the config check fails until the config is rolled back too or a plan
        and Apply put it back. {"instance", "at", "kept"} until a config check passes after it, else None"""
        pw = self.page_write or {}
        if pw.get("kind") != "restore" or pw.get("rc") != 0:
            return None
        at, ap = parse_iso(pw.get("at")), parse_iso((self.apply_result or {}).get("at"))
        if at is None or ap is None or ap > at:
            return None
        v = self.jobs.get("verify") or {}
        vt = parse_iso(v.get("last"))
        if vt is not None and vt > at and v.get("rc") == 0:
            return None
        meta = pw.get("meta") or {}
        name = str(meta.get("backup") or "")[:120]
        # "this Apply's changes" and the Apply's kept config copies only for a backup taken before an Apply (a record
        # that names no backup keeps the old words)
        after = name.startswith("pre-apply-") or not name
        return {"instance": str(meta.get("instance") or "")[:60], "at": pw.get("at"), "backup": name,
                "after_apply": after,
                "kept": [str(x)[:120] for x in (self.apply_result or {}).get("kept") or []][:4] if after else []}

    def apply_failed(self):
        """the last Apply from the page, when it failed (its words), until a later Apply or config check passes"""
        ap = self.apply_result or {}
        if ap.get("rc") is None or not (ap["rc"] != 0 or ap.get("verify_rc") not in (0, None) or
                                        ap.get("promote_error")):
            return None
        v = self.jobs.get("verify") or {}
        after = parse_iso(v.get("last")) and parse_iso(ap.get("at")) and parse_iso(v["last"]) > parse_iso(ap["at"])
        if after and v.get("rc") == 0:
            return None
        if ap["rc"] != 0:
            return str(ap.get("summary") or f"exit {ap['rc']}")[:300]
        return str(ap.get("promote_error") or ap.get("verify_summary") or "the config check after it failed")[:300]

    def setup_banner_hidden(self):
        """the setup progress [done, total] at which the owner hid Status' setup banner, or None"""
        try:
            with open(os.path.join(self.state_dir, SETUP_HIDE_FILE)) as fh:
                d = json.load(fh)
        except (OSError, ValueError):
            return None
        h = d.get("hidden_at") if isinstance(d, dict) else None
        return h if isinstance(h, list) and len(h) == 2 and all(isinstance(x, int) for x in h) else None

    def hide_setup_banner(self):
        """Status' "Hide until something changes": the banner stays hidden while the setup progress is what it is
        now. Only this page's own state file is written"""
        sp = getattr(self, "_setup_progress", None)
        if not sp:
            raise ValueError("open Status first: the setup progress isn't known yet")
        tmp = os.path.join(self.state_dir, SETUP_HIDE_FILE + ".tmp")
        with open(tmp, "w") as fh:
            json.dump({"hidden_at": [int(sp[0]), int(sp[1])], "at": iso(self.clock())}, fh)
        os.replace(tmp, os.path.join(self.state_dir, SETUP_HIDE_FILE))


def digest_due(digest, problems, now):
    """the daily digest goes out when something waited for it, or a problem is open past its last reminder (from
    then on it is in the digest only)"""
    return bool(digest) or any((now - (parse_iso((p or {}).get("since")) or now)).total_seconds() >= REMIND_AFTER[-1]
                               for p in problems.values())


def digest_message(digest, problems):
    """the daily digest's (title, body): what is still open first (a target that cuts the message short, Discord at
    2000, cuts the list instead), then each waiting item"""
    items = sorted(digest, key=lambda d: d["at"])
    head = ("Still open: " + ", ".join(alert_title(k) for k in sorted(problems)))[:500] + "\n" if problems else ""
    body = "\n".join(digest_line(d.get("key"), d.get("msg")) for d in items)
    if len(body) > 3500 - len(head):
        body = body[:3500 - len(head)].rsplit("\n", 1)[0] + "\n… and more on the status page"
    # the title counts both (it said "(0)" over a list of open problems)
    # "alerts": the open alerts (Status' Broken now), not To fix's problems, which the page counts apart
    return (f"Optimizearr daily digest: {plural(len(items), 'update')}, {plural(len(problems), 'alert')} still open",
            (head + body).rstrip("\n"))


def digest_line(key, msg):
    """one digest item: the kind in words, then its message in words ("- Fixed: Config check: The config check
    passed; it had been open for 2 h."). A list (Leaving Soon's titles) goes one per line under it"""
    k, t = str(key or ""), str(msg or "")
    if k.startswith("resolved: "):
        t = re.sub(r"^" + re.escape(k[len("resolved: "):]) + r": ", "", t)     # a resolved text saved before 1.0.2
    lines = [x.strip() for x in t.split("\n") if x.strip()]
    if len(lines) > 1:
        do = alert_do(k)
        return (f"- {alert_title(k)}:" + "".join(f"\n  · {plural_fix(x)[:200]}" for x in lines[:8])
                + (f"\n  {do}" if do else ""))
    return f"- {alert_title(k)}: {alert_push_text(k, lines[0] if lines else '')[:300]}"


RECENT_FEED_MAX = 12


def recent_upgrades_feed(rep, n=RECENT_FEED_MAX):
    """Status: the newest upgrades from upgrades.json (every library's "recent"), each with its size delta, codec
    change and score change. Plain values only; a row the report can't explain is shown without the missing parts."""
    def num(x):
        return x if isinstance(x, (int, float)) and not isinstance(x, bool) else None
    rows = []
    insts = (rep or {}).get("instances") if isinstance(rep, dict) else None
    for inst, v in (insts or {}).items() if isinstance(insts, dict) else ():
        for r in (v.get("recent") or []) if isinstance(v, dict) and isinstance(v.get("recent"), list) else []:
            if not isinstance(r, dict) or not r.get("date"):
                continue
            size, old = num(r.get("size")), num(r.get("old_size"))
            score, old_score = num(r.get("score")), num(r.get("old_score"))
            item = r.get("item")
            rows.append({"instance": str(inst), "title": str(r.get("title") or "?")[:200], "date": str(r["date"])[:25],
                         "item": item if isinstance(item, int) and not isinstance(item, bool) and item > 0 else None,
                         "release": str(r.get("release") or "")[:300], "change": str(r.get("change") or "")[:10],
                         "codec": str(r.get("codec") or "")[:10], "old_codec": str(r.get("old_codec") or "")[:10],
                         "size_gb": round(size / 1e9, 2) if size else None,
                         "size_delta_gb": round((size - old) / 1e9, 2) if size and old else None,
                         "score": score, "score_delta": score - old_score if score is not None and old_score is not None
                         else None, "tier": str(r.get("tier") or "")[:40] or None,
                         "old_tier": str(r.get("old_tier") or "")[:40] or None,
                         "gained": [str(x)[:60] for x in r.get("gained") or [] if isinstance(x, str)][:8]
                         if isinstance(r.get("gained"), list) else [],
                         "lost": [str(x)[:60] for x in r.get("lost") or [] if isinstance(x, str)][:8]
                         if isinstance(r.get("lost"), list) else []})
    rows.sort(key=lambda r: r["date"], reverse=True)
    return rows if n is None else rows[:n]


def explain_href(release, instance=None, app=None):
    """/explain for one release name (and the library whose formats score it, or only one app's libraries)"""
    return page_url("/explain", title=str(release or "")[:300], instance=instance or None,
                    app=app if app in ("radarr", "sonarr") and not instance else None)


# an episode, season or daily-show release (Sonarr's): S01, S01E01, S01E01E02 / S01E01-E02 / S01E01-02, E05, 1of6,
# Season 2 or a daily date. A movie name (Radarr's) has a year and none of these. Anything else (no year and no
# episode mark, as an absolute-numbered One.Piece.1071, or a year with only a 1x02 that a movie can have, as
# 10x10.2018) is unclear: Find then explains it in every library
RELEASE_EPISODE_RX = re.compile(r"(?i)(?:^|[._ -])(?:S\d{1,3}(?:E\d{1,4}(?:-?E?\d{1,4})*)?|E\d{2,4}|\d{1,2}of\d{1,2}|"
                                r"Season[._ -]?\d{1,3}|(?:19|20)\d\d[._-]\d\d[._-]\d\d)(?=$|[._ -])")
RELEASE_NXN_RX = re.compile(r"(?i)(?:^|[._ -])\d{1,2}x\d{2,3}(?=$|[._ -])")
RELEASE_YEAR_RX = re.compile(r"(?:^|[._ (\[-])(?:19|20)\d\d(?=$|[._ )\]-])")


def release_app(text):
    """the app a pasted release name belongs to: 'sonarr' for an episode, season or daily name, 'radarr' for a name
    with a year and no episode mark, None when it is unclear (no year and no episode mark; a year and a 1x02)"""
    t = str(text or "")
    if RELEASE_EPISODE_RX.search(t):
        return "sonarr"
    year = RELEASE_YEAR_RX.search(t)
    if RELEASE_NXN_RX.search(t):
        return None if year else "sonarr"
    return "radarr" if year else None


RECENT_UPGRADES_SHOWN = 5      # Status shows the newest five (B27); Upgrades has them all


def upgrade_flags(r):
    """a flagged upgrade-report title's flags, without "imported N times" when every import of its chain scored
    higher than the one before (arrtool.chain_rising: a climb, not a loop; an older report may still carry it)"""
    fl = _strs(r.get("flags")) if isinstance(r, dict) else []
    if arrtool.chain_rising(r.get("chain") if isinstance(r, dict) and isinstance(r.get("chain"), list) else []):
        fl = [x for x in fl if not x.startswith("imported ")]
    return fl


def render_recent_upgrades(rows, now=None, libs=None, limit=None, total=None):
    """Status: the recent upgrades feed (read-only); each title links to its title page, a downgrade to Explain.
    limit: show only the newest that many, with a count of the rest and the link to all of them. total: how many the
    whole report holds (the feed given may be capped), so "N more" is true. A first download ("new") is no upgrade:
    the heading names both when the list holds one"""
    if not rows:
        return ""
    more = 0
    n_all = max(_int(total), len(rows)) if total is not None else len(rows)
    if limit and n_all > limit:
        rows, more = rows[:limit], n_all - min(limit, len(rows))
    head = "Recent downloads and upgrades" if any(r.get("change") == "new" for r in rows) else "Recent upgrades"
    out = [f"<section id=recent><h2>{head}</h2><table><!--nofold--><tr><th>title</th><th>when</th><th class=num>size</th><th>codec</th>"
           "<th class=num title='The score the arr gave the new file when it was imported; its title page shows the "
           "score now'>score at import</th></tr>"]
    for r in rows:
        sd = r.get("size_delta_gb")
        # the bar goes first, so every row's size ends at the column's right edge, under its "size" header
        # the bar says on hover what it shows (L4): the change in size, against a 10 GB scale
        bar_ = size_bar(sd, tip=False) if isinstance(sd, (int, float)) else ""   # P3: one hover, the wrapper's
        if bar_:
            bar_ = (f"<span class=sbart title='{_e(size_bar_title(sd))}'>{bar_}</span>")
        size = bar_ + (
            _e(size_text(r['size_gb'] * 1e9)) if isinstance(r.get("size_gb"), (int, float)) else "-") + (
            f" <span class={'ok' if sd < 0 else 'sgrow' if sd > 0 else 'mut'}>({_e(size_delta(sd * 1e9))})</span>"
            if isinstance(sd, (int, float)) else "")
        codec = (f"{_e(r['old_codec'])} → {_e(r['codec'])}" if r.get("old_codec") and r["old_codec"] != r["codec"]
                 else _e(r.get("codec") or "-"))
        if re.match(r"(?i)^(x265|h\.?265|hevc)\Z", str(r.get("old_codec") or "")) and \
                re.match(r"(?i)^(x264|h\.?264|avc)\Z", str(r.get("codec") or "")):
            # B27: an x265 file replaced by x264 is marked, so a bigger file that won says why
            codec = f"<span class=warn title='an x265 file replaced by an x264 one: usually bigger'>{codec}</span>"
        scd = r.get("score_delta")
        # a score of 0: with no rank and no other format, nothing matched (the hover says so; Ranks help explains);
        # with a rank or gained formats, the formats that matched add up to 0
        sc = r.get("score")
        zero = isinstance(sc, int) and not isinstance(sc, bool) and sc == 0
        ranked = str(r.get("tier") or "") not in ("", "(no rank)", "(no tier)") or bool(r.get("gained"))
        zero_why = ("0: the formats that matched this release add up to 0" if ranked else
                    "0: no release-group rank and no other format matched this release")
        score = ((f"<span title='{_e(zero_why)}'>0</span>" if zero
                  else _e(f"{r['score']:,}" if isinstance(r.get("score"), int) else r["score"]))
                 if r.get("score") is not None else "-") + (
            f" <span class={'ok' if scd > 0 else 'bad' if scd < 0 else 'mut'}>({_e(signed(scd))})</span>" if scd is not None
            else " <span class=mut>(new)</span>" if r.get("change") == "new" else "")
        tier = (f"<div>{no_rank_link(tier_move(r['old_tier'], r['tier']))}</div>" if r.get("old_tier") and
                r.get("tier") and r["old_tier"] != r["tier"] else "")
        if not tier and zero and not ranked:
            tier = ("<div class=mut>no rank matched · <a href='/help#release-group-rank'>what ranks are</a></div>")
        elif not tier and zero and not (r.get("gained") or r.get("lost")):
            tier = (f"<div class=mut>{no_rank_link(_e(str(r.get('tier'))))} · the formats that matched add up to 0"
                    "</div>")
        if not tier and (r.get("gained") or r.get("lost")):
            # same tier (or none either side): the change came from the other formats
            tier = "<div class=mut>" + _e(", ".join(["+" + x for x in r.get("gained") or []] +
                                                   ["−" + x for x in r.get("lost") or []])) + "</div>"
        elif not tier and scd:
            tier = f"<div class=mut>{no_rank_link(_e(str(r.get('tier') or '(no rank)').replace('(no tier)', '(no rank)')))}, same rank</div>"
        down = r.get("change") == "down" or (scd is not None and scd < 0)
        why = (f" · <a href='{_e(explain_href(r['release'], r['instance']))}' aria-label='Explain {_e(str(r['release'])[:200])}'>Explain</a>"
               if down and r.get("release") else "")
        out.append(f"<tr><td>{title_link(r['title'], r['instance'], r.get('item'), libs)}"
                   f"<div class=mut>{_e(r['instance'])}{why}</div></td>"
                   f"<td class=nw>{_e(rel_time(r['date'], now) or when_plain(r['date']))}</td><td class=num>{size}</td>"
                   f"<td class=nw>{codec}</td><td class=num>{score}{tier}</td></tr>")
    # "10 more ·" kept whole, so a phone never starts a line with a lone dot (L4)
    # B27: what the small bar beside a size shows, said once under the table
    key_ = (" The bar beside a size: left (green) the new file is smaller than the one it replaced, right (amber) "
            "bigger; half the bar is 10 GB." if any(isinstance(r.get("size_delta_gb"), (int, float)) and
                                                    not isinstance(r.get("size_delta_gb"), bool) for r in rows) else "")
    out.append(f"</table><p class=mut>From last night's upgrade report.{key_} " +
               (f"<span class=nw>{more} more ·</span> " if more else "") +
               "<a class=nw href='/upgrades'>All upgrades →</a></p></section>")
    return "".join(out)


def size_bar_title(sd):
    """the hover words of a recent upgrade's size bar: which way the size went, and the bar's scale"""
    words = size_delta(sd * 1e9)
    if words == "same size":
        return "The same size as the file it replaced"
    return f"{words[:1].upper()}{words[1:]} than the file it replaced (a full half of the bar is 10 GB or more)"




def container_name(hostname=None):
    """what `docker exec` should name. Docker sets the hostname to the container's short id unless --hostname
    says otherwise, and `docker exec` takes that id; a hostname someone set is usually the container's name. A
    renamed container then still gets commands that work. service.exec_prefix overrides it."""
    h = (hostname if hostname is not None else socket.gethostname()).strip()
    if re.fullmatch(r"[0-9a-f]{12}", h) or re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,62}", h):
        return h
    return "optimizearr"


def guard_of(reason):
    r = reason.lower()
    if r.startswith(("disk ", "cannot read disk ")):
        return "disk"
    if "cloudflare" in r:                      # before "cache": its reasons mention the Cloudflare cache
        return "cloudflare"
    if r.startswith("download pool"):         # before "queue": its reasons mention downloading
        return "pool"
    if "root folder" in r:
        return "root folder"
    for k, words in (("queue", ("queued", "queue")), ("cache", ("full", "cache")), ("mover", ("mover",)),
                     ("parity", ("parity",)), ("ssh", ("ssh",))):
        if any(w in r for w in words):
            return k
    return r[:40]


_load_part("03_page_shell")
_load_part("04_ranks_organize")
_load_part("05_nav_style_script")
_load_part("06_status_fix")
_load_part("07_help_tasks")
_load_part("08_setup_wizard")
_load_part("09_changes")
_load_part("10_queue_storage")
_load_part("11_apps")
_load_part("12_title_ranks_profiles")
_load_part("13_history_activity")
_load_part("14_settings")
_load_part("15_settings_connection")
_load_part("16_apps_recommendations")
_load_part("17_media_servers")
_load_part("18_settings_libraries")
_load_part("19_ui_extras")
_load_part("20_handler")
def start_cfcache(cfg, state_dir, host="0.0.0.0"):
    """the Cloudflare cookie cache (cfcache.py) on its own port when "cloudflare": {"proxy": true}; else None.
    It logs to <state>/logs/cfcache.log. Its settings are read once: a change needs a container restart."""
    cf = (cfg or {}).get("cloudflare") or {}
    if not cf.get("proxy"):
        return None
    import logging, logging.handlers
    import cfcache
    lg = logging.getLogger("cfcache")
    path = os.path.abspath(os.path.join(state_dir, "logs", "cfcache.log"))
    for old in list(lg.handlers):           # a handler on another state dir's log (an earlier start) is replaced
        if getattr(old, "baseFilename", None) != path:
            lg.removeHandler(old)
            old.close()
    if not lg.handlers:
        h = logging.handlers.RotatingFileHandler(path, maxBytes=LOG_MAX, backupCount=LOG_KEEP)
        h.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(message)s"))
        lg.addHandler(h)
        lg.setLevel(logging.INFO)
        lg.propagate = False
    conf = cfcache.Config.from_dict(cf, state_dir)
    srv = cfcache.serve(conf, host)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    lg.info("cf-cache %s on :%d -> %s (ttl %d min, validate=%s, max solves %d)", cfcache.VERSION, conf.port,
            conf.solver_url, conf.cache_ttl_minutes, conf.validate_cached, conf.max_concurrent_solves)
    return srv


# ---- live updates (1.1.0, PR 6): the page script's two reads. Both are GETs behind the same login as the pages,
# and neither writes anything.
PULSE_PATH = "/ui/api/pulse"          # Service.pulse_view as JSON, with an ETag (a poll that finds nothing new: 304)
LOG_STREAM_PATH = "/ui/api/log-stream"    # a log's new lines as Server-Sent Events (Handler._log_stream)
# The log stream holds its connection open, so it has caps of its own, well inside the page server's (MAX_CONNECTIONS,
# PER_ADDRESS): at most SSE_MAX streams at once, SSE_PER_ADDRESS from one address (the TCP peer, as PER_ADDRESS
# counts), each SSE_LIFETIME seconds long; the browser then opens it again where it left off (Last-Event-ID). Past a
# cap the answer is 503, and the page says to reload for new lines.
SSE_MAX = 8
SSE_PER_ADDRESS = 2
SSE_LIFETIME = 60           # seconds a stream stays open
SSE_HEARTBEAT = 15          # seconds of no new line before a comment line keeps the connection (and proxies) awake
SSE_POLL = 1.0              # seconds between looks at the log file
SSE_RETRY_MS = 3000         # the browser's wait before it opens the stream again
SSE_BACKLOG = 64 * 1024     # bytes read at most per look: a stream that fell further behind skips ahead (and says so)
SSE_LINES_MAX = 400         # lines sent at most per look (the log page shows LOG_LINES)
# where a stream is in a log: "<inode>.<byte offset>" (the event id, and the page's data-at). A new inode is a rotated
# log: read from its start
SSE_AT_RX = re.compile(r"^(\d{1,20})\.(\d{1,15})\Z")
LOG_JOB_RX = re.compile(r"^[a-z0-9][a-z0-9-]{0,40}\Z")
_SSE_LOCK = threading.Lock()
_SSE_OPEN = {}              # address -> log streams open from it


def sse_enter(addr):
    """take a log stream's place for addr -> True, or False when SSE_MAX are open or SSE_PER_ADDRESS from addr"""
    with _SSE_LOCK:
        if sum(_SSE_OPEN.values()) >= SSE_MAX or _SSE_OPEN.get(addr, 0) >= SSE_PER_ADDRESS:
            return False
        _SSE_OPEN[addr] = _SSE_OPEN.get(addr, 0) + 1
        return True


def sse_leave(addr):
    with _SSE_LOCK:
        left = _SSE_OPEN.get(addr, 0) - 1
        if left > 0:
            _SSE_OPEN[addr] = left
        else:
            _SSE_OPEN.pop(addr, None)


def log_stream_at(path):
    """where a log ends now, as a stream position ("<inode>.<size>"); "0.0" when it isn't there yet"""
    try:
        st = os.stat(path)
        return f"{st.st_ino}.{st.st_size}"
    except OSError:
        return "0.0"


def log_stream_read(path, at):
    """the whole lines written to a log since position at ("<inode>.<offset>", log_stream_at) -> (lines, the new
    position, skipped). Each line redacted as tail() does for the log page, and flagged as the page marks it: 1 an
    error (red), 2 a run's ===== line. A rotated log (another inode, or shorter) is read from its start; a line still
    being written waits for its end; more than SSE_BACKLOG bytes behind skips ahead (skipped=True)"""
    m = SSE_AT_RX.match(str(at or ""))
    ino, off = (int(m.group(1)), int(m.group(2))) if m else (0, 0)
    try:
        st = os.stat(path)
    except OSError:
        return [], "0.0", False
    if st.st_ino != ino or off > st.st_size:
        ino, off = st.st_ino, 0
    if st.st_size == off:
        return [], f"{ino}.{off}", False
    start = max(off, st.st_size - SSE_BACKLOG)
    try:
        with open(path, "rb") as fh:
            fh.seek(start)
            data = fh.read(st.st_size - start)
    except OSError:
        return [], f"{ino}.{off}", False
    skipped = start > off
    if skipped:
        cut = data.find(b"\n")                  # the read began inside a line: from the next one
        if cut < 0:
            return [], f"{ino}.{start}", True
        data, start = data[cut + 1:], start + cut + 1
    end = data.rfind(b"\n")
    if end < 0:
        return [], f"{ino}.{start}", skipped
    raw = data[:end].decode("utf-8", errors="replace").split("\n")
    if len(raw) > SSE_LINES_MAX:
        raw, skipped = raw[-SSE_LINES_MAX:], True
    lines = []
    for x in raw:
        x = SECRET_RX.sub("[redacted]", x.rstrip("\r"))
        lines.append([x, (2 if LOG_RUN_RX.match(x) else 1 if log_line_is_error(x) else 0)])
    return lines, f"{ino}.{start + end + 1}", skipped


MAX_CONNECTIONS = 64        # requests handled at once; past it a connection gets a quick 503 and is closed
HEADER_DEADLINE = 20        # seconds a client has to send its request line and headers (a slow drip is cut off)
BODY_DEADLINE = 20          # seconds a client has to send a POST body, all of it (the same, for the body)
PER_ADDRESS = 16            # connections at once from one address: one LAN client can't take every slot
HEALTH_RESERVE = 4          # extra slots, past MAX_CONNECTIONS, that answer only /healthz (Docker, Kubernetes probes)
_BUSY_REPLY = (b"HTTP/1.0 503 Service Unavailable\r\nRetry-After: 5\r\nContent-Type: text/plain\r\n"
               b"Content-Length: 31\r\nConnection: close\r\n\r\ntoo many connections; try again\n")


def _page_changed(service):
    """Service.page_changed, for a handler whose service may be a test's stand-in without it"""
    fn = getattr(service, "page_changed", None)
    if callable(fn):
        try:
            fn()
        except Exception:                # noqa: BLE001  a POST never fails over the page cache
            pass


class PageServer(http.server.ThreadingHTTPServer):
    """the page's server: a longer listen queue, and at most MAX_CONNECTIONS handler threads, so a flood of open
    connections can't grow threads without bound"""
    request_queue_size = 64
    daemon_threads = True

    def __init__(self, *a, **kw):
        self.slots = threading.BoundedSemaphore(MAX_CONNECTIONS)
        self.reserve = threading.BoundedSemaphore(HEALTH_RESERVE)
        self.per_addr, self.reserved, self.addr_lock = {}, set(), threading.Lock()
        super().__init__(*a, **kw)

    def _busy(self, request):
        try:
            request.settimeout(2)
            request.sendall(_BUSY_REPLY)
        except OSError:
            pass
        self.shutdown_request(request)

    def process_request(self, request, client_address):
        addr = str(client_address[0] if isinstance(client_address, tuple) else client_address)
        with self.addr_lock:
            if self.per_addr.get(addr, 0) >= PER_ADDRESS:
                return self._busy(request)
            if self.slots.acquire(blocking=False):
                kind = "slot"
            elif self.reserve.acquire(blocking=False):
                kind = "reserve"                       # full: this connection may ask only for /healthz
                self.reserved.add(id(request))
            else:
                return self._busy(request)
            self.per_addr[addr] = self.per_addr.get(addr, 0) + 1
        try:
            super().process_request(request, client_address)
        except BaseException:
            self._release(request, addr, kind)
            raise

    def _release(self, request, addr, kind):
        with self.addr_lock:
            left = self.per_addr.get(addr, 0) - 1
            if left > 0:
                self.per_addr[addr] = left
            else:
                self.per_addr.pop(addr, None)
            if kind == "reserve":
                self.reserved.discard(id(request))
        (self.reserve if kind == "reserve" else self.slots).release()

    def process_request_thread(self, request, client_address):
        addr = str(client_address[0] if isinstance(client_address, tuple) else client_address)
        kind = "reserve" if id(request) in self.reserved else "slot"
        try:
            super().process_request_thread(request, client_address)
        finally:
            self._release(request, addr, kind)


def make_server(service, port, host="0.0.0.0"):
    h = type("BoundHandler", (Handler,), {"service": service})
    return PageServer((host, port), h)


def seed_arrs(appdata, ports=None):
    """{instance name: app} for every Radarr/Sonarr config.xml under a mounted appdata folder, named the way
    local discovery names them. Reads only <InstanceName>, <Port> and the folder name: no key is kept. A folder the
    owner set aside (_archive-..., arrtool._archived_folder) is left out. ports: a dict filled with {name: port}"""
    out = {}
    root = appdata.rstrip("/")
    for d, dirs, files in os.walk(root):
        rel = os.path.relpath(d, root)
        if rel != "." and rel.count(os.sep) >= 2:
            dirs[:] = []
        dirs.sort()
        if rel == "." or "config.xml" not in files:
            continue
        try:
            with open(os.path.join(d, "config.xml"), encoding="utf-8", errors="replace") as fh:
                text = fh.read(200000)
        except OSError:
            continue
        m = re.search(r"<InstanceName>(.*?)</InstanceName>", text, re.S)
        hint = ((m.group(1) if m else "") + " " + rel).lower()
        app = "radarr" if "radarr" in hint else "sonarr" if "sonarr" in hint else None
        n = rel.replace(os.sep, "_")
        if app and "<ApiKey>" in text and not arrtool._archived_folder(n):
            out[n] = app
            pm = re.search(r"<Port>\s*(\d{1,5})\s*</Port>", text)
            if ports is not None and pm and 0 < int(pm.group(1)) < 65536:
                ports[n] = int(pm.group(1))
    return out


HOST_PROBE_TIMEOUT = 2          # seconds per GET /ping
HOST_PROBE_PORTS = 3            # arr ports tried per candidate


def default_gateway(route="/proc/net/route"):
    """the container's default gateway (on Docker's bridge network, the host) from /proc/net/route: the row whose
    destination is 00000000, its gateway in little-endian hex -> "172.17.0.1", or None"""
    try:
        with open(route, encoding="ascii", errors="replace") as fh:
            lines = fh.read(65536).splitlines()[1:]
    except OSError:
        return None
    for ln in lines:
        f = ln.split()
        if len(f) >= 3 and f[1] == "00000000" and re.fullmatch(r"[0-9A-Fa-f]{8}", f[2]) and int(f[2], 16):
            return socket.inet_ntoa(int(f[2], 16).to_bytes(4, "little"))
    return None


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    """a redirect is answered as it is (its 3xx status), never followed"""
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def _ping_status(url):
    """GET url without a proxy, a key or a redirect: the HTTP status (a 3xx as itself, never followed), or None
    when nothing answers"""
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}), _NoRedirect())
    try:
        with opener.open(urllib.request.Request(url, headers={"User-Agent": "Optimizearr"}),
                         timeout=HOST_PROBE_TIMEOUT) as r:
            return r.status
    except urllib.error.HTTPError as e:
        return e.code
    except (OSError, ValueError):
        return None


def probe_arr_host(ports, get=None, route="/proc/net/route"):
    """the address the arrs answer at from this container, or None: the default gateway (Docker's bridge network),
    then 127.0.0.1 (host networking), each asked GET http://<it>:<port>/ping for up to HOST_PROBE_PORTS of the arrs'
    own ports (unauthenticated, no key, HOST_PROBE_TIMEOUT s each, all at once). The first candidate that gets a 200
    wins. get(url) -> status (tests)"""
    get = get or _ping_status
    ports = list(dict.fromkeys(p for p in ports or () if isinstance(p, int) and 0 < p < 65536))[:HOST_PROBE_PORTS]
    cands = [c for c in (default_gateway(route), "127.0.0.1") if c]
    cands = list(dict.fromkeys(cands))
    if not ports:
        return None
    jobs = [(c, p) for c in cands for p in ports]

    def one(job):
        try:
            return get(f"http://{job[0]}:{job[1]}/ping") == 200
        except Exception:                       # noqa: BLE001  nothing there
            return False
    with concurrent.futures.ThreadPoolExecutor(max_workers=len(jobs)) as ex:
        ok = list(ex.map(one, jobs))
    return next((c for c in cands if any(o for (c2, _p), o in zip(jobs, ok) if c2 == c)), None)


HOST_WHY_FOUND = ("found automatically: the arrs answered here from this container. The server's LAN address (e.g. "
                  "192.168.1.10), which the arrs' ports are published on, works too")
HOST_WHY_SET = "the server's LAN address, which the arrs' ports are published on, e.g. 192.168.1.10"


def seed_guard_paths(run="/host/run", cache="/host/cache", mdstat="/proc/mdstat"):
    """the upgrade search's host guards a first start can fill in from what the container sees: the mover pid in a mounted,
    non-empty /var/run; a cache pool that is a mount of its own (not a folder of the image); Unraid's mdstat (it has
    mdResyncPos). What isn't there is left out, so doctor names it. -> {key: path}"""
    out = collections.OrderedDict()
    try:
        if os.path.isdir(run) and os.listdir(run):
            out["mover_pid"] = os.path.join(run, "mover.pid")
    except OSError:
        pass
    try:
        if os.path.isdir(cache) and arrtool.pool_problem(cache) is None:
            out["cache_pool"] = cache
    except OSError:
        pass
    try:
        with open(mdstat, encoding="utf-8", errors="replace") as fh:
            if re.search(r"^mdResyncPos=\d+\s*$", fh.read(), re.M):
                out["mdstat"] = mdstat
    except OSError:
        pass
    return out


EXAMPLE_INSTANCE_KEYS = ("features", "fallback_season_pack", "score_profiles")


def example_instance_defaults(app, primary=False, uhd=False):
    """the example config's settings for a library of this app (its features and variants, the season-pack
    fallback, an empty score_profiles), so a library seeded or turned managed on the page builds what the README
    describes instead of the bare minimum. uhd: a 4K library (library_is_4k) gets no variants (no Lossless,
    Keep or Efficient copy of a 2160p profile); its other features stay"""
    try:
        with open(os.path.join(HERE, "config", "instances.example.json"), encoding="utf-8") as fh:
            ex = json.load(fh, object_pairs_hook=collections.OrderedDict)
    except (OSError, ValueError):
        return collections.OrderedDict()
    src = next((i for i in (ex.get("instances") or {}).values() if isinstance(i, dict) and i.get("app") == app), {})
    out = collections.OrderedDict((k, copy.deepcopy(src[k])) for k in EXAMPLE_INSTANCE_KEYS if k in src)
    if uhd and isinstance(out.get("features"), dict):
        out["features"].pop("variants", None)
    if primary and src.get("primary"):
        out["primary"] = True
    return out


def library_is_4k(n, inst):
    """a 4K (2160p) library: arrtool's one rule (is_4k_conf: its "uhd" key, the uhd pack, the name, its ladder or the
    quality profiles it scores), so the page, the config check and plan never disagree"""
    return arrtool.is_4k_conf(n, inst)


# the features Managed brings, in words (the Libraries and Add confirms list them)
FEATURE_WORDS = {"language_guards": "language guards (foreign dubs blocked)",
                 "language_blocks": "Polish voice-over and language-code blocks",
                 "lo_label": "the low-bitrate x264 label", "hq_label": "the high-bitrate x264 label",
                 "codec_rules": "codec rules (AV1 and VVC last, x264 10-bit blocked)",
                 "size_floor": "the 1080p size floor",
                 "profile_language_any": "profile language Any (the language formats decide)",
                 "season_pack_bonus": "the season pack bonus", "edition_traps": "edition traps",
                 # 1.0.9: the 0-point 'File on disk' format; without it a file and a release score alike
                 "file_marker": "the file marker (needed for the x264 size rules: it tells a file you own from a "
                                "release so your files keep their score and releases rank by size)"}


def lossless_line(n, profs=(), why="the config's Lossless variant"):
    """the sentence that says a Lossless variant moves titles to a copy of their profile"""
    prof = ", ".join(p for p in profs or () if isinstance(p, str))
    # no placeholder inside the quotes when no profile is ticked
    return (f"{n}: titles with lossless audio move to a '{prof} · Lossless' copy of the profile ({why}; the plan "
            "names them)." if prof else
            f"{n}: titles with lossless audio move to a Lossless copy of their profile (for example "
            f"'1080p · Lossless'; {why}; the plan names them).")


def managed_features_words(n, inst, feats, profs=None, when="with Managed"):
    """[sentences] for what a library's features do once it is Managed: the features on, the Lossless line,
    the Keep / Efficient copies, and for a 4K library that it gets no copies"""
    inst = inst if isinstance(inst, dict) else {}
    feats = feats if isinstance(feats, dict) else {}
    profs = [p for p in (inst.get("score_profiles") or []) if isinstance(p, str)] if profs is None else profs
    out = []
    on = [FEATURE_WORDS.get(k, k.replace("_", " ")) for k, v in feats.items()
          if k != "variants" and not str(k).startswith("_") and v is True]
    if on:
        out.append(f"{n}: {when} come {', '.join(on)}.")
    vs = [v for v in feats.get("variants") or [] if isinstance(v, str)] if isinstance(feats.get("variants"), list) \
        else []
    if "Lossless" in vs:
        out.append(lossless_line(n, profs, "the Lossless variant, added " + when))
    ke = [v for v in vs if v in ("Keep", "Efficient")]
    if ke:
        out.append(f"{n}: {' and '.join(ke)} copies of the profile are made only when a title you list moves into "
                   "one (the plan names them).")
    if not vs and library_is_4k(n, inst):
        out.append(f"{n}: a 4K library gets no profile copies (no Lossless, Keep or Efficient).")
    if _wiz_anime(n) and feats.get("language_guards") is False:
        out.append(f"{n}: anime, so the language guards and codec rules stay off (dual audio and x264 10-bit are "
                   "allowed). Managed (anime) ranks anime groups instead of the x265 ladder.")
    return out


def seed_load_error(cfg, d):
    """why a first-start config would not load (service_config, then the arrtool model on a temporary copy), or ''"""
    fd, chk = tempfile.mkstemp(prefix=".seed-check-", suffix=".json", dir=d)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as fh:
            json.dump(dict(cfg, state_dir=os.path.join(d, "state")), fh)
        service_config(cfg)
        arrtool.Model(config_path=chk, overlay_path=os.path.join(HERE, "config", "overlay.example.json"),
                      need_overlay=False, moves_path=os.path.join(d, ".seed-check-moves.json"))
        return ""
    except (arrtool.Abort, ValueError) as e:
        return arrtool.redact(e)[:200]
    finally:
        try:
            os.remove(chk)
        except OSError:
            pass


def seed_config(config_path, appdata="/host/appdata", probe=None):
    """first start with an empty /config: write a config there, state_dir next to it, and carry on so the page
    shows what to do. With the host's appdata mounted it is a local connection listing every Radarr/Sonarr found as
    mode protect (read-only); otherwise the generic example. Never overwrites. With ARR_HOST blank the server's
    address is found by probe(ports) (default probe_arr_host: GET /ping, no key); none answering leaves it blank."""
    d = os.path.dirname(os.path.abspath(config_path))
    os.makedirs(d, exist_ok=True)
    if os.path.exists(config_path):
        return
    with open(os.path.join(HERE, "config", "instances.example.json"), encoding="utf-8") as fh:
        example = fh.read()
    cfg = json.loads(example, object_pairs_hook=collections.OrderedDict)
    ports = {}
    found = seed_arrs(appdata, ports) if os.path.isdir(appdata) else {}
    odd = sorted(n for n in found if not library_name_ok(n))
    if odd:
        # a folder name the config refuses as a library name (a space, brackets) would make a config that doesn't
        # load, and every later Settings save refused for it: left out, and said
        print(f"First start: left out {', '.join(odd)}: a library name takes letters, digits and . _ - only (local "
              "discovery names a library after its folder). Rename the folder, then Find libraries on Settings → "
              "Libraries.", flush=True)
        found = {n: a for n, a in found.items() if n not in odd}
        ports = {n: p for n, p in ports.items() if n not in odd}
    if found:
        host, why = os.environ.get("ARR_HOST", "").strip(), HOST_WHY_SET
        if not host:
            host = (probe or probe_arr_host)([ports[n] for n in sorted(ports)]) or ""
            if host:
                why = HOST_WHY_FOUND
        cfg["connection"] = collections.OrderedDict(method="local", appdata=appdata, host=host, _host_why=why)
        cfg["connection"].update(seed_guard_paths())
        insts, seen = collections.OrderedDict(), set()
        for n, a in sorted(found.items()):
            insts[n] = collections.OrderedDict([("app", a), ("mode", "protect")])
            insts[n].update(example_instance_defaults(a, primary=a not in seen, uhd=library_is_4k(n, insts[n])))
            anime_features(n, insts[n].get("features"))      # the wizard's and Settings' anime rule
            seen.add(a)
        cfg["instances"] = insts
        what = f"a local connection with the {len(found)} Radarr/Sonarr found in {appdata}, all Read only"
        why = seed_load_error(cfg, d)
        if why:
            # the same check a Settings save runs: a seed that wouldn't load is never written (every save after it
            # would be refused for a reason the owner didn't cause); the generic example is written instead
            print(f"First start: the config found in {appdata} would not load ({why}): writing the generic example "
                  "instead.", flush=True)
            found, cfg = {}, json.loads(example, object_pairs_hook=collections.OrderedDict)
    if not found:
        # the generic example, every library read only (mode protect) until the owner makes one Managed
        for i in (cfg.get("instances") or {}).values():
            if isinstance(i, dict):
                i["mode"] = "protect"
        what = "the generic example, every library Read only"
    cfg = collections.OrderedDict([("_seeded_by", "Optimizearr first start: delete this line once you've edited "
                                                   "the file")] + list(cfg.items()))
    cfg["state_dir"] = os.path.join(d, "state")
    with open(config_path, "x", encoding="utf-8") as fh:
        json.dump(cfg, fh, indent=1)
    ov = os.path.join(d, "overlay.json")
    if not os.path.exists(ov):
        shutil.copyfile(os.path.join(HERE, "config", "overlay.example.json"), ov)
    # what to do next is the same for every install: the page's setup wizard (the setup code follows in this log)
    con = cfg.get("connection") if isinstance(cfg.get("connection"), dict) else {}
    nohost = (" The server's address wasn't found: the wizard's step 2 asks for it (or set connection.host in the "
              "config)." if con.get("method") == "local" and not con.get("host") else "")
    print(f"No config found: wrote {config_path} with {what}. Open this container's page (port 8484 unless "
          "service.port says otherwise) and follow the setup wizard; it asks for the setup code printed below. The "
          f"jobs stay quiet (read only, no alerts) until the wizard's Save.{nohost}", flush=True)


def config_state_dir(config_path):
    """the state folder a config names, read before the Service is built (None when the file can't be read: the
    Service's own load then says why)"""
    try:
        with open(config_path, encoding="utf-8") as fh:
            cfg = json.load(fh)
    except (OSError, ValueError):
        return None
    sd = cfg.get("state_dir") if isinstance(cfg, dict) else None
    return os.path.expanduser(sd if isinstance(sd, str) and sd else "~/arrtool-state")


def restart_service(svc, srv, lock, argv, execv=os.execv, sleep=time.sleep):
    """safe mode's config loads again: the same process starts over on it (exec), so every part of the
    service (state folder, jobs, webhooks, the Cloudflare cache) is built from the good file. The page answers the
    Roll back first; the lock and the listening socket close with the old process image."""
    sleep(2)                                   # the Roll back's answer is sent before the page goes away
    srv.shutdown()
    srv.server_close()
    if hasattr(lock, "close"):
        lock.close()
    print("the config loads again: restarting to leave safe mode", flush=True)
    args = list(sys.argv[1:] if argv is None else argv)
    execv(sys.executable, [sys.executable, os.path.abspath(__file__)] + args)
    return 0                                   # only when execv is a test's stand-in


def _second_service(state_dir):
    print(f"STOP: another Optimizearr service already uses {state_dir} (it holds service.lock). Two would "
          "run every job twice: stop the other container first.", file=sys.stderr)
    return 2


def take_service_lock(state_dir):
    """an exclusive flock on <state>/service.lock for the life of this process -> its open file (keep it), or None
    when another service holds it. The kernel drops it when the process ends, so a crash leaves nothing stale."""
    try:
        import fcntl
    except ImportError:                     # no fcntl (Windows): no guard
        return True
    os.makedirs(state_dir, exist_ok=True)
    fh = open(os.path.join(state_dir, "service.lock"), "a")
    try:
        fcntl.flock(fh, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except OSError:
        fh.close()
        return None
    return fh


# ---- round 16, report pages and Settings: plain answers -------------------------------------------------------------
SETTINGS_TAB_INTRO = "Settings tab"     # no PAGE_INTRO entry: a Settings tab has its own lead line instead


SETTINGS_TAB_LEAD = {
    "keys": "The keys Optimizearr uses to read your apps. Save and test stores the key here and tries it once; if "
            "a new key fails, the one that worked before stays. Nothing in your apps changes.",
    "login": "Who can open this page. Changes only this page's own login.",
    # 5.14: what saves at once and what waits for Apply is said once, under the table (LIBRARIES_SAVE_WORDS)
    "libraries": "Which Radarr/Sonarr libraries Optimizearr reads, and which it may manage. Saving here changes "
                 "nothing in Radarr or Sonarr.",
    "schedule": "When each job runs. Read-only jobs are safe to leave on. Jobs under Writers change things in your "
                "apps, and so does a box marked changes things (Queue cleaning, and the torrent jobs under "
                "Downloads); turning one on asks first.",
    "notifications": "Where alerts go (Discord, ntfy, email and others). Saving changes nothing in your apps.",
    "integrations": "The download clients, media servers and other apps Optimizearr reads. Saving a card changes "
                    "only what is read. Buttons that change an app (a torrent client's, for one) stay off until you "
                    "turn them on, each on its own card.",
    "rules": "Rules for queue cleaning and Leaving Soon. Saving here changes nothing in Radarr, Sonarr or any other app. Queue rules sort the Queue page right "
             "away; removals and Leaving Soon act once their job is on.",
    "general": "Theme, how Optimizearr finds your apps, quarantine and config backups.",
    "import": "Bring settings over from Recyclarr, Decluttarr and others. Nothing changes until you stage and Apply.",
}


def settings_tab_lead(tab):
    """a Settings tab's plain answer, its first line"""
    t = SETTINGS_TAB_LEAD.get(tab)
    return f"<p class=pans>{_e(t)}</p>" if t else ""


_IMPORT_UNIT_RX = re.compile(r"^[A-Za-z%]{1,8}(/[A-Za-z]{1,6})?\Z")
IMPORT_TO_WORDS = {"(the default)": "left at its default", "(always)": "always on", "(left alone)": "left alone",
                   "(not imported)": "not imported", "(the schedule)": "set on the Schedule tab"}


def import_value_words(v, cap=6):
    """7.F13 / 6.3: a mapped value in words: a number, text, "on" / "off", a list or a small table with "and N more"
    after its first few items. Never a JSON null or a Python value; None is ""."""
    if v is None:
        return ""
    if isinstance(v, bool):
        return "on" if v else "off"
    if isinstance(v, (int, float)):
        return f"{v:g}" if isinstance(v, float) else str(v)
    if isinstance(v, str):
        return arrtool.redact(v)[:80]
    if isinstance(v, (list, tuple)):
        items = [import_value_words(x, 3) for x in v]
        items = [x for x in items if x != ""]
        return ", ".join(items[:cap]) + (f" and {len(items) - cap} more" if len(items) > cap else "")
    if isinstance(v, dict):
        items = [f"{str(k).replace('_', ' ')} {import_value_words(x, 3)}".strip() for k, x in v.items()
                 if x is not None]
        return ", ".join(items[:cap]) + (f" and {len(items) - cap} more" if len(items) > cap else "")
    return ""


def import_line_words(x):
    """6.3: one mapped setting as (setting name, the value and its note together). A note that is only a unit
    ("KB/s", "days") goes after the value as its suffix; any other note follows it in brackets, or stands alone when
    the value is empty. Never drops the value because a note is there."""
    val = import_value_words(x.get("value"))
    note = str(x.get("note") or "").strip()
    if val and re.match(r"^[\w ]{1,40}: ?" + re.escape(val) + r"\Z", note):
        note = ""                                  # "Strikes: 3" beside the value 3 says nothing more
    if note and _IMPORT_UNIT_RX.match(note):
        val, note = (f"{val} {note}" if val else note), ""
    return val + (f" ({note})" if note and val else note if note else "")


def import_part_words(name, mapped, cap=20):
    """Import settings: one plain line per setting a staged part sets: the setting's name, its value (with its note or
    unit), and the other tool's own key small and gray after it. A line that repeats says so once, not again; a list
    cut at cap says "and N more" (6.3, 6.F6). The JSON is folded elsewhere."""
    lines, count = [], collections.OrderedDict()
    for x in mapped:
        to = str(x.get("to") or "")
        if to == name or to.startswith(name + "."):
            label = config_key_name(to)
            if to == name or label.lower().replace(" ", "") == to.lower().replace(" ", ""):
                label = str(x.get("from") or to)
            else:
                # K26: the group's name is the row's heading already: "Ignore clients", not "Queue cleaning: Ignore
                # clients" on every line
                head, sep, rest = label.partition(": ")
                group = config_key_name(name)
                if sep and rest and (head == group or group.startswith(head + " ") or head.startswith(group)):
                    label = rest[:1].upper() + rest[1:]
            what = import_line_words(x)
            key = (label, what, str(x.get("from") or ""))
            count[key] = count.get(key, 0) + 1
    for (label, what, frm), n in count.items():
        lines.append(f"<li>{_e(label)}{': <b>' + _e(what) + '</b>' if what else ''}"
                     + (f" <span class=mut>(× {n})</span>" if n > 1 else "")
                     + (f" <small class=mut>from {_e(frm)}</small>" if frm else "") + "</li>")
    if not lines:
        return ""
    return ("<ul class=help>" + "".join(lines[:cap]) + "</ul>"
            + (f"<p class=mut>and {len(lines) - cap} more settings (see the full list below)</p>"
               if len(lines) > cap else ""))


CONNECTION_WORDS = {"static": "Static (a fixed address for each app; on Unraid, Local adds the cache, mover and "
                               "parity checks)",
                    "local": "Local (Unraid: reads each app's address and key from its appdata folder)"}


def arr_word(lib):
    """the app a library is, for "Radarr says: …" (radarr-4k → Radarr); "The arr" when the name says neither"""
    n = str(lib or "").lower()
    return "Radarr" if n.startswith("radarr") else "Sonarr" if n.startswith("sonarr") else "The arr"


_QR_SIZE = re.compile(r"\(the file is ([\d.]+ ?[GMT]B)\)", re.I)


def queue_reason_words(raw, lib=None, size=None, can_import=True):
    """a download the arr won't import, its reason in plain words (the arr's own text is shown in small print under
    it), or '' when the reason is already plain or unknown. size: the download's bytes (the queue report's), so a
    "sample" too big to be one says so; can_import: the row has Import… (else no button is named)"""
    t = str(raw or "")
    app_ = arr_word(lib)
    app_ = "Radarr/Sonarr" if app_ == "The arr" else app_
    what = "movie" if app_ == "Radarr" else "episode" if app_ == "Sonarr" else "title"
    asks = ": Import… shows the file and asks first." if can_import else "."
    if re.match(r"\s*(import rejected: )?sample\b", t, re.I):
        m = _QR_SIZE.search(t)
        big = (size_text(size) if isinstance(size, (int, float)) and not isinstance(size, bool) and
               size >= arrtool.FORCE_IMPORT_SAMPLE_MIN_MB * 1e6 else None)
        if m or big:
            return f"{app_} thinks this is a sample clip, but at {m.group(1) if m else big} it is probably the whole {what}{asks}"
        return f"{app_} thinks this is a sample clip, not the {what}: check the file before you import it."
    if re.search(r"unable to determine if file is a sample", t, re.I):
        return f"{app_} can't tell if this is a sample clip{asks}"
    if re.search(r"matched to (movie|series) by id|via grab history", t, re.I):
        return (f"{app_} matched this download by its ID, not by its name, so it wants you to confirm the match "
                "before it imports.")
    if re.search(r"not an? (custom format |quality revision |quality )?upgrade", t, re.I):
        return f"{app_} already has a file at least this good, so it won't import this one."
    if re.search(r"no files found are eligible|no video files", t, re.I):
        return f"No video file {app_} can import was found in this download."
    if re.search(r"unknown (movie|series)|unable to identify", t, re.I):
        return f"{app_} can't tell which {'show' if app_ == 'Sonarr' else what} this is: pick it by hand."
    return ""


# where a report job's findings are when its To fix areas hold no row: its own page, by name
FINDINGS_PAGE_WORDS = {"/indexers": "Indexers", "/apps": "Apps", "/upgrades": "Upgrades", "/mismatches": "Mis-scored files",
                       "/queue": "Queue", "/trash": "TRaSH", "/templates": "Templates", "/plex": "Plex",
                       "/media": "Media servers"}


# a To fix area in two or three words, where a line names several areas' counts side by side
FIX_AREA_SHORT = {"import": "broken files", "language": "audio language", "misscored": "mis-scored",
                  "mislabeled-remux": "Remux labels", "hdr": "4K HDR", "group": "release groups", "dubbed": "dubbed",
                  "subs": "subtitles", "tags": "tags", "torrents": "torrents", "storage": "storage"}


def job_findings_link(n, kind, counts=None):
    """Tasks: a job that found something links to where its findings are fixed (its To fix section). counts: To fix's
    {area: n}; with them the link goes to the first of its areas that has rows and says how many rows To fix holds
    (a report counts files, To fix rows), or to its own page (the scorecard's flagged indexers: Indexers) when
    To fix holds none"""
    areas = FIX_SOURCES.get(n)
    if kind != "findings":
        return ""
    if counts is not None and areas:
        have = [a for a in areas if _int(counts.get(a))]
        if have:
            total = sum(_int(counts.get(a)) for a in have)
            # G1 S3: two areas (the import check's broken files and audio language) are named, so the number adds up
            # to the ones To fix shows
            parts = (" <span class=mut>(" + ", ".join(f"{_int(counts.get(a)):,} {_e(FIX_AREA_SHORT.get(a, a))}"
                                                       for a in have) + ")</span>" if len(have) > 1 else "")
            return (f"<div><a href='{_e('/fix?area=' + have[0])}'>{plural(total, 'row')} on To fix →</a>{parts}"
                    "</div>")
        page_ = FINDINGS_LINK.get(n) or REPORT_COUNT_RX.get(n, (None, ""))[1]
        if page_ in FINDINGS_PAGE_WORDS:
            return f"<div><a href='{_e(page_)}'>See them on {_e(FINDINGS_PAGE_WORDS[page_])}&nbsp;→</a></div>"
        return ""             # nothing left on To fix (hidden, or fixed since): no link to an empty section
    if not areas:                 # a report job whose findings have their own To fix area (new release groups)
        link = FINDINGS_LINK.get(n, "")
        return (f"<div><a href='{_e(link)}'>See them on To fix&nbsp;→</a></div>" if link.startswith("/fix?") else "")
    a = areas[0]
    return (f"<div><a href='{_e('/fix?tab=' + FIX_TAB_OF.get(a, 'suggestions') + '#' + a)}'>See them on To fix&nbsp;→</a>"
            "</div>")


def whatif_pos_word(t):
    """where the rank data lists a group, in words: 'x264 list br1' -> 'x264 Tier 1', 'x264 list sonarr_web2' ->
    'x264 Tier 2 (WEB)', a rank key as its format's name; never the list's internal id"""
    return rank_pos_words([t])


def whatif_totals(r):
    tot = {"up": 0, "down": 0, "libs_down": [], "f_up": 0, "f_down": 0, "g_up": 0, "g_down": 0}
    for n, res in (r.get("instances") or {}).items():
        c = res.get("counts") or {} if isinstance(res, dict) else {}
        up, down = _int(c.get("files_up")) + _int(c.get("grabs_up")), _int(c.get("files_down")) + _int(c.get("grabs_down"))
        tot["up"] += up
        tot["down"] += down
        for k in ("f_up", "f_down", "g_up", "g_down"):
            tot[k] += _int(c.get(("files_" if k[0] == "f" else "grabs_") + k[2:]))
        if down:
            tot["libs_down"].append(n)
    return tot


def whatif_lead(r, group, tier):
    """What if: the verdict first: does this move make files score higher or lower, and what follows"""
    if not (r.get("files_at") or r.get("grabs_at")):
        return ""
    tot = whatif_totals(r)
    to = tier_word(tier) if tier != "none" else "no rank"
    if not tot["up"] and not tot["down"]:
        return (f"<p class=pans><b>Moving {_e(group)} to {_e(to)} changes no file's score today</b>: only how its "
                "future releases score.</p>")
    def what(d_):
        return " and ".join(x for x in (plural(tot["f_" + d_], "file") if tot["f_" + d_] else "",
                                        plural(tot["g_" + d_], "recent grab") if tot["g_" + d_] else "") if x)
    if tot["down"] and not tot["up"]:
        return (f"<p class=pans><b>This move makes {what('down')} score "
                f"lower</b> (in {_e(', '.join(tot['libs_down']))}): the upgrade search would start replacing them. "
                "Check the rank before you stage it.</p>")
    if tot["up"] and not tot["down"] and whatif_stacked(r):
        return (f"<p class=pans><b>This move makes {what('up')} score higher, but some only because they would match "
                "two ranks at once</b>: read the warning below before you stage it.</p>")
    if tot["up"] and not tot["down"]:
        return (f"<p class=pans><b>This move makes {what('up')} score "
                "higher</b>: they would be kept over releases they lose to today.</p>")
    return (f"<p class=pans><b>Mixed: {tot['up']} score higher, {tot['down']} lower.</b> The tables below show "
            "which.</p>")


def ladder_variant_names(v, profiles):
    """the profile names a variant column stands for: each scored base profile with its " · Keep" (say) ending"""
    return [f"{p}{arrtool.SEP}{v}" for p in profiles or []]


def ladder_spellings(rows):
    """names that differ only in case on different rank rows (Kira on one rank, KIRA on another) -> [[(name, rank)]]:
    one line each on the page, so two spellings don't read as a bug"""
    seen = collections.defaultdict(lambda: collections.OrderedDict())
    for r in rows:
        for g in r.get("groups") or []:
            seen[str(g).lower()].setdefault(str(g), LQ_ROW_WORDS.get(r.get("tier")) or str(r.get("cf") or
                                                                                              r.get("tier") or ""))
    return [list(by.items()) for _k, by in sorted(seen.items()) if len(by) > 1 and len(set(by.values())) > 1]


def tiers_lead(d, lib, vs):
    """the Rank ladder's lead: top is what the library prefers and # is the order, which column a title's profile
    uses, and when the arr replaces a file. The rest of "how to read this" is tiers_notes, in the bullets under it"""
    profs = [p for p in d.get("profiles") or [] if isinstance(p, str)]
    std = (f"Titles on {_e(', '.join(profs[:3]))}{' …' if len(profs) > 3 else ''} use the <b>Standard</b> column"
           if profs else "Its titles use the <b>Standard</b> column")
    return (f"<p class=pans><b>Top = the files {_e(lib)} prefers; # is the order.</b> {std}; the arr replaces a file "
            "when a release on a better rank scores at least the profile's minimum upgrade step more.</p>")


def tiers_notes(d, vs):
    """the Rank ladder's "how to read this" bullets (plain text, escaped by help_list): what a "Tier N" in a format's
    name means (only when this ladder has one), the other columns, and why a group can be on more than one rank
    (counted once; spellings of one name said plainly)"""
    rows = [r for r in d.get("rows") or [] if isinstance(r, dict)]
    profs = [p for p in d.get("profiles") or [] if isinstance(p, str)]
    out = []
    # a "Tier N" name from this ladder, one whose N isn't its # where there is one
    named = [(k, str(r.get("cf")), re.search(r"\bTier (\d+)", str(r.get("cf") or ""))) for k, r in enumerate(rows, 1)]
    named = [(k, cf, int(m.group(1))) for k, cf, m in named if m]
    tiered = next((cf for k, cf, n in named if n != k), named[0][1] if named else "")
    if tiered:
        out.append(f"A name such as “{tiered}” is the format's name in Radarr/Sonarr, so its number doesn't always "
                   "follow #.")
    if vs:
        each = "; ".join(f"{v} for titles on {', '.join(ladder_variant_names(v, profs)[:2]) or 'its ' + v + ' copy'}"
                         for v in vs)
        out.append(f"The other column{'s' if len(vs) > 1 else ''}: {each}. Bold marks a score that differs from Standard.")
    where = collections.defaultdict(set)
    shown = {}
    for k, r in enumerate(rows, 1):
        for g in r.get("groups") or []:
            key = str(g).lower()
            where[key].add(k)
            shown.setdefault(key, [])
            if str(g) not in shown[key]:
                shown[key].append(str(g))
    # spellings of one name first (they read as a bug otherwise), then by name
    doubles = sorted((k for k, ks in where.items() if len(ks) > 1), key=lambda k: (len(shown[k]) == 1, k))
    if doubles:
        names = [" / ".join(shown[k]) for k in doubles]
        out.append(f"{plural(len(doubles), 'group')} {'is' if len(doubles) == 1 else 'are'} on more than one rank "
                   f"({', '.join(names[:4])}{' …' if len(names) > 4 else ''}): each of those ranks matches a "
                   "different kind of their releases (for example WEB or disc, x265 or x264).")
    sp = ladder_spellings(rows)
    for one in sp[:2]:
        ns = [n for n, _r in one]
        out.append(f"{', '.join(ns[:-1])} and {ns[-1]} are {len(ns)} spellings of one name: "
                   + ", ".join(f"{n} is on {r_}" for n, r_ in one) + ".")
    if len(sp) > 2:
        out.append(f"… and {plural(len(sp) - 2, 'more name')} spelled more than one way.")
    return out


def profile_diffs(libs):
    """[(library, difference)]: every managed profile setting whose arr value differs from the config, as the Apps
    check last read them (profile_compare). Profiles' lead counts it, and Changes names it when its plan says nothing
    is left (G1 S4): one list for both pages"""
    return [(lb["instance"], x) for lb in libs or [] if isinstance(lb, dict) and lb.get("live")
            for x in profile_compare(lb, count="list") or []]


def profiles_plan_note(n, libs_n, read_at, plan):
    """(G1 S4) Profiles reads the arrs' profiles with the Apps check; Changes' plan reads them when it runs. When
    Profiles lists N differing settings but the last good plan found nothing to change, the page says which read is
    newer and what to press, so the two pages never just contradict each other. plan: {"at", "nothing"} -> html"""
    plan = plan if isinstance(plan, dict) else {}
    if not n or not plan.get("nothing") or not plan.get("at"):
        return ""
    ra, pa = parse_iso(read_at), parse_iso(plan.get("at"))
    what = f"{plural(n, 'profile setting')} in {plural(libs_n, 'library', 'libraries')}"
    if ra and pa and ra > pa:
        return (f"<p class=warn id=profiles-vs-plan>Profiles lists {what} that differ from your config (read "
                f"{when_text(read_at)}), after the last plan ({when_text(plan['at'])}) found nothing to "
                "change: run the plan again on <a href='/changes'>Changes</a> to include them.</p>")
    seen = when_text(read_at) if read_at else "an older one"
    # nothing to do here (the newer read found them matching): a plain note, one fact a line
    return (f"<div class=note id=profiles-vs-plan><p>Profiles' last read ({seen}) lists {what} that differ from your "
            f"config.</p><p>The plan from {when_text(plan['at'])} read the arrs later and found them matching.</p>"
            "<p>Check again on <a href='/profiles'>Profiles</a> reads them now.</p></div>")


def changes_profiles_note(cs):
    """profiles_plan_note for Changes, from changes_status' "profiles" """
    pp = (cs or {}).get("profiles") if isinstance((cs or {}).get("profiles"), dict) else {}
    return profiles_plan_note(_int(pp.get("n")), _int(pp.get("libs")), pp.get("at"), pp.get("plan"))


def profiles_lead(libs, plan=None, read_at=None):
    """Profiles: the plain answer: how many managed settings the next Apply changes, each in words (now → after),
    and where the scored profiles are chosen. plan: {"at", "nothing"} of the last good plan (profiles_plan_note)"""
    diffs = profile_diffs(libs)
    where = (" Which profiles get scored is chosen on <a href='/settings?tab=libraries'>Settings → Libraries</a>.")
    if not diffs:
        # "managed" is a library's type too (Read only / Managed): the lead says what it checked instead
        # the upgrades / language clause only where Optimizearr sets one of them in some profile
        sets = {k for lb in libs if isinstance(lb, dict) and lb.get("live")
                for p in (lb["live"].get("quality") or []) if isinstance(p, dict)
                for k, v in profile_tool_sets(lb, p).items() if v and k != "scored"}
        what = " and ".join(w for k, w in (("upgrades", "upgrades"), ("language", "language")) if k in sets)
        return ("<p class=pans><b>The next Apply changes no profile setting</b>: the settings your config names match"
                + (f", and the scored profiles already have the {what} Optimizearr sets" if what else "")
                + f". Their format scores are planned on <a href='/changes'>Changes</a>.{where}</p>")
    libs_n = len({n for n, _ in diffs})
    profs_n = len({(n, x[0], x[1]) for n, x in diffs})

    def one(n, x):
        what, label, field, now, after = x
        unit = " min" if "delay" in field.lower() and str(now).isdigit() and str(after).isdigit() else ""
        a_, b_ = str(now).split(", "), str(after).split(", ")
        if field.lower() == "qualities" and a_ != b_ and sorted(a_) == sorted(b_):
            # the same qualities in another order: say which one moves up
            return f"{n} {label}: quality order, {b_[0]} first instead of {a_[0]}"
        return f"{n} {label}: {field.lower()} {now}{unit} → {after}{unit}"
    # P2-4 (1.0.6): the answer in one sentence; each change (now → after) one line in a closed fold under it, so a
    # phone reaches the libraries without a wall of bold text first
    cap = 30
    items = "".join(f"<li>{_e(one(n, x))}</li>" for n, x in diffs[:cap]) + (
        f"<li class=mut>and {len(diffs) - cap} more</li>" if len(diffs) > cap else "")
    return (f"<p class=pans><b>{plural(len(diffs), 'setting')} in {plural(libs_n, 'library', 'libraries')} "
            f"will change on the next Apply</b> on <a href='/changes'>Changes</a>. Everything else "
            f"matches. They are in {plural(profs_n, 'profile')}: Changes counts each profile once (as “profiles "
            f"changed”, with its format scores), not each setting.{where}</p>" + profiles_plan_note(len(diffs), libs_n, read_at, plan)
            + f"<details class='hfold pchg'><summary>What changes ({len(diffs)})</summary>"
            f"<ul class=help>{items}</ul></details>")


def scorecard_batch_list(rep):
    """the indexers Set the suggested priorities… would set, in the report's order: arrtool's own rule
    (suggested_priority_moves: the report's stamp, exactly one Prowlarr id by that name in the scorecard's health rows,
    a suggestion of 1..50 that differs) less the ones set just now, at most FIX_TARGETS_MAX -> [name]. render_scorecard
    counts its button from it and indexers_lead names it, so the page says what arrtool does"""
    if not isinstance(rep, dict) or not isinstance(rep.get("indexers"), list) or \
            not arrtool.scorecard_stamp(rep.get("at")):
        return []
    ih_ = rep.get("indexer_health") if isinstance(rep.get("indexer_health"), dict) else {}
    ids = collections.Counter(str(x.get("name")) for x in ih_.get("rows") or [] if isinstance(x, dict)
                              and isinstance(x.get("id"), int) and not isinstance(x.get("id"), bool)
                              and 0 < x["id"] < 2 ** 31) if isinstance(ih_.get("rows"), list) else {}

    # the same leave-outs as arrtool: an indexer off in Prowlarr, or one whose definition is gone
    skip = {str(x.get("name")) for x in ih_.get("rows") or [] if isinstance(x, dict)
            and arrtool.priority_move_skipped(x)} if isinstance(ih_.get("rows"), list) else set()

    def num(v):
        return isinstance(v, int) and not isinstance(v, bool)
    return [str(r.get("indexer")) for r in rep["indexers"] if isinstance(r, dict) and ids.get(str(r.get("indexer"))) == 1
            and str(r.get("indexer")) not in skip and num(r.get("suggest")) and num(r.get("priority")) and 1 <= r["suggest"] <= 50
            and r["suggest"] != r["priority"] and not r.get("set_now")][:arrtool.FIX_TARGETS_MAX]


def scorecard_batch_names(rep):
    """scorecard_batch_list as a set of names"""
    return set(scorecard_batch_list(rep))


LOW_IMPORT_SHARE = 40        # an enabled indexer whose grabs import less often than this is named in the lead (red)


def indexers_lead_counts(rep, fleet):
    """what the Indexers lead counts, from what was checked: {"enabled", "fine", "look", "off", "nodef", "low",
    "pending"}. enabled/fine/look/off/nodef: Prowlarr's rows in the Apps check (look: enabled and flagged or backed
    off; nodef: turned-off ones whose definition is gone). low: enabled indexers (by the Apps check; all, without one)
    whose scorecard share of grabs that import is under LOW_IMPORT_SHARE, as [(name, %)]. pending: the suggested
    priorities Set the suggested priorities… would set (scorecard_batch_list)"""
    pr = (fleet or {}).get("prowlarr") if isinstance(fleet, dict) and isinstance(fleet.get("prowlarr"), dict) else {}
    ih = pr.get("indexer_health") if isinstance(pr.get("indexer_health"), dict) else {}
    hrows = [r for r in ih.get("rows") or [] if isinstance(r, dict)] if isinstance(ih.get("rows"), list) else []
    on = [r for r in hrows if r.get("enable")]
    off = [r for r in hrows if not r.get("enable")]
    look = [r for r in hrows if _indexer_needs_look(r)]
    off_names = {str(r.get("name")) for r in off}
    on_names = {str(r.get("name")) for r in on}
    low = []
    for r in (rep or {}).get("indexers") or [] if isinstance(rep, dict) and isinstance(rep.get("indexers"), list) else []:
        ok = r.get("success") if isinstance(r, dict) else None
        res = r.get("resolved") if isinstance(r, dict) else None
        # too few finished grabs to judge (the suggestions need SCORE_MIN_GRABS too): not named
        few = isinstance(res, (int, float)) and not isinstance(res, bool) and res < arrtool.SCORE_MIN_GRABS
        if isinstance(ok, (int, float)) and not isinstance(ok, bool) and ok < LOW_IMPORT_SHARE and not few and \
                str(r.get("indexer")) not in off_names:
            # "enabled" only when the Apps check says so: a name Prowlarr no longer lists, an arr's own indexer,
            # or no Apps check at all is named without it
            low.append((str(r.get("indexer")), ok, str(r.get("indexer")) in on_names))
    # an enabled indexer that answers well but whose grabs seldom import doesn't "work normally" either
    look_names = {str(r.get("name")) for r in look}
    low_on = {n for n, _, _ in low if n not in look_names}
    return {"rows": len(hrows), "enabled": len(on), "look": look, "off": len(off),
            "fine": sum(1 for r in on if str(r.get("name")) not in look_names | low_on),
            "nodef": sum(1 for r in off if r.get("no_definition") is True), "low": low,
            "pending": len(scorecard_batch_list(rep))}


def indexers_lead_tail(c, named=(), off_said=False):
    """the lead's counts after its first sentence: the turned-off indexers (and how many can't work), the enabled
    indexers whose grabs seldom import that the first sentence didn't name, and the suggested priorities waiting.
    off_said: the first sentence already said none is enabled, so only the can't-work note is added"""
    out = []
    if c["off"] and off_said:
        if c["nodef"]:
            out.append(f"{plural(c['nodef'], 'indexer')} can't work: {'its' if c['nodef'] == 1 else 'their'} "
                       "definition is gone, see <a href='/apps#prowlarr'>Apps</a>.")
    elif c["off"]:
        out.append(f"{plural(c['off'], 'indexer')} {'is' if c['off'] == 1 else 'are'} turned off in Prowlarr"
                   + (f" ({c['nodef']} can't work: {'its' if c['nodef'] == 1 else 'their'} definition is gone, see "
                      "<a href='/apps#prowlarr'>Apps</a>)" if c["nodef"] else "") + ".")
    low = [x for x in c["low"] if x[0] not in named]
    if low:
        out.append(" ".join(f"<b class=bad>{_e(n)}</b> is enabled, but only {_e(round(ok))}% of its grabs import."
                            if en else f"Only {_e(round(ok))}% of <b class=bad>{_e(n)}</b>'s grabs import."
                            for n, ok, en in low[:3]) + (f" And {len(low) - 3} more." if len(low) > 3 else ""))
    return " ".join(out)


def indexers_lead(rep, fleet):
    """Indexers: the plain answer, counting what was checked: which indexer needs a look and why, in words, and the
    suggested step; how many enabled ones work normally and how many are turned off (and can't work); enabled ones
    whose grabs seldom import; suggested priorities waiting. "Nothing to do here" only when none of these is left"""
    pr = (fleet or {}).get("prowlarr") if isinstance(fleet, dict) and isinstance(fleet.get("prowlarr"), dict) else {}
    ih = pr.get("indexer_health") if isinstance(pr.get("indexer_health"), dict) else {}
    hrows = [r for r in ih.get("rows") or [] if isinstance(r, dict)] if isinstance(ih.get("rows"), list) else []
    score = {str(r.get("indexer")): r for r in (rep or {}).get("indexers") or [] if isinstance(r, dict)} \
        if isinstance(rep, dict) and isinstance(rep.get("indexers"), list) else {}
    if not hrows and not score:
        return ""
    c = indexers_lead_counts(rep, fleet)
    bad = c["look"]
    batch_names = scorecard_batch_names(rep)
    pend = (f" <a href='#suggested'>{plural(c['pending'], 'suggested priority', 'suggested priorities')}</a> "
            f"{'is' if c['pending'] == 1 else 'are'} waiting: Set the suggested priorities… lists each change and asks "
            "first.") if c["pending"] else ""
    if not bad:
        n = c["fine"] if hrows else len(score) - len(c["low"])
        total = c["enabled"] if hrows else len(score)
        none_on = bool(hrows) and not c["enabled"]
        tail = indexers_lead_tail(c, off_said=none_on)
        en = "enabled indexer" if hrows and c["off"] else "indexer"
        if none_on:
            works = ("<b>The 1 indexer is turned off in Prowlarr</b>" if c["off"] == 1 else
                     f"<b>None of the {plural(c['off'], 'indexer')} is enabled in Prowlarr</b>")
        elif n and n == total and not (hrows and c["off"]):
            works = f"<b>All {plural(n, 'indexer')} work normally</b>" if n != 1 else \
                "<b>The 1 indexer works normally</b>"
        elif n:
            works = f"<b>{plural(n, en)} {'works' if n == 1 else 'work'} normally</b>"
        else:
            works = f"<b>No {en} works normally</b>"
        done = ": nothing to do here." if not c["low"] and not c["pending"] and n else "."
        return f"<p class=pans>{works}{done}" + (f" {tail}" if tail else "") + pend + "</p>"
    words = {"SLOW": "is slow to answer", "FAILING": "fails many of its searches", "ZERO-YIELD":
             "is searched but nothing is grabbed from it", "DISABLED": "is being backed off by Prowlarr"}
    one, said_batch = [], False
    for r in bad[:3]:
        nm = str(r.get("name") or "?")
        fl = r.get("flags") if isinstance(r.get("flags"), list) else []
        why = [words[f] for f in fl if isinstance(f, str) and f in words] or (
            ["is backed off by Prowlarr"] if r.get("disabled_till") else [])
        sc = score.get(nm) if isinstance(score.get(nm), dict) else {}
        ok = sc.get("success")
        if isinstance(ok, (int, float)) and not isinstance(ok, bool) and ok < 70:
            why.append(f"only {round(ok)}% of its grabs import")
        step = ""
        if isinstance(sc.get("suggest"), int) and isinstance(sc.get("priority"), int) and \
                sc["suggest"] > sc["priority"] and not sc.get("set_now"):
            # the buttons are explained once, under the tables that hold them; the lead only names the step
            step = f". Suggested: priority {_e(sc['priority'])} → {_e(sc['suggest'])}."
            if nm in batch_names:
                # I7: the button sets every one in the batch, so the lead names them all, not only this one's
                said_batch = True
                bl = scorecard_batch_list(rep)
                moves = [f"{_e(x)} {_e(score[x].get('priority'))} → {_e(score[x].get('suggest'))}" for x in bl[:4]
                         if isinstance(score.get(x), dict)]
                step = (f". Suggested priorities for {plural(len(bl), 'indexer')}"
                        + (f" ({', '.join(moves)}{', …' if len(bl) > 4 else ''})" if moves else "")
                        # M24 (1.0.6): a link that jumps to the button, not one that reads as the button
                        + ": <a href='#suggested'>see them below ↓</a>.")
        one.append(f"<b>{_e(nm)}</b> {_e(' and '.join(why) or 'needs a look')}{step or '.'}")
    fine = (f" {plural(c['fine'], 'other enabled indexer')} {'works' if c['fine'] == 1 else 'work'} normally."
            if c["fine"] else "")
    tail = indexers_lead_tail(c, {str(r.get("name")) for r in bad[:3]})
    # normal-size text: a list of what needs a look, not a headline (the answer line of the other pages)
    return (f"<p class=ixlead><b>{plural(len(bad), 'indexer')} need{'s' if len(bad) == 1 else ''} a look</b>: "
            + " ".join(one) + (f" And {_e(len(bad) - 3)} more." if len(bad) > 3 else "")
            + fine + (f" {tail}" if tail else "") + ("" if said_batch else pend) + "</p>")


def why_case(t):
    """sentence_case for a reason that may start with a codec or a release name: "far too small" -> "Far too small",
    "x265 file" stays"""
    t = str(t or "")
    return sentence_case(t) if re.match(r"[a-z][a-z]", t) else t


def sentence_case(t):
    """the first letter upper case, the rest as it is ("x265" and "HEVC" keep their case)"""
    t = str(t or "")
    return t[:1].upper() + t[1:]


def mismatch_counts(mm, libs=None):
    """the one count of mis-scored files every page uses (Status, To fix, Mis-scored files, Tasks, Trends): files
    (each library's counts per cause, at least the rows listed: the report keeps 500 rows a library), groups (the
    library and cause pairs with files: To fix's rows), files per library and per cause, and the Radarr/Sonarr
    libraries the report didn't check with why ("read_only", or "not_audited": added since, or not answering)"""
    inst = (mm or {}).get("instances") if isinstance((mm or {}).get("instances"), dict) else {}
    per_lib, per_cause, groups = {}, collections.Counter(), 0
    for n, r in inst.items():
        if not isinstance(r, dict):
            continue
        rows = [x for x in r.get("rows") or [] if isinstance(x, dict) and isinstance(x.get("cause"), str)] \
            if isinstance(r.get("rows"), list) else []
        c = r.get("counts") if isinstance(r.get("counts"), dict) else {}
        by = collections.Counter(x["cause"] for x in rows)
        k_all = {str(k): max(_int(v), by.get(k, 0)) for k, v in c.items()}
        for k, v in by.items():
            k_all.setdefault(k, v)
        per_lib[str(n)] = sum(k_all.values())
        for k, v in k_all.items():
            per_cause[k] += v
            groups += 1 if v else 0
    unchecked = {}
    for n, lb in sorted((libs or {}).items()):
        if not isinstance(lb, dict) or lb.get("app") not in ("radarr", "sonarr") or n in inst:
            continue
        unchecked[n] = "read_only" if lb.get("mode") == "protect" else "not_audited"
    return {"files": sum(per_lib.values()), "groups": groups, "libs": per_lib, "causes": dict(per_cause),
            "unchecked": unchecked}


def mismatch_count_words(c):
    """"349 files in 4 groups" (a group: one library and one cause, a row on To fix)"""
    c = c or {}
    return f"{plural(_int(c.get('files')), 'file')} in {plural(_int(c.get('groups')), 'group')}"


UNCHECKED_WORDS = {"read_only": "read only", "not_audited": "not in the last audit"}


def mismatch_causes_words(causes, before=False, no_rank=None, no_name=None):
    """the lead's second sentence: what the causes present mean, biggest first, each with its own fix. no_rank: (names
    that carry the codec and the group, rows) of x265 file matches no rank (no_rank_split), when the rows are known;
    no_name: the same for No stored release name. before: the audit is from before the last Apply (the banner above
    says Check again, so no line here repeats it)"""
    out = []
    nm = sum(_int(causes.get(k)) for k in MISMATCH_NAMING_CAUSES)
    if nm:
        out.append(f"{plural(nm, 'file')} {'lacks' if nm == 1 else 'lack'} the codec or the release group in the "
                   "name: Rename… fixes a title, and the <a href='/naming'>Naming fix</a> renames the rest in the "
                   "libraries it covers")
    k = _int(causes.get("no_release_name"))
    if k:
        rg, rn = no_name if no_name else (k, k)
        out.append(f"{plural(k, 'file')} {'has' if k == 1 else 'have'} no stored release name, so "
                   f"{'it scores' if k == 1 else 'they score'} from the file name only: " + (
                       "replace a file from its title page, or leave it (it still plays fine)" if rg >= rn else
                       "Rename… on the row fixes those whose name lacks the codec or group" if not rg else
                       "Rename… on the row fixes those whose name lacks the codec or group; replace the rest from "
                       "their title page, or leave them (they still play fine)"))
    k = _int(causes.get("no_tier_match"))
    gc, nr = no_rank if no_rank else (0, 0)
    if k and nr and gc < nr:
        # some of these names lack the codec (the cause only says the group is there): renaming fixes those
        # (an audit from before the last Apply: the banner above the lead says Check again, once on the page)
        out.append(f"{plural(k, 'file')} matched no rank: " + (f"{gc:,} of them already carry the codec and the "
                   "group; the rest lack the codec in the name (Rename… adds it)" if gc else
                   "their names lack the codec (Rename… adds it)"))
    elif k:
        out.append(f"{plural(k, 'file')} already {'carries' if k == 1 else 'carry'} the codec and the group but "
                   "matched no rank")
    return ("<ul class=alist>" + "".join(f"<li>{sentence_case(x)}.</li>" for x in out) + "</ul>") if out else ""


def mismatches_source_line(at, unchecked=None):
    """the lead's one gray line under it: the audit's age, then the libraries it doesn't check, each with why: "From
    the audit 10 h ago · not checked: radarr-4k (read only), sonarr-4k (not in the last audit)." (mismatches-head:
    one line, never three loose ones)"""
    nc = ", ".join(f"{_e(n)} ({_e(UNCHECKED_WORDS.get(w, w))})" for n, w in sorted((unchecked or {}).items()))
    head = f"From the audit {when_text(at)}" if at else ""
    if not head and not nc:
        return ""
    return ("<p class='mut msrc'>" + head + (" · not checked: " if head and nc else "Not checked: " if nc else "")
            + nc + ".</p>")


def mismatches_lead(mm, libs=None, filt=None, full=None, before=False, at=None):
    """Mis-scored files: the plain answer: how many files score wrong ("N files in M groups", the count every page
    uses), what the causes present mean, and the libraries the audit doesn't check. filt: the page's filters when one
    is on (mm is then the filtered report: nothing left says nothing matches, never "no mis-scored files"). full: the
    report before the filters: the totals and "Not checked" come from it, so a filtered page never calls the other
    libraries unchecked. before: the audit is from before the last Apply. at: the audit's time (the source line)"""
    full = full if isinstance(full, dict) else mm
    src = mismatches_source_line(at)
    allc = mismatch_counts(full, libs)
    here = mismatch_counts(mm)
    filt = filt or {}
    lib = filt.get("lib") if filt.get("lib") and (filt.get("lib") in (libs or {}) or
                                                   filt.get("lib") in allc["libs"]) else None
    showing = (f"<p class=filt>Showing <b>{_e(lib)}</b> only · <a href='{_e(clear_url('/mismatches'))}'>show all</a>"
               "</p>" if lib else "")
    if lib and lib in allc["unchecked"]:
        why = allc["unchecked"][lib]
        return showing + (
            f"<p class=pans><b>{_e(lib)} is not checked</b> (read only): the audit doesn't score a read-only "
            "library's files, so this page can't say whether they score right.</p>" if why == "read_only" else
            f"<p class=pans><b>{_e(lib)} is not checked</b>: the last audit didn't look at it (it was added since, "
            "or didn't answer). Check again runs the audit now.</p>") + src
    total = here["files"]
    if not total and (filt.get("q") or filt.get("kind")):
        return showing + nothing_matches(filt.get("q"), clear_url("/mismatches"), f" in {lib}" if lib else "") + src
    if not total and lib:
        return showing + (
            f"<p class=pans><b>No mis-scored files in {_e(lib)}</b> at the last audit, which ran before the last "
            "Apply.</p>" if before else
            f"<p class=pans><b>No mis-scored files in {_e(lib)}</b>: every file there scores as its name says.</p>") + src
    tail = mismatches_source_line(at, allc["unchecked"])
    if not total:
        return f"<p class=pans><b>No mis-scored files</b>: every file scores as its name says.</p>{tail}"
    if lib or filt.get("q") or filt.get("kind"):
        # one line names the filter: "Showing 1 of the 3 mis-scored files (radarr only) · show all"
        head = (f"<b>Showing {total:,} of the {plural(allc['files'], 'mis-scored file')}</b>"
                + (f" ({_e(lib)} only) · <a href='{_e(clear_url('/mismatches'))}'>show all</a>" if lib else "."))
        tail = src                       # the other libraries are filtered out, not unchecked
        showing = ""
    else:
        head = (f"<b>{_e(mismatch_count_words(allc))} score{'s' if allc['files'] == 1 else ''} wrong</b> "
                "<span class=mut>(a group is one library and one cause)</span>.")
    def rows_of(cause):
        return [x for r in (mm.get("instances") or {}).values() if isinstance(r, dict) and
                isinstance(r.get("rows"), list) for x in r["rows"] if isinstance(x, dict) and x.get("cause") == cause]
    nrows, mrows = rows_of("no_tier_match"), rows_of("no_release_name")
    return showing + f"<p class=pans>{head}</p>" + mismatch_causes_words(
        here["causes"], before, no_rank_split(nrows) if nrows else None,
        no_rank_split(mrows) if mrows else None) + tail


PLEX_NO_SECTIONS_WORDS = ("No Plex library is picked yet, so the dates snapshot and the date fix have nothing to "
                          "read and save nothing.")
PLEX_SECTIONS_HREF = "/settings?tab=integrations&open=plex#int-plex"


def ms_no_sections_words(sv):
    """the lead's line for a media server with no library picked on its card (Plex's: PLEX_NO_SECTIONS_WORDS)"""
    return (f"No {sv} library is picked yet, so the dates snapshot and the date fix have nothing to read and save "
            "nothing.")


def ms_no_sections_short(href, tag):
    """the snapshot's line under a lead that already said no library is picked: short, with the card's link"""
    return (f"<{tag} class=warn>No library picked yet (see above), so there is nothing to snapshot: "
            f"<a href='{_e(href)}'>tick them on the card</a>.</{tag}>")


def ms_pick_libraries_li(sv, href):
    """H6: the date fix card's line when no library is picked on the server's card: the step that comes first, said
    once (the lead above leaves it to this card), with the card's place spelled out: "the card" inside this card
    would read as this card"""
    return (f"<li class=warn>No {_e(sv)} library is picked yet, so the dates snapshot and the date fix have nothing to "
            f"read. Pick them on <a class=nw href='{_e(href)}'>Settings → Integrations → {_e(sv)}</a>.</li>")


def plex_snapshot_words(j, now=None):
    """the date snapshot's state in one line that agrees with the Jobs table: its last run (when it ran) and whether
    the nightly runs are on"""
    on = "nightly runs are on" if j.get("enabled") else "nightly runs are off"
    if j.get("last"):
        # H6: what is true: it ran (the Jobs table's Done) and there is still no saved snapshot to show
        return (f"The dates snapshot ran {rel_time(j['last'], now) or when_plain(j['last'])} but saved nothing yet; "
                f"its {on}.")
    return f"No snapshot yet: the Plex dates snapshot writes it ({on})."


def plex_turn_on_words(jobs, snap="plex-snapshot", fix_job="plex-addedat"):
    """H6: the Plex date fix card's one turn-on step: the dates snapshot first (the date fix reads it), then the date
    fix, each linked to its own row on Settings → Schedule; "" once the date fix is on. snap, fix_job: Jellyfin /
    Emby's jobs (media-snapshot, media-addedat) for their card"""
    j = lambda n: (jobs or {}).get(n) or {}  # noqa: E731
    if j(fix_job).get("enabled"):
        return ""
    fix = f"<a href='{schedule_href(fix_job)}'>the date fix</a>"
    if j(snap).get("enabled"):
        return f"<p>Turn on {fix} on Settings → Schedule.</p>"
    return (f"<p>Turn on <a href='{schedule_href(snap)}'>the dates snapshot</a> first, then {fix}, both on "
            "Settings → Schedule.</p>")


def plex_lead(d, jobs, now=None, card=False):
    """Media servers → Plex: its plain answer: do Plex and the arrs agree (and when that was checked), and is the date
    fix on, with the one place to turn it on. card: the Plex date fix card below says how (H6), so the lead only
    points to it"""
    pc = d.get("plex_check")
    bits = []
    pj = jobs.get("plex-check") or {}
    if job_pill("plex-check", pj)[0] == "failed":
        # 1.0.5: a failed last check is the answer (its error and fix are under Plex check), never an older "agree"
        bits.append(f"<b>The last Plex check failed</b> ({_e(rel_time(pj.get('last'), now) or 'recently')}): "
                    "why, and the fix, are under Plex check below.")
    elif isinstance(pc, dict) and ms_none_compared(pc) and not sum(_int(v) for v in (pc.get("counts") or {}).values()):
        bits.append("<b>Nothing compared yet</b>: no Plex library covers your libraries' folders, so the Plex check "
                    "had nothing to compare (Plex check below).")
    elif isinstance(pc, dict):
        found = sum(_int(v) for v in (pc.get("counts") or {}).values())
        when = f" (checked {rel_time(pc.get('at'), now)})" if pc.get("at") and rel_time(pc.get("at"), now) else ""
        bits.append(f"<b>Plex and the arrs agree</b>{_e(when)}." if not found else
                    f"<b>Plex and the arrs disagree on {plural(found, 'item')}</b>{_e(when)}: "
                    "<a href='/fix?area=plex'>see them on To fix</a>.")
    else:
        bits.append("<b>Not checked yet</b>: the " + _e((ms_cadence(jobs, "plex-check", "weekly") + " Plex check").strip())
                    + " compares Plex with the arrs.")
    if d.get("sections_set") is False and not card:
        # connected, and no library picked: the snapshot and the date fix save nothing (1.5). Said once, here, and
        # before the Schedule step: picking the libraries comes first. With the Plex date fix card below, the card
        # says it (H6), with its Schedule step after it
        bits.append(f"<span class=warn>{_e(PLEX_NO_SECTIONS_WORDS)}</span> <a href='{_e(PLEX_SECTIONS_HREF)}'>Tick "
                    "them on Plex&#x27;s card</a>.")
    fix_on = (jobs.get("plex-addedat") or {}).get("enabled")
    snap_on = (jobs.get("plex-snapshot") or {}).get("enabled")
    # the link goes to the row to turn on next: the date fix's own row (a writer, in the Writers fold) once the
    # snapshot is on; with both off, both steps, the snapshot's row first (the date fix reads it)
    how = ("" if fix_on else
           " (<a href='" + schedule_href("plex-addedat") + "'>turn it on under Settings → Schedule</a>)." if snap_on else
           " (<a href='" + schedule_href("plex-snapshot") + "'>turn on its dates snapshot, then the date fix, under "
           "Settings → Schedule</a>).")
    if card and not fix_on:
        how = "; how to turn it on is under Plex date fix, below."
    bits.append(f"Date fix: <b>{'on' if fix_on else 'off'}</b>. It keeps upgraded titles from showing as new in "
                "Plex" + ("." if fix_on else how))
    # the where-to line on its own line, under the answer: small type mid-paragraph reads as a broken line
    return ("<p class=pans>" + " ".join(bits) + "</p><p class=mut>Plex's address and token are on "
            "<a href='/settings?tab=integrations'>Settings → Integrations</a>.</p>")


def wanted_lead(missing, cutoff, n_libs, lib=None, tab=None, n_tab=0):
    """Wanted: its plain answer, how many titles are missing and how many are below the quality goal, and who works
    through them. tab: the list shown; Calendar and Collection gaps get their own answer (n_tab: how many it holds),
    since their rows have no Search now (1.0.6 M21)"""
    where = f"in {lib}" if lib else f"across {plural(n_libs, 'library', 'libraries')}" if n_libs > 1 else ""
    if tab == "calendar":
        if not n_tab:
            return f"<p class=pans><b>Nothing monitored comes out</b> in the next {arrtool.CALENDAR_DAYS} days {_e(where)}.</p>"
        return (f"<p class=pans><b>{plural(n_tab, 'release')}</b> in the next {arrtool.CALENDAR_DAYS} days "
                f"{_e(where)}. The arrs grab each one on their own once it is out; until then there is nothing to "
                "search.</p>")
    if tab == "gaps":
        return (f"<p class=pans><b>{plural(n_tab, 'collection')} with movies you don't have</b> {_e(where)}. This page "
                "never adds titles: add one in Radarr if you want it.</p>" if n_tab else
                f"<p class=pans><b>No collection gaps</b> {_e(where)}.</p>")
    if not missing and not cutoff:
        return f"<p class=pans><b>Nothing is wanted {_e(where)}</b>: every monitored title has a file at its goal.</p>"
    return (f"<p class=pans><b>{missing:,} missing</b> and <b>{cutoff:,} below the quality you set</b> (the arr's Cutoff "
            f"Unmet) {_e(where)}. The arrs and the upgrade search work through these on their own; Search now here "
            "asks for one title right away.</p>")


# To fix's areas that Status says under Broken now (open alerts, arr health errors): its headline's split names the rest
FIX_BROKEN_AREAS = ("problem", "health")


def fix_tab_lead(tab, counts, areas, split=None, old=()):
    """To fix: the tab's plain answer, its first line: how many things, of what, and the one next action. split: Status'
    (broken now, more problems) (problem_split): the Problems headline says the same two numbers as Status and the
    sidebar badge (1.0.5); None: the tab's own count. old: the areas from before the update (A9: Suggestions names
    its three biggest lists of now, never a stale one ahead of them)"""
    def names(parts):
        return ", ".join(f"{lbl[:1].lower() + lbl[1:] if not lbl[:2].isupper() else lbl} ({n:,})"
                         for n, lbl in parts[:3]) + (f" and {sum(n for n, _ in parts[3:]):,} more" if len(parts) > 3
                                                     else "")
    parts = [(counts[a], FIX_AREAS[a]) for a in areas if counts.get(a)]
    if tab == "suggestions":
        # A9: the biggest first (Problems keeps its order: most urgent first)
        rank = {FIX_AREAS[a]: (a in set(old or ()), -counts[a]) for a in areas if counts.get(a)}
        parts.sort(key=lambda x: rank[x[1]])
    total = sum(n for n, _ in parts)
    named = names(parts)
    if tab == "problems":
        tail = ("Start at the top. Most rows have a button that fixes it; a few only open the place it is "
                "fixed. A button that changes something asks first.</p>")
        if split is not None:
            b, m = (_int(x) for x in split)
            if not b and not m:
                return ""
            rest = names([(counts[a], FIX_AREAS[a]) for a in areas if counts.get(a) and a not in FIX_BROKEN_AREAS])
            if b:
                return (f"<p class=pans><b><span class=nw>{b} broken now</span>"
                        + (f" · <span class=nw>{_e(plural(m, 'more problem'))}</span>" if m else "") + "</b>. "
                        "Broken now comes first, as on <a href='/'>Status</a>"
                        + (f"; then {_e(rest)}" if rest else "") + ". " + tail)
            return (f"<p class=pans><b>{_e(plural(m, 'problem'))} need{'s' if m == 1 else ''} you</b>"
                    + (f": {_e(rest)}" if rest else "") + ". " + tail)
        if not total:
            return ""
        return (f"<p class=pans><b>{plural(total, 'thing')} need{'s' if total == 1 else ''} you</b>: {_e(named)}. "
                + tail)
    if tab == "suggestions":
        # G1 S5: the number the tab and Status show (the lists from before the update said apart)
        old_n = sum(_int(counts.get(a)) for a in areas if a in set(old or ()))
        head = (f"<b>{plural(total - old_n, 'suggestion')}</b>"
                + (f" (and {old_n:,} from before the update)" if old_n else "")
                + f", none of them urgent: {_e(named)}. " if total else "")
        return (f"<p class=pans>{head}Stage only queues a change: nothing reaches Radarr/Sonarr until you apply it "
                "on <a href='/changes'>Changes</a>.</p>")
    return ""


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--config", default="/config/instances.json")
    ap.add_argument("--overlay")
    ap.add_argument("--port", type=int)
    a = ap.parse_args(argv)
    if not os.path.exists(a.config):
        seed_config(a.config)          # then carry on: the page shows what fails until the config is edited
    # the lock first: building a Service changes state (it removes a sweep.stop left over), and a second
    # container must not do that to the first one's running sweep before it finds out it can't run
    one, sd = None, config_state_dir(a.config)
    if sd is not None:
        one = take_service_lock(sd)
        if one is None:
            return _second_service(sd)
    try:
        # a refused config starts safe mode (the page up, nothing running) instead of stopping here
        svc = Service(a.config, overlay_path=a.overlay, safe_mode_ok=True)
    except (OSError, ValueError) as e:      # the stand-in config can't be used either (its state folder unwritable)
        print(f"STOP: {arrtool.redact(e)}", file=sys.stderr)
        return 2
    if isinstance(svc.safe_mode, str):
        print(f"SAFE MODE: the config was refused at start: {svc.safe_mode}. The page is up with every job, webhook "
              "and button that changes something off: put a good config back on Settings → General → Roll back… "
              f"(backups in {os.path.join(svc.state_dir, 'config-backups')}) or fix {svc.config_path}; the service "
              "restarts on it once it loads.", file=sys.stderr, flush=True)
    if not isinstance(svc.safe_mode, str):
        svc.page_cache = True          # To fix, the sidebar and early ETags once per change (PAGE_CACHE_MAX_AGE)
    if sd != svc.state_dir:            # the file changed in between: lock the folder it names now
        one = take_service_lock(svc.state_dir)
        if one is None:
            return _second_service(svc.state_dir)
    port = a.port or svc.svc["port"]
    try:
        srv = make_server(svc, port, svc.svc.get("bind") or "0.0.0.0")
    except OSError as e:
        if e.errno in (errno.EADDRINUSE, errno.EADDRNOTAVAIL):
            print(f"STOP: port {port} on {svc.svc.get('bind') or '0.0.0.0'} is "
                  f"{'in use by another program' if e.errno == errno.EADDRINUSE else 'not an address of this host'}: "
                  "set service.port (or service.bind) in the config, or pass --port", file=sys.stderr)
            return 2
        raise
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    print(f"Optimizearr service: status page on port {port}; state in {svc.state_dir}", flush=True)
    # 1.1.0: copy the journals, Trends history and snapshots into the state database once (the files are kept);
    # in the background, so the page is up meanwhile (readers catch a file up on their own)
    threading.Thread(target=statedb.migrate, args=(svc.state_dir,), daemon=True, name="statedb-migrate").start()
    global ANNOUNCE_SETUP_CODE
    ANNOUNCE_SETUP_CODE = True
    if not svc.auth_on():
        try:
            svc.setup_code(announce=True)      # in the log at every start until a password is set
        except OSError as e:
            print(f"setup code not written: {arrtool.redact(e)}", file=sys.stderr, flush=True)
    try:
        cf = start_cfcache(svc.cfg, svc.state_dir, svc.svc.get("bind") or "0.0.0.0")   # service.bind covers it too
    except (OSError, ValueError, TypeError) as e:     # a busy port must not stop the scheduler
        cf = None
        svc.log("service").write(f"{svc.clock():%m-%d %H:%M} Cloudflare cache not started: {arrtool.redact(e)}\n")
        print(f"Cloudflare cache not started: {arrtool.redact(e)}", file=sys.stderr, flush=True)
    if cf is not None:
        svc.cfcache = cf
        print(f"Cloudflare cache on port {cf.server_address[1]} -> {cf.service.cfg.solver_url}", flush=True)
    try:                                   # for the image's HEALTHCHECK, which must not assume 8484
        with open(PORT_FILE, "w") as fh:
            fh.write(str(port))
    except OSError:
        pass
    # the handlers only set a flag: one that took a lock (the log's, the state-write lock) could deadlock against
    # this same thread holding it when the signal arrived. The loop below and a running job's should_abort act on it.
    signal.signal(signal.SIGTERM, lambda *_: setattr(svc, "signaled", True))
    signal.signal(signal.SIGINT, lambda *_: setattr(svc, "signaled", True))
    errors = 0
    while svc.shutdown_at is None and not svc.signaled and not svc.restart_wanted:
        try:
            svc.tick()
            errors = 0
            if "service error" in svc.problems:
                svc.resolve("service error", "the scheduler runs again")
        except Exception as e:         # one bad tick must not end the service (and every alert with it)
            errors += 1
            traceback.print_exc(file=sys.stderr)
            try:
                svc.recover_after_error()
                svc.alert("service error", "Optimizearr's scheduler hit an error of its own. It keeps running and "
                          "tries again in a minute; the page keeps working. If this repeats, it is a bug: the "
                          f"container log has the details. ({type(e).__name__}: {arrtool.redact(e)[:200]})")
            except Exception:
                pass
            if errors > 3:
                time.sleep(min(300, 20 * errors))     # a repeating error: don't spin (the page keeps serving)
        for _ in range(20):
            if svc.shutdown_at is not None or svc.signaled or svc.restart_wanted:
                break
            time.sleep(1)
    if svc.restart_wanted and not svc.signaled and svc.shutdown_at is None:
        return restart_service(svc, srv, one, argv)
    svc.signaled = True
    svc.take_signal()
    svc.finish_shutdown()
    if cf is not None:
        cf.shutdown()
    srv.shutdown()
    print("stopped", flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
