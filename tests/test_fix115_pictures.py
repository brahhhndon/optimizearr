"""1.1.5's picture review: what the pages say, on the demo's data. The Ladder says today's rule and the next Apply's apart;
a cut line never makes another number of a score; names that hold " · " are quoted; a fold's group list ends at a whole
row; a season's row on Queue, Upgrades and a title page says what leaves, what stays and where its buttons are.
Offline, made-up names. Run: python3 -m unittest tests.test_fix115_pictures -v"""
import os
import re
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import _testenv  # noqa: E402,F401  each test starts clean (tests/_testenv.py)
from _bigdemo import M, S, big_demo, get, text  # noqa: E402

DEMO = APPLIED = None
LIBS = ("radarr", "sonarr", "sonarr-anime")


def setUpModule():
    global DEMO, APPLIED
    DEMO = big_demo(state=None, unraid=False, big=False)
    M.make_seasons(DEMO.svc)
    APPLIED = big_demo(state="applied", unraid=False, big=False)


def tearDownModule():
    DEMO.close()
    APPLIED.close()


def page(path, demo=None):
    status, h = get((demo or DEMO).port, path)
    assert status == 200, (status, path)
    return h[h.index("<main"):]


def words(h):
    return re.sub(r"\s+", " ", text(h)).replace("\xa0", " ")


