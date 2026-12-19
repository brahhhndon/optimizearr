"""review5-crowding: the layout check's crowding rules (midword, pill, tall) after round 5. Names, paths, config keys
and exact errors break only between their parts (one helper, wrap_path / wb_text, and <code> keys in page()); Tasks'
waiting pill is short; Indexers says what Set the suggested priorities… leaves out; Search's reasons name languages.
The look itself is tools/layout_check.py's; ui/css/34-review5-crowding.css is checked here for its rules."""
import os
import re
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import _testenv  # noqa: E402,F401  each test starts clean (tests/_testenv.py)
import service as S  # noqa: E402

ROOT = os.path.dirname(HERE)
CSS = _testenv.read(os.path.join(ROOT, "ui", "css", "34-review5-crowding.css"))


def text_of(h):
    return re.sub(r"<[^>]+>", "", h)


class BreakHelpers(unittest.TestCase):
    def test_file_name_in_text_breaks_between_parts(self):
        h = S.wb_text("File: The.Electric.Lighthouse.2009.1080p.BluRay.x264-NTb.mkv")
        self.assertIn("BluRay.<wbr>x264<span class=nwg>-NTb.mkv</span>", h)
        self.assertNotIn("x26<wbr>", h)
        self.assertEqual(text_of(h), "File: The.Electric.Lighthouse.2009.1080p.BluRay.x264-NTb.mkv")

    def test_codec_tokens_stay_whole(self):
        h = S.wb_text("Show.S04.1080p.WEB-DL.DDP5.1.H.264-FLUX and more")
        self.assertIn("DDP5.1.<wbr>H.264", h)
        self.assertNotIn("H.<wbr>264", h)

    def test_paths_break_after_slashes(self):
        h = S.wrap_path("/data/media/The Film (2009)/The.Film.2009.x264-GRP.mkv")
        self.assertTrue(h.startswith("/<wbr>data/<wbr>media/<wbr>The Film (2009)/<wbr>The.<wbr>Film."))
        self.assertIn("<span class=nwg>-GRP.mkv</span>", h)
        self.assertEqual(S.wbr_path("/a/b"), S.wrap_path("/a/b"))      # one helper

    def test_keys_and_json_runs(self):
        self.assertIn("exclude_<wbr>played_<wbr>within_<wbr>days", S.wb_text("from exclude_played_within_days"))
        h = S.wb_text('{"message":"x","description":"System.Data.SQLite.SQLiteException"}')
        self.assertIn("System.<wbr>Data.<wbr>SQLite.", h)
        self.assertIn(",<wbr>", h)

    def test_a_sentence_stop_is_not_part_of_a_name(self):
        # a flag before a full stop is no release name: "--confirm-deletes." kept whole, no "-deletes." group
        h = S.wb_text("this plan deletes formats: the page never passes --confirm-deletes. Read the block")
        self.assertIn("never passes --confirm-deletes. Read", h)
        self.assertNotIn("nwg", h)
        self.assertNotIn("<wbr>", S.wb_text("The video was encoded with x265 (a Remux is never re-encoded)."))
        h = S.wb_text("File: The.Film.2009.1080p.BluRay.x264-NTb.mkv.")
        self.assertTrue(h.endswith("<span class=nwg>-NTb.mkv</span>."), h)      # the stop stays after the name
        self.assertEqual(text_of(h), "File: The.Film.2009.1080p.BluRay.x264-NTb.mkv.")

    def test_escaping_and_links(self):
        self.assertEqual(S.wb_text("<b>a_b_c_d_e_f.g</b>"), S.wb_text("<b>a_b_c_d_e_f.g</b>").replace("<b>", ""))
        self.assertNotIn("<b>", S.wb_text("<b>a_b_c_d_e_f.g</b>"))
        self.assertEqual(S.wb_text("see https://a.b/c_d_e_f_g"), "see https://a.b/c_d_e_f_g")
        self.assertEqual(S.wb_text(None), "")

    def test_code_keys_in_pages(self):
        h = S.code_key_wbr("<code>exclude_played_within_days</code> <code>a_b</code> <code>x y_z</code>")
        self.assertIn("<code>exclude_<wbr>played_<wbr>within_<wbr>days</code>", h)
        self.assertIn("<code>a_b</code>", h)                             # short keys as they are
        self.assertIn("<code>x y_z</code>", h)
        self.assertEqual(S.code_key_wbr("<code>overlay.json</code>"), "<code>overlay.json</code>")
        self.assertIn("body = code_key_wbr(", _testenv.service_source())       # every page

    def test_name_cells_use_the_helper(self):
        # the pattern: a name or path in a cell never goes out through plain _e where a phone can split it mid-word
        src = _testenv.service_source()
        self.assertIn('<div class=mut>{wb_text(w)}</div>" for w in i["why"]', src)
        self.assertIn("<div class='mut hpb'>{wrap_name(", src)
        self.assertNotRegex(src, r"<td>\{_e\(short_path\(")
        self.assertNotRegex(src, r"<span class=mut>\{_e\(short_path\(")
        self.assertIn("wb_text(d))", src)                                 # the exact error


