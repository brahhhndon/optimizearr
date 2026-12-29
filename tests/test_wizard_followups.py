"""The setup wizard's follow-up fixes: blue forward buttons, Hide this row inline, a refused step keeping what was
typed, qBittorrent's login slots, keys for an app set to Not now, the address probe that never follows a redirect,
torrent-only private trackers, one app found twice listed once, the one anime rule, what Language guards only and
Managed say they write, the static connection's words, and Leaving Soon without Plex. Run from the tool folder:
python3 -m unittest discover -s tests -v"""
import copy, json, os, re, sys, unittest
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
sys.path.insert(0, HERE)
import _testenv  # noqa: E402,F401  each test starts clean (tests/_testenv.py)
import arrtool as T  # noqa: E402
import service as S  # noqa: E402
import test_setup_wizard as W  # noqa: E402

SRC = _testenv.service_source()


class NavButtons(unittest.TestCase):
    def test_nav_class_is_the_link_color_on_the_surface(self):
        self.assertIn("a.btn.nav,button.nav{background:var(--surf);border-color:var(--link);color:var(--link);", S.CSS)

    def test_every_forward_stepper_button_is_nav(self):
        # To fix review's Next/Done, the apply all-clear's next step. Round 26 J11: the setup wizard's Next and
        # Done are its one filled primary button (the wizard's way forward was its least prominent button)
        self.assertIn("class=pri name=go value=next>", SRC)
        self.assertIn("<a class='btn nav next' href=", SRC)
        self.assertIn("<a class='btn small nav' href='/setup'>Next: Setup's next step", SRC)
        # no other green (pri) button or link moves a stepper forward
        for m in re.finditer(r"class=['\"]?[^>]*\bpri\b[^>]*>([^<]*)<", SRC):
            if "name=go value=next" in m.group(0) or m.group(1).startswith("Done: back to Setup"):
                continue
            self.assertFalse(re.match(r"\s*(Next\b|Done\b)", m.group(1)), m.group(0)[:120])

    def test_wizard_step_has_nav_next_and_gray_back(self):
        html = S._wiz_form(3, "<p>x</p>", "Next", back=True)
        self.assertIn("class=pri name=go value=next>Next ›</button>", html)
        self.assertRegex(html, r"<button[^>]*name=go value=back>‹ Back</button>")
        self.assertNotRegex(html, r"class=pri[^>]*value=back")

    def test_contrast_of_link_on_surface_both_themes(self):
        def lum(h):
            c = [int(h[i:i + 2], 16) / 255 for i in (1, 3, 5)]
            c = [x / 12.92 if x <= 0.03928 else ((x + 0.055) / 1.055) ** 2.4 for x in c]
            return 0.2126 * c[0] + 0.7152 * c[1] + 0.0722 * c[2]
        links = re.findall(r"--link:(#[0-9a-f]{6})", S.CSS)
        surfs = re.findall(r"--surf:(#[0-9a-f]{6}|#fff)\b", S.CSS)
        self.assertGreaterEqual(len(links), 2)
        for ln, sf in zip(links[:2], surfs[:2]):
            sf = "#ffffff" if sf == "#fff" else sf
            a, b = lum(ln), lum(sf)
            self.assertGreaterEqual((max(a, b) + .05) / (min(a, b) + .05), 4.5, (ln, sf))


class HideInline(unittest.TestCase):
    def test_hide_alone_goes_under_more(self):
        # round 26, D1: Hide beside the first button squeezed the item column; it is always under More now
        self.assertNotIn("<div class='mrow inl'", SRC)


class AnimeRule(unittest.TestCase):
    def test_one_rule_turns_guards_and_codec_rules_off(self):
        f = S.anime_features("sonarr-anime", {"language_guards": True})
        self.assertEqual((f["language_guards"], f["codec_rules"]), (False, False))
        f = S.anime_features("sonarr", {"language_guards": True})
        self.assertTrue(f["language_guards"])
        self.assertIsNone(S.anime_features("anime", None))

    def test_lg_settable(self):
        self.assertTrue(S.lg_settable({"mode": "tiered"}))
        self.assertTrue(S.lg_settable({"mode": "addon"}))
        self.assertFalse(S.lg_settable({"mode": "addon", "pack": "uhd"}))
        self.assertFalse(S.lg_settable({"mode": "protect"}))


