"""1.2.0, "Not in your language": one language per library, three counts from import-check, a page that only lists.
Run: python3 -m unittest tests.test_language_list -v"""
import collections, json, os, re, shutil, sys, tempfile, unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.dirname(HERE))
import _testenv  # noqa: E402,F401  each test starts clean (tests/_testenv.py)
import arrtool as T  # noqa: E402
import service as S  # noqa: E402
import test_adversarial as RV  # noqa: E402

EXAMPLE = os.path.join(os.path.dirname(HERE), "config", "instances.example.json")


def audio(f, langs, **mi):
    f["mediaInfo"] = dict(f["mediaInfo"], audioLanguages=langs, **mi)


class Counts(RV.Base):
    def setUp(self):
        super().setUp()
        self.model.c["import_check"] = {"library_language": {"radarr": "German"}}
        for f, langs, added in zip(self.radarr.files, ("ger", "eng/jpn", ""), ("2026-12-01", "2026-12-02", "2026-12-03")):
            audio(f, langs)
            f["dateAdded"] = added + "T00:00:00Z"

    def rep(self, name="language-list.json"):
        with open(os.path.join(self.model.state_dir, name)) as fh:
            return json.load(fh)

    def check(self, **kw):
        rc, out = self.run_cmd(T.cmd_import_check, **dict({"days": 0}, **kw))
        self.assertEqual(rc, 0, out)
        return out

    def test_has_lacks_unknown(self):
        self.check()
        e = self.rep()["instances"]["radarr"]
        self.assertEqual([e[k] for k in ("has", "lacks", "unknown", "files", "titles")], [1, 1, 1, 3, 1])
        self.assertEqual([(r["title"], r["audio"]) for r in e["rows"]], [("Hacksaw Ridge", ["eng/jpn"])])
        self.assertEqual(self.radarr.writes, [])

    def test_a_cut_list_keeps_the_newest(self):
        titles = sorted((it["title"].lower(), it["id"]) for it in self.radarr.items)
        for f in self.radarr.files:                       # the last title by name is the newest
            audio(f, "eng")
            f["dateAdded"] = f"2026-12-{[i for _t, i in titles].index(f['movieId']) + 1:02d}T00:00:00Z"
        real, T.LANGUAGE_LIST_ROWS = T.LANGUAGE_LIST_ROWS, 1
        self.addCleanup(setattr, T, "LANGUAGE_LIST_ROWS", real)
        self.check()
        e = self.rep()["instances"]["radarr"]
        self.assertEqual((e["titles"], [r["title"].lower() for r in e["rows"]]), (len(titles), [titles[-1][0]]))

    def test_no_media_info_is_unknown(self):
        self.radarr.files[1]["mediaInfo"] = None
        self.check()
        e = self.rep()["instances"]["radarr"]
        self.assertEqual((e["lacks"], e["unknown"]), (0, 2))

    def test_no_setting_changes_nothing(self):
        self.check()
        with_, path = self.rep("import-check.json"), os.path.join(self.model.state_dir, "language-list.json")
        os.unlink(path)
        del self.model.c["import_check"]
        out = self.check()
        self.assertFalse(os.path.exists(path))
        self.assertNotIn("Not in your language", out)
        self.assertEqual(self.rep("import-check.json")["instances"], with_["instances"])

    def test_codes(self):
        ok = T._lang_set(["German"])
        for langs, want in (("de", "has"), ("de-AT", "has"), ("deu/eng", "has"), ("GER", "has"), ("eng", "lacks"),
                            ("eng/und", "unknown"), ("und", "unknown"), ("", "unknown")):
            with self.subTest(langs):
                self.assertEqual(T.own_language({"mediaInfo": {"audioCodec": "AC3", "audioLanguages": langs}}, ok), want)
        # a track with no language beside an English one could be the German one
        two = {"audioStreams": [{"codec": "AC3", "language": "eng"}, {"codec": "AC3"}]}
        self.assertEqual(T.own_language({"mediaInfo": two}, ok), "unknown")

    def test_a_known_commentary_leaves_no_unknown_track(self):
        ok = T._lang_set(["German"])
        rec = {"mediaInfo": {"audioCodec": "AC3", "audioLanguages": "eng/ger", "audioStreamCount": 2}}
        judged = T.without_commentary(rec, {"audio": [{"lang": "eng"}, {"lang": "ger", "comment": True}]})
        self.assertEqual(judged["mediaInfo"]["audioStreamCount"], 1)
        self.assertEqual(T.own_language(judged, ok), "lacks")
        self.assertEqual(rec["mediaInfo"]["audioStreamCount"], 2)               # the arr's own record stays as it was
        # another track that names no language is still one that could be it
        judged = T.without_commentary(rec, {"audio": [{"lang": "eng"}, {}, {"lang": "ger", "comment": True}]})
        self.assertEqual(T.own_language(judged, ok), "unknown")

    def test_a_commentary_in_it_does_not_count(self):
        audio(self.radarr.files[1], "eng/ger")
        real = T.probed_tracks
        T.probed_tracks = lambda model: lambda it, f: {"audio": [
            {"lang": "eng"}, {"lang": "ger", "comment": True}]} if f["id"] == 12 else None
        self.addCleanup(setattr, T, "probed_tracks", real)
        self.check()
        self.assertEqual([r["title"] for r in self.rep()["instances"]["radarr"]["rows"]], ["Hacksaw Ridge"])

    def test_a_mistyped_code_is_the_language_it_stands_for(self):
        self.model.c["import_check"]["library_language"]["radarr"] = "English"
        audio(self.radarr.files[1], "cpe")
        self.check()
        self.assertEqual(self.rep()["instances"]["radarr"]["has"], 1)

    def test_a_series_by_season_without_its_specials(self):
        self.model.c["import_check"]["library_language"] = {"sonarr": "German"}
        audio(self.sonarr.files[0], "eng")
        audio(self.sonarr.files[1], "ger")
        self.sonarr.files.append(dict(self.sonarr.files[0], id=23, seasonNumber=2))
        self.sonarr.files.append(dict(self.sonarr.files[0], id=24, seasonNumber=0))
        self.check()
        e = self.rep()["instances"]["sonarr"]
        self.assertEqual(sorted((r["season"], r["lacks"], r["files"]) for r in e["rows"]), [(1, 1, 2), (2, 1, 1)])
        self.assertEqual(e["files"], 3)

    def test_the_newest_files_only_leaves_the_counts(self):
        self.check()
        was = self.rep()
        out = self.check(days=2)
        self.assertEqual(self.rep(), was)
        self.assertIn("not counted, this run looks at the newest files only", out)

    def test_a_library_not_read_keeps_its_numbers(self):
        self.model.c["import_check"]["library_language"]["sonarr"] = "French"
        self.check()
        was = self.rep()["instances"]["radarr"]
        self.check(only=["sonarr"])                       # left out on purpose
        got = self.rep()["instances"]["radarr"]
        self.assertEqual({k: v for k, v in got.items() if k != "kept_at"}, was)
        self.assertNotIn("not_read", got)
        self.clients.pop("radarr")
        real = T.connect

        def connect(model, only=None, **kw):
            out = real(model, only, **kw)
            model.unreachable = ["radarr"]
            return out
        T.connect = connect
        self.check()                                      # it didn't answer
        got = self.rep()["instances"]["radarr"]
        self.assertTrue(got["not_read"] and got["kept_at"])
        self.assertEqual((got["has"], got["lacks"]), (1, 1))

    def test_another_language_drops_the_old_numbers(self):
        self.check()
        self.model.c["import_check"]["library_language"] = {"radarr": "French", "sonarr": "German"}
        self.check(only=["sonarr"])
        self.assertNotIn("radarr", self.rep()["instances"])

    def test_config_check(self):
        for bad, said in ({"radarr": "Klingon"}, "'Klingon' isn't a language"), ({"radarr": ["German"]}, "isn't a language"), \
                ("German", "maps a library to one language"):
            errs = T.language_list_errors({"import_check": {"library_language": bad}})
            self.assertEqual(len(errs), 1)
            self.assertIn(said, errs[0])
        self.assertIn("German", T.language_list_errors({"import_check": {"library_language": {"radarr": "x"}}})[0])
        self.assertEqual(T.language_list_errors({"import_check": {"library_language": {"gone": "German", "_why": 1}}}), [])
        self.assertIn("language_list_errors(c)", _testenv.getsource(T.side_conf_errors))


