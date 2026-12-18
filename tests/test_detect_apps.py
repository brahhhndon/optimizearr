"""Settings → Integrations: `arrtool.py detect-apps` (folder names and an unauthenticated identifying GET, never a
key, a login or a file inside an app's folder), the grouped cards, Use this address (a prefill from the detect result
only), and the Find libraries panel on Settings → General. Run from the tool folder:
python3 -m unittest discover -s tests -v"""
import builtins, io, json, os, re, sys, tempfile, unittest
from contextlib import redirect_stdout
from types import SimpleNamespace
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, ROOT)
sys.path.insert(0, HERE)
import _testenv  # noqa: E402,F401  each test starts clean (tests/_testenv.py)
from _scripts import assert_scripts_ok  # noqa: E402  the page script contract (1.1.0)
import arrtool as T  # noqa: E402
import service as S  # noqa: E402
import test_container as C  # noqa: E402

HOST = "10.0.0.2"
# what each port answers, by path (anything else: connection refused)
ANSWERS = {
    "http://10.0.0.2:8080/": (200, {}, "<html><head><title>qBittorrent Web UI</title></head></html>"),
    "http://10.0.0.2:32400/identity": (200, {}, '<?xml version="1.0"?><MediaContainer size="0" claimed="1" '
                                       'machineIdentifier="abc" version="1.41.3.9314-a0bfb8370"></MediaContainer>'),
    "http://10.0.0.2:8096/System/Info/Public": (200, {}, json.dumps(
        {"ProductName": "Jellyfin Server", "Version": "10.10.3", "Id": "x"})),
    "http://10.0.0.2:8096/emby/System/Info/Public": (200, {}, json.dumps(
        {"ProductName": "Jellyfin Server", "Version": "10.10.3", "Id": "x"})),
    "http://10.0.0.2:6789/": (401, {"WWW-Authenticate": 'Basic realm="NZBGet"'}, ""),
    "http://10.0.0.2:5055/api/v1/status": (200, {}, json.dumps({"version": "2.1.0", "commitTag": "v2.1.0"})),
    "http://10.0.0.2:8181/auth/login": (200, {}, "<title>Tautulli - Login</title>"),
}


def fake_get(seen=None):
    def get(url):
        if seen is not None:
            seen.append(url)
        if url not in ANSWERS:
            raise OSError("connection refused")
        return ANSWERS[url]
    return get


def model(method="local", **extra):
    c = {"connection": {"method": method, "appdata": "/host/appdata", "host": HOST, "ssh": "root@" + HOST},
         "instances": {}}
    c.update(extra)
    return SimpleNamespace(c=c)


