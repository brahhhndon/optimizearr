"""Conveniences: ForwardAuth (service.trusted_proxy), the regex sandbox on Explain, the read-only Backups page,
the redacted support bundle, read-only Lidarr/Readarr/Whisparr in fleet and doctor, and "waiting to unpack" in
queue-clean. Offline: a real page server on 127.0.0.1, fake runners and fake arr clients.
Run: python3 -m unittest discover -s tests -v"""
import io, json, os, re, shlex, subprocess, sys, unittest, urllib.parse, zipfile
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.dirname(HERE))
import _testenv  # noqa: E402,F401  each test starts clean (tests/_testenv.py)
from _scripts import assert_scripts_ok  # noqa: E402  the page script contract (1.1.0)
import arrtool as T  # noqa: E402
import service as S  # noqa: E402
import test_decisions as D  # noqa: E402
import test_integration as I  # noqa: E402

PW = "correct horse battery"


class PageBase(D.HttpBase):
    def start(self, token=None, **service):
        super().start(token, **service)
        self.addCleanup(lambda: setattr(S, "PAGE_AUTH_FN", lambda: None))
        p = mock.patch.object(S.Handler, "_slow_wrong", staticmethod(lambda *a: None))
        p.start()
        self.addCleanup(p.stop)

    def html(self, extra=None):
        return dict(self.origin, Accept="text/html", **(extra or {}))

    def set_password(self):
        code, _, h = self.req("POST", "/settings/password", self.html(),
                              {"code": self.svc.setup_code(), "new": PW, "again": PW})
        self.assertEqual(code, 303)
        return {"Cookie": h["Set-Cookie"].split(";")[0]}


# ---------------------------------------------------------------- 1. ForwardAuth
class TrustedProxyConfig(unittest.TestCase):
    def test_off_by_default(self):
        self.assertIsNone(S.service_config({})["trusted_proxy"])
        self.assertIsNone(S.trusted_proxy_config(None))

    def test_valid_block(self):
        tp = S.service_config({"service": {"trusted_proxy": {"cidrs": ["172.18.0.0/16", "fd00::5/128"],
                                                             "header": "Remote-User"}}})["trusted_proxy"]
        self.assertEqual(tp["header"], "Remote-User")
        self.assertEqual(len(tp["nets"]), 2)

    def test_fails_closed_on_doubt(self):
        for bad in ({"cidrs": ["0.0.0.0/0"], "header": "Remote-User"},           # everyone
                    {"cidrs": ["10.0.0.0/7"], "header": "Remote-User"},          # wider than /8
                    {"cidrs": ["::/0"], "header": "Remote-User"},
                    {"cidrs": [], "header": "Remote-User"},
                    {"cidrs": "172.18.0.0/16", "header": "Remote-User"},          # a string, not a list
                    {"cidrs": ["proxy.lan"], "header": "Remote-User"},
                    {"cidrs": ["172.18.0.0/16"], "header": "Cookie"},             # a header the browser sets
                    {"cidrs": ["172.18.0.0/16"], "header": "X-Forwarded-For"},
                    {"cidrs": ["172.18.0.0/16"], "header": "Remote User"},
                    {"cidrs": ["172.18.0.0/16"]},
                    {"cidrs": ["172.18.0.0/16"], "header": "Remote-User", "trust_all": True},
                    "yes"):
            with self.assertRaises(ValueError, msg=bad):
                S.trusted_proxy_config(bad)

    def test_peer_in(self):
        nets = S.trusted_proxy_config({"cidrs": ["172.18.0.0/16"], "header": "Remote-User"})["nets"]
        self.assertTrue(S.peer_in("172.18.0.5", nets))
        self.assertTrue(S.peer_in("::ffff:172.18.0.5", nets))           # IPv4-mapped, as a dual-stack socket shows it
        self.assertFalse(S.peer_in("172.19.0.5", nets))
        self.assertFalse(S.peer_in("", nets))
        self.assertFalse(S.peer_in("not-an-ip", nets))


