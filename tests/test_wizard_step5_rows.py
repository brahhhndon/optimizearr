"""Setup wizard step 5, the apps' rows: the private-trackers list with the public indexers folded away, optional
download client logins said as optional (unless the client is known to ask for one) on step 5 and Settings → Keys,
the one-line key fields, and a static connection's suggested addresses picked by Look for apps. Run from the tool
folder: python3 -m unittest discover -s tests -v"""
import os, re, sys, unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
sys.path.insert(0, HERE)
import _testenv  # noqa: E402,F401  each test starts clean (tests/_testenv.py)
import service as S  # noqa: E402
import test_setup_wizard as W  # noqa: E402


class Trackers(unittest.TestCase):
    NAMES = ["1337x (Prowlarr)", "Alpha (Prowlarr)", "EZTV (Prowlarr)", "HomeTracker", "Semi (Prowlarr)"]

    def html(self, draft=None):
        cfg = W.local()
        c = W.ctx(cfg, indexers=self.NAMES, private_indexers={"Alpha (Prowlarr)", "Semi (Prowlarr)"},
                  public_indexers={"1337x (Prowlarr)", "EZTV (Prowlarr)"},
                  detected={"available": True, "apps": [{"block": "qbit", "found": [{"address": "http://10.0.0.2:8080"}]}]})
        d = draft or S.wizard_draft_from_config(cfg)
        d.pop("trackers", None)
        return S._wiz_apps(d, c), c, d

    def test_private_first_ticked_unknown_unticked_public_folded(self):
        h, c, d = self.html()
        ticks = h[h.index("<div class=wticks>"):]
        pub = ticks.index("<details class=wpub><summary>Public indexers (no ratio to keep)")
        self.assertLess(ticks.index("name='trk~1' checked> Alpha"), ticks.index("name='trk~3'> HomeTracker"))
        self.assertLess(ticks.index("name='trk~4' checked> Semi"), ticks.index("name='trk~3'> HomeTracker"))
        self.assertLess(ticks.index("name='trk~3'> HomeTracker"), pub)      # privacy not known: with the private ones
        self.assertGreater(ticks.index("name='trk~0'> 1337x"), pub)
        self.assertGreater(ticks.index("name='trk~2'> EZTV"), pub)
        # each tick keeps its number: the step reads the same names
        d2 = S.wizard_update(5, {"trk~0": "on", "trk~1": "on"}, d, c)
        self.assertCountEqual(d2["tracker_list"], ["1337x (Prowlarr)", "Alpha (Prowlarr)"])
        # a public one already listed opens its fold
        h, _c, _d = self.html(dict(d2))
        self.assertIn("<details class=wpub open>", h)

    def test_a_tick_goes_by_the_name_shown_when_the_list_moved_meanwhile(self):
        h, c, d = self.html()
        shown = dict(re.findall(r"<input type=hidden name='(trkn~\d+)' value='([^']*)'>", h))
        self.assertEqual(shown["trkn~1"], "Alpha (Prowlarr)")
        self.assertEqual(len(shown), len(self.NAMES))
        later = dict(c, indexers=["AAA (Prowlarr)"] + self.NAMES)            # a new one that sorts first
        d2 = S.wizard_update(5, dict(shown, **{"trk~1": "on"}), d, later)
        self.assertEqual(d2["tracker_list"], ["Alpha (Prowlarr)"])
        gone = dict(c, indexers=[x for x in self.NAMES if not x.startswith("Alpha")])
        with self.assertRaisesRegex(ValueError, "isn't among your indexers any more"):
            S.wizard_update(5, dict(shown, **{"trk~1": "on"}), d, gone)
        with self.assertRaisesRegex(ValueError, "isn't among your indexers any more"):       # a name nobody offered
            S.wizard_update(5, {"trk~1": "on", "trkn~1": "Made up"}, d, c)

    def test_a_refused_step_shows_the_ticks_beside_the_same_names(self):
        h, c, d = self.html()
        shown = dict(re.findall(r"<input type=hidden name='(trkn~\d+)' value='([^']*)'>", h))
        typed = S.wizard_clean({"typed": {"step": 5, "fields": dict(shown, **{"trk~3": "on"})}})["typed"]["fields"]
        h = S._wiz_apps(d, dict(c, indexers=["AAA (Prowlarr)"] + self.NAMES, typed=typed))
        ticked = re.findall(r"name='trk~\d+' checked> ([^<]*?)(?: <|</label>)", h)
        self.assertEqual(ticked, ["HomeTracker"])

    def test_public_names_come_from_prowlarr_torrent_rows(self):
        rows = [{"name": "TL", "privacy": "private", "protocol": "torrent"},
                {"name": "1337x", "privacy": "public", "protocol": "torrent"},
                {"name": "NZBgeek", "privacy": "public", "protocol": "usenet"}]

        class Svc:
            def report(self, n):
                return {"prowlarr": {"indexer_health": {"rows": rows}}} if n == "fleet" else None
        self.assertEqual(S.Service.public_indexer_names(Svc()), {"1337x (Prowlarr)"})


