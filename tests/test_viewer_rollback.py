"""Ops extras: the read-only viewer login, config backup diff and Roll back…, the notification
delivery log and per-alert mutes, and the published JSON schemas. Offline: a real page server on
127.0.0.1 (tests/test_decisions.py HttpBase), fake pushes. Run: python3 -m unittest discover -s tests -v"""
import io, json, os, stat, subprocess, sys, unittest, urllib.error, zipfile
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)
sys.path.insert(0, ROOT)
import _testenv  # noqa: E402,F401  each test starts clean (tests/_testenv.py)
import arrtool as T  # noqa: E402
import service as S  # noqa: E402
import test_settings as TS  # noqa: E402

VPW = "viewer only password 1"


class Base(TS.D.HttpBase):
    html, set_password = TS.Page.html, TS.Page.set_password

    def go(self, token=None, **service):
        self.start(token, **service)
        self.addCleanup(lambda: setattr(S, "PAGE_AUTH_FN", lambda: None))
        p = mock.patch.object(S.Handler, "_slow_wrong", staticmethod(lambda *a: None))
        p.start()
        self.addCleanup(p.stop)

    def secrets_text(self):
        with open(self.svc.secrets_path) as fh:
            return fh.read()

    def sure(self, ck, form):
        """the confirm page's own form for a viewer action (1.1.0: with the page's single-use token)"""
        tok = _testenv.ctok(self.req("POST", S.VIEWER_POST, self.html(ck),
                                     {k: v for k, v in form.items() if k not in ("confirmed", "new", "again")})[1])
        return self.req("POST", S.VIEWER_POST, self.html(ck), dict(form, confirmed="1", ctok=tok))

    def make_token(self, ck, act="token-create"):
        code, body, _ = self.req("POST", S.VIEWER_POST, self.html(ck), {"action": act})
        self.assertEqual(code, 200)
        self.assertIn("name=confirmed value=1", body.decode())          # the confirm page first
        code, body, _ = self.req("POST", S.VIEWER_POST, self.html(ck), {"action": act, "confirmed": "1",
                                                                        "ctok": _testenv.ctok(body)})
        self.assertEqual(code, 200)
        page = body.decode()
        self.assertIn("it is not shown again", page)
        return page.split("<code class=cmd>")[1].split("</code>")[0]

    def viewer_login(self, ck, pw=VPW):
        code, body, _ = self.req("POST", S.VIEWER_POST, self.html(ck), {"action": "password-set"})
        self.assertEqual(code, 200)
        self.assertIn("type=password name=new", body.decode())        # typed on the confirm page itself
        code, _, h = self.req("POST", S.VIEWER_POST, self.html(ck), {"action": "password-set", "confirmed": "1",
                                                                       "new": pw, "again": pw,
                                                                       "ctok": _testenv.ctok(body)})
        self.assertEqual(code, 303)
        self.assertIn("msg=", h["Location"])
        code, _, h = self.req("POST", "/login", self.html(), {"token": pw})
        self.assertEqual(code, 303)
        return {"Cookie": h["Set-Cookie"].split(";")[0]}