class ForwardAuth(PageBase):
    def start_with(self, cidr):
        self.start(trusted_proxy=S.trusted_proxy_config({"cidrs": [cidr], "header": "Remote-User"}))
        self.set_password()

    def test_header_from_the_trusted_peer_logs_in(self):
        self.start_with("127.0.0.0/8")
        self.assertIn(self.req("POST", "/jobs/run", self.origin, {"job": "audit"})[0], (401, 303))
        code, body, _ = self.req("POST", "/jobs/run", dict(self.origin, **{"Remote-User": "alice"}),
                                 {"job": "audit"})
        self.assertEqual(code, 200, body)
        self.assertEqual(self.req("GET", "/settings", {"Remote-User": "alice"})[0], 200)

    def test_header_from_elsewhere_is_ignored(self):
        self.start_with("10.0.0.0/8")              # the proxy is somewhere else: 127.0.0.1 is not it
        code, _, _ = self.req("POST", "/jobs/run", dict(self.origin, **{"Remote-User": "alice"}), {"job": "audit"})
        self.assertEqual(code, 401)
        self.assertEqual(self.req("GET", "/settings", {"Remote-User": "alice", "Accept": "text/html"})[0], 303)

    def test_forwarded_for_does_not_make_a_peer_trusted(self):
        self.start_with("10.0.0.0/8")
        h = dict(self.origin, **{"Remote-User": "alice", "X-Forwarded-For": "10.0.0.5", "X-Real-IP": "10.0.0.5"})
        self.assertEqual(self.req("POST", "/jobs/run", h, {"job": "audit"})[0], 401)

    def test_empty_or_doubled_header_is_not_a_login(self):
        self.start_with("127.0.0.0/8")
        self.assertEqual(self.req("POST", "/jobs/run", dict(self.origin, **{"Remote-User": " "}),
                                  {"job": "audit"})[0], 401)
        import http.client
        c = http.client.HTTPConnection("127.0.0.1", self.port, timeout=10)
        c.putrequest("POST", "/jobs/run")
        for k, v in (("Origin", self.origin["Origin"]), ("Remote-User", "a"), ("Remote-User", "b"),
                     ("Content-Type", "application/x-www-form-urlencoded"), ("Content-Length", "9")):
            c.putheader(k, v)
        c.endheaders(b"job=audit")
        self.assertEqual(c.getresponse().status, 401)
        c.close()

    def test_apply_still_shows_its_confirm_page(self):
        self.start_with("127.0.0.0/8")
        h = self.html({"Remote-User": "alice"})
        code, body, hd = self.req("POST", "/changes/apply", h, {"plan": "x"})
        # ForwardAuth skips nothing: a plan the page doesn't show is refused before any confirm page, and nothing runs
        self.assertEqual(code, 303)
        self.assertIn("error=", hd.get("Location", ""))
        self.assertIsNone(self.svc.apply_req)

    def test_without_a_password_the_page_warns(self):
        # 1.1.5: through the proxy itself the page asks for a password; someone on the network reads the warning
        self.start(trusted_proxy=S.trusted_proxy_config({"cidrs": ["127.0.0.0/8"], "header": "Remote-User"}))
        self.assertEqual(self.req("GET", "/", {"Remote-User": "alice"})[0], 401)
        self.svc.svc["trusted_proxy"] = S.trusted_proxy_config({"cidrs": ["10.0.0.0/8"], "header": "Remote-User"})
        self.assertIn("ForwardAuth", self.req("GET", "/")[1].decode())


