"""The page's own checks that sit in front of arrtool's: logins under load, ForwardAuth, the bearer token, webhooks,
caps, tick boxes and rate limits. Each test fails if the one line it covers is removed or loosened."""
import collections
import datetime
import json
import os
import subprocess
import sys
import unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import _testenv  # noqa: E402,F401  each test starts clean (tests/_testenv.py)
import arrtool as T  # noqa: E402
import service as S  # noqa: E402
import test_apply_page as AP  # noqa: E402
import test_container as C  # noqa: E402
import test_decisions as D  # noqa: E402
import test_safe_commands as SC  # noqa: E402


def handler(svc_cfg=None, peer="127.0.0.1", headers=None):
    """a Handler with no socket: enough for the checks that read only the peer, the headers and service.svc"""
    h = S.Handler.__new__(S.Handler)
    h.client_address = (peer, 1)
    h.service = mock.Mock(svc=svc_cfg or {})
    hd = headers or {}
    h.headers = mock.Mock(get=lambda k, d=None: hd.get(k, d), get_all=lambda k: [hd[k]] if k in hd else None)
    return h


class RunNow(C.ServiceBase):
    def test_writers_are_refused_even_when_they_are_on(self):
        svc = self.service({"queue-clean": {"enabled": True, "apply": True}, "repair-imports": {"enabled": True},
                            "sweep": {"enabled": True}, "leaving-soon": {"enabled": True}})
        for n in ("queue-clean", "repair-imports", "sweep", "leaving-soon", "plex-addedat", "media-addedat"):
            if n in S.JOB_ARGS:
                with self.assertRaisesRegex(ValueError, "can't be started from the page", msg=n):
                    svc.run_now(n)
        self.assertEqual(svc.queue, [])


class PasswordChecksUnderLoad(C.ServiceBase):
    def test_a_full_pbkdf2_queue_is_not_a_login(self):
        svc = self.service({})
        fake = type("H", (), {"service": svc, "_peer": lambda self: "10.9.9.9"})()
        held = 0
        with mock.patch.object(S, "PASSWORD_WAIT", 0.05):
            try:
                while S.PASSWORD_CHECKS.acquire(blocking=False):
                    held += 1
                self.assertIsNone(S.Handler._login_check(fake, "wrong-password-xyz"))
                self.assertIsNone(S.Handler._check_secret(fake, "wrong-password-xyz"))
            finally:
                for _ in range(held):
                    S.PASSWORD_CHECKS.release()


class ForwardAuthAndHttps(unittest.TestCase):
    def tp(self, cidr="127.0.0.0/8"):
        return {"trusted_proxy": S.trusted_proxy_config({"cidrs": [cidr], "header": "Remote-User"})}

    def test_the_user_value_is_checked(self):
        self.assertEqual(handler(self.tp(), headers={"Remote-User": "owner"})._forward_user(), "owner")
        for bad in ("two words", "x" * 129, "ad\x7fmin", "tab\there", "é"):
            self.assertIsNone(handler(self.tp(), headers={"Remote-User": bad})._forward_user(), repr(bad))

    def test_forwarded_https_counts_only_from_the_proxy(self):
        hd = {"X-Forwarded-Proto": "https"}
        self.assertTrue(handler(self.tp("127.0.0.1/32"), "127.0.0.1", hd)._https())
        self.assertFalse(handler(self.tp("127.0.0.1/32"), "10.0.0.9", hd)._https())
        self.assertFalse(handler({}, "127.0.0.1", hd)._https())


class WebhookPeer(unittest.TestCase):
    def test_a_public_peer_is_refused_before_the_secret_is_looked_at(self):
        for peer in ("8.8.8.8", "1.1.1.1", "2606:4700::1111", "::ffff:8.8.8.8"):
            h = handler(peer=peer)
            h.service.webhook_match = mock.Mock(return_value=True)
            sent = []
            h._send = lambda code, msg="", extra=None: sent.append((code, msg))
            h._webhook_call("/hook/radarr/abc")
            self.assertEqual(sent[0][0], 403, peer)
            self.assertIn("LAN only", sent[0][1])
            h.service.webhook_match.assert_not_called()


