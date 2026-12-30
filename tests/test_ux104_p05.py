"""1.0.4 UX, package P05: wizard, library and login changes that could hurt quietly.

- 4.1: the wizard sets the language guards from the Languages answer (or a Managed (anime) pick) only, never from a
  library's name: a run with no edits reviews as "Nothing to change" (the demo config, and a library named
  sonarr-anime on plain Managed).
- 4.21: Use the suggestions says what it sets and counts only what it changes; on a re-run a saved library (Read only
  or Managed) isn't suggested again, and step 3 says so when nothing is marked Suggested.
- 4.F30 / 4.F31: the wizard's footer names the keys saved at once; the dubs choice names the blocks that stay.
- 4.F19 / 4.F20: Remove… (a library) says its formats and scores stay in the arr; a type change says what happens to
  its per-title copies.
- 4.19: the risk has its own "What can't be undone" line (Turn delete on…, Make / Rotate a viewer token); Turn delete
  on… lists each library's Recycle Bin from the Apps check.
- 4.23 / 1.F21: a Sessions section with Log out everywhere; a changed password says every other browser is out.
- 5.2 / 5.3 / 4.F21: one place says where the setup code is and how to reset the password (Unraid path, Compose), with
  the viewer's line; About shows the Unraid host folder on a local connection.
- 7.10: the viewer help leads with what it is for; the header details are folded; the token page links the docs.
- 4.F33: Rotate… is a red confirm, posting the same fields."""
import copy
import html as _html
import json
import os
import re
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.dirname(HERE))
sys.path.insert(0, os.path.join(os.path.dirname(HERE), "docs", "screenshots"))
import _testenv  # noqa: E402,F401  each test starts clean (tests/_testenv.py)
import make as M  # noqa: E402
import service as S  # noqa: E402
import test_setup_wizard as W  # noqa: E402
import test_viewer_rollback as VR  # noqa: E402

ST = W.ST
TMP = tempfile.mkdtemp()


def demo_cfg():
    return M.demo_config(TMP)


def anime_plain_cfg():
    """a library named sonarr-anime on plain Managed with its language guards on (Mostly English everywhere)"""
    c = W.fixture()
    c["instances"]["sonarr-anime"] = {"app": "sonarr", "mode": "tiered", "ladder": c["instances"]["sonarr"]["ladder"],
                                      "url": "http://sonarr-anime:8989", "api_key_env": "SONARR_ANIME_API_KEY",
                                      "features": {"language_blocks": True}}
    return c


def text(h):
    h = re.sub(r"</?(?:p|li|ul|ol|tr|td|th|h2|section|details|summary)\b[^>]*>", " ", str(h))
    return " ".join(_html.unescape(re.sub(r"<[^>]+>", "", h)).split())


SRC = _testenv.service_source()


def step3_as_shown(draft, cfg):
    """the form step 3 posts when Next is pressed without touching anything: the checked radios and boxes, the
    hidden fields"""
    h = S._wiz_taste(draft, W.ctx(cfg))
    f = {}
    for tag in re.findall(r"<input\b[^>]*>", h):
        name = re.search(r"name=(?:'([^']*)'|(\S+?))[ >]", tag + " ")
        val = re.search(r"value=(?:'([^']*)'|([^\s>]+))", tag)
        if not name:
            continue
        name = _html.unescape(name.group(1) or name.group(2))
        val = _html.unescape((val.group(1) or val.group(2)) if val else "on")
        if "type=hidden" in tag or (("type=radio" in tag or "type=checkbox" in tag) and " checked" in tag):
            f[name] = val
    return f