class AddonWords(unittest.TestCase):
    def test_exact_formats_scores_and_profiles(self):
        inst = {"app": "radarr", "mode": "addon", "score_profiles": ["HD-1080p"]}
        w = S.addon_writes_words("radarr", inst)
        self.assertIn(f"adds {len(T.ADDON_LANGUAGE)} language formats", w)
        self.assertIn("HD-1080p", w)
        self.assertIn("every profile that already has format scores", w)
        self.assertIn("-10000", w)
        usage = {"libraries": {"radarr": {"profiles": [{"name": "Any", "scored": 3}, {"name": "HD-1080p", "scored": 1}]}}}
        self.assertIn("and in Any (already scored)", S.addon_writes_words("radarr", inst, usage))

    def test_guards_off_says_it_adds_nothing(self):
        inst = {"app": "radarr", "mode": "addon", "features": {"language_guards": False}}
        self.assertIn("Read only does the same", S.addon_writes_words("radarr", inst))
        inst["features"]["language_blocks"] = True
        self.assertIn("3 language formats", S.addon_writes_words("radarr", inst))

    def test_own_formats_caveat(self):
        usage = {"libraries": {"radarr": {"profiles": [{"name": "HD", "formats": ["x265 (HD)", "BR-DISK", "LQ", "3D"]}]}}}
        own = S.wiz_own_formats(usage, "radarr")
        self.assertEqual(own, ["x265 (HD)", "BR-DISK", "LQ", "3D"])
        w = S.own_formats_words(own)
        self.assertIn("4 formats of their own", w)
        self.assertIn("and 1 more", w)
        self.assertIn("Recyclarr", w)
        self.assertEqual(S.wiz_own_formats({}, "radarr"), [])


class StaticWords(unittest.TestCase):
    def test_one_sentence_names_what_runs_and_what_doesnt(self):
        w = T.STATIC_GUARDS_WORDS
        for x in ("cache", "mover", "parity", "download queue", "free space", "arr health"):
            self.assertIn(x, w)
        self.assertNotIn("only the queue check runs", SRC)

    def test_unraid_advice_last_and_link_only_with_appdata(self):
        w = S.conn_static_why("the cache check", "type the addresses")
        self.assertTrue(w.startswith("Type the addresses") or "Unraid" not in w.split(".")[0], w)
        with mock.patch.object(S.os.path, "isdir", return_value=False):
            self.assertNotIn(S.CONN_FIX_HREF, S.conn_static_html("the cache check", "type the addresses"))

    def test_compose_comments_follow_the_wizard(self):
        with open(os.path.join(os.path.dirname(HERE), "docker-compose.example.yml")) as fh:
            y = fh.read()
        self.assertIn("setup wizard", y)
        self.assertNotIn("delete the _seeded_by line", y)


class LeavingSoonWithoutPlex(unittest.TestCase):
    CFG = {"jellyfin": {"url": "http://j:8096"}, "leaving_soon": {"libraries": {"radarr": {"server": "jellyfin"}}},
           "instances": {"radarr": {"app": "radarr"}}}

    def test_needs_a_media_server(self):
        self.assertIn("needs a media server", S.ls_needs_server({"leaving_soon": {"libraries": {"radarr": {}}}}))
        self.assertEqual(S.ls_needs_server({"jellyfin": {"url": "x"}}), "")       # the only server is the default
        self.assertEqual(S.ls_needs_server({"plex": {"url": "http://p:32400"}}), "")
        self.assertEqual(S.ls_needs_server(self.CFG), "")
        # a library that names a server that isn't set up
        cfg = dict(self.CFG, leaving_soon={"libraries": {"radarr": {"server": "emby"}}})
        self.assertIn("radarr uses Emby, which isn't set up", S.ls_needs_server(cfg))
        # a library with no server, and only Jellyfin: Jellyfin is its server
        cfg = dict(self.CFG, leaving_soon={"libraries": {"radarr": {"section": "Movies"}}})
        self.assertEqual(S.ls_lib_servers(cfg), {"radarr": "jellyfin"})
        self.assertEqual(S.ls_needs_server(cfg), "")

    def test_no_plex_warnings_without_plex(self):
        cfg = {"leaving_soon": {"libraries": {"radarr": {}}}, "instances": {"radarr": {"app": "radarr"}}}
        self.assertFalse(S.ls_plex_owner_plays_only(cfg))

    def test_page_says_it_needs_a_media_server(self):
        html = S.render_leaving_soon({"needs_server": S.ls_needs_server({}), "grace_days": 14})
        self.assertIn("Leaving Soon needs a media server", html)
        self.assertNotIn("needs Plex", html)
        self.assertNotIn("Without Tautulli", html)

    def test_turning_on_refused(self):
        cfg = {"leaving_soon": {"libraries": {"radarr": {}}}}
        with self.assertRaises(ValueError) as e:
            S.ls_delete_mutation({"enabled": "on"}, cfg)
        self.assertIn("needs a media server", str(e.exception))
        S.ls_delete_mutation({"enabled": "on"}, self.CFG)       # a Jellyfin-only owner may turn it on
        S.ls_delete_mutation({"enabled": "off"}, cfg)          # turning off is never refused