class Detect(unittest.TestCase):
    def rows(self, **kw):
        seen = []
        rows = T.detect_apps(model(**kw), folders=["binhex-qbittorrentvpn", "sabnzbd", "binhex-plexpass", "jellyfin",
                                                   "radarr", "overseerr"], get=fake_get(seen))
        return {r["block"]: r for r in rows}, seen

    def test_finds_by_folder_and_answer(self):
        rows, seen = self.rows(plex={"url": "http://10.0.0.2:32400"})
        self.assertEqual(rows["qbit"]["address"], "http://10.0.0.2:8080")
        self.assertEqual(rows["qbit"]["folders"], ["binhex-qbittorrentvpn"])
        self.assertIsNone(rows["sab"]["address"])                      # a folder, but nothing answered as SABnzbd
        self.assertEqual(rows["sab"]["folders"], ["sabnzbd"])
        self.assertEqual(rows["plex"]["version"], "1.41.3.9314-a0bfb8370")
        self.assertTrue(rows["plex"]["configured"])
        self.assertFalse(rows["qbit"]["configured"])
        self.assertEqual(rows["jellyfin"]["address"], "http://10.0.0.2:8096")
        self.assertNotIn("emby", rows)                                 # Jellyfin's answer on 8096 isn't Emby
        self.assertEqual(rows["nzbget"]["address"], "http://10.0.0.2:6789")   # named by its 401 realm
        self.assertEqual(rows["seerr"]["version"], "2.1.0")
        self.assertIn("tautulli", rows)
        self.assertNotIn("bazarr", rows)                               # no folder, no answer
        self.assertNotIn("radarr", rows)
        # only the connection's host, only plain http, only the fixed paths
        paths = {p for paths in T.DETECT_PROBES.values() for p, _ in paths} | set(T.DETECT_LOGIN_PROBES.values())
        for u in seen:
            self.assertTrue(u.startswith("http://10.0.0.2:"), u)
            self.assertIn("/" + u.split("/", 3)[3], paths)

    def test_qbit_login_from_its_version_answer(self):
        """qBittorrent answers /api/v2/app/version without a login only when it asks for none: 403 means it asks"""
        for st, want in ((403, True), (200, False), (500, None)):
            def get(u, st=st):
                if u.endswith("/api/v2/app/version"):
                    return st, {}, "v5.0.0" if st == 200 else "Forbidden"
                if u == "http://10.0.0.2:8080/":
                    return 200, {}, "<title>qBittorrent WebUI</title>"
                raise OSError("refused")
            rows = {r["block"]: r for r in T.detect_apps(model(), folders=[], get=get)}
            self.assertEqual(rows["qbit"]["found"][0].get("login"), want, st)

    def test_no_host_no_probe(self):
        m = model()
        m.c["connection"].pop("host")
        self.assertEqual(T.detect_apps(m, folders=[], get=lambda u: self.fail("probed " + u)), [])

    def test_identify_rejects_lookalikes(self):
        self.assertFalse(T._id_plex(200, {}, "<html>plex</html>")[0])
        self.assertFalse(T._id_seerr(200, {}, json.dumps({"version": "1"}))[0])
        self.assertFalse(T._id_sab(200, {}, "not json")[0])
        self.assertFalse(T._id_jellyfin(401, {}, json.dumps({"ProductName": "Jellyfin Server"}))[0])
        self.assertIsNone(T._detect_ver("1.0<script>"))
        self.assertEqual(T._detect_ver("4.6.7"), "4.6.7")

    def test_folders_are_listed_never_opened(self):
        with tempfile.TemporaryDirectory() as d:
            for n in ("binhex-qbittorrentvpn", "plex"):
                os.makedirs(os.path.join(d, n))
                with open(os.path.join(d, n, "qBittorrent.conf"), "w") as f:
                    f.write("Password=secret")
            open(os.path.join(d, "afile"), "w").close()
            real_open = builtins.open

            def guard(path, *a, **k):
                if str(path).startswith(d):
                    raise AssertionError("opened " + str(path))
                return real_open(path, *a, **k)
            with mock.patch("builtins.open", guard), mock.patch("io.open", guard):
                names = T.detect_folders({"method": "local", "appdata": d})
        self.assertEqual(names, ["binhex-qbittorrentvpn", "plex"])

    def test_ssh_lists_names_with_fixed_argv(self):
        calls = []

        def run(argv, **kw):
            calls.append(argv)
            return SimpleNamespace(stdout="plex\nsabnzbd\n", returncode=0)
        with mock.patch.object(T.subprocess, "run", run):
            names = T.detect_folders({"method": "ssh-discovery", "appdata": "/mnt/user/appdata; rm -rf ~",
                                      "ssh": "root@h"})
        self.assertEqual(names, ["plex", "sabnzbd"])
        self.assertEqual(calls[0][:6], ["ssh", "-o", "BatchMode=yes", "-o", "ConnectTimeout=10", "--"])
        self.assertEqual(calls[0][7], "ls -1 -- '/mnt/user/appdata; rm -rf ~'")     # quoted, nothing else run

    def test_get_sends_no_credential_and_stays_on_origin(self):
        sent = []

        class Op:
            def open(self, req, timeout):
                sent.append(req)
                return SimpleNamespace(status=200, headers={}, read=lambda n: b"<title>x</title>", close=lambda: None)
        with mock.patch.object(T.urllib.request, "build_opener", lambda *h: Op()), \
                mock.patch.dict(os.environ, {"QBIT_PASS": "secret"}):
            st, _h, body = T.detect_get("http://10.0.0.2:8080/")
        self.assertEqual((st, body), (200, "<title>x</title>"))
        req = sent[0]
        self.assertEqual(req.get_method(), "GET")
        hdrs = {k.lower() for k, _v in req.header_items()}
        self.assertFalse(hdrs & {"authorization", "cookie", "x-api-key", "x-plex-token"})
        self.assertIsNone(req.data)
        r = T._SameOriginRedirect()
        req = T.urllib.request.Request("http://10.0.0.2:8080/")
        self.assertIsNone(r.redirect_request(req, None, 302, "", {}, "http://evil.example/"))
        self.assertIsNotNone(r.redirect_request(req, None, 302, "", {}, "/login"))

    def test_cmd_json_and_static(self):
        with mock.patch.object(T, "detect_apps", return_value=[{"block": "qbit"}]):
            buf = io.StringIO()
            with redirect_stdout(buf):
                T.cmd_detect_apps(model(), None)
        out = json.loads(buf.getvalue())
        self.assertTrue(out["available"])
        self.assertEqual(out["apps"], [{"block": "qbit"}])
        buf = io.StringIO()
        with mock.patch.object(T, "detect_apps", side_effect=AssertionError("static never probes")), \
                redirect_stdout(buf):
            T.cmd_detect_apps(model("static"), None)
        self.assertFalse(json.loads(buf.getvalue())["available"])
        self.assertIn("detect-apps", T.UI_EXTRA_CMDS)
        self.assertNotIn("detect-apps", S.RUN_NOW)


