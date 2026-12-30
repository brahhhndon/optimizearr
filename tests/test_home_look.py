"""1.2.4: who may read what without the owner's login. First half: the names of people who requested something show
only to the owner's login. Second half: the login choice "Password for me, home can look".

The routes are walked from the handler's own code (tests/test_login_choice.py), so a new route is covered the day it is
written. Every name and address here is made up. Run from the tool folder:
python3 -m unittest discover -s tests -v"""
import copy
import datetime
import ipaddress
import json
import os
import re
import shutil
import sys
import tempfile
import types
import unittest
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.dirname(HERE))
import _testenv  # noqa: E402,F401  each test starts clean (tests/_testenv.py)
import test_login_choice as L  # noqa: E402

S = L.S
PW, VPW = L.PW, "a viewer's pass phrase"
MARK = "-marker"                    # in every made-up person's name; compared in lower case
HOME = "192.168.1.50"
NAMES = {"req": "Zelda-Marker", "keep": "Rulo-Marker", "skip": "Skipper-Marker", "fav": "Fay-Marker",
         "all": "Wanda-Marker", "alert": "Alma-Marker", "old": "Olda-Marker"}
LS_LIB = {"section": "Movies", "watched_more_than_days": 90, "keep_requested_by": [NAMES["keep"]],
          "skip_requesters": [NAMES["skip"]], "skip_favorites": True, "favorites_users": [NAMES["fav"]],
          "require_all_users_watched": [NAMES["all"]]}
# more addresses than the walk finds: each view a name could be in
MORE = ["/fix?area=requests", "/fix?tab=problems", "/fix?tab=suggestions", "/fix?ignored=1", "/fix?q=marker",
        "/fix/review?area=requests", "/fix/review?area=all", "/fix/export?fmt=json", "/fix/export?fmt=csv&area=requests",
        "/system/logs?job=requests-audit", "/system/logs?job=leaving-soon", "/system/logs?job=service",
        "/system/logs?job=requests-audit&q=marker", "/find?q=Made+Up", "/leaving-soon?why=Made+Up&lib=radarr",
        "/activity?kind=all", "/activity?q=marker", "/report/weekly?weeks_ago=1", "/ui/api/find?q=marker",
        "/upgrades?lib=radarr&found=lost"]


class Base(L.Base):
    def seed(self):
        """one made-up name in every place this tool keeps one"""
        sd, w = self.svc.state_dir, self.wj
        w(os.path.join(sd, "requests-audit.json"), {"at": "2026-12-24T07:00:00", "days": 60, "not_read": [], "unread": {},
          "requests": [{"id": 7, "type": "movie", "title": "Made Up Film", "year": "2020", "is4k": False,
                        "requested_by": NAMES["req"], "created": "2026-12-01", "status": "approved",
                        "media_status": "processing", "seasons": [], "instances": ["radarr"],
                        "blocker": "radarr: no release found", "detail": []},
                       {"id": 8, "type": "movie", "title": "Made Up Two", "instances": [], "requested_by": NAMES["req"],
                        "created": "2026-12-02", "blocker": "waiting for approval in Seerr", "detail": []}]})
        why = "requested by " + NAMES["old"].lower()
        row = {"title": "Made Up Film", "year": 2020, "key": "tmdb:1", "id": 1, "reason": why, "why": why,
               "entered": 1766000000, "deadline": 1767000000}
        w(os.path.join(sd, S.arrtool.LEAVING_SOON_REPORT), {"at": "2026-12-24T07:00:00", "mode": "apply", "enabled": True,
          "libraries": [{"instance": "radarr", "section": "Movies", "in": [row], "added": [row], "removed": [row],
                         "past_grace": [row], "waiting": 0, "notes": [f"Made Up Film: {why}"], "failed": [],
                         "skipped": {why: 1}}]})
        for job, line in (("requests-audit", f"  #7 movie Made Up Film (2020): requested 2026-12-01 by {NAMES['req']}; "
                                             "Seerr: approved, processing"),
                          ("leaving-soon", f"  - Made Up Film (2020)  {why}")):
            with open(os.path.join(sd, "logs", f"{job}.log"), "a") as fh:
                fh.write(f"===== 12-24 07:00 {job}\n{line}\n")
        os.makedirs(os.path.join(sd, "journals"), exist_ok=True)
        with open(os.path.join(sd, "journals", "leaving-soon-20261224-070000.jsonl"), "w") as fh:
            fh.write(json.dumps({"at": "2026-12-24T07:00:00", "instance": "plex", "instance_name": "radarr", "phase": "ok",
                                 "ls_op": "remove", "key": "tmdb:1", "title": "Made Up Film", "why": why,
                                 "reason": why}) + "\n")
        more = {"seerr": {"url": "http://seerr.local", "api_key_env": "SEERR_KEY"},
                "tautulli": {"url": "http://tautulli.local", "api_key_env": "TAUTULLI_KEY"},
                "plex": {"url": "http://plex.local:32400", "token_env": "PLEX_TOKEN"},
                "leaving_soon": {"enabled": True, "libraries": {"radarr": copy.deepcopy(LS_LIB)}},
                "notify": {"targets": [{"type": "ntfy", "url": "http://ntfy.local/x", "requester": NAMES["alert"]}]}}
        self.svc.cfg.update(copy.deepcopy(more))
        with open(self.svc.config_path) as fh:
            old = json.load(fh)
        self.backup = "instances-20261224-070000.json"
        w(os.path.join(sd, "config-backups", self.backup), old)
        w(self.svc.config_path, dict(old, **copy.deepcopy(more)))
        for what in (S.notify_add_words("ntfy", {"requester": NAMES["alert"]}, False, True),
                     "the " + S.target_words(more["notify"]["targets"][0])):
            self.svc.log("service").write(f"12-24 07:00 config saved from Settings: {what} (old copy in "
                                          "state/config-backups)\n")
        self.svc.page_changed()

    @staticmethod
    def wj(path, d):
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w") as fh:
            json.dump(d, fh)

    def pages(self):
        tabs = [f"/settings?tab={t}" for t, _ in S.SETTINGS_TABS] + [f"/settings?tab=general&diff={self.backup}"]
        return [p for p in sorted(set(L.get_paths()) | set(MORE) | set(tabs)) if not p.startswith(S.LOG_STREAM_PATH)]

    def named(self, headers):
        """{address: the names found in its answer}, headers and all"""
        out = {}
        with mock.patch.object(self.svc, "ls_why", lambda *a: [f"radarr: out, requested by {NAMES['old']}"]):
            for p in self.pages():
                c, b, h = self.req("GET", p, headers)
                text = (b.decode("utf-8", "replace") + repr(h)).lower()
                got = sorted(set(re.findall(r"[a-z]+" + MARK, text)))
                if got:
                    out[p] = got
        return out

    def none(self, got):
        self.assertEqual(got, {}, "\n" + "\n".join(f"{p}: {', '.join(n)}" for p, n in got.items()))

    def cookie(self, pw):
        r = self.req("POST", "/login", self.html(), {"token": pw})
        self.assertEqual(r[0], 303)
        return dict(self.html(), Cookie=r[2]["Set-Cookie"].split(";")[0])


