"""Client gates that only one line of code protects. Each test here fails if that line is removed or loosened."""
import copy
import io
import os
import socket
import sys
import unittest
import urllib.error
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import _testenv  # noqa: E402,F401  each test starts clean (tests/_testenv.py)
import arrtool as T  # noqa: E402

Q = "?removeFromClient={}&blocklist={}&skipRedownload=false&changeCategory=false"


def gated(app="radarr", protect=False, gets=None, **kw):
    """a real Client whose GETs come from `gets` (a value, or an exception to raise) and whose writes are recorded,
    never sent"""
    cli = T.Client("http://arr.invalid", "k" * 32, app, "lib", protect, retry_waits=[], **kw)
    cli.sent = []

    def _send(method, path, data, drop=()):
        if method == "GET":
            v = (gets or {}).get(path)
            if isinstance(v, Exception):
                raise v
            return copy.deepcopy(v)
        cli.sent.append((method, path))
        return {}
    cli._send = _send
    return cli


class ProtectRenameGate(unittest.TestCase):
    def test_only_the_naming_setting_not_any_config(self):
        cli = gated(protect=True, allow_rename=True)
        for p in ("/config/mediamanagement", "/config/host", "/config/naming/x"):
            with self.assertRaises(T.Abort, msg=p):
                cli.put(p, {"id": 1})
        cli.put("/config/naming", {"id": 1})
        self.assertEqual(cli.sent, [("PUT", "/config/naming")])

    def test_a_relabel_is_refused_when_the_file_cant_be_read(self):
        cli = gated(protect=True, allow_rename=True, relabel_to={"RealGroup"},
                    gets={"/moviefile/5": RuntimeError("HTTP 500")})
        with self.assertRaises(T.Abort):
            cli.put("/moviefile/5", {"id": 5, "releaseGroup": "RealGroup"})
        self.assertEqual(cli.sent, [])


class SafeCommands(unittest.TestCase):
    def safe(self, app="radarr", **gets):
        cli = gated(app, gets=gets)
        cli.safe_actions = True
        return cli

    def test_a_safe_command_body_sent_with_put_is_refused(self):
        cli = self.safe()
        with self.assertRaises(T.Abort):
            cli.put("/command", {"name": "RefreshMovie", "movieIds": [1]})
        with self.assertRaises(T.Abort):
            cli.put("/release", {"guid": "abc", "indexerId": 1})
        self.assertEqual(cli.sent, [])

    def test_a_grab_guid_over_the_cap_is_refused(self):
        cli = self.safe()
        cli.release_grab = {"guid": "g" * (T.SAFE_GUID_MAX + 1), "indexerId": 1}   # bound, but over the cap
        with self.assertRaises(T.Abort):
            cli.post("/release", dict(cli.release_grab))
        cli.release_grab = {"guid": "g" * T.SAFE_GUID_MAX, "indexerId": 1}
        cli.post("/release", dict(cli.release_grab))
        self.assertEqual(len(cli.sent), 1)

    def test_a_rename_over_the_file_cap_is_refused(self):
        cli = self.safe()
        cli.rename_ok = True
        body = {"name": "RenameFiles", "movieId": 3, "files": list(range(1, T.SAFE_RENAME_MAX + 2))}
        cli.rename_cmd = copy.deepcopy(body)
        with self.assertRaises(T.Abort):
            cli.post("/command", body)
        body["files"] = body["files"][:T.SAFE_RENAME_MAX]
        cli.rename_cmd = copy.deepcopy(body)
        cli.post("/command", body)
        self.assertEqual(len(cli.sent), 1)


