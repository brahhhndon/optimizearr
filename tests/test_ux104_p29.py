"""1.0.4 UX, package P29: Settings → Libraries.

5.12 a Read only row's profile pick says it waits for Managed; 5.13 the address found, as text, the override folded;
5.14 what saves at once said once, and a line per library after Save; 5.15 per-title copies under their profile,
a warning for a copy in use that would go unscored, the Lossless copy named; 5.16 the language guards box's own line;
6.21 "formats scored"; 6.F9 a library the Apps check hasn't read; 7.8 / 7.8+ext "What do these types do?" in two
lines per type, no raw scores, the docs linked; 7.9 "Managed (1080p only, not for 4K)"; 2.11 / 2.F10 Suggested is a
neutral pill and not shown on a library saved Read only; Setup's private-trackers answers of the same weight; 3.F30
Find libraries says what can be added and lists the other apps apart, with links.
Offline: render functions, a page server on 127.0.0.1 with a temp config, and the big demo; made-up names only."""
import copy
import html as _html
import os
import re
import sys
import unittest
import urllib.parse

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.dirname(HERE))
sys.path.insert(0, os.path.join(os.path.dirname(HERE), "docs", "screenshots"))
import _testenv  # noqa: E402,F401  each test starts clean (tests/_testenv.py)
import service as S  # noqa: E402
import test_settings_config as SCF  # noqa: E402
from _bigdemo import big_demo, get, text  # noqa: E402

DEMO = None


def words(h):
    return re.sub(r"\s+", " ", _html.unescape(re.sub(r"<[^>]+>", " ", h))).strip()


def view(**kw):
    """a Settings → Libraries view with two made-up libraries, a discovery connection"""
    modes = {
        "films": {"mode": "tiered", "ladder": "standard", "app": "radarr", "pack": None, "kind": "tiered",
                  "offered": S.kinds_offered("films", {"app": "radarr", "mode": "tiered"}), "anime": False,
                  "score_profiles": ["HD"], "language_guards": True, "variants": ["Keep", "Lossless"],
                  "features_ok": True},
        "films-4k": {"mode": "protect", "ladder": None, "app": "radarr", "pack": None, "kind": "protect",
                     "is_4k": True, "offered": S.kinds_offered("films-4k", {"app": "radarr", "mode": "protect"}),
                     "anime": False, "score_profiles": ["UHD"], "language_guards": True, "variants": [],
                     "features_ok": True},
    }
    v = {"instances": {"films": "", "films-4k": "http://box:7879"}, "modes": modes, "ladders": ["standard", "tv"],
         "static": False,
         "live_profiles": {"films": [{"name": "HD", "scored": 54}, {"name": "Any", "scored": 0},
                                     {"name": "HD · Keep", "scored": 0}, {"name": "HD · Lossless", "scored": 1}]},
         "found_urls": {"films": "http://box:7878"}}
    v.update(kw)
    return v


def row(html, n):
    m = re.search(r"<tr[^>]*\bid='lib-%s'[^>]*>.*?</tr>" % re.escape(n), html, re.S)
    assert m, n
    return m.group(0)


