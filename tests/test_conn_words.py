"""Test the connection: one vocabulary for every app (arrtool's conn_words: plain sentence, what to do, the exact error
in brackets), a login page said as a web page, an arr's refusal of a row button said with its own words, the page's
Keys row plain first, and an untested Radarr/Sonarr major said up front. No network: fake clients and fake errors."""
import io, os, sys, unittest
from contextlib import redirect_stdout
from types import SimpleNamespace
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
sys.path.insert(0, HERE)
import _testenv  # noqa: E402,F401  each test starts clean (tests/_testenv.py)
import arrtool as T  # noqa: E402
import service as S  # noqa: E402

# the apps a Test reaches: (name in a sentence, kind)
APPS = [("Radarr", "radarr"), ("Sonarr", "sonarr"), ("Prowlarr", "prowlarr"), ("Plex", "plex"),
        ("Jellyfin", "jellyfin"), ("Emby", "emby"), ("Tautulli", "tautulli"), ("Seerr", "seerr"),
        ("Bazarr", "bazarr"), ("SABnzbd", "sab"), ("qBittorrent", "qbit"), ("Transmission", "transmission"),
        ("Deluge", "deluge"), ("rTorrent", "rtorrent"), ("NZBGet", "nzbget")]
URL = "http://someone:hunter2secret@apps.test:1234"

# failure class -> (the client's error, the start of the sentence for an app with a key, for one with a login)
CLASSES = {
    "unset": ("environment variable X_KEY (the key) is not set", "No key for {a} is saved yet",
              "No login for {a} is saved yet"),
    "refused": ("GET /system/status: HTTP 401 Unauthorized", "{a} refused the key.",
                "{a} refused the user name or password."),
    "down": ("<urlopen error [Errno 111] Connection refused>", "Nothing answered at http://apps.test:1234.", None),
    "timeout": ("<urlopen error timed out>", "{a} didn't answer in time at http://apps.test:1234.", None),
    "dns": ("<urlopen error [Errno -2] Name or service not known>", "The host name in http://apps.test:1234 wasn't "
            "found", None),
    "webpage": ("GET /api: got a web page, not JSON. A login page or a reverse proxy is answering: point the url at "
                "the app itself", "A web page answered at http://apps.test:1234, not {a}'s API", None),
    "notfound": ("GET /api: HTTP 404", "Something answered at http://apps.test:1234, but not {a}'s API.", None),
    "apperror": ("GET /api: HTTP 500 boom", "{a} answered with an error of its own.", None),
    "unknown": ("fault -506: method not found", "{a} didn't pass the test, for a reason Optimizearr doesn't "
                "recognize.", None),
}


class Vocabulary(unittest.TestCase):
    def test_a_gateway_timeout_is_the_proxy_sentence_not_a_timeout(self):
        w = T.conn_words("Radarr", "GET /api/v3/system/status: HTTP 504 Gateway Timeout", URL, "radarr")
        self.assertTrue(w.startswith("Radarr is starting up, or a proxy in front of it can't reach it"), w)
        self.assertTrue(T.conn_words("Radarr", "<urlopen error timed out>", URL, "radarr")
                        .startswith("Radarr didn't answer in time"))

    def test_one_sentence_shape_per_class_for_every_app(self):
        for cls, (err, key_start, login_start) in CLASSES.items():
            for name, kind in APPS:
                with self.subTest(cls=cls, app=kind):
                    w = T.conn_words(name, err, URL, kind)
                    login = kind in T.CONN_LOGIN_KINDS
                    start = (login_start if login and login_start else key_start).format(a=name)
                    self.assertTrue(w.startswith(start), w)
                    self.assertTrue(w.endswith(")"), w)                    # the exact error closes it
                    self.assertNotIn("hunter2secret", w)                    # never a login from the address
                    self.assertNotIn("someone", w)
                    plain = w[:w.rindex(" (")]
                    self.assertNotIn("Errno", plain)                        # the plain part has no raw text
                    self.assertNotIn("urlopen", w)

    def test_the_exact_status_code_stays(self):
        for code in ("401", "403", "404", "500", "502"):
            w = T.conn_words("Radarr", f"GET /system/status: HTTP {code} x", URL, "radarr")
            self.assertIn(f"HTTP {code}", w)
        self.assertIn("(Settings → General → API Key)", T.conn_words("Radarr", "HTTP 401", URL, "radarr"))

    def test_a_qbittorrent_403_login_names_its_ban(self):
        w = T.conn_words("qBittorrent", "qBittorrent login refused (HTTP 403); not retried", URL, "qbit")
        self.assertIn("may have banned this address", w)
        self.assertIn("(qBittorrent login refused (HTTP 403); not retried)", w)

    def test_a_long_error_is_cut_without_an_open_bracket(self):
        w = T.conn_words("Radarr", "HTTP 500 (" + "x" * 400, URL, "radarr")
        self.assertEqual(w.count("("), w.count(")"))

    def test_the_page_splits_the_plain_words_from_the_exact_error(self):
        w = T.conn_words("Radarr", "<urlopen error [Errno 111] Connection refused>", "http://radarr:7878", "radarr")
        h = S.conn_test_html(f"radarr API key failed the test: {w}", lib="radarr")
        self.assertLess(h.index("class=errp"), h.index("class=errd"))
        self.assertIn("Is Radarr running", h[:h.index("class=errd")])
        self.assertIn("[Errno 111] Connection refused", h[h.index("class=errd"):])
        self.assertIn("href='/settings?tab=libraries#lib-radarr'", h)          # the address is what to check