SECRET = "s3cr3tpass"


def conn(impl, host, port, ssl=False, url_base=""):
    return {"implementation": impl, "name": impl, "fields": [
        {"name": "host", "value": host}, {"name": "port", "value": port}, {"name": "useSsl", "value": ssl},
        {"name": "urlBase", "value": url_base}, {"name": "apiKey", "value": SECRET},
        {"name": "password", "value": SECRET}, {"name": "authToken", "value": SECRET}]}


# a fake arr: what Radarr's and Sonarr's /notification and /downloadclient list
FAKE_ARR = {
    ("radarr", "/notification"): [conn("PlexServer", "10.0.0.2", 32400), conn("MediaBrowser", "jellyfin", 8997),
                                  conn("MediaBrowser", "localhost", 8998, url_base="/"),
                                  conn("Trakt", "10.0.0.2", 1234)],
    ("radarr", "/downloadclient"): [conn("QBittorrent", "binhex-qbittorrentvpn", 8080),
                                    conn("Sabnzbd", "10.0.0.9", 8085, ssl=True, url_base="/sabnzbd")],
    ("sonarr", "/notification"): [conn("MediaBrowser", "jellyfin", 8997), conn("Plex", "evil host", 1)],
    ("sonarr", "/downloadclient"): [conn("Nzbget", "127.0.0.1", 99999), conn("QBittorrent", "10.0.0.2", 8080)],
}


def fake_read(n, path):
    if n == "broken":
        raise OSError("refused apikey=" + SECRET)
    return FAKE_ARR.get((n, path), [])


def arr_model():
    return model(instances={"radarr": {"app": "radarr"}, "sonarr": {"app": "sonarr"}, "broken": {"app": "sonarr"},
                            "lidarr": {"app": "lidarr"}})