class Names(Base):
    maxDiff = None

    def test_lines_from_before(self):
        for was, now in (
                ("  #7 movie Film (2020): requested 2026-12-01 by Ann; Bo; Seerr: approved, x",
                 "  #7 movie Film (2020): requested 2026-12-01; Seerr: approved, x"),
                ("requested by ann", "requested by someone whose requests stay"),
                ("requested by someone else", "requested by someone whose requests stay"),
                ("requested by someone whose requests stay", "requested by someone whose requests stay"),
                ("the ntfy target that sends only the Leaving Soon notice for Ann (old copy in state)",
                 "the ntfy target that sends only the Leaving Soon notice for one requester (old copy in state)"),
                ("a target that gets only Ann's Leaving Soon notice, with", "a target that gets only one requester's "
                                                                            "Leaving Soon notice, with"),
                ("LEAVING SOON FOR e2c2d360fde2e6e4: 1 title(s) you asked for: Made Up Film",
                 "LEAVING SOON FOR one requester: 1 title(s) you asked for: Made Up Film"),
                ("12-24 07:00 requester notice e2c2d360fde2e6e4", "12-24 07:00 requester notice sent"),
                ("requested recently", "requested recently"), ("", "")):
            self.assertEqual(S.no_names(was), now)

    def test_a_jobs_one_line_result_has_no_hash(self):
        h = "e2c2d360fde2e6e4"
        for lines in ([f"LEAVING SOON FOR {h}: 1 title(s) you asked for: Film"], ["x", f"requester notice {h}"]):
            self.assertNotIn(h, S.summary_of(lines))
            self.assertTrue(S.summary_of(lines))

    def test_no_page_shows_the_hash_of_a_name(self):
        """a guessed name hashes to the same 16 characters, so the hash says who asked for what"""
        self.start()
        self.svc.set_open()
        self.seed()
        h = S.arrtool._ls_user_hash(NAMES["alert"])
        logs = os.path.join(self.svc.state_dir, "logs")
        with open(os.path.join(logs, "leaving-soon.log"), "a") as fh:
            fh.write(f"LEAVING SOON FOR {h}: 1 title(s) you requested are in 'Leaving Soon': Made Up Film\n")
        self.svc.log("service").write(f"12-24 07:00 requester notice {h}\n")
        self.svc.page_changed()
        for p in self.pages():
            self.assertNotIn(h, self.req("GET", p, self.html())[1].decode("utf-8", "replace"), p)
        page = self.req("GET", "/system/logs?job=leaving-soon", self.html())[1].decode()
        self.assertIn("LEAVING SOON FOR one requester", page)
        lines, _, _ = S.log_stream_read(os.path.join(logs, "leaving-soon.log"), "0.0")
        self.assertNotIn(h, repr(lines))

    def test_the_live_log(self):
        self.start()
        self.svc.set_open()
        self.seed()
        lines, _, _ = S.log_stream_read(os.path.join(self.svc.state_dir, "logs", "requests-audit.log"), "0.0")
        self.assertIn("Made Up Film", repr(lines))
        self.assertNotIn(MARK, repr(lines).lower())

    def test_a_saved_target_is_not_named_in_the_log(self):
        self.start()
        self.svc.save_config(lambda c: c.setdefault("sweep", {}).update(batch=3),
                             "the " + S.target_words({"type": "ntfy", "requester": NAMES["alert"]}))
        with open(os.path.join(self.svc.state_dir, "logs", "service.log")) as fh:
            log = fh.read()
        self.assertIn("only the Leaving Soon notice for one requester (old copy in", log)
        self.assertNotIn(MARK, log.lower())

    def test_no_answer_kept_for_the_owner_reaches_another(self):
        """the page cache and an ETag: the same address, the owner first, then a viewer with the owner's ETag"""
        self.start()
        self.svc.page_cache = True
        self.svc.set_password(PW, PW, first=True)
        self.svc.set_viewer_password(VPW, VPW)
        self.seed()
        own, view = self.cookie(PW), self.cookie(VPW)
        for p in ("/fix?area=requests", "/leaving-soon", "/api/fix", "/fix?area=requests"):
            for _ in range(2):
                c, b, h = self.req("GET", p, own)
                self.assertIn(MARK, b.decode().lower(), p)
            c, b, _ = self.req("GET", p, dict(view, **({"If-None-Match": h["ETag"]} if "ETag" in h else {})))
            self.assertEqual(c, 200, p)
            self.assertNotIn(MARK, b.decode().lower(), p)

    def test_no_login_on_this_network(self):
        self.start()
        self.svc.set_open()
        self.seed()
        self.none(self.named(self.html()))

    def test_a_viewer(self):
        self.start()
        self.svc.set_password(PW, PW, first=True)
        self.svc.set_viewer_password(VPW, VPW)
        self.seed()
        self.none(self.named(self.cookie(VPW)))

    def test_an_imported_list_of_people(self):
        """1.2.8: staged from a Janitorr file, and still in the plan's own copy after Unstage"""
        self.start()
        self.svc.set_password(PW, PW, first=True)
        self.svc.set_viewer_password(VPW, VPW)
        self.seed()
        edit = {"kind": "import", "source": "janitorr", "id": "", "key": "import:janitorr", "instances": {}, "blocks": {
            "leaving_soon": {"libraries": {"radarr": {"skip_favorites": True, "favorites_users": ["Nia-Marker", "Omar-Marker"]}}},
            "queue_clean": {"ignore": {"trackers": ["new.example"]}}}}
        with open(self.svc.config_path) as fh:
            cfg = json.load(fh)
        cfg["queue_clean"] = {"ignore": {"trackers": ["own-tracker.example"]}}
        self.wj(self.svc.config_path, cfg)
        self.svc.page_changed()
        view = self.cookie(VPW)
        for staged in ([edit], []):
            self.svc.plan_result = {"at": "2026-12-24T07:00:00", "rc": 0, "edits": [copy.deepcopy(edit)]}
            with mock.patch.object(self.svc, "pending_edits", lambda _s=staged: copy.deepcopy(_s)):
                for p in ("/changes", "/api/changes"):
                    c, b, _ = self.req("GET", p, view)
                    self.assertEqual((c, re.findall("[a-z]+" + MARK, b.decode().lower())), (200, []), p)
                api = json.loads(b)
                self.assertEqual(self.svc.changes_status()["plan"]["edits"], [edit])             # the plan's own copy is whole
                self.assertEqual(api["plan"]["stale"], not staged)
                for es in (api["plan"]["edits"], api["edits"] if staged else api["plan"]["edits"]):
                    self.assertEqual(es[0]["blocks"]["leaving_soon"]["libraries"]["radarr"]["favorites_users"], [S.LS_SOMEONE])
                if staged:
                    page = self.req("GET", "/changes", view)[1].decode()
                    self.assertIn("added to yours, together: 3 people", page)
                    self.assertIn("added to yours, together: 2 names", page)
                    self.assertNotIn("own-tracker", page)
                    own = self.req("GET", "/changes", self.cookie(PW))[1].decode()
                    self.assertIn("added to yours, together: own-tracker.example, new.example", own)
                    self.assertIn("added to yours, together: 3 people", own)

    def test_open_pages(self):
        self.start(L.TOKEN, token_for="post")
        self.seed()
        self.none(self.named(self.html()))

    def test_the_owner_still_reads_them(self):
        self.start()
        self.svc.set_password(PW, PW, first=True)
        self.seed()
        got = self.named(self.cookie(PW))
        self.assertEqual(self.req("GET", "/changes", self.cookie(PW))[0], 200)      # the made-up config is a good one
        for p in ("/fix?area=requests", "/fix/review?area=requests", "/api/fix", "/fix/export?fmt=json"):
            self.assertIn("zelda-marker", got.get(p, []), p)
        self.assertIn("rulo-marker", got["/leaving-soon"])