class NoEditRun(unittest.TestCase):
    """4.1"""

    def check_nothing(self, cfg):
        d = S.wizard_draft_from_config(cfg)
        self.assertEqual(S.wizard_forms(d, cfg), [])
        d = S.wizard_update(3, step3_as_shown(d, cfg), d, W.ctx(cfg))      # Next on step 3, nothing touched
        self.assertEqual(S.wizard_forms(d, cfg), [])
        self.assertEqual(S.wizard_words(d, cfg), [])
        self.assertIn("Nothing to change", S._wiz_review(d, W.ctx(cfg)))

    def test_demo_config_reviews_as_nothing_to_change(self):
        cfg = demo_cfg()
        self.assertIn("sonarr-anime", cfg["instances"])
        self.check_nothing(cfg)

    def test_a_library_named_anime_on_plain_managed(self):
        cfg = anime_plain_cfg()
        self.assertEqual(S.wizard_draft_from_config(cfg)["originals"], "no")
        self.check_nothing(cfg)

    def test_the_answer_still_sets_the_guards(self):
        cfg = anime_plain_cfg()
        d = dict(S.wizard_draft_from_config(cfg), originals="yes")
        words = " ".join(S.wizard_words(d, cfg))
        self.assertIn("sonarr-anime: language guards off (dubbed and dual-audio releases allowed).", words)
        self.assertNotIn("anime: Japanese originals", words)

    def test_turned_managed_follows_the_answer_not_the_name(self):
        cfg = anime_plain_cfg()
        cfg["instances"]["sonarr-anime"] = {"app": "sonarr", "mode": "protect", "url": "http://sonarr-anime:8989",
                                            "api_key_env": "SONARR_ANIME_API_KEY"}
        d = S.wizard_draft_from_config(cfg)
        d["libs"]["sonarr-anime"]["mode"] = "tiered"
        d["originals"] = "no"
        work, forms, err = S.wizard_preview(d, cfg)
        self.assertIsNone(err)
        feats = work["instances"]["sonarr-anime"].get("features") or {}
        self.assertIsNot(feats.get("language_guards"), False)            # Mostly English: the guards stay on
        # an explicit Managed (anime) pick is the pack, with its own guards
        d["libs"]["sonarr-anime"]["mode"] = "anime"
        forms = S.wizard_forms(d, cfg)
        self.assertIn({"section": "general", "tab": "libraries", "mode_sonarr-anime": "addon:anime"}, forms)
        self.assertFalse(any(k.startswith("lgshown~") for f in forms for k in f))

    def test_the_more_fold_says_the_name_never_decides(self):
        self.assertNotIn("anime in its name", S.WIZ_LANG_NO[2])
        self.assertIn("Managed (anime)", S.WIZ_LANG_NO[2])


class Suggestions(unittest.TestCase):
    """4.21"""

    def cfg(self):
        c = W.fixture()            # radarr-4k is saved Read only
        self.assertEqual(c["instances"]["radarr-4k"]["mode"], "protect")
        return c

    def test_a_saved_read_only_library_is_not_suggested_again(self):
        c = self.cfg()
        self.assertIsNone(S.wiz_suggest_here("radarr-4k", "radarr", True, c))
        self.assertEqual(S.wiz_suggest_here("radarr-4k", "radarr", True, dict(c, _seeded_by="x"))[0], "uhd")
        self.assertEqual(S.wiz_suggest_here("radarr-4k", "radarr", False, {"instances": {}, **{
            k: v for k, v in c.items() if k != "instances"}})[0], "uhd")      # a library not in the config yet

    def test_a_saved_managed_library_is_not_suggested_again(self):
        c = anime_plain_cfg()                                     # sonarr-anime saved as plain Managed
        self.assertIsNone(S.wiz_suggest_here("sonarr-anime", "sonarr", True, c))
        self.assertIsNone(S.wiz_suggest_here("radarr", "radarr", True, c))
        self.assertEqual(S.wiz_suggest_here("sonarr-anime", "sonarr", True, dict(c, _seeded_by="x"))[0], "anime")
        d = S.wizard_draft_from_config(c)
        self.assertEqual(S.wiz_suggest_count(d, c), 0)
        h = S._wiz_taste(d, W.ctx(c))
        self.assertNotIn("value=suggest", h)
        self.assertNotIn("<span class='pill p-ok'>Suggested</span>", h)

    def test_lead_offers_the_suggested_picks_only_when_there_are_some(self):
        c = self.cfg()
        h = text(S._wiz_taste(S.wizard_draft_from_config(c), W.ctx(c)))
        self.assertNotIn("Take the Suggested picks", h)
        # Round 26 J9: with nothing marked, the plain lead (no sentence about marks that aren't there)
        self.assertIn(S.WIZ_TASTE_PLAIN, h)
        self.assertNotIn("Nothing is marked Suggested", h)
        cs = dict(c, _seeded_by="optimizearr 1.0.3")
        h = text(S._wiz_taste(S.wizard_draft_from_config(cs), W.ctx(cs)))
        self.assertIn("Suggested is the usual choice: Managed for your main Radarr and Sonarr", h)
        self.assertNotIn("Nothing is marked Suggested", h)
        self.assertEqual(S.wiz_taste_lead(0, True),
                         "Each library marked Suggested is already on its suggestion. Every library keeps its pick.")

    def test_a_new_library_is_still_suggested_on_a_re_run(self):
        c = self.cfg()
        d = S.wizard_draft_from_config(c)
        d["libs"]["sonarr-anime"] = {"app": "sonarr", "add": True, "profiles": [], "profiles_set": False}
        self.assertEqual(S.wiz_suggest_changes(d, c), [("sonarr-anime", "sonarr", "anime")])
        h = S._wiz_taste(d, W.ctx(c))
        self.assertIn("<button name=go value=suggest>Use the suggestions and go on (1)</button>", h)
        self.assertIn("Sets the 1 library marked Suggested; the others keep their pick", h)
        d["libs"]["sonarr-anime"]["mode"] = "anime"                       # already on it: nothing to change
        self.assertEqual(S.wiz_suggest_count(d, c), 0)

    def test_button_counts_only_libraries_it_changes(self):
        c = dict(self.cfg(), _seeded_by="optimizearr 1.0.3")              # a first-start config: suggested
        d = S.wizard_draft_from_config(c)
        changes = S.wiz_suggest_changes(d, c)
        names = [n for n, _a, _k in changes]
        self.assertIn("radarr-4k", names)
        self.assertNotIn("radarr", names)            # its draft pick is already Managed, the suggestion
        self.assertTrue(S.wiz_suggest_here("radarr", "radarr", True, c))
        n = S.wiz_suggest_count(d, c)
        self.assertEqual(n, len(changes))
        h = S._wiz_taste(d, W.ctx(c))
        self.assertIn(f"<button name=go value=suggest>Use the suggestions and go on ({n})</button>", h)
        self.assertIn("marked Suggested; the others keep their pick", h)
        self.assertNotIn("Read only for the rest", h)

    def test_flash_says_what_was_set(self):          # 1.2.0: the button goes on, so step 4 names each library's type
        self.assertIn('said3 = "Set to the suggestion: "', SRC)