class FakeResp:
    def __init__(self, raw):
        self.raw = raw

    def read(self, n=-1):
        return self.raw

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False


class TestKey(unittest.TestCase):
    KEY = "k" * 32

    def test_a_login_page_is_a_web_page_never_a_json_error(self):
        c = {"connection": {"method": "static"}, "instances": {},
             "seerr": {"url": "http://seerr.test:5055", "api_key_env": "SEERR_API_KEY"}}
        page = SimpleNamespace(open=lambda *a, **k: FakeResp(b"<!DOCTYPE html><html><title>Sign in</title></html>"))
        with mock.patch.dict(os.environ, {"SEERR_API_KEY": self.KEY}), mock.patch.object(T, "_SIDE_OPENER", page):
            res = T.test_key(mock.Mock(c=c), "SEERR_API_KEY")
        self.assertFalse(res[0][1])
        self.assertTrue(res[0][2].startswith("A web page answered at http://seerr.test:5055, not Seerr's API"),
                        res[0][2])
        self.assertNotIn("Expecting value", res[0][2])
        self.assertNotIn(self.KEY, res[0][2])

    def arr(self, reply):
        class Fake:
            def __init__(self, base, key, *a, **k):
                pass

            def get(self, path):
                if isinstance(reply, Exception):
                    raise reply
                return reply
        c = {"connection": {"method": "static"}, "decisions": {},
             "instances": {"radarr": {"url": "http://radarr.test:7878", "api_key_env": "RADARR_API_KEY",
                                      "app": "radarr"}}}
        with mock.patch.dict(os.environ, {"RADARR_API_KEY": self.KEY}), mock.patch.object(T, "Client", Fake):
            return T.test_key(mock.Mock(c=c), "RADARR_API_KEY")[0]

    def test_an_untested_major_is_said_by_test(self):
        major = T.TESTED_MAJOR["radarr"] + 1
        label, ok, msg = self.arr({"appName": "Radarr", "version": f"{major}.0.1"})
        self.assertTrue(ok)
        self.assertIn(f"Radarr {major}.0.1 answered. Optimizearr was tested with Radarr {major - 1}", msg)
        self.assertIn("(decisions.allow_untested_arr_versions)", msg)
        _, ok, msg = self.arr({"appName": "Radarr", "version": f"{major - 1}.0"})
        self.assertEqual(msg, f"Radarr {major - 1}.0 answered")

    def test_holyarrs_is_said_by_test(self):
        _, ok, msg = self.arr({"appName": "Radarr", "version": "5.0.99.0", "instanceName": "HolyArrs"})
        self.assertIn("This is HolyArrs, not Radarr", msg)

    def test_a_wrong_app_names_both(self):
        _, ok, msg = self.arr({"appName": "Sonarr", "version": "4.0"})
        self.assertFalse(ok)
        self.assertTrue(msg.startswith("http://radarr.test:7878 is Sonarr 4.0, not Radarr. Fix this library's address."))

    def test_a_refused_key_names_the_app_and_the_code(self):
        _, ok, msg = self.arr(RuntimeError("GET /system/status: HTTP 403 Forbidden"))
        self.assertTrue(msg.startswith("Radarr refused the key."), msg)
        self.assertIn("HTTP 403", msg)

    def test_a_client_test_says_the_same(self):
        c = {"deluge": {"url": "http://deluge.test:8112", "pass_env": "DELUGE_PASS"}}
        out = io.StringIO()
        with mock.patch.object(T, "dl_client_answer", side_effect=T.TorrentClientError(
                "Deluge login failed (wrong password?); not retried")), redirect_stdout(out):
            rc = T.cmd_test_client(mock.Mock(c=c), SimpleNamespace(kind="deluge"))
        self.assertEqual(rc, 1)
        self.assertIn("FAILED Deluge connection: Deluge refused the user name or password.", out.getvalue())
        self.assertIn("TEST KEY: FAILED deluge", out.getvalue())