# ---------------------------------------------------------------- the read-only viewer
class Viewer(Base):
    def test_token_reads_every_api_and_writes_nothing(self):
        self.go(token_for="all")
        ck = self.set_password()
        tok = self.make_token(ck)
        sec = self.secrets_text()
        self.assertNotIn(tok, sec)                                         # only its hash
        self.assertIn(S.Service._viewer_hash(tok), sec)
        self.assertEqual(stat.S_IMODE(os.stat(self.svc.secrets_path).st_mode), 0o600)
        bearer = {"Authorization": f"Bearer {tok}"}
        self.assertEqual(self.req("GET", "/api/status")[0], 401)           # token_for all: a login is needed
        for p in ("/api/status", "/api/summary", "/metrics", "/healthz", "/api/fix"):
            self.assertEqual(self.req("GET", p, bearer)[0], 200, p)
        self.assertEqual(self.req("GET", "/api/status", {"X-Optimizearr-Token": tok})[0], 200)
        self.assertEqual(self.req("GET", "/api/status", {"Authorization": "Bearer wrong-token"})[0], 401)
        # every POST is refused, same origin or not
        for p, f in (("/jobs/run", {"job": "audit"}), ("/api/stop-sweep", {}), (S.ACT_POST, {"do": "search"}),
                     (S.CONFIG_POST, {"section": "general"}), (S.VIEWER_POST, {"action": "token-rotate"}),
                     ("/settings/key", {"env": "X", "value": "y"}), (S.MUTE_POST, {"action": "mute"})):
            self.assertEqual(self.req("POST", p, dict(self.origin, **bearer), f)[0], 403, p)
            self.assertEqual(self.req("POST", p, bearer, f)[0], 403, p)
        self.assertEqual(self.req("GET", "/settings", dict(bearer, Accept="text/html"))[0], 403)
        with open(os.path.join(self.svc.state_dir, "logs", "service.log")) as fh:
            logs = fh.read()
        self.assertIn("viewer token was created", logs)
        self.assertNotIn(tok, logs)
        self.assertNotIn(tok, json.dumps(self.svc.status()))
        # rotate: the old one stops at once
        new = self.make_token(ck, "token-rotate")
        self.assertNotEqual(new, tok)
        self.assertEqual(self.req("GET", "/api/status", bearer)[0], 401)
        self.assertEqual(self.req("GET", "/api/status", {"Authorization": f"Bearer {new}"})[0], 200)
        # remove: confirm first
        self.assertEqual(self.req("POST", S.VIEWER_POST, self.html(ck), {"action": "token-remove"})[0], 200)
        self.assertEqual(self.req("GET", "/api/status", {"Authorization": f"Bearer {new}"})[0], 200)
        self.assertEqual(self.sure(ck, {"action": "token-remove"})[0], 303)
        self.assertEqual(self.req("GET", "/api/status", {"Authorization": f"Bearer {new}"})[0], 401)

    def test_viewer_pages_have_no_write_forms(self):
        self.go()
        ck = self.set_password()
        tok = self.make_token(ck)
        for p in ("/", "/fix", "/system/tasks", "/queue", "/leaving-soon"):
            body = self.req("GET", p, {"Accept": "text/html", "Authorization": f"Bearer {tok}"})[1].decode()
            self.assertIn("Viewer login", body, p)
            posts = [x for x in body.split("<form")[1:] if "method=post" in x.split(">")[0]]
            # Log out, and the header's theme switch and Full width (the viewer's own cookies: the owner's answer of
            # 2026-12-18; Full width a form since the 1.1.0 review, A7)
            self.assertEqual([x for x in posts if "action='/logout'" not in x.split(">")[0]
                              and f"action='{S.THEME_POST}'" not in x.split(">")[0]
                              and f"action='{S.WIDTH_POST}'" not in x.split(">")[0]], [], p)
            self.assertIn("action='/find'", body)                           # GET forms stay
        owner = self.req("GET", "/system/tasks", self.html(ck))[1].decode()
        self.assertIn("action='/jobs/run'", owner)
        self.assertNotIn("Viewer login.", owner)

    def test_viewer_html_strips_post_forms_and_bound_inputs(self):
        html = ("<div class=content><form method=get action='/find'><input name=q></form>"
                "<form class=inline method=post action='/act'><input type=hidden name=do value=x><button>Go</button>"
                "</form><input type=checkbox form=lsdel name=sel value=1><form id=lsdel class='bulk inline' "
                "method=post action='/leaving-soon/delete'><button>Delete</button></form></div>")
        out = S.viewer_html(html + S.theme_switch_html("dark", "/"))
        self.assertIn("action='/find'", out)
        self.assertIn(S.theme_switch_html("dark", "/"), out)                # its own cookie only
        for gone in ("action='/act'", "form=lsdel", "/leaving-soon/delete"):
            self.assertNotIn(gone, out)
        self.assertIn("Viewer login", out)

    def test_viewer_password_login(self):
        self.go()
        ck = self.set_password()
        vck = self.viewer_login(ck)
        self.assertNotIn(VPW, self.secrets_text())
        self.assertNotEqual(vck, ck)
        body = self.req("GET", "/", dict(vck, Accept="text/html"))[1].decode()
        self.assertIn("Viewer login", body)
        self.assertEqual(self.req("GET", "/settings", dict(vck, Accept="text/html"))[0], 403)
        self.assertEqual(self.req("POST", "/jobs/run", self.html(vck), {"job": "audit"})[0], 403)
        self.assertEqual(self.req("POST", S.CONFIG_POST, self.html(vck), {"section": "general"})[0], 403)
        # the owner's password still logs in as the owner
        code, _, h = self.req("POST", "/login", self.html(), {"token": TS.PW})
        own = {"Cookie": h["Set-Cookie"].split(";")[0]}
        self.assertEqual(self.req("GET", "/settings", dict(own, Accept="text/html"))[0], 200)
        # a viewer's Log out clears its own cookie only: the owner stays logged in
        code, _, h = self.req("POST", "/logout", self.html(vck))
        self.assertEqual(code, 303)
        self.assertIn("Max-Age=0", h["Set-Cookie"])
        self.assertEqual(self.req("GET", "/settings", dict(own, Accept="text/html"))[0], 200)
        # the owner's password can't be the viewer's; a new viewer password ends viewer sessions
        code, _, h = self.sure(ck, {"action": "password-set", "new": TS.PW, "again": TS.PW})
        self.assertIn("error=", h["Location"])
        self.viewer_login(ck, "another viewer pass")
        self.assertNotIn("Viewer login", self.req("GET", "/", dict(vck, Accept="text/html"))[1].decode())
        self.assertEqual(self.sure(ck, {"action": "password-remove"})[0], 303)
        code, body, _ = self.req("POST", "/login", self.html(), {"token": "another viewer pass"})
        self.assertEqual(code, 401)

    def test_viewer_needs_the_owner_login_same_origin_and_a_password(self):
        self.go()
        self.assertIn("Set a password first", self.req("GET", "/settings")[1].decode())
        code, _, h = self.req("POST", S.VIEWER_POST, self.html(), {"action": "token-create", "confirmed": "1"})
        self.assertIn("error=", h["Location"])
        self.assertFalse(self.svc.viewer_state()["token"])
        ck = self.set_password()
        self.assertEqual(self.req("POST", S.VIEWER_POST, dict(ck, Accept="text/html"),
                                  {"action": "token-create", "confirmed": "1"})[0], 403)     # no Origin
        self.assertEqual(self.req("POST", S.VIEWER_POST, self.html(), {"action": "token-create",
                                                                       "confirmed": "1"})[0], 303)  # no login
        self.assertFalse(self.svc.viewer_state()["token"])
        self.assertEqual(self.req("POST", S.VIEWER_POST, self.origin | ck, {"action": "token-create"})[0], 400)
        settings = self.req("GET", "/settings?tab=login", self.html(ck))[1].decode()
        self.assertIn("Viewer login", settings)
        self.assertIn("Make a token…", settings)

    def test_owner_token_page_and_bearer_cannot_manage_the_viewer(self):
        self.go(TS.D.TOKEN)
        own = {"Authorization": f"Bearer {TS.D.TOKEN}"}
        # a bearer POST without Origin (a script) is refused here: these are the owner's browser's buttons
        self.assertEqual(self.req("POST", S.VIEWER_POST, own, {"action": "token-create", "confirmed": "1"})[0], 403)
        # confirmed=1 alone: refused (1.1.0); the confirm page's own form makes it
        self.assertEqual(self.req("POST", S.VIEWER_POST, dict(self.origin, **own),
                                  {"action": "token-create", "confirmed": "1"})[0], 403)
        ctok = _testenv.ctok(self.req("POST", S.VIEWER_POST, dict(self.origin, Accept="text/html", **own),
                                      {"action": "token-create"})[1])
        code, body, _ = self.req("POST", S.VIEWER_POST, dict(self.origin, **own),
                                 {"action": "token-create", "confirmed": "1", "ctok": ctok})
        tok = json.loads(body)["token"]
        self.assertEqual(code, 200)
        v = {"Authorization": f"Bearer {tok}"}
        self.assertEqual(self.req("POST", "/jobs/run", dict(self.origin, **v), {"job": "audit"})[0], 403)
        self.assertEqual(self.req("POST", "/jobs/run", dict(self.origin, **own), {"job": "audit"})[0], 200)

    def test_bundle_never_holds_the_viewer_secrets(self):
        self.go()
        ck = self.set_password()
        tok = self.make_token(ck)
        self.viewer_login(ck)
        name, data = self.svc.support_bundle(False)
        z = zipfile.ZipFile(io.BytesIO(data))
        text = "".join(z.read(n).decode("utf-8", "replace") for n in z.namelist())
        for secret in (tok, VPW, S.Service._viewer_hash(tok)):
            self.assertNotIn(secret, text)
        self.assertNotIn("viewer_password", text)


