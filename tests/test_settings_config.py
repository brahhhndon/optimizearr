"""Settings tabs that write Optimizearr's own config: schedule, notifications, general. The password is asked
again, the result is checked before it is written, the old file is kept, and the service picks it up at once.
Offline. Run: python3 -m unittest discover -s tests -v"""
import copy, json, os, re, shutil, sys, tempfile, unittest
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.dirname(HERE))
import _testenv  # noqa: E402,F401  each test starts clean (tests/_testenv.py)
import service as S  # noqa: E402
import test_settings as TS  # noqa: E402


class Base(TS.D.HttpBase):
    html, set_password = TS.Page.html, TS.Page.set_password

    def setUp(self):
        super().setUp()
        self.start()
        self.addCleanup(lambda: setattr(S, "PAGE_AUTH_FN", lambda: None))
        p = mock.patch.object(S.Handler, "_slow_wrong", staticmethod(lambda *a: None))
        p.start()
        self.addCleanup(p.stop)
        self.ck = self.set_password()

    def file(self):
        with open(self.svc.config_path) as fh:
            return json.load(fh)

    def save(self, form, confirmed=True):
        form = dict(form, confirmed="1") if confirmed else dict(form)
        if confirmed and form.get("understood") == "1":
            # a save with a danger tick: its confirm page's own form (with the page's single-use token, 1.1.0)
            form = _testenv.with_ctok(self.req, "/settings/config", self.html(self.ck), form)
        return self.req("POST", "/settings/config", self.html(self.ck), form)

    def schedule_form(self, **over):
        f = {}
        for n, spec in S.service_config(self.file())["jobs"].items():
            if n == "sweep":
                if spec.get("enabled"):
                    f["en_sweep"] = "on"
                continue
            if spec.get("enabled") is not False:
                f[f"en_{n}"] = "on"
            if "every_hours" in spec:
                f[f"kind_{n}"], f[f"every_{n}"] = "every", str(spec["every_hours"])
            else:
                f[f"kind_{n}"], f[f"at_{n}"] = "at", spec.get("at", "04:00")
                if spec.get("weekday"):
                    f[f"wd_{n}"] = spec["weekday"]
        f.update(over)
        return {k: v for k, v in dict(f, section="schedule").items() if v is not None}