class ProbeAndIndexers(unittest.TestCase):
    def test_probe_never_follows_a_redirect(self):
        h = S._NoRedirect()
        self.assertIsNone(h.redirect_request(None, None, 302, "Found", {}, "http://elsewhere/"))

    def test_private_trackers_are_torrent_only(self):
        rows = [{"name": "TL", "privacy": "private", "protocol": "torrent"},
                {"name": "NZBgeek", "privacy": "private", "protocol": "usenet"},
                {"name": "Old", "privacy": "private"}]
        svc = mock.Mock()
        svc.report = lambda n: {"prowlarr": {"indexer_health": {"rows": rows}}} if n == "fleet" else None
        self.assertEqual(S.Service.private_indexer_names(svc), {"TL (Prowlarr)"})

    def test_one_app_found_twice_is_one_row(self):
        f = [{"address": "http://172.17.0.1:8080", "version": "v5"},
             {"address": "http://qbittorrent:8080", "version": "v5", "via": "Radarr"}]
        out = T.detect_fold(f)
        self.assertEqual(len(out), 1)
        self.assertEqual(out[0]["address"], "http://qbittorrent:8080")
        self.assertEqual(out[0]["also"], "http://172.17.0.1:8080")
        two = [dict(f[1]), dict(f[1], address="http://qb2:8080")]
        self.assertEqual(len(T.detect_fold(two)), 2)


class Confirms(unittest.TestCase):
    def test_remove_qbit_says_the_switch_stays(self):
        _, what = S.integration_remove_mutation({"block": "qbit"}, {"qbit": {"url": "http://q:8080"}})
        self.assertIn("covers every torrent client", what)

    def test_write_tick_on_an_off_job_says_when(self):
        cfg = {"service": {"jobs": {}}}
        on = S.schedule_turning_on({"apshown_qbit-tag": "1", "ap_qbit-tag": "on"}, cfg)
        self.assertTrue(any("takes effect when you turn it on" in lbl for _, lbl in on), on)

    def test_schedule_refuses_leaving_soon_without_a_media_server(self):
        cfg = {"leaving_soon": {"libraries": {"radarr": {}}}}
        with self.assertRaises(ValueError) as e:
            S.config_mutation({"section": "schedule", "en_leaving-soon": "on"}, cfg)
        self.assertIn("needs a media server", str(e.exception))

    def test_changes_toggle_says_managed_only(self):
        self.assertIn("(Managed libraries only)", S.DECISION_WORDS["delete_unmanaged_formats"][0]
                      if hasattr(S, "DECISION_WORDS") else SRC)

    def test_error_for_a_login_client_links_its_card(self):
        html = S.error_fix_html("qBittorrent app/version: HTTP 403", "qbit")
        self.assertIn("int-qbit", html)
        self.assertIn("login", html)
        self.assertIn("Plex refused its key", S.error_fix_html("HTTP 401", "plex"))

    def test_dns_failure_in_words(self):
        self.assertNotIn("Errno", S.friendly_error("<urlopen error [Errno -2] Name or service not known>"))


class PackUpgradesNote(unittest.TestCase):
    def test_note_text_in_the_plan(self):
        src = _testenv.arrtool_source()
        self.assertIn("has Upgrades Allowed off: its new scores never upgrade a file", src)