# ---------------------------------------------------------------- config backups: diff and Roll back…
class Rollback(Base):
    def setUp(self):
        super().setUp()
        self.go()
        self.ck = self.set_password()

    def file(self):
        with open(self.svc.config_path) as fh:
            return json.load(fh)

    def change(self, **notify):
        def mutate(c):
            c.setdefault("notify", {}).update(notify)
        self.assertTrue(self.svc.save_config(mutate, "test"))
        return self.svc.last_config_backup

    def test_list_diff_redacted_and_roll_back(self):
        before = self.file()
        self.clock.advance(seconds=5)
        b = self.change(digest_at="09:30", ntfy_url="http://ntfy.invalid/other-secret-topic")
        code, _, h = self.req("GET", "/settings?tab=backups", self.html(self.ck))     # the old address
        self.assertEqual((code, h.get("Location")), (301, "/settings?tab=general#config-backups"))
        body = self.req("GET", "/settings?tab=general", self.html(self.ck))[1].decode()
        self.assertIn(b, body)
        self.assertIn("Roll back…", body)
        diff = self.req("GET", f"/settings?tab=general&diff={b}", self.html(self.ck))[1].decode()
        self.assertIn("notify.digest_at", diff)
        self.assertIn("09:30", diff)
        for secret in ("other-secret-topic", "ntfy.invalid/topic", "/topic"):
            self.assertNotIn(secret, diff)
        rows = self.svc.config_backup_diff(b)
        self.assertEqual({r["key"] for r in rows}, {"notify.digest_at", "notify.ntfy_url"})
        sec_before = os.path.exists(self.svc.secrets_path) and self.secrets_text()
        # the confirm page first: nothing changes
        code, body, _ = self.req("POST", S.ROLLBACK_POST, self.html(self.ck), {"backup": b})
        page = body.decode()
        self.assertEqual(code, 200)
        self.assertIn("config/pending", page)
        self.assertIn("secrets.json", page)
        self.assertIn("2 settings differ", page)
        self.assertNotEqual(self.file(), before)
        # 1.3.0 (U3-4): pressed on All undos, the confirm keeps that list as its way back
        listed = self.req("POST", S.ROLLBACK_POST, self.html(self.ck), {"backup": b, "back": "/undo?type=config"})[1].decode()
        self.assertIn("name='back' value='/undo?type=config'", listed)
        self.assertRegex(listed, r"href='/undo\?type=config'[^>]*>Cancel")
        self.clock.advance(seconds=5)
        code, _, h = self.req("POST", S.ROLLBACK_POST, self.html(self.ck), {"backup": b, "confirmed": "1"})
        self.assertEqual(code, 303)
        self.assertIn("tab=general&msg=", h["Location"])
        self.assertEqual(self.file(), before)
        kept = self.svc.last_config_backup
        self.assertNotEqual(kept, b)
        with open(os.path.join(self.svc.state_dir, "config-backups", kept)) as fh:
            self.assertEqual(json.load(fh)["notify"]["digest_at"], "09:30")    # the replaced config, kept first
        self.assertEqual(sec_before, self.secrets_text())                    # secrets.json never rolled back
        self.assertEqual(self.svc.cfg, before)                               # reloaded at once
        rows, _ = S.journal_rows(self.svc.state_dir, 50)
        self.assertTrue(any("Roll the config back to " + b in str(r.get("what")) and r["phase"] == "ok"
                            for r in rows))

    def test_a_rollback_that_turns_a_writer_on_needs_the_danger_confirm(self):
        """queue removals on, then off; rolling back to the "on" backup is Schedule's red confirm with its tick
        box, checked in the service too"""
        def jobs(**spec):
            def mutate(c):
                c.setdefault("service", {}).setdefault("jobs", {})["queue-clean"] = spec
            return mutate
        self.assertTrue(self.svc.save_config(jobs(apply=True), "test"))      # on
        self.clock.advance(seconds=5)
        self.assertTrue(self.svc.save_config(jobs(apply=False), "test"))     # off; the "on" file is the backup
        b = self.svc.last_config_backup
        self.assertEqual(S.writers_turned_on(self.svc.cfg, self.svc._config_backup(b))[0][0], "qc_apply")
        code, body, _ = self.req("POST", S.ROLLBACK_POST, self.html(self.ck), {"backup": b})
        page = body.decode()
        self.assertEqual(code, 200)
        self.assertIn("dlg-bad", page)                                       # the red confirm
        self.assertIn("name=understood", page)
        self.assertIn("Queue cleaning: remove downloads", page)
        self.clock.advance(seconds=5)
        code, _, h = self.req("POST", S.ROLLBACK_POST, self.html(self.ck), {"backup": b, "confirmed": "1"})
        self.assertEqual(code, 303)
        self.assertIn("error=", h["Location"])                               # no tick: refused
        self.assertFalse(self.file()["service"]["jobs"]["queue-clean"]["apply"])
        code, _, h = self.req("POST", S.ROLLBACK_POST, self.html(self.ck),
                              {"backup": b, "confirmed": "1", "understood": "1"})
        self.assertIn("msg=", h["Location"])
        self.assertTrue(self.file()["service"]["jobs"]["queue-clean"]["apply"])
        # a switch outside the jobs counts too, and turning one off never asks
        old = {"quarantine": {"enabled": True}, "leaving_soon": {"delete": {"enabled": True}}}
        self.assertEqual([k for k, _, _ in S.writers_turned_on({}, old)],
                         ["leaving_soon.delete.enabled", "quarantine.enabled"])
        self.assertEqual(S.writers_turned_on(old, {}), [])

    def test_rollback_in_the_same_second_keeps_its_backup(self):
        before = self.file()
        self.clock.advance(seconds=5)
        b = self.change(digest_at="09:30")
        with open(os.path.join(self.svc.state_dir, "config-backups", b)) as fh:
            target = fh.read()
        self.svc.config_rollback(b)                                          # no clock tick: same second
        kept = self.svc.last_config_backup
        self.assertNotEqual(kept, b)
        self.assertTrue(S.CONFIG_BACKUP_RX.match(kept))
        with open(os.path.join(self.svc.state_dir, "config-backups", b)) as fh:
            self.assertEqual(fh.read(), target)                              # the backup rolled back to is intact
        self.assertEqual(self.file(), before)

    def test_rollback_replaces_a_corrupt_live_file(self):
        """Gemini #9: a hand edit left instances.json unreadable. The diff and the confirm page say so instead of
        failing, Roll back puts the backup in place, and the broken text is kept apart from the rollback list."""
        self.clock.advance(seconds=5)
        b = self.change(digest_at="09:30")
        target = self.file()
        self.clock.advance(seconds=5)
        self.change(digest_at="10:45")
        self.clock.advance(seconds=5)
        with open(self.svc.config_path, "w") as fh:
            fh.write('{"instances": {')                              # a half-saved hand edit
        rows = self.svc.config_backup_diff(b)
        self.assertEqual(rows[0]["key"], "(the live config file)")
        self.assertIn("not a valid JSON object", rows[0]["live"])
        diff = self.req("GET", f"/settings?tab=general&diff={b}", self.html(self.ck))[1].decode()
        self.assertIn("not a valid JSON object", diff)
        with self.assertRaisesRegex(ValueError, "roll back"):
            self.svc.save_config(lambda c: c.update(x=1), "test")   # an ordinary save refuses, and says why
        code, body, _ = self.req("POST", S.ROLLBACK_POST, self.html(self.ck), {"backup": b})
        self.assertEqual(code, 200)
        self.assertIn("Roll back", body.decode())
        code, _, h = self.req("POST", S.ROLLBACK_POST, self.html(self.ck), {"backup": b, "confirmed": "1"})
        self.assertEqual(code, 303)
        self.assertIn("tab=general&msg=", h["Location"])
        with open(os.path.join(self.svc.state_dir, "config-backups", b)) as fh:
            self.assertEqual(self.file(), json.load(fh))              # the backup is the config again
        self.assertNotEqual(self.file(), target)
        kept = self.svc.last_config_backup
        self.assertTrue(kept.startswith("corrupt-instances-"))
        with open(os.path.join(self.svc.state_dir, "config-backups", kept)) as fh:
            self.assertEqual(fh.read(), '{"instances": {')
        self.assertNotIn(kept, self.svc.config_backups())           # never offered as a rollback target

    def test_config_check_uses_a_file_of_its_own(self):
        cfg, seen = self.file(), []
        real = T.Model

        def model(*a, **kw):
            seen.append(kw["config_path"])
            self.assertTrue(os.path.exists(kw["config_path"]))
            return real(*a, **kw)
        with mock.patch.object(T, "Model", model):
            self.svc.config_model_check(cfg)
            self.svc.config_model_check(cfg)
        self.assertEqual(len(set(seen)), 2)
        self.assertFalse(any(os.path.exists(x) for x in seen))
        self.assertEqual([f for f in os.listdir(self.svc.state_dir) if f.startswith(".config-check")], [])

    def test_refusals(self):
        self.clock.advance(seconds=5)
        b = self.change(digest_at="09:30")
        live = self.file()
        bad = "instances-20261201-010101.json"
        broken = dict(live, instances={"x": {"app": "lidarr", "mode": "tiered"}})
        with open(os.path.join(self.svc.state_dir, "config-backups", bad), "w") as fh:
            json.dump(broken, fh)
        for name in (bad, "../instances.json", "instances.json", "instances-20261201-010101.json\n", ""):
            code, _, h = self.req("POST", S.ROLLBACK_POST, self.html(self.ck), {"backup": name, "confirmed": "1"})
            self.assertEqual(code, 303, name)
            self.assertIn("error=", h["Location"], name)
        self.assertEqual(self.file(), live)
        # a staged change: refused (pending is left alone)
        with mock.patch.object(S.Service, "pending_edits", lambda s: [{"kind": "move"}]):
            code, _, h = self.req("POST", S.ROLLBACK_POST, self.html(self.ck), {"backup": b, "confirmed": "1"})
        self.assertIn("error=", h["Location"])
        self.assertEqual(self.file(), live)
        # no login, cross-origin, a bearer-less script: refused
        self.assertEqual(self.req("POST", S.ROLLBACK_POST, self.html(), {"backup": b, "confirmed": "1"})[0], 303)
        self.assertEqual(self.req("POST", S.ROLLBACK_POST, dict(self.ck, Accept="text/html"),
                                  {"backup": b, "confirmed": "1"})[0], 403)
        self.assertEqual(self.file(), live)
        # the API needs confirmed=1
        self.assertEqual(self.req("POST", S.ROLLBACK_POST, self.origin | self.ck, {"backup": b})[0], 400)