class ConfirmSaysWhatItMeans(Base):
    """1.3.0: a save's confirm names what the save also does, and a save that could never act is refused"""
    def page(self, form, host=None):
        hd = self.html(self.ck)
        if host:
            hd = dict(hd, Host=host)
        code, body, h = self.req("POST", "/settings/config", hd, form)
        return code, body.decode(), h

    def write(self, change):
        c = self.file()
        change(c)
        with open(self.svc.config_path, "w") as fh:
            json.dump(c, fh)
        self.svc.reload_if_changed()

    def flash(self, h):
        q = TS.urllib.parse.parse_qs(TS.urllib.parse.urlsplit(h.get("Location") or "").query)
        return str(self.svc.flash.get((q.get("error") or [""])[0], ""))

    def test_taking_out_the_name_the_page_is_open_at(self):
        """F17-4"""
        self.write(lambda c: c.setdefault("service", {}).update(allowed_hosts=["tower.example", "other.example"]))
        cfg = self.svc.cfg
        gone = lambda c: c["service"].update(allowed_hosts=["other.example"])  # noqa: E731
        said = S.page_host_lost_html("tower.example:8484", cfg, gone)
        self.assertIn("class=bad", said)
        self.assertIn("You have this page open at tower.example. After this save it no longer opens there.", said)
        self.assertIn("IP address", said)
        for host, change in (("other.example:8484", gone), ("192.0.2.7:8484", gone), ("localhost:8484", gone),
                             ("tower.example", lambda c: None), ("evil.example", gone), (None, gone)):
            with self.subTest(host=host):
                self.assertEqual(S.page_host_lost_html(host, cfg, change), "")
        # the connection's own address is allowed too, and named when it is one
        con = dict(cfg, connection=dict(cfg.get("connection") or {}, host="192.0.2.7"))
        self.assertIn("(192.0.2.7)", S.page_host_lost_html("tower.example", con, gone))

    def test_the_confirm_page_shows_it(self):
        """F17-4, over HTTP"""
        self.write(lambda c: c.setdefault("service", {}).update(allowed_hosts=["tower.example"]))
        with mock.patch.object(S, "page_host_lost_html", wraps=S.page_host_lost_html) as seen:
            code, body, _ = self.page({"section": "general", "allowed_hosts": ""})
        self.assertEqual(code, 200)
        self.assertTrue(seen.called)
        with mock.patch.object(S, "page_host_lost_html", lambda *a: "<section class=bad>LOST</section>"):
            self.assertIn("LOST", self.page({"section": "general", "allowed_hosts": ""})[1])

    def test_the_first_queue_rule_turns_bulk_remove_on(self):
        """F17-5"""
        said = "Remove the flagged downloads…: it comes with the first rule you save"
        self.write(lambda c: c.pop("queue_clean", None))
        rule = {"section": "integration", "block": "queue_clean", "strikes": "5"}
        self.assertIn(said, self.page(rule)[1])
        self.assertIn(said, self.page({"section": "writer_switch", "switch": "queue_clean.slow_blocklist",
                                       "enabled": "off"})[1])
        self.assertIsNotNone(self.svc.queue_bulk_off())
        self.write(lambda c: c.update(queue_clean={"strikes": 4}))
        body = self.page(rule)[1]
        self.assertIn("Strikes", body)
        self.assertNotIn(said, body)                          # one is saved already: nothing new comes with it

    def test_a_cron_line_that_never_comes(self):
        """F17-6"""
        never = "0 5 31 2 *"
        with self.assertRaises(S.ScheduleFieldError) as e:
            S.schedule_timing("audit", {"kind_audit": "cron", "cron_audit": never}, {"at": "04:00"})
        self.assertIn("never comes: none of its months has that day", str(e.exception))
        self.assertFalse(S.schedule_preview("audit", {"kind": "cron", "cron": never}, S.datetime.datetime(2026, 12, 1))["ok"])
        # one saved already stays as it is, and a day that does come is fine (29 February too)
        self.assertEqual(S.schedule_timing("audit", {"kind_audit": "cron", "cron_audit": never}, {"cron": never}),
                         {"cron": never})
        for ok in ("0 5 29 2 *", "0 5 31 * *", "0 5 31 2 1"):
            self.assertEqual(S.schedule_timing("audit", {"kind_audit": "cron", "cron_audit": ok}, {"at": "04:00"}),
                             {"cron": ok})
        with self.assertRaisesRegex(ValueError, "never comes"):
            S.mover_pause_mutation({"section": "mover_pause", "mp_schedule": never}, {})
        S.mover_pause_mutation({"section": "mover_pause", "mp_schedule": never, "mp_lead_minutes": "20"},
                               {"qbit_writes": {"mover_pause": {"schedule": never}}})

    def test_quiet_hours_that_are_never_quiet(self):
        """F17-6"""
        for v in ("22:00-22:00", "07:30-7:30"):
            with self.assertRaisesRegex(S.ScheduleFieldError, "start and end are the same"):
                S.sweep_pace_form({"sw_shown": "1", "sw_quiet": v}, {})
            with self.assertRaisesRegex(ValueError, "start and end are the same"):
                S.config_mutation({"section": "notify", "quiet_hours": v}, {})
            # saved already: the rest of the form still saves
            S.sweep_pace_form({"sw_shown": "1", "sw_quiet": v, "sw_batch": "4"}, {"sweep": {"quiet_hours": v}})
            S.config_mutation({"section": "notify", "quiet_hours": v, "digest_at": "09:00"},
                              {"notify": {"quiet_hours": v}})
        self.assertEqual(S.sweep_pace_form({"sw_shown": "1", "sw_quiet": "22:00-07:00"}, {}), {"quiet_hours": "22:00-07:00"})

    def test_the_default_is_named(self):
        """F17-7"""
        self.write(lambda c: (c.pop("leaving_soon", None), c.pop("sub_audit", None)))
        days = S.arrtool.LEAVING_SOON_DEFAULTS["grace_days"]
        words = S.config_change_words(self.svc.config_path, lambda c: c.update(leaving_soon={"grace_days": 1}))
        self.assertTrue(any(w.endswith(f"{days} (default) → 1") for w in words), words)
        words = S.config_change_words(self.svc.config_path, lambda c: c.update(sub_audit={"languages": ["French"]}))
        self.assertTrue(any(w.endswith("English (default) → French") for w in words), words)
        words = S.config_change_words(self.svc.config_path, lambda c: c.setdefault("sweep", {}).update(skip_recent_grab_days=6))
        self.assertTrue(any(w.endswith("not set (default) → 6") for w in words), words)      # none known: as before