class TypedAndNotNow(W.Page):
    def test_wizard_clean_keeps_typed_fields_never_a_key(self):
        c = S.wizard_clean({"typed": {"step": 2, "fields": {"url~radarr": "http://x", "key~radarr": "SECRET123",
                                                             "value": "SECRET123", "host": "10.0.0.2"}},
                            "appkeys": ["QBIT_PASSWORD", "bad name"], "warned": ["http://x:7878", "nope"]})
        self.assertEqual(c["typed"], {"step": 2, "fields": {"url~radarr": "http://x", "host": "10.0.0.2"}})
        self.assertEqual(c["appkeys"], ["QBIT_PASSWORD"])
        self.assertEqual(c["warned"], ["http://x:7878"])
        self.assertNotIn("SECRET123", json.dumps(c))
        self.assertEqual(S._wt({"typed": {"a": "b"}}, "a", "x"), "b")
        self.assertEqual(S._wt({}, "a", "x"), "x")
        self.assertFalse(S._wc({"typed": {"a": "on"}}, "b", True))       # an unticked box isn't posted
        self.assertTrue(S._wc({}, "b", True))

    def test_refused_step_shows_what_was_typed(self):
        self.start(W.fixture())
        self.svc.url_ping = lambda u: 200
        self.post({"step": "1", "go": "start"})
        c, _, h = self.post({"step": "2", "go": "next", "url~radarr": "not an address"})
        self.assertIn("/wizard?step=2&error=", h["Location"])
        body = self.req("GET", h["Location"], self.h)[1].decode()
        self.assertIn("value='not an address'", body)
        self.assertNotIn("not an address", json.dumps(self.state().get("draft")))
        self.req("GET", "/wizard?step=2", self.h)                          # a later visit: the draft's own values
        c, _, h = self.post({"step": "2", "go": "back"})
        self.assertNotIn("typed", self.state())

    KEY, LOGIN = "madeupkey0123456789", "madeuplogin"

    def draft_text(self):
        with open(self.svc.wizard_path(), encoding="utf-8") as fh:
            return fh.read()

    def test_an_address_the_draft_cant_hold_is_refused_in_words(self):
        self.start(W.fixture())
        self.svc.url_ping = lambda u: 200
        self.post({"step": "1", "go": "start"})
        code = "0123456789abcdef" * 2
        for f in ({"step": "2", "go": "next", "url~radarr": "http://10.0.0.5:7878/a@b"},
                  {"step": "2", "go": "next", "url~radarr": f"http://10.0.0.5:7878/{code}"},
                  {"step": "2", "go": "addhand", "new_name": "mine", "new_app": "radarr", "new_url": f"http://10.0.0.5:1/{code}"},
                  {"step": "5", "go": "update", "app~seerr": "url", "appurl~seerr": f"http://10.0.0.5:5055/{code}"}):
            with self.subTest(f):
                _, _, h = self.post(f)
                self.assertIn("/wizard?step=" + f["step"] + "&error=", h["Location"])
                self.assertIn(S._e("can't be told from a login or a key"), self.req("GET", h["Location"], self.h)[1].decode())
                self.assertNotIn(code, self.draft_text())

    def test_a_refused_address_leaves_no_key_and_no_login_in_the_draft_file(self):
        self.start(W.fixture())
        self.svc.url_ping = lambda u: 200
        self.post({"step": "1", "go": "start"})
        for step, field, url, shown in (
                ("2", "url~radarr", f"http://10.0.0.5:7878/?apikey={self.KEY}", "http://10.0.0.5:7878/"),
                ("2", "url~radarr", f"http://bob:{self.LOGIN}@10.0.0.5:7878", "http://10.0.0.5:7878"),
                ("5", "appurl~seerr", f"http://10.0.0.5:5055/?apikey={self.KEY}", "http://10.0.0.5:5055/"),
                ("5", "appurl~plex", f"http://bob:{self.LOGIN}@10.0.0.5:32400", "http://10.0.0.5:32400"),
                ("5", "appurl~plex", f"http://10.0.0.5:32400/#{self.KEY}", "http://10.0.0.5:32400/")):
            with self.subTest(url=url, step=step):
                _, _, h = self.post({"step": step, "go": "next", field: url})
                self.assertIn(f"/wizard?step={step}&error=", h["Location"])
                kept = self.draft_text()
                self.assertNotIn(self.KEY, kept)
                self.assertNotIn(self.LOGIN, kept)
                self.assertEqual(self.state()["typed"]["fields"][field], shown)      # the rest of it comes back
                body = self.req("GET", h["Location"], self.h)[1].decode()
                self.assertIn(S._e(S.WIZ_SHORTENED), body)
                self.assertNotIn(self.KEY, body)
                self.assertNotIn(self.LOGIN, body)

    def test_an_address_as_the_draft_may_hold_it(self):
        for typed, kept in (("http://h:5055/?apikey=x", "http://h:5055/"), ("http://bob:pw@h:1/x", "http://h:1/x"),
                            ("bob:pw@h", "h"), ("http://u:p@w@h:1", "http://h:1"),
                            # where the login ends can't be told: nothing is kept
                            ("http://bob:p#w@h", ""), ("http://bob:p/w@h", ""), ("http://bob:p?w@h", ""),
                            ("http://bob:hunter", ""),
                            ("not an address", "not an address"), ("10.0.0.2", "10.0.0.2"),
                            ("http://[::1]:78/a", "http://[::1]:78/a"), ("http://radarr:7878/radarr",) * 2):
            self.assertEqual(S.wiz_plain_address(typed), kept, typed)
        self.assertEqual(S.wiz_shortened_words({"url~radarr": "not an address", "host": " 10.0.0.2 "}), "")

    def test_a_draft_an_older_version_saved_is_cleaned_when_it_is_read(self):
        bad = f"http://10.0.0.5:7878/?apikey={self.KEY}"
        c = S.wizard_clean({"keytest": {"radarr": {"ok": True, "url": bad}}, "warned": [bad],
                            "typed": {"step": 5, "fields": {"appurl~seerr": bad}},
                            "draft": {"libs": {"radarr": {"app": "radarr", "url": bad}}, "apps": {"seerr": bad},
                                      "manual": [{"name": "r2", "app": "radarr", "url": bad, "env": "R2_API_KEY"}]}})
        self.assertNotIn(self.KEY, json.dumps(c))
        self.assertEqual(c["draft"]["libs"]["radarr"]["url"], "http://10.0.0.5:7878")
        self.assertEqual(c["draft"]["manual"][0]["url"], "http://10.0.0.5:7878")

    def test_not_now_keeps_the_step_edits(self):
        self.start(W.fixture())
        self.post({"step": "1", "go": "start"})
        c, _, h = self.post({"step": "3", "go": "dismiss", "files": "small", "originals": "no",
                             "mode~radarr": "addon"})
        st = self.state()
        self.assertTrue(st["dismissed"])
        self.assertEqual(st["step"], 3)
        self.assertEqual(st["draft"]["libs"]["radarr"]["mode"], "addon")

    def test_step2_names_a_library_that_does_not_answer_once(self):
        self.start(W.fixture())
        self.svc.url_ping = lambda u: None
        self.post({"step": "1", "go": "start"})
        c, _, h = self.post({"step": "2", "go": "next"})
        self.assertIn("error=", h["Location"])
        body = self.req("GET", h["Location"], self.h)[1].decode()
        self.assertIn("http://radarr:7878", body)
        self.assertIn("Next again", body)
        c, _, h = self.post({"step": "2", "go": "next"})                  # Next again goes on
        self.assertEqual(h["Location"], "/wizard?step=3")


