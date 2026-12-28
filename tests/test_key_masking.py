"""1.2.1: no key or password in an error's text. A key variable that ends in a line break, and a login typed into an app's
address, stood readable in Python's own errors ("Invalid header value b'...'", "nonnumeric port: '...'"): on pages, in
/api/status, in logs, state files, alerts and the support bundle. Every key and password here is made up.
Run: python3 -m unittest tests.test_key_masking -v"""
import argparse, contextlib, csv, http.client, http.server, io, json, os, re, subprocess, sys, time, unittest, urllib.error, urllib.request, zipfile
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.dirname(HERE))
import _testenv  # noqa: E402,F401  each test starts clean (tests/_testenv.py)
import arrtool as T  # noqa: E402
import service as S  # noqa: E402
import test_access_and_bundle as A  # noqa: E402

KEY = "PlxPlant_9dKq3Rt7Wm"
PW = "Hunter_madeup77"
LOGIN_URL = f"http://bob:{PW}@plexbox"


def clear_logins(case):
    was = set(T.CONFIG_URL_LOGINS)
    T.CONFIG_URL_LOGINS.clear()
    case.addCleanup(lambda: (T.CONFIG_URL_LOGINS.clear(), T.CONFIG_URL_LOGINS.update(was)))


class Redact(unittest.TestCase):
    def test_pythons_own_errors(self):
        """with nothing registered: the shape alone is enough, also cut short and whatever is in the value"""
        for text in (f"Invalid header value b'{KEY}\\r'", f"Invalid header value b\"{KEY}'x\\r\\n\"", f"Invalid header value b'{KEY}",
                     f"nonnumeric port: '{PW}@plexbox'", f"nonnumeric port: '{PW} two words@plexbox'", f"nonnumeric port: '{PW}",
                     f"unknown url type: 'bob:{PW}@plexbox/library'"):
            out = T.redact(f"Plex /x: {text}; the last snapshot is kept")
            self.assertNotIn(KEY[:8], out, text)
            self.assertNotIn(PW[:8], out, text)
            self.assertNotIn("two words", out)
            self.assertTrue(out.startswith("Plex /x: "), out)
        self.assertEqual(T.redact("unknown url type: 'ftps://host/x'"), "unknown url type: 'ftps://host/x'")

    def test_every_spelling_of_a_known_key(self):
        key = "Ab'9 d/K&q\"3\\Rt\u00e97"
        T.add_secret(key + "\r\n")
        import html, urllib.parse as u
        for shown in (key, repr(key), repr(key.encode()), repr(key.encode("latin-1")), json.dumps(key), html.escape(key),
                      u.quote(key), u.quote(key, safe=""), u.quote_plus(key)):
            self.assertEqual(T.redact(f"x {shown} y").strip("x y'\"b"), "[redacted]", shown)

    def test_a_pattern_never_leaves_the_end_of_a_known_key(self):
        T.add_secret("firsthalf&secondhalf")
        self.assertNotIn("secondhalf", T.redact("GET /api?apikey=firsthalf&secondhalf"))