# read in a real container on Docker's default bridge network
BRIDGE_ROUTE = ("Iface\tDestination\tGateway \tFlags\tRefCnt\tUse\tMetric\tMask\t\tMTU\tWindow\tIRTT\n"
                "eth0\t00000000\t01D7A8C0\t0003\t0\t0\t0\t00000000\t0\t0\t0\n"
                "eth0\t00D7A8C0\t00000000\t0001\t0\t0\t0\t00FFFFFF\t0\t0\t0\n")
GATES = frozenset({"192.168.1.1", "172.18.0.1"})


class Home(Base):
    """Password for me, home can look"""
    maxDiff = None

    def start(self, *a, on=True, **service):
        super().start(*a, **service)
        for name, val in (("home_never", ""), ("home_gateways", GATES)):
            p = mock.patch.object(S, name, lambda *a, _v=val: _v)
            p.start()
            self.addCleanup(p.stop)
        if not a:
            self.svc.set_password(PW, PW, first=True)
        if on:
            self.svc.set_home_look(True)
        self.peer = HOME
        self.home = {"Host": "192.168.1.10:8090", "Accept": "text/html", "Origin": "http://192.168.1.10:8090"}

    @staticmethod
    def to(h):
        return re.sub(r"error=[0-9a-f]+", "error=", h.get("Location") or "")

    def status(self, headers=None, path="/api/status"):
        return self.req("GET", path, dict(self.home, **(headers or {})))[0]

    def locked(self, headers=None, words=""):
        h = dict(self.home, **(headers or {}))
        c, _, a = self.req("GET", "/queue", h)
        self.assertEqual((c, a.get("Location")), (303, "/login?next=/queue"), words or headers)
        self.assertEqual(self.req("GET", "/api/status", dict(h, Accept="*/*"))[0], 401, words or headers)

    def confirm(self, own, **over):
        body = self.req("POST", S.HOME_POST, own, {"on": "1"})[1]
        return self.req("POST", S.HOME_POST, own, dict({"on": "1", "confirmed": "1", "understood": "1",
                                                        "ctok": _testenv.ctok(body)}, **over))