# ---------------------------------------------------------------- 2. regex sandbox
class Sandbox(PageBase):
    def no_arr(self, args):
        raise AssertionError("the sandbox called an app")

    def test_offline_scores_per_variant(self):
        self.start()
        self.svc.explain_runner = self.no_arr
        res = self.svc.sandbox(["Silo.S01E01.1080p.WEB-DL.DDP5.1.x265-QxR", "Silo.S01E01.1080p.WEB-DL.x264-NTb"],
                               "sonarr")
        rows = {r["title"]: r for r in res["rows"]}
        q = rows["Silo.S01E01.1080p.WEB-DL.DDP5.1.x265-QxR"]
        self.assertEqual(q["tier"], "x265 QxR")
        self.assertIn("x265 QxR", [f["name"] for f in q["formats"]])
        self.assertEqual([s["variant"] for s in q["scores"]], ["main", "Keep", "Efficient"])
        self.assertEqual(rows["Silo.S01E01.1080p.WEB-DL.x264-NTb"]["tier"], "x264 Tier 1")
        all_libs = self.svc.sandbox(["Silo.S01E01.1080p.WEB-DL.x264-NTb"])
        self.assertIn("radarr", all_libs["libraries"])
        self.assertNotIn("radarr-4k", all_libs["libraries"])         # protected: nothing to score

    def test_custom_regex_matches_and_cannot_hang(self):
        self.start()
        res = self.svc.sandbox(["Silo.S01E01.1080p.WEB-DL.x265-QxR", "Other.2020.1080p.x264-NTb"], None,
                               r"\bx265\b")
        m = res["regex"]["matches"]
        self.assertEqual(m["Silo.S01E01.1080p.WEB-DL.x265-QxR"], [25, 29])
        self.assertIsNone(m["Other.2020.1080p.x264-NTb"])
        self.svc.regex_runner = lambda rx, t: S.run_regex_child(rx, t, timeout=1)
        res = self.svc.sandbox(["a" * 40 + "!"], None, r"^(a+)+$")
        self.assertIn("stopped after", res["regex"]["error"])
        with self.assertRaises(ValueError):
            self.svc.sandbox(["x"], None, "(unclosed")
        with self.assertRaises(ValueError):
            self.svc.sandbox(["x"], None, "a" * (S.REGEX_MAX + 1))
        with self.assertRaises(ValueError):
            self.svc.sandbox(["x"] * (S.SANDBOX_MAX_TITLES + 1))

    def test_page_and_optional_arr_check(self):
        self.start()
        calls = []

        def fake(args):
            calls.append(args)
            return subprocess.CompletedProcess(args, 0, json.dumps({"instance": "sonarr", "title": "t", "instances": [
                {"instance": "sonarr", "app": "sonarr", "parsed_group": "QxR",
                 "live": {"formats": ["x265 QxR"], "score": 3710}}]}) + "\n", "")
        self.svc.explain_runner = fake
        t = urllib.parse.quote("Silo.S01E01.1080p.WEB-DL.x265-QxR")
        code, body, _ = self.req("GET", f"/explain?sandbox=1&titles={t}&regex=x265")
        body = body.decode()
        self.assertEqual(code, 200)
        self.assertIn("<mark>x265</mark>", body)
        self.assertIn("score per profile", body)
        self.assertEqual(calls, [])                                   # no arr unless the box is ticked
        code, body, _ = self.req("GET", f"/explain?sandbox=1&titles={t}&arr=1")
        self.assertEqual(len(calls), 1)
        self.assertNotIn("--offline", calls[0])
        self.assertIn("Radarr/Sonarr's own parser", body.decode())
        assert_scripts_ok(self, body.decode())
        self.assertEqual(self.req("GET", "/explain?sandbox=1&titles=x&regex=(bad")[0], 400)
        self.assertEqual(self.req("HEAD", f"/explain?sandbox=1&titles={t}")[0], 405)


# ---------------------------------------------------------------- 3. Backups page
def snap(inst="radarr", cf_extra=(), score=100, naming="{Movie Title}", items=None):
    return {"instance": inst, "app": "radarr", "version": "6.4.4",
            "customformat": [{"id": 1, "name": "x265 QxR", "specifications": []}] + list(cf_extra),
            "qualityprofile": [{"id": 1, "name": "HD", "cutoff": 7, "upgradeAllowed": True, "minFormatScore": 0,
                                "formatItems": [{"format": 1, "name": "x265 QxR", "score": score}], "items": []}],
            "qualitydefinition": [{"quality": {"name": "Bluray-1080p"}, "minSize": 5, "maxSize": 100}],
            "config/naming": {"id": 1, "standardMovieFormat": naming},
            "config/mediamanagement": {"id": 1, "recycleBin": "/recycle"},
            "profile_map": items or {"1": 1, "2": 1}}