class OptionalLogins(unittest.TestCase):
    ROWS = [{"env": "QBIT_USER", "kind": "qbit", "labels": ["qBittorrent user name"], "urls": ["http://q"],
             "state": "unset"},
            {"env": "QBIT_PASSWORD", "kind": "qbit", "labels": ["qBittorrent password"], "urls": ["http://q"],
             "state": "unset"},
            {"env": "TR_PASS", "kind": "transmission", "labels": ["Transmission password"], "urls": ["http://t"],
             "state": "unset"},
            {"env": "SEERR_API_KEY", "kind": "seerr", "labels": ["Seerr API key"], "urls": ["http://s"],
             "state": "unset"}]

    def test_settings_keys_says_optional_and_required_apart(self):
        out = S.render_settings(self.ROWS, "password", tab="keys")
        row = lambda env: out[out.index(f"<tr id='key-{env}'>"):].split("</tr>")[0]  # noqa: E731
        for env, app in (("QBIT_USER", "qBittorrent"), ("QBIT_PASSWORD", "qBittorrent"), ("TR_PASS", "Transmission")):
            self.assertIn(S._e(f"Optional: leave blank if {app} doesn't ask for a login"), row(env))
            self.assertNotIn("jobs that read it fail", row(env))
        self.assertIn("not set: the jobs that read it fail until it is saved", row("SEERR_API_KEY"))
        asked = [dict(r, login_asked=True) for r in self.ROWS[:2]]
        out = S.render_settings(asked, "password", tab="keys")
        self.assertIn("qBittorrent asked for a login: add its user name and password", out)
        self.assertNotIn("Optional", out)

    def test_login_asked_comes_from_the_apps_check(self):
        class Svc:
            def report(self, n):
                return {"download_clients": [{"kind": "qbit", "ok": False, "why": "qBittorrent login: HTTP 403"},
                                             {"kind": "deluge", "ok": False, "why": "not reachable"},
                                             {"kind": "transmission", "ok": True}]} if n == "fleet" else None
        self.assertEqual(S.Service.login_asked_kinds(Svc()), {"qbit"})

    def test_done_page_lists_only_keys_really_needed(self):
        h = S.render_wizard_done({"jobs": {}}, {}, None, self.ROWS, managed=[])
        need = h[h.index("Keys still needed"):h.index("</section>", h.index("Keys still needed"))]
        self.assertIn("SEERR_API_KEY", need)
        for env in ("QBIT_USER", "QBIT_PASSWORD", "TR_PASS"):
            self.assertNotIn(env, need)
        h = S.render_wizard_done({"jobs": {}}, {}, None, [dict(self.ROWS[1], login_asked=True)], managed=[])
        self.assertIn("QBIT_PASSWORD", h[h.index("Keys still needed"):])

    def test_qbit_api_key_stays_required(self):
        r = {"env": "QBIT_API_KEY", "kind": "qbit", "labels": ["qBittorrent API key"], "state": "unset"}
        self.assertFalse(S.key_is_optional(r))
        self.assertEqual(S.key_state_words(r), S.KEY_STATE["unset"])


class ReviewLogins(unittest.TestCase):
    def test_review_and_confirm_say_optional_or_asked(self):
        cfg = W.local()
        cfg.pop("qbit", None)
        d = dict(S.wizard_draft_from_config(cfg), apps={"qbit": "http://10.0.0.2:8080"})
        h = S.wizard_groups_html(S.wizard_groups(d, cfg))
        self.assertIn("optional: if qBittorrent asks for a login, add it on <a href='/wizard?step=5#app-qbit'>", h)
        h = S.wizard_groups_html(S.wizard_groups(d, cfg, asked={"qbit"}))
        self.assertIn("qBittorrent asked for a login: add its user name and password", h)
        self.assertIn("asked for a login", S.wizard_confirm_body(d, cfg, asked={"qbit"}))
        self.assertNotIn("asked for a login", S.wizard_confirm_body(d, cfg))


class OneLineFields(unittest.TestCase):
    def test_a_key_field_is_one_line(self):
        css = S.css_bytes()[0].decode()
        self.assertIn("form.keyform label>input,div.wkey input{flex:none;height:auto}", css)
        self.assertIn("div.wkey input{width:36ch;max-width:100%;box-sizing:border-box}", css)
        f = S.wiz_key_field({"env": "PLEX_TOKEN", "kind": "plex", "label": "Plex token", "state": "saved"}, "appkey~")
        self.assertIn("<input type=password name='appkey~PLEX_TOKEN' autocomplete=new-password", f)
        self.assertIn("Saved ✓", f)
        self.assertNotIn("<textarea", f)
        self.assertNotIn("<button", f)                    # no Save of its own: it saves with the step


class StaticSuggestions(unittest.TestCase):
    def test_a_suggested_address_is_picked_and_the_radio_is_accepted(self):
        cfg = W.fixture(connection={"method": "static"})
        for b in ("qbit", "sab", "plex", "tautulli", "seerr", "bazarr"):
            cfg.pop(b, None)
        det = {"available": True, "apps": [{"block": "qbit", "found": [
            {"address": "http://qbittorrent:8080", "via": "Radarr"}, {"address": "http://10.0.0.9:8080"}]}]}
        d = S.wizard_preselect(S.wizard_draft_from_config(cfg), det, cfg)
        self.assertEqual(d["apps"]["qbit"], "http://qbittorrent:8080")      # only what an arr names
        self.assertEqual(d["looked"], ["qbit"])
        c = W.ctx(cfg, detected=det)
        self.assertIn("name='app~qbit' value=0 checked>", S._wiz_apps(d, c))
        d2 = S.wizard_update(5, {"app~qbit": "0"}, d, c)
        self.assertEqual(d2["apps"]["qbit"], "http://qbittorrent:8080")


if __name__ == "__main__":
    unittest.main()