class AppsOwnWords(unittest.TestCase):
    """an app's error answer quotes addresses and, now and then, the request: hidden before the text is cut"""
    HEX = "0123456789abcdef0123456789abcdef01234567"
    SHAPES = (f"https://t.example/dl.php?id=1&passkey={KEY}", f"https://t.example/dl.php?id=1&torrent_pass={KEY}",
              f"https://t.example/rss?rsskey={KEY}", f"https://t.example/dl?authkey={KEY}", f"https://n.example/getnzb/a?i=12&r={KEY}",
              f"https://t.example/download/123/{KEY}/x.torrent", f"https://t.example/dl/{HEX}/x", f"udp://t.example:6969/{KEY}/announce",
              f"https://t.example/dl?a=1\\u0026r={KEY}", f"https:\\/\\/t.example\\/{KEY}", f"https://bob:{KEY}@t.example/{KEY}",
              f"https://[fd00::1]:80/{KEY}", f"https://t.example/a[1]/{KEY}", f"magnet:?xt=urn:btih:1&tr=https%3A%2F%2Ft%2F{KEY}")

    def test_addresses_down_to_the_host(self):
        for u in self.SHAPES:
            for text in (f"failed: [500] [GET] at [{u}] again", f"failed: {u} again"):
                out = T.app_words(text)
                self.assertNotIn(KEY, out)
                self.assertNotIn(self.HEX[:28], out)
                self.assertTrue(out.startswith("failed: ") and out.endswith(" again"), out)
                self.assertIn("magnet:" if "magnet" in u else "fd00::1" if "fd00" in u else "t.example" if "t.example" in u else "n.example", out)
        for same in ("Unable to connect to http://qbit:8080", "see http://h:80/ or b", "HTTP 400: no / yes?"):
            self.assertEqual(T.app_words(same), same)
        for name in ("passkey", "torrent_pass", "rsskey", "authkey"):                # the second net: no address around it
            self.assertEqual(T.redact(f"id=1&{name}={KEY}&x=2"), f"id=1&{name}=[redacted]&x=2")
        t = time.monotonic()
        T.app_words("https://a]" * 2000 + "http:" * 2000)
        self.assertLess(time.monotonic() - t, 5)

    def test_the_later_steps_never_keep_a_trackers_key_from_being_seen(self):
        """1.2.10: the word "announce" stood in the part that the ; step takes away, so the encoded address beside it stayed"""
        self.assertNotIn("madeupKEY", T.app_words("udp%3A%2F%2Ft.example%2FmadeupKEY,https://h.example;a=%2Fannounce"))

    # app_words' first step as it was up to 1.2.9, kept here to compare with
    OLD_RX = re.compile(r"(?i)(\b(?:https?|udp|wss?|ftps?):(?:\\?/){2}(?:\[[^\]\s]*\]|[^\s/?#\"'<>\\\]])*|\bmagnet:)"
                        r"(?:\\?/|[?#])(?:[^\s\"'<>\\\]]|\\u[0-9a-f]{4}|\\/|\](?=[\w/&=%.~-]))+")

    def test_what_follows_a_semicolon_after_the_host(self):
        """1.2.10 (110)"""
        for u in (f"https://t.example;jsessionid={KEY}", f"https://t.example;a=1;jsessionid={KEY}/x?y=1", f"https://t.example:80;{KEY}",
                  f"https://[fd00::1]:80;s={KEY}", f"https://bob:{KEY}@t.example;s={KEY}", f"https://bob:{KEY};x@t.example;s={KEY}", f"https://t.example;a[1]={KEY}",
                  f"https:\\/\\/t.example;s={KEY}\\/b"):
            for text in (f"failed: [GET] at [{u}] again", f"failed: {u} again"):
                out = T.app_words(text)
                self.assertNotIn(KEY, out)
                self.assertTrue(out.startswith("failed: ") and out.endswith(" again"), out)
                self.assertIn("fd00::1" if "fd00" in u else "t.example", out)
        self.assertNotIn("ab", T.app_words("failed: https://:ab;cd@host again"))          # a login with no name
        for same in ("see https://qbit:8080; then", "http://a;", "a;b=c"):
            self.assertEqual(T.app_words(same), same)

    def test_no_bracket_is_left_over(self):
        T.add_secret(KEY)
        self.assertEqual(T.app_words(f"at [https://t.example/dl?x={KEY}] again"), "at [https://t.example/[address hidden]] again")

    def test_it_never_shows_more_than_before(self):
        """all it shows was shown before, in the same order: over the shapes and some thousand made-up texts"""
        import random
        rnd, mark = random.Random(110), "[address hidden]"
        bits = ["http://", "https://", "udp:\\/\\/", "magnet:", "a.example", "[fd00::1]", ":80", "/", "\\/", "?", "#", ";", "]", "[", "&k=",
                "\\u0026", " ", "'", '"', "<", "@", KEY, "[redacted]", "x", ";s=", "]]", mark]
        texts = [f"at [{u}] x" for u in self.SHAPES] + ["".join(rnd.choices(bits, k=rnd.randint(2, 14))) for _ in range(20000)]
        for text in texts:
            rest = iter(self.OLD_RX.sub(r"\1/[address hidden]", T.redact(text)).replace(mark, "\0"))
            new = T.app_words(text).replace(mark, "\0").replace("/\0", "")
            self.assertTrue(all(c in rest for c in new.replace("\0", "")), text)
        for text in ("https://a;" * 2000, "[redacted]" * 2000, "https://" + "a" * 20000, "https://" + "[a]" * 9000):
            t = time.monotonic()
            T.app_words(text)
            self.assertLess(time.monotonic() - t, 5, text[:20])

    def client(self, answer, code=500, raw=None, version=None):
        class App(http.server.BaseHTTPRequestHandler):
            def do_GET(self):
                self.rfile.read(int(self.headers.get("Content-Length") or 0))
                body = raw if raw is not None else json.dumps(answer).encode()
                self.send_response(code)
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)
            do_POST = do_GET

            def log_message(self, *a):
                pass
        srv = http.server.HTTPServer(("127.0.0.1", 0), App)
        _testenv.serve(srv)
        self.addCleanup(srv.server_close)
        self.addCleanup(srv.shutdown)
        return T.Client(f"http://127.0.0.1:{srv.server_address[1]}", KEY, "radarr", "radarr", False, retry_waits=[])

    def said(self, cli, do):
        with self.assertRaises((RuntimeError, ConnectionError)) as c:
            do(cli)
        return c.exception

    def test_a_refused_request(self):
        for u in self.SHAPES:
            e = self.said(self.client([{"errorMessage": f"Unable to connect: [GET] at [{u}]"}], 400), lambda c: c.get("/x"))
            for out in (str(e), T.fix_refused("Prowlarr", e), T.fix_refused("Prowlarr", RuntimeError(
                    f'POST /indexer/test: HTTP 400 [{{"errorMessage": "at [{u}]"}}]'))):
                self.assertNotIn(KEY, out)
                self.assertNotIn(self.HEX[:28], out)
            self.assertIn("Unable to connect", T.fix_refused("Prowlarr", e))

    def test_a_key_is_hidden_before_the_cut(self):
        """the app echoes the key it was sent, just where the text is cut"""
        T.add_secret(KEY)
        for pad in (380, 390, 399):
            e = self.said(self.client(None, raw=b"x" * pad + KEY.encode() + b" end"), lambda c: c.get("/x"))
            self.assertNotIn(KEY[:3], str(e))
        for pad in (110, 118):
            e = self.said(self.client(None, 200, raw=b"x" * pad + KEY.encode() + b" end"), lambda c: c.get("/x"))
            self.assertIn("not JSON", str(e))
            self.assertNotIn(KEY[:3], str(e))
            with self.assertRaises(RuntimeError) as c:
                T.write_answer("POST", "/x", b"[" + b"x" * pad + KEY.encode(), "", json_only=True)
            self.assertNotIn(KEY[:3], str(c.exception))
        with mock.patch.object(T._OPENER, "open", side_effect=http.client.BadStatusLine("x" * 190 + KEY)):
            self.assertNotIn(KEY[:3], str(self.said(self.client(None), lambda c: c.get("/x"))))
        m = argparse.Namespace(c={"instances": {}, "sab": {"url": "http://sab.example", "api_key_env": "SAB_KEY"}})
        with mock.patch.object(T.SideClient, "get", return_value={"error": "x" * 90 + KEY}), \
                mock.patch.dict(os.environ, {"SAB_KEY": KEY}), mock.patch.object(T, "conn_words", side_effect=lambda a, t, *b: t):
            _, ok, why = T.test_key(m, "SAB_KEY")[0]
        self.assertFalse(ok)
        self.assertIn("SABnzbd: xxx", why)
        self.assertNotIn(KEY[:3], why)

    def test_rtorrents_fault(self):
        """its fault text can quote a tracker's address, or a key just where the text is cut"""
        import xmlrpc.client
        import test_dl_writes as W
        T.add_secret(KEY)
        for said in ("x" * 94 + KEY, f"Could not add https://t.example/{'a' * 30}/announce/{self.HEX}"):
            raw = xmlrpc.client.dumps(xmlrpc.client.Fault(-503, said), methodresponse=True).encode()
            with self.assertRaises(T.TorrentClientError) as c:
                W.rt_client(lambda req: W.DL.FakeResp(raw)).call("system.client_version")
            self.assertIn("fault -503: ", str(c.exception))
            self.assertNotIn(KEY[:3], str(c.exception))
            self.assertNotIn(self.HEX[:8], str(c.exception))

    def test_a_redirects_address(self):
        to = f"http://sso.example/login?back=1&apikey={KEY}"
        self.assertNotIn(KEY, T.not_json_hint("GET", "/x", b"<html>", to))
        with self.assertRaises(urllib.error.HTTPError) as c:
            T._NoWriteRedirect().redirect_request(
                urllib.request.Request("http://arr.example/x", method="POST"), None, 302, "Found", {}, to)
        self.assertIn("redirected to http://sso.example/login", str(c.exception))
        self.assertNotIn(KEY, str(c.exception))