class Off(Home):
    def test_every_answer_is_the_one_without_a_login(self):
        self.start(on=False)
        self.seed()
        for p in self.pages():
            c, b, h = self.req("GET", p, self.home)
            with mock.patch.object(S.Service, "home_look", lambda s: False):
                c2, b2, h2 = self.req("GET", p, self.home)
            self.assertEqual((c, self.to(h)), (c2, self.to(h2)), p)
            self.assertNotIn(b"looking without a login", b)
        self.locked()

    def test_off_unless_the_entry_says_exactly_on(self):
        self.start(on=False)
        good = self.store()
        for v in (None, {}, True, "on", {"on": 1}, {"on": "true"}, {"at": "x"}, [True]):
            self.write_store(json.dumps(dict(good, home_look=v)))
            self.assertFalse(self.svc.home_look(), v)
            self.locked(words=repr(v))
        self.write_store(json.dumps(dict(good, home_look={"on": True})))
        self.assertEqual(self.status(), 200)

    def test_an_unreadable_store_and_safe_mode_lock_it(self):
        self.start()
        good = json.dumps(self.store())
        self.svc.safe_mode = {"why": "x"}
        self.assertFalse(self.svc.home_look())
        self.svc.safe_mode = None
        self.assertEqual(self.status(), 200)
        self.write_store(good[:-2])
        self.locked()

    def test_a_new_first_password_and_no_login_end_it(self):
        self.start()
        d = self.store()
        d.pop("page")
        self.write_store(json.dumps(d))
        self.assertFalse(self.svc.home_look())
        self.svc.set_password(PW, PW, first=True)
        self.assertNotIn("home_look", self.store())
        self.svc.set_home_look(True)
        d = self.store()
        d.pop("page")
        self.write_store(json.dumps(d))
        self.svc.set_open()
        self.assertNotIn("home_look", self.store())

    def test_a_changed_password_keeps_it(self):
        self.start()
        self.svc.set_password(PW + "2", PW + "2")
        self.assertTrue(self.svc.home_look())


