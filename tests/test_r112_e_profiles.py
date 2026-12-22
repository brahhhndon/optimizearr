"""1.1.2 batch E (R08-1, F1-01, R08-3, R20-13): Profiles. Staging one field of a profile keeps the profile's other
managed settings (the form's blank fields are left as they are, in the staged config too); a Stage lands back on that
library with words naming the change; the page shows one library at a time; a read older than the last Apply opens no
card and says so once. Offline: the test config (made-up names).
Run: python3 -m unittest tests.test_r112_e_profiles -v"""
import json
import os
import re
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.dirname(HERE))
import _testenv  # noqa: E402,F401  each test starts clean (tests/_testenv.py)
import service as S  # noqa: E402
import test_changes as CH  # noqa: E402

HTML = {"Accept": "text/html"}


def pending_inst(svc):
    with open(os.path.join(svc.pending_dir, "instances.json")) as fh:
        return json.load(fh)["instances"]


def set_live(svc, inst, **sections):
    """put profile entries in the live config (as the owner's config would have them) and reload it"""
    with open(svc.config_path) as fh:
        cfg = json.load(fh)
    cfg["instances"][inst].update(sections)
    with open(svc.config_path, "w") as fh:
        json.dump(cfg, fh)
    svc.reload_if_changed()


class KeepOtherFields(CH.Base):
    """R08-1: staging one field drops none of the entry's others"""

    def test_quality_upgrades_off_keeps_cutoff_and_qualities(self):
        set_live(self.svc, "radarr", quality_profiles={"1080p": {"cutoff": "Bluray-1080p", "upgrade_allowed": True,
                                                                  "qualities": ["Bluray-1080p", "WEBDL-1080p"]}})
        e = S.profile_form_edit({"section": "quality", "instance": "radarr", "profile": "1080p",
                                 "upgrade_allowed": "off"})
        self.assertEqual(e["value"], {"upgrade_allowed": False})          # the form names only what it set
        base = self.svc.profile_entry_staged("radarr", "quality_profiles", "1080p")
        self.svc.stage(S.profile_stage_merge(e, base))
        got = pending_inst(self.svc)["radarr"]["quality_profiles"]["1080p"]
        self.assertEqual(got, {"cutoff": "Bluray-1080p", "upgrade_allowed": False,
                               "qualities": ["Bluray-1080p", "WEBDL-1080p"]})
        # Changes names the whole entry, not only the field
        words = [S.describe_edit(x) for x in self.svc.pending_edits()]
        self.assertTrue(any("Bluray-1080p" in w and "false" in w for w in words), words)
        self.assertEqual(S.profile_stage_words(e, base), "Staged: radarr · 1080p · Upgrades yes → no")

    def test_a_second_stage_keeps_the_first(self):
        # nothing in the live config: the first Stage sets the cutoff, the second only Upgrades; both stay staged
        for f in ({"cutoff": "Bluray-1080p"}, {"upgrade_allowed": "off"}):
            e = S.profile_form_edit(dict({"section": "quality", "instance": "radarr", "profile": "1080p"}, **f))
            self.svc.stage(S.profile_stage_merge(
                e, self.svc.profile_entry_staged("radarr", "quality_profiles", "1080p")))
        self.assertEqual(pending_inst(self.svc)["radarr"]["quality_profiles"]["1080p"],
                         {"cutoff": "Bluray-1080p", "upgrade_allowed": False})
        self.assertEqual(sum(1 for x in self.svc.pending_edits() if x.get("kind") == "profile"), 1)

    def test_delay_one_field_keeps_the_rest(self):
        set_live(self.svc, "radarr", delay_profiles=[{"tags": [], "preferred_protocol": "usenet",
                                                      "usenet_delay": 30, "torrent_delay": 120}])
        e = S.profile_form_edit({"section": "delay", "instance": "radarr", "tags": "", "torrent_delay": "60"})
        self.svc.stage(S.profile_stage_merge(e, self.svc.profile_entry_staged("radarr", "delay_profiles", [])))
        self.assertEqual(pending_inst(self.svc)["radarr"]["delay_profiles"],
                         [{"tags": [], "preferred_protocol": "usenet", "usenet_delay": 30, "torrent_delay": 60}])

    def test_release_one_field_keeps_the_rest(self):
        set_live(self.svc, "sonarr", release_profiles=[{"name": "No upscales", "enabled": True,
                                                        "ignored": ["/upscaled/i"]}])
        e = S.profile_form_edit({"section": "release", "instance": "sonarr", "name": "No upscales",
                                 "enabled": "off"})
        self.svc.stage(S.profile_stage_merge(
            e, self.svc.profile_entry_staged("sonarr", "release_profiles", "No upscales")))
        self.assertEqual(pending_inst(self.svc)["sonarr"]["release_profiles"],
                         [{"name": "No upscales", "enabled": False, "ignored": ["/upscaled/i"]}])

    def test_materialize_merges_and_stop_managing_still_removes(self):
        ic = {"quality_profiles": {"1080p": {"cutoff": "Bluray-1080p", "upgrade_allowed": True}}}
        S.materialize_profile(ic, {"section": "quality_profiles", "match": "1080p",
                                   "value": {"upgrade_allowed": False}})
        self.assertEqual(ic["quality_profiles"]["1080p"], {"cutoff": "Bluray-1080p", "upgrade_allowed": False})
        S.materialize_profile(ic, {"section": "quality_profiles", "match": "1080p", "value": None})
        self.assertNotIn("quality_profiles", ic)