class BearerNeverSkipsSameOrigin(D.HttpBase):
    def test_act_and_leaving_soon_delete_need_the_page_itself(self):
        self.start(D.TOKEN)
        self.addCleanup(lambda: setattr(S, "PAGE_AUTH_FN", lambda: None))
        ran = []
        self.svc.act_runner = lambda args, t, **kw: (ran.append(args), subprocess.CompletedProcess(
            args, 0, json.dumps({"ok": True, "message": "x"}) + "\n", ""))[1]
        self.svc.cfg["instances"] = {"kr": {"app": "radarr", "mode": "protect"}}
        bearer = {"Authorization": f"Bearer {D.TOKEN}"}
        self.assertEqual(self.req("GET", "/metrics", bearer)[0], 200)           # the token itself is good
        for path, form in (("/act", {"do": "search", "instance": "kr", "item": "1"}),
                           (S.LS_DELETE_POST, {"op": "delete", "sel": "kr:tmdb:1"})):
            self.assertEqual(self.req("POST", path, bearer, form)[0], 403, path)
            self.assertEqual(self.req("POST", path, dict(bearer, **{"X-Optimizearr-Token": D.TOKEN}), form)[0], 403)
        self.assertEqual(ran, [])


class FrameOptions(D.HttpBase):
    def test_every_answer_refuses_framing(self):
        self.start()
        for path in ("/", "/healthz", "/settings", "/nope"):
            self.assertEqual(self.req("GET", path)[2].get("X-Frame-Options"), "DENY", path)


class ActArgs(C.ServiceBase):
    def setUp(self):
        super().setUp()
        self.svc = self.service({})
        self.svc.cfg["instances"] = {"rad": {"app": "radarr", "mode": "tiered"}}

    def test_a_rename_with_more_files_than_the_cap_is_refused(self):
        f = {"do": "rename", "instance": "rad", "item": "3",
             "files": ",".join(str(i) for i in range(1, T.SAFE_RENAME_MAX + 2))}
        with self.assertRaisesRegex(ValueError, "files"):
            self.svc.act_args(f)
        f["files"] = ",".join(str(i) for i in range(1, T.SAFE_RENAME_MAX + 1))
        self.assertIn(f"--files={f['files']}", self.svc.act_args(f)[0])

    def test_blocklist_only_on_the_ticked_value(self):
        f = {"do": "queue-remove", "instance": "rad", "item": "3", "queue": "9"}
        for v in ("yes", "true", "on", "0", "2"):
            self.assertNotIn("--blocklist", self.svc.act_args(dict(f, blocklist=v))[0], v)
        self.assertIn("--blocklist", self.svc.act_args(dict(f, blocklist="1"))[0])

    def test_quarantine_buttons_need_quarantine_on(self):
        tid = "0123456789abcdef"
        with self.assertRaisesRegex(ValueError, "quarantine is off"):
            self.svc.act_args({"do": "quarantine", "target": tid})
        with self.assertRaisesRegex(ValueError, "quarantine is off"):
            self.svc.act_args({"do": "quarantine-undo", "target": "qr20261208000000abcd"})
        self.svc.cfg["quarantine"] = {"enabled": True}
        self.assertEqual(self.svc.act_args({"do": "quarantine", "target": tid})[0][-1], f"--target={tid}")

    def test_the_tick_refusal_quotes_the_box_the_page_showed(self):
        # Remove with files with the quarantine on: the box said the files move to the quarantine, so the refusal
        # quotes that sentence, not the default one
        from unittest import mock
        do = "qbit-remove-done-files"
        with mock.patch.object(self.svc, "act_args", return_value=([], None)):
            for q in (True, False):
                with mock.patch.object(S.arrtool, "qbit_quarantine_mode", return_value=q):
                    with self.assertRaises(ValueError) as cm:
                        self.svc.act({"do": do})
                    self.assertIn(S.danger_check(do, q), str(cm.exception))

    def test_a_value_on_a_button_that_takes_none_is_refused_here(self):
        for do in ("prowlarr-sync", "prowlarr-retest"):
            with self.assertRaisesRegex(ValueError, "takes no value"):
                self.svc.act_args({"do": do, "value": "true"})

    def test_the_burst_limit(self):
        ran = []
        self.svc.act_runner = lambda args, t, **kw: (ran.append(args), subprocess.CompletedProcess(
            args, 0, json.dumps({"ok": True, "message": "x"}) + "\n", ""))[1]
        now = self.svc.clock()
        self.svc.act_times = collections.deque([now - datetime.timedelta(seconds=5)] * S.ACT_BURST[0])
        with self.assertRaises(BlockingIOError):
            self.svc.act({"do": "search", "instance": "rad", "item": "3"})
        self.assertEqual(ran, [])
        self.svc.act_times = collections.deque([now - datetime.timedelta(seconds=S.ACT_BURST[1] + 5)] *
                                               S.ACT_BURST[0])
        self.svc.act({"do": "search", "instance": "rad", "item": "3"})
        self.assertEqual(len(ran), 1)