class Reads(Home):
    def test_older_file_lists_stay_with_the_owners_login(self):
        """1.2.7 (I4-2): the comparison of an older file list with now, as a page and as a file, and the list itself"""
        self.start()
        film = {"lib": "radarr", "app": "radarr", "item": 1, "tmdb": 1, "title": "Made Up Lost Film", "year": 2020, "season": None,
                "file": 1, "size": 5 * 10 ** 9, "path": "/m/a.mkv"}
        model = types.SimpleNamespace(state_dir=self.svc.state_dir, c={"instances": {"radarr": {}}})
        for day, rows in ((4, [film]), (11, [])):
            with mock.patch.object(S.arrtool, "now", lambda d=day: datetime.datetime(2026, 1, d, 7).astimezone()):
                S.arrtool.write_storage_files(model, rows, {"radarr": len(rows)})
                S.arrtool.keep_storage_copy(model, {"radarr": len(rows)})
        name = min(S.arrtool.storage_copies(self.svc.state_dir), key=lambda c: c["at"])["name"]
        own = self.cookie(PW)
        self.assertEqual(self.status(), 200)                     # home viewing is on
        for q in ({"view": "gone"}, {"view": "gone", "fmt": "csv"}, {"view": "gone", "fmt": "json"}, {}):
            url = S.page_url(S.STORAGE_COPY_PATH, name=name, **q)
            c, b, _ = self.req("GET", url, own)
            self.assertEqual((c, b"Made Up Lost Film" in b), (200, bool(q)), q)
            c, b, _ = self.req("GET", url, self.home)
            self.assertEqual((c, b"Made Up Lost Film" in b, b[:2] == b"\x1f\x8b"), (403, False, False), q)

    def test_the_viewers_pages_and_nothing_more(self):
        self.start()
        self.svc.set_viewer_password(VPW, VPW)
        self.seed()
        view = self.cookie(VPW)
        for p in self.pages():
            c, b, h = self.req("GET", p, self.home)
            c2, _, h2 = self.req("GET", p, dict(view, Host=self.home["Host"]))
            if p.split("?")[0] == "/settings":
                self.assertEqual((c, h["Location"].split("?")[0]), (303, "/login"), p)
                continue
            if p.split("?")[0] == "/login":
                continue
            self.assertEqual((c, self.to(h)), (c2, self.to(h2)), p)
            for form in re.findall(rb"<form[^>]*method=.?post[^>]*>", b, re.I):
                self.assertRegex(form, rb"action='/ui/(?:theme|width)'", p)
        self.none(self.named(self.home))

    def test_the_update_notice_has_no_words_about_a_missing_button(self):
        au = {"version": "9.9.9", "plan": True, "planned": 3, "staged": False, "old": 4, "old_jobs":
              [["audit", "update"], ["fleet", "update"], ["scorecard", "update"], ["verify", "update"]],
              "new": [], "due": [], "writers": ["keep-fixed"]}
        self.start()
        with mock.patch.object(self.svc, "after_update", lambda: dict(au)):
            got = self.req("GET", "/", self.home)[1].decode()
            own = S.after_update_html(au)
        m = re.search(r"<section[^>]* id=after-update>.*?</section>", got, re.S)
        self.assertIn("Updated to 9.9.9", m[0])
        self.assertIn("The checks run again by themselves.", m[0])
        for w in ("Or now", "this button", "Read the plan", "Run plan"):
            self.assertNotIn(w, m[0])
        self.assertIn("Or now", own)                    # the owner's notice keeps its steps
        self.assertIn("this button", own)

    def test_an_old_address_with_a_key_never_reaches_a_link(self):
        """review of 1.2.4: "Open in Seerr" on To fix held the whole saved address, also in /api/fix"""
        key = "0123456789abcdefmadeup"
        self.start()
        for login in (f"bob:{key}", f"bob:{key}@{key}", f"bob:{key}?{key}", f"bob:{key}#{key}"):
            with self.subTest(login=login):
                self.no_key_in_links(key, f"http://{login}@app.local:7878/base?apikey={key}#{key}")

    def no_key_in_links(self, key, bad):
        self.seed()
        with open(self.svc.config_path) as fh:
            conf = json.load(fh)
        for c in (self.svc.cfg, conf):              # the file too: a page reads it again when it changed
            for b in ("seerr", "tautulli", "plex", "prowlarr", "bazarr", "sab", "jellyfin"):
                c[b] = dict(c[b] if isinstance(c.get(b), dict) else {}, url=bad)
            c.setdefault("notify", {})["base_url"] = bad
            for i in c["instances"].values():
                i["url"] = bad
        self.wj(self.svc.config_path, conf)
        row = {"app": "radarr", "version": "6", "ui": bad, "health": [{"source": "IndexerStatusCheck", "type": "warning",
               "message": "Indexers unavailable due to failures: Made up"}], "findings": [], "settings": {}}
        self.wj(os.path.join(self.svc.state_dir, "fleet.json"), {
            "at": S.iso(S.datetime.datetime.now()), "instances": {n: dict(row) for n in self.svc.cfg["instances"]},
            "unreachable": [], "connect_errors": {}, "unreachable_ui": {"radarr": bad},
            "prowlarr": {"name": "prowlarr", "ui": bad, "health": row["health"], "findings": [], "sync": []}})
        self.svc.page_changed()
        for p in self.pages():
            if not p.startswith("/settings"):
                self.assertNotIn(key, self.req("GET", p, self.home)[1].decode("utf-8", "replace"), p)
        self.assertEqual(self.svc.cfg["seerr"]["url"], bad)                     # the crawl really read these addresses
        links = self.req("GET", "/fix?area=requests", self.home)[1].decode()
        self.assertIn("href='http://app.local:7878/base/requests'", links)      # the link itself stays

    def test_an_older_apps_report_is_cleaned_when_it_is_read(self):
        bad = "http://app.local:7878/base?apikey=madeup"
        rep = S.clean_report("fleet", {"instances": {"radarr": {"ui": bad}}, "prowlarr": {"ui": bad},
                                       "unreachable_ui": {"sonarr": bad}})
        self.assertEqual([rep["instances"]["radarr"]["ui"], rep["prowlarr"]["ui"], rep["unreachable_ui"]["sonarr"]],
                         ["http://app.local:7878/base"] * 3)

    def test_link_base(self):
        for was, now in (("http://a:1/x/?k=1", "http://a:1/x"), ("https://b:c@a/#k", "https://a"), ("http://a/x/", "http://a/x"),
                         ("HTTP://b@a?k", "HTTP://a"), ("http://a/@b", "http://a/@b"), (None, ""), ("scgi://a:1", "scgi://a:1"),
                         ("http://a:7878/x?u=c@d", "http://a:7878/x"), ("http://a:7878/@b", "http://a:7878/@b"),
                         ("http://[fd00::5]:80/x/", "http://[fd00::5]:80/x"), ("http://a:80", "http://a:80")):
            with self.subTest(was=was):
                self.assertEqual(S.arrtool.link_base(was), now)

    def test_link_base_and_a_password_with_any_sign_in_it(self):
        """last look at 1.2.4: the login was cut up to the first @, and not at all with a ? or a # in the password"""
        for login in ("bob:se@cret", "bob:se?cret", "bob:se#cret", "bob:s?e@c#ret", "bob:se cr@et", "bob@mail.example:se@cret", "secret"):
            with self.subTest(login=login):
                self.assertEqual(S.arrtool.link_base(f"http://{login}@app.local/s?k=1"), "http://app.local/s")
        # not to be told from a host and what follows it: no link rather than the start of a password
        for login in ("bob:12#cret", "se?cret", "bob@mail.example:se?cret", "bob:s e?cret", "bob:'se#cret"):
            with self.subTest(login=login):
                self.assertEqual(S.arrtool.link_base(f"http://{login}@app.local/s"), "")

    def test_no_button_is_left_whose_form_is_gone(self):
        body = ("<div class=content><form id=a method=post action='/x'><button>1</button></form><button form=a>dead</button>"
                "<button class=q form='a' name=go>dead</button><form id=b method=get action='/y'></form><button form=b>kept"
                "</button><button>plain</button></div>")
        got = S.viewer_html(body, "/")
        self.assertNotIn("dead", got)
        self.assertIn("<button form=b>kept</button><button>plain</button>", got)
        self.start()
        self.seed()
        self.svc.page_changed()
        for p in self.pages():
            h = self.req("GET", p, self.home)[1].decode("utf-8", "replace")
            ids = set(re.findall(r"<form[^>]*\sid=['\"]?([^\s'\">]+)", h))
            for m in re.finditer(r"<button[^>]*\sform=['\"]?([^\s'\">]+)", h):
                self.assertIn(m[1], ids, f"{p}: {m[0]}")

    def test_the_note_offers_the_login_and_no_log_out(self):
        self.start()
        b = self.req("GET", "/fix?area=requests", self.home)[1].decode()
        self.assertIn("You are looking without a login.", b)
        self.assertIn("href='/login?next=/fix%3Farea%3Drequests'", b)
        self.assertNotIn("/logout", b)
        self.assertNotIn("logged in with", b)
        self.assertEqual(self.req("GET", "/login?next=/fix&r=1", self.home)[0], 200)

    def test_every_post_but_theme_and_width_needs_the_login(self):
        self.start()
        before = self.store()
        for p in L.post_paths() + ["/settings/password", S.HOME_POST]:
            if p == "/login" or p.startswith(S.WEBHOOK_PREFIX):
                continue
            c, _, h = self.req("POST", p, self.home, {"confirmed": "1", "understood": "1", "on": "1"})
            if p in S.VIEWER_OWN_POSTS:
                self.assertNotIn("/login", h.get("Location") or "", p)
                continue
            if c != 404:
                self.assertEqual((c, h.get("Location")), (303, "/login"), p)
            c, _, _ = self.req("POST", p, dict(self.home, Accept="*/*"), {"confirmed": "1"})
            self.assertIn(c, (401, 404), p)
        self.assertEqual(self.store(), before)

    def test_a_false_login_neither_locks_out_nor_raises(self):
        self.start()
        for h in ({"Cookie": f"{S.SESSION_COOKIE}=1.2.3"}, {"Authorization": "Bearer nope"},
                  {"X-Optimizearr-Token": "nope"}):
            self.assertEqual(self.status(h), 200, h)
            self.assertEqual(self.req("GET", "/settings", dict(self.home, **h))[0], 303, h)
            self.assertIn(self.req("POST", "/jobs/run", dict(self.home, **h), {"job": "audit"})[0], (303, 401, 403), h)

    def test_the_owners_login_works_beside_it(self):
        self.start()
        self.seed()
        own = dict(self.cookie(PW), **self.home)
        self.assertEqual(self.req("GET", "/settings?tab=login", own)[0], 200)
        _, b, h = self.req("GET", "/fix?area=requests", own)
        self.assertIn(MARK, b.decode().lower())
        c, b, _ = self.req("GET", "/fix?area=requests", dict(self.home, **{"If-None-Match": h.get("ETag") or "x"}))
        self.assertEqual(c, 200)
        self.assertNotIn(MARK, b.decode().lower())
        # and the other way: a home reader's kept page is no answer for the owner, nor for somebody outside
        _, _, h = self.req("GET", "/fix?area=requests", self.home)
        tag = {"If-None-Match": h.get("ETag") or "x"}
        self.assertEqual(self.req("GET", "/fix?area=requests", dict(own, **tag))[0], 200)
        self.peer = "8.8.8.8"
        self.locked(tag)

    def test_the_key_of_a_kept_page_holds_who_reads(self):
        """a second guard: the role, the cookie and the address are in the key too"""
        self.start()
        self.svc.page_cache = True
        keys, real = [], S.Handler._page_request_key

        def key(h, path, role):
            was = h._owner, h._home
            for h._owner, h._home in ((False, False), (True, False), (False, True)):
                keys.append(real(h, path, role))
            h._owner, h._home = was
            return real(h, path, role)
        with mock.patch.object(S.Handler, "_page_request_key", key):
            self.status(path="/fix")
        self.assertGreaterEqual(len(keys), 3)
        self.assertNotIn(None, keys[:3])
        self.assertEqual(len(set(keys[:3])), 3)

    def test_the_confirm_names_the_dangers(self):
        for w in ("forwarded to the internet", "nginx or HAProxy", "guests on a Wi-Fi of their own"):
            self.assertIn(w, S.HOME_CANT_TELL)
        for w in ("isn't forwarded to the internet", "no proxy or tunnel stands in front"):
            self.assertIn(w, S.HOME_TICK)
        self.assertIn("or a tunnel, stands in front of it", S.HOME_CANT_TELL)
        self.assertIn("A tag's name shows, also when it holds a person's name", S.HOME_KEEPS)
        self.assertIn("Where the page sees that a visitor comes from outside", S.HOME_KEEPS)     # never more than it can see
        self.assertNotIn("can't tell", S.HOME_KEEPS)
        self.assertIn("ends in .1 or .254", S.HOME_HERE_WORDS["gateway"])

    def test_with_the_token(self):
        self.start(L.TOKEN)
        self.assertEqual(self.status(), 200)
        self.assertEqual(self.req("GET", "/settings", self.home)[0], 303)