class KeysAsRead(unittest.TestCase):
    CFG = {"connection": {"method": "local"}, "plex": {"url": "http://plexbox"},
           "prowlarr": {"url": "http://p", "api_key_env": "PROWLARR_KEY"},
           "qbit": {"url": "http://q", "user_env": "QB_USER", "pass_env": "QB_PASS"},
           "notify": {"targets": [{"type": "ntfy", "url_env": "NTFY_URL", "token_env": "PATH"}]}}

    def test_white_space_around_a_key_goes(self):
        env = {"PLEX_TOKEN": KEY + "\r\n", "PROWLARR_KEY": " " + KEY + "2\n", "QB_USER": "bob\n", "QB_PASS": " my pass \r\n",
               "NTFY_URL": "https://ntfy.example/made-up-topic\n", "PATH": "/bin\n", "OTHER": "x\n"}
        T.clean_key_env(self.CFG, env)
        self.assertEqual(env, {"PLEX_TOKEN": KEY, "PROWLARR_KEY": KEY + "2", "QB_USER": "bob",
                               "QB_PASS": " my pass ",           # a space may be the password's own
                               "NTFY_URL": "https://ntfy.example/made-up-topic", "PATH": "/bin\n", "OTHER": "x\n"})

    def test_a_run_and_the_service_both_do_it(self):
        with mock.patch.dict(os.environ, {"PLEX_TOKEN": KEY + "\r"}):
            T.apply_saved_keys(self.CFG, "/nowhere/instances.json")
            self.assertEqual(os.environ["PLEX_TOKEN"], KEY)
            os.environ["PLEX_TOKEN"] = KEY + "\n"
            S.register_targets(self.CFG)
            self.assertEqual(os.environ["PLEX_TOKEN"], KEY)
        with mock.patch.dict(os.environ, {"HOOK": "https://hook.example/made-up\n"}):
            self.assertEqual(S.target_url({"type": "webhook", "url_env": "HOOK"}), "https://hook.example/made-up")