class SuggestServed(W.Page):
    def test_use_the_suggestions_keeps_a_saved_read_only(self):
        self.start(W.fixture())
        c, _, h = self.post({"step": "3", "go": "suggest", "files": "small", "originals": "no"})
        self.assertEqual(c, 303)
        libs = self.state()["draft"]["libs"]
        self.assertEqual(libs["radarr-4k"].get("mode"), "protect")

    def test_use_the_suggestions_keeps_a_saved_plain_managed_anime(self):
        self.start(anime_plain_cfg())
        c, _, h = self.post({"step": "3", "go": "suggest", "files": "small", "originals": "no"})
        self.assertEqual(c, 303)
        self.assertIn(self.state()["draft"]["libs"].get("sonarr-anime", {}).get("mode"), (None, "tiered"))
        self.assertIn(self.state()["draft"]["libs"].get("radarr", {}).get("mode"), (None, "tiered"))


class FirstStartAnime(unittest.TestCase):
    """4.1 on a first-start config: a seeded anime-named library"""

    def cfg(self):
        c = anime_plain_cfg()
        c["instances"]["sonarr-anime"]["features"] = {"language_guards": False}
        c["_seeded_by"] = "optimizearr 1.0.3"
        return c

    def test_suggestions_give_the_anime_pack_and_no_language_form(self):
        c = self.cfg()
        d = S.wizard_draft_from_config(c)
        self.assertIn(("sonarr-anime", "sonarr", "anime"), S.wiz_suggest_changes(d, c))
        for n, app, kind in S.wiz_suggest_changes(d, c):
            d["libs"].setdefault(n, {"app": app, "add": False, "profiles": [], "profiles_set": False})["mode"] = kind
        d["originals"] = "no"
        forms = S.wizard_forms(d, c)
        self.assertTrue(any(f.get("mode_sonarr-anime") == "addon:anime" for f in forms))
        self.assertFalse(any(k in ("lgshown~sonarr-anime", "lg~sonarr-anime") for f in forms for k in f))

    def test_plain_managed_with_mostly_english_reviews_the_guards_on(self):
        c = self.cfg()
        d = S.wizard_draft_from_config(c)
        d["libs"]["sonarr-anime"]["mode"] = "tiered"
        d["originals"] = "no"
        self.assertIn("sonarr-anime: language guards on (foreign dubs blocked).", S.wizard_words(d, c))
        self.assertIn("sonarr-anime: language guards on (foreign dubs blocked).",
                      _html.unescape(S._wiz_review(d, W.ctx(c))))


