"""1.0.5: the Plex, Jellyfin and Emby cards on Settings → Integrations. What the card is for (the libraries check and the
date fix), How does it log in? (only the ways each server's client really signs in), the date fix's ✓/✗ checklist and
Libraries the date fix may change: every library the server listed at its last check, labeled with the Radarr/Sonarr
library that feeds it, the fed ones ticked while none is chosen, typed names in a fold. Save libraries… writes only
<server>.sections through the same config save; it never depends on Leaving Soon and never turns a writer on.
Offline. Run: python3 -m unittest discover -s tests -v"""
import copy, json, os, sys, tempfile, unittest
from types import SimpleNamespace
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.dirname(HERE))
import _testenv  # noqa: E402,F401  each test starts clean (tests/_testenv.py)
import arrtool as T  # noqa: E402
import service as S  # noqa: E402
import test_decisions as D  # noqa: E402

PLEX = {"url": "http://plex:32400", "token_env": "PLEX_TOKEN", "path_map": {"/media": "/data/media"}}
LIBS = {"plex": {"libs": [{"title": "Movies", "type": "movie", "key": "1", "feeds": ["radarr"]},
                          {"title": "TV Shows", "type": "show", "key": "2", "feeds": ["sonarr"]},
                          {"title": "Home Videos", "type": "movie", "key": "3", "feeds": []}],
                 "feeds_known": True}}
KEY_OK = {"env": "PLEX_TOKEN", "kind": "plex", "labels": ["Plex token"], "state": "saved",
          "saved": "2026-12-10T10:00:00", "test": {"ok": True, "at": "2026-12-10T10:00:00"}}


def card(cur, **kw):
    return S._integration_card(kw.pop("name", "plex"), cur, None, None, **kw)


def libs_part(h, name="plex"):
    return h[h.index(f"id='int-{name}-libs'"):]


class ReportKeepsRoots(unittest.TestCase):
    def test_plex_check_names_each_librarys_root_folders(self):
        arr = D.FakeRadarr([])
        rep, _ = T.plex_check(None, {"radarr": (arr, "radarr", "6")}, D.FakePlex([]), PLEX, [])
        self.assertEqual(rep["instances"]["radarr"]["roots"], ["/data/media/movies"])

    def _write(self, d, plex=None, media=None):
        if plex is not None:
            with open(os.path.join(d, "plex-check.json"), "w") as fh:
                json.dump(plex, fh)
        if media is not None:
            with open(os.path.join(d, T.MS_CHECK_REPORT), "w") as fh:
                json.dump(media, fh)

    def test_known_libraries_and_what_feeds_them(self):
        with tempfile.TemporaryDirectory() as d:
            self._write(d, plex={"sections": [
                {"key": "1", "title": "Movies", "type": "movie", "roots": ["/data/media/movies"]},
                {"key": "2", "title": "TV", "type": "show", "roots": ["/data/media"]},       # holds both
                {"key": "3", "title": "Music", "type": "artist", "roots": ["/data/music"]},  # not a movie/TV one
                {"key": "4", "title": "Home", "type": "movie", "roots": ["/home"]}],
                "instances": {"radarr": {"roots": ["/data/media/movies"]}, "sonarr": {"roots": ["/data/media/tv"]}}},
                media={"servers": {"jellyfin": {"error": "down"}, "emby": {
                    "sections": [{"key": "a1", "title": "Films", "type": "movie", "roots": ["/x"]}],
                    "instances": {"radarr": {"files": 1}}}}})
            got = S.media_known_libraries(d)
        self.assertEqual([x["title"] for x in got["plex"]["libs"]], ["Movies", "TV", "Home"])
        self.assertEqual([x["feeds"] for x in got["plex"]["libs"]], [["radarr"], ["radarr", "sonarr"], []])
        self.assertTrue(got["plex"]["feeds_known"])
        self.assertNotIn("jellyfin", got)                        # a server the check couldn't read: nothing offered
        self.assertFalse(got["emby"]["feeds_known"])             # a report from before the roots were kept
        self.assertEqual(S.media_known_libraries(None), {})