class ArrCandidates(unittest.TestCase):
    def test_reads_only_host_port_ssl_urlbase(self):
        c = T.detect_arr_candidates(arr_model(), read=fake_read)
        self.assertNotIn(SECRET, json.dumps(c))
        got = [(b, base) for b, base, _via, _meta in c]
        self.assertEqual(got, [
            ("plex", "http://10.0.0.2:32400"),
            ("jellyfin", "http://10.0.0.2:8997"), ("emby", "http://10.0.0.2:8997"),     # container name -> host,
            ("jellyfin", "http://jellyfin:8997"), ("emby", "http://jellyfin:8997"),     # and as the arr names it
            ("jellyfin", "http://10.0.0.2:8998"), ("emby", "http://10.0.0.2:8998"),     # localhost -> host
            ("jellyfin", "http://localhost:8998"), ("emby", "http://localhost:8998"),
            ("qbit", "http://10.0.0.2:8080"), ("qbit", "http://binhex-qbittorrentvpn:8080"),
            ("sab", "https://10.0.0.9:8085/sabnzbd"),                                   # another machine stays
        ])                                     # Sonarr's repeats are deduped; a bad host or port is dropped
        self.assertEqual(c[1][3], {"src": "notification", "arr_says": "http://jellyfin:8997"})
        self.assertEqual(c[9][3]["src"], "downloadclient")
        self.assertEqual(c[0][2], "radarr")
        self.assertEqual(T.detect_arr_candidates(model(), read=fake_read), [])        # no library, no read

    def test_probed_first_and_several_of_one_app(self):
        answers = dict(ANSWERS)
        answers.pop("http://10.0.0.2:8096/System/Info/Public")
        answers.pop("http://10.0.0.2:8096/emby/System/Info/Public")
        answers["http://10.0.0.2:8997/System/Info/Public"] = (200, {}, json.dumps(
            {"ProductName": "Jellyfin Server", "Version": "12.4.0", "Id": "j"}))
        answers["http://10.0.0.2:8997/emby/System/Info/Public"] = answers["http://10.0.0.2:8997/System/Info/Public"]
        answers["http://10.0.0.2:8998/emby/System/Info/Public"] = (200, {}, json.dumps(
            {"ServerName": "e", "Version": "4.10.3", "Id": "e"}))
        answers["http://10.0.0.2:6767/"] = (200, {}, "<title>Bazarr</title>")
        answers["http://10.0.0.2:6768/"] = (200, {}, "<title>Bazarr</title>")
        seen = []

        def get(url):
            seen.append(url)
            if url not in answers:
                raise OSError("refused")
            return answers[url]
        cands = T.detect_arr_candidates(arr_model(), read=fake_read) + [("bazarr", "http://10.0.0.2:6768", "x")]
        rows = {r["block"]: r for r in T.detect_apps(arr_model(), folders=[], get=get, candidates=cands)}
        self.assertEqual(rows["jellyfin"]["address"], "http://10.0.0.2:8997")
        self.assertEqual(rows["jellyfin"]["version"], "12.4.0")
        self.assertEqual(rows["emby"]["address"], "http://10.0.0.2:8998")             # MediaBrowser told apart
        self.assertEqual([x["address"] for x in rows["emby"]["found"]], ["http://10.0.0.2:8998"])
        self.assertEqual(sorted(x["address"] for x in rows["bazarr"]["found"]),
                         ["http://10.0.0.2:6767", "http://10.0.0.2:6768"])
        self.assertEqual(rows["jellyfin"]["found"][0]["via"], "radarr")
        self.assertIn("named in radarr", " ".join(rows["jellyfin"]["found_by"]))
        self.assertEqual(len([x for x in rows["qbit"]["found"]]), 1)                  # 8080 once, not twice
        self.assertEqual(seen.count("http://10.0.0.2:8080/"), 1)
        self.assertNotIn(SECRET, json.dumps(rows))

    def test_page_lists_each_and_prefills_the_one_picked(self):
        det = {"apps": [{"block": "bazarr", "title": "Bazarr", "address": "http://10.0.0.2:6767", "configured": False,
                         "found": [{"address": "http://10.0.0.2:6767", "version": None, "via": None},
                                   {"address": "http://10.0.0.2:6768", "version": None, "via": "radarr"}]}]}
        html = S.render_integration_forms({"blocks": {}, "detected": det})
        self.assertIn("use=bazarr#int-bazarr'>Use this address", html)
        self.assertIn("use=bazarr&amp;at=1#int-bazarr'>Use this address", html)
        self.assertIn("named in radarr", html)
        self.assertEqual(S.detect_prefill("bazarr", det, "1"), {"bazarr": "http://10.0.0.2:6768"})
        for bad in ("2", "-1", "1\n", "01", "x"):
            self.assertEqual(S.detect_prefill("bazarr", det, bad), {}, bad)
        pre = S.detect_prefill("bazarr", det, "1")
        html = S.render_integration_forms({"blocks": {}, "detected": det, "prefill": pre})
        self.assertIn("name='url' value='http://10.0.0.2:6768'", html)
        self.assertIn("use=bazarr#int-bazarr'>Use this address", html)               # the other stays a button