class WizardWords(unittest.TestCase):
    """4.F30 / 4.F31"""

    def test_footer_names_the_keys_saved_at_once(self):
        for i in (2, 3, 4, 5, 6):
            h = S._wiz_page(i, "<form id=wf%d></form>" % i)
            self.assertIn("on step 2 when you press Save and test, on step 5 when you press Next.", h)
            self.assertIn("Nothing in the config changes until you press Save on the last step", h)
        self.assertNotIn("Keys you save", S._wiz_page(7, "x"))

    def test_every_link_to_the_wizard_says_when_a_key_is_saved(self):
        """1.3.0 (X10-4)"""
        for h in (S.WIZARD_OFFER, S.SETUP_WIZARD_LINE, S.WIZARD_OFFER_LEAD, " ".join(S.PAGE_INTRO["Setup wizard"])):
            self.assertIn("Settings are saved at the last step. An API key is saved as soon as you test or enter it.", h)
            self.assertNotIn("Nothing is saved until", h)

    def test_dubs_choice_names_every_block_that_stays(self):
        self.assertIn("these blocks stay: Polish voice-overs, AI dubs, releases tagged with another language's code and, in "
                      "Managed libraries, names with ITA, HIND or UKR right before ENG", S.WIZ_LANG_YES[1])
        self.assertEqual(S.arrtool.ADDON_LANGUAGE_BLOCKS, ["Polish voice-over (block)", "Language code tag (not original)",
                                                   "AI dub (block)"])              # a new one has to be named there too
        self.assertIn(["ITA/HIND/UKR-ENG", r"\b(ITA|HIND|UKR)[ ._-]ENG\b"], S.tiers_data()["lq_title"])


class LibraryConfirms(unittest.TestCase):
    """4.F19 / 4.F20"""

    def test_remove_says_formats_and_scores_stay(self):
        c = W.fixture()
        body, slots = S.save_confirm_page({"section": "instance_remove", "instance": "radarr"}, "remove radarr", "",
                                          [], [], [], c)
        self.assertIn("radarr's formats and scores stay in Radarr and keep working", slots["keeps"])
        self.assertIn("<a href='/backups'>Undo an apply</a>", slots["keeps"])
        _, ro = S.save_confirm_page({"section": "instance_remove", "instance": "radarr-4k"}, "x", "", [], [], [], c)
        self.assertNotIn("formats and scores stay", ro["keeps"])           # Read only: nothing was written to it

    def test_type_change_says_what_happens_to_the_copies(self):
        c = demo_cfg()
        words = S.variants_left_words({"section": "general", "mode_radarr": "addon", "mode_sonarr": "protect"}, c)
        self.assertEqual(len(words), 2, words)
        self.assertIn("radarr: its styles (Keep, Lossless, Efficient) aren't built once it isn't Managed", words[0])
        self.assertIn("stay in Radarr as they are", words[0])
        self.assertIn("sonarr: its styles (Keep, Efficient)", words[1])
        lad = c["instances"]["radarr"]["ladder"]
        self.assertEqual(S.variants_left_words({"mode_radarr": f"tiered:{lad}"}, c), [])



class LibraryConfirmsServed(VR.Base):
    def test_type_change_confirm_names_the_copies(self):
        self.go()
        ck = self.set_password()
        self.svc.save_config(lambda c: c["instances"]["radarr"].setdefault("features", {}).update(
            variants=["Keep"]), "test")
        form = {"section": "general", "tab": "libraries", "mode_radarr": "protect", "mode_sonarr": "tiered:tv"}
        page = self.req("POST", S.CONFIG_POST, self.html(ck), form)[1].decode()
        self.assertIn("radarr: its styles (Keep) aren&#x27;t built once it isn&#x27;t Managed", page)

    def test_remove_confirm_says_the_formats_stay(self):
        self.go()
        ck = self.set_password()
        page = self.req("POST", S.CONFIG_POST, self.html(ck), {"section": "instance_remove",
                                                               "instance": "radarr"})[1].decode()
        self.assertIn("radarr's formats and scores stay in Radarr and keep working", page)
        self.assertIn("<a href='/backups'>Undo an apply</a>", page)