class CardParts(unittest.TestCase):
    def test_says_what_the_card_is_for(self):
        for name in ("plex", "jellyfin", "emby"):
            h = card({"url": "http://s:1"}, name=name)
            self.assertIn("What this card is for", h)
            self.assertIn("<b>Libraries check</b>", h)
            self.assertIn("sees the same files as Radarr and Sonarr", h)
            self.assertIn("jump to the top of Recently Added", h)
            self.assertIn("puts its original date added back", h)
        self.assertNotIn("What this card is for", card({"url": "http://q:1"}, name="qbit"))

    def test_fed_libraries_come_ticked_while_none_is_chosen(self):
        h = libs_part(card(dict(PLEX), libs=LIBS))
        self.assertIn("<h4>Libraries the date fix may change</h4>", h)
        self.assertIn("name='sections~0' value='Movies' checked>", h)
        self.assertIn("name='sections~1' value='TV Shows' checked>", h)
        self.assertIn("name='sections~2' value='Home Videos'>", h)
        self.assertIn("movies · fed by radarr", h)
        self.assertIn("movies · no Radarr or Sonarr folder in it", h)
        self.assertIn("ticked for you", h)
        self.assertIn("Press Save libraries… to keep them. Until then the date fix saves nothing.", h)
        self.assertIn("<input type=hidden name=part value=sections>", h)

    def test_chosen_libraries_follow_the_config_and_keep_their_spelling(self):
        cur = dict(PLEX, sections=["2", "Old library"])            # by id, and one Plex no longer lists
        h = libs_part(card(cur, libs=LIBS))
        self.assertIn("name='sections~0' value='Movies'>", h)       # not pre-ticked: a choice is saved
        self.assertIn("name='sections~1' value='2' checked>", h)    # its id stays its id
        self.assertIn(">Old library</textarea>", h)                 # typed names: in the fold, open
        self.assertIn("<details class='hmore flat mstyped' open>", h)
        self.assertNotIn("ticked for you", h)

    def test_no_folder_match_says_folders(self):
        libs = {"plex": {"libs": [dict(x, feeds=[]) for x in LIBS["plex"]["libs"]], "feeds_known": True}}
        h = libs_part(card(dict(PLEX), libs=libs))
        self.assertNotIn(" checked>", h)
        self.assertIn("check Folders above", h)

    def test_not_read_yet_says_how_to_load_them(self):
        h = libs_part(card(dict(PLEX)))
        self.assertIn("libraries aren't read yet", h)
        self.assertIn("<a href='/plex'>check Plex now</a>", h)
        self.assertIn("<textarea name=sections", h)
        h = libs_part(card({"url": "http://j:8096"}, name="jellyfin"), "jellyfin")
        self.assertIn("<a href='/media?server=jellyfin'>check Jellyfin now</a>", h)

    def test_leaving_soon_is_its_own_list(self):
        h = libs_part(card(dict(PLEX), libs=LIBS, ls_used={"movies": ["radarr"]}))
        self.assertIn("Leaving Soon picks its libraries on <a href='/settings?tab=rules&amp;open=leaving_soon"
                      "#ls-libraries'>its own list</a>: you don't need it for the date fix.", h)
        self.assertIn("fed by radarr · Leaving Soon&#x27;s library for radarr", h)

    def test_names_are_escaped(self):
        bad = "<script>x</script>' onclick='y"
        libs = {"plex": {"libs": [{"title": bad, "type": "movie", "key": "9", "feeds": ["radarr"]}],
                         "feeds_known": True}}
        h = card(dict(PLEX, sections=["a<b>"]), libs=libs)
        self.assertNotIn("<script>", h)
        self.assertNotIn("' onclick='y", h)
        self.assertIn("&lt;script&gt;", h)
        self.assertIn("a&lt;b&gt;</textarea>", h)

    def test_per_library_object_stays_in_the_config_file(self):
        h = libs_part(card(dict(PLEX, sections={"Movies": ["radarr"]}), libs=LIBS))
        self.assertIn("Set per library in the config file", h)
        self.assertNotIn("name=part value=sections", h)

    def test_no_address_no_date_fix_parts(self):
        h = card({}, name="plex")
        self.assertNotIn("id='int-plex-libs'", h)
        self.assertNotIn("Date fix: ready?", h)
        self.assertIn("Type its address above and press Save…: the next page asks for the secret.", h)
        # the variable's name rides with the address's own Save… until there is one
        self.assertIn("Advanced: the variable", h)
        self.assertNotIn("name=part value=login", h)