class LoginInAnAddress(unittest.TestCase):
    def setUp(self):
        clear_logins(self)

    def test_which_addresses_hold_one(self):
        for url, pw in ((LOGIN_URL, PW), (f"http://bob:{PW}@h:8080/x", PW), ("http://bob:a/b@c@h", "a/b@c"), (f"bob:{PW}@h", PW),
                        (f"HTTPS://:{PW}@h", PW), (f"http://bob:{PW}@[fd00::1]:80/x", PW), ("scgi://bob:12345x@h:5000", "12345x")):
            self.assertEqual(T.url_password(url), pw, url)
        for url in ("http://h", "http://h:8080", "http://h:8080/a@b", "http://[fd00::1]:80/x", "http://[fd00::1]:80/a@b", "http://[fd00::1]/a@b", "http://bob@h", "", None, 5):
            self.assertIsNone(T.url_password(url), url)

    def test_the_config_names_the_setting_never_the_password(self):
        note = T.url_login_note({"plex": {"url": LOGIN_URL}, "bazarr": [{"url": "http://b"}, {"url": f"http://x:{PW}2@b"}],
                                 "instances": {"radarr": {"discovery_url": f"http://y:{PW}3@r"}}, "_note": "mail: me@home"})
        self.assertTrue(note.startswith("plex.url, bazarr[1].url, instances.radarr.discovery_url in the config: "), note)
        self.assertNotIn("Hunter", note)
        self.assertNotIn("Hunter", T.redact(f"{PW} {PW}2 {PW}3"))
        self.assertEqual(T.url_login_note({"plex": {"url": "http://plexbox:32400"}}), "")

    def test_a_page_and_json_show_the_address_without_it(self):
        T.config_url_logins({"x": {"url": "http://bob:it's<a>\"b\"@h:80/x"}})
        self.assertEqual(S._e("at http://bob:it's<a>\"b\"@h:80/x, me@home"), "at http://h:80/x, me@home")
        self.assertEqual(T.without_url_logins(json.dumps("http://bob:it's<a>\"b\"@h:80/x")), '"http://h:80/x"')

    def test_a_report_keeps_the_address_without_it(self):
        base = f"http://bob:{PW}@lidarrbox/api/v3"
        T.config_url_logins({"x": {"url": base}})
        cli = mock.Mock()
        cli.get.side_effect = RuntimeError("down")
        r = T.other_arr_read("lidarr", "lidarr", base, "0" * 32, make_client=lambda *a: cli)
        self.assertEqual(r["ui"], "http://lidarrbox")

    def test_doctors_lines(self):
        """a short password too: under 8 characters none is registered, so only the address without its login hides it"""
        for pw in (PW, "abc", "a/b@c"):
            url = f"http://bob:{pw}@arrbox:7878"
            c = {"instances": {"radarr": {"app": "radarr", "mode": "protect", "url": url, "api_key_env": "RK"}},
                 "connection": {"method": "static"}, "cloudflare": {"url": url}}
            T.config_url_logins(c)
            m = argparse.Namespace(c=c, inst=c["instances"].get, protected=lambda n: True, probe_waits=[])
            with mock.patch.dict(os.environ, {"RK": "0" * 32}), mock.patch.object(T.Client, "get", side_effect=ConnectionError("down")), \
                    contextlib.redirect_stdout(io.StringIO()) as out, contextlib.redirect_stderr(out), \
                    contextlib.suppress(SystemExit, T.Abort):
                T.connect(m)
            self.assertEqual(m.connect_urls, {"radarr": "http://arrbox:7878"})
            line = T.unreachable_hint(m, "radarr")
            self.assertIn("at http://arrbox:7878", line)
            self.assertNotIn(f":{pw}@", line + out.getvalue())
            with mock.patch("socket.create_connection", side_effect=AssertionError("sent")), \
                    self.assertRaises(T.UrlLoginError):
                T.cloudflare_stats(url)
            with mock.patch("socket.create_connection", side_effect=AssertionError("sent")), \
                    self.assertRaises(T.UrlLoginError):
                T.detect_get(url)

    def test_what_an_older_version_saved(self):
        """nothing registered, the address no longer in the config: as text, and inside a JSON or CSV answer that stays whole"""
        said = [f"nonnumeric port: '{PW}@plexbox'", f"Invalid header value b'{KEY}\\r'", f"Invalid header value b\"{KEY}'x\\r\\n\"",
                f"nonnumeric port: '{PW}", f"Invalid header value b\"{KEY}'x", f"at http://bob:{PW}@plexbox:32400/x", f"at http://:{PW}@plexbox",
                f"unknown url type: 'bob:{PW}@plexbox'",
                # 1.2.8 (107): a password with a quote in it, and an address cut before its @
                f"unknown url type: 'ftps://bob:x\"{PW}@plexbox/library'", f"at http://bob:{PW}"]
        for x in said:
            text = f"Plex: {x}"
            page = S._e(text)
            doc = json.dumps({"a": text, "b": ["after", text]}, indent=1)
            back = json.loads(T.shown(doc, written=True))
            self.assertEqual(back["b"][0], "after")
            row = io.StringIO()
            csv.writer(row).writerow([text, "after"])
            line = T.shown(row.getvalue(), written=True)
            self.assertEqual(next(csv.reader([line]))[1:], ["after"], x)             # 1.2.8: the next columns stay, whatever was cut
            for shown in (page, back["a"], back["b"][1], line):
                self.assertNotIn(PW, shown, x)
                self.assertNotIn(KEY, shown, x)
                self.assertTrue(shown.lstrip('"').startswith("Plex: "), shown)
        for cut in ("x nonnumeric port: ", "x Invalid header value ", "x Invalid header value b", "x unknown url type: "):
            doc = {"a": cut, "b": ["y@z", cut], "c": f"nonnumeric port: '{PW}@h'"}       # cut right there: the answer stays whole
            self.assertEqual(json.loads(T.shown(json.dumps(doc), written=True)), dict(doc, c="nonnumeric port: [redacted]"))
        for same in ("http://h:8080/a@b", "http://h/x:y@z", "mail me@home", "see http://a:80 or b@c", "http://[fd00::1]:80/a@b",
                     "http://host:port, http://HOST:PORT/x or http://a:{port}", "http://h:8989", "at http://h:8989, then", "http://h:8989.",
                     "`http://h:8989`", "http://h:8989&#39;", "[http://h:8989]"):
            self.assertEqual(T.shown(same), same)
            self.assertEqual(T.shown(json.dumps([same, "x@y"]), written=True), json.dumps([same, "x@y"]))
        t = time.monotonic()
        T.shown("://a:b" * 40000 + "@", written=True)
        T.shown("[" + '"://a:b \\\\ nonnumeric port: ", ' * 40000 + "0]", written=True)
        self.assertLess(time.monotonic() - t, 20)
        # a string nothing is hidden in stays as it was written, beside one that changes
        doc = '{"a": "caf\\u00e9 \\/ x", "b": "http://bob:%s"}' % PW
        self.assertEqual(T.shown(doc, written=True), '{"a": "caf\\u00e9 \\/ x", "b": "http://[redacted]"}')

    def test_nothing_is_sent_and_the_words_dont_repeat_it(self):
        for op in (T._OPENER, T._SIDE_OPENER, T._PLEX_OPENER, T.named_opener()):
            for url in (LOGIN_URL, f"http://bob:{PW}@plexbox:32400", "http://bob:pw/x@plexbox", "https://bob@plexbox"):
                with mock.patch("socket.create_connection", side_effect=AssertionError("sent")), \
                        self.assertRaises(T.UrlLoginError) as e:
                    op.open(url, timeout=1)
                self.assertEqual(str(e.exception), T.URL_LOGIN_WORDS)
        for url in ("http://plexbox:32400/a@b", "http://[::1]:1/x", "http://[::1]/x", "http://plexbox/?q=a@b:c"):
            with mock.patch("socket.create_connection", side_effect=ConnectionRefusedError("sent")), \
                    self.assertRaises(OSError):
                T._OPENER.open(url, timeout=1)

    def test_a_library_is_not_asked_again_and_again(self):
        c = T.Client(LOGIN_URL, "0" * 32, "radarr", "radarr", True, retry_waits=[1, 1])
        with mock.patch.object(T.Client, "_sleep", side_effect=AssertionError("waited")), self.assertRaises(ConnectionError) as e:
            c.get("/system/status")
        self.assertIn(T.URL_LOGIN_WORDS, str(e.exception))
        self.assertNotIn(PW, str(e.exception))