class NotUsed(W.Page):
    """a first start with only Radarr, or only Sonarr: the other example library is left out on step 2, and Save writes
    a config without it"""
    def first(self, **conf):
        with open(os.path.join(os.path.dirname(HERE), "config", "instances.example.json"), encoding="utf-8") as fh:
            cfg = dict(json.load(fh), _seeded_by="first start", **conf)
        self.start(cfg)
        self.svc.url_ping = lambda u: 200
        self.post({"step": "1", "go": "start"})

    def step2(self):
        return self.req("GET", "/wizard?step=2", self.h)[1].decode()

    def saved(self):
        with open(self.svc.config_path, encoding="utf-8") as fh:
            return json.load(fh)["instances"]

    def test_either_one_is_left_out_and_save_writes_the_other(self):
        for gone, kept in (("sonarr", "radarr"), ("radarr", "sonarr")):
            with self.subTest(gone=gone):
                self.setUp()
                self.first()
                self.assertIn(f"value='unuse~{gone}'", self.step2())
                url = f"http://10.0.0.5:{'7878' if kept == 'radarr' else '8989'}"
                self.post({"step": "2", "go": f"unuse~{gone}", f"url~{kept}": url})
                draft = self.state()["draft"]
                self.assertEqual((draft["unused"], draft["libs"][kept]["url"]), ([gone], url))     # the other answer stays
                self.assertIn(gone, self.saved())                                                  # nothing before Save
                page = self.step2()
                self.assertIn(f"value='reuse~{gone}'", page)
                self.assertNotIn(f"name='key~{gone}'", page)
                self.assertNotIn(gone, self.svc.wizard_lib_keys())
                forms = S.wizard_forms(draft, self.svc.cfg)
                self.assertIn({"section": "instance_remove", "instance": gone}, forms)
                self.assertFalse([k for f in forms for k in f if gone in k])
                self.svc.wizard_save()
                self.assertEqual(sorted(n for n in self.saved() if not n.startswith("_")), [kept])

    def test_the_last_one_stays(self):
        self.first()
        self.post({"step": "2", "go": "unuse~sonarr"})
        _, _, h = self.post({"step": "2", "go": "unuse~radarr"})
        self.assertIn("radarr is the only library left", self.req("GET", h["Location"], self.h)[1].decode())
        self.assertEqual(self.state()["draft"]["unused"], ["sonarr"])

    def test_the_one_added_by_hand_stays_when_it_is_the_last(self):
        self.first()
        self.post({"step": "2", "go": "addhand", "new_name": "mine", "new_app": "radarr", "new_url": "http://10.0.0.5:7878"})
        for n in ("radarr", "sonarr"):
            self.post({"step": "2", "go": f"unuse~{n}"})
        self.assertEqual(self.state()["draft"]["unused"], ["radarr", "sonarr"])
        _, _, h = self.post({"step": "2", "go": "drop", "name": "mine"})
        self.assertIn("mine is the only library left", self.req("GET", h["Location"], self.h)[1].decode())
        self.assertEqual([m["name"] for m in self.state()["draft"]["manual"]], ["mine"])
        self.post({"step": "2", "go": "reuse~sonarr"})
        self.post({"step": "2", "go": "drop", "name": "mine"})
        self.assertFalse(self.state()["draft"].get("manual"))

    def test_a_key_typed_in_another_row_is_said_not_kept(self):
        self.first()
        key = "k" * 32
        for go in ("unuse~sonarr", "reuse~sonarr"):
            _, _, h = self.post({"step": "2", "go": go, "key~radarr": key, "key~sonarr": key})
            page = self.req("GET", h["Location"], self.h)[1].decode()
            self.assertIn(S._e("The key you typed for radarr wasn't saved: paste it again."), page)
            self.assertNotIn(key, page)
        self.assertFalse(self.svc._store().get("keys"))
        _, _, h = self.post({"step": "2", "go": "unuse~sonarr"})
        self.assertNotIn("paste it again", self.req("GET", h["Location"], self.h)[1].decode())

    def test_it_comes_back(self):
        self.first()
        self.post({"step": "2", "go": "unuse~sonarr"})
        self.post({"step": "2", "go": "reuse~sonarr"})
        self.assertFalse(self.state()["draft"].get("unused"))
        self.assertIn("name='key~sonarr'", self.step2())

    def test_a_library_named_elsewhere_stays_and_says_where(self):
        self.first(bazarr={"url": "http://10.0.0.5:6767", "api_key_env": "BAZARR_API_KEY", "instances": ["sonarr"]})
        _, _, h = self.post({"step": "2", "go": "unuse~sonarr"})
        self.assertIn("sonarr is still named in", self.req("GET", h["Location"], self.h)[1].decode())
        self.assertFalse(self.state()["draft"].get("unused"))

    def test_only_an_example_library_of_a_first_start(self):
        self.first()
        seeded = self.svc.cfg
        real = json.loads(json.dumps(seeded))
        real["instances"]["sonarr"]["url"] = "http://10.0.0.5:8989"
        later = {k: v for k, v in seeded.items() if k != "_seeded_by"}
        for cfg, may in ((seeded, True), (real, False), (later, False)):
            self.assertEqual(S.wiz_may_unuse(cfg, "sonarr"), may)
            self.assertEqual(len(S.wizard_libraries({"unused": ["sonarr"]}, cfg)), 1 if may else 2)      # a mark alone
        with self.assertRaisesRegex(ValueError, "example address"):
            S.wizard_unuse("sonarr", True, {}, {}, {"cfg": real})