DETECTED = {"at":"2026-12-09T16:00:00", "apps": [
    {"block": "qbit", "title": "qBittorrent", "address": "http://10.0.0.2:8080", "version": None,
     "folders": ["binhex-qbittorrentvpn"], "found_by": [], "configured": False},
    {"block": "sab", "title": "SABnzbd", "address": None, "version": None, "folders": ["sabnzbd"],
     "found_by": [], "configured": False},
    {"block": "plex", "title": "Plex", "address": "http://10.0.0.2:32400", "version": "1.41",
     "folders": ["plex"], "found_by": [], "configured": True}]}


class Prefill(unittest.TestCase):
    def test_only_a_found_unset_block(self):
        self.assertEqual(S.detect_prefill("qbit", DETECTED), {"qbit": "http://10.0.0.2:8080"})
        for bad in ("plex", "sab", "bazarr", "nope", "qbit\n", "QBIT", "qbit&url=http://evil", "", None, ["qbit"]):
            self.assertEqual(S.detect_prefill(bad, DETECTED), {}, bad)
        self.assertEqual(S.detect_prefill("qbit", None), {})
        bad = {"apps": [dict(DETECTED["apps"][0], address="javascript:alert(1)")]}
        self.assertEqual(S.detect_prefill("qbit", bad), {})


class Cards(unittest.TestCase):
    def html(self, **v):
        v = dict({"blocks": {"plex": {"url": "http://10.0.0.2:32400"}}}, **v)
        return S.render_integration_forms(v) + S.render_integration_forms(v, rules=True)   # Integrations, Rules

    def test_groups_and_order(self):
        html = self.html()
        heads = ["Download clients", "Media servers", "Other apps"]
        self.assertIn("<section><h2>Rules</h2>", html)                         # the Rules tab: its own section
        pos = [html.index(f"<h3 class=igrp>{h}</h3>") for h in heads]
        self.assertEqual(pos, sorted(pos))
        order = [html.index(f"id='int-{b}'") for b in S.INTEGRATION_ORDER]
        self.assertNotIn("id='int-queue_clean'", S.render_integration_forms({"blocks": {}}))
        self.assertEqual(sorted(order), [html.index(f"id='int-{b}'") for b in
                                         [b for _, bs in S.INTEGRATION_GROUPS for b in bs]])
        self.assertEqual(sorted(b for _, bs in S.INTEGRATION_GROUPS for b in bs), sorted(S.INTEGRATION_ORDER))
        self.assertEqual(set(S.INTEGRATION_WHAT), set(S.INTEGRATION_ORDER))

    def test_cards_say_state_and_keep_the_forms(self):
        html = self.html(detected=DETECTED)
        plex = html[html.index("id='int-plex'"):html.index("id='int-jellyfin'")]
        # an address and no library picked: amber, a step to do (P20, 1.5)
        self.assertIn("pill p-find'>Connected · libraries not picked", plex)
        self.assertIn(">Edit<", plex)
        self.assertNotIn("Use this address", plex)
        qb = html[html.index("id='int-qbit'"):html.index("id='int-sab'")]
        self.assertIn("Found on this server", qb)
        self.assertIn("href='/settings?tab=integrations&amp;use=qbit#int-qbit'>Use this address", qb)
        self.assertIn("name='url' value=''", qb)                     # not filled until the owner asks
        sab = html[html.index("id='int-sab'"):html.index("id='int-nzbget'")]
        self.assertIn("didn't answer on its usual port", sab)
        nz = html[html.index("id='int-nzbget'"):html.index("id='int-plex'")]
        self.assertIn("pill p-mut'>Not set up", nz)
        for b in S.INTEGRATION_ORDER:                                  # same POST as before
            self.assertIn(f"<input type=hidden name=block value='{b}'>", html)
        # each card's own Save… (a media server card's small forms, Save libraries… and its variable's name, say
        # part=: they send only their part)
        mains = re.findall(r"name=section value=integration><input type=hidden name=block value='[a-z_]+'>(?!<input "
                           r"type=hidden name=part)", html)
        self.assertEqual(len(mains), len(S.INTEGRATION_ORDER))
        assert_scripts_ok(self, html)

    def test_use_this_address_fills_and_opens(self):
        html = self.html(detected=DETECTED, prefill=S.detect_prefill("qbit", DETECTED))
        qb = html[html.index("id='int-qbit'"):html.index("id='int-sab'")]
        self.assertIn("id='int-qbit' open>", qb)
        self.assertIn("name='url' value='http://10.0.0.2:8080'", qb)
        self.assertIn("press Save…", qb)

    def test_detect_bar(self):
        self.assertIn("href='/settings?tab=integrations&amp;detect=1'>Look for apps", self.html())
        # only an app that answered counts (1.0.4, 1.F24): the folder that didn't answer is listed apart
        self.assertIn("1 app found, not set up yet", self.html(detected=DETECTED))
        self.assertIn("1 folder found that didn&#x27;t answer", self.html(detected=DETECTED))
        self.assertIn("detect=fresh", self.html(detected=DETECTED))
        # Round 26 K27: one linked line, the same shape as Libraries' (conn_static_line)
        self.assertIn("Method is Static: type each app&#x27;s address in its card below (change it on "
                      "<a href='/settings?tab=general#connection'>General → Connection</a>)", self.html(static=True))
        self.assertIn("another read is running", self.html(detect_error="another read is running"))

    def test_escaped(self):
        bad = {"apps": [{"block": "qbit", "address": "http://a'b<i>", "folders": ["x<b>"], "configured": False}]}
        html = self.html(detected=bad)
        self.assertNotIn("x<b>", html)
        self.assertNotIn("a'b<i>", html)