class Backups(PageBase):
    def write(self, name, inst, d):
        p = os.path.join(self.svc.state_dir, name)
        os.makedirs(p, exist_ok=True)
        with open(os.path.join(p, inst + ".json"), "w") as fh:
            json.dump(d, fh)
        with open(os.path.join(p, "journal.jsonl"), "w") as fh:
            fh.write("{}\n")
        return p

    def test_list_diff_and_restore_command_only(self):
        self.start()
        old = self.write("pre-apply-20261201-010101", "radarr", snap())
        self.write("backup-20261205-020202", "radarr", snap(cf_extra=[{"id": 2, "name": "New CF", "specifications": []}],
                                                           score=250, naming="{Movie CleanTitle}",
                                                           items={"1": 2, "3": 1}))
        os.makedirs(os.path.join(self.svc.state_dir, "plan-20261201-010101"))      # not a backup
        bs = self.svc.backups()
        self.assertEqual([b["name"] for b in bs], ["backup-20261205-020202", "pre-apply-20261201-010101"])
        self.assertEqual(bs[0]["instances"], ["radarr"])                            # journal.jsonl is not one
        c = self.svc.backup_compare("pre-apply-20261201-010101", "latest", "radarr")
        d = c["diff"]
        self.assertEqual(d["formats"]["added"], ["New CF"])
        self.assertEqual(d["profiles"]["changed"][0]["scores"], [{"format": "x265 QxR", "old": 100, "new": 250}])
        self.assertEqual(d["naming"][0]["key"], "standardMovieFormat")
        self.assertEqual(d["titles"], {"moved": 1, "added": 1, "removed": 1})
        self.assertIn(" restore " + shlex.quote(old) + " --only radarr", c["restore"])
        self.assertNotIn("--apply", c["restore"])
        code, body, _ = self.req("GET", "/backups?a=pre-apply-20261201-010101&b=latest&instance=radarr")
        body = body.decode()
        self.assertEqual(code, 200)
        self.assertIn("New CF", body)
        # the one button: Restore…, to its own confirm flow (the dry run first)
        # (the header's theme switch is on every page: a cookie for this browser, decision 7)
        self.assertEqual(set(re.findall(r"method=post action='([^']*)'", body)) - {S.THEME_POST, S.WIDTH_POST},
                         {"/backups/restore"})
        self.assertEqual(self.req("POST", "/backups", self.origin)[0], 404)
        self.assertIn("<a href='/backups'>Undo an apply</a>",
                      self.req("GET", "/changes")[1].decode())                           # Changes' second tab

    def test_names_from_the_request_are_never_paths(self):
        self.start()
        self.write("pre-apply-20261201-010101", "radarr", snap())
        for q in ("a=../../etc&b=latest&instance=radarr", "a=pre-apply-20261201-010101&b=latest&instance=../x",
                  "a=pre-apply-20261201-010101&b=/etc&instance=radarr"):
            self.assertEqual(self.req("GET", "/backups?" + q)[0], 400, q)
        # a library the backup doesn't hold is said as a note naming the backup (3.F28), not an error page; the API
        # still answers 400
        q = "a=pre-apply-20261201-010101&b=latest&instance=sonarr"
        code, body, _ = self.req("GET", "/backups?" + q, self.html())
        self.assertEqual(code, 200)
        self.assertIn("pre-apply-20261201-010101 has no copy of sonarr", body.decode())
        self.assertEqual(self.req("GET", "/api/backups?" + q)[0], 400)
        self.assertEqual(json.loads(self.req("GET", "/api/backups")[1])["backups"][0]["instances"], ["radarr"])