class AnswersChangedUnderTheConfirm(W.Page):
    """Save saves the answers its confirm page listed, never the ones another tab gave since"""
    def confirm(self):
        self.start(W.local())
        self.post({"step": "1", "go": "start"})
        self.post({"step": "6", "go": "back", "job~backup": "on"})
        page = self.post({"step": "7", "go": "save"})[1].decode()
        return re.search(r"name='?answers'? value='?([0-9a-f]{16})", page).group(1)

    def file(self):
        with open(self.svc.config_path, encoding="utf-8") as fh:
            return fh.read()

    def test_another_tabs_answers_are_refused_and_kept_in_the_draft(self):
        mark, before = self.confirm(), self.file()
        self.post({"step": "6", "go": "back", "job~backup": "on", "job~hygiene-audit": "on"})       # the second tab
        _, _, h = self.post({"step": "7", "go": "save", "confirmed": "1", "answers": mark})
        self.assertIn("/wizard?step=7&error=", h["Location"])
        self.assertIn(S._e(S.WIZ_OTHER_ANSWERS), self.req("GET", h["Location"], self.h)[1].decode())
        self.assertEqual(self.file(), before)
        self.assertIn("hygiene-audit", self.state()["draft"]["jobs"])

    def test_a_browsers_form_without_the_mark_is_refused_and_a_script_may_leave_it_out(self):
        _mark, before = self.confirm(), self.file()
        _, _, h = self.post({"step": "7", "go": "save", "confirmed": "1"})
        self.assertIn("/wizard?step=7&error=", h["Location"])
        self.assertEqual(self.file(), before)
        script = {k: v for k, v in self.h.items() if k != "Accept"}
        self.assertEqual(self.post({"step": "7", "go": "save", "confirmed": "1"}, script)[0], 200)
        self.assertNotEqual(self.file(), before)

    def test_the_answers_it_listed_are_saved(self):
        mark, before = self.confirm(), self.file()
        self.req("GET", "/wizard?step=6", self.h)                       # looking around changes no answer
        _, _, h = self.post({"step": "7", "go": "save", "confirmed": "1", "answers": mark})
        self.assertEqual(h["Location"], "/wizard?done=1")
        self.assertNotEqual(self.file(), before)

    def test_the_draft_that_is_saved_is_the_one_compared(self):
        mark = self.confirm()
        st = self.svc.wizard_load()
        self.svc.wizard_store(dict(st, draft=dict(st["draft"], jobs=[])))
        with self.assertRaisesRegex(ValueError, "answers changed"):
            self.svc.wizard_save(mark)