def row(i, **kw):
    return dict({"title": f"Made Up {i}", "year": 2020, "season": None, "item_id": i, "files": 1, "lacks": 1, "unknown": 0,
                 "added": f"2026-12-{i:02d}T00:00:00Z", "audio": ["eng"]}, **kw)


LIBS = {"radarr": {"app": "radarr"}, "sonarr": {"app": "sonarr"}}
CFG = {"instances": LIBS, "import_check": {"library_language": {"radarr": "German", "sonarr": "French"}}}


def report(rows=(), srows=(), **kw):
    def e(app, language, rs):
        return dict({"app": app, "language": language, "has": 40, "lacks": len(rs), "unknown": 3, "files": 43 + len(rs),
                     "titles": len(rs), "rows": list(rs)}, **kw)
    return {"at": "2026-12-25T05:15:00", "instances": {"radarr": e("radarr", "German", rows),
                                                       "sonarr": e("sonarr", "French", srows)}}


class Page(unittest.TestCase):
    def html(self, rep, ignored=None, cfg=CFG, **q):
        return S.render_language(rep, cfg, ignored or {}, LIBS, q)

    def titles(self, h):
        return re.findall(r"class=tl [^>]*>([^<]+)</a>", h)

    def test_newest_first_with_a_link_and_no_search(self):
        h = self.html(report([row(1), row(9)], [row(5, season=2, files=10, lacks=3)]))
        self.assertEqual(self.titles(h), ["Made Up 9 (2020)", "Made Up 5 (2020)", "Made Up 1 (2020)"])
        self.assertIn("Season 2: 3 of 10 files lack it", h)
        self.assertIn("from=language", h)
        body = h[h.index("id=language-limit"):]
        self.assertNotIn("action='/act'", body)
        self.assertNotIn("search-now", body)

    def test_it_says_a_search_wont_bring_it(self):
        for h in (self.html(report([row(1)])), self.html(None), self.html(None, cfg={"instances": LIBS})):
            self.assertIn("A search won&#x27;t fetch your language by itself", h)

    def test_hide_comes_back_on_its_own_list(self):
        r = row(7)
        rid = S.language_row_id("radarr", "German", r)
        h = self.html(report([r, row(8)]), {rid: "forever"})
        self.assertEqual(self.titles(h), ["Made Up 8 (2020)"])
        self.assertIn("Hidden (1)", h)
        h = self.html(report([r, row(8)]), {rid: "forever"}, hidden="1")
        self.assertEqual(self.titles(h), ["Made Up 7 (2020)"])
        self.assertIn("Show again", h)
        # the next run's row has the same id, another language's hasn't
        self.assertEqual(rid, S.language_row_id("radarr", "German", dict(r, files=2, added="2026-12-26")))
        self.assertNotEqual(rid, S.language_row_id("radarr", "French", r))

    def test_the_way_back(self):
        h = self.html(report([row(i % 28 + 1, item_id=i, title="Ä b") for i in range(1, 60)]), lib="radarr", q="ä b", page="2")
        backs = set(re.findall(r"name=\"?'?back'?\"? value='([^']+)'", h))
        self.assertEqual(len(backs), 1, backs)
        back = backs.pop().replace("&amp;", "&")
        self.assertIn("page=2", back)
        self.assertEqual(S.hide_back(back), back)
        for bad in ("/language?x=1", "/language\n", "//language", "/language?q=a b", "/languages"):
            self.assertEqual(S.hide_back(bad), "/fix", bad)

    def test_an_empty_list_says_why(self):
        self.assertIn("No library has a language yet", self.html(None, cfg={"instances": LIBS}))
        self.assertIn("Not counted yet", self.html(None))
        self.assertIn("No file that could be read lacks it. 6 files are unknown.", self.html(report()))
        self.assertIn("Every title without your language is hidden",
                      self.html(report([row(1)]), {S.language_row_id("radarr", "German", row(1)): "forever"}))
        self.assertIn("Nothing matches", self.html(report([row(1)]), q="zzz"))
        # counted for another language: not this one's numbers
        rep = report([row(1)])
        rep["instances"]["radarr"]["language"] = "Czech"
        h = self.html(rep, lib="radarr")
        self.assertIn("This library isn&#x27;t counted yet" if "isn&#x27;t counted yet" in h else "This library isn't counted yet", h)
        self.assertEqual(self.titles(h), [])

    def test_kept_numbers_say_so(self):
        self.assertIn("Not read since", self.html(report([row(1)], not_read=True, kept_at="2026-12-20T05:15:00")))
        self.assertNotIn("Not read since", self.html(report([row(1)])))

    def test_a_cut_list_says_so(self):
        rep = report([row(1)])
        rep["instances"]["radarr"]["titles"] = 9000
        self.assertIn("Only the newest 5,000 are listed for radarr", self.html(rep))

    def test_odd_reports_and_names(self):
        rep = report([row(1, title="<b>x</b>", audio="eng", added=None), "x", {}], None or [])
        h = self.html(rep)
        self.assertNotIn("<b>x</b>", h)
        for bad in ([], {"instances": []}, {"instances": {"radarr": 4}}, {"instances": {"radarr": {"language": "German", "rows": 5}}}):
            self.html(bad)

    def test_audio_in_words(self):
        self.assertEqual(S.language_names(["eng/jpn", "eng", "xyz", "de-AT"]), "English, Japanese, xyz, German")