class RiskLine(unittest.TestCase):
    """4.19 and 4.F33"""

    def test_turn_delete_on_has_its_own_risk_line(self):
        h = S.ls_delete_confirm_text("on")
        keeps = re.search(r"<p class=dlg-keeps>(.*?)</p>", h).group(1)
        self.assertNotIn("gone for good", keeps)
        risk = re.search(r"<p class=dlg-risk><b>What can&#x27;t be undone:</b>(.*?)</p>|"
                         r"<p class=dlg-risk><b>What can't be undone:</b>(.*?)</p>", h)
        self.assertTrue(risk, h)
        self.assertIn("gone for good", risk.group(0))
        self.assertLess(h.index("dlg-keeps"), h.index("dlg-risk"))
        self.assertLess(h.index("dlg-risk"), h.index("dlg-undo"))

    def test_turn_delete_on_lists_each_recycle_bin(self):
        cfg = demo_cfg()
        fleet = {"instances": {"radarr": {"matrix": {"recycleBin set": True}},
                               "sonarr": {"matrix": {"recycleBin set": False}}}}
        t = text(S.ls_delete_confirm_text("on", cfg, fleet))
        self.assertIn("radarr: Recycle Bin set: deleted files go there first", t)
        self.assertIn("sonarr: no Recycle Bin: deleted files are gone for good", t)
        t = text(S.ls_delete_confirm_text("on", cfg, None))
        self.assertIn("radarr: not known: press Check apps again on Apps", t)
        self.assertIn("href='/apps'", S.ls_delete_confirm_text("on", cfg, None))

    def test_viewer_token_risk_and_rotate_is_red(self):
        body, fields, label, danger, _ = S.viewer_confirm("token-create", {})
        # Make has nothing that can't be undone (Remove ends the token): the copy warning is under What stays
        self.assertNotIn("class=dlg-risk", body)
        self.assertNotIn("What can't be undone", body)
        keeps = " ".join(re.findall(r"<p class=dlg-keeps>(.*?)</p>", body))      # 1.3.0: a long one goes on in further paragraphs
        self.assertIn("Keep it off chats and screenshots", keeps)
        self.assertIn("every page except Settings", keeps)
        self.assertFalse(danger)
        body, fields, label, danger, _ = S.viewer_confirm("token-rotate", {})
        self.assertIn("class=dlg-risk", body)
        self.assertEqual(danger, "warn")                    # 1.0.6 H1: amber (a new token is there at once)
        self.assertEqual(fields, {"action": "token-rotate"})                # the same POST
        self.assertEqual(label, "Replace the token")
        self.assertIn("the old token can&#x27;t be brought back".replace("&#x27;", "'"), body)

    def test_a_long_line_goes_on_in_further_paragraphs(self):
        """1.3.0: split between two sentences only, never inside a tag, and nothing is lost"""
        a, b, link = "First made up sentence " * 6 + "ends.", "Second one " * 9 + "ends.", "See <b>one. Two " + "x " * 90 + "ends.</b>"
        self.assertEqual(S.slot_html("does", "What happens:", "Short. Two."), "<p class=dlg-does><b>What happens:</b> Short. Two.</p>")
        self.assertEqual(S.slot_html("does", "What happens:", f"{a} {b} {link}"),
                         f"<p class=dlg-does><b>What happens:</b> {a}</p><p class=dlg-does>{b}</p><p class=dlg-does>{link}</p>")
        self.assertEqual(S.sentence_lines("It is <x>. Then 5 GB. Next v1. 2", "q"),
                         "<div class='q'>It is &lt;x&gt;. Then 5 GB. Next v1. 2</div>")
        self.assertEqual(S.sentence_lines("One is done. Two is not.", "q"), "<div class='q'>One is done.</div><div class='q'>Two is not.</div>")

    def test_confirm_slots_order(self):
        self.assertEqual([k for k, _w in S.CONFIRM_SLOTS], ["does", "keeps", "risk", "undo"])
        h = S.render_confirm("Confirm", "<h2>x</h2>", "/x", {}, "Go", "/", does="a", keeps="b", risk="c", undo="d")
        self.assertLess(h.index("What stays as it is:"), h.index("What can't be undone:"))
        self.assertLess(h.index("What can't be undone:"), h.index("Undo:"))
        self.assertIn("p.dlg-risk>b{color:var(--bad)}", S.CSS)