class Pages(CH.Base):
    def setUp(self):
        super().setUp()
        self.srv = S.make_server(self.svc, 0, "127.0.0.1")
        self.port = self.srv.server_address[1]
        _testenv.serve(self.srv)

    def tearDown(self):
        self.srv.shutdown()
        self.srv.server_close()
        super().tearDown()

    req = CH.Pages.req
    origin = CH.Pages.origin

    def post(self, path, body):
        return self.req("POST", path, body, dict(self.origin, **HTML))

    def test_stage_lands_on_the_library_and_names_the_change(self):
        set_live(self.svc, "radarr", quality_profiles={"1080p": {"cutoff": "Bluray-1080p", "upgrade_allowed": True}})
        code, _, r = self.post("/changes/profile", {"section": "quality", "instance": "radarr", "profile": "1080p",
                                                    "upgrade_allowed": "off", "cutoff": "", "qualities": ""})
        self.assertEqual(code, 303)
        loc = r.getheader("Location")
        self.assertTrue(loc.startswith("/profiles?lib=radarr&at=cmp&msg="), loc)      # R2-D: said in the card
        self.assertTrue(loc.endswith("#lib-radarr-cmp"), loc)
        self.assertEqual(pending_inst(self.svc)["radarr"]["quality_profiles"]["1080p"],
                         {"cutoff": "Bluray-1080p", "upgrade_allowed": False})
        h = self.req("GET", loc.split("#")[0])[1].decode()
        self.assertIn("Staged: radarr · 1080p · Upgrades yes → no", h)
        # R2-D (S02-R2-02): the result sits right under the comparison's heading, where the press lands
        self.assertLess(h.index("id='lib-radarr-cmp'"), h.index("Staged: radarr · 1080p"))


class OneLibrary(unittest.TestCase):
    """F1-01, F6-8, R20-13: one library's card, the others one line each; the read state said once"""
    LIBS = [{"instance": "a", "app": "radarr", "mode": "tiered", "live": None},
            {"instance": "b", "app": "sonarr", "mode": "tiered", "live": None},
            {"instance": "c", "app": "radarr", "mode": "protect", "protected": True, "live": None}]

    def test_one_card_and_the_others_as_lines(self):
        h = S.render_profiles({"libraries": self.LIBS, "lib": "b"})
        self.assertIn("<section id='lib-b' class=fold>", h)
        self.assertNotIn("id='lib-a'", h)
        self.assertIn("<a class=chip href='/profiles?lib=a#lib-a'>", h)
        self.assertIn("<a class='chip on' href='/profiles?lib=b#lib-b' aria-current=page>", h)
        others = h[h.index("<section class=pfothers>"):]
        self.assertIn("<a href='/profiles?lib=a'>a</a>", others)
        self.assertIn("<a href='/profiles?lib=c'>c</a>", others)
        # links from the card to the same library elsewhere
        self.assertIn("href='/ladder?lib=b'", h)
        # a name not in the list falls back to a real one, never an error
        self.assertIn("id='lib-a'", S.render_profiles({"libraries": self.LIBS, "lib": "<nope>"}))

    def test_unread_libraries_are_named_first(self):
        w = S.profiles_unread_line(self.LIBS)
        self.assertIn("a", w)
        self.assertIn("b", w)
        self.assertNotIn(">c<", w)                                       # protected: not read on purpose
        self.assertIn("Check again", w)
        self.assertEqual(S.profiles_unread_line([dict(self.LIBS[0], live={"quality": []})]), "")

    def test_read_before_the_last_apply_is_one_line(self):
        w = S.profiles_stale_line("2026-12-20T10:00:00+00:00", "2026-12-20T11:00:00+00:00",
                                  {"at": "2026-12-20T12:00:00+00:00", "nothing": True})
        self.assertIn("before the last Apply", w)
        self.assertIn("found them matching", w)
        self.assertIn("action='/jobs/run'", w)                           # the toolbar's own read-only Check again
        self.assertEqual(w.count("<p"), 1)


class LinksIntoProfilesPickTheLibrary(unittest.TestCase):
    """review of batch E: Profiles draws one library a page, so a link from another page to one library's card names
    it with ?lib= (an anchor alone would land on another library, with no such card on the page)"""

    def test_title_tail_links_name_the_library(self):
        for st in ({"key": "unreachable", "needs": False}, {"key": "ok", "needs": False, "hint": "x"}):
            got = S.title_state_tail(st, "radarr4k")
            self.assertIn("/profiles?lib=radarr4k#lib-radarr4k", got)

    def test_no_bare_profiles_anchor_links(self):
        src = "".join(open(os.path.join(os.path.dirname(HERE), "service_parts", f)).read()
                      for f in sorted(os.listdir(os.path.join(os.path.dirname(HERE), "service_parts")))
                      if f.endswith(".py"))
        self.assertNotIn("'/profiles#lib-", src)
        self.assertNotIn('"/profiles" + (f"#lib-', src)


if __name__ == "__main__":
    unittest.main()