class ConfigChangedUnderTheDraft(W.Page):
    """answers given over an older config never put its settings back"""
    def change(self):
        """what the owner does on Settings meanwhile: sonarr to Read only, a second profile for radarr"""
        def mutate(c):
            S.set_library_mode(c, "sonarr", "protect", None)
            c["instances"]["radarr"]["score_profiles"] = ["Another Profile"]
        self.assertTrue(self.svc.save_config(mutate, "a test"))

    def live(self):
        with open(self.svc.config_path) as fh:
            i = json.load(fh)["instances"]
        return i["sonarr"]["mode"], i["radarr"].get("score_profiles")

    def said(self, h):
        return self.svc.flash[re.search(r"(?:msg|error)=([0-9a-f]+)", h["Location"]).group(1)]

    def test_done_with_nothing_to_change_keeps_no_draft(self):
        self.start(W.local())
        self.post({"step": "1", "go": "start"})
        self.assertTrue(self.state()["draft"])
        self.post({"step": "7", "go": "dismiss", "to": "setup"})
        self.assertEqual(self.state()["draft"], {})

    def test_an_old_draft_starts_again_from_the_config_and_says_so(self):
        self.start(W.local())
        self.post({"step": "1", "go": "start"})
        self.post({"step": "6", "go": "dismiss", "job~torrent-audit": "on"})
        self.assertIn("torrent-audit", self.state()["draft"]["jobs"])
        self.change()
        _, _, h = self.post({"step": "1", "go": "start"})
        self.assertEqual(self.said(h), S.WIZ_RESTARTED)
        self.assertEqual(S.wizard_forms(self.state()["draft"], self.svc.cfg), [])
        self.assertEqual(self.live(), ("protect", ["Another Profile"]))

    def test_someone_who_only_looks_leaves_the_message_for_the_owner(self):
        """C3-2: a viewer's GET shows the message and stores nothing, so the owner's Next is still refused with it"""
        self.start(W.local())
        self.post({"step": "1", "go": "start"})
        self.post({"step": "3", "go": "back"})
        self.change()
        with open(self.svc.wizard_path(), "rb") as fh:
            before = fh.read()
        with mock.patch.object(S.Handler, "_role", lambda s: "viewer"):
            for step in ("", "?step=2", "?step=3"):
                self.assertIn("Your settings changed after you started this setup",
                              self.req("GET", "/wizard" + step, self.h)[1].decode(), step)
        with open(self.svc.wizard_path(), "rb") as fh:
            self.assertEqual(fh.read(), before)
        _, _, h = self.post({"step": "3", "go": "next"})
        self.assertIn("/wizard?step=3&error=", h["Location"])
        self.assertEqual(self.said(h), S.WIZ_RESTARTED)

    def test_a_draft_from_before_the_update_is_dropped_and_says_why(self):
        """1.1.3's draft doesn't say what config it was started over: dropped, but nobody changed the settings"""
        self.start(W.local())
        self.post({"step": "1", "go": "start"})
        st = self.svc.wizard_load()
        with open(self.svc.wizard_path()) as fh:
            raw = json.load(fh)
        self.assertEqual(raw.pop("cfgfp"), st["cfgfp"])
        with open(self.svc.wizard_path(), "w") as fh:
            json.dump(raw, fh)
        body = self.req("GET", "/wizard?step=3", self.h)[1].decode()
        self.assertIn("Optimizearr was updated after you started this setup", body)
        self.assertNotIn(S.WIZ_RESTARTED, body)
        self.assertNotIn("was updated after", self.req("GET", "/wizard?step=3", self.h)[1].decode())

    def test_a_save_from_an_open_page_is_refused(self):
        self.start(W.local())
        self.post({"step": "1", "go": "start"})
        self.post({"step": "6", "go": "next", "job~backup": "on"})
        self.change()
        _, _, h = self.post({"step": "7", "go": "save", "confirmed": "1"})
        self.assertIn(S.WIZ_RESTARTED, str(self.said(h)))
        self.assertEqual(self.live(), ("protect", ["Another Profile"]))

    def test_the_page_says_it_once(self):
        self.start(W.local())
        self.post({"step": "1", "go": "start"})
        self.change()
        self.assertIn(S.WIZ_RESTARTED, self.req("GET", "/wizard?step=3", self.h)[1].decode())
        self.assertNotIn(S.WIZ_RESTARTED, self.req("GET", "/wizard?step=3", self.h)[1].decode())

    def test_other_settings_may_change_under_a_draft(self):
        self.start(W.local())
        self.post({"step": "1", "go": "start"})
        self.post({"step": "6", "go": "dismiss", "job~torrent-audit": "on"})
        self.svc.save_config(lambda c: c["instances"]["radarr"].setdefault("score_overrides", {}).update(av1=-700), "a test")
        self.post({"step": "1", "go": "start"})
        self.assertIn("torrent-audit", self.state()["draft"]["jobs"])

    def test_the_confirm_says_what_is_different_from_now(self):
        cfg = W.local(queue_clean={"keep_in_client_indexers": ["Alpha", "Beta"]})
        cfg["instances"]["radarr"]["score_profiles"] = ["First", "Second"]
        d = S.wizard_draft_from_config(cfg)
        d["libs"]["sonarr"]["mode"] = "protect"
        d["libs"]["radarr"]["profiles"].pop()
        d["tracker_list"] = ["Alpha"]
        lines = S.wizard_groups_summary(S.wizard_groups(d, cfg))
        for w in ("sonarr changes type: Managed → Read only", "radarr stops using the quality profile Second",
                  "Taken off the private trackers: Beta"):
            self.assertIn(w, lines)


class OrphanKeys(W.Page):
    def test_a_key_for_an_app_not_in_the_config_is_removed_on_save(self):
        self.start(W.fixture())
        with self.svc.secrets_lock:
            d = self.svc._store()
            d.setdefault("keys", {})["QBIT_PASSWORD"] = {"value": "pw-for-test-only", "urls": []}
            self.svc._save_store(d)
        self.assertEqual(self.svc.wizard_drop_unused_keys(["QBIT_PASSWORD", "RADARR_API_KEY"]), ["QBIT_PASSWORD"])
        self.assertNotIn("QBIT_PASSWORD", self.svc._store().get("keys") or {})
        self.assertEqual(self.svc.wizard_drop_unused_keys(["QBIT_PASSWORD"]), [])