class ServedViewerRotate(ST.D.HttpBase):
    def test_rotate_confirm_is_red_and_posts_the_same_fields(self):
        self.start()
        self.addCleanup(lambda: setattr(S, "PAGE_AUTH_FN", lambda: None))
        h = ST.Page.html(self)
        c, _, hd = self.req("POST", "/settings/password", h, {"code": self.svc.setup_code(), "new": ST.PW,
                                                              "again": ST.PW})
        h = dict(h, Cookie=hd["Set-Cookie"].split(";")[0])
        self.svc.create_viewer_token()
        c, body, _ = self.req("POST", S.VIEWER_POST, h, {"action": "token-rotate"})
        body = body.decode()
        self.assertEqual(c, 200)
        self.assertIn("dlg dlg-warn", body)                                 # 1.0.6 H1: amber
        self.assertIn("name='action' value='token-rotate'", body)


class Login(ST.D.HttpBase):
    """4.23, 1.F21, 5.2, 4.F21"""

    def start_pw(self):
        self.start()
        self.addCleanup(lambda: setattr(S, "PAGE_AUTH_FN", lambda: None))
        h = ST.Page.html(self)
        c, _, hd = self.req("POST", "/settings/password", h, {"code": self.svc.setup_code(), "new": ST.PW,
                                                              "again": ST.PW})
        self.assertEqual(c, 303)
        return h, dict(h, Cookie=hd["Set-Cookie"].split(";")[0])

    def test_sessions_section_and_changed_password_flash(self):
        h0, h = self.start_pw()
        body = self.req("GET", "/settings?tab=login", h)[1].decode()
        self.assertIn("<h2>Sessions</h2>", body)
        self.assertIn(">Log out everywhere…</button>", body)
        sess = body[body.index("<section id=sessions>"):]
        self.assertIn("action='/logout'", sess[:sess.index("</section>")])
        pw = body[body.index("<h2>Password</h2>"):body.index("<section id=sessions>")]
        self.assertNotIn("action='/logout'", pw)                           # not under Forgot it? any more
        self.assertIn("<summary>Forgot it?</summary>", pw)
        c, _, hd = self.req("POST", "/settings/password", h, {"current": ST.PW, "new": ST.PW + "x",
                                                              "again": ST.PW + "x"})
        self.assertEqual(c, 303)
        loc = hd["Location"]
        h2 = dict(h0, Cookie=hd["Set-Cookie"].split(";")[0])
        page = self.req("GET", loc, h2)[1].decode()
        self.assertIn("Password changed. Every other browser is logged out.", page)
        self.assertNotIn("Every page now asks for it", page)

    def test_login_page_lost_password_steps_and_viewer_line(self):
        self.start_pw()
        body = self.req("GET", "/login?r=1", {"Accept": "text/html"})[1].decode()
        lost = body[body.index("Lost your password?"):]
        self.assertIn("<ol class=help>", lost)
        self.assertIn('Delete only the "page" entry', text(lost))
        self.assertIn("Keep the commas valid", lost)
        self.assertIn("Docker → Optimizearr → Logs", lost)
        self.assertIn("docker logs optimizearr", lost)
        self.assertIn(S.VIEWER_LOST_WORDS, _html.unescape(lost))
        self.assertNotIn(self.svc.state_dir, lost)          # a path outside /config isn't shown before login