class Who(Home):
    """who counts as home: every doubt is the login page"""

    def test_addresses(self):
        self.start()
        for peer in (HOME, "10.1.2.3", "192.168.1.11", "192.168.1.253", "192.168.128.9", "172.20.0.9", "::ffff:192.168.1.50"):
            self.peer = peer
            self.assertEqual(self.status(), 200, peer)
        for peer in ("8.8.8.8", "100.64.0.9", "fd7a:115c:a1e0::9", "fd00::9", "fe80::9", "::1", "2001:4860:4860::8888",
                     "::ffff:8.8.8.8", "127.0.0.1", "::ffff:127.0.0.1", "192.168.1.1", "172.18.0.1",
                     "::ffff:172.18.0.1", "192.168.65.1", "192.168.65.3", "192.168.127.1", "192.168.127.2",
                     "192.168.0.1", "192.168.178.1", "192.168.1.254", "::ffff:192.168.2.254", "10.0.0.1", "0.0.0.0", "", "x"):
            self.peer = peer or " "
            self.locked(words=peer)

    def test_the_servers_own_address(self):
        self.start()
        self.peer = "192.168.1.10"
        self.assertEqual(self.status(), 200)
        with mock.patch.object(self.srv.RequestHandlerClass, "_sock_addr", lambda h: "192.168.1.10"):
            self.locked()
            self.peer = "127.0.0.1"
            self.locked()

    def test_a_proxy(self):
        self.start()
        names = S.PROXY_HEADERS + ("X-Forwarded-Server", "Via", "CF-Ray", "Remote-User", "Tailscale-User-Login",
                                   "X-Host", "x_scheme", "Front-End-Https", "Remote-Email", "Remote-Name", "Remote-Groups",
                                   "Pangolin-User")
        for n in names:
            for v in ("192.168.1.50", ""):
                self.locked({n: v})
        self.locked({"Connection": "close"})
        host = "Host: 192.168.1.10"
        self.assertEqual(self.raw(["GET /api/status HTTP/1.0", host])[0], 401)
        self.assertEqual(self.raw(["GET /api/status HTTP/1.1", host, "Foo : bar", "Connection: close"])[0], 401)
        self.assertEqual(self.raw(["GET /api/status HTTP/1.1", host, "Connection: keep-alive", "Connection: close"])[0], 401)

    def test_a_listed_proxy(self):
        self.start(trusted_proxy={"nets": (ipaddress.ip_network("192.168.1.50/32"),), "header": None})
        self.locked()
        self.peer = "192.168.1.51"
        self.assertEqual(self.status(), 200)

    def test_the_router_seen_from_a_bridge_container(self):
        """a container on Docker's bridge network knows only Docker's gateway"""
        real = S.home_gateways
        self.start()
        path = os.path.join(self.svc.state_dir, "route")
        with open(path, "w") as fh:
            fh.write(BRIDGE_ROUTE)
        self.assertEqual(real(path), {"192.168.215.1"})
        with mock.patch.object(S, "home_gateways", lambda *a: real(path)):
            for peer in ("192.168.215.1", "192.168.1.1", "192.168.1.254"):
                self.peer = peer
                self.locked(words=peer)
            self.peer = HOME
            self.assertEqual(self.status(), 200)

    def test_the_address_it_was_opened_at(self):
        self.start()
        self.svc.allowed_hosts = {"tower.fritz.box", "fritz.box", "arr.example.com", "optimizearr.local", "tower", "tail.ts.net", "localhost"}
        for h in ("192.168.1.10", "192.168.1.10:8090", "optimizearr.local", "tower:8090", "TOWER"):
            self.assertEqual(self.status({"Host": h}), 200, h)
        for h in ("arr.example.com", "tail.ts.net", "8.8.8.8", "127.0.0.1", "localhost", "[::1]:8090",
                  "tower.fritz.box", "fritz.box"):
            self.locked({"Host": h})
        self.assertEqual(self.status({"Host": "evil.example"}), 421)

    def test_a_system_that_hides_who_calls(self):
        self.start()
        for why in ("desktop", "rootless", "kubernetes", "unread"):
            with mock.patch.object(S, "home_never", lambda *a, _w=why: _w):
                self.locked(words=why)
        for gates in (None, set()):
            with mock.patch.object(S, "home_gateways", lambda *a, _g=gates: _g):
                self.locked(words=repr(gates))