# ---------------------------------------------------------------- 4. support bundle
class Bundle(PageBase):
    SECRET = "0123456789abcdef0123456789abcdef"

    def prepare(self):
        self.svc.cfg["instances"]["radarr"]["url"] = "http://radarr.lan:7878/radarr"
        self.svc.cfg["connection"] = {"method": "local", "host": "192.168.1.50"}
        self.svc.cfg["sab"] = {"url": "http://sab.lan:8080", "api_key_env": "SAB_API_KEY"}
        self.svc.cfg["notify"] = {"ntfy_url": "https://ntfy.sh/my-secret-topic-123"}
        logs = os.path.join(self.svc.state_dir, "logs")
        with open(os.path.join(logs, "verify.log"), "w") as fh:
            fh.write(f"GET http://192.168.1.50:7878/api/v3/movie?apikey={self.SECRET} failed\n"
                     "VERIFY PASSED\n")
        with open(os.path.join(logs, "queue-clean.log"), "w") as fh:
            fh.write("  REMOVE [stalled] Fast Five (2011): stalled\n"
                     "         Fast.Five.2011.1080p.BluRay.x264-GRP\n"
                     "  HOLD   [needs_you] Hacksaw Ridge: unknown movie\n")
        with open(os.path.join(self.svc.state_dir, "queue-clean.json"), "w") as fh:
            json.dump({"rows": [{"title": "Hacksaw Ridge", "release": "Hacksaw.Ridge.2016.2160p.WEB-DL-X"}]}, fh)

    def bundle(self, auth, titles=False):
        code, body, h = self.req("POST", "/settings/bundle", dict(self.origin, **auth),
                                 {"titles": "on"} if titles else {})
        self.assertEqual(code, 200, body[:200])
        self.assertEqual(h["Content-Type"], "application/zip")
        self.assertIn("attachment", h["Content-Disposition"])
        z = zipfile.ZipFile(io.BytesIO(body))
        return {n: z.read(n).decode() for n in z.namelist()}

    def test_redacted_and_never_secrets(self):
        self.start()
        auth = self.set_password()
        self.prepare()
        files = self.bundle(auth)
        self.assertIn("config.json", files)
        self.assertIn("logs/verify.log", files)
        self.assertIn("last-verify.txt", files)
        self.assertNotIn("secrets.json", files)
        with open(self.svc.secrets_path) as fh:          # the test's own store: its values must appear nowhere
            store = json.load(fh)
        everything = "\n".join(files.values())
        for v in (store["page"]["hash"], store["page"]["salt"], store["session"], self.SECRET, "192.168.1.50",
                  "radarr.lan", "sab.lan", "my-secret-topic-123", "Fast Five", "Hacksaw Ridge", "Fast.Five.2011"):
            self.assertNotIn(v, everything, v)
        cfg = json.loads(files["config.json"])
        self.assertTrue(cfg["instances"]["radarr"]["url"].startswith("http://host-"))
        self.assertEqual(cfg["sab"]["api_key_env"], "SAB_API_KEY")       # the variable's name is not a secret
        self.assertIn("VERIFY PASSED", files["last-verify.txt"])
        self.assertIn("jobs", json.loads(files["jobs.json"]))
        with_titles = self.bundle(auth, titles=True)
        self.assertIn("Hacksaw Ridge", with_titles["logs/queue-clean.log"])
        self.assertIn("overlay.json", with_titles)
        self.assertNotIn("192.168.1.50", "\n".join(with_titles.values()))   # hosts stay hidden either way

    def test_needs_login_same_origin_and_a_password(self):
        self.start()
        self.assertEqual(self.req("POST", "/settings/bundle", self.origin)[0], 400)        # no login on the page
        auth = self.set_password()
        self.assertIn(self.req("POST", "/settings/bundle", self.origin)[0], (401, 303))
        self.assertEqual(self.req("POST", "/settings/bundle", auth)[0], 403)                 # no Origin
        self.assertEqual(self.req("POST", "/settings/bundle", dict(auth, Origin="http://evil.example"))[0], 403)
        self.assertIn("Download support bundle", self.req("GET", "/system/about", auth)[1].decode())   # moved
        self.assertNotIn("Download support bundle", self.req("GET", "/settings", auth)[1].decode())

    def test_bearer_token_alone_is_refused(self):
        self.start(D.TOKEN)
        self.assertEqual(self.req("POST", "/settings/bundle", {"Authorization": f"Bearer {D.TOKEN}"})[0], 403)
        code, body, _ = self.req("POST", "/settings/bundle", dict(self.origin, Authorization=f"Bearer {D.TOKEN}"))
        self.assertEqual(code, 200)
        z = zipfile.ZipFile(io.BytesIO(body))
        self.assertFalse(any(D.TOKEN in z.read(n).decode() for n in z.namelist()))

    def test_bearer_token_alone_never_reaches_settings_posts(self):
        """the page password, keys, key tests and notify test are same-origin only, like the config save"""
        self.start(D.TOKEN)
        for path in S.SETTINGS_POSTS:
            for hdr in ({"Authorization": f"Bearer {D.TOKEN}"},
                        {"Authorization": f"Bearer {D.TOKEN}", "Origin": "http://evil.example"}):
                self.assertEqual(self.req("POST", path, hdr, {"env": "RADARR_API_KEY", "key": "x"})[0], 403,
                                 (path, hdr))

    def test_bearer_token_alone_never_reaches_a_recommendation(self):
        """Apps' recommendation Hide / Show again is the owner's browser's, not an API (docs/write-gates.md: a bearer
        token is for Run now, Stop upgrade search, and To fix's and Setup's Hide only)"""
        self.start(D.TOKEN)
        bearer = {"Authorization": f"Bearer {D.TOKEN}"}
        for hdr in (bearer, dict(bearer, Origin="http://evil.example"), {"X-Optimizearr-Token": D.TOKEN}):
            self.assertEqual(self.req("POST", S.REC_POST, hdr, {"key": "cleanuparr", "hide": "1"})[0], 403, hdr)
        self.assertNotIn("rec:cleanuparr", self.svc.ignored)
        # the owner's own page still hides it: same origin plus the login
        self.assertEqual(self.req("POST", S.REC_POST, dict(self.origin, **bearer), {"key": "cleanuparr", "hide": "1"})[0],
                         303)
        self.assertEqual(self.svc.ignored.get("rec:cleanuparr"), "forever")

    def test_bearer_token_alone_never_logs_out_or_hides_in_bulk(self):
        """Log out everywhere and To fix's Hide selected are the owner's browser's, not an API (docs/write-gates.md:
        a bearer token is for Run now, Stop upgrade search, To fix's one-row Hide and Setup's Hide only)"""
        self.start(D.TOKEN)
        bearer = {"Authorization": f"Bearer {D.TOKEN}"}
        for hdr in (bearer, dict(bearer, Origin="http://evil.example"), {"X-Optimizearr-Token": D.TOKEN}):
            self.assertEqual(self.req("POST", "/logout", hdr, {"confirmed": "1"})[0], 403, hdr)
            self.assertEqual(self.req("POST", S.BULK_HIDE_POST, hdr, {"key": "x"})[0], 403, hdr)
        # the owner's own page still reaches both: same origin plus the login
        ok = dict(self.origin, **bearer)
        self.assertNotEqual(self.req("POST", S.BULK_HIDE_POST, ok, {"key": "x"})[0], 403)
        self.assertNotEqual(self.req("POST", "/logout", ok, {"confirmed": "1"})[0], 403)

    def test_bearer_token_alone_never_reaches_changes_posts(self):
        """every Changes POST (stage, unstage, Discard, Run plan) is same-origin only too"""
        self.start(D.TOKEN)
        bearer = {"Authorization": f"Bearer {D.TOKEN}"}
        for path in S.CHANGE_POSTS:
            for hdr in (bearer, dict(bearer, Origin="http://evil.example")):
                self.assertEqual(self.req("POST", path, hdr, {"group": "ZZNEW", "tier": "qxr", "confirmed": "1"})[0],
                                 403, (path, hdr))
        self.assertFalse(os.path.exists(self.svc.pending_dir))
        self.assertNotIn("plan", self.svc.queue)
        # the owner's own page still stages, plans and discards: same origin plus the login
        ok = dict(self.origin, **bearer)
        self.assertIn(self.req("POST", "/changes/move", ok, {"group": "ZZNEW", "tier": "qxr"})[0], (200, 303))
        self.assertTrue(os.path.exists(self.svc.pending_dir))
        self.assertEqual(self.req("POST", "/changes/plan", ok, {})[0], 200)
        self.assertIn("plan", self.svc.queue)
        self.assertEqual(self.req("POST", "/changes/discard", bearer, {"confirmed": "1"})[0], 403)
        self.assertTrue(os.path.exists(self.svc.pending_dir))
        self.assertEqual(self.req("POST", "/changes/discard", ok, {"confirmed": "1"})[0], 200)
        self.assertFalse(os.path.exists(self.svc.pending_dir))


