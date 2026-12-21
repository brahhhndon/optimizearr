"""1.1.2, the owner's decision of 2026-12-21 (item 11): Settings → Schedule saves only the fields that were changed.
The form (about 475 fields) still posts whole, and works without script; the server compares each job's fields with
the config the form was drawn from and writes only the keys that differ. The form carries sched_seen, the
fingerprint of what it showed: a schedule changed since is refused in words. A writer turned on keeps its red
confirm. Offline; made-up values only."""
import json, os, sys, unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.dirname(HERE))
import _testenv  # noqa: E402,F401  each test starts clean (tests/_testenv.py)
import service as S  # noqa: E402
import test_settings_forms_roundtrip as RT  # noqa: E402


class Forms(RT.Forms):
    """RT.Forms, with a select's options read too (an <option> has no name of its own): the form as a browser sends
    it, the hours-or-minutes pick included"""
    def handle_starttag(self, tag, attrs):
        if tag == "option" and self.cur is not None and self.sel:
            a = dict(attrs)
            if "selected" in a or self.cur.get(self.sel) is None:
                self.cur[self.sel] = a.get("value", "")
            return
        super().handle_starttag(tag, attrs)


def forms(body):
    p = Forms(S.CONFIG_POST)
    p.feed(body)
    return [{k: v for k, v in f.items() if v is not None} for f in p.forms]


def schedule_form(body):
    return [f for f in forms(body) if f.get("section") == "schedule"][0]


class Units(unittest.TestCase):
    def test_seen_follows_the_schedule_keys_only(self):
        a = {"service": {"jobs": {"audit": {"at": "04:00"}}}, "sweep": {"batch": 5}}
        self.assertRegex(S.schedule_seen(a), S.SCHEDULE_SEEN_RX)
        self.assertEqual(S.schedule_seen(a), S.schedule_seen(dict(a, notify={"base_url": "http://x.invalid"})))
        self.assertNotEqual(S.schedule_seen(a), S.schedule_seen({"service": {"jobs": {"audit": {"at": "04:05"}}},
                                                                 "sweep": {"batch": 5}}))
        self.assertNotEqual(S.schedule_seen(a), S.schedule_seen(dict(a, sweep={"batch": 6})))

    def test_a_stale_form_is_refused_at_the_confirm_and_under_the_lock(self):
        cfg = {"service": {"jobs": {"audit": {"at": "04:00"}}}}
        f = {"section": "schedule", "sched_seen": S.schedule_seen(cfg)}
        S.config_mutation(f, cfg)                                       # as drawn: fine
        other = {"service": {"jobs": {"audit": {"at": "05:00"}}}}
        with self.assertRaises(ValueError) as e:
            S.config_mutation(f, other)
        self.assertEqual(str(e.exception), S.SCHEDULE_STALE)
        m, _w = S.config_mutation(f, cfg)
        with self.assertRaises(ValueError) as e:
            m(json.loads(json.dumps(other)))                            # the file changed under the save
        self.assertEqual(str(e.exception), S.SCHEDULE_STALE)


class Http(RT.RoundTrip):
    JOB = "audit"                         # on by default, a time of day ("at")

    def saved_text(self):
        with open(self.svc.config_path, encoding="utf-8") as fh:
            return fh.read()

    def setup_page(self, jobs):
        self.go()
        ck = self.set_password()
        self.assertTrue(self.svc.save_config(lambda c: c.setdefault("service", {}).update(jobs=jobs), "test"))
        body = self.req("GET", "/settings?tab=schedule", self.html(ck))[1].decode()
        f = schedule_form(body)
        self.assertEqual(f.get("sched_seen"), S.schedule_seen(self.svc.cfg))
        return ck, f

    def press(self, ck, f):
        code, body, h = self.req("POST", S.CONFIG_POST, self.html(ck), f)
        if code == 200:
            nxt = forms(body.decode())
            if nxt and nxt[0].get("confirmed") == "1":
                return self.req("POST", S.CONFIG_POST, self.html(ck), nxt[0])
        return code, body, h

    def test_untouched_form_writes_nothing(self):
        # keys the file sets to their defaults (enabled true, the default time) used to be dropped by every save
        d_at = S.DEFAULTS["jobs"][self.JOB]["at"]
        ck, f = self.setup_page({self.JOB: {"enabled": True, "at": d_at}})
        before = self.saved_text()
        code, body, h = self.req("POST", S.CONFIG_POST, self.html(ck), f)
        self.assertEqual(code, 200)
        self.assertIn("Nothing to save", body.decode())
        self.assertEqual(self.saved_text(), before)

    def test_one_changed_field_writes_one_key(self):
        d_at = S.DEFAULTS["jobs"][self.JOB]["at"]
        ck, f = self.setup_page({self.JOB: {"enabled": True, "at": d_at}, "fleet": {"every_hours": 6}})
        self.assertEqual(f.get(f"at_{self.JOB}"), d_at)
        new_at = "05:17" if d_at != "05:17" else "05:18"
        code, _b, h = self.press(ck, dict(f, **{f"at_{self.JOB}": new_at}))
        self.assertEqual(code, 303, h)
        jobs = json.loads(self.saved_text())["service"]["jobs"]
        self.assertEqual(jobs[self.JOB], {"enabled": True, "at": new_at})          # enabled: true stays as written
        self.assertEqual(jobs["fleet"], {"every_hours": 6})                        # untouched, though the default

    def test_a_schedule_changed_since_is_refused(self):
        ck, f = self.setup_page({self.JOB: {"at": "04:10"}})
        # another tab turns a job off meanwhile
        self.assertTrue(self.svc.save_config(
            lambda c: c["service"]["jobs"].setdefault("fleet", {}).update(enabled=False), "elsewhere"))
        before = self.saved_text()
        for form in (f, {k: v for k, v in f.items() if k != "cfg_stamp"}):     # with and without the page's stamp
            code, _b, h = self.press(ck, dict(form, **{f"at_{self.JOB}": "04:20"}))
            self.assertEqual(code, 303)
            self.assertEqual(self.saved_text(), before)
            err = self.error(h)
            self.assertTrue(err in (S.SCHEDULE_STALE, S.STALE_SETTINGS, S.STALE_SETTINGS_KEPT) or
                            err.startswith(S.SCHEDULE_STALE), err)
        code, _b, h = self.press(ck, dict({k: v for k, v in f.items() if k != "cfg_stamp"},
                                          **{f"at_{self.JOB}": "04:20"}))
        self.assertTrue(self.error(h).startswith(S.SCHEDULE_STALE), self.error(h))
        self.assertNotIn("typed=", h["Location"])                  # the fresh form, never the old values

    def test_a_writer_turned_on_keeps_its_red_confirm(self):
        ck, f = self.setup_page({"repair-imports": {"enabled": False}})
        self.assertNotIn("en_repair-imports", f)
        before = self.saved_text()
        code, body, _h = self.req("POST", S.CONFIG_POST, self.html(ck), dict(f, **{"en_repair-imports": "on"}))
        body = body.decode()
        self.assertEqual(code, 200)
        self.assertIn("dlg-bad", body)
        self.assertIn(S.SCHEDULE_UNDERSTOOD, body)
        self.assertEqual(self.saved_text(), before)


if __name__ == "__main__":
    unittest.main()