class Rows(unittest.TestCase):
    def setUp(self):
        self.html = S.render_config_tab("libraries", view(), True)

    def test_5_12_read_only_row_says_its_pick_waits_for_managed(self):
        ro = row(self.html, "films-4k")
        # C24 (1.0.8): the pick as plain words (no grayed tick boxes), why it waits said once over the table
        self.assertIn("<div class=roprof>UHD", ro)
        self.assertNotIn("Used only if you make this library Managed", ro)
        self.assertEqual(self.html.count("rows: the profiles listed are scored only once the library is Managed"), 1)
        self.assertNotIn("type=checkbox name='spk~films-4k", ro)
        # the field still goes with the form (a grayed field that didn't would empty the saved names)
        self.assertIn("<input type=hidden name='sp_films-4k' value='UHD'>", ro)
        cell = next((c.split("</td>", 1)[0] for c in ro.split("<td>") if "name='sp_films-4k'" in c), None)
        self.assertIsNotNone(cell, "the cell that holds the hidden field was not found")     # not a fixed cell number
        self.assertNotIn("disabled", cell)
        # a Read only row staged to Managed: the pick counts now, with its boxes or field
        v = view()
        v["modes"]["films-4k"]["staged"] = ("addon", None, "uhd")
        h = S.render_config_tab("libraries", v, True)
        self.assertNotIn("class=roprof", row(h, "films-4k"))
        self.assertNotIn("scored only once the library is Managed", h)

    def test_c24_read_only_ticked_profiles_go_as_hidden_fields(self):
        # with the Apps check read, a Read only row sends the same names the tick boxes would have
        v = view()
        v["live_profiles"]["films-4k"] = [{"name": "UHD", "scored": 3}, {"name": "Any", "scored": 0}]
        ro = row(S.render_config_tab("libraries", v, True), "films-4k")
        self.assertIn("<input type=hidden name='spshown~films-4k' value=1>", ro)
        self.assertIn("<input type=hidden name='spk~films-4k~0' value='UHD'>", ro)
        self.assertNotIn("value='Any'", ro)
        self.assertIn("UHD <span class=mut>· 2 profiles found</span>", ro)

    def test_c24_4k_rows_gray_lines_said_once(self):
        h = self.html
        self.assertNotIn(S.WIZ_4K_NO_MANAGED, row(h, "films-4k"))
        self.assertIn("<b>films-4k</b>: " + S._e(S.WIZ_4K_NO_MANAGED), h)
        self.assertEqual(h.count(S._e(S.WIZ_4K_NO_MANAGED)), 1)

    def test_5_13_found_address_as_text_override_folded(self):
        r = row(self.html, "films")
        # the fleet report's address for the library (the base its API was read at), dated to the check
        # 1.0.6 M33: "at the last Apps check" is said once over the table, on hover here
        self.assertIn("Found: <code title='the address it answered at, at the last Apps check'>http://box:7878</code>", r)
        # live re-check system-17: one closed line, the found address on hover and inside
        self.assertIn("<details class=hfold><summary title='Found: http://box:7878'>Found · use a different address"
                      "</summary><div class=fhelp>Found: <code", r)
        self.assertIn("</code></div><input name='url_films'", r)
        # an override set: said, and the fold open
        r4 = row(self.html, "films-4k")
        self.assertIn("Uses: <code>http://box:7879</code>", r4)
        self.assertIn("<details class=hfold open><summary>Use a different address", r4)
        self.assertIn("<th>Address</th>", self.html)
        # not read yet: said, with Apps linked
        r = row(S.render_config_tab("libraries", view(found_urls={}), True), "films")
        self.assertIn("Not read yet: see <a href='/apps'>Apps</a>", r)
        # a static connection: the address field itself, nothing folded
        r = row(S.render_config_tab("libraries", view(static=True), True), "films")
        self.assertNotIn("Use a different address", r)
        self.assertIn("<input name='url_films'", r)

    def test_5_14_save_rules_said_once(self):
        self.assertEqual(self.html.count("Read only is saved at once"), 1)
        self.assertIn(S.LIBRARIES_SAVE_WORDS.split(":")[0], self.html)
        self.assertNotIn("Read only is saved at once", S.SETTINGS_TAB_LEAD["libraries"])

    def test_5_14_saved_words_per_library(self):
        before = {"instances": {"films": {"mode": "tiered", "score_profiles": ["HD"], "url": ""},
                                "shows": {"mode": "tiered", "features": {"variants": ["Keep"]}},
                                "same": {"mode": "protect"}}}
        after = copy.deepcopy(before)
        after["instances"]["films"].update(score_profiles=["HD", "Any"], features={"language_guards": False},
                                           discovery_url="http://box:7000")
        after["instances"]["shows"]["features"]["variants"] = []
        got = S.libraries_saved_words(before, after)
        self.assertEqual(got, ["films: profiles to score: HD, Any, language guards off, address: http://box:7000",
                               "shows: per-title copies: none"])
        after["instances"]["same"]["mode"] = "tiered"
        self.assertIn("same: now Managed", S.libraries_saved_words(before, after))
        self.assertEqual(S.libraries_saved_words(before, before), [])

    def test_5_15_copies_under_their_profile(self):
        r = row(self.html, "films")
        hd, keep, ll, any_ = (r.index(f"value='{x}'") for x in ("HD", "HD · Keep", "HD · Lossless", "Any"))
        self.assertLess(hd, keep)
        self.assertLess(keep, any_)
        self.assertLess(ll, any_)
        self.assertIn("HD · Keep</label> <span class=mut>copy made for Keep</span>", r)
        self.assertIn("copy made for Lossless", r)
        # the field names keep the order the Apps check listed them in (the save reads them by index)
        self.assertIn("name='spk~films~2' value='HD · Keep'", r)
        self.assertIn("name='spk~films~1' value='Any'", r)
        # Keep is in use, unscored and unticked, but its base HD is ticked: the plan scores it with HD (1.1.0, the
        # owner's 2026-12-19 answer), so no warning; Lossless has scores: no warning
        self.assertNotIn("HD · Keep is in use", r)
        self.assertNotIn("HD · Lossless is in use", r)
        # the copy ticked too: no warning
        v = view()
        v["modes"]["films"]["score_profiles"] = ["HD", "HD · Keep"]
        self.assertNotIn("is in use", S.render_config_tab("libraries", v, True))
        # the base carries scores but isn't ticked: its unscored copy is left out of the plan, and the row says so
        v = view()
        v["modes"]["films"]["score_profiles"] = ["Any"]
        self.assertIn("HD · Keep is in use (per-title copies: Keep) but has no format scores yet",
                      row(S.render_config_tab("libraries", v, True), "films"))
        # the Lossless copy is named on the row (it has no tick box here)
        self.assertIn("Lossless copy: on (set in the setup wizard", r)

    def test_5_15_round_trip_unchanged(self):
        cfg = {"connection": {"method": "local"}, "ladders": {"standard": {}},
               "instances": {"films": {"app": "radarr", "mode": "tiered", "ladder": "standard",
                                       "score_profiles": ["HD"]}}}
        names = dict(re.findall(r"name='(spk~films~\d+)' value='([^']*)'", self.html))
        f = {"section": "general", "tab": "libraries", "spshown~films": "1"}
        f.update({k: _html.unescape(v) for k, v in names.items() if v in ("HD", "HD · Keep")})
        m, _w = S.config_mutation(f, cfg)
        work = copy.deepcopy(cfg)
        m(work)
        self.assertEqual(work["instances"]["films"]["score_profiles"], ["HD", "HD · Keep"])

    def test_5_16_language_guards_hint_under_the_box(self):
        r = row(self.html, "films")
        # 1.0.6 M33: on hover here, and said once in the legend over the table
        self.assertIn("<label class=nw title='" + S._e(S.LG_HINT) + "'><input type=checkbox class=sw name='lg~films'", r)
        self.assertEqual(self.html.count("Language guards</a></b>: " + S._e(S.LG_HINT)), 1)

    def test_6_21_formats_scored(self):
        r = row(self.html, "films")
        self.assertIn("HD <span class=mut>(54 formats scored)</span>", r)
        self.assertIn("(1 format scored)", r)
        self.assertNotIn("(54 scored)", r)

    def test_6_F9_library_not_read_says_so_with_a_wider_field(self):
        r = row(self.html, "films-4k")
        # films-4k is Read only: 1.0.6 M33 keeps what is saved in a hidden field and shows no box it can't use
        self.assertIn("Not read yet: see <a href='/apps'>Apps</a>.", r)
        self.assertIn("<input type=hidden name='sp_films-4k'", r)
        self.assertNotIn("name='sp_films-4k' size=34", r)