# ---------------------------------------------------------------- 5. Lidarr / Readarr / Whisparr, read-only
class FakeOther:
    def __init__(self, app, status=None, fail=()):
        self.app, self.fail, self.paths = app, set(fail), []
        self.status = status or {"appName": app.capitalize(), "version": "1.2.3"}

    def get(self, p):
        self.paths.append(p)
        if p in self.fail:
            raise RuntimeError("boom apikey=0123456789abcdef0123456789abcdef")
        return {"/system/status": self.status,
                "/health": [{"source": "IndexerStatusCheck", "type": "warning", "message": "x"}],
                "/config/naming": {"renameBooks": False, "standardBookFormat": "{Book Title}", "id": 1},
                "/config/mediamanagement": {"recycleBin": "", "copyUsingHardlinks": False, "id": 1}}.get(p)

    def put(self, *a, **k):
        raise AssertionError("a write")

    post = delete = put


class OtherArrs(unittest.TestCase):
    def setUp(self):
        self.model = T.Model(config_path=I.CONFIG, need_overlay=False)

    def test_reads_only_and_findings(self):
        made = {}

        def mk(base, key, app, n):
            made[n] = (base, FakeOther(app))
            return made[n][1]
        disc = {"binhex-lidarr": ("http://h:8686/api/v3", "k"), "readarr": ("http://h:8787/api/v3", "k"),
                "whisparr": ("http://h:6969/api/v3", "k"), "binhex-radarr": ("http://h:7878/api/v3", "k")}
        out = T.other_arrs(self.model, disc, make_client=mk)
        self.assertEqual(sorted(out), ["binhex-lidarr", "readarr", "whisparr"])          # Radarr is connect()'s
        self.assertEqual(made["readarr"][0], "http://h:8787/api/v1")
        self.assertEqual(made["whisparr"][0], "http://h:6969/api/v3")
        r = out["readarr"]
        self.assertTrue(r["read_only"])
        self.assertEqual(r["version"], "1.2.3")
        self.assertIn("only read", r["writes"])
        checks = {f["check"] for f in r["findings"]}
        self.assertTrue({"recycle-bin", "hardlinks", "naming"} <= checks, checks)
        self.assertEqual(r["settings"]["naming"]["standardBookFormat"], "{Book Title}")
        self.assertNotIn("id", r["settings"]["naming"])
        for _, c in made.values():
            self.assertTrue(all(p.startswith(("/system", "/health", "/config")) for p in c.paths))
        self.assertEqual(T.other_arrs(self.model, disc, skip={"readarr"}, make_client=mk).keys(),
                         {"binhex-lidarr", "whisparr"})

    def test_one_no_longer_found_stays_as_not_found(self):
        """1.3.0 (171e): a Lidarr discovery didn't find dropped out of the Apps check, as if it had been removed"""
        was = {"at": "2026-12-01T04:00:00", "instances": {
            "lidarr": {"app": "lidarr", "read_only": True, "version": "2.9", "ui": "http://h:8686", "settings": {"naming": {"renameTracks": False}},
                       "findings": [T.finding("info", "naming", "renaming is off")]},
            "readarr": {"app": "readarr", "read_only": True, "findings": []}, "radarr": {"app": "radarr", "findings": []}}}
        missed = {}

        def ask(prev, at, only=None, skip=()):
            return T.other_arrs_not_found(prev, {"readarr": {}}, only, skip, at, missed)
        got = ask(was, "2026-12-08T04:00:00")
        self.assertEqual(list(got), ["lidarr"])                  # not a Radarr: connect() lists one it can't reach
        f = got["lidarr"]["findings"][0]
        self.assertEqual((f["check"], got["lidarr"]["not_found_since"]), ("not-found", "2026-12-08T04:00:00"))
        self.assertIn("not found now (first missed 2026-12-08)", f["msg"])
        self.assertNotRegex(json.dumps(f), r"\bgone\b|was removed")
        T.keep_unread(got, was, missed)                          # what the last check found there is kept
        self.assertIn("naming", [x["check"] for x in got["lidarr"]["findings"]])
        later = {"instances": got}
        self.assertEqual(ask(later, "2027-01-06T04:00:00")["lidarr"]["not_found_since"], "2026-12-08T04:00:00")
        self.assertEqual(ask(later, "2027-01-08T04:00:00"), {})                          # over 30 days
        self.assertEqual((ask(was, "2026-12-08T04:00:00", only=["radarr"]), ask(was, "2026-12-08T04:00:00", skip={"lidarr"})), ({}, {}))
        self.assertIn("not-found", S.CHECK_WORDS)
        self.assertIn("not-found", S.CHECK_MEANS)

    def test_wrong_app_and_errors_are_findings(self):
        r = T.other_arr_read("whisparr", "whisparr", "http://h/api/v3", "k",
                             lambda *a: FakeOther("whisparr", {"appName": "Radarr", "version": "5"}))
        self.assertEqual(r["findings"][0]["check"], "app")
        r = T.other_arr_read("readarr", "readarr", "http://h/api/v3", "k",
                             lambda *a: FakeOther("readarr", fail={"/system/status"}))
        self.assertEqual(r["findings"][0]["check"], "unreachable")
        self.assertNotIn("0123456789abcdef", json.dumps(r))

    def test_version_gate_refuses_writes_whatever_the_list_says(self):
        self.model.c.setdefault("decisions", {})["allow_untested_arr_versions"] = ["readarr 1", "whisparr 2"]
        for app, ver in (("readarr", "0.4.0"), ("readarr", "1.0"), ("whisparr", "2.0.0")):
            self.assertIn("only read", T.version_gate(self.model, app, ver)[0])
        self.assertIsNone(T.version_gate(self.model, "lidarr", "3.1.6")[0])

    def test_config_accepts_the_new_names_only(self):
        with open(I.CONFIG) as fh:
            c = json.load(fh)
        d = os.path.dirname(os.path.abspath(__file__))
        import tempfile
        tmp = tempfile.mkdtemp()
        self.addCleanup(__import__("shutil").rmtree, tmp, True)
        p = os.path.join(tmp, "instances.json")
        for ok, val in ((True, ["readarr 1", "whisparr 3", "lidarr 4"]), (False, ["prowlarr 2"]),
                        (False, ["readarr"])):
            c.setdefault("decisions", {})["allow_untested_arr_versions"] = val
            with open(p, "w") as fh:
                json.dump(c, fh)
            if ok:
                T.Model(config_path=p, need_overlay=False)
            else:
                with self.assertRaises(T.Abort, msg=val):
                    T.Model(config_path=p, need_overlay=False)
        self.assertTrue(d)

    def test_fleet_page_marks_them_read_only(self):
        rep = {"at": "x", "instances": {"readarr": {"app": "readarr", "version": "0.4", "read_only": True,
                                                    "protected": True, "health": [],
                                                    "findings": [{"sev": "warn", "check": "recycle-bin",
                                                                  "msg": "no recycle bin"}],
                                                    "settings": {"naming": {"renameBooks": False},
                                                                 "mediamanagement": {"recycleBin": ""}}}}}
        html = S.render_fleet(S.clean_report("fleet", rep))
        self.assertIn("Only reads: never changed", html)
        self.assertIn("Lidarr, Readarr and Whisparr", html)
        self.assertIn("renameBooks", html)