class Ladder(unittest.TestCase):
    def test_today_s_rule_and_the_next_apply_s_are_said_apart(self):
        for lib in LIBS:
            first = "Sartre" if lib.startswith("radarr") else "QxR"         # 1.2.10: movies stop at 4,100, TV at 3,700
            h = words(page("/ladder?lib=" + lib))
            self.assertRegex(h, rf"After the next Apply it stops replacing a file once it is x265 {first} or better "
                                r"\(today: 5,600 points\) and has the quality its profile asks for\.", lib)
            self.assertIn("Kept " + S.LADDER_KEPT_THEN, h, lib)
            self.assertNotIn("It stops replacing a file", h, lib)
            done = words(page("/ladder?lib=" + lib, APPLIED))            # nothing waits: the short sentence
            self.assertRegex(done, r"It stops replacing a file once it is x265 \S+ or better and has the "
                                   r"quality its profile asks for\.", lib)
            self.assertNotIn("After the next Apply it stops", done, lib)
            self.assertNotIn("(today:", done, lib)

    def test_a_cut_staged_line_keeps_its_number(self):
        f = S.ladder_staged_short
        self.assertEqual(f("sonarr: set x265 Tier 8 compact (Edge2020, Vyndros) to 800"), "sonarr: 800 for x265 Tier 8 compact")
        self.assertEqual(f("set x265 Prof to -1,000"), "-1,000 for x265 Prof")
        for w in ("several libraries: move PixelForge to x264 Tier 2", "sonarr: set upgrades until to 5,600 in “1080p · Keep”"):
            self.assertEqual(f(w), w)
        h = page("/ladder?lib=radarr")
        self.assertRegex(h, r"<span class='mut lsw'>sonarr: 800 for x265 Tier 8 compact</span> <span class='mut lsm'>and 1 more</span>")
        self.assertIn("set x265 Tier 8 compact (Edge2020, Vyndros) to 800", words(h))        # whole in the list
        self.assertRegex(words(h), r"Review and Apply → \d+ changes in the apps")

    def test_equal_points_are_said_once_with_each_name_in_quotes(self):
        h = words(page("/ladder?lib=radarr&tab=own"))
        self.assertIn("-500 in “1080p” and “1080p · Keep”. Not decided yet.", h)
        self.assertNotIn("yours, not decided yet", h)
        self.assertEqual(S.quoted_names(["a", "b", "c"], 2), "“a”, “b” and 1 more")
        self.assertEqual(S.quoted_names(["a", "b", "c"]), "“a”, “b” and “c”")
        live = {"quality": [{"name": n, "scored": 3, "cutoff_score": v} for n, v in
                            (("1080p", 5600), ("1080p · Keep", 5600), ("4K", 2200))]}
        self.assertIn("in “1080p” and “1080p · Keep”", words(S.threshold_live_html({"live": live}, "cutoff_score")))

    def test_a_folds_groups_end_at_a_count(self):
        h = page("/ladder?lib=radarr")
        lists = re.findall(r"<div class=lgdl>(.*?)</div>", h, re.S)
        full = [x for x in lists if "more group" in x]
        self.assertTrue(full)
        for x in lists:
            self.assertLessEqual(len(re.findall(r"class='?chip", x)), S.LADDER_FOLD_GROUPS)
        self.assertNotRegex(S.CSS, r"\.lgdl\{[^}]*overflow")
        self.assertNotRegex(h, r"All its groups →</a> <a")                                    # PIC-12
        self.assertRegex(h, r"groups →</a> · <a")

    def test_a_shared_level_s_rank_says_why_it_has_no_up_and_down(self):
        h = words(page("/ladder?lib=radarr&row=t7"))
        self.assertIn("Shares its level: move the level, or pick a place.", h)

    def test_the_staged_badge_names_the_group(self):
        h = page("/ladder?lib=radarr")
        pill = re.search(r"<span class='pill p-run lstg'[^>]*>(Staged[^<]*)</span>", h)
        self.assertEqual(pill.group(1), "Staged: +PixelForge")

    def test_a_rank_with_no_place_to_go_says_more(self):
        h = page("/ladder?lib=radarr")
        row = re.search(r"<tr[^>]*data-name='x265 fallback[^']*'.*?</tr>", h, re.S).group(0)
        self.assertRegex(row, r"<span class=lmv[^>]*>More</span>")
        self.assertNotIn("<b class=lph>Move</b>", row)

    def test_what_is_counted_is_said(self):
        self.assertRegex(words(page("/ladder?lib=radarr&tab=groups")), r"610 groups in 17 lists of radarr \(each rank, and LQ\)")
        self.assertRegex(words(page("/styles/about?lib=radarr")), r"\d+ rows on its ladder \(ranks, legacy labels, no rank and LQ\)")

    def test_what_if_beside_the_move_form(self):
        h = page("/ladder?lib=radarr&tab=groups")
        wi = h[h.index("data-oa=whatif"):].split("</section>")[0]
        self.assertRegex(wi, r"<select name=lib")
        self.assertRegex(wi, r"<option[^>]*selected[^>]*>(?:Only )?radarr|<option value='radarr' selected")
        self.assertIn("formmethod=get>What would change</button>", wi)
        self.assertRegex(words(h), r"no rank moves saved, 1 staged\)")

    def test_styles_says_today_and_after_apply(self):
        h = words(page("/styles/about?lib=radarr"))
        self.assertIn("5,600 today, 4,100 after Apply", h)
        self.assertIn("4,800 today, 2,200 after Apply", h)
        self.assertNotRegex(words(page("/styles/about?lib=radarr", APPLIED)), r"today, [\d,]+ after Apply")


def stalled(n=3, **kw):
    """a queue report's rows: n stalled episodes of one season"""
    return [dict({"instance": "sonarr", "app": "sonarr", "seriesId": 7, "title": "Kettle and Crane", "category": "stalled",
                  "release": f"Kettle.and.Crane.S02E{k + 1:02d}.1080p.WEB-DL.x265-NOGRP", "queue_id": 50 + k, "downloadId": f"H{k}",
                  "protocol": "torrent", "client": "qBittorrent", "strikes": 1, "strikes_need": 3, "hours_need": 6,
                  "first_seen": "2026-12-20T10:00:00Z", "waiting": "strike 1/3", "detail": "stalled"}, **kw) for k in range(n)]