class QueueRemoveProtocol(unittest.TestCase):
    def client(self, details):
        cli = gated(gets={"/queue/details": details})
        cli.safe_actions = True
        return cli

    def test_a_queue_record_that_cant_be_read_refuses_client_removal(self):
        cli = self.client(RuntimeError("HTTP 500"))
        for rc, bl in (("true", "false"), ("false", "true"), ("true", "true")):
            with self.assertRaises(T.Abort):
                cli.delete("/queue/9" + Q.format(rc, bl))
        self.assertEqual(cli.sent, [])

    def test_a_record_with_no_known_protocol_is_treated_as_usenet(self):
        for rec in ({"id": 9}, {"id": 9, "protocol": "unknown"}, {"id": 9, "protocol": None}):
            cli = self.client([rec])
            cli.queue_remove = "/queue/9" + Q.format("true", "false")
            with self.assertRaises(T.Abort, msg=rec):
                cli.delete(cli.queue_remove)
            self.assertEqual(cli.sent, [])
        cli = self.client([{"id": 9, "protocol": "torrent"}])
        cli.queue_remove = "/queue/9" + Q.format("true", "false")
        cli.delete(cli.queue_remove)
        self.assertEqual(len(cli.sent), 1)


class MonitorGate(unittest.TestCase):
    def test_the_body_id_must_be_the_paths_id(self):
        cli = gated(gets={"/movie/5": {"id": 6, "monitored": False}})
        cli.safe_actions = True
        self.assertFalse(cli._confirmed_write("PUT", "/movie/5", {"id": 6, "monitored": True}))

    def test_a_movie_path_on_sonarr_is_refused(self):
        cli = gated("sonarr", gets={"/movie/5": {"id": 5, "monitored": False}})
        cli.safe_actions = True
        with self.assertRaises(T.Abort):
            cli.put("/movie/5", {"id": 5, "monitored": True})
        cli = gated("radarr", gets={"/series/5": {"id": 5, "monitored": False, "seasons": []}})
        cli.safe_actions = True
        with self.assertRaises(T.Abort):
            cli.put("/series/5", {"id": 5, "monitored": True, "seasons": []})

    def test_monitored_must_be_true_or_false(self):
        cli = gated(gets={"/movie/5": {"id": 5, "monitored": False}})
        cli.safe_actions = True
        cli.monitor_target = "/movie/5"           # the one title cmd_act checked
        for v in ("yes", 1, None, "true"):
            with self.assertRaises(T.Abort, msg=v):
                cli.put("/movie/5", {"id": 5, "monitored": v})
        cli.put("/movie/5", {"id": 5, "monitored": True})
        self.assertEqual(cli.sent, [("PUT", "/movie/5")])


class FixGate(unittest.TestCase):
    def test_a_post_fix_goes_only_to_its_own_path(self):
        cli = gated("prowlarr")
        cli.safe_actions = True
        cli.fix_writes = ({"method": "POST", "path": "/indexer/testall", "kind": "post", "body": {}},)
        with self.assertRaises(T.Abort):
            cli.post("/applications/sync", {})
        cli.post("/indexer/testall", {})
        self.assertEqual(cli.sent, [("POST", "/indexer/testall")])

    def test_a_field_fix_is_refused_when_the_record_cant_be_read(self):
        cli = gated("prowlarr", gets={"/indexer/3": RuntimeError("HTTP 500")})
        cli.safe_actions = True
        cli.fix_writes = ({"method": "PUT", "path": "/indexer/3", "kind": "field", "read": "/indexer/3",
                           "field": "enable", "value": False},)
        with self.assertRaises(T.Abort):
            cli.put("/indexer/3", {"id": 3, "enable": False})
        self.assertEqual(cli.sent, [])

    def test_fix_only_field_keeps_the_key_set(self):
        cur = {"id": 3, "enable": True, "name": "x"}
        self.assertTrue(T.fix_only_field(cur, dict(cur, enable=False), "enable", False))
        self.assertFalse(T.fix_only_field(cur, dict(cur, enable=False, password="p"), "enable", False))
        self.assertFalse(T.fix_only_field(cur, {"id": 3, "enable": False}, "enable", False))

    def test_a_fields_fix_needs_exactly_one_named_field(self):
        cur = {"id": 3, "fields": [{"name": "a", "value": 1}, {"name": "b", "value": 2}]}
        self.assertTrue(T.fix_only_field(cur, {"id": 3, "fields": [{"name": "a", "value": 5},
                                                                   {"name": "b", "value": 2}]}, "fields.a", 5))
        self.assertFalse(T.fix_only_field(cur, copy.deepcopy(cur), "fields.missing", 5))