# ---------------------------------------------------------------- 6. waiting to unpack
class Unpack(unittest.TestCase):
    def setUp(self):
        self.model = T.Model(config_path=I.CONFIG, need_overlay=False)
        self.cfg = T.queue_clean_settings(self.model)

    def rec(self, i, msgs=(), files=None, state="importBlocked", **kw):
        sm = [{"title": f, "messages": list(msgs)} for f in (files or ["Some.Movie.2020.1080p.WEB-DL.x265-GRP"])]
        r = {"id": i, "downloadId": f"D{i}", "title": "Some.Movie.2020.1080p.WEB-DL.x265-GRP", "protocol": "torrent",
             "size": 5e9, "sizeleft": 0, "status": "completed", "trackedDownloadState": state,
             "trackedDownloadStatus": "warning", "statusMessages": sm, "movie": {"title": "Some Movie", "runtime": 100},
             "movieId": 1, "added": "2026-12-01T00:00:00Z"}
        r.update(kw)
        return r

    def classify(self, r, **kw):
        return T.classify_download(self.model, "radarr", [r], self.cfg, **kw)

    def test_archive_messages_and_names_wait(self):
        r = self.rec(1, ["Found archive file, might need to be extracted"])
        self.assertEqual(self.classify(r)[0], "unpacking")
        self.assertEqual(self.classify(r, unpack=False)[0], "failed_import")        # as before, once the wait is over
        r = self.rec(2, ["No files found are eligible for import"], files=["x.part01.rar", "x.part02.rar", "x.r00"])
        self.assertEqual(self.classify(r)[0], "unpacking")
        self.assertEqual(self.classify(self.rec(3, ["Unpacking"]))[0], "unpacking")

    def test_broken_archives_are_still_failures(self):
        for msg in ("Archive is password protected", "Unpacking failed, CRC error", "Unexpected end of archive",
                    "Extraction failed: missing volume"):
            self.assertNotEqual(self.classify(self.rec(1, [msg]))[0], "unpacking", msg)
        r = self.rec(2, ["No files found are eligible for import"], files=["x.rar", "x.mkv"])
        self.assertNotEqual(self.classify(r)[0], "unpacking")                       # a video is there already
        r = self.rec(3, ["Not an upgrade for existing movie file(s). Found archive file"])
        self.assertEqual(self.classify(r)[0], "not_upgrade")

    class Cli:
        def __init__(self, recs, mi=None):
            self.recs, self.mi, self.paths = recs, mi, []

        def get(self, p):
            self.paths.append(p)
            if p.startswith("/queue?"):
                return {"totalRecords": len(self.recs), "records": self.recs}
            if p.startswith("/manualimport"):
                return self.mi
            return []

    def test_no_strikes_while_waiting_then_checked_after_the_limit(self):
        recs = [self.rec(1, ["Found archive file, might need to be extracted"])]
        strikes = {}
        rows = T.queue_clean(self.model, "radarr", self.Cli(recs), "radarr", self.cfg, strikes, 1000.0, {})
        self.assertEqual([(r["category"], r["act"]) for r in rows], [("unpacking", False)])
        self.assertNotIn("radarr:D1:failed_import", strikes)
        later = 1000.0 + 25 * 3600
        rows = T.queue_clean(self.model, "radarr", self.Cli(recs), "radarr", self.cfg, strikes, later, {})
        self.assertEqual(rows[0]["category"], "failed_import")
        self.assertIn("waited 25 h", rows[0]["unpack_waited"])
        self.assertEqual(strikes["radarr:D1:failed_import"]["count"], 1)            # strikes start only now
        self.assertEqual(strikes["radarr:D1:unpacking"]["seen"], later)              # the wait stays over

    def test_archivefile_rejection_waits_too(self):
        mi = [{"customFormatScore": 0, "rejections": [{"reason": "ArchiveFile", "message": "archive"}]}]
        recs = [self.rec(1, ["No files found are eligible for import"])]
        rows = T.queue_clean(self.model, "radarr", self.Cli(recs, mi), "radarr", self.cfg, {}, 1000.0, {})
        self.assertEqual(rows[0]["category"], "unpacking")

    def test_usenet_audit_labels_it(self):
        r = dict(self.rec(1, ["Found archive file, might need to be extracted"]), instance="radarr")
        f = T.usenet_findings({"queue": {}, "history": []}, [r], [])
        self.assertEqual([x["kind"] for x in f], ["unpacking"])

    def test_queue_page_heading(self):
        rep = {"at": "x", "applied": False, "settings": self.cfg, "safety_stop": [], "rows": [
            {"instance": "radarr", "queue_id": 1, "downloadId": "D1", "title": "Some Movie", "release": "r",
             "category": "unpacking", "detail": "waiting to unpack", "strikes": 1, "act": False, "waiting": ""}]}
        html = S.render_queue(S.clean_report("queue", rep), None, "cmd")
        self.assertIn("Waiting to unpack <span class=mut>(1)</span>", html)


if __name__ == "__main__":
    unittest.main()