class LeavingSoonDeleteArgs(C.ServiceBase):
    def setUp(self):
        super().setUp()
        self.svc = self.service({})
        self.svc.cfg["instances"] = {"radarr": {"app": "radarr", "mode": "tiered"}}
        self.svc.cfg["plex"] = {"url": "http://plex.invalid"}
        self.svc.cfg["seerr"] = {"url": "http://seerr.invalid", "api_key_env": "SEERR_API_KEY"}
        self.svc.cfg["leaving_soon"] = {"enabled": True, "delete": {"enabled": True, "max_per_batch": 5},
                                        "libraries": {"radarr": {"section": "Movies", "watched_more_than_days": 9}}}
        self.ran = []
        self.svc.act_runner = lambda args, t: (self.ran.append(args), subprocess.CompletedProcess(
            args, 0, json.dumps({"ok": True, "message": "Deleted 1"}) + "\n", ""))[1]

    def test_leaving_soon_off_refuses(self):
        self.svc.cfg["leaving_soon"]["enabled"] = False
        for op in ("delete", "seerr"):
            with self.assertRaisesRegex(ValueError, "Leaving Soon is off"):
                self.svc.ls_delete_args(op, ["radarr:tmdb:1"])

    def test_clear_in_seerr_one_title_at_a_time(self):
        with self.assertRaisesRegex(ValueError, "one title at a time"):
            self.svc.ls_delete_args("seerr", ["radarr:tmdb:1", "radarr:tmdb:2"])
        self.assertIn("--seerr-only", self.svc.ls_delete_args("seerr", ["radarr:tmdb:1"]))

    def test_seerr_is_cleared_only_with_its_tick(self):
        args = self.svc.ls_delete_args("delete", ["radarr:tmdb:1"])
        self.svc.ls_delete(args, {"understood": "1"})
        self.assertNotIn("--seerr-clear", self.ran[-1])
        self.svc.act_at.clear()
        self.svc.ls_delete(args, {"understood": "1", "seerr": "1"})
        self.assertIn("--seerr-clear", self.ran[-1])

    def test_one_delete_per_interval(self):
        args = self.svc.ls_delete_args("delete", ["radarr:tmdb:1"])
        self.svc.ls_delete(args, {"understood": "1"})
        with self.assertRaises(BlockingIOError):
            self.svc.ls_delete(args, {"understood": "1"})
        self.assertEqual(len(self.ran), 1)


class WebhookWritersHeld(C.ServiceBase):
    def test_a_writer_waits_while_the_config_cant_be_read(self):
        svc = self.service({"repair-imports": {"enabled": True}, "plex-addedat": {"enabled": True}})
        self.assertIsNone(svc.webhook_refusal("repair-imports"))
        svc.config_error = "instances.json: not valid JSON"
        for n in ("repair-imports", "plex-addedat"):
            self.assertIn("held", svc.webhook_refusal(n) or "", n)


class ApplyWhilePlanQueued(AP.ApplyPage):
    def test_apply_waits_for_a_queued_plan(self):
        self.start()
        self.set_password()
        pid = self.make_plan()
        self.assertIsNone(self.svc.apply_refusal(pid))
        self.svc.queue.append("plan")
        self.assertIn("plan is running", self.svc.apply_refusal(pid) or "")


# only the test above runs from this class: ApplyPage's own tests run in test_apply_page
for _n in [n for n in dir(AP.ApplyPage) if n.startswith("test")]:
    if _n != "test_apply_waits_for_a_queued_plan":
        setattr(ApplyWhilePlanQueued, _n, None)
del _n


if __name__ == "__main__":
    unittest.main()