class Types(unittest.TestCase):
    def test_7_8_two_lines_per_type_no_raw_scores(self):
        h = S.MODE_HELP
        for k in S.LIB_KINDS:
            dl = h.split(f"<dt>{_html.escape(S.KIND_WORDS[k])}</dt>", 1)[1].split("<dt>", 1)[0].split("</dl>")[0]
            self.assertEqual(dl.count("<i>Pick this for</i>"), 1, k)
            self.assertEqual(dl.count("<i>What it changes:</i>"), 1, k)
        for raw in ("-10000", "-2000", "10000"):
            self.assertNotIn(raw, h)
        self.assertIn("refused", h)
        self.assertIn("ranked lower", h)
        self.assertNotIn("A short ladder of a library", h)
        self.assertIn("href='" + S.REPO_URL + "/blob/main/docs/tiers.md#4k-and-anime-packs-opt-in' target=_blank "
                      "rel=noopener>4K and anime packs ↗</a>", h)
        # the wizard's step 3 lists the pick lines above: there only the "What it changes" lines
        self.assertNotIn("Pick this for", S.kinds_help(pick=False))
        self.assertIn("What it changes", S.kinds_help(pick=False))

    def test_7_9_managed_grayed_on_4k_in_words(self):
        m = view()["modes"]["films-4k"]
        h = S.libraries_mode_select("films-4k", m, ["standard"])
        self.assertIn("disabled>Managed (1080p only, not for 4K)</option>", h)
        self.assertNotIn("grayed", h)
        self.assertIn(S.WIZ_4K_NO_MANAGED, words(h))                # the one-line reason

    def test_2_11_and_2_F10_suggested_neutral_and_not_on_saved_read_only(self):
        m = view()["modes"]["films-4k"]
        self.assertNotIn("Suggested", S.libraries_mode_select("films-4k", m, ["standard"]))
        h = S.libraries_mode_select("films-4k", dict(m, seeded=True), ["standard"])
        self.assertIn("<span class='pill p-mut'>Suggested</span> Managed (4K)", h)
        self.assertNotIn("p-ok", h)
        lang = dict(m, mode="addon", kind="addon")                    # a 4K library on Language guards only
        self.assertIn("<span class='pill p-mut'>Suggested</span>", S.libraries_mode_select("films-4k", lang,
                                                                                         ["standard"]))

    def test_2_11_private_trackers_answers_same_weight(self):
        h = S.setup_action("private trackers", {})
        self.assertIn("<a class=btn href=", h)
        self.assertNotIn("btn pri", h)
        self.assertIn("<button>No private trackers</button>", h)


