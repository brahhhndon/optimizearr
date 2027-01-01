"""Page routes no other test requested over HTTP: the bulk rename and bulk hide posts, Leaving Soon's Turn delete
on/off… switch, the setup wizard's lookups and Add by hand, and the GET routes (the font, Act wait, exports, the
JSON twins). Offline (the service's subprocess runners are stubbed). Run: python3 -m unittest discover -s tests -v"""
import json
import os
import subprocess
import sys
import unittest
import urllib.parse
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.dirname(HERE))
import _testenv  # noqa: E402,F401  each test starts clean (tests/_testenv.py)
import service as S  # noqa: E402
import test_settings_config as SCF  # noqa: E402


class Base(SCF.Base):
    def setUp(self):
        super().setUp()
        self.ran = []

        def run(args, *a, **k):          # every arrtool the page would start: none runs, nothing reaches a network
            self.ran.append(args)
            return subprocess.CompletedProcess(args, 2, "", "STOP: no arr in this test\n")
        for name in ("explain_runner", "act_runner", "key_runner"):
            setattr(self.svc, name, run)

    def post(self, path, form, headers=None):
        return self.req("POST", path, headers if headers is not None else self.html(self.ck), form)

    def flash(self, h):
        """the words of the msg= or error= a redirect carries (the page keeps them; the link holds an id)"""
        q = urllib.parse.parse_qs(urllib.parse.urlsplit(h.get("Location") or "").query)
        k = (q.get("error") or q.get("msg") or [""])[0]
        return str(self.svc.flash.get(k, ""))


class BulkRename(Base):
    def setUp(self):
        super().setUp()
        self.previewed, self.renamed = [], []
        self.svc.bulk_rename_preview = lambda picks: (self.previewed.append(picks) or (
            [(("radarr", 1, None), "CleanTree Film", [{"file": 3, "old": "a.mkv", "new": "b.mkv"}])], []))
        self.svc.bulk_rename = lambda picks, understood=False: (self.renamed.append((picks, understood)) or "Renamed 1 title")

    def test_select_then_confirm_renames_once(self):
        code, body, _ = self.post(S.BULK_RENAME_POST, [("sel", "radarr|1|")])
        self.assertEqual(code, 200)
        page = body.decode()
        self.assertIn("CleanTree Film", page)
        self.assertIn("name='t0'", page.replace('"', "'"))
        self.assertEqual(self.renamed, [])                     # the confirm page sends nothing
        code, _, h = self.post(S.BULK_RENAME_POST, {"t0": "radarr|1||3", "confirmed": "1", "understood": "1"})
        self.assertEqual(code, 303)
        self.assertIs(self.renamed[0][1], True)                # 1.3.0: the tick reaches bulk_rename
        self.assertIn("msg=", h["Location"])
        self.assertEqual(len(self.renamed), 1)

    def test_the_confirm_takes_only_its_own_fields(self):
        for extra in ({"t10": "radarr|2||4"}, {"title": "x"}, {}):
            form = dict({"confirmed": "1"}, **extra)
            if extra:
                form["t0"] = "radarr|1||3"
            code, _, h = self.post(S.BULK_RENAME_POST, form)
            self.assertEqual(code, 303, extra)
            self.assertIn("error=", h["Location"], extra)
        self.assertEqual(self.renamed, [])

    def test_nothing_ticked_is_a_blue_note_not_an_error(self):
        # G6-msg (round 26): a hint, shown as the note= flash (section.note), not the red error box
        code, _, h = self.post(S.BULK_RENAME_POST, [("back", "/mismatches")])
        self.assertEqual(code, 303)
        self.assertIn("note=", h["Location"])
        self.assertNotIn("error=", h["Location"])
        k = urllib.parse.parse_qs(urllib.parse.urlsplit(h["Location"]).query)["note"][0]
        self.assertEqual(self.svc.flash.get(k), "Tick at least one title, then press Rename selected.")
        self.assertEqual(self.previewed, [])

    def test_more_than_the_cap_is_refused_before_any_read(self):
        code, _, h = self.post(S.BULK_RENAME_POST, [("sel", f"radarr|{i}|") for i in range(S.BULK_RENAME_MAX + 1)])
        self.assertIn("error=", h["Location"])
        self.assertEqual(self.previewed, [])

    def test_cross_origin_is_refused(self):
        code, _, _ = self.post(S.BULK_RENAME_POST, [("sel", "radarr|1|")], {"Cookie": self.ck["Cookie"]})
        self.assertEqual(code, 403)
        self.assertEqual(self.previewed, [])


