"""1.1.2 live review (core area, second pass): the findings the first pass left (core-5's fold, core-6's one Stage
style, core-7's Suggestions head, core-10's one primary per Queue row, core-11's Queue columns, core-14's To fix row
width, core-15's tabs and counts, core-16's Often-watched list, core-17's arrow, core-19's Undo filter, core-20's
one select bar, core-21's banner). Offline, made-up names.
Run: python3 -m unittest tests.test_live_review_core2"""
import os, sys, unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.dirname(HERE))
import _testenv  # noqa: E402,F401
import service as S  # noqa: E402

ROOT = os.path.dirname(HERE)


def src(name):
    with open(os.path.join(ROOT, "service_parts", name), encoding="utf-8") as f:
        return f.read()


def row(area, what="Harbor Lights", lib="radarr", **kw):
    return dict({"id": f"{area}:{lib or '-'}:{what}", "area": area, "library": lib, "what": what, "detail": "",
                 "fix": "Do the thing.", "cmd": None, "link": None, "overlay": None, "ignored": False}, **kw)


class BeforeNowOneNumberASide(unittest.TestCase):
    """core-5: both sides by this tool today; Radarr/Sonarr's score at the time is in the fold"""

    def test_the_arr_score_at_the_time_is_in_the_fold(self):
        pick = {"date": "2026-12-10T00:00:00", "tier": "x264 Tier 1", "score": 1940, "old_score": 1940,
                "now_score": 1940, "old_now_score": 2000, "by": "arr", "change": "down", "old": "a.mkv"}
        h = S.loop_pair_html(pick)
        pair, fold = h.split("<details", 1)
        self.assertIn("<b class=wnsc>2,000</b>", pair)
        self.assertNotIn("1,940 Radarr", pair)
        self.assertNotIn("at the time", pair)
        self.assertIn("Radarr/Sonarr scored the replaced copy 1,940 at the time", fold)

    def test_one_scorer_says_nothing_more(self):
        pick = {"date": "2026-12-10T00:00:00", "tier": "x264 Tier 1", "score": 1940, "old_score": 2000,
                "now_score": 1940, "old_now_score": 2000, "by": "arr", "change": "down", "old": "a.mkv"}
        self.assertNotIn("the replaced copy", S.loop_pair_html(pick))


class OneStageStyle(unittest.TestCase):
    """core-6: the Ladder link is outlined like every other Stage; the words name where each is staged"""

    def test_ladder_link_is_never_the_green_button(self):
        it = row("dict", "Fakers", None, stage={"action": "/changes/move", "fields": {"group": "Fakers", "tier": "lq"},
                                                "label": "Stage: block this group"})
        html = S.fix_actions(it)
        self.assertIn("class='btn' href='/ladder?group=Fakers&amp;tier=lq#lmove'", html)
        self.assertNotIn("pri", html.split("</a>", 1)[0])

    def test_what_to_do_names_the_ladder_and_why_trash_goes_elsewhere(self):
        s = src("02_service.py")
        self.assertNotIn("on the Dictionarry tab (then", s)
        self.assertIn("Decide: stage the move on the Ladder", s)
        self.assertIn("it shows TRaSH's tier beside yours", s)


def css(name):
    with open(os.path.join(ROOT, "ui", "css", name), encoding="utf-8") as f:
        return f.read()


LIBS = {"radarr": {"app": "radarr", "mode": "tiered"}, "radarr-documentaries": {"app": "radarr", "mode": "tiered"}}


def qrow(i, cat, **kw):
    return dict({"instance": "radarr-documentaries", "downloadId": f"D{i}", "queue_id": i, "movieId": i,
                 "title": f"Film {i}", "release": f"Film.{i}.1080p.x265-GRP", "protocol": "torrent", "category": cat,
                 "detail": "why"}, **kw)


def qrep(**kw):
    return dict({"at": "2026-12-09T03:00:00", "rows": [qrow(3, "stalled", act=True)], "normal": [], "delayed": [],
                 "grab_loops": []}, **kw)


class SuggestionsHead(unittest.TestCase):
    """core-7: no Review all for a tab over 100 rows; the closed lists under the chips are one short joined list"""

    def test_review_all_only_for_a_list_one_can_go_through(self):
        self.assertEqual(S.FIX_REVIEW_ALL_MAX, 100)
        self.assertIn("FIX_REVIEW_MIN <= tabs[tab] <= FIX_REVIEW_ALL_MAX", src("06_status_fix.py"))

    def test_closed_folds_are_short_rows(self):
        c = css("83-core-live2.css")
        self.assertIn("div.sidx~section.fold:has(>details:not([open])){padding-top:0;padding-bottom:0}", c)