class FindLibraries(unittest.TestCase):
    FOUND = {"at": "2026-12-14T10:00:00", "found": [
        {"name": "films", "app": "radarr", "configured": True, "answering": True, "address": "http://box:7878"},
        {"name": "films-new", "app": "radarr", "configured": False, "answering": True, "address": "http://box:7890"},
        {"name": "music", "app": "lidarr", "answering": True, "address": "http://box:8686"},
        {"name": "indexers", "app": "prowlarr", "answering": True, "address": "http://box:9696"}]}

    def test_3_F30_says_what_can_be_added_and_links_the_others(self):
        h = S.render_find_libraries({"found": self.FOUND, "modes": {"films": {}}})
        self.assertIn("Only a Radarr or Sonarr can be added as a library", h)
        self.assertIn("Other apps found <span class=mut>(not libraries: can't be added here)</span>", h.replace(
            "&#x27;", "'"))
        lid = h.split("<b>music</b>", 1)[1].split("</li>", 1)[0]
        self.assertIn("<a href='/apps'>Apps</a>", lid)
        prow = h.split("<b>indexers</b>", 1)[1].split("</li>", 1)[0]
        self.assertIn("<a href='/indexers'>Indexers</a>", prow)
        self.assertIn("<a href='/settings?tab=integrations&amp;open=prowlarr#int-prowlarr'>Settings → Integrations</a>",
                      prow)
        # before a search, the lead says it too
        self.assertIn("Only a Radarr or Sonarr can be added", S.render_find_libraries({"modes": {}}))