class NoProblem(unittest.TestCase):
    """the report reaches this page only: no To fix row, no alert, no badge, no button of its own"""

    def test_only_the_page_reads_the_report(self):
        src = _testenv.service_source()
        self.assertEqual(len(re.findall(r'report\("language"\)', src)), 1)
        self.assertNotIn("/language", S.JS_POSTS)
        self.assertFalse(any("language-list" in str(v) for v in S.FIX_SOURCES))
        self.assertFalse(S.LANGUAGE_ID_PREFIX.rstrip(":") in S.FIX_AREAS)

    def test_it_is_a_tab_and_lights_mis_scored_files(self):
        self.assertIn("<a href='/mismatches' aria-current=page>", S.nav_html("/language"))
        self.assertNotIn("/language", [u for u, _ in S.NAV])


class Setting(unittest.TestCase):
    def setUp(self):
        self.d = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.d, True)
        with open(EXAMPLE, encoding="utf-8") as fh:
            self.c = json.load(fh, object_pairs_hook=collections.OrderedDict)
        self.c["state_dir"] = os.path.join(self.d, "state")

    def loads(self):
        S.service_config(self.c)
        p = os.path.join(self.d, "c.json")
        with open(p, "w") as fh:
            json.dump(self.c, fh)
        T.Model(config_path=p, overlay_path=os.path.join(self.d, "o.json"), need_overlay=False,
                moves_path=os.path.join(self.d, "m.json"))
        self.assertEqual(T.side_conf_errors(self.c), [])

    def save(self, **f):
        m, what = S.config_mutation(dict({"section": "library_language"}, **{f"mylang~{n}": v for n, v in f.items()}), self.c)
        m(self.c)
        self.loads()
        return what

    def test_none_by_default(self):
        self.assertEqual(T.library_languages(self.c), {})
        self.assertEqual(set(S.library_language_now(self.c).values()), {""})

    def test_save_change_and_take_out(self):
        self.assertEqual(self.save(radarr="German", sonarr=""), "Your language: radarr German")
        self.c["import_check"]["library_language"]["gone"] = "French"       # another name in the file stays
        self.save(radarr="")
        self.assertEqual(self.c["import_check"]["library_language"], {"gone": "French"})
        self.assertEqual(self.c["import_check"]["languages"], ["English"])
        with self.assertRaises(S.NothingToSave):
            self.save(radarr="")

    def test_refusals(self):
        for f in ({"radarr": "Klingon"}, {"nope": "German"}, {}):
            with self.subTest(f), self.assertRaises(ValueError):
                self.save(**f)

    def test_the_form_has_every_library_and_its_language(self):
        self.save(radarr="German")
        h = S.render_library_language({"library_language": S.library_language_now(self.c)})
        self.assertEqual(len(re.findall("<select", h)), len(S.language_libraries(self.c)))
        self.assertEqual(re.findall(r"<option value='([^']+)' selected", h), ["German"])


if __name__ == "__main__":
    unittest.main()