class WholeRun(unittest.TestCase):
    """plex-snapshot as the service runs it: a process of its own"""
    def run_it(self, url, token):
        import tempfile
        d = tempfile.mkdtemp()
        with open(os.path.join(HERE, "fixtures", "instances.test.json")) as fh:
            cfg = json.load(fh)
        cfg.update(state_dir=d, plex={"url": url, "token_env": "PLEX_TOKEN", "sections": ["Movies"]})
        with open(os.path.join(d, "instances.json"), "w") as fh:
            json.dump(cfg, fh)
        r = subprocess.run([sys.executable, os.path.join(os.path.dirname(HERE), "arrtool.py"), "--config",
                            os.path.join(d, "instances.json"), "plex-snapshot"], capture_output=True, text=True, timeout=120,
                           env=dict(os.environ, PLEX_TOKEN=token, ARRTOOL_INTERACTIVE="1"))
        return r.stdout + r.stderr

    def test_a_line_break_after_the_token(self):
        got = []

        class Plex(http.server.BaseHTTPRequestHandler):
            def do_GET(self):
                got.append(self.headers.get("X-Plex-Token"))
                self.send_error(500)

            def log_message(self, *a):
                pass
        srv = http.server.HTTPServer(("127.0.0.1", 0), Plex)
        _testenv.serve(srv)
        self.addCleanup(srv.server_close)
        self.addCleanup(srv.shutdown)
        out = self.run_it(f"http://127.0.0.1:{srv.server_address[1]}", KEY + "\r")
        self.assertNotIn(KEY, out)
        self.assertEqual(set(got), {KEY})                 # read without the line break, so Plex is asked

    def test_a_login_in_the_address(self):
        out = self.run_it(LOGIN_URL, KEY)
        self.assertNotIn(PW, out)
        self.assertIn("plex.url in the config: the address holds a login", out)
        self.assertIn("the address holds a login (name:password@) or a port", out)
        self.assertNotIn("trying again", out)