# ---------------------------------------------------------------- delivery log and mutes
class Resp:
    status = 200

    def close(self):
        pass


class Notify(Base):
    def setUp(self):
        super().setUp()
        self.go()
        self.ck = self.set_password()
        self.svc.notifier = self.svc._ntfy
        self.calls = []

    def push(self, key="job failed: audit", resp=Resp(), level="low"):
        def fake(req, timeout=0):
            self.calls.append(req.full_url)
            if isinstance(resp, Exception):
                raise resp
            return resp
        with mock.patch.object(S, "notify_open", fake):
            self.svc.alert(key, "it failed", level)

    def test_each_send_is_logged_without_the_url(self):
        self.push()
        self.clock.advance(days=2)
        self.push(resp=urllib.error.URLError("http://ntfy.invalid/topic refused"))
        rows = self.svc.notify_log()
        self.assertEqual([(r["target"], r["key"], r["result"]) for r in rows],
                         [("ntfy", "job failed: audit", "error: URLError"), ("ntfy", "job failed: audit", "HTTP 200")])
        with open(self.svc.notify_log_path) as fh:
            raw = fh.read()
        self.assertNotIn("ntfy.invalid", raw)
        self.assertNotIn("topic", raw)
        body = self.req("GET", "/settings?tab=notifications", self.html(self.ck))[1].decode()
        self.assertIn("Delivery log", body)
        self.assertIn("error: URLError", body)
        self.assertIn("Mute…", body)
        self.assertNotIn("ntfy.invalid", body)

    def test_mute_confirm_then_muted_then_expires(self):
        self.push()
        form = {"action": "mute", "key": "job failed: audit", "days": "7"}
        code, body, _ = self.req("POST", S.MUTE_POST, self.html(self.ck), form)
        self.assertEqual(code, 200)
        self.assertIn("for 7 days", body.decode())
        self.assertEqual(self.svc.mutes(), {})
        code, _, h = self.req("POST", S.MUTE_POST, self.html(self.ck), dict(form, confirmed="1"))
        self.assertIn("tab=notifications&msg=", h["Location"])
        self.assertIn("job failed: audit", self.svc.mutes())
        n = len(self.calls)
        self.clock.advance(days=2)
        self.push()
        self.assertEqual(len(self.calls), n)                                 # not sent
        self.assertEqual(self.svc.notify_log()[0]["result"], "muted")
        self.assertIn("Muted alerts", self.req("GET", "/settings?tab=notifications", self.html(self.ck))[1].decode())
        self.clock.advance(days=6)
        self.push()
        self.assertEqual(len(self.calls), n + 1)                             # the mute ran out
        self.assertEqual(self.svc.mutes(), {})

    def test_forever_and_unmute(self):
        self.push()
        self.req("POST", S.MUTE_POST, self.html(self.ck), {"action": "mute", "key": "job failed: audit",
                                                           "days": "forever", "confirmed": "1"})
        self.assertIsNone(self.svc.mutes()["job failed: audit"]["until"])
        self.assertTrue(self.svc.muted("job failed: audit"))
        self.assertFalse(self.svc.muted("job failed: verify"))              # exactly that key
        code, body, _ = self.req("POST", S.MUTE_POST, self.html(self.ck), {"action": "unmute",
                                                                          "key": "job failed: audit"})
        self.assertIn("Unmute", body.decode())
        self.assertTrue(self.svc.muted("job failed: audit"))
        self.req("POST", S.MUTE_POST, self.html(self.ck), {"action": "unmute", "key": "job failed: audit",
                                                           "confirmed": "1"})
        self.assertFalse(self.svc.muted("job failed: audit"))

    def test_a_damaged_list_of_mutes_is_kept_and_said_once(self):
        """1.3.0 (C15-5): the next mute wrote a new file over it, and nothing said that every mute was gone"""
        self.push()
        self.svc.set_mute("job failed: audit", "forever")
        for text in ('{"schema": 1, "mutes": {"job fai', '{"schema": 1}'):
            with open(self.svc.mutes_path, "w") as fh:
                fh.write(text)
            self.svc.problems.pop("state file damaged", None)
            self.svc.alerts.pop("state file damaged", None)
            self.assertEqual(self.svc.mutes(), {})
            self.svc.set_mute("job failed: audit", "7")
            bad = [f for f in os.listdir(self.svc.state_dir) if f.startswith("notify-mutes.json.bad-")]
            self.assertEqual(len(bad), 1)
            with open(os.path.join(self.svc.state_dir, bad[0])) as fh:
                self.assertEqual(fh.read(), text)
            os.remove(os.path.join(self.svc.state_dir, bad[0]))
            self.svc._state_damage_said()
            self.assertIn("notify-mutes.json was damaged", self.svc.problems["state file damaged"]["msg"])
            n = len(self.calls)
            self.svc._state_damage_said()
            self.assertEqual(len(self.calls), n)

    def test_mutes_that_cant_be_read_now_are_never_written_over(self):
        self.push()
        self.svc.set_mute("job failed: audit", "forever")
        with open(self.svc.mutes_path) as fh:
            was = fh.read()
        real = open

        def broken(p, *a, **kw):
            if p == self.svc.mutes_path:
                raise PermissionError(13, "Permission denied", p)
            return real(p, *a, **kw)
        with mock.patch.object(S, "open", broken, create=True):
            self.assertRaisesRegex(ValueError, "can't be changed now", self.svc.set_mute, "job failed: audit", "7")
        with open(self.svc.mutes_path) as fh:
            self.assertEqual(fh.read(), was)

    def test_mute_refusals(self):
        self.push()
        self.push("verify failed", level="high")
        for f in ({"action": "mute", "key": "never seen", "days": "7"},
                  {"action": "mute", "key": "verify failed", "days": "7"},          # always pushes
                  {"action": "mute", "key": "job failed: audit", "days": "3"},
                  {"action": "nope", "key": "job failed: audit", "days": "7"}):
            code, _, h = self.req("POST", S.MUTE_POST, self.html(self.ck), dict(f, confirmed="1"))
            self.assertIn("error=", h["Location"], f)
        self.assertEqual(self.svc.mutes(), {})
        self.assertFalse(self.svc.muted("verify failed"))
        # never through a GET
        self.assertNotEqual(self.req("GET", S.MUTE_POST + "?action=mute&key=job+failed%3A+audit&days=7&confirmed=1",
                                     self.html(self.ck))[0], 200)
        self.assertEqual(self.svc.mutes(), {})
        # no login / no Origin
        self.assertEqual(self.req("POST", S.MUTE_POST, dict(self.ck, Accept="text/html"),
                                  {"action": "mute", "key": "job failed: audit", "days": "7",
                                   "confirmed": "1"})[0], 403)
        self.assertEqual(self.svc.mutes(), {})

    def test_log_is_bounded(self):
        for i in range(S.NOTIFY_LOG_KEEP * 3):
            self.svc.note_delivery("discord", f"k{i}", "low", "HTTP 204")
        with open(self.svc.notify_log_path) as fh:
            n = len(fh.readlines())
        self.assertLessEqual(n, S.NOTIFY_LOG_KEEP * 3 // 2)
        rows = self.svc.notify_log()
        self.assertLessEqual(len(rows), S.NOTIFY_LOG_KEEP)
        self.assertEqual(rows[0]["key"], f"k{S.NOTIFY_LOG_KEEP * 3 - 1}")
        self.svc.note_delivery("http://evil/topic", "k", "low", "x")
        self.assertEqual(self.svc.notify_log()[0]["target"], "other")

    def test_test_send_is_logged(self):
        os.environ["OPS_NTFY_URL"] = "http://ntfy.invalid/test-topic"
        self.addCleanup(os.environ.pop, "OPS_NTFY_URL", None)
        self.svc.cfg["notify"] = {"targets": [{"type": "discord", "url_env": "OPS_NTFY_URL"}]}
        with mock.patch.object(S, "notify_open", lambda req, timeout=0: Resp()):
            self.svc.test_notify(0)
        self.assertEqual(self.svc.notify_log()[0], {"at": self.svc.notify_log()[0]["at"], "target": "discord",
                                                    "key": "test", "level": "low", "result": "HTTP 200",
                                                    "id": S.target_id(self.svc.cfg["notify"]["targets"][0])})


# ---------------------------------------------------------------- published JSON schemas
class SchemaError(Exception):
    pass


ANNOTATIONS = {"$schema", "$id", "title", "description", "$defs"}
TYPES = {"object": dict, "array": list, "string": str, "boolean": bool, "null": type(None)}


def _is(v, t):
    if t == "integer":
        return isinstance(v, int) and not isinstance(v, bool)
    if t == "number":
        return isinstance(v, (int, float)) and not isinstance(v, bool)
    return isinstance(v, TYPES[t])


def validate(v, sch, root, where="$"):
    """the subset of JSON Schema 2020-12 the two schemas use; any other keyword is an error, not a silent pass"""
    import re
    unknown = set(sch) - ANNOTATIONS - {"type", "const", "enum", "required", "properties", "patternProperties",
                                         "additionalProperties", "items", "$ref", "allOf", "if", "then",
                                         "propertyNames", "pattern", "not"}
    if unknown:
        raise AssertionError(f"the test validator doesn't know {sorted(unknown)}")
    if "$ref" in sch:
        ref = sch["$ref"]
        assert ref.startswith("#/$defs/"), ref
        validate(v, root["$defs"][ref[len("#/$defs/"):]], root, where)
    if "type" in sch:
        ts = sch["type"] if isinstance(sch["type"], list) else [sch["type"]]
        if not any(_is(v, t) for t in ts):
            raise SchemaError(f"{where}: not {'/'.join(ts)}")
    if "const" in sch and not (v == sch["const"] and type(v) is type(sch["const"])):
        raise SchemaError(f"{where}: must be {sch['const']!r}")
    if "enum" in sch and v not in sch["enum"]:
        raise SchemaError(f"{where}: {v!r} not one of {sch['enum']}")
    for s in sch.get("allOf", []):
        validate(v, s, root, where)
    if "pattern" in sch and isinstance(v, str) and not re.search(sch["pattern"], v):
        raise SchemaError(f"{where}: {v!r} does not match {sch['pattern']}")
    if "not" in sch:
        try:
            validate(v, sch["not"], root, where)
        except SchemaError:
            pass
        else:
            raise SchemaError(f"{where}: {v!r} matches what it must not")
    if isinstance(v, dict) and "propertyNames" in sch:
        for k in v:
            validate(k, sch["propertyNames"], root, f"{where} key {k!r}")
    if "if" in sch:
        try:
            validate(v, sch["if"], root, where)
            ok = True
        except SchemaError:
            ok = False
        if ok and "then" in sch:
            validate(v, sch["then"], root, where)
    if isinstance(v, dict):
        for k in sch.get("required", []):
            if k not in v:
                raise SchemaError(f"{where}: {k} is required")
        props, pats = sch.get("properties", {}), sch.get("patternProperties", {})
        for k, x in v.items():
            seen = False
            if k in props:
                validate(x, props[k], root, f"{where}.{k}")
                seen = True
            for pat, s in pats.items():
                if re.search(pat, k):
                    validate(x, s, root, f"{where}.{k}")
                    seen = True
            if not seen:
                ap = sch.get("additionalProperties", True)
                if ap is False:
                    raise SchemaError(f"{where}: unknown key {k}")
                if isinstance(ap, dict):
                    validate(x, ap, root, f"{where}.{k}")
    if isinstance(v, list) and "items" in sch:
        for i, x in enumerate(v):
            validate(x, sch["items"], root, f"{where}[{i}]")


def load(*p):
    with open(os.path.join(ROOT, *p), encoding="utf-8") as fh:
        return json.load(fh)


class Schemas(unittest.TestCase):
    def setUp(self):
        self.inst = load("config", "schema", "instances.schema.json")
        self.ov = load("config", "schema", "overlay.schema.json")

    def test_generated_files_are_current(self):
        r = subprocess.run([sys.executable, os.path.join(ROOT, "tools", "gen_schemas.py"), "--check"],
                           capture_output=True, text=True)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertEqual(self.inst["$schema"], "https://json-schema.org/draft/2020-12/schema")
        self.assertEqual(set(self.inst["properties"]), T.KNOWN_CONFIG_KEYS)
        self.assertEqual(set(self.inst["$defs"]["instance"]["properties"]), T.KNOWN_INSTANCE_KEYS)
        self.assertEqual(set(self.inst["properties"]["service"]["properties"]), S.SERVICE_KEYS)

    def test_every_example_validates(self):
        base = load("config", "instances.example.json")
        validate(base, self.inst, self.inst)
        validate(load("config", "overlay.example.json"), self.ov, self.ov)
        names = sorted(os.listdir(os.path.join(ROOT, "config", "examples")))
        self.assertTrue(names)
        for n in names:
            frag = load("config", "examples", n)
            if n.endswith(".overlay.json"):           # an overlay.json example (1.1.1 styles): the overlay schema
                validate(frag, self.ov, self.ov)
                continue
            # the examples are fragments to paste into instances.json: checked merged into the main example
            merged = json.loads(json.dumps(base))
            for k, v in frag.items():
                if k == "instances":
                    merged["instances"].update(v)
                elif isinstance(v, dict) and isinstance(merged.get(k), dict):
                    merged[k] = dict(merged[k], **v)
                else:
                    merged[k] = v
            validate(merged, self.inst, self.inst, n)
        # no "$schema" key in the examples: arrtool refuses unknown top-level keys
        self.assertNotIn("$schema", T.KNOWN_CONFIG_KEYS)
        self.assertNotIn("$schema", base)

    def test_the_schema_refuses_what_arrtool_refuses(self):
        base = load("config", "instances.example.json")
        bad = [dict(base, schema=2), dict(base, sweeep={}), {k: v for k, v in base.items() if k != "instances"},
               dict(base, instances={"r": {"app": "lidarr", "mode": "protect"}}),
               dict(base, instances={"r": {"app": "radarr", "mode": "tiered"}}),              # no ladder
               dict(base, instances={"r": {"app": "radarr", "mode": "protect", "featurez": {}}}),
               dict(base, decisions={"require_x264_txt": True}), dict(base, service={"token_for": "some"})]
        for b in bad:
            with self.assertRaises(SchemaError):
                validate(b, self.inst, self.inst)
        validate(dict(base, _note="a comment"), self.inst, self.inst)
        with self.assertRaises(SchemaError):
            validate({"schema": 1, "instances": {"s": {"variants": {"Keep": [{"year": 2000}]}}}}, self.ov, self.ov)

    def test_instance_value_types_match_arrtools_checks(self):
        """the schema types the instance keys arrtool types: quality_profiles is an object of profiles (it was
        described as an array, so a valid config failed the schema and a refused one passed)"""
        base = load("config", "instances.example.json")
        r = dict(base["instances"]["radarr"])

        def with_(**kw):
            return dict(base, instances={"radarr": dict(r, **kw)})
        good = {"quality_profiles": {"HD-1080p": {"cutoff": "Bluray-1080p"}},
                "quality_sizes": {"Bluray-1080p": {"min": 10}}, "score_profiles": ["HD-1080p"],
                "keep_formats": ["My format"], "uhd": False, "archived": True,
                "verify_cases": [{"title": "Movie.2019.1080p.BluRay.x264-GRP", "must": ["x264 Tier 1"], "not": []}]}
        for k, v in good.items():
            validate(with_(**{k: v}), self.inst, self.inst, k)
            if k == "quality_profiles":
                self.assertEqual(T.profile_conf_errors("radarr", dict(r, **{k: v})), [])
        bad = {"quality_profiles": [{"name": "HD-1080p"}], "score_profiles": "HD-1080p", "keep_formats": [1],
               "uhd": "yes", "archived": 1, "verify_cases": [{"must": ["x"]}],
               "quality_sizes": ["Bluray-1080p"]}
        for k, v in bad.items():
            with self.assertRaises(SchemaError, msg=k):
                validate(with_(**{k: v}), self.inst, self.inst)
        self.assertTrue(T.profile_conf_errors("radarr", dict(r, quality_profiles=[{"name": "HD-1080p"}])))


if __name__ == "__main__":
    unittest.main()