class LoginChoice(unittest.TestCase):
    def test_only_the_ways_each_client_really_signs_in(self):
        h = card(dict(PLEX), keys=[KEY_OK])
        lg = h[h.index("<fieldset class=mslogin"):h.index("</fieldset>", h.index("<fieldset class=mslogin"))]
        self.assertIn("<legend>How does it log in?</legend>", lg)
        self.assertEqual(lg.count("type=radio"), 1)
        self.assertIn("value=token checked", lg)
        self.assertIn("no user name and password login here", lg)
        self.assertNotIn("value=userpass", lg)
        self.assertNotIn("value=none", lg)
        for name in ("jellyfin", "emby"):
            h = card({"url": "http://s:8096"}, name=name)
            self.assertIn("value=key checked", h)
            self.assertNotIn("value=userpass", h)

    def test_field_shows_under_its_choice_and_the_variable_is_advanced(self):
        h = card(dict(PLEX), keys=[KEY_OK])
        lg = h[h.index("<fieldset class=mslogin"):]
        self.assertIn("<div class='lgf lgf-token'>", lg)
        self.assertIn("name=env value='PLEX_TOKEN'", lg)              # the Keys gate's field, under the choice
        adv = lg[lg.index("Advanced: the variable"):]
        self.assertIn("name='token_env'", adv)
        self.assertIn("<input type=hidden name=part value=login>", adv)
        main = h[:h.index("<fieldset class=mslogin")]
        self.assertNotIn("name='token_env'", main)                    # not among the connection's fields
        self.assertIn("fieldset.mslogin:has(input.lg-token:not(:checked)) div.lgf-token,", S.CSS)

    def test_no_secret_is_echoed(self):
        with mock.patch.dict(os.environ, {"PLEX_TOKEN": "sekret-token-123"}):
            h = card(dict(PLEX), keys=[KEY_OK], libs=LIBS)
        self.assertNotIn("sekret-token-123", h)
        self.assertIn("type=password name=value", h)
        self.assertNotIn("type=password name=value value=", h)