class BulkHide(Base):
    def test_for_30_days_or_for_good_only(self):
        got = []
        self.svc.hide_fix_bulk = lambda ids, days: (got.append((ids, days)) or len(ids), "tok")
        code, _, h = self.post(S.BULK_HIDE_POST, [("id", "a"), ("id", "b"), ("days", "30")])
        self.assertEqual(code, 303)
        self.assertEqual(got, [(["a", "b"], "30")])
        # N9: Hide selected for good, the same allow-list, cap and checks
        code, _, h = self.post(S.BULK_HIDE_POST, [("id", "a"), ("days", "forever")])
        self.assertEqual(code, 303)
        self.assertEqual(got[-1], (["a"], "forever"))
        for bad in ("7", "0", "90", "Forever", ""):
            self.assertEqual(self.post(S.BULK_HIDE_POST, [("id", "a"), ("days", bad)])[0], 400, bad)
        self.assertEqual(len(got), 2)


class LeavingSoonDeleteSwitch(Base):
    def setUp(self):
        super().setUp()
        c = self.file()
        c["leaving_soon"] = {"enabled": False, "libraries": {}}
        c["plex"] = {"url": "http://10.0.0.2:32400", "token_env": "PLEX_TOKEN"}       # Leaving Soon needs Plex for now
        with open(self.svc.config_path, "w") as fh:
            json.dump(c, fh)
        self.svc.tick()

    def on(self):
        return ((self.file().get("leaving_soon") or {}).get("delete") or {}).get("enabled")

    def backups(self):
        d = os.path.join(self.svc.state_dir, "config-backups")
        return sorted(os.listdir(d)) if os.path.isdir(d) else []

    def test_confirm_first_then_saved_with_a_backup(self):
        code, body, _ = self.save({"section": "ls_delete", "enabled": "on"}, confirmed=False)
        self.assertEqual(code, 200)
        page = body.decode()
        self.assertIn("Turn on deleting for Leaving Soon?", page)
        # 8b (2026-12-21): the red danger confirm, its tick box required
        self.assertIn("class='dlg dlg-bad'", page)
        self.assertIn("name=understood value=1 required", page)
        self.assertIn(S._e(S.LS_DELETE_UNDERSTOOD), page)
        self.assertFalse(self.on())
        code, _, h = self.save({"section": "ls_delete", "enabled": "on"})          # no tick: refused
        self.assertEqual(code, 303)
        self.assertIn("tick the box", self.flash(h))
        self.assertFalse(self.on())
        code, _, h = self.req("POST", "/settings/config", self.html(self.ck),       # ticked, without the page's token
                              {"section": "ls_delete", "enabled": "on", "confirmed": "1", "understood": "1"})
        self.assertFalse(self.on())
        n = len(self.backups())
        code, _, h = self.save({"section": "ls_delete", "enabled": "on", "understood": "1"})
        self.assertEqual(code, 303)
        self.assertTrue(h["Location"].startswith("/leaving-soon?msg="), self.flash(h))
        self.assertIs(self.on(), True)
        self.assertEqual(len(self.backups()), n + 1)

    def test_json_without_confirmed_and_cross_origin_change_nothing(self):
        code, _, _ = self.req("POST", "/settings/config", dict(self.origin, Cookie=self.ck["Cookie"]),
                              {"section": "ls_delete", "enabled": "on"})
        self.assertEqual(code, 400)
        code, _, _ = self.req("POST", "/settings/config", {"Cookie": self.ck["Cookie"], "Accept": "text/html"},
                              {"section": "ls_delete", "enabled": "on", "confirmed": "1"})
        self.assertEqual(code, 403)
        self.assertFalse(self.on())

    def test_turning_delete_off_is_one_plain_save(self):
        self.save({"section": "ls_delete", "enabled": "on", "understood": "1"})
        self.assertIs(self.on(), True)
        code, body, _ = self.save({"section": "ls_delete", "enabled": "off"}, confirmed=False)
        page = body.decode()
        self.assertNotIn("class='dlg dlg-bad'", page)
        self.assertNotIn("name=understood", page)
        code, _, h = self.save({"section": "ls_delete", "enabled": "off"})
        self.assertEqual(code, 303)
        self.assertIs(self.on(), False)

    def test_a_bad_value_goes_back_to_leaving_soon(self):
        code, _, h = self.save({"section": "ls_delete", "enabled": "yes"})
        self.assertEqual(code, 303)
        self.assertTrue(h["Location"].startswith("/leaving-soon?error="), h["Location"])
        self.assertFalse(self.on())