class OnThePage(A.PageBase):
    def test_old_results_after_the_update(self):
        clear_logins(self)
        self.start()
        cookie = self.set_password()
        said = f"Plex /library/sections: nonnumeric port: '{PW}@plexbox' and Invalid header value b\"{KEY}'x\\r\""
        n = sorted(self.svc.cfg["instances"])[0]
        for j in self.svc.jobs.values():
            j.update(rc=1, last="2026-12-26T10:00:00", summary=said, fails=3)
        self.svc.alert("plex-snapshot failed", said, "high")
        with open(os.path.join(self.svc.state_dir, "fleet.json"), "w") as fh:
            json.dump({"at": "2026-12-26T10:00:00", "instances": {}, "unreachable": [n], "connect_errors": {n: said},
                       "prowlarr": {"name": "prowlarr", "error": said}, "unreachable_ui": {n: f"http://bob:{PW}@arrbox"}}, fh)
        shown = 0
        for p in ("/", "/fix", "/apps", "/wanted", "/system/tasks", "/system/about", "/wizard", "/settings", "/api/status", "/api/fix",
                  "/api/fleet", "/api/summary", "/fix/export", "/activity"):
            code, body, _ = self.req("GET", p, dict(self.html(), **cookie))
            self.assertEqual(code, 200, p)
            shown += b"[redacted]" in body
            self.assertNotIn(PW.encode(), body, p)
            self.assertNotIn(KEY.encode(), body, p)
            if p.startswith("/api/"):
                json.loads(body)
        self.assertGreater(shown, 3)
        with mock.patch.object(self.svc, "metrics", lambda: f"nonnumeric port: \"{PW}'x@h\"\n"):        # plain text: a bare quote
            self.assertEqual(self.req("GET", "/metrics", dict(self.html(), **cookie))[1], b"nonnumeric port: [redacted]\n")

    def test_pages_logs_and_the_bundle(self):
        """a config with a login in an address starts, says so in the service log, and shows the password nowhere"""
        clear_logins(self)
        self.start()
        cookie = self.set_password()
        with open(self.svc.config_path) as fh:
            cfg = json.load(fh)
        cfg["plex"] = {"url": LOGIN_URL, "token_env": "PLEX_TOKEN"}
        cfg["connection"] = {"method": "static"}
        n = sorted(cfg["instances"])[0]
        cfg["instances"][n].update(url=f"http://bob:{PW}@arrbox", api_key_env="LIB_KEY")
        with open(self.svc.config_path, "w") as fh:
            json.dump(cfg, fh)
        old = os.path.join(self.svc.state_dir, "logs", "plex-snapshot.log")          # a line an older version wrote
        with open(old, "w") as fh:
            fh.write(f"Plex /library/sections: nonnumeric port: '{PW}@plexbox'\nPlex: Invalid header value b'{KEY}\\r'\n")
        with mock.patch.dict(os.environ, {"PLEX_TOKEN": KEY + "\r"}):
            self.svc._maybe_reload(self.svc.clock(), force=True)
            self.assertIsNone(self.svc.config_error)
            self.assertIsNone(S._ping_status(LOGIN_URL))           # no answer, not an error page
            with open(os.path.join(self.svc.state_dir, "fleet.json"), "w") as fh:         # and a report it wrote
                json.dump({"at": "2026-12-26T10:00:00", "instances": {}, "unreachable_ui": {n: f"http://bob:{PW}@arrbox"}}, fh)
            self.assertIn(b'"http://arrbox"', self.req("GET", "/api/fleet", dict(self.html(), **cookie))[1])
            lines = S.log_stream_read(old, "0.0")[0]
            self.assertEqual(len(lines), 2)
            self.assertNotIn(PW, str(lines))
            self.assertNotIn(KEY, str(lines))
            self.svc.log("service").write(f"x {PW} {KEY}\n")
            for p in ("/settings", "/settings?tab=keys", "/settings?tab=libraries", "/settings?tab=integrations", "/wizard",
                      "/system/logs?job=plex-snapshot", "/system/logs?job=service", "/api/status", "/apps"):
                code, body, _ = self.req("GET", p, dict(self.html(), **cookie))
                self.assertEqual(code, 200, p)
                self.assertNotIn(PW.encode(), body, p)
                self.assertNotIn(KEY.encode(), body, p)
            page = self.req("GET", "/settings?tab=integrations", dict(self.html(), **cookie))[1].decode()
            self.assertIn("value='http://plexbox'", page)          # the field holds the address without it
            _name, data = self.svc.support_bundle()
        with zipfile.ZipFile(io.BytesIO(data)) as z:
            for f in z.namelist():
                self.assertNotIn(PW.encode(), z.read(f), f)
                self.assertNotIn(KEY.encode(), z.read(f), f)
        with open(os.path.join(self.svc.state_dir, "logs", "service.log")) as fh:
            log = fh.read()
        self.assertIn(f"instances.{n}.url, plex.url in the config: the address holds a login", log)
        self.assertNotIn(PW, log)
        self.assertNotIn(KEY, log)