class Checklist(unittest.TestCase):
    def parts(self, cur, keys, df):
        return S.ms_datefix_parts("plex", cur, keys, df)

    def test_nothing_done(self):
        ps = self.parts(dict(PLEX), [], {})
        self.assertEqual([ok for ok, _ in ps], [None] * 5)                 # K17: steps to do, none failed
        h5 = S.datefix_parts_html(ps)
        self.assertEqual(h5.count("<li class=wtodo><span aria-hidden=true>○</span> <span class=sr>not yet: </span>"), 5)
        self.assertNotIn("✗", h5)
        h = " ".join(x for _, x in ps)
        self.assertIn("check Plex now", h)
        self.assertIn("No token saved yet", h)
        self.assertIn("href='#int-plex-libs'", h)
        self.assertIn("No snapshot of the dates yet", h)
        self.assertIn("open=plex-addedat#job-plex-addedat", h)
        self.assertIn("a red confirm page asks first", h)

    def test_all_done(self):
        df = {"snapshot_at": "2026-12-13T01:30:00Z", "snapshot_items": 12, "snap_on": True, "job_on": True,
              "check_at": "2026-12-13T06:45:00", "check_failed": False}
        ps = self.parts(dict(PLEX, sections=["Movies"]), [KEY_OK], df)
        self.assertEqual([ok for ok, _ in ps], [True] * 5)
        self.assertIn("Libraries chosen: Movies.", ps[2][1])
        self.assertIn("(12 titles)", ps[3][1])
        h = S.ms_datefix_html("plex", dict(PLEX, sections=["Movies"]), [KEY_OK], df)
        self.assertIn("5 of 5 done", h)
        self.assertEqual(h.count("<li class=wok>"), 5)
        self.assertIn("<span class=sr>done: </span>", h)

    def test_failures_say_their_fix(self):
        df = {"check_at": "2026-12-13T06:45:00", "check_failed": True, "snapshot_at": "2026-12-13T01:30:00Z",
              "snap_on": False}
        bad = dict(KEY_OK, test={"ok": False, "at": "2026-12-11T10:00:00"})
        ps = self.parts(dict(PLEX), [bad], df)
        self.assertFalse(ps[0][0])
        self.assertIn("/system/logs?job=plex-check", ps[0][1])
        self.assertFalse(ps[1][0])
        self.assertIn("refused at its last test", ps[1][1])
        self.assertIs(ps[0][0], False)                               # a failed check stays red
        self.assertIs(ps[1][0], False)
        self.assertIn("<li class=wno><span aria-hidden=true>✗</span> <span class=sr>failed: </span>",
                      S.datefix_parts_html(ps))
        self.assertTrue(ps[3][0])
        self.assertIn("Its nightly run is off", ps[3][1])
        untested = dict(KEY_OK, test=None)
        self.assertIn("not tested yet", self.parts(dict(PLEX), [untested], {})[1][1])

    def test_state_is_read_from_the_state_folder_only(self):
        with tempfile.TemporaryDirectory() as d:
            with open(os.path.join(d, T.ADDEDAT_SNAPSHOT), "w") as fh:
                json.dump({"at": "2026-12-13T01:30:00Z", "sections": {"1": {"items": {"a": {}, "b": {}}}}}, fh)
            with open(os.path.join(d, "plex-check.json"), "w") as fh:
                json.dump({"at": "2026-12-13T06:45:00", "sections": []}, fh)
            with open(os.path.join(d, T.MS_CHECK_REPORT), "w") as fh:
                json.dump({"at": "x", "servers": {"jellyfin": {"error": "refused"}}}, fh)
            specs = dict(S.DEFAULTS["jobs"])
            svc = SimpleNamespace(cfg={"plex": PLEX, "jellyfin": {"url": "http://j:8096"}}, state_dir=d,
                                  job_spec=lambda n: dict(specs.get(n) or {}), jobs={"plex-check": {"fails": 0}})
            st = S.ms_datefix_state(svc)
        self.assertEqual(st["plex"]["snapshot_items"], 2)
        self.assertEqual(st["plex"]["check_at"], "2026-12-13T06:45:00")
        self.assertFalse(st["plex"]["job_on"])                  # the date fix stays off until the owner turns it on
        self.assertFalse(st["plex"]["snap_on"])
        self.assertTrue(st["jellyfin"]["check_failed"])
        self.assertNotIn("emby", st)

    def test_defaults_stay_off(self):
        jobs = S.DEFAULTS["jobs"]
        for n in ("plex-addedat", "media-addedat", "plex-snapshot", "media-snapshot"):
            self.assertIs(jobs[n]["enabled"], False)