class Seasons(unittest.TestCase):
    AT = "2026-12-20T12:00:00Z"

    def row(self, rows, on=False):
        rep = {"at": self.AT, "rows": rows, "applied": on, "normal": [], "delayed": []}
        h = S.render_queue(rep, None if on else "removals are off", "", libs={"sonarr": {"app": "sonarr", "ui": "http://h:1"}})
        m = re.search(r"<tr [^>]*\bclass='[^']*\bqgrp\b.*?</tr>", h, re.S)
        return m.group(0), h

    def test_what_leaves_and_what_stays(self):
        """the removal's own rule (arrtool's queue_delete_path): a torrent kept in its client and any Usenet download only
        leave the queue; any other torrent goes"""
        why = "private torrent"
        A = S.arrtool
        for kw, leaves, stays in (({"keep_in_client": why}, True, "The torrents stay in qBittorrent: private torrent"),
                                  ({"protocol": "usenet", "client": "SABnzbd"}, True, "Their files stay in the download client"),
                                  ({}, False, None)):
            rows = stalled(**kw)
            path = A.queue_delete_path(dict(rows[0], indexer="X"), {"remove_from_client": True})
            self.assertEqual("removeFromClient=false" in path, leaves, path)
            for on in (False, True):
                w = words(self.row(rows, on)[0])
                self.assertIn(("Leaves" if on else "Would leave") + " Sonarr's queue in about 4 h" if leaves else
                              ("Removed" if on else "Would be removed") + " in about 4 h", w)
                self.assertEqual("emoved" in w, not leaves, w)
                if stays:
                    self.assertIn(stays, w)
        # some kept, some not: neither is said of them all
        w = words(self.row(stalled(2, keep_in_client=why) + stalled(3)[2:])[0])
        self.assertIn("Would be removed", w)
        self.assertIn("2 of 3 kept in the download client", w)

    def test_the_row_s_words(self):
        row, h = self.row(stalled())
        self.assertIn("data-label=State", row)                    # a phone's card says what the cell is
        self.assertRegex(h, r"<summary>The 3 episodes")
        self.assertIn("Remove… is on each one", words(h))
        self.assertNotIn("Remove…", words(row))
        for k in (1, 2, 3):
            self.assertIn(f"Kettle and Crane S02E{k:02d}", words(h))
        pack = dict(stalled()[0], release="Kettle.and.Crane.S02.1080p.WEB-DL.x265-NOGRP")
        self.assertEqual(S.episode_name(pack), "Kettle and Crane S02")
        self.assertRegex(S.cardify("<table><tr><th>a</th><th>state</th></tr><tr><td>1</td><td colspan=2 data-label=State>x</td>"
                                   "</tr></table>"), r"<td colspan=2 data-label=State><div class=v>x")

    def test_upgrades_counts_files_and_titles(self):
        h = words(page("/upgrades"))
        self.assertIn("16 files in 2 titles to look at", h)
        self.assertIn("Starts now. May grab one season pack.", h)
        self.assertRegex(h, r"The 15 episodes")

    def test_a_title_s_queue_has_the_season_s_row(self):
        h = page("/title?lib=sonarr&id=191")
        q = h[h.index("id=queue"):].split("</table>")[0]
        self.assertEqual(len(re.findall(r"<tr[^>]*class='grp tqgrp'", q)), 1)
        self.assertRegex(words(q), r"Season 2 11 episodes · S02E01–E11")
        libs = {"sonarr": {"app": "sonarr", "ui": "http://h:1"}}
        rows = stalled(11)
        one = S.title_queue_rows(rows[:1], libs, {}, "/title?lib=sonarr&id=191")
        many = S.title_queue_rows(rows, libs, {}, "/title?lib=sonarr&id=191")
        self.assertNotIn("tqgrp", one)
        forms = lambda x: re.findall(r"<form\b.*?</form>", x, re.S)                       # noqa: E731
        self.assertTrue(forms(one))
        # each download's forms, byte for byte, are the ones its own row had
        self.assertEqual(forms(many), [f for r in rows for f in forms(S.title_queue_rows([r], libs, {}, "/title?lib=sonarr&id=191"))])
        self.assertEqual(S.title_queue_rows(rows[:2], libs, {}, "/t").count("<tr"), 2)     # two are two rows


class SetupCode(unittest.TestCase):
    def test_where_to_find_it_holds_its_answers(self):
        h = S.help_list(["a", S.setup_code_help("/config/state/setup-code.txt")])
        self.assertRegex(h, r"<li>Setting it takes a new one-time setup code\. Where to find it:<ul><li>On Unraid: .*</li></ul></li>")
        self.assertNotIn("&lt;", h)


if __name__ == "__main__":
    unittest.main()
