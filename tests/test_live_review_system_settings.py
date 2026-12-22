"""Live review 2026-12-21, system area (Settings tabs and Media servers): system-16 to system-23, on the big demo.

Each test names its finding. Offline: the demo answers every lookup from memory; made-up names only."""
import os
import re
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.dirname(HERE))
import _testenv  # noqa: E402,F401  each test starts clean (tests/_testenv.py)
import service as S  # noqa: E402
from _bigdemo import big_demo, get  # noqa: E402

DEMOS = {}


def setUpModule():
    DEMOS["big"] = big_demo()


def tearDownModule():
    for d in DEMOS.values():
        d.close()


def page(path):
    st, h = get(DEMOS["big"].port, path)
    assert st == 200, (path, st)
    return h


class Schedule(unittest.TestCase):
    def test_summaries_say_the_recommended_jobs_state(self):
        """system-22: "N of them recommended" said how many, never whether they are on"""
        h = page("/settings?tab=schedule")
        self.assertNotIn("of them recommended", h)
        self.assertRegex(h, r"its recommended job is on|all \d+ recommended jobs are on|recommended jobs? off")


class Integrations(unittest.TestCase):
    def test_header_box_says_the_same_with_script_off(self):
        """system-20: Integrations loads no script (it has password boxes): its header box said "Find a title" while
        every page with script said "Jump to a page or title". Find still offers a page typed by its name"""
        h = page("/settings?tab=integrations")
        self.assertNotIn("/ui/js/", h)                                    # still no script on this page
        self.assertIn("placeholder='Jump to a page or title'", h)
        self.assertIn("placeholder='Jump to a page or title'", page("/settings?tab=rules"))
        self.assertIn("Did you mean: <a href='/queue'>", page("/find?q=queue"))


    def test_set_up_apps_first_the_rest_in_one_row(self):
        """system-19: seven Not set up cards took as much room as the five set up; their webhook rows "needed X first";
        only the download clients' cards said whether the app answered"""
        h = page("/settings?tab=integrations")
        m = re.search(r"<details class='hmore flat iadd'><summary>Add another: ([^<]*)</summary>", h)
        self.assertTrue(m, "no Add another row")
        self.assertIn("Transmission", m.group(1))
        self.assertLess(h.index("id='int-qbit'"), m.start())             # the set-up client before the row
        self.assertGreater(h.index("id='int-transmission'"), m.start())   # the idle one inside it
        self.assertNotIn("Create needs", h)
        self.assertNotIn("<tr><td>Jellyfin</td>", h)
        plex = h[h.index("id='int-plex'"):]
        plex = plex[:plex.index("</summary>")]
        self.assertRegex(plex, r"Answered|Last check failed|Not checked yet")

    def test_an_asked_for_idle_card_opens_its_row(self):
        h = page("/settings?tab=integrations&open=transmission")
        self.assertIn("<details class='hmore flat iadd' open><summary>Add another: Transmission", h)

    def test_reach_pill_from_keys(self):
        ok = S.card_reach_pill([{"test": {"ok": True, "at": "2026-12-21T10:00:00"}}])
        self.assertIn("Answered", ok)
        bad = S.card_reach_pill([{"test": {"ok": False, "at": "2026-12-21T10:00:00"}}])
        self.assertIn("Last check failed", bad)
        newer_read = S.card_reach_pill([{"test": {"ok": False, "at": "2026-12-21T10:00:00"},
                                         "read": {"by": "Plex check", "at": "2026-12-21T11:00:00"}}])
        self.assertIn("Answered", newer_read)
        self.assertIn("Not checked yet", S.card_reach_pill([]))