class ConfigTabs(Base):
    def test_tabs_render_and_need_a_login(self):
        for tab in ("schedule", "notifications", "general"):
            body = self.req("GET", f"/settings?tab={tab}", self.ck)[1].decode()
            self.assertIn(f"href='/settings?tab={tab}' aria-current=page", body)
            self.assertNotIn("name=password", body)                  # login once: a confirm page instead
        self.assertIn("name='en_verify'", self.req("GET", "/settings?tab=schedule", self.ck)[1].decode())
        self.assertNotIn("<x>", S.render_settings([], "password", tab="<x>"))
        self.assertIn("Set a password first", S.render_config_tab("schedule", {}, None))

    def test_a_confirm_page_marks_its_own_tab(self):
        # V6: a Schedule save's confirm page marks Schedule in the sidebar, not Settings' first tab
        code, body, _ = self.save(self.schedule_form(at_verify="02:15"), confirmed=False)
        self.assertEqual(code, 200)
        body = body.decode()
        self.assertIn("href='/settings?tab=schedule' aria-current=page", body)
        self.assertNotIn("href='/settings?tab=libraries' aria-current=page", body)

    def test_schedule_saves_backs_up_and_reloads(self):
        before = self.file()
        code, _, h = self.save(self.schedule_form(at_verify="02:15", en_sweep=None, **{"en_hdr-audit": None}))
        self.assertEqual(code, 303)
        self.assertIn("tab=schedule&msg=", h["Location"])
        jobs = self.file()["service"]["jobs"]
        self.assertEqual(jobs["verify"], {"at": "02:15"})
        self.assertEqual(jobs["hdr-audit"], {"enabled": False})
        self.assertNotIn("sweep", jobs)                               # back to the default (off)
        self.assertEqual(self.svc.svc["jobs"]["verify"]["at"], "02:15")    # picked up at once
        bk = self.svc.config_backups()
        self.assertEqual(len(bk), 1)
        with open(os.path.join(self.svc.state_dir, "config-backups", bk[0])) as fh:
            self.assertEqual(json.load(fh), before)
        logs = _testenv.read(os.path.join(self.svc.state_dir, "logs", "service.log"))
        self.assertIn("config saved from Settings: schedule", logs)
        self.assertNotIn(TS.PW, logs)

    def test_unconfirmed_save_changes_nothing(self):
        before = self.file()
        code, body, _ = self.save(self.schedule_form(at_verify="01:00"), confirmed=False)
        self.assertEqual(code, 200)
        self.assertIn("Save the schedule?", body.decode())
        self.assertIn("name=confirmed value=1", body.decode())
        self.assertEqual(self.req("POST", "/settings/config", self.origin | self.ck,
                                  self.schedule_form(at_verify="01:00"))[0], 400)       # the API needs confirmed=1
        self.assertEqual(self.file(), before)
        self.assertEqual(self.svc.config_backups(), [])
        # cross-site and bearer-only requests are refused before the form is read
        self.assertEqual(self.req("POST", "/settings/config", {}, {"section": "schedule"})[0], 403)

    def test_bad_values_are_refused(self):
        before = self.file()
        for over in ({"at_verify": "25:00"}, {"kind_drift": "every", "every_drift": "0"},
                     {"wd_audit": "someday"}):
            code, _, h = self.save(self.schedule_form(**over))
            self.assertIn("error=", h["Location"], over)
        self.assertEqual(self.file(), before)

    def test_staged_change_blocks_a_save(self):
        with mock.patch.object(self.svc, "pending_edits", return_value=[{"kind": "move"}]):
            code, _, h = self.save(self.schedule_form(at_verify="01:00"))
        self.assertIn("error=", h["Location"])
        self.assertEqual(self.svc.config_backups(), [])

    def test_a_config_that_would_not_load_is_not_written(self):
        before = self.file()
        with mock.patch.object(S.arrtool, "Model", side_effect=S.arrtool.Abort("broken")):
            code, _, h = self.save(self.schedule_form(at_verify="01:00"))
        self.assertIn("error=", h["Location"])
        self.assertEqual(self.file(), before)
        self.assertFalse(os.path.exists(os.path.join(self.svc.state_dir, ".config-check.json")))

    def test_notifications_add_test_remove(self):
        code, _, h = self.save({"section": "notify_add", "type": "discord", "url_env": "DISCORD_HOOK",
                                "min_level": "high"})
        self.assertIn("msg=", h["Location"])
        ts = self.file()["notify"]["targets"]
        self.assertEqual(ts, [{"type": "discord", "url_env": "DISCORD_HOOK", "min_level": "high"}])
        # its URL variable gets a row under Keys; no URL is ever written to the config
        self.assertIn("DISCORD_HOOK", [r["env"] for r in self.svc.key_rows()])
        code, _, h = self.req("POST", "/settings/notify-test", self.html(self.ck), {"index": "0"})
        self.assertIn("error=", h["Location"])                          # no URL yet
        self.svc.save_key("DISCORD_HOOK", "https://discord.example/api/webhooks/1/abcdefgh")
        sent = []
        with mock.patch.object(S, "notify_open", lambda req, timeout=0: sent.append(req.full_url)):
            code, _, h = self.req("POST", "/settings/notify-test", self.html(self.ck), {"index": "0"})
        self.assertIn("msg=", h["Location"])
        self.assertEqual(sent, ["https://discord.example/api/webhooks/1/abcdefgh"])
        for bad in ({"type": "sms", "url_env": "X_URL"}, {"type": "ntfy", "url_env": "PATH"},
                    {"type": "ntfy", "url_env": "lower"}):
            code, _, h = self.save(dict(bad, section="notify_add", min_level="low"))
            self.assertIn("error=", h["Location"], bad)
        self.save({"section": "notify_remove", "index": "0"})
        self.assertEqual(self.file()["notify"]["targets"], [])

    def test_notify_save_writes_only_changed_fields(self):
        before = json.dumps(self.file(), sort_keys=True)
        code, _, h = self.save({"section": "notify", "base_url": "", "digest_at": "08:00", "quiet_hours": ""})
        self.assertEqual(json.dumps(self.file(), sort_keys=True), before)      # untouched save: no key written
        self.assertNotIn("quiet_hours", self.file().get("notify", {}))
        self.assertNotIn("digest_at", self.file().get("notify", {}))
        self.save({"section": "notify", "base_url": "", "digest_at": "07:30", "quiet_hours": ""})
        n = self.file()["notify"]
        self.assertEqual(n["digest_at"], "07:30")
        self.assertNotIn("base_url", n)
        self.assertNotIn("quiet_hours", n)
        # a changed field is written, an unchanged one stays as it was written (even next to a changed one)
        self.save({"section": "notify", "base_url": "http://10.0.0.5:8484", "digest_at": "07:30", "quiet_hours": ""})
        n = self.file()["notify"]
        self.assertEqual((n["base_url"], n["digest_at"]), ("http://10.0.0.5:8484", "07:30"))
        self.assertNotIn("quiet_hours", n)
        # clearing a stored value still works
        self.save({"section": "notify", "base_url": "", "digest_at": "07:30", "quiet_hours": ""})
        self.assertEqual(self.file()["notify"]["base_url"], "")

    def test_notify_and_general(self):
        code, _, h = self.save({"section": "notify", "base_url": "http://10.0.0.5:8484", "digest_at": "07:30",
                                "quiet_hours": "22:00-07:00"})
        n = self.file()["notify"]
        self.assertEqual((n["base_url"], n["digest_at"], n["quiet_hours"]),
                         ("http://10.0.0.5:8484", "07:30", "22:00-07:00"))
        for bad in ({"base_url": "javascript:alert(1)"}, {"quiet_hours": "late"}):
            code, _, h = self.save(dict({"section": "notify"}, **bad))
            self.assertIn("error=", h["Location"], bad)
        code, _, h = self.save({"section": "general", "allowed_hosts": "arr.example.com\nOther.Example.org."})
        self.assertIn("msg=", h["Location"])
        self.assertEqual(self.file()["service"]["allowed_hosts"], ["arr.example.com", "other.example.org"])
        self.assertIn("arr.example.com", self.svc.allowed_hosts)
        code, _, h = self.save({"section": "general", "allowed_hosts": "bad host!"})
        self.assertIn("error=", h["Location"])