class SharedHelper(unittest.TestCase):
    """5.2 / 5.3: the Unraid and Compose words from one helper"""

    def test_unraid_path_from_the_container_path(self):
        self.assertEqual(S.host_config_path("/config/state/setup-code.txt"),
                         "/mnt/user/appdata/optimizearr/state/setup-code.txt")
        self.assertEqual(S.host_config_path("/config"), "/mnt/user/appdata/optimizearr")
        self.assertIsNone(S.host_config_path("/data/state/x"))
        self.assertIsNone(S.host_config_path("/configs/x"))
        t = text("".join(S.setup_code_where("/config/state/setup-code.txt")))
        self.assertIn("On Unraid: Docker → Optimizearr → Logs, or the file "
                      "/mnt/user/appdata/optimizearr/state/setup-code.txt.", t)
        self.assertIn("With Docker Compose: docker logs optimizearr, or the file "
                      "./optimizearr-config/state/setup-code.txt.", t)

    def test_lost_password_steps(self):
        t = text(S.lost_password_html("/config/state/setup-code.txt", "/config/secrets.json"))
        self.assertIn("Open /mnt/user/appdata/optimizearr/secrets.json on Unraid", t)
        self.assertIn('Delete only the "page" entry', t)
        self.assertIn("Keep the commas valid", t)
        self.assertIn("Your saved keys stay", t)
        self.assertIn("enter the new setup code with a new password", t)
        self.assertIn(S.VIEWER_LOST_WORDS, t)
        self.assertNotIn(S.VIEWER_LOST_WORDS, text(S.lost_password_html("/config/state/s", viewer_line=False)))

    def test_used_on_every_page_that_says_it(self):
        w = S._wiz_welcome({"auth": False, "setup_code_path": "/config/state/setup-code.txt"})
        self.assertIn("/mnt/user/appdata/optimizearr/state/setup-code.txt", w)
        self.assertIn("docker logs optimizearr", w)
        s = S.render_settings([], None, tab="login", setup_path="/config/state/setup-code.txt")
        self.assertIn("/mnt/user/appdata/optimizearr/state/setup-code.txt", s)
        s = S.render_settings([], "password", tab="login",
                              view={"setup_code_path": "/config/state/setup-code.txt",
                                    "secrets_path": "/config/secrets.json"})
        self.assertIn("/mnt/user/appdata/optimizearr/secrets.json", s)

    def test_about_shows_the_unraid_folder_on_a_local_connection(self):
        st = {"versions": {}, "connection": "local"}
        info = {"config": "/config/instances.json", "state": "/config/state", "auth": "password",
                "setup_code": "/config/state/setup-code.txt", "secrets": "/config/secrets.json"}
        t = text(S.render_about(st, info))
        self.assertIn("/config/instances.json (on Unraid: /mnt/user/appdata/optimizearr/instances.json by default)", t)
        self.assertIn("/config/state (on Unraid: /mnt/user/appdata/optimizearr/state by default)", t)
        self.assertIn("Lost the page password?", t)
        t = text(S.render_about(dict(st, connection="static"), info))
        self.assertNotIn("on Unraid: /mnt/user/appdata/optimizearr/instances.json", t)


class AboutLostLogin(unittest.TestCase):
    """About's Lost the page password? fold follows the login the page has"""

    INFO = {"config": "/config/instances.json", "state": "/config/state",
            "setup_code": "/config/state/setup-code.txt", "secrets": "/config/secrets.json"}

    def about(self, auth):
        return text(S.render_about({"versions": {}, "connection": "local"}, dict(self.INFO, auth=auth)))

    def test_password_gets_the_secrets_steps(self):
        t = self.about("password")
        self.assertIn("Lost the page password?", t)
        self.assertIn('Delete only the "page" entry', t)

    def test_token_gets_the_container_variable(self):
        t = self.about("token")
        self.assertIn("Lost the page password?", t)
        self.assertIn("It's the OPTIMIZEARR_TOKEN variable set on the container", t)
        self.assertNotIn('"page" entry', t)
        self.assertNotIn("secrets.json", t.split("Lost the page password?", 1)[1].split("Support bundle", 1)[0])

    def test_no_login_gets_no_fold(self):
        for auth in (None, ""):
            t = self.about(auth)
            self.assertNotIn("Lost the page password?", t)
            self.assertNotIn('"page" entry', t)

    def test_the_handler_passes_the_login_kind(self):
        self.assertIn('"auth": svc.auth_kind()}', SRC)
        self.assertNotIn("LOST_PASSWORD_WORDS", SRC)


class TasksConfigFolder(unittest.TestCase):
    """5.3: Tasks names the Unraid host folder for /config on a local connection"""

    def st(self, conn):
        return {"jobs": {}, "now": "2026-12-14T00:00:00", "connection": conn}

    def test_local_says_the_folder(self):
        t = text(S.render_tasks(self.st("local")))
        self.assertIn("on Unraid /config is /mnt/user/appdata/optimizearr by default", t)

    def test_other_connections_dont(self):
        for conn in ("static", "api", None):
            self.assertNotIn("/mnt/user/appdata/optimizearr", S.render_tasks(self.st(conn)))