class HiddenBeforeTheCut(unittest.TestCase):
    """1.2.9: queue cleaning cut an app's message first and hid the keys after. A cut through a tracker's address without
    a scheme, or through a bare key, left up to 31 of its 32 characters in the report, on Queue and in the journal"""
    HEX = "9f3a71c4e8b25d60a7f41c93e6d80b52"
    SHAPES = (f"tracker.example/{HEX}/announce", f"tracker.example:2710/{HEX}/announce.php", HEX, f"passkey={HEX}",
              f"https://ix.example/get/{HEX}/file", f"udp://tracker.example:80/{HEX}/announce")
    BLOCKED = dict(status="completed", trackedDownloadState="importBlocked", trackedDownloadStatus="warning")
    REASONS = (("malware", "Caution: Found executable file with extension: '.exe'", BLOCKED),
               ("unpacking", "Found archive file, might need to be extracted", BLOCKED),
               ("will_resolve", "Episode has a TBA title and recently aired", BLOCKED),
               ("needs_you", "Failed to import movie", BLOCKED), ("needs_you", "Nothing this tool knows", BLOCKED),
               ("not_upgrade", "Not an upgrade for existing movie file(s)", BLOCKED),
               ("failed_import", "No files found are eligible for import", BLOCKED), ("stalled", "The download is stalled", {}))

    class Model:
        d = {"size_floor": {"min": 1}}

    def left(self, text):
        """a piece of the key, 4 characters or more, that still stands in text"""
        return next((self.HEX[i:i + 4] for i in range(29) if self.HEX[i:i + 4] in text), None)

    def said(self, words, shape, pad):
        return f"{words} {'w' * pad} {shape} and more"

    def test_every_reason_at_every_place_of_the_cut(self):
        cfg = dict(T.QUEUE_CLEAN_DEFAULTS)
        for want, words, state in self.REASONS:
            for shape in self.SHAPES:
                for pad in range(0, 200 - len(words)):
                    r = dict({"title": "Quiet.Pines.2020.1080p.BluRay.x264-GRP", "protocol": "torrent", "status": "warning", "size": 8e9,
                              "movie": {"runtime": 120}, "statusMessages": [{"title": "", "messages": [self.said(words, shape, pad)]}]}, **state)
                    cat, detail = T.classify_download(self.Model, "radarr", [r], cfg)
                    self.assertEqual(cat, want, words)              # hiding changes no verdict
                    self.assertIn(words[:20], detail)
                    self.assertLessEqual(len(detail), 200)
                    self.assertIsNone(self.left(T.app_words(detail)), (want, shape, pad, detail))

    def test_the_names_of_archives(self):
        for pad in range(1, 160):
            r = {"title": "Quiet.Pines", "protocol": "usenet", "status": "completed", "trackedDownloadState": "importBlocked",
                 "size": 8e9, "movie": {"runtime": 120}, "statusMessages": [{"title": x} for x in ("w" * pad + ".rar", self.HEX + ".rar")]}
            cat, detail = T.classify_download(self.Model, "radarr", [r], dict(T.QUEUE_CLEAN_DEFAULTS))
            self.assertEqual(cat, "unpacking")
            self.assertIn("only archive files so far", detail)
            self.assertIsNone(self.left(T.app_words(detail)), (pad, detail))

    def test_a_file_that_matches_a_malware_pattern(self):
        cfg = dict(T.QUEUE_CLEAN_DEFAULTS, malware_globs=["*.zipx"])
        for shape in self.SHAPES:
            for pad in range(0, 150):
                r = {"title": "Quiet.Pines.2020.1080p.BluRay.x264-GRP", "status": "completed",
                     "statusMessages": [{"title": "a.zipx", "messages": [self.said("x", shape, pad)]}]}
                cat, detail = T.classify_download(self.Model, "radarr", [r], cfg)
                self.assertEqual(cat, "malware")
                self.assertIn("matches the malware pattern *.zipx", detail)
                self.assertIsNone(self.left(T.app_words(detail)), (shape, pad, detail))


if __name__ == "__main__":
    unittest.main()