class System(unittest.TestCase):
    ROUTE = ("Iface\tDestination\tGateway\tFlags\tRefCnt\tUse\tMetric\tMask\tMTU\tWindow\tIRTT\n"
             "eth0\t00000000\t010012AC\t0003\t0\t0\t0\t00000000\t0\t0\t0\n"
             "eth0\t000012AC\t00000000\t0001\t0\t0\t0\t0000FFFF\t0\t0\t0\n"
             "eth1\t0005A8C0\t00000000\t0001\t0\t0\t0\t00FFFFFF\t0\t0\t0\n")
    ROOT = "         0          0 4294967295\n"

    def files(self, route=ROUTE, uid=ROOT):
        d = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, d)
        out = []
        for n, t in (("route", route), ("uid", uid)):
            out.append(os.path.join(d, n))
            if t is not None:
                with open(out[-1], "w") as fh:
                    fh.write(t)
        return out

    def never(self, release="6.12.24-Unraid", env=(), **files):
        with mock.patch.object(S.os, "uname", lambda: mock.Mock(release=release)), \
                mock.patch.dict(os.environ, dict(env)):
            return S.home_never(*self.files(**files))

    def test_which_system(self):
        self.assertEqual(self.never(), "")
        for rel in ("6.10.14-linuxkit", "6.17.8-orbstack-00308", "5.15.167.4-microsoft-standard-WSL2"):
            self.assertEqual(self.never(rel), "desktop", rel)
        self.assertEqual(self.never(env={"KUBERNETES_SERVICE_HOST": "10.0.0.1"}), "kubernetes")
        for uid in ("0 1000 1\n1 100000 65536\n", "0 100000 65536\n", ""):
            self.assertEqual(self.never(uid=uid), "rootless", uid)
        self.assertEqual(self.never(uid=None), "unread")
        for route in (None, "", self.ROUTE.split("eth0")[0], self.ROUTE.replace("00000000\t010012AC", "000014AC\t010012AC"),
                      self.ROUTE + "eth2\tzz\tzz\t0\t0\t0\t0\tzz\n"):
            self.assertEqual(self.never(route=route), "unread", route)

    def test_gateways(self):
        self.assertEqual(S.home_gateways(self.files()[0]), {"172.18.0.1", "192.168.5.1"})