class Setup(Base):
    def test_setup_page_steps_and_buttons(self):
        st = self.svc.status()
        self.assertEqual(st["checklist"][0][:2], ["page password", True])
        html = S.render_setup(st)
        self.assertIn("Tell it about your libraries", html)
        self.assertIn("name='back' value='/setup'", S.setup_action("first audit done", st))  # Run now comes back here
        self.assertIn("<span class=mut>after the next step</span>", html)            # only the next step has a button
        status = S.render(st)
        if not all(x[1] for x in st["checklist"]):
            self.assertIn("href='/setup'", status)
        self.assertEqual(self.req("GET", "/setup", self.ck)[0], 200)
        self.assertEqual(self.req("GET", "/setup")[0], 401)                 # every page needs the login

    def verified(self):
        with open(os.path.join(self.svc.state_dir, "verified.json"), "w") as fh:
            json.dump({"at": "2026-12-09T03:30:00"}, fh)

    def search_off(self):
        self.save(self.schedule_form(en_sweep=None))           # the test config starts with the search on
        self.assertFalse(S.service_config(self.file())["jobs"]["sweep"].get("enabled"))

    def test_sweep_on_and_finish_setup(self):
        self.search_off()
        code, body, h = self.save({"section": "sweep_on"})                  # before the config check passes: refused
        self.assertIn("error=", h.get("Location", ""))
        self.assertFalse(((self.file().get("service") or {}).get("jobs") or {}).get("sweep", {}).get("enabled"))
        self.verified()
        code, body, _ = self.save({"section": "sweep_on"}, confirmed=False)   # Setup's Turn on: the red confirm
        page = body.decode()
        self.assertIn("class='dlg dlg-bad'", page)
        self.assertIn(S.SCHEDULE_UNDERSTOOD, page)
        self.assertNotIn("No arr is changed", page)
        code, body, h = self.save({"section": "sweep_on"})                  # no tick: refused, nothing written
        self.assertIn("error=", h.get("Location", ""))
        self.assertFalse(((self.file().get("service") or {}).get("jobs") or {}).get("sweep", {}).get("enabled"))
        self.save({"section": "sweep_on", "understood": "1"})
        self.assertTrue(self.file()["service"]["jobs"]["sweep"]["enabled"])
        self.assertEqual(S.sweep_on_turning_on(self.file()), [])            # already on: nothing to confirm
        c = self.file()
        c["_seeded_by"] = "first start"
        with open(self.svc.config_path, "w") as fh:
            json.dump(c, fh)
        self.save({"section": "start_jobs"})                          # the Libraries banner's Start the jobs
        self.assertNotIn("_seeded_by", self.file())
        code, body, h = self.save({"section": "start_jobs"})            # twice: refused, nothing to start
        self.assertIn("error=", h.get("Location", ""))

    def test_schedule_turning_on_a_writer_needs_the_danger_tick(self):
        form = self.schedule_form(**{"en_repair-imports": "on", "qc_apply": "on"})
        code, body, _ = self.save(form, confirmed=False)                     # the confirm page: red, names both
        page = body.decode()
        self.assertIn("class='dlg dlg-bad'", page)
        self.assertIn("Turn on jobs that change things?", page)
        self.assertIn("Queue cleaning: remove downloads", page)
        self.assertIn("name=understood", page)
        self.assertNotIn("No arr is changed", page)
        code, _, h = self.save(form)                                         # confirmed without the tick: refused
        self.assertIn("error=", h.get("Location", ""))
        jobs = (self.file().get("service") or {}).get("jobs") or {}
        self.assertNotEqual((jobs.get("repair-imports") or {}).get("enabled"), True)
        self.assertNotEqual((jobs.get("queue-clean") or {}).get("apply"), True)
        self.save(dict(form, understood="1"))                                 # with the tick: saved
        jobs = self.file()["service"]["jobs"]
        self.assertTrue(jobs["repair-imports"]["enabled"])
        self.assertTrue(jobs["queue-clean"]["apply"])
        off = self.schedule_form(**{"en_repair-imports": None, "qc_apply": None})
        page = self.save(off, confirmed=False)[1].decode()                   # turning off: an ordinary save
        self.assertNotIn("class='dlg dlg-bad'", page)
        self.save(off)
        self.assertNotEqual(self.file()["service"]["jobs"].get("repair-imports", {}).get("enabled"), True)

    def test_start_the_jobs_confirm_names_what_it_removes(self):
        # one _flat_config for every diff: a "_" key counts, so this confirm never says "Nothing changes"
        d = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, d, True)
        path = os.path.join(d, "instances.json")
        cfg = {"instances": {}, "_seeded_by": "first start"}
        with open(path, "w") as fh:
            json.dump(cfg, fh)
        mut, _ = S.config_mutation({"section": "start_jobs"}, cfg)
        lines = S.config_change_lines(path, mut)
        self.assertEqual(len(lines), 1, lines)
        self.assertTrue(lines[0].startswith("_seeded_by: "), lines)
        self.assertTrue(lines[0].endswith("→ (not set)"), lines)
        self.assertEqual(S.wizard_diff(cfg, {"instances": {}})[0]["key"], "_seeded_by")
        self.assertEqual(S.config_change_lines(path, lambda c: c.update(notify={})), ["notify: (not set) → {}"])

    def test_turning_on_a_job_whose_apply_is_already_true_is_a_writer(self):
        """qbit-tag / qbit-signals / qbit-category (and queue-clean) with apply true in the file start writing
        the moment they are ticked on: the same danger confirm as the other writers, and Roll back… flags it too"""
        for n in ("qbit-tag", "qbit-signals", "qbit-category"):
            cfg = {"service": {"jobs": {n: {"enabled": False, "apply": True}}}}
            self.assertEqual([k for k, _ in S.schedule_turning_on({f"en_{n}": "on"}, cfg)], [n])
            self.assertIn(n, S.SCHEDULE_WRITER_DOES)
            self.assertEqual(S.schedule_turning_on({f"en_{n}": "on"},
                                                   {"service": {"jobs": {n: {"enabled": False}}}}), [])   # report only
            self.assertEqual(S.schedule_turning_on({f"en_{n}": "on"},
                                                   {"service": {"jobs": {n: {"enabled": True, "apply": True}}}}), [])
            old, new = cfg, {"service": {"jobs": {n: {"enabled": True, "apply": True}}}}
            self.assertEqual([k for k, _, _ in S.writers_turned_on(old, new)], [n])
        qc = {"service": {"jobs": {"queue-clean": {"enabled": False, "apply": True}}}}
        self.assertEqual([k for k, _ in S.schedule_turning_on({"en_queue-clean": "on", "qc_apply": "on"}, qc)],
                         ["queue-clean"])
        self.assertEqual([k for k, _ in S.schedule_turning_on({"en_queue-clean": "on", "qc_apply": "on"},
                         {"service": {"jobs": {"queue-clean": {"enabled": False}}}})], ["qc_apply"])   # once
        self.assertEqual(S.schedule_turning_on({"en_queue-clean": "on"}, qc), [])     # its apply ticked off here
        # through the page: the red confirm, and no save without the tick
        with open(self.svc.config_path) as fh:
            c = json.load(fh)
        c.setdefault("service", {}).setdefault("jobs", {})["qbit-category"] = {"enabled": False, "apply": True,
                                                                                "every_hours": 1}
        with open(self.svc.config_path, "w") as fh:
            json.dump(c, fh)
        self.svc.cfg = c
        form = self.schedule_form(**{"en_qbit-category": "on"})
        page = self.save(form, confirmed=False)[1].decode()
        self.assertIn("class='dlg dlg-bad'", page)
        self.assertIn("changes finished torrents&#x27; categories", page)
        self.assertIn("error=", self.save(form)[2].get("Location", ""))
        self.assertIsNot((self.file()["service"]["jobs"]["qbit-category"]).get("enabled"), True)

    def test_remove_from_client_is_a_writer_switch(self):
        """not a card field any more: its own switch, whose words say the torrent's files are deleted"""
        self.assertNotIn("remove_from_client", [k for k, *_ in S.INTEGRATION_EDITORS["queue_clean"][1]])
        self.assertIn(("queue_clean", "remove_from_client"), S.WRITER_SWITCH_KEYS)
        on = S.writer_switch_confirm_text("queue_clean.remove_from_client", "on", {})
        self.assertIn("deletes its downloaded files", on)
        self.assertIn("Usenet data is never deleted", on)
        self.assertIn("cross-seed", on)
        with self.assertRaises(ValueError):
            S.writer_switch_mutation({"switch": "queue_clean.nope", "enabled": "on"}, {})

    def test_a_schedule_save_keeps_a_jobs_apply_it_does_not_show(self):
        # qbit-tag's apply has no Schedule field: an unrelated save must leave the owner's approval as it is
        cfg = {"service": {"jobs": {"qbit-tag": {"enabled": True, "apply": True, "every_hours": 6}}}}
        mut, _ = S.config_mutation({"section": "schedule", "en_qbit-tag": "on", "kind_qbit-tag": "every",
                                    "every_qbit-tag": "3"}, cfg)
        c = copy.deepcopy(cfg)
        mut(c)
        self.assertEqual(c["service"]["jobs"]["qbit-tag"], {"enabled": True, "apply": True, "every_hours": 3.0})
        off = copy.deepcopy(cfg)                      # and it never sets one that wasn't there
        off["service"]["jobs"]["qbit-tag"].pop("apply")
        mut, _ = S.config_mutation({"section": "schedule", "en_qbit-tag": "on"}, off)
        mut(off)
        self.assertNotIn("apply", off["service"]["jobs"].get("qbit-tag") or {})
        qc = {"service": {"jobs": {"queue-clean": {"apply": True}}}}  # queue-clean's apply is the form's tick
        mut, _ = S.config_mutation({"section": "schedule"}, qc)
        mut(qc)
        self.assertNotIn("apply", (qc["service"].get("jobs") or {}).get("queue-clean") or {})

    def test_schedule_turns_the_search_on_only_after_the_config_check(self):
        self.search_off()
        page = self.req("GET", "/settings?tab=schedule", self.ck)[1].decode()
        self.assertIn("name='en_sweep' disabled", page)
        self.assertIn("Setup&#x27;s last step turns it on, once the plan is applied", page)
        code, _, h = self.save(dict(self.schedule_form(en_sweep="on"), understood="1"))
        self.assertIn("error=", h.get("Location", ""))
        self.verified()
        self.assertNotIn("name='en_sweep' disabled", self.req("GET", "/settings?tab=schedule", self.ck)[1].decode())
        self.save(dict(self.schedule_form(en_sweep="on"), understood="1"))
        self.assertTrue(self.file()["service"]["jobs"]["sweep"]["enabled"])

    def test_the_turn_on_confirm_warns_while_the_naming_or_x264_step_is_open(self):
        # Settings → Schedule says Setup's warning on the confirm (a warning only: the save still goes through)
        self.search_off()
        self.verified()
        form = self.schedule_form(en_sweep="on")

        def confirm(steps):
            cl = [["VERIFY PASSED", True, ""]] + [[k, ok, ""] for k, ok in steps] + [["sweep enabled", False, ""]]
            with mock.patch.object(self.svc, "status", return_value={"checklist": cl}):
                return self.save(form, confirmed=False)[1].decode()
        body = confirm([("naming fixed", False), ("x264 text required", False)])
        self.assertIn("class='dlg dlg-bad'", body)
        self.assertIn("Turning the upgrade search on before the naming and x264 steps are done", body)
        body = confirm([("naming fixed", True), ("x264 text required", False)])
        self.assertIn("before the x264 step is done", body)
        body = confirm([("naming fixed", True), ("x264 text required", True)])
        self.assertNotIn("Turning the upgrade search on before", body)
        # the gate is unchanged: the config check, nothing else, decides whether the save goes through
        with mock.patch.object(self.svc, "status", return_value={"checklist": [["naming fixed", False, ""]]}):
            self.save(dict(form, understood="1"))
        self.assertTrue(self.file()["service"]["jobs"]["sweep"]["enabled"])
        self.search_off()
        os.remove(os.path.join(self.svc.state_dir, "verified.json"))
        _, _, h = self.save(dict(form, understood="1"))
        self.assertIn("error=", h.get("Location", ""))                     # verify_ok still holds it off
        self.assertFalse(S.service_config(self.file())["jobs"]["sweep"].get("enabled"))

    def test_the_save_confirm_lists_what_changes(self):
        body = self.save(self.schedule_form(at_verify="01:23"), confirmed=False)[1].decode()
        self.assertIn("What changes:", body)
        self.assertIn("01:23", body)
        body = self.save(self.schedule_form(), confirmed=False)[1].decode()
        self.assertIn("<h2 class=dlg-h id=dlg-h>Nothing to save</h2>", body)                # K1: said, info tone
        self.assertIn("class='dlg dlg-info'", body)
        self.assertNotIn("Save the schedule?", body)
        self.assertNotIn("<button", body[body.index("<div class=dlg-f>"):])          # nothing to save: no button
        self.assertIn(">Back to Settings → Schedule</a>", body)
        self.assertNotIn("What happens:", body)                                   # and no "This saves …"

    def test_a_save_with_no_edits_is_a_note_not_an_error(self):
        # K1: a card saved as it stands comes back to its card with a blue note, never the red box
        c = self.file()
        c["tautulli"] = {"url": "http://t:8181", "api_key_env": "TAUTULLI_API_KEY", "days": 30}
        with open(self.svc.config_path, "w") as fh:
            json.dump(c, fh)
        self.svc.cfg = c
        _, _, h = self.save({"section": "integration", "block": "tautulli", "days": "30"}, confirmed=False)
        loc = h.get("Location", "")
        self.assertIn("note=", loc)
        self.assertNotIn("error=", loc)
        self.assertIn("open=tautulli", loc)                 # its card stays open
        self.assertTrue(loc.endswith("#msg"), loc)          # and the browser lands on the note, in view (K1)
        body = self.req("GET", loc.partition("#")[0], self.ck)[1].decode()
        self.assertIn("<section class=note id=msg role=status tabindex=-1>" + S.FLASH_CLOSE + "<p>"
                      + S._e(S.NOTHING_TO_SAVE_WORDS), body)

    def test_libraries_save_with_no_edits_is_the_same_note(self):
        # K1b: the Libraries Save with no edits answers as a card Save does, not with a page headed Confirm
        code, _, h = self.save({"section": "general", "tab": "libraries"}, confirmed=False)
        loc = h.get("Location", "")
        self.assertEqual(code, 303, loc)
        self.assertTrue(loc.startswith("/settings?tab=libraries&note="), loc)
        self.assertTrue(loc.endswith("#msg"), loc)

    def test_a_refusal_shows_one_alert(self):
        self.search_off()
        _, _, h = self.save(dict(self.schedule_form(en_sweep="on"), understood="1"))
        loc = h.get("Location", "")
        self.assertIn("error=", loc)
        body = self.req("GET", loc, self.html(self.ck))[1].decode()
        self.assertEqual(body.count("role=alert"), 1, loc)

    def test_a_browser_gets_framed_error_pages_and_an_api_caller_plain_text(self):
        code, body, h = self.req("GET", "/no-such-page", self.html(self.ck))
        self.assertEqual(code, 404)
        self.assertIn("text/html", h.get("Content-Type", ""))
        self.assertEqual(body.decode().count("role=alert"), 1)
        self.assertIn(">Back</a>", body.decode())
        code, body, h = self.req("GET", "/no-such-page", self.ck)
        self.assertEqual(code, 404)
        self.assertIn("text/plain", h.get("Content-Type", ""))

    def test_modes_only_protect_or_a_ladder(self):
        cfg = {"ladders": {"standard": []}, "instances": {"radarr": {"mode": "protect"}, "kids": {"mode": "ladder"}}}
        mut, _ = S.config_mutation({"section": "general", "mode_radarr": "tiered:standard"}, cfg)
        mut(cfg)
        self.assertEqual(cfg["instances"]["radarr"], {"mode": "tiered", "ladder": "standard"})
        for bad in ({"mode_radarr": "tiered:nope"}, {"mode_radarr": "ladder"}, {"mode_kids": "protect"}):
            with self.assertRaises(ValueError):
                S.config_mutation(dict(bad, section="general"), cfg)
        with self.assertRaises(ValueError):            # Language guards only builds its guards from a ladder
            S.config_mutation({"section": "general", "mode_radarr": "addon"}, {"ladders": {"_comment": []},
                                                                              "instances": {"radarr": {"mode": "protect"}}})
        mut, _ = S.config_mutation({"section": "general", "mode_radarr": "protect"}, cfg)
        mut(cfg)
        self.assertEqual(cfg["instances"]["radarr"], {"mode": "protect"})