class BlockedPathsAndVersion(unittest.TestCase):
    def test_a_blocked_path_with_a_query_string_is_still_blocked(self):
        cli = gated("sonarr")
        cli.blocked_paths = {"/qualitydefinition/update": "v5"}
        for p in ("/qualitydefinition/update", "/qualitydefinition/update?x=1"):
            with self.assertRaises(T.Abort, msg=p):
                cli.put(p, [])
        self.assertEqual(cli.sent, [])

    def test_an_unreadable_version_blocks_writes(self):
        for ver in ("", None, "garbage", "v.x"):
            block, _ = T.version_gate(object(), "radarr", ver)
            self.assertTrue(block, ver)


class NoRetriedWrites(unittest.TestCase):
    def client(self):
        return T.Client("http://127.0.0.1:9", "k" * 32, "radarr", "r", False, retry_waits=[0, 0])

    def test_a_write_is_never_sent_again_after_a_timeout(self):
        cli, calls = self.client(), []

        def boom(req, timeout=None):
            calls.append(req.get_method())
            raise socket.timeout("timed out")
        with mock.patch.object(T._OPENER, "open", boom):
            with self.assertRaises(Exception):
                T.Client.post(cli, "/command", {"name": "RefreshMovie"})
        self.assertEqual(calls, ["POST"])

    def test_a_write_is_never_sent_again_after_a_gateway_error(self):
        for code in (502, 503, 504):
            cli, calls = self.client(), []

            def boom(req, timeout=None):
                calls.append(req.get_method())
                raise urllib.error.HTTPError(req.full_url, code, "bad gateway", {}, io.BytesIO(b""))
            with mock.patch.object(T._OPENER, "open", boom):
                with self.assertRaises(RuntimeError):
                    cli.post("/command", {"name": "RefreshMovie"})
            self.assertEqual(calls, ["POST"], code)

    def test_a_read_is_retried(self):
        cli, calls = self.client(), []

        def boom(req, timeout=None):
            calls.append(req.get_method())
            raise urllib.error.HTTPError(req.full_url, 503, "busy", {}, io.BytesIO(b""))
        with mock.patch.object(T._OPENER, "open", boom), mock.patch.object(T.Client, "_sleep", lambda s: None), \
                mock.patch("builtins.print"):
            with self.assertRaises(RuntimeError):
                cli.get("/movie")
        self.assertEqual(calls, ["GET"] * 3)


class Redaction(unittest.TestCase):
    def test_the_arr_key_is_hidden_even_when_it_matches_no_pattern(self):
        key = "plain-arr-key-zq81"
        T.Client("http://arr.invalid", key, "radarr", "r", False, retry_waits=[])
        self.assertNotIn(key, T.redact(f"failed with {key} in the body"))

    def test_a_mediabrowser_token_is_hidden(self):
        out = T.redact('header MediaBrowser Client="x", Token="sekretvalue1234"')
        self.assertNotIn("sekretvalue1234", out)


class MediaServerCollectionWrites(unittest.TestCase):
    def test_a_collection_write_carries_no_body(self):
        mc = T.MediaServerClient.__new__(T.MediaServerClient)
        mc.dtos, mc.collection_name, mc.collection_ids = {}, "Leaving Soon", {"c" * 32}
        iid = "a" * 32
        self.assertIsNone(mc.write_refusal("POST", f"/Collections/{'c' * 32}/Items", {"Ids": iid}))
        for body in ({"Name": "x"}, {}, []):
            self.assertTrue(mc.write_refusal("POST", f"/Collections/{'c' * 32}/Items", {"Ids": iid}, body), body)
            self.assertTrue(mc.write_refusal("POST", "/Collections", {"Name": "Leaving Soon", "Ids": iid}, body))


if __name__ == "__main__":
    unittest.main()