class Wizard(Base):
    def go(self, **f):
        return self.post(S.WIZARD_POST, dict({"step": "2"}, **f))

    def test_static_connection_refuses_the_lookups(self):
        self.svc.cfg.setdefault("connection", {})["method"] = "static"
        code, _, h = self.go(go="find")
        self.assertEqual(code, 303)
        self.assertIn("error=", h["Location"])
        self.assertIn("connection type is Static", self.flash(h))
        self.assertEqual(self.ran, [])                          # no lookup started
        # Suggest from Radarr and Sonarr: only the read-only detect-apps, which asks the arrs and looks around nowhere
        code, _, h = self.go(go="detect")
        self.assertEqual(code, 303)
        self.assertEqual(len(self.ran), 1)
        self.assertIn("detect-apps", self.ran[0])
        self.assertFalse([a for a in self.ran[0] if str(a).startswith("--host")])

    def test_add_by_hand_and_take_out_touch_only_the_draft(self):
        before = self.file()
        code, _, h = self.go(go="addhand", new_name="cleantree", new_app="radarr", new_url="http://cleantree:7878")
        self.assertEqual(code, 303)
        self.assertNotIn("error=", h["Location"])
        _, draft = self.svc.wizard_current()
        self.assertIn("cleantree", [m["name"] for m in draft.get("manual") or []])
        self.assertEqual(self.file(), before)                   # the config is written only by Save… on step 7
        self.go(go="drop", name="cleantree")
        _, draft = self.svc.wizard_current()
        self.assertNotIn("cleantree", [m["name"] for m in draft.get("manual") or []])

    def test_profiles_when_no_library_answers(self):
        self.svc.profile_usage = lambda names, fresh=False, draft=None, host=None: {"libraries": {n: {"error": "down"} for n in names}}
        code, _, h = self.go(go="profiles", step="4")
        self.assertEqual(code, 303)
        self.assertTrue(h["Location"].startswith("/wizard?step=4&error="), h["Location"])


class GetRoutes(Base):
    def get(self, path):
        code, body, h = self.req("GET", path, self.html(self.ck))
        return code, body, h

    def test_the_font(self):
        for path in S.FONT_PATHS:
            code, body, h = self.get(path)
            self.assertEqual((code, h.get("Content-Type"), body), (200, "font/woff2", S.font_bytes(path)))
        self.assertEqual(self.get("/ui/font.woff2")[0], 404)         # the old whole one: no page names it
        self.assertEqual(body[:4], b"wOF2")

    def test_act_wait_unknown_token(self):
        for t in ("0123456789abcdef", "<script>"):
            code, body, _ = self.get("/act/wait?t=" + urllib.parse.quote(t))
            self.assertEqual(code, 404, t)
            self.assertNotIn("<script>", body.decode())

    def test_exports_and_json_twins_answer_and_hold_no_key(self):
        keys = [v for k, v in os.environ.items() if k.endswith("_KEY") and v]
        for path in ("/upgrades/export", "/api/metrics", "/api/fleet", "/api/import-check", "/api/leaving-soon",
                     "/api/media", "/api/profiles", "/api/scorecard", "/api/search", "/api/trash", "/api/upgrades",
                     "/api/wanted"):
            code, body, h = self.get(path)
            # /api/wanted with no lib= is refused before any read (1.1.2 batch B: a 400 naming the libraries, not
            # a 502 with an empty error): its refusal is JSON too
            self.assertEqual(code, 400 if path == "/api/wanted" else 200, path)
            text = body.decode("utf-8", "replace")
            if path.startswith("/api/") and path != "/api/metrics":
                self.assertIn("json", h.get("Content-Type", ""), path)
                json.loads(text)
            for k in keys:
                self.assertNotIn(k, text, path)


if __name__ == "__main__":
    unittest.main()
