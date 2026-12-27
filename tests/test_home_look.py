"""1.2.4: who may read what without the owner's login. First half: the names of people who requested something show
only to the owner's login. Second half: the login choice "Password for me, home can look".

The routes are walked from the handler's own code (tests/test_login_choice.py), so a new route is covered the day it is
written. Every name and address here is made up. Run from the tool folder:
python3 -m unittest discover -s tests -v"""
import copy
import json
import os
import re
import sys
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
        "/activity?kind=all", "/activity?q=marker", "/report/weekly?weeks_ago=1", "/ui/api/find?q=marker"]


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
        more = {"leaving_soon": {"enabled": True, "libraries": {"radarr": copy.deepcopy(LS_LIB)}},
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
                ("requested recently", "requested recently"), ("", "")):
            self.assertEqual(S.no_names(was), now)

    def test_the_live_log(self):
        self.start()
        self.svc.set_open()
        self.seed()
        lines, _, _ = S.log_stream_read(os.path.join(self.svc.state_dir, "logs", "requests-audit.log"), "0.0")
        self.assertIn("Made Up Film", repr(lines))
        self.assertNotIn(MARK, repr(lines).lower())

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

    def test_open_pages(self):
        self.start(L.TOKEN, token_for="post")
        self.seed()
        self.none(self.named(self.html()))

    def test_the_owner_still_reads_them(self):
        self.start()
        self.svc.set_password(PW, PW, first=True)
        self.seed()
        got = self.named(self.cookie(PW))
        for p in ("/fix?area=requests", "/fix/review?area=requests", "/api/fix", "/fix/export?fmt=json"):
            self.assertIn("zelda-marker", got.get(p, []), p)
        self.assertIn("rulo-marker", got["/leaving-soon"])