class SaveLibraries(unittest.TestCase):
    CFG = {"plex": dict(PLEX, timeout=30), "jellyfin": {"url": "http://j:8096", "watch_history": False}}

    def save(self, f, cfg=None):
        cfg = copy.deepcopy(cfg or self.CFG)
        m, what = S.integration_mutation(f, cfg)
        new = copy.deepcopy(cfg)
        m(new)
        return new, what

    def test_ticks_and_typed_names_set_only_sections(self):
        new, what = self.save({"block": "plex", "part": "sections", "sections": "Kids\n",
                               "sections~0": "Movies", "sections~1": "TV Shows"})
        self.assertEqual(new["plex"]["sections"], ["Kids", "Movies", "TV Shows"])
        self.assertEqual({k: v for k, v in new["plex"].items() if k != "sections"}, self.CFG["plex"])
        self.assertIn("libraries the date fix may change: Kids, Movies, TV Shows (was: none)", what)
        self.assertIn("only once it is on", what)
        # a bool field the small form doesn't send stays as it is (the main form's Save… would read it as default)
        new, _ = self.save({"block": "jellyfin", "part": "sections", "sections~0": "Films"})
        self.assertIs(new["jellyfin"]["watch_history"], False)

    def test_plexs_watch_history_is_saved_only_when_off(self):
        """1.2.8: a version before it refuses the key, so on is saved as nothing"""
        form = {"block": "plex", "url": PLEX["url"]}
        off, _ = self.save(dict(form, watch_history="off"))
        self.assertIs(off["plex"]["watch_history"], False)
        for back in ("on", "default"):
            new, _ = self.save(dict(form, watch_history=back), off)
            self.assertEqual(new["plex"], self.CFG["plex"])

    def test_untick_all_takes_them_out(self):
        cfg = copy.deepcopy(self.CFG)
        cfg["plex"]["sections"] = ["Movies"]
        new, _ = self.save({"block": "plex", "part": "sections", "sections": ""}, cfg)
        self.assertNotIn("sections", new["plex"])

    def test_old_sections_key_still_read(self):
        # the date fix's list has always been <server>.sections, never a Leaving Soon key: a config from before reads
        # the same, by name or id, as a list or the per-library object
        self.assertEqual(T.plex_sections_conf({"sections": ["Movies", 2]}), {"Movies": None, "2": None})
        self.assertEqual(T.plex_sections_conf({"sections": {"Movies": ["radarr"]}}), {"Movies": ["radarr"]})
        cfg = copy.deepcopy(self.CFG)
        cfg["plex"]["sections"] = ["2"]
        h = libs_part(card(cfg["plex"], libs=LIBS))
        self.assertIn("value='2' checked>", h)

    def test_leaving_soon_library_stays(self):
        cfg = copy.deepcopy(self.CFG)
        cfg["plex"]["sections"] = ["Movies", "TV Shows"]
        cfg["leaving_soon"] = {"libraries": {"radarr": {"section": "Movies", "server": "plex",
                                                        "watched_more_than_days": 30}}}
        with self.assertRaises(ValueError) as e:
            self.save({"block": "plex", "part": "sections", "sections~0": "TV Shows"}, cfg)
        self.assertIn("Movies is Leaving Soon's library for radarr", str(e.exception))
        new, _ = self.save({"block": "plex", "part": "sections", "sections~0": "Movies"}, cfg)
        self.assertEqual(new["plex"]["sections"], ["Movies"])

    def test_leaving_soon_library_not_listed_yet_doesnt_block_a_save(self):
        cfg = copy.deepcopy(self.CFG)
        cfg["leaving_soon"] = {"libraries": {"radarr": {"section": "Movies", "server": "plex",
                                                        "watched_more_than_days": 30}}}
        new, _ = self.save({"block": "plex", "part": "sections", "sections~0": "TV Shows"}, cfg)
        self.assertEqual(new["plex"]["sections"], ["TV Shows"])

    def test_works_without_leaving_soon(self):
        cfg = copy.deepcopy(self.CFG)
        cfg.pop("leaving_soon", None)
        new, _ = self.save({"block": "plex", "part": "sections", "sections~0": "Movies"}, cfg)
        self.assertEqual(new["plex"]["sections"], ["Movies"])
        self.assertNotIn("leaving_soon", new)

    def test_login_part_sets_only_the_variable(self):
        new, what = self.save({"block": "plex", "part": "login", "token_env": "MY_PLEX_TOKEN", "url": "http://x:1"})
        self.assertEqual(new["plex"]["token_env"], "MY_PLEX_TOKEN")
        self.assertEqual(new["plex"]["url"], self.CFG["plex"]["url"])      # the address isn't this form's
        with self.assertRaises(ValueError):                                 # a secret typed by mistake: refused
            self.save({"block": "plex", "part": "login", "token_env": "abc123secret"})

    def test_parts_refused_where_they_dont_belong(self):
        for f, cfg in (({"block": "qbit", "part": "sections"}, {"qbit": {"url": "http://q:1"}}),
                       ({"block": "plex", "part": "other"}, self.CFG),
                       ({"block": "plex", "part": "sections", "sections~0": "Movies"}, {}),
                       ({"block": "plex", "part": "sections", "sections~0": "Movies"},
                        {"plex": dict(PLEX, sections={"Movies": ["radarr"]})})):
            with self.assertRaises(ValueError):
                S.integration_mutation(f, copy.deepcopy(cfg))

    def test_never_a_writer_switch(self):
        new, _ = self.save({"block": "plex", "part": "sections", "sections~0": "Movies",
                            "enabled": "on", "apply": "on"})
        self.assertNotIn("service", new)
        self.assertEqual(new.get("leaving_soon"), self.CFG.get("leaving_soon"))


if __name__ == "__main__":
    unittest.main()