class ActRefusal(unittest.TestCase):
    def test_an_arr_400_is_a_stop_line_with_its_message(self):
        err = RuntimeError('POST /command: HTTP 400 [{"propertyName": "MovieIds", "errorMessage": "Movie 9 does not '
                           'exist"}]')
        with mock.patch.object(T, "cmd_act_send", side_effect=err):
            with self.assertRaises(T.Abort) as cm:
                T.cmd_act(None, SimpleNamespace(instance="radarr", do="search"))
        self.assertEqual(str(cm.exception), "radarr refused it: Movie 9 does not exist (POST /command: HTTP 400)")
        err = RuntimeError("POST /command: HTTP 500 Internal Server Error")
        with mock.patch.object(T, "cmd_act_send", side_effect=err):
            with self.assertRaises(T.Abort) as cm:
                T.cmd_act(None, SimpleNamespace(instance="radarr", do="search"))
        self.assertIn("radarr answered with an error of its own", str(cm.exception))

    def test_a_failure_after_an_earlier_write_says_part_went_through(self):
        # Unblock and search: the unblock is accepted, then the search is refused: never "refused it" alone
        def send(model, args):
            T._ActJournal.sent_ok.append("DELETE /blocklist/12")
            raise RuntimeError("POST /command: HTTP 400 Bad Request")
        with mock.patch.object(T, "cmd_act_send", side_effect=send):
            with self.assertRaises(T.Abort) as cm:
                T.cmd_act(None, SimpleNamespace(instance="radarr", do="unblock"))
        msg = str(cm.exception)
        self.assertTrue(msg.startswith("Part of it went through: 1 change was made first"), msg)
        self.assertIn("then radarr refused the next one", msg)
        # the next run starts with none sent
        with mock.patch.object(T, "cmd_act_send", side_effect=RuntimeError("POST /command: HTTP 400 x")):
            with self.assertRaises(T.Abort) as cm:
                T.cmd_act(None, SimpleNamespace(instance="radarr", do="search"))
        self.assertTrue(str(cm.exception).startswith("radarr refused it"), str(cm.exception))

    def test_act_journal_counts_only_accepted_writes(self):
        import tempfile, os
        with tempfile.TemporaryDirectory() as d:
            T._ActJournal.sent_ok = []
            j = T._ActJournal(os.path.join(d, "j.jsonl"), "Unblock")
            j.write("radarr", "DELETE", "/blocklist/12", None, phase="attempt")
            j.write("radarr", "DELETE", "/blocklist/12", None, phase="ok")
            j.write("radarr", "GET", "/blocklist", None, phase="ok")
            j.write("radarr", "POST", "/command", None, phase="error", error="HTTP 400")
            self.assertEqual(T._ActJournal.sent_ok, ["DELETE /blocklist/12"])

    def test_no_answer_after_the_delete_says_so(self):
        # Replace file: the file is deleted, then the search gets no answer. The owner must learn the file is gone
        import tempfile, os
        d = tempfile.mkdtemp()
        self.addCleanup(__import__("shutil").rmtree, d, True)
        def send(steps):
            def run(model, args):
                j = T._ActJournal(os.path.join(d, "j.jsonl"), "Replace")
                for m, p, ph in steps:
                    j.write("radarr", m, p, None, phase="attempt")
                    j.write("radarr", m, p, None, phase=ph)
                raise TimeoutError("timed out")
            with mock.patch.object(T, "cmd_act_send", side_effect=run):
                with self.assertRaises(T.Abort) as cm:
                    T.cmd_act(None, SimpleNamespace(instance="radarr", do="file-delete"))
            return str(cm.exception)
        delete = ("DELETE", "/moviefile/5", "ok")
        msg = send([delete, ("POST", "/command", "unknown")])
        self.assertTrue(msg.startswith("Part of it went through: 1 change was made first"), msg)
        self.assertIn("may or may not have done the next one", msg)
        self.assertIn("the rest was not sent", send([delete]))              # a read in between failed
        self.assertIn("may or may not have done it", send([("POST", "/command", "unknown")]))

    def said(self, err, sent=()):
        def send(model, args):
            T._ActJournal.sent_ok.extend(sent)
            raise err
        with mock.patch.object(T, "cmd_act_send", side_effect=send):
            with self.assertRaises(T.Abort) as cm:
                T.cmd_act(None, SimpleNamespace(instance="radarr", do="search"))
        return str(cm.exception)

    def test_a_login_page_a_cut_answer_and_a_redirect_are_stop_lines(self):
        """1.1.8: they ended the run as "an error inside Optimizearr itself\""""
        page = T.BadAnswer(T.not_json_hint("POST", "/command", b"<html>Sign in</html>"))
        self.assertRegex(self.said(page), r"got a web page, not JSON\..*Nothing was changed\Z")
        self.assertRegex(self.said(page, ["DELETE /blocklist/1"]), r"\APart of it went through.*The rest was not sent\Z")
        cut = T.UnclearAnswer("POST /command: the answer is cut short or can't be read: '{'")
        self.assertRegex(self.said(cut), r"\Aradarr didn't answer clearly, so it may or may not have done it: look in radarr")
        self.assertIn("radarr refused it: PUT redirected",
                      self.said(RuntimeError("PUT /movie/1: HTTP 302 PUT redirected to http://x/login; refused")))

    def test_the_app_that_failed_is_named_not_the_library(self):
        self.assertTrue(self.said(T.UnclearAnswer("Seerr: no answer on /api/v1/request/1")).startswith("Seerr didn't"))
        self.assertTrue(self.said(RuntimeError("Seerr: HTTP 500 on /api/v1/request/1")).startswith("Seerr answered"))

    def test_other_errors_pass_through(self):
        for err in (ConnectionError("POST /command: reset"), T.Abort("radarr: not a library in the config")):
            with mock.patch.object(T, "cmd_act_send", side_effect=err):
                with self.assertRaises(type(err)):
                    T.cmd_act(None, SimpleNamespace(instance="radarr", do="search"))