class Routes(Base):
    def test_find_history_and_sorted_fix_answer(self):
        for path in ("/find", "/find?q=Matrix", "/activity", "/activity?kind=config&page=9", "/fix?area=storage&sort=what&page=2",
                     "/setup", "/system/logs?job=../../etc/passwd"):
            code, body, _ = self.req("GET", path, self.ck)
            self.assertEqual(code, 200, path)
            self.assertNotIn(b"Traceback", body)
        self.assertNotIn(b"passwd", self.req("GET", "/system/logs?job=../../etc/passwd", self.ck)[1].split(b"<footer>")[0]
                         .split(b"</nav>")[1])


class Mutations(unittest.TestCase):
    def test_instance_address_needs_http(self):
        cfg = {"connection": {"method": "static"}, "instances": {"radarr": {"url": "http://r:7878"}}}
        with self.assertRaises(ValueError):
            S.config_mutation({"section": "general", "url_radarr": "ftp://x"}, cfg)
        with self.assertRaises(ValueError):
            S.config_mutation({"section": "general", "url_radarr": "http://user:pw@r:7878"}, cfg)
        mut, _ = S.config_mutation({"section": "general", "url_radarr": "http://r2:7878/"}, cfg)
        mut(cfg)
        self.assertEqual(cfg["instances"]["radarr"]["url"], "http://r2:7878")
        cfg = {"connection": {"method": "local"}, "instances": {"sonarr": {"app": "sonarr"}}}
        mut, _ = S.config_mutation({"section": "general", "url_sonarr": "http://s:8995"}, cfg)
        mut(cfg)
        self.assertEqual(cfg["instances"]["sonarr"]["discovery_url"], "http://s:8995")
        mut, _ = S.config_mutation({"section": "general", "url_sonarr": ""}, cfg)
        mut(cfg)
        self.assertNotIn("discovery_url", cfg["instances"]["sonarr"])

    def test_the_digests_time_without_its_colon(self):
        """1.2.10 (X5-1)"""
        for saved, typed, want in (("08:00", "0800", "08:00"), ("08:00", "0900", "09:00"), ("08:00", "930", "09:30")):
            cfg = {"notify": {"digest_at": saved}}
            S.config_mutation({"section": "notify", "digest_at": typed}, cfg)[0](cfg)
            self.assertEqual(cfg["notify"], {"digest_at": want})
        for bad in ("2400", "100", "230", "033", "999"):       # 100: 1:00, or a 10:0_ cut short
            with self.assertRaises(ValueError, msg=bad):
                S.config_mutation({"section": "notify", "digest_at": bad}, {})
            self.assertIsNone(re.fullmatch(S.HHMM_TYPED, bad))

    def test_unknown_form(self):
        with self.assertRaises(ValueError):
            S.config_mutation({"section": "x"}, {})


class ScheduleSave(Base):
    """1.0.4 4.F3: the Schedule danger confirm gets the save's real changes from the handler"""
    def test_a_writer_and_a_read_only_job_in_one_save_are_both_listed(self):
        ro = "hygiene-audit"
        form = self.schedule_form(**{"en_repair-imports": "on", f"en_{ro}": "on"})
        page = self.save(form, confirmed=False)[1].decode()
        self.assertIn("Turn on jobs that change things?", page)
        self.assertIn("Everything this save changes:", page)
        flat = S.html.unescape(page)
        self.assertIn(f"{S.job_label('repair-imports')[0]}: on: off → on", flat)
        self.assertIn(f"{S.job_label(ro)[0]}: on: off → on", flat)            # the read-only job beside the writer
        self.assertIn(f"<code>service.jobs.{ro}.enabled", page)                # the raw keys in Details
        self.assertIn("Everything not listed stays as it is.", page)


if __name__ == "__main__":
    unittest.main()