class VariantsLeft(unittest.TestCase):
    def test_lossless_only_names_no_tick_box(self):
        cfg = {"instances": {"radarr": {"app": "radarr", "mode": "tiered", "ladder": "radarr",
                                        "features": {"variants": ["Lossless"]}}}, "ladders": {"radarr": {}}}
        w = " ".join(S.variants_left_words({"mode_radarr": "protect"}, cfg))
        self.assertIn("(Lossless)", w)
        self.assertNotIn("tick box", w)
        self.assertIn("The setting stays saved", w)


class ViewerHelp(unittest.TestCase):
    """7.10"""

    def test_leads_with_uses_and_folds_the_details(self):
        h = S.render_viewer({}, "password")
        head, _, fold = h.partition("<details")
        self.assertIn("someone in your home", head)
        self.assertIn("Homepage or Uptime Kuma", head)
        self.assertNotIn("Authorization", head)
        self.assertNotIn("403", head)
        self.assertIn("Authorization: Bearer", fold)
        self.assertIn("X-Optimizearr-Token", fold)
        self.assertIn("target=_blank rel=noopener>Viewer login in the docs ↗</a>", fold)

    def test_token_page_links_the_docs_and_names_both_headers(self):
        h = S.render_viewer_token("t0k")
        self.assertIn(f"<a href='{S.VIEWER_DOCS_URL}' target=_blank rel=noopener>", h)
        self.assertNotIn("See docs/integrations.md", h)
        self.assertIn("Authorization: Bearer &lt;token&gt;</code> or <code>X-Optimizearr-Token: &lt;token&gt;", h)
        self.assertIn("Authorization: Bearer &lt;token&gt;</code> or <code>X-Optimizearr-Token: &lt;token&gt;",
                      S.render_viewer({}, "password"))

    def test_one_sentence_for_what_a_viewer_reads(self):
        for h in (S.render_viewer_token("t0k"), S.viewer_confirm("token-create", {})[0],
                  S.render_viewer({}, "password")):
            self.assertNotIn("every page and the status", h)
            self.assertNotIn("(never Settings)", h)
            self.assertNotIn("reads every page, ", h)
        self.assertIn("every page except Settings", S.render_viewer_token("t0k"))


class BigDemo(unittest.TestCase):
    """the demo's four Read only libraries aren't suggested away (4.21); Turn delete on… lists its Recycle Bins
    (4.19)"""

    @classmethod
    def setUpClass(cls):
        from _bigdemo import big_demo
        cls.demo = big_demo()

    @classmethod
    def tearDownClass(cls):
        cls.demo.close()

    def get(self, path, data=None):
        from _bigdemo import get
        return get(self.demo.port, path, data)

    def test_step3_keeps_read_only_libraries(self):
        st, page = self.get("/wizard?step=3")
        self.assertEqual(st, 200)
        for n in M.BIG_READ_ONLY:
            row = re.search(r"<b><bdi class=libn>%s</bdi></b>.*?</tr>" % re.escape(n), page, re.S)
            self.assertTrue(row, n)
            self.assertNotIn("Suggested", row.group(0), n)
        # a re-run: every library is saved, so nothing is suggested and step 3 says so
        self.assertNotIn("Use the suggestions and go on (", page)
        self.assertNotIn("<span class='pill p-ok'>Suggested</span>", page)
        self.assertIn(S._e(S.WIZ_TASTE_PLAIN), page)                    # Round 26 J9
        self.assertNotIn("Take the Suggested picks", page)

    def test_tasks_names_the_unraid_config_folder(self):
        st, page = self.get("/system/tasks")
        self.assertEqual(st, 200)
        self.assertIn("on Unraid <code>/config</code> is <code>/mnt/user/appdata/optimizearr</code> by default",
                      page)

    def test_turn_delete_on_lists_recycle_bins(self):
        st, page = self.get("/settings/config", {"section": "ls_delete", "enabled": "on"})
        self.assertEqual(st, 200)
        self.assertIn("What can't be undone:", page)
        self.assertIn("<li><b>radarr</b>: Recycle Bin set: deleted files go there first</li>", page)


if __name__ == "__main__":
    unittest.main()