class WaitingPill(unittest.TestCase):
    def test_short_for_every_app(self):
        for app in S.BLOCK_APP_WORDS:
            j = {"rc": 0, "summary": f'x needs a {app} block: {{"url": "http://a"}}', "enabled": True}
            kind, pill = S.job_pill("usenet-audit", j)
            self.assertEqual(kind, "waiting", app)
            self.assertLessEqual(len(text_of(pill)), 20, pill)
            self.assertIn(S.BLOCK_APP_WORDS[app], pill)                   # named on hover
        for n in S.JOB_NEEDS:
            h = S.render_jobs({n: {"rc": 0, "summary": "ok", "enabled": True}}, "2026-12-04T12:00:00",
                              log_links=True, configured=[])
            for p in re.findall(r"<span class='pill[^>]*>([^<]*)</span>", h):
                self.assertLessEqual(len(p), 24, (n, p))


class IndexersLeftOut(unittest.TestCase):
    REP = {"at": "2026-12-18T10:00:00", "indexers": [
        {"indexer": "A", "priority": 25, "suggest": 10, "grabs": 9},
        {"indexer": "B", "priority": 25, "suggest": 40, "grabs": 9},
        {"indexer": "C", "priority": 25, "suggest": 30, "grabs": 9}],
        "indexer_health": {"rows": [{"name": "A", "id": 1}, {"name": "B", "id": 2, "enable": False},
                                    {"name": "C", "id": 3, "no_definition": True}]}}

    def test_left_out_with_why(self):
        self.assertEqual(S.scorecard_batch_list(self.REP), ["A"])
        self.assertEqual(S.scorecard_left_out(self.REP),
                         [("B", "off in Prowlarr"), ("C", "its definition is gone from Prowlarr")])
        self.assertEqual(S.scorecard_left_out({}), [])

    def test_page_says_it_beside_the_button(self):
        src = _testenv.service_source()
        self.assertIn("is left out: ", src)
        self.assertNotIn("sets every suggested number", src)


class LanguageNames(unittest.TestCase):
    def test_codes_in_text_become_names(self):
        t = S.lang_text_words("Use Replace file… (audio is fre; wanted Japanese or English)")
        self.assertEqual(t, "Use Replace file… (audio is French: no Japanese or English track)")
        self.assertNotIn("; ", t)
        self.assertIn("Italian (tracks: Italian, English): players",
                      S.lang_text_words("first audio track is ita (ita/eng); players start with it"))
        self.assertEqual(S.lang_problem_words("audio is ita; wanted English")[1], "audio is Italian: no English track")

    def test_search_page_uses_it(self):
        self.assertIn("lang_text_words(str(x.get('reason')", _testenv.service_source())


class AfterTheSemicolonSplit(unittest.TestCase):
    def test_escaped_arrow_is_no_join(self):
        # "-&gt; 800": the ";" ends the escaped ">", it is not a "; " join (the Changes table showed "-&gt" / "800")
        self.assertEqual(S.semi_lines("score 'x': 600 -> 800; Qualities: a -> b"),
                         "score &#x27;x&#x27;: 600 -&gt; 800<br>Qualities: a -&gt; b")
        self.assertEqual(S.semi_lines("a <b>; c"), "a &lt;b&gt;<br>c")

    def test_job_result_sentences_one_a_line(self):
        # the Edits check's per-library sentences start with a library name (lower case): one a line in its fold
        h = S.job_result_html("radarr: 48 formats or scores differ from what Optimizearr set. radarr-anime: 17 "
                              "formats or scores differ from what Optimizearr set. sonarr: 3 formats differ.")
        self.assertIn("<ul class='mut jlines'><li>radarr: 48", h)
        self.assertIn("<li>radarr-anime: 17", h)


class Css(unittest.TestCase):
    def test_loaded(self):
        self.assertIn("34-review5-crowding.css", S.css_files())

    def test_rules(self):
        self.assertIn("col.qc-act{width:264px}", CSS)
        self.assertIn("table.tasks:not(.toff) th:nth-child(2){width:34%}", CSS)
        self.assertIn("section#job-sweep th:nth-child(5){width:9.5em}", CSS)
        self.assertIn("div#suggested>div.ixleft{flex-basis:100%", CSS)
        self.assertNotRegex(CSS, r"#[0-9a-fA-F]{3,6}\b")                 # tokens only


if __name__ == "__main__":
    unittest.main()