class Turn(Home):
    def test_on_needs_the_confirm_its_tick_and_its_token(self):
        self.start(on=False)
        own = dict(self.cookie(PW), **self.home)
        page_ = self.req("GET", "/settings?tab=login", own)[1].decode()
        self.assertIn("Let home look", page_)
        self.assertIn("This connection counts as home.", page_)
        c, b, _ = self.req("POST", S.HOME_POST, own, {"on": "1"})
        self.assertEqual(c, 200)
        said = re.sub(r"</p><p class=dlg-\w+>", " ", b.decode())              # a long line goes on in further paragraphs
        for words in (S.HOME_TICK, S.HOME_DOES, S.HOME_KEEPS, S.HOME_CANT_TELL):
            self.assertIn(S._e(words), said)
        for over in ({"understood": ""}, {"ctok": "x" * 32}, {"on": "yes"}, {"extra": "1"}):
            self.confirm(own, **over)
            self.assertFalse(self.svc.home_look(), over)
        self.req("POST", S.HOME_POST, dict(own, Accept="*/*"), {"on": "1", "confirmed": "1", "understood": "1"})
        self.assertFalse(self.svc.home_look())
        self.assertEqual(self.confirm(own)[0], 303)
        self.assertTrue(self.svc.home_look())
        self.assertEqual(self.status(), 200)
        self.assertIn("Turn it off", self.req("GET", "/settings?tab=login", own)[1].decode())
        self.req("POST", S.HOME_POST, own, {"on": "0", "extra": "1"})
        self.assertTrue(self.svc.home_look())
        self.assertEqual(self.req("POST", S.HOME_POST, own, {"on": "0"})[0], 303)
        self.assertFalse(self.svc.home_look())
        self.locked()
        with open(os.path.join(self.svc.state_dir, "logs", "service.log")) as fh:
            log = fh.read()
        self.assertIn("home can look without a password was turned on on Settings", log)
        self.assertIn("home can look without a password was turned off on Settings", log)

    def test_never_by_another(self):
        self.start(on=False)
        self.svc.set_viewer_password(VPW, VPW)
        form = {"on": "1", "confirmed": "1", "understood": "1"}
        own = dict(self.cookie(PW), **self.home)
        for h in (self.home, dict(self.cookie(VPW), **self.home), dict(own, Origin="http://evil.example"),
                  dict(own, **{"X-Optimizearr-Fetch": "1"})):
            tok = _testenv.ctok(self.req("POST", S.HOME_POST, own, {"on": "1"})[1])
            self.assertIn(self.req("POST", S.HOME_POST, h, dict(form, ctok=tok))[0], (303, 401, 403))
            self.assertFalse(self.svc.home_look())
        self.assertNotIn(S.HOME_POST, S.JS_POSTS)

    def test_the_token_in_a_header_is_not_enough(self):
        self.start(L.TOKEN, on=False)
        h = {"Host": self.home["Host"], "Authorization": "Bearer " + L.TOKEN}
        self.assertEqual(self.req("POST", S.HOME_POST, h, {"on": "1", "confirmed": "1", "understood": "1"})[0], 403)
        self.assertFalse(self.svc.home_look())

    def test_not_offered_where_it_does_nothing(self):
        self.start(on=False)
        own = dict(self.cookie(PW), **self.home)
        for why in ("desktop", "rootless", "kubernetes", "unread"):
            with mock.patch.object(S, "home_never", lambda *a, _w=why: _w):
                b = self.req("GET", "/settings?tab=login", own)[1].decode()
                self.assertNotIn("Let home look…", b)
                self.assertIn(S._e(S.HOME_NEVER_WORDS[why][3:]), b)
                self.assertNotEqual(self.req("POST", S.HOME_POST, own, {"on": "1"})[0], 200)

    def test_not_with_open_pages_or_without_a_password(self):
        self.start(L.TOKEN, on=False, token_for="post")
        own = dict(self.cookie(L.TOKEN), **self.home)
        self.assertNotIn("Let home look…", self.req("GET", "/settings?tab=login", own)[1].decode())
        self.assertNotEqual(self.req("POST", S.HOME_POST, own, {"on": "1"})[0], 200)

    def test_needs_a_password(self):
        Base.start(self)
        self.svc.set_open()
        with self.assertRaises(ValueError):
            self.svc.set_home_look(True)
        self.assertNotIn("home-look", self.req("GET", "/settings?tab=login", self.html())[1].decode())