class QueueRows(unittest.TestCase):
    """core-10: one action leads a row; core-11: a library breaks only after a dash, the client lists are one column"""

    def test_one_primary_the_rest_under_more(self):
        h = S.queue_act_cell(qrow(3, "stalled", act=True), LIBS, {}, "q3")
        lead, _, menu = h.partition("rmenu")
        self.assertIn(">Remove…</button>", lead)
        self.assertNotIn("keep the torrent", lead)
        self.assertIn("keep the torrent", menu)
        self.assertIn("Remove and blocklist…", menu)

    def test_library_stays_whole_while_it_fits(self):
        h = S.render_queue(qrep(), "report only", "cmd", libs=LIBS)
        self.assertIn("class=qlib><div class=v>radarr-documentaries", h)
        self.assertIn("table td.qlib{overflow-wrap:normal!important", css("83-core-live2.css"))

    def test_client_lists_name_where_under_the_name(self):
        h = S.render_queue(qrep(qb_only=[{"name": "Quiet.Pines.2020", "category": "bravo", "state": "metaDL"}]),
                           "report only", "cmd", libs=LIBS)
        part = h.split("id='q-qb_only'", 1)[1].split("</table>", 1)[0]
        self.assertIn("<div class='mut qwhere'>category bravo · fetching its metadata</div>", part)
        self.assertEqual(part.count("<th"), 1)


class ToFixRows(unittest.TestCase):
    """core-14: the text takes the spare width, the buttons keep their order when they wrap; core-15: one tab bar"""

    def test_row_css(self):
        c = css("83-core-live2.css")
        self.assertIn("table.fixt td.act.fx div.acts{flex-wrap:wrap-reverse}", c)
        self.assertIn("tr>td:not(.pk):not(.act):not([colspan]){width:100%}", c)

    def test_footer_names_what_it_leaves_out(self):
        rows = [{"area": "dubbed", "ignored": False}] * 3 + [{"area": "dubbed", "ignored": False, "info": True}] * 2 \
            + [{"area": "dubbed", "ignored": False, "staged": True}]
        w = S.fix_more_todo(rows[:1], rows, "/fix?area=dubbed")
        self.assertIn("Showing 1 of 3 to do (+1 staged, 2 notes)", w)
        self.assertEqual(S.head_n(rows), "3 to do, 1 staged, 2 notes")

    def test_every_tab_always(self):
        h = S.render_fix([])
        for t in ("problems", "suggestions", "storage", S.FIX_NEW_TAB):
            self.assertIn(f"href='/fix?tab={t}'", h)


class LatestImportsArrow(unittest.TestCase):
    """core-17: "x264 → x265" stays on one line"""

    def test_codec_change_never_breaks(self):
        h = S.render_recent_upgrades([{"title": "Film", "instance": "radarr", "date": "2026-12-20T03:00:00",
                                       "codec": "x265", "old_codec": "x264", "size_gb": 4.0, "score": 10}])
        self.assertIn("<span class=cdchg>x264 → x265</span>", h)
        self.assertIn("span.cdchg{white-space:nowrap}", css("83-core-live2.css"))


class UndoList(unittest.TestCase):
    """core-19: a Type filter (a GET, reads only), and one Undo this Apply… for an Apply of many libraries"""

    ROWS = [{"at": "2026-12-20T03:00:00", "kind": "Run", "what": "Upgrade search", "undo": "x", "has": False},
            {"at": "2026-12-19T03:00:00", "kind": "Config save", "what": "Settings saved", "undo": "<button>Roll "
             "back…</button>", "has": True},
            {"at": "2026-12-18T03:00:00", "kind": "Apply", "what": "Apply: 98 changes", "undo": "y", "has": True}]

    def test_type_filter(self):
        h = S.render_undo_list(self.ROWS)
        self.assertIn("aria-label='Type'", h)
        self.assertIn("href='/undo?type=config'>Config saves <b>1</b></a>", h)
        h = S.render_undo_list(self.ROWS, kind="apply")
        self.assertIn("Apply: 98 changes", h)
        self.assertNotIn("Settings saved", h)
        self.assertIn("href='/undo?type=apply' aria-current=page", h)
        # anything else shows every row
        self.assertIn("Settings saved", S.render_undo_list(self.ROWS, kind="x'><script>"))

    def test_one_apply_button_that_opens_the_library_picker(self):
        # the owner's approval of 2026-12-21: one Undo this Apply… a row; the library is picked on /undo/apply
        h = S.undo_apply_buttons("pre-apply-20261218-030000", ["radarr", "sonarr", "radarr-kids"])
        self.assertTrue(h.startswith("<a class='btn sm undopick' href='/undo/apply?backup=pre-apply-20261218-030000'>"
                                     "Undo this Apply…</a>"), h[:160])
        self.assertEqual(h.count("Undo this Apply"), 1)
        self.assertNotIn("<form", h)
        one = S.undo_apply_buttons("pre-apply-20261218-030000", ["radarr"])
        self.assertIn(f"action='{S.RESTORE_POST}'", one)


class OneBarAndBanner(unittest.TestCase):
    """core-20: one-line select bar and one chevron; core-21: no empty strip under Changes' banner"""

    def test_css(self):
        c = css("83-core-live2.css")
        self.assertIn("form.bulk.stick span.bsall{order:-2;margin:0}", c)
        self.assertIn("div.filed p.fsum a::before{content:''", c)
        self.assertIn("section.applysum>h2.answer:only-child{margin-bottom:-14px;border-bottom:0}", c)


class SearchHeldWords(unittest.TestCase):
    """/search: the held search's What to do for a score difference is two short sentences (a wall before)"""

    def test_short(self):
        _, p = S.held_todo("verify failed (VERIFY FAILED: 2 formats)")
        self.assertIn("Radarr/Sonarr's formats or scores differ from your config.", p)
        import re
        self.assertLess(len(re.sub(r"<[^>]+>", "", p)), 220)


if __name__ == "__main__":
    unittest.main()