class Rules(unittest.TestCase):
    def test_lead_chips_cards_and_two_pill_families(self):
        """system-21: the lead named two of six sections; Mover pause and Ignored downloads were long inline forms;
        "Set" / "Defaults" beside "On" / "Off"; a "Keep it fixed" heading over a card of the same name"""
        h = page("/settings?tab=rules")
        for w in ("queue cleaning", "Leaving Soon", "Keep it fixed", "torrent jobs", "ignored downloads"):
            self.assertIn(w, S.SETTINGS_TAB_LEAD["rules"].split("\n")[0])
        idx = re.search(r"<div class=sidx role=navigation aria-label='On this page'>(.*?)</div>", h).group(1)
        for a in ("#int-queue_clean", "#int-leaving_soon", "#int-quarantine", "#int-keep_fixed", "#int-torrent_jobs",
                  "#ignored-downloads"):
            self.assertIn(f"href='{a}'", idx)
            self.assertIn(f"id={a[1:]}" if a == "#ignored-downloads" else f"id='{a[1:]}'" if a != "#int-torrent_jobs"
                          else "id=int-torrent_jobs", h)
        self.assertIn("<details class=icard id=mover-pause", h)
        self.assertIn("<details class=icard id=int-ignored_downloads", h)
        self.assertNotIn("<h3 class=igrp>Keep it fixed</h3>", h)
        pills = re.findall(r"<span class='pill [^']*'>([^<]*)</span>", h)
        self.assertNotIn("Set", pills)
        self.assertNotIn("Defaults", pills)
        self.assertNotIn("Defaults, removals off", pills)
        self.assertIn("Removals off · default rules", pills)
        self.assertIn("Default", pills)

    def test_a_refused_save_comes_back_to_its_card_open(self):
        self.assertEqual(S.settings_form_back({"section": "mover_pause"}, "rules"),
                         "/settings?tab=rules&open=mover_pause#mover-pause")
        self.assertIn("<details class=icard id=mover-pause open>", page("/settings?tab=rules&open=mover_pause"))
        self.assertIn("<details class=icard id=int-ignored_downloads open>",
                      page("/settings?tab=rules&open=ignored_downloads"))


class Libraries(unittest.TestCase):
    def test_one_lead_line_before_the_rows(self):
        """system-17: three long bullets, a fold, a types fold and a four-line legend came before the first row; an
        empty Other profiles box sat on every row"""
        h = page("/settings?tab=libraries")
        card = h[h.index("id=libraries-card"):h.index("<table class='cards libs'")]
        self.assertIn(f"<p class=help>{S._e(S.LIBRARIES_SAVE_LEAD)}</p><details class=hmore>", card)
        self.assertNotIn("<ul class=help><li>Save…", card.split("<details class=hmore>")[0])
        self.assertNotIn("<b>Found</b>", card)
        self.assertEqual(card.count("Language guards</a></b>:"), 1)      # once, in the fold
        self.assertIn("<details class='hmore flat othadd'><summary>+ add a profile name</summary>", h)

    def test_type_selects_share_one_width_and_4k_rows_gray_managed(self):
        """system-18: the Type select's width followed its longest option, so the arrows didn't line up"""
        self.assertIn("section#libraries-card table.libs select[name^=mode_]{width:250px;max-width:100%}", S.CSS)
        h = page("/settings?tab=libraries")
        for m in re.finditer(r"<select name='mode_[^']*4k[^']*'.*?</select>", h):
            self.assertRegex(m.group(0), r"value='tiered:\w+' disabled>Managed \(1080p only, not for 4K\)")


class MediaServers(unittest.TestCase):
    D = {"configured": True, "jobs": {}, "now": "2026-12-21T16:00:00",
         "snapshot": {"at": "2026-12-21T03:00:00", "age_h": 13, "items": 1500,
                      "sections": [{"title": "Reality", "type": "show", "seen": 283, "remembered": 761},
                                   {"title": "Movies", "type": "movie", "seen": 400, "remembered": 400}]},
         "last_run": {"mode": "apply", "at": "2026-12-21T04:00:00", "days": 2, "rows": [],
                      "skipped": {"Plex kept its date": 80, "no snapshot date": 8},
                      "sections": [{"title": "Reality", "instances": ["sonarr-reality"]},
                                   {"title": "Movies", "instances": ["radarr"]}, {"title": "Odd", "instances": []}]}}

    def test_snapshot_says_what_a_difference_means_and_who_feeds_it(self):
        """system-16: an amber +478 with no legend; "0 items" beside 88 skipped; a second list of the sections"""
        h = S.render_plex(self.D)
        self.assertIn("<th>fed by</th>", h)
        self.assertIn("<td data-label='Fed by'><div class=v>sonarr-reality</div></td>", h)
        self.assertNotIn("Sections and the libraries that feed them", h)
        self.assertIn("<span class='pill p-mut' title='478 remembered dates for items no longer here", h)
        self.assertNotIn("pill p-warn", h[h.index("<h2>Snapshot</h2>"):h.index("</table>")])
        self.assertIn("+N: dates kept for items no longer there", h)
        self.assertIn("<b>0</b> changed, <b>88</b> skipped", h)
        self.assertNotIn("<b>0</b> items", h)
        self.assertNotIn("var(--amber) 8%", S.CSS.split("tr.snapdiff td{")[1][:60])

    def test_without_the_last_run_the_table_has_no_feeds_column(self):
        h = S.render_plex(dict(self.D, last_run=None))
        self.assertNotIn("<th>fed by</th>", h)
        self.assertNotIn("data-label='Fed by'", h)


if __name__ == "__main__":
    unittest.main()