class SavedMessage(SCF.Base):
    def test_5_14_save_says_what_changed_per_library(self):
        c = self.file()
        n = next(k for k, i in c["instances"].items() if isinstance(i, dict) and S.lg_settable(i))
        was = (c["instances"][n].get("features") or {}).get("language_guards") is not False
        form = {"section": "general", "tab": "libraries", f"lgshown~{n}": "1"}
        if not was:
            form[f"lg~{n}"] = "on"
        code, _, h = self.save(form)
        self.assertEqual(code, 303)
        q = urllib.parse.parse_qs(urllib.parse.urlsplit(h.get("Location") or "").query)
        msg = str(self.svc.flash.get((q.get("msg") or [""])[0], ""))
        self.assertIn(f"Saved: {n}: language guards {'off' if was else 'on'}", msg)

    def test_5_14_a_staged_pick_keeps_the_other_rows_words(self):
        """a save that stages one library's Managed pick and changes another's guards says both"""
        c = self.file()
        n = next(k for k, i in c["instances"].items() if isinstance(i, dict) and S.lg_settable(i))
        p = next(k for k, i in c["instances"].items() if isinstance(i, dict) and k != n and i.get("app") in
                 ("radarr", "sonarr") and not S.library_is_4k(k, i) and not S._wiz_anime(k))
        self.svc.save_config(lambda c_: S.set_library_mode(c_, p, "protect", None), "test")
        app = self.file()["instances"][p]["app"]
        was = (self.file()["instances"][n].get("features") or {}).get("language_guards") is not False
        form = {"section": "general", "tab": "libraries", f"lgshown~{n}": "1",
                f"mode_{p}": "tiered:standard" if app == "radarr" else "tiered:tv"}
        if not was:
            form[f"lg~{n}"] = "on"
        code, _, h = self.save(form)
        self.assertEqual(code, 303)
        q = urllib.parse.parse_qs(urllib.parse.urlsplit(h.get("Location") or "").query)
        msg = str(self.svc.flash.get((q.get("msg") or [""])[0], ""))
        self.assertIn("Staged on Changes: ", msg, h.get("Location"))
        self.assertIn(p, msg.split("Next:")[0])
        self.assertIn(f"Saved: {n}: language guards {'off' if was else 'on'}.", msg)
        self.assertEqual([e["instance"] for e in self.svc.pending_edits() if e["kind"] == "mode"], [p])


class BigDemo(unittest.TestCase):
    # built for this class only: while a demo serves, no other connection may be opened (SavedMessage's server)
    @classmethod
    def setUpClass(cls):
        global DEMO
        DEMO = big_demo()

    @classmethod
    def tearDownClass(cls):
        DEMO.close()

    def test_libraries_tab_on_the_big_demo(self):
        st, page = get(DEMO.port, "/settings?tab=libraries")
        self.assertEqual(st, 200)
        t = text(page)
        # 5.13: each library's found address, the override folded
        self.assertRegex(t, r"Found · use a different address Found: http://[0-9.]+:7878")
        # 5.15: the demo's Efficient copy sits under its profile with its words
        self.assertIn("1080p · Efficient copy made for Efficient", t)
        # 2.F10: the 4K libraries saved Read only carry no Suggested pill
        for n in ("radarr-4k", "sonarr-4k"):
            self.assertNotIn("Suggested", row(page, n))
            self.assertIn("class=roprof", row(page, n))                   # C24 (1.0.8): plain words
        self.assertNotIn("(grayed: 4K)", page)
        self.assertNotIn("p-ok'>Suggested", page)

    def test_find_libraries_on_the_big_demo(self):
        st, page = get(DEMO.port, "/settings?tab=libraries&find=1")
        self.assertEqual(st, 200)
        t = text(page)
        self.assertIn("1 library found, not added yet", t)
        self.assertIn("Other apps found (not libraries: can't be added here)", t)
        other = t.split("Other apps found (", 1)[1]
        self.assertIn("lidarr", other)
        self.assertIn("prowlarr", other)
        self.assertIn("radarr-concerts", t.split("Other apps found (", 1)[0])


if __name__ == "__main__":
    unittest.main()