class Versions(unittest.TestCase):
    def test_version_words(self):
        m = T.TESTED_MAJOR["sonarr"]
        self.assertEqual(T.version_words("sonarr", f"{m}.1"), (None, None))
        w, key = T.version_words("sonarr", f"{m + 1}.0")
        self.assertIn(f"tested with Sonarr {m}", w)
        self.assertEqual(key, "decisions.allow_untested_arr_versions")
        self.assertEqual(T.version_words("sonarr", f"{m + 1}.0", allowed=[f"sonarr {m + 1}"]), (None, None))
        self.assertIn("Apps only", T.version_words("lidarr", "2.0")[0])
        self.assertIn("didn't report a version", T.version_words("radarr", "")[0])

    def test_the_libraries_row_says_an_untested_major(self):
        major = T.TESTED_MAJOR["radarr"] + 1
        view = {"instances": {"lib": "http://lib:7878"}, "static": True, "ladders": ["standard"],
                "modes": {"lib": {"mode": "protect", "app": "radarr", "score_profiles": []}},
                "versions": {"lib": {"version": f"{major}.0.1", "holyarrs": False}}}
        out = S.render_settings([], True, tab="libraries", view=view)
        row = out[out.index("<tr id='lib-lib'>"):]
        row = row[:row.index("</tr>")]
        self.assertIn(f"Optimizearr was tested with Radarr {major - 1}, so it reads this library but changes "
                      "nothing in it", row)
        self.assertIn("title='Config file: decisions.allow_untested_arr_versions'", row)     # on hover (7.2)
        self.assertIn("<small class=mut>(set in the config file)</small>", row)
        with mock.patch.object(S, "ALLOWED_VERSIONS_FN", lambda: (f"radarr {major}",)):
            out = S.render_settings([], True, tab="libraries", view=view)
        self.assertNotIn("Optimizearr was tested with", out)


if __name__ == "__main__":
    unittest.main()