class QbitLogin(unittest.TestCase):
    def test_login_written_only_once_saved(self):
        cfg = W.local()
        cfg.pop("qbit", None)
        d = S.wizard_update(5, {"app~qbit": "0"}, S.wizard_draft_from_config(cfg), W.ctx(cfg))
        new, _, err = S.wizard_preview(d, cfg)
        self.assertIsNone(err)
        self.assertNotIn("pass_env", new["qbit"])                    # no login asked: no "Keys still needed"
        d["logins"] = ["qbit"]
        new, _, err = S.wizard_preview(d, cfg)
        self.assertIsNone(err)
        self.assertEqual((new["qbit"]["user_env"], new["qbit"]["pass_env"]), ("QBIT_USER", "QBIT_PASSWORD"))
        self.assertEqual(S.wizard_clean({"draft": {"logins": ["qbit", "plex"]}})["draft"].get("logins"), ["qbit"])


class LibrariesTick(unittest.TestCase):
    def test_ticked_guards_on_a_default_config_write_nothing(self):
        cfg = W.fixture()
        cfg["instances"]["radarr"].setdefault("features", {}).pop("language_guards", None)
        before = copy.deepcopy(cfg)
        f = {"section": "general", "tab": "libraries", "lgshown~radarr": "1", "lg~radarr": "on"}
        mutate, _ = S.config_mutation(f, cfg)
        mutate(cfg)
        self.assertNotIn("language_guards", cfg["instances"]["radarr"].get("features") or {})
        self.assertEqual(cfg["instances"]["radarr"], before["instances"]["radarr"])


class SetupNotNeeded(unittest.TestCase):
    def test_naming_and_x264_not_needed_without_a_managed_library(self):
        class Fake:
            cfg = {"connection": {"method": "local"}, "instances": {"radarr": {"app": "radarr", "mode": "addon"}}}

            def torrent_client_set_up(self):
                return True
        out = S.Service.setup_not_needed(Fake())
        self.assertIn("no library is Managed", out["naming fixed"])
        self.assertIn("x264 text required", out)
        Fake.cfg["instances"]["radarr"]["mode"] = "tiered"
        self.assertNotIn("naming fixed", S.Service.setup_not_needed(Fake()))


class IntegrationCards(unittest.TestCase):
    def test_several_bazarrs_listed_with_their_keys(self):
        cur = [{"name": "Bazarr 1", "url": "http://b1:6767", "instances": ["radarr"], "api_key_env": "BAZARR_API_KEY"},
               {"name": "Bazarr 2", "url": "http://b2:6767", "instances": ["sonarr"], "api_key_env": "BAZARR_2_API_KEY"}]
        html = S._integration_card("bazarr", cur, None, None)
        self.assertIn("2 servers", html)
        self.assertIn("Its secrets are read from <code>BAZARR_2_API_KEY</code>", html)
        self.assertIn("Add another Bazarr", html)                   # a third one from the card itself
        self.assertIn("integration_remove", html)

    def test_local_prowlarr_reads_appdata_and_has_no_remove(self):
        html = S._integration_card("prowlarr", None, None, None, local=True)
        self.assertIn("Read from appdata", html)
        self.assertNotIn("integration_remove", html)

    def test_found_count_against_the_config_now(self):
        v = {"method": "local", "blocks": {"qbit": {"url": "http://q:8080"}},
             "detected": {"at": "2026-12-12T00:00:00", "apps": [{"block": "qbit"},
                                                                  {"block": "plex", "address": "http://plex:32400"}]}}
        html = S.render_detect_bar(v)
        self.assertIn("1 app found, not set up yet", html)
        # a folder that didn't answer (no address) is listed apart, not counted (1.0.4)
        v["detected"]["apps"][1].pop("address")
        self.assertIn("No new app answered", S.render_detect_bar(v))


class HostRefused(unittest.TestCase):
    def test_421_gives_the_exact_line(self):
        self.assertIn('"service": {{"allowed_hosts": ["{name}"]}}', SRC)
        self.assertIn("Settings → General → Other host names", SRC)


class AnimeSettingsAndFinds(unittest.TestCase):
    def test_settings_mode_change_applies_the_anime_rule(self):
        for mode, pack in (("tiered", None), ("addon", None)):
            c = {"instances": {"sonarr-anime": {"app": "sonarr", "mode": "protect"}}}
            S.set_library_mode(c, "sonarr-anime", mode, "tv" if mode == "tiered" else None, pack)
            f = c["instances"]["sonarr-anime"].get("features") or {}
            self.assertIs(f.get("language_guards"), False, mode)

    def test_archived_and_non_arr_finds(self):
        found = {"found": [{"name": "radarr-old", "app": "radarr", "archived": True},
                           {"name": "radarr2", "app": "radarr"}]}
        self.assertEqual(S.find_new_count(found, {}), 1)
        rows = S._wiz_found_libs({"found": [{"name": "prowlarr", "app": "prowlarr", "answering": True}]}, {})
        self.assertTrue(rows and rows[0][1] is False and "not a library" in rows[0][2], rows)


if __name__ == "__main__":
    unittest.main()