class FindPanel(unittest.TestCase):
    FOUND = {"at": "2026-12-09T16:00:00", "found": [
        {"name": "binhex-radarr4k", "app": "radarr", "answering": True, "address": "http://h:7879"},
        {"name": "binhex-radarr", "app": "radarr", "answering": True, "configured": True},
        {"name": "radarr-copy", "app": "radarr", "duplicate_of": "binhex-radarr4k"},
        {"name": "binhex-lidarr", "app": "lidarr"}]}

    def view(self, **kw):
        return dict({"modes": {"binhex-radarr": {"app": "radarr", "mode": "tiered"},
                               "binhex-sonarr": {"app": "sonarr", "mode": "tiered"}}}, **kw)

    def test_panel_button_and_count(self):
        html = S.render_instance_forms(self.view())
        self.assertIn("<div class=findpanel><h3>Find libraries on this server</h3>", html)
        self.assertIn("<a class=btn href='/settings?tab=libraries&amp;find=1#find'>Find libraries →</a>", html)
        self.assertIn("<details class=hfold><summary>Add one by hand</summary>", html)
        self.assertIn("<summary>Remove a library</summary>", html)
        self.assertLess(html.index("findpanel"), html.index("Add one by hand"))
        self.assertEqual(S.find_new_count(self.FOUND, self.view()["modes"]), 1)
        self.assertIn("1 library found, not added yet", S.render_instance_forms(self.view(found_cached=self.FOUND)))
        self.assertIn("1 library found, not added yet", S.render_instance_forms(self.view(found=self.FOUND)))
        self.assertIn("find=fresh", S.render_instance_forms(self.view(found=self.FOUND)))
        self.assertEqual(S.find_new_count(None, {}), 0)

    def test_setup_step_links_it(self):
        self.assertIn("find=1#find'>Find libraries", S.setup_action("config edited", {"connection": "local"}))
        # a static connection can't look around: no Find button there
        self.assertNotIn("Find libraries", S.setup_action("config edited", {}))
        self.assertIn("href='/wizard?step=3'", S.setup_action("config edited", {"connection": "static"}))


class Service(C.ServiceBase):
    def test_detect_runs_once_and_is_reused(self):
        svc = self.service()
        calls = []

        def run(args):
            calls.append(args)
            return SimpleNamespace(returncode=0, stderr="", stdout=json.dumps(DETECTED) + "\n")
        svc.explain_runner = run
        self.assertIsNone(svc.detect_cached())
        a = svc.detect_apps()
        self.assertIs(svc.detect_apps(), a)
        self.assertIs(svc.detect_cached(), a)
        self.assertEqual(len(calls), 1)
        self.assertEqual(calls[0][-1], "detect-apps")
        svc.detect_apps(fresh=True)
        self.assertEqual(len(calls), 2)
        svc.explain_runner = lambda a: SimpleNamespace(returncode=0, stdout="[]\n", stderr="")
        with self.assertRaises(RuntimeError):
            svc.detect_apps(fresh=True)


if __name__ == "__main__":
    unittest.main()
